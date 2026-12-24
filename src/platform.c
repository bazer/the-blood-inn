// Narrow Linux and system SQLite bridge. The single-threaded CLI holds at
// most four connections. Each call consumes its statement before returning.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <sqlite3.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <unistd.h>

static sqlite3 *db[4];
static sqlite3_stmt *stmt;
static int probe = -1;

static int name(char out[PATH_MAX], const char *s, size_t n) {
    if (!n || n >= PATH_MAX || memchr(s, 0, n)) return 0;
    memcpy(out, s, n);
    out[n] = 0;
    return 1;
}

// Exact, absolute, physical directories only. No symlinked path components.
int32_t inn_dir(const char *s, size_t n, int32_t private) {
    char p[PATH_MAX], real[PATH_MAX];
    struct stat st;
    return name(p, s, n) && realpath(p, real) && !strcmp(p, real) &&
           !lstat(p, &st) && S_ISDIR(st.st_mode) && st.st_uid == geteuid() &&
           !(st.st_mode & (private ? 077 : 022));
}

void inn_private(void) { umask(077); }

static int secure_file(const char *path, int optional) {
    struct stat st;
    if (lstat(path, &st)) return optional && errno == ENOENT;
    return S_ISREG(st.st_mode) && st.st_uid == geteuid() &&
           st.st_nlink == 1 && !(st.st_mode & 077);
}

int32_t inn_file(const char *s, size_t n) {
    char p[PATH_MAX];
    return name(p, s, n) && secure_file(p, 0);
}

// Only ENOENT counts as a missing gate. A dangling symlink is a refusal.
int32_t inn_absent(const char *s, size_t n) {
    char p[PATH_MAX];
    struct stat st;
    return name(p, s, n) && lstat(p, &st) < 0 && errno == ENOENT;
}

// Probe after taking the SQLite writer. Retain the descriptor until SQLite
// has closed, since closing it now would release process-wide POSIX locks.
int32_t inn_idle(const char *s, size_t n) {
    char p[PATH_MAX];
    if (!name(p, s, n) || !secure_file(p, 0)) return 0;
    if (probe >= 0) return 0;
    probe = open(p, O_RDWR | O_NOFOLLOW | O_CLOEXEC);
    if (probe < 0 || flock(probe, LOCK_EX | LOCK_NB)) return 0;
    return !flock(probe, LOCK_UN);
}

int32_t inn_attached(void) {
    for (int i = 0; i < 4; i++) {
        int moved = 0;
        if (!db[i]) continue;
        const char *path = sqlite3_db_filename(db[i], "main");
        if (!path || !*path) continue; // in-memory import
        if (sqlite3_file_control(db[i], "main", SQLITE_FCNTL_HAS_MOVED, &moved)
            != SQLITE_OK || moved) return 0;
    }
    return 1;
}

// Optimistic registry inspection, following the private WAL reader in
// Cinch 0.1.0. SQLite's READONLY flag alone permits sidecar writes. Open
// both inputs as ordinary read-only files, with no shared memory or deletes.
// Blood checks file stamps and verifies again under normal SQLite locking.
static int peek_open(sqlite3_vfs *v, const char *path, sqlite3_file *out,
                     int requested, int *actual) {
    sqlite3_vfs *base = v->pAppData;
    if (!(requested & (SQLITE_OPEN_MAIN_DB | SQLITE_OPEN_WAL))) return SQLITE_READONLY;
    return base->xOpen(base, path, out, SQLITE_OPEN_NOFOLLOW | SQLITE_OPEN_READONLY |
                       SQLITE_OPEN_MAIN_DB, actual);
}

static int peek_delete(sqlite3_vfs *v, const char *path, int sync) {
    (void)v;
    (void)path;
    (void)sync;
    return SQLITE_READONLY;
}

int32_t inn_inspect(const char *s, size_t n, int32_t wal) {
    static sqlite3_vfs reader;
    char p[PATH_MAX];
    if (db[0] || !name(p, s, n) || !secure_file(p, 0)) return 0;
    int flags = SQLITE_OPEN_READONLY | SQLITE_OPEN_NOFOLLOW;
    if (wal) {
        char log[PATH_MAX + 5];
        snprintf(log, sizeof(log), "%s-wal", p);
        if (!secure_file(log, 0)) return 0;
        if (!reader.zName) {
            sqlite3_vfs *base = sqlite3_vfs_find("unix-none");
            if (!base) return 0;
            reader = *base;
            reader.zName = "blood-inspection";
            reader.pAppData = base;
            reader.xOpen = peek_open;
            reader.xDelete = peek_delete;
            if (sqlite3_vfs_register(&reader, 0) != SQLITE_OK) return 0;
        }
        if (sqlite3_open_v2(p, &db[0], flags, reader.zName) != SQLITE_OK) return 0;
    } else {
        // Immutable mode avoids creating an empty WAL or SHM. Escape any
        // filename bytes that could change the SQLite URI interpretation.
        char uri[3 * PATH_MAX + 32] = "file:";
        char *next = uri + 5;
        for (const unsigned char *b = (const unsigned char *)p; *b; ++b) {
            if (*b == '%' || *b == '?' || *b == '#') {
                snprintf(next, 4, "%%%02X", *b);
                next += 3;
            } else *next++ = *b;
        }
        strcpy(next, "?immutable=1");
        if (sqlite3_open_v2(uri, &db[0], flags | SQLITE_OPEN_URI, NULL) != SQLITE_OK) return 0;
    }
    return sqlite3_db_config(db[0], SQLITE_DBCONFIG_TRUSTED_SCHEMA, 0, NULL) == SQLITE_OK;
}

int32_t inn_open(int32_t slot, const char *s, size_t n, int32_t create) {
    char p[PATH_MAX], side[PATH_MAX + 10];
    if (slot < 0 || slot >= 4 || db[slot] || !name(p, s, n) ||
        !secure_file(p, create)) return 0;
    const char *tails[] = {"-journal", "-wal", "-shm"};
    for (int i = 0; i < 3; i++) {
        strcpy(side, p);
        strcat(side, tails[i]);
        if (!secure_file(side, 1)) return 0;
    }
    int flags = SQLITE_OPEN_READWRITE | SQLITE_OPEN_NOFOLLOW;
    if (create) flags |= SQLITE_OPEN_CREATE;
    if (sqlite3_open_v2(p, &db[slot], flags, NULL) != SQLITE_OK) return 0;
    sqlite3_db_config(db[slot], SQLITE_DBCONFIG_TRUSTED_SCHEMA, 0, NULL);
    sqlite3_busy_timeout(db[slot], 1500);
    return 1;
}

void inn_done(void) {
    sqlite3_finalize(stmt);
    stmt = NULL;
}

// Publish a staged clone or fully initialized marker without ever replacing
// an existing directory, symlink or another pool's marker.
int32_t inn_publish(const char *from, size_t fn, const char *to, size_t tn) {
    char src[PATH_MAX], dst[PATH_MAX];
    return name(src, from, fn) && name(dst, to, tn) &&
           !renameat2(AT_FDCWD, src, AT_FDCWD, dst, RENAME_NOREPLACE);
}

void inn_close_slot(int32_t slot) {
    if (slot < 0 || slot >= 4) return;
    sqlite3_close(db[slot]); // also rolls back any uncommitted transaction
    db[slot] = NULL;
    if (slot == 1 && probe >= 0) {
        close(probe);
        probe = -1;
    }
}

void inn_close_all(void) {
    inn_done();
    for (int i = 0; i < 4; i++) inn_close_slot(i);
}

int32_t inn_prepare(int32_t slot, const char *s, size_t n, uint64_t count) {
    if (slot < 0 || slot >= 4 || !db[slot] || stmt || !n || n > INT_MAX) return 0;
    const char *tail;
    return sqlite3_prepare_v2(db[slot], s, (int)n, &stmt, &tail) == SQLITE_OK &&
           stmt && tail == s + n && (uint64_t)sqlite3_bind_parameter_count(stmt) == count;
}

int32_t inn_bind(uint64_t index, const char *s, size_t n) {
    if (!stmt || index > INT_MAX || n > INT_MAX || (n && memchr(s, 0, n))) return 0;
    return sqlite3_bind_text(stmt, (int)index, n ? s : "", (int)n, SQLITE_TRANSIENT) == SQLITE_OK;
}

// One result row or no rows. Busy has a distinct code from SQL failure.
int32_t inn_step(void) {
    int rc = sqlite3_step(stmt);
    if (rc == SQLITE_ROW) return sqlite3_column_count(stmt);
    if (rc == SQLITE_DONE) return 0;
    return rc == SQLITE_BUSY || rc == SQLITE_LOCKED ? -2 : -1;
}

int32_t inn_column(int32_t i, char *out, size_t size) {
    if (!stmt || i < 0 || i >= sqlite3_column_count(stmt)) return -1;
    const unsigned char *p = sqlite3_column_text(stmt, i);
    if (!p) return sqlite3_column_type(stmt, i) == SQLITE_NULL ? 0 : -1;
    int len = sqlite3_column_bytes(stmt, i);
    if (memchr(p, 0, len)) return -1;
    if (len && (size_t)len <= size) memcpy(out, p, len);
    return len;
}

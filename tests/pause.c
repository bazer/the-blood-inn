// Test-only interposition. Observe one statement in a specified fixture registry.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <signal.h>
#include <sqlite3.h>
#include <stdlib.h>
#include <string.h>

int sqlite3_step(sqlite3_stmt *stmt) {
    static int hits;
    int (*step)(sqlite3_stmt *) = dlsym(RTLD_NEXT, "sqlite3_step");
    const char *sql = sqlite3_sql(stmt);
    const char *registry = getenv("STOP_REGISTRY");
    const char *target = getenv("STOP_SQL");
    const char *number = getenv("STOP_NUMBER");
    if (!registry || !sql || !number) return step(stmt);
    int event = getenv("FAIL_EVENT") != NULL;
    int match = event ? !strncmp(sql, "INSERT INTO events(", strlen("INSERT INTO events(")) :
                target ? !strcmp(sql, target) : !strncasecmp(sql, "COMMIT", 6);
    if (!match) return step(stmt);
    const char *path = sqlite3_db_filename(sqlite3_db_handle(stmt), "main");
    if (!path || strcmp(path, registry) || ++hits != atoi(number)) return step(stmt);
    if (event || getenv("FAIL_COMMIT")) return SQLITE_IOERR;
    if (getenv("STOP_BEFORE")) raise(SIGSTOP);
    int result = step(stmt);
    if (result == SQLITE_DONE) raise(SIGSTOP);
    return result;
}

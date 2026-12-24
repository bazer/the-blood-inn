// Test-only interposition. Observe one statement in a specified fixture registry.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <signal.h>
#include <sqlite3.h>
#include <stdlib.h>
#include <string.h>

int sqlite3_step(sqlite3_stmt *stmt) {
    static int commits;
    int (*step)(sqlite3_stmt *) = dlsym(RTLD_NEXT, "sqlite3_step");
    const char *sql = sqlite3_sql(stmt);
    const char *registry = getenv("STOP_REGISTRY");
    const char *target = getenv("STOP_SQL");
    if (registry && sql && (target ? !strcmp(sql, target) : !strncasecmp(sql, "COMMIT", 6))) {
        const char *path = sqlite3_db_filename(sqlite3_db_handle(stmt), "main");
        if (path && !strcmp(path, registry) && ++commits == atoi(getenv("STOP_NUMBER"))) {
            if (getenv("FAIL_COMMIT"))
                return SQLITE_IOERR;
            if (getenv("STOP_BEFORE"))
                raise(SIGSTOP);
            int result = step(stmt);
            if (result == SQLITE_DONE)
                raise(SIGSTOP);
            return result;
        }
    }
    return step(stmt);
}

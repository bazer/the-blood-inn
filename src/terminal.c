// Linux terminal, locale and zoneinfo bindings for the single-threaded CLI.
#define _GNU_SOURCE
#include <errno.h>
#include <locale.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <termios.h>
#include <time.h>
#include <unistd.h>
#include <wchar.h>

static struct termios original;
static const int interrupts[] = {SIGINT, SIGTERM, SIGHUP, SIGQUIT, SIGTSTP};
static struct sigaction previous[5];
static unsigned handlers;
static volatile sig_atomic_t stopped;

static void stop(int sig) { stopped = sig; }

int32_t inn_tty(int32_t fd) { return isatty(fd); }

uint64_t inn_dimension(int32_t height) {
    struct winsize sz = {0};
    ioctl(1, TIOCGWINSZ, &sz);
    return height ? (sz.ws_row ? sz.ws_row : 24) : (sz.ws_col ? sz.ws_col : 120);
}

void inn_restore(void) {
    while (tcsetattr(0, TCSANOW, &original) && errno == EINTR) {}
    while (handlers) {
        handlers--;
        sigaction(interrupts[handlers], &previous[handlers], NULL);
    }
}

int32_t inn_raw(void) {
    if (tcgetattr(0, &original)) return 0;
    struct termios raw = original;
    raw.c_lflag &= ~(ICANON | ECHO | ISIG | IEXTEN);
    raw.c_iflag &= ~(IXON | ICRNL);
    raw.c_cc[VMIN] = 1;
    raw.c_cc[VTIME] = 0;
    struct sigaction sa = {.sa_handler = stop};
    sigemptyset(&sa.sa_mask);
    stopped = 0;
    for (; handlers < sizeof interrupts / sizeof *interrupts; handlers++) {
        if (sigaction(interrupts[handlers], &sa, &previous[handlers])) {
            inn_restore();
            return 0;
        }
    }
    if (tcsetattr(0, TCSANOW, &raw)) {
        inn_restore();
        return 0;
    }
    return 1;
}

int32_t inn_key(int32_t ms) {
    struct pollfd fd = { .fd = 0, .events = POLLIN };
    unsigned char key;
    if (stopped) return -1;
    int rc = poll(&fd, 1, ms);
    if (stopped || rc < 0) return -1;
    if (!rc) return 0;
    return read(0, &key, 1) == 1 ? key : -1;
}

int32_t inn_cells(uint32_t c) {
    static locale_t utf8;
    if (!utf8) utf8 = newlocale(LC_CTYPE_MASK, "C.UTF-8", NULL);
    locale_t old = uselocale(utf8);
    int width = wcwidth((wchar_t)c);
    uselocale(old);
    return width;
}

int32_t inn_zone(const char *s, size_t n) {
    char path[512] = ":/usr/share/zoneinfo/";
    size_t off = strlen(path);
    if (!n || n >= sizeof(path) - off || memchr(s, 0, n)) return 0;
    memcpy(path + off, s, n);
    if (strstr(path, "..") || access(path + 1, R_OK) || setenv("TZ", path, 1)) return 0;
    tzset();
    return 1;
}

int32_t inn_stamp(uint64_t ms, char *out, size_t n) {
    time_t at = ms / 1000;
    struct tm tm;
    return localtime_r(&at, &tm) && strftime(out, n, "%m-%d %H:%M:%S", &tm) == 14;
}

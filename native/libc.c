/* Freestanding services used by the network libraries. No hosted C library. */
#include "net.h"
#include "lwip/mem.h"
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <time.h>

extern int __wasi_clock_time_get(int id, uint64_t precision, uint64_t *ns);
extern void dos_trap(void) __attribute__((noreturn));

static uint64_t clock_ns(int id) {
    uint64_t ns;
    if (__wasi_clock_time_get(id, 1, &ns))
        dos_trap();
    return ns;
}

uint32_t sys_now(void) { return clock_ns(1) / 1000000; }

time_t time(time_t *out) {
    time_t t = clock_ns(0) / 1000000000;
    if (out)
        *out = t;
    return t;
}

static int leap(int y) { return y % 4 == 0 && (y % 100 || y % 400 == 0); }

struct tm *gmtime_r(const time_t *t, struct tm *out) {
    static const unsigned char days[] = {31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31};
    if (*t < 0 || *t >= 4102444800LL)
        return NULL;
    uint32_t seconds = *t, day = seconds / 86400;
    memset(out, 0, sizeof *out);
    out->tm_sec = seconds % 60;
    out->tm_min = seconds / 60 % 60;
    out->tm_hour = seconds / 3600 % 24;
    out->tm_wday = (day + 4) % 7;
    unsigned year = 1970, month = 0;
    while (day >= 365 + leap(year)) {
        day -= 365 + leap(year);
        year++;
    }
    out->tm_year = year - 1900;
    out->tm_yday = day;
    for (; month < 12; ++month) {
        unsigned span = days[month] + (month == 1 && leap(year));
        if (day < span)
            break;
        day -= span;
    }
    out->tm_mon = month;
    out->tm_mday = day + 1;
    return out;
}

/* Share lwIP's coalescing allocator. Store a size for libssh2 realloc. */
void *malloc(size_t size) {
    if (size > MEM_SIZE - 8)
        return NULL;
    size_t *base = mem_malloc(size + 8);
    if (!base)
        return NULL;
    *base = size;
    return base + 2;
}

void free(void *p) {
    if (p)
        mem_free((size_t *)p - 2);
}

void *calloc(size_t count, size_t size) {
    if (size && count > SIZE_MAX / size)
        return NULL;
    void *p = malloc(count * size);
    if (p)
        memset(p, 0, count * size);
    return p;
}

void *realloc(void *old, size_t size) {
    if (!old)
        return malloc(size);
    if (!size) {
        free(old);
        return NULL;
    }
    void *p = malloc(size);
    if (!p)
        return NULL;
    size_t before = ((size_t *)old)[-2];
    memcpy(p, old, before < size ? before : size);
    free(old);
    return p;
}

void abort(void) { dos_trap(); }
void __assert_fail(const char *expr, const char *file, unsigned line, const char *name) {
    dos_trap();
}

size_t strlen(const char *s) {
    const char *p = s;
    while (*p)
        ++p;
    return p - s;
}

int strncmp(const char *s, const char *t, size_t n) {
    while (n && *s && *s == *t) {
        s++;
        t++;
        n--;
    }
    return n ? (unsigned char)*s - (unsigned char)*t : 0;
}
int strcmp(const char *s, const char *t) { return strncmp(s, t, SIZE_MAX); }
void *memchr(const void *s, int c, size_t n) {
    const unsigned char *p = s;
    while (n--) {
        if (*p == (unsigned char)c)
            return (void *)p;
        p++;
    }
    return NULL;
}
char *strchr(const char *s, int c) { return memchr(s, c, strlen(s) + 1); }
char *strstr(const char *s, const char *needle) {
    size_t n = strlen(needle);
    if (!n)
        return (char *)s;
    for (; *s; ++s)
        if (!strncmp(s, needle, n))
            return (char *)s;
    return NULL;
}
int tolower(int c) { return c >= 'A' && c <= 'Z' ? c + 32 : c; }
int isxdigit(int c) { return (c >= '0' && c <= '9') || (tolower(c) >= 'a' && tolower(c) <= 'f'); }

/* libssh2 uses our nonblocking callbacks. Refuse fallback stdio, socket
 * and file-based key loading. All credentials come from Blood buffers. */
FILE *const stderr = NULL;
FILE *fopen(const char *path, const char *mode) { return NULL; }
int fclose(FILE *file) { return EOF; }
int fprintf(FILE *file, const char *fmt, ...) { return -1; }
size_t fread(void *p, size_t size, size_t n, FILE *f) { return 0; }
int fseek(FILE *f, long offset, int whence) { return -1; }
long ftell(FILE *f) { return -1; }
void setbuf(FILE *f, char *buf) {}
ssize_t recv(int fd, void *p, size_t n, int flags) {
    errno = ENOSYS;
    return -1;
}
ssize_t send(int fd, const void *p, size_t n, int flags) {
    errno = ENOSYS;
    return -1;
}
int poll(struct pollfd *fds, nfds_t n, int timeout) {
    errno = ENOSYS;
    return -1;
}
int fcntl(int fd, int cmd, ...) {
    if (cmd == F_GETFL)
        return O_NONBLOCK;
    return cmd == F_SETFL ? 0 : -1;
}

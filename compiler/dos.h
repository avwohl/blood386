/* Shared ABI with src/blood386/dos.asm. The argument vector has 8-byte slots. */
#pragma once
#include <stdint.h>
#include <stddef.h>

typedef uint64_t Value;
typedef uint64_t *Argv;
extern int open(const char *, int);
extern int close(int);
extern int __wasi_fd_read(int, const void *, int, unsigned *);
extern int __wasi_fd_write(int, const void *, int, unsigned *);
extern void __wasi_proc_exit(int) __attribute__((noreturn));
extern void dos_trap(void) __attribute__((noreturn));
extern int __wasi_clock_time_get(int, uint64_t, uint64_t *);
extern int usleep(int);
extern int printf(const char *, ...);
extern int dprintf(int, const char *, ...);
extern void *memcpy(void *, const void *, size_t);

static inline char *arg(Argv args, int i) { return (char *)(uintptr_t)args[i]; }

static inline unsigned length(const char *p) {
    unsigned n = 0;
    while (p[n]) ++n;
    return n;
}

static inline int read_some(int fd, char *buf, unsigned size) {
    struct { char *base; unsigned size; } vec = {buf, size};
    unsigned n;
    return __wasi_fd_read(fd, &vec, 1, &n) ? -1 : (int)n;
}

static inline int write_all(int fd, const char *buf, unsigned size) {
    while (size) {
        struct { const char *base; unsigned size; } vec = {buf, size};
        unsigned n;
        if (__wasi_fd_write(fd, &vec, 1, &n) || !n) return -1;
        size -= n;
        buf += n;
    }
    return 0;
}

int *__errno_location(void) {
    static int error;
    return &error;
}

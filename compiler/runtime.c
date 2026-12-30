/* Runtime linked into programs produced by BLOOD.EXE. Calls from generated
 * code use cdecl with the last source argument nearest the return address. */
#include "dos.h"
#include "abi.h"

static Argv arguments;
static unsigned count;
static char arena[2 << 20];
static unsigned used;
extern Value generated(void);
extern char dos_heap_end[];

int main(int argc, Argv argv) {
    count = argc - 1;
    arguments = argv + 1;
    return (int)generated();
}

static void io_error(void) {
    dprintf(2, "Blood I/O error\r\n");
    __wasi_proc_exit(1);
}

static char *alloc(unsigned size) {
    if (size > sizeof arena - used) dos_trap();
    char *p = arena + used;
    used += size;
    return p;
}

static Value span(const char *p, unsigned size) {
    return (Value)size << 32 | (uintptr_t)p;
}

static char *ptr(Value s) { return (char *)(uintptr_t)s; }
static unsigned len(Value s) { return s >> 32; }

void rt_stack(void) {
    char top;
    if ((uintptr_t)&top < (uintptr_t)dos_heap_end + 16384) dos_trap();
}

Value rt_args(void) { return span((char *)arguments, count); }

Value rt_index(Value index, Value seq, int type) {
    if (index >= len(seq)) dos_trap();
    if (type == ARGS) {
        char *p = arg((Argv)ptr(seq), index);
        return span(p, length(p));
    }
    return (unsigned char)ptr(seq)[index];
}

Value rt_write(int fd, Value text) {
    if (write_all(fd, ptr(text), len(text))) io_error();
    return 0;
}

Value rt_concat(Value b, Value a) {
    if (!len(a)) return b;
    if (!len(b)) return a;
    unsigned size = len(a) + len(b);
    char *p = alloc(size);
    memcpy(p, ptr(a), len(a));
    memcpy(p + len(a), ptr(b), len(b));
    return span(p, size);
}

Value rt_show(int type, Value n) {
    if (type == BOOL) return n ? span("true", 4) : span("false", 5);
    char *end = alloc(21) + 21, *p = end;
    int negative = is_signed(type) && (int64_t)n < 0;
    if (negative) n = -n;
    do {
        *--p = '0' + n % 10;
        n /= 10;
    } while (n);
    if (negative) *--p = '-';
    return span(p, end - p);
}

/* Return success separately so ?? evaluates its fallback only on failure. */
int rt_parse(int type, Value text, Value *result) {
    char *s = ptr(text);
    unsigned n = len(text);
    int neg = n && *s == '-' && is_signed(type);
    Value limit = maximum(type) + neg, v = 0;
    unsigned i = neg;
    if (i == n) return 0;
    for (; i < n; ++i) {
        unsigned digit = (unsigned char)s[i] - '0';
        if (digit > 9 || v > (limit - digit) / 10) return 0;
        v = v * 10 + digit;
    }
    *result = neg ? -v : v;
    return 1;
}

static Value narrow(Value v, int type) {
    unsigned shift = 64 - width(type);
    v <<= shift;
    return is_signed(type) ? (Value)((int64_t)v >> shift) : v >> shift;
}

static Value checked(int type, Value v) {
    if (narrow(v, type) != v) dos_trap();
    return v;
}

Value rt_convert(int type, int from, Value v) {
    if (is_signed(from) != is_signed(type) && (int64_t)v < 0) dos_trap();
    return checked(type, v);
}

Value rt_binary(int op, int type, Value b, Value a) {
    int sign = type >= I8 && is_signed(type);
    int64_t x = a, y = b;
    if (type == STR) {
        int same = len(a) == len(b);
        for (unsigned i = 0; same && i < len(a); ++i)
            same = ptr(a)[i] == ptr(b)[i];
        return op == EQ ? same : !same;
    }
    Value v;
    switch (op) {
    case EQ: return a == b;
    case NE: return a != b;
    case LT: return sign ? x < y : a < b;
    case LE: return sign ? x <= y : a <= b;
    case GT: return sign ? x > y : a > b;
    case GE: return sign ? x >= y : a >= b;
    case NEG: a = 0; /* fall through */
    case SUB:
        v = a - b;
        if (sign ? ((a ^ b) & (v ^ a)) >> 63 : a < b) dos_trap();
        break;
    case ADD:
        v = a + b;
        if (sign ? ((v ^ b) & (v ^ a)) >> 63 : v < a) dos_trap();
        break;
    case MUL: {
        Value lhs = sign && x < 0 ? -a : a, rhs = sign && y < 0 ? -b : b;
        Value limit = maximum(type) + (sign && ((x ^ y) < 0));
        if (rhs && lhs > limit / rhs) dos_trap();
        return a * b;
    }
    case DIV: case REM:
        if (!b || (sign && a == ~maximum(type) && y == -1)) dos_trap();
        if (sign) return op == DIV ? x / y : x % y;
        return op == DIV ? a / b : a % b;
    case BAND: return a & b;
    case BOR: return a | b;
    case BXOR: return a ^ b;
    case INV: return narrow(~b, type);
    case SHL: case SHR:
        if (b >= (unsigned)width(type)) dos_trap();
        if (op == SHL) return narrow(a << b, type);
        return sign ? (Value)(x >> b) : a >> b;
    default: dos_trap();
    }
    return checked(type, v);
}

Value rt_read(Value *buffer) {
    int room = sizeof arena - used;
    if (!room) dos_trap();
    int n = read_some(0, arena + used, room);
    if (n < 0) io_error();
    Value chunk = span(alloc(n), n);
    if (len(*buffer) && ptr(*buffer) + len(*buffer) == ptr(chunk))
        *buffer = span(ptr(*buffer), len(*buffer) + n);
    else
        *buffer = rt_concat(chunk, *buffer);
    return n;
}

static int file(Value path, int flags) {
    char name[128];
    if (len(path) >= sizeof name) io_error();
    for (unsigned i = 0; i < len(path); ++i) {
        if (!ptr(path)[i]) io_error();
        name[i] = ptr(path)[i];
    }
    name[len(path)] = 0;
    int fd = open(name, flags);
    if (fd < 0) io_error();
    return fd;
}

Value rt_open(int flags, Value path) { return file(path, flags); }

Value rt_close(Value fd) {
    close(fd);
    return 0;
}

Value rt_save(Value text, Value fd) { return rt_write(fd, text); }

Value rt_load(Value path) {
    int fd = file(path, 0);
    unsigned start = used;
    for (;;) {
        if (used == sizeof arena) dos_trap();
        int n = read_some(fd, arena + used, sizeof arena - used);
        if (n < 0) io_error();
        if (!n) break;
        used += n;
    }
    close(fd);
    return span(arena + start, used - start);
}

Value rt_clock(int id) {
    Value ns;
    if (__wasi_clock_time_get(id, 0, &ns)) io_error();
    return ns;
}

Value rt_sleep(Value ms) {
    while (ms) {
        unsigned step = ms > 500 ? 500 : (unsigned)ms;
        usleep(step * 1000);
        ms -= step;
    }
    return 0;
}

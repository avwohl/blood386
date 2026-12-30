/* Every value occupies one 64-bit stack slot. Strings are (pointer, length). */
#pragma once
enum Type {
    VOID, BOOL, STR, ARGS, BYTES, FILE_HANDLE, TIME, DURATION,
    I8, U8, I16, U16, I32, U32, I64, U64, LITERAL
};
enum Op {
    EQ, NE, LT, LE, GT, GE, ADD, SUB, MUL, DIV, REM,
    SHL, SHR, BAND, BXOR, BOR, NEG, INV
};
static inline int is_signed(int type) { return (type - I8) % 2 == 0; }
static inline int width(int type) { return 8 << ((type - I8) / 2); }
static inline uint64_t maximum(int type) {
    return UINT64_MAX >> (64 - width(type) + is_signed(type));
}

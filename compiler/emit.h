/* 386 code generator. EDX:EAX holds the result of an expression. Locals
 * live below EBP, arguments above it. Both occupy eight bytes each. */
#pragma once
struct Layout {
    unsigned char *header;
    int size, names, capacity;
};
#include "program.h"

static unsigned char code[CAPACITY];
static int pc;

static void emit(unsigned byte) {
    if (pc == CAPACITY) error("generated program exceeds 128 KiB");
    code[pc++] = byte;
}
static void word(uint32_t n) {
    for (int i = 0; i < 4; ++i) {
        emit(n);
        n >>= 8;
    }
}
static void patch(int site, unsigned n) { memcpy(&code[site], &n, 4); }
static void resolve(int site, int target) { patch(site, target - site - 4); }
static void here(int site) { resolve(site, pc); }

static int branch(int opcode) {
    emit(opcode);
    word(0);
    return pc - 4;
}
static int jump(void) { return branch(0xe9); }
static int condition(int when_true) {
    emit(0x85); emit(0xc0); /* test eax,eax */
    emit(0x0f);
    return branch(when_true ? 0x85 : 0x84);
}
static void drop(int bytes) {
    if (bytes) { emit(0x81); emit(0xc4); word(bytes); }
}
static void call(int address, int bytes) {
    resolve(branch(0xe8), address);
    drop(bytes);
}
static void push(int n) { emit(0x68); word(n); }
static void save(void) { emit(0x52); emit(0x50); }
static void literal(Value n) {
    emit(0xb8); word(n);
    emit(0xba); word(n >> 32);
}
static void string_data(Token part) {
    /* CALL over literal bytes. The pushed return address is their pointer. */
    emit(0xe8); word(part.size);
    for (unsigned i = 0; i < part.size; ++i) emit(part.p[i]);
    emit(0x58);
    emit(0xba); word(part.size);
}
static void address(int offset) {
    emit(0x8d); emit(0x85); word(offset); /* lea eax,[ebp+offset] */
}
static void load(int offset) {
    emit(0x8b); emit(0x85); word(offset);
    emit(0x8b); emit(0x95); word(offset + 4);
}
static void store(int offset) {
    emit(0x89); emit(0x85); word(offset);
    emit(0x89); emit(0x95); word(offset + 4);
}
static void size_of_span(void) {
    emit(0x89); emit(0xd0); /* mov eax,edx */
    emit(0x31); emit(0xd2); /* xor edx,edx */
}
static void binary(int op, int type) {
    save();
    push(type);
    push(op);
    call(rt_binary, 24);
}
static int prologue(void) {
    emit(0x55); emit(0x89); emit(0xe5);  /* push ebp; mov ebp,esp */
    call(rt_stack, 0);
    emit(0x81); emit(0xec); word(0);     /* sub esp,frame_size */
    return pc - 4;
}
static void epilogue(void) { emit(0xc9); emit(0xc3); } /* leave; ret */

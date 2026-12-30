/* Native single-file Blood compiler for FreeDOS. First collect signatures,
 * then type-check bodies and emit 386 code, resolving forward calls last. */
#include "dos.h"
#include "abi.h"
#include "lexer.h"
#include "emit.h"

#define LIMIT(a) (int)(sizeof(a) / sizeof((a)[0]))
#define MAX_ARGS 16
enum Effect { STDIO = 1, ENV = 2, FS = 4, CLOCK = 8, IO_ERROR = 16, MALFORMED = 32 };
typedef struct {
    Token id;
    int type, offset;
} Local;
typedef struct {
    Token id;
    Local args[MAX_ARGS];
    int argc, result, effects, body, address;
} Function;
static Function functions[256], *current;
static int nfunctions, entry = -1;
static struct { int site, fn; } calls[4096];
static int ncalls;
static Local locals[256];
static int nlocals, frame, depth, defers[256], ndefer, provider;

static int expr(int precedence, int hint);
static int block(int hint);
static int conditional(int hint);

static void enter(void) {
    if (++depth > DEPTH_MAX) error("expression or block too deeply nested");
}
static int number_type(Token id) {
    const char *types[] = {"i8","u8","i16","u16","i32","u32","i64","u64"};
    for (int i = 0; i < LIMIT(types); ++i)
        if (equals(id, types[i])) return I8 + i;
    return VOID;
}
static int type_name(void) {
    int type = number_type(tok);
    if (type) { ++pos; return type; }
    if (take("str")) return STR;
    if (take("bool")) return BOOL;
    error("unsupported type");
}
static int numeric(int type) { return type >= I8 && type <= LITERAL; }
static int concrete(int type) { return type == LITERAL ? I64 : type; }
static int unify(int a, int b) {
    if (a == b) return a;
    if (a == LITERAL && numeric(b)) return b;
    if (b == LITERAL && numeric(a)) return a;
    error("type mismatch");
}
static void check(int actual, int wanted) {
    unify(actual, wanted);
    if (actual == LITERAL && wanted != I64 && wanted != LITERAL) {
        save(); push(I64); push(wanted); call(rt_convert, 16);
    }
}
static int effects(int failures) {
    int bits = 0;
    need("{");
    while (!take("}")) {
        need("std"); need(".");
        if (failures && take("Malformed")) bits |= MALFORMED;
        else {
            need("sys"); need(".");
            if (failures) { need("IoError"); bits |= IO_ERROR; }
            else if (take("Stdio")) bits |= STDIO;
            else if (take("Env")) bits |= ENV;
            else if (take("Fs")) bits |= FS;
            else if (take("Clock")) bits |= CLOCK;
            else error("unsupported service");
        }
        if (!at("}")) need(",");
    }
    return bits;
}
static void require(int bits) {
    if (bits & ~current->effects) error("missing service in needs or error in fails");
}
static void propagate(int bits) {
    require(bits);
    if (bits & (IO_ERROR | MALFORMED)) need("?");
}
static int find_function(Token id) {
    for (int i = 0; i < nfunctions; ++i)
        if (same(id, functions[i].id)) return i;
    return -1;
}
static void skip_body(void) {
    need("{");
    int level = 1;
    while (level) {
        if (tok.kind == END) error("unterminated block");
        if (take("{")) ++level;
        else if (take("}")) --level;
        else ++pos;
    }
}
static void declarations(void) {
    need("namespace");
    name();
    while (take(".")) name();
    while (tok.kind != END) {
        if (take("test")) {
            if (tok.kind != QUOTE) error("expected test name");
            ++pos;
            if (tok.kind == TEXT) ++pos;
            if (tok.kind != FINISH) error("expected plain test name");
            ++pos;
            skip_body();
            continue;
        }
        int public = take("pub");
        if (!public) take("priv");
        need("fn");
        if (nfunctions == LIMIT(functions)) error("too many functions");
        Function *f = &functions[nfunctions];
        f->id = name();
        if (find_function(f->id) >= 0) error("duplicate function");
        ++nfunctions;
        need("(");
        while (!take(")")) {
            if (f->argc == MAX_ARGS) error("too many parameters");
            Local *param = &f->args[f->argc++];
            param->id = name();
            need(":");
            param->type = type_name();
            if (!at(")")) need(",");
        }
        if (take("->")) f->result = type_name();
        if (take("needs")) f->effects = effects(0);
        if (take("fails")) f->effects |= effects(1);
        if (equals(f->id, "main")) {
            if (!public || f->argc || (f->result && f->result != U8))
                error("expected pub fn main() returning nothing or u8");
            entry = nfunctions - 1;
        }
        f->body = pos;
        skip_body();
    }
    if (entry < 0) error("missing pub fn main()");
}

static int slot(void) {
    if (frame == 8192) error("function needs too many locals");
    return -(frame += 8);
}
static Local *lookup(Token id) {
    for (int i = nlocals - 1; i >= 0; --i)
        if (same(locals[i].id, id)) return &locals[i];
    error_at(id.line, "unknown variable");
}
static void bind(Token id, int type, int offset) {
    if (!type) error("expected a value");
    if (equals(id, "_")) return;
    if (nlocals == LIMIT(locals)) error("too many local variables");
    for (int i = 0; i < nlocals; ++i)
        if (same(locals[i].id, id)) error_at(id.line, "duplicate local name");
    locals[nlocals++] = (Local){id, concrete(type), offset};
}
static void define(Token id, int type) {
    int offset = slot();
    bind(id, type, offset);
    store(offset);
}
static void argument(int type) { check(expr(1, type), type); }

static int user_call(Token id) {
    int fn = find_function(id);
    if (fn < 0) error_at(id.line, "unknown function");
    Function *f = &functions[fn];
    need("(");
    for (int i = 0; i < f->argc; ++i) {
        if (i) need(",");
        argument(f->args[i].type);
        save();
    }
    need(")");
    propagate(f->effects);
    if (ncalls == LIMIT(calls)) error("too many calls");
    calls[ncalls].fn = fn;
    calls[ncalls++].site = branch(0xe8);
    drop(f->argc * 8);
    return f->result;
}

static int parse_integer(int hint, int negative) {
    Token t = tokens[pos++];
    unsigned i = 0, base = 10;
    if (t.size > 2 && t.p[0] == '0') {
        if (t.p[1] == 'x') { base = 16; i = 2; }
        else if (t.p[1] == 'b') { base = 2; i = 2; }
    }
    Value n = 0;
    unsigned digits = 0;
    while (i < t.size) {
        char c = t.p[i];
        if (c == '_') { ++i; continue; }
        unsigned d;
        if (digit(c)) d = c - '0';
        else if (base == 16 && (c | 32) >= 'a' && (c | 32) <= 'f') d = (c | 32) - 'a' + 10;
        else break;
        if (d >= base || n > (UINT64_MAX - d) / base)
            error_at(t.line, "invalid or oversized integer");
        n = n * base + d;
        ++digits;
        ++i;
    }
    if (!digits) error_at(t.line, "expected digits");
    int type = numeric(hint) ? hint : LITERAL;
    if (i < t.size) {
        type = number_type((Token){t.p + i, t.size - i, NAME, t.line});
        if (!type) error_at(t.line, "invalid integer suffix");
    }
    int target = concrete(type);
    if ((negative && !is_signed(target)) || n > maximum(target) + negative)
        error_at(t.line, "integer literal out of range");
    literal(negative ? -n : n);
    return type;
}

static int string_expr(void) {
    ++pos;
    int parts = 0;
    while (tok.kind != FINISH) {
        if (parts++) save();
        Token part = tokens[pos++];
        if (part.kind == TEXT) string_data(part);
        else {
            int type;
            if (part.p[0] == '{') {
                type = expr(1, VOID);
                if (tok.kind != FINISH) error("expected end of interpolation");
                ++pos;
            } else {
                Local *var = lookup(part);
                load(var->offset);
                type = var->type;
            }
            if (type != STR) {
                if (!numeric(type) && type != BOOL) error("cannot format this value");
                save(); push(concrete(type)); call(rt_show, 12);
            }
        }
        if (parts > 1) { save(); call(rt_concat, 16); }
    }
    if (!parts) literal(0);
    ++pos;
    return STR;
}

/* The DOS services operate on the same slices, argument slots and handles
 * as the compiler. A failed I/O operation propagates out of main. */
static int std_call(void) {
    need(".");
    if (take("tasks")) {
        if (!provider) error("missing task provider");
        need("."); need("Tasks"); need("."); need("width"); need("("); need(")");
        literal(1);
        return U64;
    }
    if (take("os")) {
        need("."); need("args"); need("("); need(")");
        require(ENV);
        call(rt_args, 0);
        return ARGS;
    }
    if (take("bytes")) {
        need("."); need("Bytes"); need("."); need("new"); need("("); need(")");
        literal(0);
        return BYTES;
    }
    if (take("num")) {
        need(".");
        int type = take("parse_i64") ? I64 : take("parse_u64") ? U64 : VOID;
        if (!type) error("unsupported numeric function");
        need("(");
        int result = slot();
        address(result); emit(0x50);
        argument(STR); save(); push(type); call(rt_parse, 16);
        need(")"); need("??");
        int failed = condition(0);
        load(result);
        int done = jump();
        here(failed);
        argument(type);
        here(done);
        return type;
    }
    if (take("time")) {
        need(".");
        if (take("millis")) {
            need("("); argument(U64); need(")");
            return DURATION;
        }
        need("wall_ns"); need("("); need(")");
        require(CLOCK);
        push(0); call(rt_clock, 4);
        return I64;
    }
    need("sys"); need(".");
    if (take("Clock")) {
        require(CLOCK);
        need(".");
        if (take("now")) {
            need("("); need(")");
            push(1); call(rt_clock, 4);
            return TIME;
        }
        need("sleep"); need("("); argument(DURATION); need(")");
        save(); call(rt_sleep, 8);
        return VOID;
    }
    if (take("Fs")) {
        need(".");
        int type = VOID;
        if (take("open")) {
            need("("); argument(STR); save(); need(","); need(".");
            if (take("Truncate")) push(0x601);
            else if (take("CreateNew")) push(0xa01);
            else error("unsupported file mode");
            call(rt_open, 12);
            type = FILE_HANDLE;
        } else if (take("read_text")) {
            need("("); argument(STR); save(); call(rt_load, 8);
            type = STR;
        } else {
            need("write_all"); need("("); argument(FILE_HANDLE); save();
            need(","); argument(STR); save(); call(rt_save, 16);
        }
        need(")");
        propagate(FS | IO_ERROR | (type == STR ? MALFORMED : 0));
        return type;
    }
    need("Stdio"); need(".");
    int type = VOID;
    if (take("read_in")) {
        need("("); need("mut");
        Local *var = lookup(name());
        if (var->type != BYTES) error("expected Bytes buffer");
        address(var->offset); emit(0x50); call(rt_read, 4);
        type = U64;
    } else {
        int fd = 1;
        if (take("write_err_bytes") || take("write_err")) fd = 2;
        else if (!take("write_out") && !take("write_out_bytes"))
            error("unsupported Stdio method");
        need("(");
        int text = expr(1, STR);
        if (text != STR && text != BYTES) error("expected text or bytes");
        save(); push(fd); call(rt_write, 12);
    }
    need(")");
    propagate(STDIO | IO_ERROR);
    return type;
}

static int primary(int hint) {
    if (take("(")) {
        int type = expr(1, hint);
        need(")");
        return type;
    }
    if (take("if")) return conditional(hint);
    if (take("true")) { literal(1); return BOOL; }
    if (take("false")) { literal(0); return BOOL; }
    if (take("std")) return std_call();
    if (tok.kind == QUOTE) return string_expr();
    if (tok.kind == NUMBER) return parse_integer(hint, 0);
    if (tok.kind == CHARACTER) {
        literal((unsigned char)tok.p[0]); ++pos;
        return LITERAL;
    }
    if (take("!")) {
        check(expr(11, BOOL), BOOL);
        emit(0x83); emit(0xf0); emit(1); /* xor eax,1 */
        return BOOL;
    }
    if (at("-") || at("~")) {
        int neg = take("-");
        if (!neg) need("~");
        if (neg && tok.kind == NUMBER) return parse_integer(hint, 1);
        push(0); push(0);
        int type = concrete(expr(11, hint));
        if (!numeric(type) || (neg && !is_signed(type))) error("invalid unary operand");
        binary(neg ? NEG : INV, type);
        return type;
    }
    if (tok.kind != NAME) error("expected expression");
    Token id = name();
    if (at("(")) return user_call(id);
    Local *var = lookup(id);
    load(var->offset);
    return var->type;
}

static int index_type(int type) {
    if (type == ARGS) return STR;
    if (type == BYTES || type == STR) return U8;
    error("expected a sequence");
}
static int postfix(int type) {
    while (at(".") || at("[")) {
        if (take("[")) {
            int item = index_type(type);
            push(type); save(); argument(U64); save();
            need("]"); call(rt_index, 20);
            type = item;
        } else {
            need(".");
            Token method = name();
            need("("); need(")");
            if (equals(method, "len") || equals(method, "is_empty")) {
                index_type(type);
                size_of_span();
                type = U64;
                if (equals(method, "is_empty")) {
                    save(); literal(0); binary(EQ, U64);
                    type = BOOL;
                }
            } else if (type == BYTES && equals(method, "view_of")) {
                continue;
            } else if (type == BYTES && equals(method, "to_str")) {
                propagate(MALFORMED);
                type = STR;
            } else if (numeric(type) && method.size > 3 && method.p[0] == 't' &&
                       method.p[1] == 'o' && method.p[2] == '_') {
                method.p += 3; method.size -= 3;
                int from = concrete(type);
                type = number_type(method);
                if (!type) error("unsupported conversion");
                save(); push(from); push(type); call(rt_convert, 16);
            } else error_at(method.line, "unsupported method");
        }
    }
    return type;
}

enum { AND = INV + 1, OR };
static const struct Operator { const char *name; int op, precedence; } operators[] = {
    {"||",OR,1}, {"&&",AND,2}, {"==",EQ,3}, {"!=",NE,3}, {"<",LT,3},
    {"<=",LE,3}, {">",GT,3}, {">=",GE,3}, {"|",BOR,4}, {"^",BXOR,5},
    {"&",BAND,6}, {"<<",SHL,7}, {">>",SHR,7}, {"+",ADD,8}, {"-",SUB,8},
    {"*",MUL,9}, {"/",DIV,9}, {"%",REM,9},
};

static int expr(int precedence, int hint) {
    enter();
    int left = postfix(primary(hint));
    while (tok.kind == SYMBOL) {
        int i = 0;
        while (i < LIMIT(operators) && !at(operators[i].name)) ++i;
        if (i == LIMIT(operators) || operators[i].precedence < precedence) break;
        int op = operators[i].op, next = operators[i].precedence + 1;
        ++pos;
        if (op == AND || op == OR) {
            check(left, BOOL);
            int done = condition(op == OR);
            check(expr(next, BOOL), BOOL);
            here(done);
        } else {
            save();
            int right = expr(next, left);
            int type = concrete(unify(left, right));
            if (!numeric(type) && !(op <= NE && (type == STR || type == BOOL)) &&
                !(op <= GE && type == TIME))
                error("unsupported operands");
            binary(op, type);
            left = op <= GE ? BOOL : type;
        }
    }
    --depth;
    return left;
}

enum { RETURNED = -1 };

static void cleanup(int start) {
    if (ndefer == start) return;
    save();
    for (int i = ndefer; i > start; --i) {
        load(defers[i - 1]); save(); call(rt_close, 8);
    }
    emit(0x58); emit(0x5a);
}
static void result(int type) {
    if (type == RETURNED) return;
    check(type, current->result);
    if (type == VOID) literal(0);
    cleanup(0);
    epilogue();
}
static int conditional(int hint) {
    argument(BOOL);
    int otherwise = condition(0);
    int yes = block(hint);
    if (!take("else")) {
        here(otherwise);
        if (yes != VOID && yes != RETURNED) error("value-producing if needs an else");
        return VOID;
    }
    int done = jump();
    here(otherwise);
    enter();
    int no = take("if") ? conditional(hint) : block(hint);
    --depth;
    here(done);
    if (yes == RETURNED) return no;
    if (no == RETURNED) return yes;
    return unify(yes, no);
}

/* Save ESP at entry so a break inside a partially evaluated expression
 * discards its operands, including arguments for an unfinished call. */
typedef struct Loop {
    int stop, advance, stack, cleanup_from;
    struct Loop *outer;
} Loop;
static Loop *loop;

static void loop_body(int start, int end, int index, int type) {
    Loop state = {0, 0, slot(), ndefer, loop};
    loop = &state;
    emit(0x89); emit(0xa5); word(state.stack); /* mov [ebp+slot],esp */
    int body = block(VOID);
    if (body != VOID && body != RETURNED) error("unexpected value in loop body");
    loop = state.outer;
    if (state.advance) here(state.advance);
    if (index) {
        load(index); save(); literal(1); binary(ADD, type);
        store(index);
    }
    resolve(jump(), start);
    if (end) here(end);
    if (state.stop) here(state.stop);
}
static void loop_jump(int stop) {
    if (!loop) error("expected an enclosing loop");
    cleanup(loop->cleanup_from);
    emit(0x8b); emit(0xa5); word(loop->stack); /* mov esp,[ebp+slot] */
    int *site = stop ? &loop->stop : &loop->advance;
    if (*site) resolve(jump(), *site - 1);
    else *site = jump();
}
static void for_loop(void) {
    Token id = name();
    need("in");
    int before = nlocals;
    int first = expr(1, VOID);
    int seq = 0, limit = slot(), index = slot();
    if (take("..")) {
        if (!numeric(first)) error("expected integer range");
        store(index);
        int last = expr(1, first);
        first = concrete(unify(first, last));
    } else {
        index_type(first);
        seq = slot(); store(seq);
        size_of_span();
    }
    store(limit);
    if (seq) { literal(0); store(index); }
    int start = pc;
    load(index); save(); load(limit);
    binary(LT, seq ? U64 : first);
    int end = condition(0);
    if (seq) {
        push(first); load(seq); save(); load(index); save(); call(rt_index, 20);
        define(id, index_type(first));
    } else bind(id, first, index);
    loop_body(start, end, index, seq ? U64 : first);
    nlocals = before;
}

static void let_statement(void) {
    if (take("(")) {
        if (!provider) error("all requires a task provider");
        Token a = name(); need(","); Token b = name(); need(")");
        need("="); need("all"); need("{");
        int left = expr(1, VOID);
        save(); need(",");
        int right = expr(1, VOID);
        need("}");
        define(b, right);
        emit(0x58); emit(0x5a);
        define(a, left);
        return;
    }
    Token id = name();
    int wanted = take(":") ? type_name() : VOID;
    need("=");
    int type = expr(1, wanted);
    if (wanted) { check(type, wanted); type = wanted; }
    define(id, type);
}
static void assign(void) {
    Local *var = lookup(name());
    if (var->offset > 0 || var->type == FILE_HANDLE) error("cannot assign to this binding");
    if (take("=")) argument(var->type);
    else {
        if (!numeric(var->type)) error("expected numeric variable");
        int op = take("+=") ? ADD : take("-=") ? SUB : take("*=") ? MUL :
                 take("/=") ? DIV : REM;
        if (op == REM) need("%=");
        load(var->offset); save();
        argument(var->type);
        binary(op, var->type);
    }
    store(var->offset);
}
static int statement(int hint) {
    if (take("let")) let_statement();
    else if (take("defer")) {
        require(FS);
        need("std"); need("."); need("sys"); need("."); need("Fs"); need(".");
        need("close_quiet"); need("("); need("move");
        Local *var = lookup(name());
        if (var->type != FILE_HANDLE) error("expected a file handle");
        for (int i = 0; i < ndefer; ++i)
            if (defers[i] == var->offset) error("duplicate close");
        defers[ndefer++] = var->offset;
        need(")");
    } else if (take("assert")) {
        argument(BOOL);
        int ok = condition(1);
        call(dos_trap, 0);
        here(ok);
    } else if (take("return")) {
        result(current->result ? expr(1, current->result) : VOID);
        return RETURNED;
    } else if (at("break") || at("continue")) {
        loop_jump(at("break"));
        ++pos;
        return RETURNED;
    } else if (take("loop")) {
        loop_body(pc, 0, 0, VOID);
    } else if (take("while")) {
        int start = pc;
        argument(BOOL);
        loop_body(start, condition(0), 0, VOID);
    } else if (take("for")) for_loop();
    else if (take("provide")) {
        need("{"); need("std"); need("."); need("tasks"); need("."); need("PoolTasks");
        need("}");
        ++provider;
        int type = block(hint);
        --provider;
        return type;
    } else if (tok.kind == NAME && tokens[pos + 1].kind == SYMBOL &&
               (equals(tokens[pos + 1], "=") || equals(tokens[pos + 1], "+=") ||
                equals(tokens[pos + 1], "-=") || equals(tokens[pos + 1], "*=") ||
                equals(tokens[pos + 1], "/=") || equals(tokens[pos + 1], "%="))) assign();
    else return expr(1, hint);
    return VOID;
}
static int block(int hint) {
    enter();
    need("{");
    int locals_before = nlocals, defers_before = ndefer, type = VOID;
    while (!take("}")) {
        if (type == RETURNED) error("unreachable statement");
        if (type != VOID) error("unexpected value before end of block");
        type = statement(hint);
        if (take(";") && type != RETURNED) type = VOID;
    }
    if (type != RETURNED) cleanup(defers_before);
    nlocals = locals_before;
    ndefer = defers_before;
    --depth;
    return type;
}
static void compile(void) {
    scan(0);
    declarations();
    int start = jump();
    for (int i = 0; i < nfunctions; ++i) {
        current = &functions[i];
        current->address = pc;
        pos = current->body;
        frame = nlocals = 0;
        for (int j = 0; j < current->argc; ++j)
            bind(current->args[j].id, current->args[j].type, 8 * (current->argc - j));
        int size = prologue();
        result(block(current->result));
        patch(size, frame);
    }
    resolve(start, functions[entry].address);
    for (int i = 0; i < ncalls; ++i)
        resolve(calls[i].site, functions[calls[i].fn].address);
}

static int iequal(const char *a, const char *b) {
    while (*a && *b && (*a | 32) == (*b | 32)) { ++a; ++b; }
    return !*a && !*b;
}
static const char *basename(const char *path) {
    const char *base = path;
    for (; *path; ++path)
        if (*path == '\\' || *path == '/' || *path == ':') base = path + 1;
    return base;
}
static int valid_stem(const char *base, unsigned size) {
    if (size <= 4 || size > 12) return 0;
    for (unsigned i = 0; i < size - 4; ++i) {
        char c = base[i];
        if (c <= ' ' || c == '.' || c == '*' || c == '?') return 0;
    }
    return 1;
}
static int fail(const char *message, const char *path) {
    dprintf(2, "BLOOD: %s %s\r\n", message, path);
    return 1;
}
int main(int argc, Argv argv) {
    if (argc != 2 && (argc != 4 || !iequal(arg(argv, 2), "-o"))) {
        printf("Blood386 - FreeDOS Blood subset compiler\r\n"
               "Usage: BLOOD file.BLD [-o output.EXE]\r\n");
        return 2;
    }
    filename = arg(argv, 1);
    const char *base = basename(filename);
    unsigned size = length(base);
    if (size <= 4 || !iequal(base + size - 4, ".bld"))
        return fail("expected a .BLD source file:", filename);
    char output[13];
    if (!valid_stem(base, size)) return fail("use a DOS 8.3 filename:", filename);
    memcpy(output, base, size - 4);
    memcpy(output + size - 4, ".EXE", 5);
    const char *path = argc == 4 ? arg(argv, 3) : output;
    base = basename(path);
    size = length(base);
    if (!valid_stem(base, size) || !iequal(base + size - 4, ".exe") || iequal(base, "blood.exe"))
        return fail("choose an 8.3 EXE name other than BLOOD.EXE:", path);
    int fd = open(filename, 0);
    if (fd < 0) return fail("cannot open", filename);
    unsigned used = 0;
    for (;;) {
        int n = read_some(fd, source + used, SOURCE_MAX + 1 - used);
        if (n < 0) return fail("cannot read", filename);
        if (!n) break;
        used += n;
        if (used > SOURCE_MAX) return fail("source exceeds 64 KiB:", filename);
    }
    close(fd);
    if (used && source[used - 1] == 26) source[--used] = 0;
    if (length(source) != used) return fail("NUL byte in", filename);
    compile();
    fd = open(path, 0x601);
    if (fd < 0) return fail("cannot create", path);
    const struct Layout *layout = layouts;
    while (pc > layout->capacity) ++layout;
    unsigned char *module = layout->header + layout->names;
    module[0] = size - 4;
    for (unsigned i = 0; i < 8; ++i) {
        char c = i < size - 4 ? base[i] : 0;
        module[i + 1] = c >= 'a' && c <= 'z' ? c - 32 : c;
    }
    int bad = write_all(fd, (const char *)stub, sizeof stub) ||
              write_all(fd, (const char *)layout->header, layout->size) ||
              write_all(fd, (const char *)runtime, sizeof runtime) ||
              write_all(fd, (const char *)code, layout->capacity) ||
              write_all(fd, (const char *)suffix, sizeof suffix);
    if (close(fd) || bad) return fail("cannot write", path);
    printf("%s -> %s (%d bytes of code)\r\n", filename, path, pc);
    return 0;
}

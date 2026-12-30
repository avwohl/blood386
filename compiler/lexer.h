/* Lex once so the declaration pass and code generator share source locations.
 * String interpolation re-enters the normal lexer for each braced expression. */
#pragma once
#define SOURCE_MAX 65536
#define DEPTH_MAX 96

enum Kind { END, NAME, NUMBER, SYMBOL, QUOTE, TEXT, INTERPOLATE, FINISH, CHARACTER };
typedef struct {
    const char *p;
    unsigned size;
    int kind, line;
} Token;

static const char *filename;
static char source[SOURCE_MAX + 3], decoded[SOURCE_MAX + 1];
static Token tokens[SOURCE_MAX + 1];
static int ntokens, pos, line = 1, nesting;
static char *cursor = source, *out = decoded;
#define tok tokens[pos]

static void error_at(int where, const char *message) __attribute__((noreturn));
static void error_at(int where, const char *message) {
    dprintf(2, "%s(%d): %s\r\n", filename, where, message);
    __wasi_proc_exit(1);
}

static void error(const char *message) __attribute__((noreturn));
static void error(const char *message) {
    if (tok.kind == NAME || tok.kind == NUMBER || tok.kind == SYMBOL)
        dprintf(2, "%s(%d): %s near '%.*s'\r\n", filename, tok.line, message, tok.size, tok.p);
    else
        error_at(tok.line, message);
    __wasi_proc_exit(1);
}

static int alpha(char c) {
    return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c == '_';
}
static int digit(char c) { return c >= '0' && c <= '9'; }
static int same(Token a, Token b) {
    if (a.size != b.size) return 0;
    for (unsigned i = 0; i < a.size; ++i)
        if (a.p[i] != b.p[i]) return 0;
    return 1;
}
static int equals(Token a, const char *s) {
    return same(a, (Token){s, length(s), NAME, 0});
}
static int at(const char *s) {
    return (tok.kind == NAME || tok.kind == SYMBOL) && equals(tok, s);
}
static int take(const char *s) {
    if (!at(s)) return 0;
    ++pos;
    return 1;
}
static void need(const char *s) {
    if (!take(s)) {
        dprintf(2, "%s(%d): expected '%s'\r\n", filename, tok.line, s);
        __wasi_proc_exit(1);
    }
}
static Token name(void) {
    if (tok.kind != NAME) error("expected an identifier");
    return tokens[pos++];
}
static void token(int kind, const char *p, unsigned n) {
    if (ntokens >= SOURCE_MAX) error_at(line, "too many tokens");
    tokens[ntokens++] = (Token){p, n, kind, line};
}

static char escaped(void) {
    char c = *cursor++;
    if (c != '\\') return c;
    switch (c = *cursor++) {
    case '\\': case '"': case '\'': case '$': return c;
    case 'n': return '\n';
    case 'r': return '\r';
    case 't': return '\t';
    case '0': return 0;
    default: error_at(line, "unsupported escape sequence");
    }
}

static void scan(int interpolation);

static void string_tokens(void) {
    token(QUOTE, cursor++, 1);
    char *start = out;
    while (*cursor != '"') {
        if (!*cursor || *cursor == '\r' || *cursor == '\n')
            error_at(line, "unterminated string");
        if (*cursor != '$') {
            *out++ = escaped();
            continue;
        }
        if (start != out) token(TEXT, start, out - start);
        ++cursor;
        if (*cursor == '{') {
            token(INTERPOLATE, cursor++, 1);
            scan(1);
        } else {
            char *word = cursor;
            if (!alpha(*word)) error_at(line, "expected a name after '$'");
            while (alpha(*cursor) || digit(*cursor)) ++cursor;
            token(INTERPOLATE, word, cursor - word);
        }
        start = out;
    }
    if (start != out) token(TEXT, start, out - start);
    token(FINISH, cursor++, 1);
}

static void scan(int interpolation) {
    if (++nesting > DEPTH_MAX) error_at(line, "string nesting too deep");
    int braces = 0;
    while (*cursor) {
        char *start = cursor;
        char c = *cursor;
        if (c == ' ' || c == '\t' || c == '\r' || c == '\n') {
            line += c == '\n';
            ++cursor;
        } else if (c == '/' && cursor[1] == '/') {
            while (*cursor && *cursor != '\n') ++cursor;
        } else if (c == '"') {
            string_tokens();
        } else if (c == '\'') {
            ++cursor;
            if (!*cursor || *cursor == '\'' || *cursor == '\n')
                error_at(line, "expected character");
            *out = escaped();
            if (*cursor++ != '\'') error_at(line, "expected one byte in character literal");
            token(CHARACTER, out++, 1);
        } else if (alpha(c) || digit(c)) {
            while (alpha(*cursor) || digit(*cursor)) ++cursor;
            token(digit(c) ? NUMBER : NAME, start, cursor - start);
        } else {
            ++cursor;
            if (c == '{') ++braces;
            if (c == '}' && --braces < 0 && interpolation) {
                token(FINISH, start, 1);
                --nesting;
                return;
            }
            if ((c == '-' && *cursor == '>') ||
                (*cursor == '=' && (c == '=' || c == '!' || c == '<' || c == '>' ||
                 c == '+' || c == '-' || c == '*' || c == '/' || c == '%')) ||
                (*cursor == c && (c == '.' || c == '?' || c == '&' || c == '|' ||
                                  c == '<' || c == '>'))) ++cursor;
            token(SYMBOL, start, cursor - start);
        }
    }
    if (interpolation) error_at(line, "unterminated interpolation");
    token(END, cursor, 0);
    --nesting;
}

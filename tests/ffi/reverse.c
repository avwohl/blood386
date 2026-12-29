#include <stddef.h>

int dos_reverse(const unsigned char *input, size_t length, unsigned char *out, size_t capacity) {
    if (capacity < length) return -1;
    for (size_t i = 0; i < length; i++) out[i] = input[length - 1 - i];
    return (int)length;
}

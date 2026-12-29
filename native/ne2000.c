/* Polled NE2000 for the QEMU ne2k_isa test machine, I/O base 300h.
 * Register sequence based on avwohl/freedos_micro_python's DOS port.
 * No IRQ handler or real-mode callback enters the Blood runtime. */
#include <stdint.h>
#include <string.h>

enum {
    BASE = 0x300,
    CR = 0,
    BOUNDARY = 3,
    ISR = 7,
    DATA = 16,
    RESET = 31,
    TX = 0x40,
    FIRST = 0x46,
    STOP = 0x80,
};

static inline uint8_t in(unsigned reg) {
    uint8_t value;
    __asm__ volatile("inb %w1, %0" : "=a"(value) : "d"(BASE + reg));
    return value;
}

static inline void out(unsigned reg, uint8_t value) {
    __asm__ volatile("outb %0, %w1" ::"a"(value), "d"(BASE + reg));
}

static int wait_status(uint8_t mask) {
    for (unsigned i = 0; i < 100000; ++i) {
        unsigned flags = in(ISR) & mask;
        if (flags)
            return flags;
    }
    return 0;
}

/* Word-wide remote DMA. Every caller supplies an even-sized staging buffer. */
static int dma(unsigned address, void *buf, unsigned length, int send) {
    unsigned count = (length + 1) / 2;
    out(ISR, 0x40);
    out(10, count * 2);
    out(11, count >> 7);
    out(8, address);
    out(9, address >> 8);
    out(CR, send ? 0x12 : 0x0a);
    if (send)
        __asm__ volatile("cld; rep outsw" : "+S"(buf), "+c"(count) : "d"(BASE + DATA) : "memory");
    else
        __asm__ volatile("cld; rep insw" : "+D"(buf), "+c"(count) : "d"(BASE + DATA) : "memory");
    if (!wait_status(0x40))
        return -1;
    out(ISR, 0x40);
    return 0;
}

int nic_start(uint8_t *mac) {
    uint8_t prom[32];
    out(RESET, in(RESET));
    if (!wait_status(0x80))
        return -1;
    out(CR, 0x21);
    if (in(CR) != 0x21)
        return -1;
    out(14, 0x49); /* 16-bit transfers */
    out(10, 0);
    out(11, 0);
    out(12, 0x20); /* monitor */
    out(13, 2);    /* internal loopback */
    out(4, TX);
    out(1, FIRST);
    out(2, STOP);
    out(BOUNDARY, FIRST);
    out(ISR, 0xff);
    out(15, 0);
    if (dma(0, prom, sizeof prom, 0))
        return -1;
    out(CR, 0x61);
    for (unsigned i = 0; i < 6; ++i)
        out(1 + i, mac[i] = prom[2 * i]);
    out(7, FIRST + 1);
    for (unsigned i = 8; i < 16; i++)
        out(i, 0);
    out(CR, 0x22);
    out(13, 0);
    out(12, 4); /* own address and broadcast */
    return 0;
}

void nic_stop(void) { out(CR, 0x21); }

int nic_write(uint8_t *frame, unsigned length) {
    if (length < 60) {
        memset(frame + length, 0, 60 - length);
        length = 60;
    }
    if (length & 1)
        frame[length] = 0;
    if (dma(TX << 8, frame, length, 1))
        return -1;
    out(ISR, 0x0a);
    out(5, length);
    out(6, length >> 8);
    out(CR, 0x26);
    return wait_status(0x0a) == 2 ? 0 : -1;
}

unsigned nic_read(uint8_t *frame, unsigned capacity) {
    uint8_t hdr[4];
    out(CR, 0x62);
    unsigned current = in(7);
    out(CR, 0x22);
    unsigned page = in(BOUNDARY) + 1;
    if (page >= STOP)
        page = FIRST;
    if (page == current || page < FIRST || dma(page << 8, hdr, 4, 0))
        return 0;
    unsigned next = hdr[1], size = hdr[2] + 256u * hdr[3];
    if (next < FIRST || next >= STOP || next == page)
        return 0;
    unsigned len = 0;
    if ((hdr[0] & 1) && size >= 18 && size <= capacity + 4) {
        /* Skip the ring header and Ethernet CRC. Split at the end of NIC SRAM. */
        unsigned addr = (page << 8) + 4, span = (STOP << 8) - addr;
        len = size - 4;
        if (dma(addr, frame, len < span ? len : span, 0) ||
            (len > span && dma(FIRST << 8, frame + span, len - span, 0)))
            len = 0;
    }
    out(BOUNDARY, (next == FIRST ? STOP : next) - 1);
    out(ISR, 0x15);
    return len;
}

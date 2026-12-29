/* Single-connection lwIP raw API adapter. Only the foreground loop calls DOS. */
#include "net.h"
#include <string.h>
#include "lwip/init.h"
#include "lwip/dhcp.h"
#include "lwip/dns.h"
#include "lwip/etharp.h"
#include "lwip/tcp.h"
#include "lwip/timeouts.h"
#include "netif/ethernet.h"

static struct netif device;
extern void (*dos_exit_hook)(void);
static int packet;
static struct tcp_pcb *client;
static uint8_t incoming[32768];
static unsigned head, count;
static int connected, finished, failed;
static uint32_t rand_state;

/* For lwIP's ephemeral ports and DHCP IDs only. */
uint32_t net_random(void) {
    rand_state ^= rand_state << 13;
    rand_state ^= rand_state >> 17;
    rand_state ^= rand_state << 5;
    return rand_state;
}

static err_t transmit(struct netif *n, struct pbuf *p) {
    uint8_t frame[1536];
    if (p->tot_len > sizeof frame)
        return ERR_BUF;
    pbuf_copy_partial(p, frame, p->tot_len, 0);
    int rc = packet ? packet_write(frame, p->tot_len) : nic_write(frame, p->tot_len);
    return rc ? ERR_IF : ERR_OK;
}

static err_t start(struct netif *n) {
    n->name[0] = 'n';
    n->name[1] = 'e';
    n->hwaddr_len = 6;
    n->mtu = 1500;
    n->flags = NETIF_FLAG_BROADCAST | NETIF_FLAG_ETHARP | NETIF_FLAG_ETHERNET;
    n->output = etharp_output;
    n->linkoutput = transmit;
    if (packet ? packet_start(n->hwaddr) : nic_start(n->hwaddr))
        return ERR_IF;
    dos_exit_hook = packet ? packet_stop : nic_stop;
    return ERR_OK;
}

void pump(void) {
    uint8_t frame[1536];
    for (int i = 0; i < 16; ++i) {
        unsigned size = packet ? packet_read(frame, sizeof frame) : nic_read(frame, sizeof frame);
        if (!size)
            break;
        struct pbuf *p = pbuf_alloc(PBUF_RAW, size, PBUF_POOL);
        if (!p)
            break;
        if (pbuf_take(p, frame, size) || device.input(p, &device))
            pbuf_free(p);
    }
    sys_check_timeouts();
}

int init_network(const uint8_t *seed, size_t length, int use_packet) {
    packet = use_packet;
    if (length >= 4)
        memcpy(&rand_state, seed, 4);
    if (!rand_state)
        rand_state = sys_now() | 1;
    lwip_init();
    if (!netif_add(&device, NULL, NULL, NULL, NULL, start, ethernet_input))
        return -1;
    netif_set_default(&device);
    netif_set_up(&device);
    netif_set_link_up(&device);
    if (dhcp_start(&device))
        return -2;
    uint32_t began = sys_now();
    while (!dhcp_supplied_address(&device)) {
        if (sys_now() - began > 15000)
            return -2;
        pump();
    }
    return 0;
}

static err_t receive(void *arg, struct tcp_pcb *pcb, struct pbuf *p, err_t err) {
    if (!p) {
        finished = 1;
        return ERR_OK;
    }
    unsigned len = p->tot_len;
    if (len > sizeof incoming - count)
        return ERR_MEM;
    unsigned tail = (head + count) % sizeof incoming;
    unsigned first = sizeof incoming - tail;
    if (first > len)
        first = len;
    pbuf_copy_partial(p, incoming + tail, first, 0);
    if (len > first)
        pbuf_copy_partial(p, incoming, len - first, first);
    count += len;
    pbuf_free(p);
    return ERR_OK;
}

static void error(void *arg, err_t err) {
    failed = 1;
    client = NULL;
}

static err_t opened(void *arg, struct tcp_pcb *pcb, err_t err) {
    connected = 1;
    return ERR_OK;
}

static ip_addr_t destination;
static int lookup;

static void resolved(const char *name, const ip_addr_t *ip, void *arg) {
    lookup = ip ? 1 : -1;
    if (ip)
        destination = *ip;
}

int connect_tcp(const char *host, unsigned port) {
    uint32_t began = sys_now();
    if (!port || port > 65535)
        return -3;
    lookup = 0;
    err_t rc = dns_gethostbyname(host, &destination, resolved, NULL);
    if (rc == ERR_INPROGRESS) {
        while (!lookup && sys_now() - began < 10000)
            pump();
        if (lookup != 1)
            return -3;
    } else if (rc != ERR_OK)
        return -3;
    head = count = connected = finished = failed = 0;
    client = tcp_new();
    if (!client)
        return -4;
    tcp_recv(client, receive);
    tcp_err(client, error);
    tcp_nagle_disable(client);
    if (tcp_connect(client, &destination, port, opened))
        return -4;
    while (!connected) {
        if (failed || sys_now() - began > 20000)
            return -4;
        pump();
    }
    return 0;
}

/* Return positive progress, zero for peer EOF, -2 for would-block. */
int recv_tcp(void *dest, size_t size) {
    if (!count)
        return failed ? -1 : finished ? 0 : -2;
    if (size > count)
        size = count;
    if (size > sizeof incoming - head)
        size = sizeof incoming - head;
    memcpy(dest, incoming + head, size);
    head = (head + size) % sizeof incoming;
    count -= size;
    if (client)
        tcp_recved(client, size);
    return size;
}

int send_tcp(const void *src, size_t size) {
    if (!client || failed)
        return -1;
    if (size > tcp_sndbuf(client))
        size = tcp_sndbuf(client);
    if (!size)
        return -2;
    err_t err = tcp_write(client, src, size, TCP_WRITE_FLAG_COPY);
    if (err)
        return err == ERR_MEM ? -2 : -1;
    tcp_output(client);
    return size;
}

void close_tcp(void) {
    if (client) {
        tcp_recv(client, NULL);
        tcp_err(client, NULL);
        if (tcp_close(client))
            tcp_abort(client);
        client = NULL;
    }
}

void net_stop(void) {
    close_tcp();
    if (dos_exit_hook)
        dos_exit_hook();
    dos_exit_hook = NULL;
}

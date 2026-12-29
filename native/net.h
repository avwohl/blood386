#ifndef NET_H
#define NET_H
#include <stdint.h>
#include <stddef.h>

int nic_start(uint8_t *mac);
void nic_stop(void);
int nic_write(uint8_t *frame, unsigned length);
unsigned nic_read(uint8_t *frame, unsigned capacity);

uint32_t sys_now(void);
int packet_start(uint8_t *mac);
void packet_stop(void);
int packet_write(uint8_t *frame, unsigned length);
unsigned packet_read(uint8_t *frame, unsigned capacity);
int init_network(const uint8_t *seed, size_t length, int use_packet);
int connect_tcp(const char *host, unsigned port);
void pump(void);
int recv_tcp(void *dest, size_t size);
int send_tcp(const void *src, size_t size);
void close_tcp(void);
void net_stop(void);

#endif

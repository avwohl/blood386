/* No OS, no background interrupts. The foreground loop pumps frames and timeouts. */
#define NO_SYS 1
#define SYS_LIGHTWEIGHT_PROT 0
#define LWIP_SOCKET 0
#define LWIP_NETCONN 0
#define LWIP_DHCP 1
#define LWIP_DNS 1
#define LWIP_DHCP_DOES_ACD_CHECK 0
#define LWIP_IPV6 0
#define LWIP_RAW 0
#define LWIP_STATS 0
#define LWIP_TIMERS 1
#define MEM_SIZE (2 * 1024 * 1024)
#define MEM_ALIGNMENT 4
#define TCP_MSS 1460
#define TCP_WND (16 * TCP_MSS)
#define TCP_SND_BUF (8 * TCP_MSS)
#define MEMP_NUM_TCP_SEG 48
#define PBUF_POOL_SIZE 32
#define LWIP_TCP_KEEPALIVE 1
#define LWIP_TCP_TIMESTAMPS 0

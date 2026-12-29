#include <stdint.h>
#include <stdlib.h>
#define LWIP_PLATFORM_DIAG(x) ((void)0)
#define LWIP_PLATFORM_ASSERT(x) abort()
#define LWIP_RAND() net_random()
uint32_t net_random(void);

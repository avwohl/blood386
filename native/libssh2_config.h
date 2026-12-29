#define LIBSSH2_MBEDTLS 1
#define HAVE_STDINT_H 1
#define HAVE_INTTYPES_H 1
#define HAVE_SYS_TIME_H 1
#define HAVE_SYS_SOCKET_H 1
#define HAVE_SYS_UIO_H 1
#define HAVE_SYS_SELECT_H 1
#define HAVE_UNISTD_H 1
#define HAVE_SNPRINTF 1
#define HAVE_STRTOLL 1
#define HAVE_POLL 1
#define HAVE_GETTIMEOFDAY 1
#define HAVE_O_NONBLOCK 1
#define HAVE_FCNTL_H 1
/* libssh2 only needs integral seconds for its timeout calculation. */
#include <time.h>
#define difftime(end, start) ((end) - (start))

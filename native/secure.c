/* One session per process. TLS and SSH share Mbed TLS and the lwIP transport. */
#include "net.h"
#include <errno.h>
#include <string.h>
#include <libssh2.h>
#include <mbedtls/ssl.h>
#include <mbedtls/entropy.h>
#include <mbedtls/ctr_drbg.h>
#include <mbedtls/sha256.h>

static mbedtls_ssl_context tls;
static mbedtls_ssl_config cfg;
static mbedtls_x509_crt roots;
static mbedtls_ctr_drbg_context drbg;
static mbedtls_entropy_context entropy;
static LIBSSH2_SESSION *session;
static LIBSSH2_CHANNEL *channel;
static int secure;

/* The test harness supplies fresh OS entropy to each invocation. Do not
 * substitute the DOS clock or lwIP's port PRNG when the supply runs out. */
static unsigned char random_bytes[1024];
static size_t remaining;

int mbedtls_hardware_poll(void *ctx, unsigned char *out, size_t len, size_t *olen) {
    *olen = 0;
    if (len > remaining)
        return MBEDTLS_ERR_ENTROPY_SOURCE_FAILED;
    remaining -= len;
    memcpy(out, random_bytes + remaining, len);
    memset(random_bytes + remaining, 0, len);
    *olen = len;
    return 0;
}

int net_start(const uint8_t *seed, size_t n, int use_packet) {
    if (n != sizeof random_bytes)
        return -5;
    memcpy(random_bytes, seed, n);
    remaining = n - 4;
    return init_network(seed + remaining, 4, use_packet);
}

static int tls_send(void *ctx, const unsigned char *src, size_t len) {
    int n = send_tcp(src, len);
    return n == -2 ? MBEDTLS_ERR_SSL_WANT_WRITE : n;
}

static int tls_recv(void *ctx, unsigned char *dst, size_t len) {
    int n = recv_tcp(dst, len);
    return n == -2 ? MBEDTLS_ERR_SSL_WANT_READ : n;
}

static int pending(int rc) {
    return rc == MBEDTLS_ERR_SSL_WANT_READ || rc == MBEDTLS_ERR_SSL_WANT_WRITE;
}

static int wait_more(uint32_t began) {
    pump();
    return sys_now() - began < 20000;
}

int net_http(const char *host, unsigned port, const uint8_t *ca, size_t size) {
    close_tcp();
    if (secure) {
        mbedtls_ssl_free(&tls);
        mbedtls_ssl_config_free(&cfg);
        mbedtls_x509_crt_free(&roots);
        mbedtls_ctr_drbg_free(&drbg);
        mbedtls_entropy_free(&entropy);
    }
    secure = size != 0;
    int rc = connect_tcp(host, port);
    if (rc || !secure)
        return rc;
    mbedtls_entropy_init(&entropy);
    mbedtls_ctr_drbg_init(&drbg);
    mbedtls_ssl_config_init(&cfg);
    mbedtls_ssl_init(&tls);
    mbedtls_x509_crt_init(&roots);
    if (mbedtls_ctr_drbg_seed(&drbg, mbedtls_entropy_func, &entropy, NULL, 0) ||
        mbedtls_x509_crt_parse_der(&roots, ca, size) ||
        mbedtls_ssl_config_defaults(&cfg, MBEDTLS_SSL_IS_CLIENT, MBEDTLS_SSL_TRANSPORT_STREAM,
                                    MBEDTLS_SSL_PRESET_DEFAULT))
        return -6;
    mbedtls_ssl_conf_rng(&cfg, mbedtls_ctr_drbg_random, &drbg);
    mbedtls_ssl_conf_ca_chain(&cfg, &roots, NULL);
    mbedtls_ssl_conf_authmode(&cfg, MBEDTLS_SSL_VERIFY_REQUIRED);
    if (mbedtls_ssl_setup(&tls, &cfg) || mbedtls_ssl_set_hostname(&tls, host))
        return -6;
    mbedtls_ssl_set_bio(&tls, NULL, tls_send, tls_recv, NULL);
    uint32_t began = sys_now();
    while (pending(rc = mbedtls_ssl_handshake(&tls)))
        if (!wait_more(began))
            return -7;
    return rc || mbedtls_ssl_get_verify_result(&tls) ? -8 : 0;
}

static LIBSSH2_SEND_FUNC(ssh_send) {
    int n = send_tcp(buffer, length);
    return n == -2 ? -EAGAIN : n;
}

static LIBSSH2_RECV_FUNC(ssh_recv) {
    int n = recv_tcp(buffer, length);
    return n == -2 ? -EAGAIN : n;
}

/* libssh2 keeps state across EAGAIN. Pump both RX and timers while waiting. */
#define SSH_WAIT(operation, error)                                                                 \
    do {                                                                                           \
        uint32_t began = sys_now();                                                                \
        int rc;                                                                                    \
        while ((rc = (operation)) == LIBSSH2_ERROR_EAGAIN)                                         \
            if (!wait_more(began))                                                                 \
                return -7;                                                                         \
        if (rc)                                                                                    \
            return error;                                                                          \
    } while (0)

int net_ssh(const char *host, unsigned port, const uint8_t *pin, size_t len, const char *user,
            const char *password, const char *cmd) {
    if (len != 32)
        return -9;
    int code = connect_tcp(host, port);
    if (code)
        return code;
    if (libssh2_init(0) || !(session = libssh2_session_init()))
        return -10;
    libssh2_session_callback_set2(session, LIBSSH2_CALLBACK_SEND, (libssh2_cb_generic *)ssh_send);
    libssh2_session_callback_set2(session, LIBSSH2_CALLBACK_RECV, (libssh2_cb_generic *)ssh_recv);
    libssh2_session_set_blocking(session, 0);
    if (libssh2_session_method_pref(session, LIBSSH2_METHOD_KEX, "ecdh-sha2-nistp256") ||
        libssh2_session_method_pref(session, LIBSSH2_METHOD_HOSTKEY,
                                    "ecdsa-sha2-nistp256,rsa-sha2-512,rsa-sha2-256") ||
        libssh2_session_method_pref(session, LIBSSH2_METHOD_CRYPT_CS, "aes128-ctr,aes256-ctr") ||
        libssh2_session_method_pref(session, LIBSSH2_METHOD_CRYPT_SC, "aes128-ctr,aes256-ctr") ||
        libssh2_session_method_pref(session, LIBSSH2_METHOD_MAC_CS, "hmac-sha2-256") ||
        libssh2_session_method_pref(session, LIBSSH2_METHOD_MAC_SC, "hmac-sha2-256"))
        return -10;
    SSH_WAIT(libssh2_session_handshake(session, 1), -11);
    size_t n;
    int type;
    const char *key = libssh2_session_hostkey(session, &n, &type);
    unsigned char digest[32];
    if (!key || mbedtls_sha256((const unsigned char *)key, n, digest, 0) || memcmp(pin, digest, 32))
        return -9;
    SSH_WAIT(libssh2_userauth_password(session, user, password), -12);
    uint32_t began = sys_now();
    while (!(channel = libssh2_channel_open_session(session))) {
        if (libssh2_session_last_errno(session) != LIBSSH2_ERROR_EAGAIN || !wait_more(began))
            return -13;
    }
    if (cmd[0]) {
        SSH_WAIT(libssh2_channel_exec(channel, cmd), -14);
    } else {
        SSH_WAIT(libssh2_channel_subsystem(channel, "sftp"), -14);
    }
    return 0;
}

int net_send(const uint8_t *src, size_t len) {
    uint32_t began = sys_now();
    while (len) {
        int n;
        if (channel) {
            n = libssh2_channel_write(channel, (const char *)src, len);
            if (n == LIBSSH2_ERROR_EAGAIN)
                n = 0;
            else if (n < 0)
                return -15;
        } else if (secure) {
            n = mbedtls_ssl_write(&tls, src, len);
            if (pending(n))
                n = 0;
            else if (n < 0)
                return -15;
        } else {
            n = send_tcp(src, len);
            if (n == -2)
                n = 0;
            else if (n < 0)
                return -15;
        }
        if (!n && !wait_more(began))
            return -7;
        src += n;
        len -= n;
    }
    return 0;
}

/* SSH exec probes both streams without blocking on the first one.
 * For HTTP/SFTP wait for a chunk, EOF or a timeout. */
int net_read(uint8_t *dst, size_t size, int stream) {
    uint32_t began = sys_now();
    do {
        pump();
        if (channel) {
            int n = libssh2_channel_read_ex(channel, stream == 1, (char *)dst, size);
            if (n != LIBSSH2_ERROR_EAGAIN && n != 0)
                return n;
            if (stream >= 0)
                return 0;
            if (libssh2_channel_eof(channel))
                return -16;
        } else if (secure) {
            int n = mbedtls_ssl_read(&tls, dst, size);
            if (n == MBEDTLS_ERR_SSL_PEER_CLOSE_NOTIFY)
                return 0;
            if (!pending(n))
                return n;
        } else {
            int n = recv_tcp(dst, size);
            if (n != -2)
                return n;
        }
    } while (sys_now() - began < 20000);
    return -7;
}

int net_done(void) { return libssh2_channel_eof(channel); }

int net_status(void) {
    SSH_WAIT(libssh2_channel_close(channel), -17);
    SSH_WAIT(libssh2_channel_wait_closed(channel), -17);
    return libssh2_channel_get_exit_status(channel);
}

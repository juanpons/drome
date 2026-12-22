// SPDX-License-Identifier: Apache-2.0
/* The capture of BS-179: a shared library that drome is started under (LD_PRELOAD), which records
 * every outbound network connection its process makes, one line each, appended to the file
 * named by DROME_CONNECT_LOG:
 *
 *     <seconds since the epoch, with milliseconds> <call> <address>:<port>
 *     <seconds since the epoch, with milliseconds> resolve <name>
 *
 * It sees what drome's process asks the C library for: connect(2), a datagram sent to an
 * address, and a name looked up. It does not change what any of them does. A connection to a Unix
 * socket is not a network connection and is not recorded; a name that is already an address
 * is not a lookup. Built by doubles/connections.py with the C compiler on drome-ci.
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <dlfcn.h>
#include <fcntl.h>
#include <netdb.h>
#include <netinet/in.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <sys/uio.h>
#include <unistd.h>

static void emit(const char *call, const char *what)
{
    const char *path = getenv("DROME_CONNECT_LOG");
    if (!path)
        return;
    struct timeval tv;
    gettimeofday(&tv, NULL);
    char line[512];
    int n = snprintf(line, sizeof line, "%ld.%03ld %s %s\n", (long)tv.tv_sec,
                     (long)(tv.tv_usec / 1000), call, what);
    if (n <= 0)
        return;
    int fd = open(path, O_WRONLY | O_APPEND | O_CREAT | O_CLOEXEC, 0644);
    if (fd < 0)
        return;
    /* One write, so that lines of several threads and processes do not interleave. */
    if (write(fd, line, (size_t)n) < 0) {
        /* nothing to do: the capture must never change what drome does */
    }
    close(fd);
}

static void note(const char *call, const struct sockaddr *a, socklen_t len)
{
    char host[INET6_ADDRSTRLEN], what[INET6_ADDRSTRLEN + 16];
    if (!a)
        return;
    if (a->sa_family == AF_INET && len >= sizeof(struct sockaddr_in)) {
        const struct sockaddr_in *in = (const struct sockaddr_in *)a;
        inet_ntop(AF_INET, &in->sin_addr, host, sizeof host);
        snprintf(what, sizeof what, "%s:%u", host, ntohs(in->sin_port));
    } else if (a->sa_family == AF_INET6 && len >= sizeof(struct sockaddr_in6)) {
        const struct sockaddr_in6 *in6 = (const struct sockaddr_in6 *)a;
        inet_ntop(AF_INET6, &in6->sin6_addr, host, sizeof host);
        snprintf(what, sizeof what, "[%s]:%u", host, ntohs(in6->sin6_port));
    } else {
        return;
    }
    emit(call, what);
}

static void *next(const char *name)
{
    return dlsym(RTLD_NEXT, name);
}

int connect(int fd, const struct sockaddr *a, socklen_t len)
{
    static int (*real)(int, const struct sockaddr *, socklen_t);
    if (!real)
        real = next("connect");
    note("connect", a, len);
    return real(fd, a, len);
}

ssize_t sendto(int fd, const void *buf, size_t n, int flags, const struct sockaddr *a,
               socklen_t len)
{
    static ssize_t (*real)(int, const void *, size_t, int, const struct sockaddr *, socklen_t);
    if (!real)
        real = next("sendto");
    note("sendto", a, len);
    return real(fd, buf, n, flags, a, len);
}

ssize_t sendmsg(int fd, const struct msghdr *m, int flags)
{
    static ssize_t (*real)(int, const struct msghdr *, int);
    if (!real)
        real = next("sendmsg");
    if (m && m->msg_name)
        note("sendmsg", (const struct sockaddr *)m->msg_name, m->msg_namelen);
    return real(fd, m, flags);
}

int sendmmsg(int fd, struct mmsghdr *v, unsigned int n, int flags)
{
    static int (*real)(int, struct mmsghdr *, unsigned int, int);
    if (!real)
        real = next("sendmmsg");
    for (unsigned int i = 0; v && i < n; i++)
        if (v[i].msg_hdr.msg_name)
            note("sendmmsg", (const struct sockaddr *)v[i].msg_hdr.msg_name,
                 v[i].msg_hdr.msg_namelen);
    return real(fd, v, n, flags);
}

static int is_address(const char *name)
{
    unsigned char buf[sizeof(struct in6_addr)];
    return inet_pton(AF_INET, name, buf) == 1 || inet_pton(AF_INET6, name, buf) == 1;
}

int getaddrinfo(const char *node, const char *service, const struct addrinfo *hints,
                struct addrinfo **res)
{
    static int (*real)(const char *, const char *, const struct addrinfo *, struct addrinfo **);
    if (!real)
        real = next("getaddrinfo");
    if (node && !is_address(node))
        emit("resolve", node);
    return real(node, service, hints, res);
}

struct hostent *gethostbyname(const char *name)
{
    static struct hostent *(*real)(const char *);
    if (!real)
        real = next("gethostbyname");
    if (name && !is_address(name))
        emit("resolve", name);
    return real(name);
}

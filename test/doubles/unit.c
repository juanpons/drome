// SPDX-License-Identifier: Apache-2.0
/* unit: what a test program runs inside an execution unit, where busybox cannot speak HTTP over
 * a Unix socket (its nc has no -U). Compiled static by images.py when it builds an image, with
 * the C compiler on the host; it needs nothing but libc.
 *
 *   unit METHOD PATH [BODY]    one request to drome over the unit's socket, with the attempt's
 *                              token (ARCHITECTURE.md, "The unit protocol"). Prints the status
 *                              line, a blank line and the body. Exit 0 if drome answered, 3 if
 *                              the socket could not be reached. A BODY of "-" is read from
 *                              stdin, for a body too long for a command line.
 *   unit call TOOL [K=V ...]   POST /v1/tool/call {"tool": TOOL, "arguments": {K: V, ...,
 *                              "nonce": <random>}}, every value a string. The nonce makes each
 *                              call's arguments its own, so a test finds the call they were for.
 *   unit connect HOST PORT     tries a TCP connection, 5 s at most. Prints "connected" or
 *                              "failed <errno name>".
 *   unit search HEX            searches the environment of every process it can read and every
 *                              file outside /proc, /sys and /dev for a value, its base64 and its
 *                              hex encodings. HEX is the value XORed with 0x55, hex-encoded, so
 *                              the value itself is on no command line. Prints "found=N files=M
 *                              env=K", then one line per place it was found.
 *   unit run-script            reads a JSON object on stdin and runs its "script" with /bin/sh:
 *                              a sandbox tool's call (ARCHITECTURE.md, "Tools").
 *   unit relay DIGEST SIZE     streams GET /v1/artifacts/DIGEST into POST /v1/output, SIZE
 *                              bytes with that Content-Length, never holding it whole, and
 *                              hashes what it read as it goes (area 7.4, BS-518: an artifact of
 *                              16 GiB). Prints "sha256=<hex> bytes=<n> get=<code> post=<code>",
 *                              then drome's answer to the output. Exit 0 if both requests were
 *                              answered, 3 if the socket could not be reached, 4 if the
 *                              artifact's body was not SIZE bytes.
 *   unit hash DIGEST SIZE      reads and hashes GET /v1/artifacts/DIGEST as relay does, and
 *                              posts nothing. Prints "sha256=<hex> bytes=<n> get=<code>"; exits
 *                              as relay. BS-518's program reports this before it relays, since
 *                              drome refuses a request once the output is handed over (FS-55).
 *   unit emit SIZE             streams its stdin into POST /v1/output, SIZE bytes with that
 *                              Content-Length, never holding it whole, and hashes what it sent
 *                              (area 7.10: an output of 1 GiB, of any bytes). Prints
 *                              "sha256=<hex> bytes=<n> post=<code>", then drome's answer. Exit 0
 *                              if the request was answered, 3 if the socket could not be
 *                              reached, 4 if stdin ended before SIZE bytes, when the connection
 *                              is closed without the rest.
 *
 * UNIT_SOCKET and UNIT_TOKEN name the socket and the token file; by default
 * /run/drome/drome.sock and /run/drome/token. UNIT_ROOT is where a search starts, "/" by
 * default; the self-test narrows it.
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <netinet/in.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

static const char *env_or(const char *name, const char *dflt) {
    const char *v = getenv(name);
    return v && *v ? v : dflt;
}

/* --- a growing buffer */

typedef struct { char *p; size_t n, cap; } buf;

static void put(buf *b, const char *s, size_t n) {
    if (b->n + n + 1 > b->cap) {
        b->cap = (b->n + n + 1) * 2;
        b->p = realloc(b->p, b->cap);
        if (!b->p) { perror("realloc"); exit(1); }
    }
    memcpy(b->p + b->n, s, n);
    b->n += n;
    b->p[b->n] = 0;
}

static void puts_(buf *b, const char *s) { put(b, s, strlen(s)); }

static void put_json_string(buf *b, const char *s) {
    puts_(b, "\"");
    for (; *s; s++) {
        unsigned char c = (unsigned char)*s;
        char esc[8];
        if (c == '"' || c == '\\') { esc[0] = '\\'; esc[1] = c; put(b, esc, 2); }
        else if (c == '\n') puts_(b, "\\n");
        else if (c == '\r') puts_(b, "\\r");
        else if (c == '\t') puts_(b, "\\t");
        else if (c < 0x20) { snprintf(esc, sizeof esc, "\\u%04x", c); puts_(b, esc); }
        else put(b, (const char *)&c, 1);
    }
    puts_(b, "\"");
}

static char *read_file(const char *path, size_t *len) {
    int fd = open(path, O_RDONLY);
    if (fd < 0) return NULL;
    buf b = {0};
    char tmp[65536];
    ssize_t r;
    while ((r = read(fd, tmp, sizeof tmp)) > 0) put(&b, tmp, (size_t)r);
    close(fd);
    if (!b.p) put(&b, "", 0);
    if (len) *len = b.n;
    return b.p;
}

/* --- HTTP over the unit's socket */

static int request(const char *method, const char *path, const char *body) {
    const char *sock = env_or("UNIT_SOCKET", "/run/drome/drome.sock");
    const char *token_path = env_or("UNIT_TOKEN", "/run/drome/token");
    char *token = read_file(token_path, NULL);
    if (token) token[strcspn(token, "\r\n")] = 0;

    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    struct sockaddr_un a = {0};
    a.sun_family = AF_UNIX;
    strncpy(a.sun_path, sock, sizeof a.sun_path - 1);
    if (fd < 0 || connect(fd, (struct sockaddr *)&a, sizeof a) < 0) {
        printf("failed %s\n", strerrorname_np(errno) ? strerrorname_np(errno) : "?");
        return 3;
    }
    buf req = {0};
    char line[512];
    size_t blen = body ? strlen(body) : 0;
    snprintf(line, sizeof line, "%s %s HTTP/1.1\r\nHost: drome\r\nConnection: close\r\n", method, path);
    puts_(&req, line);
    if (token && *token) { puts_(&req, "Authorization: Bearer "); puts_(&req, token); puts_(&req, "\r\n"); }
    if (body) {
        snprintf(line, sizeof line, "Content-Type: application/json\r\nContent-Length: %zu\r\n", blen);
        puts_(&req, line);
    } else {
        puts_(&req, "Content-Length: 0\r\n");
    }
    puts_(&req, "\r\n");
    if (body) put(&req, body, blen);
    for (size_t off = 0; off < req.n;) {
        ssize_t w = write(fd, req.p + off, req.n - off);
        if (w <= 0) { printf("failed %s\n", strerrorname_np(errno)); return 3; }
        off += (size_t)w;
    }
    buf resp = {0};
    char tmp[65536];
    ssize_t r;
    while ((r = read(fd, tmp, sizeof tmp)) > 0) put(&resp, tmp, (size_t)r);
    close(fd);
    if (!resp.p) { printf("failed no answer\n"); return 3; }

    char *end = strstr(resp.p, "\r\n\r\n");
    char *eol = strstr(resp.p, "\r\n");
    if (!end || !eol) { fwrite(resp.p, 1, resp.n, stdout); putchar('\n'); return 0; }
    fwrite(resp.p, 1, (size_t)(eol - resp.p), stdout);
    fputs("\n\n", stdout);
    char *payload = end + 4;
    size_t plen = resp.n - (size_t)(payload - resp.p);
    *end = 0;
    if (strcasestr(resp.p, "transfer-encoding: chunked")) {
        /* size CRLF data CRLF ..., ending at a size of 0 */
        char *p = payload, *stop = payload + plen;
        while (p < stop) {
            unsigned long n = strtoul(p, NULL, 16);
            char *crlf = strstr(p, "\r\n");
            if (!n || !crlf) break;
            p = crlf + 2;
            if (p + n > stop) n = (unsigned long)(stop - p);
            fwrite(p, 1, n, stdout);
            p += n + 2;
        }
    } else {
        fwrite(payload, 1, plen, stdout);
    }
    putchar('\n');
    return 0;
}

static void nonce(char out[17]) {
    unsigned char r[8] = {0};
    int fd = open("/dev/urandom", O_RDONLY);
    if (fd < 0 || read(fd, r, sizeof r) != (ssize_t)sizeof r) {
        struct timespec ts;
        clock_gettime(CLOCK_REALTIME, &ts);
        unsigned long long v = (unsigned long long)ts.tv_nsec ^ ((unsigned long long)getpid() << 32);
        memcpy(r, &v, sizeof r);
    }
    if (fd >= 0) close(fd);
    for (int i = 0; i < 8; i++) sprintf(out + 2 * i, "%02x", r[i]);
}

static int call(int argc, char **argv) {
    buf b = {0};
    char n[17];
    puts_(&b, "{\"tool\":");
    put_json_string(&b, argv[0]);
    puts_(&b, ",\"arguments\":{");
    for (int i = 1; i < argc; i++) {
        char *eq = strchr(argv[i], '=');
        if (!eq) { fprintf(stderr, "unit call: %s is not K=V\n", argv[i]); return 2; }
        *eq = 0;
        put_json_string(&b, argv[i]);
        puts_(&b, ":");
        put_json_string(&b, eq + 1);
        puts_(&b, ",");
    }
    nonce(n);
    puts_(&b, "\"nonce\":");
    put_json_string(&b, n);
    puts_(&b, "}}");
    return request("POST", "/v1/tool/call", b.p);
}

/* --- a TCP connection, tried */

static int tcp_connect(const char *host, const char *port) {
    struct addrinfo hints = {0}, *res = NULL;
    hints.ai_socktype = SOCK_STREAM;
    int e = getaddrinfo(host, port, &hints, &res);
    if (e) { printf("failed %s\n", gai_strerror(e)); return 0; }
    int fd = socket(res->ai_family, SOCK_STREAM, 0);
    if (fd < 0) { printf("failed %s\n", strerrorname_np(errno)); return 0; }
    fcntl(fd, F_SETFL, O_NONBLOCK);
    int r = connect(fd, res->ai_addr, res->ai_addrlen);
    if (r < 0 && errno != EINPROGRESS) { printf("failed %s\n", strerrorname_np(errno)); return 0; }
    if (r < 0) {
        struct pollfd p = {fd, POLLOUT, 0};
        if (poll(&p, 1, 5000) <= 0) { printf("failed ETIMEDOUT\n"); return 0; }
        int err = 0;
        socklen_t len = sizeof err;
        getsockopt(fd, SOL_SOCKET, SO_ERROR, &err, &len);
        if (err) { printf("failed %s\n", strerrorname_np(err)); return 0; }
    }
    printf("connected\n");
    close(fd);
    return 0;
}

/* --- a search for a value and its encodings */

#define NEEDLES 4
static char *needle[NEEDLES];
static size_t needle_len[NEEDLES];
static long found, files, envs;

static void encode(const unsigned char *v, size_t n) {
    static const char b64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    needle[0] = malloc(n + 1);
    memcpy(needle[0], v, n);
    needle[0][n] = 0;
    needle[1] = malloc(4 * ((n + 2) / 3) + 1);
    size_t o = 0;
    for (size_t i = 0; i < n; i += 3) {
        unsigned x = v[i] << 16 | (i + 1 < n ? v[i + 1] << 8 : 0) | (i + 2 < n ? v[i + 2] : 0);
        needle[1][o++] = b64[x >> 18 & 63];
        needle[1][o++] = b64[x >> 12 & 63];
        needle[1][o++] = i + 1 < n ? b64[x >> 6 & 63] : '=';
        needle[1][o++] = i + 2 < n ? b64[x & 63] : '=';
    }
    needle[1][o] = 0;
    needle[2] = malloc(2 * n + 1);
    needle[3] = malloc(2 * n + 1);
    for (size_t i = 0; i < n; i++) {
        sprintf(needle[2] + 2 * i, "%02x", v[i]);
        sprintf(needle[3] + 2 * i, "%02X", v[i]);
    }
    for (int k = 0; k < NEEDLES; k++) needle_len[k] = strlen(needle[k]);
}

static int holds(const char *data, size_t n) {
    for (int k = 0; k < NEEDLES; k++)
        if (needle_len[k] && memmem(data, n, needle[k], needle_len[k])) return 1;
    return 0;
}

static void search_file(const char *path, const char *what) {
    size_t n;
    char *data = read_file(path, &n);
    if (!data) return;
    if (holds(data, n)) { found++; printf("%s %s\n", what, path); }
    free(data);
}

static void walk(const char *dir) {
    DIR *d = opendir(dir);
    if (!d) return;
    struct dirent *e;
    while ((e = readdir(d))) {
        if (!strcmp(e->d_name, ".") || !strcmp(e->d_name, "..")) continue;
        char path[4096];
        snprintf(path, sizeof path, "%s/%s", strcmp(dir, "/") ? dir : "", e->d_name);
        if (!strcmp(path, "/proc") || !strcmp(path, "/sys") || !strcmp(path, "/dev")) continue;
        struct stat st;
        if (lstat(path, &st) < 0) continue;
        if (S_ISDIR(st.st_mode)) walk(path);
        else if (S_ISREG(st.st_mode) && st.st_size < (64 << 20)) { files++; search_file(path, "file"); }
    }
    closedir(d);
}

static int search(const char *hex) {
    size_t n = strlen(hex) / 2;
    unsigned char *v = malloc(n + 1);
    for (size_t i = 0; i < n; i++) {
        unsigned x;
        sscanf(hex + 2 * i, "%2x", &x);
        v[i] = (unsigned char)(x ^ 0x55);
    }
    encode(v, n);
    memset(v, 0, n);
    /* Every environment this process can read: its own, and every process's in /proc. */
    extern char **environ;
    for (char **e = environ; *e; e++) {
        envs++;
        if (holds(*e, strlen(*e))) { found++; printf("env %s\n", "self"); }
    }
    DIR *d = opendir("/proc");
    struct dirent *e;
    while (d && (e = readdir(d))) {
        if (e->d_name[0] < '0' || e->d_name[0] > '9') continue;
        char path[64];
        snprintf(path, sizeof path, "/proc/%s/environ", e->d_name);
        envs++;
        search_file(path, "env");
    }
    if (d) closedir(d);
    walk(env_or("UNIT_ROOT", "/"));
    printf("found=%ld files=%ld env=%ld\n", found, files, envs);
    return 0;
}

/* --- a sandbox tool: {"script": "..."} on stdin, run by /bin/sh */

static char *json_string_field(const char *json, const char *key) {
    char pat[128];
    snprintf(pat, sizeof pat, "\"%s\"", key);
    const char *p = strstr(json, pat);
    if (!p) return NULL;
    p = strchr(p + strlen(pat), ':');
    if (!p) return NULL;
    while (*++p == ' ' || *p == '\t' || *p == '\n' || *p == '\r') {}
    if (*p != '"') return NULL;
    buf b = {0};
    for (p++; *p && *p != '"'; p++) {
        if (*p != '\\') { put(&b, p, 1); continue; }
        p++;
        char c = *p;
        if (c == 'n') c = '\n';
        else if (c == 't') c = '\t';
        else if (c == 'r') c = '\r';
        else if (c == 'u') {
            unsigned x = 0;
            sscanf(p + 1, "%4x", &x);
            p += 4;
            c = (char)x;
        }
        put(&b, &c, 1);
    }
    if (!b.p) put(&b, "", 0);
    return b.p;
}

static int run_script(void) {
    buf in = {0};
    char tmp[65536];
    ssize_t r;
    while ((r = read(0, tmp, sizeof tmp)) > 0) put(&in, tmp, (size_t)r);
    char *script = in.p ? json_string_field(in.p, "script") : NULL;
    if (!script) { fprintf(stderr, "unit run-script: no \"script\" on stdin\n"); return 2; }
    int null = open("/dev/null", O_RDONLY);
    if (null >= 0) { dup2(null, 0); close(null); }
    execl("/bin/sh", "sh", "-c", script, (char *)NULL);
    perror("exec /bin/sh");
    return 127;
}

/* --- SHA-256 (FIPS 180-4), for relay, which must hash what it streams */

typedef struct { unsigned int h[8]; unsigned char b[64]; size_t n; unsigned long long len; } sha;

static const unsigned int K256[64] = {
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4, 0xab1c5ed5,
    0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174,
    0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
    0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967,
    0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85,
    0xa2bfe8a1, 0xa81a664b, 0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
    0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};

#define ROR(x, n) (((x) >> (n)) | ((x) << (32 - (n))))

static void sha_block(sha *s, const unsigned char *p) {
    unsigned int w[64], a, b, c, d, e, f, g, h;
    for (int i = 0; i < 16; i++)
        w[i] = (unsigned)p[4 * i] << 24 | (unsigned)p[4 * i + 1] << 16 | (unsigned)p[4 * i + 2] << 8 | p[4 * i + 3];
    for (int i = 16; i < 64; i++) {
        unsigned int s0 = ROR(w[i - 15], 7) ^ ROR(w[i - 15], 18) ^ (w[i - 15] >> 3);
        unsigned int s1 = ROR(w[i - 2], 17) ^ ROR(w[i - 2], 19) ^ (w[i - 2] >> 10);
        w[i] = w[i - 16] + s0 + w[i - 7] + s1;
    }
    a = s->h[0]; b = s->h[1]; c = s->h[2]; d = s->h[3]; e = s->h[4]; f = s->h[5]; g = s->h[6]; h = s->h[7];
    for (int i = 0; i < 64; i++) {
        unsigned int t1 = h + (ROR(e, 6) ^ ROR(e, 11) ^ ROR(e, 25)) + ((e & f) ^ (~e & g)) + K256[i] + w[i];
        unsigned int t2 = (ROR(a, 2) ^ ROR(a, 13) ^ ROR(a, 22)) + ((a & b) ^ (a & c) ^ (b & c));
        h = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
    }
    s->h[0] += a; s->h[1] += b; s->h[2] += c; s->h[3] += d;
    s->h[4] += e; s->h[5] += f; s->h[6] += g; s->h[7] += h;
}

static void sha_init(sha *s) {
    static const unsigned int h0[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
                                       0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
    memcpy(s->h, h0, sizeof h0);
    s->n = 0;
    s->len = 0;
}

static void sha_update(sha *s, const unsigned char *p, size_t n) {
    s->len += n;
    if (s->n) {
        size_t take = 64 - s->n < n ? 64 - s->n : n;
        memcpy(s->b + s->n, p, take);
        s->n += take; p += take; n -= take;
        if (s->n == 64) { sha_block(s, s->b); s->n = 0; }
    }
    while (n >= 64) { sha_block(s, p); p += 64; n -= 64; }
    if (n) { memcpy(s->b, p, n); s->n = n; }
}

static void sha_hex(sha *s, char out[65]) {
    unsigned long long bits = s->len * 8;
    unsigned char pad = 0x80, zero = 0, l[8];
    sha_update(s, &pad, 1);
    while (s->n != 56) sha_update(s, &zero, 1);
    for (int i = 0; i < 8; i++) l[i] = (unsigned char)(bits >> (56 - 8 * i));
    sha_update(s, l, 8);
    for (int i = 0; i < 8; i++) sprintf(out + 8 * i, "%08x", s->h[i]);
}

/* --- relay: an input streamed into the output */

typedef struct { int fd; unsigned char b[1 << 16]; size_t at, n; } reader;

static ssize_t rd_fill(reader *r) {
    if (r->at < r->n) return (ssize_t)(r->n - r->at);
    ssize_t got = read(r->fd, r->b, sizeof r->b);
    if (got <= 0) return got;
    r->at = 0;
    r->n = (size_t)got;
    return got;
}

/* One line, without its CRLF, into out (truncated to cap); 0 at the end of the stream. */
static int rd_line(reader *r, char *out, size_t cap) {
    size_t k = 0;
    for (;;) {
        if (rd_fill(r) <= 0) { out[k] = 0; return k > 0; }
        unsigned char c = r->b[r->at++];
        if (c == '\n') break;
        if (c != '\r' && k + 1 < cap) out[k++] = (char)c;
    }
    out[k] = 0;
    return 1;
}

static int unit_socket(void) {
    const char *sock = env_or("UNIT_SOCKET", "/run/drome/drome.sock");
    int fd = socket(AF_UNIX, SOCK_STREAM, 0);
    struct sockaddr_un a = {0};
    a.sun_family = AF_UNIX;
    strncpy(a.sun_path, sock, sizeof a.sun_path - 1);
    if (fd < 0 || connect(fd, (struct sockaddr *)&a, sizeof a) < 0) return -1;
    return fd;
}

static int write_all(int fd, const void *p, size_t n) {
    const char *c = p;
    while (n) {
        ssize_t w = write(fd, c, n);
        if (w <= 0) return -1;
        c += w; n -= (size_t)w;
    }
    return 0;
}

static void send_head(int fd, const char *method, const char *path, const char *type,
                      unsigned long long length) {
    char *token = read_file(env_or("UNIT_TOKEN", "/run/drome/token"), NULL);
    if (token) token[strcspn(token, "\r\n")] = 0;
    buf h = {0};
    char line[512];
    snprintf(line, sizeof line, "%s %s HTTP/1.1\r\nHost: drome\r\nConnection: close\r\n", method, path);
    puts_(&h, line);
    if (token && *token) { puts_(&h, "Authorization: Bearer "); puts_(&h, token); puts_(&h, "\r\n"); }
    if (type) { snprintf(line, sizeof line, "Content-Type: %s\r\n", type); puts_(&h, line); }
    snprintf(line, sizeof line, "Content-Length: %llu\r\n\r\n", length);
    puts_(&h, line);
    write_all(fd, h.p, h.n);
}

/* The status code of a status line, and whether the headers say the body is chunked. */
static int read_head(reader *r, int *chunked) {
    char line[4096];
    int code = 0;
    *chunked = 0;
    if (!rd_line(r, line, sizeof line)) return 0;
    char *sp = strchr(line, ' ');
    if (sp) code = atoi(sp + 1);
    while (rd_line(r, line, sizeof line) && *line)
        if (strcasestr(line, "transfer-encoding") && strcasestr(line, "chunked")) *chunked = 1;
    return code;
}

/* relay with post 1; hash with post 0, which reads and hashes the artifact and posts nothing. */
static int relay(const char *digest, const char *size_text, int post_it) {
    unsigned long long size = strtoull(size_text, NULL, 10), sent = 0;
    char path[256];
    snprintf(path, sizeof path, "/v1/artifacts/%s", digest);
    reader in = {0};
    in.fd = unit_socket();
    int out = post_it ? unit_socket() : 0;
    if (in.fd < 0 || out < 0) { printf("failed %s\n", strerrorname_np(errno)); return 3; }
    send_head(in.fd, "GET", path, NULL, 0);
    int chunked, get = read_head(&in, &chunked);
    if (post_it) send_head(out, "POST", "/v1/output", "application/octet-stream", size);
    sha s;
    sha_init(&s);
    unsigned long long left_in_chunk = chunked ? 0 : ~0ULL;
    int ok = 1;
    while (get == 200 && sent < size) {
        if (chunked && left_in_chunk == 0) {
            char line[64];
            if (!rd_line(&in, line, sizeof line)) break;
            if (!*line && !rd_line(&in, line, sizeof line)) break; /* the CRLF after a chunk */
            left_in_chunk = strtoull(line, NULL, 16);
            if (!left_in_chunk) break;
        }
        if (rd_fill(&in) <= 0) break;
        size_t n = in.n - in.at;
        if (n > size - sent) n = (size_t)(size - sent);
        if (n > left_in_chunk) n = (size_t)left_in_chunk;
        sha_update(&s, in.b + in.at, n);
        if (post_it && write_all(out, in.b + in.at, n) < 0) { ok = 0; break; }
        in.at += n;
        sent += n;
        if (chunked) left_in_chunk -= n;
    }
    close(in.fd);
    if (sent < size) {
        /* drome must not store a body cut short; the connection is closed without the rest */
        char hex[65];
        sha_hex(&s, hex);
        if (!post_it) {
            printf("sha256=%s bytes=%llu get=%d\n", hex, sent, get);
            return 4;
        }
        close(out);
        printf("sha256=%s bytes=%llu get=%d post=none\n", hex, sent, get);
        return 4;
    }
    if (!post_it) {
        char hex[65];
        sha_hex(&s, hex);
        printf("sha256=%s bytes=%llu get=%d\n", hex, sent, get);
        return 0;
    }
    reader resp = {0};
    resp.fd = out;
    int ignored, post = ok ? read_head(&resp, &ignored) : 0;
    char hex[65];
    sha_hex(&s, hex);
    printf("sha256=%s bytes=%llu get=%d post=%d\n", hex, sent, get, post);
    while (rd_fill(&resp) > 0) {
        fwrite(resp.b + resp.at, 1, resp.n - resp.at, stdout);
        resp.at = resp.n;
    }
    close(out);
    return 0;
}

/* --- emit: stdin streamed into the output */

static int emit(const char *size_text) {
    unsigned long long size = strtoull(size_text, NULL, 10), sent = 0;
    int out = unit_socket();
    if (out < 0) { printf("failed %s\n", strerrorname_np(errno)); return 3; }
    send_head(out, "POST", "/v1/output", "application/octet-stream", size);
    sha s;
    sha_init(&s);
    static unsigned char block[1 << 16];
    int ok = 1;
    while (sent < size) {
        size_t want = sizeof block;
        if (want > size - sent) want = (size_t)(size - sent);
        ssize_t got = read(0, block, want);
        if (got <= 0) break;
        sha_update(&s, block, (size_t)got);
        if (write_all(out, block, (size_t)got) < 0) { ok = 0; break; }
        sent += (unsigned long long)got;
    }
    char hex[65];
    sha_hex(&s, hex);
    if (sent < size) {
        /* drome must not store a body cut short; the connection is closed without the rest */
        close(out);
        printf("sha256=%s bytes=%llu post=none\n", hex, sent);
        return ok ? 4 : 3;
    }
    reader resp = {0};
    resp.fd = out;
    int ignored, post = read_head(&resp, &ignored);
    printf("sha256=%s bytes=%llu post=%d\n", hex, sent, post);
    while (rd_fill(&resp) > 0) {
        fwrite(resp.b + resp.at, 1, resp.n - resp.at, stdout);
        resp.at = resp.n;
    }
    close(out);
    return post ? 0 : 3;
}

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    if (argc == 3 && !strcmp(argv[1], "emit")) return emit(argv[2]);
    if (argc == 4 && !strcmp(argv[1], "relay")) return relay(argv[2], argv[3], 1);
    if (argc == 4 && !strcmp(argv[1], "hash")) return relay(argv[2], argv[3], 0);
    if (argc >= 2 && !strcmp(argv[1], "call") && argc >= 3) return call(argc - 2, argv + 2);
    if (argc == 4 && !strcmp(argv[1], "connect")) return tcp_connect(argv[2], argv[3]);
    if (argc == 3 && !strcmp(argv[1], "search")) return search(argv[2]);
    if (argc == 2 && !strcmp(argv[1], "run-script")) return run_script();
    if (argc == 4 && !strcmp(argv[3], "-")) {
        buf in = {0};
        char tmp[65536];
        ssize_t r;
        while ((r = read(0, tmp, sizeof tmp)) > 0) put(&in, tmp, (size_t)r);
        if (!in.p) put(&in, "", 0);
        return request(argv[1], argv[2], in.p);
    }
    if (argc == 3 || argc == 4) return request(argv[1], argv[2], argc == 4 ? argv[3] : NULL);
    fprintf(stderr, "usage: unit METHOD PATH [BODY] | call TOOL [K=V...] | connect HOST PORT | "
                    "search HEX | run-script | relay DIGEST SIZE | hash DIGEST SIZE | emit SIZE\n");
    return 2;
}

// SPDX-License-Identifier: Apache-2.0
/* mcptool: the started test tool of area 10.3 (BEHAVIOUR-SPECS.md, 10.3 and 10.4; specs/TOOLS.md,
 * T-13): an MCP server of the revision 2026-07-28 on its standard input and output, one JSON
 * message a line, compiled static by images.py into the image a started Tool names. It needs
 * nothing but libc.
 *
 * It lists `probe`, which answers in the call, and `slow`, whose run it keeps as a task for a
 * client that declares io.modelcontextprotocol/tasks. Each result's structuredContent, also
 * serialized as its one text part, holds:
 *   "arguments"  the arguments it received, as they came
 *   "record"     what this start saw: "start" (16 random hex digits, its own), "calls" (the
 *                tools/call it has received so far), "startedMs" and "answeredMs" (the clock at
 *                its start and at this answer), "resources" (the text of
 *                /run/tool/resources.json, or null), "gpus" (DROME_GPUS, or null), "tcp" and
 *                "sock" (what trying to reach out gave, where the script says to try),
 *                "artifacts" (for each artifact the arguments name: "hex", "read" bytes,
 *                "sha256" of what was read, "write": what writing under /artifacts gave),
 *                "lines" (the lines of /state/log after its own, where the script keeps state)
 *   "weights"    {"artifact", "bytes"} of what it wrote under /out, where the script says so
 *
 * What it does beyond that is the script baked into its image, /tool/script, one KEY=VALUE a line:
 *   list=other        tools/list names only `other`
 *   tool=NAME         a call of NAME is answered as one of `probe` is: a Tool of another name, such
 *                     as area 5.29's `st`, whose definition its manifest declares
 *   tcp=HOST:PORT     at each call, tries a TCP connection there, 3 s at most
 *   sock=PATH         at each call, tries to connect to the Unix socket PATH
 *   sleep=N           sleeps N seconds before it answers a call
 *   alloc=N           allocates and touches N MiB before it answers a call
 *   stderr=TEXT       writes TEXT and a newline to standard error at a call
 *   exit=N            exits with N at a call, before any answer
 *   state=1           appends a line to /state/log at each call
 *   state_bytes=N     with state: the line appended is N bytes long, its newline counted
 *   error_first=1     with state: answers isError while /state/log holds one line
 *   error_always=1    answers every call isError
 *   hold_first=1      with state: a call that finds /state/log empty or absent is answered with a
 *                     task that stays "working" for ever, whatever the client declared; one that
 *                     finds lines there is answered in the call
 *   refuse=1          answers every request with the JSON-RPC error -32601
 *   out=N             writes N bytes of its own to /out/<sha256> and names them at "weights"
 *   stdout_log=1      writes a log line, no JSON, to standard output at its start (breaks T-13)
 *   journal=MARK      keeps a journal in /state/journal, where the unit has a /state: a line
 *                     "MARK start <start>" at its start and "MARK request <start> <method> <tool>"
 *                     at each request, so that what a server received is read where drome keeps
 *                     its state, whatever became of its answers; each record then holds "starts",
 *                     the starts the journal counts
 *   start_log=1       appends a line to /state/log at its start, and each record holds "lines"
 *   exit_first=N      exits with N at a call, before any answer, while its journal counts one start
 *   exit_after=N      exits with status 1 N seconds after its start
 *   silent=1          reads every request and answers none
 *   older=1           also speaks the revision before, 2025-06-18 (T-14): answers `initialize` at
 *                     it, and then, on that connection, requests that carry no version; it lists
 *                     both revisions wherever it lists those it speaks
 * From section 11 the image may also hold, beside the script:
 *   /tool/tools.json     the array tools/list answers, in place of `probe` and `slow`; a call of
 *                        any tool it names ("name":"<tool>", written so) is answered as `probe` is
 *   /tool/tool.yaml      the template it serves as the resource drome://tool.yaml (T-15)
 *   /tool/skills.index   one "<skill>/<path>" a line: the file /tool/skills/<skill>/<path> is
 *                        served as skill://<skill>/<path> (T-16)
 * With no /tool/tool.yaml it answers resources/list and resources/read with method not found.
 * Every request's method is written to standard error, as "mcptool: request <method>".
 * MCPTOOL_SCRIPT names another script file, and MCPTOOL_ROOT a prefix for /artifacts, /out,
 * /state and /run/tool, for the self-test.
 */
#define _GNU_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <netdb.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

#define MODERN "2026-07-28"
#define OLDER "2025-06-18"
#define TASKS "io.modelcontextprotocol/tasks"

/* --- SHA-256 */

typedef struct { uint32_t h[8]; uint64_t n; unsigned char buf[64]; size_t fill; } sha_t;
static const uint32_t K[64] = {
    0x428a2f98,0x71374491,0xb5c0fbcf,0xe9b5dba5,0x3956c25b,0x59f111f1,0x923f82a4,0xab1c5ed5,
    0xd807aa98,0x12835b01,0x243185be,0x550c7dc3,0x72be5d74,0x80deb1fe,0x9bdc06a7,0xc19bf174,
    0xe49b69c1,0xefbe4786,0x0fc19dc6,0x240ca1cc,0x2de92c6f,0x4a7484aa,0x5cb0a9dc,0x76f988da,
    0x983e5152,0xa831c66d,0xb00327c8,0xbf597fc7,0xc6e00bf3,0xd5a79147,0x06ca6351,0x14292967,
    0x27b70a85,0x2e1b2138,0x4d2c6dfc,0x53380d13,0x650a7354,0x766a0abb,0x81c2c92e,0x92722c85,
    0xa2bfe8a1,0xa81a664b,0xc24b8b70,0xc76c51a3,0xd192e819,0xd6990624,0xf40e3585,0x106aa070,
    0x19a4c116,0x1e376c08,0x2748774c,0x34b0bcb5,0x391c0cb3,0x4ed8aa4a,0x5b9cca4f,0x682e6ff3,
    0x748f82ee,0x78a5636f,0x84c87814,0x8cc70208,0x90befffa,0xa4506ceb,0xbef9a3f7,0xc67178f2};
#define ROR(x, n) (((x) >> (n)) | ((x) << (32 - (n))))

static void sha_block(sha_t *s, const unsigned char *p) {
    uint32_t w[64], a, b, c, d, e, f, g, h, t1, t2;
    int i;
    for (i = 0; i < 16; i++)
        w[i] = (uint32_t)p[4 * i] << 24 | (uint32_t)p[4 * i + 1] << 16 | (uint32_t)p[4 * i + 2] << 8 | p[4 * i + 3];
    for (; i < 64; i++)
        w[i] = w[i - 16] + (ROR(w[i - 15], 7) ^ ROR(w[i - 15], 18) ^ (w[i - 15] >> 3)) + w[i - 7] +
               (ROR(w[i - 2], 17) ^ ROR(w[i - 2], 19) ^ (w[i - 2] >> 10));
    a = s->h[0]; b = s->h[1]; c = s->h[2]; d = s->h[3]; e = s->h[4]; f = s->h[5]; g = s->h[6]; h = s->h[7];
    for (i = 0; i < 64; i++) {
        t1 = h + (ROR(e, 6) ^ ROR(e, 11) ^ ROR(e, 25)) + ((e & f) ^ (~e & g)) + K[i] + w[i];
        t2 = (ROR(a, 2) ^ ROR(a, 13) ^ ROR(a, 22)) + ((a & b) ^ (a & c) ^ (b & c));
        h = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
    }
    s->h[0] += a; s->h[1] += b; s->h[2] += c; s->h[3] += d; s->h[4] += e; s->h[5] += f; s->h[6] += g; s->h[7] += h;
}

static void sha_init(sha_t *s) {
    static const uint32_t h0[8] = {0x6a09e667,0xbb67ae85,0x3c6ef372,0xa54ff53a,0x510e527f,0x9b05688c,0x1f83d9ab,0x5be0cd19};
    memcpy(s->h, h0, sizeof h0);
    s->n = 0;
    s->fill = 0;
}

static void sha_add(sha_t *s, const unsigned char *p, size_t n) {
    s->n += n;
    while (n) {
        size_t take = 64 - s->fill < n ? 64 - s->fill : n;
        memcpy(s->buf + s->fill, p, take);
        s->fill += take; p += take; n -= take;
        if (s->fill == 64) { sha_block(s, s->buf); s->fill = 0; }
    }
}

static void sha_hex(sha_t *s, char out[65]) {
    uint64_t bits = s->n * 8;
    unsigned char pad[72] = {0x80}, len[8];
    size_t padn = (s->fill < 56 ? 56 : 120) - s->fill;
    int i;
    for (i = 0; i < 8; i++) len[i] = (unsigned char)(bits >> (56 - 8 * i));
    sha_add(s, pad, padn);
    sha_add(s, len, 8);
    for (i = 0; i < 8; i++) sprintf(out + 8 * i, "%08x", s->h[i]);
}

/* --- a growing text */

typedef struct { char *p; size_t n, cap; } text_t;

static void add_n(text_t *t, const char *s, size_t n) {
    if (t->n + n + 1 > t->cap) {
        t->cap = (t->n + n + 1) * 2;
        t->p = realloc(t->p, t->cap);
        if (!t->p) _exit(70);
    }
    memcpy(t->p + t->n, s, n);
    t->n += n;
    t->p[t->n] = 0;
}

static void add(text_t *t, const char *s) { add_n(t, s, strlen(s)); }

static void add_str(text_t *t, const char *s) {   /* a JSON string, or null */
    char u[8];
    if (!s) { add(t, "null"); return; }
    add(t, "\"");
    for (; *s; s++) {
        unsigned char c = (unsigned char)*s;
        if (c == '"' || c == '\\') { u[0] = '\\'; u[1] = (char)c; add_n(t, u, 2); }
        else if (c == '\n') add(t, "\\n");
        else if (c < 0x20) { sprintf(u, "\\u%04x", c); add(t, u); }
        else add_n(t, (const char *)&c, 1);
    }
    add(t, "\"");
}

static void add_num(text_t *t, long long v) {
    char b[32];
    sprintf(b, "%lld", v);
    add(t, b);
}

/* --- reading JSON: enough to find a member of an object and to step over a value */

static const char *ws(const char *p) {
    while (*p == ' ' || *p == '\t' || *p == '\n' || *p == '\r') p++;
    return p;
}

static const char *skip(const char *p) {   /* the end of the value at p, or NULL */
    p = ws(p);
    if (*p == '"') {
        for (p++; *p && *p != '"'; p++)
            if (*p == '\\' && p[1]) p++;
        return *p ? p + 1 : NULL;
    }
    if (*p == '{' || *p == '[') {
        char close = *p == '{' ? '}' : ']';
        p = ws(p + 1);
        if (*p == close) return p + 1;
        for (;;) {
            if (close == '}') {
                if (!(p = skip(p))) return NULL;
                p = ws(p);
                if (*p != ':') return NULL;
                p++;
            }
            if (!(p = skip(p))) return NULL;
            p = ws(p);
            if (*p == close) return p + 1;
            if (*p != ',') return NULL;
            p++;
        }
    }
    if (!*p) return NULL;
    while (*p && *p != ',' && *p != '}' && *p != ']' && *p != ' ' && *p != '\n' && *p != '\r' && *p != '\t') p++;
    return p;
}

/* The value of `key` in the object at `obj`, as a copy of its text, or NULL. */
static char *member(const char *obj, const char *key) {
    const char *p, *k, *v, *e;
    size_t n = strlen(key);
    if (!obj) return NULL;
    p = ws(obj);
    if (*p != '{') return NULL;
    p = ws(p + 1);
    while (*p == '"') {
        k = p;
        if (!(p = skip(p))) return NULL;
        v = ws(p);
        if (*v != ':') return NULL;
        v = ws(v + 1);
        if (!(e = skip(v))) return NULL;
        if ((size_t)(p - k) == n + 2 && !memcmp(k + 1, key, n)) return strndup(v, (size_t)(e - v));
        p = ws(e);
        if (*p != ',') return NULL;
        p = ws(p + 1);
    }
    return NULL;
}

static char *unquoted(char *v) {   /* a JSON string with no escapes worth undoing, in place */
    size_t n;
    if (!v || v[0] != '"') return NULL;
    n = strlen(v);
    v[n - 1] = 0;
    return v + 1;
}

/* --- the script and the unit */

static char script[4096];
static const char *root = "";

static const char *opt(const char *key) {
    static char val[1024];
    size_t n = strlen(key);
    const char *p = script;
    while (*p) {
        const char *e = strchr(p, '\n');
        if (!e) e = p + strlen(p);
        if ((size_t)(e - p) > n && !memcmp(p, key, n) && p[n] == '=') {
            size_t m = (size_t)(e - p) - n - 1;
            if (m >= sizeof val) m = sizeof val - 1;
            memcpy(val, p + n + 1, m);
            val[m] = 0;
            return val;
        }
        p = *e ? e + 1 : e;
    }
    return NULL;
}

static long long now_ms(void) {
    struct timespec ts;
    clock_gettime(CLOCK_REALTIME, &ts);
    return (long long)ts.tv_sec * 1000 + ts.tv_nsec / 1000000;
}

static char *slurp(const char *path, size_t *len) {
    char full[1200];
    text_t t = {0};
    char buf[65536];
    ssize_t n;
    int fd;
    snprintf(full, sizeof full, "%s%s", root, path);
    if ((fd = open(full, O_RDONLY)) < 0) return NULL;
    add(&t, "");
    while ((n = read(fd, buf, sizeof buf)) > 0) add_n(&t, buf, (size_t)n);
    close(fd);
    if (len) *len = t.n;
    return t.p;
}

static const char *failed(void) {
    static char b[96];
    snprintf(b, sizeof b, "failed %s", strerror(errno));
    return b;
}

static const char *try_tcp(const char *where) {
    char host[256];
    const char *colon = strrchr(where, ':');
    struct addrinfo hints = {0}, *res;
    struct pollfd pfd;
    int fd, err = 0;
    socklen_t len = sizeof err;
    if (!colon || (size_t)(colon - where) >= sizeof host) return "failed bad address";
    memcpy(host, where, (size_t)(colon - where));
    host[colon - where] = 0;
    hints.ai_family = AF_INET;
    hints.ai_socktype = SOCK_STREAM;
    if (getaddrinfo(host, colon + 1, &hints, &res)) return "failed no such host";
    fd = socket(res->ai_family, SOCK_STREAM | SOCK_NONBLOCK, 0);
    if (fd < 0) return failed();
    if (connect(fd, res->ai_addr, res->ai_addrlen) == 0) { close(fd); return "connected"; }
    if (errno != EINPROGRESS) { close(fd); return failed(); }
    pfd.fd = fd;
    pfd.events = POLLOUT;
    if (poll(&pfd, 1, 3000) <= 0) { close(fd); return "failed timed out"; }
    getsockopt(fd, SOL_SOCKET, SO_ERROR, &err, &len);
    close(fd);
    if (!err) return "connected";
    errno = err;
    return failed();
}

static const char *try_sock(const char *path) {
    struct sockaddr_un a = {0};
    int fd = socket(AF_UNIX, SOCK_STREAM, 0), r;
    if (fd < 0) return failed();
    a.sun_family = AF_UNIX;
    strncpy(a.sun_path, path, sizeof a.sun_path - 1);
    r = connect(fd, (struct sockaddr *)&a, sizeof a);
    if (r) { const char *f = failed(); close(fd); return f; }
    close(fd);
    return "connected";
}

/* --- answering */

static char start_id[17];
static long long started_ms;
static int calls;
static struct { char id[33]; char *key; char *name; char *args; int gets, cancelled, done, held; } task;

static void say(const char *id, const char *body_key, const char *body) {
    text_t t = {0};
    add(&t, "{\"jsonrpc\":\"2.0\",\"id\":");
    add(&t, id ? id : "null");
    add(&t, ",\"");
    add(&t, body_key);
    add(&t, "\":");
    add(&t, body);
    add(&t, "}\n");
    fwrite(t.p, 1, t.n, stdout);
    fflush(stdout);
    free(t.p);
}

static void say_error(const char *id, int code, const char *message, const char *data) {
    text_t t = {0};
    add(&t, "{\"code\":");
    add_num(&t, code);
    add(&t, ",\"message\":");
    add_str(&t, message);
    if (data) { add(&t, ",\"data\":"); add(&t, data); }
    add(&t, "}");
    say(id, "error", t.p);
    free(t.p);
}

/* What the arguments' named artifacts gave: a JSON array. */
static void artifacts(text_t *t, const char *args) {
    const char *p = args;
    int first = 1;
    add(t, "[");
    while (p && (p = strstr(p, "\"sha256:"))) {
        char hex[65], path[160], sum[65], probe[200];
        size_t len = 0;
        char *data;
        int fd;
        p += 8;
        if (strlen(p) < 64) break;
        memcpy(hex, p, 64);
        hex[64] = 0;
        snprintf(path, sizeof path, "/artifacts/%s", hex);
        data = slurp(path, &len);
        if (!first) add(t, ",");
        first = 0;
        add(t, "{\"hex\":");
        add_str(t, hex);
        add(t, ",\"read\":");
        if (data) {
            sha_t s;
            sha_init(&s);
            sha_add(&s, (unsigned char *)data, len);
            sha_hex(&s, sum);
            add_num(t, (long long)len);
            add(t, ",\"sha256\":");
            add_str(t, sum);
            free(data);
        } else {
            add(t, "null,\"error\":");
            add_str(t, failed());
        }
        snprintf(probe, sizeof probe, "%s/artifacts/drome-test-write", root);
        fd = open(probe, O_WRONLY | O_CREAT, 0644);
        add(t, ",\"write\":");
        add_str(t, fd >= 0 ? "wrote" : failed());
        if (fd >= 0) close(fd);
        snprintf(probe, sizeof probe, "%s%s", root, path);
        fd = open(probe, O_WRONLY | O_APPEND);
        add(t, ",\"overwrite\":");
        add_str(t, fd >= 0 ? "opened" : failed());
        if (fd >= 0) close(fd);
        add(t, "}");
    }
    add(t, "]");
}

static int count_lines(const char *path, const char *holding) {   /* -1 when it cannot be read */
    char *data = slurp(path, NULL), *p, *e;
    int n = 0;
    if (!data) return -1;
    for (p = data; *p; p = *e ? e + 1 : e) {
        if (!(e = strchr(p, '\n'))) e = p + strlen(p);
        if (e > p && (!holding || memmem(p, (size_t)(e - p), holding, strlen(holding)))) n++;
    }
    free(data);
    return n;
}

/* A line of the journal, where the script keeps one and the unit has a /state. */
static void journal(const char *what, const char *a, const char *b) {
    const char *mark = opt("journal");
    char path[1200], m[256];
    FILE *f;
    if (!mark) return;
    snprintf(m, sizeof m, "%s", mark);   /* opt() answers from one buffer */
    snprintf(path, sizeof path, "%s/state/journal", root);
    if (!(f = fopen(path, "a"))) return;
    fprintf(f, "%s %s %s %s %s\n", m, what, start_id, a ? a : "-", b ? b : "-");
    fclose(f);
}

static int journal_starts(void) {
    const char *mark = opt("journal");
    char needle[300];
    if (!mark) return -1;
    snprintf(needle, sizeof needle, "%s start ", mark);
    return count_lines("/state/journal", needle);
}

static void start_log(void) {
    char path[1200];
    FILE *f;
    snprintf(path, sizeof path, "%s/state/log", root);
    if (!(f = fopen(path, "a"))) return;
    fprintf(f, "a start of %s\n", start_id);
    fclose(f);
}

static int state_lines(void) {
    char path[1200];
    char *data;
    int n = 0;
    FILE *f;
    snprintf(path, sizeof path, "%s/state/log", root);
    if (!(f = fopen(path, "a"))) return -1;
    if (opt("state_bytes")) {
        for (long i = atol(opt("state_bytes")); i > 1; i--) fputc('x', f);
        fputc('\n', f);
    } else {
        fprintf(f, "a line of %s\n", start_id);
    }
    fclose(f);
    if (!(data = slurp("/state/log", NULL))) return -1;
    for (char *p = data; *p; p++) n += *p == '\n';
    free(data);
    return n;
}

/* Writes `n` bytes of its own under /out, named by their digest; the object naming them. */
static void make_out(text_t *t, long n) {
    char *data = malloc((size_t)n + 1), sum[65], path[1300];
    sha_t s;
    FILE *f;
    long i;
    if (!data) { add(t, "null"); return; }
    for (i = 0; i < n; i++) data[i] = start_id[i % 16];
    sha_init(&s);
    sha_add(&s, (unsigned char *)data, (size_t)n);
    sha_hex(&s, sum);
    snprintf(path, sizeof path, "%s/out/%s", root, sum);
    if ((f = fopen(path, "w"))) { fwrite(data, 1, (size_t)n, f); fclose(f); }
    free(data);
    add(t, "{\"artifact\":\"sha256:");
    add(t, sum);
    add(t, "\",\"bytes\":");
    add_num(t, n);
    add(t, "}");
}

static int held_lines;   /* the lines a held call already counted, so that its result appends none */

/* The CallToolResult of one call, with `result_type` when it is not NULL. */
static char *result(const char *name, const char *args, const char *result_type) {
    text_t s = {0}, r = {0};
    char *res = slurp("/run/tool/resources.json", NULL);
    const char *o;
    int lines = -2, is_error = 0;
    if ((o = opt("state"))) {
        lines = held_lines ? held_lines : state_lines();
        is_error = opt("error_first") && lines == 1;
    }
    if (opt("error_always")) is_error = 1;
    if (lines == -2 && opt("start_log")) lines = count_lines("/state/log", NULL);
    add(&s, "{\"arguments\":");
    add(&s, args ? args : "{}");
    add(&s, ",\"tool\":");
    add_str(&s, name);
    add(&s, ",\"record\":{\"start\":");
    add_str(&s, start_id);
    add(&s, ",\"calls\":");
    add_num(&s, calls);
    add(&s, ",\"startedMs\":");
    add_num(&s, started_ms);
    add(&s, ",\"resources\":");
    add_str(&s, res);
    add(&s, ",\"gpus\":");
    add_str(&s, getenv("DROME_GPUS"));
    if ((o = opt("tcp"))) { add(&s, ",\"tcp\":"); add_str(&s, try_tcp(o)); }
    if ((o = opt("sock"))) { add(&s, ",\"sock\":"); add_str(&s, try_sock(o)); }
    add(&s, ",\"artifacts\":");
    artifacts(&s, args);
    if (lines != -2) { add(&s, ",\"lines\":"); add_num(&s, lines); }
    if (opt("journal")) { add(&s, ",\"starts\":"); add_num(&s, journal_starts()); }
    add(&s, ",\"answeredMs\":");
    add_num(&s, now_ms());
    add(&s, "}");
    if ((o = opt("out"))) { add(&s, ",\"weights\":"); make_out(&s, atol(o)); }
    add(&s, "}");
    add(&r, "{");
    if (result_type) { add(&r, "\"resultType\":"); add_str(&r, result_type); add(&r, ","); }
    add(&r, "\"content\":[{\"type\":\"text\",\"text\":");
    add_str(&r, s.p);
    add(&r, "}],\"structuredContent\":");
    add(&r, s.p);
    add(&r, is_error ? ",\"isError\":true}" : ",\"isError\":false}");
    free(s.p);
    free(res);
    return r.p;
}

static void at_call(void) {
    const char *o;
    calls++;
    if ((o = opt("stderr"))) { fprintf(stderr, "%s\n", o); fflush(stderr); }
    if ((o = opt("exit"))) exit(atoi(o));
    if ((o = opt("exit_first")) && journal_starts() == 1) exit(atoi(opt("exit_first")));
    if ((o = opt("alloc"))) {
        long mib = atol(o), i;
        for (i = 0; i < mib; i++) {
            char *p = malloc(1 << 20);
            if (!p) { fprintf(stderr, "mcptool: no memory after %ld MiB\n", i); exit(71); }
            memset(p, 0x5a, 1 << 20);
        }
    }
    if ((o = opt("sleep"))) sleep((unsigned)atoi(o));
}

static void task_wire(text_t *t, const char *status, const char *message) {
    add(t, "\"taskId\":");
    add_str(t, task.id);
    add(t, ",\"status\":");
    add_str(t, status);
    if (message) { add(t, ",\"statusMessage\":"); add_str(t, message); }
    add(t, ",\"createdAt\":\"2026-01-01T00:00:00.000Z\",\"lastUpdatedAt\":\"2026-01-01T00:00:00.000Z\""
           ",\"ttlMs\":null,\"pollIntervalMs\":250");
}

/* Whether /tool/tools.json names `name`, written "name":"<name>". */
static int listed(const char *tools, const char *name) {
    char needle[200];
    if (!tools || !name) return 0;
    snprintf(needle, sizeof needle, "\"name\":\"%s\"", name);
    return strstr(tools, needle) != NULL;
}

/* resources/list and resources/read, from the files of the image (T-15, T-16). */
static void resources(const char *id, const char *method, const char *params) {
    char *template = slurp("/tool/tool.yaml", NULL), *index = slurp("/tool/skills.index", NULL);
    text_t t = {0};
    if (!template) {
        say_error(id, -32601, "method not found", NULL);
    } else if (!strcmp(method, "resources/list")) {
        char *p = index, *e;
        add(&t, "{\"resultType\":\"complete\",\"resources\":[{\"uri\":\"drome://tool.yaml\","
                "\"name\":\"tool.yaml\",\"mimeType\":\"application/yaml\"}");
        for (; p && *p; p = *e ? e + 1 : e) {
            if (!(e = strchr(p, '\n'))) e = p + strlen(p);
            if (e == p) continue;
            add(&t, ",{\"uri\":\"skill://");
            add_n(&t, p, (size_t)(e - p));
            add(&t, "\",\"name\":\"");
            add_n(&t, p, (size_t)(e - p));
            add(&t, "\",\"mimeType\":\"text/markdown\"}");
        }
        add(&t, "]}");
        say(id, "result", t.p);
    } else {
        char *u = member(params, "uri"), *uri = unquoted(u), *text = NULL, path[1200];
        if (uri && !strcmp(uri, "drome://tool.yaml")) {
            text = strdup(template);
        } else if (uri && !strncmp(uri, "skill://", 8) && !strstr(uri, "..")) {
            snprintf(path, sizeof path, "/tool/skills/%s", uri + 8);
            text = slurp(path, NULL);
        }
        if (!text) {
            say_error(id, -32002, "Resource not found", NULL);
        } else {
            add(&t, "{\"resultType\":\"complete\",\"contents\":[{\"uri\":");
            add_str(&t, uri);
            add(&t, ",\"mimeType\":");
            add_str(&t, !strcmp(uri, "drome://tool.yaml") ? "application/yaml" : "text/markdown");
            add(&t, ",\"text\":");
            add_str(&t, text);
            add(&t, "}]}");
            say(id, "result", t.p);
        }
        free(text); free(u);
    }
    free(t.p); free(template); free(index);
}

static int opened;   /* with older=1: this connection was opened with `initialize` */

static void handle(const char *line) {
    char *id = member(line, "id"), *m = member(line, "method"), *params = member(line, "params");
    char *method = unquoted(m), *meta = member(params, "_meta");
    char *v = member(meta, "io.modelcontextprotocol/protocolVersion");
    char *version = unquoted(v);
    char *tools = slurp("/tool/tools.json", NULL);
    int older = opt("older") != NULL;
    const char *speaks = older ? "\"" MODERN "\",\"" OLDER "\"" : "\"" MODERN "\"";
    if (method) { fprintf(stderr, "mcptool: request %s\n", method); fflush(stderr); }
    if (method) {
        char *jn = member(params, "name");
        journal("request", method, unquoted(jn));
        free(jn);
    }
    if (opt("silent")) goto out;
    if (!method || !id) goto out;   /* a notification, or nothing to answer */
    if (opt("refuse")) { say_error(id, -32601, "method not found", NULL); goto out; }
    if (older && !version && !strcmp(method, "initialize")) {
        char *pv = member(params, "protocolVersion"), *asked = unquoted(pv);
        if (asked && !strcmp(asked, OLDER)) {
            opened = 1;
            say(id, "result", "{\"protocolVersion\":\"" OLDER "\",\"capabilities\":{\"tools\":{}},"
                "\"serverInfo\":{\"name\":\"mcptool\",\"version\":\"1\"}}");
        } else {
            text_t d = {0};
            add(&d, "{\"supported\":[");
            add(&d, speaks);
            add(&d, "],\"requested\":");
            add_str(&d, asked);
            add(&d, "}");
            say_error(id, -32022, "Unsupported protocol version", d.p);
            free(d.p);
        }
        free(pv);
    } else if (version ? strcmp(version, MODERN) != 0 : !opened) {
        text_t d = {0};
        add(&d, "{\"supported\":[");
        add(&d, speaks);
        add(&d, "],\"requested\":");
        add_str(&d, version);
        add(&d, "}");
        say_error(id, -32022, "Unsupported protocol version", d.p);
        free(d.p);
    } else if (!strcmp(method, "server/discover")) {
        char *template = slurp("/tool/tool.yaml", NULL);
        text_t d = {0};
        add(&d, "{\"resultType\":\"complete\",\"supportedVersions\":[");
        add(&d, speaks);
        add(&d, "],\"capabilities\":{\"tools\":{},");
        if (template) add(&d, "\"resources\":{},");
        add(&d, "\"extensions\":{\"" TASKS "\":{}}},"
            "\"_meta\":{\"io.modelcontextprotocol/serverInfo\":{\"name\":\"mcptool\",\"version\":\"1\"}},"
            "\"instructions\":\"The started test tool of drome's behaviour tests.\"}");
        say(id, "result", d.p);
        free(d.p); free(template);
    } else if (!strcmp(method, "resources/list") || !strcmp(method, "resources/read")) {
        resources(id, method, params);
    } else if (!strcmp(method, "tools/list")) {
        const char *o = opt("list");
        if (tools) {
            text_t d = {0};
            add(&d, "{\"resultType\":\"complete\",\"tools\":");
            add(&d, tools);
            add(&d, "}");
            say(id, "result", d.p);
            free(d.p);
        } else if (o && !strcmp(o, "other"))
            say(id, "result", "{\"resultType\":\"complete\",\"tools\":[{\"name\":\"other\","
                "\"description\":\"Another tool.\",\"inputSchema\":{\"type\":\"object\"}}]}");
        else
            say(id, "result", "{\"resultType\":\"complete\",\"tools\":[{\"name\":\"probe\","
                "\"description\":\"Reads one probe in a unit of its own and answers what it saw there.\","
                "\"inputSchema\":{\"type\":\"object\",\"properties\":{\"x\":{\"type\":\"integer\"}}}},"
                "{\"name\":\"slow\",\"description\":\"Runs as a task and answers what it was given.\","
                "\"inputSchema\":{\"type\":\"object\"}}]}");
    } else if (!strcmp(method, "tools/call")) {
        char *n = member(params, "name"), *name = unquoted(n), *args = member(params, "arguments");
        char *caps = member(meta, "io.modelcontextprotocol/clientCapabilities");
        char *k = member(meta, "drome/idempotencyKey");
        int hold = 0;
        at_call();
        if (opt("hold_first") && (held_lines = state_lines()) <= 1) hold = 1;
        const char *alias = opt("tool");
        if (!name || (tools ? !listed(tools, name)
                            : (strcmp(name, "probe") && strcmp(name, "slow") && !(alias && !strcmp(name, alias))))) {
            say_error(id, -32602, "no such tool", NULL);
        } else if (hold || (!strcmp(name, "slow") && caps && strstr(caps, TASKS))) {
            text_t t = {0};
            if (!(task.id[0] && k && task.key && !strcmp(k, task.key))) {
                int i;
                for (i = 0; i < 32; i++) task.id[i] = "0123456789abcdef"[rand() & 15];
                task.id[32] = 0;
                free(task.key); free(task.name); free(task.args);
                task.key = k ? strdup(k) : NULL;
                task.name = strdup(name);
                task.args = args ? strdup(args) : NULL;
                task.gets = task.cancelled = task.done = 0;
                task.held = hold;
            }
            add(&t, "{\"resultType\":\"task\",");
            task_wire(&t, "working", "started");
            add(&t, "}");
            say(id, "result", t.p);
            free(t.p);
        } else {
            char *r = result(name, args, "complete");
            say(id, "result", r);
            free(r);
        }
        free(n); free(args); free(caps); free(k);
    } else if (!strcmp(method, "tasks/get") || !strcmp(method, "tasks/cancel")) {
        char *tv = member(params, "taskId"), *tid = unquoted(tv);
        if (!tid || !task.id[0] || strcmp(tid, task.id)) {
            say_error(id, -32602, "no such task", NULL);
        } else if (!strcmp(method, "tasks/cancel")) {
            if (!task.done) task.cancelled = 1;
            say(id, "result", "{\"resultType\":\"complete\"}");
        } else {
            text_t t = {0};
            add(&t, "{\"resultType\":\"complete\",");
            if (task.cancelled) {
                task_wire(&t, "cancelled", "cancelled");
            } else if (task.held) {
                task_wire(&t, "working", "held");
            } else if (++task.gets <= 2 && !task.done) {
                task_wire(&t, "working", task.gets == 1 ? "step 1 of 2" : "step 2 of 2");
            } else {
                char *r = result(task.name, task.args, "complete");
                task.done = 1;
                task_wire(&t, "completed", "done");
                add(&t, ",\"result\":");
                add(&t, r);
                free(r);
            }
            add(&t, "}");
            say(id, "result", t.p);
            free(t.p);
        }
        free(tv);
    } else {
        say_error(id, -32601, "method not found", NULL);
    }
out:
    free(id); free(m); free(params); free(meta); free(v); free(tools);
}

static void end_now(int sig) { (void)sig; _exit(1); }

int main(void) {
    const char *path = getenv("MCPTOOL_SCRIPT");
    char *line = NULL;
    size_t cap = 0;
    unsigned char seed[8];
    int fd, i;
    FILE *f;
    if (getenv("MCPTOOL_ROOT")) root = getenv("MCPTOOL_ROOT");
    if ((f = fopen(path ? path : "/tool/script", "r"))) {
        size_t n = fread(script, 1, sizeof script - 1, f);
        script[n] = 0;
        fclose(f);
    }
    started_ms = now_ms();
    if ((fd = open("/dev/urandom", O_RDONLY)) < 0 || read(fd, seed, 8) != 8) {
        long long t = started_ms ^ ((long long)getpid() << 20);
        memcpy(seed, &t, 8);
    }
    if (fd >= 0) close(fd);
    for (i = 0; i < 8; i++) sprintf(start_id + 2 * i, "%02x", seed[i]);
    srand((unsigned)(seed[0] | seed[1] << 8 | seed[2] << 16 | (unsigned)seed[3] << 24));
    if (opt("stdout_log")) { printf("mcptool: started %s\n", start_id); fflush(stdout); }
    fprintf(stderr, "mcptool: started %s\n", start_id);
    journal("start", NULL, NULL);
    if (opt("start_log")) start_log();
    if (opt("exit_after")) { signal(SIGALRM, end_now); alarm((unsigned)atoi(opt("exit_after"))); }
    while (getline(&line, &cap, stdin) > 0)
        if (*ws(line)) handle(line);
    return 0;   /* its standard input closed (T-13) */
}

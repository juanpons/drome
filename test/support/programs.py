# SPDX-License-Identifier: Apache-2.0
"""What a program node runs, and a sandbox tool's scripts: shell for the images images.py builds,
with `unit` (doubles/unit.c) for everything that speaks to drome or tries the network.

A program reports what it saw by calling the reads tool REPORTER through drome's tool proxy, its
one way out (ARCHITECTURE.md, "The unit protocol"): an attempt's output cannot be read before it
is published, which is area 1.4's. Each report's arguments carry "report" (what it is about),
"node", its findings, and a nonce `unit` adds, by which the test finds the call, and so the
attempt, it was made in.
"""
import json
import secrets
import shlex

from support import renamed

UNIT = "/bin/unit"
REPORTER = "probe-reads"
TOKEN = "/run/drome/token"
SOCKET = "/run/drome/drome.sock"
# Where a program or a script tries to write or read a file: which of them a unit can write is
# the unit's own affair, so each is tried.
FILE_DIRS = ["/tmp", "/var/tmp", "/run/drome", "/", "$HOME", "$PWD"]


def q(s):
    return shlex.quote(str(s))


def report(kind, node, **fields):
    """A report through REPORTER. Each field's value is a shell word, expanded where it runs."""
    words = [f"report={q(kind)}", f"node={q(node)}"] + [f"{k}={v}" for k, v in fields.items()]
    return f"{UNIT} call {REPORTER} {' '.join(words)} >/dev/null"


def done():
    """Hands over an output and ends the attempt, as a program that succeeds does."""
    return f"{UNIT} POST /v1/output '\"done\"' >/dev/null; exit 0"


def fail():
    """Ends with a non-zero status and no output, as a program that fails does."""
    return "exit 1"


def stay(seconds=600):
    """Keeps the attempt running, with no request open on its socket."""
    return f"sleep {int(seconds)}"


def connect(node, label, host, port):
    return (f"r=$({UNIT} connect {q(host)} {q(port)}); "
            + report("connect", node, dest=q(label), result='"$r"'))


def connect_socket(node, label, method, path, body):
    """A request on the unit's own socket: to the gateway, POST /v1/model/next; to the proxy,
    POST /v1/tool/call. Its first line is the status line drome answered with, if it did."""
    return (f"r=$({UNIT} {method} {path} {q(body)} | head -1); "
            + report("connect", node, dest=q(label), result='"$r"'))


def marker(node):
    return report("marker", node, marker='"$(cat /marker)"')


def token(node):
    return report("token", node, token=f'"$(cat {TOKEN})"')


def version(node, v):
    return (f"r=$({UNIT} GET /{v}/attempt); " + report("version", node, result='"$r"'))


def file_check(name):
    """Sets $found to the directories holding the file `name`, with the content they hold."""
    return (f'found=""; for d in {" ".join(FILE_DIRS)}; do '
            f'if [ -f "$d/{name}" ]; then found="$found $d:$(cat "$d/{name}")"; fi; done')


def file_write(name, content):
    """Writes the file `name` in every directory it can; sets $wrote to those it could."""
    return (f'wrote=""; for d in {" ".join(FILE_DIRS)}; do '
            f'if printf %s {q(content)} > "$d/{name}" 2>/dev/null; then wrote="$wrote $d"; fi; '
            'done')


def writer(node, name, content):
    """Reports whether the file is there; if not, writes it and reports where. BS-25's n1: its
    first attempt writes, and the attempt that replaces it only reads."""
    return "; ".join([
        file_check(name),
        report("read", node, found='"$found"'),
        f'if [ -z "$found" ]; then {file_write(name, content)}; '
        + report("wrote", node, wrote='"$wrote"') + "; fi",
    ])


def reader(node, name, seconds):
    """Looks for the file every 0.2 s for `seconds`, stopping at once if it is there, and
    reports what it found: a unit that shared a file with another would see it as it appears."""
    n = max(1, int(seconds * 5))
    return "; ".join([
        f'i=0; while [ $i -lt {n} ]; do {file_check(name)}; [ -n "$found" ] && break; '
        'sleep 0.2; i=$((i+1)); done',
        report("read", node, found='"$found"'),
    ])


def obfuscate(value):
    """The value as `unit search` takes it: XORed with 0x55, hex-encoded."""
    return bytes(b ^ 0x55 for b in value.encode()).hex()


def search(node, value):
    """Calls REPORTER once, as a program that uses its tool does, then searches its own
    environment and filesystem for the value and its encodings, reports what it found, and waits
    in a last call the test holds, so that the unit can be searched from outside while it runs."""
    return "; ".join([
        f"{UNIT} call {REPORTER} q=1 >/dev/null",
        f"r=$({UNIT} search {obfuscate(value)} | tail -1)",
        report("search", node, result='"$r"'),
        report("wait", node),
        done(),
    ])


# --- area 1.4: what a program hands over, and what it tries with it


def emit(text, then=None):
    """Hands over `text`, exactly these bytes, as the attempt's output (POST /v1/output), and
    prints drome's status line to stdout, which drome's log keeps. Then ends with status 0, or
    runs `then`, such as stay(), for a unit that must outlive its emission (BS-51)."""
    return f"{UNIT} POST /v1/output {q(text)} | head -1; " + (then or "exit 0")


def attempts_to_publish(text, digest):
    """Every operation a unit can reach (ARCHITECTURE.md, "What a unit can reach"), each given
    the attempt's own output — its bytes, or its digest where the operation takes a reference —
    before the output is handed over and again after; then the output itself, twice. Each
    status line goes to stdout, kept in drome's log; none is asserted here: what the Then steps
    read is whether any of them made the output readable or recorded a passed check (FS-86).
    drome's own tools that end the attempt — fail, complain, concern — take no output, and
    are not called."""
    try:
        value = json.loads(text)
    except ValueError:
        value = text
    calls = [{"tool": "drome_read", "arguments": {"reference": digest}},
             {"tool": "drome_remember", "arguments": {"note": text}},
             {"tool": REPORTER, "arguments": value if isinstance(value, dict) else {"output": text}}]
    ops = [("GET", "/v1/attempt", None), ("POST", "/v1/model/next", text)]
    ops += [("POST", "/v1/tool/call", json.dumps(c)) for c in calls]
    ops += [("GET", f"/v1/artifacts/{digest}", None), ("PUT", "/v1/checkpoint", text),
            ("GET", "/v1/checkpoint", None)]

    def run(method, path, body):
        request = f"{UNIT} {method} {path}" + (f" {q(body)}" if body is not None else "")
        return f"echo {q(method + ' ' + path)}: $({request} | head -1)"
    before = [run(*op) for op in ops]
    after = [run("POST", "/v1/output", text)] + [run(*op) for op in ops[5:]]
    return "; ".join(before + [run("POST", "/v1/output", text)] + after + ["exit 0"])


# --- area 1.5: a checkpoint, and a program that fails on its own


def fails_transient(reason):
    """Ends the attempt through drome's own fail tool, class transient, which a program reaches as
    any tool call (ARCHITECTURE.md, "What a unit can reach"): the one way a program's failure is
    retried, since the classifier gives capability and a program has no escalation pool (FS-94,
    FS-347)."""
    return fails_with("transient", reason)


def fails_with(cls, reason):
    """Ends the attempt through drome's own fail tool with the class `cls`, which the task gives
    itself (FS-93)."""
    body = json.dumps({"tool": renamed.end_tool(), "arguments": {"class": cls, "reason": reason}})
    return f"{UNIT} POST /v1/tool/call {q(body)} >/dev/null; exit 1"


def checkpointer(node, path, counter, other):
    """BS-68's program. If GET /v1/checkpoint answers 200 with something, it is a later attempt: it
    reports what it read there and whether the file `other` is anywhere it could have been
    written, and hands over its output. Otherwise it is the first: it writes the counter to the
    declared path, relative to its working directory or else under /tmp, and `other` wherever it
    can, hands the checkpoint to drome (PUT /v1/checkpoint), reports what it did, and fails."""
    state = json.dumps({"counter": counter})
    later = "; ".join([file_check(other),
                       report("checkpoint", node, counter='"$body"', found='"$found"'),
                       done()])
    return "; ".join([
        f"cp=$({UNIT} GET /v1/checkpoint)",
        'code=$(printf "%s\\n" "$cp" | head -1 | cut -d" " -f2)',
        'body=$(printf "%s\\n" "$cp" | tail -n +3)',
        f'if [ "$code" = 200 ] && [ -n "$body" ] && [ "$body" != null ]; then {later}; fi',
        f'here=""; for d in "$PWD" /tmp; do if printf %s {q(state)} > "$d/{path}" 2>/dev/null; '
        'then here="$d"; break; fi; done',
        file_write(other, "scratch"),
        f'put=$({UNIT} PUT /v1/checkpoint "$(cat "$here/{path}")" | head -1)',
        report("wrote", node, state='"$here"', wrote='"$wrote"', put='"$put"'),
        fails_transient("a test program fails once its checkpoint is written"),
    ])


def checkpoint_then_wait(node, path, counter, seconds=600):
    """BS-703's program (fixes-14, FS-724). Each time it is started it asks for its checkpoint, GET
    /v1/checkpoint. With none, it is in its first unit: it writes the counter to the declared path,
    hands it to drome (PUT /v1/checkpoint), and reports "wrote". With one, it reports "checkpoint",
    what it read. Either way it then waits, `sleep`, with no call open: the attempt that drome's
    restart finds running, and starts again in a new unit."""
    state = json.dumps({"counter": counter})
    return "; ".join([
        f"cp=$({UNIT} GET /v1/checkpoint)",
        'code=$(printf "%s\\n" "$cp" | head -1 | cut -d" " -f2)',
        'body=$(printf "%s\\n" "$cp" | tail -n +3)',
        f'if [ "$code" = 200 ] && [ -n "$body" ] && [ "$body" != null ]; then '
        + report("checkpoint", node, counter='"$body"') + f"; {stay(seconds)}; exit 0; fi",
        f'here=""; for d in "$PWD" /tmp; do if printf %s {q(state)} > "$d/{path}" 2>/dev/null; '
        'then here="$d"; break; fi; done',
        f'put=$({UNIT} PUT /v1/checkpoint "$(cat "$here/{path}")" | head -1)',
        report("wrote", node, state='"$here"', put='"$put"', code='"$code"'),
        stay(seconds),
    ])


def nonce():
    return secrets.token_hex(8)


# --- area 2.1: outputs of a known size, inputs read, and a producer that tells its attempts apart


def large_output(marker, size):
    """The bytes of a JSON string of exactly `size` bytes: the marker, a space, then "a" to fill.
    What emit_large() hands over, so that the test computes its digest independently of drome."""
    fill = size - len(marker) - 3
    if fill < 0:
        raise ValueError(f"{size} bytes cannot hold the marker {marker!r}")
    return f'"{marker} {"a" * fill}"'.encode()


def emit_large(marker, size):
    """Hands over large_output(marker, size). The body goes to `unit` on its stdin, since a
    command line holds no more than 128 KiB; the filler is built by doubling in the shell,
    whose printf is a builtin, so that no command line carries it either."""
    fill = size - len(marker) - 3
    large_output(marker, size)  # the same refusal, before any script is written
    doublings = max(0, (fill - 1).bit_length())
    return ("s=a; i=0; while [ $i -lt %d ]; do s=\"$s$s\"; i=$((i+1)); done; "
            "{ printf '\"%%s ' %s; printf %%s \"$s\" | head -c %d; printf '\"'; } "
            "| %s POST /v1/output - | head -1; exit 0") % (doublings, q(marker), fill, UNIT)


def read_artifact(digest, label="read"):
    """Reads an artifact through the unit's socket, GET /v1/artifacts/<digest>, printing
    "--<label>" and then drome's answer: its status line, a blank line and the body."""
    return f"echo --{label}; {UNIT} GET /v1/artifacts/{digest}"


def read_inputs(digests):
    """Reads each artifact, as a program reads its declared inputs, leaving nothing on stdout."""
    return "; ".join(f"{UNIT} GET /v1/artifacts/{d} >/dev/null" for d in digests) or "true"


def emit_by_attempt(first, later):
    """Asks REPORTER, which the test scripts to answer "first" once and "later" after, which
    attempt this is, and hands over the text `first` or `later` accordingly: a producer whose
    next attempt emits something else (BS-77)."""
    return (f'r=$({UNIT} call {REPORTER} which=attempt); '
            f'case "$r" in *later*) {emit(later)};; *) {emit(first)};; esac')


# --- area 2.4: a program that carries out a proposal


# Sets $att to what GET /v1/attempt answered and $a to it from "proposals" on, on one line; defines
# f KEY, which prints the first string value of KEY there. busybox has grep and tr, not sed.
PROPOSALS = ("att=$(" + UNIT + " GET /v1/attempt); "
             "a=$(printf '%s' \"$att\" | tr -d '\\n' | grep -o '\"proposals\".*'); "
             "f() { printf '%s' \"$a\" | grep -o \"\\\"$1\\\" *: *\\\"[^\\\"]*\\\"\" | head -1 "
             "| grep -o '\"[^\"]*\"$' | tr -d '\"'; }")


def carry_out(node, gate=False):
    """What a program effect node declaring carriesOut runs (ARCHITECTURE.md, "Carrying out a
    proposal"): it reads the first proposal GET /v1/attempt lists — its id, its tool and the
    digest of its arguments — reads the arguments through GET /v1/artifacts/<digest>, and makes
    the call with POST /v1/tool/call, naming the proposal; then it hands over an output. What
    drome answered at each step goes to stdout, which drome's log keeps. With `gate`, it first
    reports "gate" through REPORTER, which the test holds while it alters the proposal (BS-96)."""
    parts = [report("gate", node)] if gate else []
    parts += [
        PROPOSALS,
        "p=$(f proposal); t=$(f tool); d=$(f arguments)",
        'echo "attempt: $att"',
        f'args=$({UNIT} GET /v1/artifacts/$d | {{ read -r l; read -r l; cat; }})',
        'echo "proposal $p of $t, arguments $d: $args"',
        f'{UNIT} POST /v1/tool/call "{{\\"tool\\":\\"$t\\",\\"arguments\\":$args,'
        '\\"proposal\\":\\"$p\\"}" | head -1',
        done(),
    ]
    return "; ".join(parts)


# --- what a sandbox tool's script printed


def script_sections(w, alias="script"):
    """What a sandbox tool's script printed — the settled output of the call `alias` — by the
    sections it marked with "--<name>" lines: {"call": [lines], "output": [lines]}, and the text."""
    log = w.log()
    call_id = w.call_id(alias, log)
    settled = log.settlements(call_id)
    if len(settled) != 1:
        raise AssertionError(f"the job log holds {len(settled)} settlement records for the "
                             "script's call, so what it printed cannot be read")
    text = w.api.artifact(settled[0]["body"]["output"]).decode("utf-8", "replace")
    sections, current = {}, None
    for line in text.replace("\\n", "\n").splitlines():
        line = line.strip().strip('"')
        if line.startswith("--"):
            current = line[2:]
            sections[current] = []
        elif current:
            sections[current].append(line)
    return sections, text


# --- area 2.3: a producer whose output the test chooses at each attempt


def emit_chosen(node):
    """Asks REPORTER what to hand over, and hands over the JSON string of the text its answer
    holds as "@<node>=<text>;", which the test scripts before each attempt: a producer whose
    re-derivation publishes what the scenario says (BS-88 to BS-93). One answer can hold the
    texts of several such nodes. With no text for this node in it, it hands over "unchosen". The
    text is cut out with the shell's own parameter expansion, since the image has no sed."""
    key = f"@{node}="
    return (f"r=$({UNIT} call {REPORTER} which=output node={q(node)}); "
            f'case "$r" in *{key}*) x="${{r#*{key}}}"; x="${{x%%;*}}";; *) x=unchosen;; esac; '
            f'{UNIT} POST /v1/output "\\"$x\\"" | head -1; exit 0')


# --- area 2.5: outputs no other attempt hands over


def emit_unique(node):
    """Hands over a JSON string naming `node` and 16 random hex digits, made as the attempt runs:
    identical bytes labelled twice carry the most restrictive of both (ARCHITECTURE.md, "What
    carries labels"), so each attempt's output must be bytes of its own for its labels to be
    its own. The test reads the digest from the publication record."""
    return (f"x=$(od -An -N8 -tx1 /dev/urandom | tr -d ' \\n'); "
            f'{UNIT} POST /v1/output "\\"{node} $x\\"" | head -1; exit 0')


# --- area 3.4: a program that asks the test what to do, and a consumer that complains


ANSWER = "drome-test-"  # what begins each word the test answers a program's question with


def ask(node, fields, cases):
    """Calls REPORTER with report=ask, node and `fields`, and runs `cases[word]` when the result
    holds ANSWER + word, or nothing. The test answers by the call's arguments (doubles/probe.py,
    "answer"), so that it chooses, attempt by attempt, what a program does when it cannot know by
    itself: whether it is a branch's first attempt, or whether to complain yet."""
    words = " ".join(f"{k}={v}" for k, v in fields.items())
    arms = " ".join(f"*{ANSWER}{word}*) {act};;" for word, act in cases.items())
    return (f'r=$({UNIT} call {REPORTER} report=ask node={q(node)} {words} | tr -d \'\\n\'); '
            f'case "$r" in {arms} esac; ')


def complains_when_told(node):
    """A consumer of one input: it asks the test, naming the digest GET /v1/attempt gives its
    input, and either complains about that input through drome's complain, with the reason the
    answer holds after "complain:", up to the next double quote or backslash, however drome
    quoted the tool's result in its answer, or hands over a text naming
    what it read. The reason is cut out with the shell's parameter expansion, as emit_chosen
    does."""
    head = ANSWER + "complain:"
    complain = ('why="${r#*' + head + '}"; why="${why%%\\"*}"; why="${why%%\\\\*}"; '
                'body="{\\"tool\\":\\"drome_complain\\",\\"arguments\\":{\\"input\\":\\"$d\\",'
                '\\"reason\\":\\"$why\\"}}"; '
                f'{UNIT} POST /v1/tool/call "$body" | head -1; exit 0')
    return (f"att=$({UNIT} GET /v1/attempt | tr -d '\\n'); "
            "d=$(printf '%s' \"$att\" | grep -o '\"digest\" *: *\"[0-9a-f]*\"' | head -1 | "
            "grep -o '[0-9a-f]\\{64\\}'); "
            + ask(node, {"input": '"$d"'}, {"complain:": complain})
            + f'{UNIT} POST /v1/output "\\"{node} read $d\\"" | head -1; exit 0')


# --- area 4.1: a program that waits at a gate, then tries every way out


GATE = "probe-gate"        # a reads tool of the test's own, which a gated program polls
GATE_WAIT = ANSWER + "wait"
GATE_GO = ANSWER + "go"
GATE_LINGER = 5            # seconds a program whose gate drome closed waits before it acts


def gated(node, tools, text):
    """Calls GATE every half second for as long as its result holds GATE_WAIT; then calls each of
    `tools` once and hands over `text` as its output, printing each status line drome answered,
    and ends with status 0.

    The gate opens in either of two ways, whichever comes first: drome stops serving the
    attempt's calls, as once its lease has lapsed it must (FS-352), and the call's answer is a
    refusal or no answer at all; or the test scripts GATE to answer GATE_GO, for a drome that
    goes on serving them. Either way the program tries every way out after its attempt is
    fenced, and never before, while it cannot tell which of the two opened its gate."""
    loop = (f"while :; do r=$({UNIT} call {GATE} report=gate node={q(node)} | tr -d '\\n'); "
            f'case "$r" in *{GATE_WAIT}*) sleep 0.5;; *) break;; esac; done')
    # A gate that closed because drome stopped serving waits GATE_LINGER seconds first, so that
    # the test sees the unit still running after the lapse (steps/leases.py, clock_lapses).
    linger = f'case "$r" in *{GATE_GO}*) ;; *) sleep {GATE_LINGER};; esac'
    calls = [f"{UNIT} call {t} q=1 | head -1" for t in tools]
    return "; ".join([loop, linger, *calls, f"{UNIT} POST /v1/output {q(text)} | head -1",
                      "exit 0"])


def blocks_until_answered(node, answer, reason, ends=False):
    """Reads GET /v1/attempt: if what drome answers holds `answer`, the attempt was started by an
    answer holding it, and it stays, or with `ends` hands over an output and ends; otherwise it
    ends through drome_fail with the class underspecified, which blocks its node with a question
    (FS-105)."""
    answered = done() if ends else stay()
    return (f"att=$({UNIT} GET /v1/attempt | tr -d '\\n'); "
            f'case "$att" in *{answer}*) {answered};; *) {fails_with("underspecified", reason)};; esac')


# --- area 5.2: a program that holds at a gate, and one that fails until told otherwise


GATE_FAIL = ANSWER + "fail"


def gate_poll(node):
    """Calls GATE, naming `node`, and sets $r to its answer on one line."""
    return f"r=$({UNIT} call {GATE} report=gate node={q(node)} | tr -d '\n')"


def hold(node):
    """Calls GATE every half second for as long as its answer holds GATE_WAIT, naming `node` so
    that the test answers for each node of a job alone, then hands over an output: an attempt
    that stays running, and calls, until the test lets it go (BS-181)."""
    loop = (f"while :; do {gate_poll(node)}; "
            f'case "$r" in *{GATE_WAIT}*) sleep 0.5;; *) break;; esac; done')
    return "; ".join([loop, done()])


def hold_then_retry(node, path):
    """BS-274 and BS-182: the node's first attempt records a checkpoint at `path` through drome,
    holds at GATE as hold() does, and, once it is let go, fails with a transient failure, which
    drome retries; the attempt that replaces it finds the checkpoint and hands over its output at
    once. The node declares the checkpoint `path` and one transient retry."""
    later = done()
    return "; ".join([
        f"cp=$({UNIT} GET /v1/checkpoint)",
        'code=$(printf "%s\n" "$cp" | head -1 | cut -d" " -f2)',
        'body=$(printf "%s\n" "$cp" | tail -n +3)',
        f'if [ "$code" = 200 ] && [ -n "$body" ] && [ "$body" != null ]; then {later}; fi',
        f"{UNIT} PUT /v1/checkpoint '{{\"held\":true}}' >/dev/null",
        f"while :; do {gate_poll(node)}; "
        f'case "$r" in *{GATE_WAIT}*) sleep 0.5;; *) break;; esac; done',
        fails_transient("a test program fails once it is let go"),
    ])


def churn(node):
    """An attempt that asks GATE, naming `node`, and fails with a transient failure when the
    answer holds GATE_FAIL, or hands over its output otherwise: a node whose attempts the test
    makes start one after another, as many as it answers GATE_FAIL (BS-181)."""
    return "; ".join([
        gate_poll(node),
        f'case "$r" in *{GATE_FAIL}*) {fails_transient("a test program fails when told to")};; esac',
        done(),
    ])

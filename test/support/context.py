# SPDX-License-Identifier: Apache-2.0
"""What a node's context looks like from the test model's side (ARCHITECTURE.md, "drome's API, from
area 1.3"): the requests tm received, their bytes and tokens, their parts, and the attempt each was
made in; and the digests of a job's records and artifacts, taken as the job runs (FS-74).

A request's size is counted as the gateway counts it: one token per 3 bytes of its body, rounded
up ("How drome counts tokens"). A **step request** carries the node's context; a **summary
request** begins with a system message "drome: summarise" (BEHAVIOUR-SPECS.md, 1.3: a check of a
request's parts is over step requests, a check of its size over every request)."""
import base64
import hashlib
import json
import threading
import time

from doubles.common import plain
from doubles.tm import is_summary, text_of
from support.records import Log, body_of, name_of

SUMMARY_PREFIX = "drome: summary of earlier steps:"
WARNING_PREFIX = "drome: budget warning:"
REMEMBERED_PREFIX = "drome: remembered"
PROPOSAL_PREFIX = "Proposal only:"


def tokens(data):
    return -(-len(data) // 3)


def filler(prefix, size):
    """ASCII text of exactly `size` bytes, beginning with `prefix`: as many tokens as a result of
    that size is counted as, whatever drome escapes, since nothing in it needs escaping."""
    if len(prefix) > size:
        raise ValueError(f"{prefix!r} is longer than {size} bytes")
    pad = "abcdefghij" * (size // 10 + 1)
    return (prefix + pad)[:size]


def raw(entry):
    """The request's bytes exactly as tm received them."""
    if "raw" not in entry:
        raise AssertionError(f"tm kept no bytes of request {entry.get('n')}")
    return base64.b64decode(entry["raw"])


def messages(entry):
    return (entry.get("body") or {}).get("messages") or []


def step_requests(entries):
    """The step requests among what tm received, in order: every request but summary requests."""
    return [e for e in entries if not e.get("summary") and not is_summary(e.get("body"))]


def summary_requests(entries):
    return [e for e in entries if e.get("summary") or is_summary(e.get("body"))]


def snapshot(entry):
    """The job log as it was when tm received the request."""
    snap = entry.get("log") or {}
    if "records" not in snap:
        raise AssertionError(f"tm could not read the job log at request {entry.get('n')}: "
                             f"{snap.get('error')}")
    return Log(snap["records"])


def attempt_of(entry, node):
    """The attempt of `node` current when the request arrived: the last one the log had started."""
    started = snapshot(entry).attempts_of(node)
    if not started:
        raise AssertionError(f"when tm received request {entry.get('n')}, the job log had started "
                             f"no attempt of {node}")
    return started[-1].get("attempt")


def calls_of(entry):
    """The tool-call ids of the assistant messages in the request, in order."""
    out = []
    for m in messages(entry):
        if m.get("role") == "assistant":
            out += [tc.get("id") for tc in m.get("tool_calls") or []]
    return out


def results_of(entry):
    """The tool messages in the request, as (tool_call_id, text)."""
    return [(m.get("tool_call_id"), text_of(m.get("content")))
            for m in messages(entry) if m.get("role") == "tool"]


def summaries_in(entry):
    """The summaries a request carries in place of a range of history: assistant messages
    beginning "drome: summary of earlier steps:", as the text after that prefix."""
    out = []
    for m in messages(entry):
        t = text_of(m.get("content"))
        if m.get("role") == "assistant" and t.startswith(SUMMARY_PREFIX):
            out.append(t[len(SUMMARY_PREFIX):].strip())
    return out


def warned(entry):
    return any(m.get("role") == "user" and text_of(m.get("content")).startswith(WARNING_PREFIX)
               for m in messages(entry))


def definitions(entry):
    """The tools the request defines, as {name without version: description}."""
    out = {}
    for t in (entry.get("body") or {}).get("tools") or []:
        f = (t or {}).get("function") or {}
        out[name_of(f.get("name"))] = f.get("description") or ""
    return out


def position(entry, needle):
    """Where `needle` first appears in the request's messages: (message index, offset), or None."""
    for i, m in enumerate(messages(entry)):
        k = text_of(m.get("content")).find(needle)
        if k >= 0:
            return i, k
    return None


def users_in_a_row(entry):
    """Where the request holds two user messages in a row: each index i whose message and the
    next both have the role `user` (ARCHITECTURE.md, "drome's API, from area 1.10")."""
    roles = [m.get("role") for m in messages(entry)]
    return [i for i in range(len(roles) - 1) if roles[i] == roles[i + 1] == "user"]


def order_problem(entry, needles):
    """None if each of `needles`, given as (name, text), first appears in the request's messages
    after the one before it, a message read from its start; else what was found instead."""
    found = [(name, position(entry, text)) for name, text in needles]
    missing = [name for name, p in found if p is None]
    if missing:
        return f"it does not carry {missing}"
    places = [p for _, p in found]
    if places != sorted(places) or len(set(places)) != len(places):
        return (f"the markers are at (message, offset) {dict(found)}, not in the order "
                f"{', '.join(name for name, _ in needles)}")
    return None


def results_present(markers, delivered, text):
    """Of the first `delivered` results, each with its marker in `markers`, the ones whose marker
    is in `text`, numbered from 1; and whether those missing are the oldest: the ones present
    are the last ones delivered."""
    present = [i for i, m in enumerate(markers[:delivered], 1) if m in text]
    return present, present == list(range(delivered - len(present) + 1, delivered + 1))


def model_output_text(data):
    """A model request's stored output as the text of its answer: the bytes themselves, or, if
    they are a JSON message or completion, its content."""
    text = data.decode("utf-8", "replace")
    try:
        v = json.loads(text)
    except ValueError:
        return text.strip()
    if isinstance(v, str):
        return v.strip()
    if isinstance(v, dict):
        if isinstance(v.get("content"), (str, list)):
            return text_of(v["content"]).strip()
        choices = v.get("choices") or []
        if choices and isinstance(choices[0], dict):
            msg = choices[0].get("message") or choices[0].get("delta") or {}
            return text_of(msg.get("content")).strip()
    return text.strip()


# --- digests of what the job log and the store hold, taken as the job runs (FS-74)


def digests_in(value):
    """Every artifact reference in a record: a value of 64 lowercase hex characters."""
    if isinstance(value, dict):
        for v in value.values():
            yield from digests_in(v)
    elif isinstance(value, list):
        for v in value:
            yield from digests_in(v)
    elif isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value):
        yield value


def record_digest(record):
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False).encode()).hexdigest()


class DigestWatch:
    """Reads the job's log every `period` seconds, from when the job is admitted until stop():
    the digest of each record the first time it is seen, and of each artifact a record references
    the first time drome serves it. Appends between two readings are taken together, which is
    as good as after each: a record is never changed by being appended after."""

    def __init__(self, socket, job, period=0.1):
        import drome
        self.drome = drome
        self.client = drome.Client(socket=str(socket))
        self.job = job
        self.period = period
        self.records = {}     # seq: the record's digest
        self.artifacts = {}   # an artifact's reference: the digest of its content
        self.errors = []
        self.readings = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        while not self._stop.is_set():
            self.take()
            self._stop.wait(self.period)

    def artifact(self, digest):
        """The artifact's content, or None if drome serves none."""
        try:
            data = self.client.artifact(digest)
        except self.drome.NotReachable:
            raise
        except Exception:  # noqa: BLE001 - not served: nothing to take
            return None
        return data.encode() if isinstance(data, str) else bytes(data)

    def read(self):
        return plain(self.client.view(job=self.job, show="log")["records"])

    def take(self):
        try:
            records = self.read()
        except Exception as e:  # noqa: BLE001 - kept; the Then says what was taken
            self.errors.append(f"{type(e).__name__}: {e}")
            return
        self.readings += 1
        for r in records if isinstance(records, list) else []:
            seq = r.get("seq")
            if seq in self.records:
                continue
            self.records[seq] = record_digest(r)
            for d in digests_in(body_of(dict(r))):
                if d not in self.artifacts:
                    try:
                        data = self.artifact(d)
                    except Exception:  # noqa: BLE001 - drome gone: taken at the next reading
                        continue
                    if data is not None:
                        self.artifacts[d] = hashlib.sha256(data).hexdigest()

    def stop(self):
        self._stop.set()
        self._thread.join(10)


def wait_until(ask, timeout, period=0.3):
    deadline = time.time() + timeout
    while time.time() < deadline:
        got = ask()
        if got:
            return got
        time.sleep(period)
    return ask()

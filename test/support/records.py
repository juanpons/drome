# SPDX-License-Identifier: Apache-2.0
"""The job log as area 1.1 reads it: ARCHITECTURE.md, "The log's records, as area 1.1 reads them".

Each record is what view(show='log') returns: `seq`, `kind`, `at`, `claim`, `body`, `prev`, `hash`,
with `body` canonical JSON. Only the kinds and fields that table names are read here."""
import hashlib
import json
import re
from datetime import datetime, timezone

from doubles.common import plain
from support import server_calls


# FS-90 and FS-91: the seven classes, and the three sources a class is given by.
CLASSES = ("transient", "capability", "underspecified", "policy", "upstream", "budget", "loop")
SOURCES = ("structural", "task", "classifier")


AT = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z")


def moment(at):
    """A record's `at` as seconds since the epoch. It is RFC 3339 in UTC with milliseconds,
    2026-09-26T01:02:03.456Z (ARCHITECTURE.md, "The log is one table"); anything else fails."""
    if not isinstance(at, str) or not AT.fullmatch(at):
        raise AssertionError(f"a record's at is {at!r}, not RFC 3339 in UTC with milliseconds")
    return datetime.strptime(at, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc).timestamp()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def name_of(ref):
    """A tool or model name without its version: "probe-reads@2" is "probe-reads". From area 11.1
    a model is offered a call of a server Tool as `<tool>_<call>` (FS-879), and the name read is
    the Tool's: "probe-reads_probe-reads" is "probe-reads" too, as is that name behind the Claude
    Code wire's prefix. No name drome gives a Tool, a Model or a Check holds a `_`, and a tool
    drome itself offers, "drome_read", is read whole (support/server_calls.py)."""
    return server_calls.tool_of(ref)


def body_of(record):
    b = record.get("body")
    if isinstance(b, (bytes, bytearray)):
        b = b.decode()
    if isinstance(b, str):
        try:
            return json.loads(b)
        except ValueError:
            raise AssertionError(f"record {record.get('seq')} has a body that is not JSON: {b[:200]!r}")
    return b or {}


# OQ-22 (ARCHITECTURE.md, "drome's API, from area 6.5, for OQ-22"): the written text of a record
# of these kinds leaves its body for `text`, the digest of a JSON object that holds it under these
# names, read through artifact().
WRITTEN = {"question": ("needed", "why", "options"), "answer": ("answer", "note"),
           "attempt-ended": ("reason",), "closing": ("reason",), "node": ("reason",),
           "failed": ("reason",), "supersession": ("reason",), "acceptance": ("judgeReason",)}


def inline_text(kind, body):
    """The written text a record of `kind` held in its body before OQ-22's build: a supersession's
    `reason.text` as "reason", an acceptance's `judge.reason` as "judgeReason"."""
    if kind == "supersession":
        reason = body.get("reason")
        return {"reason": reason.get("text") if isinstance(reason, dict) else None}
    if kind == "acceptance":
        return {"judgeReason": (body.get("judge") or {}).get("reason")}
    return {k: body.get(k) for k in WRITTEN.get(kind, ())}


def written(api, record):
    """The written text of a log record, {name: value}, as WRITTEN names it: what its `text`
    resolves to through artifact(). A record with no `text` was written by a drome before OQ-22's
    build, which held its text inline, and is read there, so that the closed areas' steps read
    either; BS-320 alone requires `text` (steps/erasure.py)."""
    kind, body = record.get("kind"), body_of(record)
    digest = body.get("text")
    if digest is None:
        return inline_text(kind, body)
    res = api.resolution(digest)
    if "data" not in res:
        raise AssertionError(f"the text {digest} of the {kind} record {record.get('seq')} does not "
                             f"resolve: {res.get('status')} {res.get('error')!r} {res.get('body')!r}")
    try:
        got = json.loads(res["data"])
    except ValueError:
        raise AssertionError(f"the text {digest} of the {kind} record {record.get('seq')} is not "
                             f"JSON: {res['data'][:200]!r}") from None
    if not isinstance(got, dict):
        raise AssertionError(f"the text {digest} of the {kind} record {record.get('seq')} is "
                             f"{got!r}, not an object")
    return got


class Log:
    """One reading of a job's log, in `seq` order."""

    def __init__(self, records):
        records = plain(records)
        if isinstance(records, dict) and "records" in records:
            records = records["records"]
        if not isinstance(records, list):
            raise AssertionError(f"view(show='log') returned {type(records).__name__}, not a list of records")
        self.records = sorted(records, key=lambda r: r.get("seq", 0))
        for r in self.records:
            r["body"] = body_of(r)

    def __len__(self):
        return len(self.records)

    def kind(self, kind, **fields):
        return [r for r in self.records if r.get("kind") == kind
                and all(r["body"].get(k) == v for k, v in fields.items())]

    def upto(self, seq):
        log = Log([])
        log.records = [r for r in self.records if r.get("seq", 0) <= seq]
        return log

    # --- attempts and calls

    def attempt_node(self):
        return {r["body"].get("attempt"): r["body"].get("node") for r in self.kind("attempt-started")}

    def attempts_of(self, node):
        return [r["body"] for r in self.kind("attempt-started") if r["body"].get("node") == node]

    def intents(self, node=None, target=None, target_kind=None):
        """Intent records, in order; of `node`'s attempts, to `target` (a tool or model name)."""
        nodes = self.attempt_node()
        out = []
        for r in self.kind("intent"):
            b = r["body"]
            t = b.get("target") or {}
            if target is not None and name_of(t.get("name")) != target:
                continue
            if target_kind is not None and t.get("kind") != target_kind:
                continue
            if node is not None and nodes.get(b.get("attempt")) != node:
                continue
            out.append(r)
        return out

    def intent(self, call):
        found = [r for r in self.kind("intent") if r["body"].get("call") == call]
        return found[0] if found else None

    def settlements(self, call=None):
        return [r for r in self.kind("settlement") if call is None or r["body"].get("call") == call]

    def closings(self, call=None):
        return [r for r in self.kind("closing") if call is None or r["body"].get("call") == call]

    def catalogue(self, call=None):
        return [r for r in self.kind("catalogue") if call is None or r["body"].get("call") == call]

    def responses(self, call):
        return self.kind("response", call=call)

    def ended(self, call):
        return bool(self.settlements(call) or self.closings(call))

    def open_intents(self, target, target_kind):
        """Calls to `target` whose intent is recorded and that are neither settled nor closed."""
        return [r["body"]["call"] for r in self.intents(target=target, target_kind=target_kind)
                if not self.ended(r["body"].get("call"))]

    # --- the invariants FS-3, FS-20 and FS-23

    def repeated(self, kind):
        """Call ids found in more than one record of `kind`, with their counts."""
        counts = {}
        for r in self.kind(kind):
            c = r["body"].get("call")
            counts[c] = counts.get(c, 0) + 1
        return {c: n for c, n in counts.items() if n > 1}

    def settled_without_catalogue(self):
        """For each append, the settled calls with no catalogue entry in the log up to it: the
        first state of the log that breaks FS-23, as (seq, calls), or None."""
        settled, catalogued = set(), set()
        for r in self.records:
            c = r["body"].get("call")
            if r.get("kind") == "settlement":
                settled.add(c)
            elif r.get("kind") == "catalogue":
                catalogued.add(c)
            missing = settled - catalogued
            if missing:
                return r.get("seq"), sorted(map(str, missing))
        return None

    def failure_violations(self):
        """What FS-90 and FS-91 forbid: a failed attempt with no class, another class than the
        seven, more than one, no source of the three, or no evidence record the log holds."""
        seqs = {r.get("seq") for r in self.records}
        out, failed = [], {}
        for r in self.kind("attempt-ended"):
            b = r["body"]
            if b.get("outcome") != "failed":
                continue
            a = b.get("attempt")
            failed[a] = failed.get(a, 0) + 1
            if not isinstance(b.get("class"), str) or b.get("class") not in CLASSES:
                out.append(f"FS-90: attempt {a} failed with the class {b.get('class')!r}, not "
                           "one of the seven")
            if b.get("classSource") not in SOURCES:
                out.append(f"FS-91: the class of attempt {a} names the source "
                           f"{b.get('classSource')!r}, not one of {', '.join(SOURCES)}")
            ev = b.get("evidenceRecords")
            if not isinstance(ev, list) or not ev:
                out.append(f"FS-91: the class of attempt {a} references no evidence record: "
                           f"evidenceRecords is {ev!r}")
            else:
                missing = [x for x in ev if x not in seqs or x == r.get("seq")]
                if missing:
                    out.append(f"FS-91: the class of attempt {a} references the records {missing}, "
                               "which the log does not hold")
        out += [f"FS-90: attempt {a} is recorded failed {n} times, so with {n} classes"
                for a, n in failed.items() if n > 1]
        return out

    def invariant_violations(self):
        """What FS-3, FS-20 and FS-23 forbid, found anywhere in this log."""
        out = []
        for c, n in self.repeated("settlement").items():
            out.append(f"FS-3: call {c} has {n} settlement records")
        for c, n in self.repeated("catalogue").items():
            out.append(f"FS-20: call {c} has {n} catalogue entries")
        bad = self.settled_without_catalogue()
        if bad:
            out.append(f"FS-23: after the append of seq {bad[0]}, settled calls {bad[1]} "
                       "have no catalogue entry")
        return out


# Classes drome recovers from by starting another attempt of the node: a retry (FS-97) and an
# escalation (FS-100).
RECOVERED_BY_ATTEMPT = {"transient": "retry", "capability": "escalation"}


def the_attempt(log, node, cls):
    """The attempt a step about "the attempt of <node>" means: its one attempt. A node that failed
    with a class drome recovers from by starting another attempt may have more, each naming that
    recovery in its attempt-started record; the step then means the first, which the scenario's
    action made fail (a fuse's judge that times out, BS-130). Any other class, or any other
    later attempt, and the node must have exactly one."""
    started = log.attempts_of(node)
    ids = [a.get("attempt") for a in started]
    if not ids:
        raise AssertionError(f"the job log records no attempt of {node}")
    if len(ids) == 1:
        return ids[0]
    kind = RECOVERED_BY_ATTEMPT.get(cls)
    others = [(a.get("attempt"), (a.get("recovery") or {}).get("kind")) for a in started[1:]]
    if kind is None or any(k not in ("retry", "escalation") for _, k in others):
        raise AssertionError(f"{node} has {len(ids)} attempts, {ids}, not one; the later ones "
                             f"started as (attempt, recovery) {others}")
    return ids[0]

# SPDX-License-Identifier: Apache-2.0
"""Output contracts, as area 1.4 reads them: ARCHITECTURE.md, "drome's API, from area 1.4".

An attempt hands over its output with an `emitted` record, naming its digest; the checker then
appends a `check` record per check it applies, and one `publication` record once they all pass.
The helpers here find those records for an attempt or a node, and watch for an emission to kill
the producer's unit as soon as it happens.
"""
import json
import threading

from doubles.common import plain
from support.records import Log, name_of, sha256

# A check's result, as its record names it; the first three are a check that ran to its end.
RESULTS = {"pass", "fail", "undecided", "error"}
COMPLETED = {"pass", "fail", "undecided"}

# The Checks the scenarios name, each a script over the output, the read-only file
# /run/drome/output in the Check's own unit. Exit 0 is a pass, 1 a fail (FS-366); what the
# script prints is the result's detail.
OUTPUT = "/run/drome/output"
CHECKS = {
    "inv-nonempty": (f'if test -s {OUTPUT}; then echo "the output is not empty"; exit 0; fi; '
                     'echo "the output is empty"; exit 1'),
    "chk-runs": (f'if cat {OUTPUT} >/dev/null; then echo "the check ran over the output"; '
                 'exit 0; fi; echo "the output could not be read"; exit 1'),
}
# What a contract holds, as BS-255 names it: the schema the Background gives n1, or one Check.
SCHEMA = {"type": "object", "required": ["answer"]}
INVARIANT, EXECUTABLE = "inv-nonempty", "chk-runs"
# Area 1.9's Check (BS-451): it writes what the scenario says, and fails every output.
FAILS_WRITING = "chk-fails-writing"
CUT = 4000  # the bytes of a check's output the next attempt reads (FS-499)


def writes_and_fails(written):
    """The script of FAILS_WRITING: `written`, ASCII with no quote, printed with no line ending,
    then exit 1."""
    if "'" in written or not written.isascii():
        raise ValueError("a Check writes ASCII with no single quote")
    return f"printf '%s' '{written}'; exit 1"


def written_bytes(start, size, end):
    """`size` bytes of ASCII, beginning with `start` and ending in `end`; between, a count every
    ten bytes, so that no stretch of it repeats."""
    middle = size - len(start) - len(end)
    if middle < 0:
        raise ValueError(f"{start!r} and {end!r} are longer than {size} bytes")
    counted = "".join(f"{i:09d}." for i in range(middle // 10 + 1))[:middle]
    return start + counted + end


def register_check(w, name):
    if name not in CHECKS:
        raise AssertionError(f"the tests define no Check {name}: {sorted(CHECKS)}")
    w.checks[name] = CHECKS[name]
    w.apply([w.check_manifest(name)])


def holding(w, strength):
    """An output contract of `strength` holding exactly what backs it (FS-345): the schema above,
    or one Check of the kind, registered now."""
    if strength == "schema":
        return {"schema": dict(SCHEMA), "strength": strength}
    if strength == "invariants":
        register_check(w, INVARIANT)
        return {"invariants": [INVARIANT], "strength": strength}
    if strength == "executable":
        register_check(w, EXECUTABLE)
        return {"checks": [EXECUTABLE], "strength": strength}
    raise AssertionError(f"{strength!r} is not a contract's strength")


def attempts_named(w, name):
    """The attempts a scenario means by `name`: the attempt it aliases, or every attempt of the
    node it names, in the order they started."""
    if name in w.attempt_aliases or name in w.attempt_specs:
        return [w.attempt_id(name)]
    w.node_spec(name)
    return [a.get("attempt") for a in w.log().attempts_of(name)]


def emitted(w, name, log=None):
    """The `emitted` records of what `name` names, in order."""
    log = log or w.log()
    attempts = attempts_named(w, name)
    return [r for r in log.kind("emitted") if r["body"].get("attempt") in attempts]


def node_of(w, name):
    if name in w.attempt_aliases or name in w.attempt_specs:
        return w.node_name
    return name


def scripted(w, name):
    """The bytes the scenario scripted the node to hand over, if it did."""
    data = w.emitted.get(node_of(w, name))
    if data is None:
        raise AssertionError(f"the scenario never scripted what {node_of(w, name)} emits")
    return data


def digests(w, name, log=None):
    """Every digest the output of `name` may be stored under: what its `emitted` records name,
    and the digest of the bytes the scenario scripted, whether or not drome recorded them."""
    found = [r["body"].get("output") for r in emitted(w, name, log)]
    mine = sha256(scripted(w, name))
    return [d for d in dict.fromkeys(found + [mine]) if d]


def output_of(w, name, log=None):
    """The one output `name` handed over: its `emitted` record's digest. Fails if there is none,
    since a check of an output never handed over cannot complete."""
    found = emitted(w, name, log)
    if not found:
        raise AssertionError(f"the job log holds no emitted record of {name}: "
                             f"{node_of(w, name)} handed over no output")
    return found[-1]["body"].get("output")


def checks_on(log, digest):
    return [r for r in log.kind("check") if r["body"].get("artifact") == digest]


def publications_of(log, digest=None, node=None):
    return [r for r in log.kind("publication")
            if (digest is None or r["body"].get("artifact") == digest)
            and (node is None or r["body"].get("node") == node)]


def described(records):
    return [{k: r["body"].get(k) for k in ("attempt", "check", "version", "result", "ranIn",
                                           "detail", "artifact", "node")
             if k in r["body"]} for r in records]


def check_named(record):
    return name_of(record["body"].get("check"))


class KillOnEmit:
    """Reads the job's log every `period` seconds, from when the job is admitted until stop();
    as soon as the attempt `attempt()` names has an `emitted` record, kills that attempt's unit of
    `role` through the API (ARCHITECTURE.md, "Units"). What happened is kept in `outcome`: the
    unit killed, or the state it had already reached if drome had stopped it first, since both
    leave no producer running when the check runs; any failure in `errors`."""

    def __init__(self, socket, job, attempt, role="program", period=0.05):
        import drome
        self.drome = drome
        self.client = drome.Client(socket=str(socket))
        self.job, self.attempt, self.role, self.period = job, attempt, role, period
        self.outcome = None
        self.unit = None
        self.errors = []
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        while not self._stop.is_set() and self.outcome is None:
            try:
                self.take()
            except Exception as e:  # noqa: BLE001 - kept; the step that needs it fails with it
                self.errors.append(f"{type(e).__name__}: {e}")
            self._stop.wait(self.period)

    def take(self):
        log = Log(plain(self.client.view(job=self.job, show="log")["records"]))
        a = self.attempt(log)
        if not a or not log.kind("emitted", attempt=a):
            return
        units = self.units()
        mine = [u for u in units if u.get("attempt") == a and u.get("role") == self.role]
        if not mine:
            self.errors.append(f"client.units() lists no {self.role} unit of {a}: {units}")
            self.outcome = "no unit"
            return
        u = mine[0]
        self.unit = u.get("unit") or u.get("id")
        try:
            self.client.kill_unit(self.unit)
            self.outcome = "killed"
        except self.drome.NotReachable:
            raise
        except Exception as e:  # noqa: BLE001 - a unit drome already stopped cannot be killed
            state = next((x.get("state") for x in self.units()
                          if (x.get("unit") or x.get("id")) == self.unit), None)
            if state in ("stopped", "removed"):
                self.outcome = f"already {state}"
            else:
                self.errors.append(f"kill_unit({self.unit}) raised {type(e).__name__}: {e}, and "
                                   f"the unit is {state!r}")
                self.outcome = "not killed"

    def units(self):
        got = plain(self.client.units(self.job))
        if isinstance(got, dict):
            got = got.get("units")
        return got if isinstance(got, list) else []

    def wait(self, timeout):
        self._thread.join(timeout)

    def stop(self):
        self._stop.set()
        self._thread.join(5)


def readers_of(log, digests):
    """The nodes given any of `digests` as an input: their `ready` or `attempt-started` records'
    inputs name it (ARCHITECTURE.md, "As built in area 2.1"). A failed output is readable by its
    digest as evidence (FS-694), so what is checked is that no node reads it, not that the store
    refuses it."""
    digests = {d for d in digests if d}
    found = []
    for r in log.records:
        if r.get("kind") not in ("ready", "attempt-started"):
            continue
        named = json.dumps((r["body"] or {}).get("inputs") or [])
        if any(d in named for d in digests):
            found.append((r["body"].get("node"), r.get("kind"), r["body"].get("inputs")))
    return found

# SPDX-License-Identifier: Apache-2.0
"""Batch fixes-21's support: stops, removals and what a run leaves (BEHAVIOUR-SPECS.md, 1.4,
BS-975 to BS-978; FUNCTIONAL-SPECS.md, FS-977 to FS-980; ARCHITECTURE.md, "Stops, removals and
what a run leaves, for batch fixes-21", and the row "Removals" of "Test seams").

- **The seam "Removals"** is reached as every seam is, `client.seams.<operation>(…)` for
  `POST /v0/seams/<operation>`, drome-wide like `unit_start_fails(count=1)` and
  `runtime_profile(without)`, since a scenario's drome is its own. Test build only (FS-341):

  | Request | Client | What it does |
  |---|---|---|
  | `POST /v0/seams/delay-cleanup {"seconds"}` | `delay_cleanup(seconds)` | From now on, each attempt's clean-up (what removes its unit and deletes `attempts/<attempt>` and `sandboxes/<attempt>`) waits `seconds` before it does anything |
  | `POST /v0/seams/delay-removal {"seconds"}` | `delay_removal(seconds)` | From now on, each removal of a unit, once begun, waits `seconds` before it asks containerd for anything |
  | `POST /v0/seams/task-delete-fails {"count", "when"}` | `task_delete_fails(count, when)` | From now on, the first `count` deletions drome asks of each unit's task fail with containerd's `ttrpc: closed`: `when` `"before"`, without containerd being asked; `"after"`, once containerd has deleted the task |

  The specs fix no interface; this one is the tests' choice, stated in the PR for the build
  session. A test build also logs each deletion of a unit's task it asks, real or failed by the
  seam, as one line of drome's own log (its stderr) holding `deletion of the task of the unit
  <unit> asked` (DELETION below).
- **"drome's log"** in these steps is drome's own log, the scenario's `drome.log`, where today's
  lines `<attempt>: unit <u> could not be removed: …` and `stopping: the unit <u> could not be
  removed: …` already are; both hold `unit <u> could not be removed` (NOT_REMOVED).
- **The units** are j1's one node, n1: a program that sleeps (the Background's program node,
  its contract kept, never reached), or a derivation whose call of the sandbox Tool sleeps in its
  sandbox unit (area 7.11's `sandbox_unit`). Each is noted with its attempt, its instance (its
  `drome.instance` label) and its snapshot key, read while it runs.
- **A start has removed what earlier runs left** once drome's log, after that start, holds the
  line it already writes then, `what earlier runs left is removed: …` (runner.rs, `remove_left`;
  ARCHITECTURE: "The start's log line counts them").
- **A unit the scenario leaves behind on purpose** (BS-978's third row) is removed when the
  scenario ends, its task killed first, by the scenario's own clean-up, besides World.remove_units.
"""
import re
import time

from doubles import sandbox
from support import host_memory as hm
from support import programs
from support import resources as rs
from support import runtime
from support.namespaces import SNAPSHOTTER
from support.world import UNIT_WAIT

DELETION = re.compile(r"\bdeletion of the task of the unit (\S+) asked\b")
NOT_REMOVED = re.compile(r"\bunit (\S+) could not be removed\b")
EARLIER_REMOVED = "what earlier runs left is removed"
REMOVAL_WAIT = 30.0      # the longest a unit's removal is waited for: 3 tries a second apart, delays
START_WAIT = 120.0       # the longest a start's removal of what earlier runs left is waited for
QUIET = 3.0              # how long the count of deletions must stay put to be the count
STOP_WAIT = 60.0         # the longest drome is waited for to exit after SIGTERM
KILL_TO_STOP = 0.3       # seconds between the unit's kill and drome's SIGTERM
FOLDERS = ("attempts", "sandboxes")


def state(w):
    return w.res.setdefault("removals", {})


# --- the unit that runs


def program_unit(w):
    """n1, the Background's program node, made a program that sleeps: its running unit."""
    node = w.node_name
    if not node:
        raise AssertionError("the scenario names no node before this step")
    spec = w.node_spec(node)
    if not spec.get("program"):
        w.program(node)
        spec["tools"] = []
    spec["program"]["script"] = programs.stay(rs.LONG)
    w.ensure_applied()
    a = w.wait_attempt(node)
    return w.unit_id(w.wait_unit(a, "program", {"running"}))


UNITS = {"the unit of a program node": program_unit,
         "the sandbox unit of a derivation node": hm.sandbox_unit}


def snapshot_key(unit):
    try:
        return runtime.container(unit).get("SnapshotKey") or None
    except AssertionError:
        return None


def running(w, what):
    """Starts `what`, and notes its unit, attempt, instance and snapshot key."""
    unit = UNITS[what](w)
    attempt = next((u.get("attempt") for u in w.units() if w.unit_id(u) == unit), None)
    if not attempt:
        raise AssertionError(f"drome names no attempt for the unit {unit} of {what}")
    instance = sandbox.labels_of(unit).get("drome.instance")
    if not instance:
        raise AssertionError(f"the unit {unit} of {what} carries no drome.instance label")
    state(w).update(unit=unit, attempt=attempt, instance=instance, what=what,
                    snapshot=snapshot_key(unit))
    return unit


def that_unit(w):
    s = state(w)
    if not s.get("unit"):
        raise AssertionError("no unit was running before this step")
    return s["unit"]


def seam(w, name, **kw):
    w.api.seam(name, **kw)


# --- drome stopped, killed and started again


def stop(w, unit, instance):
    """SIGTERM, waited for until drome has exited; noted as crashes.stopped_by_sigterm notes it, for
    "containerd holds no container or task of that drome"."""
    w.drome.proc.terminate()
    status = w.drome.wait_exit(STOP_WAIT)
    w.stopped = {"unit": unit, "instance": instance, "job": w.job_id, "status": status}
    w._api = None
    if status is None:
        w.drome.stop()
        raise AssertionError(f"drome did not exit within {STOP_WAIT:.0f} s of SIGTERM, with the "
                             f"unit {unit}\n{w.drome.tail()}")
    w.drome.stop()


def stop_running(w):
    """drome stopped by SIGTERM while the noted unit runs."""
    s = state(w)
    stop(w, that_unit(w), s["instance"])


def killed_and_started(w):
    """SIGKILL, then the same command over the same state; where its log stood is noted, so that
    what this start logs is read apart from the run before."""
    that_unit(w)
    w.drome.kill()
    if w.drome.socket.exists():
        w.drome.socket.unlink()
    w._api = None
    state(w)["log_from"] = log_size(w)
    w.drome.start()


# --- drome's own log


def log_size(w):
    try:
        return w.drome.log_path.stat().st_size
    except OSError:
        return 0


def log_text(w, since=0):
    try:
        with open(w.drome.log_path, "rb") as f:
            f.seek(since)
            return f.read().decode("utf-8", "replace")
    except OSError:
        return ""


def deletions(text, unit):
    """How many lines of `text` record a deletion asked of `unit`'s task."""
    return sum(1 for line in text.splitlines() for m in [DELETION.search(line)] if m and m.group(1) == unit)


def not_removed(text):
    """The units `text` names as not removed, in order."""
    return [m.group(1) for line in text.splitlines() for m in [NOT_REMOVED.search(line)] if m]


def settled_deletions(w, unit, want):
    """The count of deletions asked of `unit`'s task: once it reaches `want`, or REMOVAL_WAIT is
    over, read again until it has not changed for QUIET seconds, so that one too many is seen."""
    deadline = time.time() + REMOVAL_WAIT
    got = deletions(log_text(w), unit)
    while got < want and time.time() < deadline and w.drome.alive():
        time.sleep(0.2)
        got = deletions(log_text(w), unit)
    still = time.time()
    while time.time() - still < QUIET and w.drome.alive():
        time.sleep(0.2)
        now = deletions(log_text(w), unit)
        if now != got:
            got, still = now, time.time()
    return got


def earlier_removed(w):
    """Waits until the start since the kill logs that what earlier runs left is removed."""
    since = state(w).get("log_from")
    if since is None:
        raise AssertionError("drome was not killed and started again before this step")

    def logged():
        if not w.drome.alive():
            raise AssertionError(f"drome exited after its start\n{w.drome.tail()}")
        return EARLIER_REMOVED in log_text(w, since) or None
    try:
        w.wait_for(f"drome's log, after the start, holding {EARLIER_REMOVED!r}", logged, START_WAIT)
    except AssertionError as e:
        raise AssertionError(f"{e}\n{w.drome.tail()}") from None


# --- the state directory and containerd


def entries(w, folder, attempt=None):
    """The entries of `folder` of drome's state directory; with `attempt`, its own alone."""
    path = w.drome.state / folder
    if not path.is_dir():
        return []
    return sorted(p.name for p in path.iterdir() if attempt is None or p.name == attempt)


def snapshots():
    return {line.split()[0] for line in runtime.ctr("snapshots", "--snapshotter", SNAPSHOTTER, "ls")
            .splitlines()[1:] if line.strip()}


def container_of(unit):
    return unit in runtime.containers()


def unit_left(w):
    """What containerd still holds of the noted unit: its container, its snapshot."""
    s = state(w)
    left = []
    if container_of(s["unit"]):
        left.append(f"its container {s['unit']}")
    if s.get("snapshot") and s["snapshot"] in snapshots():
        left.append(f"its snapshot {s['snapshot']}")
    return left


def wait_gone(w):
    """Waits until containerd holds nothing of the noted unit; what is left then, else []."""
    deadline = time.time() + REMOVAL_WAIT
    left = unit_left(w)
    while left and time.time() < deadline:
        time.sleep(0.5)
        left = unit_left(w)
    return left


def remove_left_unit(unit):
    """The unit a scenario left on purpose, removed with its task and snapshot (ctr's `containers
    rm` removes the snapshot it names)."""
    try:
        sandbox.remove_ids([unit])
    except Exception:  # noqa: BLE001 - hygiene only
        pass

# SPDX-License-Identifier: Apache-2.0
"""Area 7.11's support: memory on a shared host (BEHAVIOUR-SPECS.md, 7.11; ARCHITECTURE.md, "drome's
API, from area 7.11"), in batch fixes-14.

- **A step that needs this area fails as not implemented** until drome's build lists 7.11; a step
  that sets what the host reports, until `drome serve` takes `--test-host-memory` too.
- **h1** is the scenario's drome, started again with `--host-name h1` and `--test-host-memory
  <file>`, a JSON object `{"memTotalMiB", "memAvailableMiB"}` that drome reads in place of
  /proc/meminfo each time it places an attempt or answers `GET /v0/hosts`. "h1 reports n GiB
  available" later in a scenario rewrites that file, whole, by a rename. It declares no
  `--host-resources`: the host's memory is the total the file gives, as MemTotal is when none is
  declared. A scenario that names no host (BS-712, BS-713) runs on drome as every scenario starts
  it, reading the machine's own figures.
- **The policy** is j1's, `policy-j1`, which every job of the scenario names, declaring a default
  resource wait of 600 seconds, as the area's preamble says.
- **The nodes** are area 7.3's (support/resources.py): the node a scenario makes ready with
  "becomes ready", or waits out with "has waited", is the one node of a job of its own, j2,
  submitted by that step; a node the scenario says is running is j1's, admitted by its Given.
  BS-709's t1 is held at its output by the seam hold-attempt, as BS-249's is, and "t1 ends" is its
  release.
- **A program here allocates nothing**: it reports "running" through REPORTER, a call that is
  settled at once, and sleeps until the scenario ends. "Starts" is that report, or a unit of the
  node's job: an attempt that waits has its `attempt-started` record already ("As built in area
  7.3").
- **A `waiting` record on memory** wants the node's `memoryMiB` and gives `free.memoryMiB` below
  it: exactly the figure, 2048, where no unit runs (BS-708).
- **BS-712's units** are each held running while their processes are read: a program that
  sleeps; an agent's loop, its first request held by the test model; a sandbox unit while a call of
  the sandbox Tool sleeps in it, so that an exec is among its processes; and a Check that runs
  until the scenario ends (support/acceptance.py, waits_for_release). A unit's processes are those
  whose cgroup, in /proc/<pid>/cgroup, is the unit's or beneath it (units are made under
  `/drome/<unit id>`, as support/runtime.py reads them); each one's `/proc/<pid>/oom_score_adj` is
  read as any user can.
- **BS-713's kill** is the seam `POST /v0/seams/host-oom-kill {"unit"}`, called as
  `seams.host_oom_kill(unit)`: ARCHITECTURE names the request and no client method, so the
  method's name follows the other seams'. t1 declares one transient retry with no backoff, so
  that "as for any transient failure" is a new attempt at once.
"""
import json
import os
import time

from support import programs
from support import resources as rs
from support.process import supports
from support.world import REPORTER, UNIT_WAIT

AREA = "7.11"
HOST = "h1"
JOB = "j1"
DEFAULT_WAIT = 600           # the policy's default resource wait, seconds
GIB_MIB = 1024
RETRY = 10                   # how often drome tries a node waiting on memory alone again, seconds
WATCH = RETRY + 2.0          # how long a waiting node is watched for a start it must not make
WAIT = rs.WAIT
OOM_ADJ = 500
SLEEP_IN_SANDBOX = 60        # seconds BS-712's sandbox call sleeps, the scenario long over by then


def state(w):
    return w.res.setdefault("host_memory", {})


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, in which an "
                             "attempt starts only with memory the host has available")


# --- h1, and what it reports


def figures(total_gib, available_gib):
    return {"memTotalMiB": int(total_gib) * GIB_MIB, "memAvailableMiB": int(available_gib) * GIB_MIB}


def write_figures(path, doc):
    """The seam's file, replaced whole: drome reads it each time, and never half of it."""
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(doc, f)
    os.replace(tmp, path)


def host(w, name, total_gib, available_gib):
    """Once: drome started again as `name`, reading the host's memory from the test's file."""
    s = state(w)
    if name != HOST:
        raise AssertionError(f"the scenario's host is {HOST}, not {name}")
    if s.get("path"):
        raise AssertionError("the scenario already said what the host reports")
    w.job_name = w.job_name or JOB
    require(w)
    if not supports(w.drome.bin, "--test-host-memory"):
        raise AssertionError("not implemented: drome serve takes no --test-host-memory, by which a "
                             "test gives the host's memory figures")
    path = w.tmp / "host-memory.json"
    doc = figures(total_gib, available_gib)
    write_figures(path, doc)
    w.serve_with(["--host-name", name, "--test-host-memory", str(path)])
    s.update(path=path, figures=doc)
    return s


def reports_available(w, available_gib):
    """h1 reports `available_gib` GiB available from now on: the wall-clock time it was written."""
    s = state(w)
    if not s.get("path"):
        raise AssertionError("the scenario never said what the host reports")
    doc = dict(s["figures"], memAvailableMiB=int(available_gib) * GIB_MIB)
    write_figures(s["path"], doc)
    s["figures"] = doc
    return time.time()


def hosts(w):
    got = w.api.hosts()
    found = (got or {}).get("hosts") if isinstance(got, dict) else None
    if not isinstance(found, list):
        raise AssertionError(f"GET /v0/hosts answered {got!r}, not {{\"hosts\": [...]}}")
    return found


def host_named(w, name):
    found = [h for h in hosts(w) if isinstance(h, dict) and h.get("name") == name]
    if len(found) != 1:
        raise AssertionError(f"GET /v0/hosts gives the hosts {[h.get('name') for h in hosts(w)]}, "
                             f"not {name} once")
    return found[0]


# --- the policy, and the nodes


def policy(w):
    """j1's policy with the area's default resource wait; the job is j1 unless a step named it."""
    w.job_name = w.job_name or JOB
    w.policy_of(w.job_name).setdefault("resourceWaitSeconds", DEFAULT_WAIT)
    return w.policy


def policy_applied(w):
    """The policy registered now, for a job that is submitted with no job of j1's before it."""
    s = state(w)
    policy(w)
    if not s.get("policy_applied") and not w.job_id:
        w.apply([w.policy_manifest()])
        s["policy_applied"] = True


def runs(name):
    """A program that allocates nothing: it says that it runs, and sleeps until the scenario ends."""
    return "; ".join([programs.report("running", name), programs.stay(rs.LONG)])


def wanted(gib, wait=None):
    got = {"memoryMiB": int(gib) * GIB_MIB}
    if wait is not None:
        got["maxWaitSeconds"] = int(wait)
    return got


def waiting_node(w, name, gib, wait=None):
    """`name`, declaring `gib` GiB of memory, the one node of j2, which "becomes ready" submits."""
    require(w)
    policy_applied(w)
    w.ensure_reporter()
    rs.second(w, name, wanted(gib, wait), runs(name))
    state(w)["node"] = (name, int(gib) * GIB_MIB)


def pair(w, a, b, gib):
    """`a`, j1's node, held at its output once it runs; `b`, j2's, as waiting_node() makes it."""
    require(w)
    policy(w)
    rs.node(w, a, wanted(gib), rs.held_then_done(a))
    rs.second(w, b, wanted(gib), runs(b))
    state(w)["node"] = (b, int(gib) * GIB_MIB)
    rs.run_held(w, a)
    state(w)["policy_applied"] = True


def running_node(w, name, gib, more=None):
    """`name`, j1's one node, declaring `gib` GiB of memory, and the resources `more` beside (area
    7.13's run-time limit), and one transient retry, admitted and its unit running, its report
    settled: it runs with no call open."""
    require(w)
    policy(w)
    spec = rs.node(w, name, dict(wanted(gib), **(more or {})), runs(name))
    if name != w.node_name:
        raise AssertionError(f"{name} is not the scenario's first node, {w.node_name}")
    spec["recovery"] = {"transient": {"retries": 1, "backoffSeconds": 0}}
    w.ensure_applied()
    s = state(w)
    s["attempt"] = w.wait_attempt(name)
    s["unit"] = w.unit_id(w.wait_unit(s["attempt"], "program", {"running"}))
    started(w, name, w.job_id, UNIT_WAIT)
    settled(w, name)
    return s


def settled(w, name, job=None):
    """Every call of `name` so far is settled or closed."""
    def none_open():
        log = rs.log_of(w, job or w.job_id)
        return all(log.settlements(r["body"]["call"]) or log.closings(r["body"]["call"])
                   for r in log.intents(name))
    w.wait_for(f"every call of {name} settled", none_open, UNIT_WAIT)


def second_job(w, name):
    job = rs.state(w).get("second_job")
    if not rs.is_second(w, name) or not job:
        raise AssertionError(f"{name} was not made ready before this step")
    return job


def reported_running(w, name):
    return [r for r in w.reports("running", name)]


def has_started(w, name, job):
    """Whether `name` runs: its program said so, or its job has a unit."""
    return bool(reported_running(w, name)) or bool(rs.units_of(w, job))


def started(w, name, job, timeout):
    return w.wait_for(f"{name} started", lambda: has_started(w, name, job), timeout)


# --- what a `waiting` record and a question say of memory


def memory_of(body, key):
    got = body.get(key) if isinstance(body, dict) else None
    return got.get("memoryMiB") if isinstance(got, dict) else None


def waiting_problems(body, wanted_mib, free_mib=None):
    """A `waiting` record for `wanted_mib` of memory with less free; with `free_mib`, exactly that
    much: [] when it is."""
    problems = []
    if memory_of(body, "resources") != wanted_mib:
        problems.append(f"it waits for {body.get('resources')!r}, not {wanted_mib} MiB of memory")
    free = memory_of(body, "free")
    if isinstance(free, bool) or not isinstance(free, int):
        problems.append(f"it records {body.get('free')!r} free, with no memoryMiB")
    elif free_mib is not None and free != free_mib:
        problems.append(f"it records {free} MiB of memory free, not {free_mib}")
    elif free >= wanted_mib:
        problems.append(f"it records {free} MiB of memory free, enough for the {wanted_mib} it waits for")
    return problems


def question_problems(q, wanted_mib):
    """The question past a wait on memory (ARCHITECTURE.md, "Waiting"): [] when it is that one, its
    `names` holding the memory wanted and what is free, less than that."""
    problems = []
    if not str(q.get("question") or "").endswith("-resources"):
        problems.append(f"it is {q.get('question')!r}, not <attempt>-resources")
    if q.get("raisedBy") != "resources":
        problems.append(f"it is raised by {q.get('raisedBy')!r}, not resources")
    if q.get("addressedTo") != "person":
        problems.append(f"it is addressed to {q.get('addressedTo')!r}, not a person")
    names = q.get("names") or {}
    if memory_of(names, "resources") != wanted_mib:
        problems.append(f"it names {names!r}, not the {wanted_mib} MiB of memory wanted")
    free = memory_of(names, "free")
    if isinstance(free, bool) or not isinstance(free, int) or free >= wanted_mib:
        problems.append(f"it names {names.get('free')!r} free, not less memory than the {wanted_mib} "
                        "MiB wanted")
    return problems


# --- a unit's processes, read from /proc


def cgroup_paths(pid, proc="/proc"):
    try:
        with open(f"{proc}/{pid}/cgroup", encoding="utf-8", errors="replace") as f:
            return [line.rstrip("\n").split(":", 2)[-1] for line in f]
    except OSError:
        return []


def in_unit(paths, unit):
    """Whether one of a process's cgroup paths is the unit's, or beneath it."""
    return any(unit in path.split("/") for path in paths)


def unit_processes(unit, proc="/proc"):
    """[{"pid", "comm", "oom_score_adj"}] of the processes in the cgroup of `unit`."""
    found = []
    for entry in os.listdir(proc):
        if not entry.isdigit() or not in_unit(cgroup_paths(entry, proc), unit):
            continue
        try:
            with open(f"{proc}/{entry}/oom_score_adj", encoding="utf-8") as f:
                adj = int(f.read().strip())
            with open(f"{proc}/{entry}/comm", encoding="utf-8", errors="replace") as f:
                comm = f.read().strip()
        except (OSError, ValueError):
            continue   # gone since it was listed
        found.append({"pid": int(entry), "comm": comm, "oom_score_adj": adj})
    return sorted(found, key=lambda p: p["pid"])


def own_oom_score_adj(pid, proc="/proc"):
    with open(f"{proc}/{pid}/oom_score_adj", encoding="utf-8") as f:
        return int(f.read().strip())


# --- BS-712: a unit of each kind, running


def program_unit(w):
    """j1's one node, a program that sleeps: its unit."""
    name = "t1"
    w.job_name = w.job_name or JOB
    if w.node_name is None:
        w.node_name = name
    w.program(name, runs(name))
    w.ensure_applied()
    a = w.wait_attempt(name)
    unit = w.unit_id(w.wait_unit(a, "program", {"running"}))
    started(w, name, w.job_id, UNIT_WAIT)
    return unit


def agent_node(w, tools=()):
    """j1's one node, a derivation on the test model, registered if no Background did."""
    from support.world import KNOWN_MODEL
    name = "n1"
    w.job_name = w.job_name or JOB
    if w.node_name is None:
        w.node_name = name
    w.node = {"kind": "derivation", "model": KNOWN_MODEL, "tools": list(tools)}
    if KNOWN_MODEL not in w.models:
        w.register_model(KNOWN_MODEL)
    return name


def loop_unit(w):
    """The agent's loop unit, while the test model holds the attempt's first request."""
    name = agent_node(w)
    w.ensure_applied(hold=True)
    a = w.wait_attempt(name)
    unit = w.unit_id(w.wait_unit(a, "agent", {"running"}))
    w.wait_for(f"the first request of {name} held by the test model",
               lambda: w.doubles[w.model()].count() >= 1, UNIT_WAIT)
    return unit


def sandbox_unit(w):
    """The agent's sandbox unit, while a call of the sandbox Tool sleeps in it: the unit has its
    own process and the call's exec."""
    from support import outputs as op
    op.sandbox_registered(w)
    name = agent_node(w, tools=[op.SBX])
    w.script = [{"call": {"name": op.SBX, "arguments": {"script": f"sleep {SLEEP_IN_SANDBOX}"}}}]
    w.ensure_applied()
    a = w.wait_attempt(name)

    def running():
        units = [u for u in w.units() if u.get("attempt") == a and u.get("role") == "sandbox"
                 and u.get("state") == "running"]
        if not units:
            return None
        # The call is open: its intent recorded, and neither settled nor closed. busybox's shell
        # runs `sleep` itself, so no process of that name tells it.
        log = w.log()
        calls = [r["body"]["call"] for r in log.intents(name, op.SBX, "tool")]
        if not calls or log.settlements(calls[-1]) or log.closings(calls[-1]):
            return None
        unit = w.unit_id(units[0])
        return unit if unit_processes(unit) else None
    try:
        return w.wait_for(f"the call of {op.SBX} running in the sandbox unit of {a}", running, UNIT_WAIT)
    except AssertionError as e:
        units = [(u.get("role"), u.get("state"), w.unit_id(u)) for u in w.units()]
        raise AssertionError(f"{e}; the units of the job are {units}") from None


def check_unit(w):
    """The unit of a Check that runs until the scenario ends, on the output of j1's one node."""
    from support import acceptance as ac
    name, check = "t1", "c1"
    w.job_name = w.job_name or JOB
    if w.node_name is None:
        w.node_name = name
    spec = w.program(name)
    w.checks[check] = ac.waits_for_release()
    w.check_specs[check] = {}
    w.apply([w.check_manifest(check)])
    spec["output"] = {"checks": [check], "strength": "executable"}
    w.ensure_applied()
    return w.wait_for(f"the unit of {check} running on the output of {name}",
                      lambda: ac.running_check_units(w, name), UNIT_WAIT)[0]


UNITS = {"the unit of a program node": program_unit,
         "the loop unit of a derivation node": loop_unit,
         "the sandbox unit of a derivation node": sandbox_unit,
         "the unit of a Check": check_unit}

# SPDX-License-Identifier: Apache-2.0
"""Area 7.3's support: resources (BEHAVIOUR-SPECS.md, 7.3; ARCHITECTURE.md, "drome's API, from area
7.3").

- **h1** is the scenario's drome, started again by the Background with `--host-name h1` and
  `--host-resources <file>`: its processors detected, memory declared, and one GPU, whose kind and
  device nodes come from `DROME_TEST_GPU` ("<kind>:<device>[,<device>...]"). On drome-ci that is
  the default, `drome-test-gpu:/dev/drome-gpu0`, a stand-in character device with the major and
  minor of /dev/null, which drome-ci provides; on homelab it is `arc:/dev/dri/renderD128`, the Arc
  iGPU. Memory is `DROME_TEST_MEMORY_MIB`, 32768 unless said, enough for BS-247's 16 GiB on a
  machine that has less: drome trusts what is declared. `detect` declares none, so that drome
  reads MemTotal, as on homelab, where the memory is real. What drome says it runs units on is
  read back through client.hosts().
- **The policy** is j1's, `policy-j1`, which every job of the scenario names: the Background gives
  it `maxResources.gpus` and `resourceWaitSeconds`.
- **A node** is a program node of j1, granted REPORTER, declaring `resources`; the first a
  scenario names is j1's node. In BS-249 and BS-250 the second node, t2, is the one node of a job
  of its own, `j2`, submitted once t1 is running, which is when "it becomes ready": two nodes of
  one job would both be ready at once, and either could take the GPU first.
- **"t1 is running"** holds t1 at its output with the seam hold-attempt (area 2.2), as ARCHITECTURE
  says: its program first asks REPORTER, which holds the call until the seam is armed on the job's
  id, and then hands over its output, which the seam holds until the scenario lets it go. "t1
  ends" is that release.
- **What a unit sees** (BS-247) is what its program reports: `nproc`, the cgroup's `cpu.max`,
  `memory.max` and `memory.swap.max`, the GPU's device nodes present as character devices,
  /run/drome/resources.json and `DROME_GPUS`. Its image adds busybox's `nproc` applet.
- **BS-251's program** writes its checkpoint, hands it to drome (PUT /v1/checkpoint), reports, and
  sleeps for ten minutes of real time; the test clock is moved once its unit runs and its
  checkpoint is recorded.
- **BS-531's program** reads the paths of its GPUs' device nodes from /run/drome/resources.json
  and opens each for reading and writing, `open(path, O_RDWR)`, as the shell's `<>` does, from
  inside the unit; it reports each path with "ok" or the error, and reads and writes nothing
  (ARCHITECTURE.md, "drome's API, from area 7.3", "For the test session"). Before it runs, the
  host's devices are checked to be as the scenario says: no access for others, read and write
  for their group, and neither their owner nor their group among the host ids a unit's user is
  mapped onto (area 1.2: unit ids 0 to 65535 at host ids from 2^30).
- **BS-252's program** waits at REPORTER until t2's unit runs, then allocates a quarter GiB past
  its limit for real, as a shell variable (`$(head -c … /dev/zero | tr …)`), and, should it
  survive, reports how much it holds and hands over its output.
- **BS-534's program** (fixes-9) sleeps for 10 s of real time under a run-time limit of 3 s, so
  its limit ends it on the wall clock, with no move of the test clock. It runs as j1's node on the
  host as it is, and then, while the test spins a process on each of half the machine's CPUs
  (os.cpu_count(), the tests running on drome's host), as the one node of j2. The record that
  ends each attempt must give a whole `hostLoad`: `cpus`, and `busy`, `busyPeak` and `drome` as
  shares from 0 to 1, the peak no lower than the mean.
- **BS-536's program** (fixes-9 v2, FS-563) declares 64 MiB of disk and writes 48 MiB of zeros
  into /work/first, then 32 MiB more into /work/second, with busybox's `dd` (added to its image),
  and reports each write's status, what it printed and `ls -ln /work`. dd names the write's
  errno ("No space left on device", not EDQUOT's "Disk quota exceeded"); busybox's `head` prints
  "standard output: I/O error" for any failed write, which tells nothing apart (fixes-9 v3). It then asks REPORTER, which
  holds the call while the test reads the running unit's OCI spec (`ctr containers info`): where
  /work is on the host is the mount at /work, a bind mount's source, and the file behind a loop
  device it is or that is mounted on that source. A tmpfs is not on the host's disk. Once the
  attempt has ended and its unit is removed, none of those may remain, nor a mount at them.
- **BS-537's host** is h1 started again with its file also declaring `diskMiB` 1000. t1 and t2
  declare 600 MiB each, as BS-249's nodes declare a GPU, and are run as they are; the job
  declaring 2000 MiB is j3, its one node t3, applied once t2 is admitted. t2's `waiting` record
  wants `diskMiB` 600 with less than that free.
- **BS-538's Check** (fixes-10, FS-563 amended) is c1, declaring `resources.diskMiB` 64, in the
  program image with busybox's `dd`: it writes as BS-536's program does, prints each write's
  status and what dd said and `ls -ln /work`, which becomes its record's `detail`, and exits 0
  only when /work/first holds 48 MiB and the second write failed naming "No space left on device".
  It checks the output of t1, j1's one program node, which hands over an output under the
  contract `{checks: [c1], strength: executable}`. A Check's unit has no socket, so it cannot be
  held at REPORTER: the seam hold-unit holds it between its task's creation and its start, when
  containerd has mounted its rootfs, /work's loop device among it, and its spec is read there.
"""
import json
import os
import time
from datetime import datetime
from hashlib import sha256

from doubles import images
from support import clock
from support import programs
from support import projects as pj
from support.process import supports
from support.records import Log
from support.world import REPORTER, UNIT_WAIT

HOST = "h1"
JOB, SECOND_JOB = "j1", "j2"
DEFAULT_GPU = "drome-test-gpu:/dev/drome-gpu0"
DEFAULT_MEMORY_MIB = 32768
GIB = 1 << 30
SEES_APPLETS = ("nproc",)
OVER_BY = 256 << 20           # how far past its limit BS-252's program allocates
WAIT = 60.0                   # the longest a recording, a block or a stop is waited for once due
CALM = 3.0                    # how long a waiting node is watched for a start it must not make
LONG = 600                    # seconds of real time a program that must outlast its limit sleeps


def state(w):
    return w.res


# --- h1: what the host offers


def gpu():
    """(kind, [device, ...]) of h1's one GPU, from DROME_TEST_GPU."""
    raw = os.environ.get("DROME_TEST_GPU") or DEFAULT_GPU
    kind, _, devices = raw.partition(":")
    devices = [d for d in devices.split(",") if d]
    if not kind or not devices:
        raise AssertionError(f"DROME_TEST_GPU is {raw!r}, not <kind>:<device>[,<device>...]")
    return kind, devices


def inventory():
    """The file `--host-resources` reads: processors detected, memory as DROME_TEST_MEMORY_MIB
    says, and h1's one GPU."""
    kind, devices = gpu()
    doc = {"gpus": [{"kind": kind, "devices": devices}]}
    memory = os.environ.get("DROME_TEST_MEMORY_MIB") or str(DEFAULT_MEMORY_MIB)
    if memory != "detect":
        doc["memoryMiB"] = int(memory)
    return doc


def fixed_memory(w, doc, name="host-memory-declared.json"):
    """What `drome serve` is also started with where a test declares h1's memory in `doc`, the
    file `--host-resources` reads: `--test-host-memory <file>`, giving that memory as the host's
    total and as available, so that what an attempt may start with (FS-729) and what `hosts`
    answers (FS-730) are the declared figures, whatever the machine the tests run on has free.
    Nothing where the memory is detected, or where drome's build takes no such flag, before
    area 7.11: there the declared memory alone decides, as it did."""
    memory = doc.get("memoryMiB")
    if memory is None or not supports(w.drome.bin, "--test-host-memory"):
        return []
    path = w.tmp / name
    path.write_text(json.dumps({"memTotalMiB": int(memory), "memAvailableMiB": int(memory)}),
                    encoding="utf-8")
    return ["--test-host-memory", str(path)]


def require(w):
    """Area 7.3 is built, or the step fails as not implemented."""
    if "7.3" not in w.areas_built():
        raise AssertionError("not implemented: drome's build does not list area 7.3, in which a "
                             "program node is given the resources it declares")


def background(w, host, n):
    """Once: drome started again as h1, with one GPU, and j1 named as the scenario's job."""
    s = state(w)
    if host != HOST or n != 1:
        raise AssertionError(f"the scenario's host is {HOST}, with 1 GPU, not {host} with {n}")
    if s.get("host"):
        return s
    w.job_name = w.job_name or JOB
    require(w)
    if not supports(w.drome.bin, "--host-resources"):
        raise AssertionError("not implemented: drome serve takes no --host-resources, which "
                             "declares what the host offers")
    path = w.tmp / "host-resources.json"
    doc = inventory()
    path.write_text(json.dumps(doc), encoding="utf-8")
    w.serve_with(["--host-name", HOST, "--host-resources", str(path)] + fixed_memory(w, doc))
    s["host"] = offered(w)
    return s


def offered(w):
    """h1 as client.hosts() gives it, holding the one GPU declared."""
    got = w.api.hosts()
    hosts = (got or {}).get("hosts") if isinstance(got, dict) else None
    if not isinstance(hosts, list):
        raise AssertionError(f"client.hosts() answered {got!r}, not {{\"hosts\": [...]}}")
    return host_problems(hosts, gpu()[0])


def host_problems(hosts, kind):
    """The one host, h1, with one GPU of `kind`, all of it free: or what is wrong, raised."""
    if [h.get("name") for h in hosts] != [HOST]:
        raise AssertionError(f"drome runs units on the hosts {[h.get('name') for h in hosts]}, not "
                             f"on {HOST} alone")
    h = hosts[0]
    gpus = h.get("gpus") or []
    if [g.get("kind") for g in gpus] != [kind]:
        raise AssertionError(f"{HOST} offers the GPUs {gpus}, not one of the kind {kind}")
    free = (h.get("free") or {}).get("gpus")
    if free != [gpus[0].get("index")]:
        raise AssertionError(f"{HOST} has the GPUs {free!r} free, not its one GPU, "
                             f"{gpus[0].get('index')}")
    return h


def gpu_index(w):
    return state(w)["host"]["gpus"][0].get("index")


# --- the policy every job names


def policy(w):
    if not w.job_name:
        raise AssertionError("the scenario named no job before its policy")
    return w.policy_of(w.job_name)


def max_gpus(w, n):
    policy(w).setdefault("maxResources", {})["gpus"] = n


def default_wait(w, seconds):
    policy(w)["resourceWaitSeconds"] = seconds


# --- program nodes declaring resources


def image(applets=()):
    try:
        return images.program_image(applets=tuple(applets))
    except images.Unavailable as e:
        raise AssertionError(f"a program's image cannot be built on this host: {e}")


def node(w, name, resources, script=None, img=None):
    """`name`, a program node of j1 declaring `resources`; the first the scenario names is j1's
    node."""
    if w.node_name is None:
        w.node_name = name
    spec = w.program(name, script, img)
    spec["resources"] = dict(resources)
    return spec


def second(w, name, resources, script):
    """`name`, the one node of j2, a job of its own (BS-249, BS-250), submitted later."""
    s = state(w)
    s["second"] = {"node": name, "spec": {
        "program": {"image": w.program_image(), "script": script},
        "tools": [REPORTER], "resources": dict(resources)}}
    return s["second"]


def second_doc(w):
    s = state(w)
    if "second" not in s:
        raise AssertionError("the scenario has no second job")
    entry = s["second"]
    return w.job_doc(SECOND_JOB, [(entry["node"], entry["spec"])], w.policy_name())


def is_second(w, name):
    return (state(w).get("second") or {}).get("node") == name


# --- what the programs run


def devices_present(devices):
    """Sets $d to those of `devices` present as character devices, each after a space."""
    return ('d=""; for p in ' + " ".join(programs.q(x) for x in devices)
            + '; do if [ -c "$p" ]; then d="$d $p"; fi; done')


def sees(name, devices):
    """BS-247: what the unit is given, as the program sees it; then its output."""
    return "; ".join([
        "n=$(nproc 2>&1)",
        "c=$(cat /sys/fs/cgroup/cpu.max 2>&1)",
        "m=$(cat /sys/fs/cgroup/memory.max 2>&1)",
        "sw=$(cat /sys/fs/cgroup/memory.swap.max 2>&1)",
        "r=$(cat /run/drome/resources.json 2>&1)",
        devices_present(devices),
        programs.report("sees", name, nproc='"$n"', cpumax='"$c"', memory='"$m"', swap='"$sw"',
                        resources='"$r"', devices='"$d"', gpus='"$DROME_GPUS"'),
        programs.done(),
    ])


def gate(name):
    """The program's first step: a call to REPORTER that the test holds."""
    return programs.report("gate", name)


def gate_match(name):
    return {"report": "gate", "node": name}


def held_then_done(name):
    """t1 of BS-249 and BS-250: asks REPORTER, then hands over its output, which the seam holds."""
    return "; ".join([gate(name), programs.done()])


def starts_with(name, devices):
    """t2 of BS-249 and BS-250: reports the GPU it was given, then hands over its output."""
    return "; ".join([
        "r=$(cat /run/drome/resources.json 2>&1)",
        devices_present(devices),
        programs.report("gpu", name, resources='"$r"', devices='"$d"', gpus='"$DROME_GPUS"'),
        programs.done(),
    ])


def checkpointed(name, path, content):
    """BS-251: writes the checkpoint `path`, hands it to drome, reports, and sleeps past its limit."""
    return "; ".join([
        f'here=""; for d in "$PWD" /tmp; do if printf %s {programs.q(content)} > "$d/{path}" '
        '2>/dev/null; then here="$d"; break; fi; done',
        f'put=$({programs.UNIT} PUT /v1/checkpoint "$(cat "$here/{path}")" | head -1)',
        programs.report("checkpoint", name, put='"$put"'),
        programs.stay(LONG),
    ])


def allocate(nbytes):
    """Holds `nbytes` in a shell variable: the shell's own memory, for real."""
    return f"v=$(head -c {int(nbytes)} /dev/zero | tr '\\000' x)"


def allocates(name, nbytes):
    """BS-252's t1: waits at REPORTER, allocates, and, if it lives, says how much it holds."""
    return "; ".join([gate(name), allocate(nbytes),
                      programs.report("allocated", name, size='"${#v}"'), programs.done()])


def opens(name):
    """BS-531: every device path resources.json lists, opened for reading and writing; then its
    output."""
    return "; ".join([
        "r=$(cat /run/drome/resources.json 2>&1)",
        "paths=$(printf '%s' \"$r\" | grep -o '\"/dev/[^\"]*\"' | tr -d '\"')",
        'got=""; for p in $paths; do '
        'e=$( (exec 3<>"$p") 2>&1 ) && got="$got $p:ok" || got="$got $p:failed:$(printf %s "$e" | tr " " _)"; '
        "done",
        programs.report("opens", name, resources='"$r"', opened='"$got"'),
        programs.done(),
    ])


UNIT_HOST_BASE, UNIT_IDS = 1 << 30, 65536   # where area 1.2 maps a unit's ids 0 to 65535


def device_problems(devices, stat=os.stat):
    """What makes the host's GPU devices other than BS-531's Given: [] when each is a character
    device that others cannot read or write, that its group can, and whose owner and group are
    not among the host ids a unit's user is mapped onto."""
    import stat as st
    problems = []
    for d in devices:
        try:
            s = stat(d)
        except OSError as e:
            problems.append(f"{d}: {e}")
            continue
        mode = s.st_mode
        if not st.S_ISCHR(mode):
            problems.append(f"{d} is not a character device")
        if mode & (st.S_IROTH | st.S_IWOTH):
            problems.append(f"{d} is mode {oct(mode & 0o777)}: others can open it")
        if (mode & (st.S_IRGRP | st.S_IWGRP)) != (st.S_IRGRP | st.S_IWGRP):
            problems.append(f"{d} is mode {oct(mode & 0o777)}: its group cannot read and write it")
        for what, i in (("owner", s.st_uid), ("group", s.st_gid)):
            if UNIT_HOST_BASE <= i < UNIT_HOST_BASE + UNIT_IDS:
                problems.append(f"{d}'s {what}, {i}, is a host id a unit's user is mapped onto")
    return problems


def opened(report):
    """{path: "ok" or the error} of BS-531's report."""
    out = {}
    for item in (report.get("opened") or "").split():
        path, _, result = item.partition(":")
        out[path] = result
    return out


# --- readings


def sees_problems(report, cpus, gib, gpus, devices):
    """What BS-247's report shows wrong against what was declared: [] when the unit sees exactly
    `cpus` processors, `gib` GiB of memory and `gpus` GPUs, whose device nodes are `devices`."""
    problems = []
    if (report.get("nproc") or "").strip() != str(cpus):
        problems.append(f"nproc says {report.get('nproc')!r}, not {cpus}")
    if (report.get("memory") or "").strip() != str(gib * GIB):
        problems.append(f"memory.max is {report.get('memory')!r}, not {gib * GIB}")
    present = sorted((report.get("devices") or "").split())
    want = sorted(devices) if gpus else []
    if present != want:
        problems.append(f"the GPU's device nodes present are {present}, not {want}")
    given = (report.get("gpus") or "").strip()
    indices = [x for x in given.split(",") if x]
    if len(indices) != gpus:
        problems.append(f"DROME_GPUS is {given!r}, not {gpus} index")
    try:
        r = json.loads(report.get("resources") or "")
    except ValueError:
        problems.append(f"/run/drome/resources.json holds {report.get('resources')!r}, not JSON")
        return problems
    if not isinstance(r, dict):
        problems.append(f"/run/drome/resources.json holds {r!r}, not an object")
        return problems
    if r.get("cpus") != cpus:
        problems.append(f"resources.json gives {r.get('cpus')!r} processors, not {cpus}")
    if r.get("memoryMiB") != gib * 1024:
        problems.append(f"resources.json gives {r.get('memoryMiB')!r} MiB, not {gib * 1024}")
    got = r.get("gpus") if isinstance(r.get("gpus"), list) else []
    if len(got) != gpus or any(sorted(g.get("devices") or []) != sorted(devices) for g in got):
        problems.append(f"resources.json gives the GPUs {r.get('gpus')!r}, not {gpus} with the "
                        f"devices {devices}")
    return problems


def wanted_gpus(body):
    """How many GPUs a `waiting` record or a question's `names` says are wanted."""
    wanted = body.get("resources") if isinstance(body, dict) else None
    return wanted.get("gpus") if isinstance(wanted, dict) else None


def free_gpus(body):
    free = body.get("free") if isinstance(body, dict) else None
    got = free.get("gpus") if isinstance(free, dict) else None
    return len(got) if isinstance(got, list) else got


def waiting_problems(body, n):
    """A `waiting` record for `n` GPUs while none is free: [] when it is."""
    problems = []
    if wanted_gpus(body) != n:
        problems.append(f"it waits for {body.get('resources')!r}, not {n} GPU")
    if free_gpus(body) not in (0, None) or "free" not in body:
        problems.append(f"it records {body.get('free')!r} free, not the GPU busy")
    return problems


def question_problems(q):
    """The question past a resource wait (ARCHITECTURE.md, "Waiting"): [] when it is that one."""
    problems = []
    if not str(q.get("question") or "").endswith("-resources"):
        problems.append(f"it is {q.get('question')!r}, not <attempt>-resources")
    if q.get("raisedBy") != "resources":
        problems.append(f"it is raised by {q.get('raisedBy')!r}, not resources")
    if q.get("addressedTo") != "person":
        problems.append(f"it is addressed to {q.get('addressedTo')!r}, not a person")
    names = q.get("names") or {}
    if wanted_gpus(names) != 1:
        problems.append(f"it names {names!r}, not the GPU wanted")
    return problems


def moment(at):
    return datetime.fromisoformat(str(at).replace("Z", "+00:00")).timestamp()


# --- running the scenario's jobs


def apply_first(w):
    """j1, with its policy, admitted once."""
    w.ensure_applied()
    return w.job_id


def run_held(w, name):
    """BS-249, BS-250: t1 admitted, held at its output by the seam, and its unit running."""
    s = state(w)
    if name != w.node_name:
        raise AssertionError(f"{name} is not the node of {w.job_name}")
    w.ensure_reporter().control("hold", {"match": gate_match(name)})
    apply_first(w)
    try:
        w.api.seam("hold_attempt", w.job_id, name)
        s["held"] = name
    finally:
        w.doubles[REPORTER].control("release", {"match": gate_match(name)})
    s["first_attempt"] = w.wait_attempt(name)
    w.wait_unit(s["first_attempt"], "program", {"running"})


def release_held(w):
    s = state(w)
    if not s.get("held"):
        raise AssertionError("no node is held before this step")
    w.api.seam("hold_attempt", w.job_id, s.pop("held"), release=True)


def submit_second(w):
    """j2 admitted, once."""
    s = state(w)
    if s.get("second_job"):
        return s["second_job"]
    got = w.apply([second_doc(w)])[0]
    job = got.get("job")
    if not job:
        raise AssertionError(f"apply() admitted {SECOND_JOB} and gave no id: {got}")
    w.helper_jobs.append(job)
    s["second_job"] = job
    return job


def log_of(w, job):
    return Log(w.api.view(job=job, show="log")["records"])


def waiting(w, job):
    return [r["body"] for r in log_of(w, job).kind("waiting")]


def wait_waiting(w, job, name):
    got = w.wait_for(f"{name} recorded waiting", lambda: waiting(w, job), WAIT)
    return got[0]


def units_of(w, job):
    return [u for u in w.units(job) if u.get("state") != "removed"]


def ended(w, attempt, job=None):
    return log_of(w, job or w.job_id).kind("attempt-ended", attempt=attempt)


def failed(w, attempt, job=None):
    return [r for r in ended(w, attempt, job) if r["body"].get("outcome") == "failed"]


def node_info(w, name, job=None):
    return ((w.api.view(job=job or w.job_id, show="state") or {}).get("nodes") or {}).get(name) or {}


def open_questions(info):
    return [q for q in info.get("questions") or [] if q.get("open")]


def advance_after(w, seconds):
    clock.advance(w, seconds)


def other_runs(w, name):
    """BS-252's t2: a program node declaring nothing, running until the end of the scenario."""
    if w.node_name is None:
        raise AssertionError(f"the scenario named no node before {name}")
    w.program(name, programs.stay(LONG))


def checkpoint_content():
    return json.dumps({"state": programs.nonce()})


def start_checkpointed(w, name):
    """BS-251, once every Given has run: j1 admitted, its unit running and its checkpoint recorded,
    the attempt not yet ended."""
    s = state(w)
    apply_first(w)
    a = w.wait_attempt(name)
    s["attempt"] = a
    w.wait_unit(a, "program", {"running"})
    digest = sha256(s["checkpoint"]["content"].encode()).hexdigest()
    w.wait_for(f"the checkpoint of {a} recorded",
               lambda: log_of(w, w.job_id).kind("checkpoint", attempt=a), UNIT_WAIT)
    if ended(w, a):
        raise AssertionError(f"{a} ended before its limit: {ended(w, a)}")
    s["checkpoint"]["digest"] = digest


def run_allocating(w, name, other):
    """BS-252: j1 admitted; once `other` runs, t1 is let go to allocate; then t1's end is awaited."""
    s = state(w)
    w.ensure_reporter().control("hold", {"match": gate_match(name)})
    apply_first(w)
    s["attempt"] = w.wait_attempt(name)
    s["other"] = w.wait_attempt(other)
    w.wait_unit(s["other"], "program", {"running"})
    w.doubles[REPORTER].control("release", {"match": gate_match(name)})
    deadline = time.time() + UNIT_WAIT
    while time.time() < deadline and not ended(w, s["attempt"]):
        time.sleep(0.5)


def refused(w, what, *tokens):
    answer = (w.answer or [{}])[-1]
    pj.refused_with(answer, what, *tokens)


# --- fixes-9: the host's load on a `budget` ending (BS-534, FS-561)

LOAD_SETTLE = 2.0             # seconds the load runs before the loaded attempt is submitted
HOST_LOAD_FIELDS = ("cpus", "busy", "busyPeak", "drome")
SPIN = "import time\nwhile True:\n    pass\n"


class Load:
    """Half the host's CPUs kept busy outside drome, one process spinning on each, until stopped.
    The tests run on drome's host, so os.cpu_count() is the machine's."""

    def __init__(self, share=0.5):
        self.cpus = os.cpu_count() or 1
        self.n = max(1, round(self.cpus * share))
        self.procs = []

    def start(self):
        import subprocess
        import sys
        self.procs = [subprocess.Popen([sys.executable, "-c", SPIN], stdin=subprocess.DEVNULL,
                                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                      for _ in range(self.n)]
        return self

    def stop(self):
        for p in self.procs:
            if p.poll() is None:
                p.kill()
        for p in self.procs:
            try:
                p.wait(5)
            except Exception:  # noqa: BLE001 - hygiene only
                pass
        self.procs = []


def sleeper(name, seconds):
    """BS-534's program: sleeps, then hands over an output, which its limit never lets it reach."""
    return f"sleep {int(seconds)}; {programs.done()}"


def submit_again(w, job, name):
    """`name`'s spec, again, as the one node of a job of its own, `job`, under j1's policy: its id."""
    spec = json.loads(json.dumps(w.node_spec(name)))
    got = w.apply([w.job_doc(job, [(name, spec)], w.policy_name())])[0]
    if not got.get("job"):
        raise AssertionError(f"apply() admitted {job} and gave no id: {got}")
    w.helper_jobs.append(got["job"])
    return got["job"]


def run_to_end(w, name, job):
    """The first attempt of `name` in `job`, waited for until it has ended: (attempt, the body of
    the record that ends it)."""
    a = w.wait_attempt(name, 1, job)
    got = w.wait_for(f"{a} ended", lambda: ended(w, a, job), WAIT)
    return a, got[-1]["body"]


def host_load_problems(body):
    """What is wrong with the `hostLoad` of a record ending an attempt: [] when it is whole."""
    load = body.get("hostLoad")
    if not isinstance(load, dict):
        return [f"it gives no hostLoad: {body}"]
    out = []
    missing = [k for k in HOST_LOAD_FIELDS if k not in load]
    if missing:
        out.append(f"its hostLoad has no {missing}: {load}")
    for k in ("busy", "busyPeak", "drome"):
        v = load.get(k)
        if k in load and (isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 1):
            out.append(f"its hostLoad.{k} is {v!r}, not a share from 0 to 1")
    cpus = load.get("cpus")
    if "cpus" in load and (isinstance(cpus, bool) or not isinstance(cpus, int) or cpus < 1):
        out.append(f"its hostLoad.cpus is {cpus!r}, not a count of CPUs")
    if not out and load["busyPeak"] < load["busy"]:
        out.append(f"its hostLoad.busyPeak, {load['busyPeak']}, is below its busy, {load['busy']}")
    return out


# --- fixes-9 v2: scratch space a program node declares (BS-536, BS-537, FS-563)

MIB = 1 << 20
SCRATCH = "/work"
THIRD_JOB, THIRD_NODE = "j3", "t3"
NO_SPACE = "No space left on device"


def host_disk(w, mib):
    """BS-537: drome started again as h1, its --host-resources file also declaring `mib` MiB of
    disk for scratch space."""
    s = state(w)
    doc = inventory()
    doc["diskMiB"] = int(mib)
    path = w.tmp / "host-resources-disk.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    try:
        w.serve_with(["--host-name", HOST, "--host-resources", str(path)] + fixed_memory(w, doc))
    except AssertionError as e:
        if "diskMiB" in str(e):
            raise AssertionError("not implemented: drome serve takes no diskMiB in "
                                 f"--host-resources (FS-563): {e}") from None
        raise
    s["host"] = offered(w)
    got = s["host"].get("diskMiB")
    if got is not None and got != int(mib):
        raise AssertionError(f"client.hosts() gives {HOST} {got!r} MiB of disk, not the {mib} "
                             "declared")
    s["disk"] = int(mib)
    return s


SCRATCH_APPLETS = ("dd",)    # busybox's dd names a write's errno; its head prints "I/O error"


def write(path, mib, var):
    """Writes `mib` MiB of zeros to `path` with busybox's dd, which prints strerror when a write
    fails; ${var}r is its status, ${var}e what it printed, on one line. It never stops the
    script, whatever set -e says."""
    return (f'{var}r=0; {var}e=$(dd if=/dev/zero of={path} bs={MIB} count={int(mib)} 2>&1) '
            f'|| {var}r=$?; {var}e=$(printf %s "${var}e" | tr "\\n" " ")')


def scratch_writer(name, first_mib, then_mib):
    """BS-536's program: writes `first_mib` MiB into /work, then `then_mib` MiB more, reports what
    each write did and what /work holds, asks REPORTER once more (the gate the test holds while it
    reads the unit's spec), and hands over its output."""
    return "; ".join([
        write(f"{SCRATCH}/first", first_mib, "a"),
        write(f"{SCRATCH}/second", then_mib, "b"),
        f'l=$(ls -ln {SCRATCH} 2>&1 | tr "\\n" "|")',
        programs.report("scratch", name, ar='"$ar"', ae='"$ae"', br='"$br"', be='"$be"',
                        listing='"$l"'),
        gate(name),
        programs.done(),
    ])


def listed_sizes(listing):
    """{name: size} of `ls -ln`'s lines, as BS-536's program reports them, joined by |."""
    out = {}
    for line in str(listing or "").split("|"):
        f = line.split()
        if len(f) >= 9 and f[4].isdigit():
            out[" ".join(f[8:])] = int(f[4])
    return out


def scratch_write_problems(report, first_mib):
    """What BS-536's report shows wrong: [] when the first write succeeded whole and the second
    failed for lack of space, the program seeing both."""
    problems = []
    sizes = listed_sizes(report.get("listing"))
    if str(report.get("ar")) != "0" or "error" in (report.get("ae") or "").lower():
        problems.append(f"the first write of {first_mib} MiB ended {report.get('ar')!r}, printing "
                        f"{report.get('ae')!r}")
    if sizes.get("first") != first_mib * MIB:
        problems.append(f"{SCRATCH}/first holds {sizes.get('first')!r} bytes, not "
                        f"{first_mib * MIB} ({SCRATCH} lists {report.get('listing')!r})")
    if str(report.get("br")) in ("0", "None", ""):
        problems.append(f"the second write ended {report.get('br')!r}: it did not fail")
    if NO_SPACE.lower() not in (report.get("be") or "").lower():
        problems.append(f"the second write printed {report.get('be')!r}, not \"{NO_SPACE}\"")
    return problems


def loop_backing(device):
    """The file behind a loop device, such as /dev/loop3, or None."""
    name = os.path.basename(str(device or ""))
    if not name.startswith("loop"):
        return None
    try:
        with open(f"/sys/block/{name}/loop/backing_file", encoding="utf-8") as f:
            return f.read().strip() or None
    except OSError:
        return None


def mount_sources(path, mountinfo="/proc/self/mountinfo"):
    """The sources of the host's mounts at `path`: [] when nothing is mounted there."""
    try:
        with open(mountinfo, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return []
    out = []
    for line in lines:
        left, _, right = line.partition(" - ")
        f = left.split()
        if len(f) >= 5 and f[4].replace("\\040", " ") == str(path):
            r = right.split()
            out.append(r[1] if len(r) >= 2 else "")
    return out


def scratch_place(spec, backing=loop_backing, mounted=mount_sources):
    """Where a unit's /work is on the host, from its OCI spec: {"mount", "paths": [host paths that
    must be gone once the unit is removed], "problems"}. A bind mount's source is such a path, and
    so is the file behind a loop device that /work is, or that is mounted on that source."""
    mounts = [m for m in spec.get("mounts") or [] if m.get("destination") == SCRATCH]
    if not mounts:
        return {"mount": None, "paths": [],
                "problems": [f"the unit's spec mounts nothing at {SCRATCH}"]}
    m = mounts[-1]
    kind, source = m.get("type"), str(m.get("source") or "")
    options = m.get("options") or []
    paths, problems = [], []
    if kind == "tmpfs":
        problems.append(f"{SCRATCH} is a tmpfs, {m}, in memory rather than on the host's disk")
    elif source.startswith("/dev/"):
        b = backing(source)
        if b:
            paths.append(b)
        else:
            problems.append(f"{SCRATCH} is the device {source}, whose file on the host is not known")
    elif source.startswith("/") and (kind in ("bind", "rbind", None) or "bind" in options
                                     or "rbind" in options):
        paths.append(source)
        paths += [b for b in (backing(d) for d in mounted(source)) if b]
    else:
        problems.append(f"{SCRATCH} is mounted as {m}, which names nothing on the host")
    return {"mount": m, "paths": paths, "problems": problems}


def scratch_left(place, exists=os.path.lexists, mounted=mount_sources):
    """What of a unit's /work is still on the host: its paths that exist, or are still mounted."""
    paths = place.get("paths") or []
    return [p for p in paths if exists(p)] + [f"a mount at {p}" for p in paths if mounted(p)]


def run_scratch(w, name):
    """BS-536: j1 admitted with t1's gate held; once t1 has reported its writes, the spec of its
    running unit is read, and the gate let go. {"attempt", "report", "place"}."""
    from support import runtime
    s = state(w)
    w.ensure_reporter().control("hold", {"match": gate_match(name)})
    try:
        apply_first(w)
        a = w.wait_attempt(name)
        s["attempt"] = a
        got = w.wait_reports(f"{name} reporting its writes into {SCRATCH}",
                             lambda reports: [r for r in reports if r.get("report") == "scratch"
                                              and r.get("node") == name],
                             UNIT_WAIT)[0]
        u = w.wait_unit(a, "program", {"running"})
        place = scratch_place(runtime.container(w.unit_id(u))["Spec"])
    finally:
        w.doubles[REPORTER].control("release", {"match": gate_match(name)})
    s["scratch"] = {"attempt": a, "report": got, "place": place}
    return s["scratch"]


def third_doc(w, mib):
    """BS-537's third job, j3, whose one node, t3, declares `mib` MiB of disk."""
    spec = {"program": {"image": w.program_image(), "script": programs.done()},
            "tools": [REPORTER], "resources": {"diskMiB": int(mib)}}
    return w.job_doc(THIRD_JOB, [(THIRD_NODE, spec)], w.policy_name())


def wanted_disk(body):
    wanted = body.get("resources") if isinstance(body, dict) else None
    return wanted.get("diskMiB") if isinstance(wanted, dict) else None


def free_disk(body):
    free = body.get("free") if isinstance(body, dict) else None
    return free.get("diskMiB") if isinstance(free, dict) else None


def disk_waiting_problems(body, mib):
    """A `waiting` record for `mib` MiB of disk while less is free: [] when it is."""
    problems = []
    if wanted_disk(body) != mib:
        problems.append(f"it waits for {body.get('resources')!r}, not {mib} MiB of disk")
    free = free_disk(body)
    if isinstance(free, bool) or not isinstance(free, int) or free >= mib:
        problems.append(f"it records {body.get('free')!r} free, not less than {mib} MiB of disk")
    return problems


# --- fixes-10: a Check's scratch space (BS-538, FS-563 amended)

CHECK = "c1"
CHECKED_NODE = "t1"


def scratch_check(first_mib, then_mib, first=f"{SCRATCH}/first", second=f"{SCRATCH}/second",
                  where=SCRATCH):
    """BS-538's Check: writes `first_mib` MiB into /work, then `then_mib` MiB more, with busybox's
    dd as BS-536's program does; prints what each write did and what /work holds, which drome
    keeps as the check's detail; exits 0 only when the first write succeeded whole and the second
    failed for lack of space, 1 otherwise."""
    size = int(first_mib) * MIB
    return "; ".join([
        write(first, first_mib, "a"),
        write(second, then_mib, "b"),
        f'l=$(ls -ln {where} 2>&1 | tr "\\n" "|")',
        'echo "first: $ar $ae; second: $br $be; listing: $l"',
        f"set -- $(ls -ln {first} 2>/dev/null)",
        f'if [ "$ar" = 0 ] && [ "$5" = {size} ] && [ "$br" != 0 ]; then '
        f'case "$be" in *"{NO_SPACE}"*) exit 0;; esac; fi',
        "exit 1",
    ])


def checked_node(w):
    """BS-538's j1: one program node, t1, whose output contract is the Check c1."""
    spec = node(w, CHECKED_NODE, {}, programs.done())
    spec.pop("resources", None)
    spec["output"] = {"checks": [CHECK], "strength": "executable"}
    return spec


def held_check_unit(w):
    """The unit of BS-538's Check that the seam hold-unit holds: a container of j1 with the role
    `check`, its task created and not started. None until there is one."""
    from support import runtime
    for cid in runtime.containers(**{"drome.job": w.job_id, "drome.role": "check"}):
        if runtime.running_tasks().get(cid, "").lower() == "created":
            return cid
    return None


def check_records(w, check, job=None):
    return [r["body"] for r in log_of(w, job or w.job_id).kind("check")
            if str(r["body"].get("check") or "").rsplit("/", 1)[-1].split("@")[0] == check]


def run_check_scratch(w, check, image_ref):
    """BS-538: c1 registered, j1 admitted with the unit of c1 held between its creation and its
    start; the spec of that unit is read there, the hold let go, and c1's record waited for.
    {"unit", "place", "record"}."""
    from support import runtime
    s = state(w)
    w.apply([w.check_manifest(check, image=image_ref)])
    w.api.seam("hold_unit", w.job_name, CHECKED_NODE, check)
    try:
        apply_first(w)
        cid = w.wait_for(f"the unit of {check} held, created and not started",
                         lambda: held_check_unit(w), UNIT_WAIT)
        place = scratch_place(runtime.container(cid)["Spec"])
    finally:
        w.api.seam("hold_unit", w.job_name, CHECKED_NODE, check, release=True)
    record = w.wait_for(f"a result of {check} on the output of {CHECKED_NODE}",
                        lambda: check_records(w, check), UNIT_WAIT)[0]
    s["check_scratch"] = {"unit": cid, "place": place, "record": record}
    return s["check_scratch"]


def check_detail(w, record):
    """What the Check printed, from its record's `detail`, or what keeps it from being read."""
    d = record.get("detail")
    if not d:
        return "(no detail)"
    try:
        return bytes(w.api.artifact(d)).decode("utf-8", "replace").strip()
    except Exception as e:  # noqa: BLE001 - shown in a failure message only
        return f"(its detail {d} could not be read: {e})"


def check_unit_gone(w, cid):
    """The Check's unit is reported removed, or neither drome nor containerd holds it."""
    from support import runtime
    units = [u for u in w.units() if w.unit_id(u) == cid]
    if units:
        return units[0].get("state") == "removed"
    return cid not in runtime.containers(**{"drome.job": w.job_id, "drome.role": "check"})

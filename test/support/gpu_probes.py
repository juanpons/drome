# SPDX-License-Identifier: Apache-2.0
"""Area 7.6's support: an image's GPU, proven on the host (BEHAVIOUR-SPECS.md, 7.6; ARCHITECTURE.md,
"drome's API, from area 7.6"). It builds on area 7.3's, support/resources.py.

- **A step that needs this area fails as not implemented** until drome's build lists area 7.6 and
  `drome serve` takes `--test-gpu-facts` and `--gpu-probe-seconds`: the Background's step.
- **h1** is the scenario's drome, started again by the Background with `--host-name h1`,
  `--host-resources <file>` declaring one GPU of the kind `g1` on area 7.3's stand-in device
  (DROME_TEST_GPU's devices, /dev/drome-gpu0 on drome-ci), `--test-gpu-facts <file>` giving `g1`
  the Background's four facts, and `--gpu-probe-seconds 5`. **"drome also declares a stand-in GPU of
  kind g2 that no seam names"** starts it again with a second GPU, `g2`, on the same stand-in device,
  which is no DRM node (drome refuses a device whose group is root's, as /dev/null's is), and which
  the facts file does not name.
- **"Drome is restarted with the kernel of g1 as …"** stops drome as an operator does, rewrites the
  facts file with that kernel, and starts the same command over the same state.
- **The test images** are program_image()'s content, busybox and `unit`, with labels in their
  configuration (doubles/images.py, labelled_image): `probe-ok`, `probe-bad` and `probe-slow` name
  the backend `test`, the user-space `test 1.0` and the probes `["/bin/sh", "-c", "exit 0"]`,
  `["/bin/sh", "-c", "exit 1"]` and `["/bin/sleep", "60"]`; "an image whose org.drome.gpu.probe
  label is not json" has that one label. `plain` is the program image, which has no labels. Each is
  named by its content, except an image a scenario rebuilds (BS-570's `probe-bad`), which has a name
  of the scenario's own, rebuilt there with the probe that exits 0 and removed after the scenario.
- **A node "given 1 GPU"** is a program node declaring `resources: {gpus: 1, gpuKind: g1}` and the
  wait a node declaring resources must declare (FS-338), granted REPORTER, whose program reports `gpu-start` through REPORTER and hands over its output. **Its
  attempt starts** when its program reports; it **never starts** when no program of the node
  reports and units() lists no `program` unit of any attempt of the node. **No unit of that attempt
  was ever created**: units(job), which lists every unit drome started for the job, removed ones
  among them, lists no `program` or `agent` unit of the attempt, nor does containerd hold a container
  labelled with the attempt. The probe's own unit is drome's, and is not the attempt's.
- **The jobs.** The scenario's job is j1, its node n1. "j2", "a second job with the same node" and
  "a job running X on g1" are jobs of their own of one node, n1, each named for itself; a pair
  "recorded" in a Given is made by a job of its own, `jp`, run until its node has ended and its pair
  is listed in gpu_probes(). "Runs" is the job admitted and its node ended.
- **The probes** are read through `gpu_probes()` (GET /v0/gpu-probes): a pair is a result whose
  `image` is the image's manifest digest and whose `facts` are the GPU's four. A job's `gpu-probe`
  record names the probe its attempt waited on. "The probe is recorded before the attempt of j1
  starts": j1's `gpu-probe` record comes before every record of the call by which its program
  reports.
- **Clearing.** `member-1` is person-1, a member of `default` (World.member), calling
  `clear_gpu_probe(probe)` as itself (support/answerers.py); `owner` the tests' own user. The result
  stood until the owner's clearing when the list read after the member's call still holds it.
- **academia's image** (BS-572, BS-592) was read here until those scenarios were withdrawn in batch
  academia-pin (OQ-79, choice L).
"""
import json
import os
import re
import time

from doubles import images
from support import programs
from support import resources as rs
from support.process import supports
from support.records import Log
from support.world import REPORTER, UNIT_WAIT

AREA = "7.6"
HOST = "h1"
KIND, KIND2 = "g1", "g2"
FACT_KEYS = ("driver", "kernel", "vendor", "device")
PROBE_SECONDS = 5
NODE = "n1"
JOB = "j1"
PAIR_JOB = "jp"
BACKEND, USERSPACE = "test", "test 1.0"
PROBES = {"probe-ok": ["/bin/sh", "-c", "exit 0"], "probe-bad": ["/bin/sh", "-c", "exit 1"],
          "probe-slow": ["/bin/sleep", "60"]}
# Area 7.7's test images: a backend of another name, and probes that report facts (FS-604, FS-605).
REPORTED_FACTS = {"driver": "610.74", "capability": "7.5"}
OTHER_BACKEND = "other"
OTHERS = {"backend-other": (OTHER_BACKEND, ["/bin/sh", "-c", "exit 0"]),
          "probe-facts": (BACKEND, ["/bin/sh", "-c", "echo '" + json.dumps({"facts": REPORTED_FACTS})
                                    + "'; exit 0"]),
          "probe-facts-bad": (BACKEND, ["/bin/sh", "-c", "echo '{\"facts\": 7}'; exit 0"])}
LABEL_BACKEND = "org.drome.gpu.backend"
LABEL_USERSPACE = "org.drome.gpu.userspace"
LABEL_PROBE = "org.drome.gpu.probe"
WAIT = 180.0                    # the longest a job of this area is given to end: a probe, then its attempt
RESOURCE_WAIT = 600             # the wait a node declaring a GPU declares (FS-338), never spent
GIVEN = {"gpus": 1, "gpuKind": KIND, "maxWaitSeconds": RESOURCE_WAIT}
START_REPORT = "gpu-start"


def state(w):
    return w.res.setdefault("gpu probes", {})


def not_built(w):
    return "" if AREA in w.areas_built() else (
        "not implemented: drome's build does not list area 7.6, in which an image's GPU is proven on "
        "the host; ")


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(not_built(w).rstrip("; "))


# --- h1, with g1's facts given by the seam


def facts_doc(s):
    return {KIND: dict(s["facts"])}


def gpu_doc(s, kind, devices):
    """One GPU of the inventory, with what area 7.7 lets it declare when a step declared it."""
    doc = {"kind": kind, "devices": list(devices)}
    doc.update((s.get("declares") or {}).get(kind) or {})
    return doc


def inventory(s):
    _, devices = rs.gpu()
    doc = rs.inventory()
    doc["gpus"] = [gpu_doc(s, KIND, devices)]
    if s.get("second"):
        doc["gpus"].append(gpu_doc(s, KIND2, devices))
    return doc


def write_files(w, s):
    s["inventory_path"] = w.tmp / "host-resources-gpu.json"
    s["facts_path"] = w.tmp / "gpu-facts.json"
    doc = inventory(s)
    s["inventory_path"].write_text(json.dumps(doc), encoding="utf-8")
    s["memory"] = rs.fixed_memory(w, doc)
    s["facts_path"].write_text(json.dumps(facts_doc(s)), encoding="utf-8")


def command(s):
    return ["--host-name", HOST, "--host-resources", str(s["inventory_path"]),
            "--test-gpu-facts", str(s["facts_path"]), "--gpu-probe-seconds", str(PROBE_SECONDS),
            *s.get("memory", ())]


def background(w, host, n, kind, facts):
    """Once: drome started again as h1, with one GPU of `kind` whose facts the seam gives."""
    s = state(w)
    if (host, n, kind) != (HOST, 1, KIND):
        raise AssertionError(f"the scenario's host is {HOST}, with 1 GPU of kind {KIND}, not {host} "
                             f"with {n} of kind {kind}")
    if s.get("facts"):
        return s
    w.job_name = w.job_name or JOB
    rs.require(w)
    require(w)
    for flag in ("--host-resources", "--test-gpu-facts", "--gpu-probe-seconds"):
        if not supports(w.drome.bin, flag):
            raise AssertionError(f"not implemented: drome serve takes no {flag}")
    s["facts"] = dict(facts)
    s["second"] = False
    write_files(w, s)
    w.serve_with(command(s))
    return s


def also_g2(w):
    """drome started again with a second stand-in GPU, g2, that the facts file does not name."""
    s = state(w)
    if not s.get("facts"):
        raise AssertionError("the Background started no h1 before this step")
    s["second"] = True
    write_files(w, s)
    w.serve_with(command(s))


def declare(w, kind, **fields):
    """drome started again with `kind`'s GPU declaring `fields` beside its devices, such as area 7.7's
    `libraries` or `backend`, before the scenario has given it anything."""
    s = state(w)
    if not s.get("facts"):
        raise AssertionError("the Background started no h1 before this step")
    s.setdefault("declares", {}).setdefault(kind, {}).update(fields)
    write_files(w, s)
    w.serve_with(command(s))


def restart(w):
    """drome stopped as an operator stops it, and the same command started again over the same
    state (area 7.7, BS-591: a restart with no job of the scenario's own)."""
    w.api  # noqa: B018 - drome must be running for a restart to mean anything
    w.flush_givens()
    w.drome.stop()
    if w.drome.socket.exists():
        w.drome.socket.unlink()
    w._api = None
    w.drome.start()
    w.first_answer_of(lambda api: api.raw.hosts())
    w._api = None


def restart_with_kernel(w, kernel):
    """drome stopped as an operator stops it, g1's kernel rewritten in the facts file, and the same
    command started again over the same state."""
    s = state(w)
    w.api  # noqa: B018 - drome must be running for a restart to mean anything
    w.flush_givens()
    w.drome.stop()
    if w.drome.socket.exists():
        w.drome.socket.unlink()
    w._api = None
    s["old_facts"] = dict(s["facts"])
    s["facts"]["kernel"] = kernel
    s["facts_path"].write_text(json.dumps(facts_doc(s)), encoding="utf-8")
    w.drome.start()
    w.first_answer_of(lambda api: api.raw.hosts())
    w._api = None


def hosts(w):
    got = w.api.hosts()
    found = (got or {}).get("hosts") if isinstance(got, dict) else None
    if not isinstance(found, list):
        raise AssertionError(f"client.hosts() answered {got!r}, not {{\"hosts\": [...]}}")
    return found


def gpu_of(found, kind):
    """The GPU of `kind` on h1, as hosts() shows it."""
    h = [x for x in found if x.get("name") == HOST]
    if not h:
        raise AssertionError(f"hosts() shows {[x.get('name') for x in found]}, not {HOST}")
    gpus = [g for g in h[0].get("gpus") or [] if g.get("kind") == kind]
    if len(gpus) != 1:
        raise AssertionError(f"{HOST} shows the GPUs {h[0].get('gpus')}, not one of the kind {kind}")
    return gpus[0]


def facts_problems(gpu, want):
    """What in a GPU's facts differs from `want`, a value or None for each of the four: [] when none."""
    facts = gpu.get("facts")
    if not isinstance(facts, dict):
        return [f"it shows no facts: {gpu}"]
    return [f"its {k} is {facts.get(k, 'missing')!r}, not {want[k]!r}" for k in FACT_KEYS
            if k not in facts or facts.get(k) != want[k]]


# --- the test images


def labels_of(probe, backend=BACKEND):
    return {LABEL_BACKEND: backend, LABEL_USERSPACE: USERSPACE, LABEL_PROBE: json.dumps(probe)}


def built(labels, name=None):
    try:
        return images.labelled_image(labels, name)
    except images.Unavailable as e:
        raise AssertionError(f"a test image cannot be built on this host: {e}")


class Removal:
    """Removes the images of the scenario's own names when the scenario ends (World.watchers)."""

    def __init__(self):
        self.names = []

    def stop(self):
        for name in self.names:
            images.remove(name)


def own_name(w, image):
    """A name of the scenario's own for `image`, removed once the scenario ends."""
    s = state(w)
    if "removal" not in s:
        s["removal"] = Removal()
        w.watchers.append(s["removal"])
    name = f"docker.io/drome-test/gpu-{image}-{programs.nonce()[:10]}:1"
    s["removal"].names.append(name)
    return name


def image(w, image_name):
    """(ref, digest) of the test image the scenario calls `image_name`, built once per scenario."""
    s = state(w)
    known = s.setdefault("images", {})
    if image_name in known:
        return known[image_name]
    if image_name == "plain":
        ref = w.program_image()
        got = (ref, images.images().get(ref))
    elif image_name in PROBES:
        got = built(labels_of(PROBES[image_name]), s.get("own", {}).get(image_name))
    elif image_name in OTHERS:
        backend, probe = OTHERS[image_name]
        got = built(labels_of(probe, backend), s.get("own", {}).get(image_name))
    elif image_name == "not json":
        got = built({LABEL_PROBE: "not json"})
    else:
        raise AssertionError(f"the areas' test images are plain, {', '.join([*PROBES, *OTHERS])}, not "
                             f"{image_name}")
    known[image_name] = got
    return got


def rebuild(w, image_name, probe):
    """`image_name`, rebuilt under its own name with `probe`: its new (ref, digest)."""
    s = state(w)
    ref, old = image(w, image_name)
    if ref not in s.get("own", {}).values():
        raise AssertionError(f"{image_name} was not built under a name of the scenario's own")
    got = built(labels_of(probe), ref)
    if got[1] == old:
        raise AssertionError(f"rebuilding {image_name} left its digest {old}")
    s["images"][image_name] = got
    s.setdefault("old_digests", {})[image_name] = old
    return got


def own_image(w, image_name):
    """`image_name` to be built under a name of the scenario's own, which a step rebuilds."""
    s = state(w)
    if image_name in s.get("images", {}):
        raise AssertionError(f"{image_name} was built before it was given a name of the scenario's own")
    s.setdefault("own", {})[image_name] = own_name(w, image_name)


# --- nodes and jobs


def started_script(name):
    return "; ".join([programs.report(START_REPORT, name), programs.done()])


def gpu_spec(w, image_ref, kind=KIND):
    return {"program": {"image": image_ref, "script": started_script(NODE)}, "tools": [REPORTER],
            "resources": dict(GIVEN, gpuKind=kind)}


def first_job(w, image_name):
    """j1: its one node, n1, given 1 GPU, running `image_name`."""
    ref, _ = image(w, image_name)
    if w.node_name not in (None, NODE):
        raise AssertionError(f"the scenario's first node is {w.node_name}, not {NODE}")
    w.job_name = w.job_name or JOB
    w.node_name = NODE
    spec = w.program(NODE, started_script(NODE), ref)
    spec["resources"] = dict(GIVEN)
    state(w)["first_image"] = image_name
    return spec


def other_doc(w, job, image_name, kind=KIND):
    """The job `job` of one node; under j1's policy only when the scenario gave j1 one."""
    ref, _ = image(w, image_name)
    return w.job_doc(job, [(NODE, gpu_spec(w, ref, kind))], w.policy_name() if w.policy is not None else None)


def submit_other(w, job, image_name, kind=KIND):
    """The job `job` of one node, n1, given 1 GPU, running `image_name`: drome's answer, whatever it is,
    with its id kept under its name when admitted."""
    w.ensure_reporter()
    got = w.submit([other_doc(w, job, image_name, kind)])[0]
    if got.get("outcome") == "admitted" and got.get("job"):
        w.helper_jobs.append(got["job"])
        state(w).setdefault("jobs", {})[job] = got["job"]
    state(w).setdefault("answers", {})[job] = got
    return got


def job_id(w, job):
    """The id of `job`: one this module submitted, or the scenario's own job."""
    got = state(w).get("jobs", {}).get(job)
    if got:
        return got
    if job in state(w).get("answers", {}):
        raise AssertionError(f"{job} was not admitted: drome answered {state(w)['answers'][job]}")
    if job == w.job_name and w.job_id:
        return w.job_id
    raise AssertionError(f"{job} was not admitted before this step")


def node_state(w, job):
    return rs.node_info(w, NODE, job_id(w, job)).get("state")


def wait_ended(w, job, timeout=WAIT):
    """n1 of `job` ended: its state no longer one a running node has (a blocked node has ended its
    attempt)."""
    from support import job_runs as jr
    running = jr.programs_running()
    try:
        return w.wait_for(f"the end of {NODE} of {job}",
                          lambda: (lambda s: s if s not in running else None)(node_state(w, job)), timeout)
    except AssertionError:
        raise AssertionError(f"{NODE} of {job} did not end within {timeout:.0f} s: it is "
                             f"{node_state(w, job)!r}; {not_built(w)}") from None


def run_first(w):
    """j1 admitted and its node ended."""
    w.ensure_applied()
    wait_ended(w, w.job_name)
    return w.job_id


def run_other(w, job, image_name, kind=KIND):
    got = submit_other(w, job, image_name, kind)
    if got.get("outcome") != "admitted":
        raise AssertionError(f"drome answered {job} {got.get('outcome')!r}, with the reasons "
                             f"{got.get('reasons')!r}; the scenario expects it admitted")
    wait_ended(w, job)
    return job_id(w, job)


def log_of(w, job):
    return Log(w.api.view(job=job_id(w, job), show="log")["records"])


def attempts(w, job):
    return [r["body"].get("attempt") for r in log_of(w, job).kind("attempt-started")
            if r["body"].get("node") == NODE]


def first_attempt(w, job):
    got = attempts(w, job)
    if not got:
        raise AssertionError(f"no attempt of {NODE} of {job} was recorded")
    return got[0]


def started(w, job, attempt):
    """The reports by which the program of `attempt` of `job` said it started: its calls to REPORTER,
    found in the job's log by the nonce `unit` adds to each (World.report_attempts)."""
    reports = w.reports(START_REPORT, NODE)
    if not reports:
        return []
    of = w.report_attempts(job_id(w, job))
    return [r for r in reports if of.get(r.get("nonce")) == attempt]


def wait_started(w, job):
    a = first_attempt(w, job)
    try:
        return w.wait_for(f"the program of {a} starting", lambda: started(w, job, a), UNIT_WAIT)
    except AssertionError:
        raise AssertionError(f"the attempt {a} of {NODE} of {job} did not start: its program never "
                             f"reported; {NODE} is {node_state(w, job)!r}, its attempt ended "
                             f"{ended_bodies(w, job, a)}") from None


def attempt_units(w, job, attempt):
    """The units of `attempt` that are its own: units() lists them with its id and the role program
    or agent; and containers containerd holds labelled with it."""
    from support import runtime
    listed = [u for u in w.units(job_id(w, job))
              if u.get("attempt") == attempt and u.get("role") in ("program", "agent")]
    held = []
    try:
        held = runtime.containers(**{"drome.attempt": attempt, "drome.role": "program"})
    except Exception:  # noqa: BLE001 - containerd unread is drome's units() alone
        pass
    return listed, held


def never_started(w, job):
    """What shows an attempt of n1 of `job` started: [] when none did."""
    problems = []
    for a in attempts(w, job):
        if started(w, job, a):
            problems.append(f"the program of {a} reported it started")
        listed, held = attempt_units(w, job, a)
        if listed or held:
            problems.append(f"{a} had the units {listed or held}")
    return problems


def ended_records(w, job, attempt):
    return log_of(w, job).kind("attempt-ended", attempt=attempt)


def ended_bodies(w, job, attempt):
    return [r["body"] for r in ended_records(w, job, attempt)]


def ended_reason(w, record):
    """The reason an `attempt-ended` record gives: its written text's (OQ-22: drome keeps a record's
    text apart, as `text`), or the body's own in a log from before it."""
    from support.records import written
    got = written(w.api, record).get("reason")
    return got if got is not None else record["body"].get("reason")


# --- the probes


def probes(w):
    got = w.api.gpu_probes()
    got = got.get("probes") if isinstance(got, dict) and "probes" in got else got
    if not isinstance(got, list) or not all(isinstance(p, dict) for p in got):
        raise AssertionError(f"gpu_probes() answered {got!r}, not a list of results")
    return got


def of_pair(found, digest, facts):
    return [p for p in found if p.get("image") == digest and p.get("facts") == dict(facts)]


def facts_of(w, kind=KIND):
    """The four facts drome shows for `kind`: the seam's for g1, and nulls for g2, which no seam
    names and which is no DRM node."""
    if kind == KIND2 and state(w).get("second"):
        return dict.fromkeys(FACT_KEYS)
    if kind != KIND:
        raise AssertionError(f"the scenario's GPU with facts is {KIND}, not {kind}")
    return dict(state(w)["facts"])


def probe_records(w, job):
    return log_of(w, job).kind("gpu-probe")


def probe_problems(p, digest, facts, result, backend=None, userspace=None):
    """What in a probe's result differs from what is wanted: [] when nothing does."""
    want = [("image", digest), ("facts", dict(facts)), ("result", result)]
    if backend is not None:
        want += [("backend", backend), ("userspace", userspace)]
    return [f"its {k} is {p.get(k, 'missing')!r}, not {v!r}" for k, v in want if p.get(k) != v]


def record_pair(w, image_name, result, kind=KIND):
    """The pair of `image_name` and `kind` recorded `result`, by a job of its own, jp: the result."""
    run_other(w, PAIR_JOB, image_name, kind)
    _, digest = image(w, image_name)
    facts = facts_of(w, kind)
    got = w.wait_for(f"the pair of {image_name} and {kind} listed",
                     lambda: of_pair(probes(w), digest, facts), UNIT_WAIT)
    if got[0].get("result") != result:
        raise AssertionError(f"the scenario cannot be set up: the pair of {image_name} and {kind} was "
                             f"recorded {got[0].get('result')!r}, not {result}: {got[0]}")
    s = state(w)
    s["pair"] = {"image": image_name, "digest": digest, "facts": facts, "result": result,
                 "probe": got[0].get("probe"), "kind": kind}
    return s["pair"]


def the_pair(w):
    got = state(w).get("pair")
    if not got:
        raise AssertionError("no pair was recorded before this step")
    return got


# --- reasons


def reason_text(body):
    return json.dumps(body.get("reason") if isinstance(body, dict) else body, ensure_ascii=False)


def names_image(text, ref, digest):
    return ref in text or digest in text or digest.split(":")[-1] in text


def missing_names(text, ref, digest, tokens):
    missing = [] if names_image(text, ref, digest) else [f"the image ({ref} or {digest})"]
    return missing + [t for t in tokens if t not in text]

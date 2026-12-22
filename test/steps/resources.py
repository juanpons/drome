# SPDX-License-Identifier: Apache-2.0
"""Resources (BEHAVIOUR-SPECS.md, 7.3; ARCHITECTURE.md, "drome's API, from area 7.3"): a program node's
unit gets what it declares, a job asking more than its policy or any host allows is rejected, an
attempt waits for what is busy and never starts short, past its wait its node blocks with a
question, and its run-time and memory limits are kept.

How the scenarios are set up is support/resources.py's docstring.

- **A step that needs this area fails as not implemented** until drome's build lists area 7.3 and
  `drome serve` takes `--host-resources`: the Background's first step.
- **"t1 is running"** holds t1 at its output with hold-attempt; **"t1 ends"** releases it.
- **"t2 becomes ready"** is j2, the job of t2 alone, admitted while t1 holds the GPU. "Recorded
  waiting" is j2's `waiting` record, wanting the GPU with none free, while j2 has no unit for
  CALM seconds; t2 "then starts with the GPU" when its program reports the GPU's device nodes and
  the index drome gave it.
- **"has waited 60 seconds"** moves the test clock 60 s once t2 is recorded waiting, and waits
  until t2 is blocked.
- **"60 seconds pass on the test clock"** is test/steps/losers.py's step, which first does what
  the Givens left: BS-251's job admitted, its unit running and its checkpoint recorded.
- **BS-536's "writes"** (fixes-9 v2) runs t1 to its gate and reads its unit's spec there; "gone
  from the host" waits for the attempt's end and its unit's removal, then for nothing to be left
  where the spec put /work.
- **BS-537's "t1 is running"** is BS-249's, with disk in place of the GPU; "until t1 ends" also
  waits for a unit of t2 once t1 has ended.
- **BS-538's "checks an output of j1"** (fixes-10) registers c1, arms hold-unit on t1's output and
  admits j1; the held unit's spec is read, the hold let go, and c1's `check` record waited for.
  "Gone from the host" waits for c1's unit to be removed, then for nothing to be left where its
  spec put /work, as BS-536's does.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import programs  # noqa: E402
from support import resources as rs  # noqa: E402
from support import types  # noqa: E402,F401
from support.world import UNIT_WAIT  # noqa: E402


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def first(w, name):
    if name != w.node_name:
        raise AssertionError(f"{name} is not the scenario's first node, {w.node_name}")


# --- the Background


@given('drome runs units on the host "{host:Name}", which has {n:d} GPU')
def host_with_gpu(context, host, n):
    rs.background(context.world, host, n)


@given('the policy allows at most {n:d} GPUs per node')
def policy_max_gpus(context, n):
    rs.max_gpus(context.world, n)


@given('the policy declares a default resource wait of {s:d} seconds')
def policy_default_wait(context, s):
    rs.default_wait(context.world, s)


# --- BS-247: a program node's unit gets what it declares


@given('"{node:Name}" is a program node declaring {c:d} processors, {m:d} GiB of memory and {g:d} GPU')
def declaring_all(context, node, c, m, g):
    w = context.world
    _, devices = rs.gpu()
    rs.node(w, node, {"cpus": c, "memoryMiB": m * 1024, "gpus": g}, rs.sees(node, devices),
            rs.image(rs.SEES_APPLETS))


@when('"{node:Name}" runs and reports what its unit sees')
def runs_and_reports(context, node):
    w = context.world
    first(w, node)
    rs.apply_first(w)
    got = w.wait_reports(f"{node} reporting what its unit sees",
                         lambda reports: [r for r in reports
                                          if r.get("report") == "sees" and r.get("node") == node],
                         UNIT_WAIT)
    rs.state(w)["sees"] = got[0]


@then('it reports {c:d} processors, {m:d} GiB of memory and {g:d} GPU')
def reports_what_declared(context, c, m, g):
    w = context.world
    report = rs.state(w).get("sees")
    if report is None:
        raise AssertionError("no program reported what its unit sees before this step")
    problems = rs.sees_problems(report, c, m, g, rs.gpu()[1])
    assert not problems, "the unit is not given what its node declares: " + "; ".join(problems)


# --- BS-531: a program node's unit can open its GPU


@given('"{node:Name}" is a program node declaring {n:d} GPU')
def declaring_one_gpu(context, node, n):
    rs.node(context.world, node, {"gpus": n}, rs.opens(node))


@given("the host gives the GPU's device nodes only to their owner and their group, neither of them "
       "the unit's user")
def devices_owner_group_only(context):
    _, devices = rs.gpu()
    problems = rs.device_problems(devices)
    if problems:
        raise AssertionError(f"the scenario cannot be set up: {rs.HOST}'s GPU is not given to its "
                             "owner and group alone: " + "; ".join(problems))


@when("\"{node:Name}\" runs and opens each of its GPU's device nodes for reading and writing")
def runs_and_opens(context, node):
    w = context.world
    first(w, node)
    rs.apply_first(w)
    got = w.wait_reports(f"{node} reporting what it opened",
                         lambda reports: [r for r in reports
                                          if r.get("report") == "opens" and r.get("node") == node],
                         UNIT_WAIT)
    rs.state(w)["opens"] = got[0]


@then('every open succeeds')
def every_open_succeeds(context):
    w = context.world
    report = rs.state(w).get("opens")
    if report is None:
        raise AssertionError("no program reported what it opened before this step")
    got = rs.opened(report)
    _, devices = rs.gpu()
    assert sorted(got) == sorted(devices), (
        f"the program found the device paths {sorted(got)} in resources.json, "
        f"{report.get('resources')!r}; the GPU's are {devices}")
    failed = {p: r for p, r in got.items() if r != "ok"}
    assert not failed, f"opening for reading and writing failed: {failed}"


# --- BS-248, BS-286: resources beyond the policy or any host are rejected


@given('"{node:Name}" is a program node declaring {n:d} GPUs')
def declaring_gpus(context, node, n):
    rs.node(context.world, node, {"gpus": n})
    rs.state(context.world)["declared"] = (node, n)


@given('"{node:Name}" is a program node declaring {n:d} GPU of the kind "{kind:Name}", which no '
       'host offers')
def declaring_kind(context, node, n, kind):
    if kind == rs.gpu()[0]:
        raise AssertionError(f"the scenario cannot be set up: {rs.HOST} offers a GPU of the kind {kind}")
    rs.node(context.world, node, {"gpus": n, "gpuKind": kind})
    rs.state(context.world)["declared"] = (node, kind)


@when('its job is submitted')
def its_job_submitted(context):
    """Submitted with its policy, its answer kept whatever it is; nothing is run on."""
    w = context.world
    w.complete_nodes()
    if w.policy is not None:
        w.apply([w.policy_manifest()])
    got = w.submit([w.job_manifest()])[0]
    if got.get("outcome") == "admitted" and got.get("job"):
        w.job_id = got["job"]
        w.on_admitted(w.api)


def declared(w):
    got = rs.state(w).get("declared")
    if not got:
        raise AssertionError("no node declared resources before this step")
    return got


@then("the job is rejected, naming the policy's limit")
def rejected_policy_limit(context):
    """`resources-over-policy`, naming the node, the field, the value and the limit."""
    w = context.world
    node, n = declared(w)
    limit = w.policy.get("maxResources", {}).get("gpus")
    rs.refused(w, w.job_name, "resources-over-policy", node, "gpus", str(n), str(limit))


@then('the job is rejected, naming that no host offers them')
def rejected_no_host(context):
    """`no-host-offers`, naming the node and the field."""
    w = context.world
    node, _ = declared(w)
    rs.refused(w, w.job_name, "no-host-offers", node, "gpus")


@then('the job is rejected, naming the GPUs')
def rejected_kind(context):
    """`no-host-offers`, naming the node, the field gpuKind and the kind."""
    w = context.world
    node, kind = declared(w)
    rs.refused(w, w.job_name, "no-host-offers", node, "gpuKind", kind)


# --- BS-249, BS-250: an attempt waits for its resources, and blocks past its wait


def pair(w, a, b, n, wait=None):
    """`a`, j1's node, and `b`, j2's, each declaring `n` GPU; `b` with its own wait if given."""
    _, devices = rs.gpu()
    rs.node(w, a, {"gpus": n}, rs.held_then_done(a))
    first(w, a)
    wanted = {"gpus": n}
    if wait is not None:
        wanted["maxWaitSeconds"] = wait
    rs.second(w, b, wanted, rs.starts_with(b, devices))


@given('"{a:Name}" and "{b:Name}" are program nodes each declaring {n:d} GPU, and "{c:Name}" is '
       'running')
def pair_running(context, a, b, n, c):
    w = context.world
    the("node running", c, a)
    pair(w, a, b, n)
    rs.run_held(w, a)


@given('"{a:Name}" and "{b:Name}" are program nodes each declaring {n:d} GPU, and "{c:Name}" '
       'declares a wait of {s:d} seconds')
def pair_with_wait(context, a, b, n, c, s):
    the("node declaring a wait", c, b)
    pair(context.world, a, b, n, wait=s)


@given('"{node:Name}" is running and will outlast the wait')
def running_outlasting(context, node):
    """Held at its output until the end of the scenario."""
    rs.run_held(context.world, node)


def of_second(w, name):
    if not rs.is_second(w, name):
        raise AssertionError(f"{name} is not the node of {rs.SECOND_JOB}")


@when('"{node:Name}" becomes ready')
def becomes_ready(context, node):
    w = context.world
    of_second(w, node)
    rs.submit_second(w)


@then('"{node:Name}" is recorded waiting on the GPU until "{other:Name}" ends')
def recorded_waiting(context, node, other):
    """Recorded waiting, wanting the GPU with none free, and no unit started while the GPU is
    held; then the hold on `other` is released, and `other` ends."""
    w = context.world
    of_second(w, node)
    first(w, other)
    s = rs.state(w)
    job = s.get("second_job")
    if not job:
        raise AssertionError(f"{node} was not made ready before this step")
    body = rs.wait_waiting(w, job, node)
    problems = rs.waiting_problems(body, 1)
    assert not problems, f"{node} is recorded waiting, {body}, and: " + "; ".join(problems)
    deadline = time.time() + rs.CALM
    while time.time() < deadline:
        units = rs.units_of(w, job)
        assert not units, f"{node} waits for the GPU and yet has the units {units}"
        time.sleep(0.5)
    a = s["first_attempt"]
    assert not rs.ended(w, a), f"{other} ended while held: {rs.ended(w, a)}"
    s["waiting_attempt"] = body.get("attempt")
    rs.release_held(w)
    w.wait_for(f"{other} ended", lambda: rs.ended(w, a), UNIT_WAIT)


@then('"{node:Name}" then starts with the GPU')
def starts_with_gpu(context, node):
    """Its program reports the GPU's device nodes present and the index drome gave it, and its
    attempt-started record gives that GPU."""
    w = context.world
    of_second(w, node)
    _, devices = rs.gpu()
    got = w.wait_reports(f"{node} reporting the GPU it started with",
                         lambda reports: [r for r in reports
                                          if r.get("report") == "gpu" and r.get("node") == node],
                         UNIT_WAIT)[0]
    present = sorted((got.get("devices") or "").split())
    index = str(rs.gpu_index(w))
    assert present == sorted(devices) and (got.get("gpus") or "").strip() == index, (
        f"{node} started with the device nodes {present} and DROME_GPUS {got.get('gpus')!r}; the "
        f"GPU is {devices}, index {index}")
    job = rs.state(w)["second_job"]
    started = rs.log_of(w, job).attempts_of(node)
    given_ = [((a.get("resources") or {}).get("gpus")) for a in started]
    assert any(isinstance(g, list) and len(g) == 1 for g in given_), (
        f"the attempt-started records of {node} give the GPUs {given_}, not the one GPU")


@when('"{node:Name}" has waited {s:d} seconds on the test clock')
def has_waited(context, node, s):
    """j2 admitted, if it is not yet; once t2 is recorded waiting, the clock moves on `s` seconds,
    and t2 is waited for until it blocks."""
    w = context.world
    of_second(w, node)
    job = rs.submit_second(w)
    rs.wait_waiting(w, job, node)
    rs.advance_after(w, s)
    try:
        w.wait_for(f"{node} blocked",
                   lambda: rs.node_info(w, node, job).get("state") == "blocked", rs.WAIT)
    except AssertionError:
        pass  # what it is instead is the Then's to say


@then('"{node:Name}" is blocked with exactly {n:d} open question, naming the GPU')
def blocked_naming_gpu(context, node, n):
    w = context.world
    of_second(w, node)
    info = rs.node_info(w, node, rs.state(w)["second_job"])
    qs = rs.open_questions(info)
    assert info.get("state") == "blocked", f"the state of {node} is {info.get('state')!r}, not blocked"
    assert len(qs) == n, f"{node} has {len(qs)} open questions, {qs}; the scenario expects {n}"
    problems = [p for q in qs for p in rs.question_problems(q)]
    assert not problems, f"the question of {node}, {qs}: " + "; ".join(problems)


# --- BS-251: a run-time limit is kept


@given('"{node:Name}" is a program node declaring a run-time limit of {s:d} seconds and a '
       'checkpoint "{path:Name}"')
def run_time_limit(context, node, s, path):
    w = context.world
    spec = rs.node(w, node, {"maxRunSeconds": s})
    spec["checkpoint"] = path
    rs.state(w)["limit"] = s


@given('its program runs longer than that')
def runs_longer(context):
    """The node's program writes its checkpoint and sleeps past its limit in real time; the job is
    admitted once every Given has run, and its unit runs before the clock moves."""
    w = context.world
    s = rs.state(w)
    name = w.node_name
    path = w.node_spec(name).get("checkpoint")
    if not path or "limit" not in s:
        raise AssertionError("no node declared a run-time limit and a checkpoint before this step")
    content = rs.checkpoint_content()
    s["checkpoint"] = {"path": path, "content": content}
    w.node_spec(name)["program"]["script"] = rs.checkpointed(name, path, content)
    w.before_when.append(lambda: rs.start_checkpointed(w, name))


def the_attempt(w, node):
    first(w, node)
    a = rs.state(w).get("attempt")
    if not a:
        raise AssertionError(f"no attempt of {node} was started before this step")
    return a


@then('the attempt of "{node:Name}" is stopped and its unit removed')
def stopped_unit_removed(context, node):
    """Ended, failed, no sooner than its limit on the durable clock; and every unit of it reported
    removed."""
    w = context.world
    a = the_attempt(w, node)
    got = w.wait_for(f"{a} stopped", lambda: rs.failed(w, a), rs.WAIT)[-1]
    start = next((r for r in rs.log_of(w, w.job_id).kind("attempt-started", attempt=a)), None)
    limit = rs.state(w)["limit"]
    if start and got.get("at") and start.get("at"):
        ran = rs.moment(got["at"]) - rs.moment(start["at"])
        assert ran >= limit - 1, f"{a} was stopped {ran:.1f} s after it started, before its {limit} s"
    last = {}

    def removed():
        units = [u for u in w.units() if u.get("attempt") == a]
        last["units"] = units
        return units and all(u.get("state") == "removed" for u in units)
    try:
        w.wait_for(f"the unit of {a} removed", removed, UNIT_WAIT)
    except AssertionError:
        raise AssertionError(f"the units of {a} are {last.get('units')}, not all removed") from None


@then('its checkpoint "{path:Name}" is kept')
def checkpoint_kept(context, path):
    """The checkpoint record of the stopped attempt, and its bytes still read from the store."""
    w = context.world
    s = rs.state(w)
    cp = s.get("checkpoint") or {}
    the("checkpoint", path, cp.get("path"))
    a = s.get("attempt")
    records = [r["body"] for r in rs.log_of(w, w.job_id).kind("checkpoint", attempt=a)]
    assert records, f"the job log records no checkpoint of {a}"
    digest = records[-1].get("artifact")
    assert digest == cp.get("digest"), (f"the checkpoint of {a} is {digest}, not the digest of what "
                                        f"it wrote, {cp.get('digest')}")
    got = w.api.artifact_or_none(digest)
    assert got is not None and bytes(got) == cp["content"].encode(), (
        f"the checkpoint {digest} reads {got!r} from the store, not {cp['content']!r}")


@then('the failure class of that attempt is "{cls:Name}", and "{node:Name}" is blocked')
def that_class_and_blocked(context, cls, node):
    w = context.world
    a = the_attempt(w, node)
    records = rs.failed(w, a)
    assert records, f"{a} has not failed: it ended {[r['body'].get('outcome') for r in rs.ended(w, a)]}"
    got = records[-1]["body"].get("class")
    assert got == cls, f"{a} failed with the class {got!r}, not {cls!r}"
    try:
        w.wait_for(f"{node} blocked", lambda: rs.node_info(w, node).get("state") == "blocked", rs.WAIT)
    except AssertionError:
        raise AssertionError(f"the state of {node} is {rs.node_info(w, node).get('state')!r}, "
                             "not blocked") from None


# --- BS-252: a memory limit is kept, for the attempt that broke it alone


@given('"{a:Name}" is a program node declaring {n:d} GiB of memory, and "{b:Name}" runs on the '
       'same host')
def memory_limit(context, a, n, b):
    w = context.world
    rs.node(w, a, {"memoryMiB": n * 1024}, rs.allocates(a, n * rs.GIB + rs.OVER_BY))
    first(w, a)
    rs.other_runs(w, b)
    rs.state(w)["memory"] = (a, b, n)


@when('the program of "{node:Name}" allocates past {n:d} GiB')
def allocates_past(context, node, n):
    w = context.world
    got = rs.state(w).get("memory")
    if not got or got[0] != node or got[2] != n:
        raise AssertionError(f"{node} was not declared {n} GiB of memory before this step")
    rs.run_allocating(w, node, got[1])


@then('the attempt of "{node:Name}" is stopped, with the failure class "{cls:Name}"')
def stopped_with_class(context, node, cls):
    w = context.world
    a = the_attempt(w, node)
    records = rs.failed(w, a)
    allocated = [r.get("size") for r in w.reports("allocated", node)]
    assert records, (f"{a} has not failed: it ended {[r['body'].get('outcome') for r in rs.ended(w, a)] or 'never'}"
                     + (f", having allocated {allocated} bytes" if allocated else ""))
    got = records[-1]["body"].get("class")
    assert got == cls, f"{a} failed with the class {got!r}, not {cls!r}"


@then('the attempt of "{node:Name}" runs on')
def runs_on(context, node):
    """Not ended, and its unit running."""
    w = context.world
    a = rs.state(w).get("other")
    got = rs.state(w).get("memory")
    if not a or not got or got[1] != node:
        raise AssertionError(f"no attempt of {node} was started before this step")
    assert not rs.ended(w, a), f"{a} ended: {rs.ended(w, a)}"
    units = [u for u in w.units() if u.get("attempt") == a]
    assert any(u.get("state") == "running" for u in units), (
        f"the units of {a} are {units}, none of them running")


# --- fixes-9: the host's load on a `budget` ending (BS-534, FS-561)


@given('"{node:Name}" is a program node with a run-time limit of {limit:d} seconds that sleeps for '
       '{s:d}')
def limited_sleeper(context, node, limit, s):
    w = context.world
    rs.node(w, node, {"maxRunSeconds": limit}, rs.sleeper(node, s))
    rs.state(w)["limit"] = limit


@when("\"{node:Name}\" runs once on a quiet host, and once while half the host's CPUs are kept busy "
      "outside drome")
def runs_quiet_and_loaded(context, node):
    """j1 runs first, with nothing of the test's own on the host; then, with Load spinning on half
    the CPUs, the same node runs as the one node of j2. Each is waited for until its attempt
    ends; the load is stopped as soon as j2's has."""
    w = context.world
    first(w, node)
    # The host's one turn at a large artifact (support/big_artifacts.py), taken before the quiet
    # run and kept to the scenario's end, so that neither run is measured beside a scenario of
    # area 7.10 handling 1 GiB, or beside BS-518 (fixes-14). In a whole suite run_parallel.py
    # runs this scenario after its workers have ended (ALONE), so that the quiet run is quiet
    # (issue #308).
    from support import big_artifacts
    big_artifacts.take_turn(w)
    w.flush_givens()
    w.ensure_applied()
    s = rs.state(w)
    s["quiet"] = rs.run_to_end(w, node, w.job_id)
    load = rs.Load().start()
    w.watchers.append(load)
    try:
        time.sleep(rs.LOAD_SETTLE)
        job = rs.submit_again(w, rs.SECOND_JOB, node)
        s["loaded"] = rs.run_to_end(w, node, job)
    finally:
        load.stop()
    s["load"] = {"cpus": load.cpus, "spinning": load.n}


def runs(w):
    s = rs.state(w)
    if "quiet" not in s or "loaded" not in s:
        raise AssertionError("the node did not run quiet and loaded before this step")
    return {"quiet": s["quiet"], "loaded": s["loaded"]}


@then('both attempts end with the failure class "{cls:Name}"')
def both_end_with(context, cls):
    got = {k: (body.get("outcome"), body.get("class")) for k, (_, body) in runs(context.world).items()}
    wrong = {k: v for k, v in got.items() if v != ("failed", cls)}
    assert not wrong, f"the attempts ended {got}, not failed with the class {cls}"


@then("the loaded attempt's record gives the host's CPUs at least {x:g} busy, more than the quiet "
      "one's")
def loaded_busier(context, x):
    w = context.world
    got = runs(w)
    problems = [f"the {k} attempt {a}: {p}" for k, (a, body) in got.items()
                for p in rs.host_load_problems(body)]
    assert not problems, "; ".join(problems)
    quiet, loaded = (got[k][1]["hostLoad"]["busy"] for k in ("quiet", "loaded"))
    assert loaded >= x and loaded > quiet, (
        f"the loaded attempt's hostLoad.busy is {loaded} and the quiet one's {quiet}; the test kept "
        f"{rs.state(w).get('load')} busy, and expects at least {x}, above the quiet one's "
        f"(FS-561): {got['loaded'][1]['hostLoad']}, {got['quiet'][1]['hostLoad']}")


@then("both records give drome's own share under {x:g}")
def drome_share_under(context, x):
    got = runs(context.world)
    problems = [f"the {k} attempt {a}: {p}" for k, (a, body) in got.items()
                for p in rs.host_load_problems(body)]
    assert not problems, "; ".join(problems)
    shares = {k: body["hostLoad"]["drome"] for k, (_, body) in got.items()}
    assert all(v < x for v in shares.values()), (
        f"drome's own share of the host's CPUs is {shares}, not under {x} (FS-561)")


# --- fixes-9 v2: scratch space a program node declares (BS-536, BS-537, FS-563)


@given('"{node:Name}" is a program node declaring {n:d} MiB of disk')
def declaring_disk(context, node, n):
    w = context.world
    rs.node(w, node, {"diskMiB": n}, img=rs.image(rs.SCRATCH_APPLETS))
    first(w, node)
    rs.state(w)["disk_node"] = (node, n)


@when('the program of "{node:Name}" writes {a:d} MiB into "{path:Name}", and then {b:d} MiB more')
def writes_into_scratch(context, node, a, path, b):
    w = context.world
    the("scratch directory", path, rs.SCRATCH)
    got = rs.state(w).get("disk_node")
    if not got or got[0] != node:
        raise AssertionError(f"{node} was not declared any disk before this step")
    w.node_spec(node)["program"]["script"] = rs.scratch_writer(node, a, b)
    rs.state(w)["writes"] = (a, b)
    rs.run_scratch(w, node)


def scratch(w):
    got = rs.state(w).get("scratch")
    if not got:
        raise AssertionError("no program wrote into its scratch space before this step")
    return got


@then('its first write succeeded and its second failed for lack of space')
def first_ok_second_full(context):
    w = context.world
    got = scratch(w)
    a, _ = rs.state(w)["writes"]
    problems = rs.scratch_write_problems(got["report"], a)
    assert not problems, (f"declaring {rs.state(w)['disk_node'][1]} MiB of disk (FS-563): "
                          + "; ".join(problems) + f"; the program reported {got['report']}")


@then('once its attempt has ended, its scratch directory is gone from the host')
def scratch_gone(context):
    """The attempt ended and its unit removed, nothing is left where its spec put /work."""
    w = context.world
    got = scratch(w)
    place = got["place"]
    assert not place["problems"], "; ".join(place["problems"])
    a = got["attempt"]
    w.wait_for(f"{a} ended", lambda: rs.ended(w, a), UNIT_WAIT)
    w.wait_unit(a, "program", {"removed"})
    try:
        w.wait_for(f"the scratch space of {a} gone from the host",
                   lambda: not rs.scratch_left(place), rs.WAIT)
    except AssertionError:
        raise AssertionError(f"{a} has ended and its unit is removed, and its {rs.SCRATCH}, "
                             f"mounted as {place['mount']}, leaves {rs.scratch_left(place)} on the "
                             "host (FS-563)") from None


@given('drome runs units on a host declaring {n:d} MiB of disk')
def host_declaring_disk(context, n):
    rs.host_disk(context.world, n)


@given('"{a:Name}" and "{b:Name}" are program nodes each declaring {n:d} MiB of disk, and '
       '"{c:Name}" is running')
def disk_pair_running(context, a, b, n, c):
    w = context.world
    the("node running", c, a)
    rs.node(w, a, {"diskMiB": n}, rs.held_then_done(a))
    first(w, a)
    rs.second(w, b, {"diskMiB": n}, programs.done())
    rs.state(w)["disk_pair"] = (a, b, n)
    rs.run_held(w, a)


@when('"{node:Name}" becomes ready, and a job whose node declares {n:d} MiB of disk is applied')
def ready_and_too_big(context, node, n):
    w = context.world
    of_second(w, node)
    rs.submit_second(w)
    got = w.submit([rs.third_doc(w, n)])[0]
    if got.get("outcome") == "admitted" and got.get("job"):
        w.helper_jobs.append(got["job"])
    rs.state(w)["third"] = (n, got)


@then('"{node:Name}" is recorded waiting on disk until "{other:Name}" ends')
def recorded_waiting_disk(context, node, other):
    """Recorded waiting, wanting its disk with too little free, and no unit started while
    `other` holds it; then `other` is let go, ends, and `node`'s unit then starts."""
    w = context.world
    of_second(w, node)
    first(w, other)
    s = rs.state(w)
    job = s.get("second_job")
    if not job:
        raise AssertionError(f"{node} was not made ready before this step")
    n = s["disk_pair"][2]
    body = rs.wait_waiting(w, job, node)
    problems = rs.disk_waiting_problems(body, n)
    assert not problems, f"{node} is recorded waiting, {body}, and: " + "; ".join(problems)
    deadline = time.time() + rs.CALM
    while time.time() < deadline:
        units = rs.units_of(w, job)
        assert not units, f"{node} waits for disk and yet has the units {units}"
        time.sleep(0.5)
    a = s["first_attempt"]
    assert not rs.ended(w, a), f"{other} ended while held: {rs.ended(w, a)}"
    rs.release_held(w)
    w.wait_for(f"{other} ended", lambda: rs.ended(w, a), UNIT_WAIT)
    w.wait_for(f"a unit of {node} once {other} ended", lambda: w.units(job), UNIT_WAIT)


@then('the job declaring {n:d} MiB is rejected at admission, naming "{field:Name}"')
def too_big_rejected(context, n, field):
    """`no-host-offers`, naming the node and the field."""
    w = context.world
    got = rs.state(w).get("third")
    if not got or got[0] != n:
        raise AssertionError(f"no job declaring {n} MiB of disk was applied before this step")
    from support import projects as pj
    pj.refused_with(got[1], rs.THIRD_JOB, "no-host-offers", rs.THIRD_NODE, field)


# --- fixes-10: a Check's scratch space (BS-538, FS-563 amended)


@given('the Check "{check:Name}" declares {n:d} MiB of disk')
def check_declaring_disk(context, check, n):
    w = context.world
    the("Check", check, rs.CHECK)
    w.check_specs[check] = {"resources": {"diskMiB": n}}
    rs.state(w)["disk_check"] = (check, n)


@given('it writes {a:d} MiB into "{path:Name}", then {b:d} MiB more, and passes when the second '
       'write failed')
def check_writes(context, a, path, b):
    w = context.world
    the("scratch directory", path, rs.SCRATCH)
    got = rs.state(w).get("disk_check")
    if not got:
        raise AssertionError("no Check was declared any disk before this step")
    w.checks[got[0]] = rs.scratch_check(a, b)
    rs.state(w)["check_writes"] = (a, b)


@when('"{check:Name}" checks an output of "{job:Name}"')
def check_runs(context, check, job):
    w = context.world
    the("Check", check, rs.CHECK)
    the("job", job, rs.JOB)
    if check not in w.checks:
        raise AssertionError(f"{check} was given no script before this step")
    rs.checked_node(w)
    rs.run_check_scratch(w, check, rs.image(rs.SCRATCH_APPLETS))


def check_scratch(w):
    got = rs.state(w).get("check_scratch")
    if not got:
        raise AssertionError("no Check ran with scratch space before this step")
    return got


@then('its result is pass')
def check_passed(context):
    w = context.world
    got = check_scratch(w)
    r = got["record"]
    n = rs.state(w)["disk_check"][1]
    assert r.get("result") == "pass", (
        f"{rs.CHECK}, declaring {n} MiB of disk (FS-563), has the result {r.get('result')!r}; "
        f"it printed: {rs.check_detail(w, r)}")


@then('once it has ended, its scratch directory is gone from the host')
def check_scratch_gone(context):
    """Its unit removed, nothing is left where its spec put /work."""
    w = context.world
    got = check_scratch(w)
    place = got["place"]
    assert not place["problems"], "; ".join(place["problems"])
    cid = got["unit"]
    w.wait_for(f"the unit of {rs.CHECK}, {cid}, removed", lambda: rs.check_unit_gone(w, cid),
               UNIT_WAIT)
    try:
        w.wait_for(f"the scratch space of {cid} gone from the host",
                   lambda: not rs.scratch_left(place), rs.WAIT)
    except AssertionError:
        raise AssertionError(f"the unit of {rs.CHECK}, {cid}, is removed, and its {rs.SCRATCH}, "
                             f"mounted as {place['mount']}, leaves {rs.scratch_left(place)} on the "
                             "host (FS-563)") from None


# --- fixes-15 v3: a run-time limit alone needs no resource wait (BS-722, FS-338)


@given('a policy that declares no resource wait')
def policy_without_wait(context):
    """j1's policy, declaring no `resourceWaitSeconds`, applied with the job (area 7.12's BS-722;
    ARCHITECTURE.md, "academia, from areas 7.14 and 5.26", FS-338)."""
    from support import check_gpu as cg
    w = context.world
    cg.require(w)
    w.job_name = w.job_name or rs.JOB
    policy = w.policy_of(w.job_name)
    policy.pop("resourceWaitSeconds", None)
    rs.state(w)["no_wait_policy"] = True


@when('"{user:Name}" applies under it a job whose program node declares a run-time limit of '
      '{s:d} seconds')
def applies_run_time_only(context, user, s):
    apply_declaring(context.world, user, {"maxRunSeconds": s})


@when('"{user:Name}" applies under it a job whose program node declares a run-time limit of '
      '{s:d} seconds and {n:d} processor')
def applies_run_time_and_cpus(context, user, s, n):
    apply_declaring(context.world, user, {"maxRunSeconds": s, "cpus": n})


def apply_declaring(w, user, resources):
    """j1, its one program node declaring `resources` and no wait, applied under the policy the
    Given made; drome's answer kept for "the job is admitted" or "rejected, naming …"."""
    if user != "owner":
        raise AssertionError(f"the tests apply as the owner, not as {user}")
    if not rs.state(w).get("no_wait_policy"):
        raise AssertionError("no policy declaring no resource wait was made before this step")
    w.node_name = w.node_name or "n1"
    spec = w.program(w.node_name, programs.done())
    spec["resources"] = dict(resources)
    w.complete_nodes()
    manifests = [w.policy_manifest(), w.job_manifest()]
    got = w.submit(manifests)
    w.answer = [got[-1]]
    if got[-1].get("outcome") == "admitted":
        w.job_id = got[-1].get("job")

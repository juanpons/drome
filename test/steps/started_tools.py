# SPDX-License-Identifier: Apache-2.0
"""A Tool drome starts (BEHAVIOUR-SPECS.md, 10.3; ARCHITECTURE.md, "A Tool drome starts"): the started
test tool (doubles/mcptool.c in an image of doubles/images.py), its unit for each call, the
resources it declares or a node gives it, its limits, its state, and what a Tool's schema refuses.

- What each unit saw is the `record` of its call's result (support/ext_tools.py): its own start,
  how many calls it received, its `resources.json`, what reaching out gave, its state's lines.
- **A TCP connection** is tried to a listener of the test's own on this host's address, where a
  unit with a network would connect; `/run/drome/drome.sock` is where an attempt's unit has
  drome's socket.
- **The host's GPU** is area 7.6's: `h1` with one GPU of kind `g1`, its facts the seam's, and the
  started test tool's image labelled with a probe that passes (support/gpu_probes.py).
- **A started Tool that declares resources declares a wait of 60 seconds**, never spent, unless
  the step says it declares none: a job granting one that declares none is rejected under a
  policy with no wait (FS-780), which only BS-762's second row is about.
- **BS-766's fifth call** is made by `n1` of a second job, `j2`, applied after the Tool's second
  version: a job resolves its Tools at admission (FS-248).
- **BS-820's second call** is `n1` of a second job too, applied once the clock has moved: an
  attempt left running across a month would lose its lease.
- **BS-821's server** answers its first call with a task that stays working, and a call that
  finds its state at once (mcptool.c, `hold_first`); the node declares one transient retry, whose
  call's record shows the state the stopped call left.
- **BS-822's requests** are what the server wrote to its standard error, where drome kept it.
"""
import copy
import json
import socket
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import ext_tools as xt  # noqa: E402
from support import gpu_probes as gp  # noqa: E402
from support import outputs as op  # noqa: E402
from support import programs  # noqa: E402
from support import projects as pj  # noqa: E402
from support import resources as rs  # noqa: E402
from support import tool_defs as td  # noqa: E402
from support import types  # noqa: E402,F401

AREA = "10.3"
WAIT_S = 60
SOCK = "/run/drome/drome.sock"
TOOL_DESCRIPTION = "Reads one probe in a unit of its own and answers what it saw there."
TOOL_SCHEMA = {"type": "object", "properties": {"x": {"type": "integer"}}}
FACTS = {"driver": "1.0", "kernel": "6.0", "vendor": "test", "device": "test-gpu"}


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want!r}, not {got!r}")


def note(w, **kw):
    s = xt.state(w).setdefault("started", {})
    s.update(kw)
    return s


def started(w):
    return xt.state(w).setdefault("started", {})


class Listener:
    """A TCP listener of the test's own on every address of this host, until stop()."""

    def __init__(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.bind(("0.0.0.0", 0))
        self.sock.listen(8)
        self.port = self.sock.getsockname()[1]

    @staticmethod
    def address():
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect(("192.0.2.1", 9))
                return s.getsockname()[0]
        except OSError:
            return "127.0.0.1"

    def stop(self):
        self.sock.close()


def labels(w):
    return gp.labels_of(gp.PROBES["probe-ok"]) if started(w).get("gpu") else None


def tool(w, name, options=None, resources=None, wait=True, **kw):
    """The started test tool `name`, registered, doing what `options` say."""
    xt.require(w, AREA)
    if resources:
        resources = dict(resources)
        if wait:
            resources["maxWaitSeconds"] = WAIT_S
    note(w, name=name, options=dict(options or {}), resources=resources, kw=dict(kw))
    return xt.started_tool(w, name, AREA, options=options, resources=resources, labels=labels(w), **kw)


# --- BS-761


@given('the started test tool "{name:Name}" tries, at each call, to open a TCP connection and "{path:Name}"')
def tries_to_reach_out(context, name, path):
    w = context.world
    the("socket", path, SOCK)
    xt.require(w, AREA)
    listener = Listener()
    w.listeners.append(listener)
    tool(w, name, {"tcp": f"{listener.address()}:{listener.port}", "sock": path})


def records(w, node, tool_name):
    """The `record` of each of the node's settled calls of the Tool, in order."""
    log = w.log()
    out = []
    for call, _ in xt.calls_of(w, node, tool_name, log):
        text = xt.settled_text(w, call, log)
        p = xt.payload_of(text) if text else None
        out.append((call, (p or {}).get("record"), text))
    return out


@then('two units of "{name:Name}" ran, each receiving one modern "tools/call" on its standard input and '
      'answering on its standard output')
def two_units_ran(context, name):
    w = context.world
    got = records(w, w.node_name, name)
    problems = []
    if len(got) != 2:
        problems.append(f"the log holds {len(got)} calls of {name}")
    for call, rec, text in got:
        if not rec:
            problems.append(f"the call {call} settled with {str(text)[:200]!r}, nothing of the tool's")
        elif rec.get("calls") != 1:
            problems.append(f"the unit of {call} received {rec.get('calls')} tools/call")
    starts = [rec.get("start") for _, rec, _ in got if rec]
    if len(set(starts)) != len(starts):
        problems.append(f"the calls were answered by the same start, {starts}")
    xt.no_problems(f"the units of {name}; {op.node_story(w, w.node_name)}", problems)


@then('both attempts to reach out failed in each unit')
def reaching_out_failed(context):
    w = context.world
    problems = []
    for call, rec, _ in records(w, w.node_name, started(w)["name"]):
        for what in ("tcp", "sock"):
            got = (rec or {}).get(what)
            if not isinstance(got, str) or not got.startswith("failed"):
                problems.append(f"in the unit of {call}, {what} gave {got!r}")
    xt.no_problems("reaching out", problems)


@then('no unit of "{name:Name}" remains once the job has ended')
def no_unit_once_ended(context, name):
    xt.no_problems(f"the units of {name}", xt.no_units_problems(context.world))


@then('no unit of "{name:Name}" remains')
def no_unit_remains(context, name):
    xt.no_problems(f"the units of {name}", xt.no_units_problems(context.world))


# --- BS-762


@given('the host has one GPU, proven for the image of the started test tool')
def host_with_gpu(context):
    w = context.world
    xt.require(w, AREA)
    xt.state(w)
    gp.background(w, gp.HOST, 1, gp.KIND, FACTS)
    note(w, gpu=True)


GPU_RESOURCES = {"cpus": 1, "memoryMiB": 256, "gpus": 1, "gpuKind": gp.KIND}


@given('the started test tool "{name:Name}" declares 1 processor, 256 MiB of memory and 1 GPU, and a wait of '
       '{seconds:d} seconds')
def declares_gpu_and_wait(context, name, seconds):
    w = context.world
    tool(w, name, {"sleep": 2}, dict(GPU_RESOURCES, maxWaitSeconds=seconds), wait=False)


@given('the started test tool "{name:Name}" declares 1 processor, 256 MiB of memory and 1 GPU, and no wait')
def declares_gpu_no_wait(context, name):
    tool(context.world, name, {"sleep": 2}, dict(GPU_RESOURCES), wait=False)


@given('the policy of the job declares no resource wait')
def policy_no_wait(context):
    w = context.world
    w.job_name = w.job_name or "j1"
    policy = w.policy_of(w.job_name)
    policy.pop("resourceWaitSeconds", None)
    rs.max_gpus(w, 1)


def caller(w, node, tool_name, arguments_list, first=1):
    xt.program_node(w, node, [tool_name])
    xt.set_script(w, node, xt.calls_script(node, [(tool_name, a) for a in arguments_list], first))


@when('the nodes "{a:Name}" and "{b:Name}" each call "{name:Name}" at once')
def two_nodes_call(context, a, b, name):
    w = context.world
    xt.require(w, AREA)
    caller(w, a, name, [{"x": 1}])
    caller(w, b, name, [{"x": 2}])
    note(w, callers=[a, b])
    xt.run_programs(w, [a, b])


@then('each unit\'s "resources.json" holds those values and one GPU, and the second unit started after the first '
      'ended')
def units_got_resources(context):
    w = context.world
    recs, problems = [], []
    for node in started(w)["callers"]:
        rec = xt.payload_n(w, node, 1).get("record") or {}
        recs.append(rec)
        r = xt.resources_of(rec)
        if (r.get("cpus"), r.get("memoryMiB")) != (1, 256) or len(r.get("gpus") or []) != 1:
            problems.append(f"the unit of {node}'s call holds the resources {rec.get('resources')!r}")
        if not rec.get("gpus"):
            problems.append(f"the unit of {node}'s call has DROME_GPUS {rec.get('gpus')!r}")
    recs.sort(key=lambda r: r.get("startedMs") or 0)
    if len(recs) == 2 and (recs[1].get("startedMs") or 0) < (recs[0].get("answeredMs") or 0):
        problems.append(f"the second unit started at {recs[1].get('startedMs')}, before the first answered at "
                        f"{recs[0].get('answeredMs')}")
    xt.no_problems("the two units", problems)


def submit_job(w):
    """The scenario's job, submitted whatever drome answers."""
    w.api  # noqa: B018
    w.complete_nodes()
    if w.policy is not None:
        w.apply([w.policy_manifest()])
    return w.submit([w.job_manifest()])


@when('a job granting "{name:Name}" to "{node:Name}" is applied')
def job_granting(context, name, node):
    w = context.world
    xt.require(w, AREA)
    caller(w, node, name, [{"x": 1}])
    submit_job(w)


def rejected(w, *tokens):
    """The job the scenario submitted is refused, its reasons naming each token."""
    answer = (w.answer or [{}])[-1]
    pj.refused_with(answer, w.job_name, *tokens)


@then('the job is rejected, naming "{a:Name}" and "{b:Name}" and "{c:Name}"')
def rejected_three(context, a, b, c):
    rejected(context.world, a, b, c)


# --- BS-763


def applies(w, spec):
    xt.require(w, AREA)
    xt.state(w)
    return td.apply(w, xt.manifest(w, xt.PROBE, spec))


@when('the owner applies the started Tool "{name:Name}" whose server lists "{same:Name}" with a description, '
      'declaring neither a description nor parameters')
def applies_listing(context, name, same):
    the("Tool", (name, same), (xt.PROBE, xt.PROBE))
    applies(context.world, xt.started_spec({}, declare=False))


@when('the owner applies the started Tool "{name:Name}" on an image that does not exist, declaring neither a '
      'description nor parameters')
def applies_no_image(context, name):
    w = context.world
    the("Tool", name, xt.PROBE)
    image = f"docker.io/drome-test/no-such-image:{programs.nonce()}"
    note(w, image=image)
    applies(w, xt.started_spec(declare=False, image=image))


@when('the owner applies the started Tool "{name:Name}" whose server lists only "{other:Name}", declaring neither '
      'a description nor parameters')
def applies_listing_other(context, name, other):
    the("Tool", (name, other), (xt.PROBE, "other"))
    applies(context.world, xt.started_spec({"list": "other"}, declare=False))


@then("it is applied with the server's description and schema, which no manifest gave")
def applied_with_servers(context):
    w = context.world
    got = td.answer(w)
    if got.get("outcome") != "registered":
        raise AssertionError(f"drome answered the Tool {got.get('outcome')!r}, not registered: {got.get('reasons')}")
    d = td.definition_of(w, xt.PROBE)
    if (d.get("description"), d.get("parameters")) != (TOOL_DESCRIPTION, TOOL_SCHEMA):
        raise AssertionError(f"its definition is {json.dumps(d)[:600]}, not the server's own")


@then('it is refused "{code:Name}", naming the image')
def refused_naming_image(context, code):
    w = context.world
    got = td.answer(w)
    problems = td.refusal_problems(got, code)
    if started(w)["image"] not in td.refusal_text(got):
        problems.append(f"its reasons do not name the image {started(w)['image']}")
    xt.no_problems(f"the apply answered {json.dumps(got)[:800]}", problems)


# --- BS-764 and BS-765


@given('the started test tool "{name:Name}" declares a run-time limit of {limit:d} seconds, and its server sleeps '
       '{seconds:d} seconds')
def limit_and_sleeps(context, name, limit, seconds):
    w = context.world
    tool(w, name, {"sleep": seconds}, maxRunSeconds=limit)
    xt.state(w)["fails"] = True


@given('the started test tool "{name:Name}" declares {mib:d} MiB of memory, and its server allocates {alloc:d} MiB')
def memory_and_allocates(context, name, mib, alloc):
    w = context.world
    tool(w, name, {"alloc": alloc, "sleep": 5}, {"memoryMiB": mib})
    xt.state(w)["fails"] = True


@given('the server of the started test tool "{name:Name}" writes "{text:Name}" to its standard error and exits '
       '{status:d} at a call')
def writes_and_exits(context, name, text, status):
    w = context.world
    tool(w, name, {"stderr": text, "exit": status})
    xt.state(w)["fails"] = True


LIMITS = {"the run-time limit": ("maxrunseconds", "run-time", "run time", "runtime"),
          "the memory limit": ("memory",)}


def failed_at(context, node, cls, limit):
    w = context.world
    problems = xt.failure_problems(w, node, cls)
    _, _, text = xt.failed_attempt(w, node)
    if not any(word in text.lower() for word in LIMITS[limit]):
        problems.append(f"its reason does not name {limit}: {text[:400]!r}")
    xt.no_problems(f"the attempt of {node}", problems)


@then('the attempt of "{node:Name}" failed with class "{cls:Name}", naming the run-time limit')
def failed_at_run_time(context, node, cls):
    failed_at(context, node, cls, "the run-time limit")


@then('the attempt of "{node:Name}" failed with class "{cls:Name}", naming the memory limit')
def failed_at_memory(context, node, cls):
    failed_at(context, node, cls, "the memory limit")


# --- BS-766 and BS-818: state, and a node's own figures


@given('the started test tool "{name:Name}" declares {mib:d} MiB of state, and its server appends a line to '
       '"/state/log" and answers the file\'s lines, as an error at the first run of a content and as a result at '
       'the second')
def keeps_state(context, name, mib):
    tool(context.world, name, {"state": 1, "error_first": 1}, state_mib=mib)


@given('the started test tool "{name:Name}" declares 2 processors, 1,024 MiB of memory and {mib:d} MiB of state, '
       'and its server answers an error at the first run of a content')
def sized_with_state(context, name, mib):
    tool(context.world, name, {"state": 1, "error_first": 1}, {"cpus": 2, "memoryMiB": 1024}, state_mib=mib)


@given('"{node:Name}" is a program node granted "{name:Name}"')
def program_granted(context, node, name):
    w = context.world
    if name not in w.classes:
        raise AssertionError(f"the scenario applied no Tool {name}")
    xt.program_node(w, node, [name])


@given('"{a:Name}" is a program node granted "{name:Name}" that gives it tool resources of {mib:d} MiB of '
       'memory, and "{b:Name}" a program node granted "{same:Name}" that gives it none')
def two_programs_sized(context, a, name, mib, b, same):
    w = context.world
    the("Tool", same, name)
    xt.program_node(w, a, [name])["toolResources"] = {name: {"memoryMiB": mib}}
    xt.program_node(w, b, [name])
    note(w, sized=(a, b, mib))


@when('"{node:Name}" calls "{name:Name}" with the argument x 1, again with x 1, then with x 2, then with x 1, and '
      'a node of a second job calls it with x 1 after a second version of "{same:Name}" declaring other resources '
      'is applied')
def five_calls(context, node, name, same):
    w = context.world
    the("Tool", same, name)
    xt.require(w, AREA)
    xt.set_script(w, node, xt.calls_script(node, [(name, {"x": x}) for x in (1, 1, 2, 1)]))
    xt.run_programs(w, [node])
    s = started(w)
    tool(w, name, s["options"], {"memoryMiB": 128}, **s["kw"])
    spec = copy.deepcopy(w.node_spec(node))
    spec["program"]["script"] = xt.calls_script(node, [(name, {"x": 1})], first=5)
    w.run_helper("j2", [(node, spec)])
    note(w, caller=node)


LINES = {"one line": 1, "two lines": 2}


@then('the five answers hold {a}, {b}, {c}, {d} and {e}')
def five_answers(context, a, b, c, d, e):
    w = context.world
    node = started(w)["caller"]
    want = [LINES[x] for x in (a, b, c, d, e)]
    got = []
    for i in range(1, 6):
        ans = xt.answers(w, node).get(i)
        got.append(((ans or {}).get("payload") or {}).get("record", {}).get("lines") if ans else None)
    if got != want:
        raw = {i: a_["raw"][:200] for i, a_ in xt.answers(w, node).items() if a_["payload"] is None}
        raise AssertionError(f"the answers hold {got} lines, not {want}; answers with nothing of the tool's: "
                             f"{raw}; {op.node_story(w, node)}")


@when('"{a:Name}" calls "{name:Name}" with the argument x 1 twice, and "{b:Name}" calls it with the argument x 2')
def sized_calls(context, a, name, b):
    w = context.world
    xt.require(w, AREA)
    xt.set_script(w, a, xt.calls_script(a, [(name, {"x": 1}), (name, {"x": 1})]))
    xt.set_script(w, b, xt.calls_script(b, [(name, {"x": 2})]))
    xt.run_programs(w, [a, b])


@then('the unit of each call of "{a:Name}" had 2 processors and {mib:d} MiB of memory, and that of "{b:Name}" 2 '
      'processors and 1,024 MiB')
def units_sized(context, a, mib, b):
    w = context.world
    problems = []
    for node, i, want in ((a, 1, mib), (a, 2, mib), (b, 1, 1024)):
        rec = xt.payload_n(w, node, i).get("record") or {}
        r = xt.resources_of(rec)
        if (r.get("cpus"), r.get("memoryMiB")) != (2, want):
            problems.append(f"the unit of call {i} of {node} holds the resources {rec.get('resources')!r}, not 2 "
                            f"processors and {want} MiB")
    xt.no_problems("the units' resources", problems)


@then('the second call of "{node:Name}" found the state its first left')
def second_found_state(context, node):
    w = context.world
    got = [(xt.payload_n(w, node, i).get("record") or {}).get("lines") for i in (1, 2)]
    if got != [1, 2]:
        raise AssertionError(f"the two calls of {node} found {got} lines in /state/log, not 1 and then 2")


# --- BS-820: state no call opened for 30 days


@given('the started test tool "{name:Name}" declares {mib:d} MiB of state, and its server appends a line to '
       '"/state/log" and answers the file\'s lines as an error')
def keeps_state_always_error(context, name, mib):
    tool(context.world, name, {"state": 1, "error_always": 1}, state_mib=mib)


@when('"{node:Name}" calls "{name:Name}" with the argument x 1, the test clock moves {days:d} days, and a node of a second '
      'job calls it with the argument x 1')
def calls_across_days(context, node, name, days):
    """The second call is made by `node` of a second job, j2, applied once the clock has moved: an
    attempt left running across a month would lose its lease (FS-352), and the state is the
    content's, whatever job calls (FS-784)."""
    from support import clock
    w = context.world
    xt.require(w, AREA)
    xt.set_script(w, node, xt.calls_script(node, [(name, {"x": 1})]))
    xt.run_programs(w, [node])
    clock.advance(w, days * 86400)
    spec = copy.deepcopy(w.node_spec(node))
    spec["program"]["script"] = xt.calls_script(node, [(name, {"x": 1})], first=2)
    w.run_helper("j2", [(node, spec)])
    note(w, caller=node)


def second_answer_holds(context, lines):
    """One wording for each count: an open `{lines}` also matched area 10.12's "the second answer
    holds the first run's key, …" (fixes-16)."""
    w = context.world
    node = started(w)["caller"]
    if lines not in LINES:
        raise AssertionError(f"an answer holds one line or two lines, not {lines}")
    got = (xt.payload_n(w, node, 2).get("record") or {}).get("lines")
    first = (xt.payload_n(w, node, 1).get("record") or {}).get("lines")
    if (first, got) != (1, LINES[lines]):
        raise AssertionError(f"the two answers hold {first} and {got} lines, not 1 and {LINES[lines]}")


for _lines in LINES:
    then(f'the second answer holds {_lines}')(
        lambda context, lines=_lines: second_answer_holds(context, lines))


# --- BS-821: a call in flight when drome stops


@given('the started test tool "{name:Name}" declares {mib:d} MiB of state, and its server writes "/state/log" and '
       'then keeps its task "working"')
def writes_state_and_holds(context, name, mib):
    tool(context.world, name, {"state": 1, "hold_first": 1}, state_mib=mib)


@when('"{node:Name}" calls "{name:Name}", and drome is stopped and started')
def call_in_flight_at_restart(context, node, name):
    import time
    from support.records import Log
    w = context.world
    xt.require(w, AREA)
    w.node_spec(node)["recovery"] = {"transient": {"retries": 1}}
    xt.set_script(w, node, xt.calls_script(node, [(name, {"x": 1})]))
    w.ensure_applied()
    try:
        w.wait_for(f"a unit of {name} running for the call of {node}",
                   lambda: [u for u in w.units() if u.get("role") == "tool" and u.get("state") == "running"],
                   xt.WAIT)
    except AssertionError as e:
        raise AssertionError(f"{e}; {op.node_story(w, node)}") from None
    time.sleep(2.0)   # long enough for the server to have written its state
    w.drome.stop()
    if w.drome.socket.exists():
        w.drome.socket.unlink()
    w._api = None
    w.drome.start()
    w.first_answer = Log(w.first_answer_of(lambda api: api.raw.view(job=w.job_id, show="log")["records"]))
    note(w, caller=node)
    try:
        op.ended(w, [node])
    except AssertionError:
        pass   # the Then steps say what happened
    w.settle()


@then('the call of the next attempt of "{node:Name}" finds "/state/log"')
def next_attempt_finds_state(context, node):
    w = context.world
    attempts = w.log().attempts_of(node)
    if len(attempts) < 2:
        raise AssertionError(f"{node} had {len(attempts)} attempts, so none after the one that failed; "
                             f"{op.node_story(w, node)}")
    lines = (xt.payload_n(w, node, 1).get("record") or {}).get("lines")
    if not lines or lines < 2:
        raise AssertionError(f"the call of the next attempt found {lines} lines in /state/log, not the first "
                             "call's and its own")


# --- BS-822: a started server that does not take the modern revision


@given('the server of the started test tool "{name:Name}" answers every request with the error {code:d}')
def refuses_every_request(context, name, code):
    w = context.world
    the("error", code, -32601)
    tool(w, name, {"refuse": 1})
    xt.state(w)["fails"] = True


# --- BS-767


def schema_case(w, spec, cls):
    xt.require(w, AREA)
    xt.state(w)
    doc = xt.manifest(w, xt.PROBE, spec, cls)
    td.apply(w, doc)


@when('the owner applies a Tool of class "reads" with an endpoint and a server')
def applies_both(context):
    w = context.world
    schema_case(w, dict(xt.endpoint_spec(w), **xt.started_spec({})), "reads")


@when('the owner applies a Tool of class "sandbox" with a server')
def applies_sandbox_server(context):
    w = context.world
    spec = {"server": xt.started_spec({})["server"], "description": xt.DESCRIPTION}
    schema_case(w, spec, "sandbox")


@when('the owner applies a Tool of class "reads" with an endpoint and resources')
def applies_endpoint_resources(context):
    w = context.world
    schema_case(w, dict(xt.endpoint_spec(w), resources={"memoryMiB": 64}), "reads")


@when('the owner applies a Tool of class "reads" with a server whose resources give a run-time limit')
def applies_limit_in_resources(context):
    w = context.world
    xt.require(w, AREA)
    schema_case(w, xt.started_spec({}, resources={"memoryMiB": 64, "maxWaitSeconds": WAIT_S, "maxRunSeconds": 5}),
                "reads")


@then('it is refused as not matching the schema')
def refused_by_schema(context):
    got = td.answer(context.world)
    problems = td.refusal_problems(got, None)
    if not got.get("reasons"):
        problems.append("it gives no reason")
    xt.no_problems(f"the apply answered {json.dumps(got)[:800]}", problems)


# --- BS-819


@given('the started Tool "{t:Name}" declares 1,024 MiB of memory and 1 GPU, and "{e:Name}" is an endpoint Tool')
def t_and_e(context, t, e):
    w = context.world
    xt.require(w, AREA)
    xt.state(w)
    gp.background(w, gp.HOST, 1, gp.KIND, FACTS)
    note(w, gpu=True)
    tool(w, t, {}, {"memoryMiB": 1024, "gpus": 1, "gpuKind": gp.KIND})
    xt.endpoint_tool(w, e, AREA)


FIGURES = {"MiB of memory": "memoryMiB", "processor": "cpus", "processors": "cpus"}


def sized_job(context, node, granted, name, what):
    w = context.world
    xt.require(w, AREA)
    amount, _, unit = what.partition(" ")
    if unit not in FIGURES:
        raise AssertionError(f"a node gives a Tool MiB of memory or processors, not {what!r}")
    spec = xt.program_node(w, node, granted)
    spec["toolResources"] = {name: {FIGURES[unit]: int(amount.replace(",", ""))}}
    w.job_name = w.job_name or "j1"
    w.policy_of(w.job_name)
    rs.max_gpus(w, 1)
    submit_job(w)


@when('a job is applied whose node "{node:Name}", granted "{a:Name}", gives "{name:Name}" {what}')
def job_sized_one(context, node, a, name, what):
    sized_job(context, node, [a], name, what)


@when('a job is applied whose node "{node:Name}", granted "{a:Name}" and "{b:Name}", gives "{name:Name}" {what}')
def job_sized_two(context, node, a, b, name, what):
    sized_job(context, node, [a, b], name, what)


# --- specs-tools-v4, BS-823: the arguments that key /state


@given('the started test tool "{name:Name}" declares {mib:d} MiB of state keyed by the argument "{key:Name}", and '
       'its server appends a line to "/state/log" and answers the file\'s lines as an error')
def keeps_state_keyed(context, name, mib, key):
    tool(context.world, name, {"state": 1, "error_always": 1}, state_mib=mib, state_key=[key])


@when('"{node:Name}" calls "{name:Name}" with the arguments x {x1:d} and y {y1:d}, then x {x2:d} and y {y2:d}, '
      'then x {x3:d} and y {y3:d}')
def three_calls_xy(context, node, name, x1, y1, x2, y2, x3, y3):
    w = context.world
    xt.require(w, AREA)
    calls = [(name, {"x": x, "y": y}) for x, y in ((x1, y1), (x2, y2), (x3, y3))]
    xt.set_script(w, node, xt.calls_script(node, calls))
    xt.run_programs(w, [node])
    note(w, caller=node)


@then('the three answers hold {a}, {b} and {c}')
def three_answers(context, a, b, c):
    w = context.world
    node = started(w)["caller"]
    want = [LINES[x] for x in (a, b, c)]
    got = [(xt.payload_n(w, node, i).get("record") or {}).get("lines") for i in (1, 2, 3)]
    if got != want:
        raise AssertionError(f"the answers hold {got} lines, not {want}; {op.node_story(w, node)}")


# --- specs-tools-v4, BS-826: what a call left in /state


@given('the started test tool "{name:Name}" declares {mib:d} MiB of state, and its server appends {n} bytes to '
       '"/state/log", answering an error at its first run and a result at its second')
def appends_bytes(context, name, mib, n):
    tool(context.world, name, {"state": 1, "state_bytes": int(n.replace(",", "")), "error_first": 1}, state_mib=mib)


@given('the started test tool "{name:Name}" declares {mib:d} MiB of state, and its server writes nothing and answers '
       'an error')
def writes_nothing(context, name, mib):
    tool(context.world, name, {"error_always": 1}, state_mib=mib)


@given('the started test tool "{name:Name}" declares no state, and its server answers a result')
def declares_no_state(context, name):
    tool(context.world, name, {})


def calls_x(context, node, name, x, times):
    w = context.world
    xt.require(w, AREA)
    xt.set_script(w, node, xt.calls_script(node, [(name, {"x": x})] * times))
    xt.run_programs(w, [node])
    note(w, caller=node, called=name)


@when('"{node:Name}" calls "{name:Name}" with the argument x {x:d} twice')
def calls_x_twice(context, node, name, x):
    calls_x(context, node, name, x, 2)


@when('"{node:Name}" calls "{name:Name}" with the argument x {x:d} once')
def calls_x_once(context, node, name, x):
    calls_x(context, node, name, x, 1)


def settlements(w, count):
    """The bodies of the settlements of the node's calls of the Tool, in the calls' order."""
    s = started(w)
    node, name = s["caller"], s["called"]
    log = w.log()
    out = [log.settlements(call)[-1]["body"] for call, _ in xt.calls_of(w, node, name, log) if log.settlements(call)]
    if len(out) != count:
        raise AssertionError(f"the job's log holds {len(out)} settled calls of {name} by {node}, not {count}; "
                             f"{op.node_story(w, node)}")
    return out


@then('the two settlements give "{field:Name}" {a:d} and {b:d}')
def two_settlements_give(context, field, a, b):
    got = [x.get(field, "nothing") for x in settlements(context.world, 2)]
    if got != [a, b]:
        raise AssertionError(f"the two settlements give {field} {got}, not {[a, b]}")


@then('the settlement gives "{field:Name}" {a:d}')
def settlement_gives(context, field, a):
    got = settlements(context.world, 1)[0]
    if got.get(field, "nothing") != a or isinstance(got.get(field), bool):
        raise AssertionError(f"the settlement gives {field} {got.get(field, 'nothing')!r}, not {a}: {got}")


@then('the settlement has no "{field:Name}"')
def settlement_has_no(context, field):
    got = settlements(context.world, 1)[0]
    if field in got:
        raise AssertionError(f"the settlement gives {field} {got[field]!r}: {got}")

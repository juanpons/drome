# SPDX-License-Identifier: Apache-2.0
"""A server drome keeps (BEHAVIOUR-SPECS.md, 11.4; ARCHITECTURE.md, "A server drome keeps (area 11.4)"):
a started Tool whose `server` declares `keep`, started when its version is applied, sent every
call, started again when it ends and when drome starts, left stopped when it keeps ending, and
stopped when the Tool is deleted.

How the scenarios are set up is support/kept_tools.py's docstring. "The Tool is applied" and "the
Tool is refused as not matching the schema" are area 11.1's steps, which read the owner's last
apply; "the call was answered" and BS-909's "the attempt failed … naming "read"" are
steps/plugins_shared.py's, which read the scenario's last call.

- **BS-897's "before either call"** is a start the server's own record puts before the first of
  the two jobs was applied, on this host's wall clock.
- **BS-898's "never answers"** is the started test tool reading every request and answering none.
- **BS-900's "and no more"** reads the journal again after a further 15 seconds, longer than the 10
  within which a server that ended is started again, and finds no unit of the Tool running.
- **BS-902's second row** makes BS-899's two calls, the second once the journal counts a second
  start.
- **BS-907's answers** are the `lines` each call's record gives of `/state/log`, to which the
  server appends at each start alone. "No state on drome's host" is no file under drome's state
  directory holding the scenario's mark, which the server's journal in `/state` held before the
  delete.
- **BS-909's "at its second start"** is the second start the journal counts: the installation's
  own start has no `/state` (FS-896), so the first it counts is the kept server's at the apply.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import ext_tools as xt  # noqa: E402
from support import gpu_probes as gp  # noqa: E402
from support import kept_tools as kt  # noqa: E402
from support import listings as li  # noqa: E402
from support import plugins as pl  # noqa: E402
from support import policies  # noqa: E402
from support import programs  # noqa: E402
from support import registrations as rg  # noqa: E402
from support import resources as rs  # noqa: E402
from support import tool_defs as td  # noqa: E402
from support import types  # noqa: E402,F401

AREA = kt.AREA
FACTS = {"driver": "1.0", "kernel": "6.0", "vendor": "test", "device": "test-gpu"}


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want!r}, not {got!r}")


# --- BS-895, BS-896


@when('the owner applies a started Tool whose server declares "keep"')
def applies_keep(context):
    w = context.world
    kt.setup(w)
    kt.submitted(w, kt.manifest(w, kt.image(w), state_mib=None))


@when('the owner applies a started Tool whose server declares "keep" and a state key')
def applies_keep_state_key(context):
    w = context.world
    kt.setup(w)
    kt.submitted(w, kt.manifest(w, kt.image(w), state_key=["x"]))


@when('the owner applies an endpoint Tool with a server that declares "keep"')
def applies_endpoint_keep(context):
    w = context.world
    s = kt.setup(w)
    spec = kt.endpoint_with_server(pl.kit(w, tools=(kt.CALL,)).endpoint, kt.image(w))
    kt.submitted(w, pl.tool_manifest(w, s["name"], spec))


@when('the owner installs the conforming test tool server by its image and its command, with "keep" and '
      '{mib:d} MiB of state')
def installs_kept(context, mib):
    w = context.world
    s = kt.setup(w)
    img = pl.conforming_image(w)
    s["images"].append(img)
    pl.install(w, pl.OWNER, pl.COMMAND, image=img, command=pl.COMMAND_LINE, keep=True, state_mib=mib, area=AREA)


@then('reading the Tool "{name:Name}" gives a server that declares "keep" and {mib:d} MiB of state')
def reads_keep_and_state(context, name, mib):
    w = context.world
    got = pl.last_install(w)
    if got["refused"]:
        raise AssertionError(f"the installation was refused: {li.text_of(got)[:600]}")
    server = pl.spec_of(pl.read_tool(w, name)).get("server") or {}
    assert server.get("keep") is True and server.get("stateMiB") == mib, (
        f"the Tool {name} reads with the server {server!r}, not one declaring keep and {mib} MiB of state")


# --- BS-897


@given('the owner applied a kept Tool')
def applied_kept(context):
    kt.applied(context.world)


@when('two nodes of two jobs each call it once')
def two_jobs_call(context):
    w = context.world
    s = kt.setup(w)
    s["before calls ms"] = time.time() * 1000
    a = kt.call(w, "a")
    b = kt.call(w, "b")
    for c in (a, b):
        kt.wait_finished(w, c)


@then('its server was started once, before either call, and received both calls on its one standard input')
def started_once_received_both(context):
    w = context.world
    s = kt.state(w)
    starts = pl.journal_starts(w)
    problems = [] if len(starts) == 1 else [f"its journal counts the starts {starts}, not one"]
    records = [kt.record_of(w, kt.the_call(w, x)) for x in ("a", "b")]
    if not all(isinstance(r, dict) for r in records):
        problems.append(f"the calls were answered with the records {records!r}")
    else:
        if {r.get("start") for r in records} != set(starts[:1]):
            problems.append(f"the calls were answered by the starts {[r.get('start') for r in records]}, not "
                            f"both by {starts[:1]}")
        if sorted(r.get("calls") for r in records) != [1, 2]:
            problems.append(f"the server counted the calls {[r.get('calls') for r in records]}, not 1 and 2")
        late = [r.get("startedMs") for r in records if not r.get("startedMs") or r["startedMs"] >= s["before calls ms"]]
        if late:
            problems.append(f"the server started at {late}, not before the first call, made after "
                            f"{s['before calls ms']:.0f}")
    received = pl.journal_requests(w, "tools/call")
    if len(received) != 2 or {x[0] for x in received} != set(starts[:1]):
        problems.append(f"its journal holds the tools/call {received}, not two of its one start")
    pl.no_problems("the kept server", problems)


@then('each result reached its node')
def each_result_reached(context):
    w = context.world
    problems = []
    for x in ("a", "b"):
        problems += [f"{x}: {p}" for p in kt.answered_problems(w, kt.the_call(w, x))]
    pl.no_problems("the two calls", problems)


@then('one unit of the Tool runs after both jobs have finished')
def one_unit_after_jobs(context):
    w = context.world
    s = kt.state(w)
    states = {x: kt.wait_finished(w, kt.the_call(w, x), 30) for x in ("a", "b")}
    units = pl.units_settle(s["images"][-1], 1, kind="kept")
    assert all(states.values()) and len(units) == 1, (
        f"the jobs ended {states}, and the units of the Tool that run are {units}, not one")


# --- BS-898


@when('the owner applies a kept Tool whose image does not exist')
def applies_no_image(context):
    w = context.world
    s = kt.setup(w)
    image = f"docker.io/drome-test/no-such-image:{programs.nonce()}"
    s["images"].append(image)
    kt.submitted(w, kt.manifest(w, image))


@when('the owner applies a kept Tool whose server never answers, with a timeout of {seconds:d} seconds')
def applies_silent(context, seconds):
    w = context.world
    kt.setup(w)
    kt.submitted(w, kt.manifest(w, kt.image(w, {"silent": 1}), timeoutSeconds=seconds))


@then('the Tool is refused "server-not-started", naming its image')
def refused_not_started(context):
    w = context.world
    got = td.answer(w)
    problems = td.refusal_problems(got, "server-not-started")
    image = kt.state(w)["images"][-1]
    if image not in td.refusal_text(got):
        problems.append(f"its reasons do not name the image {image}")
    pl.no_problems(f"the apply answered {td.refusal_text(got)[:800]}", problems)


@then('no version of the Tool is recorded, and no unit of it runs')
def no_version_no_unit(context):
    w = context.world
    s = kt.state(w)
    held = rg.object_or_none(w, "Tool", s["name"], 1)
    units = pl.units_settle(s["images"][-1], 0, 10, kind="kept")
    assert held is None and not units, (
        f"object(Tool, {s['name']}, 1) gives {held!r}, and the units of its image that run are {units}")


# --- BS-899


@given('the owner applied a kept Tool whose server exits with status {status:d} at its first call and answers '
       'every later one')
def applied_exits_first(context, status):
    kt.applied(context.world, {"exit_first": status})


@when('a node calls it, and a node of a second job calls it {seconds:d} seconds later')
def calls_then_later(context, seconds):
    w = context.world
    kt.setup(w)
    kt.call(w, "first")
    time.sleep(seconds)
    kt.call(w, "second")


@then('the first attempt failed with class "{cls:Name}" and the reason "{code:Name}", holding "{what:Name}"')
def first_attempt_failed(context, cls, code, what):
    w = context.world
    pl.no_problems("the first attempt", kt.failure_problems(w, kt.the_call(w, "first"), cls, code, (what,)))


@then('its server was started twice')
def started_twice(context):
    w = context.world
    starts = kt.wait_starts(w, 2)
    assert len(starts) == 2, f"its journal counts the starts {starts}, not two"


@then('the second call was answered')
def second_answered(context):
    w = context.world
    pl.no_problems("the second call", kt.answered_problems(w, kt.the_call(w, "second")))


# --- BS-900, BS-901


@given('the owner applied a kept Tool whose server exits {seconds:d} seconds after every start, and it has '
       'ended {n:d} times')
def applied_keeps_ending(context, seconds, n):
    w = context.world
    kt.applied(w, {"exit_after": seconds})
    kt.left_stopped(w, n)


@given('a kept Tool whose server was left stopped after ending {n:d} times')
def left_stopped(context, n):
    w = context.world
    kt.applied(w, {"exit_after": 2})
    kt.left_stopped(w, n)


@when('a node calls it')
def node_calls(context):
    w = context.world
    kt.setup(w)
    kt.call(w, "only")


@then('the attempt failed with class "{cls:Name}" and the reason "{code:Name}", naming the Tool')
def attempt_failed_naming_tool(context, cls, code):
    w = context.world
    pl.no_problems("the attempt", kt.failure_problems(w, kt.the_call(w, "only"), cls, code, (kt.tool_name(w),)))


@then('its server was started {n:d} times and no more')
def started_n_and_no_more(context, n):
    w = context.world
    s = kt.state(w)
    first = pl.journal_starts(w)
    time.sleep(kt.NO_MORE)
    later = pl.journal_starts(w)
    units = pl.running_units(s["images"][-1], kind="kept")
    assert len(first) == n and len(later) == n and not units, (
        f"its journal counted {len(first)} starts, and {len(later)} after {kt.NO_MORE:.0f} more seconds, not {n}; "
        f"the units of the Tool that run are {units}")


@when('the owner applies a second version whose server stays up, and a node of a new job calls it')
def second_version_and_call(context):
    w = context.world
    s = kt.setup(w)
    doc = kt.manifest(w, kt.image(w, {"stays": "up"}))
    pl.registered(w, doc, AREA)
    s["docs"].append(doc)
    kt.call(w, "new")


# --- BS-902


@given('the owner applied a kept Tool whose server stays up')
def applied_stays_up(context):
    kt.applied(context.world)


@given('the owner applied a kept Tool whose server exited once at its first call and was called again')
def applied_exited_once(context):
    w = context.world
    kt.applied(w, {"exit_first": 3})
    kt.call(w, "first")
    starts = kt.wait_starts(w, 2)
    if len(starts) != 2:
        raise AssertionError(f"the server that exited at its first call was not started again within "
                             f"{kt.RESTART_WAIT:.0f} s: its journal counts the starts {starts}")
    kt.call(w, "second")


@when('the owner reads the Tool')
def owner_reads(context):
    w = context.world
    s = kt.setup(w)
    s["read"] = kt.read_kept(w)


@then('it reads as kept with the state "{state:Name}" and {n:d} starts')
def reads_kept(context, state, n):
    w = context.world
    obj, kept = kt.state(w)["read"]
    problems = kt.kept_problems(kept, state, n)
    pl.no_problems(f"the Tool reads {str(obj)[:600]}", problems)


# --- BS-903


@when('drome is stopped and started, and a node then calls the Tool')
def restarted_then_call(context):
    w = context.world
    kt.setup(w)
    kt.restart(w)
    kt.call(w, "after")


@then('no unit of the Tool ran while drome was stopped')
def none_ran_while_stopped(context):
    ran = kt.state(context.world).get("ran while stopped")
    assert ran == [], f"while drome was stopped the units of the Tool that ran were {ran}"


@then('its server was started twice in all')
def started_twice_in_all(context):
    w = context.world
    starts = kt.wait_starts(w, 2, 5)
    assert len(starts) == 2, f"its journal counts the starts {starts}, not two"


# --- BS-904


@given('a host with one GPU, and a kept Tool declaring one GPU, applied')
def host_gpu_kept(context):
    w = context.world
    kt.setup(w)
    gp.background(w, gp.HOST, 1, gp.KIND, FACTS)
    kt.applied(w, labels=gp.labels_of(gp.PROBES["probe-ok"]),
               resources={"cpus": 1, "memoryMiB": 256, "gpus": 1, "gpuKind": gp.KIND})


@given('the Tool is still kept')
def still_kept(context):
    """A row of BS-904's outline in which nothing is done to the Tool."""
    kt.state(context.world)["deleted"] = False


@given('the owner deleted the Tool')
def owner_deleted(context):
    w = context.world
    kt.setup(w)
    kt.deleted(w)
    kt.state(w)["deleted"] = True


@when('a job runs whose program node declares one GPU with a wait of {seconds:d} seconds')
def gpu_job_runs(context, seconds):
    w = context.world
    s = kt.setup(w)
    spec = gp.first_job(w, "probe-ok")
    spec["resources"] = dict(gp.GIVEN, maxWaitSeconds=seconds)
    w.ensure_applied()
    try:
        if s.get("deleted"):
            w.wait_reports(f"{gp.NODE} reporting its start",
                           lambda reports: [r for r in reports if r.get("report") == gp.START_REPORT], gp.WAIT)
        else:
            rs.wait_waiting(w, w.job_id, gp.NODE)
            rs.advance_after(w, seconds + 1)
            w.wait_for(f"{gp.NODE} blocked",
                       lambda: rs.node_info(w, gp.NODE).get("state") == "blocked", 60)
    except AssertionError:
        pass   # what happened instead is the Then's to say


def started_reports(w):
    return [r for r in w.reports(gp.START_REPORT, node=gp.NODE)]


@then('the node blocked after its wait, with a question naming the GPU')
def blocked_naming_gpu(context):
    """Past its resource wait the node blocks with a question naming the GPU, as area 7.3 has it
    (FS-337, FS-913 as specs-11-v2 reads it); its program never started."""
    w = context.world
    info = rs.node_info(w, gp.NODE)
    qs = rs.open_questions(info)
    waited = rs.waiting(w, w.job_id)
    problems = []
    if info.get("state") != "blocked":
        problems.append(f"{gp.NODE} is {info.get('state')!r}, not blocked")
    if len(qs) != 1:
        problems.append(f"{gp.NODE} has {len(qs)} open questions, {qs}, not one")
    problems += [p for q in qs for p in rs.question_problems(q)]
    if started_reports(w):
        problems.append(f"its program started: {started_reports(w)}")
    if not waited:
        problems.append("its job's log holds no waiting record")
    else:
        problems += rs.waiting_problems(waited[0], 1)
    pl.no_problems(f"the node that wants the GPU the kept Tool holds; it is {str(info)[:500]}", problems)


@then('the node ran with the GPU')
def ran_with_gpu(context):
    w = context.world
    given_ = [(a.get("resources") or {}).get("gpus") for a in w.log().attempts_of(gp.NODE)]
    assert started_reports(w) and any(isinstance(g, list) and len(g) == 1 for g in given_), (
        f"{gp.NODE} reported the starts {started_reports(w)}, and its attempt-started records give the GPUs "
        f"{given_}; it is {str(rs.node_info(w, gp.NODE))[:500]}")


# --- BS-905


@given('the kept Tool "{name:Name}" declares {mib:d} MiB of memory')
def kept_declares_memory(context, name, mib):
    kt.applied(context.world, name=name, resources={"memoryMiB": mib})


@when('a job is declared whose node "{node:Name}", granted "{name:Name}", gives it tool resources of {mib:d} MiB '
      'of memory')
def job_sizes_kept(context, node, name, mib):
    w = context.world
    kt.setup(w)
    spec = xt.program_node(w, node, [name])
    spec["toolResources"] = {name: {"memoryMiB": mib}}
    w.complete_nodes()
    w.submit([w.job_manifest()])


# --- BS-906


@given('version 1 of a kept Tool is named by a job held running, and the owner applied version 2')
def held_job_and_version_2(context):
    w = context.world
    s = kt.setup(w)
    first = kt.applied(w, {"version": 1})
    policies.gate(w)
    for label in ("held-before", "held-after"):
        policies.answer_node(w, label, then=programs.GATE_WAIT)
    held = kt.call(w, "held", wait=False, gates=("held-before", "held-after"))
    w.wait_for("the held job's node polling its gate", lambda: policies.polls(w, "held-before"), kt.WAIT)
    s["applied ms"] = time.time() * 1000
    second = kt.image(w, {"version": 2})
    doc = kt.manifest(w, second)
    pl.registered(w, doc, AREA)
    s["docs"].append(doc)
    s.update(first=first, second=second, held=held)


@when('the held job and a new job each call the Tool, and the held job then finishes')
def held_and_new_call(context):
    w = context.world
    s = kt.setup(w)
    held = s["held"]
    policies.let_go(w, "held-before")
    try:
        kt.wait_reported(w, held)
    except AssertionError:
        pass   # the Then steps say what its call was answered
    new = kt.call(w, "new")
    s["while held"] = (pl.units_settle(s["first"], 1, 10, kind="kept", version=1), pl.units_settle(s["second"], 1, 10, kind="kept", version=2))
    policies.let_go(w, "held-after")
    kt.wait_ended(w, held)
    for c in (held, new):
        kt.wait_finished(w, c)


@then('two units of the Tool ran while the job was held')
def two_units_while_held(context):
    first, second = kt.state(context.world)["while held"]
    assert len(first) == 1 and len(second) == 1, (
        f"while the job was held the units that ran were {first} of version 1's image and {second} of "
        "version 2's, not one of each")


@then("the held job's call reached the server of version 1, and the new job's that of version 2")
def calls_reached_their_versions(context):
    w = context.world
    s = kt.state(w)
    held, new = kt.the_call(w, "held"), kt.the_call(w, "new")
    problems = [f"the held job's call: {p}" for p in kt.answered_problems(w, held)]
    problems += [f"the new job's call: {p}" for p in kt.answered_problems(w, new)]
    if not problems:
        problems = kt.version_problems(kt.record_of(w, held), kt.record_of(w, new), s["applied ms"])
    pl.no_problems("the two calls", problems)


@then('one unit of the Tool, that of version 2, runs once the job has finished')
def one_unit_of_version_2(context):
    w = context.world
    s = kt.state(w)
    finished = kt.wait_finished(w, s["held"], 30)
    first, second = pl.units_settle(s["first"], 0, kind="kept", version=1), pl.units_settle(s["second"], 1, kind="kept", version=2)
    assert finished and not first and len(second) == 1, (
        f"the held job ended {finished!r}; the units that run are {first} of version 1's image and {second} of "
        "version 2's, not the one of version 2 alone")


# --- BS-907


@given('a kept Tool with {mib:d} MiB of state whose server appends a line to "{path:Name}" at each start and '
       'answers the file')
def kept_with_start_log(context, mib, path):
    the("file", path, "/state/log")
    kt.applied(context.world, {"start_log": 1}, state_mib=mib)


@when('it is called, drome is stopped and started, it is called, a second version is applied, it is called, '
      'and the Tool is deleted')
def called_through_its_life(context):
    w = context.world
    s = kt.setup(w)
    kt.wait_finished(w, kt.call(w, "one"))
    kt.restart(w)
    kt.wait_finished(w, kt.call(w, "two"))
    doc = kt.manifest(w, kt.image(w, {"start_log": 1, "version": 2}))
    pl.registered(w, doc, AREA)
    s["docs"].append(doc)
    kt.wait_finished(w, kt.call(w, "three"))
    s["state before"] = pl.state_left(w)
    kt.delete(w)


@then('the answers hold one line, two lines and three lines')
def answers_hold_lines(context):
    w = context.world
    records = [kt.record_of(w, kt.the_call(w, x)) for x in ("one", "two", "three")]
    pl.no_problems("the three calls", kt.lines_problems(records, (1, 2, 3)))


@then("no state of the Tool is on drome's host after the delete")
def no_state_after_delete(context):
    w = context.world
    s = kt.state(w)
    got = s["delete"]
    left = pl.state_left(w)
    problems = []
    if got["refused"]:
        problems.append(f"the delete was refused: {li.text_of(got)[:400]}")
    if not s["state before"]:
        problems.append("before the delete no file under drome's state directory held what the server wrote "
                        "to its /state, so its removal cannot be seen")
    if left:
        problems.append(f"after the delete these files still hold it: {left[:5]}")
    pl.no_problems("the Tool's state", problems)


# --- BS-908


@given('the owner applied a kept Tool that no job names')
def applied_unnamed(context):
    kt.applied(context.world)


@when('the owner deletes the Tool')
def owner_deletes(context):
    w = context.world
    s = kt.setup(w)
    kt.delete(w)
    s["units at the answer"] = pl.running_units(s["images"][-1], kind="kept")


@then('the delete is answered, and no unit of the Tool runs')
def delete_answered_no_unit(context):
    w = context.world
    s = kt.state(w)
    got = s["delete"]
    assert not got["refused"] and not s["units at the answer"], (
        f"the delete answered {li.text_of(got)[:400]}, and when it did the units of the Tool that ran were "
        f"{s['units at the answer']}")


# --- BS-909


@given('the owner installed a test tool by its image with "keep", and the image was then replaced under the '
       'same name by one listing another description for "{call:Name}"')
def installed_kept_then_replaced(context, call):
    w = context.world
    s = kt.setup(w)
    name = kt.own_image_name(w)
    pl.kit_image(w, name=name)
    s["images"].append(name)
    answer = pl.installed(w, surface=pl.API, image=name, command=pl.COMMAND_LINE, keep=True,
                          state_mib=kt.STATE_MIB, area=AREA)
    s["name"] = answer.get("tool") or pl.KIT
    changed = [pl.entry(t, f"Another description of {t}, {programs.nonce()}.") if t == call else pl.entry(t)
               for t in ("read", "write", "other")]
    pl.kit_image(w, tools=changed, name=name)


@when('drome is stopped and started, and a node calls "{call:Name}" of it')
def restarted_then_calls(context, call):
    w = context.world
    kt.setup(w)
    kt.restart(w)
    kt.call(w, "after", call_name=call)


@then('its server received one "tools/list" at its second start and no "tools/call"')
def one_list_at_second_start(context):
    w = context.world
    starts = kt.wait_starts(w, 2, 5)
    problems = [] if len(starts) >= 2 else [f"its journal counts the starts {starts}, not two"]
    if len(starts) >= 2:
        lists = pl.journal_requests(w, "tools/list", starts[1])
        if len(lists) != 1:
            problems.append(f"at its second start it received {len(lists)} tools/list")
    calls = pl.journal_requests(w, "tools/call")
    if calls:
        problems.append(f"it received the tools/call {calls}")
    pl.no_problems(f"the kept server; its journal holds {pl.journal(w)[:12]}", problems)


@then('reading the Tool gives it as changed, naming "{call:Name}"')
def reads_changed(context, call):
    w = context.world
    obj = pl.read_tool(w, kt.tool_name(w))
    changed = obj.get("changed") if isinstance(obj.get("changed"), dict) else pl.spec_of(obj).get("changed")
    assert isinstance(changed, dict) and call in (changed.get("calls") or []) and changed.get("at"), (
        f"the Tool reads with changed {changed!r}, not a time and the call {call}: {str(obj)[:600]}")

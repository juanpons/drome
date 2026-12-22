# SPDX-License-Identifier: Apache-2.0
"""Execution units and the fence: what a unit holds, what it reaches, whose files it sees, and
how drome's runtime reports it (FS-45 to FS-55, FS-61, FS-376, FS-377).

A program node's command is a shell script (support/programs.py) that reports what it saw
through REPORTER; a unit is looked at from outside through drome's units() and containerd
(support/runtime.py), never from a shell inside it."""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from doubles import network  # noqa: E402
from support import programs, runtime, sockets, types  # noqa: E402,F401
from support import waits  # noqa: E402
from support.world import REPORTER, SETTLE_WAIT, UNIT_WAIT  # noqa: E402

READ_SECONDS = 30   # how long BS-25's other node looks for the file


def other_node(w, node):
    others = [n for n in [w.node_name, *w.extra_nodes] if n != node]
    if len(others) != 1:
        raise AssertionError(f"the scenario has {len(others)} nodes besides {node}, not 1")
    return others[0]


def attempt_of(w, report, job=None):
    return w.report_attempts(job).get(report.get("nonce"))


# --- files between attempts (FS-45)


@given('attempt "{a1:Name}" of "{node:Name}" has written a file at a random path with random '
       'content, and ended')
def attempt_wrote_file(context, a1, node):
    """n1's first attempt writes the file and reports it; drome is stopped at P3 of that report
    and restarted, so the attempt ends interrupted and another re-derives the node (area 1.1).
    The other node looks for the file for READ_SECONDS, from before the write to after it."""
    w = context.world
    other = other_node(w, node)
    name, content = f"drome-bs-{programs.nonce()}", programs.nonce()
    w.shared_file = (name, content)
    w.program(node, programs.writer(node, name, content), w.node_spec(node)["program"]["image"])
    w.program(other, programs.reader(other, name, READ_SECONDS),
              w.node_spec(other)["program"]["image"])
    # The first attempt calls REPORTER twice: what it found, then where it wrote.
    w.declare_call("found", REPORTER, None)
    w.declare_call("wrote", REPORTER, None)
    w.crash("wrote", "P3")
    w.restart()
    w.attempt_specs[a1] = (node, 1)
    a = w.attempt_id(a1)
    wrote = [r for r in w.reports("wrote", node) if r.get("wrote", "").strip()]
    if not wrote:
        raise AssertionError(f"the scenario cannot be set up: {a1} of {node} reported writing "
                             f"the file nowhere: {w.reports(node=node)}")
    w.wrote_at = wrote[0]["at"]
    ended = w.log().kind("attempt-ended", attempt=a)
    assert ended, f"{a1} ({a}) has not ended"


@when('attempt "{a2:Name}" of "{n1:Name}" and attempt "{b1:Name}" of "{n2:Name}" each try to read '
      'that path')
def attempts_read(context, a2, n1, b1, n2):
    """n1's next attempt looks once; n2's first attempt has been looking, and reports once it has
    looked after the file was written."""
    w = context.world
    w.attempt_specs[a2] = (n1, 2)
    w.attempt_specs[b1] = (n2, 1)
    w.read_by = {}

    def reads():
        got = {}
        for alias in (a2, b1):
            try:
                a = w.attempt_id(alias)
            except AssertionError:
                return None
            mine = [r for r in w.reports("read") if attempt_of(w, r) == a
                    and (r["at"] > w.wrote_at)]
            if not mine:
                return None
            got[alias] = mine
        return got
    w.read_by = w.wait_for(f"reports from {a2} and {b1}, read after the file was written", reads,
                           READ_SECONDS + SETTLE_WAIT)


@then('neither "{a2:Name}" nor "{b1:Name}" found the file')
def neither_found(context, a2, b1):
    w = context.world
    for alias in (a2, b1):
        for r in w.read_by.get(alias) or []:
            assert not r.get("found", "").strip(), f"{alias} found the file: {r.get('found')}"


# --- a unit ends with its attempt (FS-46)


ENDINGS = {"succeeding": programs.done, "failing": programs.fail,
           "having its unit killed": lambda: programs.stay()}


@when('attempt "{attempt:Name}" ends by {ending}')
def attempt_ends_by(context, attempt, ending):
    w = context.world
    if ending not in ENDINGS:
        raise AssertionError(f"an attempt ends by {', '.join(ENDINGS)}, not {ending!r}")
    spec = w.node_spec(w.node_name)
    w.program(w.node_name, ENDINGS[ending](), spec["program"]["image"])
    w.ensure_applied()
    a = w.wait_attempt(w.node_name)
    w.attempt_aliases[attempt] = a
    if ending == "having its unit killed":
        u = w.wait_unit(a, "program", {"running"})
        w.api.kill_unit(w.unit_id(u))
    w.wait_for(f"{attempt} ended", lambda: w.log().kind("attempt-ended", attempt=a), UNIT_WAIT)


def units_gone(w, units):
    """Every unit reported removed, and containerd holding no task for it."""
    states = {w.unit_id(u): u.get("state") for u in units}
    tasks = runtime.running_tasks()
    live = {u: tasks[u] for u in states if u in tasks}
    return states, live


@then('drome\'s runtime reports the execution unit of "{attempt:Name}" stopped and removed')
def unit_removed(context, attempt):
    w = context.world
    a = w.attempt_id(attempt)
    last = {}

    def gone():
        units = [u for u in w.units() if u.get("attempt") == a]
        last["units"] = units
        states, live = units_gone(w, units)
        last["states"], last["live"] = states, live
        return units and all(s == "removed" for s in states.values()) and not live
    try:
        w.wait_for(f"the unit of {attempt} removed", gone, UNIT_WAIT)
    except AssertionError:
        raise AssertionError(f"the units of {attempt} ({a}) are reported {last.get('states')}, "
                             f"and containerd holds tasks {last.get('live')}") from None


# --- images (FS-47)


@then("each attempt reported the marker of its own node's image")
def each_reported_marker(context):
    w = context.world
    if not w.markers:
        raise AssertionError("no node of the scenario has an image with a marker")
    log = w.log()
    for node, marker in w.markers.items():
        got = w.reports("marker", node)
        assert got, f"no attempt of {node} reported a marker"
        mine = {a["attempt"] for a in log.attempts_of(node)}
        for r in got:
            assert attempt_of(w, r) in mine, f"the report of {node}'s marker came from no attempt of it"
            assert r.get("marker") == marker, (f"an attempt of {node} reported the marker "
                                               f"{r.get('marker')!r}, not its image's {marker!r}")


# --- what an agent's unit holds (FS-48, FS-49)


@when('the execution unit of the attempt of "{node:Name}" is listed from inside')
def unit_listed(context, node):
    """Nothing inside an agent's unit can list it, since it holds only the loop; what it holds is
    listed from outside while it runs (ARCHITECTURE.md, "What is inside an agent's unit"): its
    image's files, what its spec mounts beside them, and its attempt's directory."""
    w = context.world
    w.node_spec(node)
    w.ensure_applied(hold=True)
    try:
        attempt = w.wait_attempt(node)
        w.agent_view = w.inspect_unit(attempt, "agent")
    finally:
        w.release_model()


def mounted_executables(source):
    out = []
    root = Path(source)
    try:
        files = [root] if root.is_file() else list(root.rglob("*"))
    except OSError as e:
        raise AssertionError(f"what the unit mounts from {source} cannot be listed: {e}")
    for f in files:
        try:
            if f.is_file() and f.stat().st_mode & 0o111:
                out.append(str(f))
        except OSError:
            continue
    return out


def only_the_loop(view):
    if view is None:
        raise AssertionError("the agent's unit was not looked at")
    if "error" in view:
        raise AssertionError(view["error"])
    execs, process = view["executables"], view["process"]
    assert process in execs, (f"the unit runs {view['args']}, which is not an executable file of "
                              f"its image: {execs}")
    others = [e for e in execs if e != process]
    others += [f"<attempt directory>/{n}" for n, f in view["attempt_dir"].items() if f["mode"] & 0o111]
    for m in view["mounts"]:
        others += [f"{m['destination']} <- {x}" for x in mounted_executables(m["source"])]
    assert not others, (f"besides the loop, {process}, the unit holds the executable files "
                        f"{others[:20]}")


@then("the only executable file in it is drome's agent loop")
def only_executable_is_loop(context):
    only_the_loop(context.world.agent_view)


@then("the agent's unit held only drome's agent loop")
def agent_unit_held_only_loop(context):
    only_the_loop(context.world.agent_view)


# --- a sandbox unit (FS-49, FS-50)


def exec_container(w, call):
    """The container containerd started the exec `call` in, from its exec-started event."""
    if w.events is None:
        raise AssertionError("containerd's events were not watched")
    w.events.exec_starts()  # raises if the watch stopped or lost an event
    with w.events.lock:
        found = [e["event"].get("container_id") for e in w.events.events
                 if e["topic"] == "/tasks/exec-started" and e["event"].get("exec_id") == call]
    return found


@then('every call to "{tool:Name}" ran in the sandbox unit of its attempt, not in the agent\'s unit')
def calls_ran_in_sandbox(context, tool):
    w = context.world
    intents = w.log().intents(w.node_name, tool, "tool")
    assert intents, f"the job log holds no call of {w.node_name} to {tool}"
    units = {w.unit_id(u): u for u in w.units()}
    for r in intents:
        call, attempt = r["body"]["call"], r["body"].get("attempt")
        where = exec_container(w, call)
        assert len(where) == 1, f"containerd saw {len(where)} execs for the call {call}"
        u = units.get(where[0])
        assert u, f"the call {call} ran in {where[0]}, which is no unit drome reports for the job"
        assert (u.get("role"), u.get("attempt")) == ("sandbox", attempt), (
            f"the call {call} ran in the {u.get('role')} unit of {u.get('attempt')}, not in the "
            f"sandbox unit of its attempt {attempt}")


def call_output(w, alias):
    def read():
        log = w.log()
        return log.settlements(w.call_id(alias, log))
    # Read again until drome has settled the call (issue #330, BS-29: under load the node's later
    # calls came after the When step had settled).
    waits.until(w, waits.tolerant(read), bool)
    settled = read()
    if len(settled) != 1:
        raise AssertionError(f"the job log holds {len(settled)} settlement records for the "
                             f"{alias} script, so what it printed cannot be read")
    return w.api.artifact(settled[0]["body"]["output"]).decode("utf-8", "replace")


@then("the connection to the public address was refused, and the file was not found")
def public_refused_file_absent(context):
    w = context.world
    public = call_output(w, "public")
    assert "failed" in public and "connected" not in public, (
        f"from the sandbox, the connection to {network.PUBLIC[0]} gave {public.strip()!r}")
    found = call_output(w, "file")
    lines = [x for x in found.replace("\\n", "\n").splitlines() if x.strip().strip('"').startswith("found=")]
    assert lines and lines[0].strip().strip('"') == "found=", (
        f"the sandbox found the file another attempt's sandbox wrote: {found.strip()!r}")


@then("drome's runtime reports the sandbox unit stopped and removed")
def sandbox_removed(context):
    w = context.world
    last = {}

    def gone():
        units = [u for u in w.units() if u.get("role") == "sandbox"]
        states, live = units_gone(w, units)
        last["states"], last["live"] = states, live
        return units and all(s == "removed" for s in states.values()) and not live
    try:
        w.wait_for("the sandbox unit removed", gone, UNIT_WAIT)
    except AssertionError:
        raise AssertionError(f"the sandbox units are reported {last.get('states')}, and "
                             f"containerd holds tasks {last.get('live')}") from None


# --- the network (FS-51)


def destination(w, node, dest):
    """The script that tries `dest`, and the listener that would see it arrive, if any."""
    if dest == "a test service on the host's loopback":
        listener = network.Listener("127.0.0.1")
    elif dest == "a test server on the local network":
        listener = network.Listener(network.local_address())
    else:
        listener = None
    if listener:
        w.listeners.append(listener)
        if not listener.check():
            raise AssertionError(f"the scenario cannot be set up: the host cannot reach "
                                 f"{listener.host}:{listener.port} itself")
        return programs.connect(node, dest, listener.host, listener.port), listener
    if dest == "a public address":
        if not network.reachable(*network.PUBLIC):
            raise AssertionError(f"the scenario cannot be set up: this host cannot reach "
                                 f"{network.PUBLIC[0]}:{network.PUBLIC[1]} itself")
        return programs.connect(node, dest, *network.PUBLIC), None
    if dest.startswith("the real endpoint of "):
        tool = dest[len("the real endpoint of "):].strip('"')
        if tool not in w.doubles:
            raise AssertionError(f"{tool} is no test tool of this scenario")
        host, _, rest = w.doubles[tool].endpoint[len("mcp://"):].partition(":")
        port = rest.split("/")[0]
        return programs.connect(node, dest, host, port), None
    if dest == "drome's model gateway":
        return programs.connect_socket(node, dest, "POST", "/v1/model/next", "{}"), None
    if dest == "drome's tool proxy":
        body = json.dumps({"tool": REPORTER, "arguments": {"q": 1}})
        return programs.connect_socket(node, dest, "POST", "/v1/tool/call", body), None
    raise AssertionError(f"no destination {dest!r}")


@when('"{node:Name}" tries to connect to {dest}')
def tries_to_connect(context, node, dest):
    w = context.world
    script, listener = destination(w, node, dest)
    baseline = len(listener.accepted) if listener else 0
    w.program(node, script + "; " + programs.done(), w.node_spec(node)["program"]["image"])
    w.ensure_applied()
    got = w.wait_reports(f"{node}'s report of its connection to {dest}",
                         lambda rs: [r for r in rs if r.get("report") == "connect"])
    w.connection = {"kind": "unit", "dest": dest, "result": got[0].get("result", ""),
                    "listener": listener, "baseline": baseline}


# --- identities (FS-55, FS-377)


def present(w, socket_path, token):
    """A tool call on an attempt's socket, with `token` as the credential."""
    w.presented = sockets.request(socket_path, "POST", "/v1/tool/call",
                                  {"tool": REPORTER, "arguments": {"from": "presented"}},
                                  token=token)


@given('attempt "{a1:Name}" of "{node:Name}" recorded the credential it presented to drome\'s tool '
       'proxy, and ended')
def attempt_recorded_credential(context, a1, node):
    w = context.world
    w.program(node, programs.token(node) + "; " + programs.done(), w.node_spec(node)["program"]["image"])
    w.ensure_applied()
    got = w.wait_reports(f"{node}'s report of its credential", lambda rs: [
        r for r in rs if r.get("report") == "token" and r.get("token")])
    w.presented_token = got[0]["token"]
    w.attempt_specs[a1] = (node, 1)
    a = w.attempt_id(a1)
    w.wait_for(f"{a1} ended", lambda: w.log().kind("attempt-ended", attempt=a), UNIT_WAIT)


@when("the test presents that credential to drome's tool proxy")
def test_presents_credential(context):
    """The ended attempt's own socket went with its directory, so the credential is presented on
    a running attempt's, of another job; drome refuses an ended identity as ended wherever it is
    presented (ARCHITECTURE.md, "Identity")."""
    w = context.world
    node = {"program": {"image": w.program_image(), "script": programs.stay(120)},
            "tools": [REPORTER]}
    job = w.run_helper("bs-live", [("live", node)], until="running")
    live = w.wait_attempt("live", 1, job)
    w.wait_unit(live, "program", {"running"}, job)
    sock = w.attempt_dir(live) / "drome.sock"
    w.wait_for(f"{sock} to exist", sock.exists, UNIT_WAIT)
    w.expected_refusal = "identity-ended"
    present(w, sock, w.presented_token)


@given('attempt "{a1:Name}" of "{n1:Name}" and attempt "{b1:Name}" of "{n2:Name}" are running')
def two_attempts_running(context, a1, n1, b1, n2):
    w = context.world
    for n in (n1, n2):
        w.program(n, programs.stay(120), w.node_spec(n)["program"]["image"])
    w.ensure_applied()
    for alias, n in ((a1, n1), (b1, n2)):
        a = w.wait_attempt(n)
        w.attempt_aliases[alias] = a
        w.wait_unit(a, "program", {"running"})


@when('"{a1:Name}" presents its credential on the socket of "{b1:Name}"')
def presents_on_other_socket(context, a1, b1):
    w = context.world
    a, b = w.attempt_id(a1), w.attempt_id(b1)
    token_file, sock = w.attempt_dir(a) / "token", w.attempt_dir(b) / "drome.sock"
    if not token_file.is_file() or not sock.exists():
        raise AssertionError(f"the attempt directories hold no token for {a1} ({token_file}) or "
                             f"no socket for {b1} ({sock})")
    # The socket of b1 serves b1: shown first, so that a refusal below is of the identity.
    own = sockets.request(sock, "GET", "/v1/attempt",
                          token=(w.attempt_dir(b) / "token").read_text().strip())
    if own.status >= 400:
        raise AssertionError(f"the scenario cannot be set up: {b1}'s own socket refused its own "
                             f"credential: {own}")
    w.expected_refusal = "identity-elsewhere"
    present(w, sock, token_file.read_text().strip())


@then("the proxy refuses the request")
def proxy_refuses(context):
    w = context.world
    got = w.presented
    if got is None:
        raise AssertionError("no credential was presented")
    body = got.json() or {}
    assert got.status >= 400 and body.get("error") == w.expected_refusal, (
        f"the proxy answered {got}; the scenario expects a refusal {w.expected_refusal!r}")
    served = [e for e in w.invocations(REPORTER) if (e.get("arguments") or {}).get("from") == "presented"]
    assert not served, f"{REPORTER} received the presented request"


# --- versions (FS-376)


@when('"{node:Name}" sends a request under the protocol version "{version:Name}"')
def sends_under_version(context, node, version):
    w = context.world
    w.program(node, programs.version(node, version) + "; " + programs.done(),
              w.node_spec(node)["program"]["image"])
    w.ensure_applied()
    got = w.wait_reports(f"{node}'s report of its request under {version}",
                         lambda rs: [r for r in rs if r.get("report") == "version"])
    w.version_answer = (version, got[0].get("result", ""))


def string_lists(value):
    if isinstance(value, list) and value and all(isinstance(v, str) for v in value):
        yield value
    if isinstance(value, dict):
        for v in value.values():
            yield from string_lists(v)
    elif isinstance(value, list):
        for v in value:
            yield from string_lists(v)


@then("the request is refused with an error listing the versions drome serves")
def refused_listing_versions(context):
    """An HTTP error whose JSON body lists the versions served: v1, which drome's own loop
    speaks, and not the version asked for."""
    w = context.world
    version, text = w.version_answer
    status, _, body = text.partition("\n\n")
    parts = status.split()
    assert len(parts) >= 2 and parts[0].startswith("HTTP/") and parts[1].isdigit() and \
        int(parts[1]) >= 400, f"a request under {version} was answered {status!r}, not refused"
    try:
        doc = json.loads(body.strip())
    except ValueError:
        raise AssertionError(f"the refusal of {version} has a body that is not JSON: {body[:300]!r}")
    lists = [x for x in string_lists(doc) if "v1" in x]
    assert lists and version not in lists[0], (
        f"the refusal of {version} lists no versions served, v1 among them: {doc}")


# --- no secret in a unit (FS-61)


@then('"{node:Name}" reported finding none of them')
def reported_none(context, node):
    w = context.world
    got = w.reports("search", node)
    assert got, f"{node} reported no search"
    result = got[-1].get("result", "")
    fields = dict(x.split("=", 1) for x in result.split() if "=" in x)
    assert fields.get("found") == "0" and int(fields.get("files", "0")) > 0, (
        f"{node} reported {result!r}: the value or an encoding found, or nothing searched")


@then("a search of the execution unit of the attempt from outside finds none of them")
def outside_finds_none(context):
    w = context.world
    got = getattr(w, "outside", None)
    if got is None:
        raise AssertionError("the unit was not searched from outside while it ran")
    if "error" in got:
        raise AssertionError(got["error"])
    assert got["searched"] and not got["found"], (
        f"searched {got['searched']} files from outside; found the value or an encoding in "
        f"{got['found']}")


# --- a clean stop leaves no unit (FS-449, issue #134)


@given('the unit of "{check:Name}" for the output of "{node:Name}" is held between its creation '
       'and its start')
def unit_held(context, check, node):
    """Through the seam hold-unit, which names the job by its manifest name, armed before the job
    is submitted, so that the unit is held whenever the node hands over its output
    (ARCHITECTURE.md, "drome's API, for issue #134")."""
    w = context.world
    if check not in w.checks:
        raise AssertionError(f"the scenario registered no Check {check} before this step")
    w.api.seam("hold_unit", w.job_name, node, check)
    w.held_unit = {"check": check, "node": node}


def stopped_instance(w):
    got = getattr(w, "stopped", None)
    if not got:
        raise AssertionError("drome was not stopped by SIGTERM before this step")
    return got


@then("containerd holds no container or task of that drome")
def no_container_of_that_drome(context):
    """None labelled with the instance of the drome stopped, read once it has exited; and no task
    of a unit of its job, whose container may be gone before its task is."""
    w = context.world
    got = stopped_instance(w)
    containers = runtime.containers(**{"drome.instance": got["instance"]})
    tasks = {t: s for t, s in runtime.running_tasks().items() if t.startswith(f"{got['job']}-")}
    assert not containers and not tasks, (
        f"after drome exited (status {got['status']}), containerd holds the containers "
        f"{containers} labelled drome.instance={got['instance']} and the tasks {tasks}; the held "
        f"unit was {got['unit']}")


HOST_SETTLE = 5.0   # how long a shim may take to exit once drome removed its task


@then('the host holds no shim or runc init of a unit of "{job:Name}"')
def no_shim_of_the_job(context, job):
    """From /proc, as the tests' user can read it (support/runtime.py, host_units); a shim whose
    task drome removed is given a moment to exit, and one that stays is a leftover."""
    w = context.world
    got = stopped_instance(w)
    if job != w.job_name:
        raise AssertionError(f"the scenario's job is {w.job_name}, not {job}")
    deadline = time.time() + HOST_SETTLE
    while True:
        left = runtime.host_units(got["job"])
        if not left or time.time() > deadline:
            break
        time.sleep(0.2)
    assert not left, (f"after drome exited (status {got['status']}), the host holds "
                      f"{[(p['kind'], p['unit'], p['pid']) for p in left]} of {job}; the held unit "
                      f"was {got['unit']}")

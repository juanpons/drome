# SPDX-License-Identifier: Apache-2.0
"""The tool specification, and its check (BEHAVIOUR-SPECS.md, 10.7; ARCHITECTURE.md, "The tool
specification and its check"; specs/TOOLS.md).

- **"drome tool spec" and "drome tool check" are run** as the tested binary's subcommands, with
  the scenario's own `drome serve` stopped first: the check needs no drome serving. Other
  scenarios' dromes may run on the host beside it; the command is given no socket.
- **The conforming test tool server** is doubles/toolserver.py as it starts, which since fixes-16
  also answers the revision before, opened with `initialize` (T-14); **"breaking" a rule**
  is its switch for that rule (control `break`). T-13's is the started test tool's image whose
  server writes a log line to its standard output (doubles/mcptool.c, `stdout_log`), which the
  check starts itself: `drome tool check --image <image> … -- /bin/mcptool`.
- **"With the call slow and the artifact argument doc"** is `--call slow <file> --artifact doc`,
  the file holding `{"x": 1}`, written as TOOLS.md's own example orders the options.
- **The check's two `PUT`s** are told apart by the server's record: one whose body's SHA-256 is
  its address, and one whose is not, which the conforming server answered 400 and did not store.
- **"Two of one idempotency key"** are the two calls that declare tasks; the one more carries a
  new key of its own (ARCHITECTURE).
- **"One more that declared no tasks"** is the one `tools/call` the server recorded whose
  capabilities hold no tasks extension, on which the check judges T-5 and T-7.
- **A rule's line** is `T-<n> pass`, `T-<n> fail …` or `T-<n> skipped …` on standard output.
- **From area 11.2** (BEHAVIOUR-SPECS.md, 11.2; TOOLS.md, T-15 and T-16) the same server serves a
  template and a skill, which the check reads with no call: "with its resources switched off" is
  its control `resources`, and breaking T-15 or T-16 is one switch for each way BS-882's table
  names (WAYS). "Naming the template" is a line that holds `template` or `tool.yaml`. The rules
  T-1 to T-14 are judged as before: area 10.7's wordings name them, and no other.
- **BS-947's image** (FS-954) is the started test tool's, which speaks both revisions (mcptool.c's
  `older`, T-14) and brings area 11.2's template and skill, so that no rule fails, imported under a
  name of the scenario's own into a containerd namespace of its own (support/namespaces.py), which
  is removed when the scenario ends. "Each rule" is T-1 to T-16, all the check judges (TOOLS.md,
  T-17). "Nothing of its own" is no container, task, snapshot or lease that was not there before
  the check. "Naming the image and "drome"" is read of its standard error, without the `drome:`
  its messages begin with: the image's name and the namespace's hold no "drome".
- **"it exits 2, naming "--namespace""** is area 10.8's wording (steps/academia_tools.py), which
  reads the command a scenario kept: the endpoint's check keeps its own there.
- **BS-948's and BS-949's checks** (area 10.1) are run on the same conforming server, which checks
  `Mcp-Name` (support/mcp_names.py); `T-<n> pass` is the one line the check writes for that rule.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from doubles import images  # noqa: E402
from support import academia_tools as at  # noqa: E402
from support import ext_tools as xt  # noqa: E402
from support import mcp_names as mn  # noqa: E402
from support import namespaces  # noqa: E402
from support import plugins as pl  # noqa: E402
from support import types  # noqa: E402,F401
from support.process import ROOT  # noqa: E402

AREA = "10.7"
JUDGED = [f"T-{n}" for n in range(1, 17)]   # every rule the check judges (BS-947)
RULES = [f"T-{n}" for n in range(1, 15)]   # T-14, the revision before, since fixes-16
LONG = [f"T-{n}" for n in range(5, 13)]   # the rules that need a call (FS-801)
LINE = re.compile(r"^(T-\d+)\s+(pass|fail|skipped)\b(.*)$")
TIMEOUT = 300      # the switch T-6 holds a call 60 seconds, and a cancelled run is given 30
BRINGS = "11.2"
# BS-882: what a test tool breaking T-15 or T-16 serves, and the switch of doubles/toolserver.py for it.
WAYS = {
    "serves a template that is not YAML": "T-15:not-yaml",
    'serves a template with no "calls"': "T-15:no-calls",
    'serves a template that names an "endpoint"': "T-15:endpoint",
    'serves a template that names a "credential"': "T-15:credential",
    'serves a template whose call "write", of class "acts", names no compensation': "T-15:no-compensation",
    'serves a template listing the call "absent", which it does not list as a tool': "T-15:absent",
    "serves a skill \"probe-kit\" whose frontmatter's name is \"other\"": "T-16:name",
    'serves a skill "probe-kit" with no frontmatter': "T-16:no-frontmatter",
}


def way_of(rule, breaks):
    """The switch for BS-882's row: the rule broken in the way the row says."""
    switch = WAYS.get(breaks)
    if switch is None or not switch.startswith(f"{rule}:"):
        raise AssertionError(f"the test tool server has no switch for {rule} that {breaks!r}: {sorted(WAYS)}")
    return switch


def state(w):
    return xt.state(w).setdefault("check", {})


def run(w, args, binary=False):
    """`drome <args>` with no drome of the scenario's serving; what it wrote and how it exited."""
    xt.require(w, AREA)
    bin_ = str(w.drome.bin)
    w.drome.stop()
    try:
        r = subprocess.run([bin_, *args], capture_output=True, timeout=TIMEOUT, cwd=str(w.tmp))
    except subprocess.TimeoutExpired:
        raise AssertionError(f"`drome {' '.join(args)}` did not end within {TIMEOUT} s") from None
    out = r.stdout if binary else r.stdout.decode("utf-8", "replace")
    got = {"args": args, "status": r.returncode, "out": out, "err": r.stderr.decode("utf-8", "replace")}
    if not binary:
        got["rules"] = {}
        for line in out.splitlines():
            m = LINE.match(line.strip())
            if m:
                got["rules"].setdefault(m.group(1), []).append((m.group(2), m.group(3).strip()))
    state(w)["run"] = got
    return got


def last(w):
    got = state(w).get("run")
    if got is None:
        raise AssertionError("the scenario ran no drome tool command")
    return got


def said(got):
    out = got["out"] if isinstance(got["out"], str) else repr(got["out"][:300])
    return (f"`drome {' '.join(got['args'])}` exited {got['status']} and wrote {out[-900:]!r} "
            f"({got['err'].strip()[-300:]!r})")


def call_options(w):
    args = w.tmp / "check-args.json"
    args.write_text(json.dumps({"x": 1}), encoding="utf-8")
    return ["--call", xt.SLOW, str(args), "--artifact", "doc"]


def check_endpoint(w, extra=()):
    server = xt.server(w)
    return run(w, ["tool", "check", server.endpoint, *extra])


# --- BS-781


@when('"drome tool spec" is run')
def spec_run(context):
    run(context.world, ["tool", "spec"], binary=True)


@then('its output is byte for byte "specs/TOOLS.md" of the tag the build was made from, and it exits 0')
def spec_is_the_file(context):
    got = last(context.world)
    want = (ROOT / "specs" / "TOOLS.md").read_bytes()
    problems = [] if got["status"] == 0 else [f"it exited {got['status']}: {got['err'].strip()[-300:]!r}"]
    if got["out"] != want:
        problems.append(f"it wrote {len(got['out'])} bytes, not the {len(want)} of specs/TOOLS.md")
    xt.no_problems("drome tool spec", problems)


# --- BS-782 and BS-783


@when('"drome tool check" is run on the conforming test tool server')
def check_conforming(context):
    w = context.world
    xt.require(w, AREA)
    check_endpoint(w)


@when('"drome tool check" is run on a test tool server whose tool "{tool:Name}" has no description')
def check_no_description(context, tool):
    w = context.world
    xt.require(w, AREA)
    xt.server(w).control("break", {"rule": "T-4d"})
    check_endpoint(w)


@when('"drome tool check" is run on the conforming test tool server with no call')
def check_no_call(context):
    w = context.world
    xt.require(w, AREA)
    check_endpoint(w)


@when('"drome tool check" is run on the conforming test tool server with the call "{tool:Name}" and the artifact '
      'argument "{arg:Name}"')
def check_with_call(context, tool, arg):
    w = context.world
    xt.require(w, AREA)
    check_endpoint(w, call_options(w))


def verdicts(got, rule):
    return [v for v, _ in got["rules"].get(rule) or []]


@then('it writes one line for each rule T-1 to T-14, none "fail" and T-13 "skipped", and exits 0')
def every_rule_no_fail(context):
    got = last(context.world)
    problems = [f"it writes {len(got['rules'].get(r) or [])} lines for {r}" for r in RULES
                if len(got["rules"].get(r) or []) != 1]
    problems += [f"{r} is fail" for r in RULES if "fail" in verdicts(got, r)]
    if verdicts(got, "T-13") != ["skipped"]:
        problems.append(f"T-13 is {verdicts(got, 'T-13')}")
    if got["status"] != 0:
        problems.append(f"it exits {got['status']}")
    xt.no_problems(said(got), problems)


@then('it writes "{rule:Name} fail", naming "{tool:Name}", and exits 1')
def rule_fails_naming(context, rule, tool):
    got = last(context.world)
    lines = [text for v, text in got["rules"].get(rule) or [] if v == "fail"]
    problems = [] if lines else [f"it writes no {rule} fail"]
    if lines and tool not in lines[0]:
        problems.append(f"the line does not name {tool}: {lines[0]!r}")
    if got["status"] != 1:
        problems.append(f"it exits {got['status']}")
    xt.no_problems(said(got), problems)


@then('the rules T-5 to T-12 are "{verdict:Name}"')
def long_rules_are(context, verdict):
    got = last(context.world)
    xt.no_problems(said(got), [f"{r} is {verdicts(got, r)}" for r in LONG if verdicts(got, r) != [verdict]])


@then('the rules T-5 to T-12 "pass", the server having received two "tools/call" of one idempotency key, one more '
      'that declared no tasks, one "tasks/cancel", one "PUT" of the check\'s artifact and one "PUT" whose body does '
      'not match its address')
def long_rules_pass(context):
    w = context.world
    got = last(w)
    problems = [f"{r} is {verdicts(got, r)}" for r in LONG if verdicts(got, r) != ["pass"]]
    calls = xt.received(w, "tools/call")
    keys = [e.get("idempotencyKey") for e in calls if e.get("declaresTasks")]
    if len(keys) != 2 or not keys[0] or keys[0] != keys[1]:
        problems.append(f"the server received tools/call declaring tasks with the keys {keys}, not two of one key")
    undeclared = [e for e in calls if not e.get("declaresTasks")]
    if len(undeclared) != 1:
        problems.append(f"it received {len(undeclared)} tools/call that declared no tasks, not one more")
    problems += [f"the call that declared no tasks carries the key of the two, {e.get('idempotencyKey')}, not a new one"
                 for e in undeclared if e.get("idempotencyKey") in keys]
    cancels = len(xt.received(w, "tasks/cancel"))
    if cancels != 1:
        problems.append(f"it received {cancels} tasks/cancel")
    puts = [e for e in xt.server(w).received() if e.get("http") == "PUT" and e.get("artifact")]
    right = [e for e in puts if e.get("body_sha256") == e["artifact"]]
    wrong = [e for e in puts if e.get("body_sha256") != e["artifact"]]
    if len(right) != 1:
        problems.append(f"it received {len(right)} PUT whose body is its address's, not the check's one artifact")
    if len(wrong) != 1:
        problems.append(f"it received {len(wrong)} PUT whose body does not match its address, not one")
    problems += [f"the PUT whose body does not match its address was answered {e.get('status')}, not 400"
                 for e in wrong if e.get("status") != 400]
    held = xt.server(w).control("artifacts").get("artifacts") or []
    problems += [f"the server stored the PUT that does not match its address, {e['artifact'][:12]}"
                 for e in wrong if e["artifact"] in held]
    xt.no_problems(said(got), problems)


# --- BS-947


def own(w):
    ns = state(w).get("namespace")
    if ns is None:
        raise AssertionError("the scenario imported no image into a containerd namespace of its own")
    return ns


@given('the conforming test tool server\'s image, in a containerd namespace of its own and not in "{other:Name}"')
def image_in_own_namespace(context, other):
    w = context.world
    xt.require(w, AREA)
    ns = namespaces.Namespace()
    w.listeners.append(ns)
    try:
        images.tool_image_in(ns.name, ns.image, {"older": 1}, images.tool_files(**pl.conforming_brings()))
        there = images.images(other)
    except images.Unavailable as e:
        raise AssertionError(f"the conforming test tool server's image cannot be made on this host: {e}")
    assert ns.image not in there, f"the namespace {other} holds {ns.image}, a name of the scenario's own"
    state(w)["namespace"] = ns


def check_image(w, *options):
    """The check of the scenario's image, what its namespace held just before kept beside it."""
    ns = own(w)
    state(w)["held"] = ns.held()
    return run(w, ["tool", "check", "--image", ns.image, *options, "--", *images.TOOL_COMMAND])


@when('"drome tool check" is run on that image with its namespace')
def check_image_with_namespace(context):
    w = context.world
    check_image(w, "--namespace", own(w).name)


@when('"drome tool check" is run on that image with no namespace')
def check_image_without_namespace(context):
    check_image(context.world)


@when('"drome tool check" is run on an endpoint with that namespace')
def check_endpoint_with_namespace(context):
    w = context.world
    got = check_endpoint(w, ["--namespace", own(w).name])
    # Where area 10.8's `it exits <n>, naming "<name>"` reads what was run.
    at.state(w)["command"] = {"command": f"drome {' '.join(got['args'])}", "status": got["status"],
                              "said": got["out"] + got["err"]}


@then('it writes one line for each rule, none "fail" and T-13 "{verdict:Name}", and exits 0, leaving nothing of '
      'its own in that namespace and no image of that name in "{other:Name}"')
def every_rule_and_nothing_left(context, verdict, other):
    w = context.world
    got, ns = last(w), own(w)
    problems = [f"it writes {len(got['rules'].get(r) or [])} lines for {r}" for r in JUDGED
                if len(got["rules"].get(r) or []) != 1]
    problems += [f"{r} is fail" for r in got["rules"] if "fail" in verdicts(got, r)]
    if verdicts(got, "T-13") != [verdict]:
        problems.append(f"T-13 is {verdicts(got, 'T-13')}")
    if got["status"] != 0:
        problems.append(f"it exits {got['status']}")
    left = namespaces.added(state(w)["held"], ns.held())
    problems += [f"it left the {kind} {names} in {ns.name}" for kind, names in left.items()]
    if ns.image in images.images(other):
        problems.append(f"the namespace {other} holds an image {ns.image}")
    xt.no_problems(said(got), problems)


@then('it exits with a status that is not {n:d}, naming the image and "{namespace:Name}"')
def exits_naming_image_and_namespace(context, n, namespace):
    w = context.world
    got = last(w)
    # The messages' own "drome:", and the usage's "drome tool …", name no namespace.
    text = re.sub(r"(?m)^drome: |\bdrome tool\b", "", got["err"])
    problems = [] if got["status"] != n else [f"it exits {n}"]
    if own(w).image not in text:
        problems.append("it does not name the image")
    if not re.search(rf"\b{re.escape(namespace)}\b", text):
        problems.append(f"it does not name {namespace}")
    xt.no_problems(said(got), problems)


# --- BS-784


@given('a test tool breaking the rule {rule:Word}: it {breaks}')
def breaking(context, rule, breaks):
    w = context.world
    xt.require(w, AREA)
    if rule == "T-13":
        try:
            image = images.tool_image({"stdout_log": 1})
        except images.Unavailable as e:
            raise AssertionError(f"the started test tool's image cannot be built on this host: {e}")
        state(w)["image"] = image
    elif rule in ("T-15", "T-16"):
        # Area 11.2 (BS-882): each rule is broken in one of several ways, which the row names.
        pl.require(w, BRINGS)
        xt.server(w).control("break", {"rule": way_of(rule, breaks.strip())})
    else:
        xt.server(w).control("break", {"rule": rule})
    state(w)["rule"] = rule


@when('"drome tool check" is run on it with the call "{tool:Name}" and the artifact argument "{arg:Name}"')
def check_breaking(context, tool, arg):
    w = context.world
    xt.require(w, AREA)
    s = state(w)
    if s.get("image"):
        run(w, ["tool", "check", "--image", s["image"], *call_options(w), "--", *images.TOOL_COMMAND])
    else:
        check_endpoint(w, call_options(w))


@then('it writes "{rule:Name} fail" and exits 1')
def rule_fails(context, rule):
    got = last(context.world)
    problems = [] if "fail" in verdicts(got, rule) else [f"it writes no {rule} fail"]
    if got["status"] != 1:
        problems.append(f"it exits {got['status']}")
    xt.no_problems(said(got), problems)


# --- area 11.2: BS-881 and BS-882


@when('"drome tool check" is run on the conforming test tool server as it is')
def check_as_it_is(context):
    w = context.world
    pl.require(w, BRINGS)
    check_endpoint(w)


@when('"drome tool check" is run on the conforming test tool server with its resources switched off')
def check_resources_off(context):
    w = context.world
    pl.require(w, BRINGS)
    xt.server(w).control("resources", {"on": False})
    check_endpoint(w)


@then('it writes "T-15 {a:Word}" and "T-16 {b:Word}", and exits 0')
def brings_lines(context, a, b):
    got = last(context.world)
    problems = [f"{rule} is {verdicts(got, rule)}, not one line {want}"
                for rule, want in (("T-15", a), ("T-16", b)) if verdicts(got, rule) != [want]]
    if got["status"] != 0:
        problems.append(f"it exits {got['status']}")
    xt.no_problems(said(got), problems)


@when('"drome tool check" is run on it')
def check_it(context):
    w = context.world
    pl.require(w, BRINGS)
    check_endpoint(w)


@then('it writes "{rule:Name} fail", naming the template, and exits 1')
def rule_fails_naming_template(context, rule):
    got = last(context.world)
    lines = [text for v, text in got["rules"].get(rule) or [] if v == "fail"]
    problems = [] if lines else [f"it writes no {rule} fail"]
    if lines and not any(x in lines[0].lower() for x in ("template", "tool.yaml")):
        problems.append(f"the line does not name the template: {lines[0]!r}")
    if got["status"] != 1:
        problems.append(f"it exits {got['status']}")
    xt.no_problems(said(got), problems)


# --- area 10.1: BS-948 and BS-949


@when('a "drome tool check" of its endpoint is done')
def check_of_endpoint(context):
    w = context.world
    check_endpoint(w)


@when('a "drome tool check" of its endpoint, with the call "{tool:Name}" and the artifact argument "{arg:Name}" is '
      'done')
def check_of_endpoint_with_call(context, tool, arg):
    w = context.world
    if (tool, arg) != (xt.SLOW, "doc"):
        raise AssertionError(f"the check is run with the call {xt.SLOW} and the argument doc, not {tool} and {arg}")
    check_endpoint(w, call_options(w))


@then('the check writes no "{bad:Name}", writes "{good:Name}" for T-{a:d} and T-{b:d}, and exits {n:d}')
def check_writes(context, bad, good, a, b, n):
    got = last(context.world)
    problems = [f"{r} is {bad}" for r in got["rules"] if bad in verdicts(got, r)]
    problems += [f"{r} is {verdicts(got, r)}, not one line {good}" for r in (f"T-{a}", f"T-{b}")
                 if verdicts(got, r) != [good]]
    if got["status"] != n:
        problems.append(f"it exits {got['status']}")
    xt.no_problems(said(got), problems)


@then('that server refused no request, and the check writes "{rule:Word} {verdict:Word}" and exits {n:d}')
def refused_none_and_check_writes(context, rule, verdict, n):
    w = context.world
    got = last(w)
    problems = mn.refused(mn.received(w))
    if verdicts(got, rule) != [verdict]:
        problems.append(f"{rule} is {verdicts(got, rule)}, not one line {verdict}")
    if got["status"] != n:
        problems.append(f"it exits {got['status']}")
    xt.no_problems(said(got), problems)

# SPDX-License-Identifier: Apache-2.0
"""Defaults and built-in Checks: what a job or node leaves out is taken from a declared `default`,
of its project or of `shared`, or from drome's own where a value is safe, and recorded; drome's own
Checks run in drome (BS-359 to BS-365; ARCHITECTURE.md, "drome's API, from area 8.3"). How the
steps build and read each is in test/support/defaults.py.

- **The Background** registers the test model "tm", as the closed areas' Backgrounds do, and the
  Check "c1", measured, which passes every output, through area 3.3's step (test/steps/checks.py),
  into `default`.
- **BS-359's jobs** are a width of 2 and its fuse, as area 5.4 builds one; the Policies `default`
  allow at most 2 in `shared` and 1 in `pa`. The refusal names the width (`maxWidth`).
- **BS-360's to BS-362's jobs** are declared as their scenarios say and no further: World never
  completes them. j1 is the scenario's job, n1 its one node.
- **BS-363's node** is a program handing over the row's text, exactly those bytes; the job's own
  contract is drome/nonempty, so that no Check of the job could run in a unit.
- **BS-364's declarations** are the owner's: a Project named `drome`, and a Check `nonempty` into
  the project `drome`. Each refusal names `drome` and `reserved` (`reserved-name`).
- **BS-365's job** is j1, one agent on tm that answers at once, run until it is discharged.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import defaults as df  # noqa: E402
from support import projects as pj  # noqa: E402
from support import receipts as rc  # noqa: E402
from support import roles as rl  # noqa: E402
from support import types  # noqa: E402,F401

PROJECTS = ("pa", "pb")
DECIDED_WAIT = 90.0


def no_problems(problems, what):
    assert not problems, f"{what}: " + "; ".join(problems)


def project_of(w, project):
    if project not in PROJECTS + (df.SHARED,):
        raise AssertionError(f"the scenario has no project {project}: {', '.join(PROJECTS)}, shared")
    if project in PROJECTS and project not in w.project_specs:
        got = pj.set_project(w, project, as_owner_only=True)
        if (got or {}).get("outcome") not in (None, "registered"):
            raise AssertionError(f"drome answered the project {project} {got.get('outcome')!r}: "
                                 f"{got.get('reasons')}")


def defaults_recorded(w, kind, project):
    """The `admitted` record of j1 names the `default` of `kind` in `project` at the version
    registered."""
    want = df.reference(w, kind, project)
    got = df.defaults_of(df.admitted_body(w)["body"]).get(kind.lower())
    assert got == want, (f"the admission of {df.JOB} records the {kind} default {got!r}, not {want}")


# --- BS-359: the Policy `default`


@given('the Policy "{name:Name}" in "{a:Name}" allows a width of at most {n:d}, and the Policy '
       '"{same:Name}" in "{b:Name}" a width of at most {m:d}')
def policy_defaults(context, name, a, n, same, b, m):
    w = context.world
    pj.require(w)
    if (name, same) != (df.DEFAULT, df.DEFAULT):
        raise AssertionError(f"the step declares the Policy {df.DEFAULT}, not {name} and {same}")
    for project, width in ((a, n), (b, m)):
        project_of(w, project)
        df.declare(w, "Policy", project, df.policy_spec(w, width))


@when('a job of "{a:Name}" and a job of "{b:Name}", each naming no policy and with a node of width '
      '{n:d}, are submitted')
def wide_jobs(context, a, b, n):
    w = context.world
    if n != df.WIDE:
        raise AssertionError(f"the jobs of the scenario have a node of width {df.WIDE}, not {n}")
    if df.JUDGE not in w.models:
        w.register_model(df.JUDGE)
    df.ensure_shared_checks(w, df.ACCEPT, df.FUSE_CHECK)
    for project in (a, b):
        project_of(w, project)
        df.submit(w, project, df.wide_job(w, f"j-{project}", project), project)


@then('the job of "{project:Name}" is rejected, the reason naming the width')
def project_job_rejected(context, project):
    o = df.submitted(context.world, project)["answer"]
    problem = df.refusal_problems(o, "width")
    assert problem is None, f"the job of {project}: {problem}"


@then('the job of "{project:Name}" is admitted, its admission recording the Policy "{name:Name}" of '
      '"{source:Name}"')
def project_job_admitted(context, project, name, source):
    w = context.world
    if name != df.DEFAULT:
        raise AssertionError(f"the step is about the Policy {df.DEFAULT}, not {name}")
    body = df.admitted_body(w, project)["body"]
    want = df.reference(w, "Policy", source)
    got = df.defaults_of(body, project).get("policy")
    assert got == want, f"the admission of the job of {project} records the Policy default {got!r}, not {want}"


# --- BS-360: the Template `default`


@given('the Template "{name:Name}" in "{project:Name}" declares the acceptance contract of '
       '"{check:Name}" and a budget of {usd:g} US dollars and {s:d} seconds')
def template_default(context, name, project, check, usd, s):
    w = context.world
    pj.require(w)
    if name != df.DEFAULT:
        raise AssertionError(f"the step declares the Template {df.DEFAULT}, not {name}")
    if check not in w.check_versions:
        raise AssertionError(f"the scenario registered no Check {check}")
    project_of(w, project)
    df.declare(w, "Template", project, df.template_spec(check, usd, s))
    w.proj["defaults"]["template budget"] = (check, usd, s)


@when('a job declaring its nodes and its result, and nothing else, is submitted')
def nodes_and_result_submitted(context):
    w = context.world
    df.own_job(w, df.nodes_and_result(w))


@then('it is admitted with the acceptance contract of "{check:Name}" and that budget')
def admitted_with_template(context, check):
    w = context.world
    body = df.admitted_body(w)
    want_check, usd, seconds = w.proj["defaults"]["template budget"]
    if check != want_check:
        raise AssertionError(f"the Template declares the contract of {want_check}, not {check}")
    problems = []
    contract = df.contract_of(w, body["body"])
    if df.check_names(contract.get("checks")) != [check] or set(contract) - {"checks"}:
        problems.append(f"its contract is {contract!r}, not the checks [{check}] alone")
    if body["body"].get("costCapUsd") != usd:
        problems.append(f"its cost cap is {body['body'].get('costCapUsd')!r}, not {usd}")
    deadline, at = body["body"].get("deadline"), body.get("at")
    try:
        lasts = df.seconds_of(deadline) - df.seconds_of(at)
    except AssertionError as e:
        problems.append(f"its deadline {deadline!r} cannot be read against its admission at {at!r}: {e}")
    else:
        if abs(lasts - seconds) > df.DEADLINE_SLACK:
            problems.append(f"its deadline is {lasts:.0f} s after its admission, not {seconds}")
    no_problems(problems, f"the admission of {df.JOB}")


@then('its admission records the Template "{name:Name}" of "{project:Name}" and its version')
def records_template(context, name, project):
    if name != df.DEFAULT:
        raise AssertionError(f"the step is about the Template {df.DEFAULT}, not {name}")
    defaults_recorded(context.world, "Template", project)


# --- BS-361: the Role `default`


@given('the Role "{name:Name}" in "{project:Name}" declares the model "{model:Name}" and the output '
       'contract of "{check:Name}"')
def role_default(context, name, project, model, check):
    w = context.world
    pj.require(w)
    if name != df.DEFAULT:
        raise AssertionError(f"the step declares the Role {df.DEFAULT}, not {name}")
    if model not in w.models:
        raise AssertionError(f"the scenario registered no model {model}")
    if check not in w.check_versions:
        raise AssertionError(f"the scenario registered no Check {check}")
    project_of(w, project)
    df.declare(w, "Role", project, df.role_spec(model, check))


@when('a job whose agent node "{node:Name}" declares its task, and nothing else, runs to completion')
def task_only_runs(context, node):
    w = context.world
    if node != df.NODE:
        raise AssertionError(f"the scenario's node is {df.NODE}, not {node}")
    df.own_job(w, df.task_only(w))
    df.admitted_answer(w)
    w.settle()


@then('"{node:Name}" ran on "{model:Name}", and its output was checked by "{check:Name}"')
def ran_and_checked(context, node, model, check):
    w = context.world
    problems = []
    log = w.log()
    admitted = rl.admitted_node(w, node, log)
    if rl.name_only(admitted.get("model")) != model:
        problems.append(f"it was admitted on {admitted.get('model')!r}, not {model}")
    if not rl.requests_of(w, node, log):
        problems.append(f"{model} received no request of its attempts")
    got = df.checks_of(log, node, check)
    if not got:
        problems.append(f"no result of {check} is recorded on its outputs; the check records are "
                        f"{[r['body'] for r in log.kind('check')]}")
    no_problems(problems, node)


@then('its admission records the Role "{name:Name}" of "{project:Name}" and its version')
def records_role(context, name, project):
    if name != df.DEFAULT:
        raise AssertionError(f"the step is about the Role {df.DEFAULT}, not {name}")
    defaults_recorded(context.world, "Role", project)


# --- BS-362: drome's own defaults


@given('no Policy, Template or Role named "{name:Name}" is registered')
def no_defaults(context, name):
    """Asked of drome, as the owner, in `default` and `shared`: each answers not found."""
    w = context.world
    api = w.api
    found = []
    for kind, ask in (("Policy", api.raw.policy), ("Template", api.raw.template), ("Role", api.raw.role)):
        try:
            got = ask(name)
        except api.drome.NotReachable as e:
            raise AssertionError(f"drome not reachable: {kind.lower()}({name}): {e}") from None
        except api.drome.NotFound:
            continue
        except api.drome.Refused as e:
            raise AssertionError(f"drome refused {kind.lower()}({name}): {e}") from None
        found.append(f"{kind}: {got!r}")
    assert not found, f"drome holds a {name}: {found}"


@when('a job of one agent node declaring the model "{model:Name}" and its task, with a budget, and '
      'nothing else, is submitted')
def model_task_budget(context, model):
    w = context.world
    if model != df.MODEL:
        raise AssertionError(f"the scenario's model is {df.MODEL}, not {model}")
    df.own_job(w, df.model_and_task(w, budget=True))


@when('a job of one agent node declaring the model "{model:Name}" and its task, with no budget, and '
      'nothing else, is submitted')
def model_task_no_budget(context, model):
    w = context.world
    if model != df.MODEL:
        raise AssertionError(f"the scenario's model is {df.MODEL}, not {model}")
    df.own_job(w, df.model_and_task(w, budget=False))


@then('it is admitted, recording a question deadline of {s:d} seconds with "{action:Name}", drome\'s '
      'instructions, "{check:Name}" as output and acceptance contract, its node as result, and the '
      'owner as approver')
def admitted_with_drome_defaults(context, s, action, check):
    w = context.world
    if (s, action, check) != (df.QUESTIONS["deadlineSeconds"], df.QUESTIONS["onExpiry"], df.NONEMPTY):
        raise AssertionError(f"the scenario's values are drome's own: {df.QUESTIONS}, {df.NONEMPTY}")
    body = df.admitted_body(w)["body"]
    own = df.defaults_of(body).get("drome")
    no_problems(df.drome_problems(w, own, w.me()), f"the admission of {df.JOB} records drome's own "
                                                   f"defaults {own!r}")


@then('it is rejected, the reason naming "{field:Name}"')
def rejected_naming(context, field):
    o = df.submitted(context.world)["answer"]
    problem = df.refusal_problems(o, field)
    assert problem is None, problem


# --- BS-363: the built-in Checks


@given('a node whose output contract is the Check "{check:Name}" emits {text:Text}')
def node_with_built_in(context, check, text):
    if check not in df.BUILT_IN:
        raise AssertionError(f"{check} is not one of drome's built-in Checks, {df.BUILT_IN}")
    df.contract_node(context.world, check, text)


@when('its output is checked')
def output_checked(context):
    """The job runs until n1's output has a result of its Check, and then until nothing more
    happens."""
    w = context.world
    w.ensure_applied()
    check = w.node["output"]["checks"][0]
    w.wait_for(f"a result of {check} on the output of {df.NODE}",
               lambda: df.checks_of(w.log(), df.NODE, check), DECIDED_WAIT)
    w.settle()


@then('the check {verdict:Name}, recorded as run in "{where:Name}"')
def check_verdict(context, verdict, where):
    w = context.world
    results = {"passes": "pass", "fails": "fail"}
    if verdict not in results:
        raise AssertionError(f"the step says the check {verdict}; it passes or fails")
    check = w.node["output"]["checks"][0]
    got = df.checks_of(w.log(), df.NODE, check)
    assert got, f"no result of {check} is recorded on the output of {df.NODE}"
    shown = [{k: r.get(k) for k in ("check", "version", "result", "ranIn")} for r in got]
    wrong = [r for r in shown if r["result"] != results[verdict] or r["ranIn"] != where]
    assert not wrong, (f"{check} on {w.emitted[df.NODE]!r}: results that are not "
                       f"{results[verdict]!r} run in {where!r}: {shown}")


@then('no unit is started for the check')
def no_check_unit(context):
    w = context.world
    got = df.check_units(w.units())
    assert not got, f"drome started units for checks of {df.JOB}: {got}"


# --- BS-364: the reserved project


@when('the owner declares a Project named "{name:Name}"')
def declares_project(context, name):
    w = context.world
    pj.require(w)
    m = {"apiVersion": "drome/v0", "kind": "Project", "metadata": {"name": name, "version": 1},
         "spec": pj.listed({"members": [pj.owner_member(w)]}, w.tool_names())}
    w.proj["declaration"] = (f"the Project {name}", pj.apply_as(w, pj.OWNER, [m])[0])


@when('the owner declares the Check "{ref:Name}"')
def declares_check(context, ref):
    w = context.world
    pj.require(w)
    project, _, name = ref.rpartition("/")
    if not project:
        raise AssertionError(f"the step declares a Check into a project, and {ref} names none")
    w.checks[name] = 'echo "a check of the tests"; exit 0'
    m = w.check_manifest(name)
    m["metadata"]["project"] = project
    w.proj["declaration"] = (f"the Check {ref}", pj.apply_as(w, pj.OWNER, [m])[0])


@then('the declaration is refused, the reason naming "{name:Name}" as reserved')
def declaration_refused(context, name):
    what, answer = context.world.proj["declaration"]
    pj.refused_with(answer, what, name, "reserved")


# --- BS-365: what the receipt says


@given('a job whose acceptance contract is "{check:Name}" alone is discharged')
def discharged_alone(context, check):
    discharged_with(context.world, [check])


@given('a job whose acceptance contract is "{a:Name}" and "{b:Name}" is discharged')
def discharged_with_two(context, a, b):
    discharged_with(context.world, [a, b])


def discharged_with(w, checks):
    """j1, one agent on tm that answers at once, under the contract `checks`; run by the step that
    reads its receipt, as area 5.6's are."""
    unknown = [c for c in checks if c not in df.BUILT_IN and c not in w.check_versions]
    if unknown:
        raise AssertionError(f"the scenario registered no Check {unknown}")
    w.job_name, w.node_name = df.JOB, df.NODE
    w.node = {"model": df.MODEL, "tools": []}
    w.contract["accepts"] = {"checks": list(checks)}


@when('the receipt of its result is read')
def receipt_read(context):
    w = context.world
    rc.decided(w)
    got = rc.delivered(w)
    artifact = got.get("artifact")
    assert got.get("state") == "discharged" and isinstance(artifact, str), (
        f"view(job={w.job_id}, show='result') gives {got!r}, not a discharged job's result")
    w.proj["receipt"] = rc.receipt_of(w, artifact)


@then('it states that acceptance checked only that the output is present')
def states_presence(context):
    receipt = context.world.proj["receipt"]
    got = df.checked_only(receipt)
    assert got == "presence", (f"the receipt says checkedOnly {got!r}, not \"presence\": "
                               f"{sorted(receipt)}")


@then('it states no such thing')
def states_nothing(context):
    receipt = context.world.proj["receipt"]
    assert "checkedOnly" not in receipt, (f"the receipt says checkedOnly "
                                          f"{receipt.get('checkedOnly')!r} of a contract with a "
                                          "Check of the tests' own")


# --- area 8.4: a node's kind, inferred (BS-375, BS-376)


def unit_roles(w, log, node):
    """The roles of the units drome started for `node`'s attempts."""
    attempts = {a.get("attempt") for a in log.attempts_of(node)} - {None}
    return [u.get("role") for u in w.units() if u.get("attempt") in attempts]


def published_bytes(w, log, node):
    found = [r["body"] for r in log.kind("publication") if r["body"].get("node") == node]
    if not found or not found[-1].get("artifact"):
        return None
    return w.api.artifact(found[-1]["artifact"])


def kinds_submitted(w, agent, program):
    got = df.submitted(w)
    if got["answer"].get("outcome") != "admitted":
        raise AssertionError(f"{df.require_kinds(w)}drome answered {df.JOB} "
                             f"{got['answer'].get('outcome')!r}, not admitted, with the reasons "
                             f"{got['answer'].get('reasons')!r}")
    names = [n["name"] for n in got["manifest"]["spec"]["nodes"]]
    if [agent, program] != names:
        raise AssertionError(f"the scenario's job holds the nodes {names}, not {agent} and {program}")


@given('a Role "{name:Name}" in "{project:Name}" declaring the model "{model:Name}"')
def role_declaring_model(context, name, project, model):
    """The Role `default`, the owner's, declaring the model and nothing else but its description."""
    w = context.world
    pj.require(w)
    if name != df.DEFAULT:
        raise AssertionError(f"the step declares the Role {df.DEFAULT}, not {name}")
    if model not in w.models:
        raise AssertionError(f"the scenario registered no model {model}")
    project_of(w, project)
    df.declare(w, "Role", project, df.role_model_spec(model))
    df.state(w)["role"] = df.role_model_spec(model)


@when('a job is submitted whose node "{a:Name}" declares the model "{model:Name}" and its task and no '
      'kind, and whose node "{p:Name}" declares a program and no kind')
def kinds_left_out(context, a, model, p):
    w = context.world
    if model != df.MODEL:
        raise AssertionError(f"the scenario's model is {df.MODEL}, not {model}")
    df.own_kinds_job(w, df.kinds_job(w, a, p, model=model, reads=True), a, p)


@when('a job is submitted whose node "{a:Name}" declares its task and nothing else, and whose node '
      '"{p:Name}" declares "{declared:Name}" and a program')
def kind_declared(context, a, p, declared):
    w = context.world
    if declared != "executes: program":
        raise AssertionError(f"the step declares \"executes: program\", not {declared!r}")
    df.own_kinds_job(w, df.kinds_job(w, a, p, declared=True), a, p)


@then('it is admitted, recording "{a:Name}" as inferred an agent node and "{p:Name}" as inferred a '
      'program node')
def recorded_inferred(context, a, p):
    w = context.world
    kinds_submitted(w, a, p)
    nodes = df.kinds_recorded(w)
    got = {n: df.executes_of(nodes, n) for n in (a, p)}
    assert got == {a: "agent", p: "program"}, (
        f"{df.require_kinds(w)}the admission records the inferred kinds {got} under "
        f"`defaults.drome.nodes`, not {a} an agent and {p} a program: {nodes!r}")


@then('"{a:Name}" runs in drome\'s agent loop, and "{p:Name}" runs its program')
def loop_and_program(context, a, p):
    w = context.world
    kinds_submitted(w, a, p)
    log = w.log()
    problems = []
    roles = unit_roles(w, log, a)
    if not roles or set(roles) != {"agent"}:
        problems.append(f"the units of {a}'s attempts have the roles {roles}, not agent alone")
    if not rl.requests_of(w, a, log):
        problems.append(f"{df.MODEL} received no request of {a}'s attempts")
    roles = unit_roles(w, log, p)
    if not roles or set(roles) != {"program"}:
        problems.append(f"the units of {p}'s attempts have the roles {roles}, not program alone")
    want = df.state(w).get("emitted", {}).get(p)
    got = published_bytes(w, log, p)
    if got != want:
        problems.append(f"{p} published {got!r}, not what its program hands over, {want!r}")
    no_problems(problems, f"{df.require_kinds(w)}the job of {a} and {p}")


@then('"{a:Name}" runs on "{model:Name}"')
def runs_on(context, a, model):
    """Admitted on the Role's model, which a node takes only as an agent node, and asked by its
    attempts."""
    w = context.world
    got = df.submitted(w)
    if got["answer"].get("outcome") != "admitted":
        raise AssertionError(f"{df.require_kinds(w)}drome answered {df.JOB} "
                             f"{got['answer'].get('outcome')!r}, not admitted, with the reasons "
                             f"{got['answer'].get('reasons')!r}")
    log = w.log()
    problems = []
    admitted = rl.admitted_node(w, a, log)
    if rl.name_only(admitted.get("model")) != model:
        problems.append(f"it was admitted on {admitted.get('model')!r}, not {model}")
    if not rl.requests_of(w, a, log):
        problems.append(f"{model} received no request of its attempts")
    no_problems(problems, a)


@then('the admission records an inferred kind for "{a:Name}" alone')
def inferred_alone(context, a):
    w = context.world
    nodes = df.kinds_recorded(w)
    names = [n["name"] for n in df.submitted(w)["manifest"]["spec"]["nodes"]]
    got = {n: df.executes_of(nodes, n) for n in names}
    want = {n: ("agent" if n == a else None) for n in names}
    assert got == want, (f"{df.require_kinds(w)}the admission records the inferred kinds {got} under "
                         f"`defaults.drome.nodes`, not {a}'s alone, an agent: {nodes!r}")

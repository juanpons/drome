# SPDX-License-Identifier: Apache-2.0
"""Roles: a node names the reusable part of an agent, takes from it what it does not declare, is
pinned to the version admission resolved, and is admitted, or created, as a declared node is; only
the owner and those permitted write a Role (BS-323 to BS-327; ARCHITECTURE.md, "drome's API, from
area 8.1"). How the steps build and read each is in test/support/roles.py.

- **The Background** registers `reviewer`, with the tool and the model it names registered first,
  as the closed areas' Backgrounds register them.
- **BS-324's first attempt** fails as transient on tm's first response, a dropped connection
  (area 1.5); that request is held at tm until version 2 of `reviewer` is registered, so that the
  version is registered while the first attempt runs and before the second starts.
- **BS-325's job** has one node, "n1". Its refusal must name "n1", by its name or its path, and
  what it is refused for: `role-not-found`, or `role-incomplete` and the missing `model`. A program
  naming a Role is the schema's to refuse, whose reason names the node by its path and whichever
  field it holds wrong, `executes` or `role`, so no word of it is required.
- **BS-326's creator** is area 4.4's growing node (test/support/growth.py): "g1", an agent on tm
  granted "probe-reads", whose model calls `drome_create` for "c1" and then "c2". "The creation of
  "c2" is refused" is area 4.4's wording, defined in test/steps/growth.py.
- **BS-327's declarers** are the tests' own user, the owner; "person-1", a member of `default` whose
  kinds list `Role`; and "sa", the scheduling agent, a member whose kinds list `Job` alone.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import context as ctx  # noqa: E402
from support import growth as gr  # noqa: E402
from support import roles as rl  # noqa: E402
from support import types  # noqa: E402,F401

NODE = "n1"  # the one node of BS-325's job


def of_role(w, role):
    if role not in rl.state(w)["versions"]:
        raise AssertionError(f"the scenario registered no Role {role}")


def marker_of(w, role, version):
    found = rl.state(w).setdefault("markers", {}).get((role, version))
    if not found:
        raise AssertionError(f"the scenario gave {role}@{version} no marker")
    return found


def note_marker(w, role, version, marker):
    rl.state(w).setdefault("markers", {})[(role, version)] = marker


# --- the Roles


@given('the Role "{role:Name}" is registered at version {n:d}, with instructions holding marker '
       '"{m:Name}", the model "{model:Name}" and the tool "{tool:Name}"')
def role_registered_at(context, role, n, m, model, tool):
    w = context.world
    rl.ensure_doubles(w, [tool], model)
    if rl.next_version(w, role) != n:
        raise AssertionError(f"{role} is at version {rl.next_version(w, role) - 1}, so it cannot be "
                             f"registered at version {n}")
    rl.register(w, role, rl.role_spec(w, m, model=model, tools=(tool,),
                                      recovery=role == "reviewer"))
    note_marker(w, role, n, m)


@given('the Role "{role:Name}" is registered with the tool "{tool:Name}"')
def role_registered_with(context, role, tool):
    """The model tm, so that its only difference from `reviewer` that matters is its tool."""
    w = context.world
    rl.ensure_doubles(w, [tool], rl.MODEL)
    marker = f"M-{role}"
    version = rl.next_version(w, role)
    rl.register(w, role, rl.role_spec(w, marker, tools=(tool,)))
    note_marker(w, role, version, marker)


# --- BS-323: what a node takes from its Role


@given('"{node:Name}" names the Role "{role:Name}" and declares only its task')
def names_role_task_only(context, node, role):
    w = context.world
    of_role(w, role)
    rl.naming(w, node, role)


@given('"{node:Name}" names the Role "{role:Name}" and declares no tools')
def names_role_no_tools(context, node, role):
    """`tools: []`, which grants nothing: a list is replaced, never merged (FS-390)."""
    w = context.world
    of_role(w, role)
    rl.naming(w, node, role, tools=[])


@when('the job holding "{a:Name}" and "{b:Name}" runs to completion')
def job_holding_two_runs(context, a, b):
    """In area 9.1, whose nodes support/agora.py builds, through it (test/steps/agora.py)."""
    w = context.world
    if w.agora:
        from support import agora as ag
        ag.of_node(w, a), ag.of_node(w, b)
        ag.run(w)
        return
    w.node_spec(a), w.node_spec(b)
    w.run()


def every_request(w, node, m, tool, defined):
    got = rl.mine(w, node)
    bare = [e["n"] for e in got if not rl.carries_marker(w, e, m)]
    assert not bare, (f"requests {bare} of {node} do not carry marker {m} in their instructions: "
                      f"{rl.instructions_of(got[0])[:200]!r}")
    wrong = [e["n"] for e in got if rl.defines(e, tool) != defined]
    assert not wrong, (f"requests {wrong} of {node} "
                       f"{'do not carry' if defined else 'carry'} the definition of {tool}: "
                       f"{sorted(ctx.definitions(got[0]))}")


@then('every request of "{node:Name}" carries marker "{m:Name}" and the definition of "{tool:Name}"')
def requests_carry_marker_and_tool(context, node, m, tool):
    every_request(context.world, node, m, tool, True)


@then('every request of "{node:Name}" carries marker "{m:Name}" and no definition of "{tool:Name}"')
def requests_carry_marker_not_tool(context, node, m, tool):
    every_request(context.world, node, m, tool, False)


# --- BS-324: pinned at admission


@given('"{node:Name}" names the Role "{role:Name}" without a version, and its first attempt fails '
       'as transient')
def names_role_fails_first(context, node, role):
    """tm drops the connection of its first request, a transient failure (ARCHITECTURE.md, "How an
    attempt's failure is classed"); the Role declares the one retry it spends."""
    w = context.world
    of_role(w, role)
    rl.naming(w, node, role)
    w.model_setup.append((rl.MODEL, "fault", {"fault": "drop", "requests": [1]}))
    rl.state(w)["first fails"] = node


@when('the job holding "{node:Name}" is admitted, and "{role:Name}" is registered at version {n:d} '
      'with instructions holding marker "{m:Name}" before the second attempt of "{node2:Name}"')
def admitted_then_new_version(context, node, role, n, m, node2):
    w = context.world
    if node2 != node or rl.state(w).get("first fails") != node:
        raise AssertionError(f"the scenario has no first attempt of {node2} that fails")
    of_role(w, role)
    if rl.next_version(w, role) != n:
        raise AssertionError(f"{role} is at version {rl.next_version(w, role) - 1}, so its next "
                             f"is not {n}")
    w.node_spec(node)
    w.ensure_applied(hold=True)
    try:
        w.wait_for(f"{rl.MODEL} received the first request of {node}",
                   lambda: w.doubles[rl.MODEL].count() >= 1)
        rl.register(w, role, rl.role_spec(w, m, recovery=True))
        note_marker(w, role, n, m)
    finally:
        w.release_model()
    w.settle()


@then('every request of "{node:Name}" carries marker "{m:Name}" and none carries marker "{m2:Name}"')
def requests_marker_not_other(context, node, m, m2):
    w = context.world
    asked = rl.attempts_asking(w, node)
    assert len(asked) >= 2, (f"{rl.MODEL} received requests of {len(asked)} attempt of {node}, "
                             f"{asked}; the scenario needs its first and its second")
    got = rl.mine(w, node)
    bare = [e["n"] for e in got if not rl.carries_marker(w, e, m)]
    other = [e["n"] for e in got if w.marker(m2) in rl.instructions_of(e)]
    assert not bare and not other, (
        f"of the requests of {node}, {bare} do not carry marker {m} and {other} carry marker {m2}: "
        f"the instructions of the last are {rl.instructions_of(got[-1])[:200]!r}")


@then('the job\'s admission names "{ref:Name}" and the node as resolved')
def admission_names_role(context, ref):
    w = context.world
    node = w.node_name
    role, _, version = ref.partition("@")
    if not version.isdigit():
        raise AssertionError(f"{ref} names no version")
    marker = marker_of(w, role, int(version))
    others = [m for (r, v), m in rl.state(w).get("markers", {}).items()
              if r == role and v != int(version)]
    a = rl.admitted_node(w, node)
    problems = []
    if rl.bare(a.get("role")) != ref:
        problems.append(f"its role is {a.get('role')!r}, not {ref}")
    if rl.name_only(a.get("model")) != rl.MODEL:
        problems.append(f"its model is {a.get('model')!r}, not the Role's {rl.MODEL}")
    if [rl.name_only(t) for t in a.get("tools") or []] != ["probe-reads"]:
        problems.append(f"its tools are {a.get('tools')!r}, not the Role's probe-reads")
    doc = rl.resolved_declaration(w, a.get("resolved"), f"the admitted node {node}")
    problems += [f"the node as resolved: {p}" for p in
                 rl.resolution_problems(w, doc, node, marker, others[0] if others else None)]
    in_job = rl.bare(w.node_info(node).get("role"))
    if in_job != ref:
        problems.append(f"view(show='state') gives {node} the role {in_job!r}, not {ref}")
    assert not problems, f"the admitted record's node {node}: " + "; ".join(problems)


# --- BS-325: a node completed by its Role is admitted as a declared one


def submit_job(w):
    """As "\"…\" is submitted" does (test/steps/jobs.py): the answer is kept, and a job admitted
    runs until its node ends, so that a wrong admission is seen for what it did."""
    w.complete_nodes()
    w.script_model()
    got = w.submit([w.job_manifest()])[0]
    rl.state(w)["answer"] = {"object": got}
    w.job_id = got.get("job") if got.get("outcome") == "admitted" else None
    if w.job_id:
        w.on_admitted(w.api)
        w.settle()


@when('a job whose node names the Role "{role:Name}" is submitted')
def job_naming_role(context, role):
    """A Role that is not registered: its refusal is `role-not-found`."""
    w = context.world
    if role in rl.state(w)["versions"]:
        raise AssertionError(f"{role} is registered, so it can be found")
    rl.naming(w, NODE, role)
    rl.state(w)["expect"] = ["role-not-found"]
    submit_job(w)


@when('a job whose node names a Role that declares no model, and declares none itself is submitted')
def job_naming_bare_role(context):
    """`modelless`, which declares instructions and an output contract and no model: its node, as
    resolved, lacks the model, `role-incomplete`."""
    w = context.world
    rl.register(w, rl.BARE, rl.role_spec(w, "M-bare", model=None, tools=None))
    rl.naming(w, NODE, rl.BARE)
    rl.state(w)["expect"] = ["role-incomplete", "model"]
    submit_job(w)


@when('a job whose node is a program and names the Role "{role:Name}" is submitted')
def program_naming_role(context, role):
    """Refused by the schema (FS-392): `role` requires `executes: agent`, so its reason may name
    either field; it must name the node."""
    w = context.world
    of_role(w, role)
    rl.node(w, NODE)
    spec = w.program(NODE)
    spec["role"] = role
    rl.state(w)["expect"] = []
    submit_job(w)


@then('the job is rejected, the reason naming the node')
def job_rejected_naming_node(context):
    w = context.world
    answer = rl.state(w).get("answer") or {}
    if "object" not in answer:
        raise AssertionError("no job was submitted before this step")
    problem = rl.rejection_problems(answer["object"], NODE, rl.state(w)["expect"])
    assert not problem, problem


# --- BS-326: a created node naming a Role


@given('"{node:Name}" may grow, granted "{tool:Name}"')
def may_grow_granted(context, node, tool):
    """Area 4.4's growing node, an agent on tm granted `tool` (ARCHITECTURE.md, "drome's API, from
    area 8.1", "For the test session")."""
    w = context.world
    rl.ensure_doubles(w, [tool], rl.MODEL)
    rl.node(w, node)
    if node != w.node_name:
        raise AssertionError(f"{node} is not the scenario's node, {w.node_name}")
    spec = gr.grower(w, node, gr.ALLOWANCE)
    spec.update({"tools": [tool], "model": rl.MODEL})


@when('"{owner:Name}" creates "{a:Name}" naming the Role "{ra:Name}" and "{b:Name}" naming the '
      'Role "{rb:Name}"')
def creates_two_naming_roles(context, owner, a, ra, b, rb):
    """`owner`'s model calls drome_create for `a`, then for `b`, each declaring its task and its
    Role alone; the job runs until `owner` has ended."""
    w = context.world
    if owner != w.node_name:
        raise AssertionError(f"{owner} is not the scenario's growing node")
    of_role(w, ra), of_role(w, rb)
    decls = [{"name": name, "executes": "agent", "role": role,
              "task": f"A node {name} created at run time by a behaviour test of drome."}
             for name, role in ((a, ra), (b, rb))]
    g = gr.state(w)
    for d in decls:
        g["decls"][d["name"]] = d
    gr.script(w, owner, [gr.create(d) for d in decls])
    g["asked"] = [a, b]
    g["names"] = []
    w.ensure_applied()
    gr.answered(w, [a, b])
    w.settle()


@then('"{child:Name}" is admitted, and every request of "{node:Name}" carries marker "{m:Name}"')
def created_admitted_with_marker(context, child, node, m):
    w = context.world
    if node != child:
        raise AssertionError(f"the step names {child} and then {node}")
    rec = gr.created(w, child)["body"]
    decl = gr.state(w)["decls"].get(child) or {}
    want = decl.get("role")
    problems = []
    if rl.name_only(rec.get("role")) != want or "@" not in str(rec.get("role")):
        problems.append(f"its created record names the role {rec.get('role')!r}, not {want} at a "
                        "version")
    if not rec.get("resolved"):
        problems.append(f"its created record names no declaration as resolved: {rec}")
    assert not problems, f"{child}: " + "; ".join(problems)
    w.wait_for(f"a request of {child} at {rl.MODEL}", lambda: rl.requests_of(w, child))
    got = rl.mine(w, child)
    bare = [e["n"] for e in got if not rl.carries_marker(w, e, m)]
    assert not bare, (f"requests {bare} of {child} do not carry marker {m} in their instructions: "
                      f"{rl.instructions_of(got[0])[:200]!r}")


# --- BS-327: who writes a Role


@when('the owner submits a new version of the Role "{role:Name}"')
def owner_submits_role(context, role):
    w = context.world
    of_role(w, role)
    rl.submit(w, role, rl.role_spec(w, "M-owner"))


@when('a member permitted to declare Roles submits a new version of the Role "{role:Name}"')
def member_submits_role(context, role):
    w = context.world
    of_role(w, role)
    w.members_with({rl.MEMBER: (["Role"], ["*"], None)})
    rl.submit(w, role, rl.role_spec(w, "M-member"), user=rl.MEMBER)


@when('the scheduling agent submits a new version of the Role "{role:Name}"')
def agent_submits_role(context, role):
    """`sa`, a member whose kinds list `Job` alone, as the scheduling agent is (area 5.1)."""
    w = context.world
    of_role(w, role)
    w.members_with({rl.AGENT: (["Job"], ["*"], None)})
    rl.submit(w, role, rl.role_spec(w, "M-agent"), user=rl.AGENT)


def submitted(w):
    answer = rl.state(w).get("answer")
    if not answer or "user" not in answer:
        raise AssertionError("no Role was submitted before this step")
    return answer


def listed_versions(w, name):
    return [str(v.get("version")) for v in rl.role_record(w, name)["versions"]]


@then("the Role is registered")
def role_is_registered(context):
    w = context.world
    s = submitted(w)
    o, name, user = s["object"], s["name"], s["user"]
    assert o.get("outcome") == "registered", (
        f"drome answered the Role {name} of {rl.user_of(w, user)} {o.get('outcome')!r}, with the "
        f"reasons {o.get('reasons')!r}; the scenario expects it registered")
    record = rl.role_record(w, name)
    want = [str(v) for v in rl.state(w)["versions"][name]]
    got = [str(v.get("version")) for v in record["versions"]]
    assert got == want, f"client.role({name}) lists the versions {got}, not {want}, oldest first"
    by = record["versions"][-1].get("by")
    assert by == rl.user_of(w, user), (f"client.role({name}) names {by!r} as the author of its "
                                       f"newest version, not {rl.user_of(w, user)}")


@then("the Role is refused")
def role_is_refused(context):
    w = context.world
    s = submitted(w)
    o, name, user = s["object"], s["name"], s["user"]
    assert o.get("outcome") == "refused" and o.get("reasons"), (
        f"drome answered the Role {name} of {user} {o.get('outcome')!r}, with the reasons "
        f"{o.get('reasons')!r}; the scenario expects it refused, with a reason")
    text = rl.reasons_text(o)
    assert "kind-not-permitted" in text, (
        f"drome refused the Role {name} of {user} with the reasons {o.get('reasons')!r}, which do "
        "not name kind-not-permitted")
    want = [str(v) for v in rl.state(w)["versions"][name]]
    got = listed_versions(w, name)
    assert got == want, f"client.role({name}) lists the versions {got}, not {want}, after the refusal"

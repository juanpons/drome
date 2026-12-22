# SPDX-License-Identifier: Apache-2.0
"""Deleting an object (BEHAVIOUR-SPECS.md, 5.29, BS-833 to BS-841; ARCHITECTURE.md, "What drome
holds, from areas 5.28 to 5.30"): one `delete` for ten kinds by a Dataset's rules, a Secret's
values and a Conversation's messages erased, approvals and kept state ended, a Schedule deleted
once cancelled, and no delete of a Job. A Project's delete (batch project-delete, BS-979 to BS-983)
is asked by this module's step and judged in steps/project_deletes.py.

How the objects are made, how each surface is asked and what is searched are in
test/support/object_deletes.py and test/support/listings.py.

- **"It"** is the object the scenario's last Given put in a project.
- **"Marked deleted at that time"**: a version reads with `deleted`, `{"at"}`, a time between the
  wall clock just before the delete that ended it was asked and just after it answered.
- **"Reads as before"** compares drome's read of the object, as the owner, with the one a step
  kept before the deletes were asked.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import dataset_deletes as dd  # noqa: E402
from support import listings as ls  # noqa: E402
from support import object_deletes as od  # noqa: E402
from support import objects as ob  # noqa: E402
from support import types  # noqa: E402,F401

OWNER = od.OWNER


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def note(w, **kw):
    od.state(w).setdefault("noted", {}).update(kw)


def noted(w, key):
    got = od.state(w).get("noted", {})
    if key not in got:
        raise AssertionError(f"the scenario made no {key} before this step")
    return got[key]


def start(w):
    od.require(w)
    ls.members(w)


# --- BS-833: what a project holds, of each kind


@given('"{project:Name}" holds the Tool "{name:Name}" at versions {a:d} and {b:d}')
def holds_tool(context, project, name, a, b):
    start(context.world)
    od.hold_tool(context.world, project, name)


@given('"{project:Name}" holds the Check "{name:Name}" at versions {a:d} and {b:d}')
def holds_check(context, project, name, a, b):
    start(context.world)
    od.hold_check(context.world, project, name)


@given('"{project:Name}" holds the Policy "{name:Name}" at versions {a:d} and {b:d}')
def holds_policy(context, project, name, a, b):
    start(context.world)
    od.hold_policy(context.world, project, name)


@given('"{project:Name}" holds the Secret "{name:Name}" at versions {a:d} and {b:d}')
def holds_secret(context, project, name, a, b):
    start(context.world)
    od.hold_secret(context.world, project, name)


@given('"{project:Name}" holds the Conversation "{name:Name}" on drome\'s own agora')
def holds_conversation(context, project, name):
    start(context.world)
    od.hold_conversation(context.world, project, name)


@given('"{project:Name}" holds the Role "{name:Name}" at versions {a:d} and {b:d}')
def holds_role(context, project, name, a, b):
    start(context.world)
    od.hold_role(context.world, project, name)


@given('"{project:Name}" holds the Template "{name:Name}" at versions {a:d} and {b:d}')
def holds_template(context, project, name, a, b):
    start(context.world)
    od.hold_template(context.world, project, name)


@given('"{project:Name}" holds the Dataset "{name:Name}" holding {items:d} items in {versions:d} versions')
def holds_dataset(context, project, name, items, versions):
    start(context.world)
    od.hold_dataset(context.world, project, name, items, versions)


@given('"{project:Name}" holds the cancelled Schedule "{name:Name}"')
def holds_cancelled_schedule(context, project, name):
    start(context.world)
    od.hold_schedule(context.world, project, name)


@when('"{who:Name}" deletes it through the CLI, through the MCP server, through the API and through the Python '
      'client, applying it again between')
def deletes_on_every_surface(context, who):
    w = context.world
    the("user", who, OWNER)
    start(w)
    rec = od.last(w)
    surfaces = (ls.CLI, ls.MCP, ls.API, ls.LIB)
    for i, surface in enumerate(surfaces):
        od.delete_round(w, rec, surface)
        if i + 1 < len(surfaces):
            od.apply_next(w, rec)
            if rec["ready"]:
                rec["ready"]()
    note(w, it=rec["name"])


def rounds(w):
    got = od.state(w)["rounds"]
    if not got:
        raise AssertionError("the scenario deleted nothing on every surface")
    return got


@then('each answer names it, its kind, its latest version and a time')
def each_answer_names(context):
    w = context.world
    rec = od.obj(w, noted(w, "it"))
    problems = []
    for r in rounds(w):
        problems += [f"through {r['surface']}, {p}"
                     for p in od.answer_problems(r["got"], rec["kind"], rec["name"], r["latest"])]
    ls.no_problems(f"the deletes of the {rec['kind']} {rec['name']}", problems)


@then('after each delete it reads at every version applied before, marked deleted at that time')
def each_version_marked(context):
    w = context.world
    rec = od.obj(w, noted(w, "it"))
    problems = []
    for r in rounds(w):
        for v in r["versions"]:
            if "reads" not in r:
                break
            problems += od.marked_problems(f"after the delete through {r['surface']}, version {v}",
                                           r["reads"][v], r["ended"][v])
    ls.no_problems(f"the reads of the {rec['kind']} {rec['name']}", problems)


@then('after each delete listing the objects leaves it out, and with all gives it marked deleted')
def each_listing(context):
    w = context.world
    rec = od.obj(w, noted(w, "it"))
    problems = []
    for r in rounds(w):
        if "reads" not in r:
            continue
        where = f"after the delete through {r['surface']}"
        if r["plain"] is not None:
            problems.append(f"{where}, the listing holds it: {r['plain']}")
        if r["all"] is None:
            problems.append(f"{where}, the listing with all does not hold it")
        else:
            if r["all"].get("version") != r["latest"]:
                problems.append(f"{where}, the listing with all gives it at version {r['all'].get('version')!r}, "
                                f"not {r['latest']}")
            problems += ls.deleted_problems(f"{where}, its entry with all", r["all"].get("deleted"),
                                            r["ended"][r["latest"]])
    ls.no_problems(f"the listings of the {rec['kind']} {rec['name']}", problems)


# --- BS-834: the next version, and no delete of a Dataset's own


@given('"{project:Name}" holds the Model "{model:Name}" at versions {a:d} and {b:d}, and the Dataset "{name:Name}" '
       'holds {items:d} items in {versions:d} versions')
def holds_model_and_dataset(context, project, model, a, b, name, items, versions):
    w = context.world
    start(w)
    od.hold_dataset(w, project, name, items, versions)
    od.hold_model(w, project, model)


def deletes(context, who, kind, name, surface):
    """`who` deletes the `kind` `name`: an object the scenario keeps in its project, a Project by its
    own name, a Job by its name in `pa`."""
    w = context.world
    od.require(w)
    held = od.state(w)["objects"].get(name)
    if held is None and kind == "Model" and (ls.PA, name) in ob.state(w)["held"]:
        held = od.adopt_model(w, ls.PA, name, [1])
    if held is not None and held["kind"] == kind:
        return od.delete_held(w, who, surface, held)
    project = None if kind == "Project" or who != OWNER else ls.PA
    return od.delete(w, who, surface, kind, name, project)


for _surface in ls.SURFACES:
    when(f'"{{who:Name}}" deletes the {{kind:Word}} "{{name:Name}}" through {_surface}')(
        lambda context, who, kind, name, surface=_surface: deletes(context, who, kind, name, surface))


@when('"{who:Name}" deletes the Model "{name:Name}" through the CLI and applies "{again:Name}" again')
def deletes_and_applies_again(context, who, name, again):
    w = context.world
    the("object applied again", again, name)
    od.made(w, deletes(context, who, "Model", name, ls.CLI))
    od.apply_next(w, od.obj(w, name))


@then('listing the objects gives "{name:Name}" at version {v:d}, not marked deleted')
def listed_live(context, name, v):
    w = context.world
    rec = od.obj(w, name)
    e = od.listed(w, rec, False)
    problems = [] if e is not None else ["the listing does not hold it"]
    if e is not None and e.get("version") != v:
        problems.append(f"its version is {e.get('version')!r}, not {v}")
    if e is not None and "deleted" in e:
        problems.append(f"it is marked deleted: {e['deleted']!r}")
    ls.no_problems(f"the {rec['kind']} {name}, applied again", problems)


@then('reading "{name:Name}" at version {a:d} and at version {b:d} still gives each marked deleted')
def read_still_deleted(context, name, a, b):
    w = context.world
    rec = od.obj(w, name)
    problems = []
    for v in (a, b):
        if v not in rec["ended"]:
            raise AssertionError(f"no delete ended version {v} of {name}: {sorted(rec['ended'])}")
        problems += od.marked_problems(f"version {v}", od.read(w, rec, v), rec["ended"][v])
    ls.no_problems(f"the reads of the {rec['kind']} {name}", problems)


@then('"{command:Name}" is refused as a command drome does not have')
def no_such_command(context, command):
    w = context.world
    od.require(w)
    words = command.split()
    the("program", words[0], "drome")
    got = od.oa.cli(w, OWNER, *words[1:])
    doc = got["json"] if isinstance(got["json"], dict) else ls.first_json(got["stdout"], got["stderr"])
    assert got["status"] not in (0, 1, 3) and not (isinstance(doc, dict) and "erased" in doc), (
        f"`{command}` exited {got['status']} and printed {got['stdout'][-300:]!r} {got['stderr'][-300:]!r}; "
        "the scenario expects a usage error, the CLI's own, as for a command it does not have")


@then('the MCP server lists no tool "{tool:Name}"')
def no_such_tool(context, tool):
    w = context.world
    od.require(w)
    tools = od.mcp_tools(w)
    assert tool not in tools, f"the MCP server lists the tool {tool}, among {tools}"


@then('"{request:Name}" is answered {status:d}, and "{name:Name}" holds {items:d} items in {versions:d} versions')
def no_such_route(context, request, status, name, items, versions):
    w = context.world
    od.require(w)
    method, path = request.split(" ", 1)
    got, answer = od.raw_status(w, method, path)
    problems = [] if got == status else [f"{request} was answered {got}, {str(getattr(answer, 'body', ''))[:200]!r}, "
                                         f"not {status}"]
    problems += dd.holds_problems(w, name, items, versions)
    ls.no_problems(f"{request}, and {name}", problems)


# --- BS-835: an object in use


@given('a job held running has a node on the Model "{model:Name}", and the active Schedule "{s:Name}" names '
       '"{model2:Name}" in its job')
def model_in_use(context, model, s, model2):
    w = context.world
    the("Model the Schedule names", model2, model)
    start(w)
    ls.model(w, ls.PA, model)
    od.keep(w, "Model", model, ls.PA, None, versions=[1])
    ls.apply_schedule(w, s, ls.PA, model_name=model)
    od.keep(w, "Schedule", s, ls.PA, None, versions=list(ls.schedule(w, s)["versions"]))
    job = ls.held_job(w, "j-held", ls.PA, model_name=model)
    note(w, held=job["job"], model=model)


@given('the Project "{project:Name}" names the Policy "{policy:Name}" as its policy')
def project_policy(context, project, policy):
    w = context.world
    start(w)
    od.hold_policy(w, project, policy, count=1)
    od.project_names_policy(w, project, policy)


@when('"{who:Name}" deletes the Model "{model:Name}", the Policy "{policy:Name}" and the Check "{check:Name}" of the '
      'project "{project:Name}" through the CLI')
def deletes_three(context, who, model, policy, check, project):
    w = context.world
    od.require(w)
    od.keep(w, "Check", check, project, None, versions=[1])
    three = [od.obj(w, n) for n in (model, policy, check)]
    note(w, three=[r["name"] for r in three], before={r["name"]: od.read(w, r) for r in three})
    for r in three:
        od.delete_held(w, who, ls.CLI, r)


def delete_of(w, name):
    return od.deletes_of(w, name)[-1]


@then('the delete of "{name:Name}" is refused "{code:Name}", naming the job and "{s:Name}"')
def refused_naming_job(context, name, code, s):
    w = context.world
    got = delete_of(w, name)
    ls.no_problems(f"the delete of {name}, {ls.text_of(got)[:400]}",
                   ls.refusal_problems(got, code, noted(w, "held"), s))


@then('the delete of "{name:Name}" is refused "{code:Name}", naming "{what:Name}"')
def refused_naming(context, name, code, what):
    got = delete_of(context.world, name)
    ls.no_problems(f"the delete of {name}, {ls.text_of(got)[:400]}", ls.refusal_problems(got, code, what))


@then('the delete of "{name:Name}" is refused "{code:Name}"')
def refused(context, name, code):
    got = delete_of(context.world, name)
    ls.no_problems(f"the delete of {name}, {ls.text_of(got)[:400]}", ls.refusal_problems(got, code))


@then('each of the three reads as before, not marked deleted')
def three_as_before(context):
    w = context.world
    before = noted(w, "before")
    problems = []
    for name in noted(w, "three"):
        now = od.read(w, od.obj(w, name))
        if now != before[name]:
            problems.append(f"{name} read {json.dumps(before[name])[:300]} before, and reads "
                            f"{json.dumps(now)[:300]}")
        elif now["refused"] or "deleted" in (now["answer"] or {}):
            problems.append(f"{name} reads {json.dumps(now['answer'])[:300]}")
    ls.no_problems("the three objects", problems)


@when('the job finishes, "{who:Name}" cancels "{s:Name}" and deletes the Model "{model:Name}" through the CLI')
def finishes_cancels_deletes(context, who, s, model):
    w = context.world
    the("user", who, OWNER)
    job = noted(w, "held")
    ls.release(w)
    ls.wait("the outcome of the job held running", lambda: ls.final(w, job))
    ls.cancel_schedule(w, s)
    od.made(w, od.delete_held(w, who, ls.CLI, od.obj(w, model)))


@then('"{name:Name}" reads marked deleted')
def reads_deleted(context, name):
    w = context.world
    rec = od.obj(w, name)
    got = od.deletes_of(w, name)[-1]
    ls.no_problems(f"the {rec['kind']} {name}",
                   od.marked_problems("its read", od.read(w, rec), (got["asked"], got["answered"])))


# --- BS-836: no job names a deleted object


@given('the Check "{name:Name}" has versions {a:d} and {b:d}, and "{who:Name}" has deleted it')
def check_deleted(context, name, a, b, who):
    w = context.world
    the("user", who, OWNER)
    start(w)
    rec = od.hold_check(w, ls.PA, name)
    od.made(w, od.delete_held(w, OWNER, ls.LIB, rec))


@when('"{who:Name}" applies a job whose node\'s contract names "{ref:Name}"')
def applies_job_naming(context, who, ref):
    w = context.world
    the("user", who, od.MEMBER)
    od.require(w)
    m = od.job_naming(w, "j-naming", ls.PA, ref)
    note(w, applied=("Job", m["metadata"]["name"], od.apply_as_member(w, m)))


@when('"{who:Name}" applies a Schedule whose job\'s node names "{ref:Name}"')
def applies_schedule_naming(context, who, ref):
    w = context.world
    the("user", who, od.MEMBER)
    od.require(w)
    m = od.schedule_naming(w, "s-naming", ls.PA, ref)
    note(w, applied=("Schedule", m["metadata"]["name"], od.apply_as_member(w, m)))


@then('it is refused with a reason naming "{name:Name}" and "{word:Name}", and nothing is admitted or registered')
def refused_naming_deleted(context, name, word):
    w = context.world
    kind, applied, o = noted(w, "applied")
    text = json.dumps(o, ensure_ascii=False)
    problems = []
    if o.get("outcome") in ("admitted", "registered") or o.get("job"):
        problems.append(f"drome answered it {o.get('outcome')!r}")
    problems += [f"its answer does not name {t}" for t in (name, word) if not ls.names(text, t)]
    if kind == "Schedule" and not ls.read_as_owner(w, kind, applied, project=ls.PA)["refused"]:
        problems.append(f"the Schedule {applied} is registered")
    ls.no_problems(f"the {kind} {applied}, answered {text[:400]}", problems)


# --- BS-837: a Secret's values


@given('the Secret "{name:Name}" has versions {a:d} and {b:d}, each a value of {n:d} random characters')
def secret_versions(context, name, a, b, n):
    w = context.world
    start(w)
    od.hold_secret(w, ls.PA, name, n)


@then('a search of drome\'s state, its store and its logs finds neither value')
def search_finds_no_value(context):
    w = context.world
    rec = od.obj(w, od.last_delete(w)["name"])
    od.made(w, od.last_delete(w))
    problems = []
    for version, forms in od.value_encodings(w, rec["name"]).items():
        found = od.files_holding(w, forms)
        if found:
            problems.append(f"the value of version {version} is in {sorted({f for fs in found.values() for f in fs})}")
    ls.no_problems(f"the search for the values of the Secret {rec['name']}", problems)


@then('reading "{name:Name}" at version {a:d} and at version {b:d} gives each marked deleted, with no value')
def secret_reads_deleted(context, name, a, b):
    w = context.world
    rec = od.obj(w, name)
    forms = od.value_encodings(w, name)
    problems = []
    for v in (a, b):
        got = od.read(w, rec, v)
        problems += od.marked_problems(f"version {v}", got, rec["ended"].get(v) or (0, 0))
        text = json.dumps(got["answer"], ensure_ascii=False)
        if any(f in text for f in forms.get(v, [])) or "value" in ((got["answer"] or {}).get("spec") or {}):
            problems.append(f"the read of version {v} holds a value")
    ls.no_problems(f"the reads of the Secret {name}", problems)


# --- BS-838: a Conversation's messages


@given('the Conversation "{name:Name}" on drome\'s own agora, holding {n:d} messages')
def conversation_own(context, name, n):
    w = context.world
    od.require(w)
    od.conversation_on_own_agora(w, name, n)


@given('the Conversation "{name:Name}" at an agora of its own, which has been stopped, holding {n:d} messages')
def conversation_stopped(context, name, n):
    w = context.world
    od.require(w)
    od.conversation_on_stopped_agora(w, name, n)


def conversation_delete(w):
    got = od.last_delete(w)
    return od.obj(w, got["name"]), od.made(w, got)


@then('the answer gives the agora as "{how:Name}", with {n:d} messages, each of which the agora answers as erased')
def agora_erased(context, how, n):
    w = context.world
    rec, doc = conversation_delete(w)
    text = json.dumps(doc, ensure_ascii=False)
    problems = []
    agora = doc.get("agora")
    if not (agora == how or (isinstance(agora, dict) and how in agora.values())):
        problems.append(f"it gives the agora as {agora!r}, not {how}")
    counts = [doc.get("messages")] + (list(agora.values()) if isinstance(agora, dict) else [])
    if n not in [c for c in counts if isinstance(c, int) and not isinstance(c, bool)]:
        problems.append(f"it does not count {n} messages: {text[:300]}")
    msgs = {m.get("seq"): m for m in od.own_agora_messages(w, rec) if isinstance(m, dict)}
    for seq in rec["seqs"]:
        m = msgs.get(seq)
        if m is None or not m.get("erased") or "text" in m:
            problems.append(f"the agora answers the number {seq} as {m!r}, not erased with no text")
    ls.no_problems(f"the delete of the Conversation {rec['name']}, answered {text[:300]}", problems)


@then('the answer gives the agora as "{how:Name}", naming the endpoint of "{name:Name}"')
def agora_not_reached(context, how, name):
    w = context.world
    rec, doc = conversation_delete(w)
    the("Conversation", name, rec["name"])
    text = json.dumps(doc, ensure_ascii=False)
    agora = doc.get("agora")
    problems = []
    if not (agora == how or (isinstance(agora, dict) and how in agora.values())):
        problems.append(f"it gives the agora as {agora!r}, not {how}")
    if rec["endpoint"] not in text:
        problems.append(f"it does not name the endpoint {rec['endpoint']}")
    ls.no_problems(f"the delete of the Conversation {name}, answered {text[:300]}", problems)


@then('"{name:Name}" reads marked deleted, and reading its messages is refused, naming "{name2:Name}" and '
      '"{word:Name}"')
def conversation_reads_deleted(context, name, name2, word):
    w = context.world
    the("Conversation named", name2, name)
    rec = od.obj(w, name)
    got = od.deletes_of(w, name)[-1]
    problems = od.marked_problems("its read", od.read(w, rec), (got["asked"], got["answered"]))
    msgs = ob.client_call(w, OWNER, "messages", name)
    answer = dict(msgs, surface="the client", who=OWNER)
    problems += [f"reading its messages: {p}" for p in ls.refusal_problems(answer, word, name2)]
    ls.no_problems(f"the Conversation {name}", problems)


@then('drome holds none of the {n:d} messages\' texts')
def holds_no_text(context, n):
    w = context.world
    rec, _ = conversation_delete(w)
    the("number of messages", n, len(rec["texts"]))
    found = od.files_holding(w, rec["texts"])
    assert not found, (f"drome still holds the texts of {len(found)} of the {n} messages of {rec['name']}: "
                       f"{sorted({f for fs in found.values() for f in fs})}")


# --- BS-839: approvals and kept state


@given('"{who:Name}" has approved the outside Model "{model:Name}" for "{project:Name}"')
def approved_outside_model(context, who, model, project):
    w = context.world
    the("user", who, OWNER)
    od.require(w)
    od.approve_outside_model(w, model, project)
    note(w, approved_for=project)


@given('one call of the started Tool "{tool:Name}" has left {kib:d} KiB under one state key')
def tool_left_state(context, tool, kib):
    w = context.world
    od.require(w)
    od.started_tool_with_state(w, tool, kib)


@when('"{who:Name}" deletes the Model "{model:Name}" and the Tool "{tool:Name}" through the CLI')
def deletes_model_and_tool(context, who, model, tool):
    w = context.world
    od.require(w)
    for name in (model, tool):
        od.made(w, od.delete_held(w, who, ls.CLI, od.obj(w, name)))


@then('the approvals hold none of "{name:Name}", and with all hold it as ended, "{why:Name}", at the time of the '
      'delete')
def approvals_ended(context, name, why):
    w = context.world
    got = od.deletes_of(w, name)[-1]
    standing = [r for r in od.approvals(w) if r.get("name") == name]
    ended = [r for r in od.approvals(w, all_=True) if r.get("name") == name]
    problems = [] if not standing else [f"the approvals hold {standing}"]
    if len(ended) != 1:
        problems.append(f"the approvals with all hold {len(ended)} of it: {ended}")
    else:
        e = ended[0].get("ended")
        if not isinstance(e, dict) or e.get("why") != why:
            problems.append(f"it is ended {e!r}, not as {why}")
        else:
            problems += ls.at_problems("its end", e.get("at"), got["asked"], got["answered"])
    ls.no_problems(f"the approvals of {name}", problems)


@then('a Model applied as "{name:Name}" with the same spec is not approved')
def applied_again_not_approved(context, name):
    w = context.world
    rec = od.obj(w, name)
    od.apply_next(w, rec)
    standing = [r for r in od.approvals(w) if r.get("name") == name]
    problems = [] if not standing else [f"the approvals hold {standing}"]
    project = noted(w, "approved_for")
    o = ls.ex.submit(w, ls.ex.job_doc(w, "j-after", project, [(ls.NODE, ls.ex.agent(name))]))
    if o.get("outcome") == "admitted":
        problems.append(f"a job of {project} naming it is admitted")
    ls.no_problems(f"the Model {name}, applied again at version {rec['versions'][-1]}", problems)


@then('no state of "{tool:Name}" is on drome\'s host')
def no_state_left(context, tool):
    w = context.world
    rec = od.obj(w, tool)
    left = sorted(od.state_entries(w) - rec["state_before"])
    assert not left, f"the state of the started Tool {tool} is still under drome's state: {left}"


# --- BS-840: a Schedule, deleted once cancelled


@given('the active Schedule "{s:Name}" has fired twice')
def schedule_fired_twice(context, s):
    w = context.world
    start(w)
    ls.apply_schedule(w, s, ls.PA)
    for _ in range(2):
        ls.fire(w, s, finish=True)
    od.keep(w, "Schedule", s, ls.PA, lambda version: ls.apply_schedule(w, s, ls.PA)["versions"][-1],
            versions=list(ls.schedule(w, s)["versions"]))


@when('"{who:Name}" deletes the Schedule "{s:Name}" through the CLI, cancels it, deletes it again, applies '
      '"{again:Name}" again and it fires')
def schedule_round(context, who, s, again):
    w = context.world
    the("user", who, OWNER)
    the("Schedule applied again", again, s)
    od.require(w)
    rec = od.obj(w, s)
    first = od.delete_held(w, who, ls.CLI, rec)
    ls.cancel_schedule(w, s)
    job = ls.schedule(w, s)["firings"].get(2)
    before = ls.job_state(w, job)
    second = od.delete_held(w, who, ls.CLI, rec)
    after = ls.job_state(w, job)
    was = rec["versions"][-1]
    version = od.apply_next(w, rec)
    view = ls.schedule_view(w, s)
    firing = ls.fire(w, s, finish=True)
    note(w, first=first, second=second, job=job, before=before, after=after, was=was, version=version,
         view=view, firing=firing)


@then('the first delete is refused "{code:Name}", its reason naming "{word:Name}"')
def first_delete_refused(context, code, word):
    got = noted(context.world, "first")
    ls.no_problems(f"the delete of the active Schedule, {ls.text_of(got)[:300]}", ls.refusal_problems(got, code, word))


@then('the second deletes it, and the job of its firing {n:d} reads as before the delete')
def second_deletes(context, n):
    w = context.world
    the("firing", n, 2)
    od.made(w, noted(w, "second"))
    before, after = noted(w, "before"), noted(w, "after")
    assert before == after and before, (
        f"the job of firing {n}, {noted(w, 'job')}, read {json.dumps(before)[:400]} before the delete, and "
        f"{json.dumps(after)[:400]} after it")


@then('the new "{s:Name}" takes the next version and is "{state:Name}"')
def new_schedule(context, s, state):
    w = context.world
    problems = []
    if noted(w, "version") != noted(w, "was") + 1:
        problems.append(f"it is at version {noted(w, 'version')}, after {noted(w, 'was')}")
    if noted(w, "view").get("state") != state:
        problems.append(f"its state is {noted(w, 'view').get('state')!r}, not {state}")
    ls.no_problems(f"the Schedule {s}, applied again", problems)


@then('its first firing is numbered {n:d}')
def first_firing_numbered(context, n):
    f = noted(context.world, "firing")
    assert f.get("firing") == n, f"the firing of the Schedule applied again is numbered {f.get('firing')!r}, not {n}"


# --- BS-841: only the owner, and a Job is not deleted


@given('"{project:Name}" holds the Model "{model:Name}", and the job "{job:Name}" has finished')
def model_and_finished_job(context, project, model, job):
    w = context.world
    start(w)
    od.hold_model(w, project, model, count=1)
    done = ls.finished_job(w, job, project)
    note(w, as_before={"model": (model, od.read(w, od.obj(w, model))),
                       "project": (project, as_project(w, project)),
                       "job": (job, ls.job_state(w, done["job"]))})


def as_project(w, name):
    got = ls.project_read(w, name)
    return {k: got.get(k) for k in ("name", "version", "spec")}


@then('the delete is refused "{code:Name}", its reason naming "{word:Name}"')
def last_refused_naming(context, code, word):
    got = od.last_delete(context.world)
    ls.no_problems(f"the delete through {got['surface']}, {ls.text_of(got)[:300]}",
                   ls.refusal_problems(got, code, word))


@then('"{model:Name}", "{project:Name}" and "{job:Name}" read as before')
def read_as_before(context, model, project, job):
    w = context.world
    before = noted(w, "as_before")
    the("objects", (model, project, job), tuple(before[k][0] for k in ("model", "project", "job")))
    now = {"model": od.read(w, od.obj(w, model)), "project": as_project(w, project),
           "job": ls.job_state(w, ls.job(w, job)["job"])}
    problems = [f"the {k} {before[k][0]} read {json.dumps(before[k][1])[:300]} before, and reads "
                f"{json.dumps(now[k])[:300]}" for k in now if now[k] != before[k][1]]
    ls.no_problems("what the refused deletes left", problems)

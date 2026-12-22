# SPDX-License-Identifier: Apache-2.0
"""The owner asks an endpoint what it serves, and sets a Secret from standard input
(BEHAVIOUR-SPECS.md, 5.10, BS-382 to BS-385; ARCHITECTURE.md, "drome's API, from area 5.10"). How
each surface is reached, and the test model server, are in test/support/skills.py.

- **`pa`** is area 6.1's, declared with `pb` as area 5.9's steps do (support/outside.py); with
  `member-1` a member of `pa` who is not the owner.
- **"Has set the Secret"** declares it into the project through the library, a random 64-character
  value.
- **"The server received …"** reads every `GET /models` the scenario's server recorded, with its
  Authorization: a credential is sent as `Bearer <value>`, as the gateway sends a Model's.
- **BS-385's tool** is `probe-reads` in `shared`, naming the credential `k`, which is resolved in
  the calling project, as BS-221's is; a node of `pa` calls it once, and the call's Authorization is
  read from what probe-reads recorded.
"""
import json
import secrets
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import exports as ex  # noqa: E402
from support import objects as ob  # noqa: E402
from support import outside as oa  # noqa: E402
from support import programs  # noqa: E402
from support import projects as pj  # noqa: E402
from support import schedules as sch  # noqa: E402
from support import skills as sk  # noqa: E402
from support import types  # noqa: E402,F401
from support import views  # noqa: E402

LISTED = ("tm", "tm-big")


def owner_only(who):
    if who != oa.OWNER:
        raise AssertionError(f"the step is about {oa.OWNER}, not {who}")


def project_of(project):
    if project not in (ex.PA, ex.PB):
        raise AssertionError(f"the scenario has no project {project}: {ex.PA}, {ex.PB}")


def random_value(n):
    alphabet = string.ascii_letters + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(n))


# --- the endpoint


@given('a test model server listing the ids "{a:Name}" and "{b:Name}", reached only from drome\'s host')
def server_listing(context, a, b):
    w = context.world
    w.api  # noqa: B018
    sk.server(w, ids=[a, b])
    sk.state(w)["listed"] = [a, b]


@given('a test model server answering {status:d} to "{request}"')
def server_answering_status(context, status, request):
    w = context.world
    if request != "GET /models":
        raise AssertionError(f"the step sets the answer to GET /models, not to {request}")
    w.api  # noqa: B018
    sk.server(w, status=status)


@given('a test model server answering a JSON object with no "{field:Name}"')
def server_answering_no_data(context, field):
    w = context.world
    if field != "data":
        raise AssertionError(f"the step leaves out the list \"data\", not \"{field}\"")
    w.api  # noqa: B018
    sk.server(w, body={"object": "list", "models": [{"id": "tm"}]})


@given("a closed port on drome's host")
def closed_port(context):
    w = context.world
    w.api  # noqa: B018
    sk.closed_port(w)


@given('"{owner:Name}" has set the Secret "{name:Name}" in "{project:Name}"')
def has_set_secret(context, owner, name, project):
    w = context.world
    owner_only(owner)
    project_of(project)
    oa.ensure_projects(w)
    value = pj.random_value()
    w.values[name] = value
    pj.registered(w, pj.OWNER, pj.secret(w, name, project, value))
    ob.secret_held(w, project, name)


def ask(context, who, surface, secret=None, project=None):
    w = context.world
    if project is not None:
        project_of(project)
    if who != oa.OWNER:
        oa.ensure_projects(w, member=who)
    elif project is not None:
        oa.ensure_projects(w)
    sk.ask(w, who, surface, secret, project)


for _surface in sk.SURFACES:
    def _naming_no_secret(context, who, surface=_surface):
        ask(context, who, surface)

    def _naming_secret(context, who, secret, project, surface=_surface):
        ask(context, who, surface, secret, project)

    when(f'"{{who:Name}}" asks the endpoint what it serves through {_surface}, naming no secret')(
        _naming_no_secret)
    when(f'"{{who:Name}}" asks the endpoint what it serves through {_surface}, naming the secret '
         f'"{{secret:Name}}" for "{{project:Name}}"')(_naming_secret)


@then('the answer lists the ids "{a:Name}" and "{b:Name}" with the server\'s body')
def answer_lists(context, a, b):
    w = context.world
    got = sk.last_asked(w)
    if got["refused"]:
        raise AssertionError(f"{sk.not_built(w)}{got['surface']} refused the request: "
                             f"{json.dumps(got['answer'])[:400]}")
    doc = got["answer"] if isinstance(got["answer"], dict) else {}
    ids = [m.get("id") if isinstance(m, dict) else m for m in doc.get("models") or []]
    problems = []
    if ids != [a, b]:
        problems.append(f"it lists the ids {ids}, not {[a, b]}")
    sent = sk.listings(w)
    if not sent:
        problems.append("the server received no request")
    elif doc.get("body") != sent[-1]["body"]:
        problems.append(f"its body is {json.dumps(doc.get('body'))[:200]}, and the server answered "
                        f"{json.dumps(sent[-1]['body'])[:200]}")
    assert not problems, f"{got['surface']} answered {json.dumps(doc)[:400]}: " + "; ".join(problems)


def one_request(w):
    sent = sk.listings(w)
    assert len(sent) == 1, (f"the server received {len(sent)} requests for the one the scenario made: "
                            f"{[(e['path'], e['authorization'] and 'a credential') for e in sent]}")
    return sent[0]


@then('the server received the value of "{name:Name}"')
def received_value(context, name):
    w = context.world
    value = w.values.get(name)
    if value is None:
        raise AssertionError(f"the scenario set no Secret {name}")
    got = one_request(w)
    assert got["authorization"] == f"Bearer {value}", (
        f"the server received the Authorization {str(got['authorization'])[:16]!r}..., not the value of "
        f"{name} as a bearer token")


@then('the server received the header "{header:Name}" with the value "{value:Name}"')
def received_header(context, header, value):
    """Area 5.15 (BS-452): the one request carries the header once, with that value; its name
    read without regard to case, as HTTP reads it."""
    w = context.world
    got = one_request(w)
    found = [v for k, v in got.get("headers") or [] if k.lower() == header.lower()]
    assert found == [value], (
        f"{sk.not_built(w)}the server's GET {got['path']} carried the header {header} "
        f"{found or 'not at all'}, not once with the value {value!r}: its headers are "
        f"{sorted(k for k, _ in got.get('headers') or [])}")


@then("the server received no credential")
def received_no_credential(context):
    w = context.world
    got = one_request(w)
    assert got["authorization"] is None, (
        f"the server received the Authorization {str(got['authorization'])[:16]!r}..., for a request "
        "naming no secret")


@then("the server received no request")
def received_no_request(context):
    w = context.world
    sent = sk.listings(w)
    assert not sent, f"the server received {len(sent)} requests: {[e['path'] for e in sent]}"


@then('the answer does not contain the value of "{name:Name}"')
def answer_without_value(context, name):
    """The endpoint's answer, or in area 5.17 the last list or read of objects (support/objects.py)."""
    w = context.world
    got = ob.last(w) if ob.answered(w) else sk.last_asked(w)
    found = sk.contains_value(got["texts"] + [json.dumps(got["answer"])], w.values[name])
    assert not found, f"{got['surface']} wrote the value of {name}, in {len(found)} of its texts"


@then('the request is refused "{code:Name}"')
def request_refused(context, code):
    """In areas 5.11 and 5.12 (BS-432), the request of a schedule's operation, as area 5.8's and
    5.12's steps ask for it (support/schedules.py)."""
    w = context.world
    if views.in_areas(context):
        sch.assert_asked_refused(w, code)
        return
    sk.refused_with(w, sk.last_asked(w), code)


# --- BS-385: a Secret from standard input


@given('a tool "{tool:Name}" naming the credential "{secret:Name}"')
def tool_naming_credential(context, tool, secret):
    """In `shared`, whose credential is not checked at declaration: the secret is the calling
    project's (ARCHITECTURE.md, "A project's secrets")."""
    w = context.world
    oa.ensure_projects(w)
    w.add_tool(tool, "reads", {"credential": secret})
    sk.state(w)["credential tool"] = (tool, secret)


@when('"{who:Name}" pipes a random {n:d}-character value and "{ending}" to "{command}", twice')
def pipes_twice(context, who, n, ending, command):
    w = context.world
    owner_only(who)
    words = command.split()
    if words[:3] != ["drome", "secret", "set"]:
        raise AssertionError(f"the step pipes to drome secret set, not to {command}")
    if "--project" in words:
        project_of(words[words.index("--project") + 1])
    oa.ensure_projects(w)
    value = random_value(n)
    s = sk.state(w)
    s["value"] = value
    s["secret"] = words[3]
    for _ in range(2):
        sk.secret_set(w, who, words[1:], value.encode() + sk.ending_of(ending))


def set_answers(w):
    got = sk.state(w)["set"]
    if not got:
        raise AssertionError("the scenario set no Secret through the CLI")
    return got


@then('the answers name versions {first:d} and {second:d} of the Secret "{name:Name}" in "{project:Name}"')
def answers_name_versions(context, first, second, name, project):
    w = context.world
    got = set_answers(w)
    problems = []
    for want, g in zip((first, second), got):
        doc = g["answer"] if isinstance(g["answer"], dict) else {}
        if g["status"] != 0:
            problems.append(f"the CLI exited {g['status']}, answering {json.dumps(doc)[:300]}")
        elif (doc.get("name"), doc.get("version"), doc.get("project")) != (name, want, project):
            problems.append(f"it answered {json.dumps(doc)[:300]}, not version {want} of {name} in {project}")
    if len(got) != 2:
        problems.append(f"the CLI was run {len(got)} times, not twice")
    assert not problems, f"{sk.not_built(w)}" + "; ".join(problems)


@then("nothing the CLI wrote contains the value")
def nothing_contains_value(context):
    w = context.world
    got = set_answers(w)
    found = sk.contains_value([t for g in got for t in g["texts"]], sk.state(w)["value"])
    assert not found, f"the CLI wrote the value, in {len(found)} of its outputs"


@then('a node of "{project:Name}" calling "{tool:Name}" sends it the value without the line ending')
def node_sends_value(context, project, tool):
    w = context.world
    project_of(project)
    held = sk.state(w).get("credential tool")
    if not held or held[0] != tool:
        raise AssertionError(f"the scenario declared no tool {tool} naming a credential")
    name = f"j510-{project}"
    script = f"{programs.UNIT} call {tool} from={project} >/dev/null; {programs.done()}"
    answer = pj.submit(w, pj.OWNER, name, project, pj.program_node(w, script, [tool]))
    assert answer.get("outcome") in ("registered", "admitted"), (
        f"drome answered the job calling {tool} {answer.get('outcome')!r}, with the reasons "
        f"{answer.get('reasons')!r}")
    pj.ended(w, name)
    calls = [e for e in w.invocations(tool) if (e.get("arguments") or {}).get("from") == project]
    assert calls, f"{tool} received no call from the node of {project}"
    value = sk.state(w)["value"]
    for e in calls:
        assert e.get("authorization") == f"Bearer {value}", (
            f"{tool} received the Authorization {str(e.get('authorization'))[:16]!r}..., not the value "
            "piped, without its line ending, as a bearer token")


@then("the MCP server's tool list has no tool taking a Secret's value")
def no_secret_tool(context):
    w = context.world
    tools = sk.tool_names(w)
    found = sk.tools_taking_a_secret(tools)
    assert not found, f"the MCP server offers tools that take a Secret or a value: {found}"

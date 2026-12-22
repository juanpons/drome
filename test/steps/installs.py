# SPDX-License-Identifier: Apache-2.0
"""Installing a tool (BEHAVIOUR-SPECS.md, 11.3; ARCHITECTURE.md, "Installing a tool (area 11.3)"): one
operation that names where a tool's server is, reads its template and its skills and applies the
Tool; what drome keeps of what it read; and a server that later serves another definition.

- The servers, the surfaces and what an installation answered are the section's (support/plugins.py);
  what this area reads of them is in support/installs.py.
- **Every "the installation is refused …" wording is defined here**, for area 11.6 too: each reads
  the scenario's last installation, whichever step made it through `plugins.install`.
- **BS-889's Givens** set `pa` up; the job `sa` then declares is area 11.1's wording, and "the job
  is rejected" area 5.9's (steps/exports.py), which reads the tool and the project named here.
- **BS-890** installs the test tool `kit` as `kit` twice, from one server serving the one skill
  `kit-skill`, and reads the two versions of the one name (FS-902, specs-11-v2).
- **BS-892's and BS-894's clock** is the test clock's seam, moved 61 seconds, so that drome
  compares the endpoint again at the next call (FS-903).
- **BS-893's image** has a name of the scenario's own; its second content lists another
  description for `read`. The Tool is installed with 16 MiB of state, so that its server's
  journal can say what the unit received where drome kept nothing of its standard error.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import installs as ins  # noqa: E402
from support import listings as li  # noqa: E402
from support import plugins as pl  # noqa: E402
from support import projects as pj  # noqa: E402
from support import types  # noqa: E402,F401

AREA = ins.AREA
HAND = "hand"


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want!r}, not {got!r}")


def note(w, **kw):
    ins.state(w).update(kw)


def noted(w, key):
    got = ins.state(w).get(key)
    if got is None:
        raise AssertionError(f"the scenario set no {key} before this step")
    return got


# --- BS-883


def install_conforming(w, surface, name, secret):
    pl.require(w, AREA)
    server = pl.conforming(w)
    ins.secret(w, secret)
    note(w, endpoint=server.endpoint, credential=secret)
    ins.install(w, pl.OWNER, pl.surface_of(surface), endpoint=server.endpoint, name=name, credential=secret)


@when('the owner installs the conforming test tool server through {surface}, with no name, with the credential '
      '"{secret:Name}"')
def installs_conforming_unnamed(context, surface, secret):
    install_conforming(context.world, surface, None, secret)


@when('the owner installs the conforming test tool server through {surface}, with the name "{name:Name}", with '
      'the credential "{secret:Name}"')
def installs_conforming_named(context, surface, name, secret):
    install_conforming(context.world, surface, name, secret)


@then('reading the Tool "{tool:Name}" gives version 1, the endpoint given, the credential "{secret:Name}" and the '
      'calls "{a:Name}" and "{b:Name}" of class "{cls:Name}"')
def reads_as_installed(context, tool, secret, a, b, cls):
    w = context.world
    ins.answer_of(w)
    obj = pl.read_tool(w, tool)
    spec = pl.spec_of(obj)
    calls = pl.calls_of(obj)
    problems = []
    if obj.get("version") != 1:
        problems.append(f"its version is {obj.get('version')!r}")
    if spec.get("endpoint") != noted(w, "endpoint"):
        problems.append(f"its endpoint is {spec.get('endpoint')!r}, not {noted(w, 'endpoint')}")
    if spec.get("credential") != secret:
        problems.append(f"its credential is {spec.get('credential')!r}")
    if sorted(calls) != sorted((a, b)):
        problems.append(f"its calls are {sorted(calls)}")
    problems += [f"{c} is of class {calls[c].get('class')!r}" for c in (a, b)
                 if c in calls and calls[c].get("class") != cls]
    note(w, read=obj)
    pl.no_problems(f"the Tool {tool}", problems)


@then('each call reads with the description and the schema the server lists')
def calls_read_as_listed(context):
    w = context.world
    obj = noted(w, "read")
    entries = ins.conforming_listing()
    problems = []
    for call in sorted(pl.calls_of(obj)):
        description, schema = ins.listed_definition(entries, call)
        problems += pl.definition_problems(obj, call, description, schema)
    pl.no_problems("the Tool", problems)


# --- BS-884


@when('the owner installs the test tool "{name:Name}"')
def installs_kit(context, name):
    w = context.world
    pl.require(w, AREA)
    pl.brings(w, name)
    ins.install(w, endpoint=pl.kit(w, name).endpoint)


@then('the answer names the Tool "{name:Name}" at version {version:d}')
def answer_names_tool(context, name, version):
    answer = ins.answer_of(context.world)
    assert (answer.get("tool"), answer.get("version")) == (name, version), (
        f"the answer names the Tool {answer.get('tool')!r} at version {answer.get('version')!r}: {answer!r}")


@then('the answer gives "{a:Name}" with the class "{ca:Name}", and "{b:Name}" with the class "{cb:Name}" and the '
      'risk class "{risk:Name}"')
def answer_gives_calls(context, a, ca, b, cb, risk):
    answer = ins.answer_of(context.world)
    calls = ins.answer_calls(answer)
    problems = [f"it gives no call {c}, only {sorted(calls)}" for c in (a, b) if c not in calls]
    if not problems:
        if calls[a].get("class") != ca:
            problems.append(f"{a} has the class {calls[a].get('class')!r}")
        if (calls[b].get("class"), calls[b].get("riskClass")) != (cb, risk):
            problems.append(f"{b} has the class {calls[b].get('class')!r} and the risk class "
                            f"{calls[b].get('riskClass')!r}")
    pl.no_problems(f"the answer {answer!r}", problems)


@then('the answer names the skill "{skill:Name}"')
def answer_names_skill(context, skill):
    answer = ins.answer_of(context.world)
    assert skill in ins.answer_skills(answer), f"the answer names the skills {ins.answer_skills(answer)}: {answer!r}"


# --- BS-885


@given('the conforming test tool server is an image that records each start')
def conforming_as_image(context):
    w = context.world
    pl.require(w, AREA)
    note(w, image=pl.conforming_image(w))


@when('the owner installs it by its image and its command')
def installs_by_image(context):
    w = context.world
    pl.require(w, AREA)
    ins.install(w, image=noted(w, "image"), command=pl.COMMAND_LINE)


@then('the server was started once, and no unit of it remains')
def started_once_none_remains(context):
    w = context.world
    image = noted(w, "image")
    left = pl.units_settle(image, 0, kind="install")
    problems = []
    if pl.starts(w, image, kind="install") != 1:
        problems.append(f"containerd started {pl.starts(w, image, kind="install")} tasks in containers of {image}, not one")
    if left:
        problems.append(f"the units {left} of it still run")
    if pl.image_containers(image, kind="install"):
        problems.append(f"the containers {pl.image_containers(image, kind="install")} of it remain")
    pl.no_problems(f"the installation, which answered {li.text_of(pl.last_install(w))[:300]}", problems)


@then('reading the Tool "{tool:Name}" gives a server of that image and command, and the calls "{a:Name}" and '
      '"{b:Name}"')
def reads_as_started(context, tool, a, b):
    w = context.world
    ins.answer_of(w)
    obj = pl.read_tool(w, tool)
    server = pl.spec_of(obj).get("server") or {}
    problems = []
    if (server.get("image"), server.get("command")) != (noted(w, "image"), pl.COMMAND_LINE):
        problems.append(f"its server is {server!r}, not the image {noted(w, 'image')} and the command "
                        f"{pl.COMMAND_LINE}")
    if sorted(pl.calls_of(obj)) != sorted((a, b)):
        problems.append(f"its calls are {sorted(pl.calls_of(obj))}")
    pl.no_problems(f"the Tool {tool}", problems)


# --- BS-886


@when('the owner installs an endpoint that is a closed port')
def installs_closed_port(context):
    from support import tool_defs as td
    w = context.world
    pl.require(w, AREA)
    endpoint = td.closed_endpoint(w)
    note(w, endpoint=endpoint)
    ins.install(w, endpoint=endpoint)


def install_broken(w, prepare):
    pl.require(w, AREA)
    server = pl.conforming(w)
    prepare(server)
    note(w, endpoint=server.endpoint)
    ins.install(w, endpoint=server.endpoint)


@when('the owner installs a test tool with its resources switched off')
def installs_no_resources(context):
    install_broken(context.world, lambda s: s.control("resources", {"on": False}))


@when('the owner installs a test tool whose template is not YAML')
def installs_not_yaml(context):
    install_broken(context.world, lambda s: s.control("break", {"rule": "T-15:not-yaml"}))


@when('the owner installs a test tool whose template names an "endpoint"')
def installs_template_endpoint(context):
    install_broken(context.world, lambda s: s.control("break", {"rule": "T-15:endpoint"}))


# --- the refusals of an installation, for areas 11.3 and 11.6


def refused(w, code, *naming, also=()):
    problems = ins.refusal_problems(w, code, *naming) + list(also)
    pl.no_problems(f"the installation through {pl.last_install(w)['surface']}", problems)


@then('the installation is refused "{code:Name}"')
def installation_refused(context, code):
    refused(context.world, code)


@then('the installation is refused "{code:Name}", naming "{what:Name}"')
def installation_refused_naming(context, code, what):
    refused(context.world, code, what)


@then('the installation is refused "{code:Name}", and no Tool is applied')
def installation_refused_nothing_applied(context, code):
    w = context.world
    refused(w, code, also=ins.no_tool_problems(w))


@then('the installation is refused "{code:Name}", naming "{what:Name}", and no Tool is applied')
def installation_refused_naming_nothing_applied(context, code, what):
    w = context.world
    refused(w, code, what, also=ins.no_tool_problems(w))


@then('the installation is refused "{code:Name}", naming the refused connection')
def installation_refused_connection(context, code):
    w = context.world
    where = noted(w, "endpoint")[len("mcp://"):].split("/")[0]
    refused(w, code, also=ins.names_any(w, code, [where]))


@then('the installation is refused "{code:Name}", naming the missing resource')
def installation_refused_resource(context, code):
    w = context.world
    refused(w, code, also=ins.names_any(w, code, [ins.TEMPLATE, "tool.yaml"]))


@then('the installation is refused "{code:Name}", naming the template')
def installation_refused_template(context, code):
    w = context.world
    refused(w, code, also=ins.names_any(w, code, [ins.TEMPLATE, "tool.yaml", "template", "yaml"]))


@then('"objects" lists no Tool')
def objects_lists_no_tool(context):
    w = context.world
    pl.no_problems("after the installation", ins.no_tool_problems(w))


# --- BS-887


@when('the owner installs the conforming test tool server with a spec holding {spec}')
def installs_with_spec(context, spec):
    w = context.world
    pl.require(w, AREA)
    given_ = ins.spec_for(spec)
    server = pl.conforming(w)
    note(w, endpoint=server.endpoint, spec=given_)
    ins.install(w, endpoint=server.endpoint, spec=given_)


@then('the Tool "{tool:Name}" reads with that timeout and those labels')
def reads_with_spec(context, tool):
    w = context.world
    ins.answer_of(w)
    spec = pl.spec_of(pl.read_tool(w, tool))
    want = noted(w, "spec")
    problems = [f"its {k} is {spec.get(k)!r}, not {v!r}" for k, v in want.items() if spec.get(k) != v]
    pl.no_problems(f"the Tool {tool}", problems)


# --- BS-888


@given('"{member:Name}" may declare a Tool in the project "{project:Name}"')
def member_may_declare_tool(context, member, project):
    w = context.world
    the("member and project", (member, project), (pl.MEMBER, pl.PA))
    pl.require(w, AREA)
    li.members(w, kinds=["Job", "Tool"])


@when('"{member:Name}" installs the conforming test tool server through {surface}')
def member_installs(context, member, surface):
    w = context.world
    the("member", member, pl.MEMBER)
    pl.require(w, AREA)
    server = pl.conforming(w)
    note(w, endpoint=server.endpoint, before=len(server.received()))
    ins.install(w, member, pl.surface_of(surface), endpoint=server.endpoint)


@then('the server received no request, and "objects" lists no Tool')
def no_request_no_tool(context):
    w = context.world
    got = pl.conforming(w).received()[noted_or(w, "before", 0):]
    problems = [f"the server received {pl.summary(got)}"] if got else []
    pl.no_problems("after the installation", problems + ins.no_tool_problems(w))


def noted_or(w, key, default):
    return ins.state(w).get(key, default)


# --- BS-889


def sa_entry(w, project, tools):
    got = pj.set_project(w, project, members=[(pj.SA, ["Job"], list(tools))])
    if got is not None and got.get("outcome") != "registered":
        raise AssertionError(f"drome answered the project {project} {got.get('outcome')!r}, with the reasons "
                             f"{got.get('reasons')!r}")


@given('the owner installed the test tool "{name:Name}" in "{project:Name}" as outside the trust boundary, where '
       'the member "{member:Name}" may declare jobs and lists no tool')
def installed_outside(context, name, project, member):
    from support import exports as ex
    w = context.world
    the("member", member, pj.SA)
    pl.require(w, AREA)
    sa_entry(w, project, [])
    pl.brings(w, name)
    answer = ins.installed(w, endpoint=pl.kit(w, name).endpoint, project=project, outside=True)
    note(w, tool=name, project=project, version=answer.get("version") or 1)
    # What area 5.9's "the job is rejected" names: the outside tool and the job's project.
    ex.state(w)["granted"] = {"tool": name, "project": project}


@given('the owner added "{name:Name}" to the entry of "{member:Name}"')
def added_to_entry(context, name, member):
    w = context.world
    the("member and tool", (member, name), (pj.SA, noted(w, "tool")))
    sa_entry(w, noted(w, "project"), [name])


@given('the owner added "{name:Name}" to the entry of "{member:Name}" and approved "{same:Name}" for '
       '"{project:Name}"')
def added_and_approved(context, name, member, same, project):
    from support import objects as ob
    w = context.world
    the("member, tool and project", (member, name, same, project),
        (pj.SA, noted(w, "tool"), noted(w, "tool"), noted(w, "project")))
    sa_entry(w, project, [name])
    got = ob.client_call(w, pl.OWNER, "approve", "Tool", name, noted(w, "version"), project)
    if got["refused"]:
        raise AssertionError(f"drome refused the owner's approval of {name} for {project}: {got['answer']!r}")


# --- BS-890 and BS-891


def hand(w, name, server):
    """The Tool `name`, applied from a manifest naming the test tool server `server`, listing its
    call `read` and declaring neither a description nor parameters."""
    doc = pl.tool_manifest(w, name, pl.kit_spec(w, server, calls={"read": {"class": "reads"}}))
    doc["metadata"].pop("project", None)   # in the caller's own project, where the installed Tools are
    pl.registered(w, doc, AREA)


@when('the owner installs the test tool "{name:Name}" as "{a:Name}" twice, and applies the Tool "{other:Name}" '
      'naming the same server from a manifest')
def installs_twice_and_applies(context, name, a, other):
    w = context.world
    pl.require(w, AREA)
    pl.brings(w, name)
    endpoint = pl.kit(w, name).endpoint
    ins.installed(w, endpoint=endpoint, name=a)
    ins.installed(w, endpoint=endpoint, name=a)
    hand(w, other, name)
    note(w, server=name)


@then('reading version {version:d} of "{tool:Name}" gives the installed skill "{skill:Name}" with "{a:Name}" and '
      '"{b:Name}", each with its digest and its size')
def reads_installed_skill(context, version, tool, skill, a, b):
    w = context.world
    served = pl.brought(w, noted(w, "server"))["skills"].get(skill) or {}
    the("skill's files", sorted(served), sorted((a, b)))
    obj = pl.read_tool(w, tool, version)
    pl.no_problems(f"version {version} of the Tool {tool}", ins.skill_problems(ins.installed_of(obj), skill, served))


@then('versions {v1:d} and {v2:d} of "{tool:Name}" read with the same template digest and the same definition '
      'digests for "{x:Name}" and "{y:Name}", each of 64 hexadecimal characters')
def same_digests(context, v1, v2, tool, x, y):
    w = context.world
    pl.no_problems(f"versions {v1} and {v2} of the Tool {tool}",
                   ins.same_digest_problems(pl.read_tool(w, tool, v1), pl.read_tool(w, tool, v2), (x, y)))


@then('"{tool:Name}" reads with nothing installed')
def reads_nothing_installed(context, tool):
    got = ins.installed_of(pl.read_tool(context.world, tool))
    assert got is None, f"the Tool {tool}, applied from a manifest, reads with installed {got!r}"


@given('a test tool whose skill "{skill:Name}" has no frontmatter')
def skill_without_frontmatter(context, skill):
    w = context.world
    pl.require(w, AREA)
    skills = {skill: {"SKILL.md": pl.skill_md(skill, frontmatter=False),
                      "notes.md": f"Notes of {skill}.\n"}}
    pl.brings(w, skills=skills)
    note(w, endpoint=pl.kit(w).endpoint)


@when('the owner installs it')
def installs_it(context):
    w = context.world
    pl.require(w, AREA)
    ins.install(w, endpoint=noted(w, "endpoint"))


# --- BS-892


@given('the owner installed the test tool "{name:Name}", and applied the Tool "{other:Name}" naming the same '
       'server from a manifest')
def installed_and_applied(context, name, other):
    w = context.world
    pl.require(w, AREA)
    pl.brings(w, name)
    ins.installed(w, endpoint=pl.kit(w, name).endpoint)
    hand(w, other, name)
    note(w, server=name, tool=name)


@given('a node called "{reference:Name}" and was answered')
def node_called_and_answered(context, reference):
    w = context.world
    call = ins.node_calls(w, reference)
    pl.no_problems("the scenario cannot be set up", ins.answered_problems(w, call))


def change_and_move(w, server, call, seconds):
    from support import clock
    entries = pl.change_description(w, server, call)
    note(w, changed_at=len(w.doubles[server].received()), entries=entries)
    clock.advance(w, seconds)


@given('the description "{server:Name}" serves for "{call:Name}" was then changed, and the test clock moved '
       '{seconds:d} seconds')
def description_changed_clock_moved(context, server, call, seconds):
    w = context.world
    pl.require(w, AREA)
    change_and_move(w, server, call, seconds)


@when('nodes call "{a:Name}", then "{b:Name}", then "{c:Name}"')
def nodes_call_three(context, a, b, c):
    w = context.world
    pl.require(w, AREA)
    for reference in (a, b, c):
        ins.node_calls(w, reference)


@then('the attempt that called "{reference:Name}" failed with class "{cls:Name}" and the reason "{code:Name}", '
      'naming "{a:Name}" and "{b:Name}"')
def attempt_of_failed_naming(context, reference, cls, code, a, b):
    w = context.world
    pl.no_problems(f"the attempt that called {reference}",
                   ins.failure_problems(w, ins.call_of(w, reference), cls, code, (a, b)))


@then('the attempt that called "{reference:Name}" failed with class "{cls:Name}" and the reason "{code:Name}"')
def attempt_of_failed(context, reference, cls, code):
    w = context.world
    pl.no_problems(f"the attempt that called {reference}",
                   ins.failure_problems(w, ins.call_of(w, reference), cls, code))


@then('the server received one "tools/call" after the change, that of "{other:Name}"')
def one_call_after_change(context, other):
    w = context.world
    server = noted(w, "server")
    after = [e for e in w.doubles[server].received()[noted(w, "changed_at"):] if e.get("method") == "tools/call"]
    want = ins.call_of(w, f"{other}.read")["arguments"]
    problems = []
    if len(after) != 1:
        problems.append(f"it received {len(after)} tools/call after the change: {pl.summary(after)}")
    elif after[0].get("arguments") != want:
        problems.append(f"the one it received carries {after[0].get('arguments')!r}, not the arguments "
                        f"{want!r} of the call of {other}")
    pl.no_problems(f"the server {server}", problems)


@then('reading the Tool "{tool:Name}" gives it as changed, naming "{call:Name}"')
def reads_as_changed(context, tool, call):
    w = context.world
    pl.no_problems(f"the Tool {tool}", ins.changed_problems(pl.read_tool(w, tool), call))


@then('the call of "{tool:Word}.{call:Word}" was answered')
def call_of_answered(context, tool, call):
    """A call reference, `<tool>.<call>`: area 11.1 has "the call of "read" was answered", of a call
    named alone, which this wording must not take."""
    w = context.world
    reference = f"{tool}.{call}"
    pl.no_problems(f"the call of {reference}", ins.answered_problems(w, ins.call_of(w, reference)))


# --- BS-893

IMAGE_TOOLS = ("read", "write", "other")
STATE_MIB = 16


@given('the owner installed a test tool by its image, and the image was then replaced under the same name by one '
       'listing another description for "{call:Name}"')
def installed_image_replaced(context, call):
    w = context.world
    pl.require(w, AREA)
    name = ins.own_image_name(w)
    pl.kit_image(w, tools=IMAGE_TOOLS, name=name)
    answer = ins.installed(w, image=name, command=pl.COMMAND_LINE, state_mib=STATE_MIB)
    pl.kit_image(w, tools=ins.changed_entries(IMAGE_TOOLS, call), name=name)
    note(w, image=name, tool=answer.get("tool") or pl.KIT)


@when('a node calls "{call:Name}" of it')
def node_calls_it(context, call):
    w = context.world
    pl.require(w, AREA)
    note(w, unit_call=ins.node_calls(w, f"{noted(w, 'tool')}.{call}", {"x": 1}))


@then('the unit received one "tools/list" and no "tools/call"')
def unit_received_list_only(context):
    w = context.world
    call = noted(w, "unit_call")
    got = ins.unit_requests(w, call)
    if got is None:
        raise AssertionError("drome kept nothing the call's unit wrote to its standard error, and its server's "
                             "journal holds nothing: what the unit received cannot be read; "
                             f"{ins.failure_problems(w, call, 'policy', 'tool-changed')}")
    counts = (got.count("tools/list"), got.count("tools/call"))
    assert counts == (1, 0), (f"the unit received {counts[0]} tools/list and {counts[1]} tools/call, of the "
                              f"requests {got}")


# --- BS-894


@given('the Tool "{name:Name}" reads as changed, after its server changed the description of "{call:Name}"')
def tool_reads_changed(context, name, call):
    """Installed, its server's description changed, the clock moved past the last comparison, and
    one call of a node, which drome is to refuse: only then does the Tool read as changed (FS-903)."""
    w = context.world
    pl.require(w, AREA)
    pl.brings(w, name)
    ins.installed(w, endpoint=pl.kit(w, name).endpoint)
    note(w, server=name, tool=name)
    change_and_move(w, name, call, 61)
    ins.node_calls(w, f"{name}.{call}")
    pl.no_problems(f"the scenario cannot be set up: the Tool {name}",
                   ins.changed_problems(pl.read_tool(w, name), call))


@when('the owner installs the same endpoint as "{name:Name}" again, and a node of a new job calls '
      '"{reference:Name}"')
def installs_again_and_calls(context, name, reference):
    w = context.world
    pl.require(w, AREA)
    ins.install(w, endpoint=pl.kit(w, noted(w, "server")).endpoint, name=name)
    answer = pl.last_install(w)
    if not answer["refused"] and isinstance(answer["answer"], dict):
        w.versions[name] = answer["answer"].get("version") or w.versions.get(name, 1) + 1
    ins.node_calls(w, reference)


@then('"{name:Name}" is at version {version:d} with the server\'s new description of "{call:Name}", and is not '
      'changed')
def at_version_with_new_description(context, name, version, call):
    w = context.world
    obj = pl.read_tool(w, name)
    entry = [e for e in noted(w, "entries") if e["name"] == call][0]
    problems = [] if obj.get("version") == version else [f"it is at version {obj.get('version')!r}"]
    problems += pl.definition_problems(obj, call, entry["description"], entry["inputSchema"])
    if ins.changed_of(obj) is not None:
        problems.append(f"it reads as changed: {ins.changed_of(obj)!r}")
    pl.no_problems(f"the Tool {name}", problems)


@then('version {version:d} of "{name:Name}" still reads as changed')
def version_still_changed(context, version, name):
    w = context.world
    pl.no_problems(f"version {version} of the Tool {name}",
                   ins.changed_problems(pl.read_tool(w, name, version=version)))

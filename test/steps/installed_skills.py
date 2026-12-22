# SPDX-License-Identifier: Apache-2.0
"""An installed tool's skill (BEHAVIOUR-SPECS.md, 11.6; ARCHITECTURE.md, "An installed tool's skill
(area 11.6)"): drome serves the skills an installation read beside its own client skills and in
the same way, the bytes it kept, to the members of the Tool's project, for as long as the Tool is
installed.

- What the test tool `kit` is, what the entries and the three surfaces are, and what "answers no
  such resource" reads, are in support/installed_skills.py.
- **BS-928's server** is stopped once its `SKILL.md` is changed; "received no request after the
  installation" compares what it had received when the installation was answered with what it
  had received when it was stopped, and the read that follows is answered with the server gone.
- **BS-929's refusals** are area 11.3's wordings (`the installation is refused …`), which read the
  scenario's last installation (support/plugins.py, `last_install`).
- **BS-932's `member-2`** is not a member of `pa`: its read of the file is `drome skill get`, whose
  refusal FS-444 names.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import installed_skills as ik  # noqa: E402
from support import plugins as pl  # noqa: E402
from support import skills as sk  # noqa: E402
from support import types  # noqa: E402,F401

FILES = ("SKILL.md", "notes.md")


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want!r}, not {got!r}")


def reads(w):
    return ik.state(w)["reads"]


def read(w, key):
    if key not in reads(w):
        raise AssertionError(f"the scenario read no {key} before this step")
    return reads(w)[key]


# --- installing


@given('the owner installed the test tool "{name:Name}"')
def installed(context, name):
    the("test tool", name, ik.KIT)
    ik.install(context.world)


@given('the owner installed the test tool "{name:Name}" in the project "{project:Name}"')
def installed_in(context, name, project):
    w = context.world
    the("test tool", (name, project), (ik.KIT, pl.PA))
    ik.require(w, installs=True)
    ik.projects(w)
    ik.install(w, project=project)


@given('the owner installed the test tool "{name:Name}", and then deleted the Tool "{tool:Name}"')
def installed_then_deleted(context, name, tool):
    w = context.world
    the("test tool", (name, tool), (ik.KIT, ik.KIT))
    ik.install(w)
    ik.delete_tool(w, tool)


@given('the owner installed the test tool "{name:Name}", whose server then served another "{file:Name}" for '
       '"{skill:Name}" and a second skill, "{more:Name}"')
def installed_then_served(context, name, file, skill, more):
    w = context.world
    the("test tool", (name, file, skill), (ik.KIT, "SKILL.md", ik.KIT_SKILL))
    ik.install(w)
    skills = ik.another_skill_md(w, skill)
    skills.update(ik.more_skill(more))
    ik.state(w)["next"] = skills
    pl.brings(w, name, skills=skills)


@given('the owner installed it again')
def installed_again(context):
    w = context.world
    ik.install(w, skills=ik.state(w).get("next"))


@given('the server stopped serving "{more:Name}", and the owner installed it a third time')
def stopped_serving(context, more):
    w = context.world
    skills = {n: f for n, f in ik.last(w)["served"]["skills"].items() if n != more}
    ik.install(w, skills=skills)


@given('the "{file:Name}" its server serves was then changed, and the server stopped')
def changed_and_stopped(context, file):
    w = context.world
    the("file", file, "SKILL.md")
    ik.require(w)
    pl.brings(w, ik.KIT, skills=ik.another_skill_md(w))
    ik.state(w)["requests at stop"] = len(pl.received(w, ik.KIT))
    w.doubles[ik.KIT].stop()


# --- BS-929: installing beside what is served


@when('the owner installs a test tool serving a skill named "{skill:Name}"')
def installs_named_skill(context, skill):
    w = context.world
    ik.require(w)
    ik.install(w, name="kit-b", skills={skill: {"SKILL.md": pl.skill_md(skill)}}, must=False)


@when('the owner installs a second test tool, as "{name:Name}", serving a skill named "{skill:Name}"')
def installs_second(context, name, skill):
    w = context.world
    ik.require(w)
    ik.install(w, name=name, as_name=name, skills=pl.kit_skills(w, skill), must=False)


@when('the owner installs the test tool "{name:Name}" again')
def installs_again(context, name):
    w = context.world
    the("test tool", name, ik.KIT)
    ik.require(w)
    ik.install(w, skills=ik.last(w)["served"]["skills"], must=False)


@then('"{name:Name}" is at version {version:d}')
def at_version(context, name, version):
    w = context.world
    got = pl.last_install(w)
    problems = []
    if got["refused"]:
        problems.append(f"the installation was refused: {str(got['answer'])[:400]}")
    else:
        if got["answer"].get("version") != version:
            problems.append(f"the installation answered version {got['answer'].get('version')!r}")
        held = ik.version_of(pl.read_tool(w, name))
        if held != version:
            problems.append(f"the Tool reads at version {held!r}")
    pl.no_problems(f"{name} at version {version}", problems)


# --- reading


@when('the entries are read, and the files of "{skill:Name}" through each of the three surfaces')
def entries_and_files(context, skill):
    w = context.world
    ik.require(w)
    found = ik.entries(w)
    reads(w).update(entries=found, skill=skill)
    paths = sorted(sk.files_of(skill, ik.one(found, skill)))
    reads(w)["files"] = ik.three_surfaces(w, skill, paths)


@when('the entries are read')
def entries_read(context):
    w = context.world
    ik.require(w)
    reads(w)["entries"] = ik.entries(w)


@when('"{file_uri:Name}" is read through the MCP server')
def read_through_mcp(context, file_uri):
    w = context.world
    ik.require(w)
    reads(w)["mcp"] = (file_uri, ik.mcp_read(w, file_uri))


@when('the entries are read, "drome skill get {skill:Name}" is run, and "{file_uri:Name}" is read through the '
      'MCP server')
def entries_get_and_read(context, skill, file_uri):
    w = context.world
    ik.require(w)
    reads(w).update(entries=ik.entries(w), get=(skill, sk.skill_get(w, pl.OWNER, skill)),
                    mcp=(file_uri, ik.mcp_read(w, file_uri)))


@when('"{who:Name}", a member of "{project:Name}" alone, reads the entries and "{file:Name}" of "{skill:Name}"')
def member_reads(context, who, project, file, skill):
    w = context.world
    the("member's project", project, {pl.MEMBER: pl.PA, pl.MEMBER_2: pl.PB}.get(who))
    ik.require(w)
    reads(w).update(who=who, skill=skill, file=file, entries=ik.entries(w, who),
                    get=(skill, sk.skill_get(w, who, skill)))


# --- what was read


@then('the entries hold "{skill:Name}" with the tool "{tool:Name}" at version {version:d}, and "{own:Name}" with '
      'no tool')
def entries_hold_both(context, skill, tool, version, own):
    w = context.world
    found = read(w, "entries")
    problems = ik.tool_problems(ik.one(found, skill), skill, tool, version)
    problems += ik.tool_problems(ik.one(found, own), own, None, None)
    pl.no_problems("the entries", problems)


@then('the three surfaces give byte-identical "{a:Name}" and "{b:Name}", each matching the entry\'s digest and '
      'size and what the Tool reads as installed')
def three_surfaces_match(context, a, b):
    w = context.world
    skill, files = read(w, "skill"), read(w, "files")
    entry = sk.files_of(skill, ik.one(read(w, "entries"), skill))
    held = ik.installed_files(pl.read_tool(w, ik.KIT), skill)
    problems = []
    if sorted(files) != sorted((a, b)):
        problems.append(f"the entry of {skill} lists the files {sorted(files)}, not {a} and {b}")
    if sorted(held) != sorted((a, b)):
        problems.append(f"the Tool reads {skill} as installed with the files {sorted(held)}")
    for path in (a, b):
        if path in files:
            problems += ik.file_problems(path, files[path], entry.get(path), held.get(path),
                                         ik.served_bytes(ik.last(w), skill, path))
    pl.no_problems(f"the files of {skill}", problems)


@then('the MCP server\'s "resources/list" lists both files of "{skill:Name}"')
def lists_both_files(context, skill):
    w = context.world
    listed = ik.mcp_listed(w)
    missing = [sk.uri(skill, p) for p in FILES if sk.uri(skill, p) not in listed]
    assert not missing, f"resources/list lists {listed}, without {missing}"


@then('the bytes are those read at the installation')
def bytes_of_installation(context):
    w = context.world
    file_uri, message = read(w, "mcp")
    data = ik.content_bytes(message, file_uri)
    name, path = file_uri[len("skill://"):].split("/", 1)
    want = ik.served_bytes(ik.first(w), name, path)
    assert data == want, (f"the read of {file_uri} gives {len(data)} bytes, SHA-256 {sk.sha256_hex(data)}, not the "
                          f"{len(want)} served at the installation, SHA-256 {sk.sha256_hex(want)}")


@then('the server received no request after the installation')
def no_request_after(context):
    w = context.world
    at_install = ik.first(w)["requests"]
    at_stop = ik.state(w).get("requests at stop")
    if at_stop is None:
        at_stop = len(pl.received(w, ik.KIT))
    assert at_stop == at_install, (f"the test tool had received {at_install} requests when the installation was "
                                   f"answered, and {at_stop} afterwards")


@then('they hold "{skill:Name}" with the new digest and the tool "{tool:Name}" at version {version:d}, and '
      '"{more:Name}"')
def hold_new_and_more(context, skill, tool, version, more):
    w = context.world
    found = read(w, "entries")
    entry = ik.one(found, skill)
    problems = ik.tool_problems(entry, skill, tool, version)
    want = sk.sha256_hex(ik.served_bytes(ik.last(w), skill, "SKILL.md"))
    old = sk.sha256_hex(ik.served_bytes(ik.first(w), skill, "SKILL.md"))
    got = ik.entry_digest(entry, skill, "SKILL.md")
    if got != want:
        problems.append(f"the entry gives SKILL.md the digest {got}, not {want}, which the second installation "
                        f"read" + (": it is the first installation's" if got == old else ""))
    if len(ik.named(found, more)) != 1:
        problems.append(f"the entries hold {len(ik.named(found, more))} of {more}: {ik.uris(found)}")
    pl.no_problems("the entries", problems)


@then('they hold "{skill:Name}" and no "{more:Name}", and a read of a file of "{same:Name}" answers no such '
      'resource')
def hold_one_and_no_more(context, skill, more, same):
    w = context.world
    the("skill", same, more)
    found = read(w, "entries")
    problems = []
    if len(ik.named(found, skill)) != 1:
        problems.append(f"the entries hold {len(ik.named(found, skill))} of {skill}: {ik.uris(found)}")
    if ik.named(found, more):
        problems.append(f"the entries hold {more}")
    file_uri = sk.uri(more)
    problems += ik.no_such_resource_problems(ik.mcp_read(w, file_uri), file_uri)
    pl.no_problems("the entries", problems)


@then('the entries hold no "{skill:Name}"')
def entries_hold_none(context, skill):
    found = read(context.world, "entries")
    assert not ik.named(found, skill), f"the entries hold {skill}: {ik.uris(found)}"


@then('the command is refused "{code:Name}", and the read answers no such resource')
def command_and_read_refused(context, code):
    w = context.world
    skill, got = read(w, "get")
    file_uri, message = read(w, "mcp")
    pl.no_problems("the deleted Tool's skill",
                   ik.get_problems(got, skill, code) + ik.no_such_resource_problems(message, file_uri))


# --- BS-932


@then('it is given the entry of "{skill:Name}" and the file')
def given_entry_and_file(context, skill):
    w = context.world
    who, file = read(w, "who"), read(w, "file")
    found = read(w, "entries")
    problems = []
    if len(ik.named(found, skill)) != 1:
        problems.append(f"{who} is given {len(ik.named(found, skill))} entries of {skill}: {ik.uris(found)}")
    name, got = read(w, "get")
    data = ik.got_file(got, name, file)
    want = ik.served_bytes(ik.last(w), skill, file)
    if data != want:
        problems.append(f"{who} is given {file} as {len(data)} bytes, SHA-256 {sk.sha256_hex(data)}, not the "
                        f"{len(want)} installed, SHA-256 {sk.sha256_hex(want)}")
    pl.no_problems(f"what {who} is given", problems)


@then('its entries hold no "{skill:Name}", and the read is refused "{code:Name}"')
def not_given(context, skill, code):
    w = context.world
    who, found = read(w, "who"), read(w, "entries")
    problems = [f"{who} is given the entry of {skill}"] if ik.named(found, skill) else []
    name, got = read(w, "get")
    pl.no_problems(f"what {who} is given", problems + ik.get_problems(got, name, code))


@then('the entries it is given hold "{own:Name}"')
def given_own(context, own):
    w = context.world
    found = read(w, "entries")
    assert len(ik.named(found, own)) == 1, f"{read(w, 'who')} is given the entries {ik.uris(found)}, without {own}"

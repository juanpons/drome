# SPDX-License-Identifier: Apache-2.0
"""What the skills tell a session after UC1's second run (BEHAVIOUR-SPECS.md, 5.25, BS-698 to BS-702;
ARCHITECTURE.md, "drome's API, from area 5.25"), and after its third (5.26, BS-730, BS-738 and BS-739; "academia,
from areas 7.14 and 5.26").

- **Each skill is read as served, through the API**, as area 5.23's are (support/skills.py,
  read_api): every file of its entry, as bytes, read as UTF-8.
- **"The text under" a heading** runs from the heading's line to the next heading of the same or a
  higher level, in whichever file of the skill holds that heading, SKILL.md first.
- **"Its first numbered step"** is SKILL.md's first line, past the frontmatter and outside fenced
  blocks, that starts with `1.` after any spaces.
- **"A line naming the delete"** is a line holding "delete", in any case.
- **"It"**, after a step that reads the text under a heading in a file (area 5.26), is that text:
  "it has a line holding both …" and "it contains …" read it there. After any other step, "it" is
  the last file read, as area 5.25's steps say.
- **The text is in the crate on `main`**, so a drome built before the batch's build may serve it
  already: these scenarios then pass before the build, as ARCHITECTURE.md says the text is ahead of
  the binary. A failure names area 5.25 as not built while drome's build does not list it.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import then, when  # noqa: E402

from support import skills as sk  # noqa: E402
from support import types  # noqa: E402,F401

AREA = "5.25"
AREA_THIRD = "5.26"
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
NUMBERED = re.compile(r"^\s*1\.\s")
under = sk.section   # area 5.32 reads it too


def not_built(w):
    return "" if AREA in w.areas_built() else (
        f"not implemented: drome's build does not list area {AREA}, what the skills tell a session after "
        "UC1's second run; ")


def not_built_third(w):
    return "" if AREA_THIRD in w.areas_built() else (
        f"not implemented: drome's build does not list area {AREA_THIRD}, what the skills tell a session "
        "after UC1's third run; ")


def scoped(w):
    """The text "it" names: the text under a heading a step read last (area 5.26), or the last file."""
    scope = sk.state(w).get("scope")
    if scope:
        path, heading, name = scope
        return text_under(w, heading, name=name, path=path)
    return file_text(w, last_file(w))


def scope_name(w):
    scope = sk.state(w).get("scope")
    return f"the text under \"{scope[1]}\" in {scope[0]}" if scope else last_file(w)


def quoted(text):
    return re.findall(r'"([^"]+)"', text)


def read_skills(w, names):
    s = sk.state(w)
    s["skills"] = {}
    for name in names:
        s["read"] = {"name": name}
        s["skills"][name] = sk.read_api(w, name)
    s["read"] = {"name": names[0], "api": s["skills"][names[0]]}


def files(w, name=None):
    s = sk.state(w)
    name = name or (s.get("read") or {}).get("name")
    got = (s.get("skills") or {}).get(name) or ((s.get("read") or {}).get("api") if (s.get("read") or {}).get("name") == name else None)
    if got is None:
        raise AssertionError(f"the skill {name} was not read before this step")
    return {path: data.decode("utf-8", "replace") for path, data in got["files"].items()}


def file_text(w, path, name=None):
    got = files(w, name)
    if path not in got:
        raise AssertionError(f"{not_built(w)}the skill lists no file {path}: {sorted(got)}")
    return got[path]


def text_under(w, heading, name=None, path=None):
    got = files(w, name)
    order = [path] if path else sorted(got, key=lambda p: (p != "SKILL.md", p))
    for p in order:
        lines = under(got.get(p, ""), heading)
        if lines is not None:
            return "\n".join(lines)
    raise AssertionError(f"{not_built(w)}no file of the skill has a heading \"{heading}\"")


def no_problems(w, what, problems):
    assert not problems, f"{not_built(w)}{what}: " + "; ".join(problems)


# --- BS-698


@then('its "SKILL.md" holds "{sentence}" before its first numbered step')
def sentence_before_steps(context, sentence):
    w = context.world
    text = file_text(w, "SKILL.md")
    at = text.find(sentence)
    lines, body = sk.body_lines(text)
    first = next((i for i, line in body if NUMBERED.match(line)), None)
    first_at = sum(len(x) + 1 for x in lines[:first]) if first is not None else None
    problems = []
    if at < 0:
        problems.append("it does not hold the sentence, byte for byte")
    elif first_at is not None and at > first_at:
        problems.append(f"the sentence comes after the first numbered step, {lines[first].strip()!r}")
    no_problems(w, f"SKILL.md of {sk.state(w)['read']['name']}", problems)


@then('it has a heading "{heading}", the text under which names {names}')
def heading_names(context, heading, names):
    w = context.world
    text = text_under(w, heading)
    missing = [n for n in quoted(names) if n not in text]
    no_problems(w, f"the text under \"{heading}\"", [f"it does not name {missing}"] if missing else [])


# --- BS-699


@then('its "{path:Name}" contains {names}')
def file_contains(context, path, names):
    w = context.world
    text = file_text(w, path)
    missing = [n for n in quoted(names) if n not in text]
    sk.state(w)["file"] = path
    sk.state(w)["scope"] = None
    no_problems(w, path, [f"it does not contain {missing}"] if missing else [])


def last_file(w):
    return sk.state(w).get("file") or "SKILL.md"


@then('it has a line holding both "{a:Name}" and "{b:Name}" after a line naming the delete')
def line_after_delete(context, a, b):
    w = context.world
    lines = file_text(w, last_file(w)).splitlines()
    first = next((i for i, line in enumerate(lines) if "delete" in line.lower()), None)
    found = first is not None and any(a in line and b in line for line in lines[first + 1:])
    no_problems(w, last_file(w), [] if found else [f"no line after a line naming the delete holds both {a!r} "
                                                   f"and {b!r}"])


@then('it has a line holding both "{a:Name}" and "{b:Name}"')
def line_with_both(context, a, b):
    w = context.world
    lines = scoped(w).splitlines()
    found = any(a in line and b in line for line in lines)
    no_problems(w, scope_name(w), [] if found else [f"no line holds both {a!r} and {b!r}"])


# --- BS-700 and BS-701


@then('the text under "{heading:Name}" in its "{path:Name}" contains {names}')
def under_in_file(context, heading, path, names):
    w = context.world
    text = text_under(w, heading, path=path)
    missing = [n for n in quoted(names) if n not in text]
    no_problems(w, f"the text under \"{heading}\" in {path}", [f"it does not contain {missing}"] if missing else [])


@then('the texts under "{h1:Name}" and "{h2:Name}" each contain "{word:Name}"')
def texts_each_contain(context, h1, h2, word):
    w = context.world
    problems = [f"the text under \"{h}\" does not contain {word!r}" for h in (h1, h2)
                if word not in text_under(w, h)]
    no_problems(w, "the texts", problems)


# --- BS-702


@when('the client skills "{a:Name}" and "{b:Name}" are read through the API')
def read_two(context, a, b):
    read_skills(context.world, [a, b])


@then('the five files of "{name:Name}" together contain {names}')
def five_files_contain(context, name, names):
    w = context.world
    got = files(w, name)
    text = "\n".join(got.values())
    problems = [] if len(got) == 5 else [f"it has {len(got)} files, not five: {sorted(got)}"]
    missing = [n for n in quoted(names) if n not in text]
    if missing:
        problems.append(f"they do not contain {missing}")
    no_problems(w, f"the files of {name}", problems)


@then('the line of "{tool:Name}" under "{heading:Name}" in its "SKILL.md" names {names}')
def tool_line_names(context, tool, heading, names):
    w = context.world
    lines = text_under(w, heading, path="SKILL.md").splitlines()
    mine = [line for line in lines if f"`{tool}`" in line or re.search(rf"\b{re.escape(tool)}\b", line)]
    want = quoted(names)
    good = [line for line in mine if all(n in line for n in want)]
    no_problems(w, f"the lines of {tool} under \"{heading}\", {mine}", [] if good else [f"none names all of {want}"])


@then('the "{path:Name}" of "{name:Name}" contains {names}')
def skill_file_contains(context, path, name, names):
    w = context.world
    text = file_text(w, path, name)
    missing = [n for n in quoted(names) if n not in text]
    no_problems(w, f"{path} of {name}", [f"it does not contain {missing}"] if missing else [])


# --- area 5.26: what the skills tell a session after UC1's third run (BS-728 to BS-730)


@then('the text under "{heading:Name}" in its "{path:Name}" has a line holding both "{a:Name}" and '
      '"{b:Name}"')
def under_in_file_line(context, heading, path, a, b):
    w = context.world
    text = text_under(w, heading, path=path)
    sk.state(w)["file"] = path
    sk.state(w)["scope"] = (path, heading, None)
    found = any(a in line and b in line for line in text.splitlines())
    assert found, f"{not_built_third(w)}the text under \"{heading}\" in {path}: no line holds both {a!r} and {b!r}"


@then('it contains {names}')
def it_contains(context, names):
    w = context.world
    text = scoped(w)
    missing = [n for n in quoted(names) if n not in text]
    assert not missing, f"{not_built_third(w)}{scope_name(w)}: it does not contain {missing}"


@then('its "{path:Name}" nowhere contains {names}')
def nowhere_contains(context, path, names):
    w = context.world
    text = file_text(w, path)
    found = [n for n in quoted(names) if n in text]
    sk.state(w)["file"] = path
    sk.state(w)["scope"] = None
    assert not found, f"{not_built_third(w)}{path} still contains {found}"


# --- area 5.31 (fixes-20): what the skills tell a session after the first walk of the Quick start
# (BS-971 to BS-974). The texts under a heading are area 5.26's steps; these read a whole file,
# a heading and the text under it, and a skill the scenario did not read before.

AREA_31 = "5.31"


def not_built_31(w):
    return "" if AREA_31 in w.areas_built() else (
        f"not implemented: drome's build does not list area {AREA_31}, what the skills tell a session "
        "after the first walk of the Quick start; ")


@then('the whole text of its "{path:Name}" has a line holding both "{a:Name}" and "{b:Name}"')
def whole_text_line(context, path, a, b):
    w = context.world
    text = file_text(w, path)
    sk.state(w)["file"] = path
    sk.state(w)["scope"] = None
    found = any(a in line and b in line for line in text.splitlines())
    near = [line.strip() for line in text.splitlines() if a in line or b in line][:6]
    assert found, (f"{not_built_31(w)}{path} of {sk.state(w)['read']['name']}: no line holds both {a!r} "
                   f"and {b!r}; the lines naming either are {near}")


@then('the "{path:Name}" of "{name:Name}" nowhere contains {names}')
def named_skill_nowhere_contains(context, path, name, names):
    """The skill `name`, read through the API here if the scenario read another: what "it" names is
    left as it was."""
    w = context.world
    s = sk.state(w)
    if name not in (s.get("skills") or {}) and (s.get("read") or {}).get("name") != name:
        s.setdefault("skills", {})[name] = sk.read_api(w, name)
    text = file_text(w, path, name)
    found = [n for n in quoted(names) if n in text]
    assert not found, f"{not_built_31(w)}{path} of {name} still contains {found}"


@then('its "{path:Name}" has a heading "{heading:Name}"')
def file_has_heading(context, path, heading):
    """A heading of any level, outside fenced blocks; "it" is then the text under it."""
    w = context.world
    text = file_text(w, path)
    sk.state(w)["file"] = path
    if under(text, heading) is None:
        sk.state(w)["scope"] = None
        heads = [m.group(2).strip() for m in map(HEADING.match, text.splitlines()) if m][:20]
        raise AssertionError(f"{not_built_31(w)}{path} has no heading \"{heading}\"; its headings are {heads}")
    sk.state(w)["scope"] = (path, heading, None)


@then('the text under it contains {names}')
def text_under_it_contains(context, names):
    w = context.world
    if not sk.state(w).get("scope"):
        raise AssertionError("no step read the text under a heading before this one")
    text = scoped(w)
    missing = [n for n in quoted(names) if n not in text]
    assert not missing, f"{not_built_31(w)}{scope_name(w)}: it does not contain {missing}"


@then('it has a line holding "{a:Name}" and a line holding "{b:Name}"')
def lines_holding_each(context, a, b):
    w = context.world
    lines = scoped(w).splitlines()
    missing = [x for x in (a, b) if not any(x in line for line in lines)]
    assert not missing, f"{not_built_31(w)}{scope_name(w)}: no line holds {missing}"

# SPDX-License-Identifier: Apache-2.0
"""A program's two commands (BEHAVIOUR-SPECS.md, 5.23, BS-661 and BS-662; ARCHITECTURE.md, "drome's
API, from area 5.23"): `drome-input` in a program node's unit, and `drome-output answer`.

How the scenarios are set up, and how the program reports what each command did, is
support/program_commands.py's docstring.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import outputs as op  # noqa: E402
from support import program_commands as pc  # noqa: E402
from support import types  # noqa: E402,F401
from support.records import sha256  # noqa: E402


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- BS-661: drome-input in a program's unit


@given('a program node "{node:Name}" reading the output of "{producer:Name}" and the item "{path:Name}" of '
       '"{dataset:Name}"')
def program_reading(context, node, producer, path, dataset):
    pc.reader(context.world, node, producer, dataset, path)


@when('"{node:Name}" runs "drome-input list", then "drome-input read" of each input, then '
      '"drome-input read {other:Word}"')
def runs_reads(context, node, other):
    w = context.world
    pc.require(w)
    s = pc.state(w)
    if s.get("node") != node or "producer" not in s:
        raise AssertionError(f"the scenario set up no program node {node} reading inputs")
    s["other"] = other
    pc.run(w, node, pc.reads_script(w, node, other), [s["producer"], node])


def reads(w):
    s = pc.state(w)
    if "other" not in s:
        raise AssertionError("the scenario ran no drome-input before this step")
    listed, producer, item, other = pc.last_run(w, s["node"], "drome-input", 4)
    return s, {"list": listed, "producer": producer, "item": item, "other": other}


@then('the list names "{producer:Name}", and the item of "{dataset:Name}" with its number and the path '
      '"{path:Name}"')
def list_names(context, producer, dataset, path):
    w = context.world
    s, got = reads(w)
    entry = got["list"]
    lines = [x.split() for x in entry["out"].decode("utf-8", "replace").splitlines() if x.strip()]
    item = s["item"]
    problems = []
    if str(entry["status"]) != "0":
        problems.append(f"it exited {entry['status']}")
    digest = op.published(w, producer)
    if not any(producer in x and digest in x for x in lines):
        problems.append(f"no line names {producer} with the digest of its final answer, {digest}")
    number = str(item.get("item"))
    if not any(dataset in x and number in x and path in x for x in lines):
        problems.append(f"no line names {dataset} with the item's number {number} and its path {path}")
    no_problems(pc.said(entry), problems)


@then("each read gave that input's bytes")
def reads_gave_bytes(context):
    w = context.world
    s, got = reads(w)
    _, want_answer = pc.published_bytes(w, s["producer"])
    problems = []
    for key, want in (("producer", want_answer), ("item", s["item"]["bytes"])):
        entry = got[key]
        if str(entry["status"]) != "0":
            problems.append(f"{pc.said(entry)}, not 0")
        elif entry["out"] != want:
            problems.append(f"`{entry['cmd']}` wrote {len(entry['out'])} bytes, SHA-256 {sha256(entry['out'])}, "
                            f"and the input is {len(want)} bytes, {sha256(want)}")
    no_problems("the reads", problems)


@then('the read of "{other:Name}" exited {n:d}, naming "{same:Name}"')
def read_exited(context, other, n, same):
    w = context.world
    if same != other:
        raise AssertionError(f"the scenario's read is of {other}, and the step names {same}")
    s, got = reads(w)
    if s["other"] != other:
        raise AssertionError(f"the scenario read {s['other']}, not {other}")
    entry = got["other"]
    problems = []
    if str(entry["status"]) != str(n):
        problems.append(f"it exited {entry['status']}, not {n}")
    if other.encode() not in entry["out"] + entry["err"]:
        problems.append(f"what it wrote does not name {other}")
    no_problems(pc.said(entry), problems)


# --- BS-662: drome-output answer


@given('a program node "{node:Name}" declaring the output "{output:Name}"')
def program_declaring(context, node, output):
    pc.declaring(context.world, node, output)


@when('"{node:Name}" runs "drome-output answer {a1:Word}", then "drome-output answer {a2:Word}", then '
      '"drome-output {output:Word} {s:Word}"')
def runs_answers(context, node, a1, a2, output, s):
    w = context.world
    pc.require(w)
    st = pc.state(w)
    if st.get("node") != node:
        raise AssertionError(f"the scenario set up no program node {node}")
    files = {a1: f'"{w.marker("A1")}"'.encode(), a2: f'"{w.marker("A2")}"'.encode(),
             s: f"{w.marker('S')}\n".encode()}
    st["files"] = files
    commands = [["drome-output", "answer", a1], ["drome-output", "answer", a2], ["drome-output", output, s]]
    st["commands"] = commands
    pc.run(w, node, pc.answers_script(w, node, files, commands), [node])


def handed(w, node):
    st = pc.state(w)
    if "files" not in st:
        raise AssertionError("the scenario ran no drome-output before this step")
    if st.get("node") != node:
        raise AssertionError(f"the scenario's program node is {st.get('node')}, not {node}")
    try:
        runs = pc.last_run(w, node, "drome-output", len(st["commands"]))
    except AssertionError as e:
        runs = [{"cmd": str(e), "status": None, "out": b"", "err": b""}]
    return st, "; ".join(pc.said(r) for r in runs)


def published_is(w, node, output, file):
    st, told = handed(w, node)
    want = st["files"].get(file)
    if want is None:
        raise AssertionError(f"the scenario's program wrote no {file}: {sorted(st['files'])}")
    try:
        digest, data = pc.published_bytes(w, node, output)
    except AssertionError as e:
        raise AssertionError(f"{e}; the commands: {told}") from None
    no_problems(f"{node}'s {'final answer' if output == 'answer' else 'output ' + output}, {digest} "
                f"(the commands: {told})",
                [] if data == want else [f"it is {len(data)} bytes, SHA-256 {sha256(data)}, and {file} "
                                         f"{len(want)} bytes, {sha256(want)}"])


@then('"{node:Name}"\'s published final answer is the bytes of "{file:Name}"')
def final_answer_is(context, node, file):
    published_is(context.world, node, "answer", file)


@then('its output "{output:Name}" is the bytes of "{file:Name}"')
def output_is(context, output, file):
    w = context.world
    published_is(w, pc.state(w).get("node"), output, file)


# --- fixes-13, BS-667: by name alone, in an image whose PATH lacks /run/drome/bin


@given('a program node "{node:Name}" reading the output of "{producer:Name}" and declaring the output '
       '"{output:Name}"')
def program_reading_declaring(context, node, producer, output):
    pc.reader_declaring(context.world, node, producer, output)


@given('"{node:Name}" runs in an image whose PATH is "{path}"')
def image_path(context, node, path):
    w = context.world
    if pc.state(w).get("node") != node:
        raise AssertionError(f"the scenario set up no program node {node}")
    w.node_spec(node)["program"]["image"] = pc.path_image(path)
    pc.state(w)["path"] = path


@when('"{node:Name}" prints its PATH, then runs "drome-input list", "drome-input read {producer:Word}" and '
      '"drome-output {output:Word} {file:Word}", each by its name alone')
def runs_by_name(context, node, producer, output, file):
    w = context.world
    pc.require(w)
    st = pc.state(w)
    if st.get("node") != node or st.get("producer") != producer:
        raise AssertionError(f"the scenario set up no program node {node} reading {producer}")
    data = f"{w.marker('S')}\n".encode()
    st["files"] = {file: data}
    st["commands"] = [["drome-output", output, file]]
    st["other"] = None
    pc.run(w, node, pc.by_name_script(w, node, producer, output, file, data), [producer, node])


@then('the PATH "{node:Name}" printed is "{path}"')
def printed_path(context, node, path):
    w = context.world
    got = pc.last_run(w, node, "path", 1)[0]
    printed = got["out"].decode("utf-8", "replace")
    assert printed == path, f"{node} printed the PATH {printed!r}, not {path!r}: {pc.said(got)}"


def by_name_reads(w):
    st = pc.state(w)
    listed, read = pc.last_run(w, st["node"], "drome-input", 2)
    return st, listed, read


@then('the list names "{producer:Name}"')
def list_names_producer(context, producer):
    w = context.world
    st, listed, _ = by_name_reads(w)
    lines = [x.split() for x in listed["out"].decode("utf-8", "replace").splitlines() if x.strip()]
    problems = [] if str(listed["status"]) == "0" else [f"it exited {listed['status']}"]
    if not any(x and x[0] == producer for x in lines):
        problems.append(f"no line names {producer}")
    no_problems(pc.said(listed), problems)


@then('the read of "{producer:Name}" gave that input\'s bytes')
def read_gave_bytes(context, producer):
    w = context.world
    st, _, read = by_name_reads(w)
    _, want = pc.published_bytes(w, producer)
    problems = []
    if str(read["status"]) != "0":
        problems.append(f"it exited {read['status']}")
    elif read["out"] != want:
        problems.append(f"it wrote {len(read['out'])} bytes, SHA-256 {sha256(read['out'])}, and the input is "
                        f"{len(want)} bytes, {sha256(want)}")
    no_problems(pc.said(read), problems)

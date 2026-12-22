# SPDX-License-Identifier: Apache-2.0
"""Area 5.23's support for a program's two commands: `drome-input` read in a program node's unit
(BS-661, FS-686) and `drome-output answer` (BS-662, FS-687) (BEHAVIOUR-SPECS.md, 5.23;
ARCHITECTURE.md, "drome's API, from area 5.23").

- **A step that needs this area fails as not implemented** until drome's build lists 5.23: each
  Given, before anything is set up.
- **"A program node" `t1`** is j1's node, run in a program image that holds busybox's `base64`
  beside the applets every program image has (doubles/images.py, `program_image(applets=…)`), so
  that a command's bytes reach the test whole. It runs `/run/drome/bin` first on its PATH, in
  `/tmp`, the unit's one writable folder, as area 2.6's programs do (support/outputs.py).
- **Each command it runs is reported** through REPORTER (support/programs.py, `report`), in the
  order run, as `report=<kind>`, `cmd` (the command's words, quoted), `status` (its exit status),
  and `out` and `err` (its standard output and error, base64 without line breaks).
- **`p1`** is an agent node on the test model declaring no outputs, answering at once (area 2.6's
  default script, support/outputs.py); **"that input's bytes"** for `p1` is the artifact its
  published final answer names, read through the API.
- **`ds`** is a Dataset declared with public labels (area 5.19's way) and imported from a folder
  holding only `notes/a.md` with `drome dataset import ds <folder>` (area 5.21's way), the
  import's answer giving the item's number and digest. `t1` reads the whole Dataset, its one item.
- **"drome-input read" of each input** reads `p1` by its name and the item by its path,
  `notes/a.md`, one of the names the built `drome-input read` takes (ARCHITECTURE.md, "As built in
  area 1.13"): FS-686 does not fix which.
- **BS-662's files** `a1.txt` and `a2.txt` hold JSON strings of markers of their own, so that the
  node's output contract (its schema `{}`) passes either; `s.txt` holds a marker and a newline.
  `t1` hands over no final answer of its own: what drome publishes as its answer is what
  `drome-output answer` gave.
"""
import base64
import json

from support import folder_imports as fi
from support import outputs as op
from support import programs
from support import session_imports as si
from doubles import images

AREA = "5.23"
DS, FOLDER = "ds", "ds-files"
BIN = op.BIN
APPLETS = ("base64",)


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, in which a "
                             "program reads its inputs with drome-input and hands over its final answer "
                             "with drome-output answer")


def state(w):
    return w.proj.setdefault("program commands", {})


def image():
    try:
        return images.program_image(applets=APPLETS)
    except images.Unavailable as e:
        raise AssertionError(f"a program's image holding base64 cannot be built on this host: {e}")


# --- the scenario's nodes


def main_node(w, name):
    """`name`, j1's first node, the one the scenario's commands run in."""
    w.job_name = w.job_name or "j1"
    if w.node_name is not None and w.node_name != name:
        raise AssertionError(f"the scenario's first node is {w.node_name}, not {name}")
    w.node_name = name
    state(w)["node"] = name
    return w.node


def dataset_with(w, name, path):
    """`name` declared, holding the one item `path` imported from a folder; the item as the import
    answered it, with its bytes."""
    if name != DS:
        raise AssertionError(f"the scenario's Dataset is {DS}, not {name}")
    si.background(w, name)
    rel = f"{FOLDER}/{path}"
    fi.text_file(w, rel)
    got = fi.run(w, f"drome dataset import {name} {FOLDER}")
    if got["status"] != 0:
        raise AssertionError(f"the scenario cannot be set up: `drome dataset import {name} {FOLDER}` failed: "
                             f"{si.said(got)}")
    doc = json.loads(got["stdout"])
    items = [i for i in doc.get("items") or [] if isinstance(i, dict) and i.get("path") == path]
    if len(items) != 1:
        raise AssertionError(f"the scenario cannot be set up: the import answered {json.dumps(doc)[:400]}, "
                             f"not one item {path}")
    item = dict(items[0], bytes=fi.state(w)["bytes"][rel])
    state(w)["item"] = item
    return item


def reader(w, name, producer, dataset, path):
    """BS-661's setting: `producer` an agent on the test model, and `name` reading it and `dataset`."""
    require(w)
    reader_shape(w, name, producer, dataset, path, image())
    dataset_with(w, dataset, path)


def reader_shape(w, name, producer, dataset, path, program_image):
    """The job BS-661 applies, as the manifest self-test builds it too."""
    main_node(w, name)
    op.agent(w, producer)
    w.inputs[name] = [producer]
    w.dataset_inputs[name] = [dataset]
    state(w).update(producer=producer, dataset=dataset, path=path)
    w.program(name, programs.done(), image=program_image)


def declaring(w, name, output):
    """BS-662's setting: `name` a program node declaring `output`."""
    require(w)
    declaring_shape(w, name, output, image())


def declaring_shape(w, name, output, program_image):
    main_node(w, name)
    op.declare_output(w, name, output)
    w.program(name, programs.done(), image=program_image)


# --- what the program runs


def run_reported(node, kind, words):
    """Runs `words` (already shell words), its standard output and error kept apart, and reports
    them through REPORTER, base64-encoded."""
    cmd = " ".join(words)
    return (f"{cmd} > c.out 2> c.err; s=$?; "
            f"o=$(base64 < c.out | tr -d '\\n'); e=$(base64 < c.err | tr -d '\\n'); "
            + programs.report(kind, node, cmd=programs.q(cmd), status='"$s"', out='"$o"', err='"$e"'))


def in_tmp():
    return f"PATH={BIN}:$PATH; export PATH; cd /tmp"


def reads_script(w, node, other):
    s = state(w)
    parts = [in_tmp(), run_reported(node, "drome-input", ["drome-input", "list"])]
    for name in (s["producer"], s["path"], other):
        parts.append(run_reported(node, "drome-input", ["drome-input", "read", programs.q(name)]))
    parts.append(op.hand_over(f"output of {node} {programs.nonce()}"))
    return "; ".join(parts)


def answers_script(w, node, files, commands):
    """Writes each file of `files` {name: bytes} in /tmp, runs each of `commands` [words], and ends
    with no answer of its own."""
    parts = [in_tmp()]
    for f, data in files.items():
        parts.append(f"printf %s {programs.q(data.decode())} > {programs.q(f)}")
    for words in commands:
        parts.append(run_reported(node, "drome-output", [programs.q(x) for x in words]))
    parts.append("exit 0")
    return "; ".join(parts)


def set_script(w, node, script):
    w.node_spec(node)["program"]["script"] = script


def run(w, node, script, names):
    """`node`'s script set, the job applied, and run until `names` have ended."""
    set_script(w, node, script)
    op.start(w)
    try:
        op.ended(w, names)
    except AssertionError:
        pass  # what drome did is the Then steps' to judge
    w.settle()


# --- what it reported


def reported(w, node, kind):
    """[{"cmd", "status", "out", "err"}] of `node`'s `kind` commands, in the order reported, the
    last attempt's: out and err decoded to bytes."""
    got = w.reports(kind, node=node)
    out = []
    for r in got:
        entry = {"cmd": r.get("cmd"), "status": r.get("status"), "attempt": r.get("attempt")}
        for k in ("out", "err"):
            try:
                entry[k] = base64.b64decode(r.get(k) or "", validate=False)
            except ValueError:
                entry[k] = (r.get(k) or "").encode()
        out.append(entry)
    return out


def last_run(w, node, kind, count):
    """The last `count` reports of `kind` from `node`: those of its last attempt, as the program
    reports each command once per attempt."""
    got = reported(w, node, kind)
    if len(got) < count:
        raise AssertionError(f"{node} reported {len(got)} {kind} commands, not {count}: "
                             f"{[(g['cmd'], g['status']) for g in got]}; {op.node_story(w, node)}")
    return got[-count:]


def said(entry):
    out = entry["out"].decode("utf-8", "replace").strip()
    err = entry["err"].decode("utf-8", "replace").strip()
    return f"`{entry['cmd']}` exited {entry['status']}, wrote {out[:200]!r} and {err[:200]!r}"


def published_bytes(w, node, output="answer"):
    """The digest and bytes of `node`'s published `output`, waiting for it."""
    digest = op.published(w, node, output)
    return digest, w.api.artifact(digest)


# --- fixes-13, BS-667: the commands by their names alone, in an image whose PATH lacks them


def path_image(path):
    """A program image as image() makes it, whose configuration's PATH is `path`."""
    try:
        return images.program_image(applets=APPLETS, path=path)
    except images.Unavailable as e:
        raise AssertionError(f"a program's image whose PATH is {path} cannot be built on this host: {e}")


def reader_declaring(w, name, producer, output):
    """BS-667's setting: `producer` an agent on the test model; `name` reading it and declaring
    `output`."""
    require(w)
    main_node(w, name)
    op.agent(w, producer)
    w.inputs[name] = [producer]
    op.declare_output(w, name, output)
    state(w).update(producer=producer)
    w.program(name, programs.done(), image=image())


def by_name_script(w, node, producer, output, file, data):
    """Prints its PATH, then runs each command by its name alone, in /tmp, PATH untouched; then hands
    over a final answer of its own."""
    parts = ["cd /tmp", run_reported(node, "path", ["printf", "%s", '"$PATH"']),
             f"printf %s {programs.q(data.decode())} > {programs.q(file)}",
             run_reported(node, "drome-input", ["drome-input", "list"]),
             run_reported(node, "drome-input", ["drome-input", "read", programs.q(producer)]),
             run_reported(node, "drome-output", ["drome-output", programs.q(output), programs.q(file)]),
             op.hand_over(f"answer of {node} {programs.nonce()}")]
    return "; ".join(parts)

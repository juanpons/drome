# SPDX-License-Identifier: Apache-2.0
"""Area 2.8's support: optional outputs and skipped nodes (BEHAVIOUR-SPECS.md, 2.8; ARCHITECTURE.md,
"drome's API, from area 2.8").

- **A step that needs this area fails as not implemented** until drome's build lists 2.8: each
  Given that declares an optional output, before anything is set up.
- **"A program"** is area 2.6's (support/outputs.py, program_with_outputs): it writes each output
  it hands over in /tmp, runs `drome-output <name> <file>` for it, then hands over its final answer
  as a JSON string. An output it does not hand over it never names.
- **`chk-any`** is a Check that passes on any output: `exit 0`. That it ran is read from the `check`
  records naming it, one per output it judged.
- **Readers** are area 2.6's agent nodes on `tm`, each with a route of its own, answering at once.
  `r<k>` reads `{from: split, output: part-<k>}`; `gather` reads the final answers of r1, r2 and
  r3, and is j1's result; `after-3` reads the final answer of r3.
- **"Skipped"** is a node record `{"node", "state": "skipped", "absent": [...]}`, as GET
  /v0/jobs/<job> then gives the node; it claims no attempt.
"""
import json
import re

from support import contracts as ct
from support import outputs as op
from support import programs

AREA = "2.8"
CHECK = "chk-any"


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, in which an "
                             "output may be optional, and a node reading only absent inputs is skipped")


def state(w):
    return w.proj.setdefault("optional outputs", {})


def declared(text):
    """[(name, optional)] of what a step declares: '"part-1", "part-2" and "part-3", all optional',
    '"part-1" required and "part-2" optional', or '"part-1" and "part-3", "part-3" optional'."""
    names = list(dict.fromkeys(re.findall(r'"([^"]+)"', text)))
    if text.rstrip().endswith("all optional"):
        return [(n, True) for n in names]
    optional = set(re.findall(r'"([^"]+)" optional', text))
    return [(n, n in optional) for n in names]


def quoted(text):
    return re.findall(r'"([^"]+)"', text)


def check_any(w):
    if CHECK not in w.checks:
        w.checks[CHECK] = "exit 0"
        w.apply([w.check_manifest(CHECK)])


def program_declaring(w, name, decl, check=None):
    """`name`, j1's first node, a program declaring the outputs `decl` [(name, optional)], each
    checked by `check` when given."""
    require(w)
    w.job_name = w.job_name or "j1"
    if check is not None:
        if check != CHECK:
            raise AssertionError(f"the scenario's Check is {CHECK}, not {check}")
        check_any(w)
    for output, optional in decl:
        entry = op.declare_output(w, name, output, checks=[check] if check else None)
        if optional:
            entry["optional"] = True
    op.program(w, name, programs.done())
    state(w).update(node=name, declared=decl)


def hands_over(w, name, outputs):
    """`name` hands over `outputs`, each a text of its own, and its final answer."""
    contents = {o: f"{o} of {name} {programs.nonce()}" for o in outputs}
    w.node_spec(name)["program"]["script"] = op.program_with_outputs(contents, f"answer of {name}")
    state(w)["handed"] = list(outputs)


def run(w, names=None):
    op.start(w, "2.6")
    try:
        op.ended(w, names or [state(w)["node"]])
    except AssertionError:
        pass  # what drome did is the Then steps' to judge
    w.settle()


# --- what drome recorded


def attempt_ended(w, name):
    started = w.log().attempts_of(name)
    if not started:
        raise AssertionError(f"the job log records no attempt of {name}")
    a = started[-1].get("attempt")
    ended = w.log().kind("attempt-ended", attempt=a)
    if not ended:
        raise AssertionError(f"the job log holds no attempt-ended record of {a}, the attempt of {name}")
    return a, ended[-1]["body"]


def publications(w, name):
    return [r["body"] for r in ct.publications_of(w.log(), node=name)]


def check_runs(w, check):
    return [r["body"] for r in w.log().kind("check") if ct.check_named(r) == check]


def node_records(w, name):
    return [r["body"] for r in w.log().kind("node") if r["body"].get("node") == name]


def skipped(w, name):
    """The node's `skipped` record, or None."""
    found = [b for b in node_records(w, name) if b.get("state") == "skipped"]
    return found[-1] if found else None


def ending_text(w, body):
    """The ending record and its written text, as one text."""
    from support.records import written
    try:
        text = written(w.api, {"kind": "attempt-ended", "body": body})
    except AssertionError as e:
        text = {"unread": str(e)}
    return json.dumps([body, text], ensure_ascii=False)[:1200]


def told(body):
    return json.dumps(body, ensure_ascii=False)[:600]

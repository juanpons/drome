# SPDX-License-Identifier: Apache-2.0
"""Area 7.8's support: academia checks a training file (BEHAVIOUR-SPECS.md, 7.8; ARCHITECTURE.md,
"drome's API, from area 7.8"). Its scenarios of what `academia validate` names were withdrawn in
batch academia-pin (OQ-79, choice L); BS-616 is left, built on area 7.4's support,
support/academia.py, whose image and training examples it uses as they are.

- **A step that needs this area fails as not implemented** until drome's build lists area 7.8: each
  When, before anything runs. One that needs academia then fails until the image is in containerd.
- **BS-616** (`specs-7.8-v2`, the image the pin's since `specs-academia-pin-v1`). `fmt` is a Check
  whose runs is `/bin/sh -c "<the step's command>"` in the academia image the pin names
  (support/academia_pin.py), judging /run/drome/output. `m1` and `m2` are two Models on one test
  model, as the area's preamble has them, so that a failed Check, a `capability` failure, is tried
  again on the next: `n1` is an agent node of `j1` on `m1`, its output contract `fmt`, declaring
  `seeFailure: true`; its pool and `j1`'s policy are area 1.9's steps (steps/failures.py). The test
  model answers by request: the first a JSON Lines file of 6 of area 7.4's training examples
  (academia.example), one a line, whose lines 2 and 5 are not training examples (each ending with
  the user), the second the same file fixed. "Its report" is the Check's detail, what it printed
  (resources.check_detail).
"""
import json

from support import academia as ac
from support import programs
from support import resources as rs

AREA = "7.8"
CHECK = "fmt"
MODELS = ("m1", "m2")       # BS-616's two Models, on one test model


def state(w):
    return w.proj.setdefault("validate", {})


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError("not implemented: drome's build does not list area 7.8, in which "
                             "academia validate names every example train would refuse")


# --- the files


def examples_file(n, nonce, user_line=None, not_json=None, tool_line=None):
    out = []
    for i in range(1, n + 1):
        e = ac.example(i, nonce)
        if i == user_line:
            e["messages"].append({"role": "user", "content": f"And item {i + 1}? ({nonce})"})
        if i == tool_line:
            e["messages"].insert(1, {"role": "tool", "content": f"item {i} looked up ({nonce})"})
        out.append(f"this line {i} is not JSON ({nonce})" if i == not_json else json.dumps(e))
    return ("\n".join(out) + "\n").encode()


# --- BS-616


def fmt_check(w, name, text):
    """The Check `name`, running `text` in the academia image the pin names."""
    require(w)
    w.checks[name] = text
    state(w)["check"] = {"name": name}


def node_with_check(w, node, check):
    s = state(w)
    if s.get("check", {}).get("name") != check:
        raise AssertionError(f"the scenario declared no Check {check}")
    w.job_name, w.node_name = "j1", node
    first, second = MODELS
    if first not in w.models:
        w.register_model(first)
    if second not in w.models:
        same_model(w, first, second)
    spec = w.node
    spec["model"] = first
    spec["output"] = {"checks": [check], "strength": "executable"}
    spec.setdefault("recovery", {})["seeFailure"] = True
    w.before_apply.append(lambda: register_check(w))


def same_model(w, first, second):
    """`second`: a Model served by the test model that serves `first`."""
    w.doubles[second] = w.doubles[first]
    w.models.append(second)
    w.apply([w.model_manifest(second)])


def register_check(w):
    s = state(w)
    if s.get("registered"):
        return
    s["registered"] = True
    w.apply([w.check_manifest(s["check"]["name"], image=ac.image_ref())])


def answers(w, node, bad_lines, n=6):
    """The test model's answers for `node`, by request: the file with `bad_lines` ending with the
    user, then the same file fixed."""
    nonce = programs.nonce()
    bad = examples_file(n, nonce)
    lines = bad.decode().splitlines()
    for k in bad_lines:
        e = json.loads(lines[k - 1])
        e["messages"].append({"role": "user", "content": f"And item {k + 1}? ({nonce})"})
        lines[k - 1] = json.dumps(e)
    broken = "\n".join(lines) + "\n"
    s = state(w)
    s["answers"] = {"bad": broken, "fixed": bad.decode(), "lines": list(bad_lines)}
    w.script = [{"content": broken}, {"content": bad.decode()}]
    w.tm_by = "request"


def attempts(w, node):
    return [a["attempt"] for a in ac.log(w).attempts_of(node)]


def check_on(w, attempt):
    """The record of fmt's result on `attempt`'s output."""
    name = state(w)["check"]["name"]
    got = [r for r in rs.check_records(w, name) if r.get("attempt") == attempt]
    if not got:
        raise AssertionError(f"the job log holds no result of {name} on the output of {attempt}: "
                             f"{rs.check_records(w, name)}")
    return got[-1]

# SPDX-License-Identifier: Apache-2.0
"""Area 1.18's support: a fenced JSON answer (BEHAVIOUR-SPECS.md, 1.18; ARCHITECTURE.md, "drome and
academia, from specs-fixes-15-v4"), in batch fixes-15.

- **A step that needs this area fails as not implemented** until drome's build lists 1.18: each
  Then checks it first.
- **"n1"**, j1's one node: an agent node on tm granted nothing, whose final answer is the text the
  scenario emits (tm's scripted text), or a program node handing over exactly those bytes
  (support/programs.py, emit). Its output contract is the built-in Check the scenario names,
  `executable`, as BS-675's is. The feature has no Background: tm is registered here.
- **The text emitted**: `{"a": 1}` on a line of its own between a line of three backticks, with
  the language word or none, and a line of three backticks; "a sentence, then" puts a sentence and
  a newline before it.
- **The output** is read through the API from the node's publication record; **the check's
  record** is the `check` record of the Check named, its `fenceRemoved` and `emitted` ("at this
  writing"). The digest emitted is the SHA-256 of the text emitted, and resolves to it.
"""
import hashlib

from support import programs

AREA = "1.18"
SENTENCE = "Here is the answer you asked for."


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, in which an "
                             "agent's answer that is one fenced block is published without its fence")


def state(w):
    if not hasattr(w, "fenced"):
        w.fenced = {}
    return w.fenced


def fence(content, lang=None, before=None):
    text = f"```{lang or ''}\n{content}\n```"
    return f"{before}\n{text}" if before else text


def node(w, name, kind, check):
    if w.node_name is None:
        w.job_name, w.node_name = "j1", name
    if name != w.node_name:
        raise AssertionError(f"the job's node is {w.node_name}, not {name}")
    output = {"strength": "executable", "checks": [check]}
    if kind == "agent":
        if "tm" not in w.models:
            w.register_model("tm")
        w.node = {"kind": "derivation", "model": "tm", "tools": [], "output": output}
    else:
        w.program(name)["output"] = output
    state(w).update(kind=kind, check=check)


def emits(w, text):
    s = state(w)
    if s.get("kind") == "agent":
        w.script = []
        w.final_text = text
    else:
        w.node_spec(w.node_name)["program"]["script"] = programs.emit(text)
    s["text"] = text


def text(w):
    got = state(w).get("text")
    if got is None:
        raise AssertionError("the node was given nothing to emit before this step")
    return got


def published(w, node):
    pubs = [r["body"] for r in w.log().kind("publication") if r["body"].get("node") == node]
    return pubs[-1].get("artifact") if pubs else None


def output_bytes(w, node):
    d = published(w, node)
    if not d:
        raise AssertionError(f"{node} published no output: its state is {w.node_info(node).get('state')!r}")
    return bytes(w.api.artifact(d))


def check_records(w, check):
    return [r["body"] for r in w.log().kind("check") if r["body"].get("check") == check]


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def same_digest(a, b):
    strip = lambda d: str(d or "").split(":", 1)[-1]  # noqa: E731
    return strip(a) == strip(b)

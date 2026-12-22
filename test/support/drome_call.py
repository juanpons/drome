# SPDX-License-Identifier: Apache-2.0
"""Area 10.5's support: a program calls a Tool with `drome-call` (BEHAVIOUR-SPECS.md, 10.5;
ARCHITECTURE.md, "`drome-call`").

- **"A script"** is the command of `n1`, j1's program node: it runs from `/tmp` with
  `/run/drome/bin` first on its PATH, writes the files the step names, and runs each command the
  step quotes, reporting each through REPORTER as area 5.23's commands are (support/
  program_commands.py, run_reported): its words, its exit status, and its standard output and
  error, base64. It hands over no output of its own and ends with status 0, so that what
  `drome-call --output` published is the node's output.
- **`probe`** is the endpoint test tool of area 10.4 (support/ext_tools.py), of class `reads`,
  applied by the first step that names it.
"""
import shlex

from support import ext_tools as xt
from support import program_commands as pc
from support import programs

AREA = "10.5"
ARGS = {"id": "a"}


def state(w):
    return xt.state(w).setdefault("drome-call", {})


def probe(w, name):
    xt.require(w, AREA)
    if name not in w.classes:
        xt.endpoint_tool(w, name, AREA, credential=True)


def node(w, name, tool, commands, files=None, notes=False):
    """`name`, granted `tool`, whose script writes `files` and runs `commands`, in order."""
    probe(w, tool)
    xt.program_node(w, name, [tool])
    if notes:
        xt.with_notes(w, name)
    parts = [pc.in_tmp()]
    for f, text in (files or {}).items():
        parts.append(f"printf %s {programs.q(text)} > {programs.q(f)}")
    for c in commands:
        words = shlex.split(c)
        parts.append(pc.run_reported(name, words[0], [programs.q(x) for x in words]))
    parts.append("exit 0")
    xt.set_script(w, name, "; ".join(parts))
    state(w).update(node=name, tool=tool, commands=list(commands))


def run(w):
    xt.require(w, AREA)
    s = state(w)
    if not s.get("node"):
        raise AssertionError("the scenario gave no node a script that runs drome-call")
    xt.run_programs(w, [s["node"]])


def runs(w, kind="drome-call"):
    """What the node's `kind` commands gave, in the order run: {"cmd", "status", "out", "err"}."""
    return pc.reported(w, state(w)["node"], kind)


def the_run(w, i=0, count=1):
    got = runs(w)
    if len(got) < count:
        from support import outputs as op
        raise AssertionError(f"{state(w)['node']} reported {len(got)} runs of drome-call, not {count}; "
                             f"{op.node_story(w, state(w)['node'])}")
    return got[i]

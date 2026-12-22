# SPDX-License-Identifier: Apache-2.0
"""Program nodes whose output the test knows: the script a producer runs, from what the scenario
said of it (test/steps/artifacts.py, test/steps/edges.py)."""
from support import programs
from support.records import sha256
from support.world import REPORTER


def produce(w, node):
    """Writes `node`'s script from what the scenario said of it: the call that puts a marker in
    its working history, the reads of its inputs, then what it hands over."""
    parts = w.producers.setdefault(node, {})
    spec = w.node_spec(node)
    if not spec.get("program"):
        w.program(node)
    script = []
    if parts.get("gate"):
        script.append(programs.report("gate", node))
    if parts.get("history"):
        script.append(f"{programs.UNIT} call {REPORTER} note={programs.q(parts['history'])} "
                      ">/dev/null")
    if node in w.reading:
        script.append(programs.read_inputs(input_digests(w, node)))
    script.append(parts.get("emit") or programs.done())
    spec["program"]["script"] = "; ".join(script)
    if not parts.get("emit"):
        w.emitted[node] = b'"done"'
    return spec


def input_digests(w, node):
    """The digests of the outputs `node` declares as inputs, as the test computes them, then
    those of the items of each Dataset it declares, as import_artifact() gave them (area 2.5)."""
    out = []
    for src in w.inputs.get(node) or []:
        if src not in w.emitted:
            raise AssertionError(f"the scenario never said what {src}, an input of {node}, "
                                 "emits, so its digest is not known")
        out.append(sha256(w.emitted[src]))
    for d in w.dataset_inputs.get(node) or []:
        out += w.imported.get(d) or []
    return out

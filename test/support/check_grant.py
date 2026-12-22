# SPDX-License-Identifier: Apache-2.0
"""Area 7.16's support: a node's resources while its output is judged (BEHAVIOUR-SPECS.md, 7.16;
ARCHITECTURE.md, "drome and academia, from specs-fixes-15-v4"), in batch fixes-15.

- **A step that needs this area fails as not implemented** until drome's build lists 7.16: the
  Givens check it first.
- **"A host of 2 processors"**: drome started again with `--host-resources`, as area 7.3's
  Background starts it (support/resources.py), declaring `cpus` 2 beside the memory and GPU it
  declares there.
- **"n1"**, j1's one program node, granted REPORTER, declares 2 processors and a wait of 60 seconds
  (FS-338), and hands over an output of its own (support/programs.py, emit_unique).
- **The Check** is a real unit's: its script exits 0, its spec declares `cpus` 2 and
  `maxWaitSeconds` 60. Its `check` record gives its result; drome ends a Check `error` when it
  waits past its wait for its resources (ARCHITECTURE.md, area 7.2's "Checks"), which this
  scenario must not see.
"""
import json

from support import programs
from support import resources as rs

AREA = "7.16"
CHECK = "judge-2cpu"
CPUS = 2
WAIT = 60


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, in which an "
                             "attempt gives back its resources before its output is judged")


def state(w):
    if not hasattr(w, "check_grant"):
        w.check_grant = {}
    return w.check_grant


def host_of(w, cpus):
    from support.process import supports
    if not supports(w.drome.bin, "--host-resources"):
        raise AssertionError("not implemented: drome serve takes no --host-resources, which declares "
                             "what the host offers")
    doc = rs.inventory()
    doc["cpus"] = cpus
    path = w.tmp / "host-resources-cpus.json"
    path.write_text(json.dumps(doc), encoding="utf-8")
    w.serve_with(["--host-name", rs.HOST, "--host-resources", str(path)] + rs.fixed_memory(w, doc))
    state(w)["cpus"] = cpus


def node(w, name, cpus):
    w.job_name, w.node_name = w.job_name or rs.JOB, w.node_name or name
    if name != w.node_name:
        raise AssertionError(f"the job's node is {w.node_name}, not {name}")
    spec = w.program(name, programs.emit_unique(name))
    spec["resources"] = {"cpus": cpus, "maxWaitSeconds": WAIT}
    return spec


def check(w, node_name, cpus, wait):
    w.checks[CHECK] = "exit 0"
    w.check_specs[CHECK] = {"resources": {"cpus": cpus, "maxWaitSeconds": wait}}
    w.apply([w.check_manifest(CHECK)])
    w.node_spec(node_name)["output"] = {"checks": [CHECK], "strength": "executable"}


def check_records(w):
    return [r["body"] for r in w.log().kind("check") if r["body"].get("check") == CHECK]

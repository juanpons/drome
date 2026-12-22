# SPDX-License-Identifier: Apache-2.0
"""Placement derived from labels (area 6.4; ARCHITECTURE.md, "drome's API, from area 6.4").

- **"Served locally" and "served remotely"** are the policy's placement, as in area 2.5
  (World.placement_entry): private content may reach every model the scenario registered but
  those said to be served remotely. Every double stays on the loopback; "local" is what the
  policy says.
- **BS-230's "reads content private to p"** is the Dataset `ds-private`, private to `p`, which
  "n1" declares as its input: its reachable labels are known at admission, which checks the
  declared model `ml` and lets the pool `[ml, mr]` through (FS-163, "Admission is unchanged").
- **BS-281's labels are learnt at run time**: "n0", a program, reads an item of `ds-private` and
  hands over bytes of its own; "n1" reads the output of "n0" and may use only `mr`, its model,
  with no pool. Admission cannot see the labels of "n1" and admits the job; with `ds-private`
  read by "n1" itself, FS-163 would reject it and nothing would run ("For the test session").
- **A program has no model**, so "n0" is on no placement the policy forbids; it is granted only
  REPORTER, which the placement lists as served locally.
"""
import json

from support import programs
from support.producers import produce
from support.records import name_of

PRIVATE = "ds-private"   # the Dataset private to the scenario's principal
UPSTREAM = "n0"          # BS-281's node, whose output carries the labels of PRIVATE
REMOTE = "mr"            # BS-281's one model, served remotely


def private_dataset(w, principal):
    """Registers PRIVATE, private to `principal` and trusted, and imports one item of bytes of
    the scenario's own into it, once."""
    w.api  # noqa: B018 - drome must be there before anything is set up for it
    if PRIVATE not in w.datasets:
        w.datasets[PRIVATE] = {"confidentiality": {"level": "private", "principal": principal},
                               "use": [], "integrity": "trusted"}
        w.apply([w.dataset_manifest(PRIVATE)])
    if not w.imported.get(PRIVATE):
        data = json.dumps(f"item of {PRIVATE} {programs.nonce()}").encode()
        got = w.api.import_artifact(PRIVATE, data)
        digest = (got or {}).get("digest") if isinstance(got, dict) else None
        if not isinstance(digest, str) or len(digest) != 64:
            raise AssertionError(f"import_artifact({PRIVATE}) answered {got!r}, not {{\"digest\"}}")
        w.imported[PRIVATE] = [digest]


def reads_private(w, node, principal):
    """`node` declares PRIVATE as an input."""
    private_dataset(w, principal)
    declared = w.dataset_inputs.setdefault(node, [])
    if PRIVATE not in declared:
        declared.append(PRIVATE)


def reads_private_upstream(w, node, principal):
    """`node` declares the output of UPSTREAM as its input, and UPSTREAM is a program reading an
    item of PRIVATE before it hands over bytes of its own."""
    private_dataset(w, principal)
    w.extra_nodes.setdefault(UPSTREAM, {})
    w.dataset_inputs[UPSTREAM] = [PRIVATE]
    w.reading.add(UPSTREAM)
    text = json.dumps(f"output of {UPSTREAM} {programs.nonce()}")
    w.producers.setdefault(UPSTREAM, {})["emit"] = programs.emit(text)
    w.emitted[UPSTREAM] = text.encode()
    produce(w, UPSTREAM)
    declared = w.inputs.setdefault(node, [])
    if UPSTREAM not in declared:
        declared.append(UPSTREAM)


def agent_on(w, node, model):
    """`node`, an agent on `model`, granted no tool."""
    if model not in w.models:
        raise AssertionError(f"{model} is not a test model of this scenario")
    spec = w.node_spec(node)
    spec.pop("program", None)
    w.producers.pop(node, None)
    spec["model"] = model
    spec.setdefault("tools", [])
    return spec


def served(w, local, remote):
    """Registers the test models `local` and `remote`, in that order, and says which are served
    remotely."""
    for model in [*local, *remote]:
        w.register_model(model)
    w.placement = dict(w.placement or {"level": "private"}, remote=set(remote))


def private_only_local(w):
    """The job's policy, whose placement lists, for private content, the models and tools served
    locally. Registered now, and again, with every tool registered since, when the job is
    admitted."""
    w.policy_of(w.job_name)
    w.placement = dict(w.placement or {}, level="private")
    w.placement.setdefault("remote", set())
    w.apply([w.policy_manifest()])


def pool(w, node, models):
    """`node`'s escalation pool, in order (FS-100)."""
    w.node_spec(node).setdefault("recovery", {}).setdefault("capability", {})["pool"] = list(models)


def attempts_on(w, node, model):
    """The attempt-started records of `node` whose model is `model`, at any version."""
    return [a for a in w.log().attempts_of(node) if name_of(a.get("model")) == model]

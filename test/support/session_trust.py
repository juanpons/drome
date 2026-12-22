# SPDX-License-Identifier: Apache-2.0
"""Support for fixes-13's requests: a request adds no label (area 4.8, BS-669), a node that never asks
(area 4.9, BS-685), and the session's responses trusted by a policy (area 4.10, BS-686 and BS-687)
(BEHAVIOUR-SPECS.md, 4.8 to 4.10; ARCHITECTURE.md, "drome's API, from area 4.9", "from area 4.10"
and "for fixes-13").

- **The job** is area 4.8's Background's (support/requests_to.py): n1 the World's node, n2 to n4
  beside it on routes of their own on `tm`, the owner its approver.
- **A step that needs area 4.9 or 4.10 fails as not implemented** until drome's build lists it: the
  Given that declares `requests`, or that puts the job under a policy trusting the session or the
  owner's policy that decides it.
- **"An artifact labelled public, trusted and with no use restriction"** is the one item of a
  Dataset declared so, imported for the scenario (area 4.8's way for "labelled trusted").
- **`p-trust`** is the job's own policy, named `p-trust`, declaring `sessionResponses: trusted`;
  "the base policy" is the job's policy declaring nothing of it.
- **"The owner's policy"** is the Policy `owner` of `shared`, applied with no restart (FS-961), as
  area 6.1's BS-219 sets it (support/projects.py, owner_policy()); a project's policy is declared
  into `pa` and then named by the Project as its own.
- **"A session response under it"** is a job of `pa`, one agent node on `tm` reading a public,
  trusted item, raising a request to the session, which the session answers through the MCP
  server; its output's publication is then trusted. **"A post of the session to a conversation
  under it"** is the session's post, through the MCP server, to a Conversation of `pa` labelled
  internal, research-only, untrusted, which it joined: the message is read back with the
  conversation's labels (FS-470).
"""
import json

from support import programs
from support import requests_to as rt

AREAS = {"4.9": "a node declaring requests none is not offered the class request",
         "4.10": "a policy may declare the session's responses trusted"}
PUBLIC_TRUSTED = {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}
SOURCE = "ds-public-trusted"
TRUST = "p-trust"


def require(w, area):
    if area not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {area}, in which "
                             f"{AREAS[area]}")


def state(w):
    return w.proj.setdefault("session trust", {})


def source(w, node, name=SOURCE, labels=PUBLIC_TRUSTED, project=None):
    """`node` reads the one item of `name`, declared with `labels` (into `project` when given: an
    owner who is a member of several projects names it, or is refused `project-required`), imported
    for the scenario."""
    w.api  # noqa: B018
    w.datasets[name] = labels
    manifest = w.dataset_manifest(name)
    if project is not None:
        manifest["metadata"]["project"] = project
    w.apply([manifest])
    got = w.api.import_artifact(name, json.dumps(f"item of {name} {programs.nonce()}").encode())
    digest = (got or {}).get("digest") if isinstance(got, dict) else None
    if not isinstance(digest, str):
        raise AssertionError(f"the scenario cannot be set up: import_artifact({name}) answered {got!r}")
    w.imported[name] = [digest]
    declared = w.dataset_inputs.setdefault(node, [])
    if name not in declared:
        declared.append(name)


def publication(w, node):
    found = [r["body"] for r in w.log().kind("publication") if r["body"].get("node") == node]
    if not found:
        raise AssertionError(f"{rt.not_built(w)}the log of {w.job_name} holds no publication of {node}")
    return found[-1]


def publication_labels(w, node):
    """The labels the publication of `node` carries, or those of its digest where it carries none."""
    pub = publication(w, node)
    labels = pub.get("labels")
    if isinstance(labels, dict) and "confidentiality" in labels:
        return labels
    return w.api.labels(pub.get("artifact"))


def end_tool(body):
    """The definition of drome's `end` in a request's body, or None."""
    for t in (body or {}).get("tools") or []:
        f = (t or {}).get("function") or {}
        if f.get("name") in (rt.END, "end"):
            return f
    return None


def classes_offered(body):
    f = end_tool(body)
    if f is None:
        return None
    cls = (((f.get("parameters") or {}).get("properties") or {}).get("class") or {})
    return cls.get("enum")


def trust_policy(w, job):
    """The job's policy named p-trust, declaring sessionResponses trusted."""
    w.policy_of(job)["sessionResponses"] = "trusted"
    w.policy_name = lambda: TRUST


def told(x):
    return json.dumps(x, ensure_ascii=False, default=str)[:600]


def background(w, job):
    """Area 4.8's Background, which area 4.10's steps apply: tm, probe-reads and probe-acts registered,
    and `job` with n1 to n4 on tm, the owner its approver (support/requests_to.py)."""
    if "tm" not in w.models:
        w.register_model("tm")
    if "probe-reads" not in w.classes:
        w.add_tool("probe-reads", "reads")
    if "probe-acts" not in w.classes:
        # Pre-approved at a target (BS-686), so it names its target argument.
        w.add_tool("probe-acts", "acts", {"targetArg": "target"})
    rt.background_job(w, job, ["n1", "n2", "n3", "n4"], "tm")

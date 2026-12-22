# SPDX-License-Identifier: Apache-2.0
"""Batch fixes-20's support for area 6.1: the three layers of a job's policy (BEHAVIOUR-SPECS.md,
6.1, BS-955 to BS-961; ARCHITECTURE.md, "The trust boundary and the session's surface, for batch
fixes-20", "The three layers of a job's policy").

- **The owner's policy** is the Policy `owner` of `shared` (FS-961), applied by the owner with no
  restart (support/projects.py, owner_policy()). **A project's policy** is a Policy declared into
  the project and named by its Project as `policy`; it is named `<project>-policy`, as BS-219's
  is, unless the scenario names it ("boundary", BS-961). **The job's policy** is the one the job
  names: "loose", registered in the job's project with no placement.
- **"Places private content on the model "ma" alone"** is a placement entry for `private` that
  lists that model and no `tools`, so that it binds models alone; "on the tool "probe-reads"
  alone" lists that tool and no `models` (ARCHITECTURE.md: a layer with no list of a kind does not
  bind that kind). Every model a step names is a test model the scenario registers, so that no
  refusal is for a name drome does not hold.
- **"An input private to "p-4711""** is the Dataset `ds-private` of the job's project, declared
  private to that principal, which admission compares against what an import would carry when it
  holds no item yet (ARCHITECTURE.md, "Datasets").
- **A refusal names its layer** as `<name>@<version>`, the form of the reasons at admission and of
  a fence's `refused` record (ARCHITECTURE.md, "A refusal names its layer").
"""
import copy
import json
import re

from support import projects as pj

LOOSE = "loose"           # the job's Policy of BS-958 to BS-961, which has no placement
PRIVATE = "ds-private"    # the Dataset a node reads that is private to the scenario's principal
PUBLIC = "ds-public"
JOB = "jlayers"           # the job BS-958 and BS-961 submit


def state(w):
    return w.proj.setdefault("layers", {})


def models(w, *names):
    """Each test model registered, once."""
    for name in names:
        if name not in w.models:
            w.register_model(name)


def placing(models=None, tools=None, level="private"):
    """A placement of one entry: content of `level` may reach these models, or these tools."""
    entry = {"confidentiality": level}
    if models is not None:
        entry["models"] = list(models)
    if tools is not None:
        entry["tools"] = list(tools)
    return [entry]


def ensure_project(w, project):
    """The Project, declared by the owner with no member but the owner, unless the scenario has
    already declared it: declaring it again without what it holds would drop its policy."""
    if project in w.project_specs:
        return
    answer = pj.set_project(w, project, as_owner_only=True)
    if answer is not None and answer.get("outcome") != "registered":
        raise AssertionError(f"drome answered the Project {project} {answer.get('outcome')!r}: "
                             f"{answer.get('reasons')!r}")


def with_channel(w, spec):
    spec = copy.deepcopy(spec)
    w.ensure_channel()
    if w.channel and "notify" not in spec:
        spec["notify"] = w.channel
    return spec


def next_version(w, project, name):
    versions = state(w).setdefault("versions", {})
    versions[(project, name)] = versions.get((project, name), 0) + 1
    return versions[(project, name)]


def policy_in(w, project, name, spec):
    """The Policy `name` registered in `project`, as `spec`: drome must register it. Returns its
    version."""
    ensure_project(w, project)
    version = next_version(w, project, name)
    pj.registered(w, pj.OWNER, {"apiVersion": "drome/v0", "kind": "Policy",
                                "metadata": {"name": name, "version": version, "project": project},
                                "spec": with_channel(w, spec)})
    return version


def project_policy(w, project, spec, name=None):
    """The Policy `name`, `<project>-policy` unless given, declared into `project`, and then the
    Project declaring it as its own, as BS-219's step does: both of drome's answers, kept as
    "that policy" ({"project", "name", "version", "policy", "declared"})."""
    pj.require(w)
    ensure_project(w, project)
    name = name or f"{project}-policy"
    version = next_version(w, project, name)
    policy = pj.apply_as(w, pj.OWNER, [{"apiVersion": "drome/v0", "kind": "Policy",
                                        "metadata": {"name": name, "version": version,
                                                     "project": project},
                                        "spec": with_channel(w, spec)}])[0]
    declared = pj.set_project(w, project, as_owner_only=True, extra={"policy": name})
    got = {"project": project, "name": name, "version": version, "policy": policy,
           "declared": declared}
    state(w).setdefault("projects", {})[project] = got
    return got


def project_policy_held(w, project, spec, name=None):
    """project_policy(), which drome must admit."""
    got = project_policy(w, project, spec, name)
    problems = admission_problems(w, got)
    if problems:
        raise AssertionError("; ".join(problems))
    return got


def admission_problems(w, p):
    """What keeps "that policy" from being admitted: either answer not registered, or the Project
    not holding it."""
    problems = []
    if (p["policy"] or {}).get("outcome") != "registered":
        problems.append(f"drome answered the policy {p['name']} {(p['policy'] or {}).get('outcome')!r}, "
                        f"with the reasons {(p['policy'] or {}).get('reasons')!r}")
    if p["declared"] is not None and p["declared"].get("outcome") != "registered":
        problems.append(f"drome answered the Project {p['project']} declaring {p['name']} "
                        f"{p['declared'].get('outcome')!r}, with the reasons "
                        f"{p['declared'].get('reasons')!r}")
    if not problems and p["name"] not in json.dumps(pj.project_answer(w, p["project"]), default=str):
        problems.append(f"the Project {p['project']} does not hold the policy {p['name']}")
    return problems


def refused(w, p):
    """The answer that refused "that policy", at its registration or at the Project declaring it,
    and the Project not holding it; or an AssertionError saying what drome did."""
    answers = [a for a in (p["policy"], p["declared"]) if a and a.get("outcome") == "refused"]
    assert answers, (f"drome answered the policy {p['name']} {(p['policy'] or {}).get('outcome')!r} "
                     f"and the Project {p['project']} declaring it "
                     f"{(p['declared'] or {}).get('outcome')!r}; the scenario expects one of them "
                     "refused")
    held = pj.project_answer(w, p["project"])
    assert not (p["declared"] or {}).get("outcome") == "registered" or p["name"] not in json.dumps(held, default=str), (
        f"the Project {p['project']} holds the policy {p['name']}, which drome refused: {held!r}")
    return answers[0]


def named(layer):
    """`<name>@<version>` of a layer drome holds: ("owner", version) for the owner's, or the
    project's policy as project_policy() kept it."""
    return f"{layer[0]}@{layer[1]}"


def owner_layer(w):
    version = w.proj.get("owner_policy_version")
    if not version:
        raise AssertionError("the scenario gave the owner's policy no version")
    return (pj.OWNER_POLICY, version)


def project_layer(w, project):
    got = state(w).get("projects", {}).get(project)
    if not got:
        raise AssertionError(f"the scenario gave {project} no policy")
    return (got["name"], got["version"])


def private_source(w, project, principal):
    """`ds-private` declared into `project`, private to `principal`, trusted; no item imported."""
    ensure_project(w, project)
    labels = {"confidentiality": {"level": "private", "principal": principal}, "use": [],
              "integrity": "trusted"}
    w.datasets[PRIVATE] = labels
    manifest = w.dataset_manifest(PRIVATE)
    manifest["metadata"]["project"] = project
    pj.registered(w, pj.OWNER, manifest)


def submit_placed(w, project, model, principal, policy=None):
    """BS-958's job: one agent node on `model` declaring `ds-private` as an input, of `project`,
    naming `policy` or none, submitted by the owner. Its answer is the scenario's answer, as area
    5.3's "it is admitted" reads it."""
    pj.require(w)
    ensure_project(w, project)
    models(w, model)
    private_source(w, project, principal)
    answer = pj.submit(w, pj.OWNER, JOB, project, pj.agent_node(model), model=model, policy=policy,
                       inputs=[{"dataset": PRIVATE}])
    w.answer = [answer]
    state(w)["submitted model"] = model
    return answer


def attempts_of(w, answer):
    """The attempts drome recorded of a job it answered with an id."""
    if not answer.get("job"):
        return []
    from support.records import Log
    return Log(w.api.view(job=answer["job"], show="log")["records"]).kind("attempt-started")


def other_layers(w, layer):
    """The names of every Policy the scenario holds that is not `layer`'s: the owner's, each
    project's, the job's own "loose", and the base and default policies a job naming none has."""
    names = {pj.OWNER_POLICY, LOOSE, "base", "default"}
    names |= {got["name"] for got in state(w).get("projects", {}).values()}
    names.discard(layer[0])
    return sorted(names)


def names_policy(text, name):
    """`text` names the Policy `name` as `<name>@<version>`."""
    return re.search(r"(?<![\w.-])" + re.escape(name) + r"@\d+", text) is not None


def rejected_naming(w, answer, layer, what):
    """The job was refused at admission, before any attempt, with a reason in the form
    ARCHITECTURE.md gives ("A refusal names its layer"): one reason that names `layer` as
    `<name>@<version>`, the level `private` and the model the job declared, and names no other
    layer's policy."""
    problems = []
    model = state(w).get("submitted model")
    if answer.get("outcome") != "refused":
        problems.append(f"drome answered the job {answer.get('outcome')!r}, with the reasons "
                        f"{answer.get('reasons')!r}")
    started = attempts_of(w, answer)
    if started:
        problems.append(f"the job has {len(started)} attempts")
    if answer.get("outcome") == "refused":
        reasons = [r if isinstance(r, str) else json.dumps(r, ensure_ascii=False)
                   for r in answer.get("reasons") or []]
        fitting = [r for r in reasons if named(layer) in r and "private" in r
                   and re.search(r"\bmodel " + re.escape(model) + r"\b", r)]
        if not fitting:
            problems.append(f"no reason of {reasons!r} names {what}, {named(layer)}, together with "
                            f"private content and the model {model}")
        elif not any(not [n for n in other_layers(w, layer) if names_policy(r, n)] for r in fitting):
            problems.append(f"the reasons naming {named(layer)} also name another layer's policy: "
                            f"{fitting!r}")
    assert not problems, "; ".join(problems) + "; the scenario expects it refused before any attempt, naming " + what


def background(w, project):
    """Area 2.5's Background, as BS-959 and BS-960 need it beside the layers: the job j1 with the
    producer p1 and the node n1, the sources ds-public and ds-private, and the test models ml and
    mr, declared into `project` (None for `default`), the job naming the Policy "loose" there, with
    no placement whatever the scenario's other steps list."""
    from support import programs
    from support.producers import produce
    w.job_name, w.node_name, w.node = "j1", "n1", {}
    w.extra_nodes["p1"] = {}
    text = json.dumps(f"output of p1 {programs.nonce()}")
    w.producers.setdefault("p1", {})["emit"] = programs.emit(text)
    w.emitted["p1"] = text.encode()
    produce(w, "p1")
    if project:
        ensure_project(w, project)
        w.project = project
    for name, labels in ((PUBLIC, {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}),
                         (PRIVATE, {"confidentiality": {"level": "private", "principal": "p-4711"},
                                    "use": [], "integrity": "trusted"})):
        w.datasets[name] = labels
        w.apply([w.dataset_manifest(name)])
    models(w, "ml", "mr")
    w.policy_named = LOOSE
    w.policy = w.policy if w.policy is not None else {}
    w.apply([w.policy_manifest()])

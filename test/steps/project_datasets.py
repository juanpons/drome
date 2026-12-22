# SPDX-License-Identifier: Apache-2.0
"""A Dataset's project (BEHAVIOUR-SPECS.md, 6.2, BS-962 and BS-963; ARCHITECTURE.md, "The trust
boundary and the session's surface, for batch fixes-20", "A Dataset's project"): a job's `dataset`
input and its `appendsTo` resolve in the job's project, then in `shared`, and a name neither holds
is refused as a name no project holds is.

- **A Dataset of a project** is declared into it by the owner. Its items are imported with
  `import_artifact()`, which finds a Dataset named with no project in `default`, then `shared`,
  then the first project by name that holds it (ARCHITECTURE.md, "Not changed here"): so an item
  is imported into a project's Dataset while that project is the only one that holds the name,
  and, for BS-963, pb's "notes" is declared and given its item before pa's is.
- **"The reason given for a Dataset that is not registered"** is the reason drome gives the same
  caller for the same job naming, in the same way, a Dataset that no project holds: the two
  reasons must be the same once each Dataset's and each job's name is taken out (FS-965: the
  refusal does not show what another project holds), each must name its own Dataset, and the
  two refusals' error code and status, when the whole call was refused, must be the same.
- **"Was given"** is what n1's `ready` records list from the Dataset: each entry `{from, artifact,
  dataset, version}` whose `dataset` is "notes" (ARCHITECTURE.md, "Datasets", "A reader is
  pinned"). n1 is a program that hands over an output and ends.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import programs, types  # noqa: E402,F401
from support import projects as pj  # noqa: E402
from support import trust_layers as tl  # noqa: E402
from support.records import Log  # noqa: E402

PROJECTS = ("pa", "pb")


def state(w):
    return w.proj.setdefault("datasets", {})


def project_of(project):
    if project not in PROJECTS:
        raise AssertionError(f"the scenario has no project {project}")


def dataset_in(w, project, name, labels=None):
    """The Dataset `name` declared into `project` by the owner, with `labels` or none."""
    tl.ensure_project(w, project)
    w.datasets[name] = labels
    manifest = w.dataset_manifest(name)
    manifest["metadata"]["project"] = project
    pj.registered(w, pj.OWNER, manifest)


def import_item(w, name, what):
    """One item imported into the Dataset `name`, bytes of the scenario's own: its digest."""
    data = json.dumps(f"{what} {programs.nonce()}").encode()
    got = w.api.import_artifact(name, data)
    digest = (got or {}).get("digest") if isinstance(got, dict) else None
    if not isinstance(digest, str) or len(digest) != 64:
        raise AssertionError(f"import_artifact({name}) answered {got!r}, not {{\"digest\"}}")
    return digest


# --- BS-962: a job does not reach a Dataset of another project


@given('the Dataset "{name:Name}" belongs to "{project:Name}", is private to "{principal:Name}" and '
       'holds one item')
def dataset_of_project(context, name, project, principal):
    w = context.world
    pj.require(w)
    project_of(project)
    dataset_in(w, project, name, {"confidentiality": {"level": "private", "principal": principal},
                                  "use": [], "integrity": "trusted"})
    state(w)["foreign"] = {"name": name, "project": project, "item": import_item(w, name, "an item of " + name)}


@given('"{user:Name}" is a member of "{a:Name}" and of "{b:Name}"')
def member_of_both(context, user, a, b):
    """A member who may declare jobs in each: the Projects declared again with the member beside the
    owner, drome started with `--owner` so that the member is no owner."""
    w = context.world
    if user != pj.SA:
        raise AssertionError(f"the step is about {pj.SA}, not {user}")
    for project in (a, b):
        project_of(project)
        answer = pj.set_project(w, project, [(user, ["Job"], [])])
        if answer is not None and answer.get("outcome") != "registered":
            raise AssertionError(f"drome answered the Project {project} {answer.get('outcome')!r}: "
                                 f"{answer.get('reasons')!r}")
    state(w)["member"] = user


def naming(w, form, name):
    """n1 as BS-962's row names the Dataset: a program reading it as an input, or an effect program
    declaring it as its `appendsTo`. Returns (spec, inputs)."""
    spec = pj.program_node(w)
    if form == "input":
        return spec, [{"dataset": name}]
    spec["touches"] = "effect"
    spec["appendsTo"] = name
    return spec, None


def submits_naming(w, user, project, form, name):
    if user != state(w).get("member"):
        raise AssertionError(f"{user} is not the scenario's member of both projects")
    project_of(project)
    spec, inputs = naming(w, form, name)
    answer = pj.submit(w, user, "jforeign", project, spec, inputs=inputs)
    w.answer = [answer]
    state(w)["tried"] = {"user": user, "project": project, "form": form, "name": name,
                         "answer": answer}


@when('"{user:Name}" submits a job of "{project:Name}" whose node declares an input from the Dataset '
      '"{name:Name}"')
def submits_reading(context, user, project, name):
    submits_naming(context.world, user, project, "input", name)


@when('"{user:Name}" submits a job of "{project:Name}" whose node appends to the Dataset '
      '"{name:Name}"')
def submits_appending(context, user, project, name):
    submits_naming(context.world, user, project, "append", name)


def without_names(answer, *names):
    text = json.dumps(answer.get("reasons"), ensure_ascii=False, sort_keys=True)
    for n in sorted(names, key=len, reverse=True):
        text = text.replace(n, "<name>")
    return text


@then('it is rejected, with the reason given for a Dataset that is not registered')
def rejected_as_unregistered(context):
    """The same caller then submits the same job naming, the same way, a Dataset no project holds;
    both are refused with the same reasons but the names."""
    w = context.world
    tried = state(w).get("tried")
    if tried is None:
        raise AssertionError("the scenario submitted no job naming a Dataset")
    answer = tried["answer"]
    assert answer.get("outcome") == "refused", (
        f"drome answered the job of {tried['project']} naming the Dataset {tried['name']} of "
        f"{state(w)['foreign']['project']} {answer.get('outcome')!r}, with the reasons "
        f"{answer.get('reasons')!r}; the scenario expects it refused")
    nowhere = f"ds-nowhere-{programs.nonce()}"
    spec, inputs = naming(w, tried["form"], nowhere)
    twin = pj.submit(w, tried["user"], "jnowhere", tried["project"], spec, inputs=inputs)
    if twin.get("outcome") != "refused":
        raise AssertionError(f"drome answered a job naming {nowhere}, which no project holds, "
                             f"{twin.get('outcome')!r}: {twin.get('reasons')!r}")
    problems = []
    for what, a, name in (("the job naming " + tried["name"], answer, tried["name"]),
                          ("the job naming " + nowhere, twin, nowhere)):
        if name not in pj.reasons_text(a):
            problems.append(f"{what} was refused with {a.get('reasons')!r}, no reason naming its "
                            f"Dataset {name}")
    for field in ("error", "status"):
        if answer.get(field) != twin.get(field):
            problems.append(f"the refusal of the job naming {tried['name']} has the {field} "
                            f"{answer.get(field)!r}, and that of the one naming {nowhere} "
                            f"{twin.get(field)!r}")
    got = without_names(answer, tried["name"], "jforeign")
    want = without_names(twin, nowhere, "jnowhere")
    if got != want:
        problems.append(f"drome refused the job naming {tried['name']} of "
                        f"{state(w)['foreign']['project']} with the reasons {answer.get('reasons')!r}, "
                        f"and the one naming {nowhere}, which no project holds, with "
                        f"{twin.get('reasons')!r}: not the same reason")
    assert not problems, "; ".join(problems)


# --- BS-963: two projects' Datasets of one name are two Datasets


@given('a Dataset "{a_name:Name}" in "{a:Name}" holding the item "{a_item:Name}", and a Dataset '
       '"{b_name:Name}" in "{b:Name}" holding the item "{b_item:Name}"')
def two_datasets_of_one_name(context, a_name, a, a_item, b_name, b, b_item):
    """`b`'s is declared and given its item first, while it is the only one of that name; then
    `a`'s, which import_artifact() finds before `b`'s by its project's name."""
    w = context.world
    pj.require(w)
    project_of(a), project_of(b)
    if a_name != b_name or (a, b) != PROJECTS:
        raise AssertionError(f"the step is about one name in {PROJECTS[0]} and in {PROJECTS[1]}")
    items = {}
    for project, item in ((b, b_item), (a, a_item)):
        dataset_in(w, project, a_name)
        items[project] = {"item": item, "digest": import_item(w, a_name, item)}
    state(w)["two"] = {"name": a_name, "items": items}


@when('a job of "{a:Name}" and a job of "{b:Name}", each with a node declaring an input from the '
      'Dataset "{name:Name}", run')
def jobs_of_both_run(context, a, b, name):
    w = context.world
    two = state(w).get("two")
    if two is None or two["name"] != name:
        raise AssertionError(f"the scenario declared no Dataset {name} in both projects")
    jobs = {}
    for project in (a, b):
        project_of(project)
        job = f"jnotes-{project}"
        spec = pj.program_node(w)
        answer = pj.submit(w, pj.OWNER, job, project, spec, inputs=[{"dataset": name}])
        if answer.get("outcome") != "admitted" or not answer.get("job"):
            raise AssertionError(f"drome answered the job of {project} reading {name} "
                                 f"{answer.get('outcome')!r}, with the reasons {answer.get('reasons')!r}")
        jobs[project] = job
    for project, job in jobs.items():
        pj.ended(w, job)
    two["jobs"] = jobs


@then('the node of the job of "{project:Name}" was given "{item:Name}" alone')
def node_given_alone(context, project, item):
    w = context.world
    two = state(w).get("two")
    if not two or "jobs" not in two:
        raise AssertionError("no job of the scenario read the Dataset")
    mine = two["items"].get(project)
    if not mine or mine["item"] != item:
        raise AssertionError(f"the scenario gave {project}'s Dataset the item "
                             f"{(mine or {}).get('item')}, not {item}")
    job = pj.job_of(w, two["jobs"][project])
    log = Log(w.api.view(job=job["job"], show="log")["records"])
    ready = log.kind("ready", node=pj.NODE)
    assert ready, f"the log of the job of {project} holds no ready record of {pj.NODE}"
    others = {d["digest"]: p for p, d in two["items"].items()}
    for r in ready:
        given_ = [e.get("artifact") for e in r["body"].get("inputs") or []
                  if isinstance(e, dict) and e.get("dataset") == two["name"]]
        named = [f"{others[d]}'s item" if d in others else d for d in given_]
        assert given_ == [mine["digest"]], (
            f"the node of the job of {project} was given, from {two['name']}, {named}; the scenario "
            f"expects {project}'s item {item} alone")

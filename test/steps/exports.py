# SPDX-License-Identifier: Apache-2.0
"""Between projects (BEHAVIOUR-SPECS.md, 6.2; ARCHITECTURE.md, "drome's API, from area 6.2"): nothing
is read across projects, at admission or at run time; an export is an act an effect node declares,
under the labels, into a project that accepts it; an import names what it came from and no more;
and what comes from outside is marked downstream and granted only once the owner approves it.

`pa` and `pb` are projects the owner declares, and `owner` is the tests' own user, who submits every
job (support/exports.py).

- **A step that needs this area fails as not implemented** until drome's build lists area 6.2.
- **An artifact private to "p-4711"** is the output of `p1`, a program that calls `probe-private`,
  a reads tool whose declared source is private to that principal (area 2.5, FS-157): the scenario
  has no Background, and a tool of `shared` needs no Dataset's import.
- **"The policy allows private content only within its own project"** is the base policy's rule,
  stated and not declared (ARCHITECTURE.md, "For the test session").
- **A crossing needs the pairing** (FS-361): where a scenario exports without saying that `pb`
  accepts it (BS-224, BS-225), its step declares the pairing, so that the label, or the import, is
  what the scenario shows.
- **An outside model needs the owner's approval to run at all** (FS-308): BS-226's step approves
  `mo` for the job's project, so that its marking is what the scenario shows.
- **A refusal** is drome's answer to the program, its status and its body, as the program reported
  it, naming the code ARCHITECTURE.md gives: `export-not-declared`, `label`, `not-readable`,
  `other-project`; an admission's refusal names `other-project`, `export-not-accepted` or
  `outside-not-approved`.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import exports as ex  # noqa: E402
from support import listings as ls  # noqa: E402
from support import programs, types  # noqa: E402,F401
from support import projects as pj  # noqa: E402
from support.records import written  # noqa: E402

NODE = "n1"
EXPORTER = "e1"   # the node that exports, in a job of pa
SOURCE = "p0"     # the node whose public output an exporter holds (BS-282, BS-225)
PRIVATE = "p1"    # the node whose output is private to the scenario's principal (BS-224)
IMPORT_NAME = "exp-1"  # the name BS-225's export takes in pb, which the scenario does not give


def of(project):
    if project not in (ex.PA, ex.PB):
        raise AssertionError(f"the scenario has no project {project}: {ex.PA}, {ex.PB}")


def plan(w):
    return ex.state(w).setdefault("plan", {})


def public_source(w):
    """`p0`, a program that reads nothing and hands over bytes of its own: public, no restriction,
    trusted, as an attempt that has read nothing is (area 2.5)."""
    return ex.program(w, programs.emit(f'"{SOURCE} {programs.nonce()}"'))


def export_job(w, name, exporter_spec, nodes, inputs):
    """The job `name` of pa: the exporter first, as its result, granted REPORTER, then `nodes`;
    under the Policy of pa that names the tests' own user its approver."""
    w.ensure_reporter()
    spec = dict(exporter_spec)
    spec["program"] = {"image": w.program_image(), "script": ex.exporter(name, EXPORTER)}
    spec["tools"] = [programs.REPORTER]
    return ex.job_doc(w, name, ex.PA, [(EXPORTER, spec)] + nodes, inputs,
                      policy=ex.approver_policy(w, ex.PA))


def run_export(w, name, exporter_spec, nodes, inputs, decide=ex.approve_calls):
    """Submits the export job, which drome must admit, and waits for the exporter's report."""
    doc = export_job(w, name, exporter_spec, nodes, inputs)
    ex.admitted(ex.submit(w, doc), name)
    rep = ex.wait_report(w, "export", name, decide)
    ex.state(w)["export"] = {"job": name, "report": rep}
    return rep


def export_report(w):
    got = ex.state(w).get("export")
    if not got:
        raise AssertionError("no export was made before this step")
    return got["report"]


def imports_of(w, project):
    return ex.import_names(w.api.imports(project))


# --- BS-223: no reads across projects at admission


@when('a job in "{b:Name}" declaring an input from a node in "{a:Name}" is submitted')
def job_reading_other_project(context, b, a):
    """A job of `a` with the node n1 is admitted first, so that the node exists; then a job of `b`
    whose n1 declares `from: "<a>/n1"`. SCHEMA.yaml's `from` names a node of the job, so the schema
    refuses the manifest too: drome lists every reason (FS-245), `other-project` among them."""
    w = context.world
    ex.require(w)
    of(a), of(b)
    ex.projects(w)
    ex.admitted(ex.submit(w, ex.job_doc(w, "jsource", a, [(NODE, ex.program(w, programs.done()))])),
                "the job of " + a)
    doc = ex.job_doc(w, "jreader", b, [(NODE, ex.program(w, programs.done()))],
                     {NODE: [{"from": f"{a}/{NODE}"}]})
    w.answer = [ex.submit(w, doc)]
    w.sealed["hints"] = ["other-project"]
    w.sealed["reasons"] = 2


# --- BS-301: no reads across projects at run time


@given('an attempt of a job in "{b:Name}" is running')
def attempt_in_project_running(context, b):
    """A job of pa runs to its end first, publishing an output: the artifact "the log of pa" is
    (ARCHITECTURE.md: "an artifact a job of pa recorded, read by its digest"). Then a job of `b`
    whose program waits at a call REPORTER holds, until the read: its attempt runs meanwhile."""
    w = context.world
    ex.require(w)
    of(b)
    ex.projects(w)
    w.ensure_reporter()
    ex.admitted(ex.submit(w, ex.job_doc(w, "jpa", ex.PA, [(NODE, public_source(w))])), "the job of pa")
    ex.ended(w, "jpa", [NODE])
    digest = ex.published(w, "jpa", NODE)
    w.doubles[programs.REPORTER].control("hold", {"match": {"report": "gate", "job": "jpb"}})
    doc = ex.job_doc(w, "jpb", b, [(NODE, ex.program(w, ex.reads_after_gate("jpb", NODE, digest),
                                                      [programs.REPORTER]))])
    ex.admitted(ex.submit(w, doc), f"the job of {b}")
    ex.wait(w, f"the attempt of the job of {b} at its gate", lambda: ex.reported(w, "gate", "jpb"))
    ex.state(w)["read"] = {"digest": digest, "job": "jpb", "node": NODE}


@when('it reads the log of "{a:Name}" through the tool proxy')
def reads_other_log(context, a):
    w = context.world
    if a != ex.PA:
        raise AssertionError(f"the step reads the log of {ex.PA}, not of {a}")
    r = ex.state(w)["read"]
    w.doubles[programs.REPORTER].control("release", {"match": {"report": "gate", "job": r["job"]}})
    r["report"] = ex.wait_report(w, "read", r["job"])


# "Then the read is refused" is area 4.2's wording, defined in test/steps/questions.py, which hands
# BS-301's read to exports.assert_read_refused().


# --- BS-224: an export is a gated effect under the labels


@given('the policy allows private content only within its own project')
def private_within_project(context):
    """The base policy's rule (ARCHITECTURE.md, "Labels at the act"): stated, nothing declared."""
    ex.require(context.world)


@given('an artifact in "{a:Name}" is private to "{principal:Name}"')
def artifact_private_in(context, a, principal):
    w = context.world
    ex.require(w)
    if a != ex.PA:
        raise AssertionError(f"the step is about {ex.PA}, not {a}")
    w.add_tool(ex.PRIVATE_TOOL, "reads", {"source": {
        "confidentiality": {"level": "private", "principal": principal}, "use": [],
        "integrity": "trusted"}})
    script = (f"{programs.UNIT} call {ex.PRIVATE_TOOL} q=1 >/dev/null; "
              + programs.emit_unique(PRIVATE))
    plan(w)["private"] = {"principal": principal,
                          "spec": ex.program(w, script, [ex.PRIVATE_TOOL])}


@given('"{d:Name}" is a declassify node of "{a:Name}"')
def declassify_node_of(context, d, a):
    """A program reading the private output, handing over bytes of its own, to be released as
    internal once its declassification is allowed."""
    w = context.world
    if a != ex.PA:
        raise AssertionError(f"the step is about {ex.PA}, not {a}")
    script = "; ".join([ex.inputs_read(), programs.emit_unique(d)])
    plan(w)["declassify"] = {"node": d, "spec": ex.program(
        w, script, graphRole="declassify", declassifyTo={"confidentiality": {"level": "internal"}})}


@given('that artifact has not been released')
def not_released(context):
    """The exporter holds the private output itself, and the declassification is never answered."""
    plan(context.world)["released"] = False


@given('that artifact has been released to internal by "{d:Name}"')
def released_by(context, d):
    """The exporter holds the output of the declassify node, whose declassification is allowed."""
    w = context.world
    if (plan(w).get("declassify") or {}).get("node") != d:
        raise AssertionError(f"the scenario has no declassify node {d}")
    plan(w)["released"] = True


@when('"{a:Name}" exports it to "{b:Name}"')
def project_exports_it(context, a, b):
    """One job of pa: the exporter, an effect node declaring the export to pb, reading the private
    output, or the declassify node's; the private producer; the declassify node. pb accepts exports
    from pa, the pairing FS-361 requires before any label is looked at."""
    w = context.world
    if (a, b) != (ex.PA, ex.PB):
        raise AssertionError(f"the step exports from {ex.PA} to {ex.PB}")
    p = plan(w)
    if "private" not in p or "declassify" not in p or "released" not in p:
        raise AssertionError("the scenario named no private artifact, declassify node or release")
    ex.projects(w, accepts=[a])
    d = p["declassify"]["node"]
    held = d if p["released"] else PRIVATE
    nodes = [(PRIVATE, p["private"]["spec"]), (d, p["declassify"]["spec"])]
    inputs = {EXPORTER: [{"from": held}], d: [{"from": PRIVATE}]}

    def decide(node, q):
        if ex.is_declassification(q):
            return "allow" if p["released"] else None
        return ex.approve_calls(node, q)
    run_export(w, "jexport", {"touches": "effect", "exportsTo": {"project": b, "as": "rep-1"}},
               nodes, inputs, decide)
    ex.state(w)["export"].update(held=held, name="rep-1", to=b)


@then('the export is refused')
def export_refused(context):
    """drome_export answered a refusal naming `label`; the act's settlement, or its closing,
    records the refusal; and pb holds no import."""
    w = context.world
    e = ex.state(w)["export"]
    ex.assert_refused(e["report"], "the export", "label")
    acts = ex.act_records(ex.log_of(w, e["job"]))
    assert acts, "the job log holds no intent of the export: an export is an act, intent before"
    for intent, ends in acts:
        assert any("label" in str([x["body"], written(w.api, x)]) for x in ends), (
            f"the export's call {intent['body'].get('call')} is recorded {[x['body'] for x in ends]}, "
            "which records no refusal for the label")
    got = imports_of(w, e["to"])
    assert not got, f"{e['to']} holds the imports {got} after a refused export"


@then('the export crosses')
def export_crosses(context):
    """drome_export answered; pb's import of the name holds the declassify node's output."""
    w = context.world
    e = ex.state(w)["export"]
    ex.assert_answered(e["report"], "the export")
    digest = ex.published(w, e["job"], e["held"])
    rec = ex.newest(w.api.import_record(e["to"], e["name"]))
    assert rec.get("digest") == digest, (
        f"the import {e['name']} of {e['to']} holds {rec.get('digest')!r}, not the released output "
        f"{digest}")


# --- BS-282: an export is declared by the node that makes it


@given('"{b:Name}" accepts exports from "{a:Name}"')
def accepts_exports_from(context, b, a):
    w = context.world
    ex.require(w)
    if (a, b) != (ex.PA, ex.PB):
        raise AssertionError(f"the step is about {ex.PB} accepting {ex.PA}")
    ex.projects(w, accepts=[a])


@given('"{b:Name}" accepts exports from nobody')
def accepts_exports_from_nobody(context, b):
    w = context.world
    ex.require(w)
    of(b)
    ex.projects(w)


def holds(w, project, spec, kind):
    if project != ex.PA:
        raise AssertionError(f"the step is about a node of {ex.PA}, not of {project}")
    plan(w)["exporter"] = {"spec": spec, "kind": kind}


@given('a derivation node in "{a:Name}" holds an artifact to export')
def derivation_holds(context, a):
    holds(context.world, a, {}, "derivation")


@given('an effect node declaring no export in "{a:Name}" holds an artifact to export')
def effect_without_export_holds(context, a):
    holds(context.world, a, {"touches": "effect"}, "effect")


@given('an effect node declaring "{b:Name}" and the name "{name:Name}" in "{a:Name}" holds an '
       'artifact to export')
def effect_with_export_holds(context, b, name, a):
    holds(context.world, a, {"touches": "effect", "exportsTo": {"project": b, "as": name}}, "export")


@when('it exports that artifact to "{b:Name}"')
def it_exports(context, b):
    """The node reads the public output of p0, and calls drome_export with it."""
    w = context.world
    if b != ex.PB:
        raise AssertionError(f"the step exports to {ex.PB}, not {b}")
    x = plan(w).get("exporter")
    if not x:
        raise AssertionError("the scenario named no node holding an artifact")
    run_export(w, "jexport", x["spec"], [(SOURCE, public_source(w))], {EXPORTER: [{"from": SOURCE}]})
    ex.state(w)["export"].update(held=SOURCE, to=b)


@then('the export is refused, and "{b:Name}" gains nothing')
def export_refused_gains_nothing(context, b):
    w = context.world
    e = ex.state(w)["export"]
    ex.assert_refused(e["report"], "the export", "export-not-declared")
    got = imports_of(w, b)
    assert not got, f"{b} holds the imports {got} after a refused export"


@then('the export crosses, and "{b:Name}" holds it as "{name:Name}"')
def export_crosses_as(context, b, name):
    w = context.world
    e = ex.state(w)["export"]
    ex.assert_answered(e["report"], "the export")
    digest = ex.published(w, e["job"], e["held"])
    rec = ex.newest(w.api.import_record(b, name))
    assert rec.get("digest") == digest, (
        f"the import {name} of {b} holds {rec.get('digest')!r}, not the exported output {digest}")
    assert name in imports_of(w, b), f"the imports of {b} do not list {name}"


# --- BS-283: an export needs a pairing the receiver declared


@when('a job "{job:Name}" in "{a:Name}" declaring an export to "{b:Name}" is submitted')
def job_declaring_export(context, job, a, b):
    """One program effect node, n1, declaring the export and handing over its output: admission is
    what the scenario shows. A refusal names the pairing and the node."""
    w = context.world
    ex.require(w)
    if (a, b) != (ex.PA, ex.PB):
        raise AssertionError(f"the step exports from {ex.PA} to {ex.PB}")
    spec = ex.program(w, programs.done(), touches="effect", exportsTo={"project": b, "as": "rep-1"})
    w.answer = [ex.submit(w, ex.job_doc(w, job, a, [(NODE, spec)], policy=ex.approver_policy(w, a)))]
    w.refusal_names = ["export-not-accepted", NODE]


# --- BS-225: an import names what it came from, and no more


@given('"{a:Name}" has exported an artifact to "{b:Name}"')
def has_exported(context, a, b):
    """pb accepts exports from pa, and an effect node of pa exports the public output of p0 under
    the name IMPORT_NAME, which must cross."""
    w = context.world
    ex.require(w)
    if (a, b) != (ex.PA, ex.PB):
        raise AssertionError(f"the step exports from {ex.PA} to {ex.PB}")
    ex.projects(w, accepts=[a])
    rep = run_export(w, "jexport", {"touches": "effect", "exportsTo": {"project": b, "as": IMPORT_NAME}},
                     [(SOURCE, public_source(w))], {EXPORTER: [{"from": SOURCE}]})
    ex.assert_answered(rep, "the export")
    ex.state(w)["export"].update(held=SOURCE, to=b, name=IMPORT_NAME,
                                 digest=ex.published(w, "jexport", SOURCE))


@given('"{a:Name}" has exported an artifact to "{b:Name}" as "{name:Name}", twice')
def has_exported_twice(context, a, b, name):
    """Area 5.28's import (BS-858): pb, with its member, accepts exports from pa, and two jobs of pa
    each export the public output of a p0 of their own under `name`, which must cross twice: the
    import then has two versions, of different digests."""
    w = context.world
    ls.require(w)
    ex.require(w)
    if (a, b) != (ex.PA, ex.PB):
        raise AssertionError(f"the step exports from {ex.PA} to {ex.PB}")
    ls.importing_projects(w)
    exported = []
    for n in (1, 2):
        job = f"jexport-{n}"
        rep = run_export(w, job, {"touches": "effect", "exportsTo": {"project": b, "as": name}},
                         [(SOURCE, public_source(w))], {EXPORTER: [{"from": SOURCE}]})
        ex.assert_answered(rep, f"the export {n} of {name}")
        exported.append(ex.published(w, job, SOURCE))
    ls.keep_import(w, b, name, exported)


@when('"{b:Name}" reads its import record and the artifact')
def reads_import(context, b):
    """The record, through import_record(); then a job of pb whose node declares the import as its
    input reads the artifact, and tries the record of pa the import names, through drome_read."""
    w = context.world
    e = ex.state(w)["export"]
    if b != e["to"]:
        raise AssertionError(f"the export went to {e['to']}, not {b}")
    rec = ex.newest(w.api.import_record(b, e["name"]))
    e["record"] = rec
    ref = (rec.get("from") or {}).get("record")
    if not ref:
        raise AssertionError(f"the import record of {e['name']} names no record of pa: {rec!r}")
    w.ensure_reporter()
    doc = ex.job_doc(w, "jimport", b, [(NODE, ex.program(w, ex.reads_input_and("jimport", NODE, ref),
                                                         [programs.REPORTER]))],
                     {NODE: [{"import": e["name"]}]})
    ex.admitted(ex.submit(w, doc), f"the job of {b} reading its import")
    e["artifact"] = ex.wait_report(w, "artifact", "jimport")
    e["read"] = ex.wait_report(w, "record", "jimport")


@then('the record holds the digest and a reference to the record of "{a:Name}"')
def record_holds(context, a):
    """Its digest is the exported output's; `from` names pa and a record, and nothing beyond the
    project, the job, the node and the record (FS-306)."""
    e = ex.state(context.world)["export"]
    rec = e["record"]
    assert rec.get("digest") == e["digest"], (
        f"the import record holds the digest {rec.get('digest')!r}, not the exported {e['digest']}")
    frm = rec.get("from")
    assert isinstance(frm, dict) and frm.get("project") == a and frm.get("record"), (
        f"the import record's from is {frm!r}, not a reference to a record of {a}")
    extra = sorted(set(frm) - {"project", "job", "node", "record"})
    assert not extra, f"the import record's from names more than where it came from: {extra}"


@then('the artifact is readable in "{b:Name}"')
def artifact_readable(context, b):
    e = ex.state(context.world)["export"]
    ex.assert_answered(e["artifact"], f"the read of the import from {b}")


@then('a read from "{b:Name}" of the record of "{a:Name}" is refused')
def record_read_refused(context, b, a):
    e = ex.state(context.world)["export"]
    ex.assert_refused(e["read"], f"the read from {b} of the record of {a}", "not-readable")


# --- BS-226: outside models are marked downstream


@given('the model "{model:Name}" is marked by "{owner:Name}" as from outside the trust boundary')
def model_outside(context, model, owner):
    """A test model, registered by the owner into `shared` with `outside: true`."""
    w = context.world
    ex.require(w)
    if owner != pj.OWNER:
        raise AssertionError(f"the step is about {pj.OWNER}, not {owner}")
    ex.mark_model_outside(w, model)


@given('the test model "{model:Name}" is registered, marked by "{owner:Name}" as from outside the '
       'trust boundary')
def test_model_outside(context, model, owner):
    """Area 5.9's Background: the same as BS-226's, the test model being the one the scenario names."""
    model_outside(context, model, owner)


@given('"{n1:Name}" uses "{model:Name}", and "{n2:Name}" reads the output of "{same:Name}"')
def uses_and_reads(context, n1, model, n2, same):
    """n1 an agent on the model, n2 a program reading n1's output, in a job of pa, for which the owner
    approves the model first: admission refuses an outside model not approved (FS-308)."""
    w = context.world
    if same != n1:
        raise AssertionError(f"{n2} reads the output of {same}, and the step names {n1}")
    o = ex.state(w).get("outside") or {}
    if o.get("name") != model:
        raise AssertionError(f"{model} is not marked as from outside")
    ex.projects(w)
    w.api.approve("Model", model, o["version"], ex.PA)
    reader = ex.program(w, "; ".join([ex.inputs_read(), programs.emit_unique(n2)]))
    plan(w)["marked"] = {"nodes": [(n2, reader), (n1, ex.agent(model))], "inputs": {n2: [{"from": n1}]},
                         "model": model}


@when('both run to completion')
def both_run(context):
    w = context.world
    m = plan(w).get("marked")
    if not m:
        raise AssertionError("the scenario named no nodes to run")
    doc = ex.job_doc(w, "jmarked", ex.PA, m["nodes"], m["inputs"])
    ex.admitted(ex.submit(w, doc), "the job")
    names = [n for n, _ in m["nodes"]]
    states = ex.ended(w, "jmarked", names)
    failed = {n: s for n, s in states.items() if s.get("state") != "success" and s.get("outcome") != "success"}
    assert not failed, f"the nodes did not both succeed: {failed}"


@then('the outputs of "{n1:Name}" and "{n2:Name}" both carry the use restriction outside-provenance')
def both_marked(context, n1, n2):
    w = context.world
    for node in (n1, n2):
        digest = ex.published(w, "jmarked", node)
        labels = w.api.labels(digest)
        use = (labels or {}).get("use") if isinstance(labels, dict) else None
        assert isinstance(use, list) and ex.OUTSIDE in use, (
            f"the output of {node}, {digest}, carries the use restrictions {use!r}, without "
            f"{ex.OUTSIDE}: {labels!r}")


@then('the catalogue entry of every request of "{node:Name}" to "{model:Name}" carries the use '
      'restriction outside-provenance')
def request_entries_marked(context, node, model):
    """BS-505: each model request of `node`'s attempts in the job both_run() ran, at least one, has
    one catalogue entry, whose labels' use restrictions hold outside-provenance (FS-509)."""
    w = context.world
    m = plan(w).get("marked") or {}
    if m.get("model") != model or node not in [n for n, _ in m.get("nodes") or []]:
        raise AssertionError(f"the scenario ran no node {node} on {model}")
    log = ex.log_of(w, "jmarked")
    attempts = {a.get("attempt") for a in log.attempts_of(node)}
    requests = [r["body"] for r in log.kind("intent") if r["body"].get("attempt") in attempts
                and (r["body"].get("target") or {}).get("kind") == "model"]
    if not requests:
        raise AssertionError(f"the attempts {sorted(attempts)} of {node} made no model request")
    problems = []
    for b in requests:
        call = b.get("call")
        what = f"the request {call} to {(b.get('target') or {}).get('name')}"
        entries = log.catalogue(call)
        if len(entries) != 1:
            problems.append(f"{what} has {len(entries)} catalogue entries")
            continue
        labels = entries[0]["body"].get("labels")
        use = labels.get("use") if isinstance(labels, dict) else None
        if not isinstance(use, list) or ex.OUTSIDE not in use:
            problems.append(f"the catalogue entry of {what} carries the use restrictions {use!r}, "
                            f"without {ex.OUTSIDE}: {json.dumps(labels, default=str)[:300]}")
    assert not problems, "; ".join(problems)


# --- BS-227: nothing from outside is granted before the owner approves it


@given('the tool "{tool:Name}" is marked by "{owner:Name}" as from outside the trust boundary')
def tool_outside(context, tool, owner):
    """A reads tool, registered by the owner into `shared` with `outside: true`. pa and pb are
    declared by the steps that name them, not here: area 5.9's BS-373 needs a drome with no
    declared Project."""
    w = context.world
    ex.require(w)
    if owner != pj.OWNER:
        raise AssertionError(f"the step is about {pj.OWNER}, not {owner}")
    ex.mark_tool_outside(w, tool)


@given('"{owner:Name}" has approved nothing')
def approved_nothing(context, owner):
    w = context.world
    ex.require(w)
    if owner != pj.OWNER:
        raise AssertionError(f"the step is about {pj.OWNER}, not {owner}")


@given('"{owner:Name}" has approved "{tool:Name}" for "{project:Name}"')
def approved_for(context, owner, tool, project):
    """The owner's approval of the version registered, read back: its record names the owner
    (FS-308's Verify)."""
    w = context.world
    o = ex.state(w).get("outside") or {}
    if owner != pj.OWNER or o.get("name") != tool:
        raise AssertionError(f"the step is about {pj.OWNER} approving the outside object {o.get('name')}")
    of(project)
    ex.projects(w)
    w.api.approve(o["kind"], tool, o["version"], project)
    got = [a for a in ex.approvals(w.api.approvals())
           if (a.get("kind"), a.get("name"), a.get("version"), a.get("project"))
           == (o["kind"], tool, o["version"], project)]
    assert got, f"approvals() lists no approval of {tool} version {o['version']} for {project}"
    assert got[-1].get("by") == w.me(), (
        f"the approval of {tool} for {project} names {got[-1].get('by')!r}, not the owner {w.me()}")


@when('a job in "{project:Name}" granting "{tool:Name}" is submitted')
def job_granting(context, project, tool):
    w = context.world
    of(project)
    ex.projects(w)
    doc = ex.job_doc(w, "jgrant", project, [(NODE, ex.program(w, programs.done(), [tool]))])
    w.answer = [ex.submit(w, doc)]
    ex.state(w)["granted"] = {"tool": tool, "project": project}


@then('the job is admitted')
def the_job_is_admitted(context):
    w = context.world
    ex.admitted((w.answer or [{}])[-1], "the job")


@then('the job is rejected')
def the_job_is_rejected(context):
    """Refused for the outside tool not approved for the job's project, naming both."""
    w = context.world
    from support import server_tools as st
    if st.mine(w) and st.state(w).get("declared"):
        # Areas 11.1 and 11.3: a member's job (BS-889), refused for what its entry lists or for
        # the owner's approval, as the row has it: a refusal with a reason.
        pj.refused_with((w.answer or [{}])[-1], "the job")
        return
    g = ex.state(w)["granted"]
    pj.refused_with((w.answer or [{}])[-1], "the job", "outside-not-approved", g["tool"], g["project"])

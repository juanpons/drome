# SPDX-License-Identifier: Apache-2.0
"""The receipt (BEHAVIOUR-SPECS.md, 5.6; ARCHITECTURE.md, "drome's API, from area 5.6"): every
artifact that leaves drome leaves with what established it, and with what was not checked.

The world is support/receipts.py's: j1, one agent node n1 on the test model, discharged by the
default contract; a Given may give its lineage a Dataset to read, a check no measurement stands
behind, or a Dataset private to a principal. What a receipt must hold is recomputed from the job
log (support/receipts.py), never from drome's tables.

- **BS-202 reads the result through each surface** as area 5.1 drives them: the MCP server, the
  CLI and the library, each asked for the result of the job.
- **BS-205's declarer** is "person-2", a member of the default project who is not among the
  readers of "p-4711"; "person-1" is, and reads the receipt to see its labels.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import acceptance as ac  # noqa: E402
from support import answerers, frontdoor, types  # noqa: E402,F401
from support import erasure as er  # noqa: E402
from support import receipts as rc  # noqa: E402
from support.records import name_of  # noqa: E402
from support.world import ACCEPT  # noqa: E402

PRINCIPAL_READER = answerers.PERSON_1
STRANGER = answerers.PERSON_2


# --- the Background, and the jobs it is made into


@given('"{job:Name}" is discharged')
def is_discharged(context, job):
    """The job is described now and run by the step that acts on it, since a Given may still
    change its lineage."""
    rc.discharged_job(context.world, job)


@given('"{job:Name}" is abandoned, having delivered its best result')
def is_abandoned(context, job):
    """Not the Background's job: the same world, named "j2", whose budget the third response
    exhausts after a first result that passed one of its two checks."""
    rc.abandoned_job(context.world, job)


@given('"{job:Name}" is discharged, its one agent node "{node:Name}" declared on the test model '
       '"{first:Name}" with the escalation pool "{a:Name}" and "{b:Name}", having failed its first '
       'attempt on "{same:Name}" with class "{cls:Name}" and succeeded on "{second:Name}"')
def is_discharged_after_escalation(context, job, node, first, a, b, same, cls, second):
    """BS-449: described now, run by the step that reads its receipt, as the Background's j1."""
    if same != first:
        raise AssertionError(f"{node} is declared on {first}, and its first attempt said to run on {same}")
    rc.escalated_job(context.world, job, node, first, [a, b], cls, second)


# --- BS-202: every surface


@when("the result of \"{job:Name}\" is fetched through the MCP server, the CLI and the Python library")
def fetched_three_ways(context, job):
    """The job is run to its outcome; then each surface is asked for its result, through area
    5.11's `view` with `show` `result`: `drome mcp`'s tool `view`, `drome view <job> --show result`,
    and `client.view(job=job, show="result")`."""
    w = context.world
    rc.of_job(w, job)
    rc.decided(w)
    got = {}
    mcp = frontdoor.Mcp([str(w.drome.bin), "--socket", str(w.drome.socket), "mcp"]).start()
    w.watchers.append(mcp)
    if "view" not in (mcp.tools or {}):
        raise AssertionError(f"the MCP server offers no tool view; it offers {sorted(mcp.tools or {})}")
    answer = mcp.call("view", {"job": w.job_id, "show": "result"})
    assert not answer["isError"], f"the MCP server refused the result of {job}: {answer['text'][:300]!r}"
    assert answer["json"] is not None, f"the MCP tool view answered no JSON: {answer['text'][:300]!r}"
    got["the MCP server"] = rc.result_object(answer["json"])
    out = frontdoor.cli(w.drome.bin, w.drome.socket, "view", w.job_id, "--show", "result")
    assert out["status"] == 0 and out["json"] is not None, (
        f"`drome view {w.job_id} --show result` exited with status {out['status']} and printed "
        f"{out['stdout'][:300]!r}: {out['stderr'].strip()[-300:]!r}")
    got["the CLI"] = rc.result_object(out["json"])
    got["the Python library"] = rc.delivered(w)
    rc.state(w)["surfaces"] = got


@then("each comes with a receipt whose subject is the result's digest")
def each_has_receipt(context):
    """The artifact each delivers is the output n1 published, and each receipt's subject is it."""
    w = context.world
    expected = rc.published(w)
    for surface, doc in rc.state(w)["surfaces"].items():
        assert isinstance(doc, dict), f"{surface} delivered {doc!r}, not an object"
        assert doc.get("artifact") == expected, (
            f"{surface} delivered the artifact {doc.get('artifact')!r}; the result n1 published is "
            f"{expected}")
        receipt = doc.get("receipt")
        assert isinstance(receipt, dict), (f"{surface} delivered the result with no receipt: "
                                           f"{sorted(doc)}")
        assert receipt.get("subject") == expected, (
            f"the receipt {surface} delivered has the subject {receipt.get('subject')!r}, not the "
            f"result's digest {expected}")


@then('each receipt states the outcome "{outcome:Name}"')
def each_outcome(context, outcome):
    w = context.world
    for surface, doc in rc.state(w)["surfaces"].items():
        receipt = (doc or {}).get("receipt")
        assert isinstance(receipt, dict), f"{surface} delivered the result with no receipt"
        assert receipt.get("outcome") == outcome, (
            f"the receipt {surface} delivered states the outcome {receipt.get('outcome')!r}, not "
            f"{outcome!r}")


# --- reading a receipt by its artifact's digest


@when("the receipt of the result of \"{job:Name}\" is read")
def receipt_of_result(context, job):
    """The job is run, then the receipt is read by the digest of the artifact result(job)
    delivers, through the library."""
    w = context.world
    rc.of_job(w, job)
    rc.decided(w)
    got = rc.delivered(w)
    artifact = got.get("artifact")
    assert isinstance(artifact, str) and len(artifact) == 64, (
        f"view(job={w.job_id}, show='result') delivers the artifact {artifact!r}")
    state = rc.state(w)
    state["artifact"] = artifact
    state["receipt"] = rc.receipt_of(w, artifact)


@when("the receipt of that artifact is read")
def receipt_of_that(context):
    """The abandoned job's best sample: the artifact result(job) delivers."""
    w = context.world
    rc.decided(w)
    got = rc.delivered(w)
    artifact = got.get("artifact")
    assert got.get("state") == "abandoned" and isinstance(artifact, str), (
        f"view(job={w.job_id}, show='result') gives {got!r}, not an abandoned job's best sample")
    state = rc.state(w)
    state["artifact"] = artifact
    state["receipt"] = rc.receipt_of(w, artifact)


@then('it states the outcome "{outcome:Name}"')
def states_outcome(context, outcome):
    state = rc.state(context.world)
    receipt = state["receipt"]
    assert receipt.get("subject") == state["artifact"], (
        f"the receipt's subject is {receipt.get('subject')!r}, not the artifact {state['artifact']}")
    assert receipt.get("outcome") == outcome, (
        f"the receipt states the outcome {receipt.get('outcome')!r}, not {outcome!r}")


# --- BS-203: the checks, and what stood behind the result


@then("it lists every check behind the result with its version and result, matching lineage")
def lists_checks(context):
    """Each check of the acceptance record that decided the result, and each `check` record of its
    output contracts, is listed once with its version and result, by its role and by what it
    judged; and nothing else is."""
    w = context.world
    state = rc.state(w)
    receipt = state["receipt"]
    want = sorted(rc.expected_checks(w.log(), state["artifact"]), key=str)
    got = sorted(rc.receipt_checks(receipt), key=str)
    assert any(c[0] == "acceptance" for c in want), (
        "the log holds no acceptance record of the result, so there is nothing to match the receipt to")
    assert got == want, (f"the receipt lists the checks (role, check, version, result, judged) {got}; "
                         f"the log holds {want}")


@then("it records the attempts behind each fanned-out step, the spend in tokens, money and time, and "
      "each step's model and serving configuration, matching the log")
def records_behind(context):
    """`behind`: one step for each node of the lineage, n1, with its attempts counted from the
    log and the Model it was admitted under, as registered; the spend in money the sum of the
    settlements' costUsd, in tokens the sum of their tokensIn and tokensOut, in seconds present
    and not negative."""
    w = context.world
    receipt = rc.state(w)["receipt"]
    log = w.log()
    behind = receipt.get("behind")
    assert isinstance(behind, dict), f"the receipt has no `behind`: {sorted(receipt)}"
    steps = {s.get("node"): s for s in behind.get("steps") or [] if isinstance(s, dict)}
    attempts = rc.attempts_by_node(log)
    assert sorted(steps) == sorted(attempts), (
        f"the receipt has steps for {sorted(steps)}; the log has attempts of {sorted(attempts)}")
    for node, n in attempts.items():
        assert steps[node].get("attempts") == n, (
            f"the receipt counts {steps[node].get('attempts')!r} attempts of {node}; the log "
            f"records {n}")
    model = steps[w.node_name].get("model")
    name = w.node.get("model")
    want = {"name": name, "version": w.model_versions[name], "endpoint": w.doubles[name].endpoint,
            "contextWindow": w.windows.get(name, 32768)}
    assert isinstance(model, dict) and {k: model.get(k) for k in want} == {
        "name": want["name"], "version": want["version"], "endpoint": want["endpoint"],
        "contextWindow": want["contextWindow"]}, (
        f"the receipt gives the model of {w.node_name} as {model!r}; it ran under {want}")
    spend = behind.get("spend")
    assert isinstance(spend, dict), f"`behind` has no spend: {sorted(behind)}"
    missing = [k for k in ("tokensIn", "tokensOut", "usd", "seconds")
               if not isinstance(spend.get(k), (int, float)) or isinstance(spend.get(k), bool)]
    assert not missing, f"the spend has no number for {missing}: {spend}"
    usd = rc.spend_usd(log)
    assert usd > 0 and abs(spend["usd"] - usd) <= rc.EPS, (
        f"the receipt gives the spend as {spend['usd']} US dollars; the settlements cost {usd}")
    tokens = rc.spend_tokens(log)
    assert tokens[0] > 0, f"the settlements of {w.job_name} record no tokensIn: a model request was made"
    assert (spend["tokensIn"], spend["tokensOut"]) == tokens, (
        f"the receipt gives the spend in tokens as in {spend['tokensIn']}, out {spend['tokensOut']}; "
        f"the settlements record in {tokens[0]}, out {tokens[1]}")
    assert spend["seconds"] >= 0, f"the receipt gives the spend in time as {spend['seconds']} seconds"


@then('the step of "{node:Name}" in it counts {n:d} attempt and names the model "{model:Name}"')
@then('the step of "{node:Name}" in it counts {n:d} attempts and names the model "{model:Name}"')
def step_counts_and_names(context, node, n, model):
    """BS-449 (FS-283): the step's `attempts`, and its `model` the one whose attempt made the
    result, by name and the version registered, which it ran under."""
    w = context.world
    setup = rc.escalation_problems(w, w.log())
    if setup:
        raise AssertionError("the scenario cannot be set up: " + "; ".join(setup))
    receipt = rc.state(w)["receipt"]
    steps = [s for s in ((receipt.get("behind") or {}).get("steps") or [])
             if isinstance(s, dict) and s.get("node") == node]
    assert len(steps) == 1, (f"the receipt has {len(steps)} steps of {node}: "
                             f"{(receipt.get('behind') or {}).get('steps')!r}")
    got = steps[0]
    named = got.get("model")
    name = name_of(named.get("name")) if isinstance(named, dict) else None
    version = named.get("version") if isinstance(named, dict) else None
    problems = []
    if got.get("attempts") != n:
        problems.append(f"it counts {got.get('attempts')!r} attempts, not {n}")
    if (name, version) != (model, w.model_versions.get(model)):
        problems.append(f"it names the model {named!r}, not {model} version {w.model_versions.get(model)}")
    assert not problems, f"the step of {node} in the receipt: " + "; ".join(problems)


# --- BS-204: what was not checked


@given('the lineage of the result of "{job:Name}" reads one input from the declared source '
       '"{source:Name}" and passes one check with no measured false-positive rate')
def lineage_unchecked(context, job, source):
    """n1 declares the Dataset `source`, public and trusted, as an input; the contract is the
    default check and an unvalidated one, which a measured check lets a contract stand on."""
    w = context.world
    rc.of_job(w, job)
    rc.reads_dataset(w, w.node_name, source, dict(rc.PUBLIC))
    ac.set_check(w, rc.UNVALIDATED, ac.exits(0), measured=False)
    ac.declare(w, checks=[ACCEPT, rc.UNVALIDATED])
    rc.state(w)["source"] = source


@then("it names that input and that check as not checked")
def names_unchecked(context):
    """`notChecked` lists the edge from the Dataset, read by n1, and the unvalidated check at the
    version the contract applied; not the measured one; and the receipt is not `complete`."""
    w = context.world
    state = rc.state(w)
    receipt = state["receipt"]
    not_checked = receipt.get("notChecked")
    assert isinstance(not_checked, dict), f"the receipt has no `notChecked`: {sorted(receipt)}"
    inputs = not_checked.get("inputs") or []
    want = {"source": {"dataset": state["source"]}, "readBy": w.node_name}
    assert any(isinstance(i, dict) and {k: i.get(k) for k in want} == want for i in inputs), (
        f"the receipt does not name {want} among the inputs it did not check: {inputs}")
    checks = {rc.name_of(c.get("check")): str(c.get("version"))
              for c in not_checked.get("checks") or [] if isinstance(c, dict)}
    version = rc.acceptance_checks_of(w.log(), state["artifact"]).get(rc.UNVALIDATED)
    assert version is not None, f"the contract applied no {rc.UNVALIDATED} to the result"
    assert checks.get(rc.UNVALIDATED) == version, (
        f"the receipt does not name {rc.UNVALIDATED}@{version} among the checks it did not "
        f"measure: {not_checked.get('checks')}")
    assert rc.MEASURED not in checks, (f"the receipt names {rc.MEASURED}, a measured check, as "
                                       f"not checked: {not_checked.get('checks')}")
    assert receipt.get("complete") is False, (
        f"the receipt names what it did not check and says `complete` is {receipt.get('complete')!r}")


# --- BS-205: the result's labels


@given('the result of "{job:Name}" is private to "{principal:Name}"')
def result_private(context, job, principal):
    """n1 declares as an input an item of a Dataset private to `principal`, which its request
    carries, so that what it answers is private to it; the policy lets "person-1" alone read what
    is private to `principal`, and "person-2", a member of the project, is not among its readers.
    The members file is read when drome starts, so it is written before the job is admitted."""
    w = context.world
    rc.of_job(w, job)
    w.member(STRANGER, ["Job"], [])
    labels = {"confidentiality": {"level": "private", "principal": principal}, "use": [],
              "integrity": "trusted"}
    rc.reads_dataset(w, w.node_name, "ds-private", labels)
    w.policy_of(job)["readers"] = [{"principal": principal, "people": [PRINCIPAL_READER]}]
    rc.state(w)["principal"] = principal


@when('a declarer not allowed "{principal:Name}" asks for the receipt')
def declarer_asks(context, principal):
    """The job is run to its result; the artifact is the one n1 published, which carries the
    principal (checked, since the scenario says it does); "person-2" asks for its receipt."""
    w = context.world
    state = rc.state(w)
    assert state.get("principal") == principal, f"the scenario made no result private to {principal}"
    rc.decided(w)
    artifact = rc.published(w)
    got = w.api.labels(artifact)
    conf = (got or {}).get("confidentiality") or {}
    held = conf.get("principal")
    held = held if isinstance(held, list) else [held]
    assert conf.get("level") == "private" and principal in held, (
        f"the result {artifact} carries the labels {got!r}, not private to {principal}")
    state["artifact"] = artifact
    state["asked"] = answerers.call(w.drome.socket, STRANGER, "artifact", artifact, receipt=True)


@then("the request is refused")
def request_refused(context):
    """Refused 403 `labels`, naming the principal, as artifact()'s refusal is. Area 6.5 says the
    same of an erasure asked by anyone but the owner (BS-233), refused 403 as not the owner's:
    that request, once a step of that area made it, is the one judged."""
    if er.state(context.world).get("request"):
        er.assert_request_refused(context.world)
        return
    asked = rc.state(context.world)["asked"]
    refused = asked.get("refused")
    assert refused, f"the request was not refused: {asked}"
    assert refused.get("status") == 403, f"the request was refused {refused.get('status')}, not 403: {refused}"
    body = refused.get("body") if isinstance(refused.get("body"), dict) else {}
    assert (refused.get("error") or body.get("error")) == "labels", (
        f"the refusal's error is {refused.get('error')!r}, not labels: {refused}")
    principal = rc.state(context.world)["principal"]
    assert principal in (body.get("principals") or []), (
        f"the refusal names the principals {body.get('principals')!r}, not {principal}")


@then('the receipt is labelled private to "{principal:Name}"')
def labelled_private(context, principal):
    """As "person-1", whom the policy's readers list for the principal, reads the receipt."""
    w = context.world
    state = rc.state(w)
    receipt = answerers.ok(w.drome.socket, PRINCIPAL_READER, "artifact", state["artifact"], receipt=True)
    assert isinstance(receipt, dict), f"the receipt {PRINCIPAL_READER} read is {receipt!r}"
    labels = receipt.get("labels")
    conf = (labels or {}).get("confidentiality") or {}
    held = conf.get("principal")
    held = held if isinstance(held, list) else [held]
    assert conf.get("level") == "private" and principal in held, (
        f"the receipt is labelled {labels!r}, not private to {principal}")

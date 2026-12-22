# SPDX-License-Identifier: Apache-2.0
"""Output contracts: what a node declares it emits, how drome checks it outside the producer, and
when the output becomes readable (BEHAVIOUR-SPECS.md, 1.4; ARCHITECTURE.md, "drome's API, from
area 1.4").

The node that emits is a program node, so its output is exactly the bytes its script hands over
(programs.emit). What drome did with them is read from the job log — `emitted`, `check` and
`publication` records — and from the store, through the client.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import contracts as ct  # noqa: E402
from support import defaults as df  # noqa: E402
from support import programs, types  # noqa: E402,F401
from support.records import sha256  # noqa: E402
from support.contracts import EXECUTABLE, INVARIANT, SCHEMA, register_check  # noqa: E402
from support.world import REPORTER  # noqa: E402


def program_node(w, node):
    """A program node granted no tool: area 1.4 registers none, and its programs report nothing,
    since what they do is read from the job log and the store."""
    spec = w.program(node, programs.done())
    spec["tools"] = []
    w.emitted[node] = b'"done"'
    return spec


def emits(w, node, text, then=None):
    spec = w.node_spec(node)
    if not spec.get("program"):
        raise AssertionError(f"{node} is not a program node, so its output is not a script's")
    spec["program"]["script"] = programs.emit(text, then)
    w.emitted[node] = text.encode()


# --- what a node declares


@given('"{node:Name}" is a program node whose output contract is the schema {schema:Json}')
def program_node_with_schema(context, node, schema):
    """Its script hands over "done" until a scenario says what it emits."""
    spec = program_node(context.world, node)
    spec["output"] = {"schema": schema, "strength": "schema"}


@given('a job "{job:Name}" whose one node declares no output contract')
def job_without_contract(context, job):
    """The scenario's node, as the Background declared it, with no `output`, in a job of that
    name, under no Role. SCHEMA.yaml requires `output`: the schema refuses the job as submitted,
    and admits it as drome completes it from area 8.3, with drome's own contract (FS-429,
    test_manifests.py)."""
    w = context.world
    w.job_name = job
    w.node_spec(w.node_name)["output"] = None


@then('the output contract of its node, as admitted, is "{check:Name}"')
def contract_as_admitted(context, check):
    """What drome supplied the node, recorded in the `admitted` record's `defaults.drome` under
    its name (ARCHITECTURE.md, "drome's API, from area 8.3"): a contract of that Check alone."""
    w = context.world
    admitted = w.log().kind("admitted")
    assert admitted, f"the log of {w.job_name} holds no admitted record"
    own = (admitted[0]["body"].get("defaults") or {}).get("drome")
    node = ((own.get("nodes") if isinstance(own, dict) else None) or {}).get(w.node_name)
    output = node.get("output") if isinstance(node, dict) else None
    assert isinstance(output, dict) and df.check_names(output.get("checks")) == [check], (
        f"the admission of {w.job_name} records drome's own defaults {own!r}, which give "
        f"{w.node_name} the output contract {output!r}, not that of {check} alone")


@given('"{node:Name}" is a program node whose graph role is "{role:Name}"')
def program_node_with_role(context, node, role):
    """The node, a program node granted no tool, with that graph role. Its contract is what the
    scenario declares next (BS-55); the Background's stays until then."""
    w = context.world
    spec = w.node_spec(node)
    output = spec.get("output")
    program_node(w, node)
    spec["graphRole"] = role
    if output is not None:
        spec["output"] = output


@given('the output contract of "{node:Name}" is the schema {schema:Json}')
def contract_is_schema(context, node, schema):
    """Replaces whatever contract the node declared with this schema alone, strength `schema`."""
    context.world.node_spec(node)["output"] = {"schema": schema, "strength": "schema"}


@given('"{node:Name}" is a derivation node whose contract declares the strength "{strength:Name}" '
       'and holds {content:Content}')
def contract_of_strength(context, node, strength, content):
    """The Background's program node, which is a derivation, with a contract holding only that
    content. A Check it names is registered first, so that a refusal can only be the strength's."""
    w = context.world
    spec = w.node_spec(node)
    if content == "a schema":
        held = {"schema": dict(SCHEMA)}
    elif content == "one invariant":
        register_check(w, INVARIANT)
        held = {"invariants": [INVARIANT]}
    else:
        register_check(w, EXECUTABLE)
        held = {"checks": [EXECUTABLE]}
    spec["kind"] = "derivation"
    spec["output"] = dict(held, strength=strength)


@given('the output contract of "{node:Name}" also has the invariant "{inv:Name}" and the '
       'executable check "{chk:Name}"')
def contract_with_checks(context, node, inv, chk):
    """Both Checks registered, and the contract declaring the strength it now holds."""
    w = context.world
    spec = w.node_spec(node)
    output = dict(spec.get("output") or {})
    if "schema" not in output:
        raise AssertionError(f"the contract of {node} has no schema for these to be added to")
    register_check(w, inv)
    register_check(w, chk)
    output.update(invariants=[inv], checks=[chk], strength="executable")
    spec["output"] = output


@given('"{node:Name}"\'s output contract also holds the check "{check:Name}"')
def contract_also_holds(context, node, check):
    """The Check a Given registered, beside what the contract already holds, the Background's
    schema; the node hands over an output that meets the schema, so that drome goes on to run the
    Check in a unit of its own (BS-386)."""
    w = context.world
    if check not in w.checks:
        raise AssertionError(f"the scenario registered no Check {check} before this step")
    output = w.node_spec(node).get("output") or {}
    output["checks"] = [*(output.get("checks") or []), check]
    output["strength"] = "executable"
    w.node_spec(node)["output"] = output
    emits(w, node, '{"answer": 42}')


# --- a Check that fails and writes (area 1.9, BS-451)


def failing_check(w, node, written):
    """`node`'s output contract is FAILS_WRITING alone, which prints `written` to standard output
    and exits 1 whatever the output is (ARCHITECTURE.md, "drome's API, from areas 1.9 and 5.15":
    "A Check that writes"). What it writes is kept, for the Then steps to look for."""
    register_failing(w, written)
    w.node_spec(node)["output"] = {"checks": [ct.FAILS_WRITING], "strength": "executable"}


def register_failing(w, written):
    w.checks[ct.FAILS_WRITING] = ct.writes_and_fails(written)
    w.check_written = written
    w.apply([w.check_manifest(ct.FAILS_WRITING)])


@given('the output contract of "{node:Name}" is a Check that fails every output and writes "{m:Name}"')
def check_writes_marker(context, node, m):
    w = context.world
    failing_check(w, node, w.marker(m))


@given('the output contract of "{node:Name}" is a Check that fails every output and writes {n:d} bytes '
       'ending in "{m:Name}"')
def check_writes_bytes(context, node, n, m):
    """ASCII, so that a cut at any byte falls on a character's boundary; begun by a string of
    this scenario's own, so that a part of it is found nowhere else in a request."""
    w = context.world
    end = w.marker(m)
    failing_check(w, node, ct.written_bytes(f"check-detail-{programs.nonce()}-", n, end))


# --- what the node emits


@given('"{node:Name}" emits {output:Output}')
def node_emits(context, node, output):
    emits(context.world, node, output)


@given('the execution unit of "{attempt:Name}" is killed as soon as "{node:Name}" emits '
       '{output:Output}')
def killed_on_emission(context, attempt, node, output):
    """The script hands over the output and then stays, so that its unit is still there to be
    killed; the unit is killed through the API as soon as the log shows the emission."""
    w = context.world
    if attempt not in w.attempt_aliases:
        raise AssertionError(f"the scenario never introduced the attempt {attempt}")
    emits(w, node, output, then=programs.stay())

    def first_attempt(log):
        started = log.attempts_of(node)
        return started[0].get("attempt") if started else None

    def start():
        w.kill_watch = ct.KillOnEmit(w.drome.socket, w.job_id, first_attempt)
        w.watchers.append(w.kill_watch)
    w.after_applied.append(start)


# --- the check


def run_to_the_end(w):
    w.ensure_applied()
    w.settle()


def contract_ended(w, name, log):
    """The output of `name`, and the check records on it, once its contract has ended: every
    check recorded, then either its publication or the attempt's end."""
    d = ct.output_of(w, name, log)
    checks = ct.checks_on(log, d)
    attempt = next(r["body"]["attempt"] for r in ct.emitted(w, name, log)
                   if r["body"].get("output") == d)
    if not checks:
        ended = log.kind("attempt-ended", attempt=attempt)
        raise AssertionError(f"no check was recorded on the output {d} of {name}; the attempt "
                             f"{attempt} ended {[r['body'].get('outcome') for r in ended]}, "
                             f"published {len(ct.publications_of(log, d))} times")
    if not ct.publications_of(log, d) and not log.kind("attempt-ended", attempt=attempt):
        raise AssertionError(f"the check of the output of {name} did not end: neither published "
                             f"nor its attempt ended; checks {ct.described(checks)}")
    return d, checks


@when('the contract check of the output of "{name:Name}" completes')
def contract_check_completes(context, name):
    w = context.world
    run_to_the_end(w)
    contract_ended(w, name, w.log())


@when('drome runs the contract check of the output of "{attempt:Name}"')
def drome_runs_check(context, attempt):
    """The job runs; the Given's watcher kills the producer's unit as soon as it emits, and must
    have done so, or found it already gone, for the check that follows to be one without it."""
    w = context.world
    run_to_the_end(w)
    watch = w.kill_watch
    if watch is None:
        raise AssertionError(f"nothing was set to kill the unit of {attempt} when it emitted")
    watch.wait(1)
    if watch.outcome not in ("killed", "already stopped", "already removed"):
        raise AssertionError(f"the unit of {attempt} was not killed when it emitted: "
                             f"{watch.outcome or 'no emission seen'}; {watch.errors}")


@then('the check completes')
def check_completes(context):
    w = context.world
    d, checks = contract_ended(w, w.node_name, w.log())
    unfinished = [c for c in ct.described(checks) if c.get("result") not in ct.COMPLETED]
    assert not unfinished, f"checks on the output {d} that did not complete: {unfinished}"


@then('the record of the check names an execution unit other than that of "{attempt:Name}"')
def check_ran_elsewhere(context, attempt):
    w = context.world
    a = w.attempt_id(attempt)
    log = w.log()
    d, checks = contract_ended(w, attempt, log)
    producer = {w.unit_id(u) for u in w.units() if u.get("attempt") == a}
    if w.kill_watch and w.kill_watch.unit:
        producer.add(w.kill_watch.unit)
    if not producer:
        raise AssertionError(f"client.units() lists no unit of {attempt} ({a})")
    bad = [c for c in ct.described(checks) if not c.get("ranIn") or c.get("ranIn") in producer]
    assert not bad, (f"check records that name no unit, or the unit of {attempt} "
                     f"{sorted(producer)}: {bad}")


# --- what can be read, and what was recorded


@then('the output of "{name:Name}" can be read from the store')
def output_readable(context, name):
    w = context.world
    d = ct.output_of(w, name)
    data = w.api.artifact(d)
    assert sha256(data) == d and data == ct.scripted(w, name), (
        f"the store served {data[:200]!r} for the output {d} of {name}, not the "
        f"{ct.scripted(w, name)!r} it emitted")


@then('the output of "{name:Name}" cannot be read from the store')
def output_not_readable(context, name):
    """Neither under the digest its emitted record names nor under that of the bytes it was
    scripted to hand over."""
    w = context.world
    served = {d: w.api.artifact_or_none(d) for d in ct.digests(w, name)}
    served = {d: data[:200] for d, data in served.items() if data is not None}
    assert not served, f"the store served the output of {name}: {served}"


@then('the record of attempt "{attempt:Name}" references the result of the schema check')
def evidence_is_schema_check(context, attempt):
    """The attempt's end references, as evidence, the detail of the failed `schema` check on its
    output, which the store serves (ARCHITECTURE.md, "Records area 1.4 adds")."""
    w = context.world
    a = w.attempt_id(attempt)
    log = w.log()
    d = ct.output_of(w, attempt, log)
    schema = [c for c in ct.checks_on(log, d) if ct.check_named(c) == "schema"]
    if not schema:
        raise AssertionError(f"no schema check was recorded on the output {d} of {attempt}: "
                             f"{ct.described(ct.checks_on(log, d))}")
    failed = [c["body"] for c in schema if c["body"].get("result") == "fail"]
    if not failed or not failed[-1].get("detail"):
        raise AssertionError(f"the schema check on {d} did not record a failure with its detail: "
                             f"{ct.described(schema)}")
    detail = failed[-1]["detail"]
    ended = log.kind("attempt-ended", attempt=a)
    if not ended:
        raise AssertionError(f"the job log holds no attempt-ended record of {attempt} ({a})")
    evidence = ended[-1]["body"].get("evidence") or []
    assert detail in evidence, (f"the record of {attempt} gives the evidence {evidence}, which does "
                                f"not reference the schema check's result {detail}")
    w.api.artifact(detail)


@then('no record says that a check passed on the output of "{attempt:Name}"')
def no_check_passed(context, attempt):
    w = context.world
    log = w.log()
    said = []
    for d in ct.digests(w, attempt, log):
        said += [c for c in ct.checks_on(log, d) if c["body"].get("result") == "pass"]
        said += ct.publications_of(log, d)
    assert not said, f"records say a check passed on the output of {attempt}: {ct.described(said)}"


@then('the output of "{node:Name}" is published')
def output_published(context, node):
    w = context.world
    log = w.log()
    d = ct.output_of(w, node, log)
    published = ct.publications_of(log, d, node)
    assert published, (f"no publication record names the output {d} of {node}; its checks: "
                       f"{ct.described(ct.checks_on(log, d))}")
    data = w.api.artifact(d)
    assert sha256(data) == d, f"the store served {data[:200]!r} for {d}, whose digest differs"


@then('the output of "{node:Name}" is not published')
def output_not_published(context, node):
    w = context.world
    log = w.log()
    published = ct.publications_of(log, node=node)
    assert not published, f"the output of {node} was published: {ct.described(published)}"
    output_not_readable(context, node)


@then('the output of "{node:Name}" is not published, and no node reads it')
def output_not_published_nor_read(context, node):
    """From fixes-13 a failed output is readable by its digest as evidence (FS-694): no publication
    names it, and no node is given it as an input."""
    w = context.world
    log = w.log()
    published = ct.publications_of(log, node=node)
    assert not published, f"the output of {node} was published: {ct.described(published)}"
    readers = ct.readers_of(log, ct.digests(w, node, log))
    assert not readers, f"nodes were given the output of {node} as an input: {readers}"


# --- a producer's own attempts to publish (FS-86)


@when('"{attempt:Name}" calls every store and log operation drome\'s tool proxy exposes, with its '
      'own output')
def attempts_to_publish(context, attempt):
    """Its script tries each operation with its output before handing it over, and again after
    (programs.attempts_to_publish), then the job runs to its end. The node is granted a reads
    tool for this, so that a call carrying the output as its arguments is made and recorded,
    not refused as not granted."""
    w = context.world
    if attempt not in w.attempt_aliases:
        raise AssertionError(f"the scenario never introduced the attempt {attempt}")
    node = w.node_name
    text = ct.scripted(w, node)
    w.register_tools([(REPORTER, "reads")])
    w.program(node, programs.attempts_to_publish(text.decode(), sha256(text)))
    w.run()


# --- publication, stopped part-way


@given('drome stopped at step {step:d} of publishing the output of "{node:Name}"')
def stopped_publishing(context, step, node):
    if step not in (1, 2, 3):
        raise AssertionError(f"publishing has steps 1 to 3, not {step}")
    context.world.crash_at_publication(node, step)


@then('a read of the output of "{node:Name}" returns nothing, or the complete output with its '
      'digest')
def whole_or_nothing(context, node):
    """Under every digest its output may be stored at: each read is refused, or serves exactly
    the bytes the node emitted, whose digest is the one read."""
    w = context.world
    want = ct.scripted(w, node)
    partial = {}
    for d in ct.digests(w, node):
        data = w.api.artifact_or_none(d)
        if data is not None and (sha256(data) != d or data != want):
            partial[d] = data[:200]
    assert not partial, (f"reads of the output of {node} served something other than the whole "
                         f"{want!r}: {partial}")


# --- every check applied is recorded (FS-88)


@then('lineage holds {n:d} check records for the output, each with a name, a version and a result')
def check_records(context, n):
    """On the output of the scenario's node: one per check its contract holds — `schema`, then
    each invariant and each executable check, by the Check's name."""
    w = context.world
    log = w.log()
    d = ct.output_of(w, w.node_name, log)
    checks = ct.checks_on(log, d)
    got = ct.described(checks)
    assert len(checks) == n, f"lineage holds {len(checks)} check records for {d}, not {n}: {got}"
    incomplete = [c for c in got if not c.get("check") or c.get("version") in (None, "")
                  or c.get("result") not in ct.RESULTS]
    assert not incomplete, f"check records without a name, a version or a result: {incomplete}"
    output = w.node_spec(w.node_name).get("output") or {}
    want = sorted(["schema"] * ("schema" in output) + list(output.get("invariants") or [])
                  + list(output.get("checks") or []))
    names = sorted(ct.check_named(c) for c in checks)
    assert names == want, f"the check records name {names}; the contract holds {want}"


# --- BS-49 as amended with area 1.16 (FS-694): a failed output is readable by its digest alone, as
# evidence; what a consumer reads is what a publication names.


def named_in_publication(log, node, digest):
    """Publications of `node` whose body names `digest`, as the one output or among several."""
    return [r for r in ct.publications_of(log, node=node) if digest in json.dumps(r["body"])]


@then('the output of "{name:Name}" can be read by a consumer of "{node:Name}", and is named in a '
      'publication')
def consumer_reads(context, name, node):
    w = context.world
    d = ct.output_of(w, name)
    try:
        w.wait_for(f"a publication of {node} naming {d}",
                   lambda: named_in_publication(w.log(), node, d))
    except AssertionError:
        log = w.log()
        raise AssertionError(f"no publication of {node} names its output {d}: "
                             f"{ct.described(ct.publications_of(log))}") from None
    data = w.api.artifact(d)
    assert sha256(data) == d and data == ct.scripted(w, name), (
        f"the store served {data[:200]!r} for the output {d} of {name}, not the "
        f"{ct.scripted(w, name)!r} it emitted")


@then('the output of "{name:Name}" cannot be read by a consumer of "{node:Name}", and is not named '
      'in a publication')
def consumer_cannot_read(context, name, node):
    w = context.world
    log = w.log()
    named = {d: ct.described(named_in_publication(log, node, d)) for d in ct.digests(w, name, log)}
    named = {d: p for d, p in named.items() if p}
    assert not named, f"a publication of {node} names the output of {name}: {named}"

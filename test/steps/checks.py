# SPDX-License-Identifier: Apache-2.0
"""Checks that earn trust: what a Check was measured at, how far a fuse may use it, a flag that
stops it, and what each one reports (BEHAVIOUR-SPECS.md, 3.3; ARCHITECTURE.md, "drome's API, from
area 3.3").

The Background is area 3.2's fanned-out "w1", of width 3, and its fuse "f1", with the test model
"tj" alone registered: tj is the fuse's judge, so "w1" is a program node (World.complete_nodes)
and tj receives only the fuse's requests. A scenario that has "w1" publish candidates makes each
branch hand over one of its own (support/cascade.py, by_branch), and its Checks decide by those
candidates' markers, as area 3.2's do.

- **A registration is read back** with client.object(kind, name), which gives a Check's `spec`
  as registered, and `validated` and `flagged` beside it.
- **Half a measurement is refused** naming the field it lacks (World.registration_names). Such a
  manifest is one SCHEMA.yaml refuses too (test_manifests.py): what FS-351 has drome refuse.
- **A flag is a new version** registered with `flagged`, and a fix a later version without it, so
  each is applied as its Given runs, in the order the scenario gives them.
- **A job rejected for a check** is rejected naming the fuse and the check, as the admission
  table of area 3.3 says (World.refusal_names); a width range is refused as not yet built beside
  FS-195's own reason (World.min_reasons).
- **A check's result** is its `check` record: on a candidate in a fuse, with `candidate` and
  `fuse`; in an output contract, with `attempt`, the producer's (area 1.4).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import cascade as cs  # noqa: E402
from support import contracts as ct  # noqa: E402
from support import programs, types  # noqa: E402,F401
from support.records import name_of  # noqa: E402

RATE, NUMBER = "falsePositiveRate", "validatedCandidates"
IN_ORDER = [["c1"], ["c2"], ["c3"]]  # tj's ranking, when it ranks: the order presented
UNDECIDED, ERROR = 2, 3              # the exit statuses of a check undecided, and one that errs (FS-366)
# A check's command that ends with `status`, saying so on stdout, its result's detail.
EXITS = 'echo "the check exits with status {s}"; exit {s}'


def exits(status):
    return EXITS.format(s=int(status))


def fuse_of(w, fuse):
    return cs.fuse_of(w, fuse)


def width_of(w, node):
    width = w.node_spec(node).get("width")
    if not isinstance(width, int):
        raise AssertionError(f"{node} declares no fixed width before this step")
    return width


def measured(w, check, script, n):
    """A validated Check: the rate of area 3.2's, and `n` candidates."""
    cs.set_check(w, check, script)
    w.check_specs[check] = dict(cs.MEASURED, **{NUMBER: n})


def unmeasured(w, check, script=cs.PASS_ALL):
    """A Check declaring neither measurement."""
    cs.set_check(w, check, script, measured=False)
    w.check_specs.pop(check, None)


def judge_in_order(w, fuse):
    """A fuse with a judge: tj ranks what survives in the order presented, so that a fuse that
    reaches it emits and ends."""
    if fuse_of(w, fuse).get("judge"):
        cs.judge_ranks(w, IN_ORDER)


def fuse_declares(w, fuse, checks, judge):
    """The fuse's checks, each a Check the scenario introduced, and its judge, or none."""
    missing = [c for c in checks if c not in w.checks]
    if missing:
        raise AssertionError(f"the scenario introduced no Check {missing}")
    spec = fuse_of(w, fuse)
    spec["checks"] = list(checks)
    if judge:
        if judge not in w.models:
            raise AssertionError(f"{judge} is not a registered test model")
        spec["judge"] = judge
        w.extra_nodes[fuse]["model"] = judge
    else:
        spec.pop("judge", None)
    judge_in_order(w, fuse)


def register_now(w, check):
    """A new version of `check`, applied at once, so that versions follow the scenario's order."""
    w.apply([w.check_manifest(check)])


def own_candidates(w, node):
    """Each branch of `node`, a program, hands over a candidate of its own, holding its marker."""
    w.program(node)
    w.before_apply.append(lambda: cs.by_branch(w, node))
    w.cascade["own candidates"] = node


def candidate_texts(w, node, branches):
    return [cs.candidate_text(w, node, k) for k in branches]


def decides(w, check, passing, otherwise):
    """`check` passes the candidates of the branches `passing`, and ends every other with the
    exit status `otherwise`."""
    node = cs.fused_node(w, w.result)
    if w.cascade.get("own candidates") != node:
        raise AssertionError(f"no step has each attempt of {node} publish a candidate of its own")
    if check not in w.checks:
        raise AssertionError(f"the scenario introduced no Check {check}")
    tests = " || ".join(f"grep -qF {programs.q(t)} {cs.OUTPUT}"
                        for t in candidate_texts(w, node, passing)) or "false"
    cs.set_check(w, check, f'if {tests}; then echo "the candidate is one the scenario passes"; '
                           f'exit 0; fi; {exits(otherwise)}', measured=False)
    width = width_of(w, node)
    w.cascade["passing"] = list(passing)
    w.cascade["rejected"] = [k for k in range(1, width + 1) if k not in passing]


def contract_holds(w, node, check):
    """`node`'s output contract holds `check` as an executable check, beside the least schema."""
    if check not in w.checks:
        unmeasured(w, check)
    w.node_spec(node)["output"] = {"schema": {}, "checks": [check], "strength": "executable"}


# --- registering a Check (FS-194, FS-351)


def register(w, check, spec, lacks=None):
    """A Check declaring `spec` beside how it runs, submitted and its answer kept."""
    w.checks[check] = cs.PASS_ALL
    w.check_specs[check] = dict(spec)
    w.registration_names = [lacks] if lacks else []
    w.submit([w.check_manifest(check)])
    w.cascade["registered"] = (check, dict(spec))


@given('the check "{check:Name}" is registered with a false-positive rate of {rate:g}, validated '
       'for {n:d} candidates')
@when('the check "{check:Name}" is registered with a false-positive rate of {rate:g}, validated '
      'for {n:d} candidates')
def registered_measured(context, check, rate, n):
    """As area 8.3's Background, a Check that passes every output, in `default`."""
    register(context.world, check, {RATE: rate, NUMBER: n})


@when('the check "{check:Name}" is registered with neither')
def registered_bare(context, check):
    register(context.world, check, {})


@when('the check "{check:Name}" is registered with a false-positive rate of {rate:g} and no '
      'validated number')
def registered_rate_only(context, check, rate):
    register(context.world, check, {RATE: rate}, lacks=NUMBER)


@when('the check "{check:Name}" is registered validated for {n:d} candidates and no '
      'false-positive rate')
def registered_number_only(context, check, n):
    register(context.world, check, {NUMBER: n}, lacks=RATE)


def read_back(w):
    """What client.object() gives of the Check last registered, at the version drome answered."""
    if not w.cascade.get("registered"):
        raise AssertionError("no Check was registered before this step")
    check, spec = w.cascade["registered"]
    answered = (w.answer or [{}])[-1]
    got = w.api.object("Check", check)
    if not isinstance(got, dict):
        raise AssertionError(f"client.object(\"Check\", {check!r}) returned {got!r}, not an object")
    want = {"kind": "Check", "name": check, "version": answered.get("version")}
    have = {k: got.get(k) for k in want}
    assert have == want, f"client.object() gives {have} of {check}, not {want}"
    if not isinstance(got.get("spec"), dict):
        raise AssertionError(f"client.object() gives {check} no spec: {got}")
    return got, spec


@then('the check is recorded with that rate and that number')
def recorded_measured(context):
    got, spec = read_back(context.world)
    have = {k: got["spec"].get(k) for k in (RATE, NUMBER)}
    assert have == {RATE: spec[RATE], NUMBER: spec[NUMBER]}, (
        f"{got['name']} is recorded with {have}; it was registered with {spec}")
    assert got.get("validated") is True, (f"{got['name']} is recorded with validated "
                                          f"{got.get('validated')!r}; it declares both measurements")


@then('the check is recorded as unvalidated')
def recorded_unvalidated(context):
    """With no rate or number invented for it (FS-194)."""
    got, _ = read_back(context.world)
    invented = {k: got["spec"][k] for k in (RATE, NUMBER) if got["spec"].get(k) is not None}
    assert not invented, f"{got['name']} is recorded with {invented}, which it never declared"
    assert got.get("validated") is False, (f"{got['name']} is recorded with validated "
                                           f"{got.get('validated')!r}; it declares neither")


# --- what admission refuses (FS-195, FS-196, FS-197)


@given('the check "{check:Name}" is validated for {n:d} candidates')
def validated_for(context, check, n):
    """Declared by the Background's fuse, its only check beside the judge tj; refused, when it is,
    naming the fuse and the check. What the refusal names is settled once every Given has run,
    since the width a later Given declares would otherwise have it name the node alone."""
    w = context.world
    fuse = w.result
    measured(w, check, cs.PASS_ALL, n)
    fuse_declares(w, fuse, [check], cs.JUDGE)
    w.before_apply.append(lambda: setattr(w, "refusal_names", [fuse, check]))


@given('"{node:Name}" declares a width of at most {n:d}, chosen by drome')
def width_range(context, node, n):
    """Refused until area 5.4, with the reasons of the checks run at its maximum beside that one
    (ARCHITECTURE.md, "drome's API, from area 3.3", "Admission")."""
    w = context.world
    w.node_spec(node)["width"] = {"auto": True, "max": n}
    w.min_reasons = w.range_reasons()


@given('"{fuse:Name}" declares the check "{check:Name}", which has no false-positive rate, and no '
       'judge')
def bare_no_judge(context, fuse, check):
    """Refused naming the fuse."""
    w = context.world
    unmeasured(w, check)
    fuse_declares(w, fuse, [check], None)
    w.refusal_names = [fuse]


@given('"{fuse:Name}" declares the check "{check:Name}", which has no false-positive rate, and the '
       'unvalidated check "{other:Name}", no judge')
def two_bare_no_judge(context, fuse, check, other):
    """Refused naming the fuse."""
    w = context.world
    unmeasured(w, check)
    unmeasured(w, other)
    fuse_declares(w, fuse, [check, other], None)
    w.refusal_names = [fuse]


@given('"{fuse:Name}" declares the check "{check:Name}", which has no false-positive rate, and the '
       'judge "{judge:Name}"')
def bare_with_judge(context, fuse, check, judge):
    w = context.world
    unmeasured(w, check)
    fuse_declares(w, fuse, [check], judge)


@given('the check "{check:Name}" is flagged as having passed wrong work')
def flagged(context, check):
    """A first version, validated for the fuse's width, then a second registered with `flagged`
    (FS-197): the newest is flagged."""
    w = context.world
    w.checks[check] = cs.PASS_ALL
    w.check_specs[check] = dict(cs.MEASURED, **{NUMBER: width_of(w, cs.fused_node(w, w.result))})
    register_now(w, check)
    w.check_specs[check]["flagged"] = True
    register_now(w, check)


@given('"{fuse:Name}" declares "{check:Name}"')
def fuse_declares_check(context, fuse, check):
    """Its only check, beside the judge tj; refused, when it is, naming the fuse and the check.
    In area 1.9 (BS-451) the same wording declares a node's recovery setting, "seeFailure: true"
    or "seeFailure: false", which no Check is named: that the node declares it."""
    w = context.world
    key, sep, value = check.partition(":")
    if sep and key.strip() == "seeFailure":
        if value.strip() not in ("true", "false"):
            raise AssertionError(f'"{check}" is not "seeFailure: true" or "seeFailure: false"')
        w.node_spec(fuse).setdefault("recovery", {})["seeFailure"] = value.strip() == "true"
        return
    fuse_declares(w, fuse, [check], cs.JUDGE)
    w.refusal_names = [fuse, check]


@given('a new version of "{check:Name}" is registered, not flagged')
def new_version_unflagged(context, check):
    w = context.world
    if check not in w.checks:
        raise AssertionError(f"the scenario introduced no Check {check}")
    w.check_specs.setdefault(check, {}).pop("flagged", None)
    register_now(w, check)


# --- results per candidate (FS-198, FS-367)


@given('"{fuse:Name}" declares the checks "{a:Name}" and "{b:Name}"')
def declares_two_checks(context, fuse, a, b):
    """Both validated for the width of the node the fuse fuses, and passing every candidate unless
    a scenario says otherwise; the judge tj stays."""
    w = context.world
    n = width_of(w, cs.fused_node(w, fuse))
    for check in (a, b):
        measured(w, check, cs.PASS_ALL, n)
    fuse_declares(w, fuse, [a, b], cs.JUDGE)


@given('each attempt of "{node:Name}" publishes a candidate')
def publishes_candidate(context, node):
    own_candidates(context.world, node)


@given('"{check:Name}" rejects {n:d} candidate')
@given('"{check:Name}" rejects {n:d} candidates')
def rejects_some(context, check, n):
    """The candidates of the last n branches fail; the others pass."""
    w = context.world
    width = width_of(w, cs.fused_node(w, w.result))
    decides(w, check, range(1, width - n + 1), 1)


@given('"{check:Name}" passes {p:d} candidate and returns undecided on {u:d}')
@given('"{check:Name}" passes {p:d} candidates and returns undecided on {u:d}')
def passes_some_undecided(context, check, p, u):
    """The candidates of the first p branches pass; the others are undecided."""
    w = context.world
    width = width_of(w, cs.fused_node(w, w.result))
    if p + u != width:
        raise AssertionError(f"the fused node has {width} branches, and the scenario checks {p + u}")
    decides(w, check, range(1, p + 1), UNDECIDED)


def fuse_results(w, fuse, log):
    """Every `check` record of the fuse's attempts, as {candidate, check, version, result}."""
    mine = {a.get("attempt") for a in log.attempts_of(fuse)}
    return [r["body"] for r in log.kind("check") if r["body"].get("fuse") in mine]


@then('{n:d} check results are recorded, each naming its candidate, check and version')
def results_per_candidate(context, n):
    """One per candidate and declared check, each at the version the fuse was admitted with."""
    w = context.world
    fuse = w.result
    log = w.log()
    node = cs.fused_node(w, fuse)
    got = fuse_results(w, fuse, log)
    shown = [{k: r.get(k) for k in ("candidate", "check", "version", "result")} for r in got]
    assert len(got) == n, f"the fuse {fuse} recorded {len(got)} check results, not {n}: {shown}"
    candidates = [c["artifact"] for c in cs.candidates(w, node, log)]
    checks = fuse_of(w, fuse).get("checks") or []
    want = {(c, k) for c in candidates for k in checks}
    have = {(r.get("candidate"), name_of(r.get("check"))) for r in got}
    assert have == want and len(want) == n, (
        f"the fuse's check results name (candidate, check) {sorted(have)}; the candidates "
        f"{candidates} and the checks {checks} make {sorted(want)}")
    wrong = [r for r in shown if str(r.get("version")) != str(w.check_versions.get(name_of(r["check"])))]
    assert not wrong, (f"check results at another version than the one registered, "
                       f"{w.check_versions}: {wrong}")


@then('the candidate "{check:Name}" rejected has a result recorded for "{other:Name}" as well')
def rejected_still_checked(context, check, other):
    """The cascade does not stop at the first failure (FS-198)."""
    w = context.world
    got = fuse_results(w, w.result, w.log())
    failed = {r.get("candidate") for r in got
              if name_of(r.get("check")) == check and r.get("result") == "fail"}
    assert len(failed) == 1, f"{check} failed the candidates {sorted(failed)}, not one"
    later = [r for r in got if r.get("candidate") in failed and name_of(r.get("check")) == other]
    assert later, (f"the candidate {check} rejected, {sorted(failed)[0]}, has no result of "
                   f"{other}: the cascade stopped at its first failure")


# --- what a check reports (FS-366, FS-367)


@given('the check "{check:Name}" whose command exits with status {status:d}')
def exits_with(context, check, status):
    unmeasured(context.world, check, exits(status))


@when('"{check:Name}" runs on an output')
def runs_on_output(context, check):
    """In the output contract of the Background's fanned-out node, whose branches each hand over
    an output of their own; the job runs until nothing more happens. In area 7.9 (BS-691, BS-694,
    BS-695) the output is j1's one node's, under a contract of the Check alone
    (support/case_checks.py)."""
    w = context.world
    tags = set(getattr(getattr(context, "scenario", None), "effective_tags", None) or ())
    if "area-7.9" in tags:
        from support import case_checks
        case_checks.require(w)
        case_checks.state(w)["check"] = check
        case_checks.run_on_output(w, check)
        return
    on_an_output(w, check)
    w.run()


def on_an_output(w, check):
    if check not in w.checks:
        raise AssertionError(f"the scenario introduced no Check {check}")
    node = cs.fused_node(w, w.result)
    own_candidates(w, node)
    contract_holds(w, node, check)
    judge_in_order(w, w.result)
    w.cascade["ran"] = (node, check)


@then('its result is recorded as "{verdict:Name}"')
def result_is(context, verdict):
    """Every result of the check on the node's outputs, at least one."""
    w = context.world
    if not w.cascade.get("ran"):
        raise AssertionError("no check ran before this step")
    node, check = w.cascade["ran"]
    log = w.log()
    mine = {a.get("attempt") for a in log.attempts_of(node)}
    got = [r for r in log.kind("check")
           if r["body"].get("attempt") in mine and ct.check_named(r) == check]
    assert got, (f"the job log holds no result of {check} on an output of {node}; its check "
                 f"records: {ct.described(log.kind('check'))}")
    bad = [r for r in ct.described(got) if r.get("result") != verdict]
    assert not bad, f"results of {check} other than {verdict}: {bad}"


@given('"{node:Name}" declares a width of {n:d} and its output contract holds the check '
       '"{check:Name}"')
def width_and_contract_check(context, node, n, check):
    """A program node handing over an output, whose contract holds the Check; the Check passes
    until a scenario says otherwise."""
    w = context.world
    w.node_spec(node)["width"] = n
    w.program(node)
    contract_holds(w, node, check)
    judge_in_order(w, w.result)


@given('"{check:Name}" returns undecided on every output')
def undecided_on_every(context, check):
    exits_with(context, check, UNDECIDED)


@given('"{check:Name}" errs on every output')
def errs_on_every(context, check):
    exits_with(context, check, ERROR)

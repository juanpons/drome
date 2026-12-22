# SPDX-License-Identifier: Apache-2.0
"""Erasure and release (BEHAVIOUR-SPECS.md, 6.5; ARCHITECTURE.md, "drome's API, from area 6.5"): an
erasure removes a principal's payloads wherever they are, stops at a release, leaves the log and
the lineage whole, names what it could not reach and sweeps it later; only the owner erases; and a
release query names every delivered result derived from a principal's data.

`owner` is the tests' own user, who submits every job and erases (support/erasure.py).

- **A step that needs this area fails as not implemented** until drome's build lists area 6.5.
- **BS-231's "jobs in pa"** are two jobs of `pa` and, as "For the test session" has it, one of `pb`,
  each with two outputs private to the principal; `pb` keeps its detail on another host than `pa`.
- **What "every" ranges over** is what the jobs' logs named before the erasure, surveyed just
  before it: every digest whose labels were private to the principal, every catalogue entry of a
  call that handled one, the lineage of every private output (support/erasure.py, survey()).
- **"The request is refused"** is area 5.6's wording, defined in test/steps/receipts.py, which hands
  BS-233's request to erasure.assert_request_refused(); **"\"h2\" is unavailable"** is area 3.2's,
  defined in test/steps/fuses.py, which hands a host this area introduced to
  erasure.host_unavailable().
- **BS-320's texts** are written by four jobs, one marker in all of them (support/erasure.py). Each
  is read through its record's `text` and artifact(), a question's through question() too, and
  the record must hold no written text inline (ARCHITECTURE.md, "drome's API, from area 6.5, for
  OQ-22").
- **BS-322's calls** are found by their intents in the job's log, and the release query's entries
  are matched to them by the call's id, or, through an act, by its arguments' digest
  (ARCHITECTURE.md, "drome's API, from area 6.5, for OQ-19"). BS-234 reads only the digests of
  the entries whose `via` is "result" (fixes-20, issue #361).
- **BS-964's channel** is the base channel, a probe told to hold every call before it answers; the
  notification's settlement is read from the job's log, its intent to the channel ended
  (support/erasure.py, query_held_then_settled). The question is left open throughout.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from doubles.common import plain  # noqa: E402
from support import erasure as er  # noqa: E402
from support import exports as ex  # noqa: E402
from support import projects as pj  # noqa: E402
from support import types  # noqa: E402,F401

DATASETS = {"p-4711": "ds-p-4711", "p-1": "ds-p-1"}  # BS-232's Datasets, one per principal


def owner(who):
    if who != er.OWNER:
        raise AssertionError(f"the step is about {er.OWNER}, the tests' own user, not {who}")


def registered(got, what):
    if got is not None and got.get("outcome") != "registered":
        raise AssertionError(f"drome answered {what} {got.get('outcome')!r}, with the reasons "
                             f"{got.get('reasons')!r}")


def dataset_of(principal):
    if principal not in DATASETS:
        raise AssertionError(f"the scenario has no Dataset private to {principal}: {sorted(DATASETS)}")
    return DATASETS[principal]


# --- BS-231: erasure removes payloads, and leaves the record and the lineage whole


@given('jobs in "{project:Name}" have used data private to "{principal:Name}"')
def jobs_used_private(context, project, principal):
    w = context.world
    er.require(w)
    if project != er.PA:
        raise AssertionError(f"the step is about {er.PA}, not {project}")
    er.private_tool(w, principal)
    for name, extra in ((er.PA, {}), (er.PB, {"storage": {"detailLogsHost": er.HOST_B}})):
        registered(pj.set_project(w, name, as_owner_only=True, extra=extra), f"the project {name}")
    docs = [er.private_job_doc(w, "jpa-1", er.PA), er.private_job_doc(w, "jpa-2", er.PA),
            er.private_job_doc(w, "jpb-1", er.PB)]
    er.submit_all(w, docs)
    for doc in docs:
        er.succeeded(w, doc)


@given('the digests of every job-log record have been taken')
def digests_taken(context):
    """Each record of each job, by its seq: its kind, its hash and its body."""
    w = context.world
    er.state(w)["digests"] = er.snapshot_logs(w)


@when('"{who:Name}" erases "{principal:Name}"')
def owner_erases(context, who, principal):
    w = context.world
    owner(who)
    er.require(w)
    er.erase(w, principal)


@then('every reference to an artifact private to "{principal:Name}" resolves to an erasure record, '
      'not content')
def every_reference_erased(context, principal):
    w = context.world
    for d in er.private_digests(w):
        er.assert_erased(w, w.api.resolution(d), f"the artifact {d}, private to {principal}")


@then('every job-log record is present with the same digest, and an erasure record is appended')
def log_whole(context):
    """Every record taken before is there, with the same kind, hash and body; each job's log has an
    `erased` record naming the erasure among the records after them."""
    w = context.world
    before = er.state(w).get("digests")
    if not before:
        raise AssertionError("the digests of the job-log records were not taken before the erasure")
    eid = er.erasure_id(w)
    for name, records in before.items():
        log = ex.log_of(w, name)
        now = {r["seq"]: r for r in log.records}
        for seq, (kind, digest, body) in sorted(records.items()):
            r = now.get(seq)
            assert r is not None, f"record {seq} ({kind}) of {name} is gone after the erasure"
            assert (r["kind"], r.get("hash")) == (kind, digest), (
                f"record {seq} of {name} was {kind} {digest} before the erasure and is "
                f"{r['kind']} {r.get('hash')} after")
            assert er.canonical(r["body"]) == body, (
                f"the body of record {seq} ({kind}) of {name} changed with the erasure: {body} became "
                f"{er.canonical(r['body'])}")
        appended = [r for s, r in now.items() if s not in records]
        erased = [r for r in appended if r["kind"] == "erased" and str(r["body"].get("erasure")) == str(eid)]
        assert erased, (f"the log of {name} has no erased record naming the erasure {eid} after the "
                        f"records taken before it: {[r['kind'] for r in appended]}")


@then('lineage over those jobs names the same artifacts, digests and labels, each marked erased')
def lineage_whole(context):
    """The lineage of every private output names the same artifact, job, node, attempt and reads as
    before, with the labels it carried before, and `erased: true`."""
    w = context.world
    s = er.surveyed(w)
    if not s["lineage"]:
        raise AssertionError(f"the jobs published no output private to {er.state(w)['principal']} "
                             "before the erasure, so there is no lineage to compare")
    for d, before in sorted(s["lineage"].items()):
        after = plain(w.api.lineage(d))
        if not isinstance(after, dict):
            raise AssertionError(f"lineage({d}) answered {after!r} after the erasure, not a lineage")
        for key in ("artifact", "job", "node", "attempt"):
            assert after.get(key) == before.get(key), (
                f"lineage({d}) names the {key} {after.get(key)!r} after the erasure, "
                f"{before.get(key)!r} before")
        reads = sorted(r.get("artifact") for r in before.get("reads") or [])
        now = sorted(r.get("artifact") for r in after.get("reads") or [])
        assert now == reads, f"lineage({d}) reads {now} after the erasure, {reads} before"
        assert "labels" in after, f"lineage({d}) names no labels after the erasure: {after}"
        assert er.norm(after["labels"]) == er.norm(s["labels"].get(d)), (
            f"lineage({d}) names the labels {after['labels']!r} after the erasure; the artifact "
            f"carried {s['labels'].get(d)!r} before")
        assert after.get("erased") is True, f"lineage({d}) does not mark the artifact erased: {after}"


@then('every catalogue entry of a call that handled data private to "{principal:Name}" resolves to '
      'an erasure record, not detail')
def every_detail_erased(context, principal):
    w = context.world
    for e in er.handled(w):
        er.assert_erased(w, er.detail_resolution(w, e),
                         f"the detail of call {e['call']} of {e['name']}, on {e['host']}")


@then('artifacts private to "{principal:Name}" in every project resolve to an erasure record')
def every_project_erased(context, principal):
    """Each project that ran a job of the scenario held an artifact private to the principal, and
    each of them resolves to the erasure."""
    w = context.world
    projects = sorted({p for _, _, p in er.jobs(w)})
    for project in projects:
        for d in er.private_digests(w, project):
            er.assert_erased(w, w.api.resolution(d), f"the artifact {d} of {project}")


# --- BS-232: erasure reaches what still carries the label, and stops at a release


@given('an aggregate is private to both "{a:Name}" and "{b:Name}"')
def aggregate_private(context, a, b):
    """AGGREGATE reads an item of each principal's Dataset; its output carries both."""
    w = context.world
    er.require(w)
    items = {dataset_of(p): er.dataset(w, dataset_of(p), p) for p in (a, b)}
    doc = er.aggregate_job_doc(w, items)
    er.submit_all(w, [doc])
    er.succeeded(w, doc)
    digest = er.output_of(w, "jagg", er.AGGREGATE)
    er.assert_private(w, digest, a, b)
    er.state(w)["aggregate"] = digest


@given('a declassify node released a result derived from data of "{principal:Name}" to internal')
def declassify_released(context, principal):
    """PRIVATE reads the item of the principal's Dataset; DECLASSIFY reads its output and is released
    to internal by the tests' own user, the approver of the job's policy."""
    w = context.world
    er.require(w)
    name = dataset_of(principal)
    doc = er.release_job_doc(w, "jrel", er.DEFAULT,
                             {"dataset": name, "digest": er.dataset(w, name, principal)})
    er.submit_all(w, [doc])
    er.succeeded(w, doc)
    digest = er.output_of(w, "jrel", er.DECLASSIFY)
    level = ((er.labels_or_none(w, digest) or {}).get("confidentiality") or {}).get("level")
    assert level == "internal", f"the released result {digest} is {level!r}, not internal"
    er.state(w)["released"] = digest


@then('the aggregate resolves to an erasure record')
def aggregate_erased(context):
    w = context.world
    digest = er.state(w).get("aggregate")
    if not digest:
        raise AssertionError("the scenario has no aggregate")
    er.assert_erased(w, w.api.resolution(digest), f"the aggregate {digest}")


@then('the released result still resolves')
def released_resolves(context):
    w = context.world
    digest = er.state(w).get("released")
    if not digest:
        raise AssertionError("the scenario released no result")
    er.assert_content(w.api.resolution(digest), f"the released result {digest}")


# --- BS-284: detail an erasure cannot reach is named, and swept when the host returns


@given('data private to "{principal:Name}" was handled by a call whose detail lives on host '
       '"{host:Name}"')
def handled_on_host(context, principal, host):
    """A job of `pa`, whose detail logs live on `host`, calls PRIVATE_TOOL."""
    w = context.world
    er.require(w)
    er.private_tool(w, principal)
    registered(pj.set_project(w, er.PA, as_owner_only=True,
                              extra={"storage": {"detailLogsHost": host}}), f"the project {er.PA}")
    er.hosts(w).add(host)
    doc = er.private_job_doc(w, "jhost", er.PA)
    er.submit_all(w, [doc])
    er.succeeded(w, doc)
    on = [r for r in ex.log_of(w, "jhost").catalogue() if r["body"].get("host") == host]
    assert on, f"no catalogue entry of the job names {host}: its detail does not live there"


# "\"h2\" is unavailable" is area 3.2's wording, defined in test/steps/fuses.py, which hands a host
# introduced above to erasure.host_unavailable().


@then('the erasure record names the detail on "{host:Name}" as not reached')
def names_not_reached(context, host):
    """The erasure's `notReached` lists, under `host`, every call there that handled the principal's
    data, and its `reached` lists none of them."""
    w = context.world
    rec = er.record(w)
    expected = {(e["job"], e["call"]) for e in er.handled(w, host)}
    got = er.not_reached(rec, host)
    missing = sorted(expected - got)
    assert not missing, (f"the erasure's notReached names {sorted(got)} on {host}, not the calls "
                         f"{missing}: {rec.get('notReached')!r}")
    reached = sorted((j, c) for j, c, _ in er.reached_detail(rec) if (j, c) in expected)
    assert not reached, f"the erasure lists the detail of {reached} as reached, though {host} was unavailable"
    er.state(w)["host"] = host


@then('after "{host:Name}" returns, that detail resolves to an erasure record, not content')
def swept_after_return(context, host):
    w = context.world
    if er.state(w).get("host") != host:
        raise AssertionError(f"the scenario named no detail on {host} as not reached")
    er.host_unavailable(w, host, unavailable=False)
    for e in er.handled(w, host):
        what = f"the detail of call {e['call']} of {e['name']}, on {host}"

        def swept(e=e):
            res = er.detail_resolution(w, e)
            return res if "data" not in res else None
        res = ex.wait(w, f"the sweep of {what}", swept, lambda node, q: None, timeout=er.SWEEP_WAIT)
        er.assert_erased(w, res, what)


# --- BS-233: only the owner erases


@when('"{user:Name}" requests the erasure of "{principal:Name}"')
def requests_erasure(context, user, principal):
    """drome started with `--owner`, so that `user` is no owner; a job of `default` uses data private
    to the principal, what it holds is surveyed, and then `user` asks."""
    w = context.world
    er.require(w)
    if user == er.OWNER:
        raise AssertionError(f"the step is about someone who is not {er.OWNER}")
    pj.ensure_owner(w)
    er.private_tool(w, principal)
    doc = er.private_job_doc(w, "jkept", er.DEFAULT)
    er.submit_all(w, [doc])
    er.succeeded(w, doc)
    er.state(w)["survey"] = er.survey(w, principal)
    er.request(w, user, principal)


# "Then the request is refused" is area 5.6's wording, defined in test/steps/receipts.py, which hands
# BS-233's request to erasure.assert_request_refused().


@then('nothing is erased')
def nothing_erased(context):
    """No erasure of the principal is listed; every artifact private to it, and every detail of a
    call that handled it, still resolves to content; no job log has an erased record."""
    w = context.world
    principal = er.state(w)["principal"]
    listed = [e for e in er.erasures(w.api.erasures()) if e.get("principal") == principal]
    assert not listed, f"erasures() lists erasures of {principal}: {listed}"
    for d in er.private_digests(w):
        er.assert_content(w.api.resolution(d), f"the artifact {d}, private to {principal}")
    for e in er.handled(w):
        er.assert_content(er.detail_resolution(w, e), f"the detail of call {e['call']} of {e['name']}")
    for name, _, _ in er.jobs(w):
        erased = ex.log_of(w, name).kind("erased")
        assert not erased, f"the log of {name} has erased records: {[r['body'] for r in erased]}"


# --- BS-234: drome says what was released from a principal's data


@given('three results were delivered, two derived from data of "{principal:Name}", one of them '
       'through a declassify node')
def three_delivered(context, principal):
    """Three jobs of `default`: one whose result reads PRIVATE_TOOL's, one whose result a declassify
    node released from it, one that reads nothing. Each is discharged with its result."""
    w = context.world
    er.require(w)
    er.private_tool(w, principal)
    docs = {"jr-private": er.private_job_doc(w, "jr-private", er.DEFAULT),
            "jr-released": er.release_job_doc(w, "jr-released", er.DEFAULT, None),
            "jr-public": er.public_job_doc(w, "jr-public", er.DEFAULT)}
    er.submit_all(w, docs.values())
    results = {}
    for name, doc in docs.items():
        er.succeeded(w, doc)
        got = er.finished_result(w, name)
        assert got.get("state") == "discharged" and got.get("artifact"), (
            f"{name} delivered no result: result() answered {got!r}")
        results[name] = got["artifact"]
    er.state(w)["results"] = results


@when('a release query for "{principal:Name}" is made')
def release_query(context, principal):
    w = context.world
    er.require(w)
    entries = er.release_entries(w.api.releases(principal))
    er.state(w)["entries"] = entries
    er.state(w)["releases"] = [e["digest"] for e in entries]


@then('the delivered results it returns are exactly those two')
def exactly_two(context):
    """The entries whose `via` is "result" (fixes-20, FS-318 as amended for issue #361): the
    declassify node's question may also have been notified, and a settled notification that
    carried its text is a release of its own (FS-966, BS-964), which this scenario neither waits
    for nor rules out."""
    w = context.world
    results = er.state(w).get("results")
    if not results:
        raise AssertionError("the scenario delivered no results")
    expected = sorted([results["jr-private"], results["jr-released"]])
    entries = er.state(w)["entries"]
    got = sorted(e["digest"] for e in entries if e.get("via") == "result")
    assert got == expected, (f"the delivered results the release query returns are {got}; the "
                             f"results derived from the principal's data are {expected}, and "
                             f"{results['jr-public']} is not one. Every entry: "
                             f"{[(e.get('via'), e.get('digest')) for e in entries]}")


# --- BS-964 (fixes-20): a notification that carried a question's text is a release once it has
# settled


@given('a declassify node\'s question on content private to "{principal:Name}" is notified through a '
       'channel that is sent the question\'s text, and the channel\'s call is held')
def question_notified_held(context, principal):
    """BS-234's released job, alone, under a Policy of `default` naming the tests' own user its
    approver and the base channel its `notify`, which no placement narrows: the question's
    `needed`, `why` and `options` are sent (ARCHITECTURE.md, "drome's API, from area 6.5, for
    OQ-19"). The channel holds every call before it answers; the question is left open."""
    er.notified_and_held(context.world, principal)


@when('a release query for "{principal:Name}" is made while the call is held, and again once it has '
      'settled')
def release_query_held_then_settled(context, principal):
    w = context.world
    er.require(w)
    er.query_held_then_settled(w, principal)


@then('the first answer holds no release through a notification')
def first_no_notification(context):
    w = context.world
    s = er.state(w)["notified"]
    got = [e for e in s["first"] if e.get("via") == "notification"]
    assert not got, (f"the release query made while the channel's call was held returns releases "
                     f"through a notification: {got}")


@then('the second holds exactly {n:d} release through a notification, for that question')
def second_notifications(context, n):
    w = context.world
    s = er.state(w)["notified"]
    got = [e for e in s["second"] if e.get("via") == "notification"]
    mine = [e for e in got if e.get("question") == s["question"] and e.get("job") == s["job"]]
    assert len(got) == n and len(mine) == n, (
        f"the release query made once the notification had settled returns {len(got)} releases "
        f"through a notification, {len(mine)} of them for the question {s['question']} of the job "
        f"{s['job']}, not {n}: {got or [(e.get('via'), e.get('digest')) for e in s['second']]}")


# --- BS-322: an act releases what its attempt had read before it


@given('"{node:Name}" is an effect node pre-approved to call "{tool:Name}"')
def effect_pre_approved_to_call(context, node, tool):
    er.effect_node(context.world, node, tool)


@given('"{node:Name}" calls "{tool:Name}" as "{first:Name}", then reads content private to '
       '"{principal:Name}", then calls "{again:Name}" as "{second:Name}"')
def acts_reads_acts(context, node, tool, first, principal, again, second):
    """The job runs to its end, each node successfully, and c1 and c2 are found by their intents."""
    w = context.world
    if er.state(w).get("effect") != (node, tool) or again != tool:
        raise AssertionError(f"the scenario has no effect node {node} pre-approved to call {tool}, "
                             f"or the step calls {again} beside it: {er.state(w).get('effect')}")
    er.private_tool(w, principal)
    doc = er.acting_job_doc(w, node, tool, first, second)
    er.submit_all(w, [doc])
    er.succeeded(w, doc, er.no_approval)
    er.acted(w, node, tool, first, second)


@then('it returns the call "{call:Name}" as a release through an act')
def returns_call(context, call):
    """An entry with `via` "act" names the call, its digest the call's arguments, its job the
    call's, its outcome settled."""
    w = context.world
    c = er.call_of(w, call)
    got = er.entries_of_call(w, call)
    acts = [e for e in got if e.get("via") == "act" and e.get("call") == c["call"]]
    assert acts, (f"the release query returns no entry through an act for {call}, the call "
                  f"{c['call']}: {got or er.state(w).get('entries')}")
    e = acts[0]
    expected = {"digest": c["arguments"], "job": c["job"], "outcome": "settled"}
    found = {k: e.get(k) for k in expected}
    assert found == expected, f"the release of {call} names {found}, not {expected}: {e}"


@then('it does not return the call "{call:Name}"')
def not_returned(context, call):
    w = context.world
    got = er.entries_of_call(w, call)
    assert not got, (f"the release query returns {call}, the call {er.call_of(w, call)['call']}, "
                     f"made before its attempt read the principal's data: {got}")


# --- BS-320: written text is held by digest, and erased with the principal


MARKER = "M-320"  # the alias of the marker every text holds


@given('an attempt that has read data private to "{principal:Name}" has written a marker into every '
       'text a task, a model or a person writes')
def texts_written(context, principal):
    """Four jobs write each text, each writer having read the principal's data first, and a person
    answers with the marker in the answer and its note (support/erasure.py, "BS-320's texts")."""
    w = context.world
    er.require(w)
    er.write_texts(w, principal, w.marker(MARKER))


@then("no job-log record's body holds the marker")
def no_body_holds(context):
    """In area 9.1 (BS-344), the marker of the message posted, over the logs of that area's jobs
    (support/agora.py)."""
    w = context.world
    if w.agora:
        from support import agora as ag
        if not ag.state(w)["markers"].get("post"):
            raise AssertionError("no message was posted before this step")
        marker = w.marker(ag.state(w)["markers"]["post"])
        logs = [(name, ag.log_of(w, name)) for name, j in ag.state(w)["jobs"].items() if j["job"]]
    else:
        marker = w.marker(MARKER)
        logs = [(name, ex.log_of(w, name)) for name in (er.ASK, er.CONCERN, er.COMPLAIN, er.JUDGED)]
    found = [f"{r['kind']} {r.get('seq')} of {name}"
             for name, log in logs for r in log.records if marker in er.canonical(r["body"])]
    assert not found, f"the marker is held in the body of the records {found}"


@then('each of those texts, read through the API, holds the marker')
def texts_hold(context):
    w = context.world
    er.assert_texts_hold(w, w.marker(MARKER))


@then('each of those texts resolves to an erasure record, not content')
def texts_erased(context):
    er.assert_texts_erased(context.world)

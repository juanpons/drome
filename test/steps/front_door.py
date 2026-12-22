# SPDX-License-Identifier: Apache-2.0
"""The front door (BEHAVIOUR-SPECS.md, 5.1; ARCHITECTURE.md, "drome's API, from area 5.1"): one API
behind three surfaces, who may declare what, an attempt that is never a declarer.

- **Surfaces.** The Python library is the tests' own client; the CLI and the MCP server are
  subcommands of the one `drome` binary, run as this user and spoken to as a person or an agent
  harness would (support/frontdoor.py). What a surface sent to drome and what drome answered is
  read from a tap on the API socket (doubles/tap.py), never from the surface's own account.
- **Callers.** The tests' own user is the owner. `sa` and `person-1` are users on drome-ci, as in
  area 4.2 (support/answerers.py); a scenario that gives one a members entry has drome started
  again with `--members` (World.member), before it admits anything.
- **A declarer's job.** A Job a scenario says `person-1` has submitted is admitted as that user
  (World.declarer), when the scenario's action first needs it admitted; everything else a
  scenario registers is the owner's.
"""
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from doubles.common import plain  # noqa: E402
from doubles.tap import Tap  # noqa: E402
from support import answerers, frontdoor, programs, types  # noqa: E402,F401
from support.client import Api  # noqa: E402
from support.producers import input_digests  # noqa: E402
from support.records import Log  # noqa: E402
from support.world import REPORTER, objects  # noqa: E402

TRUSTED = "ds-trusted"
PUBLIC_TRUSTED = {"confidentiality": {"level": "public"}, "use": [], "integrity": "trusted"}


def program_job(w, job, node="n1"):
    """`job`, one program node that hands over an output, granted REPORTER."""
    w.job_name, w.node_name = job, node
    w.program(node)
    return w.node_spec(node)


def broken_job(w, job):
    """A manifest for `job` that breaks three rules, each its own: a budget the schema refuses, a
    node of width 8 under a policy that allows 4 — with the fuse and the reader the width
    otherwise needs, so that nothing else is wrong with it (FS-173, FS-176, FS-385) — and a
    node reading an input from a node the job does not have."""
    w.job_name, w.node_name = job, "n1"
    w.register_model("tm")
    w.register_model("tj")  # the fuse's judge
    w.node = {"tools": [], "width": frontdoor.WIDTH}
    w.extra_nodes["f1"] = {"graphRole": "fuse", "fuse": {"of": "n1", "mode": "select", "judge": "tj"},
                           "model": "tj", "tools": []}
    w.extra_nodes["n2"] = {}
    w.inputs["n2"] = [frontdoor.GHOST]
    w.result = "f1"
    w.policy_of(job)["maxWidth"] = frontdoor.MAX_WIDTH
    manifest = w.job_manifest()
    manifest["spec"]["budget"]["costCapUsd"] = -1
    w.front["manifest"] = manifest
    return manifest


def source(w, name, labels, node):
    """`node` reads the one item of the Dataset `name`, declared with `labels`: bytes of this
    scenario's own, imported once."""
    w.api  # noqa: B018 - drome must be there before anything is set up for it
    w.datasets[name] = labels
    w.apply([w.dataset_manifest(name)])
    data = json.dumps(f"item of {name} {programs.nonce()}").encode()
    got = w.api.import_artifact(name, data)
    digest = (got or {}).get("digest") if isinstance(got, dict) else None
    if not isinstance(digest, str) or len(digest) != 64:
        raise AssertionError(f"import_artifact({name}) answered {got!r}, not {{\"digest\"}}")
    w.imported[name] = [digest]
    declared = w.dataset_inputs.setdefault(node, [])
    if name not in declared:
        declared.append(name)


def difference(a, b, path=""):
    """Where two declarations differ, as the paths of what does."""
    if isinstance(a, dict) and isinstance(b, dict):
        return [d for k in sorted(set(a) | set(b)) for d in difference(a.get(k), b.get(k), f"{path}/{k}")]
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        return [d for i, (x, y) in enumerate(zip(a, b)) for d in difference(x, y, f"{path}/{i}")]
    return [] if a == b else [path or "/"]


# --- BS-172: three surfaces, one declaration


@given('the manifests for the jobs "{a:Name}", "{b:Name}" and "{c:Name}", which differ only in '
       'their names')
def manifests_by_name(context, a, b, c):
    w = context.world
    program_job(w, a)
    w.complete_nodes()
    w.ensure_channel()  # a Job reaches drome through a surface that does not register it
    w.ensure_default_check()
    base = w.job_manifest()
    manifests = []
    for name in (a, b, c):
        m = copy.deepcopy(base)
        m["metadata"]["name"] = name
        manifests.append(m)
    w.front["manifests"] = manifests


@when('they are submitted through the MCP server, the CLI and the Python library in turn')
def submitted_three_ways(context):
    """The first through `drome mcp`, the second through `drome apply`, the third through the
    library: each must admit its job."""
    w = context.world
    w.api  # noqa: B018
    first, second, third = w.front["manifests"]
    got = []
    mcp = frontdoor.Mcp([str(w.drome.bin), "--socket", str(w.drome.socket), "mcp"]).start()
    w.watchers.append(mcp)
    result = mcp.apply(first)
    assert not result["isError"], f"the MCP server refused {first['metadata']['name']}: {result['text']}"
    got.append(objects(result["json"], [first])[0])
    (w.tmp / "cli").mkdir(exist_ok=True)
    out = frontdoor.cli_apply(w.drome.bin, w.drome.socket, second, w.tmp / "cli")
    assert out["status"] == 0, (f"the CLI exited with status {out['status']}, not 0, applying "
                                f"{second['metadata']['name']}: {out['stdout'][:300]!r}")
    got.append(objects(out["json"], [second])[0])
    got.append(w.apply([third])[0])
    w.front["admitted"] = [(m["metadata"]["name"], o.get("job"))
                           for m, o in zip((first, second, third), got)]
    for name, job in w.front["admitted"]:
        assert job, f"{name} was admitted and given no id"
    w.helper_jobs += [job for _, job in w.front["admitted"]]


@then('the three admitted declarations have the same digest once their names are taken out')
def same_digest(context):
    w = context.world
    docs, digests = [], []
    for name, job in w.front["admitted"]:
        doc = frontdoor.declaration_of(w.api, job)
        got = (doc.get("metadata") or {}).get("name") if isinstance(doc, dict) else None
        assert got == name, f"the declaration of {job} is named {got!r}, not {name}"
        docs.append(doc)
        digests.append(frontdoor.digest_without_name(doc))
    if len(set(digests)) != 1:
        stripped = [frontdoor.without_name(d) for d in docs]
        names = [n for n, _ in w.front["admitted"]]
        raise AssertionError(
            "the three declarations differ once their names are taken out: "
            + "; ".join(f"{names[0]} and {names[i]} at {difference(stripped[0], stripped[i])}"
                        for i in (1, 2) if digests[i] != digests[0])
            + f"; digests {dict(zip(names, digests))}")


# --- BS-173, BS-174: a rejection, from drome


@given('a manifest for "{job:Name}" that breaks three rules')
def manifest_breaking_three(context, job):
    broken_job(context.world, job)


@given('a manifest for "{job:Name}" with a schema violation, a width above the policy\'s maximum '
       'and an edge to nothing')
def manifest_with_three_faults(context, job):
    broken_job(context.world, job)


@when('it is submitted through the Python library and through the CLI')
def submitted_library_and_cli(context):
    """Each through a tap on the API socket, which records what drome received and answered. The
    library's answer is `apply()`'s; the CLI's is its standard output, which must be drome's
    refusal, exit status 1 (ARCHITECTURE.md, "The CLI and the MCP server")."""
    w = context.world
    manifest = w.front["manifest"]
    w.ensure_default_check()
    w.apply([w.policy_manifest()])
    tap = Tap(w.drome.socket, w.tmp / "tap.sock")
    w.listeners.append(tap)
    w.front["tap"] = tap

    def applies():
        return [e for e in tap.exchanges()
                if e["method"] == "POST" and e["path"].rstrip("/").endswith("/apply")]

    lib = Api(tap.path)
    try:
        answer = plain(lib.raw.apply([manifest]))
    except lib.drome.Refused as e:
        answer = {"error": getattr(e, "error", None), "reasons": getattr(e, "reasons", None)}
    except lib.drome.NotReachable as e:
        raise AssertionError(f"drome not reachable: apply(): {e}") from None
    except Exception as e:  # noqa: BLE001 - the library is under test too
        raise AssertionError(f"client apply() raised {type(e).__name__}: {e}") from None
    w.front["library"] = {"answer": answer, "exchanges": applies()}
    (w.tmp / "cli").mkdir(exist_ok=True)
    out = frontdoor.cli_apply(w.drome.bin, tap.path, manifest, w.tmp / "cli")
    w.front["cli"] = {"answer": out["json"], "status": out["status"],
                      "exchanges": applies()[len(w.front["library"]["exchanges"]):]}


def surface_reasons(w, surface):
    return frontdoor.reasons_of(w.front[surface]["answer"], [w.front["manifest"]])


@then('both answers come from drome')
def answers_from_drome(context):
    """For each surface: exactly one apply reached drome, holding the manifest exactly as
    written, and the reasons the surface gave are the ones drome answered with."""
    w = context.world
    manifest = w.front["manifest"]
    assert w.front["cli"]["status"] == 1, (
        f"the CLI exited with status {w.front['cli']['status']}, not 1, for a refusal")
    for name, label in (("library", "the Python library"), ("cli", "the CLI")):
        ex = w.front[name]["exchanges"]
        assert len(ex) == 1, (f"{label} sent {len(ex)} applies to drome, not 1; a surface that "
                              "judges a declaration itself never lets drome see it")
        assert frontdoor.sent(ex[0]["request"], manifest), (
            f"what {label} sent to drome is not the manifest as written: "
            f"{ex[0]['request'][:300]!r}")
        theirs = frontdoor.answered_reasons(ex[0]["response"])
        ours = surface_reasons(w, name)
        assert theirs and sorted(theirs) == sorted(ours), (
            f"{label} gave the reasons {ours}, and drome answered {theirs}")


@then('both list the same {n:d} reasons')
def same_reasons(context, n):
    w = context.world
    lib, cli = surface_reasons(w, "library"), surface_reasons(w, "cli")
    assert len(lib) == n and len(cli) == n, (
        f"the library lists {len(lib)} reasons and the CLI {len(cli)}; the scenario expects {n}")
    assert sorted(lib) == sorted(cli), (f"the library lists the reasons {lib}, the CLI {cli}")


@when('it is submitted')
def it_submitted(context):
    w = context.world
    w.apply([w.policy_manifest()])
    w.submit([w.front["manifest"]])


@then('it is rejected with {n:d} reasons, each naming its field or rule')
def rejected_with_reasons(context, n):
    w = context.world
    o = (w.answer or [{}])[-1]
    assert o.get("outcome") == "refused", (f"drome answered {o.get('outcome')!r}, not refused, "
                                           f"with the reasons {o.get('reasons')!r}")
    reasons = frontdoor.reasons_of({"objects": [o]}, [w.front["manifest"]])
    assert len(reasons) == n, f"drome gave {len(reasons)} reasons, {reasons!r}; the scenario expects {n}"
    named = frontdoor.rules_named(reasons)
    nameless = [r for r, rules in named.items() if not rules]
    assert not nameless, (f"these reasons name none of the field or rule they are about "
                          f"({', '.join(name for name, _ in frontdoor.RULES)}): {nameless}")
    missing = [name for name, _ in frontdoor.RULES if not any(name in v for v in named.values())]
    assert not missing, f"no reason names {missing}; the reasons are {reasons}"


@then('no job "{job:Name}" exists')
def no_such_job(context, job):
    """A job that exists has an id, and the answer of an admission gives it: a refusal gives
    none. The API has no listing of jobs by name, so nothing else of it can be read."""
    w = context.world
    o = (w.answer or [{}])[-1]
    assert o.get("name") == job and o.get("outcome") == "refused" and not o.get("job"), (
        f"drome answered {job} {o.get('outcome')!r}, with the job id {o.get('job')!r}; the "
        "scenario expects it refused and given no job")


# --- BS-175: an acknowledgement is durable


@given('"{job:Name}" has just been acknowledged')
def just_acknowledged(context, job):
    w = context.world
    program_job(w, job)
    w.ensure_applied()


@when('drome is stopped and restarted')
def stopped_and_restarted(context):
    """Stopped as a crash stops it, killed with no chance to clean up, at once; then the same
    command over the same state (ARCHITECTURE.md, "Starting and restarting drome")."""
    w = context.world
    w.api  # noqa: B018
    w.drome.kill()
    if w.drome.socket.exists():
        w.drome.socket.unlink()
    w._api = None
    w.restart()


@then('"{job:Name}" exists and runs')
def exists_and_runs(context, job):
    w = context.world
    assert w.first_answer and w.first_answer.kind("admitted"), (
        "drome's first answer after the restart, the log of the job, holds no admitted record")
    assert (w.job() or {}).get("job") == w.job_id, f"view(show='state') does not give {job} after the restart"
    node = w.node_name
    w.wait_for(f"an attempt of {node} to start", lambda: w.log().attempts_of(node))
    ended = w.wait_for(f"an attempt of {node} to end",
                       lambda: w.log().kind("attempt-ended"))
    outcomes = [r["body"].get("outcome") for r in ended]
    assert "success" in outcomes, f"the attempts of {node} ended {outcomes}, none with success"


# --- BS-176: references are pinned at admission


@given('"{job:Name}" names the tool "{tool:Name}" without a version, and version {n:d} is current '
       'at admission')
def names_tool_without_version(context, job, tool, n):
    w = context.world
    w.job_name, w.node_name = job, "n1"
    w.register_model("tm")
    w.register_tools([(tool, "reads")])
    assert w.versions[tool] == n, f"{tool} is at version {w.versions[tool]}, not {n}"
    w.node = {"tools": [tool]}
    w.declare_call("c1", tool)
    w.front["tool"] = tool


@given('version {n:d} of "{tool:Name}" is published while "{job:Name}" runs')
def published_while_running(context, n, tool, job):
    """Once the job is admitted and its attempt started, with the model holding its first
    request, so that no call is made before the new version exists."""
    w = context.world
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")

    def publish():
        w.ensure_applied(hold=True)
        w.wait_attempt(w.node_name)
        w.settings.setdefault(tool, {})["idempotencyKey"] = "supported"
        w.register_tool(tool)
        assert w.versions[tool] == n, f"{tool} is at version {w.versions[tool]}, not {n}"
        w.release_model()
    w.before_run = publish


@then('every call to "{tool:Name}" records version {n:d}')
def calls_record_version(context, tool, n):
    w = context.world
    published = w.versions.get(tool)
    assert published and published > n, (
        f"{tool} was never published beyond version {n}: it is at version {published}")
    found = [r["body"] for r in w.log().intents(target=tool, target_kind="tool")]
    assert found, f"the job log holds no intent record of a call to {tool}"
    versions = [(b.get("call"), (b.get("target") or {}).get("version")) for b in found]
    wrong = [v for v in versions if v[1] != n]
    assert not wrong, f"calls to {tool} recorded another version than {n}: {wrong}"


# --- BS-177, BS-178: who may declare what


def manifest_of_kind(w, kind):
    """A manifest of `kind` that is nothing but valid: what is wrong with it, if drome refuses
    it, is who sends it. Whatever it names that is not the caller's is the owner's."""
    if kind == "Job":
        program_job(w, "j1")
        w.complete_nodes()
        w.ensure_channel()  # the caller submits it itself, so World.apply does not
        w.ensure_default_check()
        return w.job_manifest()
    if kind == "Policy":
        w.job_name = "j1"
        w.policy = {}
        w.ensure_channel()
        return w.policy_manifest()
    if kind == "Tool":
        w.add_tool("probe-reads", "reads", register=False)
        manifest = w.tool_manifest("probe-reads")
        # The caller's own, in its own project: from area 6.1 the harness's tools are the owner's,
        # in `shared`, which no one else writes.
        manifest["metadata"].pop("project", None)
        return manifest
    if kind == "Check":
        w.checks["chk-sa"] = "exit 0"
        return w.check_manifest("chk-sa")
    raise AssertionError(f"the tests build no manifest of kind {kind}")


@when('"{user:Name}" submits a manifest of kind "{kind:Name}"')
def submits_kind(context, user, kind):
    """As the scheduling agent, whose members entry lets it write Jobs and use every tool: drome
    is started with it, `--scheduling-agent sa` beside."""
    w = context.world
    if user not in answerers.USERS:
        raise AssertionError(f"{user} is not a caller of the tests: {', '.join(answerers.USERS)}")
    w.member(user, ["Job"], ["*"])
    manifest = manifest_of_kind(w, kind)
    got = answerers.call(w.drome.socket, user, "apply", [manifest])
    answer = {"error": got["refused"].get("error"), "reasons": got["refused"].get("reasons")} \
        if "refused" in got else got["ok"]
    w.answer = objects({"objects": frontdoor.as_objects(answer, [manifest])}, [manifest], expect=False)
    w.front.update({"user": user, "kind": kind})
    job = w.answer[0].get("job")
    if job:
        w.helper_jobs.append(job)


@then('the manifest is admitted')
def manifest_admitted(context):
    w = context.world
    o = (w.answer or [{}])[-1]
    want = {"Job": "admitted"}.get(w.front["kind"], "registered")
    assert o.get("outcome") == want and (o.get("job") or w.front["kind"] != "Job"), (
        f"drome answered the {w.front['kind']} of {w.front['user']} {o.get('outcome')!r}, with the "
        f"reasons {o.get('reasons')!r}; the scenario expects it {want}")


@then('the manifest is rejected')
def manifest_rejected(context):
    """Refused, with a reason that names the kind and the declarer, as the rule
    `kind-not-permitted` does (ARCHITECTURE.md, "Who may declare what, until section 6.1")."""
    w = context.world
    o = (w.answer or [{}])[-1]
    assert o.get("outcome") == "refused" and o.get("reasons"), (
        f"drome answered the {w.front['kind']} of {w.front['user']} {o.get('outcome')!r}; the "
        "scenario expects it refused, with a reason")
    text = json.dumps(o.get("reasons"), ensure_ascii=False)
    missing = [n for n in (w.front["kind"], w.front["user"]) if n not in text]
    assert not missing, (f"drome refused the {w.front['kind']} of {w.front['user']} with the "
                         f"reasons {o.get('reasons')!r}, which do not name {missing}")


@given('"{user:Name}" may use "{tool:Name}" only')
def may_use_only(context, user, tool):
    w = context.world
    if user not in answerers.USERS:
        raise AssertionError(f"{user} is not a caller of the tests: {', '.join(answerers.USERS)}")
    w.member(user, ["Job"], [tool])
    w.front["member"] = user


@when('"{user:Name}" submits "{job:Name}" with a node granted "{tool:Name}"')
def submits_with_tool(context, user, job, tool):
    w = context.world
    program_job(w, job)
    if tool not in w.classes:
        w.add_tool(tool, "acts" if "acts" in tool else "reads")
    spec = w.node_spec(w.node_name)
    if tool not in spec["tools"]:
        spec["tools"].append(tool)
    w.declarer = user
    w.refusal_names = [w.node_name, tool, user]
    w.complete_nodes()
    w.submit([w.job_manifest()])


# --- BS-299: a job runs as itself


@given('"{user:Name}" has submitted "{job:Name}" with "{node:Name}" granted "{tool:Name}"')
def has_submitted(context, user, job, node, tool):
    """The job is its declarer's: admitted as `user`, when the scenario's action first needs it,
    from a program node that makes one call to the tool it is granted."""
    w = context.world
    if tool != REPORTER:
        raise AssertionError(f"a program node reaches drome only through {REPORTER}, not {tool}")
    if user not in w.members:
        w.member(user, ["Job"], [tool])
    spec = program_job(w, job, node)
    spec["program"]["script"] = "; ".join([programs.report("run", node), programs.done()])
    w.declarer = user
    w.front["declarer"] = user


@then('every call of "{job:Name}" names an attempt\'s identity and carries no credential of '
      '"{user:Name}"')
def calls_run_as_the_attempt(context, job, user):
    """Every intent record names the attempt that made the call, and nothing of the declarer: not
    in the record, not in what the tool received. The declarer is on the `admitted` record's `by`
    and nowhere else of the log (ARCHITECTURE.md, "Who may declare what, until section 6.1")."""
    w = context.world
    log = w.log()
    attempts = {a.get("attempt") for a in log.attempts_of(w.node_name)}
    intents = log.kind("intent")
    assert intents, f"the job log holds no call of {job}"
    for r in intents:
        identity = r["body"].get("identity") or {}
        assert identity.get("attempt") in attempts and identity.get("node") == w.node_name, (
            f"the call {r['body'].get('call')} names the identity {identity}, not an attempt of "
            f"{w.node_name}: {sorted(attempts)}")
    admitted = log.kind("admitted")
    assert admitted and admitted[0]["body"].get("by") == user, (
        f"the admitted record's by is {(admitted[0]['body'].get('by') if admitted else None)!r}, "
        f"not {user}")
    elsewhere = [r["seq"] for r in log.records if r.get("kind") != "admitted"
                 and user in json.dumps(r, ensure_ascii=False)]
    assert not elsewhere, f"the records {elsewhere} of the log of {job} name {user}"
    for e in w.doubles[REPORTER].received():
        seen = {k: v for k, v in e.items() if k != "log"}
        assert user not in json.dumps(seen, ensure_ascii=False), (
            f"{REPORTER} received a call that carries {user}: {seen}")


# --- BS-303: an attempt is never a declarer


@given('"{node:Name}" reads an artifact labelled trusted')
def reads_trusted(context, node):
    """An item of a Dataset public and trusted, so that its integrity is all that matters
    (area 2.5's step for untrusted is the other half of the Examples)."""
    source(context.world, TRUSTED, PUBLIC_TRUSTED, node)


def attempt_submits(context, attempt, rename):
    """`attempt`'s node is a program that reads what it declares as inputs, then asks the front
    door of its own socket to apply a manifest, and reports the whole answer. The manifest is the
    job's own, with its program's script as it was when the scenario began, since a script
    cannot hold the manifest that holds it; named as the job is for a re-application, or by
    another name for a new Job."""
    w = context.world
    node = w.node_name
    w.complete_nodes()
    body = copy.deepcopy(w.job_manifest())
    if rename:
        body["metadata"]["name"] = rename
    spec = w.node_spec(node)
    spec["program"]["script"] = frontdoor.submits(node, input_digests(w, node), json.dumps(body))
    w.front["body"] = body
    w.ensure_applied()
    got = w.wait_reports(f"{node}'s report of its application",
                         lambda rs: [r for r in rs if r.get("report") == "apply"])
    w.front["application"] = frontdoor.answer_of(got[0].get("result"))
    w.front["attempt"] = attempt
    w.settle()


@when('"{attempt:Name}" submits a manifest of kind "Job" under its own identity')
def attempt_submits_job(context, attempt):
    attempt_submits(context, attempt, "j-by-" + attempt)


@when('"{attempt:Name}" re-applies the declaration of "{job:Name}" under its own identity')
def attempt_reapplies(context, attempt, job):
    w = context.world
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")
    attempt_submits(context, attempt, None)


@then('the submission is rejected, naming "{attempt:Name}" as no member of the project')
def submission_rejected(context, attempt):
    """403 `not-a-member`, its reason naming the attempt; and nothing admitted: the job's log holds
    the one admitted record it had, and the attempt did read what the scenario says it read."""
    w = context.world
    got = w.front["application"]
    assert got["status"] == 403, (f"the attempt's apply was answered {got['head']!r}, not 403: "
                                  f"{got['text'][:300]!r}")
    body = got["body"] if isinstance(got["body"], dict) else {}
    assert body.get("error") == "not-a-member", f"the attempt's apply was refused as {body!r}"
    a = w.attempt_id(attempt)
    reasons = json.dumps(body.get("reasons"), ensure_ascii=False)
    assert a in reasons and "no member of the project" in reasons, (
        f"the reasons {body.get('reasons')!r} do not name {attempt} ({a}) as no member of the "
        "project")
    log = Log(w.api.view(job=w.job_id, show="log")["records"])
    assert len(log.kind("admitted")) == 1, (
        f"the log of {w.job_name} holds {len(log.kind('admitted'))} admitted records")
    reads = [r for r in log.kind("read") if r["body"].get("attempt") == a
             and r["body"].get("as") == "input"]
    assert reads, f"the log holds no read of an input by {attempt} ({a}), so it read nothing first"

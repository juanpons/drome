# SPDX-License-Identifier: Apache-2.0
"""Caches per project (BEHAVIOUR-SPECS.md, 6.3; ARCHITECTURE.md, "drome's API, from area 6.3"): no
model request is served from another project's cache entry, idle or under load, and on a server
drome does not control, the highest isolation step the server supports is applied and recorded.

`tg` and `srv` are tm with its prefix cache on; `pa` and `pb` projects of the owner alone
(support/caches.py).

- **A hit** is what tg records of a request: whether its first block, at least, was held, under
  the request's own messages and salt. That a request from `pb` carried the same prefix as `pa`'s
  is shown by tg's bare cache, blind to drome's marker and salt, so that no hit means something.
- **The step applied** is read three ways: what the requests carry (`cache_salt`, the first
  message `drome-cache-scope: <scope>`, `cache_prompt: false`), `cacheStep` of the Model, and
  `cache` in each request's intent record.
- **Under load** is tg's own requests, eight at a time: each probe records how many were in flight
  when it arrived, and the scenario's report carries `load: saturated` (FS-310, #56), as an
  embedding of its last step in behave's JSON report.
- **Until area 6.3 is built**, BS-228 and BS-229 fail at the request from `pb`, which hits `pa`'s
  entry, and BS-280 at the registration of `srv`, whose `cache` drome does not yet take, or at what
  the request carries.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import caches as cc  # noqa: E402
from support import projects as pj  # noqa: E402
from support import types  # noqa: E402,F401


def tg(w, model):
    if model != cc.TG:
        raise AssertionError(f"the scenario's test gateway cache is {cc.TG}, not {model}")
    if model not in w.doubles:
        cc.server(w, model)
    return w.doubles[model]


# --- BS-228 and BS-229: a cache entry serves only its own project


@given('"{model:Name}" has served a request with a given prefix for a job in "{project:Name}"')
def served_for_project(context, model, project):
    w = context.world
    tg(w, model)
    cc.project(w, project)
    cc.run(w, "ja1", project, model)
    cc.state(w)["first"] = ("ja1", project)


@when('the same prefix is sent for a job in "{other:Name}", and then for a second job in "{project:Name}"')
def same_prefix_then_second(context, other, project):
    w = context.world
    cc.run(w, "jb1", other, cc.TG)
    cc.run(w, "ja2", project, cc.TG)
    cc.state(w).update(probes=["jb1"], second="ja2")


@then('"{model:Name}" reports no hit for the request from "{project:Name}"')
def no_hit_for_request(context, model, project):
    no_hit(context.world, model, project)


@then('the second request from "{project:Name}" may hit the entry')
def second_may_hit(context, project):
    """"May": whether it hit is not asserted; that it was sent and answered, after the request
    from the other project, is."""
    w = context.world
    s = cc.state(w)
    got = cc.requests_of(w, cc.TG, s["second"])
    assert got, f"{cc.TG} received no request from {s['second']}, the second job in {project}"
    late = [e["n"] for e in got if not e.get("completed")]
    assert not late, f"{cc.TG} did not answer requests {late} of {s['second']} in full"
    print(f"the second request from {project} hit: {[(e['n'], e.get('hit')) for e in got]}")


def no_hit(w, model, project):
    s = cc.state(w)
    probes = s.get("probes") or []
    got = cc.requests_of(w, model, *probes)
    assert got, f"{model} received no request from {project}: {cc.summary(w, model)}"
    hit = cc.hits(got)
    assert not hit, (f"{len(hit)} of the {len(got)} requests from {project} hit an entry, as "
                     f"(request, blocks): {hit[:10]}; another project's entry served them (FS-309)")
    cc.same_prefix(got, f"from {project}")
    return got


# --- BS-280: on a server drome does not control, the highest step it supports


@given('the registered server "{model:Name}" supports {supports:CacheSupport}')
def server_supports(context, model, supports):
    w = context.world
    cc.project(w, "pa")
    cc.server(w, model, cc.SUPPORTS[supports])
    cc.state(w).update(server=model, step=cc.STEP[supports])


@when('a job in "{project:Name}" sends a request to "{model:Name}"')
def job_sends_request(context, project, model):
    w = context.world
    cc.run(w, "js1", project, model)
    cc.state(w).update(job="js1", project=project)


@then('the request carries {applied:CacheApplied}')
def request_carries(context, applied):
    w = context.world
    s = cc.state(w)
    got = cc.requests_of(w, s["server"], s["job"])
    assert got, f"{s['server']} received no request from {s['job']}"
    cc.check_carries(w, s["server"], got, applied, s["project"])


@then('the record of "{model:Name}" names the step applied')
def record_names_step(context, model):
    w = context.world
    s = cc.state(w)
    want = s["step"]
    got = cc.cache_step(w, model)
    assert got == want, f"object(Model, {model}) answers cacheStep {got!r}, not {want!r}"
    records = cc.intents(w, model, s["job"])
    assert records, f"the log of {s['job']} holds no intent record of a request to {model}"
    scope = cc.scope(w, s["project"])
    for r in records:
        cache = r["body"].get("cache")
        assert isinstance(cache, dict) and cache.get("step") == want, (
            f"the intent record {r.get('seq')} of a request to {model} records cache {cache!r}, not "
            f"the step {want!r}")
        if want in ("namespace", "salt"):
            assert cache.get("scope") == scope, (
                f"the intent record {r.get('seq')} records the scope {cache.get('scope')!r}, not "
                f"{s['project']}'s {scope}")


# --- BS-392: a request fitted at its budget stays within it with what its cache step adds


@given('the test model "{model:Name}" is registered, its server supporting {supports:CacheSupport}')
def test_model_supporting(context, model, supports):
    """tm, its manifest's `cache.supports` what the row names, as BS-280's server's ("drome's API,
    for issue #143", "For the test session")."""
    w = context.world
    w.caches[model] = {"supports": list(cc.SUPPORTS[supports])}
    w.register_model(model)


@given('"{model:Name}" responds with calls to "{tool:Name}" whose results, counted without what the '
       'cache step adds, fill a fitted request to within {k:d} tokens of {n:d}')
def responds_filling_fitted(context, model, tool, k, n):
    """Two calls and then a final answer, tm's responses counted by request (test/steps/context.py,
    script); the first result FIRST_RESULT bytes, the second sized while the job runs so that the
    third request is within `k` tokens of `n` without the step's additions (support/caches.py,
    FitAtBudget)."""
    w = context.world
    if model not in w.models:
        raise AssertionError(f"{model} is not a test model of this scenario")
    if tool not in w.doubles:
        raise AssertionError(f"{tool} is no test tool of this scenario")
    if n != cc.FIT_BUDGET or cc.tokens(cc.FIT_TARGET) < n - k:
        raise AssertionError(f"the sizing is for {cc.FIT_BUDGET} tokens and a target of "
                             f"{cc.tokens(cc.FIT_TARGET)}, not within {k} of {n}")
    budget = ((w.node_spec(w.node_name).get("context") or {}).get("budget"))
    if budget != n:
        raise AssertionError(f"{w.node_name} declares the budget {budget!r}, not {n}")
    w.script = [{"call": {"name": tool, "arguments": {"q": i}}} for i in (1, cc.FIT_CALL)]
    w.tm_by = "request"
    w.script_calls = len(w.script)
    w.doubles[tool].control("script", {"results": [cc.filler("result 1 ", cc.FIRST_RESULT)],
                                       "then": None})
    fit = cc.FitAtBudget(w, model, tool)
    w.watchers.append(fit)
    cc.state(w)["fit"] = fit


@then('every request "{model:Name}" received carries {applied:CacheApplied}')
def every_request_carries(context, model, applied):
    """After the check that the second result was sized, so that a request fitted at the budget
    was set up (FitAtBudget.check)."""
    w = context.world
    fit = cc.state(w).get("fit")
    if fit is not None:
        print(f"BS-392's sizing, in bytes: {fit.check()}")
    got = w.doubles[model].received() if model in w.doubles else None
    if got is None:
        raise AssertionError(f"{model} is no test model of this scenario")
    cc.check_carries(w, model, got, applied, cc.job_project(w))


# --- BS-229: under load


@given('background requests keep "{model:Name}" saturated')
def keep_saturated(context, model):
    w = context.world
    d = tg(w, model)
    d.control("saturate", {"workers": cc.WORKERS, "pace": cc.PACE})
    cc.wait_busy(w, model)
    cc.state(w)["saturated"] = model


@when('the same prefix is sent for a job in "{project:Name}", {n:d} times')
def same_prefix_n_times(context, project, n):
    """n model requests from jobs in `project`, through the gateway: PROBE_JOBS jobs, run together,
    each sending n / PROBE_JOBS requests."""
    w = context.world
    per_job = -(-n // cc.PROBE_JOBS)
    w.add_tool(cc.REPORTER, "reads")
    # Its invocations are not what the scenario reads: no job is named to it, and none waited for.
    w.doubles[cc.REPORTER].control("configure", {"socket": str(w.drome.socket), "job": "none"})
    cc.script(w, cc.TG, per_job - 1)
    names = [f"jb{i}" for i in range(1, cc.PROBE_JOBS + 1)]
    for name in names:
        cc.submit(w, name, project, cc.TG, tools=[cc.REPORTER])
    deadline = time.time() + cc.PROBE_WAIT
    for name in names:
        pj.ended(w, name, timeout=max(1.0, deadline - time.time()))
    got = cc.requests_of(w, cc.TG, *names)
    cc.state(w).update(probes=names, n=n)
    assert len(got) >= n, (f"the jobs in {project} sent {cc.TG} {len(got)} requests, not {n}: "
                           f"{[(name, len(cc.requests_of(w, cc.TG, name))) for name in names]}")


@then('"{model:Name}" reports no hit on an entry of another project for any request from "{project:Name}"')
def no_foreign_hit_for_any(context, model, project):
    """A probe may hit the entries its own project's earlier probes stored: that is reuse within
    the project (FS-310). It fails on a hit on a block a request from outside it stored first."""
    w = context.world
    got = cc.requests_of(w, model, *(cc.state(w).get("probes") or []))
    assert got, f"{model} received no request from {project}: {cc.summary(w, model)}"
    foreign = cc.foreign_hits(w, model, got, project)
    assert not foreign, (
        f"{len(foreign)} of the {len(got)} requests from {project} hit an entry another project's "
        f"request stored first, as (request, [(the request that stored it, its project)]): "
        f"{foreign[:10]} (FS-310)")
    print(f"{len(cc.hits(got))} of the {len(got)} requests from {project} hit its own entries")
    cc.same_prefix(got, f"from {project}")


@then('the run is recorded as having run under load')
def recorded_under_load(context):
    """Every probe met tg busy with requests of its own, and the report says so."""
    w = context.world
    s = cc.state(w)
    model = s.get("saturated")
    assert model, "the scenario did not saturate a server"
    got = cc.requests_of(w, model, *s["probes"])
    idle = [e["n"] for e in got if not e.get("load")]
    assert not idle, (f"{len(idle)} of the {len(got)} probes arrived while {model} served nothing of "
                      f"its own: {idle[:10]}")
    load = w.doubles[model].control("load")
    assert load["workers"] == cc.WORKERS, f"{model} is no longer saturated: {load}"
    context.attach("text/plain", cc.LOAD_RECORD)

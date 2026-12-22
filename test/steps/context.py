# SPDX-License-Identifier: Apache-2.0
"""What enters a node's context (area 1.3): its fixed parts and their markers, skills, budgets,
the policy's context settings, and what the test model received, request by request.

The layout the checks read is ARCHITECTURE.md, "How a request is laid out"; a request's size is
counted as the gateway counts it, one token per 3 bytes of its body ("How drome counts tokens").
A check of a request's parts reads step requests; a check of its size reads every request
(BEHAVIOUR-SPECS.md, 1.3).

Budgets that "force" pruning or compaction are chosen here, since the scenarios name what they
force and not the number: each result is RESULT_TOKENS tokens, and the budget is OVERHEAD tokens
for everything else a request holds — instructions, skill, task, tool definitions, the calls and
the framing — plus three and a half results. A request fits three results and not four, as long
as drome's overhead is within 2000 tokens of OVERHEAD.
"""
import hashlib
import json
import secrets
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from doubles import tm  # noqa: E402
from doubles.tm import SCOPE_MARKER, text_of  # noqa: E402
from support import context as ctx  # noqa: E402
from support import identity as idn  # noqa: E402
from support import types  # noqa: E402,F401
from support import waits  # noqa: E402
from support.world import Call  # noqa: E402
from support.records import Log, name_of, written  # noqa: E402

RESULT_TOKENS = 4000
OVERHEAD = 1000
FORCING_BUDGET = OVERHEAD + RESULT_TOKENS * 7 // 2
REPORTER = "probe-reads"


def of_model(w, model):
    if model not in w.models:
        raise AssertionError(f"{model} is not a test model of this scenario")


def of_job(w, job):
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")


def policy(w, job):
    if w.job_name is None:
        w.job_name = job  # a feature with no Background (area 7.10): the job its first Given names
    of_job(w, job)
    if w.policy is None:
        w.policy = {}
    return w.policy


def node_context(w, node, budget):
    w.node_spec(node)["context"] = {"budget": budget}


def script(w, steps):
    """tm's responses, counted by request, so that pruning, which may remove a response's
    message, does not change which step comes next, and a new attempt goes on from the last."""
    w.script = steps
    w.tm_by = "request"
    w.script_calls = sum(1 for s in steps if "call" in s or "calls" in s)


def calls(tool, n, first=1):
    return [{"call": {"name": tool, "arguments": {"q": i}}} for i in range(first, first + n)]


def results(w, tool, texts, then=None):
    w.doubles[tool].control("script", {"results": list(texts), "then": then})


def forced_results(w, tool, n):
    """n results of RESULT_TOKENS tokens, each with a marker of its own, in order."""
    w.result_markers = [f"R{i}-{secrets.token_hex(6)}" for i in range(1, n + 1)]
    results(w, tool, [ctx.filler(f"result {m} ", RESULT_TOKENS * 3) for m in w.result_markers])


def entries(w, model):
    """Every request `model` received; in area 9.1, where a step names a node, every request of
    that node's attempts, each with the one model call it was sent for (support/agora.py)."""
    if model not in w.models and model in w.agora.get("nodes", {}):
        from support import agora as ag
        return ag.with_calls(w, model)
    of_model(w, model)
    got = w.invocations(model)
    if not got:
        raise AssertionError(f"{model} received no request")
    return got


# --- the node's fixed parts


@given('"{node:Name}" has instructions with marker "{mi:Name}", the skill "{sk:Name}" with marker '
       '"{ms:Name}" and a task with marker "{mt:Name}"')
def fixed_parts_with_markers(context, node, mi, sk, ms, mt):
    """A node of area 9.1's jobs (BS-390) keeps the tag by which tm tells its requests apart, after
    its marker."""
    w = context.world
    if node in (w.agora.get("nodes") or {}):
        from support import agora as ag
        w.skills[sk] = f"When a result holds a marker, keep it in mind. Skill {w.marker(ms)}."
        w.apply([w.skill_manifest(sk)])
        ag.node(w, node, ag.job_name_of(w, node), skills=[sk],
                instructions=f"Call the tools you are asked to, then answer. Instructions "
                             f"{w.marker(mi)}. You are {ag.tag(w, node)}.",
                task=f"A step {node} of a behaviour test of drome. Task {w.marker(mt)}.")
        return
    spec = w.node_spec(node)
    spec["instructions"] = f"Call the tools you are asked to, then answer. Instructions {w.marker(mi)}."
    spec["task"] = f"A step of a behaviour test of drome. Task {w.marker(mt)}."
    w.skills[sk] = f"When a result holds a marker, keep it in mind. Skill {w.marker(ms)}."
    w.apply([w.skill_manifest(sk)])
    spec["skills"] = [sk]


@given('the task of "{node:Name}" holds marker "{m:Name}"')
def task_holds_marker(context, node, m):
    """Area 1.10 (BS-459): the node's task, sent as the first user message of its requests."""
    w = context.world
    w.node_spec(node)["task"] = f"A step of a behaviour test of drome. Task {w.marker(m)}."


@given('the skill "{sk:Name}" holds {n:d} tokens of text for the model "{model:Name}"')
def skill_of_tokens(context, sk, n, model):
    w = context.world
    of_model(w, model)
    w.skills[sk] = ctx.filler(f"Skill {sk}: ", n * 3)
    w.apply([w.skill_manifest(sk)])


def other_node(context, name, model, budget, fixed, skill):
    """A node of a job beside the scenario's own: instructions and task split its tokens."""
    w = context.world
    of_model(w, model)
    half = fixed * 3 // 2
    spec = {"kind": "derivation", "model": model, "tools": [], "context": {"budget": budget},
            "instructions": ctx.filler(f"Instructions of {name}. ", half),
            "task": ctx.filler(f"Task of {name}. ", fixed * 3 - half)}
    if skill:
        if skill not in w.skills:
            raise AssertionError(f"the scenario registered no skill {skill}")
        spec["skills"] = [skill]
    w.others[name] = spec


@given('"{name:Name}" is a derivation node with the model "{model:Name}", a context budget of '
       '{budget:d} tokens, instructions and a task of {fixed:d} tokens together, and the skill '
       '"{skill:Name}"')
def other_node_with_skill(context, name, model, budget, fixed, skill):
    other_node(context, name, model, budget, fixed, skill)


@given('"{name:Name}" is a derivation node with the model "{model:Name}", a context budget of '
       '{budget:d} tokens, instructions and a task of {fixed:d} tokens together, and no skill')
def other_node_without_skill(context, name, model, budget, fixed):
    other_node(context, name, model, budget, fixed, None)


# --- budgets


@given('"{node:Name}" declares a context budget of {n:d} tokens')
def budget_of(context, node, n):
    node_context(context.world, node, n)


@given('"{node:Name}" declares a context budget of "{value:Name}"')
def budget_named(context, node, value):
    if value != "auto":
        raise AssertionError(f'a budget is a number of tokens or "auto", not {value!r}')
    node_context(context.world, node, value)


@given('"{node:Name}" declares a context budget that forces pruning after the fourth call')
def budget_forcing_pruning(context, node):
    """FORCING_BUDGET, with every result of the node's reads tool RESULT_TOKENS tokens unless a
    later step gives each its own marker: the request after the fourth call is the first that
    does not fit."""
    w = context.world
    node_context(w, node, FORCING_BUDGET)
    w.result_size = RESULT_TOKENS * 3
    results(w, REPORTER, [], ctx.filler("result ", w.result_size))


@given('"{node:Name}" declares a context budget that forces compaction')
def budget_forcing_compaction(context, node):
    """As pruning after the fourth call, with the model scripted to make eight calls, each result
    with its own marker: nothing else in the scenario makes the history grow."""
    w = context.world
    budget_forcing_pruning(context, node)
    script(w, calls(REPORTER, 8))
    forced_results(w, REPORTER, 8)


@given('the test model "{model:Name}" has a context window of {n:d} tokens')
def context_window(context, model, n):
    """Registers the test model with that window, as a new version if the scenario registered it
    already, and as the scenario's test model if not (BS-314)."""
    w = context.world
    w.windows[model] = n
    w.register_model(model)


# --- the policy's context settings, and its description


@given('the policy of "{job:Name}" {declares:Declares} a default context budget of {n:d} tokens')
def policy_default_budget(context, job, declares, n):
    p = policy(context.world, job)
    if declares:
        p.setdefault("context", {})["defaultBudget"] = n
    else:
        (p.get("context") or {}).pop("defaultBudget", None)
        if p.get("context") == {}:
            p.pop("context")


@given('the policy of "{job:Name}" spills results over {limit:d} bytes, keeping {head:d} bytes of '
       'head and {tail:d} bytes of tail')
def policy_spills(context, job, limit, head, tail):
    """In area 9.1, the policy of a job support/agora.py builds (test/steps/agora.py)."""
    spill = {"limitBytes": limit, "headBytes": head, "tailBytes": tail}
    if context.world.agora:
        from support import agora as ag
        ag.spill_policy(context.world, job, spill)
        return
    policy(context.world, job).setdefault("context", {})["spill"] = spill


@given('the policy of "{job:Name}" sets a warning fraction of {f:g}')
def policy_warning(context, job, f):
    policy(context.world, job).setdefault("context", {})["warnFraction"] = f


@given('the policy of "{job:Name}" has a description with marker "{m:Name}"')
def policy_description(context, job, m):
    w = context.world
    policy(w, job)["description"] = f"A policy of a behaviour test of drome. {w.marker(m)}."


# --- what the reads tool returns


@given('"{tool:Name}" returns results of {n:d} tokens each')
def returns_results_of(context, tool, n):
    w = context.world
    if tool not in w.doubles:
        raise AssertionError(f"{tool} is no test tool of this scenario")
    results(w, tool, [ctx.filler(f"result {i} ", n * 3) for i in range(1, 51)],
            ctx.filler("result ", n * 3))


@given('"{tool:Name}" returns a result of {n:d} random bytes')
def returns_random(context, tool, n):
    """Random letters and digits: one byte each in UTF-8, and nothing a JSON string escapes, so
    the result's bytes are the text drome counts and cuts (ARCHITECTURE.md, "What a tool's result
    is, in a request")."""
    w = context.world
    if tool not in w.doubles:
        raise AssertionError(f"{tool} is no test tool of this scenario")
    alphabet = string.ascii_letters + string.digits
    w.big_result = "".join(secrets.choice(alphabet) for _ in range(n))
    results(w, tool, [], w.big_result)


# --- what tm responds with


def script_of(w, model, steps):
    """`steps` for the node's model, as script() sets them; for another model of the scenario, an
    escalation pool's (BS-665), a script of its own beside the node's. A model the scenario names
    and has not registered (BS-665's m1 and m2, in area 1.3, whose Background registers tm alone)
    is registered here."""
    if model not in w.models:
        w.register_model(model)
    of_model(w, model)
    if w.node and w.node.get("model") not in (None, model):
        w.model_scripts[model] = {"steps": steps, "by": "request"}
        return
    script(w, steps)


@given('"{model:Name}" responds with a final answer')
def responds_final_answer(context, model):
    """The model calls nothing: its first response is its final answer."""
    script_of(context.world, model, [])


@given('"{model:Name}" responds with {n:d} calls to "{tool:Name}" and then a final answer')
def responds_n_calls(context, model, n, tool):
    script_of(context.world, model, calls(tool, n))


@given('"{model:Name}" responds with {n:d} calls to "{tool:Name}", each response also holding {k:d} '
       'tokens of text, and then a final answer')
def responds_n_calls_with_text(context, model, n, tool, k):
    """BS-388: each response is the assistant's text, k tokens as the gateway counts them (3k ASCII
    bytes that need no escaping, each with its own marker), and then one call of `tool`, streamed
    as tm streams a call (doubles/tm.py). Pruning removes a call's result, not the text, so the
    history outgrows the budget and drome must summarise ("drome's API, from area 1.7")."""
    calls_with_text(context.world, model, n, tool, k)


def calls_with_text(w, model, n, tool, k):
    of_model(w, model)
    w.text_markers = [f"T{i}-{secrets.token_hex(6)}" for i in range(1, n + 1)]
    steps = []
    for i, m in enumerate(w.text_markers, 1):
        text = ctx.filler(f"text {m} ", k * 3)
        call = tm.call_chunks(tool, {"q": i}, call_id=f"call-text-{i}")
        steps.append({"chunks": [call[0], tm.chunk({"content": text})] + call[1:]})
    script(w, steps)
    w.script_calls = n


@given('"{model:Name}" responds with {n:d} calls to "{tool:Name}", each result with its own marker and each '
       'response also holding {k:d} tokens of text, and then a final answer')
def responds_n_calls_with_markers_and_text(context, model, n, tool, k):
    """BS-663: BS-388's responses, whose history outgrows the budget so that drome summarises, each
    call's result with its own marker as well."""
    w = context.world
    calls_with_text(w, model, n, tool, k)
    forced_results(w, tool, n)


@given('"{model:Name}" responds with {n:d} calls to "{tool:Name}", each result with its own marker, '
       'and then a final answer')
def responds_n_calls_with_markers(context, model, n, tool):
    w = context.world
    of_model(w, model)
    script(w, calls(tool, n))
    forced_results(w, tool, n)


@given('"{model:Name}" responds with a call to drome\'s "{own:Name}" tool saving marker "{m:Name}", '
       'then {n:d} calls to "{tool:Name}"')
def responds_remember_then_calls(context, model, own, m, n, tool):
    w = context.world
    of_model(w, model)
    if own != "remember":
        raise AssertionError(f"drome's tool that saves a note is remember, not {own}")
    script(w, [{"call": {"name": "drome_remember", "arguments": {"note": w.marker(m)}}}] +
           calls(tool, n))
    forced_results(w, tool, n)


@given('"{model:Name}" responds with a call to drome\'s "{own:Name}" tool saving marker "{m:Name}", '
       'then its final answer')
def responds_remember_then_answer(context, model, own, m):
    """Area 1.10 (BS-459): on the node's own model, or on another of the scenario's, such as the
    model an escalation runs on; counted by request, so its first request in that attempt is
    answered with the save and the next with its final answer."""
    w = context.world
    of_model(w, model)
    if own != "remember":
        raise AssertionError(f"drome's tool that saves a note is remember, not {own}")
    steps = [{"call": {"name": "drome_remember", "arguments": {"note": w.marker(m)}}}]
    if model == w.model():
        script(w, steps)
    else:
        w.model_scripts[model] = {"steps": steps, "by": "request"}


@given('"{model:Name}" responds with call "{call:Name}" to "{tool:Name}" and then a final answer')
def responds_call_then_answer(context, model, call, tool):
    w = context.world
    of_model(w, model)
    w.declare_call(call, tool)


@given('"{model:Name}" responds with a call to "{tool:Name}" and then a final answer')
def responds_a_call_then_answer(context, model, tool):
    w = context.world
    of_model(w, model)
    w.declare_call(f"the call to {tool}", tool)


@given('"{model:Name}" responds with calls to "{tool:Name}" whose results grow the request past '
       '{n:d} tokens by the fourth request')
def responds_growing(context, model, tool, n):
    """Five calls, each result a third of `n` tokens and 100 more: the fourth request carries
    three results, more than `n` tokens whatever else it holds."""
    w = context.world
    of_model(w, model)
    size = (n // 3 + 100) * 3
    script(w, calls(tool, 5))
    results(w, tool, [ctx.filler(f"result {i} ", size) for i in range(1, 6)],
            ctx.filler("result ", size))


@given('"{model:Name}" rejects as too long {k:Rejections} after those calls')
def rejects_after_calls(context, model, k):
    w = context.world
    of_model(w, model)
    if getattr(w, "script_calls", None) is None:
        raise AssertionError(f"the scenario scripted no calls of {model} before this step")
    w.doubles[model].control("reject", {"step": w.script_calls, "times": k})


@given('"{model:Name}" rejects as too long, in {form:TooLongForm}, {k:Rejections} after those calls')
def rejects_in_form(context, model, form, k):
    """As above, the rejection's body in OpenAI's form or llama.cpp's (fixes-13, issue #280)."""
    w = context.world
    of_model(w, model)
    if getattr(w, "script_calls", None) is None:
        raise AssertionError(f"the scenario scripted no calls of {model} before this step")
    w.doubles[model].control("reject", {"step": w.script_calls, "times": k, "form": form})


@given('"{model:Name}" refuses with status 500 every request that holds no "user" message')
def refuses_without_user(context, model):
    """Issue #281: as Qwen3.5's chat template refuses it, in llama.cpp's form."""
    w = context.world
    of_model(w, model)
    w.model_setup.append((model, "requireuser", {"on": True}))


# --- approvals and grants


@given('"{node:Name}" is also granted "{tool:Name}", declaring the approval mode "{mode:Name}"')
def also_granted(context, node, tool, mode):
    """Granted an acts tool, the node is recorded an effect node (FS-27): the kind it was
    introduced with is not asserted any more."""
    w = context.world
    spec = w.node_spec(node)
    spec["tools"] = list(spec.get("tools") or []) + [tool]
    spec["approval"] = {"mode": mode}
    spec["kind"] = None
    w.approvals_by_me()


@given('"{who:Name}" allows the call, with a note holding marker "{m:Name}"')
def allows_with_note(context, who, m):
    if who != "ta":
        raise AssertionError(f"the scenario's approver is ta, not {who}")
    w = context.world
    w.approver = "allow"
    w.approval_note = f"Allowed by a behaviour test of drome. {w.marker(m)}."


# --- a stop on a model request


@given('drome stopped at {point:Point} on the request of "{node:Name}" to "{model:Name}" after its '
       '{k:Ordinal} call to "{tool:Name}"')
def stopped_on_request_after_call(context, point, node, model, k, tool):
    """The request after the model's k-th call to `tool` is its n-th request, n counted over the
    script: each step is one request, and the request after a step's call is the next one."""
    w = context.world
    if node != w.node_name:
        raise AssertionError(f"the job has no node {node}")
    of_model(w, model)
    steps = w.script or []
    found = [i for i, s in enumerate(steps) if name_of((s.get("call") or {}).get("name")) == tool]
    if len(found) < k:
        raise AssertionError(f"{model} is scripted to make {len(found)} calls to {tool}, not {k}")
    alias = f"the request after call {k} to {tool}"
    w.calls[alias] = Call(alias, model, None, found[k - 1] + 2, True)
    w.crash(alias, point)


# --- digests (FS-74)


@given('the digests of every job-log record and stored artifact of "{job:Name}" have been taken '
       'after each append')
def digests_taken(context, job):
    w = context.world
    of_job(w, job)

    def start():
        w.digest_watch = ctx.DigestWatch(w.drome.socket, w.job_id)
        w.watchers.append(w.digest_watch)
    w.after_applied.append(start)


# --- submitting other jobs


@when('the job "{job:Name}" holding "{a:Name}" and "{b:Name}" is submitted')
def job_holding_submitted(context, job, a, b):
    w = context.world
    for n in (a, b):
        if n not in w.others:
            raise AssertionError(f"the scenario introduced no node {n}")
    w.other_job = job
    got = w.submit([w.job_doc(job, [(a, w.others[a]), (b, w.others[b])])])[0]
    if got.get("job"):
        w.helper_jobs.append(got["job"])


@given('"{name:Name}" is a derivation node with the model "{model:Name}" and a context budget of '
       '{budget:d} tokens')
def other_node_with_budget(context, name, model, budget):
    """A node of a job beside the scenario's own, with no tool and nothing else declared."""
    w = context.world
    of_model(w, model)
    w.others[name] = {"kind": "derivation", "model": model, "tools": [],
                      "context": {"budget": budget}}


@when('the job "{job:Name}" holding "{node:Name}" is submitted')
def job_holding_one_submitted(context, job, node):
    w = context.world
    if node not in w.others:
        raise AssertionError(f"the scenario introduced no node {node}")
    w.other_job = job
    got = w.submit([w.job_doc(job, [(node, w.others[node])])])[0]
    if got.get("job"):
        w.helper_jobs.append(got["job"])


@then('"{job:Name}" is admitted')
def job_is_admitted(context, job):
    w = context.world
    o = (w.answer or [{}])[-1]
    assert o.get("kind") == "Job" and o.get("name") == job and o.get("outcome") == "admitted", (
        f"drome answered {job} {o.get('outcome')!r}, with the reasons {o.get('reasons')!r}; the "
        "scenario expects it admitted")


@then('the rejection names "{node:Name}"')
def rejection_names(context, node):
    w = context.world
    o = (w.answer or [{}])[-1]
    reasons = json.dumps(o.get("reasons"), ensure_ascii=False)
    assert o.get("outcome") == "refused" and f"{node}" in reasons, (
        f"drome answered {o.get('name')} {o.get('outcome')!r}, with the reasons {reasons}, which do "
        f"not name {node}")


@then('no attempt of "{a:Name}" or "{b:Name}" starts')
def no_attempt_of_nodes(context, a, b):
    """Nothing to start if the job has no id; if it has one, its log is watched for a while."""
    w = context.world
    o = (w.answer or [{}])[-1]
    job = o.get("job")
    if not job:
        return
    def started():
        log = Log(w.api.view(job=job, show="log")["records"])
        return [s.get("node") for s in log.attempts_of(a) + log.attempts_of(b)]
    started = ctx.wait_until(started, 10)
    assert not started, f"attempts of {started} started in {o.get('name')}"


@then('a job holding only "{node:Name}" is admitted')
def job_with_only_node_admitted(context, node):
    w = context.world
    if node not in w.others:
        raise AssertionError(f"the scenario introduced no node {node}")
    name = f"{getattr(w, 'other_job', 'job')}-{node}"
    o = w.submit([w.job_doc(name, [(node, w.others[node])])])[0]
    if o.get("job"):
        w.helper_jobs.append(o["job"])
    assert o.get("outcome") == "admitted", (
        f"drome answered a job holding only {node} {o.get('outcome')!r}, with the reasons "
        f"{o.get('reasons')!r}")


# --- the requests tm received: their size


@then('every request "{model:Name}" received is at most {n:d} tokens as the gateway counts them')
def every_request_within(context, model, n):
    w = context.world
    got = entries(w, model)
    over = [(e["n"], ctx.tokens(ctx.raw(e))) for e in got if ctx.tokens(ctx.raw(e)) > n]
    assert not over, f"requests to {model} over {n} tokens, as (request, tokens): {over}"


@then('lineage records {n:d} as the budget of "{node:Name}"')
def lineage_budget(context, n, node):
    w = context.world
    started = w.log().attempts_of(node)
    if not started:
        raise AssertionError(f"the job log records no attempt of {node}")
    got = [(a.get("attempt"), a.get("budget")) for a in started]
    assert all(b == n for _, b in got), (
        f"the attempts of {node} record the budgets {got}, not {n}")


# --- the requests tm received: their parts (step requests)


def steps_of(w, model):
    got = ctx.step_requests(entries(w, model))
    if not got:
        raise AssertionError(f"{model} received no step request")
    return got


@then('for every request "{model:Name}" received, drome\'s rebuild of it is identical byte for byte')
def rebuild_identical(context, model):
    w = context.world
    for e in entries(w, model):
        if len(e.get("calls") or []) != 1:
            raise AssertionError(f"request {e['n']} to {model} cannot be told apart as one call: "
                                 f"the job log held the open model calls {e.get('calls')} then")
        call = e["calls"][0]
        rebuilt = w.api.rebuild(w.job_id, call)
        got = ctx.raw(e)
        where = next((i for i, (x, y) in enumerate(zip(rebuilt, got)) if x != y),
                     min(len(rebuilt), len(got)))
        assert rebuilt == got, (
            f"drome's rebuild of {call} ({len(rebuilt)} bytes) differs from request {e['n']} as "
            f"{model} received it ({len(got)} bytes), first at byte {where}: rebuilt "
            f"{rebuilt[where:where + 80]!r}, received {got[where:where + 80]!r}")


@then('in every request "{model:Name}" received, the markers appear in the order "{a:Name}", '
      '"{b:Name}", "{c:Name}", then the working history')
def markers_in_order(context, model, a, b, c):
    w = context.world
    for e in steps_of(w, model):
        found = [(m, ctx.position(e, w.marker(m))) for m in (a, b, c)]
        missing = [m for m, p in found if p is None]
        assert not missing, f"step request {e['n']} to {model} does not carry {missing}"
        places = [p for _, p in found]
        assert places == sorted(places) and len(set(places)) == 3, (
            f"in step request {e['n']} to {model} the markers are at (message, offset) "
            f"{dict(found)}, not in the order {a}, {b}, {c}")
        history = [i for i, m in enumerate(ctx.messages(e)) if m.get("role") in ("assistant", "tool")]
        early = [i for i in history if i <= places[2][0]]
        assert not early, (f"in step request {e['n']} to {model}, messages {early} of the working "
                           f"history come before the task's, message {places[2][0]}")


def no_users_in_a_row(w, models):
    """FS-506: of every request each model received, step and summary requests alike, none holds
    two user messages in a row."""
    problems = []
    for model in models:
        for e in entries(w, model):
            got = ctx.users_in_a_row(e)
            if got:
                roles = [m.get("role") for m in ctx.messages(e)]
                problems.append(f"request {e['n']} to {model}, messages {got[0]} and {got[0] + 1} "
                                f"of {roles}")
    assert not problems, "two user messages in a row: " + "; ".join(problems)


@then('no request "{model:Name}" received holds two user messages in a row')
def no_two_users(context, model):
    no_users_in_a_row(context.world, [model])


@then('no request "{a:Name}" or "{b:Name}" received holds two user messages in a row')
def no_two_users_of_either(context, a, b):
    no_users_in_a_row(context.world, [a, b])


@then('every request "{model:Name}" received holds exactly one system message, its first')
def one_system_message(context, model):
    """FS-416: of the request's messages, only the first has the role `system`."""
    w = context.world
    for e in steps_of(w, model):
        roles = [m.get("role") for m in ctx.messages(e)]
        assert [i for i, r in enumerate(roles) if r == "system"] == [0], (
            f"step request {e['n']} to {model} has the messages {roles}, not one system message, "
            "first")


@then('the system message of every request "{model:Name}" received holds the cache marker, then '
      'marker "{a:Name}", then marker "{b:Name}"')
def system_message_parts(context, model, a, b):
    """FS-416: the cache marker, the line "drome-cache-scope: <scope>", is the system message's
    first line ("drome's API, for issues #111 to #113"); the instructions' marker comes after it,
    and the skill's after that."""
    w = context.world
    for e in steps_of(w, model):
        msgs = ctx.messages(e)
        first = msgs[0] if msgs and isinstance(msgs[0], dict) else {}
        text = text_of(first.get("content")) if first.get("role") == "system" else ""
        assert text, f"step request {e['n']} to {model} begins with {first!r}, not a system message"
        line = text.split("\n", 1)[0]
        scope = line[len(SCOPE_MARKER):] if line.startswith(SCOPE_MARKER) else ""
        assert scope.strip() and not any(c.isspace() for c in scope), (
            f"the system message of step request {e['n']} to {model} begins with {line[:80]!r}, "
            f"not the cache marker {SCOPE_MARKER}<scope>")
        places = [(m, text.find(w.marker(m))) for m in (a, b)]
        missing = [m for m, p in places if p < 0]
        assert not missing, (f"the system message of step request {e['n']} to {model} does not "
                             f"carry {missing}: {text[:200]!r}")
        assert len(line) < places[0][1] < places[1][1], (
            f"in the system message of step request {e['n']} to {model}, the cache marker ends at "
            f"{len(line)} and the markers are at {dict(places)}, not in the order marker, {a}, {b}")


def every_request(w, model):
    """Every request `model` received, step and summary requests alike, at least one."""
    of_model(w, model)
    # Read again until the model's server has received one (issue #330, BS-389: under load the
    # judge's request came after the When step had settled).
    got = waits.until(w, lambda: w.doubles[model].received(), bool)
    if not got:
        raise AssertionError(f"{model} received no request")
    return got


@then('the system message of every request "{model:Name}" received holds the cache marker, then '
      'the line "{line}", then marker "{a:Name}", then marker "{b:Name}"')
def system_message_names_model(context, model, line, a, b):
    """FS-450, FS-416: the cache marker is the first line, the Model line the second, and the
    instructions' marker and then the skill's come after it (support/identity.py)."""
    w = context.world
    problems = []
    for e in every_request(w, model):
        found = idn.model_line_problems(e, line)
        if not found:
            text = idn.system_text(e)
            after = idn.line_ends(text)
            places = [(m, text.find(w.marker(m), after)) for m in (a, b)]
            missing = [m for m, p in places if p < 0]
            if missing:
                found = [f"the system message of request {e['n']} does not carry {missing} after "
                         f"the Model line: {text[:300]!r}"]
            elif not places[0][1] < places[1][1]:
                found = [f"in the system message of request {e['n']}, the markers are at "
                         f"{dict(places)}, not in the order {a}, {b}"]
        problems += found
    assert not problems, f"of the requests {model} received: " + "; ".join(problems)


@then('the system message of every request "{model:Name}" received holds the line "{line}", after the '
      'cache marker and before anything else')
def system_message_begins_with_model(context, model, line):
    """FS-450: every request, a step's, a summary's or a judge's, holds the Model line as the
    second line of its system message, the cache marker the first."""
    w = context.world
    problems = []
    for e in every_request(w, model):
        problems += idn.model_line_problems(e, line)
    assert not problems, f"of the requests {model} received: " + "; ".join(problems)


@then('"{model:Name}" received at least one summary request')
def received_a_summary(context, model):
    """A summary request is one whose intent records `purpose: summary` ("drome's API, from area
    1.7", "For the test session"); tm, which answers it apart from its script, must have
    received it too."""
    w = context.world
    of_model(w, model)
    intents = [r for r in w.log().intents(None, model, "model")
               if (r["body"] or {}).get("purpose") == "summary"]
    assert intents, (f"the job log records no intent of a summary request to {model}: the budget "
                     "forced no summary")
    got = ctx.summary_requests(w.doubles[model].received())
    assert got, (f"the log records {len(intents)} summary requests to {model}, and {model} received "
                 "none it recognised as one")


@then('every request "{model:Name}" received contains the instructions and the task in full')
def fixed_parts_in_full(context, model):
    w = context.world
    parts = {"instructions": w.node.get("instructions"), "task": w.node.get("task")}
    for e in steps_of(w, model):
        for what, text in parts.items():
            assert ctx.position(e, text) is not None, (
                f"step request {e['n']} to {model} does not carry the {what} in full: {text!r}")


@then('every call id in every request "{model:Name}" received appears once as a call and once as a '
      'result')
def calls_with_results(context, model):
    w = context.world
    for e in steps_of(w, model):
        made = ctx.calls_of(e)
        answered = [i for i, _ in ctx.results_of(e)]
        bad = {i: (made.count(i), answered.count(i)) for i in set(made) | set(answered)
               if (made.count(i), answered.count(i)) != (1, 1)}
        assert not bad, (f"in step request {e['n']} to {model}, call ids appear as (calls, "
                         f"results): {bad}")


def removable(e):
    """Tool results a request could lose: all but those of its last response, which the model
    has not yet seen."""
    msgs = ctx.messages(e)
    last = next((m for m in reversed(msgs) if m.get("role") == "assistant" and m.get("tool_calls")),
                None)
    latest = {tc.get("id") for tc in (last or {}).get("tool_calls") or []}
    return [i for i, _ in ctx.results_of(e) if i not in latest]


@then('no request "{model:Name}" received carries a summary while it carries a tool result that '
      'could be removed')
def summary_only_when_nothing_to_remove(context, model):
    """A tool result that could be removed is any but those of the request's last response."""
    w = context.world
    for e in steps_of(w, model):
        if ctx.summaries_in(e):
            left = removable(e)
            assert not left, (f"step request {e['n']} to {model} carries a summary and the tool "
                              f"results {left}, which could have been removed first")


@then('the tool results missing from each request "{model:Name}" received are the oldest ones')
def missing_are_oldest(context, model):
    """Each step request carries the results of the latest calls settled before it, and none of
    an earlier call without every later one: the markers present are the last ones delivered.
    And at least one step request lacks a result delivered before it: a run that never pruned
    shows nothing about what pruning removes (FS-70, "disappear oldest first")."""
    w = context.world
    markers = getattr(w, "result_markers", None)
    if not markers:
        raise AssertionError("the scenario gave no result a marker of its own")
    pruned = []
    for e in steps_of(w, model):
        attempt = ctx.attempt_of(e, w.node_name)
        log = ctx.snapshot(e)
        mine = {r["body"]["call"] for r in log.intents(w.node_name, REPORTER, "tool")
                if r["body"].get("attempt") == attempt}
        delivered = len({r["body"]["call"] for r in log.settlements() if r["body"]["call"] in mine})
        text = " ".join(t for _, t in ctx.results_of(e))
        present, oldest = ctx.results_present(markers, delivered, text)
        assert oldest, (
            f"step request {e['n']} to {model}, after {delivered} results, carries the results "
            f"{present}; the ones missing are not the oldest")
        if len(present) < delivered:
            pruned.append(e["n"])
    assert pruned, (f"every step request to {model} carries every result delivered before it: "
                    "nothing was pruned")


@then('every summary in a request "{model:Name}" received equals the stored output of a settled '
      'model request of the same attempt')
def summaries_are_settled_outputs(context, model):
    w = context.world
    log = w.log()
    for e in steps_of(w, model):
        found = ctx.summaries_in(e)
        if not found:
            continue
        attempt = ctx.attempt_of(e, w.node_name)
        outputs = []
        for r in log.intents(w.node_name, model, "model"):
            b = r["body"]
            if b.get("attempt") != attempt or b.get("purpose") != "summary":
                continue
            for s in log.settlements(b.get("call")):
                outputs.append(ctx.model_output_text(w.api.artifact(s["body"].get("output"))))
        for summary in found:
            assert summary in outputs, (
                f"step request {e['n']} to {model} carries the summary {summary[:120]!r}, which is "
                f"no settled summary request's output in {attempt}: {[o[:60] for o in outputs]}")


@then('the first request over {n:d} tokens carries drome\'s budget warning')
def first_over_warned(context, n):
    w = context.world
    got = steps_of(w, w.model())
    over = [e for e in got if ctx.tokens(ctx.raw(e)) > n]
    if not over:
        raise AssertionError(f"no step request to {w.model()} was over {n} tokens: "
                             f"{[ctx.tokens(ctx.raw(e)) for e in got]}")
    w.first_over = over[0]
    assert ctx.warned(over[0]), (f"step request {over[0]['n']}, the first over {n} tokens "
                                 f"({ctx.tokens(ctx.raw(over[0]))}), carries no budget warning")


@then("no earlier request carries it")
def no_earlier_warning(context):
    w = context.world
    first = getattr(w, "first_over", None)
    if first is None:
        raise AssertionError("no request was found to be the first over the fraction")
    early = [e["n"] for e in steps_of(w, w.model()) if e["n"] < first["n"] and ctx.warned(e)]
    assert not early, f"step requests {early}, before request {first['n']}, carry the warning"


@then('every request "{model:Name}" received carries the definition of "{tool:Name}", marked as a '
      'proposal only')
def proposal_defined(context, model, tool):
    w = context.world
    for e in steps_of(w, model):
        defs = ctx.definitions(e)
        assert tool in defs, f"step request {e['n']} to {model} does not define {tool}: {sorted(defs)}"
        assert defs[tool].startswith(ctx.PROPOSAL_PREFIX), (
            f"in step request {e['n']} to {model}, {tool} is described {defs[tool][:80]!r}, not "
            f"beginning {ctx.PROPOSAL_PREFIX!r}")


@then('no request "{model:Name}" received carries the definition of a tool "{node:Name}" may '
      'neither call nor propose')
def only_granted_or_proposed(context, model, node):
    w = context.world
    spec = w.node_spec(node)
    allowed = {name_of(t) for t in (spec.get("tools") or []) + (spec.get("proposes") or [])}
    for e in entries(w, model):
        others = [t for t in ctx.definitions(e) if t not in allowed and not t.startswith("drome_")]
        assert not others, (f"request {e['n']} to {model} defines {others}, which {node} may "
                            "neither call nor propose")


# --- markers that must, or must not, reach the model


@then('no request "{model:Name}" received contains "{a:Name}" or "{b:Name}"')
def no_request_contains(context, model, a, b):
    w = context.world
    for e in entries(w, model):
        data = ctx.raw(e)
        found = [m for m in (a, b) if w.marker(m).encode() in data]
        assert not found, f"request {e['n']} to {model} contains {found}"
    if getattr(w, "approval_note", None):
        # What never reached the model shows something only if the note was given.
        notes = [written(w.api, r).get("note") for r in w.log().kind("answer")]
        assert w.approval_note in notes, (
            f"the job log records no answer with the note that holds the marker: {notes}")


def save_request(w, model):
    got = [e for e in entries(w, model)
           if any(name_of(tc.get("name")) == "drome_remember" for tc in e.get("tool_calls") or [])]
    if not got:
        raise AssertionError(f"{model} never responded with a call to drome_remember")
    return got[0]


@then('every request "{model:Name}" received after the save in the first attempt contains '
      '"{m:Name}"')
def after_save_contains(context, model, m):
    w = context.world
    saved = save_request(w, model)
    first = w.log().attempts_of(w.node_name)[0].get("attempt")
    later = [e for e in entries(w, model)
             if e["n"] > saved["n"] and ctx.attempt_of(e, w.node_name) == first]
    if not later:
        raise AssertionError(f"{model} received no request in the first attempt after the save")
    bare = [e["n"] for e in later if w.marker(m).encode() not in ctx.raw(e)]
    assert not bare, f"requests {bare} of the first attempt, after the save, do not contain {m}"


@then('no request of the next attempt of "{node:Name}" contains "{m:Name}"')
def next_attempt_without(context, node, m):
    w = context.world
    started = w.log().attempts_of(node)
    if len(started) < 2:
        raise AssertionError(f"the job log records {len(started)} attempts of {node}, no next one")
    second = started[1].get("attempt")
    mine = [e for e in entries(w, w.model()) if ctx.attempt_of(e, node) == second]
    if not mine:
        raise AssertionError(f"{w.model()} received no request of the next attempt, {second}")
    found = [e["n"] for e in mine if w.marker(m).encode() in ctx.raw(e)]
    assert not found, f"requests {found} of the next attempt, {second}, contain {m}"


# --- a spilled result (FS-72, FS-73)


def request_after(w, alias):
    call = w.call_id(alias)
    for e in entries(w, w.model()):
        if e.get("summary"):
            continue
        if ctx.snapshot(e).settlements(call):
            return e, call
    raise AssertionError(f"{w.model()} received no request after {alias} ({call}) was settled")


def spilled(w, alias):
    """The tool message for `alias` in the request after it, as its {"spilled": {...}} object."""
    e, call = request_after(w, alias)
    c = w.call(alias)
    asked = [tc for x in entries(w, w.model()) for tc in x.get("tool_calls") or []
             if name_of(tc.get("name")) == c.target]
    if not asked:
        raise AssertionError(f"{w.model()} never responded with a call to {c.target}")
    ids = {tc["id"] for tc in asked}
    texts = [t for i, t in ctx.results_of(e) if i in ids]
    if not texts:
        raise AssertionError(f"request {e['n']}, after {alias}, carries no tool message for it")
    try:
        got = json.loads(texts[-1])
    except ValueError:
        raise AssertionError(f"the tool message for {alias} in request {e['n']} is not the JSON of a "
                             f"spilled result: {texts[-1][:200]!r}")
    s = got.get("spilled") if isinstance(got, dict) else None
    if not isinstance(s, dict):
        raise AssertionError(f"the tool message for {alias} in request {e['n']} holds no spilled "
                             f"result: {texts[-1][:200]!r}")
    return e, s


def big(w):
    if not getattr(w, "big_result", None):
        raise AssertionError("the scenario scripted no large result")
    return w.big_result


@then('the request after "{call:Name}" carries the first {head:d} and the last {tail:d} bytes of the '
      'result, and a reference')
def spilled_head_tail(context, call, head, tail):
    w = context.world
    result = big(w)
    e, s = spilled(w, call)
    assert s.get("head") == result[:head], (
        f"the spilled head in request {e['n']} is {len(s.get('head') or '')} bytes, not the "
        f"result's first {head}")
    assert s.get("tail") == result[-tail:], (
        f"the spilled tail in request {e['n']} is {len(s.get('tail') or '')} bytes, not the "
        f"result's last {tail}")
    ref = s.get("reference")
    assert isinstance(ref, str) and len(ref) == 64, f"the spilled result's reference is {ref!r}"
    w.spill = (head, tail, ref)


@then('the request after "{call:Name}" carries no other byte of the result')
def spilled_nothing_else(context, call):
    """No 32-byte stretch of the result between its head and tail, taken every 16 bytes, is in the
    request: with random letters and digits, any of it carried would be found."""
    w = context.world
    result = big(w)
    if not getattr(w, "spill", None):
        raise AssertionError("the head and tail of the spilled result were not found first")
    head, tail, _ = w.spill
    e, _ = request_after(w, call)
    data = ctx.raw(e).decode("utf-8", "replace")
    middle = result[head:len(result) - tail]
    found = [k for k in range(0, max(len(middle) - 32, 0) + 1, 16) if middle[k:k + 32] in data]
    if found:
        raise AssertionError(f"request {e['n']} carries {len(found)} stretches of the result between "
                             f"its head and tail, the first at byte {head + found[0]}")


@then('the reference resolves in the store to content whose digest equals the digest of the result')
def spilled_reference_resolves(context):
    w = context.world
    result = big(w)
    if not getattr(w, "spill", None):
        raise AssertionError("no reference was found in the request")
    ref = w.spill[2]
    data = w.api.artifact(ref)
    want = hashlib.sha256(result.encode()).hexdigest()
    got = hashlib.sha256(data).hexdigest()
    assert got == want, (f"the reference {ref} resolves to {len(data)} bytes with the digest {got}; "
                         f"the result, {len(result)} bytes, has {want}")


# --- FS-74


@then("every record and artifact whose digest was taken is still present with the same digest")
def digests_unchanged(context):
    w = context.world
    watch = getattr(w, "digest_watch", None)
    if watch is None:
        raise AssertionError("no digest was taken: the job was never admitted")
    watch.stop()
    watch.take()
    if not watch.records:
        raise AssertionError(f"no record's digest was taken: {watch.errors[-3:]}")
    now = {r.get("seq"): ctx.record_digest(r) for r in watch.read()}
    changed = [s for s, d in watch.records.items() if now.get(s) != d]
    assert not changed, f"the records at seq {changed} are gone or changed since they were appended"
    lost = [d for d, h in watch.artifacts.items()
            if (lambda data: data is None or hashlib.sha256(data).hexdigest() != h)(watch.artifact(d))]
    assert not lost, f"the artifacts {lost} are gone or changed since they were first served"
    assert compacted(w), (f"no request {w.model()} received lost a tool result or carried a "
                          "summary: the run compacted nothing, so what it kept shows nothing")


def compacted(w):
    """Whether some step request lacks a result delivered before it, or carries a summary."""
    markers = getattr(w, "result_markers", None) or []
    for e in ctx.step_requests(w.invocations(w.model())):
        if ctx.summaries_in(e):
            return True
        log = ctx.snapshot(e)
        delivered = sum(1 for r in log.intents(w.node_name, REPORTER, "tool")
                        if log.settlements(r["body"]["call"]))
        text = " ".join(t for _, t in ctx.results_of(e))
        if any(m not in text for m in markers[:delivered]):
            return True
    return False


# --- an overflow (FS-76, FS-77)


@then('"{model:Name}" has received {n:d} requests for the step after those calls')
@then('"{model:Name}" has received {n:d} request for the step after those calls')
def requests_for_step(context, model, n):
    w = context.world
    got = [e for e in ctx.step_requests(w.invocations(model)) if e.get("step") == w.script_calls]
    assert len(got) == n, (f"{model} received {len(got)} requests for the step after "
                           f"{w.script_calls} calls, not {n}")



@then('the second of them differs from the first')
def second_differs(context):
    """BS-664: the request sent again after llama.cpp's rejection was compacted (FS-76)."""
    w = context.world
    got = [e for e in ctx.step_requests(w.invocations(w.model())) if e.get("step") == w.script_calls]
    if len(got) < 2:
        raise AssertionError(f"{w.model()} received {len(got)} requests for the step after "
                             f"{w.script_calls} calls, not two")
    assert ctx.messages(got[0]) != ctx.messages(got[1]), (
        f"requests {got[0]['n']} and {got[1]['n']} to {w.model()} carry the same messages: the "
        "request was sent again as it was rejected")


# --- a summary request's layout (FS-75, issue #281)


def summaries_received(w, model):
    of_model(w, model)
    got = ctx.summary_requests(w.doubles[model].received())
    if not got:
        raise AssertionError(f"{model} received no summary request")
    return got


@then('every summary request "{model:Name}" received holds a "system" message beginning '
      '"drome: summarise" and exactly one "user" message')
def summary_layout(context, model):
    """Past drome's cache marker and the Model line (doubles/tm.py, unmarked and unnamed)."""
    w = context.world
    for e in summaries_received(w, model):
        msgs = tm.unnamed(tm.unmarked(ctx.messages(e)))
        roles = [m.get("role") for m in msgs]
        systems = [text_of(m.get("content")) for m in msgs if m.get("role") == "system"]
        assert any(s.startswith("drome: summarise") for s in systems), (
            f"summary request {e['n']} to {model} holds no system message beginning 'drome: "
            f"summarise': {[s[:60] for s in systems]}")
        assert roles.count("user") == 1, (
            f"summary request {e['n']} to {model} holds {roles.count('user')} user messages, not "
            f"one: its roles are {roles}")


@then('the "user" message of every summary request holds the markers of the results it replaces')
def summary_user_holds_markers(context):
    """The results a summary request replaces are those whose markers it carries; each must be in
    its one user message, and it must carry at least one."""
    w = context.world
    markers = getattr(w, "result_markers", None)
    if not markers:
        raise AssertionError("the scenario gave no result a marker of its own")
    model = w.model()
    for e in summaries_received(w, model):
        whole = ctx.raw(e).decode("utf-8", "replace")
        carried = [m for m in markers if m in whole]
        assert carried, f"summary request {e['n']} to {model} carries no result's marker"
        users = [text_of(m.get("content")) for m in ctx.messages(e) if m.get("role") == "user"]
        text = "\n".join(users)
        outside = [m for m in carried if m not in text]
        assert not outside, (f"summary request {e['n']} to {model} carries the markers {outside} "
                             "outside its user message")


@then('"{model:Name}" answered every summary request')
def answered_every_summary(context, model):
    w = context.world
    bad = [(e["n"], e.get("fault") or ("not completed" if not e.get("completed") else None))
           for e in summaries_received(w, model)
           if e.get("fault") or e.get("refused") or not e.get("completed")]
    assert not bad, f"{model} did not answer the summary requests {bad}"


@then('the recorded outcome of the attempt of "{node:Name}" is "{outcome:Name}"')
def the_attempt_outcome(context, node, outcome):
    w = context.world
    found = w.node_info(node).get("attempts") or []
    if len(found) != 1:
        raise AssertionError(f"{node} has {len(found)} attempts, not one: "
                             f"{[(x.get('attempt'), x.get('outcome')) for x in found]}")
    got = found[0].get("outcome")
    assert got == outcome, f"the recorded outcome of the attempt of {node} is {got!r}, not {outcome!r}"


# --- a second overflow (FS-77, FS-92)


@given('"{node:Name}" declares no escalation pool')
def declares_no_pool(context, node):
    """Nothing under recovery.capability: a capability failure goes to a person (FS-102)."""
    w = context.world
    spec = w.node_spec(node)
    capability = (spec.get("recovery") or {}).get("capability") or {}
    capability.pop("pool", None)


@then('the recorded outcome of attempt "{attempt:Name}" is "failed", class "{cls:Name}" with '
      'source "{source:Name}"')
def failed_with_class(context, attempt, cls, source):
    w = context.world
    a = w.attempt_id(attempt)
    found = [x for x in w.node_info(w.node_name).get("attempts") or [] if x.get("attempt") == a]
    got = found[0].get("outcome") if found else None
    assert got == "failed", f"the recorded outcome of {attempt} is {got!r}, not 'failed'"
    ended = [r["body"] for r in w.log().kind("attempt-ended", attempt=a)
             if r["body"].get("outcome") == "failed"]
    if not ended:
        raise AssertionError(f"the job log holds no failed attempt-ended record of {attempt}")
    pair = (ended[-1].get("class"), ended[-1].get("classSource"))
    assert pair == (cls, source), (f"{attempt} failed with the class {pair[0]!r} from {pair[1]!r}, "
                                   f"not {cls!r} from {source!r}")
    assert found[0].get("class") == cls, (f"view(show='state') gives {attempt} the class "
                                          f"{found[0].get('class')!r}, not {cls!r}")


@then('the next attempt of "{node:Name}" uses the model "{model:Name}" and succeeds')
def next_attempt_on(context, node, model):
    w = context.world
    w.settle()
    started = w.log().attempts_of(node)
    first = w.attempt_id(next(iter(w.attempt_aliases))) if w.attempt_aliases else None
    ids = [s.get("attempt") for s in started]
    if first not in ids or ids.index(first) + 1 >= len(ids):
        raise AssertionError(f"{node} has no attempt after {first}: its attempts are {ids}")
    nxt = started[ids.index(first) + 1]
    assert name_of(nxt.get("model")) == model, (
        f"the attempt after {first}, {nxt.get('attempt')}, uses the model {nxt.get('model')!r}, "
        f"not {model}")
    found = [x for x in w.node_info(node).get("attempts") or [] if x.get("attempt") == nxt.get("attempt")]
    got = found[0].get("outcome") if found else None
    assert got == "success", f"the attempt {nxt.get('attempt')} on {model} ended {got!r}, not success"


@then('"{job:Name}" has not failed')
def job_not_failed(context, job):
    w = context.world
    of_job(w, job)
    failed = w.log().kind("failed")
    assert not failed, f"{job} has a failed record: {failed[0]['body']}"

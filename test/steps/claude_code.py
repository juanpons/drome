# SPDX-License-Identifier: Apache-2.0
"""Claude Code as a model's wire (area 1.11, BS-493 to BS-504): a Model on `endpoint:
claude-code:`, answered by the fake claude that drome's gateway runs once per request, which
reaches the fake Anthropic API through drome's pass-through and proxy (support/claude_code.py,
doubles/fake_claude.py, doubles/anthropic.py)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from doubles import anthropic, fake_claude  # noqa: E402
from support import agora as ag  # noqa: E402
from support import claude_code as cc  # noqa: E402
from support import policies  # noqa: E402
from support import types  # noqa: E402,F401
from support.records import the_attempt, written  # noqa: E402

CONVERSATION_LABELS = "internal, no use restriction, trusted"


def of_node(w, node):
    if node != w.node_name:
        raise AssertionError(f"{node} is not the scenario's node, {w.node_name}")


def problems_or_none(problems, what):
    assert not problems, f"{what}:\n  " + "\n  ".join(problems)


# --- the Models (BS-493 and the Givens of BS-494 to BS-504)


def submit_registration(w, name, endpoint, version, credential=False):
    w.api  # noqa: B018
    w.submit([cc.registration(name, endpoint, version, credential)])


@when('the Model "{m:Name}" is registered with the endpoint "{e:Name}" and no Claude Code version')
def registered_no_version(context, m, e):
    submit_registration(context.world, m, e, None)


@when('the Model "{m:Name}" is registered with the endpoint "{e:Name}", the Claude Code version '
      '"{v:Name}" and a credential')
def registered_with_credential(context, m, e, v):
    submit_registration(context.world, m, e, v, credential=True)


@when('the Model "{m:Name}" is registered with the endpoint "{e:Name}" and the Claude Code version '
      '"{v:Name}"')
def registered_with_version(context, m, e, v):
    submit_registration(context.world, m, e, v)


@when('the Model "{m:Name}" is registered with an https endpoint and the Claude Code version '
      '"{v:Name}"')
def registered_https_with_version(context, m, v):
    submit_registration(context.world, m, cc.HTTPS_ENDPOINT, v)


@given("the Model \"{m:Name}\" is registered on Claude Code's wire")
def on_wire(context, m):
    cc.register(context.world, m)


@given("the Model \"{m:Name}\" is registered on Claude Code's wire, priced {i:g} and {o:g} US dollars "
       "per million input and output tokens")
def on_wire_priced(context, m, i, o):
    cc.register(context.world, m, price={"inputPerMTok": i, "outputPerMTok": o})


@given("the Model \"{m:Name}\" is registered on Claude Code's wire, with a timeout of {n:d} seconds")
def on_wire_timeout(context, m, n):
    cc.register(context.world, m, timeout=n)


@given("the Model \"{m:Name}\" is registered on Claude Code's wire, with the Claude Code version "
       "\"{v:Name}\"")
def on_wire_version(context, m, v):
    cc.register(context.world, m, version=v)


# --- the node


def node_on(w, node, model, **extra):
    of_node(w, node)
    if model not in w.models:
        w.register_model(model)
    w.node = dict({"kind": "derivation", "tools": [], "model": model}, **extra)


@given('"{n:Name}" is a derivation node with the model "{m:Name}" and the budget\'s maxTokens {k:d}')
def node_max_tokens(context, n, m, k):
    node_on(context.world, n, m, budget={"maxTokens": k})


@given('"{n:Name}" is a derivation node with the model "{m:Name}" that declares no transient retry')
def node_no_retry(context, n, m):
    node_on(context.world, n, m, recovery={"transient": {"retries": 0}})


@given('the folder "{f:Name}" of drome\'s state directory holds a login with marker "{mk:Name}"')
def login_with_marker(context, f, mk):
    w = context.world
    if f != cc.STATE:
        raise AssertionError(f"the login is in the folder {cc.STATE} of drome's state, not {f}")
    cc.login(w, w.marker(mk))


# --- the fake Anthropic API


@given('"{m:Name}" answers the first request of "{n:Name}" with a call to "{tool:Name}", and the second '
       'with text')
def answers_call_then_text(context, m, n, tool):
    w = context.world
    of_node(w, n)
    if not cc.on_wire(w, m):
        raise AssertionError(f"{m} is not a Model on Claude Code's wire")
    cc.answers(w, [{"blocks": [cc.tool_use(cc.wire_name(w, tool), {"q": 1})]},
                   {"blocks": [cc.text(f"output of {n}")]}])


@given('the fake Anthropic API answers every request with status {s:d}')
def every_status(context, s):
    cc.every(context.world, s)


@given('the fake Anthropic API answers every request with status {s:d} and "{msg}"')
def every_status_message(context, s, msg):
    cc.every(context.world, s, f"{msg}: 250000 tokens > 200000 maximum")


@given("the fake Anthropic API answers a step's two requests with the usages {a:d}, {b:d}, {c:d}, {d:d} "
       "and {e:d}, {f:d}, {g:d}, {h:d}")
def two_usages(context, a, b, c, d, e, f, g, h):
    w = context.world
    cc.script(w, requests=2)
    usage = lambda i, cw, cr, o: {"input": i, "cacheWrite": cw, "cacheRead": cr, "output": o}  # noqa: E731
    cc.answers(w, [{"usage": usage(a, b, c, d)}, {"usage": usage(e, f, g, h)}])


# --- the fake claude


@given('the fake claude makes two requests to Anthropic for each step')
def two_requests(context):
    cc.script(context.world, requests=2)


@given('the fake claude reports "{text}" before any request')
def reports_before_any(context, text):
    if text != "Not logged in":
        raise AssertionError(f"the fake claude reports {fake_claude.NOT_LOGGED_IN!r}, not {text!r}")
    cc.script(context.world, notLoggedIn=True)


@given('the fake claude reports the cost {c:g}')
def reports_cost(context, c):
    cc.script(context.world, cost=c)


@given('the fake claude writes "{t}" and then exits with status {s:d}')
def partial_exit(context, t, s):
    cc.script(context.world, partial={"text": t, "then": "exit", "status": s})


@given('the fake claude writes "{t}" and then falls silent for {n:d} seconds')
def partial_silent(context, t, n):
    cc.script(context.world, partial={"text": t, "then": "silent", "seconds": n})


@given('the fake claude connects through its proxy to "{host}" on port {p:d}')
def connects(context, host, p):
    w = context.world
    s = cc.state(w)
    s["connect"] = s.get("connect", []) + [{"host": host, "port": p}]
    cc.script(w, connect=s["connect"])


@given('the fake claude ends a message with calls to "{a}" and "{b}", calls tools/call on the stub, and '
       'writes a marker file {n:d} seconds later unless stopped')
def ends_with_calls(context, a, b, n):
    """The node that joins the conversation is on the scenario's Model on Claude Code's wire, and
    the conversation is registered for it, labelled internal, trusted, as area 9.1's are. Its
    first request is answered with the two calls, a post to it and a wait of 1 second, and its
    second with text."""
    w = context.world
    models = list(cc.state(w)["models"])
    if len(models) != 1:
        raise AssertionError(f"the scenario has {models} on Claude Code's wire, not one Model")
    nodes = ag.state(w)["nodes"]
    if list(nodes) != [w.node_name]:
        raise AssertionError(f"the step is about the one node that joins a conversation, not {list(nodes)}")
    entry = nodes[w.node_name]
    entry["extra"]["model"] = models[0]
    conversations = entry["conversations"]
    if len(conversations) != 1:
        raise AssertionError(f"{w.node_name} joins {conversations}, not one conversation")
    conv = conversations[0]
    if conv not in ag.state(w)["conversations"]:
        ag.register(w, conv, ag.DEFAULT, ag.LABELS[CONVERSATION_LABELS])
    want = {cc.bare(a), cc.bare(b)}
    if want != {ag.POST, ag.WAIT}:
        raise AssertionError(f"the step is about {ag.POST} and {ag.WAIT}, not {a} and {b}")
    post_args = {"conversation": conv, "text": f"a post of {w.node_name} {w.marker('cc-post')}"}
    calls = {cc.bare(a): post_args, cc.bare(b): {"seconds": 1}}
    cc.answers(w, [{"blocks": [cc.tool_use(a, calls[cc.bare(a)]), cc.tool_use(b, calls[cc.bare(b)])]},
                   {"blocks": [cc.text(f"output of {w.node_name}")]}])
    cc.state(w)["calls"] = [cc.bare(a), cc.bare(b)]
    cc.script(w, stubCall=True, marker=True, afterToolUse=n)


@when("the job holding \"{n:Name}\" runs to completion, every outbound connection at drome's host "
      "captured")
def runs_captured(context, n):
    w = context.world
    if (w.proj.get("agora service") or {}).get("captured run"):
        # Area 10.10's BS-827: a member of a Conversation, on tm (support/agoras.py).
        from support import agoras as av
        av.captured_run(w, n)
        return
    of_node(w, n)
    policies.capture(w)  # drome started again under the capture; the seam named to it again
    cc.ensure(w)
    w.node_spec(n)
    w.run()


# --- FS-532: one claude per request


@then('each request of "{n:Name}" ran one fake claude, with the arguments and environment area '
      '{area} lists')
def one_claude_per_request(context, n, area):
    w = context.world
    of_node(w, n)
    if area != "1.11":
        raise AssertionError(f"the arguments and environment are area 1.11's, not area {area}'s")
    cc.need_runs(w)
    log = w.log()
    by_call, stray = cc.runs_by_call(w, n, log)
    problems = [f"a fake claude -p ran for no step call of {n}: its ANTHROPIC_BASE_URL is "
                f"{(r.get('env') or {}).get('ANTHROPIC_BASE_URL')!r}" for r in stray]
    if not by_call:
        problems.append(f"the log records no step call of {n} to its model")
    for call, runs in by_call:
        if len(runs) != 1:
            problems.append(f"the step call {call} ran {len(runs)} fake claude -p, not one")
            continue
        req = cc.drome_request(w, call)
        max_tokens = ((w.node.get("budget") or {}).get("maxTokens"))
        problems += [f"call {call}: {p}" for p in cc.arg_problems(w, call, runs[0], req)]
        problems += [f"call {call}: {p}" for p in cc.env_problems(w, call, runs[0], max_tokens)]
    for r in cc.version_runs(w):
        problems += [f"claude --version (run {r.get('n')}): {p}" for p in cc.version_env_problems(w, r)]
    problems_or_none(problems, f"the fake claude runs of {n} are not FS-532's")


@then("each fake claude's working folder and home folder were empty, and are gone")
def folders_empty_and_gone(context):
    w = context.world
    cc.need_runs(w)
    problems = []
    for r in cc.print_runs(w):
        call = cc.call_of(r)
        if not call:
            problems.append(f"run {r.get('n')} names no call in its ANTHROPIC_BASE_URL")
            continue
        problems += [f"run {r.get('n')} (call {call}): {p}" for p in cc.folder_problems(w, call, r)]
    problems_or_none(problems, "the folders of the fake claude runs")


@then('no fake claude\'s environment holds "{var}"')
def no_env_holds(context, var):
    w = context.world
    cc.need_runs(w)
    holding = [(r.get("n"), r.get("kind"), r["env"][var]) for r in cc.runs(w) if var in (r.get("env") or {})]
    assert not holding, f"fake claude runs whose environment holds {var}: (run, kind, value) {holding}"


@then('every fake claude\'s environment holds "{var}" as "{value}"')
def every_env_holds(context, var, value):
    w = context.world
    cc.need_runs(w)
    wrong = [(r.get("n"), r.get("kind"), (r.get("env") or {}).get(var)) for r in cc.runs(w)
             if (r.get("env") or {}).get(var) != value]
    assert not wrong, f"fake claude runs whose {var} is not {value!r}: (run, kind, value) {wrong}"


@then('every fake claude\'s "{var}" is the folder "{f:Name}" of drome\'s state directory')
def every_env_is_folder(context, var, f):
    w = context.world
    cc.need_runs(w)
    want = Path(w.drome.state) / f
    wrong = [(r.get("n"), (r.get("env") or {}).get(var)) for r in cc.runs(w)
             if not cc.same_path((r.get("env") or {}).get(var) or "", want)]
    assert not wrong, f"fake claude runs whose {var} is not {want}: (run, value) {wrong}"


# --- FS-533: the transcript


def runs_of_steps(w, n):
    """The -p run of each step call of `n`, in order: (call, run)."""
    by_call, _ = cc.runs_by_call(w, n)
    out = []
    for call, runs in by_call:
        if len(runs) != 1:
            raise AssertionError(f"the step call {call} of {n} ran {len(runs)} fake claude -p, not one")
        out.append((call, runs[0]))
    return out


@then('the first fake claude\'s prompt is the task of "{n:Name}" alone')
def first_prompt_is_task(context, n):
    w = context.world
    of_node(w, n)
    cc.need_runs(w)
    steps = runs_of_steps(w, n)
    assert steps, f"the log records no step call of {n}"
    task = w.node_entry(n, w.node)["task"]
    got = steps[0][1].get("stdin")
    assert got == task, f"the first fake claude's prompt is {got!r}, not the task of {n}, {task!r}"


@then("the second fake claude's prompt holds the opening line, the task in a user tag, the call in a "
      "tool_call tag, its result in a tool_result tag and the closing line, in that order")
def second_prompt_transcript(context):
    w = context.world
    n = w.node_name
    steps = runs_of_steps(w, n)
    assert len(steps) >= 2, f"{n} made {len(steps)} step requests, not two"
    call, run = steps[1]
    prompt = run.get("stdin") or ""
    req = cc.drome_request(w, call)
    msgs = req.get("messages") or []
    task = w.node_entry(n, w.node)["task"]
    calls = [tc for m in msgs if m.get("role") == "assistant" for tc in m.get("tool_calls") or []]
    results = [m for m in msgs if m.get("role") == "tool"]
    assert calls and results, (f"drome's second request for {n} holds the tool calls {calls} and the "
                               f"tool results {results}, not one of each")
    problems_or_none(cc.transcript_problems(prompt, task, calls[0], results[0]),
                     f"the second fake claude's prompt, {prompt[:2000]!r}")


@then("each fake claude's system prompt file holds its request's system message, byte for byte")
def system_prompt_files(context):
    w = context.world
    n = w.node_name
    cc.need_runs(w)
    problems = []
    for call, run in runs_of_steps(w, n):
        want = cc.system_message(cc.drome_request(w, call))
        got = cc.system_prompt(run)
        if want is None:
            problems.append(f"drome's request of {call} holds no system message")
        elif got != want.encode("utf-8"):
            problems.append(f"the system prompt file of {call} holds {got[:300]!r}, not drome's system "
                            f"message {want[:300]!r}")
    problems_or_none(problems, "the system prompt files")


# --- FS-534: the login


@then('the fake Anthropic API received "{mk:Name}" as the bearer token')
def received_bearer(context, mk):
    w = context.world
    token = w.marker(mk)
    got = cc.messages_received(w)
    assert got, "the fake Anthropic API received no messages request"
    wrong = [(e.get("n"), e.get("bearer")) for e in got if e.get("bearer") != token]
    assert not wrong, f"requests the fake Anthropic API received with another bearer token: {wrong}"


@then('neither the job log nor the store holds "{mk:Name}"')
def neither_holds(context, mk):
    w = context.world
    needle = w.marker(mk)
    log = w.log()
    in_log = cc.log_holding(log, needle)
    in_store = cc.store_holding(w, needle.encode())
    assert not in_log and not in_store, (f"{mk} ({needle}) is held by the records (seq, kind) {in_log} "
                                         f"and the store's files {in_store}")


# --- FS-535: what Anthropic receives, recorded and rebuilt


def recorded_pairs(w, n):
    """(upstream record, the fake API's entry) for each request the fake received, in order."""
    log = w.log()
    calls = set(cc.step_calls(w, n, log))
    ups = cc.upstreams(log, calls)
    got = cc.received(w)
    assert got, "the fake Anthropic API received no request"
    assert len(ups) == len(got), (f"the log of {n}'s attempt holds {len(ups)} upstream records, and the "
                                  f"fake Anthropic API received {len(got)} requests "
                                  f"({[e.get('requestLine') for e in got]})")
    return list(zip(ups, got)), log


@then('the log of "{n:Name}"\'s attempt holds every request the fake Anthropic API received, with its '
      'response')
def log_holds_every_request(context, n):
    w = context.world
    of_node(w, n)
    pairs, _ = recorded_pairs(w, n)
    problems = []
    per_call = {}
    for up, entry in pairs:
        call = up.get("call")
        per_call[call] = per_call.get(call, 0) + 1
        what = f"upstream {up.get('n')} of {call}"
        if up.get("n") != per_call[call]:
            problems.append(f"{what}: numbered {up.get('n')}, not {per_call[call]}")
        if up.get("status") != entry.get("status"):
            problems.append(f"{what}: status {up.get('status')}, not {entry.get('status')}")
        for key in ("request", "response"):
            if not isinstance(up.get(key), str) or len(up.get(key)) != 64:
                problems.append(f"{what}: its {key} is {up.get(key)!r}, not a digest")
        if problems:
            continue
        problems += cc.request_problems(entry, w.api.artifact(up["request"]), f"{what}, as recorded")
        response = w.api.artifact(up["response"])
        if anthropic.sent_bytes(entry) not in response:
            problems.append(f"{what}: the response recorded does not hold the {len(anthropic.sent_bytes(entry))} "
                            "bytes of body the fake Anthropic API sent")
        if str(entry.get("status")).encode() not in response.split(b"\n", 1)[0]:
            problems.append(f"{what}: the response recorded does not begin with its status "
                            f"{entry.get('status')}: {response[:80]!r}")
    problems_or_none(problems, f"the upstream records of {n}")


@then("each request rebuilt equals the one the fake Anthropic API received, byte for byte, but for its "
      "redacted credentials")
def rebuilt_equals_received(context):
    w = context.world
    pairs, _ = recorded_pairs(w, w.node_name)
    problems = []
    for up, entry in pairs:
        data = w.api.rebuild(w.job_id, up.get("call"), upstream=up.get("n"))
        problems += cc.request_problems(entry, data, f"rebuild({up.get('call')}, upstream={up.get('n')})")
    problems_or_none(problems, "the requests rebuilt")


@then('no record holds the bearer token')
def no_record_holds_token(context):
    w = context.world
    token = cc.state(w)["token"]
    log = w.log()
    found = [f"the record {s} ({k})" for s, k in cc.log_holding(log, token)]
    for up in cc.upstreams(log, set(cc.step_calls(w, w.node_name, log))):
        for key in ("request", "response"):
            d = up.get(key)
            if isinstance(d, str) and len(d) == 64 and token.encode() in w.api.artifact(d):
                found.append(f"the {key} of upstream {up.get('n')} of {up.get('call')}")
    assert not found, f"the bearer token is held by {found}"


# --- FS-536: the proxy


OUTCOMES = {"let through": "allowed", "refused": "refused"}


@then('the connection to "{host}" is {outcome} and recorded in the log of "{n:Name}"\'s attempt, with its '
      'host and outcome')
def connection_recorded(context, host, outcome, n):
    w = context.world
    of_node(w, n)
    if outcome not in OUTCOMES:
        raise AssertionError(f"a connection is let through or refused, not {outcome}")
    cc.need_runs(w)
    seen = [c for r in cc.print_runs(w) for c in r.get("connections") or [] if c.get("host") == host]
    assert seen, f"the fake claude asked its proxy for no connection to {host}"
    problems = []
    for c in seen:
        if "error" in c:
            problems.append(f"the fake claude's CONNECT to {host} failed: {c['error']}")
        elif (c.get("code") == 200) != (outcome == "let through"):
            problems.append(f"the proxy answered the CONNECT to {host} {c.get('status')!r}, so it was not "
                            f"{outcome}")
    oauth = [e for e in cc.received(w) if e.get("target", "").startswith("/v1/oauth/token")]
    if outcome == "let through" and not oauth:
        problems.append("nothing sent through the tunnel reached the fake Anthropic API, in "
                        "platform.claude.com's place")
    if outcome == "refused" and oauth:
        problems.append(f"the fake Anthropic API received {len(oauth)} requests through a tunnel to {host}")
    log = w.log()
    calls = set(cc.step_calls(w, n, log))
    recs = [c for c in cc.connections(log, calls) if c.get("host") == host]
    if not recs:
        problems.append(f"the log of {n}'s attempt records no connection to {host}; it records "
                        f"{cc.connections(log)}")
    for r in recs:
        if r.get("port") != 443 or r.get("outcome") != OUTCOMES[outcome]:
            problems.append(f"the connection record {r} is not port 443, {OUTCOMES[outcome]}")
    problems_or_none(problems, f"the connection to {host}")


@then('every connection captured is a recorded call')
def captured_are_recorded(context):
    """Every connection drome's process made, as the capture saw it, is to the fake Anthropic API,
    in the place of api.anthropic.com or platform.claude.com, and is one of the upstream
    requests or allowed connections the log records; drome looked up no name. A capture that
    saw no connection to the fake API sees nothing, and proves nothing."""
    w = context.world
    cap = w.layers.get("capture")
    if cap is None:
        raise AssertionError("drome's connections were not captured")
    log = w.log()
    api = cc.api(w)
    entries = [e for e in cap.entries() if e["call"] in ("connect", "resolve")]
    to_api = [e for e in entries if e.get("host") == "127.0.0.1" and e.get("port") == api.port]
    problems = []
    if not to_api:
        problems.append(f"the capture saw no connection to the fake Anthropic API at 127.0.0.1:{api.port}, "
                        f"so it does not see drome's connections; it saw {entries[:5]}")
    known = policies.endpoints(w)
    for e in entries:
        if e["call"] == "resolve":
            problems.append(f"drome looked up the name {e['name']}")
        elif e not in to_api and known.get(f"{e['host']}:{e['port']}") != cc.API:
            who = known.get(f"{e['host']}:{e['port']}")
            if who is None or who not in policies.called(log):
                problems.append(f"drome connected to {e['host']}:{e['port']} ({who or 'no double'}), "
                                "which no call of the log records")
    recorded = len(cc.upstreams(log, set(r["body"].get("call") for r in log.kind("upstream")))) + \
        len([c for c in cc.connections(log) if c.get("outcome") == "allowed"])
    if len(to_api) > recorded:
        problems.append(f"drome connected {len(to_api)} times to the fake Anthropic API, and the log "
                        f"records {recorded} upstream requests and allowed connections")
    problems_or_none(problems, "the connections captured")


# --- FS-537: the stub


@then('the tools the stub listed are those of the request, by name and parameters')
def stub_listed_request_tools(context):
    w = context.world
    steps = runs_of_steps(w, w.node_name)
    assert steps, f"the log records no step call of {w.node_name}"
    call, run = steps[0]
    stub = run.get("stub")
    assert stub, f"the fake claude of {call} started no stub: its arguments are {run.get('args')}"
    got = {t.get("name"): t.get("inputSchema") for t in stub.get("tools") or []}
    want = {(t.get("function") or {}).get("name"): (t.get("function") or {}).get("parameters")
            for t in cc.drome_request(w, call).get("tools") or []}
    assert got == want, (f"the stub listed {sorted(got)}, and drome's request carries {sorted(want)}; or "
                         f"their parameters differ: listed {got}, request {want}")


@then('the stub answered tools/call with an error')
def stub_answered_error(context):
    w = context.world
    calls = [r.get("stubCall") for r in cc.print_runs(w) if r.get("stubCall")]
    assert calls, "the fake claude made no tools/call on the stub"
    wrong = [c for c in calls if not ("error" in c or (c.get("result") or {}).get("isError") is True)]
    assert not wrong, f"the stub answered tools/call with {wrong}, not an error"


@then('the recorded response holds the calls "{a}" and "{b}", with finish reason "{reason}"')
def recorded_response_calls(context, a, b, reason):
    w = context.world
    log = w.log()
    calls = cc.step_calls(w, w.node_name, log)
    assert calls, f"the log records no step call of {w.node_name}"
    responses = log.responses(calls[0])
    assert responses, f"the log records no response of {calls[0]}"
    data = w.api.artifact(responses[-1]["body"]["content"])
    got, finishes = cc.response_calls(data)
    names = [name for name, _ in got]
    assert names == [a, b] and finishes and finishes[-1] == reason, (
        f"the response recorded for {calls[0]} holds the calls {names} with the finish reasons {finishes}, "
        f"not {[a, b]} with {reason!r}: {data[:600]!r}")
    for name, args in got:
        try:
            json.loads(args)
        except ValueError:
            raise AssertionError(f"the call {name} carries the arguments {args!r}, not JSON as Claude "
                                 "wrote them") from None


@then('drome made the calls "{a}" and "{b}"')
def drome_made_calls(context, a, b):
    """drome_post and drome_wait are recorded as area 9.1 records them: a post's `posted` record,
    and a wait's `closing` with outcome `waited`."""
    w = context.world
    if {a, b} != {ag.POST, ag.WAIT}:
        raise AssertionError(f"the step is about {ag.POST} and {ag.WAIT}, not {a} and {b}")
    log = w.log()
    marker = w.marker("cc-post")
    posted = [r["body"] for r in log.kind("posted")]
    waited = [r["body"] for r in log.kind("closing") if r["body"].get("outcome") == "waited"]
    problems = []
    if not posted:
        problems.append(f"the log records no post of {w.node_name}")
    elif not any(marker in json.dumps(p) or marker.encode() in w.api.artifact(p.get("message"))
                 for p in posted if isinstance(p.get("message"), str) and len(p.get("message")) == 64) \
            and not any(marker in json.dumps(p) for p in posted):
        problems.append(f"no post recorded holds the text of the call, {marker}: {posted}")
    if not waited:
        problems.append(f"the log records no {ag.WAIT} closed as waited")
    problems_or_none(problems, "the calls drome made")


@then('no marker file was written')
def no_marker(context):
    w = context.world
    written = [r.get("n") for r in cc.print_runs(w) if fake_claude.marker_path(cc.folder(w), r.get("n")).exists()]
    assert not written, f"the fake claude runs {written} wrote their marker file: drome did not stop them"


# --- FS-538 to FS-541: failures, the version, spend, a cut-off claude


@then('the attempt of "{n:Name}" is classed "{cls:Name}", with source "{src:Name}"')
def attempt_classed(context, n, cls, src):
    w = context.world
    log = w.log()
    a = the_attempt(log, n, cls)
    ended = log.kind("attempt-ended", attempt=a)
    assert ended, f"the attempt {a} of {n} has not ended"
    b = ended[-1]["body"]
    assert (b.get("outcome"), b.get("class"), b.get("classSource")) == ("failed", cls, src), (
        f"the attempt {a} of {n} ended {b.get('outcome')!r}, class {b.get('class')!r}, source "
        f"{b.get('classSource')!r}; not failed, {cls!r}, {src!r}: {b}")


@then('"{n:Name}" is recorded "failed" with class "{cls:Name}", naming "{v1}" and "{v2}", and the fake '
      'Anthropic API received no request')
def failed_naming_versions(context, n, cls, v1, v2):
    w = context.world
    of_node(w, n)
    log = w.log()
    problems = []
    records = log.kind("node", node=n)
    last = records[-1]["body"] if records else {}
    info = ((w.job() or {}).get("nodes") or {}).get(n) or {}
    for what, got in (("its last node record", last), ("view(show='state')", info)):
        if (got.get("state"), got.get("outcome")) != ("failed", "failed"):
            problems.append(f"{what} gives {n} the state {got.get('state')!r} and the outcome "
                            f"{got.get('outcome')!r}, not failed")
    ended = [r["body"] for r in log.kind("attempt-ended") if r["body"].get("outcome") == "failed"]
    if not ended:
        problems.append(f"no attempt of {n} ended failed")
    else:
        b = ended[-1]
        if b.get("class") != cls:
            problems.append(f"its attempt is classed {b.get('class')!r}, not {cls!r}")
        # The reason is written text (OQ-22, FS-387): in the text record `text` names, read as
        # every step reads one (support/records.py, written).
        reason = written(w.api, {"kind": "attempt-ended", "body": b}).get("reason")
        missing = [v for v in (v1, v2) if v not in json.dumps(reason)]
        if missing:
            problems.append(f"its reason, {reason!r}, does not name {missing}")
    got = cc.messages_received(w)
    if got:
        problems.append(f"the fake Anthropic API received {len(got)} requests")
    problems_or_none(problems, f"{n} on a Model of another Claude Code version")


def first_settlement(w, n):
    log = w.log()
    calls = cc.step_calls(w, n, log)
    assert calls, f"the log records no step call of {n}"
    s = log.settlements(calls[0])
    assert s, f"the first step call of {n}, {calls[0]}, is not settled"
    return calls[0], s[-1]["body"]


@then('the spend of the first call of "{n:Name}" records {i:d} input and {o:d} output tokens, priced '
      '{usd:g} US dollars')
def spend_of_first_call(context, n, i, o, usd):
    w = context.world
    call, b = first_settlement(w, n)
    got = (b.get("tokensIn"), b.get("tokensOut"), b.get("costUsd"))
    ok = got[0] == i and got[1] == o and isinstance(got[2], (int, float)) and abs(got[2] - usd) < 1e-9
    assert ok, f"the settlement of {call} records {got} (tokensIn, tokensOut, costUsd), not {(i, o, usd)}: {b}"


@then('the first call of "{n:Name}" records {c:g} as the cost claude reported')
def claude_cost(context, n, c):
    w = context.world
    call, b = first_settlement(w, n)
    got = b.get("claudeCostUsd")
    assert isinstance(got, (int, float)) and abs(got - c) < 1e-12, (
        f"the settlement of {call} records claudeCostUsd {got!r}, not {c}: {b}")


@then('the response of "{n:Name}"\'s attempt is recorded as an error holding "{text}"')
def response_error_holding(context, n, text):
    w = context.world
    log = w.log()
    calls = cc.step_calls(w, n, log)
    assert calls, f"the log records no step call of {n}"
    responses = log.responses(calls[-1])
    assert responses, f"the log records no response of {calls[-1]}"
    b = responses[-1]["body"]
    data = w.api.artifact(b["content"])
    assert b.get("error") is True and text.encode() in data, (
        f"the response of {calls[-1]} is recorded with error {b.get('error')!r}, holding {data[:400]!r}; "
        f"not an error holding {text!r}")


def running(pid, folder):
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8") as f:
            if f.read().rsplit(")", 1)[-1].split()[0] == "Z":
                return False
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return str(folder).encode() in f.read()
    except OSError:
        return False


@then('no fake claude is running')
def none_running(context):
    w = context.world
    cc.need_runs(w)
    alive = [(r.get("n"), r.get("pid")) for r in cc.runs(w) if running(r.get("pid"), cc.state(w)["bin"])]
    assert not alive, f"fake claude runs still running: (run, pid) {alive}"


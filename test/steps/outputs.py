# SPDX-License-Identifier: Apache-2.0
"""A node's several outputs, and a node that amends its last output (BEHAVIOUR-SPECS.md, 2.6 and 2.7;
ARCHITECTURE.md, "drome's API, from area 2.6" and "from area 2.7"): named outputs beside the final
answer, published with drome_publish or drome-output, required, judged apart and published together,
read by name; and an amending agent's next attempt reading its last outputs.

How the scenarios are set up is support/outputs.py's docstring.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import cascade as cs  # noqa: E402
from support import context as ctx  # noqa: E402
from support import contracts as ct  # noqa: E402
from support import outputs as op  # noqa: E402
from support import programs  # noqa: E402
from support import tool_defs as td  # noqa: E402
from support import types  # noqa: E402,F401
from support.records import sha256, written  # noqa: E402


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


def complains_later(context, name):
    """Whether a later step of the scenario has `name` complain (support/outputs.py)."""
    return any(f'"{name}" complains' in s.name for s in context.scenario.steps)


def flag(text):
    if text not in ("true", "false"):
        raise AssertionError(f"amend is true or false, not {text!r}")
    return text == "true"


# --- BS-640: what admission refuses of a declaration


def submit_declaring(w, name, outs, sandbox_tool=False):
    """j1's one node `name`, an agent on tm, declaring `outs` [(output, file or None)], submitted."""
    op.require(w, op.OUTPUTS)
    op.agent(w, name, sandbox_tool=sandbox_tool)
    for o, f in outs:
        op.declare_output(w, name, o, file=f)
    op.submitted(w)


@when('a job is submitted whose node "{name:Name}" declares the outputs "{a:Name}" and "{b:Name}"')
def submitted_repeating(context, name, a, b):
    submit_declaring(context.world, name, [(a, None), (b, None)])


@when('a job is submitted whose node "{name:Name}" declares an output named "{o:Name}"')
def submitted_named(context, name, o):
    submit_declaring(context.world, name, [(o, None)])


@when('a job is submitted whose node "{name:Name}" is an agent granted no sandbox Tool, declaring "{o:Name}" with '
      'a file')
def submitted_file_without_sandbox(context, name, o):
    submit_declaring(context.world, name, [(o, f"out/{o}.txt")])


@when('a job is submitted whose node "{name:Name}" is an agent granted the sandbox Tool, declaring "{o:Name}" with '
      'no file')
def submitted_sandbox_without_file(context, name, o):
    submit_declaring(context.world, name, [(o, None)], sandbox_tool=True)


@when('a job is submitted whose node "{name:Name}" is an agent granted the sandbox Tool, declaring "{o:Name}" at '
      '"{f:Name}"')
def submitted_sandbox_at(context, name, o, f):
    submit_declaring(context.world, name, [(o, f)], sandbox_tool=True)


@then('it is rejected "{code:Name}", naming "{a:Name}" and "{b:Name}"')
def rejected_naming_two(context, code, a, b):
    o = op.answer_of(context.world)
    no_problems(f"drome answered the job {json.dumps(o)[:800]}", op.refusal_problems(o, code, [a, b]))


@then('it is rejected "{code:Name}", naming "{name:Name}"')
def rejected_naming(context, code, name):
    o = op.answer_of(context.world)
    no_problems(f"drome answered the job {json.dumps(o)[:800]}", op.refusal_problems(o, code, [name]))


@then('it is rejected before any attempt, naming "{name:Name}"')
def rejected_before_naming(context, name):
    o = op.answer_of(context.world)
    no_problems(f"drome answered the job {json.dumps(o)[:800]}", op.refusal_problems(o, None, [name]))


@then('it is rejected before any attempt, naming that output')
def rejected_before_that_output(context):
    w = context.world
    name = op.state(w).get("that output")
    if not name:
        raise AssertionError("no step declared an output for this one to name")
    o = op.answer_of(w)
    no_problems(f"drome answered the job {json.dumps(o)[:800]}", op.refusal_problems(o, None, [name]))


# --- agents declaring outputs, and their consumers


@given('"{name:Name}" is an agent node on the test model granted the sandbox Tool, declaring "{a:Name}" at '
       '"{fa:Name}" and "{b:Name}" at "{fb:Name}"')
def agent_with_two_files(context, name, a, fa, b, fb):
    w = context.world
    op.require(w, op.OUTPUTS)
    op.agent(w, name, sandbox_tool=True, outputs=[a, b], files={a: fa, b: fb})


@given('"{name:Name}" is an agent node on the test model declaring no outputs')
def agent_without_outputs(context, name):
    w = context.world
    op.require(w, op.OUTPUTS)
    op.agent(w, name)


@given('"{name:Name}" is an agent node on the test model granted no sandbox Tool, declaring "{o:Name}"')
def agent_without_sandbox(context, name, o):
    w = context.world
    op.require(w, op.OUTPUTS)
    op.agent(w, name, outputs=[o])


@given('"{name:Name}" is an agent node on the test model granted the sandbox Tool, declaring "{a:Name}" and '
       '"{b:Name}", and declaring seeFailure')
def agent_seeing_failure(context, name, a, b):
    w = context.world
    op.require(w, op.OUTPUTS)
    op.agent(w, name, sandbox_tool=True, outputs=[a, b])
    op.recovery(w, name, seeFailure=True)


@given('"{name:Name}" is an agent node on the test model granted the sandbox Tool, declaring seeFailure, "{a:Name}" '
       'checked by a Check passing only on "{ma:Name}", and "{b:Name}" checked by a Check failing on "{mb:Name}" and '
       'writing "{md:Name}"')
def agent_with_checked_outputs(context, name, a, ma, b, mb, md):
    """chk-<a> passes an output holding ma's value, and fails any other; chk-<b> fails one holding
    mb's, writing md's, and passes any other."""
    w = context.world
    op.require(w, op.OUTPUTS)
    op.agent(w, name, sandbox_tool=True)
    ok, bad, said = (programs.q(w.marker(m)) for m in (ma, mb, md))
    cs.set_check(w, f"chk-{a}", f"if grep -qF {ok} {cs.OUTPUT}; then echo 'it holds {ma}'; exit 0; fi; "
                                f"echo 'it does not hold {ma}'; exit 1", measured=False)
    cs.set_check(w, f"chk-{b}", f"if grep -qF {bad} {cs.OUTPUT}; then printf '%s' {said}; exit 1; fi; "
                                f"echo 'it does not hold {mb}'; exit 0", measured=False)
    op.declare_output(w, name, a, file=f"out/{a}.jsonl", checks=[f"chk-{a}"])
    op.declare_output(w, name, b, file=f"out/{b}.jsonl", checks=[f"chk-{b}"])
    op.recovery(w, name, seeFailure=True)


@given('"{name:Name}" reads the output "{o:Name}" of "{producer:Name}"')
def reads_output(context, name, o, producer):
    w = context.world
    op.reads(w, name, producer, o)
    op.consumer(w, name, complains=complains_later(context, name))


@given('"{a:Name}" reads the output "{oa:Name}" of "{pa:Name}" and "{b:Name}" reads the output "{ob:Name}" of '
       '"{pb:Name}"')
def two_read_outputs(context, a, oa, pa, b, ob, pb):
    w = context.world
    for name, o, producer in ((a, oa, pa), (b, ob, pb)):
        op.reads(w, name, producer, o)
        op.consumer(w, name, complains=complains_later(context, name))


@given('"{name:Name}" reads the output "{o:Name}" of "{producer:Name}" and the final answer of "{same:Name}"')
def reads_output_and_answer(context, name, o, producer, same):
    the("producer", same, producer)
    w = context.world
    op.reads(w, name, producer, o)
    op.reads(w, name, producer)
    op.consumer(w, name, complains=complains_later(context, name))


@given('"{name:Name}" reads the final answer of "{producer:Name}"')
def reads_answer(context, name, producer):
    w = context.world
    op.reads(w, name, producer)
    op.consumer(w, name, complains=complains_later(context, name))


# --- what the test model does


def mid_attempt(w, name, steps):
    """Steps within an attempt: added, the job applied, and their last result back."""
    op.extend(w, name, steps)
    op.start(w)
    op.at_wait(w, name)


def to_the_end(w, name, areas=(op.OUTPUTS,)):
    """The attempt that gives the latest final answer of `name`'s script has ended."""
    op.start(w, *areas)
    return op.attempts_ended(w, name, op.agent_of(w, name)["finals"])


def next_attempt(w, name, k):
    a = op.agent_of(w, name)
    if a["finals"] + 1 != k:
        raise AssertionError(f"the scenario has scripted {a['finals']} attempts of {name}, so the next is not "
                             f"attempt {k}")


def publishes(w, name, k, contents, areas=(op.OUTPUTS,)):
    """The k-th attempt of `name` puts each of `contents` {output: text} where its output is published
    from — one call writing each file, with a sandbox — publishes each, and answers; it has ended."""
    next_attempt(w, name, k)
    a = op.agent_of(w, name)
    steps = []
    if a["sandbox"]:
        script = "; ".join(op.write_file(op.file_of(w, name, o), text) for o, text in contents.items())
        steps.append(op.call(w, name, op.SBX, {"script": script}))
        steps += [op.publish(w, name, o) for o in contents]
    else:
        steps += [op.publish(w, name, o, text) for o, text in contents.items()]
    steps.append(op.answer(f"output of {name}, attempt {k}"))
    op.state(w).setdefault("contents", {})[name] = dict(contents)
    op.extend(w, name, steps)
    to_the_end(w, name, areas)


def answers(w, name, k, text):
    next_attempt(w, name, k)
    op.extend(w, name, [op.answer(text)])
    to_the_end(w, name, (op.AMEND,))


@when('the test model calls "{tool:Name}" with the name "{x:Name}" on "{name:Name}"')
def model_publishes_undeclared(context, tool, x, name):
    the("tool", tool, op.PUBLISH)
    w = context.world
    step = op.publish(w, name, x)
    op.state(w)["that call"] = step["call"]["id"]
    op.extend(w, name, [step], hold=False)
    op.start(w)
    op.ended(w, [w.node_name, *w.extra_nodes])


@when('"{name:Name}" publishes "{o:Name}" with the content "{m:Name}" and gives its final answer')
def publishes_content(context, name, o, m):
    w = context.world
    op.extend(w, name, [op.publish(w, name, o, w.marker(m)), op.answer(f"output of {name}")])
    to_the_end(w, name)


@when('the sandbox Tool writes "{path:Name}" holding "{m:Name}" and "{name:Name}" publishes "{o:Name}"')
def writes_and_publishes(context, path, m, name, o):
    w = context.world
    mid_attempt(w, name, [op.sandbox_write(w, name, path, w.marker(m)), op.publish(w, name, o)])


@when('the sandbox Tool rewrites "{path:Name}" holding "{m:Name}" and "{name:Name}" publishes "{o:Name}"')
def rewrites_and_publishes(context, path, m, name, o):
    w = context.world
    mid_attempt(w, name, [op.sandbox_write(w, name, path, w.marker(m)), op.publish(w, name, o)])


@when('"{name:Name}" publishes "{o:Name}"')
def publishes_now(context, name, o):
    w = context.world
    step = op.publish(w, name, o)
    op.state(w)["that call"] = step["call"]["id"]
    mid_attempt(w, name, [step])


@when('the sandbox Tool writes "{path:Name}" and "{name:Name}" publishes "{o:Name}" and gives its final answer')
def writes_publishes_answers(context, path, name, o):
    w = context.world
    op.extend(w, name, [op.sandbox_write(w, name, path, w.marker(f"W-{name}-{o}")), op.publish(w, name, o),
                        op.answer(f"output of {name}")])
    to_the_end(w, name)


@when('the {k:Ordinal} attempt of "{name:Name}" publishes only "{o:Name}" and gives its final answer')
def publishes_only(context, k, name, o):
    w = context.world
    publishes(w, name, k, {o: w.marker(f"P-{name}-{o}-{k}")})


@when('the {k:Ordinal} attempt of "{name:Name}" publishes both and gives its final answer')
def publishes_both(context, k, name):
    w = context.world
    outs = op.outputs_of_spec(w, name)
    the(f"number of outputs {name} declares", len(outs), 2)
    publishes(w, name, k, {o: w.marker(f"P-{name}-{o}-{k}") for o in outs})


@when('the {k:Ordinal} attempt of "{name:Name}" publishes "{a:Name}" holding "{ma:Name}" and "{b:Name}" holding '
      '"{mb:Name}" and gives its final answer')
def publishes_two_holding(context, k, name, a, ma, b, mb):
    w = context.world
    publishes(w, name, k, {a: w.marker(ma), b: w.marker(mb)})


@when('the {k:Ordinal} attempt of "{name:Name}" publishes "{a:Name}" and "{b:Name}" each holding "{m:Name}" and '
      'gives its final answer')
def publishes_two_same(context, k, name, a, b, m):
    w = context.world
    publishes(w, name, k, {a: w.marker(m), b: w.marker(m)})


@when('the {k:Ordinal} attempt of "{name:Name}" publishes "{o:Name}" holding {kib:d} KiB ending in "{m:Name}" and '
      'answers "{ma:Name}"')
def publishes_large_and_answers(context, k, name, o, kib, m, ma):
    w = context.world
    next_attempt(w, name, k)
    end = w.marker(m)
    content = ctx.filler(f"{name} {o} ", kib * 1024 - len(end)) + end
    op.extend(w, name, [op.publish(w, name, o, content), op.answer(w.marker(ma))])
    to_the_end(w, name, (op.OUTPUTS, op.AMEND))
    op.published(w, name, o)


@when('the {k:Ordinal} attempt of "{name:Name}" publishes "{o:Name}" holding "{m:Name}" and "{n:Name}" complains')
def publishes_then_complained(context, k, name, o, m, n):
    w = context.world
    publishes(w, name, k, {o: w.marker(m)}, (op.OUTPUTS, op.AMEND))
    op.complains(w, n)


@when('the {k:Ordinal} attempt of "{name:Name}" answers "{m:Name}" and "{n:Name}" complains')
def answers_then_complained(context, k, name, m, n):
    w = context.world
    answers(w, name, k, w.marker(m))
    op.complains(w, n)


@when('the {k:Ordinal} attempt of "{name:Name}" answers "{m:Name}"')
def answers_marker(context, k, name, m):
    w = context.world
    answers(w, name, k, w.marker(m))


@when('"{who:Name}" answers the question of "{node:Name}"')
def answers_question_of(context, who, node):
    """BS-654: the question `node`'s contract failure raised, where the complaining consumer's is open too."""
    op.answers_question(context.world, who, node)


@when('"{name:Name}" complains')
def complains(context, name):
    w = context.world
    op.require(w, op.AMEND)
    op.complains(w, name)


@when('the first call of the {k:Ordinal} attempt of "{name:Name}" runs "{command:Name}"')
def first_call_runs(context, k, name, command):
    w = context.world
    op.require(w, op.OUTPUTS, op.AMEND)
    held = op.at_wait(w, name)
    known = op.attempts(w, name)
    got = op.attempt_of(w, held, name, known)
    if len(known) < k or got != known[k - 1]:
        raise AssertionError(f"the request of {name} waiting for its next call is of the attempt {got}, not of its "
                             f"attempt {k}, of {known}")
    step = op.call(w, name, op.SBX, {"script": command})
    op.state(w)["that call"] = step["call"]["id"]
    mid_attempt(w, name, [step])


# --- what is offered, and what a call was answered


def publish_problems(f, outs, content):
    params = f.get("parameters") or {}
    props = params.get("properties") or {}
    enum = (props.get("name") or {}).get("enum")
    out = []
    if sorted(enum or []) != sorted(outs):
        out.append(f"its name lists {enum}, not {outs}")
    want = {"name", "content"} if content else {"name"}
    if set(props) != want:
        out.append(f"it takes {sorted(props)}, not {sorted(want)}")
    if not want <= set(params.get("required") or []):
        out.append(f"it requires {params.get('required')}, not {sorted(want)}")
    return out


def offers_publish(w, name, outs, content):
    entries = op.requests(w, name)
    if not entries:
        raise AssertionError(f"{op.MODEL} received no request of {name}")
    no_problems(f"the requests of {name}", td.offers_problems(entries, op.PUBLISH,
                                                               lambda f: publish_problems(f, outs, content)))


@then('every request of "{name:Name}" offers "{tool:Name}" listing "{a:Name}" and "{b:Name}", taking a name')
def offers_listing_two(context, name, tool, a, b):
    the("tool", tool, op.PUBLISH)
    offers_publish(context.world, name, [a, b], content=False)


@then('every request of "{name:Name}" offers "{tool:Name}" listing "{o:Name}", taking a name and content')
def offers_listing_content(context, name, tool, o):
    the("tool", tool, op.PUBLISH)
    offers_publish(context.world, name, [o], content=True)


@then('no request of "{name:Name}" offers "{tool:Name}"')
def offers_none(context, name, tool):
    w = context.world
    entries = op.requests(w, name)
    if not entries:
        raise AssertionError(f"{op.MODEL} received no request of {name}")
    bad = [e.get("n") for e in entries if td.offered(e, tool) is not None]
    assert not bad, f"the requests {bad} of {name} offer {tool}"


@then('the call on "{name:Name}" is refused "{code:Name}"')
def call_refused(context, name, code):
    w = context.world
    cid = op.state(w).get("that call")
    text = op.result_of(w, name, cid)
    assert code in text, f"the model was answered {text[:400]!r} for {name}'s call, which does not name {code}"


@then('that call is refused "{code:Name}", naming "{path:Name}"')
def that_call_refused(context, code, path):
    w = context.world
    cid = op.state(w).get("that call")
    name = op.state(w)["calls"][cid]["node"]
    text = op.result_of(w, name, cid)
    problems = [f"it does not name {x}" for x in (code, path) if x not in text]
    no_problems(f"the model was answered {text[:400]!r} for {name}'s call", problems)


@then('that call\'s result holds "{m:Name}"')
def that_call_holds(context, m):
    w = context.world
    cid = op.state(w).get("that call")
    name = op.state(w)["calls"][cid]["node"]
    text = op.result_of(w, name, cid)
    assert w.marker(m) in text, f"the model was answered {text[:400]!r} for {name}'s call, which does not hold {m}"


@then('every request of "{name:Name}" offers "{tool:Name}" with a paragraph naming "{first:Name}", and after it '
      '"{a:Name}" and "{b:Name}"')
def offers_paragraph_after(context, name, tool, first, a, b):
    the("paragraph's words", (first, a, b), ("drome-input", op.PUBLISH, "file"))
    w = context.world
    the("node", name, w.node_name)

    def check(f):
        d = f.get("description") or ""
        i = d.find(first)
        if i < 0:
            return [f"its description does not name {first}: {d!r}"]
        rest = d[i + len(first):]
        return [f"its description after {first} does not name {x}: {rest!r}" for x in (a, b) if x not in rest]
    no_problems(f"the requests of {name}", td.offers_problems(td.requests(w), tool, check))


# --- what a consumer reads


def producer_of(w, name, o):
    for e in op.state(w)["reads"].get(name) or []:
        if e.get("output") == o:
            return e["from"]
    raise AssertionError(f"{name} reads no output {o}")


@then('the output "{o:Name}" that "{name:Name}" reads is exactly "{m:Name}"')
def reads_exactly(context, o, name, m):
    w = context.world
    digest, data = op.read_output(w, name, producer_of(w, name, o), o)
    want = w.marker(m).encode()
    assert data == want, f"{name} read {digest}, {data[:200]!r}, not exactly {want!r}"


@then('the output "{o:Name}" that "{name:Name}" reads holds "{m:Name}" and not "{other:Name}"')
def reads_holding(context, o, name, m, other):
    w = context.world
    digest, data = op.read_output(w, name, producer_of(w, name, o), o)
    problems = []
    if w.marker(m).encode() not in data:
        problems.append(f"it does not hold {m}")
    if w.marker(other).encode() in data:
        problems.append(f"it holds {other}")
    no_problems(f"{name} read {digest}, {data[:200]!r}", problems)


def every_request(w, name, holds, lacks):
    entries = op.requests(w, name)
    if not entries:
        raise AssertionError(f"{op.MODEL} received no request of {name}")
    problems = []
    for e in entries:
        raw = ctx.raw(e)
        problems += [f"request {e.get('n')} does not hold {m}" for m in holds if w.marker(m).encode() not in raw]
        problems += [f"request {e.get('n')} holds {m}" for m in lacks if w.marker(m).encode() in raw]
    no_problems(f"the requests of {name}", problems)


@then('every request of "{name:Name}" holds "{m:Name}" and not "{other:Name}"')
def every_request_holds(context, name, m, other):
    every_request(context.world, name, [m], [other])


@then('every request of "{name:Name}" holds "{a:Name}" and "{b:Name}" and not "{other:Name}"')
def every_request_holds_two(context, name, a, b, other):
    every_request(context.world, name, [a, b], [other])


# --- programs


@given('"{name:Name}" is a program node declaring "{o:Name}", whose command writes "{file:Name}" holding "{m:Name}", '
       'runs "{c1:Name}" and "{c2:Name}", and hands over its final answer')
def program_running_output(context, name, o, file, m, c1, c2):
    """Each command is run as written and reported through REPORTER: its exit status and what it
    wrote (support/outputs.py)."""
    w = context.world
    op.require(w, op.OUTPUTS)
    the("first command", c1, f"drome-output {o} {file}")
    if c2.split()[:1] != ["drome-output"] or c2.split()[2:] != [file]:
        raise AssertionError(f"the second command, {c2!r}, is not drome-output of another name and {file}")
    op.declare_output(w, name, o)
    runs = []
    for c in (c1, c2):
        out = c.split()[1]
        runs.append(f'r=$({c} 2>&1); s=$?; r=$(printf \'%s\' "$r" | tr -d \'\\n"\\\\\'); '
                    + programs.report("drome-output", name, name=programs.q(out), status='"$s"', said='"$r"'))
    script = "; ".join([op.in_tmp(), op.write_file(file, w.marker(m)), *runs,
                        op.hand_over(f"output of {name} {programs.nonce()}")])
    op.program(w, name, script)


@then('"{command:Name}" exited {n:d}, naming "{out:Name}"')
def command_exited(context, command, n, out):
    w = context.world
    name = command.split()[1] if len(command.split()) > 1 else None
    the("output the command names", name, out)
    got = [r for r in w.reports("drome-output") if r.get("name") == name]
    if not got:
        raise AssertionError(f"no program reported running {command!r}: {w.reports('drome-output')}")
    r = got[-1]
    problems = []
    if str(r.get("status")) != str(n):
        problems.append(f"it exited {r.get('status')}, not {n}")
    if out not in str(r.get("said")):
        problems.append(f"what it wrote does not name {out}")
    no_problems(f"{command!r} reported {r}", problems)


@given('"{name:Name}" is a program node declaring "{a:Name}" holding "{ma:Name}" and "{b:Name}" holding "{mb:Name}", '
       'whose final answer holds "{mans:Name}"')
def program_with_two(context, name, a, ma, b, mb, mans):
    w = context.world
    op.require(w, op.OUTPUTS)
    op.node(w, name)
    op.declare_output(w, name, a)
    op.declare_output(w, name, b)
    op.program(w, name, op.program_with_outputs({a: w.marker(ma), b: w.marker(mb)}, w.marker(mans)))


@given('"{name:Name}" is a program node declaring "{o:Name}"')
def program_with_one(context, name, o):
    w = context.world
    op.require(w, op.OUTPUTS)
    op.node(w, name)
    op.declare_output(w, name, o)
    op.program(w, name, op.program_with_outputs({o: w.marker(f"O-{name}-{o}")}, f"output of {name} {programs.nonce()}"),
               kind="derivation")


@when('a job is submitted whose "{name:Name}" reads the output "{o:Name}" of "{producer:Name}"')
def second_job_reading(context, name, o, producer):
    w = context.world
    op.require(w, op.OUTPUTS)
    nodes = [(producer, json.loads(json.dumps(w.node_spec(producer)))), (name, json.loads(json.dumps(w.node_spec(name))))]
    op.second_job(w, "j2", nodes, {name: [{"from": producer, "output": o}]})


# --- labels


@given('"{name:Name}" is a program node reading an internal artifact, declaring "{a:Name}" with no labels and '
       '"{b:Name}" with the use restriction "{use:Name}"')
def program_reading_internal(context, name, a, b, use):
    w = context.world
    op.require(w, op.OUTPUTS)
    op.node(w, name)
    digest = op.internal_item(w)
    w.dataset_inputs[name] = [op.INTERNAL_DS]
    op.declare_output(w, name, a)
    op.declare_output(w, name, b, labels={"use": [use]})
    op.program(w, name, op.program_with_outputs({a: w.marker(f"L-{name}-{a}"), b: w.marker(f"L-{name}-{b}")},
                                                f"output of {name} {programs.nonce()}",
                                                before=programs.read_inputs([digest])))


@then('the output "{o:Name}" of "{name:Name}" is internal with no use restriction')
def output_internal(context, o, name):
    w = context.world
    got = op.labels_of(w, name, o)
    no_problems(f"the output {o} of {name} has the labels {got}", op.labels_problems(got, "internal", []))


@then('the output "{o:Name}" of "{name:Name}" is internal and "{use:Name}"')
def output_internal_and(context, o, name, use):
    w = context.world
    got = op.labels_of(w, name, o)
    no_problems(f"the output {o} of {name} has the labels {got}", op.labels_problems(got, "internal", [use]))


@when('a job is submitted whose "{name:Name}" reads an internal artifact and declares an output labelled public')
def second_job_public(context, name):
    w = context.world
    op.require(w, op.OUTPUTS)
    digest = op.internal_item(w)
    out = "public-summary"
    op.state(w)["that output"] = out
    spec = {"program": {"image": w.program_image(),
                        "script": op.program_with_outputs({out: f"public {programs.nonce()}"}, "public",
                                                          before=programs.read_inputs([digest]))},
            "tools": [], "outputs": [{"name": out, "labels": {"confidentiality": {"level": "public"}}}]}
    op.second_job(w, "j2", [(name, spec)], {name: [{"dataset": op.INTERNAL_DS}]})


# --- supersession


@given('"{name:Name}" is a deterministic program node publishing "{a:Name}" from its input "{x:Name}" and "{b:Name}" '
       'from its input "{y:Name}"')
def deterministic_two(context, name, a, x, b, y):
    """`name` writes what it reads of x as `a` and of y as `b`, with drome-input, and hands over the
    same final answer at every attempt; x and y are programs whose output the test chooses."""
    w = context.world
    op.require(w, op.OUTPUTS)
    op.node(w, name)
    for src in (x, y):
        op.chooser(w, src)
    w.inputs[name] = [x, y]
    w.deterministic.add(name)
    op.declare_output(w, name, a)
    op.declare_output(w, name, b)
    script = "; ".join([op.in_tmp(), f"drome-input read {programs.q(x)} > {a}.out",
                        f"drome-input read {programs.q(y)} > {b}.out",
                        f"drome-output {programs.q(a)} {a}.out", f"drome-output {programs.q(b)} {b}.out",
                        op.hand_over(f"output of {name} {programs.nonce()}")])
    op.program(w, name, script)


@when('the job has run and "{src:Name}" is superseded by a different artifact')
def superseded(context, src):
    w = context.world
    op.start(w)
    consumers = list(op.state(w)["reads"])
    op.ended(w, [n for n in [w.node_name, *w.extra_nodes]])
    before = {n: len(op.attempts(w, n)) for n in consumers}
    op.rederive(w, src)
    # What follows is drome's to do; the Then steps say what should have happened.
    try:
        w.wait_for("a consumer re-derived", lambda: any(len(op.attempts(w, n)) > before[n] for n in consumers), op.WAIT)
        op.ended(w, [w.node_name, *w.extra_nodes])
    except AssertionError:
        pass
    op.quiet(w)


@then('"{name:Name}" is recorded stale and re-derived')
def stale_and_rederived(context, name):
    w = context.world
    log = w.log()
    stale = [r["body"] for r in log.kind("stale", node=name)]
    known = op.attempts(w, name, log)
    problems = []
    if not stale:
        problems.append("it has no stale record")
    if len(known) < 2:
        problems.append(f"it has the attempts {known}, none re-deriving it")
    no_problems(name, problems)


@then('"{name:Name}" is not recorded stale')
def not_stale(context, name):
    w = context.world
    log = w.log()
    stale = [r["body"] for r in log.kind("stale", node=name)]
    state = w.node_info(name).get("state")
    assert not stale and state != "stale", f"{name} has the stale records {stale} and the state {state!r}"


# --- keeping an output beyond the job


@given('"{name:Name}" is an agent effect node on the test model declaring appendsTo "{d:Name}", reading the output '
       '"{o:Name}" of "{producer:Name}"')
def effect_appending(context, name, d, o, producer):
    """It waits at its first request until the step scripts its append. The tests' user is the job's
    approver, and allows any approval drome asks for."""
    w = context.world
    op.require(w, op.OUTPUTS)
    if d not in w.datasets:
        op.ds.declare(w, d, None)
    op.agent(w, name, waits=True, extra={"kind": "effect", "touches": "effect", "appendsTo": d})
    op.reads(w, name, producer, o)
    w.approver = "allow"
    w.approvals_by_me()


@when('"{name:Name}" calls "{tool:Name}" with the reference of "{o:Name}"')
def calls_append(context, name, tool, o):
    the("tool", tool, op.APPEND)
    w = context.world
    op.start(w)
    digest = op.published(w, producer_of(w, name, o), o)
    op.extend(w, name, [op.call(w, name, op.APPEND, {"items": [{"reference": digest}]})], hold=False)
    op.ended(w, [name])


@then('the new item of "{d:Name}" has the digest of "{o:Name}" and its labels include those of "{same:Name}"')
def new_item(context, d, o, same):
    the("output", same, o)
    w = context.world
    producer = next(e["from"] for es in op.state(w)["reads"].values() for e in es if e.get("output") == o)
    digest = op.output_digest(w, producer, o)
    want = op.labels_of(w, producer, o)
    got = w.api.dataset(d) or {}
    versions = [v.get("version") for v in got.get("versions") or []]
    if not versions:
        raise AssertionError(f"dataset({d}) gives no version: {got}")
    items = (w.api.dataset_version(d, versions[-1]) or {}).get("items") or []
    if not items:
        raise AssertionError(f"version {versions[-1]} of {d} holds no item")
    item = items[-1]
    labels = item.get("labels") if isinstance(item.get("labels"), dict) else w.api.labels(item.get("digest"))
    problems = []
    if item.get("digest") != digest:
        problems.append(f"its digest is {item.get('digest')}, not {digest}, that of {o}")
    if not op.at_least(labels, want):
        problems.append(f"its labels {labels} do not include {want}, those of {o}")
    no_problems(f"the new item of {d}, {item}", problems)


@then('"{name:Name}" is recorded a derivation')
def recorded_derivation(context, name):
    w = context.world
    admitted = w.log().kind("admitted")
    if not admitted:
        raise AssertionError(f"the log of {w.job_name} holds no admitted record")
    kinds = {n.get("name"): n.get("kind") for n in admitted[0]["body"].get("nodes") or []}
    assert kinds.get(name) == "derivation", f"{name} was admitted as {kinds.get(name)!r}, not a derivation"


# --- attempts, their failures and their publications


def attempt_k(w, name, k):
    known = op.attempts(w, name)
    if len(known) < k:
        raise AssertionError(f"{name} has the attempts {known}, fewer than {k}")
    return known[k - 1]


@then('the {k:Ordinal} attempt of "{name:Name}" failed "{code:Name}", naming "{o:Name}"')
def attempt_failed(context, k, name, code, o):
    w = context.world
    a = attempt_k(w, name, k)
    records = w.log().kind("attempt-ended", attempt=a)
    failed = [r for r in records if r["body"].get("outcome") == "failed"]
    if not failed:
        raise AssertionError(f"the attempt {a} of {name} has not failed: it ended "
                             f"{[r['body'] for r in records] or 'never'}")
    # the record's reason is behind its text digest (OQ-22's build)
    text = json.dumps([failed[-1]["body"], written(w.api, failed[-1])], ensure_ascii=False)
    problems = [f"it does not name {x}" for x in (code, o) if x not in text]
    no_problems(f"the attempt {a} of {name} ended {text[:600]}", problems)


@then('nothing of the {k:Ordinal} attempt of "{name:Name}" was published')
def nothing_published(context, k, name):
    w = context.world
    a = attempt_k(w, name, k)
    got = [r["body"] for r in ct.publications_of(w.log(), node=name) if r["body"].get("attempt") == a]
    assert not got, f"the attempt {a} of {name} published {got}"


@then('the first request of the {k:Ordinal} attempt of "{name:Name}" names "{o:Name}" in the failure\'s line')
def failure_line_names(context, k, name, o):
    w = context.world
    e = op.first_request(w, name, k)
    found = [t for t in op.message_texts(e) if op.FAILURE in t]
    if not found:
        lines = [t[t.find("drome:"):][:600] for t in op.message_texts(e) if "drome:" in t]
        raise AssertionError(f"request {e.get('n')} of {name} holds no message with {op.FAILURE!r}; drome's "
                             f"lines in it: {lines}")
    assert any(o in t[t.find(op.FAILURE):] for t in found), (
        f"the failure's line of request {e.get('n')} does not name {o}: {found[0][:600]!r}")


@then('the first request of the {k:Ordinal} attempt of "{name:Name}" holds "{m:Name}"')
def first_request_holds(context, k, name, m):
    w = context.world
    e = op.first_request(w, name, k)
    if w.marker(m).encode() not in ctx.raw(e):
        lines = [t[t.find("drome:"):][:600] for t in op.message_texts(e) if "drome:" in t]
        raise AssertionError(f"request {e.get('n')} of {name} does not hold {m}; drome's lines in it: {lines}")


@then('neither output of "{name:Name}" nor its final answer is published')
def nothing_of_node_published(context, name):
    """Once the attempt that published has been judged: the node's next attempt has started, or ten
    seconds have passed."""
    w = context.world
    try:
        op.attempt_started(w, name, 2)
    except AssertionError:
        pass
    pubs = [r["body"] for r in ct.publications_of(w.log(), node=name)]
    outs = op.outputs(w, name)
    problems = []
    if pubs:
        problems.append(f"it has the publications {pubs}")
    if outs:
        problems.append(f"GET /v0/jobs/<job> gives it the outputs {outs}")
    no_problems(name, problems)


@then('"{a:Name}", "{b:Name}" and the final answer of "{name:Name}" are published together')
def published_together(context, a, b, name):
    """Each output holds what the last attempt published, and the publication records of the node
    follow one another in the log, with nothing between them."""
    w = context.world
    op.published(w, name, a)
    op.published(w, name, b)
    log = w.log()
    pubs = ct.publications_of(log, node=name)
    first_attempt = attempt_k(w, name, 1)
    problems = []
    last = op.state(w).get("contents", {}).get(name) or {}
    for o in (a, b):
        if o not in last:
            raise AssertionError(f"no step had {name} publish {o}")
        got = op.output_digest(w, name, o)
        want = sha256(last[o].encode())
        if got != want:
            problems.append(f"{o} is {got}, not {want}, what the last attempt wrote")
    if not op.answer_publications(w, name, log):
        problems.append("its final answer is not published")
    if any(r["body"].get("attempt") == first_attempt for r in pubs):
        problems.append(f"its first attempt, {first_attempt}, published")
    seqs = sorted(r["seq"] for r in pubs)
    between = [r for r in log.records if seqs and seqs[0] < r["seq"] < seqs[-1] and r["seq"] not in seqs]
    if between:
        problems.append(f"the log holds {[r.get('kind') for r in between]} between its publications")
    no_problems(f"{name}'s publications, {[r['body'] for r in pubs]}", problems)


# --- area 2.7: amend


@when('a job is submitted whose "{name:Name}" is a program node declaring amend')
def submitted_program_amending(context, name):
    w = context.world
    op.require(w, op.AMEND)
    op.program(w, name, programs.done())
    op.recovery(w, name, amend=True)
    op.submitted(w)


@when('a job is submitted whose "{name:Name}" is an agent node on the test model declaring amend')
def submitted_agent_amending(context, name):
    w = context.world
    op.require(w, op.AMEND)
    op.agent(w, name)
    op.recovery(w, name, amend=True)
    op.submitted(w)


@given('"{name:Name}" is an agent node on the test model granted no sandbox Tool, declaring the output "{o:Name}" and '
       'amend {value:Word}')
def agent_amending_output(context, name, o, value):
    w = context.world
    op.require(w, op.OUTPUTS, op.AMEND)
    op.agent(w, name, outputs=[o])
    op.recovery(w, name, amend=flag(value))


@given('"{name:Name}" is an agent node on the test model declaring amend, its output checked by a Check failing on '
       '"{m:Name}"')
def agent_amending_checked(context, name, m):
    w = context.world
    op.require(w, op.AMEND)
    op.agent(w, name)
    op.recovery(w, name, amend=True)
    check = "chk-amend"
    cs.set_check(w, check, f"if grep -qF {programs.q(w.marker(m))} {cs.OUTPUT}; then echo 'it holds {m}'; exit 1; fi; "
                           "exit 0", measured=False)
    op.node(w, name)["output"] = {"schema": {}, "checks": [check], "strength": "executable"}


@given('"{name:Name}" is an agent node on the test model declaring amend, reading "{a:Name}" and "{b:Name}"')
def agent_amending_reading(context, name, a, b):
    """`name` answers with a marker of its own; a and b are programs whose output the test chooses."""
    w = context.world
    op.require(w, op.AMEND)
    op.agent(w, name)
    op.recovery(w, name, amend=True)
    for src in (a, b):
        op.chooser(w, src)
    w.inputs[name] = [a, b]
    op.extend(w, name, [op.answer(w.marker(f"A-{name}"))])


@given('"{name:Name}" is an agent node on the test model granted the sandbox Tool, declaring amend and "{o:Name}" at '
       '"{f:Name}"')
def agent_amending_in_sandbox(context, name, o, f):
    w = context.world
    op.require(w, op.OUTPUTS, op.AMEND)
    op.agent(w, name, sandbox_tool=True, outputs=[o], files={o: f})
    op.recovery(w, name, amend=True)


def last_output_problems(e, output, marker):
    """The request `e` holds "drome: your last output <output>, <digest>:" and, after it in its message
    or in the next, `marker`."""
    texts = op.message_texts(e)
    head = f"{op.LAST_OUTPUT} {output}, "
    for i, t in enumerate(texts):
        k = t.find(head)
        if k < 0:
            continue
        after = t[k:] + "".join(texts[i + 1:i + 2])
        return [] if marker in after else [f"what follows its line {t[k:k + 120]!r} does not hold the marker"]
    return [f"no message begins {head!r}"]


@then('the first request of the {k:Ordinal} attempt of "{name:Name}" holds "{ma:Name}" in the line for "{answer:Name}", '
      'and names the digest of "{o:Name}" for drome_read, whose read gives the bytes ending "{m:Name}"')
def first_request_last_outputs(context, k, name, ma, answer, o, m):
    the("final answer's name", answer, "answer")
    w = context.world
    e = op.first_request(w, name, k)
    problems = last_output_problems(e, "answer", w.marker(ma))
    digest = op.output_digest(w, name, o)
    line = f"{op.LAST_OUTPUT} {o} is {digest}; read it with drome_read"
    if not any(line in t for t in op.message_texts(e)):
        problems.append(f"it does not hold {line!r}")
    no_problems(f"request {e.get('n')} of {name}", problems)
    step = op.call(w, name, op.READ, {"reference": digest})
    op.extend(w, name, [step])
    op.at_wait(w, name)
    text = op.result_of(w, name, step["call"]["id"])
    data = w.api.artifact(digest)
    problems = []
    if w.marker(m) not in text:
        problems.append(f"the read gave {text[:300]!r}...{text[-300:]!r}, which does not hold {m}")
    if not data.endswith(w.marker(m).encode()):
        problems.append(f"{digest} does not end with {m}: {data[-200:]!r}")
    no_problems(f"the drome_read of {digest} by {name}", problems)


@then('the first request of the {k:Ordinal} attempt of "{name:Name}" holds no line beginning "{prefix:Name}"')
def first_request_no_line(context, k, name, prefix):
    w = context.world
    e = op.first_request(w, name, k)
    bad = [x for x in op.lines_of(e) if x.startswith(prefix)]
    assert not bad, f"request {e.get('n')} of {name} holds {bad[:3]}"


@then('the first request of the {k:Ordinal} attempt of "{name:Name}" holds "{m:Name}" as its last output')
def first_request_last_output(context, k, name, m):
    w = context.world
    e = op.first_request(w, name, k)
    no_problems(f"request {e.get('n')} of {name}", last_output_problems(e, "answer", w.marker(m)))


@when('the job has run and "{src:Name}" is re-derived with a different output')
def rederived_different(context, src):
    w = context.world
    op.start(w, op.AMEND)
    amending = [n for n, srcs in w.inputs.items() if src in srcs and n in op.state(w)["agents"]]
    if len(amending) != 1:
        raise AssertionError(f"the scenario's agents reading {src} are {amending}, not one")
    name = amending[0]
    for n in [w.node_name, *w.extra_nodes]:
        op.published(w, n)
    old, new = op.rederive(w, src)
    op.state(w)["changed"] = {"node": name, "input": src, "old": old, "new": new, "text": w.choices[src]}
    op.state(w)["that request"] = op.first_request(w, name, 2)


def that_request(w):
    e = op.state(w).get("that request")
    if e is None:
        raise AssertionError("no step found the request this one is about")
    return e


@then('the first request of the new attempt of "{name:Name}" holds its last output')
def new_attempt_holds_last(context, name):
    w = context.world
    the("node", name, (op.state(w).get("changed") or {}).get("node"))
    e = that_request(w)
    no_problems(f"request {e.get('n')} of {name}", last_output_problems(e, "answer", w.marker(f"A-{name}")))


@then('it holds the line "{line:Name}" with the old and new digests of "{src:Name}"')
def holds_changed_line(context, line, src):
    w = context.world
    the("line", line, op.CHANGED.format(src))
    c = op.state(w)["changed"]
    e = that_request(w)
    found = [x for x in op.lines_of(e) if x.startswith(line)]
    if not found:
        raise AssertionError(f"request {e.get('n')} holds no line beginning {line!r}")
    ok = [x for x in found if c["old"] in x and c["new"] in x and x.find(c["old"]) < x.find(c["new"])]
    assert ok, f"no line {found} names {c['old']} and then {c['new']}, the old and new digests of {src}"


@then('it holds no such line for "{src:Name}"')
def holds_no_changed_line(context, src):
    w = context.world
    e = that_request(w)
    bad = [x for x in op.lines_of(e) if x.startswith(op.CHANGED.format(src))]
    assert not bad, f"request {e.get('n')} holds {bad}"


@then('it holds the new output of "{src:Name}"')
def holds_new_output(context, src):
    w = context.world
    c = op.state(w)["changed"]
    the("input", src, c["input"])
    e = that_request(w)
    assert c["text"].encode() in ctx.raw(e), f"request {e.get('n')} does not hold {c['text']!r}, the new output of {src}"

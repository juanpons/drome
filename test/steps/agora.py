# SPDX-License-Identifier: Apache-2.0
"""The agora: a node joins a Conversation of its own project, drome pushes each message posted into
the other members' next requests under the conversation's fixed labels, signed with its poster's
alias, refuses what the conversation cannot carry, and lets a member wait for the next post
(BS-333 to BS-346, BS-398 to BS-403; ARCHITECTURE.md, "drome's API, from area 9.1" and "from area
9.2"). How the steps build and read each is in test/support/agora.py.

- **The Background** registers `c1` in `default`, by the owner. `c2` and `c-p` are registered by
  their steps; `c9` by BS-333's own When, into `other`, a project the owner declares.
- **The jobs.** A node a step names without a job is of `j1`. Every member is an agent on `tm`
  ("For the test session"); the first node named is its job's result.
- **A refused job** must name `n1`, by its name or its path, and its reason's code:
  `conversation-not-found` (BS-333), `agora-not-allowed` (BS-334), `labels-exceed-conversation`
  (BS-339). BS-334's nodes beside `n1` are what the role needs: the work node `w1` whose output a
  check or declassify node reads, and which a fuse fuses, fanned out.
- **"The job holding … runs to completion"** is area 8.1's wording, defined in test/steps/roles.py,
  which runs this area's jobs through support/agora.py once a Conversation is registered.
- **BS-344 and BS-346's member** reads a Dataset private to `p-4711`, and `default`'s project policy
  lists the owner among the readers of `p-4711`, so that the owner may read `c-p` ("For the test
  session"); BS-346's readers are "person-1", a member of `default`, and "person-2", one of `other`.
- **Area 1.7's members** (BS-390, BS-391) are built by these steps too; the agora line their step
  requests end with is read by support/identity.py, and compared with the line the scenario gives.
- **Area 9.2.** "n3 on m1" puts `n3` on the test model `m1`, which the Background registers;
  every other node is on `tm`. "The next request" of a member is the one it sends once let go:
  its second step request, or, after a wait, the one carrying the wait's result. "Signed `[t]`"
  is a line of the push that begins `[t] ` and holds the marker. A wait's time is read from the
  test model (support/agora.py, waits).
- **Area 9.3.** The owner's and the session's joins, leaves and posts are made as
  test/support/joins.py makes them, through the surface the step names, or through the API when
  it names none. A member held before its second request is let go once the owner's act is
  answered; an owner's post wakes a wait from the moment the test asked for it.
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import agora as ag  # noqa: E402
from support import context as ctx  # noqa: E402
from support import identity as idn  # noqa: E402
from support import joins as jn  # noqa: E402
from support import roles as rl  # noqa: E402
from support import types  # noqa: E402,F401
from support.records import name_of  # noqa: E402

JOB = "j1"      # the job of a node whose step names none
NODE = "n1"     # the node a refused job must name, as area 8.1's step reads it (test/steps/roles.py)


def no_problems(problems, what):
    assert not problems, f"{what}: " + "; ".join(problems)


def text(w, marker):
    return f"A message of a behaviour test of drome holding {w.marker(marker)}."


def labels_named(words):
    """The labels a step names: one of LABELS' wordings, or "private to "…"", trusted."""
    if words.startswith('private to "') and words.endswith('"'):
        return ag.private_trusted(words[len('private to "'):-1])
    if words not in ag.LABELS:
        raise AssertionError(f"{words!r} names no labels of this area's steps")
    return ag.LABELS[words]


# --- the Conversations


@given('the Conversation "{c:Name}" is registered in "{p:Name}", labelled internal, no use '
       'restriction, trusted')
def conversation_internal_trusted(context, c, p):
    ag.register(context.world, c, p, ag.LABELS["internal, no use restriction, trusted"])


@given('the Conversation "{c:Name}" is registered in "{p:Name}", labelled internal, research-only, '
       'untrusted')
def conversation_research_untrusted(context, c, p):
    ag.register(context.world, c, p, ag.LABELS["internal, research-only, untrusted"])


@given('the Conversation "{c:Name}" is registered in "{p:Name}", labelled private to "{q:Name}"')
def conversation_private(context, c, p, q):
    ag.register(context.world, c, p, ag.private_to(q))


@given('the Conversation "{c:Name}" is registered in "{p:Name}", labelled private to "{q:Name}", and '
       'holds one message')
def conversation_private_one_message(context, c, p, q):
    """Its message is posted by "n1" of "j1", which has read data private to `q`; "person-1", a
    member of `default`, and "person-2", one of `other`, are declared first, since drome is then
    started again with the owner named."""
    w = context.world
    ag.readers_of_two_projects(w)
    ag.register(w, c, p, ag.private_to(q))
    ag.private_post(w, NODE, c, q, "M-346")


# --- BS-333, BS-334, BS-339: what admission refuses


def submit(w, expect):
    rl.state(w)["expect"] = list(expect)
    ag.ensure_model(w)
    ag.script(w)
    got = ag.submit_one(w, JOB)
    if got.get("outcome") == "admitted":
        ag.ended(w, ag.state(w)["jobs"][JOB]["nodes"])


@when('a job of "{p:Name}" whose node "{n:Name}" joins "{c:Name}" is submitted')
def job_joining(context, p, n, c):
    w = context.world
    if p != ag.DEFAULT or n != NODE:
        raise AssertionError(f"this area's refused job is of {ag.DEFAULT}, its node {NODE}")
    ag.node(w, n, JOB, [c])
    submit(w, ["conversation-not-found"])


@when('a job of "{p:Name}" whose node "{n:Name}" joins "{c:Name}", a Conversation of the project '
      '"{q:Name}" is submitted')
def job_joining_other_project(context, p, n, c, q):
    w = context.world
    if p != ag.DEFAULT or n != NODE:
        raise AssertionError(f"this area's refused job is of {ag.DEFAULT}, its node {NODE}")
    ag.register(w, c, q, ag.LABELS["internal, no use restriction, trusted"])
    ag.node(w, n, JOB, [c])
    submit(w, ["conversation-not-found"])


@when('a job whose node joining "{c:Name}" is a program is submitted')
def program_joining(context, c):
    w = context.world
    ag.node(w, NODE, JOB, [c], program={"image": w.program_image(), "script": "exit 0"})
    submit(w, ["agora-not-allowed"])


@when('a job whose node joining "{c:Name}" is an agent declaring a width of {k:d} is submitted')
def fanned_out_joining(context, c, k):
    w = context.world
    ag.node(w, NODE, JOB, [c], width=k)
    submit(w, ["agora-not-allowed"])


@when('a job whose node joining "{c:Name}" has the graph role "{role:Name}" is submitted')
def graph_role_joining(context, c, role):
    """A check or a declassify node reads the output of the work node "w1"; a fuse fuses "w1",
    fanned out to a width of 3, judged by tm."""
    w = context.world
    if role == "check":
        ag.node(w, NODE, JOB, [c], graphRole="check")
    elif role == "declassify":
        ag.node(w, NODE, JOB, [c], graphRole="declassify",
                declassifyTo={"confidentiality": {"level": "internal"}})
    elif role == "fuse":
        ag.node(w, NODE, JOB, [c], graphRole="fuse",
                fuse={"of": "w1", "mode": "select", "judge": ag.MODEL})
    else:
        raise AssertionError(f"a graph role of this area's steps is check, fuse or declassify, not {role}")
    ag.node(w, "w1", JOB, **({"width": 3} if role == "fuse" else {}))
    if role != "fuse":
        ag.of_node(w, NODE)["reads"] = ["w1"]
    submit(w, ["agora-not-allowed"])


@when('a job whose node "{n:Name}" joins "{c:Name}" and reads a Dataset labelled {labels} is submitted')
def job_reading_dataset(context, n, c, labels):
    w = context.world
    want = labels_named(labels)
    name = ag.dataset(w, ag.dataset_named(want), want)
    ag.node(w, n, JOB, [c])["inputs"].append(name)
    submit(w, ["labels-exceed-conversation"])


# --- BS-335: drome_post is shown only to members


@given('"{a:Name}" joins "{c:Name}" and declares a resolver, and "{b:Name}" joins nothing')
def joins_with_resolver(context, a, c, b):
    w = context.world
    ag.node(w, a, JOB, [c], resolver={"instructions": f"You are the resolver of {a}: answer what "
                                                      "you are asked."})
    ag.node(w, b, JOB)
    ag.state(w)["resolvers"] = [f"resolver of {a}"]


@given('"{a:Name}" raises a question that its resolver answers')
def raises_question(context, a):
    """Its first response is drome_fail, class underspecified, with options; its resolver answers;
    the attempt that answer starts goes on to its final answer."""
    w = context.world
    if "resolver" not in ag.of_node(w, a)["extra"]:
        raise AssertionError(f"{a} declares no resolver")
    ag.of_node(w, a)["steps"] = [ag.fail_question()]


@then('every step request of "{n:Name}" carries the definition of "{tool:Name}"')
def every_step_request_defines(context, n, tool):
    w = context.world
    got = ag.mine(w, n)
    bare = [e["n"] for e in got if not rl.defines(e, tool)]
    assert not bare, (f"the step requests {bare} of {n}, of {[e['n'] for e in got]}, do not carry the "
                      f"definition of {tool}: {sorted(ctx.definitions(got[0]))}")


@then('no request of "{b:Name}" or of the resolver of "{a:Name}" carries the definition of "{tool:Name}"')
def no_request_defines(context, b, a, tool):
    w = context.world
    theirs = ag.mine(w, b, step_only=False)
    resolvers = {r.get("attempt") for r in ag.resolver_attempts(w, a)} - {None}
    by_resolver = ag.requests_by(w, resolvers, step_only=False)
    assert by_resolver, (f"{ag.MODEL} received no request of the resolver of {a}, whose attempts are "
                         f"{sorted(resolvers)}: the question was not answered by it")
    wrong = [e["n"] for e in theirs + by_resolver if rl.defines(e, tool)]
    assert not wrong, (f"the requests {wrong} carry the definition of {tool}: of {b}, "
                       f"{[e['n'] for e in theirs]}; of the resolver of {a}, {[e['n'] for e in by_resolver]}")


# --- BS-336, BS-343: a post reaches every other member's next request


@given('the job "{j:Name}" holds "{a:Name}" and "{b:Name}", each joining "{c:Name}"')
def job_holds_two(context, j, a, b, c):
    w = context.world
    ag.node(w, a, j, [c])
    ag.node(w, b, j, [c])


@given('the job "{j:Name}" holds "{a:Name}", joining "{c:Name}", and "{b:Name}", joining nothing')
def job_holds_member_and_not(context, j, a, c, b):
    w = context.world
    ag.node(w, a, j, [c])
    ag.node(w, b, j)


def held_before_second(w, nodes):
    """Each of `nodes` calls probe-reads at its first step, so that it has a second request, before
    which the seam holds it."""
    ag.ensure_reads(w)
    for n in nodes:
        ag.of_node(w, n)["steps"] = [ag.call(ag.READS, {"q": 1})]
    ag.state(w).setdefault("pending holds", []).extend((n, 2) for n in nodes)


@given('the attempts of "{a:Name}", "{b:Name}" and "{c:Name}" are held before their second request')
def three_held(context, a, b, c):
    held_before_second(context.world, [a, b, c])


@given('"{a:Name}" and "{b:Name}" join "{c:Name}", and the attempt of "{b2:Name}" is held before its '
       'second request')
def two_join_one_held(context, a, b, c, b2):
    w = context.world
    ag.node(w, a, JOB, [c])
    ag.node(w, b, JOB, [c])
    held_before_second(w, [b2])


def post_then_release(w, poster, marker, conversation, body=None):
    """`poster` posts once every held member has sent its first request; each is let go once the
    post is recorded; then until every node has ended. The post holds the marker, or is `body`
    exactly (BS-454)."""
    s = ag.state(w)
    ag.ensure_model(w)
    posted = body if body is not None else text(w, marker)
    ag.of_node(w, poster)["steps"] = [ag.gated(f"post-{poster}", ag.post(conversation, posted))]
    held = [n for n, _ in s.get("pending holds", [])]
    ag.script(w)
    ag.arm_holds(w, s.pop("pending holds", []))
    ag.submit_jobs(w, list(s["jobs"]))
    ag.released_in_turn(w, poster, conversation, held, marker)
    ag.ended(w, ag.all_nodes(w))


@when('"{p:Name}" posts a message holding marker "{m:Name}" to "{c:Name}", and those attempts are released')
def posts_and_those_released(context, p, m, c):
    post_then_release(context.world, p, m, c)


@when('"{p:Name}" posts a message holding marker "{m:Name}" to "{c:Name}", and the attempt of '
      '"{b:Name}" is released')
def posts_and_one_released(context, p, m, c, b):
    w = context.world
    if [n for n, _ in ag.state(w).get("pending holds", [])] != [b]:
        raise AssertionError(f"the attempt of {b} alone was to be held")
    post_then_release(w, p, m, c)


@when('"{p:Name}" posts the message "{body:Name}" to "{c:Name}", and the attempt of "{b:Name}" is released')
def posts_text_and_one_released(context, p, body, c, b):
    """BS-454: the post's text is the step's, as written, its poster's own tag among it."""
    w = context.world
    if [n for n, _ in ag.state(w).get("pending holds", [])] != [b]:
        raise AssertionError(f"the attempt of {b} alone was to be held")
    post_then_release(w, p, None, c, body)


def bare(tag):
    """The tag a step names signed, `[t]`, without its brackets."""
    if not (tag.startswith("[") and tag.endswith("]")):
        raise AssertionError(f"a post is signed [<tag>], not {tag!r}")
    return tag[1:-1]


def next_request(w, n):
    """The request `n` sends once let go: the one carrying its first wait's result when it waited
    (BS-401), else its second step request (BS-336, BS-398, BS-399)."""
    if n in (ag.state(w).get("waits") or {}):
        found = ag.waits(w, n)
        if not found or found[0]["after"] is None:
            raise AssertionError(f"no request of {n} carries the result of its call of {ag.WAIT}: "
                                 f"{[x['call'] for x in found]}")
        return found[0]["after"]
    got = ag.mine(w, n)
    if len(got) < 2:
        raise AssertionError(f"{n} sent {len(got)} step request, and no next one once let go")
    return got[1]


def from_record_problems(w, n, marker, job, poster, attempt, records):
    """What keeps the `pushed` records of `n` from naming the message holding `marker` as from
    `job`, `poster` and its attempt number `attempt`."""
    if not records:
        return [f"the log of {ag.job_name_of(w, n)} holds no pushed record of {n}"]
    found = ag.pushed_holding(w, records, marker)
    if not found:
        return [f"no message the pushed records of {n} list holds marker {marker}: they list "
                f"{[r.get('messages') for r in records]}"]
    return [f"the message holding {marker} pushed to {n}: {p}"
            for p in ag.from_problems(w, found[0], job, poster, attempt)]


@then('the next request of "{a:Name}" and the next request of "{b:Name}" carry marker "{m:Name}", '
      'signed "{t:Name}"')
def next_requests_carry_signed(context, a, b, m, t):
    w = context.world
    problems = []
    for n in (a, b):
        problems += [f"{n}: {p}" for p in ag.signed_problems(w, next_request(w, n), m, bare(t))]
    no_problems(problems, f"the next requests of {a} and {b}")


@then('the pushed records of "{a:Name}" and "{b:Name}" name the message holding "{m:Name}" as from '
      '"{j:Name}", "{p:Name}", attempt {k:d}')
def pushed_records_name(context, a, b, m, j, p, k):
    w = context.world
    problems = []
    for n in (a, b):
        problems += from_record_problems(w, n, m, j, p, k, ag.pushed_records(w, n))
    no_problems(problems, f"the pushed records of {a} and {b}")


@then('no request of "{a:Name}" or of "{b:Name}" carries marker "{m:Name}"')
def no_request_carries(context, a, b, m):
    w = context.world
    wrong = [f"request {e['n']} of {n}" for n in (a, b) for e in ag.mine(w, n, step_only=False)
             if ag.carrying(w, e, m)]
    assert not wrong, f"marker {m} is pushed in {wrong}"


@then('the admission of "{j:Name}" records "{a:Name}" and "{b:Name}" as joining "{c:Name}"')
def admission_records_joining(context, j, a, b, c):
    w = context.world
    problems = []
    nodes = (w.api.view(job=ag.job_id(w, j), show="state") or {}).get("nodes") or {}
    for n in (a, b):
        got = ag.admitted_node(w, j, n).get("agora")
        if got != [c]:
            problems.append(f"the admitted record gives {n} the agora {got!r}, not [{c!r}]")
        in_job = (nodes.get(n) or {}).get("agora")
        if in_job != [c]:
            problems.append(f"view(show='state') gives {n} the agora {in_job!r}, not [{c!r}]")
    no_problems(problems, f"the admission of {j}")


@then('a request "{n:Name}" received carries marker "{m:Name}"')
def a_request_received_carries(context, n, m):
    w = context.world
    got = ag.mine(w, n)
    assert any(ag.carrying(w, e, m) for e in got), (
        f"none of the requests {[e['n'] for e in got]} of {n} pushes marker {m}"
        + next((ag.old_form(e) for e in got if ag.old_form(e)), ""))


@then('a request of "{n:Name}" carries marker "{m:Name}"')
def a_request_of_carries(context, n, m):
    a_request_received_carries(context, n, m)


# --- BS-337: what is new to a request, within the spill limit


@given('"{c:Name}" holds three messages of {size:d} bytes each, holding the markers "{a:Name}", "{b:Name}" '
       'and "{d:Name}" in the order posted')
def holds_three(context, c, size, a, b, d):
    ag.backlog(context.world, c, size, [a, b, d])


@when('the job "{j:Name}", whose node "{n:Name}" joins "{c:Name}", runs to completion')
def job_with_member_runs(context, j, n, c):
    w = context.world
    ag.node(w, n, j, [c])
    ag.run_reader(w, j, n)


@then('the first request of "{n:Name}" carries markers "{a:Name}" and "{b:Name}", and says one earlier '
      'message was left out')
def first_request_carries_two(context, n, a, b):
    w = context.world
    first = ag.mine(w, n)[0]
    problems = [f"it pushes no message holding {x}{ag.old_form(first)}" for x in (a, b)
                if not ag.carrying(w, first, x)]
    left = [m for m in ag.state(w)["markers"].get("backlog", []) if m not in (a, b)]
    problems += [f"it pushes the message holding {x}" for x in left if ag.carrying(w, first, x)]
    earlier = [p["earlier"] for p in ag.pushes(first) if p["earlier"]]
    if len(earlier) != 1 or earlier[0]["count"] != 1:
        problems.append(f"its push says {[e['line'] for e in earlier]} of what was left out, not one "
                        "earlier message")
    no_problems(problems, f"the first request of {n}, request {first['n']}")


@then('the reference it carries resolves to the message holding "{m:Name}", which "{n:Name}" reads with '
      '"{tool:Name}"')
def reference_resolves(context, m, n, tool):
    w = context.world
    read = ag.state(w)["reads"].get(n) or {}
    ref = read.get("reference")
    if not isinstance(ref, str):
        raise AssertionError(f"the first request of {n} carries no reference under earlier: {ref!r}")
    data = w.api.artifact(ref).decode("utf-8", "replace")
    problems = []
    if w.marker(m) not in data:
        problems.append(f"the reference {ref} resolves to {data[:200]!r}, which does not hold {m}")
    got = ag.mine(w, n)
    calls = [(i, c) for i, e in enumerate(got) for c in ag.calls_in(e)
             if name_of(c.get("name")) == tool and (c.get("arguments") or {}).get("reference") == ref]
    if not calls:
        problems.append(f"{n} never called {tool} on {ref}")
    else:
        i, c = calls[0]
        after, result = ag.result_for(got[i + 1:], c.get("id"))
        if after is None:
            problems.append(f"no request of {n} carries the result of its {tool} call {c.get('id')}")
        elif w.marker(m) not in (result or ""):
            problems.append(f"the result of {tool} in request {after['n']} is {str(result)[:200]!r}, "
                            f"which does not hold {m}")
    no_problems(problems, f"the reference the first request of {n} carries")


# --- BS-338: messages carried are pruned as tool results are


@given('"{n:Name}" joins "{c:Name}" and declares a context budget of {k:d} tokens')
def joins_with_budget(context, n, c, k):
    ag.node(context.world, n, JOB, [c], context={"budget": k})


@given('the tool results of "{n:Name}" and the messages posted to "{c:Name}" alternate, each with its own '
       'marker, together several times its budget')
def results_and_messages_alternate(context, n, c):
    """"n1", a member of `c` too, posts one message per round (ag.ROUNDS of them), and `n` calls
    probe-reads once per round; each part ag.PART bytes."""
    w = context.world
    ag.ensure_model(w)
    ag.alternate(w, NODE, n, c)


@when('the job holding "{n:Name}" runs to completion')
def job_holding_one_runs(context, n):
    """A node of area 9.1's own jobs runs with them; a node area 9.1's steps did not set up, such as
    BS-347's, is the scenario's own, and its job runs as World runs one."""
    w = context.world
    if n not in (w.agora.get("nodes") or {}) and n == w.node_name:
        w.node_spec(n)
        w.run()
        return
    ag.of_node(w, n)
    ag.run(w)


@then('the markers leave the requests of "{n:Name}" oldest first, a message\'s as a tool result\'s')
def markers_leave_oldest_first(context, n):
    w = context.world
    no_problems(ag.alternation_problems(w, n), f"the parts in the requests of {n}")


# --- BS-340: a post the conversation cannot carry


@given('"{n:Name}" joins "{c:Name}"')
def joins(context, n, c):
    ag.node(context.world, n, JOB, [c])


def run_one(w, n, steps):
    ag.ensure_model(w)
    ag.of_node(w, n)["steps"] = steps
    ag.run(w)


@when('"{n:Name}" reads a tool result labelled private to "{p:Name}", then posts to "{c:Name}"')
def reads_private_then_posts(context, n, p, c):
    w = context.world
    ag.ensure_private_tool(w, p)
    run_one(w, n, [ag.call(ag.PRIVATE_TOOL, {"q": 1}), ag.post(c, text(w, "M-340"))])


@when('"{n:Name}" posts a message of {size:d} bytes to "{c:Name}"')
def posts_long(context, n, size, c):
    w = context.world
    run_one(w, n, [ag.post(c, ctx.filler(f"message {w.marker('M-340')} ", size))])


@then('the post is answered with the error "{code:Name}", and "{c:Name}" holds no message from "{n:Name}"')
def post_answered_error(context, code, c, n):
    w = context.world
    _, after, result = ag.post_answer(w, n)
    got = ((result or {}).get("error") or {}) if isinstance(result, dict) else {}
    problems = []
    if not isinstance(got, dict) or got.get("code") != code:
        problems.append(f"request {after['n']} carries the post's result {str(result)[:300]!r}, not the "
                        f"error {code}")
    mine = [x for x in ag.listed(w, c) if (x.get("from") or {}).get("node") == n]
    if mine:
        problems.append(f"{c} holds the messages {mine} from {n}")
    stored = ag.posted(w, ag.job_name_of(w, n), c)
    if stored:
        problems.append(f"the log of {ag.job_name_of(w, n)} records {stored} as posted")
    no_problems(problems, f"the post of {n}")


@then('"{n:Name}" goes on to publish its output')
def goes_on_to_publish(context, n):
    w = context.world
    ag.publication(w, n)


# --- BS-341: a message received gives the reader the conversation's labels


@given('"{a:Name}", "{b:Name}" and "{d:Name}" join "{c:Name}", and "{b2:Name}" and "{d2:Name}" read only '
       'public, trusted inputs')
def three_join_two_public(context, a, b, d, c, b2, d2):
    w = context.world
    public = ag.LABELS["public, trusted"]
    name = ag.dataset(w, ag.dataset_named(public), public)
    for n in (a, b, d):
        ag.node(w, n, JOB, [c])
    for n in (b2, d2):
        ag.of_node(w, n)["inputs"].append(name)


@when('"{x:Name}" publishes before any message is posted, and "{p:Name}" posts to "{c:Name}" before the '
      'second request of "{y:Name}"')
def publishes_then_post(context, x, p, c, y):
    """`x` answers at once; `y` calls probe-reads and is held before its second request; `p` posts
    once `x` has published and `y` has sent its first request, and `y` is let go once the post is
    recorded."""
    w = context.world
    s = ag.state(w)
    ag.ensure_model(w)
    ag.ensure_reads(w)
    ag.of_node(w, y)["steps"] = [ag.call(ag.READS, {"q": 1})]
    ag.of_node(w, p)["steps"] = [ag.gated(f"post-{p}", ag.post(c, text(w, "M-341")))]
    ag.script(w)
    ag.arm_holds(w, [(y, 2)])
    ag.submit_jobs(w, list(s["jobs"]))
    ag.wait_for(w, f"the publication of {x}", lambda: _published(w, x))
    ag.released_in_turn(w, p, c, [y], "M-341")
    ag.ended(w, ag.all_nodes(w))


def _published(w, n):
    try:
        ag.publication(w, n)
        return True
    except AssertionError:
        return False


def output_labels(w, n):
    got = w.api.labels(ag.publication(w, n))
    if not isinstance(got, dict):
        raise AssertionError(f"labels() of the output of {n} answered {got!r}, not the three dimensions")
    return got


def labels_problems(got, level, use, integrity):
    problems = []
    if (got.get("confidentiality") or {}).get("level") != level:
        problems.append(f"its confidentiality is {got.get('confidentiality')!r}, not {level}")
    if sorted(got.get("use") or []) != sorted(use):
        problems.append(f"its use restrictions are {got.get('use')!r}, not {use}")
    if got.get("integrity") != integrity:
        problems.append(f"its integrity is {got.get('integrity')!r}, not {integrity}")
    return problems


@then('the output of "{n:Name}" is labelled internal, research-only and untrusted')
def output_internal_research(context, n):
    w = context.world
    no_problems(labels_problems(output_labels(w, n), "internal", ["research-only"], "untrusted"),
                f"the output of {n}")


@then('the output of "{n:Name}" is labelled public, with no use restriction, and trusted')
def output_public(context, n):
    w = context.world
    no_problems(labels_problems(output_labels(w, n), "public", [], "trusted"), f"the output of {n}")


# --- BS-342: a retried attempt's posts stand


@given('"{a:Name}" and "{b:Name}" join "{c:Name}"')
def two_join(context, a, b, c):
    w = context.world
    ag.node(w, a, JOB, [c])
    ag.node(w, b, JOB, [c])


@given('"{a:Name}" posts a message holding marker "{m:Name}" to "{c:Name}" in its first attempt, and then '
       'fails as transient')
def posts_then_fails(context, a, m, c):
    """Its second request meets a dropped connection, a transient failure, after which its one
    retry starts (ag.run_transient); the other member waits at tm meanwhile, and then calls
    probe-reads, so that it has a request after the post."""
    w = context.world
    s = ag.state(w)
    members = [n for n in s["jobs"][ag.job_name_of(w, a)]["nodes"] if n != a]
    if len(members) != 1:
        raise AssertionError(f"{a} has {members} beside it, not one other member")
    ag.ensure_reads(w)
    ag.node(w, a, ag.job_name_of(w, a), steps=[ag.gated(f"post-{a}", ag.post(c, text(w, m)))],
            recovery={"transient": {"retries": 1}})
    ag.of_node(w, members[0])["steps"] = [ag.gated(f"after-{a}", ag.call(ag.READS, {"q": 1}))]
    s["transient"] = (a, members[0])


@then('the first request of the second attempt of "{n:Name}" carries marker "{m:Name}", its pushed '
      'record naming the message as from attempt {k:d} of "{n2:Name}"')
def second_attempt_carries(context, n, m, k, n2):
    """Its first request carries the marker, and the first pushed record of that attempt names the
    message as from attempt `k` of `n2`, of `n2`'s job."""
    w = context.world
    first = ag.mine(w, n, attempt=2)[0]
    problems = []
    if not ag.carrying(w, first, m):
        problems.append(f"request {first['n']} pushes no message holding {m}: it pushes "
                        f"{ag.described(first)}{ag.old_form(first)}")
    records = ag.pushed_records(w, n, attempt=2)[:1]
    problems += from_record_problems(w, n, m, ag.job_name_of(w, n2), n2, k, records)
    no_problems(problems, f"the first request of the second attempt of {n}")


# --- BS-344: erasure reaches a conversation's messages


@given('"{n:Name}" joins "{c:Name}", has read data private to "{p:Name}", and posts a message holding '
       'marker "{m:Name}" to "{c2:Name}"')
def joins_reads_private_posts(context, n, c, p, m, c2):
    w = context.world
    if c2 != c:
        raise AssertionError(f"{n} joins {c} and posts to {c2}")
    ag.private_post(w, n, c, p, m)


def the_message(w, c):
    marker = ag.state(w)["markers"].get("post")
    if not marker:
        raise AssertionError(f"no message was posted to {c} before this step")
    return marker


@then('the message of "{c:Name}", read through the API, holds the marker')
def message_holds_marker(context, c):
    w = context.world
    marker = the_message(w, c)
    got = ag.listed(w, c)
    assert any(w.marker(marker) in str(x.get("text") or "") for x in got), (
        f"no message of {c}, read through the API, holds the marker {marker}: {got!r}")


@then('each message of "{c:Name}", read through the API, resolves to an erasure record, not content')
def each_message_erased(context, c):
    from support import erasure as er
    w = context.world
    marker = the_message(w, c)
    got = ag.listed(w, c)
    problems = []
    if not got:
        problems.append(f"{c} gives no message")
    for x in got:
        e = x.get("erased")
        if "text" in x or not isinstance(e, dict):
            problems.append(f"message {x.get('seq')} gives {x!r}, not `erased` in place of its text")
        elif str(e.get("erasure")) != str(er.erasure_id(w)) or e.get("principal") != er.state(w)["principal"]:
            problems.append(f"message {x.get('seq')} resolves to the erasure {e!r}, not "
                            f"{er.erasure_id(w)} of {er.state(w)['principal']}")
    no_problems(problems, f"the messages of {c}")
    for p in ag.posted(w, ag.job_name_of(w, ag.state(w)["poster"]), c):
        er.assert_erased(w, w.api.resolution(p.get("message")), f"the message {p.get('message')} the "
                         "posted record names")
    assert not any(w.marker(marker) in str(x) for x in got), f"a message of {c} still holds the marker"


# --- BS-345: a Conversation's labels do not change


@when('the owner submits a new version of "{c:Name}" with the same labels and a new description')
def new_version_same_labels(context, c):
    w = context.world
    held = ag.of_conversation(w, c)
    ag.submit_conversation(w, c, held["project"], held["labels"],
                           f"A conversation of a behaviour test of drome, {c}, described anew.")


@when('the owner submits a new version of "{c:Name}" labelled private to "{p:Name}"')
def new_version_private(context, c, p):
    w = context.world
    held = ag.of_conversation(w, c)
    ag.submit_conversation(w, c, held["project"], ag.private_to(p))


def submitted_conversation(w):
    answer = ag.state(w).get("answer")
    if not answer or answer.get("kind") != "Conversation":
        raise AssertionError("no Conversation was submitted before this step")
    return answer


@then("the Conversation is registered")
def conversation_registered(context):
    w = context.world
    s = submitted_conversation(w)
    o, name = s["object"], s["name"]
    assert o.get("outcome") == "registered", (
        f"drome answered the Conversation {name} {o.get('outcome')!r}, with the reasons "
        f"{o.get('reasons')!r}; the scenario expects it registered")
    record = ag.conversation_record(w, name)
    want = [str(v) for v in ag.of_conversation(w, name)["versions"]]
    got = [str(v.get("version")) for v in record["versions"]]
    assert got == want, f"client.conversation({name}) lists the versions {got}, not {want}"


@then("the Conversation is refused")
def conversation_refused(context):
    w = context.world
    s = submitted_conversation(w)
    o, name = s["object"], s["name"]
    assert o.get("outcome") == "refused" and o.get("reasons"), (
        f"drome answered the Conversation {name} {o.get('outcome')!r}, with the reasons "
        f"{o.get('reasons')!r}; the scenario expects it refused, with a reason")
    assert "conversation-labels-fixed" in rl.reasons_text(o), (
        f"drome refused the Conversation {name} with the reasons {o.get('reasons')!r}, which do not "
        "name conversation-labels-fixed")
    want = [str(v) for v in ag.of_conversation(w, name)["versions"]]
    got = [str(v.get("version")) for v in ag.conversation_record(w, name)["versions"]]
    assert got == want, f"client.conversation({name}) lists the versions {got}, not {want}, after the refusal"


# --- BS-346: a conversation is read by those its labels allow


@when('the owner reads the messages of "{c:Name}"')
def owner_reads(context, c):
    w = context.world
    ag.state(w)["read"] = ag.messages_of(w, c)


@when('a member of "{p:Name}" not allowed "{q:Name}" reads the messages of "{c:Name}"')
def member_not_allowed_reads(context, p, q, c):
    """"person-1", whom `default`'s project policy does not list among the readers of `q`: 403."""
    w = context.world
    if p != ag.DEFAULT:
        raise AssertionError(f"the member not allowed {q} is of {ag.DEFAULT}, not {p}")
    got = ag.messages_of(w, c, ag.MEMBER_DEFAULT)
    w.qa["read"] = got if "refused" in got else {"ok": got}
    w.qa["read status"] = 403


@when('a member of "{p:Name}" reads the messages of "{c:Name}"')
def member_of_project_reads(context, p, c):
    """"person-2", a member of `other` alone: the conversation is not in its project, 404."""
    w = context.world
    if p != ag.OTHER:
        raise AssertionError(f"the member outside the conversation's project is of {ag.OTHER}, not {p}")
    got = ag.messages_of(w, c, ag.MEMBER_OTHER)
    w.qa["read"] = got if "refused" in got else {"ok": got}
    w.qa["read status"] = 404


@then("the message is given, naming its job, node, attempt and time")
def message_given(context):
    w = context.world
    got = ag.state(w).get("read") or {}
    if "refused" in got:
        r = got["refused"]
        raise AssertionError(f"drome refused the owner's read: {r.get('status')} {r.get('error')}: "
                             f"{r.get('reasons')}")
    msgs = got.get("messages") if isinstance(got, dict) else None
    assert isinstance(msgs, list) and len(msgs) == 1, f"messages() gave {got!r}, not the one message"
    x = msgs[0]
    poster = ag.state(w)["poster"]
    problems = ag.from_problems(w, x, ag.job_name_of(w, poster), poster, 1)
    if not x.get("at"):
        problems.append(f"it names no time: {x!r}")
    if w.marker(ag.state(w)["markers"]["post"]) not in str(x.get("text") or ""):
        problems.append(f"its text {str(x.get('text'))[:200]!r} is not the message posted")
    no_problems(problems, "the message the owner read")


# --- area 1.7: a member is told the other members (BS-390, BS-391)


@when('the job "{j:Name}" runs to completion')
def job_runs(context, j):
    """A job of area 9.1's steps runs as they run theirs (support/agora.py, run); any other is the
    scenario's own, run as World runs one."""
    w = context.world
    if j in (w.agora.get("jobs") or {}):
        ag.run(w)
        return
    if j != w.job_name:
        raise AssertionError(f"the scenario has no job {j}")
    w.run()


@then('the system message of every step request of "{n:Name}" ends with the line "{line:Name}"')
def member_requests_end_with(context, n, line):
    """The agora line (FS-451 as area 9.2 corrects it), compared whole, byte for byte."""
    w = context.world
    got = ag.mine(w, n)
    no_problems([f"the system message of request {e['n']} ends with {idn.last_line(e)!r}, not {line!r}"
                 for e in got if idn.last_line(e) != line], f"the step requests of {n}")


@then('no request of "{n:Name}" holds a line beginning "{prefix}"')
def no_line_beginning(context, n, prefix):
    """Every request of `n`'s attempts, step and summary requests alike, in every message."""
    w = context.world
    found = {e["n"]: idn.lines_beginning(e, prefix) for e in ag.mine(w, n, step_only=False)}
    found = {k: v for k, v in found.items() if v}
    no_problems([f"request {k} holds {v[0]!r}" for k, v in found.items()],
                f"the requests of {n}")


# --- area 9.2: the members, on which models


@given('the job "{j:Name}" holds "{a:Name}" on "{ma:Name}" and "{b:Name}" on "{mb:Name}", both joining '
       '"{c:Name}"')
def job_holds_two_on_models(context, j, a, ma, b, mb, c):
    w = context.world
    ag.node(w, a, j, [c], model=ma)
    ag.node(w, b, j, [c], model=mb)


@given('the job "{j:Name}" holds "{a:Name}" on "{ma:Name}" and "{b:Name}" on "{mb:Name}", both joining '
       '"{c:Name}", and "{d:Name}", joining nothing')
def job_holds_two_on_models_and_not(context, j, a, ma, b, mb, c, d):
    job_holds_two_on_models(context, j, a, ma, b, mb, c)
    ag.node(context.world, d, j)


@given('the job "{j:Name}" holds "{a:Name}" and "{b:Name}" on "{mab:Name}" and "{d:Name}" on "{md:Name}", '
       'all joining "{c:Name}"')
def job_holds_three_on_models(context, j, a, b, mab, d, md, c):
    w = context.world
    ag.node(w, a, j, [c], model=mab)
    ag.node(w, b, j, [c], model=mab)
    ag.node(w, d, j, [c], model=md)


@given('the job "{j:Name}" holds "{a:Name}" and "{b:Name}", both joining "{c:Name}", and "{d:Name}", '
       'joining nothing')
def job_holds_two_and_not(context, j, a, b, c, d):
    w = context.world
    ag.node(w, a, j, [c])
    ag.node(w, b, j, [c])
    ag.node(w, d, j)


@given('the job "{j:Name}" holds "{a:Name}", joining "{c:Name}"')
def job_holds_one(context, j, a, c):
    ag.node(context.world, a, j, [c])


@given('the attempt of "{n:Name}" is held before its second request')
def one_held(context, n):
    held_before_second(context.world, [n])


# --- BS-398, BS-399: a post is signed with its poster's alias


@when('"{p:Name}" posts a message holding marker "{m:Name}" to "{c:Name}", "{q:Name}" posts a message '
      'holding marker "{m2:Name}" to "{c2:Name}", and the attempt of "{b:Name}" is released')
def two_post_and_one_released(context, p, m, c, q, m2, c2, b):
    """Both post once the held member has sent its first request; it is let go once both posts are
    recorded."""
    w = context.world
    s = ag.state(w)
    holds = s.pop("pending holds", [])
    if [n for n, _ in holds] != [b]:
        raise AssertionError(f"the attempt of {b} alone was to be held")
    ag.ensure_model(w)
    ag.of_node(w, p)["steps"] = [ag.gated(f"post-{p}", ag.post(c, text(w, m)))]
    ag.of_node(w, q)["steps"] = [ag.gated(f"post-{q}", ag.post(c2, text(w, m2)))]
    ag.script(w)
    ag.arm_holds(w, holds)
    ag.submit_jobs(w, list(s["jobs"]))
    ag.wait_requests(w, b, 1, f"the first request of {b}")
    for poster in (p, q):
        ag.release_wait(w, f"post-{poster}")
    jobs = [ag.job_name_of(w, x) for x in (p, q)]
    for job in sorted(set(jobs)):
        ag.wait_posted(w, job, jobs.count(job), f"the posts of {p} and {q} recorded")
    ag.release_hold(w, b, 2)
    ag.ended(w, ag.all_nodes(w))


@then('the next request of "{n:Name}" holds the line "{line:Name}", followed by marker "{m:Name}", signed '
      '"{t:Name}"')
def next_request_holds_line(context, n, line, m, t):
    """The line, and the message's line right after it, which begins `[t] ` and holds the marker."""
    w = context.world
    e = next_request(w, n)
    value, sign = w.marker(m), f"[{bare(t)}] "
    after = []
    for x in ag.user_texts(e):
        lines = x.split("\n")
        after += [lines[i + 1] if i + 1 < len(lines) else None for i, y in enumerate(lines) if y == line]
    assert after, (f"request {e['n']} of {n} holds no line {line!r}: it pushes {ag.described(e)}"
                   f"{ag.old_form(e)}")
    assert any(x is not None and x.startswith(sign) and value in x for x in after), (
        f"in request {e['n']} of {n} the line {line!r} is followed by {[str(x)[:120] for x in after]}, "
        f"not a line beginning {sign!r} that holds marker {m}")


@then('the next request of "{n:Name}" holds the line "{line:Name}"')
def next_request_holds_exact_line(context, n, line):
    """BS-454: one line of what the request shows its model, as a user message, is `line`
    exactly; the post's line, signed once."""
    w = context.world
    e = next_request(w, n)
    lines = [y for x in ag.user_texts(e) for y in x.split("\n")]
    assert line in lines, (f"request {e['n']} of {n} holds no line {line!r}: it pushes {ag.described(e)}"
                           f"{ag.old_form(e)}")


@then('the messages of "{c:Name}" read through the API hold the text "{t:Name}"')
def messages_hold_text(context, c, t):
    """BS-454: a message of `c`, as the owner reads it, whose text is `t` exactly: the post as
    stored, without its poster's own leading tags."""
    w = context.world
    got = ag.listed(w, c)
    texts = [x.get("text") for x in got if isinstance(x, dict)]
    assert t in texts, f"no message of {c}, read through the API, has the text {t!r}: {texts!r}"


@then('the next request of "{n:Name}" holds neither the id of "{j:Name}" nor the id of the attempt of '
      '"{p:Name}"')
def next_request_holds_no_ids(context, n, j, p):
    """Neither string is in the push, the `user` message holding the agora lines, as its model
    received it: what the request shows of a post (FS-456). Not the whole request, since its
    `user` field is the member's own attempt id, which embeds its job's id: decided by the owner,
    2026-10-24, for this test session. Every attempt of `p` is looked for."""
    w = context.world
    e = next_request(w, n)
    shown = [t for t in ag.user_texts(e) if any(ag.HEADER.fullmatch(x) for x in t.split("\n"))]
    if not shown:
        raise AssertionError(f"request {e['n']} of {n} carries no push{ag.old_form(e)}")
    data = "\n".join(shown).encode()
    ids = [(f"the id of {j}", ag.job_id(w, j))]
    ids += [(f"the id of the attempt of {p}", a.get("attempt")) for a in ag.attempts(w, p) if a.get("attempt")]
    if len(ids) < 2:
        raise AssertionError(f"the log of {ag.job_name_of(w, p)} records no attempt of {p}")
    found = [f"{what}, {v}" for what, v in ids if str(v).encode() in data]
    assert not found, f"the push in request {e['n']} of {n} holds {found}"


@then('the next request of "{n:Name}" carries marker "{m:Name}", signed "{t:Name}", and marker "{m2:Name}", '
      'signed "{t2:Name}"')
def next_request_carries_two_signed(context, n, m, t, m2, t2):
    w = context.world
    e = next_request(w, n)
    no_problems(ag.signed_problems(w, e, m, bare(t)) + ag.signed_problems(w, e, m2, bare(t2)),
                f"the next request of {n}")


# --- BS-400: what was left out, said in one line


@then("the first request of \"{n:Name}\" holds drome's line saying {k:d} earlier message was left out, "
      "with its reference, and then markers \"{a:Name}\" and \"{b:Name}\"")
def first_request_says_left_out(context, n, k, a, b):
    """Right after the conversation's line, `drome: earlier messages left out: <k>; drome_read
    <digest> gives them`; then the messages, `a`'s before `b`'s, and none of those left out."""
    w = context.world
    first = ag.mine(w, n)[0]
    blocks = ag.pushes(first)
    if not blocks:
        raise AssertionError(f"request {first['n']} of {n} carries no push{ag.old_form(first)}")
    problems = []
    with_earlier = [p for p in blocks if p["earlier"]]
    if len(with_earlier) != 1:
        problems.append(f"its pushes hold {len(with_earlier)} lines saying what was left out, not one: "
                        f"{[p['lines'][:2] for p in blocks]}")
    else:
        p = with_earlier[0]
        e = p["earlier"]
        if p["lines"][1] != e["line"]:
            problems.append(f"the line saying what was left out is not right after {p['lines'][0]!r}")
        if e["count"] != k:
            problems.append(f"it says {e['count']} earlier messages were left out, not {k}: {e['line']!r}")
        if not is_digest(e["reference"]):
            problems.append(f"its reference {e['reference']!r} is not a digest")
        order = [i for x in (a, b) for i, msg in enumerate(p["messages"]) if w.marker(x) in msg["text"]]
        if len(order) != 2 or order[0] >= order[1]:
            problems.append(f"after it, the messages are {[msg['line'][:60] for msg in p['messages']]}: "
                            f"not {a}'s and then {b}'s")
    left = [x for x in ag.state(w)["markers"].get("backlog", []) if x not in (a, b)]
    problems += [f"it pushes the message holding {x}" for x in left if ag.carrying(w, first, x)]
    no_problems(problems, f"the first request of {n}, request {first['n']}")


def is_digest(value):
    return isinstance(value, str) and len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def strings_in(value):
    """Every string a tool result holds: itself, and, if it is JSON, each string within it."""
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except ValueError:
            return [value]
        return [value] + ([parsed] if isinstance(parsed, str) else strings_in(parsed))
    if isinstance(value, dict):
        return [s for v in value.values() for s in strings_in(v)]
    if isinstance(value, list):
        return [s for v in value for s in strings_in(v)]
    return []


@then('"{tool:Name}" of that reference gives marker "{m:Name}", signed')
def read_of_reference_signed(context, tool, m):
    """The reader's scripted call of `tool` on the reference its first request carried: its result
    holds a line signed `[<tag>] ` that holds the marker."""
    w = context.world
    reads = ag.state(w)["reads"]
    if len(reads) != 1:
        raise AssertionError(f"the scenario read {len(reads)} references, not one: {sorted(reads)}")
    n, read = next(iter(reads.items()))
    ref = read.get("reference")
    if not isinstance(ref, str):
        raise AssertionError(f"the first request of {n} carries no reference to what was left out: {ref!r}")
    got = ag.mine(w, n)
    calls = [(i, c) for i, e in enumerate(got) for c in ag.calls_in(e)
             if name_of(c.get("name")) == tool and (c.get("arguments") or {}).get("reference") == ref]
    if not calls:
        raise AssertionError(f"{n} never called {tool} on {ref}")
    i, c = calls[0]
    after, result = ag.result_for(got[i + 1:], c.get("id"))
    if after is None:
        raise AssertionError(f"no request of {n} carries the result of its {tool} call {c.get('id')}")
    value = w.marker(m)
    lines = [line for s in strings_in(result) for line in s.split("\n")]
    assert any(ag.SIGNED.match(line) and value in line for line in lines), (
        f"the result of {tool} in request {after['n']} holds no line signed [<tag>] holding {m}: "
        f"{str(result)[:300]!r}")


# --- BS-401 to BS-403: a member waits for a post


def waits_with(tool):
    if tool != ag.WAIT:
        raise AssertionError(f"this area's member waits with {ag.WAIT}, not {tool}")


@given('"{n:Name}" calls "{tool:Name}" with {s:d} seconds')
def calls_wait(context, n, tool, s):
    waits_with(tool)
    ag.waiting(context.world, n, s)


@when('"{p:Name}" posts a message holding marker "{m:Name}" to "{c:Name}" {k:d} seconds after the wait '
      'began')
def posts_after_wait(context, p, m, c, k):
    w = context.world
    found = list(ag.state(w).get("waits") or {})
    if len(found) != 1:
        raise AssertionError(f"one member was to wait before this step, not {found}")
    ag.wait_then_post(w, found[0], p, c, text(w, m), k)


def the_wait(w, n, k=0):
    """The `k`-th wait of `n`, which must have returned: its result in a later request."""
    found = ag.waits(w, n)
    if len(found) <= k:
        raise AssertionError(f"{ag.model_of(w, n)} answered {n} with {len(found)} calls of {ag.WAIT}")
    x = found[k]
    if x["after"] is None:
        raise AssertionError(f"no request of {n} carries the result of its call of {ag.WAIT} "
                             f"{x['call'].get('id')}, made in request {x['response']['n']}")
    if x["took"] is None:
        raise AssertionError(f"{ag.model_of(w, n)} recorded no time for request {x['response']['n']} "
                             f"or request {x['after']['n']} of {n}")
    return x


@then('the wait of "{n:Name}" returns {r:Json} within {k:d} seconds of the post')
def wait_returns_within(context, n, r, k):
    """From the post: a member's when its model sent whole the response carrying the call of
    drome_post; the owner's when the test asked for it, the wall clock just before (area 9.3)."""
    w = context.world
    x = the_wait(w, n)
    post = ag.state(w).get("post") or {}
    if not post:
        raise AssertionError("no member posted while the wait was on")
    sent = post["at"] if post.get("at") is not None else ag.post_sent(w, post["poster"])
    took = x["after"]["arrivedAt"] - sent
    problems = []
    if x["result"] != r:
        problems.append(f"request {x['after']['n']} carries the result {x['result']!r}, not {r!r}")
    if took < 0:
        problems.append(f"it returned {-took:.2f} s before the post")
    elif took > k:
        problems.append(f"it returned {took:.2f} s after the post, not within {k} s")
    no_problems(problems, f"the wait of {n}")


@then('the next request of "{n:Name}" carries marker "{m:Name}"')
def next_request_carries(context, n, m):
    w = context.world
    e = next_request(w, n)
    assert ag.carrying(w, e, m), (f"request {e['n']} of {n} pushes no message holding {m}: it pushes "
                                  f"{ag.described(e)}{ag.old_form(e)}")


@then('no request of "{n:Name}" carries the definition of "{tool:Name}"')
def no_request_of_defines(context, n, tool):
    w = context.world
    got = ag.mine(w, n, step_only=False)
    wrong = [e["n"] for e in got if rl.defines(e, tool)]
    assert not wrong, f"the requests {wrong} of {n} carry the definition of {tool}"


@given('the policy of "{j:Name}" declares a wait limit of {k:d} seconds')
def policy_wait_limit(context, j, k):
    ag.wait_limit(context.world, j, k)


@given('the policy of "{j:Name}" declares no wait limit')
def policy_no_wait_limit(context, j):
    ag.wait_limit(context.world, j, None)


@when('"{n:Name}" calls "{tool:Name}" with {s:d} seconds, and nobody posts')
def calls_wait_alone(context, n, tool, s):
    calls_wait(context, n, tool, s)
    ag.run(context.world)


@then('the wait of "{n:Name}" returns {r:Json} after {k:d} seconds, within a second')
def wait_returns_after(context, n, r, k):
    w = context.world
    x = the_wait(w, n)
    problems = []
    if x["result"] != r:
        problems.append(f"request {x['after']['n']} carries the result {x['result']!r}, not {r!r}")
    if abs(x["took"] - k) > 1:
        problems.append(f"it returned after {x['took']:.2f} s, not {k} s within a second")
    no_problems(problems, f"the wait of {n}, asked {x['asked']!r} seconds")


@given('"{n:Name}" calls "{tool:Name}" with {s:d} seconds five times in a row, and then answers')
def calls_wait_five_times(context, n, tool, s):
    waits_with(tool)
    ag.waiting(context.world, n, s, times=5)


@then('each wait of "{n:Name}" returns {r:Json}')
def each_wait_returns(context, n, r):
    w = context.world
    asked = (ag.state(w).get("waits") or {}).get(n) or []
    found = ag.waits(w, n)
    problems = []
    if len(found) != len(asked):
        problems.append(f"{ag.model_of(w, n)} answered {n} with {len(found)} calls of {ag.WAIT}, not "
                        f"the {len(asked)} scripted")
    for i, x in enumerate(found, 1):
        if x["after"] is None:
            problems.append(f"no request carries the result of wait {i}")
        elif x["result"] != r:
            problems.append(f"wait {i} returned {x['result']!r} in request {x['after']['n']}, not {r!r}")
    no_problems(problems, f"the waits of {n}")


@then('the attempt of "{n:Name}" is recorded "{o:Name}", and was never recorded "{never:Name}"')
def attempt_recorded_never(context, n, o, never):
    """Its one attempt's attempt-ended record, and view(show='state'); no attempt-ended record of any
    attempt of `n` with outcome `never` ("For the test session")."""
    w = context.world
    log = ag.log_of(w, ag.job_name_of(w, n))
    started = ag.attempts(w, n, log)
    ids = [a.get("attempt") for a in started]
    ends = [r["body"] for r in log.kind("attempt-ended") if r["body"].get("attempt") in ids]
    problems = []
    if len(started) != 1:
        problems.append(f"{n} has {len(started)} attempts, {ids}, so 'the attempt' names none")
    else:
        got = [x.get("outcome") for x in ends if x.get("attempt") == ids[0]]
        state = [x.get("outcome") for x in ag.node_state(w, n).get("attempts") or []
                 if x.get("attempt") == ids[0]]
        if got != [o] or state != [o]:
            problems.append(f"{ids[0]} is recorded {got} in the job log and {state} in view(show='state'), "
                            f"not {o!r}")
    bad = [x.get("attempt") for x in ends if x.get("outcome") == never]
    if bad:
        problems.append(f"the attempts {bad} of {n} were recorded {never!r}")
    no_problems(problems, f"the attempt of {n}")


# --- area 9.3: the owner and the session beside the members


def owner_only(who):
    if who != jn.OWNER:
        raise AssertionError(f"the step is about {jn.OWNER}, not {who}")


def run_around(w, act, before=None):
    """Every job the steps built, submitted with the pending holds armed; once each held member
    has sent its first request, `before` runs, then `act`, the owner's or the session's; then the
    held members are let go, and the run goes on until every node has ended. If either fails,
    whatever the scenario held is let go before the failure is reported."""
    s = ag.state(w)
    ag.ensure_model(w)
    ag.script(w)
    holds = s.pop("pending holds", [])
    ag.arm_holds(w, holds)
    ag.submit_jobs(w, [j for j in s["jobs"] if s["jobs"][j]["job"] is None])
    try:
        for n, _ in holds:
            ag.wait_requests(w, n, 1, f"the first request of {n}")
        if before:
            before()
        act()
    except AssertionError:
        ag.unblock(w, ag.all_nodes(w))
        raise
    for n, k in holds:
        ag.release_hold(w, n, k)
    ag.ended(w, ag.all_nodes(w))


@given('the attempts of "{a:Name}", "{b:Name}", "{c:Name}" and "{d:Name}" are held before their second '
       'request')
def four_held(context, a, b, c, d):
    held_before_second(context.world, [a, b, c, d])


@when('"{who:Name}" posts a message holding marker "{m:Name}" to "{c:Name}" through the CLI, the session '
      'posts a message holding marker "{m2:Name}" to "{c2:Name}" through the MCP server, and those '
      'attempts are released')
def owner_and_session_post(context, who, m, c, m2, c2):
    w = context.world
    owner_only(who)

    def act():
        jn.posted(w, jn.OWNER, c, text(w, m), jn.CLI)
        jn.posted(w, jn.SESSION, c2, text(w, m2), jn.MCP)
    run_around(w, act)


@then('the next requests of "{a:Name}", "{b:Name}" and "{c:Name}" carry marker "{m:Name}", signed '
      '"{t:Name}", and marker "{m2:Name}", signed "{t2:Name}"')
def next_requests_carry_both_signed(context, a, b, c, m, t, m2, t2):
    w = context.world
    problems = []
    for n in (a, b, c):
        e = next_request(w, n)
        problems += [f"{n}: {p}" for p in ag.signed_problems(w, e, m, bare(t)) +
                     ag.signed_problems(w, e, m2, bare(t2))]
    no_problems(problems, f"the next requests of {a}, {b} and {c}")


@then('no request of "{n:Name}" carries marker "{m:Name}" or marker "{m2:Name}"')
def no_request_carries_either(context, n, m, m2):
    w = context.world
    wrong = [f"request {e['n']} carries {x}" for e in ag.mine(w, n, step_only=False)
             for x in (m, m2) if ag.carrying(w, e, x)]
    assert not wrong, f"the requests of {n}: " + "; ".join(wrong)


@when('"{p:Name}" posts a message holding marker "{m:Name}" to "{c:Name}", "{who:Name}" posts a message '
      'holding marker "{m2:Name}" to "{c2:Name}" through the CLI, and the attempt of "{b:Name}" is released')
def member_and_owner_post(context, p, m, c, who, m2, c2, b):
    """`p` posts once the held member has sent its first request, and the owner once `p`'s post
    is recorded; then the held member is let go."""
    w = context.world
    owner_only(who)
    if [n for n, _ in ag.state(w).get("pending holds", [])] != [b]:
        raise AssertionError(f"the attempt of {b} alone was to be held")
    ag.of_node(w, p)["steps"] = [ag.gated(f"post-{p}", ag.post(c, text(w, m)))]

    def member_posts():
        ag.release_wait(w, f"post-{p}")
        ag.wait_posted(w, ag.job_name_of(w, p), 1, f"the post of {p} to {c} recorded")
    run_around(w, lambda: jn.posted(w, jn.OWNER, c2, text(w, m2), jn.CLI), before=member_posts)


@when('"{who:Name}" posts a message holding marker "{m:Name}" to "{c:Name}" through the MCP server as the '
      'owner, and the attempt of "{n:Name}" is released')
def owner_posts_mcp_and_released(context, who, m, c, n):
    """Area 9.4: the owner's post through the MCP server, with `as` `owner`, once the held member
    has sent its first request; then the member is let go."""
    w = context.world
    owner_only(who)
    if [x for x, _ in ag.state(w).get("pending holds", [])] != [n]:
        raise AssertionError(f"the attempt of {n} alone was to be held")
    run_around(w, lambda: jn.posted(w, jn.OWNER, c, text(w, m), jn.MCP, as_=jn.OWNER))


@when('"{who:Name}" lets the session into "{c:Name}" through the CLI, and the attempt of "{n:Name}" is '
      'released')
def lets_session_in_and_released(context, who, c, n):
    w = context.world
    owner_only(who)
    if [x for x, _ in ag.state(w).get("pending holds", [])] != [n]:
        raise AssertionError(f"the attempt of {n} alone was to be held")
    run_around(w, lambda: jn.ok(w, jn.join(w, c, jn.CLI, session=True)["got"],
                                f"the owner letting the session into {c}"))


@then('the system message of the {k:Ordinal} step request of "{n:Name}" ends with the line "{line:Name}"')
def kth_request_ends_with(context, k, n, line):
    """The agora line (FS-451, FS-468), compared whole, as area 1.7's step compares it, for the
    `k`-th step request of `n`."""
    w = context.world
    got = ag.mine(w, n)
    if len(got) < k:
        raise AssertionError(f"{n} sent {len(got)} step requests, no {k}th")
    e = got[k - 1]
    assert idn.last_line(e) == line, (f"the system message of request {e['n']}, step request {k} of {n}, "
                                      f"ends with {idn.last_line(e)!r}, not {line!r}")


@when('"{who:Name}" leaves "{c:Name}" and the session leaves "{c2:Name}", and the job "{j:Name}", whose '
      'only node "{n:Name}" joins "{c3:Name}", runs to completion')
def both_leave_then_job(context, who, c, c2, j, n, c3):
    """Both leaves through the API, the owner asking for the session's; then the job runs."""
    w = context.world
    owner_only(who)
    jn.left_by_owner(w, c)
    jn.left_by_owner(w, c2, session=True)
    ag.node(w, n, j, [c3])
    ag.run(w)


@when('"{who:Name}" posts a message holding marker "{m:Name}" to "{c:Name}" through the CLI {k:d} seconds '
      'after the wait began')
def owner_posts_after_wait(context, who, m, c, k):
    """The owner posts `k` seconds after the response carrying the member's call of drome_wait
    was sent whole, as its model saw it; the post's time is when the test asked for it."""
    w = context.world
    owner_only(who)
    s = ag.state(w)
    found = list(s.get("waits") or {})
    if len(found) != 1:
        raise AssertionError(f"one member was to wait before this step, not {found}")
    waiter = found[0]
    ag.script(w)
    ag.arm_holds(w, s.pop("pending holds", []))
    ag.submit_jobs(w, [j for j in s["jobs"] if s["jobs"][j]["job"] is None])
    sent = ag.wait_for(w, f"the call of {ag.WAIT} by {waiter} sent", lambda: ag.sent_wait(w, waiter),
                       ag.POSTED_WAIT)
    left = sent["doneAt"] + k - time.time()
    if left > 0:
        time.sleep(left)
    entry = jn.posted(w, jn.OWNER, c, text(w, m), jn.CLI)
    s["post"] = {"poster": jn.OWNER, "waiter": waiter, "at": entry["at"]}
    ag.ended(w, ag.all_nodes(w))


@then('the next request of "{n:Name}" carries marker "{m:Name}", signed "{t:Name}"')
def next_request_carries_signed(context, n, m, t):
    w = context.world
    no_problems(ag.signed_problems(w, next_request(w, n), m, bare(t)), f"the next request of {n}")


@given('"{n:Name}" joins "{c:Name}" and reads only public, trusted inputs')
def joins_reads_public(context, n, c):
    w = context.world
    public = ag.LABELS["public, trusted"]
    name = ag.dataset(w, ag.dataset_named(public), public)
    ag.node(w, n, JOB, [c])["inputs"].append(name)


@when('"{who:Name}" posts a message holding marker "{m:Name}" to "{c:Name}" through the CLI before the '
      'second request of "{n:Name}", and the job holding "{n2:Name}" runs to completion')
def owner_posts_before_second(context, who, m, c, n, n2):
    w = context.world
    owner_only(who)
    if n2 != n:
        raise AssertionError(f"the post comes before the second request of {n}, and the job holds {n2}")
    held_before_second(w, [n])
    run_around(w, lambda: jn.posted(w, jn.OWNER, c, text(w, m), jn.CLI))


@given('the policy of the project "{p:Name}" spills results over {limit:d} bytes, keeping {head:d} bytes of '
       'head and {tail:d} bytes of tail')
def project_policy_spills(context, p, limit, head, tail):
    ag.project_spill(context.world, p, {"limitBytes": limit, "headBytes": head, "tailBytes": tail})

# SPDX-License-Identifier: Apache-2.0
"""Area 5.5's world: the job that is running when it is re-applied, the re-application, and what drome
recorded of it (BEHAVIOUR-SPECS.md, 5.5; ARCHITECTURE.md, "drome's API, from area 5.5").

- **The job** is j1 of three nodes, whose states the Background names and the scenario's Givens
  shape; the step that acts on it makes it so first (realise()), because a Given may still decide
  who may re-apply (the members file is read at start) or what the nodes are.
  - ``n1``, the finished node, is an agent on the test model: a derivation that answers at once, or
    an effect node that makes one call to ``probe-acts`` (BS-200, BS-291), or the node that creates
    ``k1`` at run time (BS-198). Its ``task`` ends in its version, so that re-applying a changed
    declaration changes it and the request it makes shows which declaration it ran under.
  - ``n2``, the running node, is a program that holds at the gate ``probe-gate`` until it is let go,
    then hands over its output; or, in BS-198, an agent that is in the middle of a call to
    ``probe-acts``, which the double holds. It reads ``n1`` only where the scenario needs a reader
    of ``n1`` (BS-197, BS-201).
  - ``n3``, the node not started, is a program that reads ``n2``'s output, so that it starts when
    ``n2`` has published and not before.
  - ``p1`` is the finished producer of ``n1`` in BS-200, whose re-derivation makes ``n1``'s input
    stale; ``n4`` is the node a dry run adds (BS-201).
- **A program tells which declaration it ran under** by reporting ``ran`` with its node and its
  version through ``probe-reads`` before it hands over ``"<node>-<version>"``. Re-applying a changed
  declaration bumps the versions of the nodes it changes, so that the script of the next attempt is
  another one.
- **A re-application** is ``apply`` of the job's own name again, as the declaration the steps rebuild
  from the job's state; a dry run is the same with ``dry_run``. What drome answered is kept
  normalised (answer()), a refusal being an answer, and what the log and the graph held before is
  kept to be compared with what they hold after (snapshot()).
- **What counts as a change** in the log is any record of a kind that is not a call's or a lease's:
  a running attempt goes on calling its gate and renewing its lease whatever is re-applied.
"""
import json
import re
import time

from support import acceptance as ac
from support import answerers
from support import growth as gr
from support import policies, programs
from doubles.common import plain
from support.records import name_of, sha256
from support.world import ACCEPT, SETTLE_WAIT

JOB = "j1"
FINISHED, RUNNING, WAITING = "n1", "n2", "n3"
PRODUCER, CREATED, ADDED = "p1", "k1", "n4"
MODEL = "tm"
ACT, RESTORE = "probe-acts", "probe-restore"
CHECK_B = "chk-b"
TASK = "A step of a behaviour test of drome."
CALM = 3.0           # how long the graph must not change for the job to be taken as settled
# What a running attempt goes on recording whatever is re-applied: its calls and its lease.
CALLS = {"intent", "response", "settlement", "closing", "catalogue", "lease", "read"}
# What the graph is made of: a change to it is one of these.
STRUCTURE = {"attempt-started", "attempt-ended", "publication", "supersession", "stale",
             "staleness", "withdrawn", "node", "created", "question", "answer", "reapplied",
             "admitted"}
CHANGE_KEYS = ("added", "cancelled", "rederived", "stale", "next")
PEOPLE = {"sa": "default", "person-1": "default", "person-2": "other"}
VERSION = re.compile(r"Version (\d+)\.")


def state(w):
    """What this scenario's steps note of the job: its flags, the version of each node, and what
    the last re-application answered."""
    r = w.reapply
    if not r:
        r.update(done=False, v={FINISHED: 1, RUNNING: 1, WAITING: 1, PRODUCER: 1},
                 effect=False, alias=None, compensation=False, creates=False, mid_act=False,
                 reads_f=False, producer=False, two_checks=False, drop=set(), add=False,
                 f_reads_s=False, snap=None, result=None, expect=None)
    return r


# --- the scripts of the program nodes


def read_inputs():
    """Reads every input the attempt declares, from the digests GET /v1/attempt lists, so that the
    same script serves an attempt whose input has been replaced."""
    u = programs.UNIT
    return (f"att=$({u} GET /v1/attempt | tr -d '\\n'); "
            "for d in $(printf '%s' \"$att\" | grep -o '\"artifact\" *: *\"[0-9a-f]\\{64\\}\"' "
            "| grep -o '[0-9a-f]\\{64\\}'); "
            f"do {u} GET /v1/artifacts/$d >/dev/null; done")


def hold_loop(node):
    """Polls the gate, naming `node`, for as long as its answer holds the word to wait."""
    return (f"while :; do {programs.gate_poll(node)}; "
            f'case "$r" in *{programs.GATE_WAIT}*) sleep 0.5;; *) break;; esac; done')


def output_of(node, version):
    """What a program node hands over at `version`: the bytes of the JSON string."""
    return json.dumps(f"{node}-{version}")


def script(node, version, reads=False, hold=False):
    """Reads what it declares, reports the version it runs under, holds at the gate, and hands over
    its output."""
    parts = [read_inputs()] if reads else []
    parts.append(programs.report("ran", node, version=programs.q(version)))
    if hold:
        parts.append(hold_loop(node))
    parts.append(programs.emit(output_of(node, version)))
    return "; ".join(parts)


# --- the declaration, rebuilt from the job's state


def declare(w):
    """The nodes of j1 as the state says they are now, set on the World as the steps of earlier
    areas set theirs. Pure: nothing is registered here, so that a re-application rebuilds it."""
    r = state(w)
    v = r["v"]
    w.job_name, w.node_name = JOB, FINISHED
    w.extra_nodes, w.inputs = {}, {}
    w.node = finished_node(w, r)
    if r["producer"] and PRODUCER not in r["drop"]:
        w.program(PRODUCER, script(PRODUCER, v[PRODUCER]))
        w.inputs[FINISHED] = [PRODUCER]
    if r["f_reads_s"]:
        w.inputs[FINISHED] = [WAITING]
    if RUNNING not in r["drop"]:
        running_node(w, r)
        if r["reads_f"]:
            w.inputs[RUNNING] = [FINISHED]
    if WAITING not in r["drop"]:
        w.program(WAITING, script(WAITING, v[WAITING], reads=True))
        if RUNNING not in r["drop"]:
            w.inputs[WAITING] = [RUNNING]
    if r["add"]:
        w.program(ADDED, script(ADDED, 1))
    return w.node


def agent(w, node, kind, tools, steps, version):
    """An agent on the test model, whose task ends in its version, following the route `steps`; its
    final answers are numbered, so that each is other bytes than the one before."""
    spec = {"kind": kind, "model": MODEL, "tools": list(tools),
            "instructions": gr.instructions(w, node), "task": f"{TASK} Version {version}."}
    gr.route(w, node, steps)
    gr.state(w)["numbered"].add(node)
    return spec


def act_step():
    return {"call": {"name": ACT, "arguments": {"q": 1}}}


def finished_node(w, r):
    version = r["v"][FINISHED]
    if r["creates"]:
        decl = gr.declaration(w, CREATED)
        spec = agent(w, FINISHED, "derivation", [], [gr.create(decl)], version)
        spec["grows"] = dict(gr.ALLOWANCE)
        return spec
    if r["effect"]:
        w.declare_call(r["alias"], ACT)
        return agent(w, FINISHED, "effect", [ACT], [act_step()], version)
    return agent(w, FINISHED, "derivation", [], [], version)


def running_node(w, r):
    version = r["v"][RUNNING]
    if r["mid_act"]:
        w.extra_nodes[RUNNING] = agent(w, RUNNING, "effect", [ACT], [act_step()], version)
        return
    w.program(RUNNING, script(RUNNING, version, reads=r["reads_f"], hold=True))
    w.extra_nodes[RUNNING]["tools"].append(programs.GATE)


# --- making the job run


def register(w):
    """The tools, the model and the gate the nodes need, and who approves, registered once."""
    r = state(w)
    w.api  # noqa: B018 - drome must be there before anything is set up for it
    if r["effect"] or r["mid_act"]:
        if r["compensation"] and RESTORE not in w.classes:
            w.add_tool(RESTORE, "acts", {"compensation": {"reason": "a test tool: what it does "
                                                                    "cannot be undone"}})
        if ACT not in w.classes:
            settings = {"compensation": {"tool": RESTORE, "reason": "restores what the act "
                                                                    "changed"}} if r["compensation"] else {}
            w.add_tool(ACT, "acts", settings)
    if r["compensation"] and w.policy is None:
        w.policy = {"approvers": [w.me()]}
    if MODEL not in w.models:
        w.register_model(MODEL)
    policies.gate(w)
    w.ensure_reporter()


def check_contract(w, r):
    """Two checks, where a scenario removes one: both measured, so that the contract may stand on
    them."""
    if r["two_checks"]:
        ac.set_check(w, CHECK_B, ac.exits(0), measured=True)
        ac.declare(w, checks=[ACCEPT, CHECK_B])


def finished(w, node):
    return w.node_info(node).get("state") == "success"


def realise(w):
    """j1 as the Background says it is: one node finished, one running and one not started. Made
    once, when a step first needs it."""
    r = state(w)
    if r["done"]:
        return r
    register(w)
    declare(w)
    check_contract(w, r)
    policies.answer_node(w, RUNNING, then=programs.GATE_WAIT)
    if r["mid_act"]:
        w.doubles[ACT].control("hold", {"match": {}})
    w.ensure_applied()
    w.wait_for(f"{FINISHED} finished", lambda: finished(w, FINISHED))
    if r["producer"]:
        w.wait_for(f"{PRODUCER} finished", lambda: finished(w, PRODUCER))
    if r["mid_act"]:
        w.wait_for(f"{RUNNING} in the middle of its call to {ACT}", lambda: w.doubles[ACT].received())
    else:
        w.wait_for(f"{RUNNING} polling its gate", lambda: policies.polls(w, RUNNING))
    log = w.log()
    started = {n: len(log.attempts_of(n)) for n in (FINISHED, RUNNING, WAITING)}
    if started[WAITING] or not started[RUNNING] or not started[FINISHED]:
        raise AssertionError(f"j1 is not one node finished, one running and one not started: its "
                             f"nodes have started {started}")
    if r["creates"]:
        w.wait_for(f"{CREATED} created and finished",
                   lambda: gr.created_records(w, node=CREATED) and finished(w, CREATED))
    r["done"] = True
    return r


def let_go(w):
    """Lets the running node's attempt go on."""
    policies.let_go(w, RUNNING)


# --- what the log and the graph held


def snapshot(w):
    """The log's last seq and the graph's nodes with their states and attempts, as they are."""
    log = w.log()
    nodes = (w.job() or {}).get("nodes") or {}
    return {"seq": max((x["seq"] for x in log.records), default=0),
            "graph": {n: (i.get("state"), [a.get("attempt") for a in i.get("attempts") or []])
                      for n, i in nodes.items()}}


def since(w, snap, kinds=None):
    """The records appended after the snapshot; only those of `kinds`, if given."""
    return [x for x in w.log().records
            if x["seq"] > snap["seq"] and (kinds is None or x["kind"] in kinds)]


def changes_since(w, snap):
    """The records after the snapshot that are not a running attempt's calls or lease."""
    return [x for x in since(w, snap) if x["kind"] not in CALLS]


def structural(w):
    return sum(1 for x in w.log().records if x["kind"] in STRUCTURE)


def soft(w, ready, timeout=SETTLE_WAIT):
    """Waits until ready() or `timeout`, and fails on neither: what did not happen is for the Then
    steps to find."""
    deadline = time.time() + timeout
    while time.time() < deadline and w.drome.alive():
        w.answer_questions()
        try:
            if ready():
                return True
        except AssertionError:
            pass
        time.sleep(0.5)
    return False


def quiet(w, calm=CALM, timeout=SETTLE_WAIT):
    """Waits until the graph has not changed for `calm` seconds."""
    deadline = time.time() + timeout
    last, since_ = None, time.time()
    while time.time() < deadline and w.drome.alive():
        w.answer_questions()
        now = structural(w)
        if now != last:
            last, since_ = now, time.time()
        elif time.time() - since_ >= calm:
            return True
        time.sleep(0.5)
    return False


# --- the re-application


def answer(w, manifests, user=None, dry_run=False):
    """apply() as `user` (the tests' own, the owner, unless named), normalised: {"outcome", "job",
    "changes", "reasons", "error"}. A refusal of the call is the refusal of its one object."""
    from support import frontdoor
    w.ensure_channel()
    w.ensure_contract_checks(manifests)
    w.hold_decisions(manifests)
    kwargs = {"dry_run": True} if dry_run else {}
    if user:
        got = answerers.call(w.drome.socket, user, "apply", manifests, **kwargs)
        if "refused" in got:
            refusal = got["refused"]
            body = {"error": refusal.get("error"), "reasons": refusal.get("reasons")}
        else:
            body = got["ok"]
    else:
        api = w.api
        try:
            body = api.raw.apply(manifests, **kwargs)
        except api.drome.NotReachable as e:
            raise AssertionError(f"drome not reachable: apply(): {e}") from None
        except api.drome.Refused as e:
            body = {"error": e.error, "reasons": e.reasons}
        except TypeError as e:
            raise AssertionError(f"not implemented: the client's apply() takes no dry_run ({e})") \
                from None
    one = frontdoor.as_objects(plain(body), manifests)
    if len(one) != 1:
        raise AssertionError(f"apply() answered {len(one)} objects for one manifest: {body!r}")
    o = one[0]
    changes = o.get("changes") if isinstance(o.get("changes"), dict) else None
    return {"outcome": o.get("outcome"), "job": o.get("job"), "changes": changes,
            "reasons": o.get("reasons") or [], "error": o.get("error"), "raw": o}


def reapply(w, user=None, dry_run=False, change=None):
    """The declaration as the state says it is, after `change(state)` has changed it, applied again
    to the job that runs: what the log and the graph held before is kept, and so is the answer."""
    r = realise(w)
    r["snap"] = snapshot(w)
    r["digest"] = contract_digest(w)
    r["user"], r["expect"] = user, r.get("expect") if user else None
    if change:
        change(r)
    declare(w)
    r["result"] = answer(w, [w.job_manifest()], user, dry_run)
    return r["result"]


def contract_digest(w):
    return ac.digest(w)


def text_of(result):
    """What a refusal said, as one text."""
    return json.dumps([result.get("error"), result.get("reasons")], ensure_ascii=False,
                      sort_keys=True, default=str)


def bump(w, *nodes):
    """The declaration of each of `nodes` is another one from now on."""
    r = state(w)
    for n in nodes:
        r["v"][n] += 1


def reapplied(w):
    return [x["body"] for x in w.log().kind("reapplied")]


# --- what tm was asked


def versions_by_attempt(w, node):
    """{attempt: the versions of its task its requests carried}, for the agent `node`: a request of
    tm is for the attempt its `user` names."""
    marker = gr.marker(w, node)
    out = {}
    for e in gr.requests(w):
        body = e.get("body") or {}
        text = json.dumps(body, ensure_ascii=False)
        if marker not in text or e.get("summary"):
            continue
        found = VERSION.search(text)
        if found:
            out.setdefault(body.get("user"), set()).add(found.group(1))
    return out


def published(w, node, log=None):
    """The artifacts `node` published, in order."""
    return [x["body"].get("artifact") for x in (log or w.log()).kind("publication")
            if x["body"].get("node") == node]


def digest_of(node, version):
    return sha256(output_of(node, version).encode())


def offers(names, comp):
    """Whether a stale effect's question names `comp`, as `name@version`."""
    got = (names or {}).get("compensation") if isinstance(names, dict) else None
    return isinstance(got, str) and name_of(got) == comp


def sorted_changes(changes):
    return {k: sorted((changes or {}).get(k) or []) for k in CHANGE_KEYS}

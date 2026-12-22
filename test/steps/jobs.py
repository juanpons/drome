# SPDX-License-Identifier: Apache-2.0
"""Jobs, nodes, and the tools and models they are given; admitting and running a job."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import programs, types  # noqa: E402,F401
from support.records import Log  # noqa: E402
from support.world import REPORTER  # noqa: E402


@given('a job "{job:Name}" with one node "{node:Name}"')
def job_with_one_node(context, job, node):
    w = context.world
    w.job_name, w.node_name = job, node


@given('the tools "{t1:Name}" of class "{c1:Name}", "{t2:Name}" of class "{c2:Name}" and '
       '"{t3:Name}" of class "{c3:Name}" are registered')
def three_tools_registered(context, t1, c1, t2, c2, t3, c3):
    context.world.register_tools([(t1, c1), (t2, c2), (t3, c3)])


@given('the tools "{t1:Name}" of class "{c1:Name}" and "{t2:Name}" of class "{c2:Name}" are '
       'registered')
def two_tools_registered(context, t1, c1, t2, c2):
    context.world.register_tools([(t1, c1), (t2, c2)])


@given('the test model "{model:Name}" is registered')
def test_model_registered(context, model):
    context.world.register_model(model)


@given('the test models "{m1:Name}" and "{m2:Name}" are registered')
def two_test_models_registered(context, m1, m2):
    """Each a tm of its own; the first is the one a node declaring no model runs on."""
    for m in (m1, m2):
        context.world.register_model(m)


@given('the test models "{m1:Name}", "{m2:Name}", "{m3:Name}" and "{m4:Name}" are registered')
def test_models_registered(context, m1, m2, m3, m4):
    """Each a tm of its own, at an endpoint of its own; the first is the one a node declaring no
    model runs on."""
    for m in (m1, m2, m3, m4):
        context.world.register_model(m)


@given('"{tool:Name}" is registered with "{setting}"')
def tool_registered_with(context, tool, setting):
    """A new version of the tool, its manifest's spec adding `key: value`."""
    w = context.world
    key, sep, value = setting.partition(":")
    if not sep:
        raise AssertionError(f'"{setting}" is not "key: value"')
    if tool not in w.classes:
        raise AssertionError(f"{tool} was never registered")
    w.settings.setdefault(tool, {})[key.strip()] = value.strip()
    w.register_tool(tool)


def node(context, name, kind, tools, model=None):
    w = context.world
    if name != w.node_name and name in w.extra_nodes:
        beside(w, name, kind, tools, model)
        return
    if w.node_name is None:
        # A feature with no Background (area 1.17): its first node is j1's.
        w.job_name, w.node_name = w.job_name or "j1", name
    if name != w.node_name:
        raise AssertionError(f"the job has no node {name}")
    w.node = {"kind": kind, "tools": tools, "model": model}


def beside(w, name, kind, tools, model):
    """Another node of the job declared an agent (BS-395, "a job j1 with the nodes n1 and n2",
    test/steps/artifacts.py). The producer that step made, read by no node, is no producer: the
    two nodes are independent, the first named becomes the scenario's node, and so the job's
    result, and the other is beside it. A node beside the scenario's is an agent on a route of
    its model of its own, by a text in its instructions, and follows the scenario's script
    counted apart (World.beside)."""
    if name in w.producers and not any(name in (srcs or []) for srcs in w.inputs.values()):
        other, spec = w.node_name, w.node
        del w.extra_nodes[name]
        w.producers.pop(name, None)
        w.emitted.pop(name, None)
        w.node_name, w.node = name, {"kind": kind, "tools": tools, "model": model}
        w.extra_nodes[other] = spec
        return
    route = f"route-{name}-{programs.nonce()}"
    spec = w.extra_nodes[name]
    spec.pop("program", None)
    w.producers.pop(name, None)
    w.emitted.pop(name, None)
    spec.update({"kind": kind, "tools": tools, "model": model,
                 "instructions": f"Call the tools you are asked to, then answer. You are {route}."})
    w.beside[name] = route


@given('"{name:Name}" is {kind:Kind} node with the tool "{tool:Name}"')
def node_with_tool(context, name, kind, tool):
    node(context, name, kind, [tool])


@given('"{name:Name}" is {kind:Kind} node with the tool "{tool:Name}" and the model "{model:Name}"')
def node_with_tool_and_model(context, name, kind, tool, model):
    node(context, name, kind, [tool], model)


@given('"{name:Name}" is {kind:Kind} node with the tools "{t1:Name}" and "{t2:Name}" and the '
       'model "{model:Name}"')
def node_with_tools_and_model(context, name, kind, t1, t2, model):
    node(context, name, kind, [t1, t2], model)


# --- more nodes, program nodes, and what a node declares (area 1.2)


@given('"{job:Name}" also has the node "{node:Name}"')
def also_has_node(context, job, node):
    w = context.world
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")
    w.extra_nodes[node] = {}


@given('"{name:Name}" is a program node')
def program_node(context, name):
    context.world.program(name)


@given('"{a:Name}" and "{b:Name}" are program nodes')
def program_nodes(context, a, b):
    context.world.program(a)
    context.world.program(b)


@given('"{a:Name}" and "{b:Name}" are program nodes declaring different images, each holding its '
       'own marker file')
def program_nodes_with_markers(context, a, b):
    """Each image holds /marker with a value of its own; each command reports what it reads
    there, and ends. Each image's tag is the scenario's own, so it is removed when the scenario
    ends (issue #365)."""
    from support import own_images
    w = context.world
    for n in (a, b):
        w.markers[n] = f"M-{n}-{programs.nonce()}"
        image = own_images.remove_at_end(w, w.program_image(w.markers[n]))
        w.program(n, programs.marker(n) + "; " + programs.done(), image)


@given('"{name:Name}" is a program node with the tool "{tool:Name}", whose command calls '
       '"{called:Name}" and then searches its own environment and filesystem for the value of '
       '"{secret:Name}" and its base64 and hex encodings')
def program_node_searching(context, name, tool, called, secret):
    """The command holds the value only XORed and hex-encoded (programs.search). It calls the
    tool, searches, reports, and then waits in a last call REPORTER holds until the test has
    searched the unit from outside."""
    w = context.world
    if called != tool or tool != REPORTER:
        raise AssertionError(f"the program calls {tool}, which is also what it reports through, "
                             f"{REPORTER}; the step names {called}")
    if secret not in w.values:
        raise AssertionError(f"the scenario declared no secret {secret}")
    w.program(name, programs.search(name, w.values[secret]))
    w.search_secret = secret
    w.doubles[REPORTER].control("hold", {"match": {"report": "wait"}})


@given('"{name:Name}" is declared {kind:Name} with the tool "{tool:Name}" and the model "{model:Name}"')
def node_declared(context, name, kind, tool, model):
    """Declared as `touches: <kind>`; the kind drome records is the Then's to say (FS-27)."""
    w = context.world
    if kind not in ("derivation", "effect"):
        raise AssertionError(f"a node is declared derivation or effect, not {kind}")
    spec = w.node_spec(name)
    spec.clear()
    spec.update({"touches": kind, "tools": [tool], "model": model})


@given('"{name:Name}" declares "{tool:Name}" under proposes')
def declares_proposes(context, name, tool):
    context.world.node_spec(name)["proposes"] = [tool]


@given('the policy of "{job:Name}" requires "{isolation:Name}" isolation')
def policy_requires_isolation(context, job, isolation):
    w = context.world
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")
    if w.policy is None:
        w.policy = {}
    w.policy["isolation"] = isolation


@given("drome's runtime is configured with every isolation feature")
def runtime_full(context):
    """drome as it starts: no runtime profile is set."""
    context.world.api.build()


@given("drome's runtime is configured without one of its isolation features")
def runtime_partial(context):
    context.world.api.seam("runtime_profile", "seccomp")


@given('a job "{job:Name}" with one node "{node:Name}" is running')
def job_running(context, job, node):
    """An agent node, its first request to the model held, so its attempt runs until the end of
    the scenario."""
    w = context.world
    w.job_name, w.node_name = job, node
    w.node = {"tools": []}
    w.ensure_applied(hold=True)
    w.wait_attempt(node)


# --- admission


@when('"{job:Name}" is admitted')
def job_admitted(context, job):
    w = context.world
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")
    w.ensure_applied()
    w.settle()


@when('"{job:Name}" is submitted')
def job_submitted(context, job):
    """Submitted with its model scripted; if drome admits it, it runs until its node ends, so
    that what follows can read what it did (BS-41)."""
    w = context.world
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")
    w.complete_nodes()
    if w.policy is not None:
        w.apply([w.policy_manifest()])
    w.script_model()
    got = w.submit([w.job_manifest()])[0]
    w.job_id = got.get("job") if got.get("outcome") == "admitted" else None
    if w.job_id:
        w.on_admitted(w.api)
        w.settle()


@then('"{job:Name}" is rejected')
def job_rejected(context, job):
    w = context.world
    o = (w.answer or [{}])[-1]
    assert o.get("kind") == "Job" and o.get("outcome") == "refused" and o.get("reasons"), (
        f"drome answered {job} {o.get('outcome')!r}, with the reasons {o.get('reasons')!r}; the "
        "scenario expects it refused, with a reason")
    # A job refused for an edge names what is wrong with it (ARCHITECTURE.md, "Admission of
    # edges"), so that a refusal for anything else is not taken for it.
    text = json.dumps(o.get("reasons"), ensure_ascii=False)
    missing = [n for n in w.refusal_names if n not in text]
    assert not missing, (f"drome refused {job} with the reasons {o.get('reasons')!r}, which do "
                         f"not name {missing}; a refusal for this edge names {w.refusal_names}")
    # A refusal on several counts gives each (FS-245), as a width range refused beside the
    # checks run at its maximum does (ARCHITECTURE.md, "drome's API, from area 3.1", "Admission").
    assert len(o.get("reasons")) >= w.min_reasons, (
        f"drome refused {job} with {len(o.get('reasons'))} reason, {o.get('reasons')!r}; the "
        f"scenario expects at least {w.min_reasons}, each count given")


@then('no attempt of "{name:Name}" exists')
def no_attempt_of_job(context, name):
    """Of the job the scenario submitted: none, if it was admitted at all. Of a node of the job
    that ran: none in its log, and none in view(show='state'), where it is still admitted (BS-261)."""
    w = context.world
    if name != w.job_name and (name == w.node_name or name in w.extra_nodes):
        started = [a.get("attempt") for a in w.log().attempts_of(name)]
        info = w.node_info(name)
        assert not started and not info.get("attempts"), (
            f"{name} has the attempts {started} in the job log and {info.get('attempts')!r} in "
            "view(show='state'); the scenario expects none")
        return
    o = (w.answer or [{}])[-1]
    if o.get("job"):
        started = Log(w.api.view(job=o["job"], show="log")["records"]).kind("attempt-started")
        assert not started, f"{name} has {len(started)} attempts"


# --- running


@when('"{name:Word}" runs')
def node_runs(context, name):
    """A node, or the scenario's job, which runs all its nodes."""
    w = context.world
    if name != w.job_name:
        w.node_spec(name)
    w.run()


@when('"{name:Name}" runs to completion')
def node_runs_to_completion(context, name):
    """The scenario's node, its unit looked at from outside as it starts; the scenario's job,
    which runs all its nodes (BS-95); or another node of the job, such as a fuse, which runs with
    them, drome running its attempt itself (area 3.2)."""
    w = context.world
    if name == w.job_name:
        w.run()
        return
    w.node_spec(name)
    w.run(inspect=name == w.node_name)


@when('"{job:Name}" runs to its end')
def job_runs_to_its_end(context, job):
    """Area 4.7 (BS-458): the scenario's job, admitted and run until its nodes end, or until
    nothing more happens. fixes-7 (BS-465): a node of area 5.16's job held running when the result
    was published is let go and run to its end (support/after.py)."""
    w = context.world
    if job != w.job_name and job == w.after.get("running"):
        from support import after as af
        af.gated_runs_to_end(w, job)
        return
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")
    w.run()


@when('"{a:Name}" and "{b:Name}" each run to completion')
def nodes_run_to_completion(context, a, b):
    w = context.world
    w.node_spec(a), w.node_spec(b)
    w.run()


# --- what a node or a job is recorded


def not_recorded(w, name, outcome, log):
    """What keeps `name` from being recorded `outcome`, or None. A node of the scenario's job: its
    last `node` record and view(show='state') give it `outcome` as its state and its outcome
    (ARCHITECTURE.md, "The log's records"). The job itself: view(show='state') gives it `outcome`."""
    job = w.job() or {}
    if name == w.job_name:
        got = (job.get("state"), job.get("outcome"))
        if outcome in got:
            return None
        return f"view(show='state') gives {name} the state {got[0]!r} and the outcome {got[1]!r}"
    w.node_spec(name)
    records = log.kind("node", node=name)
    last = records[-1]["body"] if records else {}
    info = (job.get("nodes") or {}).get(name) or {}
    want = (outcome, outcome)
    if (last.get("state"), last.get("outcome")) == want and \
            (info.get("state"), info.get("outcome")) == want:
        return None
    return (f"{name}'s last node record gives the state {last.get('state')!r} and the outcome "
            f"{last.get('outcome')!r}, and view(show='state') {info.get('state')!r} and "
            f"{info.get('outcome')!r}")


@then('"{name:Name}" is recorded "{outcome:Name}"')
def is_recorded(context, name, outcome):
    w = context.world
    problem = not_recorded(w, name, outcome, w.log())
    assert not problem, f"{problem}; the scenario expects {outcome!r}"


@then('"{a:Name}" and "{b:Name}" are recorded "{outcome:Name}"')
def both_recorded(context, a, b, outcome):
    w = context.world
    log = w.log()
    problems = [p for p in (not_recorded(w, a, outcome, log), not_recorded(w, b, outcome, log)) if p]
    assert not problems, f"{'; '.join(problems)}; the scenario expects {outcome!r} for both"


# --- "the job runs", for every area that says it without a wait of its own (support/job_runs.py)


@when('the job runs')
def job_runs(context):
    from support import ext_tools as xt
    from support import server_tools as st
    if st.mine(context.world):   # area 11.1's agent node, and area 10.5's script beside it (BS-868, BS-876)
        st.run(context.world)
        return
    if xt.mine(context.world):   # area 10.5's scripts (steps/drome_call.py)
        from support import drome_call as dc
        dc.run(context.world)
        return
    from support import job_runs as jr
    jr.run_job(context.world)

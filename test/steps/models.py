# SPDX-License-Identifier: Apache-2.0
"""The model a request names (area 1.6): what a Model's endpoint is asked for, declared in its spec
as `model` and sent as every request's `model` field (FS-414), and the refusal of a Model at an
endpoint that declares none (FS-415). A test model asks for its own name unless a scenario gives
another (World.asked_model)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from doubles import control  # noqa: E402
from support import tls, types  # noqa: E402,F401


@given('the test model "{model:Name}" is registered, asking its endpoint for the model "{asked:Name}"')
def test_model_asking_for(context, model, asked):
    """A tm like any other, its manifest declaring `asked` as its `model`, whatever drome builds: drome
    that does not build area 1.6 refuses the field, and the scenario fails there."""
    w = context.world
    w.asked[model] = asked
    w.register_model(model)


@given("the test model \"{model:Name}\" is registered, served over https with a certificate drome's "
       "host trusts")
def test_model_over_https(context, model):
    """A tm behind TLS, its certificate signed by the scenario's test authority, which drome is
    started with as `SSL_CERT_FILE` (issue #128, FS-433; support/tls.py)."""
    tls.serve_https(context.world, model, trusted=True)


@given("\"{model:Name}\" is served over https with a certificate drome's host does not trust")
def model_over_untrusted_https(context, model):
    """The same, with a self-signed certificate (FS-92, FS-434)."""
    w = context.world
    if model not in w.doubles:
        raise AssertionError(f"the scenario registered no test model {model}")
    tls.serve_https(w, model, trusted=False)


def register_m1(w, model, asked):
    """The Model `model` at a test model's endpoint, declaring `asked` as its `model`, or no `model`
    when `asked` is None; drome's answer is kept for the Then. Nothing is sent to the endpoint."""
    w.api  # noqa: B018
    if model not in w.doubles:
        w.doubles[model] = control.model()
    manifest = w.model_manifest(model)
    manifest["spec"].pop("model", None)
    if asked is not None:
        manifest["spec"]["model"] = asked
    w.submit([manifest])


@when('the Model "{model:Name}" is registered with an endpoint and no model to ask for')
def model_with_no_model(context, model):
    """A manifest SCHEMA.yaml refuses as well (test_manifests.py): what FS-415 has drome refuse."""
    register_m1(context.world, model, None)


@when('the Model "{model:Name}" is registered with an endpoint and the model "{asked:Name}"')
def model_with_model(context, model, asked):
    register_m1(context.world, model, asked)


def registered(w):
    if not w.answer:
        raise AssertionError("nothing was registered before this step")
    return w.answer[-1]


@then('the registration is refused, the reason naming the field "{field:Name}"')
def refused_naming_field(context, field):
    """The schema's reason for the missing field: its pointer `/spec`, and the field named, quoted as
    the schema's message quotes it (ARCHITECTURE.md, "drome's API, from area 1.6"), so that a
    refusal for anything else is not taken for it."""
    o = registered(context.world)
    reasons = o.get("reasons") or []
    assert o.get("outcome") == "refused" and reasons, (
        f"drome answered the registration of {o.get('name')} {o.get('outcome')!r}, with the reasons "
        f"{reasons!r}; the scenario expects it refused, with a reason")
    texts = [r if isinstance(r, str) else json.dumps(r, ensure_ascii=False) for r in reasons]
    named = [t for t in texts if t.split(": ", 1)[0] == "/spec"
             and (f'"{field}"' in t or f"'{field}'" in t or f"`{field}`" in t)]
    assert named, (f"drome refused {o.get('name')} with the reasons {reasons!r}, none of which is at "
                   f"/spec naming the field {field!r}")


@then('every request "{model:Name}" received names the model "{asked:Name}"')
def every_request_names(context, model, asked):
    """Every request the test model's double recorded, summaries among them: its body's `model`
    is `asked`, exactly, and so never the Model's own name."""
    w = context.world
    if model not in w.doubles:
        raise AssertionError(f"{model} is not a test model of this scenario")
    got = w.doubles[model].received()
    if not got:
        raise AssertionError(f"{model} received no request")
    wrong = [(e.get("n"), (e.get("body") or {}).get("model") if isinstance(e.get("body"), dict) else None)
             for e in got if not isinstance(e.get("body"), dict) or e["body"].get("model") != asked]
    assert not wrong, (f"of the {len(got)} requests {model} received, {len(wrong)} do not name the model "
                       f"{asked!r}; (request, model) {wrong[:10]}")


# --- fixes-7: a Model without tool calls (FS-510, BS-466, BS-467)

NO_TOOL_CALLS_JOB = "j1"  # BS-467's job, which the scenario does not name


@given('the test model "{model:Name}" is registered without tool calls')
def test_model_without_tool_calls(context, model):
    """A tm like any other, its Model declaring `toolCalls: false` (ARCHITECTURE.md, "drome's API,
    for fixes-7", "For the test session"). A drome that does not know the field refuses the Model,
    and the scenario fails there."""
    w = context.world
    w.no_tool_calls.add(model)
    w.register_model(model)


@then('no request "{model:Name}" received carries tools or a tool choice')
def no_request_carries_tools(context, model):
    """Every request the test model's double recorded, summaries among them: its body has neither
    a `tools` nor a `tool_choice` member, empty or not. At least one request was received."""
    w = context.world
    if model not in w.doubles:
        raise AssertionError(f"{model} is not a test model of this scenario")
    got = w.doubles[model].received()
    if not got:
        raise AssertionError(f"{model} received no request")
    wrong = [(e.get("n"), sorted(k for k in ("tools", "tool_choice") if k in e["body"]))
             for e in got if isinstance(e.get("body"), dict)
             and ("tools" in e["body"] or "tool_choice" in e["body"])]
    assert not wrong, (f"of the {len(got)} requests {model} received, {len(wrong)} carry tools or a "
                       f"tool choice; (request, members) {wrong[:10]}")


def submit_needing_tool_call(w, node, model, tools=(), extra=None):
    """BS-467's job: one node, `node`, an agent on `model` with `tools` and the fields `extra`,
    submitted as area 1.8's BS-397 submits its own; drome's answer is kept for the Then, and an
    admitted job runs until its node ends."""
    if model not in w.models:
        raise AssertionError(f"{model} is not a test model of this scenario")
    missing = [t for t in tools if t not in w.classes]
    if missing:
        raise AssertionError(f"the scenario registered no tool {missing}")
    w.job_name = w.job_name or NO_TOOL_CALLS_JOB
    w.node_name = node
    w.node = {"kind": "derivation", "tools": list(tools), "model": model}
    w.node.update(extra or {})
    w.complete_nodes()
    w.script_model()
    got = w.submit([w.job_manifest()])[0]
    w.no_tool_calls_answer = got
    w.job_id = got.get("job") if got.get("outcome") == "admitted" else None
    if w.job_id:
        w.on_admitted(w.api)
        w.settle()


@when('a job whose node "{node:Name}" has "{model:Name}" as its model and is granted the tool '
      '"{tool:Name}" is submitted')
def job_on_model_granted(context, node, model, tool):
    submit_needing_tool_call(context.world, node, model, tools=[tool])


@when('a job whose node "{node:Name}" has "{model:Name}" as its model and appends to "{name:Name}" '
      'is submitted')
def job_on_model_appending(context, node, model, name):
    """An effect node declaring `appendsTo` (ARCHITECTURE.md, "drome's API, for fixes-7", "For the
    test session"), granted no tool."""
    w = context.world
    if name not in w.datasets:
        raise AssertionError(f"the scenario registered no Dataset {name}")
    submit_needing_tool_call(w, node, model,
                             extra={"kind": "effect", "touches": "effect", "appendsTo": name})


@when('a job whose node "{node:Name}" has "{model:Name}" in its escalation pool after "{first:Name}" '
      'and is granted the tool "{tool:Name}" is submitted')
def job_with_model_in_pool(context, node, model, first, tool):
    """The node runs on `first`, its escalation pool `first` and then `model` (FS-100)."""
    w = context.world
    if model not in w.models:
        raise AssertionError(f"{model} is not a test model of this scenario")
    submit_needing_tool_call(w, node, first, tools=[tool],
                             extra={"recovery": {"capability": {"pool": [first, model]}}})


@then('it is refused, the reason naming "{node:Name}", "{model:Name}" and "{field:Name}"')
def refused_naming_three(context, node, model, field):
    """The job is refused with no job id, and one of its reasons names the node, the Model and the
    field together, read as area 5.1's refusals are: the reasons as drome gives them, as text."""
    w = context.world
    o = w.no_tool_calls_answer
    if o is None:
        raise AssertionError("no job was submitted before this step")
    reasons = o.get("reasons") or []
    assert o.get("outcome") == "refused" and reasons and not o.get("job"), (
        f"drome answered the job {o.get('outcome')!r}, with the reasons {reasons!r}; the scenario "
        f"expects it refused, the reason naming {node}, {model} and {field}")
    texts = [r if isinstance(r, str) else json.dumps(r, ensure_ascii=False) for r in reasons]
    named = [t for t in texts if node in t and model in t and field in t]
    assert named, (f"drome refused the job with the reasons {reasons!r}, none of which names {node}, "
                   f"{model} and {field} together")

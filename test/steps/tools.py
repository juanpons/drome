# SPDX-License-Identifier: Apache-2.0
"""Tools as their manifests declare them: class, compensation, target argument, credential; and
the secrets a credential names."""
import json
import secrets
import string
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from doubles import images, sandbox  # noqa: E402
from support import types  # noqa: E402,F401

RESTORE = "probe-restore"


def compensation(w, how):
    """The compensation a step names, as the Tool manifest's field: None removes it."""
    if how == "none":
        return {"reason": "a test tool: what it does cannot be undone"}
    if how is None:
        return None
    if how not in w.classes:
        # The compensating tool must exist: admission checks a reference (SCHEMA.yaml).
        w.add_tool(how, "acts", {"compensation": compensation(w, "none")})
    return {"tool": how, "reason": "restores what the act changed"}


@given('the tool "{tool:Name}" of class "{cls:Name}" is registered')
def tool_registered(context, tool, cls):
    context.world.add_tool(tool, cls)


@given('the tool "{tool:Name}" of class "{cls:Name}" is registered, served by an MCP server that '
       'annotates it read-only and non-destructive')
def tool_registered_annotated(context, tool, cls):
    w = context.world
    w.add_tool(tool, cls, register=False)
    w.doubles[tool].control("annotations", {"readOnlyHint": True, "destructiveHint": False})
    w.register_tool(tool)


@given('the tool "{tool:Name}" with no class is registered')
def tool_registered_unclassed(context, tool):
    context.world.add_tool(tool, None)


@given('the tool "{tool:Name}" of class "{cls:Name}" is registered at another endpoint, with no '
       'credential')
def tool_registered_elsewhere(context, tool, cls):
    """A double of its own is an endpoint of its own; no credential is set on it."""
    w = context.world
    w.add_tool(tool, cls)
    others = {d.endpoint for t, d in w.doubles.items() if t != tool and hasattr(d, "endpoint")}
    assert w.doubles[tool].endpoint not in others, f"{tool} shares an endpoint"


# --- compensation (FS-41, FS-42)


def acts_with_compensation(context, tool, cls, how, expect):
    w = context.world
    w.classes[tool] = cls
    settings = {"compensation": compensation(w, how)}
    w.add_tool(tool, cls, settings, register=False)
    manifest = w.tool_manifest(tool)
    if expect:
        w.apply([manifest])
    else:
        w.submit([manifest])


@given('the tool "{tool:Name}" of class "{cls:Name}" is registered with the compensating tool '
       '"{comp:Name}"')
def given_compensating(context, tool, cls, comp):
    acts_with_compensation(context, tool, cls, comp, True)


@given('the tool "{tool:Name}" of class "{cls:Name}" is registered with compensation "none" and a '
       'reason')
def given_no_compensation_with_reason(context, tool, cls):
    acts_with_compensation(context, tool, cls, "none", True)


@when('the tool "{tool:Name}" of class "{cls:Name}" is registered with the compensating tool '
      '"{comp:Name}"')
def when_compensating(context, tool, cls, comp):
    acts_with_compensation(context, tool, cls, comp, False)


@when('the tool "{tool:Name}" of class "{cls:Name}" is registered with compensation "none" and a '
      'reason')
def when_no_compensation_with_reason(context, tool, cls):
    acts_with_compensation(context, tool, cls, "none", False)


@when('the tool "{tool:Name}" of class "{cls:Name}" is registered with no compensation declared')
def when_no_compensation(context, tool, cls):
    """A manifest SCHEMA.yaml refuses as well (test_manifests.py): what FS-41 has drome refuse."""
    acts_with_compensation(context, tool, cls, None, False)


@when('the tool "{tool:Name}" of class "{cls:Name}" is registered with compensation "none" and a '
      'reason, and no risk class')
def when_no_risk_class(context, tool, cls):
    """A manifest SCHEMA.yaml refuses as well (test_manifests.py): what FS-353 has drome refuse.
    The refusal names the field it lacks, so that a refusal for anything else is not taken for
    it."""
    w = context.world
    w.registration_names.append("riskClass")
    w.add_tool(tool, cls, {"compensation": compensation(w, "none"), "riskClass": None},
               register=False)
    w.submit([w.tool_manifest(tool)])


def registration(w):
    if not w.answer:
        raise AssertionError("nothing was registered before this step")
    return w.answer[-1]


@then("the registration is accepted")
def registration_accepted(context):
    o = registration(context.world)
    assert o.get("outcome") == "registered", (
        f"drome answered the registration of {o.get('name')} {o.get('outcome')!r}: {o.get('reasons')}")


@then("the registration is refused")
def registration_refused(context):
    o = registration(context.world)
    assert o.get("outcome") == "refused" and o.get("reasons"), (
        f"drome answered the registration of {o.get('name')} {o.get('outcome')!r}, with the "
        f"reasons {o.get('reasons')!r}; the scenario expects it refused, with a reason")
    # A Check refused for half a measurement names the field it lacks (ARCHITECTURE.md, "drome's
    # API, from area 3.3"), so that a refusal for anything else is not taken for it.
    text = json.dumps(o.get("reasons"), ensure_ascii=False)
    missing = [n for n in context.world.registration_names if n not in text]
    assert not missing, (f"drome refused {o.get('name')} with the reasons {o.get('reasons')!r}, "
                         f"which do not name {missing}")


# --- target arguments (FS-39, FS-40)


@given('"{tool:Name}" names "{arg:Name}" as its target argument')
def names_target_arg(context, tool, arg):
    w = context.world
    if tool not in w.classes:
        raise AssertionError(f"{tool} was never registered")
    w.settings.setdefault(tool, {})["targetArg"] = arg
    w.register_tool(tool)


@given('"{tool:Name}" names no target argument')
def names_no_target_arg(context, tool):
    w = context.world
    if tool not in w.classes:
        raise AssertionError(f"{tool} was never registered")
    had = w.settings.setdefault(tool, {}).get("targetArg")
    w.settings[tool]["targetArg"] = None
    if had:
        w.register_tool(tool)


# --- risk classes (FS-942)


@given('the tool "{tool:Name}" of class "{cls:Name}" and risk class "{risk:Name}" is registered')
def tool_with_risk_class(context, tool, cls, risk):
    """Registered, or registered again if the Background did, with `risk` as its `riskClass` and the
    harness's compensation (World.tool_manifest)."""
    context.world.add_tool(tool, cls, {"riskClass": risk})


# --- secrets and credentials (FS-56 to FS-61)


@given('the secret "{name:Name}" version {version:d} holds a random 64-character value')
def secret_holds(context, name, version):
    w = context.world
    alphabet = string.ascii_letters + string.digits
    value = "".join(secrets.choice(alphabet) for _ in range(64))
    w.values[name] = value
    w.apply([{"apiVersion": "drome/v0", "kind": "Secret",
              "metadata": {"name": name, "version": version}, "spec": {"value": value}}])


@given('"{tool:Name}" is registered with the credential "{secret:Name}"')
def registered_with_credential(context, tool, secret):
    w = context.world
    if tool not in w.classes:
        raise AssertionError(f"{tool} was never registered")
    if secret not in w.values:
        raise AssertionError(f"the scenario declared no secret {secret}")
    w.settings.setdefault(tool, {})["credential"] = secret
    w.register_tool(tool)


# --- a sandbox tool that runs scripts (FS-49, FS-50, FS-375)


@given('the tool "{tool:Name}" of class "sandbox" runs scripts in the image "{image}"')
def sandbox_runs_scripts(context, tool, image):
    """The image is built here under the name the step gives, holding busybox and `unit`; the
    tool's command runs the "script" of each call's arguments."""
    w = context.world
    w.api  # noqa: B018
    try:
        images.script_image(image)
    except (images.Unavailable, sandbox.Unavailable) as e:
        raise AssertionError(f"the image {image} cannot be built on this host: {e}")
    w.sandboxes[tool] = {"image": image, "command": list(images.SCRIPT_COMMAND)}
    w.watch_execs()
    w.add_tool(tool, "sandbox")

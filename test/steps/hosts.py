# SPDX-License-Identifier: Apache-2.0
"""A session reads drome's hosts (BEHAVIOUR-SPECS.md, 5.20, BS-579; ARCHITECTURE.md, "drome's API, from
area 5.20", "`hosts` and `drome hosts`"): the MCP tool `hosts` and the command `drome hosts` each
give what `GET /v0/hosts` gives.

- **"drome runs as the host h1 with one GPU of kind arc and its test facts"** starts the
  scenario's drome again with `--host-name h1`, `--host-resources` declaring one GPU of kind `arc`
  on area 7.3's stand-in device, and area 7.6's seam `--test-gpu-facts` giving `arc` area 7.6's
  test facts, its Background's: driver `xe`, kernel `6.8.0-test`, vendor `0x8086`, device `0x7d55`.
- **"owner calls hosts and runs drome hosts"**: the tool called with no arguments through `drome
  mcp` started as the owner (support/skills.py, Session), then `drome --socket <s> hosts` run as the
  owner, then `hosts()` (GET /v0/hosts) read just after, with nothing running between, so what is
  free is the same in all three. The tool's result is its first text part; the command's output its
  standard output.
- **The CLI's usage text** is what `drome` prints with no arguments (support/skills.py, usage).
- **A step fails as not implemented** until drome's build lists area 5.20, whenever a surface does
  not answer as the area has it.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import frontdoor  # noqa: E402
from support import gpu_probes as gp  # noqa: E402
from support import outside as oa  # noqa: E402
from support import resources as rs  # noqa: E402
from support import skills as sk  # noqa: E402
from support import types  # noqa: E402,F401
from support.process import supports  # noqa: E402

AREA = "5.20"
FACTS = {"driver": "xe", "kernel": "6.8.0-test", "vendor": "0x8086", "device": "0x7d55"}


def state(w):
    return w.proj.setdefault("hosts", {})


def not_built(w):
    return "" if AREA in w.areas_built() else (
        "not implemented: drome's build does not list area 5.20, a skill for training a model, "
        "which adds the tool hosts and drome hosts; ")


@given('drome runs as the host "{host:Name}" with one GPU of kind "{kind:Name}" and its test facts')
def runs_as_host(context, host, kind):
    w = context.world
    rs.require(w)
    gp.require(w)
    for flag in ("--host-name", "--host-resources", "--test-gpu-facts"):
        if not supports(w.drome.bin, flag):
            raise AssertionError(f"not implemented: drome serve takes no {flag}")
    _, devices = rs.gpu()
    doc = rs.inventory()
    doc["gpus"] = [{"kind": kind, "devices": list(devices)}]
    inventory, facts = w.tmp / "host-resources-hosts.json", w.tmp / "gpu-facts-hosts.json"
    inventory.write_text(json.dumps(doc), encoding="utf-8")
    facts.write_text(json.dumps({kind: dict(FACTS)}), encoding="utf-8")
    state(w).update(host=host, kind=kind)
    w.serve_with(["--host-name", host, "--host-resources", str(inventory), "--test-gpu-facts", str(facts)]
                 + rs.fixed_memory(w, doc))


@when('"{who:Name}" calls "{tool:Name}" and runs "drome {command:Name}"')
def calls_and_runs(context, who, tool, command):
    w = context.world
    if (who, tool, command) != (oa.OWNER, "hosts", "hosts"):
        raise AssertionError(f"the scenario's owner calls hosts and runs drome hosts, not {who}, {tool} "
                             f"and drome {command}")
    w.api  # noqa: B018 - drome is there, or the step fails as it does
    s = state(w)
    with sk.Session(w, who) as server:
        s["tools"] = dict(server.tools or {})
        s["tool"] = server.call(tool, {}) if tool in s["tools"] else None
    s["cli"] = frontdoor.cli(oa.prefix(w, who), w.drome.socket, command)
    s["api"] = w.api.hosts()


def read(w):
    s = state(w)
    if "api" not in s:
        raise AssertionError("the hosts were not read through the tool and the command before this step")
    return s


def answers(w):
    """[(what, its JSON)] of the tool's result and the command's output, or an AssertionError
    saying which did not answer."""
    s = read(w)
    problems, out = [], []
    tool = s["tool"]
    if tool is None:
        problems.append(f"the MCP server offers no tool hosts; it offers {sorted(s['tools'])}")
    elif tool["isError"] or tool["json"] is None:
        problems.append(f"the tool hosts answered {tool['text'][-300:]!r}")
    else:
        out.append(("the tool's result", tool["json"]))
    cli = s["cli"]
    try:
        doc = json.loads(cli.get("stdout") or "")
    except ValueError:
        doc = None
    if doc is None:
        problems.append(f"`drome hosts` exited {cli.get('status')} and printed "
                        f"{(cli.get('stdout') or '').strip()[-300:]!r}, {(cli.get('stderr') or '').strip()[-300:]!r}")
    else:
        out.append(("the command's output", doc))
    if problems:
        raise AssertionError(f"{not_built(w)}" + "; ".join(problems))
    return out


@then('the tool\'s result and the command\'s output each parse as JSON equal to what "GET /v0/hosts" gives')
def equal_to_api(context):
    w = context.world
    want = read(w)["api"]
    problems = [f"{what} is {json.dumps(doc)[:400]}" for what, doc in answers(w) if doc != want]
    assert not problems, f"GET /v0/hosts gives {json.dumps(want)[:400]}, and " + "; ".join(problems)


@then('they name the host "{host:Name}" with its "{cpus:Name}", its "{memory:Name}", one GPU of kind '
      '"{kind:Name}" with its four facts, and what is free')
def they_name(context, host, cpus, memory, kind):
    w = context.world
    problems = []
    for what, doc in answers(w):
        hosts = (doc or {}).get("hosts") if isinstance(doc, dict) else None
        found = [h for h in hosts or [] if isinstance(h, dict) and h.get("name") == host]
        if not found:
            problems.append(f"{what} names no host {host}: {json.dumps(doc)[:300]}")
            continue
        h = found[0]
        problems += [f"{what} gives {host} no number {k}" for k in (cpus, memory)
                     if not isinstance(h.get(k), (int, float)) or isinstance(h.get(k), bool)]
        gpus = h.get("gpus") or []
        if len(gpus) != 1 or not isinstance(gpus[0], dict) or gpus[0].get("kind") != kind:
            problems.append(f"{what} gives {host} the GPUs {gpus}, not one of kind {kind}")
        elif gpus[0].get("facts") != FACTS:
            problems.append(f"{what} gives its GPU the facts {gpus[0].get('facts')!r}, not {FACTS}")
        if not isinstance(h.get("free"), dict):
            problems.append(f"{what} gives {host} no free: {h}")
    assert not problems, "; ".join(problems)


@then('the tool "{tool:Name}" is in the MCP server\'s tool list with no required argument')
def tool_listed(context, tool):
    w = context.world
    tools = read(w)["tools"]
    if tool not in tools:
        raise AssertionError(f"{not_built(w)}the MCP server's tools/list does not list {tool}: it lists "
                             f"{sorted(tools)}")
    required = (tools[tool].get("inputSchema") or {}).get("required") or []
    assert not required, f"the MCP tool {tool} requires the arguments {required}"


@then('"drome {command:Name}" is in the CLI\'s usage text and exited {n:d}')
def in_usage_exited(context, command, n):
    w = context.world
    cli = read(w)["cli"]
    usage = sk.usage(w)
    problems = [] if sk.in_usage(f"drome {command}", usage) else [
        f"`drome`'s usage does not name drome {command}: {usage.strip()[-600:]!r}"]
    if cli.get("status") != n:
        problems.append(f"`drome {command}` exited {cli.get('status')}, not {n}: "
                        f"{(cli.get('stderr') or '').strip()[-300:]!r}")
    assert not problems, f"{not_built(w)}" + "; ".join(problems)

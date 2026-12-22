# SPDX-License-Identifier: Apache-2.0
"""Sample manifests against specs/SCHEMA.yaml: each must validate, or fail, as its expectation says."""
import copy
import yaml
from jsonschema import Draft202012Validator

from pathlib import Path

SPECS = Path(__file__).resolve().parents[3] / "specs"

schema = yaml.safe_load(open(str(SPECS / "SCHEMA.yaml"), encoding="utf-8"))
Draft202012Validator.check_schema(schema)
v = Draft202012Validator(schema)


CALL_FIELDS = ("class", "riskClass", "idempotencyKey", "targetArg", "compensation", "description", "parameters")


def one_call(spec):
    """A server Tool's sample, written with a call's fields beside its server's, as one call `t`.

    Area 11.1: a Tool that names an mcp:// endpoint or a `server` lists `calls`, and what differs
    between calls is each call's. The samples below keep the flat form they were written in and
    are read as a Tool listing the one call `t`; a sample that gives `calls`, and drome's own
    Tools, are left as they are. RAW() keeps a server Tool's sample exactly as written.
    """
    server = "server" in spec or str(spec.get("endpoint", "")).startswith("mcp://")
    if not server or "calls" in spec:
        return spec
    spec = dict(spec)
    spec["calls"] = {"t": {k: spec.pop(k) for k in CALL_FIELDS if k in spec}}
    return spec


def M(kind, spec, name="x"):
    if kind == "Tool":
        spec = one_call(spec)
    return {"apiVersion": "drome/v0", "kind": kind, "metadata": {"name": name, "version": 1}, "spec": spec}


def RAW(spec):
    return {"apiVersion": "drome/v0", "kind": "Tool", "metadata": {"name": "x", "version": 1}, "spec": spec}


def J(spec, bare=False):
    """A Job manifest; unless bare, with a minimal acceptance contract and budget (section 5)."""
    spec = dict(spec)
    if not bare:
        spec.setdefault("accepts", {"checks": ["chk-accept"]})
        spec.setdefault("result", "n1")
        spec.setdefault("budget", {"costCapUsd": 1.0, "deadlineSeconds": 3600})
    return M("Job", spec)


def with_(d, **kw):
    d = copy.deepcopy(d)
    d.update(kw)
    return d


def without(d, k):
    d = copy.deepcopy(d)
    d.pop(k)
    return d


agent = {"name": "n1", "executes": "agent", "instructions": "i", "task": "t", "model": "tm@1",
         "tools": ["probe-reads"], "output": {"schema": {"type": "object"}, "strength": "schema"},
         "context": {"budget": 8000},
         "recovery": {"transient": {"retries": 2, "backoffSeconds": 2},
                      "capability": {"pool": ["m1", "m2"], "maxEscalations": 1}, "seeFailure": True},
         "budget": {"costCapUsd": 0.5},
         "approval": {"mode": "preApproved", "tools": ["probe-acts"], "targets": ["rig-01"], "count": 2}}
prog = {"name": "p1", "executes": "program", "program": {"image": "trainer:3", "command": ["python", "x.py"]},
        "output": {"checks": ["builds"], "strength": "executable"}}
fuse = with_(prog, name="f1", graphRole="fuse", fuse={"of": "w1", "mode": "select", "checks": ["chk-schema"], "judge": "tj"})
run = {"image": "checks:1", "command": ["./schema"]}
role = M("Role", {})

none = {"reason": "cannot be undone"}
cases = [
    # A Tool is a server (area 11.1)
    ("server tool listing two calls", RAW({"endpoint": "mcp://h/t", "credential": "k", "calls": {
        "read": {"class": "reads"},
        "write": {"class": "acts", "riskClass": "change-device", "compensation": none, "targetArg": "device",
                  "idempotencyKey": "supported", "description": "Writes.", "parameters": {"type": "object"},
                  "timeoutSeconds": 5}}}), True),
    ("endpoint tool with no calls", RAW({"endpoint": "mcp://h/t"}), False),
    ("started tool with empty calls", RAW({"server": {"image": "t:1", "command": ["serve"]}, "calls": {}}), False),
    ("ssh tool with a call", RAW({"endpoint": "drome:ssh", "class": "reads", "credential": "k1",
        "ssh": {"hosts": [{"name": "r", "address": "10.0.0.1", "user": "root", "hostKey": "ssh-ed25519 AAAA"}]},
        "calls": {"run": {"class": "reads"}}}), False),
    ("sandbox tool with a call", RAW({"class": "sandbox", "sandbox": {"image": "s:1", "command": ["run"]},
        "calls": {"run": {"class": "reads"}}}), False),
    ("class beside calls", RAW({"endpoint": "mcp://h/t", "class": "reads", "calls": {"read": {"class": "reads"}}}), False),
    ("riskClass beside calls", RAW({"endpoint": "mcp://h/t", "riskClass": "spend", "calls": {"read": {"class": "reads"}}}), False),
    ("idempotencyKey beside calls", RAW({"endpoint": "mcp://h/t", "idempotencyKey": "supported", "calls": {"read": {"class": "reads"}}}), False),
    ("targetArg beside calls", RAW({"endpoint": "mcp://h/t", "targetArg": "device", "calls": {"read": {"class": "reads"}}}), False),
    ("compensation beside calls", RAW({"endpoint": "mcp://h/t", "compensation": none, "calls": {"read": {"class": "reads"}}}), False),
    ("description beside calls", RAW({"endpoint": "mcp://h/t", "description": "d", "calls": {"read": {"class": "reads"}}}), False),
    ("parameters beside calls", RAW({"endpoint": "mcp://h/t", "parameters": {"type": "object"}, "calls": {"read": {"class": "reads"}}}), False),
    ("acts call with no compensation", RAW({"endpoint": "mcp://h/t", "calls": {"w": {"class": "acts", "riskClass": "spend"}}}), False),
    ("acts call with no risk class", RAW({"endpoint": "mcp://h/t", "calls": {"w": {"class": "acts", "compensation": none}}}), False),
    ("unclassed call with neither", RAW({"endpoint": "mcp://h/t", "calls": {"w": {}}}), False),
    ("unclassed call with both", RAW({"endpoint": "mcp://h/t", "calls": {"w": {"riskClass": "spend", "compensation": none}}}), True),
    ("sandbox call", RAW({"endpoint": "mcp://h/t", "calls": {"w": {"class": "sandbox"}}}), False),
    ("call named with a dot", RAW({"endpoint": "mcp://h/t", "calls": {"a.b": {"class": "reads"}}}), False),
    ("call named with a space", RAW({"endpoint": "mcp://h/t", "calls": {"a b": {"class": "reads"}}}), False),
    ("call named with capitals", RAW({"endpoint": "mcp://h/t", "calls": {"read_All-2": {"class": "reads"}}}), True),
    ("call compensated by a call", RAW({"endpoint": "mcp://h/t", "calls": {"w": {"class": "acts", "riskClass": "spend",
        "compensation": {"tool": "kit@2.undo", "reason": "undoes it"}}}}), True),
    ("unknown call field", RAW({"endpoint": "mcp://h/t", "calls": {"read": {"class": "reads", "source": {}}}}), False),
    ("kept tool", RAW({"server": {"image": "t:1", "command": ["serve"], "keep": True, "stateMiB": 16},
        "resources": {"cpus": 1, "memoryMiB": 256}, "calls": {"read": {"class": "reads"}}}), True),
    ("kept tool with a state key", RAW({"server": {"image": "t:1", "command": ["serve"], "keep": True, "stateMiB": 16,
        "stateKey": ["x"]}, "calls": {"read": {"class": "reads"}}}), False),
    ("kept endpoint tool", RAW({"endpoint": "mcp://h/t", "server": {"image": "t:1", "command": ["serve"], "keep": True},
        "calls": {"read": {"class": "reads"}}}), False),
    ("keep that is no boolean", RAW({"server": {"image": "t:1", "command": ["serve"], "keep": "yes"},
        "calls": {"read": {"class": "reads"}}}), False),
    ("node granted a call", J({"nodes": [with_(agent, tools=["kit.read", "shared/kit@2.write", "probe-reads"])]}), True),
    ("node granted a call with a bad name", J({"nodes": [with_(agent, tools=["kit.a.b"])]}), False),
    # Envelope
    ("status declared", dict(M("Tool", {"endpoint": "mcp://h/t", "class": "reads"}), status={}), False),
    ("version 0", dict(role, metadata={"name": "r", "version": 0}), False),
    ("unknown kind", M("Widget", {}), False),
    ("wrong apiVersion", dict(role, apiVersion="drome/v1"), False),
    ("no apiVersion", {k: val for k, val in role.items() if k != "apiVersion"}, False),
    ("role with an unknown field", M("Role", {"anything": 1}), False),
    # Role and Template (8.1, 8.2)
    ("role", M("Role", {"description": "Reviews a patch", "instructions": "i", "model": "tm",
                        "tools": ["probe-reads"], "output": {"schema": {}, "strength": "schema"}}), True),
    ("role with a task", M("Role", {"instructions": "i", "task": "t"}), False),
    ("role with a place in the graph", M("Role", {"instructions": "i", "graphRole": "check"}), False),
    ("node naming a role, with its task alone", J({"nodes": [{"name": "n1", "executes": "agent", "role": "reviewer@1",
                                                               "task": "t"}]}), True),
    ("agent with neither role nor model", J({"nodes": [{"name": "n1", "executes": "agent", "instructions": "i",
                                                         "task": "t", "output": {"schema": {}}}]}), False),
    ("program naming a role", J({"nodes": [with_(prog, role="reviewer")]}), False),
    ("template", M("Template", {"params": {"spec": {"type": "string"}, "cap": {"type": "number", "default": 1}},
                                "job": {"nodes": [{"name": "n1"}], "budget": {"costCapUsd": "${cap}"}}}), True),
    ("template without a job", M("Template", {"params": {}}), False),
    ("template parameter of an unknown type", M("Template", {"params": {"d": {"type": "date"}}, "job": {}}), False),
    ("job naming a template", M("Job", {"template": "price-survey@1", "params": {"spec": "srv-1", "cap": 2}}), True),
    ("job naming a template, its policy its own", M("Job", {"template": "price-survey", "policy": "p1"}), True),
    ("params without a template", M("Job", {"params": {"spec": "srv-1"}, "nodes": [prog], "result": "p1",
        "accepts": {"person": True}, "budget": {"costCapUsd": 1, "deadlineSeconds": 60}}), False),
    ("schedule of a template", M("Schedule", {"trigger": {"manual": True}, "budget": {"perPeriodUsd": 5, "periodSeconds": 86400},
                                              "job": {"template": "price-survey", "params": {"spec": "srv-1"}}}), True),
    # Conversation (9.1)
    ("conversation", M("Conversation", {"description": "Price notes", "labels": {"confidentiality": {"level": "internal"},
                                                                                 "use": [], "integrity": "trusted"}}), True),
    ("bare conversation", M("Conversation", {}), True),
    # Areas 10.10 and 10.11, OQ-73: a Conversation held by an agora drome did not start.
    ("conversation at an agora", M("Conversation", {"endpoint": "mcp://h:1/mcp", "credential": "agora-token", "outside": True}), True),
    ("conversation outside with no agora", M("Conversation", {"outside": True}), False),
    ("conversation with a credential and no agora", M("Conversation", {"credential": "agora-token"}), False),
    ("conversation at an agora that is no MCP endpoint", M("Conversation", {"endpoint": "http://h/x"}), False),
    ("conversation with members", M("Conversation", {"members": ["n1"]}), False),
    ("node joining a conversation", J({"nodes": [with_(agent, agora=["c1"])]}), True),
    ("node joining no conversation", J({"nodes": [with_(agent, agora=[])]}), False),
    ("node joining by version", J({"nodes": [with_(agent, agora=["c1@1"])]}), False),
    # Tool (1.2, 2.5, 4.2)
    ("acts tool, full", M("Tool", {"endpoint": "mcp://h/t", "class": "acts", "credential": "mail-key@2", "targetArg": "device",
                                   "riskClass": "delete", "compensation": {"tool": "restore", "reason": "puts it back"}}), True),
    ("acts tool, compensation none", M("Tool", {"endpoint": "mcp://h/t", "class": "acts", "riskClass": "send-outside",
                                                "compensation": {"reason": "a sent mail cannot be recalled"}}), True),
    ("acts tool without a risk class", M("Tool", {"endpoint": "mcp://h/t", "class": "acts",
                                                 "compensation": {"reason": "r"}}), False),
    ("acts tool without compensation", M("Tool", {"endpoint": "mcp://h/t", "class": "acts"}), False),
    ("unclassed tool without compensation", M("Tool", {"endpoint": "mcp://h/t"}), False),
    ("reads tool without compensation", M("Tool", {"endpoint": "mcp://h/t", "class": "reads"}), True),
    ("compensation without reason", M("Tool", {"endpoint": "mcp://h/t", "class": "acts", "compensation": {"tool": "r"}}), False),
    ("bad class", M("Tool", {"endpoint": "mcp://h/t", "class": "write"}), False),
    ("unknown tool field", M("Tool", {"endpoint": "mcp://h/t", "class": "reads", "retries": 3}), False),
    ("tool with a source", M("Tool", {"endpoint": "mcp://h/t", "class": "reads", "source": {"integrity": "untrusted"}}), True),
    # Area 1.13, OQ-65: a Tool's description and parameters.
    ("tool with a definition", M("Tool", {"endpoint": "mcp://h/t", "class": "reads", "description": "Reads one probe.",
                                          "parameters": {"type": "object", "properties": {"id": {"type": "string"}}}}), True),
    ("tool with an empty description", M("Tool", {"endpoint": "mcp://h/t", "class": "reads", "description": ""}), False),
    # Area 1.14, OQ-63: drome's ssh Tool.
    ("ssh tool", M("Tool", {"endpoint": "drome:ssh", "class": "reads", "credential": "k1", "description": "The UC1 router.",
                            "ssh": {"hosts": [{"name": "h1", "address": "192.168.122.10", "user": "root",
                                               "hostKey": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIA"}]}}), True),
    ("acting ssh tool with a compensation command", M("Tool", {"endpoint": "drome:ssh", "class": "acts", "riskClass": "change-device",
        "compensation": {"command": "revert", "reason": "restores the snapshot"},
        "ssh": {"hosts": [{"name": "h1", "address": "h1.lan", "port": 2222, "user": "t", "hostKey": "ssh-rsa AAAAB3"}]}}), True),
    ("ssh tool without hosts", M("Tool", {"endpoint": "drome:ssh", "class": "reads"}), False),
    ("ssh tool of class sandbox", M("Tool", {"endpoint": "drome:ssh", "class": "sandbox",
        "ssh": {"hosts": [{"name": "h1", "address": "a", "user": "t", "hostKey": "ssh-rsa AAAAB3"}]}}), False),
    ("ssh tool declaring parameters", M("Tool", {"endpoint": "drome:ssh", "class": "reads", "parameters": {"type": "object"},
        "ssh": {"hosts": [{"name": "h1", "address": "a", "user": "t", "hostKey": "ssh-rsa AAAAB3"}]}}), False),
    ("ssh hosts on an mcp tool", M("Tool", {"endpoint": "mcp://h/t", "class": "reads",
        "ssh": {"hosts": [{"name": "h1", "address": "a", "user": "t", "hostKey": "ssh-rsa AAAAB3"}]}}), False),
    ("ssh host without a key", M("Tool", {"endpoint": "drome:ssh", "class": "reads",
        "ssh": {"hosts": [{"name": "h1", "address": "a", "user": "t"}]}}), False),
    # Area 1.15, OQ-64: drome's VM sandbox.
    ("vm sandbox", M("Tool", {"class": "sandbox", "vm": {"disk": "a" * 64, "ports": [22, 80], "kvm": True}}), True),
    ("vm sandbox with a fixed address", M("Tool", {"class": "sandbox", "vm": {"disk": "a" * 64, "address": "192.168.1.1"}}), True),
    ("vm sandbox with a bad address", M("Tool", {"class": "sandbox", "vm": {"disk": "a" * 64, "address": "192.168.1.300"}}), False),
    ("vm sandbox with an endpoint", M("Tool", {"class": "sandbox", "endpoint": "mcp://h/t", "vm": {"disk": "a" * 64}}), False),
    ("vm sandbox with a container too", M("Tool", {"class": "sandbox", "vm": {"disk": "a" * 64},
                                                   "sandbox": {"image": "i", "command": ["c"]}}), False),
    ("vm sandbox without a disk", M("Tool", {"class": "sandbox", "vm": {"ports": [22]}}), False),
    # Named outputs and amend (areas 2.6, 2.7)
    ("named outputs", J({"nodes": [with_(agent, outputs=[
        {"name": "train", "file": "out/train.jsonl", "checks": ["chk-schema"]},
        {"name": "held", "file": "out/held.jsonl",
         "labels": {"confidentiality": {"level": "internal"}}}])]}), True),
    ("named output without a name", J({"nodes": [with_(agent, outputs=[{"file": "a"}])]}), False),
    ("named output with an unknown field", J({"nodes": [with_(agent, outputs=[{"name": "a", "path": "a"}])]}), False),
    ("empty outputs", J({"nodes": [with_(agent, outputs=[])]}), False),
    # Area 2.8: optional named outputs
    ("optional named output", J({"nodes": [with_(prog, outputs=[{"name": "part-1"}, {"name": "part-2", "optional": True}])]}), True),
    ("optional not a boolean", J({"nodes": [with_(prog, outputs=[{"name": "part-1", "optional": "maybe"}])]}), False),
    ("consumer naming an output", J({"nodes": [with_(prog, outputs=[{"name": "train"}]),
        with_(agent, inputs=[{"from": "p1", "output": "train"}])]}), True),
    ("output without from", J({"nodes": [with_(agent, inputs=[{"dataset": "ds", "output": "train"}])]}), False),
    # OQ-70 (fixes-13): which items of a Dataset a reader is given
    ("dataset input with every item", J({"nodes": [with_(agent, inputs=[{"dataset": "ds", "items": "all"}])]}), True),
    ("items without dataset", J({"nodes": [with_(agent, inputs=[{"from": "p1", "items": "all"}])]}), False),
    ("items of an unknown kind", J({"nodes": [with_(agent, inputs=[{"dataset": "ds", "items": "latest"}])]}), False),
    ("amend", J({"nodes": [with_(agent, recovery={"seeFailure": True, "amend": True})]}), True),
    ("amend not a boolean", J({"nodes": [with_(agent, recovery={"amend": "yes"})]}), False),
    # Area 1.17: capability retries on the same model
    ("capability retries", J({"nodes": [with_(agent, recovery={"capability": {"retries": 2, "pool": ["m2"]}})]}), True),
    ("capability retries negative", J({"nodes": [with_(agent, recovery={"capability": {"retries": -1}})]}), False),
    ("policy capability retries", M("Policy", {"recovery": {"maxCapabilityRetries": 3}}), True),
    # Areas 4.9 and 4.10: a node that never asks; a policy trusting the session's responses
    ("node that never asks", J({"nodes": [with_(agent, requests="none")]}), True),
    ("requests of an unknown kind", J({"nodes": [with_(agent, requests="never")]}), False),
    ("policy trusting the session", M("Policy", {"sessionResponses": "trusted"}), True),
    ("policy session responses unknown", M("Policy", {"sessionResponses": "sometimes"}), False),
    ("policy capability retries not a number", M("Policy", {"recovery": {"maxCapabilityRetries": "many"}}), False),
    # Secret, Model
    ("secret", M("Secret", {"value": "s3cr3t"}), True),
    ("model", M("Model", {"endpoint": "https://api.example/v1", "model": "openai/gpt-oss-20b", "contextWindow": 200000,
                          "price": {"inputPerMTok": 3, "outputPerMTok": 15}}), True),
    ("model without price", M("Model", {"endpoint": "https://a/v1", "model": "m", "contextWindow": 1}), False),
    # Area 3.5: how many calls a Model takes at once
    ("model with concurrency", M("Model", {"endpoint": "http://127.0.0.1:8093/v1", "model": "m", "concurrency": 1,
                                           "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), True),
    ("model with concurrency 0", M("Model", {"endpoint": "http://127.0.0.1:8093/v1", "model": "m", "concurrency": 0,
                                             "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), False),
    # Area 1.12, OQ-61: a Model that declares no window takes its server's.
    ("model without a window", M("Model", {"endpoint": "https://a/v1", "model": "m",
                                           "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), True),
    ("model with a window of 0", M("Model", {"endpoint": "https://a/v1", "model": "m", "contextWindow": 0,
                                             "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), False),
    # Area 1.6, OQ-26: an endpoint is asked for a declared model, in whatever form its server names it.
    ("model with an endpoint and no model", M("Model", {"endpoint": "https://a/v1", "contextWindow": 1,
                                                       "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), False),
    ("model asking for an empty model", M("Model", {"endpoint": "https://a/v1", "model": "", "contextWindow": 1,
                                                   "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), False),
    ("model asking for a tagged model", M("Model", {"endpoint": "http://192.168.1.69:11434/v1", "model": "gemma4:e2b-text",
                                                   "contextWindow": 32768, "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), True),
    # area 1.11, OQ-51: Claude Code's wire names its version, and no credential.
    ("model on claude code", M("Model", {"endpoint": "claude-code:", "model": "haiku", "contextWindow": 200000,
        "claudeCode": {"version": "2.1.316"}, "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), True),
    ("model naming its response limit (FS-945)", M("Model", {"endpoint": "https://a/v1", "model": "m", "contextWindow": 1,
        "responseLimit": "max_completion_tokens", "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), True),
    ("model naming an unknown response limit", M("Model", {"endpoint": "https://a/v1", "model": "m", "contextWindow": 1,
        "responseLimit": "n_predict", "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), False),
    ("model on claude code naming a response limit (FS-946)", M("Model", {"endpoint": "claude-code:", "model": "haiku",
        "contextWindow": 1, "claudeCode": {"version": "2.1.316"}, "responseLimit": "max_tokens",
        "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), False),
    ("model on claude code without its version", M("Model", {"endpoint": "claude-code:", "model": "haiku",
        "contextWindow": 1, "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), False),
    ("model on claude code with a credential", M("Model", {"endpoint": "claude-code:", "model": "haiku",
        "contextWindow": 1, "claudeCode": {"version": "2.1.316"}, "credential": "c",
        "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), False),
    ("model on https naming a claude code version", M("Model", {"endpoint": "https://a/v1", "model": "m",
        "contextWindow": 1, "claudeCode": {"version": "2.1.316"}, "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), False),
    # fixes-7, OQ-48: a Model may declare that its server serves no tool calls.
    ("model without tool calls", M("Model", {"endpoint": "https://a/v1", "model": "m", "contextWindow": 1, "toolCalls": False,
                                            "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), True),
    ("model with tool calls as text", M("Model", {"endpoint": "https://a/v1", "model": "m", "contextWindow": 1, "toolCalls": "no",
                                                 "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), False),
    # Policy (1.x, 2.5, 3, 4)
    ("policy, full", M("Policy", {"description": "d", "isolation": "full", "leaseSeconds": 10, "loopThreshold": 3,
                                  "blockLimit": 3, "maxWidth": 4, "candidateRetentionSeconds": 3600,
                                  "reservedForPerson": ["delete"], "useRestrictions": ["evaluation-only"],
                                  "placement": [{"confidentiality": "private", "models": ["ml"], "tools": ["t1"]}],
                                  "context": {"defaultBudget": 8000, "warnFraction": 0.7,
                                              "spill": {"limitBytes": 65536, "headBytes": 4096, "tailBytes": 4096}},
                                  "recovery": {"maxTransientRetries": 2, "maxEscalations": 1, "escalationModels": ["m1"]}}), True),
    ("policy base rules kept", M("Policy", {"baseRules": {"unlabelledArtifacts": "strictest",
                                                         "reservedClasses": ["delete", "spend", "send-outside", "publish"],
                                                         "egress": "task-only"}}), True),
    ("policy base rule unknown", M("Policy", {"baseRules": {"telemetry": "on"}}), False),
    ("policy egress value unknown", M("Policy", {"baseRules": {"egress": "sometimes"}}), False),
    ("policy question defaults and channel", M("Policy", {"questions": {"deadlineSeconds": 3600, "onExpiry": "fail"},
                                                          "notify": "mail-channel"}), True),
    ("policy question defaults without action", M("Policy", {"questions": {"deadlineSeconds": 3600}}), False),
    ("policy default expiry with an answer", M("Policy", {"questions": {"deadlineSeconds": 3600, "onExpiry": "default",
                                                                       "default": "no"}}), True),
    ("policy default expiry without an answer", M("Policy", {"questions": {"deadlineSeconds": 3600,
                                                                          "onExpiry": "default"}}), False),
    ("skill", M("Skill", {"text": "Answer in one sentence."}), True),
    ("skill without text", M("Skill", {}), False),
    ("skill with an unknown field", M("Skill", {"text": "t", "weight": 2}), False),
    ("policy with approvers", M("Policy", {"approvers": ["runner", "tester"]}), True),
    ("policy approver not a name", M("Policy", {"approvers": ["Not A Name"]}), False),
    ("bad placement confidentiality", M("Policy", {"placement": [{"confidentiality": "secret"}]}), False),
    # Dataset (2.5)
    ("dataset with labels", M("Dataset", {"labels": {"confidentiality": {"level": "private", "principal": "p-4711"},
                                                     "use": ["evaluation-only"], "integrity": "trusted"}}), True),
    ("private without principal", M("Dataset", {"labels": {"confidentiality": {"level": "private"}}}), False),
    ("bare dataset", M("Dataset", {}), True),
    # Check (3.3)
    ("check, measured", M("Check", {"runs": run, "falsePositiveRate": 0.02, "validatedCandidates": 4}), True),
    ("check, unvalidated", M("Check", {"runs": run}), True),
    # Review of area 7.3, 2026-10-10: a Check declares resources as a program node does.
    ("check with resources", M("Check", {"runs": run, "resources": {"gpus": 1, "gpuKind": "arc", "memoryMiB": 8192}}), True),
    ("check with a bad resource", M("Check", {"runs": run, "resources": {"gpus": -1}}), False),
    ("check without runs", M("Check", {"falsePositiveRate": 0.02}), False),
    # Area 7.9 (OQ-72): a Check of many cases, judged by one method
    ("check of many cases, judged by its program", M("Check", {"runs": run, "cases": "uc1-cases"}), True),
    ("check judged by a model", M("Check", {"runs": run, "cases": "uc1-cases",
                                            "judge": {"model": "qwen38-27b", "instructions": "i"}}), True),
    ("check judged by the owner", M("Check", {"runs": run, "cases": "uc1-cases", "judge": {"person": "owner"}}), True),
    ("check judged by a model and a person", M("Check", {"runs": run, "judge": {"model": "m", "person": "owner"}}), False),
    ("check judged by someone else", M("Check", {"runs": run, "judge": {"person": "anyone"}}), False),
    ("check judge with instructions alone", M("Check", {"runs": run, "judge": {"instructions": "i"}}), False),
    ("bad false-positive rate", M("Check", {"runs": run, "falsePositiveRate": 1.5}), False),
    ("check, rate without a number", M("Check", {"runs": run, "falsePositiveRate": 0.02}), False),
    ("check, number without a rate", M("Check", {"runs": run, "validatedCandidates": 4}), False),
    # Area 12.1 (OQ-79, 4a): a Check that names a call of a Tool in place of a program
    ("check by a call", M("Check", {"call": {"tool": "judge-tool.verdict", "output": "weights"}}), True),
    ("check by a call, of many cases", M("Check", {"cases": "uc1-cases", "call": {
        "tool": "judge-tool.verdict", "output": "weights", "cases": "cases", "arguments": {"maxTokens": 512},
        "maxRunSeconds": 900}}), True),
    ("check by a call, its cases not given to it", M("Check", {"cases": "uc1-cases", "call": {
        "tool": "judge-tool.verdict", "output": "weights"}}), False),
    ("check by a call, cases argument with no cases", M("Check", {"call": {
        "tool": "judge-tool.verdict", "output": "weights", "cases": "cases"}}), False),
    ("check by a call naming no output", M("Check", {"call": {"tool": "judge-tool.verdict"}}), False),
    ("check by a call and a program", M("Check", {"runs": run, "call": {"tool": "judge-tool.verdict", "output": "w"}}), False),
    ("check by a call, judged by a program", M("Check", {"cases": "uc1-cases", "call": {
        "tool": "judge-tool.verdict", "output": "weights", "cases": "cases"}, "judge": {"program": run},
        "resources": {"cpus": 1}}), True),
    ("check by a call, with resources and no judge program", M("Check", {"call": {
        "tool": "judge-tool.verdict", "output": "weights"}, "resources": {"cpus": 1}}), False),
    ("check by a program, judged by a program", M("Check", {"runs": run, "judge": {"program": run}}), False),
    ("check judged by a program and a model", M("Check", {"call": {"tool": "judge-tool.verdict", "output": "w"},
                                                          "judge": {"program": run, "model": "m"}}), False),
    # Job and node (1.x)
    ("job, agent and program", J({"policy": "p", "nodes": [agent, prog]}), True),
    ("job, no nodes", J({"nodes": []}), False),
    ("node without output", J({"nodes": [without(agent, "output")]}), False),
    ("agent without model", J({"nodes": [without(agent, "model")]}), False),
    ("program with model", J({"nodes": [with_(prog, model="tm")]}), False),
    ("agent with program", J({"nodes": [with_(agent, program={"image": "x", "command": ["x"]})]}), False),
    ("program without image", J({"nodes": [with_(prog, program={"command": ["x"]})]}), False),
    ("preApproved without count", J({"nodes": [with_(agent, approval={"mode": "preApproved", "tools": ["a"]})]}), False),
    ("preApproved by count alone, without targets (FS-943)", J({"nodes": [with_(agent, approval={"mode": "preApproved", "tools": ["a"], "count": 2})]}), True),
    ("contract with nothing to check", J({"nodes": [with_(prog, output={"strength": "schema"})]}), False),
    ("strength executable without checks",
     J({"nodes": [with_(prog, output={"schema": {"type": "object"}, "strength": "executable"})]}), False),
    ("strength schema without a schema",
     J({"nodes": [with_(prog, output={"checks": ["builds"], "strength": "schema"})]}), False),
    ("strength invariants with invariants",
     J({"nodes": [with_(prog, output={"invariants": ["small"], "strength": "invariants"})]}), True),
    ("unknown node field", J({"nodes": [with_(prog, retries=3)]}), False),
    ("auto budget", J({"nodes": [with_(agent, context={"budget": "auto"})]}), True),
    ("bad budget", J({"nodes": [with_(agent, context={"budget": "default"})]}), False),
    ("program with checkpoint", J({"nodes": [with_(prog, checkpoint="state.json")]}), True),
    ("agent with checkpoint", J({"nodes": [with_(agent, checkpoint="state.json")]}), False),
    # Edges, staleness, proposals (2.x)
    ("inputs", J({"nodes": [with_(agent, inputs=[{"from": "p1", "type": {"type": "object"}}]), prog]}), True),
    ("input without from", J({"nodes": [with_(agent, inputs=[{"type": {"type": "object"}}])]}), False),
    ("input with unknown field", J({"nodes": [with_(agent, inputs=[{"from": "p1", "kind": "x"}])]}), False),
    ("staleness policy", J({"nodes": [with_(agent, staleness="re-derive")]}), True),
    ("bad staleness policy", J({"nodes": [with_(agent, staleness="patch")]}), False),
    ("program effect carries out", J({"nodes": [with_(prog, touches="effect", carriesOut="p0")]}), True),
    ("agent carries out", J({"nodes": [with_(agent, carriesOut="p0")]}), False),
    ("derivation carries out", J({"nodes": [with_(prog, carriesOut="p0")]}), False),
    # Declassify (2.5)
    ("declassify node", J({"nodes": [with_(prog, graphRole="declassify",
                                                 declassifyTo={"confidentiality": {"level": "internal"}})]}), True),
    ("declassify without target", J({"nodes": [with_(prog, graphRole="declassify")]}), False),
    ("work node declaring labels", J({"nodes": [with_(prog, declassifyTo={"confidentiality": {"level": "public"}})]}), False),
    # Width and fuse (3.x)
    ("fanned-out node with attempt models", J({"nodes": [with_(agent, width=4, attemptModels=["m1", "m2"])]}), True),
    ("width zero", J({"nodes": [with_(agent, width=0)]}), False),
    ("fuse node", J({"nodes": [fuse]}), True),
    ("firstPass fuse", J({"nodes": [with_(fuse, fuse={"of": "w1", "mode": "firstPass", "checks": ["chk-schema"]})]}), True),
    ("unknown fuse mode", J({"nodes": [with_(fuse, fuse={"of": "w1", "mode": "race"})]}), False),
    ("fuse without mode", J({"nodes": [with_(fuse, fuse={"of": "w1"})]}), False),
    ("fuse role without fuse", J({"nodes": [with_(prog, graphRole="fuse")]}), False),
    ("work node with fuse", J({"nodes": [with_(prog, fuse={"of": "w1", "mode": "select"})]}), False),
    # Growth, questions, resolvers (4.x)
    ("growth allowance", J({"nodes": [with_(agent, grows={"maxNodes": 3, "maxDepth": 2})]}), True),
    ("growth without caps", J({"nodes": [with_(agent, grows={"maxNodes": 3})]}), False),
    ("question expiry", J({"nodes": [with_(agent, questions={"deadlineSeconds": 3600, "onExpiry": "fail"})]}), True),
    ("default expiry needs a default", J({"nodes": [with_(agent, questions={"deadlineSeconds": 60, "onExpiry": "default"})]}), False),
    ("default expiry with a default", J({"nodes": [with_(agent, questions={"deadlineSeconds": 60, "onExpiry": "default", "default": "skip"})]}), True),
    ("bad expiry action", J({"nodes": [with_(agent, questions={"deadlineSeconds": 60, "onExpiry": "wait"})]}), False),
    ("resolver", J({"nodes": [with_(agent, resolver={"model": "m2", "tools": ["probe-reads"]})]}), True),
    # Front door (5.x)
    ("job without acceptance contract", J({"nodes": [prog], "result": "n1",
                                          "budget": {"costCapUsd": 1, "deadlineSeconds": 60}}, bare=True), False),
    ("job without budget", J({"nodes": [prog], "result": "n1", "accepts": {"checks": ["c"]}}, bare=True), False),
    ("job without a result node", J({"nodes": [prog], "accepts": {"checks": ["c"]},
                                     "budget": {"costCapUsd": 1, "deadlineSeconds": 60}}, bare=True), False),
    ("contract with judge and person", J({"nodes": [prog], "accepts": {"checks": ["c"], "judge": "tj", "person": True}}), True),
    ("contract with no checks", J({"nodes": [prog], "accepts": {"checks": []}}), False),
    ("budget without deadline", J({"nodes": [prog], "budget": {"costCapUsd": 1}}), False),
    ("width range", J({"nodes": [with_(agent, width={"auto": True, "max": 5})],
                       "objective": {"maximise": "checksPassed", "within": ["budget", "deadline"]}}), True),
    ("width range without max", J({"nodes": [with_(agent, width={"auto": True})]}), False),
    ("bad objective", J({"nodes": [prog], "objective": {"maximise": "everything", "within": []}}), False),
    ("policy mode", M("Policy", {"mode": "pinned"}), True),
    ("policy listing principals", M("Policy", {"principals": [{"name": "sa", "kinds": ["Job"]}]}), False),
    ("project member with tools", M("Project", {"members": [{"principal": "sa", "kinds": ["Job"], "tools": ["probe-reads"]}]}), True),
    ("project accepting exports", M("Project", {"members": [{"principal": "sa", "kinds": ["Job"]}],
                                                "acceptsExportsFrom": ["pa"]}), True),
    ("node exporting", J({"nodes": [with_(prog, touches="effect", exportsTo={"project": "pb", "as": "a1"})]}), True),
    ("node exporting without a name", J({"nodes": [with_(prog, touches="effect", exportsTo={"project": "pb"})]}), False),
    ("bad policy mode", M("Policy", {"mode": "sometimes"}), False),
    ("schedule", M("Schedule", {"trigger": {"cron": "0 7 * * MON", "timeZone": "UTC"},
                                "job": {"nodes": [prog], "result": "n1", "accepts": {"checks": ["c"]}, "budget": {"costCapUsd": 1, "deadlineSeconds": 60}},
                                "overlap": "skip", "missed": {"runLatest": True, "withinSeconds": 86400},
                                "budget": {"perPeriodUsd": 60, "periodSeconds": 2592000}}), True),
    ("schedule without time zone", M("Schedule", {"trigger": {"cron": "0 7 * * MON"},
                                "job": {"nodes": [prog], "result": "n1", "accepts": {"checks": ["c"]}, "budget": {"costCapUsd": 1, "deadlineSeconds": 60}},
                                "budget": {"perPeriodUsd": 60, "periodSeconds": 2592000}}), False),
    ("manual schedule", M("Schedule", {"trigger": {"manual": True},
                                "job": {"nodes": [prog], "result": "n1", "accepts": {"checks": ["c"]}, "budget": {"costCapUsd": 1, "deadlineSeconds": 60}},
                                "budget": {"perPeriodUsd": 60, "periodSeconds": 2592000}}), True),
    ("schedule with no trigger", M("Schedule", {"trigger": {},
                                "job": {"nodes": [prog], "result": "n1", "accepts": {"checks": ["c"]}, "budget": {"costCapUsd": 1, "deadlineSeconds": 60}},
                                "budget": {"perPeriodUsd": 60, "periodSeconds": 2592000}}), False),
    # Projects (6.x)
    ("project", M("Project", {"members": [{"principal": "sa", "kinds": ["Job"]}], "policy": "firm-policy@3",
                              "budget": {"perPeriodUsd": 400, "periodSeconds": 2592000},
                              "storage": {"detailLogsHost": "firm-01"}}), True),
    ("project without members", M("Project", {"members": []}), False),
    ("member without kinds", M("Project", {"members": [{"principal": "sa"}]}), False),
    ("object in a project", dict(M("Tool", {"endpoint": "mcp://h/t", "class": "reads"}),
                                 metadata={"name": "t1", "version": 1, "project": "pa"}), True),
    ("outside model", M("Model", {"endpoint": "https://hub.example/m", "model": "m", "contextWindow": 8000, "outside": True,
                                  "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), True),
    ("outside tool", M("Tool", {"endpoint": "mcp://h/t", "class": "reads", "outside": True}), True),
    # Sandbox tools (FS-49, FS-50)
    ("sandbox tool", M("Tool", {"class": "sandbox", "sandbox": {"image": "sandbox:1", "command": ["run"]}}), True),
    ("sandbox tool with an endpoint", M("Tool", {"class": "sandbox", "endpoint": "mcp://h/t",
                                                 "sandbox": {"image": "sandbox:1", "command": ["run"]}}), False),
    ("sandbox tool with nothing to run", M("Tool", {"class": "sandbox"}), False),
    ("reads tool with a sandbox", M("Tool", {"class": "reads", "endpoint": "mcp://h/t",
                                             "sandbox": {"image": "s:1", "command": ["x"]}}), False),
    # Area 10.3, OQ-73 and OQ-8: a Tool drome starts.
    ("started tool", M("Tool", {"class": "reads", "server": {"image": "t:1", "command": ["serve"], "stateMiB": 16},
                                "resources": {"cpus": 1, "memoryMiB": 256, "gpus": 1, "maxWaitSeconds": 60},
                                "maxRunSeconds": 3600}), True),
    ("started tool naming its state's key", M("Tool", {"class": "reads", "server": {
        "image": "t:1", "command": ["serve"], "stateMiB": 16, "stateKey": ["model", "examples"]}}), True),
    ("started tool with a state key and no state", M("Tool", {"class": "reads", "server": {
        "image": "t:1", "command": ["serve"], "stateKey": ["model"]}}), False),
    ("started tool with an empty state key", M("Tool", {"class": "reads", "server": {
        "image": "t:1", "command": ["serve"], "stateMiB": 16, "stateKey": []}}), False),
    ("started tool with an endpoint too", M("Tool", {"class": "reads", "endpoint": "mcp://h/t",
                                                     "server": {"image": "t:1", "command": ["serve"]}}), False),
    ("started tool of class sandbox", M("Tool", {"class": "sandbox", "server": {"image": "t:1", "command": ["serve"]}}), False),
    ("started tool with a run-time limit in its resources", M("Tool", {"class": "reads", "server": {"image": "t:1", "command": ["serve"]},
                                                                       "resources": {"cpus": 1, "maxRunSeconds": 60}}), False),
    ("started tool with no command", M("Tool", {"class": "reads", "server": {"image": "t:1"}}), False),
    ("endpoint tool with resources", M("Tool", {"class": "reads", "endpoint": "mcp://h/t", "resources": {"cpus": 1}}), False),
    ("endpoint tool with a run-time limit", M("Tool", {"class": "reads", "endpoint": "mcp://h/t", "maxRunSeconds": 60}), True),
    ("tool with a run-time limit of 0", M("Tool", {"class": "reads", "endpoint": "mcp://h/t", "maxRunSeconds": 0}), False),
    ("node sizing its calls of a started tool", J({"nodes": [with_(prog, toolResources={"train": {"memoryMiB": 8192, "gpus": 1}})]}), True),
    ("node sizing its calls with no memory", J({"nodes": [with_(prog, toolResources={"train": {"memoryMiB": 0}})]}), False),
    ("node sizing no tool", J({"nodes": [with_(prog, toolResources={})]}), False),
    # Durable outputs and resources (7.x)
    ("appending effect node", J({"nodes": [with_(prog, touches="effect", appendsTo="ds-history")]}), True),
    ("appending derivation", J({"nodes": [with_(prog, appendsTo="ds-history")]}), False),
    # Area 12.2 (OQ-79, 4a): drome appends a node's inputs itself
    ("append node", J({"result": "a1", "nodes": [{"name": "a1", "executes": "append", "touches": "effect",
                                                  "appendsTo": "ds-history", "inputs": [{"from": "p1"}]}, prog]}), True),
    ("append node with a program", J({"result": "a1", "nodes": [{"name": "a1", "executes": "append", "touches": "effect",
                                                  "appendsTo": "ds-history", "program": prog["program"]}]}), False),
    ("append node with no dataset", J({"result": "a1", "nodes": [{"name": "a1", "executes": "append", "touches": "effect"}]}), False),
    ("registering effect node", J({"nodes": [with_(prog, touches="effect", registers={"kind": "Skill", "name": "sk-br"})]}), True),
    ("registering a policy", J({"nodes": [with_(prog, touches="effect", registers={"kind": "Policy", "name": "p"})]}), False),
    ("program with resources", J({"nodes": [with_(prog, resources={"cpus": 4, "memoryMiB": 16384, "gpus": 1,
                                                                  "gpuKind": "a100", "maxRunSeconds": 36000})]}), True),
    ("agent with resources", J({"nodes": [with_(agent, resources={"cpus": 4})]}), False),
    ("negative GPUs", J({"nodes": [with_(prog, resources={"gpus": -1})]}), False),
    ("policy resource caps", M("Policy", {"maxResources": {"gpus": 1, "memoryMiB": 65536}}), True),
    ("registered model weights", M("Model", {"endpoint": "http://gpu-01.lan/v1", "model": "m-ft", "contextWindow": 8000,
                                             "weights": "a" * 64, "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), True),
    ("model weights not a digest", M("Model", {"endpoint": "http://gpu-01.lan/v1", "model": "m-ft", "contextWindow": 8000,
                                               "weights": "latest", "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), False),
    ("model with neither endpoint nor weights", M("Model", {"contextWindow": 8000,
                                                      "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), False),
    ("registered model, not yet served", M("Model", {"contextWindow": 8000, "weights": "b" * 64,
                                                     "price": {"inputPerMTok": 0, "outputPerMTok": 0}}), True),
    ("policy adoption cases and wait", M("Policy", {"resourceWaitSeconds": 600,
                                                    "adoption": [{"kind": "Skill", "name": "sk-br", "model": "m1",
                                                                  "cases": [{"task": "t1", "check": "c1"}, {"task": "t2", "check": "c2"}],
                                                                  "margin": 2}]}), True),
    ("adoption without margin", M("Policy", {"adoption": [{"kind": "Skill", "name": "sk-br", "model": "m1",
                                                           "cases": [{"task": "t1", "check": "c1"}]}]}), False),
    # Review of area 7.2, 2026-10-10: a Skill's case is a task and a Check, run on the entry's model;
    # a Model's case is a Check of its weights, with no task and no model.
    ("model adoption cases of checks", M("Policy", {"adoption": [{"kind": "Model", "name": "m-ft", "cases": [{"check": "c1"}],
                                                                  "margin": 1}]}), True),
    ("skill adoption without a model", M("Policy", {"adoption": [{"kind": "Skill", "name": "sk-br",
                                                                  "cases": [{"task": "t1", "check": "c1"}], "margin": 1}]}), False),
    ("skill adoption case without a task", M("Policy", {"adoption": [{"kind": "Skill", "name": "sk-br", "model": "m1",
                                                                      "cases": [{"check": "c1"}], "margin": 1}]}), False),
    ("model adoption case with a task", M("Policy", {"adoption": [{"kind": "Model", "name": "m-ft",
                                                                   "cases": [{"task": "t1", "check": "c1"}], "margin": 1}]}), False),
    ("model adoption with a model", M("Policy", {"adoption": [{"kind": "Model", "name": "m-ft", "model": "m1",
                                                               "cases": [{"check": "c1"}], "margin": 1}]}), False),
    ("adoption case as a bare name", M("Policy", {"adoption": [{"kind": "Model", "name": "m-ft", "cases": ["c1"], "margin": 1}]}), False),
    ("resources with a wait", J({"nodes": [with_(prog, resources={"gpus": 1, "maxWaitSeconds": 60})]}), True),
    # fixes-9, FS-563
    ("resources with scratch space", J({"nodes": [with_(prog, resources={"diskMiB": 20000, "maxWaitSeconds": 60})]}), True),
    ("resources with no scratch space", J({"nodes": [with_(prog, resources={"diskMiB": 0, "maxWaitSeconds": 60})]}), False),
    # Review of 2026-09-21
    ("resolver differing in tools only", J({"nodes": [with_(agent, resolver={"tools": ["probe-reads"]})]}), True),
    ("resolver differing in model only", J({"nodes": [with_(agent, resolver={"model": "m2"})]}), False),
    ("resolver differing in inputs", J({"nodes": [with_(agent, resolver={"inputs": [{"dataset": "ds-docs"}]})]}), True),
    ("input from a dataset", J({"nodes": [with_(agent, inputs=[{"dataset": "ds-evaluation"}])]}), True),
    ("input from an import", J({"nodes": [with_(agent, inputs=[{"import": "prices-from-pa"}])]}), True),
    ("input naming two sources", J({"nodes": [with_(agent, inputs=[{"from": "p1", "dataset": "ds-x"}])]}), False),
    ("input from a Model's weights", J({"nodes": [with_(prog, name="n1", inputs=[{"model": "mw@1"}, {"dataset": "pairs"}])]}), True),
    ("input naming a Model and a Dataset", J({"nodes": [with_(prog, name="n1", inputs=[{"model": "mw", "dataset": "pairs"}])]}), False),
    ("input from a malformed Model reference", J({"nodes": [with_(prog, name="n1", inputs=[{"model": "mw@0"}])]}), False),
    ("input naming an output, which v0 has no field for", J({"nodes": [with_(agent, inputs=[{"dataset": "ds-x", "output": "o"}])]}), False),
    ("reference into the shared project", J({"nodes": [with_(agent, tools=["shared/probe-reads@2"])]}), True),
    ("malformed project reference", J({"nodes": [with_(agent, tools=["shared//probe-reads"])]}), False),
    ("growth with a width cap", J({"nodes": [with_(agent, grows={"maxNodes": 3, "maxDepth": 2, "maxWidth": 2})]}), True),
    ("contract of an unmeasured judge alone", J({"nodes": [prog], "accepts": {"judge": "tj"}}), False),
    ("contract of an unmeasured judge and a person", J({"nodes": [prog], "accepts": {"judge": "tj", "person": True}}), True),
    ("contract of a measured judge alone", J({"nodes": [prog], "accepts": {"judge": "tj",
        "judgeMeasured": {"falsePositiveRate": 0.04, "measuredCases": 200}}}), True),
    ("judge measured by its rate alone", J({"nodes": [prog], "accepts": {"judge": "tj",
        "judgeMeasured": {"falsePositiveRate": 0.04}, "person": True}}), False),
    ("judge measurement with no judge", J({"nodes": [prog], "accepts": {"checks": ["c"],
        "judgeMeasured": {"falsePositiveRate": 0.04, "measuredCases": 200}}}), False),
    ("contract of a person alone", J({"nodes": [prog], "accepts": {"person": True}}), True),
    ("contract of nothing", J({"nodes": [prog], "accepts": {"person": False}}), False),
    ("objective of speed", J({"nodes": [prog], "objective": {"maximise": "speed", "within": ["budget"]}}), True),
    ("objective of quality", J({"nodes": [prog], "objective": {"maximise": "quality", "within": ["budget"]}}), False),
]

# A tool's template (area 11.2) is no manifest of the envelope: it is checked against its own
# definition, with the same definitions beside it.
tv = Draft202012Validator({"$ref": "#/$defs/toolTemplate", "$defs": schema["$defs"]})


def TPL(spec, **meta):
    return {"apiVersion": "drome/v0", "kind": "Tool", "metadata": {"name": "kit", **meta}, "spec": spec}


template_cases = [
    ("template with two calls", TPL({"calls": {"read": {"class": "reads"}, "write": {
        "class": "acts", "riskClass": "send-outside", "compensation": {"reason": "cannot be undone"}}}}), True),
    ("template with no calls", TPL({}), False),
    ("template naming an endpoint", TPL({"endpoint": "mcp://h/t", "calls": {"read": {"class": "reads"}}}), False),
    ("template naming a credential", TPL({"credential": "k", "calls": {"read": {"class": "reads"}}}), False),
    ("template naming a server", TPL({"server": {"image": "t:1", "command": ["serve"]}, "calls": {"read": {"class": "reads"}}}), False),
    ("template naming resources", TPL({"resources": {"cpus": 1}, "calls": {"read": {"class": "reads"}}}), False),
    ("template with an acts call and no compensation", TPL({"calls": {"write": {"class": "acts", "riskClass": "spend"}}}), False),
    ("template with a version", TPL({"calls": {"read": {"class": "reads"}}}, version=1), False),
    ("template of another kind", dict(TPL({"calls": {"read": {"class": "reads"}}}), kind="Model"), False),
]

bad = 0
for name, doc, expect in template_cases:
    ok = tv.is_valid(doc)
    bad += ok != expect
    print("ok " if ok == expect else "BAD", name, "valid" if ok else "invalid")
for name, doc, expect in cases:
    ok = v.is_valid(doc)
    bad += ok != expect
    print("ok " if ok == expect else "BAD", name, "valid" if ok else "invalid")
print("cases:", len(cases) + len(template_cases), "mismatches:", bad)
raise SystemExit(1 if bad else 0)

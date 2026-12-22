# SPDX-License-Identifier: Apache-2.0
"""Area 11.1's support: a Tool is a server (BEHAVIOUR-SPECS.md, 11.1; ARCHITECTURE.md, "A Tool is a
server (area 11.1)"). What the section shares is support/plugins.py; this is the area's own.

- **A step that needs this area fails as not implemented** until drome's build lists area 11.1:
  each Given that sets something up and each When, before anything is sent (`require`).
- **"The Tool `kit`"** is area 11's (support/plugins.py): the test tool server `kit`, which lists
  `read`, `write` and `other`, named by a Tool listing `read`, of class `reads`, and `write`, of
  class `acts` with a compensation of none and the risk class `change-device`. A scenario that
  names it and never applies it has it applied by the first step that needs it. **`probe`** is a
  Tool listing the one call `probe`, on a test tool server of its own that lists that tool alone.
- **"The owner applies …"** is the owner's apply of one Tool manifest built here, each a pure
  function of the endpoint it names, so that the self-test holds every shape against SCHEMA.yaml:
  those the schema must refuse are refused by it, and those drome must apply are valid. A Tool
  that only an apply is about names the scenario's `kit` server and is called `ep`; a call the
  server does not list declares its own description and parameters, so that the apply reads no
  list (FS-874). drome's answer is kept where area 1.13 keeps it (support/tool_defs.py).
- **An agent node** is `n1` of `j1`, on the test model. The test model is scripted with the name
  a model is offered for a call, `<tool>_<call>` (FS-879), whether or not the node is offered it.
  A node scripted to make a call of class `acts` that it is granted declares the approval mode
  `each`, under a policy naming the tests' user as approver, who allows it: what the scenario is
  about is the call, not its approval.
- **"Offers `read` of `kit`"** reads, in each request the test model received for the node, the
  tool definition whose function's name is exactly `kit_read`.
- **A call's intent record** is found among the node's intents whose target is the Tool; where a
  step names the call, by the call's name: the record's `target.call` (FS-880, specs-11-v2), the
  intent's own `call` being the call's id. The Tool is its target's `name@version`.
- **"The call" a closing record is for** is the agent's: where a program node of the same job
  also names an unlisted call with `drome-call`, that node reads the agent's output, so that it
  starts after it, and the closing records counted are those before its attempt.
- **Members.** `sa` is the Unix user `sa` and `sb` is `person-2`, both in the group drome
  (support/answerers.py); the project of BS-874 is `pa`. "`<member>` declares a job" declares a
  job of one program node granted exactly the tools named, into the project whose entry lists
  that user, as that user; drome's answer is kept where "the job is admitted" reads it.
- **BS-878's job** is `pa`'s: one program node that makes one call of the call it is granted and
  hands over bytes of its own, under a policy naming the tests' user as approver, who allows the
  call that acts. Its output is what its publication record names.
- **BS-879's Tool** is the started test tool (doubles/mcptool.c) listing `a` and `b`, appending a
  line to `/state/log` at each call and answering every call as an error, so that its state is
  kept (FS-784); each answer's record says how many lines the file then held.
- **BS-880's server** is a test tool server of the scenario's own listing `slow` and `read`,
  silent for 5 seconds before each answer and keeping no run as a task. The node that calls
  `slow` declares no transient retry, so that the scenario ends with that attempt.
"""
import copy
import json
import re

from support import answerers
from support import plugins as pl
from support import projects as pj
from support.records import name_of

AREA = "11.1"
KIT, PROBE, EP = pl.KIT, "probe", "ep"
NODE = "n1"
MEMBERS = {"sa": pj.SA, "sb": answerers.PERSON_2}
PROJECT = pl.PA
NONE = pl.NONE
RISK = "change-device"
DESCRIPTION = "Writes what it is given, as the manifest of the tests says it."
PARAMETERS = {"type": "object", "properties": {"device": {"type": "string"}}, "required": ["device"]}
# What BS-860's rows declare beside `calls`: each is a call's (FS-871).
BESIDE = {"class": "reads", "riskClass": RISK, "idempotencyKey": "supported", "targetArg": "device",
          "compensation": dict(NONE), "description": DESCRIPTION, "parameters": PARAMETERS}
SSH_SECRET = "ssh-key"
LONG_TOOL = "t" + "a" * 29   # a Tool's name of 30 characters (BS-871)


def state(w):
    return w.proj.setdefault("server tools", {})


def mine(w):
    """Whether the scenario is one of this area's, for a wording another area defined first."""
    return w.proj.get("server tools") is not None


def require(w):
    pl.require(w, AREA)
    state(w)


def offered(tool, call):
    """The name a model is offered for a call (FS-879)."""
    return f"{tool}_{call}"


# --- Tool specs, each a pure function of what it names


def call(cls="reads", declare=False, **more):
    """One call: of `cls`, or of no class for None; with a compensation of none and a risk class
    where it acts, unless `more` gives None for one; declaring its own definition with `declare`."""
    c = {"class": cls} if cls else {}
    if cls in ("acts", None):
        c.update(riskClass=RISK, compensation=dict(NONE))
    if declare:
        c.update(description=DESCRIPTION, parameters=copy.deepcopy(PARAMETERS))
    c.update(copy.deepcopy(more))
    return {k: v for k, v in c.items() if v is not None}


def endpoint_spec(endpoint, calls, **beside):
    spec = {"endpoint": endpoint}
    if calls is not None:
        spec["calls"] = copy.deepcopy(calls)
    spec.update(copy.deepcopy(beside))
    return spec


def no_calls(endpoint):
    """BS-859: an endpoint Tool with no `calls`."""
    return endpoint_spec(endpoint, None)


def empty_calls(image):
    """BS-859: a started Tool with an empty `calls`."""
    return {"server": {"image": image, "command": list(pl.COMMAND_LINE)}, "calls": {}}


def ssh_spec(credential=SSH_SECRET, calls=None):
    """drome's ssh Tool (area 1.14), of class `reads`; with `calls`, what BS-859 says it may not
    declare."""
    spec = {"endpoint": "drome:ssh", "class": "reads", "credential": credential,
            "ssh": {"hosts": [{"name": "r1", "address": "127.0.0.1", "user": "root",
                               "hostKey": "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIDromeTestHostKeyOfNoHost"}]}}
    if calls is not None:
        spec["calls"] = copy.deepcopy(calls)
    return spec


def sandbox_spec(image, command, calls=None):
    """A Tool of class `sandbox` (area 1.2); with `calls`, what BS-859 says it may not declare."""
    spec = {"class": "sandbox", "sandbox": {"image": image, "command": list(command)}}
    if calls is not None:
        spec["calls"] = copy.deepcopy(calls)
    return spec


def one_call(endpoint, name="read", cls="reads", declare=False, **more):
    return endpoint_spec(endpoint, {name: call(cls, declare, **more)})


def beside(endpoint, field):
    """BS-860: an endpoint Tool listing `read`, declaring `field` beside `calls`."""
    if field not in BESIDE:
        raise AssertionError(f"the fields that are a call's are {', '.join(BESIDE)}, not {field!r}")
    return endpoint_spec(endpoint, {"read": call()}, **{field: BESIDE[field]})


def all_on_call(endpoint):
    """BS-861: the call `write`, of class `acts`, declaring all that is a call's."""
    return endpoint_spec(endpoint, {"write": call("acts", True, idempotencyKey="supported", targetArg="device")})


ONE_CALL = {
    # BS-862's rows: (the call, whether drome applies the Tool)
    'of class "acts" with no compensation': (call("acts", compensation=None), False),
    'of class "acts" with no risk class': (call("acts", riskClass=None), False),
    "of no class, with no compensation and no risk class": (call(None, riskClass=None, compensation=None), False),
    "of no class, with a compensation and a risk class": (call(None), True),
}


def whose_one_call(endpoint, row):
    if row not in ONE_CALL:
        raise AssertionError(f"BS-862's rows are {sorted(ONE_CALL)}, not {row!r}")
    return endpoint_spec(endpoint, {"write": ONE_CALL[row][0]})


def named_call(endpoint, name):
    """BS-870 and BS-871: one call of class `reads` under `name`, declaring its own definition."""
    return endpoint_spec(endpoint, {name: call("reads", True)})


def call_of_length(n):
    return ("c" * n)[:n]


def compensated_by(endpoint, reference):
    """BS-877: one call that acts, whose compensation names `reference` as its tool."""
    return endpoint_spec(endpoint, {"write": call(
        "acts", True, compensation={"tool": reference, "reason": "the call named undoes what this one did"})})


def absent_spec(endpoint, declaring):
    """BS-865: `read`, declaring neither a description nor parameters, and `absent`, declaring
    both or neither."""
    if declaring not in ("neither", "both"):
        raise AssertionError(f"BS-865's rows are neither and both, not {declaring!r}")
    return endpoint_spec(endpoint, {"read": call(), "absent": call("reads", declaring == "both")})


def unclassed_write(endpoint):
    """BS-863: `write` with no class, a compensation of none and the risk class `change-device`."""
    return endpoint_spec(endpoint, {"write": call(None)})


def served_and_declared(endpoint):
    """BS-864: `read` declaring neither a description nor parameters, `write` declaring both."""
    return endpoint_spec(endpoint, {"read": call(), "write": call("acts", True)})


def timeouts_spec(endpoint):
    """BS-880: a timeout of 300 seconds, `slow` with one of 1 second, `read` with none."""
    return endpoint_spec(endpoint, {"slow": call("reads", True, timeoutSeconds=1), "read": call("reads", True)},
                         timeoutSeconds=300)


def state_spec(image):
    """BS-879: a started Tool with 16 MiB of state listing `a` and `b`."""
    return pl.started_spec(image, pl.declared(["a", "b"]), state_mib=16)


# --- applying


def apply(w, name, spec, source=True):
    """The owner's apply of the Tool `name` holding `spec`: drome's entry for it, kept as the
    scenario's answer, with what was sent."""
    require(w)
    doc = pl.tool_manifest(w, name, spec, source=source)
    got = pl.apply(w, doc)
    state(w)["applied"] = {"name": name, "doc": doc, "answer": got}
    return got


def applied(w):
    got = state(w).get("applied")
    if got is None:
        raise AssertionError("the owner applied no Tool before this step")
    return got


def ensure_kit(w, **server_part):
    """"The Tool `kit`", applied once unless the scenario applied one of its own."""
    require(w)
    tools = pl.state(w).setdefault("tools", {})
    if KIT not in tools:
        pl.kit_tool(w, AREA, **server_part)
    return tools[KIT]


def ensure_probe(w):
    """The Tool `probe`, listing the one call `probe`, on a server of its own."""
    require(w)
    tools = pl.state(w).setdefault("tools", {})
    if PROBE not in tools:
        pl.kit(w, PROBE, tools=(PROBE,))
        pl.kit_tool(w, AREA, name=PROBE, calls={PROBE: call()})
    return tools[PROBE]


def kit_endpoint(w):
    require(w)
    return pl.kit(w).endpoint


# --- refusals


def text_of(got):
    return json.dumps(got.get("reasons"), ensure_ascii=False) + json.dumps(got, ensure_ascii=False)


def refusal_problems(got, code=None, naming=(), not_naming=()):
    """What keeps drome's entry `got` from being a refusal with a reason, naming `code` and each
    of `naming`, and none of `not_naming` as a word of its own once the code is left aside."""
    problems = []
    if got.get("outcome") in ("registered", "unchanged"):
        problems.append(f"it was {got.get('outcome')}, not refused")
    if not got.get("reasons"):
        problems.append("it gives no reason")
    text = json.dumps(got.get("reasons"), ensure_ascii=False)
    if code and code not in text:
        problems.append(f"its reasons do not name {code}")
    rest = text.replace(code, "") if code else text
    problems += [f"its reasons do not name {n}" for n in naming if str(n) not in rest]
    problems += [f"its reasons name {n}" for n in not_naming if names_word(rest, n)]
    if problems:
        problems.append(f"drome answered {json.dumps(got, ensure_ascii=False)[:800]}")
    return problems


def names_word(text, word):
    """Whether `text` holds `word` between quotes, or as a word with no letter, digit, `_`, `-` or
    `.` beside it: `"read"` and `kit.read`'s own word apart, never the `read` of another word."""
    return re.search(rf'(?<![A-Za-z0-9_.-]){re.escape(word)}(?![A-Za-z0-9_-])', text) is not None


def applied_problems(got):
    if got.get("outcome") == "registered":
        return []
    return [f"drome answered the Tool {got.get('outcome')!r}, not registered: "
            f"{json.dumps(got.get('reasons'), ensure_ascii=False)[:800]}"]


# --- the agent node and what the test model is scripted to call


def agent(w, node, tools, calls=(), approve=False, kind=None):
    """`node`, j1's agent node on the test model, whose `tools` is exactly `tools`; the test model
    scripted to call each of `calls`, [(tool, call)] or an offered name, in order."""
    from support.world import KNOWN_MODEL
    require(w)
    w.job_name, w.node_name = w.job_name or "j1", node
    w.node.update({"model": KNOWN_MODEL, "tools": list(tools)})
    scripted = []
    for i, c in enumerate(calls):
        name = c if isinstance(c, str) else offered(*c)
        w.declare_call(f"x{i + 1}", name, {"id": f"{name}-{i + 1}"})
        scripted.append(name)
    if approve:
        w.node["approval"] = {"mode": "each"}
        w.approvals_by_me()
        w.approver = "allow"
    state(w).update(node=node, scripted=scripted, declared_kind=kind)


def acts(w, tool, call_name):
    """Whether the scenario's Tool `tool` lists `call_name` as a call that acts."""
    doc = pl.state(w).get("tools", {}).get(tool) or {}
    c = (doc.get("spec", {}).get("calls") or {}).get(call_name)
    return c is not None and c.get("class", "acts") == "acts"


def granted(tools, tool, call_name):
    return tool in tools or f"{tool}.{call_name}" in tools


def run(w):
    """The scenario's job, applied and run until its nodes have ended. A program node beside the
    agent reads the agent's output, so that it starts after it."""
    from support import outputs as op
    require(w)
    s = state(w)
    programs = [n for n in (w.proj.get("tools others write") or {}).get("programs", []) if n != s.get("node")]
    if s.get("node") and s["node"] == w.node_name and not w.node.get("program"):
        for n in programs:
            w.inputs.setdefault(n, [s["node"]])
    w.ensure_applied()
    if programs:
        try:
            op.ended(w, programs)
        except AssertionError:
            pass   # what drome did is the Then steps' to judge
    w.settle()


def admit(w):
    """The scenario's job admitted, its node declaring, as `touches`, the kind the Given gave it."""
    require(w)
    s = state(w)
    if w.job_id:
        return
    api = w.api
    w.complete_nodes()
    w.script_model()
    doc = w.job_manifest()
    if s.get("declared_kind"):
        for n in doc["spec"]["nodes"]:
            if n["name"] == s["node"]:
                n["touches"] = s["declared_kind"]   # a node's declared kind (SCHEMA.yaml, FS-27)
    job = w.apply([doc])[0]
    w.job_id = job.get("job")
    if not w.job_id:
        raise AssertionError(f"apply() admitted {w.job_name} and gave no id under \"job\": {job}")
    w.on_admitted(api)


# --- what the model was offered


def requests(w):
    from support import tool_defs as td
    return td.requests(w)


def offered_names(entry):
    return [((t or {}).get("function") or {}).get("name", "") for t in (entry.get("body") or {}).get("tools") or []]


def function_of(entry, name):
    for t in (entry.get("body") or {}).get("tools") or []:
        f = (t or {}).get("function") or {}
        if f.get("name") == name:
            return f
    return None


def offers_problems(entries, offers=(), withholds=()):
    """What keeps every request from offering each name of `offers` and none of `withholds`."""
    problems = []
    for e in entries:
        names = offered_names(e)
        problems += [f"request {e.get('n')} offers no {n}, only {names}" for n in offers if n not in names]
        problems += [f"request {e.get('n')} offers {n}" for n in withholds if n in names]
    return problems


def definition_offered_problems(entries, name, description, parameters):
    problems = []
    for e in entries:
        f = function_of(e, name)
        if f is None:
            problems.append(f"request {e.get('n')} offers no {name}, only {offered_names(e)}")
        elif (f.get("description"), f.get("parameters")) != (description, parameters):
            problems.append(f"request {e.get('n')} offers {name} as {json.dumps(f)[:400]}, not with the "
                            f"description {description!r} and the parameters {json.dumps(parameters)}")
    return problems


# --- records


def intents(w, node, tool, log=None):
    """The intent records of `node`'s calls of the Tool `tool`, in order."""
    return (log or w.log()).intents(node, tool, "tool")


def call_name(body):
    """The call's name an intent gives, or None: its target's `call`."""
    target = body.get("target") or {}
    return target["call"] if isinstance(target.get("call"), str) else None


def tool_of(body):
    """The Tool an intent names, as `name@version`."""
    if isinstance(body.get("tool"), str):
        return body["tool"]
    target = body.get("target") or {}
    name = str(target.get("name") or "")
    if "@" in name or target.get("version") is None:
        return name
    return f"{name_of(name)}@{target.get('version')}"


def one_intent(w, node, tool):
    got = intents(w, node, tool)
    if len(got) != 1:
        from support import outputs as op
        raise AssertionError(f"the log holds {len(got)} intent records of {node}'s calls of {tool}, not one; "
                             f"{op.node_story(w, node)}")
    return got[0]["body"]


def refused_closings(w, node):
    """The closing records with outcome `refused` that are for the agent's call: those before the
    first attempt of a program node that reads the agent, where the job has one."""
    log = w.log()
    others = [r.get("seq", 0) for r in log.kind("attempt-started") if r["body"].get("node") != node]
    limit = min(others) if others else None
    return [r for r in log.closings() if r["body"].get("outcome") == "refused"
            and (limit is None or r.get("seq", 0) < limit)]


# --- members, and jobs declared into a project


def user_of(member):
    if member not in MEMBERS:
        raise AssertionError(f"the scenario's members are {', '.join(MEMBERS)}, not {member!r}")
    return MEMBERS[member]


def project_of(w, user):
    """The project whose declared entry lists `user`."""
    found = [name for name, spec in w.project_specs.items()
             if any(m.get("principal") == user for m in spec.get("members") or [])]
    if len(found) != 1:
        raise AssertionError(f"{user} is a member of {found or 'no project'} of the scenario's, not of one")
    return found[0]


def members_project(w, entries, project=PROJECT):
    """`project`, declared with the owner and `entries`, {member: [tools]}, each of whom may
    declare Jobs."""
    require(w)
    got = pj.set_project(w, project, members=[(user_of(m), ["Job"], list(tools)) for m, tools in entries.items()])
    if got is not None and got.get("outcome") != "registered":
        raise AssertionError(f"drome answered the project {project} {got.get('outcome')!r}, with the reasons "
                             f"{got.get('reasons')!r}")


def declare_job(w, member, tools):
    """A job of one program node granted exactly `tools`, declared by `member` into its project:
    drome's answer, kept as the scenario's."""
    from support import exports as ex
    from support import programs
    pl.require(w, AREA)
    user = user_of(member)
    project = project_of(w, user)
    n = state(w)["jobs"] = state(w).get("jobs", 0) + 1
    doc = ex.job_doc(w, f"jd{n}", project, [(NODE, ex.program(w, programs.done(), list(tools)))])
    answer = ex.submit(w, doc, user)
    w.answer = [answer]
    state(w)["declared"] = {"member": member, "project": project, "tools": list(tools)}
    return answer


def calling_script(node, reference):
    """One call of `reference`, whatever it answers, then bytes of the node's own."""
    from support import programs
    body = json.dumps({"tool": reference, "arguments": {"id": f"{node}-{programs.nonce()}"}},
                      sort_keys=True, separators=(",", ":"))
    return (f"cd /tmp; {programs.UNIT} POST /v1/tool/call {programs.q(body)} > c.out 2>&1; "
            + programs.emit_unique(node))


def grant_job(w, project, reference, name="jout"):
    """BS-878: a job of `project` whose one program node is granted `reference` and makes one call
    of it, declared by the owner; drome's answer, kept as the scenario's."""
    from support import exports as ex
    require(w)
    spec = ex.program(w, calling_script(NODE, reference), [reference])
    doc = ex.job_doc(w, name, project, [(NODE, spec)], policy=ex.approver_policy(w, project))
    answer = ex.submit(w, doc)
    w.answer = [answer]
    tool = reference.split(".")[0]
    ex.state(w)["granted"] = {"tool": tool, "project": project}   # where "the job is rejected" reads it
    state(w)["grant"] = {"job": name, "project": project, "reference": reference}
    return answer


def output_use(w):
    """The use restrictions of the output of BS-878's job, once its node has ended."""
    from support import exports as ex
    g = state(w).get("grant")
    if g is None:
        raise AssertionError("the scenario submitted no job granting a call of the outside Tool")
    states = ex.ended(w, g["job"], [NODE])
    digest = ex.published(w, g["job"], NODE)
    labels = w.api.labels(digest)
    use = (labels or {}).get("use") if isinstance(labels, dict) else None
    return use, labels, states


# --- BS-875: a reference to a call its Tool does not list

PLACES = ('its "tools"', 'its "proposes"', 'its "approval.tools"', 'its resolver\'s "tools"')


def naming_in(place, reference, model):
    """An agent node on `model` naming `reference` in `place`, and otherwise only calls the Tool
    `kit` lists."""
    if place not in PLACES:
        raise AssertionError(f"BS-875's places are {', '.join(PLACES)}, not {place!r}")
    tool = reference.split(".")[0]
    spec = {"model": model, "tools": [f"{tool}.read"]}
    if place == PLACES[0]:
        spec["tools"] = [reference]
    elif place == PLACES[1]:
        spec["proposes"] = [reference]
    elif place == PLACES[2]:
        spec["tools"] = [f"{tool}.write"]
        spec["approval"] = {"mode": "preApproved", "tools": [reference], "targets": ["d1"], "count": 1}
    else:
        spec["resolver"] = {"tools": [reference]}
    return spec


def declare_naming(w, node, reference, place):
    from support.world import KNOWN_MODEL
    require(w)
    ensure_kit(w)
    if KNOWN_MODEL not in w.models:
        w.register_model(KNOWN_MODEL)
    w.job_name = w.job_name or "j1"
    doc = w.job_doc(w.job_name, [(node, naming_in(place, reference, KNOWN_MODEL))])
    return w.submit([doc])


# --- BS-876, BS-879 and BS-880: program nodes that call


def caller(w, node, tool, references, arguments, retries=None):
    """`node`, a program node granted `tool`, that calls each of `references` with `arguments`,
    each answer reported whole (support/ext_tools.py)."""
    from support import ext_tools as xt
    xt.program_node(w, node, [tool])
    xt.set_script(w, node, xt.calls_script(node, [(r, arguments) for r in references]))
    if retries is not None:
        w.node_spec(node)["recovery"] = {"transient": {"retries": retries}}


def timed_out(text):
    return re.search(r"tim(e|ed)[ -]?out", text, re.I) is not None

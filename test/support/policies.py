# SPDX-License-Identifier: Apache-2.0
"""Area 5.2's world: the base policy's rules in a policy, a policy's versions and the layers an
attempt records, and what leaves drome (BEHAVIOUR-SPECS.md, 5.2; ARCHITECTURE.md, "drome's API,
from area 5.2").

- **The owner's policy** is the `Policy` of the job, as in the earlier areas (World.policy). **The
  project's policy** is the one `drome serve --project-policy` names, registered before drome is
  started with it (World keeps what is registered over a restart); from area 6.1, the `policy` of
  the Project `default`, which the owner declares (support/projects.py).
- **A job that holds an attempt**, to change a policy under it, polls the reads tool GATE
  (programs.hold, programs.hold_then_retry), answered node by node: the test lets an attempt go by
  changing its answer. Attempts that start one after another are those of a node that fails when
  GATE says so (programs.churn).
- **What an attempt records** is read from the job log: `attempt-started`'s identity, and the
  identity of each call it made (ARCHITECTURE.md, "What an attempt records").
- **What leaves drome** is captured by the preloaded library of doubles/connect_log.c, which sees
  drome's own process, and at the registry double, which sees the image fetched through containerd
  (doubles/connections.py).
"""
import os
import time

from doubles import connections, control
from support import programs
from support.process import supports

# The three limits a scenario changes at once (BS-181), each as it is at first and once changed.
# None of them is read by a test program, and none changes what a unit may do.
LIMITS = {"loopThreshold": (1000, 2000), "maxWidth": (4, 5),
          "candidateRetentionSeconds": (1000, 2000)}
PROJECT_LIMIT = ("loopThreshold", 500, 400)   # what the project's policy tightens, then tightens
FIRST = "n1"      # the node that holds an attempt
CHURN = "n2"      # the node whose attempts start one after another (BS-181)
RETRIES = 12      # how many attempts the churning node's failures start after its first
CHECKPOINT = "held.json"
ISOLATION = "full"
IDLE_SECONDS = "DROME_IDLE_SECONDS"   # "an hour", as ARCHITECTURE.md, "For the test session", says
IDLE_DEFAULT = 60
REPOSITORY = "drome-test/program"

# What a policy that relaxes a rule of the base policy sets, by the wording of the scenario: the
# field, the value, and the rule it breaks (ARCHITECTURE.md, "The base policy's rules in a policy").
RELAX = {
    "make unlabelled artifacts public": ("baseRules.unlabelledArtifacts", "public", "FS-155"),
    'remove the reserved risk class "delete"': ("baseRules.reservedClasses",
                                                ["spend", "send-outside"], "FS-216"),
    "allow an outbound connection outside any task": ("baseRules.egress", "any", "FS-252"),
}


# --- the policy of a job, in its layers


def owner_name(w):
    return w.policy_name()


def project_name(w):
    return f"project-policy-{w.job_name}"


def owner_version(w):
    """The version of the owner's policy last registered, `<name>@<version>`."""
    return f"{owner_name(w)}@{w.policy_version}"


def project_version(w):
    return f"{project_name(w)}@{w.layers['project_version']}" if w.layers.get("project") is not None \
        else None


def start_limits(w, job):
    """The owner's policy of `job` with each limit at its first value, and the retries the
    scenario's nodes need."""
    policy = w.policy_of(job)
    for key, (first, _) in LIMITS.items():
        policy[key] = first
    policy.setdefault("recovery", {})["maxTransientRetries"] = RETRIES
    return policy


def change_limits(w, keys):
    """Registers the next version of the owner's policy with `keys` at their second value."""
    for key in keys:
        w.policy[key] = LIMITS[key][1]
    w.apply([w.policy_manifest()])


def project_manifest(w):
    """The project's policy, as its next version: the limits it declares, the channel, and the mode."""
    w.layers["project_version"] = w.layers.get("project_version", 0) + 1
    spec = dict(w.layers["project"])
    if w.channel and "notify" not in spec:
        spec["notify"] = w.channel
    return {"apiVersion": "drome/v0", "kind": "Policy",
            "metadata": {"name": project_name(w), "version": w.layers["project_version"]},
            "spec": spec}


def set_project(w, spec):
    """Registers the project's policy, and starts drome again with it as the project layer, over
    the same state: what is registered stays registered. Done before the job is admitted."""
    if w.job_id:
        raise AssertionError("drome cannot be started with a project policy once the job is admitted")
    w.api  # noqa: B018 - drome must be there before anything is registered
    w.layers["project"] = dict(spec)
    w.apply([project_manifest(w)])
    if w.projects_built():
        # From area 6.1 a project's policy is its Project's `policy`; the flag is gone.
        from support import projects
        w.project_extra["default"] = {"policy": project_name(w)}
        projects.declare_all(w)
        return
    restart(w, ["--project-policy", project_name(w)])


def change_project(w, key, value):
    w.layers["project"][key] = value
    w.apply([project_manifest(w)])


def restart(w, extra=(), env=None):
    """drome started again over the same state, with `extra` added to its command and `env` to its
    environment: the registry it may pull from, the capture, the project policy. Nothing of the job
    has happened yet."""
    if w.job_id:
        raise AssertionError(f"drome cannot be started with {' '.join(extra)} once the scenario's "
                             "job is admitted")
    for flag in [e for e in extra if e.startswith("--")]:
        if not supports(w.drome.bin, flag):
            raise AssertionError(f"not implemented: drome serve takes no {flag}")
    w.drome.stop()
    if w.drome.socket.exists():
        w.drome.socket.unlink()
    w.drome.extra = list(w.drome.extra) + list(extra)
    w.drome.env.update(env or {})
    w.start_error, w._api, w.built = None, None, None
    w.start()
    if w.start_error:
        raise AssertionError(f"drome started again{' with ' + ' '.join(extra) if extra else ''}: "
                             f"{w.start_error}")


# --- the job that holds an attempt


def gate(w):
    """The reads tool the nodes poll, registered once."""
    if programs.GATE not in w.doubles:
        w.add_tool(programs.GATE, "reads")
    return w.doubles[programs.GATE]


def answer_node(w, node, results=(), then=None):
    gate(w).control("answer", {"match": {"node": node}, "results": list(results), "then": then})


def let_go(w, node, answer=programs.GATE_GO):
    """What GATE answers `node` from now on: the polls it has answered stay as they were."""
    gate(w).control("unanswer", {"match": {"node": node}})
    answer_node(w, node, then=answer)


def polls(w, node):
    """GATE's polls by `node`'s attempts so far."""
    return [e for e in gate(w).received() if (e.get("arguments") or {}).get("node") == node]


def holding_job(w, job, churning=False):
    """`job`: the node FIRST holds its first attempt at GATE; with `churning`, a second node
    fails RETRIES times, one attempt after another, before it ends; without, the first node
    fails once it is let go, and its next attempt ends (BS-274, BS-182). The policy of the job is
    the owner's, with the limits LIMITS at their first values. Built once."""
    if w.layers.get("job") == job:
        return
    w.job_name, w.node_name = job, FIRST
    gate(w)
    start_limits(w, job)
    first = w.program(FIRST, programs.hold(FIRST) if churning
                      else programs.hold_then_retry(FIRST, CHECKPOINT))
    first["tools"] = [programs.REPORTER, programs.GATE]
    answer_node(w, FIRST, then=programs.GATE_WAIT)
    if churning:
        second = w.program(CHURN, programs.churn(CHURN))
        second["tools"] = [programs.REPORTER, programs.GATE]
        second["recovery"] = {"transient": {"retries": RETRIES, "backoffSeconds": 0}}
        answer_node(w, CHURN, results=[programs.GATE_FAIL] * RETRIES, then=programs.GATE_GO)
    else:
        first["checkpoint"] = CHECKPOINT
        first["recovery"] = {"transient": {"retries": 1, "backoffSeconds": 0}}
    w.layers["job"] = job


def run_until_holding(w):
    """Admits the job and waits until its first attempt is polling its gate: running, and calling."""
    w.ensure_applied()
    w.wait_for(f"{FIRST} polling its gate", lambda: polls(w, FIRST))
    return w.log()


# --- what an attempt records


def identities(log, attempt):
    """The identity of `attempt` in its own record and in each of its calls' intents, in order,
    each as (owner version, project version). The "owner version" is `policyVersion`, the job's
    own policy, which these areas call the owner's (ARCHITECTURE.md, fixes-20: it stays the
    job's); the Policy `owner` of `shared` is `ownerPolicyVersion`, not read here."""
    out = []
    for r in log.kind("attempt-started", attempt=attempt) + [
            i for i in log.kind("intent") if i["body"].get("attempt") == attempt]:
        identity = r["body"].get("identity") or {}
        out.append((identity.get("policyVersion"), identity.get("projectPolicyVersion")))
    return out


def versions_of(log, attempt):
    """What `attempt` recorded: the (owner version, project version) every record of it holds. A
    record that holds another is a mix, which FS-254 forbids."""
    got = identities(log, attempt)
    if not got:
        raise AssertionError(f"the log holds no record of {attempt}")
    if len(set(got)) != 1:
        raise AssertionError(f"the records of {attempt} do not agree on the policy versions they "
                             f"ran under: {sorted(set(map(str, got)))}")
    return got[0]


def admitted_versions(log):
    """`policies` of the admitted record, with the job's own policy under `job` (ARCHITECTURE.md,
    "What an attempt records"; "The trust boundary and the session's surface, for batch fixes-20",
    "What the records hold", FS-964). From fixes-20 the record holds {"owner", "project", "job"},
    `owner` being the Policy `owner` of `shared` or null; a record written before holds no `job`,
    and the job's policy under `owner`. So `job` is read when the record has it, `owner` when it
    does not, as templates.policy_named() reads it; the returned dict always has `job`."""
    admitted = log.kind("admitted")
    if not admitted:
        raise AssertionError("the log holds no admitted record")
    got = admitted[0]["body"].get("policies")
    if not isinstance(got, dict) or "project" not in got or not ("job" in got or "owner" in got):
        raise AssertionError(f"the admitted record's policies are {got!r}, not {{\"owner\", "
                             "\"project\", \"job\"}")
    return dict(got, job=got["job"] if "job" in got else got.get("owner"))


def new_attempt(w, node=FIRST, after=1):
    """The attempt of `node` that starts once `after` have, and that attempt's id."""
    got = w.wait_for(f"attempt {after + 1} of {node} started",
                     lambda: (lambda a: a if len(a) > after else None)(w.attempts_started(node)))
    return got[after]["attempt"]


def policy_record(w, name):
    """GET /v0/policies/<name>: {"name", "versions": [{"version", "by", "at", "digest"}]}."""
    got = w.api.policy(name)
    if not isinstance(got, dict) or not isinstance(got.get("versions"), list):
        raise AssertionError(f"client.policy({name}) answered {got!r}, not {{\"name\", "
                             "\"versions\": [...]}")
    return got


def unregistered(w, name):
    """True if drome has no policy of that name: it refuses the read, as a policy that is not
    registered (ARCHITECTURE.md, "A policy's versions and who wrote them")."""
    api = w.api
    try:
        api.raw.policy(name)
    except api.absent():
        return True
    except api.drome.NotReachable as e:
        raise AssertionError(f"drome not reachable: policy({name}): {e}") from None
    except AttributeError:
        raise AssertionError("not implemented: the client has no policy()") from None
    return False


# --- a policy that relaxes a rule of the base policy


def relaxing(w, relax):
    """A Policy manifest that sets one `baseRules` field looser than the base policy's."""
    field, value, rule = RELAX[relax]
    spec = {"baseRules": {field.split(".", 1)[1]: value}}
    if w.channel:
        spec["notify"] = w.channel
    name = "relaxed-" + {"unlabelledArtifacts": "unlabelled", "reservedClasses": "reserved",
                         "egress": "egress"}[field.split(".", 1)[1]]
    return {"apiVersion": "drome/v0", "kind": "Policy",
            "metadata": {"name": name, "version": 1}, "spec": spec}, field, rule


# --- a job whose program image is fetched, and what leaves drome


def fetching_job(w, job, node="n1"):
    """`job`: one program node whose image is the registry double's, in no containerd, which
    blocks with a question once and, when a person answers, ends. Its policy requires `full`
    isolation, and the tests' user is the person who answers. drome is started again with the
    registry named as one to speak to over plain HTTP."""
    from pathlib import Path
    w.job_name, w.node_name = job, node
    reg = w.layers.get("registry")
    if reg is None:
        root = Path(w.tmp) / "registry"
        reg = control.registry(root, REPOSITORY, programs.nonce(), f"marker-{programs.nonce()}")
        w.doubles["registry"] = reg
        w.layers["registry"] = reg
        restart(w, ["--insecure-registry", reg.host])
    token = f"ANSWERED-{programs.nonce()}"
    w.program(node, programs.blocks_until_answered(node, token, "which one is meant?",
                                                   ends=True), image=reg.ref)
    w.layers["answer"] = token
    policy = w.policy_of(job)
    policy["approvers"] = [w.me()]
    return reg


def capture(w):
    """drome started again under the capture of its connections, unless it is."""
    if w.layers.get("capture") is not None:
        return w.layers["capture"]
    try:
        cap = connections.Capture(w.tmp / "connections.log")
    except connections.Unavailable as e:
        raise AssertionError(f"the connections of drome cannot be captured on this host: {e}")
    w.layers["capture"] = cap
    restart(w, env=cap.env())
    return cap


def idle_seconds():
    try:
        return float(os.environ.get(IDLE_SECONDS) or IDLE_DEFAULT)
    except ValueError:
        raise AssertionError(f"{IDLE_SECONDS} is not a number of seconds") from None


def run_after_idle(w):
    """Everything the job needs that is not itself a call of it — its tools, and the channel —
    registered; then drome idle for `idle_seconds()`; then the job run until it ends: its question
    answered by the tests' user, as a person would. The moments are kept: from `idle_from` the
    capture belongs to the scenario, and from `admitted_at` to the job."""
    w.ensure_channel()
    w.ensure_default_check()
    w.complete_nodes()
    w.layers["idle_from"] = time.time()
    time.sleep(idle_seconds())
    w.layers["admitted_at"] = time.time()
    w.ensure_applied()
    q = w.wait_for(f"{w.node_name} blocked with a question", lambda: w.questions(w.node_name))[0]
    w.api.answer(w.job_id, q["question"], w.layers["answer"])
    w.settle()
    w.layers["settled_at"] = time.time()


def endpoints(w):
    """Where each double of the scenario listens, as `host:port` → its name: what drome connects
    to when it makes a call."""
    return {f"127.0.0.1:{d.port}": name for name, d in w.doubles.items() if hasattr(d, "port")}


def called(log):
    """The names of what the log records calls to: the tools and models of its intents, and a
    registry `host:port` for each image fetch."""
    names = set()
    for r in log.kind("intent"):
        t = r["body"].get("target") or {}
        names.add(str(t.get("name") or "").split("@")[0])
    for r in log.kind("image-fetch"):
        names.add(str(r["body"].get("host")))
    return names


def unexplained(w, log):
    """The captured connections that are no call recorded in `log`, each described, in the order
    they were made. What `capture` cannot see — a connection another process makes for drome — is
    seen where it arrives: each request the registry answered must be of an image the log records
    as fetched."""
    cap = w.layers["capture"]
    known = endpoints(w)
    recorded = called(log)
    start, admitted = w.layers["idle_from"], w.layers["admitted_at"]
    found = []
    reg = w.layers.get("registry")
    for e in cap.entries():
        if e["at"] < start:
            continue
        if e["call"] == "resolve":
            found.append(f"drome looked up the name {e['name']}")
            continue
        where = f"{e['host']}:{e['port']}"
        who = known.get(where)
        if e["at"] < admitted:
            found.append(f"drome connected to {where} ({who or 'unknown'}) while idle, before any "
                         "job existed to record a call")
        elif who is None:
            found.append(f"drome connected to {where}, which is no double of the scenario")
        elif (reg.host if who == "registry" else who) not in recorded:
            found.append(f"drome connected to {who} at {where}, and the log of the job records "
                         "no call to it")
    if reg is not None:
        if [r for r in reg.received() if r["at"] < admitted]:
            found.append("the registry was asked for something while drome was idle")
        if reg.received() and reg.host not in recorded:
            found.append(f"the registry {reg.host} was asked for the image, and the log records "
                         "no image fetch from it")
    return found

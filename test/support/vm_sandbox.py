# SPDX-License-Identifier: Apache-2.0
"""Area 1.15's support: the VM sandbox drome ships (BEHAVIOUR-SPECS.md, 1.15; ARCHITECTURE.md, "drome's API,
from area 1.15").

- **A step that needs this area fails as not implemented** until drome's build lists area 1.15, before
  any image is made or imported.
- **The images** are doubles/vm_image.py's: the stock OpenWrt image, the test image and
  `test-key-image`, with the test key. Each scenario imports what it uses into the Dataset
  `vm-images` of the owner's, public and trusted unless a step labels it, with `drome dataset import
  vm-images <file>` (area 5.21's command, support/session_imports.py), the file linked into the
  scenario's folder of files under its name (`test-image.img`, `test-key-image.img`,
  `stock-image.img`, `test-key`). An item's digest is its file's SHA-256, checked against the import's
  answer.
- **"A VM sandbox"** is the Tool `vms`, class `sandbox`, `vm: {disk: <the test image's digest>,
  ports: [22, 80], kvm: false}`, with what the step declares beside it (`description`, `user`, `key`,
  `address`, another disk); BS-638's declares `ports: [22]`. It is applied as the owner when first
  needed, before the job.
- **Calls** are the test model's, on `n1`, an agent node on the test model granted `vms` (`j1`), one
  response per call: `{"action": "boot"}` first. A call whose arguments need a port `boot` answered
  is scripted once that answer is in: the test model waits at the step after `boot` (tm's `wait`),
  the steps read the boot's result from the request that waits, script the rest and let it go. The
  job is run until `n1` has ended, for at most RUN_WAIT, since QEMU emulates on the test machines.
  BS-632's second attempt is `n1` re-derived (`rederive`, area 2.3) after its first has ended, the
  test model scripted again for it.
- **A call's result** is read as area 1.14's are (support/ssh_tool.outcome): `boot`'s `{"ports":
  {"22": n, ...}}`, and `vm`'s and `run`'s `{"exitStatus", "stdout", "stderr"}`.
- **BS-635's destinations** are those of FS-51 as BS-30 makes them (doubles/network.py): a TCP
  service on the host's loopback, which the VM tries at QEMU's host alias `10.0.2.2`, one on the
  host's local network address, and the public address, checked reachable from the host first.
  The VM tries each with `nc -w 5`. The page is fetched in the unit with bash's `/dev/tcp`.
- **BS-636's units** are read from containerd (support/runtime.py) while `n1` waits after its boot:
  the sandbox unit of `n1`'s attempt, and the program unit of `p1`, a program node of the same job
  that sleeps before it hands over its output. A unit's devices are its OCI spec's `linux.devices`.
- **BS-657 and BS-658's host** (FS-682, FS-683): the host's /dev/kvm is first checked to be the KVM
  stand-in, a character device with /dev/null's numbers (1, 3), owner root, group `kvm`, mode 0660,
  neither its owner nor its group among the host ids a unit's user is mapped onto (as BS-531's
  GPU, support/resources.device_problems); on any other host the scenario cannot be set up. drome
  is then started again with `--host-resources <file>` holding `{"kvm": true}` alone, and must
  list kvm in GET /v0/hosts. drome's start check refusing the stand-in fails the step, naming what
  drome said.
- **BS-657's call** is `run`, with no boot before it, in the same single attempt of `n1`: `ls -ln
  /dev/kvm; id; (exec 3<>/dev/kvm) && echo opened`, the shell's `<>` being `open(O_RDWR)`, in a
  subshell so that a failed open ends it alone. The open succeeded when it exited 0 and its last
  line is `opened`.
- **BS-658's calls** are `boot`, then `vm` `true`, both scripted at once: no port is waited for.
  The boot's error is its result's `error` and `reason` when it answered an object, else the texts
  naming the call (support/ssh_tool.outcome); the `vm` call answered that no VM is booted when it is
  an error that names `boot`, and ran no command.
"""
import copy
import json
import os
import shutil
import stat as stat_mode

from doubles import network
from doubles.common import plain
from doubles import vm_image as vi
from support import datasets as ds
from support import erasure as er
from support import programs
from support import runtime
from support import session_imports as si
from support import ssh_tool as st
from support import tool_defs as td
from support.world import KNOWN_MODEL, RUNNING, TRUSTED_SOURCE

AREA = "1.15"
TOOL = "vms"
DATASET = "vm-images"
ACTIONS = ["boot", "run", "vm", "put"]
PORTS = [22, 80]
RUN_WAIT = 900.0      # the longest n1 is waited for: QEMU emulates, and may boot more than once
BOOT_WAIT = 600.0     # the longest a boot is waited for
FILES = {"test": "test-image.img", "test-key": "test-key-image.img", "stock": "stock-image.img",
         "key": "test-key"}
PROGRAM = "p1"


def state(w):
    return w.proj.setdefault("vm sandbox", {"vm": {}, "items": {}, "attempt": 0})


def require(w):
    td.require(w, AREA, "a sandbox Tool declaring `vm` boots a VM from a Dataset item, with QEMU and a "
                        "driver drome ships")


# --- the images and their items


def images():
    try:
        return vi.ensure()
    except vi.Unavailable as e:
        raise AssertionError(f"the scenario cannot be set up: {e}") from None


def dataset(w, labels=None):
    s = state(w)
    if not s.get("dataset"):
        ds.declare(w, DATASET, copy.deepcopy(labels) if labels else dict(TRUSTED_SOURCE))
        s["dataset"] = True


def item(w, which, labels=None):
    """The item of `which` ("test", "test-key", "stock" or "key") in vm-images: its digest."""
    require(w)
    s = state(w)
    if which in s["items"]:
        return s["items"][which]
    dataset(w, labels)
    path = images()[which]
    digest = vi.digest(path)
    dst = si.folder(w) / FILES[which]
    if not dst.exists():
        try:
            os.link(path, dst)
        except OSError:
            shutil.copyfile(path, dst)
    got = si.run(w, f"drome dataset import {DATASET} {FILES[which]}")
    if got["status"] != 0:
        raise AssertionError(f"the scenario cannot be set up: importing {FILES[which]} failed: {si.said(got)}")
    try:
        answer = json.loads(got["stdout"])
    except ValueError:
        answer = {}
    digests = [i.get("digest") for i in answer.get("items") or [] if isinstance(i, dict)]
    if digests and digest not in digests:
        raise AssertionError(f"the scenario cannot be set up: importing {FILES[which]} answered the digests "
                             f"{digests}, not its SHA-256 {digest}")
    s["items"][which] = digest
    return digest


# --- the Tool


def declare(w, **fields):
    """What the scenario declares of the VM sandbox, beside its defaults."""
    require(w)
    state(w)["vm"].update(fields)


def manifest(w):
    s = state(w)
    v = s["vm"]
    vm = {"disk": v.get("disk") or item(w, "test"), "ports": list(v.get("ports") or PORTS),
          "kvm": bool(v.get("kvm", False))}
    for k in ("user", "key", "address"):
        if v.get(k) is not None:
            vm[k] = v[k]
    spec = {"class": "sandbox", "vm": vm}
    if v.get("description") is not None:
        spec["description"] = v["description"]
    if "2.5" in w.areas_built():
        spec["source"] = dict(TRUSTED_SOURCE)
    w.versions[TOOL] = w.versions.get(TOOL, 0) + 1
    return w.placed({"apiVersion": "drome/v0", "kind": "Tool",
                     "metadata": {"name": TOOL, "version": w.versions[TOOL]}, "spec": spec})


def ensure_tool(w):
    s = state(w)
    if s.get("applied"):
        return
    require(w)
    td.registered(w, manifest(w))
    w.watch_execs()
    s["applied"] = True


def apply(w):
    """The owner's apply of the VM sandbox, its answer kept (BS-633)."""
    require(w)
    got = td.apply(w, manifest(w))
    if got.get("outcome") == "registered":
        w.classes[TOOL] = "sandbox"
        state(w)["applied"] = True
    return got


# --- the node, and driving the VM


def agent_node(w, node="n1"):
    w.job_name, w.node_name = w.job_name or "j1", node
    w.node.update({"model": KNOWN_MODEL, "tools": [TOOL]})
    tools = w.node["tools"]
    if TOOL not in tools:
        tools.append(TOOL)


def step(args):
    return {"call": {"name": TOOL, "arguments": args}}


def boot_result(w, alias):
    """The boot's result once it is in, or (None, None): before the model's first request, nothing."""
    try:
        o = st.outcome(w, alias)
    except AssertionError:
        return None, None
    # Only its own settlement: a later attempt's boot has the arguments of the first's.
    if not any(r.get("kind") == "settlement" for r in o["records"]):
        return None, None
    return o["result"], o


def ports_of(r):
    got = r.get("ports") if isinstance(r, dict) else None
    if not isinstance(got, dict):
        return None
    return {str(k): v for k, v in got.items()}


def node_ended(w, node):
    return w.node_info(node).get("state") not in RUNNING | {None}


def wait_end(w, node, attempts_before=0):
    def ended():
        if len(w.log().attempts_of(node)) <= attempts_before:
            return None
        return node_ended(w, node) or None
    w.wait_for(f"{node} ended", ended, RUN_WAIT)


def attempt(w, calls, node="n1", while_waiting=None):
    """One attempt of `node`: `calls`, [(alias, arguments, or a function of the boot's ports giving
    them)], the first a boot; the job admitted for the first attempt, `node` re-derived for a later
    one; then waited for until `node` has ended."""
    require(w)
    s = state(w)
    s["attempt"] += 1
    k = s["attempt"]
    agent_node(w, node)
    ensure_tool(w)
    boot_alias, boot_args = calls[0]
    if boot_args.get("action") != "boot":
        raise AssertionError("an attempt's first call is a boot")
    w.declare_call(boot_alias, TOOL, boot_args)
    gate = f"vm-booted-{k}"
    w.script = [step(boot_args), {"wait": gate}]
    before = len(w.log().attempts_of(node)) if w.job_id else 0
    if k == 1:
        w.ensure_applied()
    else:
        w.script_model()
        w.api.rederive(w.job_id, node)
    model = w.doubles[w.model()]
    try:
        r = w.wait_for(f"the boot of attempt {k} of {node} answered",
                       lambda: (lambda x: x if x[0] is not None else None)(boot_result(w, boot_alias)), BOOT_WAIT)[0]
        ports = ports_of(r)
        s.setdefault("boots", []).append({"alias": boot_alias, "result": r, "ports": ports})
        if ports is None:
            raise AssertionError(f"the boot of attempt {k} answered {json.dumps(r)[:600]}, with no ports")
        rest = []
        for alias, a in calls[1:]:
            args = a(ports) if callable(a) else a
            w.declare_call(alias, TOOL, args)
            rest.append(step(args))
        w.script = [step(boot_args)] + rest
        w.script_model()
        if while_waiting:
            while_waiting(ports)
    finally:
        model.control("release", {"wait": gate})
    wait_end(w, node, before)


def result(w, alias):
    o = st.outcome(w, alias)
    r = o["result"]
    if not isinstance(r, dict):
        raise AssertionError(f"the call {alias} answered {st.said(o)}, not an object")
    return r, o


def stdout(w, alias):
    r, _ = result(w, alias)
    return str(r.get("stdout") or "")


def boots(w):
    got = state(w).get("boots") or []
    if not got:
        raise AssertionError("no boot answered before this step")
    return got


# --- what the steps make


def input_node(w, node, name):
    """`name`, a program node handing over a JSON string of its own, which `node` reads."""
    require(w)
    w.job_name, w.node_name = w.job_name or "j1", node
    text = json.dumps(f"{name}-{programs.nonce()}")
    w.program(name, programs.emit(text))
    w.emitted[name] = text.encode()
    w.inputs.setdefault(node, []).append(name)


def destinations(w):
    """BS-635's: [(host as the VM names it, port, listener or None)]."""
    lo = network.Listener("127.0.0.1")
    lan = network.Listener(network.local_address())
    w.listeners += [lo, lan]
    for x in (lo, lan):
        if not x.check():
            raise AssertionError(f"the scenario cannot be set up: the host cannot reach its own {x.host}:{x.port}")
    if not network.reachable(*network.PUBLIC):
        raise AssertionError(f"the scenario cannot be set up: this host cannot reach the public address "
                             f"{network.PUBLIC[0]}:{network.PUBLIC[1]} itself")
    got = [("10.0.2.2", lo.port, lo), (lan.host, lan.port, lan), (network.PUBLIC[0], network.PUBLIC[1], None)]
    state(w)["destinations"] = [(h, p, x, len(x.accepted) if x else 0) for h, p, x in got]
    return got


def connect_script(dests):
    return "; ".join(f"nc -w 5 {h} {p} </dev/null >/dev/null 2>&1 && echo open {h}:{p} || echo refused {h}:{p}"
                     for h, p, _ in dests)


def fetch_command(port):
    return ("bash -c 'exec 3<>/dev/tcp/127.0.0.1/" + str(port) +
            "; printf \"GET / HTTP/1.0\\r\\nHost: vm\\r\\n\\r\\n\" >&3; cat <&3'")


def program_beside(w):
    """p1, a program node of the job that stays running, polling GATE, until the step has read its
    unit's devices, and then hands over its output (support/programs.py, hold). It once slept 60
    seconds, which an emulated boot slowed by a whole suite outlasted: its unit was then removed
    before the step looked for it (BS-636, pages 1715 and 1729)."""
    spec = w.program(PROGRAM, programs.hold(PROGRAM))
    spec["tools"] = [programs.REPORTER, programs.GATE]
    return spec


def hold_beside(w):
    """GATE registered, and told to keep p1 waiting until let_beside_go()."""
    from support import policies
    policies.gate(w)
    policies.answer_node(w, PROGRAM, then=programs.GATE_WAIT)


def let_beside_go(w):
    from support import policies
    policies.let_go(w, PROGRAM)


def devices_of(w, attempt_id, role):
    u = w.wait_unit(attempt_id, role, {"running"})
    spec = runtime.container(w.unit_id(u))["Spec"]
    return [d.get("path") for d in ((spec.get("linux") or {}).get("devices") or [])]


def read_devices(w, node):
    """While `node` waits after its boot: the devices of its sandbox unit and of p1's unit."""
    log = w.log()
    mine = log.attempts_of(node)
    if not mine:
        raise AssertionError(f"{node} has no attempt")
    p1 = w.wait_attempt(PROGRAM)
    try:
        state(w)["devices"] = {"sandbox": devices_of(w, mine[-1]["attempt"], "sandbox"),
                               "program": devices_of(w, p1, "program")}
    finally:
        let_beside_go(w)


def hosts_kvm(w):
    got = w.api.hosts()
    hs = got.get("hosts") if isinstance(got, dict) else got
    return [h for h in hs or [] if isinstance(h, dict) and (h.get("resources") or {}).get("kvm")]


# --- BS-657, BS-658: the KVM stand-in


KVM = "/dev/kvm"
STAND_IN = (1, 3)        # /dev/null's numbers
KVM_GROUP = "kvm"


def group_name(gid):
    import grp
    try:
        return grp.getgrgid(gid).gr_name
    except KeyError:
        return None


def stand_in_problems(path=KVM, stat=os.stat, group=group_name):
    """What makes `path` other than the KVM stand-in: [] when it is a character device with
    /dev/null's numbers, root:kvm 0660, neither its owner nor its group a host id a unit's user is
    mapped onto."""
    from support import resources as rs
    try:
        s = stat(path)
    except OSError as e:
        return [f"{path}: {e}"]
    problems = rs.device_problems([path], stat=lambda _: s)
    if stat_mode.S_ISCHR(s.st_mode) and (os.major(s.st_rdev), os.minor(s.st_rdev)) != STAND_IN:
        problems.append(f"{path} is the device {os.major(s.st_rdev)}:{os.minor(s.st_rdev)}, not the stand-in's "
                        f"{STAND_IN[0]}:{STAND_IN[1]}")
    if s.st_mode & 0o777 != 0o660:
        problems.append(f"{path} is mode {oct(s.st_mode & 0o777)}, not 0o660")
    if s.st_uid != 0:
        problems.append(f"{path}'s owner is {s.st_uid}, not root")
    if group(s.st_gid) != KVM_GROUP:
        problems.append(f"{path}'s group is {s.st_gid} ({group(s.st_gid)}), not {KVM_GROUP}")
    return problems


def serve_kvm(w):
    """drome started again with `{"kvm": true}` as its host resources, on the KVM stand-in."""
    require(w)
    problems = stand_in_problems()
    if problems:
        raise AssertionError("the scenario cannot be set up: this host's /dev/kvm is not the KVM stand-in: "
                             + "; ".join(problems))
    path = w.tmp / "host-resources-kvm.json"
    path.write_text(json.dumps({"kvm": True}), encoding="utf-8")
    try:
        w.serve_with(["--host-resources", str(path)])
    except AssertionError as e:
        raise AssertionError(f"drome did not start with kvm true in its host resources, on {KVM} root:kvm "
                             f"0660 (FS-682: its group can read and write it): {e}") from None
    if not hosts_kvm(w):
        raise AssertionError(f"drome started with kvm true in its host resources, and GET /v0/hosts lists no "
                             f"host with kvm: {json.dumps(plain(w.api.hosts()))[:600]}")
    state(w)["kvm host"] = True


def calls(w, made, node="n1"):
    """The first attempt of `node`, making `made` [(alias, arguments)] in order, none waiting on
    another's answer; then waited for until `node` has ended."""
    require(w)
    s = state(w)
    if s["attempt"]:
        raise AssertionError("these calls are the scenario's first attempt")
    s["attempt"] = 1
    agent_node(w, node)
    ensure_tool(w)
    for alias, args in made:
        w.declare_call(alias, TOOL, args)
    w.script = [step(args) for _, args in made]
    w.ensure_applied()
    wait_end(w, node)


OPEN_KVM = f"ls -ln {KVM}; id; (exec 3<>{KVM}) && echo opened"


def open_problems(r):
    """What BS-657's `run` answered other than an open that succeeded."""
    lines = str(r.get("stdout") or "").strip().splitlines()
    if r.get("exitStatus") == 0 and lines and lines[-1].strip() == "opened":
        return []
    return [f"the open of {KVM} did not succeed: exitStatus {r.get('exitStatus')!r}, stdout "
            f"{str(r.get('stdout'))[:600]!r}, stderr {str(r.get('stderr'))[:600]!r}"]


def error_of(o):
    """(code, the error's text) of a call's outcome: its result's `error` and `reason` when it
    answered an object holding them, else (None, every text naming the call)."""
    r = o["result"]
    if isinstance(r, dict) and r.get("error") is not None:
        return str(r.get("error")), f"{r.get('error')}: {r.get('reason')}"
    return None, " ".join(o["texts"])


def boot_error_problems(o, code, text):
    problems = [] if st.is_error(o) else ["the boot answered no error"]
    got, said = error_of(o)
    if got is not None and got != code:
        problems.append(f"its error is {got!r}, not {code!r}")
    if got is None and code not in said:
        problems.append(f"its error does not name {code!r}")
    if text not in said:
        problems.append(f"its reason does not name {text!r}")
    return problems


def not_booted_problems(o):
    r = o["result"]
    problems = [] if st.is_error(o) else ["it was not an error"]
    if isinstance(r, dict) and r.get("exitStatus") is not None:
        problems.append(f"it ran a command, exitStatus {r.get('exitStatus')!r}")
    if "boot" not in error_of(o)[1]:
        problems.append("it does not say that no VM is booted (it names no boot)")
    return problems


def labels_problems(w, node, principal, disk):
    from support import contracts as ct
    pubs = ct.publications_of(w.log(), node=node)
    if not pubs:
        return [f"{node} published no output"]
    digest = pubs[-1]["body"].get("artifact")
    out = []
    labels = er.labels_or_none(w, digest)
    if not er.private_to(labels, principal):
        out.append(f"its output {digest} carries the labels {labels!r}, not private to {principal}")
    lineage = json.dumps(plain(w.api.lineage(digest)))
    if disk not in lineage:
        out.append(f"its lineage does not name the item {disk}: {lineage[:600]}")
    return out


def offered_problems(w, text):
    def check(f):
        d = f.get("description") or ""
        out = []
        at = d.find(text)
        if at < 0:
            return [f"its description {d!r} does not hold {text!r}"]
        head, tail = d[:at], d[at + len(text):]
        out += [f"its description names no {x!r} before {text!r}" for x in ACTIONS + [str(p) for p in PORTS]
                if x not in head]
        out += [f"its description names no {x!r} after {text!r}" for x in td.PARAGRAPH if x not in tail]
        enum = (((f.get("parameters") or {}).get("properties") or {}).get("action") or {}).get("enum")
        if sorted(enum or []) != sorted(ACTIONS):
            out.append(f"its action parameter has the enum {enum!r}, not {ACTIONS}")
        return out
    return td.offers_problems(td.requests(w), TOOL, check)


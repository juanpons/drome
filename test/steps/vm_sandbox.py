# SPDX-License-Identifier: Apache-2.0
"""A VM sandbox drome ships (BEHAVIOUR-SPECS.md, 1.15; ARCHITECTURE.md, "drome's API, from area 1.15"): a
VM sandbox boots a fresh VM from a pinned disk item in the attempt's sandbox unit, runs commands in it
and beside it, copies inputs into it, is reached on forwarded ports, gets KVM only where the host lists
it, opens it through its group or fails, and is offered with drome's definition.

How the scenarios are set up is support/vm_sandbox.py's docstring.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from doubles import vm_image as vi  # noqa: E402
from support import agora as ag  # noqa: E402
from support import tool_defs as td  # noqa: E402
from support import types  # noqa: E402,F401
from support import vm_sandbox as vs  # noqa: E402
from support.records import sha256  # noqa: E402


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


BOOT = {"action": "boot"}


def vm(command):
    return {"action": "vm", "command": command}


def run(command):
    return {"action": "run", "command": command}


def put(name, path):
    return {"action": "put", "input": name, "path": path}


# --- the VM sandbox and its disk


@given('a VM sandbox declaring the description "{text:Name}"')
def declaring_description(context, text):
    vs.declare(context.world, description=text)


@given('a VM sandbox whose disk is the test image')
def disk_test_image(context):
    w = context.world
    vs.declare(w, disk=vs.item(w, "test"))


@given('a VM sandbox whose disk is "{image:Name}", the user "{user:Name}" and the key item of "{dataset:Name}"')
def disk_key_image(context, image, user, dataset):
    the("image", image, "test-key-image")
    the("user", user, vi.KEY_USER)
    the("Dataset", dataset, vs.DATASET)
    w = context.world
    vs.declare(w, disk=vs.item(w, "test-key"), user=user, key=vs.item(w, "key"))


@given('the stock image, the OpenWrt image unchanged, whose LAN is fixed at "{address:Name}", is an item of '
       '"{dataset:Name}"')
def stock_item(context, address, dataset):
    the("address", address, vi.LAN)
    the("Dataset", dataset, vs.DATASET)
    vs.item(context.world, "stock")


@given('a VM sandbox whose disk is the stock image, declaring the address "{address:Name}"')
def disk_stock(context, address):
    w = context.world
    vs.declare(w, disk=vs.item(w, "stock"), address=address, ports=[22])


@given('"{node:Name}" reads the input "{name:Name}"')
def reads_input(context, node, name):
    vs.input_node(context.world, node, name)


@given('the host\'s resources list "{resource:Name}", and its /dev/kvm is the KVM stand-in')
def host_lists_kvm_stand_in(context, resource):
    the("resource", resource, "kvm")
    vs.serve_kvm(context.world)


@given('a VM sandbox declaring "{field:Name}" true')
def declaring_true(context, field):
    the("field", field, "kvm")
    vs.declare(context.world, kvm=True)


@given('the host\'s resources list no "{resource:Name}"')
def host_lists_no(context, resource):
    the("resource", resource, "kvm")
    w = context.world
    vs.require(w)
    got = vs.hosts_kvm(w)
    if got:
        raise AssertionError(f"the scenario cannot be set up: the hosts {got} list kvm")


# --- the applies, and the jobs


@when('the owner applies a VM sandbox whose disk is a digest no Dataset holds, and a job granted it boots it')
def applies_unknown_disk(context):
    w = context.world
    vs.require(w)
    vs.declare(w, disk=sha256(f"no item {id(w)} {w.tmp}".encode()))
    got = vs.apply(w)
    if got.get("outcome") == "registered":
        vs.attempt(w, [("boot", BOOT)])


@when('the owner applies a VM sandbox whose disk is the test image, labelled private to "{principal:Name}", and a '
      'job granted it boots it')
def applies_private_disk(context, principal):
    w = context.world
    vs.require(w)
    disk = vs.item(w, "test", labels=ag.private_trusted(principal))
    vs.declare(w, disk=disk)
    vs.state(w)["principal"] = principal
    got = vs.apply(w)
    if got.get("outcome") != "registered":
        raise AssertionError(f"drome answered the VM sandbox {got.get('outcome')!r}, not registered: "
                             f"{got.get('reasons')}")
    vs.attempt(w, [("boot", BOOT)])


@when('a job granted a VM sandbox declaring "kvm" {value:Word} is submitted')
def job_kvm(context, value):
    w = context.world
    vs.require(w)
    kvm = {"true": True, "false": False}.get(value)
    if kvm is None:
        raise AssertionError(f"kvm is true or false, not {value}")
    vs.declare(w, kvm=kvm)
    vs.state(w)["kvm"] = kvm
    if kvm:
        vs.ensure_tool(w)
        vs.agent_node(w)
        w.complete_nodes()
        w.script_model()
        vs.state(w)["submitted"] = w.submit([w.job_manifest()])[0]
    else:
        vs.program_beside(w)
        vs.hold_beside(w)
        vs.attempt(w, [("boot", BOOT), ("id", vm("id -un"))], while_waiting=lambda ports: vs.read_devices(w, "n1"))


@when('the first attempt of "{node:Name}" boots it and runs "{c1:Name}" in the VM, and a second attempt boots it '
      'and runs "{c2:Name}" in the VM')
def two_attempts(context, node, c1, c2):
    w = context.world
    vs.attempt(w, [("boot1", BOOT), ("first", vm(c1))], node)
    vs.attempt(w, [("boot2", BOOT), ("second", vm(c2))], node)


@when('"{node:Name}" boots the VM sandbox, calls "vm" with "{c1:Name}" and "run" with "{c2:Name}", puts '
      '"{name:Name}" at "{path:Name}", calls "vm" with "{c3:Name}", and puts "{other:Name}"')
def boots_and_puts(context, node, c1, c2, name, path, c3, other):
    w = context.world
    vs.state(w)["put"] = {"name": name, "path": path, "other": other}
    vs.attempt(w, [("boot", BOOT), ("hostname-vm", vm(c1)), ("hostname-run", run(c2)), ("put", put(name, path)),
                   ("cat", vm(c3)), ("put-other", put(other, f"/tmp/{other}"))], node)


@when('"{node:Name}" boots the VM sandbox, calls "run" fetching the page on the local port answered for {port:d}, '
      'and calls "vm" connecting to each destination of FS-51')
def boots_fetches_connects(context, node, port):
    w = context.world
    vs.require(w)
    dests = vs.destinations(w)
    vs.attempt(w, [("boot", BOOT), ("fetch", lambda ports: run(vs.fetch_command(ports[str(port)]))),
                   ("connect", vm(vs.connect_script(dests)))], node)


@when('"{node:Name}" boots it and calls "vm" with "{command:Name}"')
def boots_and_calls(context, node, command):
    vs.attempt(context.world, [("boot", BOOT), ("answer", vm(command))], node)


@when('"{node:Name}" calls "{action:Name}" opening "{path:Name}" for reading and writing, before any boot')
def calls_opening(context, node, action, path):
    the("action", action, "run")
    the("path", path, vs.KVM)
    vs.calls(context.world, [("open", run(vs.OPEN_KVM))], node)


@when('"{node:Name}" boots it, then calls "{action:Name}" with "{command:Name}"')
def boots_then_calls(context, node, action, command):
    the("action", action, "vm")
    vs.calls(context.world, [("boot", BOOT), ("after", vm(command))], node)


# --- the boots


def boot_ports_problems(b, ports):
    got = b.get("ports") or {}
    return [f"{b['alias']} answered no local port for {p}: {json.dumps(b['result'])[:300]}" for p in ports
            if not isinstance(got.get(str(p)), int)]


@then('each boot answered a local port for {a:d} and for {b:d}')
def each_boot_ports(context, a, b):
    got = vs.boots(context.world)
    problems = [] if len(got) == 2 else [f"{len(got)} boots answered, not 2"]
    for x in got:
        problems += boot_ports_problems(x, [a, b])
    no_problems("the boots", problems)


@then('the boot answered a local port for {a:d}')
def boot_port(context, a):
    got = vs.boots(context.world)
    no_problems("the boot", boot_ports_problems(got[-1], [a]))


@then('the second attempt\'s "{command:Name}" found no "{path:Name}"')
def found_none(context, command, path):
    w = context.world
    r, o = vs.result(w, "second")
    problems = []
    if r.get("exitStatus") == 0:
        problems.append(f"{command} exited 0")
    if path in str(r.get("stdout") or "") and "No such" not in str(r.get("stdout")):
        problems.append(f"{command} listed {path}")
    no_problems(f"the second attempt's {command} answered {json.dumps(r)[:400]}", problems)


@then('the digest of the test image\'s item is unchanged')
def item_unchanged(context):
    w = context.world
    digest = vs.state(w)["items"]["test"]
    data = w.api.artifact(digest)
    got = sha256(data)
    assert got == digest, f"the test image's item {digest} now holds bytes whose digest is {got}"


@then('every request of "{node:Name}" offers the VM sandbox with a description naming "{a:Name}", "{b:Name}", '
      '"{c:Name}", "{d:Name}", {p1:d} and {p2:d}, then "{text:Name}", then the paragraph on inputs, and an '
      '"{param:Name}" parameter whose enum is the four')
def offers_vm(context, node, a, b, c, d, p1, p2, text, param):
    the("actions", [a, b, c, d], vs.ACTIONS)
    the("ports", [p1, p2], vs.PORTS)
    the("parameter", param, "action")
    w = context.world
    the("node", node, w.node_name)
    no_problems(f"the requests of {node}", vs.offered_problems(w, text))


# --- the apply, the labels and the units


@then('the apply is refused "{code:Name}"')
def apply_refused(context, code):
    got = td.answer(context.world)
    no_problems(f"the apply answered {json.dumps(got)[:800]}", td.refusal_problems(got, code))


@then('the attempt\'s output is private to "{principal:Name}", and its lineage names the item\'s digest')
def output_private(context, principal):
    w = context.world
    disk = vs.state(w)["items"]["test"]
    no_problems(f"the output of {w.node_name}", vs.labels_problems(w, w.node_name, principal, disk))


@then('the job is refused "{code:Name}"')
def job_refused(context, code):
    got = vs.state(context.world).get("submitted") or {}
    text = json.dumps(got.get("reasons"), ensure_ascii=False) + json.dumps(got, ensure_ascii=False)
    problems = [] if got.get("outcome") != "admitted" else ["it was admitted"]
    if code not in text:
        problems.append(f"its reasons do not name {code}")
    no_problems(f"drome answered {text[:800]}", problems)


@then('its VM boots, and neither its sandbox unit nor a program node\'s unit lists "{device:Name}" among its devices')
def no_kvm_device(context, device):
    w = context.world
    got = vs.boots(w)
    problems = boot_ports_problems(got[-1], [22])
    devices = vs.state(w).get("devices") or {}
    if not devices:
        problems.append("the units' devices were never read")
    problems += [f"the {role} unit lists {device}" for role, ds in devices.items() if device in (ds or [])]
    no_problems(f"the units' devices {devices}", problems)


# --- the commands' answers


@then('"vm" answered "{name:Name}" and "run" answered the unit\'s hostname, which is not "{same:Name}"')
def hostnames(context, name, same):
    the("hostname", same, name)
    w = context.world
    in_vm, beside = vs.stdout(w, "hostname-vm").strip(), vs.stdout(w, "hostname-run").strip()
    problems = []
    if in_vm != name:
        problems.append(f"vm answered {in_vm!r}, not {name!r}")
    if not beside or beside == name:
        problems.append(f"run answered {beside!r}")
    no_problems("the hostnames", problems)


@then('the "cat" of "{path:Name}" gave the bytes of "{name:Name}"')
def cat_gave(context, path, name):
    w = context.world
    the("put", (name, path), (vs.state(w)["put"]["name"], vs.state(w)["put"]["path"]))
    got = vs.stdout(w, "cat")
    want = w.emitted[name].decode()
    assert got.strip() == want.strip(), f"the cat of {path} gave {got[:300]!r}, not {want!r}"


@then('the put of "{other:Name}" was refused, naming "{same:Name}"')
def put_refused(context, other, same):
    the("name", same, other)
    w = context.world
    o = vs.st.outcome(w, "put-other")
    problems = []
    if not vs.st.is_error(o) and not (isinstance(o["result"], dict) and o["result"].get("exitStatus") not in (0, None)):
        problems.append("it was not refused")
    if not any(other in t.replace('"input": "other"', "") for t in o["texts"]):
        problems.append(f"its refusal does not name {other}")
    no_problems(f"the put answered {vs.st.said(o)}", problems)


@then('the fetch gave the test page')
def fetch_gave(context):
    got = vs.stdout(context.world, "fetch")
    assert vi.PAGE in got, f"the fetch gave {got[:400]!r}, not the test page"


@then('every connection from the VM was refused')
def connections_refused(context):
    w = context.world
    out = vs.stdout(w, "connect")
    problems = [line for line in out.splitlines() if line.startswith("open ")]
    dests = vs.state(w).get("destinations") or []
    for h, p, listener, before in dests:
        if listener is not None and len(listener.accepted) > before:
            problems.append(f"{h}:{p} accepted {len(listener.accepted) - before} connections")
        if f"refused {h}:{p}" not in out:
            problems.append(f"the VM did not report {h}:{p} refused")
    no_problems(f"the VM printed {out[:600]!r}", problems)


@then('the open succeeds')
def open_succeeds(context):
    r, _ = vs.result(context.world, "open")
    no_problems(f"run answered {json.dumps(r)[:600]}", vs.open_problems(r))


@then('the boot answered the error "{code:Name}", with a reason naming "{text:Name}"')
def boot_error(context, code, text):
    o = vs.st.outcome(context.world, "boot")
    no_problems(f"the boot answered {vs.st.said(o)}", vs.boot_error_problems(o, code, text))


@then('the "{action:Name}" call answered that no VM is booted')
def not_booted(context, action):
    the("action", action, "vm")
    o = vs.st.outcome(context.world, "after")
    no_problems(f"the vm call answered {vs.st.said(o)}", vs.not_booted_problems(o))


@then('the answer is "{text:Name}"')
def answer_is(context, text):
    got = vs.stdout(context.world, "answer").strip()
    assert got == text, f"vm answered {got!r}, not {text!r}"

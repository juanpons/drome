# SPDX-License-Identifier: Apache-2.0
"""drome's VM driver (ARCHITECTURE.md, "drome's API, from area 1.15"; FS-656 to FS-664): the command of
every call of a VM sandbox, run by drome as one exec in the attempt's sandbox unit, the call's
arguments one JSON object on its stdin and its answer, one JSON object, on its stdout. An answer that
is an error, `{"error", "reason"}`, exits 1.

    {"action": "boot"}                         QEMU started from /run/drome/vm/disk with -snapshot,
                                               the VM's ports forwarded to 127.0.0.1; answers
                                               {"ports": {"22": n, ...}} once a login answers.
                                               A second boot answers the same ports.
    {"action": "vm", "command": c}             c run in the VM over ssh, as the version's user
    {"action": "run", "command": c}            c run in the unit, beside the VM, with /bin/sh -c
    {"action": "put", "input": i, "path": p}   the input i, read with drome-input, written into the
                                               VM at p

`vm` and `run` answer {"exitStatus", "stdout", "stderr", "stdoutOmitted", "stderrOmitted"}, each
stream its first 1 MiB (FS-650). What the version declares drome writes beside the disk as
/run/drome/vm/config.json: ports, user, key, address, memoryMiB, cpus. The VM's state lives in
/tmp/drome-vm, which the unit's end removes with the VM.
"""
import fcntl
import ipaddress
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time

VM = "/run/drome/vm"
STATE = "/tmp/drome-vm"
CUT = 1 << 20
FIRST_PORT = 10022
BOOT_WAIT = 300.0
COMMAND_WAIT = 600.0
KVM = "/dev/kvm"
KVM_GET_API_VERSION = 0xAE00    # _IO(KVMIO, 0x00)
KVM_API_VERSION = 12


def answer(obj, code=0):
    sys.stdout.write(json.dumps(obj))
    sys.stdout.flush()
    sys.exit(code)


def fail(action, reason):
    answer({"error": action, "reason": reason}, 1)


def config():
    try:
        with open(f"{VM}/config.json") as f:
            return json.load(f)
    except OSError as e:
        fail("vm-not-booted", f"there is no VM to drive: {e}")


def state():
    try:
        with open(f"{STATE}/state.json") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def alive(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().split(") ", 1)[1].split()[0] != "Z"
    except (OSError, IndexError):
        return True


def free_port(start, taken):
    port = start
    while True:
        if port not in taken:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                try:
                    s.bind(("127.0.0.1", port))
                    return port
                except OSError:
                    pass
        port += 1


def cut(data):
    kept = data[:CUT]
    return kept.decode("utf-8", "replace"), len(data) - len(kept)


def result(proc_status, out, err):
    stdout, stdout_omitted = cut(out)
    stderr, stderr_omitted = cut(err)
    return {"exitStatus": proc_status, "stdout": stdout, "stderr": stderr,
            "stdoutOmitted": stdout_omitted, "stderrOmitted": stderr_omitted}


def key_file():
    """The test key, copied where ssh accepts its mode."""
    if not config().get("key"):
        return None
    path = f"{STATE}/key"
    if not os.path.exists(path):
        os.makedirs(STATE, exist_ok=True)
        shutil.copyfile(f"{VM}/key", path)
        os.chmod(path, 0o600)
    return path


def ssh_args(port, user):
    args = ["ssh", "-T", "-F", "/dev/null", "-p", str(port),
            "-o", "StrictHostKeyChecking=no", "-o", "UserKnownHostsFile=/dev/null", "-o", "GlobalKnownHostsFile=/dev/null",
            "-o", "LogLevel=ERROR", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
            "-o", "ServerAliveInterval=15", "-o", "PubkeyAcceptedAlgorithms=+ssh-rsa"]
    key = key_file()
    if key:
        args += ["-o", "IdentitiesOnly=yes", "-i", key]
    else:
        args += ["-o", "PubkeyAuthentication=no"]
    return args + [f"{user}@127.0.0.1"]


def env():
    e = dict(os.environ)
    e.setdefault("HOME", STATE)
    e["HOME"] = STATE
    e["TMPDIR"] = "/tmp"
    return e


def run_ssh(port, user, command, stdin=b"", wait=COMMAND_WAIT):
    p = subprocess.run(ssh_args(port, user) + ["--", command], input=stdin, capture_output=True, timeout=wait, env=env())
    return p.returncode, p.stdout, p.stderr


def network(cfg, forwards):
    """QEMU's user network: DHCP on its default net, or the VM's fixed address's /24 (FS-664).
    `restrict=on` keeps the VM from reaching anything but what is forwarded to it."""
    address = cfg.get("address")
    opts = ["user", "id=n0", "restrict=on"]
    guest = ""
    if address:
        ip = ipaddress.IPv4Address(address)
        net = ipaddress.IPv4Network(f"{address}/24", strict=False)
        host = net.network_address + (253 if int(ip) - int(net.network_address) == 254 else 254)
        dhcp = net.network_address + (100 if int(ip) - int(net.network_address) != 100 else 101)
        opts += [f"net={net}", f"host={host}", f"dhcpstart={dhcp}"]
        guest = address
    for local, port in forwards:
        opts.append(f"hostfwd=tcp:127.0.0.1:{local}-{guest}:{port}")
    return ",".join(opts)


def kvm_given(path=KVM):
    """Whether the unit was given /dev/kvm (FS-661), which drome gives only to a VM sandbox declaring
    `vm.kvm: true` on a host listing kvm. Given, it must be usable: opened for reading and writing,
    and answering KVM_GET_API_VERSION with KVM's version; else the boot fails `kvm-unusable`, and
    never falls back to emulation (FS-683)."""
    if not os.path.lexists(path):
        return False
    cause = None
    try:
        fd = os.open(path, os.O_RDWR | os.O_CLOEXEC)
    except OSError as e:
        cause = f"cannot be opened for reading and writing: {e.strerror or e} (errno {e.errno})"
    else:
        try:
            version = fcntl.ioctl(fd, KVM_GET_API_VERSION)
            if version != KVM_API_VERSION:
                cause = f"does not answer as KVM (KVM_GET_API_VERSION answered {version}, not {KVM_API_VERSION})"
        except OSError as e:
            cause = f"does not answer as KVM (KVM_GET_API_VERSION: {e.strerror or e}, errno {e.errno})"
        finally:
            os.close(fd)
    if cause:
        fail("kvm-unusable", f"{path} was given to this VM sandbox but {cause}; "
                             f"declare vm.kvm: false in the Tool to boot it emulated")
    return True


def boot():
    cfg = config()
    s = state()
    if s and alive(s["pid"]):
        answer({"ports": s["ports"]})
    os.makedirs(STATE, exist_ok=True)
    taken, forwards = set(), []
    for port in cfg.get("ports") or [22]:
        local = free_port(FIRST_PORT, taken)
        taken.add(local)
        forwards.append((local, int(port)))
    ports = {str(p): l for l, p in forwards}
    if "22" not in ports:
        local = free_port(FIRST_PORT, taken)
        forwards.append((local, 22))
        login = local
    else:
        login = ports["22"]
    accel = "kvm" if kvm_given() else "tcg"
    pidfile = f"{STATE}/qemu.pid"
    cmd = ["qemu-system-x86_64", "-machine", "pc", "-accel", accel, "-m", str(cfg.get("memoryMiB") or 512),
           "-smp", str(cfg.get("cpus") or 1), "-display", "none", "-monitor", "none", "-nodefaults",
           "-serial", f"file:{STATE}/serial.log",
           "-drive", f"file={VM}/disk,format=raw,if=ide,snapshot=on",
           "-netdev", network(cfg, forwards), "-device", "e1000,netdev=n0",
           "-daemonize", "-pidfile", pidfile]
    if accel == "tcg":
        cmd[cmd.index("-accel") + 1] = "tcg,thread=multi" if (cfg.get("cpus") or 1) > 1 else "tcg"
    with open(f"{STATE}/qemu.log", "ab") as log:
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=env(), start_new_session=True)
    if p.returncode != 0:
        fail("boot-failed", f"QEMU did not start ({p.returncode}): {tail(f'{STATE}/qemu.log')}")
    try:
        pid = int(open(pidfile).read().strip())
    except (OSError, ValueError):
        fail("boot-failed", f"QEMU left no pid: {tail(f'{STATE}/qemu.log')}")
    user = cfg.get("user") or "root"
    deadline = time.monotonic() + BOOT_WAIT
    last = ""
    while time.monotonic() < deadline:
        if not alive(pid):
            fail("boot-failed", f"QEMU ended before a login answered: {tail(f'{STATE}/qemu.log')} "
                                f"{tail(f'{STATE}/serial.log')}")
        try:
            code, out, err = run_ssh(login, user, "true", wait=20)
            if code == 0:
                break
            last = err.decode("utf-8", "replace").strip()
        except subprocess.TimeoutExpired:
            last = "the login took more than 20 s"
        time.sleep(2)
    else:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
        fail("boot-failed", f"no login answered in {int(BOOT_WAIT)} s: {last}; the console: {tail(f'{STATE}/serial.log')}")
    with open(f"{STATE}/state.json", "w") as f:
        json.dump({"pid": pid, "ports": ports, "login": login}, f)
    answer({"ports": ports})


def tail(path, n=1500):
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return ""
    return data[-n:].decode("utf-8", "replace")


def booted(action):
    s = state()
    if not s or not alive(s["pid"]):
        fail("vm-not-booted", f"{action} needs a booted VM: call boot first")
    return s


def in_vm(args):
    command = args.get("command")
    if not isinstance(command, str):
        fail("bad-arguments", "vm needs a command")
    s = booted("vm")
    try:
        code, out, err = run_ssh(s["login"], config().get("user") or "root", command)
    except subprocess.TimeoutExpired:
        fail("timed out", f"the command ran for more than {int(COMMAND_WAIT)} s in the VM")
    answer(result(code, out, err))


def beside(args):
    command = args.get("command")
    if not isinstance(command, str):
        fail("bad-arguments", "run needs a command")
    try:
        p = subprocess.run(["/bin/sh", "-c", command], stdin=subprocess.DEVNULL, capture_output=True,
                           timeout=COMMAND_WAIT, env=env())
    except subprocess.TimeoutExpired:
        fail("timed out", f"the command ran for more than {int(COMMAND_WAIT)} s")
    answer(result(p.returncode, p.stdout, p.stderr))


def put(args):
    name, path = args.get("input"), args.get("path")
    if not isinstance(name, str) or not isinstance(path, str):
        fail("bad-arguments", "put needs an input and a path")
    s = booted("put")
    got = subprocess.run(["drome-input", "read", name], stdin=subprocess.DEVNULL, capture_output=True, env=env())
    if got.returncode != 0:
        fail("input-not-readable", f"{name} cannot be put: {got.stderr.decode('utf-8', 'replace').strip()}")
    quoted = "'" + path.replace("'", "'\\''") + "'"
    try:
        code, out, err = run_ssh(s["login"], config().get("user") or "root", f"cat > {quoted}", stdin=got.stdout)
    except subprocess.TimeoutExpired:
        fail("timed out", f"writing {path} in the VM took more than {int(COMMAND_WAIT)} s")
    if code != 0:
        fail("put-failed", f"writing {path} in the VM exited {code}: {err.decode('utf-8', 'replace').strip()}")
    answer({"input": name, "path": path, "size": len(got.stdout)})


def main():
    try:
        args = json.loads(sys.stdin.read() or "{}")
    except ValueError as e:
        fail("bad-arguments", f"the call's arguments are not JSON: {e}")
    if not isinstance(args, dict):
        fail("bad-arguments", "the call's arguments are not an object")
    action = args.get("action")
    actions = {"boot": lambda: boot(), "vm": lambda: in_vm(args), "run": lambda: beside(args), "put": lambda: put(args)}
    if action not in actions:
        fail("unknown-action", f"{action!r} is not an action of the VM sandbox: boot, run, vm or put")
    actions[action]()


if __name__ == "__main__":
    main()

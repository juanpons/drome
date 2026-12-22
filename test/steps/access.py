# SPDX-License-Identifier: Apache-2.0
"""Who reaches drome's API: the socket's group is the only control on it (FS-379); and whether
a connection succeeds, from outside drome or from inside a unit (FS-51, units.py).

On drome-ci the runner, tester and coder are in the group drome and may run a command as
outsider, who is not (`sudo -n -u outsider …`). This module is the only one to use that rule."""
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import types  # noqa: E402,F401

OUTSIDER = "outsider"

# Run as the user under test: connects to the socket and asks GET /v0/build.
CONNECT = r"""
import json, socket, sys
out = {}
s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
s.settimeout(30)
try:
    s.connect(sys.argv[1])
except OSError as e:
    out = {"connected": False, "errno": e.errno, "error": str(e)}
else:
    try:
        s.sendall(b"GET /v0/build HTTP/1.1\r\nHost: drome\r\nConnection: close\r\n\r\n")
        data = b""
        while b"\r\n" not in data:
            chunk = s.recv(4096)
            if not chunk:
                break
            data += chunk
        out = {"connected": True, "status": data.split(b"\r\n")[0].decode("latin-1")}
    except OSError as e:
        out = {"connected": True, "errno": e.errno, "error": str(e)}
print(json.dumps(out))
"""


def groups_of(user):
    import grp
    import pwd
    pw = pwd.getpwnam(user)
    names = {g.gr_name for g in grp.getgrall() if user in g.gr_mem}
    names.add(grp.getgrgid(pw.pw_gid).gr_name)
    return names


def my_groups():
    import grp
    return {grp.getgrgid(g).gr_name for g in os.getgroups()} | {grp.getgrgid(os.getgid()).gr_name}


@given('a user who is {member:Membership} the group "{group:Name}"')
def user_in_group(context, member, group):
    w = context.world
    w.api.build()  # drome answers the test itself, so a refusal below is not its absence
    try:
        if member:
            ok = group in my_groups()
            who = None
        else:
            ok = group not in groups_of(OUTSIDER)
            who = OUTSIDER
    except (ImportError, KeyError) as e:
        raise AssertionError(f"the users of this scenario cannot be found on this host: {e!r}")
    if not ok:
        raise AssertionError(f"the scenario cannot be set up: the user {who or 'running the tests'} "
                             f"is {'not ' if member else ''}in the group {group}")
    w.user = who


@when("that user connects to drome's API")
def user_connects(context):
    w = context.world
    sock = str(w.drome.socket)
    mode = os.stat(os.path.dirname(sock)).st_mode
    if not mode & 0o001:
        raise AssertionError(f"others cannot pass through {os.path.dirname(sock)}, so a refusal "
                             "would not be the socket's")
    if w.user is None:
        cmd = [sys.executable, "-c", CONNECT, sock]
    else:
        cmd = ["sudo", "-n", "-u", w.user, "/usr/bin/python3", "-c", CONNECT, sock]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    try:
        w.connection = json.loads(out.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise AssertionError(f"the connection could not be tried as {w.user or 'this user'}: "
                             f"status {out.returncode}, {out.stderr.strip()[-500:]}")


@then("the connection succeeds")
def connection_succeeds(context):
    c = context.world.connection
    if c and c.get("kind") == "unit":
        # From inside a unit (BS-30): to drome's own socket, an answer of drome's.
        assert c["result"].startswith("HTTP/1.1 ") or c["result"] == "connected", (
            f"the connection to {c['dest']} did not succeed: {c['result']!r}")
        return
    assert c and c.get("connected") and str(c.get("status", "")).startswith("HTTP/1.1 200"), (
        f"the connection did not succeed: {c}")


@then("the connection is refused")
def connection_refused(context):
    import errno
    c = context.world.connection
    if c and c.get("kind") == "unit":
        # From inside a unit (BS-30): no connection, and none arrived where it was going.
        arrived = len(c["listener"].accepted) - c["baseline"] if c["listener"] else 0
        assert c["result"].startswith("failed") and not arrived, (
            f"the connection to {c['dest']} was not refused: the unit saw {c['result']!r}, and "
            f"{arrived} connections arrived")
        return
    assert c and not c.get("connected") and c.get("errno") in (errno.EACCES, errno.EPERM), (
        f"the connection was not refused by the socket's permissions: {c}")

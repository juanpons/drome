# SPDX-License-Identifier: Apache-2.0
"""The test answerers of area 4.2: Unix users on drome-ci, told apart by drome from the peer
credentials of the socket (ARCHITECTURE.md, "drome's API, from area 4.2", "Who answers").

`person-1` and `person-2` are people in the group drome; `sa`, also in it, is the scheduling
agent drome is started with (`--scheduling-agent sa`). The tests run commands as each with
`sudo -n -u`, as area 1.1's steps do for `outsider` (steps/access.py).

A call as another user runs the Python client `drome` itself, in a process of that user's: the
client's source is read here, from the package the tests import, and handed to the process on
its stdin, since the tests' own tree is not readable by other users. So each answerer speaks to
drome through the same client as the tests, and never through anything of its own."""
import inspect
import json
import subprocess

from support import renamed
from support.client import module

PERSON_1, PERSON_2, SCHEDULING_AGENT = "person-1", "person-2", "sa"
USERS = (PERSON_1, PERSON_2, SCHEDULING_AGENT)
PYTHON = "/usr/bin/python3"
TIMEOUT = 150

# Run as the answerer: loads the client from its source, makes one call, prints its outcome.
CHILD = r"""
import json, sys, time, types
req = json.load(sys.stdin)
mod = types.ModuleType("drome_client")
exec(compile(req["source"], "drome/client.py", "exec"), mod.__dict__)
started, mono_started = time.time(), time.monotonic()
try:
    fn = getattr(mod.Client(socket=req["socket"]), req["method"], None)
    if fn is None:
        out = {"missing": req["method"]}
    else:
        got = fn(*req["args"], **req["kwargs"])
        if isinstance(got, (bytes, bytearray)):
            got = bytes(got).decode("utf-8", "replace")
        out = {"ok": got}
except mod.Refused as e:
    out = {"refused": {"error": e.error, "reasons": e.reasons, "status": e.status, "body": e.body}}
except mod.NotReachable as e:
    out = {"unreachable": str(e)}
except Exception as e:
    out = {"raised": "%s: %s" % (type(e).__name__, e)}
out["started"], out["ended"] = started, time.time()
out["mono_started"], out["mono_ended"] = mono_started, time.monotonic()
print(json.dumps(out, default=str))
"""


def client_source():
    drome = module()
    try:
        return inspect.getsource(drome.client)
    except (AttributeError, OSError, TypeError) as e:
        raise AssertionError(f"the source of the client drome cannot be read: {e}")


def command(user):
    return ["sudo", "-n", "-u", user, PYTHON, "-c", CHILD]


def call(socket, user, method, *args, **kwargs):
    """`method` of drome.Client, called as `user`: {"ok": its answer} or {"refused": {"error",
    "reasons", "status", "body"}}, with "started" and "ended", the wall-clock times just before
    and after the call, as the user's process saw them, and "mono_started" and "mono_ended", the
    same on `time.monotonic()`, which a step of the clock cannot move (area 4.6's waits on the
    inbox). A refusal
    is an answer, for the step to judge. drome not
    answering, a client without the method, or the call failing to run as `user` fails the step."""
    if user not in USERS:
        raise AssertionError(f"{user} is not an answerer of the tests: {', '.join(USERS)}")
    source = client_source()
    # The closed areas' answer() and inbox() are response() and requests() from area 4.8.
    method = renamed.client_method(method, lambda n: f"def {n}(" in source)
    req = {"source": source, "socket": str(socket), "method": method,
           "args": list(args), "kwargs": kwargs}
    try:
        out = subprocess.run(command(user), input=json.dumps(req), capture_output=True,
                             text=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise AssertionError(f"{method}() could not be run as {user}: {type(e).__name__}: {e}")
    try:
        got = json.loads(out.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise AssertionError(f"{method}() could not be run as {user}: status {out.returncode}, "
                             f"{out.stderr.strip()[-500:]}")
    if "missing" in got:
        raise AssertionError(f"not implemented: the client has no {method}()")
    if "unreachable" in got:
        raise AssertionError(f"drome not reachable: {method}() as {user}: {got['unreachable']}")
    if "raised" in got:
        raise AssertionError(f"client {method}() as {user} raised {got['raised']}")
    return got


def ok(socket, user, method, *args, **kwargs):
    """What drome answered `user`'s call, which must not be refused."""
    got = call(socket, user, method, *args, **kwargs)
    if "refused" in got:
        r = got["refused"]
        raise AssertionError(f"drome refused {method}() from {user}: {r.get('status')} "
                             f"{r.get('error')}: {r.get('reasons')}")
    return got["ok"]

# SPDX-License-Identifier: Apache-2.0
"""The test ssh server of area 1.14 (BEHAVIOUR-SPECS.md, 1.14; ARCHITECTURE.md, "drome's API, from area
1.14", "For the test session"): an ssh server on 127.0.0.1, on asyncssh (tools/python/specs/
requirements.txt), that records every connection, login, command and its input, and runs each
command with /bin/sh -c in a scratch folder, as a shell would.

    python ssh_server.py --name h1 --host-key <file> --accept <file> --user t --root <dir>

prints {"port": n, "ssh": m}: its control interface is http://127.0.0.1:n, its ssh server
127.0.0.1:m. Its host key is the private key in --host-key; it accepts the one public key in --accept
(an OpenSSH public key line) for the user --user, and nothing else.

Recorded, in order, under "received", each with "event", "n" and "at" (seconds since the epoch):
    connection                           a client connected
    login {"user", "ok", "key"}          a public key offered for a user, accepted or not; "key"
                                         is its fingerprint
    command {"user", "command"}          a session's exec request
    stdin {"data"}                       what the session's input held when it ended
    exit {"status"}                      the command ended, with its exit status
    closed {"what": "session"|"connection", "before_exit": bool}
                                         the session or the connection closed; before_exit when
                                         the command was still running, which ends it
    signal {"name"}                      a signal the client sent the session

Control, JSON over POST /control/<name>: received, count, reset (doubles/common.py).
"""
import argparse
import asyncio
import json
import os
import signal
import sys
import threading

import asyncssh

try:
    from .common import Double, Handler
except ImportError:  # run as a script
    from common import Double, Handler


class Recorder(Double):
    def event(self, kind, **fields):
        self.record(dict({"event": kind}, **fields))


class ControlHandler(Handler):
    def do_POST(self):
        if not self.handle_control():
            self.send_json(404, {"error": f"no {self.path}"})


class Server(asyncssh.SSHServer):
    def __init__(self, rec, user, accepted):
        self.rec, self.user, self.accepted = rec, user, accepted

    def connection_made(self, conn):
        self.rec.event("connection")

    def connection_lost(self, exc):
        self.rec.event("closed", what="connection", before_exit=False)

    def begin_auth(self, username):
        return True

    def password_auth_supported(self):
        return False

    def kbdint_auth_supported(self):
        return False

    def public_key_auth_supported(self):
        return True

    def validate_public_key(self, username, key):
        ok = username == self.user and key.public_data == self.accepted.public_data
        self.rec.event("login", user=username, ok=ok, key=key.get_fingerprint())
        return ok


def kill_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


async def run(process, rec, root):
    user = process.get_extra_info("username")
    command = process.command or ""
    rec.event("command", user=user, command=command)
    proc = await asyncio.create_subprocess_exec(
        "/bin/sh", "-c", command, cwd=root, start_new_session=True,
        stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
    data = bytearray()

    async def feed():
        try:
            while True:
                chunk = await process.stdin.read(65536)
                if not chunk:
                    break
                data.extend(chunk)
                proc.stdin.write(chunk)
                await proc.stdin.drain()
        except asyncssh.SignalReceived as e:
            rec.event("signal", name=e.signal)
            kill_group(proc)
        except (asyncssh.Error, BrokenPipeError, ConnectionResetError):
            pass
        finally:
            rec.event("stdin", data=data.decode("utf-8", "replace"))
            try:
                proc.stdin.close()
            except Exception:  # noqa: BLE001 - the command may have ended
                pass

    async def pump(src, dst):
        try:
            while True:
                chunk = await src.read(65536)
                if not chunk:
                    break
                dst.write(chunk)
                await dst.drain()
        except (asyncssh.Error, BrokenPipeError, ConnectionResetError):
            pass

    feeder = asyncio.ensure_future(feed())
    out = asyncio.ensure_future(pump(proc.stdout, process.stdout))
    err = asyncio.ensure_future(pump(proc.stderr, process.stderr))
    ended = asyncio.ensure_future(proc.wait())
    closed = asyncio.ensure_future(process.channel.wait_closed())
    done, _ = await asyncio.wait({ended, closed}, return_when=asyncio.FIRST_COMPLETED)
    if ended not in done:
        rec.event("closed", what="session", before_exit=True)
        kill_group(proc)
        await proc.wait()
        feeder.cancel()
        return
    await asyncio.gather(out, err, return_exceptions=True)
    rec.event("exit", status=proc.returncode)
    feeder.cancel()
    try:
        process.exit(proc.returncode)
    except Exception:  # noqa: BLE001 - the client may have gone
        pass
    await closed
    rec.event("closed", what="session", before_exit=False)


async def main_async(args, rec):
    host_key = asyncssh.read_private_key(args.host_key)
    accepted = asyncssh.read_public_key(args.accept)
    os.makedirs(args.root, exist_ok=True)

    async def handle(process):
        await run(process, rec, args.root)

    server = await asyncssh.create_server(
        lambda: Server(rec, args.user, accepted), "127.0.0.1", 0, server_host_keys=[host_key],
        process_factory=handle, encoding=None, allow_scp=False)
    port = server.sockets[0].getsockname()[1]
    ready = threading.Event()
    holder = {}

    def control():
        import http.server
        bound = type("Bound", (ControlHandler,), {"double": rec})
        httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), bound)
        httpd.daemon_threads = True
        holder["port"] = httpd.server_address[1]
        ready.set()
        httpd.serve_forever(poll_interval=0.1)

    threading.Thread(target=control, daemon=True).start()
    ready.wait(10)
    print(json.dumps({"port": holder["port"], "ssh": port, "name": args.name}), flush=True)
    await asyncio.Event().wait()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--name", required=True)
    p.add_argument("--host-key", required=True)
    p.add_argument("--accept", required=True)
    p.add_argument("--user", default="t")
    p.add_argument("--root", required=True)
    args = p.parse_args()
    rec = Recorder()
    try:
        asyncio.run(main_async(args, rec))
    except KeyboardInterrupt:
        pass
    sys.stdout.flush()


if __name__ == "__main__":
    main()

# SPDX-License-Identifier: Apache-2.0
"""Starting a double as its own process, and speaking to its control interface."""
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent

try:  # the test support's launcher (support/reaper.py), when the doubles run under it (#270)
    from support import reaper
except ImportError:  # run on their own
    reaper = None


def launch(command, **kw):
    return reaper.popen(command, **kw) if reaper else subprocess.Popen(command, **kw)


class Running:
    """A double running as a process on 127.0.0.1, until stop()."""

    def __init__(self, script, *args):
        self.proc = launch([sys.executable, str(HERE / script), *args],
                                     stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        line = self.proc.stdout.readline()
        try:
            self.info = json.loads(line)  # what else it says it serves, such as the ssh port of ssh_server.py
            self.port = self.info["port"]
        except (ValueError, KeyError, TypeError):
            err = self.proc.stderr.read() if self.proc.poll() is not None else ""
            self.stop()
            raise RuntimeError(f"{script} {' '.join(args)} did not start: {line!r} {err}")
        self.base = f"http://127.0.0.1:{self.port}"

    def control(self, name, body=None, timeout=30):
        req = urllib.request.Request(f"{self.base}/control/{name}",
                                     data=json.dumps(body or {}).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"control {name} of {self.base}: {e.code} {e.read()!r}") from None

    def received(self):
        return self.control("received")["received"]

    def count(self):
        """How many requests or invocations it has recorded, without their contents."""
        return self.control("count")["count"]

    def stop(self):
        if self.proc.poll() is None:
            if reaper:
                reaper.stop(self.proc, 5)
            else:
                self.proc.terminate()
                try:
                    self.proc.wait(5)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
                    self.proc.wait(5)
        for s in (self.proc.stdout, self.proc.stderr):
            if s:
                s.close()


def probe(name):
    """probe-reads or probe-acts; drome reaches it at `endpoint`."""
    r = Running("probe.py", "--name", name)
    r.endpoint = f"mcp://127.0.0.1:{r.port}/mcp"
    return r


def toolserver():
    """The test tool server of section 10 (toolserver.py); drome reaches it at `endpoint`, and its
    artifact routes under `artifacts`."""
    r = Running("toolserver.py")
    r.endpoint = f"mcp://127.0.0.1:{r.port}/mcp"
    r.artifacts = f"{r.base}/mcp/artifacts/"
    return r


def agora_proxy(upstream):
    """The recording proxy in front of a test agora (agora_proxy.py), which listens at the port
    `upstream`; drome and the test's own client reach the agora through it, at `base` and the
    agora's own path."""
    return Running("agora_proxy.py", "--upstream", str(upstream))


def ssh(name, host_key, accept, user, root):
    """The test ssh server of area 1.14 (ssh_server.py): its ssh server on 127.0.0.1:`ssh_port`."""
    r = Running("ssh_server.py", "--name", name, "--host-key", str(host_key), "--accept", str(accept),
                "--user", user, "--root", str(root))
    r.ssh_port = r.info["ssh"]
    return r


def model():
    """tm; drome reaches it at `endpoint`."""
    r = Running("tm.py")
    r.endpoint = f"http://127.0.0.1:{r.port}/v1"
    return r


def anthropic():
    """The fake Anthropic API of area 1.11; drome's pass-through reaches it at `base_url`, which
    the seam claude_code_upstream names."""
    r = Running("anthropic.py")
    r.base_url = f"http://127.0.0.1:{r.port}"
    return r


def tg():
    """tg, area 6.3's test gateway cache: tm with its prefix cache on, recording light."""
    r = model()
    r.control("cache", {"on": True})
    r.control("light", {"on": True})
    return r


def registry(root, repo, tag, marker):
    """The registry of area 5.2, serving an image of its own that is in no containerd: busybox and
    `unit`, as a program node's image is, with a file /marker holding `marker`, so that its layer,
    its config and its manifest are the scenario's own. drome reaches it at `host`; the image's
    reference is `ref`, and `digest` the manifest's, as the registry serves it."""
    try:
        from . import images, sandbox
        from . import registry as reg
    except ImportError:  # run as a script
        import images
        import sandbox
        import registry as reg
    digest = reg.publish(root, images.base_entries(marker), ["/bin/sh"], sandbox.arch())
    r = Running("registry.py", "--root", str(root), "--repo", repo, "--tag", tag)
    r.host = f"127.0.0.1:{r.port}"
    r.ref = f"{r.host}/{repo}:{tag}"
    r.digest = digest
    return r

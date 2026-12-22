# SPDX-License-Identifier: Apache-2.0
"""The registry of the tests (ARCHITECTURE.md, "drome's API, from area 5.2", "An image drome
fetches"): an OCI distribution registry on 127.0.0.1, over plain HTTP, serving one image that is
not in containerd, and recording every request it is asked.

    python registry.py --root <dir> --repo drome-test/program --tag <tag>

prints {"port": n}, then serves. `<dir>` is what `publish()` wrote: the image's blobs by digest and
its manifest. drome names it with `drome serve --insecure-registry 127.0.0.1:<port>`, and a program
node's image is `127.0.0.1:<port>/drome-test/program:<tag>`. Only the read half of the protocol is
spoken: /v2/, manifests and blobs, by tag or by digest, with GET and HEAD.

Control, JSON over POST /control/<name>:
    received     {"received": [every request, in order: method, path, status, peer, at]}
    served       {"manifests": [the digests of the manifests it has answered, in order]}
    count        {"count": n}
    reset        forgets what it recorded
"""
import argparse
import hashlib
import json
from pathlib import Path

try:
    from .common import Double, Handler, serve
except ImportError:  # run as a script
    from common import Double, Handler, serve

MANIFEST = "application/vnd.oci.image.manifest.v1+json"
CONFIG = "application/vnd.oci.image.config.v1+json"
LAYER = "application/vnd.oci.image.layer.v1.tar+gzip"


def digest_of(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def publish(root, entries, cmd, arch):
    """Writes the image made of `entries` (doubles/images.py, layer()) under `root`: each blob as
    `blobs/<hex>`, and the manifest as `manifest.json`. Returns the manifest's digest. The bytes
    are the same for the same inputs, so that a digest is the test's own to compute."""
    import gzip

    try:
        from . import images
    except ImportError:
        import images
    root = Path(root)
    (root / "blobs").mkdir(parents=True, exist_ok=True)

    def put(data):
        d = digest_of(data)
        (root / "blobs" / d.split(":")[1]).write_bytes(data)
        return {"digest": d, "size": len(data)}

    raw = images.layer(entries)
    layer = put(gzip.compress(raw, mtime=0))
    config = {"architecture": arch, "os": "linux",
              "config": {"Cmd": cmd, "Env": ["PATH=/bin"], "WorkingDir": "/"},
              "rootfs": {"type": "layers", "diff_ids": [digest_of(raw)]}}
    cfg = put(json.dumps(config, sort_keys=True).encode())
    manifest = {"schemaVersion": 2, "mediaType": MANIFEST,
                "config": dict(cfg, mediaType=CONFIG),
                "layers": [dict(layer, mediaType=LAYER)]}
    data = json.dumps(manifest, sort_keys=True).encode()
    (root / "manifest.json").write_bytes(data)
    return digest_of(data)


class Registry(Double):
    def __init__(self, root, repo, tag):
        super().__init__()
        self.root, self.repo, self.tag = Path(root), repo, tag
        self.manifest = (self.root / "manifest.json").read_bytes()
        self.digest = digest_of(self.manifest)
        self.answered = []

    def control(self, path, body):
        if path == "served":
            with self.lock:
                return {"manifests": list(self.answered)}
        if path == "reset":
            with self.lock:
                self.answered.clear()
        return super().control(path, body)


class RegistryHandler(Handler):
    def do_GET(self):
        self.answer(True)

    def do_HEAD(self):
        self.answer(False)

    def do_POST(self):
        if not self.handle_control():
            self.send_json(405, {"errors": [{"code": "UNSUPPORTED", "message": "read only"}]})

    def answer(self, with_body):
        status, headers, body = self.resolve()
        self.double.record({"method": self.command, "path": self.path, "status": status,
                            "peer": f"{self.client_address[0]}:{self.client_address[1]}"})
        if status == 200 and headers.get("Docker-Content-Digest") == self.double.digest \
                and with_body and headers["Content-Type"] == MANIFEST:
            with self.double.lock:
                self.double.answered.append(self.double.digest)
        self.send_response(status)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if with_body:
            self.wfile.write(body)

    def resolve(self):
        d = self.double
        path = self.path.split("?")[0]
        if path.rstrip("/") == "/v2":
            return 200, {"Content-Type": "application/json",
                         "Docker-Distribution-API-Version": "registry/2.0"}, b"{}"
        prefix = f"/v2/{d.repo}/"
        if not path.startswith(prefix):
            return self.missing("NAME_UNKNOWN")
        kind, _, ref = path[len(prefix):].partition("/")
        if kind == "manifests" and ref in (d.tag, d.digest):
            return 200, {"Content-Type": MANIFEST, "Docker-Content-Digest": d.digest}, d.manifest
        if kind == "blobs" and ref.startswith("sha256:") and ref[7:].isalnum():
            blob = d.root / "blobs" / ref[7:]
            if blob.is_file():
                data = blob.read_bytes()
                return 200, {"Content-Type": "application/octet-stream",
                             "Docker-Content-Digest": ref}, data
        return self.missing("BLOB_UNKNOWN" if kind == "blobs" else "MANIFEST_UNKNOWN")

    @staticmethod
    def missing(code):
        body = json.dumps({"errors": [{"code": code, "message": "not here"}]}).encode()
        return 404, {"Content-Type": "application/json"}, body


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", required=True)
    p.add_argument("--repo", required=True)
    p.add_argument("--tag", required=True)
    p.add_argument("--port", type=int, default=0)
    a = p.parse_args()
    serve(Registry(a.root, a.repo, a.tag), RegistryHandler, a.port)


if __name__ == "__main__":
    main()

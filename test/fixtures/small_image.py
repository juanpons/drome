# SPDX-License-Identifier: Apache-2.0
"""small-image, area 12.3's test image (BEHAVIOUR-SPECS.md, 12.3): an image of a few files, kept as an
OCI archive that `ctr images import` takes, with its SHA-256 and its digest, for the scenarios that
take academia from a pin naming it (FS-958). Made with the standard library alone, with no time and
no owner in it, so the same bytes come out wherever it runs.

    python test/fixtures/small_image.py            # writes test/fixtures/small-image.tar and .json
    python test/fixtures/small_image.py --check    # exits 1 if what is kept differs

`small-image.json` gives the archive's `name` (the image's reference without its digest), its
`sha256` and its `digest`, the image's manifest's, which `ctr images ls` shows once it is imported.
"""
import argparse
import hashlib
import io
import json
import sys
import tarfile
from pathlib import Path, PurePosixPath

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "small-image.tar"
FACTS = HERE / "small-image.json"
NAME = "small-image:1"
LAYER = "application/vnd.oci.image.layer.v1.tar"
CONFIG = "application/vnd.oci.image.config.v1+json"
MANIFEST = "application/vnd.oci.image.manifest.v1+json"
FILES = {
    "small/README": b"small-image: a test image of drome's suite, which takes it from a pin (area 12.3).\n",
    "small/hello.txt": b"hello from small-image\n",
    "small/numbers.txt": b"".join(b"%d\n" % i for i in range(1, 33)),
}


def tar_of(members):
    """A tar of `members` ({name: bytes}), in order of name, with no time, owner or mode of the host's."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as t:
        dirs = sorted({str(PurePosixPath(n).parent) for n in members} - {"."})
        for d in dirs:
            info = tarfile.TarInfo(d)
            info.type, info.mode, info.mtime = tarfile.DIRTYPE, 0o755, 0
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            t.addfile(info)
        for name in sorted(members):
            data = members[name]
            info = tarfile.TarInfo(name)
            info.size, info.mode, info.mtime = len(data), 0o644, 0
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            t.addfile(info, io.BytesIO(data))
    return out.getvalue()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def made():
    """(the archive's bytes, its facts)."""
    layer = tar_of(FILES)
    config = json.dumps({"architecture": "amd64", "os": "linux", "config": {},
                         "rootfs": {"type": "layers", "diff_ids": ["sha256:" + sha(layer)]}},
                        sort_keys=True).encode()
    manifest = json.dumps({"schemaVersion": 2, "mediaType": MANIFEST,
                           "config": {"mediaType": CONFIG, "digest": "sha256:" + sha(config), "size": len(config)},
                           "layers": [{"mediaType": LAYER, "digest": "sha256:" + sha(layer), "size": len(layer)}]},
                          sort_keys=True).encode()
    digest = "sha256:" + sha(manifest)
    index = json.dumps({"schemaVersion": 2, "manifests": [{
        "mediaType": MANIFEST, "digest": digest, "size": len(manifest),
        "platform": {"architecture": "amd64", "os": "linux"},
        "annotations": {"io.containerd.image.name": NAME, "org.opencontainers.image.ref.name": NAME}}]},
        sort_keys=True).encode()
    archive = tar_of({"oci-layout": b'{"imageLayoutVersion":"1.0.0"}', "index.json": index,
                      f"blobs/sha256/{sha(manifest)}": manifest, f"blobs/sha256/{sha(config)}": config,
                      f"blobs/sha256/{sha(layer)}": layer})
    facts = {"name": NAME, "sha256": sha(archive), "digest": digest}
    return archive, (json.dumps(facts, indent=2) + "\n").encode()


def differs():
    """The names of the files kept that differ from what this script makes."""
    archive, facts = made()
    return [p.name for p, want in ((ARCHIVE, archive), (FACTS, facts))
            if not p.is_file() or p.read_bytes() != want]


def facts():
    """The kept archive's {"name", "sha256", "digest"}, once it is what this script makes."""
    bad = differs()
    if bad:
        raise AssertionError(f"{', '.join(bad)} differ from what test/fixtures/small_image.py makes")
    return json.loads(FACTS.read_text(encoding="utf-8"))


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="exit 1 if what is kept differs")
    args = ap.parse_args()
    if args.check:
        bad = differs()
        if bad:
            print("small-image differs from what small_image.py makes: " + ", ".join(bad))
            return 1
        print("ok   small-image is what small_image.py makes")
        return 0
    archive, facts_ = made()
    ARCHIVE.write_bytes(archive)
    FACTS.write_bytes(facts_)
    print(f"wrote {ARCHIVE.name} ({len(archive)} bytes) and {FACTS.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

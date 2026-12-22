# SPDX-License-Identifier: Apache-2.0
"""The disk images of area 1.15 (BEHAVIOUR-SPECS.md, 1.15; ARCHITECTURE.md, "drome's API, from area 1.15",
"For the test session"), made without root.

- **The stock image** is OpenWrt 25.12.6's x86-64 generic ext4 combined image, as UC1 uses it,
  downloaded once per account from downloads.openwrt.org into `~/.cache/drome-test/vm/` and refused
  unless its SHA-256 is SHA256, the one the release's `sha256sums` gives (allowed by the owner,
  2026-11-10, for the tests' runs and CI's). Decompressed, it is the stock image, unchanged; its LAN
  is fixed at 192.168.1.1.
- **The test image** is the stock image with one first-boot script (`/etc/uci-defaults/99-drome-test`,
  written into its root partition with debugfs): hostname `testvm`, also in `/etc/hostname`; the LAN
  by DHCP, so that QEMU's user network gives it its address; and a test page, `/www/index.html`,
  holding PAGE. It still accepts `root` with no password.
- **test-key-image** is the test image whose script also turns off password logins, root's among
  them, and adds the user `t` (uid 1000), whose `~/.ssh/authorized_keys` holds the public half of
  the test key, an ed25519 key made once with ssh-keygen and kept beside the images (`test-key`).

Each file is made once, under a lock, and written under a temporary name before it is renamed, so
that parallel workers share it. `ensure()` gives their paths.
"""
import contextlib
import hashlib
import os
import shutil
import struct
import subprocess
import tempfile
import urllib.request
import zlib
from pathlib import Path

VERSION = "25.12.6"
FILE = f"openwrt-{VERSION}-x86-64-generic-ext4-combined.img.gz"
URL = f"https://downloads.openwrt.org/releases/{VERSION}/targets/x86/64/{FILE}"
SHA256 = "f8538784d0288b4133a99ac2a68443e4922ffde6343e80df56a5882364b9d499"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "drome-test" / "vm"
HOSTNAME = "testvm"
PAGE = "drome-test-page"
LAN = "192.168.1.1"
KEY_USER = "t"
DEBUGFS = ["/usr/sbin/debugfs", "/sbin/debugfs"]


class Unavailable(Exception):
    """What the images need is not on this host, or the download is not the one pinned."""


@contextlib.contextmanager
def locked():
    import fcntl  # Linux's, where the suite runs
    CACHE.mkdir(parents=True, exist_ok=True)
    with open(CACHE / ".lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def published(path, write):
    """`write(tmp)` makes the file; it is renamed to `path` only once whole."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    os.close(fd)
    try:
        write(Path(tmp))
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)
    return path


def download():
    """The pinned archive, fetched once; refused unless its SHA-256 is SHA256."""
    path = CACHE / FILE
    if path.exists() and sha256_file(path) == SHA256:
        return path

    def fetch(tmp):
        try:
            with urllib.request.urlopen(URL, timeout=120) as r, open(tmp, "wb") as f:
                shutil.copyfileobj(r, f, 1 << 20)
        except OSError as e:
            raise Unavailable(f"{URL} could not be fetched: {e}") from None
        got = sha256_file(tmp)
        if got != SHA256:
            raise Unavailable(f"{URL} has the SHA-256 {got}, not the pinned {SHA256}")
    return published(path, fetch)


def gunzip(src, dst):
    """The first gzip member of `src`: OpenWrt's archives carry a signature after it, which gzip
    calls trailing garbage."""
    d = zlib.decompressobj(31)
    with open(src, "rb") as f, open(dst, "wb") as out:
        while not d.eof:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            out.write(d.decompress(chunk))
        out.write(d.flush())
    if not d.eof:
        raise Unavailable(f"{src} ends before its gzip stream does")


def root_partition(image):
    """(offset, size) in bytes of the image's second MBR partition, its root file system."""
    with open(image, "rb") as f:
        mbr = f.read(512)
    if mbr[510:512] != b"\x55\xaa":
        raise Unavailable(f"{image} has no MBR")
    entry = mbr[446 + 16:446 + 32]
    start, sectors = struct.unpack("<II", entry[8:16])
    if not sectors:
        raise Unavailable(f"{image} has no second partition")
    return start * 512, sectors * 512


def debugfs():
    for p in DEBUGFS:
        if os.access(p, os.X_OK):
            return p
    found = shutil.which("debugfs")
    if found:
        return found
    raise Unavailable("debugfs (e2fsprogs) is not on this host, so the test images cannot be made without root")


def copy_range(src, dst, offset, size, to_offset=0):
    with open(src, "rb") as f, open(dst, "r+b" if to_offset or os.path.exists(dst) else "wb") as out:
        f.seek(offset)
        out.seek(to_offset)
        left = size
        while left:
            chunk = f.read(min(left, 1 << 20))
            if not chunk:
                break
            out.write(chunk)
            left -= len(chunk)


def with_script(stock, dst, script):
    """`stock` with `script` written as /etc/uci-defaults/99-drome-test, owned by root, mode 0755."""
    shutil.copyfile(stock, dst)
    offset, size = root_partition(dst)
    with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
        part, local = Path(tmp) / "root.ext4", Path(tmp) / "99-drome-test"
        copy_range(dst, part, offset, size)
        local.write_text(script)
        target = "/etc/uci-defaults/99-drome-test"
        cmds = Path(tmp) / "cmds"
        cmds.write_text(f"rm {target}\nwrite {local} {target}\nsif {target} uid 0\nsif {target} gid 0\n"
                        f"sif {target} mode 0100755\n")
        got = subprocess.run([debugfs(), "-w", "-f", str(cmds), str(part)], capture_output=True, text=True)
        check = subprocess.run([debugfs(), "-R", f"cat {target}", str(part)], capture_output=True, text=True)
        if script.strip() not in check.stdout:
            raise Unavailable(f"debugfs did not write {target}: {got.stdout} {got.stderr} {check.stderr}")
        copy_range(part, dst, 0, size, to_offset=offset)


def base_script():
    return f"""uci set system.@system[0].hostname='{HOSTNAME}'
uci commit system
echo {HOSTNAME} > /etc/hostname
echo {HOSTNAME} > /proc/sys/kernel/hostname
uci set network.lan.proto='dhcp'
uci -q delete network.lan.ipaddr
uci -q delete network.lan.netmask
uci commit network
echo '<html><body>{PAGE}</body></html>' > /www/index.html
"""


def key_script(public):
    return base_script() + f"""uci set dropbear.@dropbear[0].PasswordAuth='off'
uci set dropbear.@dropbear[0].RootPasswordAuth='off'
uci commit dropbear
grep -q '^{KEY_USER}:' /etc/passwd || echo '{KEY_USER}:x:1000:1000:{KEY_USER}:/home/{KEY_USER}:/bin/ash' >> /etc/passwd
grep -q '^{KEY_USER}:' /etc/group || echo '{KEY_USER}:x:1000:' >> /etc/group
grep -q '^{KEY_USER}:' /etc/shadow || echo '{KEY_USER}:*:0:0:99999:7:::' >> /etc/shadow
mkdir -p /home/{KEY_USER}/.ssh
echo '{public}' > /home/{KEY_USER}/.ssh/authorized_keys
chown -R 1000:1000 /home/{KEY_USER}
chmod 700 /home/{KEY_USER}/.ssh
chmod 600 /home/{KEY_USER}/.ssh/authorized_keys
"""


def test_key():
    path = CACHE / "test-key"
    if not path.exists():
        keygen = shutil.which("ssh-keygen")
        if not keygen:
            raise Unavailable("ssh-keygen is not on this host, so the test key cannot be made")
        tmp = CACHE / f".test-key.{os.getpid()}"
        for p in (tmp, Path(f"{tmp}.pub")):
            if p.exists():
                p.unlink()
        subprocess.run([keygen, "-q", "-t", "ed25519", "-N", "", "-C", "drome-test", "-f", str(tmp)], check=True)
        os.replace(f"{tmp}.pub", f"{path}.pub")
        os.replace(tmp, path)
    return path


def ensure():
    """{"stock", "test", "test-key", "key"}: the paths of the three images and of the test key."""
    with locked():
        stock = CACHE / f"openwrt-{VERSION}-stock.img"
        if not stock.exists():
            archive = download()
            published(stock, lambda tmp: gunzip(archive, tmp))
        test = CACHE / f"openwrt-{VERSION}-test.img"
        if not test.exists():
            published(test, lambda tmp: with_script(stock, tmp, base_script()))
        key = test_key()
        keyed = CACHE / f"openwrt-{VERSION}-test-key.img"
        if not keyed.exists():
            public = Path(f"{key}.pub").read_text().strip()
            published(keyed, lambda tmp: with_script(stock, tmp, key_script(public)))
    return {"stock": stock, "test": test, "test-key": keyed, "key": key}


def digest(path):
    """The SHA-256 of an image, kept beside it once computed."""
    side = Path(f"{path}.sha256")
    if side.exists() and side.stat().st_mtime >= Path(path).stat().st_mtime:
        return side.read_text().strip()
    got = sha256_file(path)
    side.write_text(got)
    return got

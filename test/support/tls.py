# SPDX-License-Identifier: Apache-2.0
"""A test model served over https (issue #128; ARCHITECTURE.md, "drome's API, for issues #128 and
#129", "For the test session").

Each scenario that needs one makes a test certificate authority of its own, under its temp dir,
and drome is started again with `SSL_CERT_FILE` naming that authority alone. "A certificate
drome's host trusts" is one the authority signed for the test model's host name, `localhost`;
"does not trust" is a self-signed one for the same name, so that the certificate is the only
difference. The certificates are made with the `openssl` command on the test machine, as the
standard library cannot sign one.

tm serves the same model behind TLS beside its plain port (its control `tls`), and records each
handshake, so that a request drome refused to send is seen to have reached the server."""
import secrets
import shutil
import subprocess
from pathlib import Path

HOST = "localhost"  # the test model's host name, which its certificate names
DAYS = "2"


def openssl(*args, cwd):
    exe = shutil.which("openssl")
    if not exe:
        raise AssertionError("the test machine has no openssl command to make a test certificate")
    out = subprocess.run([exe, *args], cwd=cwd, capture_output=True, text=True, timeout=60)
    if out.returncode:
        raise AssertionError(f"openssl {' '.join(args[:2])} failed: {out.stderr.strip()[-500:]}")


def ec_key():
    return ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes"]


def names():
    return f"subjectAltName=DNS:{HOST},IP:127.0.0.1"


def authority(root):
    """A test certificate authority under `root`: (its certificate, its key)."""
    root.mkdir(parents=True, exist_ok=True)
    cert, key = root / "ca.pem", root / "ca.key"
    if not cert.exists():
        openssl("req", "-x509", *ec_key(), "-keyout", key.name, "-out", cert.name, "-days", DAYS,
                "-subj", f"/CN=drome test authority {secrets.token_hex(4)}",
                "-addext", "basicConstraints=critical,CA:TRUE",
                "-addext", "keyUsage=critical,keyCertSign,cRLSign", cwd=root)
    return cert, key


def signed(root):
    """A certificate for HOST signed by the authority under `root`: (certificate, key)."""
    ca, ca_key = authority(root)
    cert, key, csr, ext = root / "tm.pem", root / "tm.key", root / "tm.csr", root / "tm.ext"
    openssl("req", *ec_key(), "-keyout", key.name, "-out", csr.name, "-subj", f"/CN={HOST}",
            cwd=root)
    ext.write_text(f"{names()}\nbasicConstraints=critical,CA:FALSE\n"
                   "keyUsage=critical,digitalSignature\nextendedKeyUsage=serverAuth\n",
                   encoding="utf-8", newline="\n")
    openssl("x509", "-req", "-in", csr.name, "-CA", ca.name, "-CAkey", ca_key.name,
            "-set_serial", str(secrets.randbits(63)), "-out", cert.name, "-days", DAYS,
            "-extfile", ext.name, cwd=root)
    return cert, key


def self_signed(root):
    """A certificate for HOST that signs itself, which no authority drome trusts signed."""
    authority(root)
    cert, key = root / "self.pem", root / "self.key"
    openssl("req", "-x509", *ec_key(), "-keyout", key.name, "-out", cert.name, "-days", DAYS,
            "-subj", f"/CN={HOST}", "-addext", names(),
            "-addext", "basicConstraints=critical,CA:FALSE",
            "-addext", "extendedKeyUsage=serverAuth", cwd=root)
    return cert, key


def serve_https(w, model, trusted):
    """`model`, a test model, served over https with a certificate drome's host trusts or not, and
    registered at that endpoint. drome is started again first, over the same state, with
    `SSL_CERT_FILE` naming the scenario's authority: drome reads its certificates when it starts.
    Done before the job is admitted."""
    from doubles import control
    from support import policies
    root = Path(w.tmp) / "tls"
    ca, _ = authority(root)
    if w.drome.env.get("SSL_CERT_FILE") != str(ca):
        policies.restart(w, env={"SSL_CERT_FILE": str(ca)})
    cert, key = signed(root) if trusted else self_signed(root)
    if model not in w.doubles:
        w.doubles[model] = control.model()
        w.models.append(model)
    d = w.doubles[model]
    port = d.control("tls", {"cert": str(cert), "key": str(key)})["port"]
    d.https = f"https://{HOST}:{port}/v1"
    w.model_endpoints[model] = d.https
    w.register_model(model)
    return d


def handshakes(d):
    """The test model's TLS handshakes, in order: [{"ok", "error", "at"}]."""
    return d.control("handshakes")["handshakes"]

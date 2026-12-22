# SPDX-License-Identifier: Apache-2.0
"""HTTP/1.1 over a Unix socket, byte for byte: for what the client does not do, or must not.

- The seams of every later area, which a release build refuses (BS-253): every seam is `POST
  /v0/seams/<operation>` (ARCHITECTURE.md, "Shape"), and what is asserted is drome's answer.
- An answer to an approval cut off mid-body, and one drome cannot read (ARCHITECTURE.md,
  "Answering an approval").
- A request on an attempt's own socket, with a token, as a unit would send it (BS-33, BS-308).
"""
import json
import socket


class Answer:
    def __init__(self, status, headers, body):
        self.status, self.headers, self.body = status, headers, body

    def json(self):
        try:
            return json.loads(self.body)
        except ValueError:
            return None

    def __repr__(self):
        return f"HTTP {self.status} {self.body[:300]!r}"


def _read(s):
    data = b""
    while True:
        chunk = s.recv(65536)
        if not chunk:
            break
        data += chunk
    head, _, body = data.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    try:
        status = int(lines[0].split()[1])
    except (IndexError, ValueError):
        raise AssertionError(f"not an HTTP answer: {data[:200]!r}")
    headers = {k.strip().lower(): v.strip() for k, _, v in (l.partition(":") for l in lines[1:])}
    if headers.get("transfer-encoding", "").lower() == "chunked":
        out, rest = b"", body
        while rest:
            size, _, rest = rest.partition(b"\r\n")
            n = int(size or b"0", 16)
            if not n:
                break
            out, rest = out + rest[:n], rest[n + 2:]
        body = out
    return Answer(status, headers, body.decode("utf-8", "replace"))


def request(path, method, target, body=None, token=None, timeout=60, headers=None):
    """One request on the socket at `path`; its Answer. `headers` are sent besides drome's own,
    such as the surface a request says it comes from (area 9.3). Raises AssertionError if the
    socket cannot be reached, naming why."""
    data = b"" if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    head = [f"{method} {target} HTTP/1.1", "Host: drome", "Connection: close",
            f"Content-Length: {len(data)}"]
    if body is not None:
        head.append("Content-Type: application/json")
    if token:
        head.append(f"Authorization: Bearer {token}")
    for k, v in (headers or {}).items():
        head.append(f"{k}: {v}")
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(str(path))
        s.sendall(("\r\n".join(head) + "\r\n\r\n").encode() + data)
        return _read(s)
    except OSError as e:
        raise AssertionError(f"the socket {path} could not be reached: {e}") from None
    finally:
        s.close()


def cut_off(path, method, target, body, sent):
    """A request whose Content-Length says all of `body`, of which only `sent` bytes are sent
    before the connection is closed: what "an error" in answering is (ARCHITECTURE.md,
    "Answering an approval")."""
    data = body if isinstance(body, bytes) else json.dumps(body).encode()
    head = (f"{method} {target} HTTP/1.1\r\nHost: drome\r\nContent-Type: application/json\r\n"
            f"Content-Length: {len(data)}\r\n\r\n").encode()
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(30)
    try:
        s.connect(str(path))
        s.sendall(head + data[:sent])
    except OSError as e:
        raise AssertionError(f"the socket {path} could not be reached: {e}") from None
    finally:
        s.close()

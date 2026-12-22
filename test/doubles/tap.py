# SPDX-License-Identifier: Apache-2.0
"""tap: a Unix socket in front of drome's API socket that passes every byte through and records
the HTTP exchanges that went by, so that a test sees what a surface sent to drome and what drome
answered, whatever the surface says it did (BS-173: the Python library passes a declaration
through unjudged).

    tap = Tap(upstream="/run/.../api.sock", path="/tmp/.../tap.sock")
    ... a client speaks to tap.path as it would to drome's socket ...
    tap.exchanges()   [{"method", "path", "request": bytes, "status": int | None,
                        "response": bytes}, ...] in the order the requests arrived
    tap.stop()

drome sees the tap's own user as the caller, which is the user running the tests: a surface the
test runs itself is the same caller through the tap as without it. Standard library alone.
"""
import socket
import threading


def _chunked(data):
    """The body of a chunked message and what follows it; (None, data) while incomplete."""
    body, rest = b"", data
    while True:
        line, sep, after = rest.partition(b"\r\n")
        if not sep:
            return None, data
        try:
            size = int(line.split(b";")[0].strip() or b"0", 16)
        except ValueError:
            return None, data
        if size == 0:
            trailer_end = after.find(b"\r\n")
            return body, after[trailer_end + 2:] if trailer_end >= 0 else b""
        if len(after) < size + 2:
            return None, data
        body += after[:size]
        rest = after[size + 2:]


def _messages(stream, response):
    """The HTTP messages of one direction of a connection, in order: [(start line, headers,
    body)]. A response with neither a length nor chunks runs to the end of the stream."""
    out, data = [], stream
    while data:
        head, sep, rest = data.partition(b"\r\n\r\n")
        if not sep:
            break
        lines = head.decode("latin-1").split("\r\n")
        headers = {}
        for line in lines[1:]:
            k, _, v = line.partition(":")
            headers[k.strip().lower()] = v.strip()
        if "chunked" in headers.get("transfer-encoding", "").lower():
            body, rest2 = _chunked(rest)
            if body is None:
                break
        elif "content-length" in headers:
            n = int(headers["content-length"])
            if len(rest) < n:
                break
            body, rest2 = rest[:n], rest[n:]
        elif response:
            body, rest2 = rest, b""
        else:
            body, rest2 = b"", rest
        out.append((lines[0], headers, body))
        data = rest2
    return out


class Tap:
    def __init__(self, upstream, path):
        self.upstream, self.path = str(upstream), str(path)
        self.connections = []   # [{"up": bytearray, "down": bytearray}] in the order they came
        self.lock = threading.Lock()
        self.stopped = False
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(self.path)
        self.server.listen(16)
        threading.Thread(target=self.accept, daemon=True).start()

    def accept(self):
        while not self.stopped:
            try:
                client, _ = self.server.accept()
            except OSError:
                return
            record = {"up": bytearray(), "down": bytearray()}
            with self.lock:
                self.connections.append(record)
            threading.Thread(target=self.serve, args=(client, record), daemon=True).start()

    def serve(self, client, record):
        try:
            drome = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            drome.connect(self.upstream)
        except OSError:
            client.close()
            return
        threading.Thread(target=self.pump, args=(client, drome, record["up"]), daemon=True).start()
        self.pump(drome, client, record["down"])

    def pump(self, src, dst, into):
        try:
            while True:
                data = src.recv(65536)
                if not data:
                    break
                with self.lock:
                    into.extend(data)
                dst.sendall(data)
        except OSError:
            pass
        finally:
            for s in (src, dst):
                try:
                    s.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def exchanges(self):
        with self.lock:
            seen = [(bytes(c["up"]), bytes(c["down"])) for c in self.connections]
        out = []
        for up, down in seen:
            requests, responses = _messages(up, False), _messages(down, True)
            for i, (line, _, body) in enumerate(requests):
                parts = line.split(" ")
                answer = responses[i] if i < len(responses) else None
                status = None
                if answer:
                    bits = answer[0].split(" ")
                    status = int(bits[1]) if len(bits) > 1 and bits[1].isdigit() else None
                out.append({"method": parts[0], "path": parts[1] if len(parts) > 1 else "",
                            "request": body, "status": status,
                            "response": answer[2] if answer else b""})
        return out

    def stop(self):
        self.stopped = True
        try:
            self.server.close()
        except OSError:
            pass

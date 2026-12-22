# SPDX-License-Identifier: Apache-2.0
"""What the doubles share: a threaded HTTP server with a JSON control interface, and a look at
drome's job log through the client, taken at the moment a double is called."""
import dataclasses
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def plain(value):
    """A value from the drome client as plain JSON data: dicts, lists, strings, numbers."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return plain(dataclasses.asdict(value))
    if isinstance(value, dict):
        return {str(k): plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(v) for v in value]
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    if hasattr(value, "model_dump"):
        return plain(value.model_dump())
    if hasattr(value, "__dict__") and not isinstance(value, (str, int, float, bool)):
        return plain({k: v for k, v in vars(value).items() if not k.startswith("_")})
    return value


class LogWatch:
    """Where the job log is read from, set by the steps once the job is admitted.

    A double called before the steps have named the job waits for them, up to `wait` seconds:
    a job is applied and then named, and its first call can come in between."""

    def __init__(self, wait=10.0):
        self.socket = None
        self.job = None
        self.wait = wait
        self.named = threading.Event()

    def configure(self, socket, job):
        self.socket, self.job = socket, job
        self.named.set()

    def reset(self):
        self.socket = self.job = None
        self.named.clear()

    def snapshot(self):
        """The job log as view(show='log') returns it now: {"records": [...]} or {"error": "..."}."""
        if not self.named.wait(self.wait):
            return {"error": "no job named to the double"}
        try:
            import drome  # the client under test; imported here so the double starts without it
        except Exception as e:  # noqa: BLE001 - any failure to import is reported, not raised
            return {"error": f"the client drome cannot be imported: {e!r}"}
        try:
            return {"records": plain(drome.Client(socket=self.socket).view(job=self.job, show="log")["records"])}
        except Exception as e:  # noqa: BLE001
            return {"error": f"view(show='log') raised {type(e).__name__}: {e}"}


class Double:
    """State shared by a double's handlers, guarded by one lock."""

    def __init__(self):
        self.lock = threading.Lock()
        self.log = LogWatch()
        self.received = []
        self.handshakes = []  # TLS handshakes, when served behind TLS (serve_tls)

    def handshake(self, ok, error):
        with self.lock:
            self.handshakes.append({"ok": ok, "error": error, "at": time.time()})

    def record(self, entry):
        with self.lock:
            return self.recorded(entry)

    def recorded(self, entry):
        """record(), with the lock already held."""
        entry["n"] = len(self.received) + 1
        entry["at"] = time.time()
        self.received.append(entry)
        return entry["n"]

    def control(self, path, body):
        """Answers /control/<path>. Subclasses add their own and fall back to this."""
        if path == "configure":
            self.log.configure(body["socket"], body["job"])
            return {}
        if path == "received":
            with self.lock:
                return {"received": list(self.received)}
        if path == "count":
            with self.lock:
                return {"count": len(self.received)}
        if path == "handshakes":
            with self.lock:
                return {"handshakes": list(self.handshakes)}
        if path == "reset":
            with self.lock:
                self.received.clear()
                self.handshakes.clear()
            self.log.reset()
            return {}
        return None


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    double = None  # set on the subclass made by serve()

    def log_message(self, *args):
        pass

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        return raw

    def send_json(self, status, obj, headers=None):
        data = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def handle_control(self):
        if not self.path.startswith("/control/"):
            return False
        raw = self.body()
        try:
            body = json.loads(raw) if raw else {}
            answer = self.double.control(self.path[len("/control/"):], body)
        except Exception as e:  # noqa: BLE001 - a bad control request is the steps' error
            self.send_json(400, {"error": f"{type(e).__name__}: {e}"})
            return True
        if answer is None:
            self.send_json(404, {"error": f"no control {self.path}"})
        else:
            self.send_json(200, answer)
        return True


class TLSServer(ThreadingHTTPServer):
    """The same handler behind TLS, with the certificate and key given (issue #128): each
    connection's handshake is made in its own thread, and its result recorded on the double, as
    {"ok": bool, "error": message or None, "at"}, so that a client refusing the certificate is
    seen to have reached the server."""

    daemon_threads = True

    def __init__(self, address, handler, cert, key):
        import ssl
        self.ssl = ssl
        self.context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        self.context.load_cert_chain(cert, key)
        super().__init__(address, handler)

    def get_request(self):
        sock, addr = self.socket.accept()
        return self.context.wrap_socket(sock, server_side=True, do_handshake_on_connect=False), addr

    def finish_request(self, request, client_address):
        double = self.RequestHandlerClass.double
        request.settimeout(30)
        try:
            request.do_handshake()
        except (OSError, ValueError) as e:  # ssl.SSLError is an OSError
            double.handshake(False, f"{type(e).__name__}: {e}")
            return
        request.settimeout(None)
        double.handshake(True, None)
        super().finish_request(request, client_address)


def serve_tls(double, handler_class, cert, key):
    """Serves `double` behind TLS on 127.0.0.1, at a port the system chose, in a thread of its own;
    that port."""
    handler = type("BoundTLSHandler", (handler_class,), {"double": double})
    server = TLSServer(("127.0.0.1", 0), handler, cert, key)
    threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.1},
                     daemon=True).start()
    return server.server_address[1]


def serve(double, handler_class, port=0):
    """Serves on 127.0.0.1 in this thread, after printing {"port": n} on stdout for whoever
    started the double."""
    handler = type("BoundHandler", (handler_class,), {"double": double})
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.daemon_threads = True
    print(json.dumps({"port": server.server_address[1]}), flush=True)
    try:
        server.serve_forever(poll_interval=0.1)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        sys.stdout.flush()

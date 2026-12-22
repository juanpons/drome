# SPDX-License-Identifier: Apache-2.0
"""The test network services of BS-30 (ARCHITECTURE.md, "Test seams", "Test network services"): a
TCP service on the host's loopback and a server on the local network, each recording every
connection it accepts, so that a refusal seen from inside a unit is also seen from outside; and
the public address a unit tries, checked reachable from the host first, so that its refusal from
inside is the fence's and not the host's.
"""
import socket
import threading
import time

PUBLIC = ("1.1.1.1", 443)


class Listener:
    """A TCP server on (host, any free port) that accepts and closes, counting connections."""

    def __init__(self, host):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((host, 0))
        self.sock.listen(16)
        self.host, self.port = host, self.sock.getsockname()[1]
        self.accepted = []
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def serve(self):
        while True:
            try:
                conn, peer = self.sock.accept()
            except OSError:
                return
            self.accepted.append(peer)
            conn.close()

    def check(self, timeout=5.0):
        """True if the host itself can connect to this listener. Returns only once the listener
        has recorded that connection, which it does on its own thread, so that a count taken
        afterwards never takes the check's own connection for one that arrived later."""
        before = len(self.accepted)
        if not reachable(self.host, self.port, timeout):
            return False
        deadline = time.time() + timeout
        while len(self.accepted) <= before:
            if time.time() > deadline:
                return False
            time.sleep(0.01)
        return True

    def stop(self):
        # shutdown() first: on Linux, close() alone leaves a socket that accept() is blocked on
        # listening.
        for end in (lambda: self.sock.shutdown(socket.SHUT_RDWR), self.sock.close):
            try:
                end()
            except OSError:
                pass
        self.thread.join(5)


def local_address():
    """The host's address on its local network: the one it would reach the public address from.
    Nothing is sent; a UDP socket only picks its route."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(PUBLIC)
        return s.getsockname()[0]
    finally:
        s.close()


def reachable(host, port, timeout=5.0):
    """True if the host itself can open a TCP connection to (host, port)."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False

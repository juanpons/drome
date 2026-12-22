# SPDX-License-Identifier: Apache-2.0
"""Self-tests of the read of the port drome's own agora listens at (BS-838's row of an agora that
is reached): its listening socket by pid, since drome starts it with `--http 127.0.0.1:0`."""

import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from support import agoras as av  # noqa: E402
from support import object_deletes as od  # noqa: E402

LINE = "   0: 0100007F:{port:04X} 00000000:0000 {st} 00000000:00000000 00:00000000 00000000  1000        0 {inode} 1 0000000000000000 100 0 0 10 0"
LINE6 = ("   0: 00000000000000000000000001000000:{port:04X} 00000000000000000000000000000000:0000 0A "
         "00000000:00000000 00:00000000 00000000  1000        0 {inode} 1 0000000000000000 100 0 0 10 0")

# A process named as drome names its agora: it listens at any free port, says which, and stays.
LISTENER = """
import socket, sys
s = socket.socket()
s.bind(("127.0.0.1", 0))
s.listen()
print("listening 127.0.0.1:%d" % s.getsockname()[1], flush=True)
sys.stdin.read()
"""


class Lines(unittest.TestCase):
    def test_a_listening_socket_of_the_process_gives_its_port(self):
        self.assertEqual(av.listening_port(LINE.format(port=40123, st="0A", inode=777), {"777"}), {40123})
        self.assertEqual(av.listening_port(LINE6.format(port=40124, inode=778), {"778"}), {40124})

    def test_a_connection_or_another_process_s_socket_gives_none(self):
        self.assertEqual(av.listening_port(LINE.format(port=40123, st="01", inode=777), {"777"}), set())
        self.assertEqual(av.listening_port(LINE.format(port=40123, st="0A", inode=779), {"777"}), set())
        self.assertEqual(av.listening_port("", {"777"}), set())
        self.assertEqual(av.listening_port("sl local_address rem_address st", {"777"}), set())

    def test_a_process_that_cannot_be_read_gives_none(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(av.listening_ports(4, proc=tmp), set())


@unittest.skipUnless(Path("/proc/self/net/tcp").is_file(), "there is no /proc/<pid>/net/tcp here")
class Process(unittest.TestCase):
    def setUp(self):
        self.p = subprocess.Popen([sys.executable, "-c", LISTENER, "--http", "127.0.0.1:0"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.addCleanup(self.end)
        self.port = int(self.p.stdout.readline().rsplit(":", 1)[1])

    def end(self):
        self.p.stdin.close()
        self.p.wait(10)
        self.p.stdout.close()

    def test_the_port_is_the_one_listened_at_not_the_argument_s(self):
        self.assertNotEqual(self.port, 0)
        self.assertEqual(av.listening_ports(self.p.pid), {self.port})

    def test_a_socket_that_only_connects_is_not_counted(self):
        with socket.create_connection(("127.0.0.1", self.port), timeout=5):
            self.assertEqual(av.listening_ports(self.p.pid), {self.port})

    def test_the_own_agora_s_ports_and_port_are_its_process_s(self):
        w = mock.Mock()
        with mock.patch.object(av, "agora_processes", return_value=[self.p.pid]):
            self.assertEqual(av.own_agora_ports(w), {self.port})
            self.assertEqual(od.own_port(w), self.port)
        with mock.patch.object(av, "agora_processes", return_value=[]):
            with self.assertRaises(AssertionError) as c:
                od.own_port(w)
        self.assertIn("not at one port", str(c.exception))


if __name__ == "__main__":
    unittest.main()

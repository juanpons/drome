# SPDX-License-Identifier: Apache-2.0
"""Self-test of area 10.12's support, on its own, before any step relies on it: the test's client of
the older revision and its client of the modern revision with no tasks, each against the test
tool server (doubles/toolserver.py, which keeps T-14), and what the steps read of an answer, of
the folder and of a server's processes (support/outside_clients.py).

    python -m unittest discover -s test/support -t test -p test_fixes16_clients.py -v

Nothing here needs drome, the agora or academia. Area 10.12 builds no manifest: its servers are
started by the test and no drome takes part.
"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from doubles import control  # noqa: E402
from support import outside_clients as oc  # noqa: E402
from support import tool_client as tc  # noqa: E402


class World:
    """What the support reads of a World: its folder, and the state the steps share."""

    def __init__(self, tmp):
        self.tmp, self.proj, self.watchers = Path(tmp), {}, []


class Clients(unittest.TestCase):
    def setUp(self):
        self.s = control.toolserver()
        self.addCleanup(self.s.stop)

    def test_the_test_tool_server_is_known_by_its_name(self):
        """So that no other server's start is taken for it (support/tool_client.py, is_test_tools)."""
        modern = tc.Endpoint(self.s.endpoint).ask("server/discover", timeout=5)
        self.assertTrue(tc.is_test_tools(modern["result"]))
        self.assertFalse(tc.is_test_tools({"_meta": {"io.modelcontextprotocol/serverInfo": {"name": "academia"}}}))
        self.assertFalse(tc.is_test_tools(None))


    def test_a_refused_handshake_is_not_implemented(self):
        self.s.control("break", {"rule": "T-14"})
        c = oc.Older(self.s.endpoint)
        got = c.open()
        self.assertEqual(got["error"]["code"], -32022)
        self.assertIsNone(c.initialized)
        with self.assertRaises(AssertionError) as e:
            oc.opened(c, "the test tool server")
        self.assertIn("not implemented", str(e.exception))
        self.assertIn("T-14", str(e.exception))


def answer(structured=None, error=None, is_error=False, text=""):
    result = None if error else {"content": [{"type": "text", "text": text}], "isError": is_error,
                                 "structuredContent": structured or {}}
    message = {"jsonrpc": "2.0", "id": 1, **({"error": error} if error else {"result": result})}
    return {"status": 200, "message": message, "raw": b"", "headers": {}, "result": result, "error": error,
            "took": 0.1}


class Readings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="fixes16-clients-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.w = World(self.tmp)


    def test_the_areas_servers(self):
        self.assertEqual(oc.server_of("agora serve"), "agora serve")
        with self.assertRaises(AssertionError):
            oc.server_of("drome serve")


if __name__ == "__main__":
    unittest.main()

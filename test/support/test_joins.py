# SPDX-License-Identifier: Apache-2.0
"""Self-test of support/joins.py and the steps of test/steps/joins.py (areas 9.3 and 9.4): what each
surface answered, read as a success or a refusal naming its code; the MCP server's calls with `as`,
and a refusal it makes itself; a held read, timed in a thread of its own; and the readings of who
is joined, what the joins record, who posted, and what the tools take and say. No drome is
needed."""
import time
import unittest
from pathlib import Path
from unittest import mock

from support import joins as jn


class Drome:
    def __init__(self, sock):
        self.socket = Path(sock)
        self.bin = Path("/nonexistent/drome")


class W:
    """What the support reads of a World."""

    def __init__(self, sock="/nonexistent.sock", built=()):
        self.agora = {}
        self.drome = Drome(sock)
        self.built = set(built)

    def areas_built(self):
        return self.built

    def marker(self, alias):
        return f"<{alias}>"


class Answers(unittest.TestCase):
    def test_a_refusal_is_read_from_every_surface(self):
        api = {"surface": jn.API, "refused": True, "status": 409,
               "answer": {"error": "not-joined", "reasons": [], "body": {"error": "not-joined", "as": "owner"}}}
        cli = {"surface": jn.CLI, "refused": True, "status": 1,
               "answer": {"error": "owner-only", "reasons": ["owner-only"]}}
        mcp = {"surface": jn.MCP, "refused": True, "status": None,
               "answer": {"error": "message-too-long", "bytes": 66560, "limit": 65536}}
        self.assertTrue(jn.refused_with(api, "not-joined"))
        self.assertTrue(jn.refused_with(cli, "owner-only"))
        self.assertTrue(jn.refused_with(mcp, "message-too-long"))
        self.assertFalse(jn.refused_with(cli, "not-joined"))
        self.assertEqual(jn.code_of({"answer": {"error": None, "body": {"error": "x"}}}), "x")
        ok = {"surface": jn.API, "refused": False, "status": None, "answer": {"error": "not-joined"}}
        self.assertFalse(jn.refused_with(ok, "not-joined"), "a success is never a refusal")

    def test_the_cli_answers_json_or_is_not_built(self):
        w = W()
        got = jn.from_cli(w, "post", {"status": 1, "stdout": '{"error": "not-joined"}',
                                      "stderr": "", "json": {"error": "not-joined"}})
        self.assertEqual((got["refused"], got["status"]), (True, 1))
        got = jn.from_cli(w, "join", {"status": 0, "stdout": "{}", "stderr": "", "json": {"changed": True}})
        self.assertFalse(got["refused"])
        with self.assertRaises(AssertionError) as e:
            jn.from_cli(w, "join", {"status": 2, "stdout": "", "stderr": "unknown command join",
                                    "json": None})
        self.assertIn("not implemented", str(e.exception))
        with self.assertRaises(AssertionError) as e:
            jn.from_cli(W(built=["9.3"]), "join", {"status": 2, "stdout": "", "stderr": "x", "json": None})
        self.assertNotIn("not implemented", str(e.exception))

    def test_the_mcp_server_answers_json(self):
        w = W()
        got = jn.from_mcp(w, "post", {"isError": True, "text": '{"error": "not-joined"}',
                                      "json": {"error": "not-joined"}})
        self.assertTrue(jn.refused_with(got, "not-joined"))
        with self.assertRaises(AssertionError):
            jn.from_mcp(w, "post", {"isError": True, "text": "unknown tool", "json": None})

    def test_a_read_is_asked_with_after_and_wait(self):
        self.assertEqual(jn.messages_args(jn.CLI, "c1", 3, 60),
                         ["messages", "c1", "--after", "3", "--wait", "60"])
        self.assertEqual(jn.messages_args(jn.MCP, "c1", 3, 2), {"conversation": "c1", "after": 3, "wait": 2})

    def test_what_is_asked_is_kept_in_order(self):
        w = W()
        jn.asked(w, "join", jn.OWNER, jn.CLI, {"refused": False, "answer": {}})
        jn.asked(w, "post", jn.OWNER, jn.CLI, {"refused": True, "answer": {"error": "not-joined"}})
        jn.asked(w, "join", jn.SESSION, jn.MCP, {"refused": True, "answer": {"error": "bad-as"}})
        self.assertEqual(jn.last(w, "join")["who"], jn.SESSION)
        self.assertEqual(jn.last(w, "post")["got"]["answer"]["error"], "not-joined")
        with self.assertRaises(AssertionError):
            jn.last(w, "leave")
        self.assertIn("bad-as", jn.asked_lately(w))


class HeldRead(unittest.TestCase):
    def test_a_read_through_the_cli_is_timed_in_its_thread(self):
        w = W()
        calls = []

        def cli(prefix, sock, *args, timeout=None):
            calls.append(args)
            time.sleep(0.3)
            return {"status": 0, "stdout": "", "stderr": "", "json": {"messages": [{"seq": 4, "text": "x"}]}}
        with mock.patch.object(jn.frontdoor, "cli", cli), mock.patch.object(jn.oa, "prefix", lambda w, who: ["drome"]):
            r = jn.Reader(w, jn.CLI, "c1", 3, 2).start().outcome(10)
        self.assertEqual(calls, [("messages", "c1", "--after", "3", "--wait", "2")])
        self.assertGreaterEqual(r.ended - r.started, 0.3)
        self.assertEqual(jn.read_messages(r.got, w, jn.CLI), [{"seq": 4, "text": "x"}])

    def test_a_read_that_fails_is_reported(self):
        w = W()

        def cli(prefix, sock, *args, timeout=None):
            return {"status": 2, "stdout": "", "stderr": "unknown command messages", "json": None}
        with mock.patch.object(jn.frontdoor, "cli", cli), mock.patch.object(jn.oa, "prefix", lambda w, who: ["drome"]):
            r = jn.Reader(w, jn.CLI, "c1", 3, 2).start()
            with self.assertRaises(AssertionError) as e:
                r.outcome(10)
        self.assertIn("not implemented", str(e.exception))

    def test_a_reader_follows_through_the_cli_or_the_mcp_server(self):
        with self.assertRaises(AssertionError):
            jn.Reader(W(), jn.API, "c1", 0, 2)


class Readings(unittest.TestCase):
    def test_a_join_entry_names_who_what_the_surface_and_the_time(self):
        from steps import joins as steps
        good = {"as": "owner", "action": "join", "surface": "cli", "at": "2026-10-25T10:00:00Z"}
        self.assertEqual(steps.entry_problems(good, "owner", "join", jn.CLI), [])
        self.assertEqual(len(steps.entry_problems(dict(good, surface="api"), "owner", "join", jn.CLI)), 1)
        self.assertEqual(len(steps.entry_problems(dict(good, at=None), "owner", "join", jn.CLI)), 1)
        self.assertEqual(len(steps.entry_problems(good, "owner", "leave", jn.CLI)), 1)

    def test_who_posted_is_read_from_the_message(self):
        from steps import joins as steps
        w = W()
        msgs = [{"seq": 1, "text": "holding <M1>.", "from": {"as": "owner", "by": "tester", "surface": "cli"}},
                {"seq": 2, "text": "holding <M2>.", "from": {"as": "session", "by": "tester", "surface": "mcp"}}]
        self.assertEqual(steps.from_problems(w, msgs, "M1", jn.OWNER, jn.CLI), [])
        self.assertEqual(steps.from_problems(w, msgs, "M2", jn.SESSION, jn.MCP), [])
        self.assertEqual(len(steps.from_problems(w, msgs, "M2", jn.OWNER, jn.CLI)), 2)
        self.assertEqual(steps.from_problems(w, msgs, "M9", jn.OWNER, jn.CLI), ["0 messages hold M9, not one"])

    def test_joined_and_joins_must_be_lists(self):
        w = W()
        with mock.patch.object(jn, "record", lambda world, c: {"name": c, "versions": [{}]}):
            with self.assertRaises(AssertionError) as e:
                jn.joined(w, "c1")
            self.assertIn("not implemented", str(e.exception))
            with self.assertRaises(AssertionError):
                jn.joins(w, "c1")
        with mock.patch.object(jn, "record", lambda world, c: {"joined": [{"as": "owner", "since": "t"}],
                                                               "joins": []}):
            self.assertEqual(jn.joined(w, "c1"), [{"as": "owner", "since": "t"}])
            self.assertEqual(jn.joins(w, "c1"), [])


class Server:
    """A stand-in for frontdoor.Mcp: offers `tools`, and records each call."""

    def __init__(self, tools, result):
        self.tools, self.result, self.calls = tools, result, []

    def start(self):
        return self

    def stop(self):
        pass

    def call(self, tool, arguments):
        self.calls.append((tool, arguments))
        return self.result


class AsThroughMcp(unittest.TestCase):
    """Area 9.4: `as` on the MCP server's join, leave and post."""

    def server(self, result, tools=("join", "leave", "post", "messages")):
        s = Server({t: {} for t in tools}, result)
        return s, mock.patch.object(jn, "mcp_server", lambda w, **kw: s)

    def test_as_is_sent_only_when_named(self):
        s, patch = self.server({"isError": False, "text": "{}", "json": {"changed": True}})
        with patch:
            w = W(built=["9.3", "9.4"])
            a = jn.join(w, "c1", jn.MCP)
            b = jn.join(w, "c1", jn.MCP, as_="owner")
            c = jn.leave(w, "c1", jn.MCP, as_="owner")
            d = jn.leave(w, "c1", jn.MCP)
            e = jn.post(w, jn.OWNER, "c1", "hello", jn.MCP, as_="owner")
            f = jn.post(w, jn.SESSION, "c1", "hi", jn.MCP)
        self.assertEqual(s.calls, [
            ("join", {"conversation": "c1"}), ("join", {"conversation": "c1", "as": "owner"}),
            ("leave", {"conversation": "c1", "as": "owner"}), ("leave", {"conversation": "c1"}),
            ("post", {"conversation": "c1", "text": "hello", "as": "owner"}),
            ("post", {"conversation": "c1", "text": "hi"})])
        self.assertEqual([x["who"] for x in (a, b, c, d, e, f)],
                         [jn.SESSION, jn.OWNER, jn.OWNER, jn.SESSION, jn.OWNER, jn.SESSION])

    def test_who_posts_through_the_mcp_server(self):
        with self.assertRaises(AssertionError):
            jn.post(W(), jn.SESSION, "c1", "x", jn.MCP, as_="owner")
        with self.assertRaises(AssertionError):
            jn.post(W(), jn.OWNER, "c1", "x", jn.MCP)
        with self.assertRaises(AssertionError):
            jn.post(W(), jn.OWNER, "c1", "x", jn.CLI, as_="owner")

    def test_a_refusal_of_the_mcp_server_itself_may_be_text(self):
        s, patch = self.server({"isError": True, "text": "bad-as: as is owner or session", "json": None})
        with patch:
            a = jn.join(W(), "c1", jn.MCP, as_="nobody")
            b = jn.leave(W(), "c1", jn.MCP, as_="nobody")
        self.assertTrue(jn.refused_with(a["got"], "bad-as"))
        self.assertTrue(jn.refused_with(b["got"], "bad-as"))
        self.assertEqual(a["who"], "nobody")

    def test_area_93s_calls_still_need_json(self):
        s, patch = self.server({"isError": True, "text": "unknown argument", "json": None})
        with patch, self.assertRaises(AssertionError) as e:
            jn.leave(W(), "c1", jn.MCP)
        self.assertIn("area 9.3", str(e.exception))

    def test_a_join_through_a_server_without_it_is_not_built(self):
        s, patch = self.server({}, tools=("leave", "post", "messages"))
        with patch, self.assertRaises(AssertionError) as e:
            jn.join(W(built=["9.3"]), "c1", jn.MCP)
        self.assertIn("not implemented: drome's build does not list area 9.4", str(e.exception))
        self.assertEqual(s.calls, [])

    def test_the_area_of_a_call(self):
        self.assertEqual(jn.area_of("join", None), "9.4")
        self.assertEqual(jn.area_of("leave", "nobody"), "9.4")
        self.assertEqual(jn.area_of("post", None), "9.3")


class ToolReadings(unittest.TestCase):
    def test_a_tool_takes_as_when_its_schema_has_it(self):
        from steps import joins as steps
        self.assertTrue(steps.takes({"inputSchema": {"properties": {"conversation": {}, "as": {}}}}, "as"))
        self.assertFalse(steps.takes({"inputSchema": {"properties": {"conversation": {}}}}, "as"))
        self.assertFalse(steps.takes({}, "as"))

    def test_a_description_holds_the_sentence_byte_for_byte(self):
        from steps import joins as steps
        s = "Use as owner only when the owner has said so in chat."
        tools = {"join": {"description": f"Joins a conversation. {s}"},
                 "leave": {"description": s.lower()},
                 "post": {}}
        problems = steps.description_problems(tools, ("join", "leave", "post", "nope"), s)
        self.assertEqual(len(problems), 3)
        self.assertTrue(problems[0].startswith("the description of leave"))
        self.assertEqual(problems[2], "it offers no nope")

    def test_the_joins_are_compared_as_a_whole_in_order(self):
        from steps import joins as steps
        at = "2026-10-25T10:00:00Z"
        got = [{"as": a, "action": x, "surface": "mcp", "at": at}
               for a, x in (("owner", "join"), ("session", "join"), ("owner", "leave"), ("session", "leave"))]
        expected = [("owner", "join"), ("session", "join"), ("owner", "leave"), ("session", "leave")]
        self.assertEqual(steps.whole_joins_problems(got, expected, jn.MCP), [])
        self.assertEqual(len(steps.whole_joins_problems(got[:3], expected, jn.MCP)), 1)
        swapped = [got[1], got[0], got[2], got[3]]
        self.assertEqual(len(steps.whole_joins_problems(swapped, expected, jn.MCP)), 2)
        cli = [dict(got[0], surface="cli")] + got[1:]
        self.assertEqual(len(steps.whole_joins_problems(cli, expected, jn.MCP)), 1)


if __name__ == "__main__":
    unittest.main()

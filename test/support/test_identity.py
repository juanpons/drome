# SPDX-License-Identifier: Apache-2.0
"""Self-test of support/identity.py: the Model line and the agora line, read from a request's one
system message (ARCHITECTURE.md, "drome's API, from area 1.7"). No drome is needed."""
import unittest

from support import identity as idn

LINE = "drome: your drome alias is tm"
AGORA = "drome: in the agora c1 the other members are [m1]"


def entry(*messages, n=1):
    return {"n": n, "body": {"messages": [{"role": r, "content": c} for r, c in messages]}}


def system(*parts):
    return "\n\n".join(parts)


class Lines(unittest.TestCase):
    def test_the_lines_are_as_specified(self):
        self.assertEqual(idn.model_line("tm"), LINE)
        self.assertTrue(AGORA.startswith(idn.AGORA_PREFIX))

    def test_the_model_line_after_the_marker_passes(self):
        e = entry(("system", system("drome-cache-scope: s1", LINE, "Instructions M-I")),
                  ("user", "task"))
        self.assertEqual(idn.model_line_problems(e, LINE), [])
        text = idn.system_text(e)
        self.assertEqual(text[idn.line_ends(text):].lstrip("\n"), "Instructions M-I")

    def test_the_marker_alone_with_the_model_line_passes(self):
        """A judge's request of a program fuse holds the marker and the Model line alone."""
        self.assertEqual(idn.model_line_problems(entry(("system", system("drome-cache-scope: s1", LINE))),
                                                 LINE), [])

    def test_what_fails(self):
        cases = {
            "no line": entry(("system", system("drome-cache-scope: s1", "Instructions"))),
            "no marker": entry(("system", system(LINE, "Instructions"))),
            "line after the instructions": entry(("system", system("drome-cache-scope: s1",
                                                                   "Instructions", LINE))),
            "another model": entry(("system", system("drome-cache-scope: s1",
                                                     "drome: your drome alias is tj"))),
            "the line as area 1.7 first built it": entry(("system", system(
                "drome-cache-scope: s1", "drome: you are tm, served as openai/gpt-oss-20b"))),
            "line with more": entry(("system", system("drome-cache-scope: s1", LINE + "."))),
            "no system message": entry(("user", "task")),
            "the marker with a space": entry(("system", system("drome-cache-scope: a b", LINE))),
        }
        for what, e in cases.items():
            with self.subTest(what):
                self.assertTrue(idn.model_line_problems(e, LINE))

    def test_the_last_line_and_lines_beginning(self):
        e = entry(("system", system("drome-cache-scope: s1", LINE, "Instructions", "Skill", AGORA)),
                  ("user", "task\n" + idn.AGORA_PREFIX + " quoted"))
        self.assertEqual(idn.last_line(e), AGORA)
        self.assertEqual(idn.lines_beginning(e, idn.AGORA_PREFIX), [AGORA, idn.AGORA_PREFIX + " quoted"])
        self.assertEqual(idn.lines_beginning(entry(("system", "x drome: in the agora")),
                                             idn.AGORA_PREFIX), [])
        self.assertIsNone(idn.last_line(entry(("user", "task"))))


class TextBesideCalls(unittest.TestCase):
    """BS-388's responses (steps/context.py, responds_n_calls_with_text), streamed by a real tm:
    each the text of 2000 tokens with its own marker, then one call."""

    def test_each_response_holds_its_text_and_one_call(self):
        import json
        from doubles import control
        from doubles.test_doubles import request, sse
        from steps import context as steps
        from support import context as ctx

        class World:
            models = ["tm"]

        class Context:
            pass

        c = Context()
        c.world = World()
        steps.responds_n_calls_with_text(c, "tm", 6, "probe-reads", 2000)
        m = control.model()
        self.addCleanup(m.stop)
        m.control("light", {"on": True})  # no job log to wait for
        m.control("script", {"steps": c.world.script, "by": "request", "final": "end"})
        for i, marker in enumerate(c.world.text_markers, 1):
            conn, _, frames, _ = sse(m.port, request(0))
            conn.close()
            deltas = [json.loads(f)["choices"][0]["delta"] for f in frames[:-1]]
            text = "".join(d.get("content") or "" for d in deltas)
            calls = [tc for d in deltas for tc in d.get("tool_calls") or [] if tc.get("id")]
            self.assertEqual(ctx.tokens(text.encode()), 2000)
            self.assertTrue(text.startswith(f"text {marker} "))
            self.assertEqual([(tc["id"], tc["function"]["name"]) for tc in calls],
                             [(f"call-text-{i}", "probe-reads")])
        conn, _, _, raw = sse(m.port, request(0))
        conn.close()
        self.assertIn(b'"end"', raw)


if __name__ == "__main__":
    unittest.main()

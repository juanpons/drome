# SPDX-License-Identifier: Apache-2.0
"""Area 1.7's support: the two lines by which a request tells a model who it is (ARCHITECTURE.md,
"drome's API, from area 1.7"; the Model line as fixes-5 corrects it, "drome's API, for issues
#146, #147 and #148").

- **The one system message** holds its parts in order, each separated from the next by a blank
  line: the cache marker, `drome-cache-scope: <scope>`, when the Model's step has one (the test
  models declare no `cache`, so their step is `salt` and the marker is always there); the Model
  line; what the request held before area 1.7; and last, in a step request of a member of a
  conversation, the agora line.
- **"After the cache marker and before anything else"** is the system message's second line, the
  marker its first ("For the test session"). The parts being separated by a blank line, a line
  here is a non-blank one: the blank lines between parts are passed over in counting.
- **The Model line** is `drome: your drome alias is <name>` (issue #148; area 1.7 first built it
  as `drome: you are <name>, served as <model>`); **the agora line** `drome: in the agora
  <conversation> the other members are <tags>` (FS-451 as area 9.2 corrects it; it named the
  member's node, job and attempt before). Each is compared as a whole line, byte for byte; the
  scenarios give both lines' text themselves.
"""
from doubles.tm import SCOPE_MARKER, text_of
from support import context as ctx

AGORA_PREFIX = "drome: in the agora"


def model_line(name):
    return f"drome: your drome alias is {name}"


def system_text(entry):
    """The text of the request's first message when it is a system one, else None."""
    msgs = ctx.messages(entry)
    first = msgs[0] if msgs and isinstance(msgs[0], dict) else {}
    return text_of(first.get("content")) if first.get("role") == "system" else None


def lines(text):
    """The non-blank lines of `text`, in order."""
    return [line for line in (text or "").split("\n") if line.strip()]


def is_marker(line):
    scope = line[len(SCOPE_MARKER):] if line.startswith(SCOPE_MARKER) else ""
    return bool(scope.strip()) and not any(c.isspace() for c in scope)


def model_line_problems(entry, expected):
    """What is wrong with the request's system message for FS-450: none, if its first line is the
    cache marker and its second `expected`."""
    what = f"request {entry.get('n')}"
    text = system_text(entry)
    if text is None:
        first = (ctx.messages(entry) or [None])[0]
        return [f"{what} begins with {str(first)[:120]!r}, not a system message"]
    got = lines(text)
    if not got or not is_marker(got[0]):
        return [f"the system message of {what} begins with {(got or [''])[0][:80]!r}, not the "
                f"cache marker {SCOPE_MARKER}<scope>"]
    if len(got) < 2 or got[1] != expected:
        return [f"the system message of {what} holds {(got[1] if len(got) > 1 else None)!r} "
                f"after the cache marker, not the line {expected!r}: {text[:300]!r}"]
    return []


def line_ends(text):
    """The offset just past the system message's second line: where what follows the Model line
    begins."""
    seen, offset = 0, 0
    for line in text.split("\n"):
        offset += len(line) + 1
        if line.strip():
            seen += 1
            if seen == 2:
                return offset
    return len(text)


def last_line(entry):
    text = system_text(entry)
    got = lines(text)
    return got[-1] if got else None


def lines_beginning(entry, prefix):
    """Every line of every message of the request that begins with `prefix`."""
    out = []
    for m in ctx.messages(entry):
        if isinstance(m, dict):
            out += [line for line in text_of(m.get("content")).split("\n")
                    if line.startswith(prefix)]
    return out

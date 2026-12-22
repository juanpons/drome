# SPDX-License-Identifier: Apache-2.0
"""Area 1.8's support: the most tokens one response may hold (ARCHITECTURE.md, "drome's API, from
area 1.8", "For the test session").

- **A node's limit** is its `budget.maxTokens`; a node's `budget` declares at least one field, so
  one holding `maxTokens` alone is valid (SCHEMA.yaml).
- **A response limit** is any of LIMITS in a request's body, as tm received it.
- **A node's requests** are those whose body's `user` is one of its attempts (ARCHITECTURE.md,
  "drome's API, from area 3.1": drome names the attempt a request is for); a summary request is
  one tm tells as such (doubles/tm.py, is_summary), as area 1.7's steps tell it.
- **A response cut at its length** is one tm streams as its role, the text, and a last chunk whose
  `finish_reason` is `length`, then [DONE]: a script step of exactly these chunks.
- **What drome recorded of a response**: the call's `response` record, its `content` the bytes as
  they arrived; and the settlement's stored output, `{"content", "message", "finishReason",
  "error"}` (As built in area 1.3).
"""
import json

from doubles import tm
from support import context as ctx

LIMITS = ("max_tokens", "max_completion_tokens", "n_predict")
CC, CC_MODEL = "claude-code:", "cc-limit"  # BS-937's Model, on Claude Code's wire (FS-946)


def declare(w, node, n):
    """`node` declares `budget.maxTokens` n, beside anything else its budget declares."""
    spec = w.node_spec(node)
    budget = spec.get("budget") or {}
    budget["maxTokens"] = n
    spec["budget"] = budget
    return spec


def limits(entry):
    """The response limits the request's body carries, {name: value}."""
    body = entry.get("body") or {}
    return {k: body[k] for k in LIMITS if k in body}


def attempts(w, node, log=None):
    """The ids of `node`'s attempts, in order."""
    return [a.get("attempt") for a in (log or w.log()).attempts_of(node) if a.get("attempt")]


def requests_of(w, node, models=None, log=None):
    """Every request of `node`'s attempts that the test models received, step and summary requests
    alike, in the order each model received them."""
    ids = set(attempts(w, node, log))
    out = []
    for m in models or w.models:
        if m in w.doubles:
            out += [e for e in w.doubles[m].received() if (e.get("body") or {}).get("user") in ids]
    return out


def is_summary(entry):
    return bool(entry.get("summary") or ctx.is_summary(entry.get("body")))


def cut_chunks(text):
    """A response of `text` that the server ends for its length."""
    return [tm.chunk({"role": "assistant"}), tm.chunk({"content": text}), tm.chunk({}, "length")]


def sent_bytes(entry):
    """What tm wrote of its response to the request, frame by frame, before it stopped: [DONE]
    too, if it finished."""
    chunks = entry.get("chunks") or []
    data = b"".join(tm.frame(i, c) for i, c in enumerate(chunks[:entry.get("sent", 0)], 1))
    return data + (tm.DONE if entry.get("completed") else b"")


def model_calls(log, attempt, purpose=None):
    """The model calls of `attempt`, by their intent records, in order; of `purpose` alone if
    given (`step` or `summary`)."""
    out = []
    for r in log.kind("intent"):
        b = r["body"]
        if b.get("attempt") != attempt or (b.get("target") or {}).get("kind") != "model":
            continue
        if purpose is not None and (b.get("purpose") or "step") != purpose:
            continue
        out.append(b.get("call"))
    return out


def stored_output(w, settlement):
    """A model request's stored output, as its settlement names it, parsed; None if it is not
    JSON."""
    digest = settlement["body"].get("output")
    if not digest:
        return None
    data = w.api.artifact(digest)
    try:
        return json.loads(data)
    except (TypeError, ValueError):
        return None

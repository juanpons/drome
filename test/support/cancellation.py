# SPDX-License-Identifier: Apache-2.0
"""A cancelled job's attempts and questions (issue #129; ARCHITECTURE.md, "drome's API, for issues
#128 and #129", "Cancellation (#129)").

A slow test model holds its node's request open: tm sends one chunk every n seconds, and records
a request whose client closed the connection before [DONE] with "closed" and "closedAt". "Within
n seconds" counts on the wall clock from just before cancel(job) was called (World.cancelled_at).
"""
import time

WITHIN = 5.0   # what "within n seconds" is when no step gave it
POLL = 0.2


def is_node(w, name):
    return name == w.node_name or name in w.extra_nodes


def model_requests(w, model):
    """The requests `model` received, summaries left out."""
    return [e for e in w.doubles[model].received() if not e.get("summary")]


def node_running(w, node):
    """`node`'s job admitted and its attempt started; on a slow test model, until that attempt's
    request is open, its first chunk sent, so that a cancellation finds it running."""
    w.flush_givens()
    w.ensure_applied()
    w.running[node] = w.wait_attempt(node)
    spec = w.node if node == w.node_name else w.extra_nodes.get(node) or {}
    model = spec.get("model") or (w.models[0] if w.models else None)
    if model in w.slow:
        w.wait_for(f"the request of {node} to {model} open", lambda: [
            e for e in model_requests(w, model)
            if e.get("sent", 0) >= 1 and not e.get("completed") and not e.get("closed")])


def deadline(w):
    if w.cancelled_at is None:
        raise AssertionError("the scenario recorded no cancellation before this step")
    return w.cancelled_at + (w.within if w.within is not None else WITHIN)


def until(w, what, ask, by):
    """ask() until it gives something true, or the wall clock passes `by`: (that value, None), or
    (None, what was last seen) once it has passed. ask() returns (done, seen)."""
    while True:
        done, seen = ask()
        if done:
            return done, None
        if time.time() > by:
            return None, seen
        if not w.drome.alive():
            raise w.drome.not_reachable(f"drome stopped while waiting for {what}")
        time.sleep(POLL)


def attempt_of(w, node):
    """The attempt "<node> is running" waited for, else the node's last."""
    if node in w.running:
        return w.running[node]
    started = w.log().attempts_of(node)
    if not started:
        raise AssertionError(f"the job log records no attempt of {node}")
    return started[-1].get("attempt")

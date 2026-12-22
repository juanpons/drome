# SPDX-License-Identifier: Apache-2.0
p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
s = open(p, encoding="utf-8").read()

def sub(old, new):
    global s
    assert s.count(old) == 1, old[:70]
    s = s.replace(old, new)

sub("**Status: first area drafted, for the owner's review.** Created by claude-opus-5 at the owner's\ndirection, 2026-09-18. Nothing here is verified.",
    "**Status: section 1 drafted, for the owner's review.** Created by claude-opus-5 at the owner's\ndirection, 2026-09-18; section 1 completed 2026-09-19. Nothing here is verified.")

for row, st in [("| 1.1 | A call between two commits |", None)]:
    pass
sub("ALT-2, inventories A and F | Not started |", "ALT-2, inventories A and F; ALT-1, \"Identity and secrets\" | Drafted below |")
sub("| 1.3 | What enters a node's context | ALT-2, inventory A, \"Provenance of model input\" | Not started |",
    "| 1.3 | What enters a node's context | ALT-2, inventory A, \"Provenance of model input\"; ALT-1, \"Context as a budget\" | Drafted below |")
sub("| 1.4 | Output contracts at the node's boundary | ALT-1, \"Output contracts\" | Not started |",
    "| 1.4 | Output contracts at the node's boundary | ALT-1, \"Output contracts\" and \"Durability\" | Drafted below |")
sub("| 1.5 | Failure classes | ALT-1, \"Failure classes and recovery\" | Not started |",
    "| 1.5 | Failure classes | ALT-1, \"Failure classes and recovery\" | Drafted below |")

sub("""- **Intent record** — the job-log event saying that a call is about to start: its id, the
  tool or model, and a reference to its arguments.""",
"""- **Intent record** — the job-log event saying that a call is about to start: its id, the
  tool or model, the tool's class, the identity of the attempt making it, the name and version
  of any secret attached, and a reference to its arguments.""")

sub("""- **Derivation node** — a node given no `acts` tool. How a node's kind is established is
  area 1.2.
- **Effect node** — a node given at least one `acts` tool.""",
"""- **Derivation node** — a node whose recorded kind is `derivation`; **effect node** — one
  whose recorded kind is `effect`. FS-27 says how the kind is established: in short, a node
  granted an `acts` tool is an effect node.
- **Grant** — a tool listed under a node's `tools`, which the node may call. A tool under
  `proposes` is not granted.""")

sub("""- **`interrupted`** — the recorded outcome of a call, or of an attempt, that was cut short by
  drome stopping, where no effect on the world is in doubt. It is distinct from every failure
  outcome.""",
"""- **`interrupted`** — the recorded outcome of a call, or of an attempt, that was cut short by
  drome stopping, where no effect on the world is in doubt. It is distinct from every failure
  outcome.
- **`stalled`** — the recorded outcome of an attempt whose execution unit stopped while drome
  kept running. Also distinct from every failure outcome.
- **`refused`**, **`denied`** — the outcome of a call drome did not make: `refused` because
  the tool was not granted, `denied` because its approval was anything but an allow.
- **Execution unit** — the container, or its equivalent, in which one attempt runs. It is
  fenced: its only way out is drome's **model gateway**, through which every model request
  goes, and drome's **tool proxy**, through which every tool call goes.
- **Store** — where drome keeps artifacts: node outputs, spilled results, stored call output.
  An artifact is **readable** when a node or client can read it through drome.
- **Output contract** — what a node declares it emits: a schema, invariants and executable
  checks, with the contract's strength. A **check** is one of these applied to one output.
- **Blocked** — the state of a node that cannot proceed until a **question** is answered. The
  question is a record naming the node, what is asked, and whom it is addressed to.
- **Failure class** — one of ALT-1's seven: `transient`, `capability`, `underspecified`,
  `policy`, `upstream`, `budget`, `loop`.
- **Spend** — the cost recorded for a node's calls, across all its attempts, priced by the
  `Model` manifests.
- **Lease** — the time, set by policy, within which drome must notice that an execution unit
  has stopped.""")

sub("""**What testing this area needs.** Tests must be able to stop drome at each crash point and
restart it. They need a test tool that records every invocation it receives, and a test model
that streams a scripted response and can be cut off after a chosen number of chunks. All three
are requirements on the architecture, to be stated there.""",
"""**What testing section 1 needs.** These are requirements on the architecture, to be stated
there:

- stopping drome at each crash point, and at each step of publishing an output, and restarting
  it;
- test tools that record every invocation they receive — arguments, idempotency key,
  credential, and what the job log held at that moment — and that can be served by an MCP
  server with chosen annotations;
- test models that stream scripted responses, can be cut off after a chosen number of chunks,
  record every request they receive with its tool definitions, carry a declared price, and can
  reject a request as too long, time out or drop the connection;
- a test approver that allows, denies, errs, answers malformed, or does not answer;
- killing a running attempt's execution unit, and a runtime that can be configured without one
  of its isolation features;
- a test service on the host's loopback, one on the local network, and a public address, to
  try from inside a unit;
- drome operations, available to tests, to rebuild a model request and to query an execution
  unit's state.""")

open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")

# drome — the DAG

**Status: verified by the owner, 2026-09-23.** Drafted by claude-opus-5 at the owner's
direction, 2026-09-17. It pins down what "DAG" means in [INTENT.md](INTENT.md). Statements
marked *(candidate #n)* were candidates when this was written; several have since been settled
in [specs/](/specs/FUNCTIONAL-SPECS.md) — #74 and #85 as FS-128 and FS-129, and #57, #84, #87
and #221 elsewhere — while the rest remain open. [CANDIDATES.md](CANDIDATES.md) is the
register. The evidence behind all of this is in [Execution model](/context/execution-model.md).

## The structure

A directed acyclic graph is a set of nodes joined by one-way edges, with no path that leads
from a node back to itself. Acyclicity is what gives the graph its useful properties:

- **Topological order.** The nodes can always be listed so that every node comes after
  everything it depends on.
- **Readiness.** A node is ready once all its predecessors are done. Nodes with no
  predecessors are ready at the start.
- **Independence.** If neither of two nodes can reach the other, neither one's result can
  affect the other, so they can run at the same time.
- **Width and depth.** Width is how many nodes can run at once, which bounds parallelism. The
  longest remaining path, the **critical path**, sets the finish time. Work that is not on the
  critical path does not bring completion closer.

## What the parts mean in drome

| Graph term | In drome |
|---|---|
| Node | One task: usually an agent task — a model plus a harness doing one piece of work — but possibly a program with no model in it. See "What a node can be" |
| Edge A → B | B reads A's output. The edge is a data dependency, not a "runs after" instruction. |
| What an edge carries | A reference to A's saved output. It never carries the output inline or A's transcript. |
| Job | One DAG: all the tasks for one piece of work |
| Ready node | A task whose inputs all exist, so it can be dispatched |

drome will derive ordering only from data. Tasks that do not read each other's outputs,
directly or indirectly, may run in parallel. The context window is never the transport.

Downstream tasks will receive a predecessor's output artifact, not its reasoning. The
transcript stays retrievable through lineage for attribution *(candidate #74)*. A task may
read any earlier output in its job, not only those of its direct predecessors *(candidate
#85)*.

## Lineage: the graph as a record

The DAG is the plan of what may run. **Lineage** is the record of what actually ran. For every
output it says:

- which inputs the output was derived from, and which versions of them *(candidate #19)*
- which task, model and serving configuration produced it *(candidates #57, #213)*

Re-running an agent task gives a different answer. For drome, lineage is therefore a record
of **provenance, not a means of recovery**:

- An output that anything depends on is saved, not recomputed.
- Re-deriving a failed or lost output produces a **replacement**, not the original. The
  replacement is an event: whatever consumed the original becomes stale and goes through
  invalidation.
- Lineage records what came from what and what replaced what, and supports attribution
  when a failure surfaces downstream.

The unit of recovery is *re-derive differently, from a checkpoint*. It is never *resume
exactly* and never *recompute the same thing*.

## Acyclic, although agents loop

Agent work loops: it revises, retries and consults again. drome will keep the graph acyclic by
**unrolling** each loop.

- Consulting a role again creates a new node that reads the earlier node's output. It never
  adds an edge back to the earlier node *(candidate #84)*.
- A retry is a new node, linked in lineage to the attempt it replaces.

The graph also **grows while it runs**, because it cannot always be drawn in advance:

- A planner may stream nodes to the dispatcher as it writes them *(candidate #12)*.
- An agent may create tasks. Creating them is itself a recorded task, and the created tasks
  carry that in their lineage *(candidate #221)*.
- A task that fails may be split into smaller tasks *(candidate #194)*.

Growth cannot create a cycle as long as a new node reads only from nodes that already exist
*(candidate #87)*.

## Two sources of width

- **Decomposition.** Different parts of one task run at once.
- **Redundancy.** The same task runs several times. Because each run is a different sample,
  the copies converge on a **fuse** node, which has one input per attempt and selects among
  the attempts or synthesises from them. See
  [Speculation and fuse](/context/speculation-and-fuse.md).

Neither multiplies speed by the width. Planning, the slowest branch, tool and sandbox waits,
and re-sent shared context all stay serial.

## What a node can be, and how it can end

- **What executes it.** An **agent** — a model inside drome's agent loop — or a **program**
  with no model in it, such as a script, a simulator or a training run. Agent nodes always
  give a different answer when run again. A program node may be deterministic, and only then
  may its stored output be reused as the answer. The full set of axes, and each node's output
  contract, are proposed in [ALTERNATIVE-1](ALTERNATIVE-1.md), "Node kinds and output
  contracts".
- **What it may touch.** A **derivation** writes nowhere shared, so running it more than once is safe. An
  **effect** acts on the world and is never run speculatively or more than once. This rule is
  enforced structurally, whatever does the scheduling. See
  [Derivation and effect tasks](/context/derivation-and-effect-tasks.md).
- **States beyond running and done.**
  - **Blocked:** the task cannot proceed, for example because it needs a person.
    Independent branches keep running, so one blocked node does not hold up the graph.
  - **Stalled:** the task died. It is recovered according to its kind.

  See [Blocked tasks and attribution](/context/blocked-and-attribution.md).

## What the DAG does not settle

- **Who writes the graph, and who schedules over it.** The options are hand-written policy, a
  learned router, a simple dispatcher with an LLM orchestrator, or a combination. This is open
  in [Execution model](/context/execution-model.md).
- **The scheduling decisions themselves.** What to run, how many times, on which model, and
  what to stop are all decided over the graph and are not part of it.

## Example

```
spec ──► plan ──┬──► impl-A ×3 ──► fuse-A ──┐
                └──► impl-B ────────────────┴──► integrate ──► [effect] open PR
```

- `impl-A` and `impl-B` do not read each other's outputs, so they run in parallel
  (decomposition).
- `impl-A` runs three times, and `fuse-A` selects among the attempts (redundancy).
- `integrate` becomes ready once both of its inputs exist.
- Opening the PR is an effect. It runs once, and only after its input has been accepted.
- If `fuse-A`'s output is later replaced, `integrate`'s output becomes stale.

# Alternative 4 — a harness to rule them all: drome drives other harnesses

**Status: verified by the owner, 2026-09-23.** The owner's alternative, first written up
2026-09-18. The idea is the
owner's; the writing is claude-opus-5's. It is a **rival** to Alternatives 1, 2 and 3, not a
stage of any of them: one of several paths being explored towards [INTENT.md](INTENT.md).

**In reserve, 2026-09-18.** The owner chose a consolidation of Alternatives 1, 2 and 3, which
keeps drome's own agent loop. This alternative is neither adopted nor rejected. The chosen
direction builds the fence described below in any case, and specifies what executes inside a
node as a replaceable part, so this alternative stays open. It would be reopened by running
its admission test ("The falsifiable claim"). See [INTENT.md](INTENT.md), "The chosen
direction".

**What is evidence and what is not.** The corpus documents three harnesses in full — Pi,
DeepSeek Harness and Hermes — and mentions Claude Code and Codex only through measurements of
them (TraceLab, the Claude Code reverse-engineering) and through Fugu, which installs itself
into both. **Nothing in `raw/` documents the headless, SDK or configuration interfaces of
Claude Code, Codex or any other closed harness.** Every statement below about what such a
harness offers is reasoning, marked as such, and has to be checked against the harness itself
before anything rests on it.

## In one paragraph

drome writes **no agent loop of its own**. An agent node is run by an existing harness —
Claude Code, Codex, OpenCode, Pi, DeepSeek Harness, Hermes, or whatever does the work best —
started headless inside an execution unit that drome owns. drome does not trust the harness
and does not need to: it holds **everything around it**. It prepares the workspace the harness
sees, serves the only model endpoint the harness can reach, serves the only tools that reach
past the unit, closes the network, and owns the process. Inside that **fence** the harness may
compact, plan, retry and delegate as it likes; nothing it does can leave, act, spend or be
recorded except through drome. drome then does what no single harness does: runs many of them
as one lineage-tracked graph, fans work out across them, fuses what they return, checks it
outside the producer, and **measures harnesses against each other on drome's own work**. drome
is the harness of harnesses.

## The decision it reopens

The owner settled on 2026-09-17, in [ALTERNATIVE-1](ALTERNATIVE-1.md), that "drome writes its
own agent loop … it does not embed or depend on any of them". ALTERNATIVE-2 made that loop its
subject, and the owner rejected forking Hermes and Pi the same day.

This alternative **reverses the first decision and respects the second.** Forking takes a
harness's code into drome and diverges from it. Driving takes nothing into drome: the harness
stays upstream's, unmodified, pinned to a version, and replaceable by another. drome's code is
the fence, the graph and the record; the loop is rented. If the owner holds the 2026-09-17
decision as final, this alternative is out, and it says so rather than dressing the reversal
up as a detail. *(On 2026-09-18 the owner kept that decision for now and put this alternative
in reserve rather than out.)*

## The disagreement with Alternatives 1, 2 and 3

**1. All three build the part of the harness where drome is weakest.** The Claude Code
reverse-engineering found 98.4% of the codebase to be operational infrastructure — permission
classifiers, compaction, subagent delegation, session storage — and 1.6% the loop itself. See
[Harness failures are misdiagnosed as model failures](/context/problems/harness-not-model.md).
The premise says that infrastructure is where the leverage is. It does not follow that drome
should rebuild it. It follows that whoever builds it best should be used, and that drome's
contribution is the layer none of them have: a graph across runs, lineage across harnesses,
fuse across samples, and enforcement that does not depend on the loop's good behaviour. On
Terminal Bench 2.0 one team moved a coding agent from outside the top 30 to the top 5 by
changing only the harness. drome under Alternatives 1–3 would enter that race with a harness
it has not yet written.

**2. ALTERNATIVE-2 already concedes that the loop is not where the guarantees live.** Its own
inventory, row F, adopts Pi's position that isolation "must come from the OS, a container or a
VM" and that "trust is never isolation" (#177). Its runtime commitments put egress "at the
unit's boundary, because the loop is not a security boundary". If none of drome's guarantees
may rest on the loop, then who wrote the loop matters for **quality, not safety** — and
quality is something drome can measure per task class rather than assume. The guarantees
ALTERNATIVE-2 lists move out of the loop and into the fence; the ones that cannot move are
examined below, under "What it costs".

**3. The premise becomes an experiment only here.** Candidate #18 asks drome to re-check, at
each model release, which harness functions models have absorbed. Under Alternatives 1–3 drome
has one harness, its own, and the premise can only be argued. Under this alternative drome
runs **the same model under several harnesses on the same work**, as a routine matter, with
every call and token counted (#200). The spread between harnesses on a fixed model *is* the
measure of P0. If it is large, the premise holds and drome can say which harness wins where.
If it shrinks release by release, drome sees the premise failing before it has sunk a year
into a loop.

**4. ALTERNATIVE-3's optimiser needs something to choose between.** Its budget is spent on
width, model tier and stopping. Here the optimiser gains its most consequential dimension —
**which harness** — and drome has several real candidates for it on day one rather than one it
built. This is a point of agreement in mechanism and of rivalry in scope: ALTERNATIVE-3 still
has drome build the loop the optimiser schedules.

**5. Mixed inference already implies heterogeneous harnesses.** The owner decided on remote
APIs, local models and LAN inference servers (#40). The harnesses built by model labs are tuned
for their own models *(reasoning; no source measures it)*; the open ones — Pi, DeepSeek
Harness, OpenCode — take any provider. A single drome loop has to be good with every model at
once. A fence around many harnesses lets each model run under the harness that suits it.

## The fence: what drome holds, and where

Five control points, all outside the harness. None requires the harness's cooperation beyond
starting headless and accepting configuration.

| Control point | What drome does | What it keeps true | Precedent in the corpus |
|---|---|---|---|
| **The process** | Starts the harness in an execution unit drome owns, one unit per attempt; kills it; never resumes a harness session across a crash | "There is no lifecycle we do not own"; a stalled derivation is re-derived, never resumed (#15) | [Hermes](/context/hermes.md): every worker is a process the system owns |
| **The workspace** | Mounts exactly the artifacts the node reads, as files; the harness's writes land in a copy; drome takes the diff | A node's context is bounded by what is mounted; outputs are staged, never live | [Hermes](/context/hermes.md): "If it is not visible … the worker cannot see it either" |
| **The model wire** | Serves the only model endpoint the unit can reach — a gateway that forwards to local, LAN or cloud models by policy and labels, and records every request | Every model input is recorded at the wire (#178); placement follows labels (#109); every token counted (#42); the serving configuration is in lineage (#57) | Fugu installs into Codex and Claude Code *as the model*: the endpoint is the harness's seam |
| **The tool surface** | The only tools that reach past the unit are MCP tools drome serves; each is classified `reads`, `sandbox` or `acts`, and `acts` passes drome's gate | Every act is a recorded effect, logged before it runs (#231); authority comes from drome's record (#229) | [DeepSeek Harness](/context/deepseek-harness.md): a withheld tool is removed from the prompt *and* refused at execution (#184) |
| **The network** | Closed, except to the gateway and drome's MCP endpoint | Nothing leaves drome unless the execution intends it — including the harness's own telemetry, update checks and crash reports | Fugu's installer turns off Codex's remote plugins and unbounded retries; [DIFFERENTIATION](DIFFERENTIATION.md) on DeepSeek's adapter |

The harness's built-in tools — shell, file edits, code execution — act only inside the unit,
which is thrown away. Under ALTERNATIVE-1's classes they are `sandbox`, whatever the harness
calls them. They become `acts` only if the fence leaks, which is why the network is a control
point and not a setting.

**Credentials never enter the unit.** The harness is given a token for drome's gateway, scoped
to one node and one budget, never a provider's key. A leaked token spends at most that node's
budget, through a gateway that records it. *(Reasoning: no source describes this.)*

**Labels are computed from the fence, conservatively.** Everything mounted counts as read,
whether or not the harness opened it, so an output carries the labels of the whole workspace.
That over-labels, and it cannot under-label. The gateway enforces placement at the wire: a unit
whose workspace is private cannot reach a remote model, whatever the harness tries, because no
such route exists from that unit. This is ALTERNATIVE-3's "placement is derived" reached from
the other side — by what the unit can physically reach rather than by what the scheduler
chooses. *(Reasoning, extending #233.)*

## What a harness must offer to be admitted

A harness joins drome through a **driver**: the adapter that starts it, configures it and reads
its result. A harness is admitted only if its driver passes all six checks, each a test drome
runs against a pinned version. The shape follows DeepSeek Harness's delegation seam, which
already treats Codex, Claude Code and an editor protocol as interchangeable providers of a
child agent.

1. **Starts headless** from a task statement, in a given directory, with no person present,
   and ends by itself.
2. **Accepts its model endpoint** from configuration, and uses no other.
3. **Accepts its tool set** from configuration — drome's MCP endpoint in, everything that
   reaches outside out — and a tool drome withholds is withheld from execution, not only from
   the prompt (#184). The fence makes this true regardless, but a harness that keeps trying
   withheld tools wastes the budget.
4. **Runs with the network closed** except for the two endpoints above, without failing on its
   own telemetry, update or licence checks.
5. **Reports structurally** — an event stream or a final record with its stop reason — so that
   a completed run, a refusal, a crash and a timeout are distinguishable without reading prose.
6. **Rejects what it cannot do.** A driver declares which node options its harness supports:
   structured output, a turn cap, a model override, subagents on or off. A request for anything
   else is rejected at admission, "never accepted-then-ignored" (#181).

The harness's version is part of the node's serving configuration, recorded in lineage like the
model's (#57). Upgrading a harness is a change to a live dependency, staged and compared on
drome's task classes before it is swapped in (#28). Fugu's installer pins the Codex version it
was tested with and backs up the configuration before switching; drome does the same for every
harness.

**Repository configuration is untrusted.** A workspace may contain the harness's own
instruction files, agent definitions and hooks — hooks run code. The driver loads them only for
projects the owner has marked trusted, and never treats that trust as isolation (#177).

## How a node works under this alternative

The graph, lineage, derivations and effects are unchanged from [DAG.md](DAG.md). What changes
is what an agent node is.

- **An agent node is a harness run.** "What executes" takes the value `harness`, with a name
  and a pinned version, beside `program`. There is no `agent` value meaning drome's own loop.
- **Stage, then commit, is the default.** The harness works on a copy; its whole run is a
  derivation, and the diff is the artifact. A separate program node commits it as the effect.
  ALTERNATIVE-1's first pattern becomes the normal case rather than the preferred one.
- **Live acts go through drome's tools.** Where a task must interleave acts and observations on
  a live target — UC1's device, configured step by step — the only route to the target is a
  drome-served MCP tool, and each call is a gated, recorded effect with its compensation
  (#218). The harness sees a tool; drome sees an effect. The node is never fanned out.
- **What the harness says is a report, not evidence.** Its final message is stored, and its
  claim of success counts for nothing: acceptance observes the diff, the tests, the target
  itself (#190). DeepSeek Harness labels the completion claims in its fresh-agent loop "worker reports,
  not independent evaluation"; drome takes that literally for every harness.
- **Inner delegation stays inside the node.** A harness that spawns its own subagents does so
  inside the fence, on the same budget, visible at the wire. Hermes draws the line: a handoff
  that must "outlive a single API loop and be visible to others" goes on the board; otherwise it
  is a function call. drome is the board. A harness's subagents are its function calls, and are
  not drome tasks (#221 applies to tasks drome creates). A driver may turn inner delegation off
  where the harness allows it.
- **Liveness is judged by progress at the fence.** Model requests at the gateway, tool calls at
  drome's MCP endpoint and writes in the workspace are the heartbeat, as in Hermes's stall
  monitor. drome never needs the harness to report that it is alive.
- **A crash is re-derived, never resumed.** The harness's own resume feature is not used.
  A crashed derivation is a lost sample; a crashed effect agent's acts were all drome's, so
  their intent and settlement are in drome's log, not the harness's.
- **Two transcripts, one authority.** The wire log is drome's record: every model request and
  every act, in drome's format, for every harness alike. The harness's native transcript is
  kept as an artifact for attribution (#74), in whatever format the harness writes.

## Harness as a scheduling dimension

- **Route by measured fit.** For each task class drome keeps the pass rate, cost and time of
  each (harness, model) pair it has run, and routes on that — held to the same bar as any
  router: kept only where it beats always using the best single pair (#111).
- **Quality before diversity.** Attempts are samples from the best pair by default. Different
  harnesses are mixed into one fan-out only where their measured quality is close and their
  errors differ (#135, #136). Harness diversity as a source of complementary errors is a
  hypothesis, not a finding: no source in the corpus measures it.
- **Equal spend.** Harnesses are compared with every model call, tool call and sample counted,
  at the wire, which is the one place drome can count them identically for all (#200, #224).
- **Escalation may cross harnesses.** A capability failure may be re-derived on a stronger
  model, a different harness, or both, chosen from all that remain (#104), within the labels'
  placement.

## Illustration

Not a schema. `impl-a` from [DAG.md](DAG.md)'s example, as a node under this alternative.

```yaml
- name: impl-a
  executor: { harness: claude-code@2.4.1 }      # pinned; one of several admitted drivers
  model: tier-strong                            # served by drome's gateway, never a provider key
  reads: [plan, repo@feature-x]                 # mounted; everything mounted counts as read
  tools: [drome://mcp/search-docs]              # the only tools that reach past the unit
  output: { type: patch, from: workspace-diff, checks: [builds, unit-tests] }
  fanOut:
    width: 3
    across: [claude-code@2.4.1, codex@0.61.0]   # only where measured quality is close
  options: { innerSubagents: off, maxTurns: 80 } # rejected at admission if the driver cannot honour them
  runtime: { unit: per-attempt, egress: [gateway, drome-mcp] }
```

The version numbers are placeholders.

## Against the references

| System | What the sources record | What this alternative adds |
|---|---|---|
| **DeepSeek Harness** | Subagents are a seam; Codex, Claude Code and an editor protocol are providers beside its own children; unsupported options are rejected before start | The seam made primary: drome has no children of its own, only providers, and the seam carries a fence, not just an interface |
| **Fugu** | Installs into Codex or Claude Code as the model; pins the harness version; disables remote plugins and unbounded retries | The same entry point — the model endpoint — used for control rather than routing: every request recorded, placed by label and counted |
| **Hermes** | Owns every worker process; board versus delegation; progress-based liveness; a restarted child's outcome is `unknown` | Kept whole, with foreign harnesses as the workers. The board is drome's graph |
| **Pi** | The loop is not a security boundary; isolation must come from the OS, a container or a VM | Taken to its conclusion: if the loop cannot be trusted, it need not be drome's |
| **TraceLab** | Measured Claude Code and Codex sessions in the field; tool time dominates; approval waits suspected in Codex's tool overhead | The gateway gives drome the same trace for every harness it runs, without instrumenting any of them |
| **MAST** | 44% of multi-agent failures are system design, across seven frameworks | The frameworks become interchangeable parts, and drome's failure profile is kept per (harness, model) pair (#99) |

**The claim, stated so it can be argued with:** no system in the corpus runs several
independent agent harnesses as workers of one graph, under an enforcement boundary none of them
controls, with a single provenance record across all of them. DeepSeek Harness delegates to
other harnesses but trusts them as children; Fugu sits inside them but does not schedule them.

## The ten problems

| Problem | What this alternative does about it |
|---|---|
| Harness, not model | **Turned into a measurement.** Same model, several harnesses, same work, equal spend: the premise is tested continuously rather than defended (#18) |
| Verification bottleneck | Unchanged in kind — checks outside the producer, a harness's report never counted as evidence — and helped by fusing across harnesses where their errors differ |
| Ambiguity ends autonomy | A harness that stops to ask is a blocked node; the question goes through drome's routes. Harnesses that cannot stop to ask headlessly are a driver limitation, declared |
| Retry does not fit | Unchanged: re-derivation, never resumption. Harness choice adds a way to re-derive *differently* |
| Misattributed failure | **Harder.** Inside the fence a failure is opaque; drome sees the wire and the diff, not the reasoning. Contracts at the node boundary carry more of the load |
| Context spent as free | **Weaker.** Compaction and context assembly are the harness's, not drome's. drome controls only what is mounted and what the wire costs |
| Invisible cost | Stronger than a single loop: one gateway counts every token of every harness the same way |
| Ambient authority | The fence. No acting tool, no network, no credential inside the unit |
| Prose guardrails | Guardrails live in the fence and the gate, which the harness cannot read or argue with. A harness's own permission prompts are not relied on |
| No feedback path | Per (harness, model) profiles feed routing; upgrading a harness is a gated change measured on drome's own task classes |

## The seven use cases

- **UC1** — the device is reachable only through drome's MCP tools, so every step of a live
  configuration is a gated effect whichever harness drives it. Fine-tuning the product's model
  is a program node, unchanged.
- **UC2** — research code is written by whichever harness does it best, and the harness is
  itself a variable the research can record. Training stays a program node.
- **UC3** — **improved.** A private workspace can reach only local models, enforced at the
  gateway. The template-writing half may use a frontier harness; the filling half runs an open
  harness against a local model. Which open harness runs well on a local model is a measured
  question, not an assumption.
- **UC4** — under a deadline, drome can use the strongest harness available without waiting
  for its own to mature; the hard cap is enforced at the gateway, which no harness can bypass.
- **UC5** — the language model may only explain (#30), and the gateway records exactly what it
  was shown. Private data stays on local models, as in UC3.
- **UC6** — recurrence and history are drome's graph, unchanged. Web pages are fetched through a
  drome tool and labelled untrusted at entry, never by the harness's own browser.
- **UC7** — **the most direct fit of any alternative.** drome can be built by the harnesses that
  build software well today, under gates they cannot edit, because the gates are outside the
  unit. Whether drome 2.0 outperforms drome 1.0 is measured on the same obligations at equal
  spend, whichever harnesses did the work.

## What it costs

- **The loop is out of reach.** Compaction, context assembly, step structure, tool-call
  ordering and inner retries belong to someone else. A failure inside a harness can be observed
  at the fence and routed around, never fixed. Of ALTERNATIVE-2's inventory, the rows about the
  inside of a node — provenance of model input beyond the wire, repair of an open turn,
  delegation depth — become either wire-level approximations or not drome's at all.
- **Interfaces drome does not control.** Headless modes, configuration keys and output formats
  change with releases. Every driver rots unless it is tested against every pinned version, and
  a harness may drop the property that got it admitted.
- **The fence may not close.** A harness that will not start without its vendor's endpoints —
  licence checks, sign-in, telemetry it will not disable — cannot be admitted without breaking
  the base policy. Which harnesses pass is unknown until the driver tests are run.
- **Terms of use.** Running a closed harness headless, many times in parallel, may be
  restricted by its licence or by the subscription it authenticates with. *(Reasoning: nothing
  in the corpus covers terms of use.)* API-key access through the gateway may be the only
  permitted route, and it may cost more.
- **Coarse labels.** Counting everything mounted as read over-labels outputs; a workspace has
  to be narrow for outputs to stay clean.
- **Cost is less controllable.** drome can cap a node's spend at the gateway but cannot make a
  harness spend it well. Harnesses that re-send context generously are simply more expensive.
- **drome's own harness findings become selection criteria.** It will have no loop to improve, so the harness-level findings
  in `context/` — Pi's settlement, DeepSeek Harness's log rule, Hermes's liveness — become
  criteria for choosing harnesses rather than designs drome implements.

## The falsifiable claim

**If a leading harness cannot be fenced without modifying it, this alternative fails.** The
test, before any of drome is built:

1. Take two closed harnesses and one open one.
2. For each, try to satisfy the six admission checks, in a container whose only network routes
   are a recording model proxy and one MCP endpoint.
3. Record, per harness, which checks pass, which need configuration drome can supply, and which
   cannot be met at all.

If no closed harness passes all six, the fence is a wish and the loop has to be drome's — which
is the owner's decision of 2026-09-17, reached on evidence. If they pass, the second question
is whether they are worth fencing: run the same model under each harness on a small set of
drome's own tasks at equal spend. A small spread means the harness matters less than the
premise says, and the cost of building drome's own loop buys little either way.

## What this alternative leaves open

- **The admission tests themselves**, run against real harnesses. Until then every claim above
  about closed harnesses is reasoning. *Not run, by the owner's decision of 2026-09-24
  ([OPEN.md](/OPEN.md), OQ-13): the chosen direction keeps drome's own loop and does not depend
  on the result. This is the test that reopens this alternative, and once section 1 is built,
  drome's model gateway is the recording proxy it needs.*
- **Which harnesses first.** At least one closed, one open, and one that runs well on a local
  model; which three is an owner's choice.
- **The gateway.** Whether it translates between provider APIs or only forwards; how it handles
  prompt caching it does not control; whether it may alter requests at all, which would change
  the harness it is measuring.
- **Questions from inside a harness.** How a harness that wants to ask a person is made to block
  as a drome node rather than wait at a prompt nobody sees.
- **Stopping a harness mid-run** — a budget reached, a job cancelled — and what state its
  workspace is left in.
- **Programs versus harnesses.** Whether a harness run with no model access at all is a
  program, and whether anything is lost by not having drome's own minimal loop for trivial
  steps.
- **Front door.** Declarations, obligations or both. This alternative does not take a side; it
  changes what a node is, not how a job is submitted.
- **Secrets beyond the gateway.** Credentials the work itself needs — a repository, a device —
  stay outside the unit, behind drome's tools. The general mechanism is still open, as in every
  other alternative.

## Compared with

- **[ALTERNATIVE-1](ALTERNATIVE-1.md)** — a declarative graph engine with drome's own loop. This
  alternative disputes the loop, the one decision there it cannot accept, and keeps the rest of
  what ALTERNATIVE-1 settles — policies, labels, failure classes, blocked tasks, durability —
  with enforcement moved from the loop to the fence.
- **[ALTERNATIVE-2](ALTERNATIVE-2.md)** — drome's own code against an inventory of invariants.
  The sharpest rivalry. ALTERNATIVE-2 holds that the node's guarantees are the expensive part and
  should be built first; this one holds that the guarantees drome's users need can all be kept at
  the node's boundary, and that the inside of the node is exactly the part other teams have spent
  years on. Its inventory survives here as admission criteria for harnesses rather than as code.
- **[ALTERNATIVE-3](ALTERNATIVE-3.md)** — obligations and evidence. Its sealed evaluator and
  receipts need no loop of drome's own and would sit on top of this alternative unchanged; its
  optimiser would gain the harness as a dimension. The rivalry is over what drome builds: this
  alternative builds the fence and the graph and nothing inside the node.

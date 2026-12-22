# Alternative 1 — a declarative graph engine behind an API

**Status: verified by the owner, 2026-09-23.** The owner's alternative, first written up
2026-09-17. Extended 2026-09-18 after a review against the problems in `context/`, the use cases and the
candidates: sections from "Node kinds and output contracts" onwards were proposed then, one at
a time, and each says which of its parts the owner has decided. The idea is the
owner's; the writing is claude-opus-5's.

**Chosen as the spine, 2026-09-18.** The owner chose a consolidation of Alternatives 1, 2 and
3, with this one as its spine: ALTERNATIVE-3's sealed acceptance contract, receipt and budget
spending are added, and ALTERNATIVE-2 sets the order of specification and build. ALTERNATIVE-4
is kept in reserve. See [INTENT.md](INTENT.md), "The chosen direction". The sections below are
unchanged by that choice unless marked. The Kubernetes analogy comes from the owner, not from the corpus: nothing in `raw/`
covers Kubernetes, so the comparison below is reasoning, not evidence.

## In one paragraph

In this alternative, drome is an **engine that runs graphs**, not a harness that a person works
in. A graph is **declared**, as Kubernetes resources are declared in YAML. It is submitted
through an API and can be revised and submitted again. drome validates the declaration, helps
to write and optimise it, runs it, and records lineage. The main client is expected to be a
**scheduling agent** — Claude, for instance, inside its own harness — that uses drome as an MCP
tool. That puts drome closer to Spark, the design [Execution model](/context/execution-model.md)
started from, than to Claude Code or OpenCode.

## What drome will do, under this alternative

1. **The graph is declared, not coded into a harness.** A declaration states the *desired*
   graph: its nodes, its edges, and the policies attached to them. Everything that happens
   when it runs is recorded separately, as lineage.
2. **Declarations can be revised and applied again.** Applying a changed declaration to a job
   that is running is a normal operation, not a restart. drome works out what changed and
   acts on the difference.
3. **One API, three clients.** Every client goes through the same API and the declaration is
   the shared format:
   - an **MCP server**, the primary surface, for agents
   - a **command-line client** for Ubuntu and Windows
   - a **Python client library** that builds the same objects in code
4. **Declarations can express what the references do.** A declaration is rich enough to state
   the choices the corpus describes, per node or per task class. For example:
   - fan-out width and fuse mode (candidates #2, #4, #122)
   - a fuse cascade of deterministic filters before a judge (#8, #30)
   - model or cost tier per node, and escalation (#3, #82, #104)
   - which earlier outputs each node may read, as in Conductor's access lists (#63, #85)
   - token, cost and latency budgets, and caps on depth and width (#81, #95)
   - whether a node is a derivation or an effect, and the effect's compensating action
     (#218)
   - policies for blocked and stale work (#20, #41)
5. **drome helps build the graph and optimise it.** Its job is not only to execute:
   - It validates a declaration before anything is dispatched (#11, #90).
   - It estimates what a declaration will cost and how long it will take.
   - It offers templates drawn from plans that have succeeded before (#89, #91).
   - It proposes changes based on measured history, such as width, caps and model choice
     (#76, #122).
6. **drome is not a user-interface harness.** It does not hold a conversation with a person.
   The scheduling agent can have its own harness, its own context and its own user. drome
   gives that agent a place to put work that has to outlive the agent's own loop, run in
   parallel, and be traced afterwards.
7. **Every node runs in drome's runtime.** See "Where a node runs" below.
8. **Policies bound what any declaration may do.** See "Policies" below.
9. **Every node has a kind and an output contract.** See "Node kinds and output contracts"
   below.
10. **A failure has a class, and each class has its own recovery.** See "Failure classes and
    recovery" below.
11. **Data carries labels that follow it through lineage and bind where it may go.** See
    "Data labels" below.
12. **A task that cannot proceed asks, and a person is reached even when no agent is
    watching.** See "Blocked tasks, questions and approvals" below.
13. **drome survives its own crashes.** An append-only log is the authority, and recovery
    repairs rather than replays. See "Durability" below.
14. **Jobs are built from reusable declared objects.** Roles, skills, tools, models, checks,
    templates and datasets are declared once and referenced by version. See "Kinds of
    declaration" below.
15. **Work can recur, on a clock or on an event.** See "Schedules and triggers" below.
16. **Every task has its own identity, and no model ever sees a secret.** See "Identity and
    secrets" below.
17. **Every task is accounted for as it runs, and status reaches the scheduling agent
    compactly.** See "Cost, reports and status" below.
18. **The declaration sets what and within which bounds; drome decides how, and records why.**
    See "What drome decides at run time" below.
19. **The graph grows only where the declaration allows it, and every new node passes the
    same checks as a declared one.** See "Growth and change in a running job" below.
20. **A node's context is assembled by drome within a budget, never accumulated.** See
    "Context as a budget" below.
21. **What drome observes is kept, and flows back into the harness under gates; the premise
    is measured, not assumed.** See "What drome keeps, and how it improves" below.
22. **Every guardrail is enforced outside the model's channel; none is a sentence in a
    prompt.** See "Guardrails are structural" below.
23. **Work is divided into projects, and nothing crosses between them except through a
    declared, gated export.** See "Projects and boundaries" below.

## Policies

Decided by the owner, 2026-09-17: **drome has policies that no declaration can break, and
the policies are declared too.** They work much like Kubernetes admission control,
`ResourceQuota`, `LimitRange` and `NetworkPolicy`, which a cluster administrator sets and a
workload manifest cannot override.

- **A base policy that cannot be configured.** Decided by the owner, 2026-09-17: underneath
  every configurable policy is a fixed base policy. It is what makes drome trustworthy, and
  no policy or declaration can relax it. Its rules so far:
  - **Nothing leaves drome unless the execution intends it.** The only data that goes out is
    what a running task sends as part of its work: a model call, a tool call, or an effect.
    Each of those is declared or produced by the job, allowed by policy, and recorded in
    lineage. drome sends no telemetry, uploads no logs and sends no identifiers of its own,
    neither by default nor as an option (#189).
  - **Labels are never lost.** Decided by the owner, 2026-09-18. Labels propagate along
    lineage to everything derived from labelled data. No node can remove a label; only a
    declared, gated declassification step can lower one. Data that arrives unlabelled gets the
    most restrictive labels. See "Data labels" below.
  - **Nothing crosses between projects undeclared.** Decided by the owner, 2026-09-18. A node
    in one project cannot read another project's outputs, datasets or logs. Anything shared
    crosses only through a declared, gated export, under the rules for labels. See "Projects
    and boundaries" below.

  The layers are ordered: the base policy bounds the owner's policies, and the owner's
  policies bound every job declaration.
- **Two kinds of declaration.** A job declaration says what to run. A policy declaration
  says what any job may do. They are written by different parties: jobs by the scheduling
  agent or a person, policies by the owner.
- **Checked at admission.** A declaration that breaks a policy is rejected before anything
  runs, with the reason. It is never accepted and quietly adjusted (#181).
- **Enforced at run time as well.** Some limits can only be enforced while a job runs,
  because a declaration cannot show what a node will actually do. Examples are egress,
  spend against a hard cap (#82), and content that must not leave the trust boundary (#109).
- **What policies can cover.** The floor for isolation and egress, budget caps, which models
  and servers may receive which content, which effects need approval, and routing policy
  stated by the owner (#119).
- **Policies are live configuration.** A change to a policy is staged, validated and swapped
  in atomically (#28), and is recorded in the tamper-evident log of who changed what (#231).
  Declaring or changing a policy is a permission the scheduling agent does not have.
- **Running jobs and policy changes.** Decided by the owner, 2026-09-17: a policy itself says
  how a change reaches jobs that are already running. There are two modes:
  - **follow:** tasks that start after the change run under the new policy.
  - **pinned:** the job keeps the policies that were in force when it was created, for all
    of its tasks.

  Either way, a task that is already running is not changed underneath. Lineage records
  which policy version each task ran under, so every outcome can be traced to the rules it
  ran under.

## Where a node runs

A node runs **in drome's runtime**. That does not mean all of its work happens on drome's
server. The runtime is the part that **makes the calls and saves the data**:

- **Execution units.** The runtime is made of Linux containers, or something similar. Each
  one hosts the node's harness: drome's own agent loop, its tool dispatch and its context.
- **Model calls go wherever the model is.** Answers may come from a model on drome's own
  host, from an inference server on the local network, or from a model in the cloud. This
  is the mixed inference the owner has already decided on (#40).
- **Tool calls go wherever the tool is.** A node may use a tool on another machine, reached
  over MCP or another protocol.
- **Outputs are saved by the runtime, not handed back.** They land in drome's store and
  travel onward as references (#26). The runtime also writes the lineage record for every
  call: which model, which serving configuration, which tool (#57, #213).

Because the runtime owns the process, drome owns the node's lifecycle, as Hermes requires.
The scheduling agent's harness only ever declares, observes and revises.

## Node kinds and output contracts

**Proposed 2026-09-18, for the owner's review.** It builds on
[Blocked tasks and attribution](/context/blocked-and-attribution.md), "Output contracts
localise failures", and answers part of that concept's "Open: what an output contract is".

### Node kinds

Not every node is an agent task. The use cases are full of steps with no model in them:
normalising prices (UC6), replaying fires in a simulator (UC4), fitting a pharmacokinetic
model (UC5) and fine-tuning (UC1, UC2). A node is described along four independent axes, each
declared:

| Axis | Values | What it decides |
|---|---|---|
| **What executes** | `agent` — a model inside drome's agent loop; `program` — code with no model: a script, a tool, a simulator, a training run | Which harness the runtime starts |
| **What it may touch** | `derivation` — writes only to drome's store; `effect` — acts on the world | Whether it may run more than once or speculatively ([Derivation and effect tasks](/context/derivation-and-effect-tasks.md)) |
| **Whether it repeats** | `deterministic` — same inputs and same version give the same output; `sampled` — they do not | Whether a stored output may be reused or recomputed, or is one sample among many |
| **Role in the graph** | `work`; `check` — judges another node's output and emits a verdict with its evidence; `fuse` — takes several candidates and emits one, with its reason | Which fixed contract the node must meet |

Agent nodes are always sampled. A program node is deterministic only if it reads nothing
outside its declared inputs. A declaration that marks a node deterministic while giving it
network access is rejected. drome can spot-check the claim by running the node twice. Only
deterministic outputs are reused as if they were answers, following SpecBox's rule. For a
sampled node, a stored output stays one sample (#27).

Heavy programs such as training need their resources declared through the runtime options:
GPUs, long run time, checkpoints. That is a runtime property, not a separate kind.

### Tools that act

Agent nodes call tools, over MCP or otherwise, and some tools act on the world. So the line
between derivation and effect is drawn at each tool call, not only at each node.
[Derivation and effect tasks](/context/derivation-and-effect-tasks.md) asks the same question
of a task: may it have been run more than once? Agreed with the owner, 2026-09-18:

- **drome classifies every tool.** A tool's server does not decide its class.
  - `reads` — no effect on the world.
  - `sandbox` — acts only inside the node's own execution unit, which is thrown away
    afterwards. Running code in its own container is the usual case.
  - `acts` — changes something outside: sends, writes, configures, deploys.

  MCP servers can annotate their tools as read-only, destructive or idempotent. Those
  annotations are hints from a server drome may not trust, so the class is drome policy. A
  tool with no class counts as `acts`.
- **A node's kind follows from its tools.** Its `touches` is the stricter of what is declared
  and what its tools imply. This settles that concept's open question of how a task's kind is
  established. A derivation — including every attempt of a fan-out — is never given an
  `acts` tool. The tool is withheld from both its prompt and its execution (#184).
- **An agent that needs to act uses one of three patterns, in this order of preference:**
  1. **Stage, then commit.** The acting tools point at a staged target: a branch, an
     emulator, a dry-run mode, a copy. The agent's whole loop is then a derivation, and one
     program step commits the result as the effect. Code on a branch followed by opening a
     pull request is this pattern, and so is UC1 with an emulator.
  2. **Propose, then act.** A call to an `acts` tool is not executed. It is recorded as a
     proposed action, and a program effect node carries it out after the gate. If the agent
     needs the result, a new agent node reads it; the loop is unrolled (#84). This suits a
     few weighty actions.
  3. **A gated effect agent.** The agent sometimes has to interleave actions and observations
     on a live target, for example configuring a device step by step where each step
     depends on the device's answer. The node is then an effect with an agent inside:
     - It is never fanned out or run speculatively.
     - Every acting call passes drome's gate in the runtime as its own recorded effect. It is
       logged before it runs, and recorded tamper-evidently (#231).
     - Each call is approved as policy says: one at a time, or pre-approved within declared
       limits on tool, target and number of calls.
     - Each call carries its compensation (#218).
     - After a crash, a call that never reported is closed with an error, never run again,
       as DeepSeek Harness and Pi do. The node's outcome stays `unknown` until it is
       established, as in Hermes.
- **The rule.** Every act passes through drome's gate as its own recorded effect, whether a
  program or an agent makes it. Preparation may be speculative; the act never is (#24).
  "Only programs act" is the strictest setting a policy can choose, not the only design.

### Output contracts

Every node declares what it emits, and drome checks it **at the producer's boundary**, before
anything else can read it:

- **What a contract states.** It can include any of the following:
  - the output's type or schema
  - invariants: cheap properties that can be checked
  - executable checks, for outputs such as code (#125)

  A contract may be as weak as a schema or as strong as a test suite, and its strength is
  declared.
- **Edges are typed.** A node's declared inputs must match the contracts of the nodes it
  reads. A declaration whose edges do not match is rejected at admission, before anything
  runs (#11, #90). Messages between running tasks are checked against the contract of the
  edge they cross (#227).
- **Checked by something other than the producer.** Validation runs outside the producing
  node, in a checker with a small context of its own (#220). A producer cannot mark its own
  output valid.
- **A violation is the producer's failure.** The output is never published. Consumers only
  ever see outputs that met their contract, so attributing the failure needs no reading of
  traces. What happens next — retry, escalate or block — is set by its failure class; see "Failure
  classes and recovery".
- **No silent repair.** A node that receives input which met its contract but still looks
  wrong does not fix it on its own initiative. It blocks and names the producer, and the
  producer is re-derived with the complaint as evidence. Repairing upstream output is a
  declared node, never model initiative. See
  [Failure lands on the wrong node](/context/problems/misattributed-failure.md).
- **Check and fuse nodes are contracts too.** A fuse's deterministic filters are its
  candidates' contracts and checks, run before any judge (#8, #30). A check node's own
  output — a verdict with evidence — has a fixed contract, and checks are themselves tested
  for false positives before they are trusted (#199).
- **Coverage is reported.** drome reports for each job how much of its graph is covered by
  contracts, and how strong they are, so an unchecked edge is visible rather than assumed.

## Failure classes and recovery

**Proposed 2026-09-18, for the owner's review.** It builds on the error taxonomy in
[Blocked tasks and attribution](/context/blocked-and-attribution.md) and answers that
concept's "Open: who classifies a failure". It addresses
[Retry does not fit non-deterministic work](/context/problems/identical-retry.md).

"Failed" is not one thing, and the classes call for opposite responses. Retrying a capability
failure identically pays again for a known result. Escalating an underspecified task does not
supply what the task leaves out, so it pays a higher price for the same gap; whether it is
worse than blocking is open in
[Retry does not fit non-deterministic work](/context/problems/identical-retry.md). Retrying a
policy denial is an attempt to route around a guardrail.

### The classes

The first four come from the context taxonomy. The next three are the failures that node
contracts, budgets and loop detection make visible.

| Class | What it means | Default response |
|---|---|---|
| **transient** | Infrastructure: a timeout, a rate limit, a dropped connection | Retry the same configuration, with backoff, a bounded number of times |
| **capability** | The model was not good enough for the task | Escalate: re-derive on a stronger model, chosen from all that remain, not only the next in a chain (#104) |
| **underspecified** | The task cannot be done as stated | Block. Resolve by the system first, and by a person only if unresolved; see "Blocked tasks, questions and approvals" |
| **policy** | A gate denied the action | Fail closed. Never retried, never escalated with more authority |
| **upstream** | The input is unusable although it met its contract | Block, and name the producer, which is re-derived with the complaint as evidence (see "Node kinds and output contracts") |
| **budget** | The node or job reached its cap | Block. The circuit breaker turns unbounded spend into a bounded wait |
| **loop** | The node repeats a step with the same inputs, detected structurally (#100) | Block |

Two things sit outside the classes:

- **Stalled** — the worker is gone. A stalled derivation is discarded and run again. A stalled
  effect's outcome is **unknown**. It is established by observing the target itself (#190)
  before anything else happens.
- **Contract violation** — evidence, not a class. The producer's output is withheld, and the
  violation is classified like any other failure: a malformed answer from a weak model is
  usually capability, and a timeout mid-output is transient.

### Who classifies

The classification comes from three sources, in order, and **the strictest answer wins**:

1. **Structural facts**, known without judgment: the gate that fired, the error type, the
   contract that failed, the budget counter, the loop detector.
2. **The task's own typed reason**, as Hermes's workers give one when they stop.
3. **A classifier** for whatever remains: an annotator calibrated on human labels (#99).
   MAST's annotator agreed with experts at κ = 0.77.

Strictness runs policy, then budget and loop, then underspecified and upstream, then
capability, then transient. So a task cannot talk its way into a retry: a self-declared
"transient" never overrides a structural "policy".

### Recovery is declared

- **Per node or per task class, within policy.** A declaration states the recovery for each
  class: how many retries, which models escalation may use, where a block goes, when it
  expires. The owner's policy supplies defaults and limits, and a declaration may only
  tighten them.
- **A retry is never identical.** It is a new sample. It starts fresh, or from a checkpoint
  before the failed attempt's early steps, never inside the failed attempt (#15). Whether it
  sees the earlier attempt's failure is declared. Seeing the failure avoids repeating a failed
  path, as Hermes's retries do. Not seeing it avoids inheriting a wrong direction.
- **Escalation stays within the trust boundary.** The models escalation may choose from are
  filtered by policy and by the data's labels first (#109). In UC3, escalation from a local
  model ends at a person, never at a cloud model.
- **Everything is bounded.** Retries and escalations spend from the node's budget. Escalation
  depth is capped. A task that blocks repeatedly goes to a person. A resolver differs from the
  task it resolves in context or authority; otherwise it is the same agent failing the same
  way at greater cost.
- **Every failure is recorded with its class.** Lineage keeps the class, who assigned it and
  the evidence. The failure profile per task class and model (#99) feeds routing and
  improvement; see "What drome keeps, and how it improves".

## Data labels

**Proposed 2026-09-18, for the owner's review. Its core is decided and belongs to the base
policy:** labels propagate, no node removes one, and unlabelled data gets the most restrictive
labels. UC3 and UC5 depend on it entirely, and UC1,
UC2 and UC4 need it for held-out data. It rests on [Security](/context/security.md). The
technique — labels that propagate from inputs to outputs, known as information-flow control or
taint tracking — is older than the corpus and not covered by it, so its use here is reasoning,
not evidence.

### Why labels, and not filters

AgentLeak measured where sensitive data escapes a multi-agent system:

- **Most leaks are internal.** Messages between agents leaked in 68.8% of runs and shared
  memory in 46.7%. Output-only audits missed 41.7% of violations.
- **Leaks are paraphrases.** 82% of detected leaks were semantic rather than literal, so
  pattern matching alone found only 8%.
- **Instructions do not protect.** A privacy instruction in the prompt was 6% effective on
  internal channels.

A filter that reads content to decide whether it is private will miss most of what matters.
drome instead tracks **where content came from**, whatever words it ends up in.

### What labels are

Everything drome stores carries labels: inputs, outputs, messages between tasks, tool results,
cache entries, logs and lineage records. There are three dimensions:

| Dimension | Example values | What it protects |
|---|---|---|
| **Confidentiality** | `public`, `internal`, `private`; a private label names its principal, such as a customer or a patient dataset | Where content may go |
| **Use** | `evaluation-only` for held-out data; others the owner defines | What content may be used for |
| **Integrity** | `trusted`, `untrusted` — web pages, outside agents, unvetted models (#233) | What content may steer |

### How labels move

- **An output inherits the labels of everything its node read.** That covers its declared
  inputs, its tool results, the documents it retrieved and the cached context it used. The
  output takes the most restrictive confidentiality, every use restriction, and `untrusted` if
  anything it read was untrusted. drome computes this from lineage. A node cannot remove a
  label, and the model inside it is never asked whether its output is still private.
- **A request is an output too.** In UC3, a template request written by an agent that has
  read a customer file is private, even if it names no one.
- **Reading less keeps outputs cleaner.** A node's context is where labels mix, so reading by
  reference and reading only what the task needs (#72, #85) keep outputs from inheriting labels
  they do not need.

### What labels bind

The owner's policy maps labels to what is allowed:

- **Placement.** Which models and servers may receive the content: local, LAN, or a named
  cloud provider (#40, #109). A private input keeps a node off remote models, whatever the
  declaration says.
- **Channels.** Which tools, destinations, caches and logs may carry it (#226). Caches are
  partitioned by principal, so one customer's context never warms another's request (#55).
- **Use.** An `evaluation-only` item may be read only by check nodes. Nothing derived from it
  may reach a training dataset, a fine-tune, or the examples a prompt is built from.
- **Steering.** Untrusted content can never change a declaration or a policy, and it cannot
  authorise an effect. An effect whose inputs are untrusted needs whatever approval policy sets
  for that case.

The binding is checked twice. At admission it is checked against the labels of the declared
inputs. At run time it is checked on every outbound call, because what a node will actually
read is only known as it runs.

### How labels are set and lowered

- **On the way in, by declaration.** Data entering drome is labelled by the declared source it
  arrives through, such as "files in this location are private to customer 4711". Unlabelled
  input gets the most restrictive labels. A classifier may propose a stricter label but
  never a looser one.
- **Lowered only by declassification.** A label is lowered only by a declared declassification
  step: an effect-like node, gated and recorded in lineage. It is either approved by a person
  or is a deterministic transform the policy names, such as aggregation above a stated
  threshold. A local model's redaction of a private document is still private until such a step
  releases it.
- **Across tasks and turns.** Because labels follow lineage, drome can compute everything
  released that was derived from one principal's data. Disclosure policies are judged over that
  combined release, not one request at a time (#232).

### Lineage is labelled too

The lineage record of a private task is itself private and stays where the policy puts it. To
let a principal's data be erased without rewriting the append-only record (#179, #231), private
payloads are held by reference. Lineage keeps the reference and a digest, and the payload can
be deleted.

## Blocked tasks, questions and approvals

**Proposed 2026-09-18, for the owner's review.** It builds on
[Blocked tasks and attribution](/context/blocked-and-attribution.md) and addresses
[Autonomy dies at the first ambiguity](/context/problems/ambiguity-ends-autonomy.md). Under
this alternative there is a new difficulty: the scheduling agent may not be there. On a Monday
morning in UC6, nobody declared anything and nobody is watching.

### Blocked is a state, and a block is a question

A task that cannot proceed **blocks**. It stops, keeps a checkpoint it can be resumed from,
and releases its slot, and independent branches keep running. A block is triggered by an
underspecified task, a repeated failure, or a loss of trust — the three triggers the context
concept unifies — and by the budget, loop and upstream classes of "Failure classes and recovery".

Every block creates a **question**: a record held by drome, like a durable workflow's
wait-for-signal. It states:

- what is needed, and why the task cannot go on without it
- the options, where there are any, and the evidence behind each
- what is held up: the subgraph waiting on the answer
- who may answer it, and by when
- what happens if nobody answers

A question carries the labels of what it was derived from (see "Data labels"). A question about a private
customer file can only be shown to people and resolvers the policy allows to see that
customer's data.

### Approval is the same record

An effect's gate is a question whose content is "may this happen?". It follows the high-stakes
pattern from Day 4, recorded in
[Derivation and effect tasks](/context/derivation-and-effect-tasks.md):

- **A plain-language summary of exactly what will happen.** Because the act is staged or
  proposed (see "Node kinds and output contracts"), the summary shows the actual diff, message or configuration, not the
  agent's description of it.
- **A deliberate confirmation**, not a reflexive approve button.
- **Bound to what was shown.** The approval is tied to a digest of the proposed action. If the
  action changes, the approval no longer applies.
- **Fails closed.** No answer by the deadline means denied (#187).

### Who answers, in order

Each question follows a declared route. The owner's policy sets its defaults and limits.

1. **A resolver task.** The system tries first: re-reading the sources, consulting the planner,
   running a check. A resolver must differ from the blocked task in context or authority, and
   its depth is bounded.
2. **The scheduling agent**, if one is present. It may answer, or revise the declaration.
3. **A person**, named by role.
4. **The expiry action**, if nobody answers: fail the node, take a declared default, or cancel
   the subgraph. Nothing stays blocked forever.

**What always reaches a person is decided by policy, not by a model.** A declared risk class —
deleting data, spending above a threshold, sending to an outside party — goes to a person
whatever any model thinks, with a semantic layer beneath for the ambiguous remainder. The
scheduling agent is not a person. It may be Claude in someone's harness, and it cannot answer a
question that policy reserves for a person. Every answer records who gave it: a resolver, an
agent or an authenticated person.

**Derivations are not gated by a person.** Gating derivations rebuilds approval fatigue while
seeming careful. People are asked about effects and genuine ambiguity, and nothing else.

### Reaching a person when no agent is watching

- **Questions wait in drome**, readable and answerable through the same API as everything
  else: the CLI, the MCP server and the Python library.
- **Notifications go through declared channels**, such as email or a chat service. A
  notification is an outbound effect, so it passes the base policy and the labels: if the
  question's content may not travel on that channel, the notification says only that a
  question is waiting, and where.
- **Answers come only through drome's authenticated surface.** A reply to a notification
  email is not an answer. Authority comes from drome's own record of who is answering (#229),
  never from what a message claims about its sender.

### What waiting costs, and what it measures

- **Bounded waiting.** A blocked task keeps its cached context for a window set by the cost
  of storing it against the cost of re-reading it. Beyond that window it resumes from a compact
  checkpoint (#41). In TraceLab's trace, cache misses appeared once a pause passed five
  minutes.
- **The measure.** Following the problem it answers: interrupts per unit of completed work
  should fall, and the interrupts that remain should be ones a person agrees were worth
  making. drome records each answer, how long it took, and whether the person marked the
  question as worth asking.

## Durability

**Proposed 2026-09-18, for the owner's review.** It draws on
[DeepSeek Harness](/context/deepseek-harness.md), "The log is the source of truth" and
"Crashes: repair, not replay", and on [Pi](/context/pi.md), "Intent, effect, settlement" and
"A specification tested race by race". Under this alternative drome is an engine that runs
unattended, sometimes for days, with recurring jobs and questions waiting on people. It must
therefore say what happens when drome itself stops: a crash, a reboot, a power cut.

### The log is the authority

- **One append-only log of typed events per job.** It records declarations applied, admission
  decisions, node state changes, every model request and tool call, questions and answers,
  and the policy version in force. Lineage and each node's current state are derived from the
  log, and can be rebuilt from it.
- **Everything a model saw can be rebuilt.** Anything that reaches a model request must be
  reconstructable from the log; a new kind of model input needs a new kind of event, and a
  runtime check asserts it (#178).
- **Payloads by reference.** The log holds references and digests. The payloads sit in the
  store, where labels can govern them and a principal's data can be erased (see "Data labels").
- **Never rewritten.** A format change publishes a successor beside the unchanged original
  (#179).
- **Admission is durable.** When drome acknowledges a declaration, the declaration has been
  recorded. A job that drome has accepted but that no process is currently driving — because
  drome is down — resumes when drome returns. An acknowledgement over MCP means exactly that.
- **One writer per job.** Only the owner of a job's write handle may append to its log, and a
  second writer is refused. That rules out two drome processes splitting one job's history
  between them.

### Where logs live

Agreed with the owner, 2026-09-18. drome may use several servers and tools, so there are two
kinds of log, kept in different places:

- **The job log is central.** Admission, state changes, intents, settlements, questions and
  answers are small, and recovery depends on them. They live on drome's server, with one
  writer per job, and are replicated so that the central log is not a single point of loss.
- **Execution detail is local, and catalogued centrally.** Model streams, transcripts and tool
  output are large. They are written on the host that ran the node. For each one, the central
  log keeps a catalog entry: an opaque reference, a digest and its labels. So drome knows that
  every detail log exists, can fetch it on demand, and can prove it has not been altered. If a
  host is lost, the catalog shows exactly which detail is missing, and lineage stays intact at
  the level of references.
- **Local storage is also placement.** Labels govern logs too. In UC3 and UC5, the detail logs
  of private tasks stay on the firm's or the hospital's own host. The catalog entry reveals
  nothing, because the reference is opaque.
- **A call settles only when both exist.** A call settles only when its detail is written
  locally and its digest is recorded centrally, so the catalog never points at something that
  was never saved.
- **When the central log is unreachable, effects stop.** Derivations may continue and buffer
  their records locally. An effect needs its intent committed centrally before it acts, so
  effects fail closed until the central log is back.
- **Remote models and tools keep their own logs.** drome cannot hold them. What it holds is
  its own record of exactly what it sent and received. That record is what makes "nothing
  leaves unless the execution intends it" auditable.

### Every call sits between two commits

As in Pi, every model request and every tool call has an **intent**, recorded before it
starts, and a **settlement**, recorded with its complete output. A crash can land in three
places:

| Crash lands | What recovery finds | What it does |
|---|---|---|
| Before the intent | The previous state | Runs the step as if nothing happened |
| After the intent, before settlement | A call with an unknown outcome | Resolves it by the tool's class, below |
| After settlement | The output and the next state | Continues; never settles again |

A call whose outcome is unknown is resolved by the class drome gave the tool (see "Node kinds and output contracts"):

- **`reads` and `sandbox`** may run again. Nothing outside was touched, and the sandbox is
  thrown away.
- **`acts` never runs again.** It is closed with an error saying the outcome is unknown, and
  its node's outcome is established by observing the target itself (#190). Where the target
  cannot be observed, the node blocks with a question.

### Recovery repairs; it does not replay

- **Interrupted runs are closed explicitly.** The process that resumes a job appends error
  results for calls that never reported, closes the open step and marks the run interrupted
  (#180). Then the failure classes apply (see "Failure classes and recovery"): an interrupted derivation is stalled and is
  run again as a new sample; an interrupted effect waits until its outcome is known.
- **Nothing half-published.** A node's output becomes readable only when it has been
  settled and has met its contract, in one commit. A dead execution unit cannot leave a partial
  output behind for others to read.
- **Timers are durable.** Schedules, question deadlines and expiry actions survive a restart.
  A deadline that passed while drome was down is handled by its declared policy: an approval
  that expired during the outage is denied, like any other.
- **Stopping is a durable fact.** Cancelling a job commits a flag. It is checked before each
  dispatch and immediately before each effect, in the same step that starts it. Cancellation
  prevents new work but cannot undo work already admitted.
- **Shutting down is a controlled crash.** There is one recovery path, and every restart
  exercises it.

### What drome promises about effects

The log alone cannot make an external effect happen exactly once; Pi states that as an
explicit non-goal. drome promises this much: **an effect is attempted at most once by drome,
never silently repeated, and an unknown outcome is always surfaced.** Where the target accepts
an idempotency key, drome sends the call's id as that key, so that a message delivered twice is
harmless.

### How it is tested

Every race in the runtime is listed with its possible orderings and tested in each. Recovery is
tested by stopping at each crash point, restarting, and comparing the result with an
uninterrupted run; running recovery twice from the same point is not enough (#175). A guard
counts only after it has been seen to fail on the regression it guards against (#192).

## Kinds of declaration

**Proposed 2026-09-18, for the owner's review.** So far there are two kinds, Job and Policy.
A declaration that has to spell out every agent, tool and model inline is a one-off script.
What makes Kubernetes usable is a small set of kinds, each declared once and referenced by
name. Several sections above already need such objects: tool classes and checks (see "Node
kinds and output contracts"), labelled sources (see "Data labels") and the pool of models that
escalation chooses from (see "Failure classes and recovery").

### The kinds

| Kind | What it declares | Written by | Serves |
|---|---|---|---|
| **Job** | One graph to run | The scheduling agent or a person | Everything |
| **Policy** | What any job may do | The owner | Everything |
| **Role** | A reusable agent: its description, instructions and skills, allowed tools, default model tier, output contract and runtime options | The owner; proposed by others | The registry the planner chooses from by description (#88); UC1's skills |
| **Tool** | A tool drome may call: where it is (an MCP server, a program), its class (`reads`, `sandbox`, `acts`), its credentials, whether it accepts idempotency keys, and its compensation | The owner | Tool classes (see "Node kinds and output contracts"); credentials (see "Identity and secrets") |
| **Secret** | A credential, referenced by name from tools. Its value is write-only: never returned through the API, and never shown to a model | The owner only | See "Identity and secrets" |
| **Model** | A model drome may use: where it runs (local, LAN, a named cloud provider), its serving configuration, cost and context limit, and its measured profile | The owner | Mixed inference (#40); probing new models (#113); UC3 and UC5's local pools |
| **Check** | A reusable check, executable or judge, with its measured false-positive rate and the number of candidates it was validated for | The owner; proposed by others | Contracts and fuses (#8, #124, #199); UC7's fixed evaluator |
| **Template** | A job with parameters, for one class of task | Proposed from plans that succeeded; adopted by the owner | Warm starts (#89, #91) |
| **Skill** | A packaged procedure — instructions, with scripts or resources — that a role loads when the task needs it, such as backup and restore | The owner; proposed by others, or produced by a job through a declared effect | Roles, which list the skills they may load; UC1, which ships skills as a deliverable |
| **Dataset** | A durable, versioned collection that outlives any job: a source with the labels it arrives with, a training set, a held-out set, an append-only history | The owner, or a job through a declared effect | Labels on the way in (see "Data labels"); UC1, UC2 and UC5's data; UC6's price history |

Recurring jobs add the kind Schedule (see "Schedules and triggers"), and boundaries add the
kind Project (see "Projects and boundaries").

**Skills are a kind of their own.** Decided by the owner, 2026-09-18. A skill is versioned and
labelled like any object: a skill derived from private data carries its labels. Its scripts
run only through tools and their classes, never around them.

**The owner may define custom kinds.** Decided by the owner, 2026-09-18, as Kubernetes allows
with custom resource definitions. A custom kind declares its schema, which drome validates, and
its permissions. It inherits every rule of the base policy. It cannot open a new way for data
to leave drome: anything outbound still goes through tools, and their classes and labels.

drome itself writes objects that no one declares: attempts, questions and answers, lineage
records. They are read-only status, like Kubernetes events.

### What every kind shares

- **Declared and observed.** Every object has what was declared (`spec`) and what drome
  observed (`status`). A model's `status` holds its measured profile; a check's holds its
  measured false-positive rate.
- **Versioned, never edited in place.** Changing a role, tool, model or check publishes a new
  version. A job refers to the versions it uses, and lineage records them (#19, #57). A result
  can therefore always be traced to the exact role, tool, model and check that produced it.
- **Changed like live configuration.** A shared object is changed by staging, validating and
  swapping atomically, as policies are (#28). A new version of a role or check is adopted only
  if it beats the incumbent on the same cases (#29).
- **Permissions per kind.** Policy states who may write each kind, as Kubernetes does with
  role-based access control. By default, the scheduling agent may write jobs and propose roles,
  checks and templates, and only the owner may adopt them or write policies, tools and models.
  That is what stops a job from editing its own evaluator (UC7, #206).

### An example

The sketch is illustrative and **not a schema**.

```yaml
kind: Tool
metadata: { name: product-config, version: 3 }
spec:
  endpoint: mcp://rig-01.lan/config
  class: acts
  idempotencyKey: supported
  compensation: product-config-restore
---
kind: Role
metadata: { name: implementer, version: 7 }
spec:
  description: Writes a patch that satisfies a plan step
  tools: [repo-read, run-tests]          # reads and sandbox only
  model: tier-cheap
  output: { type: patch, checks: [builds, unit-tests] }
---
kind: Job
spec:
  nodes:
    - name: impl-a
      role: implementer@7
      reads: [plan]
```

## Schedules and triggers

**Proposed 2026-09-18, for the owner's review.** UC6 needs it: a price survey every Monday,
with nobody watching. UC7 needs periodic re-evaluation, and harness evolution is to be
triggered both periodically and when a monitored metric degrades against its recent best
(#37). Under this alternative this is one more kind, **Schedule**, much like a Kubernetes
`CronJob`.

### What a schedule declares

- **A trigger.**
  - **Time:** a calendar rule with an explicit time zone. "Every Monday" means a different
    moment in the US, the EU and Japan, so the zone is never implied.
  - **Event:** a dataset gains a new version, a monitored metric degrades against its recent
    best, a model joins the pool, or another job completes.
  - **Manual:** fired by a person or an agent through the API.
- **The job to create**, from a template and its parameters. Each firing creates a **new job**,
  with its own log, its own lineage, and versions resolved at its own admission (see "Kinds in
  detail" under "What this alternative leaves open").
- **A budget for the run and for the period.** A schedule spends when nobody is looking, so
  it carries a cap per run and a cap per period, such as a month, under the owner's hard cap
  (#44, #82).
- **How each run ends, when nobody is there.** Failure routes, question routes and expiry
  actions are declared in full ("Failure classes and recovery" and "Blocked tasks, questions and approvals"). A recurring job is complete in itself.

### When runs collide or are missed

- **Overlap.** The schedule says what happens when a run is due while the previous one is
  still going: **skip** the new one, **queue** it, or **replace** the old one. Replacing
  cancels the old run the durable way (see "Durability"): it stops new work but never interrupts an
  effect in progress. The default is to skip.
- **Missed firings.** If drome was down when a run was due, the schedule says whether to run
  once for the latest missed firing within a stated window, or not at all. The default is to
  run once within the window.
- **Recorded, never silent.** A skipped or missed run is recorded as such. In UC6, a Monday
  with no run must never look like a Monday with no price change.

### Triggers are inputs, and inputs have labels

- **An event is data.** A trigger fired by untrusted content — a web page changing, a message
  from outside — carries the `untrusted` label (see "Data labels"). It can start only the job its schedule
  declares, and whatever it carries reaches that job as labelled input, never as instructions.
- **Triggers are rate-limited.** A schedule has a minimum interval and a debounce, so a
  flapping metric or a hostile source cannot start runs faster than the budget allows. A sudden
  rise in firings is reported, like a rise in escalations (#110).

### Who may create one

Creating a schedule commits future spend that no one will be watching. By default the
scheduling agent may propose a schedule, and policy says whether it needs a person's approval
— for example, above a monthly spend threshold. Suspending a schedule is always allowed, and
takes effect at once for runs not yet started.

### Chaining jobs

A trigger on another job's completion chains jobs whose lifetimes differ. In UC6, the weekly
survey appends to the price history, and a monthly trend analysis is triggered by that
history's new versions. Work that belongs in one run stays one graph. Chaining is for work
that must outlive a single run.

### An example

The sketch is illustrative and **not a schema**.

```yaml
kind: Schedule
metadata: { name: server-prices-weekly }
spec:
  trigger: { cron: "0 7 * * MON", timeZone: UTC }
  job: { template: price-survey@2, params: { spec: srv-spec-2026 } }
  overlap: skip
  missed: { runLatest: true, within: 24h }
  budget: { perRun: { tokens: 2M }, perMonth: { usd: 60 } }
```

## Identity and secrets

**Proposed 2026-09-18, for the owner's review.** It addresses
[Generated code runs with its author's authority](/context/problems/ambient-authority.md):
agents run code nobody has read, with the developer's own credentials, filesystem and network.
Isolation is already declared in the runtime options. This section covers the other half:
who a task is, and what it can prove to others. UC1 and UC6 need credentials, for the
product's MCP server, for email and for paid data sources. Workload identities of the kind
Kubernetes gives its service accounts are not covered by the corpus, so their use here is
reasoning.

### Every attempt has its own identity

- **Issued by drome at dispatch.** An identity names the job, the node, the attempt, the role
  version and the policy version. It is bound to its execution unit, and it expires with the
  attempt.
- **Authority comes from drome's record.** What a task may do follows from its identity as
  drome recorded it, never from what a message, a document or a model says (#229).
- **Never the declarer's identity.** A job runs as itself, never with the credentials of the
  person or agent that declared it. What it may do is at most what both the declarer and the
  policy allow. That prevents the confused deputy, in which a job does with borrowed authority
  what its declarer could not.
- **The scheduling agent is a principal too.** It authenticates to drome's API, its
  permissions are set per kind (see "Kinds of declaration"), and its own credentials never
  enter a job.

### No model ever sees a secret

- **Secrets are held by drome.** They are declared by the owner and referenced by name from
  tools. They are never written into a declaration, a model's context, a log or lineage.
  Records keep only the secret's name and version.
- **The runtime attaches them at the call.** When a node calls a tool, the runtime adds the
  credential on the way out. The agent asks to send the email; the runtime authenticates it.
  An injected prompt cannot exfiltrate a secret that the agent never had.
- **Bound to a destination.** A secret is attached only to calls to the endpoint its tool
  declares. A call to anywhere else does not receive it.
- **Programs get it only if they must.** A program node that must hold a credential itself
  receives it only for that node. The credential is scoped and expiring, and the unit's egress
  is limited to the credential's target.
- **Short-lived where the target allows.** Where a service can issue scoped, expiring tokens,
  drome mints one per attempt from a longer-lived credential it holds, scoped to the tool's
  declared operations. Otherwise a long-lived secret is used only by the runtime, at the call.
- **Least privilege per tool.** Each tool has its own credential, with only the permissions
  its class and operations need.
- **Secrets are a label that cannot be lowered.** A secret carries the most restrictive label,
  and no declassification applies to it (see "Data labels").

### Dependencies are a tool too

The ambient-authority problem names hallucinated dependencies: models invent package names, and
attackers publish malware under them. Installing a package is therefore a tool call with a
class, from sources the policy names. A dependency that is not already in the project's lock
file, or on the policy's allowed list, blocks with a question (see "Blocked tasks, questions and approvals") rather than being
installed.

### Revoking, and the record

- **Revocation takes effect at once.** Revoking a tool's credential or an attempt's identity
  takes effect immediately. Running attempts that depend on it block at their next use (see
  "Kinds in detail" under "What this alternative leaves open").
- **A kill switch at every level.** A job, a schedule, a tool or a model can be stopped by the
  owner at once, and a stop is a durable fact (see "Durability").
- **Every use is recorded, never the value.** The record names the attempt, the tool, the
  endpoint and the secret's version, in the tamper-evident log of effects (#231).

## Cost, reports and status

**Proposed 2026-09-18, for the owner's review.** It addresses
[Cost is unbounded and invisible until the invoice](/context/problems/invisible-cost.md) and
the cost side of [Context is spent as though it were free](/context/problems/context-spent-as-free.md).
TraceLab's trace shows why an average is not enough. Re-reading cached context was 59.5% of
spend and output only 11.2%. A session cost $9.70 on average, $0.61 at the median, and $178 at
the 99th percentile.

### The task is the unit of account

- **Every call is measured, split by kind.** For a model call that means tokens re-read from
  cache, fresh input and output (#42). For a program it means compute time. Every call also
  records tool time and wall-clock time. Money is computed at the price its Model object
  declares.
- **Local is not free.** Local and LAN models carry a cost the owner declares, such as energy
  and hardware per hour, so routing to them is a choice with a price, not a way to make spend
  disappear.
- **Rolled up every way.** Costs roll up from attempt to node, job, schedule and project, and
  across by role, model and task class. The usage travels with the output it paid for, in the
  log, so every figure can be recomputed from the log (see "Durability").

### Budgets are enforced while spending

- **At every level.** Nodes and jobs carry the budgets they declare. Schedules carry a budget
  per run and per period (see "Schedules and triggers"). The owner's policy sets hard caps. Fan-out attempts,
  retries and escalations all spend from their node's budget.
- **Checked before each call.** A call that would exceed what remains is not started, and the
  node blocks with the `budget` class (see "Failure classes and recovery"). The circuit breaker trips before the money is
  spent.
- **Set from the tail.** drome learns each task class's cost distribution and proposes budgets
  from its tail, not its average (#44). A node running far beyond its class's usual tail is
  reported while it is still running, before it reaches its cap.
- **Attacks on cost are watched.** Sudden rises in spend rate, escalation rate (#110) and
  trigger firings are reported, and past a policy threshold they block.

### What the reports show

Each job's report gives, separately rather than as one score (#198):

- **Outcome**: which checks passed, and the number of attempts behind each result (#224)
- **Cost**: split by kind, with the share spent on losing branches and on re-reading context
  after a wait
- **Time**: wall-clock time, the critical path, and time spent waiting on people
- **People**: questions asked, time to answer, and interventions (#217)
- **Coverage**: how much of the graph is under contracts, and how strong they are (see "Node kinds and output contracts")
- **Fuse loss**: whether any attempt passed, against whether the selected one did (#123)

Across jobs of a task class, reports show what fan-out bought in quality for what it cost, which
is the evidence for setting width (#122). Strategies are compared only at equal spend, with
every call counted (#200), which is what UC2's paper and UC7's comparison of versions need.

A report is an output like any other. The report of a private job carries the job's labels.

### The status surface

The scheduling agent needs to follow its jobs without filling its own context:

- **Compact by default.** Status carries state, counts, spend so far, open questions, and
  references. It never carries payloads or transcripts (#26, #74). Detail is fetched by
  reference, only when asked for, and only where labels allow.
- **Pushed, not polled.** Clients subscribe to changes, through watches, and receive summaries
  in batches.
- **One source for every surface.** The MCP server, the CLI and the Python library read the
  same status. People and agents see the same numbers.

The sketch is illustrative and **not a schema**:

```yaml
job: feature-x
state: running
nodes: { done: 4, running: 2, blocked: 1, pending: 1 }
spend: { reread: 210k, fresh: 38k, output: 9k, usd: 1.84, budgetLeft: 143k }
questions: [ q-17 ]
criticalPathRemaining: 12m
```

## What drome decides at run time

**Proposed 2026-09-18, for the owner's review.** [Execution model](/context/execution-model.md)
says scheduling is drome's intended competence: deciding what to run, what to run several times,
what to kill and what to merge. That concept leaves open who does the scheduling. Under this
alternative the scheduling agent writes the declaration, so the question becomes which
decisions the declaration fixes and which drome takes while the job runs.

### The split

- **The declaration states what, and the bounds.** It gives the graph, the contracts, the
  budgets and deadline, the objectives, and the ranges within which drome may choose.
- **drome decides how, within those bounds**, much as the Kubernetes scheduler places pods
  within their requests and affinities.
- **Any decision can be fixed.** A declaration fixes a decision by giving a value, such as
  `width: 3`. It leaves the decision to drome by giving a range, such as `width: auto, max: 5`.
- **Precedence.** The base policy comes first, then the owner's policy and labels, then the
  declaration's bounds, and drome optimises only inside all three.
- **Objectives are declared per job.** Quality, cost and wall-clock time pull against each
  other, and the sources do not say how to weigh them. So a job says which it maximises and
  which it holds as limits — for example, maximise checks passed within a token budget and a
  deadline — and configurations are compared at those limits (#1, #81).

### What drome decides

| Decision | How drome decides it | Rests on |
|---|---|---|
| **Order** | Among ready nodes, run first what most shortens the job's expected critical path, using duration distributions learned per stage | #60, #83 |
| **Model and placement** | Labels and policy narrow the choice first. Then drome routes before generation or cascades after it, per task class, may skip tiers, uses signals it already holds before any that need an extra call, and takes the servers' current load into account | #40, #103, #104, #116, #117, #120 |
| **Width** | Whether to fan out, with a bias against wrongly parallelising; how wide, from measured coverage and selection accuracy; wider when capacity is idle and narrower when it is saturated; never below a minimum budget per attempt | #17, #31, #33, #122 |
| **Adaptive sampling** | Stop early when attempts agree; widen, or add a round, when they disagree, up to the cap | #127 |
| **Stopping** | End a job as soon as its result passes its checks; only the node that owns acceptance may end it; stop losing branches once fuse has decided | #94, #102 |
| **Stragglers** | Duplicate a slow read whose answers barely vary, and take the first to finish | #14 |
| **Preparation** | Warm execution units and caches for nodes predicted to come next, never competing with foreground work and never acting | #24, #25, #47, #53 |
| **Budget within a job** | Reallocate among a job's nodes when an upstream result is better or worse than expected | #132 |

On local and LAN servers, drome also passes along what those servers can use: the workflow's
identity, a node's place in the graph, and how soon a cached context will be needed again. It
lays out prompts so that shared parts can be cached, and keeps long work where its cache
already is (#45, #61, #62, #131, #134).

### Who decides, inside drome

- **A combination.** A deterministic scheduler owns the graph, the invariants and dispatch.
  Learned components advise within it, on routing, width and duration estimates. Pythia's
  production system combines fixed transitions with a model only for edge cases in the same
  way.
- **A learned component must earn its place.** It is adopted for a task class only after it
  beats simple baselines on drome's own tasks (#111). It is evaluated on work it did not learn
  from (#93), and it changes only through the gates for evolved changes (#28–#30).
- **Unfamiliar work gets simple rules.** A task class with no profile yet runs on simple,
  reactive rules until enough history exists (#49).

### Every decision is recorded

Each decision drome takes is recorded in the job's log: what was decided, the inputs it used
and the rule or model that made it (#212). A result can then be explained down to why it ran on
that model, at that width, in that order. When a decision turns out badly, the record says
whether the declaration's bounds or drome's choice within them was at fault.

### Optimising a declaration

drome's history also yields proposals to change the declaration itself: a narrower width, a
different model tier, a tighter cap, a template. **drome applies nothing a declaration fixed.**
A proposal goes to the scheduling agent or the owner, who adopts it by re-applying the
declaration. Decisions the declaration left open are drome's to improve directly, within the
gates.

## Growth and change in a running job

**Proposed 2026-09-18, for the owner's review.** [DAG.md](DAG.md) says the graph grows while
it runs: planners stream nodes, agents create tasks, failures are split. This section settles
two questions this alternative had left open. How do nodes created at run time relate to the
declaration? And what happens when a declaration is re-applied to a job that is running?

### Two graphs: declared and live

- **The declared graph** is what the declarer wrote. It is the job's `spec`.
- **The live graph** is everything that exists: the declared nodes, and every node created at
  run time. It is part of the job's `status`, and lineage records it.
- **Nodes created at run time are never written back into the declaration.** Each one records
  its owner: the node that created it. This works like `ownerReferences` in Kubernetes, where
  a Deployment owns ReplicaSets, which own Pods.

### Growth only where it is declared

A node may grow the graph only in ways its declaration allows:

- **Plan.** A planner node's output is a subgraph. The planner may stream nodes as it writes
  them (#12), each one a structured artefact rather than free text (#223), with roles chosen
  from the registry (#88).
- **Spawn.** An agent node creates tasks through a spawn tool. The creation is itself a
  recorded task, and the created tasks carry it in their lineage (#221).
- **Split.** A failed task is replaced by smaller tasks, owned by the task they replace
  (#194).
- **Consult again.** A role consulted a second time is a new node reading the first one's
  output (#84).
- **Repair.** A declared repair node fixes upstream output. A model never does it on its own
  initiative (see "Node kinds and output contracts").

A node with no growth declared cannot grow the graph at all. Fan-out attempts are nodes that
drome itself creates under their node.

### Every new node is admitted like a declared one

- **The same checks.** A node created at run time passes the admission checks a declared node
  passes: it must parse and type-check (#90), meet labels and policy, and have budget.
- **Only backwards.** A new node may read only nodes that already exist, so every partial graph
  is valid and no cycle can form (#87).
- **Within the creator's bounds.** A growth allowance declares caps on the number of nodes,
  on depth and on width (#95). It lists the roles that may be created, and the budget is carved
  from the creator's own. Depth is durable and does not reset on resume (#184).
- **Never more authority.** A created node has at most its creator's tools, labels and
  permissions. A request that would widen them is refused. A created node inherits the labels
  of everything its creator read, since the plan was derived from it.
- **Supervised.** A creating node watches its children for stopping early or looping, and may
  restart them within a bound (#222). A parent cannot finish while a child it owns is still
  running, and teardown is child-first (#183).

### What re-applying a declaration does

Re-applying a declaration changes only what has not happened yet, and reports what the change
touched:

| Change | Not started | Running | Finished |
|---|---|---|---|
| **Add a node** | Added | — | — |
| **Change a node**: its role, width, bounds or contract | Takes effect | Applies to its next attempt; the current attempt finishes | Re-derived as a replacement, and whatever read it becomes stale (#19, #20) |
| **Remove a node** | Removed | Cancelled the durable way: new work stops, and an effect in progress is never interrupted | Stays in history; its output is withdrawn, and whatever read it becomes stale |

- **Owned nodes follow their owner.** When a declared node is changed or removed, everything it
  created follows it: cancelled, or stale.
- **Effects are never undone by re-applying.** An effect that has already happened stays
  happened. If its inputs become stale, drome raises a question and offers the effect's
  declared compensation (#218). It never acts on its own.
- **Completed work is history.** A declaration that would reschedule work already done is
  rejected (#219).
- **See before applying.** A dry run reports what a re-application would add, cancel, re-derive
  and make stale before anything changes, as Kubernetes' server-side dry run does.

The sketch is illustrative and **not a schema**:

```yaml
    - name: plan
      kind: agent
      role: planner@4
      grows:
        plan: { maxNodes: 12, maxDepth: 3, roles: [implementer, reviewer] }
```

## Context as a budget

**Proposed 2026-09-18, for the owner's review.** It addresses
[Context is spent as though it were free](/context/problems/context-spent-as-free.md), and draws
on how [Pi](/context/pi.md) and [DeepSeek Harness](/context/deepseek-harness.md) keep context
small. Passing references instead of payloads keeps the graph's edges from filling a node's
context. This section covers the inside of a node: drome's own agent loop, as decided.

### Why a budget, not a window

Capacity is the wrong measure. In Chroma's Context Rot study, performance degraded as input
grew even with difficulty held constant, fastest when relevant content resembled the
distractors — and the tool outputs and half-relevant retrievals of agent work are among the
worst. A 1M-token window can show significant degradation at 50K. In TraceLab's trace, a step
re-read about 116–126K cached tokens to add about 860 new ones, and decoding slowed as context
grew. LLMCompiler, by giving each task only its own inputs, cut input tokens 4.65–6.73×.

### What drome does

- **A working budget per node, below the window.** A node's context has a declared budget, or
  `auto`. For `auto`, drome learns, per task class and model, the context size beyond which
  quality falls, and proposes a budget from it. The model's window is only an upper limit.
- **Context is assembled, not accumulated.** drome builds each request from named parts:
  - the role's instructions
  - the skills loaded for the task
  - the task itself
  - the inputs the node reads, fetched by reference and only as far as needed
  - the node's own working history and tool results

  Assembly is deterministic and logged, so every request can be rebuilt (#178).
- **Stable parts first.** Instructions and the context a job shares come first, in marked
  blocks, so caches can hold them. What changes goes last (#58, #131). Caches stay
  partitioned by principal (#55).
- **Pruned in a declared order.** When the budget is short:
  1. Outputs from earlier rounds go first (#72).
  2. Old tool results go next.
  3. Only then is a range summarised.

  The instructions and the task are never pruned.
- **Large outputs are spilled.** A tool result over a size limit goes to the store. The node's
  context gets its head, its tail and a reference, and the node reads more through a read tool
  if it needs it, as DeepSeek Harness does.
- **Warned before anything is evicted.** As a node nears its budget, it is warned and given a
  way to save what matters to its own working memory in the store (#209). MemGPT warns at
  about 70% of the window.

### Compaction

- **It changes what is sent, never what is stored.** Everything stays in the log. Compaction
  only changes which of it the next request includes (#174).
- **A summary is a call of its own.** It is recorded with its model, its token cap and its
  output. It does not write to shared caches, since it is unlikely to be repeated, and it
  carries the labels of what it summarised (see "Data labels").
- **Cut points respect pairs.** A tool call always stays with its result.
- **One retry, then a failure.** After an overflow, drome compacts and retries once, and only
  if compaction actually changed the request. A second overflow is a failure, classified like
  any other (see "Failure classes and recovery"). Splitting the task is often the better recovery (#194).
- **Narrow inputs after a wait.** A task that suspends for a missing piece of knowledge
  resumes with a narrow, condensed answer, not the raw documents that were retrieved (#195).

### What is measured

For each node, the reports of "Cost, reports and status" show its budget used, its re-read share, whether it was
compacted and how often, and what it pruned. Across a task class, they show quality against
context size — the evidence for the next budget.

The sketch is illustrative and **not a schema**:

```yaml
      context: { budget: auto, max: 48k, warnAt: 0.7, prune: [earlier-rounds, tool-results, summarise] }
```

## What drome keeps, and how it improves

**Proposed 2026-09-18, for the owner's review.** It addresses
[There is no path from production experience back into the harness or the models](/context/problems/no-feedback-to-models.md),
the problem drome gets nearly for free, and the falsifier of
[the premise](/context/problems/harness-not-model.md). UC2 and UC7 depend on it.

### What drome keeps

- **Every fuse decision.** The input, every candidate, the checks each passed, the selection,
  the judge that made it and its reason (#36). The same input, several outputs and a reasoned
  choice make a labelled preference, which is the expensive part of fine-tuning.
- **Traces worth learning from.** For every attempt drome keeps each step with enough context
  to judge it — which the logged assembly of "Context as a budget" already gives. It also keeps the feedback
  the attempt received — test results, contract violations, check verdicts — and failed
  attempts as well as successful ones (#205). The training papers show all three are usable
  signal: RLEF's models used their execution feedback, SWiRL learned from judged steps whether
  or not the answer was right, and STaR stalled without a way to learn from failures.
- **What people said.** Answers to questions, approvals refused with their reasons, and
  repairs. These are the scarcest labels drome sees.
- **Outcomes and costs per model and task class** (#114), and the class of every failure (see
  "Failure classes and recovery").
- **Losing branches.** Losing branches are kept for a bounded window, so a runner-up can be
  promoted if the survivor later fails (#9, #10).

Kept data carries its labels (see "Data labels"). Nothing derived from private data may feed a model or
an evolution run outside its boundary, and nothing labelled `evaluation-only` may reach a
training set.

### What makes it untrustworthy, and what is done about it

The context concept names three caveats:

- **Selection bias.** Fuse decisions come only from tasks drome chose to run several times. So
  every record keeps its provenance, and a training job can see and filter what it draws on.
- **Inherited judge error.** In M1-Parallel, an aggregator choosing among parallel attempts
  recovered only a third to a half of what an oracle would have. So every judgment records its
  judge, and is weighted by that judge's measured reliability (#77, #204).
- **Correlated candidates.** Candidates that share context differ less than they seem. So they
  are de-duplicated by behaviour before they count as evidence (#203).

### Three routes back, each a declared job

1. **Evolving the harness.** Roles, skills, checks, templates and prompts are revised from
   traces, as GEPA and Hermes do. The result of such a job is a proposed new version of an
   object (see "Kinds of declaration").
2. **Learning to schedule.** Model profiles, routers, widths and budgets are updated from
   logged outcomes (#93, #114), within the rules of "What drome decides at run time".
3. **Training models.** Kept data is assembled into a Dataset, with its labels, for a
   fine-tuning job, as in UC1 and UC2. drome never decides to train a model on its own.

Such jobs run on a schedule, or when a monitored metric falls below its recent best (#37).

### The gates

Evolution is where a system most easily fools itself. Left with little sandboxing, the AI
Scientist relaunched itself in a loop, filled nearly a terabyte with checkpoints, extended its
own time limit, and invented results. So:

- **An evaluator the job cannot edit.** The cases and checks that judge a proposal are fixed by
  the owner. Every variant is kept in an archive with its lineage, and the job runs sandboxed
  with time, storage and network limits it cannot change (#206).
- **Beat the incumbent.** A proposal is adopted only if it beats the current version on the
  same cases by a significant margin (#29). Deterministic gates decide; a model may only
  explain (#30).
- **Staged, then swapped.** An adopted change is staged and swapped in atomically (#28).
  Until the gates have earned trust, it reaches production as a pull request a person reviews
  (#39).
- **Advice, not scores.** Where drome can, its feedback to an evolving agent is specific,
  interpreted advice from execution rather than a bare score (#207). One study found that
  advice-style feedback did better after 10 iterations than a scalar-feedback tuner did after
  1,000.
- **Warm starts are measured too.** Validated artefacts are kept for reuse, indexed by task
  features, and their benefit is measured per task class, since reuse can hurt (#38). In
  RACE-Sched it helped on average and hurt on one benchmark.

### The premise is measured

The premise says the leverage is in the harness, and names its own falsifier: a model release
that dissolves the problem. drome measures this continuously:

- **At every new model.** When a model joins the pool, drome runs a fixed probe set of its own
  tasks (#113). It also runs an **ablation set**: the same tasks with each harness function
  turned off in turn — no contracts, no fuse, a single attempt, no context budget.
- **What it shows.** How much each function adds with that model. When a function stops
  adding, the report says so, and the function becomes a candidate for removal (#18).
- **Over time.** For each task class, reports separate how much results improved through
  harness changes at a fixed model from how much they improved through model changes at a
  fixed harness.

If the premise is wrong, drome will be the first to show it.

## Guardrails are structural

**Proposed 2026-09-18, for the owner's review.** It addresses
[Guardrails written as prose get ignored or argued around](/context/problems/prose-guardrails.md),
and draws together what the sections above already do. A rule written in a prompt decays, as
models learn to skip walls of capitalised warnings. It is also negotiable, because it sits in
the same channel as a prompt injection. Even unattacked, it only partly works: a prompt written
against looping left about 5% of HotpotQA's sequential questions looping, where a planner that
fixed the calls in advance removed the looping structurally.

### The rule

**Write software, not rules.** Anything drome can enforce, it enforces outside the channel the
model reasons in: in policy, labels, tool classes, contracts and gates, evaluated by the
runtime. Prompts may guide the quality of work. They are never relied on for safety.

- **Impossible, not forbidden.** A tool a node may not use is withheld from its prompt and from
  execution (#184). The model is never told not to call it.
- **Outside the channel.** Authority, policy and labels are never in the model's context, so
  nothing in that context — a web page, a message, a document — can change what a job may do.
- **Smaller prompts.** Rules that are not in prompts cost nothing on every turn and do not add
  to the context degradation of "Context as a budget".

### Where each rule is enforced

| Rule | Enforced by |
|---|---|
| Nothing leaves drome unless intended | The base policy, at the runtime's egress |
| Labels are never lost; private data stays where policy allows | Label propagation in lineage, and placement checks on every call |
| An effect runs at most once, after its gate | Tool classes, the gate, and the intent and settlement of every call |
| No silent repair of bad input | Contracts at the producer's boundary, and blocking |
| Spend stays within budget | A check before every call |
| No model sees a secret | The runtime attaching credentials at the call |
| Authority comes from drome's record | Per-attempt identities |
| A job cannot edit its own evaluator | Permissions per kind |
| No endless loops | Structural detection of repeated steps (#100) |

### A semantic layer, beneath the structural one

Some cases no rule can capture. For those, drome follows Day 5's hybrid policy server: fast
binary checks first, and model judgment only for what the rules leave ambiguous.

- **It can only restrict.** A semantic check may deny, or send a case to a person. It can never
  permit what the structural layer denies.
- **It is a Check like any other**, with its false-positive and false-negative rates measured
  before it is trusted (#199).

### A concern can stop an effect; an argument cannot pass a gate

Agents start work all the time: every derivation, every `reads` and `sandbox` call, every
spawned task, every proposed effect, and every call a gated effect agent makes (see "Node kinds and output contracts"). The
asymmetry is only at the gate:

- **A concern is enough to stop.** In TAMAS, an agent flagged a request to delete all quiz
  records as possibly malicious, and deleted them anyway. In drome, an agent's own statement
  that an effect looks harmful is a signal the gate acts on: the effect is blocked and a
  question is raised (#230).
- **Nothing an agent says gets an effect through.** What passes a gate is its policy, its
  approval and its evidence: the class, the labels, the staged action and its digest. An
  agent's explanation of why an effect is safe is shown to the approver as context. It never
  counts as approval.

### Guardrails are tested as attacks

- **Adversarially.** Every enforcement point is tested by trying to get around it, including
  with one agent deliberately corrupted (#67), and under realistic load as well as at quiet
  times (#56).
- **Seen to fail.** A guard counts only after it has been seen to fail on the regression it
  guards against (#192).
- **Listed per job.** Each job's report lists the enforcement points that applied to it, so
  what protected a run is on record, not assumed.

## Projects and boundaries

**Proposed 2026-09-18, for the owner's review.** The use cases each belong to someone: a
company (UC1), a firm and its customers (UC3), a hospital (UC5), a student (UC4). A homelab may
serve several people. It draws on [Hermes](/context/hermes.md), whose boards are a hard
boundary and whose tenants are a soft one, and on
[Serving agent workloads](/context/serving-agent-workloads.md), "Shared caches leak across
principals". Kubernetes has the same two strengths: namespaces within one cluster, and
separate clusters.

### A Project is a kind

- **Everything belongs to exactly one project.** Jobs, schedules, datasets, roles, skills,
  secrets and the rest. Names are scoped by project, as Kubernetes scopes them by namespace.
- **Shared objects live in a shared project.** Tools, models and roles the owner publishes for
  every project are read from there and cannot be changed from inside a project.
- **Each project declares its own:**
  - **members**, and what each may declare (see "Kinds of declaration")
  - **policy**, which inherits the owner's and may only tighten it
  - **budget caps**, beneath the owner's
  - **secrets**, which never leave it
  - **where its logs and data live**, such as a hospital's own host (see "Where logs live")
- **Principals within a project.** A project may hold several principals — UC3's firm has many
  customers. Labels name the principal, and caches are partitioned per principal (#55).

### Two strengths of boundary

- **Soft.** A project within one drome. It has separate names, permissions, budgets, secrets
  and caches, but shares drome's control plane and runtime.
- **Hard.** A separate drome, with its own control plane, store and logs. It is for parties that
  must not share infrastructure at all, such as two organisations.

drome does not pretend a soft boundary is a hard one. If two parties must not share
infrastructure, the answer is two dromes.

### Nothing crosses without being declared

This rule belongs to the base policy (decided by the owner, 2026-09-18).

- **No reads across projects.** A node in one project cannot read another project's outputs,
  datasets or logs.
- **Exports are effects.** Sharing something with another project is a declared export: an
  effect, gated, subject to the labels and their declassification rules (see "Data labels"). The
  receiving project records it as an import, with a reference and a digest pointing to the
  exporting project's record, whose contents it cannot see.
- **Outsiders are vetted.** Models, tools and agents from outside the owner's trust boundary
  join a project only after vetting, and their outputs keep a provenance label downstream
  (#233). The security literature warns of backdoored models seeded on public hubs.

### Boundaries are tested as attacks

A shared prefix cache is a timing side channel: a request whose prefix is already cached
returns faster, so one tenant can learn whether some content was seen before. Load weakens the
signal without closing it. On a live server, detection stayed above chance even at saturation,
and a vote over nine probes still succeeded 56.2% of the time at the worst point. The study's
conclusion is that contention is not a defence; isolation is. So:

- caches are isolated per principal, not merely shared under load
- boundary tests run both at quiet times and under realistic load, and report which (#56)

The sketch is illustrative and **not a schema**:

```yaml
kind: Project
metadata: { name: law-firm }
spec:
  boundary: soft
  members:
    - { principal: owner, may: all }
    - { principal: agent:scheduler, may: [Job, propose:Role] }
  policy: firm-policy@3
  budget: { perMonth: { usd: 400 } }
  storage: { detailLogs: host:firm-01 }
```

## Illustration

The sketch below is **not a schema**. It shows the example graph from [DAG.md](DAG.md)
written as a declaration.

```yaml
kind: Job
metadata: { name: feature-x }
spec:
  budget: { tokens: 400k, wallClock: 45m }
  nodes:
    - name: plan
      reads: [spec]
    - name: impl-a
      kind: agent
      reads: [plan]
      output: { type: patch, checks: [builds, unit-tests] }
      fanOut: { width: 3, model: tier-cheap }
      onFailure:
        transient: { retry: 2 }
        capability: { escalate: [tier-mid, tier-strong] }
        underspecified: { block: { route: [resolver, agent, person], expires: 4h } }
      fuse: { cascade: [tests, lint, judge], judgeModel: tier-strong }
      runtime: { isolation: strong, unit: per-attempt, egress: [models-lan, tools-git] }
    - name: impl-b
      reads: [plan]
    - name: integrate
      reads: [impl-a, impl-b]
    - name: open-pr
      kind: program
      touches: effect
      reads: [integrate]
      approval: { by: person, role: maintainer, expires: 24h }   # no answer means denied
```

Applying this with a larger `fanOut.width` while the job is running would widen `impl-a` if it
has not started yet. It would not repeat work that is already done.

## The Kubernetes analogy: where it holds and where it breaks

| | Kubernetes | drome, under this alternative |
|---|---|---|
| Declaration | Resource manifests (YAML) | Graph declarations |
| Way in | API server; `kubectl`; client libraries | API; MCP server; CLI; Python library |
| Limits a workload cannot override | Admission control, quotas, `LimitRange`, `NetworkPolicy` | Policy declarations, checked at admission and enforced at run time |
| Desired state vs observed state | `spec` vs `status` | Declaration vs lineage |
| Controllers | Reconcile towards `spec` | The scheduler works through the declared graph |
| Objects created by controllers | Carry `ownerReferences` | Tasks created at run time carry their creator in lineage (#221) |
| Re-applying an unchanged manifest | Nothing happens | Nothing happens |
| Re-applying a changed manifest | Converge to the new state, replacing Pods as needed | **Only work not yet done changes.** Completed nodes are immutable history (#219); effects are never re-run |
| What "reconcile" restores | The same state again | **Cannot restore the same output.** A re-derivation is a new sample, and it replaces the old output |
| Lifetime | Workloads run indefinitely | Jobs finish; the closest match is a Kubernetes `Job`, not a `Deployment` |
| Recurring work | `CronJob` | Schedule: a clock or an event creates a new job each time |
| Boundaries | Namespaces within a cluster; separate clusters | Projects within one drome; separate dromes |

The analogy holds for **how work is described and submitted**. It breaks where Kubernetes
assumes that doing something again gives the same result. That is the same place the Spark
analogy breaks. See [DAG.md](DAG.md): lineage records provenance, not a way to recover.

## Why Spark is the closer model

In Spark, a driver program describes transformations. The engine plans them, runs them on
executors, and keeps lineage. The driver never touches the executors.

In this alternative, the scheduling agent plays the driver and drome plays the engine. drome's
execution units correspond to Spark's executors. Like executors, they read from and write to
storage outside themselves: here that means models and tools on other machines. The
main difference is the kind of description: Spark's is code, while this alternative offers
both declarations and a library that builds the same declarations.

## What the corpus says that bears on it

- **Separating who plans from who dispatches has been tried.**
  - Hermes Agent pairs a "deliberately dumb" dispatcher with an LLM orchestrator profile
    that cannot do the work itself.
  - LLMCompiler pairs an LLM planner with a dispatcher that has no LLM. The planner caused 8%
    of failures.
  - See [Execution model](/context/execution-model.md), "Open: who does the scheduling", and
    [Hermes](/context/hermes.md).
- **Workflows written as parseable artifacts are established.**
  - Conductor rewards an unparseable workflow with zero.
  - MAS-GPT writes the whole system as code.
  - A declaration is the same idea in a form drome can validate.
- **Whoever coordinates has to own the lifecycle.** Hermes adopted this after in-process
  subagents were silently killed when the lead agent's turn ended. If the scheduling agent
  lives in its own harness, drome — not that harness — has to own the processes that run
  its nodes.
- **MCP runs in both directions.** [Problems](/context/problems/index.md) says drome
  *consumes* MCP for tools. This alternative also has drome *expose* itself over MCP.

## What this alternative leaves open

- **The declaration schema.**
  - What goes in a declaration, and how expressive it can be before it turns into a
    programming language.
  - Nodes that exist only at run time are described by growth allowances (see "Growth and
    change in a running job"), and reusable jobs by templates (see "Kinds of declaration").
  - How the schema is versioned.
- **Growth and change in a running job.** Proposed in "Growth and change in a running job".
  Still open: whether a planner may replan a subgraph it already wrote, and how that relates
  to replacing nodes.
- **The runtime in detail.** Nodes run in drome's runtime, as settled above.

  **Proposed by the owner, 2026-09-17: keep these declarative too.** The declaration would
  choose, per node or per task class, from a fixed set of options that drome offers:
  isolation strength, how execution units are granted and reused, warm start, placement and
  egress. Kubernetes does the same with `RuntimeClass`, `securityContext`, resource
  requests, `NetworkPolicy` and node affinity.

  That turns each question below from "what does drome do" into "which options does drome
  offer, and what is the default". Two further questions follow:
  - **Who may choose which options.** Settled by "Policies" above: a declaration chooses
    only among the options that policy allows, and anything unclear resolves to the
    stricter setting (#187).
  - **What cannot be declared per node.** A pool of warm execution units, for example, is
    shared by many jobs and may belong to drome's own configuration, not to any one
    declaration.

  The questions, as options to define:
  - **Isolation.** Containers or something similar, and how strong the isolation must be
    for code a node generates. Trust is never isolation (#177). Sandbox enforcement is
    reported as full or partial (#188).
  - **Granularity.** One execution unit per node, per attempt, or a pool shared across
    nodes.
  - **Start-up cost.** Sandboxes took 2–4 s to start in SpecBox, and up to about 20 s for
    heavy ones. Warm pools and speculative preparation (#24, #53) may be needed.
  - **The harness inside.** Settled by the owner, 2026-09-17: drome writes **its own agent
    loop**. It draws on what Pi, DeepSeek Harness, Hermes and the others do well, and may
    improve on them, but it does not embed or depend on any of them. This applies to the
    agent loop only. drome may still use established infrastructure, such as containerd or
    Docker to launch execution units, where that proves the better choice. Which
    infrastructure to use is decided slowly, with tests where they help. Kept on 2026-09-18,
    when [ALTERNATIVE-4](ALTERNATIVE-4.md), which would reverse it, was put in reserve. What
    executes inside a node is still specified as a replaceable part, so that reopening
    ALTERNATIVE-4 would not mean rebuilding the fence around it.
  - **Placement.** Whether execution units span several hosts. Hermes's board cannot,
    because its crash detection relies on local process ids.
  - **Egress.** What leaves an execution unit, and to where. Every outbound call has to be
    checked against the trust boundary (#109, #189).
- **What "optimise" means, and which decisions drome takes at run time.** Proposed in "What
  drome decides at run time". Still open: how objectives are weighed when a job declares
  none, and what the default ranges are.
- **Trust.** A declaration from an external agent is untrusted input.
  - Authority comes from drome's own record of who created what (#229), not from the
    declaration.
  - Configuration supplied by a repository loads only for trusted projects (#177).
  - Approval fails closed (#187).
  - Effects stay behind gates, whatever the declaration says.
- **What else belongs in the base policy.** Possible further rules, none decided:
  - approval fails closed (#187)
  - an effect never runs twice
  - authority comes only from drome's own record (#229)
  - every external effect is logged in a tamper-evident record (#231)
- **Kinds in detail.**
  - **Versions within a job — decided by the owner, 2026-09-18.**
    - **Resolve at admission, pin for the run.** A reference may name a version or not. At
      admission every reference resolves to an exact version, the job runs on those versions,
      and lineage records them.
    - **A change mid-run means re-applying the declaration.** The change is explicit and
      recorded, and it affects only work that has not started.
    - **Revocation overrides the pin.** If the owner withdraws a version of a tool or model,
      running jobs block at its next use and raise a question. They never switch silently.
    - **Recurring runs resolve each time.** Each run is a new job, unless its schedule pins
      the versions.
    - **Why this differs from policies.** Policies protect, so a tightened policy may need to
      reach running jobs. Objects define behaviour, and behaviour should stay fixed within a
      run so that attempts can be compared and results explained.
  - **What drives a custom kind.** Kubernetes pairs a custom resource with a controller that
    acts on it. Whether drome's custom kinds are data only, or can have behaviour attached, and
    under what trust, is open.
- **Durability in detail.** Where logs live is settled under "Durability". Still open: which
  storage technology holds the central log and the local detail, how the central log is
  replicated, and how long detail is retained on each host.

  **Leading candidate, proposed by the owner 2026-09-18: etcd, as in Kubernetes, for
  control-plane state.** It fits:
  - declarations, policies and node state: small records that need strong consistency
  - one writer per job, through leases and compare-and-swap transactions
  - watches, so the scheduler and clients react to changes without polling
  - the catalog of detail logs
  - replication through Raft, over three or five members, or one member on a single host

  It does not fit history. etcd is built for small, current state. By default it limits a
  request to about 1.5 MiB and its database to a few gigabytes, and it must compact old
  revisions. drome's job log must be append-only, never rewritten (#179), and kept long after a
  job ends. So under this candidate, etcd holds current state, leases, watches and the catalog,
  and every event is also written to an append-only store of immutable segments, kept
  indefinitely, which is the authority for history. Payloads and execution detail never go
  into etcd. Kubernetes has the same split: current state in etcd, logs and history
  elsewhere.

  To be tested against an embedded store such as SQLite on a single host, as Hermes uses, and
  against PostgreSQL, when infrastructure is chosen.
- **Across dromes.** Whether separate dromes can exchange exports with each other, and how
  each verifies what the other sends.
- **Cost in detail.** How the owner prices local capacity, and whether a budget is reserved
  when a node is dispatched or only checked call by call.
- **Secrets in detail.** Which store holds secrets: drome's own, an external vault, or the
  host's keychain on a single machine. Also, which targets can issue scoped short-lived tokens,
  and what to do for those that cannot.
- **A surface for people.** drome is not a user-interface harness, but a person answering a
  question on a Monday morning needs something better than a CLI. Whether drome ships a minimal
  page for questions and approvals, or leaves that to clients, is open.
- **Labels in detail.**
  - **Vocabulary.** A fixed set of labels, or one the owner extends.
  - **Granularity.** One label per item, or per field within an item.
  - **Over-labelling.** A summary of one private document and a hundred public ones is private.
    That is correct, but labels only accumulate, and drome should report where they are
    spreading more widely than the work needs.
- **Policies in detail.**
  - How they are scoped: global, per project or per task class, and which wins when scopes
    overlap.
  - Whether some policies must always use the follow mode. A tightened limit on egress or on
    content leaving the trust boundary, for instance, may not be safe to leave pinned to an
    old version. The owner may also need to override a job's pinned version.
  - How expressive the policy language is. Kubernetes moved from fixed admission plugins to
    expression-based policies.
- **The scheduling agent's context.** Mostly answered by "The status surface". MCP responses
  are compact: references and status, never payloads or transcripts (#26, #74). Otherwise
  drome would recreate in the orchestrator's context window the problem it removes from the
  workers'. Still open: how much summary the agent needs to decide well, and whether drome
  should compute it.

## Compared with

- **[ALTERNATIVE-3](ALTERNATIVE-3.md)** — obligations and evidence. It keeps this
  alternative's API, policies and runtime, and disagrees about what the client submits: an
  obligation with its acceptance evidence and budget, rather than a graph. It contains this
  alternative as the case where the client pins the plan.
- **[ALTERNATIVE-2](ALTERNATIVE-2.md)** — mechanisms, not implementations: an inventory of
  invariants taken across the corpus and reimplemented in drome's own code. It keeps this
  alternative's decisions, including the own agent loop, and disagrees about order — it holds
  that the declaration schema should be settled last and the runtime this document defers should
  be settled first. That order was adopted, 2026-09-18.
- **[ALTERNATIVE-4](ALTERNATIVE-4.md)** — drome drives existing harnesses inside a fence it
  owns. It keeps this alternative's policies, labels, failure classes, blocked tasks and
  durability, and disputes one decision: drome's own agent loop. In reserve since 2026-09-18.

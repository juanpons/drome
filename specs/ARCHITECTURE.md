# drome — architecture

**Status: verified by the owner, 2026-09-23.** Created by claude-opus-5 at the owner's
direction, 2026-09-18; first pass for section 1 written 2026-09-20, and extended to sections 2
to 7 on 2026-09-21. Reviewed with the owner on 2026-09-23, before the specs themselves: its
three proposals were decided (one database, runners as workers of the one service, caches
isolated per project), its open items were given triggers and then moved to
[OPEN.md](/OPEN.md), and the test seams were written down. What it says a component meets was
checked against the requirements, area by area, on the same day. Amended the same day by an AI review, each change decided by the owner (FS-362 to
FS-371, BS-288 to BS-302). "The database" added on 2026-09-24 (OQ-7), "drome runs in a VM"
changed from WSL2 the same day (OQ-14), and "The unit protocol" and "drome's API, from area
1.1" added the same day.
Rests on [INTENT.md](/intent/INTENT.md) and [DAG.md](/intent/DAG.md).

How drome is built: components, their boundaries and the data model, with each design
decision tied to the requirements in [FUNCTIONAL-SPECS.md](FUNCTIONAL-SPECS.md) that it meets.

A range in **Meets** is the block an area was drafted with; a requirement added to an area
later carries the next free number and is listed beside it, because an ID is an identifier and
not a position (FUNCTIONAL-SPECS.md, "How a requirement is written").

## How this file is written

- **It answers to the specs.** Every part names the requirements it exists to meet. This file
  adds no requirement of its own: where it seems to, the requirement belongs in
  FUNCTIONAL-SPECS.md and is moved there.
- **Areas are cited by their range.** Where a component answers to a whole area, it cites the
  area and its range (for example "2.3, FS-137 to FS-147"), so that a renumbering in one area
  does not scatter wrong numbers through this file.
- **A choice is recorded with its alternatives.** Where a technology or a structure is picked,
  the file says what else was considered and what would change the decision. What the owner
  has decided says so, with the date; what is proposed here for review says that instead.

## The shape

drome is one service, its store, and the execution units it starts. Nothing else is trusted.

### Components

| Component | What it does | Meets |
|---|---|---|
| **Surfaces** | The MCP server and the CLI, in Rust, and the Python library, a thin client. All three speak one API and hold no rules of their own | 5.1: FS-243, FS-244 |
| **Admission** | Validates a manifest against [SCHEMA.yaml](SCHEMA.yaml), checks what the schema cannot — a declaration against its project, its policy and the base policy; edges, types and cycles; labels against placement; ranges against an objective — resolves every reference to an exact version, and records the job durably. Also admits nodes created at run time, and re-applications | 1.2, 1.3, 2.2, 2.5, 3.1, 4.4, 5.1 to 5.5, 6.1; FS-344, FS-348 to FS-351, FS-353 to FS-356, FS-358 to FS-361, FS-365, FS-368, FS-372, FS-373 |
| **Cross-job records** | In the same database, what spans jobs: projects and members, policies and their versions, schedules and their firings, spend per project and per schedule period, the approval record of outside models and tools, and the index a release query reads | 5.2, 5.8, 6.1, 6.2, 6.5 |
| **Job log** | The append-only, ordered, typed record of one job, with one writer. Lineage, every current state, every receipt and every report are derived from it | 1.1: FS-1 to FS-24, FS-343, FS-378; 5.6, 5.7 |
| **Store** | Artifacts in a content-addressed tree: the reference is the digest. A node's output is readable by others only once published; what an attempt stores for itself — spilled results, call outputs, remembered notes, checkpoints — is readable by that attempt, or its node's next one, alone. Unchanged forever after, until erased | 2.1: FS-124 to FS-130; 1.4; 6.5 |
| **Catalogue** | The central entry for execution detail written on the host that ran a call, in the job log: reference, digest, labels, host | FS-20, FS-23, FS-24; FS-303 |
| **Runner** | Claims ready attempts, holds their leases, starts and watches their units, and drives each node's states and recovery. Several runners may work at once; the claim decides between them. An attempt is claimable only on a host with all its declared resources free; its unit gets exactly those, and is stopped at its limits | 1.5: FS-90 to FS-123, FS-346, FS-347; 4.1: FS-205 to FS-208, FS-352; 7.3: FS-335 to FS-340 |
| **Execution unit** | The container one attempt runs in, holding only the agent loop or the program's image. Its only ways out are the gateway and the proxy. An attempt granted a `sandbox` tool also has a **sandbox unit**, as fenced, where that tool runs code (FS-49, FS-50) | 1.2: FS-45 to FS-61, FS-375 to FS-377 |
| **Model gateway** | Makes every model request: checks placement, counts and prices tokens, records intent and settlement, keeps streamed frames, closes a cut-off response as an error, and keeps caches apart per project. Asks each endpoint for its Model's declared `model` | 1.1, 1.3, 1.5; FS-160, FS-161; 6.3: FS-309, FS-310; 1.6: FS-414, FS-415 |
| **Tool proxy** | Makes every tool call: applies the class, the grant and the label check, holds acts for approval, attaches credentials, sends the idempotency key, records intent and settlement, and serves drome's own tools — `fail`, `complain`, `concern`, `remember`, the store's reads and the growth tools | 1.2: FS-25 to FS-44, FS-374; FS-162, FS-343, FS-352; 4.4 |
| **Context assembler** | Builds each model request from recorded parts, within the budget: order, pruning — earlier rounds first — spilling, compaction, the warning | 1.3: FS-62 to FS-81; FS-240, FS-241 |
| **Checker** | Runs a contract outside the producer's unit, records each check, and publishes the output if they pass. Runs the fuse's cascade and the job's acceptance contract the same way | 1.4: FS-82 to FS-89, FS-345; 3.2, 3.3, FS-366, FS-367; 5.3, FS-362 to FS-364 |
| **Labeller** | Computes an artifact's labels from what its attempt read, and answers the gateway, the proxy and admission: may this content go there? | 2.5: FS-153 to FS-167; 6.4 |
| **Staleness** | When an artifact is superseded, walks lineage to every reader and applies each one's staleness policy | 2.3: FS-137 to FS-147 |
| **Fuse** | Not a component: a node, run by the runner like any other. Its cascade runs in the checker; its judge is a model request through the gateway | 3.2: FS-179 to FS-193, FS-350, FS-370, FS-371 |
| **Classifier** | Gives a failure class where no structural fact and no typed reason does | FS-94 |
| **Question router** | Holds each question, offers it along its route, reserves the base policy's risk classes for a person, notifies through the declared channel within the labels, and runs expiry actions on the durable clock | 4.2: FS-209 to FS-223, FS-342, FS-354, FS-369; 4.3: FS-224 to FS-228, FS-357 |
| **Chooser** | Takes the decisions a declaration leaves open — width, model — within its bounds and the labels, with the cheapest value while there is no history, and records each decision with its inputs and its rule | 5.4: FS-270 to FS-273; 6.4: FS-311, FS-312 |
| **Scheduler of schedules** | Fires schedules on the durable clock, applies overlap, missed-firing and period-budget rules, and records every firing that did not run | 5.8: FS-289 to FS-296 |
| **Reporter** | Derives receipts, reports and status from the log, and pushes status to subscribers | 5.6: FS-280 to FS-284; 5.7: FS-285 to FS-288; FS-242 |
| **Datasets and registrations** | A Dataset is a series of versions in the store, each appended by a declared effect and never rewritten; a registration makes an artifact a new version of a Model or Skill once it has beaten the current version on the owner's adoption cases and the owner allows it, recording its job, digest, receipt and comparison. drome does not serve models: a registered Model is used only once the owner declares its endpoint (FS-334) | 7.1: FS-319 to FS-324; 7.2: FS-325 to FS-334; 7.4: FS-546 to FS-549, FS-556, FS-557, FS-559 |
| **Eraser** | Deletes a principal's payloads from the store, appends an erasure record, and leaves the log and lineage whole | 6.5: FS-313 to FS-318, FS-387 |

**Why one service.** A node's guarantees — an effect attempted at most once, an output
published only when checked — are properties of a single writer over one log. Splitting
admission, the gateway and the proxy into separate services would need the same guarantees
across all of them. Where drome later spans hosts, it is the units and the detail logs that
move, not the log's writer.

**Several runners, one writer per job.** Decided by the owner, 2026-09-23: runners are workers
of the one service, not separate processes of their own. A runner appends to a job's log only
while it holds the claim on the attempt it is driving (FS-205 to FS-208); the claim is taken in
an immediate SQLite transaction, which is the compare-and-swap Hermes uses, so at most one
runner wins and a lapsed lease cannot be renewed by the runner that lost it. Units may still
start on other hosts: the claim and the lease do not depend on a local process id (FS-207),
which is the limit that confines Hermes's board to one host. What this costs is that runners
share the service's lifetime — restarting drome restarts them all — and that their appends
share the one write lock, so the contention trigger under "One SQLite database" applies to
their number as well. Also weighed: runners as separate processes, which would need their own
deployment, their own authentication to the database and a supervisor for their leases.

## Boundaries

Seven boundaries carry the guarantees. Each is a place a test can stand.

1. **The fence, around an execution unit.** Everything the attempt does that touches anything
   else goes through the gateway or the proxy: model requests, tool calls, reads from the
   store, drome's own tools. Nothing else leaves (FS-51), no credential is inside (FS-61), and
   the unit is one attempt's alone (FS-45), thrown away with it (FS-46). An attempt's sandbox
   unit is inside the same fence, and so is everything it runs (FS-50).
2. **The producer's boundary, around an output.** An attempt emits; the checker judges; only a
   publication record makes an artifact readable (FS-83, FS-87). The producing attempt has no
   operation that publishes (FS-86).
3. **The label check, at the fence and at admission.** Placement and channels are checked
   against the labels an attempt has read, before a model request or a tool call leaves the
   unit (FS-160, FS-162), and against declared inputs at admission (FS-163). Labels are
   computed from lineage, never declared on an output and never lowered by the node that holds
   them (FS-156, FS-158). The chooser never offers a placement the check would refuse (FS-311).
4. **The writer, around the job log.** One writer appends; everything else derives its view
   from what is there. An `acts` call that cannot be recorded cannot happen (FS-13).
5. **Admission, around a job.** What a declaration may do is settled before anything runs, and
   an option drome cannot honour is refused rather than ignored. The same checks admit a node
   created at run time (FS-230) and a re-applied declaration (5.5).
6. **The seal, around an acceptance contract.** Once admitted, nothing an attempt can call
   changes the contract it is judged by; an amendment is a question to its author (FS-260,
   FS-261).
7. **The project, around everything it owns.** No read crosses it (FS-304); an export is a gated
   effect and an import sees only a reference and a digest (FS-305, FS-306). A project is a soft
   boundary; a hard one is a separate drome ("A hard boundary is a deployment, not a feature").

## The data model

What drome records. Fields are those a requirement needs.

### In each job's log

- **Job** — id, project, the declaration as admitted, resolved versions of every reference, its
  policy and version, its acceptance contract's digest (FS-260), budget and deadline, objective,
  its cancellation flag (FS-12), and its outcome: `discharged`, `abandoned` with its reason
  (FS-266, FS-357), `failed` or `cancelled`.
- **Node** — name, recorded kind (`derivation` or `effect`, FS-27), graph role (`work`, `check`,
  `declassify`, `fuse`), declared contract, width as declared and as chosen, budgets, recovery,
  approval mode, staleness policy, owner and depth if created at run time (FS-233, FS-237),
  state, outcome, spend.
- **Attempt** — id, node, sequence, the attempt it replaces (FS-17, FS-120), identity (FS-54),
  claim and lease renewals (FS-206), what it waited for and how long (FS-337), execution unit
  id, isolation as enforced (FS-52), model, outcome (`success`, `failed`, `interrupted`, `stalled`, `unknown`, `cancelled`, or `blocked`, which a `failed` may follow, FS-35, FS-38), failure class
  with source and evidence (FS-90, FS-91).
- **Call** — id unique in the job, attempt, target (a model or a tool), the tool's class, the
  compensation declared (FS-42), the secret's name and version if one is attached (FS-60), the
  identity that made it (FS-54), and a reference to its arguments. A call drome makes has
  **intent** (FS-1), then either **settlement** (FS-2, FS-3) or a **closing** with an outcome
  of `unknown` or `interrupted`. A call drome does not make has a closing alone, `refused` or
  `denied`; one waiting for an approval has neither until it is answered ("The unit protocol",
  "An approval releases the unit").
- **Artifact** — digest, which is also its reference (FS-124), size, where its bytes are, its
  labels (FS-153), and what it is: a node output, a candidate, a spilled tool result, a call
  output, a checkpoint, a proposal, or something a node remembered. Identical content is one
  artifact (FS-125).
- **Catalogue entry** — call, opaque reference, digest, labels, host (FS-23, FS-24).
- **Check record** — artifact, check name and version, result (FS-88, FS-198).
- **Publication record** — artifact, the checks that passed, the one append that makes it
  readable (FS-87).
- **Supersession** — the replacement, the artifact it supersedes (FS-138), and the readers made
  stale, with the policy applied to each (FS-139, FS-140).
- **Fuse record** — candidates with their attempts and check results, the order each judge
  request presented them in (FS-185), the ranking (FS-184), the one emitted, and why each other
  lost (FS-201); a promotion of the runner-up after a complaint (FS-202).
- **Question** — node, what is needed, why, options, the waiting nodes, the route, deadline,
  expiry action (FS-209), labels (FS-221), and what raised it: an approval (FS-35), a concern
  (FS-44), a complaint (FS-107), a class that blocks (FS-105, FS-109, FS-111), a limit reached
  (FS-98, FS-102, FS-117), an act of unknown outcome (FS-342), a stale effect (FS-144), a
  declassification (FS-166), an amendment (FS-261), the acceptance contract's person step
  (FS-259), a rejected result that cannot be re-derived (FS-363, FS-364), candidates a fuse
  rejected twice alike (FS-371), a creation from untrusted content (FS-236), no allowed
  placement (FS-312), a registration (FS-326) or a resource wait past its limit (FS-337).
- **Answer** — question, answer, the kind and identity of who gave it (FS-218), and for an
  approval the digest it is bound to (FS-220).
- **Proposed action** — attempt, tool, digest of the arguments (FS-33).
- **Creation** — the owner, the creating attempt and the depth of every node created at run time
  (FS-237).
- **Decision** — each value the chooser took within a range, with its inputs and its rule
  (FS-271, FS-272).
- **Lineage record** — for an artifact: what the attempt read (FS-64), whether an input was
  reused (FS-147) or from an earlier round (FS-240), the model and serving configuration, the
  versions in force, the usage and cost of the step.

### Spanning jobs, in the same database

- **Project** — members with the kinds they may declare and the tools their jobs may use
  (FS-299), its policy, budget cap and period (FS-301), where its detail logs live (FS-303).
- **Policy version** — every version of every policy, its mode (`follow` by default, FS-257), who
  changed it and when (FS-254).
- **Schedule and firing** — the schedule, each firing with the job it admitted or the reason it
  did not run (FS-293), spend per period (FS-294), and the approval of each version the
  scheduling agent declared (FS-295).
- **Approval of an outside object** — model or tool, project, and the owner's recorded approval
  (FS-308).
- **Export and import** — the exporting and importing projects, the artifact's digest, and the
  exporting record's reference (FS-306).
- **Dataset version** — the Dataset, the version, its items' digests, and for each appended item
  the attempt that appended it and the item it supersedes, if any (FS-319, FS-321).
- **Registration** — the object and its new version, the artifact's digest, the job, the
  artifact's receipt, and the owner's approval (FS-326, FS-331).
- **Erasure record** — the principal, when, and by whom (FS-317), and the artifacts it reached
  (FS-314).

**Lineage is a view, not a second store.** It is derived from the log, as every state is. So are
receipts and reports: a receipt is lineage read from the delivered artifact backwards, and every
figure in it can be recomputed from the log (FS-283). The alternative — writing any of them
beside the log — gives two things to keep in step and two to recover.

## States

- **Call:** pending → settled, or closed `unknown`, `interrupted`, `refused` or `denied`.
- **Attempt:** `waiting` (for its resources, FS-337) → running → `success` or `failed`; or `blocked`
  (ended so its node can wait for an answer, FS-35, FS-44; a deny then records it `failed`,
  FS-38); or `interrupted` (drome stopped, 1.1), `stalled`
  (its unit or its lease was lost, FS-119, FS-207), `unknown` (an act of unknown outcome, FS-7),
  or `cancelled` (a deadline, a firstPass fuse, a discharged job, a removal).
- **Node:** admitted → running → `success`, `failed`, `blocked`, `stale`, `cancelled` or
  `unknown`; or admitted → `skipped`, when every input it reads is absent (area 2.8, FS-699).
  `blocked` is waiting on a question and is left when it is answered; it is not a failure. `stale`
  is a node whose input was superseded, handled by its policy. `skipped` is final.
- **Job:** admitted → running → `discharged` (its contract passed), `abandoned` (stopped
  before its result was decided: budget, deadline or an unanswered acceptance question, FS-266,
  FS-357), `failed` (its result can no longer be produced, FS-268) or
  `cancelled`.

A node may have several attempts; its outcome is the outcome of its last one, except that
`unknown` is never left by starting another (FS-121).

## The database

The tables behind "The data model", in the one SQLite database ("One SQLite database; the store
is files"), and how a finished job leaves it. Decided by the owner, 2026-09-24 (OQ-7): one log
table with typed records, current state kept beside it, a hash chain, and archiving to the store
once nothing can reach a job. Column lists are left to the code; what is fixed here is which
tables exist, what each is for, and what may change a row.

### The log is one table

| Column | What it holds |
|---|---|
| `job_id`, `seq` | The primary key. `seq` counts from 1 per job with no gaps, so a job's log is one indexed range |
| `kind` | The record's type: one of the records "In each job's log" lists — `intent`, `settlement`, `closing`, `check`, `publication`, `supersession`, `question`, `answer`, `lease`, … |
| `at` | The durable clock's time of the append, which is the test clock in a test build: RFC 3339 in UTC with milliseconds, `2026-09-26T01:02:03.456Z` (as built in area 1.1) |
| `claim` | The claim the writer held, where the record is an attempt's (FS-205); empty for admission's and the job's own records |
| `body` | The record, as canonical JSON: keys sorted, no insignificant space, so the same record is always the same bytes |
| `prev`, `hash` | The hash chain: `hash` is SHA-256 over `prev`, `job_id`, `seq`, `kind`, `at` and `body`, each followed by a newline, and `prev` is the previous row's `hash`, 64 zeros for the first (as built in area 1.1) |

- **Appends only.** Triggers refuse every `UPDATE`, and every `DELETE` but the archive's (below).
  The writer computes `seq` and `hash` in the transaction that appends, which holds SQLite's one
  write lock, so no two appends to a job can race for a number.
- **Every record is a kind, and a kind is a Rust type.** SQLite stores `body` as text; the shapes
  are checked where records are made and read. A new kind needs no migration.
- **Lease renewals are records** (FS-206): one every half lease per running attempt, the cheapest
  append drome makes, and what lets a lapse be shown afterwards (FS-207).
- **The chain makes the log checkable without drome.** A missing, reordered or altered row
  breaks it, in the table and in an export read by anything that can hash a line.

**Also weighed.** A table per record type: SQLite would check every shape, at the price of some
twenty tables to migrate and an ordering across them that one `seq` gives for free. No chain:
the triggers and the row count would stand alone, and an export could not be checked on its own.

### Current state beside the log

`job`, `node`, `attempt`, `call`, `question`, `artifact` and `artifact_label` hold each thing's
current state, keyed by `job_id` first. The transaction that appends a record also applies it to
these tables, so state is never behind the log and never ahead of it.

- **They are a cache, not a source.** Every row can be recomputed from the log, which is what
  "Lineage is a view, not a second store" asks of state as well. A component test drops them,
  rebuilds them from the log, and compares; a difference is a bug in the code that applies
  records.
- **Readers read state; recovery reads the log.** Status, reports and the runner's choice of
  what to claim query the state tables. Restart recovery (1.1) and the receipt's figures
  (FS-283) are computed from the log itself.

### Claims

`claim` holds one row per claimed attempt: the runner, the lease's end, and a generation that
increases with each claim. A claim, a renewal and a release each run in `BEGIN IMMEDIATE`: the
row is read and written under the one write lock, which is the compare-and-swap FS-205 needs. A
renewal names the generation it holds, so a runner whose lease lapsed, and whose attempt was
claimed again, is refused (FS-207, FS-352). Each change is also a `lease` record in the log.

### What spans jobs

One table per record in "Spanning jobs, in the same database": `project`, `member`,
`policy_version`, `schedule`, `firing`, `period_spend`, `outside_approval`, `export`,
`dataset_version`, `dataset_item`, `registration` and `erasure`. They are ordinary relational
tables with their own keys. What is history among them — policy versions, firings, dataset
versions, registrations, erasures — is insert-only, under the same triggers as the log; what is
current state, such as a project's members or a period's spend, is updated in the transaction
whose log record caused it.

**The artifact index** outlives any job: an artifact's digest, its project, the job and attempt
that made it, what it is, its labels by dimension and principal, the principals its lineage
reaches — which a declassification lowers out of the labels but not out of the lineage —
whether it was delivered outside drome, and whether it was erased or dropped by retention. Erasure finds a principal's artifacts in it (FS-313, FS-314), a release
query reads it (FS-318), and a reference from a pruned job still resolves through it.

### A finished job leaves the database

A job's log is archived to the store and its rows are pruned **once nothing can reach them**:

- the job is finished — `discharged`, `abandoned`, `failed` or `cancelled`;
- no question of the job is open;
- every retention window it started has closed, so no losing candidate can still be promoted
  (FS-199 to FS-204);
- nothing in the job holds a claim.

Then, in this order:

1. **The export is written into the store** as one artifact: the job's log rows in `seq` order,
   one JSON object per line, each with its `seq`, `kind`, `at`, `claim`, `body`, `prev` and
   `hash`. It is written, synced, and read back to check that its row count and last `hash`
   match the table's.
2. **One transaction** inserts the job's `archived_job` row — its export's digest, the number of
   rows, the last `hash` — and deletes its log and state rows. The artifact index keeps its
   artifacts.

A stop before 2 leaves an export nothing points at, like a stop before publication (FS-87), and
the archive runs again. After 2, receipts, reports and lineage for the job are read from its
export, by the same code that reads the table, with the chain checked on the way.

- **The export's labels** combine every label its records carry, as FS-156 combines what an
  attempt read: the most restrictive confidentiality, the union of use restrictions, and
  `untrusted` if any is. A log names questions, reasons and evidence, which may come from what
  the job read. It holds digests and references, never payloads, so an erasure leaves
  it whole, as it leaves the log whole (6.5).
- **Why the store.** An export is then an artifact like any other: addressed by its digest,
  backed up with the store, readable under its labels, reachable from its project. Files beside
  the database would be a second place with rules of its own.
- **Also weighed.** Pruning at once when a job finishes: the live file smallest, but a late
  answer or a promotion would have to be applied to an export. Not archiving in v0: nothing to
  build now, and a database that grows without bound, with the archive path first exercised
  when it is large.

### Migrations

`schema_version` holds one row per migration applied. Migrations run forward only, each in one
transaction, at start-up, before any runner starts; drome refuses to start on a database newer
than itself. Each is tested on a copy of a database that has run the behaviour tests. A kind
added to the log needs none; a column or table in state or in what spans jobs does, and its
backfill is computed from the log wherever the log holds it.

## How the parts work together

### Publishing an output, step by step

FS-87 requires that an output is readable in full or not at all, and BS-50 stops drome at each
step. There are three:

1. The attempt's output is stored, with its digest, referenced by nothing.
2. The checker runs the contract and appends a check record per check (FS-88).
3. One append records publication, and the artifact becomes readable (FS-83, FS-87).

A stop before 3 leaves an artifact nothing points at; recovery classifies the attempt and, for a
derivation, re-derives. Nothing at step 1 or 2 is readable by any other node.

### An edge, and a replacement

A consumer becomes ready when every artifact it declares is published (FS-134); the readiness
record carries references and digests only (FS-127). When a node is re-derived, its new output
is a new artifact, and the old one stays readable by its own reference (FS-126, FS-137).
Supersession is one record; the staleness component then walks lineage forward, marks every
reader stale (FS-139), and applies each one's policy — `continue`, `discard`, or `re-derive` by
default (FS-141). An identical digest supersedes nothing (FS-142). A reader that has already
acted is never re-derived; it blocks with a question naming the act and its compensation
(FS-143, FS-144).

### Fan-out and the fuse

The runner starts the declared number of attempts of a fanned-out node at once, each in its own
unit, with repetitions of the node's model unless attempt models are declared (FS-168 to
FS-172). Each output that passes the node's contract is a candidate. The fuse node becomes ready
when every attempt has ended — or, in `firstPass` mode, as soon as a candidate passes, when the
rest are cancelled (FS-187, FS-188). The checker runs the fuse's deterministic checks on every
candidate; only if more than one survives does the gateway send the judge a request, with the
candidates structured, attributed, and in a random order that is recorded (FS-179 to FS-185).
Losing candidates stay in the store for the retention window, counted from when the fuse emits,
so that a complaint can promote the runner-up instead of re-deriving the producer (FS-199 to
FS-204).

### A question

A block writes a question to the log and stops the node's unit (FS-210). The question router
offers it along its route: a resolver that differs from the node in context or authority
(FS-214), then the scheduling agent, then a person — except for the base policy's three risk
classes, which go to a person alone (FS-215, FS-216). When a person is on the route, the router
calls the policy's notification channel once, with no more than the question's labels allow
(FS-222, FS-223). Answers arrive only through the surfaces, authenticated (FS-219). The deadline
lives on the durable clock, so an expiry that fell due while drome was down runs once on restart
(FS-228); an approval that expires is denied whatever the declared action (FS-227).

### Admission and the front door

A declaration arrives through a surface, is checked in full — schema, project membership,
policy layers, graph, labels, trust of the checks it names — and is either recorded durably and
acknowledged, or rejected with every reason (FS-243 to FS-251). A job's acceptance contract is
sealed at admission by recording its digest; the checker runs it when the result node publishes,
and a pass discharges the job and cancels what still runs (FS-258 to FS-263). A failure
re-derives the result node with what failed as evidence, unless it would only repeat a
rejected digest or the node has acted, when a person decides (FS-362 to FS-364). The job's
budget and deadline are checked before every call, across all its nodes (FS-264, FS-265); when
either runs out first, the job is abandoned and delivers its best result, marked not
accepted (FS-266, FS-267). A re-application is admitted the same way, and the difference between the two
declarations is applied only to what has not happened (FS-274 to FS-279); a node that has
acted is not changed by it (FS-365).

### Schedules

The scheduler of schedules reads the database on the durable clock. Each firing that
passes its overlap, missed-firing and period-budget rules is submitted to admission as a new job,
with references resolved at that firing (FS-289); each that does not is recorded with why
(FS-293). A schedule declared by the scheduling agent waits for a person's approval before its
first firing (FS-295).

### Caches per project

The gateway keys every cache it controls by project as well as by content, so no request is
served from another project's entry (FS-309). Decided by the owner, 2026-09-21: a request's
principal, for caching, is its job's project; parties that must not share a cache are put in
projects of their own. The test runs under saturation as well as idle, because contention is
not a defence (FS-310).

**Servers drome does not control.** A hosted model, or someone else's inference server on the
LAN, has a prefix cache of its own. Decided by the owner, 2026-09-23, per registered server,
in this order:

1. **A cache namespace, where the server honours one.** The gateway passes the project as that
   namespace.
2. **Otherwise, a salted prefix.** Every request starts with a short inert block naming the
   project. Prefix caches key on the token prefix, and implementations that chain block hashes
   derive every later block's key from the earlier ones, so no block of one project's request
   can match another's. This is isolation by construction, on any server, and it costs a few
   fresh input tokens per request while leaving reuse within the project intact.
3. **Or its own credential per project**, where the provider scopes caches to a key or an
   organisation, or **its own instance per project** for a server on drome's own network. Both
   isolate outside drome; both cost more to run.
4. **Or prefix reuse disabled for that server**, the strictest setting, for a server whose
   caching drome cannot reason about. It pays the full price for re-read context, which is the
   largest line on the bill, so it is a choice made deliberately rather than by default.

Which applies is recorded when the server is registered. **What this rests on:** 1 and 3 are
another party's claim about its own isolation, which drome cannot verify from outside; 2 needs
only that the server keys its cache on the content it is sent. Labels bound all four anyway —
content a project's labels keep local never reaches such a server at all (FS-160, FS-311), so
what is at stake here is whether two projects' shareable content may meet in one cache.

### A history that only grows

An append is an act: an effect node declared for the Dataset makes it, it passes the gate, and it
is keyed by its call id so that it happens once (FS-320, FS-324). drome publishes a new version
that holds the old one's items and the new ones; nothing is rewritten, and a correction is an
item naming what it supersedes (FS-321). Readers are pinned to the version they were admitted
with, like any reference (FS-323). An appended item's labels are computed from what its attempt
read, so a Dataset declared public cannot make private content public (FS-322). This is the
store's content-addressed tree used as ALT-3's series: a version is a list of digests.

### Erasure

The store holds payloads; the log holds digests and references. Erasing a principal deletes
from the store every artifact that still carries that principal's label, stops at artifacts a
declassify node released, and appends an erasure record (FS-313 to FS-317). Resolving an erased
reference returns the erasure record, and lineage still names the artifact, its digest and its
labels. This is why payloads are held by reference throughout: the append-only record never has
to be rewritten.

## What `full` isolation is

FS-52 makes drome report isolation as `full` or `partial`, and FS-53 lets policy refuse
`partial`. `full` is every one of:

- its own process, mount, network, IPC and user namespaces, with the attempt unprivileged;
- a root filesystem the attempt cannot write, except its own working directory;
- no host devices, and no socket of drome's host services but the attempt's own ("The unit
  protocol");
- a seccomp profile that denies what the runtime does not need;
- memory, CPU and process limits, so one attempt cannot starve another;
- a network namespace with no interface but loopback, so the attempt's own socket is its only
  way out, to the gateway and the proxy (FS-51).

Anything missing makes it `partial`, and the attempt's record says so. Trust is never isolation
(#177), so nothing about the job's origin changes this.

**As built in area 1.2** (PR #6, 2026-09-25):

- **The user namespace** maps the unit's ids 0 to 65535 onto host ids from 2^30, never drome's
  own. containerd's overlay snapshotter prepares the rootfs for that namespace, through the
  snapshot labels `containerd.io/snapshot/uidmapping` and `gidmapping`, so the image's layers are
  mounted id-mapped and runc can make the unit's mount points.
- **The seccomp profile** allows by default and refuses, with `EPERM`, a listed set of calls no
  unit needs: mounting, new namespaces, keys, kernel modules, the clock, `ptrace`, `bpf`,
  `io_uring` and the like.
- **Under a policy requiring `full`**, when units would start `partial`, no attempt starts, and
  the node is recorded `failed` with a `reason` (FS-53).

## The unit protocol

How what runs in a unit — drome's agent loop, a program, the code in a sandbox — reaches the
gateway and the proxy. Decided by the owner, 2026-09-24, before any code of section 1
([code/PLAN.md](/code/PLAN.md), "The unit protocol is specified before section 1's code"): a
Unix socket per attempt, HTTP/1.1 with JSON bodies over it, and an approval that releases the
unit rather than holding it.

**Meets** 1.1: FS-1, FS-18, FS-19, FS-343; 1.2: FS-28 to FS-38, FS-43, FS-48 to FS-51,
FS-54, FS-55, FS-61, FS-374 to FS-377; 1.3: FS-62, FS-63, FS-72, FS-79; 1.4: FS-83, FS-85, FS-86; 1.5: FS-93,
FS-106, FS-108, FS-110, FS-113, FS-114, FS-119; 4.2: FS-210, FS-212, FS-220.

### The socket

- **One socket per attempt, and nothing else.** drome creates a directory for the attempt on
  its host, holding a socket drome listens on and a file with the attempt's token, and mounts
  it read-only into the unit at `/run/drome/`. The unit's network namespace has loopback and
  no other interface, so there is no route anywhere, and the socket is the unit's only way out.
  The fence holds by absence: there are no filter rules to get wrong (FS-51).
- **What the socket serves is the attempt's, not drome's API.** It answers only the operations
  below, and only for its attempt. Nothing that administers drome — admission, answers, seams —
  is reachable from it, so this socket is not one of "drome's own host services" that `full`
  isolation excludes.
- **A sandbox unit gets a socket of its own**, for the same attempt (FS-49, FS-50). It serves
  reads of the attempt's readable artifacts and nothing else: code a model wrote may read what
  its attempt may read, but it calls no tool and emits nothing, so every call an attempt makes
  still comes from a model response drome recorded (FS-375).
- **Also weighed.** TCP over a veth pair, with drome's gateway and proxy the only addresses
  nftables lets through: it crosses hosts as it is, but the fence would rest on the rules being
  right, and a missing rule is an open network. **What it costs:** a socket does not cross
  hosts, so when units run on a host drome does not (OQ-6), that host needs a relay that serves
  the socket and carries its requests to drome.

### Identity

- **The token is the attempt's identity** (FS-54). drome writes 32 random bytes, hex-encoded,
  to `/run/drome/token` when it creates the unit, and records which attempt it names. Every
  request carries it as `Authorization: Bearer <token>`.
- **It is refused once the attempt has ended**, on every socket (FS-55): drome looks the token
  up before anything else, so an ended identity is refused as ended wherever it is presented.
  A live token presented on another attempt's socket is refused too: token and socket must name
  the same attempt (FS-377). The two refusals carry different codes, so a test can tell them
  apart: `identity-ended` for a token whose attempt has ended, checked first, and
  `identity-elsewhere` for a live token on another attempt's socket.
- **It is not a `Secret`.** It grants nothing the attempt's grants do not, it dies with the
  attempt, and it never enters a model request, since drome, not the loop, builds every request
  (FS-62). No credential for any tool is ever in the unit (FS-61); the proxy attaches those at
  the call (FS-58).

### Messages

HTTP/1.1, JSON bodies, every path under a version prefix, `/v1/`. drome answers each request
once, when what it asked for has happened; it never pushes. It ends an attempt by stopping its
unit (FS-46), so a loop needs no way to be told.

**drome reads the whole of every request before it answers**, even a body it has no use for. On
Linux, a Unix socket closed with bytes of a request unread is reset, and a client can see the
reset before the answer: the cause of area 1.1's intermittent BS-10 (PR #5, 2026-09-25). The loop
also sends each request in one write.

| Request | Who | What drome does |
|---|---|---|
| `GET /v1/attempt` | all | Returns the attempt's identity (FS-54), its node's kind, its declared inputs as references and digests, and, for a program with a checkpoint, whether one exists |
| `POST /v1/model/next` | agent | Assembles the next model request (1.3), checks it against the budget and the labels, records its intent, sends it, keeps its frames, and settles it (1.1). Returns the response: its content, and each tool call in it by index |
| `POST /v1/tool/call` | agent, program | Makes one tool call. An agent names a tool call of a settled response, `{"response": <call id>, "index": n}`; a program gives `{"tool": <name>, "arguments": {...}}`. Returns the call's id and outcome, and for a program its result, inline or as a reference past the spill limit (FS-72) |
| `GET /v1/artifacts/<digest>` | program, sandbox | Reads an artifact the attempt may read (FS-63) |
| `PUT /v1/checkpoint`, `GET /v1/checkpoint` | program | Writes the node's declared checkpoint to the store, and reads the one its previous attempt last wrote (FS-113, FS-114) |
| `POST /v1/output` | agent, program | Hands over the attempt's output. An agent names its final response, `{"response": <call id>}`; a program sends the bytes. drome stores it, referenced by nothing, and the attempt has emitted: publishing is the checker's, outside the unit (FS-83, FS-85, FS-86) |

- **An agent names a call; it never supplies arguments.** The tool calls an agent can make are
  those of a response drome has settled, with the arguments drome recorded. A loop cannot alter
  what the model asked for, and a call in a response that was cut off cannot be made, because
  that response was never settled (FS-19). The intent record's arguments are the model's, by
  construction (FS-343).
- **drome reads the whole response before it makes any call in it.** A `concern` later in the
  response stops an act earlier in it (FS-43); an identical run of calls is stopped at the
  threshold whatever else the response holds (FS-110, FS-95). drome's own tools — `fail`,
  `complain`, `concern`, `remember`, the store's reads, the growth tools — are called the same
  way as any other; the loop does not tell them apart.
- **An agent's output is its final answer**: a response with no tool calls. The loop names it,
  and drome takes its content as the output, so the output too is what the model produced.
- **One request at a time per attempt.** A second request while one is open is refused. The
  loop dispatches a response's calls in order, one at a time, which is the order the log records
  and the loop detector counts.
- **Liveness is not the loop's to report.** The runner watches the unit through containerd,
  within the lease (FS-119); a loop that hangs is ended by the run-time limit (FS-339) or the
  budget (FS-108). There is no heartbeat.

### Outcomes

Every response has an `outcome`. Three let the attempt go on; the other two end it, and the
loop then exits without another request. drome stops the unit either way, and a request after
the end is refused as ended.

| Outcome | Of | Goes on? | Meets |
|---|---|---|---|
| `settled` | a model request or a tool call | yes | FS-2 |
| `refused` | a tool call not granted; the next request carries, as that call's tool message, `{"error": {"code": "refused", "message": …}}`, since a tool message has no error flag of its own | yes | FS-29 to FS-31 |
| `proposed` | a call to a tool under `proposes`: recorded, not made | yes | FS-32, FS-33 |
| `emitted` | an output, handed over | no | FS-83 |
| `ended` | anything else that ends the attempt, with the reason drome recorded: a call that waits for an approval, a concern, `fail`, `complain`, a denied act, a limit or the budget reached, a second overflow, a cancellation | no | FS-12, FS-35, FS-38, FS-44, FS-77, FS-93, FS-106, FS-109, FS-111 |

The loop does nothing with the reason but exit. What an ending means for the node — a class, a
retry, a question — is drome's to decide and record (1.5, 4.2), never the loop's.

An error that is not an outcome — a malformed body, an unknown tool call index, a read outside
the attempt's inputs, a second output — is an HTTP error with a JSON body naming it, and changes
nothing. A read refused under FS-63 is one of these.

### An approval releases the unit

Decided by the owner, 2026-09-24. When an `acts` call must wait for an approval (FS-34), drome
records the question, naming the call's id, its tool and the digest of its arguments, answers
the loop `ended`, and stops the unit, as for any block (FS-35, FS-210).

- **The waiting call has no intent record yet.** An intent record says a call is about to be
  made (FS-1), and this one is not. A stop while it waits is therefore at no crash point: after
  a restart the question is still open and the call still waits, where an intent already
  recorded would put it at P2 and close it `unknown` (FS-6).
- **On an allow, drome makes the call itself**, from those arguments, whose digest the approval
  is bound to (FS-220): intent, invocation, settlement, as for any call (1.1). No model is asked
  again, so the act made is the act approved, and it is made once (FS-34, FS-374).
- **Then a new attempt starts** whose first request carries the answer and the call's settled
  result (FS-212, FS-374). It starts afresh, as every new attempt does (FS-112); the result is what it
  reads.
- **The attempt that asked has ended `blocked`** (FS-35): not failed, so it has no class, and
  nothing retries or escalates it.
- **Anything but an allow** closes the call `denied`, and records the attempt that asked
  `failed`, class `policy` (FS-36 to FS-38, FS-92). `blocked` is the one outcome another may
  follow.
- **Also weighed.** Holding the call open, with the unit waiting: the same attempt would carry
  on after the allow, but it would hold its unit, its resources and its lease for as long as a
  person takes, against FS-210, and the model's working state would have to outlast a wait of
  hours.

### Versions

- **The loop is built with drome**, from the same workspace, and shipped in the agent unit's
  image, so the loop and drome always speak the same version.
- **Programs are built elsewhere**, so drome serves every version it has shipped until one is
  retired, and a request under a version it does not serve gets an error listing the versions
  it does (FS-376). A change that breaks a request adds a version; adding a field does not.
- **Also weighed.** Negotiating a version in `GET /v1/attempt`: one more exchange for nothing
  the path does not already say.

## drome's API, from area 1.1

What the surfaces speak to drome, and what drome speaks to the models and tools it calls, as
far as area 1.1 needs them. Decided by the owner, 2026-09-24, before the test session of area
1.1 writes its steps, so that the steps are written against an interface the owner chose rather
than one the tests invent ([code/PLAN.md](/code/PLAN.md), "An API from the first area, growing
by section"): a Unix socket gated by group, one apply endpoint, OpenAI chat completions to
models, and MCP's Streamable HTTP to tools. Each later area adds what its scenarios need, here,
before its test session starts; the front door arrives with section 5.

**Meets** 1.1: FS-1 to FS-24, FS-343, FS-378, FS-379; 1.2: FS-25, FS-27, FS-49, FS-58, FS-341; 5.1: FS-243 to
FS-245.

### Where it listens

- **A Unix socket on drome's host**, `/run/drome/api.sock`, mode `0660`, group `drome`. Who may
  call is who is in the group; the kernel names each caller by its peer credentials, so there is
  no token to issue, store or leak, and nothing listens on a network before admission and
  authentication exist (5.1, 6.1; FS-379). The caller's user is recorded wherever the log records who
  acted, such as a cancellation (FS-12).
- **It is never inside a unit.** An attempt's socket (see "The unit protocol") is a separate
  file under drome's state directory, mounted alone; `api.sock` is mounted into nothing.
- **Also weighed.** TCP on the loopback with a bearer token read from a file: closer to the
  front door, but a token to manage now, and any process that reads it holds the seams.

### Shape

HTTP/1.1 with JSON bodies, as the unit protocol is, under `/v0/`: the API is drome/v0, like
[SCHEMA.yaml](SCHEMA.yaml), and changes with it until v1. An error is an HTTP status and a body
`{"error": <code>, "reasons": [...]}` that lists every reason, not the first (FS-245).

| Request | Client | What drome does |
|---|---|---|
| `GET /v0/build` | `build()` | drome's version, whether this build holds the seams (`test-seams`), and the areas it has built, which is what it enforces ("What a manifest may carry early") |
| `POST /v0/apply` | `apply(manifests)` | Takes one or more manifests, YAML or JSON, and admits each by its kind: a `Job` is admitted and gets its id; any other kind — `Tool`, `Model`, `Policy`, `Secret` — is registered with a new version. Answers per object: admitted or registered, with its name and version, or refused, with every reason. Each object is admitted or refused on its own, and the answer lists them in order: `{"objects": [{"kind", "name", "version", "outcome": "admitted" \| "registered" \| "refused", "job": <id, for an admitted Job>, "reasons": [...]}]}`. What a manifest may carry before its area is built is below |
| `POST /v0/jobs/<job>/cancel` | `cancel(job)` | Records the job's cancellation (FS-12) |
| `GET /v0/jobs/<job>` | `job(job)` | The job's current state, from the state tables: its outcome; each node's recorded kind, state and outcome; each attempt's outcome and what it replaces; each open question, whom it is addressed to and what it names |
| `GET /v0/jobs/<job>/log?after=<seq>` | `log(job, after=0)` | The job's log records after `seq`, in order, each as the table holds it: `seq`, `kind`, `at`, `claim`, `body`, `prev`, `hash`. Everything else a test asserts about the log is read from here |
| `GET /v0/artifacts/<digest>` | `artifact(digest)` | The artifact's bytes, if a client may read it: a published output, or what a record of the caller's job references — a call's arguments, its settled output, a response as it arrived, what a `read` names. An output not published is never served, emitted or not (FS-8, FS-83) |
| `GET /v0/jobs/<job>/calls/<call>/detail` | `detail(job, call)` | The execution detail the call's catalogue entry references, fetched from the host that holds it (FS-24) |

**Seams**, under `/v0/seams/`, reached as `client.seams.<name>(…)`. A test build honours them; a
release build refuses each one with `{"error": "seam-refused", "operation": <name>}` and
appends nothing (FS-341). The names are FS-341's operations, as BS-253 lists them. Area 1.1
needs two:

| Request | Client | What it does |
|---|---|---|
| `POST /v0/seams/crash-point` | `crash_point(job, node, target, point, nth=1, after_chunks=None)` | Arms a stop: when the `nth` call of `node` to `target` — a tool or a model — reaches `point`, `P1` to `P4`, drome exits at once, with status 3 and no clean-up. With `after_chunks`, at `P3` of a model request, it exits once that many chunks of the response have arrived (FS-18). `job` is the job's manifest name, so a stop can be armed before the job is applied |
| `POST /v0/seams/refuse-appends` | `refuse_appends(job)` | Makes the job's log refuse every append from now on (FS-13) |

Every seam is `POST /v0/seams/<operation>`, named as FS-341 names it — `crash-point`,
`hold-attempt`, `hold-check`, `hold-fuse`, `hold-acceptance`, `set-clock`, `runtime-profile`, `refuse-appends`,
`stop-renewals`, `host-unavailable`, `redeliver` — and reached as `client.seams.<operation>` with `_` for `-`;
an area that needs a seam specifies its body. A seam names a job by its id, as every other
operation does. `crash_point` alone also takes the
job's manifest name, since a stop is often armed before the job exists.

### What a manifest may carry early

SCHEMA.yaml describes the whole language, so it requires of every job fields whose meaning is
built later: `accepts`, `budget` and `result` (section 5), and each node's `output` contract
(1.4). Decided by the owner, 2026-09-24:

- **A field the schema requires is accepted in every area, recorded as declared, and enforced
  from its own area on.** Until then drome does nothing with it: a job whose acceptance
  contract is not yet built stays `running` after its result node ends. `GET /v0/build` names
  the areas built, so what is not yet enforced is never hidden.
- **A field the schema makes optional is refused, naming it, while its area is not built**, as
  [code/PLAN.md](/code/PLAN.md) decided: an option drome cannot honour yet is never accepted
  and ignored.
- **In area 1.1** a scenario's job carries the least the schema allows: `accepts: {person:
  true}`, a budget no scenario reaches, `result` naming its one node, and an output contract of
  `strength: schema` with an empty schema; an agent node also carries the `instructions`, the
  `task` and the `model` the schema requires of it. The least is whatever validates against
  SCHEMA.yaml: this list follows the schema, never the other way round.
- **Also weighed.** Making those fields optional until their area: the schema would describe
  the build rather than the language, and each area would tighten it again.

### The log's records, as area 1.1 reads them

"The database" leaves column lists to the code; the body of a record is not a column list,
since the tests read it. Each record's `body` holds the fields below, as canonical JSON. A digest
is 64 lowercase hex characters and is also the artifact's reference (FS-124). Ids — of jobs,
nodes' attempts and calls — are drome's, made of ASCII letters, digits and `-`, so that they
serve as containerd ids too; a test resolves its aliases, such as `"c1"`, from these records
and never assumes an id. Later areas add kinds and fields; a field is never renamed or removed
within v0 without the area that changes it saying so.

| `kind` | `body` | Meets |
|---|---|---|
| `admitted` | `declaration` (digest of the manifest as admitted), the job's `name` and `version`, `nodes`: each node's `name`, recorded `kind` (`derivation` or `effect`), and its `model` and `tools` resolved to exact versions | FS-27, FS-248 |
| `cancelled` | `by`: the caller's user | FS-12 |
| `attempt-started` | `attempt`, `node`, `replaces` (an attempt or null), `identity` (`job`, `jobVersion`, `node`, `attempt`, `policyVersion`), `model` (or null), `isolation` (`full` or `partial`) | FS-17, FS-52, FS-54 |
| `attempt-ended` | `attempt`, `outcome` (`success`, `failed`, `interrupted`, `stalled`, `unknown`, `cancelled`, `blocked`), `class` and `classSource` when failed, `evidence` (digests) | FS-16, FS-90, FS-91 |
| `intent` | `call`, `attempt`, `identity` (its `policyVersion` is `<name>@<version>`, and `base@1` for a job that declares no policy, which runs under the base policy), `target` (`kind`: `tool` or `model`; `name`; `version`), `class` for a tool, `compensation` for an `acts` tool (`{"tool": <name>, "version": <n>}`, or `"none"`), `secret` (`name`, `version`) or null, `arguments` (digest), and for an agent's call `from` (`response`, the call id of the model request, and `index`, the tool call's place in it) | FS-1, FS-42, FS-54, FS-60, FS-343 |
| `settlement` | `call`, `output` (digest); for a model request also `costUsd` (area 1.5), `tokensIn` and `tokensOut` (area 5.6); for a call of a started Tool with `stateMiB` also `stateBytes` (area 10.3) | FS-2, FS-108, FS-283, FS-839 |
| `closing` | `call`, `outcome` (`unknown`, `interrupted`, `refused`, `denied`), `reason` | FS-6, FS-14, FS-30, FS-37 |
| `catalogue` | `call`, `ref` (opaque), `digest`, `host`, `labels` | FS-20, FS-23, FS-24 |
| `response` | `call`, `content` (digest of the response's bytes exactly as they arrived on the wire, server-sent events and all, up to where drome stopped reading), `error` (true for a response cut off or refused) | FS-18, FS-62 |
| `read` | `attempt`, `artifact` (digest), `as` (`input`, `call-output` or `answer`) | FS-10, FS-64 |
| `node` | `node`, `state` (`admitted`, `running`, `blocked`, `stale`, or an outcome), `outcome` or null | FS-7 |
| `question` | `question`, `node`, `addressedTo` (`resolver`, `scheduler` or `person`), `raisedBy`, `needed`, `why`, `options`, `waiting` (nodes), `route`, `deadline`, `onExpiry`, `names` (`call`, `tool`, when it is about one) | FS-22, FS-209, FS-342 |
| `answer` | `question`, `answer`, `by` (`kind`, `identity`), `digest` for an approval | FS-218, FS-220 |
| `emitted` | `attempt`, `output` (digest): the attempt handed over its output, stored and referenced by nothing, not readable (publication step 1) | FS-83, FS-86 |

**`client.job(job)`** returns the same facts as current state: `{"job", "state", "outcome",
"nodes": {<name>: {"kind", "state", "outcome", "attempts": [{"attempt", "outcome", "class",
"replaces"}], "questions": [{"question", "addressedTo", "names", "open"}]}}}`. Every value in it
can be recomputed from the log ("Current state beside the log").

### Starting and restarting drome

- **`drome serve --state <dir>`** runs drome over a state directory that holds its database,
  its store and its attempts' directories, listening on `/run/drome/api.sock` or `--socket`.
- **The binary is `drome`**, from the workspace package of that name in `code/`. The test build
  is `cargo build -p drome --features test-seams`; the behaviour tests run it, from
  `code/target/debug/drome` unless `DROME_BIN` names another, over a state directory and a
  socket of their own.
- **drome runs as an ordinary user**, in the groups `containerd` and `drome`, never as root.
  Decided by the owner, 2026-09-24, when the test session found that a member of `containerd`
  can neither mount an image on the client side nor write under `/run/containerd`. drome needs
  neither: a unit's namespaces, its network namespace with loopback alone, its mounts — the
  read-only attempt directory among them — its seccomp profile and its limits are all in the
  OCI spec drome hands containerd, whose shim, running as root, applies them; drome's FIFOs
  and state live in its own state directory. So the tests can start, stop and crash drome as
  the user they run as, and drome holds nothing beyond what the `containerd` group grants.
  **Also weighed.** drome as a root service: nothing to work around, but a test could no longer
  start or crash it without a root helper, and drome would hold all of root.
- **A restart is the same command over the same directory.** Recovery (1.1) runs before the
  socket accepts a request, so the first answer after a restart already reflects it (FS-378). A test
  that stopped drome at a crash point runs `drome serve` again and then asserts.
- **What recovery does with an attempt that was running.** Decided in area 1.1's build and
  recorded here, 2026-09-24:
  - **A call open at the stop** — intent recorded, neither settled nor closed: P2 or P3 — is
    closed as 1.1 says (FS-6, FS-14), and a derivation's attempt is `interrupted` and re-derived
    as a new attempt (FS-16, FS-17); an effect node blocks for a person (FS-21, FS-22).
  - **No call open at the stop** — P1, P4, or between calls — and the attempt **goes on as the
    same attempt, in a new unit**. Its loop asks for the next model response and is given the
    unfinished one; a call already made is answered from the log and never made again. That is
    how a step stopped at P1 runs once (FS-4) and a node stopped at P4 continues from the
    settled output (FS-10). The old unit is gone; nothing inside it is resumed.
  - **A response still streaming** is appended, as it arrives, to a file beside the call's
    execution detail; recovery stores what is there as the `response` record's content, marked
    as an error (FS-18).
  - **A unit that stops while drome runs** is recorded `stalled` within the lease (FS-119),
    built with area 1.2 ("drome's API, from area 1.2", "Units"); what follows is area 1.5's.
  - **A stop by `SIGTERM` leaves its attempts to recovery.** drome marks that it is stopping
    before it removes its units, so the units' ending is not taken for their death, and the next
    start recovers those attempts as above.
- **A unit is created under one containerd lease.** Its rootfs snapshot is prepared and its
  container created while one lease holds them, as containerd's own client does: between the two,
  nothing else references the new snapshot, and the garbage collection any removal starts would
  delete it. Found as area 1.1's restart stall (PR #5, 2026-09-25).
- **Two dromes importing one agent image at once both succeed.** A content write containerd
  refuses as `Unavailable`, because another writer holds its ref, backs off from 10 ms, doubling
  to 1 s, and tries again, as containerd's own client does; the content is then usually there,
  and drome only adds its labels. It gives up after 2 minutes with containerd's error, so a
  writer stuck holding the ref cannot hang start-up for ever (PR #10, 2026-09-25).
- **What an earlier run left is cleaned up without holding anyone up.** At a start, drome lists
  the units a run of the same `drome.instance` left before starting anything, and removes them in
  the background while its attempts start; the lease above is what makes that safe. Removing a
  unit removes all of it: its task, killed first, even one stuck mid-creation in a `runc init`
  that never finished, with its shim, its snapshot and its cgroup, then its container. A drome
  hard-killed while it creates a unit, or while a unit runs, leaves nothing of that run in
  containerd once the next start's cleanup has finished, which a coder's test shows (OQ-20).
- **A unit's own output is kept.** When a unit stops before its attempt ends, drome's log holds
  what the unit wrote, stdout and stderr; the loop says when it starts and when its attempt ends.

### The Python client

- **The package is `drome`**, in `code/python/`: `drome.manifests`, the classes generated from
  SCHEMA.yaml, and `drome.Client(socket="/run/drome/api.sock")`, with the methods in the tables
  above. It validates and defaults nothing (FS-244): a refusal is raised as
  `drome.Refused`, carrying drome's reasons, and a socket nobody answers as
  `drome.NotReachable`. `apply()` is the exception: it returns each object's answer, since a
  refused object is an answer about that object, not a failure of the call.
- **The behaviour tests import it before it exists.** They are written at step 2, before any
  code, so until the implementing session writes the client, every scenario fails because
  `drome` cannot be imported or reached, which is the failure step 2 asks for.

### Models: the gateway speaks OpenAI chat completions

- **A `Model`'s `endpoint` is the base URL** of an OpenAI-compatible server. The gateway sends
  `POST <endpoint>/chat/completions` with `stream: true`, the granted tools as `tools` function
  definitions, and reads server-sent events until `data: [DONE]`. Ollama, llama.cpp and vLLM
  speak it, as do OpenRouter and Groq. The request's `model` is the Model's declared `model`,
  never its name (area 1.6, OQ-26).
- **What the gateway reads from the wire.** A stream that closes before a `finish_reason` and
  `[DONE]` is cut off, and is kept as an error response (FS-18). A rejection with the error code
  `context_length_exceeded`, or an error `type` `exceed_context_size_error` (llama.cpp's
  server), is a request too long (FS-76; issue #280). A timeout, a `429` or a dropped
  connection is `transient` (FS-92); a certificate drome's host does not trust, or a TLS
  handshake that fails, is `policy` (FS-92, corrected for issue #128).
- **An `https` endpoint is reached over TLS** (FS-433), with rustls and the host's certificates
  ("drome's API, for issues #128 and #129").
- **Other wire formats are adapters** — Anthropic's Messages API, Gemini's — each added when a
  model that needs it is registered, and each its own decision. The first is Claude Code's,
  `endpoint: claude-code:` (area 1.11, OQ-51): "drome's API, from area 1.11".
- **The test model** is an OpenAI-compatible server in `test/doubles/`, scripted by each
  scenario, which records every request it receives.
- **Also weighed.** Anthropic's Messages API first: native for Claude, but spoken by none of the
  local servers, so every local model would need an adapter from the first scenario. Both from
  the start: two adapters before BS-1 passes, and the scenarios of cut-off and overflow doubled.

### Tools: `mcp://` is Streamable HTTP

- **`mcp://host:port/path` is MCP's Streamable HTTP transport** at `http://host:port/path`. The
  proxy calls `tools/call` on it. A form with TLS gets its own scheme when a tool needs one.
- **The idempotency key travels in the request's `_meta`**, as `drome/idempotencyKey`, holding
  the call's id (FS-11): a tool's code sees `_meta`, and never sees the HTTP headers its SDK
  handled.
- **A credential travels as `Authorization: Bearer <value>`** on requests to the endpoint of the
  tool whose manifest names it, and to no other (FS-58, FS-59).
- **A server's annotations are read and ignored for the class** (FS-25): the class is the
  manifest's.
- **A `sandbox` tool is not MCP.** Its manifest names an image and a command (FS-49), and each
  call to it is one containerd exec in the attempt's sandbox unit, whose exec id is the call's
  id. drome's containers live in the containerd namespace `drome` and carry the labels
  `drome.job`, `drome.node`, `drome.attempt` and `drome.role` (`agent`, `program` or
  `sandbox`), and `drome.instance`, naming the drome that made them, so that a restart removes
  what an earlier run of the same drome left and nothing of another drome sharing the
  namespace. So a test counts a sandbox tool's invocations from containerd's events — exec
  starts for that id — outside the fence and independent of drome's log, which is what is
  under test. Decided by the owner, 2026-09-24.
- **A sandbox call's input is its arguments, as one JSON object on the exec's stdin**, which
  drome then closes, through containerd (`CloseIO`), since the shim holds its own end of the
  pipe and closing drome's end alone never ends the input; **its output is everything the command
  writes to stdout**, which comes back through a FIFO of its own, apart from stderr's, since with
  `file://` outputs the shim writes stderr into the stdout file (PR #5). A non-zero exit
  makes the result an error, with stderr kept as its detail. So "the arguments the tool
  received" (FS-343) are the bytes on stdin, which a test tool can echo. Decided by the owner,
  2026-09-24, from the test session's pull request.
- **The test tools** are Streamable HTTP servers in `test/doubles/`, which record every
  invocation — its arguments, its key, its credential — and read the job log through the API at
  each one (FS-1).
- **Also weighed.** For a sandbox tool, counting invocations from drome's own records: circular,
  since at P3 the tool has run and the log may not say so. For an MCP tool, stdio, with drome
  starting the tool's server: the server would run on
  drome's host, with drome's privileges, beside the credentials the proxy holds.

## drome's API, from area 1.2

What area 1.2's tests need beyond area 1.1's, specified before its test session as the plan asks.
Decided by the owner, 2026-09-24, from the review of area 1.2 before step 0: approvals answered by
a person through the API, the host layout of an attempt's directory and the unit's image as what
a test may inspect, and FS-119 built with this area.

**Meets** 1.2: FS-25 to FS-61, FS-341, FS-374 to FS-377; 1.5: FS-119.

### Answering an approval

Question routing is area 4.2's. Until it is built, an approval question (FS-35) is addressed to
the people the job's policy names as `approvers` ([SCHEMA.yaml](SCHEMA.yaml)), and answered
through the API:

| Request | Client | What drome does |
|---|---|---|
| `POST /v0/jobs/<job>/questions/<question>/answer` | `answer(job, question, answer, note=None)` | Records an `answer` from the caller, if the caller is one of the policy's approvers; refuses anyone else, and records nothing |

- **Only `allow` allows.** The body is `{"answer": "allow" \| "deny", "note": ...}`. Anything else
  denies the call (FS-36), in four ways a test can make:
  - **`deny`**, answered;
  - **a malformed answer**: a body drome cannot read as `allow` or `deny`, recorded as it came;
  - **an error**: an answer request cut off before drome has its whole body — the connection
    dropped mid-body — recorded as an answer of kind `error`;
  - **no answerer configured**: `approvers` absent or empty, and the call is denied as soon as
    it would wait, with the reason `no answerer configured`.
- **The note never reaches a model** (FS-81), and the answer is bound to the digest of the
  call's arguments (FS-220), which the question names.
- **Nothing tells the approver yet.** They see open questions in `job()`, as the tests do. The
  notification that reaches a person (FS-222, through the policy's channel, FS-354) and a
  question's deadline (4.3) come with their areas; until then an act waiting for approval waits
  until someone looks.

### Units

Unit control ships in every build (see "Test seams"):

| Request | Client | What drome does |
|---|---|---|
| `GET /v0/jobs/<job>/units` | `units(job)` | Every unit drome started for the job: its id, its attempt, its role (`agent`, `program`, `sandbox`), its image's digest, and its state as containerd reports it — `running`, `stopped` or `removed` |
| `POST /v0/units/<unit>/kill` | `kill_unit(unit)` | Kills the unit's task, as if it had died (FS-46, FS-119) |

**A dead unit ends its attempt.** When a unit stops while drome runs, its attempt is recorded
`stalled` no later than the policy's lease after (FS-119), and a question or recovery follows as
area 1.5 says (FS-120 to FS-123). FS-119 is built with area 1.2, because the fence's scenarios
end attempts by killing units (BS-26); what follows a stall stays area 1.5's. As built: the stall
is recorded as soon as containerd reports the unit gone, within any lease, and until area 1.5
leaves the node as it was. A program that exits without handing over an output stalls the same
way.

**`units()` covers the units this run of drome started**, and an attempt's token is known to the
run that made it: after a restart, an earlier run's token is refused as `identity-unknown`, beside
`identity-ended` and `identity-elsewhere` (the unit protocol, "Identity").

### Where an attempt's directory is

An attempt's directory is `<state>/attempts/<attempt>/` on drome's host, holding `drome.sock`
and `token`, and is removed when the attempt ends. That is where a test presents a credential
on a given attempt's socket (BS-33, BS-308): the tests run as the user drome runs as, so they may
read and connect there, as nothing inside another unit can.

**A sandbox unit's directory** is `<state>/sandboxes/<attempt>/`, holding its own socket and a
token of its own for the same attempt, mounted at `/run/drome` in the sandbox. A token is refused
on any socket but the one it was made for. Tool calls and outputs through a sandbox's socket are
refused `sandbox-refused` (403), and a read answers `not-readable` until declared inputs exist
(area 2.1, BS-311).

### What is inside an agent's unit

What an agent's unit holds (FS-48) is what its image holds, plus its attempt directory: the
root is read-only, and the attempt directory is the only path it can write. A test reads the
image's files through containerd's content store, by the digest `units()` gives, and the
attempt directory on the host. Nothing inside the unit can list itself — it holds only the loop.

### The seams area 1.2 adds

| Request | Client | What it does |
|---|---|---|
| `POST /v0/seams/runtime-profile` | `runtime_profile(without)` | Starts every unit from now on without one isolation feature — `user-namespace`, `seccomp`, `read-only-root`, `limits` — so that its attempt is recorded `partial` (FS-52, FS-53). **Test build only** |

### drome's own tools, as a model sees them

A model sees drome's own tools as function definitions beside its granted tools, named with the
prefix `drome_`: `drome_fail`, `drome_complain`, `drome_concern` and `drome_remember`, and the
store's reads and the growth tools as their areas name them. Each area specifies the arguments
of the tools it builds; area 1.2 builds one:

- **`drome_concern`**, with `call` — the model's own tool-call id of a call in the same response,
  since a model never sees drome's call ids — and `reason` (FS-43, FS-44).

### Records area 1.2 adds

| `kind` | `body` | Meets |
|---|---|---|
| `proposed` | `attempt`, `call`, `tool`, `arguments` (digest), `from` | FS-32, FS-33 |
| `closing`, of a call with no intent | as in 1.1, and `target` and `from`, since no intent names them | FS-30, FS-37 |
| `question`, for an approval | as in 1.1, with `names` holding `call`, `tool` and `arguments` (digest) | FS-35, FS-220 |
| `answer` | as in 1.1; `answer` is what came, `by.kind` is `person` or `error` | FS-36, FS-218 |
| `attempt-ended` | as in 1.1; `stalled` for a dead unit | FS-119 |

As built (PR #6), with fields added and none renamed: `admitted` carries the job's `policy`
(`name@version`, `base@1` for none); a `question` carries the `attempt` that raised it and `from`,
the tool call of the response it names, and an approval's or a concern's question is named
`<call>-q`, and a concern naming no call `<attempt>-concern`; an answer to a concern's question,
either name, starts the node's next attempt as an answer to `<attempt>-q` does (from area 4.7, a
concern naming no call is refused, FS-505, so only `<call>-q` remains) (FS-212; stated
2026-10-27, test/examples/FINDINGS.md F17, issue #178, where as built only `<attempt>-q` did); a `closing` of
a call with no intent also carries `attempt` and `arguments`; an
`answer` carries its `note`, and an answer cut off mid-body has `answer` null and `by.kind`
`error`; a `node` record may carry a `reason`. A concern is addressed to a person and names the
call it stops with its arguments' digest; the `drome_concern` call leaves no record of its own.

**Calls drome did not make are in the call table too** — refused, proposed, waiting for an
approval — so call ids stay unique and a loop that asks again after a restart is told what
happened. A waiting call gets its intent when it is allowed, and if drome stops between the
allow and the intent, recovery makes the call.

**After an allow**, the new attempt names the attempt that asked as the one it replaces, starts
afresh (FS-112), and its first request carries a user message with the approved call's arguments
and result, recorded as a `read` of the result as `call-output` (FS-374).

**Pre-approval's count** (FS-39) is taken from the log: the attempt's `acts` calls that no
approval question names.

**Answering a question that is not an approval** is refused `not-an-approval` (409): answering
those is area 4.2's.

**A policy in area 1.2** may carry `isolation`, `approvers`, `leaseSeconds` and `description`;
every other policy field is refused, naming the area that builds it ("What a manifest may carry
early").

**A program's tool call** returns its result inline, until spilling is built (area 1.3).

### The release build

FS-341 is shown on the build that ships: `cargo build -p drome --release`, at
`code/target/release/drome`, or where `DROME_RELEASE_BIN` names. CI builds it beside the test
build, and BS-253 runs it.

## drome's API, from area 1.3

What area 1.3's tests need, specified before its test session. Decided by the owner,
2026-09-25, at the review of area 1.3: area 1.3 is built before inputs exist, with its
input-bound scenarios in area 2.1 (BS-37, BS-313); a minimal Skill; a token count estimated from
bytes; summaries made by the node's own model; proposable tools shown, marked as proposals only.

**Meets** 1.3: FS-62 to FS-81, FS-344, FS-380; 1.2: FS-28.

### How a request is laid out

A model request is an OpenAI chat completion (see "Models"). Its messages, in FS-65's order:

1. **The one `system` message** (FS-416): drome's cache marker when the Model's step has one
   (area 6.3), then the instructions, then each skill's text in the order the node names them,
   separated by a blank line. Corrected 2026-10-19, issue #111: each was a `system` message of its
   own, and chat templates accept one, first. From area 1.7 (OQ-29) it also tells the model who it
   is: the Model line after the marker, and for a member of a conversation the agora line last
   ("drome's API, from area 1.7").
2. **The task**, as a `user` message.
3. **The inputs**, from area 2.1, one `user` message each, naming the input and its reference,
   and holding its content when it fits ("drome's API, from area 2.1").
4. **What the attempt remembered** (FS-79), as one `user` message beginning
   `drome: remembered`, holding every note saved so far.
5. **The working history**: the model's responses as `assistant` messages with their tool calls,
   and each call's result as its `tool` message; a summary stands in for the range it replaced.

From area 1.10 (FS-506, OQ-45), the `user` messages of 2 to 4, and every `user` message drome
adds after them, are sent as one: "drome's API, from area 1.10".

The instructions, the skills and the task are the node's fixed parts: never pruned (FS-69), and
together within the budget or the job is refused (FS-344). The tools a request carries are the
granted ones, drome's own, and those the node may propose, each of the last with a description
beginning `Proposal only: drome records the call and does not make it.` (FS-380).

### How drome counts tokens

- **One token per 3 bytes**, rounded up, of the request's body as UTF-8, whatever the model. It
  over-counts most text, so a request that fits drome's count almost always fits the model; one
  that does not is FS-76 and FS-77's. It is the count FS-66, FS-78 and FS-344 mean by "as the
  gateway counts them", and a test computes the same number.
- **The count is recorded** on each model request's intent, as `tokens`. The budget an attempt
  runs with is recorded on its `attempt-started`, as `budget`, with `auto` resolved (FS-67).
- **Spend is priced from what the server reports** — its `usage` — by the Model's `price`; a
  response with no usage is priced from drome's count of the request and of the text the model
  produced: its content, its reasoning and its tool calls' arguments, never the stream's framing
  (FS-418).
- **Every request asks for usage**, `"stream_options": {"include_usage": true}` (FS-417), which
  OpenAI-compatible servers answer with one more chunk, before `data: [DONE]`, holding `usage`
  and no choice. Corrected 2026-10-19, issue #112.

### What a tool's result is, in a request

For the context, **a tool's result is the text of its content, its text parts joined**: that is
what a `tool` message carries, what a result's size in tokens is counted over, and what spilling
cuts — the spill limit, the head and the tail are over that text's UTF-8 bytes, and the spill
reference resolves in the store to exactly that text. The call's stored output, whose digest its
settlement records (FS-2), stays the whole MCP result. Decided by the owner, 2026-09-25, from
area 1.3's test session.

### Pruning, summaries and spilling

- **Pruning** removes tool results, oldest first, each call with its result (FS-70, FS-71).
- **A summary** is made only when no tool result is left to remove. It is a model request of its
  own, to the node's own model: a `system` message beginning `drome: summarise`, then one `user`
  message holding the range of the working history to summarise as text, the transcript of the
  steps it replaces (issue #281: a chat template such as Qwen3.5's refuses a request with no
  `user` message). Its intent carries `purpose: summary` (a step's carries
  `purpose: step`); its settled output is the summary, which later requests carry as one
  `assistant` message beginning `drome: summary of earlier steps:` in place of the range (FS-75).
- **A result larger than the policy's spill limit** enters as its tool message holding
  `{"spilled": {"reference": <digest>, "bytes": <size>, "head": <first bytes>, "tail": <last
  bytes>}}`, the head and tail being the policy's sizes; the reference resolves in the store to
  the whole result (FS-72, FS-73).
- **An overflow** — the model answers `context_length_exceeded`, or llama.cpp's
  `exceed_context_size_error` — is compacted and sent once more, only if compaction changed the
  request (FS-76); a second fails the attempt `capability`, source `structural` (FS-77).
- **The budget warning** is a `user` message ending the first request past the policy's warning
  fraction: `drome: budget warning: this request is <n> of <budget> tokens; earlier tool results
  will be removed first. Save what you need with drome_remember.` (FS-78).

### drome's own tools area 1.3 builds

- **`drome_remember`**, with `note`: the note is kept for the rest of the attempt, in every later
  request (FS-79), and in no other attempt (FS-80).
- **`drome_read`**, with `reference`, a digest: the artifact's content, if the attempt may read it
  — a spilled result of its own now, its declared inputs from area 2.1 — and otherwise the error
  result `{"error": {"code": "not-readable"}}` (FS-63).

### What a manifest may carry in area 1.3

A policy may also carry `context` — `defaultBudget`, `warnFraction`, `spill` — and a node its
`context` budget, `skills` and `proposes`, beside what area 1.2 accepts ("What a manifest may
carry early").

### Rebuilding a request

| Request | Client | What drome does |
|---|---|---|
| `GET /v0/jobs/<job>/calls/<call>/request` | `rebuild(job, call)` | The model request of `call` as drome sent it, byte for byte, rebuilt from the log and the store (FS-62). An ordinary operation, in every build |

### Records area 1.3 adds

| `kind` | `body` | Meets |
|---|---|---|
| `intent`, of a model request | as in 1.1, with `tokens` and `purpose` (`step` or `summary`) | FS-66, FS-75 |
| `attempt-started` | as in 1.1, with `budget` | FS-67 |

**As built in area 1.3** (PR #12, 2026-09-25), where this section left it to the code:

- **A model request's stored output** is `{"content", "message", "finishReason", "error"}`:
  `content` is the response's text, so a summary's stored output is the summary itself (FS-75),
  and a refusal's JSON error body is kept as `error`.
- **A summary request's intent names what it covers**, in `summarises`: the last step response
  of the range it replaces. The latest summary stands in for every round up to that response.
- **The call table has a `purpose` column** (migration 3), from the intent, so recovery and
  assembly tell step requests from summary requests.
- **A budget** is the declared number, or for `auto` the policy's default, else the window
  (FS-67, FS-68). A declared budget larger than the window is refused at admission from area
  1.4's build on (FS-381); until then drome lowers it to the window.
- **FS-344 counts a node's fixed parts as they sit in a request**: the JSON of their messages,
  its bytes divided by 3.
- **The warning counts itself**: it is added when the request carrying it is past the fraction,
  so the warned request is always the first one over; "already warned" is read from earlier step
  requests' sizes in the log (FS-78).
- **After an approval**, the user message about the approved call sits right after the fixed
  parts, before the working history (FS-374).
- **A spilled result is recorded as a `read`** (`call-output`) of the attempt when the request
  carrying it is sent; that record is what makes it readable by `drome_read`, the client and a
  program's `GET /v1/artifacts/<digest>`. A program's tool call past the spill limit returns the
  `{"spilled": …}` form. A sandbox's socket still refuses reads until inputs exist (2.1).
- **Pruning is worked out afresh for each request**, not stored. The results a request keeps are
  always the newest that fit, so a result pruned from one request can return in a later one
  that has room for it, as when a summary has freed space; each request on its own still loses
  the oldest first (FS-70).

## drome's API, from area 1.4

What area 1.4's tests need, specified before its test session. Decided by the owner,
2026-09-25, at the review of area 1.4: a Check reads the output as a file and its stdout is kept;
a check node's evidence is text until it has read artifacts, then their digests.

**Meets** 1.4: FS-82 to FS-89, FS-345, FS-381.

### How an output is checked

- **The contract's checks run in a fixed order** — the schema, then each invariant, then each
  executable check, in the order the contract names them — and the first that does not pass
  ends it: the output is not published, the attempt fails with that check's result as evidence
  (FS-84), and the checks after it are not applied. Every check applied is recorded (FS-88).
- **drome checks the schema itself**, outside every unit. Its record names the check `schema`,
  its version the digest of the schema, and where it ran `drome`.
- **An invariant and an executable check are Check programs** ([SCHEMA.yaml](SCHEMA.yaml),
  `checkSpec`), each run in a unit of its own, fenced as a program's is but with no socket at all:
  it needs nothing from drome. **The output is a read-only file, `/run/drome/output`,** in that
  unit. The exit status is the result — 0 pass, 1 fail, 2 undecided, anything else an error
  (FS-366) — and only a pass passes the contract. **What the check writes to stdout is stored as
  its result's detail**, an artifact, and is the evidence a failed attempt references; stderr goes
  to drome's log. Its record names where it ran: the Check's unit, never the producer's (FS-85).
- **A check node's output** (graph role `check`) is first checked by drome itself, as the check
  `verdict`: a JSON object `{"verdict": "pass" | "fail", "evidence": [...]}` with at least one
  evidence item; each item is the digest of an artifact the node read if it has read any, and
  otherwise a non-empty string (FS-89). Its own contract's checks follow.
- **A node whose output fails its contract** is recorded `failed` until area 1.5, which gives the
  failure its class (`capability`, FS-92) and its recovery.

### Publishing, and stopping in the middle of it

The three steps of "Publishing an output, step by step" are each a seam point:

| Request | Client | What it does |
|---|---|---|
| `POST /v0/seams/crash-point` | `crash_point(job, node, publication_step=n)` | As for P1 to P4, but drome exits just after step `n` of publishing `node`'s output is done: 1 the output stored, 2 the checks recorded, 3 the publication appended (FS-87). **Test build only** |

**The store serves bytes, not outputs** (FS-83). A read by digest is served when a record
the reader may read references that digest; an output's `emitted` record is not one, for anyone
but its producer's attempt, until its `publication` record exists. Bytes that are also readable
under another reference — a tool call's arguments, an input — stay readable through it, since
they reveal nothing that reference had not; what nothing serves before publication is the
output as the node's output: by node, or through a reference only its emission gave. Decided by
the owner, 2026-09-25, from the area 1.4 test session's note.

A read of the output after a restart returns nothing or the whole output with its digest. A stop
after step 1 or 2 leaves the output referenced by nothing; recovery treats the attempt as
"What recovery does" says, and a derivation is re-derived.

### What a unit can reach

The operations of "The unit protocol", "Messages", are the whole of what an attempt can call:
`attempt`, `model/next`, `tool/call` (drome's own tools included), `artifacts`, `checkpoint`
and `output`. None of them publishes an output or records a check (FS-86): only the checker,
outside every unit, does.

**Which of drome's own tools a program is offered.** A program is offered `drome_fail` (FS-93)
and `drome_complain` (FS-106), and reads through `GET /v1/artifacts/<digest>`, under the same
rules as `drome_read`. `drome_read` and `drome_remember` are an agent's: a note kept for later
model requests (FS-79) means nothing to a program, which makes none, and a program already has
its read. Decided by the owner, 2026-09-26, from the area 1.4 build: drome's refusal of those
two to a program, as "not granted", is right.

### Records area 1.4 adds

| `kind` | `body` | Meets |
|---|---|---|
| `check` | `attempt`, `artifact` (the output's digest), `check` (its name), `version`, `result` (`pass`, `fail`, `undecided` or `error`), `detail` (digest of what the check reported), `ranIn` (`drome` or the Check's unit) | FS-84, FS-85, FS-88 |
| `publication` | `attempt`, `node`, `artifact`, `checks` (the `seq` of each `check` record that passed) | FS-83, FS-87 |
| `attempt-ended` | as in 1.1; for a contract failure, `evidence` holds the failed check's `detail` | FS-84 |

**As built in area 1.4** (PR #15, 2026-09-26), where this section left it to the code:

- **An output that is not JSON is checked as a JSON string**, the text of an agent's final
  answer, so the least schema, `{}`, passes every output.
- **A stop at publication step 1 or 2**: a derivation's attempt is recorded `interrupted` and
  re-derived; an effect node's output is checked again as it stands, since a new attempt could
  repeat its acts. Step 3 appends the `publication` and the attempt's end in one append, so a
  stop after it leaves nothing to recover.
- **A `check` record's `version`** is the schema's digest for `schema`, `1` for `verdict`, and
  the Check's version for a Check; `ranIn` is `drome` or the Check's unit id.
- **A Check's unit is in `units()`** with the role `check` and `attempt` null, labelled with the
  attempt it checks, so a restart removes it as it removes the run's other units.
- **A Check runs for at most 600 seconds**; past that its result is `error`. Since area 7.12 a
  Check that declares `maxRunSeconds` runs to that limit instead (FS-737).
- **A contract failure is `failed` with no class** until area 1.5 gives it `capability` (FS-92).
- **Which reads the store serves** is decided per digest, from what references it: a `check`'s
  `detail` and a `publication`'s artifact are served; an `emitted` output is not.

## drome's API, from area 1.5

What area 1.5's tests need, specified before its test session. Decided by the owner,
2026-09-26, at the review of area 1.5: questions are answered through the API until area 4.2; the
classifier is a rule; a task may give only the classes it can know; a timeout is declared per
Model and per Tool.

**Meets** 1.5: FS-90 to FS-123, FS-346, FS-347, FS-382. FS-106 and FS-107 are shown in area 2.1
(BS-64).

### How an attempt's failure is classed

- **The class is recorded in `attempt-ended`**, with `class`, `classSource` and `evidence` as in
  1.1, and `evidenceRecords`: the `seq` of at least one log record that shows the fact (FS-91) —
  the settlement of the request that timed out, the `check` that failed, the `fail` or
  `complain` call's intent, the call the loop detector refused, the denied answer.
- **Structural facts** (FS-92) are what drome itself saw. A model or tool request that has had no
  byte from its server for the Model's or Tool's `timeoutSeconds` (default 300) is abandoned as
  timed out; a response with status 429 is rate-limited; a connection closed before the response
  is whole is dropped. Each is `transient`, as is a unit that fails to start or whose runtime
  fails.
- **A task's reason** (FS-93) is a call to `drome_fail` with `class` — `transient`, `capability`
  or `underspecified` (FS-382) — and `reason`. `upstream` is a call to `drome_complain` with
  `input`, the digest of an input the attempt was given, and `reason` (FS-106).
- **The classifier** (FS-94) is a rule in v0: `capability`.
- **The strictest class wins** (FS-95), so a `drome_fail` beside a fact is recorded, and loses.
- **A unit that ends on its own ends its attempt `failed`.** From area 1.5 on, a program whose
  process exits, whatever its status, without handing over an output has failed, and is
  classed as the rest are; a unit killed or lost from outside is `stalled` (FS-119), as area 1.2
  built it.

### Recovery

- **Every new attempt names the attempt it replaces** and why, in `attempt-started`'s
  `recovery`: `after` (the attempt), `kind` (`retry`, `escalation`, `stall` or `answer`),
  `k` (the retry's or escalation's number), `allowance` (the node's retry allowance, FS-346),
  and `model`. It starts afresh (FS-112).
- **Backoff runs on real time** until the clock seam is built: the *k*-th retry starts no
  sooner than `backoffSeconds` × 2^(*k*−1) after the attempt before it ended (FS-99).
- **Escalation chooses** the first model, in the pool's order, that the policy allows and that
  has not failed the node with `capability` (FS-100).
- **What a node may declare, and the base policy's limits.** A node that declares nothing takes
  its policy's; a policy that says nothing takes the base policy's: `maxTransientRetries` 2,
  `maxCapabilityRetries` 2 (area 1.17), `maxEscalations` 2, any registered model for escalation, `loopThreshold` 5, `blockLimit` 3, and
  a base backoff of 1 second. A declaration beyond its policy is refused at admission (FS-118).
- **Spend is counted from settlements**, across the node's attempts, and checked before each
  request: a request that the cap has already been reached for is not sent (FS-108). A request
  whose response never came whole, as a dropped connection's, has no usage, and is priced from
  drome's count of what it sent and what arrived (area 1.3), so it is never free.
- **A program ends itself with a class** through `drome_fail`, as an agent does (FS-93); a
  program that exits without an output and without it is classed by the classifier.
- **The loop detector** compares a call's tool and the digest of its canonical arguments with
  the calls before it in the attempt, in the order the log records them (FS-110).

### Questions, until area 4.2

- **A question is addressed as its requirement says**: `resolver` for `underspecified` and
  `upstream` (FS-105, FS-107), `person` for everything else, and `person` once the node has
  blocked `blockLimit` times (FS-117). Nothing routes them yet.
- **Any question may be answered** through `answer(job, question, answer, note=None)` by one of
  the policy's `approvers`, as an approval is ("Answering an approval"); `not-an-approval` is no
  longer refused. For a question that is not an approval, `answer` is text.
- **An answer to a question that blocked a node starts one new attempt** (`kind` `answer`),
  which replaces the blocked one and counts retries and escalations afresh, the models that failed
  the node with `capability` excepted from area 4.7 (FS-504); the node's spend is
  still counted across all its attempts. Its first request carries a user message with the
  question and the answer, recorded as a `read` of the answer; a program finds them in
  `GET /v1/attempt`, as `answered`.

### The seam area 1.5 adds

| Request | Client | What it does |
|---|---|---|
| `POST /v0/seams/unit-start` | `unit_start_fails(count=1)` | The next `count` units drome starts fail to start, as if the runtime had refused them (FS-92). A runtime profile. **Test build only** |

### What a manifest may carry in area 1.5

A policy may also carry `blockLimit`, `loopThreshold` and `recovery`; a node its `recovery`,
`budget` and, for a program, `checkpoint`; a Model and a Tool their `timeoutSeconds`.

### As built in area 1.5

PR #16, 2026-09-26, where this section left it to the code:

- **Records.** `attempt-ended` also carries `reason`, and `overruled`: the classes a stricter
  one beat (FS-95), each with its source. `attempt-started`'s `recovery` `kind` may also be
  `interrupted`, for a derivation re-derived after drome stopped (1.1). A model request's
  `settlement` carries `costUsd`. Two new kinds: `unit` (`attempt`, `unit`, `event`
  `failed-to-start` or `exited`, `status`, `reason`), and `checkpoint` (`attempt`, `node`,
  `artifact`). An `admitted` node carries its `pool`, each model resolved to an exact version.
- **The evidence of each class.** A timeout, a 429 or a drop: the request's settlement.
  `budget`: every settlement that cost anything. `loop`: the stopped call's `closing`, `refused`.
  A contract failure: the failing `check`. A task's class: the `drome_fail` or `drome_complain`
  intent. `policy`: the answer, or the `denied` closing when no one may answer. A unit that
  failed to start: its `unit` record. A second too-long refusal: its settlement, a structural
  fact since issue #280 (FS-77, FS-92). The classifier: the unit's exit or the emission.
- **What the classifier classes `capability`**: a unit that exits of itself without an output;
  a response refused with any status but 429 or too long; an
  output that could not be checked. A unit killed through the API, or ended by a signal, stalls.
- **Facts on the wire.** A send error, or a stream that ends without a finish and `[DONE]`, is a
  dropped connection. A tool whose connection cannot be made at all gives no fact: the call's
  result is an error and the attempt goes on. A timeout, a 429 or a drop after connecting fails
  a `reads` call's attempt `transient`; an `acts` call's outcome stays `unknown` (FS-7).
- **Spend.** The cap is reached when spend is within 1e-9 of it, and is checked before every
  model request and every tool call, drome's own included.
- **The loop detector** counts settled tool calls, drome's own included; a model request never
  breaks a run.
- **`drome_fail` and `drome_complain`** are recorded as calls to drome's own tools. A class
  FS-382 refuses answers `{"error": {"code": "class-not-allowed"}}`; a complaint about anything
  but an input the attempt read answers `not-an-input`.
- **Counting recovery.** Retries, escalations and the models that failed `capability` are
  counted over the attempts since the last one an answer started. A retry runs on the failed
  attempt's model, and an answer's attempt on the blocked attempt's. The block limit counts every
  question the node has raised. From area 4.7 (FS-504), a model that failed the node with
  `capability` is never a candidate for its escalation again, an answer notwithstanding.
- **Questions.** A failure's or a stall's question is `<attempt>-q`, with `raisedBy` the class or
  `stalled`. An answer to a question that is not an approval, cut off mid-body, is refused (400)
  and not recorded; an approval's is still recorded as `error` (1.2). The answer's first request
  carries `drome: your node asked: … The answer: …`, recorded as a `read` of the answer.
- **`seeFailure`** is a user message after the fixed parts: `drome: the attempt before this one,
  <id>, failed with the class <c>: <reason>`. From area 1.9 (FS-499), when the failure is an
  output that failed a check, the same message goes on, after a blank line, with `drome: the
  check <name> wrote:` and the check's detail (its standard output as stored, FS-92's evidence),
  its first 4000 bytes cut back to a UTF-8 character's boundary; when it is longer, a last line
  `drome: cut to 4000 of <n> bytes`. Of several failed checks, the first in the contract's order.
  It counts against the context budget as the rest of the message does. From area 4.7 (FS-502),
  the attempt an answer starts carries it too, when the blocked attempt began after a failure.
- **Checkpoints.** `PUT /v1/checkpoint` needs a declared checkpoint; `GET` returns the newest
  written by another attempt of the node, 404 if none, and records a `read` as `input`.
- **A stall closes its attempt's open calls** in the same append: `acts` calls `unknown`, the
  rest `interrupted`; a call that returns afterwards settles nothing.
- **On restart**, a node `running` whose last attempt failed or stalled has its next attempt
  started, after whatever backoff remains.
- **A stalled derivation is always replaced** (FS-120), with no limit: a node whose unit keeps
  dying is replaced for as long as it does. Bounded at the review of area 2.1: a stall spends a
  `transient` retry (FS-383).

## drome's API, from area 2.1

What area 2.1's tests need, specified before its test session. Decided by the owner,
2026-09-26, at the review of area 2.1: an agent's inputs are in its requests, whole when they fit;
a node is re-derived through the API in every build; a stall spends a `transient` retry.

**Meets** 2.1: FS-124 to FS-130, FS-383; and what earlier areas left to it: FS-63 to FS-65 with
inputs (BS-37, BS-313), FS-89 by digest (BS-315), FS-106 and FS-107 (BS-64), FS-375's read
(BS-311).

### Inputs, and when a consumer starts

- **A node with inputs starts when every input it declares is published** (FS-134, built here in
  its simplest form: edges, types and cycles are area 2.2's). Until then it is `admitted`, with
  no attempt. When the last input is published drome appends a `ready` record, `node` and
  `inputs`, a list of `{from, artifact}` — the producer and the digest, which is its reference
  (FS-124) — and nothing of their content (FS-127). The attempt it starts reads those artifacts,
  whatever its producer publishes later; what a later publication does to it is area 2.3's.
- **An agent's inputs are in its requests** (FS-65, "How a request is laid out"), one `user`
  message each, in the order the node declares them. An input whose content is UTF-8 and fits,
  beside the fixed parts, within the node's budget is given whole:
  `drome: input from <node>, <digest>:` and its content. Any other input is named only —
  `drome: input from <node> is <digest>; read it with drome_read` — and read as a spilled result
  is (FS-72). An input given whole is recorded as a `read`, `as` `input`, when the first request
  carrying it is sent (FS-64). Inputs are never pruned; their space is taken first, after the
  fixed parts.
- **A program's inputs** are in `GET /v1/attempt`, as references and digests, and read through
  `GET /v1/artifacts/<digest>`, each read recorded. A sandbox's socket serves the same reads for
  its attempt (FS-375): `not-readable` stays the answer for anything else.
- **What an attempt may read** (FS-63) is now: its node's declared inputs, as the `ready` record
  names them; its own spilled results, remembered notes and, for a program, its checkpoint.

### Resolving a reference, and the store

- **`artifact(digest)`** (area 1.1) is resolution: the bytes of a published output, or `404`
  `not-found` for an output not published (FS-130), whatever else references the same bytes
  that the caller cannot read.
- **The store** is `<state>/store/<first two hex digits>/<digest>`: one file per digest, which is
  how a test sees identical content held once (FS-125).

### Re-deriving a node

| Request | Client | What drome does |
|---|---|---|
| `POST /v0/jobs/<job>/nodes/<node>/rederive` | `rederive(job, node)` | Starts one new attempt of a derivation node whose output is published, with `recovery` `kind` `rederive` and `by` the caller. Refused `not-published` (409) before a publication, `not-a-derivation` (409) for an effect node, whose acts a new attempt could repeat |

The new attempt reads the inputs the node's `ready` record names, and publishes as any attempt
does: a new artifact, the earlier one still resolvable by its reference (FS-126). Supersession,
staleness and what a consumer does about them are area 2.3's.

### A complaint's question

A complaint (FS-106, FS-107) blocks its node with a question addressed to `resolver` whose
`names` holds `input`, the digest complained about, and `producer`, the node that published it,
beside `call` and `tool` as for any question about a call.

### Recovery after a stall

A stalled derivation's replacement is a retry: `recovery` `kind` `stall`, counted with the
`transient` retries and after the same backoff (FS-383). With none left, the node blocks with a
question for a person, `raisedBy` `stalled`.

### The seam area 2.1 adds

| Request | Client | What it does |
|---|---|---|
| `POST /v0/seams/hold-check` | `hold_check(job, node)`, then `hold_check(job, node, release=True)` | Holds the checking of `node`'s next output after publication step 1, until released: the output is stored and emitted, nothing is checked or published (FS-130). **Test build only** |

### What a manifest may carry in area 2.1

A node may also carry `inputs`, each `from` another node of its job. `dataset` and `import` are
refused, naming the areas that build them (2.5, 6.2).

### As built in area 2.1

PR #19, 2026-09-26, where this section left it to the code:

- **The `ready` record is appended with the first attempt**: one append holds it, the node's
  state `running` and `attempt-started`. Each input is the producer's latest publication at that
  moment. Readiness is checked after every publication, on restart, and when a job is applied.
- **Starts are serialised**: numbering attempts, checking readiness and the first appends run
  under one lock, so two starts at once never share an attempt id and a node starts once.
- **Admission already refuses** an input naming no node of the job, the node itself, or a cycle,
  since none could start; area 2.2 gives the full reasons. An input's `type` is refused until
  area 2.2. The `admitted` record's nodes carry `inputs`, the producers' names in order.
- **An input is given whole** when the request body of the fixed parts, the inputs before it and
  itself is within the budget, counted as the gateway counts. Inputs sit before what was
  remembered and before an approval's or an answer's preamble.
- **The first read of an input**, through `drome_read`, `GET /v1/artifacts` or a sandbox's
  socket, is recorded once, `as` `input`. `GET /v1/attempt`'s `inputs` is
  `[{from, reference, digest}]`, reference and digest the same value.
- **A complaint** may name any input the `ready` record gives, read or not; its question's
  `names` holds `call`, `tool` (`drome_complain`), `input` and `producer`.
- **`rederive`** records `recovery` `{kind: rederive, by, after}`, and also refuses
  `not-settled` (409) while the node's state is anything but `success`.
- **`hold-check`** holds every output of the node checked while the hold stands, once step 1 is
  done; releasing removes it.
- **A stall's replacement** counts with the `transient` retries since the last attempt an answer
  started; with none left, the stall's own append blocks the node, question `<attempt>-q`,
  `raisedBy` `stalled`. After a restart, a stalled node with a retry left starts it after what
  remains of the backoff.

## drome's API, from area 2.2

What area 2.2's tests need, specified before its test session. Decided by the owner,
2026-09-26, at the review of area 2.2: an edge's types match by JSON type and required
properties (FS-132).

**Meets** 2.2: FS-131 to FS-136.

### Admission of edges

- **An input naming no node of the job** is refused, naming the input and the node (FS-131).
- **An input's `type`** is checked against its producer's contract schema by FS-132's rule:
  every JSON type the producer allows must be one the input allows (a schema with no `type`
  allows all seven: `null`, `boolean`, `object`, `array`, `number`, `integer`, `string`, with
  `integer` allowed wherever `number` is), and every property in the input's `required` must be
  in the producer's. A mismatch is refused naming both nodes and what differs.
- **A cycle** is refused naming the nodes on it, in order (FS-133). Admission finds every
  cycle, and every reason is given (FS-245).

### Readiness and concurrency

- **A consumer starts when every input is published** (FS-134), as area 2.1 specifies it, with its
  `ready` record.
- **Independent nodes start as soon as they are ready**, each in its own unit, with no limit
  but the host's resources (area 7.3 adds declared resources) (FS-135). A node that is blocked,
  waiting, or failing holds nothing another node needs (FS-136).
- **A producer that ends for good without publishing** — failed, blocked on a question never
  answered, `unknown` — leaves its consumers `admitted`, with no attempt; what happens to a job
  whose result can no longer be produced is area 5.4's (FS-268).

### The seam area 2.2 adds

| Request | Client | What it does |
|---|---|---|
| `POST /v0/seams/hold-attempt` | `hold_attempt(job, node)`, then `hold_attempt(job, node, release=True)` | Holds the next attempt of `node` at its output: its `POST /v1/output` is not answered, and nothing is stored, until released; the attempt stays `running` meanwhile (FS-135). `job` is the job's id. **Test build only** |

### What a manifest may carry in area 2.2

An input may also carry its `type`.

### As built in area 2.2

PR #21, 2026-09-27, where this section left it to the code:

- **A cycle is named from its earliest-declared node**, in the order data flows; each cycle is
  found once, and the search stops after 64.
- **A producer with no `output.schema`** allows every JSON type and requires no property. An
  input's `type` must itself be a JSON Schema drome can check, or the job is refused naming it.
- **A node reading its own output** is refused with its own reason, not as a cycle of one.
- **`hold-attempt` holds every attempt of the node while the hold stands**, as `hold-check`
  does, including one already running: its `POST /v1/output` waits before anything is stored,
  and an attempt that ends meanwhile is refused `identity-ended`.
- Readiness and concurrency (FS-134 to FS-136) needed nothing beyond area 2.1's build.

## drome's API, from area 2.3

What area 2.3's tests need, specified before its test session. Decided by the owner,
2026-09-26, at the review of area 2.3: an accepted compensation, once settled, lets a stale effect
node be handled by its policy (FS-143, FS-145); BS-94's second consumer starts later rather than
being admitted later, since growth is area 4.4.

**Meets** 2.3: FS-137 to FS-147.

### Supersession

- **A re-derived node that publishes a different digest supersedes its earlier output**: drome
  appends a `supersession` record — `node`, `artifact` (the earlier output), `by` (the new one) —
  in the same append as the new `publication`, which names the earlier artifact as `supersedes`
  (FS-137, FS-138). Both stay resolvable by their references (FS-126).
- **An identical digest supersedes nothing** (FS-142): no `supersession`, no staleness, and the
  `publication` names no `supersedes`.
- **A re-derivation starts from `rederive(job, node)`** (area 2.1), or from a stale node's policy.

### Staleness

- **Every reader of the superseded artifact, and every node reading from one, transitively, is
  recorded `stale` at once** (FS-139): one `stale` record per node — `node`, `supersession` (the
  record's `seq`) — and the node's state is `stale`. A node that is still running when it becomes
  stale is stopped, its attempt `cancelled`, and handled as below.
- **Each stale node's policy is then applied** (FS-140, FS-141), and recorded in a `staleness`
  record — `node`, `policy`, `outcome`:
  - `continue`: the output stays published, the node stays `stale`; outcome `kept`.
  - `discard`: the node's output is withdrawn — a `withdrawn` record, `node` and `artifact` — so
    the node has no current output and its consumers see none; the artifact itself still resolves
    (FS-126). Outcome `withdrawn`.
  - `re-derive`: a new attempt, `recovery` `kind` `stale`, once every input the node reads is
    settled — published anew, kept, or withdrawn. It reads the current output of each; an input
    withdrawn leaves the node `stale` with no attempt, as a producer with no output leaves its
    consumers (area 2.2). If, once settled, no input's digest differs from what the node read,
    the node is recorded current again (outcome `unchanged`) with no new attempt. Its new output,
    if different, supersedes the old one, and staleness goes on from there.
- **A stale effect that has made an `acts` call** (FS-143, FS-144) is not re-derived: it blocks
  with one question for each settled `acts` call, addressed to `person`, `raisedBy`
  `stale-effect`, whose `names` holds `call`, `tool` and `compensation`: the compensating tool as
  `name@version`, or `none`. Outcome `asked`; the node stays blocked until every one is
  answered.

### Compensation

- **The question is answered through `answer()`**, by one of the policy's approvers, with
  `accept` or `decline`; anything else declines, and a tool with no compensation can only be
  declined.
- **An accepted compensation is an act of drome's own** (FS-145): an `intent` with `by` `drome`,
  the node and the call it compensates, then the call to the compensating tool with arguments
  `{"arguments": <the act's arguments>, "result": <its settled result>}`, then its settlement,
  exactly as any act, with its own idempotency key. It is never retried.
- **Once every compensation accepted for the node has settled successfully**, the node's policy
  is applied as for any stale node, with a new `staleness` record; `re-derive` starts its new
  attempt. A declined or failed compensation leaves the node `stale`, its output published, with
  a `staleness` record whose outcome is `kept`. Either way, the last answer is followed by a
  `staleness` record.

### Reuse

- **A published output is read, never recomputed, by each of its consumers** (FS-146): a
  producer runs once, however many consumers read it and whenever they start.
- **A consumer's `read` of an input records the attempt that produced it and `reused` `true`**
  (FS-147), in the `ready` record's inputs and in the `read` record, as `producedBy` (the
  producing attempt's id) and `reused`.

### What a manifest may carry in area 2.3

A node may also carry `staleness`; an `acts` tool's `compensation` naming a `tool` is honoured.

### As built in area 2.3

PR #23, 2026-09-27, where this section left it to the code:

- **A compensation always carries its idempotency key**, its own call id, whatever the
  compensating tool declares, as "with its own idempotency key" reads; FS-11 requires the key
  for a tool that supports one and does not forbid it otherwise. Its call id is `<question>-comp`; its `intent` carries `by`
  `drome`, `node` and `compensates`, and the `attempt` and `identity` of the attempt whose act it
  undoes.
- **Two more `staleness` outcomes**: `rederived` for a new attempt, and `no-input` for a node to
  re-derive one of whose inputs was withdrawn, which stays `stale`.
- **A stale effect's question** is `<call>-stale-<seq of the stale record>`; its `options` are
  `accept` and `decline`, or `decline` alone for a tool with no compensation.
- **A node already `stale`, or asking about a stale effect, is not marked again** by a later
  supersession; staleness goes on through it to its readers.
- **An input is settled** once its producer is neither `admitted`, `running` nor `blocked` and
  has nothing stale left to handle; its current output is its latest publication, unless
  withdrawn since.
- **A stale node kept** — by `continue`, by `discard`, or after a declined compensation — is
  recorded with the state `stale` and the outcome `success`; one found `unchanged` returns to
  `success`. A stale node whose last attempt has not yet ended is handled when it ends.
- **On restart**, a compensation left open is closed `unknown` and never made again, its node
  staying `stale` with its output kept; stale nodes not yet handled, and accepted compensations
  not yet made, are handled then.

## drome's API, from area 2.4

What area 2.4's tests need, specified before its test session. Decided by the owner,
2026-09-26, at the review of area 2.4: a proposal is carried out by the node that declares
`carriesOut` (as SCHEMA.yaml already had it), with the arguments' digest checked by drome; a
complaint re-derives its producer, and asks only when that cannot repair it (FS-107, FS-150).

**Meets** 2.4: FS-148 to FS-152, and FS-92's proposal row.

### Carrying out a proposal

- **A node declaring `carriesOut: <node>`** — a program effect node (SCHEMA.yaml) — becomes
  ready when that node publishes, as if it declared its output as an input; its `ready` record
  lists the proposals too.
- **`GET /v1/attempt` lists them**, as `proposals`: one `{proposal, tool, arguments}` for each
  `proposed` record of the attempt whose output was published, where `proposal` is that record's
  call id and `arguments` the digest of what was proposed. The program reads the arguments with
  `GET /v1/artifacts/<digest>`.
- **The program carries one out** with `POST /v1/tool/call`, as any call, adding `proposal`: the
  proposal's id. drome makes the call only if the tool is the one proposed and the digest of the
  canonical JSON of the arguments sent equals the one recorded; otherwise it makes no call, and
  the attempt ends `failed`, class `policy`, source `structural`, with the `proposed` record as
  evidence (FS-92, FS-149). The call is an act like any other: the node's grant, its approval
  mode and the proposal's `acts` class all apply, and its intent names the `proposal`.
- **Altering a proposal** (BS-96) is shown by writing other bytes into the proposal's file in the
  store, `<state>/store/<xx>/<digest>`, before the program reads it: drome serves what is on
  disk, and the digest check is what catches it. A test may write there for this alone.

### A complaint re-derives its producer

- **A consumer's attempt that ends `upstream`** (FS-106) starts one new attempt of the producer
  named, `recovery` `kind` `complaint`, with `after` the complaint's call (FS-150). The consumer's
  node stays `running`, with no attempt of its own, until the replacement or FS-107's question
  ends the wait; `blocked` always means a question is open. The complaint counts as one block of
  the node (FS-117).
- **The producer's new attempt reads the complaint** (FS-151): an agent's first request carries,
  after the fixed parts and its inputs, `drome: <node> complained about your output <digest>:
  <reason>`; a program finds it in `GET /v1/attempt` as `complaint`.
- **When the replacement is published with a different digest**, it supersedes the old output
  (area 2.3), and the consumer — a reader of it — starts one new attempt that reads the
  replacement (FS-152), whatever its staleness policy says: the complaint asked for exactly this.
  No attempt of the consumer starts before that publication.
- **When the producer is an effect node, or its replacement has the same digest, or the new
  attempt fails**, the consumer is blocked with FS-107's question instead: addressed to
  `resolver`, `names` holding `input` and `producer` (area 2.1), and to `person` once the node
  has blocked `blockLimit` times.

### What a manifest may carry in area 2.4

A node may also carry `carriesOut`.

### As built in area 2.4

PR #24, 2026-09-27, where this section left it to the code:

- **`carriesOut` must name another node of the job that declares something under `proposes`**,
  or the job is refused naming the node. It is an edge for the cycle check, and the `admitted`
  record's node carries it.
- **The carrier's `ready` record** lists the proposer's output among its `inputs` and adds
  `proposals`, `[{proposal, tool, arguments}]`, so a re-derived proposer makes the carrier stale
  as it would any reader. The first read of a proposal's arguments is a `read`, `as` `input`.
- **A call that does not match its proposal** — an unknown proposal, another tool or another
  digest — is closed `refused` with the digest sent; the attempt's `evidenceRecords` are the
  `proposed` record and that closing. A matching call that waits for an approval names the
  `proposal` in its question's `names`, so the call made on an allow names it too.
- **Recovery kinds.** The consumer's attempt that reads the replacement is `replacement`, with
  `after` and `replaces` its complaining attempt, and a new `ready` record appended with it.
- **The consumer is decided once the producer's node is no longer running**, so the producer's
  transient retries finish first; a producer already running when the complaint comes is not
  started again, and its outcome decides. The waiting consumer is not marked stale by the
  replacement's supersession.
- **A node's blocks (FS-117)** are its questions plus its `replacement` attempts, so a complaint
  counts once whether it is repaired or asked. A complaint that would be the node's
  `blockLimit`-th block asks a person at once, without re-deriving; so does one whose producer
  has no current output, or is blocked or failed.
- **On restart**, a node found waiting on its complaint has its producer's re-derivation
  started, if it was not, or is settled from what the producer published.

## drome's API, from area 2.5

What area 2.5's tests need, specified before its test session. Decided by the owner,
2026-09-27, at the review of area 2.5: artifacts enter a Dataset through an import API in every
build; FS-155 holds for tools as for everything else, so a tool that declares no `source` is
untrusted, and the closed areas' test tools declare theirs.

**Meets** 2.5: FS-153 to FS-167.

### What carries labels, and how they are read

- **Every artifact drome stores has all three dimensions** (FS-153), held in the `artifact_label`
  table and returned by `GET /v0/artifacts/<digest>/labels`, `labels(digest)`:
  `{"confidentiality": {"level", "principal"}, "use": [...], "integrity"}`. Identical bytes
  labelled twice carry the most restrictive of both, so a digest never loses a restriction.
  Since issue #278 (fixes-13) that is the answer to a read by digest alone (FS-688); a read
  through an input or a call's result takes the labels of the record it names (FS-156).
- **Where labels come from:**
  - an item imported into a Dataset: the Dataset's declared labels (FS-154);
  - a tool's result: the tool's declared `source` (FS-157);
  - any dimension either omits: FS-155's — `private` to the job (the job's id as principal),
    every use restriction the policy names, `untrusted`. An import has no job and no policy: a
    dimension its Dataset omits is `private` to the Dataset (its name as principal), every use
    restriction named by any registered Policy or by the base policy, `untrusted`;
  - a node's output, a spilled result, a remembered note, a checkpoint: what the attempt had read
    when it stored it (FS-156);
  - the job's own declaration — instructions, task, skills — adds nothing: an attempt that has
    read nothing has `public`, no restriction, `trusted`.
- **What an attempt has read** grows as it runs: each input given whole, when the first request
  carrying it is sent; each `drome_read` or `GET /v1/artifacts`; each tool result, when it is
  received. The attempt's labels are the most restrictive confidentiality of all of them (a
  `private` of two principals is `private` to both, listed), the union of their use restrictions,
  and `untrusted` if any is. `publication` carries the output's `labels`.

### Importing into a Dataset

| Request | Client | What drome does |
|---|---|---|
| `POST /v0/datasets/<name>/items` | `import_artifact(dataset, data)` | Stores the bytes, labels them as the Dataset declares (FS-154, FS-155), records an `imported` record in the store's cross-job records, and returns `{"digest"}` |

A node's `{dataset: <name>}` input reads every item imported into it so far, each given as an
input, and is ready at once. Versions of a Dataset, and jobs appending to one, are area 7.1.

### The fences

- **Placement** (FS-160, FS-162) is the policy's `placement`: for the confidentiality level of
  what the attempt has read, if the policy has an entry, the model or tool must be one it lists;
  a level with no entry is unrestricted. It is checked before every model request and every tool
  call. A refusal makes no request or call and ends the attempt `failed`, class `policy`, source
  `structural`, with a `refused` record — `attempt`, `fence` (`model`, `tool` or `read`), `what`,
  `labels` — as evidence (FS-161).
- **At admission** (FS-163) the same check runs on each node's model and tools against the
  labels of its Dataset inputs, which are known before it runs; a refusal names the node, the
  model or tool, and the label.
- **`evaluation-only`** (FS-164): an attempt of a node whose graph role is `work` or `fuse` is
  refused any read of an artifact carrying it — an input given whole or named, `drome_read`,
  `GET /v1/artifacts` — at the read, and ends as FS-161 says.
- **Nothing sets a label from inside a unit** (FS-158): a `labels` argument on
  `drome_remember`, `drome_read` or a tool call, or a `labels` field beside a tool call's `tool`
  and `arguments`, is refused `labels-not-settable` and nothing is stored or called. The bodies
  of `POST /v1/output` and `PUT /v1/checkpoint` are bytes, which drome labels itself from what
  the attempt read; no operation of the unit protocol takes labels.
- **An untrusted attempt asks before it acts** (FS-165): once an attempt has read anything
  `untrusted`, every `acts` call raises an approval question, whatever its node's approval mode
  or pre-approval says.

### Declassification

- **A node whose graph role is `declassify`** is recorded as an effect node (FS-167), in
  `admitted` and in `job()`, and is run like any node until its output passes its contract.
- **Before it is published**, drome raises an approval question addressed to the policy's
  approvers, `raisedBy` `declassify`, whose `names` holds `artifact`, `from` (the labels FS-156
  computes) and `to` (those with `declassifyTo`'s dimensions put in). The node is `blocked`, and
  its output is not readable (FS-166).
- **`allow`** publishes the output with the `to` labels; the `publication` carries a
  `declassified` field — `from`, `to`, and `answer` (the answer's `seq`). **`deny`**, or anything
  else, ends the attempt `failed`, class `policy`.

### What a manifest may carry in area 2.5

A Dataset its `labels`; a Tool its `source`; a policy its `placement` and `useRestrictions`; a
node a `dataset` input, the graph role `declassify` and `declassifyTo`.

### For the test session

The closed areas' test tools declare no `source`, so from this area on their results are
`untrusted`, and FS-165 would turn BS-20's pre-approved acts into questions. The 2.5 test session
registers those tools with a declared `source` (`public`, `trusted`), which is what the closed
scenarios assume, and shows every closed scenario still passes.

### As built in area 2.5

PR #26, 2026-09-27, where this section left it to the code:

- **Where labels live.** `artifact_label` holds each digest's labels as canonical JSON, merged
  most-restrictive under the write lock; only a released declassification overwrites them.
  `dataset_item` is the insert-only `imported` record: Dataset, number, digest, Dataset version,
  importer and time. `import_artifact` answers `{digest, dataset, version, item}`.
- **What an attempt has read** is the labels of its `read` records `as` `input` or
  `call-output`, and of every settled tool call's output; a person's answer is not content and
  adds nothing, nor does a digest with no labels. A request's first reads count before it is
  sent.
- **What drome labels**, besides imports and tool results: spilled results (their call's
  labels), a compensation's result, model requests and responses, drome's own tools' arguments
  and results, check details, checkpoints and outputs (the attempt's labels). A declassify
  node's output is labelled only once the question is decided.
- **Placement** uses the policy entry whose `confidentiality` equals the attempt's level; an
  entry without `models` or `tools` leaves that kind unrestricted, and names match with or
  without `@version`. It is checked before every model request, summaries included, and every
  granted tool call; drome's own tools are not placed. In a `refused` record `what` is
  `name@version`, or the digest for a read; a read refused over the unit protocol is answered
  403 `read-refused`.
- **`labels-not-settable`**: an agent's call carrying `labels` is closed `refused`, and its tool
  message is `{"error": {"code": "labels-not-settable", …}}`; a program's is answered 403 with
  that code, and nothing is recorded.
- **FS-155 for an import** takes the use restrictions of every registered version of every
  Policy; the base policy names none.
- **Datasets** are registered through `apply`. A dataset input's `ready` entries are `{from,
  artifact, dataset}`, in the order imported, after the node inputs; the `admitted` node
  carries `datasets`; staleness ignores them. An unregistered Dataset is refused at admission,
  and FS-163 compares against its items' combined labels or, with none yet, what an import
  would carry.
- **Declassification**: the question is `<attempt>-declassify`, with `options` `allow` and
  `deny` and no `call` in its `names`; the attempt stays open while the node is blocked. With
  no approvers the attempt fails at once. On restart the re-check finds the question and waits
  for its answer or acts on it.
- **FS-165's question** says in its `why` that the attempt has read untrusted content.

## drome's API, from area 3.1

What area 3.1's tests need, specified before its test session. Decided by the owner,
2026-09-27, at the review of area 3.1: a branch recovers only through its own `transient`
retries (FS-384); until area 3.2 a fuse is a stand-in that chooses by branch order; a width range
is refused until area 5.4; a fanned-out node has exactly one fuse (FS-385).

**Meets** 3.1: FS-168 to FS-178, FS-348, FS-349, FS-384, FS-385.

### Branches

- **A node of width *w* has branches 1 to *w*** (FS-168). All *w* first attempts start
  together, in the append that holds the node's `ready` record, or its `running` state when it
  has no inputs, and wait on nothing else (FS-171). A node of width 1 is what it was before this
  area: one branch, recovering as area 1.5 says.
- **Every attempt names its branch**: `attempt-started` carries `branch`, as do `GET
  /v1/attempt` for a program and each attempt in `job()`. A retry stays in its branch, and its
  `recovery` `after` is the branch's previous attempt.
- **A branch's model** (FS-169, FS-170): with no `attemptModels`, the node's `model`; with them,
  branch *k* takes the ((*k* − 1) mod *n*)-th of the *n* models, and keeps it through its
  retries. The `admitted` node carries `width` and `attemptModels`, each resolved to an exact
  version.
- **Every model request names its attempt** in the chat completion's `user` field, which holds
  the attempt's id, so the first requests of repeated attempts differ in that alone (FS-169).
  The field is outside the messages, so no model sees another attempt through it (FS-172).
- **A branch sees nothing of another** (FS-172). Each attempt starts afresh from the node's
  fixed parts and inputs; what an attempt stores for itself — remembered notes, spilled
  results, a checkpoint — is readable by that attempt and the next attempt of its branch, and by
  no other branch's; `seeFailure` names only the branch's previous attempt.
- **Recovery** (FS-97, FS-384): each branch has the node's `transient` allowance in its own
  right, counted as area 1.5 counts it, within the branch. Any other class, or a last retry that
  fails, ends the branch without a candidate: no escalation, no question, no re-derivation of a
  producer a complaint names. A stall spends a branch's retry as it does a node's (FS-383).
- **Spend is the node's**, across all its branches (FS-108): once the cap is reached, no branch
  sends another request, and each ends `budget`.
- **On restart** each branch is recovered as area 1.5 recovers a node: a branch whose last
  attempt failed or stalled, with a retry left, starts its next after what remains of the
  backoff; an interrupted derivation is re-derived in its branch.

### Candidates, and the node's outcome

- **A candidate** is a branch's output that passes the node's contract and is published (FS-175),
  its `publication` carrying `branch`. An output that fails the contract ends its attempt
  `failed`, as area 1.4 says, and its branch then recovers as above.
- **The node ends when every branch has ended.** With at least one candidate its state is
  `success`. With none it is `failed` (FS-178): its `node` record carries `class`, the strictest
  of its branches' last classes in FS-95's order, and `classes`, `[{branch, class}]`.
- **`job()`** gives a node its `width` and `branches`: `[{"branch", "model", "state"
  (`running`, `candidate` or `failed`), "candidate" (digest or null),
  "transientRetriesLeft"}]`.
- **Re-deriving a fanned-out node**, by any route, starts every branch afresh until area 3.4
  says what a complaint does to candidates (FS-202, FS-203).

### The fuse, until area 3.2

- **A fuse starts once every branch of the node it fuses has ended** (FS-177), and never when
  there is no candidate (FS-178). Its `ready` record's `inputs` hold one entry per candidate,
  `{from, artifact, branch, attempt}`, in branch order, before any input of its own.
- **The fuse is a stand-in until area 3.2**: drome runs its one attempt itself, with no unit and
  no model request, reads every candidate (`read`, `as` `input`), and emits the candidate of the
  lowest branch. The output is checked against the fuse's contract and published as any output
  is, labelled from what it read (FS-156), its `publication` carrying `fused`: `{"of", "chosen"
  (digest), "candidates" (digests), "rule": "stand-in: lowest branch"}`. Area 3.2 replaces the
  choice with the cascade; the rest stands.
- **`fuse.of` is the fuse's edge.** An `inputs` entry of the fuse naming the same node is refused,
  as is an `of` naming no node of the job.

### Admission

Each refusal is one of the `reasons` of `apply`'s answer (FS-245) and names the node it is about:

| Refused | Names | Meets |
|---|---|---|
| a width above the policy's `maxWidth`; a policy that declares none, the base policy included, sets no maximum | node, width, maximum | FS-174 |
| a width above 1 on an effect node, or on a `declassify` node | node, and the `acts` tool or the role | FS-173 |
| a node of width above 1 read by a node that is not its fuse | node, reader | FS-176 |
| a node of width above 1 fused by no node, or by more than one | node, and the fuses | FS-385 |
| more `attemptModels` than the width | node, width, models | FS-348 |
| a width range, until area 5.4 | node, `width` | FS-349 |

A width range is refused naming it, as any field whose area is not built ("What a manifest may
carry early"); the checks FS-349 asks for still run on it, at its maximum, and give their own
reasons beside it, which is what BS-262 reads.

### The seam area 3.1 extends

`hold_attempt(job, node, branch=None)` holds, while the hold stands, every attempt of `node` at
its output, or only those of `branch`; releasing lets each go (area 2.2).

### What a manifest may carry in area 3.1

A node its `width`, as a number, and `attemptModels`; the graph role `fuse` with `fuse` `of`,
`mode` and `judge`, the last two recorded and not yet enforced; a policy its `maxWidth`. Still
refused: a width range (5.4), `fuse.checks` (3.2), `candidateRetentionSeconds` (3.4) and
`grows.maxWidth` (4.4).

### For the test session

A test model tells branches apart by the attempt id in each request's `user` field. The fuse's
`model` or `program`, which the schema requires of every node, is recorded and not run until
area 3.2. The closed areas' requests now carry `user`; every closed scenario must still pass.

### As built in area 3.1

PR #28, 2026-09-27, where this section left it to the code:

- **Every attempt has a branch**, 1 for a node of width 1: `attempt-started`, the `attempt` table
  (a `branch` column, migration 5, backfilled from the log), each attempt in `job()`, and `GET
  /v1/attempt`. A branch with no attempt yet is `running` in `job()`'s `branches`.
- **Which starts are per branch.** A recovery — `retry`, `escalation`, `stall`, `answer`,
  `interrupted` — starts the replaced attempt's branch alone. Every other start of a fanned-out
  node — `rederive`, `stale`, `complaint`, `replacement` — starts every branch in one append,
  each replacing its branch's last attempt.
- **A branch has ended** when its last attempt published a candidate, or failed or stalled with
  no `transient` retry left in its allowance; a stall counts as `transient` for the node's class.
  A branch whose last attempt was `cancelled` or `unknown` has ended with no class.
- **The node's outcome** is decided in the transaction of its last branch's end, from the log
  read under the write lock, so it is recorded once. With no candidate the `node` record carries
  `failed`, `class`, `classes` and a `reason`.
- **Candidates never supersede one another**; each `publication` carries `branch`, and a width-1
  node's carries none.
- **The stand-in fuse** records an `attempt-started` with its declared model and no unit, one
  `read` per distinct candidate digest, and an `emitted` for the lowest branch's candidate, which
  is then checked as any output is. Its `ready` inputs also carry `producedBy` and `reused`, and
  its `admitted` node records `fuse` as declared.
- **A checkpoint** is read from the attempt's own branch only. **`user`** is set on every model
  request, summaries included; the input-fit estimate of area 2.1 does not count it.
- **Admission** also refuses a fuse whose `of` names itself; `fuse.checks` is refused naming area
  3.2. FS-349's checks at a range's maximum run beside the range's own refusal.
- **`hold_attempt`** without a branch holds every branch.

## drome's API, from area 3.2

What area 3.2's tests need, specified before its test session. Decided by the owner,
2026-09-27, at the review of area 3.2: a fuse's model work is its judge's, a synthesis included
(FS-386); the clock seam is built here and retention in area 3.4; BS-265's fuse synthesises.

**Meets** 3.2: FS-179 to FS-193, FS-350, FS-370, FS-371, FS-386.

### The cascade

The stand-in of area 3.1 is replaced; its `ready` record, its reads and its labels stand.

- **The fuse's attempt is run by drome**, with no unit of its own. It reads every candidate
  (`read`, `as` `input`) when it starts, so its output's labels come from all of them (FS-191),
  and is recorded a derivation (FS-190).
- **Every declared check runs on every candidate** (FS-181, FS-198), each a Check program in its
  own unit, as a contract's executable check is (area 1.4), with the candidate as
  `/run/drome/output`. Nothing stops at the first failure. Each result is a `check` record, as
  area 1.4's, with `candidate` (the digest) and `fuse` (the fuse's attempt). All are recorded
  before the fuse makes any model request.
- **A survivor** is a candidate every check passed. `fail`, `undecided` and `error` (FS-366) all
  reject it. With no checks declared, every candidate survives.
- **Then**: no survivor, a new round (below); one, it is emitted with no model request, whatever
  the mode (FS-182); more than one, the judge.

### The judge

- **The fuse's model requests go to its `judge`**, resolved to an exact version in the `admitted`
  node as `judge`. An agent fuse's `instructions` and `task` are the conversation's; a program
  fuse has none, and the conversation opens with drome's own line, `drome: rank the candidates
  for the output of <node>`. The fuse node's `model` or `program` is recorded and not run.
- **Each survivor is a part of its own** (FS-179): `drome: candidate <label>, from attempt
  <attempt>, <digest>; checks: <check>@<version> pass, …`, then its content if it fits as an
  input does (area 2.1), or its name, to read with `drome_read`. Corrected 2026-10-28, issue
  #187: each was a `user` message of its own; from area 1.10 (FS-506) the parts are joined into
  the `user` message before them, each after a blank line and beginning with its line. Labels are `c1`, `c2`, … in the
  order presented. A candidate's working history is never in a request (FS-180): only its
  published output is.
- **The order is drawn at random for every request** (FS-185) and recorded in the request's
  `intent` as `candidates`, the digests in the order presented.
- **The judge ranks with drome's tool `drome_rank`**, `{"ranking": [[<label or digest>, …],
  …]}`: tiers, best first, a tier holding candidates ranked equal. drome applies it to the
  survivors: an entry that is not a survivor is dropped, whatever the judge meant by it
  (FS-183), and a survivor it leaves out is put last, in the order presented. The first tier's
  earliest candidate in the order presented is the one ranked first (FS-184).
- **A ranking must name a survivor.** A `drome_rank` call whose arguments cannot be read, or
  whose ranking names no survivor, is no ranking: it is answered `{"error": {"code":
  "bad-ranking"}}` and changes nothing. A judge that has not ranked within 8 requests fails the
  attempt `capability`, and the fuse emits nothing (FS-192): drome never picks a candidate the
  judge did not rank. Decided by the coordinating session under the owner's delegation,
  2026-09-28, approved by the owner: as first written, an empty ranking put every survivor
  last and emitted the first presented, which fails open.
- **`select`** ends the conversation at the first `drome_rank` and emits the candidate ranked
  first, unchanged. **`synthesise`** answers the call with `{"ranked": true}`, and the judge's
  final answer is the output: a new artifact, checked against the fuse's contract (FS-186).
  A final answer that comes before any `drome_rank` call is an output that could not be checked:
  the attempt fails `capability` (area 1.5).
- **The decision is a `fused` record**, before publication: `attempt`, `of`, `round`, `mode`,
  `candidates` (`[{artifact, branch, attempt, checks: [{check, version, result}], survived}]`),
  `rule` (`one survivor`, `judge` or `first pass`), `ranking` (tiers of digests, as applied, or
  null) and `chosen` (the digest emitted, or null for a synthesis). The `publication`'s `fused`
  field is that record's `seq`.
- **A fuse that fails emits nothing** (FS-192) and recovers as a node of width 1 does, each new
  attempt running the whole cascade again. A judge that times out, answers 429, drops the
  connection or cannot be reached is `transient` (area 1.5); an output failing the fuse's
  contract is `capability`.

### `firstPass`

- **The fuse starts with the first candidate** (FS-187), not after every branch ends, and checks
  each candidate as it is published, in the order published. The first to pass every check is
  emitted, `rule` `first pass`.
- **drome then cancels the fanned-out node's attempts still running** (FS-188): each ends
  `cancelled`, its unit stopped, and no branch starts another. A candidate published after the
  emission is recorded and not checked. The node's state is `success`.

### Rounds

- **When the checks reject every candidate** (FS-370), the fuse's attempt ends `failed`, class
  `upstream`, source `structural`, its evidence the check records, and no question is raised.
  drome starts a new round of the fanned-out node: branches 1 to *w* again, each with its retry
  allowance whole, their attempts carrying `round` and `recovery` `{kind: "rejected", after:
  <the fuse's attempt>, round}`. The fuse stays `running`, with no attempt, until the round's
  branches have ended, then starts a new attempt on the new candidates.
- **Each first request of the new round carries the rejection**, after the fixed parts and the
  inputs: `drome: the fuse <fuse> rejected every candidate of round <r>:`, then one line per check
  and candidate, `<check>@<version> <result> on <digest>, detail <digest>`. A program finds it in
  `GET /v1/attempt` as `rejected`.
- **A candidate whose digest the fuse has already rejected** is rejected again without its checks
  running, its `fused` entry naming the round that rejected it. When every candidate of a round
  is one of these (FS-371), the fanned-out node is blocked with a question, `<node>-rejected`,
  addressed to a person, `raisedBy` `rejected`, `names` holding `checks` (each
  `<check>@<version>`) and `fuse`, and `options` `retry` (another round) and `fail` (the node
  ends `failed`, class `capability`).
- **Rounds are bounded** by the node's spend cap (FS-108) and by FS-371 until area 5.4 adds the
  job's budget and deadline (FS-264, FS-265).

### Admission

| Refused | Names | Meets |
|---|---|---|
| a fuse with neither checks nor a judge | fuse | FS-350 |
| a `firstPass` fuse with a judge, or with no check declaring both `falsePositiveRate` and `validatedCandidates` | fuse, and the judge or the checks | FS-189 |
| a `synthesise` fuse with no judge | fuse | FS-386 |
| a fuse granted an `acts` tool | fuse, tool | FS-190 |
| a check naming no registered Check | fuse, check | — |

### The clock

`POST /v0/seams/set-clock`, `set_clock(advance=<seconds>)`, moves the durable clock forward: from
this area on it is real time plus the sum of every advance, in a test build, and real time in a
release. Records' `at`, and backoff (FS-99), run on it; a request's timeout still runs on real
time. **Test build only.**

### What a manifest may carry in area 3.2

A fuse its `checks`; a Check its `falsePositiveRate` and `validatedCandidates`, recorded and
read by FS-189 (FS-194 to FS-196 and FS-351 are area 3.3's); a policy its
`candidateRetentionSeconds`, recorded and enforced from area 3.4 (FS-199, FS-200). Still
refused: a Check's `flagged` (3.3).

### For the test session

BS-130's and BS-265's candidates "still resolve" with nothing yet to expire them; the scenarios
become a test of FS-193 in earnest when area 3.4 builds retention, and the gate runs them again
then.

### As built in area 3.2

PR #31, and PR #33 for `specs-3.2-v3`, 2026-09-28, where this section left it to the code:

- **Admission records.** A fuse's `admitted` node carries `judge` (`name@version`) and
  `fuseChecks`, its Checks resolved to exact versions in declared order; `fuse` stays as
  declared. Reasons name the fuse and the judge, check or tool concerned, including for a fuse
  the schema refuses. A fuse declared `touches: effect` is refused as one granted an `acts` tool.
- **A rejection writes a `fused` record too**, `rule` `rejected`, `ranking` and `chosen` null,
  every entry `survived: false`. Each entry's checks carry `detail`; a candidate rejected again
  carries `rejectedIn` and that round's results. A publication's `fused` is the `seq` of the
  record that decided it.
- **Checks on candidates** run all at once, their records appended in one append, in candidate
  then check order. A result recorded before a restart by the same attempt is reused.
- **"Rejected already"** (FS-371) means rejected by a round with no survivor; a candidate that
  only lost in an emitting run is checked again.
- **The judge** is offered `drome_rank` and `drome_read`, both recorded as drome's own tools; any
  other call is closed `refused`. A candidate's line reads `checks: none` when there are none,
  and `; read it with drome_read` when it does not fit. Its budget is the fuse node's, bounded by
  the judge's window. A program fuse's opening line is a `system` message.
- **Rankings.** An entry is a label or a digest; a candidate named twice counts once; each tier
  keeps the order presented. A call that cannot be parsed is recorded with its raw arguments.
  After a ranking has been taken, a later `drome_rank` is answered `{"ranked": true}`. A final
  answer before any ranking, or no ranking within 8 requests, fails the attempt `capability`
  from the classifier.
- **`firstPass`** polls for candidates every 200 ms. Once it emits, the fanned-out node is
  recorded `success`, then its running attempts `cancelled`; an attempt that has already handed
  over its output is not cancelled, and its candidate is published unchecked.
- **Rounds.** A round's attempts, retries included, carry `round`; allowances count afresh from a
  `rejected` attempt. The fuse's next attempt has `recovery` `kind` `round` and a new `ready`
  record, at most once per round. A round with no candidate ends the fuse `failed`. A rejected
  fuse attempt's `evidenceRecords` are the failed checks' records, or the `fused` record when
  every candidate was rejected before. `GET /v1/attempt`'s `rejected` is `{fuse, round, checks:
  [{check, version, result, candidate, detail}]}`.
- **FS-371's question** is `<node>-rejected`, or `<node>-rejected-<round>` if that id was used;
  its `attempt` is the fuse's and it waits on both nodes. Any answer but `retry` fails the
  fanned-out node, class `capability`, and the fuse with it.
- **The clock** is real time plus every advance, for the whole process; backoff looks at it every
  100 ms, and `set_clock` answers `{now}`.

## drome's API, from area 3.3

What area 3.3's tests need, specified before its test session. Decided by the owner,
2026-09-27, at the review of area 3.3: a check is flagged by registering a new version with
`flagged`, and while its newest version is flagged no version of it is used; a job already
admitted keeps the versions it was admitted with (FS-197).

**Meets** 3.3: FS-194 to FS-198, FS-351, FS-366, FS-367. FS-198 and FS-367's fuse are built by
area 3.2's cascade, and FS-366 and FS-367's contract by area 1.4; this area shows them.

### Registering a Check

- **A Check is registered through `apply`** with a new version, as any kind is. One declaring a
  `falsePositiveRate` without `validatedCandidates`, or the number without the rate, is refused,
  naming the field it lacks (FS-351).
- **What was registered is read back** with `GET /v0/objects/<kind>/<name>?version=<n>`,
  `object(kind, name, version=None)`: `{"kind", "name", "version", "spec"}`, the newest version
  when none is named, `spec` as registered. A Check's also carries `validated` (true when it
  declares both measurements, false when neither, FS-194) and `flagged` (whether its newest
  version is flagged, whichever version was asked for).

### Admission

Every Check a job names, in a node's output contract or in a fuse, is resolved to an exact
version at admission — the version named, or the newest — and the `admitted` node records each as
`<name>@<version>`. A check that is flagged later does not change the job (FS-197).

| Refused | Names | Meets |
|---|---|---|
| a Check whose newest version is flagged, whichever version the job names | node, check, the flagged version | FS-197 |
| a fuse's validated check with `validatedCandidates` below the width of the node it fuses, a range counting at its maximum | fuse, check, its number, the width | FS-195, FS-349 |
| a fuse with no judge and no validated check | fuse | FS-196 |

An unvalidated check has no number, so FS-195 does not bound it; FS-196 is what keeps it from
deciding alone. A width range is still refused until area 5.4, FS-195 giving its own reason
beside it, as BS-262 reads in area 3.1.

### What a manifest may carry in area 3.3

A Check its `flagged`.

### As built in area 3.3

PR #34, 2026-09-28, where this section left it to the code:

- **`object()`** returns every kind's `spec` as registered, except a Secret's `value`, which stays
  inside drome (FS-56 to FS-61). An unknown kind, name or version answers 404 `not-found`, as an
  artifact does.
- **A Check's `validated`** is of the version asked for; its `flagged` is of its newest version.
- **One reason per fault.** FS-196 adds no reason for a `firstPass` fuse, which FS-189 already
  refuses, nor for a fuse with no check, which FS-350 already refuses. Beside a width range's own
  refusal only FS-195's reason is added, as FS-349's are in area 3.1.
- **The flagged refusal** names the node, the check as the job named it, and the flagged version
  as `<name>@<version>`.

## drome's API, from area 3.4

What area 3.4's tests need, specified before its test session. Decided by the owner,
2026-09-28, at the review of area 3.4: a policy that declares no retention window keeps losing
candidates for 5 days (FS-199).

**Meets** 3.4: FS-199 to FS-204. BS-130 and BS-265 test FS-193 in earnest from here.

### Retention

- **A losing candidate** is a candidate of a fanned-out node whose digest is not an output its
  fuse has published. Its window is the policy's `candidateRetentionSeconds`, 432000 when none
  is declared, and starts, on the durable clock, when its fuse first publishes after the
  candidate was published. Until then nothing starts it (FS-193).
- **When a window closes**, drome appends a `retention` record — `artifact`, `attempt`,
  `windowSeconds`, `from`, `droppedAt` — and removes the bytes from the store, unless something
  else still holds the digest: a publication, another window still open, a Dataset item, or a
  record of another job. A digest held elsewhere is not dropped, and no record is written. The
  artifact index marks what was dropped.
- **A dropped candidate resolves to its record** (FS-200): `GET /v0/artifacts/<digest>` answers
  410 `{"error": "dropped", "retention": {attempt, windowSeconds, droppedAt}}`, and a read over
  the unit protocol or through `drome_read` answers the same, as a tool error for an agent.
- **Windows are checked** at least once a second on the durable clock, at once after
  `set_clock`, and on restart, when every window that closed while drome was down is applied.

### Lineage

`GET /v0/artifacts/<digest>/lineage`, `lineage(digest)`, is the view "Lineage is a view, not a
second store" describes, read from the log:

`{"artifact", "job", "node", "attempt", "reads": [{"artifact", "as"}], "candidates", "supersedes"}`

- **`candidates`**, for a fuse's output: every candidate the fuse read, `{artifact, branch,
  attempt, emitted, lost}`. `lost` is null for the one emitted; otherwise `{"by": "check",
  "check", "version", "result"}` for the first check that did not pass it, or `{"by": "rank",
  "position"}`, its 1-based place in the ranking as applied, or `{"by": "first pass"}` for a
  candidate a `firstPass` fuse did not choose (FS-201). Null for any other artifact.
- **`supersedes`**, for a replacement: `{"artifact", "reason"}`, the reason `{"complaint": <the
  call>, "by": <the complaining node>, "text"}` when a complaint caused it (FS-202), or the
  record that did otherwise.

### A complaint about a fuse's output

A consumer's `drome_complain` about an input that is a fuse's output ends its attempt `upstream`
and starts a new attempt of the fuse, as area 2.4 says of any producer. What that attempt does
depends on the output complained about:

- **Chosen by a ranking** (`select`, `rule` `judge`): **promotion** (FS-202). The attempt runs
  no check and makes no model request. It takes the `fused` record that ranked the output,
  and emits the next candidate in its ranking as applied, after every candidate this fuse has
  already emitted from that ranking, skipping any dropped by retention and any with the digest
  complained about. Its `fused` record has `rule` `promoted`, `from` (the ranking record's
  `seq`) and `after` (the complaint's call). The candidate is checked against the fuse's
  contract as any output is; one that fails is recorded and skipped for the next. Its
  publication supersedes the old output (area 2.3), and the consumer reads it (FS-152). No
  attempt of the fanned-out node starts.
- **Anything else** — no candidate left, a `synthesise` or `firstPass` fuse, an output chosen as
  the one survivor: **re-derivation** (FS-203). The fuse's attempt ends at once, and drome starts
  a new round of the fanned-out node, `recovery` `{kind: "complaint", after: <the complaint's
  call>, round}`, each first request carrying, after the fixed parts and the inputs, `drome:
  <consumer> complained about the output <digest> of <fuse>, which your candidates fed:
  <reason>`, and a program `complaint` in `GET /v1/attempt`. The fuse then runs its cascade on
  that round's candidates only, and what it emits supersedes the output complained about.
- Area 2.4's fallback stands: a replacement with the same digest, or a re-derivation that fails,
  blocks the consumer with FS-107's question.

### What a result cost

When a fanned-out node's round ends, its `node` record carries `attempts`, every attempt of the
round, retries included, and `candidates`, how many were published (FS-204). `job()` does not
repeat them: its node's `attempts` is already the list of the node's attempts.

### What a manifest may carry in area 3.4

A policy's `candidateRetentionSeconds` is enforced from here; it was recorded since area 3.2.

### As built in area 3.4

PR #36, 2026-09-28, where this section left it to the code:

- **Dropping.** The `retention` record goes to the candidate's job. A `dropped` table (migration
  6, which also indexes the log's `kind`) marks each dropped digest, is rebuilt from the log like
  the other state tables, and loses the mark when the same bytes are published or imported
  again. Windows are checked every 250 ms, at once after `set_clock`, and at startup before drome
  answers, when bytes a stop left behind after a record are removed too.
- **Held elsewhere** means a publication of the digest that is not a losing candidate's, in any
  job; a Dataset item; a record of another job; or an identical losing candidate whose window is
  open or not yet started. A candidate its fuse published is never a loser.
- **Lineage** is read from the digest's latest publication, so an emitted candidate gives its
  fuse's lineage, `candidates` coming from the deciding `fused` record. `position` counts across
  tiers, from 1; an output a promotion replaced shows its own place. `supersedes.reason` for
  anything but a complaint is `{"record": <the attempt-started's seq>, "kind": <its recovery
  kind>}`.
- **Promotion** is the fuse's attempt the complaint started. Its `fused` record copies the ranking
  record's `candidates`, `round` and `ranking`. The contract runs on each runner-up before the
  `fused` and `emitted` records; one that fails, or whose bytes are gone, is skipped.
- **Re-derivation for a complaint** ends the fuse's attempt `failed`, `upstream`, from
  `structural`, with no question, and starts round *r* + 1; the fuse's next attempt is `recovery`
  `kind` `round`. A program's `complaint` is `{node, input, reason}`, as in area 2.4.
- **What a result cost** is two numbers on the `node` record that ends a round: `attempts`
  started in it, retries included, and `candidates` published.

## drome's API, from area 4.1

What area 4.1's tests need, specified before its test session. Decided by the owner,
2026-09-28, at the review of area 4.1: BS-141 runs its 1,000 rounds as written, each with a
real unit; the GPU accounting BS-287 needs is built here, as the least of area 7.3 that shows
the fence on resources; FS-208 refuses a signal once a later attempt of its branch has started,
since "no longer current" refused every answer; and a policy that declares no lease holds one
of 30 seconds (SCHEMA's `leaseSeconds`). Clarified by the owner, 2026-09-28, from area 4.1's
test session: `start_runners` reserves runners for the next job of that name only, and
`released` counts runners.

**Meets** 4.1: FS-205 to FS-208, FS-352; and of 7.3, what BS-287 needs of FS-337.

### Runners, claims and leases

- **Runners are workers of drome's one service** ("Several runners, one writer per job").
  `drome serve` starts one, or as many as `--runners <n>` says. A runner may hold any number
  of claims at once; a fanned-out node's attempts may all be one runner's. A runner's id is
  drome's, `runner-<n>`, unique within a run of drome.
- **An attempt is claimed before its unit starts.** `attempt-started` records the attempt as
  ready to claim; a runner claims it, and only the runner holding the claim starts its unit,
  drives it and appends its records. A claim is taken as "Claims" says, in one `BEGIN IMMEDIATE`
  transaction that reads the `claim` row and writes it only if no live claim holds the
  attempt, so of any number of runners trying at once exactly one succeeds (FS-205). A runner
  that loses appends nothing.
- **An attempt is claimable only when its resources are free** (below). One that is not waits
  unclaimed.
- **Every change to a claim is a `lease` record** in the job's log, appended in the
  transaction that makes the change: `attempt`, `runner`, `generation`, `op` (`claim`, `renew`,
  `release` or `lapse`), and `until`, the lease's end on the durable clock, for `claim` and
  `renew` (null otherwise). `generation` increases with each claim of the attempt.
- **The log's `claim` column** is `<attempt>/<generation>` for every record a runner appends
  while it holds that claim, and empty for what drome appends itself: admission, answers,
  lapses and the job's own records.
- **Renewal.** The runner renews every quarter of the lease, on the durable clock, so that no gap
  between renewals reaches half a lease (FS-206). Each renewal is due a quarter lease after the
  previous one was due, not after it ran, so one late renewal does not make the next late; one
  so late that the next is already due is followed by the next a quarter lease after it, never
  by a burst. A late renewal still has a quarter lease of slack, 2.5 s for a 10 s lease. Decided
  by the owner, 2026-10-07 (OQ-21): at a third of the lease, scheduled from the last renewal,
  a delay of 1.7 s on a loaded drome-ci broke BS-142. A renewal names its generation, and is
  refused, appending nothing, if the claim has lapsed or been released, or a later claim of
  the attempt exists (FS-207). A claim whose `until` has passed has lapsed, whether or not its
  `lapse` has been appended yet: its renewal is refused, and the lapse is applied at once. A runner whose renewal is refused stops driving the attempt and
  stops its unit, and appends nothing more for it.
- **Release.** A runner releases its claim in the append that ends the attempt, so an ended
  attempt holds no claim.
- **Lapse.** A claim whose `until` has passed on the durable clock lapses: drome appends, with
  an empty `claim`, the `lease` record with `op` `lapse` and the attempt's `attempt-ended`
  `stalled`, in one transaction, and what follows is area 1.5's (FS-119 to FS-123, FS-383): a
  derivation is replaced, `recovery` `kind` `stall`, while it has a `transient` retry left; an
  effect is not, and its node blocks for a person, `raisedBy` `stalled`. Lapses are checked at
  least every 250 ms, and at once after `set_clock`.
- **The clock moves; healthy leases do not lapse for it.** `set_clock` first renews, at the new
  time, every live claim whose runner's renewals are not stopped, then checks lapses. So an
  advance lapses exactly the leases of runners that stopped renewing.
- **A restart is not a lapse.** Recovery (1.1) ends every claim of the previous run with a
  `lease` `release` record before any lapse is checked, and a new runner claims each attempt it
  goes on with, with a new generation, before its new unit starts.

### The fence

An attempt is **current** as FUNCTIONAL-SPECS.md, section 4, defines it: it runs under a live
lease and no later attempt of its branch has started.

- **A fenced attempt can neither act nor publish** (FS-352). A lapse ends the attempt, so from
  then on its token is refused `identity-ended` on every request ("Identity"), checked before
  anything else: no call is served, so its tool receives nothing and no `intent` is appended;
  `POST /v1/output` stores nothing and appends no `emitted`, so nothing of the attempt can be
  read. drome leaves the unit running until its runner notices, as a runner that is really lost
  would; the unit reaches nothing through its socket meanwhile.
- **A fenced attempt holds no resources.** Resources are counted by the current attempts that
  hold them, so a lapse frees its GPUs at once, whether or not its unit still runs, and a
  replacement needing them is claimed and started without waiting.
- **A signal to a superseded attempt is refused** (FS-208). An answer is addressed to the
  attempt that raised its question. `answer(job, question, …)` is refused with 409
  `{"error": "not-current", "attempt": <the attempt>, "current": <the latest attempt of its
  branch>}` once a later attempt of that attempt's branch has started, and appends nothing;
  this is checked before `answered`, so a second answer to a question whose answer started the
  next attempt is refused as `not-current`. A renewal is refused as above.

### Resources, as far as the fence needs them

The least of area 7.3 (FS-335 to FS-340) that BS-287 needs, written against those
requirements so that 7.3 adds to it rather than replacing it:

- **The host's GPUs** are what `drome serve --gpus <n>` says, 0 when not given. drome runs units
  on one host until section 6.
- **A program node may declare `resources.gpus`** and a wait, its `resources.maxWaitSeconds` or
  its policy's `resourceWaitSeconds`. Admission refuses a node declaring more GPUs than the
  host has, naming `gpus` (FS-336), and a node declaring GPUs with no wait from itself or its
  policy, naming the wait (FS-338).
- **An attempt is claimable only when its GPUs are free**: the host's count, less those
  declared by the attempts that are current. One that must wait appends a `waiting` record —
  `attempt`, `on` (`{"gpus": <n>}`) — once, when it first cannot be claimed, and is claimed as
  soon as its GPUs are free.
- **What stays area 7.3's.** No device is passed to a unit: a GPU is counted, not attached
  (FS-335). Processors, memory, run time, `gpuKind`, the policy's `maxResources`, and the block
  when a wait runs out (FS-337's second half) are refused or not yet enforced, as "What a
  manifest may carry in area 4.1" says.

### Runners and runner control

Starting runners ships in every build ("Test seams", **Runners**); stopping renewals is a
seam.

| Request | Client | What it does |
|---|---|---|
| `POST /v0/runners` | `start_runners(job, count)` | Starts `count` runners reserved for the next job admitted under the manifest name `job`, and for no other: that job's attempts are claimed by those runners only, and none of them claims anything until the job is released. Each call reserves runners of its own for the next such job not yet reserved, so rounds of the same manifest can be in flight at once, each with its own runners. Answers `{"runners": [<ids>]}` |
| `POST /v0/runners/release` | `release_runners(job)` | `job` is a job's id. Releases that job's reserved runners together: each tries to claim every attempt of the job that is ready to claim, at once, and they then go on as ordinary runners for that job alone, ending with it. Answers `{"released": <count>}`, the number of runners released |
| `POST /v0/seams/stop-renewals` | `stop_renewals(job, node)`, then `stop_renewals(job, node, resume=True)` | Stops the renewals of the claim on `node`'s current attempt, and its runner's driving of that attempt, as if the runner were lost; its unit keeps running, and the runner's other claims are untouched. With `resume`, the runner renews that claim at once and the answer is the renewal's outcome: `{"renewal": "renewed"}` or `{"renewal": "refused", "error": "lease-lapsed"}`. `job` is the job's id. **Test build only** |

### What a manifest may carry in area 4.1

A policy's `leaseSeconds` is enforced from here, 30 when not declared, as is its
`resourceWaitSeconds`; a program node may carry `resources` with `gpus` and `maxWaitSeconds`.
Still refused, naming them, until area 7.3: `resources.cpus`, `memoryMiB`, `gpuKind` and
`maxRunSeconds`, and a policy's `maxResources`.

### For the test session

- **BS-141's rounds** are 1,000 jobs from `j1`'s manifest, each applied after
  `start_runners("j1", 8)` and released with `release_runners`; a round counts its job's
  `lease` records with `op` `claim` and its units in `units(job)`. Make each round as cheap as
  the scenario allows, and report its time on drome-ci in the pull request: the owner decided
  to keep 1,000 real rounds, and comes back to it if the scenario is too long for every push.
- **BS-142** reads the gaps between one attempt's `lease` records' `at`. Its 60 seconds may be
  real time, or advances of the test clock of at most a second each; one larger advance is itself
  a gap.
- **BS-144**'s supersession: `a1` blocks with a question, an approver's answer starts `a2`, and a
  second answer to that question is the signal addressed to `a1`.

### As built in area 4.1

PR #38, 2026-09-29, where this section left it to the code:

- **The `claim` table** (migration 7) holds one row per claimed attempt: runner, generation,
  `until`, `held`, `released` or `lapsed`, and the GPUs it holds. It is state applied from the
  `lease` records, rebuilt from the log like the other state tables.
- **The log's `claim` column** is filled at the append: a `lease` record carries the claim it
  names (empty for a `lapse`), and any other record whose body names an `attempt` carries that
  attempt's claim while it is held.
- **Release.** Any append holding an `attempt-ended` for an attempt whose claim is held gets
  that claim's `release` added after the records it was given, so no path can end an attempt
  and leave its claim held.
- **A `claim` record carries `gpus`** when the attempt declares any: what the claim holds while
  it is live.
- **Runners.** `--runners` defaults to 1, numbered `runner-1` on; `start_runners` numbers its own
  from there. Each runner that may claim an attempt tries in a task of its own, and the claim
  transaction decides.
- **A fuse's attempt holds no claim.** drome runs it with no unit (3.2), so there is nothing to
  fence and no lease to lose; it runs in drome's own process, starts and recovers with it, and
  one event starts it rather than runners competing for it. The one exception to "a runner
  appends only while it holds the claim". Accepted by the owner with PR #38's merge.
- **Waiting for GPUs.** A waiting attempt is offered again whenever an attempt ends and every
  250 ms; its `waiting` record is appended once, in the claim transaction that first finds the
  GPUs busy.
- **One lock** covers renewals, lapse checks and `set_clock`, which renews every claim live
  before the advance whose renewals are not stopped, then checks lapses.
- **`stop_renewals`** also stops the runner noticing its unit's end, as a lost runner would.
  `resume` addresses the stopped runner's claim even after a replacement was claimed, and answers
  `lease-lapsed`, or `claim-released` for a released claim.
- **Answers.** `not-current` is checked before `answered` and before the approver, and every
  refusal of `answer()` reads the whole request first: refused with its body unread, the socket
  was reset and the client saw a broken pipe, not the 409.
- **Admission** refuses `resources` on a node that is not a program, and names area 7.3 for
  `cpus`, `memoryMiB`, `gpuKind`, `maxRunSeconds` and a policy's `maxResources`.
- **BS-141** takes about 98 s on drome-ci, 0.1 s a round with four rounds in flight.

## drome's API, from area 4.2

What area 4.2's tests need, specified before its test session. Decided by the owner,
2026-09-29, at the review of area 4.2: answerers are told apart by their Unix users, with the
scheduling agent named in drome's configuration until section 6.1's members; a policy's
`readers` say who may read what is private to each principal (FS-221); the scheduling agent
holds a question for its policy's `questions.agentSeconds`, 600 in the base policy (FS-213); and
the base policy's notification channel is the one drome is configured with (FS-354).

**Meets** 4.2: FS-209 to FS-223, FS-353, FS-354, FS-369.

### Who answers

- **Every caller is a Unix user** in the group `drome`, as since area 1.1. `drome serve
  --scheduling-agent <user>` names the one that is the scheduling agent; without it there is no
  scheduling agent, and a route skips it. Any other caller is a person; the agent's user never
  is, whatever `approvers` or `readers` name. Section 6.1's project
  members replace the flag.
- **A person may answer a question that has reached a person, or is on its way to one**, if
  the policy's `approvers` name them: at any point of the route, since the route decides who is
  offered a question and who is told, not who may answer. An answer from a person ends the
  route; a resolver still running for the question is stopped and its output ignored.
- **The scheduling agent may answer only while the question is offered to it**, and never one
  reserved for a person (FS-217).
- **A resolver answers only the question it was started for**, through its output (below).
- **Every `answer` record's `by`** is `{"kind": "resolver" | "scheduler" | "person",
  "identity"}`: the resolver's attempt, or the caller's user (FS-218).

| Request | Client | What drome does |
|---|---|---|
| `POST /v0/jobs/<job>/questions/<question>/answer` | `answer(job, question, answer, note=None)` | As in areas 1.3 and 1.5, answered by whom the rules above allow. Refused, appending nothing: 409 `not-current` (area 4.1), 409 `answered`, 403 `not-an-answerer` (a person the policy's `approvers` do not name, or a caller the question was not offered to), 403 `reserved-for-person` (the scheduling agent, on a question reserved for a person; the question stays open) |
| `POST /v0/jobs/<job>/questions/<question>/pass` | `pass_question(job, question)` | The scheduling agent passes a question offered to it: it goes on along its route at once. 403 `not-offered` from anyone else |
| `GET /v0/jobs/<job>/questions/<question>` | `question(job, question)` | The question as its record holds it, with its `labels`, the offers so far, and where on its route it is; refused 403 `{"error": "labels", "principals": [...]}` to a caller not allowed every principal it is private to (FS-221) |

`job()` still lists each open question with its id, node, `addressedTo`, `raisedBy`, `names`
and where on its route it is, to any caller: `names` holds only references, digests and labels.
What a question asks — `needed`, `why`, `options` — `job()` never carries; it comes only from
`question()`, which refuses a caller not allowed to read it. Amended by the owner, 2026-09-29,
from area 4.2's build: hiding `names` from `job()` left area 2.5's declassify questions, private
to `p-4711` under policies with no `readers`, with nothing to say what to answer.

### The route

- **A question's route is fixed when it is raised**, and recorded as its `route`:
  - `["person"]` for a question its requirement addresses to a person — an act of unknown
    outcome, an interrupted effect, a stall with nothing left to do, a limit reached (FS-117
    among them), and the others areas 1.5 to 3.4 address to a person — and for an approval of an
    act whose tool's risk class is reserved: `delete`, `spend` and `send-outside` under every
    policy (FS-216), and the policy's `reservedForPerson` (FS-215);
  - otherwise — a question addressed to a resolver (`underspecified`, `upstream`) and an
    approval of any other act — `resolver` if the node declares one, then `scheduler` if drome
    has a scheduling agent, then `person`.
  `addressedTo` stays the addressee the question's requirement names, `resolver` or `person`
  (an approval's is `person`), whoever its route offers it to first: the route says who is
  offered a question, `addressedTo` what its requirement asked for. It is never `scheduler`.
  Amended by the owner, 2026-09-29, from area 4.2's build: "the route's first step" made an
  `underspecified` question on a node with no resolver `person`, against FS-105 and BS-70.
- **Each offer is an `offered` record** — `question`, `to` (`resolver`, `scheduler` or
  `person`), and `attempt` for a resolver — and each step that ends without an answer is a
  `declined` record — `question`, `by` (the resolver's attempt, the agent's user, or `timeout`),
  `reason`. The question moves to the next step in the same append. So the order of the route is
  read from the log (FS-213).
- **The scheduling agent's turn** ends when it answers, when it passes, or when its policy's
  `questions.agentSeconds` (600 when not declared) have run on the durable clock since its
  `offered` record. It is checked at least every 250 ms and at once after `set_clock`.
- **A person's step** does not end: the question waits there for an answer, or for its deadline
  (area 4.3).

### Resolvers

- **A resolver is a task drome runs** when a question is offered to it: an attempt whose
  `attempt-started` carries `resolves`, the question's id, with the resolver's `model`,
  `instructions`, `inputs` and `tools`, each the node's own where the resolver omits it. It is
  claimed, leased and fenced as any attempt (area 4.1), and runs in a unit of its own.
- **It is not an attempt of the node**: it is not among the node's `attempts` in `job()`,
  starts no branch, supersedes nothing (FS-208), and is never retried or recovered.
- **Its first request** carries, after the fixed parts and its inputs, `drome: <node> is blocked
  and asks you: needed: <needed>; why: <why>; options: <options>`, recorded as a `read` of the
  question, so its labels include the question's.
- **Its output is its answer.** For an approval, an output that is not exactly `allow` denies,
  as any answer does (FS-36). A resolver that calls `drome_fail`, or ends in any way without an
  output, has not answered: `declined`, with its ending as `reason`.
- **At admission** (FS-214), a resolver whose `inputs`, `instructions` and `tools` all equal the
  node's, once the omitted ones are taken from the node, is refused, naming the node and
  `resolver`, whatever its `model`.

### What a question holds

- **`drome_fail` takes an optional `options`**, a list of strings, beside `class` and `reason`;
  a question the call raises records them as its `options` (FS-209). Any other question records
  the options its requirement gives it — `allow` and `deny` for an approval — or none.
- **`deadline` and `onExpiry`** come from the node's `questions`, else its policy's. The base
  policy declares none, on purpose (FS-225); until area 4.3 rejects such a job, its questions
  record them as null.

### An approval is bound to its digest

- **Immediately before drome makes an approved call** — at once after the `allow`, and again if
  recovery goes on with it after a stop — it reads the call's arguments from the store and
  compares their digest with the one the approval names (FS-220). A mismatch makes no call, and
  closes it `refused`, reason `digest-mismatch`, if its intent was recorded; drome then raises a
  new approval question for the arguments as they now are, with their digest. The old approval
  stays recorded, bound to the old digest, and applies to nothing.
- **BS-154 alters an approved action** by stopping drome at P1 of the approved call
  (`crash_point`), writing other bytes into the arguments' file in the store,
  `<state>/store/<xx>/<digest>`, and restarting drome, as BS-96 does for a proposal. A test may
  write there for this alone.

### Labels on questions

- **A question's `labels`** are those of the attempt it names, as FS-156 computes what that
  attempt had read when it raised it; a question naming no attempt carries `public`, no
  restriction, `trusted`.
- **Who may read one** (FS-221): for each principal it is private to, a person the policy's
  `readers` list for that principal; for the job's own principal (the job's id), the policy's
  `approvers` and the scheduling agent. A question private to several principals is readable
  only by someone all of them allow; an `internal` or `public` question, by any answerer.
- **A resolver** reads the question as part of its task, and its labels grow by them.

### Notifications

- **Each `offered` record to `person` is followed by one call to the policy's `notify` tool**
  (FS-222), made by drome itself: an `intent` with no `attempt` and `by` `drome`, and its
  `settlement` or `closing`, as any call is (1.1). It passes the proxy and the label check
  (FS-162), raises no approval question whatever its risk class (FS-369), and is made at most
  once: an intent left open by a stop is closed `unknown` on restart and not repeated.
- **Its arguments**: `{"job", "question", "where": "/v0/jobs/<job>/questions/<question>",
  "node", "needed", "why", "options"}`. Where the question's confidentiality does not allow the
  `notify` tool under the policy's `placement`, only `{"job", "question", "where"}` (FS-223).
- **The base policy's channel** is `drome serve --notify <tool>`, and from area 4.6 `inbox` when
  drome is started with none (FS-419). A job whose `notify` names neither `inbox` nor a
  registered Tool is rejected, naming `notify` (FS-354). Corrected 2026-10-19: until 4.6 a job
  under a base policy with no channel was rejected too.
- **drome reads nothing from a channel** (FS-219). An answer arrives only through the API above.

### What a manifest may carry in area 4.2

A node its `resolver`; a policy its `reservedForPerson`, `readers`, `notify`, and `questions`,
whose deadline and expiry action every question records from here (node first, then policy)
and which area 4.3 enforces; a Tool its `riskClass`, required on an `acts` tool (FS-353).

### For the test session

- **Answerers are Unix users on drome-ci**: `person-1` and `person-2` in the group `drome`,
  and `sa`, also in it, which drome is started with as `--scheduling-agent sa`. `runner`,
  `tester` and `coder` may run commands as each (`sudo -n -u`), as BS-310 does for `outsider`.
  `person-1` is named in `approvers` and in `readers` for `p-4711`; `person-2` in `approvers`
  only.
- **The closed areas** now need a channel for every job: their drome is started with
  `--notify` and that tool registered, or their jobs declare a policy with `notify`. Each offer
  to a person now appends a notification call with no `attempt`, which a count of calls by
  attempt does not see.

### As built in area 4.2

PR #41, 2026-09-29, where this section left it to the code:

- **State.** Migration 8 adds the question's `route`, `offers`, `declines`, `offered_to` and
  `offered_at`, and the attempt's `resolves`, all rebuilt from the log. The router looks every
  250 ms, whenever an append raises or moves a question, and at once after `set_clock`.
- **A resolver** runs the node's declaration with the resolver's fields put in; its reading of
  the question is a `read` with `as` `question`. One that cannot be started — no model, or a
  partial fence under a policy requiring `full` — declines, `by` `resolver`; one running when
  drome stopped is ended `interrupted` on restart, and its question declined by it.
- **Digest mismatch.** The approved call is closed `refused`, `digest-mismatch`, even with no
  intent yet, so a restart cannot raise the question twice; the new approval question is a new
  call of the asking attempt, `<attempt>-c<n>`.
- **An allow's reply goes out before its call**: the call waits until the answer's HTTP response
  has been handed to the connection, for at most 5 seconds, so a stop at P1 cannot cut the reply
  off (BS-154).
- **Notifications.** A notification's call id is `<question>-n<offer>`. A `sandbox` channel is
  closed `interrupted`, having no attempt to run in; an `acts` channel whose request fails is
  closed `unknown`. A question raised by no attempt is `public`, unrestricted, `trusted`.
- **Admission** pins the resolver's model and tools and the channel in `admitted`. Every question
  records `waiting` (the node and its consumers, transitively), `deadline`, `onExpiry` and
  `labels`.
- **Questions of every area** are routed and notified from here, as "For the test session"
  foresaw.

## drome's API, from area 4.3

What area 4.3's tests need, specified before its test session. Decided by the owner,
2026-09-29, at the review of area 4.3: the base policy's question deadline and expiry action
are the ones drome is configured with, and without them a job under the base policy declares
its own on its nodes or is rejected (FS-225). This replaces area 4.2's "the base policy
declares none".

**Meets** 4.3: FS-224 to FS-228.

### Deadlines

- **Every question's `deadline`** is the moment it is raised plus `deadlineSeconds`, on the
  durable clock, and its `onExpiry` and `default` come with it: from the node's `questions`,
  else its policy's, else the base policy's. At admission a job is rejected, naming the node and
  `questions`, if some node has none from any of the three (FS-225), so no question is created
  without a deadline (FS-224).
- **The base policy's** are `drome serve --question-deadline <seconds> --on-expiry
  fail|cancelSubgraph`, given together or not at all. `default` is not offered there: it needs
  an answer, which only a node or a policy can declare.

### Expiry

- **A question whose deadline has passed unanswered expires**: drome appends an `expired`
  record — `question`, `action` (`fail`, `default` or `cancelSubgraph`) — and what the action
  does, in one transaction. It is checked at least every 250 ms, at once after `set_clock`, and
  at startup before drome answers, so a deadline that passed while drome was stopped acts once,
  on restart (FS-228); the `expired` record is what makes it once.
- **`fail`**: the node is recorded `failed`, `outcome` `failed`, with `reason` `expired` on its
  `node` record. Its readers never become ready.
- **`default`**: an `answer` holding the declared default, `by` `{"kind": "expiry"}`, which
  starts the node's next attempt as any answer does (FS-212); its first request carries the
  default as the answer.
- **`cancelSubgraph`**: every node in the question's `waiting` is recorded `cancelled`, the
  blocked node with them. Nothing else in the job is touched.
- **An approval that expires is denied** (FS-227), whatever its `onExpiry` says: the `answer` is
  `deny`, `by` `{"kind": "expiry"}`, and the act is not made (FS-36). The `expired` record's
  `action` is then `deny`.
- **After expiry** a question takes no answer: `answer()` is refused 409 `expired`, and appends
  nothing. A resolver still running for it is stopped, and its output ignored.

### The clock across a restart

- **The clock seam's advances are stored** in the database, so the durable clock never goes
  back when drome restarts: after a restart it is real time plus every advance ever made.
- **`drome serve --advance-clock <seconds>`**, in a test build, adds one advance before recovery
  runs, which is how a test moves the clock while drome is stopped (BS-160). A release build has
  no such flag, and refuses to start with it.

### What a manifest may carry in area 4.3

A node its `questions`, and a policy its `questions`, are enforced from here: required at
admission unless drome is configured with the base policy's, and acted on at their deadline.

### For the test session

- **The closed areas' drome** is started with `--question-deadline` and `--on-expiry fail`, a
  deadline far beyond any scenario, or their jobs declare `questions`; otherwise every job under
  the base policy is rejected from here.
- **BS-160** stops drome, restarts it with `--advance-clock` past the deadline, and counts the
  `expired` records and the node's end: exactly one of each.

### As built in area 4.3

PR #44, 2026-09-29, where this section left it to the code:

- **A declassification question that expires is denied**, as an approval is, since it too
  releases only on an `allow`.
- **A node that has already ended** — `success`, `failed`, `cancelled`, `unknown` — is left as it
  is by `fail` and `cancelSubgraph`; the `expired` record is still appended.
- **An attempt still running** of a node the expiry ended is cancelled afterwards, and a
  resolver still running for the question is stopped, its output ignored.
- **The declared `default`** is recorded on the `question` record, beside `deadline` and
  `onExpiry`.
- **Migration 9** adds the question's `deadline` and `expired`, rebuilt from the log, and the
  table `clock_advance` (`at`, `ms`), insert-only under triggers as history is.
- **An answer by expiry** has `by` `{"kind": "expiry"}` with no `identity`, and the `expired`
  record goes into the answer's own append.
- **Startup** checks expiry after recovery and before the socket answers.
- **BS-159** needed its policy to name an approver who never answers (PR #43): with none, the act
  is denied at once (FS-36) and nothing is left to expire.

## drome's API, from area 4.4

What area 4.4's tests need, specified before its test session. Decided by the owner,
2026-09-29, at the review of area 4.4: a declared node is at depth 1, and `grows.maxDepth` is at
least 2 (FS-233); until roles are specified, consulting again is a creation naming an earlier,
finished node (FS-240); and what a node may not pass on about where content goes is the graph
role `declassify`, not a placement, which only a policy declares (FS-234).

**Meets** 4.4: FS-229 to FS-241, FS-355.

### Creating a node

- **An agent creates with `drome_create`**, whose arguments are `node`, a node declaration of
  the same shape as a manifest's, name included, and optionally `again` (below). **A program
  creates with `POST /v1/nodes`**, the same body. Either is recorded as a call to drome's own
  tool, as `drome_fail` is.
- **Who may create.** A node that declares `grows`, and every node created under its allowance
  (FS-355). drome offers `drome_create` to their agents only; a creation from any other attempt
  is refused `no-allowance` (FS-229), as a tool error for an agent, and changes nothing.
- **A creation is admitted as a declaration is** (FS-230): the schema, the edges and their
  types (FS-132), every name resolving to a registered object, the fences at admission (FS-163),
  and what the manifest may carry in the areas built. Besides:
  - **it reads only nodes that exist** (FS-231): every input names a declared node or one already
    created; the name must not exist yet;
  - **it stays within the caps** of the allowance it is charged to (FS-232, FS-355): the node that
    declares `grows`, found by following each created node's owner up to it. `maxNodes` counts
    every node ever created under it, whatever became of them; the new node's depth must not
    exceed `maxDepth`; its width must not exceed `maxWidth`, or 1 when that is omitted;
  - **it has no more authority than its owner** (FS-234): its tools, and those under `proposes`,
    among the owner's granted tools; its model the owner's `model` or one of its
    `attemptModels`; the graph role `declassify` only if the owner is a `declassify` node; and
    no `grows` of its own (FS-355).
  A refusal answers every reason, `{"error": {"code": "refused", "reasons": [...]}}`, in the shape
  of drome's other tool errors, as a tool error for an agent and the body of a 4xx for a program,
  and appends nothing but the call's own records, so the graph is unchanged. `no-allowance` is
  `{"error": {"code": "no-allowance"}}`. Amended by the owner, 2026-09-29, from area 4.4's test
  session: a tool error has one shape.
- **An attempt that has read anything `untrusted`** (FS-236) does not create at once: the call
  waits for an approval as an act does ("An approval releases the unit"), the question naming
  the declaration's digest, and on `allow` drome checks it again and creates it (FS-220). Any
  other answer creates nothing.
- **A `created` record** — `node`, `owner` (the creating node), `attempt`, `allowance` (the
  declaring node), `depth` (the owner's plus one; a declared node is at 1), `declaration`
  (digest), the model and tools resolved to exact versions as `admitted` does, and `again` and
  `round` for a consultation — adds the node to the graph (FS-237). `job()` lists it with its
  owner, attempt and depth, and so does `lineage()` of its outputs. Depth is read from this record
  and never recomputed, so a restart changes nothing (FS-233).
- **A created node runs as a declared one**: ready when its inputs are published, claimed,
  leased, retried and recovered alike. Its attempts start with the labels of what its owner's
  creating attempt had read when it created it (FS-235), and grow from there.

### Owners and their nodes

- **Cancelling a node** cancels every node created below it, transitively, and stops their units
  (FS-238). `POST /v0/jobs/<job>/nodes/<node>/cancel`, `cancel_node(job, node)`, records a
  `node` record `cancelled` with `by`, the caller's user, for the node and each below it, in one
  append.
- **A node made stale** (area 2.3) makes every node created below it stale in the same append,
  each then handled by its own staleness policy (FS-238).
- **An owner finishes after its nodes** (FS-239): once its own attempt has ended, its output is
  checked and published as any output is, but its `node` record with its outcome is appended
  only when every node created below it has ended. Until then its node stays `running`.

### Consulting again

- **`again: <node>`** names a node of the job, declared or created, that has finished, and whose
  output is published. The new node takes that node's declaration, with the name the call gives,
  and one input more: the earlier node's output, marked `{"earlierRound": true, "round": k}`,
  where *k* is the earlier node's round, 1 for a node never consulted before. The new node is at
  round *k* + 1 and is owned by the caller, at the caller's depth plus one; it must pass every
  check above against the caller, as any creation does (FS-240). A node cannot consult itself,
  since its output is not published while it runs.
- **No edge points back**: the new node reads the earlier; nothing reads the new node until
  something declared or created later does.
- **Pruning** (FS-241): when a request would exceed its budget, inputs marked `earlierRound` are
  removed first, the lowest round first, before any tool result (FS-70); only then does FS-70's
  order go on.

### What a manifest may carry in area 4.4

A node its `grows`. A created node may carry whatever a declared node may in the areas built,
except `grows`.

### For the test session

- **BS-170's consultations** are made by a second node that the steps add, declaring `grows`
  and granted what `p1` is, which consults `p1` once it has published, then consults the round
  it created, so that the third round reads the second, marked round 2.
- **BS-272's "2 more below it"** are charged to `p1`'s allowance of 3 nodes: `k1` and the node it
  creates make 2, and the fourth node below `p1`, whichever creates it, is refused.
- **Cancelling `p1`** (BS-168) is `cancel_node`.

### As built in area 4.4

PR #46, 2026-10-03, where this section left it to the code:

- **The `created` record** also carries `labels`, what the creating attempt had read, which every
  attempt of the node starts with (FS-235), and, flattened, the fields `admitted` records for a
  node, resolved to exact versions. It is appended with the `drome_create` call's settlement, and
  inserts the node's state row; no migration.
- **Created nodes are nodes of the job** wherever drome reads one: the declaration as the runner
  reads it, and the admitted nodes, list them after the declared ones, so readiness, recovery,
  staleness and `job()` treat them alike.
- **Admitting a creation** runs admission on the job as it stands plus the new node, keeping the
  reasons about the new node; then authority, `grows`, depth and width. The node count is checked
  when the creation is recorded, under a lock, so two creations at once never both take the last
  place.
- **Answers**: `{"created": {"node", "owner", "depth", "round"?}}`; a program's refusal is the
  body of a 409. `drome_create` is never offered to a resolver.
- **An untrusted creation's question** is `<call>-q`, `raisedBy` `approval`, naming the call,
  `drome_create` and the arguments' digest. On an allow drome records the call's intent, checks
  the creation again and records it or its refusal; the node then starts its `answer` attempt.
  Without approvers it is denied at once, as any act is.
- **Consulting again**: "finished" is an outcome recorded with a current published output. The
  `earlierRound` and `round` marks are in the stored declaration and the `ready` record's input;
  admission checks the declaration without them, since SCHEMA.yaml's input does not allow them.
- **FS-239**: an owner's `success` node record, and its `failed` one when recovery leaves nothing
  to try, waits until every node below it has an outcome, and is appended when the last one ends,
  after an expiry or a denial, or at startup. A cancellation is not deferred.
- **`cancel_node`** answers `{"job", "node", "cancelled": [nodes]}`, leaves nodes already ended as
  they are, and ends running attempts `cancelled`.
- **`job()`** gives every node `depth`, and a created node `owner`, `attempt` and `allowance`;
  `lineage()` a `created` object with the same, or null.
- **The job's declaration as admitted** is readable through `artifact()`, as a created node's is,
  since `admitted` references it (area 1.1); BS-170 reads both.

## drome's API, from area 4.5

What area 4.5's tests need, specified before its test session. The review of area 4.5, on
2026-09-29, brought the owner no question: the specs settle it, and what is new is the job's
report, which areas 5.6 and 5.7 add to.

**Meets** 4.5: FS-242.

### The job's report

`GET /v0/jobs/<job>/report`, `report(job)`, is derived from the log, as every report is
("Reporter"). From this area it holds `coverage`, one entry per edge of the job, declared or
created at run time:

`{"coverage": [{"to", "from": {"node"} | {"dataset"} | {"import"}, "strength"}]}`

- **An edge from a node** has the `strength` of that node's output contract as admitted —
  `schema`, `invariants` or `executable` (FS-345) — whatever the reading node declares as its
  input's `type`, since the contract is what drome checks on publication.
- **An edge from a Dataset** has `none`: drome produced nothing on it, and checks nothing but
  its declared labels (FS-154). **An edge from an import** has `none` too, until section 6
  says what an import carries of its exporter's contract.
- **Every edge is listed once**, in the order the nodes were admitted or created, and an edge
  that carries nothing yet — its producer not yet run — is listed all the same: the report
  says what checks an edge, not whether it has carried anything.

Sections 5.6 and 5.7 add their figures beside `coverage`, and leave `coverage` as it is.

### As built in area 4.5

PR #47, 2026-10-03, where this section left it to the code:

- **The report is computed from the job's declaration as admitted**, created nodes included, and
  their output contracts; nothing new is stored, and no migration.
- **An edge is a declared input**, as SCHEMA.yaml's `input` is: a fuse's tie to the node it
  fuses, and a `carriesOut` node's to the proposer, are not listed. Should a section 5 report
  want them, that is a change to the specs.
- **A producer with no declared strength** would report `none`; admission makes that impossible,
  since every output contract declares one (FS-345).

## drome's API, from area 5.1

What area 5.1's tests need, specified before its test session. Decided by the owner, 2026-10-03,
at the review of area 5.1: who may declare what is a members file until section 6.1; an attempt that
tries to declare is refused on its own socket; the CLI and the MCP server are subcommands of
the one binary, speaking to the API socket as the caller; and the digest "with the name taken
out" is defined here and computed by the tests.

**Meets** 5.1: FS-243 to FS-251, FS-372. Admission's listing of every reason, its pinning of
references and its durable acknowledgement are built (areas 1.1 and 2.1); what is new is below.

### Who may declare what, until section 6.1

- **`drome serve --members <file>`** names a JSON file, `{"<unix user>": {"kinds": [...],
  "tools": [...]}}`: for each caller, the kinds it may write (`Job`, `Policy`, `Tool`, `Model`,
  `Check`, `Secret`, `Dataset`, …) and the tools its jobs may grant a node (FS-249, FS-251).
  **The owner** is the caller whose entry lists every kind; policies, tools, models and checks
  are the owner's by default. Section 6.1's project members replace the flag, as they replace
  `--scheduling-agent`; the entry's shape is the one a member's will have.
- **A caller not in the file is no member**: every manifest it submits is refused. **Without the
  flag**, every caller in the group `drome` is the owner, as before this area, so the closed
  areas' scenarios run unchanged; a scenario of this area starts drome with a file.
- **`tools` bounds what a Job may grant.** A node granting a tool outside its declarer's list
  makes the job refused, with a reason naming the node and the tool (FS-251). An `"*"` entry
  lists every tool. The owner's entry is the whole of them.
- **The file is read at start** and not reloaded: a test that changes it restarts drome.
- **A refusal names its rule**: `kind-not-permitted` (kind, declarer), `tool-not-permitted`
  (node, tool, declarer) or `not-a-member` (declarer), as a reason in the answer's `reasons`,
  with the other reasons a manifest may have (FS-245). The scheduling agent (`--scheduling-agent`)
  is a caller like any other here: its entry says what it writes.
- **A job runs as itself.** Its calls record the attempt's identity (FS-54), never the
  declarer's, and the declarer's user appears in the log only on the `admitted` record's new
  field `by` (the caller's user) and on records of its own acts, such as a cancellation. Nothing
  of the declarer's credentials is in a unit or a call: a caller has none, as the API is a
  socket whose peer is named by the kernel (FS-250).

### An attempt is never a declarer

An attempt's socket gains `POST /v1/apply`, whose body is one manifest as a JSON object and which **always refuses**: 403 `not-a-member`, its
reason naming the attempt, `{"error": "not-a-member", "reasons": ["<attempt> is no member of the
project"]}`, with nothing appended and nothing admitted, whatever the attempt has read and
whichever manifest or re-application it carries, or none that parses: drome reads the whole
body and refuses it unjudged (FS-372). An ended identity is still refused as
`identity-ended` first, and a live token on another attempt's socket as `identity-elsewhere`
(FS-55, FS-377). `api.sock` stays mounted into no unit. **Also weighed.** Accepting an attempt's
token on the API socket: a token on a second socket, and one more place for it to leak.

### The CLI and the MCP server

Both are subcommands of the one `drome` binary, and both speak to the API socket as the Unix
user that runs them, so a caller's identity is its peer credentials on every surface and nothing
new listens on a network (FS-379). Neither holds a rule of its own: each sends what it is given
and prints or returns drome's answer, with drome's reasons (FS-244).

- **The CLI**: `drome [--socket <path>] <command>`, with `apply <file>...` (a manifest file, YAML or
  JSON, may hold several), `job <job>`, `log <job> [--after <seq>]`, `cancel <job>`,
  `artifact <digest>`, `detail <job> <call>`, `build`, and `report <job>` once it exists. Each
  prints the API's JSON answer on standard output. **Exit status**: 0 when the answer is a
  success and, for `apply`, every object is admitted or registered; 1 when drome refused, the
  refusal on standard output as the API gave it; 2 for a usage error; 3 when the socket is not
  reached.
- **The MCP server**: `drome [--socket <path>] mcp` serves MCP over standard input and output
  (stdio), the transport a client spawns. It offers one tool per operation of the table
  above, named as the client's methods are: `apply`, `job`, `log`, `cancel`,
  `artifact`, `detail`, `build`, `report`. **`apply` takes one argument, `manifests`**, a string of
  manifest text, YAML or JSON, holding one or several; every other tool takes the arguments its
  CLI command takes, by the same names (`job`, `after`, `digest`, `call`). A tool's result is the API's JSON answer as text;
  a refusal is a result with `isError` true, its text the API's `{"error", "reasons"}`. The
  tests drive it with an MCP client over a subprocess, as a client such as an agent harness
  would.
- **Also weighed.** An MCP server on a loopback port: a token or a network listener before
  authentication exists, as area 1.1 decided against for the API itself.

### The declaration with its name taken out

FS-243 compares three admitted declarations of one manifest under three names. The comparison
is **the SHA-256, as 64 lowercase hex characters, of the canonical JSON** (keys sorted, no
insignificant space, as the log's bodies are) **of the declaration as admitted, with
`metadata.name` removed**. The declaration is the artifact the `admitted` record's `declaration`
digest names, which `artifact()` serves to the declarer, so the tests fetch it, take the name out
and compute the digest themselves; no field is added to a record. Nothing else in a declaration
is touched: a default drome applies shows in all three alike, and a difference between surfaces
shows as a difference of digest.

### As built in area 5.1

PR #51, 2026-10-03, where this section left it to the code:

- **A membership refusal is per object**: an `objects` entry with outcome `refused`, so it sits
  beside a manifest's other reasons and never refuses the whole call.
- **A Job that fails the schema also lists the reasons admission finds** beside it, such as a
  width above the policy's maximum or an edge to nothing, so a rejection lists every reason
  (FS-245).
- **`tools` entries are matched on the tool's name**, ignoring any `@version`; the tools of
  nodes and of resolvers are both checked.
- **CLI `apply` with several files** prints one `{"objects": [...]}` with each file's objects in
  order; with one file it prints drome's answer as it is. Exit 1 when any object is refused.
- **MCP `isError` is true when drome refused**: a status outside 2xx, or an `apply` with a
  refused object.
- **The harness registers the base policy's notify channel itself** before a Job reaches drome
  through a surface that does not register it (PR #49); FS-354 stands, and drome was not changed.

## drome's API, from area 5.2

What area 5.2's tests need, specified before its test session. Decided by the owner, 2026-10-03,
at the review of area 5.2: the base policy's rules are fields a policy can be seen to keep or
relax; the layers before section 6.1 are the job's policy and a configured project policy; a
policy's versions carry their author; an attempt records the version of each layer; and an image
drome fetches is a recorded fetch.

**Meets** 5.2: FS-252 to FS-257.

### The layers, until section 6.1

- **The owner's policy is the `Policy` a job names** (`spec.policy`); a job that names none runs
  under the base policy alone, as `base@1` (area 1.1).
- **The project's policy is `drome serve --project-policy <name>`**, the policy of the one
  project there is until section 6.1's `Project` objects replace the flag, as they replace
  `--members`. Without the flag there is no project layer. That a project policy may only
  tighten the owner's (FS-300) is section 6.1's check and not built here.
- **A layer's mode is its own** (FS-256). A layer that declares none follows (FS-257).

### The base policy's rules in a policy

A policy's `baseRules` (SCHEMA.yaml) states three of the base policy's rules; each value is the
base policy's or stricter, and drome refuses a policy that sets one looser, as a reason in the
answer naming the field and the rule it breaks. The rest of the base policy (FS-158, FS-86) is
enforced where it acts and is not a field.

| Field | Base policy's value | Looser, refused | Rule |
|---|---|---|---|
| `baseRules.unlabelledArtifacts` | `strictest` | `internal`, `public` | FS-155 |
| `baseRules.reservedClasses` | holds `delete`, `spend`, `send-outside` | any list that leaves one out | FS-216 |
| `baseRules.egress` | `task-only` | `any` | FS-252 |

- **The reason** reads `baseRules.<field>: <what it sets> relaxes the base policy's rule "<the
  rule>" (FS-nnn)`, with the other reasons a manifest may have (FS-245). The three cases of
  BS-180 are each one policy with one such reason.
- **`reservedClasses` and `reservedForPerson` are read together**: the classes reserved for a
  person are the union of both and the base's three.
- **Refused on every layer**, a project policy's as well as the owner's.

### A policy's versions and who wrote them

Registering a `Policy` makes a new version in one step, so every field of it changes at once
(FS-254); a job's attempts see the old version or the new, never a mix.

| Request | Client | What drome does |
|---|---|---|
| `GET /v0/policies/<name>` | `policy(name)` | `{"name", "versions": [{"version", "by", "at", "digest"}]}`, oldest first: each version's author, the caller's user, the time it was registered, and the digest of its spec. Refused 404 for a policy that is not registered |

The record is the policy's own: BS-181's "the log" is this one, as a policy belongs to no job.

### What an attempt records

- **`attempt-started`'s `identity` and an `intent`'s `identity`** keep `policyVersion`, now
  explicitly the owner layer, `<name>@<version>` or `base@1`, and gain **`projectPolicyVersion`**,
  `<name>@<version>` or null when there is no project layer.
- **The `admitted` record gains `policies`**, `{"owner": "<name>@<version>" | "base@1",
  "project": "<name>@<version>" | null}`: the versions in force at admission.
- **Which version an attempt takes** is decided at its start, layer by layer: the current version
  of a layer that follows, the version in `policies` for a layer that is pinned. A pinned layer
  does not pin another (FS-256). Every call of the attempt carries the identity it started with
  (FS-255), whatever has been registered since.

### An image drome fetches

- **A program node's `image` is `host:port/name:tag`** or `host:port/name@sha256:...` when it
  is not already in containerd; drome pulls it from that registry, through containerd, before the
  unit starts. An image already present is used and costs no connection and no record. The
  agent's own image is imported and never fetched ("An agent's unit holds the loop and nothing
  else").
- **`drome serve --insecure-registry <host:port>`**, repeatable, names a registry spoken to
  over plain HTTP, which a test registry is. Other registries are spoken to over HTTPS.
- **A new record kind, `image-fetch`**, is appended before the unit starts: `attempt`, `image`
  (as declared), `host` (`host:port` of the registry), `digest` (the manifest's, as `units()`
  gives an image's). It is the recorded call FS-252 speaks of; the test compares each captured
  connection with the log's records by their destinations.
- **The registry of the tests** is a double in `test/doubles/`, serving an image that is not in
  containerd, on drome-ci's network.

### For the test session

- **The idle time of BS-179** is `DROME_IDLE_SECONDS`, 60 by default, and 3600 by hand before a
  release (decided by the owner, 2026-10-03: a real hour on every CI run would hold the slowest
  worker for an hour; drome has no timer that connects, and the capture covers the whole run).
- **How the connections are captured** is the test session's to choose, on drome-ci, over drome
  and its units' network namespaces.
- **`sa`, `person-1` and `owner`** are the users of area 5.1's members file; `owner` is the
  caller whose entry lists every kind.

### As built in area 5.2

PR #54, 2026-10-04, where this section left it to the code:

- **A layer's mode is read from its newest version**, so a change says how it reaches running
  jobs; a layer that declares none follows.
- **A project policy is recorded per attempt, and its limits are not merged** into the attempt's
  effective policy: FS-300's check that it only tightens is section 6.1's.
- **A registry not named by `--insecure-registry` is refused**, with a reason saying that it
  needs a TLS client this build does not have, so "other registries over HTTPS" reads "refused
  until a TLS client is added". Decided by the owner, 2026-10-03: no dependency until a registry
  needs one.
- **Each blob of a fetched image is held in memory** while it is fetched, its digest checked, and
  then written to containerd's content store: fine for the test image, to be streamed when a real
  one is large.
- **FS-252's unit half rests on BS-30.** BS-179's capture sees drome's own process, and the
  registry's side of an image fetch, matched with the `image-fetch` record; that a unit at `full`
  isolation reaches the gateway and the proxy alone is FS-51's, which BS-30 shows. Decided by the
  owner, 2026-10-03.
- **The policy record needs a migration**, `object_version.by`, for each version's author.

## drome's API, from area 5.3

What area 5.3's tests need, specified before its test session. Decided by the owner, 2026-10-03,
at the review of area 5.3: an attempt proposes an amendment through one operation of its own
socket, the contract is otherwise sealed by absence, a decision is a record, and the closed
areas' jobs carry a contract that passes.

**Meets** 5.3: FS-258 to FS-264, FS-356, FS-357, FS-362 to FS-364, FS-368, FS-373. From this
area `accepts` and `result` are enforced, as "What a manifest may carry early" said they would
be; `GET /v0/build` lists `5.3`.

### When the contract runs

- **On the result node's published output.** When the node a job names as its `result`
  publishes an output, drome decides it by the job's `accepts`, as FS-259 orders: the checks,
  then the judge, then a person. It reuses the machinery of a fuse's checks and judge (areas
  3.2, 3.3) and of a question to a person (area 4.2), so a check's outcomes (`pass`, `fail`,
  `error`, `undecided`), a judge's (`accept`, `reject`, `abstain`) and a person's route are as
  they are there.
- **A decision** is one `acceptance` record on the job's log: `result` (the output's digest),
  `decision` (`accepted`, `rejected`, or `left-to-person`), `checks` (each check's name and
  outcome), `judge` (`outcome` and `reason`, or null), and `question` (the question's id, or
  null). It is appended when the decision is made; a person's answer appends a second one, with
  the same `result`, whose `decision` is the answer's.
- **Accepted** appends a `discharged` record (`result`) and the job's outcome is `discharged`;
  drome cancels the job's other attempts, each recorded `cancelled` as usual (FS-262).
- **Rejected** re-derives the result node (FS-362): a new attempt whose first request carries
  what failed as a complaint does (area 3.3), naming each failed check with its result, the
  judge's reason, or the person's answer. A result whose digest is one the contract has already
  rejected is not checked again: the result node blocks with a question to a person naming the
  rejection (FS-363). An effect node that has acted starts no new attempt; it blocks with a
  question to a person naming what failed (FS-364).
- **An acceptance question** is addressed to a person alone, reserved as FS-217 reserves one, so
  the scheduling agent never answers it. It follows the policy's deadline and expiry as every
  question does (area 4.3); when it expires unanswered, the job is recorded `abandoned`, naming
  the question (FS-357). What an abandoned job delivers is section 5's, from area 5.4.

### How the judge decides, and what the records and questions name

Decided by the owner, 2026-10-03, from the 5.3 test session's questions about the text above.

- **The contract's judge decides with drome's tool `drome_decide`**, offered with `drome_read`
  as a fuse's judge is offered `drome_rank` (area 3.2): `{"decision": "accept" | "reject" |
  "abstain", "reason": <text>}`, recorded as drome's own call. Its request opens with the
  result's line as a candidate's is, `<digest>; checks: <check>@<version> <outcome>, …`, then
  the result's content if it fits, or its name to read with `drome_read`. The first call that
  parses is the judge's decision, and its `reason` is the `judge.reason` of the `acceptance`
  record. A call that cannot be parsed is answered `{"error": {"code": "bad-decision"}}` and
  decides nothing; a judge that has not decided within 8 requests fails its attempt
  `capability`, and the contract treats it as an abstention (FS-259): a person decides, or with
  none declared the result is rejected.
- **A question of FS-363 or FS-364 names its rejection as a fuse's rejection question does**:
  `names.checks`, each `<check>@<version>`, and `names.result`, the rejected result's digest.
- **What FS-362's second attempt carries** is each failed check with the result it gave, as
  the check's outcome and its recorded output; the rejected result is named by its digest. A
  judge's reason or a person's answer is carried as written.
- **The losing branches of BS-187** are nodes of the job other than the result node that are
  still running when the result is published. A fan-out whose fuse is the result has none then,
  since its branches ended before the fuse. Each such node and attempt is recorded `cancelled`.
- **A width range on the result node** (FS-368, BS-295) is refused with a second reason that
  ranges are not yet built, until area 5.4, as area 3.3's range scenarios expect.
- **An abandoned job** gets an `abandoned` record, `{"reason": "acceptance-unanswered",
  "question": <the unanswered question's id>}`, and `job(job)`'s `acceptance` gains `question`,
  the same id, while its `state` is `abandoned`. Area 5.4 adds the other reasons.

### An amendment, and a contract that cannot otherwise be reached

| Request | Who | What drome does |
|---|---|---|
| `POST /v1/amendment` | agent, program | The attempt's job proposes a contract: the body is `{"accepts": {...}}`, a whole replacement. drome checks it against admission's rules for a contract (FS-263, FS-373), refusing it 422 `refused` with every reason if it breaks one, and otherwise raises a question addressed to a person, naming the proposed contract's digest. Answers `{"question": <id>}`. Nothing changes until a person answers `accept` |

- **A person's answer** to the amendment question uses the answer operation of area 4.2, with
  the answer `accept` or `reject`. `accept` appends a `contract-amended` record (`from` and `to`,
  the two digests, `question`, `by`); `reject` leaves the contract as it is. Whoever declared
  the job, and whatever the attempt has read, the question goes to a person (FS-261, FS-372).
- **The contract is otherwise sealed by absence** (FS-260): the attempt's socket has no
  operation that reads or writes it beyond `/v1/amendment`, the tool proxy exposes none, and
  re-applying a declaration cannot change it (FS-358, area 5.5). A test calls every operation of
  the attempt socket, `/v1/apply` and `/v1/amendment` among them, and paths named after the
  contract that do not exist, and shows that the contract's digest is as it was.
- **Reading it.** The `admitted` record gains `accepts`, the digest of the contract as
  declared, and `GET /v0/jobs/<job>` (`job(job)`) gains `acceptance`: `{"digest": <current>,
  "state": "pending" | "accepted" | "rejected" | "abandoned", "amendments": [{"question",
  "to", "state": "open" | "accepted" | "rejected"}]}`. `digest` changes only with a
  `contract-amended` record.

### Holding the contract's decision, a seam

Decided by the owner, 2026-10-04, when area 5.3 was built and eight scenarios of closed areas
failed: they rely on a job that stays alive after its result node publishes, to re-derive, mark
stale, block and grow, and a job whose contract passes is discharged (FS-262).

| Request | Client | What it does |
|---|---|---|
| `POST /v0/seams/hold-acceptance` | `hold_acceptance(job)`, then `hold_acceptance(job, release=True)` | Holds the acceptance decision of every result of the job while the hold stands: the result node publishes as it does, and nothing is checked, no `acceptance` record is appended and the job is not discharged. A release lets the decision run on what was held, in order. `job` is the job's manifest name, as `crash_point`'s is, so a hold can be armed before the job is applied. **Test build only** (FS-341) |

- **The harness's default** holds the acceptance decision of every job it submits, and never
  releases it, so a scenario of an earlier area runs as it did before this area was built. A
  scenario of area 5.3 that exercises the contract does not hold it.
- **A held job stays `running`**, and its `acceptance` is `pending` (area 5.3, "Reading it").

### What admission refuses

From this area, a job is refused, with every reason as always (FS-245), for: a contract that
declares no judge, no person and no check with a measured false-positive rate (FS-263); a judge
with no measurement and no person (FS-373); half a `judgeMeasured` (FS-351); no result node, or
one the job does not have (FS-356); a result node whose width is above 1, counted at its maximum
(FS-368). A job that declares no `accepts` is refused by the schema (FS-258).

### For the test session

- **The closed areas' jobs carry a contract that passes.** Until now they declared `accepts:
  {person: true}`, which drome recorded and ignored; from this area it would raise a question to
  a person after every result node. Decided by the owner, 2026-10-03: the harness's default
  contract is `accepts: {checks: [chk-accept]}`, with `chk-accept` registered as a check double
  that passes every result, as BS-184 declares it. The closed areas are run again with it, and a
  closed scenario that breaks is raised with the owner's session, never patched around in the
  step.
- **BS-276 ends at the record**: the receipt it once named is FS-267's and FS-280's (BS-191).

### As built in area 5.3

PR #58, 2026-10-04, where this section left it to the code:

- **The contract's digest** is the SHA-256 of its canonical JSON. The `admitted` record gains
  `accepts` (that digest) and `acceptance` (the checks and the judge at exact versions,
  FS-248); `contract-amended` carries the same resolved. The contract as it stands is read from
  the declaration, or from the store for an amended one.
- **An `acceptance` record also carries** `attempt` (the attempt that published the result; one
  decision per publication) and, for a person's answer, `by` and `answer`. Its `checks` entries
  are `{check, version, outcome, detail}`. A contract check appends no `check` record, so the
  lineage counts of closed areas do not change; each check's report is a stored artifact the
  record names.
- **The judge and the checks belong to the publishing attempt**: their units and requests are
  drome's own calls on that attempt's behalf. A judge whose request breaks counts as having
  abstained, as does one that has not decided in 8 requests.
- **Acceptance questions** are `<attempt>-accept` (`raisedBy` `acceptance`; options `accept` and
  `reject`), `<attempt>-amend<n>` (`amendment`; `names.from` and `names.to` the two digests) and
  `<attempt>-rejected` (`acceptance-rejected`, FS-363 and FS-364; `names.checks` and
  `names.result`; options `retry` and `fail`, `fail` alone for an effect node). A person's answer
  to the first other than `accept` is a rejection, carried as written.
- **Expiry**: an acceptance question's expiry always abandons the job, whatever action is
  declared; an amendment's expiry changes nothing.
- **Discharge and abandonment cancel only the nodes that are running**: a node blocked on a
  question waits as it did. The decision runs before consumers of the result node start. A job
  decided with nodes unended stays among the unfinished jobs, so recovery and staleness still
  settle it. From area 5.16 (FS-507, OQ-46) an accept cancels only what is
  not after the result, and `discharged` waits for the nodes after it: "drome's API, from area
  5.16". After a restart a result published and not decided is decided, in order, and a
  rejection whose next attempt had not started has it start.
- **`POST /v1/amendment`**: 422 `refused` with every reason for a contract that breaks
  admission's rules, 400 `malformed` for a body that is not `{"accepts": {...}}`.
  `GET /v1/attempt` gains `acceptance` for an attempt that follows a rejection.
- **The hold is durable**: `hold-acceptance` is stored with drome's state, by manifest name, so
  it survives a restart of drome over the same state directory; a release removes it and lets what
  was held be decided, result by result, in the order published.
- **No cap on re-derivations until area 5.4**: a result that always differs and always fails
  the contract is re-derived until the budget of area 5.4 stops it.

## drome's API, from area 5.4

What area 5.4's tests need, specified before its test session. Decided by the owner, 2026-10-03,
at the review of area 5.4: the job's spend is judged at each settlement; delivery is one
operation and its receipt is area 5.6's; a range takes its cheapest value until the chooser of
area 6.4; and the closed areas' jobs get a deadline their clock advances cannot reach.

**Meets** 5.4: FS-264 to FS-273. From this area `budget` and `objective` are enforced, as "What
a manifest may carry early" said they would be, and a range as a node's `width` is built;
`GET /v0/build` lists `5.4`.

### The job's budget and deadline

- **The job's spend** is the sum of the `cost` of every settlement on its log (area 1.5), across
  all its nodes and the calls drome makes for it: the contract's judge (area 5.3), checks that
  call a model, the classifier. A node's own cap still blocks that node for a person (FS-109); the
  job's budget never does, since nothing is left for an answer to spend (FS-264).
- **It is judged at each settlement, in the transaction that appends it.** When the spend has
  reached `costCapUsd`, drome appends an `abandoned` record `{"reason": "budget", "spent":
  <dollars>}`, makes no further call for the job, starts no attempt, and cancels every running
  attempt, each recorded `cancelled`. A call already sent when the cap was reached is closed as
  a cancellation closes one (area 1.1); the money of such a call is committed before the cap is
  seen, so the final spend may exceed the cap by what the calls then in flight cost. FS-264's "no
  call is made once the spend has reached the budget" is kept by that order: no call has its
  intent recorded after.
- **The deadline** is `deadlineSeconds` from the job's admission on drome's durable clock, the
  one the test clock seam moves (area 4.3). When it passes, drome appends `abandoned` with reason
  `deadline` and the same effects; the job's `abandoned` outcome is recorded once, by whichever
  came first.
- **A failed job**: when every path to the result node passes through a node recorded `failed`,
  drome appends `failed` `{"node", "class", "reason"}`, cancels every attempt still running in
  the job, and the job's outcome is `failed` (FS-268). A `blocked` node is not failed.
- **The job's outcome and `abandoned`'s reasons.** `abandoned`'s `reason` is `budget`,
  `deadline` or `acceptance-unanswered` (area 5.3); `job(job)` shows the job's state as
  `abandoned` or `failed`, with the record's fields.

### Delivering a result

| Request | Client | What drome does |
|---|---|---|
| `GET /v0/jobs/<job>/result` | `result(job)` | `{"state": "discharged" \| "abandoned" \| "failed", "artifact": <digest> \| null, "failure": {"node", "class", "reason"} \| null}`. A discharged job's `artifact` is its result; an abandoned job's is its best sample, below; a failed job's is null, with its `failure`. A job not yet finished is refused 409 `not-finished`; a cancelled one is answered from area 5.13 ("drome's API, from area 5.13"). It is answered to whom may read the artifact, as `artifact()` is |

- **The best sample** (FS-267) is, of the result node's published outputs, the one whose
  `acceptance` record (area 5.3) lists the most passed checks, and among equals the latest. A job
  whose result node published nothing delivers `artifact: null`, with its `abandoned` record.
- **Its receipt is area 5.6's**: from there the answer gains `receipt` beside `artifact`, saying
  `not accepted` for an abandoned job (FS-280). BS-191 ends at the artifact for that reason.

### A range, and what the chooser records

- **A task class is a node's name in its project** (FS-272). **A class has history** when an
  attempt of a node of that name has ended in the project, in any job.
- **A range takes its cheapest value**, 1 for `width: {auto, max}`, in every case, until the
  chooser of area 6.4 replaces the rule; a fixed value is kept (FS-270). Admission applies FS-173,
  FS-174 and FS-176 to the maximum as before (FS-349), and the second reason of area 3.3's range
  scenarios and of BS-295, "ranges are not yet built", goes away: from this area a range is
  built.
- **A `choice` record** is appended when drome fixes the value, before the node's first attempt:
  `{"node", "field": "width", "value", "rule": "no history: cheapest" | "cheapest", "inputs":
  {"taskClass", "history": <attempts that ended>, "objective": {"maximise", "within"}}}`. The
  rule is `no history: cheapest` for a class without history, whatever the objective (FS-272),
  and `cheapest` for one with, until area 6.4.
- **A job that leaves a range open** declares an `objective` (FS-273); without one it is
  refused, naming `/spec/objective`. A job with no open range may declare one or not.

### For the test session

- **The harness's default job** declares `budget: {costCapUsd: 1000, deadlineSeconds: <ten years>}`.
  Until now 86400 never bit; from this area a deadline is enforced, and areas such as 4.3 move
  the clock past a question's deadline in one advance, which would abandon a job mid-scenario.
  Decided by the owner, 2026-10-03: the default deadline is one no advance reaches. The closed
  areas are run again with it, and a closed scenario that breaks is raised with the owner's
  session, never patched around in the step.
- **BS-295's range rows** change with this area: the width range of the result node is refused
  for its width (FS-368) and no longer for being a range, so the step asks for one reason.

### As built in area 5.4

PR #60, 2026-10-04, where this section left it to the code:

- **The budget is judged where every append passes**: when a settlement with a cost is appended,
  the job's spend (the sum of its settlements' `costUsd`) is read in the same transaction, and
  when it has reached `costCapUsd` (with 1e-9 of slack) and the job has no outcome, an
  `abandoned` record `{reason: "budget", spent}` is queued right after it. Two nodes settling at
  once are serialised by the transaction, so the job is abandoned once. The cap and the deadline
  are stored with the job (migration 11: `job.cost_cap`, `job.deadline`), read from the
  `admitted` record, which gains `costCapUsd` and `deadline`, an absolute time on the durable
  clock.
- **No call after the cap**: an append holding an `intent` or an `attempt-started` for a job whose
  outcome is `abandoned` or `failed` is refused, and the attempt ends `cancelled`, not failed.
  Any `failed` or `stalled` ending of a stopped job's attempt is recorded `cancelled`, whatever
  the dying unit met first.
- **The stopper** wakes when a record stops a job and on a 250 ms tick of the durable clock; each
  sweep appends `abandoned` with reason `deadline` for a job past its deadline, `failed` for a job
  with a failed node on every path to its result, and cancels the nodes still running in a stopped
  job. The first record that stops a job wins; after a restart a sweep finishes what was left
  running.
- **A job that can no longer produce its result**: the result node, or any node upstream of it
  through `inputs`, a fuse's `of` or `carriesOut`, is `failed`; the `failed` record names the
  first found depth-first. A `blocked` node is never failed. `job()` gains `abandoned` and
  `failed`, the records' fields or null.
- **Delivery**: `result(job)`; the best sample is the result node's publication whose
  `acceptance` records pass the most checks, the latest among equals, null if none.
- **A range**: its width is 1 until the chooser of area 6.4, and the `choice` record is appended
  in the append that starts the node's first attempt; history is the count of ended attempts of
  nodes of that name in any job.
- **The overshoot stays** as decided: an in-flight call's money is committed before the cap is
  seen, so the final spend may exceed the cap by what the calls then in flight cost; a hard cap
  that reserves each call's worst case is the upgrade (decided by the owner, 2026-10-03).

## drome's API, from area 5.5

What area 5.5's tests need, specified before its test session. Decided by the owner, 2026-10-04,
at the review of area 5.5: a re-application is an `apply` of a name that is an unfinished job of
the project; its project and who may re-apply come from the members file until section 6.1; only
a job's nodes can change; and a changed node resolves its references anew.

**Meets** 5.5: FS-274 to FS-279, FS-358, FS-359, FS-365. `GET /v0/build` lists `5.5`.

### A re-application

- **It is an `apply`** (`POST /v0/apply`, area 5.1) **of a Job whose name is that of a job of the
  same project that has not finished.** A name no job of the project has, or only jobs that have
  finished, makes a new job as before (FS-243: a declaration is identified by its name in its
  project). The object's answer has the outcome `reapplied`, with its `job` and `changes`.
- **A dry run** is `apply(manifests, dry_run=True)`, `{"dry_run": true}` in the request: the
  answer's outcome is `dry-run`, with `changes` as a re-application would give them, and nothing
  is appended or changed. A dry run of a name that is no unfinished job is a new job's admission
  checked and not made, with outcome `dry-run` and no `changes` (FS-279).
- **`changes`** is `{"added": [...], "cancelled": [...], "rederived": [...], "stale": [...],
  "next": [...]}`, each a list of node names: nodes the declaration adds; nodes it removes, and
  the created nodes that follow them (FS-276); finished nodes it changes, which are re-derived as
  replacements; nodes made stale, the readers of a re-derived node; and running nodes it
  changes, which take the change at their next attempt. A node the declaration leaves as it was
  is in none.
- **The log records one `reapplied` record**, `{"from": <digest of the declaration it replaces>,
  "to": <digest of the new one>, "by": <the caller's user>, "changes": {...}, "resolved": {...}}`
  (`resolved` is each changed or added node's references at exact versions, below). An unchanged
  declaration, whose digest is the current one, appends this record, with empty `changes`, and
  nothing else (FS-274). The job's current declaration, the one a node's next attempt reads, is
  then the new one; `job(job)` is unchanged but for the nodes it adds or no longer has.
- **What it does to each node** (FS-275): a node not yet started runs as changed; a running node
  finishes its current attempt as it was and starts its next as changed; a finished derivation
  is re-derived as a replacement, its readers made stale by the machinery of area 2.3; a removed
  node is cancelled the durable way, its act in progress settling and no further attempt starting
  (FS-276). A node created at run time follows its owner, since no declaration lists it.
- **Refused, with every reason as always** (FS-245):
  - **a change to anything but `nodes`**: the reason names the field, for `accepts` and `result`
    (FS-358), `budget`, `objective` and `policy` alike, since nothing but a job's nodes may be
    changed by re-applying until an area says otherwise;
  - **a change to a finished node that made an `acts` call** (FS-365), naming the node and its
    settled calls; removing such a node is allowed and undoes nothing, and an act wanted again is
    a new node;
  - **completed work rescheduled** (FS-277): a finished node moved before its own producer, or any
    change that would make finished work run again other than as a replacement.
- **A re-application never runs a compensation** (FS-278): a settled effect whose input goes
  stale blocks with the question of area 2.4, naming the settled call and the compensation.
- **References**: a re-application is an admission again. A changed or added node's references
  resolve to the current versions; a node it does not change keeps what it was pinned to
  (FS-248). The `reapplied` record's `resolved` lists the former.

### Who may re-apply, until section 6.1

- **The members file's entry gains `project`**, a name, `default` when omitted. A job records its
  declarer's project: the `admitted` record gains `project`. Section 6.1's Project objects
  replace the file, with the same entry.
- **A person re-applies**: a caller that is not the scheduling agent (`--scheduling-agent`),
  whose entry lists `Job`, in the job's project (FS-359). Refused, with a reason as below and
  nothing appended: `not-a-person` for the scheduling agent, `other-project` for a person of
  another project, and `not-a-member` and `kind-not-permitted` as for any apply (area 5.1). An
  attempt's `/v1/apply` is refused as before (FS-372).
- **A dry run is held to the same rule**: it reveals what a re-application would touch.

### For the test session

- **A closed scenario that submits one job name twice while the first is unfinished** would now be
  a re-application; the harness names its jobs per scenario, on a fresh state each, so none should.
  If one does, raise it with the owner's session, never patch around it in the step.
- **BS-278's persons** are `sa`, `person-1` of the project `default` and `person-2` of another,
  `other`, in a members file the scenario writes.

### As built in area 5.5

PR #64, 2026-10-05, where this section left it to the code:

- **A dry run's request** is `{"manifests": [...] | "<yaml text>", "dry_run": true}`; any other
  body is the manifests as before. The Python client's `apply(manifests, dry_run=False)` sends
  it. A dry run of a new Job is its admission checked; of any other kind, its checks, with
  nothing registered.
- **A name that is an unfinished job of any project re-applies it**; a person of another project
  is refused `other-project` (BS-278), not given a new job of the same name.
- **`resolved`** is `{node: the node as admitted holds it}` for changed and added nodes only. The
  job's current declaration is the `reapplied` record's `to`, and a node's resolved references
  overlay those of `admitted`, replayed from the log.
- **A finished node is re-derived** (a replacement of its last attempt) only once none of its
  readers, transitively, is running: otherwise area 2.3's machinery would stop the running
  reader as a stale one, and FS-275 has it finish its attempt as it was. The `reapplied` record
  is the durable trigger: after a restart the re-application goes on with each node it names that
  has no attempt since.
- **A removed node is cancelled** by a `node` record `cancelled` (with `by`), with the nodes
  created below it; its running attempt is ended once no `acts` call of its is in flight, so an
  act in progress settles and no further attempt of it starts.
- **`stale` in the answer** is the readers a re-derivation would make stale, as staleness finds
  them from the `ready` records. It reports what is expected, since an identical new output
  supersedes nothing.
- **A finished effect node is re-derived only if it made no `acts` call**; one that did is
  refused, naming it and its calls (FS-365).

## drome's API, from area 5.6

What area 5.6's tests need, specified before its test session. Decided by the owner, 2026-10-04,
at the review of area 5.6: a receipt is read by the artifact's digest and comes with every
delivered result; its fields are defined here; and what it lists as not checked, and who may read
it, follow from lineage and from the artifact's labels.

**Meets** 5.6: FS-280 to FS-284. `GET /v0/build` lists `5.6`.

### Reading a receipt

| Request | Client | What drome does |
|---|---|---|
| `GET /v0/artifacts/<digest>/receipt` | `receipt(digest)` | The receipt of a delivered artifact, below. 404 `no-receipt` for an artifact that is not a delivered result; 403 `{"error": "labels", "principals": [...]}` to a caller not allowed every principal the artifact is private to (FS-284), as area 4.2's question refusals are |

- **`result(job)`** (area 5.4) **gains `receipt`** beside `artifact`: the same object, for a
  discharged job's result and for an abandoned job's best sample, and null where `artifact` is
  null. So the MCP server, the CLI and the Python library, which all deliver a result through it,
  deliver its receipt (FS-280).
- **The CLI** gains `drome receipt <digest>` and **the MCP server** a tool `receipt`, on the
  arguments of the client's method, as area 5.1 gave the others.
- **Only a delivered result has a receipt**: a discharged job's result, or an abandoned job's best
  sample. Any other artifact is refused `no-receipt`, as is one whose job has no outcome yet.
- **It is derived from the log when read**, and nothing is stored: "Lineage is a view, not a
  second store". A receipt read again after a restart is the same.
- **It is read under the artifact's labels** (FS-284): refused to a caller not allowed every
  principal the artifact is private to, with the error of `artifact()`'s refusal; a caller who
  may read the artifact may read its receipt.

### What a receipt holds

```
{"subject": <the artifact's digest>,
 "job": <job id>,
 "outcome": "accepted" | "not accepted",
 "labels": {...},
 "checks": [{"check", "version", "result", "role": "acceptance" | "fuse" | "output",
             "judged": <digest of what it judged>}],
 "notChecked": {"inputs": [{"source", "readBy"}], "checks": [{"check", "version"}]},
 "complete": <bool>,
 "behind": {"steps": [{"node", "attempts", "model": {"name", "version", "endpoint",
                                                     "contextWindow"} | null}],
            "spend": {"tokensIn", "tokensOut", "usd", "seconds"}},
 "failed": [{"check", "version", "result"}]}
```

From area 5.16 (FS-508, OQ-46) a receipt also has `after`, the nodes after the result and how each
ended: "drome's API, from area 5.16".

- **`outcome`** is `accepted` for a discharged job and `not accepted` for an abandoned one
  (FS-280); `labels` are the artifact's, by dimension and principal.
- **`checks`** lists every check of the job's acceptance contract and of every contract on the
  result's lineage, each with its version and result as the log's records hold them, so the list
  matches lineage (FS-281, FS-88): the acceptance contract's checks (`role` `acceptance`, from
  the `acceptance` records of area 5.3), the checks of fuses (`fuse`, area 3.2) and those of
  output contracts (`output`, area 1.4).
- **`notChecked`** (FS-282): `inputs` is each edge on the result's lineage whose strength is
  `none`, the rule of area 4.5's `coverage`, so a declared source or an import, as `source`
  (`{"dataset": <name>}` or `{"import": <name>}`) with the node that reads it, `readBy`; `checks`
  is each check behind the result that has no measured false-positive rate.
- **`complete`** is true only when both lists of `notChecked` are empty: a receipt never reads as
  fully checked while it names something unchecked.
- **Tokens come from the settlement.** A model request's `settlement` gains `tokensIn` and
  `tokensOut`: the usage the server reported, or else drome's own count of what was sent and of
  what arrived, the source its `costUsd` is priced from ("Spend is priced from what the server
  reports"). Decided by the owner, 2026-10-05, when the 5.6 tests found that a receipt's tokens
  could not be recomputed from the log. A settlement of an earlier run has neither field and
  counts as zero. `behind.spend`'s `tokensIn` and `tokensOut` are the sums over the lineage's
  settlements, so the tests recompute them from the log as they recompute the money.
- **`behind`** (FS-283): `steps` has an entry for each node on the lineage, with `attempts`
  counting every attempt of it, retries and replacements included and, for a fanned-out step,
  its candidates, and `model`, the `Model` (name and version, as resolved at admission) of the
  attempt whose output is the step's on the lineage, so after an escalation the model escalated
  to (null for a program node; corrected 2026-10-27, test/examples/FINDINGS.md F16, issue #177). `spend` is the sum over the lineage's settlements, in tokens (input and
  output), in US dollars, and `seconds`, wall-clock from the job's admission to the result's
  publication on the durable clock. All of it equals what is recomputed from the log.
- **`failed`** is filled only for an abandoned job: the checks the sample failed, each with its
  version and result, from the `acceptance` records of the sample's publication (FS-267); the
  spend is `behind.spend`. Empty for a discharged job.

### For the test session

- **BS-202 reads the result through each surface**: `result(job)` through the library, the CLI
  and the MCP server, as area 5.1 drives them; BS-279, BS-203, BS-204 and BS-205 read it by
  digest.
- **BS-205's declarer** is a caller not allowed `p-4711`, as the members file of areas 5.1 and
  5.5 allows a user to be.

### As built in area 5.6

PR #66, 2026-10-05, where this section left it to the code:

- **Lineage is followed** through the publications of the artifact, the artifacts its attempt
  read, and a fuse's candidates; `behind.steps` has one entry per node on it, and `attempts`
  counts every attempt of the node except a resolver's.
- **`behind.spend`** sums the settlements whose call belongs to an attempt of the lineage, or has
  no call row; `seconds` runs from the `admitted` record to the artifact's last publication, on
  the durable clock.
- **`checks`** lists the `acceptance` records' checks for the artifact (`acceptance`) and every
  `check` record of the lineage's attempts (`fuse` when the record names a fuse, else `output`).
- **`notChecked.checks`** lists only registered Checks that declare no `falsePositiveRate`:
  drome's built-in `schema` and `verdict` checks are not listed. `notChecked.inputs` is every
  edge of the lineage's nodes with strength `none`, from `report::coverage`.
- **A receipt is read under the artifact's labels** with the rule of a question's
  (`questions::may_read`) and the policy of the delivering job.
- **`result` and `receipt`** are on the CLI (`drome result <job>`, `drome receipt <digest>`) and
  in the MCP server as tools; `result` was on neither before.
- **Tokens** are the server's usage, or drome's own count; a settlement of an earlier run has
  neither field and counts as zero.

## drome's API, from area 5.7

What area 5.7's tests need, specified before its test session. Decided by the owner, 2026-10-05,
at the review of area 5.7: the report derives its spend split from the settlements' tokens; its
other figures are defined here and kept apart; status is pushed as lines of JSON over the API
socket; and the MCP server offers status as a snapshot.

**Meets** 5.7: FS-285 to FS-288. `GET /v0/build` lists `5.7`.

### The job's report

`GET /v0/jobs/<job>/report`, `report(job)`, from area 4.5, gains these figures beside
`coverage`, each recomputable from the log and none folded into another (FS-286):

```
{"coverage": [...],
 "outcome": {"checks": [{"check", "version", "passed", "failed", "attempts"}]},
 "cost": {"usd", "tokensIn", "tokensOut",
          "split": {"rereadUsd", "freshUsd", "outputUsd"},
          "compute": [{"node", "seconds"}]},
 "time": {"seconds"},
 "waiting": {"seconds"},
 "questions": [{"question", "node", "addressedTo", "askedAt", "answeredAt", "seconds"}]}
```

- **The split of spend** (FS-285) is derived from the settlements of a job's model requests, with
  no new field. Within an attempt, a request's **re-read** tokens are `min(tokensIn, the previous
  request's tokensIn + its tokensOut)` and its **fresh** tokens are the rest of its `tokensIn`;
  the first request of an attempt is all fresh. `rereadUsd` and `freshUsd` price those at the
  Model's input price and `outputUsd` prices `tokensOut` at its output price, as `costUsd` is
  priced, so the three sum to the job's recorded spend, the sum of the `costUsd` of its
  settlements.
- **Compute** is, for each program node, the seconds of its attempts, each from its
  `attempt-started` to its `attempt-ended` on the durable clock, summed. It is reported and
  never priced, since nothing prices compute.
- **`outcome.checks`** has one entry per check that judged an output of the job, with its version,
  how many results passed and failed, and `attempts`, the attempts of the node whose output it
  judged.
- **`time.seconds`** is wall-clock from the job's admission to its outcome, or to now while it
  runs. **`waiting.seconds`** is the time during which at least one question was open to a
  person: a question counts from when it is addressed to a person, or when its route offers it
  to one (areas 4.1 to 4.3: a question may be addressed to a resolver or the scheduling agent
  first), until it is answered, and the union of those intervals is taken, so overlapping
  questions count once. Clarified by the owner, 2026-10-05, when the 5.7 build met a question
  that reached a person through its route.
- **`questions`** lists every question of the job: its node, to whom it was addressed, when it was
  asked and answered (`answeredAt` null while open) and the seconds between.

### Status, pushed

| Request | Client | What drome does |
|---|---|---|
| `GET /v0/jobs/<job>/status` | `status(job)` | A snapshot of the job's status, one message, below |
| `GET /v0/jobs/<job>/status?follow=1` | `subscribe(job)` | The same socket kept open: drome sends one JSON message per line, one for each change of a node's state, in order, none merged, after the change is in the log, until the client closes or the job has an outcome. A job that already has one gets one message saying how it ended, from area 5.13 ("drome's API, from area 5.13") |

- **One message for each change of a node's state, none merged**: a node record whose state is
  the one the node already had (the second `running` after an answer, once the attempt it starts
  records its own) is no change, and gives no message; the log is not altered for it. Clarified
  by the owner, 2026-10-05, when the 5.7 build met it.
- **A message** is `{"job", "seq", "at", "node", "state", "outcome", "counts": {<state>: n},
  "spend": {"usd", "tokens"}, "open": [{"question", "node", "addressedTo", "state", "waitsAt"}],
  "refs": [<digest>, ...], "truncated": <bool>}`: the node that changed and its new state, the
  job's counts of nodes by state and its spend, its open questions by place and state and the
  digests it references. **It carries no artifact content, no transcript and no question text**
  (FS-287); `seq` is the log record the message reflects. A snapshot is the same message for the
  job as it stands, without `node`.
- **Each message is under 8 KiB**: `open` and `refs` are cut to what fits, newest first, and
  `truncated` says so.
- **What a subscriber sees follows its labels**: a question's place and state reach every
  subscriber, and its content reaches none that the policy's `readers` do not allow
  (areas 4.2): `needed`, `why` and `options` are never in a status.
- **The CLI** gains `drome status <job> [--follow]`, printing one line per message; **the MCP
  server** a tool `status` that returns the snapshot. Pushing over MCP is not built: its way,
  resource notifications, is a design of its own, and the tests drive push through the library
  and the CLI.

### For the test session

- **BS-207's markers** are in 1 MiB outputs and a question's text, so a message that held one
  fails; and a subscriber not allowed `p-4711` is a user the members file allows to subscribe but
  whom the policy's `readers` leave out for it.
- **BS-206's question reaches a person through its route**: a node that fails `underspecified`
  raises a question addressed to a resolver, offered to the scheduling agent and then to a person
  (area 4.2); the step reads the question whose route reached a person, or the one a person
  answered, and not `addressedTo: person`.
- **BS-208 counts messages**: four node-state changes give four lines, each read after its
  change.

### As built in area 5.7

PR #70, 2026-10-05, where this section left it to the code:

- **A repeated state is no change.** The status stream sends one message per change of a node's
  state; a `node` record whose state is the one the node already had (the second `running` after
  an answer) gives no message, and the log is untouched.
- **The stream starts at the log's head** when the connection is made: no replay, no first
  snapshot. It sends a blank line first, so the client knows it is attached, and the client skips
  blank lines. It polls the log every 50 ms and ends once the job has an outcome and everything
  before it was sent.
- **A message's counts, spend, open questions and refs** are the job's as they stand when it is
  made; `seq` and `node` are those of the change's record.
- **An open question's `state`** is `offered` once its route has offered it to a step and `raised`
  before; `waitsAt` is that step, else its `addressedTo`.
- **Size**: a message is cut to at most 8000 bytes, dropping the oldest `refs`, then the oldest
  `open`, and sets `truncated`.
- **`waiting.seconds`** is the union of intervals, each from when a question is addressed to a
  person, or its route first offers it to one, until it is answered (until the outcome, or now,
  while it is open).
- **The split** prices each attempt's tokens at that attempt's Model.
- **`outcome.checks`** counts `pass` as passed and `fail` as failed; `error` and `undecided` count
  in neither. `attempts` leaves out resolvers' attempts.
- **`compute`** lists every program node of the declaration, with 0 for one that never ran.

## drome's API, from area 5.8

What area 5.8's tests need, specified before its test session. Decided by the owner, 2026-10-05,
at the review of area 5.8: time zones come from a compiled tz database and a five-field cron
evaluator drome writes; firings are recorded in a table of their own; approval, suspension and
resumption are operations a person makes; and overlap, missed firings and a period's spend mean
what is written here.

**Meets** 5.8: FS-289 to FS-296. `GET /v0/build` lists `5.8`.

### A schedule's time

- **A `Schedule` is registered by `apply`**, as a Tool or a Policy is, with its versions, by a
  caller whose members entry lists `Schedule` (area 5.1). Its trigger is `cron` with `timeZone`,
  or `manual`, as SCHEMA.yaml has it; the Gherkin's "every Monday at 07:00" is `cron: "0 7 * * 1"`.
- **`cron` is a five-field expression**: minute, hour, day of month, month, day of week, each
  `*`, a number, a list, a range or a step (`*/15`, `1-5`, `1,3`), and day of week 0 or 7 for
  Sunday. drome evaluates it with its own small evaluator, no cron library. When both the day of
  month and the day of week are given, a time matches if either does, as cron has it.
- **`timeZone` is an IANA name** (`UTC`, `Europe/Madrid`), read from a tz database compiled into
  drome (the crates `chrono` and `chrono-tz`). **An unknown name is refused**, with a reason
  naming the field; a `cron` with no zone is refused by the schema (FS-290). A time a clock change
  skips fires at the next minute that exists; a time it repeats fires once, at its first
  occurrence.

### Firings

- **A scheduler runs beside the stopper**, on the durable clock, and checks every 250 ms and at
  start. Each time a trigger falls due it makes one **firing**, recorded in the cross-job table
  `schedule_firing`: `schedule`, `version`, `due` (the time it was due, UTC), `outcome` (`ran`,
  `skipped` or `missed`), `job` (the id, when it ran), `reason`, `period` (the index and the
  start and end of the period it is charged to) and `at` (when it was decided).
- **A firing that did not run is recorded with why** (FS-293): `skipped` for `overlap`, `budget`,
  `unapproved`, `suspended` or `rejected` (the job could not be admitted at that firing, with
  admission's reasons in `detail`), and `missed` for `down` (it fell due while drome was stopped,
  and was not the one run) or `outside-window`.
- **A firing's job is admitted as the schedule's declarer**, at the firing, under that
  declarer's members entry then: references resolve to the versions current at that firing
  (FS-289), and a declarer who has since lost a kind or a tool has the firing recorded
  `rejected`. The job's `admitted` record gains `schedule`: `{"name", "version", "firing",
  "period"}`. Each firing's job has a log of its own.
- **A manual trigger** is fired with `POST /v0/schedules/<name>/fire`, client `fire(name)`, by a
  person of the schedule's project; it makes a firing, due now, that passes every check below as
  a timed one does.
- **The reads**: `GET /v0/schedules/<name>`, client `schedule(name)`, answers `{"name",
  "versions": [{"version", "by", "at", "digest"}], "state": "active" | "suspended", "approved":
  <the approved version, or null>, "firstAdmitted": <time>, "firings": [...]}`, the firings
  newest last, each as the table holds it. A schedule that is not registered is 404.

### Approval, suspension and resumption

- **`POST /v0/schedules/<name>/approve`** with `{"version": n}`, client `approve_schedule(name,
  version)`, **`/suspend`** (`suspend_schedule(name)`) and **`/resume`** (`resume_schedule(name)`).
  Each is a person's: a caller that is not the scheduling agent (`--scheduling-agent`), whose
  entry lists `Schedule`, in the schedule's project (area 5.5's rule). Refused with a reason
  `not-a-person` or `other-project`, and nothing recorded, otherwise (FS-296, BS-300).
- **A schedule declared by the scheduling agent fires only for a version a person has approved**
  (FS-295). The approval binds to that version's digest (FS-220), so a new version waits for its
  own approval; a firing that falls due before it is recorded `skipped` with the reason
  `unapproved`. A schedule declared by a person needs no approval.
- **A suspension takes effect at once**: a firing due after it is recorded `skipped` with the
  reason `suspended`, and a job already running is not interrupted. A resumption lets the next
  due time fire.

### Overlap, missed firings and a period's spend

- **Overlap** (FS-291), when a firing is due while the schedule's previous job has no outcome:
  `skip`, and undeclared, records the firing `skipped` for `overlap`; `queue` holds one firing,
  which runs when the previous job ends, and a further firing while one is queued is `skipped`
  for `overlap`; `replace` ends the previous job as a deadline would (area 5.4): an `abandoned`
  record `{"reason": "replaced", "firing": <the new firing>}`, no new attempt and every running
  attempt cancelled, and the new run starts.
- **Missed firings** (FS-292): the scheduler records until when it has processed. At start, and
  at each check, every due time since is a firing. With `runLatest` true, the latest within
  `withinSeconds` (86400 when undeclared) of now runs once, and every other one is recorded
  `missed` with `down`; with none inside the window, or `runLatest` false, every one is `missed`,
  `outside-window` for those past it.
- **A period** is `floor((t - firstAdmitted) / periodSeconds)`, in UTC, from the schedule's first
  admission (its first version's registration). Its spend is the sum of the cost of the jobs
  charged to it, from their settlements; a firing is `skipped` for `budget` when that spend has
  reached `perPeriodUsd`, and every firing, run or skipped, records its period (FS-294).

### For the test session

- **The clock is the seam of area 4.3**: `set_clock(advance=n)` moves the durable clock, and a
  restart across a stop is `drome serve --advance-clock`, as BS-160 and BS-212 need.
- **A person** is `person-1` and the scheduling agent `sa` of area 5.1's members file; the
  declarer of `s2` is `sa`, and `owner` the caller whose entry lists every kind.

### As built in area 5.8

PR #71, 2026-10-05, where this section left it to the code:

- **Crates**: `chrono` (default features off, `std`) and `chrono-tz`, the compiled tz database,
  for `timeZone` and for turning a local time into an instant (gaps and repeats); approved by the
  owner, 2026-10-05. Cron is drome's own evaluator (`cron.rs`), no cron crate.
- **At a restart**, every due time since the schedule was last processed is a firing, decided in
  due order and numbered in that order. The latest runs if `runLatest` (default true) and it is
  within `withinSeconds` of now (default 86400); every other is `missed` with `down`. If the
  latest is not run (outside the window, or `runLatest` false), each is `missed`:
  `outside-window` for those past the window, `down` for those within it. The same batch rule
  applies to any later look that finds more than one due time at once (a jump of the clock); one
  due time found while drome runs is on time and goes through the checks, whatever `runLatest`
  says. How far a schedule is processed is stored with each firing (`processed_until` advances to
  that firing's due time in the same transaction), so a crash resumes after the last recorded
  firing; a schedule never seen starts from its first version's registration time. At most the
  latest 10 000 due times of one look are recorded.
- **The checks of one firing**, in order: `suspended`, `unapproved`, `budget`, `overlap`, then
  admission (`rejected`, with admission's reasons in `detail.reasons`).
- **`due`** is the instant the trigger fell due, UTC, RFC 3339 with milliseconds; for a manual
  firing, the time it was fired. `at` is when it was decided.
- **`period`** is `{"index", "start", "end"}`: `index = floor((due - firstAdmitted) /
  periodSeconds)` in whole seconds, `start = firstAdmitted + index * periodSeconds`, `end =
  start + periodSeconds`, where `firstAdmitted` is the `at` of the schedule's first version. A
  firing is charged to the period of its `due`; a period's spend is the sum of `costUsd` of the
  settlements of every job whose firing `ran` in it, all nodes.
- **`admitted.schedule`** is `{"name", "version", "firing", "period"}`: the version it ran, the
  firing's number (1, 2, ... per schedule, as in `firings[].firing`) and the period's index.
- **A firing's job** is named `<schedule>-<firing number>`, cut to fit the 62-character name
  rule, so a firing is never taken for a re-application of the run before it (FS-243).
- **Approval** is stored per version with that version's digest; a firing needs the approval of
  its own version when the version's registrant is the scheduling agent. `approved` on the read
  is the newest approved version whose digest still matches, else null.
- **`queue`** records the held firing `queued` (not yet decided) and runs it, updating that same
  record to `ran`, when the previous job gets an outcome; it runs the version it fell due at.
- **`replace`** appends `abandoned` `{"reason": "replaced", "question": null, "firing": <n>}` to
  the previous job and admits the new one; the stopper cancels the running attempts as for a
  deadline.
- **`fire`** is accepted only for a schedule whose trigger is `manual` (409 `not-manual`
  otherwise). A refusal of approve, suspend, resume or fire is 403 `refused` with a reason
  `not-a-person: ...` or `other-project: ...`; a caller whose entry does not list `Schedule` is
  `not-a-person`. The schedule's project is its first declarer's.
- **An unknown `timeZone`, or a cron that is not five valid fields**, is refused with a reason
  naming `/spec/trigger/timeZone` or `/spec/trigger/cron`.
- **Known limits, carried forward**: the firing record and the job's admission are two
  transactions, so a crash between them could leave a job without its firing; and the CLI and the
  MCP server do not yet offer the schedule operations (the Python client does).

## drome's API, from area 6.1

What area 6.1's tests need, specified before its test session. Decided by the owner, 2026-10-05,
at the review of area 6.1: `Project` objects replace the members file and the project-policy flag,
with an owner named in drome's configuration; a name resolves in its own project and then in
`shared`; the harness's tools live in `shared`; a project's budget is a durable spend per period;
only the owner declares a `Project`; and what had no project is the `default` project's.

**Meets** 6.1: FS-297 to FS-303. `GET /v0/build` lists `6.1`.

### The owner, the projects and who belongs to them

- **`drome serve --owner <unix user>`** names the owner, the caller who declares `Project`
  objects and writes `shared`. Without the flag every caller in the group `drome` is the owner, as
  before this area, so the closed areas' scenarios run unchanged. **`--members` and
  `--project-policy` are removed**: a members file is a set of `Project` declarations, and a
  project's policy is its `policy`.
- **A `Project` is declared by `apply`, by the owner only.** A member's entry that lists `Project`
  among its `kinds` is refused, reason `project-not-declarable`, until an area says otherwise. A
  `Project` belongs to no project: its name is unique among projects (`shared` is reserved), and
  it is versioned like any object; the version in force is the latest. The reads are `GET
  /v0/projects/<name>`, client `project(name)`, answering its versions and the current spec, and
  `GET /v0/projects`, `projects()`.
- **`default` is implicit.** Until the owner declares a `Project` named `default`, it has every
  caller in the group `drome` as a member listing every kind and every tool, which is what a
  caller was without a members file. A declared `default` replaces that. A caller who is no
  member of any project is refused as `not-a-member`, as in area 5.1.
- **A member is a Unix user**: the entry's `principal`. A caller may be a member of several
  projects. A manifest's `metadata.project` names the project it declares into; omitted, the
  caller's only project, and a caller of several who omits it is refused, reason
  `project-required`. A caller that is not a member of the named project is refused
  `not-a-member`, and one whose entry does not list the kind `kind-not-permitted`, as before,
  with `tool-not-permitted` for a tool a job grants outside its entry's `tools` (FS-299, FS-251).
- **`--scheduling-agent <user>` stays**, as drome's configuration of which caller is an agent and
  not a person: SCHEMA.yaml's member has no field for it, and adding one is a change to the
  specs not made here. The scheduling agent is a member of projects as any caller is.
- **What had no project is `default`'s.** An `admitted` record without `project` (areas before
  5.5) is read as `default`, and a Schedule's project is its first declarer's first project as
  before. Nothing is rewritten.

### Everything belongs to one project

- **Every object has a project**, in the cross-job table of objects: its key is `(project, kind,
  name)`, its versions counted within it (FS-297). The same name in two projects, or in two
  kinds, is two objects. A declaration whose `metadata.version` is one the project already holds for that kind
  and name is **rejected**, reason `version-exists` naming the project, kind, name and version
  (decided by the owner, 2026-10-05): objects are never edited in place. Until this area the
  database registered such a repeat as the next version; that changes, and BS-216's third
  declaration (`t1` version 1 in `pa` again) is the case. A declaration of a later version is a
  new version, as always. A closed scenario that repeats a version breaks here and is the
  tester's to fix in its step.
- **A reference** `name`, `name@v` or `project/name[@v]` resolves in the referring object's own
  project, then in `shared`; the qualified form names its project. A reference to another
  project that is not `shared` is refused at admission (FS-304; built in 6.2, until then the
  qualified form is accepted only for `shared`). Resolution pins an exact version as before
  (FS-248).
- **`shared`** exists from the start, and only the owner writes it, by `metadata.project:
  shared`. Any other declarer's manifest naming `shared` is refused, reason `shared-read-only`,
  whatever its kind and whether it is a new object or a new version of one (FS-298). Everything
  in `shared` reads from every project. The harness's test tools and models are the owner's
  declarations into `shared`.

### A project's policy

- **`policy`** is the project's layer between the owner's and a job's (area 5.2), replacing
  `--project-policy`. **The owner's policy** is the `Policy` named `owner` in `shared`, the
  base policy alone when `shared` holds none (FS-961; corrected 2026-12-07, issue #377: it was
  `drome serve --owner-policy <name>`, read at the start alone).
- **The check** runs when the `Project` is declared, and again when its policy gets a new version
  (a project whose policy goes loose is refused at that registration, with the reason attached to
  the policy's). Each of these fields is compared, and a project policy that sets one looser than
  the owner's is refused, with a reason `policy.<field>: <value> relaxes the owner's <value>
  (FS-300)`; a field it omits follows the owner's:

  | Field | Looser means |
  |---|---|
  | `maxWidth` | a greater number |
  | `maxResources` | any dimension greater |
  | `blockLimit` | a greater number |
  | `isolation` | `partial` where the owner's is `full` |
  | `reservedForPerson` | a list that leaves out a class of the owner's |

  The other fields of a policy are not compared in this area: `approvers`, `readers`, `notify`,
  `questions` and the rest are not tightenings or relaxings of a limit, and what "tighter" means
  for each is for a later area to say. The base rules (area 5.2) still refuse a project policy
  looser than the base policy.

### A project's budget

- **`budget`** `{perPeriodUsd, periodSeconds}`. A period is `floor((t - created) /
  periodSeconds)` in whole seconds, UTC, `created` being the time of the project's first version.
  A new version of the project changes the cap and the length; the periods stay anchored at
  `created`.
- **A job records its period at admission**: its `admitted` record gains `projectPeriod`, `{"index",
  "start", "end"}`, and the job is charged to that period for good, wherever it runs (FS-301). A
  schedule's firing still has its own period (area 5.8), beside this one.
- **The project's spend in a period** is the sum of the `costUsd` of the settlements of every job
  charged to it, kept durably per project and period, so a restart loses none. It is read in the
  `project(name)` answer: `{"periods": [{"index", "spentUsd", "capUsd"}]}`, the current and the
  last ten.
- **When the spend has reached the cap**: admission refuses a new job of the project, reason
  `project-budget` naming the project and period; a running job's next call is not made, the job
  is stopped as by its own budget (FS-264) and recorded `abandoned` with `{"reason": "budget",
  "budget": "project", "project": <name>, "period": <index>}` (FS-266). A job admitted after the
  period turns is charged to the new one and runs. An in-flight call's cost may overshoot the cap,
  as section 5 decided (a hard cap is the upgrade).

### A project's secrets

- **A tool's `credential` is a secret name, resolved in the project of the attempt that makes the
  call** (FS-302). A tool in `shared` with `credential: mail-key` is called with `pa`'s `mail-key`
  by an attempt of `pa` and with `pb`'s by an attempt of `pb`. A project that has no secret of
  that name has the call refused before it is made, as `no-credential` naming the project, the
  tool receiving nothing, and the settlement recording the refusal (FS-59). A `Secret` is the
  owner's to declare, into the project it is for.
- **A secret of another project is never attached**, whatever a manifest asks: the lookup has no
  other project to look in. A tool in a project other than `shared` has its secret in its own
  project, which is the case that was already so.

### A project's detail logs

- **`storage.detailLogsHost`** names the host that holds the execution detail of the project's
  calls. drome is one machine in this build, so a host is a name: drome writes the detail under
  `<data>/detail/<host>/`, and the catalogue entry's `host` is that name (FS-303). A project that
  declares none uses the host's own name (`drome serve --host-name`, the machine's name by
  default), and the rule is the same.
- **`GET /v0/projects/<name>/detail-hosts`**, client `detail_hosts(name)`, lists the hosts that
  hold a detail log of the project, with a count each; it is how a test shows that none exists on
  any other host. It ships in every build: it names where detail is, not what it holds.
- **A call detail fetched** (`detail(job, call)`, area 1.2) goes to the host the catalogue entry
  names, as before.

### For the test session

- **The harness's members file becomes `Project` declarations**: a step that today starts drome
  with a members file starts it with `--owner owner` and declares `Project`s as the owner, one
  per distinct `project` of the file and `default` for the rest, in the same step, so the closed
  scenarios keep their words. The scheduling agent stays `--scheduling-agent`. This is the
  tester's change to the harness, not to a closed feature.
- **The tools and models of the harness are declared into `shared`** by the owner, so an
  unqualified name resolves to them from every project (BS-217, BS-221).
- **The clock** of a project's periods is drome's one durable clock, as a schedule's (area 5.8):
  `set_clock(advance=n)` turns a period (BS-220).
- **A member's `tools`** are references, as SCHEMA.yaml has them, with no wildcard; a harness that
  wants every tool lists them.
- **Spec checks**: SCHEMA.yaml needs no change; the member's `kinds` is the one place the
  `Project` kind is refused in this area.

### As built in area 6.1

PR #74, 2026-10-05, where this section left it to the code:

- **Storage**: `object_version` is keyed by `(project, kind, name, version)`; a migration put
  everything registered before into `default`. A `Project` is stored as an object of the empty
  project, its name unique among projects, `shared` refused as one. A project's spend is no table
  of its own: the `job` table gains `project` and `project_period`, from the `admitted` record and
  rebuilt from the log, and a period's spend is summed from settlements. No crates added.
- **Versions**: a declaration that names no version gets the next one; one naming a version the
  project holds is refused `version-exists`; one naming a later version gets it.
- **Readers with no project at hand** (`GET /v0/objects` without `?project=`, `GET
  /v0/policies/<name>`, schedules, Dataset labels, receipts, reports) find a name wherever it is
  held, preferring `default`, then `shared`, then the first project by name. `GET
  /v0/objects/<kind>/<name>` takes `?project=` and answers the object's `project`. Everything a
  job resolves (models, tools, skills, checks, judges, channels, compensations, policy layers)
  resolves in the job's project, then in `shared`; the `admitted` record keeps resolved
  references unqualified, `name@version`, as before.
- **A project's policy** must be registered (in the project or `shared`) when the Project is
  declared; a new version of a policy is re-checked only when a project names it unpinned. A field
  the owner's policy omits sets no limit to tighten; with no Policy `owner` in `shared` nothing is
  compared (FS-961).
- **The owner and membership**: with `--owner`, the owner declares only into projects it is a
  member of, `shared` aside (the harness lists it in each). Without it every caller is the owner
  and membership still holds for declared projects. A `Project` from anyone but the owner is
  refused `kind-not-permitted`, a member entry listing `Project` `project-not-declarable`, and a
  manifest naming a project that does not exist `not-a-member`, saying there is no such project.
- **Secrets** are declared by any member whose entry lists `Secret`, as every kind is since area
  5.1; the owner keeps them by listing `Secret` for no one else. A Tool of `shared` has its
  `credential` not checked at declaration (the secret is the calling project's); a Tool of another
  project has it checked in its own project, then `shared`. A missing secret records the intent
  and closes the call `refused`, `no-credential`, the tool receiving nothing.
- **A project's cap**: the settlement that reaches it stops its job in the same append.
- **Schedules and re-application**: a firing declares its job into the schedule's project;
  re-applying and the schedule operations need an entry in the object's project, and
  `other-project` names the caller's.
- **Detail** is written under `detail/<host>/<job>/`; detail written before 6.1, under
  `detail/<job>/`, counts as this host's, and `detail(job, call)` reads any host this drome holds
  a `detail/<host>/` for.
- **Possible flakes, closed areas**: BS-184 (5.3) failed once in main's run 828 under load and
  passed on its re-run; BS-124 (3.2) failed once in the coder's whole-suite run (the judge got 19
  requests of 20) and passed 9/9 alone and in CI. Neither points at this build; a recurrence is
  read from its run's reports before anything is changed.

## drome's API, from area 6.2

What area 6.2's tests need, specified before its test session. Decided by the owner, 2026-10-05,
at the review of area 6.2: an export is a call of drome's own tool `drome_export` from a node that
declares it; only internal or public content crosses; a reference into another project is refused
as `other-project`; the reads refused are an attempt's; the owner's approval of an outside tool or
model is per project and per version, and a node granted one is marked; and an import is versioned.

**Meets** 6.2: FS-304 to FS-308, FS-360, FS-361. `GET /v0/build` lists `6.2`.

### Nothing from another project at admission

- **A reference into a project that is neither the referring object's own nor `shared`** is
  refused at admission, reason `other-project` naming the field, the reference and both projects
  (FS-304). This holds for every reference a manifest carries: a tool, a model, a policy, a check,
  a `dataset` input, a schedule's job. 6.1's interim rule ("the qualified form is accepted only for
  `shared`") becomes this one.
- **An input `from: "<project>/<node>"`** is refused with `other-project` at
  `/spec/nodes/<i>/inputs/<j>/from`, beside the schema's own reason that `from` names a node of the
  job: every reason is listed (FS-245). That is BS-223's "an input from a node in `pa`".
- **An `import` input** names an import of the job's own project (below), and nothing else from
  another project can be an input.

### Nothing from another project at run time

- **An attempt reads only what its own project holds**, its imports included: `drome_read` and
  `GET /v1/artifacts/<digest>` refuse an artifact of another project's job, of its log or of its
  store, with `{"error": {"code": "not-readable", "reason": "other-project"}}`, and the read is
  recorded as refused (FS-304). An attempt has no tool that reads a job log itself; BS-301's "the
  log of `pa`" is an artifact a job of `pa` recorded, read by its digest.
- **What is refused is an attempt's read.** A caller's reads of the API (`job`, `log`, `object`)
  are not scoped by project in this area; that is carried forward.

### An export

- **`drome_export`**, drome's own tool, with `reference`: the digest of an artifact the attempt may
  read. The destination and the name are the node's `exportsTo` `{project, as}`, never the call's
  arguments (FS-360). It is offered to every attempt, and refused, the receiving project gaining
  nothing, with `{"error": {"code": "export-not-declared"}}` unless the node is an effect node that
  declares `exportsTo`: a derivation, or an effect node with no `exportsTo`, is refused so.
- **It is an act**, class `acts`, risk class `export`: intent before, settlement after, its
  idempotency key, and the approval and integrity rules of any act under the job's policy (FS-305,
  FS-34, FS-165). A node exports at most once; a second call is refused `already-exported`, and a
  retried attempt's call is the same act by its key.
- **Admission checks** a node's `exportsTo`: the project exists, it is not the node's own, its
  current version lists the exporting project in `acceptsExportsFrom` (FS-361), and `as` is a
  name. A job failing one is rejected before any attempt, with a reason naming the node:
  `export-not-accepted` for the pairing, `other-project` for an unknown project.
- **Labels at the act.** An export crosses only content whose confidentiality is `internal` or
  `public`; content `private`, to a principal or to the job, is refused with the reason `label`
  and the settlement records the refusal (FS-305). This is a rule of the base policy, not a field.
  A declassify node of the exporting project that releases the artifact to `internal` (area 2.5,
  FS-166) is what lets it cross; the released artifact's digest is the one exported.
- **The pairing is read at the act as well**: a receiving project that has since withdrawn its
  consent refuses the act, `export-not-accepted`.

### An import

- **A crossing makes an import in the receiving project**, under the name `as`: the record
  `{"name", "version", "digest", "labels", "from": {"project", "job", "node", "record"}}`, where
  `record` is an opaque reference to the exporting job's settlement of the act. The receiving
  project cannot follow it: its attempts are refused it as above (FS-306).
- **Imports are versioned**: a second crossing under the same name is the next version. An input
  `import: <name>` resolves to the latest version at admission and is pinned (FS-248); the job's
  log records the version it read.
- **The artifact is stored once**, by its digest; the import record is what makes it the receiving
  project's. Its labels are the exported artifact's.
- **The reads**: `GET /v0/projects/<p>/imports/<name>`, client `import_record(project, name)`,
  the record of each version, newest last; `GET /v0/projects/<p>/imports`, `imports(project)`.

### Outside the trust boundary

- **A Tool or Model with `outside: true`** is granted to a job only in a project for which the owner
  has approved that version. `POST /v0/outside-approvals` with `{"kind", "name", "version",
  "project"}`, client `approve_outside(kind, name, version, project)`, is the owner's alone (403
  `refused`, `not-the-owner`, for anyone else); its record, in the cross-job table
  `outside_approval`, holds the four fields, the version's digest, `by` (the owner) and `at`. The
  approval binds to that digest: a new version waits for its own (FS-308).
- **Admission refuses** a job that grants an outside tool, or whose node uses an outside model,
  without an approval of that version for the job's project: reason `outside-not-approved`, naming
  the node, the kind, the name, the version and the project. A firing's job is checked at its
  firing, as for any admission (area 5.8).
- **The marking** (FS-307): every output of an attempt whose node is granted an outside tool, or
  uses an outside model, carries the use restriction `outside-provenance`, whether or not the tool
  was called; from there it propagates as every use restriction does, by the union of what an
  attempt read (FS-156), and only a declassify node can remove it (FS-166).
- **The read**: `GET /v0/outside-approvals`, client `outside_approvals()`, lists them.

### For the test session

- **The pairing** is the receiving Project's `acceptsExportsFrom`, declared by the owner (area
  6.1's `Project`).
- **"The policy allows private content only within its own project"** (BS-224) is the base
  policy's rule above: the step states it and declares nothing.
- **An export's attempt** is a program effect node calling `drome_export` through
  `POST /v1/tool/call`, or an agent node through its test model; both reach the same act.
- **Carried forward**: the API's reads by a caller are not scoped by project.

### As built in area 6.2

PR #75, 2026-10-06, where this section left it to the code:

- **Storage**: two cross-job, insert-only tables, added by a migration. `import` holds `(project,
  name, version)`, the digest, the labels, `from_project`, `from_job`, `from_node`, `record`
  (unique) and `at`; `outside_approval` holds `(kind, name, version, project)`, the version's
  spec digest (`sha256:` of its canonical spec, as the versions list it), `by` and `at`. No crates
  added.
- **An import's `from.record`** is `<job>/<call>`: the exporting job and the call whose settlement
  made the crossing. The receiving project's `drome_read` of it is refused `not-readable`,
  `other-project`.
- **A refused read across projects**, through `drome_read` or `GET /v1/artifacts/<digest>`,
  appends a `refused` record of the attempt, fence `project`, naming what it would have read; the
  attempt goes on. The answer is `{"error": {"code": "not-readable", "reason": "other-project",
  "message"}}`, with a 404 through `GET /v1/artifacts`.
- **Which project holds an artifact** is read from the `artifact` index: the projects of the jobs
  whose records reference its digest. A digest the attempt's own project also references is not
  another project's.
- **Programs are offered `drome_read` and `drome_export`** through `POST /v1/tool/call`, and are
  told `{"outcome": "settled", "call", "result"}`, with `"error"` for an error. Agents are told as
  before.
- **An export refused before it is made** (`export-not-declared`, `not-readable`,
  `already-exported`, `malformed`) is closed `refused` with no intent, its reason starting with the
  code. One refused at the act (`label`, or `export-not-accepted` when the pairing has since been
  withdrawn) has its intent (class `acts`) and a settlement whose new optional field `refused`
  gives the reason.
- **Labels at the act** are the exported artifact's own; none means the strictest, and the export
  is refused.
- **An export asks first** under the node's approval mode, under a policy whose
  `reservedForPerson` lists `export`, or once the attempt has read untrusted content; on an allow
  drome makes it, as for `drome_create`.
- **Once per node**: the same reference asked again is answered with the import already made;
  another reference is `already-exported`. A crossing made again by the same act is the same
  import version.
- **Admission of `exportsTo`**: an unknown project is `other-project`, one that does not accept
  the exporter `export-not-accepted`, and the node's own project is refused too; each reason names
  the node.
- **Outside approvals** are checked for a node's `model`, `tools` and `attemptModels`. `POST
  /v0/outside-approvals` answers 404 for a project that does not exist, for `shared`, and for a
  version the project cannot read; 403 `refused`, `not-the-owner`, for anyone but the owner.
  `outside-provenance` is added to what the attempt has read, so everything it stores carries it.
- **API**: `GET /v0/projects/<p>/imports` answers `{"project", "imports": [{"name", "version",
  "versions", "digest"}]}`, the latest of each; `GET /v0/projects/<p>/imports/<name>` answers
  `{"project", "name", "versions": [record...]}`, oldest first; `GET /v0/outside-approvals`
  answers `{"approvals": [...]}`. Client: `imports`, `import_record`, `approve_outside`,
  `outside_approvals`.

## drome's API, from area 6.3

What area 6.3's tests need, specified before its test session. Decided by the owner, 2026-10-06,
at the review of area 6.3: drome's gateway holds no cache of its own, so every cache is a
server's, and a Model declares what its server supports; each step has its form on the wire, with
an opaque scope rather than the project's name; a credential per project is a Model's `credential`
resolved as a tool's is; "under load" is the test run's record; and the harness removes the units
of the dromes it stops.

**Meets** 6.3: FS-309, FS-310. `GET /v0/build` lists `6.3`.

### Which step a Model gets

- **A Model's `cache.supports`** (SCHEMA.yaml) lists what its server supports: `namespace`,
  `prefix`, `credential`. Omitted, it is `[prefix]`. drome applies the first that holds, in
  ARCHITECTURE.md's order ("Caches per project"):
  1. `namespace`, if listed;
  2. else `prefix`, the salt, if listed;
  3. else `credential`, if listed **and** the Model declares a `credential`;
  4. else `none`: no reuse.
- **The step is computed at registration**, and is the version's: `object()` of a Model answers
  `cacheStep` (`namespace`, `salt`, `credential` or `none`), and every model request's `intent`
  records it as `cache` `{"step", "scope"}` (FS-309: "the record of the server names the step
  applied").
- **The scope** is opaque: the first 16 hex characters of SHA-256 over `drome-cache-scope`, this
  drome's instance id and the job's project, so a project's name never reaches a provider. It is
  the same for every request of one project, and differs between projects. `GET
  /v0/projects/<name>` answers it as `cacheScope`, so a test can look for it.

### What each step puts on the wire

- **`namespace`**: the request body carries `"cache_salt": "<scope>"`, the field vLLM reads; the
  messages are untouched.
- **`salt`**: the first line of the request's one system message (FS-416) is
  `drome-cache-scope: <scope>`, before the node's fixed parts (corrected 2026-10-19, issue #111:
  it was a system message of its own). It is inert: no instruction, and it
  is not counted in the node's fixed parts (FS-344) but is counted in the request's tokens, so the
  budget sees it. So is what `namespace` and `none` add to the body (corrected 2026-10-21, issue
  #143: drome added each after the budget fit; "drome's API, for issue #143").
- **`credential`**: nothing is added; isolation is the provider's, by key. The Model's
  `credential` is resolved in the attempt's project, as a tool's is since area 6.1 (FS-302): a
  project with no secret of that name has the request refused before it is sent, `no-credential`,
  and the server receives nothing.
- **`none`**: the first line of the one system message is `drome-cache-scope: <a fresh random
  value>`, new for every request, so no prefix of any request matches another's, and the body carries
  `"cache_prompt": false`, which llama.cpp reads.
- **The marker is drome's.** A rebuilt request (`rebuild(job, call)`, area 1.3) holds it as sent.
  Nothing is added to a request to drome's test models that the scenario did not ask for, beyond
  this message; a closed scenario that counts a request's messages counts it from 6.3 on, which is
  the tester's to adjust in its step.

### Under load

- **Saturation is the test server's**: `tg` keeps itself busy with background requests of its
  own; drome gains no API for it. **"The run is recorded as having run under load"** is the
  behave report's: the step attaches `load: saturated` to the scenario's result, as #56 asks for
  every run of FS-310.
- **The 1,000 probes** of BS-229 are model requests of jobs in `pb`, through the gateway, so the
  salt is what they carry; `tg` answers them at once.

### For the test session

- **`tg`** is a test model server whose prefix cache keys on the request's whole message prefix
  and on `cache_salt` when present, and which records for each request what it received and
  `cached: true | false`. It is registered with `cache` omitted (the salt) for BS-228 and BS-229;
  BS-280's `srv` is registered once per row, with `supports` `[namespace]`, `[prefix]` and `[]`.
- **A hit's owner.** `tg` records, for each cached block, the request that first stored it, so
  a step tells a hit on another project's entry from reuse within the project: BS-229's probes
  from `pb` hit `pb`'s own entries after the first, and only a hit on `pa`'s fails it (FS-310;
  decided by the owner, 2026-10-06, found by the coder of area 6.3).
- **"The project as its namespace"** is the project's `cacheScope` in `cache_salt`; **"a salt of
  the project at the front"** is the first message `drome-cache-scope: <cacheScope>`; **"no reuse
  of its cache"** is a first message whose scope matches no project's and differs per request,
  with `cache_prompt: false`.
- **Units left behind.** When the harness stops a scenario's drome, after a crash point as well
  as at the end, it removes from containerd's namespace `drome` every container, with its task,
  labelled `drome.instance` with that drome's instance. Leftovers of killed test dromes slowed
  every later unit start on drome-ci until closed scenarios failed on timing (2026-10-05); CI
  clears the namespace between runs, and this covers the roles' own runs too. It is a change to
  the harness for every area, and the tester shows it by the namespace being empty after a run of
  any one area.

### As built in area 6.3

PRs #76, #77 and #78, 2026-10-06, where this section left it to the code:

- **The scope** is the first 16 hex characters of SHA-256 over `drome-cache-scope\n<instance>\n
  <project>`; the instance is drome's existing one, from its state directory, the same as the
  units' `drome.instance` label. `none` records the fresh scope it sent; the other steps record
  the project's.
- **The step** is computed from the version's spec when needed rather than stored: a version's
  spec never changes, so it is the step at registration. It is applied in the gateway before the
  intent is recorded, so the stored arguments and a rebuilt request hold the marker as sent.
- **A Model's `credential`** is sent as `Authorization: Bearer <value>`, resolved in the
  attempt's project. With no secret of that name the intent is recorded without one, the call is
  closed `refused`, `no-credential` naming the project, nothing is sent, and the attempt fails
  `policy`, `structural`, since it cannot go on without its model.
- **Compaction** (FS-77) compares a rebuilt request with the last one with the marker removed, so
  the marker alone is never a change.
- **The harness** learns a drome's instance from the `drome.instance` label of the units of jobs
  it knows (the API names it nowhere); `tg` records, per request, the `owners` of the blocks it
  hit. No crates added.
- **BS-229** first counted hits on `pb`'s own entries; the Gherkin and FS-310's Verify now count
  only another project's (owner, 2026-10-06, `specs-6.3-v3`, PR #77).

## drome's API, from area 6.4

What area 6.4's tests need, specified before its test session. Decided by the owner, 2026-10-06,
at the review of area 6.4: a choice is judged against every label the attempt could reach; pool
models are filtered at run time, not refused at admission; FS-312's case is labels learnt at run
time; a forbidden declared model blocks the node with a person's question before any attempt, and
escalation skips what placement forbids; and both are recorded.

**Meets** 6.4: FS-311, FS-312. `GET /v0/build` lists `6.4`.

### The labels a placement is judged against

- **An attempt's reachable labels** are the union (FS-156) of its node's inputs' labels, as they
  are when the attempt would start (a declared Dataset's labels, an upstream output's computed
  ones, an import's), and the declared result labels of every tool the node is granted (FS-157),
  the strictest for a tool that declares none (FS-155). An attempt can read nothing outside them,
  so a model allowed for them is never refused by the gateway (FS-160) for what the attempt reads:
  "no request is ever refused by FS-160 for a model drome itself chose".
- **Allowed** means what it means at the gateway: the policy's `placement` entry for each
  confidentiality in the labels lists the model (FS-160, area 2.5), under the policy layers of
  area 5.2 as they are when the attempt would start.

### Before every attempt

- **drome checks the model the attempt would use** against its reachable labels: the declared
  `model` for a first attempt and a retry, the chosen one for an escalation. A width's branches
  (FS-170) and `attemptModels` are declared, not drome's choice, and are each checked the same way.
- **A declared model that is not allowed** (FS-312): no attempt starts. The node is `blocked` with
  one question, `raisedBy` `no-placement`, its route `["person"]` (never a resolver or the
  scheduling agent: where content may go is a person's, or a policy's), with `names` `{"labels":
  <the reachable labels>, "refused": [<model@version>...], "pool": [<the escalation pool>]}` and
  `options` `retry` and `fail`:
  - **`retry`** checks again under the policy, pool and declaration then current (a policy in
    `follow` mode the owner has since changed, or a re-application, area 5.5): an allowed model
    starts the attempt; none blocks the node again with a new question. `retry` never starts a
    forbidden placement.
  - **`fail`** fails the node, class `policy`, source `structural`, as a fence's refusal would
    have (FS-161, FS-104).
  - **On expiry** the question takes `fail`, unless the node or the policy names another default
    that is not `retry` (a `retry` default is refused at admission, since it could loop).
  - drome does not fall through to a pool model: escalation follows a `capability` failure, and a
    forbidden placement is not one.
- **Escalation skips what placement forbids** (FS-311): it chooses the first model in the pool's
  order that the policy allows for escalation (area 1.5), has not failed the node with
  `capability`, **and is allowed for the reachable labels**. A pool with nothing left of that is
  exhausted (FS-101), and FS-102's question for a person follows, as before; no `no-placement`
  question is raised for it.
- **Admission is unchanged** (FS-163): it checks a node's declared `model`, `attemptModels` and
  tools against its declared inputs' labels where they are known then, and does not refuse a pool
  that holds a model the labels forbid; that model is filtered when escalation reaches it.

### What is recorded

- **An escalation's `recovery`** (`attempt-started`, area 1.5) gains `skipped`: `[{"model",
  "reason": "placement", "labels"}]`, each pool model passed over for placement; and the record
  that blocks a node on an exhausted pool lists them too, so a person sees why the pool ran out.
- **A node blocked for `no-placement`** has no attempt: its log holds `ready`, then the question,
  and no `attempt-started` (BS-281: "no attempt of `n1` exists").

### For the test session

- **"Served locally" and "served remotely"** are the policy's `placement`: `private` lists `ml`
  and not `mr`. The endpoints need not differ; "local" is what the policy says.
- **BS-281's labels are learnt at run time**: an upstream node `n0`, on an allowed model, reads a
  Dataset private to `p-4711`; `n1` reads `n0`'s output and may use only `mr` (its `model`, and a
  pool of remote models or none). Admission cannot see `n1`'s labels and admits the job; with a
  private Dataset read by `n1` itself, FS-163 would reject it, and nothing would run.
- **BS-103** (area 2.5, closed) has BS-281's shape with the private input read by `n1` itself,
  and takes 6.4's outcome: `mr` receives nothing and `n1` blocks with one question for a person.
  The gateway's model fence (FS-160, FS-161) stays as a backstop, shown by a unit test of the
  gateway (decided by the owner, 2026-10-06, `specs/bs-103`).
- **BS-230** declares `n1`'s `model` `ml` and its pool `[ml, mr]`; `ml` fails `capability` by the
  test model's script; the open question is FS-102's.

### As built in area 6.4

PRs #79, #81 and #82, 2026-10-06, where this section left it to the code:

- **Allowed, per level.** A model is allowed for the reachable labels when the policy's placement
  lists it at their confidentiality **and at every level below** (a level with no entry allows
  everything there, as FS-160 already reads it). The gateway judges what the attempt has read so
  far, which may be lower; requiring every level up to the reachable one is what keeps FS-160 from
  refusing a model drome chose, even under a policy that lists a model for `private` but not for
  `internal`.
- **Reachable labels** (`placement::reachable`) join the labels recorded on the inputs of the
  node's `ready` record, each declared Dataset's labels as admission reads them (an empty Dataset
  too), every granted tool's result labels (the strictest for one with no `source`), and what a
  node created at run time inherits (FS-235). drome's own tools add nothing.
- **The check** runs in `runner::record_start`, under the lock that numbers attempts, for every
  branch's model, under the policy layers then current. Any refusal starts no branch; the node's
  `ready` record if new, `node` `blocked` and the question go in one append. Program nodes are never
  checked.
- **The `no-placement` question** is `<job>-<node>-placement-<n>`, routed to a person only, with
  no `attempt`. `retry` sends a node with no attempt back to `admitted` (first attempt again) and
  one with attempts to a restart after its last (recovery kind `answer`); any other answer, and
  expiry, fail the node: `node` `failed`, `class` `policy` and a new `classSource` `structural` on
  the node record, owners below finished (FS-239). Admission refuses `onExpiry: default` with
  `default: retry` on any node's or policy's `questions`.
- **Escalation** carries the pool models placement forbids; `skipped` is on an escalation's
  `recovery` (those passed before the chosen one) and on the `blocked` record of an exhausted pool
  (all of them), also when drome restarts into an escalation.
- **The model fence** stays in the gateway; `gateway::fence_tests` sends a request carrying a
  private digest the attempt was never given and checks it is refused, no call recorded, one
  `refused` record naming the `model` fence, and the attempt `failed`, `policy`, `structural`.
- **Every request's body is read whole before drome answers**, refusals included: one axum layer
  in `api::router()` for every route, the fallback and a wrong method; the `answer` handler's own
  drain is gone. It fixed BS-300's intermittent BrokenPipe (run 877), a race since area 5.8.
- **BS-103** (area 2.5) takes 6.4's outcome, decided by the owner and carried by PR #81. No crates
  added.

## drome's API, from area 6.5

What area 6.5's tests need, specified before its test session. Decided by the owner, 2026-10-06,
at the review of area 6.5: an erasure reaches every stored artifact whose current labels name the
principal, and the detail of the calls that handled one; it is one cross-job row and an `erased`
record in each job log it touched; detail on an unavailable host is swept when the host returns;
a release is, for now, a job's delivered result; a running job's later read of an erased artifact
fails it; and a release query is read by the owner and the principal's readers.

**Meets** 6.5: FS-313 to FS-318. `GET /v0/build` lists `6.5`.

### What an erasure reaches

- **Every artifact whose current labels name the principal**, alone or among several (an
  aggregate private to `p-4711` and `p-1`), in every project (FS-313): whatever the store holds by
  digest — outputs, call outputs and spilled results, checkpoints, remembered notes, Dataset items,
  imports, receipts. The store is content-addressed and a digest's labels are the strictest of
  every record that stored it (area 2.5, FS-688), so identical bytes that are also another
  artifact are erased with it, the strict side.
- **It stops at a release** (FS-314): an artifact a declassify node released no longer names the
  principal in its labels, though its lineage still does, and it is kept.
- **The detail of every call that read or wrote one**: each such call's catalogue entry, on
  whichever host holds it (area 6.1's `detail/<host>/`), is deleted and resolves to the erasure.
- **The log is never rewritten** (FS-315): it holds digests and references. The build audits
  every record kind for a principal's content held inline rather than by digest; any it finds is
  a defect to fix by moving the content into the store, never a reason to edit a record.

### The request and the record

- **`POST /v0/erasures`** with `{"principal"}`, client `erase(principal)`, is the owner's alone:
  403 `refused`, `not-the-owner`, for anyone else, and nothing is erased (FS-317). The answer is
  the erasure.
- **One row in the cross-job table `erasure`**: `id`, `principal`, `by`, `at`, `reached`
  (`{"artifacts": [digest...], "detail": [{"job", "call", "host"}...]}`) and `notReached`
  (`[{"host", "entries": [{"job", "call"}...]}]`). Insert-only, but for `notReached`, which a
  sweep empties (below). `GET /v0/erasures/<id>`, `erasure(id)`; `GET /v0/erasures`, `erasures()`.
- **An `erased` record** `{"erasure": <id>, "principal", "artifacts": [...], "detail": [...]}`
  is appended to every job log the erasure touched, naming what of that job it reached; no other
  record changes, and every earlier digest stays (FS-315).
- **An erased reference resolves to the erasure**: `artifact(digest)`, `GET
  /v1/artifacts/<digest>` and `drome_read` answer 410 `{"erased": {"erasure", "principal", "at",
  "by"}}` instead of content; `detail(job, call)` answers the same for erased detail.
- **Lineage stays whole** (FS-316): `lineage()` names every artifact as before, with its digest
  and labels and `erased: true`; a Dataset version keeps the erased item's digest in its place.

### A host that is unavailable

- **The seam `host-unavailable`** takes `{"host", "unavailable": true | false}` (test build only):
  drome cannot read or delete under that host's `detail/<host>/` while it is unavailable.
- **Detail on it is not reached**: the erasure lists it in `notReached`, and keeps a pending sweep
  for that host. drome runs the sweep when the host becomes available again (the seam's `false`;
  in use, the next successful fetch from it) and at every start; it deletes what it could not,
  appends `erased` records naming it, and empties that host from `notReached` (FS-314, BS-284).

### A running job

- **An erasure does not wait.** A later read of an erased artifact by an attempt is answered as
  above, recorded as a read refused with reason `erased`, and the attempt fails with class
  `upstream`; the node is then handled as any node whose input failed. An erasure that waited for
  jobs to end could be held off by a long one, and it is the owner's to command.

### What was released

- **A release is, for now, a job's delivered result**: the artifact `result(job)` delivers, which
  the artifact index marks `delivered` when the job ends with one (areas 5.4, 5.6). Content that
  left through an act is not yet tracked (OQ-19). Decided 2026-10-10: an act is a release too
  ("drome's API, from area 6.5, for OQ-19").
- **`GET /v0/releases?principal=<p>`**, client `releases(principal)`, answers `{"principal",
  "releases": [{"digest", "job", "at", "labels", "erased"}]}`: every delivered artifact whose
  lineage principals, the index's "principals its lineage reaches", include `p`, so a result a
  declassify node lowered is among them (FS-318).
- **Who may read it**: the owner, and the people the policy's `readers` list for that principal
  (area 4.2); anyone else 403 `{"error": "labels", "principals": [<p>]}`.

### For the test session

- **Projects and hosts**: BS-231's "every project" is `pa` and `pb`, the latter holding an import
  of an artifact private to `p-4711` (area 6.2) or its own job's; BS-284's `h2` is a project's
  `storage.detailLogsHost` (area 6.1).
- **The aggregate** of BS-232 is a node reading two Datasets, private to `p-4711` and to `p-1`; the
  released result is a declassify node's release of a `p-4711` output to `internal` (area 2.5).
- **The three results** of BS-234 are three jobs' delivered results: one from `p-4711`'s data, one
  from it through a declassify node, one from neither.

### As built in area 6.5

PRs #80 and #83, 2026-10-07, where this section left it to the code:

- **Tables**: `erasure` (an integer `id`, `principal`, `by`, `at`, `reached`, `not_reached`),
  insert-only with a trigger refusing any update but of `not_reached`; and two insert-only lookups,
  `erased_artifact(digest)` and `erased_detail(job, call)`, caches of the `erased` records.
- **Order**: the record first, then the deletions; a stop between leaves bytes nothing resolves
  to, and the next start removes them. Content already erased is not reached again, so a second
  erasure of the same principal reaches nothing.
- **The principals a lineage reaches** are computed when read, not stored: the labels'
  principals, each publication's `declassified.from`, and the same for everything the
  publishing attempt read, recursively. There is no stored artifact index yet; a release query
  walks the jobs that delivered a result, which will slow with a long history.
- **The release query's readers** are those the owner's policy (the Policy `owner` of `shared`,
  FS-961), the one that spans projects, lists for the principal. Listing erasures is open to every caller.
- **`detail()` on an unavailable host** answers 503 `host-unavailable`.
- **Inline free text**: a task's or model's text copied into records (questions it raises, a
  `drome_fail` reason, a judge's reason) is not reached by an erasure; OQ-22, decided in the
  section below.
- **Shared steps**: "`…` is unavailable" (area 3.2) and "the request is refused" (area 5.6) hand
  6.5's case to its own check. No crates added.

## drome's API, from area 6.5, for OQ-22

What the second round of area 6.5 needs, specified before its test session. Decided by the owner,
2026-10-07 (OQ-22): written text leaves the log for the store, one digest per record; it carries
the labels of what its writer had read; a person's text is in scope; an erased text reads as the
erasure, and an open question whose text is erased expires at once; nothing is migrated.

**Meets** FS-387, with FS-313 and FS-315 as they stand.

### Which text, and which records

- **Written text** is what a task, a model or a person writes: a question's `needed`, `why` and
  `options`; the `reason` of `drome_fail`, `drome_concern` and `drome_complain`; a judge's
  `reason`; an answer and its `note`. Text drome writes itself — "waits for an approval",
  `expired`, the options `allow` and `deny` — may stay inline, but never embeds written text: a
  concern's ending is "a concern", not "a concern: <reason>".
- **The records that held it inline** move each of these fields, whoever wrote its value, into
  `text`, the digest of a canonical JSON object holding them under their former names; the fields
  leave the body. A field is not renamed or removed within v0 without the area saying so: this
  one does.

| `kind` | Leaves the body for `text` |
|---|---|
| `question` | `needed`, `why`, `options` |
| `answer` | `answer`, `note` (an approval's `digest` stays) |
| `attempt-ended` | `reason` |
| `closing` | `reason` |
| `node`, `failed` | `reason` |
| `acceptance` | `judge.reason`, held as `{"judgeReason"}`; `judge.outcome` stays |

  A record with no written text has no `text`: a `supersession` holds none, since lineage finds
  a complaint's reason through the complaint's call. The build audits every other record kind the same
  way; one it finds holding written text inline moves to `text` too and is listed under "As
  built".
- **Labels.** The text is stored as an artifact with the labels of the attempt that wrote it —
  everything it had read, as its output would carry (area 2.5), which a question already records
  in its `labels` (FS-221). A judge's text takes the judge's attempt's; text drome writes about an
  attempt takes that attempt's; a person's answer and note take the labels of the question they
  answer. So an erasure reaches it by its labels, as any payload (FS-313); its digest is named
  in the `erased` record.

### Reading it

- **`log(job)`** answers each record as stored, with `text` a digest; the text is read with
  `artifact(digest)`, which the labels gate as for any artifact. A test asserts on written text
  that way, or through the reads below.
- **`question(job, question)`** answers `needed`, `why` and `options` resolved, as today; `job()`
  never carried them. A resolver's or a person's ask, a new attempt shown its predecessor's class
  and reason (FS-116), a lineage naming a complaint as the reason (BS-138), and `result(job)`'s
  `judge` read the store the same way.
- **After an erasure** each resolved field is absent and the read carries `"erased": {"erasure",
  "principal", "at", "by"}` in their place; the rest of the record stays readable. A new attempt
  shown an erased reason is shown `erased`.
- **An open question whose text is erased expires at once**: an `expired` record with its
  `action`, and `erasure` naming the erasure, then what the action does (area 4.2's "Expiry"),
  an approval denied. With its options gone, no answer could be checked against them.

### Existing state

Nothing is migrated: no drome is in use, and every test starts from a fresh state. A state
directory from before this build is not read.

### As built in area 6.5's second round

PRs #84, #85 and #86, 2026-10-07, where this section, "Renewal" and "What an earlier run left is
cleaned up" left it to the code:

- **Where the text moves**: in the log's append, for every record of the table's kinds that
  carries any of the fields, whoever wrote them; no caller builds a record differently. The stored
  object also holds the record's `job` and `seq`, so two records with the same words (every
  approval's `allow`) are two artifacts, each with its own labels, and erasing one never takes
  another job's.
- **Labels**, computed in the append's transaction: a question, its attempt's reads with its own
  `labels`; an answer, its question's labels and its question's text's; `attempt-ended` and
  `closing`, the attempt's reads; `node` and `failed`, the node's last attempt's; `acceptance`,
  the result's attempt's and the result's labels. A copy of a person's answer that a new attempt
  reads carries the answer's text labels.
- **The audit** found one more inline copy, `acceptance.answer`, which moves to `text` as
  `{"answer"}`. drome's own wording no longer quotes written text: a concern's ending is "a
  concern", a denial "was not answered allow", a `declined` record's reason "the resolver ended
  without an answer".
- **`result(job).failure`** is the `failed` record's body as stored (`node`, `class`, `text`),
  with `reason` resolved beside it, or `erased` in its place; `result(job)`'s `judge` is resolved
  the same way.
- **An erased open question** expires in the erasure's own request, and again at every start, so
  one an erasure left open when drome stopped expires too; its `expired` record names the erasure.
- **Renewals** are due a quarter lease after the last was due (`claims::next_due`).
- **What an earlier run left**: every lease and unit snapshot carries `drome.instance` and
  `drome.run`, one per process. A start removes earlier runs' containers, snapshots and leases,
  and takes back an orphaned shim — one containerd no longer lists, its task stuck in `runc
  init` — of its own jobs' units that are not this run's, found in `/proc`, by creating a task
  again under its id, which containerd refuses and then cleans up; it looks twice, 5 s apart.
  `code/crates/drome/tests/hard_kill.rs` kills drome while it creates a unit and while one runs.
- **Tests**: BS-320's two jobs that raise questions take a policy naming the tests' user a reader
  of `p-4711` (FS-221: an approver is not a reader); the steps that read written text from a
  record read it through `text`. No crates added.

## drome's API, from area 7.1

What area 7.1's tests need, specified before its test session. Decided by the owner, 2026-10-08,
at the review of area 7.1: every addition to a Dataset, the owner's import or a job's append, is
the next version of one series, apart from the manifest's own versions; an append is a call of
drome's own tool `drome_append`, whose items are content or references, labelled as the attempt
is; it is an `acts` call with no risk class, so it asks as any act does, FS-165 included; and a
job, its resolvers included, reads the version of each Dataset resolved at its admission.

**Meets** 7.1: FS-319 to FS-324. `GET /v0/build` lists `7.1`.

### A Dataset's versions

- **A Dataset is a series** (FS-319). Version 0 is the registered Dataset with no items; each
  addition publishes the next version, holding every item of the one before and the items added.
  An addition is one import (`POST /v0/datasets/<name>/items`, one item) or one append (one call,
  one or more items). A version, once published, never changes.
- **The manifest's versions are another count.** `apply` of a Dataset changes its declaration
  (its labels) and makes a new manifest version, as for every kind; it adds no item and makes no
  series version. "Version" of a Dataset below, in the reads, the log and the steps, is always the
  series version. `import_artifact` answers `{digest, dataset, version, item}` with `version` the
  series version its import made; it held the manifest's version before this area.
- **An item** is numbered in its Dataset, from 1, in the order added, and keeps its number in
  every later version. An item is never changed or removed (FS-321); an erasure removes its
  payload and leaves the item and its digest in place (area 6.5).
- **A correction** is an item whose `supersedes` names an earlier item of the same Dataset. Both
  stay in every later version; `supersedes` is a statement on the new item, and nothing is
  recorded on the old one. An item may be superseded more than once, and a correction may itself
  be corrected.

### An append

- **`drome_append`**, drome's own tool, with `items`: a non-empty list, each either `{"content":
  <text>}`, bytes drome stores, or `{"reference": <digest>}`, an artifact the attempt may read,
  and each may carry `"supersedes": <item number>`. The Dataset is the node's `appendsTo`, never
  an argument. It is offered to every attempt; programs call it through `POST /v1/tool/call` as
  `drome_export`, and are answered `{"outcome": "settled", "call", "result"}`.
- **Refused before it is made**, closed `refused` with no intent, the reason starting with its
  code, and the Dataset unchanged:
  - `append-not-declared` — the node is a derivation, or an effect node whose `appendsTo` is
    absent (FS-320);
  - `unknown-item` — a `supersedes` naming no item of the Dataset;
  - `not-readable` — a `reference` the attempt may not read (area 6.2's reasons);
  - `malformed` — no items, or an item that is neither `content` nor `reference`.
- **It is an act** (FS-320): class `acts`, no risk class, and no reservation applies to it
  (FS-216). It has its intent before and its settlement after, and it asks first as any act
  does: under the node's approval mode, and once the attempt has read untrusted content
  (FS-165). On an allow drome makes it, as for `drome_export`. Its settlement's result is
  `{"dataset", "version", "items": [<item number>...]}`.
- **Several appends per node.** Unlike an export, a node may append any number of times; each
  call is its own act and its own version (BS-235).
- **Keyed by its call id** (FS-324). The version records the call that made it, and the store
  holds at most one version per call: a call id already applied is answered with the version it
  made and adds nothing. A second delivery is a loop sending the same tool call again, which
  drome answers from the call table under the same call id ("Calls drome did not make are in the
  call table too"); the key is the guard below that answer. drome's own loop never sends a call
  twice, so a test reaches the guard through the seam below.
- **Admission of `appendsTo`**: the node is recorded as an effect node (FS-27) — a derivation
  declaring it is rejected, reason `appends-not-effect`; the Dataset is registered — otherwise
  refused as any unregistered reference is; it is the node's own project's — `shared` is read-only and refused
  `shared-read-only`, another project `other-project` (areas 6.1, 6.2). Each reason names the
  node.

### Labels

- **An appended item's labels** are the attempt's labels at the call (FS-156, FS-322), never
  the Dataset's declared ones: everything it has read so far, a `reference` among it, since naming
  an artifact in an append is a read of it. Identical bytes already stored keep the most
  restrictive of both (area 2.5).
- **An imported item** keeps the Dataset's declared labels (FS-154, FS-155), as before.
- **FS-163 at admission** compares a reader's model and tools against the combined labels of the
  items of the version it is pinned to, or, at version 0, what an import would carry.

### A reader is pinned

- **A `dataset` input resolves at admission** to the Dataset's current version and is pinned to
  it (FS-323, FS-248), as an `import` input is. The `admitted` node keeps `datasets` (the names)
  and gains `datasetVersions`, `{<name>: <version>}`. The job's firing, for a scheduled job, is its
  admission (area 5.8).
- **What it reads**: the items of that version, in item order, each a `ready` entry `{from,
  artifact, dataset, version}`. A re-derivation, a retry and every later attempt read the same
  version. Appends while the job runs add nothing to what it reads.
- **A resolver** of one of the job's questions reads its `dataset` inputs at the job's pinned
  version, or the version now if the job pins none of that Dataset.
- **An append is not a supersession**: staleness ignores Dataset inputs (area 2.5), so no node is
  recorded `stale` by one (FS-323).

### Reading a Dataset

- **`GET /v0/datasets/<name>`**, client `dataset(name)`: `{"name", "project", "version",
  "versions": [{"version", "added": [<item>...], "by", "at"}...]}`, oldest first, version 0
  included with nothing added. `by` is `{"import": <caller>}` or `{"append": {"job", "node",
  "attempt", "call"}}`.
- **`GET /v0/datasets/<name>/versions/<v>`**, `dataset_version(name, v)`: `{"name", "version",
  "items": [{"item", "digest"}...]}`, every item the version holds, in order. A version not yet
  made is 404.
- **`GET /v0/datasets/<name>/items/<n>`**, `dataset_item(name, n)`: `{"item", "digest",
  "labels", "version"` (the version that added it)`, "by", "supersedes"`(null or an item
  number)`}`. An erased item answers its record with `erased: true`; its content stays 410.
- **The Dataset version record** of "Spanning jobs" is these rows: one per version, and one per
  item, both insert-only.

### The redelivery seam

Added by the owner, 2026-10-10, when the test session found that nothing a test controls makes a
second delivery: drome's loop sends each tool call once, and a duplicate sent on the unit's socket
is refused `busy` while the loop has a request open.

| Request | Client | What it does |
|---|---|---|
| `POST /v0/seams/redeliver` | `redeliver(job, call)` | Hands the settled call `call` of `drome_append` to drome's handling of an append again, under the same call id, as a second delivery would: the store finds the version that call made and adds nothing. Answers the call's settlement result, `{"dataset", "version", "items"}`, and appends no record. A call that is not a settled `drome_append` is refused `not-redeliverable` (409). `job` is the job's id. **Test build only** (FS-341) |

### For the test session

- **BS-235's Background** registers `ds-history` and imports one item, version 1; `ap1` is a
  program effect node declaring `appendsTo: ds-history` and no approval mode, whose inputs are
  trusted, so its appends are made without a question. ("Pre-approved" is that: the
  `preApproved` mode lists targets by an argument, and `drome_append` has none.)
- **BS-236's attempts** are a derivation and an effect node declaring no `appendsTo`, each
  calling `drome_append`; the refusal is the call's `closing`, `refused`, `append-not-declared`.
- **BS-238's private read** is an input from a Dataset declared private to `p-4711`, trusted;
  the item is appended as `content`.
- **BS-239's reader** `jr` is held open (holds) while `ap1` appends, then released; "every read"
  is each `ready` entry of `ds-history` and `datasetVersions` in `admitted`.
- **BS-240's second delivery** is `redeliver(job, call)` on `ap1`'s settled append: it answers
  the same version, and `ds-history` stays at version 2 with the items once.
- **Closed scenarios** read only `digest` from `import_artifact`, and none imports into a
  Dataset after a reader is admitted; the test session shows every closed scenario still passes.

### As built in area 7.1

PR #89, 2026-10-10, where this section left it to the code:

- **Storage**: migration 17 adds `dataset_series`, one insert-only row per version — `dataset`,
  `version`, `by`, `at` and `call` (`<job>/<call>` for an append, null for an import) — with
  `UNIQUE (dataset, call)`, the key that makes an append happen once. `dataset_item` gains
  `series`, the version that added the item, and `supersedes`. Items imported before this build
  became one version each; nothing else was migrated. No crates added.
- **One transaction per addition**: an append checks its key and its `supersedes`, takes the next
  version and inserts it and its items in one write transaction; a call already applied answers
  the version it made and adds nothing. The redelivery seam goes through the same handling, and
  appends nothing, `not-redeliverable` included.
- **The order of the checks** before the act: `append-not-declared`, `malformed`, `unknown-item`,
  `not-readable`; then the question, if the node has an approval mode or the attempt has read
  untrusted content; then the intent. `unknown-item` is checked again inside the transaction.
- **Labels**: each item gets the attempt's labels at the call joined with those of the references
  it names, as extra reads, held in `artifact_label` like any artifact's; `dataset_item(name,
  n).labels` reads them there.
- **Pinning**: admission records `datasetVersions` on each node that reads a Dataset. A job reads
  the version in its `admitted` record or, for a Dataset only a node added later reads, that
  node's own pin. Ready entries, resolvers and placement (FS-163, FS-312) all read that version's
  items.
- **Admission of `appendsTo`**: `appends-not-effect`, an unregistered Dataset, `shared-read-only`
  and `other-project`, each naming the node.
- **Reading**: version 0 of `dataset(name)` has `by` null and the Dataset's first registration
  time as `at`. Dataset items are served by `GET /v0/artifacts/<digest>`, as imports are.
- **`drome_append` is not in an agent's function list**, as `drome_export` is not (area 6.2): an
  agent's call to it is handled, and no closed scenario's model request changes. Carried forward
  with export's: a model is not told these tools exist. Shown to an agent whose node declares
  `appendsTo` once OQ-23's round is built ("drome's API, from area 7.2, for OQ-23").

## drome's API, from area 7.2

What area 7.2's tests need, specified before its test session. Decided by the owner, 2026-10-10,
at the review of area 7.2: a Skill's adoption case is a task and a Check, each run by an agent
attempt of the registering job with one version of the Skill loaded, on a model the adoption entry
names; a Model's adoption case is a Check of the weights, run offline, since a registered Model
has no endpoint; and an attempt that loads a registered Skill has read it, as FS-333 says of a
Model.

**Meets** 7.2: FS-325 to FS-334. `GET /v0/build` lists `7.2`.

### A registration

- **`drome_register`**, drome's own tool, with `reference`: the digest of an artifact the attempt
  may read. The object is the node's `registers` `{kind, name}`, never an argument. For a first
  version of a Model the call also carries `contextWindow` and `price`; a later version copies
  them from the current one. Offered to every attempt; programs call it through `POST
  /v1/tool/call`, as `drome_export`.
- **Refused before anything runs**, closed `refused` with no intent, the reason starting with its
  code, and the object unchanged:
  - `register-not-declared` — the node is a derivation, or an effect node with no `registers`
    (FS-325, BS-302);
  - `not-readable` — a reference the attempt may not read (area 6.2's reasons);
  - `malformed` — for a Skill, an artifact that is not UTF-8 text; for a first Model version, no
    `contextWindow` or `price`;
  - `already-registering` — the node has a registration whose question is still open.
- **Then the comparison** (below), unless the object has no version yet (FS-327: a first version
  has nothing to beat). A registration that does not beat the current version by the margin is
  closed `refused`, `did-not-beat`, with its comparison recorded, and nobody is asked (BS-242).
- **Then the owner's question** (FS-326): `<call>-q`, `addressedTo` `person`, `raisedBy`
  `registration`, route `["person"]`, `names` holding `call`, `object` (`kind`, `name`), `reference`
  and `comparison` (its record's `seq`, or null for a first version), options `allow` and `deny`.
  Only the owner's answer counts: anyone else's is refused 403 `refused`, `not-the-owner`, and the
  question stays open. No approval mode, pre-approval or resolver answers it (FS-328), and the
  node is blocked while it is open.
- **On `allow`**, the act: its intent (class `acts`, no risk class), then drome publishes the next
  version of the object (FS-330) and settles the call with `{"kind", "name", "version"}`. **On
  `deny`**, the call is closed `refused`, `denied`, and the attempt goes on.
- **A node may register more than once**, one registration at a time; each call is its own act,
  keyed by its call id.
- **The version** is written as the owner's, since only the owner writes Models and Skills
  (FS-249): a Skill's spec is `{text}`, the artifact's text; a Model's is `{weights, contextWindow,
  price}`, with no endpoint (FS-334). Its record, in the cross-job table `registration`, holds the
  kind, name and version, the job, node and call, the artifact's digest, its receipt (FS-331),
  the comparison and the owner's answer.
- **The receipt** is made at the allow, as area 5.6 makes a delivered result's: the artifact's
  lineage read backwards, with the checks behind it. A registered artifact is the second thing
  with a receipt: `receipt(digest)` answers it, as for a delivered result, and the record names
  the receipt's digest.

### The comparison

It runs as the registering job (FS-327): on its budget (FS-264), under its policy and its fences,
and every call it makes is a call in the job's log (FS-252, BS-285).

- **For a Skill**, the adoption entry names a `model` and each case a `task` and a `check`. For
  each case, and for each side — the current version and the candidate — drome runs one agent
  attempt of the registering node's job: on the entry's model, with that side's Skill text loaded
  as its one skill, the case's task as its task, no tools, and no inputs. The case's Check judges
  its output as any Check judges an output (area 1.4). 2 × the cases attempts in all; they may run
  at once.
- **For a Model**, each case is a `check` alone. For each case and each side, the Check judges that
  side's weights artifact, given to it as `/run/drome/output`, offline in its own unit. A current
  version with no `weights` — one the owner declared with only an endpoint — cannot be compared:
  the registration is closed `refused`, `incumbent-not-comparable`.
- **Comparison attempts** are attempts of the registering node with the role `comparison`, ids
  `<call>-cmp-<side>-<case>` (`side` `current` or `candidate`, `case` from 1), each with its
  `attempt-started`, requests, output and `check` records; they are not the node's attempts for
  its retries, outputs or state.
- **A side passes a case** when its Check's result is `pass`; `fail`, `undecided` and `error` do
  not, and an attempt that fails before an output fails its case. The candidate beats the current
  version when its passes ≥ the current version's passes + `margin`.
- **The `comparison` record**: `{"call", "object": {"kind", "name"}, "current": <version>,
  "cases": [{"case", "task"?, "check", "current": <result>, "candidate": <result>,
  "attempts": {"current", "candidate"}?}], "passes": {"current", "candidate"}, "margin",
  "outcome": "offered" | "did-not-beat"}`, appended to the job's log before the question or the
  refusal. The question's `names.comparison` is its `seq`, so the owner reads every case and both
  results (FS-328).
- **Budget and labels**: a comparison stopped by the budget closes the registration `refused`,
  `budget`. The candidate's attempts have read the candidate (below), so a candidate private to a
  principal is placed as that principal's content must be (FS-160).

### What admission checks

- **A node's `registers`**: the node is recorded as an effect node, or it is rejected
  `registers-not-effect`; the object is the node's own project's, `shared` being read-only
  (`shared-read-only`) and another project `other-project`.
- **Adoption cases** (FS-329): a node registering an object that has a version, under a policy
  with no `adoption` entry for it, is rejected `no-adoption-cases`, naming the node and the
  object. An object with no version needs none. A case's Check, and a Skill entry's model, must
  be registered, as any reference.
- **A Model with no endpoint** (FS-334): a node using a Model version that has no `endpoint` — as
  `model`, in `attemptModels`, or as a resolver's model — is rejected `no-endpoint`, naming the
  node, the Model and the version.

### Labels

- **A registered version carries its artifact's labels** (FS-332). A version the owner declares
  naming `weights` carries the weights' labels, whatever else it says (FS-334), so a serving
  version cannot launder them.
- **Using it is reading it**: a request to a Model version that carries labels adds them to what
  the attempt has read, before the request is sent (FS-333). An attempt that loads a Skill
  version carrying labels has read it, when its first request is sent. Objects with no labels —
  every one the owner declared without `weights` — add nothing, as before (area 2.5).
- **Placement** (area 6.4) counts those labels when it is checked before an attempt and before
  each request.

### Reading

- **`object(kind, name, version)`** of a Model or a Skill gains `labels` (null for none) and
  `registration`: null, or `{"job", "node", "call", "digest", "receipt", "comparison", "answer"}`.
- **`GET /v0/registrations`**, client `registrations()`, lists the records, oldest first; `GET
  /v0/registrations?kind=&name=` narrows them to one object.

### For the test session

- **The Background's `j1`** runs under a policy declaring an adoption entry for `sk-br` (FS-329
  would reject it otherwise), except in BS-243, which declares none at first.
- **BS-242's passes** come from the test model and the Checks: the model answers by the Skill text
  its request carries, and each case's Check passes by what that answer holds, so the current
  version passes 12 of 20 and the candidate 15 or 13.
- **BS-245's `m-ft`** is a first version, so it needs no cases: registered, allowed by the owner,
  then given an endpoint by a version the owner declares naming the weights and a test model's
  endpoint, which `n1` uses.
- **BS-246's "missing endpoint"** is `no-endpoint`.
- **Carried forward**: a Check's unit declares no resources, so a Model's case that needs a GPU waits
  for area 7.3 to give Checks resources; v0's cases run on what a Check's unit has. (Area 7.3's
  review gave Checks `resources`: see "drome's API, from area 7.3".)

### As built in area 7.2

PR #92, 2026-10-10, where this section left it to the code:

- **Storage**: migration 18 adds `attempt.role` and the cross-job, insert-only table
  `registration` — project, kind, name, version, job, node, call, digest, receipt, comparison,
  answer, at — keyed by the object's version and `UNIQUE (job, call)`, so an allow handled twice,
  or again on recovery, publishes once. The version and its record are written in one
  transaction, as the owner's. No crates added.
- **Comparison attempts run in drome, with no unit**: granted no tools and reading no inputs, they
  run as the acceptance judge's requests do, until a response with no tool call, whose content is
  the output; a tool call the model makes anyway is closed `refused`. Each has its
  `attempt-started` (role `comparison`), requests, `emitted`, `check` and `attempt-ended`; the
  case's Check runs in a unit of its own. A Model case's attempt records a `read` of the weights
  as `input`. At most 8 run at once.
- **They are not the node's attempts**: kept out of its history, attempt rows, branch fence,
  report, receipt and fan-out. Recovery ends one left running `interrupted`.
- **The comparison runs inside the `drome_register` call**, which waits on it and then answers the
  refusal, or `ended` while the owner's question is open; `budget` is the refusal when the job is
  stopped during it.
- **The owner's question** is answered through the ordinary answer API; for `raisedBy:
  registration` only the owner passes, anyone else 403 `refused`, `not-the-owner`, with nothing
  recorded. A cut-off answer counts as a deny. As for every approval, the asking attempt has
  ended: `deny` closes the call `refused`, `denied`, and starts a new attempt of the node; `allow`
  makes the act — intent class `acts`, publish, settlement `{"kind", "name", "version"}` — then
  starts the attempt that reads it.
- **The receipt** is the producing job's, with `outcome` `registered`, stored at the allow and
  labelled as the artifact; `receipt(digest)` and `artifact(receipt)` answer it.
- **Labels are read, not copied**: a Model version's labels are its `weights`', a registered
  Skill's its artifact's, so a later declassification or erasure reaches them. A request to a
  Model naming weights records a `read` `as` `model`; a node loading a labelled Skill reads it `as`
  `skill` with its first request. Placement before an attempt joins both.
- **`no-endpoint`** is refused for a Model version that names weights and no endpoint, which,
  since SCHEMA.yaml requires one or the other, is every version with no endpoint. Checked for a
  node's `model`, `attemptModels` and a resolver's model.
- **`drome_register` is not in an agent's function list**, as `drome_export` (6.2) and
  `drome_append` (7.1) are not; an agent's call to it is handled. Carried forward with theirs, as
  OQ-23, decided 2026-10-10: see "drome's API, from area 7.2, for OQ-23".
- **The client's `manifests.py`** is regenerated from SCHEMA.yaml (adoption cases as objects; it
  also picked up `baseRules`, which it had missed).

## drome's API, from area 7.3

What area 7.3's tests need, specified before its test session. Decided by the owner, 2026-10-10,
at the review of area 7.3: the owner declares what drome's host offers when drome starts, and
what is not declared is detected; the device nodes of a unit's declared GPUs are the one host
device `full` isolation allows; a Check declares resources as a program node does; and CI runs
the area on drome-ci against a declared stand-in GPU, while the test and build sessions also run
it on homelab against a real one.

**Meets** 7.3: FS-335 to FS-340. `GET /v0/build` lists `7.3`.

### What the host offers

- **`drome serve --host-resources <file>`**, in every build: a JSON file `{"cpus", "memoryMiB",
  "gpus": [{"kind", "devices": [<path>...]}]}`, each field optional. An omitted `cpus` or
  `memoryMiB` is detected (`nproc`, `MemTotal`); GPUs are never detected, since their kinds are
  the owner's names (FS-336), so omitted `gpus` is none. A GPU's devices are host character
  devices; one that is missing or not a character device, or a file that does not parse, makes
  drome refuse to start, naming it. So does a device whose group is root's, or that its group
  cannot both read and write (decided by the owner, 2026-11-02; see "A unit can open its GPU"). drome trusts the declaration: memory beyond what the machine
  has is the owner's call. On a host drome shares with other tools, the owner declares `cpus`
  and `memoryMiB` below the machine's, leaving the rest to them, and keeps them off the GPUs
  drome is given; drome reads nothing else (decided by the owner, 2026-11-03, OQ-54, 1a and
  3a).
- **`--gpus <n>` stays** (area 4.1's, which BS-287 starts drome with): n GPUs of kind `gpu` with
  no devices, counted and not attached, as before. GPUs given both by `--gpus` and in
  `--host-resources` make drome refuse to start, naming both; `--gpus` beside a file that
  declares no `gpus` adds its GPUs to it. Decided by the owner, 2026-10-10, when the test session
  found 4.1's flag, which this section had not named.
- **The `waiting` record** takes this area's shape, `{"attempt", "resources", "free"}`, replacing
  4.1's `{"attempt", "on"}`: no closed scenario reads `on` (BS-287 shows there is none).
- **One host** in v0 (OQ-6), named by `--host-name`. "Any host drome runs units on" (FS-336) is
  that one.
- **`GET /v0/hosts`**, client `hosts()`: `{"hosts": [{"name", "cpus", "memoryMiB", "gpus":
  [{"index", "kind"}], "free": {"cpus", "memoryMiB", "gpus": [<index>...]}}]}`. Ships in every
  build; it names what the host offers, not what runs there.

### The ledger, and what a unit gets

- **A unit that declares `resources`** — a program node's attempt, or a Check's run — takes
  them from the host's ledger, all at once, before its unit is created, and gives them back when
  its unit is removed. A unit that declares none has today's fixed limits and takes nothing from
  the ledger.
- **What it is given** (FS-335), in its unit's spec:
  - `cpus`: a CPU quota of `cpus` processors (`cpu.max`), and, when `cpus` is whole, a cpuset of
    that many processors taken from the ledger, so that `nproc` in the unit says `cpus`;
  - `memoryMiB`: `memory.max` of that much, and no swap;
  - `gpus`: that many GPUs from the ledger, of `gpuKind` when it is declared; each one's device
    nodes are allowed by the unit's device rules and mounted at the same paths, and the attempt
    can open them for reading and writing (BS-531): the unit's user namespace also maps each
    device's host group, one unit gid from 65536 per distinct group, and the attempt holds those
    gids as supplementary groups;
  - a read-only file **`/run/drome/resources.json`**: `{"cpus", "memoryMiB", "gpus": [{"index",
    "kind", "devices"}], "maxRunSeconds"}`, what was given, and `DROME_GPUS`, the indices, comma
    separated.
- **Isolation** (FS-52): a unit's declared GPUs' device nodes are the one host device `full`
  allows, and their groups the one host ids beyond the unit's own range its user namespace
  maps; any other device or mapped id still makes a unit `partial`. The `attempt-started` record gains
  `resources`, what was given.

### Admission

- **Against the policy** (FS-336): each of `cpus`, `memoryMiB`, `gpus` and `maxRunSeconds` above
  the policy's `maxResources` rejects the job, `resources-over-policy`, naming the node, the field,
  the value and the limit.
- **Against the host**: a count beyond what the host offers, or a `gpuKind` none of its GPUs has,
  or more GPUs of that kind than it has, rejects the job, `no-host-offers`, naming the node, the
  field and what the host offers. Refused for good: waiting is for what is busy (FS-337).
- **A wait** (FS-338): a node declaring `resources` with no `maxWaitSeconds`, under a policy with
  no `resourceWaitSeconds`, is rejected `no-resource-wait`, naming the node.
- **Checks**: a Check named by the job — a contract's, a fuse's, an acceptance contract's, an
  adoption case's — is admitted against the same rules, its wait coming from the job's policy.

### Waiting

- **An attempt whose resources are not all free waits** (FS-337): it is recorded `waiting`, with a
  `waiting` record `{"attempt", "resources": <wanted>, "free": <free now>}`, and starts only when
  every one is free; it never starts with part. Waiting attempts are served in the order they
  began to wait.
- **Past its wait** — the node's `maxWaitSeconds`, or the policy's `resourceWaitSeconds`,
  measured on the durable clock from when it began to wait — the node blocks with one question,
  `<attempt>-resources`, `addressedTo` `person`, `raisedBy` `resources`, `names` holding the
  resources wanted and those free, options `keep-waiting` (another wait of the same length) and
  `fail` (the attempt fails, class `budget`). The attempt keeps its place while the question is
  open.

### Limits

- **Run time** (FS-339): an attempt still running `maxRunSeconds` after its unit started, on the
  durable clock, is stopped: its unit is killed and removed, its checkpoint is kept (FS-113), and
  it fails with class `budget`, reason `run-time`; its node blocks, as a budget failure's does.
- **Memory** (FS-340): an attempt past `memoryMiB` is killed by the kernel inside its own cgroup,
  and nothing else is. drome reads the unit's `oom_kill` count when the unit ends; a non-zero
  count fails the attempt with class `budget`, reason `memory`, and its node blocks.
- **A Check** stopped at either limit is the result `error` (FS-366).

### For the test session

- **CI stays on drome-ci.** The tests start drome there with `--host-name h1` and a declared
  inventory: memory enough for BS-247's 16 GiB, and 1 GPU of a test kind whose device is a
  stand-in character device, `/dev/drome-gpu0` (the major and minor of `/dev/null`), which
  drome-ci provides through a `tmpfiles.d` entry, the owner's to add, since it needs root. BS-247's "what its unit sees" is `nproc`,
  `memory.max`, the device nodes present and `/run/drome/resources.json`.
- **The stand-in is mode 0660, owner root, group `drome-gpu`**, a group no user is in, as
  homelab's `renderD128` is `root:render 0660` (from 2026-11-02; it was 0666, which hid what
  BS-531 checks). The owner changes the `tmpfiles.d` entry on drome-ci and on drome-ci-2 and adds
  the group. BS-531's open is `open(path, O_RDWR)` on each path in `/run/drome/resources.json`,
  done by the program in the unit; on the stand-in it reads nothing and writes nothing.
- **Also on homelab** (192.168.1.216, `ssh homelab`): the test session runs `@area-7.3` there
  against homelab's own GPU — the Arc iGPU, declared with kind `arc` and the device
  `/dev/dri/renderD128` — and real memory, and its PR reports that run beside CI's. The build
  session does the same before its PR. The gate never depends on homelab: it may be switched off.
  Setting homelab up for the role sessions is the owner's, since it needs root there.
- **BS-249 and BS-250** hold `t1` running with `hold-attempt` (area 2.2) and move the test clock; BS-251's
  60 s is the test clock; BS-252 allocates for real, past `memory.max`.
- **Checks' resources** have no scenario; the build adds unit tests of their ledger and waits.

### A unit can open its GPU

Found by area 7.4's test session, 2026-11-02 (PR #216), and decided by the owner the same day.
In a unit given homelab's Arc GPU, `renderD128` was present but showed as `65534:65534`, mode
0660: its host owner and group, root and `render`, are outside the unit's user namespace (area
1.2 maps unit ids 0 to 65535 onto host ids from 2^30), so the kernel refused the program's
`open()` and PyTorch saw no GPU. The same training outside drome, in a container given only
that device, ran on `xpu:0`. FS-335's "given" includes being able to open; BS-247 checked only
presence, and CI's 0666 stand-in let anyone open it.

- **The mapping**: for a unit given GPUs, drome adds to the unit's `gidMappings` one extent of
  size 1 per distinct host group of their device nodes, at unit gids from 65536 in the order the
  devices are listed, and the attempt's `process.user.additionalGids` holds them. The unit's
  owner id and its other groups are unchanged, and no host uid is mapped beyond its range.
- **The rootfs** keeps area 1.2's single range in the snapshot labels
  (`containerd.io/snapshot/gidmapping`): no image file has a gid past 65535. The build session
  checks on homelab that containerd accepts a spec whose `gidMappings` has more extents than the
  label, before its PR.
- **At start**, drome reads each declared device's group with `stat`, refusing a group of 0 or a
  mode without both group read and write, naming the device ("What the host offers").
- **A Check's unit** given GPUs gets the same.
- **Unit tests** cover the spec built for a unit with 0, 1 and 2 GPUs whose devices share a
  group, and with 2 groups.

### As built in area 7.3

PR #93, 2026-10-10, where this section left it to the code:

- **What an attempt is given is fixed when it starts**, on its `attempt-started` record
  (`resources`: `cpus`, `cpuset`, `memoryMiB`, `gpus: [{index, kind, devices}]`,
  `maxRunSeconds`), before its claim (area 4.1): the GPUs and processors free then, or, if none
  are, busy ones it then waits for exactly. The claim is won only when all of it is free. To plan,
  drome counts the live claims, the Checks running and the attempts already waiting, so two
  attempts are not given the same GPU while another is free.
- **The ledger** is the live claims' `resources`: migration 19 adds `claim.resources`, from the
  `lease` claim record, which carries `resources` beside `gpus`. Checks hold theirs in memory; one
  lock serialises a claim's decision and a Check's take. No crates added.
- **Waiting**: the waiting attempts are offered what is freed one at a time, in the order they
  began to wait. The wait is checked every 250 ms and after each clock advance, measured from the
  `waiting` record or the last `keep-waiting`; a later question past the same attempt's wait is
  `<attempt>-resources-<n>`, and while one is open the attempt is not claimed. `fail` ends it
  `failed`, `budget`, source `structural`. A waiting attempt whose node has ended is cancelled.
- **cpus**: a quota of `cpus` × 100 ms per 100 ms; whole processors also get a cpuset, taken over
  drome's own affinity.
- **A unit that declares resources sees its own cgroup**, mounted read-only at `/sys/fs/cgroup`
  through its cgroup namespace, so it can read the limits it was given; other units are
  unchanged. Each declared GPU device has an allow rule (`c`, major, minor, `rwm`) and a bind
  mount at the same path.
- **Memory**: `oom_kill` is read from the unit's `memory.events` when the unit stops of itself,
  before it is removed; a non-zero count fails the attempt `budget`, reason `memory`, and adds a
  `unit` record `oom-killed`. **Run time** is measured from the unit's start on the durable clock;
  past it the attempt ends `budget`, reason `run-time`, with a `unit` record `stopped`.
- **Checks** named by a job — a contract's, a fuse's, the acceptance contract's, an adoption
  case's — are checked at admission like a node's resources, take from the ledger before their unit
  is created, and wait while what they need is busy; past the policy's wait or their run-time
  limit their result is `error`.
- **A wait is required for any declared resource** but `maxWaitSeconds` alone, as FS-338 says;
  area 4.1 required one for GPUs only. `--gpus` stays (BS-287 passes), and a `--host-resources`
  key other than `cpus`, `memoryMiB` or `gpus` refuses the start.
- **Run on homelab** (PR #93), against the Arc iGPU (`arc:/dev/dri/renderD128`) and real memory:
  the area 8 of 8, then ten parallel runs, each scenario 10 of 10. The tests PR (#91) ran there
  too, every step as far as the code then allowed. CI and the gate stay on drome-ci.

## drome's API, from area 7.2, for OQ-23

What OQ-23's round needs, specified before its test session. Decided by the owner, 2026-10-10, at
the review after section 7 (OQ-23): each of drome's own act tools is shown to an agent only where
its node declares the act it carries out, as `drome_create` is offered only to a node that may
grow (area 4.4); a call from any other node is refused as before.

**Meets** FS-388, with FS-320, FS-325 and FS-360 as they stand.

### Which tool, to which attempt

| A node that declares | Is shown | Refused elsewhere as |
|---|---|---|
| `exportsTo` | `drome_export` | `export-not-declared` (area 6.2) |
| `appendsTo` | `drome_append` | `append-not-declared` (area 7.1) |
| `registers` | `drome_register` | `register-not-declared` (area 7.2) |

- **Shown to the node's own agent attempts**, in every model request each makes, beside its
  granted tools and drome's other tools ("drome's own tools, as a model sees them"). The schema
  allows these fields on an effect node only, so a derivation is shown none of them.
- **Never shown to** a resolver offered the node's questions, a judge, a check, or an attempt of
  a registration's comparison (area 7.2): they act for the node or on its output, not as it. What
  each is offered is otherwise unchanged.
- **Programs are unchanged**: they are offered all three through `POST /v1/tool/call` and refused
  as the table says.
- **What a call does is unchanged**: the same act, the same refusals before an intent, the same
  approvals, under the same call id rules (areas 6.2, 7.1, 7.2). An agent is answered as for any
  tool, a refusal as an error result.

### The definitions

Each takes its arguments as its area specifies them, never the destination, which is the node's:

- **`drome_export`**: `reference`, a digest. Its description names the node's `exportsTo`, the
  project and the name the artifact takes there, and says the export is an act that may wait for
  approval.
- **`drome_append`**: `items`, a non-empty list, each `{"content"}` or `{"reference"}`, with an
  optional `supersedes`. Its description names the node's `appendsTo` Dataset, and says an item
  is never rewritten: a correction is a new item that supersedes an earlier one.
- **`drome_register`**: `reference`, and `contextWindow` and `price`, required for the first
  version of a Model only. Its description names the node's `registers` object, and says a
  registration is compared with the current version and then waits for the owner.

The wording of each description is the build's, recorded under "As built". A definition sits in a
request as a granted tool's does; FS-344's fixed parts are unchanged.

### For the test session

- **BS-321's nodes** are agents on the test model `tm`, each the one node of a job of its own in
  `default`. The export row needs `pb` accepting exports from `default` (area 6.2's steps); the
  append row the Dataset `ds-history` (7.1); the register row the area's Background `sk-br` at
  version 1, so the policy declares adoption cases for it, as BS-242's does (FS-329). `tm` gives a
  final answer at once: nothing is called, so nothing acts and nothing asks.
- **The step** reads the function list of every request `tm` received, as BS-312's do, and
  compares the names among `drome_export`, `drome_append` and `drome_register` with the row's.
- **No closed scenario changes**: every node of the closed scenarios that exports, appends or
  registers is a program (`test/support/exports.py`, `datasets.py`, `registrations.py`), checked
  2026-10-10, so no closed scenario's model request gains a definition.
- **Area 7.2 is closed**, so main's run between the tests PR and the build PR fails BS-321 under
  the gate, as main's runs 912 and 922 failed BS-320 between OQ-22's tests and build. The build
  PR is merged after main's run on the tests has finished, and its run closes the round.

### As built in area 7.2, for OQ-23

PRs #94 (tests) and #95 (build), 2026-10-11, where this section left it to the code:

- **Where they sit**: in `gateway.rs`'s `tool_definitions`, after `drome_create` and before
  `drome_read`, in the order export, append, register.
- **Who is shown one**: an attempt for which the tool's own module's `declared()` holds — the node
  is recorded `effect` and its declaration names the destination — the same test the call applies,
  so what is shown and what is refused cannot drift apart. An attempt with `resolves` (a resolver)
  or a `role` (a comparison) is shown none; judges and checks build their own tool lists.
- **The definitions**, `<…>` filled from the node's declaration:
  - `drome_export`, parameters `{reference: string}`, `reference` required: "Export an artifact
    you may read to the project `<project>`, which this node declares in exportsTo, where it
    becomes the next version of `<as>`. It is an act: it may wait for a person's approval, and this
    node exports at most once."
  - `drome_append`, parameters `{items: [{content: string, reference: string, supersedes:
    integer}], minItems 1}`, `items` required: "Append items to the Dataset `<dataset>`, which this
    node declares in appendsTo, as its next version. An item is never rewritten: a correction is a
    new item that supersedes an earlier one, by its number, and both stay."
  - `drome_register`, parameters `{reference: string, contextWindow: integer, price:
    {inputPerMTok: number, outputPerMTok: number}}`, `reference` required, the other two described
    as required for a Model's first version only: "Register an artifact as a new version of the
    `<kind>` `<name>`, which this node declares in registers. It is compared with the current
    version on the owner's adoption cases, and then waits for the owner, who alone adopts it."
- **Tests**: BS-321's export row declares its job into `default` (`World.project`), since
  declaring `pa` and `pb` makes the tests' own user a member of three projects; nothing changes for
  any other scenario. A unit test in `gateway.rs` covers a resolver and a comparison's attempt.
- **CI**: PR #95's run 971, 483 of 483. Main's run 974 on the merge, `a4f0081`, whose `code/` and
  `test/` are those of run 971, failed BS-124 once (19 of 20 judge requests; area 3.2, untouched
  here) and found no result for BS-322, whose spec reached `main` before its tests (OQ-19). No
  crates added.

## drome's API, from area 6.5, for OQ-19

What OQ-19's round needs, specified before its test session. Decided by the owner, 2026-10-10, at
the review after section 7 (OQ-19): every settled `acts` call is a release of everything its
attempt had read before the call's `intent`, computed when the query is read, as a delivered
result's lineage is; a release says `via`; an export is not a release. Approved on 2026-10-11
with what this section adds: a call closed `unknown` is a release too, an act's `digest` is its
arguments, a compensation releases what its act did, and a notification carrying a question's
text is a release.

**Meets** FS-389, with FS-318 as it stands.

### Which calls are releases

- **An act** is a call whose `intent` names a tool of class `acts` and an attempt: a granted tool
  an agent or a program calls, or a proposed action a program effect node carries out (area 2.4).
- **A compensation** (area 2.3) is drome's own act, with `by` `drome` and no attempt, and sends
  the compensated act's arguments and settled result: it is a release of what that act released,
  and of the principals its result's lineage reaches, with `call` its own id.
- **It is a release once its outcome may have reached the world**: a `settlement`, or a `closing`
  with outcome `unknown` (FS-6), since drome cannot tell an unknown call did not act. A call closed
  `refused`, `denied` or `interrupted` before it was made released nothing.
- **drome's own tools are not releases**: `drome_export` crosses into another project, and
  `drome_append` and `drome_register` stay inside drome; what they carry is read, labelled and
  erased as any artifact of the receiving project, Dataset or object. A delivered result stays a
  release as area 6.5 has it.
- **A notification** (area 4.2, "Notifications") is drome's own call to the policy's `notify`
  tool, with no attempt. Decided by the owner, 2026-10-11: one whose arguments carry the
  question's `needed`, `why` and `options` is a release, once settled or `unknown`, of the
  question's labels and of the principals they name, which are those of what the raising attempt
  had read (FS-221; the labels of the question's `text`, OQ-22). One sent with only `{"job",
  "question", "where"}` (FS-223) carries no text and released nothing.

### What an act released

- **What its attempt had read before the call**: the attempt's `read` records that precede the
  call's `intent` in the log — inputs given whole, `drome_read`, `GET /v1/artifacts`, and tool
  results received (area 2.5) — and, through each, the principals its lineage reaches, as area
  6.5's "As built" computes them for a delivered result: labels, each publication's
  `declassified.from`, and what the publishing attempt read, recursively.
- **Its labels** are the attempt's labels at the intent: the most restrictive of what it had read
  until then, as area 2.5 computes an attempt's labels.
- **A read after the intent does not count**, nor does the call's own result: the arguments were
  fixed when the intent was recorded.

### The release query

- **`GET /v0/releases?principal=<p>`**, client `releases(principal)`, answers as area 6.5 says,
  each entry now with `via`:
  - `"result"`: `{"via", "digest", "job", "at", "labels", "erased"}`, as today;
  - `"act"`: `{"via", "digest", "job", "call", "tool", "outcome", "at", "labels", "erased"}`, where
    `digest` is the call's `arguments`, `tool` the tool's `<name>@<version>` from the intent,
    `outcome` `settled` or `unknown`, `at` the settlement's or closing's time, and `erased` as for a
    result: the erasure that reached the digest, or null. A compensation's entry is an `act`'s,
    its `call` the compensation's own;
  - `"notification"`: an `act`'s fields, with `question` beside them, naming the question the
    notification was sent for.
- **Ordered by `at`.** Who may read it is unchanged (area 6.5).
- **Computed when read**: the query walks every job that delivered a result, acted or notified;
  no index is added. The cost "As built in area 6.5" notes grows with every job that acts.

### Existing state

Nothing is migrated: every log already holds the `intent`, `settlement`, `closing` and `read`
records the query reads, so an act settled before this build is found as any other.

### For the test session

- **BS-322's node** `a1` is a program effect node of a job of `default`, granted `probe-acts` and
  pre-approved for it at one target with a count of 2 (FS-39), so neither call waits for a person.
  It calls `probe-acts` as `c1`, then reads content private to `p-4711` — the result of
  `probe-private`, as area 6.5's other scenarios read it — then calls `probe-acts` as `c2`, and hands
  over an output.
- **The steps** find `c1` and `c2` by their intents in the job's log, and read `releases("p-4711")`:
  an entry with `via` `act` and `call` `c2`, and none with `call` `c1`. BS-234's three results stay
  as they are, each now with `via` `result`.
- **Area 6.5 is closed**, so main's run between the tests PR and the build PR fails BS-322 under
  the gate, as with BS-320 and BS-321. The build PR is merged after main's run on the tests has
  finished.

### As built in area 6.5, for OQ-19

PRs #96 (tests) and #97 (build), 2026-10-11, where this section left it to the code:

- **Where**: `erasure.rs`. The query is the delivered results, each now `via` `result`, then every
  job whose log holds an `intent` of class `acts` or naming a `question` (`Db::acting_jobs`, one
  query, no index), each job's log read once.
- **What an attempt had read** is followed record by record through the log, so an act counts
  what preceded its intent: the `read` records `labels::read_by` counts (`input`, `call-output`,
  `question`, `skill`, `model`; an answer is not one), the outputs of the attempt's calls settled
  before it, for a node created at run time, what its creator had read (FS-235), and for an
  attempt started on an answer, what the attempt that asked had read (FS-723).
- **An act's labels** are the join of those reads' labels. The `outside-provenance` restriction
  (FS-307) a live attempt carries is not added: the log does not hold it, so an act's labels can
  be less restrictive than its attempt's were. Carried forward.
- **Which intents**: an act — class `acts`, an attempt, not `by` `drome`, a versioned target;
  drome's own tools are told by their unversioned target and are not releases; a compensation —
  `by` `drome` with `compensates`, releasing its act's labels and principals joined with the
  act's settled result's; a notification — `by` `drome` with `question`, a release only when its
  stored arguments hold `needed`.
- **Which outcomes**: the call's first settlement, unless it carries `refused` (an act refused at
  the act, today only an export), or a closing `unknown`.
- **The entry**: as the section says, except `erased`, which is a boolean, as a result's already
  was in area 6.5, not the erasure or null this section wrote.
- **Order**: by `at` as RFC 3339 text, stable; a result with no `at` first.
- **Tests**: BS-322; two unit tests in `erasure.rs` for an act before and after a private result,
  `unknown`, `refused`, drome's own export, compensations, and a notification with and without
  the question's text.
- **`code/Cargo.lock`** gained `chrono` 0.4.45, `chrono-tz` 0.10.4, `phf` 0.12.1, `phf_shared`
  0.12.1 and `siphasher` 1.0.4, missing since area 5.8 (owner approved), with no locked version
  changed.
- **CI**: PR #97's run 981, 484 of 484. Main's run 984 on the merge failed a unit test that reads
  a schema reason, broken by section 8's schema, not by this round, and fixed by 2ae09be; main's
  run 986 then passed BS-322 and failed BS-285 (area 7.2) once more (OQ-17).

## drome's API, from area 8.1

What area 8.1's tests need, specified before its test session. Decided by the owner, 2026-10-11,
at the design of section 8 (OQ-10): a Role is an agent's reusable part, which a declared or a
created node names; the node's own fields win, whole; a Role is pinned at admission and recorded
with the node as resolved; only the owner, or a member permitted the kind, writes one.

**Meets** 8.1: FS-390 to FS-394. `GET /v0/build` lists `8.1`.

### Registering a Role

- **`POST /v0/apply`** registers a `Role` as any other kind: a new version, answered `registered`
  with its name and version, in the declarer's project, or `shared` (FS-298).
- **Who may** (FS-394): the owner; a member whose `kinds` list `Role` (FS-299). Anyone else is
  refused `kind-not-permitted` (area 5.1), the scheduling agent among them.
- **`GET /v0/roles/<name>`**, client `role(name)`, answers `{"name", "project", "versions":
  [{"version", "by", "at", "digest"}]}`, oldest first, as `policy(name)` does; the digest
  resolves through `GET /v0/artifacts/<digest>` to the Role's spec. 404 for a Role that is not
  registered in the caller's project or `shared`.
- **`description`** is stored and returned with the spec. It is never in a model request.

### Resolving a node's Role

- **At admission**, for each node naming `role`: the reference is resolved to an exact version
  (FS-248). The node as resolved is the Role's spec with each field the node declares in its
  place, whole: a node's `tools: []` grants nothing, and its `skills` replace the Role's. Fields
  a Role cannot carry — `name`, `task`, `inputs` and the rest — are the node's alone, and the
  schema refuses them in a Role.
- **The node as resolved is admitted as a declared node is** (FS-392): it must be a valid agent
  node of SCHEMA.yaml without `role`, and every rule of admission applies to it — permitted tools
  (FS-251), placement (FS-163), its context budget against its fixed parts (FS-344), approval
  targets (FS-40), escalation pools. Every reason is listed together (FS-245).
- **Refusals**, each a reason starting with its code and naming the node, with the path
  `/spec/nodes/<i>/role`:
  - `role-not-found` — no Role of that name or version in the job's project or `shared`, or one of
    another project (`other-project`, area 6.2, as for any reference);
  - `role-incomplete` — the node as resolved lacks a field an agent node requires, each named
    (`instructions`, `model`, `output`);
  - a program node naming a Role is refused by the schema (FS-392).
- **Recorded**: each node of `admitted` gains `role`, `<name>@<version>` or null, and `resolved`,
  the digest of the node's declaration as resolved, stored as an artifact the job's callers may
  read. The `model` and `tools` `admitted` already records are the resolved node's. `job()` gives
  each node its `role`.
- **Run**: the node runs on its resolved declaration for the whole job. A new version of the Role
  changes no admitted node, and a re-applied declaration (area 5.5) resolves the Role again only
  for a node it changes.

### A created node naming a Role

- **`drome_create`'s `node`**, and `POST /v1/nodes`'s body, may carry `role` (FS-393). It is
  resolved at the creation as at admission, by the job's project, and the node as resolved is
  checked as a created node is (area 4.4): its tools within its creator's (FS-234), its width
  within the cap. A refusal is the creation's, with the reasons above.
- **The `created` record** carries `role` and `resolved` as `admitted` does for a node.

### What a manifest may carry in area 8.1

The kind `Role`, and a node's `role`. Before 8.1 is built, a `Role` manifest is refused naming
its kind, and a node's `role` naming the field ("What a manifest may carry early").

### For the test session

- **`reviewer`** is a Role of `default` registered by the tests' own user, the owner. **A member
  permitted to declare Roles** is a member of `default` whose `kinds` list `Role` (area 6.1's
  steps). The scheduling agent is drome's `--scheduling-agent` caller (area 5.1).
- **BS-324's transient failure** is the test model's first response failing as transient, the
  Role declaring `recovery.transient.retries: 1`; version 2 is registered while the first attempt
  is held (area 1.5's holds), so the second attempt starts after it.
- **BS-326's creator** is area 4.4's growing node, an agent on `tm` granted `probe-reads`, whose
  model calls `drome_create` twice.
- **A request carries marker "R1"** when its instructions hold it, as area 1.3's steps read a
  request; "carries the definition of" is area 1.2's.

### As built in area 8.1

PRs #99 (tests) and #100 (build), 2026-10-12, where this section left it to the code:

- **Where**: `roles.rs`, called inside admission (`admission::admit_job_on`), so applying, a dry
  run, a re-application (5.5), a schedule's firing (5.8) and a creation (4.4) resolve a Role the
  same way, and every rule of admission reads the nodes as resolved. `tool-not-permitted`
  (FS-251) counts a tool the Role gives as the declarer's.
- **What a node takes**: the ten fields roleSpec shares with a node, each where the node declares
  none, whole. A Role's `description` never enters a node.
- **`role-incomplete`** names every missing field of `instructions`, `model` and `output` in one
  reason; no second schema pass reads the resolved node, since no rule of the node schema joins a
  field a Role may carry with one only a node carries. A node whose Role does not resolve gets
  that reason alone, not "an agent node needs a model" besides. Reasons read `/spec/nodes/<i>/role:
  <code>: …`, naming the node; another project's Role is `other-project`.
- **Recorded**: every node of `admitted`, `created` and a `reapplied` record's `resolved` carries
  `role` and `resolved`, null for a node naming no Role. `resolved` is the bare SHA-256 of the
  canonical JSON of the node as resolved, stored before the record names it.
- **What runs**: `runner::declaration` puts in each node naming a Role the declaration its record
  names, for the whole job (BS-324).
- **Re-application** compares declarations as submitted; a node it changes or adds is resolved
  again, at the Role's version current then, and any other keeps its resolution. A created node
  keeps its declaration as created, naming its Role; FS-234's checks read it as resolved.
- **Registering a Role** checks its schema and `kind-not-permitted` only: its model, tools, skills
  and Checks are resolved when a node names it, in that job's project, so a Role of `shared` may
  name what each project registers.
- **`GET /v0/roles/<name>`** reads in the caller's project (`projects::project_of`), then
  `shared`. Its digests are the bare SHA-256 of each version's canonical spec, which `GET
  /v0/artifacts/<digest>` serves from the registry; `policy(name)`'s keep their `sha256:` prefix.
- **`job()`** gives each node its `role`, or null.
- **CI**: PR #100's run 998 and main's run 1001 on the merge, 92c1188, each 493 of 493; area 8.1
  ten times on drome-ci, every scenario and row 10 of 10. No crates added.

## drome's API, from area 8.2

What area 8.2's tests need, specified before its test session. Decided by the owner, 2026-10-11,
at the design of section 8 (OQ-10): a Template is a job with typed parameters, written `${name}`;
a whole value takes the parameter's type, text takes strings only; a job's own top-level fields
win, `nodes` whole; a Template is pinned at admission, and a schedule's job resolves it again at
each firing; only the owner, or a member permitted the kind, writes one.

**Meets** 8.2: FS-395 to FS-399. `GET /v0/build` lists `8.2`.

### Registering a Template

- **`POST /v0/apply`** registers a `Template` as a Role is (area 8.1), by the same rule of who
  may (FS-399): the scheduling agent is refused `kind-not-permitted`.
- **On its schema alone.** Its `job` is not a job until its parameters are in place, so a
  Template is checked as a job only when a job names it: a Template with a bad placeholder is
  registered, and every job naming it is rejected with the reason (FS-396).
- **`GET /v0/templates/<name>`**, client `template(name)`, answers as `role(name)` does.

### Making the job

At admission, for a job naming `template`, in this order; every reason is listed together
(FS-245), and nothing of a rejected job is admitted:

1. **Resolve** the reference to an exact version (FS-248), in the job's project or `shared`:
   `template-not-found` otherwise, or `other-project` (area 6.2).
2. **Check the parameters**, each reason naming the parameter, path `/spec/params/<name>`:
   - `missing-parameter` — declared, without a default, and not supplied;
   - `unknown-parameter` — supplied, and not declared;
   - `parameter-type` — not of its declared type, the type expected and the value given; a
     default of the wrong type is the same reason, naming the Template;
   - a `ref` parameter is a string matching SCHEMA.yaml's `ref`.
3. **Put them in place.** Every string value of the Template's `job`, never a key, is read for
   placeholders: `${name}`, `name` matching `^[a-z][a-zA-Z0-9]*$`; `$${` stands for a literal
   `${`, and any other `$` is itself.
   - A string that is exactly one placeholder is replaced by the parameter's value with its JSON
     type: `"${cap}"` with `cap` 2 becomes the number 2.
   - A placeholder within longer text is replaced by the parameter's text, and only a `string`
     parameter may stand there: `not-a-string`, naming the parameter and the path of the field.
   - A placeholder naming no declared parameter is `unknown-placeholder`, naming it and its path.
4. **Merge the job's own fields.** Each top-level field of the job other than `template` and
   `params` replaces the Template's, whole: `nodes` replaces every node.
5. **Admit the result as a job** (FS-395, FS-396): it is validated against SCHEMA.yaml's
   `jobSpec` and admitted by every rule there is, its nodes' Roles resolved as area 8.1 says. A
   reason from this step names its path in the job as made, and the Template:
   `/spec/budget/costCapUsd (from price-survey@1)`.

### Recorded

- **`admitted`** gains `template`, `<name>@<version>` or null, `params`, every parameter's value
  as used, defaults included, and `made`, the digest of the job's spec as made, stored as an
  artifact the job's callers may read. `declaration` stays the manifest as submitted.
- **`job()`** gives `template` and `params`. The job runs on what was made, for its whole run; a
  later version of the Template changes no admitted job (FS-397).
- **Re-applying a job's declaration** (area 5.5) makes it again from the version it was admitted
  with, unless the new declaration pins another, and compares what is made as area 5.5 compares
  a declaration.

### A schedule's job

- **A Schedule's `job`** may name a `template` with its `params` and fields of its own, as a job
  does (FS-398). At registration it is checked against the schema only; from area 5.13, as the
  defaults complete it, and each firing completes it again ("drome's API, from area 5.13").
- **Each firing makes its job at its own admission** (area 5.8): an unpinned Template resolves
  to the version current then, and the firing's `admitted` records it with `schedule`. A firing
  whose job cannot be made or admitted is recorded `skipped`, `rejected`, with the reasons, as
  area 5.8 records any rejected firing.
- **A schedule's approval** (area 5.8) is of the schedule's version. A Template it names unpinned
  can change what later firings run without a new approval, as any unpinned reference of a
  schedule's job already can; a schedule that must run only what was approved pins its Template.
  Decided by the owner, 2026-10-12, over requiring a new approval for each Template version.

### What a manifest may carry in area 8.2

The kind `Template`, and a job's `template` and `params`, in a Job or a Schedule's `job`. Before
8.2 is built, each is refused naming it ("What a manifest may carry early").

### For the test session

- **`price-survey`** is a Template of `default` registered by the tests' own user. Its `job` has
  one node, an agent on `tm` whose task is the Background's text and which answers at once, and
  the least contract and budget the schema allows, its cost cap `"${cap}"`. **"A Template placing
  the number `cap` in its task"** is a second Template, its task "survey for `${cap}`".
- **"The job's own policy"** is a Policy of `default` the job names under `policy`, which the
  Template does not.
- **BS-330's version 2** is registered after the job's admission and before its node's first
  attempt ends; the job is read through `job()`, its `admitted` record and `made`.
- **BS-331's schedule** is a manual schedule of `default`, approved as area 5.8's steps approve
  one, fired through the API twice, version 2 registered between the firings.
- **A member permitted to declare Templates** is a member of `default` whose `kinds` list
  `Template`.

### As built in area 8.2

PRs #101 and #102 (tests) and #103 (build), 2026-10-12 and 13, where this section left it to the
code:

- **Where**: `templates.rs`. `api::apply_one_with` makes a Job naming a Template before anything
  else reads it, then applies what was made as any job, so applying, a dry run, a re-application
  (5.5) and a schedule's firing (5.8) make a job the same way, and every rule of admission, Roles
  (8.1) among them, reads the job as made. The manifest as submitted is checked against the
  schema first; who may declare it is checked on it and again on what was made.
- **Reasons**: steps 1 to 3 give `/spec/template: template-not-found: …` or `other-project`,
  `/spec/params/<name>: missing-parameter | unknown-parameter | parameter-type | not-a-string: …`
  (`not-a-string` naming the field's path, as `/spec/nodes/0/task`), and `<path> (from
  <name>@<v>): unknown-placeholder: …`, all listed, and a job with any goes no further. Every
  reason from admitting what was made with a `/spec` path ends its path with `(from
  <name>@<v>)`; the declarer's own reasons are left as they are.
- **Placeholders**: `${` followed by anything but a parameter's name and `}` is text. A
  placeholder whose parameter is missing or of the wrong type gives no second reason. A default is
  type-checked only when it is used. `integer` is a JSON integer, `number` any JSON number, and
  `ref` is checked against SCHEMA.yaml's pattern.
- **No nesting**: a Template whose `job` names a `template` is refused in each job naming it.
- **Recorded**: `admitted` always carries `template`, `params` and `made`, null for a job naming
  no Template. `made` is the digest of the Job manifest as made — the submitted `apiVersion`,
  `kind` and `metadata` with the spec as made — not of the spec alone as this section wrote: it is
  what a job's declaration already is, and what the runner reads. The job's row holds it, so
  `runner::declaration`, `job()` and a re-application read the job as made, for its whole run.
- **Re-application** makes the job again at the version it was admitted with, unless the new
  declaration pins another, and compares what is made, as any declaration is compared.
- **`GET /v0/templates/<name>`** answers as `role(name)` does, its digests the bare SHA-256 of
  each version's canonical spec. **Registering a Template** checks its schema and
  `kind-not-permitted` only.
- **Tests**: BS-330's When step registered version 2 through the same answer the Then steps read,
  so it could never pass; found by the build session and fixed by the test session in #102, a
  Template's registration answer now kept under its own key.
- **CI**: PR #103's run 1015 and main's run 1018 on the merge, 26e86ce, each 503 of 503; area 8.2 ten times on drome-ci, every scenario and row
  10 of 10. No crates added.

## drome's API, from area 9.1

What area 9.1's tests need, specified before its test session. Decided by the owner, 2026-10-13,
at the design of section 9 (OQ-25), and the same day on every question it left open, each as
recommended: a project declares a `Conversation` with fixed labels; a work agent that is not fanned
out joins by declaring `agora`; drome carries messages into members' requests (push), and an agent
posts with `drome_post`; a post is checked against the conversation's labels and is not an act.

**Meets** 9.1: FS-400 to FS-413, and FS-112 as amended. `GET /v0/build` lists `9.1`.

### Registering a Conversation

- **`POST /v0/apply`** registers a `Conversation` as any other kind, by the same rule of who may
  (FS-299): the owner, or a member whose `kinds` list `Conversation`; anyone else is refused
  `kind-not-permitted`. One applied to `shared` is refused `conversation-not-shareable`: a
  conversation never crosses projects (FS-400).
- **Its labels** are completed as an import's are (area 2.5, FS-155): a dimension omitted is
  `private` to the Conversation, its name as principal; every use restriction named by any
  registered Policy; `untrusted`. A new version whose labels, so completed, differ from the first
  version's is refused `conversation-labels-fixed`, naming both (FS-412); one changing only its
  `description` is registered.
- **`GET /v0/conversations/<name>`**, client `conversation(name)`, answers as `role(name)` does,
  with `labels`, the completed labels. 404 for a Conversation not registered in the caller's
  project.

### Joining, at admission

For each node declaring `agora`, every reason listed together (FS-245), each naming the node, path
`/spec/nodes/<i>/agora`:

- **`conversation-not-found`** — a name with no Conversation in the job's own project; a
  Conversation is resolved only there, never in `shared` or another project (FS-400).
- **`agora-not-allowed`**, with why (FS-401): `program`; `fanned-out`, a width above 1 or a range;
  or `graph-role`, naming `check`, `fuse` or `declassify`.
- **`labels-exceed-conversation`** (FS-406) — a Dataset input whose labels exceed the
  conversation's, compared as FS-163 compares them (As built in area 2.5), naming the input, the
  conversation and each dimension that exceeds.
- **Exceeds** means, for labels L against a conversation's C: L's confidentiality level is above
  C's (`public` < `internal` < `private`), or L is `private` to a principal C is not private to;
  or L carries a use restriction C does not; or L is `untrusted` and C `trusted`.
- **A created node** (area 4.4) declaring `agora` is refused `agora-not-allowed`, why `created`:
  joining is declared at admission (OQ-25, "weighed and not taken").
- **Recorded**: each node of `admitted` gains `agora`, the names it joined, `[]` for none; `job()`
  gives each node its `agora`.

### `drome_post`

- **Shown** (FS-402): every step request of a member's attempt carries its definition, beside
  drome's other tools; no other request carries it — a non-member's, a resolver's, a summary's.
- **Arguments**: `conversation`, one of the names the node joined, and `text`, a string. The
  result is `{"seq": <n>}`, the message's number in its conversation.
- **Refusals**, each the call's tool message, the attempt going on (FS-407), checked in this
  order: a `labels` argument, `labels-not-settable` (FS-158); a name the node did not join,
  `not-joined`; `{"error": {"code": "labels-exceed-conversation", "labels": <the attempt's>,
  "conversation": <its labels>}}`, when what the attempt has read so far exceeds the
  conversation's; `{"error": {"code": "message-too-long", "bytes": <n>, "limit": <n>}}`, when
  `text` is longer, in UTF-8 bytes, than the policy's spill limit. A refused post stores nothing.
- **A call from a non-member** is closed `refused`, as any tool not granted (FS-29).

### A message

- **Stored by digest** (FS-411, FS-387): each message is an artifact, the canonical JSON
  `{"conversation", "seq", "from": {"job", "node", "attempt"}, "at", "text"}`, labelled with the
  conversation's labels. `seq` counts from 1 in each conversation, without gaps, assigned under
  the write lock.
- **The conversation's log** is cross-job, as a Dataset's items are (area 2.5): one entry per
  message, `conversation`, `seq`, `message` (its digest), `job`, `node`, `attempt` and `at`. The
  posting job's log gains `posted`: `attempt`, `conversation`, `seq`, `message`. No log record
  holds the text.

### The push

- **Before each step request** of a member's attempt, drome takes, for each conversation the node
  joined, the messages above the last `seq` pushed to this attempt — from the first, for its first
  request (FS-404) — except those this attempt posted itself. A new attempt starts again from the
  first, so it receives its predecessors' posts, named by their attempts (FS-408).
- **When there are any**, the request carries one `user` message after the working history, and
  before a budget warning (FS-78) if there is one: `drome: agora: ` and the JSON `{"messages":
  [...], "earlier": ...}`. Each entry of `messages` is a message's JSON as stored, ordered by
  conversation, then `seq`. `earlier` is absent unless something was left out.
- **Within the spill limit** (FS-404): when the texts together are longer than the policy's spill
  limit, in UTF-8 bytes, the push keeps the newest of them that fit, by `at`, and `earlier` is
  `{"count": <n>, "reference": <digest>}`, the rest stored as one artifact `{"messages": [...]}`
  in the same form, labelled with the most restrictive labels of their conversations. The
  reference is recorded as a read of the attempt, as a spilled result is (As built in area 1.3),
  so `drome_read` gives it. Everything pushed or left out counts as pushed.
- **In later requests** the push stays where it entered, as working history: pruning removes it as
  a tool result, by its place among them, oldest first (FS-405, FS-70); a pruned push is never
  carried again, and a summary may cover it (FS-75).
- **Labels** (FS-409): a request carrying a push is a read of the attempt, of the conversation's
  labels, when it is sent, as an input given whole is (area 2.5).
- **Recorded**, before the request is sent: `pushed`, with `attempt`, `call` (the model request),
  `messages`, the digests in the order carried, and `earlier`, its reference or null. The rebuild
  (`GET /v0/jobs/<job>/calls/<call>/request`, FS-62) reads the push from these digests (FS-410).

### Reading a conversation

| Request | Client | What drome does |
|---|---|---|
| `GET /v0/conversations/<name>/messages?after=<seq>` | `messages(name, after=0)` | `{"conversation", "labels", "messages": [{"seq", "from": {"job", "node", "attempt"}, "at", "text"}]}` from `after`, oldest first (FS-413). An erased message gives `erased`, the erasure record as area 6.5 returns it, in place of `text`. 403 `{"error": "labels", "principals": [...]}` to a caller not allowed every principal the conversation is private to, as area 4.2's question refusals are; 404 to one outside its project |

- **Who is allowed** a principal is the project's policy's `readers` for it (FS-221); for a
  conversation private to itself, its name as principal, the project's policy's `approvers`. A
  conversation not `private` is read by every member of its project.
- People read a conversation and do not post to it, in 9.1.

### Erasure

A message private to a principal is erased by that principal's erasure as any artifact is (area
6.5, FS-313): its conversation's log entry keeps its digest, which resolves to an erasure record,
as do a `pushed` record's and an `earlier` reference's (FS-411).

### The seam area 9.1 adds

| Request | Client | What it does |
|---|---|---|
| `POST /v0/seams/hold-request` | `hold_request(job, node, n)`, then `hold_request(job, node, n, release=True)` | Holds `node`'s running attempt before its `n`th step request is assembled, until released; nothing is pushed, counted or sent meanwhile, and the attempt stays `running`. `job` is the job's manifest name, so a hold can be armed before the job is applied. **Test build only** (FS-341) |

### What a manifest may carry in area 9.1

The kind `Conversation`, and a node's `agora`. Before 9.1 is built, each is refused naming it
("What a manifest may carry early").

### For the test session

- **`c1`, `c2` and `c-p`** are Conversations of `default` registered by the tests' own user, the
  owner, with the labels the Background and the steps give; **`c9`** is one of `other`, a project
  of area 6.1's steps. Every member is an agent on `tm`.
- **A post** is the test model's call of `drome_post` with the marker in its `text`. **"Carries
  marker M, named as from j, n, attempt a"** reads the push's JSON in the request as `tm` recorded
  it.
- **"Held before its second request"** is `hold_request(job, node, 2)`; the test releases it once
  the post's `posted` record is in the posting job's log.
- **BS-337's three messages** are posted by a member of `c1` in an earlier job, `j0`, that has
  ended before `j3` is applied.
- **BS-338's alternation** is a member `n1` posting one message per step, and `n2` held before each
  of its requests in turn until `n1`'s next post is recorded, `n2`'s scripted responses each
  calling `probe-reads`, whose result carries its own marker.
- **BS-340's tool result labelled private** is a tool whose declared `source` is `private` to
  `p-4711` (area 2.5). **BS-341's "before any message"**: `n3` publishes and ends before `n1`'s
  first response.
- **BS-344's member** reads a Dataset input labelled `private` to `p-4711`; the erasure is area
  6.5's.
- **BS-346's readers**: `default`'s project policy lists the owner in `readers` for `p-4711`; a
  member of `default` it does not list, and a member of `other` (area 6.1's steps).

### As built in area 9.1

PRs #104 and #105 (tests) and #106 (build), 2026-10-13, where this section left it to the code:

- **Where**: `agora.rs`: a Conversation's labels, the admission of `agora`, `drome_post`, the
  push, and reading a conversation. A created node declaring `agora` is refused
  `agora-not-allowed` (`created`) before its admission runs.
- **A post's call** has no intent or settlement (section 9). A post made appends `posted` and
  closes its call `closing`, outcome `posted`, reason `posted: {"seq": n}`; a refused one closes
  it `refused`, reason `<code>: <the error as JSON>`, and stores nothing in the conversation. The
  next request's tool message is read from that closing: `{"seq": n}` or `{"error": {...}}`. The
  unit is told `settled` for a post made.
- **`from`** in a message, which this section left open: `job` is the job's id and `attempt` the
  attempt's id, as every other record names them.
- **The conversation's log** is `conversation_message` (project, conversation, seq, message
  digest, job, node, attempt, at), insert-only; its `seq` is assigned under the write lock in the
  transaction that stores and labels the message and appends `posted` and the closing (`Db::post`).
- **A Conversation's labels** are its first version's, completed as an import's whenever needed;
  a new version is compared with them so completed.
- **The push**: for each conversation in the node's `agora` order, the messages above the highest
  pushed to this attempt (carried or left out, read from its `pushed` records), but its own.
  Within the spill limit, the newest that fit by `at`, stopping at the first that does not, so
  everything left out is older. Each message carried, and the `earlier` artifact, is recorded as a
  `read` of kind `message`, which counts in what the attempt has read (FS-409) and makes the
  reference readable by `drome_read`.
- **Pruning**: a push stays at its place, after the rounds before its request; results and pushes
  are pruned oldest first by place (`context::Parts.pushes`); the newest push and the last round's
  results are never pruned; a summary covers a push as it covers the round after it. A push
  carried again is rebuilt from the stored messages and the `earlier` artifact.
- **Reading a conversation**: the caller's projects are searched, `default` first, the owner's
  reaching every project; who is allowed is area 4.2's rule on the project's policy, the
  conversation's own name as principal answered by `approvers`.
- **Placement** (area 6.4): a member's reachable labels include its conversations', so its model
  is chosen for what it may receive.
- **The seam** `hold-request` holds in `gateway::next`, before the request is assembled, the
  `n`th counted among the attempt's step requests; it matches the job by manifest name or id.
- **Client**: `code/python/drome/manifests.py` regenerated from SCHEMA.yaml; it was behind on
  areas 8.1 and 8.2's fields too.
- **Tests**: BS-335 and BS-342 scripted `tm` before any of their steps registered it; found by
  the build session, fixed by the test session in #105.
- **CI**: PR #106's run 1032 on 3167bb6, 528 of 528, which by the owner's approval stood as the
  build's whole-suite run for that commit; main's run 1035 on the merge, 9ed0b55, 528 of 528;
  area 9.1 ten times on drome-ci, every scenario and row 10 of 10. No crates added.

## drome's API, from area 1.6

What area 1.6's tests need, specified before its test session. Decided by the owner, 2026-10-18
(OPEN.md, OQ-26): a Model's spec declares `model`, sent verbatim as every request's `model` field,
and required wherever `endpoint` is; nothing new is recorded.

**Meets** 1.6: FS-414, FS-415. `GET /v0/build` lists `1.6`.

### What the gateway sends

- **Every request's `model` is the Model version's `spec.model`**, as a JSON string, unchanged: an
  agent's step, a summary of its context, an acceptance contract's judge and a fuse's judge alike.
  The Model's name is in no request. Counting whether a request fits its window (FS-76) counts the
  body as it is sent, so with this `model`.
- **A record still names the Model by `name@version`**, in the attempt's records, a call's
  `target` and the receipt's steps. A version is never edited, so its `model` is read from it;
  changing what an endpoint is asked for is a new version.
- **A refusal is the schema's.** A Model with an `endpoint` and no `model` is refused at
  registration with the schema's reason for the missing field, whose pointer is `/spec` and which
  names `model`; a version with `weights` and no `endpoint`, as registration makes it (FS-331), is
  registered as before.

### What the tests need

- **The test models declare their own name as `model`** (`tm` asks for `tm`), unless a scenario
  gives another, so every request a closed area's double receives is byte for byte what it was.
- **Only once `1.6` is built.** `World.model_manifest`, and the support that writes a Model with an
  endpoint itself (registrations, caches, exports, the front door's), add `model` only when
  `GET /v0/build` lists `1.6`, as `projects_built` does for 6.1. Before, drome refuses the field
  (`additionalProperties: false`), and every closed area would fail between the tests PR and the
  build. `support/test_manifests.py`, which validates against SCHEMA.yaml with no drome running,
  builds them as they are once `1.6` is built: with this schema its 118 Model cases fail until it
  does.
- **What a double received**: each test model's double already records every request's body
  (section 1, "Test doubles"); "names the model" reads its `model` field.

### As built in area 1.6

PRs #107 and #108 (tests) and #109 (build), 2026-10-18 and 19, where this section left it to the
code, and one thing it got wrong:

- **The gate above was wrong.** drome compiles SCHEMA.yaml in, so a drome built from the specs'
  commit (59cb341) already required `model` of a Model at an endpoint, and refused the field as
  not built: no such Model registered, with it or without it. Every closed area failed from the
  tests PR to the build, not only area 1.6's scenarios; the owner chose to merge #107 red rather
  than respecify (2026-10-18). The tests keep the gate, which is harmless once 1.6 is built. A
  schema change that requires a field turns `main` red until its build, whatever the tests do.
- **Where**: `runner::Resolved::asked()`, the version's `spec.model`, used by the step request,
  the summary, both judges and each one's fit count, in `gateway.rs`, `acceptance.rs` and
  `cascade.rs`. Admission lists `model` among a Model's fields, and `AREAS_BUILT` holds `1.6`.
- **A version stored before 1.6**, which could declare no `model`, is asked for by its name, as
  it was then. A version registered since cannot lack it.
- **The receipt** records no `model`, as above: its steps name the Model's version.
- **Tests**: BS-347's `When the job holding "n1" runs to completion` was a wording of area 9.1's,
  whose definition read only 9.1's own nodes; found by the build session, fixed by the test
  session in #108, with the wording unchanged.
- **Client**: `code/python/drome/manifests.py` regenerated from SCHEMA.yaml.
- **CI**: PR #109's run 1053 on e26c151, 534 of 534, and `cargo test` 249 of 249; area 1.6 ten
  times on drome-ci, every scenario and row 10 of 10; main's run 1056 on the merge, 4fb2821, 534 of
  534. No crates added.

## drome's API, for issues #111 to #113

Three spec defects found by the first example (test/examples/FINDINGS.md, F2 to F4), corrected
together (code/PLAN.md, "Bugs, spec defects and enhancements"), approved by the owner,
2026-10-19. Their scenarios are in closed areas: BS-350 in 1.3, BS-351 in 1.5, and two rows of
BS-56 in 1.5.

**Meets** FS-416 (#111), FS-417 and FS-418 (#112), FS-92 as corrected (#113). `GET /v0/build`
lists no new area: the areas are closed, and the corrected scenarios join their gate.

### One system message (#111)

- **Every request** drome sends — a step's, a summary's, a judge's — holds one `system` message,
  first, or none. A summary's opens `drome: summarise`; a program fuse's judge request its own
  opening line; the step's is as "How a request is laid out" says. Where the Model's cache step
  adds a marker (`salt`, `none`), the marker is that message's first line, `drome-cache-scope:
  <scope>`, then a blank line.
- **The fixed parts are counted as before**: the marker is in the request's tokens and not in the
  node's fixed parts (FS-344); joining the parts adds two bytes per blank line, counted.
- **"The cache marker"**, in BS-350, is the line `drome-cache-scope: <scope>`; the tests read it
  as the system message's first line, where they read the first message before.

### Usage (#112)

- **`stream_options: {"include_usage": true}`** is in every request's body, the test models'
  included.
- **The usage chunk**: a chunk with `usage` and an empty `choices` is read for its usage, not as a
  choice; a stream that ends without one is priced as FS-418 says.
- **The model's text** for FS-418 is the concatenation, as UTF-8, of every chunk's
  `delta.content`, `delta.reasoning_content` and each tool call's `function.arguments`.
- **The test model** answers with a `usage` only when a scenario asks it to ("reporting 77
  completion tokens"); otherwise none, as llama.cpp's server without the field.

### A server's status (#113)

- **A 5xx** ends the attempt `transient`, source `structural`, the fact `the server failed`; a
  **4xx** other than 429 and the too-long rejection (FS-76) ends it `policy`, source
  `structural`, the fact `the server refused the request`. Either's evidence is the response,
  stored as now, whose status and message the class record references.
- **The test model** answers a scripted status with a JSON body `{"error": {"code", "message"}}`,
  as llama.cpp's server does.

### As built for issues #111 to #113

PRs #115 (tests) and #116 (build), 2026-10-19, where this section left it to the code:

- **Where**: `context.rs` builds the one system message; `cache.rs` puts the marker in its first
  line; `gateway.rs` asks for usage, reads the usage chunk, counts the model's text
  (`Stream::produced`) and maps a status to its fact (`status_fact`); `acceptance.rs` and
  `cascade.rs` build their judges' requests the same way.
- **A node with neither instructions nor skills** sends no system message of its own; where its
  Model's step has a marker, the marker alone is the one system message.
- **The usage field is added where each body is built**, so every fit check counts it.
- **A status outside 4xx and 5xx** still goes to the classifier.
- **An acceptance judge whose request breaks** still abstains, as before (area 5.3).
- **Tests**: the double `tm` reads the marker in either layout, so the closed areas reading it
  (3.1, 6.3, 8.2, 9.1) passed before and after the build.
- **CI**: PR #116's run 1063 on c3eb465, 539 of 539, `cargo test` 252 of 252; the new scenarios
  and rows ten times on drome-ci, 10 of 10. Issues #111 to #113 closed by the merge, 71d2995, whose run 1066
  passed 539 of 539. No crates added.

## drome's API, from area 4.6

What area 4.6's tests need, specified before its test session. Decided by the owner, 2026-10-19
(OPEN.md, OQ-27; issue #110): a built-in channel `inbox`, the base policy's; MCP tools `inbox`
and `answer`; an entry stands while its question is open; `drome inbox --wait` on the CLI.

**Meets** 4.6: FS-419 to FS-425. `GET /v0/build` lists `4.6`.

### The channel

- **`inbox` is a reserved name**: a policy's `notify: inbox` is drome's own channel, never a Tool,
  and a Tool named `inbox` is refused, `reserved-name` (FS-425).
- **The base policy's channel** is `inbox` when drome is started with no `--notify`, and the Tool
  `--notify` names otherwise, as before (area 4.2). Admission records the channel in `admitted`
  as `notify: "inbox"` (FS-419).
- **BS-271 (area 4.2)** sets up an unregistered channel, not an absent one, since an absent one
  is now the inbox (FS-354 corrected, `specs-4.6-v4`, found by the build session).
- **An offer to a person under `inbox`** appends one `notified` record, `{"question", "offer",
  "channel": "inbox", "seq"}`, after its `offered`, in place of a notification call: no intent,
  no settlement, no proxy (FS-420). `seq` is the entry's, one sequence for the whole drome,
  assigned under the write lock as a conversation's is (area 9.1). A restart rebuilds the inbox
  from these records and the questions' states; an offer is never recorded twice.

### Reading it

| Request | Client | What drome does |
|---|---|---|
| `GET /v0/inbox?after=<seq>&wait=<seconds>` | `inbox(after=None, wait=None)` | Answers the caller `{"pending": <bool>, "items": [<entry>...]}`: the entries of open questions the caller may answer (FS-218), with `seq` above `after`, oldest first. With `wait` and no such entry, holds the request until one is recorded or `wait` seconds pass, at most 300 (FS-424) |

- **An entry** is `{"seq", "job", "node", "question", "offer", "offeredAt", "deadline", "where",
  "needed", "why", "options"}`, and from area 4.7 `"failure"` (FS-503, below), `where` being `/v0/jobs/<job>/questions/<question>`. To a caller
  the question's labels do not allow (FS-221), only `{"seq", "job", "node", "question", "offer",
  "offeredAt", "deadline", "where"}` (FS-423), as a notification's arguments are cut (area 4.2).
- **`pending`** is whether the answer holds any item. An entry leaves when its question is
  answered, expires or ends with its job (FS-422); a later offer of the same question is a new
  entry.
- **Answering** is `POST /v0/jobs/<job>/questions/<question>/answer`, unchanged (area 4.2).

### The surfaces

- **The MCP server** gains `inbox`, taking `after` and `wait`, and `answer`, taking `job`,
  `question`, `answer` and `note`; each returns the API's answer as text, as the others do.
- **The CLI** gains `drome inbox [--after <seq>] [--wait <seconds>]`, printing the API's JSON;
  exit status 0 whether or not an entry came, so a background check can loop on it.

### For the test session

- **Area 4.6's drome is started with no `--notify`** (FS-419); the other areas keep theirs, so
  their notifications are calls as before.
- **`person-1` and `person-2`** are the policy's approvers, as in area 4.2. Approvers are a job's
  policy's, not a node's, so a question only `person-1` may answer is one of a second job, `j2`,
  whose policy names `person-1` alone, submitted after the first question's offer so that its
  entry comes second (BS-354). Corrected in `specs-4.6-v2`, found by the test session.
- **A wait is measured on the wall clock**, the deadline on the test clock (area 4.3).

### Who reads an entry when a policy names no approvers

A policy that names no `approvers` would leave its entries to nobody, as the examples' policy
shows. Decided by the owner with OQ-28, 2026-10-19: the base policy's `approvers` are the owner,
specified in area 8.3. Until 8.3 is built, area 4.6's scenarios name their approvers.

### As built in area 4.6

PRs #118 and #119 (tests) and #121 (build), 2026-10-19 and 20, where this section left it to the
code, and two corrections on the way:

- **Corrections.** BS-354 asked for a question only `person-1` may answer inside `j1`, but
  approvers are a job's policy's: `specs-4.6-v2` raises it in a second job (found by the test
  session). FS-354 still refused a job with no channel, which FS-419 now admits: `specs-4.6-v4`
  refuses a channel that names nothing, and BS-271 sets one up (found by the build session; its
  step is #119). The tests branch started at the tag, since `main` held 8.3's specs awaiting
  approval; later areas' specs now wait on a branch while a role works from an earlier tag.
- **Where**: `inbox.rs` reads and waits; `questions.rs` records the entry in place of the call
  (`Channel::Inbox`); `db.rs` holds the entries; `admission.rs` resolves the channel and refuses
  the name; `cli.rs` the MCP tools and the CLI command; `api.rs` the route.
- **The entries' table** is `inbox_entry (seq, job_id, question, offer, at)`, a migration, filled
  from each `notified` record as the log's other projections are; `seq` is assigned in the append,
  under the write lock, the next of the table's.
- **`offer`** is the offer's ordinal among the question's offers, as a notification's call id
  `-n<k>` counts them.
- **Whether an entry stands** is read with it: its question open, its job without an outcome, and
  the question's latest offer; a later offer is a new entry, the earlier one gone.
- **Who reads an entry**: a person the job's policy's `approvers` name, never the scheduling
  agent; a registration question's, the owner alone, as only the owner answers one (FS-326).
- **A wait** watches a counter bumped after each append that records an entry, read before each
  look, and looks once more at its end, so no entry recorded between a look and the wait is
  missed. The client's socket timeout for a wait is `wait` + 30 s.
- **CI**: PR #121's run 1088 on 792efa5, 549 of 564, the 15 others area 8.3's, not yet built;
  `cargo test` 255 of 255; area 4.6 ten times on drome-ci, every scenario 10 of 10. No crates
  added.

## drome's API, from area 8.3

What area 8.3's tests need, specified before its test session. Decided by the owner, 2026-10-19
(OPEN.md, OQ-28; issue #114), every recommendation taken.

**Meets** 8.3: FS-426 to FS-432. `GET /v0/build` lists `8.3`.

### Where a default comes from, in order

**Completed first, then checked.** Admission completes a job with its defaults before it checks
it: the schema (SCHEMA.yaml, which describes a complete declaration and is unchanged), then every
check of admission, on the job as completed, as a node completed by its Role is checked (FS-392).
A field no default supplies is refused then, with the schema's reason naming it. Until area 8.3
is built, drome checks the job as submitted, as before, so a closed area's refusals of a job
missing a field still hold. `support/test_manifests.py` validates each of 8.3's jobs as
completed, as admission will. Corrected 2026-10-19, `specs-8.3-v2`, found by the test session.

For each field a job or node leaves out, the first that gives it:

1. **The job or node itself**, as now.
2. **The declared default of the job's project**: the Policy, Template or Role named `default`
   there; then **of `shared`**. A default is looked up at admission, pinned to its version and
   recorded in `admitted` beside what it supplied: `defaults: {"policy", "template", "role"}`,
   each `<project>/default@<version>` or null (FS-426 to FS-428). A Role `default` applies to
   agent nodes only; a Template `default` supplies only the top-level fields the job leaves out
   (FS-395), never its `nodes`.
3. **drome's own** (FS-429): `questions: {"deadlineSeconds": 3600, "onExpiry": "fail"}` in the
   base policy; an agent node's `instructions: "Do the task you are given."`; a node's `output:
   {"strength": "executable", "checks": ["drome/nonempty"]}`; the job's `accepts: {"checks":
   ["drome/nonempty"]}`; `result`, the job's only node; the base policy's `approvers`,
   `[<owner>]`, where every layer leaves the field absent. Recorded in `admitted` as
   `defaults.drome`, an object of each field drome supplied to its value: `{"questions": {...},
   "approvers": [...], "accepts": {...}, "result": "n1", "nodes": {"n1": {"instructions": ...,
   "output": {...}}}}`, holding only what drome supplied.

A field drome has no value for — `budget`, a node's `model` — is refused as the schema refuses it
on the completed job, naming it. A
default is a declaration like any other: a Template `default` with parameters is used with their
defaults, and refused, naming the parameter, where one has none.

### The built-in Checks

- **The project `drome`** holds them, versioned with drome's binary: `drome/nonempty@1` and
  `drome/json@1`, each `falsePositiveRate: 1`, `validatedCandidates: 1`. `GET
  /v0/objects/Check/drome/nonempty` answers them as any Check. A Project named `drome`, or any
  declaration into it, is refused `reserved-name` (FS-431).
- **They run in drome**, as the schema check does (area 1.4): no unit, no image; the record of
  each names where it ran `drome`, and its detail is one line, `pass` or the reason it failed
  (FS-430). `nonempty`: a byte that is not ASCII whitespace; `json`: the whole output parses as
  one JSON value.
- **The receipt** gains `"checkedOnly": "presence"` (only `drome/nonempty`) or `"parse"` (any
  `drome/json`), beside `notChecked`, when every acceptance check is a built-in and the contract
  has no judge and no person (FS-432); absent otherwise.

### For the test session

- **Projects `pa` and `pb`** are the owner's, as in area 6.1; the Policy, Template and Role
  `default` are declared into `shared` or `pa` as each scenario says, and removed by declaring the
  next scenario's drome afresh.
- **The closed areas' jobs** declare their policy, contract, result and budget, so no default
  changes them; their drome has no `default` objects. Five closed requirements refused a job
  missing what FS-429 now supplies (FS-36's "no answerer", FS-82, FS-225, FS-258, FS-356); they
  are corrected in `specs-8.3-v3` to defer to it, with their scenarios (BS-19's row, BS-48,
  BS-158, BS-183, BS-275's row). Found by the build session. A closed area's policy that leaves
  `approvers` absent now has the owner as answerer: the tests' owner is the user drome runs as,
  and no closed scenario answers as it.

### As built in area 8.3

PRs #120 and #122 (tests) and #124 (build), 2026-10-19 and 20, where this section left it to the
code, and the corrections on the way:

- **Corrections.** `specs-8.3-v2` (found by the test session): a declaration is completed by its
  defaults and then checked against the unchanged schema; drome supplies an agent's instructions;
  `defaults.drome` records values. `specs-8.3-v3` (found by the build session): FS-36's "no
  answerer", FS-82, FS-225, FS-258 and FS-356 defer to FS-429, with their scenarios; and a test
  defect in `steps/defaults.py`, fixed in #122.
- **Where**: `defaults.rs` holds the built-ins, the lookup of a declared `default` and the
  completion; `api::apply_one_with` completes every Job before `apply_made` admits it.
- **The Template `default`** is applied through area 8.2's `templates::make`, never supplying
  `nodes`, its reasons naming it; only `defaults.template` records it.
- **Stored**: the job as completed, `made` recording its digest when it differs from what was
  submitted, as area 8.2 does; the job runs on it and a re-application compares with it. The
  sealed contract is stored, so `GET /v0/artifacts/<accepts>` reads it.
- **A named Role** keeps its own fields; drome supplies instructions or an output contract only
  where neither the node nor its Role declares one.
- **The owner as approvers** is given by `runner::policy` to a layer whose `approvers` is absent;
  `approvers: []` is kept. The base policy's questions are drome's own when drome is started
  without `--question-deadline`.
- **The built-ins** resolve in the project `drome`, keeping it in their name in every record, run
  in `checker::run_check` with no unit, `ranIn: "drome"`; `GET /v0/objects/{kind}/{project}/{name}`
  serves them. `projects::declare_into` refuses the project `drome`, `reserved-name`.
- **The receipt's `checkedOnly`** is read from the contract as it stands, sealed or amended.
- **CI**: PR #124's run 1108 on 5d31114, 565 of 565, `cargo test` 260 of 260, the first build run
  on Pc's runner, drome-ci-2, in 392 s; main's run 1111 on the merge, 451663a; area 8.3
  ten times on drome-ci, every scenario and row 10 of 10. Issue #114 closed by the merge. No
  crates added.

## drome's API, for issues #128 and #129

Two spec defects found by the first example's iteration 2 (test/examples/FINDINGS.md, F6 and
F7), corrected together (code/PLAN.md, "Bugs, spec defects and enhancements"), for the owner's
approval, 2026-10-20. Their scenarios are in closed areas: BS-368 in 1.1, BS-367 and a row of
BS-56 in 1.5, BS-366 in 1.6, BS-369 in 4.2.

**Meets** FS-433, FS-434 and FS-92 as corrected (#128); FS-435 and FS-436 (#129). `GET /v0/build`
lists no new area: the areas are closed, and the corrected scenarios join their gate.

### TLS (#128)

- **The client** is reqwest's `rustls-tls-native-roots`. Decided by the owner, 2026-10-20: rustls
  needs no OpenSSL (its provider `ring` compiles C, as rusqlite's bundled SQLite already does, so
  a host needs nothing new; corrected as built), and the host's certificates let an owner trust a private
  authority by adding it to the host. Not chosen: Mozilla's roots compiled into the binary
  (`webpki-roots`), the same on every host but blind to a private authority; native-tls, which
  links OpenSSL. The owner's rule of 2026-10-03, no dependency until something needs one (area
  5.3), holds: a Model now needs one. Image registries over https stay refused until a registry
  needs one, though the crate is now in the build.
- **Which certificates**: the host's store, read when drome starts; when drome's environment sets
  `SSL_CERT_FILE` or `SSL_CERT_DIR`, those name them instead, as OpenSSL reads them.
- **Not reached as declared** (FS-92): the server's certificate does not chain to a trusted one,
  names another host or has expired, or the handshake fails. The attempt ends `policy`, source
  `structural`, the fact `the endpoint could not be reached as declared`; its evidence is the
  error drome got, stored. A refused connection or a name that does not resolve stays
  `transient`.
- **Not sent** (FS-434): a request with no connection to its server, TLS included, for any
  reason. Its `settlement` records `tokensIn: 0`, `tokensOut: 0`, `costUsd: 0`; its intent keeps
  `tokens`, drome's count of the request.
- **For the test session**: the https test model is the test model behind TLS. The tests make a
  test authority and start the drome under test with `SSL_CERT_FILE` naming it: "a certificate
  drome's host trusts" is one that authority signed for the test model's host name; "does not
  trust" is a self-signed one.

### Cancellation (#129)

- **At the `cancelled` record**, drome ends what the job still runs, as a fuse's cancellation
  does (FS-188): each running attempt's model request is closed and its unit stopped, and an
  `attempt-ended` record, outcome `cancelled`, follows for each; then a `node` record `cancelled`
  for each node not yet ended — admitted, waiting, running or blocked. A call to an `acts` tool
  already invoked is settled as it ends, as FS-12 leaves it; no new one is invoked.
- **Each open question** gets a `closed` record, `{"question", "reason": "cancelled"}`, after the
  nodes'. The status's `open` leaves it out, the inbox drops its entry (FS-422, as built), and
  `answer()` is refused 409 `cancelled`, appending nothing. A resolver running for it is one of
  the attempts ended.
- **The status after** counts the job's nodes as recorded: none `running`, none `blocked`.
- **For the test session**: "`tm` streams its answer one chunk every 10 seconds" holds the
  request open; "saw its stream closed by drome" is the double recording that the client closed
  the connection before `[DONE]`. "Within 5 seconds" is on the wall clock.

### As built for issues #128 and #129

PRs #130 (tests) and #132 (build), 2026-10-20, where this section left it to the code:

- **Crates.** reqwest's `rustls-tls-native-roots` brings into the Linux build `rustls` 0.23,
  `rustls-webpki`, `rustls-pki-types`, `rustls-native-certs`, `hyper-rustls`, `tokio-rustls`,
  `ring`, `untrusted`, `openssl-probe`, `subtle`, `zeroize` and `getrandom` 0.2. `rustls` is also
  named in drome's Cargo.toml (0.23, no default features), at the version the feature pulls in, so
  the gateway recognises its errors by type; it adds no crate. Approved by the owner, 2026-10-20.
- **A TLS failure** is a connection error with a rustls error in its chain, or a server that
  closed the connection mid-handshake. A connect timeout stays `timed out`; a refused connection
  or a name that does not resolve stays "dropped the connection", `transient`. Its evidence is the
  request's settlement, whose output holds the error.
- **"No connection"** is reqwest's `is_connect()`, TLS included. A request drome's own timeout
  abandoned before any answer settles drome's count, since drome cannot tell whether it connected.
- **A stream whole by its protocol is complete**: once its finish and `[DONE]` are read, a
  connection that then ends uncleanly does not cut it off. The https test model closes TLS without
  a close_notify, which rustls reports after the whole stream (found by the build session).
- **The gateway closes an open model request as soon as its attempt ends**, whatever ended it (a
  cancellation, a firstPass fuse, a run-time limit), checking every 100 ms; what arrived is settled
  as an error response. A request made for an attempt already ended runs to its end: the
  acceptance judge's (5.3, BS-184).
- **A cancellation ends, in order** (`cancellation.rs`): the `cancelled` record with an admitted
  node's `cancelled`; each attempt drome holds — running, parked for reserved runners, waiting for
  resources, resolvers and comparisons — ended `cancelled`; an attempt the log started that no
  runner holds, ended in the log; a `node` record for each node not yet ended; then the `closed`
  records, under the routing lock.
- **The `closed` record** is a new kind, and the question table gains a `closed` column by a
  migration. An answer is refused 409 `cancelled` for any open question of a cancelled job, which
  covers the moment between the `cancelled` record and the `closed` ones. A resolver a
  cancellation ends does not move its question on.
- **An ended attempt's unit stays listed until it is removed**, so a clean stop right after a
  cancel removes it too (`tests/hard_kill.rs`). The registry's refusal of https now says drome does
  not yet speak it to a registry.
- **CI**: PR #132's run 1123 on a82b4a2, `cargo test` 268 of 268, every closed area passing (the
  failures only areas 5.9 and 8.4, being built); BS-366 to BS-369 and every row of BS-56 ten times
  on drome-ci-2, 10 of 10. Issues #128 and #129 closed by the merge, 0fa853c.

## drome's API, from area 5.9

What area 5.9's tests need, specified before its test session. Decided by the owner, 2026-10-20
(OPEN.md, OQ-31; issue #126), every recommendation taken.

**Meets** 5.9: FS-437 to FS-439. `GET /v0/build` lists `5.9`.

### The API

| Request | Client | What drome does |
|---|---|---|
| `POST /v0/outside-approvals` | `approve_outside(kind, name, version=None, project=None)` | As in area 6.2, with `version` and `project` now optional: an omitted `version` is the latest version of the object the project can read, an omitted `project` the caller's only project, refused 422 `refused`, reason `project-required`, for a caller of several. Answers the record: `{"kind", "name", "version", "digest", "project", "by", "at"}` |
| `GET /v0/outside-approvals` | `outside_approvals()` | Unchanged: `{"approvals": [record...]}` |

- **The defaults are the API's**, not the surfaces': neither surface holds a rule of its own
  (FS-244), so `approve` sends only what it was given.
- **Refusals stay area 6.2's**: 403 `refused`, `not-the-owner`, for anyone but the owner; 404 for
  a project that does not exist, for `shared`, for an object the project cannot read, and for a
  version that does not exist. Each records nothing.
- **An approval given again** for the same version and project answers the existing record, 200,
  and records nothing new.

### The surfaces

- **The CLI** gains `drome approve <kind> <name> [<version>] [--project <p>]`, `<kind>` being
  `Model` or `Tool`, and `drome approvals`; each prints the API's JSON and exits as the others do
  (area 5.1).
- **The MCP server** gains `approve`, taking `kind`, `name`, and optionally `version` and
  `project`, and `approvals`, taking nothing; each returns the API's answer as text, `isError` on a
  refusal. `approve`'s description says that it records the owner's approval of something from
  outside the trust boundary, and that a session calls it only on the owner's answer: the
  client's permission prompt for the call is the owner's consent (OQ-31, 2a). The server runs as
  the user who starts it, so its calls are that user's, as the CLI's are.

### For the test session

- **`member-1`** is a member of `pa` and not the owner; the owner is the user drome runs as, as
  in area 6.1.
- **"A member of `default` alone"** is a drome with no declared Project, where `default` is
  implicit (area 6.1); "of `default`, `pa` and `pb`" is area 6.1's set-up.
- **The approval record** is read from `outside_approvals()`.

## drome's API, from area 8.4

What area 8.4's tests need, specified before its test session. Decided by the owner, 2026-10-20
(OPEN.md, OQ-32; issue #127). Specified and tested with area 5.9: one tests PR and one build PR
(the owner's decision, 2026-10-20).

**Meets** 8.4: FS-440. `GET /v0/build` lists `8.4`.

- **Where in admission**: the kind is inferred first, before the Role lookup (FS-428) and every
  other default, since a Role applies only to an agent node; then admission completes and checks
  the job as area 8.3 says, the schema included. SCHEMA.yaml keeps `executes` required: it
  describes the node as completed.
- **The record**: `defaults.drome.nodes.<node>.executes`, `"agent"` or `"program"`, beside the
  other values drome supplied (area 8.3), and only for a node that declared none.
- **What follows from the kind** is unchanged: an inferred agent node that declares `resources`
  or `carriesOut` is refused as a declared one is, the schema's reason naming `executes`.

### As built in areas 5.9 and 8.4

PRs #131 and #133 (tests) and #135 (build), 2026-10-20 and 21, where these sections left it to the
code:

- **Corrections.** Two test defects, found by the build session and approved by the owner (#133):
  `is_digest` accepts `sha256:<hex>`, the form area 6.2 records; in BS-375 `a1` reads `p1`'s
  output, so the discharge (FS-262) no longer cancels `p1` before it publishes. No spec changed;
  `specs-5.9-v3` and `specs-8.4-v3` differ from v1 only by fixes-2's "As built".
- **Where the kind is inferred**: `defaults::infer_kinds`, at the top of `api::apply_one_with`, on
  the manifest as submitted, so the Template's schema check, `declare_into` and the Role lookup
  all see it. The stored `declaration` is the job as submitted; the inferred kinds are part of
  what `made` records. `executes: null` counts as declaring none, as a `null` field does elsewhere
  in completion (area 8.3).
- **An approval naming no project, from a caller in no project**: refused 422 `refused`,
  `not-a-member`. **Naming no version, where the project reads none**: 404, as for a version that
  does not exist.
- **Python client**: `approve_outside(kind, name, version=None, project=None)`.
- **CI**: PR #135's run 1135 on a3f7c0e, re-run on drome-ci, 580 of 580, `cargo test` 265 of 265;
  each scenario of both areas ten times on drome-ci-2, 10 of 10; main's run 1138 on the merge,
  7e9d9d9. Its first try, on drome-ci-2, failed nine closed-area scenarios because no unit could
  start: units created and never started had used up the units' user's kernel keys (issue #134).
  Issues #126 and #127 closed by the merge. No crates added.

## drome's API, from area 5.10

What area 5.10's tests need, specified before its test session. Decided by the owner, 2026-10-21
(OPEN.md, OQ-30, amended; issue #125), every recommendation taken.

**Meets** 5.10: FS-441 to FS-448. `GET /v0/build` lists `5.10`.

### The API

| Request | Client | What drome does |
|---|---|---|
| `GET /v0/skills` | `skills()` | Answers every client skill's entry, in the shape of SEP-2640's `skills/list`: `{"skills": [{"uri": "skill://<name>/SKILL.md", "frontmatter": {...}, "resources": [{"uri", "digest": "sha256:<hex>", "size"}]}]}`. Any caller |
| `GET /v0/skills/<name>/<path>` | `skill_file(name, path)` | Answers the file's bytes, `text/markdown` for a `.md`; 404 `unknown-skill` for a name drome does not hold, 404 for a path not in the skill's entry. Any caller |
| `POST /v0/endpoint-models` | `endpoint_models(url, credential=None, project=None)` | Body `{"url", "credential"?, "project"?}`. Sends `GET <url>/models` from drome's host with the gateway's client: its TLS (FS-433) and its `timeoutSeconds` default, 300 s. A `credential` is resolved in `project`, or in the caller's only project, as `approve`'s is (area 5.9), and sent as the gateway sends a Model's, `Authorization: Bearer <value>`. Answers `{"models": [{"id"}], "body": <the server's JSON>}`, the ids from `data[].id`. The owner only |
| `POST /v0/secrets` | `set_secret(name, value, project=None)` | Body `{"name", "value", "project"?}`. Registers the Secret's next version — 1 for a name the project does not hold — as `POST /v0/apply` registers a Secret, with its membership refusals. Answers `{"name", "version", "project"}`, never the value |

- **Refusals.** `POST /v0/endpoint-models`: 403 `refused`, `not-the-owner`, before anything is
  sent; 422 `refused` with `no-credential` for a secret the project does not hold, before
  anything is sent, and with `project-required` as area 5.9's; 502 `refused` with
  `endpoint-unreachable` (no connection, a TLS failure, or the timeout), `endpoint-status`
  (`status` beside it, the server's), or `endpoint-not-a-list` (a body that is not JSON, or has no
  `data` list). An empty `data` list is an answer, `"models": []`. `POST /v0/secrets`: an empty
  value is refused 422 `empty-secret`.
- **Nothing is recorded** by `endpoint-models`: no job makes the request, so no log holds it, and
  the secret's value is in no answer, log or error (FS-57).

### Where the skill lives

- **In the binary**: `code/crates/drome/skills/drome-add-model/SKILL.md`, included at compile
  time. The entry is computed from the included bytes when drome starts, never written by hand.
  The build session writes the text; FS-442 and FS-443 test it, the run of step 5 (code/PLAN.md)
  shows it works, and the owner reviews it in the build PR.
- **What the text does**, from OQ-30: it asks about the model until it can declare one —
  endpoint, the server's id from `endpoint_models`, context window, price, whether it is outside
  — proposing the name model-version-size-host (`qwen35-4b-homelab`, test/examples/models), which
  the owner may change; for a credential, it gives the owner the `drome secret set <name> --stdin`
  line to run on drome's host or over ssh (from area 5.15, a line piping the owner's environment
  variable, and no ssh: "drome's API, from areas 1.9 and 5.15"), and never asks for the value; it applies the Model;
  for an outside Model, it asks the owner, then calls `approve`; last, it offers a minimal hello
  job (model, task, budget, as test/examples/01-hello/minimal.yaml) through `apply`, `status` and
  `result`. It ends with "What this skill uses" (below, "For the test session").

### The surfaces

- **The CLI** gains `drome skill get <name>`, writing a ustar archive to standard output: one
  entry per file, `<name>/<path>`, mode 0644, modification time 0, so the same skill gives the
  same bytes. It reads the entry and each file through the API and checks each file's digest and
  size before writing anything; a mismatch writes nothing and exits 1. It gains `drome
  endpoint-models <url> [--credential <secret>] [--project <p>]` and `drome secret set <name>
  --stdin [--project <p>]`, which reads standard input to its end and removes one trailing `\n` or
  `\r\n`. Each prints the API's JSON and exits as the others do (area 5.1); `skill get` prints a
  refusal on standard error.
- **The MCP server** declares `"resources": {}` beside `tools` in its `initialize` answer, and
  answers `resources/list` with one resource per file of each client skill (`uri`, `name` the
  file's name, `mimeType`, `size`) and `resources/read` with the file's text. It gains the tools
  `skills`, taking nothing and answering `GET /v0/skills`, and `endpoint_models`, taking `url` and
  optionally `credential` and `project`. Its `instructions` say, in a few sentences: drome serves
  skills for sessions that drive it; the tool `skills` lists them with their digests; to install
  one, read each file of its entry and write it under the project's skills folder,
  `.claude/skills/<name>/` for Claude Code; and to replace an installed copy whose SHA-256 differs
  from the entry's. `skills/list`, `skills/get` and the extension's declaration wait for OQ-33.
  It has no tool that sets a Secret.

### For the test session

- **The test model's server** answers `GET /models` with the ids a scenario gives, can answer it
  with a status or a body the scenario sets, and records each request's `Authorization` header;
  it already answers `{"data": [{"id": "tm"}]}` (test/doubles/tm.py).
- **"Reached only from drome's host"**: listening on the host's loopback, as FS-51's test network
  services do.
- **"Nothing the CLI wrote"**: its standard output and standard error.
- **"What this skill uses"** (BS-379) is a level-2 heading of `SKILL.md`, followed by a list,
  one item per line: a tool's name in backticks, or a command in backticks starting `drome `. A
  command "is in the CLI's usage text" when the usage `drome` prints with no arguments names it,
  its words up to the first `<` or `[` (`drome secret set`); the usage gains the new commands.

### As built in area 5.10

PRs #137 (tests) and #140 (build), 2026-10-21, where these sections left it to the code, and the
run that closes the area:

- **Refusals.** A file of a skill drome does not hold: 404 `unknown-skill`; a path its entry does
  not list: 404 `not-found`. An empty Secret value: 422 `refused`, `empty-secret`.
  `endpoint-models`: 502 `refused`, the reason starting `endpoint-unreachable`, `endpoint-status`
  (with `status` beside it) or `endpoint-not-a-list`; a `url` that is not http or https: 400
  `malformed`. The owner check comes before the body is read.
- **The endpoint request** is `GET <url>/models`, a trailing `/` of the URL dropped, `Accept:
  application/json`, through the gateway's client, the whole request bounded by its default,
  300 s. An `id` that is not a string is left out of `models`; `body` is the server's JSON as
  received.
- **`POST /v0/secrets`** resolves the project as `approve` does, takes the next version from what
  the project holds, and registers it through `apply`'s own path, so apply's refusals come back
  as 422 `refused` with its reasons.
- **The CLI's usage** names one command a line, each as `drome <command> …` (BS-379). `drome skill
  get` reads `GET /v0/skills`, then each file; for a name not listed it asks the API for
  `<name>/SKILL.md` and prints the refusal on standard error. `drome secret set` requires
  `--stdin`, takes its operands in any order, and refuses a value that is not UTF-8 as a usage
  error.
- **The MCP server** calls only the tools it lists, so nothing reaches an operation of the CLI
  alone through `tools/call`. Its `instructions` name each skill's `SKILL.md` URI as the API lists
  it at `initialize`; `resources/read` answers `text`; an unknown resource is error -32002. The
  skill's frontmatter holds `name` and `description` alone.
- **SKILL.md, step 7**, corrected in review (4846f22, owner-approved): `status` and `result` take
  the job id `apply` answers, not the manifest's name.
- **CI**: PR #140's run 1161 on b3eb7c8, 598 of 598, `cargo test` 279 of 279; each scenario of the
  area ten times on drome-ci-2, 10 of 10; main's run 1167 on the merge, d1910f9. Issue #125 closed
  by the merge. No crates added.
- **The run** (code/PLAN.md, step 5): a session installed the skill from the MCP server's
  instructions, replaced a copy whose digest differed, and followed it to add Groq's
  `openai/gpt-oss-120b` as `gpt-oss-120b-groq`, approved, whose hello job was accepted; `drome
  skill get`, `drome secret set --stdin` and `endpoint-models` ran over ssh against every server
  the examples use: test/examples/02-add-model/runs/2026-10-21-gpt-oss-120b-groq.md. No findings.

## drome's API, for issue #134

A bug found by the test machines (issue #134), approved by the owner, 2026-10-21: drome's clean
stop removed only the units listed on its attempts, so a Check's unit, or any unit still being
created or removed, outlived it as a shim and a `runc init`, each holding a kernel key of the
units' user, until no unit could start. Its scenario is in closed area 1.4.

**Meets** FS-449. `GET /v0/build` lists no new area.

- **Every unit drome makes is drome's to remove on a stop**: an attempt's, a sandbox's and a
  Check's. drome keeps one register of the units it has created and not yet removed, whatever made
  them; a unit enters it before its container is created and leaves it once its task, container
  and snapshot are gone.
- **A stop by `SIGTERM`** marks drome stopping, so nothing new is created; waits for each creation
  or removal in progress to return; then removes every unit in the register, as "What an earlier
  run left" removes them (the task killed first, even one stuck in a `runc init` that never
  finished, with its shim). Only then does drome exit. A unit whose removal containerd refuses is
  logged with the refusal, and drome exits all the same: the next start's reclaim (OQ-20) finds it
  by its instance's label.

### The seam fixes-3 adds

| Request | Client | What it does |
|---|---|---|
| `POST /v0/seams/hold-unit` | `hold_unit(job, node, check)`, then `hold_unit(job, node, check, release=True)` | Holds the unit that runs `check` on `node`'s next output between the creation of its task and its start, until released or drome stops. `job` is the job's manifest name. **Test build only** |

### For the test session

- **"Stopped by `SIGTERM`"** is the harness's own stop of the drome under test, as at teardown,
  waited for until the process has exited.
- **"No container or task of that drome"**: `ctr -n drome` lists none labelled `drome.instance`
  with the instance's value. **"No shim or `runc init` of a unit of `j1`"**: no
  `containerd-shim-runc-v2` whose `-id` starts with `j1`'s job id, and no `runc init` whose
  parent is such a shim or that the shim left behind, read from `ps` as `tester` can.

### As built for issues #134 and #139

PRs #136 (tests) and #138 (build), 2026-10-21, where this section left it to the code. Issue #139,
a bug against FS-435 found by BS-369 under load, was added to the batch by the owner:

- **The register** is `register.rs` (`Drome.made`): every unit enters it in `runner::create_unit`,
  before its container is created, and leaves it in `runner::remove_unit`, once its task,
  container and snapshot are gone; the unit a start makes to take back an orphaned shim (OQ-20) is
  in it too. "In progress" runs from a unit's entry until its task has started, or its removal has
  begun; a removal, from its first call to containerd until it returns, and is never refused.
- **The stop** (`serve::stop`) waits at most 30 s for creations and removals in progress, then at
  most 30 s for its own removals; past either it logs what is left and exits, for the next start's
  reclaim. **Work a stop cuts off records nothing**: an attempt whose unit is refused is not ended
  (recovery takes it, as before); a Check refused, or whose unit the stop removed, records no
  result; a sandbox refused answers its call nothing.
- **The hold** holds every unit of that Check on that node while armed, keyed by the manifest name,
  and returns when released or when drome stops; a Check's task is now created and started in two
  calls (`create_task_fifos`, `start_created`), the hold between them.
- **A cancellation and an attempt in flight (#139).** The `cancelled` record is appended under
  `d.starting`, the lock attempts are numbered and recorded under, so none is recorded started after
  it; the attempts it ends include those a runner claimed whose unit is yet to start; and once a
  job is cancelled its log refuses, in the write transaction, a claim, a renewal, an `intent`, an
  `attempt-started`, an `emitted` and a `check`, as a stopped job's are (FS-264). An attempt so
  refused ends `cancelled`; a launch, renewal or check the cancellation cut off records nothing.
- **CI**: PR #138's run 1157 on 8eec33d, every closed area passing, `cargo test` 270; BS-368 10 of 10
  and BS-369 20 of 20 under load on drome-ci-2, BS-386 10 of 10; the suite left no `runc init`
  behind (the sweep found 0 after it). Main's run 1159 on the merge, 5cb88a2. Issues #134 and #139
  closed by the merge. No crates added.

## drome's API, from area 1.7

What area 1.7's tests need, specified before its test session. Decided by the owner, 2026-10-20
and 2026-10-21 (OPEN.md, OQ-29; issue #117), every recommendation taken.

**Meets** 1.7: FS-450, FS-451; FS-416 as amended. `GET /v0/build` lists `1.7`. SCHEMA.yaml is
unchanged.

- **The one system message** (FS-416) holds, in order, each part separated from the next by a
  blank line, as now: the cache marker, when the Model's step has one (area 6.3); **the Model
  line** (FS-450); what the request held there before area 1.7 — a step's instructions and each
  skill's text, a summary's `drome: summarise` text, a judge's instructions; and last, in a step
  request of a member's attempt only, **the agora line** (FS-451). A request that held no system
  message, such as a program fuse's judge's, holds one with the marker, if any, and the Model line.
- **The Model line** is `drome: you are <name>, served as <model>`: the Model's `metadata.name`
  and its `spec.model` byte for byte, with no version or project. It is the same in every job and
  every project, so the prefix after the marker is shared wherever the Model's cache step allows.
  Corrected by issue #148: `drome: your drome alias is <name>` ("drome's API, for issues #146,
  #147 and #148").
- **The agora line** is `drome: in the agora you are node <node> of job <job>, attempt
  <attempt>`: the node's name, the job's id and the attempt's id, as a message's `from` names them
  (As built in area 9.1), for example `node n1 of job jbbc04363e626, attempt jbbc04363e626-a1`.
  Summary requests of a member do not carry it. Last, so a member's instructions and skills stay
  a prefix shared across its attempts.
- **Counted as the cache marker is**: inert, no instruction; not one of the node's fixed parts
  (FS-344), so admission does not count it; counted in each request's tokens (FS-66), so the
  budget and pruning see it. A rebuilt request (`rebuild(job, call)`, area 1.3) holds both lines
  as sent. Nothing new is recorded: the name and `model` are read from the Model version the
  request's `intent` names, the ids from the attempt.
- **No switch**: no field of a node, Role, Template or Policy removes either line (OQ-29, 3a).

### For the test session

- **"The cache marker"** is BS-350's, `drome-cache-scope: <scope>`; the test models declare no
  `cache`, so their step is `salt` and the marker is the system message's first line.
- **"After the cache marker and before anything else"**: the system message's second line, the
  marker being its first.
- **"Drome's agora line naming n, the id of j and the id of …"**: the line above, exactly, with
  the ids `job()` gives for that job and attempt. **"A summary request"**: one whose `intent`
  records `purpose: summary`.
- **"Fails as transient after its first request"**: the test model's answer to that attempt's
  second request is a failure FS-92 classes `transient`, so the node is retried.
- **Closed areas**: a step that reads a system message by its lines, expects a summary's system
  message to begin `drome: summarise`, or computes a request's exact token count, now meets the
  Model line, as 6.3's marker was met; the test session adjusts those steps. No closed scenario
  changes.

### As built in area 1.7

PRs #141 (tests) and #142 (build), 2026-10-21, where this section left it to the code:

- **A correction to the specs**, found by the test session and approved by the owner
  (`specs-1.7-v2`): BS-388 forced no summary, since pruning always made room first; each of its six
  responses now holds 2000 tokens of text, which pruning does not remove, within a budget of 8000.
- **"The system message's second line"** above means its second non-blank line: the marker and the
  Model line are parts, separated by a blank line (the test session's reading, confirmed).
- **Where the Model line is added**: by each request's builder, first in the system message, so
  the budget and the inputs' fit count it: a step's fixed parts (`gateway::parts`), a summary's
  body (`context::summary_body`, before `drome: summarise`), a fuse's judge opening
  (`cascade::judge`) and an acceptance judge's (`acceptance::ask_judge`). `request_with` adds it,
  before the cache step, to any request that reaches it without one, and leaves the bytes alone
  when it is there. Helpers in `context.rs`: `model_line`, `agora_line`, `named`, `ending`.
- **Who is a member**, for the agora line: an attempt for which `agora::joined` is not empty, the
  same test that gives `drome_post` and pushes, so a resolver, a Role's attempt and a program never
  carry it; it is added to the step's fixed parts only.
- **Finding**, by the build session: the cache marker is added after the budget fit, so a request
  fitted at its budget on a `salt` or `none` step goes out up to about 13 tokens over it (FS-66),
  against "What each step puts on the wire". A bug of area 6.3, issue #143, to be fixed in a
  fixes-4 batch (owner, 2026-10-21).
- **CI**: PR #142's run 1174 on 1b6202f, every scenario passing, `cargo test` 281 of 281 (on drome-ci-2,
  286 without the seams, 293 with); each scenario of the area ten times on drome-ci-2, 10 of 10; main's run 1177 on the
  merge, 2074689. Issue #117 closed with the area. No crates added.

## drome's API, for issue #143

A bug found by area 1.7's build session (PR #142, issue #143), its fix decided by the owner,
2026-10-21, every recommendation taken: what a Model's cache step adds to a request was added after
the request was fitted to its budget, so a request fitted at its budget went out over it, against
FS-66 and "What each step puts on the wire". Its scenario is in closed area 6.3.

**Meets** FS-66, as corrected. `GET /v0/build` lists no new area.

- **Every fit counts the request as it will be sent**: the body drome built, plus the exact bytes
  its Model's cache step adds to it — for `salt`, the marker line and the blank line after it (or
  a system message of its own, when there is none); for `none`, the same and `"cache_prompt":
  false`; for `namespace`, `"cache_salt": "<scope>"`; for `credential`, nothing. A candidate is
  within the budget when that sum, divided by 3 and rounded up, is at most the budget.
- **Every request**: a step's fit (pruning, FS-70, and the warning, FS-78, which counts the same
  way), a summary's (FS-75) and a judge's, a fuse's and an acceptance judge's; inputs' fit (area
  2.1) as well, since it fits inside the same budget.
- **Nothing else changes**: the step is applied where it is now, as the request is sent; what is
  recorded, rebuilt and compared in compaction is as before.

### For the test session

- **"Its server supporting <supports>"**: the Model's `cache.supports`, as BS-280's rows read it:
  `[namespace]`, `[prefix]`, and `[]`. A test model declares no `cache` elsewhere, so its step is
  `salt`, as before.
- **"Results … counted without what the cache step adds, fill a fitted request to within 3 tokens
  of 8000"**: tool results sized so that, by drome's count before this fix, at least one fitted
  step request is within 3 tokens of 8000 without the step's additions, and so goes out over 8000
  once they are added: the scenario fails on today's drome, on every row, and passes once the fit
  counts them.
- **"At most 8000 tokens as the gateway counts them"**: the bytes `tm` received, divided by 3 and
  rounded up (BS-39's step). **"Carries <applied>"**: BS-280's steps.

### As built for issue #143

PRs #144 (tests) and #145 (build), 2026-10-21, where this section left it to the code:

- **The size as sent** is `cache::sent_len(step, body)`: the step applied to the candidate body
  with a placeholder scope of 16 hex characters, the length of every scope, so a system message
  present or absent and JSON escaping are counted exactly. `context::sent_tokens` divides it by 3,
  rounded up; `Parts` carries the Model's `step`, and every fit counts with it: a step's
  (`Parts::fit`), the warning's stated size (`Parts::warned`), a summary's (`summary_body`),
  inputs given whole, and a fuse's and an acceptance judge's.
- **The warning** states the size as sent, the count that "already warned" already read from the
  stored request (FS-78).
- **Unchanged**: the step is applied where it was, in `request_with`; FS-344's count of a node's
  fixed parts leaves the marker out, as "What each step puts on the wire" says.
- **The test** (PR #144) holds the second of two tool calls, measures the requests `tm` has
  received, and sizes that result so the third request is 23,997 bytes, 7,999 tokens, before its
  step: on the old build it went out at 8,010, 8,012 and 8,019 tokens (namespace, salt, none).
- **CI**: PR #145's run 1184 on 7e8e370, 392 of 392 scenarios, the gate holding; `cargo test` 289
  of 289 without the seams, 296 with; area 6.3 ten times on drome-ci-2, 10 of 10, each of BS-392's
  rows included; main's run 1187 on the merge, 9945dd2. Issue #143 closed by the merge. No crates
  added. main's run 1182 on the tests' merge was lost by the runner, which finished it and never
  reported it (cancelled in the web UI).

## drome's API, for issues #146, #147 and #148

Two spec defects and a bug found by the examples on 2026-10-22 (test/examples/FINDINGS.md, F8
and F9; test/examples/01-hello/runs/2026-10-22-alias.md), corrected together as fixes-5 with area
1.8, for the owner's approval, 2026-10-22. Their scenarios are in closed areas: BS-387 to BS-389
in 1.7, BS-393 in 4.2, BS-394 in 5.4.

**Meets** FS-450 as corrected (#148), FS-436 as corrected (#146), FS-265 as clarified (#147).
`GET /v0/build` lists no new area for them.

### The alias line (#148)

- **The Model line** is `drome: your drome alias is <name>`, the Model's `metadata.name` byte for
  byte. Nothing else in area 1.7 changes: its place, which requests carry it, how it is counted,
  and the agora line.

### A job's end closes its questions (#146)

- **When a job is recorded `abandoned`, `failed` or discharged**, once what still runs has been
  stopped with it, each open question gets a `closed` record, `{"question", "reason"}`, its reason
  the job's outcome: `abandoned`, `failed` or `discharged`. A cancellation's stays `cancelled`
  (#129). The status's `open` leaves it out, the inbox drops its entry, and `answer()` is refused
  409 with the same code, appending nothing; from the job's outcome on, as for a cancellation, so
  the moment before the `closed` records is covered.
- **A resolver running for it** is one of the attempts stopped with the job, and does not move
  its question on.

### A request open when its job stops (#147)

- **Every stop closes an open model request the same way a cancellation does** (As built for
  #128 and #129): a job `abandoned` at its deadline or budget, `failed`, or discharged, and a node
  cancelled with it. The gateway closes the stream, records what arrived as an error `response`,
  its `catalogue` entry, and a `settlement` with its tokens, and removes the call's wire file.
- **What the run showed**: the job's stop ended the attempt and closed the stream, but its
  request kept only its `intent`; the call's wire file, which the gateway removes once the
  settlement is appended, was left in drome's state, so the gateway never reached it. The build
  session finds why (most likely the request's handler dropped when its unit stopped) and makes
  the close and its records not depend on the unit.

### For the test session

- **"The result of j1 is x3"**: `j1`'s declared `result`, in 4.2's background job, so that `n1`'s
  question is off the result's path.
- **"The deadline of j1 passes on the test clock"**: `j1` declares a deadline, and the test clock
  is moved past it. **"x3 publishes a result that passes the acceptance contract of j1"**: `j1`'s
  acceptance contract is a check that passes, and `x3` publishes.
- **"Refused <outcome>"**: `answer()`'s 409, its code the word in quotes.
- **"j1 declares a deadline of 60 seconds"**: `budget.deadlineSeconds` 60, on the test clock.
- **"The open request of n1 is recorded as an error response holding what tm sent, and
  settled"**: the request's call has a `response` with `error: true`, whose content holds the
  chunks `tm` streamed before the close, and a `settlement`; `detail()` answers it.
- **Closed areas**: steps that read the Model line by its old text (1.7) take the new one; no
  closed scenario but BS-387 to BS-389 changes.

### As built for issues #146, #147 and #148

PRs #150 (tests) and #151 (build), 2026-10-22, built with area 1.8, where this section left it to
the code:

- **#148**: `context::model_line(name)` writes `drome: your drome alias is <name>`. The test model
  recognises the old line and the new one, so it tells a summary request on either build.
- **#146**: the stopper closes the questions. `db.jobs_to_stop` also lists a job ended
  `abandoned`, `failed` or discharged with a question open; `stopper::stop_running` cancels what
  still runs, then ends the job's resolvers and closes its questions
  (`cancellation::{ended_as, stop_resolvers, close_questions}`, shared with a cancellation's
  path). `answer()` is refused 409 with the job's outcome from that outcome on (`api::job_ended`),
  before the `closed` records too; a question of an ended job goes no further along its route.
  A job abandoned at its budget, at its deadline, or failed, now closes a blocked node's question,
  which before stayed open.
- **#147, the cause**: a model request ran inside the unit API's handler. A job stopped at its
  deadline stops the attempt's unit; the loop's connection closed, and the handler was dropped
  with the request's close and records (BS-394 failed 3 of 3 on main's code, drome's log silent
  after the stop). `gateway::request_with` now runs each request on a task of its own
  (`request_on`), so its close, `response`, `catalogue`, `settlement` and wire-file removal do
  not depend on the unit. Any stop that ended the unit first was exposed; a cancellation's
  scenario (BS-368) likely passed because the gateway saw the attempt end before the connection
  closed (the build session's reading, not confirmed).
- **Tests**: BS-393's three endings use a 60 s deadline (shorter than the question's), a node on
  its own test model answering 404 (`policy`), and 4.2's held acceptance decision released.
- **CI**: see "As built in area 1.8". Issues #146, #147 and #148 closed with the build.

## drome's API, from area 1.8

What area 1.8's tests need, specified before its test session. Decided by the owner, 2026-10-22
(OPEN.md, OQ-34; issue #149), recommendations 1, 2 and 4 taken, and 3 not.

**Meets** 1.8: FS-452 to FS-455; FS-92 as amended. `GET /v0/build` lists `1.8`. SCHEMA.yaml: a
node's `budget` gains `maxTokens`, an integer of at least 1, and declares at least one of its
fields; `costCapUsd` is no longer required of it. A Role's `budget` is the node's, so a Role may
declare it too.

- **On the wire**: each step request of a node whose `budget` declares `maxTokens` carries
  `"max_tokens": <n>` in its body, or `"max_completion_tokens": <n>` where its Model declares
  that `responseLimit` (FS-945, issue #350); it is part of the request as sent, counted in its size (FS-66)
  and held by its rebuild (area 1.3). No other request carries a limit drome set: summaries, a
  fuse's or an acceptance judge's, a resolver's, a comparison's, and every request of a node that
  declares none. `max_tokens` because homelab's llama-server and the desktop's Ollama honour it,
  and Ollama ignores `max_completion_tokens` (tried 2026-10-22); Groq accepts it.
- **Cut at a limit** (FS-454): a response whose stream ends with `finish_reason` `length`, whether
  the node's limit or the server's own, is recorded as received, whole by its protocol, and the
  attempt ends `capability`, source `structural`, the fact `the response ended at a length limit`,
  its evidence the request's settlement. Tool calls in it are not made, as in a cut-off response
  (FS-19), since the model did not finish choosing them. A row of FS-92's table.
- **Admission** (FS-455): a node, or the Role it takes its budget from, whose `maxTokens` is
  greater than its Model's `contextWindow` is rejected, the reason naming the node, its
  `maxTokens` and the window. A node without a fixed Model (escalation, FS-100) is checked
  against each Model it may run on.
- **Nothing is recorded new**: the limit is read from the node's declaration, as its context
  budget is.

### For the test session

- **"Declares a maximum of n tokens per response"**: the node's `budget.maxTokens` n.
- **"The test model tm has a context window of n tokens"**: `tm`'s `contextWindow`, as in area 1.3.
- **"Carries the response limit max_tokens of n"**: the body's `max_tokens` equals n. **"Carries a
  response limit"**: the body holds any of `max_tokens`, `max_completion_tokens` or `n_predict`.
  **"A summary request"**: one whose `intent` records `purpose: summary`, as in 1.7.
- **"tm answers with n tokens of text and the finish reason length"**: one response of n tokens
  of text whose last chunk's `finish_reason` is `length`, then `[DONE]`.
- **"The response tm sent is recorded, with the finish reason length"**: the call's `response` is
  not an error, and its recorded output's `finishReason` is `length`.
- **"A job whose node on tm declares …"**: the one-node job of 1.8's scenarios, its node a
  derivation on `tm`.

## drome's API, from area 9.2

What area 9.2's tests need, specified before its test session. Decided by the owner, 2026-10-22
(OPEN.md, OQ-35; issue #152), every recommendation taken, the agora line in the owner's wording.

**Meets** 9.2: FS-456 to FS-461; FS-403, FS-404 and FS-408 as amended, and FS-451 as corrected
(area 1.7). `GET /v0/build` lists `9.2`. SCHEMA.yaml: a Policy's `agora.waitSeconds`. Closed
scenarios that change: BS-336 and BS-342 (9.1), BS-390 and BS-391 (1.7).

### The tag

- **A tag** is the alias of a Model, its `metadata.name` (the alias line's, FS-450), and the node's
  name after a space when the alias alone would be ambiguous: `tm`, or `tm n1`.
- **A post's tag** is computed when it is pushed: the alias of the Model version the posting
  attempt ran on (its `attempt-started` record); with the node added when another node of the
  poster's job joins the conversation on a Model of the same alias, or another node has posted to
  the conversation from an attempt on such a Model (FS-457).
- **A member's tag** in the agora line: the alias of the Model the node declares (or takes from
  its Role), with the node added when another member of the job joining the same conversation
  declares a Model of the same alias.

### The push

- **One `user` message**, where 9.1 put it: for each conversation the node joined, in its `agora`
  order, that has messages for the request, the line `drome: agora <conversation>`; then, if
  messages were left out (FS-404), `drome: earlier messages left out: <n>; drome_read <digest>
  gives them`; then each message, oldest first by `seq`, as `[<tag>] <text>`, a text of several
  lines kept as it is. Conversations are separated by a blank line. 9.1's `drome: agora: ` and
  its JSON are gone from the request; the message artifacts stay as they are, `from` and all.
- **The `earlier` artifact** is the left-out messages in the same lines, as text; `drome_read`
  gives it, so a model reads them signed.
- **Recorded**: `pushed` gains `tags`, the tag of each message carried, in order, so a rebuild is
  byte for byte the request sent (FS-410); `messages` and `earlier` as in 9.1.

### The agora line

- **Last in the system message**, after the skills, one line per conversation joined, in `agora`
  order: `drome: in the agora <conversation> the other members are <tags>` — `[a]`, `[a] and
  [b]`, `[a], [b] and [c]` — the other nodes of the job that join it, in the job's node order;
  `not yet known` when there are none. It is the same for every attempt of the node.

### `drome_wait`

- **Shown** as `drome_post` is (FS-402, FS-459): every step request of a member's attempt carries
  its definition; no other request does. Definition: name `drome_wait`, description "Wait for
  the next post to a conversation you joined: it returns as soon as one comes, or after the
  seconds, with how many came; they come in your next request.", one argument `seconds`, an
  integer of at least 1.
- **A call** returns at once when a message not yet pushed to the attempt, and not its own, is in a
  conversation it joined; otherwise as soon as one is posted, or when `min(seconds,
  agora.waitSeconds)` pass, 60 when the policy declares none. Result `{"posts": <n>}`. A call
  without a valid `seconds` is answered `{"error": {"code": "bad-arguments"}}`, the attempt going
  on.
- **Recorded** as a post's call is (As built in area 9.1): no intent or settlement, a `closing`
  with outcome `waited` and reason `{"posts": <n>}`.
- **Policy layers**: `agora.waitSeconds` may be lowered by a project's policy or a job's, never
  raised (FS-300).
- **The loop detector** (FS-110) neither counts a `drome_wait` call nor lets it break a run of
  other identical calls. **The lease** is renewed while the unit waits, as at any time the unit is
  alive (FS-119). A wait ends with its attempt: a deadline, a cancellation or a budget stop closes
  it as any open call.

### For the test session

- **"Holds n1 on tm and n3 on m1"**: the nodes' declared Models; every other member is on `tm`,
  as in 9.1.
- **"Signed `[t]`"**: a line of the push that begins `[t] ` and holds the marker. **"Holds the line
  drome: agora c1, followed by …"**: that line, and the message's line after it.
- **"Holds neither the id of j1 nor the id of the attempt of n1"**: neither string is in the
  push, the `user` message holding the `drome: agora` lines, as the test model received it. Not
  the whole request: its own `user` field is the member's attempt id, which holds its job's id.
  Corrected by the owner, 2026-10-24, from the test session's question (PR #153).
- **"The pushed records of … name the message … as from"**: the message artifact a `pushed`
  record lists, whose `from` is that job, node and attempt.
- **"Calls drome_wait with n seconds"**: the test model's scripted call. **"The wait returns
  {json} within / after n seconds"**: the tool message of the next request holds that result, and
  the time between the response carrying the call and that request, as the test model saw them,
  is as stated. **"Posts … 2 seconds after the wait began"**: `n1`'s attempt is held before the
  request whose response posts (`hold_request`), and released 2 seconds after `n3`'s call
  reached drome.
- **"Declares a wait limit of n seconds" / "no wait limit"**: the job's policy's
  `agora.waitSeconds`, or none.
- **"Was never recorded stalled"**: no `attempt-ended` record of the attempt with outcome
  `stalled`.
- **"Drome's line saying n earlier message was left out, with its reference"**: the line above,
  with that count and a digest; **"drome_read of that reference gives marker B1, signed"**: the
  member's scripted `drome_read` of it, whose result holds `[tm] ` and B1.
- **Closed areas**: 9.1's steps that read a push's JSON read its lines; BS-337's "says one earlier
  message was left out" reads the new line; 1.7's steps for the agora line take the new one.

### As built in area 9.2

PRs #153 (tests) and #154 (build), 2026-10-24, where this section left it to the code:

- **Where**: `agora.rs`. `agora::Tagger` works out the tags of one request, reading each job's
  admitted nodes, each posting attempt's `attempt-started` model and each conversation's posters
  once.
- **A post's tag**: the alias is the name in the posting attempt's `attempt-started` `model`, or its
  node's declared Model when the record names none. The node is added when another node of the
  poster's job joins the conversation on a Model of that alias, by its admitted Model, or another
  `(job, node)` has posted to the conversation from an attempt on that alias, counting every
  message in the conversation's log at the push. **A member's tag** in the agora line: its admitted
  Model's alias, with the node when another member of the job joining the same conversation has the
  same alias.
- **What was left out**: one text artifact per conversation, the left-out messages' signed lines
  joined by newlines, labelled with that conversation's labels (9.1 had one JSON artifact
  labelled with their join); `drome_read` gives it as text. **The `pushed` record** gains `tags`,
  `left` (the digests left out, which count as pushed) and, only when more than one conversation
  left messages out, `earlierBy` (conversation → reference); `earlier` stays the first one's. A
  rebuild uses the recorded tags; a `pushed` record of 9.1 is still read. **An erased message** in
  a push is `[<tag>] drome: this message was erased`.
- **The wait**: `Drome.posts`, a `tokio::sync::Notify` woken by every post; a wait arms it before
  looking, so a post between the look and the wait wakes it, and also looks every 250 ms, ending
  when its attempt ends or its job is cancelled. Its seconds are measured on drome's durable clock
  (`db::clock()`, the one deadlines use), not a monotonic timer: see the finding. A wait made is a
  `closing`, outcome `waited`, reason `{"posts":n}`; a refused one is closed `refused`,
  `bad-arguments`. **The loop detector** counts only settled calls, and `drome_wait` is answered
  before it, so a wait neither counts nor breaks a run. **The lease** is renewed on its own task
  while a unit waits.
- **The limit**: the attempt's policy's `agora.waitSeconds` (60 when none), never above the owner's
  policy's, and lowered by the project's. A Project's policy raising it above the owner's is refused
  at registration (`projects::tighten_reasons`); a job's own policy above the ceiling is capped, not
  refused.
- **Finding, drome-ci-2's clock**: its monotonic clock runs about 1.9% fast against its system
  clock (0.56 s every 30 s, likely WSL2's time sync stepping the wall clock). The first build timed
  the wait with a tokio timer, and CI run 1204 failed BS-402's 60-second row at 58.96 s. A test that
  compares a timer of drome's with the wall clock over tens of seconds may meet the same there
  (OPEN.md, OQ-17).
- **CI**: PR #154's run 1206 on 3683948, 622 of 622 scenarios, the gate holding; `cargo test` 295
  of 295 without the seams, 302 with; each scenario of 9.2, each row of BS-402, ten times on
  drome-ci-2, 10 of 10; main's run 1209 on the merge, afb5315. No crates added. Issue #152 closed
  by the merge.

### As built in area 1.8

PRs #150 (tests) and #151 (build), 2026-10-22, where this section left it to the code:

- **Where the limit goes**: `context::Parts` carries the node's `budget.maxTokens`, and
  `Parts::body` writes `max_tokens` into every step body, so every fit, the warning's stated size
  and compaction's comparison count it. `gateway::max_tokens` leaves it off summaries, a fuse's
  and an acceptance judge's requests, a resolver's (`Attempt.resolves`) and a comparison's
  (`Attempt.role`); a resolver's declaration keeps the node's `budget`.
- **Cut at a length**: a new `Broken` fact, `gateway::AT_LENGTH`, read by `gateway::broken` as
  the others are, so it applies to any model request: a judge's request cut at its length ends
  its fuse's attempt `capability`, and an acceptance judge abstains, as for any broken judge
  request. A settled response cut at its length is not handed back on a new unit's first ask,
  so its calls are never made.
- **Admission**: a `maxTokens` greater than the `contextWindow` of any Model the node may run on
  — its own, its escalation pool's and its attempt models' — is refused, one reason per Model,
  naming the node, its `maxTokens`, the window and the Model, at the path
  `/spec/nodes/<i>/budget/maxTokens`.
- **Client**: `drome.manifests` regenerated from SCHEMA.yaml (`NodeBudget.max_tokens`).
- **CI**: PR #151's run 1194 on 9908125, 614 of 614 scenarios, the gate holding; `cargo test`
  293 of 293 without the seams, 300 with; each scenario of area 1.8 and fixes-5 ten times on
  drome-ci-2, 10 of 10; main's run 1197 on the merge, 02c8b18. No crates added. Issue #149 closed
  with the area.

## drome's API, from area 9.3

What area 9.3's tests need, specified before its test session. Decided by the owner, 2026-10-25
(OPEN.md, OQ-36; issue #155), every recommendation taken: the owner and their session join a
conversation only when the owner decides, post while joined, signed `[owner]` and `[session]`; the
CLI and the MCP server reach conversations; the CLI gains `answer`.

**Meets** 9.3: FS-462 to FS-472; FS-413 and FS-451 as amended. `GET /v0/build` lists `9.3`.
SCHEMA.yaml is unchanged. No closed scenario changes: a model's message is read as in 9.1, and the
agora line is as in 9.2 while no one is joined.

### The owner, the session, and the surface

- **The owner** is the member drome is started with as `--owner` (area 5.1). **The session** is
  the owner calling through drome's MCP server. A join, a leave and a post are each the owner's
  or the session's, and only the owner's credentials make either (FS-464): anyone else is refused
  403 `owner-only`, and records nothing.
- **The surface** is what the client says it is: the CLI sends the header `Drome-Surface: cli` with
  every request, the MCP server `Drome-Surface: mcp`; a request without it is `api`, as the Python
  client's are. A caller's identity stays its peer credentials (The CLI and the MCP server): the
  CLI and the MCP server run as the same Unix user, so the mark tells apart what the owner's own
  programs say they are, not who they are. It keeps a session from joining, or posting as the
  owner, by mistake; a session that can run the owner's CLI could still let itself in, and the
  rule that it does not is in its instructions, as the owner's other rules for a session are.

### Joining and leaving

| Request | Client | What drome does |
|---|---|---|
| `POST /v0/conversations/<name>/join` `{"session": <bool>}` | `join(name, session=False)` | Joins the owner, or the session when `session` is true (FS-462, FS-463). 200 `{"conversation", "joined": [...], "changed": <bool>}`, `joined` as `conversation()` gives it. Refused, recording nothing: 403 `owner-only`; 403 `session-cannot-join` for any join marked `mcp`, the session's or the owner's; 404 for a Conversation not in the caller's project |
| `POST /v0/conversations/<name>/leave` `{"session": <bool>}` | `leave(name, session=False)` | Ends the owner's join, or the session's. A leave marked `mcp` is always the session's, whatever `session` says. 200 as for a join; 403 `owner-only`; 404 as above |

- **Recorded** in the conversation's log (9.1, "A message"), beside its messages: `joined` and
  `left`, each with `as` (`owner` or `session`), `by` (the owner's member name), `surface` and
  `at`. A join of one already joined, or a leave of one not joined, answers `"changed": false`
  and records nothing (FS-462). A join lasts until its leave, whatever jobs start and end.
- **`GET /v0/conversations/<name>`** gains `joined`, `[{"as", "since"}]`, the owner before the
  session, and `joins`, every `joined` and `left` entry oldest first, each `{"as", "action",
  "surface", "at"}`, `action` being `join` or `leave`.

### Posting

| Request | Client | What drome does |
|---|---|---|
| `POST /v0/conversations/<name>/messages` `{"text"}` | `post(name, text)` | Posts as the session when marked `mcp`, as the owner otherwise (FS-466). 201 `{"seq"}`. Refused, storing nothing: 403 `owner-only`; 409 `{"error": "not-joined", "as": <owner or session>}` (FS-465); 413 `{"error": "message-too-long", "bytes", "limit"}`, the limit the spill limit of the project's policy as layered on the owner's (FS-470); 400 `bad-text` for a `text` that is not a non-empty string; 404 as above |

- **The message** is stored as a member's is (9.1, "A message"), labelled with the conversation's
  labels, its `from` `{"as": <owner or session>, "by": <member>, "surface": <cli, api or mcp>}`
  in place of a job, node and attempt; its log entry holds `as` and `by`, and `job`, `node` and
  `attempt` null. No job log holds it. drome checks nothing of its text but its length (FS-470).
- **`messages()`** gives such a message's `from` as stored (FS-413).

### The push and the agora line

- **The tag** of a post of the owner is `owner`, of the session `session`. A member's tag that
  would be `owner` or `session` (9.2, "The tag") always has its node added (FS-467).
- **The push** carries such posts as any (9.2, "The push"), to every running member of the
  conversation in any job of its project; they are the posts of no attempt, so no member's own.
  A post wakes every `drome_wait` as a member's does (FS-469).
- **The agora line** (FS-451, FS-468) is worked out for each step request from the joins in force
  when it is built: after the other members' tags, `[owner]` if the owner is joined, then
  `[session]` if the session is. drome records, with each step request of a member, the people
  its line named for each conversation, only when any; a rebuild uses them, so it stays byte for
  byte the request sent (FS-410). A join during an attempt changes its system message from the
  next request on; the cached prefix pays for it once.
- **Erasure** reaches the owner's and the session's posts as any message (FS-411).

### Reading and following

| Request | Client | What drome does |
|---|---|---|
| `GET /v0/conversations/<name>/messages?after=<seq>&wait=<seconds>` | `messages(name, after=0, wait=None)` | As in 9.1 (FS-413), and with `wait` and no message above `after`, holds the request until one is posted or `wait` seconds pass, at most 300, as `GET /v0/inbox` does (FS-471) |

### The CLI and the MCP server

- **The CLI** gains, each a line of its usage text:
  - `drome join <conversation> [--session]` and `drome leave <conversation> [--session]`;
  - `drome post <conversation> <text>`, the text one argument;
  - `drome messages <conversation> [--after <seq>] [--wait <seconds>]`;
  - `drome answer <job> <question> <answer> [--note <text>]`, the existing
    `POST /v0/jobs/<job>/questions/<question>/answer` (area 4.2, FS-472).
  Each prints the API's answer and exits as every command does: 0 on success, 1 when drome
  refused.
- **The MCP server** gains the tools `leave` (`conversation`), `post` (`conversation`, `text`) and
  `messages` (`conversation`, `after`, `wait`), by the CLI's names, and never `join` (FS-463).
  `answer` is unchanged.

### For the test session

- **"Through the API", "through the CLI", "through the MCP server"** are area 5.9's; the MCP
  server is `drome mcp` started by `owner`, and **"the session"** is a call through it. **"As the
  MCP server would"** is an API request carrying `Drome-Surface: mcp`.
- **"Lets the session into"**: a join with `session` true. **"Lists … as joined" / "lists no one
  as joined"**: the `joined` of `GET /v0/conversations/c1`. **"The joins of c1 record …"**: its
  `joins`, compared as a whole where the step says "nothing else".
- **"Posts a message … through …"**: `post` on that surface; **"is refused …"**: the error code in
  the answer, or in the MCP result's text with `isError` true. **"c1 holds no message"**: its
  `messages()` empty.
- **"Posted by "owner" through the CLI" / "by the session through the MCP server"**: the
  message's `from`, `as` and `surface`.
- **"The test model "owner""**: a test model registered under that name, served as `tm` is.
- **"The policy of the project "default" spills …"**: `default`'s Project policy's spill limit,
  as 9.1's job policy declares one.
- **"A reader waits for the messages of c1 after … through …"**: `drome messages c1 --after <seq>
  --wait <n>`, or the MCP tool `messages`; the time is measured by the test from the post to
  the answer, as BS-357's.
- **"The CLI exits n, printing the refusal …"**: the process's exit status and the error code in
  its standard output. **"Recorded as given by "owner", with the note"**: the `answer` record's
  person and note (FS-218).
- **"The system message of the first / second step request … ends with the line …"**: area
  1.7's step, for one request.
- **"Blocks with a question that is offered to "owner""**: area 4.6's step, the job's policy
  naming `owner` as approver.

### As built in area 9.3

PRs #156 and #157 (tests) and #158 (build), 2026-10-25, where this section left it to the code:

- **Where a person's post is stored**: a migration remakes `conversation_message` with `job_id`,
  `node` and `attempt` nullable and adds `poster` (`owner` or `session`), `by_member` and
  `surface`, copying the rows as they are; the table stays insert-only. A stored message's `from`
  is `{"as", "by", "surface"}` (`Db::post_as`); no job log holds it.
- **Joins**: an insert-only table `conversation_join` (project, conversation, n, who, action,
  by_member, surface, at), numbered per conversation under the write lock. A join stands until a
  later leave of the same `who` (`db::joined_by`); a join of one joined, or a leave of one not,
  records nothing (`Db::join_change`).
- **The surface**: `Drome-Surface` read as `cli` or `mcp`, anything else `api`. The CLI marks every
  request, `drome status --follow` included; the MCP server marks `mcp`. The MCP tool `leave` takes
  only `conversation`, and any leave marked `mcp` is the session's.
- **Order of refusals**: `owner-only`, then 404 for a conversation outside the caller's projects;
  a join marked `mcp`, `session-cannot-join`; a post, `bad-text`, then `not-joined` (409, with
  `as`), then `message-too-long` (413, with `bytes` and `limit`).
- **A person's post limit** (`agora::people_limit`): the spill limit of the project's policy or
  the owner's, the lower when both declare one, none when neither does.
- **Tags**: a person's post is signed by its `as`; a member's alias that is `owner` or `session`
  takes its node, in posts and the agora line. People's posts never count as a `(job, node)`
  poster for 9.2's tag rule.
- **The agora line** is built from the joins as they stand when the step request is assembled,
  after the seam's hold; the people it named are recorded on the request's `intent` as `people`
  (conversation → `["owner", "session"]`), only when any. A rebuild (FS-62) serves the request's
  stored bytes, so a later join does not change it.
- **The held read** (`agora::listed_wait`) wakes on `Drome.posts`, the Notify every post wakes,
  looks again at least every 250 ms, and measures its seconds on drome's durable clock, as 9.2's
  wait does; at most 300 s.
- **The CLI's `answer`** takes `<job> <question> <answer> [--note <text>]`, the note anywhere among
  the operands. A second answer to a question whose answer started the next attempt is refused
  `not-current` ("The fence"); specs-9.3-v1 named `answered`, corrected as specs-9.3-v2 (PR #157),
  found by the implementing session.
- **The MCP tool `leave`'s description** names the command that lets the session in (`drome join
  <conversation> --session`); the session is bound not to run it by its instructions, not by
  drome (The owner, the session, and the surface). Wording only, to drop when next touched.
- **CI**: PR #158's run 1221 on bb89cb8, 639 of 639 scenarios, the gate holding; `cargo test` 298
  of 298 without the seams, 305 with (three new: two in db.rs, one in cli.rs); each scenario and
  row of 9.3 ten times on drome-ci-2, 10 of 10; main's run 1224 on the merge, 4236207. In the
  implementing session's own whole suite, alone, BS-357 row 2 (area 4.6) failed once and passed 10
  of 10 alone after (OPEN.md, OQ-17). No crates added. Issue #155 closed by the merge.

## drome's API, from area 9.4

What area 9.4's tests need, specified before its test session. Decided by the owner, 2026-10-25
(OPEN.md, OQ-36 reopened; issue #155), every recommendation taken: the MCP server joins, leaves
and posts as the owner or the session, on the owner's word in chat, so that the owner and the
session both talk in a conversation from the session, with no shell on drome's host.

**Meets** 9.4: FS-473 to FS-475; FS-463 and FS-466 as amended. `GET /v0/build` lists `9.4`.
SCHEMA.yaml is unchanged. BS-406 changes, and moves from area 9.3 to 9.4 (BEHAVIOUR-SPECS.md),
so no scenario of a closed area changes: 9.3's others call the MCP tools with `as` left out,
which acts as in 9.3.

### What changes from 9.3

Area 9.3's "The owner, the session, and the surface" said the mark `Drome-Surface: mcp` kept the
session from joining, or posting as the owner, by mistake. From 9.4 the mark no longer decides
who acts: the request says it, and the mark is only recorded.

| Request | What changes |
|---|---|
| `POST /v0/conversations/<name>/join` `{"session": <bool>}` | A join marked `mcp` is made as any other: the owner's when `session` is false or absent, the session's when true, recorded with surface `mcp`. `session-cannot-join` is no longer answered |
| `POST /v0/conversations/<name>/leave` `{"session": <bool>}` | A leave marked `mcp` follows `session` as any other leave does; 9.3 made it always the session's |
| `POST /v0/conversations/<name>/messages` `{"text", "as"}` | `as`, `owner` or `session`, optional: absent, the session's when marked `mcp` and the owner's otherwise, as in 9.3. Any other value 400 `{"error": "bad-as"}`, storing nothing, checked after `bad-text` and before `not-joined`. A post as `owner` marked `mcp` is stored with `from` `{"as": "owner", "by", "surface": "mcp"}` and signed `[owner]` |

`owner-only`, `not-joined` (with `as`), `message-too-long` and 404 are unchanged, as are the
records `joined` and `left` and the read of a conversation.

### The MCP tools

| Tool | Arguments | Calls |
|---|---|---|
| `join` | `conversation`, `as` | `POST …/join` with `session` true for `as` `session` or absent, false for `owner` |
| `leave` | `conversation`, `as` | `POST …/leave`, `session` as for `join` |
| `post` | `conversation`, `text`, `as` | `POST …/messages` with `as` `session` when absent |

- **`as`** is a string, `owner` or `session`. Any other value is refused by the MCP server itself,
  the tool's result holding `bad-as` with `isError` true, and nothing is sent to drome (FS-473,
  FS-474).
- **The descriptions** of `join`, `leave` and `post` each hold the sentence `Use as owner only when
  the owner has said so in chat.`, and that of `post` also `With as owner, post only the owner's
  own words, unchanged.` (FS-475). Each may say more. The sentence 9.3 added to `leave`, naming
  `drome join <conversation> --session`, goes ("As built in area 9.3").
- `messages` and the CLI are unchanged.

### For the test session

- **"Through the MCP server as the owner"**: the tool's call with `as` `owner`; **"as "nobody""**:
  with `as` `nobody`; with neither, `as` left out. **"The session joins / leaves … through the MCP
  server"**: `join` / `leave` with `as` left out. **"Asks to <action> c1 through the MCP server as
  "nobody""** is the same call, its refusal read from the result's text with `isError` true.
- **"Each take "as""**: the tool's `inputSchema` has the property `as`. **"The descriptions …
  each hold the sentence …"**: the tool's `description` contains it, byte for byte.
- **"Lists "owner" and "session" as joined"**: `joined` holds exactly those two. **"The joins of c1
  record … each through the MCP server, and nothing else"**: `joins`, compared as a whole, each
  entry's `surface` `mcp`.
- **"Only the session has joined c1"**: the owner lets the session in, through the CLI, and has not
  joined.
- **"Posted by "owner" through the MCP server"**: the message's `from`, `as` `owner` and `surface`
  `mcp`.

### As built in area 9.4

PRs #159 (tests) and #160 (build), 2026-10-25, where this section left it to the code:

- **Who a post is of** is one function, `poster(as, surface)` in api.rs: `owner` or `session` as
  named; absent, the session's when marked `mcp` and the owner's otherwise; anything else `bad-as`.
  The Python client's `post(name, text)` sends no `as`, so it stays the owner's.
- **The tools' `as`** is turned into the API's request in the MCP server (`by_as` in cli.rs), before
  the request is built: a join's or a leave's `session`, true unless `as` is `owner`, and a post's
  `as`, always sent, `session` when left out. Any other value, a non-string included, is refused
  there, and nothing reaches drome.
- **The MCP server's own refusal** is JSON shaped as the API's, `{"error": "bad-as", "reasons":
  ["<tool>'s as is owner or session, not <value>"]}`, in the tool result's text with `isError` true.
- **The descriptions**: `join`, `leave` and `post` end with FS-475's sentence, and `post` also with
  its second; 9.3's sentence naming `drome join <conversation> --session` is gone from `leave`
  ("As built in area 9.3").
- **Tests**: BS-406's old steps (the session never joining by itself, `join_as_mcp`) retired; BS-357
  and BS-415 moved to `time.monotonic()` in PR #159, after its run 1226 measured negative durations
  on drome-ci-2's clock stepped back (OPEN.md, OQ-17).
- **CI**: PR #160's run 1234 on 5d9657e, 647 of 647 scenarios, the gate holding; `cargo test`
  passing with and without the seams (two new tests, `poster` in api.rs and `by_as` in cli.rs);
  each scenario and row of 9.4 ten times on drome-ci-2, 10 of 10; main's run 1237 on the merge,
  d2cfc80. No crates added.

## drome's API, from areas 5.11 and 5.12

What areas 5.11 and 5.12's tests need, specified before their test session. Decided by the owner,
2026-10-25 (OPEN.md, OQ-37 and OQ-38; issues #162 and #163), for example 05, a recurring job:
the surfaces read a job or a Schedule through one `view`, every operation of a Schedule is on
every surface, named alike, and `cancel` ends a Schedule as well as a job.

**Meets** 5.11: FS-476 to FS-480; 5.12: FS-481 to FS-488. `GET /v0/build` lists `5.11` and
`5.12`. SCHEMA.yaml is unchanged. One tests PR and one build PR for both areas, as for areas 5.9
and 8.4.

### What changes in the API

The job and artifact reads are unchanged; a Schedule's gain one request each, an `approvals` list
joins the outside approvals, and `cancel` is new.

| Request | Client | What it does |
|---|---|---|
| `GET /v0/schedules/<name>?after=<firing>&wait=<seconds>` | `view(schedule=name, after=None, wait=None)` | As area 5.8's read, `firings` holding only those numbered above `after` when it is given. With `wait` and no such firing, holds the request until one is recorded or `wait` seconds pass, at most 300, as `GET /v0/inbox` does (FS-424, FS-481). A firing is recorded when its row is written: a `queued` one counts then, and its later `ran` is not a new firing |
| `POST /v0/schedules/<name>/cancel` | `cancel(schedule=name)` | Records the schedule's cancellation: `{"name", "state": "cancelled", "by", "at"}`. 404 for a schedule not registered; 403 `refused`, `not-a-person: …` or `other-project: …`, as for a suspension (area 5.8); 409 `{"error": "cancelled"}` when it is already cancelled; nothing recorded on a refusal (FS-483, FS-485) |
| `POST /v0/schedules/<name>/approve` `{"version"}` | `approve("Schedule", name, version=None)` | As in area 5.8, and `version` may be left out: the latest version. The answer is `{"name", "version", "digest", "by", "at"}` (FS-487). 409 `cancelled` for a cancelled schedule |
| `GET /v0/approvals` | `approvals()` | `{"approvals": [...]}`: every outside approval, as `GET /v0/outside-approvals` lists it (area 6.5), and every schedule approval, `{"kind": "Schedule", "name", "version", "digest", "project", "by", "at"}`, oldest first. `GET /v0/outside-approvals` stays, for outside approvals alone |

### A cancelled Schedule

- **The record**: the schedule's row gains `cancelled_by` and `cancelled_at`, a migration with no
  backfill ("Migrations"). Its read answers `"state": "cancelled"` and `"cancelled": {"by",
  "at"}`, `null` while it is not; `firings` and `versions` as before.
- **The scheduler skips it**: a cancelled schedule is not looked at, at a check or at a start, so
  no due time of it becomes a firing, `missed` ones included (FS-483). A firing held `queued` is
  set `skipped` with the reason `cancelled` in the cancellation's own transaction. A job already
  admitted is not touched; cancelling it is the job's own `cancel` (FS-435).
- **Refused after it**, 409 `{"error": "cancelled"}`: `fire`, `suspend`, `resume`, `approve`, and
  a second `cancel`. The order of a refusal is 404, then 403, then 409.
- **Its name**: `apply` of a Schedule named as a cancelled one in the same project is refused,
  registering nothing, with the reason `cancelled: /metadata/name: the schedule <name> was
  cancelled` (FS-484).
- **Its rows stay** in the database, as every finished job's do: archiving both is OPEN.md, OQ-39.

### The surfaces

The MCP server's tools go from 21 to 19: `apply`, `view`, `cancel`, `artifact`, `detail`,
`build`, `inbox`, `answer`, `join`, `leave`, `post`, `messages`, `approve`, `approvals`, `skills`,
`endpoint_models`, `fire`, `suspend` and `resume`. `job`, `log`, `status`, `result`, `report` and
`receipt` go. The CLI's commands and the Python client's methods take the same names, and their
old names go: the CLI's `job`, `log`, `status`, `result`, `report` and `receipt`; the client's
`job`, `log`, `status`, `result`, `report`, `receipt`, `subscribe`, `schedule`, `suspend_schedule`,
`resume_schedule`, `approve_schedule`, `approve_outside` and `outside_approvals`. Area 5.1's rule,
a tool named as the client's method, holds again.

| Operation | MCP tool, arguments | CLI | Python client |
|---|---|---|---|
| View a job | `view`: `job`, `show`, `after` | `drome view <job> [--show <part>] [--after <seq>] [--follow]` | `view(job=…, show="all", after=None, follow=False)` |
| View a Schedule | `view`: `schedule`, `after`, `wait` | `drome view <name> --schedule [--after <firing>] [--wait <seconds>]` | `view(schedule=…, after=None, wait=None)` |
| An artifact, or its receipt | `artifact`: `digest`, `receipt` | `drome artifact <digest> [--receipt]` | `artifact(digest, receipt=False)` |
| Cancel | `cancel`: `job` or `schedule` | `drome cancel <job>`, `drome cancel <name> --schedule` | `cancel(job=None, schedule=None)` |
| Fire, suspend, resume | `fire`, `suspend`, `resume`: `schedule` | `drome fire <name>`, `drome suspend <name>`, `drome resume <name>` | `fire(name)`, `suspend(name)`, `resume(name)` |
| Approve | `approve`: `kind`, `name`, `version`, `project` | `drome approve <kind> <name> [<version>] [--project <p>]` | `approve(kind, name, version=None, project=None)` |
| The approvals | `approvals` | `drome approvals` | `approvals()` |

- **`show`** is `all`, the default, or one part: `state` (`GET /v0/jobs/<job>`), `status`
  (`…/status`), `result` (`…/result`), `report` (`…/report`) or `log` (`…/log?after=<after>`,
  `after` 0 when left out). One part answers that request's answer as it stands: the log part is
  `{"records": [...]}`, as the API gives it, where the client's old `log()` gave the list.
- **`all`** answers `{"state", "status", "result", "report", "log"}`, each part read in that
  order, one request each, so the parts are not one snapshot: a node may change between them. A
  part the API refuses holds the API's refusal body, `{"error", …}`, in its place, and the view is
  answered (FS-477). `all` with `after` passes it to the log part.
- **`follow`**, on the CLI and the client only, with `show` `status`: the push of area 5.7
  (`GET /v0/jobs/<job>/status?follow=1`), one line per message on the CLI as `drome status
  --follow` printed, an iterator from the client as `subscribe` gave (FS-480). The MCP server has
  no push, as in area 5.7.
- **The checks before drome is called** (FS-478, FS-486), in this order: `job-or-schedule` (neither
  or both named), `bad-show` (a `show` that is not `all` or a part, or any `show` with a
  schedule), `bad-follow` (`follow` with a `show` other than `status`, or with a schedule),
  `bad-wait` (`wait` with a job). The MCP server answers `{"error": <reason>, "reasons":
  ["<sentence>"]}` in the result's text with `isError` true, as for `bad-as` ("As built in area
  9.4"); the CLI writes the same JSON to standard output and exits 2, a usage error; the client
  raises `Refused` with that body, `status` 0. A refusal from drome is answered as every other
  refusal is on that surface.
- **`approve`** with `kind` `Schedule` calls `POST /v0/schedules/<name>/approve`; `project` is
  not taken with it (`bad-project`, before drome is called), since a schedule's project is its
  own. With `Tool` or `Model` it calls `POST /v0/outside-approvals`, unchanged (area 5.9).
  `approvals` calls `GET /v0/approvals`.
- **The skill** drome serves, `drome-add-model`, names `status` and `result` in its step 7; it
  reads `view` instead, `show` `status` until the job has an outcome, then `result`, since FS-443
  checks that every tool a skill names is in the server's list. Its digest changes, so a session
  replaces an installed copy (area 5.10).
- **The tool descriptions**: `view` says it reads a job or a schedule and lists the parts and that
  `all` is the default; `cancel` that it ends a job, or a schedule for good, and that a schedule's
  running job goes on.

### For the test session

- **"Through the MCP server", "the CLI", "the Python library"** are area 5.1's surfaces, as area
  5.9 drives them, each as `owner`. **"drome's read of <part> of j1"** is the API's request for the
  part, made directly by the client's `_json`, so it does not go through `view`.
- **"drome's API received none of them"**: the surface is pointed, with `--socket` (the MCP
  server and the CLI) or the client's socket, at a test socket that records each request and
  passes it to drome's; the step reads that record. drome itself is unchanged for it.
- **"Lists the tools, the usage text and the methods"**: the MCP server's `tools/list` names; the
  CLI's usage text, each first word after `drome `; the client's public methods (`dir(Client)`
  without leading `_`).
- **"Has fired 3 times"**: `s1` fired three times by advancing the clock across three due times,
  each `ran`, its jobs completed.
- **"Asks to <operation> s1"**: the API's request directly, as area 5.8's steps make it.
- **Steps of closed areas** that call the client's old methods are rewritten in this tests PR
  (about 420 calls in 39 files, OQ-37); their scenarios' text is unchanged, so no closed area's
  feature file changes. The CLI's `result` in `receipts.py` becomes `view --show result`.

### As built in areas 5.11 and 5.12

PRs #165 and #166 (tests) and #167 (build), 2026-10-26, where this section left it to the code:

- **The client's `view(show=None)`**: a `show` left out means `all`. `None` and not `"all"` is the
  default so that any `show` given with a schedule can be refused `bad-show`; the CLI and the MCP
  server do the same, so `--show all` or `show: "all"` with a schedule is `bad-show` too.
- **The MCP server refuses `follow`** as `bad-follow`, even with `show` `status`: the push is the
  CLI's and the client's (FS-480).
- **The surfaces' own checks** are one function, `plan(name, args)` in cli.rs, shared by the CLI
  and the MCP server; the CLI prints the refusal's JSON and exits 2, the MCP server returns it with
  `isError`, the client raises `Refused` with `status` 0.
- **A schedule's held read** waits on a counter, `Db::firings`, bumped after each firing's row is
  written, as the inbox's wait is built (area 4.6); a queued firing counts when written, its later
  `ran` does not count again.
- **A cancellation** is two columns of `schedule_state`, `cancelled_by` and `cancelled_at`, no
  backfill; in the same transaction a queued firing is set `skipped` for `cancelled`. The cancel
  refuses 404, then 403 as a suspension does, then 409 `cancelled`; the scheduler skips a
  cancelled schedule at every look, start-up included. `apply` refuses a Schedule named as a
  cancelled one of its project, `cancelled: /metadata/name: …`.
- **`approve` of a Schedule** with no `version` approves the latest, and answers `{"name",
  "version", "digest", "by", "at"}`; `GET /v0/approvals` lists outside and schedule approvals by
  `at`.
- **BS-427** reads as specs-5.11-v2 has it: the follow ends once the job has an outcome, and a
  message's `outcome` is its node's, as area 5.7 built it. **FS-443 and BS-379** (area 5.10) name
  `view` in place of `status` and `result` (specs-5.11-v3, PR #166): the 5.11 specs had removed
  those tools without amending them, which the build found.
- **Tests**: a status's `at` is the time drome read it, so a surface's status equals drome's when
  all else matches and its `at` lies between drome's reads just before and after; BS-422's CLI row
  missed this once in ten on drome-ci-2, whose clock stepped back 0.8 s between the two reads
  (OPEN.md, OQ-17). Closed areas' steps call `view`, `artifact`, `cancel` and `approve`, so main
  was red from #165's merge (run 1244) until the build's.
- **CI**: PR #167's run 1251 on 35bcc82, 693 of 693 scenarios, the gate holding; `cargo test`
  passing with and without the seams; each scenario and row of 5.11 and 5.12 ten times on
  drome-ci-2, 10 of 10 but BS-422's row above. No crates added.

## drome's API, from area 5.13

What area 5.13's tests need, specified before its test session. Decided by the owner, 2026-10-26
(OPEN.md, OQ-41): a Schedule's job is completed by drome's defaults at registration and again at
each firing; a cancelled job's `result` is answered; and a follow of a finished job's status sends
one message saying how it ended.

**Meets** 5.13: FS-489 to FS-492. `GET /v0/build` lists `5.13`.

### A Schedule's job and the defaults

- **At registration** (FS-489), `apply` of a `Schedule` completes a copy of its `job` as
  admission completes a job (area 8.3: the Template, Policy and Role named `default` of the
  declarer's project or of `shared`, then drome's own defaults, FS-429), and checks that copy
  against `jobSpec` as admission checks a completed job. A reason names the field under the
  Schedule's path, `/spec/job/...`, as `/spec/job/budget` for a job with no budget. The copy is
  only checked: the Schedule's version, its digest, and an approval of it (FS-220) are the
  declaration as applied.
- **At each firing** (FS-490) the firing's job is made from the Schedule's `job` as declared, with
  the defaults current at that firing, as a Template is resolved then (FS-398); the job's
  `admitted` record holds `defaults` as any job's does, with `schedule` beside it. A firing whose
  completed job is refused is recorded `skipped`, `rejected`, with the reasons (area 5.8).
- **SCHEMA.yaml** is unchanged: `jobSpec` describes a complete declaration, which a Schedule's
  job is once completed, as for a job (area 8.3, "Corrected 2026-10-19").

### A cancelled job's result

- **`GET /v0/jobs/<job>/result`** of a cancelled job (FS-491) answers 200 `{"state": "cancelled",
  "artifact": null, "failure": null, "receipt": null, "cancelled": {"by", "at"}}`, `by` and `at`
  from the job's `cancelled` record. Every other answer gains `"cancelled": null`. A job with no
  outcome is still refused 409 `not-finished`. `view`'s `result` part, and its `all`, answer it
  as they answer any other.

### Following a finished job

- **`GET /v0/jobs/<job>/status?follow=1`** on a job that already has an outcome (FS-492) sends one
  message and closes: `{"job", "at", "ended": "completed" | "failed" | "abandoned" | "cancelled",
  "error": <string> | null, "reason": <string> | null, "text": <string>}`, where
  - `completed` is a discharged job's, `error` and `reason` null, `text` `completed`;
  - `failed` has `error` `<node>: <class>: <reason>` from its `failed` record's `node` and
    `class` and the failure's `reason` in words, as the job's `result` gives it, never the
    record's `text` digest, `text` `finished with error <error>` (corrected 2026-10-27,
    test/examples/FINDINGS.md F15, issue #176);
  - `abandoned` has `reason` its `abandoned` record's (`deadline`, `replaced`,
    `acceptance-unanswered`), `text` `abandoned: <reason>`;
  - `cancelled` has both null, `text` `cancelled`.
  `ended` is its own field, not `outcome`, since a follow's messages carry each node's `outcome`
  (area 5.7, "As built in areas 5.11 and 5.12"). A follow that starts before the outcome is
  unchanged: one message per node change, ending with none of these (FS-480, BS-427).
- **The CLI** prints that message as one JSON line, as it prints every follow message, and exits
  0; **the Python client's** `view(job, show="status", follow=True)` yields it and stops. The MCP
  server has no follow.

### For the test session

- **`s5`** is applied by `owner` with `trigger: {manual: true}`, a `budget` per period, and a job
  of one agent node `n1`, `model: tm` and a task, and the job's `budget`; it is fired through the
  API, as area 5.8's steps fire one. **"Its output checked by"** is the Check of the `output`
  record of `n1`'s attempt; "drome/nonempty" is drome's own (FS-430).
- **"Is failed, `n1` failing with class `policy`"**: `n1`'s attempt fails `policy`, which fails
  the job at once, as BS-393's row "fails with class `policy`" sets it up; a `capability` failure
  would block `n1` with a question instead (FS-102, FS-347). The error's text is whatever the
  `failed` record holds, read from the log by the step. Corrected for specs-5.13-v2, found by the
  test session: v1 named a `capability` failure, which never fails a job by itself. **"Abandoned at its deadline"** is BS-190's, the clock advanced past
  its deadline.
- **"Follows … through drome's API"** reads `GET /v0/jobs/j4/status?follow=1` directly, as
  BS-208's steps do.

## drome's API, from area 5.14

What area 5.14's tests need, specified before its test session. Decided by the owner, 2026-10-26
(OPEN.md, OQ-40, 1a, 2a, 3c, 4a, 5a, 6a): a job is suspended and resumed as a Schedule is; while
suspended it starts no attempt, and its questions and its deadline go on, unless the suspension
or the resumption sets a new deadline.

**Meets** 5.14: FS-493 to FS-498. `GET /v0/build` lists `5.14`.

### The operations

| Request | Client | What drome does |
|---|---|---|
| `POST /v0/jobs/<job>/suspend` | `suspend(job=…, deadline_seconds=None)` | Body `{"deadlineSeconds": n}` or empty. Records `suspended` `{"by", "deadline"}` in the job's log, unless it is suspended and no deadline is given: `deadline` the new deadline, `n` seconds from now, or null. Answers `{"job", "state": "suspended", "changed": true \| false, "deadline"}`, `changed` whether its state changed, `deadline` the job's deadline as it now stands |
| `POST /v0/jobs/<job>/resume` | `resume(job=…, deadline_seconds=None)` | The same body. Records `resumed` `{"by", "seconds", "deadline"}`, unless it is not suspended and no deadline is given: `seconds` the length of the suspension, or null, `deadline` as above. Answers `{"job", "state": "running", "changed", "deadline"}` |

- **Who**: whoever may cancel the job (`POST /v0/jobs/<job>/cancel`, FS-12), with the same
  refusals; none of area 5.5's person rules applies, as none applies to a job's cancel.
- **Refused** 404 for no such job, and 409 `finished` for a job that has an outcome, with the
  reason naming it: `<job> has ended <outcome>`.
- **Recorded under `d.starting`**, the lock attempts are numbered and recorded under, as a
  cancellation is (issue #139), so that no attempt is recorded started after a `suspended` record
  and before the `resumed` one.

### What a suspension stops

- **No attempt starts** while the job's last `suspended` has no `resumed` after it (FS-493,
  FS-494): not a node's first, not a retry, not the attempt an answer gives (area 4.2), not a
  stale node's re-derivation. Each is left as it stands and is started, in the order it would have
  been, by the runner's next look after the `resumed` record.
- **What runs goes on**: an attempt running at the suspension keeps its lease, finishes, is
  checked and publishes; the nodes it makes ready wait. An act it makes is made, as without a
  suspension.
- **Questions** stay open and answerable, and expire at their deadlines with their actions
  (FS-495, area 4.3); an answer is recorded at once, and its attempt waits as above.
- **The deadline** (FS-496) runs on while suspended: the stopper stops a suspended job at its
  deadline as any job (FS-265), `abandoned` with the reason `deadline`. A `deadlineSeconds` given to
  `suspend` or `resume` sets the job's deadline to that many seconds from the act, an integer of
  at least 1, refused `bad-deadline` otherwise; it may be earlier or later than the one it
  replaces. The job's deadline is its admission's, replaced by the latest `deadline` of a
  `suspended` or `resumed` record, as the state and the status show it. A deadline
  given to a suspension of a suspended job, or a resumption of a running one, is recorded with
  `changed` false. The cost cap is not changed.
- **The budget's cost cap** is unchanged: nothing is spent while nothing starts.
- **A cancellation** of a suspended job ends it as any cancellation does (FS-435). **Re-applying**
  a suspended job (area 5.5) records the re-application and leaves it suspended.
- **A Schedule's overlap** (FS-291) reads a suspended job as one with no outcome: its next firing
  is skipped, queued or replaces it as declared.

### What is shown

- **`GET /v0/jobs/<job>`** answers `state` `suspended` while suspended, and gains `suspended`
  `{"by", "at"}` or null, and `deadline`, the job's deadline as it now stands.
- **The status** (area 5.7) gains `suspended` `{"by", "at"}` or null, and `deadline` as above. A suspension or resumption
  is not a node's change, so a follow sends no message for it.
- **The report** (area 4.5): `waiting` becomes `{"seconds", "suspended"}`, `suspended` the sum of
  the job's suspensions, and `seconds` the length of the union of the time any question was open
  and the time suspended, so that a question open during a suspension counts once.

### The surfaces

| Operation | MCP tool, arguments | CLI | Python client |
|---|---|---|---|
| Suspend | `suspend`: `job` or `schedule`, `deadlineSeconds` | `drome suspend <job> [--deadline <seconds>]`, `drome suspend <name> --schedule` | `suspend(job=None, schedule=None, deadline_seconds=None)` |
| Resume | `resume`: `job` or `schedule`, `deadlineSeconds` | `drome resume <job> [--deadline <seconds>]`, `drome resume <name> --schedule` | `resume(job=None, schedule=None, deadline_seconds=None)` |

- **Exactly one** of a job and a schedule, checked before drome is called, as `cancel`'s is
  (FS-486): `job-or-schedule` otherwise, then `bad-deadline` for a deadline with a schedule, or
  one that is not an integer of at least 1, answered as area 5.11 answers it on each surface.
- **The CLI's schedule form changes**: from area 5.12, `drome suspend <name>` and `drome resume
  <name>` named a schedule; they name a job now, a schedule taking `--schedule`, as `drome
  cancel` does. The client's `suspend(name)` and `resume(name)` become `suspend(schedule=…)` and
  `resume(schedule=…)`. Steps of closed areas that call them (BS-430's and area 5.8's) are
  rewritten in this tests PR; their scenarios' text is unchanged.
- **The tool descriptions** say that `suspend` stops a job starting attempts, what runs
  finishing and its deadline running on unless `deadlineSeconds` sets a new one, or a schedule
  firing; and `resume` the converse.

### For the test session

- **"Suspends … after 10 seconds"** suspends at 10 s on the test clock after the job's admission;
  **"resumes it after 40 seconds"** at 40 s. **"Abandoned … at n seconds, and not before"** reads
  the job's state just before and at n s on the test clock, the clock advanced to each.
- **"Asks a question"** is `tm` calling drome's `fail` tool with class `underspecified`, as area
  4.2's scenarios ask one (corrected for specs-5.14-v2: there is no `ask` tool); **"answers it"** is `answer`
  through the API, made while the job is suspended.
- **"No attempt … starts while suspended, and one starts after"** reads the log's
  `attempt-started` records against the `suspended` and `resumed` records' sequence numbers.

### As built in areas 5.13 and 5.14

PRs #170 and #171 (tests) and #172 (build), 2026-10-26, where these sections left it to the code:

- **A Schedule's job at `apply`** is completed as a firing's admission would complete it then: its
  Template or the Template `default`, then the Policy and Role `default`, then drome's own. That
  copy is checked against the schema, and a missing field under `/spec/job` is named in its path,
  as `/spec/job/budget: "budget" is a required property`; a Template that cannot make the job
  gives its reasons under `/spec/job: …`. A firing already went through `apply`'s admission, so
  it completes the job with the defaults current then; drome's log now says when a firing is
  rejected, and why.
- **The suspension** is two columns of `job`, `suspended_by` and `suspended_at`, set by
  `suspended`, cleared by `resumed`, and rebuilt from the log as every column is; a `suspended`
  record with a deadline made while suspended keeps who suspended it and since when. The job's
  `state` column is unchanged: the read shows `suspended` while the suspension stands and the job
  has no outcome. `job.deadline` takes the latest deadline a `suspended` or `resumed` record gives.
- **The starts a suspension keeps** are held in memory, by job, and made at the resumption in the
  order they were called for: a first attempt, a retry, an answer's attempt, a stale node's
  re-derivation. A question's resolver is not started; the router's next look after the
  resumption starts it. At a restart, recovery's starts go through `record_start` again and are
  kept again, so a suspension survives one; no scenario restarts drome during a suspension, so
  that is by reading, not by test. A job that ends while suspended shows `suspended` null from its
  end on, and its kept starts are dropped with it.
- **The follow's closing `error`** is `<node>: <class>: <text>`, `text` the `failed` record's as the
  log holds it (OQ-22). Corrected by fixes-6 (issue #176): the failure's reason in words.
- **The CLI's `--deadline`** that is not a whole number is refused `bad-deadline`, as the MCP server
  and the client refuse it, not as a usage error.
- **Tests**: BS-441's failed row needed specs-5.13-v2 (a `capability` failure blocks a node and
  never fails a job); BS-439's setup lacked the base policy's channel, which a Schedule's
  registration does not bring as a job's does, found by the build and fixed in PR #171. The
  client's and the CLI's schedule form of `suspend` and `resume` changed, so the closed BS-215,
  BS-300, BS-430 and BS-432 failed on main from #170's merge until the build's.
- **CI**: PR #172's run on 10967f0 (page #1270), 714 of 714 scenarios, the gate holding;
  `cargo test` passing with and without the seams; each scenario and row of 5.13 and 5.14 ten
  times on drome-ci-2, 10 of 10 but BS-439 before #171, which passed after. No crates added.
  BS-206 and BS-402 each failed once under load and passed alone (OPEN.md, OQ-17).

## drome's API, from areas 1.9 and 5.15, and for fixes-6

Areas 1.9 and 5.15 come from OQ-42, and fixes-6 from example 06 and 05's findings
(test/examples/FINDINGS.md F10, F12, F15, F16 and F17; issues #161, #173, #176, #177 and #178); one tests PR and one build PR for all of them,
as fixes-5 went with area 1.8.

### What changes

- **`seeFailure`'s check output** (FS-499): above, "Counting recovery", `seeFailure`. The detail
  is the one the check record's `detail` names; a detail erased since (area 6.5) is replaced by
  `erased`.
- **A model list's header** (FS-500): `GET <url>/models` from `endpoint-models` carries
  `anthropic-version: 2023-06-01` beside the bearer token, if any, and nothing else new. Model
  requests (`/chat/completions`) are unchanged: Anthropic's OpenAI-compatible chat takes the bearer
  token alone (test/examples/06-code-tests/runs/2026-10-26-escalation.md).
- **The skill's step for a key** (FS-501): it proposes the Secret's name, asks which environment
  variable holds the key (its name, never its value) and which shell the owner uses, and gives
  `$env:<VAR> | drome secret set <name> --stdin` or `printenv <VAR> | drome secret set <name>
  --stdin`; for a key in no variable, it gives `drome secret set <name> --stdin`, the key pasted
  and Ctrl-D (Ctrl-Z, Enter in PowerShell). Where drome runs and how the owner reaches it is the
  owner's: these lines name no host and no `ssh` (the one line that does is FS-976's, batch
  fixes-20, for a drome on another computer). This replaces "on drome's host or over ssh" in
  "What the text does" (area 5.10).
- **A follow's `failed` message** (F15) and **a receipt's step model** (F16): corrected in place,
  "Following a finished job" (area 5.13) and "`behind`" (area 5.6).
- **An answered concern** (F17): "As built (PR #6)", area 1.2.
- **A post signed by its poster** (FS-456 corrected, issue #161, test/examples/FINDINGS.md F10):
  when a post is made, drome removes from the start of its text the tag it will sign it with
  (`[<alias>]`, `[<alias> <node>]` as FS-457 gives, `[owner]` or `[session]`), repeatedly, each
  with the whitespace after it, and stores the rest, which may be empty, as a post's text may be
  today. Anything else in the text, another's signature or a line starting `[`, is the poster's.
- **A report's `suspended`** (F12): a count of seconds that is zero is written `0` or `0.0`,
  never `-0.0`: a sum of no intervals starts at a positive zero.

### For the test session

- **The test model's server** records each `GET /models` request's headers, not only
  `Authorization` (area 5.10, "For the test session").
- **"Written in its body with no minus sign"** (BS-450): the report's raw JSON, where
  `"suspended"`'s value does not start with `-`.
- **A concern naming no call** (BS-448): `tm` answers a call to `drome_concern` with no `call`
  argument; the question is `a1-concern`.
- **A Check that writes** (BS-451): a Check whose command prints the given bytes to standard
  output and exits 1; 10000 bytes are ASCII, so the 4000-byte cut falls on a boundary.

### As built in areas 1.9 and 5.15, and fixes-6

PRs #180 (tests) and #181 (build), 2026-10-27, where these sections left it to the code:

- **What a check wrote** is read from the first check record of the failed attempt that did not
  pass, a fuse's excepted, and appended to the `seeFailure` message after a blank line. It is
  **not recorded as a `read`** of the next attempt, as the `seeFailure` line is not: a read
  would carry the failed attempt's labels into the next one's outputs, and could have an
  escalation's request refused (FS-160). The detail is the node's own failed output judged, so
  nothing reaches the attempt that its node could not read. Accepted by the owner, 2026-10-27.
- **The cut** steps back from byte 4000 over UTF-8 continuation bytes; the line `drome: cut to
  4000 of <n> bytes` follows on its own line.
- **A post's own tag** is the tag drome would sign it with at the moment it is posted, as the
  tagger computes it then. A later post by another node on the same Model changes how earlier
  posts are signed, `[<alias> <node>]` (FS-457), but only the tag current at posting was removed
  from their text. Accepted by the owner, 2026-10-27. The owner's and the session's posts lose a
  leading `[owner]` or `[session]` the same way.
- **The question an answer resumes from** is the last concern the attempt raised, by either name,
  and otherwise `<attempt>-q`; recovery at a restart looks it up the same way.
- **A receipt's step model** is the model of the attempt that published the step's output on the
  lineage, the first found; the node's model as admitted when none is.
- **A report's `suspended`** is folded from a positive zero.
- **The skill's step 2** asks the Secret's name, the variable's name and the shell, and gives the
  `$env:` or `printenv` line, with the paste form for a key in no variable.
- **Issues**: #161 and #173 to #179. Gitea closed only the first of the PR's "Fixes"; the owner's
  session closed the others.
- **CI**: PR #181's run on ff89943 (page #1279), 728 of 728 scenarios, the gate holding;
  `cargo test` passing with and without the seams (314 and 307); each target row ten times on
  drome-ci, 10 of 10. No crates added. Main's run on edbb4be (page #1282): 728 of 728, the gate
  holding.
- **`AREAS_BUILT`**, which `drome build` answers, was left at 53 areas by #181; PR #182 added 1.9
  and 5.15 (merged as 8986a56, the owner's approval of 2026-10-27), and homelab's drome built from
  it lists 55. Neither area adds a schema field the list gates, so nothing behaved otherwise.

## drome's API, from area 4.7

Area 4.7 comes from OQ-43 and OQ-44 (issues #183 and #184), decided by the owner on 2026-10-27,
from example 06's F20 and F21.

### What changes

- **"After a failure"** (FS-502, FS-503): an attempt started by a retry or an escalation
  (`attempt-started` `kind` `retry` or `escalation`, area 1.5) began after a failure; the failure
  is the attempt it names in `after`, as `seeFailure` already reads it. An attempt an answer
  starts did not, nor did the node's first.
- **The answer's attempt** (FS-502): with `seeFailure: true`, when the blocked attempt began after
  a failure, the first request carries the `seeFailure` message of that failure, built as for the
  blocked attempt (the line and, FS-499, what the check wrote), as a user message before the one
  with the question and its answer. Only the failure the blocked attempt began after: an answer
  to an answer's attempt that blocked again carries none, since that attempt began after an
  answer.
- **The entry's `failure`** (FS-503): `{"attempt", "class", "reason", "checkWrote"}`, the failure
  the question's attempt began after, `checkWrote` the check's output as FS-499 cuts it or null;
  null for any other question. It is cut with `needed` and `why` for a caller the question's
  labels do not allow (FS-423). The failure's labels are the node's own, as the question's are.
- **Escalation** (FS-504): the models that failed the node with `capability` are every model of
  an `attempt-ended` `capability` of the node, over all its attempts, not only those since the
  last answer. Retries and the escalation cap still count since the last answer.
- **`drome_concern`** (FS-505): in the tools of an agent whose node has a granted tool or a
  proposable one, never otherwise. A `drome_concern` call whose `call` is missing, or names no
  tool call of the same response, is answered as that call's tool message `{"error": {"code":
  "bad-arguments", "message": "a concern names a call of yours in this response"}}`, recorded as
  drome's own tools' refusals are, and the loop goes on; no question, no `blocked`. This removes
  `<attempt>-concern` (area 1.2, "As built (PR #6)", as fixes-6 recorded it).

### For the test session

- **"The attempt the answer starts"** and **"the attempt after the answer's"** are read from
  `attempt-started`, `kind` `answer`, and the attempt after it.
- **"Offers the tool"** is a function of that name in a request's `tools`.
- **"Names the id `tc-none`"**: a `drome_concern` call whose `call` is an id no tool call of that
  response has.
- **The entry of a question a job's first attempt raises**: a second job of the scenario whose
  only node blocks on its first attempt with `drome_fail` `underspecified`.

### As built in area 4.7

PRs #185 (tests) and #186 (build), 2026-10-27, where this section left it to the code; the
owner accepted each choice, 2026-10-27:

- **`checkWrote`** is the check's output as FS-499 cuts it, with its `drome: cut to …` line when
  cut and `erased` when an erasure took it, without the `drome: the check <name> wrote:` line the
  model's message starts with.
- **`reason`** in an entry's `failure` is shown as an attempt is shown it: `erased` once an
  erasure took it.
- **"Began after a failure"** is read from the blocked attempt's `attempt-started`, `recovery.kind`
  `retry` or `escalation`, and its `after`; the failure is that attempt's failed `attempt-ended`.
  The answer's attempt's message is built by the function a retry's or an escalation's uses.
- **The failure's models over all attempts** are those of the node's history as recovery reads it,
  every branch and round. With none of the pool left, the node asks a person.
- **A concern naming no call** is recorded as a call to drome's own tool, settled with the
  `bad-arguments` error. `resuming_question` still reads `<attempt>-concern` in a log from before
  area 4.7.
- **Tests**: area 4.7's Background is area 1.9's, whose policy names no approver; the Whens make
  `person-1` an approver before the job is admitted. Area 4.7's drome runs with no channel, as
  area 4.6's does.
- **Issues**: #183 and #184, closed by the owner's session.
- **CI**: PR #186's run on d0c32c3 (page #1296) passing; the coder's runs on drome-ci-2, 732 of
  732, each area 4.7 row ten times, 10 of 10; `cargo test` passing with and without the seams. No
  crates added. `AREAS_BUILT` lists 4.7 (56 areas). Main's run on a69c692 (page #1299):
  passing, the gate holding. homelab's drome rebuilt from a69c692, 56 areas.

## drome's API, from area 1.10

Area 1.10 comes from OQ-45 (issue #187), decided by the owner on 2026-10-28, from example 06's
F22.

### What changes

- **Joined when sent** (FS-506): a request is assembled part by part as now ("How a request is
  laid out", area 1.3, and each part's own section); when it is sent, a `user` message that
  follows a `user` message is appended to it, after a blank line (`\n\n`), and is not sent on its
  own. The parts this joins: the task, each input (area 2.1), what the attempt remembered
  (FS-79), the `seeFailure` message (FS-116, FS-499), an approved call's message (FS-374), the
  question and its answer (FS-502), a fuse's candidates (FS-179, "The judge", area 3.2), and a
  budget warning (FS-78) when no `assistant` or `tool` message comes before it. A `user` message after an `assistant` or `tool` message is sent as now.
- **Unchanged**: what each part says and where it sits; pruning, which works on the parts
  (FS-69, FS-70); the token count, of the request as sent (FS-66); what is recorded as read
  (FS-64); a request's rebuild (FS-62), which joins as the send does; the cache marker (area
  6.3), which stays in the system message.

### For the test session

- **"Two user messages in a row"**: two adjacent entries of a request's `messages` whose `role`
  is `user`.
- **"The markers appear in the order"**: across the request's messages in order, a message's text
  read from its start; joined parts are read in the order they were joined.
- **Closed scenarios** that read drome's parts as `user` messages of their own (a message
  beginning `drome: remembered`, `drome: the attempt before this one` or `drome: your node asked`)
  will find them inside the task's message instead: the test session finds any and says so.
- **A fuse's candidates** (BS-119, BS-123, BS-124): each is read from its `drome: candidate`
  line to the next such line or the message's end, wherever in a `user` message the line begins.

### As built in area 1.10

PRs #188 (tests) and #189 (build), 2026-10-28, where this section left it to the code; the owner
accepted each choice, 2026-10-28:

- **The join is made once**, in `context::request`, which builds the body of every model request
  drome sends: step requests, summaries, a fuse's judge and an acceptance judge. Two pushes in a
  row, and a warning after a push, are joined too.
- **Only a `user` message whose `content` is text is joined**; drome sends no other form today.
- **The token count** is of the joined body as sent, which is never larger than the parts sent
  apart, so a request fitted to its budget stays within it.
- **Tests**: specs-1.10-v2 corrected FS-179 from the tester's finding that a fuse's candidates
  were each a `user` message of their own; the candidates are read as parts (BS-119, BS-123,
  BS-124), whether joined or not.
- **Issue**: #187, closed by the owner's session.
- **CI**: PR #189's run on 6550968 passing; the coder's runs on drome-ci-2, 734 of 734, each target
  row ten times, 10 of 10; `cargo test` passing with and without the seams. No crates added.
  `AREAS_BUILT` lists 1.10 (57 areas). Main's run on f853f4c (page #1311):
  passing, the gate holding. homelab's drome rebuilt from f853f4c, 57 areas.

## drome's API, from area 1.11

Area 1.11 comes from OQ-51, decided by the owner on 2026-10-31. The prototype it rests on is
`tools/python/claude_shim/` (its README holds what it measured), outside drome.

### The adapter

- **`endpoint: claude-code:`** names the wire, as a Tool's `mcp://` names its own; the gateway
  routes a request to the adapter by that scheme, and to the OpenAI client otherwise. The Model's
  `model` goes to `--model` as it is (`haiku`, `sonnet`, or a full id).
- **One `claude` per request** (FS-532), a child of drome's process on drome's host, started in
  `<state>/claude-code/run/<call>/work` with the home `<state>/claude-code/run/<call>/home`, both
  removed when the request ends. "Created empty" means holding no file: `TMPDIR` is the folder
  `home/tmp`, itself empty. The system prompt file and the tools file (FS-537) are
  `run/<call>/system.txt` and `run/<call>/tools.json`, outside both folders. Its stdout is read as stream-json events: the text deltas are the
  response's text, the `result` event its end (with `is_error`, `usage` and `total_cost_usd`).
  `timeoutSeconds` bounds the wait for the next event, as it bounds the next byte from a server.
  Stopping it is `SIGTERM` to its process group, then `SIGKILL` after 2 s.
- **The login** (FS-534) is the folder `<state>/claude-code/`, given as `CLAUDE_CONFIG_DIR`. The
  owner fills it once, by copying a logged-in Claude Code's `.credentials.json` there; drome only
  points `claude` at it. `run/` is drome's own, beside it.
- **The pass-through** (FS-535) is a route of the gateway's own listener on loopback,
  `http://127.0.0.1:<port>/claude-code/<call>/`, so each request is tied to its call by its path.
  It forwards the method, path, query, headers and body to `https://api.anthropic.com` over TLS
  (FS-433), streams the response back, and records both as the call's request and response,
  each credential header's value replaced by `<redacted>`. `HEAD /api/hello`, Claude Code's
  check that it can connect, passes and is recorded like any request.
- **The proxy** (FS-536) is a CONNECT proxy on the same listener. A CONNECT carries only a host
  and a port, so the call rides in the proxy URL's user info: `HTTPS_PROXY` and `HTTP_PROXY` are
  `http://<call>@127.0.0.1:<port>`, which a client sends as `Proxy-Authorization` (Basic,
  `<call>:`). It lets through `platform.claude.com:443` alone, where Claude Code 2.1.316
  refreshes its login (`/v1/oauth/token`), and sees only the host and port, never the content. A
  CONNECT naming no known call is refused and recorded under no call. Whether the real `claude`
  sends the user info is for the area's run to show; if not, a port per call replaces it.
- **The records** of a call on this wire: the step is one model call as on any wire, an `intent`
  with purpose `step` whose arguments are drome's request to the adapter, and a `response` whose
  content is the adapter's answer as OpenAI server-sent-event chunks. Its `settlement` holds
  `tokensIn`, `tokensOut` and `costUsd` from the usage Anthropic returned (FS-540), and
  `claudeCostUsd`, the `total_cost_usd` `claude` reported. Each request through the pass-through
  appends an `upstream` record, `{call, n, status, request, response}`, `n` counting from 1,
  `request` the digest of the request line, headers and body as Anthropic received it, its
  credential values redacted, and `response` the digest of the response as it arrived: this is
  how FS-535 records each as a model request and its response of the attempt. Each CONNECT
  appends a `connection` record, `{call, host, port, outcome}`, `outcome` `allowed` or `refused`.
- **Rebuilding** (FS-62): `rebuild(job, call, upstream=n)` (API `GET
  /v0/jobs/<job>/calls/<call>/request?upstream=<n>`) gives the n-th request Anthropic received,
  credentials redacted; `rebuild(job, call)` without it gives drome's request to the adapter, as
  area 1.3 rebuilds any step.
- **The stub** (FS-537) is `drome claude-code-stub <tools.json>`, a subcommand of drome's binary
  speaking MCP over stdio (protocol `2025-06-18`): `initialize`, `tools/list` from the file, and
  `tools/call` answered `isError: true`. The gateway writes `--mcp-config` as
  `{"mcpServers": {"drome": {"type": "stdio", "command": <drome's binary>, "args":
  ["claude-code-stub", <tools.json>]}}}`.
- **The version** (FS-539) is `claude --version`'s first word, run in the same environment.

### Test doubles

- **The fake `claude`**, in `test/doubles/`, put first on the `PATH` drome runs with, scripted
  per scenario like the test model; it records its arguments, environment, folders, standard
  input and system prompt file, and sends its requests to `ANTHROPIC_BASE_URL` and its
  connections through `HTTPS_PROXY`, so the pass-through and the proxy are the real ones.
- **The fake Anthropic API**, in `test/doubles/`, answering `/v1/messages` with a scripted status,
  body and usage, and recording every request.
- **The seam** `claude_code_upstream`, in the test build only: `POST
  /v0/seams/claude-code-upstream` with `{"baseUrl": "http://127.0.0.1:<port>"}`, the client's
  `seams.claude_code_upstream(base_url)`. From then on, for that drome, the pass-through forwards
  to that URL, with the scheme it names (plain HTTP in the tests; TLS is area 1.6's), in place of
  `https://api.anthropic.com`, and the proxy tunnels a let-through `platform.claude.com:443` to
  that URL's host and port. FS-341's list of seams a release build refuses does not name it; the
  release build refuses it as it refuses the others.
- **The fake `claude`'s `--version` runs** are runs of the fake too, in the same environment;
  "one `claude` per request" counts the `-p` runs.

### What changes elsewhere

- **FS-62**: on Claude Code's wire, the request rebuilt with `upstream=n` is the n-th one
  Anthropic received, its credentials redacted; without `upstream`, drome's own request to the
  adapter, as for any step ("The records" and "Rebuilding", above).
- **FS-252**: `claude`'s requests and connections through the pass-through and the proxy are the
  job's recorded calls.
- **"Models"**, above: the first adapter is this one, not Anthropic's Messages API.

### As built in area 1.11

PRs #206 and #207 (tests) and #208 (build), 2026-10-31, where this section left it to the code;
the owner approved the crates and merged the build as it came:

- **Where it lives**: `claude_code.rs`: the run, the listener (pass-through and proxy), the stub,
  and the answer written as OpenAI server-sent-event chunks, so the gateway records and reads it
  as any server's; tool calls lose their `mcp__drome__` prefix, and the usage chunk carries what
  Anthropic counted. `gateway.rs` hands a `claude-code:` Model to it in place of the HTTP request.
- **The listener**: one loopback TCP listener per drome, bound the first time a request on this
  wire needs it. The pass-through accepts origin-form requests and, in case a real `claude`
  sends its `ANTHROPIC_BASE_URL` requests through `HTTP_PROXY`, absolute-form ones. Each
  forwarded request is sent with `Connection: close` and `Accept-Encoding: identity`, `Host`
  Anthropic's, the body whole with its length, losing only the hop-by-hop headers and
  `Proxy-Authorization`; all recorded as sent. `--mcp-config` is given as inline JSON.
- **After tool calls**: when a message ends with `stop_reason` `tool_use` the answer is complete,
  but `claude` runs up to 1 s more so the stub can answer a `tools/call` made on it; a further
  request to the pass-through in that second is answered 503, neither forwarded nor recorded,
  and ends the wait. Then SIGTERM to its group, SIGKILL 2 s later.
- **A request too long**: FS-76 is unchanged; FS-77's endings are class `capability`, source
  `structural`, on this wire alone (FS-538); elsewhere the classifier's, as before. Since issue
  #280 (fixes-13), on every wire.
- **Recorded before the last byte**: the pass-through appends the `upstream` record before it
  writes the response's last bytes to `claude`, and the adapter reads the call's last status
  only once no forwarded request is unrecorded; otherwise a 529 could be classed `policy` (seen
  in BS-501's first run).
- **Usage** falls back to what `claude` reported only when no response through the pass-through
  counted any. A version mismatch closes the call refused and fails the attempt `policy`, as a
  missing credential does (FS-539); a request that never reached Anthropic is the fact
  `NOT_SENT`, classed `policy` (FS-538).
- **The seam** `claude_code_upstream` is compiled only with `test-seams`; FS-341's list does not
  name it, so no closed scenario checks a release build refusing it.
- **Crates**: `tokio-rustls` 0.26 (the pass-through writes its own request bytes over TLS, so
  what is recorded is what Anthropic receives), `rustls-native-certs` 0.8 (the host's
  certificates, as FS-433) and `base64` 0.22 (`Proxy-Authorization`), all three already in
  `Cargo.lock` through `reqwest`; `rustls` names its `ring` and `std` features. Approved by the
  owner, 2026-10-31.
- **Tests**: PR #206's doubles `test/doubles/fake_claude.py` (reads the environment it was
  started with from `/proc/self/environ`, since Python adds `LC_CTYPE`) and `anthropic.py`;
  BS-500's conversation `c1` registered in `default` as area 9.1 does. The test session's six
  questions on v2 gave specs-1.11-v3. PR #207 fixed BS-502's step, found by the coder: it read
  the attempt's reason inline, where OQ-22 keeps it in `text`.
- **Issue**: #205, closed by the build's merge.
- **CI**: PR #206's run (page #1359) 806 of 825, the 19 red all area 1.11's, the gate holding;
  PR #208's run on 530120e (page #1371) passing; the coder's whole suite on drome-ci-2 825 of 825
  and ten runs of each of the 22 rows, 10 of 10; `cargo test` 330 without the seams, 337 with
  them. `AREAS_BUILT` lists 1.11 (61 areas). The merge, 6d4a015, has 530120e's tree; its spec checks (page #1375) and Linux
  run (page #1374, drome-ci-2) passed, 825 of 825, the gate holding. homelab's drome
  rebuilt from 6d4a015, 2026-10-31.
- **The run** (code/PLAN.md, step 5), 2026-10-31, example 10, job j522453401414
  (test/examples/10-claude-code-wire/runs/2026-10-31-name-agree.md): the agora job on
  `claude-haiku-cc-homelab`, the owner's login copied to `<state>/claude-code/` and `claude`
  linked into `/usr/local/bin`. Haiku's four steps each one call and one `upstream` record, 200,
  `Authorization: <redacted>`, the body naming `claude-haiku-5-5`: the real `claude` 2.1.316
  sends its base-URL requests direct to the pass-through, and the proxy URL's user info as
  `Proxy-Authorization`, so no port per call is needed. 15 CONNECTs to `api.anthropic.com:443`,
  each attributed to its call and refused, with no effect seen; none to `platform.claude.com`.
  `drome_post` and `drome_wait` through the stub, none repeated; $0, `claudeCostUsd` on the last
  step alone. No name agreed: Haiku stopped waiting before gemma posted (F30), and Pc's Ollama
  crashed on gemma; area 1.11 closed on the run by the owner. test/GATE gains 1.11.

## drome's API, from area 5.16

Area 5.16 comes from OQ-46 (issue #192), decided by the owner on 2026-10-28, from example 05's
F24.

### What changes

- **Nodes after the result** (FS-507): from the job's graph at admission and every node added at
  run time, the nodes that read the result node's output, or the output of a node after the
  result, through `inputs`, a fuse's `of` or `carriesOut`: the same edges as "upstream of the
  result" ("A job that can no longer produce its result"), followed the other way.
- **The decision is unchanged**: the `acceptance` record is appended when the result is decided,
  as now, and an accept cancels every running node that is not after the result, as discharge did
  (FS-262). Nodes after the result start after the decision, as now ("The decision runs before
  consumers of the result node start").
- **`discharged` waits**: it is appended when the last node after the result ends, by its `node`
  record with an outcome (`success`, `failed` or `cancelled`), in the same transaction. A job with
  no node after its result is discharged at the decision, as now. Until then the job is
  unfinished: its status has `outcome` null and `acceptance.state` `accepted`, `result(job)` is
  refused 409 `not-finished`, a follow goes on (it ends at the outcome, FS-492 unchanged), and a
  Schedule's `overlap` counts it as running.
- **A failure after the result fails nothing else**: a node after the result recovers as any node
  does (retries, escalation, a question to a person); its failure makes no `failed` record for the
  job, since the result is not downstream of it.
- **The deadline and the cost cap** (FS-264, FS-265) still bound the job. When the stopper finds a
  job past its deadline, or out of budget, whose `acceptance` is `accepted`, it cancels its nodes
  after the result that have not ended, a blocked one included (closing its open questions, as a
  cancellation does, FS-436), and appends `discharged`, never `abandoned`.
- **The receipt gains `after`** (FS-508): `[{"node", "outcome": "success" | "failed" |
  "cancelled", "class", "reason", "cancelledBy"}]`, one entry per node after the result, in the
  order of the job's nodes; `class` and `reason` are the failed node's last attempt's, null
  otherwise; `cancelledBy` is `deadline`, `budget` or `cancel` for a cancelled one, null otherwise.
  `[]` for a job with none, and for an abandoned job. `outcome` stays `accepted`; `failed` keeps
  area 5.6's meaning; `behind` is unchanged, the lineage of the result.
- **After a restart** a job decided and not yet discharged is an unfinished job, as now: its
  nodes after the result run on, and a sweep appends `discharged` once they have ended.

### For the test session

- **BS-461's `n2`** is a node of `j1` with no edge to or from `p1`, held running when `p1` passes
  (its test model answering only when released); "`e1` running" holds `e1`'s test model the same
  way. The order is read from the job log's `seq`.
- **BS-463's question** is `e1`'s, raised by a test model answering with `drome_concern` or by an
  approval of `probe-acts`, the test session's choice; "unanswered" leaves it open to the deadline
  on the test clock.
- **Closed scenarios** that read a job's `discharged` record or its follow's end with a node after
  the result running will find them later: the test session finds any and says so.

### As built in area 5.16

PRs #193 (tests) and #194 (build), 2026-10-28, where this section left it to the code; the owner
merged the build with these choices, 2026-10-28:

- **Where `discharged` is appended**: in the log's own append (`db.rs`), after a `node` record
  that ends a node (`success`, `failed`, `cancelled`, `unknown`), or an accepting `acceptance`
  record, of a job with no outcome whose result was accepted and whose every node after the result
  has ended, in the same transaction; at most one per append. So every path that ends a node
  discharges the job without knowing of 5.16. A job with no node after its result is discharged in
  the decision's append, its records in the order they had (`acceptance`, `discharged`, the
  cancellations).
- **The nodes after the result**: `acceptance::after_of`, over the job's declaration as it stands
  and every node created at run time (`runner::declaration`), the nodes whose `inputs`, fuse `of`
  or `carriesOut` name the result or a node after it, to a fixpoint, in the job's node order.
- **What the decision cancels**: every running node but the result and those after it, with the
  reason "its result passed its acceptance contract, and this node is not after it".
- **`cancelledBy` on the `node` record**, optional, `deadline` or `budget`, on a node after the
  result that the deadline or the cost cap cancelled; the receipt reads it, and gives `cancel` for
  any other cancellation.
- **The deadline**: the stopper looks for an accepted decision first; `acceptance::discharge_after`
  cancels, under the write lock, each node after the result not yet ended, and the log adds
  `discharged` after the last; their questions close with the reason `discharged` (FS-436).
- **The cost cap**, judged where a settlement is appended as before: for an accepted job the same
  cancellations (`budget`) in place of `abandoned`, in that transaction. A project's cap (FS-301)
  is treated the same.
- **`acceptance.state`** is `accepted` from the accepting decision on, while `outcome` is null.
- **After a restart**: `acceptance::resume` discharges a job decided before the stop whose nodes
  after the result have all ended since (`Db::discharge_if_due`).
- **The receipt's `after`**: a failed node's `class` and `reason` from its last attempt's
  `attempt-ended`, else its `failed` node record; `[]` for a job not discharged.
- **Tests**: the tests' deadline step waits for `abandoned` or `discharged`; `n2` and `e1` are
  held at REPORTER gates; BS-462's failure is a JSON string for an object contract, BS-463's
  question an approval of `probe-acts`. No closed scenario had a node after its result.
- **Found by the build**, for the owner: a node after the result that also reads a node the
  decision cancelled can never start, and the job waits for it to its deadline (OPEN.md, OQ-47);
  a person's cancellation of an accepted job is `cancelled`, as FS-435 says, with no receipt.
- **Issue**: #192, closed by the owner's session.
- **CI**: PR #194's run on bba72b3 (page #1317) passing, 737 of 737; the coder's ten runs of each
  scenario on drome-ci-2, 10 of 10; `cargo test` passing with and without the seams. No crates
  added. `AREAS_BUILT` lists 5.16 (58 areas). Main's run on 42066b9 (page #1320) is shown
  failed with no result: the runner's connection to Gitea went silent after 20:50:53 UTC and
  Gitea's sweep stopped the task at 21:05 as a zombie. The report the job uploaded at 20:59, kept
  in Gitea's artifact store, holds 737 of 737 scenarios passed, and `check_coverage.py` on
  42066b9's tree passes on it, FS-507 and FS-508 passed, the gate holding; the owner closed the
  area on it, 2026-10-28. homelab's drome rebuilt from 42066b9, 58 areas.

## drome's API, for fixes-7

fixes-7 gathers what one session found, as the owner asked on 2026-10-28: F23 from example 07
(issue #190, a bug), OQ-47 from area 5.16's build, and OQ-48 from example 06's F19 (issue #191);
one tests PR and one build PR for all of them.

**Meets** FS-509, FS-510, FS-511 and FS-507 as amended.

### What changes

- **A catalogue entry's labels** (FS-509): the `catalogue` record's `labels`, written `{}` until
  now, are `{"confidentiality": {"level", "principal"}, "use", "integrity"}`, as
  `GET /v0/artifacts/<digest>/labels` gives them: for a model request or a tool call, drome's own
  tools included, the attempt's labels at the call's settlement ("What an attempt has read", area
  2.5); for a notification, its question's (FS-223); for a call drome makes for a node at no
  attempt's request, such as a staleness or growth record's, the labels of the node's latest
  attempt, or public, no restriction, trusted if it has none. Erasure's first rule ("an entry
  private to the principal", area 6.5) then finds what it now finds through the call's other
  records; nothing else reads the entry's labels. Entries written before this build keep `{}`.
- **What the decision spares** (FS-507, OQ-47): "drome's API, from area 5.16", "The decision is
  unchanged": an accept cancels every running node that is neither after the result nor
  upstream, through `inputs`, a fuse's `of` or `carriesOut`, of a node after it. A node it spares
  runs on as any node does, and a node after the result starts once all its inputs are published.
  The job's deadline and cost cap cancel a spared node that has not ended along with the nodes
  after the result (`cancelledBy` as there); the receipt's `after` lists only the nodes after the
  result.
- **`toolCalls`** (FS-510, OQ-48): a Model's `spec.toolCalls`, default `true` (SCHEMA.yaml).
  `false`:
  - every request to it, step requests, summaries and a judge's included, is sent with no `tools`
    and no `tool_choice` member; its messages are unchanged, and none of drome's own tools is
    described to it;
  - admission refuses a job, reason `no-tool-calls`, naming the node, the Model and the field,
    where the Model is the node's `model` or in its `recovery.capability.pool`, and the node has
    `tools`, or declares `appendsTo`, `exportsTo`, `registers`, `grows` or an `agora`, the first
    of these in that order; and at run time drome never chooses such a Model for such a node
    (FS-311's rule);
  - a call such a model makes anyway, in text, is not a call: its answer is its output.
- **The skill** (FS-511): drome-add-model's hello step adds a line, for a hello that fails with a
  refusal naming tool choice or tool calls, that the server serves no tool calls and the Model
  declares `toolCalls: false`, for nodes that only answer in text; the skill's version is raised,
  and its files' digests change.

### For the test session

- **BS-464's calls**: `n1`'s model request and its call of `probe-reads`; "the use restrictions
  and integrity of its attempt at that call" are those of the attempt's labels recomputed from its
  `read` records up to the call's settlement.
- **BS-465** uses area 5.16's Background, with `e1` reading both `p1` and `n2`; "`n2` runs to its
  end" releases `n2`'s gate.
- **BS-466's "registered without tool calls"** is the test model's Model declaring
  `toolCalls: false`; "carries tools or a tool choice" is either member present in a request's
  body, empty or not.
- **BS-467's "appends to"** makes `n1` an effect node declaring `appendsTo: ds-history`; the
  reason is read as area 5.1's refusals are.
- **Closed scenarios** that read a catalogue entry's `labels` as `{}`: the test session finds any
  and says so.

### As built in fixes-7

PRs #195 (tests) and #196 (build), 2026-10-28, where this section left it to the code; the owner
merged the build with these choices, 2026-10-28:

- **A catalogue entry's labels** are filled in by the log's own append (`db.rs`), in the
  transaction that holds the call's settlement, from `texts::catalogue_labels`; the five places
  that write a `catalogue` record still pass `{}`, and an entry given labels keeps them. A tool
  call's entry is appended before its settlement, so it does not count its own result.
- **What the decision spares**: `acceptance::spared_of` walks upstream from the nodes after the
  result and stops at the result, so what only the result read is still cancelled at the decision;
  `bounded_of`, the nodes after the result and those spared, is what the deadline and cost cap
  cancel.
- **`toolCalls: false`**: `tools` and `tool_choice` are removed at the gateway (`for_model`, in
  `request_on`), after the body is built and before its intent records it, so a rebuild matches
  byte for byte (FS-62). Admission's reason is
  `/spec/nodes/<i>/<field>: no-tool-calls: <node> needs a tool call, declaring <field>, and the
  Model <model@v> declares toolCalls false: its server serves no tool calls`, one per such Model.
  At run time such a Model is taken out of the pool of a node that needs a tool call, rather than
  marked unplaced. `drome.manifests` in the Python client allows the field.
- **The skill**: corrected from "What changes" above, which said its version is raised. The skill
  has no version: its entry in `GET /v0/skills` carries each file's digest and size, and those
  change. Step 7 gains the line for a refusal naming tool choice or tool calls, and step 5 a
  bullet pointing to it. The project's installed copy (`.claude/skills/drome-add-model`) refreshed
  from drome's, sha256 6ad87d3f….
- **Tests**: BS-465 lets `n2` go once the acceptance decision is recorded, so that it is still
  running when `p1` passes; "`…` runs to its end" hands such a node to area 5.16's support. No
  closed scenario read a catalogue entry's labels as `{}`.
- **Issues**: #190 and #191, closed by the build's merge.
- **CI**: PR #196's run on 055f559 (page #1327) passing, 744 of 744; the coder's ten runs of each
  new scenario on drome-ci-2, 10 of 10; `cargo test` passing with and without the seams. No crates
  added. Main's run on bc83f9e (page #1330): passing, 744 of 744, the gate holding. homelab's drome rebuilt from bc83f9e, 58 areas.

## drome's API, from area 5.17

What area 5.17's tests need, specified before its test session. Decided by the owner, 2026-10-30
(OPEN.md, OQ-49; issue #198), every recommendation taken, choice 5 the owner's own addition: a
second client skill, `drome-create-job`, and the two reads of what a project holds that it needs.

**Meets** 5.17: FS-512 to FS-517. `GET /v0/build` lists `5.17`. SCHEMA.yaml is unchanged.

### The API

| Request | Client | What drome does |
|---|---|---|
| `GET /v0/objects?kind=<k>&project=<p>` | `objects(kind=None, project=None)` | Answers `{"objects": [{"kind", "name", "project", "version"}]}`: every object registered in the project, in `shared` and in `drome` (the built-in objects, as `GET /v0/objects/Check/drome/nonempty` reads one, area 8.3), one entry per kind, name and project at its newest version, ordered by kind, then name, then project, each compared byte by byte. A name held in the project and in `shared` has an entry for each. `kind`, when given, keeps that kind alone. No entry holds a spec. Any member of the project |
| `GET /v0/objects/<kind>/<name>?version=<n>&project=<p>` | `object(kind, name, version=None, project=None)` | Unchanged ("Registering a Check", area 6.1, area 8.3); the client gains `project`, sent as `?project=` when given |

- **The project** of a list is `project`, or the caller's only project when none is named, as
  `approve`'s is (area 5.9).
- **Refusals**, the list recording and answering nothing else: 422 `refused` with
  `project-required` for a caller of several projects naming none; 403 `refused` with
  `other-project: <p>` for a project the caller is not a member of, as a Schedule's cancel answers
  (area 5.12); 422 `refused` with `bad-kind: <k>` for a kind outside SCHEMA.yaml's manifest kinds.
  Their order: `bad-kind`, then `project-required`, then `other-project`.
- **The routes do not collide**: `GET /v0/objects` with no further segment is the list; the reads
  of one object keep `/v0/objects/<kind>/<name>` and `/v0/objects/<kind>/<project>/<name>`.

### Where the skill lives

- **In the binary**: `code/crates/drome/skills/drome-create-job/SKILL.md`, included at compile
  time beside `drome-add-model`, its entry computed from the included bytes when drome starts, as
  area 5.10's is. `GET /v0/skills` answers both entries, `drome-add-model` first. The build session
  writes the text; FS-512 to FS-514 test it, the run of step 5 (code/PLAN.md) shows it works, and
  the owner reviews it in the build PR.
- **What the text does**, from OQ-49:
  - It reads what the project holds with `objects`, and each Model and Check it may use with
    `object`: a Model's `outside`, `toolCalls`, context window and price, a Check's purpose. It
    makes no Model, Check, Tool, Dataset or Schedule: a model the project lacks is
    `drome-add-model`'s, and the rest stay with the person (1a).
  - It asks the person what they want in plain words, one question at a time where an answer
    changes the next, until it can write one Job: a single node, or a graph of nodes and edges.
  - It writes as little as drome's defaults allow (area 8.3; test/examples/01-hello/minimal.yaml):
    nodes, models, tasks and a budget. It adds an output contract, a Check, a recovery pool or an
    approval only where the goal asks for one, each with a YAML comment saying why. A node that
    needs a tool call is given no Model declaring `toolCalls: false` (FS-510). An outside Model not
    yet approved for the project is named to the person before the job, as `drome-add-model`
    approves one. The budget fits the priced models it names (7a).
  - **Before it runs**: it writes the manifest under `drome/jobs/`, as `<name>.yaml`, unless the
    person chooses another path, shows the person the manifest, its `costCapUsd` and its
    `deadlineSeconds`, and applies it with `apply` only on the person's yes. A refusal at `apply`
    is told to the person with its reasons, and the file corrected with them (4a, 6a).
  - **While it runs**: the MCP server has no push (area 5.7), so the session reads in turn, until
    the job has an outcome: `view` with `show` `status`; `inbox` after the last entry it has seen,
    with a short wait; and `messages` of each conversation a node of the job joins, after the last
    message it has seen, with a short wait. It relays each new question offered to the person, with
    what is needed and its options, and each new message, signed as drome signs it (FS-456). It
    answers a question with `answer` only with the person's own answer, and joins or posts with
    `join` and `post`, `as` `owner`, only when the person says so, with their words unchanged; it
    holds FS-475's two sentences (5a).
  - At the outcome it reads `view`'s `result` and `report` and tells the person the result, or why
    the job failed, in plain words.
  - Its headings include "What this skill uses", "Before it runs" and "While it runs" (below, "For
    the test session").

### The surfaces

- **The CLI** gains `drome objects [--kind <k>] [--project <p>]` and `drome object <kind> <name>
  [<version>] [--project <p>]`, each printing the API's JSON and exiting as the others do (area
  5.1), a refusal exiting 1. The usage text names both.
- **The MCP server** gains the tools `objects`, taking optionally `kind` and `project`, and
  `object`, taking `kind` and `name` and optionally `version`, an integer, and `project`. A refusal
  is the API's body in the result's text with `isError` true. `resources/list` lists the files of
  both client skills. Its `instructions` name `skill://drome-add-model/SKILL.md` and
  `skill://drome-create-job/SKILL.md`, and say the rest as area 5.10 says it.
- **The tool descriptions**: `objects` says it lists the objects the caller's project can use,
  with their newest versions and no spec; `object` that it reads one as registered, a Secret
  without its value.

### For the test session

- **"Holds the Model"** registers a Model of the test model's server (test/doubles/tm.py) in that
  project, at the versions named; **"the Check"** registers a Check that passes every output, as
  area 5.16's `chk-accept` does.
- **"Each entry holds exactly …, ordered by …"**: each entry's keys are exactly those four, and the
  list equals itself sorted by kind, then name, then project.
- **"The API's answer to the same list"** and **"the API's read of it"** are made directly by the
  client's `_json`, so they do not go through `objects` or `object`. "Equals" compares the parsed
  JSON.
- **"The objects of "pa""**: what FS-515 lists for a member of `pa`, the answer holding `tm` and
  `c1` of `pa`.
- **"Its text under "X""**: the lines of `SKILL.md` after the level-2 heading `## X` up to the next
  level-2 heading. **"Holds a line with "a" and "b""**: one of those lines contains both.
  **"Holds the sentence"**: contains it byte for byte.
- **"What this skill uses"** (BS-471) is read as for BS-379 ("drome's API, from area 5.10").

### As built in area 5.17

PRs #199 and #200 (tests) and #201 (build), 2026-10-30, where this section left it to the code;
the owner merged the build with these choices, 2026-10-30:

- **Built-in Checks in a list**: both, `drome/nonempty` and `drome/json`, in every list with no
  kind and in a list of kind `Check` (`defaults::BUILT_IN_CHECKS`).
- **A project that does not exist** is refused `other-project`, as one the caller is not a member
  of, so a list does not tell which projects exist.
- **Refusal statuses**: `bad-kind` 422, `project-required` 422, `other-project` 403, each
  `refused`.
- **How it is built**: the list is one query, `db::newest_in`, the newest version per kind, name
  and project; the kinds a list may name are `admission::MANIFEST_KINDS`, which admission's own
  check now uses too; the order compares the bytes of kind, then name, then project.
- **The skill's text** is the build session's, reviewed by the owner in PR #201:
  `code/crates/drome/skills/drome-create-job/SKILL.md`, 8786 B, sha256 15e669c1….
- **Tests**: the step `"member-1" is a member of "pa" alone` also declares `default` with the
  owner alone (#200): while `default` was undeclared, area 6.1 made member-1, in the group
  `drome`, a member of `default` too, and the list asked for a project (BS-473, BS-474 and BS-475
  row 2). Found by the build session; specs and code unchanged for it.
- **Issue**: #198, closed by the build's merge.
- **CI**: PR #201's run on 56b5797 (page #1344) passing, 768 of 768, FS-512 to FS-517 passed; the
  coder's ten runs of each scenario and row on drome-ci-2, 10 of 10; `cargo test` passing with
  and without the seams. No crates added. `AREAS_BUILT` lists 5.17 (59 areas). Main's run on
  a275590 (page #1347) passing, the gate holding. homelab's drome rebuilt from a275590.
- **The run** (code/PLAN.md, step 5): `test/examples/08-create-job/runs/2026-10-30-home-server-name.md`.
  A fresh session installed the skill from the MCP server (digest equal to the entry's), made a
  four-node job from the owner's goal in three questions, applied it on the owner's yes (admitted
  at once), relayed the conversation's seven messages, and told the outcome. No question was
  raised, so relaying and answering one was not shown; the skill reads no result's text (F26) and
  `messages` gives no tag to sign with (F27), both for the owner.

## drome's API, from area 4.8

What area 4.8's tests need, specified before its test session. Decided by the owner, 2026-10-30
(OPEN.md, OQ-50; issue #202), every recommendation taken, `response` the owner's own name: a
node asks the session, or the owner, through the call that ends its attempt; the inbox is read
with `requests` and a question answered with `response`, on every surface.

**Meets** 4.8: FS-518 to FS-530; FS-93, FS-95, FS-213, FS-218, FS-382, FS-472, FS-513 and FS-514
as amended. `GET /v0/build` lists `4.8`. SCHEMA.yaml is unchanged: `questions.agentSeconds` and
the block limit are the policy's already.

### What is renamed

The earlier sections keep the names as they were built; from 4.8 these hold, and the old names
are gone, with no alias.

| Was | Is |
|---|---|
| drome's tool `drome_fail` (agents and programs, area 1.5) | `drome_end`, the same arguments, with the class `request` (below) |
| `GET /v0/inbox`, client `inbox()`, MCP tool `inbox`, `drome inbox` | `GET /v0/requests`, `requests()`, `requests`, `drome requests` |
| `POST /v0/jobs/<job>/questions/<question>/answer`, client `answer()`, MCP tool `answer`, `drome answer` | `POST /v0/jobs/<job>/questions/<question>/response`, `response()`, `response`, `drome response` |

The body of `…/response` is `{"response", "note"?, "as"?}`, where `…/answer`'s was `{"answer",
"note"?}`. A policy's `notify: inbox`, the reserved Tool name `inbox` (FS-425) and the record
`notified` with `channel: "inbox"` are unchanged. A request to an old route is 404 `not-found`;
an MCP call to an old tool is the MCP error for an unknown tool.

### Raising a request

- **`drome_end`** takes `{"class", "reason", "options"?, "to"?, "expects"?}`. With `class`
  `request`, `to` is required and is `session` or `owner`; `expects`, optional, is a JSON Schema
  (draft 2020-12, as SCHEMA.yaml's) that drome compiles when the call is made. Answered as a tool
  error `{"error": {"code": "bad-arguments", "field": <the field>}}`, the attempt going on: `to`
  missing or not one of the two, `to` or `expects` with another class, an `expects` that does
  not compile. `class-not-allowed` (FS-382) is unchanged for the classes drome observes.
- **The attempt ends `blocked`**, its ending record `{"outcome": "blocked", "request":
  <question id>}` with no `class` and no `source`. Retries, escalations and the models that
  failed `capability` count nothing of it ("Counting recovery", area 1.5); the block limit counts
  it as every question.
- **The question** is `<attempt>-q`, as a failure's is, with `raisedBy: "request"`, `to`,
  `expects` (or null), and `needed` the reason, `options` the call's. Its route is `to`'s: for
  `session`, an offer to the session, then, after `questions.agentSeconds` on the durable clock,
  one to the owner; for `owner`, an offer to the owner alone. A request at the node's block limit
  is offered to the owner alone (FS-117). Deadlines and expiry are as for any question (area 4.3).
- **Offers** gain `to`: `"session"` or `"owner"` for a request's, `"person"`, `"resolver"` or
  `"scheduler"` as before for the others. An offer to the session or the owner under the channel
  `inbox` appends its `notified` record, as a person's does (area 4.6); the session's entry leaves
  the inbox when the offer passes to the owner.

### Reading the requests

| Request | Client | What drome does |
|---|---|---|
| `GET /v0/requests?after=<seq>&wait=<seconds>&as=<who>` | `requests(after=None, wait=None, as_=None)` | `inbox`'s answer (area 4.6), each entry gaining `to` and `expects`. `as` `session`: the entries offered to the session; `owner`: those offered to a person the caller may answer as, the owner's included; absent: both. Any other `as` 400 `{"error": "bad-as"}` |

The session's entries are read only with the owner's credentials (FS-464's rule), whatever the
surface; anyone else reads no entry offered to the session.

### Responding

| Request | Client | What drome does |
|---|---|---|
| `POST /v0/jobs/<job>/questions/<question>/response` `{"response", "note"?, "as"?}` | `response(job, question, response, note=None, as_=None)` | As `…/answer` did (areas 4.2, 1.5), with `as`: absent, `session` when marked `mcp` and `owner` otherwise, as a post's (area 9.4) |

- **As the session**: accepted only for a request whose current offer is the session's, from the
  owner's credentials; recorded `by` `{"kind": "session", "identity": <the owner>}`, with
  `surface`. Refused, recording nothing: 403 `reserved-for-person` for a question that is not a
  request, 403 `not-offered` for a request offered to the owner.
- **As the owner**: `by` `{"kind": "person", "identity": <the owner>}`, as before, with `surface`;
  the owner may respond to any question they may answer, a request offered to the session
  included, which ends its route.
- **Refusals and their order**, each recording nothing: 400 `bad-as`; 409 `not-current`; 409
  `answered`; 403 `not-an-answerer`, `reserved-for-person` or `not-offered`; 413
  `{"error": "response-too-long", "bytes", "limit"}` past the project's policy's spill limit, over the response's
  UTF-8 bytes (FS-407's limit); 422 `{"error": "bad-response", "detail"}` for a request with
  `expects` whose response does not parse as JSON or does not validate.
- **What the next attempt reads** is as before: `drome: your node asked: … The answer: …`, with
  the response as the answer, recorded as a `read` of it. A response of the session is labelled
  `untrusted` on that read, so the attempt's output takes `untrusted` (area 2.5); the owner's
  carries no label of its own.

### A message's tag

| Request | Client | What drome does |
|---|---|---|
| `GET /v0/conversations/<name>/messages?after=<seq>&wait=<seconds>` | `messages(name, after=0, wait=None)` | As in 9.3, each message gaining `tag`, a string: the tag a push made at the read signs it with (FS-456, FS-457, FS-466, FS-467), without its brackets, e.g. `tm`, `tm n5`, `owner`, `owner n1`, `session`. An erased message keeps its `tag` (FS-530) |

The CLI's `drome messages` and the MCP tool `messages` print and answer the API's messages, so
they carry `tag` with nothing more. From example 08's F27 (test/examples/FINDINGS.md).

### The report and the receipt

- **The report's `questions`** (area 5.7) gain `to`, null for a question that is not a request,
  and `respondedBy`, `{"as": "session" | "owner" | "person" | "resolver" | "scheduler",
  "surface"}` or null while open.
- **The receipt** (area 5.6) gains `requests`, `[{"node", "question", "to", "respondedBy"}]`: each
  request whose response was read by an attempt on the result's lineage, in the order raised. A
  response adds no spend: `behind.spend` counts model calls and compute as before.

### The surfaces

- **The MCP server**: `requests` (`after`, `wait`, `as`) and `response` (`job`, `question`,
  `response`, `note`, `as`) replace `inbox` and `answer`. `response`'s description holds FS-475's
  sentence `Use as owner only when the owner has said so in chat.` and `With as owner, respond
  only with the owner's own words, unchanged.` (FS-528).
- **The CLI**: `drome requests [--after <seq>] [--wait <seconds>] [--as session|owner]` and
  `drome response <job> <question> <response> [--note <text>] [--as owner|session]` replace
  `drome inbox` and `drome answer`; each prints the API's answer and exits as before.
- **The unit protocol**: a program ends itself with `{"tool": "drome_end", "arguments": {...}}`
  on `POST /v1/tool/call`, as it did with `drome_fail`.
- **The skills**: `drome-add-model`'s and `drome-create-job`'s texts name `requests` and
  `response` where they named `inbox` and `answer`; `drome-create-job` gains the heading
  "Requests to the session" (FS-529). Under it the build session writes how the session meets a
  request offered to it: it reads the request's `needed` and `expects`, finds the answer in the
  person's project, responds as the session, and tells the person what it sent; a request
  offered to the owner is relayed to the person as any question is (FS-514). From example 08's
  findings (F26, F27): `drome-create-job` relays each message as `[<tag>] <text>`, with the
  message's `tag` (FS-530), and gains the heading "At the outcome", which reads the result's
  text with `artifact` and the digest `view`'s `result` gives, `artifact` listed under "What this
  skill uses" (FS-513, FS-514). Both entries' digests change.

### For the test session

- **Closed scenarios that change**: BS-57, BS-59, BS-70 and BS-316 (area 1.5) and BS-455, BS-456
  and BS-457 (area 4.7) name drome's tool `"end"` where they named `"fail"`; BS-471 and BS-472
  (area 5.17) name `requests` and `response`, and from F26 and F27 BS-471 lists `artifact` and
  BS-472 reads `tag` and "At the outcome". Their features are regenerated; their step
  definitions take the tool's name as a value, so they change only where they spell a wire name.
  Area 4.6's "reads the inbox" and 4.2's and 9.3's "answers" are step definitions over
  `requests()` and `response()` from 4.8, their scenarios unchanged.
- **"The session"** is the owner's MCP client, as in 9.3; "the session reads the requests as the
  session" is the MCP tool `requests` with `as` `session`, and "`owner` reads … as the owner" the
  client's `requests(as_="owner")`. "Through the API" is a raw request; "through the Python
  client" is `requests()` or `response()`, so both record the surface `api`.
- **"Raises a request to the session"**: the node's test model responds with a call to
  `drome_end` with class `request`, `to` `session` and a reason, then the test waits for the
  node's state `blocked`. "Responds to the request of n1" is `response` on its question.
- **"Is offered … when it is raised"**: the offer's time equals the question's raising time on the
  test clock. **"No attempt of the resolver is recorded"**: no attempt for the resolver's node in
  `j1`'s log.
- **The spill limit** is `default`'s Project policy's, as in area 9.3.
- **BS-488's labels** are read as area 2.5's scenarios read an output's labels.
- **BS-492**: `j2` is a second job beside the Background's `j1`, its nodes on `tm` and `m1` as
  area 9.2's BS-399 places them; "read through the Python client" is `messages()`, "through the
  API" a raw request. "Gives … the tag" compares the message's `tag` field.

### As built in area 4.8

PRs #203 (tests) and #204 (build), 2026-10-31, where this section left it to the code; the owner
merged the build as it came:

- **Where it lives**: `requests.rs`: checking `to` and `expects`, raising the question, checking a
  response's form, who responded, and the requests on a result's lineage.
- **An append is one moment**: every record of one log append carries the same `at`
  (`db::append_in`). Before, each record took its own time, and storing the question's written
  text put about 10 ms between a question and its offer, so "offered when it is raised" (FS-520)
  could not hold. It reaches every area; the whole suite passes with it.
- **The offer**: a request is offered in the append that raises it (`questions::first_offer`), to
  the first step of its route; the router offers the later steps as before. The session's turn
  ends as the scheduling agent's does: after `questions.agentSeconds` on the durable clock, a
  `declined` record `by` `timeout`, and the owner offered it in the same append.
- **The question's record**: `to` is what the node asked, even when the block limit routes it to
  the owner alone; `addressedTo` is the route's first step; `why` is `<node> asks the <to>`;
  `needed` the call's reason. Under a Tool channel an offer to the owner is notified as a
  person's is; one to the session is not, since the session reads the requests.
- **Who responds and reads**: as the session, only the owner's credentials (otherwise 403
  `not-an-answerer`); as the owner, the owner or an approver the policy names. The session's
  entries are read by the owner alone. `as` passes from the MCP server and the CLI to the API
  unchanged, which refuses a bad one 400 `bad-as`; left out, a response is the session's when
  marked `mcp`, the owner's otherwise, and a read gives both.
- **A response's form**: `response-too-long` measures the response's UTF-8 bytes (a JSON value's
  canonical form) and applies only where the project's policy declares a spill limit, as a post's
  does; for `bad-response` a string is parsed as JSON text, a JSON value validated as it is.
- **Untrusted**: the session's response is labelled `untrusted` (`texts::labels_in`), and the
  attempt it starts reads it as a `read` of kind `response`, which counts toward the attempt's
  labels; a person's is still read as `answer`, which does not.
- **The report and the receipt**: the answer record gains a top-level `surface`; `respondedBy.as`
  is `owner` for a person's response to a request, otherwise the answer's kind; the receipt's
  `requests` lists each request whose response started an attempt on the result's lineage, in the
  order raised.
- **FS-95**: an `end` with `request` beside a call the loop detector stops loses, recorded among
  the overruled classes as `{"class": "request", "source": "task"}`.
- **The skills' texts** are the build session's, reviewed by the owner in PR #204:
  drome-create-job gains "Requests to the session" and "At the outcome", lists `artifact`,
  `requests` and `response`, and relays each message as `[<tag>] <text>` (10650 B, sha256
  cceef24c…); drome-add-model names `requests` and `response` (8075 B, sha256 4590c38a…). The
  skill does not yet say how to word a node's task so that it asks the owner rather than the
  session; left for the run to show.
- **Issue**: #202, closed by the build's merge.
- **CI**: PR #203's run (page #1349) 766 of 803, the 37 red being area 4.8's rows and BS-471 and
  BS-472, merged red on the owner's say; PR #204's run on af321d4 (page #1354) passing, 803 of
  803, FS-518 to FS-530 passed, the gate holding; the coder's ten runs of each scenario and row on
  drome-ci-2, 10 of 10; `cargo test` 321 without the seams, 328 with them. No crates added.
  `AREAS_BUILT` lists 4.8 (60 areas). The merge, 9e14f0d, has af321d4's tree; its spec checks
  passed (page #1358), its Linux run (page #1357) queued while both runners were down.
  homelab's drome rebuilt from 9e14f0d, 2026-10-31.
- **The run** (code/PLAN.md, step 5):
  `test/examples/09-request-to-session/runs/2026-10-31-release-note.md`, 2026-10-31, from a fresh
  session: job jc6f13edc94bc on `qwen35-4b-homelab` asked the session with `drome_end` class
  `request`, `to` `session`, for the commit of `specs-1.11-v1` and area 1.11's title; the session
  responded through `mcp`; the next attempt, on the same model, gave a note naming both, labelled
  `untrusted`; report and receipt name the session. The model left `expects` out, so
  `bad-response` was not shown live (BS-487 shows it). test/GATE gains 4.8.

## drome's API, for fixes-8

fixes-8 gathers the two spec defects examples 07 and 10 left, as the owner asked on 2026-10-28:
F25 (issue #197) and F29 (issue #209), decided by the owner on 2026-10-31; one tests PR and one
build PR for both.

**Meets** FS-509, FS-486 and FS-435 as corrected.

### What changes

- **A call's catalogue entry counts its own result** (FS-509, #197): the labels of the attempt
  are taken with the call's result counted as read, so the entry of a request to an outside model
  carries `outside-provenance` (FS-307). "As built in fixes-7" said a tool call's entry did not
  count its own result; it now does.
- **`cancel` of a job that has an outcome** (FS-486, #209): `POST /v0/jobs/<job>/cancel` answers
  409 `{"error": "finished"}` and appends nothing, as `suspend` and `resume` do (FS-498); the CLI,
  the MCP tool and the client pass the refusal on.
- **An abandoned or failed job ends its nodes** (FS-435, #209): every node not yet ended —
  running, blocked, or admitted and waiting — is recorded `cancelled` when the job is recorded
  `abandoned` or `failed`, as a cancellation records them, and its attempts still running end.

### As built in fixes-8

PRs #210 (tests) and #211 (build), 2026-10-31, where this section left it to the code; the owner
merged the build with these choices, 2026-10-31:

- **The entry's labels**: `db.rs`'s append, filling an entry given `{}`, passes
  `texts::catalogue_labels` the digests of the call's own result in the same append (a
  `settlement`'s `output`, a `response`'s `content`) besides those the log already holds for the
  call. A notification's entry still takes its question's labels alone.
- **The refusal** uses the `not_finished` check `suspend` and `resume` use, so a second cancel of
  a cancelled job is refused `finished` too, where it answered `{"cancelled": true}` again:
  a cancelled job has an outcome (FS-491).
- **"Not yet ended"** is the cancellation's own set (`cancellation::ENDED`: `success`, `failed`,
  `cancelled`, `unknown`), so the stopper and a cancellation agree; a `stale` node, waiting to be
  re-derived, is cancelled too. `jobs_to_stop` picks up an abandoned or failed job with such a
  node, so the stopper ends them right after the outcome and again after a restart. The nodes
  after an accepted result (5.16, FS-507) are unchanged.
- **Tests**: BS-506's cancel step first runs to its end a job a Given described as ended; a node
  blocked on a person's question is an effect agent whose approval of `probe-acts` nobody gives,
  as in 5.16; BS-508's `n1` fails `policy` on a test model of its own whose server answers 404, as
  BS-393's chain node does. `wait_blocked` moved to `support/after.py`, unchanged.
- **Issues**: #197 and #209, closed by the build's merge.
- **CI**: PR #210's run (page #1376) 504 of 508, the 4 red being BS-505 to BS-508, merged red;
  PR #211's run on 21eef50 (page #1381) passing, 508 of 508, the gate holding; the coder's ten
  runs of areas 5.4, 5.12 and 6.2 on drome-ci-2, 10 of 10; `cargo test` 332 without the seams,
  339 with them. No crates added; `AREAS_BUILT` unchanged. Main's run on the merge,
  7aa9af3 (page #1384): passing, 508 of 508, the gate holding. homelab's drome rebuilt from
  7aa9af3 and restarted, 61 areas, 2026-10-31.

## drome's API, from area 5.18

What area 5.18's tests need, specified before its test session. Decided by the owner, 2026-11-02
(OPEN.md, OQ-52), every recommendation taken: a third client skill, `drome-schedule-job`. drome
gains no route, command or tool; every operation the skill uses exists (areas 5.8, 5.11, 5.12).

**Meets** 5.18: FS-542 to FS-545. `GET /v0/build` lists `5.18`. SCHEMA.yaml is unchanged.

### Where the skill lives

- **In the binary**: `code/crates/drome/skills/drome-schedule-job/SKILL.md`, included at compile
  time beside the other two, its entry computed from the included bytes when drome starts, as area
  5.10's is. `GET /v0/skills` answers the three entries, `drome-add-model`, `drome-create-job`,
  `drome-schedule-job`, in that order. The build session writes the text; FS-542 to FS-545 test it,
  the run of step 5 (code/PLAN.md) shows it works, and the owner reviews it in the build PR.
- **What the text does**, from OQ-52:
  - **Its job** (3a): a job file under `drome/jobs/` that has run once to an outcome the person
    accepted. With none, the session makes and runs one first by following `drome-create-job`,
    and schedules that file's `spec` as the Schedule's `job`. A Schedule's job must hold a
    `budget` at registration (FS-489); drome's defaults complete the rest at each firing (FS-490).
  - **The trigger** (4a): the person says the time in words; the session asks their time zone,
    never assumes it, and writes `trigger: { cron, timeZone }` with an IANA zone (FS-290), or
    `trigger: { manual: true }` for a Schedule fired only by hand. drome's read of a Schedule gives
    no due times, so the session works out the next three itself from the cron and zone and says
    them to the person in words, in the person's zone; the first firing (below) is the check.
  - **The spend** (5a): each job's `costCapUsd`, the firings that fall in a period, and the period
    cap, `budget: { perPeriodUsd, periodSeconds }` (FS-294), proposed to fit the firings expected
    and no more. `overlap` and `missed` are written only where the person wants other than `skip`
    and running the latest missed firing within 86,400 s, each with a YAML comment saying why.
  - **Before it is applied** (6a): the manifest under `drome/schedules/`, as `<name>.yaml`, unless
    the person chooses another path; shown with its trigger in words and the next three due times,
    its spend, and every outside Model its job names; applied with `apply` only on the person's
    yes. A refusal is told to the person with its reasons and the file corrected with them. A name
    of a cancelled Schedule is refused (FS-484), so a new Schedule takes a new name; a changed
    Schedule takes the next `metadata.version`.
  - **After it is applied** (6a): the session reads the Schedule with `view`, `schedule`, `after`
    the last firing seen and `wait` (at most 300 s, FS-481), until its first firing is recorded;
    a manual Schedule is fired once with `fire`, on the person's yes. It then follows that
    firing's job, `<schedule>-<n>`, as `drome-create-job` follows a job: `view`, `requests`,
    `messages`, relaying with the person's words alone, FS-475's two sentences held. A firing
    recorded `skipped` or `missed` is told to the person with its reason (FS-293). A Schedule the
    scheduling agent declares waits for a person's approval (FS-295); one the session applies is
    the owner's, as the MCP server runs as the user who starts it (FS-437), so it names no
    `approve`.
  - **Pausing and ending it** (1a, 7a): on the person's words, `suspend` and `resume` (FS-482);
    `cancel` with `schedule` only on the person's explicit yes, after saying that it ends the
    Schedule for good, that its name is not used again (FS-484) and that a job already running
    runs on (FS-483). Suspension is offered as the pause that can be undone.
  - Its headings include "Before it is applied", "After it is applied", "Pausing and ending it" and
    "What this skill uses".

### The surfaces

- **The MCP server**: `resources/list` lists the files of the three client skills; its
  `instructions` name `skill://drome-add-model/SKILL.md`, `skill://drome-create-job/SKILL.md` and
  `skill://drome-schedule-job/SKILL.md`, and say the rest as area 5.10 says it. The tool `skills`
  answers the three entries. No tool is added.
- **The CLI**: `drome skill get drome-schedule-job` writes its folder as a tar, as for the others
  (FS-444). No command is added.

### For the test session

- **The steps with three names** (BS-510) are the two-name steps of BS-470 with a third name; each
  name is checked as there.
- **"Its text under "X""**, **"holds a line with"**, **"holds the sentence"** and **"What this
  skill uses"** are read as in area 5.17.

### As built in area 5.18

PRs #212 (tests) and #213 (build), 2026-11-02, where this section left it to the code; the owner
merged the build with these choices, 2026-11-02:

- **The skill's text** is the build session's, reviewed by the owner in PR #213:
  `code/crates/drome/skills/drome-schedule-job/SKILL.md`, 11239 B, sha256 7c70c738…. Its
  headings: "1. Find the job it runs", "2. Ask when it runs", "3. Ask what it may spend", then the
  four the specs name. Asking the spend gives a worked example (a $0.02 job each weekday, a
  604,800 s period, $0.10 a period).
- **The Schedule's `job`** is the job file's `spec` as it is, nodes, `result` and `budget`; drome's
  defaults complete the rest (FS-489, FS-490).
- **The next three due times** are worked out by the session from the cron and zone, minding a
  change of daylight saving time.
- **"What this skill uses"** also names `artifact` and `drome view <name> --schedule`, beyond the
  eleven FS-543 requires.
- **The MCP server's instructions** name the three skills, drome-schedule-job "for scheduling a job
  and following, pausing and ending its Schedule".
- **Tests**: no new step module. BS-510's three-name steps and the two-name steps of BS-470 call
  the same helpers over any number of skills; `test/support/skills.py` maps drome-schedule-job to
  area 5.18 (#212). #212 also fixed a self-test stale since area 4.8.
- **Issue**: #214, closed with the run.
- **CI**: PR #213's run on 5d657e1 (page #1391) passing, 836 of 836, FS-542 to FS-545 passed; the
  coder's ten runs of areas 5.10, 5.17 and 5.18 on drome-ci-2, 10 of 10; `cargo test` passing with
  and without the seams (345 and 337). No crates added. `AREAS_BUILT` lists 5.18 (62 areas).
  Main's run on fd1186d (page #1394) passing, the gate holding. homelab's drome rebuilt from
  fd1186d.
- **The run** (code/PLAN.md, step 5):
  `test/examples/11-schedule-job/runs/2026-11-02-home-server-tips.md`. A fresh session installed
  the skill from the MCP server (digest equal to the entry's), had no job, so made and ran one
  first with drome-create-job and had its outcome accepted; asked the owner's time zone, said the
  cron back with the next three due times, which fired as said; showed the cap per job and per
  hour, and applied the Schedule on the owner's yes. Four firings ran, $0; one was recorded
  `skipped`, `suspended`, while suspended; resumed, then cancelled. The owner had given the yes to
  cancel in advance, so the session warned and did not ask again: asking and offering suspension
  instead were not shown. No finding.

## drome's API, from area 7.4

**Since batch academia-pin** (2026-12-03, OQ-79), what this section says of `academia train`, `academia pack` and the weights artifact's contents is academia's, restated in academia's own specs and its DESIGN.md, and drome holds no academia code. This section stays as the record of how it was built while academia lived in drome; drome's side now is in "As built in batch academia-pin".

What area 7.4's tests need, specified before its test session. Decided by the owner, 2026-11-02
(OPEN.md, OQ-53): academia is an image a program node runs, and a Check runs (1d); LoRA, merged
(2a); its examples from a declared Dataset (3a); a weights artifact holding a GGUF, registered
through area 7.2 (4a); trained on homelab's Arc GPU (5a); and shown by a run in which a small
model learns to write Job manifests and beats its base on Checks that validate them (6a).

**Meets** 7.4: FS-546 to FS-559. `GET /v0/build` lists `7.4`. SCHEMA.yaml: an input's `model`.

### A Model's weights as an input

- **Admission** rejects a `model` input on an agent node, `model-input-on-agent`, naming the node (FS-556); resolves `{model: <ref>}` to one version (FS-248); and rejects the job
  `model-has-no-weights`, naming the node and the Model, when that version has no `weights`
  (FS-547), or `weights-not-stored`, naming the node, the Model and the digest, when the store
  holds no artifact of that digest (FS-557). An unknown Model is rejected as any unknown
  reference is.
- **The `admitted` node** carries `models`: `[{"name", "version", "weights"}]`. A model input's
  `ready` entry is `{from, artifact, model}`, `model` as `<name>@<version>`, after the node inputs
  and the dataset inputs. `GET /v1/attempt` lists it among the inputs with its digest, as it does
  a dataset's items (FS-546).
- **Labels** (FS-548): the weights artifact's own labels, as stored with it — a registration's
  (FS-332), or an import's (FS-155) for weights the owner brought in through a Dataset — enter
  what the attempt has read, as for any input it is given.
- **Staleness**: a later version of the Model makes no reader stale, as an append makes none
  (FS-323).
- **A base model enters the store** through a Dataset import (area 2.5, `POST
  /v0/datasets/<name>/items`): the owner packs it with `academia pack`, imports the tar, and
  declares the Model's version 1 with that digest as `weights`, and with the `endpoint` that
  serves the same model, so the model is usable and comparable both. This adds no route. The
  Dataset declares the labels the base model has — `public` for an open model — since one
  declaring none gives the weights the most restrictive labels (FS-155), which then reach the
  trained model and every attempt that uses it (FS-548, FS-332, FS-333). Decided by the owner,
  2026-11-02, at the review of area 7.4.

### Artifacts of model size

FS-549: an artifact is never held whole in memory, on any path. An import, a read through a
unit's socket (`GET /v1/artifacts/<digest>`), an output (`POST /v1/output`, with
`Content-Length`) and a read through the API each stream: the store writes to a temporary file in
its own directory, hashing as it goes, and renames it to its digest once whole; a body cut short
stores nothing. The unit's memory limit (FS-340) therefore does not bound what it can emit. The
store keeps one copy per digest, so BS-518's output, equal to its input, takes no second 16 GiB.
The test session confirms drome-ci has 40 GiB free before BS-518 and says so in its PR.

### academia

**Where it lives**: `code/academia/`, Python 3.12, its own package, built by the build session
into the image `academia:<version>` from `code/academia/Containerfile`. The image holds PyTorch
with Intel's XPU backend and Intel's GPU user space (Level Zero and the compute runtime),
Transformers, PEFT, llama.cpp's `convert_hf_to_gguf.py` and `llama-quantize`, llama.cpp's
completion built for the CPU, `jsonschema`, and a copy of `specs/SCHEMA.yaml` taken when it is
built. The image is imported into drome's containerd namespace on drome-ci and on homelab, as the
agent's image is, and never fetched; its digest is what the node records (FS-252). How drome
makes sure an image's GPU user space works with a host's kernel driver was open (OPEN.md, OQ-55) until area 7.6, which proves each image on each host's GPU before using it; one image per GPU vendor is OQ-58.

**`academia pack <hf-dir> <out.tar>`** (FS-550), run by the owner outside drome as well as in a
unit: writes `hf/` (the directory's `config.json`, `*.safetensors`, tokenizer files and
`generation_config.json` when present), `model.gguf` converted at `--gguf-type`, default `q8_0`,
and `academia.json`: `{"academia", "made": "pack", "base": null, "ggufType"}`. A tokenizer with
no `chat_template` exits 1, `no chat template in <file>`, before anything is written (FS-558).

**`academia train`** (FS-551 to FS-554), in a program node's unit. It speaks the unit protocol
alone: `GET /v1/attempt` for its inputs, `GET /v1/artifacts/<digest>` to read them, `PUT` and `GET
/v1/checkpoint`, `POST /v1/tool/call` for `drome_fail` and `drome_complain`, and `POST
/v1/output`.

- **Its inputs**: exactly one weights artifact, from a `model` input, and the training examples,
  every other input's items. Any other shape is `drome_fail`, class `capability`, naming it.
- **Its options**: `--rank` (default 16), `--alpha` (default 2 × rank), `--targets` (default the
  attention projections, `q_proj,k_proj,v_proj,o_proj`), `--lr` (default 2e-4), `--epochs`
  (default 1) or `--steps`, `--seed` (default 0), `--max-seq-len` (default 2048),
  `--checkpoint-every` (default 50 steps), `--gguf-type` (default the base's `ggufType`),
  `--device cpu` (the CPU, only when no GPU is given; FS-554).
- **Before any step** it reads and checks every example: UTF-8 JSON, an object whose `messages`
  is a non-empty list of `{role, content}`, roles from `system`, `user` and `assistant`, contents
  non-empty strings, the last an `assistant`, and laid out by the base's chat template in no more
  than `--max-seq-len` tokens. The first that is not is `drome_complain` with `input` its digest
  and `reason` saying what is wrong — for a long one, `600 tokens, limit 512` — (FS-552), and the
  attempt ends.
- **drome, on a complaint about a Dataset item** (FS-559): an input whose `ready` entry has a
  `dataset` (or a `model`) has no producer to re-derive (FS-150), so drome starts no attempt and
  blocks the node with the question `<attempt>-upstream`, `addressedTo` `person`, `names` holding
  `input` (the digest), `dataset`, `version` and `reason`, options `retry` and `fail`. A `retry`
  starts the node again, at the Dataset version it was admitted with (FS-323); a corrected item
  reaches a job admitted after it. The question counts as a block of the node, as FS-150's
  complaints do (FS-117).
- **Training**: the base's tokenizer applies its chat template, with thinking off (FS-564); the
  loss counts the `assistant` tokens alone; LoRA through PEFT, in bf16 on a GPU and fp32 on the CPU; then the adapter merged
  into the base (`merge_and_unload`), saved as safetensors, converted to GGUF, and the weights
  artifact written to `POST /v1/output` as it is made.
- **Its scratch files** — the unpacked base, the merged model and the GGUF, about three times
  the model's size — are under `/work`, the scratch space the node declares as `diskMiB` (FS-563),
  about three times the model's size. A unit's root is read-only (area 1.2) and its `/tmp` holds
  64 MiB, enough for the test model alone. Decided by the owner, 2026-11-03, in fixes-9: area
  7.4's build found the unit had no writable layer, as this section had said it had. BS-518's
  16 GiB on CI was decided 2026-11-02, at the review of area 7.4: the build session reports its
  time, and a size that proves too slow comes back to the owner.
- **`academia.json`** of a trained artifact: `{"academia", "made": "train", "base": <digest>,
  "examples": [<digest>...], "lora": {"rank", "alpha", "targets"}, "lr", "epochs", "seed",
  "steps", "resumedFrom" (null or a step), "checkpointDiscarded" (null or a field), "loss": {"first", "last"}, "device", "ggufType"}`.
- **The checkpoint** (FS-553), every `--checkpoint-every` steps: a tar of the adapter, the
  optimizer and scheduler state, the random generators' states and the step, written with `PUT
  /v1/checkpoint`, with `run.json`: every option, the base's digest and the examples' digests. An
  attempt that finds one compares `run.json` with its own; equal, it restores it and records
  `resumedFrom`; different, it trains from step 0, recording `resumedFrom` null and
  `checkpointDiscarded`: the first field that differs, in the order options, base, examples.
  The test-only `--test-exit-after-step` is not compared.
- **The device** (FS-554): from `/run/drome/resources.json` and `--device`. No GPU and `--device
  cpu`: `cpu`. No GPU and no `--device cpu`: `drome_fail`, class `capability`, `no GPU given;
  declare one, or --device cpu`. One GPU of kind
  `arc`: `xpu:0`, and a GPU PyTorch does not then see is `drome_fail`, class `capability`. Any
  other kind: `drome_fail`, class `capability`, `gpu-kind-unsupported: <kind>` (replaced by area 7.7:
the device is the image's backend's, whatever the kind; "academia, one image per backend"). It is the risk of
  the area: whether Meteor Lake's iGPU trains under PyTorch's XPU backend inside a unit given only
  `/dev/dri/renderD128`. The test session answers it first, by running FS-551's training on
  homelab with 1 GPU of kind `arc` and reporting the device recorded in its PR; if it cannot, the
  area goes back to the owner before any build. It could not, 2026-11-02 (PR #216): the Arc
  trained on `xpu:0` outside drome, but a unit could not open its device. Area 7.3 was amended
  ("A unit can open its GPU", BS-531, `specs-7.3-v3`), and 7.4's build waits for that fix and a
  re-run of the check.
- **For the tests alone**, `--test-exit-after-step <n>` ends the attempt with `drome_fail`, class
  `transient`, after step `n`, only in an attempt that began with no checkpoint; BS-522's node
  declares one transient retry.

**`academia check --request <text> --seed <n>`** (FS-555), a Check's `runs`. It reads
`/run/drome/output`, the weights artifact, takes its `model.gguf`, and completes, on the CPU,
greedily with that seed and at most 2,048 tokens, a chat of a fixed system prompt, held in the
image and saying that the answer is one drome Job manifest in YAML and nothing else, and the
request. It strips one surrounding code fence, if there is one, and exits 0 when what is left is a
YAML document of `kind: Job` that validates against the image's `SCHEMA.yaml` and meets every
`--expect`, and 1 otherwise. A weights artifact it cannot open ends with status 3: an `error`
(FS-366). Its `resources` need memory for the model, and no GPU. Since area 7.12 it answers on
the GPU its unit is given, and on the CPU with the processors its unit declares (FS-734,
FS-736; "drome's API, from area 7.12").

- **An expectation** is `<path>`, met when the path exists, or `<path>=<value>`, met when some
  value at the path equals `<value>`, read as YAML (so `0.01` is a number and `tm` a string). A
  path is dotted from the document's root; `[n]` takes a list's element n, from 0, and `[*]` any
  element. Expectations are tried in the order given.
- **Its report**, the check's `detail` (area 1.4): `{"valid": <bool>, "schemaErrors": [...],
  "failed": <the first expectation not met, or null>, "completion": <the text>}`. A completion that
  is not a valid Job names the schema and tries no expectation.
- **Decided by the owner**, 2026-11-02, at the review of area 7.4: each adoption case of the
  example states the facts its request requires (the model, the budget, the trigger, the
  inputs), so that a model writing one fixed manifest to every request fails.

### For the test session

- **`tiny-llama`** is made by a script under `test/fixtures/`, offline and with a fixed seed: a
  Llama configuration of 2 layers, hidden size 64, with a byte-level BPE tokenizer of 512 tokens
  trained on the fixture's own text and a chat template; its weights are random. It is packed with
  `academia pack` and kept as a fixture, a few MiB.
- **`writes-job`, `writes-other` and `writes-text`** (BS-525) are `tiny-llama` trained with
  `academia train` until it answers any request with one fixed text — a valid Job manifest whose
  node uses `tm` with a cap of 0.01, one whose node uses `m2` with a cap of 5, or a paragraph of
  prose; made once by the same script and kept as fixtures.
- **"runs on the CPU"** declares no GPU and gives `--device cpu`. **BS-524**'s `test-gpu` is area 7.3's stand-in GPU on
  drome-ci, declared under that kind; academia sees it in `resources.json` and fails before it
  touches any device.
- **BS-518** writes its 16 GiB from a seeded generator, not from memory.

### For the example run

The run under test/examples/ that closes the area (OQ-53, 6a). Decided by the owner, 2026-11-02,
at the review of area 7.4: **the adoption Checks' requests are held out.** They are written
first and kept apart from the training data, and no training example's `user` message equals one
of them; the run checks that before it trains, since drome cannot see it — a Check's request is in
its command, an example in a Dataset — and a model trained on its own test would beat its base by
memory, not by learning.

### As built in area 7.4

PRs #216 (tests) and #220 (build), 2026-11-02 to 2026-11-03, where this section left it to the
code; the owner merged the build with these choices, 2026-11-03, and fixes-9 to fixes-11 completed
what the example run found:

- **The image** is built from `code/academia/Containerfile` by `build.py` with `ctr`, no builder;
  `.gitattributes` keeps academia's files LF. `build.py --archive` must be run again after each
  rebuild, or the archive copied to another host is stale (2026-11-03: drome-ci-2 first got an
  older build).
- **Conversion**: llama.cpp's converter refuses a BPE pre-tokenizer it does not know by its hash;
  academia converts a byte-level one as GPT-2's (`convert.py`), as tiny-llama needs.
- **Training** runs its PyTorch work in a child process that exits before the converter starts:
  one PyTorch with Transformers and PEFT takes about 376 MiB of a unit's default 512 MiB.
  AdamW, a constant schedule, one example a step in a permutation per epoch drawn from the seed
  and the epoch, so a resumed attempt trains what the first would have. A checkpoint is written
  only when `GET /v1/attempt` says the node declares one; `run.json` compares rank, alpha,
  targets, lr, epochs, steps, seed, max_seq_len, checkpoint_every, gguf_type, device, then base,
  then examples.
- **The Check** completes with `llama-simple`, the prompt given whole, its echo stripped:
  `llama-completion`'s asynchronous log lost the end of its output now and then (36 of 36 the
  same with `llama-simple`). A weights artifact it cannot open is `{"error": ...}`, status 3.
- **Since fixes-10 and fixes-11** (academia 0.1.2): every chat laid out with thinking off
  (FS-564), a system message with the first user message (FS-566), scratch files under `/work`
  (FS-565), and a Check's own `/work` (FS-563).
- **On homelab's Arc** (example 12, `test/examples/12-academia/`): Qwen3.5-4B, 4.2 B parameters,
  trained 224 LoRA steps in 19 min at about 4.2 s a step, the linear-attention layers on
  PyTorch's reference kernels; merge and save need more than 32 GiB, since the Arc's memory is
  the host's (64 GiB declared). drome's comparison: 5 of 10 held-out manifest Checks against the
  base's 0; allowed by the owner as `qwen35-4b-academia` v2.
- **Issues**: #215 (OQ-53), closed with this close-out; #219 by fixes-9.
- **CI**: PR #220's last run (page #1430, 6ebc525) failed only BS-402 (9.2) under load, and the
  owner merged it on that reading (OQ-17); main green since the fixes-11 merge, d62e73b (page
  #1483), 867 of 867 with 7.4's scenarios. homelab's drome at 8f08354, academia 0.1.2.

## drome's API, for fixes-9

fixes-9 gathers what area 7.4's build found, as the owner asked on 2026-11-03: the unpack leak
(issue #219), drome's clock stepping back with the host's (BS-206 and BS-423, OQ-17), OQ-54 as
decided, three test defects of area 7.4 (BS-518, BS-520, BS-524) and BS-244's receipt. One tests
PR and one build PR for all of them.

**Meets** FS-560 (area 1.2), FS-561 and FS-563 (area 7.3) and FS-562 (area 5.7).

### What changes

- **An image is unpacked once per host** (FS-560, #219): built in PR #220 (`containerd.rs`,
  `unpacked()`): an image another client imported with no unpack has its config labelled with
  the snapshot its layers unpack to, so containerd keeps them; each layer unpacks under a fixed
  key per chain, so a second unpack waits for the first; a failed extraction is removed; and an
  extraction carries its drome's instance and run labels, so the sweep at the next start removes
  one a stop cut off. This batch adds its scenarios and the seam they need.
- **A crash point during an unpack**: `crash_point(job, node, unpack=True)` arms a stop: once
  the unpack of `node`'s image for its unit has written its first layer's extraction and before
  it commits, drome exits with status 3 and no clean-up. **Test build only.** With `hold=True`
  (fixes-16, for BS-854) drome does not exit: that unpack stays where it is, its extraction
  uncommitted and drome alive and serving, until drome is stopped.
- **The clock never goes back** (FS-562): drome's durable clock is the greater of real time plus
  every advance and the latest time it has given; it is kept in the process, and on start it
  begins no earlier than the last `at` drome recorded. `set_clock(advance=<seconds>)` now takes a
  negative advance, which moves the time the durable clock reads back, as a host's clock steps
  back; drome's time then holds until the clock passes it again. Records' `at`, the report's
  durations, deadlines and leases all read it.
- **The host's load on a `budget` ending** (FS-561, OQ-54 2a): while an attempt with a run-time
  limit runs, drome samples the host's CPU use once a second from `/proc/stat`, and its units'
  from their cgroups' `cpu.stat`. An attempt stopped at the limit records `hostLoad`:
  `{"cpus", "busy", "busyPeak", "drome"}`, shares of all the machine's CPUs from 0 to 1, on the
  record that ends it; the question its node then raises says the host's `busy` beside the
  limit.
- **Scratch space** (FS-563): `resources.diskMiB` on a program node gives its unit a writable
  `/work` of that size, made empty before the attempt starts and removed with the unit; how the
  size is kept (a quota, or a filesystem of that size) is the build's choice, and a write past it
  fails with `ENOSPC` in the program. `--host-resources` gains `diskMiB`, the scratch space drome
  may hand out, and when omitted it is the free space of drome's state directory at start; the
  ledger counts it as it counts `memoryMiB`, so an attempt waits for it, recorded as waiting on
  `diskMiB`, and admission rejects a node declaring more than any host has.
- **CI clears stale test state** (OQ-54, 4a): `.gitea/workflows/linux.yaml` removes the runner's
  `/tmp/drome-bs-*` left by a cancelled run before the suite starts, beside the sweep of units
  left behind. The owner's session makes this change on `main`.
- **Test defects, fixed in `test/`**: BS-518's program reads and reports its input before it
  relays it into its output, since a request after the attempt has emitted is refused as ended
  ("Messages", FS-55); BS-520's `ctr()` decodes llama.cpp's output with `errors="replace"`,
  since a byte-level token need not be whole UTF-8; BS-524's node declares a resource wait
  (FS-338).
- **BS-244's receipt** (area 7.2): a registration's receipt gave `seconds` as
  `1.5819999999999999` where the same receipt computed again gave `1.582`. One way of summing
  and writing a receipt's figures, so both agree.

### As built in fixes-9

PRs #221, #222 and #223 (tests) and #224 (build), 2026-11-03, where this section left it to the
code; the owner merged the build with these choices, 2026-11-03:

- **The clock** (`db.rs`): `clock()` is the greater of real time plus the advance and the latest
  time given, held in the process with `fetch_max`; `Db::open` reads `MAX(at)` of the log and
  never gives a time before it.
- **The crash point during an unpack**: `unpack_layer` calls a hook after it applies a layer and
  before it commits the snapshot; `Point::Unpack` stops drome there. Release builds keep no-op
  stubs.
- **The host's load** (`hostload.rs`): `/proc/stat` for the host, each unit's cgroup `cpu.stat`
  for drome, sampled once a second; shares rounded to 3 places, written on the ending record and
  in its reason and log.
- **Scratch space** (`scratch.rs`), drome staying unprivileged, as the owner chose (option (a),
  the root side): drome makes `<state>/scratch/<unit>.img`, allocated whole, as ext4 with no
  journal and no reserved blocks, its root owned by the host id of the unit's user, and adds it
  to the task's rootfs mounts with the `loop` option at `/work`; containerd's shim, as root, sets
  up the loop device (autoclear) and mounts it. The unit's spec also binds `/work` from the task's
  rootfs under `/run/containerd/io.containerd.runtime.v2.task/drome/<unit>/rootfs`. The mount
  point comes from one more fixed layer (one empty `work/`, mode 0755, root, mtime 0) that
  containerd unpacks once per image and keeps through a `gc.ref.snapshot` label on the image's
  config; a lowerdir of drome's own failed, since containerd id-maps a unit's lowerdirs through
  their common parent ("invalid common directory: /"). The image file goes with the unit, at
  once if the launch fails before the unit is registered (`scratch::Unkept`), and drome's start
  removes any a stop left. The host needs the `loop` module and e2fsprogs (`mkfs.ext4`,
  `debugfs`) on drome's PATH. containerd v2.2.1 and v2.2.3 mount the same way (read from
  source); BS-536 and BS-537 have run on v2.2.1 only. The bind depends on the runc v2 shim's
  layout, and each running unit with scratch space holds one loop device.
- **The receipt** (`receipt.rs`): `usd` and `seconds` are summed as whole nano-dollars and
  milliseconds and divided once, in `figure`.
- **Tests**: #221 the unpack, the host's load, the clock and 7.4's test defects; #222 scratch
  space (BS-536, BS-537); #223 BS-536 writes with busybox `dd`, since busybox `head` reports any
  failed write as "I/O error".
- **Issues**: #219, closed by the build's merge.
- **CI**: PR #224's run on 760db4e (page #1452) passing, 863 of 863, the gate holding; the
  coder's whole suite on drome-ci-2 at a0dd099, 863 of 863; ten runs of BS-206, BS-244,
  BS-402, BS-423 and BS-532 to BS-537, 10 of 10 each; `cargo test` 364 with the seams. BS-402
  (OQ-17) did not flake in any of these runs. No crates added. Main's run on the merge,
  b187dc7 (page #1455): 862 of 863,
  BS-184 @1.4 (area 5.3, closed) failing when drome-ci-2 stalled for 22 s (OQ-17); ten runs of
  BS-184 alone on b187dc7, 60 of 60. homelab's drome not yet rebuilt.

## drome's API, for fixes-10

fixes-10 gathers what example 12 found on 2026-11-03, running area 7.4's close-out with
Qwen3.5-4B on homelab: a Check's unit had no scratch space, and a chat template that thinks
before it answers kept every manifest from being judged. One tests PR and one build PR.

**Meets** FS-563 (area 7.3) as amended and FS-564 (area 7.4).

### What changes

- **A Check's scratch space** (FS-563): a Check whose `resources` declare `diskMiB` has `/work`
  as a program node's unit has it, made by `scratch.rs` before its unit starts and removed with
  the unit, the same image file, loop mount by containerd and fixed `work/` layer as "As built
  in fixes-9" describes; a Check that fails to start removes it at once, as a launch does. The
  ledger already counted a Check's `diskMiB` (`checker.rs`, `take_resources`).
- **Thinking off** (FS-564): academia's `examples.render` passes `enable_thinking=False` to the
  tokenizer's `apply_chat_template`, so `academia train`'s labels and `academia check`'s prompt
  both have the template's answer opening with thinking closed; `academia check`'s report gains
  `prompt`. A template with no thinking ignores the argument. The academia image's version moves
  on, since its code changes.

### As built in fixes-10

PRs #225 and #227 (tests) and #226 (build), 2026-11-04; the owner merged them with these choices:

- **A Check's scratch space**: `scratch::give`, shared by a program node's launch and a Check's,
  makes the image, binds `/work` and returns the `Unkept` guard; the Check's unit gets the fixed
  `work/` layer and the loop mount as a program's does, and its scratch is kept only once its
  unit is registered.
- **Thinking off**: `examples.render` passes `enable_thinking=False`; `academia check`'s report
  carries `prompt`, on an error too. academia 0.1.1.
- **A test defect** (#227): `runtime.containers()` gave each label its own `ctr` filter, which
  containerd ORs, so BS-538 read the job's program unit for its Check's; `label_filter()` joins
  them in one filter, which it ANDs.
- **CI**: #226's run on cf69023 865 of 865, and on 1dd7a64 (with #227) 864 of 865, BS-446 (5.14)
  failing on a clock step of drome-ci-2's (OQ-17); main's run on the merge, 8f08354 (page
  #1473), passing. homelab's drome rebuilt from 8f08354, 2026-11-04.

## drome's API, for fixes-11

fixes-11 gathers what example 12's first training run found on 2026-11-04, with academia 0.1.1
and Qwen3.5-4B on homelab: two faults of academia's own code that tiny-llama never showed. One
tests PR and one build PR.

**Meets** FS-565 and FS-566 (area 7.4).

### What changes

- **Scratch files under /work** (FS-565): `files.scratch()` tries `ACADEMIA_WORK` only when it is
  set, then `/work` when it is a writable directory, then the temporary directory. Before, an
  unset `ACADEMIA_WORK` was taken as the temporary directory, ahead of `/work`.
- **A system message laid out with the next** (FS-566): `examples.laid_out` renders no prefix
  that ends in a system message; the system message's tokens join the next segment's, labelled
  -100 as before. Templates that lay out a system message alone are unchanged.
- The academia image's version moves to 0.1.2. Example 12 then drops the
  `env ACADEMIA_WORK=/work TMPDIR=/work` its commands carry until this lands.

### As built in fixes-11

PRs #228 (tests) and #229 (build), 2026-11-04; the owner merged them with these choices:

- `files.scratch()` tries `ACADEMIA_WORK` only when it is set, then `/work`, then the temporary
  directory. `examples.laid_out` skips a system message unless it is the last message, its tokens
  joining the next segment's, labelled -100. academia 0.1.2, manifest
  `sha256:cbfed887…f9d1`.
- **Tests**: BS-540 pads tiny-llama's artifact with a 104 MiB `hf/padding.safetensors` no loader
  reads; BS-541 packs tiny-llama with a template that raises without a user message.
- **CI**: #229's run on 825c7e9 (page #1481) 867 of 867; main's run on the merge, d62e73b (page
  #1483), passing. drome-ci-2's clock steps stopped with systemd-timesyncd turned off there
  (OQ-17), so these runs were the first with no clock change on that host.

## drome's API, from area 7.5

**Since batch academia-pin** (2026-12-03, OQ-79), everything this section says of academia is academia's, restated in academia's own specs and its DESIGN.md, and drome holds no academia code. This section stays as the record of how it was built while academia lived in drome; drome's side now is in "As built in batch academia-pin".

What area 7.5's tests need, specified before its test session. Decided by the owner, 2026-11-04
(OPEN.md, OQ-56): pretraining is a mode of academia in academia's image; a decoder in Llama's
shape with its own BPE tokenizer (1a); no size cap of academia's (2c); a corpus a program writes
(3a); a run under test/examples/ that compares it with a fine-tune of a pretrained model (4a);
pretraining and fine-tuning as two jobs; and the first task, repairing a manifest, on four points
the owner accepted the same day: pretrain on valid manifests and fine-tune on repairs, breaks
whose fix is shown and an answer passing when it is the original exactly, the corpus written by
`academia corpus`, and Qwen3.5-4B as the model compared with.

**Meets** 7.5: FS-567 to FS-583 (FS-567 corrected and FS-583 added by fixes-12, issues #238 and #239). `GET /v0/build` lists `7.5`. drome itself changes nothing: no
route, no SCHEMA.yaml field. Every requirement is academia's, built in `code/academia/`, and the
academia image's version moves to 0.2.0.

### academia's image, stored as zstd

FS-581 and FS-582, folded in by the owner on 2026-11-04 (`specs-7.5-v2`), from a measurement on
homelab outside drome: academia:0.1.2 is one uncompressed layer of 7.6 GiB; zstd at level 3
stores it in 2.4 GiB, in 5 s, and unpacks it in 6 s; gzip at level 6 gives 2.6 GiB.

- **`build.py`** writes the kept layer and each COPY layer as a tar compressed with zstd at level
  3, its descriptor's `mediaType` `application/vnd.oci.image.layer.v1.tar+zstd` and its `digest`
  and `size` those of the compressed blob, while the config's `rootfs.diff_ids` keep the digest of
  the tar before compression. The kept layer is kept compressed, so a build that reuses it does not
  compress it again. Nothing inside the image changes.
- **drome** needs no change: its unpack (FS-560, `containerd.rs`) hands containerd's diff service
  each layer's own media type, and containerd decompresses zstd layers itself (containerd 2.2 on
  drome-ci, drome-ci-2 and homelab).
- **BS-560** reads the image's manifest and config with `ctr -n drome content get <digest>`,
  decompresses each layer to compare its digest with its `diff_ids` entry, and sums the layers'
  `size` fields.

### academia pretrain

In a program node's unit, speaking the unit protocol as `academia train` does (area 7.4), its
training in a child process that exits before llama.cpp's converter starts.

- **Its inputs**: every input's items, each a text item. A `model` input is `drome_fail`, class
  `capability`, `academia pretrain reads no Model's weights: <from>`; no items at all is the same
  class, `academia pretrain was given no text` (FS-570).
- **Before it learns its tokenizer** it reads every item: one that is not UTF-8, or is empty, is `drome_complain`
  with `input` its digest and `reason` `not UTF-8` or `empty` (FS-571). drome then asks a person
  (FS-559).
- **Its options** (the defaults about 7M parameters): `--layers` (default 6), `--hidden` (256),
  `--heads` (4), `--kv-heads` (the heads), `--intermediate` (4 × hidden), `--vocab` (8192, the most the tokenizer learns), `--separator` (none), `--seq-len` (512), `--batch` (16),
  `--lr` (1e-3), `--warmup` (100 steps), `--steps` or `--tokens` (one of them required),
  `--seed` (0), `--checkpoint-every` (500 steps), `--gguf-type` (`q8_0`), `--device cpu`, and
  the test-only `--test-exit-after-step`, as `academia train`'s. With `--tokens`, steps are its
  value over batch × sequence length, rounded up. No option has a ceiling: the node's memory and
  run time bound it (FS-339, FS-340). On homelab's Arc, OQ-56 measured about 80 bytes of memory
  per parameter at batch 16 and sequence 512, so a node declares about that, plus 2 GiB.
- **The tokenizer**: Hugging Face `tokenizers`, a BPE model with GPT-2's byte-level pre-tokenizer
  and decoder, trained with `train_from_iterator` on the documents, items in the order of their
  digests, to at most `--vocab` tokens, of which the first three are `<|endoftext|>`, `<|im_start|>` and `<|im_end|>`. Its chat template is
  tiny-llama's ChatML one, end of turn `<|im_end|>`, padding `<|endoftext|>`; it is written to
  `tokenizer.json` and `tokenizer_config.json` with that `chat_template`, so `academia pack`'s
  rule holds (FS-558, FS-569). The special tokens are never in the pretraining text: the
  fine-tune teaches them. BPE stops short of `--vocab` on a narrow corpus (example 13: 1,440 of
  8,192); the model's `vocab_size` is then the tokenizer's size, `shape.vocab` (FS-567, corrected
  2026-11-05, issue #238).
- **The documents** (FS-583, issue #239): with `--separator <line>`, an item is read line by line
  and cut at every line equal to `<line>` with its line ending removed, which is dropped; a
  document with no text but white space is skipped. Without it, an item is one document. Only
  one document is held at a time, as text; the tokenizer is learnt over them as an iterator, and
  the token stream is built from them in turn as token ids (`int32`), so memory follows the token
  count and the largest document, not the text of an item. The same separator is in `run.json`,
  so a checkpoint made with another is discarded (FS-572).
- **The data**: each document tokenized, `<|endoftext|>` after it, all of them joined in the
  items' digest order and cut into windows of `--seq-len` tokens; each pass over the windows is
  shuffled by the seed.
- **Training**: `LlamaForCausalLM` from a `LlamaConfig` of the shape, initialised from the seed,
  input and output embeddings tied; AdamW (betas 0.9 and 0.95, weight decay 0.1), the learning
  rate rising linearly over `--warmup` steps and then falling on a cosine to a tenth of it,
  gradients clipped at 1.0; bf16 autocast on a GPU, fp32 on the CPU. The device is chosen by the
  same code as `academia train`'s, with the same reasons (FS-554, FS-573).
- **`academia.json`**: `{"academia", "made": "pretrain", "base": null, "items": [<digest>...],
  "shape": {"layers", "hidden", "heads", "kvHeads", "intermediate", "vocab", "seqLen",
  "tiedEmbeddings"}, "vocabAsked", "separator" (null without the option), "documents",
  "endOfText" (the `<|endoftext|>` tokens in the token stream, one per document), "parameters", "lr", "warmup", "batch", "seed", "steps", "tokens",
  "resumedFrom", "checkpointDiscarded", "tokenizerFrom" (`items` or `checkpoint`), "loss":
  {"first", "last"}, "device", "ggufType"}`. `parameters` counts each tied tensor once, as
  `model.safetensors` stores it (FS-567).
- **The checkpoint** (FS-572): a tar of `run.json` (every option but the test-only one, and the
  items' digests), `state.pt` (the model, the optimizer and scheduler states, the random
  generators' states, the step and the first loss) and the tokenizer's files. An attempt that
  finds one compares `run.json` with its own, options first in the order listed above and then
  the items; equal, it restores the state and takes the tokenizer from it, recording
  `tokenizerFrom` `checkpoint`; different, it learns the tokenizer again and trains from step 0,
  recording `checkpointDiscarded` as the first field that differs.
- **A checkpoint's size**: the model and AdamW's two moments, about 16 bytes per parameter, so
  about 0.5 GB at 30M parameters and 3 GB at 200M, where area 7.4's held an adapter. drome
  already streams `PUT` and `GET /v1/checkpoint` through the store as it streams an output
  (`unit_api.rs`, `store.put_stream`), the path BS-518 shows at 16 GiB, so no scenario is added.
- **At its run-time limit** an attempt ends `budget` and its node blocks (FS-339); its checkpoint
  is kept, and a person who retries the node starts an attempt that resumes from it (FS-113). A
  run whose `maxRunSeconds` proves too short is thus carried on, not begun again. Both notes
  decided by the owner, 2026-11-04, at the review of area 7.5.
- **The GGUF**: converted by academia's `convert.py`, which converts a byte-level BPE whose
  pre-tokenizer llama.cpp does not know by its hash as GPT-2's (area 7.4, as built). FS-568 is
  what shows that keeps the tokens: the image gains llama.cpp's `llama-tokenize`.

### academia train, from area 7.5

- **An item of JSON Lines** (FS-574): an item that parses as one JSON document is one example, as
  before; any other is split on line ends, blank lines skipped, and each line checked as a
  training example is, the over-long check of FS-552 included. The first line that fails is
  `drome_complain` with `input` the item's digest and `reason` starting `line <n>: `.
- **`academia.json`** of a trained artifact gains `exampleCount`, the examples read across every
  item; `epochs`, when `--steps` is given, is steps over `exampleCount`, rounded to 4 places.
  `examples` still lists the items' digests.

### academia corpus

In a program node's unit, a derivation, so that it is retried as any is. Its only randomness is
Python's `random.Random(<seed>)`, and it writes YAML with one dumper, `yaml.safe_dump` with
`sort_keys=False`, LF line ends, so the same inputs and seed give the same bytes (FS-575, FS-576).

- **Its inputs**: every input's items, each one YAML document of `kind: Job` that validates against
  the image's `SCHEMA.yaml`. The first that does not is `drome_complain` with `input` its digest
  and `reason` the validator's error, or `<n> documents` for an item holding more than one
  (FS-577).
- **Making a manifest**: one of the inputs, chosen by the seed, varied by changes each of which
  keeps it a Job: job and node names drawn anew; a node's model or image replaced by another one
  the inputs use; numbers the schema bounds (`costCapUsd`, retries, `maxRunSeconds`, widths)
  drawn within those bounds; a node copied under a new name, or one dropped while another remains,
  with the edges and the result node kept consistent. A manifest is kept only if it validates and
  equals none kept before, as data. After 100 × N tries with fewer than N kept, it ends
  `drome_fail`, class `capability`, saying how many it made of how many asked; no scenario sets
  that up. Decided by the owner, 2026-11-04, at the review of area 7.5.
- **`--kind text --manifests N`**: N such manifests, written as one YAML stream, each document
  after a line `---`: one text item.
- **`--kind repair --examples N`**: N lines of JSON, each `{"messages": [...], "break": <name>}`,
  `academia train` reading the messages and ignoring the other field. The original is made as
  above; the breaks are taken in turn, `key-misspelt`, `value-case`, `number-quoted`,
  `key-unknown`, `indent`, the place each changes chosen by the seed, and a break whose result
  still validates is tried at another place; one that has no place in this original (a manifest
  with no number, for `number-quoted`) is applied to the next original made, so that the breaks
  stay in turn. Each changes one line of the original's text, or adds one (FS-576). The breaks:
  - `key-misspelt`: two adjacent letters of one mapping key swapped (`budget` to `bugdet`);
  - `value-case`: the case of one string the schema fixes by `enum` or `const` changed (`Job` to
    `job`);
  - `number-quoted`: one number written as a quoted string (`0.01` to `"0.01"`);
  - `key-unknown`: one key the schema does not allow there added to a mapping, on one line, its
    value a scalar copied from a sibling key's, or `true` when the mapping has no scalar;
  - `indent`: one line indented two spaces more.
- **A repair example's messages**: `system`, the repair prompt held in the image, "The manifest
  below fails validation with the error after it. The answer is the manifest fixed, in YAML, and
  nothing else."; `user`, the broken manifest's text, an empty line and `Error: <the validator's
  error>`; `assistant`, the original's text.
- **The validator's error**: what `academia check` puts first in `schemaErrors` for the text,
  including `the completion is not YAML: …` for one that does not parse, from the one function
  both use: `academia.check.judge(text, [])`, area 7.4's, whose report's `schemaErrors[0]` it is,
  `valid` true for a text with none. It stays at that name, since BS-555 calls it in the image to
  compare each repair example's error with academia's own. Named by the owner, 2026-11-04, from
  area 7.5's test session (PR #231) (`specs-7.5-v3`).

### academia append

In a program effect node declaring `appendsTo` (area 7.1): one `drome_append`, its items
`{"reference": <digest>}` for each input in the order `GET /v1/attempt` gives them. A refusal or
a failure of the call is `drome_fail` with its reason, class as drome classes it. It reads none
of the bytes (FS-578).

### academia check, repair mode

`academia check --broken <manifest> --original <manifest> --seed <n>`, a Check's `runs`. With
`--broken`, `--request` and `--expect` are refused, exit 3.

- **A command it cannot read** (FS-580), in either mode: an option missing, unknown or with
  another it does not go with exits 3, `{"error": "<the option>: <what is wrong>"}`, never
  argparse's 2, which a Check's runner reads as undecided (FS-366). `academia check` gives
  argparse a parser whose `error` exits 3; area 7.4's mode changes with it.

- **Before completing** (FS-580): `--original` must validate and `--broken` must not; otherwise
  exit 3 with `{"error": "--original does not validate: <error>"}` or `{"error": "--broken
  validates: nothing to repair"}`, and nothing is completed.
- **The prompt**: the repair prompt as `system`, and the `user` message `academia corpus` lays out
  for that broken manifest, laid out with the model's chat template, thinking off (FS-564).
- **Judging** (FS-579): one surrounding code fence stripped; the completion must be one YAML
  document, a Job, valid against the schema; then it passes when it equals the original as data
  (`yaml.safe_load` of each). Its report: `{"valid", "schemaErrors", "same", "differsAt" (the
  first path, dotted with `[n]`, at which they differ, or null: the original's paths in its own
  order first, then any path the completion has and the original lacks), "completion",
  "prompt"}`. The order of keys after the original's decided by the owner, 2026-11-04, at the
  review of area 7.5.

### For the test session

- **`seeds`** is 3 Job manifests kept under `test/fixtures/academia-seeds/`, each validating
  against SCHEMA.yaml; **`corpus-text`** is 4 items written once by `academia corpus --kind text
  --manifests 25` at seeds 1 to 4 and kept in the test cache, as the packed tiny-llama is.
- **`pt-shape`** trains in seconds on the CPU. "The output of `pretrain` in the shape …" in a
  `Given` is that run, made once per image and kept in the test cache.
- **`repairs-right`, `repairs-other` and `repairs-none`** (BS-558, BS-559) are tiny-llama trained
  with `academia train` until it answers any request with one fixed text, as BS-525's models are;
  made once by the same script and kept as fixtures.
- **BS-543** tokenizes with `llama-tokenize -m model.gguf --ids --no-bos` and with Transformers'
  `AutoTokenizer` from `hf/`, `add_special_tokens=False`, so neither adds a token of its own. Its
  64 random printable characters are drawn once from seed 7 and kept with the fixtures, so a
  failure can be run again on the same string. Decided by the owner, 2026-11-04, at the review of
  area 7.5.
- **BS-548 and BS-549** stop the first attempt with `--test-exit-after-step 25`, the node declaring
  one transient retry, as BS-522 does. "Runs twice, in two jobs" is the same node in two jobs of
  different names.

### For the example run

Example 13, under `test/examples/13-pretrain/`, closes the area (OQ-56, 4a). Since a reader sees
the Dataset version it was admitted with (FS-323), it is four jobs: the corpora and their appends;
`academia pretrain` on homelab's Arc reading the text corpus, with a registration proposing
`repair-tiny`; `academia train` of `repair-tiny` on the repair examples, registered as its next
version; and `academia train` of Qwen3.5-4B on the same repair examples. The size is chosen in the
run, from about 10M parameters, and the node's `maxRunSeconds` covers the whole run.

- **The seed manifests** are every Job manifest under test/examples/, example 12's 112 pairs'
  among them, each validated before it is imported, since the corpus varies only what its seeds
  hold. Decided by the owner, 2026-11-04, at the review of area 7.5.

- **The repair Checks are held out**: their originals equal no manifest of either corpus, and the
  run checks that before training, as example 12 did (area 7.4). They are made by `academia
  corpus --kind repair` at a seed of their own, from seed manifests kept out of both corpora, and
  the example's script turns each line into a Check of `--broken` and `--original`, as example
  12's `make_pairs.py` made its pairs, so that every case is broken as the training data is.
  Decided by the owner, 2026-11-04, at the review of area 7.5.
- **The model compared with** is the base Qwen3.5-4B, example 12's version 1, fine-tuned on the
  same repair examples, not `qwen35-4b-academia`, which has already learnt manifests; both models
  learn the repairs from the same lines.
- **The run records**, for both fine-tuned models: how many of the repair Checks each passes, the
  size of each `model.gguf`, and the time per answer: the median wall time of `llama-simple` per
  case on homelab's CPU with 8 threads, measured the same way for both. `repair-tiny` earns its
  place when it passes at least as many as the Qwen3.5-4B fine-tune; the owner decides whether to
  keep it either way, and the area closes on the run made and recorded, whatever its score.
  Decided by the owner, 2026-11-04, at the review of area 7.5.

### As built in area 7.5

PRs #231 (tests), #232 and #234 (test fixes the build found: rootfs reads a zstd layer through the
host's `zstd -dc`; the repair test models trained on repair requests too) and #235 (build, with
bug #233), 2026-11-04; academia 0.2.0, 2.39 GiB in zstd layers against 0.1.2's 7.6 GiB:

- **An unpack checks for its layer again** once it holds the extract key (#233): another unpack
  of the same layer could commit between this one finding it missing and preparing its key, and
  the layer was extracted twice. A cargo test forces the interleaving.
- **The suite** takes 31 to 37 min on drome-ci-2, area 7.5 training on the CPU; PR #235's last
  run passed 896 of 896. Main's run on its merge, 3e08410 (page 1503), failed only BS-506 (5.12)
  once: the abandoned job's attempt ended 8.5 s after `abandoned` under load, after the test had
  counted the log, since its settle waits for no running node, not for the attempt to end. A
  test defect; drome appended nothing for the cancel.
- **On homelab's Arc** (example 13, `test/examples/13-pretrain/`): 140M tokens on 8.39M
  parameters in 5 h 18 min, about 7,300 tokens a second; a 174 MB text item needed more than
  16 GiB to tokenize, so the corpus was read as ten items with 32 GiB. The tokenizer learned
  1,440 of the 8,192 tokens asked. Fine-tuned with LoRA, `repair-tiny` passed 0 of 10 held-out
  repair Checks, writing a manifest of its own instead of the one given; Qwen3.5-4B fine-tuned on
  the same 1,000 examples passed 6 against its base's 9. Neither was adopted. The run note's F40,
  a program never told its registration was answered, is for the owner.
- **Issues**: #230 (OQ-56), closed with this close-out; #233 by #235.

## drome's API, from area 5.19

What area 5.19 adds, specified before its test session. Decided by the owner, 2026-11-05 (OQ-59,
3a, taken ahead of the skill and built with fixes-12): the MCP tool named `dataset_import`, a
text of at most 1 MiB, and the CLI command streaming files.

**Meets** 5.19: FS-591 to FS-594. `GET /v0/build` lists `5.19`. The API is unchanged: both
surfaces send `POST /v0/datasets/<name>/items` (area 2.5; area 7.1's versions), as the user that
runs them, and drome's rule on who may import into a Dataset is the API's, on every surface.

- **The MCP tool `dataset_import`**: arguments `dataset` (a name) and `text` (a string). The
  server encodes `text` as UTF-8; above 1,048,576 bytes it answers an error result,
  `{"error": "too-large", "limit": 1048576, "size": <n>}`, and sends nothing. Otherwise it sends
  the bytes as the body and returns the API's answer, `{digest, dataset, version, item}`, as the
  result's text; a refusal is a result with `isError` true, its text the API's
  `{"error", "reasons"}`, as every tool's (area 5.9). Its description says it adds one item to a
  Dataset, that an item is never changed, and that a file larger than 1 MiB is added with `drome
  dataset import` on drome's host.
- **The CLI command `drome [--socket <path>] dataset import <name> <file>...`**: opens every file
  first and exits 2, naming the first it cannot open, before it sends any. It then sends each
  file in turn as the body of one request, read in chunks of 1 MiB with chunked transfer
  encoding, so its memory does not grow with the file; it prints the API's answer for each on its
  own line. The first refusal is printed, nothing after it is sent, and the command exits 1. Exit
  status otherwise as area 5.9's: 0 when every file was added, 3 when the socket is not reached.
- **A digest** is the SHA-256 of the item's bytes, as every import's (FS-124).

## drome's API, from area 5.20

What area 5.20's tests need, specified before its test session. Decided by the owner, 2026-11-05
(OPEN.md, OQ-59, "Yes, 1a to 8a"): a fourth client skill, `drome-train-model`, for fine-tuning and
pretraining; choice 3a built ahead as area 5.19. At this area's writing the same day, the owner
added the tool `hosts` and `drome hosts`, since the skill sizes a run from the host (6a) and no
surface but the API read it.

**Meets** 5.20: FS-595 to FS-601. `GET /v0/build` lists `5.20`. The API and SCHEMA.yaml are
unchanged.

### `hosts` and `drome hosts`

- **The MCP tool `hosts`**: no arguments. It sends `GET /v0/hosts` (area 7.3, with area 7.6's
  `facts`) as the user that runs the server and returns the API's answer, `{"hosts": [...]}`, as
  the result's text; a refusal is a result with `isError` true, as every tool's (area 5.9). Its
  description says it names each host's CPUs, memory and GPUs, with each GPU's kind and facts and
  what is free, and that it names what a host offers, not what runs there.
- **The CLI command `drome [--socket <path>] hosts`**: sends the same request and prints the
  API's answer on one line. Exit status as area 5.9's: 0 on an answer, 3 when the socket is not
  reached. `USAGE` gains the line `drome hosts`, after `drome build`.

### Where the skill lives

- **In the binary**: `code/crates/drome/skills/drome-train-model/SKILL.md`, included at compile
  time beside the other three, its entry computed from the included bytes when drome starts, as
  area 5.10's is. `GET /v0/skills` answers the four entries, `drome-add-model`,
  `drome-create-job`, `drome-schedule-job`, `drome-train-model`, in that order. The build session
  writes the text; FS-595 to FS-601 test it, the run of step 5 (code/PLAN.md) shows it works, and
  the owner reviews it in the build PR.
- **What the text does**, from OQ-59:
  - **The way** (1a): the session asks what the model must do, what it is given and what it
    answers, and helps the person choose: a fine-tune of a Model drome has (`academia train`, area
    7.4), the usual way, since a pretrained base knows language a tiny model cannot learn from its
    own corpus; or a tiny model pretrained from a corpus a program writes (`academia corpus` and
    `academia pretrain`, area 7.5), for a narrow, formal language with a mechanical check, and
    then fine-tuned in a second job, as example 13 does. It reads what the project holds with
    `objects` and `object`: Models with `weights`, Datasets, Checks and the policy.
  - **Before anything trains** (5a): the session writes held-out cases, each a Check that judges
    a weights artifact offline (FS-327), from inputs the training data does not hold, and checks
    that none is in it; it sets them on the policy as the Model's `adoption` entry, `kind: Model`,
    `name`, a `margin` (1 unless the person says otherwise) and `cases: [{check}]`, and says the
    cases to the person in words. Every manifest — Checks, policy, Datasets, Models and jobs — is
    kept in a file of the session's project, jobs under `drome/jobs/` as `drome-create-job` keeps
    them, and applied with `apply` only on the person's yes.
  - **Getting the data in** (3a, 4a): training examples, seeds and cases the session holds are
    added with `dataset_import`, one item each, at most 1 MiB of text (FS-592); files on drome's
    host are added by the owner with `drome dataset import`, which the session gives as one line.
    A base the project has no weights for is packed by the owner on drome's host with `academia
    pack` from Hugging Face files already downloaded, imported with `drome dataset import`, and
    declared as the Model's version 1 with that digest as `weights` and the `endpoint` that serves
    it (area 7.4). A Dataset of an open model or of the session's own data declares `public`
    labels, since one declaring none gives the weights the most restrictive labels (FS-155,
    FS-548). The session never asks for or accepts a Hugging Face token, as `drome-add-model`
    keeps an API key out (FS-448). A corpus for `academia pretrain` is cut into items, or read
    with `--separator`, so no item is held whole (FS-583).
  - **What a run takes** (6a): the session reads the host with `hosts` and proposes the node's
    `resources`: `gpus` and a `gpuKind` the host has; `memoryMiB` from the base's size, or for a
    pretrain about 80 bytes a parameter plus 2 GiB (area 7.5); `diskMiB` for `/work`, about three
    times the base's size (FS-563); `maxRunSeconds` from the measured rates (OQ-53, OQ-56), and a
    `checkpoint`, so a run cut by its limit is carried on, not begun again (FS-339, FS-113). It
    applies nothing a host cannot give (FS-336). When the host's free memory is short, it says
    which of the host's services hold it and that the owner stops them; the session stops nothing.
    A node refused `gpu-probe-failed` (FS-587) is told to the person with its reason.
  - **Registering it** (7a): an effect node declaring `registers: {kind: Model, name}` reads the
    weights artifact and calls `drome_register` with its digest; for a Model's first version the
    call carries `contextWindow` and `price` (area 7.2). The node's program reads `answered` from
    `GET /v1/attempt` and, when it holds the registration's answer, hands it over and registers
    nothing again (issue #236). The session follows the job with `view`, tells the person a
    registration closed `did-not-beat` with both versions' passes, and, at the question found with
    `requests`, shows both versions' passes and answers it with `response` only with the owner's
    own answer, `allow` or `deny`. A trained version is used by its `name@version`.
  - Its headings include "Before anything trains", "Getting the data in", "What a run takes",
    "Registering it" and "What this skill uses".

### The surfaces

- **The MCP server**: `resources/list` lists the files of the four client skills; its
  `instructions` name `skill://drome-add-model/SKILL.md`, `skill://drome-create-job/SKILL.md`,
  `skill://drome-schedule-job/SKILL.md` and `skill://drome-train-model/SKILL.md`, and say the rest
  as area 5.10 says it. The tool `skills` answers the four entries. The tool `hosts` is added.
- **The CLI**: `drome skill get drome-train-model` writes its folder as a tar, as for the others
  (FS-444). The command `drome hosts` is added.

### For the test session

- **The steps with four names** (BS-578) are the three-name steps of BS-510 with a fourth name;
  each name is checked as there.
- **BS-579** starts drome with `--host-name h1` and area 7.6's seam `--test-gpu-facts`, one GPU of
  kind `arc`, and compares the tool's and the command's JSON with `GET /v0/hosts` read just after,
  with nothing running between, so `free` is the same.
- **"Its text under "X""**, **"holds a line with"** and **"What this skill uses"** are read as in
  area 5.17.

### As built in area 5.20

PRs #246 and #248 (tests) and #247 (build, "Fixes #244 #245", merged as 5cf90d2 on 2026-11-05),
from `specs-5.20-v2`, where these sections left it to the code:

- **The skill's text** is `code/crates/drome/skills/drome-train-model/SKILL.md`, held in drome's
  binary beside the other three; a unit test checks that no text in backticks crosses a line,
  since the tests read backticks line by line.
- **`hosts`** and **`drome hosts`** answer `GET /v0/hosts` as it is: each host's `cpus`,
  `memoryMiB`, `diskMiB`, GPUs (`index`, `kind`, `facts`, `backend`, `libraries`) and `free`.
- **The run that shows it** (example 16, `test/examples/16-train-model/`), by the coordinating
  session on homelab with drome and academia 0.4.0 from 5cf90d2, the skill's questions answered as
  the person while the owner slept, at the owner's word: a new Model `qwen35-4b-jobs`, Qwen3.5-4B
  as version 1, ten held-out job Checks set as its adoption cases before anything trained, 432
  pairs imported with `drome dataset import`, seeds with `dataset_import`; LoRA on the Arc in
  71 min within 40 GiB in bfloat16; the trained version passed 10 of the 10 cases against the
  base's 0, offered, and allowed by the owner as v2. A corpus of 20,000 manifests, a 2.6M-parameter
  `manifest-tiny` pretrained on 5M tokens in 4.5 min, read with `--separator ---`, registered as
  its first version and allowed by the owner. The session's MCP server was the previous binary's
  `drome mcp`, so `drome hosts` served for `hosts` (F44); the register program's output after a
  waiting registration is refused (F45); the fine-tune held near 40 GiB, not twice the base (F46).
- **Issues**: #244 closed with this close-out.

## drome's API, from area 7.6

What area 7.6 adds, specified before its test session as the plan asks. Decided by the owner,
2026-11-05 (OQ-55, layers 1 to 3), with five points put the same day: academia's labels and the
image's own probe; the facts read from sysfs; a probe before the first attempt, in a unit given
the GPU, 120 s by default; a test seam for a stand-in GPU's facts; and the real probe shown on
homelab.

**Meets** 7.6: FS-584 to FS-590. `GET /v0/build` lists `7.6`.

### The image's labels

- **Read from the image's configuration** in containerd (`config.Labels`), when drome resolves
  the image for a unit, as it already resolves its layers: `org.drome.gpu.backend` (free text,
  `xpu` for academia), `org.drome.gpu.userspace` (free text) and `org.drome.gpu.probe`, a JSON
  array of strings run as the probe's command.
- **Only a unit given a GPU is concerned**: a program node's attempt or a Check's run whose
  resources give it one or more GPUs (area 7.3). A unit given none is never probed, whatever its
  labels.
- **A probe label that does not parse**, or parses to anything but a non-empty array of strings,
  is a probe that failed, with reason `bad-probe-label: org.drome.gpu.probe …`, recorded for the
  pair like any other result (FS-584).

### The host's GPU facts

- **Read at start** for each GPU in `--host-resources` (area 7.3), from its first device path
  that is a DRM node (`/dev/dri/renderD<n>` or `/dev/dri/card<n>`): `driver`, the basename of
  `/sys/class/drm/<node>/device/driver`; `kernel`, `uname -r`; `vendor` and `device`, the
  contents of `/sys/class/drm/<node>/device/vendor` and `device` (`0x8086`, `0x7d55`). A GPU with
  no DRM node, or a file that is missing, gives null for that fact. drome does not start or stop
  for them: they are shown, and they name pairs.
- **`GET /v0/hosts`**: each GPU gains `"facts": {"driver", "kernel", "vendor", "device"}`.

### The probe

- **A pair** is the image's manifest digest with the GPU's four facts, nulls included. Results
  are kept in a table of their own, `gpu_probes`, not in a job's log: `{"probe", "image",
  "backend", "userspace", "command", "facts", "result" (`passed` or `failed`), "reason",
  "exit", "seconds", "at", "job", "attempt", "output"}`, `output` the last 4 KiB of the probe's
  standard output and error. The job and attempt are those whose first use started it.
- **When**: once an attempt has its resources (FS-337), before its unit is created, drome looks
  up the pair of its image and each GPU it was given. Every pair `passed`: the unit is created as
  before. Any pair `failed`: the attempt ends `capability`, reason `gpu-probe-failed: <image>
  on <kind> (<driver> <kernel> <vendor>:<device>): <the probe's reason>`, and its unit is never
  created (FS-587). The GPU's kind comes first, so a reason names it even where the host gives no
  facts (amended 2026-11-05, at the build session's question: areas 7.4's and 7.5's scenarios of
  a GPU kind academia cannot use, BS-524 and BS-551, read the kind from it, since academia's probe
  now runs before academia does). A pair with no result: drome probes it first, holding the attempt's resources, and
  then goes on as above.
- **The probe's unit**: the same image, given that one GPU as area 7.3 gives one, 1 processor,
  1,024 MiB, no network, `full` isolation, and the label's command with no arguments added, as
  the image's user. Its time limit is `drome serve --gpu-probe-seconds` (default 120); past it the
  unit is killed and the result is `failed`, reason `timed out after <n> s`. Exit 0 is `passed`;
  any other exit is `failed`, reason `exited <status>`.
- **One probe a pair**: a probe in progress for a pair is waited on by every other attempt that
  needs the pair, which then reads its result.
- **The job's log** records a `gpu-probe` record in the job whose attempt waited on it,
  `{"attempt", "probe", "result"}`, so a job's history says why it waited or failed.
- **At admission** (FS-336, FS-587): a node that runs an image on `gpus` of a `gpuKind`, where
  every GPU of that kind on the host is in a pair recorded `failed` for that image, is rejected
  `gpu-probe-failed`, naming the node, the image, the kind and each pair's facts. Admission resolves the
  image's digest from containerd; an image it cannot resolve is not checked here.
- **`GET /v0/gpu-probes`**, client `gpu_probes()`, lists every result, newest first; owner and
  members may read it. **`DELETE /v0/gpu-probes/<probe>`**, client `clear_gpu_probe(probe)`,
  owner only (403 `not-the-owner` for anyone else, nothing changed), removes a result, so its
  pair's next use probes again (FS-589).

### academia's labels and `academia probe`

- **`build.py`** sets the three labels when it builds the image: `org.drome.gpu.backend=xpu`,
  `org.drome.gpu.userspace=level-zero <version>; compute-runtime <version>`, the versions of
  the Debian packages `libze1` and `libze-intel-gpu1` read from the built root's
  `var/lib/dpkg/status`, as `contents()` reads them, and `org.drome.gpu.probe=["academia","probe"]`.
- **`academia probe`**: imports PyTorch, exits 1 with `academia probe: no xpu device` when
  `torch.xpu.is_available()` is false or no device is counted; otherwise multiplies two seeded
  256 × 256 float32 matrices on `xpu:0` and on the CPU, exits 1 naming the largest difference
  when it is above 1e-3, and otherwise prints `{"device", "name", "torch", "maxDifference"}` and
  exits 0. It speaks no unit protocol: drome reads its exit.

### For the test session

- **Seam `--test-gpu-facts <file>`**, in test builds only: a JSON object from a GPU's kind to its
  four facts, which drome takes instead of sysfs for that kind's GPUs. A production build refuses
  the flag. CI's stand-in GPU (area 7.3) has no DRM node, so without the seam its facts are null.
- **Test images** with probe labels are the test session's own, built with `ctr` as the other
  test images are; rebuilding one under the same name gives a new digest.
- **On homelab**, the test session runs a program node given the Arc with academia's image and
  records the probe `passed`, with its facts, in its PR, as area 7.4's GPU run was.

### As built in fixes-12, area 5.19 and area 7.6

PRs #241 and #243 (tests) and #242 (build, "Fixes #236 #238 #239 #240", merged as 8bcc104 on
2026-11-05), from `specs-fixes-12-v6` (= `specs-7.6-v3`; area 5.19 as `specs-5.19-v1`), where
these sections left it to the code:

- **#236**: `gateway::resuming_question` also takes a registration's question, `<call>-q`, so
  the attempt its answer starts reads it in `GET /v1/attempt` as `answered`. The restart path
  (`runner::go_on`) is untouched: a registration's attempt ends `blocked`.
- **academia 0.3.0** (`sha256:bd4daf4d…95adb620`, 2.57 GB archive): the model's `vocab_size` is
  the tokenizer's (#238); `--separator <line>` reads documents line by line, the tokenizer learnt
  over them as an iterator and the stream built as int32 ids (#239). argparse takes `---` for an
  option, so `academia pretrain` joins `--separator <line>` into `--separator=<line>` before
  parsing (`pretrain.joined`).
- **Area 7.6**: facts read at start from each GPU's DRM node; `gpu_probes.rs` reads the image
  config's `Labels`, and `prove()` runs in `runner::try_launch` and, for a Check, in
  `checker::try_run_check`, after the image is resolved and before the unit is created, one
  probe a pair under a lock per pair. The probe's unit is labelled `drome.role=gpu-probe` and is
  never the attempt's unit. Results are the table `gpu_probe` (a migration); a probe's id is
  `gp-<16 hex>`, `seconds` wall time, `output` the last 4 KiB of its output. A probe whose unit
  cannot be created records nothing, and the attempt fails `transient`, as any unit that cannot
  start. Admission is synchronous and reaches no containerd, so `POST /v0/apply` resolves the
  digest of every GPU node's image as the request arrives (`Drome.admission_images`); its
  refusal reads `/spec/nodes/<i>/program/image: gpu-probe-failed: <node> runs <image>
  (<digest>) on GPUs of the kind <kind>, and its probe failed on each of them: <kind> (<facts>,
  probe <id>): <reason>`. `DELETE /v0/gpu-probes/<probe>` answers `{"cleared": <probe>}` or 404
  `not-found`. `build.py` reads `libze1`'s and `libze-intel-gpu1`'s versions from the kept
  layer's `var/lib/dpkg/status`.
- **Area 5.19**: `dataset_import` refuses above 1 MiB before sending; `drome dataset import`
  streams with chunked transfer encoding in 1 MiB chunks (16.5 MiB peak for 64 MiB, debug build).
- **Test defects found by the build** (#243): four helpers read text drome keeps apart under
  OQ-22 from raw records (`academia.reason_texts`, `gpu_probes.ended_bodies`, BS-561's question),
  BS-561 counted a report a blocked attempt cannot make, and BS-575's `ru_maxrss` counted the
  forking behave process; areas 7.4 and 7.5 passed whole, 56 of 56, with the fixed helper.
- **On homelab's Arc** (example 14, `test/examples/14-gpu-probe/`): drome built from 8bcc104
  read the Arc as `i915`, `6.8.0-147-generic`, `0x8086:0x7d55`; the first job running academia
  0.3.0 on it was probed `passed` in 2.7 s (`xpu:0`, "Intel(R) Arc(TM) Graphics", torch
  2.15.0+xpu, difference 0.0) before its attempt started, and the second job ran with no probe.
- **CI**: PR #242's run 1522 failed four closed scenarios (BS-209, BS-285, BS-322, BS-561) to an
  85 s freeze of drome-ci-2 at 15:24 UTC, leases lapsing during it; each passed 10 of 10 on the
  same commit, and the owner merged on that reading (OQ-17).
- **Issues**: #236, #238, #239 closed by the merge; #237 by #243; #240 with this close-out.

## drome's API, from area 7.7

What area 7.7 adds, specified before its test session as the plan asks. Decided by the owner,
2026-11-05 (OPEN.md, OQ-58, "Yes, 1a to 4a"; issue #245): a GPU's library folders, bound read-only into a unit
given it; one academia image per backend, named by the node, refused by area 7.6's labels when
wrong; a CUDA GPU's facts reported by the image's probe and recorded with the pair; bfloat16
where native, else float32. Tried first on branch `oq58/desktop` (bed86d4), whose spike code may
seed the build: `Gpu.libraries` in `resources.rs`, `ACADEMIA_BACKEND` in academia, and
`build.py --variant cuda` with `code/academia/cuda/`.

**Meets** 7.7: FS-602 to FS-609. `GET /v0/build` lists `7.7`. SCHEMA.yaml is unchanged.

### What a GPU declares

- **`--host-resources`** (area 7.3): a GPU becomes `{"kind", "devices": [<path>...],
  "libraries": [<path>...], "backend": <text>}`, the two new fields optional. `libraries` is a
  list of absolute paths, each a folder on drome's host when drome starts; anything else makes
  drome refuse to start, `--host-resources: gpus/<i> (<kind>) names a library that is not a
  folder: <path>` (FS-603), as a missing device does. `backend` is free text, compared byte for
  byte with an image's `org.drome.gpu.backend`; omitted, it is null.
- **`GET /v0/hosts`**: each GPU gains `"libraries": [<path>...]` (empty when none) and
  `"backend"` (null when none), beside area 7.6's `facts`.

### A unit given the GPU

- **What it is given** (FS-335, FS-602): after the GPU's device nodes, each of its library
  folders is a mount of the unit's spec, `{"destination": <path>, "type": "bind", "source":
  <path>, "options": ["rbind", "nosuid", "nodev", "ro"]}`, for every unit given that GPU: an
  attempt, a Check's run and a probe's unit (area 7.6). A folder named by two of a unit's GPUs is
  bound once. The fence (area 1.2) is otherwise unchanged: the folders are the owner's, declared
  beside the devices, and read-only.
- **On WSL** the GTX 1650's device is `/dev/dxg` and its library folder `/usr/lib/wsl`; the
  image's `LD_LIBRARY_PATH` names `/usr/lib/wsl/lib`. On a Linux host with NVIDIA's own driver the
  folders would be the driver's library folder; that host is not here to try.

### The backend check

- **At admission** (FS-336, FS-604), beside area 7.6's `gpu-probe-failed`, from the same resolved
  image (`Drome.admission_images`): a node that runs an image whose `org.drome.gpu.backend` is
  `b`, given `gpus`, where every GPU of its `gpuKind` (of the host, when it names none) declares a
  backend and none declares `b`, is rejected: `/spec/nodes/<i>/program/image: gpu-backend-mismatch:
  <node> runs <image> (<digest>), whose backend is <b>, on GPUs of the kind <kind>, whose backend is
  <theirs>`. It is checked before `gpu-probe-failed`, and no probe is recorded.
- **At the attempt**, the same comparison runs before the probe (`gpu_probes.rs`, `prove()`), for
  an image rebuilt between admission and attempt: a GPU given whose backend differs ends the
  attempt `capability` with the same reason, no probe and no unit.
- **No check** when the image has no backend label or the GPU declares none: area 7.6's probe
  decides, as before.

### What a probe reports

- **Reported facts** (FS-605): when the probe's unit ends, drome reads the last non-empty line
  of its standard output; a JSON object whose `facts` is an object of string or null values is
  recorded, that object alone, as the result's `reported`; anything else, or no output, is
  `reported` null. The table `gpu_probe` gains the column (a migration); `GET /v0/gpu-probes`
  shows `"reported"` in each result. A failed probe's reported facts are kept the same way. The
  result is the exit status alone.
- **A GPU with no facts** (FS-606): a pair whose four facts are null is valid only for the drome
  process that recorded it. Each result records `started`, the time drome started when it was
  recorded; a pair with null facts whose newest result has a `started` before this drome's start
  is a pair with no result, and its first use probes it. A pair with any fact is unaffected.
- **Admission** (`gpu-probe-failed`) reads only results that are valid as above, so a GPU with no
  facts refused before a restart is probed again after it.

### academia, one image per backend

- **The backend** (FS-607): academia reads `ACADEMIA_BACKEND` from its image's environment,
  `xpu` unless set. `academia train`, `academia pretrain` and `academia probe` use the device
  `<backend>:0`, its availability from `torch.<backend>.is_available()`. A GPU of any kind is
  used: academia no longer compares the kind with `arc` (the `gpu-kind-unsupported` reason goes;
  BS-524 and BS-551 still see the kind named, by area 7.6's `gpu-probe-failed`, since the
  stand-in GPU's probe fails first). A GPU given that the backend does not see is `drome_fail`,
  class `capability`, `no <backend> device sees the GPU given (<kind>)`.
- **Two images**: `academia:<version>`, from `code/academia/Containerfile`, `ACADEMIA_BACKEND=xpu`,
  unchanged; and `academia:<version>-cuda`, from `code/academia/cuda/Containerfile`, built by
  `build.py --variant cuda` with no image builder, as the first is (zstd layers, FS-581). The CUDA
  image is the XPU image's recipe with PyTorch's CUDA build in place of its XPU one (the
  `cu132` index; torch at the XPU image's version, keeping sm_75), its own lock
  `code/academia/cuda/requirements.lock`, no Intel archive or package, and
  `ENV ACADEMIA_BACKEND=cuda` and `ENV LD_LIBRARY_PATH=/usr/lib/wsl/lib`. CUDA's driver library,
  `libcuda`, is never in it (FS-608).
- **Labels** (FS-590, FS-608): `build.py` sets `org.drome.gpu.backend=cuda`,
  `org.drome.gpu.userspace=cuda-runtime <version>`, the version of the distribution
  `nvidia-cuda-runtime` read from the built root's `opt/academia/venv` (its `*.dist-info/METADATA`),
  and the same `org.drome.gpu.probe`. The XPU image's labels are unchanged.
- **`academia probe`** on the backend: no device is `academia probe: no <backend> device`; the
  multiplication runs on `<backend>:0`. Its JSON line gains `"facts"` (FS-605): for `cuda`,
  `{"driver": <NVML's nvmlSystemGetDriverVersion, read with ctypes from the host's
  libnvidia-ml.so.1, null if it cannot be loaded>, "capability": "<major>.<minor>" of
  torch.cuda.get_device_capability(0)}`; for `xpu`, `{"driver":
  torch.xpu.get_device_properties(0).driver_version}`. academia adds no package for it.
- **Precision** (FS-609): on a GPU, bfloat16 when `torch.cuda.is_bf16_supported(including_emulation=False)`
  for `cuda`, always for `xpu` (as today), and float32 otherwise; on the CPU, float32. `academia
  train` loads the model in that dtype, as today it loads bf16 on a GPU; `academia pretrain`
  autocasts to bfloat16 when chosen and computes in float32 otherwise, never float16 (on the GTX
  1650, float16 autocast measured 5,800 tokens a second against float32's 21,000). `academia.json`
  of both gains `"precision"`, `"bfloat16"` or `"float32"`. The test-only
  `--test-native-bf16 yes|no`, accepted beside `--device cpu` alone, makes the choice as on a GPU
  with or without native bfloat16, and the run computes on the CPU in that dtype; it is compared in
  `run.json` as any option is.

### For the test session

- **The stand-in GPU** is area 7.3's, with area 7.6's seam for `g1`'s facts; a step that
  declares a library folder or a backend restarts drome with the GPU so declared, as BS-524's
  Given restarts it. `L` is made under the test's own folder, readable by the unit's user.
- **Test images** `backend-other`, `probe-facts` and `probe-facts-bad` are the test session's, built
  with `ctr` as area 7.6's are, with the backend label and a probe that writes the line and
  exits 0. **BS-585**'s programs are a shell command in `probe-ok`.
- **The CUDA image** is `DROME_ACADEMIA_CUDA_IMAGE`, or else `academia:<version>-cuda`, found as
  the XPU image is. CI's runners hold it beside the XPU image, built by `build.py --variant cuda`
  (about 2.7 GB compressed on the desktop's build); building it needs no GPU.
- **"In the image "academia-cuda""** (BS-593) runs the training node in the CUDA image, the rest
  as area 7.4's step.
- **BS-591**'s first result is recorded by a job run before the restart.

### For the example run

The run under test/examples/ that closes the area, on the desktop's GTX 1650, as the branch
`oq58/desktop` ran it (test/examples/desktop-cuda there):

- **The host**: drome built from the area's build commit as a service in the desktop's WSL 2
  distro, its `--host-resources` declaring the GPU `gtx1650`, devices `["/dev/dxg"]`, libraries
  `["/usr/lib/wsl"]`, backend `cuda`. Two settings of the host are the owner's and not drome's: a
  tmpfiles rule giving `/dev/dxg` the group `render`, mode 0660, since area 7.3 refuses a device
  whose group is root's; and a process kept attached to the distro from logon, since WSL stops a
  distro, drome with it, once no Windows process is attached.
- **What it shows**: a job running `academia:<version>-cuda` on the GPU probed `passed`, reporting
  the driver's version and compute capability `7.5`; a job running `academia:<version>` on it
  rejected `gpu-backend-mismatch`; `academia corpus`, `academia pretrain` of a tiny model and
  `academia train` of it on `cuda:0`, each accepted, `precision` `float32`; and the times and
  tokens a second, beside the branch's (6 min 24 s for 8.39M parameters on 5M tokens; 41 s for 300
  examples).

### As built in area 7.7

PRs #246 and #248 (tests) and #247 (build, "Fixes #244 #245", merged as 5cf90d2 on 2026-11-05),
from `specs-7.7-v2` (v1 with BS-595 training at learning rate 0.01, found by the build: at
academia's default 2e-4 the test model's loss did not fall in 20 steps), where these sections
left it to the code:

- **From the spike** on `oq58/desktop`: `Gpu.libraries`, the bind mounts, `code/academia/cuda/`
  and `build.py --variant`; the spike's `ACADEMIA_GPU_KIND` was dropped, academia no longer
  comparing kinds.
- **`resources::Gpu`** gains `libraries` and `backend` (`Gpu::new` for the plain case);
  `GET /v0/hosts` shows both, `[]` and null when not declared. A folder named by two GPUs of one
  unit is bound once. A `libraries` that is not a list, or a `backend` that is not a non-empty
  text, also stops drome's start.
- **Admission's images**: `Drome.admission_images` holds `gpu_probes::Resolved {digest, backend}`;
  `containerd::manifest_and_config` reads the manifest and config blobs without unpacking.
- **The backend check**: a node whose GPUs (of its `gpuKind`, or all of them) each declare a
  backend other than the image's label is refused before `gpu-probe-failed` is looked at; with no
  `gpuKind`, the reason names the GPUs' distinct kinds, comma-joined. In `prove()` the comparison
  runs before the claim is read, so an image with a backend label and no probe label is checked.
- **Reported facts**: the probe's last non-empty line of standard output, whatever its exit
  status, kept in the result's body as `reported` and in the column `gpu_probe.reported`
  (canonical JSON, null when none; one migration).
- **FS-606**: every result records `started`, the start time of the drome that recorded it;
  `gpu_probes::result_for` treats a pair whose four facts are null as having no result when
  `started` differs from this drome's, and admission reads results through it. A result from
  before 7.7 has no `started`, so a null-facts pair is probed once more.
- **academia 0.4.0**: `backend.py` holds the backend, the device, the precision choice and the
  probe's facts (NVML through ctypes; for `xpu`, the driver's version). `--test-native-bf16` is in
  `COMPARED`, so a checkpoint made under another choice is discarded. `build.py --variant cuda`
  reads `nvidia-cuda-runtime`'s version from the built venv's METADATA. On drome-ci-2,
  `academia:0.4.0` (2.39 GiB) and `academia:0.4.0-cuda` (2.68 GiB, labels `cuda`,
  `cuda-runtime 13.2.86`) were imported for CI; images built on another host carry other digests,
  their files holding their install times.
- **On the desktop's GTX 1650** (example 15, `test/examples/15-cuda-desktop/`): drome built from
  5cf90d2 in WSL 2, the GPU `gtx1650` = `/dev/dxg`, libraries `/usr/lib/wsl`, backend `cuda`. The
  first job on `academia:0.4.0-cuda` was probed `passed` in 3.8 s, reporting
  `{"driver": "610.74", "capability": "7.5"}`; a job on `academia:0.4.0` was refused
  `gpu-backend-mismatch` at admission with no probe; `academia pretrain` made 6,661,888
  parameters from 5M tokens in 7 min 05 s (about 11,800 tokens a second, the spike's 384 s for
  8.39M) and `academia train` tuned it on 300 examples in 43 s (the spike's 41 s), both on
  `cuda:0` in `float32`, Turing having no native bfloat16.
- **CI**: main's run 1545, on #248's merge, failed four closed scenarios (BS-329, BS-335, BS-399,
  BS-402) to timeouts while a BS-595 run shared drome-ci-2; each passed in #247's run 1547 on the
  same code, and main's run 1550 on 5cf90d2 was green (OQ-17).
- **Issues**: #245 closed with this close-out; #244 (area 5.20) closes with its example run.

## drome's API, from area 1.12

What area 1.12 adds, specified before its test session. Decided by the owner, 2026-11-10 (OPEN.md,
OQ-61, 1a to 4a; issue #249): the window read when a version is applied, a larger declared one
refused, a default of 8,192, and the value shown with its source; at the area's writing, the model
list as the one place read, and a server not reached refusing an undeclared window.

**Meets** 1.12: FS-610 to FS-620. `GET /v0/build` lists `1.12`. SCHEMA.yaml: `contextWindow` is no
longer required.

- **When**: in `apply` of a Model version that is new (FS-274: re-applying the same declaration
  sends nothing), before the version is recorded, so a refusal records nothing. A dry run reads
  as an apply does and records nothing. A version with no `endpoint` is not read (FS-617), nor a
  `claude-code:` version that declares `contextWindow` (FS-616, corrected at the build): its answer
  carries `window-not-checked` with the reason `Claude Code is not asked for a declared window`.
- **The model list** (FS-610): `GET <endpoint>/models` from drome's host, as `endpoint-models`
  sends it (FS-446, FS-500's header) but with no credential, and a timeout of 10 s. The entry is
  the one of `data[]` whose `id` is the Model's `model`, else the only entry. Its window is the
  first positive integer of `meta.n_ctx` (llama-server), `max_model_len` (vLLM) and
  `context_length` (OpenRouter); none is FS-612's default. Not reached: a connection error, the
  timeout, a status other than 200, or a body that is not JSON (FS-613).
- **Claude Code** (FS-611): one `claude` run as area 1.11 runs a request, under no job, with the
  system prompt empty and the one user message `Reply with the word ok.`, and no tools. The
  window is the `result` event's `modelUsage.<model>.contextWindow`, `<model>` the key that is
  the Model's `model` or, when there is one key, that one. `is_error` true, or no `result`, is not
  reached. Its upstream and connection records are appended to drome's own log under the call
  `window-<model name>-<version>`, and its cost is the answer's `windowRead.costUsd`; it is no
  job's spend.
- **What is recorded**: the version's object gains `window`, `{"tokens": <n>, "source":
  "declared" | "served" | "default"}`, given by `GET /v0/objects/Model/<name>` for each version and
  by the MCP tool `object`. Versions recorded before this area are `declared`, from their
  `contextWindow`. Every reader of a Model's window (`context.rs`, `admission.rs`, `receipt.rs`)
  reads `window.tokens`, not `spec.contextWindow`.
- **The answer to `apply`**: a Model's entry gains `window` as recorded, `warnings`, a list of
  `{"code", "declared", "served"}` (`window-below-served`) or `{"code", "reason"}`
  (`window-not-checked`), and `windowRead` when a read was made, `{"url" | "claude", "costUsd"}`.
  Refusals are the apply's own: `window-not-read` (`{"endpoint", "reason"}`) and
  `window-exceeds-served` (`{"declared", "served"}`).
- **The report** (FS-620): `GET /v0/jobs/<job>/report` gains `models`, one entry per Model version
  a node used, `{"model", "version", "window": {"tokens", "source"}}`.
- **For the test session**: the test model server serves `GET /models` from a listing the test
  sets (or a status), and records it; the fake claude's `result` event carries the `modelUsage`
  the test sets, or none.

### As built in area 1.12

PRs #260 and #261 (tests) and #262 (build, merged as 31f0332 on 2026-11-10; main's run 1574 green), from `specs-1.12-v3`, where this section left it to the code:

- **The read** is `api::model_window`, before the version is recorded, for a Model version not
  held yet whose schema and project pass; the decision is `windows::decide`, pure and unit-tested.
- **The window** is kept in the version's stored spec as `window: {tokens, source}`;
  `windows::tokens` is every reader's (budgets, admission's budget and `maxTokens` refusals, the
  receipt, a registration's next version), falling back to `contextWindow` for versions recorded
  before this area. A version with no endpoint and no window gets the default.
- **The apply's answer** gains `window`, `warnings`, `windowRead`, and `refusal` for a refused one.
- **Claude Code's read** reuses area 1.11's `prepare` and `exchange` under the call
  `window-<name>-<version>`, its upstream and connection records in drome's own log. A declared
  window on that wire is not read and carries `window-not-checked` (FS-616, `specs-1.12-v3`).
- **The report's `models`** lists each Model version an attempt started on.
- **Not shown against real servers**: closed on CI alone, at the owner's choice (2026-11-10);
  homelab's llama-servers (`meta.n_ctx`) and Claude Code (`modelUsage`) are first read when homelab's
  drome is upgraded for UC1's next run.
- **Issues**: #249 closed with this close-out.

## drome's API, from area 5.21

What area 5.21 adds, specified before its test session. Decided by the owner, 2026-11-10 (OPEN.md,
OQ-62, 1a to 4a; issue #250), and at the area's writing: natural order, binary by a zero byte,
skipping what is present, a changed file as a correction, a named file's path.

**Meets** 5.21: FS-621 to FS-629, and FS-593 and FS-594 as amended. `GET /v0/build` lists `5.21`.

- **An item's path** is a column of the item, null for an item with none; `supersedes` is area
  7.1's. The path is stored as the CLI sends it; the API refuses `malformed` a path that is empty,
  absolute, or holds a `.` or `..` part or a `\`.
- **One import, one request**: `POST /v0/datasets/<name>/import`, as the user who runs the CLI.
  The body is a stream of entries, each one line of JSON `{"path": <p>, "size": <n>}` and then
  exactly `n` bytes, until the body ends. drome stores each entry's bytes as they arrive (FS-124's
  digest), and only once the body has ended whole publishes one version holding the entries it
  added; a body that ends early, a malformed entry, or a refusal publishes nothing and leaves no
  item (FS-624). Per entry, against the Dataset's latest item at that path: the same digest is
  `present` and adds nothing; another digest adds an item superseding it; none adds an item. A
  path sent twice in one body: its second entry is `present`. The answer: `{"dataset", "version"
  (null when nothing was added), "items": [{"item", "path", "digest", "supersedes"}], "present":
  [<path>...]}`. `POST /v0/datasets/<name>/items` (one item, no path, its own version) is
  unchanged, and `dataset_import` uses it.
- **The CLI** `drome dataset import <name> <folder>` or `<file>...`: the folder is walked without
  following links, every path collected and sorted in natural order (FUNCTIONAL-SPECS.md, 5.21's
  terms) before anything is sent; each file is then opened, its first 8,192 bytes read for a zero
  byte, streamed in chunks of 1 MiB as its entry, and closed (FS-625). Skipped files never reach
  the API; a file named on the command line is never skipped as binary. The CLI adds `"skipped": [{"path", "reason"}]` to the answer it prints. A named file's
  path is resolved against the current directory and refused (exit 2) when it falls outside it
  (FS-626). Exit status: 0 when the API answered (whatever it added), 1 when it refused, 2 when a
  file could not be read or a path is outside, 3 when the socket is not reached.
- **Where a path shows** (FS-629): `GET /v0/datasets/<name>/items/<n>` and `…/versions/<v>` give
  `path` and `supersedes` for each item; `lineage()` names them beside the digest; `GET
  /v1/attempt` gives each Dataset input `{from, artifact, item, path, supersedes}`; an agent's
  input line for a Dataset item is `drome: input from <dataset> item <n> <path>, <digest>:` with
  `supersedes <m>` after the path when it has one, and the path left out when it has none.

### As built in areas 5.21 and 5.22

PRs #260 and #261 (tests) and #262 (build, merged as 31f0332 on 2026-11-10; main's run 1574 green), from `specs-5.21-v1`, `specs-5.22-v1` and `specs-5.19-v2`, where these sections left it to
the code:

- **The import** (`datasets.rs`): `POST /v0/datasets/<name>/import` reads its body as a stream,
  each entry stored with `Store::writer`, and `Db::import_entries` publishes one version in one
  transaction. An entry's head is at most 64 KiB. Natural order breaks a tie of leading zeros by the
  bytes.
- **The CLI** walks the folder without following links, sorts, checks every file readable (opened
  and closed, one at a time), then streams one chunked request; a file that fails mid-body closes
  the socket, so drome publishes nothing. Anything in a folder that is neither file, folder nor link
  is skipped as `not a file`; a hidden link is listed `hidden`.
- **Paths**: `ReadyInput` gains `item`, `path`, `supersedes` and `generation`; lineage gains
  `inputs`, the node's Dataset items with their labels and `deleted`.
- **Generations** (5.22): one migration remakes `dataset_item` and `dataset_series` with
  `generation` in their keys and adds `dataset_deletion` and `dataset_erased`; a name's generation is
  one more than its deletions, so every Dataset query keeps its shape. A name reads as deleted while
  its last deletion's manifest version is the highest; a Dataset applied again registers its
  manifest's next version. An erased payload answers 410 `deleted` with the record unless something
  holds it again; start-up removes erased payloads again. Unknown and deleted names answer 404
  `unknown-dataset` on every Dataset route.
- **`in-use`**: unfinished jobs whose admission pinned the Dataset or whose declaration reads or
  appends to it, and Schedules not cancelled whose job does.
- **Test fixes** (#261, approved by the owner): BS-603 reads `refused`, BS-602 registers
  `chk-accept` once, BS-618 waits for its job's final state before the delete.
- **Issues**: #250 and #258 closed with this close-out.

## drome's API, from area 7.8

What area 7.8 adds, specified before its test session. Decided by the owner, 2026-11-10 (OPEN.md,
OQ-68, 1a, 2a; issue #256), and at the area's writing: the Check judges shape alone.

**Meets** 7.8: FS-630 to FS-634. `GET /v0/build` lists `7.8`. drome is unchanged: a Check runs
`academia validate` as it runs `academia check` (area 7.4).

- **`academia validate --kind chat|corpus [--separator <line>] [<file>]`**, in
  `src/academia/validate.py`: `chat` reads the file with `examples.items_of` and judges each with
  `examples.problem`, the functions `train` calls (FS-631 holds by construction, and the tests show
  it); `corpus` with `pretrain.text_problem`, then, with `--separator`, `pretrain.split` for a
  document. Lines are printed in file order, one per bad example, on standard output. Exit 0, 1,
  or 3 for its own arguments or an unreadable file, as `academia check`'s parser does.
- **The default file** is `/run/drome/output`, where a Check finds the output it judges.
- **The image**: academia's version rises to the next minor; both images (XPU and CUDA) carry it.

## drome's API, from area 5.22

What area 5.22 adds, specified before its test session. Decided by the owner, 2026-11-10 (OPEN.md,
OQ-71, 1a, 2a, 3b): the name freed, the content erased unless held elsewhere, lineage kept; refused
while in use; the owner alone, from the CLI, the API and the MCP server.

**Meets** 5.22: FS-635 to FS-639. `GET /v0/build` lists `5.22`.

- **A Dataset gains a generation.** The tables of Datasets, versions and items are insert-only, so
  a delete removes no row: it inserts a `dataset_deletion` record, `{dataset, generation, at, by,
  items, erased, kept}`, and every read by name sees only the newest generation that has no
  deletion. `apply` of a Dataset whose name's newest generation is deleted registers generation
  n+1, version 0, its items numbered from 1. Lineage and the log name items by digest and
  `(dataset, generation, item)`, so a past job's lineage still finds its rows, and adds `"deleted":
  true` for a deleted generation (FS-637).
- **`DELETE /v0/datasets/<name>`**: the owner only (`not-the-owner`, 403, before anything is read);
  `unknown-dataset` (404); `in-use` (409) with `{"jobs": [...], "schedules": [...]}`: every job not
  in a final state whose admitted inputs or `appendsTo` name the Dataset, and every Schedule not
  ended whose job declares either (FS-638). Otherwise, in one transaction: the deletion record,
  then each item's payload removed through the eraser (area 6.5) unless its digest is held by an
  item of a generation not deleted, or by an artifact a job published. Answer `{"dataset",
  "generation", "items", "erased", "kept"}`. Resolving an erased payload returns the deletion
  record, as an erasure's reference returns the erasure record.
- **The CLI** `drome dataset delete <name>`: prints the answer; exit 0, 1 on a refusal, 3 when the
  socket is not reached.
- **The MCP tool `dataset_delete`**: argument `dataset`; the answer as the result's text, a refusal
  with `isError` true, as every tool's (area 5.9). Its description says the delete cannot be
  undone, and that only the owner may make it.

### As built in area 7.8

PRs #260 and #261 (tests) and #262 (build, merged as 31f0332 on 2026-11-10; main's run 1574 green), from `specs-7.8-v2`:

- **`academia validate`** uses `check.Parser` (exit 3) and `pretrain.joined` for `--separator`;
  `--separator` with `--kind chat` is refused.
- **academia 0.5.0**: `academia:0.5.0` (2.39 GiB) and `academia:0.5.0-cuda` (2.68 GiB) imported on
  drome-ci-2 for CI. Not yet on homelab or the desktop.
- **Issues**: #256 closed with this close-out.

## drome's API, from area 1.13

What area 1.13 adds, specified before its test session. Decided by the owner, 2026-11-10 (OPEN.md,
OQ-65, 1a, 2a; issue #253), in batch 2 with areas 1.14 and 1.15; at the area's writing, an MCP
server's descriptions read once at the apply.

**Meets** 1.13: FS-640 to FS-645. `GET /v0/build` lists `1.13`. SCHEMA.yaml: a Tool's
`description` and `parameters`.

- **A Tool version's definition** is recorded with the version, `definition: {"description",
  "parameters", "source": "declared" | "served" | "drome"}`, given by `GET /v0/objects/Tool/<name>`.
  A declared `description` without `parameters`, or the reverse, takes the missing one from the
  server; a Tool declaring both is not read. `tool_definitions` (`gateway.rs`) offers it in place of
  `"<name> (<class> tool)"` and `{"type": "object"}`; a Tool recorded before this area keeps those.
- **The read** (FS-641): at `apply` of a new Tool version with an `mcp://` endpoint, one MCP session
  (`initialize`, `tools/list`) as `mcp.rs` opens one for a call, with the Tool's credential as a call
  carries it, and a timeout of 10 s; the entry whose `name` is the Tool's; its `description` and
  `inputSchema`. Refusals: `definition-not-read` (`{"endpoint", "reason"}`) and
  `parameters-not-a-schema`; a dry run reads and records nothing.
- **drome's paragraph** (FS-644), after a sandbox Tool's description and a blank line, fixed text:
  "Code you run here may read this node's inputs and nothing else: `drome-input list` prints each
  input's name and digest, and a Dataset item's number and path; `drome-input read <name>` writes
  its bytes to standard output. The sandbox reaches no network and calls no tool."
- **`drome-input`** (FS-645): a static binary drome builds, placed read-only at
  `/run/drome/bin/drome-input` in every sandbox unit, with `/run/drome/bin` first on the unit's
  `PATH`. It speaks to the sandbox's socket (area 1.2), `GET /v1/attempt` for the list and
  `GET /v1/artifacts/<digest>` for a read, so every read is recorded as any is. Exit 0, 1 for a name
  the attempt may not read, 3 when the socket is not reached.

### As built in area 1.13

PRs #263 and #265 (tests) and #264 (build, merged as aa8f282 on 2026-11-11; main's run 1601 green), from `specs-1.13-v1`, where this section left it to the code:

- **The definition** is kept in the version's spec as `definition`; `GET /v0/objects/Tool/<name>`
  gives it at the top as well, with the Tool's `class`. `source` is `served` when the read filled
  either part. A Tool declaring nothing that is not read gets "<name> (<class> tool)" and
  `{"type": "object"}`; a sandbox Tool, that and the paragraph, which ends its recorded description.
- **The read** is made by an apply only, never a dry run, which records nothing.
  `definition-not-read` is given only when every other rule passes, naming the endpoint and the
  error with its causes.
- **`drome-input`** is one file, `code/crates/drome/input/drome-input.rs`, standard library only,
  compiled static by drome's build script and embedded in drome, written to `<state>/bin/input/`
  and mounted read-only at `/run/drome/bin`. `list` prints `name<TAB>digest`, an item
  `dataset<TAB>n<TAB>path<TAB>digest`; `read` takes an input's name, an item's path, `dataset/n`
  or `dataset/path`.
- **Closed-area fixtures**: `base-notify` and BS-216's `t1` declare a description and parameters
  (PR #265), as does `hard_kill.rs`'s channel, so FS-642 applies them without a read.
- **Not done here**: how code writes an output (OQ-65's 2a, last part) waits for OQ-67, in batch 3.
- **Issues**: #253 stays open until batch 3 adds the output sentence.

## drome's API, from area 1.14

What area 1.14 adds, specified before its test session. Decided by the owner, 2026-11-10 (OPEN.md,
OQ-63; issue #251); at the area's writing, a command with input text and drome's definition.

**Meets** 1.14: FS-646 to FS-655. `GET /v0/build` lists `1.14`. SCHEMA.yaml: `endpoint: drome:ssh`,
`ssh.hosts`, and a compensation's `command`.

- **Where it runs** (OQ-63, 1a): drome's own binary serves it, `drome tool ssh`, an MCP server over
  Streamable HTTP on a loopback port, started by drome at its first call and kept while drome runs.
  The proxy calls it as any `mcp://` Tool (`tools/call`, the idempotency key in `_meta`), so the
  intent, approval, label and settlement rules of area 1.2 apply unchanged; the Tool's version and
  the credential's value travel with each call, as a credential travels (FS-58), and nowhere else.
- **A call**: arguments `{"host", "command", "stdin"?}`. The server finds the host in the version's
  `ssh.hosts` or answers `host-not-listed` before connecting; connects to `address:port`; compares
  the presented key with `hostKey` and answers `host-key-mismatch` before authenticating; logs in
  as `user` with the private key (OpenSSH format) the credential holds, or answers `login-refused`;
  runs `command` in one exec channel, writes `stdin` and closes it. Result:
  `{"exitStatus", "stdout", "stderr", "stdoutOmitted", "stderrOmitted"}`, each stream its first
  1,048,576 bytes and the count left out. A non-zero exit is a result, not an error.
- **The timeout** (FS-651): `timeoutSeconds` bounds the command's run; at it the channel is closed
  with the signal `TERM`, then the session, and the result is an error `timed out` with what was
  written.
- **Compensation** (FS-653): area 2.3's question offers `accept` when the version declares
  `compensation.command`; on accept, drome's own act calls the same server with `{"host": <the
  act's host>, "command": <compensation.command>}` and the call id `<question>-comp`.
- **Target** (FS-654): an ssh Tool's `targetArg` is `host`, whatever the manifest says.
- **Definition** (FS-655): `source: "drome"`; description "Runs one command on one of these hosts
  over ssh and answers its exit status, standard output and standard error, each cut at 1 MiB:
  <names>. A command may read `stdin`." then the manifest's; parameters `{"type": "object",
  "properties": {"host": {"enum": [<names>]}, "command": {"type": "string"}, "stdin": {"type":
  "string"}}, "required": ["host", "command"]}`.
- **For the test session**: an ssh server in test/doubles/ (Python's `asyncssh`, in the venv CI
  builds), serving each of `h1` and `h2` on its own loopback port with a host key the test makes,
  accepting one public key for the user `t`, recording connections, logins, commands and stdin, and
  running each command with `/bin/sh -c` in a scratch folder.

### As built in area 1.14

PRs #263 and #265 (tests) and #264 (build, merged as aa8f282 on 2026-11-11; main's run 1601 green), from `specs-1.14-v2`, where this section left it to the code:

- **`drome tool ssh`** is a child of drome (PR_SET_PDEATHSIG), restarted if it has died; the ssh
  client is russh 0.64 with `ring`. The version's hosts and timeout travel in `_meta["drome/ssh"]`,
  the key in `Authorization`, base64. The proxy waits for the timeout plus 45 s.
- **Refusals and errors** are MCP results with `isError` and `structuredContent: {"error",
  "reason", "host"}`; an unreachable host is `connection-failed`; a key that does not parse, or
  no credential, is `login-refused` before connecting. The default timeout is 300 s.
- **Compensation**: an acts call's intent names it as `{"tool", "version", "command"}`, so the
  stale effect's question offers accept for `ssh@<version>`; a `compensation.command` on any other
  Tool is refused at the apply.
- **Change to closed code (area 2.3)**: a stale effect node with an acts call still being made
  (intent, no settlement) is handled once that call ends, never re-derived past it (FS-143).
- **Not shown against real hosts**: closed on CI; homelab's hosts are first reached at UC1's next run.
- **Issues**: #251 closed with this close-out.

## drome's API, from area 1.15

What area 1.15 adds, specified before its test session. Decided by the owner, 2026-11-10 (OPEN.md,
OQ-64, 1a to 3a; issue #252); at the area's writing, the VM's login, forwarded ports and CI
emulating.

**Meets** 1.15: FS-656 to FS-664, FS-682 and FS-683. `GET /v0/build` lists `1.15`. SCHEMA.yaml: a sandbox Tool's `vm`.

- **The image** drome ships, `drome-vm:<drome's version>`: Ubuntu 24.04 with `qemu-system-x86`,
  `openssh-client` and the driver, built by `code/vm/build.py` as `code/academia/build.py` builds
  academia's, zstd layers, and imported into containerd's namespace `drome` as academia's
  images are. A VM sandbox's unit runs it; a sandbox Tool declaring `vm` names no image.
- **The disk** (FS-656, FS-657): at admission, `vm.disk` (and `vm.key`) must be stored items
  (`unknown-item`). At `boot`, drome hard-links the stored item into the sandbox's directory, mounted
  read-only at `/run/drome/vm/disk`, and the driver starts QEMU with `-snapshot`, so the VM's writes
  go to a temporary file in the unit and the item is never written. Its read is recorded as the
  attempt's, once, at the first `boot`.
- **The driver**, the unit's command, takes each call as the sandbox protocol gives it (one JSON
  object on stdin, area 1.2):
  - `boot`: QEMU with `-m <memoryMiB>`, `-smp <cpus>`, `-nographic`, `-accel kvm` when the unit has
    `/dev/kvm` else `-accel tcg`, and user-mode networking (`-netdev user`) with one `hostfwd` per
    port, local ports chosen free from 10022 (with `vm.address`, `-netdev user,net=<its /24>`,
    the gateway at `.254`, or `.253` when the VM is `.254`, and each `hostfwd` to `vm.address`;
    FS-664); waits until a login answers, at most 300 s; answers
    `{"ports": {"22": <n>, ...}}`. A second `boot` in the attempt answers the same ports.
  - `vm`: `ssh -p <port for 22> <user>@127.0.0.1 <command>`, with `StrictHostKeyChecking=no` and
    `UserKnownHostsFile=/dev/null` (FS-662), the key from `/run/drome/vm/key` when `vm.key` names
    one; the answer as FS-646's, cut as FS-650's.
  - `run`: `/bin/sh -c <command>` in the unit, answered the same way.
  - `put`: the input read through the sandbox's socket, then written into the VM over the same ssh
    (`cat > <path>`).
  - Unknown actions, or `vm`/`put` before `boot`, are errors naming the action.
- **KVM** (FS-661): `--host-resources` gains `"kvm": true`, which drome checks at start (`/dev/kvm`
  exists and opens); `GET /v0/hosts` shows it. A VM sandbox unit with `vm.kvm: true` is given
  `/dev/kvm` as a device of its spec; admission's `no-kvm` names the Tool. No other unit is ever
  given it.
- **KVM through its group** (FS-682, FS-683; decided by the owner, 2026-11-12, from homelab's run
  of 2026-11-11, where a unit could not open the host's `root:kvm 0660` node and QEMU emulated):
  - **The unit**: a VM sandbox unit given `/dev/kvm` also maps the device's host group in its user
    namespace, one unit gid from 65536, and its process holds it as a supplementary group, as
    "What the host offers" does for a GPU's devices (`hold_groups`). For isolation (FS-52),
    `/dev/kvm` and its group are, in such a unit, allowed as a declared GPU's are.
  - **drome's start check** becomes the GPU devices' check, replacing "exists and opens":
    `/dev/kvm` must exist and be a character device whose group is not root's and can both read
    and write it; drome's own user need not be in that group. A refusal names what failed and
    adds that removing `kvm` from `--host-resources` lets drome start, VM sandboxes then emulating
    (a Tool declaring `vm.kvm: true` is then refused `no-kvm`).
  - **The driver's boot**: when `/dev/kvm` is present in the unit, it opens it read-write and asks
    `KVM_GET_API_VERSION` (12); either failing answers `{"error": "kvm-unusable", "reason":
    "/dev/kvm was given to this VM sandbox but <cannot be opened for reading and writing: <errno>
    | does not answer as KVM>; declare vm.kvm: false in the Tool to boot it emulated"}` and starts
    no QEMU. `-accel tcg` only when the unit has no `/dev/kvm`. No fallback.
  - **For the test session**: drome-ci gets a stand-in `/dev/kvm`, c 1:3 (`/dev/null`'s numbers),
    `root:kvm 0660`, through the same `tmpfiles.d` entry as `/dev/drome-gpu0`, the owner's to add
    since it needs root. It opens but answers no KVM ioctl, so BS-658 fails the boot there. On
    homelab, whose `/dev/kvm` is real, BS-658 would boot: it is CI's; homelab's real KVM is shown
    by test/examples/17-vm-kvm, run again, with QEMU's `-accel kvm` read on the host. drome-ci-2,
    if its WSL has a real `/dev/kvm`, cannot take the stand-in; CI runs on drome-ci.
- **The fence**: the unit's network namespace is unchanged (loopback only, area 1.2); QEMU's
  user-mode network is a process inside it, so the VM reaches what the unit reaches, which is
  drome's socket and nothing else (FS-660).
- **Definition** (FS-663): `source: "drome"`; description naming the four actions, their arguments
  and the forwarded ports, then the manifest's, then area 1.13's paragraph; parameters `{"type":
  "object", "properties": {"action": {"enum": ["boot", "run", "vm", "put"]}, "command": {"type":
  "string"}, "input": {"type": "string"}, "path": {"type": "string"}}, "required": ["action"]}`.
- **For the test session**: the test image is a stock OpenWrt x86-64 image, a test fixture fetched
  by its digest into the runner's cache, with a first-boot script setting the hostname `testvm` and
  a test page on port 80; `test-key-image` is the same with root's password login disabled and the
  user `t` accepting a test key. CI emulates; homelab's run shows KVM and UC1's image.

### As built in area 1.15

PRs #263 and #265 (tests) and #264 (build, merged as aa8f282 on 2026-11-11; main's run 1601 green), from `specs-1.15-v3`, where this section left it to the code:

- **The image** `drome-vm:0.1.0` is built by `python3 code/vm/build.py` (`code/vm/Containerfile`,
  ubuntu:24.04 pinned as academia's, with qemu-system-x86, qemu-utils, openssh-client, python3),
  68 MiB compressed; imported on drome-ci only.
- **The unit**: memory limit the VM's `memoryMiB` plus 1 GiB, a 512 MiB tmpfs at /var/tmp (QEMU
  keeps `-snapshot`'s writes there). At a boot the item is hard-linked (or copied) into the
  sandbox's folder as `vm/disk` and `vm/key` beside `vm/config.json`; the first boot records each
  as an `input` read.
- **The driver** is `code/vm/driver.py`: QEMU `-machine pc`, IDE disk with `snapshot=on`, e1000,
  user networking with `restrict=on`; local ports from 10022; with `vm.address` the network is its
  /24, QEMU at .254 (.253 when the VM is .254), DHCP from .100. A boot waits up to 300 s for
  `ssh true`; `vm` and `run` stop at 600 s.
- **KVM**: `--host-resources` takes `"kvm": true`, and drome does not start unless /dev/kvm opens
  (replaced by the group check below, FS-682); `GET /v0/hosts` gives `resources.kvm`; `no-kvm` is a reason of admission naming the Tool.
- **Load**: CI emulates; each boot keeps a CPU busy 30 to 60 s, so timing scenarios elsewhere may
  flake beside them (drome-ci's load reached 13 to 15 on 6 CPUs).
- **KVM through its group** (FS-682, FS-683): PRs #271 (tests) and #272 (build, merged as abccf3e
  on 2026-11-12; its run 1627 green, on the tree of main abccf3e), from `specs-1.15-v4`, where the
  section above left it to the code:
  - **The start check** (`resources.rs`, `kvm_device`) is the GPU devices': `/dev/kvm` a character
    device whose group is not root's and can read and write it; its numbers and group are kept on
    `Inventory.kvm_device`. A refusal ends "remove kvm from --host-resources to start drome
    without it: VM sandboxes then boot emulated, and a Tool declaring vm.kvm: true is refused
    no-kvm".
  - **The unit** (`units.rs`, `sandbox_spec`) is given the host node by its own major and minor
    (no longer a fixed 10:232); in a user namespace its host group is mapped alone at unit gid
    65536 and held in `additionalGids`. A sandbox unit is never given GPUs, so the gid is never
    shared. **Every call's exec holds the group too** (`units::exec_process_holding`,
    `units::sandbox_groups`), worked out again at each call from the Tool and the profile;
    without it, `run` could not open `/dev/kvm`.
  - **The driver's boot** (`kvm_given`) opens `/dev/kvm` read-write and asks `KVM_GET_API_VERSION`
    (12); a failure answers `kvm-unusable`, the errno or the ioctl's answer in parentheses, and
    starts no QEMU.
  - **The image**: `drome-vm:0.1.0` rebuilt with the new driver, its version unchanged; drome-ci
    and homelab rebuilt it with `code/vm/build.py`.
- **Closed** on 2026-11-12, after homelab's run (test/examples/17-vm-kvm, runs/2026-11-12.md):
  drome abccf3e, `ubuntu` in no `kvm` group, QEMU ran `-accel kvm` holding the group, UC1's image
  booted in 19 s (37 s emulated) and answered `192.168.1.1/24`. Issue #252 closes with this.

## drome's API, from area 2.6

What area 2.6 adds, specified before its test session. Decided by the owner, 2026-11-10 (OPEN.md,
OQ-67, 1a, 2a, 3a narrowed; issue #255) and 2026-11-11 at the area's writing (1b, 2a, 3a), with
OQ-65's output sentence (2a's last part; issue #253), in batch 3 with area 2.7.

**Meets** 2.6: FS-665 to FS-676. `GET /v0/build` lists `2.6`. SCHEMA.yaml: a node's `outputs`
(`name`, `file`, `checks`, `labels`) and an input's `output`.

- **Admission** (FS-665, FS-672, FS-673) refuses, before any attempt, `output-declaration`
  (`{"node", "output", "reason"}`: a repeated name, `answer`, a `file` on a node granted no
  sandbox Tool, none on one granted one), an input naming an output its producer does not declare
  (as FS-131's edge to nothing, naming the output), and a declared label less restrictive than the
  attempt's reads give, as FS-158's lowering.
- **`drome_publish`** (FS-666), drome's own tool, offered as FS-388's are, only to an agent node
  declaring outputs: `{"name"}`, an enum of the node's output names, plus a required `content`
  (string) when the node is granted no sandbox Tool. Its result is `{"name", "digest", "bytes"}`.
  Refusals, as a tool result with `isError`: `output-not-declared`, `output-file-missing` (`{"path"}`).
  With a sandbox, drome reads the file from the attempt's sandbox unit (its working directory, which
  lasts the attempt), the call a read, never an act.
- **What an attempt holds**: one artifact per output name, the latest publish replacing the earlier;
  stored as the attempt's, referenced by nothing, until the attempt ends. Then `output-missing`
  (`{"outputs": [...]}`, FS-670) or the checker: each named output's `checks`, each run as any Check
  with the output at `/run/drome/output`, and the node's contract on the final answer (FS-671);
  published in one transaction, or none.
- **`drome-output`** (FS-669): `drome-output <name> <file>`, a static binary beside `drome-input` at
  `/run/drome/bin/drome-output`, `/run/drome/bin` mounted in program units too. It sends
  `POST /v1/output` on the unit's socket with `{"name": <name>}` and the bytes, which a program
  without a name sends as its final answer as before (area 1.2's protocol). Exit 0, 1 for a name the
  node does not declare, 3 when the socket is not reached.
- **Reading** (FS-672): a request's input line for a named output reads `drome: input from
  <node>/<output>, <digest>:`, or `… <node>/<output> is <digest>; read it with drome_read`;
  `drome-input list` names it `<node>/<output>`. `lineage()`, `GET /v1/attempt`'s inputs and a
  node's record name the output.
- **A node's state** in `GET /v0/jobs/<job>` gains `outputs`: `{<name>: {"digest", "labels"}}` for
  its published attempt, beside its final answer.
- **Supersession** (FS-674): each named output is superseded by the one of the same name;
  FS-142's digest test applies per output, so a consumer is stale only for the one it read.
- **Keeping one** (FS-675): no new API; `drome_append`'s item `{"reference": <digest>}` of an
  output the effect node read.
- **The paragraph** (FS-676) gains, after its `drome-input` sentences: "To hand over a file as one
  of this node's outputs, write it at the path that output's `file` names, then call
  `drome_publish` with the output's name."
- **For the test session**: the test model's script can call `drome_publish`; a sandbox Tool's
  script can write files in its working directory; a program's script can run `drome-output`.

### As built in area 2.6

PRs #266, #268 and #269 (tests) and #267 (build, merged as 0d4d420 on 2026-11-11; the tests' last PR merged as 5c00dea, its run 1623 green), from `specs-2.6-v2`, where this section left it to the code:

- **The sandbox's working directory** is `/tmp`, the one folder a read-only root lets a unit
  write, lasting the attempt; every exec runs there, and a named output's `file` is relative to it.
  drome reads a published file, and writes back an amending node's last outputs (FS-681), with
  `drome-loop read` and `drome-loop write`, subcommands of the loop binary every sandbox unit
  mounts at `/.drome/loop`.
- **`drome-output`** is `drome-input` under a second name (a symlink, dispatched on argv[0]);
  program units now mount `/run/drome/bin` too. It sends `POST /v1/output?name=<name>`, streamed.
  Exit 0; 1 for an undeclared name (`output-not-declared`) or any refusal; 2 for usage or an
  unreadable file; 3 for the socket.
- **What an attempt holds** is a `held` record `{attempt, name, artifact, bytes}` per publish, the
  latest of each name counting. Named outputs are published as `publication` records carrying
  `output`, in the one append that ends the attempt (the final answer's first); every reader of
  "the node's output" (staleness, complaints, acceptance, the stopper, fan-out) skips them.
- **The checker** checks missing outputs first (`output-missing`, class `capability`), then the
  node's contract on the final answer, then each named output's Checks in declaration order; the
  first failure ends the attempt as a contract failure does.
- **Supersession per output** (FS-674): each named output has its own `supersession` record
  carrying `output`, read by those whose input names it; past the first readers the staleness
  chain goes on only through a node's final answer.
- **Labels** (FS-673): a declared confidentiality below the node's Dataset inputs, or `integrity:
  trusted` over an untrusted input, is refused at admission, `labels-lowered`.
- **Refusal reasons** `output-declaration` and `amend-on-program` are objects `{"code", "node",
  "output"?, "reason"}` in `reasons`; all others stay strings.
- `GET /v0/jobs/<job>` gives every node `outputs`; `lineage()` and `GET /v1/attempt` give an
  input's `output`. `drome.manifests` was regenerated from SCHEMA.yaml.
- **Issues**: #253 and #255 closed with this close-out.

## drome's API, from area 2.7

What area 2.7 adds, specified before its test session. Decided by the owner, 2026-11-10 (OPEN.md,
OQ-66, 1a, 2a, 3a; issue #254) and 2026-11-11 at the area's writing (4a), in batch 3 with area 2.6.

**Meets** 2.7: FS-677 to FS-681. `GET /v0/build` lists `2.7`. SCHEMA.yaml: `recovery.amend`.

- **Admission** (FS-677) refuses `amend-on-program` (`{"node"}`).
- **The last outputs** (FS-678, FS-679): the outputs of the node's most recent attempt that handed
  any over, published or failed. They are read by the new attempt as inputs are (FS-63, FS-156),
  recorded in its lineage as `last-output`.
- **The lines** (FS-678), after the node's inputs and before the task's failure lines: for each,
  `drome: your last output <name>, <digest>:` and the content, or `drome: your last output <name> is
  <digest>; read it with drome_read` when the whole would not fit the budget, as a spilled input;
  `answer` names the final answer, first.
- **A changed input** (FS-680): for each input whose replacement re-derived the node, `drome: input
  <name> changed since your last output: <old digest> is now <new digest>`, `<name>` as the input's
  own line names it, after the last outputs' lines.
- **In a sandbox** (FS-681): before the attempt's first sandbox call, drome writes each last named
  output at its `file` in the unit's working directory, making the folders it needs.

### As built in area 2.7

PRs #266, #268 and #269 (tests) and #267 (build, merged as 0d4d420 on 2026-11-11; the tests' last PR merged as 5c00dea, its run 1623 green), from `specs-2.7-v3`, where this section left it to the code:

- **The lines** follow the inputs and come before the approval and failure lines. Last outputs,
  whole or spilled, are recorded as reads `as: last-output`, which count toward labels and let
  `drome_read` reach them. The changed-input lines compare the attempt's inputs with the `ready`
  record in force when the last outputs' attempt started.
- **Change to closed behaviour (areas 1.5, 1.9 and 4.7)**, decided by the owner 2026-11-11 at the
  build: FS-116 and FS-499 also apply to the attempt an answer starts after an FS-102 block, a new
  attempt after a failure; with `seeFailure: true` its first request carries the failure's line and
  what the Check wrote before the question and its answer, as FS-502 places it. A failure the task
  gave in order to ask (`underspecified`, `upstream`) is the question itself, and the failure shown
  is still the one before it (FS-502, BS-455).
- **Test corrections at the build**: BS-645, BS-646 and BS-654 have "owner" answer FS-102's question
  before the next attempt (`specs-2.6-v2`, `specs-2.7-v2`), and BS-654 names the question of `p1`,
  since `n1`'s complaint keeps its own open (`specs-2.7-v3`).
- **Issues**: #254 closed with this close-out.

## drome's API, from area 5.23

What area 5.23 adds, specified before its test session. Decided by the owner, 2026-11-10 (OPEN.md,
OQ-69, 1a, 2b; issue #257) and 2026-11-12 at the area's writing: the text drafted with the specs,
the skill making Datasets, Checks and Tools, reference files, and the program node's inputs and
answer specified.

**Meets** 5.23: FS-684 to FS-687. `GET /v0/build` lists `5.23`. FS-512 and FS-513 amended.

- **The skill's files**: the five files under `specs/skills/drome-create-job/` are copied, unchanged,
  to `code/crates/drome/skills/drome-create-job/`, replacing its `SKILL.md`, and included at compile
  time as `SKILL.md` is today; the entry lists the five, `SKILL.md` first, the others in name order,
  each with its digest and size. Unlike area 5.10's skill, the build session does not write this
  text: a change to it is a spec change, made under `specs/` and copied again. Since area 5.25 the
  text lives under `code/crates/drome/skills/` alone, written by the coordinating session and
  reviewed by the owner there; `specs/skills/` is removed.
- **Every surface serves them**: `GET /v0/skills/drome-create-job/<file>`, `drome skill get`, and
  the MCP server's `resources/list` and `resources/read` (`skill://drome-create-job/<file>`,
  `text/markdown`), as FS-445 serves a skill's files.
- **The tests read the specs' copy** from the tree they run in, `specs/skills/drome-create-job/`, so
  BS-659 fails when the two differ. Since area 5.25, the crate's copy,
  `code/crates/drome/skills/drome-create-job/`.
- **`drome-input` in a program's unit** (FS-686): as built in area 2.6, `/run/drome/bin` is mounted
  in program units, and `drome-input` reads through the unit's socket with its token; this area
  specifies it, nothing changes. Not so: the unit kept the image's `PATH`, so a bare name was not
  found in an image without the folder on it; fixes-13 appends it (issue #277).
- **`drome-output answer <file>`** (FS-687): sends `POST /v1/output?name=answer` with the file's
  bytes; `answer`, which no named output may take (FS-665), is held as a named output is, a later
  one replacing it, and handed over as the program's final answer when the program exits 0. A plain
  `POST /v1/output` still hands its answer over at once, as area 1.2's protocol gives it. Exit codes
  as for a named output. Allowed in a program's unit only: in a sandbox unit an agent's final answer
  is its last response, so `drome-output answer` there exits 1, `output-not-declared`.
- **For the test session**: BS-661 and BS-662 run a test image with a shell; BS-659 compares bytes
  with the specs' copy, so the feature file needs no copy of the text.

### As built in area 5.23

PRs #273 (tests, with #270's reaper) and #274 (build, merged as ca4873d on 2026-11-12; main's run
1644 green), from `specs-5.23-v1` and `-v2`, where this section left it to the code:

- **The files**: the five are byte-identical to the specs' (same blob hashes), listed in
  `skills.rs` in the entry's order and held in the binary; a unit test checks the reference-file
  table under the first heading and each file named again after it. `cli.rs`'s test checks every
  `` `drome ...` `` command in any of the five against the CLI's usage.
- **`drome-output answer`** (`unit_api.rs`, `output`): `?name=answer` is stored as it arrives and
  held under `answer` (`outputs::answer_from_program`), the latest kept. In a sandbox unit, or from
  an agent, it is refused 404 `output-not-declared` before the body is kept. As the program's
  process exits 0 of itself (`runner.rs`, `held_answer_at_exit`), the held answer is handed over
  as if sent last (`unit_api::hand_over_held`, a spawned task, so the runner's future does not
  hold the checker's), then the units are cleaned up; any other exit fails or stalls as before,
  whatever it holds. A hand-over that fails there is only logged.
- **The client** needed no change (`drome-output answer f` already sent `?name=answer`); only its
  usage text names it. `drome-input` needed none.
- **Closed** on 2026-11-12 on the suite's checks (OQ-69, 2b). The session following the skill
  through every example and UC1 comes later, and is not the area's gate.

### As built in batch fixes-13

Tests PRs #291, #293 and #294 and build PR #292 (merged as 17113e0 on 2026-11-16; main's run 1672
green), from `specs-fixes-13-v1` to `-v14`: the corrections to areas 1.3, 1.5, 2.5, 2.6, 4.2, 4.8,
5.21, 5.22 and 5.23 and the new areas 1.16, 1.17, 2.8, 3.5, 4.9, 4.10, 5.24, 5.25 and 7.9. Where
the sections below left it to the code:

- **Streams (1.16)**: `streams.rs`. A program unit's task gets FIFOs, read as it runs, each kept to
  1 MiB with the rest counted. At the attempt's end the streams are taken once they end of
  themselves (250 ms after the process exits), or the unit is removed to end them; `stream`
  records are appended, then the ending names both under `streams`. Removing the unit drops an
  in-flight unit-API call, so the settlement and the rest of `runner::end` run on a task of their
  own; a cancellation waits (`runner::ends_recorded`, at most 10 s) until the job has no end still
  being recorded. Stream labels are the attempt's, every input it was given counted as read. A
  Check's streams are kept by unit and recorded with its result (`check` record `streams`).
- **Failed outputs (FS-694)**: a `rejected` record `{attempt, digest, reason}`, projected into
  `artifact` as `rejected`, and `names.rejected` on the question. `GET /v0/artifacts/<digest>`
  refuses a non-owner caller whose readers leave them out of the digest's private principals (403
  `labels`); the owner reads anything by digest.
- **Capability retries (1.17)**: recovery kind `capability-retry`, no backoff, counted on the
  current model since the node last moved to it; it spends no transient retry and no escalation,
  and its first request always carries the failure.
- **Labels per publication (FS-156)**: `publication.labels` is the attempt's own; the digest's
  `artifact_label` stays the strictest join. A read through an edge takes the producer's
  publication's labels (`labels::of_read`), in reads, placement and the request fence.
- **Optional outputs (2.8)**: the final answer's publication and `ready` records list `absent`; a
  node whose declared inputs are all absent gets `{"state": "skipped", "outcome": "skipped",
  "absent"}` and its readers are started; a skipped result node fails the job with `skipped`.
- **Queue (3.5)**: `queue.rs`, FIFO per (`endpoint` trimmed of `/`, `model`), its limit the
  smallest `concurrency` among the registered Model versions, read at each request. The slot is
  taken before the intent is appended and held until the request returns; `queuedMs` is on the
  intent. A wait whose attempt ends leaves the queue unsent.
- **Requests none (4.9)**: `end` offered without `request`, `to` and `expects`; a call with it is
  answered `bad-arguments`.
- **The answered attempt's labels (FS-723)**: an attempt whose `attempt-started` names `recovery`
  kind `answer` starts with `labels::read_by` of the attempt in `recovery.after`, followed back
  through each such answer, and joins its own reads on top. Erasure's release walk does alike.
- **Trusted session (4.10)**: the session's `answer` record gets `trustedBy {policy, version}`
  when the job's, its project's or the owner's policy says `trusted` and none says `untrusted`.
- **Log filters (5.24)**: in SQL; a node's records are those whose body names the node, or whose
  `attempt` or claim is one of its attempts; `kind` checked against the record kinds drome
  writes. The client has no `log()` (BS-426): `view(show="log", node=, attempt=, kind=)`.
- **Readers (FS-709)**: `questions::cut_by` gives the principals that cut; an entry offered to the
  session is read as the session.
- **Re-application (FS-436)**: `closed` records carry `reapplied: <seq>`, in the same append as
  the `reapplied` record; the refusal names the seq.
- **Deleted Datasets (FS-689, FS-690)**: a version is deleted when a deletion's `declared` version
  is at or above it, read at read time.
- **Checks with cases (7.9)**: `cases.rs`. The Check's `/run/drome` is writable, the output bound
  read-only over it, `drome-input` on the PATH, and a socket of the Check's own serves the cases.
  A judge Model's request is a call of the attempt running the Check, purpose `judge
  <check>@<v>`, fenced as a check node reads (FS-164), so placement alone may stop it, per case
  before any request (`no-placement`). The case is read `as` `case`, which labels the request and
  never the output. A person's question has `raisedBy: check`, `names.cases` holding each case's
  answers side by side. Each case is a `check` record with `case`, `why`, `judgedBy`.
- **academia 0.6.0**: `academia-complete` loads `model.gguf` once and completes prompts sent on
  stdin; `academia check --cases [--judge]` uses it, its stderr passed through.
- **Skills (5.25)**: the text in `code/crates/drome/skills/`, as written with the specs.
- **Closed** on 2026-11-16: the whole suite 1131/1131 on #292's head and on main; the batch's areas
  10/10 in ten runs. homelab is upgraded with this close.

## drome's API, from area 1.16

What a failed attempt leaves (issue #283), in batch fixes-13 (below).

**Meets** 1.16: FS-692 to FS-694; FS-83 amended.

- **Streams kept** (FS-692): the runner reads a program unit's and a Check unit's standard output
  and standard error into the store as they arrive, each to its first 1 MiB and counting the
  rest; a cut stream ends with drome's line `drome: <n> bytes left out`, as FS-650's. Each is an
  artifact labelled as the attempt's output would be (a Check's, as its result), recorded by a
  `stream` record `{attempt | check, "name": "stdout" | "stderr", "digest", "bytes", "cut"}` before
  the attempt's ending record, which names both under `streams`. The journal keeps no copy of a
  unit's streams. A sandbox unit's calls are unchanged: each call's result carries its streams.
- **The reason's quote** (FS-693): the failure's reason gets `drome: standard error ends:` and the
  last 20 lines of standard error, or its last 4,096 bytes when those are longer, taken from the
  stored stream; nothing when it is empty.
- **A failed output** (FS-694): an output an attempt handed over is stored before its checks run,
  as now; one that fails is recorded `rejected`, `{attempt, digest, reason}`, so `GET
  /v0/artifacts/<digest>` serves it under the attempt's labels to a caller allowed them. Admission
  of a consumer, `drome_read`, `drome-input` and the publication never take a `rejected` digest.
  The question's `names` gains `rejected` beside the reason.

## drome's API, from area 5.25

What the skills tell a session after UC1's second run (issue #290), in batch fixes-13.

**Meets** 5.25: FS-717 to FS-722; FS-684 amended.

- **Where the text is**: `code/crates/drome/skills/<skill>/`, every file included at compile time
  as today; `drome-create-job` keeps its five files, the other three their `SKILL.md` alone
  (FS-441, FS-542, FS-595). The coordinating session wrote the text with the specs, in the same
  push, and the owner reviews it there; the build session changes it only to keep a check passing,
  saying so in its PR. `skills.rs`'s note naming `specs/skills/` is corrected in the build.
- **The tests** read each served file and check what FS-717 to FS-722, and the earlier areas'
  requirements on each skill, ask of it; BS-659 compares the served bytes with the crate's copy in
  the tree the tests run from (`test/support/skills.py` changes with the tests PR).
- **What the text names before it is built**: the skills name fields this batch adds, so a drome
  built from `main` before the batch's build serves text ahead of the binary; homelab is upgraded
  only at the batch's close, as for every area.

## drome's API, from area 7.9

Checks that judge many cases (OQ-72), in batch fixes-13.

**Meets** 7.9: FS-710 to FS-716; FS-327 amended.

- **A Check's cases** (FS-710, FS-711): registering a Check resolves `cases` to a Dataset and
  refuses one whose declared labels lack `evaluation-only`. A run admits the Dataset's version
  current then, and its current items (FS-691) become the unit's inputs, read with `drome-input` as
  a program's are (FS-686); the unit's labels gain theirs (FS-156), and FS-164 lets a check read
  them. `/run/drome/results.jsonl` and `/run/drome/answers.jsonl` are files in a writable directory
  `/run/drome/` the unit is given; drome reads them after the unit exits 0, 1 or 2; with `cases`,
  the exit status is ignored but for errors (another status, a crash, a timeout).
- **Records**: each case's result is a `check` record `{check, version, case: <item>, result,
  why, judgedBy}`, `judgedBy` `program`, `{"model": <ref>}` or the answer's `answeredBy` (FS-218).
  A Check's own result in an output contract (FS-83) is `pass` when every case passes, `fail` when
  any fails, else `undecided`.
- **A judge Model** (FS-714): after the unit, drome makes one model request per case on the
  Check's behalf: a `system` message `drome: judge` and the instructions, one `user` message with
  the case and the answer, and a response JSON Schema `{"result", "why"}`. Each request is a call
  of the job that runs the Check (a comparison's, the registering job's, FS-327), on its budget,
  placed by the labels of the case and the answer; `judge-is-judged` is checked at admission of a
  registering job whose adoption names such a Check.
- **A person** (FS-715): after every unit of the comparison has written its answers, one question,
  `raisedBy: check`, routed as a request `to` the person, `expects` a JSON Schema requiring
  `{"results": [{"case", "version", "result"}]}` for every case and version; its `names` hold the
  answers' digests, side by side per case. Outside a comparison, the same with one version.
- **`academia check --cases [--judge <program>]`** (FS-716): reads `drome-input list` and each case,
  loads `model.gguf` once, completes each case's `messages` with `check.complete`, greedy, the
  case's `seed` or 0, thinking off; `--judge` runs the program with the case's file as its argument
  and the answer on standard input, mapping exit 0, 1, 2 to the result and any other to the case's
  `undecided` with the program's standard error as `why`. Without `--judge` it writes
  `answers.jsonl`. The fixed manifest system prompt applies only to the `--request` form.
- **Adoption** (FS-712): the comparison sums cases passed per version over the adoption's Checks;
  a Check without `cases` is one case. The question's `names` list every case's two results.

## drome's API, from area 5.24

A job's log filtered, and who reads a question (issue #289), in batch fixes-13.

**Meets** 5.24: FS-707 to FS-709; FS-221 amended.

- **The log's filters** (FS-707): `GET /v0/jobs/<job>/log?after=<seq>&node=<a,b>&attempt=<a,b>&kind=<k,l>`,
  client `view(job, show="log", after=0, node=None, attempt=None, kind=None)` (it has no `log`,
  FS-479), `drome view <job> --show log
  [--node …] [--attempt …] [--kind …]`, and MCP `view` with `node`, `attempt` and `kind`. A record
  is a node's when its body names the node, or its claim is an attempt of the node; an attempt's
  when its claim or body names the attempt. `kind` is checked against the record kinds "In each
  job's log" lists, else 400 `{"error": "bad-kind", "kind"}`. Filters are applied in the query,
  so a large log is never read whole to answer one.
- **Entries** (FS-708): every entry gains `labels`; a cut one gains `"cut": {"principals": [...]}`,
  the principals whose readers leave the caller out.
- **Who may read** (FS-709, amending "Who may read one", area 4.2): for a principal the policy's
  `readers` give no entry, the owner and the session; an entry decides alone, and its `people`
  may name `session`. The same rule gates `question()` and a read of a question's text by digest
  (FS-688). The job's own principal is unchanged: its approvers and the scheduling agent.

## drome's API, from area 4.9

A node that never asks (issue #284), in batch fixes-13.

**Meets** 4.9: FS-704.

- **The tool definition**: for a node declaring `requests: none`, `end`'s `class` enum leaves out
  `request`, and its description drops the paragraph on asking, with `to` and `expects`. A call
  with `class: request` all the same is closed with the tool result `{"error": {"code":
  "bad-arguments", "message": "this node may not ask: requests is none"}}`, as FS-518's other
  bad calls are; the attempt goes on. A program's `end` through the unit protocol is answered the
  same, 400.

## drome's API, from area 4.10

The session's responses, trusted by a policy (issue #287), in batch fixes-13.

**Meets** 4.10: FS-705, FS-706 and FS-723; FS-526 amended.

- **Reading a response**: when the session's response is recorded, drome reads `sessionResponses`
  from the job's policy as it then stands; `trusted` gives the response the labels an owner's has,
  and the session's `answer` record gains `trustedBy: {"policy", "version"}` (a `response` record
  is a model call's). The attempt it starts counts it as read with those labels (area 2.5).
- **The answered attempt's labels** (FS-723): an attempt started on a question's answer, an
  allowed act's or a request's, starts with the labels of what the attempt that raised the question
  had read, as a created node's does (FS-235), then counts the answer and the act's result.
- **Layering** (FS-706): a project policy's `trusted` is checked against the owner's policy as
  FS-300 checks every field; `untrusted` is the stricter value.
- **Posts** (area 9.3): unchanged.

## drome's API, from area 3.5

How many calls a Model takes at once (issue #286), in batch fixes-13.

**Meets** 3.5: FS-701 to FS-703.

- **One queue per server** (FS-701, FS-702): the gateway keys a queue by the pair (`endpoint`,
  `model`) across every project and version, its limit the smallest `concurrency` among the
  registered Model versions naming the pair, recomputed when one is applied. A request takes a
  slot before it is sent and gives it back when it settles, however it settles; a cut-off stream
  or a timeout settles it. Requests wait in the order they asked, whatever their job or project.
  Calls through Claude Code's wire (area 1.11) count as one request each.
- **The wait is recorded** (FS-703): the request's `intent` is appended when it is sent, as now,
  carrying `queuedMs`, the time it waited; the attempt's run-time clock and the Model's
  `timeoutSeconds` pause while it waits. A job's deadline does not: a job abandoned at it cancels
  its waiting requests, which are never sent.
- **Not a lease holder**: a node blocked on a question holds no slot; nor does an attempt between
  requests.

## drome's API, from area 2.8

Optional outputs and skipped nodes (issue #288), in batch fixes-13.

**Meets** 2.8: FS-698 to FS-700; FS-134 and FS-670 amended.

- **Absent** (FS-698): when an attempt's outputs are judged (FS-671), an `optional` output not
  handed over is left out of the judging; the `publication` record lists it under `absent`, beside
  the outputs it publishes.
- **Skipped** (FS-699): readiness (area 2.2) treats an input whose producer's publication lists it
  `absent`, or whose producer is `skipped`, as settled. A node whose inputs are all settled so is
  appended `{"node", "state": "skipped", "absent": [<input>...]}` in the transaction that settles
  the last of them, and claims no attempt; otherwise its attempt's inputs, request lines,
  `drome-input` and `GET /v1/attempt` hold only the inputs that exist. Datasets, imports and Model
  weights are never absent. `skipped` counts in a status's `counts` and in the report.
- **The job's outcome** (FS-700): FS-268's rule treats a `skipped` result node as a path that can no
  longer be produced; the `failed` record names the node with the reason `skipped`. A skipped node
  off every path to the result changes nothing.
- **A re-application** that makes a skipped node's input exist again (a producer re-derived that
  now hands the output over) re-admits the node as a node whose input changed (area 5.5).

## drome's API, from area 1.17

Retrying a capability failure on the same model (issue #285), in batch fixes-13.

**Meets** 1.17: FS-695 to FS-697.

- **The order after a `capability` failure**: if the failing model has failed the node fewer
  times than `capability.retries` since the node last moved to it, a new attempt on the same
  model; otherwise escalation as before (FS-100, FS-101), the next model starting its own count;
  with none left, a person (FS-102). A retry has no backoff and is no escalation. Of a fanned-out
  node, per branch, as `transient` retries are (FS-97).
- **Told why** (FS-696): a retry's first request carries the `seeFailure` message of the failure
  before it, built as for `seeFailure: true` (check output included, FS-499), whatever the node
  declares.
- **The cap** (FS-697): `recovery.maxCapabilityRetries` in a policy; the base policy's is 2; a
  node beyond it is rejected at admission as FS-118 rejects a declaration beyond its policy, the
  reason naming `maxCapabilityRetries`. A node declaring none takes 0: today's
  behaviour.

## drome's API, for fixes-13

fixes-13 corrects what UC1's second run (2026-11-13/14, drome ca4873d on homelab;
run note) found wrong in closed areas: the bugs and
spec defects among issues #275 and #277 to #282, and OQ-70. It is one batch with the new areas
the same run opened (#283 to #290, OQ-72), decided by the owner 2026-11-14: one tests PR and one
build PR. Its tag is `specs-fixes-13-v<n>`; a closed area it corrects also takes its own next
tag.

**Meets** FS-75, FS-76, FS-77 and FS-92 (areas 1.3 and 1.5); FS-156 and FS-688 (area 2.5); FS-669 (area 2.6) and FS-686 (area 5.23); FS-436 (area 4.2);
FS-526 (area 4.8); FS-629 and FS-691 (area 5.21); FS-689 and FS-690
(area 5.22); the new areas as each is written.

### What changes

- **A summary request holds one `user` message** (FS-75, issue #281): the `system` message
  beginning `drome: summarise`, then one `user` message holding the range as text, each step it
  replaces in order, as its role and content. Later requests carry the summary as before.
- **llama.cpp's too-long rejection** (FS-76, issue #280): the gateway reads a 4xx whose error
  `type` is `exceed_context_size_error` as a request too long, as it reads the code
  `context_length_exceeded`.
- **A second overflow is `capability` on every wire** (FS-77, FS-92, issue #280): a structural
  fact, so the node escalates through its pool (FS-100), or with none left asks a person
  (FS-102). Checking a request against the Model's `contextWindow` before sending it was not
  taken up (the owner, 2026-11-14).
- **The test model** gains llama.cpp's rejection body and a switch refusing, 500, any request
  holding no `user` message, as Qwen3.5's template does.
- **Labels belong to the record that stored the bytes** (FS-156, FS-688, issue #278): a
  `publication`, an `imported` item, a call's settled output. Each carries its own labels, and
  storing the same bytes again never changes another record's. A read through an input edge, or
  of a call's result, takes the labels of the record it names: an input `{from: <node>}` the
  producer's publication, a Dataset item its import. `artifact_label` stays, merged most
  restrictive, as the answer to a read naming a digest alone (`GET /v0/artifacts/<digest>`,
  `/labels`, `drome artifact`, MCP `artifact`) and for erasure (FS-313). Nothing reuses a node's
  output by digest across nodes; a re-application keeps a node's own publication.
- **A program unit's `PATH`** (FS-686, FS-669, issue #277): the image's `PATH`, or containerd's
  default when the image sets none, then `:/run/drome/bin`. A sandbox unit keeps `/run/drome/bin`
  first (FS-645). The skill's `programs.md` keeps the bare names.
- **A re-application closes a cancelled node's questions** (FS-436, issue #279): in the
  transaction that appends the `reapplied` record, each open question of a node it cancels is
  closed as a job's end closes it; an answer is refused `cancelled`, its reason naming the
  `reapplied` record's sequence.
- **A request is not a call outside** (FS-526, issue #282): the `end` call with class `request`
  is drome's own tool; its catalogue entry and its question carry the attempt's labels as they
  stood, and nothing is added to what the attempt has read. A response adds `untrusted` when the
  session's, nothing when the owner's.
- **A reader is given current items** (FS-691, OQ-70, issue #259): admission resolves a `dataset`
  input to its version's items less those another item of that version supersedes, unless the
  input declares `items: all`; the attempt's inputs, its request's input lines, `drome-input`,
  `GET /v1/attempt` and lineage follow the resolved set. `GET /v0/datasets/<name>` and a version's
  listing still give every item (FS-321). The schema's `input` gains `items`, `current` or `all`.
- **A deleted Dataset stays among the objects** (FS-689, issue #275): the delete keeps the
  Dataset's object versions and records the time; `GET /v0/objects` adds `"deleted": {"at"}` to
  the entry whose newest version is one applied before the delete, and `GET
  /v0/objects/Dataset/<name>?version=<n>` adds it to such a version. Applying the name again
  registers the next version, unmarked.
- **A reference to deleted bytes** (FS-690, issue #275): reading an object, drome resolves each
  digest its spec names in an artifact field (Model `weights`, Tool `vm.disk` and `vm.key`) as
  `GET /v0/artifacts/<digest>` would, and adds `"deleted": [{"field", "digest", "at"}]` for each
  that answers a deletion; a list entry gains `"names-deleted": true`. Nothing is stored: an
  import of the same bytes clears it.

## drome's API, for fixes-14

fixes-14 corrects and adds what UC1's third run (2026-11-16 to 19, drome 3e83257 on homelab)
found: issues #295 to #298. It is one batch, decided by the owner 2026-11-19: corrections to
areas 1.5 (#296) and 5.3 (#298), and the new areas 7.10 (#295) and 7.11 (#297). Its tag is
`specs-fixes-14-v<n>`; a closed area it corrects also takes its own next tag.

**Meets** FS-724 (area 1.5); FS-725 and FS-726 (area 5.3); areas 7.10 and 7.11 in their own sections below.

### What changes

- **The checkpoint of an attempt that goes on in a new unit** (FS-724, issue #296):
  `GET /v1/checkpoint` answers the checkpoint the node's attempts last wrote on the asking
  attempt's branch, the asking attempt's own included, and `GET /v1/attempt` says one exists by
  the same rule. Until now both left out the asking attempt's own, which is right only for an
  attempt in its first unit, where it has written none before it asks. With none written, the
  refusal stays 404 `no-checkpoint`, its reason `no attempt of <node> wrote a checkpoint`.
  Nothing else of recovery changes: the old unit is gone, nothing inside it is resumed, and the
  program is started again ("What recovery does with an attempt that was running").
- **What drome's log says of it**: the line `<attempt>: goes on in a new unit` ends, for a
  program that declares a checkpoint, `, from checkpoint <digest>` or `, with no checkpoint`.
  Not a requirement: drome's own log is read by the owner, and no scenario reads it.
- **Cancelling a node ends its attempt wherever it is** (FS-725, FS-726, issue #298): in a unit,
  or handed over with the checker deciding its contract. For the second, the attempt's
  `attempt-ended` with outcome `cancelled` is recorded as for the first; the checker stops the
  Check unit it runs for that output, as any ended attempt's unit is stopped and removed, starts
  no further step of the contract, and records no `check` and no publication after that end.
  The node's `cancelled` record is its last: an end the checker or a unit reports afterwards
  records nothing of the node. This holds for every way a node is cancelled with its job: the
  acceptance of the result (5.3, 5.16), the job's cancellation ("Cancellation (#129)"), its
  abandonment and its failure. Why the build at 3e83257 let such attempts run on is for the
  build to find; the issue names no cause.

## drome's API, from area 7.10

Artifacts drome does not hold in memory (issue #295), in batch fixes-14.

**Meets** 7.10: FS-727, FS-728.

- **The rule** (FS-727): the store reads an artifact whole into memory only for what drome must
  hold as text or JSON — a manifest, a declaration, a call's arguments or result, a receipt, a
  message, a Skill's text, an output a schema or a verdict judges. Everything else asks the store
  for the artifact's presence or its size (`has`, `file`), or reads the stored file as a stream.
- **Where it changes**, each a place the build at 3e83257 read whole:
  - *A registration*: a Model's weights are checked for presence, never read; only a Skill's
    artifact is read, for its text. The same at its publication.
  - *A built-in Check*: `drome/nonempty` reads the stored file until its first byte that is not
    whitespace; `drome/json` parses it from the file as it reads, keeping no value.
  - *What a request may carry whole* — an input (FS-65), an amending node's last output
    (FS-678), a candidate a judge ranks, a result an acceptance judge reads: the artifact's
    size is compared first, and one larger than 16 bytes for each token of the budget is named
    for `drome_read` without being read, as the acceptance judge's result already was.
  - *A candidate's presence* in a ranking's later rounds is asked of the store, not read.
  - *An amending agent's last named output* is written back into its sandbox from the stored
    file as a stream (FS-681).
- **`drome_read` of an artifact larger than the spill limit** (FS-728): the result is the
  spilled form FS-72 gives, `{"spilled": {"reference", "head", "tail", "bytes"}}`, its head and
  tail read from the two ends of the stored file, `reference` the artifact's own digest and
  `bytes` its size. That form is what the call's settlement stores; the artifact's text is not
  stored again. An attempt's read and a judge's, acceptance or ranking, follow it, each under
  the policy of its job. Until now a judge's read gave the whole. With no spill limit set, the
  read gives the whole as before.
- **How a test reads drome's memory**: `VmHWM` in `/proc/<pid>/status` of the drome process it
  started. A test may also limit that process's address space, from outside, to what it has
  when its memory is noted and 4 GiB more, so that a drome that holds what it handles ends
  instead of taking the test machine's memory. A build must therefore not map more than 4 GiB
  at once while it handles 1 GiB: it reads a stored file as a stream, and maps no artifact
  whole. drome gains no surface for it.

## drome's API, from area 7.11

Memory on a shared host (issue #297), in batch fixes-14.

**Meets** 7.11: FS-729 to FS-732. FS-337, FS-340 and FS-596 hold as they are.

- **The host's available memory** is `MemAvailable` of `/proc/meminfo`, read each time drome
  places an attempt and each time `GET /v0/hosts` is answered. It counts as used what any
  process holds, a GPU's buffers on a host whose GPU shares its memory among it: on homelab
  those are shared memory charged to the cgroup that made them, in no process's resident set
  (measured 2026-11-19, issue #297). A sum of resident sets would miss them.
- **What an attempt may start with** (FS-729), in MiB: the lesser of the host's memory less what
  running units were given, as before, and the available memory less what running units were
  given and have not used. A unit's use is its cgroup's `memory.current`, so its unused part is
  its limit less that, never below 0. An attempt whose `memoryMiB` is above the figure waits as
  FS-337 has it, its `waiting` record's `free.memoryMiB` holding the figure; a waiting attempt
  is tried again when a unit ends, as before, and every 10 seconds while it waits on memory
  alone, since memory outside drome is freed without drome seeing it.
- **`GET /v0/hosts`** (FS-730): each host gains `"memoryOutsideMiB"`, its `memoryMiB` less the
  available memory less what its running units use, never below 0; and `free.memoryMiB` is the
  figure above. The MCP tool and `drome hosts` give the same (FS-596).
- **A unit's `oom_score_adj`** (FS-731): the OCI spec of every unit — an agent's loop, a
  program, a sandbox, a VM sandbox, a Check — sets `process.oomScoreAdj` to 500, which its
  execs inherit. Raising it needs no privilege. drome's own stays what its service gives it, 0
  unless the owner sets another; containerd's shim keeps its own.
- **A kill in a host-wide out-of-memory** (FS-732): when a unit stops, drome reads its cgroup's
  `memory.events`, as it does for FS-340. `oom_kill` above 0 with `oom` at 0 is a kill by the
  kernel while the unit stood under its own limit: the attempt fails `transient`, source
  `structural`, reason `host-memory: the kernel killed a process of the attempt when the host
  ran out of memory`. `oom` above 0 is FS-340's, class `budget`, as before.
- **Seams, test builds only**: `--test-host-memory <file>`, a JSON object
  `{"memTotalMiB", "memAvailableMiB"}` read in place of `/proc/meminfo` each time, so a test
  changes the host's figures by rewriting it; and `POST /v0/seams/host-oom-kill {"unit"}`, in
  the Python library `seams.host_oom_kill(unit)`, which kills the unit's first process and has
  drome read that unit's `memory.events` as `oom 0`, `oom_kill 1`.

### As built in batch fixes-14

Tests PRs #301 and #305 and build PR #306 (merged as 7caa9a1 on 2026-11-20; main's runs 1686 and
1687 green), from `specs-fixes-14-v1` to `-v5`: the corrections to areas 1.5 and 5.3 and the new
areas 7.10 and 7.11. Where the sections above left it to the code:

- **The cause of #298**: when an attempt handed its output over, `runner::cleanup` removed its unit
  and took it out of the register of running attempts, so until the checker decided its contract
  it was in no register. `acceptance::stop_nodes` found nothing to end, and the cancellation
  ended it in the log alone; the checker and its Check's unit ran on. The checker now keeps the
  attempts whose contract it is deciding (`checker::undecided`), and both end those as any other.
  Whether to record a `check` is decided under the log's write lock, and an end marks its attempt
  ended before it appends, so no `check` follows the end. An attempt that ends `success` between
  a node's `cancelled` record and `stop_nodes` looking is not guarded: that window is every
  running attempt's, not #298's.
- **Memory read for placement (7.11)**: drome offers a waiting attempt every 250 ms. Those tries
  use the host's memory as last read, read anew at an attempt's first try, when anything ends
  (`claims::wake`), and after 10 s. "Given and not used" is taken over the live claims and the
  running Checks, less what their units use; a claim whose unit does not exist yet has used
  nothing. A sandbox unit and a unit with drome's fixed limit are given none, though what they use
  counts in `memoryOutsideMiB`. Only attempts wait on available memory: a Check that declares
  memory takes it from the ledger as before.
- **A host-wide kill** is read where FS-340's is, when an attempt's own unit stops; the `unit`
  record before the end is `oom-killed`, its reason beginning `host-memory`.
- **What is still read whole (7.10)**: a schema's or a verdict's output, a `drome_read` under a
  policy with no spill limit, and the non-program hand-over in `unit_api.rs`. The file
  `drome_publish` takes from a sandbox is stored as it is read (`Store::put_reader`). A spilled
  read's head and tail lose a character cut at either end of the file, as FS-72's spilled text
  does, and `gateway::rendered` does not spill an already spilled result twice.
- **On a real host**, a closed scenario that declares several GiB of memory without declaring a
  host reads the machine's own `MemAvailable`, and waits if the machine is short; tests that
  declare a host fix its memory with `--test-host-memory`.

## drome's API, from area 7.12

A Check answers on its GPU (issue #299). An area of its own, not part of batch fixes-14.
Decided by the owner, 2026-11-19, on a trial run on homelab the same day: the SYCL build in the
Intel image alone (1a); a Check asks for its GPU in its `resources`, and a GPU that cannot be
used is an error (2a); a declared run-time limit in place of the 600 seconds (3b); the area
closes on a run on homelab (4a); the CPU's threads from the unit (5a).

**Meets** 7.12: FS-733 to FS-737. `GET /v0/build` lists `7.12`. SCHEMA.yaml is unchanged: a
Check's `resources` already hold `gpus`, `gpuKind`, `cpus`, `memoryMiB` and `maxRunSeconds`.
academia becomes version 0.7.0.

### The trial

On homelab, 2026-11-19, outside drome, in containers of the installed `academia:0.6.0` given
`/dev/dri/renderD128`, with UC1's held-out cases as `academia check --cases` lays them out
(prompts of 832 to 1,506 tokens, at most 512 tokens an answer):

- **The build**: llama.cpp v0.8.0 and `complete.cpp`, in an `ubuntu:24.04` container with
  `intel-oneapi-compiler-dpcpp-cpp-2026.1` (2026.1.1) and `intel-oneapi-mkl-sycl-devel-2026.1`
  from Intel's apt archive: `-DGGML_SYCL=ON -DGGML_SYCL_TARGET=INTEL -DGGML_SYCL_F16=ON
  -DGGML_SYCL_DNN=OFF`, `icx` and `icpx`, and the CPU build's other options. oneDNN is off
  because the image holds none. The two packages add about 5 GiB to the build and nothing to
  the image; the program built in 213 s on 14 threads, 101 MB, 78 MB stripped.
- **Against the pinned runtime**: every library it names is in `/opt/academia/venv/lib`, from
  the wheels `requirements.lock` pins for PyTorch (`intel-sycl-rt`, `dpcpp-cpp-rt`,
  `intel-cmplr-lib-rt`, `mkl`, `onemkl-sycl-blas`, `tbb`, `umf`, at 2026.1.x): `libsycl.so.9`,
  `libur_loader.so.0`, `libmkl_sycl_blas.so.6`, `libmkl_intel_ilp64.so.3`,
  `libmkl_tbb_thread.so.3`, `libmkl_core.so.3`, `libtbb.so.12`, `libimf.so`, `libsvml.so`,
  `libirng.so` and `libintlc.so.5`. It ran with `LD_LIBRARY_PATH` naming that folder, every
  layer on the device `SYCL0`.
- **Times**, a 4B at `q8_0` and a 9B at `q4_k_m`, the first three cases:

  | | 4B, GPU | 4B, CPU | 9B, GPU | 9B, CPU |
  |---|---|---|---|---|
  | Case 1 | 14.1 s | 47.2 s | 20.9 s | 49.9 s |
  | Case 2 | 18.2 s | 49.6 s | 28.5 s | 63.5 s |
  | Case 3 | 15.7 s | 44.5 s | 22.5 s | 56.3 s |
  | Load, to the first answer | 114 to 119 s | 1.3 s | 126 s | 3.6 s |
  | The unit's peak memory | 6.8 GiB, 5.5 of them the GPU's | 0.8 GiB | 7.4 GiB, 6.4 the GPU's | 4.5 GiB |

  Six cases on the GPU took 14 to 46 s each for the 4B and 21 to 48 s for the 9B. The GPU run
  used one processor. The CPU runs used 4 threads, llama.cpp's default, whatever the container
  was given; with 16, case 1 took 32 s against 34 s for the 4B and 30 s against 48 s for the 9B.
- **Answers**: two GPU runs gave the same answers; of the six answers compared between the GPU
  and the CPU, five differed, some from their first words.
- **The load cannot be cached yet**: with `SYCL_CACHE_PERSISTENT=1` the program ended on a
  segmentation fault at its first completion, four times of four. It is left off.
- **Not tried**: the program as a Check's unit under drome, where the device is opened through a
  supplementary group and the unit's memory is limited (areas 7.3, 7.11); the example run shows
  it. Unpacking the weights, which a Check's time also holds.

### The two builds

- **`code/academia/Containerfile`** builds llama.cpp twice from the one checkout, before the
  build tools go: for the CPU as today, and with SYCL as the trial did, for the target
  `academia-complete` alone, installed stripped as `/usr/local/bin/academia-complete-sycl`
  beside `/usr/local/bin/academia-complete`. Intel's compiler and oneMKL's SYCL development
  package come from Intel's apt archive (`apt.repos.intel.com/oneapi`, its key checked), at the
  minor version of the lock's `intel-sycl-rt`, and are removed with the build tools in the same
  layer, `/opt/intel` with them. The archive is a new download of the build, approved by the
  owner with this area and named in the Containerfile's header as the others are.
- **The image's contents otherwise stand**: no runtime package is added, `requirements.lock`
  is unchanged, and the labels and the probe are area 7.6's. The CUDA image's Containerfile is
  unchanged (FS-733).
- **`complete.cpp`** is one source for both builds. It gains `--gpu-layers <n>` (0 unless
  given) and `--threads <n>` (llama.cpp's default unless given, for a prompt's batch as for a
  token), and `--list-devices`, which prints one line for each GPU device its backends offer
  and exits 0, or prints `academia-complete: no SYCL device` and exits 1: that line is what
  BS-714 reads. Given `--gpu-layers` above 0 with no such device, it exits 1 with the same
  line before it loads anything. Its protocol on standard input and output is FS-716's.
- **How the SYCL build finds its libraries** is the build's choice: a run path set when it is
  linked, or `LD_LIBRARY_PATH` set by academia for that process alone. The image's own
  environment is not changed, so PyTorch loads what it loaded before.

### `academia check`

**Since batch academia-pin** (2026-12-03, OQ-79), `academia check` is academia's, restated in academia's own specs and its DESIGN.md, and drome holds no academia code. This section stays as the record of how it was built while academia lived in drome; drome's side now is in "As built in batch academia-pin".

- **The device** (FS-734, FS-735): from `/run/drome/resources.json`, as `academia train` reads
  it (FS-554). It lists a GPU: `academia-complete-sycl` with every layer on the GPU. It lists
  none, or the unit has no such file: `academia-complete` with no layer on a GPU. There is no
  option for it: the Check's `resources` say it. A unit given several GPUs uses the first.
- **Every form completes through academia's completer**: `--cases`, `--request` with its
  expectations, and the repair mode of area 7.5, which completed through `llama-simple`. The
  completion is the same greedy one (FS-716); `llama-simple` stays in the image.
- **Threads** (FS-736): on the CPU, `--threads` is the whole part of `cpus` in
  `resources.json`, at least 1; with no file, or no `cpus` in it, 4. On a GPU it is not set.
- **A GPU it cannot use** (FS-735): the completer ending before its first answer with no SYCL
  device, or with the model not loaded, is `{"error": "no SYCL device for the GPU given
  (<kind>)"}` or `{"error": "the model could not be loaded on the GPU given (<kind>): …"}`,
  status 3, and no `answers.jsonl` or `results.jsonl`. A failure after the first answer is the
  error it is today.
- **The report**: the JSON line `--cases` prints, and the report of the other forms, gain
  `"device"`, `"gpu"` or `"cpu"`; `"gpuKind"`, the kind in `resources.json` or null; and
  `"threads"`, the count on the CPU or null. An error's line holds them too.
- **`ACADEMIA_RESOURCES`**, for the tests alone, as `ACADEMIA_RUN_DROME` is: a file read in
  place of `/run/drome/resources.json`.
- **What a Check declares**, for whoever writes one: `gpus: 1`, the `gpuKind`, and `memoryMiB`
  for the weights on the GPU as well as the program, since the GPU's buffers count against the
  unit (area 7.11): about 1.5 times the size of `model.gguf` in the trial, and scratch space
  for the unpacked artifact as before (FS-565). A Check of fewer than about five cases is
  faster with no GPU.

### A Check's run-time limit

- **One limit** (FS-737): a Check's unit is stopped `maxRunSeconds` after it started when its
  `resources` declare one, and 600 seconds after it started when they declare none. Until now
  the 600 seconds ran beside a declared limit, so the shorter held. This replaces "A Check runs
  for at most 600 seconds" of area 1.4.
- **Both on the durable clock**, as the declared limit already was; the 600 seconds ran on the
  host's clock, where no test could reach them.
- **Its result** is `error` (FS-366), as before, the reason `run-time: the check ran past its
  limit of <n> s` for either; the unit is killed and removed. Admission is unchanged: a
  Check's `maxRunSeconds` above the policy's `maxResources` rejects the job (area 7.3).
- **A probe's time limit** (area 7.6) is not a Check's and is unchanged.

### For the test session

- **BS-714** reads the images' files as BS-594 reads the CUDA image's: the two programs under
  `/usr/local/bin`, and `ldd` of the SYCL build run in a unit of the image, no line saying `not
  found`; then `academia-complete-sycl --list-devices` in a unit given no GPU.
- **BS-715** is BS-697's run with no judge, the Check declaring nothing, `cpus: 2` and `cpus:
  1.5`, each with the memory the test model needs; the report is the last JSON line of the
  Check's kept standard output (area 1.16).
- **BS-716**: a Check that declares a GPU of the stand-in kind never reaches academia, since
  academia's probe fails on the stand-in first (area 7.6). So the Check declares no GPU, and its
  script writes a resources file listing `{"index": 0, "kind": "g1", "devices":
  ["/dev/drome-gpu0"]}` and names it in `ACADEMIA_RESOURCES` before it runs `academia check`.
- **BS-717**'s programs are `sleep 5; exit 0` and `sleep 100000` in the test image; the test
  moves the clock while the unit runs.

### For the example run

The run under test/examples/ that closes the area, on homelab, by the owner's session on the
merged build:

- **The host**: homelab's drome on the area's build, `academia:0.7.0` imported beside the
  versions there, the Arc declared as it is (`arc`, `/dev/dri/renderD128`), and the Arc free of any
  training.
- **What it shows**: a Check running `academia check --cases --judge <program>` on a Dataset of
  at least six `evaluation-only` cases, declaring `gpus: 1`, `gpuKind: arc`, its memory and a
  `maxRunSeconds` above 600, judging a registered Model's weights: the image's probe `passed`,
  every case's `check` record, the report giving `gpu` and `arc`, the Check's time and the
  unit's peak memory. Then the same Check with no GPU and `cpus: 16`, its report giving `cpu`
  and 16 threads, and its time beside the first. The note gives both beside the trial's.

## drome's API, from area 7.13

A unit that stands at its memory limit (issue #302), in batch fixes-15 with area 7.12. Decided
by the owner, 2026-11-20: drome asks, the session and then the owner, and ends the attempt only
on the response `end`; an attempt stopped at its run-time limit records its unit's memory.

**Meets** 7.13: FS-738 to FS-741. `GET /v0/build` lists `7.13`. SCHEMA.yaml is unchanged. Area
7.11's "A GPU's buffers need no rule" is corrected in FUNCTIONAL-SPECS.md: the limit counts
them, and the unit hangs at it.

- **What happened** (issue #302, job `j8e48db806c32`, attempts a888 and a889): `academia train`
  on homelab's Arc, `memoryMiB: 65536`. Four minutes in, the unit's `memory.current` stood at
  68,714,516,480 of a `memory.max` of 68,719,476,736; `memory.events` gave `max 3648`, `oom 0`,
  `oom_kill 0`; the kernel logged `Fence expiration time out i915-…`; the trainer spun on one
  processor and the GPU was idle. With no swap (area 7.3), a process whose allocation fails is
  killed, which FS-340 reads; a GPU driver whose buffer cannot be had waits and times out, and
  nothing is killed.
- **The reading**: for each running attempt whose unit has a declared `memoryMiB`, drome reads
  the unit's cgroup every 10 seconds on the durable clock, and after each clock advance:
  `memory.max`; from `memory.stat`, `anon` and `shmem`, whose sum is what the kernel cannot
  take back with no swap (a GPU's buffers are `shmem` on homelab; file cache is neither); from
  `memory.events`, `max`; and `memory.peak`. A reading is **at the limit** when `anon` +
  `shmem` is at least 95% of `memory.max` and `max` is higher than at the reading before. The
  unit has **stood at its limit for 60 seconds** when every reading over 60 seconds was at the
  limit; one reading that is not starts the count again. It is the reading placement already
  takes of a unit's use (area 7.11), with two more files.
- **The question** (FS-738), raised once for an attempt: `<attempt>-memory`, `raisedBy`
  `memory`, `to` `session`, `expects` null, `names` `{"memoryMiB", "seconds": 60}`, `needed`
  `the unit of <node> has stood at its memory limit of <n> MiB for 60 s and may be stuck there`,
  options `wait` and `end`, no `waiting` nodes, and no deadline (`deadline` and `onExpiry`
  null). Its route is a request to the session's (area 4.8): an offer to the session, then,
  after `questions.agentSeconds`, one to the owner, each notified as any offer is. For who may
  respond it counts as a request (FS-524), so the session responds while it is offered to it,
  and the owner at any time. The attempt is not ended, its node is not blocked, and the block
  limit (FS-117) counts nothing.
- **`end`** (FS-739): the unit is killed and removed, the checkpoint kept, a `unit` record
  `stopped` appended, and the attempt fails `budget`, source `structural`, reason `memory: the
  unit stood at its limit of <n> MiB and was ended on a response`; its node blocks as FS-340's
  does. **`wait`**: the `answer` is recorded and nothing else; no later question is raised for
  that attempt, whatever its unit does. Any other response is refused as for any question with
  options. No attempt reads the response, so it labels nothing (area 2.5).
- **When the attempt ends first**, for any reason, its open question gets a `closed` record,
  `{"question", "reason": "attempt-ended"}`, and leaves the inbox.
- **On a run-time ending** (FS-741): the record that ends an attempt stopped at `maxRunSeconds`
  gains `memory`, `{"limitMiB", "peakMiB", "atLimit"}`, beside `hostLoad` (FS-561), when the
  node declares `memoryMiB`: `peakMiB` from `memory.peak`, `atLimit` whether the last reading
  before the stop found the unit standing at its limit for 60 seconds. The question its node
  then raises says `the unit stood at its memory limit of <n> MiB` or `the unit's memory peaked
  at <p> of <n> MiB` beside the limit and the host's load.
- **A Check's unit** is not read for this: it has no attempt to ask about, and it stops at its
  limit of minutes (FS-737).
- **Seam, test builds only**: `POST /v0/seams/unit-memory {"unit", "reading"}`, in the Python
  library `seams.unit_memory(unit, reading)`, with `reading` `"at-limit"`, `"file-cache"` or
  null. While set, drome reads that unit's cgroup as: `at-limit`, `anon` + `shmem` equal to
  `memory.max` and `max` one higher at each reading; `file-cache`, `memory.current` equal to
  `memory.max`, `anon` + `shmem` half of it, and `max` one higher at each reading; null, the
  cgroup as it is. `memory.peak` is read as `memory.max` under either.

### For the test session

- **The unit** of a running attempt is found as area 7.11's BS-713 finds it; the program
  allocates nothing, so every figure is the seam's.
- **"For 60 seconds"**: the reading is set, then the test clock is moved 10 seconds at a time,
  seven times, so that the readings span 60 seconds; "120 seconds more" is twelve more moves.
- **BS-719's response** is the session's, through the MCP server, with `as` left out, as area
  4.8's are. BS-718's "offered to" reads the question's offers.
- **BS-721**: the limit of 300 s runs on the test clock, as BS-251's; in its first row the
  reading is set at 200 s and the question answered `wait` at 270 s.

## academia, from areas 7.14 and 5.26

**Since batch academia-pin** (2026-12-03, OQ-79), academia's training and the text of `drome-train-model` is academia's, restated in academia's own specs and its DESIGN.md, and drome holds no academia code. This section stays as the record of how it was built while academia lived in drome; drome's side now is in "As built in batch academia-pin".

Training that ends with a reason on a GPU (issue #304) and what the skills tell a session after
UC1's third run (issue #303), in batch fixes-15 with areas 7.12 and 7.13. Nothing here changes
drome's API: the changes are in `academia train`, in academia 0.7.0 with area 7.12's, and in the
skills' text. One reading of a closed requirement changes with them, FS-338's, below.

- **After every step on a GPU** the child, of `academia train` and of `academia pretrain`
  alike, in both images, frees its backend's cache (`torch.xpu.empty_cache()`,
  `torch.cuda.empty_cache()`), having dropped the step's tensors, and counts it. The output's
  `academia.json` gains `cacheFreed`, an integer: the frees of this attempt, 0 on the CPU. A
  resumed attempt counts its own steps alone.
- **`--step-timeout <seconds>`**, 600 by default, 0 for none. The parent, which holds no PyTorch,
  watches the child: the child writes the step it has begun, its example's tokens and the time
  to a file in its work folder before each step, and the parent reads it once a second. A step
  begun more than the timeout ago ends the attempt: the parent kills the child and its
  descendants, then ends the attempt (`unit.fail`) with class `capability` and the reason `step <n> of <total>,
  an example of <t> tokens, did not finish in <s> s; the checkpoint of step <k> is kept`, or `no
  checkpoint was written`. Loading the weights and the merge are not steps and are not timed.
  The option is not among those a checkpoint is compared on.
- **The memory guard.** Before each step, after the free, the child reads
  `/sys/fs/cgroup/memory.max` and `anon` + `shmem` of `/sys/fs/cgroup/memory.stat`, which a unit
  sees read-only. With a limit and `anon` + `shmem` at 90% of it or more, it ends the attempt
  with class `budget` and the reason `memory: <held> MiB of <limit> MiB held before step <n>; the
  longest example trained had <t> tokens`. `memory.max` reading `max` is no limit.
- **`--trial <n>`**, with the options of the run it measures. Every example is read and laid out
  as in a run; those over `--max-seq-len` are set aside in place of the complaint; the `n`
  longest of the rest are trained, longest first, one step each (fewer steps where there are
  fewer examples); then the merge and the conversion to GGUF run as in a run and their result is
  discarded. No checkpoint is read or written, whatever the node declares. The output is
  `trial.json`, media type `application/json`:

  ```json
  {"made": "trial", "academia": "0.7.0", "base": "<digest>", "device": "xpu", "precision": "bfloat16",
   "maxSeqLen": 2048, "examples": {"count": 3000, "longestTokens": 1699},
   "steps": [{"step": 1, "tokens": 1699, "seconds": 31.5}],
   "stepSeconds": {"longest": 31.5, "mean": 29.8}, "saveSeconds": 64.2,
   "memory": {"limitMiB": 73728, "peakMiB": 50544},
   "overLimit": [{"item": "<digest>", "line": 572, "tokens": 2079}]}
  ```

  `memory.peakMiB` is the unit's `memory.peak` at the end, which includes the file cache of its
  own scratch disk; `memory` is null in a unit with no limit. `line` is null for an item that
  is one JSON document. A trial run that hangs ends by `--step-timeout`, its reason giving the
  tokens that did not fit.
- **FS-338, as the owner decided on 2026-11-20:** a declaration needs a wait only for what it
  can wait for. `resources` holding `maxRunSeconds`, `maxWaitSeconds` or both and nothing else
  is admitted under a policy with no `resourceWaitSeconds`, for a node and for a Check alike;
  with `cpus`, `memoryMiB`, `diskMiB`, `gpus` or `gpuKind` it is refused as before.

### For the test session

- **Test options of `academia train`**, hidden from its help as `--test-exit-after-step` is:
  `--test-stall-at-step <n>`, the child sleeps without end at the start of step `n`, after
  writing the step file; `--test-held-mib <n>:<mib>`, the guard before step `n` takes `mib` MiB
  as held in place of the unit's reading.
- **BS-724**'s "no process of its unit is left" is read once the unit is removed, and its "within
  60 seconds" from the attempt's start, on the wall clock: the timeout is academia's own.
- **BS-725**'s first row: 1,900 MiB of 2,048 is 92.8%; its second row is the same node without
  the test option, and shows the guard reads a real unit and lets it train.
- **BS-726 and BS-727** read the output as area 7.5's scenarios read a weights artifact's
  `academia.json`: through the API. The tokens of an example are `academia.examples.length` with
  the test model's tokenizer; BS-727's two examples are built to 600 and 700 tokens as BS-521's
  is to 600.
- **BS-722** applies a job whose one program node declares `resources: {maxRunSeconds: 60}`
  under a policy with no `resourceWaitSeconds`, then the same with `cpus: 1` added.
- **The skills** (BS-728 to BS-730) are read as area 5.25's.

### For the example run

The run under test/examples/ that closes area 7.14, on homelab, by the owner's session on the
merged build, with the Arc free of anything else:

- **The homelab trial's run through the built `academia train`**: 60 steps on 60 examples of about 500
  to 1,700 tokens, the 4B, `gpus: 1`, `gpuKind: arc`, 72 GiB. It ends with an output whose
  `cacheFreed` is 60. Beside the homelab trial's figures: seconds a step, the unit's peak.
- **A trial run that finds the ceiling**: `--trial 4` on examples of about 1,600 to 1,900 tokens
  with `--step-timeout 120`. It ends with class `capability`, its reason naming the tokens of
  the example that did not finish, within about two minutes of that step's start; and the same
  trial run with `--max-seq-len 1700` ends with a report listing the longer ones under `overLimit`.

## academia's GGUF, from area 7.15

**Since batch academia-pin** (2026-12-03, OQ-79), academia's GGUF is academia's, restated in academia's own specs and its DESIGN.md, and drome holds no academia code. This section stays as the record of how it was built while academia lived in drome; drome's side now is in "As built in batch academia-pin".

A GGUF that declares the layers it holds (issue #312), in batch fixes-15, in academia 0.7.0.
Nothing here changes drome's API.

- **Where.** `academia.gguf.convert`, which `academia train` and `academia pretrain` both write
  their `model.gguf` through, after the converter and, for a quantized type, after
  `llama-quantize`.
- **The layers held** are the distinct `N` of the file's tensors named `blk.N.<rest>`, read with
  the image's gguf-py (`/opt/llama.cpp/gguf-py`), the reader llama.cpp's own tools use. The
  **block count** is `<general.architecture>.block_count`; a **per-layer array** is an array of
  the file's metadata under `<general.architecture>.` whose length is the block count the
  converter wrote.
- **Declared away.** When the saved model's `config.json` declares next-token prediction layers
  (`mtp_num_hidden_layers` above 0 for Qwen3.5) and the layers held are fewer than the block
  count by that number, the file is written with the block count of the layers held, without
  `<architecture>.nextn_predict_layers`, and with each per-layer array cut to that length; its
  tensors are not changed. By the configuration handed to the converter or by rewriting the
  metadata with gguf-py: the build session's choice, by what llama.cpp v0.8.0's converter
  reads. The `hf` folder of the output is left as saved.
- **The check**, on every file written: the layers held are exactly 0 to block count - 1, and
  every per-layer array has the block count's length. Otherwise `RuntimeError`, which both
  commands already end with class `capability`: `the GGUF declares <b> layers and holds no
  tensor of layer <n>`, `... and holds a tensor of layer <n>`, or `... and its <key> has <k>
  entries`. No output is emitted.
- **`ggufLayers`** in the output's `academia.json`: the block count, an integer.

### For the test session

- **Test option**, hidden from help: `--test-gguf-extra-layer`, of `academia train`: the block
  count of the written file is raised by one before the check.
- **BS-732** reads `model.gguf` from the output's artifact, through the API, with a GGUF reader
  of the tests' own or gguf-py's: the metadata keys and the tensor names are in its header, so
  the tensors' data need not be read.
- **BS-733**'s reason names the block count, the test model's layers plus one, and the layer of
  that number less one.

### For the example run

With area 7.14's first run, on homelab: the `model.gguf` of the 60 steps on the 4B declares
`qwen35.block_count` 32 and no `qwen35.nextn_predict_layers`, its `academia.json` gives
`ggufLayers` 32, and homelab's llama-server, v0.4.1 at this writing, loads it and answers one
request. The llama-server is started by the owner's session for this and stopped after.

## A program's `budget`, from specs-fixes-15-v5

FS-382 as amended on 2026-11-21, in batch fixes-15: FS-744's guard ended its attempt with
`budget`, which `end` refused of every task, so the attempt ended `capability` with the
classifier's reason and the guard's words only in its quoted standard error.

- **`end` (`drome_end`, `drome-end`)** accepts `{"class": "budget", "reason": "memory..."}`
  when the calling attempt's node is a program node and the reason, trimmed, begins `memory`.
  The attempt's class is `budget`, its source `task`, its reason the call's; the node is
  blocked with the question a node stopped at its memory limit gets (FS-340), and the
  checkpoint already written is kept (FS-113). Any other `budget` call is refused
  `class-not-allowed`, as before.
- **academia** calls it as it calls `end` for every class, through `unit.fail`; nothing in
  academia changes for it.

### For the test session

- **BS-746**'s program node is the test program that calls drome's tools over the unit
  protocol, as area 1.5's program scenarios use; its third row is BS-316's set-up.
- **BS-725**'s first row then passes as written; nothing in it changes.

## drome and academia, from specs-fixes-15-v4

Areas 1.18, 4.11, 5.27 and 7.16, two more requirements of area 5.26 and FS-553's checkpoint
interval (issues #313 and #314), in batch fixes-15. What is fixed here is what a test or a
session reads; where a record or an entry is named "at this writing", the build session may
fit it to what drome has and says so in its PR.

- **A fenced answer (area 1.18).** Before `drome/json` judges an agent node's answer: the
  answer, trimmed of whitespace, begins with a line of three or more backticks and an optional
  word, ends with a line of as many backticks, and has no other such line between. The content
  is what lies between those two lines. It is stored as the node's output, its digest that of
  the content; the answer as emitted stays in the store by its digest. The `check` record of
  `drome/json` gains `fenceRemoved: true` and `emitted`, that digest; without a fence it has
  neither. `drome/json` then judges the content, so a fence around text that is not JSON still
  fails, its evidence the answer as emitted.
- **The failed attempt's question (area 4.11).** The question drome raises itself, `needed`
  "how <node> goes on after its attempt <id> ...", has `options` `["retry", "fail"]`. A
  question a task raises with `drome_end` keeps the task's options, or none (FS-209). The
  answer `fail`, exactly that word: the node's state is `failed`, its class that of the attempt
  the question came from, its reason `<question> was answered fail: <that attempt's reason>`;
  no attempt starts. Any other answer starts an attempt as before.
- **An errored Check.** Where the reason and the question's `why` say `its output did not pass
  the check <name>` for a Check whose result is `error`, they say `the check <name> ended in
  error: <the check's why>`. The class is unchanged.
- **A closed question.** When an attempt of a node starts, every open question drome raised for
  an earlier attempt of that node is closed by a record `question-closed`, giving the question
  and `by`, the new attempt; it leaves `requests`, the inbox and `view`'s open questions. A
  question a task raised and an approval are not closed so: the first is answered to its own
  attempt (area 4.1), the second is bound to what it approved (FS-220).
- **Checks at a re-application (area 5.27).** For each node, each `checks` entry of its
  `outputs` contracts written without `@version` is resolved to the newest version; where that
  differs from the node's admitted one, the node's admitted record is replaced as for a changed
  node not yet started or a running node's next attempt (FS-275), and a finished node is not
  derived again for it. The answer's `changes` gain `checks`, a list of `{"node", "check",
  "from", "to"}`. `accepts`, a fuse's `checks` and a pinned entry are left. A newest version
  that is flagged refuses the re-application with FS-197's refusal.
- **`jobVersion`** in `attempt-started`'s `identity` is the `metadata.version` of the
  declaration whose node the attempt runs.
- **`view`'s waiting node.** A node's entry gains `waitingFor`, `{"model": "<name>"}`, while a
  request of its current attempt is queued for that Model's `concurrency`; absent otherwise.
  The CLI's `view` prints it beside the node's state.
- **Resources (area 7.16).** The grant of an attempt is released when its unit has ended,
  before the first Check of its contract is given a unit; nothing else of the attempt's end is
  moved. The build session says in its PR what held the grant until now.
- **The checkpoint interval (FS-553).** `checkpoint_every` leaves the options `academia train`
  compares; a checkpoint is then written at the steps the new interval gives.

### For the test session

- **BS-734 to BS-736** are BS-257's set-up; BS-736's Check is area 3.3's executable Check, made
  to exit 3. **BS-737** supersedes `n1`'s output as area 2.2's scenarios do.
- **BS-741** registers `c1` twice as area 3.3's scenarios register a Check; its second row is
  its own job.
- **BS-743** holds the test model's responses with the switch area 1.16's scenarios use.
- **BS-744** declares the host's processors with the seam area 7.2's scenarios use; the Check's
  unit is a real one.
- **BS-745**'s agent answers are the test model's scripted text.
- **BS-738 and BS-739** read the skills as area 5.25's scenarios do.

## As built in batch fixes-15

Tests PRs #307, #310, #311, #315, #316 and #318 and build PRs #319 (merged as 2465c94 on 2026-11-21) and
#321 (merged as a5328c4; main's runs 1744 and 1745 green), from `specs-fixes-15-v1` to `-v5`:
the new areas 1.18, 4.11, 5.26, 5.27 and 7.12 to 7.16, and the corrections to FS-338, FS-382 and
FS-553. academia is 0.7.0. Where the sections above left it to the code:

- **A run-time limit alone (FS-338)**: `resources::waits_for` is shared by nodes and Checks, so a
  declaration of only `maxRunSeconds` and/or `maxWaitSeconds` needs no wait for either.
- **The two completers (7.12)**: the Intel image holds both builds; the SYCL one asks SYCL for a
  GPU before ggml's own check, which otherwise ends the process with its own words. The CUDA image
  keeps `llama-simple`.
- **A unit at its memory limit (7.13)**: `unit_memory.rs` watches every 10 s of the durable clock,
  or on a clock jump over 1 s, while an attempt given `memoryMiB` runs; its question's id is
  `<attempt>-memory`, `raisedBy` `memory`.
- **academia's training (7.14)**: a trial report's `examples.count` and `longestTokens` count every
  example read, those over the limit included. The guard's reason before step 1 ends "no example
  has been trained in this attempt". A step's tokens are those `academia.examples.length` gives.
  The step file is cleared between steps, so a checkpoint's write is not timed. `memory.max` of
  `max`, or no file, is no guard. academia reads its unit's memory in `academia/cgroup.py`.
- **The GGUF's layers (7.15)**: the metadata is corrected through the converter's own `--no-mtp`,
  passed when `config.json` declares `mtp_num_hidden_layers` above 0 and the saved safetensors hold
  no `mtp.*` tensor; the read-back uses the image's gguf-py. `academia pack` writes through the
  same function, so a packed base is checked too.
- **Resources given back (7.16)**: a `lease` record with op `give-back`, appended under the
  attempt's claim once drome has removed its units after the hand-over and before its contract's
  first Check. The claim stays held, holding nothing, until the attempt ends.
- **Fenced JSON (1.18)**: the `check` record of `drome/json` gains `fenceRemoved` and `emitted`.
- **Questions after a failure (4.11)**: drome's own question after a failed or stalled attempt
  offers `retry` and `fail`; a task that ends itself with options of its own, or as
  `underspecified`, keeps its own, none included (FS-209). A question closed by a newer attempt
  (FS-755) is drome's existing `closed` record, `{"question", "reason": "superseded", "by"}`,
  `by` the new attempt: there is no `question-closed` record. An errored Check's reason is "the
  check <name> ended in error:" and its report's last 2,000 bytes.
- **Re-application (5.27)**: `changes.checks` entries are `{"node", "check", "from", "to"}`, in
  every re-application's `changes`, `[]` when none; `waitingFor` is on the node's entry of `view`
  with show `state`.
- **A program's `budget` (FS-382 as amended)**: with a reason beginning `memory` it takes the path
  of drome's own memory-limit ending (FS-340), through `record_failure`: recovery blocks, a person
  is asked `retry` or `fail`, the checkpoint is left. Its source is `task`.
- **The checkpoint interval (FS-553)**: `checkpoint_every` is no longer among the options `academia
  train` compares on a resume; `academia pretrain` still compares it.
- **Tests corrected with the batch**: BS-534 runs alone after the workers (#308, PR #310); the
  tests' rootfs cache drops images containerd no longer holds (#309, PR #311); BS-636's program is
  held at a gate until the step has read both units' devices (#317, PR #318); the unit test of an
  extraction cut off by a crash prepares its snapshots under a lease, as a real extraction does
  (#320, PR #321).
- **The example run**: test/examples/18-training-limits, 2026-11-21, on homelab's Arc: 60 steps
  with `cacheFreed` 60, a GGUF of 32 layers that llama-server v0.4.1 loads, a Check answering on
  the Arc and one on the CPU, and two trial runs.

## Tools others write, from areas 10.1 to 10.7

The first part of section 10's batch (OPEN.md, OQ-73 and OQ-75; issue #276). What a tool must
do is [TOOLS.md](TOOLS.md), which this section does not repeat. What is fixed here is what a
test, a session or a tool's author reads; where a record or an entry is named "at this writing",
the build session may fit it to what drome has and says so in its PR.

**Meets** 10.1: FS-763 to FS-770; 10.2: FS-771 to FS-778; 10.3: FS-779 to FS-785 and FS-836 to FS-839; 10.4: FS-786
to FS-789; 10.5: FS-790 to FS-794; 10.6: FS-795 to FS-798; 10.7: FS-799 to FS-802. `GET
/v0/build` lists `10.1` to `10.7`.

### MCP's revision, on both sides (area 10.1)

- **"Tools: `mcp://` is Streamable HTTP" still holds**, with the revision changed: the proxy's
  requests are those of 2026-07-28, each a `POST` whose `_meta` carries
  `io.modelcontextprotocol/protocolVersion`, `io.modelcontextprotocol/clientCapabilities` and
  `io.modelcontextprotocol/clientInfo`, with the headers `MCP-Protocol-Version`, `Mcp-Method` and,
  for `tools/call`, `resources/read` and the `tasks/` methods, `Mcp-Name`, which the client
  takes from the request's body in the one place that makes these headers, so that no caller
  gives it (FS-955, FS-956). The idempotency key stays
  `_meta["drome/idempotencyKey"]`, and a credential stays `Authorization: Bearer`.
- **The era of an endpoint** is found by its first request, as the revision's compatibility page
  says for HTTP: a 4xx whose body is no modern JSON-RPC error means legacy, and drome then opens
  the endpoint with `initialize` at 2025-06-18, exactly as it did before this area. The era is
  kept in memory for each endpoint and is found again after a restart. The error `-32022` means
  a modern server that does not take 2026-07-28: no fallback, and the attempt fails `policy`
  (FS-765).
- **The client declares** no `elicitation`, `sampling` or `roots`, and the one extension
  `io.modelcontextprotocol/tasks`.
- **A result with no `resultType`** is `complete`, as the revision says, so a server that
  answers a modern request with a plain result is called as modern and never opened with
  `initialize`. The recognised modern errors are `-32020`, `-32021` and `-32022`.
- **`drome mcp` is dual-era on its one stdio stream.** A request whose `_meta` carries a protocol
  version is modern and is answered statelessly; an `initialize` opens the legacy revision
  2025-06-18 for that process, served by the code that served it before. `server/discover`
  answers `supportedVersions`, `capabilities` (`tools`, `resources`, `extensions` with the tasks
  extension), `_meta["io.modelcontextprotocol/serverInfo"]` and `instructions`. Modern results carry `resultType`; legacy results
  do not.
- **`outputSchema`** is written beside each tool's definition in drome's code, and a test
  validates each result against it; a tool whose result is text alone (`artifact` of a text
  artifact, for one) declares none.
- **Not changed:** the MCP server drome gives `claude -p` (area 1.11) and the definitions of
  drome's ssh Tool, which no outside client reads.
- **The test tools** gain a modern mode and keep the legacy one, chosen by each scenario; they
  record every request's headers and `_meta`.

### A kept run (area 10.2)

- **A task is part of its call.** The call's intent is recorded as before; when the answer's
  `resultType` is `task`, drome appends `task {call, taskId, pollIntervalMs}` to the job's log
  before the first `tasks/get`, and the call's settlement is recorded when the task has ended.
  A restart finds calls with a `task` record and no settlement and asks again (FS-772); a call
  with an intent, no `task` record and no settlement is in doubt as before (area 1.1), and a
  Tool that takes the idempotency key is sent the call again, which TOOLS.md's T-8 makes safe.
- **Each distinct `statusMessage`** is a record `task-status {call, message}` in the job's log
  (FS-777). The names `task` and `task-status` are this writing's.
- **The wire** is the extension's: a task answer is flat, `resultType` `task` with `taskId`,
  `status`, `statusMessage`, `createdAt`, `lastUpdatedAt`, `ttlMs` and `pollIntervalMs`;
  `tasks/get` answers `resultType` `complete` with the same fields and `result`, `error` or
  `inputRequests` by status; there is no `tasks/result`; an unknown task is `-32602`; and on
  HTTP the `tasks/` requests carry `Mcp-Name` with the task's id, as the extension's "Routing
  Headers" asks.
- **Asking** is one `tasks/get` at a time for a task, no sooner than its `pollIntervalMs`, 5,000
  ms by default, 250 ms at the least. The attempt's unit waits on its `tool/call` meanwhile,
  holding its lease as a wait for an approval does not: the call is in flight.
- **`maxRunSeconds`** on a Tool counts from the call's intent on drome's durable clock. It is
  the Tool's one run-time limit: the schema refuses it inside a Tool's `resources`, and a
  node's `toolResources.<tool>.maxRunSeconds` is checked against it and replaces it for that
  node's calls. For an endpoint Tool it bounds a task alone; for a started Tool it bounds the
  unit, whatever the call is answered with (FS-782).
- **Outcomes.** `completed` gives the call its result, an `isError` result included; `failed`,
  a lost task and a task its server cancelled fail the attempt `transient` (FS-775, FS-776);
  `input_required` is cancelled and fails it `policy` (FS-778).

### A Tool drome starts (area 10.3)

- **SCHEMA.yaml**: a Tool of class `reads` or `acts` names either `endpoint` or `server:
  {image, command, stateMiB}`; `resources` and `maxRunSeconds` join the Tool, `resources` only
  beside `server`. The class `sandbox` is unchanged, and still "is not MCP".
- **One unit for each call**, made as a program node's unit is, with the label `drome.role`
  `tool` and the attempt's `drome.job`, `drome.node` and `drome.attempt`. It has loopback only
  and no `/run/drome`. drome writes the call to the command's standard input as one line of
  JSON, reads answers from its standard output, and closes the input when the call has ended;
  a task is asked about on the same stream, so the unit lives as long as its run, and no
  longer than the drome that started it: a restart removes it as it removes every unit, and
  its attempt fails `transient` (FS-772). There is no legacy fallback on this stream (FS-779).
- **Resources** are counted as an attempt's are (areas 7.3 and 7.11); the unit's
  `resources.json` is at `/run/tool/resources.json`, with `DROME_GPUS` in its environment, and a
  GPU image is probed and paired as area 7.6 says.
- **`/state`** is a directory of drome's state folder named by the SHA-256 of the Tool's name,
  not its version, the call's arguments in canonical JSON and its artifacts' digests; where the
  calling version's `server.stateKey` names arguments, of those arguments alone, an absent one
  as `null`, and an artifact by its digest. It is mounted
  into one unit at a time, a second call of the same content waiting for the first. A
  directory's last opening is kept beside it, and drome's start and its daily pass remove one
  not opened for 30 days (FS-838). `stateBytes` (FS-839) is summed over its files when the
  call's unit has ended, after the removal a good result brings, and written on the call's
  `settlement`.
- **A node's `toolResources`** (FS-836, FS-837) is a map from a granted started Tool's name
  to `resources`. Admission checks each figure against the Tool version the job resolved; the
  unit of a call is sized from the node's figures, then the Tool's. They are no part of
  `/state`'s key, and they are apart from the node's own `resources`, which size the unit its
  program or agent loop runs in.
- **The definition's read** at the apply (FS-781) runs one unit with the Tool's resources but
  no GPU and no `/state`.
- **A call's result is stored whole**, as the tool answered it, `_meta` included, in canonical
  JSON; drome adds only `reference` beside each artifact its `structuredContent` names. The
  `settlement` holds its digest as `output`, so `drome/class` and `drome/complaint` are read
  from that artifact through the API. `drome-call` reads them from the result `POST
  /v1/tool/call` answers inline; where that result is spilled, the answer is `{"spilled": …,
  "isError": …, "_meta": {…}}`, `_meta` holding the result's keys that begin `drome/` and no
  other (FS-793), and `structuredContent` whole where the result has one: the limit measures
  the result's text, which is what `spilled.reference` holds, so `--output` and `--json` read
  the object from the answer (FS-792). A call that failed before any result settles with
  drome's own error result, which has no `_meta`.
- **An input that reads a Dataset** (FS-786, FS-791) is a list of objects in the items' order;
  an input that is one artifact is one object.
- **Standard error** of a started Tool's unit is recorded as `stream` records of the attempt
  that made the call, as area 1.16 records a unit's; a test reads what a started server wrote
  there.

### Artifacts beside a call (area 10.4)

- **Two forms.** A caller writes `{"drome/artifact": "<input name or digest>"}`; a tool
  receives, and answers, `{"artifact": "sha256:<hex>", "bytes": n}`. drome rewrites the first
  into the second after the channel check (FS-162), which counts the artifact's labels as an
  argument's.
- **Delivery and fetch** stream between drome's store and the tool: `HEAD`, `PUT` and `GET`
  under `<endpoint>/artifacts/`, or bind mounts of the store's files at `/artifacts/<hex>` and a
  per-call directory at `/out`. A fetched artifact is hashed as it is written and published to
  the store only when its digest and size match.
- **The caller's view** of a fetched artifact is a reference as FS-72's is: an agent reads it
  with `drome_read`, a program with `GET /v1/artifacts/<digest>`, and `drome-call --output`
  publishes it.

### `drome-call` (area 10.5)

- **One more name of the helper binary** of area 5.23 (`drome-input`, `drome-output`), mounted
  at `/run/drome/bin`. It speaks `POST /v1/tool/call {"tool", "arguments"}`; `--output` then
  calls `POST /v1/output?name=<name>` with the reference, held and handed over at exit 0 as
  `drome-output`'s is.
- **A tool's class** travels as `_meta["drome/class"]` of an `isError` result; `drome-call`
  calls drome's `end` with it. A class `end` does not take is ignored, and the call is a plain
  error.

### Reads that wait as tasks (area 10.6)

- **A task of `drome mcp`** lives in that process: its id is 32 random bytes in hex, it is held
  in memory, and it ends with the process. `tasks/get` answers from the same wait a held read
  uses (`Drome.posts`, the status push of area 5.7).
- **`notifications/tasks`** are not sent; a client asks.

### The tool specification and its check (area 10.7)

- **TOOLS.md is embedded** in the build, as the skills' files are, and `drome tool spec` prints
  it.
- **`drome tool check`** is drome's own tool client pointed at one server, with no store and no
  log. `--image` runs the command with `ctr` in the namespace `drome`, as a unit without limits.
  For T-7 the check sends the given call once more with a new key and no tasks declared, waits
  30 s at most, passes on anything but a task, and closes the request, which the revision
  makes a cancellation.
  The check's artifact is 64 KiB of its own bytes. Given `--artifact` it sends two `PUT`s:
  that artifact, and one byte to the address of another digest, which a server that keeps T-12
  answers 400 and does not store, as a `HEAD` of that address then shows.
- **The conforming test tool server** and its thirteen switches live in `test/doubles/`.

### Seams and doubles this part adds

- **The started test tool**: an image in `test/doubles/images.py` whose command is an MCP
  server on stdio, scripted by a file baked into the image.
- **No new seam in drome.** A restart in BS-755 is a stop and a start of the tested drome, as
  area 1.1's scenarios do it.

## academia's tools, from area 10.8

**Since batch academia-pin** (2026-12-03, OQ-79), what `academia serve` and its tools do is academia's, restated in academia's own specs and its DESIGN.md, and drome holds no academia code. This section stays as the record of how it was built while academia lived in drome; drome's side now is in "As built in batch academia-pin".

The second part of section 10's batch (OPEN.md, OQ-73, 6b). What is fixed here is what a test
or a session reads; the build session may fit a name "at this writing" to what academia has and
says so in its PR.

**Meets** 10.8: FS-803 to FS-813. `GET /v0/build` lists `10.8`. academia becomes version 0.8.0.

- **`academia serve`** is a new module beside `academia/unit.py`, which stays for `append` and
  for `check --cases`. It speaks MCP's stdio transport, or Streamable HTTP with `--http`, and
  keeps a run as a task: the training still runs in a child process (`python -m academia.train
  job.json`), and the server answers `tasks/get` from the child's state file. MCP is spoken with
  the MCP Python SDK at a version that has the revision 2026-07-28, pinned in
  `requirements.in`; nothing else joins the image.
- **Inputs and outputs** are files: `/artifacts/<hex>` and `/out/<hex>` when drome started the
  server, and a folder under `--state` behind the artifact routes at an endpoint (TOOLS.md, T-11
  and T-12). `train.py`, `pretrain.py` and `corpus.py` read paths where they read the unit
  protocol's artifacts, and are otherwise unchanged; so are the weights, `academia.json` and
  `trial.json` they write.
- **A failure** raised where `unit.fail` was called becomes an `isError` result with
  `_meta["drome/class"]`; one raised where `unit.complain` was called becomes an `isError`
  result with `_meta["drome/complaint"] = {"artifact": "sha256:<hex>", "reason": ...}`.
  `drome-call` maps the artifact back to the input it sent and calls `drome_complain` (FS-811).
  The class `budget` of FS-744 travels the same way.
- **State.** The checkpoint tar of FS-553 and FS-572 is written to `/state/checkpoint.tar`, or
  to `<state>/<key>/checkpoint.tar` at an endpoint, the key as area 10.3 gives it for the
  Tool's `stateKey`: `[model, examples]` for `train`, `[text]` for `pretrain`. A call with
  other options on the same base and examples so finds the checkpoint, and `run.json`'s
  comparison, unchanged, resumes it or discards it. `--http` serves at `/mcp`.
- **Resources.** The memory guard reads the unit's own cgroup as before; the device comes from
  `/run/tool/resources.json`, or from `--device` at an endpoint, where a server given none
  takes the first GPU its backend finds, `cpu` when it finds none (FS-812, from
  `specs-tools-v10`); a run's first status is `starting on <device>` (FS-808).
- **The image's labels** and `academia probe` are unchanged (FS-590, FS-608): a started Tool's
  image is proven on its host as a program node's is.
- **The tests of areas 7.4, 7.5, 7.7, 7.14 and 7.15** keep their scenarios; their steps build each
  training node as FS-806 says, in `test/support/`, and the areas' feature files do not change.
- **Not changed:** `academia check`, `validate`, `pack`, `probe`, `append`, and
  `academia-complete`.

## As built in batch tools, parts A and B

Tests PRs #322, #323 and #324 and build PR #326 (merged as 0490646 on 2026-11-22) for areas 10.1
to 10.7; tests PRs #325 and #328 and build PR #329 (merged as 8423626 on 2026-11-23) for area
10.8; from `specs-tools-v1` to `-v8`. Main's run 1809, on 76fbf81, is green.
academia is 0.8.0. `specs-tools-v9`'s credential of `drome tool check` (FS-800) is built with
part C. Where the sections above left it to the code:

- **The check starts a server as drome does (10.7)**: `drome tool check --image` makes its unit
  through containerd's API, as drome makes one, and not with `ctr run`, which needs root.
- **A started Tool that waits too long (10.3)**: a call that waits for the Tool's resources past
  its time ends the attempt `transient`, reason `tool-resources-busy`.
- **An artifact the attempt may not read (10.4)**: the call is refused `artifact-not-readable`,
  and no intent is recorded.
- **Tasks across a restart (10.2)**: an endpoint task kept in the log is taken up again when the
  resumed attempt makes the same call again; a started Tool's task ends the attempt `transient`,
  `tool-server-ended`. An endpoint task of a program whose attempt ended while drome was down is
  not cancelled by drome: it is left to the Tool's own limits.
- **drome's own MCP server (10.6)** answers `initialize` with 2025-06-18 always; the 2026-07-28
  form is per request.
- **`/state` (10.3)** is an ext4 image mounted on a loop device, sized `stateMiB`, counted in the
  ledger as `<unit>-state`. Its key (FS-784, `stateKey`) is the Tool's name and the named
  arguments alone, as the tool receives them, an argument the call does not give being `null`;
  artifacts outside those arguments are no part of it.
- **`stateBytes` (FS-839)** is read once the unit has ended: 0 when drome removed the state,
  otherwise the sum of the sizes of the regular files in the state's filesystem, read with
  `debugfs`. It is absent for a Tool with no `stateMiB`, and where the call's unit never started.
- **The unit API for `drome-call` (10.5)** gained `inputs` in `POST /v1/tool/call`, a name or a
  list of names for an argument, and `artifact=<digest>` in `POST /v1/output`.
- **Artifacts (10.4)**: one a result names that the call itself named as an argument is not
  fetched again. A name that is a Dataset the node reads becomes the list of its items' objects
  in their order; a name that is one input is one object, and is tried first (FS-786).
- **`--input` (FS-791)** given again for one argument is the list of all in the order given. A
  Model's weights are named by the Model's name, as the node names it, or by `name@version`.
- **A spilled result (FS-792, FS-793)** is answered to a program as `{"spilled", "isError",
  "_meta", "structuredContent"}` for every Tool call a program makes: `_meta` always there, empty
  when the result has no `drome/` key, and `structuredContent` whole where the result has one,
  the limit measuring the result's text. `drome-call` writes only the stand-in as the result's
  text, and its reason for an error is `tool-result-spilled: … the whole is <reference>`.
- **The check's artifact (FS-801)** is sent as a list of one where the tool's schema types the
  argument an array, and T-11 passes on an error whose complaint names the digest sent.
- **`academia serve` (10.8)** is written with the MCP Python SDK, `mcp` 2.3.0; the locks gained
  its 15 packages and moved no existing pin, `lock.sh` now holding a new resolution to the pins
  the lock already has. `train` and `pretrain` are tasks and answer -32021 to a client that
  declares none; `corpus` ends in the call. Each checkpoint's step is queued and shown to one
  `tasks/get` in turn, so drome's poll records every one as a `task-status`, and a failed run
  that left a checkpoint names its step last. Arguments a command would have refused are the
  class `underspecified`. `tasks/cancel` cancels a task whose run had already ended, dropping
  its result.
- **`academia serve` at an endpoint**: the state key is the SHA-256 of `{"tool", "stateKey"}`;
  with no `--state` a run works in a temporary folder and keeps no checkpoint; and as built it
  trained on `cpu` unless given `--device`, saying which device in its result alone, which
  `specs-tools-v10` changes (FS-812, FS-808), built with part C. The server stays beside the
  training child, about 47 MiB in the unit.
- **A tool's complaint (FS-811)**: `drome-call` makes it with `drome_complain`, naming the input
  the artifact is, before it ends the attempt.
- **The commands that became tools** (`academia train`, `pretrain`, `corpus`) exit 2 naming
  `academia serve` (FS-807). The examples 12, 13, 15, 16 and 18 ran with those commands, on
  academia up to 0.7.0, and are kept as they ran; example 19 is the same work as tool calls.
- **Tests corrected with the batch**: a closed area's scenario whose node is granted academia's
  Tool keeps that area's meaning of a shared step (`of_a_closed_area`, PR #328, BS-557).
- **CI, from this batch**: the suite runs with two workers fewer than the processors; after a
  run CI removes the test images the run pushed and drome's old agent images; a CI machine keeps
  only the academia version main builds; and a role session removes its batch's trees and build
  cache from the test machine when its PR is merged (the owner, 2026-11-23).
- **The example run**: test/examples/19-academia-tools, 2026-11-23: a tiny model made and tuned
  by `corpus`, `pretrain` and `train` through started Tools on homelab's Arc (941 s), and by the
  same tools at an endpoint served from `academia:0.8.0-cuda` on a second host's GTX 1650, called
  from homelab's drome (532 s). `drome tool check` passed every rule it reached against that
  endpoint.
- **Left open**: a drome killed during an image's unpack holds the other dromes of its host
  (#327); closed-area scenarios that failed at random under the heavier suite, and a registration
  found stalled in area 7.2 (#330). Whether a server at an endpoint should take the GPU it
  finds was the owner's, and he decided on 2026-11-24 that it does (`specs-tools-v10`).

## The agora, from areas 10.9 to 10.11

The third part of section 10's batch (OPEN.md, OQ-73, 7b, and choice 3 as area 10.11 writes it). What is fixed here is what a
test, a session or a participant reads.

**Meets** 10.9: FS-814 to FS-822; 10.10: FS-823 to FS-831; 10.11: FS-832 to FS-835. `GET
/v0/build` lists `10.9` to `10.11`, and gives `agora` with the version of the binary drome
starts.

### The service (area 10.9)

- **A crate of its own**, `code/crates/agora`, with one binary, `agora`: `agora serve` and
  `agora participant add`. It depends on nothing of drome's crate. Its state is one SQLite file
  under `--state`: `participant (name, token_sha256, admin, vouches)`, `conversation (name,
  max_bytes)`, `joined (conversation, participant)` and `message (conversation, seq, participant,
  as, at, text, key, erased)`, a message's number assigned in the insert's transaction.
- **A token** is 32 random bytes in hex, printed once and stored as its SHA-256.
- **Its tools' results** are `structuredContent` with an `outputSchema`: `post` answers
  `{seq}`, `messages` `{messages: [{seq, from: {participant, as?}, at, text?, erased?}]}`,
  `members` `{members: [...]}`. A refusal (`not-joined`, `not-found`, `not-admin`,
  `not-vouching`, `message-too-long`) is an `isError` result whose text begins with that word.
- **`messages` with `wait`** is a task for a client that declares tasks, as drome's own is
  (area 10.6), and a held read otherwise.
- **`agora.rs` leaves drome's crate.** What stays in drome is what is drome's: labels and their
  checks, the tags, the push and its records, joins declared at admission, people's joins and
  the surfaces. The tables `conversation_message` and `conversation_join` go; `conversation_join`'s
  rows for people stay drome's, since who the owner let in is drome's record (FS-462).

### drome as its client (area 10.10)

- **What leaves drome for an agora (FS-252, from `specs-tools-v11`)**: a Conversation's
  `endpoint` is the declaration of where drome connects for it. At its apply drome sends
  `create` and `join`; for a member's post one `post`; before each step request of a member one
  `messages` for each Conversation it joined; for a wait one `messages` with `wait`, then
  `tasks/get` until it ends and `tasks/cancel` if drome's seconds end first; for the owner's and
  the session's posts and reads through drome's API the same calls; for an erasure one `erase` a
  message. The log holds the `posted` record and the post's `closing`, the `pushed` record and a
  `read` of each message a read brought, the wait's `closing`, and the erasure; a read that
  brought nothing leaves no record, and no record names the endpoint, which the Conversation's
  registration holds.
- **drome's own agora** is the `agora` binary found beside `drome`, started at `drome serve`
  on `127.0.0.1` at a port drome picks, with `--state <drome's state>/agora`, and stopped with
  it; drome makes its own participant, an admin that vouches, at the first start and keeps the
  token in its state directory, readable by drome alone. It is not a unit and not a Tool.
- **drome reaches an agora with its tool client** of areas 10.1 and 10.2: the modern revision,
  the call's id as `drome/idempotencyKey`, a Conversation's `credential` as the bearer token.
  A Conversation's agora is no Tool, is granted to no node, and no model is offered its tools:
  a member is still offered `drome_post` and `drome_wait` alone (FS-402).
- **A post**: FS-407's checks, then `post {conversation, text, as: "<job> <node> <attempt>"}`;
  the `posted` record's `seq` is the agora's. The message artifact of area 9.1 keeps its shape,
  with `from` drome's own job, node and attempt.
- **A push**: `messages {conversation, after}` for each conversation the attempt joined, each
  message stored as area 9.1's message artifact, `from` being `{participant, as}` for a message
  drome did not post; the `pushed` record is unchanged, so a request is rebuilt from the log
  and the store with no agora (FS-410).
- **A wait** is one `messages` call with `wait`, as a task; drome's own waits (`Drome.posts`)
  are woken by it.
- **A message before its conversation existed in this agora** does not arise: an import of the
  messages of a drome built before this area into its own agora is made once, at the first
  start after the upgrade, keeping their numbers.
- **SCHEMA.yaml**: a Conversation gains `endpoint` (`mcp://`), `credential` and `outside`.

### Participants outside drome (area 10.11)

- **Whose message it is** is read from `from.participant`: drome's own participant name at that
  agora, or another's. Another's is tagged `[<participant>]` or `[<participant> <as>]`, with no
  alias line of FS-450.
- **Labels**: every message is stored with the Conversation's labels, as before. `outside:
  true` adds what FS-307 adds for an outside tool, to the attempt that was pushed such a
  message, and FS-308's approval to the admission of a member.

### Seams and doubles these parts add

- **A test agora** is the real `agora` binary, started by the test with a recording proxy in
  front of it (`test/doubles/`), which the test can stop.
- **No new seam in drome.**

## As built in batch tools, part C

Tests PRs #331 and #332 and build PR #333 (merged as 0060cc0 on 2026-11-24) for areas 10.9 to
10.11, from `specs-tools-v9` to `-v11`. Main's run 1816, on 0060cc0, is green. With it came what
parts A and B had left to this build: `drome tool check`'s credential (FS-800,
`specs-tools-v9`), academia 0.8.1 (FS-812 and FS-808, `specs-tools-v10`), and the corrected
example of the skill drome-train-model. Where the sections above left it to the code:

- **The `agora` binary is the agora crate's own** (`code/crates/agora`, `[[bin]] agora`): the
  crate depends on nothing of drome, and drome's package does not depend on it. CI builds `-p
  agora` in both profiles after drome's builds, which puts `agora` beside `drome`, where drome
  and the tests look for it. `cargo test -p drome` alone, on a clean target, does not build it,
  and drome's integration test that runs `drome serve` needs it: `cargo test --workspace` does.
- **The agora's file (FS-822)** is one SQLite file, `agora.db`, with a rollback journal and
  `secure_delete`, never a write-ahead log, so an erased message's text is overwritten when the
  erasure commits and no second file keeps it; `synchronous` is `FULL`. A participant's token is
  kept as its SHA-256 alone.
- **What the agora answers**: `post` refuses in the order `not-found`, `not-joined`,
  `not-vouching`, a key already taken (answered its number), `message-too-long`. `members` needs
  no join. `create` of a name already made answers `{name, maxBytes, exists: true}` and no
  error. `join` and `leave` answer `{conversation, participant, changed}`; drome learns its
  participant name at an endpoint's agora from that answer, and keeps it.
- **A waiting read's task (FS-819)** lives in the agora's memory: it ends at a post or a cancel,
  never by its `wait`; `pollIntervalMs` is 250; a call sent again with its key is answered the
  same task; a task belongs to its participant; one nobody asked about for a day is forgotten.
- **The agora's port**: `--http 127.0.0.1:0` takes any free port, and once it listens the agora
  writes `listening <address>` on its standard output.
- **drome's own agora (FS-823)**: a thread of drome starts `agora serve`, reads `listening
  <address>` from it, waits on it and starts it again on the same port if it ends while drome
  serves. The child is told to end when that thread does, so a killed drome leaves none; a drome
  that is stopping marks its agora as closing first, and the thread waits half a second before
  a restart, so an agora ended with drome's process group is not started again. drome's
  participant is `drome`, its token in `<state>/agora-token`, mode 0600. Starting it adds about
  20 ms to drome's start. `GET /v0/build` gives `agora`, the version of the binary drome starts.
- **drome connects to its own agora only when a Conversation held there is used**: at its start
  it connects to nothing (BS-827 makes no exception for drome's own agora).
- **A Conversation's name at its agora**: one naming no endpoint is the conversation
  `<project>/<name>` at drome's own agora, created with `maxBytes` 32 MiB so that drome's own
  limit, the policy's spill limit, is the one that binds (FS-831). At an endpoint the
  conversation's name is the Conversation's.
- **A post (FS-825)**: its key is the call's id, its `as` is `<job id> <node> <attempt id>`. A
  post keeps what area 9.1 built, no intent and no settlement: the `posted` record and the
  call's closing are written after the agora answered, in one transaction with drome's copy.
  Across a restart, a loop that asks again for the same response and index is given the same
  call id while no record of it exists, so the agora answers the first post's number and adds
  nothing. An agora's refusal reaches the member as drome's refusals do, `{"error": {"code":
  <word>, ...}}`, `message-too-long` with `bytes` and `limit`.
- **Whose message it is (FS-832)**: from drome's own participant, an `as` of three words is a
  member's, and `owner` or `session` a person's; anything else is another participant's.
- **drome's copies (FS-829)**: the table `message_copy`, the index of the artifacts by
  conversation and number, with `participant` and `as_name`. A copy is made at a post, and at a
  push or a read for what drome did not post; a message the agora gave as erased is stored with
  `erased: true` and no text. A read that meets a message of this drome with no copy yet waits
  up to 2 s for its poster to record it.
- **Reads through drome's API** (`GET /v0/conversations/<name>/messages`) go to the agora and
  keep copies too; an agora that is not reached answers 502, `agora-not-reached`. People's
  joins and leaves stay drome's records: drome's participant joins at the apply.
- **A wait (FS-828)**: with nothing new, one `messages` with `wait` for each Conversation
  joined, as tasks, asked about every 250 ms; drome cancels them when its seconds, on its own
  clock, have passed or the attempt ended. To an agora that keeps no task, the read is held 20 s
  at most at a time.
- **`outside: true` (FS-834, FS-835)**: the Conversation's completed labels carry
  `outside-provenance`, so every message of it does, an attempt pushed one has read it, and its
  outputs and what derives from them carry it, while a member can still post back. The approval
  is an `outside_approval` of kind `Conversation`, of its latest version's digest.
- **`conversation-agora-fixed`** compares `endpoint` and `credential` with the first version's;
  a credential that names no Secret refuses the apply. A dry run reaches no agora.
- **Erasure (FS-830)**: after the erasure's own transaction, one `erase` for each copy it took,
  recorded as asked; one that could not be sent is sent at drome's next start and after the
  next erasure.
- **A drome of an earlier build**: at its first start on this build, the messages it holds are
  posted to its own agora in their order, under keys `drome-import-<n>`, so each keeps its
  number; one an erasure took is posted empty and erased; `<state>/agora/imported` marks it
  done. No scenario covers it.
- **academia 0.8.1**: `academia serve --http` asks PyTorch for a device in a process of its
  own, so the server still never holds PyTorch; a task's first `statusMessage`, `starting on
  <device>`, is set when the task is made, so it is on the task's first answer.
- **The Python client**: `drome.manifests` is generated again from SCHEMA.yaml, which several
  batches had not done (`server`, `resources`, `items`, `optional`, `retries`, `toolResources`,
  `requests` and `maxCapabilityRetries` arrive with the Conversation's three fields).
- **Tests corrected with the batch**: BS-807's step reads a post's call id from its `closing`,
  not from an intent (PR #332). The capture step of area 1.11 hands a Conversation's member to
  BS-827's support code and is otherwise unchanged.
- **For whoever runs the suite**: the venv needs `tools/python/specs/requirements.txt`
  installed, or area 1.14's rows fail for want of asyncssh.
- **The example runs**, 2026-11-24, on homelab's drome built from 0060cc0. Its first start
  moved the 82 messages of the 11 Conversations the earlier build held into its own agora, under
  their numbers, and test/examples/03-conversation's job then ran unchanged (iteration 7, three
  models agreeing in seven posts). test/examples/20-shared-agora: `agora serve` on a second host
  with no drome, a Conversation of homelab's naming it by `endpoint` and `credential`, and a
  script holding a participant's token in the same conversation as a model: its question was
  pushed tagged `[ana]`, the model's answer reached its waiting read, and `drome tool check`
  passed every rule it reached with the token as its credential. Example 4, the owner in a
  conversation, was not run again: it needs the owner's own posts.
- **Left open**: #327 and #330, as after parts A and B. Run 1812, on the build's own head,
  failed BS-257 (area 1.5) alone, in 13 s during which the whole test machine wrote nothing,
  right after the kernel ended a tool unit at its memory limit (#330); the same tree passed
  twice after it.

## What drome holds, from areas 5.28 to 5.30

Written on 2026-11-24, from the owner's decision on [OPEN.md](/OPEN.md), OQ-76 (issue #334),
choice 6a: each thing drome holds, where it is listed, who may end it and what ending leaves,
in one place, so that a batch that adds something adds its row. A gap this table shows is an
issue of its own, never fixed here.

**Meets** 5.28: FS-840 to FS-844; 5.29: FS-845 to FS-852; 5.30: FS-853 to FS-857. `GET
/v0/build` lists `5.28`, `5.29` and `5.30`.

### Two sides, named alike

What is **declared** is listed by `objects` and read by `object`. What **runs** is listed by
`views` and read by `view`. A Schedule is on both sides: declared as an object, running as a
view. Every listing shows what is live, and `all` adds what has ended.

### The kinds

| Kind | Listed by | Read by | Ended by | What ending leaves |
|---|---|---|---|---|
| Model, Tool, Check, Policy, Role, Template | `objects` | `object` | `delete`, the owner's (FS-845); refused while in use (FS-846) | its versions, readable and marked `deleted`; its name free; no new job names it (FS-847) |
| Secret | `objects` | `object`, never its value | `delete` | its versions, marked, every value erased (FS-848) |
| Conversation | `objects` | `object`; its messages by `messages` | `delete` | its versions, marked; its messages erased at its agora where reached (FS-849) |
| Dataset | `objects` | `object`; `GET /v0/datasets/<name>` | `delete` (area 5.22) | its versions, marked; its items in lineage, marked; its content erased unless held elsewhere |
| Schedule | `objects` as declared; `views` with its state | `object`; `view` | `cancel` stops it; then `delete` (FS-851) | its versions and firings; the jobs it admitted; its name free once deleted |
| Project | `objects` with the kind `Project` (FS-841) | `object` | `delete`, once it holds nothing live (FS-981) | its versions, marked `deleted`; its name taken for good (FS-983); its finished jobs, Imports and spend, the owner's to read (FS-982) |
| Job | `views` | `view` | `cancel`; never deleted (FS-852) | its log and rows, for good (OPEN.md, OQ-39) |
| Skill | not part of OQ-76 | — | — | — |

### What is no manifest kind

As built on 2026-11-24, with what areas 5.29 and 5.30 add. "Not ended" and "not listed" are the
gaps; each is opened as an issue when this section is approved.

| Thing | Listed by | Ended by | What ending leaves |
|---|---|---|---|
| An approval of a Model, Tool, Conversation or Schedule version | `approvals`; with `all` those ended (FS-854) | `withdraw` (FS-853); the object's deletion (FS-850) | its record, with who ended it, when and why |
| A request or question | `requests`; a job's status | its answer (`response`); its job's end (FS-436) | its record in the job's log |
| A Schedule's firing | `view` of the Schedule | not ended | its record, as long as the Schedule's rows (OQ-39) |
| A GPU probe's result | `hosts` | the owner clears it (FS-589) | nothing |
| An import | `objects` and `object`, the kind `Import` (FS-869); `GET /v0/projects/<p>/imports` | not ended (OQ-78, 2b) | — |
| A host and its runners | `hosts` | drome's configuration, not an operation | — |
| An artifact | not listed: read by its digest (OQ-39) | erasing a principal (FS-313); deleting its Dataset (FS-636); clearing what nothing reaches is OQ-39's | a deletion record at its digest |
| A conversation's message | `messages` | erasure (FS-411, FS-830); its Conversation's deletion (FS-849) | its number, erased (FS-822) |
| A started Tool's state | not listed; a settlement's `stateBytes` (FS-839) | 30 days unopened (FS-838); a call that ends well; its Tool's deletion (FS-850) | nothing |

### The surfaces areas 5.28 to 5.30 add

- **`views`**: `GET /v0/views?kind=&name=&schedule=&since=&limit=&all=&project=`; `drome views
  [--kind <k>] [--name <n>] [--schedule <s>] [--since <time>] [--limit <n>] [--all] [--project
  <p>]`; the MCP tool `views` and the client's `views()`, with the same names (FS-842, FS-843).
- **`objects`** gains `all` on each surface (FS-840), and the kind `Project` (FS-841).
- **`delete`**: `DELETE /v0/objects/<kind>/<name>?project=`; `drome delete <kind> <name>
  [--project <p>]`; the MCP tool `delete`, arguments `kind`, `name`, `project`; the client's
  `delete(kind, name, project=None)`. `drome dataset delete`, the tool `dataset_delete` and
  `DELETE /v0/datasets/<name>` are removed (FS-845).
- **`withdraw`**: `drome withdraw <kind> <name> [<version>] [--project <p>]`; the MCP tool
  `withdraw`, arguments as `approve`'s; the client's `withdraw(kind, name, version=None,
  project=None)` (FS-853). The API: `POST /v0/outside-approvals/withdraw` with the body of
  `POST /v0/outside-approvals`, for a Model, Tool or Conversation, and `POST
  /v0/schedules/<name>/withdraw` with `{}` or `{"version": n}`. `approvals` gains `all`
  (FS-854), `GET /v0/approvals?all=true`.
- **What a delete answers**: `{"kind", "name", "project", "version", "at"}`, a Dataset's also
  what area 5.22 gives, a Conversation's also `agora`, `{"state": "erased", "messages": n}` or
  `{"state": "not-reached", "endpoint"}`. A refusal is `{"error": <code>, "reasons": [...]}` as
  everywhere. A started Tool's kept state is under `tool-state` in drome's state.
- **The CLI's exit statuses** are those of `drome dataset delete`: 0, 1 on a refusal, 3 when
  drome is not reached.

## The two tools from another client, from area 10.12

Written on 2026-11-24, from the owner's decision on [OPEN.md](/OPEN.md), OQ-77 (issue #336), and
from the test session's questions on area 10.12.

**Meets** 10.12: FS-858 to FS-864, and rule T-14 of [TOOLS.md](TOOLS.md) in `drome tool check`
(FS-802). `GET /v0/build` lists `10.12` once drome's check tests T-14; what `academia serve` and
`agora serve` do is theirs, in academia 0.9.0 and the agora 0.2.0.

- **The older revision**: each server answers `initialize` at `2025-06-18` on the same address,
  `/mcp`, and gives a client that opened so no session id it must send back. The agora's
  `Authorization` is as before; a participant that calls `create` is an admin (FS-816).
- **academia's `view` and `cancel`** each take `{"run": "<key>"}`, the key a string, and
  require it. `view` answers `structuredContent` `{"run", "state"}` with `status` while
  `working`; `result` when `completed`; `error`, `{"message", "class"}`, when `failed`. An
  unknown key is a result with `isError` whose text names the key.
- **A long call with no tasks** answers `structuredContent` `{"run", "state": "working",
  "status"}` and `resultType` `complete` (FS-859).
- **`--files`**: a `{"path": "<p>"}` object stands wherever an argument takes an artifact
  object, so inside the lists `seeds`, `examples` and `text` and as `model`. A result's
  artifact object gains `"path": "out/<hex>"`. A refused path is a result with `isError`.
- **What a test can see of FS-864**: that no content of a file outside the folder is in the
  answer or the server's output, and that such a file's access time did not move.

## As built in batch fixes-16

Tests PRs #338 and #339 and build PR #340 (merged as 3f11366 on 2026-11-25) for areas 5.28,
5.29, 5.30 and 10.12, for FS-865 in area 1.2 (issue #327), and for the amended scenarios of
areas 5.22 and 10.7, on `specs-fixes-16-v3`. Main's run 1854, on 3f11366, is green: 1,421
scenarios. No crate was added. The agora is 0.2.0 and academia 0.9.0
(`sha256:fc48896ff28a7972ce5f965e6e0e88ec5800021283a1a0c5acd3cd04b43becd8`, and `-cuda`
`sha256:85271f1a6121deb6996fa84b0dbda7dc647dfbf696b2b6e34adcb08c9ed524f7`). Where the two
sections above and FS-865 left it to the code:

- **How a drome knows another is gone (FS-865).** Each drome listens on a Unix socket in the
  abstract namespace, `drome-alive-<run>`, for as long as its process lives, and labels each
  layer extraction it prepares with that name (`drome.alive`). A drome that waits for an
  extraction asks the socket: only a refused connection says its drome is gone. 60 s after it
  first found it gone, and if the extraction is still that drome's, it removes it and unpacks
  the layer itself. An extraction with no such label, one of an earlier build, is waited for as
  before, up to the hour.
- **`crash_point(job, node, unpack=True, hold=True)`** is a seam point of its own: the unpack's
  thread waits for good, and drome goes on serving.
- **Deletions** are a table `object_deletion` (project, kind, name, the highest version then,
  when, by whom); a version is `deleted` by the first deletion at or after it. A Dataset keeps
  area 5.22's own tables, and its delete is the same code, reached through the one `delete`.
- **A name deleted in its project and still held in `shared`** resolves to the one of `shared`.
- **A Secret's values (FS-848)** are removed from its versions' rows, the one change an
  object's version takes; the database is then written anew (`VACUUM`) and its write-ahead log
  emptied, so that no freed page or log frame keeps a value.
- **A Secret is never "in use" (FS-846)**: the requirement names jobs, Schedules and a Project's
  policy. A Secret that a live Tool or Conversation names as its credential can be deleted, and
  that Tool's or Conversation's next call then finds no value and fails. Kept so by the owner,
  2026-11-25: the Secret stays deletable.
- **A Conversation's delete** erases at its agora each message not yet erased, and counts
  those; it removes the bytes of each copy drome kept, whatever the agora answered. Reading,
  posting to and joining a deleted Conversation is refused 410 `deleted`.
- **A started Tool's state** is found by a file beside it that names its Tool, written at each
  opening; state kept before this build names none and lapses after 30 days as before.
- **Approvals.** One that stands is a row as before; one withdrawn, or whose object was
  deleted, is moved to `approval_ended` with who, when and why. An approval given again is a
  new row.
- **A withdrawal at run time (FS-855)** is asked before each model request, each tool call,
  each post and each read of the attempt's Conversations. Its failure is `policy` from
  `structural`, its node always blocked with a question for a person offering `retry` and
  `fail`.
- **`views`**: the `schedule` filter keeps the jobs that Schedule admitted and no Schedule
  entry; a `limit` above 1,000 is taken as 1,000; a deleted Schedule is still listed with
  `all`, as cancelled.
- **A Schedule whose job names a deleted object** is refused at its apply. It is the only
  check of its job's names made there: what it names that is not registered is still its
  firing's to refuse.
- **T-14 in `drome tool check`**: the handshake at 2025-06-18, `tools/list` under it, and both
  revisions in the server's `-32022`. That last check sits under T-14, not T-3, so that a
  server made before T-14 fails one rule. A started server speaks one revision on a
  connection, so its handshake is made with a second start of it.
- **The agora** answers `initialize` with 2025-06-18 whatever version is asked, as that
  revision has a server answer a version it does not speak, and opens no session.
- **academia** keeps a keyed run as the task it already was. `view` shows where the run is and
  consumes no status; before the first step its status is `starting on <device>, before its
  first step`. A `{"path"}` is copied among the server's artifacts under its digest before the
  call; a result's artifacts are linked or copied to `out/<hex>`. Its input schema takes a path
  only when it was started with `--files`.
- **academia and the MCP SDK (2.3.0)**: the SDK lists only the modern revision in `-32022`.
  academia replaces the one place the SDK builds that list so that it names 2025-06-18 too;
  where the SDK is not as expected it changes nothing and says so on standard error.
- **FS-864 as tested** is shown by access times and by what the server wrote: an open that
  reads nothing would not be seen. academia resolves the path and refuses before any open.
- **The skills** name `views` and `delete`, say that a deleted object is listed with `all`, and
  that a cancelled Schedule's name is refused until the owner deletes that Schedule.
- **The tests' own corrections**: the nine steps of issue #330 that read once now read again
  for up to 30 s; a server a test starts on a port the system had just given no longer takes
  another scenario's test tool server for its own; and the port of drome's own agora is read
  from the agora's listening socket, since its arguments give `127.0.0.1:0` (PR #339).
- **What a registration of area 7.2 waits on** (issue #330): its comparison, inside the
  `drome_register` call; the only limit there is the claim's lease, 30 s, renewed every
  quarter lease. The `stalled` registrations of runs 1794 and 1801, and the four closed
  scenarios that run 1834 lost, were the test machine standing still for longer than a lease
  (OQ-17), not drome.

## As built in batch fixes-17

Tests PR #344 and build PR #345 (merged as e735198 on 2026-11-25) for FS-869 in area 5.28 and
FS-866 to FS-868 in area 10.12, on `specs-fixes-17-v1`. Main's run 1864, on 65926a3, is green:
1,430 scenarios; the run on the merge itself, 1862, lost BS-402 alone (OQ-17). No crate was
added. academia is 0.9.1 (`sha256:dee9f9818e466677009962a280a7d4e0129dcd39e3be16706c03a5c12949bf57`,
and `-cuda` `sha256:dc9de08732262c805298b011ee330bb800082b7fb73f11eaeb80ba58f0962092`): no
argument and no field of a result changed. Where the requirements left it to the code:

- **An Import's entry and record (FS-869).** `objects` answers `{kind: "Import", name, project,
  version}`, the version its latest. `object` answers `{kind, name, project, version, digest,
  reference, labels, from: {project, job, node, record}, at}`: `reference` is
  `<name>@<version>`, as a job's input pins it, and `from.record` the reference to the
  exporting project's record. The project is the one named, or the caller's only one; a caller
  who is neither a member of it nor the owner is refused `other-project`; a version the name
  has not is `not-found`, as a name is. `delete` refuses the kind after the owner check and
  before anything is read. `Import` is no manifest kind: `apply` does not take it, and
  `bad-kind` names it beside the kinds.
- **The text of a result (FS-866).** With a folder, the text is written again once each
  artifact has its `path`: `<field> <digest> of <n> bytes, written to out/<hex> under the
  server's folder`. With no folder it is as before.
- **What is refused at the call (FS-867).** The call's options, for `train`, `pretrain` and
  `corpus`: an argument the tool does not take, the refusal listing those it takes; a text for
  a number, whatever it spells; a number for a text; a fraction for a whole number, a whole
  number written as a float being taken; and what a command's parser refuses of the options
  together (`pretrain` with neither or both of `steps` and `tokens`). A `model`, `examples` or
  `text` that is no artifact is still refused in the run, as `capability`: the call checks what
  the arguments alone show, and an artifact is read in the run.
- **drome as academia's caller.** An error result at the call ends the attempt with its class,
  as the failed task did; no closed scenario depended on the order.
- **A cancelled run (FS-868)** is written of once on standard error, `academia serve: the run
  <key> of <tool> was cancelled, and its training stopped`, only where the run was working. A
  training process that the cancel killed and that had ended before the server looked is
  cancelled too, and no longer a `transient` failure of status -9.
- **Skills.** `drome-train-model` names `academia:0.9.1`; no other text changed.

## Tools installed while drome serves, from areas 11.1 to 11.6

Section 11's batch (OPEN.md, OQ-79). What a tool must do is [TOOLS.md](TOOLS.md), which this
section does not repeat. What is fixed here is what a test, a session or a tool's author reads;
where a record, a route's body or a path is named "at this writing", the build session may fit
it to what drome has and says so in its PR.

**Meets** 11.1: FS-870 to FS-890; 11.2: FS-891 to FS-893; 11.3: FS-894 to FS-905; 11.4: FS-906
to FS-918; 11.5: FS-919 to FS-935; 11.6: FS-936 to FS-941. `GET /v0/build` lists `11.1` to
`11.6`.

### A Tool is a server (area 11.1)

- **SCHEMA.yaml**: `toolSpec.calls`, a map from a call's name to a `toolCall`; `toolRef`, a
  `ref` with an optional `.<call>`, wherever a manifest names a tool that is granted, proposed,
  pre-approved, compensating or listed for a member. A server Tool, one with an `mcp://`
  endpoint or a `server`, requires `calls` and refuses the seven fields that are a call's beside
  it; drome's ssh Tool and the `sandbox` Tools refuse `calls` and keep their fields. A policy's
  channels and a node's `toolResources` keep `ref` and `name`: they name the Tool.
- **Admission resolves a reference to a pair**, a Tool's version and a call. A server Tool's
  reference with no call becomes one pair for each call that version lists, in the manifest's
  order; a node's grant is then a set of pairs, and everything admission checked of "a tool" it
  checks of a pair: the declarer's entry (FS-884), the class and the node's kind (FS-883), a
  pre-approval's `targetArg`, the owner's approval, which it reads from the pair's Tool (FS-888).
- **The name a model is offered** is `<tool>_<call>`, and drome divides a called name at its
  first `_`. A name with no `_` is one of drome's own Tools, as before. On the Claude Code wire
  (area 1.11) the name is `mcp__drome__<tool>_<call>`, the prefix as before.
- **Records.** A call's intent keeps its `target`, `{kind: tool, name, version}`, which gains
  `call`, the call's name (FS-880); a call of drome's own Tools has no `target.call`. The
  intent's own `call` stays the call's id. Nothing else of the log changes.
- **The definition read** is one `tools/list` at the apply for the whole Tool, made only when a
  call declares neither `description` nor `parameters`; each call's definition is stored with
  the version, and `GET /v0/objects/Tool/<name>` answers `calls.<call>.definition`,
  `{description, parameters, source}`, beside what the manifest gave for the call; `source` is
  `declared` or `served`, as area 1.13 has it for a Tool's definition.
- **The unit protocol's `tool/call`** takes `tool` as `<tool>.<call>`, or a Tool's name where it
  lists one call; `drome-call` passes its first argument through and adds nothing.
- **A started Tool's state** (FS-784) is keyed by the Tool, the call, and the arguments and
  artifacts as before.
- **A database of an earlier drome** holds server Tool versions with no `calls`. At this
  writing they are read as listing one call named as the Tool, with the fields that are a
  call's moved to it, which is what such a Tool was (FS-641); they are not rewritten, and a job
  admitted with one keeps running. No requirement tests this, and the build session says in its
  PR what it did.

### What a tool brings (area 11.2)

- **`drome tool check`** asks `resources/list` and `resources/read` in the revision it found
  the server to speak (area 10.1). T-15 validates the document against `toolTemplate`, compiled
  in with the schema, then compares its calls with `tools/list`; T-16 parses each `SKILL.md`'s
  frontmatter as FS-442 does. A server that answers `resources/list` with "method not found",
  or lists neither resource, is `skipped` for both.
- **The test tool server** gains resources, switched on and off, a template and a skill it can
  break in each way BS-882 names, and an image form of itself.

### Installing a tool (area 11.3)

- **`POST /v0/install`** takes, at this writing, `{endpoint | image, command, name, project,
  credential, outside, keep, stateMiB, spec}` and answers `{tool, project, version, calls:
  [{name, class, riskClass}], skills: [<name>]}`. The command, the MCP tool and the Python
  client pass the same fields on (FS-244).
- **The order** is: the caller is the owner; the server is reached, or started once in a unit;
  `resources/list`; the template is read and validated; each skill's files are read and its
  `SKILL.md` checked; `tools/list`; the manifest is built from the arguments and the template;
  and it is applied by the code that applies any Tool, so that every refusal of an apply is a
  refusal of an installation. Nothing is recorded until the apply succeeds.
- **`installed`** is stored with the version: `{at, template, calls: {<call>: {definition}},
  skills: {<name>: [{path, sha256, bytes}]}}`. A definition's digest is the SHA-256 of the JSON
  of `{description, inputSchema}` with sorted keys and no insignificant whitespace, in UTF-8.
  A skill's files are kept as blobs under drome's state directory, by digest, at this writing.
- **The comparison** keeps, in memory, when each installed endpoint Tool version was last
  compared; after a restart the next call compares. `changed` is durable, stored with the
  version, `{at, calls: [<name>]}`. The failed attempt is recorded as any `policy` failure, its
  reason `tool-changed`.

### A server drome keeps (area 11.4)

- **A supervisor in drome's service**, beside the one that keeps its agora (area 10.10), holds
  one unit for each version in use of each kept Tool. It writes every call's request to the
  unit's standard input and matches answers by their JSON-RPC id, so calls of several attempts
  are in flight at once; a task's `tasks/get` and `tasks/cancel` go the same way.
- **Its resources** are entered in the ledger that counts a unit's (area 7.3) when the unit
  starts and left when it stops, so `hosts` shows them and a node that needs them waits.
- **`kept`** is `{state, since, starts}`; `starts` and the times of the last five ends are
  durable, so the count and the 10 minutes survive a restart of drome. A kept server that does
  not start when drome starts is counted as an end; drome's own start does not wait for it
  beyond the Tool's `timeoutSeconds`, and is never refused for it.
- **`/state`** is one directory for the Tool, under drome's state directory, at this writing
  `tools/<project>/<name>/state`, mounted in each of its units.
- **`server-not-started`** is decided by `server/discover` on the unit's stream, within the
  Tool's `timeoutSeconds`; a kept server whose resources are not free within that time is not
  started either. FS-780's wait is not asked of a kept Tool, since a call of it waits for no
  unit; a `maxWaitSeconds` it declares is not used.
- **Units that belong to no job**, a kept server's and the one start of an installation (FS-896),
  carry the containerd labels `org.drome.unit` (`kept` or `install`), `org.drome.tool`
  (`<project>/<name>`) and, for a kept server, `org.drome.tool.version`; a direct call's unit of
  a started Tool carries `org.drome.unit` `call` and `org.drome.tool`, and `org.drome.call`, the
  direct call's id.

### `calls` and `call` (area 11.5)

- **`GET /v0/calls`** answers `{calls: [...]}`: without `made`, each entry `{call, tool,
  version, class, riskClass, outside, description, parameters}`, `call` being the reference
  `<tool>.<call>`; with `made`, each entry `{id, caller, call, tool, version, at, ended,
  outcome}`, `caller` the principal's name as a project's members give it.
- **Routes**, at this writing: `GET /v0/calls?project=&made=`; `POST /v0/call` taking `{call,
  arguments, project}` and answering `{id, tool, version, outcome, result: {text,
  structuredContent, isError}, labels}`; `GET /v0/calls/<id>`; `DELETE /v0/calls/<id>`. The
  MCP server gains the tools `calls`, `call` and `install`, each with its `outputSchema`.
- **A direct call's record** is a row of its own, at this writing `direct_calls (id, project,
  caller, tool, version, call, at, ended, outcome)`, and in no job's log. It holds no argument
  and no result. A long direct call's result is held in memory until it is read by its id, or
  for 10 minutes after it ended, and is not kept across a restart: a read after that answers
  the outcome alone (FS-931).
- **The checks before a direct call** are those of admission for one pair and one caller: the
  caller is a member of the project, its entry names the pair, the Tool is approved where it is
  outside, and is not `changed`. No attempt, lease, budget or label placement is involved.
- **The call is made by the proxy** that makes a node's calls, with the credential, the
  idempotency key, the artifact delivery and fetch of area 10.4, and the task handling of area
  10.2; for a started Tool, by the code that starts a unit for a node's call.
- **An artifact fetched for a direct call** is stored as an artifact of the project, with the
  labels of FS-927, and is kept until the project's erasure (area 6.5), at this writing.
- **drome's task** for a long direct call has the direct call's `id` as its `taskId`.

### An installed tool's skill (area 11.6)

- **One listing.** The code that answers drome's client skills answers installed skills from
  the blobs an installation kept, and merges the two; an installed skill's entry gains `tool`,
  `{name, version}`. `skills`, `resources/list` and `resources/read` take the caller's projects
  into account; `drome skill get` does too.
- **A name is checked at installation** against drome's own skills and against the installed
  skills of every project, before the apply.
- **A skill drome does not serve**, one never installed, of a deleted Tool or of another
  project's, is answered by `resources/read` with MCP's error `-32002`, resource not found.

### What is not in this section

- A picture as a model's input, and an artifact a direct call made as a job's input: OPEN.md,
  OQ-80.
- academia's move, with its template, `drome-train-model` leaving drome's binary and a Check
  run as a call of a Tool: the batch after this one (OPEN.md, OQ-79, choices 1 and 4a).

## As built in batch plugins

Tests PR #346 (merged as e145df4), the test fixes PR #347 (9e0984a) and build PR #348 (merged as
f330678 on 2026-11-27) for areas 11.1 to 11.6, FS-870 to FS-941, on `specs-11-v2`. Main's run
1885 on f330678 is green: 1,586 scenarios; the PR's first run, on fcc371c, lost BS-54 alone to
the harness's quiet wait under load (issue #349). The code is in `server_tools.rs` (11.1),
`brings.rs` (11.2), `install.rs` (11.3), `kept.rs` (11.4), `direct.rs` (11.5) and
`installed_skills.rs` (11.6). Where the requirements left it to the code:

- **A grant resolves to pairs**, a Tool's version and one of its calls; a pair is the server's
  spec with its call's fields laid over it, so what read "a tool" reads a pair. Each call's
  definition is read in one `tools/list` at the apply and kept on the call; `GET
  /v0/objects/Tool/<name>` answers it as `calls.<call>.definition`.
- **Calls are kept by name**, not in the manifest's order: drome's JSON maps are sorted, and the
  manifest's order would change every canonical digest.
- **A database of an earlier drome.** A server Tool version with no `calls` is read as listing
  one call named as the Tool, the fields that are a call's moved to it (`server_tools::listed`);
  it is not rewritten, and a job admitted with one keeps running. Its call is offered as
  `<tool>_<tool>`, and a started Tool's state from before is not found again, since the state's
  key now names the call.
- **Call rows** are kept under the offered name, so that the loop detector and the crash points'
  counts see one pair as one tool; the records keep `{name, version, call}`. A compensation that
  names a Tool of one call by its name alone is recorded by that name, as before.
- **`installed`** is in the version's spec, beside `definition`; its digests are SHA-256 in hex
  with no `sha256:` prefix. `changed` is durable (table `tool_changed`), and an endpoint Tool is
  compared on drome's durable clock. A refusal of `install` carries the code of the apply's
  first reason as `error`, and every reason.
- **Kept servers** are durable (table `kept_server`). What earlier runs left is listed before the
  kept servers start, so their units are not removed as leftovers.
- **A kept Tool's `/state`** is a host directory, `tools/<project>/<name>/state` under drome's
  state directory, bind-mounted in each of its units. **Known gaps:** it is not bounded by
  `stateMiB` (FS-916, "of that size"), and it is mode 0777 rather than owned by the unit's
  user. drome does not run as root: a quota needs root or a project-quota filesystem, an image
  mounted there as in area 10.3 would hide the file the tests read, and drome cannot give a
  directory to another uid. For a fixes batch.
- **Direct calls** are kept in table `direct_call`; a long call's answer is held in memory for
  10 minutes after it ends. An artifact a direct call made is the project's, its record's job
  `direct-call/<project>/<id>`, its labels the Tool's `source` over the strictest of the
  project's policy, with `outside-provenance` for an outside Tool. A started Tool's direct call
  runs in a unit of its own labelled `org.drome.unit=call`.
- **An installed skill** is served to the members of its Tool's project and to the owner.
- **Skills.** drome-create-job's `tools-and-datasets.md` and drome-train-model's `SKILL.md` give
  their Tool examples in the calls form; `code/python/drome/manifests.py` is generated again
  from the schema.

## As built in batch fixes-18

Tests PR #351 and build PR #352 (merged as 6426025 on 2026-11-27) for FS-942 to FS-944 in
area 1.2 and FS-945 and FS-946 in area 1.8, on `specs-fixes-18-v2`. v2 amends v1 only in
BS-933's unreserved row, which the tester found unregistrable: it registered an acting tool of
no risk class, which FS-353 refuses; it now registers one of risk class `probe`, which no one
reserves, and FS-942 says "a risk class that no one reserves". The build's run 1895, on
drome-ci-2, is green: 1,595 scenarios; so is main's run 1898 on the merge. No crate was added; academia is unchanged. Where the
requirements left it to the code:

- **Which acts are held (FS-942).** `questions::reserved_risk(tool, policy)` decides whether a
  tool's risk class is reserved for a person: one of the base policy's three, or one the
  policy's `reservedForPerson` or base rules list. Question routing and the gateway's
  `needs_approval` both read it, so an act held under a node with no `approval` is the act
  whose question goes to a person only. Such a question's `why` names the tool and its risk
  class, "reserved for a person". A session's direct call does not pass through it.
- **A pre-approval by count alone (FS-943, FS-944).** With no `targets` on the approval, every
  call to a listed tool is on target, and the count alone bounds it, per attempt as before.
  Admission refuses such a pre-approval for a listed tool that names a `targetArg`, the reason
  at `/spec/nodes/<i>/approval/tools/<j>` naming the tool and its targetArg; with `targets`, a
  listed tool with none is refused as before (FS-40).
- **The field of a response limit (FS-945, FS-946).** `context::response_limit(model)` reads
  the Model's `responseLimit`, `max_tokens` when it names none; a step request carries
  `maxTokens` under that field alone, its size counted as before. On `claude-code:` the field
  is refused by SCHEMA.yaml's rule itself, which drome embeds: no code checks it.
  `code/python/drome/manifests.py` is generated again from the schema.
- **The harness (#349).** `World.settle()` keeps waiting while a node's attempt has handed
  over its output and not ended, and fewer check records are on that output than its contract
  declares and none has failed. BS-54 passes in the whole suite.
- **On homelab**, drome runs 6426025 (backup `~/drome-uc/backup-before-6426025`), and the
  Model `gpt54-nano-openai` is at version 2 with `responseLimit: max_completion_tokens`,
  approved by the owner on 2026-11-27: job j959cf4a4dd0a, `maxTokens: 300` on gpt-5.4-nano,
  was discharged.

## As built in batch check-call

Tests PR #353 (merged as 7380dc9), the test fixes PR #355 (2c60db1) and build PR #354 (merged
as 9129461 on 2026-11-29) for areas 12.1 and 12.2, FS-947 to FS-953, on `specs-12-v1`. The
fixes PR gave BS-945's probe for no cancel a margin of the test clock larger than its watch
(drome's clock is real time plus every move), and let the wait for a comparison end on a
registration closed `refused`, so BS-940 no longer waits out 180 s. The build's run 1915, on
drome-ci-2, is green: 1,621 scenarios; so is main's run 1918 on the merge. FS-947's Verify
was corrected at the close to name judge-tool's four calls and BS-938's `judge-tool.missing`.
No crate was added; academia is unchanged. The code is in `judging.rs` (12.1) and `appends.rs`
(12.2). Where the requirements left it to the code:

- **Where a Check's call is made.** `checker::run_check_of` hands a Check that declares `call`
  to `judging.rs`, so a node's contract, a named output's Checks, a fuse's, the job's
  acceptance contract and a comparison all judge by the call with no change of their own.
- **The call is made as a direct call is** (`direct::run`, now shared): the Tool's credential,
  the installed Tool compared before the call, artifacts delivered first, a task followed to
  its end, a started Tool in a unit of the Tool's own, a kept Tool on its kept server. It is no
  call of the attempt: the job's log holds no intent or settlement for it, and the `check`
  records are its trace there.
- **The project's log (FS-951)** is the table of direct calls, which gains the Check
  (`<check>@<version>`) and the job (columns `direct_call.check_name`, `job`). `calls(made=True)`
  lists a judging call with `check` and `job`, its `caller` `drome`, `at`, `ended` and
  `outcome`; a direct call's entry is unchanged. A call refused by placement is not made and
  not listed. This is the reading the owner confirmed to the tester on 2026-11-28.
- **`ranIn` of a `check` record** is the judging call's id, `jc-…`, or the judge program's
  unit where there is one. A result per case names `judgedBy: {"tool":
  "<tool>@<version>.<call>"}`.
- **The Tool's version** is the one current when the Check judges, unless `call.tool` names
  one: the Check is pinned at admission, its Tool resolved at the call, and the call's entry
  records the version called.
- **The gates.** At admission: `tool-not-granted` beside the declarer's other grants
  (`projects::declare_into`), `tool-not-approved` in `admit_job_on`, for every Check the job
  names: a node's contract and named outputs, a fuse's Checks, the acceptance contract, and
  the adoption cases of what a node registers. At the call: an outside Tool still approved and
  an installed one not `changed`, then placement on the labels of the attempt and its output
  joined with the cases'.
- **The cases artifact** is stored labelled as the cases are. An item that is JSON goes as that
  value under `item`, any other as its text; a case that is not text is the Check's `error`.
- **What the call answers** is read strictly: a verdict for a Check with no cases, `results`
  for cases with no judge, `answers` (a list or an artifact of lines) with a judge; anything
  else, the right shape for another kind of Check included, is `not-a-verdict`. A result that
  is none of pass, fail and undecided is `undecided`, as a program's is (FS-710).
- **A judge Model's request** reads the answer as an artifact stored with the Tool's labels,
  recorded as read `judged-answer`: like a case, it labels the request and never what the
  judged attempt publishes. The request's stored arguments carry the Tool's labels, the
  reading the owner confirmed to the tester on 2026-11-28. A judge request counts its case and
  answer each time, read before or not.
- **A judge program** runs through the Check's own unit path (`checker::in_unit`):
  `/run/drome/answers.jsonl` read-only in its folder, the cases served to `drome-input`,
  `results.jsonl` read under FS-710, the Check's `resources` taken for it. It is not given the
  judged output.
- **The limit (FS-952)** runs on the durable clock from the call; past it the task is
  cancelled and the entry's outcome is `cancelled`. The Tool's own `maxRunSeconds` bounds it as
  it bounds a direct call.
- **An append node (FS-953)** is run by drome as a fuse is, with no unit and no claim: its
  inputs read as any read, one `drome_append` intent and settlement under the call
  `<attempt>-c1`, its output the append's `{"dataset", "version", "items"}`, published through
  the checker. It is asked first, as an append is, under an approval mode or after untrusted
  content. An attempt that follows another of the node finds the append that one made with the
  same items, by its own call or once allowed, and appends nothing twice; one started on a
  denial ends `policy`.
- **`check-runs-or-call`, `resources-are-the-judge's` and `append-node-shape`** are given beside
  the schema's own reasons, which refuse the same shapes without naming the rule.
- **The futures of the judging call are boxed:** without it the release build overflowed
  rustc's query depth in `serve_with`.
- `code/python/drome/manifests.py` is generated again from the schema (the Check's `call`, a
  judge's `program`).

## As built in batch fixes-19

Two parts, both found by academia's move to its own repository (OQ-79). The first is FS-954 and
BS-947, area 10.7, on `specs-fixes-19-v1`: tests PR #356 (merged as 5183f7e) and build PR #357
(06903cc, 2026-11-30). The second is FS-955, FS-956, BS-948 and BS-949, area 10.1, on
`specs-fixes-19-v2`: tests PR #358 (f8db587) and build PR #359 (197f0f5, 2026-11-30). Main's run
1930 on the first build's merge is green, 1,624 of 1,624 rows; so is run 1942 on the second's,
on drome-ci, 1,638 of 1,638 (949 scenarios). BS-634 (area 1.15) hung once, in the first build's
suite: its cause is not known. It passed ten runs of ten after that, and passed in the second
build's suite and in runs 1937 and 1942. No crate was added; academia is unchanged. The code is
in `containerd.rs` and `tool_check.rs` (10.7), and `mcp.rs` (10.1). Where the requirements left
it to the code:

- **A client of containerd has a namespace,** `drome` unless `in_namespace` gives another, and
  only `drome tool check --namespace` gives one. A name no request header can carry is refused.
  Both starts of the checked server share one client and one instance label, with or without
  the option.
- **With `--namespace`, one lease is held over both starts** (`leaving_nothing`), and it keeps
  the layers the check unpacks. Each of the image's layers is added to it before the check looks
  whether the layer is there, so another check that ends meanwhile takes none of them away. The
  image's config is not given the label `containerd.io/gc.ref.snapshot.<snapshotter>` that
  drome's own unpack gives it. Without the option both are as they were: no lease over the
  check, and the config labelled.
- **The image is looked for before the lease is made:** a lease would make a namespace that does
  not exist, so a mistyped one is not made.
- **The lease is deleted at the check's end, whatever came of it,** once its servers are gone,
  and the deletion waits for containerd's collection. Only containerd's collection removes
  layers, so one that something else refers to stays. A lease that cannot be deleted is said on
  standard error, and expires within an hour; an error in removing a unit is not reported, as
  before.
- **A check that is killed removes nothing.** Its lease expires an hour after it was made, and a
  later collection then takes the layers nothing else keeps. containerd does not collect a
  container: one the check left, and the layers under it, stay until someone removes it. A unit
  test shows this with a client dropped, a 10 s lease and a container with no task; no test
  kills a check's process.
- **The headers of every modern request over HTTP are made in one function,** `modern_headers`,
  from the params its body holds, and no caller gives a name. Until this batch a node's call
  gave the Tool's name, and a direct call, its task's requests, a Check's judging call and
  `resources/read` gave none. Legacy requests carry no `Mcp-Name`, and stdio has no headers.
- **A field that is missing, or is no string,** sends no `Mcp-Name`. An empty string is sent as
  it is.
- **The form FS-956 encodes** is a value that starts with `=?base64?` and whose rest ends with
  `?=`: `=?base64?=` alone is not of it and is sent as it is, while `=?base64??=` is encoded.
- **In the tests,** the test tool server checks `Mcp-Name` on these four methods in every
  scenario, and refuses base64 that is not canonical, as `mcp` 2.3.0 does. So 37 scenarios of
  closed areas failed beside the two new ones until the build. `DROME_TEST_KEEP_REQUESTS` keeps
  the requests a scenario's test tool servers received, beside drome's log. CI does not set it:
  those files can hold `Authorization` values. BS-947's third example uses a step from area
  10.8's `test/steps/academia_tools.py`.

## As built in batch ci-time

Issue #360: no requirement or scenario, and no tests PR (code/PLAN.md, "Batch ci-time"). Build PR
#363 (merged as 50416eb, 2026-12-01). Run 1944 on its head and main's run 1947 on the merge, both
on drome-ci, passed all 1,638 rows. drome's own code and its release build are unchanged, and no
crate was added. The code is in `code/Cargo.toml` and the unit tests of `db.rs`:

- **What slowed a debug start was the first check of SCHEMA.yaml** against JSON Schema's
  meta-schema in a process (1.186 s of 1.369 s between the agora's line and the state line, in a
  timed copy of main), not the host's certificates. `jsonschema`, `referencing` and
  `regex-automata` are built at `opt-level = 3` in dev builds. They keep the dev profile's
  overflow checks and debug assertions. Between the two lines, the median over a suite's 2,051
  starts went from 1.548 s (run 1942) to 0.413 s (run 1944); a build from nothing took 8 to 9 s
  more.
- **The four long property tests of `db.rs` keep their databases in `/dev/shm`**, where there is
  one, else in the temporary folder: their time went on SQLite's syncs. Each still opens its
  database as drome does, with `synchronous=FULL`, and runs its 256 cases. None tests a loss of
  power. CI's library tests went from 227.8 s (run 1942) to 62.7 and 56.2 s (runs 1944 and 1947).
- **A stop still waits half a second after its agora has ended** (finding 6). Without that wait,
  25 of 80 stops with an attempt running left the attempt's folders, their token files among them.
  With it, 3 of 80 did: a fault that was there before, whose cause is not known (issue #362).
- **No saving is claimed for the whole suite**, whose times vary with the machine: 4,219 and
  4,344 s in runs 1944 and 1947, and 4,499 and 4,634 s in the test session's two suites of main
  the same day, 135 s apart.

## As built in batch academia-pin

OQ-79's last batch: area 12.3, FS-957 to FS-960, BS-950 to BS-954; TOOLS.md T-18; 70
requirements and 79 scenarios withdrawn as academia's own behaviour, and nine rewritten to drome's
part (`specs-academia-pin-v1`, then v2). Tests PRs #366 and #367, build PR #368, merged as
dc70722 on 2026-12-03. Main's run 1970 passed all 1,518 scenarios. drome's API is unchanged; what
changed is where academia comes from:

- **`tools/academia.pin`** names academia's release, 0.10.0, in the seven lines academia's
  release writes. It is drome's only statement of which academia it uses. academia's release
  workflow moves it by a pull request from `academia/<version>`, as `drome-coder`, changing the pin
  alone. `check_lock.py` lets exactly that change through, and nothing else of `drome-coder`'s
  under `tools/`.
- **The suite takes academia from the pin**, in `test/support/academia_pin.py`, standard library
  only:
  - It looks in namespace `drome` for the pin's image at its digest. Where it is missing, the
    suite downloads `archive`, checks its SHA-256, imports it with `ctr images import --no-unpack`,
    and checks the image's digest.
  - `test/run_parallel.py` does this before any worker starts, and a mismatch ends the run with
    status 2.
  - `DROME_ACADEMIA_IMAGE` still overrides. No CUDA image is taken (choice N).
- **drome holds no academia.**
  - `code/academia` is deleted.
  - `code/vm/build.py` builds drome-vm with its own copy of what it borrowed from academia's
    build (the Containerfile reader, the base, each RUN, the kept layer, COPY, zstd, the OCI
    archive, the import), with the same cache key, so a kept layer is reused.
  - BS-954 checks that nothing under `code/`, `test/` (but its examples, use cases and feature
    files) or `tools/` reads academia's code.
- **`drome-train-model` is academia's.**
  - drome's binary serves three client skills, and its MCP instructions name only those.
  - Installing academia (`drome install --image <the pin's image> -- academia serve`) brings the
    skill as any installed tool's (FS-936). `drome-add-model` and `drome-create-job` still point to
    it by name, which is true once academia is installed.
- **The withdrawn requirements keep their numbers**, each a one-line body naming where academia's
  specs restate it. `check_specs` and `regen_traces` know the mark, and BEHAVIOUR-SPECS lists the
  withdrawn scenarios. Areas 7.5, 7.14 and 7.15 left `test/GATE`, having no requirement left.

The closing run, on homelab (`test/examples/21-academia-pin`, 2026-12-03):
- drome there, rebuilt at dc70722, took academia 0.10.0 from the pin by the suite's own script and
  installed it as the Tool `academia`.
- A job trained the tiny model through `academia.train` on the Arc, with `device: xpu:0`, `made:
  train`, and the base's and both examples' digests in `academia.json`.
- `drome tool check` on the pinned image wrote no `fail`, both with and without a `validate` call.

Two findings came out of that run:
- **drome does not take an image by `name@sha256:…`.** The install by the pin's `image` value was
  refused, and the install by its name was not. The suite passes the name too. The digest is the
  pin's because the take checked it, but a later image of that name would not be checked. This is
  for the owner.
- **homelab does not trust Gitea's certificate.** The take there ran with `SSL_CERT_FILE`
  naming it.

**Since 2026-12-22 the pin names a public registry**, academia having been published. Its five lines
are `version`, `image`, `registry`, `cuda_image` and `cuda_registry`: the archives' addresses and
sums are gone, as the image's digest covers every byte (FS-957, FS-958). The suite fetches
`registry` with `ctr content fetch`, with no account and nothing unpacked, checks the digest, and
gives the image `image`'s reference. No machine needs Gitea or its certificate for it. The
scenarios take `small-image` from a registry of their own on 127.0.0.1 (support/pins.py).

## The trust boundary and the session's surface, for batch fixes-20

What batch fixes-20 needs, specified before its test session (issues #361, #372 to #377, #379 and
#380; 2026-12-07). **Meets** FS-961 to FS-976.

### The three layers of a job's policy

- **The names.** The **owner's policy** is the Policy `owner` of `shared` (FS-961). The
  **project's policy** is the Policy its `Project` names as `policy`. The **job's policy** is
  the one the job names as `spec.policy`, or the Policy `default` (FS-426), or the base policy.
  Sections written before this one call the job's policy "the owner's policy" or "the owner
  layer", from the time a job's Policy was the only layer there was.
- **`drome serve --owner-policy` is gone.** A start that gives it is a usage error, as any
  unknown option is. A drome that was started with it reads the Policy `owner` of `shared`
  after its upgrade, and has an empty owner's policy until the owner applies one: the release's
  notes say so.
- **Placement is the intersection** (FS-963). For a confidentiality and a kind, `models` or
  `tools`, each layer that has an entry for the confidentiality with that list binds, and a
  name is placed when every binding layer lists it. A layer with no entry for the
  confidentiality, or an entry without that list, does not bind. Admission's check
  (FS-163), the model drome chooses or blocks on (FS-311, FS-312) and the three fences read
  the same function, given the three layers at the versions the attempt started under.
- **A refusal names its layer.** At admission, `<node>: <what> reads <level> content from
  <source>, and the policy <name>@<version> does not place <level> content on the <model or
  tool> <name>`, as today, with the policy being the first layer, in the order owner, project,
  job, that does not list it. At a fence, the `refused` record's reason names that policy the
  same way.
- **`tighten_reasons` compares `placement`** (FS-962): for each confidentiality both policies
  have an entry for, and each of `models` and `tools` both list, a name the project lists and
  the owner does not gives `policy.placement: <name> relaxes the owner's <list> (FS-300)`.
- **What the records hold** (FS-964). The `admitted` record's `policies` becomes `{"owner":
  "owner@<version>" | null, "project": "<name>@<version>" | null, "job": "<name>@<version>" |
  "base@1"}`, and `policy` stays the job's. `attempt-started`'s `identity` and an `intent`'s
  `identity` keep `policyVersion`, the job's, and `projectPolicyVersion`, and gain
  **`ownerPolicyVersion`**, `owner@<version>` or null. A record written before this batch has
  no `job` in `policies` and holds the job's policy under `owner`: a reader tells the two forms
  apart by `job`. A job admitted before the upgrade runs on under the layers of FS-963, read
  when its next attempt starts.

### A Dataset's project

- **A job's `dataset` input and its `appendsTo`** resolve as everything else a job names does:
  in the job's project, then in `shared` (FS-965). The refusal for a name neither holds is the
  one a name no project holds is given today, word for word, so that it does not show what
  another project holds.
- **Not changed here:** how the session's surfaces find a Dataset they name with no project
  (`view`, `dataset_import`, `delete`), which prefers `default`, then `shared`, then the first
  project that holds the name; membership (FS-299) bounds what the caller may do there.

### The session's surface

- **`ttlMs` and `cacheScope`** (FS-967, FS-969) are added to the modern results of
  `server/discover`, `tools/list`, `resources/list` and `resources/read`, as `0` and
  `"private"`, in `drome mcp` and in `agora serve`. A task's own `ttlMs` (null, FS-795) is
  another field of another object.
- **`view`'s `outputSchema`** (FS-968) admits `state` as an object, under `all`, and as a
  string, in a part and in a schedule. The build chooses how the schema says it; the test
  validates every form.
- **`view` held** (FS-970): on the legacy path and on a modern call that declares no tasks,
  `wait: true` with a job and `show` `status` waits on the same change a task of FS-796 waits
  on, for at most 30 seconds. `wait` with anything else is refused as before (area 5.11, `bad-follow`).
- **`skills` with `uri`** (FS-971) answers `{"uri", "sha256", "size", "text"}`, or `"base64"`
  in place of `"text"` for bytes that are not UTF-8. Its `outputSchema` admits the listing and
  the file. An unknown URI is a tool error naming the URI.

## As built in batch fixes-20

Ten issues found before release 0.2.0: #361, #372 to #377, #379 and #380. FS-961 to FS-976 and
BS-955 to BS-974, with FS-318, FS-798, BS-234 and BS-780 amended, on `specs-fixes-20-v1`
(2026-12-07); FS-501 and BS-453 amended on `specs-fixes-20-v2` (2026-12-08, the owner: "Allow
the ssh line"), since FS-976's line through `ssh` contradicted them. Tests PRs #381 (merged as
8f9ae39), #382 (3284426), #384 (860f131) and #385 (62f44f2); build PR #383 (5b32cd2,
2026-12-08). The run on the build's head (22ff6a4), 2010, is green on drome-ci-2: 1,560 of
1,560 scenarios. Main's run 2012 on the merge, the same tree, lost one row at its first
attempt, below, and is green at its second, 1,560 of 1,560. No crate was added. The design is the section
above, "The trust boundary and the session's surface, for batch fixes-20". Where the
requirements left it to the code:

- **A Dataset's items are stored under a key** (`db.dataset_key`): the Dataset's name, in the
  project that declared a Dataset of that name first, and `<project>/<name>` in any other. So
  what was stored before this batch keeps its key and nothing is migrated. Reads, imports,
  appends, deletion and lineage all go through that one function.
- **The owner's layer is read at each attempt's start,** and a version the owner applies is in
  force for the next attempt of a job that follows it. A job admitted before `shared` held a
  Policy `owner`, or before this batch, is held to it from its next attempt.
- **A layer binds only where it lists.** Placement is the intersection, level by level, of the
  layers that have an entry for the level and a list of the kind (`models` or `tools`). A layer
  with no entry for a level, or an entry without that list, does not bind it.
- **A refusal's wording:** each reason holds `the policy <name>@<version> does not place <level>
  content on the model|tool <name>`. At admission the node's path and the Dataset it reads come
  before it. In a fence's `refused` record, whose `reason` field now holds it, what the attempt
  has read comes after it. A project's policy that places what the owner's does not is refused
  with `policy.placement: <name> relaxes the owner's <kind> for <level> content, <listed>`.
- **A held `view`** reads the job's status every 200 ms, for 30 seconds at most, and is answered
  with the status snapshot when `counts` or `outcome` change. It holds `drome mcp` for that
  long: the process answers one request at a time over stdio. A modern call that declares tasks
  is given FS-796's task as before.
- **`view`'s `outputSchema`** admits `state` as an object or a string, and `outcome` as a
  string, null or an object, since a part, a schedule and a report each use those names
  (FS-968). `skills`' adds the file's fields beside the listing.
- **`drome serve` names any option it does not take,** `--owner-policy` among them, and exits 2
  with the usage. Before, it printed the usage alone.
- **In the tests,** three steps were corrected after the build showed them wrong, none with a
  change to drome: BS-968's first step asked a status snapshot for a node's state, which it
  never holds (#382); a step of area 5.2 read the job's own policy under `policies.owner`
  (#384); BS-453 failed on `ssh` anywhere in the skill (#385, with the specs' amendment).

Not built, and said so in FS-963: whether a layer's width, resources, isolation or reserved
classes bind a job that names a looser Policy. Not changed: a Check's `cases` Dataset is still
found by its name alone (`cases.rs`), as the session's surfaces find one, and not in the
Check's project; FS-965 speaks of a job's Dataset only. BS-402 (area 9.2) failed once, in
#381's run, a 5 s wait that took 7.28 s (OQ-17). BS-633's second example (area 1.15) failed
once, in the first attempt of main's run 2012 on drome-ci-2: the VM did not boot within 600 s,
on the tree that had passed forty minutes before and passed again at the run's second attempt.
That machine is shared, and tends to fail rows that depend on timing (OQ-17).

## Stops, removals and what a run leaves, for batch fixes-21

Issues #362 and #364 (found by batch `ci-time`, 2026-12-01), specified on 2026-12-08 as FS-977 to
FS-980 in area 1.4, beside FS-449. Neither issue's cause is established, so the build starts by
reproducing both with each removal logged (the driver and the logs are in
`C:\Projects\drome-evidence\2026-12-01-ci-time-coder\`), and says in its pull request what it found.

- **A clean stop** (FS-977) ends with no folder of an attempt. How is the build's choice: the stop
  waits for the clean-ups in progress within the limit it already has for removals (30 seconds),
  or removes the folders itself once the units are gone. Either way a clean-up must be able to
  run while the stop goes on: the agora's stop sleeps and joins a thread inside an async task
  today, and must not hold the runtime's thread while it does.
- **A start** (FS-978) removes the folders after it has removed the units earlier runs left, and
  before the plan runs, as it already removes `tool-units/`. An attempt's id is never used again,
  so every folder there at that moment is an earlier run's. The start's log line counts them.
- **One removal per unit** (FS-979): `remove_unit` is the one place a unit is removed, for an
  attempt's clean-up, the clean stop, a started Tool's unit and the start's reclaim alike, and the
  guard is there, per unit id. The second caller gets the first's result.
- **A deletion that fails** (FS-980): `Containerd::remove` asks for the task after such an error
  (`tasks().get`), and "not found" there means gone. The three tries and the second between them
  are fixed, not options. A unit given up stays in the register, so a clean stop tries it again
  and the next start's reclaim finds it by its instance's label (OQ-20).
- **Not specified:** the shim that ran on for hours with no task or container (issue #364, BS-110's
  unit). What left it is not known, and nothing here is shown to prevent it. If the reproduction
  finds its cause, that is a finding for the owner, not something to build unasked.
- **Batch `ci-time`'s finding 6**, a stop half a second sooner, was reverted because of #362. It
  may be tried again once FS-977 holds, as a separate decision.

Issue #365 needs no requirement: it is the tests' and the workflow's. A scenario removes the
images it made under a tag of its own when it ends, and the workflow's last step also removes
what is left of them when no drome is running.

## As built in batch fixes-21

Three issues found by batch `ci-time`: #362, #364 and #365. FS-977 to FS-980 and BS-975 to
BS-978, in area 1.4, on `specs-fixes-21-v1` (2026-12-08). Tests PR #386 (merged as f9ea1ae),
build PR #387 (1fc3136, 2026-12-08), and the workflow's step for #365 (c56b9f4). The run on the
build's head (7f004e3), 2017, and main's run 2020 on the merge are green on drome-ci-2: 1,566
of 1,566 scenarios each. No crate was added. The design is the section above. What the
reproduction found, and where the requirements left it to the code:

- **One unit was removed by two callers, often at the same moment** (#364). With each deletion
  logged and no fix, 115 of 210 units of the scenarios the issue names had their task's deletion
  asked more than once. The callers were the waiter on a unit's task, which removes the unit when
  its task ends; the attempt's clean-up, which removed it again; and the clean stop. No `ttrpc:
  closed` itself came up on drome-ci-2, and containerd's journal was not read there, so that two
  deletions meeting is what closes the shim's connection stays the issue's reading, not shown.
- **The folders were left when the exit cut the clean-up off** (#362): 1 of 130 stops with no
  fix. In it the agent unit's task was deleted twice a millisecond apart, the stop then slept
  and joined the agora's thread on the runtime's thread, and drome exited half a second later
  with the clean-up not run. That the clean-up's task was waiting on that very thread is read
  from tokio's design, not traced.
- **A clean stop removes the folders itself** (FS-977), every entry of `attempts/` and
  `sandboxes/`, once its units are removed and its agora stopped; it does not wait for the
  clean-ups. Its agora is stopped without holding a thread of the runtime. Its last line is now
  `stopped: <n> units removed, <f> folders of attempts`.
- **A start removes the earlier runs' units before its plan runs** (FS-978), no longer in the
  background, and then every folder of an attempt. Their snapshots, leases and orphaned shims
  still go in the background. Its line is now `what earlier runs left is removed: <n> units,
  <f> folders of attempts, …`, and when the units cannot be listed the folders go all the same.
- **The register guards a unit's removal** (FS-979, `register.rs`): a second removal waits for
  the first and is given its result, and a unit this run has removed asks containerd for
  nothing again. An attempt's units are forgotten once its clean-up is done; a Check's, a GPU
  probe's and a started Tool's stay remembered until a unit is made under the same id.
- **A unit given up** (FS-980) gives that result to later removals without asking, so an
  attempt's clean-up adds no fourth deletion; the clean stop alone tries it once more, and the
  next start's reclaim finds it by its instance's label. A task is taken as still there unless
  containerd answers "not found" for it.
- **`drome tool check`** removes its unit without the register, being a process of its own; it
  has FS-980's tries.
- **The tests' images** (#365): a scenario removes the images it made under a tag of its own
  when it ends, and the workflow's last step removes `docker.io/drome-test/mcptool` and
  `program` images when no drome and no other suite is running. The step removed 980 on
  drome-ci-2 at its first run and 22 at its second.

Not found, and nothing built for it: what left the shim of issue #364 running for hours with
no task or container. After every run of the reproduction no shim of drome's namespace was
running. Not decided: batch `ci-time`'s finding 6, a stop half a second sooner, which FS-977
no longer stands in the way of.

## Deleting a Project and moving an object, for batch project-delete

Issue #378, decided by the owner on 2026-12-08 (OPEN.md, the comment under OQ-76) and specified
as FS-981 to FS-986 in area 5.29, with FS-852 and BS-841 amended.

- **Emptying is the owner's, object by object.** A Project's deletion deletes nothing with it.
  Each object is deleted (area 5.29) or moved to `default` (FS-985); each Schedule is cancelled
  and deleted; each job finishes or is cancelled. The refusal lists what is left, so the owner
  reads from it what to do next. The Project's own Policy is the one step out of the ordinary:
  a version of the Project that names no policy is applied first.
- **What is not live:** finished jobs with their logs, results and artifacts, Imports (FS-869,
  never ended), the versions of deleted and moved objects, and the spend recorded per period
  (FS-301). They stay under the deleted Project's name, and only the owner reads them.
- **The name stays taken** because a job belongs to its project by name and its readers are the
  members of the Project of that name. A deleted Project has no members: `projects_of` leaves it
  out, which is what ends `project-required` for a user it left with one project.
- **A move changes whose the object is, and nothing in it.** Its record, versions and labels
  are the same; its spec is not rewritten, so a Model or a Tool that names a Secret names, after
  the move, a Secret of `default`, and a job is refused at admission until one of that name is
  set there. A Dataset's items are stored under a key that holds its project where a Dataset of
  the name was declared in another first (batch fixes-20, `db.dataset_key`); how the items
  follow the Dataset is the build's choice, and no item is copied where its key need only be
  read through the move. What a finished job read keeps naming the project the object was in
  then: lineage is not rewritten.
- **What is keyed by the project it left is read through the move** (issue #391, FS-987): a
  Model version's `registration` is not rewritten, and `object` in `default` finds it by the
  move that brought the Model there. **An approval is for a project, so only the one for the
  project left goes to `default`** (FS-985); those other projects held of an object of `shared`
  end with the move, as with a delete, their `why` being `moved` (FS-988).
- **The marks.** `deleted` is `{"at"}`, as for every kind. `moved` is `{"to", "at"}`, on each
  version in the project the object left. A name left by a move is free there as one left by a
  delete is, the next version following on.
- **Not specified:** a `move` to a project other than `default`; moving a Secret, a Schedule or
  an Import; a deleted Project's name made free; and deleting a Project together with what it
  holds.

## As built in batch project-delete

Issue #378: deleting a Project and moving an object to `default`. FS-981 to FS-986 and BS-979
to BS-985 in area 5.29, FS-852 and BS-841 amended, on `specs-project-delete-v2` (2026-12-08).
Tests PRs #388 (merged as 3109f52) and #389 (814d137), build PR #390 (816892b, 2026-12-08).
Runs on drome-ci-2: 2027 on the build's head (4268a28), 2033 on #389's head and main's run
2035 on #389's merge are green, 1,587 of 1,587 each. Main's run 2030 on the build's merge, the
same tree as run 2027's, failed three closed scenarios by stalls and timeouts, BS-285 (7.2),
BS-717 (7.12) and BS-338 (9.1), while the role sessions were cleaning up on the same machine;
none failed in the two runs after it. No crate was added. The design is the section "Deleting
a Project and moving an object" above. Where the requirements left it to the code:

- **A Project's deletion is a row of `object_deletion`**, as any object's. `projects::declared`
  and `names` leave a deleted Project out, so everything that asks whether a project exists
  takes it as gone: it has no members, no policy and no budget, and `projects_of` no longer
  counts it (FS-984). `names_ever` and `deleted_at` are for the few readers that need it still.
- **The refusal lists what is left** (FS-981): `in-use` with `objects`, `jobs` and `projects`,
  and a reason naming each. The harness's own objects in a project appear in it too.
- **What a deleted Project left is the owner's alone** (FS-982) by one layer of the API over
  `/v0/jobs/<job>`, `/v0/artifacts/<digest>` and `/v0/projects/<name>`: anyone else is refused
  `other-project`. drome had no project guard on a job's reads before; the layer adds one for
  deleted Projects only. `objects`, `views` and `object` let the owner read a deleted Project
  that has no members.
- **Nothing is declared under a deleted Project's name or into it** (FS-983): refused
  `project-deleted` at `declare_into`.
- **A move is a new insert-only table, `object_move`** (FS-985). The object's versions are
  recorded in `default` with the numbers, times and authors they had, and with the deletions
  that took earlier ones; its approvals stand for `default`. Where it was, each version it had
  is marked `moved`, `{"to", "at"}`, and reads as gone to whatever asks whether a version is
  deleted, so admission, the listings and the in-use checks have no second rule.
- **What an object holds follows without being copied.** A Dataset's items stay under the key
  they had, which `default` reads; the name applied again where it was is another Dataset,
  keyed `<project>~<moves>/<name>`. A Conversation's copies, joins and erasures change project
  in place, and its place at drome's own agora keeps the name it had. A kept Tool's servers
  are stopped first and its `/state` directory is renamed.
- **A move's refusals come in this order** (FS-986): `not-the-owner`, `not-movable` or
  `bad-kind`, `built-in`, `not-found`, `already-there`, `in-use`, `name-taken`. The API reads
  the project from the query, and a body is ignored.

Not carried by a move, and asked by no scenario at this batch's first close (issue #391): a
Model's `registration` rows stay under the project it left, so `object` in `default` reads
none; the lineage of an old job whose Dataset was moved and then deleted in `default` does not
show that deletion; and the approvals a `shared` object holds for other projects are not looked
at, an object of `shared` moving as any other. The first and the third were then specified and
built, below; the second stays, and FS-985 says so.

**Round 3, issue #391** (2026-12-09): FS-987 and FS-988 with BS-986 and BS-987, FS-854 amended,
on `specs-project-delete-v3` (ccac79f). Tests PR #392 (merged as eb74cca), build PR #393
(3eca9fe). Runs on drome-ci, where CI moved that day: the build's head (935c624) and main's
run 2043 on its merge are green, 1,589 of 1,589 each. Three files of `code/`, no crate added.

- **A registration is read through the move** (FS-987). `db.registration_of`, finding no record
  under the project asked, looks under the project the move brought the object from, for the
  versions that move carried (`object_move.declared >= version`). The row is not rewritten and
  names the project the version was registered in. A version the name takes afterwards where it
  was is above the move's, so it is never read as the moved Model's; one registered in
  `default` after the move is found first. `object` and the labels lookup both use this one
  function. The receipt needed nothing: it is served by digest.
- **A move out of `shared` ends its approvals in the move's own transaction** (FS-988): each
  becomes an ended approval, `why` `moved`, by the mover, at the time the move's answer carries.
  None goes to `default`. `end_outside_on` is the one helper a withdrawal, a delete and a move
  share. A move from any other project carries that project's approval to `default`, as before.
- **An approval of a `shared` object for `default` itself ends too**, "for whichever project":
  the owner approves the object in `default` afterwards. No scenario asks this case; a unit
  test does.
- **A closed step changed in the tests:** the When of BS-985, "moves ... through the CLI", no
  longer asks that BS-985's Givens ran before it, so that BS-986 and BS-987 use it.

## As built in batch join-skill

A fourth client skill, `drome-join-conversation`, before 0.2.0: area 5.32, FS-989 to FS-995 and
BS-988 to BS-994, with FS-542, FS-595, BS-510 and BS-577 at four skills, on
`specs-join-skill-v2` (2026-12-17). Tests PRs #394 (merged as ef0d77b) and #395 (403a801), build
PR #396 (0e1ee49, 2026-12-18). Runs on drome-ci: 2052 on the build's head (5672206) and main's
run 2055 on its merge are green, 1,615 of 1,615 each. No crate was added. The design is the
section "The skill `drome-join-conversation`, for batch join-skill" below. Where the requirements
left it to the code:

- **The text is a file the binary includes**, `skills/drome-join-conversation/SKILL.md`, the
  fourth entry of `SKILLS`. A unit test of `skills.rs` holds its SHA-256, 58e7d2a7…, and the
  sentences FS-991 to FS-994 name: an edit of the text fails the build's own tests until the
  digest in the specs and in that test change with it.
- **The name is drome's own**, so an installed tool that offers a skill called
  `drome-join-conversation` is refused it, by the rule that already kept the three older names.
- **The instructions name Codex's project folder**, `.agents/skills/<name>/`, beside Claude
  Code's; the person's own folder stays `~/.claude/skills/` alone.
- **Not shown by the suite**: that two assistants stay through a short silence and leave after
  15 minutes of it. The suite reads the words; the owner's run of tutorial 3 with Claude Code and
  Codex on `drome-v0.2.0-rc3` shows the behaviour.

## As built in batch artifact-read

A session reads a picture through drome: area 11.5's FS-996 to FS-999 and BS-995 to BS-998, on
`specs-artifact-read-v1` (2026-12-21), from the first run of the wiki's tutorial 5, where the
photo a person sent through panorama reached the session as text with its bytes replaced, and
was not found by the digest `call` gave. Tests PR #398 (merged as c052886), build PR #399
(9663723, 2026-12-21). Runs on drome-ci: 2073 on the build's head (ecb6302) is green, 1,627 of
1,627; its merge carries `[skip ci]`, its base being `main`'s head, so the batch closes on that
run (the owner: "Yes, skip main's run"). No crate was added, and `test/GATE` already lists 11.5.
Where the requirements left it to the code:

- **One function names the digest of a read**, `canon::read_digest`: the 64 hexadecimal
  characters, alone or after `sha256:`. The API's four routes under `/v0/artifacts/<digest>`
  call it first; the command, the MCP tool and the Python client pass what they were given, so
  they changed in their descriptions alone. `sha512:<hex>`, `SHA256:<hex>` and a prefix written
  twice are no digest.
- **A picture is told before text is**, by its first bytes alone: `ff d8 ff` a JPEG, the PNG
  signature, `GIF87a` or `GIF89a`, and `RIFF` with `WEBP` at byte 8. A GIF or a WebP whose bytes
  happen to be UTF-8 is still answered as an image; a `RIFF` file that is no WebP is not.
- **The 8 MiB are counted after the read.** The MCP tool holds the API's whole answer before it
  measures it, as it did before this batch, so the limit keeps large bytes out of the result and
  not out of the tool's memory. A check of the size before the read is not built.
- **Receipts and labels are untouched**: with `receipt` or `labels` true the tool answers JSON
  as text, as before, and so does a refusal.
- **Not shown by the suite**: that an assistant sees the picture. The suite reads the image
  block, its type and its bytes; the owner's rerun of tutorial 5 shows the assistant looking at
  a photo. The test tool's JPEG and WebP have the files' first bytes and framing and no image
  data.
- **Left as it was**: `drome artifact` ends what it prints with a newline, which BS-995's
  command row allows as area 1.16's reads do; and the table of surfaces in "drome's API" lists
  `artifact` with `digest` and `receipt`, not the `labels` the command and the MCP tool also
  take.

## As built in batch tools-folders

The tools as folders of drome's repository, each with its own suite: area 12.4's FS-1000 to
FS-1005 and BS-999 to BS-1005, with FS-960 and BS-954 rewritten, on `specs-tools-folders-v3`
(2026-12-29; OPEN.md, OQ-84). Tests PR #406 (merged as 13e4e608), build PR #407 (22a1ce90,
2026-12-29). There was no implementing session: drome's code and API did not change, and the
picker, the lock and the workflows are the coordinating session's. Main's run 2364 on the merge
passed every suite: drome's 1,657 of 1,657 in 23 minutes on drome-ci-2, academia's in 37 on
drome-ci, android-phone's in 3, and windows-pc's and jumping-sumo's in about 1 each. The design is
the section "The tools' folders and their suites" below. What the build settled:

- **The copy and the renaming are two commits**, b1783754 and 0741debd, so the first can be
  compared with the four repositories it came from.
- **Each suite has moved its ref.** `refs/ci/passed/<suite>` was at 22a1ce90 for all five after
  run 2364. A push to `main` is measured from there.
- **academia's suite has a runner label of its own**, `academia`, which drome-ci alone carries (the
  owner, 2026-12-29). So it runs beside drome's while Pc is up, and a push of everything takes
  about 40 minutes. The label `linux` is drome-ci-2's while Pc is up and drome-ci's too while it is
  down. drome-ci has to be up for any push's verdict.
- **Why it left drome-ci-2**: there it took 75 to 101 minutes. `academia-complete` starts a thread
  for each processor at an endpoint, and llama.cpp's threads spin while they wait for each other,
  so one other busy program stalls them all. On Pc, 256 tokens took 12.65 s with 10 threads of 10
  processors and 0.33 s with 9. It is a fault of academia's, issue #408, not mended here.
- **`suites` is not yet a required check** on `main`: only the spec checks and the lock are. Until
  the owner sets it, Gitea lets a pull request merge whose suites failed.
- **Not shown yet**: a release made through `release.yaml` (FS-1004's last sentence), which settles
  OQ-84; a tool's own release from its folder; and a run cancelled by hand.
- **BS-717 failed once**, in run 2361 on the build's head, by the test's 5 s window (OPEN.md,
  OQ-17). The owner merged on it, and the merge's run passed it.

## The skill `drome-join-conversation`, for batch join-skill

What batch join-skill needs, specified before its test session (the owner, 2026-12-17: "In drome,
before 0.2.0"). **Meets** area 5.32, FS-989 to FS-995, with FS-542 and FS-595 amended to four
skills, and FS-717 and FS-718 naming the three they hold for. `GET /v0/build` lists `5.32`.

- **In the binary**: `code/crates/drome/skills/drome-join-conversation/SKILL.md`, the text of the
  owner's run with the silence's limit of specs-join-skill-v2, SHA-256 58e7d2a7…, taken as it is; a fourth entry of `SKILLS`, after
  `drome-schedule-job`. drome's surfaces for skills need nothing else (area 5.10's).
- **The MCP server's instructions** name the fourth skill beside the others, "for taking part in a
  Conversation with another assistant or with models", and `.agents/skills/<name>/` for Codex
  beside `.claude/skills/<name>/` for Claude Code (FS-995). The person's own folder stays
  `~/.claude/skills/` alone (FS-972): Codex's was not tried.
- **No new operation, tool or manifest field.** The Conversation the skill creates is as any other, with
  public labels and drome's own agora.

## The tools' folders and their suites, for batch tools-folders

What area 12.4 needs, specified before its test session (OPEN.md, OQ-84). **Meets** FS-960 and
FS-1000 to FS-1005. drome's code and API do not change.

- **`tools/SUITES`** lists `tool academia`, `tool windows-pc`, `tool android-phone` and `tool jumping-sumo`; and
  `none` for `raw/`, `context/`, `intent/`, `test/examples/`, `README.md`, `OPEN.md`, `LICENSE`,
  `NOTICE`, `drome-d.png` and `drome-title.png`. The spec checks run on every push, whatever is
  picked, so OPEN.md is still checked. Beside the tools, `tools/` keeps drome's own scripts
  (`ci/`, `claude/`, `python/`); `tools/README.md` says which is which.
- **The picker**, `tools/python/specs/pick_suites.py`, is standard-library Python over `git
  diff --no-renames --name-only`. It takes the ref and the commit, and prints a suite a line.
- **`linux.yaml`** becomes: `pick`; then a job for each suite, run where it was picked; then
  `suites`, always, the verdict (`pick_suites.py --verdict`). `pick` and `suites` are on the Windows
  runner, which no long job holds. `suites` is what `main` can require: a job that is skipped may
  leave a required check waiting, and this one never is.

| Suite | Runner | Runs | Takes |
|---|---|---|---|
| `drome` | `linux` | as now | 56 to 61 min on drome-ci, about 22 on drome-ci-2 |
| `academia` | `academia`, on drome-ci (the owner, 2026-12-29) | its image, its tests, behave and its gate, as now | about 37 min |
| `android-phone` | `android-phone`, on drome-ci (today panorama's own runner) | its core, behave, its gate and the app, as now | about 2.5 min |
| `windows-pc` | `windows` | `pytest -n 4 tests`, in a venv of its own | about 1 min |
| `jumping-sumo` | `windows` | `pytest -n 4 tests`, in a venv of its own | about 1 min |

- **A tool's job runs in a copy of its folder alone**, made with `git archive`, so that a tool
  that came to need a file outside its folder fails there.
- **What a suite last passed** on `main` is a ref, `refs/ci/passed/<suite>`, which the suite's
  job moves to its commit when it passes there.
- **The tools' spec checks** join drome's in `spec-checks.yaml`, on every push: they take seconds.
- **A release** runs the same jobs from `release.yaml` with every suite picked. They are copied there
  from `linux.yaml` by `regen_release.py`, and the spec checks refuse a difference. academia's and
  android-phone's take `DROME_BIN`, which they have, naming the drome built from the tag. The tools'
  own releases are `release-academia.yaml` and `release-android-phone.yaml`.
- **What stays by hand**: academia's scenarios on a real GPU and on the CUDA image, android-phone's on
  a phone, windows-pc's with a real camera and microphone, and jumping-sumo's with the drone.
- **The names** (OPEN.md, OQ-84): panorama is `android-phone`, cronica `windows-pc` and piloto
  `jumping-sumo`: the folder, the suite, the Tool, its skill and its MCP server. A Python package
  has `_` for `-`, and a setting begins with the name in capitals, as `WINDOWS_PC_TOKEN`. The
  copy is one commit, exact, and the renaming the next, so that the copy can be compared with
  the repositories it came from. The Android app keeps its application id, since Android takes a
  new one for another app; the name it shows changes. Records, run notes, settled questions and
  tags keep the old names. On a drome that serves, each tool is installed under its new name and
  what names the old one is changed before the old one is deleted.
- **Tried on this Gitea** (1.25.4), 2026-12-29, runs 2341 to 2349 on a branch since deleted:
  a job's outputs decide whether others run; `suites`, with `if: always()`, runs when they are
  skipped, passes where none was picked, and fails where a picked one failed or ran out of its
  time, or `pick` failed; a job's own token creates and moves a ref under `refs/ci/`, which
  starts no run; and cronica's 84 tests and piloto's 45 pass under the Windows runner's account,
  with no desktop session, in about a minute each with their venv. A run cancelled by hand was
  not tried.
- **A skipped job still takes a runner**: Gitea gives it to one of its label, which skips it. So
  the verdict waits while that runner is busy, up to an hour behind drome's suite, and does not
  come while it is off. `runs-on` cannot be taken from `pick`'s output to avoid it: Gitea
  settles it before `pick` has run.

## Test seams

FUNCTIONAL-SPECS.md, "What testing section 1 needs", and the scenarios of sections 2 to 6 ask
for these. They are part of the build, not of the tests, because a guarantee that cannot be
observed cannot be shown to hold. The behaviour tests reach them through the Python library.

**Eight of them exist only in a test build.** Decided by the owner, 2026-09-22
([code/PLAN.md](/code/PLAN.md), "The dangerous seams exist only in a test build"), and extended
on 2026-09-23 (AI review): crash points, holds, the clock, runtime profiles, log faults, runner
control, host control and redelivery are powers no one should hold in a drome in use,
so they are compiled only under the Cargo feature `test-seams` and a release build refuses
every one of them (FS-341). The rest ship in every build: rebuilding a recorded request and
querying a unit's state are ordinary operations, and the test tools, models, answerers,
channel, gateway cache and network services are separate programs registered like any other, so they are not in
drome at all.

| Seam | What it does | Needed by |
|---|---|---|
| **Crash points** | drome can be stopped at P1 to P4 of a named call, at each publication step, and during an image's unpack, and restarted **Test build only** | FS-4 to FS-10, FS-87, FS-560 |
| **Holds** | A test can hold an attempt, an attempt before a given step request, a contract check, a fuse or a job's acceptance decision open until it releases it **Test build only** | FS-130, FS-134, FS-135, FS-171, FS-177, FS-262, FS-403 |
| **Unit control** | A running attempt's unit can be killed, and a unit's state queried | FS-46, FS-119 to FS-123 |
| **Removals** | An attempt's clean-up and a unit's removal can each be delayed, the first *n* deletions of a unit's task can be made to fail as containerd's do when the shim's connection closes, before containerd is asked or after it has deleted the task, and each deletion drome asks is logged **Test build only** | FS-977, FS-979, FS-980 |
| **Runtime profiles** | The runtime can be started without one isolation feature, or made to fail a unit's start **Test build only** | FS-52, FS-53, FS-92 |
| **Runners** | Several runners can be started against one job and released together | FS-205 |
| **Runner control** | A runner's lease renewals can be stopped while its unit keeps running **Test build only** | FS-207, FS-352 |
| **Log faults** | A job's log can be made to refuse appends **Test build only** | FS-13 |
| **Host control** | A host can be made unavailable to drome, and returned **Test build only** | FS-24, FS-314 |
| **Host memory** | The host's memory figures are the test's, changed while drome runs, and a unit's process can be killed as the kernel kills one in a host-wide out-of-memory, and a unit's memory read as standing at its limit **Test build only** | FS-729, FS-730, FS-732, FS-738 to FS-741 |
| **Redelivery** | A settled call of drome's own `drome_append` is handled again, as a second delivery with the same call id **Test build only** | FS-324 |
| **Test network services** | A service on the host's loopback, a server on the local network, and a public address, for a unit to try | FS-51 |
| **Test tools** | Tools that record every invocation — arguments, key, credential, and what the log held then — served by an MCP server whose annotations the test sets | FS-1, FS-11, FS-25, FS-58, FS-59 |
| **Test models** | Models that stream scripted responses, can be cut off after *n* chunks, record every request with its tool definitions, carry a price, and can time out, rate-limit, drop the connection, reject a request as too long in OpenAI's or llama.cpp's form, or refuse a request holding no `user` message | FS-18, FS-19, FS-66, FS-75, FS-76, FS-108 |
| **Test gateway cache** | A model server behind the gateway that reports cache hits, and can be saturated | FS-309, FS-310 |
| **Test answerers** | A resolver, a scheduling agent and a person the test drives: allow, deny, err, answer malformed, or never answer | 4.2; FS-34 to FS-39, FS-103 |
| **Test channel** | A notification channel that records every call | FS-222, FS-223 |
| **Outbound capture** | Every connection leaving drome's host is captured | FS-252 |
| **Rebuild** | An operation that rebuilds a recorded model request byte for byte | FS-62 |
| **Clock** | Backoff, leases, deadlines, retention, expiry and schedules run on a clock the tests control, which they can also step back as a host's clock steps **Test build only** | FS-99, FS-119, FS-200, FS-226, FS-265, FS-289 to FS-296, FS-337 to FS-339, FS-562 |

## Technology

Decided by the owner, 2026-09-20 and 2026-09-21. Nothing in the corpus settles any of these;
each is recorded with what else was weighed and what would reopen it.

### drome is written in Rust

- **Why.** drome's value is its invariants, and Rust checks the largest share of them at
  compile time: what may hold the log's writer, what may see a secret, which states a call can
  be in. A durable log and a long-running scheduler are what the language is good at.
- **Also weighed.** Python, which would have reached a running node soonest and matches
  `tools/python`; Go, for its container tooling. Both were set aside for the guarantees.
- **What it costs.** The thinnest ecosystem for models and MCP, so the gateway, the proxy and
  the agent loop are drome's own code. That is already ALTERNATIVE-1's position: drome writes
  its own agent loop.
- **What would reopen it.** Writing the gateway and the proxy proving slower than the whole
  rest of section 1.

### Execution units run on containerd

- **Why.** containerd is the layer that actually creates the namespaces, cgroups and seccomp
  profile that "What `full` isolation is" lists, without a daemon's own model in between. It is
  also where drome would have to be if units ever span hosts, so the step is taken once.
- **Also weighed.** The Docker Engine API, the ordinary choice and quicker to start; rootless
  Podman, unprivileged by default. Both wrap the same runtime that containerd exposes
  directly.
- **What it costs.** More code for a unit's lifecycle, and networking is drome's to build —
  which is where the fence lives, so it is where the care belongs anyway.
- **It settles where drome runs.** Namespaces are Linux's, so drome runs on Linux.

### One SQLite database; the store is files

Decided by the owner, 2026-09-23: **every job log and everything that spans jobs live in one
SQLite database.**

- **Why.** SQLite gives durable appends with no server, and the records every state is derived
  from can be queried rather than scanned. Artifacts are files in a content-addressed tree,
  named by digest, which is what the store is asked for: bytes that a digest resolves to.
- **Why one database and not two.** Writes that touch a job and what spans jobs are ordinary:
  a call settles and its project's spend advances (FS-301), a schedule fires and admits a job
  (FS-289), an export is recorded for both projects (FS-306), an erasure sweeps artifacts
  across jobs and appends its record (FS-313 to FS-317). In one database each is one
  transaction. In two they could not be: SQLite's atomic commit across attached databases
  holds only when the main database is not in WAL mode, and drome wants WAL so that readers —
  status, reports, receipts — never block a runner's append. Two databases would therefore
  need a crash-safe protocol of their own and a reconciliation on recovery, and could be
  restored out of step with each other. One database also means one backup and one point in
  time.
- **What it costs.** One writer at a time for the whole of drome, so every runner's appends
  queue behind one lock; a bad migration or a corruption reaches every job rather than one;
  and current state shares a file with history. Mitigated by WAL and short transactions, by
  `job_id` on every row so a job's log is one indexed range, and by archiving a finished job's
  rows to its JSONL export and pruning them, which keeps the live file small while the history
  stays durable and readable without drome.
- **One writer per job is drome's discipline, not the filesystem's.** It is enforced by the
  claim and the lease, taken in an immediate transaction (FS-205 to FS-208), and tested there.
  Separate files would have made it physically impossible instead; that is what this choice
  gives up.
- **The file format is JSONL**, one record per line, for everything drome writes as files:
  execution-detail logs on the host that ran a call, and any export of a job log. So the log
  can always be read without drome, and a detail log is appended to while a call streams. A
  detail log holds payload, so an erasure reaches it as well as the store (FS-313).
- **Also weighed.** A second database for what spans jobs, rejected for the misalignment above;
  PostgreSQL, ready for several hosts but a server to run for a system with one writer;
  append-only files for the log too, which would have made every query drome's own code.
- **What would reopen it.** Write contention measured with several runners, or several hosts
  writing one job's log.

### The agent loop is a process drome starts in the unit

- **Why.** What executes inside a node stays a replaceable part: an agent node and a program
  node then differ only in which executable the unit starts, and ALTERNATIVE-4 — drome driving
  an existing harness inside the same fence — is reopened by swapping that executable rather
  than by rebuilding the fence.
- **Also weighed.** The loop as a library in drome's own process, simpler to debug, but it
  would put the loop outside the fence it is meant to be inside.
- **What it costs.** A second executable to ship into every unit, and a protocol between it and
  drome.

### drome runs in a VM on the desktop, for now

- **Why.** containerd, namespaces and cgroups all work there, and a unit's egress rules live
  in its own network namespace, so the fence tests still mean what they say: the unit can be
  shown to reach neither the LAN, nor the internet, nor the VM's own host. No machine to set up
  while there is no code. The VM is `drome-ci` on Hyper-V, where CI runs too
  ([code/PLAN.md](/code/PLAN.md), "The Linux runner is a Hyper-V VM on the desktop").
- **Not WSL2, as first decided.** Changed by the owner, 2026-09-24: root in a WSL2 distro can
  mount the Windows drive, and drome's tests hold root there through containerd's socket, so
  the code under test could reach the files that judge it. A VM shares no drive with its host.
- **Also weighed.** A Linux host on the network, which is where drome would really run;
  developing against both, which exercises placement across hosts early.
- **What changes when it moves.** Where units start and where detail logs live. No part of this
  file.

### The unit speaks drome's own protocol; MCP stays outside the fence

- **Why.** What crosses the fence is drome's vocabulary: call ids, the attempt's identity,
  idempotency keys, a refusal with its reason, a budget that stops a call, a call that ends
  its attempt to wait for an approval. As drome's own protocol on a socket these are
  first-class; as MCP they would be squeezed into shapes meant for something else. The
  protocol itself is "The unit protocol". The tool proxy still speaks MCP
  outward, because tools are MCP servers — which is exactly where MCP belongs, outside the
  fence.
- **Also weighed.** MCP inward too, with the proxy presenting granted tools and drome's own as
  one server and the gateway offering an OpenAI-compatible endpoint: standard, easy to double,
  and awkward for approval waits.
- **What it costs.** A protocol to specify and version, between drome and the loop it ships.

### An agent's unit holds the loop and nothing else

- **Why.** A model can reach only for what its unit holds, so the unit holds one executable:
  the loop, a static binary on a distroless base. Everything else it may use is a granted tool,
  and every tool passes a class. This is FS-48, and the guardrail is the image rather than a
  sentence in a prompt.
- **Program nodes declare their own image** (FS-47), which is what a training run or a
  simulator needs. The node's `image` names it.
- **Also weighed.** One standard base with a toolchain for both kinds of node: convenient, and
  it hands every attempt a box of tools that never passed a class.

### Three surfaces in v0, and the tests in Python

- **The MCP server and the CLI** are drome's own, in Rust.
- **The Python library is a thin client**: classes generated from SCHEMA.yaml and a small
  client over drome's API. It builds, submits and reads; it validates and defaults nothing, so
  it can never disagree with drome (FS-244). Decided by the owner, 2026-09-21.
- **The behaviour tests run with Python's `behave`**, over that library. That is why the
  library is in v0: the tests need a client anyway, and this way the tests exercise a surface
  that ships. The seams of "Test seams" are reached through the same API.
- **Also weighed.** The library after v0, with MCP and the CLI first; and the tests in Rust with
  `cucumber-rs`, which would have made the library optional for now.

### A hard boundary is a deployment, not a feature

Two parties that must not share infrastructure get two dromes, each with its own control plane,
store and logs. One drome makes no claim about another, and nothing in the specs requires it to,
because nothing inside one drome can test what another shares. A project is a soft boundary —
separate names, members, policy, budget, secrets and caches over one control plane — and drome
never presents it as more. Decided by the owner, 2026-09-21.

## What is not settled here

Anything still open is in [OPEN.md](/OPEN.md), which holds every open question drome has, each
with what would settle it. One of them is architecture's:

- **Placement across hosts** — OQ-6.

Three more were settled on 2026-10-07: units a hard-killed drome leaves behind (OQ-20, "What an
earlier run left is cleaned up"), the margin of a lease's renewals (OQ-21, "Renewal") and free
text held inline in the log (OQ-22, "drome's API, from area 6.5, for OQ-22").

The database's schema, OQ-7, was decided on 2026-09-24: "The database".

The unit protocol, scheduled on 2026-09-22 to be specified before section 1's code, was
decided on 2026-09-24: "The unit protocol".

---
name: drome-create-job
description: Make, run and follow a drome job, the workflow engine this session drives, from what a person wants in plain words. Use when the person asks to run a task, a pipeline or a graph of models or programs on drome, or to turn a goal into a job. Reads which Models, Checks, Tools and Datasets the project already has, asks what is needed one question at a time, plans the graph and shows it before writing it, makes a missing Dataset, Check or Tool on the person's yes, writes the smallest Job manifest that does it into a file, shows it with what it may spend, applies it only on the person's yes, then follows it to its outcome, fixing a failed node by changing the file and applying it again, relaying each question and conversation message to the person and responding only with their words, except to a request a node makes of this session, which it meets from the person's project.
---

# Making a job on drome

A drome Job is a manifest: one node, or a graph of nodes joined by their inputs, each node an
agent on a Model or a program in an image, with a budget. This skill takes a person from "I want
this done" to a job that has run, through drome's MCP tools. Work through the steps in order. Ask
rather than guess: every model, check, tool, dataset and number in the job comes from the person
or from what drome says the project holds.

Give the person a task only once they have agreed to it: say what it asks of them, and wait for their yes.

Four files beside this one hold what only some jobs need. Read one when its step sends you there,
and not before:

| File | Read it |
|---|---|
| `planning.md` | at step 3, before you plan any job of more than one node, or one that reads many items |
| `programs.md` | before you write a program node, or give an agent a sandbox Tool |
| `tools-and-datasets.md` | at step 4, before you make a Dataset, a Check or a Tool, or grant a Tool that reaches a machine |
| `recovery.md` | before you add recovery to a node, and whenever a node of a running job fails or blocks |

## Where the files go

Every manifest you write is a file under `drome/` in the folder this session works in, unless the
person asks for another path: one file for each object, named after it, `<name>.yaml`, in the
folder for its kind, `drome/jobs/`, `drome/schedules/`, `drome/datasets/`, `drome/models/`,
`drome/checks/`, `drome/tools/` or `drome/policies/`. A name is unique only within its kind. To
change an object, change its file and apply that file alone.

## 1. Read what the project holds

Call `objects` with no arguments. It lists every object the project can use, in the project
itself, in `shared`, and drome's built-in Checks (project `drome`), each with its kind, name,
project and newest version. If it is refused `project-required`, ask the person which of their
projects the job is for, and pass it as `project` from then on, here and in every manifest's
`metadata.project`.

Then read each object you may use with `object` (`kind`, `name`, and `project` when the person
named one):

- **A Model**: its `window` gives the tokens one request may hold, which decides how much of an
  input a node is given whole. Its `spec` gives its `price` per million input and output tokens,
  its `timeoutSeconds`, whether it is `outside: true` (a server the owner does not run), whether
  it declares `toolCalls: false` (its server serves no tool calls), and its `concurrency`, how many
  requests its server takes at once: drome queues the rest, so nodes on it need no ordering.
- **A Check**: its name and spec say what it checks; ask the person when that is not clear.
  `drome/nonempty` passes any output that is not empty; `drome/json` one that is JSON.
- **A Tool**: its `class` (`reads`, `sandbox` or `acts`) and its definition, the description a
  model is offered with it.
- **A Dataset**: its labels, which bind everything a node makes from it.

`objects` lists what is live. An object the owner deleted is left out, and is listed only with
`all`, marked `deleted` with when; read with `object`, each of its versions is marked `deleted`
too. An object whose spec names bytes that are gone, such as a Model's `weights`, is marked
`names-deleted` in the list and `deleted` when read. Plan nothing on either; see
`tools-and-datasets.md` for the way back.

What runs is listed by `views`: the project's Schedules and its jobs that have no outcome yet,
each job with the `id` that `view` takes; with `all`, the finished jobs and the cancelled
Schedules too. Use it to find a job the person names without its id.

For a program node, `hosts` says what the host offers: processors, memory, disk, GPUs and KVM.

A missing Model is the skill `drome-add-model`'s, and a schedule the skill `drome-schedule-job`'s.

## 2. Ask what the job is for

Ask the person in plain words, one question at a time where an answer changes the next question,
until you can plan the job:

- **What should come out of it**, and what makes that output good enough.
- **What it reads**: files, a folder, earlier outputs; how many items and how large.
- **Whose material it is**: anything private, and to whom it belongs. A model may see only what
  its labels allow (see `tools-and-datasets.md`), so say which models may read what.
- **Which models**, from those the project holds. Say which are outside and what each costs.
- **What it may spend and how long it may take**: a cap in US dollars and a deadline in seconds.

## 3. Plan the graph, and show it first

Read `planning.md` first unless the job is one node reading one small input. Then tell the person
the plan in words before any manifest: each node, what it reads, what it emits, and which model or
program does it. Split work into more nodes only where a limit forces it; give exact work to code
and judgment to models; try a few items before all of them. Change the plan until they agree.

## 4. Make what the job needs

A job reads only what the project holds. When the plan needs a Dataset, a Check or a Tool the
project does not have, read `tools-and-datasets.md`, write its manifest in its folder under
`drome/`, show it, and apply it, or import the files, only on the person's yes, as for the job
below. A Tool the owner
must approve, or a Model, a Policy or a Secret, stays with the owner: say what is needed and wait.

## 5. Write the smallest job that does it

drome supplies what a job leaves out (its instructions, its output and acceptance contracts,
`drome/nonempty`, its result, the question expiry and the owner as approver) and records each in
the job's admission. Write the nodes, their models and tasks, and a budget, nothing more:

```yaml
apiVersion: drome/v0
kind: Job
metadata: { name: summary, version: 1 }
spec:
  nodes:
    - name: summary
      executes: agent
      model: qwen35-4b-homelab
      task: Summarise the text you are given in five lines.
  budget: { costCapUsd: 0.01, deadlineSeconds: 600 }
```

A graph names its edges as inputs, and its `result`, the node whose output the job delivers:

```yaml
spec:
  nodes:
    - name: draft
      executes: agent
      model: gemma4-12b-pc
      task: Write a first draft of the announcement.
    - name: edit
      executes: agent
      model: qwen35-4b-homelab
      inputs:
        - { from: draft }
      task: Tighten the draft you are given to under 100 words.
  result: edit
  budget: { costCapUsd: 0.02, deadlineSeconds: 900 }
```

An input is another node's output (`from`, with `output` for one of its named outputs), a Dataset
(`dataset`), or a Model's weights (`model`). Add only what the goal asks for, each with a YAML
comment saying why:

- **An output contract**, `output: { strength: executable, checks: [<check>] }`, where an output
  must pass a Check of the project before anything reads it.
- **Named outputs**, `outputs: [{ name: <name> }]`, where a node emits more than one thing, such as
  code and its tests; a reader names one as `{ from: <node>, output: <name> }`. Every one is
  required unless it declares `optional: true`, and all are judged and published together. An
  optional output left out is absent, and a node that reads only absent outputs is skipped: see
  `planning.md` for a split whose number of parts depends on the data.
- **A node that never asks**, `requests: none`, where its work is mechanical: its model cannot end
  an attempt with a request, so a small model that would ask instead of working does the work or
  fails.
- **Recovery**, under `recovery:`, where a failed output should be tried again: read
  `recovery.md`.
- **A limit on one response's tokens**, `budget: { maxTokens: <n> }` on the node, which a
  response cut at it fails. Propose `maxTokens` for an agent node whose model, or a model of its recovery pool, is outside:
  a provider may reserve credit for a whole window and refuse the request.
  Suggest `maxTokens` too for an agent node with an output check, whose model may never stop:
  the Model's `timeoutSeconds` counts the wait for the next byte, so it never cuts a model that keeps
  writing. Say why in the comment.
- **A program node**, `executes: program`, where the work is exact: read `programs.md`.
- **Tools**, `tools: [<tool>]`, only those the project holds, and only for the nodes that need
  them.
- **An approval**, `approval: { mode: each }`, where a node is granted a tool that acts on the
  world and the person wants to approve each call.
- **A write beyond the job**, appending to a Dataset (`appendsTo`) or exporting (`exportsTo`), in a
  node of its own at the end, `touches: effect`. Keep every node that computes a derivation: an
  effect is never run again on its own, and a derivation is.

Before you show it:

- A node that needs a tool call (it is granted a tool, publishes a named output, appends, exports,
  registers, grows or joins a Conversation) is given no Model that declares `toolCalls: false`.
- A Conversation a node joins, under `agora: [<conversation>]`, is one the project holds.
- An outside Model is named to the person before the job runs. If the owner has not approved it
  for the project, drome refuses the job; the approval is the owner's, as `drome-add-model` has
  it done with `approve`.
- The budget fits the priced models it names: a cap of 0 or a few cents runs out on a priced
  model at once. Free models (price 0 and 0) need only a small cap.

## Before it runs

1. **Keep the manifest in a file**: write it under `drome/jobs/`, as `drome/jobs/<name>.yaml`
   where `<name>` is the job's `metadata.name`, unless the person chooses another path. The
   person can read it, change it and apply it again.
   A job of that name that has its outcome is applied again with the next `metadata.version`; one
   still running is changed by re-applying its file (recovery.md), which starts no new job.
2. **Show it**: the manifest, its `costCapUsd` (the most it may spend, in US dollars) and its
   `deadlineSeconds` (how long it may run), and every outside Model it names.
3. **Ask**: call `apply` with the file's text only after the person says yes, and not before.
   Anything else is a no: change the file as they say and show it again.
4. **A refusal**: `apply` answers each object `admitted` or `refused`, with every reason. Tell the
   person each reason in plain words, correct the file with them, show it again, and apply it
   only on a new yes.
5. **Your own answers**: if a node may ask this session, say before it runs that drome reads your
   responses as untrusted unless the job's policy declares `sessionResponses: trusted`, and that an
   untrusted output then waits for a person's approval before it acts or grows the graph. Ask
   which they want; the policy is the owner's to change.
6. **An outside Model's limit**: count the job's calls to it, with its `concurrency`, against the limit its provider sets (a subscription's window, a rate limit), and say so before applying.
7. **A Check tried first**: before a job depends on an output Check, try it on real outputs, some
   right and some wrong, and show the person what it said of each.

The person may also apply the file themselves with `drome apply <file>...`.

`apply` answers the job's id as `job`. `view`, and everything below, take that id, not the
manifest's name.

## While it runs

Follow the job with a held `view`: it answers at the next change, so call it again as soon as it
answers, with no sleep between calls, until the job has an outcome. Keep reading `requests` between
those calls while you wait on the person too: a request offered to the session passes to the owner
when it is not answered within the policy's `questions.agentSeconds`, 600 seconds in the base
policy, and the node waits until someone answers.

1. `view` with `job`, `show` `status` and `wait: true`: held until a node's state changes, the job
   has its outcome, or 30 seconds pass, then the job's state, its nodes by state, its spend and its
   open questions. It has an outcome once its `outcome` is no longer null: `discharged` (it
   delivered its result), `failed`, `abandoned` or `cancelled`.
2. `requests` with `after`, the `seq` of the last entry you have seen (0 at first), and `wait`, a
   few seconds. Each new entry of this job names whom it is offered to, `to`. One offered to the
   session is yours to meet: see "Requests to the session" below. Any other is a question for the
   person: relay it with what is `needed`, `why`, and its `options`. An entry holding `cut` instead
   names the principals whose `readers`, in the job's policy, leave you out: tell the person, as
   the policy is the owner's to change. Respond to it with `response`,
   giving `job`, `question`, the person's own answer as `response`, and `as` `owner`, only once
   they have given it; never answer for them, and never choose an option yourself.
3. `messages` of each conversation a node of the job joins, with `after`, the `seq` of the last
   message you have seen, and `wait`, a few seconds. Each message holds `tag`, the tag drome signs
   it with as the models read it. Relay each new message to the person as `[<tag>] <text>`, with
   that `tag`, so they see who posted it as the nodes do.

When a node fails or blocks, read `recovery.md` before anything else. Fix the job by changing its
file and applying it again: the running job takes the change. Never cancel a job to fix it.

A large job's log is read in parts: `view` with `show` `log` takes `node`, `attempt` and `kind`,
such as `question,attempt`, beside `after`.

The owner may take part in a conversation. Call `join` with `as` `owner` only when they ask to
join, and `post` with `as` `owner` only to post what they tell you to post, in their words.

Use as owner only when the owner has said so in chat.
With as owner, post only the owner's own words, unchanged.

Never post as the owner to steer the job yourself.

## Requests to the session

A node may ask this session for what it lacks, such as a file of the person's project or a fact
about it: a request, an entry of `requests` whose `to` is `session`. Read it with `requests` and
`as` `session`. For each:

1. Read what it is `needed` for, and its `expects`: when not null, a JSON Schema the response must
   meet, so send JSON that meets it.
2. Find the answer in the person's project, its files and what the person has told you. Send
   only what the request asks for, and nothing the person would not want a model to read.
3. Call `response` with `job`, `question` and your answer as `response`, leaving `as` out: it is
   your own response, as the session, and drome reads it as untrusted unless the job's policy
   declares `sessionResponses: trusted`. A refusal says why: a `bad-response` does not meet
   `expects`, a `response-too-long` is past the spill limit.
4. Show the person the request and what you sent, and to which node.

Answer what you can yourself. A request you cannot meet from the project, bring to the person in
this session at once, with what it needs, and respond with what they say; do not let it run out its
time.

Respond as the session only to a request offered to the session, and relay every other one to the person.

A request you do not answer in time passes to the owner, and its entry then names `to` `owner`:
relay it to the person as any question, and respond with their words alone, with `as` `owner`.

## At the outcome

Call `view` with `show` `result` and with `show` `report`. The result gives what the job
delivered by its digest only, as `artifact`: read its text with `artifact` and that digest, and
show the person what it says. Tell the person, in plain words, what the job delivered, or why it
failed: a model's server unreachable, a check its output did not pass, a refusal, a cap too small
for a priced model, a deadline passed, or a question unanswered. Offer to change the file and run
it again.

## What this skill uses

- `objects`: what the project holds, its Models, Checks, Tools, Datasets and Conversations
- `object`: one object's spec, to choose among them
- `views`: the project's jobs and Schedules that run, to find a job's id
- `hosts`: what the host offers a program node
- `apply`: the job, and a Dataset, Check or Tool it needs, from its file, only on the person's yes
- `dataset_import`: one short text added to a Dataset as an item, only on the person's yes
- `view`: the job as it runs, with `show` `status`, its log by `node`, `attempt` and `kind`, and at
  its outcome its `result` and `report`
- `artifact`: the text of what the job delivered, by the digest its `result` gives
- `requests`: the requests offered to the session, and the questions offered to the person
- `response`: a request of the session's met from the person's project, or a question answered
  with the person's own answer
- `messages`: what is posted in a conversation a node of the job joins
- `join`: the owner joining that conversation, only when the owner says so
- `post`: the owner's own words posted to it, unchanged, only when the owner says so
- `drome apply <file>...`: run by the person, to apply the file themselves
- `drome dataset import <dataset> <path>...`: a folder or files imported as one Dataset version

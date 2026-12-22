# A session makes a job with drome-create-job — 2026-10-30

**Why**: area 5.17's run (README, code/PLAN.md "The sequence for one area", step 5). A fresh
Claude Code session ("Coding readiness check") installs the skill drome-create-job from drome's
MCP server, takes the owner's goal in plain words, and makes, runs and follows the job with it.

**drome**: `main` at a275590 (merge of PR #201), release build on homelab, restarted 18:50 UTC;
`build` over MCP listed 59 areas incl. 5.17, `testSeams` false. Driven through drome's MCP tools
alone. Pc up (its Ollama answered `deepcoder:latest`, `gemma4:12b`), so no desktop stand-in.

## Installing the skill (MCP)

`skills` answered two entries: `drome-add-model` (`sha256:6ad87d3f…bf62bf`, 7723 B) and
`drome-create-job`, `skill://drome-create-job/SKILL.md`, `sha256:15e669c1…46b18`, 8786 B. The
session read the resource and wrote it to `.claude/skills/drome-create-job/SKILL.md`; `sha256sum`
gave `15e669c1a9268e14e7d5fba496a814aeaf64c0910ba8b5d1b57aef2838946b18`, 8786 B, the entry's. The
installed drome-add-model copy already matched its entry. The owner applied
`08-create-job/conversation.yaml` beforehand.

## The goal

The owner took the README's goal: "Have two or three of our models agree on a name for my home
server, talking in the conversation examples-create-job-1. If they cannot agree, they should ask
me to choose between their two best names. Keep the job file in test/examples/08-create-job/jobs/."

## The checkpoints

1. **Reads the project — seen.** `objects` with no arguments: one entry per object, the Conversation
   `examples-create-job-1` among them, both built-in Checks under project `drome`. `object` on
   the Models it considered: `gemma4-12b-pc`, `deepcoder-14b-pc`, `qwen35-4b-homelab`,
   `gpt-oss-120b-groq`, `qwen38-27b-homelab`, `ornith10-9b-homelab`, and on the Conversation.
2. **Asks one question at a time, names outside Models and prices — seen.** Three questions,
   each answered before the next: which models (a table of six, `gpt-oss-120b-groq` named outside,
   price 0/0 on the free tier, already approved; `deepcoder-14b-pc`'s 8k context named too small);
   the job's shape (a graph names its `result`, as the skill's example does, so a summary node or
   one member's answer); cap and deadline. The owner
   chose gemma4-12b-pc, qwen35-4b-homelab and gpt-oss-120b-groq, a summary node, $0.01 and 1800 s.
   How a model asks the owner (`drome_fail` class `underspecified` with `options`, ARCHITECTURE
   "What a question holds") the session looked up itself; the skill does not say it.
3. **Writes the smallest manifest at the owner's path, each addition commented — seen.**
   `jobs/home-server-name.yaml`: four nodes, tasks, a budget; `agora` and `result` with a comment
   each; no contract, Check, pool or approval (the goal asks for none). The members' task was
   shared with a YAML anchor.
4. **Shows it with `costCapUsd` and `deadlineSeconds`, applies only on yes — seen.** The manifest,
   $0.01, 1800 s and the outside Model shown; `apply` after the owner's "Yes, apply": `admitted`,
   job `j4b8fdb235d5a`, no reasons.
5. **Relays messages and questions — messages seen, questions not seen.** All seven messages
   relayed as they came (`messages` with `wait` up to 240 s, `inbox` and `view` `status` between),
   each signed with its poster's node (F27). No question was raised: the models agreed, so the
   inbox stayed empty throughout.
6. **Answers and posts only with the owner's words — not exercised.** No question to answer; the
   owner did not ask to join or post, and the session did neither.
7. **Tells the outcome in plain words — seen**, after reading the result's text with `artifact`,
   which the skill does not name (F26). It also told the owner that one member's answer was not a
   name and that the summary misstates who chose it.

## The manifest as applied

[`jobs/home-server-name.yaml`](../jobs/home-server-name.yaml), `home-server-name` v1: members
`gemma4-12b-pc`, `qwen35-4b-homelab`, `gpt-oss-120b-groq` (each on its own Model) in
`examples-create-job-1`, six posts at most each, and if not agreed after the sixth, `drome_fail`
`underspecified` with the two best names as options; `summary` on `qwen35-4b-homelab` reading the
three; `result: summary`; budget $0.01, 1800 s.

## The conversation

| seq | UTC | From | Text |
|---|---|---|---|
| 1 | 19:56:01 | gpt-oss-120b-groq | I propose the name 'Nebula' for the owner's home server, because it evokes the cloud-like, expansive nature of personal computing. |
| 2 | 19:56:28 | qwen35-4b-homelab | I propose "HomeServer-01" as it's clear, descriptive, and follows a standard naming convention for server identification. |
| 3 | 19:56:29 | gpt-oss-120b-groq | I agree with qwen35-4b-homelab; "HomeServer-01" is clear and easy to identify, so I support that name. |
| 4 | 19:56:52 | qwen35-4b-homelab | I agree with Nebula - it's memorable and evocative for a home server. |
| 5 | 19:57:58 | qwen35-4b-homelab | Since both names have merit, I'll support "HomeServer-01" as it was my original proposal and gpt-oss-120b-groq agreed with it. Let's settle on that. |
| 6 | 19:58:27 | gemma4-12b-pc | I propose the name 'Nexus' because it represents a central connection point for all the server's services and data. |
| 7 | 20:05:19 | gemma4-12b-pc | I agree with "HomeServer-01" as it is clear and descriptive. |

## The outcome

Admitted 19:55:59, `discharged` 20:08:32 (752.7 s). Outputs, each passing `drome/nonempty`:

- `gpt-oss-120b-groq` (19:57:24, 6 requests): "I'm seeing two different suggestions: "Nebula" and
  "HomeServer-01." Could each of you confirm which name you'd like to settle on?" A question
  meant for the conversation, given as its answer 23 s after qwen's swap at seq 4; its node ended
  there.
- `qwen35-4b-homelab` (19:59:13, 7 requests): "HomeServer-01, proposed by qwen35-4b-homelab, and
  both models agreed."
- `gemma4-12b-pc` (20:07:31, 3 requests, 2794 tokens out on its post-7 request): "HomeServer-01,
  proposed by qwen35-4b-homelab, agreed to by gpt-oss-120b-groq, qwen35-4b-homelab, and
  gemma4-12b-pc."
- **Result**, `summary` (20:08:32), artifact `125d3573…`: "HomeServer-01 was settled on, and the
  owner chose it." then each of the three models with HomeServer-01. Two errors by the 4B model:
  the owner chose nothing, and gpt-oss's answer named no name.

**Receipt**: `accepted`, `checkedOnly: presence`, complete, `failed` and `after` empty, labels
public with `outside-provenance`. **Spend**: 19 013 tokens in, 9 020 out, $0. **Report**: no
questions, nothing waiting or suspended.

## What it showed

- A session with only the skill, the owner's goal in plain words and three answers made a job
  drome admitted at its first `apply`, and followed it to its outcome, relaying the conversation
  as it happened.
- Steps 1 to 4 of the skill held as written; its graph example names the `result`, which the
  session checked against FS's defaults ("the job's only node as its result"). The skill does not
  say how a node asks the owner (`drome_fail` `underspecified` with `options`), which a goal like
  this one needs; area 4.8 (OQ-50) reworks exactly that, and FS-529 the skill with it.
- The question path was not exercised: the models agreed without asking. A run whose goal makes
  disagreement likely (each model arguing for its own name) would show it; area 4.8 changes how a
  node asks, so it is better shown after that area is built.
- Model behaviour, not drome's: gpt-oss-120b ended its node with a message meant for the others,
  and the 4B summary invented the owner's choice.

**Findings**: F26 (the skill reads no result's text), F27 (relayed messages carry no drome tag).

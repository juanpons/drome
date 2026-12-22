# A node asks the session for a fact of the project — 2026-10-31

**Why**: area 4.8's run (code/PLAN.md, step 5; OQ-50's Settled-by): a node's request answered by
the session. Run by the session "Coordination 4.8 and 1.11", fresh after homelab's restart on
9e14f0d, so its drome MCP tools held `requests` and `response`.

**drome**: `main` at 3b8ec7a, homelab's release build from 9e14f0d (merge of PR #204); `build`
listed 60 areas incl. 4.8, `testSeams` false. Pc up (its Ollama answered), not needed: one local
model.

## Installing the skill (MCP)

`skills` answered `drome-create-job`, `sha256:cceef24c…42ebb03`, 10650 B. The installed copy in
`.claude/skills/drome-create-job/SKILL.md` already had that digest and size (`sha256sum`
`cceef24c02aeb758c95c9d2de4e16e3cbfbaea6cb8399f5a494addf5d42ebb03`, 10650 B): not replaced.

## The job

The owner approved the goal in the README. The session read `objects` and `object` for
`qwen35-4b-homelab` (local, price 0/0, no `toolCalls: false`) and wrote
[`jobs/release-note.yaml`](../jobs/release-note.yaml): one node, its task telling the model to
call `drome_end` with class `request`, `to` `session`, and `expects` a schema requiring `commit`
and `title`, then answer with the note alone. Shown with $0.01, 900 s and no outside Model;
applied on the owner's "Yes, apply it": `admitted`, job **jc6f13edc94bc**. drome's defaults:
instructions, `drome/nonempty`, policy `base@1`, questions 3600 s `fail`.

## The request and the response

| time (UTC) | what |
|---|---|
| 11:26:18 | admitted; attempt a1 on `qwen35-4b-homelab@1` |
| 11:26:41 | a1 calls `drome_end` `{"class":"request","reason":"I need the commit tag specs-1.11-v1 points to and the title of area 1.11 to write the release note","to":"session"}`; question `jc6f13edc94bc-a1-q` `raisedBy` `request`, `to` `session`, `route` [session, owner], `expects` null; offered to the session; a1 ends `blocked`, no class |
| 11:26:41 | `requests` `as` `session` (wait 120) gives the entry, seq 21, `to` `session`, `why` "release-note asks the session" |
| 11:26:48 | the session's `response`, `as` left out: `{"commit": "160ac0e", "title": "Claude Code as a model's wire"}` (from `git rev-parse specs-1.11-v1` and FUNCTIONAL-SPECS's area table); recorded `by` `{"kind":"session","identity":"ubuntu"}`, surface `mcp` |
| 11:26:48 | attempt a2 on `qwen35-4b-homelab@1`, `recovery.kind` `answer`; reads the response artifact `as` `response` |
| 11:27:16 | a2's output passes `drome/nonempty`; published labelled `integrity` `untrusted`; accepted; job discharged |

## The result

`view` `result` gave artifact `b6cc1896…`; `artifact` read it:

> Area 1.11 "Claude Code as a model's wire" commit 160ac0e

Both facts as given, neither guessable. Report: one question, `to` `session`, `respondedBy`
`{"as":"session","surface":"mcp"}`, answered in 7.233 s; spend 1948 tokens in, 683 out, $0, the
two model calls alone. Receipt: `outcome` `accepted`, `labels.integrity` `untrusted`,
`requests` lists `jc6f13edc94bc-a1-q`, node `release-note`, `to` `session`, responded by
`session` through `mcp`. Job time 58.7 s.

## Checkpoints

1. **Seen**: a1 `blocked`, `class` null; offered to the session only (FS-518, FS-520).
2. **Seen**: recorded as the session's through `mcp`; spend = the model calls (FS-524, FS-527).
3. **Seen**: a2 on the same model, no escalation, output carries both facts (FS-519).
4. **Seen**: output `untrusted` (FS-526).
5. **Seen**: report and receipt name the request and the session (FS-527).
6. **Not seen**: the model left `expects` out of its call although its task gave the schema, so
   drome rightly recorded `expects` null and any response would have met it; the session dropped
   the planned malformed response. `bad-response` stays shown by the suite alone (BS-487).

No finding against drome. The passing to the owner after `agentSeconds` was not exercised (the
session answered in 7 s).

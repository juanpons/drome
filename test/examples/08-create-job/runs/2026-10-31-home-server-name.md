# A session makes a job with drome-create-job, after area 4.8 — 2026-10-31

**Why**: the owner asked to run example 08 again to see whether F26 and F27 are solved by area 4.8
(PR #204). The session "Coding readiness check", the one that ran iteration 1, follows the
skill as drome now serves it.

**drome**: `main` at 9e14f0d (merge of PR #204), release build on homelab, restarted 2026-10-31;
`build` listed 60 areas incl. 4.8, `testSeams` false. Pc down and desktop's Ollama not running,
so no stand-in for `gemma4-12b-pc`: the owner chose two models only. The session's MCP tool list
was the one it loaded before the restart, so it held no `requests` or `response`; drome's
answers were the new build's (the new skill, `tag` on messages). No request was raised, so that
did not matter here.

## Installing the skill (MCP)

`skills` answered `drome-create-job`, `skill://drome-create-job/SKILL.md`,
`sha256:cceef24c…42ebb03`, 10650 B, and `drome-add-model`, `sha256:4590c38a…a9fb16f`, 8075 B. The
session replaced its installed copy (15e669c1…, 8786 B) with drome's: `sha256sum` gave
`cceef24c02aeb758c95c9d2de4e16e3cbfbaea6cb8399f5a494addf5d42ebb03`, 10650 B, the entry's.

## The job

[`jobs/home-server-name-v2.yaml`](../jobs/home-server-name-v2.yaml), `home-server-name` v2:
iteration 1's job without `gemma4-12b-pc`, so members `qwen35-4b-homelab` and `gpt-oss-120b-groq`
in `examples-create-job-1`, and `summary` on `qwen35-4b-homelab` as the result. The members' task
asks the owner with `drome_end` class `request`, `to` `owner`, and `expects` an enum of the two
best names, in place of `drome_fail`; it also says the conversation may hold an earlier round's
posts and to agree anew. Shown with $0.01, 1800 s and the outside Model `gpt-oss-120b-groq`
(price 0/0, already approved); applied on the owner's "Yes, apply": `admitted`, job
`ja26a8408ca0b`.

## The conversation

`messages` from 0 gave iteration 1's seven messages, each now with `tag` (`gpt-oss-120b-groq`,
`qwen35-4b-homelab`, `gemma4-12b-pc`), then one new message:

| seq | tag | text |
|---|---|---|
| 8 | `qwen35-4b-homelab qwen35-4b-homelab` | I agree that HomeServer-01 has been the chosen name, proposed by me and supported by both other participants. All three of us have agreed on this name. |

The tag carries the node because another node of the same alias and name, iteration 1's
`qwen35-4b-homelab` in job `j4b8fdb235d5a`, has posted to the conversation (FS-457: the node is
added when another node on the same alias joins in the poster's job or has posted to it), as
specified. `gpt-oss-120b-groq` posted nothing: it answered from iteration 1's posts (F28).

## The outcome

`view` `status`: `discharged` at the first look after the messages, `success` 3, no open
question. `view` `result`: `artifact` `fe079749…7147d2`, receipt `accepted`, checked `presence`,
`requests` empty. `view` `report`: 107.9 s, 5215 tokens in and 1649 out, $0. The session read
the text with `artifact`, as the skill's "At the outcome" now says:

> They settled on HomeServer-01, and the owner did not choose it (the models agreed on it).
> qwen35-4b-homelab gave: HomeServer-01
> gpt-oss-120b-groq gave: HomeServer-01

Both members answered HomeServer-01, proposed by `qwen35-4b-homelab`; the summary is right this
time.

## Findings

- **F26 — solved.** The skill names `artifact` under "What this skill uses" and its "At the
  outcome" reads the result's text with it; the session needed nothing beyond the skill.
- **F27 — solved.** Every message `messages` gives holds `tag`, iteration 1's included, and the
  session relayed with it, `[<tag>] <text>`.
- **F28 — a rerun reads the earlier round.** The example has one Conversation, so iteration 2's
  members read iteration 1's posts: `qwen35-4b-homelab` declared agreement at once on the old
  name, and `gpt-oss-120b-groq` answered without posting. The skill's steps were all seen, but
  the models did not choose anew. Kind: the example's: a new Conversation for each iteration.
- **Not exercised**: a request, to the session or the owner (the members agreed), so
  checkpoints 5 (questions) and 6, and "Requests to the session", are still unseen; area 4.8's
  run under test/examples/ is still to come.

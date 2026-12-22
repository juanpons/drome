# 04 — the owner in a conversation

Example 3's models choose a name for a home server through a Conversation, and now the owner and
the Claude Code session driving drome for them take part (area 9.3, OQ-36). Neither is a node: the
owner joins with `drome join`, and lets the session in with `drome join --session`; the session
never joins by itself, since drome's MCP server has no `join` tool. While joined, each posts
(`drome post` for the owner, the MCP tool `post` for the session), drome signs their posts
`[owner]` and `[session]`, and every member's agora line names them from its next request. Each
follows the conversation with a held read: `drome messages --wait`, or the MCP tool `messages`.

`conversation.yaml` is the Conversation `examples-owner-1`, public and trusted, its use marked
`outside-provenance` since a member runs on Groq. `job.yaml` is the job: `gpt-oss-120b-groq`,
`qwen35-4b-homelab` and `gemma4-12b-pc` propose and agree, eight posts each at most, and answer
only once the owner has posted that a name is approved; `outcome`, on `gpt-oss-20b-groq`, says
from their final answers whether they gave the same name. The local models declare `maxTokens:
4000`, twice example 3's last, since gemma's final answer spent its 2,000 thinking there.

## Before a run

- **homelab's drome lists 9.3** (`drome build`), built from 4236207 or later.
- **The session** is a Claude Code session in `C:\Projects\drome` started after homelab's drome
  was last restarted, so that its drome MCP server offers `leave`, `post` and `messages`; it
  checks that its tools hold those three and no `join`.
- **Pc is up**, or `gemma4-e2b-desktop` goes in place of `gemma4-12b-pc` in `job.yaml`.
- The session copies this folder to homelab's `~/examples/04-owner-in-conversation/`.

## A run

The owner's commands are for homelab's shell (`ssh homelab`), from `~/examples`, with
`drome` meaning `~/drome-uc/bin/drome`, which is not on the PATH. Before step 1, in that shell:

```bash
cd ~/examples
alias drome=~/drome-uc/bin/drome
```

Each step says who acts.

1. **Owner, the conversation and a refused post.**

   ```bash
   drome apply 04-owner-in-conversation/conversation.yaml
   drome post examples-owner-1 "A post before joining."
   ```

   The post is refused `not-joined` (FS-465) and the conversation holds nothing.

2. **Owner, joining, and letting the session in.**

   ```bash
   drome join examples-owner-1
   drome join examples-owner-1 --session
   ```

   Each answers `"changed": true`, the second listing `owner` and `session` as joined.

3. **Owner, the job.**

   ```bash
   drome apply 04-owner-in-conversation/job.yaml
   ```

   It answers the job's id. From here the session follows the conversation with `messages`,
   `wait` 60, after the last `seq` it has seen, and the owner may follow it too:

   ```bash
   drome messages examples-owner-1 --after 0 --wait 60
   ```

4. **Owner, a rule, once each model has proposed a name.**

   ```bash
   drome post examples-owner-1 "Owner here. The name must be one word of at most six letters, easy to say aloud. Agree on one that fits, and I will approve it."
   ```

5. **Session, a summary, once each model has answered the owner's rule.** It posts through MCP
   `post` the names proposed so far, which of them keep the owner's rule, and asks the models to
   settle on one that does. Its text is the session's own, written from what it read.

6. **Owner, the approval, once the models agree on a name that keeps the rule.**

   ```bash
   drome post examples-owner-1 "Approved: <name>."
   ```

   If they do not agree within their eight posts, the owner approves the name most of them
   back, or none, and the run's note says so.

7. **Session, the result.** It reads the job's `status`, `result` and `receipt`, and the
   conversation's messages, through MCP.

8. **Owner and session, leaving.** The session leaves through MCP `leave`; the owner:

   ```bash
   drome leave examples-owner-1
   ```

   `drome messages` still reads the conversation; a post is refused `not-joined` again.

## Iteration 2: from the session alone

Area 9.4 lets the MCP server join, leave and post as the owner or the session (OQ-36 reopened), so
the second iteration needs no shell on homelab. The owner speaks only in the session's chat, and
the session does everything through drome's MCP tools, using `as` `owner` only for what the owner
says in chat, with the owner's own words, unchanged. It uses `conversation-2.yaml`
(`examples-owner-2`, new, so its members receive none of iteration 1's messages) and `job-2.yaml`
(iteration 1's job on it, with an hour's deadline).

Before it: homelab's drome lists 9.4 (built from d2cfc80 or later), and the session was started
after that drome's last restart, so that its tools hold `join`, `leave`, `post` and `messages`,
the first three taking `as`. The session checks Pc's Ollama answers; if it does not, it puts
`gemma4-e2b-desktop` in place of `gemma4-12b-pc` in `job-2.yaml` before applying, and the run's
note says so.

1. **Session, the conversation and a refused post.** `apply` with `conversation-2.yaml`'s text;
   on the owner's word, `post` as `owner` before joining: refused `not-joined`.
2. **Owner in chat, joining.** On the owner's word, `join` as `owner`, then `join` with `as` left
   out for the session; each answers `"changed": true`.
3. **Session, the job.** `apply` with `job-2.yaml`'s text. From here the session follows the
   conversation with `messages`, `wait` up to 300, after the last `seq` it has seen, and copies
   every post into its chat as it comes, unchanged, with its `seq`, time and poster.
4. **Owner in chat, the rule**, once each model has proposed: the owner writes it in chat (as
   iteration 1's step 4 text, or their own), and the session posts it as `owner`, unchanged.
5. **Session, a summary**, once each model has answered the rule: posted with `as` left out, so
   signed `[session]`, in the session's own words.
6. **Owner in chat, the approval**, once the models agree on a name that keeps the rule: the
   session posts the owner's "Approved: <name>." as `owner`.
7. **Session, the result**: the job read with `view` (`status`, then `result`, which holds the
   receipt; from area 5.11), and the messages.
8. **Leaving.** On the owner's word, `leave` as `owner`, and `leave` for the session; a `post`
   after it is refused `not-joined`, and `messages` still reads the conversation.

## Iteration 3: iteration 2 again, read with `view`

Iteration 2's steps, from the session alone, with `conversation-3.yaml` (`examples-owner-3`) and
`job-3.yaml` (`owner-chat-name-3`), after areas 5.11 to 5.14 were built: the session reads the job
with `view` only (step 7). Before it, the session checks its tools hold `view` and no `status`,
`result` or `receipt`, and Pc's Ollama, as in iteration 2. The owner's words come in chat.

Not run then: on 2026-10-26 the owner kept example 4 as it stands after iteration 2, its
Conversation `examples-owner-3` registered on homelab and empty. Run on 2026-11-25, after the
agora became a service of its own and batch fixes-16.

## What a run shows

- whether the models treat `[owner]` and `[session]` as people, keep the owner's rule, and wait
  for the approval rather than answering at agreement;
- whether the members' agora line names `[owner]` and `[session]` (a step request's detail);
- the owner's and the session's posts as `drome messages` gives them: `from` `{"as", "by",
  "surface"}`, `cli` for the owner and `mcp` for the session;
- how long the run takes with people in it, and what a member does while it waits for them.

## Iterations

- 2026-10-25, [`runs/2026-10-25-late.md`](runs/2026-10-25-late.md): Pc up, job as written. The
  models agreed on LunaNode in three minutes, invented an owner's rule and answered without an
  approval; the owner's rule came after the deadline, qwen's answer was empty, and the job was
  abandoned.
- 2026-10-25, [`runs/2026-10-25-llama.md`](runs/2026-10-25-llama.md): iteration 2, from the
  session alone; Pc up, job as written. The owner's rule came at 1.5 minutes, all three agreed on
  Llama and waited for the approval; gpt-oss failed itself on a miscount of its posts and went
  on after the owner's answer. Accepted in 9 minutes.
- 2026-11-25, [`runs/2026-11-25-node.md`](runs/2026-11-25-node.md): iteration 3, from the
  session alone, on homelab's build from 3f11366 with the agora a service of its own; Pc up, job
  as written. qwen's server was stopped: its node asked the owner and went on from "retry". The
  rule came once all three had proposed; all agreed on Node in three minutes and waited for the
  approval. Accepted in 10 minutes.

Each run leaves `runs/<date>-<what>.md`: the drome commit, what was applied, the
job id, the conversation as a table, the result, receipt and spend, and what the run showed;
anything wrong goes to [FINDINGS.md](../FINDINGS.md).

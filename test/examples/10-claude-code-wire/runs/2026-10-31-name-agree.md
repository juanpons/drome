# Claude Haiku through Claude Code in an agora — 2026-10-31

**Why**: area 1.11's run (code/PLAN.md, step 5; OQ-51's Settled-by): the shim's agora job
repeated on a Model whose `endpoint` is `claude-code:`, the real Claude Code 2.1.316 working
through drome's pass-through, proxy and stub. Run by the session "Coordination 4.8 and 1.11",
whose drome MCP tools came back after homelab's restart.

**drome**: `main` at db68ba5, homelab's release build from 6d4a015 (merge of PR #208); `build`
listed 61 areas incl. 1.11, `testSeams` false. Pc up, its Ollama answering with `gemma4:12b`.

## Before the run

- The owner copied their Claude Code login on homelab to `~/drome-uc/state/claude-code/` and
  linked `/usr/local/bin/claude` to `~/.local/share/claude/versions/2.1.316` (README, "Before a
  run"). Checked by the session over ssh, the login not read: the folder 700, the file 600, 470 B;
  `claude --version` with the unit's `PATH` alone gave `2.1.316 (Claude Code)`.
- [`models/claude-haiku-cc-homelab.yaml`](../../models/claude-haiku-cc-homelab.yaml) and
  [`conversation.yaml`](../conversation.yaml) applied, both `registered`; the Model approved on the
  owner's "Yes, approve it": version 1, `sha256:531f219a…`, project `default`.

## The job

[`job.yaml`](../job.yaml), applied on the owner's "Yes, run it": `admitted`, job
**j522453401414**, 18:09:21. $0.01 cap, 1800 s.

| time (UTC) | what |
|---|---|
| 18:09:21 | a1 on `claude-haiku-cc-homelab@1`, a2 on `gemma4-12b-pc@1`; "Claude Code's pass-through and proxy on 127.0.0.1:41845" in drome's journal |
| 18:09:23 | a1's first step, call c1: Haiku posts message 1, "homelab-llm", short and descriptive |
| 18:09:25 | a1-c3 asks `drome_wait`; 60 s, `{"posts":0}` |
| 18:10:28 | a1-c5 asks `drome_wait` again; 60 s, `{"posts":0}` |
| 18:11:32 | a1-c7: Haiku answers that no agreement is reached yet, it will keep waiting; output passes `drome/nonempty`; node `success` |
| 18:12:26 | gemma's first post, message 2, "Lexicon"; its first request took 3 min, the model loading on Pc |
| 18:18:30 | gemma's message 3: it agrees to "homelab-llm" |
| 18:18–18:23 | gemma's next request and two more attempts end `transient`: Pc's Ollama "an existing connection was forcibly closed", then cut off; retries spent; the node blocked on a question for a person (FS-102) |
| 18:39:21 | the deadline: job `abandoned`, the question closed `abandoned` (FS-265, FS-436), gemma's node still `blocked` and the outcome node `admitted` in the log |
| 19:48:59 | `cancel` on the owner's word, unaware of the abandonment: answered `{"cancelled": true}`, recorded `cancelled` by `ubuntu` and both nodes `cancelled`; `result` now answers `state` `cancelled` (F29) |

The outcome node never ran. Report: 16172 tokens in, 2703 out, $0, 1800 s. gemma4:12b answered a small request on Pc right after, reloaded in 16 s.

## What Claude Code's wire showed

Haiku's attempt a1, four steps, calls c1, c3, c5, c7:

- **One call each, one request to Anthropic each**: an `upstream` record per call, `n` 1, status
  200. The first request as stored (`artifact c64be718…`, 6291 B): `POST /v1/messages?beta=true`,
  `Host: api.anthropic.com`, `User-Agent: claude-cli/2.1.316 (external, sdk-cli)`,
  `Authorization: <redacted>`, the body naming `claude-haiku-5-5` for the Model's `haiku`, and
  the node's task as the user message. So the real `claude` sends its base-URL requests to
  drome's pass-through, not through the proxy.
- **The proxy**: 15 CONNECTs, 3 or 4 per call, all to `api.anthropic.com:443`, each in a
  `connection` record naming its call and refused. drome takes the call only from
  `Proxy-Authorization: Basic <call>:` (`claude_code.rs`, `proxy_call`), so the real `claude`
  sends the proxy URL's user info; the port per call is not needed. No CONNECT named no call
  (none in the journal). What `claude` sought on `api.anthropic.com` outside the base URL is
  not seen (refused before TLS); nothing in the run missed it. None to `platform.claude.com`:
  the login needed no refresh.
- **The stub**: Haiku's `drome_post` and both `drome_wait` came back as tool calls, run by drome
  (closing records `posted`, `waited`, `waited`), none repeated after its result.
- **Spend**: tokens from Anthropic's counts, 8726 in and 908 out over the four calls, `costUsd`
  0.0 each. `claudeCostUsd` 0.00054879 on c7 alone: c1, c3 and c5 end at their tool calls, after
  the second of grace, before `claude` reports a cost (ARCHITECTURE, "As built in area 1.11").

## Checkpoints

1. **Seen**: admitted with the outside Model approved; Haiku answering through Claude Code.
2. **Seen**: each step one call, its `upstream` record status 200, credentials `<redacted>`. Read
   with `artifact` on the record's digest; `rebuild(…, upstream=1)` not called.
3. **Seen**: every CONNECT recorded and refused; user info sent; base-URL requests direct.
4. **Seen**: `drome_post` and `drome_wait` through the stub, none repeated.
5. **Seen**: $0 from Anthropic's token counts, `claudeCostUsd` beside it on the last step.
6. **Not seen**: no name agreed in the outcome. Haiku's two waits of 60 s each passed while gemma
   loaded, and it answered before gemma posted; then Pc's Ollama crashed on gemma. Neither is
   Claude Code's wire. The owner closed area 1.11 on this run.

Claude Code's wire showed no fault. Two findings: F29, drome's, a cancel accepted after the job
had ended, its outcome replaced; F30, the example's, a member that stops waiting too soon.

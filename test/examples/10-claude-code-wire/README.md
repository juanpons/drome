# 10 — Claude Code as a model's wire

A Model whose `endpoint` is `claude-code:` (area 1.11, OQ-51): drome runs `claude -p` once per
request on homelab, with the owner's subscription login, every request Claude Code sends
Anthropic passing drome's pass-through and recorded, and nothing else reachable but the login's
refresh. This run is what closes area 1.11: the suite runs a fake `claude` against a fake
Anthropic API, and only a run shows the real Claude Code 2.1.316 working through drome's
pass-through, proxy and stub (code/PLAN.md, "The sequence for one area", step 5). It repeats
the agora job the prototype ran (`tools/python/claude_shim/README.md`, job jff3120cebc2f), as
OQ-51's Settled-by line asks.

## Before a run

- **homelab's drome lists 1.11** (`drome build`), built from 6d4a015 or later and restarted.
- **The login** (FS-534), by the owner, once, on homelab: a logged-in Claude Code's
  `.credentials.json` copied into drome's state:

  ```bash
  install -d -m 700 ~/drome-uc/state/claude-code && install -m 600 ~/.claude/.credentials.json ~/drome-uc/state/claude-code/
  ```

  Claude Code refreshes the login and writes it back there. Another Claude Code using the same
  login elsewhere may then be logged out, or log drome out (every request refused, FS-538).
- **`claude` on drome's `PATH`** (FS-532): the unit's `PATH` is the system's, which lacks
  `~/.local/bin`, so the owner links the measured version, pinned, where drome finds it:

  ```bash
  sudo ln -sf /home/ubuntu/.local/share/claude/versions/2.1.316 /usr/local/bin/claude
  ```

  An update of the interactive Claude Code then leaves drome's on 2.1.316, which the Model
  declares (FS-539).
- **The Model** `models/claude-haiku-cc-homelab.yaml`, applied and, being outside, approved by
  the owner (`approve`); **the Conversation** `conversation.yaml`, `examples-cc-1`.
- **Pc's Ollama** answering for `gemma4-12b-pc`; otherwise `gemma4-e2b-desktop` in its place,
  said so in the note.

## A run

From a fresh Claude Code session in `C:\Projects\drome` (after homelab's restart, so its drome
MCP tools are the new build's): `apply` `job.yaml`, follow it with `view`, relay
`examples-cc-1`'s messages, and at the outcome read `result`, `report` and the receipt. Then
read the log of Haiku's attempts.

What the run note records, each as seen or not:

1. The job admitted with the outside Model approved; Haiku answering through Claude Code.
2. Each step one model call, its `upstream` records the requests Anthropic received, with
   their statuses, credentials `<redacted>`; `rebuild(job, call, upstream=1)` gives the first.
3. The `connection` records: any CONNECT, to `platform.claude.com:443` let through, any other
   refused. Whether the real `claude` sends the proxy URL's user info as
   `Proxy-Authorization` (else a port per call, ARCHITECTURE "The proxy"), and whether it sends
   its base-URL requests direct or through `HTTP_PROXY`.
4. Haiku's `drome_post` and `drome_wait` calls coming back through the stub as tool calls,
   run by drome, none repeated after its result (FS-533's transcript wording).
5. Spend: tokens from Anthropic's counts, $0, and `claudeCostUsd` beside it.
6. The outcome: the name agreed, as the prototype's run did.

The run note goes in `runs/<date>-<what>.md`; anything wrong goes to `FINDINGS.md`.

## Iterations

1. 2026-10-31, job j522453401414, abandoned at its deadline, then cancelled (F29); area 1.11
   closed on it by the owner ([run note](runs/2026-10-31-name-agree.md)). Haiku's four steps ran through Claude
   Code 2.1.316: one call each, one `upstream` record each (`POST /v1/messages`, 200,
   `Authorization: <redacted>`), `drome_post` and two `drome_wait` through the stub, $0, and
   `claudeCostUsd` (0.00055) on the last step alone, the steps before ending at their tool calls.
   2–4 CONNECTs to `api.anthropic.com:443` per step, each attributed to its call, so the real
   `claude` sends the proxy URL's user info, and each refused, with no effect seen; none to
   `platform.claude.com`. Haiku's `drome_wait` calls gave up after 60 s each while gemma loaded
   on Pc (its first post at 3 min), and Haiku answered "not agreed yet". Pc's Ollama then
   crashed on gemma three times (transient, retries spent), blocking the node on a person. A
   next iteration warms gemma first and tells each member to keep waiting until the other has
   posted (F30), in a Conversation `examples-cc-2`.

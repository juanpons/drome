# 20 — a conversation shared with a participant outside drome

The run that areas 10.9 to 10.11 ask for before batch tools closes (OQ-73, issue #276): what the
suite cannot show on one machine. The agora is a service of its own, the binary `agora`, written
to [specs/TOOLS.md](/specs/TOOLS.md). Here it runs **on a second host, with no drome there**; a
Conversation of homelab's drome names it by its `endpoint`; and a **participant that is no drome
at all**, a 70-line script, asks a question in it that a model of homelab's drome answers.

## Files

- [`conversation.yaml`](conversation.yaml): `examples-shared-1`, with `endpoint:
  mcp://127.0.0.1:8790/mcp` and `credential: agora-desktop`, the Secret holding the token of
  drome's participant at that agora. No `outside`: the agora is on the owner's own host.
- [`job.yaml`](job.yaml): `shared-agora-answer`, one agent node on `qwen35-4b-homelab` that joins
  the Conversation, waits for ana's question, answers it with one post, and reports.
- [`ana.py`](ana.py): the other participant. Standard-library Python that speaks MCP to the
  agora with ana's token: `join`, `post`, a `messages` that waits, `post`, and a last `messages`
  from 0. It knows nothing of drome.

## Running it

On the second host, with the `agora` binary of drome's build:

```bash
agora participant add homelab --state ~/ex20/state --admin --vouches > homelab.token
agora participant add ana --state ~/ex20/state > ana.token
agora serve --http 127.0.0.1:8790 --state ~/ex20/state
```

On drome's host, with the agora reachable at the Conversation's `endpoint`:

```bash
drome secret set agora-desktop --stdin < homelab.token
DROME_TOOL_CREDENTIAL="$(cat homelab.token)" drome tool check mcp://127.0.0.1:8790/mcp
drome apply conversation.yaml
```

Then, on the second host, `python3 ana.py http://127.0.0.1:8790/mcp ana.token examples-shared-1`,
and on drome's host `drome apply job.yaml`. Either order works: a question posted before the job
is pushed to the member in its first request.

## Runs

1. [2026-11-24](runs/2026-11-24-first.md): the agora on desktop's WSL distro, homelab's drome
   through an SSH tunnel. ana's question was pushed to the member tagged `[ana]`; the member's
   answer reached her waiting read; her thanks reached the member's wait 55 ms after she posted
   it. Job `j98314badd49b` discharged in 73 s. `drome tool check` passed every rule it reached.
   One finding, a client's first request.

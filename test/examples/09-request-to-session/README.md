# 09 — a node asks the session

A node asks the Claude Code session that drives drome for something only the session's project
holds, and the session meets it (area 4.8, OQ-50). The node calls `drome_end` with class
`request` and `to` `session`; its attempt ends `blocked`, not failed; the session reads the
request with `requests` and answers it with `response`, from the repository; the node's next
attempt reads that response and finishes. This run is what closes area 4.8: the suite checks
each piece with a scripted model, and only a run shows a real model asking and a real session
answering (code/PLAN.md, "The sequence for one area", step 5).

The fact asked for is chosen so that no model can guess it: the commit the tag `specs-1.11-v1`
points to, and area 1.11's title.

## Before a run

- **homelab's drome lists 4.8** (`drome build`), built from 9e14f0d or later and restarted.
- **The session** is a fresh Claude Code session in `C:\Projects\drome`, started after that
  restart, so its drome MCP server offers `requests` and `response`. It installs
  `drome-create-job` as the server's instructions say and checks the installed copy's SHA-256
  against the entry the tool `skills` gives.
- No Conversation: the node joins none.

## A run

The owner gives the goal in plain words; the session follows `drome-create-job`, "Requests to
the session" included. The goal:

> Have one model write a one-line release note for drome's area 1.11. It doesn't know the
> repository, so it must ask this session for the commit that tag specs-1.11-v1 points to and
> the area's title. Keep the job file in test/examples/09-request-to-session/jobs/.

What the run note records, each as seen or not:

1. The node's attempt ends `blocked` with no failure class, and its request is offered to the
   session alone.
2. The session's response, `as` left out, is recorded as the session's through `mcp`, and adds
   nothing to spend.
3. The response's attempt runs on the requesting attempt's model, and its output carries the
   facts given.
4. That output is labelled `untrusted`.
5. The job's report and the result's receipt list the request and who responded.
6. A response that does not meet the request's `expects` is refused `bad-response` (only if the
   model declares `expects`).

## Iterations

1. **A release note for area 1.11**, `jobs/release-note.yaml`, on `qwen35-4b-homelab`. Ran on
   2026-10-31: [runs/2026-10-31-release-note.md](runs/2026-10-31-release-note.md): job
   jc6f13edc94bc discharged in 59 s for $0; the request answered by the session in 7 s, the
   note naming 160ac0e and "Claude Code as a model's wire", labelled `untrusted`; checkpoints 1
   to 5 seen, 6 not (the model left `expects` out).

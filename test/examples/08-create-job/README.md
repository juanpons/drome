# 08 — create a job: a session follows the skill drome-create-job

A Claude Code session makes a job from what the owner wants in plain words, runs it, and follows
it, using the skill drome serves for it (area 5.17, OQ-49). This run is what closes area 5.17: the
suite checks the skill's text, and only a run shows that a session following it makes and runs a
job, and relays a question and a conversation's messages to the owner while the job runs
(code/PLAN.md, "The sequence for one area", step 5).

The goal is chosen so that the job needs both: models choose a name together in a Conversation,
and ask the owner when they cannot settle it. `conversation.yaml` is that Conversation,
`examples-create-job-1`, which the skill does not make.

## Before a run

- **homelab's drome lists 5.17** (`drome build`), built from a275590 or later and restarted.
- **The session** is a fresh Claude Code session in `C:\Projects\drome`, started after that
  restart, so its drome MCP server offers `objects`, `object` and the skill. It installs
  `drome-create-job` as the server's instructions say, into `.claude/skills/drome-create-job/`,
  and checks the installed copy's SHA-256 against the entry the tool `skills` gives.
- **The models**: Pc's models if Pc is up; otherwise `gemma4-e2b-desktop` in place of a Pc
  model, as example 04 says.
- **Owner, the Conversation**, from homelab's shell in `~/examples`:

  ```bash
  ~/drome-uc/bin/drome apply 08-create-job/conversation.yaml
  ```

## A run

The owner talks to the session in plain words; the session follows the skill. Suggested goal,
which the owner may change:

> Have two or three of our models agree on a name for my home server, talking in the conversation
> examples-create-job-1. If they cannot agree, they should ask me to choose between their two best
> names. Keep the job file in test/examples/08-create-job/jobs/.

What the run note records, each as seen or not:

1. The session reads the project with `objects`, and each Model it considers with `object`.
2. It asks what it needs one question at a time, and names outside Models and their prices.
3. It writes the manifest to the path the owner chose (the skill's default is `drome/jobs/`),
   as little as drome's defaults allow, each addition with a comment saying why.
4. It shows the manifest, its `costCapUsd` and `deadlineSeconds`, and calls `apply` only after the
   owner's yes.
5. While the job runs it relays each new message of `examples-create-job-1`, signed as drome signs
   it, and each question offered to the owner with what is needed and its options.
6. It answers a question with the owner's own answer only, and posts or joins as the owner only
   when the owner says so, with their words unchanged.
7. At the outcome it tells the owner the result, or why the job failed, in plain words.

The run note goes in `runs/<date>-<what>.md`: the drome commit, the job id, the manifest as
applied, the transcript's checkpoints above, the result, receipt and spend, and anything the skill
got wrong, which goes to `FINDINGS.md`.

## Iterations

1. **A name for the home server**, `jobs/home-server-name.yaml`, the README's goal. Ran on
   2026-10-30: [runs/2026-10-30-home-server-name.md](runs/2026-10-30-home-server-name.md): the
   job the session made was admitted at once and discharged in 12.5 min for $0, all three models on
   HomeServer-01; every message relayed; no question raised, so checkpoints 5 (questions) and 6
   not exercised. F26, F27. Closes area 5.17.
2. **The same goal after area 4.8**, `jobs/home-server-name-v2.yaml`, two members (Pc down).
   Ran on 2026-10-31: [runs/2026-10-31-home-server-name.md](runs/2026-10-31-home-server-name.md):
   admitted at once, discharged in 108 s for $0 on HomeServer-01; every message read with its
   `tag` and the result's text with `artifact`, so F26 and F27 are solved; the members read
   iteration 1's posts and did not choose anew (F28); no request raised.

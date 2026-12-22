# 11 — schedule a job: a session follows the skill drome-schedule-job

A Claude Code session schedules a job at a time the owner says in plain words, follows its first
firing, pauses and restarts the Schedule, and ends it, using the skill drome serves for it (area
5.18, OQ-52, issue #214). This run is what closes area 5.18: the suite checks the skill's text,
and only a run shows that a session following it does these things (code/PLAN.md, "The sequence
for one area", step 5).

## Before a run

- **homelab's drome lists 5.18** (`drome build`), built from fd1186d or later and restarted.
- **The session** is a fresh Claude Code session in `C:\Projects\drome`, started after that
  restart. It installs `drome-schedule-job` as the MCP server's instructions say, into
  `.claude/skills/drome-schedule-job/`, and checks the installed copy's SHA-256 against the entry
  the tool `skills` gives. It also refreshes `drome-create-job` the same way if its copy differs,
  since the skill may send it there first.
- **The models**: Pc's models if Pc is up; otherwise `gemma4-e2b-desktop` in place of a Pc
  model, as example 04 says. A free model keeps the period cap small.

## A run

The owner talks to the session in plain words; the session follows the skill. Suggested goal,
which the owner may change:

> Every ten minutes, have one of our models give me one practical tip for keeping a home server
> healthy, in one sentence. Keep the files in test/examples/11-schedule-job/.

There is no job file for it yet, so the skill should have the session make it and run it once
with `drome-create-job` before it writes the Schedule. Then, once the first firing's job has an
outcome, the owner asks the session to pause the Schedule, waits past one due time, asks it to
restart it, sees one more firing, and asks it to end the Schedule.

What the run note records, each as seen or not:

1. With no job file, the session makes the job and runs it once with `drome-create-job`, and
   asks the owner to accept its outcome before scheduling it.
2. It asks the owner's time zone, and does not assume it.
3. Before applying, it says the trigger back in words with the next three due times, in the
   owner's zone, and they are right.
4. It shows the job's `costCapUsd`, the firings in a period and a period cap that fits them;
   `overlap` and `missed` are left out unless the owner asks, or each has a comment saying why.
5. It writes the Schedule to the path the owner chose (the skill's default is
   `drome/schedules/`), and calls `apply` only after the owner's yes.
6. It follows the Schedule with `view`, `after` and `wait` to its first firing, and that firing's
   job to its outcome, telling the owner what it delivered.
7. On the owner's words it suspends the Schedule; the due time that passes is recorded skipped,
   and the session says so with its reason.
8. On the owner's words it resumes it, and the next due time fires.
9. Asked to end it, it says first that a cancellation cannot be undone and the name is not used
   again, offers suspension instead, and calls `cancel` only on the owner's explicit yes.

The run note goes in `runs/<date>-<what>.md`: the drome commit, the Schedule's name, the
manifests as applied, the firings with their outcomes and jobs, the transcript's checkpoints
above, the spend, and anything the skill got wrong, which goes to `FINDINGS.md`.

## Iterations

1. **A home-server tip every ten minutes**, `home-server-tip.yaml` and `home-server-tips.yaml`,
   the README's goal. Ran on 2026-11-02:
   [runs/2026-11-02-home-server-tips.md](runs/2026-11-02-home-server-tips.md): the job run once
   first and accepted, the Schedule applied on the owner's yes in Europe/Lisbon, five due times
   (four ran, one skipped while suspended), resumed, then cancelled; $0. Checkpoint 9 partly: the
   owner gave the yes in advance, so the ask-and-offer path was not seen. No findings.

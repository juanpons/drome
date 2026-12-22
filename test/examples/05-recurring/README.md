# 05 — a recurring job

A Schedule (area 5.8) fires a small job again and again with nobody watching: the shape of UC6's
weekly price survey, at the smallest size. Each firing admits a job of its own, named
`<schedule>-<n>`, with its own log (FS-289), and the Schedule keeps every firing, run or not, with
why (FS-293). The session drives it through drome's MCP tools alone, which since areas 5.11 and
5.12 read a Schedule with `view`, wait for its next firing, fire a manual one, suspend, resume and
cancel it (OQ-37, OQ-38).

- `schedule.yaml`: the Schedule `examples-tick-1`, a time trigger every two minutes, UTC, its job
  one node on `qwen35-4b-homelab` asked for a one-sentence tip; `overlap: skip`, a period cap of
  $0.01 an hour.
- `manual.yaml`: the Schedule `examples-manual-1`, a manual trigger only, the same job on
  `gpt-oss-20b-groq`.

A cancelled Schedule's name is used once (FS-484): a later iteration names its Schedules
`examples-tick-2` and `examples-manual-2`.

## A run

All through MCP. "Follow" is `view` with `schedule`, `after` the last firing seen, `wait` 300.

1. **Apply** both files: each `registered`.
2. **The first timed firing**: follow `examples-tick-1` from `after` 0; read the firing's job with
   `view` (`status`, then `result`).
3. **Manual firings**: `fire` `examples-manual-1` twice at once, then again once the first job
   has finished, reading each job: the second is `skipped` for `overlap`, since the first job is
   still running. `fire` on `examples-tick-1` is refused `not-manual`.
4. **A second timed firing**, followed as in step 2.
5. **Suspended across a due time**: `suspend` `examples-tick-1`, follow it: the next firing is
   recorded `skipped` for `suspended` and admits no job.
6. **Resumed**: `resume`, follow: the next due time fires and runs.
7. **Cancelled**: `cancel` with `schedule`, each Schedule: `view` answers `state` `cancelled`
   naming who and when; `fire`, `suspend`, `resume` and a second `cancel` are refused
   `cancelled`, and `apply` of `schedule.yaml` again is refused `cancelled`. One more follow, past
   the next due time, holds no firing.
8. **The history**: every firing's job and result, as a table in the run's note, and `approvals`
   (a person's Schedule needs none; only one the scheduling agent declares does, FS-295).

## What a run shows

- whether the timed firings come on time, each a job of its own, and what the session sees of
  them through `view` alone;
- that a suspension and a cancellation stop firings at once, and that a job admitted before them
  runs to its outcome;
- what each refusal says.

## Iterations

1. **Timed and manual**, `schedule.yaml` and `manual.yaml`. Ran on 2026-10-26:
   [runs/2026-10-26-first.md](runs/2026-10-26-first.md): four timed firings (three ran, one
   skipped while suspended) and three manual (two ran, one skipped for overlap), every job
   accepted; each refusal after the cancel as specified. The jobs first left out what drome's
   defaults give, and were refused (FINDINGS.md F11).

2. **Defaults, a finished job's view, and a suspended job**, once areas 5.13 and 5.14 were built
   (homelab's drome from bd66698): `schedule-2.yaml` and `manual-2.yaml`, `examples-tick-2` and
   `examples-manual-2`, their jobs leaving out what drome's defaults give. From a session started
   after homelab's drome was last restarted, whose `suspend` and `resume` take `job` and
   `deadlineSeconds`. The run is iteration 1's steps, and also:
   - **apply** registers both with no `instructions`, `output`, `accepts` or `result`, and each
     firing's job's admission records the defaults it took (F11 fixed);
   - **a job suspended**: `suspend` a timed firing's job while it runs, then `resume` it: it
     finishes, its state and status name `suspended` meanwhile, and its report counts the time
     as waiting; and `suspend` one with `deadlineSeconds`, its new deadline shown;
   - **a cancelled job's `result`**: `cancel` a firing's job, then `view` it: `result` answers
     `cancelled` with who and when, not `not-finished`;
   - **following a finished job** from homelab's CLI, `drome view <job> --show status --follow` on
     a discharged job: one message, `ended` `completed`, text "completed".

   Ran on 2026-10-26: [runs/2026-10-26-defaults.md](runs/2026-10-26-defaults.md): both registered
   without the four (F11 fixed); five timed firings (four ran, one skipped while suspended) and
   three manual (two ran, one skipped for overlap); a job suspended while its only node ran was
   discharged still suspended (a question for the owner); deadlines set by `suspend` and
   `resume`; a cancelled job's `result` and the follows as specified. F12, a `-0.0` in a report.

3. **A history**, closer to UC6: each firing reads what earlier firings found and adds to it
   (area 7.1). `tips.yaml`, the Dataset `examples-tips`, declared public and trusted, seeded with
   `tip-0.txt` by the owner's import; `schedule-3.yaml`, the Schedule `examples-tick-3`, every five
   minutes (version 2), whose job has two nodes on `qwen35-4b-homelab`: `tip` reads every tip in the Dataset
   and writes one that none of them says; `record`, an effect node declaring `appendsTo:
   examples-tips`, adds it with `drome_append`, shown to its model alone (OQ-23). The run:
   1. **Apply** `tips.yaml`; **import** `tip-0.txt` as `ubuntu` on homelab (version 1):

      ```bash
      curl -s --unix-socket /run/drome/api.sock -X POST --data-binary @tip-0.txt http://drome/v0/datasets/examples-tips/items
      ```

   2. **Apply** `schedule-3.yaml`, and follow four timed firings, reading each job: its `admitted`
      record's `datasetVersions` (the version it read, FS-323), `tip`'s output, `record`'s
      `drome_append` call and its settlement `{dataset, version, items}`.
   3. **The Dataset** after each: `GET /v0/datasets/examples-tips` (each version, `by` the
      import or the append's job, node, attempt and call), and each item's labels
      (`/items/<n>`).
   4. **Cancel** the Schedule; the note keeps the history as a table: version, item, tip, job.

   What it shows: whether each job reads exactly the versions before it and no later one, each
   append makes one version, an appended item's labels are its attempt's (FS-322), and whether a
   4B model calls `drome_append` as asked; and whether the tips stop repeating each other once
   they can read each other.

   Ran on 2026-10-28: [runs/2026-10-28-history.md](runs/2026-10-28-history.md): version 1's
   `maxTokens` 400 left no room to answer (two firings abandoned); version 2's three firings each
   read the version before and appended a new tip, versions 2 to 4, and the last also appended
   "done" (version 5); each job discharged before its effect node ran (F24).

4. **After area 5.16**: the same job from a manual Schedule, `examples-tips-manual-1`, fired once.
   Ran on 2026-10-28: [runs/2026-10-28-after-result.md](runs/2026-10-28-after-result.md): the job
   discharged after `record` appended version 6 and ended; F24 seen fixed.

Each run leaves `runs/<date>-<what>.md`; anything wrong goes to [FINDINGS.md](../FINDINGS.md).

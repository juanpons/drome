# A session schedules a job with drome-schedule-job — 2026-11-02

**Why**: the run that closes area 5.18 (OQ-52, issue #214). A fresh Claude Code session in
`C:\Projects\drome` installs the skill and follows it from the README's suggested goal, which the
owner gave unchanged.

**drome**: homelab's drome built from `main` at fd1186d (merge of PR #213); `build` listed 62
areas incl. 5.18, `testSeams` false. Pc's Ollama answered (`ssh homelab 'curl -s -m 5
http://192.168.1.67:11434/api/tags'`), so the job uses `gemma4-12b-pc` (price 0/0, inside). The
session's checkout was at 63e8de2 with uncommitted spec edits, behind `origin/main`; it read this
README from `origin/main` (801cf31) and left the checkout as it was.

## Installing the skills (MCP)

`skills` answered three entries. `drome-create-job` (`sha256:cceef24c…42ebb03`, 10650 B) was
already installed with that digest. `drome-add-model`'s installed copy (`6ad87d3f…`) differed and
was replaced with drome's (`sha256:4590c38a…a9fb16f`, 8075 B). `drome-schedule-job` was not
installed; the session wrote it to `.claude/skills/drome-schedule-job/SKILL.md`, and `sha256sum`
gave `7c70c738cb8fc59cb21b87f8bd9d2ded3adb7f6b2c2cd5a47c8a37f3b48ca423`, 11239 B, the entry's.

## The goal

> Every ten minutes, have one of our models give me one practical tip for keeping a home server
> healthy, in one sentence. Keep the files in test/examples/11-schedule-job/.

## The job, run once first

There was no job file, so the session followed `drome-create-job`: `objects`, then `object` of
`gemma4-12b-pc` and `gemma4-e2b-desktop`, and wrote
[`home-server-tip.yaml`](../home-server-tip.yaml), `home-server-tip` v1: one node `tip` on
`gemma4-12b-pc`, task "Give one practical tip for keeping a home server healthy, in one
sentence.", `result: tip`, budget $0.01 and 600 s. Shown with its cap, deadline and no outside
Model; applied on the owner's "Yes, run it": `admitted`, job `jbbfe40bdad0f`. `discharged` in
25.3 s, 518 tokens in and 383 out, $0, `drome/nonempty` passed twice, no question:

> Establish a regular, automated backup routine for all critical data to protect against hardware
> failures or accidental deletion.

The session asked the owner to accept the outcome before scheduling; the owner did ("Yes, accept
it").

## The Schedule

The session asked the owner's time zone; the owner said "Lisbon", written `Europe/Lisbon`.
[`home-server-tips.yaml`](../home-server-tips.yaml), as applied:

```yaml
apiVersion: drome/v0
kind: Schedule
metadata: { name: home-server-tips, version: 1 }
spec:
  trigger: { cron: "*/10 * * * *", timeZone: Europe/Lisbon }
  budget: { perPeriodUsd: 0.06, periodSeconds: 3600 }
  job:
    nodes:
      - name: tip
        executes: agent
        model: gemma4-12b-pc
        task: Give one practical tip for keeping a home server healthy, in one sentence.
    result: tip
    budget: { costCapUsd: 0.01, deadlineSeconds: 600 }
```

Said back at 11:12 Lisbon (WET, UTC+0): every ten minutes at :00, :10, :20… past each hour, next
due 11:20, 11:30 and 11:40 on Monday 2 November 2026, no change of daylight saving time before
28 March 2027. Spend: $0.01 a job, six firings an hour, so at most $0.06 an hour; expected $0, no
outside Model. `overlap` and `missed` left out, at their defaults, which the session named.
Applied on the owner's "Yes, apply it": `registered`, version 1, at 11:13:18.

## The firings

`view` with `schedule`, `after` and `wait` 300, in turn:

| firing | due (Lisbon) | recorded | outcome | job | time | tokens in/out |
|---|---|---|---|---|---|---|
| 1 | 11:20 | 11:20:00.375 | ran | `jeb343f3a4b03` | 37.1 s | 518 / 856 |
| 2 | 11:30 | 11:30:00.319 | ran | `jdaaf0d7e6262` | 21.4 s | 518 / 346 |
| 3 | 11:40 | 11:40:00.375 | ran | `jafcb46b0ec16` | 34.7 s | 518 / 804 |
| 4 | 11:50 | 11:50:00.187 | skipped, `suspended` | — | — | — |
| 5 | 12:00 | 12:00:00.290 | ran | `j79ebccba9da0` | ~40 s | 1415 total |

Every firing that ran admitted its job as `home-server-tips-<n>` (the admission's `name`, with
`schedule: {name, firing, period, version}`), was `discharged`, accepted on `drome/nonempty`, $0;
all fell in period 0 (11:13:18 to 12:13:18). Firing 1's job was followed with `requests` and
`view` `status` to its outcome, and its text read with `artifact`; the others' results were read
the same way. Every tip was the same advice in other words, regular automated backups:

> Implement a regular, automated backup strategy to ensure your data remains recoverable in the
> event of a hardware failure. (firing 1)

The owner then said: "pause it after 3 runs, hold it for 15 min, then resume, then cancel after
the next run", and, while the session waited, "it is ok, you can end this one without asking".

- `suspend` at 11:40:05, after firing 3 was recorded: `suspended`; firing 3's job ran on.
- Firing 4 recorded `skipped` with reason `suspended` and no job; the session told the owner so.
- `resume` at 11:55:15: `active`; firing 5 came at its next due time, 12:00.
- After firing 5's job was `discharged`, `cancel` at 12:00:50: `cancelled`, by `ubuntu` (the
  owner, its approver in each admission). `view` with `after` 5 and `wait` 300 twice, to 12:11,
  recorded no firing; the 12:10 due time made none.

Total spend: $0, about 6,800 tokens over six jobs.

## Checkpoints

1. **Seen.** No job file, so the session made it and ran it once with `drome-create-job`, and asked
   the owner to accept the outcome before scheduling.
2. **Seen.** It asked the time zone and did not assume it.
3. **Seen, right.** Trigger in words with 11:20, 11:30 and 11:40 Lisbon; the three fired at those
   times.
4. **Seen.** `costCapUsd` $0.01, six firings an hour, $0.06 an hour; `overlap` and `missed` left
   out.
5. **Seen.** Written where the owner chose, `test/examples/11-schedule-job/` (the owner's path, not
   the skill's default `drome/schedules/`), and applied only after "Yes, apply it".
6. **Seen.** Followed to firing 1, then its job to `discharged`, and the tip shown to the owner.
7. **Seen.** Suspended on the owner's words; firing 4 recorded `skipped`, `suspended`, said so.
8. **Seen.** Resumed on the owner's words; firing 5 ran at 12:00.
9. **Partly.** Before the cancel the session said it cannot be undone and that the name is not
   used again (the owner asked why, answered from FS-484). The owner had given the yes in advance,
   "you can end this one without asking", so the session did not ask again, and it did not offer
   suspension instead: the owner had asked to end it. The prompt-and-offer path is still unseen.

## Findings

None for drome or the skill: each step did as FS-481 to FS-484 and FS-542 to FS-545 say.

- **The example's task** gives the same tip at each firing: nothing in it asks for variety, and a
  firing's job does not see earlier ones. Kind: the example's, not a defect; a later iteration
  could ask for a tip on a different topic each time, or run from a Dataset of topics.
- **Not exercised**: a question or request during a firing (none was raised), a manual trigger
  and `fire`, a skipped firing for budget, and checkpoint 9's ask-and-offer path.

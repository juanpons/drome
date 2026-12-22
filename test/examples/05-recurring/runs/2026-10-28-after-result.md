# A history, after area 5.16 — 2026-10-28

**Why**: to see F24 fixed: a job is discharged only once its effect node after the result has
ended (area 5.16, FS-507, issue #192).

**drome**: `main` at bc83f9e on homelab, 58 areas (area 5.16 and fixes-7).

## The run

A Schedule `examples-tips-manual-1` v1, a manual trigger, and iteration 3's job (`tip` reading
`examples-tips`, `record` appending, `result: tip`, version 2's token limits). `examples-tick-3`
is cancelled and its name used once (FS-484). `fire` at 23:05:19 UTC: firing 1, job
`j66c9b59793cd`, pinned to the Dataset's version 5.

| seq | At | What |
|---|---|---|
| 4 | 23:05:19 | `tip` ready, the five items of version 5 |
| 25 | 23:05:58 | `tip` ended `success`: "Install an uninterruptible power supply (UPS) to protect against sudden power loss and ensure graceful shutdowns during outages." |
| 29, 31 | 23:05:58 | `record` ready, its attempt started |
| 39–41 | | `drome_append`, version 6, item 6 |
| 113 | 23:07:36 | `record` ended `success` |
| 116 | 23:07:36 | job `discharged` |

In iteration 3 the job was discharged at `tip`'s acceptance, before `record` started. **F24 seen
fixed**: the decision came first, and the discharge waited for `record`.

## What it showed

- The tip was new to the five before it.
- After appending, Qwen3.5-4B called `drome_read` six times with `"6"`, the item number, as a
  reference: each refused `not-readable`, rightly, since a reference is a digest. It then answered
  "done". The model's confusion, not drome's; it cost 98 s of the job's 137 s.

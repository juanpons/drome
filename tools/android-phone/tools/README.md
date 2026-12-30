# tools — what judges android-phone, and the briefs of those who build it

The lock is drome's, `check_lock.py` of its `tools/python/specs/`, which keeps this folder from
`drome-coder` as it did here (drome's FS-1005).

Everything here is covered by the lock ([METHOD.md](/tools/android-phone/METHOD.md)): the implementing session
cannot change it.

## tools/specs — the checks

Taken from drome's `tools/python/specs/`, cut to what android-phone has. They need the packages of
`tools/specs/requirements.txt`.

| Script | Does | Run |
|---|---|---|
| `check_specs.py` | numbering without gaps, citations that exist, a Verify and a scenario for every FS, each Scenarios line equal to the tags | every push |
| `check_gherkin.py` | the Gherkin parses; placeholders and Examples columns match | every push |
| `regen_features.py` | copies a part's Gherkin into `test/features/`; `--check` fails if a file differs | by the tester; `--check` on every push |
| `check_coverage.py` | a behave report as a result per FS, with `test/GATE` applied | every push, once there is code |
| `drome_bin.py` | prints the pinned drome's path, after checking its digest against `tools/drome.pin` | before BS-1, in CI and by a session |

## tools/claude — the role sessions

- **`test-session.md`** and **`implement-session.md`** are the briefs. The coordinating session
  starts a session, in drome's clone for that role, with the line each brief quotes, naming the
  batch, the approved tag, the scenarios and the coordinating session.
- **`tester.json`** and **`implementer.json`** are each session's early stop, copied to the clone's
  `.claude/settings.local.json` before it starts, in place of drome's own. Their paths begin with
  `/`, the clone's root: `Edit(tools/**)`, with none, would refuse this whole folder. For the same
  reason, copy the file, and do not pass it with `--settings`, which reads `/` as the file's own
  folder. They are not what holds: the lock is on the account, checked on every pull request.

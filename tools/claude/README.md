# tools/claude — settings for the sessions that build drome

**`test-session.md`** is the brief for an area's test session, steps 1 and 2 of
[code/PLAN.md](/code/PLAN.md): what to read, the account and branch, what to build under `test/`,
when step 2 is done, and when to stop and ask. Start the session with it and the approved tag.
The coordinating session starts both roles' sessions (code/PLAN.md, "Role sessions are nested
sessions").

**`implement-session.md`** is the brief for an area's implementing session, step 3 of
[code/PLAN.md](/code/PLAN.md): what to read, the account, branch and settings, what to build
under `code/`, BS-1 end to end first, how to run the tests on drome-ci, when to stop and ask, and
when step 3 is done.

**`parallel-scenarios.md`** is a one-off brief for a test session: run the behaviour suite's
scenarios in parallel with the same results, after finding what scenarios share.

**`implementer.json`** is the implementing session's early stop ([code/PLAN.md](/code/PLAN.md),
"One account per role"): it refuses edits to `test/`, `specs/`, `tools/`, `.gitea/` and `.claude/`, so 
the session stops before it wastes work on something the lock would reject. It also allows reading
`specs/` without a prompt, since the brief requires reading the specs and a session's automatic
check once refused it (area 2.1, 2026-09-26); editing them stays refused. For the same reason it
allows the git commands the brief's checks use — `status`, `diff`, `log`, `show` — and `switch`,
to make and move between its own branches (area 2.2, 2026-09-26); and `grep`, `rg` and `wc`, to
search the specs and the code, after the automatic check refused such searches in areas 2.3 to
2.5 (2026-09-27); and `ls`, `cat`, `head` and `tail`, to read `test/` and `code/`, after it
refused those reads to the coder of area 3.2 (2026-09-27). A command combining several of them
needs each allowed. It also allows what the brief prescribes for the branch and for drome-ci — 
`git merge`, `git archive`, and Windows OpenSSH to `drome-ci-coder`, where the account has no sudo 
— after the automatic check refused both to the coder of area 3.2's follow-up (2026-09-28).
Start the session from the root of its `drome-coder` clone, since the paths are relative to 
where it runs:

```bash
claude --settings tools/claude/implementer.json
```

In the Claude app, which takes no flags, copy it to the clone's `.claude/settings.local.json`
before starting the session; `.gitignore` keeps that file out of commits. The rules refuse edits
to `.claude/` too, so the session cannot lift them.

**`tester.json`** is the test session's: it allows Windows OpenSSH to `drome-ci-tester`, where the
account has no sudo, so the session can run its tests and stop its own leftover test processes
without a prompt (the brief's "Authorisations", 2026-10-20), and refuses edits outside `test/`,
`.claude/` included. Copy it to the `drome-tester` clone's `.claude/settings.local.json` the same
way.

It is not what holds. The lock is on the account: `check_lock.py` fails any pull request from
`drome-coder` that touches those folders, and this file sits in `tools/`, under the same lock.

## A tool's sessions

`academia` and `android-phone` have briefs and settings of their own, in
`tools/<name>/tools/claude/`. Their sessions use the same accounts and the same two clones, one
session at a time in each. **Before a session starts, copy to the clone's
`.claude/settings.local.json` the file of what it will work on**: drome's from here, or the tool's.
drome's refuse all of `tools/`, and a tool's refuse `code/` and drome's `test/`. `windows-pc` and
`jumping-sumo` have no role sessions.

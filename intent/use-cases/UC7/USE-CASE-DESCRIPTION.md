# UC7 — drome builds agora as a standalone tool

**The owner's scenario, 2026-11-06.** It replaces the first UC7 (2026-09-17, "drome 1.0 is used to build drome 2.0"), which the owner judged too ambitious. How drome would handle it is in [DROME-FIT.md](DROME-FIT.md).

The owner wants **agora as a standalone tool**: conversations between **any agent sessions**,
several Claude Code or Codex sessions for instance, and people, with **no drome job** involved.
Sessions join a conversation, post, wait for the others and read what was said. The tool is
**an MCP server** a harness starts.

- **drome builds it, end to end.** The owner gives a **one-paragraph goal**. drome derives
  everything else, intent, specs, tests and code, and the owner **accepts or rejects** the
  result.
- **From scratch.** The job uses **nothing of drome's own agora**, neither its specs nor its code.
- **Done when** the tool **passes its own tests** and **two different harness sessions and the
  owner hold a conversation** through it. That conversation is fixed by the owner before the
  run; the job cannot write or weaken it.
- **What comes out.** Once the owner accepts, the code, specs and tests go to **a new
  repository** on the owner's Gitea.

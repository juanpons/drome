---
type: Reference
title: Anthropic's AI-native SDLC playbook — a loop of committed artifacts
description: Anthropic's playbook as the second SDLC source drome's method follows, beside Google's series — the bottleneck moving to the human-speed stages around the build, six stages run as a loop, an artifact committed at the end of each stage that starts the next, humans at the gates, advisory skills backed by deterministic hooks, a session that checks its own work and cannot weaken the check, evals of the agent's configuration, review in both directions, an agent that acts up to the production gate and not past it, deterministic detection that restarts the loop, and the limits of the evidence.
tags: [method, sdd, workflow, traceability, guardrails, review, approval]
status: stable
generated: { by: claude-fable-5-2, at: 2026-12-03T00:00:00Z }
verified: { by: owner, at: 2026-12-03T00:00:00Z }
sources:
  - id: pb-intro
    resource: raw/anthropic-sdlc/ai-native-sdlc-playbook.md
    author: org:Anthropic
  - id: pb-plays
    resource: raw/anthropic-sdlc/ai-native-sdlc-playbook.md
    author: org:Anthropic
  - id: pb-plan
    resource: raw/anthropic-sdlc/ai-native-sdlc-playbook.md
    author: org:Anthropic
  - id: pb-design
    resource: raw/anthropic-sdlc/ai-native-sdlc-playbook.md
    author: org:Anthropic
  - id: pb-build
    resource: raw/anthropic-sdlc/ai-native-sdlc-playbook.md
    author: org:Anthropic
  - id: pb-test
    resource: raw/anthropic-sdlc/ai-native-sdlc-playbook.md
    author: org:Anthropic
  - id: pb-deploy
    resource: raw/anthropic-sdlc/ai-native-sdlc-playbook.md
    author: org:Anthropic
  - id: pb-maintain
    resource: raw/anthropic-sdlc/ai-native-sdlc-playbook.md
    author: org:Anthropic
---

# Anthropic's AI-native SDLC playbook — a loop of committed artifacts

*The AI-Native SDLC Playbook* (Louis Claxton, Anthropic, 54 pages) describes how a software
team's whole lifecycle changes once agents write most of the code. It is held beside
[Google's agentic SDLC series](/context/problems/index.md) as the second source drome's own
method follows.

It is a practitioner's guide, not a study. It says it consolidates the practice of
Anthropic's Applied AI team with its customers, and every play is written for Claude Code
and the products around it. It reports no measurements. What follows is therefore what the
playbook *recommends*; see [Limits](#limits).

## The bottleneck moves

The traditional lifecycle was built for an era in which writing code was the slowest and
most expensive stage, and its controls assume a person performs every step. When the build
runs at agent speed, the playbook names three consequences:[^pb-intro]

- **The bottleneck moves** to the stages either side of the build — planning, review and
  test, deployment — which still run at human speed.
- **The controls stop matching reality.** Reading every line made sense when a person had
  written it; it cannot keep up once agents write most of the diff.
- **Governance costs rise**, because exceptions still go through committees that meet weekly
  or monthly.

Its example is security review: a team sized for human output either lets the queue build or
lets code ship under-reviewed, and a regulated organisation can accept neither.

This is the same observation as
[verification is the bottleneck](/context/problems/verification-bottleneck.md), made from
the organisation's side.

## Six stages, run as a loop

The stages are the familiar six — plan, design, build, test, deploy, maintain — but the line
becomes a loop with humans "above the loop instigating, directing and governing". The
playbook's own summary of each shift:[^pb-intro]

| Stage | Traditional | AI-native |
|---|---|---|
| Plan | Requirements gathered by committee and written up by hand | The agent captures the originator's idea as `intent.md`, readable by people and actionable by machines |
| Design | A spec written by analysts, then parsed by designers | Requirements and design in one session with an agent, constrained by standards encoded as skills |
| Build | Tests and code handwritten, documentation afterwards | Tests and code generated; institutional knowledge kept as versioned files the agent reads |
| Test | QA gates at stage boundaries | Continuous evals woven through implementation |
| Deploy | People review every line; governance in review cycles | Layers of agentic review, human review kept for regulated and critical code, hooks as approval gates |
| Maintain | People watch production | Agents watch; a breached control band is diagnosed and written back as a new `intent.md` |

The plays are modular. Each names its prerequisites, and a dependency graph gives the order
in which to adopt them, which is not the order of the stages.[^pb-plays]

## Each stage ends in a committed artifact

"The thread running through" the AI-native column is the committed artifact: each stage ends
by writing one to version control, and the next stage begins by reading it.[^pb-intro]

| Stage ends with | What it holds |
|---|---|
| `intent.md` | What is wanted, why and under which constraints, in the originator's own terms, with open questions |
| `spec.md` | Requirements and design, with areas of concern flagged |
| `plan.md` | The files that change, the order of the work, the risks and the tests that prove it |
| The diff and its tests | The change itself |
| The pull request | The review findings, the fixes and the approval |
| The incident record | What production showed, re-entering as the next `intent.md` |

Three properties are claimed for this chain.

- **It is the audit trail.** The chain of commits records "who asked for what, what the
  agent produced, and who approved it".[^pb-intro]
- **Each commit triggers the next stage.** An accepted `intent.md` triggers the design pass,
  an approved `spec.md` triggers planning, a merged pull request triggers the pipeline, and
  a breach in production writes the next `intent.md`. Teams start by prompting each step by
  hand and end with a loop in which each accepted artifact fires the next
  gate.[^pb-plays]
- **Early artifacts are Markdown** because a product owner and an agent can both read and act
  on the same file; from the build onward the artifact is code and its records.[^pb-intro]

The intent is captured once, by the person who had the idea, so that what reaches
engineering is not "several steps removed from what the originator meant".[^pb-plan] The
`intent.md` and `spec.md` pair "records what was asked for and what was decided".[^pb-design]
When the implementation departs from the plan, `plan.md` is updated in the same commit, and
review later checks the diff against it.[^pb-build]

Where another system already holds a record that auditors accept — a ticket tracker, a
requirements tool — the playbook asks that one system be named the source of truth for each
artifact, with everything else holding a copy or a link. Linking each record to the commit
of the Markdown file is its minimum bar.[^pb-build]

How this chain compares with drome's own layers is in
[Context, intent, specs](/context/context-intent-specs.md).

## People at the gates

"Humans remain accountable for every decision that requires judgment"; what changes is which
artifact they read.[^pb-intro] Each play names who approves:

- The product owner reviews and corrects an agent-written `intent.md` before it is
  committed, and accepts or closes it.[^pb-plan]
- The product owner reviews the spec but does not write it, resolves each flagged concern
  with the owner of the policy concerned, and decides whether it goes to build: "A human
  team mate always makes this call".[^pb-design]
- An engineer accepts the plan before any code is written, when changing course "is still a
  matter of editing a document"; higher-risk changes go to a technical lead.[^pb-build]
- A code owner approves the pull request. Review findings neither approve nor block on their
  own.[^pb-deploy]
- A named release manager authorises a production deployment.[^pb-deploy]

Attention concentrates at the gates, "reviewing what the agent flagged rather than starting
each stage from scratch".[^pb-plays]

## Advisory controls, and the deterministic layer behind them

The playbook separates two kinds of control.[^pb-build]

- **A skill is advisory.** It encodes a policy as instructions the agent loads when a task
  matches. "It makes Claude likely to apply the policy while the code is written, and nothing
  forces a session to comply with it."
- **A hook is deterministic.** It is a script that runs before or after an action and can
  allow, block or ask. "The skill makes violations rare and the hook makes them close to
  impossible."

A policy that must always hold needs the second behind the first. During the build, hooks
block edits to protected paths, run formatters and keep credentials out of the diff; they
must be fast, and heavier checks belong at the commit or the pull request. A hook that asks
a person belongs at deployment, because an approval prompt during the build "puts a person
back on the critical path of all the sessions running in parallel".[^pb-build] A hook that
blocks should say why, and how to get approval.[^pb-deploy]

Controls an organisation will not negotiate go in managed settings that engineers cannot
switch off. The playbook's worked example for a regulated enterprise makes three points
about layering:[^pb-deploy]

- A tool-level deny on fetching web pages "doesn't stop a shell command reaching the
  network"; an allowlist of domains enforced by the operating system's sandbox does.
- Deny rules on the agent's file tools do not stop a sandboxed shell command from reading
  credential files; a separate rule denies those reads and strips named secrets from the
  environment.
- The sandbox is a gate, not a preference: the agent refuses to start when the sandbox
  cannot initialise, and a command that fails inside it cannot be retried outside.

It adds: "Every deny trades against capability". These are the playbook's version of
[prose guardrails](/context/problems/prose-guardrails.md) and
[ambient authority](/context/problems/ambient-authority.md).

The standing instructions file is treated the same way as code: versioned, reviewed by code
owners, kept under a page because all of it is read at the start of every session, and
corrected whenever the agent makes the same mistake twice.[^pb-build]

## A session checks its own work, and cannot weaken the check

"Always give Claude a way to verify its own work" — tests, a build, a screenshot compared
with a mock — so that what reaches the engineer has already passed.[^pb-test] The target is
stated in a form the agent can check without asking. Verification is part of "done": run
the checks before reporting, and show the output, so that the evidence "comes from the
toolchain".

Two refinements matter for a system that runs checks.

- **A fresh context for the final verdict.** The feedback loop runs throughout the task; a
  separate verifier, started once the session believes it is finished, gives a verdict "not
  colored by the assumptions that produced the code". The example verifier is told to report
  only and fix nothing.[^pb-test][^pb-build]
- **The check is protected from the agent it judges.** The rule: "an agent fixing code must not be able
  to weaken the check on that code". For a bug, the failing test is written and committed
  first, and the fix must pass it without editing it, a hook blocking edits to test files
  during the fix. "A test that existed before the fix, and that the agent couldn't rewrite,
  is proof the bug is gone."[^pb-test]

## Evals of the agent's configuration

Evals are "the AI-native equivalent of stage-gate QA", and what they test is the
configuration that steers the agent as much as the code it writes.[^pb-test]

- The suite is 20 to 50 real tasks from recent work, each with its accepted outcome and the
  checks that define acceptable.
- It runs on a schedule and on any change to the standing instructions, skills or hooks; a
  change that lowers the pass rate is reviewed before it merges.
- It runs when a model is swapped or a prompt rewritten.
- Every production incident becomes an eval and stays in the suite.
- The suite is "live": as models improve, "cases that once discriminated stop doing so", and
  new ones must come from monitoring.

See [evaluating agents](/context/evaluating-agents.md).

## Review in both directions

The agent reviews incoming pull requests against a written review policy, and addresses
review comments on its own.[^pb-deploy] The policy file divides review into passes — bugs,
security, compliance with `spec.md`, `plan.md` and design principles — and defines what
counts as important, capping minor findings. People then judge "whether the change does what
the plan intended and whether the risk is acceptable".

"Separation of duties is preserved, because the agent that wrote the code has no way to
approve it." A finding made twice becomes a correction in the standing instructions, so that
the next review catches it.[^pb-deploy]

## Up to the production gate, and not past it

"The agent may act up to the production gate, and cannot pass it."[^pb-deploy] The controls
that enforce this:

- Anything the agent writes arrives as a pull request; it has no route to the main branch.
- Agent jobs run in containers under a network policy, with short-lived scoped tokens and no
  production credentials by default.
- Deploy, status and rollback are exposed as tools scoped per environment, so the agent's
  deployment powers are "an allowlist rather than a shell script with credentials".
- Autonomy is tiered by environment: free in development, prepared by the agent and
  authorised by a person in production.
- Each non-interactive run acts under the agent's own identity, so the log separates what the
  agent did from what the person who triggered it did.
- Rollback is "the most rehearsed path in the pipeline", one command proven in staging before
  the agent ever needs it.

In the build stage, running without a prompt per edit becomes the default for routine work
only as these guardrails mature, and review moves from watching actions to reading artifacts
after longer autonomous sessions.[^pb-build]

## Closing the loop

In the last stage a trigger starts the agent with no person in the path.[^pb-maintain]

- **Detection stays deterministic.** A versioned, unit-tested script watches one metric
  against a rolling baseline, "with no model involved".
- **The tier sets what the agent may do.** In the example, at one standard deviation the
  script logs; at two it invokes the agent read-only to diagnose; at three the agent may act,
  but only by opening a pull request into the review gate or triggering a runbook approved in
  advance.
- **The finding re-enters as `intent.md`**, in the same format as a person's idea, and goes
  through the stages like anything else. A person triages the queue; dismissals tune the
  bands.
- **Between stages an independent confidence gate** — a deterministic check or an adversarial
  reviewing agent — decides whether the previous stage's output continues or is escalated to
  a person.
- **A shipped fix adds an eval** for the incident.

Work can also arrive through a team's chat channel, where the agent is a member under its
own identity, a person authorises the action in the thread, and the post-mortem is written
to a versioned lessons file that later investigations read.[^pb-maintain]

## Parallel work

One engineer runs several sessions, each on its own task in its own working copy; sessions
that share files run one after another. A helper inside a session has its own context and
tool limits. The stated ceiling is review: "how many streams one person can review
properly".[^pb-build]

## How it proposes to measure itself

Every play names a leading and a lagging indicator, almost all read from records the process
already keeps — commit timestamps, pull-request history, the incident tracker, the agent's
telemetry. Examples: the time from an `intent.md` commit to its `spec.md`; `spec.md` commits
dated after the first `plan.md`, as a count of requirements rework; first-pass CI success
for agent-written changes; the share of pipeline failures triaged without a person; the time
from a band breach to an `intent.md` in the queue.[^pb-plan][^pb-design][^pb-test][^pb-deploy][^pb-maintain]

It gives no values for any of them.

## Limits

- **No measurements.** The claims about speed — "Hours, not weeks" — are expectations, not
  results. No study, customer or number is cited.
- **A vendor's guide to its own product.** Every play is expressed in one product's features,
  some of them marked beta or research preview. What transfers is the structure, not the
  commands.
- **Written for large, regulated organisations** with product owners, policy owners, release
  managers and platform teams. It does not discuss a team of one.
- **It starts at intent.** There is no stage that gathers what others have found before the
  intent is written, and the `intent.md` is one change's, not a product's.
- **One figure is lost.** The play dependency graph is a drawing; the stored text has only
  its caption, so the adoption order it gives is not recorded here.

[^pb-intro]: Claxton, *The AI-Native SDLC Playbook* (Anthropic, 2026) — chapter 1, "Code is no
    longer the bottleneck": "What is an AI-native SDLC?"; "The shifts".
[^pb-plays]: Claxton, *The AI-Native SDLC Playbook* — chapter 2, "Plays".
[^pb-plan]: Claxton, *The AI-Native SDLC Playbook* — "Stage 1 — Plan": "Capture as intent.md".
[^pb-design]: Claxton, *The AI-Native SDLC Playbook* — "Stage 2 — Design": "Requirements and
    design".
[^pb-build]: Claxton, *The AI-Native SDLC Playbook* — "Stage 3 — Build": "Claude Code plan mode
    as the default starting point"; "Claude Code on auto mode"; the sidebar "Legacy systems and
    the source of truth"; "The CLAUDE.md"; "Skills as institutional knowledge"; "Hooks as
    build-time guardrails"; "Parallel sessions and subagents".
[^pb-test]: Claxton, *The AI-Native SDLC Playbook* — "Stage 4 — Test": "Give Claude a feedback
    loop"; "Continuous evals in CI".
[^pb-deploy]: Claxton, *The AI-Native SDLC Playbook* — "Stage 5 — Deploy": "AI in the PR review
    loop"; "Hooks as approval gates" and its worked example "Managed settings for a regulated
    enterprise"; "CI/CD integration and deployment".
[^pb-maintain]: Claxton, *The AI-Native SDLC Playbook* — "Stage 6 — Maintain": "Maintenance and
    closing the loop"; "Closing the loop"; "Claude on call with Claude Tag".

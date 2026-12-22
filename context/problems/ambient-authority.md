---
type: Problem
title: Generated code runs with its author's authority
description: Agents execute code they just invented using the developer's own privileges, on the developer's machine, against a supply chain where models invent package names and attackers pre-register them.
tags: [security, isolation, supply-chain, authority]
status: stable
generated: { by: claude-opus-5, at: 2026-09-10T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: day-4
    resource: raw/google-sdlc/Day_4_v3.md
  - id: day-5
    resource: raw/google-sdlc/Day_5_v3.md
  - id: playbook
    resource: raw/anthropic-sdlc/ai-native-sdlc-playbook.md
    author: org:Anthropic
---

# Generated code runs with its author's authority

Vibe-coded agents rarely write correct code first time. The normal loop is: write a script,
run it, read the error, rewrite. That means **executing code nobody has read**, repeatedly,
by design.[^day-4]

By default it executes with whatever the developer has: their credentials, their filesystem,
their network. The blast radius of a bad generation is the machine it runs on.

## Three compounding vectors

- **Ambient authority.** An agent acting on a vague instruction inherits the developer's
  full privileges. The Confused Deputy problem follows directly: a prompt injection hidden
  in a repository or a pasted forum post turns an over-privileged agent into the attacker's
  hands.[^day-4]
- **Hallucinated dependencies.** Models invent package names; attackers monitor for the
  common ones and pre-publish malware under exactly those names — *slopsquatting*. Because
  agents alter dependency graphs without confirmation, one hallucination pulls malware into
  the build.[^day-4]
- **Non-deterministic egress.** Outbound traffic is driven by tools the agent invented this
  minute, so it cannot be predicted, and a domain allowlist cannot protect against an
  injection hidden inside an allowed page.[^day-4]

## A rule on the tool is not a rule on the machine

**Added 2026-12-03.** Anthropic's SDLC playbook, in its worked
example of settings for a regulated enterprise, shows why limits placed on an agent's tools
do not bound its authority.[^playbook]

- Denying the agent's web-fetch tool "doesn't stop a shell command reaching the network". An
  allowlist of domains enforced by the operating system's sandbox does.
- Denying the agent's file tools access to secrets does not stop a shell command it runs from
  reading credential files. A separate rule denies those reads and removes named secrets from
  the environment of every sandboxed command.
- The sandbox has to be a gate. The agent refuses to start when the sandbox cannot
  initialise, and a command that fails inside it cannot be retried outside it.

For deployment it recommends exposing deploy, status and rollback as tools scoped per
environment, so that the agent's powers are "an allowlist rather than a shell script with
credentials", and running agent jobs with short-lived scoped tokens and "no production
credentials by default". Each non-interactive run acts under the agent's own identity, so
the record separates what the agent did from what the person who started it did.[^playbook]

The playbook states the cost — "Every deny trades against capability" — and reports no
incident or measurement behind the example.

## Why it persists

Isolation costs latency and setup, and it is invisible when nothing goes wrong. The failure
is rare, sudden and catastrophic rather than frequent and annoying, so it loses the priority
argument until the first incident. Day 5's is instructive precisely because it was mundane:
an agent clicked a button it had just created and, with no URL given, connected to a
deprecated agent that had no email safeguards, and mailed fifty colleagues.[^day-5]

## What drome does about it

Isolation is a property of the task, not an option the user remembers to enable: ephemeral,
network-governed sandboxes that reset state between runs, and credentials scoped just-in-time
to the task and expiring with it — never the developer's own.

Related: [Derivation tasks may be duplicated; effect tasks may
not](/context/derivation-and-effect-tasks.md), which governs which tasks are permitted to
touch the world at all.

The wider security picture for a graph of agents — leaking internal channels, attacks through
messages, impersonated agents — is recorded in [security](/context/security.md).

[^day-4]: Day 4, *Vibe Coding Agent Security and Evaluation* — Security — "Sandboxes and
    Supply Chain Defence (Pillars 1 & 4)", "Mitigating Hallucinated Packages", "Egress
    Governance and Non-Interactive Access", "The Confused Deputy and Delegated vs. Agentic
    Identity".
[^day-5]: Day 5, *Spec-Driven Production Grade Development in the Age of Vibe Coding* —
    "Zero-Trust Development: Building the Safety Net" — the browser agent that mailed fifty
    colleagues.
[^playbook]: Claxton, *The AI-Native SDLC Playbook* (Anthropic, 2026) — "Stage 5 — Deploy":
    the worked example "Managed settings for a regulated enterprise"; "CI/CD integration and
    deployment".

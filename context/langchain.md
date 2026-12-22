---
type: Reference
title: LangChain — an agent framework of models, tools and middleware
description: LangChain as a point of comparison for drome — one interface over many model providers, an agent as a model calling tools in a loop inside a harness of middleware, built on LangGraph; limits counted in calls, per thread or per invocation; context engineering as the main reason agents fail; human approval of tool calls as a policy; guardrails as deterministic hooks and a self-grading rubric; a shell tool whose default is the host; multi-agent patterns compared by model calls and tokens; a security policy of least privilege left to the developer; and the limits of the evidence.
tags: [comparison, model-choice, context, approval, delegation, security]
status: draft
generated: { by: claude-opus-5-5, at: 2026-11-10T00:00:00Z }
sources:
  - id: lc-readme
    resource: raw/langchain/repo/README.md
    author: org:LangChain
  - id: lc-products
    resource: raw/langchain/docs/src/oss/concepts/products.mdx
    author: org:LangChain
  - id: lc-philosophy
    resource: raw/langchain/docs/src/oss/langchain/philosophy.mdx
    author: org:LangChain
  - id: lc-agents
    resource: raw/langchain/docs/src/oss/langchain/agents.mdx
    author: org:LangChain
  - id: lc-middleware
    resource: raw/langchain/docs/src/oss/langchain/middleware/overview.mdx
    author: org:LangChain
  - id: lc-builtin
    resource: raw/langchain/docs/src/oss/langchain/middleware/built-in.mdx
    author: org:LangChain
  - id: lc-models
    resource: raw/langchain/docs/src/oss/langchain/models.mdx
    author: org:LangChain
  - id: lc-context
    resource: raw/langchain/docs/src/oss/langchain/context-engineering.mdx
    author: org:LangChain
  - id: lc-memory
    resource: raw/langchain/docs/src/oss/langchain/short-term-memory.mdx
    author: org:LangChain
  - id: lc-hitl
    resource: raw/langchain/docs/src/oss/langchain/human-in-the-loop.mdx
    author: org:LangChain
  - id: lc-guardrails
    resource: raw/langchain/docs/src/oss/langchain/guardrails.mdx
    author: org:LangChain
  - id: lc-multi
    resource: raw/langchain/docs/src/oss/langchain/multi-agent/index.mdx
    author: org:LangChain
  - id: lc-subagents
    resource: raw/langchain/docs/src/oss/langchain/multi-agent/subagents.mdx
    author: org:LangChain
  - id: lc-skills
    resource: raw/langchain/docs/src/oss/langchain/multi-agent/skills.mdx
    author: org:LangChain
  - id: lc-security
    resource: raw/langchain/docs/src/oss/security-policy.mdx
    author: org:LangChain
---

# LangChain — an agent framework of models, tools and middleware

LangChain calls itself "a framework for building agents and LLM-powered applications".[^lc-readme]
It is a library, in Python and JavaScript, that a developer writes an application with. Its own
map puts it in the *framework* layer: abstractions and integrations, running on the
[LangGraph](/context/langgraph.md) runtime, with the Deep Agents harness above it and the
closed-source LangSmith platform beside it for tracing, evaluation and deployment.[^lc-products]
Since version 1.0, every chain and agent the library once offered has been replaced by "only one
high level abstraction: an agent abstraction built on top of LangGraph".[^lc-philosophy] This
concept records what the documents say, as a point of comparison; it makes no choice for drome.

**Origin:** created 2026-11-10 from the documentation subset in `raw/langchain/` — the overview,
philosophy, agents, models, context engineering, memory, human-in-the-loop, guardrails,
multi-agent and security pages — at the owner's request, for review. The runtime beneath it is
in [LangGraph](/context/langgraph.md).

## Two stated aims

The philosophy page names two: standardise model inputs and outputs across providers, so a
developer can "easily change to the most recent state-of-the-art model, avoiding lock-in"; and
let models orchestrate work through tools, not only generate text.[^lc-philosophy] The first is the
library's largest surface: one chat-model interface over many providers, a standard message
format that carries reasoning blocks, citations and server-side tool calls, and local models
through servers such as Ollama "where either data privacy is critical, you want to invoke a
custom model, or when you want to avoid the costs".[^lc-models][^lc-philosophy] The page's history
records how it got here: chains of fixed steps first, then ReAct-style agents, then LangGraph for
the control the high-level interfaces lacked, then 1.0 folding everything into one agent.[^lc-philosophy]

## An agent is a model plus a harness

"An agent is a model calling tools in a loop until a given task is complete." Everything around
the loop — prompt, tools, middleware — is the *harness*: "**Agent = Model + Harness**", and its
job is to "get the model the right context at the right time for the given task".[^lc-agents] The
same premise drome starts from appears in [harness, not model](/context/problems/harness-not-model.md).

`create_agent` builds that loop as a LangGraph graph. Its extension point is *middleware*: hooks
before and after the model call and around tool calls, each handling one concern and composing
with the others.[^lc-agents] The documents group the prebuilt middleware by need: an execution
environment (files, sandboxes, code), context management (summarisation, memory, skills, prompt
caching), planning and delegation (to-do lists, subagents), fault tolerance (model and tool
retries, fallbacks, call limits), guardrails (PII), and steering (human approval).[^lc-agents] The
filesystem, sandbox and subagent pieces the agents page shows come from the separate Deep Agents
package, which is outside the corpus.[^lc-agents] Middleware "is not a separate runtime": its hooks
run inside the compiled LangGraph graph, so an agent dropped into a larger graph as a node keeps
its approval, summarisation, redaction and retries.[^lc-middleware]

## Limits counted in calls

The cost controls among the built-in middleware count calls. The model call limit caps model
calls "to prevent infinite loops or excessive costs", per thread (across every run of a
conversation) or per invocation, and either ends the run or raises an error when
reached.[^lc-builtin] The tool call limit does the same for all tools or for one named tool; by
default an exceeded call is blocked with an error message and the model decides what to do
next.[^lc-builtin] Summarisation is triggered by a token count, a fraction of the model's context
window, or a message count, but that bounds what one call sees, not what a run
spends.[^lc-builtin] Model fallback can move to a cheaper model when the primary fails.[^lc-builtin]
Each limit belongs to the agent it is attached to; a subagent is given its own model, tools and
middleware, and the pages do not say whether its calls count against the main agent's
limit.[^lc-builtin] Nothing in them caps tokens or money across a run or a graph. Compare [invisible
cost](/context/problems/invisible-cost.md).

Run-time data reaches tools and middleware two ways: `thread_id` scopes the conversation and its
checkpoints, while a typed `context` carries per-run data such as a user id, "API keys", or
feature flags.[^lc-agents] Nothing in these pages keeps a secret out of what the agent's code can
read; compare drome's rule that agents never hold secrets, in [security](/context/security.md).

## Context engineering as the main failure

The context-engineering page gives the library's diagnosis: an agent fails because the model is
not capable enough, or because "the 'right' context was not passed to the LLM", and "More often
than not - it's actually the second reason".[^lc-context] It sorts what a developer controls into
*model context* (prompt, messages, tools, model and output format chosen per call), *tool
context* (what tools read and write), and *life-cycle context* (what happens between calls, such
as summarisation), and treats middleware as the place to change each.[^lc-context] Choosing the model
per call — by cost, by environment, by conversation length — is one of those
choices.[^lc-context][^lc-models] Short-term memory is kept within budget by trimming or summarising the
message history before each model call.[^lc-memory]

Compare [context spent as free](/context/problems/context-spent-as-free.md) and [model
choice](/context/model-choice.md): the levers are the same; in LangChain they are code in one
agent's loop, not a policy over a graph.

## Approval of tool calls

The human-in-the-loop middleware checks each tool call against a policy, keyed by tool name, of
which decisions a reviewer may make: `approve`, `edit`, `reject`, or `respond` (the reviewer
answers as the tool).[^lc-hitl] A call that needs review raises a LangGraph interrupt; the state is
checkpointed and the run waits, so a checkpointer is required.[^lc-hitl] A predicate on the call's
arguments can auto-approve some calls and stop others.[^lc-hitl]

The page's cautions follow from LangGraph's re-run semantics. The predicate runs again on resume,
so it must give the same answer, or "the tool runs and the reviewer's answer is ignored, even a
`reject`".[^lc-hitl] `respond` must not be used to deny a side-effecting tool, "because its message is
treated as a successful tool result".[^lc-hitl] And editing arguments heavily "may cause the model to
re-evaluate its approach and potentially execute the tool multiple times".[^lc-hitl]

Compare [ambient authority](/context/problems/ambient-authority.md): here the policy decides which
calls a person sees; what a tool can reach when it runs is set by the code and credentials the
developer gives it.

## Guardrails as hooks

"Some policies can't live in a prompt—they need to be enforced deterministically regardless of what
the model does."[^lc-agents] Guardrails are middleware that intercept data before the agent starts,
after it finishes, or around model and tool calls, either by rules (regular expressions, keyword
checks: "Fast, predictable, and cost-effective, but may miss nuanced violations") or by a model
or classifier judging the content.[^lc-guardrails] The built-in one detects personal data and can
redact, mask, hash or block it, including in streamed output.[^lc-guardrails] Compare [prose
guardrails](/context/problems/prose-guardrails.md).

A *rubric grading* middleware, from the Deep Agents package, lets a developer declare "what done
looks like" as a rubric; the agent grades its own work against it with a model as judge and
iterates until the rubric is met or an iteration cap is hit.[^lc-builtin] The grader runs inside the
agent it grades. Compare [verification bottleneck](/context/problems/verification-bottleneck.md).

## Multi-agent patterns, priced

The multi-agent overview opens with a caution: "not every complex task requires this approach—a
single agent with the right (sometimes dynamic) tools and prompt can often achieve similar
results."[^lc-multi] It names four patterns and a fifth for anything else:

| Pattern | How it works |
|---|---|
| Subagents | A main agent calls subagents as tools; all routing passes through it |
| Handoffs | A tool call changes state, which switches the active agent or its tools and prompt |
| Skills | One agent loads specialised prompts and knowledge on demand |
| Router | A classification step sends input to one or more agents and combines the results |
| Custom workflow | A LangGraph graph mixing deterministic steps and agents |

[^lc-multi]

It then compares them by model calls and tokens on three small scenarios. For one request,
subagents need one more call than the others, because results return through the main agent; on
a repeated request, the stateful patterns (handoffs, skills) "save 40-50% of calls"; across three
domains, subagents and router process about 9K tokens against about 15K for skills, whose loaded
documentation rides along on every later call.[^lc-multi] These are worked examples, not
measurements. Subagents are stateless by default, start fresh each call, and do not talk to the
user directly unless they use an interrupt.[^lc-subagents] The skills pattern is described as
"conceptually identical to Agent Skills".[^lc-skills]

Compare [communication topology](/context/communication-topology.md): LangChain's question is which
context each agent sees, answered pattern by pattern; drome's is which outputs each task reads,
declared on the graph.

## Security is the developer's

The security policy is advice to developers: limit permissions to what the application needs,
"Always assume that any system access or credentials may be used in any way allowed by the
permissions they are assigned", and layer defences, since good design can "reduce, but not
eliminate" a model's mistakes.[^lc-security] Its examples — an agent told to delete files, write
bad data to an API, or drop a table — are answered with a narrower directory, read-only keys,
scoped database credentials, and a container.[^lc-security] The framework supplies the hooks; the
boundary is whatever the developer builds.

The built-in shell tool shows where the default sits. It gives the agent a persistent shell, and
its execution policy is one of three: the host, with "full host access" (the default, described as
best where the agent already runs in a container or VM), a separate Docker container per run, or
the Codex CLI's sandbox. Output can be redacted before the model sees it, but redaction rules "do not
prevent exfiltration of secrets or sensitive data" on the host policy, and persistent shell
sessions do not yet work with human-in-the-loop interrupts.[^lc-builtin]

## Limits

These are user documentation, not measurements; the multi-agent comparison is a set of worked
examples with round numbers. The narrative docs come from an untagged documentation repository,
pinned by commit, and describe several releases at once, with features marked by the minimum
version they need. Much of what the agents page shows — filesystem, sandboxes, subagents,
interpreters — is in the Deep Agents package, and observability, evaluation and deployment are in
LangSmith; neither is in the corpus. The built-in middleware page lists provider-specific middleware
and the Deep Agents pieces only by reference. The corpus copy is a selection of 37 files, not the
source code.

[^lc-readme]: LangChain, *LangChain* README, langchain==1.4.10.
[^lc-products]: LangChain, *Runtimes, frameworks, and harnesses*, docs commit f186a4e577f8.
[^lc-philosophy]: LangChain, *Philosophy*, docs commit f186a4e577f8 — core beliefs, the two focuses,
    "History".
[^lc-agents]: LangChain, *Agents*, docs commit f186a4e577f8 — introduction; "Agent state";
    "Invocation"; "Configure the harness" and its sections.
[^lc-middleware]: LangChain, *Middleware overview*, docs commit f186a4e577f8 — "Use middleware
    inside a LangGraph workflow".
[^lc-builtin]: LangChain, *Built-in middleware*, docs commit f186a4e577f8 — "Model fallback";
    "Summarization"; "Model call limit"; "Tool call limit"; "Shell tool"; "Subagent"; "Rubric
    grading".
[^lc-models]: LangChain, *Models*, docs commit f186a4e577f8 — "Local models"; "Prompt caching";
    dynamic model selection.
[^lc-context]: LangChain, *Context engineering in agents*, docs commit f186a4e577f8 — "Why do agents
    fail?"; "What you can control"; "Model context"; "Model".
[^lc-memory]: LangChain, *Short-term memory*, docs commit f186a4e577f8 — "Trim messages";
    "Summarize messages".
[^lc-hitl]: LangChain, *Human-in-the-loop*, docs commit f186a4e577f8 — "Interrupt decision types";
    "Configuring interrupts"; "Conditional interrupts".
[^lc-guardrails]: LangChain, *Guardrails*, docs commit f186a4e577f8 — introduction; "PII detection".
[^lc-multi]: LangChain, *Multi-agent*, docs commit f186a4e577f8 — "Why multi-agent?"; "Patterns";
    "Performance comparison".
[^lc-subagents]: LangChain, *Subagents*, docs commit f186a4e577f8 — "Key characteristics".
[^lc-skills]: LangChain, *Skills*, docs commit f186a4e577f8 — introduction.
[^lc-security]: LangChain, *Security policy*, docs commit f186a4e577f8 — "Best practices".

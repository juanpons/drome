---
type: Design
title: Planning and acting — how an agent decides its next step
description: What the planning literature says for drome — reasoning interleaved with acting, searching over trajectories and the reversibility it assumes, decomposing only when execution fails, retrieval inside long reasoning, how budgets are compared, and the limits of the evidence.
tags: [planning, decomposition, search, effects, retrieval, scheduling]
status: stable
generated: { by: claude-opus-5, at: 2026-09-17T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: react
    resource: raw/planning/react-synergizing-reasoning-acting-language-models.tex
  - id: lats
    resource: raw/planning/language-agent-tree-search-unifies-reasoning.tex
  - id: adapt
    resource: raw/planning/adapt-as-needed-decomposition-planning-language.tex
  - id: search-o1
    resource: raw/planning/search-o1-agentic-search-enhanced-large.tex
---

# Planning and acting — how an agent decides its next step

drome's [execution model](/context/execution-model.md) is a graph of tasks. This concept records
what the planning literature says about how the graph comes to exist: whether an agent thinks
before it acts, when a task is split, and when an agent may go back and try another way. It
makes no choice for drome.

**Origin:** created 2026-09-17 while distilling `raw/planning/`, for the owner's review. SPRINT,
from the same folder, was distilled earlier into the execution model and the path back into
the models.

## Reasoning interleaved with acting

ReAct lets a model write *thoughts* between its actions. A thought changes nothing in the world
and returns no observation; it only adds to the context — decomposing the goal, noting what an
observation showed, tracking progress.[^react] With PaLM-540B prompted by a handful of examples:

- **Facts come from acting.** On HotpotQA, chain-of-thought without actions was slightly more
  accurate (29.4 against 27.4), but hallucination was 56% of its failures, and 14% of its
  *successes* rested on wrong facts, against 6% for ReAct.[^react]
- **Acting has its own failure.** ReAct's typical error was repeating earlier thoughts and
  actions in a loop, and a search that returned nothing useful caused 23% of its
  errors.[^react]
- **Combining the two worked best.** Falling back from ReAct to voting over chains of thought
  when ReAct gave no answer within a few steps — or the reverse, when the vote was weak — reached
  the accuracy of 21 voted chains with 3 to 5.[^react]
- **Thoughts matter most for long tasks.** In a household text game, ReAct's best run succeeded
  71% of the time against 45% for acting alone, and its worst run still beat the best run
  without thoughts; without them the model lost track of subgoals.[^react]
- **The pattern can be trained in.** Fine-tuned on 3,000 of its own correct trajectories, an 8B
  model using ReAct beat every prompting method on a 62B model.[^react]

## Searching over trajectories assumes a way back

Language Agent Tree Search (LATS) runs Monte Carlo tree search over ReAct trajectories. It
samples several next actions, scores each state with the model *after* seeing the environment's
response, and writes a reflection when a trajectory fails. It reached 92.7% pass@1 on HumanEval
with GPT-4, using generated tests as feedback.[^lats]

The method rests on an assumption the authors state plainly: tree search needs to undo steps,
and for "many LM tasks" that is free, because a state is just the text so far. They restrict
themselves to tasks "where reverting between iterations is feasible".[^lats] That is drome's
[line between derivation and effect](/context/derivation-and-effect-tasks.md): search of this
kind is safe over derivations and needs a checkpoint, a sandbox or a gate before it touches the
world. Two further cautions:

- **Oracle feedback.** On HotpotQA the environment told the agent whether its answer was
  correct.[^lats]
- **Generic reflections.** On the shopping task, reflections were often generic and left the
  agent stuck, and wider expansion bought accuracy with proportionally more calls.[^lats]

## Decompose only when execution fails

Planning everything up front fails when one step turns out to be too hard; acting step by step
fails when the task is long. ADaPT does neither. An executor tries the whole task and reports
"task completed" or "task failed". Only on failure does a planner split the task into a few
steps, joined by *and* (all must succeed) or *or* (any may), and the executor tries each; a
failed step is split again, down to a depth limit.[^adapt]

With GPT-3.5, success rose by up to 28.3 points on the household game, 27 on the shopping task
and 33 on a crafting game, at a number of model calls comparable to retry-based
baselines.[^adapt] The decomposition adapts to the executor: a stronger executor needs fewer
splits.[^adapt] Its weak point is the one its authors name: everything depends on the executor
judging its own success correctly, which they found reliable on these tasks and not
elsewhere.[^adapt] For drome this is decomposition as a response to a failed task — the graph
grows where work proved hard — with the success signal as the thing to distrust
([blocked tasks and attribution](/context/blocked-and-attribution.md)).

## Retrieval inside long reasoning

Search-o1 lets a reasoning model issue a search query in the middle of its chain of thought.
Generation pauses, documents are fetched, a separate step condenses them to what the reasoning
needs, and the result is inserted before generation resumes.[^search-o1]

- **Uncertainty is visible.** The authors counted "perhaps" more than 30 times per reasoning on
  hard science questions, as a sign of missing knowledge.[^search-o1]
- **When to retrieve matters.** Retrieving once for the whole problem did not beat reasoning
  without retrieval. Searching when the reasoning needed it, with one condensed document, beat
  one-shot retrieval of ten.[^search-o1]
- **Raw documents hurt.** Pasting retrieved documents in directly disturbed the reasoning; the
  condensing step exists for that reason.[^search-o1]

With a 32B model the system scored 57.9 on the extended GPQA set, above the human experts'
overall score reported there — though experts in their own field matched or far exceeded it:
chemists scored 72.6 on chemistry against its 40.7.[^search-o1] For drome the pattern is a task that suspends on a
knowledge need and resumes with a narrow, derived input — close to how the execution model
treats [what carries between nodes](/context/execution-model.md).

## Comparing budgets

ADaPT gave its baselines comparable numbers of model calls so that gains could not come from
spending more,[^adapt] and ReAct compared its combinations against voting at equal sample
counts.[^react] How budgets are counted is taken up under
[evaluating agents](/context/evaluating-agents.md).

## Limits

The benchmarks are small text environments — a household game, a simulated shop, multi-hop
questions — and several results use models now superseded (PaLM-540B, GPT-3.5). LATS's
question-answering results assume the environment reveals correctness.[^lats] ADaPT's gains
depend on self-reported success.[^adapt] Search-o1's comparison with human experts rests on a
published human baseline, not a new study.[^search-o1]

[^react]: Yao, Zhao, Yu, Du, Shafran, Narasimhan and Cao, *ReAct: Synergizing Reasoning and
    Acting in Language Models* (ICLR 2023; arXiv 2210.03629) — "ReAct"; "Knowledge-Intensive
    Reasoning Tasks"; "Decision Making Tasks".
[^lats]: Zhou, Yan, Shlapentokh-Rothman, Wang and Wang, *Language Agent Tree Search Unifies
    Reasoning, Acting, and Planning in Language Models* (ICML 2024; arXiv 2310.04406) —
    "Preliminaries"; "LATS"; "Experiments".
[^adapt]: Prasad, Koller, Hartmann, Clark, Sabharwal, Bansal and Khot, *ADaPT: As-Needed
    Decomposition and Planning with Language Models* (NAACL 2024; arXiv 2311.05772) —
    "Methodology"; "Main Results"; LLM-call comparison; "Limitations".
[^search-o1]: Li, Dong, Jin, Zhang, Zhou, Zhu, Zhang and Dou, *Search-o1: Agentic
    Search-Enhanced Large Reasoning Models* (EMNLP 2025; arXiv 2501.05366) — introduction;
    "Methodology"; "Results on Challenging Reasoning Tasks".

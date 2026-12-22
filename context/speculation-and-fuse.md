---
type: Design
title: Speculation and fuse — many attempts, one survivor
description: Running a derivation task several times — repeated, reprompted or across models — and selecting or merging the results, with fuse as a cheap-signal cascade rather than a judge call.
tags: [architecture, scheduling, eval, fuse, cost, diversity]
status: stable
generated: { by: claude-opus-5, at: 2026-09-10T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: day-3
    resource: raw/google-sdlc/Day_3_v3.md
    author: org:Google
  - id: day-4
    resource: raw/google-sdlc/Day_4_v3.md
    author: org:Google
  - id: moa
    resource: raw/ensembling/mixture-of-agents.tex
  - id: fugu
    resource: raw/fugu/papers/fugu-tech-report.tex
    author: org:Sakana AI
  - id: hermes-goals
    resource: raw/hermes/docs/user-guide/features/goals.md
    author: org:Nous Research
  - id: m1-parallel
    resource: raw/test-time-compute/optimizing-sequential-multi-step-tasks-parallel.tex
    author: org:Microsoft Research
  - id: parathinker
    resource: raw/test-time-compute/parathinker-native-parallel-thinking-as-new.tex
  - id: flashevolve
    resource: raw/execution-parallelism/flashevolve-accelerating-agent-self-evolution-asynchronous.tex
  - id: race-sched
    resource: raw/execution-parallelism/harmonizing-real-time-constraints-long-horizon.tex
  - id: sot
    resource: raw/execution-parallelism/skeleton-thought-prompting-llms-efficient-parallel.tex
  - id: pythia
    resource: raw/serving-concurrency/pythia-exploiting-workflow-predictability-efficient-agent.tex
  - id: darkforest
    resource: raw/multi-agent/darkforest-less-talk-higher-accuracy-multi.tex
---

# Speculation and fuse — many attempts, one survivor

A [derivation task](/context/derivation-and-effect-tasks.md) may be dispatched several times
at once. The results are then reduced by a `fuse` task, which selects a winner, merges
compatible outputs, and discards the rest.

**Origin:** design conversation of 2026-09-10. **Revised 2026-09-14:** how the attempts are
made to differ is now open; later the same day, first-to-finish recorded as a mode, and fuse
recorded as the limit on what fan-out returns, both from M1-Parallel; Tunnel Vision, how
candidates reach fuse, and the budget floor per attempt, from ParaThinker. **Revised
2026-09-16:** provisional survivors, from FlashEvolve; gating against the incumbent, from
RACE-Sched; judges agreeing on ranking but not on verdicts, from Skeleton-of-Thought; fan-out
as instantaneous load, from Pythia; attempts that read each other, pointing to communication
topology; agreement weighted by measured reliability, a guardrail that overrides the judge, and
what the judge should read, from DarkForest. **Revised 2026-09-17:** pointer to
[test-time compute](/context/test-time-compute.md) for the wider evidence on coverage,
selection and verification; Self-MoA's counter-evidence on mixing models, pointing to
[ensembling](/context/ensembling.md).

## Why fuse exists at all

Spark also speculates — `spark.speculation` duplicates straggler tasks and takes whichever
finishes first, killing the others. It can do that because **every copy computes the same
answer**, so the race is a pure latency optimisation.

drome's copies produce *different* answers. First-to-finish would select for speed, not
quality. Selection therefore requires judgment, and that judgment is `fuse`.

First-to-finish is not always wrong, though. M1-Parallel ran three or five copies of a
multi-agent team on GAIA and kept the first copy to report success: 1.6–1.8× faster than a
single team (up to 2.2× with five copies), with no measurable loss in tasks solved, at
1.7–1.8× the cost.[^m1-parallel] Two conditions made that work:

- **Finishing meant declaring success**, so the self-report has to be trusted. The paper's
  own opening example shows a copy ending early with a wrong answer.
- **Wall-clock time was what the task was paying for.**

So first-to-finish is a fuse mode for buying time, not a substitute for judgment. Pairing it
with the deterministic filters below — first to finish *and* pass — would stop relying on the
self-report alone; that combination is untested.

Two consequences follow, and they are the structurally interesting part of drome:

1. **`eval` is a scheduling primitive, not a QA phase.** It sits in the hot path deciding
   which branch survives, rather than at the end deciding whether to ship.
2. **Model choice is a scheduling decision.** How many attempts, on which models, and when
   to escalate are things the scheduler decides per task, not settings someone configures
   once.

## Fuse is a cascade, not a judge call

If `fuse` is always a model call it is expensive, fallible, and unevaluated — nothing judges
the judge. Day 4's method table argues for taking the cheapest signal first, and it applies
directly.[^day-4]

1. **Deterministic filters.** Does it build? Do tests pass? Is the output schema-valid? Did
   it touch a forbidden path? These cost nothing and frequently leave one candidate, at
   which point fuse is free.
2. **Judge the residue.** Only what survives goes to a model for scoring against the
   task's criteria.

Two known traps apply at the judge stage, both from Day 3: swap candidate positions to
eliminate ordering bias, and calibrate the judge against human ratings before trusting
it.[^day-3]

The strongest deterministic filter on record is a proof checker. OpenAI's Navier–Stokes result
from some ten thousand concurrent agents was accepted through Comparator, which checks a proof
against a fixed statement and a list of permitted axioms; its guarantees hold only if the
statement is controlled by the checker, and what it cannot judge goes to a person — recorded in
[OpenAI's Navier–Stokes run](/context/openai-navier-stokes.md).

Judges agree on ranking more readily than on verdicts. Skeleton-of-Thought evaluated its
answers with two GPT-4-based frameworks, each run with the answer order swapped. They
disagreed on how often the method was strictly better — 45.8% against 29.5% — while agreeing
that it was at least as good in about 60% of cases, and ranking the models
similarly.[^sot]

RACE-Sched sharpens both stages. Its deterministic gate asks not whether a candidate passes
but whether it beats the incumbent: the two are replayed on the same scenarios, and the
candidate is accepted only if its relative improvement, effect size and t-statistic all clear
fixed thresholds — values the paper does not report. Its LLM reflector writes a diagnosis of
each acceptance or rejection and decides whether to keep searching, but selection rests only
on the replay results and a complexity term.[^race-sched] The judgment explains; the evidence
decides.

Agreement among candidates is itself evidence, but not all of it weighs the same. DarkForest
parses independent answers into canonical candidates and scores each by the measured
reliability of the models behind it — estimated on 50–114 labelled examples per benchmark —
by how reliable that particular combination of agreeing models has been, with a discount for
models known to fail together and self-reported confidence allowed to scale a vote only
between 0.5 and 1.5 times. With three 7–8B models, majority vote scored 53.0% on MMLU-Pro,
reliability-weighted vote 56.4%, and the full method 58.4%; on LegalBench 65.0%, 66.6% and
68.0%; on MATH, weighting by reliability alone added 5.6 points. A deterministic guardrail
then overrides the final judge whenever enough models back another candidate with a clear
margin: on MATH it overrode 13.8% of answers and was wrong on 3.2% of all answers — about one
override in four — and removing it still cost 1.4
points there and 2.4 on LegalBench, while removing the judge cost nothing on MATH and 0.8 on
LegalBench.[^darkforest] The evidence decides; the judge checks.

### Provisional survivors

A candidate can be promoted before fuse has finished judging it. In FlashEvolve, a candidate
that beats the current best on the first fraction α of its evaluation enters the pool
provisionally, and later stages may build on it while the rest of the evaluation runs. Full
evaluation then confirms or removes it. If it is removed, everything derived from it is
marked stale and cannot reach the confirmed pool without passing normal
validation.[^flashevolve]

The early score is only as good as the checks it rests on, so FlashEvolve reorders them:
samples that passed three rounds in a row move out of the early fraction, leaving the most
discriminating ones first — cheapest-signal-first refined into most-informative-first. The
mechanism is sensitive to α. At 0.25 it raised validation throughput and added 4.49 points
within 30 minutes; at 0.5 it lowered validation throughput; and the authors left it out of
their main evaluation.[^flashevolve]

### Fuse limits what fan-out can return

More attempts help only as far as fuse can tell them apart. In M1-Parallel's aggregation mode
an LLM read every copy's answer and transcript and chose a final answer. Measured against an
oracle that is right whenever any copy is right, it recovered roughly a third to a half of
the available gain. Going from three copies to five raised the oracle by about seven solved
tasks on GAIA level 2 (86 tasks), and the LLM aggregator by about two. The authors attribute
the gap to reasoning errors hidden in the transcripts that the aggregator fails to
spot.[^m1-parallel]

DarkForest measured the same gap from the other side: on MATH, methods that let agents
exchange reasoning ended well below the share of questions where some agent had answered
correctly on its own — shown only as a figure. What the judge reads matters too. Given only
the candidates, which models back each, and calibrated scores, its judge scored 40.0% on GPQA
at 3.4K tokens per question; given short reasoning summaries, 40.0% at 4.1K; given full raw
traces, 36.7% at 5.0K. GPQA has 198 questions, and neither percentage is a whole number of
them, so the comparison ran on a subset — perhaps thirty, where the gap is one
question.[^darkforest] DarkForest is a recent preprint reporting single runs on small sets,
with thresholds and reliabilities tuned per benchmark and some baselines that look broken.

The strength of the fusing model decides much of this. With Qwen3-32B running both the copies
and the aggregation, the system did no better than a single copy; replacing only the
aggregator with GPT-4o did improve on it.[^m1-parallel]

Two consequences, supported so far by this one study:

- **Attempts beyond fuse's power to discriminate are wasted spend.** Fan-out width should be
  set against measured fuse quality, not against the budget.
- **Cheap attempts with a strong fuse** may be a better split of the same spend than strong
  attempts with a cheap one.

The figures are approximate: the paper gives them only as plots with 95% confidence
intervals, and they were read from those. The wider test-time-compute literature finds the same
gap on math, logic puzzles and code, and records selectors that degrade as candidates grow and
verifiers that keep scaling — see [test-time compute](/context/test-time-compute.md).

How candidates reach fuse matters as well as fuse's strength. ParaThinker's model, trained to
summarise its own parallel paths, beat majority voting by 4.3 points at 1.5B parameters and
2.0 points at 7B, averaged over four math benchmarks. Concatenating paths into one context and
asking for a summary did the opposite: with the 1.5B model, accuracy fell from 47.1% with two
paths to 35.7% with eight, and with the 7B model it stayed near 57%, well below the 67–69% of
a single path.[^parathinker] The authors attribute this to how token positions are encoded
across a long concatenation, so it may be specific to models of this size — M1-Parallel's
GPT-4o aggregator, reading whole transcripts, did help.

Width also needs a minimum budget per attempt. On AIME 2024 with 8K tokens in total, eight
paths scored 7.9% against 23.5% for one; with 128K in total, eight paths scored 48.1% against
27.4%.[^parathinker]

### Open: what happens when fuse itself fails

A fuse task can error — a judge that times out, returns something unparseable, or is
unavailable. What follows is not decided. The options stay open:

- **Fail open** — carry on as though the judgment had passed. Hermes Agent does this for the
  judge in its goal loop: "If the judge errors … Hermes treats the verdict as `continue` — a
  broken judge never wedges progress", relying on a turn budget as the backstop.[^hermes-goals]
- **Fail closed** — no candidate survives until a judgment is made.
- **Block** — the fuse task is [blocked](/context/blocked-and-attribution.md), keeping its
  candidates, until it can be resolved.
- **A fallback** — take whatever the deterministic filters left, or retry the judgment on a
  different model.

The right answer may depend on what the fused output feeds: failing open ahead of an
[effect](/context/derivation-and-effect-tasks.md) is a different risk from failing open ahead
of another derivation.

## Losing branches are kept, not thrown away

A discarded branch has already been paid for. Retaining the alternatives — or their
checkpoints — means a downstream failure can often be answered by **promoting the
runner-up** instead of re-running the producer. The second selection is also better
informed than the first: it is made knowing how the winner actually failed in use.

Costs to keep honest:

- **Retention** is bounded by a window and a policy, and applies only to derivations.
- **Fan-out multiplies token spend.** Speculation has to earn its cost per task class.
  Starting cheap and escalating on failure is the frugal direction; broad fan-out to strong
  models buys first-pass success at a premium. Which is right depends on what a surviving
  wrong answer costs.
- **Fan-out also multiplies instantaneous load.** On Pythia's production platform, batched
  cron jobs raised some models' request rates by up to 50.3% within a minute, and a fan-out
  at an entry agent cascaded through the models downstream. Reactive autoscaling, which needs
  tens of seconds to load model weights, lagged behind; forecasting demand from the workflow
  graph cut queueing delay 1.49× against static placement.[^pythia] See
  [Serving agent workloads](/context/serving-agent-workloads.md).

## The independence that is not there

Fan-out looks like it buys independent samples. It buys less than it appears:

- Models share training data and fail in correlated ways.
- More importantly, **they share the context.** If the input or the spec is wrong, five
  models produce five confidently wrong answers, and fuse picks the most fluent one.

Sharing context between the attempts themselves does the same damage from inside. Fugu-Ultra
isolates each agent's tool-calling trajectory to prevent what its authors call
**orchestration collapse**, "whereby the first agent to interact with the environment sets
the trajectory for all future agents".[^fugu]

ParaThinker measures the same effect inside a single model and calls it **Tunnel Vision**.
Given the opening tokens of one of its own wrong answers and asked to continue, a reasoning
model recovered less often the longer that prefix was, across prefixes of 0 to 1,600
tokens.[^parathinker] Early steps commit a trajectory. The same caution may apply to
recovery: re-deriving from a checkpoint that already holds a failed attempt's early steps can
inherit its tunnel.

Attempts that read each other in rounds, as in multi-agent debate, trade this independence
for shared information. How much to trade is a topology choice — see
[Communication topology](/context/communication-topology.md).

Agreement is evidence only among attempts that did not read each other, and even independent
agreement counts for less between models known to fail together; DarkForest discounts it for
exactly that reason.[^darkforest]

Any part of the design that assumes independent failure modes should be treated as suspect
until measured.

### Open: how the attempts differ

Three ways to make attempts differ are all kept open, alone or combined:

- **Repetitions** — the same model and prompt, sampled again.
- **Prompts or decompositions** — the same model, told differently or given a different split
  of the problem.
- **Models** — different models on the same task.

The evidence so far is partial. Mixture-of-Agents compared the first and third: six responses
from six different models scored 61.3% on AlpacaEval 2.0, against 56.7% for six responses
sampled from one model.[^moa] The ensembling literature qualifies this: with the same six
models, six samples from the strongest scored 6.6 points higher than the mix, and mixing won
only among models of similar quality. Paraphrasing a task — a cheap way to vary the prompt —
did not make errors less correlated than resampling. Both are recorded in
[ensembling](/context/ensembling.md).

M1-Parallel compared the first and second. Its copies were given plans made either by
sampling the same planning prompt repeatedly, or by asking in turn for a plan that differs
from those already made — a different decomposition, obtained by prompt. Diverse planning
showed no advantage in time, tasks solved or cost; every confidence interval
overlapped.[^m1-parallel] The authors' explanation is that plans made to differ gain steps
whose only purpose is to differ: **diversity by instruction can cost quality.**

That evidence is narrow — GAIA level 1 only (53 tasks, three runs), one model (GPT-4o), one
way of asking for difference, and plans that were advisory, revised by the orchestrator as it
ran. No source read so far compares all three axes. Which axis to vary, and in what mix per
task class, is a question to measure rather than assume.

Related: Day 3's finding that single-run success predicts production reliability poorly —
61% at pass^1 falling below 25% at pass^8 — argues that a branch which won once may not win
reliably, so selection quality itself needs measuring over repeats.[^day-3]

[^day-3]: Day 3, *Agent Skills* §4 — pass^k, judge calibration, ordering bias, the
    isolation trap.
[^day-4]: Day 4, *Vibe Coding Agent Security and Evaluation* — evaluation methods and the
    dimensions each is recommended for.
[^moa]: Wang et al., *Mixture-of-Agents Enhances Large Language Model Capabilities* (arXiv
    2406.04692v1) — "What Makes Mixture-of-Agents Work Well?", ablation on proposer diversity
    (multiple-proposer vs single-proposer, n=6, two MoA layers).
[^fugu]: Sakana AI, *Sakana Fugu Technical Report* (arXiv 2606.21228v2) — §3.2.2,
    intra-workflow agent isolation.
[^hermes-goals]: Hermes Agent v2026.9.7, *Persistent Goals* — "Fail-open semantics".
[^parathinker]: Wen et al., *ParaThinker: Native Parallel Thinking as a New Paradigm to Scale
    LLM Test-time Compute* (arXiv 2509.04475) — "The Tunnel Vision of Sequential Test-Time
    Scaling"; "Scalability and Performance", main results and path-count scaling tables.
[^flashevolve]: Hu et al., *FlashEvolve: Accelerating Agent Evolution with Asynchronous Stage
    Orchestration* (arXiv 2605.08520) — "Speculative Stage Completion"; "Ablation Studies",
    speculative stage completion.
[^race-sched]: Cao et al., *Harmonizing Real-Time Constraints and Long-Horizon Reasoning: An
    Asynchronous Agentic Framework for Dynamic Scheduling* (arXiv 2605.29262) —
    "Methodology", simulation validator and semantic reflector.
[^sot]: Ning et al., *Skeleton-of-Thought: Prompting LLMs for Efficient Parallel Generation*
    (arXiv 2307.15337) — "Evaluation of Answer Quality", overall quality and model breakdown.
[^pythia]: Yu, Shu et al., *Pythia: Exploiting Workflow Predictability for Efficient
    Agent-Native LLM Serving* (arXiv 2604.25899) — "Challenges in Serving LLMs for a
    Multi-Agent Workflow", challenge 3; "Phase-Adaptive Autoscaling"; "Effectiveness of
    autoscaling".
[^m1-parallel]: Zhang et al., *Optimizing Sequential Multi-Step Tasks with Parallel LLM
    Agents* (arXiv 2507.08944) — "Method"; "Main results"; "Varying number of teams";
    "Aggregation strategies"; "Local models"; "Planning strategies". Plot values read from the
    e-print's `figures/gaia_aggr_strategy.pdf` and `figures/gaia_plan_strategy_1.pdf`, held in
    `C:\Share\drome-sources\multi-llm\2507.08944\`.
[^darkforest]: Li, Wei, Jiang et al., *DarkForest: Less Talk, Higher Accuracy for Multi-Agent
    LLMs* (arXiv 2605.25188) — "Introduction", motivation; "DarkForest Design"; "Evaluation";
    appendix "Detailed Experimental Setup" and "Ablation Study".

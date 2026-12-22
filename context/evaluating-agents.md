---
type: Design
title: Evaluating agents — what a measurement of agent work can and cannot show
description: What the evaluation literature says for drome — measuring capability in human time, reliability as a shorter horizon than capability, messy work, who the human baseline is, grading real deliverables, live benchmarks against contamination, correctness that is not enough, tests that pass wrong programs, verifiers that can be fooled, counting budgets fairly, and the limits of the evidence.
tags: [evaluation, verification, benchmarks, reliability, cost]
status: stable
generated: { by: claude-opus-5, at: 2026-09-17T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: time-horizon
    resource: raw/evaluation/measuring-ai-ability-complete-long-software.tex
  - id: gdpval
    resource: raw/evaluation/gdpval-evaluating-ai-model-performance-real.tex
  - id: kernelbench
    resource: raw/evaluation/kernelbench-can-llms-write-efficient-gpu.tex
  - id: deepscholar
    resource: raw/evaluation/deepscholar-bench-live-benchmark-automated-evaluation.tex
  - id: alphacode
    resource: raw/code-generation/competition-level-code-generation-alphacode.tex
  - id: gsm8k-verifiers
    resource: raw/verification/training-verifiers-solve-math-word-problems.tex
  - id: rlef
    resource: raw/rl/rlef-grounding-code-llms-execution-feedback.tex
  - id: ai-scientist
    resource: raw/self-improvement/ai-scientist-towards-fully-automated-open.tex
  - id: agent-ab
    resource: raw/multi-agent/agenta-b-automated-scalable-web-btesting.tex
  - id: lma-se
    resource: raw/multi-agent/llm-based-multi-agent-systems-software.tex
  - id: playbook
    resource: raw/anthropic-sdlc/ai-native-sdlc-playbook.md
    author: org:Anthropic
---

# Evaluating agents — what a measurement of agent work can and cannot show

drome needs to know whether a task was done well, whether a change to the harness helped, and
how far an agent can be trusted on its own. This concept records what the evaluation papers in
the corpus say about measuring that; the problem of checking each task's output is
[the verification bottleneck](/context/problems/verification-bottleneck.md). It makes no choice
for drome.

**Origin:** created 2026-09-17 while distilling `raw/evaluation/`, with measurement findings
from the code-generation, verification, RL and self-improvement folders, for the owner's
review.

## Measuring capability in human time

METR measures an agent by the length of the tasks it can do. Skilled people were timed on a mix
of software and research tasks, from one-second actions to eight-hour engineering problems. A
model's *50% time horizon* is the human duration at which it succeeds half the
time.[^time-horizon]

- **The trend is steep.** GPT-2's horizon was about 2 seconds; o3's about 110 minutes. From 2019
  to 2025 it doubled roughly every seven months, and faster in 2024–2025.[^time-horizon]
- **The slope is more certain than any point.** Errors are correlated across models, because
  the chosen tasks make every model look better or worse together.[^time-horizon]
- **Reliability is much shorter.** The horizon at 80% success doubled at the same rate but was
  4–6 times shorter: models that sometimes finish hard tasks "cannot reliably perform tasks of
  moderate length".[^time-horizon]
- **Messy work is harder.** Agents did worse on tasks scored as messier — resource-limited,
  novel, changing, without clear feedback, or needing information to be sought out — though
  the rate of improvement was similar.[^time-horizon]

## Who the human baseline is

On the lab's own pull requests, contractors took 5 to 18 times longer than the repository's
maintainers. Agent success tracked contractor time, not maintainer time.[^time-horizon] On
SWE-bench Verified, whose time estimates assume a few hours of familiarity with the code, the
doubling time came out at about 70 days, against about 143 on the lab's own tasks for the same
period, partly because those estimates
understate how long easy tasks take a newcomer.[^time-horizon] A time-based measure is only as
good as the choice of who is timed; for drome, the relevant human is whoever would otherwise do
the task.

## Grading real deliverables

GDPval gives models tasks drawn from the work of professionals with an average of 14 years'
experience, across 44 occupations, and has other experts compare the model's deliverable with a
human expert's without knowing which is which.[^gdpval]

- **Near parity on the best models.** On a 220-task subset, 47.6% of Claude Opus 4.1's
  deliverables were judged as good as or better than the expert's, and scores rose roughly
  linearly over model releases.[^gdpval]
- **Grading is expensive and imperfect.** One comparison took an expert over an hour. An
  automated grader agreed with experts 66% of the time, against 71% between experts. Blinding
  was imperfect, since model styles are recognisable.[^gdpval]
- **Checking the deliverable pays.** A general prompt telling the model to check its files —
  including rendering them as images — raised the share of runs that inspected their output
  from 15% to 97%. It removed rendering artefacts that had affected over half of generated
  PDFs, cut badly formatted slide decks from 86% to 64%, and raised the win rate by
  5 points.[^gdpval]
- **Cost is modelled with review included.** The expert samples the model, reviews the result,
  and does the task themselves if it falls short; savings are computed with that review and
  fallback counted.[^gdpval]

An automated reviewer of research papers matched human balanced accuracy on 500 conference
submissions (0.65 against 0.66) and rejected fewer good papers, though one model needed its
scores re-thresholded for persistent over-optimism; two human reviewers' scores correlated at
only 0.14.[^ai-scientist]

## Simulated users

AgentA/B runs agents with generated personas through live web pages to test interface variants
before real users see them. On a shopping site, 1,000 agents comparing two filter designs agreed
in direction with a parallel test on 2 million people, including in subgroups, though the agents
browsed less and searched less than people did.[^agent-ab] The authors present it as a
complement to human testing, not a replacement.[^agent-ab]

## Live benchmarks against contamination

DeepScholar-bench builds its tasks continuously from recent arXiv papers: write the related-work
section, retrieving and citing sources from the live web. Freshness guards against both
staleness and training-data contamination.[^deepscholar]

Scoring is split into three kinds:

- **Synthesis:** whether the key facts are covered.
- **Retrieval:** whether the right references, and the important ones, were found.
- **Verifiability:** whether citations support the claims they are attached to.

No system exceeded 0.31 on the combined score. The system with the best overall score was beaten
on verifiability by plain search agents; the best of those supported 76% of its sentences with
its citations.[^deepscholar] One number hides which of these failed.

## Correct is not enough

KernelBench asks models to write GPU kernels that are both correct and faster than PyTorch. It
reports the share that are correct *and* at least p times faster.[^kernelbench]

- **Few beat the baseline.** Reasoning models matched the PyTorch baseline on under 20% of tasks,
  and under 15% of generated kernels beat it at all.[^kernelbench]
- **Most failures were basic.** Compile and runtime errors were the most common, and ambitious
  optimisations traded against errors.[^kernelbench]
- **Feedback beat sampling.** With ten calls, refining with execution and profiling feedback beat
  independent sampling in five of six settings, but the gain depended on the base
  model.[^kernelbench]

## Tests that pass wrong programs

AlphaCode found that existing competitive-programming datasets marked 30–60% of programs
correct that were not, because their tests were too few. Generating more tests brought that to
4%. It also named *slow positives*: correct programs too slow for the real limits.[^alphacode] A
check that passes wrong work is worse than none, because it is trusted — the lesson DeepSeek
Harness drew from a snapshot suite that faithfully replayed a regression
([DeepSeek Harness](/context/deepseek-harness.md)).

Verifiers can also be beaten by search. A trained verifier ranking up to 400 candidates kept
improving; beyond that, accuracy fell, which the authors read as search finding wrong solutions
that fool the verifier.[^gsm8k-verifiers] How to build verifiers that hold up is recorded under
[test-time compute](/context/test-time-compute.md).

## One run is not a result

In a survey's case study, a multi-agent development framework given the same prompt failed to
produce a playable Tetris game nine times, and on the tenth produced one that still did not
clear completed rows; each attempt took about 70 seconds and 2 cents.[^lma-se] A single run says
little about a stochastic system, and neither does a best-of-ten reported as a success.

## Counting budgets fairly

Comparisons are only meaningful at equal spend, and the papers take care over how spend is
counted.

- **Samples and submissions.** AlphaCode's *n@k* allows k samples but only n submissions against
  the hidden tests. This mirrors contest penalties and stops a system from using the hidden
  tests as its filter.[^alphacode]
- **Turns as samples.** RLEF counts every turn of a multi-turn attempt as a sample, so that
  iterating is not compared with one-shot generation at a hidden
  advantage.[^rlef]
- **Calls held equal.** ADaPT held model calls comparable across methods
  ([planning and acting](/context/planning-and-acting.md)).

## Evaluating the configuration, not only the model

**Added 2026-12-03.** The benchmarks above measure a model, or
a system frozen for the measurement. Anthropic's SDLC playbook describes evaluation as a
practitioner keeps it: aimed at the configuration that steers an agent, and re-run whenever
that changes.[^playbook]

- **What is tested.** The standing instructions, skills and hooks, as well as the model: the
  suite runs on any change to them, on a model swap and on a rewritten prompt, and "says
  whether the agent still does the work to the same standard". A change that lowers the pass
  rate is reviewed before it merges.
- **What the suite is made of.** Twenty to fifty real tasks from recent work, each with its
  accepted outcome, written as a prompt plus the checks that define acceptable — tests pass,
  lint clean, behaviour unchanged, policy followed.
- **How it grows.** Every production incident becomes an eval, written by the team that owned
  the incident, and stays as a regression test.
- **How it ages.** The suite is "live": as models improve, "cases that once discriminated
  stop doing so", and new ones must come from monitoring. This is the practitioner's form of
  the contamination and saturation the live benchmarks above are built against.

The playbook gives no pass rates, no suite and no evidence that twenty to fifty tasks are
enough; with single runs per task, the caution in "One run is not a result" applies to it.

## Limits

The time-horizon result rests on about 170 tasks, mostly software, and on a small set of
internal pull requests.[^time-horizon] GDPval has 30 tasks per occupation and an automated
grader the authors call experimental.[^gdpval] DeepScholar-bench scores with LLM-based judges,
which the authors validated by hand on a sample.[^deepscholar] KernelBench measures on one GPU
type for its main results.[^kernelbench] The reviewer comparison uses one conference year's
decisions as ground truth.[^ai-scientist]

[^playbook]: Claxton, *The AI-Native SDLC Playbook* (Anthropic, 2026) — "Stage 4 — Test":
    "Continuous evals in CI".
[^time-horizon]: Kwa, West, Becker, Deng, Garcia, Hasin et al., *Measuring AI Ability to Complete
    Long Software Tasks* (NeurIPS 2025; arXiv 2503.14499) — "Time horizon"; "Qualitative
    analysis"; "External validity and robustness".
[^gdpval]: Patwardhan, Dias, Proehl, Kim, Wang, Watkins et al., *GDPval: Evaluating AI Model
    Performance on Real-World Economically Valuable Tasks* (arXiv 2510.04374) — "Human Expert
    Grading and Automated Grading"; "Headline results"; "Speed and cost comparison";
    "Increasing reasoning effort and scaffolding"; "Limitations".
[^kernelbench]: Ouyang, Guo, Arora, Zhang, Hu, Ré and Mirhoseini, *KernelBench: Can LLMs Write
    Efficient GPU Kernels?* (ICML 2025; arXiv 2502.10517) — "Metric Design"; "One-shot
    Baseline"; "Leveraging the KernelBench Environment Feedback at Test-Time".
[^deepscholar]: Patel, Arabzadeh, Gupta, Sundar, Stoica, Zaharia and Guestrin, *DeepScholar-Bench:
    A Live Benchmark and Automated Evaluation for Generative Research Synthesis* (arXiv
    2508.20033) — dataset pipeline; metrics; "Main Results".
[^alphacode]: Li, Choi, Chung, Kushman, Schrittwieser, Leblond et al., *Competition-level code
    generation with AlphaCode* (Science 2022; arXiv 2203.07814) — metrics; "False positives
    and additional generated tests".
[^gsm8k-verifiers]: Cobbe, Kosaraju, Bavarian, Chen, Jun, Kaiser et al., *Training Verifiers to
    Solve Math Word Problems* (arXiv 2110.14168) — "Test Time Compute".
[^rlef]: Gehring, Zheng, Copet, Mella, Cohen and Synnaeve, *RLEF: Grounding Code LLMs in
    Execution Feedback with Reinforcement Learning* (ICML 2025; arXiv 2410.02089) — "Setup".
[^ai-scientist]: Lu, Lu, Lange, Foerster, Clune and Ha, *The AI Scientist: Towards Fully
    Automated Open-Ended Scientific Discovery* (arXiv 2408.06292) — "Automated Paper
    Reviewing".
[^agent-ab]: Wang, Hsu, Lu, Cui, Xie, Headean et al., *AgentA/B: Automated and Scalable Web A/B
    Testing with Interactive LLM Agents* (arXiv 2504.09723) — case study; findings.
[^lma-se]: He, Treude and Lo, *LLM-Based Multi-Agent Systems for Software Engineering: Literature
    Review, Vision, and the Road Ahead* (ACM TOSEM; arXiv 2404.04834) — "Case Study".

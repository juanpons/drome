---
type: Design
title: Test-time compute — how much to spend on one task
description: What the literature on spending more inference per task says for drome — more attempts find more answers but selection is the bottleneck, verification that scales, reward hacking as attempts grow, spending by difficulty, when longer thinking hurts, mixing models, test-time compute in agent jobs, where the load lands, training for the budget, and the limits of the evidence.
tags: [scheduling, speculation, fuse, verification, cost, test-time-compute]
status: stable
generated: { by: claude-opus-5, at: 2026-09-17T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: monkeys
    resource: raw/test-time-compute/large-language-monkeys-scaling-inference-compute.tex
  - id: monkeys-power-laws
    resource: raw/test-time-compute/do-large-language-monkeys-get-their.tex
  - id: pass-k-prediction
    resource: raw/test-time-compute/efficient-prediction-pass-k-scaling-large.tex
  - id: keep-guessing
    resource: raw/test-time-compute/keep-guessing-when-considering-inference-scaling.tex
    author: org:Google
  - id: zebralogic
    resource: raw/test-time-compute/zebralogic-scaling-limits-llms-logical-reasoning.tex
  - id: compute-optimal
    resource: raw/test-time-compute/scaling-llm-test-time-compute-optimally.tex
    author: org:Google
  - id: art-of-tts
    resource: raw/test-time-compute/art-scaling-test-time-compute-large.tex
  - id: bon-coverage
    resource: raw/test-time-compute/best-n-best-them-coverage-scaling.tex
  - id: mbr-bon
    resource: raw/test-time-compute/regularized-best-n-sampling-minimum-bayes.tex
  - id: srbon
    resource: raw/test-time-compute/evaluation-best-n-sampling-strategies-language.tex
  - id: carbon
    resource: raw/test-time-compute/carbon-calibrated-best-n-sampling-improves.tex
  - id: treebon
    resource: raw/test-time-compute/treebon-enhancing-inference-time-alignment-speculative.tex
  - id: self-certainty
    resource: raw/test-time-compute/scalable-best-n-selection-large-language.tex
  - id: sample-scrutinize
    resource: raw/test-time-compute/sample-scrutinize-scale-effective-inference-time.tex
    author: org:Google
  - id: mav
    resource: raw/test-time-compute/multi-agent-verification-scaling-test-time.tex
  - id: eval-time
    resource: raw/test-time-compute/scaling-evaluation-time-compute-reasoning-models.tex
  - id: genprm
    resource: raw/test-time-compute/genprm-scaling-test-time-compute-process.tex
  - id: spct
    resource: raw/test-time-compute/inference-time-scaling-generalist-reward-modeling.tex
  - id: dcr
    resource: raw/test-time-compute/divergent-convergent-reasoning-scaling-test-time.tex
  - id: modelswitch
    resource: raw/test-time-compute/do-we-truly-need-so-many.tex
  - id: overthinking
    resource: raw/test-time-compute/when-more-thinking-hurts-overthinking-llm.tex
  - id: tops
    resource: raw/test-time-compute/towards-thinking-optimal-scaling-test-time.tex
  - id: archon
    resource: raw/test-time-compute/archon-architecture-search-framework-inference-time.tex
  - id: agents-tts
    resource: raw/test-time-compute/scaling-test-time-compute-llm-agents.tex
  - id: codemonkeys
    resource: raw/test-time-compute/codemonkeys-scaling-test-time-compute-software.tex
  - id: agenttts
    resource: raw/test-time-compute/agenttts-large-language-model-agent-test.tex
  - id: spec-tts
    resource: raw/test-time-compute/scaling-up-speeding-up-benchmark-speculative.tex
  - id: m1-mamba
    resource: raw/test-time-compute/m1-towards-scalable-test-time-compute.tex
  - id: mobile-npu
    resource: raw/test-time-compute/scaling-llm-test-time-compute-mobile.tex
  - id: autellix
    resource: raw/test-time-compute/autellix-efficient-serving-engine-llm-agents.tex
  - id: inference-aware-ft
    resource: raw/test-time-compute/inference-aware-fine-tuning-best-n.tex
    author: org:Google
  - id: rethinking-ft
    resource: raw/test-time-compute/rethinking-fine-tuning-when-scaling-test.tex
  - id: bond
    resource: raw/test-time-compute/bond-aligning-llms-best-n-distillation.tex
    author: org:Google
  - id: bonbon
    resource: raw/test-time-compute/bonbon-alignment-large-language-models-sweetness.tex
  - id: recurrent-depth
    resource: raw/test-time-compute/scaling-up-test-time-compute-latent.tex
  - id: ttc-survey
    resource: raw/test-time-compute/survey-frontiers-llm-reasoning-inference-scaling.tex
  - id: alphacode2
    resource: raw/code-generation/alphacode2-tech-report.md
  - id: gsm8k-verifiers
    resource: raw/verification/training-verifiers-solve-math-word-problems.tex
  - id: lets-verify
    resource: raw/verification/let-s-verify-step-by-step.tex
  - id: math-shepherd
    resource: raw/verification/math-shepherd-verify-reinforce-llms-step.tex
  - id: weaver
    resource: raw/verification/shrinking-generation-verification-gap-weak-verifiers.tex
  - id: deepseekmath
    resource: raw/rl/deepseekmath-pushing-limits-mathematical-reasoning-open.tex
  - id: kimi
    resource: raw/multi-agent/kimi-k1-5-scaling-reinforcement-learning.tex
---

# Test-time compute — how much to spend on one task

drome's [speculation](/context/speculation-and-fuse.md) spends more tokens on a task in the hope
of a better result: several attempts, reduced by `fuse`. The literature on *test-time compute*
measures when that spending pays — sampling many times, revising, searching, verifying, or
thinking longer — and it bears on three drome decisions: how wide to fan out, how fuse should
select, and how much a task may spend before it stops. [Model choice](/context/model-choice.md)
decides *which* model runs; this concept is about *how much* it runs.

**Origin:** created 2026-09-17 while distilling `raw/test-time-compute/` in one pass, for the
owner's review. ParaThinker and M1-Parallel, from the same folder, were distilled earlier into
speculation and fuse.

**Revised 2026-09-17:** AlphaCode's generate-filter-cluster pipeline, learned verifiers
(outcome and process reward models, automatic step labels, weak-verifier ensembles) and the
effect of reinforcement learning on voting added from the code-generation, verification and RL
folders.

## More attempts find more answers

Sampling the same model repeatedly raises *coverage* — the share of problems solved by at least
one attempt — steadily over four orders of magnitude of attempts. On SWE-bench Lite, one open
coding model went from 15.9% of issues with one attempt to 56% with 250, against a single-attempt
state of the art of 43%. The smallest models gained most: a 160M-parameter model's coverage on
MATH rose from 0.27% to 57% at 10,000 attempts.[^monkeys] Coverage counts a problem solved if
any attempt is right, so it is a ceiling that selection must then reach.

Per problem, the chance that every attempt fails falls exponentially; the smooth power law seen
across a benchmark comes from a heavy tail of problems each attempt almost never solves. Knowing
this, the exponent can be forecast with orders of magnitude less sampling,[^monkeys-power-laws]
and a sampling plan that spends more attempts on the harder problems predicts rare successes —
including rare harmful ones, such as a jailbreak that works once in many tries — from a small
budget.[^pass-k-prediction]

Coverage flatters benchmarks with few possible answers. Guessing answers in order of how often
they occur in the training set beat repeated sampling for some models on MATH, and on a
factual-question set beat it outright at large numbers of attempts; for stronger models, ten
samples followed by guessing matched far larger numbers of samples.[^keep-guessing] Gains
measured this way need a guessing baseline.

## Finding the right one is the hard part

Without an automatic check, coverage does not become accuracy. On math word problems, majority
voting and a reward model both stopped improving at about a hundred samples while coverage kept
rising past 95%.[^monkeys] On logic puzzles, GPT-4o's coverage with 128 samples was 69.1% —
above o1-mini's 59.7% — but majority voting rose only from 31.7% to 38.0% at 32 samples and no
further, and the top-ranked general reward model did worse than voting.[^zebralogic] With
checks that do exist, selection is still most of the problem: CodeMonkeys generated candidate
edits covering 69.8% of SWE-bench Verified; picking one at random would have scored 45.8%, and
its best selection method scored 57.4%.[^codemonkeys] This is the gap
[speculation and fuse](/context/speculation-and-fuse.md) records from M1-Parallel.

Automatic checks are imperfect too. 11.3% of SWE-bench Lite problems had flaky tests — most of
them flaky even on the reference solution — and a coding benchmark's tests rejected some correct
programs.[^monkeys]

### Filtering a million candidates

AlphaCode 2 is the fullest worked example of selection at scale. It samples up to a million
programs per problem from a family of fine-tuned models, varying temperature and prompt
metadata for diversity. Running them on the problem's public tests removes about 95%. The
remaining few per cent are clustered by their outputs on inputs generated by another model,
and a scoring model picks one program from each of the ten largest clusters, since only ten
submissions are allowed.[^alphacode2] It solved 43% of problems from recent contests, against
25% for its predecessor, and needed about 100 samples to match the predecessor at a
million.[^alphacode2] Its authors state the costs: it "requires a lot of trial and error,
and remains too costly to operate at scale", and it "relies heavily on being able to filter
out obviously bad code samples". With people specifying extra filtering properties, it scored
above the 90th percentile of contestants.[^alphacode2] Clustering by behaviour is fuse's
deduplication done by execution rather than by comparing text.

### More attempts can make selection worse

A selector that scores candidates against an imperfect reward is exploited as the number of
candidates grows. In theory, best-of-N reaches the best achievable result only with a
well-tuned N and when the model already puts weight on good answers; beyond that it provably
over-optimises the reward, and a variant that spends compute on estimating the reward's
uncertainty instead does not degrade as N grows.[^bon-coverage] Regularising the choice toward
answers that agree with the other samples — minimum Bayes risk — reduced the effect on
preference benchmarks,[^mbr-bon] and can be read as guarding against the worst-case error of
the reward.[^srbon]

The same happens with search. Beam search against a process verifier beat best-of-N at small
budgets and on harder questions, but on easy questions it got worse as the budget grew, because
it exploited the verifier.[^compute-optimal] On AIME and GPQA, beam search showed inverse or no
scaling for most model families, with some losing accuracy once the beam was wider than
two.[^art-of-tts] Pruning weak partial answers early — speculative tree search within
best-of-N — improved on plain best-of-N at the same cost,[^treebon] and adjusting the model's
sampling toward high-reward paths after a first round reached the same accuracy with up to
four times fewer attempts.[^carbon]

## Verification that scales

Verification can be given compute of its own, and then keeps paying after voting has stopped.

- **Self-verification with comparison.** Sampling 200 answers and having the same model score
  each 50 times, with pairwise comparison to break near-ties, lifted Gemini 1.5 Pro from 1 to 8
  of 15 AIME problems, where self-consistency reached 4 — and above o1-Preview's 7. Comparing
  candidates shows where they diverge, which is where errors are; rewriting a chain of thought
  into a more formal style made it easier to check. Verification accuracy itself rose with more
  samples, because a larger pool contains more well-written answers. The cost was about 130M
  output tokens, some $650, per AIME question, and out of the box frontier models verified
  poorly.[^sample-scrutinize]
- **Many narrow verifiers.** Off-the-shelf models each asked a yes-or-no question about one
  aspect of an answer, with the answer approved most often chosen, beat self-consistency almost
  everywhere and reward-model selection on two of four domains. Adding verifiers raised accuracy
  by up to 10 points for large generators and 20 for small ones, weak verifiers helped strong
  generators, and selection kept improving to 256 candidates where the alternatives had
  levelled off — though at small total budgets the verifier calls crowded out
  candidates.[^mav]
- **Reasoning evaluators.** Evaluators that reason did better the longer they reasoned. Checking
  each step of a solution separately beat asking several times about the whole, and a 32B
  reasoning evaluator beat a 72B trained process reward model. Reranking 8 candidates with a
  reasoning evaluator beat reranking 64 with a trained reward model, at equal
  compute.[^eval-time] A process verifier that reasons and executes code per step let a 1.5B
  model outperform GPT-4o at finding errors;[^genprm] a generative reward model that writes its
  own principles, a 27B model sampled 32 times and voted, matched a 671B model.[^spct]
- **Reconciliation.** A reviewer that reads the candidates, keeps the steps they agree on and
  works through where they differ recovered correct answers held only by a minority — where
  majority voting fails. Repeating review rounds until the reviewers agree unanimously spent
  about 33 calls on easy problems and up to 80 on hard ones, and used about 27% less
  compute on average than one fixed round.[^dcr]
- **The model's own certainty.** How far a model's output distribution is from uniform ranks
  candidates without a reward model, and works on open-ended answers that cannot be
  voted on.[^self-certainty]

In an agent on GAIA, having a model choose among all candidates at once beat voting and beat
scoring each candidate separately.[^agents-tts] Fuse's
[cascade](/context/speculation-and-fuse.md) — cheap checks first, then a judge — is the frame
these fit into.

## Learned verifiers

The verifiers above are prompted models. Trained ones came first, and their results carry the
same warnings.

- **A trained verifier is worth a larger model.** On grade-school math, ranking 100 samples
  with a trained verifier gave about the gain of a 30-times larger model, and scaled better
  with data — but not with little data, where it overfitted. A large generator with a small
  verifier beat the reverse, suggesting the verifier relied on coarse cues. Past about 400
  candidates accuracy fell, as search found wrong answers that fooled it.[^gsm8k-verifiers]
- **Checking each step beats checking the answer.** A process reward model, trained on 800,000
  human labels of individual steps, beat an outcome model and majority voting, solving 78.2%
  of a MATH subset, and it held up where the outcome model could be fooled on easy problems.
  Choosing the most convincing *wrong* solutions for labelling made the labels 2.6 times more
  useful.[^lets-verify]
- **Step labels can be automatic.** Math-Shepherd labels a step by completing the solution
  from it several times and checking whether the final answers are right, and scores a
  solution by its weakest step. Used for reinforcement learning, it lifted a 7B model from
  77.9% to 84.1% on GSM8K; used also to rerank, to 89.1%.[^math-shepherd]
- **Weak verifiers can be combined with few labels.** Verifiers differ widely in accuracy, so
  weighting them beats averaging — by up to 11.2 points with plenty of labelled data. Weaver
  estimates the weights by weak supervision from a handful of labelled examples, beating
  averaging by 17.1 points and majority voting by 13.5, and brought a 70B non-reasoning
  generator to o3-mini's level. Distilled into a 400M-parameter model, it kept 98.7% of the
  gain at 0.03% of the verification compute.[^weaver]

## Spending by difficulty

How much extra compute helps depends on the question. Rating questions by how often the base
model solved them, and choosing per difficulty between parallel samples, sequential revisions
and search, matched best-of-N with up to four times less compute. Easy questions did best with
revisions alone, harder ones with a mix, and the hardest were helped by nothing. Against a
model with fourteen times the parameters at the same total compute, extra inference won on easy
and medium questions and lost on the hardest, or when the model would serve many
requests.[^compute-optimal] Across eight open models the best strategy depended on the model
family and the budget, and no strategy was best everywhere.[^art-of-tts]

Agreement is a free difficulty signal. ModelSwitch samples a few answers from one model and
stops if they agree, switching to another model only if they do not; at a budget of 16 samples
it used 9–13 on average and outperformed each model's own self-consistency.[^modelswitch]
Reconciliation that stops at unanimity spends little on easy questions for the same
reason,[^dcr] and where reconciliation worked, more disagreement among the first attempts went
with larger gains.[^dcr] The same signal serves [model choice](/context/model-choice.md) in
deciding when to escalate. Where feedback such as test results exists, a tree search can decide
at each node whether to draw a fresh answer or refine an existing one; it kept improving on
ARC-AGI where repeated sampling levelled off, and across several models solved problems none
solved alone — recorded in the [execution model](/context/execution-model.md).

## Thinking longer is not free

Longer reasoning helps up to a point and then hurts. With budgets forced from 500 to 16,000
tokens, one 32B reasoning model gained about three points per 500 tokens early on, and both
gained nothing or less beyond 12,000. Past 7,000 tokens, answers changed from right to wrong
more often than the reverse; easy problems reached that point at 2,000 tokens and the hardest at
8,000. In most inspected cases the model had reconsidered and rejected a correct answer.
Stopping on signs of hesitation kept 97% of peak accuracy at 60% of the compute.[^overthinking]
Training on longer reasoning impaired some math domains, because longer responses carried more
erroneous steps,[^tops] and for models trained with common reinforcement-learning recipes,
shorter traces were more often right at every difficulty.[^art-of-tts]

## Mixing models

Samples from different models cover more than samples from one. A weaker, cheaper coding model
sampled five times solved more SWE-bench Lite issues than one attempt from GPT-4o or Claude 3.5
Sonnet, at under a third of the price — counting an issue solved if any attempt was.[^monkeys]
At equal compute, a smaller model with more samples beat a larger one on three of four math and
proof tasks, but not on competitive programming.[^monkeys] Two cheaper models, splitting the
budget, outperformed GPT-4o and Gemini 1.5 Pro and beat multi-agent debate at equal budget on
four of six datasets; the largest gain came from the second model, and adding up to six changed
little or hurt.[^modelswitch] In agents, pairs and quartets of different models outperformed
GPT-4.1 alone in coverage at the same number of attempts.[^agents-tts]

Archon searched combinations of sampling, ensembling, ranking, critique, verification and
fusion per benchmark. Fusion helped on every benchmark, by 8.9% on average; the best
combinations beat single frontier models by 15.1% on average, cost about five times a single
call, worked best with models of 70B parameters or more, and no one combination was best for
all tasks.[^archon] How the attempts should differ remains open in
[speculation and fuse](/context/speculation-and-fuse.md).

## Test-time compute in agent jobs

Agent runs add structure that single questions lack. On GAIA, best-of-N over whole agent runs
added about seven points, mostly on the easier levels that depend on tool use, while step-wise
and tree searches added little. Reflecting at every step made the agent slightly worse; reflecting
only when a step scored poorly helped.[^agents-tts]

CodeMonkeys was built around test-time compute for SWE-bench Verified:

- **Shared context, paid once.** Because every issue would get many attempts, a cheap model read
  every file once to pick the relevant ones — 15% of total cost, amortised across the attempts.
- **Checks written with the work.** Each attempt had to write a reproduction test alongside its
  edit and revise both against execution; ten attempts of up to eight iterations each. Spending
  the same budget on longer attempts or on more of them gave similar coverage.
- **Selection as a task.** Tests written by the attempts voted the pool down to three, and a
  selection agent that could write new tests to tell them apart chose the winner, for under 6%
  of cost.
- **Cache is the bill.** Reading cached context was the largest cost of generating edits, so
  the test-writing step was run without the codebase in its prompt.

It scored 57.4% for about $2,300. The same selection over a pool that included the top four
leaderboard entries reached 66.2%, above the best entry's 62.8%.[^codemonkeys]

Across the stages of a job, allocations interact. In pipelines such as retrieval followed by
answering, stages differed in whether a large or small model paid off, each stage had a budget
beyond which more samples stopped helping, and good retrieval upstream let the answering stage
use a smaller model and fewer samples.[^agenttts] Budgets for a job's tasks are set together,
not one task at a time.

## Where the load lands

Repeated sampling is a throughput workload, not a latency one, and prompts shared across
attempts can be computed once — so it costs less on one's own servers than as parallel calls to
a chat API.[^monkeys] Its repetitive traces suit cheap n-gram speculative decoding, whose gains
shrink at higher sampling temperatures;[^spec-tts] architectures with linear-time attention
generated three times faster and so scored higher within a fixed time;[^m1-mamba] and even phone
accelerators have idle capacity for parallel sampling.[^mobile-npu] Serving programs rather
than individual calls — prioritising by how much service each program has already had — raised
throughput up to fifteenfold on agent workloads; the details are in
[serving agent workloads](/context/serving-agent-workloads.md).[^autellix]

## Training for the budget

Models can be trained for the strategy they will be run under. Training with the best-of-N
strategy in the loop taught a model to mix its best answer with more varied ones, raising
Gemma 2B's best-of-32 on MATH from 26.8% to 30.8%.[^inference-aware-ft] Ordinary fine-tuning can
do the opposite: as a model grew more confident, its chance that any of N attempts was right
*fell* with further training, and limiting confidence restored it.[^rethinking-ft] Best-of-N can
also be distilled into the model so that one sample behaves like the best of
many.[^bond][^bonbon] Models can also spend compute without writing tokens, by iterating
internally.[^recurrent-depth] For drome these belong to the
[path back into the models](/context/problems/no-feedback-to-models.md). Reinforcement learning
on math raised majority-vote accuracy but not the chance that any of k samples was right,
which its authors read as making correct answers more likely rather than adding
capability.[^deepseekmath] Kimi k1.5 trained with reinforcement learning on contexts up to 128k
tokens, reusing parts of earlier trajectories rather than regenerating them, and then transferred
long reasoning into short answers — by length penalties, model merging and choosing the shortest
correct samples — reaching 60.8 on AIME without long reasoning.[^kimi] The field is moving
from scaling inference toward training models to reason and toward agent
workflows.[^ttc-survey]

## Limits

Most of this evidence comes from mathematics, puzzles and multiple-choice questions, where
answers can be compared and voted on; coding is the main exception.[^codemonkeys][^monkeys]
Coverage figures assume a perfect selector.[^monkeys][^zebralogic] Several headline results rest
on single runs of small sets — fifteen AIME questions,[^sample-scrutinize] 165 GAIA
tasks[^agents-tts] — or on models fine-tuned specially for revision and
verification.[^compute-optimal] Overthinking was measured by forcing models to keep
reasoning.[^overthinking] Reconciliation reports accuracy averaged over trials, not a single
end-to-end figure, and is a recent preprint,[^dcr] as are several others
here.[^art-of-tts][^agents-tts][^pass-k-prediction] Costs are given in FLOPs, API prices or
calls, rarely in wall-clock time.

[^monkeys]: Brown, Juravsky, Ehrlich, Clark, Le, Ré and Mirhoseini, *Large Language Monkeys:
    Scaling Inference Compute with Repeated Sampling* (arXiv 2407.21787) — "Scaling Repeated
    Sampling"; "Repeated Sampling Can Help Balance Performance and Cost"; "Harnessing Repeated
    Sampling Requires Precision"; "Verifiers and Software Tasks: Two Cautionary Tales".
[^monkeys-power-laws]: Schaeffer, Kazdan, Hughes et al., *How Do Large Language Monkeys Get
    Their Power (Laws)?* (ICML 2025; arXiv 2502.17578) — "Should Power Law Scaling Be
    Expected?"; "A New Distributional Estimator for Predicting Power Law Scaling".
[^pass-k-prediction]: Kazdan, Schaeffer, Allouah et al., *Efficient Prediction of Pass@k Scaling
    in Large Language Models* (arXiv 2510.05197) — abstract and method.
[^keep-guessing]: Yona, Honovich, Levy and Aharoni, *Keep Guessing? When Considering Inference
    Scaling, Mind the Baselines* (NAACL; arXiv 2410.15466) — results on MATH and
    EntityQuestions.
[^zebralogic]: Lin, Le Bras, Richardson et al., *ZebraLogic: On the Scaling Limits of LLMs for
    Logical Reasoning* (ICML 2025; arXiv 2502.01100) — introduction; Best-of-N sampling
    analysis.
[^compute-optimal]: Snell, Lee, Xu and Kumar, *Scaling LLM Test-Time Compute Optimally can be
    More Effective than Scaling Model Parameters* (arXiv 2408.03314) — "Estimating Question
    Difficulty for Compute-Optimal Scaling"; "Analysis Results: Test-Time Scaling for Search
    with Verifiers"; compute-optimal revisions; exchanging pretraining and test-time compute.
[^art-of-tts]: Agarwal, Sengupta and Chakraborty, *The Art of Scaling Test-Time Compute for
    Large Language Models* (arXiv 2512.02008) — "Beam search shows inverse or no scaling";
    "Correlation of trace length with quality"; "The Recipe".
[^bon-coverage]: Huang, Block, Liu, Jiang, Foster and Krishnamurthy, *Is Best-of-N the Best of
    Them? Coverage, Scaling, and Optimality in Inference-Time Alignment* (ICML 2025; arXiv
    2503.21878) — "Contributions"; experiments.
[^mbr-bon]: Jinnai, Morimura, Ariu and Abe, *Regularized Best-of-N Sampling with Minimum Bayes
    Risk Objective for Language Model Alignment* (NAACL; arXiv 2404.01054) — "Minimum Bayes Risk
    Objective is a Proximity Regularizer"; experiments.
[^srbon]: Ichihara, Jinnai, Morimura et al., *Evaluation of Best-of-N Sampling Strategies for
    Language Model Alignment* (TMLR 2025; arXiv 2502.12668) — abstract.
[^carbon]: Tang, Chen and Cavallaro, *CarBoN: Calibrated Best-of-N Sampling Improves Test-time
    Reasoning* (arXiv 2510.15674) — abstract and experiments.
[^treebon]: Qiu, Lu, Zeng et al., *TreeBoN: Enhancing Inference-Time Alignment with Speculative
    Tree-Search and Best-of-N Sampling* (EMNLP; arXiv 2410.16033) — abstract and experiments.
[^self-certainty]: Kang, Zhao and Song, *Scalable Best-of-N Selection for Large Language Models
    via Self-Certainty* (NeurIPS 2025; arXiv 2502.18581) — abstract and experiments.
[^sample-scrutinize]: Zhao, Awasthi and Gollapudi, *Sample, Scrutinize and Scale: Effective
    Inference-Time Search by Scaling Verification* (ICML 2025; arXiv 2502.01839) — "Scaling
    Trends of Sampling-Based Search"; "Implicit Scaling"; "Effective Self-Verification in Natural
    Language"; compute; verification benchmark.
[^mav]: Lifshitz, McIlraith and Du, *Multi-Agent Verification: Scaling Test-Time Compute with
    Multiple Verifiers* (arXiv 2502.20379) — "Aspect Verifiers"; "MAV Enables Scaling Along Two
    Dimensions".
[^eval-time]: Kim, Wu, Lee et al., *Scaling Evaluation-Time Compute with Reasoning Models as
    Evaluators* (ACL; arXiv 2503.19877) — introduction; "Evaluation-Time Scaling Trends for
    Process Evaluation".
[^genprm]: Zhao, Liu, Zhang et al., *GenPRM: Scaling Test-Time Compute of Process Reward Models
    via Generative Reasoning* (AAAI; arXiv 2504.00891) — abstract; method.
[^spct]: Liu, Wang, Xu et al., *Inference-Time Scaling for Generalist Reward Modeling* (arXiv
    2504.02495) — introduction; SPCT; inference-time versus training-time scaling.
[^dcr]: Wen, Chen, Bilal et al., *Divergent-Convergent Reasoning: Scaling Test-Time Compute
    through Structured Solution Reconciliation* (arXiv 2608.15303) — "Methodology"; "Result 1";
    "Result 2"; dispersion analysis.
[^modelswitch]: Chen, Xun, Zhou et al., *Do We Truly Need So Many Samples? Multi-LLM Repeated
    Sampling Efficiently Scales Test-Time Compute* (AAAI; arXiv 2504.00762) — "ModelSwitch";
    experiments on efficacy, efficiency, debate baselines and number of models.
[^overthinking]: Zhou, Ling, Chen et al., *When More Thinking Hurts: Overthinking in LLM
    Test-Time Compute Scaling* (ACL 2026; arXiv 2604.10739) — "Marginal Utility Results"; "Flip
    Event Analysis"; cost-aware evaluation; limitations.
[^tops]: Yang, Ma, Lin and Wei, *Towards Thinking-Optimal Scaling of Test-Time Compute for LLM
    Reasoning* (NeurIPS 2025; arXiv 2502.18080) — "The impact of scaling efforts on the
    effectiveness of test-time scaling".
[^archon]: Saad-Falcon, Gamarra Lafuente, Natarajan et al., *Archon: An Architecture Search
    Framework for Inference-Time Techniques* (ICML 2025; arXiv 2409.15254) — LLM components;
    "Combining the LLM Components"; "Architecture Search Algorithms"; limitations.
[^agents-tts]: Zhu, Li, Wu et al., *Scaling Test-time Compute for LLM Agents* (arXiv 2506.12928)
    — parallel sampling, reflection, merging and rollout-diversity results.
[^codemonkeys]: Ehrlich, Brown, Juravsky, Clark, Ré and Mirhoseini, *CodeMonkeys: Scaling
    Test-Time Compute for Software Engineering* (arXiv 2501.14723) — "Designing a SWE-bench
    Solver that Scales Test-Time Compute"; cost table; selection results; Barrel of Monkeys.
[^agenttts]: Wang, Liu, Dai et al., *AgentTTS: Large Language Model Agent for Test-time
    Compute-optimal Scaling Strategy in Complex Tasks* (NeurIPS 2025; arXiv 2508.00890) —
    "Insights of Test-time Scaling on Multi-stage Complex Tasks".
[^spec-tts]: Sun, Li, Li et al., *Scaling Up, Speeding Up: A Benchmark of Speculative Decoding
    for Efficient LLM Test-Time Scaling* (arXiv 2509.04474) — n-gram and hybrid results.
[^m1-mamba]: Wang, Li, Paliotta, Ritter, Rush and Dao, *M1: Towards Scalable Test-Time Compute
    with Mamba Reasoning Models* (arXiv 2504.10449) — abstract.
[^mobile-npu]: Hao, Wei, Wang et al., *Scaling LLM Test-Time Compute with Mobile NPU on
    Smartphones* (EuroSys; arXiv 2509.23324) — abstract.
[^autellix]: Luo, Shi, Cai et al., *Autellix: An Efficient Serving Engine for LLM Agents as
    General Programs* (arXiv 2502.13965) — "Motivation"; "Program-Aware Scheduler"; "Load
    Balancer"; "Evaluation".
[^inference-aware-ft]: Chow, Tennenholtz, Gur et al., *Inference-Aware Fine-Tuning for
    Best-of-N Sampling in Large Language Models* (ICLR 2025; arXiv 2412.15287) — abstract.
[^rethinking-ft]: Chen, Raventos, Cheng, Ganguli and Druckmann, *Rethinking Fine-Tuning when
    Scaling Test-Time Compute: Limiting Confidence Improves Mathematical Reasoning* (NeurIPS
    2025; arXiv 2502.07154) — misalignment of cross-entropy with pass@N.
[^bond]: Sessa, Dadashi, Hussenot et al., *BOND: Aligning LLMs with Best-of-N Distillation*
    (ICLR 2025; arXiv 2407.14622) — abstract.
[^bonbon]: Gui, Garbacea and Veitch, *BoNBoN Alignment for Large Language Models and the
    Sweetness of Best-of-n Sampling* (NeurIPS 2024; arXiv 2406.00832) — abstract.
[^recurrent-depth]: Geiping, McLeish, Jain et al., *Scaling up Test-Time Compute with Latent
    Reasoning: A Recurrent Depth Approach* (NeurIPS 2025; arXiv 2502.05171) — abstract.
[^ttc-survey]: Ke, Jiao, Ming et al., *A Survey of Frontiers in LLM Reasoning: Inference
    Scaling, Learning to Reason, and Agentic Systems* (TMLR 2025; arXiv 2504.09037) — abstract.
[^alphacode2]: AlphaCode Team, Google DeepMind, *AlphaCode 2 Technical Report* (2023-12-06) —
    "Sampling"; "Filtering"; "Clustering"; "Scoring Model"; "Evaluation"; "Discussion and
    Conclusion".
[^gsm8k-verifiers]: Cobbe, Kosaraju, Bavarian, Chen, Jun, Kaiser et al., *Training Verifiers to
    Solve Math Word Problems* (arXiv 2110.14168) — "Verification"; "Verification Ablations";
    "Test Time Compute".
[^lets-verify]: Lightman, Kosaraju, Burda, Edwards, Baker, Lee et al., *Let's Verify Step by Step*
    (ICLR 2024; arXiv 2305.20050) — "Large-scale Supervision"; "Active Learning".
[^math-shepherd]: Wang, Li, Shao, Xu, Dai, Li et al., *Math-Shepherd: Verify and Reinforce LLMs
    Step-by-step without Human Annotations* (ACL 2024; arXiv 2312.08935) — "Automatic Process
    Annotation"; "Main Results".
[^weaver]: Saad-Falcon, Buchanan, Chen, Huang, McLaughlin, Bhathal et al., *Shrinking the
    Generation-Verification Gap with Weak Verifiers* (arXiv 2506.18203) — introduction; "How to
    aggregate multiple verifiers".
[^deepseekmath]: Shao, Wang, Zhu, Xu, Song, Zhang et al., *DeepSeekMath: Pushing the Limits of
    Mathematical Reasoning in Open Language Models* (arXiv 2402.03300) — GRPO; Maj@K and Pass@K
    after RL.
[^kimi]: Kimi Team, Du, Gao, Xing, Jiang, Chen et al., *Kimi k1.5: Scaling Reinforcement Learning
    with LLMs* (arXiv 2501.12599) — introduction; "Length Penalty"; long2short.

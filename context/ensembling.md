---
type: Design
title: Ensembling — combining several models' answers
description: What the LLM-ensembling literature says for drome — the best model varies by question, quality before diversity, choosing the members of an ensemble, how answers are combined (voting, ranking, synthesis), ensembling below the answer on local models, what ensembles cost to serve, ensembles in applied systems, fusing models by training, and the limits of the evidence.
tags: [speculation, fuse, ensembling, mixture-of-agents, model-choice]
status: stable
generated: { by: claude-opus-5, at: 2026-09-17T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: llm-blender
    resource: raw/llm-blender/llm-blender.tex
  - id: moa
    resource: raw/ensembling/mixture-of-agents.tex
  - id: self-moa
    resource: raw/ensembling/rethinking-mixture-agents-mixing-different-large.tex
  - id: sc-moa
    resource: raw/ensembling/beyond-consensus-trace-level-synthesis-mixture.tex
  - id: collab-law
    resource: raw/ensembling/law-multi-model-collaboration-scaling-limits.tex
  - id: mi-selection
    resource: raw/ensembling/don-t-always-pick-highest-performing.tex
  - id: complementary-moa
    resource: raw/ensembling/mixture-complementary-agents-robust-llm-ensemble.tex
  - id: best-of-infinity
    resource: raw/ensembling/best-infty-asymptotic-performance-test-time.tex
  - id: more-agents
    resource: raw/ensembling/more-agents-all-you-need.tex
  - id: topla
    resource: raw/ensembling/llm-topla-efficient-llm-ensemble-by.tex
  - id: graph-of-agents
    resource: raw/ensembling/graph-agents-graph-based-framework-multi.tex
  - id: peer-review
    resource: raw/ensembling/scoring-reasoning-selecting-best-ensembling-large.tex
  - id: smoa
    resource: raw/ensembling/smoa-improving-multi-agent-large-language.tex
  - id: rmoa
    resource: raw/ensembling/rmoa-optimizing-mixture-agents-through-diversity.tex
  - id: dipper
    resource: raw/ensembling/dipper-diversity-prompts-producing-large-language.tex
  - id: uaf
    resource: raw/ensembling/uncertainty-aware-fusion-ensemble-framework-mitigating.tex
  - id: cool-fusion
    resource: raw/ensembling/cool-fusion-fuse-large-language-models.tex
  - id: der
    resource: raw/ensembling/efficient-dynamic-ensembling-multiple-llm-experts.tex
  - id: gac
    resource: raw/ensembling/breaking-ceiling-llm-community-by-treating.tex
  - id: unite
    resource: raw/ensembling/determine-then-ensemble-necessity-top-k.tex
  - id: safe
    resource: raw/ensembling/when-ensemble-identifying-token-level-points.tex
  - id: core
    resource: raw/ensembling/harnessing-consistency-robust-test-time-llm.tex
  - id: mixture-model-ensemble
    resource: raw/ensembling/rethinking-llm-ensembling-from-perspective-mixture.tex
  - id: eva
    resource: raw/ensembling/bridging-gap-between-different-vocabularies-llm.tex
  - id: deepen
    resource: raw/ensembling/ensemble-learning-heterogeneous-large-language-models.tex
  - id: sweetspan
    resource: raw/ensembling/hit-sweet-spot-span-level-ensemble.tex
  - id: specem
    resource: raw/ensembling/specem-training-free-llm-ensembling-iterative.tex
  - id: fusionroute
    resource: raw/ensembling/token-level-llm-collaboration-fusionroute.tex
  - id: le-mcts
    resource: raw/ensembling/ensembling-large-language-models-process-reward.tex
  - id: moa-finance
    resource: raw/ensembling/moa-all-you-need-building-llm.tex
  - id: verimoa
    resource: raw/ensembling/verimoa-mixture-agents-framework-spec-hdl.tex
  - id: peranssumm
    resource: raw/ensembling/yalenlp-peranssumm-2025-multi-perspective-integration.tex
  - id: llm-chemistry
    resource: raw/ensembling/llm-chemistry-estimation-multi-llm-recommendation.tex
  - id: chemistry-medication
    resource: raw/ensembling/multi-llm-collaboration-medication-recommendation.tex
  - id: fusellm
    resource: raw/ensembling/knowledge-fusion-large-language-models.tex
  - id: llm-ensemble-survey
    resource: raw/surveys/harnessing-multiple-large-language-models-survey.tex
  - id: mec-survey
    resource: raw/surveys/merge-ensemble-cooperate-survey-collaborative-strategies.tex
  - id: ensemble-codegen-survey
    resource: raw/surveys/ensemble-learning-large-language-models-text.tex
---

# Ensembling — combining several models' answers

drome's [fuse](/context/speculation-and-fuse.md) reduces several attempts at one task to one
result; when those attempts come from different models, fuse is an ensemble. The LLM-ensembling
literature asks three questions drome must answer: which models to include, how to combine what
they produce, and at what grain — whole answers, reasoning traces, spans or single tokens. It
overlaps with [test-time compute](/context/test-time-compute.md), which covers how many attempts
to make, and [model choice](/context/model-choice.md), which covers picking one model instead of
several.

**Origin:** created 2026-09-17 while distilling `raw/ensembling/` and `raw/llm-blender/` in one
pass, for the owner's review. Mixture-of-Agents was cited earlier in speculation and fuse.

**Revised 2026-09-17 (later):** how three surveys in `raw/surveys/` divide the field.

## The best model varies by question

Among eleven open models answering 5,000 instructions, the model ranked best overall was the best
answer for only 21% of them, and a mid-ranked model was at least as good as both leaders on
about 40%.[^llm-blender] On AIME 2025, majority voting over many samples scored 90.0%
for one model and 73.0% for a weaker one, and 93.3% for the two combined: a weaker model helps
where it solves what the stronger one misses.[^best-of-infinity] In the limit, choosing the best
of 71 open base models for each text lowered the achievable language-modelling loss floor by 43%
against any single model, and ensembles drawn from different families did better than those
drawn from one family at the same total size — though that ideal chooser does not
exist.[^collab-law]

## Quality before diversity

That complementarity is real does not make mixing models the best use of a budget. Self-MoA
replaced Mixture-of-Agents' six different proposers with six samples from the single best one
and scored 6.6 points higher on the benchmark Mixture-of-Agents was built on. With three models
each specialised in one task, sampling the best model for each task beat all thirteen mixed
configurations on every task, by 3.8 points on average. Across more than two hundred
configurations, results rose with both the average quality of the proposers and their diversity,
but quality mattered more on all three benchmarks; mixing in weaker models lowered average
quality more than it added diversity. Mixing won only where the models were of similar quality
and differed in strengths, and then by less than half a point.[^self-moa] This qualifies
Mixture-of-Agents' own finding that six different models beat six samples from one, which did
not say which model was sampled; Self-MoA sampled the strongest.[^moa][^self-moa]

The same pattern appears elsewhere. With reasoning traces synthesised by an aggregator, shrinking
the proposers from 120B to 8B parameters cut GPQA accuracy from 73% to 31%, while shrinking only
the aggregator cost 2.5 points, and a flat mix degraded by 6.1 points as weak models
joined.[^sc-moa] Combining next-token probabilities helped the weaker of two models and hurt the
stronger unless their accuracy was within about ten points.[^unite]

## Choosing the members

When models make the same mistakes, adding more stops helping. Treating each model as a noisy
channel, correlated errors leave a floor that no number of members removes; choosing members to
maximise information about the right answer — which favours different families over the top few
by accuracy — beat picking the most accurate models at the same query budget on two
question-answering tasks and one sentiment task.[^mi-selection] A member's value also depends on
the model that combines the answers: rules that rank proposers by accuracy or by diversity
worked only in some pools and failed unpredictably in others, while selecting by measured
complementarity with the other proposers and the summariser, on a small labelled set, gave the
best accuracy for the cost.[^complementary-moa] Smaller selected sub-ensembles outperformed the
full pool,[^topla] and picking three relevant models from six by their model cards beat methods
using all six.[^graph-of-agents] Measuring how pairs of models help or hinder each other across
rounds of answering and critique — their "chemistry" — was possible only when their accuracy
differed; selecting by it gained 14.9% at five models on one classification task, changed
nothing on program repair, where results were already saturated, and lost 30% at three models on
clinical summaries, from trials of ten records each.[^llm-chemistry] A follow-up applied it to
medication recommendation on ten synthetic cases, mixing API and locally served models, and
noted that calls to remote models sometimes failed to complete.[^chemistry-medication]

Diversity can also come from one model. Several prompts chosen for diversity turned three
copies of a 1.5B math model into an ensemble that beat a 7B model.[^dipper] Paraphrasing the
question, however, did not make a model's errors less correlated than plain resampling — the
gain from combining such attempts came from their reasoning differing, not their mistakes — and
no amount of rephrasing supplies knowledge the model lacks.[^sc-moa] How drome's attempts should
differ is kept open in [speculation and fuse](/context/speculation-and-fuse.md).

## How answers are combined

- **Voting.** Sampling and voting alone improved results as agents were added, up to 40: a 13B
  model with 15 agents matched a 70B model on grade-school math. Relative gains were larger for
  weaker models and harder tasks, but in a synthetic task fell again once it became too
  hard.[^more-agents] Stopping when the leading answer is statistically settled matched ten
  fixed samples with three on average, and a hundred with about ten, as read from a figure; the
  text says only "substantially fewer samples".[^best-of-infinity]
- **Ranking.** Comparing two candidates jointly ranked better than scoring each alone, and one
  pass of pairwise comparisons keeps the cost linear in the number of candidates.[^llm-blender]
  Letting every available model judge every candidate, and combining the scores, selected better
  than similarity-based methods without any labels.[^peer-review]
- **Weighting by self-knowledge.** Models differ both in accuracy and in how well they know when
  they are wrong; weighting by both raised factual accuracy by 8% over earlier hallucination
  defences.[^uaf]
- **Synthesis.** An aggregator that writes a new answer from the candidates beat one that only
  picks among them.[^moa] Reading full reasoning traces, an aggregator corrected answers even
  when every agent agreed — on GPQA, 12 corrections against 5 new errors; on a subset of BBH, 16
  against 5 — so gating synthesis on consensus leaves gains unused. With a weak aggregator the
  advantage disappeared.[^sc-moa] Some models are good proposers and poor aggregators.[^moa]
- **Layers, and cutting them short.** Mixture-of-Agents stacks proposer layers; a two-layer
  version kept most of the gain.[^moa] Passing only a few selected responses forward and
  stopping when proposers agree kept quality at lower cost;[^smoa] two or three diverse
  responses per layer did better than four or five.[^rmoa] Routing a question through models one
  after another, each seeing the previous answers, used fewer calls than asking all.[^der]

This is fuse's design space; [speculation and fuse](/context/speculation-and-fuse.md) records the
gap between what attempts contain and what fuse recovers.

## Below the answer

Ensembles can also combine models while they generate — averaging next-token probabilities, or
choosing among spans or reasoning steps. These methods need each model's token probabilities,
so for drome they apply only to models it serves itself.

- **Vocabularies differ.** Different tokenizers must be aligned before probabilities can be
  combined, by learned mappings or a shared representation space;[^eva][^deepen] with vocabularies
  above 120,000 tokens, full alignment is memory-heavy, and combining only the union of each
  model's top few tokens avoids it.[^unite]
- **Few positions matter.** Most tokens do not affect the answer, so ensembling only uncertain
  positions was better and faster;[^gac] in long reasoning, ensembling at every token *hurt*,
  because tokens chosen by the ensemble broke other models' tokenisation, while ensembling at
  under 1% of positions — chosen by tokenizer agreement and model disagreement — gained accuracy
  and speed.[^safe] Down-weighting inconsistent tokens and unconfident models made such ensembles
  more robust.[^core]
- **Cheaper forms.** Sampling one member per token gives the ensemble's distribution with one
  forward pass, 1.78–2.68× faster, and shows ensembling to be a kind of per-token
  routing;[^mixture-model-ensemble] a light router can pick a model per token and correct its
  output.[^fusionroute] Spans drafted by one model and checked by others,[^sweetspan][^specem]
  and tree search over reasoning steps written by different models,[^le-mcts] work at coarser
  grain. Text-level fusion across tokenizers, with models reranking each other's segments, raised
  GSM8K accuracy by 17.4% over its three source models.[^cool-fusion]

## What ensembles cost to serve

Several Mixture-of-Agents configurations matched GPT-4 Turbo at about half its price.[^moa] In
production retrieval at an asset manager, a layered ensemble of small models cost roughly as much
as one model on endpoints billed by uptime, but needed at least two concurrent endpoints per user;
the whole system cost under $8,000 a month for a research team and searched over 30,000 documents
in under a minute.[^moa-finance] Adaptive stopping, sparse layers and early termination above cut
calls further.[^best-of-infinity][^smoa][^rmoa]

## Ensembles in applied systems

- **Hardware description code.** VeriMoA kept every intermediate answer from every layer and
  ranked them all, instead of passing only the last layer on, so that noise from one layer did not
  propagate; it made candidates differ by generating C++ or Python first and translating. Pass@1
  rose 15–30% across models, and small models matched larger or fine-tuned ones.[^verimoa]
- **Summarising health forums.** A two-layer ensemble raised LLaMA-3.3-70B's scores by 28% and 32%
  but stayed below GPT-4o used directly.[^peranssumm] An ensemble of weaker models is not a
  substitute for a stronger one by default.

## How the surveys divide the field

Three surveys sort the same methods in different ways.

- **By when the models combine.** Before inference (choosing a model), during inference
  (combining at each token or span) or after (choosing or merging answers). Finer
  granularity uses more of each model's information but is slower, and choosing models
  before inference still needs labelled data about each model's competence.[^llm-ensemble-survey]
- **By what is combined.** Merging parameters (only for compatible architectures),
  ensembling outputs, or cooperating on a task.[^mec-survey]
- **By method.** Weight merging, knowledge fusion, mixture of experts, reward ensembles,
  output ensembles, routing and cascading. The choice follows the constraint: compute favours
  merging and routing, production cost favours cascading and routing, and preference
  alignment needs reward ensembles.[^ensemble-codegen-survey]

## Fusing models by training

Several models' output distributions can also be distilled into one model, which then carries
their combined strengths at the cost of a single model at inference.[^fusellm] This belongs with
the [path back into the models](/context/problems/no-feedback-to-models.md).

## Limits

Much of the evidence for synthesis comes from instruction-following benchmarks scored by an LLM
judge.[^moa][^self-moa][^llm-blender] Most selection results use multiple-choice or short-answer
tasks.[^mi-selection][^more-agents] The loss-floor result assumes a perfect per-text
chooser.[^collab-law] The trace-synthesis corrections are small counts, one of them not
significant.[^sc-moa] Several papers here are preprints.

[^llm-blender]: Jiang, Ren and Lin, *LLM-Blender: Ensembling Large Language Models with Pairwise
    Ranking and Generative Fusion* (ACL 2023; arXiv 2306.02561) — introduction; "PairRanker";
    results on MixInstruct.
[^moa]: Wang, Wang, Athiwaratkun, Zhang and Zou, *Mixture-of-Agents Enhances Large Language
    Model Capabilities* (ICLR 2025; arXiv 2406.04692) — method; AlpacaEval 2.0 results;
    comparison with an LLM ranker; roles of aggregators and proposers; "Budget and Token
    Analysis".
[^self-moa]: Li, Lin, Xia and Jin, *Rethinking Mixture-of-Agents: Is Mixing Different Large
    Language Models Beneficial?* (TMLR; arXiv 2502.00674) — "Is Ensembling Different LLMs
    Beneficial?"; "The Quality-Diversity Trade-off"; "When Mixed-MoA Outperforms Self-MoA?".
[^sc-moa]: Fadnavis, Kanakaraj and Wyss, *Beyond Consensus: Trace-Level Synthesis in Mixture of
    Agents* (arXiv 2605.29116) — "The Aggregation Paradox"; scaling across models; limitations.
[^collab-law]: Lu, Zhang, Yuan, Shao et al., *The Law of Multi-Model Collaboration: Scaling
    Limits of Model Ensembling for Large Language Models* (arXiv 2512.23340) — "Law of
    Multi-model Collaboration"; "Asymptotic Loss Floors".
[^mi-selection]: Turkmen, Buyukates and Bastopcu, *Don't Always Pick the Highest-Performing
    Model: An Information Theoretic View of LLM Ensemble Selection* (arXiv 2602.08003) —
    "Information-Theoretic Analysis of Ensemble Selection"; experiments.
[^complementary-moa]: Zhang, Lu, Zhang, Gao, Xia and Yu, *Mixture of Complementary Agents for
    Robust LLM Ensemble* (arXiv 2605.24048) — introduction; "Limitations of Previous Ideas";
    experiments.
[^best-of-infinity]: Komiyama, Oba and Oyamada, *Best-of-∞ — Asymptotic Performance of Test-Time
    LLM Ensembling* (arXiv 2509.21091) — introduction; finite-sample procedure; experiments.
[^more-agents]: Li, Zhang, Yu, Fu and Ye, *More Agents Is All You Need* (TMLR 2024; arXiv
    2402.05120) — "Experimental Results"; "Robustness"; "Isolation".
[^topla]: Tekin, Ilhan, Huang, Hu and Liu, *LLM-TOPLA: Efficient LLM Ensemble by Maximising
    Diversity* (EMNLP; arXiv 2410.03953) — abstract; method.
[^graph-of-agents]: Yun, Peng, Li et al., *Graph-of-Agents: A Graph-based Framework for
    Multi-Agent LLM Collaboration* (ICLR 2026; arXiv 2604.17148) — introduction; experiments.
[^peer-review]: Chen, Ji, Mao et al., *Scoring, Reasoning, and Selecting the Best! Ensembling
    Large Language Models via a Peer-Review Process* (arXiv 2512.23213) — abstract; method;
    benchmark suite.
[^smoa]: Li, Tan, Qian et al., *SMoA: Improving Multi-agent Large Language Models with Sparse
    Mixture-of-Agents* (PAKDD; arXiv 2411.03284) — "Response Selection"; "Early Stopping with
    Moderator"; scaling.
[^rmoa]: Xie, Han, Shi et al., *RMoA: Optimizing Mixture-of-Agents through Diversity
    Maximization and Residual Compensation* (ACL 2025; arXiv 2505.24442) — method; ablations on
    response number.
[^dipper]: Lau, Hu, Liu, Chen et al., *Dipper: Diversity in Prompts for Producing Large Language
    Model Ensembles in Reasoning Tasks* (EMNLP; arXiv 2412.15238) — abstract; experiments.
[^uaf]: Dey, Merugu and Kaveri, *Uncertainty-Aware Fusion: An Ensemble Framework for Mitigating
    Hallucinations in Large Language Models* (The Web Conference 2025; arXiv 2503.05757) —
    contributions; experiments.
[^cool-fusion]: Liu, Quan, Pan, Wu, Chen and Lin, *Cool-Fusion: Fuse Large Language Models
    without Training* (ACL; arXiv 2407.19807) — abstract; method.
[^der]: Hu, Wang, Zhang et al., *Efficient Dynamic Ensembling for Multiple LLM Experts* (IJCAI;
    arXiv 2412.07448) — abstract; method.
[^gac]: Yu, Kuo, Ye, Chang and Li, *Breaking the Ceiling of the LLM Community by Treating Token
    Generation as a Classification for Ensembling* (EMNLP Findings; arXiv 2406.12585) —
    abstract; key-token ensembling.
[^unite]: Yao, Wu, Liu et al., *Determine-Then-Ensemble: Necessity of Top-k Union for Large
    Language Model Ensembling* (ICLR; arXiv 2410.03777) — "Understanding Model Ensembling from
    Model Capacity, Vocabulary Size and Task".
[^safe]: Yun, Ki, Lee and Yang, *When to Ensemble: Identifying Token-Level Points for Stable and
    Fast LLM Ensembling* (arXiv 2510.15346) — introduction; "SAFE"; experiments.
[^core]: Zeng, Yu, Lin et al., *Harnessing Consistency for Robust Test-Time LLM Ensemble* (arXiv
    2510.13855) — abstract; method.
[^mixture-model-ensemble]: Fu, Jiang, Wu et al., *Rethinking LLM Ensembling from the Perspective
    of Mixture Models* (arXiv 2605.00419) — abstract; method.
[^eva]: Xu, Lu and Zhang, *Bridging the Gap between Different Vocabularies for LLM Ensemble*
    (NAACL 2024; arXiv 2404.09492) — abstract; method.
[^deepen]: Huang, Feng, Li et al., *Ensemble Learning for Heterogeneous Large Language Models
    with Deep Parallel Collaboration* (NeurIPS 2024; arXiv 2404.12715) — abstract; method.
[^sweetspan]: Xu, Chen, Wu and Zhang, *Hit the Sweet Spot! Span-Level Ensemble for Large
    Language Models* (COLING 2025; arXiv 2409.18583) — abstract; method.
[^specem]: Lv, Liu, Tang et al., *SpecEM: Training-Free LLM Ensembling via Iterative Drafting,
    Verification, and Online Feedback* (arXiv 2412.07380) — abstract; method.
[^fusionroute]: Xiong, Zhou, Zeng et al., *Token-Level LLM Collaboration via FusionRoute* (arXiv
    2601.05106) — abstract; theoretical analysis.
[^le-mcts]: Park, Liu, Gong and Choi, *Ensembling Large Language Models with Process
    Reward-Guided Tree Search for Better Complex Reasoning* (NAACL 2025; arXiv 2412.15797) —
    abstract; experiments.
[^moa-finance]: Chen, Zeng, Raghunathan, Huang and Kim, *MoA is All You Need: Building LLM
    Research Team using Mixture of Agents* (arXiv 2409.07487) — "Cost & Scale".
[^verimoa]: Ping, Bhattacharjee, Zhang et al., *VeriMoA: A Mixture-of-Agents Framework for
    Spec-to-HDL Generation* (arXiv 2510.27617) — method; experiments.
[^peranssumm]: Jang, Li and Cohan, *YaleNLP @ PerAnsSumm 2025: Multi-Perspective Integration via
    Mixture-of-Agents for Enhanced Healthcare QA Summarization* (CL4Health workshop 2025; arXiv
    2504.03932) — abstract; results.
[^fusellm]: Wan, Huang, Cai, Quan, Bi and Shi, *Knowledge Fusion of Large Language Models* (ICLR
    2024; arXiv 2401.10491) — abstract; method.
[^llm-chemistry]: Sanchez and Hitaj, *LLM Chemistry Estimation for Multi-LLM Recommendation* (arXiv
    2510.03930) — "Computing LLM Chemistry"; experiments.
[^chemistry-medication]: Sanchez, Hitaj, Bergmann and Briesemeister, *Multi-LLM Collaboration for
    Medication Recommendation* (arXiv 2512.05066) — "Experimental Setup"; "Protocol".
[^llm-ensemble-survey]: Chen, Li, Chen, Li, Sun, Luo et al., *Harnessing Multiple Large Language
    Models: A Survey on LLM Ensemble* (arXiv 2502.18036) — "Discussion".
[^mec-survey]: Lu, Pang, Xiao, Zhu, Xia and Zhang, *Merge, Ensemble, and Cooperate! A Survey on
    Collaborative Strategies in the Era of Large Language Models* (arXiv 2407.06089) —
    introduction; "Challenges and Future Directions".
[^ensemble-codegen-survey]: Ashiga, Jie, Wu, Voskanyan, Dinmohammadi, Brookes et al., *Ensemble
    Learning for Large Language Models in Text and Code Generation: A Survey* (IEEE Transactions
    on Artificial Intelligence; arXiv 2503.13505) — trade-offs; conclusion.

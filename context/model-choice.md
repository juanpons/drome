---
type: Design
title: Model choice — routing and cascades
description: Choosing which model runs a task — routing before a model runs, or cascading from a cheap model to a costly one after it has — why the choice pays, which signal decides, how thresholds are set, when to abstain or hand to a person, cascades that learn, how routers fare on independent benchmarks, noisy labels, new models, learning while serving, several calls per task, routing across turns and agents, the serving layer, policies, where a query may be sent, and the limits of the evidence.
tags: [scheduling, routing, cascades, cost, model-choice]
status: stable
generated: { by: claude-opus-5, at: 2026-09-17T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: frugalgpt
    resource: raw/cascades/frugalgpt.tex
  - id: model-cascading
    resource: raw/cascades/model-cascading-towards-jointly-improving-efficiency.tex
  - id: cascade-routing
    resource: raw/cascades/unified-approach-routing-cascading-llms.tex
  - id: escalation
    resource: raw/cascades/escalation-worth-it-decision-theoretic-characterization.tex
  - id: automix
    resource: raw/cascades/automix-automatically-mixing-language-models.tex
  - id: token-uncertainty
    resource: raw/cascades/language-model-cascades-token-level-uncertainty.tex
    author: org:Google
  - id: ucci
    resource: raw/cascades/ucci-calibrated-uncertainty-cost-optimal-llm.tex
  - id: rational-tuning
    resource: raw/cascades/rational-tuning-llm-cascades-probabilistic-modeling.tex
  - id: conformal-cascade
    resource: raw/cascades/conformal-cascade-distribution-free-accuracy-guarantees.tex
  - id: mot-cascade
    resource: raw/cascades/large-language-model-cascades-mixture-thoughts.tex
  - id: abc
    resource: raw/cascades/agreement-based-cascading-efficient-inference.tex
  - id: semantic-cascade
    resource: raw/cascades/semantic-agreement-enables-efficient-open-ended.tex
  - id: early-abstention
    resource: raw/cascades/cost-saving-llm-cascades-early-abstention.tex
  - id: human-cascade
    resource: raw/cascades/cascaded-language-models-cost-effective-human.tex
  - id: inter-cascade
    resource: raw/cascades/from-deferral-learning-online-context-knowledge.tex
  - id: p3defer
    resource: raw/cascades/privacy-preserved-llm-cascade-cot-enhanced.tex
  - id: forced-deferral
    resource: raw/cascades/forced-deferral-manipulating-routing-decisions-multimodal.tex
  - id: routellm
    resource: raw/routing/routellm-learning-route-llms-preference-data.tex
  - id: hybrid-llm
    resource: raw/routing/hybrid-llm-cost-efficient-quality-aware.tex
  - id: benchmark-routing
    resource: raw/routing/large-language-model-routing-benchmark-datasets.tex
  - id: multiple-minds
    resource: raw/routing/harnessing-power-multiple-minds-lessons-learned.tex
  - id: routerbench
    resource: raw/routing/routerbench-benchmark-multi-llm-routing-system.tex
  - id: llmrouterbench
    resource: raw/routing/llmrouterbench-massive-benchmark-unified-framework-llm.tex
  - id: knn-routing
    resource: raw/routing/rethinking-predictive-modeling-llm-routing-when.tex
  - id: routerarena
    resource: raw/routing/routerarena-open-platform-comprehensive-comparison-llm.tex
  - id: robust-routers
    resource: raw/routing/robust-router-llms-analysis-fragility-llm.tex
  - id: mmr-bench
    resource: raw/routing/mmr-bench-comprehensive-benchmark-multimodal-llm.tex
  - id: relope
    resource: raw/routing/relope-kl-regularized-lora-probes-multimodal.tex
  - id: dars
    resource: raw/routing/from-sampled-outcomes-capability-distributions-rethinking.tex
  - id: unsolvability
    resource: raw/routing/unsolvability-ceiling-multi-llm-routing-empirical.tex
  - id: routejudge
    resource: raw/routing/routejudge-open-platform-reproducible-preference-aware.tex
  - id: tagrouter
    resource: raw/routing/tagrouter-learning-route-llms-tags.md
  - id: uniroute
    resource: raw/routing/universal-model-routing-efficient-llm-inference.tex
    author: org:Google
  - id: irt-router
    resource: raw/routing/irt-router-effective-interpretable-multi-llm.tex
  - id: lock-in
    resource: raw/routing/breaking-model-lock-cost-efficient-zero.tex
  - id: icl-router
    resource: raw/routing/icl-router-context-learned-model-representations.tex
  - id: routeprofile
    resource: raw/routing/routeprofile-graph-based-profiling-cold-start.tex
  - id: trouter
    resource: raw/routing/task-aware-llm-routing-multi-level.tex
  - id: pilot
    resource: raw/routing/adaptive-llm-routing-under-budget-constraints.tex
  - id: dueling
    resource: raw/routing/llm-routing-dueling-feedback.tex
  - id: causal-routing
    resource: raw/routing/causal-llm-routing-end-end-regret.tex
  - id: eagle
    resource: raw/routing/eagle-efficient-training-free-router-multi.tex
  - id: online-budget
    resource: raw/routing/efficient-training-free-online-routing-high.tex
  - id: omnirouter
    resource: raw/routing/omnirouter-budget-performance-controllable-multi-llm.tex
  - id: mess
    resource: raw/routing/mess-dynamically-learned-inference-time-llm.tex
  - id: best-route
    resource: raw/routing/best-route-adaptive-llm-routing-test.tex
  - id: r2-router
    resource: raw/routing/r2-router-new-paradigm-llm-routing.tex
  - id: racer
    resource: raw/routing/racer-risk-aware-calibrated-efficient-routing.tex
  - id: disrouter
    resource: raw/routing/disrouter-distributed-self-routing-llm-selections.tex
  - id: dialrouter
    resource: raw/routing/from-myopic-selection-long-horizon-awareness.tex
  - id: mtrouter
    resource: raw/routing/mtrouter-cost-aware-multi-turn-llm.tex
  - id: twinrouterbench
    resource: raw/routing/twinrouterbench-fast-static-live-dynamic-evaluation.tex
  - id: webrouter
    resource: raw/routing/webrouter-query-specific-router-variational-information.tex
  - id: routemoa
    resource: raw/routing/routemoa-dynamic-routing-without-pre-inference.tex
  - id: amro-s
    resource: raw/routing/efficient-interpretable-multi-agent-llm-routing.tex
  - id: routerwise
    resource: raw/routing/routerwise-joint-resource-allocation-routing-latency.tex
  - id: qos-edge
    resource: raw/routing/quality-service-aware-llm-routing-edge.tex
  - id: arch-router
    resource: raw/routing/arch-router-aligning-llm-routing-human.tex
  - id: maxsat
    resource: raw/routing/llm-routing-as-reasoning-maxsat-view.tex
  - id: skewroute
    resource: raw/routing/skewroute-training-free-llm-routing-knowledge.tex
  - id: udril
    resource: raw/routing/efficient-out-scope-detection-dialogue-systems.tex
  - id: routing-survey
    resource: raw/surveys/dynamic-model-routing-cascading-efficient-llm.tex
---

# Model choice — routing and cascades

drome treats [model choice as a scheduling decision](/context/execution-model.md): which model
runs a task is decided per task, not configured once. The literature offers two ways to make
that decision. **Routing** picks a model before anything runs, from what is known about the
task. A **cascade** runs a cheaper model first and escalates to a costlier one only when a
signal says the answer is not good enough. The same question — can this output be trusted? —
is the one [fuse](/context/speculation-and-fuse.md) asks of parallel attempts, and escalation
is the response the [error taxonomy](/context/blocked-and-attribution.md) reserves for
capability failures.

**Origin:** created 2026-09-17 while distilling `raw/cascades/` and `raw/routing/`, overnight,
for the owner's review.

**Revised 2026-09-17 (later):** the routing survey's gaps added from `raw/surveys/`.

## Why choosing pays

Prices differ by orders of magnitude, and so the choice is worth making. In March 2023 the
input price for ten million tokens ranged from $0.20 for GPT-J to $30 for GPT-4, and pricing
structures differed — one provider charged only for output plus a fee per request — so which
model was cheaper depended on a task's mix of input and output.[^frugalgpt] In 2026 the cheapest
of eight models cost $60 per million MATH queries and the most accurate $1,399.[^escalation]

A cheaper model is sometimes right where the dearest is wrong: on one reading-comprehension
set, GPT-3 answered 13% of the questions GPT-4 missed.[^frugalgpt] So a cascade can beat its
best model as well as undercut it. FrugalGPT's learned cascades matched the best model's
accuracy at 98.3%, 73.3% and 59.2% lower cost on three datasets, and gained up to four points at
equal cost;[^frugalgpt] with pre-LLM language-understanding models, cascading saved up to 89% of
computation while adding up to 2.2 points of accuracy.[^model-cascading]

## Route before, or cascade after

A router needs an estimate of quality before any model runs; a cascade needs one after the
cheap model has answered. Dekoninck et al. frame both as optimisation under a budget and
combine them: **cascade routing** chooses, at each step, the next model from all that remain —
it may skip or reorder — using prior estimates for models not yet run and observed ones for
those that have. Given the estimates it is optimal, and it beat both routing and cascading.
The estimates are what matter. On SWE-Bench, where generated reproduction tests judge an answer
well after the fact but nothing predicts success beforehand, routing did no better than a
trivial baseline, while their cascade reached 53.2 and cascade routing 54.1 against 40.5; on
math and code, where prior estimates were good, routing beat a threshold cascade by ten points;
where neither kind of estimate was good, every method gained at most 1.2
points.[^cascade-routing]

A cascade also pays for the cheap model's answer before it can decide anything. Across eight
models and five benchmarks, Bouchard found that the best *pair* of models did as well as any
optimised longer cascade, that running every model in cost order did worse on every dataset,
and that a simple router working from the query's embedding beat the best cascade on four of
five datasets — mostly because it never generated a cheap answer for queries it sent straight
to the large model. The exception was TriviaQA, where the query itself said nothing about
difficulty and the cheap model's confidence was the only usable signal.[^escalation] For the
most confident cheap answers, escalating can add nothing or hurt: on MATH and LiveCodeBench,
16–19% of the confidence range.[^escalation]

Fixed chains waste in both directions. Chaining two two-model AutoMix cascades did worse than
one that could send a query from the smallest model straight to the largest, and a learned
router learned to skip a middle model that was worse than the small one.[^automix]

## The signal decides

### The model's own confidence

Sequence probability, the obvious signal, is biased by length: summed log-probabilities defer
long answers and averaged ones defer short answers. The least likely token catches repetitions
and unknown tokens. Quantiles of per-token probability do better, but no single quantile works
across tasks, so Gupta et al. learn a small deferral rule on them — which needs access to the
model's probabilities.[^token-uncertainty]

Raw confidence is also miscalibrated, and calibrating it matters more than tuning its
threshold. On a production entity-extraction workload of 75,000 labelled queries served by 4B
and 12B models, mapping token-margin uncertainty to an error probability cut calibration error
from 0.12 to 0.03, and choosing the threshold by cost minimisation under an accuracy target cut
measured, end-to-end cost by 31% at the large model's quality — lower than entropy thresholds,
split-conformal routing or a FrugalGPT-style learned threshold.[^ucci] Some models report
perfect confidence on up to half of all queries, which any calibration has to
absorb.[^rational-tuning] A conformal cascade accepts the cheap answer only when a calibrated
prediction set contains a single option; that yields a statistical bound on accuracy and an
expected cost readable from labelled data before deployment, and on 18 multiple-choice
benchmarks it beat tuned heuristic cascades on 49 of 72 model–benchmark pairs, with the gains
on hard questions.[^conformal-cascade]

### Agreement among cheap answers

Agreement needs no access to model internals. With GPT-3.5 as the cheap model and GPT-4 as the
dear one, the consistency of several cheap answers told easy questions from hard ones; sampling
from two different prompt styles — chain-of-thought and program-of-thought — separated them
better than sampling one, and matched GPT-4 with self-consistency (0.929 against 0.931) at 40%
of its cost.[^mot-cascade] Agreement-based cascading puts an ensemble of small models at each
tier and escalates when they disagree; the extra models pay for themselves when they run in
parallel or cost at least fifty times less than the next tier, and it cut average API price
2–25× against FrugalGPT, AutoMix and the mixture-of-thought cascade.[^abc] For open-ended
generation, agreement in *meaning* between several small models' outputs matched a 70B model's
quality at 40% of its compute and cut latency by up to 60%.[^semantic-cascade]

Agreement fails where answers are short and the cheap models mostly wrong — on TriviaQA,
token confidence did better — and is expected to fail on code, where similar text can behave
differently.[^semantic-cascade] It is the same evidence [fuse](/context/speculation-and-fuse.md)
weighs when choosing among parallel attempts.

### Verification

AutoMix has the cheap model check its own answer against the supplied context, several times,
and passes the result to a small non-LLM router. The router learned a third category besides
easy and hard — questions no model would answer — and kept the cheap answer for those instead
of paying to escalate; it needed as few as 50 training examples. The method depends on a
context to check against.[^automix] In a three-tier cascade ending with a human, verification
by the larger model gave a better return than self-verification by the smaller one on general
questions, while on medical questions every verification method struggled.[^human-cascade]

## Setting thresholds

Thresholds are usually learned per task and per model pair from labelled examples drawn from
the same distribution as the work, and the learning is itself a cost.[^frugalgpt] Modelling how
the confidences of successive models depend on each other lets thresholds be set by continuous
optimisation: 4.3% better error–cost trade-offs than Bayesian optimisation for cascades of three
or more models, and 10.2% better with thirty or fewer training examples.[^rational-tuning]

## Abstaining, and handing to a person

A cascade can also decline. Because small and large models tend to fail on the same questions,
letting the small models abstain early — before the large model runs — lowered the combined
loss by 2.2% on average across six benchmarks, trading 4.1% more abstentions for 13.0% less cost
and 5.0% fewer errors.[^early-abstention] With a human as the last tier, thresholds for deferring
and abstaining can be learned online from the expert's answers; the cascade then had lower
cumulative regret than either model alone on four of five datasets, and the regret rose as the
expert's labels were corrupted.[^human-cascade] An abstention that hands a task to a person is
drome's [blocked](/context/blocked-and-attribution.md) state by another name.

## Cascades that learn

A cascade that escalates the same kind of question twice pays twice. Inter-Cascade has the
strong model write a general strategy for each question it resolves, stores it, and retrieves
similar strategies into the weak model's context later. With GPT-3.5 and Gemini 2.0 Flash, this
raised the weak model's accuracy by up to 33 points and the system's by up to 6, cut calls to
the strong model by up to 48% and fees by up to 50%, and improved how well the weak model's
confidence tracked its accuracy.[^inter-cascade] It is a concrete form of the path back into
the harness that the [feedback problem](/context/problems/no-feedback-to-models.md) says is
missing.

## Routers in practice

A router is a classifier trained to predict which model will do well enough. RouteLLM trained
strong-or-weak routers on 80,000 human preference votes from Chatbot Arena and, on MT Bench,
cut calls to GPT-4 by about 73% against random routing at 95% of GPT-4's score (13.4% of
queries against 49%) — but on MMLU
the same routers did no better than random until about 1,500 labelled in-domain examples, under
2% of the training data, were added.[^routellm] Hybrid LLM trained a 300M-parameter router to
predict whether a small model's answer would be as good as a large one's; between Llama-2 7B
and 13B it sent almost all queries to the smaller model at a quality drop of 1–1.6%, and
between models further apart it could send only 5–17% at under 1%.[^hybrid-llm] Choosing a
model for a whole new task, rather than for one query, from how models did on 29 other
benchmarks beat always using the best model on average, and a few dozen labelled examples from
the new task narrowed the gap further.[^benchmark-routing]

Benchmarks built to compare routers are less encouraging. Models are complementary — on
GSM8K and MMLU even the two weakest of seven open models together beat any single one — yet
learned routers there did not beat the best single model.[^multiple-minds] RouterBench, which
precomputes the answers of 11 models on 8 datasets so routers can be compared without
inference, found an oracle that picks the cheapest correct model reaches near-top quality at
low cost, while simple learned routers did not clearly beat the best single
models.[^routerbench] LLMRouterBench — over 400,000 instances, 33 models, ten methods under one
framework — found the leading routers nearly indistinguishable; several recent methods, the
commercial OpenRouter among them, neither beat the best single model nor cut cost at equal
accuracy. What gains there were came mostly from coarse domain structure, close to picking the
best model per dataset; the gap to a per-query oracle came from queries only a few models
could solve, where routers were right about a quarter of the time. The choice of embedding
model barely mattered, and adding models gave diminishing returns.[^llmrouterbench] A
nearest-neighbour router over sentence embeddings matched or beat multilayer perceptrons and graph
networks on text and multimodal routing benchmarks, and held up better under distribution
shift.[^knn-routing] On RouterArena's 8,400 queries most routers stayed close to the cost and
accuracy of their strongest model; two were about 35% cheaper at under 2% accuracy
loss.[^routerarena]

Routers are also fragile. Routers trained on preferences sent simple coding, mathematics and
translation questions to the strong model because of their *category*, not their difficulty,
and sent most jailbreak attempts to the weak model, where they all succeeded.[^robust-routers]
Robustness to paraphrases and typos — whether a router makes the same choice for the same
question reworded — was uniformly low across commercial and academic routers, and routers
that call a remote embedding service add their own network latency.[^routerarena] Routers
trained on text failed on inputs with images, text inside images especially, until the
modalities were fused;[^mmr-bench] probes on a model's hidden states that predict its
correctness likewise weakened when images were present.[^relope]

## Labels and evaluation

A router learns from labels saying which model answered a query well, and those labels are
often noise. Most are made from one sampled answer per query and model; resampling showed the
apparent best model changed for 97% of GPQA questions, and for about two thirds of DROP and
MATH-500 questions, and paraphrasing the question also changed it.[^dars] Hybrid LLM sampled ten
answers per model to soften its labels for this reason.[^hybrid-llm] Much of the share of
questions that "no model can solve" was an artefact of evaluation: an LLM judge and exact
match disagreed by up to 24 points on MMLU, fixed token budgets truncated 57–65% of responses on
two benchmarks, and small models failed the output format more often. With judge-based labels
the smallest of four tiers was "optimal" for 79.3% of queries by construction, and unweighted
routers learned to predict that tier always — shuffled-label controls confirmed
it.[^unsolvability] Evaluation by accuracy at a fixed preference can hide cost, since high
accuracy may just mean costly choices; the full cost–quality curve does not.[^knn-routing]
Offline benchmarks also treat routing as predicting a fixed target, while open-ended tasks
have many acceptable answers; RouteJudge compares routers by letting people judge the answers
the routers' choices produce.[^routejudge] On open-ended generation a much smaller model tied
or won against its larger sibling on 29–61% of samples.[^tagrouter]

## New models without retraining

Model pools change monthly, and a router trained on a fixed pool is stale when a model
arrives. Several methods describe each model by how it does on a small probe set, so a new
model joins after it has been run on the probes and no router is retrained. UniRoute
represents each model by its errors on a set of representative prompts and routes on those
features; k-nearest-neighbour routing turns out to be a special case.[^uniroute] Others fit a
latent ability for each model and a difficulty for each query, in the manner of item response
theory, with anchor questions chosen to be informative;[^irt-router][^lock-in] one also
predicts output length, and so cost and latency, per query.[^lock-in] ICL-Router gives an LLM
router each model's results on about 500 hard queries as its profile and beat the best single
model in-distribution.[^icl-router] Where the probes cannot be run, a model can be profiled from
public metadata and benchmark results, which recovered part of the gap to an oracle;[^routeprofile]
where no in-domain data exists, an LLM can write questions along a taxonomy of task types for
every candidate to answer.[^trouter] TagRouter needs no training at all: it tags each query and
keeps a score per tag and model, and raised the share of accepted answers by 6.15% at 17.2%
lower cost.[^tagrouter]

## Learning while serving

Labelling every query by running every model is expensive; a deployed router sees only the
model it chose. Treating routing as a contextual bandit under a budget lets it learn from that
partial feedback, initialised from human preference data;[^pilot] pairwise preferences between
two models' answers serve as well, and adapt to shifting queries and new models.[^dueling]
Logs that record only the model used can train a router offline if the missing outcomes are
estimated counterfactually and the router is trained to minimise regret directly, rather than
to predict scores and then choose.[^causal-routing] Eagle keeps past prompts and feedback in a
vector store and blends a global rating of each model with a local one among similar prompts,
needing a small fraction of other routers' setup and update time.[^eagle]

Budgets turn per-query choice into allocation. With queries arriving in random order and a
total token budget, one weight per model, estimated once from about 250 queries, gave
near-optimal routing cheaply enough for high-volume serving.[^online-budget] Optimising the
whole batch jointly under a budget, with output length predicted to estimate cost, instead of
choosing query by query, raised quality by 6.3% under tight constraints on ten local
models.[^omnirouter] MESS+ states the goal as a service level —
a minimum share of requests that satisfy users — learns each model's satisfaction rate online
and tracks the level's debt as a queue, with guarantees on compliance; it cost about half as
much as existing routers.[^mess]

A 2026 survey of routing and cascading finds that practical systems compose several
paradigms at once, and names gaps in the design space. No method pairs signals read from
the answer with learning while deployed: cascades use the answer but stay fixed, and
bandits adapt but see only the query. Few treat quality, cost and latency as one
optimisation, and most routers are evaluated on a fixed set of models.[^routing-survey]

## More than one call per task

The choice need not be one model, once. BEST-Route chooses a model *and* how many answers to
sample from it, keeping the best by a reward model; several cheap samples often beat one dear
one, for up to 60% lower cost at under 1% quality loss.[^best-route] A model's quality also
depends on how long it may answer: routing over (model, length budget) pairs, where a strong
model with a short budget can beat a weak one with a long budget, gave comparable quality at
4–5× lower cost than existing routers.[^r2-router] RACER routes to a *set* of models, sized so
that the chance of excluding every right one stays below a chosen bound, and votes among them;
it added 3.6 points on average to the routers it wrapped and needed up to 58.6% fewer calls than
asking every model.[^racer] DiSRouter has no central router: each model is trained to judge
whether it can answer, and passes the query on if not, so a new model needs no retrained
router.[^disrouter] These are the same levers drome has in
[speculation and fuse](/context/speculation-and-fuse.md): how many attempts, on which models.

## Routing across turns and agents

Most routing work chooses once per independent query. drome's tasks are steps of longer jobs,
and there the choice interacts with what came before. Providers price cached context cheaply,
so switching models mid-dialogue loses the cache and pays full price for the history again;
a dialogue router that planned for later turns and priced that loss beat per-turn routers by
over five points in task success.[^dialrouter] MTRouter chose a model per turn in long agent
tasks from six frontier models spanning a 20× price range: on ScienceWorld it raised the score
from GPT-5's 48.4 to 53.8 at 58.7% lower cost, and matched accuracy on HLE at 43.4% lower cost. It
switched models *less* often than an earlier multi-turn router, tolerated transient errors,
and came to use different models for different tools and actions.[^mtrouter]

TwinRouterBench evaluates routing at each step of an agent run, labelling each step with the
cheapest tier that still lets the task pass, verified by execution, and charging for cache
writes on switches and cache expiry after five minutes — at the top tier a cache write cost
12.5 times a cache read. On 100 held-out live SWE-bench Verified cases, its trained router
resolved 75 for $25.66, against 74 for $54.73 using Claude Opus 4.6 throughout. The public
rule-based router it was built on resolved 73 but spent $172.56, more than three times the
unrouted cost, and a nearest-neighbour router resolved 75 but saved nothing.[^twinrouterbench]
A router that switches carelessly can cost more than no router at all.

For web agents, whose prompts carry the goal, the history and the page, prompt tokens made up
over 70% of the price for every model; a router that compressed what it looked at cut cost by
87.8% against GPT-4o alone for 3.8 points of accuracy.[^webrouter] In multi-agent systems,
choosing which models to call at each layer of a mixture-of-agents, instead of calling all
and aggregating, cut cost by 89.8% and latency by 63.6% while raising accuracy;[^routemoa]
routing over a layered graph of agents with pheromone-like learned preferences held a 4.7×
speedup at 1,000 concurrent processes.[^amro-s]

## Routing and the serving layer

On drome's own servers, a model's latency is not a fixed property. It depends on how the model
is deployed — GPU share, memory, tensor parallelism — and on how much load the router sends
it. Choosing deployment and routing together under a latency target matters: on the same
cluster and target, the routing quality achievable varied by up to 87% between deployment
configurations.[^routerwise] Requests to one edge server interfere with each other through
batching, and load comes in bursts; a router that estimated the effect of its own choice on
the servers sustained its quality of service under that load.[^qos-edge] Routing and
[serving](/context/serving-agent-workloads.md) are one decision seen from two sides.

## Policies and free signals

Not every preference is a benchmark score. Arch-Router lets the operator write routing policies
in plain language — a domain and an action, mapped to a model — and a 1.5B model matches
queries, including multi-turn ones, to those policies; routes and models are added without
retraining.[^arch-router] Feedback such as "cheaper" or "longer context" can become hard and
soft constraints over endpoint attributes — price, cached-input price, context window —
solved as maximum satisfiability.[^maxsat]

A pipeline's own state can be the signal. In retrieval over a knowledge graph, how skewed the
retrieval scores are predicted how hard a query was, giving over three times the routing
effectiveness of existing methods at under a thousandth of their runtime.[^skewroute] A
production dialogue system sent only utterances its cheap intent classifier was uncertain about
to a fine-tuned LLM.[^udril] drome's scheduler holds such state — retrieval results, retries,
the task's place in the DAG — without extra calls.

## Where a query may go

A cascade that crosses a boundary has more to weigh than price. Between a device and a cloud,
small models answering locally cut communication cost 5–14×; across rented GPUs of different
generations, placing tiers by price cut hourly cost at least threefold on image tasks and by
10–30% on language tasks.[^abc] Sending a query to a server model can also leak what it
contains: a deferral policy trained to keep private content local sent private content in only
5–12% of its server calls, where confidence-based deferral did so in about 71% — the local model
alone was no judge of what was private.[^p3defer] This bears directly on drome's mix of local
and remote inference and on [trust boundaries](/context/serving-agent-workloads.md).

The deferral signal can itself be attacked. An image trigger that flattens a weak multimodal
model's confidence pushed nearly every query to the strong model, raising cost without
changing answers.[^forced-deferral]

## Limits

Much of this evidence is narrow. FrugalGPT's cascades were learned and tested on three
classification-like datasets with 2023 models.[^frugalgpt] Cascade routing's broad benchmark
results used simulated quality estimates — true quality plus noise.[^cascade-routing] AutoMix
assumed cost ratios rather than measuring them and needs a context to verify
against.[^automix] UCCI rests on one production workload,[^ucci] conformal cascades on
multiple-choice questions,[^conformal-cascade] the human-tier cascade on 1–8B models,[^human-cascade]
and token-level deferral on FLAN-T5.[^token-uncertainty] Several of these papers — escalation,
UCCI, conformal cascades, early abstention, Inter-Cascade, forced deferral — are recent
preprints.[^escalation][^ucci][^conformal-cascade][^early-abstention][^inter-cascade][^forced-deferral]

The routing evidence is uneven in the same way. Most routers were trained and tested on the
same public benchmarks, with labels from one sample per query and model,[^dars] and the
benchmarks that compare them disagree with the papers that propose them.[^llmrouterbench][^knn-routing]
Multi-turn and agent routing rests on few papers, each with its own model pool and cost
model;[^dialrouter][^mtrouter][^twinrouterbench] the live agent result is 100 cases, and the
paper that reports it also built the router.[^twinrouterbench] The unsolvability study used a
judge sharing weights with one of the tiers it judged.[^unsolvability] Many routing papers are
recent preprints.

[^frugalgpt]: Chen, Zaharia and Zou, *FrugalGPT: How to Use Large Language Models While
    Reducing Cost and Improving Performance* (TMLR; arXiv 2305.05176) — "Scope and Problem
    Statement"; "How to Use LLMs Affordably and Accurately"; "LLM Cascade Reduces Cost and
    Improves Accuracy"; "Discussions, Limitations and Future Prospects".
[^model-cascading]: Varshney and Baral, *Model Cascading: Towards Jointly Improving Efficiency
    and Accuracy of NLP Systems* (EMNLP 2022; arXiv 2210.05528) — "Introduction".
[^cascade-routing]: Dekoninck, Baader and Vechev, *A Unified Approach to Routing and Cascading
    for LLMs* (ICML 2025; arXiv 2410.10347) — "Cascade Routing as Cascade Generalization";
    "Experimental Evaluation".
[^escalation]: Bouchard, *Is Escalation Worth It? A Decision-Theoretic Characterization of LLM
    Cascades* (arXiv 2605.06350) — "Experiments", including "Held-Out Frontier Comparisons" and
    "Structural Conditions"; "Conclusion".
[^automix]: Madaan, Aggarwal et al., *AutoMix: Automatically Mixing Language Models* (NeurIPS
    2024; arXiv 2310.12963) — "AutoMix"; "Experiments"; "Results of AutoMix with Three
    Models"; "Limitations".
[^token-uncertainty]: Gupta, Narasimhan, Jitkrittum et al., *Language Model Cascades:
    Token-level uncertainty and beyond* (ICLR 2024; arXiv 2404.10136) — "Confidence Measures for
    Language Model Cascades"; "Post-hoc Deferral Rules".
[^ucci]: Kotte, *UCCI: Calibrated Uncertainty for Cost-Optimal LLM Cascade Routing* (arXiv
    2605.18796) — "Experiments"; "Discussion and Limitations".
[^rational-tuning]: Zellinger and Thomson, *Rational Tuning of LLM Cascades via Probabilistic
    Modeling* (TMLR; arXiv 2501.09345) — "Introduction"; "Parameter Inference for the
    Probabilistic Model".
[^conformal-cascade]: Dou, Lian and Li, *Conformal Cascade: Distribution-Free Accuracy
    Guarantees for Multi-Tier LLM Inference* (arXiv 2607.25018) — "Cost–Coverage Trade-off";
    "Experiments".
[^mot-cascade]: Yue, Zhao, Zhang, Du and Yao, *Large Language Model Cascades with Mixture of
    Thoughts Representations for Cost-efficient Reasoning* (ICLR 2024; arXiv 2310.03094) —
    method; main results.
[^abc]: Kolawole, Dennis, Talwalkar and Smith, *Agreement-Based Cascading for Efficient
    Inference* (TMLR; arXiv 2407.02348) — "When is ABC Practical?"; "Real-world Use-cases".
[^semantic-cascade]: Soiffer, Kolawole and Smith, *Semantic Agreement Enables Efficient
    Open-Ended LLM Cascades* (EMNLP 2025; arXiv 2509.21837) — "Cost-Efficiency Analysis";
    "Mechanistic Advantages of Semantics"; limitations.
[^early-abstention]: Zellinger, Liu and Thomson, *Cost-Saving LLM Cascades with Early
    Abstention* (arXiv 2502.09054) — "Results".
[^human-cascade]: Fanconi and van der Schaar, *Cascaded Language Models for Cost-Effective
    Human-AI Decision-Making* (NeurIPS 2025; arXiv 2506.11887) — "Cost-Benefit Analysis of
    Verification Methods"; "Online Improvement of the Decision System"; "The Effect of
    Imperfect Expert".
[^inter-cascade]: Wu, Wu, Tao, Li and Sarwate, *From Deferral to Learning: Online In-Context
    Knowledge Distillation for LLM Cascades* (arXiv 2509.22984) — abstract; "Performance and
    Cost Analysis".
[^p3defer]: Zhang, Wang, Peng, Go and Liu, *Privacy-preserved LLM Cascade via CoT-enhanced
    Policy Learning* (WSDM; arXiv 2410.08014) — "Privacy Study".
[^forced-deferral]: Liu, Zeng, Chang and Lin, *Forced Deferral: Manipulating Routing Decisions
    in Multimodal LLM Cascades* (arXiv 2606.15308) — "Main Results on Attack Reroute Rate".
[^routellm]: Ong, Almahairi, Wu et al., *RouteLLM: Learning to Route LLMs with Preference Data*
    (arXiv 2406.18665) — "LLM Routing"; "Experiments"; "Benchmark-Dataset Similarity".
[^hybrid-llm]: Ding, Mallick, Wang et al., *Hybrid LLM: Cost-Efficient and Quality-Aware Query
    Routing* (ICLR 2024; arXiv 2404.14618) — "Hybrid LLM Inference"; "Evaluation".
[^benchmark-routing]: Shnitzer, Ou, Silva et al., *Large Language Model Routing with Benchmark
    Datasets* (arXiv 2309.15789) — "LLM routing with (imperfect) correctness predictors";
    "Experiments".
[^multiple-minds]: Srivatsa, Maurya and Kochmar, *Harnessing the Power of Multiple Minds:
    Lessons Learned from LLM Routing* (Workshop on Insights from Negative Results in NLP, 2024;
    arXiv 2405.00467) — "Results and Discussion".
[^routerbench]: Hu, Bieker, Li et al., *RouterBench: A Benchmark for Multi-LLM Routing System*
    (arXiv 2403.12031) — "Benchmark Construction"; "Experiments".
[^llmrouterbench]: Li, Zhang, Guo et al., *LLMRouterBench: A Massive Benchmark and Unified
    Framework for LLM Routing* (ACL 2026; arXiv 2601.07206) — "Experiments"; "Conclusions".
[^knn-routing]: Li, *Rethinking Predictive Modeling for LLM Routing: When Simple kNN Beats
    Complex Learned Routers* (arXiv 2505.12601) — "Quantitative Results"; "Selection-based
    Routing Evaluation".
[^routerarena]: Lu, Liu, Yuan et al., *RouterArena: An Open Platform for Comprehensive
    Comparison of LLM Routers* (arXiv 2510.00202) — "Evaluation Metrics"; "Experiments";
    "Robustness evaluation".
[^robust-routers]: Kassem, Schölkopf and Jin, *How Robust Are Router-LLMs? Analysis of the
    Fragility of LLM Routing Capabilities* (EACL 2025; arXiv 2504.07113) — "Routers Are Not
    Routing!"; "Ablations & Analysis".
[^mmr-bench]: Ma, Lai and Ye, *MMR-Bench: A Comprehensive Benchmark for Multimodal LLM Routing*
    (arXiv 2601.17814) — "Experiments"; "Analyses".
[^relope]: Zeng, Wang, Chen and Lin, *ReLope: KL-Regularized LoRA Probes for Multimodal LLM
    Routing* (arXiv 2603.24787) — "Introduction"; "Experiment".
[^dars]: Lai, Hu, Chen, Li and Ye, *From Sampled Outcomes to Capability Distributions:
    Rethinking Supervision for LLM Routing* (arXiv 2606.06924) — "Introduction";
    "Preliminaries".
[^unsolvability]: Garg and Sagtani, *Unsolvability Ceiling in Multi-LLM Routing: An Empirical
    Study of Evaluation Artifacts* (arXiv 2605.07395) — "Artifact Analysis and Ceiling
    Correction"; "Router Analysis"; "Discussion".
[^routejudge]: Lai, Hu and Ye, *RouteJudge: An Open Platform for Reproducible and
    Preference-Aware LLM Routing* (arXiv 2606.18774) — "Background and Motivation".
[^tagrouter]: Chen, Wei, Bai, Xiong and Wu, *TagRouter: Learning Route to LLMs through Tags for
    Open-Domain Text Generation Tasks* (ACL 2025; arXiv 2506.12473) — "Introduction";
    "TagRouter"; "Experimental Results".
[^uniroute]: Jitkrittum, Narasimhan, Rawat et al., *Universal Model Routing for Efficient LLM
    Inference* (arXiv 2502.08773) — "Model Routing with a Dynamic LLM Pool"; "UniRoute".
[^irt-router]: Song, Huang, Cheng et al., *IRT-Router: Effective and Interpretable Multi-LLM
    Routing via Item Response Theory* (ACL 2025; arXiv 2506.01048) — "Methods"; "Experimental
    Results".
[^lock-in]: Yan, Zhang, Ning et al., *Breaking Model Lock-in: Cost-Efficient Zero-Shot LLM
    Routing via a Universal Latent Space* (AAAI 2026; arXiv 2601.06220) — "Methodology";
    "Experiments".
[^icl-router]: Wang, Li, Zhang et al., *ICL-Router: In-Context Learned Model Representations for
    LLM Routing* (AAAI 2026; arXiv 2510.09719) — "ICL-Router"; "Experiments".
[^routeprofile]: Xu, Pu, Feng et al., *RouteProfile: Graph-Based Profiling for Cold-Start LLM
    Routing* (arXiv 2605.00180) — "Public Signals as a Heterogeneous Graph"; "Experimental
    Results".
[^trouter]: Liu, Zou, Chen et al., *Task-Aware LLM Routing with Multi-Level Task-Profile-Guided
    Data Synthesis for Cold-Start Scenarios* (ACL 2026; arXiv 2604.09377) — "Methodology";
    "Experiments".
[^pilot]: Panda, Magazine, Devaguptapu et al., *Adaptive LLM Routing under Budget Constraints*
    (EMNLP 2025; arXiv 2508.21141) — "Methodology"; "Results and Analysis".
[^dueling]: Chiang, Ishida and Sugiyama, *LLM Routing with Dueling Feedback* (arXiv 2510.00841)
    — "Introduction"; "Experiments".
[^causal-routing]: Tsiourvas, Sun and Perakis, *Causal LLM Routing: End-to-End Regret
    Minimization from Observational Data* (NeurIPS 2025; arXiv 2505.16037) — "Methodology";
    "Experiments".
[^eagle]: Zhao, Jin and Mao, *Eagle: Efficient Training-Free Router for Multi-LLM Inference*
    (arXiv 2409.15518) — method and evaluation.
[^online-budget]: Wu and Silwal, *Efficient Training-Free Online Routing for High-Volume
    Multi-LLM Serving* (NeurIPS 2025; arXiv 2509.02718) — "Methodology"; "Theoretical
    Guarantees"; "Evaluation".
[^omnirouter]: Mei, Xu, Lin and Zhang, *OmniRouter: Budget and Performance Controllable
    Multi-LLM Routing* (SIGKDD Explorations 2025; arXiv 2502.20576) — "Methodology";
    "Evaluation".
[^mess]: Woisetschläger, Zhang, Wang and Jacobsen, *MESS+: Dynamically Learned Inference-Time
    LLM Routing in Model Zoos with Service Level Guarantees* (NeurIPS 2025; arXiv 2505.19947) —
    "MESS+"; "Experiments".
[^best-route]: Ding, Mallick, Zhang et al., *BEST-Route: Adaptive LLM Routing with Test-Time
    Optimal Compute* (ICML 2025; arXiv 2506.22716) — "Routing Framework"; "Evaluation".
[^r2-router]: Xue, Lou, Xing and Huang, *R2-Router: A New Paradigm for LLM Routing with
    Reasoning* (arXiv 2602.02823) — "Dataset Construction: R2-Bench"; "Results".
[^racer]: Hao, Zeng, Wei and Jing, *RACER: Risk-Aware Calibrated Efficient Routing for Large
    Language Models* (arXiv 2603.06616) — "RACER"; "Experiments".
[^disrouter]: Zheng, Xu, Lin et al., *DiSRouter: Distributed Self-Routing for LLM Selections*
    (arXiv 2510.19208) — "DiSRouter"; "Experiments".
[^dialrouter]: Zhang, Liu, Hu et al., *From Myopic Selection to Long-Horizon Awareness:
    Sequential LLM Routing for Multi-Turn Dialogue* (arXiv 2604.12385) — "DialRouter";
    "Extending Reward Function with Cost"; "Experiments".
[^mtrouter]: Zhang, Li, Wang et al., *MTRouter: Cost-Aware Multi-Turn LLM Routing with
    History–Model Joint Embeddings* (ACL 2026; arXiv 2604.23530) — "MTRouter"; "Experiments".
[^twinrouterbench]: Yang, Chen, Yang et al., *TwinRouterBench: Fast Static and Live Dynamic
    Evaluation for Realistic Agentic LLM Routing* (arXiv 2605.18859) — "Problem Formulation and
    Benchmark Overview"; "Benchmark Results & Analysis".
[^webrouter]: Li, Hu, Wang, Liu and Liu, *WebRouter: Query-specific Router via Variational
    Information Bottleneck for Cost-sensitive Web Agent* (arXiv 2510.11221; under review at
    ICASSP 2026 when posted) — "Introduction"; "Experiment".
[^routemoa]: Wang, Wu, You et al., *RouteMoA: Dynamic Routing without Pre-Inference Boosts
    Efficient Mixture-of-Agents* (ACL 2026; arXiv 2601.18130) — "Methodology"; "Experiments".
[^amro-s]: Wang, Zhang, Zhang et al., *Efficient and Interpretable Multi-Agent LLM Routing via
    Ant Colony Optimization* (arXiv 2603.12933) — "Methodology"; "Experiments".
[^routerwise]: Kasnavieh, Haffari, Leckie and Toosi, *RouterWise: Deployment-Aware Prompt
    Routing for Multi-Model LLMs* (arXiv 2604.10907) — "Introduction"; "RouterWise";
    "Evaluation".
[^qos-edge]: Yang, Wu, Feng et al., *Quality-of-Service Aware LLM Routing for Edge Computing
    with Multiple Experts* (IEEE Transactions on Mobile Computing, 2025; arXiv 2508.00234) —
    "Problem Description"; "Algorithm Design"; "Evaluation".
[^arch-router]: Tran, Paracha, Hafeez and Chen, *Arch-Router: Aligning LLM Routing with Human
    Preferences* (arXiv 2506.16655) — "Problem Formulation"; "Methodology"; "Experiment".
[^maxsat]: Nguyen, Liu and Senanayake, *LLM Routing as Reasoning: A MaxSAT View* (arXiv
    2603.13612) — "Methodology"; "Experiments".
[^skewroute]: Wang, Feng, Cao et al., *SkewRoute: Training-Free LLM Routing for Knowledge Graph
    Retrieval-Augmented Generation via Score Skewness of Retrieved Context* (EMNLP 2025; arXiv
    2505.23841) — "Methodology"; "Experiments".
[^udril]: Zaera, Popa, Sekulic and Rosso, *Efficient Out-of-Scope Detection in Dialogue Systems
    via Uncertainty-Driven LLM Routing* (ACL 2025; arXiv 2507.01541) — "Uncertainty-Driven
    LLM-based Framework"; "Results and Discussion".
[^routing-survey]: Moslem and Kelleher, *Dynamic Model Routing and Cascading for Efficient LLM
    Inference: A Survey* (arXiv 2603.04445) — multidimensional framework; "Conclusion and
    Future Directions".

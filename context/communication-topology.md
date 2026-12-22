---
type: Design
title: Communication topology — who sees whose output
description: Which tasks read which outputs, including attempts that read each other in rounds — how much sharing helps, links within a round against history carried between rounds, how errors and correct answers spread, why consensus ends deliberation, where reliable agents should sit, choosing models before topology, shape and direction, how many agents, topologies pruned, learned per query from an anchor, generated from scratch, written as code, or grown step by step and learned online, why rankings do not carry across setups, and when agents talk.
tags: [architecture, topology, multi-agent, debate, cost]
status: stable
generated: { by: claude-opus-5, at: 2026-09-16T00:00:00Z }
verified: { by: owner, at: 2026-09-22T00:00:00Z }
sources:
  - id: sparse-mad
    resource: raw/multi-agent/improving-multi-agent-debate-sparse-communication.tex
    author: org:Google
  - id: propagation
    resource: raw/multi-agent/understanding-information-propagation-effects-communication-topologies.tex
  - id: g-designer
    resource: raw/multi-agent/g-designer-architecting-multi-agent-communication.tex
  - id: agentprune
    resource: raw/multi-agent/cut-crap-economical-communication-pipeline-llm.tex
  - id: macnet
    resource: raw/multi-agent/scaling-large-language-model-based-multi.tex
  - id: darkforest
    resource: raw/multi-agent/darkforest-less-talk-higher-accuracy-multi.tex
  - id: agentbalance
    resource: raw/multi-agent/agentbalance-backbone-then-topology-design-cost.tex
  - id: anymac
    resource: raw/multi-agent/anymac-cascading-flexible-multi-agent-collaboration.tex
  - id: arg-designer
    resource: raw/multi-agent/assemble-your-crew-automatic-multi-agent.tex
  - id: mas-gpt
    resource: raw/multi-agent/mas-gpt-training-llms-build-llm.tex
  - id: puppeteer
    resource: raw/multi-agent/multi-agent-collaboration-evolving-orchestration.tex
  - id: survey
    resource: raw/multi-agent/beyond-self-talk-communication-centric-survey.tex
  - id: mindcraft
    resource: raw/multi-agent/collaborating-action-by-action-multi-agent.tex
---

# Communication topology — who sees whose output

In drome's [execution model](/context/execution-model.md), an edge carries an output to the
task that consumes it. Communication topology is the choice of which tasks read which
outputs. That includes attempts at the same task reading each other's drafts in rounds before
[fuse](/context/speculation-and-fuse.md) — the design known as multi-agent debate — as against
attempts kept isolated until fuse.

**Origin:** created 2026-09-16 at the start of distilling the communication-topology
literature in `raw/multi-agent/`.

## Seeing more is not always better

In multi-agent debate, agents answer independently, then over several rounds each revises its
answer after reading the previous round's answers of the agents it is connected to; a
majority vote decides. Li et al. held six agents on one model and varied how many peers each
reads, from all five down to two neighbours. Sparse connection matched or beat full
connection while cutting input tokens by 13–54%: 67.5% against 64.0% on MATH and 86.5% against
84.5% on GSM8K at best, 59.4% against 58.2% on MathVista, and 0.5–1.5 points better on
helpfulness and harmlessness labelling. Every form of debate beat self-consistency by 1–7
points. Choosing each round at random which peers an agent sees did about as well.[^sparse-mad]

Sharing spreads both kinds of output. Shen, Liu et al. forced one of six GPT-3.5 agents to
answer wrongly on questions the system got right, or gave it the correct answer on questions
the system got wrong, and counted how often the final answer flipped. Full connection spread
the error most, and a chain up to 19% less; full connection spread the correct answer 10.5%
more than a chain. Accuracy peaked at moderate sparsity, with both extremes worse. With GPT-4o,
a complete graph did worse than a single agent on two math benchmarks.[^propagation] The best
density is moderate, not minimal.

Why sparsity can help depends on difficulty. On three GSM8K questions, an agent given more
peer answers did better when most of them were right, and worse when most were wrong: more
wrong answers pulled it towards one of them.[^sparse-mad] Sharing spreads errors as readily
as corrections — the same effect that
[speculation and fuse](/context/speculation-and-fuse.md) records as orchestration collapse
and Tunnel Vision.

AgentPrune found the same with links removed at random. With four GPT-3.5 agents on MMLU,
dropping 10–30% of the links of a fully connected graph, or of debate, raised accuracy by up to
2.83 points.[^agentprune]

### Two kinds of edge

AgentPrune separates two kinds of link: *spatial* edges carry messages between agents within
one round, and *temporal* edges decide which agents' outputs from the previous round each
agent reads in the next — in debate, all of them.[^agentprune] The second kind is context
carried forward: every temporal edge is history re-read in every later round, the cost
recorded in [context spent as free](/context/problems/context-spent-as-free.md).

DarkForest adds a third: what crosses into the final decision. Its agents never see each
other, and its judge receives a policy-limited summary of their answers rather than their
traces, with the tokens that cross logged per question — communication as a measured design
variable. The results belong to [fuse](/context/speculation-and-fuse.md).[^darkforest]

Dense topologies also cost the server: when every agent reads every peer, recomputing the
shared text grows with the square of the number of agents. Reusing that computation across
agents is a serving question, recorded in
[Serving agent workloads](/context/serving-agent-workloads.md) together with its effect on
answers.

Which earlier outputs a step reads can also be chosen per step, reaching past its direct
predecessors to any earlier output of the job — see AnyMAC under "Learned topologies".[^anymac]

## Consensus is absorbing

Once all agents agreed, almost none changed its answer again. Sparse topologies kept
disagreement alive for more rounds, which the authors read as longer effective
deliberation.[^sparse-mad] Agreement ends a debate whether or not it is right.

## Where reliable agents sit

With one GPT-3.5 agent among five Mistral 7B agents on the harmlessness task, placing the
stronger model where it reaches all the others gained 3.0 points over self-consistency,
against 1.8 where it reaches one. Its answer reached the weaker agents in one round rather
than two.[^sparse-mad]

The propagation study reaches the same principle from the other side: dense links around
agents likely to be right, sparse links around error-prone ones. Sparse is not the same as
robust, though. With one agent's system prompt adversarially rewritten, chain and tree
topologies lost up to 11.8% accuracy, because everything downstream depended on the corrupted
agent; the authors' learned topology lost 1.24%.[^propagation] In G-Designer's version of the
same attack on one of five agents, chain and complete-graph topologies lost up to 11.0%;
G-Designer's own graph lost 0.3 points on MMLU but 2.5 on GSM8K, and more without its sparsity
penalty.[^g-designer] AgentPrune tested two attacks — one agent told to lie, or replaced by a
generator of gibberish. Chain structures lost up to 20.8%, AutoGen and DyLAN 3.2–6.2%; a
complete graph pruned by AgentPrune went from 78.4% to 83.9% under the lying agent, and
pruning raised AutoGen's and DyLAN's robustness by up to 6.3 points.[^agentprune]

A learned orchestrator arrived at the same arrangement unprompted: as Puppeteer trained, its
graphs grew denser around a few strong agents through which most work was routed.[^puppeteer]

## Rankings do not carry across setups

On the same six benchmarks, G-Designer's study with GPT-4 ranked the complete graph well
above the chain (86.55% against 82.92%), and the propagation study with GPT-4o ranked it below
(82.16% against 84.53%); the two also report different figures for G-Designer itself, 89.84%
and 90.04%.[^g-designer][^propagation]

PHP, which feeds each round's decision back to all agents as a hint, is described as a
single-agent method in G-Designer's text but marked multi-agent in its table, and AgentPrune
adapts it to five agents; the same group reports it at 88.17% on average in one paper and
87.02% in the other. What the tables do show is that single-agent prompting — ComplexCoT at
84.99%, self-consistency at 85.35% — beat the chain, star, tree and random-graph
topologies.[^g-designer][^agentprune] A topology's advantage holds for the models and tasks it
was measured on, and is worth claiming only against a strong single agent.

Within a single study the best topology also changes with the task. In MacNet, with GPT-3.5 and
about four nodes, a chain was best at repository-level software development and a tree at
constrained creative writing, while on HumanEval AgentVerse (0.726) and a single
chain-of-thought agent (0.610) beat every MacNet topology.[^macnet]

A learned designer's advantage can also depend on which model executes its designs. MAS-GPT
led the best baseline by 3.9 points when its systems were run by Llama-3-70B — the model its
training data was built with — but by 0.1 and 1.2 points under Qwen2.5-72B and GPT-4o-mini. A
workflow AFlow had optimised on MATH did worse than a single model outside
MATH.[^mas-gpt]

## Shape and direction

MacNet places an agent on every node, producing an artifact, and a critic on every edge,
reviewing it before it moves on. Averaged over four task types and over each family, graphs
beat trees and stars, which beat the chain — denser, broadly, was better — but an irregular
random graph beat the fully connected one (0.652 against 0.632) and took about 52% less time;
the authors suggest its shortcuts shorten the paths between agents. At equal density, wide star
shapes beat deep trees: because only artifacts are passed on, deep chains lost track of distant
agents and sometimes rolled an artifact back to an earlier version.[^macnet]

Direction matters as much as shape. Reversing a topology's edges degraded it markedly, and
graphs that fan out beat those that merge: combining several artifacts at one node was the
hard step.[^macnet] It is the same limit as
[fuse's power to discriminate](/context/speculation-and-fuse.md) — quality is lost where
outputs converge.

## How many agents

Growing MacNet's networks from 1 to 64 nodes — over a thousand agents in the fully connected
case — raised quality along an S-curve in the logarithm of the node count: slow, then fast,
then flat. About 16 nodes looked a reasonable size, and most topologies saturated at around a
hundred agents. Majority voting over the same number of LLM calls gained only 0.9% and
stopped improving at about eight agents. Critics' suggestions were acted on 93.1% of the
time.[^macnet] AgentPrune, answering questions rather than refining an artifact, saw clear
gains from three to five agents and little beyond.[^agentprune] MacNet's artifacts grew 7.5
times longer between 1 and 16 nodes, under composite scores the authors acknowledge favour
longer artifacts, so part of that curve may be length.[^macnet]

How many agents a task needs also depends on how strong they are. Puppeteer's orchestrator,
penalised for cost, learned with strong models to stop earlier; with 3–14B models the number
of agents per task stayed flat and it saved tokens by choosing cheaper ones
instead.[^puppeteer]

## Models first, then topology

AgentBalance argues, from figures only, that which model runs each agent moves the
cost–performance frontier further than any change of topology; that a model mismatched to its
role hurts — a non-reasoning model served well as a critic and badly as a "psychologist"; and
that the best topology depends on the models, so re-deriving it after swapping models beat
reusing the old one. Its configurator therefore picks a pool of models for each query, matches
roles to models within it, drops agents the query does not need, and only then samples
links.[^agentbalance] Its ablations put numbers on the coupling: on MATH, forcing a dense
topology raised average latency from 99 to 171 seconds while accuracy fell from 0.758 to
0.744, and matching roles to models at random raised token cost from $0.50 to $0.87.[^agentbalance]

Depth costs time. AgentBalance learns a hop limit per query and, while the longest path
exceeds it, cuts the weakest link on that path[^agentbalance] — the topology-level form of the
[critical path](/context/execution-model.md) that bounds a job's completion.

Pruning messages also leaves the larger bill untouched. AgentPrune and G-Designer mainly cut
prompt tokens, but output tokens usually dominate spend — in AgentBalance's price table output
costs four times input[^agentbalance] — and AgentPrune's own tables show output tokens barely
moving.[^agentprune]

## Learned topologies

Conductor, the basis of Sakana's Fugu-Ultra, writes a small topology per request as a list of
subtasks, workers and access lists — which earlier outputs each worker reads — trained by
reinforcement learning on whether the final answer is right; it is recorded in the
[execution model](/context/execution-model.md).

An existing topology can be pruned. AgentPrune attaches a learnable weight to every spatial and
temporal link, samples graphs from those weights and trains them by policy gradient for the
first few rounds — or on 5–10 queries of a benchmark — with a penalty that pushes towards a
sparse result. It then removes the weakest links in one step and keeps the pruned graph fixed
for the rest; the authors apply it only above three agents and to structures richer than a
chain. With five GPT-4 agents, pruning a complete graph averaged 89.72% over six benchmarks,
against 87.01% for debate and 86.55% for the unpruned complete graph, and matched GPTSwarm on
MMLU at $5.6 against $43.7. Added to AutoGen and GPTSwarm, it cut prompt tokens by 28–73% with
five agents (21–71% with three) and cost by 13–76% — for GPTSwarm on GSM8K, from $234.76 to
$57.17 — while accuracy moved between −0.93 and +2.79 points. Output tokens barely changed and
sometimes rose: pruning cuts what agents read, not what they write — see "Models first, then
topology". Accuracy rose clearly from three to five agents and only marginally
beyond.[^agentprune]

A topology can also be learned per query. G-Designer describes each agent by its model, role and
tools, adds the query as a node linked to every agent, and starts from an *anchor* topology
supplied by a person or an LLM — a chain in all its experiments. A small graph autoencoder
scores every possible link, and a penalty pushes the result towards a sparse graph that stays
close to both the scores and the anchor; it is trained per benchmark on 40–80 queries by
policy gradient. The graph changes with the query: for an easy HumanEval item it kept two of
five agents, an algorithm designer passing to a programmer. With five GPT-4 agents it averaged
89.84% over six benchmarks, against 87.32% for GPTSwarm, 87.01% for multi-agent debate, 86.55%
for a complete graph and 82.92% for a chain. On GSM8K, training took 0.3 hours and 270K
tokens, and inference used 8.2M tokens against 9.8M for the complete graph. With twenty
GPT-3.5 agents on MMLU it scored 77.8% on 1.85M prompt tokens, against 75.4% on 30.3M for
GPTSwarm and 72.5% on 5.6M for the complete graph. Removing the query node cost the most,
3–5 points; removing the anchor cost under one.[^g-designer]

AnyMAC drops the fixed graph for a sequence. A fixed graph per round, its authors argue,
cannot consult the same agent twice and shows each agent only its neighbours. So at each step
a 117M-parameter router picks the next role — roles may repeat — and gates which earlier
outputs, from any step, that role reads, with a penalty for reading more; after at most five
agents a decision agent answers. The router is trained per dataset on 80 questions by
reinforcement learning, with the reward for a correct answer discounted by the number of
steps. With GPT-4 it averaged 90.62% over G-Designer's six benchmarks, against 89.84%. Choosing
the next role at random cost 0.9 points on GSM8K and choosing the context at random 1.3; a
variant limited to the latest two outputs used about a fifth of G-Designer's prompt tokens at
lower accuracy, and in a worked example reading less context produced the wrong
answer.[^anymac] Unrolled in time, a sequence that consults a role twice is still acyclic: the
second consultation is a new node, which is how a graph that grows during a run would express
it.

ARG-Designer, from the same group as the propagation study, builds the team from scratch
instead of pruning a template. A small recurrent model reads the query and repeatedly picks
the next role — by similarity from a pool of role descriptions, so new roles can be added
without retraining — or an END token that fixes the team's size, and then decides which of the
agents already placed send the new one input. Every partial graph is therefore acyclic, built
in dependency order. It learns by imitation on 40–60 queries per benchmark: first from graphs
of rich configurations that solved the query, then from simple configurations known to work
and from successful graphs pruned one node or edge at a time for as long as they still
succeeded. With GPT-4o it averaged 92.78% over G-Designer's six benchmarks, against 90.04% for
G-Designer and 87.53% for debate, using about half of G-Designer's tokens on GSM8K. The second
phase cut tokens by 30–34%, raising MMLU accuracy from 88.2% to 89.5% while GSM8K slipped from
94.7% to 94.4%. After training, a newly added "Lawyer" role was placed at the centre of the
graph for a contract question.[^arg-designer]

MAS-GPT writes the whole system instead of a graph: a Python function in which agent
prompts are variables, model calls are function calls and passing an output on is string
concatenation, generated for each query in one call of a fine-tuned 32B model. Its training
data came from running more than 40 base systems — debate, self-consistency, self-refine and
hand-made ones — on verifiable queries, keeping only those that answered correctly, giving
each cluster of similar queries the single system with the best total score, and letting an
LLM tailor each system to its query and explain it, kept only if the tailored version scored
no worse: 11,442 pairs, 7,580 distinct systems. Pairing each query with a random successful
system instead of its cluster's best cost 8.4 points on MATH. The untrained base model could
not produce working systems, and more training data meant fewer that failed to extract or
run. With Llama-3-70B executing the systems it averaged 65.5% over eight benchmarks against
61.6% for self-consistency, the best baseline, and it raised o1-preview's AIME 2024 score by
13.3 points — four of thirty questions.[^mas-gpt]

Puppeteer learns orchestration online. An agent is a combination of a model, a reasoning
pattern — plan, reason, critique, reflect, summarise and the like — and optional tools; at
each step a central orchestrator, started from a 70B reward model, picks the next agent or a
terminating one, and is updated by REINFORCE on correctness minus a cost that grows with steps
and tokens. With runs capped at four steps and three in parallel, its average over four tasks
rose from 0.689 to 0.773 with large models during training, against 0.690 for AFlow, the
strongest rerun baseline; with a mix of models it beat the same method with one model
(0.773 against 0.745). Over training its graphs became denser and cyclic — agents revisited —
and raising the caps on depth or width beyond the default added redundancy and cost and
sometimes lowered accuracy.[^puppeteer] The cycles are revisits in time; unrolled, each is a
new node.

EIB-Learner, from the propagation study, encodes each agent's role and the query,
runs two small graph neural networks — one over a chain, standing for error suppression, one
over a complete graph, standing for spreading what is right — blends their edge scores with a
weight chosen from the query, and samples a graph. It is trained per benchmark on 40–60
queries by policy gradient. With GPT-4o and four to six agents it averaged 91.38% over six
benchmarks, against 90.04% for G-Designer, 87.53% for multi-agent debate, 85.33% for a random
graph and 82.16% for a complete graph, using about half the complete graph's
tokens.[^propagation] In the same authors' propagation analysis, however, the graphs learned by
AgentPrune and AgentDropout did no better than random graphs of moderate
sparsity.[^propagation]

## When agents talk

The communication-centric survey by Yan et al. sorts timing into three strategies and argues,
without measuring, what each costs. Agents speaking **one at a time** add latency with every
turn and pass early errors to everyone after them. Agents speaking **all at once** may reason
on stale peer outputs, and their conflicting proposals need a separate arbitration step — the
staleness problem drome handles as [invalidation](/context/blocked-and-attribution.md). Adding
a **summariser** to simultaneous talk brings back a sequential step and a model that can
misrepresent what the others said.[^survey]

In the same taxonomy, a shared store that agents post to and read from is a *blackboard*, as
against direct messages. drome's output store, read by reference along typed edges, is a
blackboard in that sense, and the survey's warning applies: it needs control over who may
read and write, and protection against bad entries.[^survey]

Talking is itself costly. In a Minecraft benchmark where every task needs at least two agents
and can be split among them, the best model placed under 40% of the blocks in construction
tasks, all models did worse with four or five agents, and requiring agents to pass detailed
step-by-step plans to each other cut performance by up to 15%. The authors name efficient
communication in natural language as the main bottleneck.[^mindcraft]

Topology is also a security choice: messages between agents leak more than outputs, and which
shapes resist attack depends on the attack — recorded in [security](/context/security.md).

## Limits

The study used 100 questions per GPT experiment, older models (GPT-3.5, GPT-4o, Mistral 7B),
and only regular graphs of six agents (four in an appendix). Most differences are 1–3
points, close to the reported standard deviations, and accuracy does not change steadily
with density. First-round answers were held fixed across topologies to reduce variance; cost
counts input tokens only. The difficulty finding rests on three questions, and the placement
finding on one task.[^sparse-mad]

The propagation study reports no variances or repeated runs, and its propagation results only
as figures, from which the percentages above were read. Its "correct insight" intervention
hands an agent the right answer outright. The MMLU test set in its main comparison has 153
questions; agent roles are fixed and hand-written; and its baseline figures follow
G-Designer's setup.[^propagation]

G-Designer reports no variances either. It trains and tests on queries from the same
benchmark, ran multi-agent methods at temperature 1 and single agents at 0, had GPT-4 write
the agent profiles, and shows its adaptivity through selected examples; its abstract quotes
only the smaller of its two attack results.[^g-designer]

AgentPrune, from the same group, shares these gaps: no variances, temperature 1, training
queries drawn from the test benchmark, and attack results only as figures. Its tables contain
slips — the chain's average given as 92.92 where its row averages 82.92, GPTSwarm on HumanEval
at 88.49 in one table and 84.49 in another — and its PHP figures differ from G-Designer's
while most other baseline rows are identical.[^agentprune]

MacNet uses one model, GPT-3.5, and some of its baselines are implausible: chain-of-thought
at 0.354 on MMLU, where GPT-3.5 is usually reported near 0.70, and GPTSwarm at 0.237, below
the 0.25 of guessing. Significance is tested only against its own chain. Its scaling results
appear only as figures, without costs, though a 64-node fully connected network runs thousands
of agents; and its explanations — shortcuts between agents, rarer aspects surfacing at
scale — are the authors' conjectures.[^macnet]

AgentBalance's own results carry a red flag: its performance values are identical under the
token-cost budgets and under the latency budgets, on all three benchmarks and in both plug-in
tables, while every baseline's values differ between the two. Its motivating claims rest on
figures; it reports averages over runs without variances; its model pools were built from a
latency proxy (activated parameters) rather than measured latency; two locally served models
were priced at API rates; and all fourteen models come from two families, tested on MMLU,
HumanEval and MATH.[^agentbalance]

DarkForest is a recent preprint: single runs, evaluation sets as small as 50 problems,
reliabilities and thresholds tuned per benchmark on labelled data, and a debate-style baseline
(ReConcile) scoring 16% on HumanEval, which suggests a broken setup.[^darkforest]

The communication-centric survey is a taxonomy; its trade-offs are argued from the literature,
not measured.[^survey]

AnyMAC did not rerun its baselines: it copied G-Designer's figures, produced at temperature 1,
while running itself at temperature 0 on MMLU and AQuA. Where a dataset has no training
split, it trained on the first 80 test items — HumanEval is published as a single set. Its
limitations section places it below the state of the art on HumanEval, where its own table
places it first; and its efficiency and robustness results are figures only.[^anymac]

MAS-GPT's headline table uses the same model to execute systems that built its training data,
and most of its benchmarks share a source with its training queries. It reports no variances;
in its GPT-4o-mini table, GPTSwarm's and AgentVerse's rows are identical on four of five
benchmarks; and it counts cost in model calls, with its own generator as half a call.[^mas-gpt]

Puppeteer has no held-out test: its "initial" and "evolved" scores are two slices of one
online run of about 200 tasks, measured on the stream it learned from. With small models the
evolved phase fell on two of four tasks and gained 0.005 on average. Llama-3.1-8B and MacNet
on it score exactly zero on GSM-Hard; its stated default width (three) disagrees with its
figure's (four); it reports no variances; and its model pools differ in family as well as
size. Its authors note that the reward sees only outcomes and tokens and that the pool of
agents is fixed.[^puppeteer]

ARG-Designer's baseline rows are identical to the propagation study's, from the same group,
so they were probably reused rather than rerun, and that study's EIB-Learner is absent from
the comparison. It reports no variances, trains on queries from the benchmarks it tests,
shows its robustness only as a figure and its new-role ability through one example, and tests
MMLU on 153 questions.[^arg-designer]

[^sparse-mad]: Li, Du, Zhang et al., *Improving Multi-Agent Debate with Sparse Communication
    Topology* (EMNLP 2024; arXiv 2406.11776) — "Experiments: MAD with Single LLM", including
    "Why Does Sparse MAD Work?"; "Experiments: MAD with Multiple LLMs"; "Limitations";
    appendix "ProbMAD".
[^propagation]: Shen, Liu, Dai et al., *Understanding the Information Propagation Effects of
    Communication Topologies in LLM-based Multi-Agent Systems* (EMNLP 2025; arXiv 2505.23352) —
    "Analysis of Communication Topology"; "Methodology"; "Experiments"; "Limitation".
[^g-designer]: Zhang, Yue, Sun et al., *G-Designer: Architecting Multi-agent Communication
    Topologies via Graph Neural Networks* (ICML 2025; arXiv 2410.11782) — "G-Designer";
    "Experiments"; appendix "Case Study" and "Supplementary Results".
[^agentprune]: Zhang, Yue, Li et al., *Cut the Crap: An Economical Communication Pipeline for
    LLM-based Multi-Agent Systems* (ICLR 2025; arXiv 2410.02506) — "LLM-MA as Spatial-temporal
    Graphs"; "Methodology"; "Experiments"; appendix "Temporal Communication Baselines", "Agent
    Attack Implementation" and "Supplemented Experimental Results".
[^macnet]: Qian, Xie, Wang et al., *Scaling Large-Language-Model-based Multi-Agent
    Collaboration* (ICLR 2025; arXiv 2406.07155) — "Multi-Agent Collaboration Network";
    "Evaluation", all four subsections.
[^darkforest]: Li, Wei, Jiang et al., *DarkForest: Less Talk, Higher Accuracy for Multi-Agent
    LLMs* (arXiv 2605.25188) — "DarkForest Design", controlled disclosure; "Evaluation".
[^agentbalance]: Cai, Ning and Liu, *AgentBalance: Backbone-then-Topology Design for
    Cost-Effective Multi-Agent Systems under Budget Constraints* (arXiv 2512.11426) —
    "Introduction", Figure 2; "Methodology"; "Experiments"; appendix "Candidate LLMs",
    "Details of Metrics" and "Evaluation Budgets".
[^anymac]: Wang, Tan, Chen et al., *AnyMAC: Cascading Flexible Multi-Agent Collaboration via
    Next-Agent Prediction* (EMNLP 2025; arXiv 2506.17784) — "Problem Formulation";
    "Methodology"; "Experiments"; "Limitations".
[^arg-designer]: Li, Liu, Wen, Zhang and Pan, *Assemble Your Crew: Automatic Multi-agent
    Communication Topology Design via Autoregressive Graph Generation* (AAAI 2026; arXiv
    2507.18224) — "Problem Formulation"; "ARG-Designer for MAS Topology Design"; "Experiments".
[^mas-gpt]: Ye, Tang, Ge et al., *MAS-GPT: Training LLMs to Build LLM-based Multi-Agent
    Systems* (ICML 2025; arXiv 2503.03686) — "Methodology"; "Experiments", including "Analysis
    of MAS-GPT".
[^puppeteer]: Dang, Qian, Luo et al., *Multi-Agent Collaboration via Evolving Orchestration*
    (NeurIPS 2025; arXiv 2505.19591) — "Method"; "Experiments"; appendix "Supplementary
    Evaluation" and "Limitations".
[^survey]: Yan, Zhang, Zhang et al., *Beyond Self-Talk: A Communication-Centric Survey of
    LLM-Based Multi-Agent Systems* (arXiv 2502.14321) — "Communication Strategy";
    "Communication Paradigm"; "Challenges and Opportunities".
[^mindcraft]: White, Nottingham, Maniar, Robinson, Lillemark, Maheshwari, Qin and Ammanabrolu,
    *Collaborating Action by Action: A Multi-agent LLM Framework for Embodied Reasoning* (arXiv
    2504.17950) — introduction; "Experiments".

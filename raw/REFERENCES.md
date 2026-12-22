# REFERENCES — literature behind drome's design

A bibliography, not a store of documents. Generated 2026-09-12. Entries whose full text is
held in this tree say so; the rest are candidates, and most have not been read.

Like everything in `raw/`, nothing here is authored by us and nothing carries a `verified`
stamp. Unlike the rest of `raw/`, this file is *metadata about* documents rather than a copy
of one: it is mechanically generated, not hand-written, and is regenerated rather than edited.

Four bodies of literature, gathered separately. **The parts are provenance, not a taxonomy:**
they record how each body of work was found, so one subject can appear in more than one —
test-time compute, for instance, arrives both from a course reading list (part 2) and from the
concurrency search (part 4). A paper that qualifies for several parts is written out once, in
the part that says most about why drome holds it, and cross-referenced from the others.

| Part | Subject | Where it came from |
|---|---|---|
| 1 | Combining the outputs of several LLMs | A literature search run for drome, 2026-09-11 |
| 2 | Inference-time compute, verification, self-improving agents | Stanford CS329A's public reading list |
| 3 | Systems drome is compared against | Chosen by hand while designing drome, and already stored here |
| 4 | Running many agents at once | A second search, 2026-09-12, prompted by a claim of ~10,000 concurrent agents |

## Part 1 — combining multiple LLMs

Seven channels, none of which used STORM or its queries:

| Channel | What |
|---|---|
| `s2`, `openalex`, `arxiv` | Keyword search on ten fixed queries |
| `fwd`, `bwd` | Papers citing, and cited by, LLM-Blender, Mixture-of-Agents, FrugalGPT and DeePEn |
| `awesome` | [Awesome-LLM-Ensemble](https://github.com/junchenzhi/Awesome-LLM-Ensemble) at commit `8762c0a6`, hand-curated |
| `web` | Three general web searches |

970 candidates were found and deduplicated on arXiv id, then DOI, then normalised title.
This part lists the **227 in tiers A and B**:

- **Tier A** — found by three or more independent channels.
- **Tier B** — on the curated list, or found by two channels with at least 50 citations.

**Caveats.** On the first run, 2026-09-11, Semantic Scholar's public search endpoint was
rate-limited and only 2 of its 10 keyword queries completed. With an API key on 2026-09-12 all
ten ran: the candidate pool went from 844 to 970 and tier A from 60 to 126, so anything read
before that date saw a smaller list. Citation counts are a
snapshot taken 2026-09-12, mostly from Semantic Scholar, and they move. Tier B carries
off-topic entries inherited from the curated list. Sections are assigned by keyword over title
and abstract, so a paper may sit under the wrong heading. Abstracts are the publishers' own,
truncated to the first sentences. `S` marks a reference that Stanford STORM's pilot article
cited.

### Surveys and benchmarks

#### Multi-Agent Collaboration Mechanisms: A Survey of LLMs

Khanh-Tung Tran, Dung Dao, Minh-Duong Nguyen, Quoc-Viet Pham, Barry O'Sullivan, Hoang D. Nguyen. *arXiv preprint*, 2025-01-10. Cited by 571. [arXiv:2501.06322](https://arxiv.org/abs/2501.06322)

> With recent advances in Large Language Models (LLMs), Agentic AI has become phenomenal in real-world applications, moving toward multiple LLM-based agents to perceive, learn, reason, and act collaboratively.…

tier B · found via `fwd`, `s2`.

#### Model Merging in LLMs, MLLMs, and Beyond: Methods, Theories, Applications, and Opportunities

Enneng Yang, Li Shen, Guibing Guo, Xingwei Wang, Xiaochun Cao, Jie Zhang, Dacheng Tao. *ACM Computing Surveys*, 2024-08-14. Cited by 302. [arXiv:2408.07666](https://arxiv.org/abs/2408.07666)

> Model merging is an efficient empowerment technique in the machine learning community that does not require the collection of raw training data and does not require expensive computation.…

tier B · found via `awesome`.

#### RouterBench: A Benchmark for Multi-LLM Routing System

Qi Hu, J. Bieker, Xiuyu Li, Nan Jiang, Benjamin Keigwin, Gaurav Ranganath, Kurt Keutzer, S. Upadhyay. *arXiv preprint*, 2024-03-18. Cited by 230. [arXiv:2403.12031](https://arxiv.org/abs/2403.12031)

> As the range of applications for Large Language Models (LLMs) continues to grow, the demand for effective serving solutions becomes increasingly critical. Despite the versatility of LLMs, no single model can optimally address all tasks and applications, particularly when balancing performance with cost.…

**Stored:** `routing/routerbench-benchmark-multi-llm-routing-system.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `openalex`, `s2`.

#### Large Language Model Routing with Benchmark Datasets

Tal Shnitzer, Anthony Ou, M'irian Silva, Kate Soule, Yuekai Sun, Justin Solomon, Neil Thompson, M. Yurochkin. *arXiv preprint*, 2023-09-27. Cited by 197. [arXiv:2309.15789](https://arxiv.org/abs/2309.15789)

> There is a rapidly growing number of open-source Large Language Models (LLMs) and benchmark datasets to compare them. While some models dominate these benchmarks, no single model typically achieves the best accuracy in all tasks and use cases.…

**Stored:** `routing/large-language-model-routing-benchmark-datasets.tex`. tier B · found via `bwd`, `fwd`.

#### A Survey on Test-Time Scaling in Large Language Models: What, How, Where, and How Well?

Qiyuan Zhang, Fuyuan Lyu, Zexu Sun, Lei Wang, Weixu Zhang, Zhihan Guo et al.. *arXiv preprint*, 2025-03-31. Cited by 186. [arXiv:2503.24235](https://arxiv.org/abs/2503.24235)

> As enthusiasm for scaling computation (data and parameters) in the pretraining era gradually diminished, test-time scaling (TTS), also referred to as ``test-time computing'' has emerged as a prominent research focus.…

tier B · found via `awesome`.

#### AEGIS: Online Adaptive AI Content Safety Moderation with Ensemble of LLM Experts

Shaona Ghosh, Prasoon Varshney, Erick Galinkin, Christopher Parisien. *arXiv preprint*, 2024-04-09. Cited by 156. [arXiv:2404.05993](https://arxiv.org/abs/2404.05993)

> As Large Language Models (LLMs) and generative AI become more widespread, the content safety risks associated with their use also increase. We find a notable deficiency in high-quality content safety datasets and benchmarks that comprehensively cover a wide range of critical safety areas.…

tier B · found via `openalex`, `s2`.

#### Deep Model Fusion: A Survey

Weishi Li, Yong Peng, Miao Zhang, Liang Ding, Han Hu, Li Shen. *IEEE Transactions on Neural Networks and Learning Systems*, 2023-09-27. Cited by 129. [arXiv:2309.15698](https://arxiv.org/abs/2309.15698)

> Deep model fusion/merging is an emerging technique that integrates parameters or predictions from multiple deep learning (DL) models into a unified framework. It combines the abilities of different models to compensate for the biases and errors of an individual model, improving overall performance.…

tier B · found via `awesome`.

#### Harnessing Multiple Large Language Models: A Survey on LLM Ensemble

Zhijun Chen, Jingzheng Li, Pengpeng Chen, Zhuoran Li, Kai Sun, Yu Luo et al.. *arXiv preprint*, 2025-02-25. Cited by 126. [arXiv:2502.18036](https://arxiv.org/abs/2502.18036)

> LLM Ensemble -- which involves the comprehensive use of multiple large language models (LLMs), each aimed at handling user queries during downstream inference, to benefit from their individual strengths -- has gained substantial attention recently.…

**Stored:** `surveys/harnessing-multiple-large-language-models-survey.tex`. tier A · cited by STORM `S` · found via `arxiv`, `awesome`, `fwd`, `openalex`, `s2`, `web`.

#### Ensemble Large Language Models: A Survey

Ibomoiye Domor Mienye, Theo G. Swart. *Information*, 2025-08-13. Cited by 74. [doi:10.3390/info16080688](https://doi.org/10.3390/info16080688)

> Large language models (LLMs) have transformed the field of natural language processing (NLP), achieving state-of-the-art performance in tasks such as translation, summarization, and reasoning.…

tier B · found via `fwd`, `openalex`.

#### Toward Edge General Intelligence With Multiple-Large Language Model (Multi-LLM): Architecture, Trust, and Orchestration

Haoxiang Luo, Yinqiu Liu, Ruichen Zhang, Jiacheng Wang, Gang Sun, D. Niyato et al.. *IEEE Transactions on Cognitive Communications and Networking*, 2025-07-01. Cited by 72. [arXiv:2507.00672](https://arxiv.org/abs/2507.00672)

> Edge computing enables real-time data processing closer to its source, thus improving the latency and performance of edge-enabled AI applications. However, predictive AI models often fall short when dealing with complex, dynamic tasks that require advanced reasoning and multimodal data processing.…

tier B · found via `awesome`.

#### A Survey on Model MoErging: Recycling and Routing Among Specialized Experts for Collaborative Learning

Prateek Yadav, Colin Raffel, Mohammed Muqeeth, Lucas Caccia, Haokun Liu, Tian-Xiang Chen et al.. *arXiv preprint*, 2024-08-13. Cited by 71. [arXiv:2408.07057](https://arxiv.org/abs/2408.07057)

> The availability of performant pre-trained models has led to a proliferation of fine-tuned expert models that are specialized to a particular domain or task. Model MoErging methods aim to recycle expert models to create an aggregate system with improved performance or generalization.…

tier B · found via `awesome`.

#### Merge, Ensemble, and Cooperate! A Survey on Collaborative Strategies in the Era of Large Language Models

Jinliang Lu, Ziliang Pang, Min Xiao, Yaochen Zhu, R. Xia, Jiajun Zhang. *arXiv preprint*, 2024-07-08. Cited by 70. [arXiv:2407.06089](https://arxiv.org/abs/2407.06089)

> The remarkable success of Large Language Models (LLMs) has ushered natural language processing (NLP) research into a new era. Despite their diverse capabilities, LLMs trained on different corpora exhibit varying strengths and weaknesses, leading to challenges in maximizing their overall efficiency and versatility.…

**Stored:** `surveys/merge-ensemble-cooperate-survey-collaborative-strategies.tex`. tier A · found via `awesome`, `fwd`, `openalex`, `web`.

#### RouterEval: A Comprehensive Benchmark for Routing LLMs to Explore Model-level Scaling Up in LLMs

Zhongzhan Huang, Guoming Ling, Vincent S. Liang, Yupei Lin, Yandong Chen, Shan Zhong, Hefeng Wu, Liang Lin. *Conference on Empirical Methods in Natural Language Processing*, 2025-03-08. Cited by 62. [arXiv:2503.10657](https://arxiv.org/abs/2503.10657)

> Routing large language models (LLMs) is a new paradigm that uses a router to recommend the best LLM from a pool of candidates for a given input.…

tier B · found via `awesome`, `fwd`.

#### LLMRouterBench: A Massive Benchmark and Unified Framework for LLM Routing

Hao Li, Yiqun Zhang, Zhaoyan Guo, Chenxu Wang, Shengji Tang, Qiaosheng Zhang et al.. *Annual Meeting of the Association for Computational Linguistics*, 2026-01-12. Cited by 27. [arXiv:2601.07206](https://arxiv.org/abs/2601.07206)

> Large language model (LLM) routing assigns each query to the most suitable model from an ensemble. We introduce LLMRouterBench, a large-scale benchmark and unified framework for LLM routing. It comprises over 400K instances from 21 datasets and 33 models.…

**Stored:** `routing/llmrouterbench-massive-benchmark-unified-framework-llm.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `s2`.

#### Leveraging Uncertainty Estimation for Efficient LLM Routing

Tuo Zhang, Asal Mehradfar, Dimitrios Dimitriadis, S. Avestimehr. *arXiv preprint*, 2025-02-16. Cited by 24. [arXiv:2502.11021](https://arxiv.org/abs/2502.11021)

> Deploying large language models (LLMs) in edge-cloud environments requires an efficient routing strategy to balance cost and response quality.…

**Stored:** `routing/leveraging-uncertainty-estimation-efficient-llm-routing.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### A Survey on Collaborative Mechanisms Between Large and Small Language Models

Yi Chen, Jiahao Zhao, Haohao Han. *arXiv preprint*, 2025-05-12. Cited by 24. [arXiv:2505.07460](https://arxiv.org/abs/2505.07460)

> Large Language Models (LLMs) deliver powerful AI capabilities but face deployment challenges due to high resource costs and latency, whereas Small Language Models (SLMs) offer efficiency and deployability at the cost of reduced performance.…

tier B · found via `awesome`.

#### Dynamic Model Routing and Cascading for Efficient LLM Inference: A Survey

Yasmin Moslem, John D. Kelleher. *arXiv preprint*, 2026-02-23. Cited by 20. [arXiv:2603.04445](https://arxiv.org/abs/2603.04445)

> The rapid growth of large language models (LLMs) with diverse capabilities, costs, and domains has created a critical need for intelligent model selection at inference time. While smaller models suffice for routine queries, complex tasks demand more capable models.…

**Stored:** `surveys/dynamic-model-routing-cascading-efficient-llm.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `s2`, `web`.

#### Ensemble Learning for Large Language Models in Text and Code Generation: A Survey

Mari Ashiga, Wei Jie, Fan Wu, Vardan K. Voskanyan, Fateme Dinmohammadi, Paul Brookes et al.. *IEEE Transactions on Artificial Intelligence*, 2025-03-13. Cited by 18. [arXiv:2503.13505](https://arxiv.org/abs/2503.13505)

> Generative pretrained transformers (GPTs) are foundational large language models (LLMs) for text generation. However, individual LLMs often produce inconsistent outputs and exhibit biases, limiting their representation of diverse language patterns.…

**Stored:** `surveys/ensemble-learning-large-language-models-text.tex`. tier A · cited by STORM `S` · found via `arxiv`, `fwd`, `s2`, `web`.

#### Doing More with Less: A Survey on Routing Strategies for Resource Optimisation in Large Language Model-Based Systems

C. Varangot-Reille, Christophe Bouvard, Mathieu Ciancone, Antoine Gourru, Marion Schaeffer, F. Jacquenet. *Journal of Artificial Intelligence Research*, 2025-02-01. Cited by 18. [arXiv:2502.00409](https://arxiv.org/abs/2502.00409)

> Background: Large Language Model (LLM)-based systems, such as conversational agents, are usually designed with monolithic, static architectures that rely on a single, general-purpose LLM to handle all user queries.…

tier B · found via `awesome`, `fwd`.

#### Towards Efficient Multi-LLM Inference: Characterization and Analysis of LLM Routing and Hierarchical Techniques

Adarsh Prasad Behera, J. Champati, Roberto Morabito, Sasu Tarkoma, J. Gross. *arXiv preprint*, 2025-06-06. Cited by 14. [arXiv:2506.06579](https://arxiv.org/abs/2506.06579)

> Recent progress in Language Models (LMs) has dramatically advanced the field of natural language processing (NLP), excelling at tasks like text generation, summarization, and question answering.…

**Stored:** `routing/towards-efficient-multi-llm-inference-characterization.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `openalex`, `s2`.

#### MMR-Bench: A Comprehensive Benchmark for Multimodal LLM Routing

Haoxuan Ma, Guannan Lai, Han-Jia Ye. *arXiv preprint*, 2026-01-25. Cited by 10. [arXiv:2601.17814](https://arxiv.org/abs/2601.17814)

> Multimodal large language models (MLLMs) have advanced rapidly, yet heterogeneity in architecture, alignment strategies, and efficiency means that no single model is uniformly superior across tasks.…

**Stored:** `routing/mmr-bench-comprehensive-benchmark-multimodal-llm.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Bench-CoE: a Framework for Collaboration of Experts from Benchmark

Yuanshuai Wang, Xingjian Zhang, Jinkun Zhao, Siwei Wen, Peilin Feng, Shuhao Liao, Lei Huang, Wenjun Wu. *arXiv preprint*, 2024-12-05. Cited by 7. [arXiv:2412.04167](https://arxiv.org/abs/2412.04167)

> Large Language Models (LLMs) are key technologies driving intelligent systems to handle multiple tasks. To meet the demands of various tasks, an increasing number of LLMs-driven experts with diverse capabilities have been developed, accompanied by corresponding benchmarks to evaluate their performance.…

tier B · found via `awesome`.

#### Task-Aware LLM Routing with Multi-Level Task-Profile-Guided Data Synthesis for Cold-Start Scenarios

Hui Liu, Bing-Ruei Zou, Ke Chen, Jie Liu, Wenya Wang, Haoliang Li. *Annual Meeting of the Association for Computational Linguistics*, 2026-04-10. Cited by 6. [arXiv:2604.09377](https://arxiv.org/abs/2604.09377)

> Large language models (LLMs) exhibit substantial variability in performance and computational cost across tasks and queries, motivating routing systems that select models to meet user-specific cost-performance trade-offs.…

**Stored:** `routing/task-aware-llm-routing-multi-level.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Scoring, Reasoning, and Selecting the Best! Ensembling Large Language Models via a Peer-Review Process

Zhijun Chen, Zeyu Ji, Qianren Mao, Junhang Cheng, Bangji Qin, Hao Wu et al.. *arXiv preprint*, 2025-12-29. Cited by 5. [arXiv:2512.23213](https://arxiv.org/abs/2512.23213)

> We propose LLM-PeerReview, an unsupervised LLM Ensemble method that selects the most ideal response from multiple LLM-generated candidates for each query, harnessing the collective wisdom of multiple models with diverse strengths.…

**Stored:** `ensembling/scoring-reasoning-selecting-best-ensembling-large.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `s2`.

#### RouteProfile: Graph-Based Profiling for Cold-Start LLM Routing

Jing Xu, Hongji Pu, Tao Feng, Haozhen Zhang, Jiaxuan You, Ge Liu. *arXiv preprint*, 2026-04-30. Cited by 1. [arXiv:2605.00180](https://arxiv.org/abs/2605.00180)

> LLM routing is increasingly important for selecting suitable models under diverse user needs and deployment constraints, but its practical effectiveness depends on continual adaptation to emerging queries and newly released models.…

**Stored:** `routing/routeprofile-graph-based-profiling-cold-start.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### RouteJudge: An Open Platform for Reproducible and Preference-Aware LLM Routing

Guannan Lai, Haoran Hu, Han-Jia Ye. *arXiv preprint*, 2026-06-17. Cited by 1. [arXiv:2606.18774](https://arxiv.org/abs/2606.18774)

> We present RouteJudge, an online pairwise preference evaluation framework for LLM routing systems, with a public platform available at https://routejudge.cn. Different from model-level response evaluation, RouteJudge focuses on router-level decision quality.…

**Stored:** `routing/routejudge-open-platform-reproducible-preference-aware.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### EMAFusion: A Self-Optimizing System for Seamless LLM Selection and Integration

Soham Shah, Kumar Shridhar, Surojit Chatterjee, Souvik Sen. *arXiv preprint*, 2025-04-14. Cited by 1. [arXiv:2504.10681](https://arxiv.org/abs/2504.10681)

> While recent advances in large language models (LLMs) have significantly enhanced performance across diverse natural language tasks, the high computational and financial costs associated with their deployment remain substantial barriers.…

tier B · found via `awesome`, `fwd`.

#### BEATS: Bootstrapping E-commerce Attribute Taxonomies for Search through Iterative Human-AI Collaboration

Yung-Yu Shih, Shang-Yu Su, T. Ho, Dongzhe Wang, Yun-Nung Chen. *Annual International ACM SIGIR Conference on Research and Development in Information Retrieval*, 2026-06-03. Cited by 0. [arXiv:2606.04909](https://arxiv.org/abs/2606.04909)

> E-commerce platforms in emerging markets often operate with underdeveloped product catalogs that contain only category taxonomies but lack structured attribute schemas.…

tier B · found via `awesome`.

### Cascades, deferral and escalation

#### FrugalGPT: How to Use Large Language Models While Reducing Cost and Improving Performance

Lingjiao Chen, M. Zaharia, James Y. Zou. *Trans. Mach. Learn. Res.*, 2023-05-09. Cited by 950. [arXiv:2305.05176](https://arxiv.org/abs/2305.05176)

> There is a rapidly growing number of large language models (LLMs) that users can query for a fee. We review the cost associated with querying popular LLM APIs, e.g. GPT-4, ChatGPT, J1-Jumbo, and find that these models have heterogeneous pricing structures, with fees that can differ by two orders of magnitude.…

**Stored:** `cascades/frugalgpt.tex`. tier B · found via `awesome`.

#### Large Language Model Cascades with Mixture of Thoughts Representations for Cost-efficient Reasoning

Murong Yue, Jie Zhao, Min Zhang, Li Du, Ziyu Yao. *International Conference on Learning Representations*, 2023-10-04. Cited by 183. [arXiv:2310.03094](https://arxiv.org/abs/2310.03094)

> Large language models (LLMs) such as GPT-4 have exhibited remarkable performance in a variety of tasks, but this strong performance often comes with the high expense of using paid API services.…

**Stored:** `cascades/large-language-model-cascades-mixture-thoughts.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `openalex`.

#### Language Model Cascades: Token-level uncertainty and beyond

Neha Gupta, Harikrishna Narasimhan, Wittawat Jitkrittum, A. Rawat, A. Menon, Sanjiv Kumar. *International Conference on Learning Representations*, 2024-04-15. Cited by 141. [arXiv:2404.10136](https://arxiv.org/abs/2404.10136)

> Recent advances in language models (LMs) have led to significant improvements in quality on complex NLP tasks, but at the expense of increased inference costs.…

**Stored:** `cascades/language-model-cascades-token-level-uncertainty.tex`. tier B · found via `awesome`, `openalex`.

#### Cascade Speculative Drafting for Even Faster LLM Inference

Ziyi Chen, Xiaocong Yang, Jiacheng Lin, Chenkai Sun, Jie Huang, Kevin Chen-Chuan Chang. *Neural Information Processing Systems*, 2023-12-18. Cited by 104. [arXiv:2312.11462](https://arxiv.org/abs/2312.11462)

> Introduced to enhance the efficiency of large language model (LLM) inference, speculative decoding operates by having a smaller model generate a draft.…

tier B · found via `openalex`, `s2`.

#### MasRouter: Learning to Route LLMs for Multi-Agent Systems

Yanwei Yue, Gui-Min Zhang, Boyang Liu, Guancheng Wan, Kun Wang, Dawei Cheng, Yiyan Qi. *Annual Meeting of the Association for Computational Linguistics*, 2025-02-16. Cited by 85. [arXiv:2502.11133](https://arxiv.org/abs/2502.11133)

> Multi-agent systems (MAS) powered by Large Language Models (LLMs) have been demonstrated to push the boundaries of LLM capabilities, yet they often incur significant costs and face challenges in dynamic LLM selection.…

tier B · found via `arxiv`, `fwd`.

#### A Unified Approach to Routing and Cascading for LLMs

Jasper Dekoninck, Maximilian Baader, Martin T. Vechev. *International Conference on Machine Learning*, 2024-10-14. Cited by 79. [arXiv:2410.10347](https://arxiv.org/abs/2410.10347)

> The availability of a wide range of large language models (LLMs) embedded in various agentic systems has significantly increased the potential of model selection strategies to improve the cost-performance tradeoff.…

**Stored:** `cascades/unified-approach-routing-cascading-llms.tex`. tier B · found via `awesome`, `fwd`.

#### Model Cascading: Towards Jointly Improving Efficiency and Accuracy of NLP Systems

Neeraj Varshney, Chitta Baral. *Conference on Empirical Methods in Natural Language Processing*, 2022-10-11. Cited by 53. [arXiv:2210.05528](https://arxiv.org/abs/2210.05528)

> Do all instances need inference through the big models for a correct prediction? Perhaps not; some instances are easy and can be answered correctly by even small capacity models. This provides opportunities for improving the computational efficiency of systems.…

**Stored:** `cascades/model-cascading-towards-jointly-improving-efficiency.tex`. tier B · found via `awesome`.

#### Agreement-Based Cascading for Efficient Inference

Steven Kolawole, D. Dennis, Ameet Talwalkar, Virginia Smith. *Trans. Mach. Learn. Res.*, 2024-07-02. Cited by 21. [arXiv:2407.02348](https://arxiv.org/abs/2407.02348)

> Adaptive inference schemes reduce the cost of machine learning inference by assigning smaller models to easier examples, attempting to avoid invocation of larger models when possible. In this work we explore a simple, effective adaptive inference technique we term Agreement-Based Cascading (ABC).…

**Stored:** `cascades/agreement-based-cascading-efficient-inference.tex`. cited by STORM `S`, found by no other channel.

#### Cost-Saving LLM Cascades with Early Abstention

Michael J. Zellinger, Rex Liu, Matt Thomson. *arXiv preprint*, 2025-02-13. Cited by 13. [arXiv:2502.09054](https://arxiv.org/abs/2502.09054)

> LLM cascades deploy small LLMs to answer most queries, limiting the use of large and expensive LLMs to difficult queries. This approach can significantly reduce costs without impacting performance. However, risk-sensitive domains such as finance or medicine place an additional premium on avoiding model errors.…

**Stored:** `cascades/cost-saving-llm-cascades-early-abstention.tex`. tier A · found via `arxiv`, `fwd`, `openalex`.

#### Cascaded Language Models for Cost-Effective Human-AI Decision-Making

Claudio Fanconi, Mihaela van der Schaar. *Neural Information Processing Systems*, 2025-06-13. Cited by 9. [arXiv:2506.11887](https://arxiv.org/abs/2506.11887)

> A challenge in human-AI decision-making is to balance three factors: the correctness of predictions, the cost of knowledge and reasoning complexity, and the confidence about whether to abstain from automated answers or escalate to human experts.…

**Stored:** `cascades/cascaded-language-models-cost-effective-human.tex`. tier A · found via `fwd`, `s2`, `web`.

#### Rational Tuning of LLM Cascades via Probabilistic Modeling

Michael J. Zellinger, Matt Thomson. *Trans. Mach. Learn. Res.*, 2025-01-16. Cited by 8. [arXiv:2501.09345](https://arxiv.org/abs/2501.09345)

> Understanding the reliability of large language models (LLMs) has recently garnered significant attention. Given LLMs' propensity to hallucinate, as well as their high sensitivity to prompt design, it is already challenging to predict the performance of an individual LLM.…

**Stored:** `cascades/rational-tuning-llm-cascades-probabilistic-modeling.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Semantic Agreement Enables Efficient Open-Ended LLM Cascades

Duncan Soiffer, Steven Kolawole, Virginia Smith. *Conference on Empirical Methods in Natural Language Processing*, 2025-09-26. Cited by 7. [arXiv:2509.21837](https://arxiv.org/abs/2509.21837)

> Cascade systems route computational requests to smaller models when possible and defer to larger models only when necessary, offering a promising approach to balance cost and quality in LLM deployment.…

**Stored:** `cascades/semantic-agreement-enables-efficient-open-ended.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `s2`, `web`.

#### Privacy-preserved LLM Cascade via CoT-enhanced Policy Learning

Kai Zhang, Congchao Wang, Liqian Peng, Alec Go, Xiaozhong Liu. *Web Search and Data Mining*, 2024-10-10. Cited by 7. [arXiv:2410.08014](https://arxiv.org/abs/2410.08014)

> Large Language Models (LLMs) have attracted significant attention for on-device applications, delivering strong performance across a variety of real-world tasks. However, hardware constraints on edge devices limit model capacity, often resulting in suboptimal performance.…

**Stored:** `cascades/privacy-preserved-llm-cascade-cot-enhanced.tex`. tier A · cited by STORM `S` · found via `arxiv`, `fwd`, `s2`.

#### Auto prompting without training labels: An LLM cascade for product quality assessment in e-commerce catalogs

Soham Satyadharma, F. Sheikholeslami, Swati Kaul, A. U. Batur, S. Khan. *Conference on Empirical Methods in Natural Language Processing*, 2025-10-27. Cited by 4. [arXiv:2510.23941](https://arxiv.org/abs/2510.23941)

> We introduce a novel, training free cascade for auto-prompting Large Language Models (LLMs) to assess product quality in e-commerce.…

tier A · found via `arxiv`, `openalex`, `s2`.

#### TwinRouterBench: Fast Static and Live Dynamic Evaluation for Realistic Agentic LLM Routing

Pei Yang, Wanyi Chen, Tong Yang, Pengbin Feng, Jiarong Xing, Wentao Guo et al.. *arXiv preprint*, 2026-05-14. Cited by 4. [arXiv:2605.18859](https://arxiv.org/abs/2605.18859)

> LLM routing matters most in long-horizon applications such as coding agents, deep research systems, and computer-use agents, where a single user request triggers many model calls.…

**Stored:** `routing/twinrouterbench-fast-static-live-dynamic-evaluation.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### UCCI: Calibrated Uncertainty for Cost-Optimal LLM Cascade Routing

Varun Kotte. *arXiv preprint*, 2026-05-11. Cited by 3. [arXiv:2605.18796](https://arxiv.org/abs/2605.18796)

> LLM cascades and model routing promise lower inference cost by sending easy queries to a small model and escalating hard ones to a large model, but most deployed routers use uncalibrated confidence scores and require per-workload threshold tuning.…

**Stored:** `cascades/ucci-calibrated-uncertainty-cost-optimal-llm.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### RACER: Risk-Aware Calibrated Efficient Routing for Large Language Models

Sai Hao, Hao Zeng, Hongxin Wei, Bingyi Jing. *arXiv preprint*, 2026-02-20. Cited by 3. [arXiv:2603.06616](https://arxiv.org/abs/2603.06616)

> Efficiently routing queries to the optimal large language model (LLM) is crucial for optimizing the cost-performance trade-off in multi-model systems. However, most existing routers rely on single-model selection, making them susceptible to misrouting.…

**Stored:** `routing/racer-risk-aware-calibrated-efficient-routing.tex`. tier A · found via `arxiv`, `awesome`, `fwd`.

#### From Deferral to Learning: Online In-Context Knowledge Distillation for LLM Cascades

Yu Wu, Shu Wu, Ye Tao, Yansong Li, Anand D. Sarwate. *arXiv preprint*, 2025-09-26. Cited by 1. [arXiv:2509.22984](https://arxiv.org/abs/2509.22984)

> Standard LLM cascades improve efficiency by deferring difficult queries from weak to strong models. However, these systems are typically static: when faced with repeated or semantically similar queries, they redundantly consult the expensive model, failing to adapt during inference.…

**Stored:** `cascades/from-deferral-learning-online-context-knowledge.tex`. tier A · cited by STORM `S` · found via `arxiv`, `fwd`, `s2`, `web`.

#### Is Escalation Worth It? A Decision-Theoretic Characterization of LLM Cascades

Dylan Bouchard. *arXiv preprint*, 2026-05-07. Cited by 0. [arXiv:2605.06350](https://arxiv.org/abs/2605.06350)

> Model cascades, in which a cheap LLM defers to an expensive one on low-confidence queries, are widely used to navigate the cost-quality tradeoff at deployment.…

**Stored:** `cascades/escalation-worth-it-decision-theoretic-characterization.tex`. tier A · found via `arxiv`, `awesome`, `s2`, `web`.

#### Conformal Cascade: Distribution-Free Accuracy Guarantees for Multi-Tier LLM Inference

Yifan Dou, Shikan Lian, Shibo Li. *arXiv preprint*, 2026-07-27. Cited by 0. [arXiv:2607.25018](https://arxiv.org/abs/2607.25018)

> Large language model (LLM) cascades reduce inference cost by routing easy queries to a small model and deferring hard queries to a larger one.…

**Stored:** `cascades/conformal-cascade-distribution-free-accuracy-guarantees.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### HoneyRoute: Honeypot-Model Routing for Adversarial LLM Serving

Han Jin. *arXiv (Cornell University)*, 2026-09-08. Cited by 0. [arXiv:2609.08306](https://arxiv.org/abs/2609.08306)

> We introduce HoneyRoute, an inference-serving layer that detects whether an incoming request is malicious and, if so, routes it to a dedicated honeypot model, shielding production while the adversary's interaction is continuously harvested for intelligence.…

**Stored:** `routing/honeyroute-honeypot-model-routing-adversarial-llm.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Forced Deferral: Manipulating Routing Decisions in Multimodal LLM Cascades

Zhongye Liu, Yaopei Zeng, Yurui Chang, Lu Lin. *arXiv preprint*, 2026-06-13. Cited by 0. [arXiv:2606.15308](https://arxiv.org/abs/2606.15308)

> While multimodal large language models (MLLMs) have shown strong visual reasoning abilities, serving a large model for every query is computationally expensive. MLLM cascades mitigate this cost by first querying a weak but cheaper model and deferring to a strong model when the weak model's output is unconfident.…

**Stored:** `cascades/forced-deferral-manipulating-routing-decisions-multimodal.tex`. tier A · found via `arxiv`, `fwd`, `web`.

#### SCoOP: Semantic Consistent Opinion Pooling for Uncertainty Quantification in Multiple Vision-Language Model Systems

C. Yu, Brian Jalaian, Nathaniel D. Bastian. *arXiv preprint*, 2026-03-25. Cited by 0. [arXiv:2603.23853](https://arxiv.org/abs/2603.23853)

> Combining multiple Vision-Language Models (VLMs) can enhance multimodal reasoning and robustness, but aggregating heterogeneous models'outputs amplifies uncertainty and increases the risk of hallucinations.…

tier B · found via `awesome`.

### Routing and model selection

#### RouteLLM: Learning to Route LLMs with Preference Data

Isaac Ong, Amjad Almahairi, Vincent Wu, Wei-Lin Chiang, Tianhao Wu, Joseph E. Gonzalez, M. W. Kadous, Ion Stoica. *arXiv preprint*, 2024-06-26. Cited by 667. [arXiv:2406.18665](https://arxiv.org/abs/2406.18665)

> Large language models (LLMs) exhibit impressive capabilities across a wide range of tasks, yet the choice of which model to use often involves a trade-off between performance and cost. More powerful models, though effective, come with higher expenses, while less capable models are more cost-effective.…

**Stored:** `routing/routellm-learning-route-llms-preference-data.tex`. tier A · found via `awesome`, `fwd`, `openalex`.

#### Hybrid LLM: Cost-Efficient and Quality-Aware Query Routing

Dujian Ding, Ankur Mallick, Chi Wang, Robert Sim, Subhabrata Mukherjee, Victor Rühle, L. Lakshmanan, A. Awadallah. *International Conference on Learning Representations*, 2024-04-22. Cited by 419. [arXiv:2404.14618](https://arxiv.org/abs/2404.14618)

> Large language models (LLMs) excel in most NLP tasks but also require expensive cloud servers for deployment due to their size, while smaller models that can be deployed on lower cost (e.g., edge) devices, tend to lag behind in terms of response quality.…

**Stored:** `routing/hybrid-llm-cost-efficient-quality-aware.tex`. tier A · found via `awesome`, `fwd`, `openalex`, `s2`.

#### GraphRouter: A Graph-based Router for LLM Selections

Tao Feng, Yanzhen Shen, Jiaxuan You. *International Conference on Learning Representations*, 2024-10-04. Cited by 169. [arXiv:2410.03834](https://arxiv.org/abs/2410.03834)

> The rapidly growing number and variety of Large Language Models (LLMs) present significant challenges in efficiently selecting the appropriate LLM for a given query, especially considering the trade-offs between performance and computational cost.…

tier B · found via `awesome`, `fwd`.

#### Routing to the Expert: Efficient Reward-guided Ensemble of Large Language Models

Keming Lu, Hongyi Yuan, Runji Lin, Junyang Lin, Zheng Yuan, Chang Zhou, Jingren Zhou. *North American Chapter of the Association for Computational Linguistics*, 2023-11-15. Cited by 163. [arXiv:2311.08692](https://arxiv.org/abs/2311.08692)

> The complementary potential of Large Language Models (LLM) assumes off-the-shelf LLMs have heterogeneous expertise in a wide range of domains and tasks so that an ensemble of LLMs can achieve consistently better performance.…

**Stored:** `routing/routing-expert-efficient-reward-guided-ensemble.tex`. tier A · found via `awesome`, `bwd`, `fwd`, `openalex`, `s2`.

#### AutoMix: Automatically Mixing Language Models

Aman Madaan, Pranjal Aggarwal, Ankit Anand, Srividya Pranavi Potharaju, Swaroop Mishra, Pei Zhou et al.. *Neural Information Processing Systems*, 2023-10-19. Cited by 125. [arXiv:2310.12963](https://arxiv.org/abs/2310.12963)

> Large language models (LLMs) are now available from cloud API providers in various sizes and configurations. While this diversity offers a broad spectrum of choices, effectively leveraging the options to optimize computational cost and performance remains challenging.…

**Stored:** `cascades/automix-automatically-mixing-language-models.tex`. tier B · found via `awesome`.

#### Fly-Swat or Cannon? Cost-Effective Language Model Choice via Meta-Modeling

Marija vSakota, Maxime Peyrard, Robert West. *Web Search and Data Mining*, 2023-08-11. Cited by 120. [arXiv:2308.06077](https://arxiv.org/abs/2308.06077)

> Generative language models (LMs) have become omnipresent across data science. For a wide variety of tasks, inputs can be phrased as natural language prompts for an LM, from whose output the solution can then be extracted.…

tier B · found via `awesome`.

#### Universal Model Routing for Efficient LLM Inference

Wittawat Jitkrittum, Harikrishna Narasimhan, A. Rawat, Jeevesh Juneja, Zifeng Wang, Chen-Yu Lee et al.. *arXiv preprint*, 2025-02-12. Cited by 90. [arXiv:2502.08773](https://arxiv.org/abs/2502.08773)

> Model routing is a simple technique for reducing the inference cost of large language models (LLMs), wherein one maintains a pool of candidate LLMs, and learns to route each prompt to the smallest feasible LLM. Existing works focus on learning a router for a fixed pool of LLMs.…

**Stored:** `routing/universal-model-routing-efficient-llm-inference.tex`. tier A · found via `fwd`, `openalex`, `s2`.

#### TensorOpera Router: A Multi-Model Router for Efficient LLM Inference

Dimitris Stripelis, Zijian Hu, Jipeng Zhang, Zhaozhuo Xu, A. Shah, Han Jin et al.. *Conference on Empirical Methods in Natural Language Processing*, 2024-08-22. Cited by 70. [arXiv:2408.12320](https://arxiv.org/abs/2408.12320)

> With the rapid growth of Large Language Models (LLMs) across various domains, numerous new LLMs have emerged, each possessing domain-specific expertise. This proliferation has highlighted the need for quick, high-quality, and cost-effective LLM query response methods.…

tier B · found via `awesome`, `fwd`.

#### Router-R1: Teaching LLMs Multi-Round Routing and Aggregation via Reinforcement Learning

Haozhen Zhang, Tao Feng, Jiaxuan You. *Neural Information Processing Systems*, 2025-06-10. Cited by 68. [arXiv:2506.09033](https://arxiv.org/abs/2506.09033)

> The rapid emergence of diverse large language models (LLMs) has spurred the development of LLM routers that assign user queries to the most suitable model.…

tier B · found via `awesome`, `fwd`.

#### BEST-Route: Adaptive LLM Routing with Test-Time Optimal Compute

Dujian Ding, Ankur Mallick, Shaokun Zhang, Chi Wang, Daniel Madrigal, Mirian del Carmen Hipolito Garcia et al.. *International Conference on Machine Learning*, 2025-06-27. Cited by 67. [arXiv:2506.22716](https://arxiv.org/abs/2506.22716)

> Large language models (LLMs) are powerful tools but are often expensive to deploy at scale. LLM query routing mitigates this by dynamically assigning queries to models of varying cost and quality to obtain a desired trade-off.…

**Stored:** `routing/best-route-adaptive-llm-routing-test.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Harnessing the Power of Multiple Minds: Lessons Learned from LLM Routing

KV Aditya Srivatsa, Kaushal Kumar Maurya, Ekaterina Kochmar. *First Workshop on Insights from Negative Results in NLP*, 2024-05-01. Cited by 52. [arXiv:2405.00467](https://arxiv.org/abs/2405.00467)

> With the rapid development of LLMs, it is natural to ask how to harness their capabilities efficiently. In this paper, we explore whether it is feasible to direct each input query to a single most suitable LLM. To this end, we propose LLM routing for challenging reasoning tasks.…

**Stored:** `routing/harnessing-power-multiple-minds-lessons-learned.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `openalex`, `s2`.

#### Eagle: Efficient Training-Free Router for Multi-LLM Inference

Zesen Zhao, Shuowei Jin, Z. Mao. *arXiv preprint*, 2024-09-23. Cited by 42. [arXiv:2409.15518](https://arxiv.org/abs/2409.15518)

> The proliferation of Large Language Models (LLMs) with varying capabilities and costs has created a need for efficient model selection in AI systems. LLM routers address this need by dynamically choosing the most suitable model for a given query based on task requirements and budget constraints.…

**Stored:** `routing/eagle-efficient-training-free-router-multi.tex`. tier A · found via `arxiv`, `awesome`, `fwd`.

#### Smoothie: Label Free Language Model Routing

Neel Guha, Mayee F. Chen, Trevor Chow, Ishan S. Khare, Christopher Ré. *Neural Information Processing Systems*, 2024-12-06. Cited by 42. [arXiv:2412.04692](https://arxiv.org/abs/2412.04692)

> Large language models (LLMs) are increasingly used in applications where LLM inputs may span many different tasks. Recent work has found that the choice of LLM is consequential, and different LLMs may be good for different input samples.…

tier B · found via `awesome`, `fwd`.

#### OmniRouter: Budget and Performance Controllable Multi-LLM Routing

K. Mei, Wujiang Xu, Shuhang Lin, Yongfeng Zhang. *SIGKDD Explorations*, 2025-02-27. Cited by 40. [arXiv:2502.20576](https://arxiv.org/abs/2502.20576)

> Large language models (LLMs) deliver superior performance but require substantial computational resources and operate with relatively low efficiency, while smaller models can efficiently handle simpler tasks with fewer resources.…

**Stored:** `routing/omnirouter-budget-performance-controllable-multi-llm.tex`. tier A · found via `arxiv`, `openalex`, `s2`.

#### IRT-Router: Effective and Interpretable Multi-LLM Routing via Item Response Theory

Wei Song, Zhenya Huang, Cheng Cheng, Weibo Gao, Bihan Xu, Guanhao Zhao, Fei Wang, Runze Wu. *Annual Meeting of the Association for Computational Linguistics*, 2025-06-01. Cited by 39. [arXiv:2506.01048](https://arxiv.org/abs/2506.01048)

> Large language models (LLMs) have demonstrated exceptional performance across a wide range of natural language tasks. However, selecting the optimal LLM to respond to a user query often necessitates a delicate balance between performance and cost.…

**Stored:** `routing/irt-router-effective-interpretable-multi-llm.tex`. tier A · found via `arxiv`, `fwd`, `openalex`, `s2`.

#### CITER: Collaborative Inference for Efficient Large Language Model Decoding with Token-Level Routing

Wenhao Zheng, Yixiao Chen, Weitong Zhang, Souvik Kundu, Yun Li, Zhengzhong Liu et al.. *arXiv preprint*, 2025-02-04. Cited by 38. [arXiv:2502.01976](https://arxiv.org/abs/2502.01976)

> Large language models have achieved remarkable success in various tasks but suffer from high computational costs during inference, limiting their deployment in resource-constrained applications.…

tier B · found via `awesome`, `fwd`.

#### Routoo: Learning to Route to Large Language Models Effectively

Alireza Mohammadshahi, Ali Shaikh, Majid Yazdani. *arXiv preprint*, 2024-01-25. Cited by 36. [arXiv:2401.13979](https://arxiv.org/abs/2401.13979)

> LLMs with superior response quality--particularly larger or closed-source models--often come with higher inference costs, making their deployment inefficient and costly. Meanwhile, developing foundational LLMs from scratch is becoming increasingly resource-intensive and impractical for many applications.…

tier B · found via `awesome`, `fwd`.

#### LLM Bandit: Cost-Efficient LLM Generation via Preference-Conditioned Dynamic Routing

Yang Li. *arXiv preprint*, 2025-02-04. Cited by 35. [arXiv:2502.02743](https://arxiv.org/abs/2502.02743)

> The rapid advancement in large language models (LLMs) has brought forth a diverse range of models with varying capabilities that excel in different tasks and domains.…

tier B · found via `awesome`, `s2`.

#### Determine-Then-Ensemble: Necessity of Top-k Union for Large Language Model Ensembling

Yuxuan Yao, Han Wu, Mingyang Liu, Sichun Luo, Xiongwei Han, Jie Liu, Zhijiang Guo, Linqi Song. *International Conference on Learning Representations*, 2024-10-03. Cited by 30. [arXiv:2410.03777](https://arxiv.org/abs/2410.03777)

> Large language models (LLMs) exhibit varying strengths and weaknesses across different tasks, prompting recent studies to explore the benefits of ensembling models to leverage their complementary advantages.…

**Stored:** `ensembling/determine-then-ensemble-necessity-top-k.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `s2`.

#### Skill-Based Mixture-of-Experts: Adaptive Routing for Heterogeneous Reasoning via Inferred Skills

J. Chen, Sukwon Yun, Elias Stengel-Eskin, Tianlong Chen, Mohit Bansal. *arXiv preprint*, 2025-03-07. Cited by 28. [arXiv:2503.05641](https://arxiv.org/abs/2503.05641)

> Combining existing pre-trained LLMs is a promising approach for diverse reasoning tasks. However, task-level expert selection is often too coarse-grained, since different instances may require different expertise.…

tier B · found via `awesome`.

#### Causal LLM Routing: End-to-End Regret Minimization from Observational Data

Asterios Tsiourvas, Wei Sun, Georgia Perakis. *Neural Information Processing Systems*, 2025-05-21. Cited by 26. [arXiv:2505.16037](https://arxiv.org/abs/2505.16037)

> LLM routing aims to select the most appropriate model for each query, balancing competing performance metrics such as accuracy and cost across a pool of language models. Prior approaches typically adopt a decoupled strategy, where the metrics are first predicted and the model is then selected based on these estimates.…

**Stored:** `routing/causal-llm-routing-end-end-regret.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Quality-of-Service Aware LLM Routing for Edge Computing With Multiple Experts

Jin Yang, Qiong Wu, Zhiying Feng, Zhi Zhou, Deke Guo, Xu Chen. *IEEE Transactions on Mobile Computing*, 2025-08-01. Cited by 25. [arXiv:2508.00234](https://arxiv.org/abs/2508.00234)

> Large Language Models (LLMs) have demonstrated remarkable capabilities, leading to a significant increase in user demand for LLM services. However, cloud-based LLM services often suffer from high latency, unstable responsiveness, and privacy concerns.…

**Stored:** `routing/quality-service-aware-llm-routing-edge.tex`. tier A · found via `arxiv`, `fwd`, `openalex`, `s2`.

#### Adaptive Model and Strategy Routing for Cost-Efficient LLM Services

Zhihong Pan, Kai Zhang, Yuze Zhao, Yupeng Han. *The Web Conference*, 2025-05-26. Cited by 24. [arXiv:2505.19435](https://arxiv.org/abs/2505.19435)

> In web-based AI services, providers typically host multiple large language models (LLMs) that exhibit diverse capabilities and incur different API costs.…

tier B · found via `awesome`, `s2`.

#### Large Language Model Synergy for Ensemble Learning in Medical Question Answering: Design and Evaluation Study

Han Yang, Mingchen Li, Huixue Zhou, Yongkang Xiao, Qian Fang, Shuang Zhou, Rui Zhang. *Journal of Medical Internet Research*, 2025-05-12. Cited by 24. [doi:10.2196/70080](https://doi.org/10.2196/70080)

> Background: Large language models (LLMs) have demonstrated remarkable capabilities in natural language processing tasks, including medical question-answering (QA). However, individual LLMs often exhibit varying performance across different medical QA datasets.…

tier A · found via `fwd`, `openalex`, `s2`.

#### Adaptive LLM Routing under Budget Constraints

Pranoy Panda, Raghav Magazine, Chaitanya Devaguptapu, S. Takemori, Vishal Sharma. *Conference on Empirical Methods in Natural Language Processing*, 2025-08-28. Cited by 23. [arXiv:2508.21141](https://arxiv.org/abs/2508.21141)

> Large Language Models (LLMs) have revolutionized natural language processing, but their varying capabilities and costs pose challenges in practical applications. LLM routing addresses this by dynamically selecting the most suitable LLM for each query/task.…

**Stored:** `routing/adaptive-llm-routing-under-budget-constraints.tex`. tier A · found via `arxiv`, `fwd`, `openalex`, `s2`.

#### ICL-Router: In-Context Learned Model Representations for LLM Routing

Chenxu Wang, Hao Li, Yiqun Zhang, Linyao Chen, Jianhao Chen, Ping Jian et al.. *AAAI Conference on Artificial Intelligence*, 2025-10-10. Cited by 22. [arXiv:2510.09719](https://arxiv.org/abs/2510.09719)

> Large language models (LLMs) often exhibit complementary strengths. Model routing harnesses these strengths by dynamically directing each query to the most suitable model, given a candidate model pool.…

**Stored:** `routing/icl-router-context-learned-model-representations.tex`. tier A · found via `arxiv`, `openalex`, `s2`.

#### MoA-VR: A Mixture-of-Agents System Toward All-in-One Video Restoration

Lu Liu, Chunlei Cai, Shaocheng Shen, Jianfeng Liang, Weimin Ouyang, Tianxiao Ye et al.. *IEEE Journal on Selected Topics in Signal Processing*, 2025-10-09. Cited by 19. [arXiv:2510.08508](https://arxiv.org/abs/2510.08508)

> Real-world videos often suffer from complex degradations, such as noise, compression artifacts, and low-light distortions, due to diverse acquisition and transmission conditions.…

**Stored:** `ensembling/moa-vr-mixture-agents-system-toward.tex`. tier A · found via `arxiv`, `openalex`, `s2`.

#### RouterArena: An Open Platform for Comprehensive Comparison of LLM Routers

Yi-Fan Lu, Rixin Liu, Jiayi Yuan, Xingqi Cui, Shenrun Zhang, Hongyi Liu, Jiarong Xing. *arXiv preprint*, 2025-09-30. Cited by 18. [arXiv:2510.00202](https://arxiv.org/abs/2510.00202)

> Today's LLM ecosystem comprises a wide spectrum of models that differ in size, capability, and cost. No single model is optimal for all scenarios; hence, LLM routers have become essential for selecting the most appropriate model under varying circumstances.…

**Stored:** `routing/routerarena-open-platform-comprehensive-comparison-llm.tex`. tier A · found via `awesome`, `fwd`, `openalex`.

#### PickLLM: Context-Aware RL-Assisted Large Language Model Routing

Dimitrios Sikeridis, Dennis Ramdass, P. Pareek. *arXiv preprint*, 2024-12-12. Cited by 17. [arXiv:2412.12170](https://arxiv.org/abs/2412.12170)

> Recently, the number of off-the-shelf Large Language Models (LLMs) has exploded with many open-source options. This creates a diverse landscape regarding both serving options (e.g., inference on local hardware vs remote LLM APIs) and model heterogeneous expertise.…

**Stored:** `routing/pickllm-context-aware-rl-assisted-large.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `s2`.

#### Efficient Dynamic Ensembling for Multiple LLM Experts

Jinwu Hu, Yufeng Wang, Shuhai Zhang, Kai Zhou, Guohao Chen, Yu Hu, Bin Xiao, Mingkui Tan. *International Joint Conference on Artificial Intelligence*, 2024-12-10. Cited by 17. [arXiv:2412.07448](https://arxiv.org/abs/2412.07448)

> LLMs have demonstrated impressive performance across various language tasks. However, the strengths of LLMs can vary due to different architectures, model sizes, areas of training data, etc.…

**Stored:** `ensembling/efficient-dynamic-ensembling-multiple-llm-experts.tex`. tier A · found via `arxiv`, `awesome`, `openalex`, `s2`.

#### Rethinking Predictive Modeling for LLM Routing: When Simple kNN Beats Complex Learned Routers

Yang Li. *arXiv preprint*, 2025-05-19. Cited by 16. [arXiv:2505.12601](https://arxiv.org/abs/2505.12601)

> As large language models (LLMs) grow in scale and specialization, routing--selecting the best model for a given input--has become essential for efficient and effective deployment.…

**Stored:** `routing/rethinking-predictive-modeling-llm-routing-when.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `openalex`, `s2`, `web`.

#### Efficient Training-Free Online Routing for High-Volume Multi-LLM Serving

Fangzhou Wu, Sandeep Silwal. *Neural Information Processing Systems*, 2025-09-02. Cited by 14. [arXiv:2509.02718](https://arxiv.org/abs/2509.02718)

> Increasing demand for Large Language Models (LLMs) services imposes substantial deployment and computation costs on providers. LLM routing offers a cost-efficient solution by directing queries to the optimal LLM based on model and query features.…

**Stored:** `routing/efficient-training-free-online-routing-high.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### TagRouter: Learning Route to LLMs through Tags for Open-Domain Text Generation Tasks

Zhou Chen, Zhiqiang Wei, Yuqi Bai, Xuehan Xiong, Jianmin Wu. *Annual Meeting of the Association for Computational Linguistics*, 2025-06-14. Cited by 13. [arXiv:2506.12473](https://arxiv.org/abs/2506.12473)

> Model routing allocates queries to the suitable model, improving system performance while reducing costs. However, existing routing methods face practical limitations that hinder scalability in large-scale applications and struggle to keep up with the rapid growth of the large language model (LLM) ecosystem.…

**Stored:** `routing/tagrouter-learning-route-llms-tags.md + .txt`. tier A · found via `awesome`, `fwd`, `openalex`, `s2`.

#### R2-Router: A New Paradigm for LLM Routing with Reasoning

Jiaqi Xue, Qian Lou, Jiarong Xing, Heng Huang. *arXiv preprint*, 2026-02-02. Cited by 13. [arXiv:2602.02823](https://arxiv.org/abs/2602.02823)

> As LLMs proliferate with diverse capabilities and costs, LLM routing has emerged by learning to predict each LLM's quality and cost for a given query, then selecting the one with high quality and low cost.…

**Stored:** `routing/r2-router-new-paradigm-llm-routing.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### An Expert is Worth One Token: Synergizing Multiple Expert LLMs as Generalist via Expert Token Routing

Ziwei Chai, Guoyin Wang, Jing Su, Tianjie Zhang, Xuanwen Huang, Xuwu Wang et al.. *Annual Meeting of the Association for Computational Linguistics*, 2024-03-25. Cited by 13. [arXiv:2403.16854](https://arxiv.org/abs/2403.16854)

> We present Expert-Token-Routing, a unified generalist framework that facilitates seamless integration of multiple expert LLMs. Our framework represents expert LLMs as special expert tokens within the vocabulary of a meta LLM. The meta LLM can route to an expert LLM like generating new tokens.…

**Stored:** `routing/expert-worth-one-token-synergizing-multiple.tex`. tier A · found via `arxiv`, `awesome`, `fwd`.

#### How Robust Are Router-LLMs? Analysis of the Fragility of LLM Routing Capabilities

Aly M. Kassem, Bernhard Scholkopf, Zhijing Jin. *Conference of the European Chapter of the Association for Computational Linguistics*, 2025-03-20. Cited by 12. [arXiv:2504.07113](https://arxiv.org/abs/2504.07113)

> Large language model (LLM) routing has emerged as a crucial strategy for balancing computational costs with performance by dynamically assigning queries to the most appropriate model based on query complexity.…

**Stored:** `routing/robust-router-llms-analysis-fragility-llm.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### RadialRouter: Structured Representation for Efficient and Robust Large Language Models Routing

Ruihan Jin, Pengpeng Shao, Zhengqi Wen, Jinyang Wu, Mingkuan Feng, Shuai Zhang, Jianhua Tao. *Conference on Empirical Methods in Natural Language Processing*, 2025-06-04. Cited by 12. [arXiv:2506.03880](https://arxiv.org/abs/2506.03880)

> The rapid advancements in large language models (LLMs) have led to the emergence of routing techniques, which aim to efficiently select the optimal LLM from diverse candidates to tackle specific tasks, optimizing performance while reducing costs.…

**Stored:** `routing/radialrouter-structured-representation-efficient-robust-large.tex`. tier A · found via `arxiv`, `awesome`, `fwd`.

#### FusionFactory: Fusing LLM Capabilities with Multi-LLM Log Data

Tao Feng, Haozhen Zhang, Zijie Lei, Pengrui Han, M. Patwary, M. Shoeybi, Bryan Catanzaro, Jiaxuan You. *Trans. Mach. Learn. Res.*, 2025-07-14. Cited by 11. [arXiv:2507.10540](https://arxiv.org/abs/2507.10540)

> The rapid advancement of large language models (LLMs) has created a diverse landscape of models, each excelling at different tasks. This diversity drives researchers to employ multiple LLMs in practice, leaving behind valuable multi-LLM log data.…

tier B · found via `awesome`, `fwd`.

#### Query Routing for Homogeneous Tools: An Instantiation in the RAG Scenario

Feiteng Mu, Yong Jiang, Liwen Zhang, Chu Liu, Wenjie Li, Pengjun Xie, Fei Huang. *Conference on Empirical Methods in Natural Language Processing*, 2024-06-18. Cited by 11. [arXiv:2406.12429](https://arxiv.org/abs/2406.12429)

> Current research on tool learning primarily focuses on selecting the most effective tool from a wide array of options, often overlooking cost-effectiveness, a crucial factor in human problem-solving.…

tier B · found via `awesome`.

#### Consensus Entropy: Harnessing Multi-VLM Agreement for Self-Verifying and Self-Improving OCR

Yulong Zhang, Tianyi Liang, Xinyu Huang, Erfei Cui, Xu Guo, Pei Chu et al.. *arXiv preprint*, 2025-04-15. Cited by 11. [arXiv:2504.11101](https://arxiv.org/abs/2504.11101)

> Optical Character Recognition (OCR) is fundamental to Vision-Language Models (VLMs) and high-quality data generation for LLM training. Yet, despite progress in average OCR accuracy, state-of-the-art VLMs still struggle with detecting sample-level errors and lack effective unsupervised quality control.…

tier B · found via `awesome`.

#### Towards Optimizing SQL Generation via LLM Routing

Mohammadhossein Malekpour, Nour Shaheen, F. Khomh, A. Mhedhbi. *arXiv preprint*, 2024-11-06. Cited by 10. [arXiv:2411.04319](https://arxiv.org/abs/2411.04319)

> Text-to-SQL enables users to interact with databases through natural language, simplifying access to structured data. Although highly capable large language models (LLMs) achieve strong accuracy for complex queries, they incur unnecessary latency and dollar cost for simpler ones.…

tier A · found via `arxiv`, `fwd`, `openalex`, `s2`.

#### INFERENCEDYNAMICS: Efficient Routing Across LLMs through Structured Capability and Knowledge Profiling

Haochen Shi, Tianshi ZHENG, Weiqi Wang, Baixuan Xu, Chunyang Li, Chunkit Chan et al.. *arXiv preprint*, 2025-05-22. Cited by 10. [arXiv:2505.16303](https://arxiv.org/abs/2505.16303)

> Large Language Model (LLM) routing is a pivotal technique for navigating a diverse landscape of LLMs, aiming to select the best-performing LLMs tailored to the domains of user queries, while managing computational resources.…

tier B · found via `awesome`, `fwd`.

#### Mixture of Thoughts: Learning to Aggregate What Experts Think, Not Just What They Say

Jacob Fein-Ashley, Dhruv Parikh, Rajgopal Kannan, Viktor K. Prasanna. *arXiv preprint*, 2025-09-25. Cited by 10. [arXiv:2509.21164](https://arxiv.org/abs/2509.21164)

> Open-source Large Language Models (LLMs) increasingly specialize by domain (e.g., math, code, general reasoning), motivating systems that leverage complementary strengths across models.…

tier B · found via `awesome`.

#### Arch-Router: Aligning LLM Routing with Human Preferences

Co Tran, Salman Paracha, Adil Hafeez, Shuguang Chen. *arXiv preprint*, 2025-06-19. Cited by 9. [arXiv:2506.16655](https://arxiv.org/abs/2506.16655)

> With the rapid proliferation of large language models (LLMs) -- each optimized for different strengths, style, or latency/cost profile -- routing has become an essential technique to operationalize the use of different models.…

**Stored:** `routing/arch-router-aligning-llm-routing-human.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Budgeted Multi-Agent Routing: Adaptive Role Assignment and Communication Compression for Efficient LLM-Agent Collaboration

Linghao Yang, Yilun Wu, Rao Xu, Kaili Zhang, Xikai Yang, Ke Wu. *arXiv preprint*, 2025-12-26. Cited by 9. [doi:10.1109/eccst68196.2025.11441200](https://doi.org/10.1109/eccst68196.2025.11441200)

> Multi-agent collaboration using large language mod els (LLMs) has shown promise in complex reasoning tasks, yet cu rrent approaches suffer from high computational costs, redundan t communication, and unstable performance gains.…

tier A · found via `fwd`, `openalex`, `s2`.

#### Token-Level LLM Collaboration via FusionRoute

Nuoya Xiong, Yu-Hang Zhou, Hanqing Zeng, Zhaorun Chen, Furong Huang, Shuchao Bi, Lizhu Zhang, Zhuokai Zhao. *arXiv preprint*, 2026-01-08. Cited by 8. [arXiv:2601.05106](https://arxiv.org/abs/2601.05106)

> Large language models (LLMs) exhibit strengths across diverse domains. However, achieving strong performance across these domains with a single general-purpose model typically requires scaling to sizes that are prohibitively expensive to train and deploy.…

**Stored:** `ensembling/token-level-llm-collaboration-fusionroute.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `s2`.

#### MESS+: Dynamically Learned Inference-Time LLM Routing in Model Zoos with Service Level Guarantees

Herbert Woisetschläger, Ryan Zhang, Shiqiang Wang, Hans-Arno Jacobsen. *Neural Information Processing Systems*, 2025-05-26. Cited by 8. [arXiv:2505.19947](https://arxiv.org/abs/2505.19947)

> Open-weight large language model (LLM) zoos provide access to numerous high-quality models, but selecting the appropriate model for specific tasks remains challenging and requires technical expertise.…

**Stored:** `routing/mess-dynamically-learned-inference-time-llm.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### LLM Routing with Dueling Feedback

Chao-Kai Chiang, Takashi Ishida, Masashi Sugiyama. *arXiv preprint*, 2025-10-01. Cited by 6. [arXiv:2510.00841](https://arxiv.org/abs/2510.00841)

> We study LLM routing, the problem of selecting the best model for each query while balancing user satisfaction, model expertise, and inference cost.…

**Stored:** `routing/llm-routing-dueling-feedback.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Agent-as-a-Router: Agentic Model Routing for Coding Tasks

P. Zhou, Zhiwei Tang, Yixin Ma, Jiasheng Tang, Yizeng Han, Zhenglin Wan et al.. *arXiv preprint*, 2026-06-22. Cited by 6. [arXiv:2606.22902](https://arxiv.org/abs/2606.22902)

> Real-world users typically have access to multiple Large Language Models (LLMs) from different providers, and these LLMs often excel at distinct domains, yet none dominate all. Consequently, routing each task to the most suitable model becomes critical for both performance and cost.…

tier B · found via `awesome`, `fwd`.

#### DiSRouter: Distributed Self-Routing for LLM Selections

Hang Zheng, Hongshen Xu, Yong Lin, Shuai Fan, Lu Chen, Kai Yu. *arXiv preprint*, 2025-10-22. Cited by 5. [arXiv:2510.19208](https://arxiv.org/abs/2510.19208)

> The proliferation of Large Language Models (LLMs) has created a diverse ecosystem of models with highly varying performance and costs, necessitating effective query routing to balance performance and expense.…

**Stored:** `routing/disrouter-distributed-self-routing-llm-selections.tex`. tier A · found via `awesome`, `fwd`, `s2`.

#### Efficient Out-of-Scope Detection in Dialogue Systems via Uncertainty-Driven LLM Routing

Álvaro Zaera, Diana Nicoleta Popa, Ivan Sekulic, Paolo Rosso. *Annual Meeting of the Association for Computational Linguistics*, 2025-07-02. Cited by 4. [arXiv:2507.01541](https://arxiv.org/abs/2507.01541)

> Out-of-scope (OOS) intent detection is a critical challenge in task-oriented dialogue systems (TODS), as it ensures robustness to unseen and ambiguous queries.…

**Stored:** `routing/efficient-out-scope-detection-dialogue-systems.tex`. tier A · found via `arxiv`, `openalex`, `s2`.

#### HAPS: Hierarchical LLM Routing with Joint Architecture and Parameter Search

Zihang Tian, Rui Li, Jingsen Zhang, Xiaohe Bo, Wei Huo, Xu Chen. *arXiv preprint*, 2026-01-09. Cited by 4. [arXiv:2601.05903](https://arxiv.org/abs/2601.05903)

> Large language model (LLM) routing aims to exploit the specialized strengths of different LLMs for diverse tasks. However, existing approaches typically focus on selecting LLM architectures while overlooking parameter settings, which are critical for task performance.…

**Stored:** `routing/haps-hierarchical-llm-routing-joint-architecture.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### One Head, Many Models: Cross-Attention Routing for Cost-Aware LLM Selection

Roshini Pulishetty, Mani Kishan Ghantasala, Keerthy Kaushik Dasoju, Niti Mangwani, Vishal Garimella, Aditya Mate et al.. *arXiv preprint*, 2025-09-11. Cited by 4. [arXiv:2509.09782](https://arxiv.org/abs/2509.09782)

> The proliferation of large language models (LLMs) with varying computational costs and performance profiles presents a critical challenge for scalable, cost-effective deployment in real-world applications.…

**Stored:** `routing/one-head-many-models-cross-attention.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### LLMRank: Understanding LLM Strengths for Model Routing

Shubham Agrawal, Prasang Gupta. *Journal of Smart Computing and Quantum Technologies*, 2025-09-23. Cited by 4. [arXiv:2510.01234](https://arxiv.org/abs/2510.01234)

> The rapid growth of large language models (LLMs) with diverse capabilities, latency and computational costs presents a critical deployment challenge: selecting the most suitable model for each prompt to optimize the trade-off between performance and efficiency.…

**Stored:** `routing/llmrank-understanding-llm-strengths-model-routing.tex`. tier A · found via `awesome`, `fwd`, `s2`.

#### DFPE: A Diverse Fingerprint Ensemble for Enhancing LLM Performance

Seffi Cohen, Niv Goldshlager, Nurit Cohen-Inger, Bracha Shapira, L. Rokach. *Conference of the European Chapter of the Association for Computational Linguistics*, 2025-01-29. Cited by 4. [arXiv:2501.17479](https://arxiv.org/abs/2501.17479)

> Large Language Models (LLMs) have shown remarkable capabilities across various natural language processing tasks but often struggle to excel uniformly in diverse or complex domains.…

tier B · found via `awesome`, `fwd`.

#### The Law of Multi-Model Collaboration: Scaling Limits of Model Ensembling for Large Language Models

Dakuan Lu, Jiaqi Zhang, Cheng Yuan, Jiawei Shao, Chi Zhang, Xuelong Li. *arXiv preprint*, 2025-12-29. Cited by 3. [arXiv:2512.23340](https://arxiv.org/abs/2512.23340)

> Recent advances in large language models (LLMs) have been largely driven by scaling laws for individual models, which predict performance improvements as model parameters and data volume increase. However, the capabilities of any single LLM are inherently bounded.…

**Stored:** `ensembling/law-multi-model-collaboration-scaling-limits.tex`. tier A · found via `arxiv`, `awesome`, `s2`.

#### PersonalizedRouter: Personalized LLM Routing via Graph-based User Preference Modeling

Zhongjie Dai, Tao Feng, Jiaxuan You. *Trans. Mach. Learn. Res.*, 2025-11-21. Cited by 3. [arXiv:2511.16883](https://arxiv.org/abs/2511.16883)

> The growing number of Large Language Models (LLMs) with diverse capabilities and response styles provides users with a wider range of choices, which presents challenges in selecting appropriate LLMs, as user preferences vary in terms of performance, cost, and response style.…

tier A · found via `arxiv`, `fwd`, `s2`.

#### Breaking Model Lock-in: Cost-Efficient Zero-Shot LLM Routing via a Universal Latent Space

Chen Yan, Wuyang Zhang, Zhiyuan Ning, Fan Xu, Ziyang Tao, Lu Zhang, Bing Yin, Yanyong Zhang. *AAAI Conference on Artificial Intelligence*, 2026-01-09. Cited by 3. [arXiv:2601.06220](https://arxiv.org/abs/2601.06220)

> The rapid proliferation of Large Language Models (LLMs) has led to a fragmented and inefficient ecosystem, a state of ``model lock-in'' where seamlessly integrating novel models remains a significant bottleneck. Current routing frameworks require exhaustive, costly retraining, hindering scalability and adaptability.…

**Stored:** `routing/breaking-model-lock-cost-efficient-zero.tex`. tier A · found via `arxiv`, `openalex`, `s2`.

#### Trust by Design: Skill Profiles for Transparent, Cost-Aware LLM Routing

Mika Okamoto, Ansel Kaplan Erol, Glenn Scott Matlin. *arXiv preprint*, 2026-02-02. Cited by 3. [arXiv:2602.02386](https://arxiv.org/abs/2602.02386)

> How should Large Language Model (LLM) practitioners select the right model for a task without wasting money? We introduce BELLA (Budget-Efficient LLM Selection via Automated skill-profiling), a framework that recommends optimal LLM selection for tasks through interpretable skill-based model selection.…

**Stored:** `routing/trust-by-design-skill-profiles-transparent.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Efficient and Interpretable Multi-Agent LLM Routing via Ant Colony Optimization

Xudong Wang, Chaoning Zhang, Jiaquan Zhang, Chenghao Li, Qigan Sun, Sung-Ho Bae et al.. *arXiv preprint*, 2026-03-13. Cited by 3. [arXiv:2603.12933](https://arxiv.org/abs/2603.12933)

> Large Language Model (LLM)-driven Multi-Agent Systems (MAS) have demonstrated strong capability in complex reasoning and tool use, and heterogeneous agent pools further broaden the quality--cost trade-off space.…

**Stored:** `routing/efficient-interpretable-multi-agent-llm-routing.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Cargo: a Framework for Confidence-Aware Routing of Large Language Models

Amine Barrak, Yosr Fourati, Michael Olchawa, Emna Ksontini, Khalil Zoghlami. *Conference of the Centre for Advanced Studies on Collaborative Research*, 2025-09-18. Cited by 3. [arXiv:2509.14899](https://arxiv.org/abs/2509.14899)

> As large language models (LLMs) proliferate in scale, specialization, and latency profiles, the challenge of routing user prompts to the most appropriate model has become increasingly critical for balancing performance and cost.…

tier B · found via `awesome`, `fwd`.

#### Unsolvability Ceiling in Multi-LLM Routing: An Empirical Study of Evaluation Artifacts

Saloni Garg, Amit Sagtani. *arXiv preprint*, 2026-05-08. Cited by 2. [arXiv:2605.07395](https://arxiv.org/abs/2605.07395)

> Efficient routing across multiple LLMs enables cost-quality tradeoffs by directing queries to the cheapest capable model. Prior work attributes routing headroom to an"unsolvability ceiling", queries no model in the pool can solve.…

**Stored:** `routing/unsolvability-ceiling-multi-llm-routing-empirical.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### From Myopic Selection to Long-Horizon Awareness: Sequential LLM Routing for Multi-Turn Dialogue

Jiarui Zhang, Xiangyu Liu, Yong-Hao Hu, Chaoyue Niu, H. Zeng, Shaojie Tang, Fan Wu, Guihai Chen. *arXiv preprint*, 2026-04-14. Cited by 2. [arXiv:2604.12385](https://arxiv.org/abs/2604.12385)

> Multi-turn dialogue is the predominant form of interaction with large language models (LLMs). While LLM routing is effective in single-turn settings, existing methods fail to maximize cumulative performance in multi-turn dialogue due to interaction dynamics and delayed rewards.…

**Stored:** `routing/from-myopic-selection-long-horizon-awareness.tex`. tier A · found via `arxiv`, `awesome`, `s2`.

#### RouteMoA: Dynamic Routing without Pre-Inference Boosts Efficient Mixture-of-Agents

Jize Wang, Han Wu, Zhiyuan You, Yiming Song, Yijun Wang, Zifei Shan et al.. *Annual Meeting of the Association for Computational Linguistics*, 2026-01-26. Cited by 2. [arXiv:2601.18130](https://arxiv.org/abs/2601.18130)

> Mixture-of-Agents (MoA) improves LLM performance through layered collaboration, but its dense topology raises costs and latency. Existing methods employ LLM judges to filter responses, yet still require all models to perform inference before judging, failing to cut costs effectively.…

**Stored:** `routing/routemoa-dynamic-routing-without-pre-inference.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Beyond Monoliths: Expert Orchestration for More Capable, Democratic, and Safe Language Models

Philip Quirke, Narmeen Oozeer, Chaithanya Bandi, Amir Abdullah, J. Hoelscher-Obermaier, Jeff M. Phillips et al.. *arXiv preprint*, 2025-05-28. Cited by 2. [arXiv:2506.00051](https://arxiv.org/abs/2506.00051)

> This position paper argues that the prevailing trajectory toward ever larger, more expensive generalist foundation models controlled by a handful of companies limits innovation and constrains progress.…

tier B · found via `awesome`.

#### ReLope: KL-Regularized LoRA Probes for Multimodal LLM Routing

Yaopei Zeng, Congchao Wang, Blake Jianhang Chen, Lu Lin. *arXiv preprint*, 2026-03-25. Cited by 1. [arXiv:2603.24787](https://arxiv.org/abs/2603.24787)

> Routing has emerged as a promising strategy for balancing performance and cost in large language model (LLM) systems that combine lightweight models with powerful but expensive large models.…

**Stored:** `routing/relope-kl-regularized-lora-probes-multimodal.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `s2`.

#### WebRouter: Query-specific Router via Variational Information Bottleneck for Cost-sensitive Web Agent

Tao Li, Jinlong Hu, Yang Wang, Junfeng Liu, Xuejun Liu. *IEEE International Conference on Acoustics, Speech, and Signal Processing*, 2025-10-13. Cited by 1. [arXiv:2510.11221](https://arxiv.org/abs/2510.11221)

> LLM-brained web agents offer powerful capabilities for web automation but face a critical cost-performance trade-off. The challenge is amplified by web agents'inherently complex prompts that include goals, action histories, and environmental states, leading to degraded LLM ensemble performance.…

**Stored:** `routing/webrouter-query-specific-router-variational-information.tex`. tier A · found via `arxiv`, `awesome`, `fwd`.

#### SkewRoute: Training-Free LLM Routing for Knowledge Graph Retrieval-Augmented Generation via Score Skewness of Retrieved Context

Hairu Wang, Yuan Feng, Yukun Cao, Xike Xie, Kevin S. Zhou. *Conference on Empirical Methods in Natural Language Processing*, 2025-05-28. Cited by 1. [arXiv:2505.23841](https://arxiv.org/abs/2505.23841)

> Large language models excel at many tasks but often incur high inference costs during deployment. To mitigate hallucination, many systems use a knowledge graph to enhance retrieval-augmented generation (KG-RAG). However, the large amount of retrieved knowledge contexts increase these inference costs further.…

**Stored:** `routing/skewroute-training-free-llm-routing-knowledge.tex`. tier A · found via `arxiv`, `openalex`, `s2`.

#### From Sampled Outcomes to Capability Distributions: Rethinking Supervision for LLM Routing

Guannan Lai, Haoran Hu, Long Chen, Zhenguo Li, Han-Jia Ye. *arXiv preprint*, 2026-06-05. Cited by 1. [arXiv:2606.06924](https://arxiv.org/abs/2606.06924)

> Existing LLM routing methods often construct supervision from a single sampled response for each query--model pair.…

**Stored:** `routing/from-sampled-outcomes-capability-distributions-rethinking.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### MTRouter: Cost-Aware Multi-Turn LLM Routing with History-Model Joint Embeddings

Yiqun Zhang, Hao Li, Zihan Wang, Shi Feng, Xiaocui Yang, Daling Wang et al.. *Annual Meeting of the Association for Computational Linguistics*, 2026-04-26. Cited by 1. [arXiv:2604.23530](https://arxiv.org/abs/2604.23530)

> Multi-turn, long-horizon tasks are increasingly common for large language models (LLMs), but solving them typically requires many sequential model invocations, accumulating substantial inference costs.…

**Stored:** `routing/mtrouter-cost-aware-multi-turn-llm.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### RouteGoT: Node-Adaptive Routing for Cost-Efficient Graph of Thoughts Reasoning

Yuhang Liu, Ruijie Wang, Yunlong Chu, Bing Hao, Yumeng Lin, Shengzhong Liu, Minglai Shao. *Proceedings of the 32nd ACM SIGKDD Conference on Knowledge Discovery and Data Mining V.2*, 2026-03-06. Cited by 1. [arXiv:2603.05818](https://arxiv.org/abs/2603.05818)

> Large Language Models (LLMs) excel at multi-step reasoning, yet increasing the structural complexity of inference does not consistently improve system-level returns.…

tier B · found via `awesome`.

#### Conformal LLM Routing with Distribution-Free Safety Guarantees

Iqtedar Uddin, André Bauer. *arXiv preprint*, 2026-01-01. Cited by 1. [doi:10.18653/v1/2026.acl-srw.70](https://doi.org/10.18653/v1/2026.acl-srw.70)

> LLM routing directs queries to a cheaper model when it suffices and to an expensive model otherwise, reducing inference cost.Existing input-based routers optimize costperformance trade-offs but provide no formal bound on how often the cheaper model fails among routed queries.We adapt a proactive conformal gate framework to LLM routing.A logistic regression gate trained on text embeddings predicts per-query safety, and Clopper-Pearson conformal calibration selects a routing threshold that guarantees the violation rate among routed queries stays below α (the violation tolerance) with probability at least 1δ (the confidence level).On two benchmarks covering math reasoning (GSM8K) and multidomain knowledge (MMLU), routing between Mixtral-8x7B and GPT-4 (a 24.5× cost difference), our method maintains the target α within the δ tolerance across a sweep from 0.05 to 0.50, while a validation-tuned baseline crosses the violation boundary on GSM8K.A feasibility analysis across all 10 Router-Bench models reveals that routability is jointly model-and task-dependent.To our knowledge, this is the first input-based LLM router with distribution-free safety guarantees.

tier A · found via `fwd`, `openalex`, `s2`.

#### Rethinking LLM Ensembling from the Perspective of Mixture Models

Jiale Fu, Yuchu Jiang, Peijun Wu, Chonghan Liu, J. Zhou, Xu Yang. *arXiv preprint*, 2026-05-01. Cited by 0. [arXiv:2605.00419](https://arxiv.org/abs/2605.00419)

> Model ensembling is a well-established technique for improving the performance of machine learning models. Conventionally, this involves averaging the output distributions of multiple models and selecting the most probable label.…

**Stored:** `ensembling/rethinking-llm-ensembling-from-perspective-mixture.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `s2`.

#### RouterWise: Joint Resource Allocation and Routing for Latency-Aware Multi-Model LLM Serving

Hossein Hosseini Kasnavieh, Gholamreza Haffari, Christopher Leckie, A. N. Toosi. *arXiv preprint*, 2026-04-13. Cited by 0. [arXiv:2604.10907](https://arxiv.org/abs/2604.10907)

> Multi-model LLM routing has emerged as an effective approach for reducing serving cost and latency while maintaining output quality by assigning each prompt to an appropriate model. However, prior routing methods typically assume that each model has a fixed latency.…

**Stored:** `routing/routerwise-joint-resource-allocation-routing-latency.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### LLM Routing as Reasoning: A MaxSAT View

S. Nguyen, Xinyu Liu, Ransalu Senanayake. *arXiv preprint*, 2026-03-13. Cited by 0. [arXiv:2603.13612](https://arxiv.org/abs/2603.13612)

> Routing a query through an appropriate LLM is challenging, particularly when user preferences are expressed in natural language and model attributes are only partially observable.…

**Stored:** `routing/llm-routing-as-reasoning-maxsat-view.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### RoBoN: Routed Online Best-of-n for Test-Time Scaling with Multiple LLMs

Jonathan Geuter, Gregor Kornhardt. *arXiv preprint*, 2025-12-05. Cited by 0. [arXiv:2512.05542](https://arxiv.org/abs/2512.05542)

> Best-of-$n$ is a widely used test-time scaling approach for LLM inference. Yet despite evidence that LLMs exhibit complementary strengths across tasks, traditionally best-of-$n$ relies on a single model to generate responses.…

tier B · found via `awesome`.

#### SCOPE: Cost-Efficient Model Selection for Compound AI Systems under Quality Constraints

Yiqian Huang, Shiqi Zhang, Tianyuan Jin, Xiaokui Xiao. *Proceedings of the 32nd ACM SIGKDD Conference on Knowledge Discovery and Data Mining V.2*, 2026-05-30. Cited by 0. [arXiv:2606.00774](https://arxiv.org/abs/2606.00774)

> A compound AI system consists of multiple LLM modules, together handling complex and multi-step tasks that exceed the capabilities of a single model. Existing systems often use a single expensive LLM across all modules to improve the result quality of the whole system.…

tier B · found via `awesome`.

#### DLLG: Dynamic Logit-Level Gating of LLM Experts

Bingnan Li, Zhaoyang Zhang, Xiaoze Liu, Yantao Shen, Shuli Jiang, Shuo Yang et al.. *arXiv preprint*, 2026-06-03. Cited by 0. [arXiv:2606.04378](https://arxiv.org/abs/2606.04378)

> Leveraging multiple specialized LLMs can combine complementary strengths, but existing approaches trade adaptability for stability: routing commits prematurely, heuristic ensembling depends on fragile proxies, and parameter merging introduces interference.…

tier B · found via `awesome`.

### Ensembling and output fusion

#### LLM-Blender: Ensembling Large Language Models with Pairwise Ranking and Generative Fusion

Dongfu Jiang, Xiang Ren, Bill Yuchen Lin. *Annual Meeting of the Association for Computational Linguistics*, 2023-06-05. Cited by 696. [arXiv:2306.02561](https://arxiv.org/abs/2306.02561)

> We present LLM-Blender, an ensembling framework designed to attain consistently superior performance by leveraging the diverse strengths of multiple open-source large language models (LLMs).…

**Stored:** `llm-blender/llm-blender.tex`. tier A · found via `awesome`, `bwd`, `openalex`, `s2`, `web`.

#### Mixture-of-Agents Enhances Large Language Model Capabilities

Junlin Wang, Jue Wang, Ben Athiwaratkun, Ce Zhang, James Zou. *International Conference on Learning Representations*, 2024-06-07. Cited by 508. [arXiv:2406.04692](https://arxiv.org/abs/2406.04692)

> Recent advances in large language models (LLMs) demonstrate substantial capabilities in natural language understanding and generation tasks. With the growing number of LLMs, how to harness the collective expertise of multiple LLMs is an exciting open direction.…

**Stored:** `ensembling/mixture-of-agents.tex`. tier A · found via `arxiv`, `fwd`, `openalex`, `s2`.

- **CacheBlend: Fast Large Language Model Serving for RAG with Cached Knowledge Fusion** — full entry in part 2, under *Context, memory and serving*. Stored: `context-and-serving/cacheblend-fast-large-language-model-serving.tex`.

#### More Agents Is All You Need

Junyou Li, Qin Zhang, Yangbin Yu, Qiang Fu, Deheng Ye. *Trans. Mach. Learn. Res.*, 2024-02-03. Cited by 201. [arXiv:2402.05120](https://arxiv.org/abs/2402.05120)

> We find that, simply via a sampling-and-voting method, the performance of large language models (LLMs) scales with the number of agents instantiated.…

**Stored:** `ensembling/more-agents-all-you-need.tex`. tier B · found via `awesome`.

#### A multimodal approach to cross-lingual sentiment analysis with ensemble of transformer and LLM

Md Saef Ullah Miah, Md. Mohsin Kabir, Talha Bin Sarwar, Mejdl Safran, Sultan Alfarhood, M. F. Mridha. *Scientific Reports*, 2024-04-26. Cited by 199. [doi:10.1038/s41598-024-60210-7](https://doi.org/10.1038/s41598-024-60210-7)

> Sentiment analysis is an essential task in natural language processing that involves identifying a text's polarity, whether it expresses positive, negative, or neutral sentiments.…

tier B · found via `openalex`, `s2`.

#### Knowledge Fusion of Large Language Models

Fanqi Wan, Xinting Huang, Deng Cai, Xiaojun Quan, Wei Bi, Shuming Shi. *International Conference on Learning Representations*, 2024-01-19. Cited by 135. [arXiv:2401.10491](https://arxiv.org/abs/2401.10491)

> While training large language models (LLMs) from scratch can generate models with distinct functionalities and strengths, it comes at significant costs and may result in redundant capabilities. Alternatively, a cost-effective and compelling approach is to merge existing pre-trained LLMs into a more potent model.…

**Stored:** `ensembling/knowledge-fusion-large-language-models.tex`. tier A · cited by STORM `S` · found via `arxiv`, `bwd`, `fwd`, `openalex`, `s2`.

#### Ensemble Learning for Heterogeneous Large Language Models with Deep Parallel Collaboration

Yi-Chong Huang, Xiaocheng Feng, Baohang Li, Yang Xiang, Hui Wang, Bing Qin, Ting Liu. *Neural Information Processing Systems*, 2024-04-19. Cited by 91. [arXiv:2404.12715](https://arxiv.org/abs/2404.12715)

> Large language models (LLMs) exhibit complementary strengths in various tasks, motivating the research of LLM ensembling.…

**Stored:** `ensembling/ensemble-learning-heterogeneous-large-language-models.tex`. tier A · cited by STORM `S` · found via `arxiv`, `awesome`, `bwd`, `fwd`, `s2`.

#### LLM-Ensemble: Optimal Large Language Model Ensemble Method for E-commerce Product Attribute Value Extraction

Chenhao Fang, Xiaohan Li, Zezhong Fan, Jianpeng Xu, Kaushiki Nag, Evren Korpeoglu, Sushant Kumar, Kannan Achan. *Annual International ACM SIGIR Conference on Research and Development in Information Retrieval*, 2024-02-29. Cited by 82. [arXiv:2403.00863](https://arxiv.org/abs/2403.00863)

> Product attribute value extraction is a pivotal component in Natural Language Processing (NLP) and the contemporary e-commerce industry. The provision of precise product attribute values is fundamental in ensuring high-quality recommendations and enhancing customer satisfaction.…

tier A · found via `arxiv`, `awesome`, `fwd`, `openalex`, `s2`.

#### Pack of LLMs: Model Fusion at Test-Time via Perplexity Optimization

Costas Mavromatis, Petros Karypis, George Karypis. *arXiv preprint*, 2024-04-17. Cited by 65. [arXiv:2404.11531](https://arxiv.org/abs/2404.11531)

> Fusing knowledge from multiple Large Language Models (LLMs) can combine their diverse strengths to achieve improved performance on a given task.…

tier B · found via `awesome`, `bwd`.

#### Bridging the Gap between Different Vocabularies for LLM Ensemble

Yangyifan Xu, Jinliang Lu, Jiajun Zhang. *North American Chapter of the Association for Computational Linguistics*, 2024-04-15. Cited by 57. [arXiv:2404.09492](https://arxiv.org/abs/2404.09492)

> Ensembling different large language models (LLMs) to unleash their complementary potential and harness their individual strengths is highly valuable. Nevertheless, vocabulary discrepancies among various LLMs have constrained previous studies to either selecting or blending completely generated outputs.…

**Stored:** `ensembling/bridging-gap-between-different-vocabularies-llm.tex`. tier A · found via `arxiv`, `awesome`, `bwd`, `openalex`, `s2`.

#### LLM-TOPLA: Efficient LLM Ensemble by Maximising Diversity

S. Tekin, Fatih Ilhan, Tiansheng Huang, Sihao Hu, Ling Liu. *Conference on Empirical Methods in Natural Language Processing*, 2024-10-04. Cited by 56. [arXiv:2410.03953](https://arxiv.org/abs/2410.03953)

> Combining large language models during training or at inference time has shown substantial performance gain over component LLMs.…

**Stored:** `ensembling/llm-topla-efficient-llm-ensemble-by.tex`. tier A · found via `arxiv`, `awesome`, `fwd`.

#### Rethinking Mixture-of-Agents: Is Mixing Different Large Language Models Beneficial?

Wenzhe Li, Yong Lin, Meng-Zhou Xia, Chi Jin. *Trans. Mach. Learn. Res.*, 2025-02-02. Cited by 54. [arXiv:2502.00674](https://arxiv.org/abs/2502.00674)

> Ensembling outputs from diverse sources is a straightforward yet effective approach to boost performance. Mixture-of-Agents (MoA) is one such popular ensemble method that aggregates outputs from multiple different Large Language Models (LLMs).…

**Stored:** `ensembling/rethinking-mixture-agents-mixing-different-large.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Getting MoRE out of Mixture of Language Model Reasoning Experts

Chenglei Si, Weijia Shi, Chen Zhao, Luke Zettlemoyer, Jordan L. Boyd-Graber. *Conference on Empirical Methods in Natural Language Processing*, 2023-05-24. Cited by 54. [arXiv:2305.14628](https://arxiv.org/abs/2305.14628)

> While recent large language models (LLMs) improve on various question answering (QA) datasets, it remains difficult for a single model to generalize across question types that require distinct reasoning abilities.…

tier B · found via `awesome`.

#### CollabStory: Multi-LLM Collaborative Story Generation and Authorship Analysis

Saranya Venkatraman, N. Tripto, Dongwon Lee. *North American Chapter of the Association for Computational Linguistics*, 2024-06-18. Cited by 50. [arXiv:2406.12665](https://arxiv.org/abs/2406.12665)

> The rise of unifying frameworks that enable seamless interoperability of Large Language Models (LLMs) has made LLM-LLM collaboration for open-ended tasks a possibility. Despite this, there have not been efforts to explore such collaborative writing.…

tier B · found via `arxiv`, `s2`.

#### Ensembling Large Language Models with Process Reward-Guided Tree Search for Better Complex Reasoning

Sungjin Park, Xiao Liu, Yeyun Gong, Edward Choi. *North American Chapter of the Association for Computational Linguistics*, 2024-12-20. Cited by 48. [arXiv:2412.15797](https://arxiv.org/abs/2412.15797)

> Despite recent advances in large language models, open-source models often struggle to consistently perform well on complex reasoning tasks. Existing ensemble methods, whether applied at the token or output levels, fail to address these challenges.…

**Stored:** `ensembling/ensembling-large-language-models-process-reward.tex`. tier A · found via `awesome`, `fwd`, `s2`, `web`.

#### Multi-Text Guidance Is Important: Multi-Modality Image Fusion via Large Generative Vision-Language Model

Zeyu Wang, Libo Zhao, Jizheng Zhang, Rui Song, Haiyu Song, Jiana Meng, Shidong Wang. *International Journal of Computer Vision*, 2025-03-17. Cited by 44. [doi:10.1007/s11263-025-02409-3](https://doi.org/10.1007/s11263-025-02409-3)

> _No abstract available._

tier B · found via `openalex`, `s2`.

#### Breaking the Ceiling of the LLM Community by Treating Token Generation as a Classification for Ensembling

Yao-Ching Yu, C. Kuo, Ziqi Ye, Yu-Cheng Chang, Yue Li. *Conference on Empirical Methods in Natural Language Processing*, 2024-06-18. Cited by 42. [arXiv:2406.12585](https://arxiv.org/abs/2406.12585)

> Ensembling multiple models has always been an effective approach to push the limits of existing performance and is widely used in classification tasks by simply averaging the classification probability vectors from multiple classifiers to achieve better accuracy.…

**Stored:** `ensembling/breaking-ceiling-llm-community-by-treating.tex`. tier A · found via `awesome`, `fwd`, `openalex`, `s2`.

#### OSC: Cognitive Orchestration through Dynamic Knowledge Alignment in Multi-Agent LLM Collaboration

Jusheng Zhang, Yijia Fan, Kaitong Cai, Xiaofei Sun, Keze Wang. *Conference on Empirical Methods in Natural Language Processing*, 2025-09-05. Cited by 39. [arXiv:2509.04876](https://arxiv.org/abs/2509.04876)

> This paper introduces OSC (Orchestrating Cognitive Synergy), a knowledge-aware adaptive collaboration framework designed to enhance cognitive synergy in multi-agent systems with large language models.…

**Stored:** `ensembling/osc-cognitive-orchestration-through-dynamic-knowledge.tex`. tier A · found via `fwd`, `openalex`, `s2`.

#### SMoA: Improving Multi-agent Large Language Models with Sparse Mixture-of-Agents

Dawei Li, Zhen Tan, Peijia Qian, Yifan Li, Kumar Satvik Chaudhary, Lijie Hu, Jiayi Shen. *Pacific-Asia Conference on Knowledge Discovery and Data Mining*, 2024-11-05. Cited by 38. [arXiv:2411.03284](https://arxiv.org/abs/2411.03284)

> While multi-agent systems have been shown to significantly enhance the performance of Large Language Models (LLMs) across various tasks and applications, the dense interaction between scaling agents potentially hampers their efficiency and diversity.…

**Stored:** `ensembling/smoa-improving-multi-agent-large-language.tex`. tier A · found via `arxiv`, `fwd`, `openalex`, `s2`.

#### LLM-Forest: Ensemble Learning of LLMs with Graph-Augmented Prompts for Data Imputation

Xinrui He, Yikun Ban, Jiaru Zou, Tianxin Wei, Curtiss B. Cook, Jingrui He. *Annual Meeting of the Association for Computational Linguistics*, 2024-10-28. Cited by 37. [arXiv:2410.21520](https://arxiv.org/abs/2410.21520)

> Missing data imputation is a critical challenge in various domains, such as healthcare and finance, where data completeness is vital for accurate analysis. Large language models (LLMs), trained on vast corpora, have shown strong potential in data generation, making them a promising tool for data imputation.…

tier B · found via `awesome`.

#### Weight Ensembling Improves Reasoning in Language Models

Xingyu Dang, Christina Baek, Kaiyue Wen, Zico Kolter, Aditi Raghunathan. *arXiv preprint*, 2025-04-14. Cited by 37. [arXiv:2504.10478](https://arxiv.org/abs/2504.10478)

> We investigate a failure mode that arises during the training of reasoning models, where the diversity of generations begins to collapse, leading to suboptimal test-time scaling. Notably, the Pass@1 rate reliably improves during supervised finetuning (SFT), but Pass@k rapidly deteriorates.…

tier B · found via `awesome`.

#### The Avengers: A Simple Recipe for Uniting Smaller Language Models to Challenge Proprietary Giants

Yiqun Zhang, Hao Li, Chenxu Wang, Linyao Chen, Qiaosheng Zhang, Peng Ye et al.. *arXiv preprint*, 2025-05-26. Cited by 36. [arXiv:2505.19797](https://arxiv.org/abs/2505.19797)

> Proprietary giants are increasingly dominating the race for ever-larger language models. Can open-source, smaller models remain competitive across a broad range of tasks? In this paper, we present the Avengers -- a simple recipe that leverages the collective intelligence of these smaller models.…

tier B · found via `awesome`.

#### Purifying Large Language Models by Ensembling a Small Language Model

Tianlin Li, Qian Liu, Tianyu Pang, Chao Du, Qing Guo, Yang Liu, Min Lin. *arXiv preprint*, 2024-02-19. Cited by 32. [arXiv:2402.14845](https://arxiv.org/abs/2402.14845)

> The emerging success of large language models (LLMs) heavily relies on collecting abundant training data from external (untrusted) sources.…

tier B · found via `awesome`, `fwd`.

#### Blending Is All You Need: Cheaper, Better Alternative to Trillion-Parameters LLM

Xiaoding Lu, Zong-Yi Liu, Adian Liusie, Vyas Raina, Vineet Mudupalli, Yuwen Zhang, W. Beauchamp. *arXiv preprint*, 2024-01-04. Cited by 32. [arXiv:2401.02994](https://arxiv.org/abs/2401.02994)

> In conversational AI research, there's a noticeable trend towards developing models with a larger number of parameters, exemplified by models like ChatGPT. While these expansive models tend to generate increasingly better chat responses, they demand significant computational resources and memory.…

tier B · found via `awesome`.

#### Transformer Copilot: Learning from The Mistake Log in LLM Fine-tuning

Jiaru Zou, Yikun Ban, Zihao Li, Yunzhe Qi, Rui-Zhong Qiu, Ling Yang, Jingrui He. *Neural Information Processing Systems*, 2025-05-22. Cited by 28. [arXiv:2505.16270](https://arxiv.org/abs/2505.16270)

> Large language models are typically adapted to downstream tasks through supervised fine-tuning on domain-specific data.…

tier B · found via `awesome`.

#### Dipper: Diversity in Prompts for Producing Large Language Model Ensembles in Reasoning tasks

Gregory Kang Ruey Lau, Wenyang Hu, Diwen Liu, Jizhuo Chen, See-Kiong Ng, K. H. Low. *Conference on Empirical Methods in Natural Language Processing*, 2024-12-12. Cited by 26. [arXiv:2412.15238](https://arxiv.org/abs/2412.15238)

> Large Language Models (LLMs), particularly smaller variants, still struggle with complex reasoning tasks. While inference-time prompting can guide reasoning, existing methods often rely on sequential queries.…

**Stored:** `ensembling/dipper-diversity-prompts-producing-large-language.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Beyond Majority Voting: LLM Aggregation by Leveraging Higher-Order Information

Rui Ai, Yuqi Pan, David Simchi-Levi, Milind Tambe, Haifeng Xu. *arXiv preprint*, 2025-10-01. Cited by 23. [arXiv:2510.01499](https://arxiv.org/abs/2510.01499)

> With the rapid progress of multi-agent large language model (LLM) reasoning, how to effectively aggregate answers from multiple LLMs has emerged as a fundamental challenge. Standard majority voting treats all answers equally, failing to consider latent heterogeneity and correlation across models.…

tier B · found via `awesome`, `fwd`.

#### Do We Truly Need So Many Samples? Multi-LLM Repeated Sampling Efficiently Scales Test-Time Compute

Jianhao Chen, Zishuo Xun, Bocheng Zhou, Han Qi, Qiaosheng Zhang, Yang Chen et al.. *AAAI Conference on Artificial Intelligence*, 2025-04-01. Cited by 23. [arXiv:2504.00762](https://arxiv.org/abs/2504.00762)

> This paper presents a simple, effective, and cost-efficient strategy, named ModelSwitch, to improve LLM performance by scaling test-time compute.…

**Stored:** `test-time-compute/do-we-truly-need-so-many.tex`. tier B · found via `awesome`, `fwd`.

#### Beyond Consensus: Mitigating the Agreeableness Bias in LLM Judge Evaluations

Suryaansh Jain, Umair Z. Ahmed, Shubham Sahai, Ben Leong. *arXiv preprint*, 2025-10-13. Cited by 19. [arXiv:2510.11822](https://arxiv.org/abs/2510.11822)

> New Large Language Models (LLMs) become available every few weeks, and modern application developers confronted with the unenviable task of having to decide if they should switch to a new model. While human evaluation remains the gold standard, it is costly and unscalable.…

tier B · found via `awesome`.

#### Uncertainty-Aware Fusion: An Ensemble Framework for Mitigating Hallucinations in Large Language Models

Prasenjit Dey, S. Merugu, S. Kaveri. *The Web Conference*, 2025-02-22. Cited by 17. [arXiv:2503.05757](https://arxiv.org/abs/2503.05757)

> Large Language Models (LLMs) are known to hallucinate and generate non-factual outputs which can undermine user trust. Traditional methods to directly mitigate hallucinations, such as representation editing and contrastive decoding, often require additional training data and involve high implementation complexity.…

**Stored:** `ensembling/uncertainty-aware-fusion-ensemble-framework-mitigating.tex`. tier A · found via `fwd`, `openalex`, `s2`.

#### RLAE: Reinforcement Learning-Assisted Ensemble for LLMs

Yuqian Fu, Yuanheng Zhu, Jiajun Chai, Guojun Yin, Wei Lin, Qichao Zhang, Dongbin Zhao. *Conference on Empirical Methods in Natural Language Processing*, 2025-05-31. Cited by 14. [arXiv:2506.00439](https://arxiv.org/abs/2506.00439)

> Ensembling large language models (LLMs) can effectively combine diverse strengths of different models, offering a promising approach to enhance performance across various tasks.…

**Stored:** `ensembling/rlae-reinforcement-learning-assisted-ensemble-llms.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `openalex`, `s2`.

#### Cool-Fusion: Fuse Large Language Models without Training

Cong Liu, Xiaojun Quan, Yan Pan, Weigang Wu, Xu Chen, Liang Lin. *Annual Meeting of the Association for Computational Linguistics*, 2024-07-29. Cited by 14. [arXiv:2407.19807](https://arxiv.org/abs/2407.19807)

> We focus on the problem of fusing two or more heterogeneous large language models (LLMs) to leverage their complementary strengths. One of the challenges of model fusion is high computational load, specifically in fine-tuning or aligning vocabularies.…

**Stored:** `ensembling/cool-fusion-fuse-large-language-models.tex`. tier A · found via `awesome`, `fwd`, `s2`.

#### VeriMoA: A Mixture-of-Agents Framework for Spec-to-HDL Generation

Heng Ping, Arijit Bhattacharjee, Peiyu Zhang, Shixuan Li, Wei Yang, Anzhe Cheng et al.. *arXiv preprint*, 2025-10-31. Cited by 14. [arXiv:2510.27617](https://arxiv.org/abs/2510.27617)

> Automation of Register Transfer Level (RTL) design can help developers meet increasing computational demands. Large Language Models (LLMs) show promise for Hardware Description Language (HDL) generation, but face challenges due to limited parametric knowledge and domain-specific constraints.…

**Stored:** `ensembling/verimoa-mixture-agents-framework-spec-hdl.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Nature-Inspired Population-Based Evolution of Large Language Models

Yiqun Zhang, Peng Ye, Xiaocui Yang, Shi Feng, Shufei Zhang, Lei Bai, Wanli Ouyang, Shuyue Hu. *Annual Meeting of the Association for Computational Linguistics*, 2025-03-03. Cited by 14. [arXiv:2503.01155](https://arxiv.org/abs/2503.01155)

> Evolution, the engine behind the survival and growth of life on Earth, operates through the population-based process of reproduction. Inspired by this principle, this paper formally defines a newly emerging problem -- the population-based evolution of large language models (LLMs) -- and introduces a novel framework.…

tier B · found via `awesome`.

#### PromptMind Team at MEDIQA-CORR 2024: Improving Clinical Text Correction with Error Categorization and LLM Ensembles

Kesav Gundabathula, Sriram R Kolar. *Clinical Natural Language Processing Workshop*, 2024-05-14. Cited by 13. [arXiv:2405.08373](https://arxiv.org/abs/2405.08373)

> This paper describes our approach to the MEDIQA-CORR shared task, which involves error detection and correction in clinical notes curated by medical professionals. This task involves handling three subtasks: detecting the presence of errors, identifying the specific sentence containing the error, and correcting it.…

tier B · found via `arxiv`, `awesome`.

#### Harnessing Consistency for Robust Test-Time LLM Ensemble

Zhichen Zeng, Qi Yu, Xiao Lin, Ruizhong Qiu, Xuying Ning, Tianxin Wei et al.. *Conference of the European Chapter of the Association for Computational Linguistics*, 2025-10-12. Cited by 12. [arXiv:2510.13855](https://arxiv.org/abs/2510.13855)

> Different large language models (LLMs) exhibit diverse strengths and weaknesses, and LLM ensemble serves as a promising approach to integrate their complementary capabilities.…

**Stored:** `ensembling/harnessing-consistency-robust-test-time-llm.tex`. tier A · found via `arxiv`, `awesome`, `fwd`.

#### Graph-of-Agents: A Graph-based Framework for Multi-Agent LLM Collaboration

Sukwon Yun, Jie Peng, Pingzhi Li, Wendong Fan, Jie Chen, James Zou, Guohao Li, Tianlong Chen. *International Conference on Learning Representations*, 2026-04-18. Cited by 12. [arXiv:2604.17148](https://arxiv.org/abs/2604.17148)

> With an ever-growing zoo of LLMs and benchmarks, the need to orchestrate multiple models for improved task performance has never been more pressing.…

**Stored:** `ensembling/graph-agents-graph-based-framework-multi.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Hit the Sweet Spot! Span-Level Ensemble for Large Language Models

Yangyifan Xu, Jianghao Chen, Junhong Wu, Jiajun Zhang. *International Conference on Computational Linguistics*, 2024-09-27. Cited by 11. [arXiv:2409.18583](https://arxiv.org/abs/2409.18583)

> Ensembling various LLMs to unlock their complementary potential and leverage their individual strengths is highly valuable. Previous studies typically focus on two main paradigms: sample-level and token-level ensembles.…

**Stored:** `ensembling/hit-sweet-spot-span-level-ensemble.tex`. tier A · found via `awesome`, `fwd`, `s2`.

#### Evaluating the External and Parametric Knowledge Fusion of Large Language Models

Hao Zhang, Yu-Yang Zhang, Xiaoguang Li, Wenxuan Shi, Haonan Xu, Huanshuo Liu et al.. *arXiv preprint*, 2024-05-29. Cited by 11. [arXiv:2405.19010](https://arxiv.org/abs/2405.19010)

> Integrating external knowledge into large language models (LLMs) presents a promising solution to overcome the limitations imposed by their antiquated and static parametric memory.…

**Stored:** `ensembling/evaluating-external-parametric-knowledge-fusion-large.tex`. tier A · found via `arxiv`, `openalex`, `s2`.

#### SelectLLM: Query-Aware Efficient Selection Algorithm for Large Language Models

Kaushal Kumar Maurya, KV Aditya Srivatsa, Ekaterina Kochmar. *Annual Meeting of the Association for Computational Linguistics*, 2024-08-16. Cited by 10. [arXiv:2408.08545](https://arxiv.org/abs/2408.08545)

> Large language models (LLMs) have been widely adopted due to their remarkable performance across various applications, driving the accelerated development of a large number of diverse models.…

tier B · found via `awesome`.

#### Don't Always Pick the Highest-Performing Model: An Information Theoretic View of LLM Ensemble Selection

Yigit Turkmen, Baturalp Buyukates, Melih Bastopcu. *arXiv preprint*, 2026-02-08. Cited by 9. [arXiv:2602.08003](https://arxiv.org/abs/2602.08003)

> Large language models (LLMs) are often ensembled together to improve overall reliability and robustness, but in practice models are strongly correlated. This raises a fundamental question: which models should be selected when forming an LLM ensemble?…

**Stored:** `ensembling/don-t-always-pick-highest-performing.tex`. tier A · found via `arxiv`, `awesome`, `fwd`.

#### SpecEM: Training-Free LLM Ensembling via Iterative Drafting, Verification, and Online Feedback

Bo Lv, Nayu Liu, Chen Tang, Xin Liu, Yue Yu, Ping Luo. *Neural Information Processing Systems*, 2024-12-10. Cited by 7. [arXiv:2412.07380](https://arxiv.org/abs/2412.07380)

> Ensembles of generative large language models (LLMs) are a promising way to compensate for individual model limitations, integrating the strengths of different LLMs.…

**Stored:** `ensembling/specem-training-free-llm-ensembling-iterative.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `s2`, `web`.

#### Cache & Distil: Optimising API Calls to Large Language Models

Guillem Ram'irez, Matthias Lindemann, Alexandra Birch, Ivan Titov. *Annual Meeting of the Association for Computational Linguistics*, 2023-10-20. Cited by 7. [arXiv:2310.13561](https://arxiv.org/abs/2310.13561)

> Large-scale deployment of generative AI tools often depends on costly API calls to a Large Language Model (LLM) to fulfil user queries. To curtail the frequency of these calls, one can employ a smaller language model -- a student -- which is continuously trained on the responses of the LLM.…

tier B · found via `awesome`.

#### Ensemble-Instruct: Generating Instruction-Tuning Data with a Heterogeneous Mixture of LMs

Young-Suk Lee, Md Arafat Sultan, Yousef El-Kurdi, Tahira Naseem Asim Munawar, Radu Florian, S. Roukos, Ramón Fernández Astudillo. *arXiv preprint*, 2023-10-21. Cited by 7. [arXiv:2310.13961](https://arxiv.org/abs/2310.13961)

> Using in-context learning (ICL) for data generation, techniques such as Self-Instruct (Wang et al., 2023) or the follow-up Alpaca (Taori et al., 2023) can train strong conversational agents with only a small amount of human supervision.…

tier B · found via `awesome`.

#### MoA is All You Need: Building LLM Research Team using Mixture of Agents

S. Chen, L. Zeng, Abhinav Raghunathan, F. Huang, Terrence C. Kim. *arXiv preprint*, 2024-09-04. Cited by 6. [arXiv:2409.07487](https://arxiv.org/abs/2409.07487)

> Large Language Models (LLMs) research in the financial domain is particularly complex due to the sheer number of approaches proposed in literature. Retrieval-Augmented Generation (RAG) has emerged as one of the leading methods in the sector due to its inherent groundedness and data source variability.…

**Stored:** `ensembling/moa-all-you-need-building-llm.tex`. tier A · found via `arxiv`, `fwd`, `openalex`.

#### AdaFuse: Adaptive Ensemble Decoding with Test-Time Scaling for LLMs

Cheng Cui, Tianxin Wei, Ziyi Chen, Rui-Zhong Qiu, Zhichen Zeng, Zhining Liu et al.. *arXiv preprint*, 2026-01-09. Cited by 6. [arXiv:2601.06022](https://arxiv.org/abs/2601.06022)

> Large language models (LLMs) exhibit complementary strengths arising from differences in pretraining data, model architectures, and decoding behaviors. Inference-time ensembling provides a practical way to combine these capabilities without retraining.…

tier B · found via `awesome`, `fwd`.

#### FuseGen: PLM Fusion for Data-generation based Zero-shot Learning

Tianyuan Zou, Yang Liu, Peng Li, Jianqing Zhang, Jingjing Liu, Ya-Qin Zhang. *Conference on Empirical Methods in Natural Language Processing*, 2024-06-18. Cited by 6. [arXiv:2406.12527](https://arxiv.org/abs/2406.12527)

> Data-generation based zero-shot learning, although effective in training Small Task-specific Models (STMs) via synthetic datasets generated by Pre-trained Language Models (PLMs), is often limited by the low quality of such synthetic datasets.…

tier B · found via `awesome`.

#### RMoA: Optimizing Mixture-of-Agents through Diversity Maximization and Residual Compensation

Zhentao Xie, Chengcheng Han, Jinxin Shi, Wenju Cui, Xin Zhao, Xingjiao Wu, Jiabao Zhao. *Annual Meeting of the Association for Computational Linguistics*, 2025-05-30. Cited by 5. [arXiv:2505.24442](https://arxiv.org/abs/2505.24442)

> Although multi-agent systems based on large language models show strong capabilities on multiple tasks, they are still limited by high computational overhead, information loss, and robustness.…

**Stored:** `ensembling/rmoa-optimizing-mixture-agents-through-diversity.tex`. tier A · found via `arxiv`, `fwd`, `openalex`, `s2`.

#### When and Why Does Multi-Agent Debate Fail and Does It Really Underperform?

Yongqiang Chen, Gang Niu, James Cheng, Bo Han, Masashi Sugiyama. *arXiv preprint*, 2025-10-23. Cited by 5. [arXiv:2510.20963](https://arxiv.org/abs/2510.20963)

> Multi-agent debate (MAD) was proposed as a promising approach for ensembling the wisdom of multiple large language models (LLMs) to improve reasoning and provide effective supervision to superhuman LLMs.…

tier B · found via `awesome`.

#### Beyond Consensus: Trace-Level Synthesis in Mixture of Agents

S. Fadnavis, Praitayini Kanakaraj, Felix I. Wyss. *arXiv preprint*, 2026-05-27. Cited by 4. [arXiv:2605.29116](https://arxiv.org/abs/2605.29116)

> When multiple LLM agents solve the same problem, standard practice compresses each agent's reasoning into a majority vote or layered synthesis, treating agreement as the finish line.…

**Stored:** `ensembling/beyond-consensus-trace-level-synthesis-mixture.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Court of LLMs: Evidence-Augmented Generation via Multi-LLM Collaboration for Text-Attributed Graph Anomaly Detection

Yiming Xu, Jiarun Chen, Zhen Peng, Zihan Chen, Qika Lin, Lan Ma, Bin Shi, Bo Dong. *ACM Multimedia*, 2025-08-01. Cited by 4. [arXiv:2508.00507](https://arxiv.org/abs/2508.00507)

> The natural combination of intricate topological structures and rich textual information in text-attributed graphs (TAGs) opens up a novel perspective for graph anomaly detection (GAD).…

**Stored:** `ensembling/court-llms-evidence-augmented-generation-multi.tex`. tier A · found via `arxiv`, `openalex`, `s2`.

#### Token-level Ensembling of Models with Different Vocabularies

R. Wicks, Kartik Ravisankar, Xincheng Yang, Philipp Koehn, Matt Post. *arXiv preprint*, 2025-02-28. Cited by 4. [arXiv:2502.21265](https://arxiv.org/abs/2502.21265)

> Model ensembling is a technique to combine the predicted distributions of two or more models, often leading to improved robustness and performance. For ensembling in text generation, the next token's probability distribution is derived from a weighted sum of the distributions of each individual model.…

tier B · found via `awesome`.

#### Adaptive Robust Estimator for Multi-Agent Reinforcement Learning

Zhongyi Li, Wan Tian, Jingyu Chen, Kangyao Huang, Huiming Zhang, Huixin Yang et al.. *arXiv preprint*, 2026-03-23. Cited by 4. [arXiv:2603.21574](https://arxiv.org/abs/2603.21574)

> Multi-agent collaboration has emerged as a powerful paradigm for enhancing the reasoning capabilities of large language models, yet it suffers from interaction-level ambiguity that blurs generation, critique, and revision, making credit assignment across agents difficult.…

tier B · found via `awesome`.

#### When to Ensemble: Identifying Token-Level Points for Stable and Fast LLM Ensembling

Heecheol Yun, Kwangmin Ki, Jung-Hyun Lee, Eunho Yang. *arXiv preprint*, 2025-10-17. Cited by 3. [arXiv:2510.15346](https://arxiv.org/abs/2510.15346)

> Ensembling Large Language Models (LLMs) has gained attention as a promising approach to surpass the performance of individual models by leveraging their complementary strengths.…

**Stored:** `ensembling/when-ensemble-identifying-token-level-points.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `s2`.

#### Structured Prompting and LLM Ensembling for Multimodal Conversational Aspect-based Sentiment Analysis

Zhiqiang Gao, Shihao Gao, Zixing Zhang, Yihao Guo, Hongyu Chen, Jing Han. *ACM Multimedia*, 2025-10-27. Cited by 3. [arXiv:2512.22603](https://arxiv.org/abs/2512.22603)

> Understanding sentiment in multimodal conversations is a complex yet crucial challenge toward building emotionally intelligent AI systems.…

tier A · found via `arxiv`, `openalex`, `s2`.

#### YaleNLP @ PerAnsSumm 2025: Multi-Perspective Integration via Mixture-of-Agents for Enhanced Healthcare QA Summarization

Dongsuk Jang, Alan Li, Arman Cohan. *Proceedings of the Second Workshop on Patient-Oriented Language Processing (CL4Health)*, 2025-04-04. Cited by 3. [arXiv:2504.03932](https://arxiv.org/abs/2504.03932)

> Automated summarization of healthcare community question-answering forums is challenging due to diverse perspectives presented across multiple user responses to each question.…

**Stored:** `ensembling/yalenlp-peranssumm-2025-multi-perspective-integration.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Multi-LLM Collaboration for Medication Recommendation

Huascar Sanchez, B. Hitaj, Jules P. Bergmann, Linda Briesemeister. *arXiv preprint*, 2025-12-04. Cited by 3. [arXiv:2512.05066](https://arxiv.org/abs/2512.05066)

> As healthcare increasingly turns to AI for scalable and trustworthy clinical decision support, ensuring reliability in model reasoning remains a critical challenge.…

**Stored:** `ensembling/multi-llm-collaboration-medication-recommendation.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### EL4NER: Ensemble Learning for Named Entity Recognition via Multiple Small-Parameter Large Language Models

Yuzhen Xiao, Jiahe Song, Yongxin Xu, Ruizhe Zhang, Yiqi Xiao, Xin Lu et al.. *arXiv preprint*, 2025-05-29. Cited by 3. [arXiv:2505.23038](https://arxiv.org/abs/2505.23038)

> In-Context Learning (ICL) technique based on Large Language Models (LLMs) has gained prominence in Named Entity Recognition (NER) tasks for its lower computing resource consumption, less manual labeling overhead, and stronger generalizability.…

tier A · found via `awesome`, `fwd`, `s2`.

#### Small-Large Collaboration: Training-efficient Concept Personalization for Large VLM using a Meta Personalized Small VLM

Sihan Yang, Huitong Ji, Shaolin Lu, Jiayi Chen, Binxiao Xu, Ming Lu et al.. *arXiv preprint*, 2025-08-10. Cited by 3. [arXiv:2508.07260](https://arxiv.org/abs/2508.07260)

> Personalizing Vision-Language Models (VLMs) to transform them into daily assistants has emerged as a trending research direction. However, leading companies like OpenAI continue to increase model size and develop complex designs such as the chain of thought (CoT).…

tier B · found via `awesome`.

#### Reasoning Planning for Language Models

Bao Nguyen, Hieu Trung Nguyen, Ruifeng She, Xiaojin Fu, V. Nguyen. *Neural Information Processing Systems*, 2025-11-01. Cited by 3. [arXiv:2511.00521](https://arxiv.org/abs/2511.00521)

> Selecting an appropriate reasoning method for a given query remains a key challenge in language model generation. Existing approaches typically generate multiple candidate responses and use an aggregation strategy to select the output answer, often assuming that more candidate answers yield higher accuracy.…

tier B · found via `awesome`.

#### Mortality prediction for ICU patients with mental disorders using large language models ensemble and unstructured medical notes

Waleed Nazih, Tamer Abuhmed, Meshal Alharbi, Shaker El–Sappagh. *PLoS ONE*, 2025-09-19. Cited by 3. [doi:10.1371/journal.pone.0332134](https://doi.org/10.1371/journal.pone.0332134)

> Assessing mortality risk in the intensive care unit (ICU) is crucial for improving clinical outcomes and management strategies. Conventional artificial intelligence studies often neglect vital clinical information contained in unstructured medical notes.…

tier A · found via `fwd`, `openalex`, `s2`.

#### Best-of-$\infty$ -- Asymptotic Performance of Test-Time LLM Ensembling

Junpei Komiyama, Daisuke Oba, M. Oyamada. *arXiv preprint*, 2025-09-25. Cited by 2. [arXiv:2509.21091](https://arxiv.org/abs/2509.21091)

> We study best-of-$N$ for large language models (LLMs) where the selection is based on majority voting. In particular, we analyze the limit $N \to \infty$, which we denote as \boinflower. While this approach achieves impressive performance in the limit, it requires an infinite test-time budget.…

**Stored:** `ensembling/best-infty-asymptotic-performance-test-time.tex`. tier A · found via `arxiv`, `awesome`, `s2`.

#### Agentic Systems as Boosting Weak Reasoning Models

Varun Sunkaraneni, Pierfrancesco Beneventano, Riccardo Neumarker, Tomaso A. Poggio, Tomer Galanti. *arXiv preprint*, 2026-05-13. Cited by 2. [arXiv:2605.14163](https://arxiv.org/abs/2605.14163)

> Can a committee of weak reasoning-model calls reach the performance of much stronger models? We study verifier-backed committee search as inference-time boosting for reasoning language models.…

tier B · found via `awesome`.

#### Mixture of Complementary Agents for Robust LLM Ensemble

Yi-Chi Zhang, K. Lu, Yuang Zhang, Jie Gao, Lirong Xia, Fang-Yi Yu. *arXiv preprint*, 2026-05-21. Cited by 1. [arXiv:2605.24048](https://arxiv.org/abs/2605.24048)

> Multi-AI collaboration, such as ensembling or debating large language models (LLMs), is a promising paradigm for aggregating information and boosting performance. A foundational step in these pipelines is to feed the responses of several proposer LLMs into a summarizer LLM, which synthesizes a better answer.…

**Stored:** `ensembling/mixture-complementary-agents-robust-llm-ensemble.tex`. tier A · found via `arxiv`, `awesome`, `fwd`, `s2`.

#### LLM Chemistry Estimation for Multi-LLM Recommendation

Huascar Sanchez, B. Hitaj. *arXiv preprint*, 2025-10-04. Cited by 1. [arXiv:2510.03930](https://arxiv.org/abs/2510.03930)

> Multi-LLM collaboration promises accurate, robust, and context-aware solutions, yet existing approaches rely on implicit selection and output assessment without analyzing whether collaborating models truly complement or conflict.…

**Stored:** `ensembling/llm-chemistry-estimation-multi-llm-recommendation.tex`. tier A · found via `arxiv`, `fwd`, `s2`.

#### Explainable Fault Localization for Programming Assignments via LLM-Guided Annotation

Fang Liu, Tianze Wang, Li Zhang, Zheyu Yang, Jing Jiang, Zian Sun. *International Conference on Automated Software Engineering*, 2025-09-30. Cited by 1. [arXiv:2509.25676](https://arxiv.org/abs/2509.25676)

> Providing timely and personalized guidance for students’ programming assignments, particularly by indicating fine-grained error locations with explanations, offers significant practical value for helping students complete assignments and enhance their learning outcomes.…

tier B · found via `awesome`.

#### Next Generation Active Learning: Mixture of LLMs in the Loop

Yuanyuan Qi, Xiaohao Yang, Jueqing Lu, Guoxiang Guo, Joanne Enticott, Gang Liu, Lan Du. *AAAI Conference on Artificial Intelligence*, 2026-01-22. Cited by 1. [arXiv:2601.15773](https://arxiv.org/abs/2601.15773)

> With the rapid advancement and strong generalization capabilities of large language models (LLMs), they have been increasingly incorporated into the active learning pipelines as annotators to reduce annotation costs.…

tier B · found via `awesome`.

#### Cache Merging as a Convergent Replicated State for Multi-Agent Latent Reasoning

Carlos Baquero, Lu'is Brito. *arXiv preprint*, 2026-07-01. Cited by 1. [arXiv:2607.01308](https://arxiv.org/abs/2607.01308)

> Multi-agent latent reasoning composes agents'KV-caches into one context for a final agent. Prior work (Agent Primitives) does this by concatenating caches along the sequence axis with RoPE re-encoding, which we call BagMerge.…

tier B · found via `awesome`.

#### Mixture-of-Agents based Text-to-SQL Study on TURSpider Dataset

Ali Buğra Kanburoğlu, F. Boray Tek. *arXiv preprint*, 2025-06-25. Cited by 1. [doi:10.1109/siu66497.2025.11112412](https://doi.org/10.1109/siu66497.2025.11112412)

> This study focuses on experiments conducted on the TURSpider dataset, developed for the Turkish Text-to-SQL task. TURSpider is a large-scale Turkish dataset containing SQL queries of varying difficulty levels and serves as a valuable resource for research in this field.…

tier A · found via `fwd`, `openalex`, `s2`.

#### Stable LLM Ensemble: Interaction between Example Representativeness and Diversity

Junichiro Niimi. *arXiv preprint*, 2025-10-15. Cited by 0. [arXiv:2510.13143](https://arxiv.org/abs/2510.13143)

> Large language models (LLMs) have achieved remarkable results in wide range of domains. However, the accuracy and robustness of one-shot LLM predictions remain highly sensitive to the examples and the diversity among ensemble members.…

**Stored:** `ensembling/stable-llm-ensemble-interaction-between-example.tex`. tier A · found via `arxiv`, `awesome`, `fwd`.

#### On Preserving the Knowledge of Long Clinical Texts

Mohammad Junayed Hasan, Suhra Noor, Mohammad Ashrafuzzaman Khan. *arXiv preprint*, 2023-11-02. Cited by 0. [arXiv:2311.01571](https://arxiv.org/abs/2311.01571)

> Clinical texts, such as admission notes, discharge summaries, and progress notes, contain rich and valuable information that can be used for clinical decision making.…

tier B · found via `awesome`.

#### LENS: Learning Ensemble Confidence from Neural States for Multi-LLM Answer Integration

Jizhou Guo. *arXiv preprint*, 2025-07-31. Cited by 0. [arXiv:2507.23167](https://arxiv.org/abs/2507.23167)

> Large Language Models (LLMs) have demonstrated impressive performance across various tasks, with different models excelling in distinct domains and specific abilities. Effectively combining the predictions of multiple LLMs is crucial for enhancing system robustness and performance.…

tier B · found via `awesome`.

#### Harmonizing Diverse Models: A Layer-wise Merging Strategy for Consistent Generation

Xujun Peng, Anoop Kumar, Jingyu Wu, Parker Glenn, Daben Liu. *Conference on Empirical Methods in Natural Language Processing*, 2025-10-16. Cited by 0. [arXiv:2510.14915](https://arxiv.org/abs/2510.14915)

> Retrieval-Augmented Generation (RAG) systems leverage Large Language Models (LLMs) to generate accurate and reliable responses that are grounded in retrieved context.…

tier B · found via `awesome`.

#### LLMartini: Seamless and Interactive Leveraging of Multiple LLMs through Comparison and Composition

Yingtian Shi, Jin-Da Yang, Yuhan Wang, Yiwen Yin, Haoyu Li, Kunyu Gao, Chun-Nam Yu. *arXiv preprint*, 2025-10-22. Cited by 0. [arXiv:2510.19252](https://arxiv.org/abs/2510.19252)

> The growing diversity of large language models (LLMs) means users often need to compare and combine outputs from different models to obtain higher-quality or more comprehensive responses.…

tier B · found via `awesome`.

#### WISE: Weighted Iterative Society-of-Experts for Robust Multimodal Multi-Agent Debate

Anoop Cherian, R. Doyle, Eyal Ben-Dov, Suhas Lohit, Kuan-Chuan Peng. *arXiv preprint*, 2025-12-02. Cited by 0. [arXiv:2512.02405](https://arxiv.org/abs/2512.02405)

> Recent large language models (LLMs) are trained on diverse corpora and tasks, leading them to develop complementary strengths.…

tier B · found via `awesome`.

#### SpecFed: Accelerating Federated LLM Inference with Speculative Decoding and Compressed Transmission

Ce Zheng, Xinghan Wang, Jiahong Ning, Yuxuan Shi, Ningjing Huang, Tingting Yang. *arXiv preprint*, 2026-04-28. Cited by 0. [arXiv:2604.25777](https://arxiv.org/abs/2604.25777)

> Federated inference enhances LLM performance in edge computing through weighted averaging of distributed model predictions. However, autoregressive LLM inference requires frequent full-model forward passes across workers, severely limiting decoding throughput.…

tier B · found via `awesome`.

#### Linear Ensembles Wash Away Watermarks: On the Fragility of Distributional Perturbations in LLMs

Zhihao Wu, Gracia Gong, Qing-Lin Zhu, Yudong Chen, Runcong Zhao. *arXiv preprint*, 2026-05-28. Cited by 0. [arXiv:2605.30501](https://arxiv.org/abs/2605.30501)

> Watermarking embeds statistical signatures in AI-generated text for detection and attribution. We reveal a fundamental vulnerability: when users access multiple models (today's reality), watermarks trivially fail.…

tier B · found via `awesome`.

### Multi-agent collaboration

#### Multi-Agent Collaboration: Harnessing the Power of Intelligent LLM Agents

Yashar Talebirad, Amirhossein Nadiri. *arXiv preprint*, 2023-06-05. Cited by 485. [arXiv:2306.03314](https://arxiv.org/abs/2306.03314)

> In this paper, we present a novel framework for enhancing the capabilities of large language models (LLMs) by leveraging the power of multi-agent systems.…

tier B · found via `openalex`, `s2`.

#### A Dynamic LLM-Powered Agent Network for Task-Oriented Agent Collaboration

Zijun Liu, Yanzhe Zhang, Peng Li, Yang Liu, Diyi Yang. *arXiv preprint*, 2023-10-03. Cited by 319. [arXiv:2310.02170](https://arxiv.org/abs/2310.02170)

> Recent studies show that collaborating multiple large language model (LLM) powered agents is a promising way for task solving. However, current approaches are constrained by using a fixed number of agents and static communication structures.…

tier B · found via `fwd`, `s2`.

#### Don't Hallucinate, Abstain: Identifying LLM Knowledge Gaps via Multi-LLM Collaboration

Shangbin Feng, Weijia Shi, Yike Wang, Wenxuan Ding, Vidhisha Balachandran, Yulia Tsvetkov. *Annual Meeting of the Association for Computational Linguistics*, 2024-02-01. Cited by 234. [arXiv:2402.00367](https://arxiv.org/abs/2402.00367)

> Despite efforts to expand the knowledge of large language models (LLMs), knowledge gaps -- missing or outdated information in LLMs -- might always persist given the evolving nature of knowledge.…

tier A · found via `arxiv`, `openalex`, `s2`.

#### Modular Pluralism: Pluralistic Alignment via Multi-LLM Collaboration

Shangbin Feng, Taylor Sorensen, Yuhan Liu, Jillian R. Fisher, Chan Young Park, Yejin Choi, Yulia Tsvetkov. *Conference on Empirical Methods in Natural Language Processing*, 2024-06-22. Cited by 142. [arXiv:2406.15951](https://arxiv.org/abs/2406.15951)

> While existing alignment paradigms have been integral in developing large language models (LLMs), LLMs often learn an averaged human preference and struggle to model diverse preferences across cultures, demographics, and communities.…

tier A · found via `arxiv`, `openalex`, `s2`.

#### Towards Efficient LLM Grounding for Embodied Multi-Agent Collaboration

Yang Zhang, Shixin Yang, Chenjia Bai, Fei Wu, Xiu Li, Xuelong Li, Zhen Wang. *Annual Meeting of the Association for Computational Linguistics*, 2024-05-23. Cited by 66. [arXiv:2405.14314](https://arxiv.org/abs/2405.14314)

> Grounding the reasoning ability of large language models (LLMs) for embodied tasks is challenging due to the complexity of the physical world.…

tier B · found via `openalex`, `s2`.

#### Stop Overvaluing Multi-Agent Debate -- We Must Rethink Evaluation and Embrace Model Heterogeneity

Hangfan Zhang, Zhiyao Cui, Jianhao Chen, Xinrun Wang, Qiaosheng Zhang, Zhen Wang, Di Wu, Shuyue Hu. *arXiv preprint*, 2025-02-12. Cited by 38. [arXiv:2502.08788](https://arxiv.org/abs/2502.08788)

> Multi-agent debate (MAD) has gained significant attention as a promising line of research to improve the factual accuracy and reasoning capabilities of large language models (LLMs).…

tier B · found via `awesome`.

#### When One LLM Drools, Multi-LLM Collaboration Rules

Shangbin Feng, Wenxuan Ding, Alisa Liu, Zifeng Wang, Weijia Shi, Yike Wang et al.. *arXiv preprint*, 2025-02-06. Cited by 29. [arXiv:2502.04506](https://arxiv.org/abs/2502.04506)

> This position paper argues that in many realistic (i.e., complex, contextualized, subjective) scenarios, one LLM is not enough to produce a reliable output.…

tier A · found via `arxiv`, `fwd`, `openalex`, `s2`.

#### Fast Large Language Model Collaborative Decoding via Speculation

Jiale Fu, Yuchu Jiang, Junkai Chen, Jiaming Fan, Xin Geng, Xu Yang. *International Conference on Machine Learning*, 2025-02-01. Cited by 13. [arXiv:2502.01662](https://arxiv.org/abs/2502.01662)

> Large Language Model (LLM) collaborative decoding techniques improve output quality by combining the outputs of multiple models at each generation step, but they incur high computational costs.…

tier B · found via `awesome`, `fwd`.

#### Towards Responsible and Explainable AI Agents with Consensus-Driven Reasoning

Eranga Bandara, T. Hewa, Ross Gore, Sachin Shetty, R. Mukkamala, Peter B. Foytik et al.. *arXiv preprint*, 2025-12-25. Cited by 12. [arXiv:2512.21699](https://arxiv.org/abs/2512.21699)

> Agentic AI represents a major shift in how autonomous systems reason, plan, and execute multi-step tasks through the coordination of Large Language Models (LLMs), Vision Language Models (VLMs), tools, and external services.…

tier B · found via `awesome`.

#### Counterfactual Credit Policy Optimization for Multi-Agent Collaboration

Zhongyi Li, Wan Tian, Y. Ban, Jinjun Chen, Huiming Zhang, Yang Liu, Fuzhen Zhuang. *arXiv preprint*, 2026-03-23. Cited by 8. [arXiv:2603.21563](https://arxiv.org/abs/2603.21563)

> Collaborative multi-agent large language models (LLMs) can solve complex reasoning tasks by decomposing roles, but reinforcement learning for such systems is limited by credit assignment: shared terminal rewards obscure individual contributions and can encourage free-riding.…

tier B · found via `awesome`.

#### PerspectiveGap: A Benchmark for Multi-Agent Orchestration Prompting

Youran Sun, Xingyu Ren, Kejia Zhang, Xinpeng Liu, Jiaxuan Guo. *arXiv preprint*, 2026-06-07. Cited by 7. [arXiv:2606.08878](https://arxiv.org/abs/2606.08878)

> Real-world LLM applications are moving beyond single-agent workflows toward orchestrated multi-agent systems, yet current models still struggle to determine what each sub-agent needs to know.…

tier B · found via `awesome`.

#### Multi-LLM Collaboration + Data-Centric Innovation = 2x Better Vulnerability Repair

Xin Zhou, Kisub Kim, Bowen Xu, Donggyun Han, David Lo. *arXiv preprint*, 2024-01-27. Cited by 6. [arXiv:2401.15459](https://arxiv.org/abs/2401.15459)

> The advances of deep learning (DL) have paved the way for automatic software vulnerability repair approaches, which effectively learn the mapping from the vulnerable code to the fixed code.…

tier A · found via `arxiv`, `openalex`, `s2`.

#### Adaptive Coopetition: Leveraging Coarse Verifier Signals for Resilient Multi-Agent LLM Reasoning

Rui Huang, Wendy Liu, Anastasia Miin, Lei Ding. *The 14th International Joint Conference on Natural Language Processing and The 4th Conference of the Asia-Pacific Chapter of the Association for Computational Linguistics*, 2025-10-21. Cited by 3. [arXiv:2510.18179](https://arxiv.org/abs/2510.18179)

> Inference-time computation is a critical yet challenging paradigm for enhancing the reasoning performance of large language models (LLMs).…

tier B · found via `awesome`.

#### Tandem: Riding Together with Large and Small Language Models for Efficient Reasoning

Zichuan Fu, Xian Wu, Guojing Li, Yejing Wang, Yijun Chen, Zihao Zhao et al.. *Annual Meeting of the Association for Computational Linguistics*, 2026-04-26. Cited by 2. [arXiv:2604.23623](https://arxiv.org/abs/2604.23623)

> Recent advancements in large language models (LLMs) have catalyzed the rise of reasoning-intensive inference paradigms, where models perform explicit step-by-step reasoning before generating final answers.…

tier B · found via `awesome`.

#### A Scalable Multi-LLM Collaboration System with Retrieval-based Selection and Exploration-Exploitation-Driven Enhancement

Shengji Tang, Jian Cao, Weihao Lin, Jiale Hong, Bo Zhang, Shuyue Hu et al.. *Annual Meeting of the Association for Computational Linguistics*, 2025-07-14. Cited by 0. [arXiv:2507.14200](https://arxiv.org/abs/2507.14200)

> Existing multi-LLM collaboration systems often encounter scalability challenges when integrating new LLMs and tasks, leading to suboptimal performance. To address this, we propose SMCS, a Scalable Multi-LLM Collaboration System designed to effectively coordinate multiple open-source LLMs.…

tier A · found via `arxiv`, `fwd`, `s2`.

#### AgentDropout: Dynamic Agent Elimination for Token-Efficient and High-Performance LLM-Based Multi-Agent Collaboration

Wang, Zhexuan, Wang, Yutong, Liu, Xuebo, Ding, Liang, Zhang, Miao, Liu, Jie, Zhang, Min. *arXiv (Cornell University)*, 2025-03-24. Cited by 0. [arXiv:2503.18891](https://arxiv.org/abs/2503.18891)

> Multi-agent systems (MAS) based on large language models (LLMs) have demonstrated significant potential in collaborative problem-solving.…

tier A · found via `fwd`, `openalex`, `s2`.

### Cost control and adjacent work

#### EcoAssistant: Using LLM Assistant More Affordably and Accurately

Jieyu Zhang, Ranjay Krishna, A. Awadallah, Chi Wang. *arXiv preprint*, 2023-10-03. Cited by 63. [arXiv:2310.03046](https://arxiv.org/abs/2310.03046)

> Today, users ask Large language models (LLMs) as assistants to answer queries that require external knowledge; they ask about the weather in a specific city, about stock prices, and even about where specific locations are within their neighborhood.…

tier B · found via `awesome`.

#### MetaLLM: A High-performant and Cost-efficient Dynamic Framework for Wrapping LLMs

Quang H. Nguyen, D. Hoang, Juliette Decugis, Saurav Manchanda, N. Chawla, Khoa D. Doan. *arXiv preprint*, 2024-07-15. Cited by 47. [arXiv:2407.10834](https://arxiv.org/abs/2407.10834)

> The rapid progress in machine learning (ML) has brought forth many large language models (LLMs) that excel in various tasks and areas. These LLMs come with different abilities and costs in terms of computation or pricing.…

tier B · found via `awesome`.

#### Bayesian Calibration of Win Rate Estimation with LLM Evaluators

Yichen Gao, Gonghan Xu, Zhe Wang, A. Cohan. *Conference on Empirical Methods in Natural Language Processing*, 2024-11-07. Cited by 16. [arXiv:2411.04424](https://arxiv.org/abs/2411.04424)

> Recent advances in large language models (LLMs) show the potential of using LLMs as evaluators for assessing the quality of text generations from LLMs. However, applying LLM evaluators naively to compare different systems can lead to unreliable results due to the inaccuracy and intrinsic bias of LLM evaluators.…

tier B · found via `awesome`.

#### Beyond Fast and Slow: Cognitive-Inspired Elastic Reasoning for Large Language Models

Jinwu Hu, Dong Yang, Langyu Bian, Z. Wen, Yufeng Wang, Yaofo Chen et al.. *arXiv preprint*, 2025-12-17. Cited by 1. [arXiv:2512.15089](https://arxiv.org/abs/2512.15089)

> Large language models (LLMs) have demonstrated impressive performance across various language tasks. However, existing LLM reasoning strategies mainly rely on the LLM itself with fast or slow mode (like o1 thinking) and thus struggle to balance reasoning efficiency and accuracy across queries of varying difficulties.…

tier B · found via `awesome`.

#### Multi-LLM Query Optimization

Arlen Dean, Zijin Zhang, Stefanus Jasin, Yuqing Liu. *arXiv preprint*, 2026-03-24. Cited by 0. [arXiv:2603.24617](https://arxiv.org/abs/2603.24617)

> Deploying multiple large language models (LLMs) in parallel to classify an unknown ground-truth label is a common practice, yet the problem of optimally allocating queries across heterogeneous models remains poorly understood.…

tier B · found via `awesome`, `fwd`.

## Part 2 — inference-time compute, verification and self-improving agents

The full public reading list of Stanford's **CS329A, Self-Improving AI Agents** (34 papers),
taken from a local archive of the course at `C:\Projects\StanfordCS329A`. This is a
curated teaching list, not a search result: no channels, no tiers. Sections follow the
folders the papers are stored in, assigned by hand.

Two items are not on arXiv (AlphaCode2 and AlphaEvolve, both DeepMind technical reports) and
are stored as converted PDFs; see the folder listings in `README.md`.

### Test-time compute scaling

#### Scaling LLM Test-Time Compute Optimally can be More Effective than Scaling Model Parameters

C. Snell, Jaehoon Lee, Kelvin Xu, Aviral Kumar. *arXiv preprint*, 2024-08-06. Cited by 2148. [arXiv:2408.03314](https://arxiv.org/abs/2408.03314)

> Enabling LLMs to improve their outputs by using more test-time computation is a critical step towards building generally self-improving agents that can operate on open-ended natural language.…

**Stored:** `test-time-compute/scaling-llm-test-time-compute-optimally.tex`. CS329A reading list.

#### Large Language Monkeys: Scaling Inference Compute with Repeated Sampling

Bradley Brown, Jordan Juravsky, Ryan Ehrlich, Ronald Clark, Quoc V. Le, Christopher Ré, Azalia Mirhoseini. *arXiv preprint*, 2024-07-31. Cited by 952. [arXiv:2407.21787](https://arxiv.org/abs/2407.21787)

> Scaling the amount of compute used to train language models has dramatically improved their capabilities. However, when it comes to inference, we often limit models to making only one attempt at a problem.…

**Stored:** `test-time-compute/large-language-monkeys-scaling-inference-compute.tex`. CS329A reading list.

- **Wider or Deeper? Scaling LLM Inference-Time Compute with Adaptive Branching Tree Search** — full entry in part 3, under *Fugu — an LLM that orchestrates other LLMs*. Stored: `fugu/papers/ab-mcts-wider-or-deeper.tex`.

#### Archon: An Architecture Search Framework for Inference-Time Techniques

Jon Saad-Falcon, Adrian Gamarra Lafuente, Shlok Natarajan, N. Maru, H. Todorov, E. Guha et al.. *International Conference on Machine Learning*, 2024-09-23. Cited by 61. [arXiv:2409.15254](https://arxiv.org/abs/2409.15254)

> Inference-time techniques, such as repeated sampling or iterative revisions, are emerging as powerful ways to enhance large-language models (LLMs) at test time.…

**Stored:** `test-time-compute/archon-architecture-search-framework-inference-time.tex`. CS329A reading list.

#### CodeMonkeys: Scaling Test-Time Compute for Software Engineering

Ryan Ehrlich, Bradley Brown, Jordan Juravsky, Ronald Clark, Christopher Ré, Azalia Mirhoseini. *arXiv preprint*, 2025-01-24. Cited by 52. [arXiv:2501.14723](https://arxiv.org/abs/2501.14723)

> Scaling test-time compute is a promising axis for improving LLM capabilities. However, test-time compute can be scaled in a variety of ways, and effectively combining different approaches remains an active area of research.…

**Stored:** `test-time-compute/codemonkeys-scaling-test-time-compute-software.tex`. CS329A reading list.

#### How Do Large Language Monkeys Get Their Power (Laws)?

Rylan Schaeffer, Joshua Kazdan, John Hughes, Jordan Juravsky, Sara Price, Aengus Lynch et al.. *International Conference on Machine Learning*, 2025-02-24. Cited by 41. [arXiv:2502.17578](https://arxiv.org/abs/2502.17578)

> Recent research across mathematical problem solving, proof assistant programming and multimodal jailbreaking documents a striking finding: when (multimodal) language model tackle a suite of tasks with multiple attempts per task -- succeeding if any attempt is correct -- then the negative log of the average success rate scales a power law in the number of attempts.…

**Stored:** `test-time-compute/do-large-language-monkeys-get-their.tex`. CS329A reading list.

### Verification and reward models

#### Training Verifiers to Solve Math Word Problems

K. Cobbe, Vineet Kosaraju, Mo Bavarian, Mark Chen, Heewoo Jun, Lukasz Kaiser et al.. *arXiv preprint*, 2021-10-27. Cited by 10519. [arXiv:2110.14168](https://arxiv.org/abs/2110.14168)

> State-of-the-art language models can match human performance on many tasks, but they still struggle to robustly perform multi-step mathematical reasoning.…

**Stored:** `verification/training-verifiers-solve-math-word-problems.tex`. CS329A reading list.

#### Let's Verify Step by Step

H. Lightman, Vineet Kosaraju, Yura Burda, Harrison Edwards, Bowen Baker, Teddy Lee et al.. *International Conference on Learning Representations*, 2023-05-31. Cited by 4383. [arXiv:2305.20050](https://arxiv.org/abs/2305.20050)

> In recent years, large language models have greatly improved in their ability to perform complex multi-step reasoning. However, even state-of-the-art models still regularly produce logical mistakes.…

**Stored:** `verification/let-s-verify-step-by-step.tex`. CS329A reading list.

#### Math-Shepherd: Verify and Reinforce LLMs Step-by-step without Human Annotations

Peiyi Wang, Lei Li, Zhihong Shao, R. X. Xu, Damai Dai, Yifei Li et al.. *Annual Meeting of the Association for Computational Linguistics*, 2023-12-14. Cited by 1146. [arXiv:2312.08935](https://arxiv.org/abs/2312.08935)

> In this paper, we present an innovative process-oriented math process reward model called \textbf{Math-Shepherd}, which assigns a reward score to each step of math problem solutions.…

**Stored:** `verification/math-shepherd-verify-reinforce-llms-step.tex`. CS329A reading list.

#### Shrinking the Generation-Verification Gap with Weak Verifiers

Jon Saad-Falcon, E. K. Buchanan, Mayee F. Chen, Tzu-Heng Huang, B. McLaughlin, Tanvir Bhathal et al.. *arXiv preprint*, 2025-06-22. Cited by 23. [arXiv:2506.18203](https://arxiv.org/abs/2506.18203)

> Verifiers can improve language model capabilities by scoring and ranking responses from generated candidates. Currently, high-quality verifiers are either unscalable (e.g., humans) or limited in utility (e.g., tools like Lean).…

**Stored:** `verification/shrinking-generation-verification-gap-weak-verifiers.tex`. CS329A reading list.

### Planning and multi-step reasoning

#### ReAct: Synergizing Reasoning and Acting in Language Models

Shunyu Yao, Jeffrey Zhao, Dian Yu, Nan Du, Izhak Shafran, Karthik Narasimhan, Yuan Cao. *International Conference on Learning Representations*, 2022-10-06. Cited by 11119. [arXiv:2210.03629](https://arxiv.org/abs/2210.03629)

> While large language models (LLMs) have demonstrated impressive capabilities across tasks in language understanding and interactive decision making, their abilities for reasoning (e.g. chain-of-thought prompting) and acting (e.g. action plan generation) have primarily been studied as separate topics.…

**Stored:** `planning/react-synergizing-reasoning-acting-language-models.tex`. CS329A reading list.

#### Language Agent Tree Search Unifies Reasoning Acting and Planning in Language Models

Andy Zhou, Kai Yan, Michal Shlapentokh-Rothman, Haohan Wang, Yu-Xiong Wang. *International Conference on Machine Learning*, 2023-10-06. Cited by 632. [arXiv:2310.04406](https://arxiv.org/abs/2310.04406)

> While language models (LMs) have shown potential across a range of decision-making tasks, their reliance on simple acting processes limits their broad deployment as autonomous agents.…

**Stored:** `planning/language-agent-tree-search-unifies-reasoning.tex`. CS329A reading list.

#### Search-o1: Agentic Search-Enhanced Large Reasoning Models

Xiaoxi Li, Guanting Dong, Jiajie Jin, Yuyao Zhang, Yujia Zhou, Yutao Zhu, Peitian Zhang, Zhicheng Dou. *Conference on Empirical Methods in Natural Language Processing*, 2025-01-09. Cited by 453. [arXiv:2501.05366](https://arxiv.org/abs/2501.05366)

> Large reasoning models (LRMs) like OpenAI-o1 have demonstrated impressive long stepwise reasoning capabilities through large-scale reinforcement learning. However, their extended reasoning processes often suffer from knowledge insufficiency, leading to frequent uncertainties and potential errors.…

**Stored:** `planning/search-o1-agentic-search-enhanced-large.tex`. CS329A reading list.

#### ADaPT: As-Needed Decomposition and Planning with Language Models

Archiki Prasad, Alexander Koller, Mareike Hartmann, Peter Clark, Ashish Sabharwal, Mohit Bansal, Tushar Khot. *NAACL-HLT*, 2023-11-08. Cited by 220. [arXiv:2311.05772](https://arxiv.org/abs/2311.05772)

> Large Language Models (LLMs) are increasingly being used for interactive decision-making tasks requiring planning and adapting to the environment.…

**Stored:** `planning/adapt-as-needed-decomposition-planning-language.tex`. CS329A reading list.

#### SPRINT: Enabling Interleaved Planning and Parallelized Execution in Reasoning Models

Emil Biju, Shayan Talaei, Zhemin Huang, Mohammadreza Pourreza, Azalia Mirhoseini, Amin Saberi. *Neural Information Processing Systems*, 2025-06-06. Cited by 7. [arXiv:2506.05745](https://arxiv.org/abs/2506.05745)

> Large reasoning models (LRMs) excel at complex reasoning tasks but typically generate lengthy sequential chains-of-thought, resulting in long inference times before arriving at the final answer.…

**Stored:** `planning/sprint-enabling-interleaved-planning-parallelized-execution.tex`. CS329A reading list.

### Reinforcement learning and feedback

#### DeepSeekMath: Pushing the Limits of Mathematical Reasoning in Open Language Models

Zhihong Shao, Peiyi Wang, Qihao Zhu, R. Xu, Jun-Mei Song, Mingchuan Zhang et al.. *arXiv preprint*, 2024-02-05. Cited by 8751. [arXiv:2402.03300](https://arxiv.org/abs/2402.03300)

> Mathematical reasoning poses a significant challenge for language models due to its complex and structured nature. In this paper, we introduce DeepSeekMath 7B, which continues pre-training DeepSeek-Coder-Base-v1.5 7B with 120B math-related tokens sourced from Common Crawl, together with natural language and code data.…

**Stored:** `rl/deepseekmath-pushing-limits-mathematical-reasoning-open.tex`. CS329A reading list.

#### Constitutional AI: Harmlessness from AI Feedback

Yuntao Bai, Saurav Kadavath, Sandipan Kundu, Amanda Askell, John Kernion, Andy Jones et al.. *arXiv preprint*, 2022-12-15. Cited by 3654. [arXiv:2212.08073](https://arxiv.org/abs/2212.08073)

> As AI systems become more capable, we would like to enlist their help to supervise other AIs. We experiment with methods for training a harmless AI assistant through self-improvement, without any human labels identifying harmful outputs.…

**Stored:** `rl/constitutional-ai-harmlessness-from-ai-feedback.tex`. CS329A reading list.

#### DAPO: An Open-Source LLM Reinforcement Learning System at Scale

Qiying Yu, Zheng Zhang, Ruofei Zhu, Yufeng Yuan, Xiaochen Zuo, Yu Yue et al.. *Neural Information Processing Systems*, 2025-03-18. Cited by 2534. [arXiv:2503.14476](https://arxiv.org/abs/2503.14476)

> Inference scaling empowers LLMs with unprecedented reasoning ability, with reinforcement learning as the core technique to elicit complex reasoning.…

**Stored:** `rl/dapo-open-source-llm-reinforcement-learning.tex`. CS329A reading list.

#### RLEF: Grounding Code LLMs in Execution Feedback with Reinforcement Learning

Jonas Gehring, Kunhao Zheng, Jade Copet, Vegard Mella, Taco Cohen, Gabriel Synnaeve. *International Conference on Machine Learning*, 2024-10-02. Cited by 175. [arXiv:2410.02089](https://arxiv.org/abs/2410.02089)

> Large language models (LLMs) deployed as agents solve user-specified tasks over multiple steps while keeping the required manual engagement to a minimum. Crucially, such LLMs need to ground their generations in any feedback obtained to reliably achieve the desired outcomes.…

**Stored:** `rl/rlef-grounding-code-llms-execution-feedback.tex`. CS329A reading list.

#### Synthetic Data Generation & Multi-Step RL for Reasoning & Tool Use

Anna Goldie, Azalia Mirhoseini, Hao Zhou, Irene Cai, Christopher D. Manning. *arXiv preprint*, 2025-04-07. Cited by 45. [arXiv:2504.04736](https://arxiv.org/abs/2504.04736)

> Reinforcement learning has been shown to improve the performance of large language models. However, traditional approaches like RLHF or RLAIF treat the problem as single-step.…

**Stored:** `rl/synthetic-data-generation-multi-step-rl.tex`. CS329A reading list.

### Self-improvement and open-ended discovery

#### The AI Scientist: Towards Fully Automated Open-Ended Scientific Discovery

Chris Lu, Cong Lu, R. Lange, Jakob N. Foerster, Jeff Clune, David Ha. *arXiv preprint*, 2024-08-12. Cited by 1122. [arXiv:2408.06292](https://arxiv.org/abs/2408.06292)

> One of the grand challenges of artificial general intelligence is developing agents capable of conducting scientific research and discovering new knowledge. While frontier models have already been used as aides to human scientists, e.g.…

**Stored:** `self-improvement/ai-scientist-towards-fully-automated-open.tex`. CS329A reading list.

#### STaR: Bootstrapping Reasoning With Reasoning

E. Zelikman, Yuhuai Wu, Noah D. Goodman. *arXiv preprint*, 2022-03-28. Cited by 1058. [arXiv:2203.14465](https://arxiv.org/abs/2203.14465)

> Generating step-by-step"chain-of-thought"rationales improves language model performance on complex reasoning tasks like mathematics or commonsense question-answering.…

**Stored:** `self-improvement/star-bootstrapping-reasoning-reasoning.tex`. CS329A reading list.

#### Darwin Godel Machine: Open-Ended Evolution of Self-Improving Agents

Jenny Zhang, Shengran Hu, Cong Lu, R. Lange, Jeff Clune. *Robotics*, 2025-05-29. Cited by 218. [arXiv:2505.22954](https://arxiv.org/abs/2505.22954)

> Most of today’s AI systems are constrained by human-designed, fixed architectures and cannot autonomously and continuously improve themselves. The scientific method, on the other hand, provides a cumulative and open-ended system, where each innovation builds upon previous artifacts, enabling future discoveries.…

**Stored:** `self-improvement/darwin-godel-machine-open-ended-evolution.tex`. CS329A reading list.

#### AlphaEvolve: A Coding Agent for Scientific and Algorithmic Discovery

Google DeepMind. *Google DeepMind technical report*, 2025-05-14. Cited by 13. [storage.googleapis.com](https://storage.googleapis.com/deepmind-media/DeepMind.com/Blog/alphaevolve-a-gemini-powered-coding-agent-for-designing-advanced-algorithms/AlphaEvolve.pdf)

> An evolutionary coding agent that pairs LLM-generated program mutations with automated evaluators, keeping a population of candidate programs and improving them over many rounds. Reported results include improved matrix-multiplication algorithms and data centre scheduling heuristics.

**Stored:** `self-improvement/alphaevolve.txt`. CS329A reading list · Markdown conversion refused: anydoc reports pages 4 and 23 of 44 need OCR, and hosted OCR is deliberately not used (see /context/tooling.md). Stored as pypdf text only..

### Agentic evaluation and benchmarks

#### KernelBench: Can LLMs Write Efficient GPU Kernels?

Anne Ouyang, Simon Guo, Simran Arora, Alex L. Zhang, William Hu, Christopher Ré, Azalia Mirhoseini. *International Conference on Machine Learning*, 2025-02-14. Cited by 225. [arXiv:2502.10517](https://arxiv.org/abs/2502.10517)

> Efficient GPU kernels are crucial for building performant machine learning architectures, but writing them is a time-consuming challenge that requires significant expertise; therefore, we explore using language models (LMs) to automate kernel generation.…

**Stored:** `evaluation/kernelbench-can-llms-write-efficient-gpu.tex`. CS329A reading list.

#### Measuring AI Ability to Complete Long Software Tasks

Thomas Kwa, Ben West, Joel Becker, Amy Deng, Katharyn Garcia, M. Hasin et al.. *Neural Information Processing Systems*, 2025-03-18. Cited by 141. [arXiv:2503.14499](https://arxiv.org/abs/2503.14499)

> Despite rapid progress on AI benchmarks, the real-world meaning of benchmark performance remains unclear. To quantify the capabilities of AI systems in terms of human capabilities, we propose a new metric: 50%-task-completion time horizon.…

**Stored:** `evaluation/measuring-ai-ability-complete-long-software.tex`. CS329A reading list.

#### GDPval: Evaluating AI Model Performance on Real-World Economically Valuable Tasks

Tejal Patwardhan, Rachel Dias, Elizabeth Proehl, Grace Kim, Michele Wang, Olivia Watkins et al.. *Robotics*, 2025-10-05. Cited by 134. [arXiv:2510.04374](https://arxiv.org/abs/2510.04374)

> We introduce GDPval, a benchmark evaluating AI model capabilities on realworld economically valuable tasks. GDPval covers the majority of U.S. Bureau of Labor Statistics Work Activities for 44 occupations across the top 9 sectors contributing to U.S. GDP (Gross Domestic Product).…

**Stored:** `evaluation/gdpval-evaluating-ai-model-performance-real.tex`. CS329A reading list.

#### DeepScholar-Bench: A Live Benchmark and Automated Evaluation for Generative Research Synthesis

Liana Patel, Negar Arabzadeh, Harshit Gupta, Ankita Sundar, Ion Stoica, Matei Zaharia, Carlos Guestrin. *arXiv preprint*, 2025-08-27. Cited by 32. [arXiv:2508.20033](https://arxiv.org/abs/2508.20033)

> The ability to research and synthesize knowledge is central to human expertise and progress. A new class of AI systems--designed for generative research synthesis--aims to automate this process by retrieving information from the live web and producing long-form, cited reports.…

**Stored:** `evaluation/deepscholar-bench-live-benchmark-automated-evaluation.tex`. CS329A reading list.

### Code generation

#### Competition-level code generation with AlphaCode

Yujia Li, David Choi, Junyoung Chung, Nate Kushman, Julian Schrittwieser, R. Leblond et al.. *Science*, 2022-02-08. Cited by 2483. [arXiv:2203.07814](https://arxiv.org/abs/2203.07814)

> Programming is a powerful and ubiquitous problem-solving tool. Systems that can assist programmers or even generate programs themselves could make programming more productive and accessible.…

**Stored:** `code-generation/competition-level-code-generation-alphacode.tex`. CS329A reading list.

#### Improving Parallel Program Performance with LLM Optimizers via Agent-System Interfaces

Anjiang Wei, Allen Nie, Thiago S. F. X. Teixeira, Rohan Yadav, Wonchan Lee, Ke Wang, Alex Aiken. *International Conference on Machine Learning*, 2024-10-21. Cited by 14. [arXiv:2410.15625](https://arxiv.org/abs/2410.15625)

> Modern scientific discovery increasingly relies on high-performance computing for complex modeling and simulation. A key challenge in improving parallel program performance is efficiently mapping tasks to processors and data to memory, a process dictated by intricate, low-level system code known as mappers.…

**Stored:** `code-generation/improving-parallel-program-performance-llm-optimizers.tex`. CS329A reading list.

#### AlphaCode 2 Technical Report

AlphaCode Team, Google DeepMind. *Google DeepMind technical report*, 2023-12-06. Cited by unknown. [storage.googleapis.com](https://storage.googleapis.com/deepmind-media/AlphaCode2/AlphaCode2_Tech_Report.pdf)

> AlphaCode 2, built on Gemini, competes in programming contests by generating and filtering a very large number of candidate solutions: sampling, filtering against public tests, clustering by behaviour, and scoring to pick a final submission. The search-then-select shape is the same one drome's fuse depends on.

**Stored:** `code-generation/alphacode2-tech-report.md + .txt`. CS329A reading list.

### Context, memory and serving

#### MemGPT: Towards LLMs as Operating Systems

Charles Packer, Sarah Wooders, Kevin Lin, Vivian Fang, Shishir G. Patil, Ion Stoica, Joseph Gonzalez. *arXiv preprint*, 2023-10-12. Cited by 1292. [arXiv:2310.08560](https://arxiv.org/abs/2310.08560)

> Large language models (LLMs) have revolutionized AI, but are constrained by limited context windows, hindering their utility in tasks like extended conversations and document analysis.…

**Stored:** `context-and-serving/memgpt-towards-llms-as-operating-systems.tex`. CS329A reading list.

#### CacheBlend: Fast Large Language Model Serving for RAG with Cached Knowledge Fusion

Jiayi Yao, Hanchen Li, Yuhan Liu, Siddhant Ray, Yihua Cheng, Qizheng Zhang et al.. *ACM Transactions on Computer Systems*, 2024-05-26. Cited by 260. [arXiv:2405.16444](https://arxiv.org/abs/2405.16444)

> Large language models (LLMs) often incorporate multiple text chunks in their inputs to provide the necessary contexts. To speed up the prefill of the long LLM inputs, one can pre-compute the KV cache of a text and re-use the KV cache when the context is reused as the prefix of another LLM input.…

**Stored:** `context-and-serving/cacheblend-fast-large-language-model-serving.tex`. CS329A reading list.

#### Cartridges: Lightweight and general-purpose long context representations via self-study

Sabri Eyuboglu, Ryan Ehrlich, Simran Arora, Neel Guha, Dylan Zinsley, Emily Liu et al.. *arXiv preprint*, 2025-06-06. Cited by 62. [arXiv:2506.06266](https://arxiv.org/abs/2506.06266)

> Large language models are often used to answer queries grounded in large text corpora (e.g. codebases, legal documents, or chat histories) by placing the entire corpus in the context window and leveraging in-context learning (ICL).…

**Stored:** `context-and-serving/cartridges-lightweight-general-purpose-long-context.tex`. CS329A reading list.

## Part 3 — sources for comparative analysis

Material chosen by hand while designing drome, and already held in this tree: the systems drome
is measured against, and the papers its concepts cite as sources. Unlike parts 1 and 2 this is not
a reading list but a working set — each entry is here because a concept in `context/` leans on it.

Repository documentation and vendor whitepapers have no citation record; they are recorded with the
tag or commit they were fetched at, and their description says what the set covers. Where a paper
also appears in part 1, it is cross-referenced rather than repeated.

### Spark — the execution model drome borrows from

Lineage, the DAG and speculative execution. drome's [execution model](/context/execution-model.md) takes this structure and diverges where agent tasks are non-deterministic.

#### MapReduce: Simplified Data Processing on Large Clusters

Jeffrey Dean, Sanjay Ghemawat. *OSDI '04*, 2004-12-06. Cited by 18643. [doi:10.1145/1327452.1327492](https://doi.org/10.1145/1327452.1327492)

> MapReduce is a programming model and an associated implementation for processing and generating large datasets that is amenable to a broad variety of real-world tasks.…

**Stored:** `spark/papers/mapreduce-osdi04.md + .txt`. `paper`. Citation count is for the CACM 2008 version of record; the copy here is the OSDI '04 original.

#### Spark: Cluster Computing with Working Sets

Matei Zaharia, Mosharaf Chowdhury, Michael J. Franklin, Scott Shenker, Ion Stoica. *HotCloud '10*, 2010-06-22. Cited by 4235. no stable link

> MapReduce and its variants have been highly successful in implementing large-scale data-intensive applications on commodity clusters. However, most of these systems are built around an acyclic data flow model that is not suitable for other popular applications.…

**Stored:** `spark/papers/spark-hotcloud10.md + .txt`. `paper`.

#### Resilient Distributed Datasets: A Fault-Tolerant Abstraction for In-Memory Cluster Computing

Matei Zaharia, Mosharaf Chowdhury, Tathagata Das, Ankur Dave, Justin Ma, Murphy McCauley et al.. *NSDI '12*, 2012-04-25. Cited by 3578. no stable link

> We present Resilient Distributed Datasets (RDDs), a distributed memory abstraction that lets programmers perform in-memory computations on large clusters in a fault-tolerant manner.…

**Stored:** `spark/papers/rdd-nsdi12.md + .txt`. `paper`.

#### Improving MapReduce Performance in Heterogeneous Environments (LATE)

Matei Zaharia, Andy Konwinski, Anthony D. Joseph, Randy H. Katz, Ion Stoica. *OSDI '08*, 2008-12-08. Cited by 1619. [doi:10.5555/1855741.1855744](https://doi.org/10.5555/1855741.1855744)

> MapReduce is emerging as an important programming model for large-scale data-parallel applications such as web indexing, data mining, and scientific simulation. Hadoop is an open-source implementation of MapReduce enjoying wide adoption and is often used for short jobs where low response time is critical.…

**Stored:** `spark/papers/late-osdi08.pdf`. `paper`. Stored as the original PDF: both extractors ran its words together, and a corrupted text copy reads as if it were the source.

#### Apache Spark documentation — scheduling, configuration, cluster overview, RDD guide

Apache Software Foundation. *apache/spark repository, tag v4.2.0 (commit 32f729960110)*, 2026-09-11. [https://github.com/apache/spark/tree/v4.2.0/docs](https://github.com/apache/spark/tree/v4.2.0/docs)

> Four files kept verbatim as Jekyll source: `job-scheduling.md` (scheduling across and within applications, fair scheduler pools), `configuration.md` (the `spark.speculation*` settings), `cluster-overview.md` (driver, executors, cluster manager) and `rdd-programming-guide.md` (transformations vs actions, persistence).…

**Stored:** `spark/docs/`. `doc` · licence: Apache-2.0.

### Fugu — an LLM that orchestrates other LLMs

Sakana AI's learned orchestrators, and the research they were built from.

#### Wider or Deeper? Scaling LLM Inference-Time Compute with Adaptive Branching Tree Search

Kou Misaki, Yuichi Inoue, Yuki Imajuku, So Kuroki, Taishi Nakamura, Takuya Akiba. *Neural Information Processing Systems*, 2025-03-06. Cited by 66. [arXiv:2503.04412](https://arxiv.org/abs/2503.04412)

> Recent advances demonstrate that increasing inference-time computation can significantly boost the reasoning capabilities of large language models (LLMs).…

**Stored:** `fugu/papers/ab-mcts-wider-or-deeper.tex`. `arxiv` · arXiv v5, 2025-11-07.

#### Learning to Orchestrate Agents in Natural Language with the Conductor

Stefan Nielsen, Edoardo Cetin, Peter S Schwendeman, Qi Sun, Jinglue Xu, Yu-Jin Tang. *arXiv preprint*, 2025-12-04. Cited by 14. [arXiv:2512.04388](https://arxiv.org/abs/2512.04388)

> Powerful large language models (LLMs) from different providers have been expensively trained and finetuned to specialize across varying domains. In this work, we introduce a new kind of Conductor model trained with reinforcement learning to automatically discover powerful coordination strategies among LLMs.…

**Stored:** `fugu/papers/conductor.tex`. `arxiv` · arXiv v5, 2026-05-06.

#### TRINITY: An Evolved LLM Coordinator

Jinglue Xu, Qi Sun, Peter S Schwendeman, Stefan Nielsen, Edoardo Cetin, Yu-Jin Tang. *arXiv preprint*, 2025-12-04. Cited by 4. [arXiv:2512.04695](https://arxiv.org/abs/2512.04695)

> Combining diverse foundation models is promising, but weight-merging is limited by mismatched architectures and closed APIs. Trinity addresses this with a lightweight coordinator that orchestrates collaboration among large language models (LLMs).…

**Stored:** `fugu/papers/trinity.tex`. `arxiv` · arXiv v3, 2026-04-27.

#### Sakana Fugu Technical Report

Yujin Tang, Edoardo Cetin, Jinglue Xu, Qi Sun, Stefan Nielsen, Vincent Richard et al.. *arXiv preprint*, 2026-06-19. Cited by 3. [arXiv:2606.21228](https://arxiv.org/abs/2606.21228)

> The capabilities of frontier Large Language Models (LLMs) continue to advance, with different providers increasingly specializing in distinct domains. This raises a natural next objective: how to combine the individual specializations of various LLMs into a collectively intelligent system.…

**Stored:** `fugu/papers/fugu-tech-report.tex`. `arxiv` · arXiv v2, 2026-06-23.

#### Sakana Fugu technical report (repository edition)

Sakana AI. *SakanaAI/fugu repository PDF, 31 pages*, 2026-09-11. [https://github.com/SakanaAI/fugu](https://github.com/SakanaAI/fugu)

> The repository's own PDF, which its README says carries post-publication enhancements. Not the same document as arXiv v2 — where they disagree, note which one a claim came from.

**Stored:** `fugu/papers/fugu-tech-report.repo.md + .txt`. `doc`.

#### Fugu repository README, command reference and release notes

Sakana AI. *SakanaAI/fugu repository, commit 0e04afcc10d8*, 2026-09-11. [https://github.com/SakanaAI/fugu](https://github.com/SakanaAI/fugu)

> Client install and version notes `0001`–`0011`. Fugu itself is a hosted model, so the repository holds no orchestration code to read.

**Stored:** `fugu/repo/`. `doc` · licence: none in repo — private working material.

### Hermes — a self-hosted, self-improving agent

Nous Research's agent with delegation, a task board and learned skills.

#### Hermes Agent documentation (selected subset)

Nous Research. *NousResearch/hermes-agent repository, tag v2026.9.7*, 2026-09-07. [https://github.com/NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent)

> A self-hosted, self-improving agent with delegation, a task board and learned skills.…

**Stored:** `hermes/docs/`. `doc` · licence: MIT.

#### Hermes Kanban v1 specification

Nous Research. *hermes-agent docs, PDF, 33 pages*, 2026-09-07. [https://github.com/NousResearch/hermes-agent](https://github.com/NousResearch/hermes-agent)

> A durable, SQLite-backed task board shared across named agent profiles, so heterogeneous agents collaborate asynchronously without the lifecycle fragility of in-process subagent swarms.

**Stored:** `hermes/specs/hermes-kanban-v1-spec.md + .txt`. `doc`.

#### Hermes self-evolution phase 1 validation report

Nous Research. *hermes-agent-self-evolution, PDF, 6 pages*, 2026-09-11. [https://github.com/NousResearch/hermes-agent-self-evolution](https://github.com/NousResearch/hermes-agent-self-evolution)

> Validation of optimising skills, prompts and code with DSPy and GEPA.

**Stored:** `hermes/specs/self-evolution-phase1-validation-report.md + .txt`. `doc`.

#### Hermes self-evolution README and PLAN

Nous Research. *hermes-agent-self-evolution repository, commit 0a929e3aa20e*, 2026-09-11. [https://github.com/NousResearch/hermes-agent-self-evolution](https://github.com/NousResearch/hermes-agent-self-evolution)

> The plan for an agent that rewrites its own skills and prompts.

**Stored:** `hermes/self-evolution/`. `doc` · licence: none detected — private working material.

### Open agent harnesses — Pi and DeepSeek Harness

Two open-source coding-agent harnesses whose documentation describes, in detail, the runtime layer drome's premise says matters most.

#### Pi agent harness documentation (selected subset)

Earendil Works. *earendil-works/pi repository, tag v0.85.1 (commit d981de1229ef)*, 2026-09-05. [https://github.com/earendil-works/pi](https://github.com/earendil-works/pi)

> A self-extensible coding agent and the runtime beneath it.…

**Stored:** `pi/`. `doc` · licence: MIT.

#### DeepSeek Harness documentation (selected subset)

DeepSeek AI. *deepseek-ai/deepseek-harness repository, tag dsh-v0.1.6-alpha.1 (commit 0a15e36e7f82)*, 2026-09-15. [https://github.com/deepseek-ai/deepseek-harness](https://github.com/deepseek-ai/deepseek-harness)

> An open-source agent harness in developer preview, built as plugins on the Cordis runtime.…

**Stored:** `deepseek-harness/`. `doc` · licence: MIT.

### Agent frameworks — LangChain and LangGraph

A widely used open-source framework for building agents, and the graph runtime beneath it: a point of comparison for drome's graph of agent tasks.

#### LangChain documentation (selected subset)

LangChain. *langchain-ai/langchain repository, tag langchain==1.4.10 (commit c0344e0cee82), and langchain-ai/docs repository, commit f186a4e577f8*, 2026-11-10. [https://github.com/langchain-ai/langchain](https://github.com/langchain-ai/langchain)

> An agent framework: one interface over many model providers, and an agent loop built on LangGraph's runtime.…

**Stored:** `langchain/`. `doc` · licence: MIT.

#### LangGraph documentation (selected subset)

LangChain. *langchain-ai/langgraph repository, tag 1.2.20 (commit a4d4187e82cd), and langchain-ai/docs repository, commit f186a4e577f8*, 2026-11-10. [https://github.com/langchain-ai/langgraph](https://github.com/langchain-ai/langgraph)

> A low-level orchestration runtime for long-running, stateful agents: graphs of shared state, nodes and edges, run in Pregel-style steps.…

**Stored:** `langgraph/`. `doc` · licence: MIT.

### Google's agentic SDLC series

The five-part whitepaper series the ten [Problem](/context/problems/index.md) concepts are distilled from.

#### The New SDLC With Vibe Coding (Day 1)

Addy Osmani, Shubham Saboo, Sokratis Kartakis. *Google whitepaper, 51 pages*, 2026-05-01. no stable link

> Agentic SDLC series, part 1. The source for drome's premise that most agent failures are harness failures, not model failures.

**Stored:** `google-sdlc/Day_1_v3.md + .txt`. `doc`.

#### Agent Tools & Interoperability (Day 2)

Kanchana Patlolla, Łukasz Olejniczak, Pier Paolo Ippolito. *Google whitepaper, 49 pages*, 2026-05-01. no stable link

> Tools, interoperability and the monolithic ceiling: why one agent holding every tool degrades.

**Stored:** `google-sdlc/Day_2_v3.md + .txt`. `doc`.

#### Agent Skills (Day 3)

Tanvi Singhal, Gabriela Hernandez Larios, Debanshu Dus, Lavi Nigam, Smitha Kolan. *Google whitepaper, 62 pages*, 2026-05-01. no stable link

> Skills, DAG orchestration and decoupled state — the argument against using the context window as a database.

**Stored:** `google-sdlc/Day_3_v3.md + .txt`. `doc`.

#### Vibe Coding Agent Security and Evaluation (Day 4)

Sokratis Kartakis, Aron Eidelman, Wafae Bakkali, Meltem Subasioglu. *Google whitepaper, 41 pages*, 2026-05-01. no stable link

> Security boundaries and evaluation; the source for drome's derivation/effect split.

**Stored:** `google-sdlc/Day_4_v3.md + .txt`. `doc`.

#### Spec-Driven Production Grade Development in the Age of Vibe Coding (Day 5)

Lee Boonstra. *Google whitepaper, 38 pages*, 2026-05-01. no stable link

> Spec-driven development itself — the method drome is a first attempt at.

**Stored:** `google-sdlc/Day_5_v3.md + .txt`. `doc`.

### Anthropic's AI-native SDLC playbook

The second SDLC source drome's method follows, beside Google's series: six stages as a loop, each ending in a committed artifact the next stage reads.

#### The AI-Native SDLC Playbook

Louis Claxton. *Anthropic playbook, 54 pages*, 2026-09-23. no stable link

> Six stages (plan, design, build, test, deploy, maintain) run as a loop, each ending in an artifact committed to version control (intent.md, spec.md, plan.md, the diff and its tests, the reviewed PR, the incident record) that the next stage reads; advisory skills backed by deterministic hooks; the agent may act up to the production gate and not past it.

**Stored:** `anthropic-sdlc/ai-native-sdlc-playbook.md + .txt`. `doc`.

### Karpathy's LLM Wiki

The pattern drome's `context/` is built on: sources kept unchanged, and a wiki of interlinked Markdown pages that an LLM writes from them and keeps current.

#### LLM Wiki

Andrej Karpathy. *GitHub gist 442a6bf555914893e9891c11519de94f, revision ac46de1ad27f*, 2026-04-04. [https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f](https://gist.github.com/karpathy/442a6bf555914893e9891c11519de94f)

> An idea file: three layers (raw sources that are never modified, a wiki of Markdown pages the LLM owns, and a schema file that tells it how to maintain them), three operations (ingest, query, lint), an index and a chronological log, and the argument that a wiki survives when its bookkeeping costs nothing.

**Stored:** `llm-wiki/llm-wiki.md`. `doc`.

### Long-context degradation — Day 3's sources

The two studies Day 3 cites for context overflow, held so the claim can be checked against them rather than against the whitepaper.

#### Lost in the Middle: How Language Models Use Long Contexts

Nelson F. Liu, Kevin Lin, John Hewitt, Ashwin Paranjape, Michele Bevilacqua, F. Petroni, Percy Liang. *Transactions of the Association for Computational Linguistics*, 2023-07-06. Cited by 5087. [arXiv:2307.03172](https://arxiv.org/abs/2307.03172)

> While recent language models have the ability to take long contexts as input, relatively little is known about how well they use longer context.…

**Stored:** `context-and-serving/lost-middle-language-models-use-long.tex`. `arxiv` · arXiv v3.

#### Context Rot: How Increasing Input Tokens Impacts LLM Performance

Kelly Hong, Anton Troynikov, Jeff Huber. *Chroma technical report*, 2025-07-14. [https://www.trychroma.com/research/context-rot](https://www.trychroma.com/research/context-rot)

> 18 models degrade as input grows with task difficulty held constant, and faster when the relevant text is hard to tell from distractors. Cited second-hand by Day 3; held so the claim can be checked at its source.

**Stored:** `context-and-serving/context-rot-chroma.html + .txt`. `doc`.

### OpenAI's Navier–Stokes result — concurrency at scale

The largest concurrent agent run any lab has described publicly, and the verification it was checked by. Held for its method: the mathematics is incidental to drome.

#### On the Navier–Stokes Millennium Prize Problem

OpenAI. *openai.com blog post*, 2026-09-08. [https://openai.com/index/navier-stokes-solution/](https://openai.com/index/navier-stokes-solution/)

> The only public account of the method: “Agents were subdivided into groups with the ability to communicate within the group”, on the order of 10,000 concurrent agents for Navier–Stokes, different problem variants to different groups, Codex used to cross-pollinate insights between groups, 2.7M messages and ~130B output tokens over 88 hours.…

**Stored:** `openai-navier-stokes/posts/navier-stokes-solution.html + .txt`. `doc`.

#### Research acceleration: The view inside OpenAI

OpenAI. *openai.com blog post*, 2026-09-06. [https://openai.com/index/research-acceleration-view-inside-openai/](https://openai.com/index/research-acceleration-view-inside-openai/)

> Context from the same lab in the same week: 3.1 agent-workdays of effort per workday of human labour across its research organisation, rising use of highly concurrent workflows, and task success by time horizon. The charts are client-rendered, so the stored text carries the prose but none of their numbers.

**Stored:** `openai-navier-stokes/posts/research-acceleration.html + .txt`. `doc`.

#### Finite time blowup for Navier-Stokes

OpenAI. *PDF, 166 pages*, 2026-09-08. [https://cdn.openai.com/pdf/32d9f210-8b73-45e0-91bc-82a30aef8a9a/navier-stokes.pdf](https://cdn.openai.com/pdf/32d9f210-8b73-45e0-91bc-82a30aef8a9a/navier-stokes.pdf)

> The result itself, with no methods section and no named authors. Stored as the original PDF: pypdf splits every sub- and superscript onto its own line and anydoc dissolves the equations into prose, so a text copy is unusable for the mathematics.

**Stored:** `openai-navier-stokes/papers/navier-stokes.pdf`. `doc`.

#### Finite time blowup for the Euler equation

OpenAI. *PDF, 57 pages*, 2026-09-08. [https://cdn.openai.com/pdf/315b36cd-ec98-4023-8342-93345194ece1/euler.pdf](https://cdn.openai.com/pdf/315b36cd-ec98-4023-8342-93345194ece1/euler.pdf)

> The stepping-stone result — roughly 100 agents in about 50 hours — whose success redirected the whole effort onto Navier–Stokes. PDF only, same reason.

**Stored:** `openai-navier-stokes/papers/euler.pdf`. `doc`.

#### Lean certificates accompanying Navier-Stokes and Euler results

OpenAI. *openai/NavierStokesAndEuler repository, commit f9e8bc5b38b6*, 2026-09-10. [https://github.com/openai/NavierStokesAndEuler](https://github.com/openai/NavierStokesAndEuler)

> The build contract rather than the proof: `lean-toolchain` pinning Lean v4.34.0-rc2, the Lake manifest pinning mathlib 85e3a25e006c, the Comparator challenge configs, and `formalization.yaml`, which records `sorry_count: 0`, the three permitted axioms, `method: agent` with `models: GPT-6 Astra` and `framework: Codex`, and `review: self-assessed`.…

**Stored:** `openai-navier-stokes/lean/repo/`. `doc` · licence: Apache-2.0.

#### Comparator — a trustworthy judge for Lean proofs

Lean FRO. *leanprover/comparator repository, commit 19e111e2141c*, 2026-08-30. [https://github.com/leanprover/comparator](https://github.com/leanprover/comparator)

> The protocol the result was checked under, and the nearest published analogue of a deterministic fuse filter an untrusted producer cannot argue past: the challenge statement is fixed by the verifier, the proof must use no axiom outside a permitted list, the untrusted file runs under a landrun sandbox, and the exported terms can be re-checked by an independent kernel.…

**Stored:** `openai-navier-stokes/lean/comparator/README.md`. `doc` · licence: Apache-2.0.

#### Lean 4.34.0-rc2 release notes

Lean FRO. *lean-lang.org reference manual*, 2026-08-21. [https://lean-lang.org/doc/reference/latest/releases/v4.34.0/](https://lean-lang.org/doc/reference/latest/releases/v4.34.0/)

> The toolchain the formalisation pinned: a pre-release published three weeks before the run, carrying 156 changes, one of which (#14582) tightens the kernel against inductive declarations that could previously escape its checks.

**Stored:** `openai-navier-stokes/lean/toolchain/lean-v4.34.0.html + .txt`. `doc`.

### Multi-agent execution and failure

What remains of the original `multi-agent/` set after the topic split: orchestration, error taxonomy and failure attribution.

#### Why Do Multi-Agent LLM Systems Fail?

M. Cemri, Melissa Z. Pan, Shuyi Yang, Lakshya A. Agrawal, Bhavya Chopra, Rishabh Tiwari et al.. *Neural Information Processing Systems*, 2025-03-17. Cited by 610. [arXiv:2503.13657](https://arxiv.org/abs/2503.13657)

> Despite enthusiasm for Multi-Agent LLM Systems (MAS), their performance gains on popular benchmarks are often minimal. This gap highlights a critical need for a principled understanding of why MAS fail. Addressing this question requires systematic identification and analysis of failure patterns.…

**Stored:** `multi-agent/mast-why-multi-agent-systems-fail.tex`. `arxiv` · arXiv v3.

#### An LLM Compiler for Parallel Function Calling

Sehoon Kim, Suhong Moon, Ryan Tabrizi, Nicholas Lee, Michael W. Mahoney, Kurt Keutzer, A. Gholami. *International Conference on Machine Learning*, 2023-12-07. Cited by 212. [arXiv:2312.04511](https://arxiv.org/abs/2312.04511)

> The reasoning capabilities of the recent LLMs enable them to execute external function calls to overcome their inherent limitations, such as knowledge cutoffs, poor arithmetic skills, or lack of access to private data.…

**Stored:** `multi-agent/llmcompiler.tex`. `arxiv` · arXiv v3.

#### Which Agent Causes Task Failures and When? On Automated Failure Attribution of LLM Multi-Agent Systems

Shaokun Zhang, Ming Yin, Jieyu Zhang, Jiale Liu, Zhi-Guang Han, Jingyang Zhang et al.. *International Conference on Machine Learning*, 2025-04-30. Cited by 159. [arXiv:2505.00212](https://arxiv.org/abs/2505.00212)

> Failure attribution in LLM multi-agent systems-identifying the agent and step responsible for task failures-provides crucial clues for systems debugging but remains underexplored and labor-intensive. In this paper, we propose and formulate a new research area: automated failure attribution for LLM multi-agent systems.…

**Stored:** `multi-agent/which-agent-causes-failures.tex`. `arxiv` · arXiv v3.

## Part 4 — running many agents at once

A second search, 2026-09-12, prompted by OpenAI's claim to have used "on the order of 10,000
concurrent agents" on the Navier–Stokes problem (part 3). That account is five paragraphs long,
so the question here is what the literature says about running many agents concurrently:
how they are grouped, how they communicate, what coordination costs, and what serving them takes.

Four topics, searched separately with their own queries, and forward citations of one or two seed
papers each: More Agents Is All You Need and MAST; Large Language Monkeys and test-time compute
scaling; LLMCompiler; and vLLM/PagedAttention. 1,392 candidates were found; this part lists the
**109** that pass a per-topic threshold, set by how large and how relevant each
literature is:

| Topic | Kept when | Listed |
|---|---|---|
| Many agents on one problem | 3+ channels, or 2 and 25+ citations | 35 |
| Parallel execution of agent work | 2+ channels — a small literature, and the closest to drome | 20 |
| Parallel test-time compute | 3+ channels, or 2 and 50+ citations — large, and part 2 covers much of it | 40 |
| Serving many agents at once | 3+ channels, or 2 and 50+ citations — large, and mostly infrastructure | 14 |

**Caveats.** The first run of this search returned nothing at all from arXiv: its queries were long
phrases, and arXiv's `all:"..."` needs short ones. Fixed, and rerun. Titles mentioning other
modalities and domains are excluded (image, speech, video, molecules, medicine, wireless, robotics,
quantisation), which will have dropped a few relevant papers along with many irrelevant ones.
Serving work is kept only when its title mentions agents, workflows, sessions or multi-tenancy,
because general inference-serving is a literature of its own. Some training-systems work still slips
through. Entries with an arXiv e-print are stored in full text; twelve papers published only at a
venue are listed here but not held, and six were already stored from earlier parts.

### Many agents on one problem

Communication topology, isolation between groups, coordination cost, and how quality scales with the number of agents.

#### Kimi k1.5: Scaling Reinforcement Learning with LLMs

Kimi Team, Angang Du, Bofei Gao, Bowei Xing, Changjiu Jiang, Cheng Chen et al.. *arXiv preprint*, 2025-01-22. Cited by 1070. [arXiv:2501.12599](https://arxiv.org/abs/2501.12599)

> Language model pretraining with next token prediction has proved effective for scaling compute but is limited to the amount of available training data.…

**Stored:** `multi-agent/kimi-k1-5-scaling-reinforcement-learning.tex`. concurrency search · found via `fwd`, `openalex`.

- **Why Do Multi-Agent LLM Systems Fail?** — full entry in part 3, under *Multi-agent execution and failure*. Stored: `multi-agent/mast-why-multi-agent-systems-fail.tex`.

#### LLM-Based Multi-Agent Systems for Software Engineering: Literature Review, Vision, and the Road Ahead

Junda He, Christoph Treude, David Lo. *ACM Transactions on Software Engineering and Methodology*, 2024-04-07. Cited by 340. [arXiv:2404.04834](https://arxiv.org/abs/2404.04834)

> Integrating Large Language Models (LLMs) into autonomous agents marks a significant shift in the research landscape by offering cognitive abilities that are competitive with human planning and reasoning.…

**Stored:** `multi-agent/llm-based-multi-agent-systems-software.tex`. concurrency search · found via `fwd`, `openalex`, `s2`.

#### Scaling Large-Language-Model-based Multi-Agent Collaboration

Cheng Qian, Zihao Xie, Yifei Wang, Wei Liu, Yu-Fan Dang, Zhuoyun Du et al.. *International Conference on Learning Representations*, 2024-06-11. Cited by 266. [arXiv:2406.07155](https://arxiv.org/abs/2406.07155)

> Recent breakthroughs in large language model-driven autonomous agents have revealed that multi-agent collaboration often surpasses each individual through collective reasoning.…

**Stored:** `multi-agent/scaling-large-language-model-based-multi.tex`. concurrency search · found via `fwd`, `openalex`.

#### Improving Multi-Agent Debate with Sparse Communication Topology

Yunxuan Li, Y. Du, Jiageng Zhang, Le Hou, Peter Grabowski, Yeqing Li, Eugene Ie. *Conference on Empirical Methods in Natural Language Processing*, 2024-06-17. Cited by 136. [arXiv:2406.11776](https://arxiv.org/abs/2406.11776)

> Multi-agent debate has proven effective in improving large language models quality for reasoning and factuality tasks.…

**Stored:** `multi-agent/improving-multi-agent-debate-sparse-communication.tex`. concurrency search · found via `openalex`, `s2`.

#### Red-Teaming LLM Multi-Agent Systems via Communication Attacks

Pengfei He, Yuping Lin, Shen Dong, Han Xu, Yue Xing, Hui Liu. *Annual Meeting of the Association for Computational Linguistics*, 2025-02-20. Cited by 134. [arXiv:2502.14847](https://arxiv.org/abs/2502.14847)

> Large Language Model-based Multi-Agent Systems (LLM-MAS) have revolutionized complex problem-solving capability by enabling sophisticated agent collaboration through message-based communications.…

**Stored:** `multi-agent/red-teaming-llm-multi-agent-systems.tex`. concurrency search · found via `openalex`, `s2`.

#### Cut the Crap: An Economical Communication Pipeline for LLM-based Multi-Agent Systems

Guibin Zhang, Yanwei Yue, Zhixun Li, Sukwon Yun, Guancheng Wan, Kun Wang et al.. *International Conference on Learning Representations*, 2024-10-03. Cited by 131. [arXiv:2410.02506](https://arxiv.org/abs/2410.02506)

> Recent advancements in large language model (LLM)-powered agents have shown that collective intelligence can significantly outperform individual capabilities, largely attributed to the meticulously designed inter-agent communication topologies.…

**Stored:** `multi-agent/cut-crap-economical-communication-pipeline-llm.tex`. concurrency search · found via `arxiv`, `openalex`, `s2`.

#### TRiSM for Agentic AI: A Review of Trust, Risk, and Security Management in LLM-based Agentic Multi-Agent Systems

Shaina Raza, Ranjan Sapkota, Manoj Karkee, Christos Emmanouilidis. *AI Open*, 2025-06-04. Cited by 108. [arXiv:2506.04133](https://arxiv.org/abs/2506.04133)

> Agentic AI systems, built upon large language models (LLMs) and deployed in multi-agent configurations, are redefining intelligence, autonomy, collaboration, and decision-making across enterprise and societal domains.…

**Stored:** `multi-agent/trism-agentic-ai-review-trust-risk.tex`. concurrency search · found via `openalex`, `s2`.

#### Self-Organized Agents: A LLM Multi-Agent Framework toward Ultra Large-Scale Code Generation and Optimization

Yoichi Ishibashi, Y. Nishimura. *arXiv preprint*, 2024-04-02. Cited by 108. [arXiv:2404.02183](https://arxiv.org/abs/2404.02183)

> Recent advancements in automatic code generation using large language model (LLM) agent have brought us closer to the future of automated software development. However, existing single-agent approaches face limitations in generating and improving large-scale, complex codebases due to constraints in context length.…

**Stored:** `multi-agent/self-organized-agents-llm-multi-agent.tex`. concurrency search · found via `openalex`, `s2`.

#### G-Designer: Architecting Multi-agent Communication Topologies via Graph Neural Networks

Guibin Zhang, Yanwei Yue, Xiangguo Sun, Guancheng Wan, Miao Yu, Junfeng Fang et al.. *International Conference on Machine Learning*, 2024-10-15. Cited by 98. [arXiv:2410.11782](https://arxiv.org/abs/2410.11782)

> Recent advancements in large language model (LLM)-based agents have demonstrated that collective intelligence can significantly surpass the capabilities of individual agents, primarily due to well-crafted inter-agent communication topologies.…

**Stored:** `multi-agent/g-designer-architecting-multi-agent-communication.tex`. concurrency search · found via `arxiv`, `fwd`, `openalex`, `s2`.

#### Multi-Agent Collaboration via Evolving Orchestration

Yu-Fan Dang, Cheng Qian, Xu Luo, Jingru Fan, Zihao Xie, Ruijie Shi et al.. *Neural Information Processing Systems*, 2025-05-26. Cited by 98. [arXiv:2505.19591](https://arxiv.org/abs/2505.19591)

> Large language models (LLMs) have achieved remarkable results across diverse downstream tasks, but their monolithic nature restricts scalability and efficiency in complex problem-solving.…

**Stored:** `multi-agent/multi-agent-collaboration-evolving-orchestration.tex`. concurrency search · found via `fwd`, `s2`.

#### Beyond Self-Talk: A Communication-Centric Survey of LLM-Based Multi-Agent Systems

Bingyu Yan, Xiaoming Zhang, Li-Tian Zhang, Lian Zhang, Ziyi Zhou, Dezhuang Miao, Chaozhuo Li. *arXiv preprint*, 2025-02-20. Cited by 88. [arXiv:2502.14321](https://arxiv.org/abs/2502.14321)

> Large language model-based multi-agent systems have recently gained significant attention due to their potential for complex, collaborative, and intelligent problem-solving capabilities.…

**Stored:** `multi-agent/beyond-self-talk-communication-centric-survey.tex`. concurrency search · found via `openalex`, `s2`.

#### SagaLLM: Context Management, Validation, and Transaction Guarantees for Multi-Agent LLM Planning

Edward Y. Chang, Long-Ling Geng. *Proceedings of the VLDB Endowment*, 2025-03-14. Cited by 73. [arXiv:2503.11951](https://arxiv.org/abs/2503.11951)

> This paper introduces SagaLLM, a structured multi-agent architecture designed to address four foundational limitations of current LLM-based planning systems: unreliable self-validation, context loss, lack of transactional safeguards, and insufficient inter-agent coordination.…

**Stored:** `multi-agent/sagallm-context-management-validation-transaction-guarantees.tex`. concurrency search · found via `fwd`, `s2`.

#### MegaAgent: A Large-Scale Autonomous LLM-based Multi-Agent System Without Predefined SOPs

Qian Wang, Tianyu Wang, Zhenheng Tang, Qinbin Li, Nuo Chen, Jingsheng Liang, Bingsheng He. *Annual Meeting of the Association for Computational Linguistics*, 2024-08-19. Cited by 72. [arXiv:2408.09955](https://arxiv.org/abs/2408.09955)

> LLM-based multi-agent systems (MAS) have shown promise in tackling complex tasks. However, existing solutions often suffer from limited agent coordination and heavy reliance on predefined Standard Operating Procedures (SOPs), which demand extensive human input.…

**Stored:** `multi-agent/megaagent-large-scale-autonomous-llm-based.tex`. concurrency search · found via `fwd`, `s2`.

#### MALT: Improving Reasoning with Multi-Agent LLM Training

S. Motwani, Chandler Smith, Rocktim Jyoti Das, Rafael Rafailov, Ivan Laptev, Philip H. S. Torr et al.. *arXiv preprint*, 2024-12-02. Cited by 71. [arXiv:2412.01928](https://arxiv.org/abs/2412.01928)

> Large Language Models (LLMs) often produce answers with a single chain-of-thought, which restricts their ability to explore reasoning paths or self-correct flawed outputs in complex tasks.…

**Stored:** `multi-agent/malt-improving-reasoning-multi-agent-llm.tex`. concurrency search · found via `arxiv`, `fwd`, `openalex`.

#### Assemble Your Crew: Automatic Multi-agent Communication Topology Design via Autoregressive Graph Generation

Shiyuan Li, Yixin Liu, Qingsong Wen, Chengqi Zhang, Shirui Pan. *AAAI Conference on Artificial Intelligence*, 2025-07-24. Cited by 58. [arXiv:2507.18224](https://arxiv.org/abs/2507.18224)

> Multi-agent systems (MAS) based on large language models (LLMs) have emerged as a powerful solution for dealing with complex problems across diverse domains. The effectiveness of MAS is critically dependent on its collaboration topology, which has become a focal point for automated design research.…

**Stored:** `multi-agent/assemble-your-crew-automatic-multi-agent.tex`. concurrency search · found via `arxiv`, `openalex`, `s2`.

#### LLM Agents for Smart City Management: Enhancing Decision Support Through Multi-Agent AI Systems

Anna V. Kalyuzhnaya, Sergey Mityagin, Elizaveta Lutsenko, Andrey Getmanov, Yaroslav Aksenkin, Kamil Fatkhiev et al.. *arXiv preprint*, 2025-01-24. Cited by 58. [doi:10.3390/smartcities8010019](https://doi.org/10.3390/smartcities8010019)

> This study investigates the implementation of LLM agents in smart city management, leveraging both the inherent language processing abilities of LLMs and the distributed problem solving capabilities of multi-agent systems for the improvement of urban decision making processes.…

concurrency search · found via `openalex`, `s2`.

#### Agents Under Siege: Breaking Pragmatic Multi-Agent LLM Systems with Optimized Prompt Attacks

Rana Muhammad Shahroz Khan, Zhen Tan, Sukwon Yun, Charles Flemming, Tianlong Chen. *Annual Meeting of the Association for Computational Linguistics*, 2025-03-31. Cited by 43. [arXiv:2504.00218](https://arxiv.org/abs/2504.00218)

> Most discussions about Large Language Model (LLM) safety have focused on single-agent settings but multi-agent LLM systems now create novel adversarial risks because their behavior depends on communication between agents and decentralized reasoning.…

**Stored:** `multi-agent/agents-under-siege-breaking-pragmatic-multi.tex`. concurrency search · found via `arxiv`, `s2`.

#### MAS-GPT: Training LLMs to Build LLM-based Multi-Agent Systems

Rui Ye, Shuo Tang, Rui Ge, Yaxin Du, Zhen-fei Yin, Siheng Chen, Jing Shao. *International Conference on Machine Learning*, 2025-03-05. Cited by 42. [arXiv:2503.03686](https://arxiv.org/abs/2503.03686)

> LLM-based multi-agent systems (MAS) have shown significant potential in tackling diverse tasks. However, to design effective MAS, existing approaches heavily rely on manual configurations or multiple calls of advanced LLMs, resulting in inadaptability and high inference costs.…

**Stored:** `multi-agent/mas-gpt-training-llms-build-llm.tex`. concurrency search · found via `fwd`, `s2`.

#### LLM Collaboration With Multi-Agent Reinforcement Learning

Shuo Liu, Zeyu Liang, Xueguang Lyu, Christopher Amato. *arXiv preprint*, 2025-08-06. Cited by 42. [arXiv:2508.04652](https://arxiv.org/abs/2508.04652)

> A large amount of work has been done in Multi-Agent Systems (MAS) for modeling and solving problems with multiple interacting agents. However, most LLMs are pretrained independently and not specifically optimized for coordination.…

**Stored:** `multi-agent/llm-collaboration-multi-agent-reinforcement-learning.tex`. concurrency search · found via `openalex`, `s2`.

#### Creativity in LLM-based Multi-Agent Systems: A Survey

Yi-Cheng Lin, Kangjie Chen, Zhe-Yan Li, Tzu-Heng Wu, Tzu-Hsuan Wu, Kuan-Yu Chen, Hung-yi Lee, Yun-Nung Chen. *Conference on Empirical Methods in Natural Language Processing*, 2025-05-27. Cited by 40. [arXiv:2505.21116](https://arxiv.org/abs/2505.21116)

> Large language model (LLM)-driven multi-agent systems (MAS) are transforming how humans and AIs collaboratively generate ideas and artifacts.…

**Stored:** `multi-agent/creativity-llm-based-multi-agent-systems.tex`. concurrency search · found via `fwd`, `openalex`, `s2`.

#### Understanding the Information Propagation Effects of Communication Topologies in LLM-based Multi-Agent Systems

Xu Shen, Yixin Liu, Yiwei Dai, Yili Wang, Rui Miao, Yue Tan, Shirui Pan, Xin Wang. *Conference on Empirical Methods in Natural Language Processing*, 2025-05-29. Cited by 40. [arXiv:2505.23352](https://arxiv.org/abs/2505.23352)

> The communication topology in large language model-based multi-agent systems fundamentally governs inter-agent collaboration patterns, critically shaping both the efficiency and effectiveness of collective decision-making.…

**Stored:** `multi-agent/understanding-information-propagation-effects-communication-topologies.tex`. concurrency search · found via `openalex`, `s2`.

- **OSC: Cognitive Orchestration through Dynamic Knowledge Alignment in Multi-Agent LLM Collaboration** — full entry in part 1, under *Ensembling and output fusion*. Stored: `ensembling/osc-cognitive-orchestration-through-dynamic-knowledge.tex`.

#### KVCOMM: Online Cross-context KV-cache Communication for Efficient LLM-based Multi-agent Systems

Hancheng Ye, Zhengqing Gao, Mingyuan Ma, Qinsi Wang, Yuzhe Fu, M. Chung et al.. *Neural Information Processing Systems*, 2025-10-14. Cited by 32. [arXiv:2510.12872](https://arxiv.org/abs/2510.12872)

> Multi-agent large language model (LLM) systems are increasingly adopted for complex language processing tasks that require communication and coordination among agents. However, these systems often suffer substantial overhead from repeated reprocessing of overlapping contexts across agents.…

**Stored:** `multi-agent/kvcomm-online-cross-context-kv-cache.tex`. concurrency search · found via `fwd`, `s2`.

#### AnyMAC: Cascading Flexible Multi-Agent Collaboration via Next-Agent Prediction

Song Wang, Zhen Tan, Zihan Chen, Shuang Zhou, Tianlong Chen, Jundong Li. *Conference on Empirical Methods in Natural Language Processing*, 2025-06-21. Cited by 26. [arXiv:2506.17784](https://arxiv.org/abs/2506.17784)

> Recent progress in large language model (LLM)-based multi-agent collaboration highlights the power of structured communication in enabling collective intelligence. However, existing methods largely rely on static or graph-based inter-agent topologies, lacking the potential adaptability and flexibility in communication.…

**Stored:** `multi-agent/anymac-cascading-flexible-multi-agent-collaboration.tex`. concurrency search · found via `openalex`, `s2`.

#### AgentA/B: Automated and Scalable Web A/BTesting with Interactive LLM Agents

Dakuo Wang, Ting-Yao Hsu, Yuxuan Lu, Limeng Cui, Yaochen Xie, William Headean et al.. *arXiv preprint*, 2025-04-13. Cited by 26. [arXiv:2504.09723](https://arxiv.org/abs/2504.09723)

> A/B testing experiment is a widely adopted method for evaluating UI/UX design decisions in modern web applications. Yet, traditional A/B testing remains constrained by its dependence on the large-scale and live traffic of human participants, and the long time of waiting for the testing result.…

**Stored:** `multi-agent/agenta-b-automated-scalable-web-btesting.tex`. concurrency search · found via `openalex`, `s2`.

#### Collaborating Action by Action: A Multi-agent LLM Framework for Embodied Reasoning

Isadora White, Kolby Nottingham, Ayush Maniar, Max Robinson, H. Lillemark, M. Maheshwari, Lianhui Qin, Prithviraj Ammanabrolu. *arXiv preprint*, 2025-04-24. Cited by 25. [arXiv:2504.17950](https://arxiv.org/abs/2504.17950)

> Collaboration is ubiquitous and essential in day-to-day life -- from exchanging ideas, to delegating tasks, to generating plans together. This work studies how LLMs can adaptively collaborate to perform complex embodied reasoning tasks.…

**Stored:** `multi-agent/collaborating-action-by-action-multi-agent.tex`. concurrency search · found via `fwd`, `s2`.

#### TAMAS: Benchmarking Adversarial Risks in Multi-Agent LLM Systems

Ishan Kavathekar, Hemang Jain, Ameya Rathod, P. Kumaraguru, Tanuja Ganu. *Annual Meeting of the Association for Computational Linguistics*, 2025-11-07. Cited by 22. [arXiv:2511.05269](https://arxiv.org/abs/2511.05269)

> Large Language Models (LLMs) have demonstrated strong capabilities as autonomous agents through tool use, planning, and decision-making abilities, leading to their widespread adoption across diverse tasks. As task complexity grows, multi-agent LLM systems are increasingly used to solve problems collaboratively.…

**Stored:** `multi-agent/tamas-benchmarking-adversarial-risks-multi-agent.tex`. concurrency search · found via `arxiv`, `fwd`, `openalex`, `s2`.

#### Seven security challenges in cross-domain multi-agent LLM systems

Ronny Ko, Jiseong Jeong, Shuyuan Zheng, Chuan Xiao, Tae-Wan Kim, Makoto Onizuka, Won-Yong Shin. *npj Artificial Intelligence*, 2025-05-28. Cited by 21. [arXiv:2505.23847](https://arxiv.org/abs/2505.23847)

> Large language models (LLMs) are rapidly evolving into autonomous agents that cooperate across organizational boundaries, enabling joint disaster response, supply-chain optimization, and other tasks that demand decentralized expertise without surrendering data ownership.…

**Stored:** `multi-agent/seven-security-challenges-cross-domain-multi.tex`. concurrency search · found via `arxiv`, `openalex`, `s2`.

#### Intrinsic Memory Agents: Heterogeneous Multi-Agent LLM Systems through Structured Contextual Memory

Sizhe Yuen, Francisco Gomez Medina, Ting Su, Yali Du, A. Sobey. *arXiv preprint*, 2025-08-12. Cited by 14. [arXiv:2508.08997](https://arxiv.org/abs/2508.08997)

> Multi-agent systems built on Large Language Models (LLMs) show exceptional promise for complex collaborative problem-solving, yet they face fundamental challenges stemming from context window limitations that impair memory consistency, role adherence, and procedural integrity.…

**Stored:** `multi-agent/intrinsic-memory-agents-heterogeneous-multi-agent.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### Towards LLM-Based Failure Localization in Production-Scale Networks

Chenxu Wang, Xumiao Zhang, Runwei Lu, Xianshang Lin, Xuan Zeng, Xinlei Zhang et al.. *arXiv preprint*, 2025-08-27. Cited by 13. [doi:10.1145/3718958.3750505](https://doi.org/10.1145/3718958.3750505)

> Root causing and failure localization are critical to maintain reliability in cloud network operations.…

concurrency search · found via `fwd`, `openalex`.

#### AgentLeak: A Benchmark for Internal-Channel Privacy Leakage in Multi-Agent LLM Systems

Faouzi El Yagoubi, Godwin Badu-Marfo, Ranwa Al Mallah. *IEEE Access*, 2026-02-12. Cited by 12. [arXiv:2602.11510](https://arxiv.org/abs/2602.11510)

> Multi-agent Large Language Model (LLM) systems create privacy risks that current output-only benchmarks cannot measure. When agents coordinate on tasks, sensitive data may pass through inter-agent messages, shared memory, and tool arguments, all pathways that final-output audits typically do not inspect.…

**Stored:** `multi-agent/agentleak-benchmark-internal-channel-privacy-leakage.tex`. concurrency search · found via `arxiv`, `openalex`, `s2`.

#### CONSENSAGENT: Towards Efficient and Effective Consensus in Multi-Agent LLM Interactions Through Sycophancy Mitigation

Priya Pitre, Naren Ramakrishnan, Xuan Wang. *arXiv preprint*, 2025-01-01. Cited by 9. [doi:10.18653/v1/2025.findings-acl.1141](https://doi.org/10.18653/v1/2025.findings-acl.1141)

> Multi-agent large language model (LLM) systems have shown remarkable performance in tasks such as reasoning, planning, and decisionmaking.However, their applicability is limited by challenges such as high computational costs and robustness issues.In this work, we identify and systematically evaluate a critical yet overlooked challenge: sycophancy, where agents reinforce each other's responses instead of critically engaging with the debate.This behavior inflates computational costs by requiring additional debate rounds to reach consensus, limiting the efficiency of multi-agent LLM systems.Through experiments on six benchmark reasoning datasets across three models, we analyze the impact of sycophancy and its role in reducing the reliability of multi-agent debate.Motivated by our findings, we propose CONSENSAGENT, a novel framework that dynamically refines prompts based on agent interactions to mitigate sycophancy.CONSEN-SAGENT improves accuracy of the debate while maintaining efficiency.It significantly outperforms both single-agent and multi-agent baselines, achieving state-of-the-art results across all benchmark datasets.Our findings highlight the crucial role of structured prompt optimization in multi-agent setups and establish a foundation for more reliable, efficient multi-agent LLM systems in real-world applications.1

concurrency search · found via `openalex`, `s2`.

#### AgentBalance: Backbone-then-Topology Design for Cost-Effective Multi-Agent Systems under Budget Constraints

Shuowei Cai, Yansong NING, Hao Liu. *arXiv preprint*, 2025-12-12. Cited by 3. [arXiv:2512.11426](https://arxiv.org/abs/2512.11426)

> Large Language Model (LLM)-based multi-agent systems (MAS) are becoming indispensable building blocks for web-scale applications such as web search, social network analytics, and online customer support, where cost-effectiveness is increasingly the primary constraint for large-scale deployment.…

**Stored:** `multi-agent/agentbalance-backbone-then-topology-design-cost.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### DarkForest: Less Talk, Higher Accuracy for Multi-Agent LLMs

Yi Li, Song-Tao Wei, Dongming Jiang, Zhichun Guo, Qiannan Li, Bingzhe Li. *arXiv preprint*, 2026-05-24. Cited by 0. [arXiv:2605.25188](https://arxiv.org/abs/2605.25188)

> Multi-agent LLM systems improve reasoning by combining outputs from multiple agents, but interaction-heavy methods can introduce error propagation and high communication overhead.…

**Stored:** `multi-agent/darkforest-less-talk-higher-accuracy-multi.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

### Parallel execution of agent work

Parallel tool and function calling, asynchronous agent loops, and dependency graphs over agent tasks — the closest literature to drome's [execution model](/context/execution-model.md).

- **An LLM Compiler for Parallel Function Calling** — full entry in part 3, under *Multi-agent execution and failure*. Stored: `multi-agent/llmcompiler.tex`.

#### Skeleton-of-Thought: Prompting LLMs for Efficient Parallel Generation

Xuefei Ning, Zinan Lin, Zixuan Zhou, Zifu Wang, Huazhong Yang, Yu Wang. *arXiv preprint*, 2023-07-28. Cited by 126. [arXiv:2307.15337](https://arxiv.org/abs/2307.15337)

> This work aims at decreasing the end-to-end generation latency of large language models (LLMs). One of the major causes of the high generation latency is the sequential decoding approach adopted by almost all state-of-the-art LLMs.…

**Stored:** `execution-parallelism/skeleton-thought-prompting-llms-efficient-parallel.tex`. concurrency search · found via `openalex`, `s2`.

#### MARFT: Multi-Agent Reinforcement Fine-Tuning

Junwei Liao, Muning Wen, Jun Wang, Weinan Zhang. *arXiv preprint*, 2025-04-21. Cited by 45. [arXiv:2504.16129](https://arxiv.org/abs/2504.16129)

> Large Language Model (LLM)-based Multi-Agent Systems (LaMAS) have demonstrated strong capabilities on complex agentic tasks requiring multifaceted reasoning and collaboration, from high-quality presentation generation to scientific research.…

**Stored:** `execution-parallelism/marft-multi-agent-reinforcement-fine-tuning.tex`. concurrency search · found via `arxiv`, `fwd`.

#### LEGOMem: Modular Procedural Memory for Multi-agent LLM Systems for Workflow Automation

Dongge Han, Camille Couturier, Daniel Madrigal Diaz, Xuchao Zhang, Victor Rühle, Saravan Rajmohan. *Proceedings of the 25th International Conference on Autonomous Agents and Multiagent Systems*, 2025-10-06. Cited by 32. [arXiv:2510.04851](https://arxiv.org/abs/2510.04851)

> We introduce LEGOMem, a modular procedural memory framework for multi-agent large language model (LLM) systems in workflow automation. LEGOMem decomposes past task trajectories into reusable memory units and flexibly allocates them across orchestrators and task agents to support planning and execution.…

**Stored:** `execution-parallelism/legomem-modular-procedural-memory-multi-agent.tex`. concurrency search · found via `fwd`, `s2`.

#### An LLM-Tool Compiler for Fused Parallel Function Calling

Simranjit Singh, Andreas Karatzas, Michael Fore, Iraklis Anagnostopoulos, Dimitrios Stamoulis. *arXiv preprint*, 2024-05-07. Cited by 18. [arXiv:2405.17438](https://arxiv.org/abs/2405.17438)

> State-of-the-art sequential reasoning in Large Language Models (LLMs) has expanded the capabilities of Copilots beyond conversational tasks to complex function calling, managing thousands of API calls.…

**Stored:** `execution-parallelism/llm-tool-compiler-fused-parallel-function.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### FusionLLM: A Decentralized LLM Training System on Geo-distributed GPUs with Adaptive Compression

Zhenheng Tang, Xueze Kang, Yiming Yin, Xinglin Pan, Yuxin Wang, Xin He et al.. *arXiv preprint*, 2024-10-16. Cited by 15. [arXiv:2410.12707](https://arxiv.org/abs/2410.12707)

> To alleviate hardware scarcity in training large deep neural networks (DNNs), particularly large language models (LLMs), we present FusionLLM, a decentralized training system designed and implemented for training DNNs using geo-distributed GPUs across different computing clusters or individual devices.…

**Stored:** `execution-parallelism/fusionllm-decentralized-llm-training-system-geo.tex`. concurrency search · found via `openalex`, `s2`.

#### Improving Small-Scale Large Language Models Function Calling for Reasoning Tasks

Graziano A. Manduzio, F. Galatolo, M. G. Cimino, E. P. Scilingo, Lorenzo Cominelli. *arXiv preprint*, 2024-10-24. Cited by 14. [arXiv:2410.18890](https://arxiv.org/abs/2410.18890)

> Recent advancements in Large Language Models (LLMs) have demonstrated exceptional capabilities in natural language understanding and generation. While these models excel in general complex reasoning tasks, they still face challenges in mathematical problem-solving and logical reasoning.…

**Stored:** `execution-parallelism/improving-small-scale-large-language-models.tex`. concurrency search · found via `fwd`, `s2`.

#### Scaling Graph Chain-of-Thought Reasoning: A Multi-Agent Framework with Efficient LLM Serving

Chengying Huan, Ziheng Meng, Yongchao Liu, Zhengyi Yang, Yun Zhu, Yue Yun et al.. *arXiv preprint*, 2025-11-03. Cited by 8. [arXiv:2511.01633](https://arxiv.org/abs/2511.01633)

> Graph Chain-of-Thought (Graph-CoT) enables large language models (LLMs) to perform step-by-step reasoning over graph-structured knowledge, but existing pipelines suffer from low accuracy, excessive token usage, high latency, and low throughput due to single-agent monolithic prompts, repeated context re-encoding, and inefficient serving execution.…

**Stored:** `execution-parallelism/scaling-graph-chain-thought-reasoning-multi.tex`. concurrency search · found via `fwd`, `s2`.

#### Collaborative Speculative Inference for Efficient LLM Inference Serving

Luyao Gao, Jianchun Liu, Hong-Ze Xu, Xi-Chong Zhang, Yun-Ming Liao, Liusheng Huang. *arXiv preprint*, 2025-03-13. Cited by 8. [arXiv:2503.10325](https://arxiv.org/abs/2503.10325)

> Speculative inference is a promising paradigm employing small speculative models (SSMs) as drafters to generate draft tokens, which are subsequently verified in parallel by the target large language model (LLM).…

**Stored:** `execution-parallelism/collaborative-speculative-inference-efficient-llm-inference.tex`. concurrency search · found via `fwd`, `s2`.

#### BMW Agents - A Framework For Task Automation Through Multi-Agent Collaboration

N. Crawford, Edward B. Duffy, I. Evazzade, Torsten Foehr, Gregory Robbins, D. K. Saha, Jiya Varma, M. Ziółkowski. *arXiv preprint*, 2024-06-28. Cited by 4. [arXiv:2406.20041](https://arxiv.org/abs/2406.20041)

> Autonomous agents driven by Large Language Models (LLMs) offer enormous potential for automation. Early proof of this technology can be found in various demonstrations of agents solving complex tasks, interacting with external systems to augment their knowledge, and triggering actions.…

**Stored:** `execution-parallelism/bmw-agents-framework-task-automation-through.tex`. concurrency search · found via `fwd`, `openalex`.

#### Harmonizing Real-Time Constraints and Long-Horizon Reasoning: An Asynchronous Agentic Framework for Dynamic Scheduling

Shijie Cao, Yuan Yuan, Jing Liu. *arXiv preprint*, 2026-05-28. Cited by 0. [arXiv:2605.29262](https://arxiv.org/abs/2605.29262)

> The Dynamic Flexible Job Shop Scheduling Problem (DFJSP) necessitates a trade-off between instant reaction to stochastic disturbances and global optimization of production goals.…

**Stored:** `execution-parallelism/harmonizing-real-time-constraints-long-horizon.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### FlashEvolve: Accelerating Agent Self-Evolution with Asynchronous Stage Orchestration

Zhengding Hu, Ming Lu, Zhen Wang, Jixuan Ruan, Chang Chen, Zaifeng Pan et al.. *arXiv preprint*, 2026-05-08. Cited by 0. [arXiv:2605.08520](https://arxiv.org/abs/2605.08520)

> LLM-based evolution has emerged as a promising way to improve agents by refining non-parametric artifacts, but its wall-clock cost remains a major bottleneck. We identify that this cost comes from synchronized stage execution and imbalance inside each LLM-heavy stage.…

**Stored:** `execution-parallelism/flashevolve-accelerating-agent-self-evolution-asynchronous.tex`. concurrency search · found via `fwd`, `s2`.

#### SpecBox: Speculative Sandbox Scheduling for Efficient LLM Agent Serving

Yihui Zhang, Tianyu Wo, Jinghao Wang, Xiaoyang Sun, Menghao Zhang, Cangzhou Yuan et al.. *arXiv preprint*, 2026-07-27. Cited by 0. [arXiv:2607.23933](https://arxiv.org/abs/2607.23933)

> As LLM agents increasingly rely on the Model Context Protocol (MCP) to invoke isolated external sandboxes, disaggregated sandbox deployment introduces a fundamental tension between resource utilization and interactive tail latency.…

**Stored:** `execution-parallelism/specbox-speculative-sandbox-scheduling-efficient-llm.tex`. concurrency search · found via `fwd`, `s2`.

#### Decoupled Intelligence: A Multi-Agent LLM Framework for Controllable Traffic Scenario Generation in SUMO

Shuyang Li, Ruimin Ke. *arXiv preprint*, 2026-05-26. Cited by 0. [arXiv:2605.27685](https://arxiv.org/abs/2605.27685)

> The integration of Large Language Models (LLMs) with microscopic traffic simulation offers a promising path toward autonomous urban planning and intelligent transportation analysis.…

**Stored:** `execution-parallelism/decoupled-intelligence-multi-agent-llm-framework.tex`. concurrency search · found via `fwd`, `s2`.

#### Dependency-Aware Parallel Function Calling for Large Language Models

Kejian Xu, Qian Long, Zhenyu Zhang, Hua Chai, Haonan Duan. *arXiv preprint*, 2026-06-01. Cited by 0. [doi:10.1109/caibda70336.2026.11621734](https://doi.org/10.1109/caibda70336.2026.11621734)

> _No abstract available._

concurrency search · found via `fwd`, `s2`.

#### MixLoRA: An Efficient Multi-Tenant Framework for Concurrently Serving Diverse LoRA Models in Large Language Models

Ronghuai Chen, Ce Yu, Hao Fu, Xiaoteng Hu, Bin Yang. *arXiv preprint*, 2025-09-08. Cited by 0. [doi:10.1145/3754598.3754605](https://doi.org/10.1145/3754598.3754605)

> The rapid advancement of large language models (LLMs) has driven the widespread adoption of Low-Rank Adaptation (LoRA) for efficient fine-tuning.…

concurrency search · found via `fwd`, `s2`.

#### Toward Scalable LLM-Based Multi-Agent Collaboration: A Dynamic Task Graph Approach with Asynchronous Parallel Execution

Junwei Yu, Yepeng Ding, Jiani Dai, Junjun Zheng, Jingchi Wu, Hiroyuki Satō. *arXiv preprint*, 2026-06-04. Cited by 0. [doi:10.3390/electronics15112475](https://doi.org/10.3390/electronics15112475)

> Deploying Large Language Models (LLMs) in collaborative multi-agent settings represents a promising frontier for complex AI problem-solving, yet the field lacks systematic mechanisms to manage the inherent coordination overhead and resource contention that arise at scale.…

concurrency search · found via `fwd`, `s2`.

#### Parallelizing LLM Agent Execution with Contrastive Task Allocation

Yuyang Peng, Yanling Xu, Shuyi Wang, Xiaofei Liao, Qinbin Li. *arXiv preprint*, 2026-08-06. Cited by 0. [doi:10.1145/3770855.3817872](https://doi.org/10.1145/3770855.3817872)

> _No abstract available._

concurrency search · found via `fwd`, `s2`.

#### MacroCarbon: A CVaR-Constrained Grid Resource Broker for Agentic LLM DAG Workflows on Geo-Distributed Heterogeneous Computing Grids

Hemant P, Afreen Arif. *arXiv preprint*, 2026-07-30. Cited by 0. [doi:10.1007/s10723-026-09844-7](https://doi.org/10.1007/s10723-026-09844-7)

> _No abstract available._

concurrency search · found via `fwd`, `s2`.

#### ClaimPilot: An Open Multi-Agent Pipeline for Veterinary Insurance Claims Adjudication

Minh Long Hoang, Nagarajan Shunmugam. *arXiv preprint*, 2026-08-29. Cited by 0. [doi:10.3390/fi18090465](https://doi.org/10.3390/fi18090465)

> Large language models (LLMs) are increasingly being deployed as multi-agent systems (MASs), yet limited evidence exists on when such architectures are warranted and how reliably they perform in decision-critical workflows.…

concurrency search · found via `fwd`, `s2`.

### Parallel test-time compute

Repeated sampling, best-of-n and parallel search: spending inference compute in width rather than depth.

- **Scaling LLM Test-Time Compute Optimally can be More Effective than Scaling Model Parameters** — full entry in part 2, under *Test-time compute scaling*. Stored: `test-time-compute/scaling-llm-test-time-compute-optimally.tex`.

- **Large Language Monkeys: Scaling Inference Compute with Repeated Sampling** — full entry in part 2, under *Test-time compute scaling*. Stored: `test-time-compute/large-language-monkeys-scaling-inference-compute.tex`.

#### Scaling up Test-Time Compute with Latent Reasoning: A Recurrent Depth Approach

Jonas Geiping, Sean McLeish, Neel Jain, John Kirchenbauer, Siddharth Singh, Brian R. Bartoldson et al.. *Neural Information Processing Systems*, 2025-02-07. Cited by 356. [arXiv:2502.05171](https://arxiv.org/abs/2502.05171)

> We study a novel language model architecture that is capable of scaling test-time computation by implicitly reasoning in latent space. Our model works by iterating a recurrent block, thereby unrolling to arbitrary depth at test-time.…

**Stored:** `test-time-compute/scaling-up-test-time-compute-latent.tex`. concurrency search · found via `arxiv`, `s2`.

#### Inference-Time Scaling for Generalist Reward Modeling

Zijun Liu, Peiyi Wang, Runxin Xu, Shirong Ma, Chong Ruan, Peng Li, Yang Liu, Yu Wu. *arXiv preprint*, 2025-04-03. Cited by 246. [arXiv:2504.02495](https://arxiv.org/abs/2504.02495)

> Reinforcement learning (RL) has been widely adopted in post-training for large language models (LLMs) at scale. Recently, the incentivization of reasoning capabilities in LLMs from RL indicates that $\textit{proper learning methods could enable effective inference-time scalability}$.…

**Stored:** `test-time-compute/inference-time-scaling-generalist-reward-modeling.tex`. concurrency search · found via `fwd`, `s2`.

#### ZebraLogic: On the Scaling Limits of LLMs for Logical Reasoning

Bill Yuchen Lin, Ronan Le Bras, Kyle Richardson, Ashish Sabharwal, Radha Poovendran, Peter Clark, Yejin Choi. *International Conference on Machine Learning*, 2025-02-03. Cited by 210. [arXiv:2502.01100](https://arxiv.org/abs/2502.01100)

> We investigate the logical reasoning capabilities of large language models (LLMs) and their scalability in complex non-monotonic reasoning.…

**Stored:** `test-time-compute/zebralogic-scaling-limits-llms-logical-reasoning.tex`. concurrency search · found via `arxiv`, `s2`.

#### Scalable Best-of-N Selection for Large Language Models via Self-Certainty

Zhewei Kang, Xuandong Zhao, D. Song. *Neural Information Processing Systems*, 2025-02-25. Cited by 197. [arXiv:2502.18581](https://arxiv.org/abs/2502.18581)

> Best-of-N selection is a key technique for improving the reasoning performance of Large Language Models (LLMs) through increased test-time computation. Current state-of-the-art methods often employ computationally intensive reward models for response evaluation and selection.…

**Stored:** `test-time-compute/scalable-best-n-selection-large-language.tex`. concurrency search · found via `fwd`, `s2`.

#### SANA 1.5: Efficient Scaling of Training-Time and Inference-Time Compute in Linear Diffusion Transformer

Enze Xie, Junsong Chen, Yuyang Zhao, Jincheng Yu, Ligeng Zhu, Yujun Lin et al.. *International Conference on Machine Learning*, 2025-01-30. Cited by 176. [arXiv:2501.18427](https://arxiv.org/abs/2501.18427)

> This paper presents SANA-1.5, a linear Diffusion Transformer for efficient scaling in text-to-image generation.…

**Stored:** `test-time-compute/sana-1-5-efficient-scaling-training.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### Towards Thinking-Optimal Scaling of Test-Time Compute for LLM Reasoning

Wenkai Yang, Shuming Ma, Yankai Lin, F. Wei. *Neural Information Processing Systems*, 2025-02-25. Cited by 138. [arXiv:2502.18080](https://arxiv.org/abs/2502.18080)

> Recent studies have shown that making a model spend more time thinking through longer Chain of Thoughts (CoTs) enables it to gain significant improvements in complex reasoning tasks.…

**Stored:** `test-time-compute/towards-thinking-optimal-scaling-test-time.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### BoNBoN Alignment for Large Language Models and the Sweetness of Best-of-n Sampling

Lin Gui, Cristina Garbacea, Victor Veitch. *Neural Information Processing Systems*, 2024-06-02. Cited by 134. [arXiv:2406.00832](https://arxiv.org/abs/2406.00832)

> This paper concerns the problem of aligning samples from large language models to human preferences using best-of-$n$ sampling, where we draw $n$ samples, rank them, and return the best one. We consider two fundamental problems.…

**Stored:** `test-time-compute/bonbon-alignment-large-language-models-sweetness.tex`. concurrency search · found via `arxiv`, `s2`.

#### Forest-of-Thought: Scaling Test-Time Compute for Enhancing LLM Reasoning

Zhenni Bi, Kai Han, Chuanjian Liu, Yehui Tang, Yunhe Wang. *International Conference on Machine Learning*, 2024-12-12. Cited by 130. [arXiv:2412.09078](https://arxiv.org/abs/2412.09078)

> Large Language Models (LLMs) have demonstrated remarkable abilities across various language tasks, but solving complex reasoning problems remains a significant challenge.…

**Stored:** `test-time-compute/forest-thought-scaling-test-time-compute.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### A Survey of Frontiers in LLM Reasoning: Inference Scaling, Learning to Reason, and Agentic Systems

Zi-Xuan Ke, Fangkai Jiao, Yifei Ming, Xuan-Phi Nguyen, Austin Xu, Do Xuan Long et al.. *Trans. Mach. Learn. Res.*, 2025-04-12. Cited by 123. [arXiv:2504.09037](https://arxiv.org/abs/2504.09037)

> Reasoning is a fundamental cognitive process that enables logical inference, problem-solving, and decision-making. With the rapid advancement of large language models (LLMs), reasoning has emerged as a key capability that distinguishes advanced AI systems from conventional models that empower chatbots.…

**Stored:** `test-time-compute/survey-frontiers-llm-reasoning-inference-scaling.tex`. concurrency search · found via `openalex`, `s2`.

#### Is Best-of-N the Best of Them? Coverage, Scaling, and Optimality in Inference-Time Alignment

Audrey Huang, Adam Block, Qinghua Liu, Nan Jiang, Dylan J. Foster, Akshay Krishnamurthy. *International Conference on Machine Learning*, 2025-03-27. Cited by 97. [arXiv:2503.21878](https://arxiv.org/abs/2503.21878)

> Inference-time computation offers a powerful axis for scaling the performance of language models. However, naively increasing computation in techniques like Best-of-N sampling can lead to performance degradation due to reward hacking.…

**Stored:** `test-time-compute/best-n-best-them-coverage-scaling.tex`. concurrency search · found via `arxiv`, `s2`.

#### GenPRM: Scaling Test-Time Compute of Process Reward Models via Generative Reasoning

Jian Zhao, Runze Liu, Kaiyan Zhang, Zhimu Zhou, Junqi Gao, Dong Li et al.. *AAAI Conference on Artificial Intelligence*, 2025-04-01. Cited by 93. [arXiv:2504.00891](https://arxiv.org/abs/2504.00891)

> Recent advancements in Large Language Models (LLMs) have shown that it is promising to utilize Process Reward Models (PRMs) as verifiers to enhance the performance of LLMs.…

**Stored:** `test-time-compute/genprm-scaling-test-time-compute-process.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### Advancing Language Model Reasoning through Reinforcement Learning and Inference Scaling

Zhenyu Hou, Xin Lv, Rui Lu, Jiajie Zhang, Yujiang Li, Zijun Yao et al.. *International Conference on Machine Learning*, 2025-01-20. Cited by 86. [arXiv:2501.11651](https://arxiv.org/abs/2501.11651)

> Large language models (LLMs) have demonstrated remarkable capabilities in complex reasoning tasks. However, existing approaches mainly rely on imitation learning and struggle to achieve effective test-time scaling.…

**Stored:** `test-time-compute/advancing-language-model-reasoning-through-reinforcement.tex`. concurrency search · found via `fwd`, `s2`.

#### Inference-Aware Fine-Tuning for Best-of-N Sampling in Large Language Models

Yinlam Chow, Guy Tennenholtz, Izzeddin Gur, Vincent Zhuang, Bo Dai, Sridhar Thiagarajan et al.. *International Conference on Learning Representations*, 2024-12-18. Cited by 85. [arXiv:2412.15287](https://arxiv.org/abs/2412.15287)

> Recent studies have indicated that effectively utilizing inference-time compute is crucial for attaining better performance from large language models (LLMs).…

**Stored:** `test-time-compute/inference-aware-fine-tuning-best-n.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### BOND: Aligning LLMs with Best-of-N Distillation

Pier Giuseppe Sessa, Robert Dadashi, L'eonard Hussenot, Johan Ferret, Nino Vieillard, Alexandre Ram'e et al.. *International Conference on Learning Representations*, 2024-07-19. Cited by 75. [arXiv:2407.14622](https://arxiv.org/abs/2407.14622)

> Reinforcement learning from human feedback (RLHF) is a key driver of quality and safety in state-of-the-art large language models. Yet, a surprisingly simple and strong inference-time strategy is Best-of-N sampling that selects the best generation among N candidates.…

**Stored:** `test-time-compute/bond-aligning-llms-best-n-distillation.tex`. concurrency search · found via `arxiv`, `s2`.

#### Autellix: An Efficient Serving Engine for LLM Agents as General Programs

Michael Luo, Xiaoxiang Shi, Colin Cai, Tianjun Zhang, Justin Wong, Yichuan Wang et al.. *arXiv preprint*, 2025-02-19. Cited by 72. [arXiv:2502.13965](https://arxiv.org/abs/2502.13965)

> Large language model (LLM) applications are evolving beyond simple chatbots into dynamic, general-purpose agentic programs, which scale LLM calls and output tokens to help AI agents reason, explore, and solve complex tasks.…

**Stored:** `test-time-compute/autellix-efficient-serving-engine-llm-agents.tex`. concurrency search · found via `fwd`, `s2`.

- **Wider or Deeper? Scaling LLM Inference-Time Compute with Adaptive Branching Tree Search** — full entry in part 3, under *Fugu — an LLM that orchestrates other LLMs*. Stored: `fugu/papers/ab-mcts-wider-or-deeper.tex`.

#### TreeBoN: Enhancing Inference-Time Alignment with Speculative Tree-Search and Best-of-N Sampling

Jiahao Qiu, Yifu Lu, Yifan Zeng, Jiacheng Guo, Jiayi Geng, Huazheng Wang et al.. *Conference on Empirical Methods in Natural Language Processing*, 2024-10-18. Cited by 62. [arXiv:2410.16033](https://arxiv.org/abs/2410.16033)

> Inference-time alignment enhances the performance of large language models without requiring additional training or fine-tuning but presents challenges due to balancing computational efficiency with high-quality output.…

**Stored:** `test-time-compute/treebon-enhancing-inference-time-alignment-speculative.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### Multi-Agent Verification: Scaling Test-Time Compute with Multiple Verifiers

Shalev Lifshitz, Sheila A. McIlraith, Yilun Du. *arXiv preprint*, 2025-02-27. Cited by 55. [arXiv:2502.20379](https://arxiv.org/abs/2502.20379)

> By utilizing more computational resources at test-time, large language models (LLMs) can improve without additional training. One common strategy uses verifiers to evaluate candidate outputs. In this work, we propose a novel scaling dimension for test-time compute: scaling the number of verifiers.…

**Stored:** `test-time-compute/multi-agent-verification-scaling-test-time.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### Sample, Scrutinize and Scale: Effective Inference-Time Search by Scaling Verification

Eric Zhao, Pranjal Awasthi, Sreenivas Gollapudi. *International Conference on Machine Learning*, 2025-02-03. Cited by 51. [arXiv:2502.01839](https://arxiv.org/abs/2502.01839)

> Sampling-based search, a simple paradigm for utilizing test-time compute, involves generating multiple candidate responses and selecting the best one -- typically by having models self-verify each response for correctness. In this paper, we study the scaling trends governing sampling-based search.…

**Stored:** `test-time-compute/sample-scrutinize-scale-effective-inference-time.tex`. concurrency search · found via `fwd`, `s2`.

#### Scaling Test-time Compute for LLM Agents

King Zhu, Hanhao Li, Siwei Wu, Tianshun Xing, Dehua Ma, Xiangru Tang et al.. *arXiv preprint*, 2025-06-15. Cited by 47. [arXiv:2506.12928](https://arxiv.org/abs/2506.12928)

> Scaling test time compute has shown remarkable success in improving the reasoning abilities of large language models (LLMs). In this work, we conduct the first systematic exploration of applying test-time scaling methods to language agents and investigate the extent to which it improves their effectiveness.…

**Stored:** `test-time-compute/scaling-test-time-compute-llm-agents.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### Evaluation of Best-of-N Sampling Strategies for Language Model Alignment

Yuki Ichihara, Yuu Jinnai, Tetsuro Morimura, Kaito Ariu, Kenshi Abe, Mitsuki Sakamoto, Eiji Uchibe. *Trans. Mach. Learn. Res.*, 2025-02-18. Cited by 39. [arXiv:2502.12668](https://arxiv.org/abs/2502.12668)

> Best-of-N (BoN) sampling with a reward model has been shown to be an effective strategy for aligning Large Language Models (LLMs) with human preferences at the time of decoding. BoN sampling is susceptible to a problem known as reward hacking.…

**Stored:** `test-time-compute/evaluation-best-n-sampling-strategies-language.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### ParaThinker: Native Parallel Thinking as a New Paradigm to Scale LLM Test-time Compute

Hao Wen, Yifan Su, Feifei Zhang, Yunxin Liu, Yunhao Liu, Ya-Qin Zhang, Yuanchun Li. *arXiv preprint*, 2025-08-30. Cited by 38. [arXiv:2509.04475](https://arxiv.org/abs/2509.04475)

> Recent advances in Large Language Models (LLMs) have been driven by test-time compute scaling - a strategy that improves reasoning by generating longer, sequential thought processes.…

**Stored:** `test-time-compute/parathinker-native-parallel-thinking-as-new.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### Rethinking Fine-Tuning when Scaling Test-Time Compute: Limiting Confidence Improves Mathematical Reasoning

Feng Chen, Allan Raventos, Nan Cheng, Surya Ganguli, Shaul Druckmann. *Neural Information Processing Systems*, 2025-02-11. Cited by 35. [arXiv:2502.07154](https://arxiv.org/abs/2502.07154)

> Recent progress in large language models (LLMs) highlights the power of scaling test-time compute to achieve strong performance on complex tasks, such as mathematical reasoning and code generation.…

**Stored:** `test-time-compute/rethinking-fine-tuning-when-scaling-test.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### ScaleRTL: Scaling LLMs with Reasoning Data and Test-Time Compute for Accurate RTL Code Generation

Chenhui Deng, Yun-Da Tsai, Guan-Ting Liu, Zhongzhi Yu, Haoxing Ren. *Workshop on Machine Learning for CAD*, 2025-06-05. Cited by 32. [arXiv:2506.05566](https://arxiv.org/abs/2506.05566)

> Recent advances in large language models (LLMs) have enabled near-human performance on software coding benchmarks, but their effectiveness in RTL code generation remains limited due to the scarcity of high-quality training data.…

**Stored:** `test-time-compute/scalertl-scaling-llms-reasoning-data-test.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### Regularized Best-of-N Sampling with Minimum Bayes Risk Objective for Language Model Alignment

Yuu Jinnai, Tetsuro Morimura, Kaito Ariu, Kenshi Abe. *North American Chapter of the Association for Computational Linguistics*, 2024-04-01. Cited by 27. [arXiv:2404.01054](https://arxiv.org/abs/2404.01054)

> Best-of-N (BoN) sampling with a reward model has been shown to be an effective strategy for aligning Large Language Models (LLMs) to human preferences at the time of decoding.…

**Stored:** `test-time-compute/regularized-best-n-sampling-minimum-bayes.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

- **Do We Truly Need So Many Samples? Multi-LLM Repeated Sampling Efficiently Scales Test-Time Compute** — full entry in part 1, under *Ensembling and output fusion*. Stored: `test-time-compute/do-we-truly-need-so-many.tex`.

#### M1: Towards Scalable Test-Time Compute with Mamba Reasoning Models

Junxiong Wang, Wen-Ding Li, Daniele Paliotta, Daniel Ritter, Alexander M. Rush, Tri Dao. *arXiv preprint*, 2025-04-14. Cited by 21. [arXiv:2504.10449](https://arxiv.org/abs/2504.10449)

> Effective reasoning is crucial to solving complex mathematical problems. Recent large language models (LLMs) have boosted performance by scaling test-time computation through long chain-of-thought reasoning.…

**Stored:** `test-time-compute/m1-towards-scalable-test-time-compute.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### AgentTTS: Large Language Model Agent for Test-time Compute-optimal Scaling Strategy in Complex Tasks

Fali Wang, Hui Liu, Zhenwei Dai, Jingying Zeng, Zhiwei Zhang, Zongyu Wu et al.. *Neural Information Processing Systems*, 2025-07-26. Cited by 16. [arXiv:2508.00890](https://arxiv.org/abs/2508.00890)

> Test-time scaling (TTS) enhances the performance of large language models (LLMs) by allocating additional compute resources during inference.…

**Stored:** `test-time-compute/agenttts-large-language-model-agent-test.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### Optimizing Sequential Multi-Step Tasks with Parallel LLM Agents

Enhao Zhang, E. Zhu, Gagan Bansal, Adam Fourney, Hussein Mozannar, Jack Gerrits. *arXiv preprint*, 2025-07-11. Cited by 13. [arXiv:2507.08944](https://arxiv.org/abs/2507.08944)

> Large language model (LLM)-based multi-agent systems have demonstrated remarkable promise for tackling complex tasks by breaking them down into subtasks that are iteratively planned, executed, observed, and refined.…

**Stored:** `test-time-compute/optimizing-sequential-multi-step-tasks-parallel.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### Scaling LLM Test-Time Compute with Mobile NPU on Smartphones

Zixu Hao, Jianyu Wei, Tuowei Wang, Minxing Huang, Huiqiang Jiang, Shiqi Jiang, Ting Cao, Ju Ren. *European Conference on Computer Systems*, 2025-09-27. Cited by 13. [arXiv:2509.23324](https://arxiv.org/abs/2509.23324)

> Deploying Large Language Models (LLMs) on mobile devices faces the challenge of insufficient performance in smaller models and excessive resource consumption in larger ones.…

**Stored:** `test-time-compute/scaling-llm-test-time-compute-mobile.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### When More Thinking Hurts: Overthinking in LLM Test-Time Compute Scaling

Shuran Zhou, Rui Ling, Junan Chen, Xin Wang, Tao Fan, Hao Wang. *Annual Meeting of the Association for Computational Linguistics*, 2026-04-12. Cited by 13. [arXiv:2604.10739](https://arxiv.org/abs/2604.10739)

> Scaling test-time compute through extended chains of thought has become a dominant paradigm for improving large language model reasoning. However, existing research implicitly assumes that longer thinking always yields better results. This assumption remains largely unexamined.…

**Stored:** `test-time-compute/when-more-thinking-hurts-overthinking-llm.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### The Art of Scaling Test-Time Compute for Large Language Models

Aradhye Agarwal, Ayan Sengupta, Tanmoy Chakraborty. *arXiv preprint*, 2025-12-01. Cited by 11. [arXiv:2512.02008](https://arxiv.org/abs/2512.02008)

> Test-time scaling (TTS) -- the dynamic allocation of compute during inference -- is a promising direction for improving reasoning in large language models (LLMs).…

**Stored:** `test-time-compute/art-scaling-test-time-compute-large.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### Efficient Prediction of Pass@k Scaling in Large Language Models

Joshua Kazdan, Rylan Schaeffer, Youssef Allouah, Colin Sullivan, Kyssen Yu, Noam Levi, Oluwasanmi Koyejo. *arXiv preprint*, 2025-10-06. Cited by 9. [arXiv:2510.05197](https://arxiv.org/abs/2510.05197)

> Assessing the capabilities and risks of frontier AI systems is a critical area of research, and recent work has shown that repeated sampling from models can dramatically increase both.…

**Stored:** `test-time-compute/efficient-prediction-pass-k-scaling-large.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### Scaling Up, Speeding Up: A Benchmark of Speculative Decoding for Efficient LLM Test-Time Scaling

Shengyin Sun, Yiming Li, Xing Li, Yingzhao Lian, Weizhe Lin, Hui-Ling Zhen et al.. *arXiv preprint*, 2025-08-30. Cited by 6. [arXiv:2509.04474](https://arxiv.org/abs/2509.04474)

> Test-time scaling has emerged as a powerful paradigm for enhancing the reasoning capabilities of large language models (LLMs) by allocating additional computational resources during inference.…

**Stored:** `test-time-compute/scaling-up-speeding-up-benchmark-speculative.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### CarBoN: Calibrated Best-of-N Sampling Improves Test-time Reasoning

Yung-Chen Tang, Pin-Yu Chen, Andrea Cavallaro. *arXiv preprint*, 2025-10-17. Cited by 2. [arXiv:2510.15674](https://arxiv.org/abs/2510.15674)

> Allocating more computation during inference time (test-time scaling) improves language model performance, especially for reasoning tasks. However, popular methods like Best-of-$N$ sampling often show diminishing returns as $N$ increases.…

**Stored:** `test-time-compute/carbon-calibrated-best-n-sampling-improves.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### Scaling Evaluation-Time Compute with Reasoning Models as Evaluators

Seungone Kim, Ian Wu, Jinu Lee, Xiang Yue, Seongyun Lee, Mingyeong Moon et al.. *Annual Meeting of the Association for Computational Linguistics*, 2025-03-25. Cited by 1. [arXiv:2503.19877](https://arxiv.org/abs/2503.19877)

> As language model (LM) outputs get more and more natural, it is becoming more difficult than ever to evaluate their quality. Simultaneously, increasing LMs'"thinking"time through scaling test-time compute has proven an effective technique to solve challenging problems in domains such as math and code.…

**Stored:** `test-time-compute/scaling-evaluation-time-compute-reasoning-models.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### Keep Guessing? When Considering Inference Scaling, Mind the Baselines

G. Yona, Or Honovich, Omer Levy, Roee Aharoni. *North American Chapter of the Association for Computational Linguistics*, 2024-10-20. Cited by 1. [arXiv:2410.15466](https://arxiv.org/abs/2410.15466)

> Scaling inference compute in large language models (LLMs) through repeated sampling consistently increases the coverage (fraction of problems solved) as the number of samples increases.…

**Stored:** `test-time-compute/keep-guessing-when-considering-inference-scaling.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### Divergent-Convergent Reasoning: Scaling Test-Time Compute through Structured Solution Synthesis

Bo Wen, Yuhao Chen, E. Bilal, Carla Agurto Rios, Chen Wang, Junchen Jiang. *arXiv preprint*, 2026-08-15. Cited by 0. [arXiv:2608.15303](https://arxiv.org/abs/2608.15303)

> Test-time compute can substantially improve Large Language Model (LLM) reasoning performance, yet how and when additional compute helps remains poorly understood.…

**Stored:** `test-time-compute/divergent-convergent-reasoning-scaling-test-time.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

### Serving many agents at once

The infrastructure layer: scheduling, batching and cache reuse for agent and multi-session workloads, rather than for inference in general.

#### KVFlow: Efficient Prefix Caching for Accelerating LLM-Based Multi-Agent Workflows

Zaifeng Pan, Ajjkumar Patel, Yipeng Shen, Zhengding Hu, Yue Guan, Wanlu Li et al.. *Neural Information Processing Systems*, 2025-07-09. Cited by 63. [arXiv:2507.07400](https://arxiv.org/abs/2507.07400)

> Large language model (LLM) based agentic workflows have become a popular paradigm for coordinating multiple specialized agents to solve complex tasks.…

**Stored:** `serving-concurrency/kvflow-efficient-prefix-caching-accelerating-llm.tex`. concurrency search · found via `arxiv`, `fwd`, `openalex`, `s2`.

#### Aegaeon: Effective GPU Pooling for Concurrent LLM Serving on the Market

Yuxing Xiang, Xue Li, Kun Qian, Yufan Yang, Diwen Zhu, Wenyuan Yu et al.. *arXiv preprint*, 2025-10-01. Cited by 12. [doi:10.1145/3731569.3764815](https://doi.org/10.1145/3731569.3764815)

> Model markets (e.g., Hugging Face) feature a wide variety of models with unique characteristics and varying levels of popularity. Serving sporadic and unpredictable requests in concurrent inference workloads with dedicated GPU instances results in substantial resource waste.…

concurrency search · found via `fwd`, `s2`.

#### TraceLab: Characterizing Coding Agent Workloads for LLM Serving

Kan Zhu, Mathew Jacob, Chenxi Ma, Yi Pan, Stephanie Wang, Arvind Krishnamurthy, Baris Kasikci. *arXiv preprint*, 2026-06-29. Cited by 10. [arXiv:2606.30560](https://arxiv.org/abs/2606.30560)

> Coding agents are rapidly becoming a major application of agentic LLMs, but serving them efficiently remains challenging. Progress on this challenge requires understanding real workload patterns, yet the data needed for such analysis is largely absent.…

**Stored:** `serving-concurrency/tracelab-characterizing-coding-agent-workloads-llm.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### I Know What You Asked: Prompt Leakage via KV-Cache Sharing in Multi-Tenant LLM Serving

Guangheng Wu, Zheng Zhang, Jianyu Niu, Weili Wang, Yao Zhang, Ye Wu, Yinqian Zhang. *arXiv preprint*, 2025-01-01. Cited by 10. [doi:10.14722/ndss.2025.241772](https://doi.org/10.14722/ndss.2025.241772)

> Large Language Models (LLMs), which laid the groundwork for Artificial General Intelligence (AGI), have recently gained significant traction in academia and industry due to their disruptive applications.In order to enable scalable applications and efficient resource management, various multitenant LLM serving frameworks have been proposed, in which the LLM caters to the needs of multiple users simultaneously.One notable mechanism in recent works, such as SGLang and vLLM, is sharing the Key-Value (KV) cache for identical token sequences among multiple users, saving both memory and computation.This paper presents the first investigation on security risks associated with multi-tenant LLM serving.We show that the state-of-the-art mechanisms of KV cache sharing may lead to new side channel attack vectors, allowing unauthorized reconstruction of user prompts and compromising sensitive user information among mutually distrustful users.Specifically, we introduce our attack, PROMPTPEEK, and apply it to three scenarios where the adversary, with varying degrees of prior knowledge, is capable of reverse-engineering prompts from other users.This study underscores the need for careful resource management in multitenant LLM serving and provides critical insights for future security enhancement.

concurrency search · found via `openalex`, `s2`.

#### TokenDance: Scaling Multi-Agent LLM Serving via Collective KV Cache Sharing

Zhuohang Bian, Feiyang Wu, Chengrui Zhang, Han Dong, Yunhui Liang, Youwei Zhuo. *arXiv preprint*, 2026-04-03. Cited by 5. [arXiv:2604.03143](https://arxiv.org/abs/2604.03143)

> Multi-agent LLM applications organize execution in synchronized rounds where a central scheduler gathers outputs from all agents and redistributes the combined context.…

**Stored:** `serving-concurrency/tokendance-scaling-multi-agent-llm-serving.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### Pythia: Exploiting Workflow Predictability for Efficient Agent-Native LLM Serving

Shan Yu, Junyi Shu, Yuanjiang Ni, Kun Qian, Xue Li, Yang Wang et al.. *arXiv preprint*, 2026-04-28. Cited by 3. [arXiv:2604.25899](https://arxiv.org/abs/2604.25899)

> As LLM applications grow more complex, developers are increasingly adopting multi-agent architectures to decompose workflows into specialized, collaborative components, introducing structure that constrains agent behavior and exposes useful semantic predictability.…

**Stored:** `serving-concurrency/pythia-exploiting-workflow-predictability-efficient-agent.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### SwiftCache: Efficient LLM Serving for Multi-turn Conversations with Heterogeneous KV Cache Sharing

Jianmin Hu, Minxian Xu, Sa Wang, Chong Ma, Min Shen, Kejiang Ye, Lin Qu, Cheng-zhong Xu. *arXiv preprint*, 2026-06-15. Cited by 2. [arXiv:2606.16135](https://arxiv.org/abs/2606.16135)

> Multi-turn conversation is a fundamental scenario in LLM applications, widely used in chatbots and AI agents. As the conversation evolves, historical tokens accumulate continuously. Existing systems cache their key-value (KV) pairs to avoid redundant computation.…

**Stored:** `serving-concurrency/swiftcache-efficient-llm-serving-multi-turn.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### ScaleSim: Serving Large-Scale Multi-Agent Simulation with Invocation Distance-Based Memory Management

Zaifeng Pan, Yipeng Shen, Zhengding Hu, Zhuang Wang, Aninda Manocha, Zheng Wang et al.. *arXiv preprint*, 2026-01-29. Cited by 2. [arXiv:2601.21473](https://arxiv.org/abs/2601.21473)

> LLM-based multi-agent simulations are increasingly adopted across application domains, but remain difficult to scale due to GPU memory pressure. Each agent maintains private GPU-resident states, including models, prefix caches, and adapters, which quickly exhaust device memory as the agent count grows.…

**Stored:** `serving-concurrency/scalesim-serving-large-scale-multi-agent.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### TOPAS: Workflow-Aware Prefix-State Scheduling for Multi-Agent LLM Serving

Hongqiu Ni, Han Tian, Chi Zhang, Guopeng Li, Haisheng Tan. *arXiv preprint*, 2026-08-26. Cited by 1. [arXiv:2608.25523](https://arxiv.org/abs/2608.25523)

> Prefix caching introduces a fundamental tradeoff in multi-agent large language model (LLM) serving: retaining a long system-prompt key-value (KV) cache for an agent accelerates future calls, yet it reduces the GPU memory available for batching concurrent requests.…

**Stored:** `serving-concurrency/topas-workflow-aware-prefix-state-scheduling.tex`. concurrency search · found via `arxiv`, `fwd`, `openalex`, `s2`.

#### Learning Agent Execution for KV-Cache Management in Agentic Serving

Rui Zhang, Chaeeun Kim, Shaoting Feng, Kuntai Du, Yuhan Liu, Yi Zhong et al.. *arXiv preprint*, 2026-07-16. Cited by 1. [arXiv:2608.14624](https://arxiv.org/abs/2608.14624)

> Multi-agent LLM systems have emerged as an important deployment paradigm for AI services, where each user request is decomposed into a sequence of specialized agents.…

**Stored:** `serving-concurrency/learning-agent-execution-kv-cache-management.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### A Policy-Driven Runtime Layer for Agentic LLM Serving

Rui Zhang, Chaeeun Kim, Liting Hu. *arXiv preprint*, 2026-05-26. Cited by 1. [arXiv:2605.27744](https://arxiv.org/abs/2605.27744)

> Multi-agent LLM systems have become the dominant production workload, but the serving stack was not built for them. The agent framework above knows agent identities, role, schemas, and dispatch structure but never sees an engine-level event; the serving engine below sees every event but knows nothing about agents.…

**Stored:** `serving-concurrency/policy-driven-runtime-layer-agentic-llm.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### DeepServe: Hierarchical Model Placement and Dynamic Batching for Cost-Efficient Multi-Tenant LLM Inference at Scale

Tejas Patel, Pragya Agarwal. *arXiv preprint*, 2026-02-20. Cited by 1. [doi:10.1109/southeastcon63549.2026.11476566](https://doi.org/10.1109/southeastcon63549.2026.11476566)

> Large Language Model (LLM) inference serving at scale presents critical challenges in multi-tenant cloud environments, where organizations must balance conflicting objectives of cost efficiency, response latency, and resource utilization across heterogeneous GPU infrastructure.…

concurrency search · found via `fwd`, `openalex`, `s2`.

#### DriftSched: Adaptive QoS-Aware Scheduling under Runtime Token Drift for Multi-Tenant GPU Inference

Kathiravan Palaniappan. *arXiv preprint*, 2026-06-02. Cited by 0. [arXiv:2606.02982](https://arxiv.org/abs/2606.02982)

> The rapid growth of large language model (LLM) inference services has increased the demand for efficient multi-tenant GPU scheduling.…

**Stored:** `serving-concurrency/driftsched-adaptive-qos-aware-scheduling-under.tex`. concurrency search · found via `arxiv`, `fwd`, `s2`.

#### Characterizing Contention-Induced Reliability Collapse in KV-Cache Timing Side Channels for Multi-Tenant LLM Serving

Authors unknown. *arXiv preprint*, 2026-09-06. Cited by 0. [arXiv:2609.06853](https://arxiv.org/abs/2609.06853)

> Shared key--value (KV) cache reuse improves large language model (LLM) serving, but it can also create a timing side channel that reveals whether a prefix is already cached. Previous work shows that such attacks are possible, but their reliability under realistic multi-tenant contention is less understood.…

**Stored:** `serving-concurrency/characterizing-contention-induced-reliability-collapse-kv.tex`. concurrency search · found via `fwd`, `openalex`, `s2`.

## Provenance

Stored paths are taken from the ingestion records, so this list reflects what the tree actually
holds. Part 3's titles, venues and descriptions are hand-recorded from `README.md`, because the
copy held here is not always the version of record; only authors, abstracts and citation counts
come from the indexes.

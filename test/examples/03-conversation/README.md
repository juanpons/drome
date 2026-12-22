# 03 — models in conversation

Models on different hosts work out one answer together by talking through a Conversation (area
9.1, OQ-25): each node that joins it under `agora` is offered the tool `drome_post`, and what one
member posts reaches every other running member in its next request. drome pushes; an agent never
asks, so a member hears the others only between its own steps.

`conversation.yaml` is the Conversation `examples-chat`, public and trusted, its use marked
`outside-provenance` since a member runs on Groq. `job.yaml` is the job.

## Iterations

1. **Three models choose a name**: `gpt-oss-120b-groq`, `gemma4-12b-pc` and `qwen35-4b-homelab`
   propose a name for a home server and argue toward one, three posts each at most; `outcome`, on
   `gpt-oss-20b-groq` and no member, says from their final answers whether they agreed. Ran on
   2026-10-22, Pc off: [runs/2026-10-22-name.md](runs/2026-10-22-name.md): the posts reached the
   others, but only qwen finished and the job was abandoned at its deadline; FINDINGS.md F8.
2. **Aliases given by the job**, `job-alias.yaml` in its own Conversation `examples-chat-2`
   (`conversation-2.yaml`): each member told its alias and the others', posts signed by alias,
   told to wait for the others; `gemma4-e2b-desktop` in place of Pc's model. Ran on 2026-10-22:
   [runs/2026-10-22-alias.md](runs/2026-10-22-alias.md): posts signed and others named by alias,
   but no member could wait, and qwen's runaway response held the job to its deadline.
3. **drome's alias line and a response limit**, once fixes-5 and area 1.8 were built:
   `job-limit.yaml` in `examples-chat-3` (`conversation-3.yaml`), each member declaring
   `maxTokens: 2000`, applied with drome's CLI. Ran on 2026-10-22:
   [runs/2026-10-22-limit.md](runs/2026-10-22-limit.md): qwen's runaway answer was cut at its
   limit, and the abandoned job's question closed; no member could wait for the others.
4. **Signed posts and drome_wait**, once area 9.2 was built: `job-wait.yaml` in
   `examples-chat-4` (`conversation-4.yaml`), no node's instructions about names, the task telling
   members to wait with `drome_wait`; `gemma4-12b-pc` with Pc up. Ran on 2026-10-24:
   [runs/2026-10-24-wait.md](runs/2026-10-24-wait.md): accepted in 3 minutes; two of three agreed
   on ModelNest, and gpt-oss left once each member had proposed, as the task's rule let it.
5. **Answer only when all agree**, the owner's stricter rule: `job-agree.yaml` in
   `examples-chat-5` (`conversation-5.yaml`). Ran on 2026-10-24:
   [runs/2026-10-24-agree.md](runs/2026-10-24-agree.md): all three agreed on Lumina, and two
   answered so; gemma's final answer spent its 2,000 tokens thinking, so the job was abandoned at
   its deadline. The file now limits only the local models' responses.
6. **Iteration 5's job as it now stands**, through MCP and read with `view`: `job-6.yaml` in
   `examples-chat-6` (`conversation-6.yaml`). Ran on 2026-10-26:
   [runs/2026-10-26-view.md](runs/2026-10-26-view.md): all three agreed on LinguaLab in six posts
   and all three answered; accepted in 129 s.
7. **The same job on drome's own agora**, after batch tools, part C: `job-7.yaml` in
   `examples-chat-7` (`conversation-7.yaml`). Ran on 2026-11-24:
   [runs/2026-11-24-agora.md](runs/2026-11-24-agora.md): the upgraded drome moved its 11
   Conversations' 82 messages to its agora at its first start; the three models then agreed on
   ModelHub in seven posts; discharged in 4 min 36 s.

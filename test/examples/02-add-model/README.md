# 02 — add a model

A Claude Code session adds a model to drome by following the client skill drome serves,
`drome-add-model` (area 5.10, OQ-30): it installs the skill from what drome's MCP server says,
asks the owner about the model, asks the server what it serves from drome's host, keeps the API
key out of the session, applies the Model, has an outside Model approved, and checks it with a
hello job. The suite checks the skill's file and each surface; only a session following it shows
the skill works (code/PLAN.md, step 5), so this run is what closes area 5.10.

The hello job is the skill's own (step 7), with the Model's name: `hello.yaml` holds it for
`gpt-oss-120b-groq`. The Model is shared with the other examples: `models/gpt-oss-120b-groq.yaml`.

## Iterations

1. **An outside model with a key**, Groq's `openai/gpt-oss-120b` with the Secret `groq` the owner
   had set for `gpt-oss-20b-groq`, chosen by the owner. Ran on 2026-10-21:
   [runs/2026-10-21-gpt-oss-120b-groq.md](runs/2026-10-21-gpt-oss-120b-groq.md): the Model
   registered, approved, and its hello job accepted; with `drome skill get`, `drome secret set
   --stdin` and `endpoint-models` over ssh against every server the examples use.
2. **The skill as changed by area 5.11**, its hello job read with `view`: the stale copy
   replaced by its digest, `endpoint_models`, `approvals` and the hello job. Ran on 2026-10-26:
   [runs/2026-10-26-view.md](runs/2026-10-26-view.md): accepted in 0.55 s.

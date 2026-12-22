# Examples

The files of the five tutorials in drome's wiki, as they ran, and the earlier examples that came
before them. They are not use cases (`test/use-cases/`) and add nothing to
`intent/`.

## The tutorials

Each folder holds what its tutorial applies or reads. The steps, what to say to your assistant
and the run's notes are in the wiki's page "Tutorials", under the section of the same number.

| # | Folder | Tutorial |
|---|---|---|
| 1 | [01-code-review](01-code-review) | Models that write code, and a model that checks it: one model writes a function, a Check runs its tests, and another model reviews it |
| 2 | [02-letter-schedule](02-letter-schedule) | The trust boundary and a recurring job: a letter filled from a private record by a local model, refused to an outside one, then fired by a Schedule |
| 3 | [03-two-assistants](03-two-assistants) | Two assistants in one conversation: Claude Code and Codex talk in a Conversation, both through drome |
| 4 | [04-academia](04-academia) | Train a small model with academia: data, a trial, the training, held-out Checks against the base, and the owner's adoption |
| 5 | [05-panorama](05-panorama) | A photo from your phone, with panorama: the assistant reads the photo through drome and posts its answer back to the phone |

The examples use their author's models, named `model-version-size-host`: `qwen35-4b-homelab` is
a llama-server on drome's own host, `gpt-oss-20b-groq` runs on Groq, and so on. Swap in your own
models and change the `model:` lines.

## Earlier examples

These came before the tutorials, on the owner's homelab, and keep their own `README.md` and
`runs/` notes: one note per run, with the drome commit, what was applied, the job ids, the result
and what the run showed. The specs and `FINDINGS.md` cite them by path, and the wiki's Tools page
points to 13, 15, 19, 20 and 21. Their numbers are those of the first numbering, so 02 to 05
appear twice, beside the tutorials' folders.

| # | Example | Iterations |
|---|---|---|
| 02 | [add a model](02-add-model/README.md) — a session follows the skill drome-add-model | 1: gpt-oss-120b on Groq; 2: the skill with `view` |
| 03 | [models in conversation](03-conversation/README.md) — models agree on an answer through a Conversation | 1–5: names, aliases, limits, waits, all agree; 6: all three answered; 7: on drome's own agora, after the upgrade that moved 82 messages there (2026-11-24) |
| 04 | [the owner in a conversation](04-owner-in-conversation/README.md) — the owner and their session join a conversation and post to it | 1: from homelab's shell; 2: from the session alone; 3: prepared, not run (owner: 4 is enough as it is) |
| 05 | [a recurring job](05-recurring/README.md) — a Schedule fires a small job, is suspended, resumed and cancelled | 1: timed and manual; 2: jobs by defaults, a job suspended, a cancelled job's result; 3: a history each firing reads and adds to (2026-10-28) |
| 07 | [the trust boundary](07-trust-boundary/README.md) — an outside model writes a template, a local model fills it from a private record, labels following lineage | 1: every label as expected, the outside model refused the record (2026-10-28) |
| 08 | [create a job](08-create-job/README.md) — a session follows the skill drome-create-job, from a goal in plain words to the job's outcome | 1: models named the home server HomeServer-01, the conversation relayed, no question raised (2026-10-30); 2: after area 4.8, messages carry their tag and the result is read with `artifact` (F26, F27 solved), the old round reread (F28) (2026-10-31) |
| 09 | [a node asks the session](09-request-to-session/README.md) — a node's request for a fact of the project, answered by the session | 1: a release note for area 1.11, the commit and title given by the session, output untrusted (2026-10-31) |
| 10 | [Claude Code as a model's wire](10-claude-code-wire/README.md) — Claude Haiku through Claude Code in an agora with a local model | 1: every request through the pass-through, the proxy's CONNECTs attributed and refused, the stub's tool calls run by drome, $0; no name agreed: Haiku stopped waiting (F30), Pc's Ollama crashed; abandoned, then cancelled (F29) (2026-10-31) |
| 11 | [schedule a job](11-schedule-job/README.md) — a session follows the skill drome-schedule-job, from a time in plain words to a Schedule followed, paused, resumed and ended | 1: a home-server tip every ten minutes, run once first, four firings and one skipped while suspended, then cancelled, $0 (2026-11-02) |
| 12 | [academia trains a model](12-academia/README.md) — academia trains Qwen3.5-4B on homelab's Arc to write Job manifests, and drome compares it with its base before the owner adopts it | 1: 5 of 10 held-out manifest Checks against the base's 0, allowed as `qwen35-4b-academia` v2, $0 (2026-11-04) |
| 13 | [academia pretrains a tiny model](13-pretrain/README.md) — a tokenizer and a small decoder learnt on homelab's Arc from manifests academia wrote, then tuned to repair manifests | 1: repair-tiny (8.4M, pretrained then LoRA) 0 of 10 repairs; Qwen3.5-4B fine-tuned 6, its base 9; nothing adopted; F37 to F43 (2026-11-04) |
| 14 | [a GPU probe](14-gpu-probe/README.md) — drome proves academia's image on homelab's Arc before using it | 1: probe `passed` in 2.7 s (i915, 6.8.0-147-generic, 0x8086:0x7d55); the second job ran with no probe (2026-11-05) |
| 15 | [CUDA on the desktop](15-cuda-desktop/README.md) — a tiny model created and tuned on the desktop's GTX 1650 under WSL, through academia's CUDA image | 1: probe `passed` (driver 610.74, capability 7.5); the XPU image refused `gpu-backend-mismatch`; pretrain of 6.66M parameters in 7 min 05 s and LoRA in 43 s on `cuda:0`, `float32` (2026-11-05) |
| 16 | [train a model](16-train-model/README.md) — a session follows the skill drome-train-model: a fine-tune to an allowed version and a tiny model pretrained to a registration | 1: qwen35-4b-jobs fine-tuned in 71 min, 10 of 10 held-out Checks against the base's 0; manifest-tiny (2.6M) pretrained in 4.5 min; both allowed by the owner; F44 to F46 (2026-11-05) |
| 17 | [a VM sandbox with KVM](17-vm-kvm/README.md) — homelab boots UC1's OpenWrt image in drome's VM sandbox with `/dev/kvm`, and a model reads its LAN address over the VM's ssh | Area 1.15's closing run; see its README |
| 18 | [training that knows its limits](18-training-limits/README.md) — academia 0.7.0 on homelab's Arc: 60 steps with the cache freed, a trial run before the run, a GGUF llama-server loads, and a Check on the GPU | 1: 60 steps in 20.5 min, `cacheFreed` 60, `ggufLayers` 32, loaded by llama-server v0.4.1; nine cases answered on the Arc and on the CPU; a trial listed 10 examples over 1,500 tokens (2026-11-21) |
| 19 | [academia's tools](19-academia-tools/README.md) — `corpus`, `pretrain` and `train` as tools of `academia serve`, called with `drome-call`: started by drome on homelab's Arc, and at an endpoint on desktop's GTX 1650 | 1: a tiny model made and tuned in 15 min 41 s through started Tools, and in 8 min 52 s at the endpoint on `cuda:0`; four findings (2026-11-23) |
| 20 | [a conversation shared with a participant outside drome](20-shared-agora/README.md) — the agora served on a second host with no drome, a Conversation naming it by its `endpoint`, and a script with a token of its own in the same conversation as a model | 1: a question from the script answered by homelab's model in 34 s, job discharged in 73 s; one finding (2026-11-24) |
| 21 | [academia from the pin](21-academia-pin/README.md) — academia taken by `tools/academia.pin`'s sum and digest, installed as the Tool `academia`, and the tiny model trained through `academia.train` on homelab's Arc | 1: trained on `xpu:0` in 14 s, and `drome tool check` wrote no `fail`; two findings (2026-12-03) |

## Shared files

The earlier examples share these; the tutorials carry their own manifests.

- `models/` — one Model per model the earlier examples use, named as above.
- `secrets/` — scripts the owner runs to apply a Secret from their own environment.
- `checks/` — Checks shared by the earlier examples' contracts.
- `policies/` — the Policy the earlier examples run under, and its notify channel.

## Findings

`FINDINGS.md` lists what the examples found, each with the run that showed it, its issue and
where it stands.

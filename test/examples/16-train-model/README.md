# 16 — a session trains models with the skill drome-train-model

The run that closes area 5.20 (OQ-59, issue #244): a session that holds the client skill
`drome-train-model` follows it from a task said in plain words. It fine-tunes a Model drome holds
to a version the owner allows, and it pretrains a tiny model from a corpus a program writes, up to
its registration. The skill cannot be shown by the suite, since a model follows it (code/PLAN.md,
step 5); this run is the coordinating session following it on homelab, on drome and academia built
from 5cf90d2.

The task, as the person said it: "a model that writes a drome Job manifest from a request in
plain words", the task of example 12, judged by `academia check`.

## Files

Every manifest is kept in a file and applied only on the person's yes (the skill's "Before
anything trains"); jobs under `drome/jobs/`, as `drome-create-job` keeps them.

- [`make_data.py`](make_data.py) makes the data, the same every time (seed 16): 432 training pairs
  in `pairs/` from example 12's patterns, made more varied where example 12's trained model
  missed (any cap and deadline figure, a job's name and the policy asked for in more wordings,
  three rounds), the ten held-out cases in `cases.json` (tasks no pair uses, two or three
  expectations each, checked against every pair), and `checks.yaml`, a Check of `academia check`
  for each case.
- [`datasets.yaml`](datasets.yaml): the public Datasets `jobs-pairs` (the pairs), `tiny-seeds`
  (seed manifests) and `tiny-text` (the corpus).
- [`models.yaml`](models.yaml): `qwen35-4b-jobs` version 1, Qwen3.5-4B's weights artifact (item 1
  of example 12's `qwen35-4b-weights`) and the endpoint that serves it.
- [`policy.yaml`](policy.yaml): `examples-train`, with the adoption cases of `qwen35-4b-jobs` and
  `manifest-tiny`: the ten Checks, margin 1.
- [`drome/jobs/train-jobs-writer.yaml`](drome/jobs/train-jobs-writer.yaml): the fine-tune and its
  registration.
- [`drome/jobs/tiny-corpus.yaml`](drome/jobs/tiny-corpus.yaml): `academia corpus` writes 20,000
  manifests from the seeds, and `academia append` adds them to `tiny-text`.
- [`drome/jobs/pretrain-tiny.yaml`](drome/jobs/pretrain-tiny.yaml): `academia pretrain` of a 4-layer
  model on 5M tokens of `tiny-text`, registered as `manifest-tiny`'s first version.

## Running it

From a session with the skill and drome's MCP server, as the skill says: `apply` the Datasets,
the Model, `checks.yaml` and the policy; import the pairs on drome's host
(`drome dataset import jobs-pairs pairs/*.json`) and the seeds (`dataset_import` for a few,
`drome dataset import tiny-seeds <files>` for the rest; example 13's `seeds/`); read the host with
`hosts` (or `drome hosts`); then apply the three jobs. The owner answers each registration's
question with `drome response <job> <question> allow`.

## Iterations

| # | Run | Result |
|---|---|---|
| 1 | [2026-11-05](runs/2026-11-05-first.md) | qwen35-4b-jobs fine-tuned in 71 min on the Arc: 10 of 10 held-out Checks against the base's 0, offered to the owner; manifest-tiny (2.6M parameters, 5M tokens, 4.5 min) pretrained and registered as a first version, waiting for the owner. F44 to F46. |

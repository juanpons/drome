# 13 — academia pretrains a tiny model to repair Job manifests

The run that closes area 7.5 (OQ-56, issue #230): academia, as program nodes on homelab's Arc GPU,
pretrains a tokenizer and a small decoder in Llama's shape from a corpus of valid Job manifests
it wrote itself, and fine-tunes it to repair a manifest that fails validation, given the
validator's error. drome scores it on ten held-out repair Checks against academia's fine-tune of
the base Qwen3.5-4B on the same repair examples. The tiny model earns its place by passing at
least as many, at a fraction of the size and of the time per answer; the owner decides whether to
keep it either way (ARCHITECTURE.md, "drome's API, from area 7.5", "For the example run").

## Files

- [`make_seeds.py`](make_seeds.py) collects every Job manifest under test/examples/ that validates
  against SCHEMA.yaml (example 12's 112 pairs and one more; the other examples' manifests leave out
  `accepts`, which the schema requires), unique as data, and splits them by seed 13 into 103
  `seeds/` and 10 `heldout/`. Run it from the repository root after changing it.
- [`datasets.yaml`](datasets.yaml): `repair-seeds`, `repair-heldout-seeds`, `repair-text` and
  `repair-examples`, all public.
- [`corpus.yaml`](corpus.yaml): job `repair-corpora`, academia corpus writing 200,000 manifests
  (seed 13) and 1,000 repair examples (seed 14) from the seeds and appending each to its Dataset,
  and 10 repair cases (seed 15) from the held-out seeds.
- [`make_checks.py`](make_checks.py) turns the cases into `checks.yaml`, one Check of `academia
  check --broken … --original …` each, after checking no case's original is in either corpus.
- [`models.yaml`](models.yaml): `qwen35-4b-repair` version 1, example 12's Qwen3.5-4B weights and
  the :8093 endpoint. `repair-tiny` is not declared: its version 1 is the pretrained model.
- [`policy.yaml`](policy.yaml): `examples-repair`, the examples' policy with the ten Checks as the
  adoption cases of both Models, margin 1.
- [`pretrain.yaml`](pretrain.yaml): job `pretrain-repair-tiny`, academia pretrain at its default
  shape (about 7M parameters) on 140M tokens of the text corpus, windows of 2,048 tokens, then a
  registration proposing `repair-tiny` version 1.
- [`finetune-tiny.yaml`](finetune-tiny.yaml): job `finetune-repair-tiny`, academia train of
  `repair-tiny@1` on the repair examples, registered as version 2 after the comparison.
- [`register-tiny.yaml`](register-tiny.yaml): the Dataset `repair-tiny-pretrained` and job
  `register-repair-tiny`, registering pretrain's weights as `repair-tiny` v1 once its own
  registration was refused (F38).
- [`corpus-shards.yaml`](corpus-shards.yaml): the text corpus again as ten items, which pretrain
  reads (F37).
- [`finetune-qwen.yaml`](finetune-qwen.yaml): job `finetune-repair-qwen`, academia train of
  `qwen35-4b-repair` v1 on the same repair examples, registered as version 2 after the comparison.

## Running it

On homelab, with `academia:0.2.0` in containerd's namespace `drome` and example 12's
`qwen35-4b-weights` item 1 in the store:

```bash
~/drome-uc/bin/drome apply datasets.yaml
for f in seeds/*.yaml; do curl -s --unix-socket /run/drome/api.sock -X POST --data-binary @$f http://drome/v0/datasets/repair-seeds/items; done
for f in heldout/*.yaml; do curl -s --unix-socket /run/drome/api.sock -X POST --data-binary @$f http://drome/v0/datasets/repair-heldout-seeds/items; done
~/drome-uc/bin/drome apply corpus.yaml
```

Once `repair-corpora` has ended, fetch the outputs of `cases`, `corpus-repair` and `corpus-text`
with `drome artifact <digest>` and run `python3 make_checks.py cases.jsonl repair.jsonl text.yaml`;
then apply `checks.yaml`, `policy.yaml` and `models.yaml`, then `pretrain.yaml` and
`finetune-qwen.yaml` (which waits for the Arc while pretraining holds it). Free about 64 GiB for
the Qwen fine-tune first: `llama-qwen` and `llama-devstral` are stopped for it, as in example 12.
Once the owner allows `repair-tiny` version 1, apply `finetune-tiny.yaml`. The owner answers each
registration's question with `drome response <job> <question> allow`.

## Iterations

| # | Run | Result |
|---|---|---|
| 1 | [2026-11-04](runs/2026-11-04-first.md) | repair-tiny (8.4M, pretrained then LoRA) 0 of 10; Qwen3.5-4B fine-tuned 6, its base 9; F37 to F43 |

# 12 — academia trains a model to write Job manifests

The run that closes area 7.4 (OQ-53, issue #215): academia, as a program node on homelab's Arc
GPU, trains a small model with LoRA to write a valid drome Job manifest from a request in plain
words; the trained weights are registered as the Model's next version, which drome first runs
beside the current one on ten held-out manifest Checks (FS-327), and the owner allows it only if
it passes more of them.

## Files

- [`make_pairs.py`](make_pairs.py) makes the data, the same every time (seed 12): 112 training
  pairs in `pairs/` (a request and the manifest that does it, in the patterns test/examples/ uses,
  over the examples' Models, each manifest validated against SCHEMA.yaml), the ten held-out cases
  in `cases.json` (requests no pair uses, with what each must hold), and `checks.yaml`, a Check of
  `academia check` for each case. Run it from the repository root after changing it.
- [`datasets.yaml`](datasets.yaml): the public Datasets `qwen35-4b-weights` (the base) and
  `manifest-pairs` (the pairs).
- [`base-model.yaml`](base-model.yaml): `qwen35-4b-academia` version 1, Qwen3.5-4B's weights
  artifact and the endpoint that serves it (homelab's llama-server on :8093). A Model of its own,
  so the versions academia registers leave `qwen35-4b-homelab` as the other examples use it.
- [`policy.yaml`](policy.yaml): `examples-academia`, the examples' policy with the adoption cases
  of `qwen35-4b-academia` (the ten Checks, margin 1).
- [`train.yaml`](train.yaml): the job: `train` (academia train, two epochs, 224 steps, LoRA on the
  attention and feed-forward projections, 64 GiB of memory, 60 GB of `/work`, one Arc GPU) and
  `register` (an effect node that registers train's weights).

## Running it

On homelab, with Qwen3.5-4B's Hugging Face files in `~/hf/Qwen3.5-4B` (downloaded with the token
in `~/.cache/huggingface/token`) and `academia:0.1.2` in containerd's namespace `drome`:

```bash
sudo ctr -n drome run --rm --mount type=bind,src=$HOME/hf/Qwen3.5-4B,dst=/hf,options=rbind:ro --mount type=bind,src=$HOME/academia-work,dst=/out,options=rbind:rw academia:0.1.2 pack academia pack /hf /out/qwen35-4b.tar
~/drome-uc/bin/drome apply datasets.yaml
curl -s --unix-socket /run/drome/api.sock -X POST -T ~/academia-work/qwen35-4b.tar http://drome/v0/datasets/qwen35-4b-weights/items
for f in pairs/*.json; do curl -s --unix-socket /run/drome/api.sock -X POST --data-binary @$f http://drome/v0/datasets/manifest-pairs/items; done
```

Put the base's digest in `base-model.yaml`, then apply `base-model.yaml`, `checks.yaml`,
`policy.yaml` and `train.yaml`. `curl -T` streams the 14 GB tar; `--data-binary` would hold it in
memory. Training takes the Arc's memory from the host's: free about 64 GiB first (on 2026-11-04,
`llama-qwen` and `llama-devstral` were stopped for the run). The owner answers the registration's
question with `drome response <job> <question> allow`.

## Iterations

| # | Run | Result |
|---|---|---|
| 1 | [2026-11-04](runs/2026-11-04-first.md) | Qwen3.5-4B trained in 19 min on the Arc; 5 of 10 held-out Checks against the base's 0; allowed as `qwen35-4b-academia` v2. Found F31 to F36 on the way. |

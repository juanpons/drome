# Example 18: training that knows its limits, and a Check on the GPU

The run that closes batch fixes-15's areas 7.12, 7.14 and 7.15 (issues #299, #304, #312), and shows
7.16 on the way. CI has no GPU, so the suite cannot show any of this: homelab's Arc does.

- **7.14.** `academia train` frees its backend's cache after every step, so 60 steps on examples of
  about 500 to 1,700 tokens finish where UC1's third run hung (FS-742); and `academia train --trial N`
  measures a run before it is made (FS-745), listing every example over the length limit (FS-746).
- **7.15.** The `model.gguf` trained from the Qwen3.5 4B declares the 32 layers it holds, and
  homelab's llama-server (llama.cpp v0.4.1) loads it and answers (FS-750).
- **7.12.** A Check that asks for a GPU in its `resources` answers its cases on it, and its report
  says so (FS-734); the same Check on the CPU uses the processors it declares (FS-736).
- **7.16.** The training attempt gives the Arc back before its own Checks run, so the Check that
  needs the Arc gets it (FS-761).

## Files

- [`policy.yaml`](policy.yaml), [`model.yaml`](model.yaml) and [`dataset.yaml`](dataset.yaml): the
  Policy `uc1r3`, the Model `uc1r3-assistant` and the Dataset `uc1r3-cases`, copied unchanged from
  UC1's third run. The Policy also names UC1's adoption Checks, which are not here: drome looks for
  them only when a job registers a new version of a Model, and no job here does.
- [`cases/`](cases/): the Dataset's nine items, questions about configuring an OpenWrt router.
- [`checks.yaml`](checks.yaml): `ex18-cases-arc` (1 GPU of kind `arc`) and `ex18-cases-cpu`
  (16 processors), each `academia check --cases` over the Dataset `uc1r3-cases`, UC1 run 3's nine
  held-out cases. Their judge passes any answer: the run shows where the answers are computed and
  how long they take, not how good they are.
- [`train.yaml`](train.yaml): `ex18-train`. A program node writes 60 examples of 500 to 1,680
  random words (seed 304); `train` runs `academia train --steps 60` on the base Qwen3.5 4B
  (`uc1r3-assistant@1`) with one Arc GPU, and its output is judged by both Checks.
- [`trial.yaml`](trial.yaml): `ex18-trial`, the same training as `--trial 4 --step-timeout 120`.
- [`trial-over.yaml`](trial-over.yaml): `ex18-trial-over`, the trial with `--max-seq-len 1500`.
  It is version 2: version 1 set 1,700, one token above the longest example, and listed none.

## Running it

On homelab, with `academia:0.7.0` in containerd's namespace `drome`, and about 72 GiB of memory free,
since training takes the Arc's memory from the host's (every llama-server stopped). The Model's
weights are the Qwen3.5 4B packed by academia, imported into the Dataset `qwen35-4b-weights`:
[example 12](../12-academia/README.md) makes both.

```bash
~/drome-uc/bin/drome apply policy.yaml
~/drome-uc/bin/drome apply model.yaml
~/drome-uc/bin/drome apply dataset.yaml
~/drome-uc/bin/drome dataset import uc1r3-cases cases/*.json
~/drome-uc/bin/drome apply checks.yaml
~/drome-uc/bin/drome apply train.yaml
~/drome-uc/bin/drome apply trial.yaml
~/drome-uc/bin/drome apply trial-over.yaml
```

The three jobs wait for the Arc in turn. For 7.15, read the result of `ex18-train` with
`drome artifact <digest>`, unpack its `model.gguf`, and load it in llama-server.

## Iterations

| # | Run | Result |
|---|---|---|
| 1 | [2026-11-21](runs/2026-11-21.md) | 60 steps in 20.5 min, `cacheFreed` 60, `ggufLayers` 32; llama-server v0.4.1 loaded the GGUF and answered; nine cases answered on the Arc (`gpu`, `arc`) and on the CPU (16 threads); a trial's four steps took 30 to 36 s; the trial at 1,500 tokens listed 10 examples over the limit. |

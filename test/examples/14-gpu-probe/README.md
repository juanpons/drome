# 14 — drome proves academia's image on homelab's Arc before using it

The run that shows area 7.6 (OQ-55, layers 1 to 3; issue #240) on a real GPU, which CI does not
have: homelab's drome reads the Arc's facts at start, and the first job that runs academia's image
on it makes drome run the image's own probe in a unit given that GPU before the job's attempt
starts. The pair of image and GPU facts is remembered, so the next job starts with no probe.

## Files

- [`probe.yaml`](probe.yaml): job `arc-probe`, one program node on the Arc (`gpus: 1`,
  `gpuKind: arc`) running `academia:0.3.0`, which prints what PyTorch sees and hands it over.

## Running it

On homelab, with `academia:0.3.0` in containerd's namespace `drome` and drome built from 8bcc104
or later:

```bash
~/drome-uc/bin/drome apply probe.yaml
curl -s --unix-socket /run/drome/api.sock http://drome/v0/gpu-probes
```

Apply it again under a new version to see the second job start with no probe.

## Iterations

| # | Run | Result |
|---|---|---|
| 1 | [2026-11-05](runs/2026-11-05-first.md) | probe `passed` in 2.7 s on the Arc (i915, 6.8.0-147-generic, 0x8086:0x7d55); the second job ran with no probe |

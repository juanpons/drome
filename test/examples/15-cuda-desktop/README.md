# 15 — a tiny model created and tuned on the desktop's GTX 1650, through CUDA

The run that closes area 7.7 (OQ-58, issue #245), on a GPU CI does not have: a second drome, in
the desktop's WSL 2 distro `Ubuntu`, given the GTX 1650 (4 GiB, Turing, sm_75) as WSL gives it,
one device `/dev/dxg` with CUDA's driver library in the host's `/usr/lib/wsl`. It shows what
ARCHITECTURE.md, "drome's API, from area 7.7", "For the example run", lists: academia's CUDA
image probed `passed`, reporting the driver's version and compute capability; academia's XPU
image refused `gpu-backend-mismatch`; and `academia corpus`, `academia pretrain` of a tiny model
and `academia train` of it on `cuda:0`, each accepted, in `float32`. It repeats, from main, what
the spike on branch `oq58/desktop` (test/examples/desktop-cuda there) ran before the area was
specified.

## Files

- [`host-resources.json`](host-resources.json): the GPU `gtx1650`, devices `/dev/dxg`, library
  folder `/usr/lib/wsl` (FS-602), backend `cuda` (FS-604).
- [`probe.yaml`](probe.yaml): `cuda-probe`, academia's CUDA image on the GPU, printing what
  PyTorch sees; `xpu-on-cuda`, academia's XPU image on the same GPU, refused at admission.
- [`datasets.yaml`](datasets.yaml): `cuda15-seeds`, `cuda15-text`, `cuda15-examples`,
  `cuda15-tiny-pretrained`, all public.
- [`corpus.yaml`](corpus.yaml): `cuda15-corpora`, 20,000 manifests and 300 repair examples from
  example 13's 103 seeds, on the CPU.
- [`pretrain.yaml`](pretrain.yaml): `cuda15-pretrain`, academia pretrain's default shape on 5M
  tokens in windows of 2,048, on the GPU.
- [`model.yaml`](model.yaml): `cuda15-tiny` version 1, the pretrain's weights declared by the
  owner (WEIGHTS filled in at apply time).
- [`finetune.yaml`](finetune.yaml): `cuda15-finetune`, LoRA on `cuda15-tiny@1` with the 300
  repair examples, on the GPU.

## The host

Two settings are the owner's, not drome's, and both must be in place (the spike's
tools/desktop/ on branch `oq58/desktop` has them):

- a tmpfiles rule `z /dev/dxg 0660 root render -`, since area 7.3 refuses a device whose group is
  root's;
- a Windows process attached to the distro from logon (`keepalive.ps1`, a hidden
  `wsl -d Ubuntu --exec sleep infinity`), since WSL stops a distro, and drome with it, once none
  is attached.

drome runs as `drome-desktop.service` (user ubuntu, `--host-resources` this folder's file), built
from 5cf90d2 or later; `academia:0.4.0-cuda` (`build.py --variant cuda`) and `academia:0.4.0` are
in containerd's namespace `drome`.

## Running it

In the distro, as ubuntu, from this folder:

```bash
D=~/drome-desktop/bin/drome
$D apply ../policies/examples.yaml ../checks/nonempty.yaml datasets.yaml
for f in ../13-pretrain/seeds/*.yaml; do curl -s --unix-socket /run/drome/api.sock -X POST --data-binary @$f http://drome/v0/datasets/cuda15-seeds/items; done
$D apply probe.yaml        # cuda-probe admitted; xpu-on-cuda refused gpu-backend-mismatch
curl -s --unix-socket /run/drome/api.sock http://drome/v0/gpu-probes
$D apply corpus.yaml
$D apply pretrain.yaml
```

then post the pretrain's result artifact as item 1 of `cuda15-tiny-pretrained`, apply
`model.yaml` with its digest as WEIGHTS, and apply `finetune.yaml`. Each job is followed with
`$D view <job>`.

## Iterations

| # | Run | Result |
|---|---|---|
| 1 | [2026-11-05](runs/2026-11-05-first.md) | probe `passed` in 3.8 s (driver 610.74, capability 7.5); XPU image refused `gpu-backend-mismatch`; corpora 99 s; pretrain 6.66M parameters on 5M tokens in 7 min 05 s, loss 7.18 → 0.27; LoRA on 300 examples in 43 s, loss 0.51 → 0.18; both `cuda:0`, `float32`, accepted |

# 21 — academia from the pin

The run that batch academia-pin asks for before it closes (OQ-79, batch 3): what the suite
cannot show. drome on homelab takes academia from `tools/academia.pin` (FS-957, FS-958), installs
it as a Tool, and trains the tiny model through it on homelab's Arc GPU (FS-806). Then `drome
tool check` on the pinned image must write no `fail` (FS-803).

## Files

- [`datasets.yaml`](datasets.yaml): `pin-close-base`, which holds the tiny model's weights, and
  `pin-close-pairs`, which holds the two training examples in [`pairs/`](pairs). Both are public.
- [`model.yaml`](model.yaml): `tiny-pin` version 1. Its weights are `test/fixtures/tiny-llama`
  packed by academia 0.10.0's `academia pack`.
- [`install-spec.yaml`](install-spec.yaml): the server's part of the Tool `academia`, one Arc
  GPU per call.
- [`job.yaml`](job.yaml): `pin-close`, one program node in the academia image, which runs
  `drome-call ... academia.train args.json` on `tiny-pin` and `pin-close-pairs` and publishes the
  weights.

## Running it

On homelab, with drome built from `main` and running as `drome.service`, from a checkout's root.
The run of 2026-12-03 took academia from Gitea and needed `SSL_CERT_FILE` naming its certificate.
Since 2026-12-22 the pin names a public registry, and the take needs neither:

```bash
DROME_ACADEMIA_PIN=tools/academia.pin python3 test/support/academia_pin.py
cd test/examples/21-academia-pin
sudo ctr -n drome run --rm --mount type=bind,src=$PWD/../../fixtures/tiny-llama,dst=/in,options=rbind:ro --mount type=bind,src=$HOME/pin-close,dst=/out,options=rbind:rw academia:0.10.0 pin-close-pack academia pack /in /out/tiny.tar
drome apply datasets.yaml
curl -s --unix-socket /run/drome/api.sock -X POST -T ~/pin-close/tiny.tar http://drome/v0/datasets/pin-close-base/items
for f in pairs/*.json; do curl -s --unix-socket /run/drome/api.sock -X POST --data-binary @$f http://drome/v0/datasets/pin-close-pairs/items; done
drome apply model.yaml
drome install --image academia:0.10.0 --name academia --state-mib 4096 --spec install-spec.yaml -- academia serve
drome apply job.yaml
drome tool check --image academia:0.10.0 -- academia serve
```

- **The tiny model's digest:** put it in `model.yaml` if a later academia packs it to different
  bytes.
- **The image's name:** the install and the job name the image without its digest, since drome
  does not take `name@sha256:…` (finding 1). The take has already checked the digest.

## Iterations

| # | Run | Result |
|---|---|---|
| 1 | [2026-12-03](runs/2026-12-03-closing.md) | drome at dc70722 took academia 0.10.0 by its pin and trained the tiny model through the Tool on `xpu:0` in 14 s, and `academia.json` names the base and both examples. Both tool checks wrote no `fail`. Two findings. |

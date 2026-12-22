# 19 — academia's tools, started by drome and at an endpoint

The run that area 10.8 asks for before batch tools closes (OQ-73, issue #276): what the suite
cannot show. academia's `train`, `pretrain` and `corpus` are tools of one MCP server, `academia
serve` (academia 0.8.0), written to [specs/TOOLS.md](/specs/TOOLS.md). One job makes a tiny model
and tunes it with them, twice: through **started Tools** on homelab's Arc GPU, and through the
**same tools at an endpoint** on a second host, desktop's GTX 1650, served from academia's CUDA
image with no drome and called from homelab's drome.

## Files

- [`datasets.yaml`](datasets.yaml): `tools19-seeds`, public; its items are the 103 valid Job
  manifests of [example 13's `seeds/`](../13-pretrain/seeds).
- [`tools-started.yaml`](tools-started.yaml): the Tools `corpus`, `pretrain` and `train`, each
  with `server: { image: academia:0.8.0, command: [academia, serve] }`. The two that train
  declare one Arc GPU and `/state` for their checkpoint, keyed by the arguments that make the run.
  None declares a description or parameters: drome reads them from the server.
- [`tools-endpoint.yaml`](tools-endpoint.yaml): the same three as their next version, each only
  `endpoint: mcp://127.0.0.1:8765/mcp`.
- [`job.yaml`](job.yaml): `academia-tools`, four program nodes, each one `drome-call`:
  `text` (`corpus`, 20,000 manifests as text) and `examples` (`corpus`, 300 repair examples) from
  the seeds; `pretrain` (`pretrain` on text's item, 5M tokens in windows of 2,048); `tune`
  (`train` on pretrain's weights and the examples, two epochs of LoRA). The sizes are
  [example 15](../15-cuda-desktop/README.md)'s. The file is the same for both forms: a node
  names a Tool, and the Tool's version says where it runs.

## Running it

On homelab, with drome built from `main` at batch tools part B and `academia:0.8.0` in
containerd's namespace `drome`:

```bash
drome apply datasets.yaml
drome dataset import tools19-seeds ../13-pretrain/seeds
drome apply tools-started.yaml
drome apply job.yaml
```

For the endpoint, on the second host, from `academia:0.8.0-cuda` with the GPU given to the
container and a directory for `/state`:

```bash
academia serve --http 0.0.0.0:8765 --state /state --device cuda:0
```

`--device` matters: a server at an endpoint trains on `cpu` unless told otherwise. From homelab,
`drome tool check mcp://<address>/mcp --call corpus args.json --artifact seeds` says whether the
server keeps the tool specification before any job uses it. Then `drome apply
tools-endpoint.yaml` and `drome apply job.yaml` again, its version raised.

## Iterations

| # | Run | Result |
|---|---|---|
| 1 | [2026-11-23](runs/2026-11-23-first.md) | Started Tools on the Arc: four nodes in 15 min 41 s, 6.66M parameters, pretrain loss 7.18 → 0.268, tune 0.369 → 0.177. The endpoint on the GTX 1650: the same job in 8 min 52 s on `cuda:0`, loss 7.18 → 0.268 and 0.322 → 0.182; its first try trained on `cpu`. Four findings on the way. |

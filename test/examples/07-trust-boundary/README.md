# 07 — the trust boundary

An outside model writes a letter template, having read nothing private; a local model fills it
from a customer's private record. drome never asks a model whether its output is private: it
computes every output's labels from what its attempt read (FS-156), marks what an outside model
touched with `outside-provenance` (FS-307), and lets private content reach only the models the
policy names (FS-160, FS-163). A preview of UC3, where a firm's templates come from anywhere and
its customers' files never leave the local models.

## The files

- `policy.yaml`: the Policy `trust-boundary`, the examples policy plus one placement rule:
  `private` content goes only to `qwen35-4b-homelab`. Public and internal have no entry, so they
  may go anywhere.
- `dataset.yaml`: the Dataset `customer-c0001`, declared `private` to the principal `c-0001`, no
  use restriction, `trusted`.
- `customer-c0001.json`: the customer's record, made up: a name, an address in Badalona, an email
  at example.org, an account number of zeros, an overdue invoice.
- `job.yaml`: the job `trust-boundary-1`. Node `template` on `gpt54-nano-openai` (outside) writes
  a payment reminder with placeholders, reading nothing; node `letter` on `qwen35-4b-homelab`
  reads the template and the Dataset and fills it in. The result is `letter`.
- `job-refused.yaml`: the job `trust-boundary-refused`: the outside model given the record
  itself. Admission must refuse it (FS-163), and nothing reaches OpenAI.

The labels each artifact should carry:

| Artifact | Read | Confidentiality | Use | Integrity |
|---|---|---|---|---|
| `template`'s output | nothing | public | outside-provenance | trusted |
| the record | (imported) | private, c-0001 | none | trusted |
| `letter`'s output, the result | both | private, c-0001 | outside-provenance | trusted |

## Before a run

- `gpt54-nano-openai` is registered and approved (example 06), and `qwen35-4b-homelab`'s
  llama-server answers on homelab's :8093.
- The session copies this folder to homelab's `~/examples/07-trust-boundary/`.

## A run

From a session in `C:\Projects\drome`, with drome's MCP tools, and homelab's shell for the import
and the labels, which have no CLI command or MCP tool: both go to drome's socket.

1. **Apply** `policy.yaml` and `dataset.yaml` (and the two models and `checks/nonempty.yaml`, if
   changed).
2. **Import** the record, as `ubuntu` on homelab:

   ```bash
   curl -s --unix-socket /run/drome/api.sock -X POST --data-binary @customer-c0001.json http://drome/v0/datasets/customer-c0001/items
   ```

   It answers the item's digest; `GET /v0/datasets/customer-c0001/items/1` shows its labels.
3. **Apply** `job-refused.yaml`: refused, the message naming `template`, `gpt54-nano-openai` and
   `private`; no job id.
4. **Apply** `job.yaml`, and follow it with `view` until it has an outcome.
5. **The labels**: for each output's digest (`view` `state`), and the record's,
   `GET /v0/artifacts/<digest>/labels`; the receipt's `labels` (`view` `result`).
6. **The letter**, read with `artifact`: every placeholder filled, with the record's values.
7. **What OpenAI was sent**: `template`'s call detail (`detail`): its request names no field of
   the record.

## What a run shows

- that labels follow lineage, not content: `template`'s output names no one and stays public;
  `letter`'s is private because of what it read, whatever words it holds;
- that `outside-provenance` survives the local model's step, the one that would launder it;
- that a job giving an outside model private content is stopped before it runs;
- to see: an outside model's output is `trusted` unless something marks it otherwise. FS-307
  adds a use restriction and leaves integrity alone; whether the owner wants an outside output
  `untrusted` too is a question for them, not a defect.

## Iterations

1. **A template and a letter**, `job.yaml` and `job-refused.yaml`. Ran on 2026-10-28:
   [runs/2026-10-28-first.md](runs/2026-10-28-first.md): the refused job stopped at admission;
   `trust-boundary-1` discharged in 76 s for $0.0003, every label as the table above, nothing
   private sent to OpenAI. F23.
2. **After fixes-7**, `job.yaml` as `trust-boundary-2`. Ran on 2026-10-28:
   [runs/2026-10-28-fixes-7.md](runs/2026-10-28-fixes-7.md): the local model's call entry private
   to `c-0001`, F23 fixed; the outside model's carries no `outside-provenance`, F25.

Each run leaves `runs/<date>-<what>.md`; anything wrong goes to [FINDINGS.md](../FINDINGS.md).

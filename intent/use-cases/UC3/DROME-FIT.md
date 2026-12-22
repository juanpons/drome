# UC3 — how drome fits

**Status: verified by the owner, 2026-09-23.** A reading by claude-opus-5, 2026-09-17. It reads the scenario in [USE-CASE-DESCRIPTION.md](USE-CASE-DESCRIPTION.md) under [ALTERNATIVE-1](../../ALTERNATIVE-1.md). Checked on 2026-09-18 against the direction chosen in [INTENT.md](../../INTENT.md), "The chosen direction"; points since overtaken are marked where they stand.

## How drome would handle it

The job's graph splits along the trust boundary. Nodes on one side may use remote models and
see no private data. Nodes on the other side see private data and use only local models:

```
            ┌───────────────── cloud side: no private data ─────────────────┐
public law, firm's own precedents,
synthetic examples ──► draft template ×n ──► fuse ──► template library
            └───────────────────────────────────────────────┬───────────────┘
                                                            │ (reference)
            ┌───────────────── local side: private data ────▼───────────────┐
customer file ──► extract facts ──► fill template ──► check ──► lawyer review ──► [effect] deliver
            └───────────────────────────────────────────────────────────────┘
```

This is the pattern of candidate #108: a stronger model writes a reusable artifact that
cheaper models apply. Here, though, the split is forced by trust, not chosen for cost.

Where drome's intent bears on it:

- **Private data never reaches the cloud, and policy enforces it.** The base policy means
  nothing leaves unless a task intends to send it. That is necessary but not enough here,
  because a template request to a remote model is intended. The firm's policy adds the real
  rule: content derived from private data may be sent only to local models (#109). The
  policy is checked when the job is submitted and again on every outbound call, and it
  cannot be overridden by a job declaration.
- **Classification follows lineage.** A node's output is private if any of its inputs was
  private. Lineage already records what was derived from what, so drome can carry the label
  forward automatically. A node with a private input cannot be placed on a remote model,
  whatever the declaration says.
- **Every channel is checked, not only the prompt.** Tool arguments, logs, messages between
  tasks, and cache keys can all leak (#226). A request for a template written by an agent
  that has already read a customer file is tainted too, even if it names no one. Disclosure
  is judged over everything released across tasks, not one request at a time (#232).
- **Customers are separate principals.** Cached context on local servers is partitioned by
  customer, so one customer's file never warms another's request (#55).
- **Escalation stops at the boundary.** When a local model is unsure, the task cannot
  escalate to a remote model. It escalates to a lawyer, as a blocked task (#107).
- **Checks run locally.** Deterministic checks come first: every placeholder filled, names
  and dates consistent, required clauses present. A local judge comes after them (#8, #30).
  Delivering a document to a customer is an effect behind a lawyer's approval.
- **Measured before it is trusted.** Each kind of document is handled by local models only
  once their filled output has met a declared service level on that kind of document (#118).

## What UC3 raises

- **Classifying data on the way in.** Something has to label a customer file as private when
  it arrives, and the label must not depend on an agent's judgment. ALTERNATIVE-1 now proposes
  that data is labelled by the declared source it arrives through, that unlabelled data gets
  the most restrictive labels, and that a classifier may propose a stricter label but never a
  looser one.
- **Declassification.** Redacted or synthetic examples derived from customer files would help
  remote models write better templates. But a redaction produced by a local model is still
  derived from private data. ALTERNATIVE-1 now makes release a declared declassification
  step: gated, recorded in lineage, and either approved by a person or a deterministic
  transform the policy names. Whether the firm allows it at all is still its policy.
- **What a template is.** Free text with gaps, or a structured document with typed slots and
  conditions. The more structure a template has, the more of the filling can be deterministic
  and the less the local model has to get right.
- **Erasure and append-only records.** The firm may have to delete a customer's data. Lineage
  and the effect record are append-only (#179, #231) and would contain that data. The
  lineage record may need to hold references to private data rather than the data itself,
  so the data can be deleted while the record stays intact. ALTERNATIVE-1 now proposes this,
  under "Lineage is labelled too": lineage keeps a reference and a digest, and the payload can
  be deleted.
- **Where lineage lives.** Lineage for private tasks is itself private and must stay local.
  ALTERNATIVE-1's "Where logs live" now proposes that execution detail stays on the host that
  ran it — here the firm's own — with only an opaque reference in the central log.
- **Responsibility.** The lawyer approves what goes to the customer. What drome records
  about how a document was produced is part of what the lawyer relies on. Since 2026-09-18
  that record is the document's receipt, which states what was checked and what was not.

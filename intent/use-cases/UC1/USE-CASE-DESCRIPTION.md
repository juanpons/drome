# UC1 — a product's own local model, with an MCP and skills

**The owner's scenario, 2026-09-17; verified 2026-09-23.** How drome would handle it is in [DROME-FIT.md](DROME-FIT.md).

Company A wants to embed a **small local model** in its product. The model is:

- **fine-tuned** on the product's operation manual
- able to **configure the product through an MCP server**, which can also be reached from
  outside the product

Alongside the MCP server, the product exposes **skills** that encode standard procedures,
such as **backup and restore** or **configuring complex features**.

The starting material is:

- product manuals
- product incidents
- test plans
- internal R&D documents

# <img src="drome-title.png" alt="drome" width="400">

> from *dromos* = racing course

**drome** lets you talk to your agents, local and remote, and have them work as a Team.

It provides your agents controlled access to peripherals.

From your session (in Claude Code, Codex, ...) you can use **drome**'s skills in plain words to:
- add local and remote agents
- assign jobs or schedules to the agents
- create **agora** conversations between agents and with yourself
- provide secure shared web access to your agents using **panorama**
- tune or create your own models in **academia**

You can also give your agents direct control over peripherals. Driver MCP tools are provided for **windows-pc**, **android-phone**, **webos-tv**, **jumping-sumo** and **m5stack-sticks3**.

Jobs run on their own, with smarter, more expensive agents directing local or cheaper ones.

If an agent needs help, it asks another agent, your session or you, and carries on.

Nothing happens that you did not allow: tools and permissions are set in the job before it starts, preventing approval fatigue.

**drome** is written in Rust, and runs in Linux as a service. Multihost is work in progress.

<p><br><img src="drome-d.png" alt="" width="16"><br><br></p>

**drome**'s backend works as a lineage-based DAG for agentic tasks, supported by a graph manifest.

- Agents can add nodes to the graph, so the graph is dynamic. All changes are traceable.
- Guardrails include policies, cost caps and deadlines. For security, agents can only talk to the outside world via tools, and they cannot hold secrets. 
- Nothing comes out of **drome** unless explicitly stated in the manifest.

Runtime dynamics have been derived from a wide corpus of references, starting with Stanford CS329A and related papers found at Semantic Scholar and arXiv, and including public documentation about Hermes, Pi, DeepSeek Harness, LLM Blender and other harnesses.

You can call **drome** as an MCP server (revisions 2025-06-18 and 2026-07-28), on its own machine or over ssh, through its CLI or its Python client, or straight through its HTTP API on a local socket.

<p><br><img src="drome-d.png" alt="" width="16"><br><br></p>

The **drome** project is also a study of the agentic SDLC.

Development follows Google and Anthropic SDLC papers, and the context is built on Karpathy's LLM Wiki concept.

context → intent → specs → tests → code → deploy → maintain

The first alpha (0.1.0) took ~4 weeks to build. Used 20-30 man hours (1 human) and 5B tokens ($2.3K).

My home lab includes an 18-core 96GB RAM NUC, two gaming desktops (12GB RX6700XT, 4GB GTX1650), and a standard laptop where I run my sessions.

Agents tested, remote: Claude (headless and API), GPT, gpt-oss on Groq and Kimi through OpenRouter. Local: Qwen, Devstral, Inkling and Olala on the NUC's Intel Arc iGPU, and Gemma on the two desktops.

<p><br><img src="drome-d.png" alt="" width="16"><br><br></p>

## Status

**Alpha.** The current release is `drome-v0.2.0`. Jobs, models, checks, tools, schedules,
conversations and the skills all work and are covered by the behaviour tests. The manifest format
is `drome/v0`, and it may still change between releases.

Not yet: more than one host, systems other than Linux on x86_64, and pulling the images your
checks, programs and tools name (you bring those into containerd yourself; agents need none).

## Install

**drome** runs on one Linux machine (x86_64, Ubuntu 24.04 or another system with glibc 2.39 or
newer) with containerd 2.x. Download and unpack it:

```bash
curl -fLO https://github.com/juanpons/drome/releases/download/drome-v0.2.0/drome-0.2.0-x86_64-linux.tar.gz
mkdir -p ~/drome/bin && tar -xzf drome-0.2.0-x86_64-linux.tar.gz --strip-components=1 -C ~/drome/bin
```

[Getting started](https://github.com/juanpons/drome/wiki/Getting-started) has every step to make
it run: the groups for containerd and drome, the service, checking it, upgrading
and uninstalling. It takes about fifteen minutes.

## Quick start

Connect your assistant to drome. With Claude Code, on drome's own machine:

```bash
claude mcp add drome -- ~/drome/bin/drome mcp
```

From another computer, over ssh:

```bash
claude mcp add --scope user drome -- ssh -o BatchMode=yes <host> drome/bin/drome mcp
```

More about [Connecting](https://github.com/juanpons/drome/wiki/Getting-started#7-connect-your-assistant).

Start a session in Claude Code and say:

- *Install drome's skills.*

The assistant writes them into `.claude/skills/` in the session's running folder. If you install
them under `~/.claude/skills/`, they reach every project.

Then ask in plain words:

- *Add the model my Ollama serves to drome.*
- *Have three models agree on a name for my project.*
- *Run that every Monday at 9.*
- *Fine-tune a small local model on these examples.*
- *Reach me on my phone when you need an answer.*

More about [Skills](https://github.com/juanpons/drome/wiki/Skills).

Underneath, everything is a YAML file.

This one declares a model you run yourself and gives it a job:

```yaml
apiVersion: drome/v0
kind: Model
metadata: { name: qwen3-4b-local, version: 1 }
spec:
  endpoint: http://127.0.0.1:11434/v1      # your model server
  model: qwen3:4b                          # the server's own name for the model
  contextWindow: 32768
  timeoutSeconds: 120
  price: { inputPerMTok: 0, outputPerMTok: 0 }
---
apiVersion: drome/v0
kind: Job
metadata: { name: hello, version: 1 }
spec:
  nodes:
    - name: hello
      executes: agent
      model: qwen3-4b-local
      task: Introduce yourself in two or three sentences.
  budget: { costCapUsd: 0.01, deadlineSeconds: 600 }
```

You can also apply the file using CLI, to make it run:

```bash
drome apply hello.yaml          # answers with a job id
drome view <job> --show result  # its outcome, receipt and the result's digest
drome artifact <digest>         # what the model wrote
```

More about the [CLI](https://github.com/juanpons/drome/wiki/MCP-and-CLI#the-cli).

[Your first job](https://github.com/juanpons/drome/wiki/Your-first-job) walks
through it.

## Documentation

The [user guide](https://github.com/juanpons/drome/wiki/Home) is this repository's wiki:

| Page | Content |
|---|---|
| [Getting started](https://github.com/juanpons/drome/wiki/Getting-started) | Install, run as a service, connect an assistant, upgrade, uninstall. |
| [Your first job](https://github.com/juanpons/drome/wiki/Your-first-job) | Add a model, run the hello job, read its result and receipt. |
| [Skills](https://github.com/juanpons/drome/wiki/Skills) | What each skill does and what to say to your assistant. |
| [Tutorials](https://github.com/juanpons/drome/wiki/Tutorials) | Worked examples, one idea at a time. |
| [Concepts and Manifests](https://github.com/juanpons/drome/wiki/Concepts-and-Manifests) | How a job is admitted, run and recorded; every manifest kind. |
| [Tools](https://github.com/juanpons/drome/wiki/Tools) | Core tools<ul><li>[agora](https://github.com/juanpons/drome/wiki/Agora): conversations between models</li><li>panorama: shared web access for agents</li><li>[academia](https://github.com/juanpons/drome/wiki/Academia): fine-tuning and pretraining of small models</li></ul>Driver tools<ul><li>[windows-pc](https://github.com/juanpons/drome/wiki/Windows-pc): screen, camera, microphone, mouse and keyboard of a Windows computer</li><li>[android-phone](https://github.com/juanpons/drome/wiki/Android-phone): photos, speech and texts with a person on their phone</li><li>webos-tv: video and streams on an LG TV</li><li>[jumping-sumo](https://github.com/juanpons/drome/wiki/Jumping-sumo): driving a Parrot Jumping Sumo mini-drone and seeing through its camera</li><li>m5stack-sticks3: an M5Stack StickS3 device</li></ul> |
| [MCP and CLI](https://github.com/juanpons/drome/wiki/MCP-and-CLI) | The MCP tools, CLI commands and Python client, side by side. |
| [Installation](https://github.com/juanpons/drome/wiki/Installation) | Every option of the service, GPUs, KVM, and connecting other clients. |
| [Troubleshooting](https://github.com/juanpons/drome/wiki/Troubleshooting) | Reading refusals and failures, and fixes for common problems. |

## Project structure

| Path | What it is |
|---|---|
| [`raw/REFERENCES.md`](raw/REFERENCES.md) | The bibliography of the source material the context was distilled from. |
| [`context/`](context/index.md) | What the corpus establishes, distilled one concept per file, including the [problems](context/problems/index.md) **drome** addresses. |
| [`intent/`](intent/INTENT.md) | What **drome** will do and why: the intent, the [DAG](intent/DAG.md), alternatives, differentiation and [use cases](intent/use-cases/README.md). |
| [`specs/`](specs/) | The [functional specs](specs/FUNCTIONAL-SPECS.md) and the [behaviour specs](specs/BEHAVIOUR-SPECS.md) (Gherkin), the [architecture](specs/ARCHITECTURE.md), the manifest [schema](specs/SCHEMA.yaml) and the [tool specification](specs/TOOLS.md), for writing new tools. |
| [`test/`](test/) | The behaviour tests, run with `behave`: `features/` generated from the Gherkin, by section; `steps/` and the test `doubles/`; [`GATE`](test/GATE) lists the areas built. [`examples/`](test/examples/README.md) holds worked examples run on my home lab, each with its run notes. |
| [`code/`](code/) | The implementation, in Rust, and the Python client; `unit-tests/` holds tests across crates. The [plan](code/PLAN.md) says how the specs become code and when it is tested. |
| [`tools/`](tools/README.md) | The tools, each in a folder of its own with its code, tests and README: [`academia/`](tools/academia/), [`android-phone/`](tools/android-phone/), [`jumping-sumo/`](tools/jumping-sumo/) and [`windows-pc/`](tools/windows-pc/). **agora** is part of drome's code, in [`code/crates/agora/`](code/crates/agora/). Beside them, drome's own scripts: [`python/`](tools/python/) checks the specs and chooses what CI runs, [`ci/`](tools/ci/) is for the CI machines, and [`claude/`](tools/claude/) holds the briefs of the tester and coder sessions. |

## The drome family

| Project | What it is |
|---|---|
| **drome** (this repository) | Runs agentic work as a graph of models and programs, under budgets, checks and policies. |
| [dromos](https://github.com/juanpons/dromos) | A research operating system for agents, on which drome's parts will run as separate services. |

## Community

To report a bug or propose a change, open an issue. A pull request comes only after that: a
change is agreed in its specs before any code is written.

- **Ask** a question or share an idea in [Discussions](https://github.com/juanpons/drome/discussions).
- **Report** with an issue. Say whether it is a bug, a defect in the specs or an enhancement, what
  you did, what drome did, and what the specs say.
- **Report a security problem** [privately](https://github.com/juanpons/drome/security/advisories/new), not
  in an issue.
- **Change** the specs before the code. This project is spec-driven: a proposal starts as an
  issue; once agreed it becomes functional and behaviour specs in [`specs/`](specs/), then tests,
  then code. [PLAN.md](code/PLAN.md) describes the flow, and [OPEN.md](OPEN.md) records the
  design questions.
- **Check** before an agreed pull request: the spec checks in [`tools/python/`](tools/python/README.md)
  and the behaviour tests in `test/` must pass.

Contributions are accepted under the project's license.

## License

[Apache License 2.0](LICENSE). Third-party code this repository carries is listed in [NOTICE](NOTICE).

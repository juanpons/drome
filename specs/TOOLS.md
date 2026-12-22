# drome — the tool specification

**Status: approved by the owner, 2026-11-21, with section 10; T-15 and T-16 drafted 2026-11-25
with section 11 (OPEN.md, OQ-79), for the owner's review; T-17 drafted 2026-11-28 with
section 12 (OQ-79, 4a); T-18 drafted 2026-12-02 with area 12.3.** Written with section 10 of
[FUNCTIONAL-SPECS.md](FUNCTIONAL-SPECS.md), from the owner's decisions on [OPEN.md](/OPEN.md),
OQ-73 (issue #276). This file is for the author of a tool. It is the single source of what a tool
must do: the specs cite its rules and do not repeat them, `drome tool spec` prints it, and
`drome tool check` tests a server against it (FS-799 to FS-802).

## What a tool is

A tool is a server of the [Model Context Protocol](https://modelcontextprotocol.io) (MCP), and
nothing else. Any MCP client can use it with no drome, and drome can use any MCP server that keeps
the rules below. A tool does not know drome: it never calls drome, and drome's labels, approvals
and classes are drome's own, set in the `Tool` manifest of the person who adopts the tool.

A `Tool` manifest is one server: it says where the server is and lists its **calls**, the tools
of the server drome may call, each with its class. A tool may bring that manifest itself, with
its calls and nothing of where it runs, and a skill that tells a session how to use it (T-15,
T-16). They are files it serves to whoever asks; serving them is not knowing drome.

A tool is run in one of two ways, and is the same program in both:

- **At an endpoint.** Its owner keeps it running, on any host, and it speaks MCP's Streamable
  HTTP transport. A `Tool` manifest names it as `endpoint: mcp://<host>:<port>/<path>`.
- **Started by drome.** A `Tool` manifest names an image and a command (`server`), and drome
  starts the command in a unit for each call, speaking MCP's stdio transport. The unit has the
  processors, memory and GPUs the manifest declares, no network, and is removed after the call.

A tool that offers both takes its transport from its command line.

## The rules

Each rule is numbered and is tested by `drome tool check`. Rules T-1 to T-5 and T-14 bind every
tool; T-6 to T-10 a tool whose calls may run longer than a minute; T-11 and T-12 a tool that
takes or makes data too large for a call's JSON; T-13 a tool drome starts; T-15 and T-16 a tool
that brings its own manifest and skill, and the check writes them `skipped` for one that does
not. T-17, for a call a Check names, and T-18, for an image that computes on a GPU, are the
rules the check does not test.

The rules say what a tool **made for drome** does. drome also calls an MCP server that was not:
one that speaks a single revision is called in it, and failing a rule here stops no `Tool` from
being applied or called (FS-763, FS-764). The check says whether a server was made to these
rules, not whether drome can call it.

### Every tool

- **T-1. The modern revision, with no handshake.** The server answers a request of MCP's
  revision `2026-07-28` — its version, the client's capabilities and the client's name in the
  request's `_meta` — with no `initialize` before it. Over HTTP, drome's requests carry the
  revision's headers too, `Mcp-Name` as FS-955 and FS-956 have it, and a server may refuse one
  whose header and body differ.
- **T-2. `server/discover`.** The server answers `server/discover`, listing `2026-07-28` among
  the versions it supports.
- **T-3. A version it does not speak.** A request in another version is answered with the
  JSON-RPC error `-32022`, its `data.supported` listing the versions the server speaks, which
  are both of T-1's and T-14's.
- **T-14. The revision before, with its handshake.** The server also answers a client that
  opens with `initialize` at the revision `2025-06-18`: the handshake, answering that version,
  then `tools/list` and `tools/call` as that revision has them, each call answered as the same
  call of the modern revision that declares no tasks is (T-7). A client someone already has,
  which may speak the older revision alone, can so use the tool with no drome. Numbered last
  because it was added last (the owner, 2026-11-24).
- **T-4. Every tool describes itself.** `tools/list` gives each tool a `description` that is not
  empty and an `inputSchema` that is a JSON Schema whose `type` is `object`. drome reads them
  once, when the `Tool` is applied, and offers them to models unchanged; a description is
  written so that a model calls the tool right the first time.
- **T-5. A result says it is complete.** A `tools/call` that ends in the call is answered with
  `resultType` `complete`. A tool's own failure is a result with `isError: true`, never a
  JSON-RPC error; where the tool knows why it failed, the result's `_meta` holds `drome/class`:
  `transient` (trying again may work), `capability` (this tool cannot do it),
  `underspecified` (the arguments do not say enough), or `budget`, with a text beginning
  `memory`, for a tool drome started that stops before its unit's memory limit (FS-382).

### A tool whose calls run long

A call that may take longer than a minute is kept as a **task** of MCP's extension
`io.modelcontextprotocol/tasks`: the call is answered with a task at once, and the client asks
`tasks/get` until the task has ended. No connection is held open, so the run survives a network
fault and a restart of the client.

- **T-6. A task, for a client that declares tasks.** To a `tools/call` that declares the
  extension, a long call is answered within 30 seconds with `resultType` `task`.
- **T-7. No task for a client that does not.** To a `tools/call` that does not declare the
  extension, the server answers the result itself or the JSON-RPC error `-32021`, whose
  `data.requiredCapabilities` holds the extension, and never a task. `drome tool check` sends such a call and closes it within 30
  seconds; a request its client closed is cancelled, and its work stops. A tool that would have
  such a client use its long calls may answer the result at once, naming the run by a key, and
  offer tools that read and stop a run by that key, as academia's `view` and `cancel` do
  (FS-859 to FS-862): the result is complete, and the run is the server's.
- **T-8. One call, one run.** A `tools/call` whose `_meta` holds `drome/idempotencyKey` and that
  is sent again with the same key while its run is kept is answered with the same task: the same
  `taskId`, and no second run.
- **T-9. A cancelled run stops.** After `tasks/cancel`, the task's status is `cancelled` within
  30 seconds, and the work has stopped.
- **T-10. A task lives as long as its run.** A task that is `working` has `ttlMs` `null`. A
  task's `statusMessage` says how far the run is, in one line; it is the only progress a client
  is shown.

A run that is retried is a new call with a new key. A tool that can resume keeps its checkpoint
under the call's content — the tool, its arguments and the artifacts it names — or under the
part of it a resumed run depends on, and finds it again there. A tool drome starts is given `/state` for this (T-13).

### A tool that takes or makes large data

Arguments and results are JSON. Bytes too large for them travel beside the call, by digest, and
drome carries them both ways.

- **T-11. Named artifacts.** An argument that is the object `{"artifact": "sha256:<hex>",
  "bytes": <n>}` names an artifact the tool reads: at an endpoint, from what was `PUT` to
  `<endpoint>/artifacts/<hex>`; started by drome, the file `/artifacts/<hex>`. A result names
  an artifact the tool made by the same object in its `structuredContent`: at an endpoint, served
  by `GET <endpoint>/artifacts/<hex>`; started by drome, written as the file `/out/<hex>`.
  `drome tool check` sends an artifact of its own, as a list of one where the tool's
  `inputSchema` types that argument an array. A tool that refuses those bytes keeps this rule
  by answering an error result whose `_meta` holds `drome/complaint` with that artifact's
  digest as `artifact`: the complaint shows it read them. Any other error fails the rule.
- **T-12. The artifact routes.** An endpoint tool answers, under its endpoint, `HEAD
  /artifacts/<hex>` with 200 when it holds those bytes and 404 when it does not; `PUT
  /artifacts/<hex>` by storing the body, and with 400, storing nothing, when the body's SHA-256
  is not `<hex>`; and `GET /artifacts/<hex>` with the bytes. `drome tool check` sends one
  `PUT` whose body does not match its address, to see it refused. The routes take the same
  `Authorization` as the endpoint.

A client that is no drome may not be able to make these requests. An endpoint tool may, beside
the routes and never in their place, take a file of a folder its owner started it with where it
takes an artifact, and write what it makes there, as `academia serve --files` does (FS-863,
FS-864). drome names artifacts, not paths.

### A tool drome starts

- **T-13. stdio, and nothing else on standard output.** The command speaks MCP's stdio
  transport: requests on standard input, answers on standard output, and anything else — logs,
  progress — on standard error. It ends when its standard input closes. Its unit has the
  directories `/artifacts` (read-only), `/out` and, where the manifest declares `stateMiB`,
  `/state`, which holds what an earlier call of the same content left, or of the same
  arguments the manifest's `stateKey` names, and is removed when such a
  call's result is not an error, or when no call has opened it for 30 days.

### A tool that brings its manifest and its skill

A drome installs such a tool in one step: it reads both from the server, and its owner writes no
manifest (section 11 of the specs). Both are served as MCP resources, listed by
`resources/list` and read by `resources/read`.

- **T-15. The tool's manifest.** The server lists the resource `drome://tool.yaml`, of type
  `application/yaml`, and answers its read with one text: a `Tool` manifest with `apiVersion:
  drome/v0`, `kind: Tool`, `metadata.name`, the name the tool suggests, and `spec.calls`, and
  nothing else (SCHEMA.yaml, `toolTemplate`). Each call is named as `tools/list` names it and
  gives its `class`, `reads` or `acts`, and for a call that acts its `riskClass` and its
  `compensation`. It names no endpoint, image, credential, resources or labels: those are the
  installing owner's. A call the manifest lists that `tools/list` does not fails the rule.

  ```yaml
  apiVersion: drome/v0
  kind: Tool
  metadata: { name: panorama }
  spec:
    calls:
      messages: { class: reads }
      post:
        class: acts
        riskClass: send-outside
        compensation: { reason: A posted message cannot be taken back. }
  ```

- **T-16. The tool's skills.** Each skill is served under `skill://<name>/`, its `SKILL.md` of
  type `text/markdown`, beginning with YAML frontmatter whose `name` is `<name>` and whose
  `description` is 1 to 1,024 characters, as the Agent Skills specification has it. A skill's
  other files are resources under the same `skill://<name>/`.

A drome keeps what it read when the tool was installed, each call's description and parameters
among it, and refuses a server that later serves others until its owner installs it again. So
these, the manifest and the skills change only with a new version of the tool.

### A tool whose call judges

A drome Check may name a call of a tool in place of a program (area 12.1 of the specs): drome
makes the call with the output it judges, and the cases where it has them, and reads the call's
result as the Check's. Such a call needs no other knowledge of drome.

- **T-17. A call that judges.** It takes what it judges as an artifact (T-11, T-12), and the
  cases, where it is given them, as one artifact of JSON lines, `{"case": <number>, "item": <the
  case>}`. It answers in its `structuredContent` one of `{"result", "why"}`; `{"results":
  [{"case", "result", "why"}]}`, one result for each case it was given; or `{"answers":
  [{"case", "answer"}]}`, or `{"answers": <artifact>}` holding those as lines. A `result` is
  `pass`, `fail` or `undecided`. It fails as any call does (T-5). `drome tool check` does not
  judge T-17: which calls judge, and what a passing answer is, are the Check's to say.
- **T-18. A GPU, declared by the image.** An image whose programs compute on a GPU declares it by
  three labels of its configuration: `org.drome.gpu.backend`, the backend they use, such as `xpu`
  or `cuda`; `org.drome.gpu.userspace`, the user-space libraries it holds, as text; and
  `org.drome.gpu.probe`, a JSON array of strings, a command that exits 0 only where the GPU it is
  given computes as the CPU does. drome places and probes a unit by them (FS-584 to FS-589,
  FS-604); an image without the probe label makes no claim, and is never placed on a GPU by it.
  `drome tool check` does not judge T-18: a probe needs the host's GPU.

## What drome decides, not the tool

- **The class.** Whether a call `reads` or `acts` is the manifest's; a server's annotations are
  not read for it (FS-25). A tool's own manifest (T-15) proposes it, and the person who installs
  the tool is shown it.
- **Labels.** What a tool's results carry is the manifest's `source` (FS-157); what may be sent
  to it is checked before each call (FS-162).
- **Custody.** A tool on the owner's own hosts is in the owner's custody. A tool anyone else
  runs is declared `outside: true`, is approved by the owner for each project, and marks what is
  made with it (FS-307, FS-308).
- **The credential.** A manifest's `credential` is sent as `Authorization: Bearer` to the
  tool's endpoint and its artifact routes, and nowhere else (FS-58, FS-59).

## Checking a tool

```
drome tool check mcp://host:8080/mcp
drome tool check mcp://host:8080/mcp --call train args.json --artifact model
drome tool check --image academia:0.8.0 -- academia serve
drome tool check --image academia:0.8.0 --namespace academia-ci -- academia serve
```

One line is written for each rule, `pass`, `fail` with what was observed, or `skipped` with why;
the exit status is 0 when no rule failed. The check needs no drome serving. `--image` names an
image of containerd's namespace `drome`, or of the one `--namespace` names. A tool that asks
for a credential is checked with it in the environment variable `DROME_TOOL_CREDENTIAL`, which
the check sends as `Authorization: Bearer` to the endpoint and its artifact routes; it is never
written on the command line.

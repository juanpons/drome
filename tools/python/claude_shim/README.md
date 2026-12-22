# claude_shim — Claude Code as a drome model

A prototype, outside drome. drome's gateway speaks OpenAI chat completions only
(ARCHITECTURE.md, "Models: the gateway speaks OpenAI chat completions"), so this small server
speaks them and answers each request by running Claude Code's `claude -p`. A drome Model can
then point at it and be billed to the Claude subscription the CLI is logged in with, not
per token. Nothing in drome knows the shim exists. If it proves useful, it could become a
gateway adapter, which is a question for OPEN.md.

Standard library only, Python 3.10 or later.

| File | What it is |
|---|---|
| `shim.py` | The server |
| `stub_mcp.py` | The stub MCP server: lists a request's tools to Claude, runs none |
| `fake_claude.py` | A stand-in for `claude -p`, for the tests |
| `test_shim.py` | The tests |

## What it serves

- `POST /v1/chat/completions`, whole or streamed (`stream: true`, with `stream_options.include_usage`).
- `GET /v1/models`: the ids given by `--models` (default `sonnet,opus,haiku`). Any id a request
  names is passed on to `claude --model`, so a full id like `claude-sonnet-5-5` works too.
- **Tool calls, relayed, never run.** See "Tool calls" below.

Each request runs one `claude -p` in an empty temporary folder with:

| Flag | Why |
|---|---|
| `--tools ""` | Claude Code's own tools (Bash, Edit…) off: nothing acts on the shim's machine |
| `--system-prompt-file` | The request's system messages replace Claude Code's whole system prompt |
| `--setting-sources local`, empty folder | No user or project settings, no CLAUDE.md |
| `--strict-mcp-config` | No MCP servers but the stub, and the stub only when the request has tools |
| `--disable-slash-commands` | No skills |
| `--no-session-persistence` | Nothing kept between requests |
| `--output-format stream-json --verbose --include-partial-messages` | Claude's reply as it is written |

`--bare` would skip more of Claude Code's own work, but it turns off subscription login
(only `ANTHROPIC_API_KEY` is read), which defeats the purpose. Use `--extra` for more flags
(for example `--extra "--effort low"`).

**How a request becomes a prompt.** The prompt goes in on stdin. One user message is sent as it
is. A longer conversation is sent as a transcript, each turn in a `<user>` or `<assistant>`
tag. Earlier tool calls are `<tool_call>` tags and their results are `<tool_result>` tags, and
the prompt says those calls are done and must not be made again. `max_tokens` becomes
`CLAUDE_CODE_MAX_OUTPUT_TOKENS`. `temperature` and the other sampling settings are ignored.

## Tool calls

In the OpenAI protocol the caller runs the tools: the model answers with `tool_calls` and stops,
and the caller sends the results in its next request. `claude -p` instead runs its tools
itself, and offers Claude only its built-ins and its MCP servers' tools. So, when a request
carries `tools`:

1. The shim writes them to a temp file and starts `claude` with `stub_mcp.py` as its only MCP
   server (`--mcp-config`, `--strict-mcp-config`, and `ENABLE_TOOL_SEARCH=false` so every tool is
   loaded up front).
2. The stub answers Claude Code's `tools/list` with the request's tools. Claude sees them as
   `mcp__drome__<name>` and calls them with its own tool calling.
3. When Claude's message ends with `stop_reason: tool_use`, the shim kills `claude`. It strips
   the prefix and answers with `tool_calls` (and `finish_reason: tool_calls`), with any text
   before them. Several calls in one message all come back.
4. The caller (drome) runs the tools and sends the results; the shim sends them in the next
   transcript.

The stub never runs anything. A `tools/call` that reaches it before the kill is answered with an
error, and in `-p` mode Claude Code would refuse an MCP call for lack of permission anyway.
`tool_choice: "none"` sends no tools. `"required"` or a named function becomes a line in the
system prompt, since claude has no switch for it.

## What drome reads back

| claude says | The shim answers |
|---|---|
| Text | Streamed as chunks, then a chunk with `finish_reason` `stop` (`length` at `max_tokens`), the usage chunk and `[DONE]` |
| A tool call | `tool_calls` chunks, `finish_reason` `tool_calls`, the usage chunk and `[DONE]` |
| Usage | `prompt_tokens` = input + cache writes + cache reads; `completion_tokens` = output |
| A usage limit, rate limit or overload (`is_error`) | 429, which drome classes `transient` |
| Not logged in | 401 |
| Prompt too long | 400 `context_length_exceeded`, which drome reads as a request too long |
| Anything else marked `is_error` | 502 |
| claude dies mid-stream | The stream closes with no `finish_reason` and no `[DONE]`; drome keeps it as cut off |

Note that claude marks an error `"subtype": "success"` with `"is_error": true`, so the shim reads
`is_error`. Headers wait for Claude's first word, so an error before it gets its HTTP status. A
caller that hangs up kills its claude.

## Running it

Claude Code must be installed and logged in, as the user the shim runs as, on the machine the
shim runs on. Logging in is the owner's to do: `claude auth login` (`claude auth status` to
check). On a machine with no browser, use `claude setup-token` and give the shim
`CLAUDE_CODE_OAUTH_TOKEN`.

```powershell
python C:/Projects/drome/tools/python/claude_shim/shim.py --port 8642
```

By default it listens on 127.0.0.1 only. To serve drome on another machine, listen on the LAN
and require a bearer token:

```powershell
$env:CLAUDE_SHIM_TOKEN = "<a long random string>"
python C:/Projects/drome/tools/python/claude_shim/shim.py --host 0.0.0.0 --port 8642
```

`--max-concurrent` (default 2) limits how many claude processes run at once; more requests wait.

## As a drome Model

```yaml
apiVersion: drome/v0
kind: Model
metadata: { name: claude-sonnet-shim-desktop, version: 1 }
spec:
  endpoint: http://<shim host>:8642/v1
  model: sonnet
  credential: claude-shim        # a Secret holding CLAUDE_SHIM_TOKEN; omit on 127.0.0.1
  outside: true
  contextWindow: 200000
  timeoutSeconds: 300
  price: { inputPerMTok: 0, outputPerMTok: 0 }   # the subscription's marginal cost
```

`price` 0 records the subscription's marginal cost. Use list prices instead if spend should
be comparable with other Models. Add `toolCalls: false` to keep it to nodes with no tool calls.

## Tests

```powershell
python -m unittest C:/Projects/drome/tools/python/claude_shim/test_shim.py -v
```

17 tests run the shim against `fake_claude.py`, with no login and no spend. `fake_claude.py`
starts the stub as Claude Code would (handshake, `tools/list`, a `tools/call`), so the stub is
tested too. They cover:
- routes and token, the flags claude gets, a transcript;
- 429 and 401 before any byte, a whole stream, and a stream claude drops;
- tools reaching Claude through the stub, which runs nothing;
- two calls in one message, whole and streamed, with claude killed before it runs on;
- `tool_choice`, and earlier calls and results in the transcript.

## Measured with real Claude

2026-10-30, Claude Code 2.1.196, on the desktop, shim on 127.0.0.1:

- **Text.** Whole, streamed and multi-turn replies all correct. About 6 s for the first short
  haiku replies, then 2–3 s.
- **Tool calls.** haiku called `drome_post` and `drome_fail` natively, whole and streamed, and
  each call came back as `tool_calls` in 2–3 s.
- **After a tool result.** With the first transcript wording, haiku called `drome_post` a second
  time instead of answering: a duplicate post. With the wording above (calls marked done, never
  to be repeated), it answered from the result in 6 of 6 runs (3 haiku, 3 sonnet).

## Measured with drome

2026-10-30, drome on homelab, the shim on the desktop reached through an SSH tunnel
(`ssh -N -R 127.0.0.1:8642:127.0.0.1:8642 homelab`), Model `claude-haiku-shim-desktop`
(`model: haiku`, `outside: true`, price 0), approved by the owner:

- **Hello job** `jdf865e8d09e4`: accepted, 5.2 s, 1,812 tokens in and 90 out. What haiku
  wrote names the shim's host: "running as Haiku 5.5 inside the Claude Agent SDK … working from
  a Windows environment with access to your primary working directory". So Claude Code's own
  context includes facts about the machine the shim runs on.
- **Agora job** `jff3120cebc2f`, Conversation `examples-chat-shim-1`, example 03's task with two
  members, haiku through the shim and `gemma4-12b-pc`, and an outcome node on the shim:
  accepted in 259 s, $0. Haiku proposed "Hearth", argued against gemma's "LexiconNode", and
  both agreed. Haiku's attempt made 5 model requests through the shim, every one answered with
  no error, with its `drome_post` and `drome_wait` calls run by drome between them. It made
  3 posts, none repeated, and its final answer named who proposed and who agreed.

## Known limits

- **The wire record.** drome records what it sends the shim, not what Claude Code sends
  Anthropic. The flags above narrow the difference, but they don't remove it. A one-sentence
  request counted about 880 input tokens, so Claude Code still adds about 850 tokens of its
  own. Asked who it was, haiku said it was "running as a Claude Code agent", and in drome's
  hello job it named the shim host's operating system and working folder.
- **History is text.** Earlier turns, tool calls and results reach Claude as a transcript in one
  prompt, not as structured turns. It worked in the runs above, but it is the weakest part:
  it depends on the wording.
- **One process per step.** Every model step starts Claude Code again and re-sends the whole
  history.
- **Plan limits.** A subscription's usage windows show up as 429s.
- **Terms.** Subscription plans are for personal use of Claude Code. Check Anthropic's terms
  before relying on this.
- **Windows.** On Windows, `claude` is `claude.CMD`, so arguments pass through cmd.exe.
  The shim's own arguments survive that. `--extra` values with quotes or `&` may not.

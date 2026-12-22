# The agora and academia tried by hand, 2026-11-25 11:35Z to 12:05Z

The test by hand of OQ-77, 4a, for the close of batch fixes-16: the owner at both clients, the
coordinating session reading each answer and checking the files on the servers' host.

- Servers, on homelab, on loopback, reached from the owner's desktop through an SSH forward:
  agora 0.2.0, `agora serve --http 127.0.0.1:18431`, with the participants `claude-code` and
  `codex`, both admins; academia 0.9.0, `academia serve --http 127.0.0.1:18432 --state <d>/state
  --files <d>/files --device cpu`, in the image `academia:0.9.0`, with the seeds `1.yaml`,
  `2.yaml` and `3.yaml` of `test/fixtures/academia-seeds/` in its folder.
- **Claude Desktop, the chat tab.** Its configuration starts commands only, so each server was
  reached through `npx mcp-remote <url>` (0.16.7), the agora's with the token as a header. The
  bridge makes the HTTP connection and the handshake, not the client. Version not recorded.
- **Codex, the desktop app**, model `gpt-5.5`: `[mcp_servers.<name>]` with `url`, the agora's
  with `http_headers`. It speaks HTTP to the servers itself. Version not recorded.
- **Claude Code 2.1.316**, this session, through the same bridge: `cancel` only.

## What was tried

| Step | Claude Desktop | Codex |
|---|---|---|
| The tools listed: the agora's seven; academia's five, `view` and `cancel` among them | passed | passed |
| The agora: `create`, `join`, `post`, `messages` | passed: message 1, from `claude-code` | passed: joined as `codex`, read message 1, its post was message 2 |
| `corpus` of 40 manifests from two `{"path"}` seeds | passed: `out/7461a61a…`, 19,443 bytes | passed: `out/097dfe7b…`, 21,609 bytes |
| `pretrain`, sequence length 64, 2 steps, cpu: answered at once with a run key | passed | passed at the second call (below) |
| `view` to the run's end | passed: starting, step 1 of 2, step 2 of 2, `completed` | passed: step 1 of 2, step 2 of 2, `completed` |
| The weights under `out/` | `3caa0264…`, 32,860,160 bytes | `b3838432…`, 32,839,680 bytes |

Each file named was found on homelab under the folder's `out/`, of the size answered, its
SHA-256 the digest answered.

Codex's first `pretrain` passed `max_seq_len`, which is `train`'s argument. academia answered a
run `failed`, class `underspecified`, "pretrain takes no argument max_seq_len: it takes …", and
`view` of that run answered the same. Told the name, Codex's second call ran to its end.

`cancel`, from this session: a `pretrain` of 2,000 steps answered its run key; `cancel` answered
`cancelled`, `view` after it `cancelled`, and the training process had ended at step 5 on
homelab.

## Found

None of these stopped a step. They are one issue for a later batch.

1. **A result's text does not name its path.** `corpus`, and a completed run's result, name
   `path` in `structuredContent` only; the text holds the digest and the bytes. The chat tab
   showed its model the text alone, and the model worked the path out from the description's
   `out/<hex>`. Codex and Claude Code show `structuredContent`.
2. **The text of a run that failed at its start.** "pretrain runs as the run <key>, failed. Read
   it with view, …, until its state is no longer working; stop it with cancel." The reason is in
   `structuredContent.error` only, and the advice suits a working run.
3. **A wrong argument is a failed run, not a refused call.** The call answers a run key and
   `isError: false`, the run `failed`. T-5 reads "a tool's own failure is a result with
   `isError: true`": whether a run failed at its start is such a failure is to decide.
4. **A cancelled run's line in the server's log** reads "transient: the training process ended
   with the status -9, and said nothing of why"; the run's state is `cancelled`.

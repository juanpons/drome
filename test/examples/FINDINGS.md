# What the examples found

Each finding names the run that showed it, its Gitea issue and its kind (code/PLAN.md, "Bugs,
spec defects and enhancements"). None changes a spec by itself.

## Status

| # | Finding | Issue | Where it stands |
|---|---|---|---|
| F1 | Every job needs a notify channel | #110 | Resolved by area 4.6 (PR #121) |
| F2 | The cache salt's system message breaks Qwen's template | #111 | Fixed by fixes-1 (PR #116) |
| F3 | Output tokens counted from the stream's bytes | #112 | Fixed by fixes-1 (PR #116) |
| F4 | A server error is classed `capability` | #113 | Fixed by fixes-1 (PR #116) |
| F5 | Adding a model from a session | #125, #126 | Resolved by areas 5.9 and 5.10 (PRs #135, #140) |
| F6 | No TLS client | #128 | Fixed by fixes-2 (PR #132) |
| F7 | A cancelled job leaves its attempts running | #129 | Fixed by fixes-2 (PR #132) |
| F8 | An abandoned job leaves its questions open | #146 | Fixed by fixes-5 (PR #151) |
| F9 | A request open at a deadline is never closed | #147 | Fixed by fixes-5 (PR #151) |
| F10 | A post its model signed itself is signed again | #161 | Fixed by fixes-6 (PR #181) |
| F11 | A Schedule's job gets none of the defaults | #168 | Fixed by area 5.13 (PR #172) |
| F12 | `-0.0` seconds suspended | #173 | Fixed by fixes-6 (PR #181) |
| F13 | The skill's way to store a key | #174 | Resolved by area 5.15 (PR #181) |
| F14 | `endpoint_models` cannot list Anthropic's models | #175 | Resolved by area 5.15 (PR #181) |
| F15 | A failed job's follow shows a digest | #176 | Fixed by fixes-6 (PR #181) |
| F16 | A receipt names the admission's model | #177 | Fixed by fixes-6 (PR #181) |
| F17 | An answered concern does not resume its node | #178 | Fixed by fixes-6 (PR #181) |
| F18 | `seeFailure` tells only the check's name | #179 | Resolved by area 1.9 (PR #181) |
| F19 | An agent's tool choice is always `auto` | #191 | Resolved by fixes-7 (PR #196) |
| F20 | An answer's attempt does not read the check's output | #183 | Resolved by area 4.7 (PR #186) |
| F21 | After an answer the pool starts again, and models ask before they write | #184 | Resolved by area 4.7 (PR #186) |
| F22 | drome's messages are user messages in a row, which some templates refuse | #187 | Resolved by area 1.10 (PR #189) |
| F23 | A call's catalogue entry carries no labels | #190 | Fixed by fixes-7 (PR #196) |
| F24 | A job is discharged before an effect after its result runs | #192 | Resolved by area 5.16 (PR #194) |
| F25 | An outside model's call entry carries no `outside-provenance` | #197 | Fixed by fixes-8 (PR #211) |
| F26 | drome-create-job reads no result's text | #202 | Resolved by area 4.8 (PR #204) |
| F27 | A relayed message has no drome tag to sign it with | #202 | Resolved by area 4.8 (PR #204) |
| F28 | Example 08's rerun reads the earlier round | — | Open, the example's: a new Conversation per iteration |
| F29 | A cancel accepted after the job had ended replaces its outcome | #209 | Fixed by fixes-8 (PR #211) |
| F30 | Example 10's Haiku stops waiting before the other member posts | — | Open, the example's: the task says to wait on |
| F37 | academia pretrain holds an item whole | — | Open, for the owner; example 13 read ten items |
| F38 | Example 13's first registration left out contextWindow and price | — | Fixed in the example |
| F39 | The tokenizer stops short of `--vocab`, the model does not | — | Open, for the owner |
| F40 | A registration's answer never reaches the program (F36's cause) | #236 | Open, for the owner |
| F41 | Qwen3.5-4B fine-tuned on repairs scores below its base | — | Recorded; the run's result |
| F42 | The fine-tuned tiny model ignores its input | — | Open, for the owner (OQ-57) |
| F43 | A text item of many manifests carries one end mark | — | Open, for the owner |

fixes-6 and areas 1.9 and 5.15 (`specs-fixes-6-v1`, `specs-1.9-v1`, `specs-5.15-v1`, approved
2026-10-27) were built together: tests PR #180, build PR #181, merged as edbb4be on 2026-10-27;
homelab's drome rebuilt from it; example 06's iteration 3 saw them on homelab. Area 4.7
(`specs-4.7-v1`) was built from F20 and F21: tests PR #185, build PR #186, merged as a69c692 on
2026-10-27; homelab's drome rebuilt from it. Example 06 is to run again to see it.

## F1 — Every job needs a notify channel, and homelab's drome has none

`01-hello/runs/2026-10-19-qwen4b.md`, try 1. A job whose policy names no `notify` is refused
(FS-354), and drome on homelab runs without `--notify`. A Claude Code session driving drome
through MCP has no channel of its own.
**Decided** by the owner, 2026-10-19: drome gets a built-in channel, the inbox, which the base
policy names, polled through MCP (`inbox`, `answer`) and awaited from the CLI (`drome inbox
--wait`): OPEN.md, OQ-27, area 4.6. Until it is built the examples run under the Policy `examples`
with the placeholder Tool `notify-none`. Kind: enhancement. Issue #110.
**Resolved** by area 4.6 (PR #121), verified on homelab: `01-hello/runs/2026-10-20-inbox.md`;
the Policy `examples` notifies through the inbox from version 2.

## F2 — The cache salt's system message breaks Qwen's chat template

`01-hello/runs/2026-10-19-qwen4b.md`, try 2. A Model declaring no `cache` gets the step `salt`
(area 6.3): the request's first message is a system message `drome-cache-scope: <scope>`, before
the node's instructions, which are a second system message. Qwen3.5's template, as llama-server
applies it with `--jinja`, accepts one system message, first, and answers HTTP 500. Every request
to qwen4b failed this way; the step `none` would too. Other templates (Gemma's has no system role)
may refuse it as well.
**Workaround**: qwen4b@2 declares `supports: [namespace]`, which sends `cache_salt` in the body and
leaves the messages alone; llama-server ignores the field. The skills are system messages of
their own too. Kind: spec defect; the fix is one system message, first: the salt line, the
instructions, each skill. Issue #111.
**Fixed** by PR #116 (FS-416), verified on homelab: `01-hello/runs/2026-10-19-qwen4b-fixes.md`;
qwen4b@3 drops the workaround.

## F3 — Output tokens are counted from the stream's bytes

`01-hello/runs/2026-10-19-qwen4b.md`. drome reported 22,512 output tokens for a response the
server streamed in about 240 (67,535 bytes of server-sent events). llama-server sends no `usage`
unless asked (`stream_options: {"include_usage": true}`), and drome seems to estimate from the wire
instead. Spend, budgets and prices of a paid model rest on this count. The server's own count
was 242 (`predicted_n`), so drome's was about 93 times too high. Kind: bug and spec defect; the
fix asks every server for usage (`stream_options: {"include_usage": true}`, tried on llama-server
and Ollama: one extra final chunk, no delay) and counts only the model's text when none comes.
Issue #112.
**Fixed** by PR #116 (FS-417, FS-418), verified on homelab: 176 tokens out, the server's own
count (`01-hello/runs/2026-10-19-qwen4b-fixes.md`).

## F4 — A server error is classed `capability` and asks a person

`01-hello/runs/2026-10-19-qwen4b.md`, try 2. An HTTP 500 from the model's server had no structural
fact (FS-92 lists timeouts, rate limits and dropped connections as `transient`), so the classifier
classed it `capability`, and with no escalation pool the node blocked on a question for a person
(FS-347). A 5xx is the server's failure, not the model's. Kind: spec defect; the fix is a row of
FS-92's table, 5xx gives `transient`, structural; by the owner's decision, any other 4xx but 429
and a request too long gives `policy`, structural. Issue #113.
**Fixed** by PR #116 (FS-92), verified on homelab: a 404 from Ollama for an unknown model ended
the attempt `policy`, structural (`01-hello/runs/2026-10-19-qwen4b-fixes.md`).

## F5 — Adding a model from a session takes what no session is told

`01-hello/runs/2026-10-20-all.md`. Adding eight Models from a Claude Code session needed each
server's model id (drome's MCP tools cannot ask an endpoint, and homelab's servers are local to
drome: the session used `ssh homelab curl`), a Secret's value kept out of the session (the only
MCP way is `apply` with the value in it; `secrets/groq.ps1` is the owner's step instead), and the
owner's approval of the outside Model: the job was refused `outside-not-approved` (FS-308), and no
CLI command or MCP tool gives the approval, only `POST /v0/outside-approvals` over drome's socket.
The README promises a skill; no spec has one.
**Proposed** by the owner, 2026-10-20: a drome skill the session calls to add a model, which asks
about it until it can declare it, asks the owner to approve a remote one for `default`, and offers
a hello job to check the connection. Kind: enhancement, OPEN.md OQ-30. Issue #125.
**Decided** first, by the owner, 2026-10-20: the approval from the CLI and MCP, `approve` and
`approvals`, the MCP tool approving on the owner's answer, project and version defaulted (OQ-31,
issue #126). This run's approval went through `curl` over `ssh homelab`, on the owner's word.
**Resolved** by areas 5.9 (PR #135) and 5.10 (PR #140), verified on homelab: a session
following the skill drome-add-model added `gpt-oss-120b-groq` through drome's MCP tools alone
(`02-add-model/runs/2026-10-21-gpt-oss-120b-groq.md`).

## F6 — drome cannot reach an `https` endpoint: this build has no TLS client

`01-hello/runs/2026-10-20-all.md`, job j67038f5e7f12. Every request of `gpt-oss-20b-groq`
(`https://api.groq.com/openai/v1`) failed in 0.1 s: "the request could not be sent: error
sending request". homelab reaches Groq with curl, over IPv4 and IPv6; drome's `reqwest` is built
with `default-features = false` and no TLS feature, and `code/Cargo.lock` holds no TLS crate. A
Model's `endpoint` may be "a cloud provider" (SCHEMA.yaml), so no remote model works. The owner
decided on 2026-10-03, for image registries, "no dependency until a registry needs one"
(ARCHITECTURE.md, as built in area 5.3); a Model now needs one. The failure was also classed
`transient`, as a dropped connection (FS-92), retried twice, then put to a person: a request that
cannot be sent fails the same way every time. And each failed call settled 728 tokens in for a
request that never left drome.
Kind: bug (the gateway cannot reach what a Model may declare) and spec defect (FS-92 has no row
for a request drome cannot send). Issue #128.
**Fixed** by PR #132 (`specs-fixes-2-v2`): FS-433, an https endpoint reached over TLS with rustls
and the host's certificates; FS-92, a certificate not trusted or a failed handshake is `policy`;
FS-434, a request never sent settles no tokens. Verified on homelab: Groq answered over TLS in
0.8 s (`01-hello/runs/2026-10-20-four.md`).

## F7 — A cancelled job leaves its attempts running

`01-hello/runs/2026-10-20-all.md`, job j67038f5e7f12, cancelled through MCP at 14:56:15. The log
records `cancelled` and the node not yet started (`introductions`) as cancelled, and nothing else:
the two running attempts (`devstral2-24b-homelab`, `qwen38-27b-homelab`) got no `attempt-ended`,
devstral's llama-server went on generating for the job more than three minutes later, and
`status` still showed two nodes running and the blocked node's question `offered`, though the
inbox no longer listed it. FS-12 says only that a cancelled job invokes no further act; nothing
says that cancellation ends the attempts still running, as a discharge, a fuse or an expiry does
(ARCHITECTURE.md: their attempts end `cancelled`, their units stopped). A cancelled job keeps
spending a server's time, and its status contradicts its outcome.
Kind: spec defect (cancellation ends running attempts `cancelled`, stops their calls and units,
and closes open questions, as the other cancellations do). Issue #129.
**Fixed** by PR #132 (`specs-fixes-2-v2`): FS-435, cancellation ends the attempts still running,
their requests closed and units stopped; FS-436, it closes the job's open questions. Verified on
homelab: a cancelled job's attempt ended `cancelled` 10 ms after the cancellation, its request
closed (`01-hello/runs/2026-10-20-four.md`).

## F8 — An abandoned job leaves its questions open

`03-conversation/runs/2026-10-22-name.md`. Two nodes blocked on questions for a person (one after
three transient failures with Pc off, one after a `capability` failure); the job's deadline passed
before theirs and drome recorded it `abandoned`, reason `deadline`. An hour later `status` still
listed both questions `offered` and both nodes `blocked`, though the inbox no longer listed them.
FS-436 closes a job's open questions on its cancellation only; nothing does on `abandoned`
(FS-266) or `failed` (FS-268). The owner calls it a bug; the code does what the specs say, so by
code/PLAN.md's table it is a spec defect (every ending of a job closes its questions). Issue #146.
**Fixed** by fixes-5 (PR #151, 02c8b18; FS-436 corrected). **Seen fixed** in
`03-conversation/runs/2026-10-22-limit.md`: at the job's deadline the blocked node's question got
its `closed` record, reason `abandoned`, and left the inbox and the status.

## F9 — A request open when its job is abandoned at its deadline is never closed

`03-conversation/runs/2026-10-22-alias.md`. qwen's last request streamed without end until the
job's deadline; drome then recorded the job `abandoned` and the attempt `cancelled`, and the
server's stream was closed, but the log holds only the request's intent: no response, closing or
settlement, no catalogue entry, and its wire file was left in drome's state. FS-265 says a call
already sent is closed as area 1.1 closes it; a cancellation (FS-435) records its settlement.
Kind: bug. Issue #147.
**Fixed** by fixes-5 (PR #151, 02c8b18; FS-265 clarified). **Seen fixed** in
`03-conversation/runs/2026-10-22-limit.md`: a request ended with its attempt was recorded and
settled in full.

## F10 — A post its model signed itself is signed again

`04-owner-in-conversation/runs/2026-10-25-llama.md`. gpt-oss-120b-groq began each of its six
posts with its own `[gpt-oss-120b-groq]`; drome stores the text as posted and signs it when it
delivers it (FS-456, area 9.2), so the other members read "[gpt-oss-120b-groq]
[gpt-oss-120b-groq] I propose …". Harmless in this run, but a member could also begin a post
with another's signature, such as `[owner]`, and the others would read it after drome's true
one. The specs do not say what drome does with a signature inside a post's text. Kind:
spec-defect (owner, 2026-10-25), to fix later; the fix (leave it, strip the poster's own, or
refuse a leading `[owner]`/`[session]` or any signature) is decided then. Issue #161.
**Decided** by the owner, 2026-10-27: drome strips only the poster's own leading tag; references
to the owner or other models later in the text stay the poster's words. In fixes-6 (FS-456
corrected, BS-454; `specs-fixes-6-v1`).
**Fixed** by PR #181 (edbb4be, 2026-10-27); homelab's drome rebuilt from it.

## F11 — A Schedule's job gets none of drome's defaults

`05-recurring/runs/2026-10-26-first.md`. A Schedule whose `job` declared one agent node's model
and task and a budget, as a plain job may since area 8.3, was refused at `apply`: the node's
`instructions` and `output`, and the job's `accepts` and `result`, "a required property". Area 8.3
completes a job by its defaults first and then checks it (FS-426 to FS-429), but a Schedule's
`job` "is checked against the schema only" at registration (ARCHITECTURE.md, "A schedule's job",
area 8.2), before any default can complete it; nothing says whether its firings' jobs take the
defaults. Declaring the four as the defaults would give them was accepted, and every firing ran.
Kind: spec defect, for the owner (whether a Schedule's job is completed by the defaults, at
registration or at each firing, as a Template already resolves at each firing, FS-398). Issue
#168.
**Decided** by the owner, 2026-10-26 (OPEN.md, OQ-41, 1a): a Schedule's job is checked at `apply`
as completed by the defaults then, and each firing completes it again; area 5.13.
**Fixed** by area 5.13 (PR #172, bd66698, homelab's drome from 2026-10-26 15:51); to be seen in
example 05's iteration 2, whose Schedules leave out what the defaults give.
**Seen fixed** in `05-recurring/runs/2026-10-26-defaults.md`: both Schedules registered without
the four, and each firing's admission records the defaults it took.

## F12 — A never-suspended job's report counts `-0.0` seconds suspended

`05-recurring/runs/2026-10-26-defaults.md`. The report of `jf923b99cc939`, a job never suspended,
holds `"waiting": {"seconds": 0.0, "suspended": -0.0}`: a negative zero, where FS-497's count is
0. Cosmetic; a client comparing or printing it sees `-0`. Kind: bug. Issue #173.
**In** fixes-6 (`specs-fixes-6-v1`): regression scenario BS-450 (area 5.14).
**Fixed** by PR #181 (edbb4be, 2026-10-27); homelab's drome rebuilt from it.
**Seen fixed** in `06-code-tests/runs/2026-10-27-fixed.md`: the report holds `"suspended": 0.0`.

## F13 — The skill's way to store a key is not the owner's

`06-code-tests`, adding OpenAI on 2026-10-26. drome-add-model's step 2 gives one way: run `drome
secret set <name> --stdin` on drome's host and paste the key. The owner keeps each provider's
key in an environment variable on their desktop (`DROME_OPENAI_API_KEY`), and paste into an ssh
terminal did not work for them; what worked was one PowerShell line piping the variable over
ssh, which never shows the key:

```powershell
$env:DROME_OPENAI_API_KEY | C:\Windows\System32\OpenSSH\ssh.exe homelab '~/drome-uc/bin/drome secret set openai --stdin'
```

drome removes the one trailing `\r\n` PowerShell adds (FS-448), and refuses an empty value
(`empty-secret`), so an unset variable stores nothing. The owner: "the skill should follow this
way". Proposed step 2 (SKILL.md only; FS-441–FS-448 unchanged, since the line is still `drome
secret set … --stdin`): propose the Secret's name, then ask where the key is and which shell the
owner uses. For a key in an environment variable, the usual case, ask the variable's name (a
name, never its value) and give one line that pipes it into drome: `$env:<VAR> | drome secret
set <name> --stdin` in PowerShell, `printenv <VAR> | drome secret set <name> --stdin` in sh.
The skill gives only the `drome` command: where drome runs, and how the owner reaches it (on
the same machine, over ssh, by another path), is the owner's, as the owner said (2026-10-26):
"just the drome command line is enough, not the ssh: the user may have drome wherever".
Otherwise, the present form: run it, paste the key, Enter, Ctrl-D. Kind: enhancement, for the
owner. Issue #174.
**Decided** by the owner, 2026-10-27 (OPEN.md, OQ-42, 1a), as proposed: area 5.15, FS-501,
BS-453 (`specs-5.15-v1`).
**Fixed** by PR #181 (edbb4be, 2026-10-27); homelab's drome rebuilt from it.

## F14 — `endpoint_models` cannot list Anthropic's models

`06-code-tests/runs/2026-10-26-escalation.md`. `endpoint_models` on
`https://api.anthropic.com/v1` with the Secret `anthropic` answered `endpoint-status` 400: drome
sends the Secret as a Bearer token (FS-446), and Anthropic's `/v1/models` takes the key as
`x-api-key` with an `anthropic-version` header. Its OpenAI-compatible `/v1/chat/completions`
takes the Bearer token: the Model `claude-haiku55-anthropic` answered its hello job. So
drome-add-model's step 3 cannot show the owner Anthropic's ids; the session took `claude-haiku-5-5`
from what it knew, which the skill says not to (every value from the owner or the server).
Kind: for the owner: an enhancement (endpoint_models learns Anthropic's headers, or the skill
says that some providers list no ids and the owner gives the id from the provider's page). Issue #175.
**Decided** by the owner, 2026-10-27 (OPEN.md, OQ-42, 2a): drome learns Anthropic's list. Asked
with a made-up key, Anthropic reads the bearer token as its key, so only the header is missing;
the owner confirmed with curl that the bearer token and `anthropic-version: 2023-06-01` list the
models. Every model list request carries that header: area 5.15, FS-500, BS-452
(`specs-5.15-v1`).
**Fixed** by PR #181 (edbb4be, 2026-10-27); homelab's drome rebuilt from it.
**Seen fixed** in `06-code-tests/runs/2026-10-27-fixed.md`: `endpoint_models` lists Anthropic's 14 ids.

## F15 — A failed job's follow shows a digest, not a sentence

`06-code-tests/runs/2026-10-26-escalation.md`. A follow of a failed hello job ended `"error":
"hello: policy: e703f381…", "text": "finished with error hello: policy: e703f381…"`, while its
`view` `result` gave the reason in words: "the model's request: the server refused the request:
You have no remaining credits. …". FS-492 asks for "a sentence a person reads"; ARCHITECTURE.md
("As built in areas 5.13 and 5.14") takes `<text>` as the `failed` record holds it, which since
OQ-22 is the digest of the text, so it can be erased. Kind: spec defect, for the owner (the
follow gives the text itself, `erased` once erased, as an attempt's `seeFailure` line does). Issue #176.
**Corrected** 2026-10-27: FS-492 and ARCHITECTURE.md give the failure's reason in words, as
OQ-41's 4a had; BS-441's failed row. In fixes-6 (`specs-fixes-6-v1`).
**Fixed** by PR #181 (edbb4be, 2026-10-27); homelab's drome rebuilt from it.

## F16 — A receipt names the model a node was admitted with, not the one that made the result

`06-code-tests/runs/2026-10-26-escalation.md`. The node `code` failed its tests on
`ornith10-9b-homelab` and passed on `gpt54-nano-openai`, its pool's next model; the receipt's
`behind.steps` names one step, `attempts` 2, model `ornith10-9b-homelab`. ARCHITECTURE.md says
`model` is "the `Model` the node ran under as resolved at admission"; FS-283 asks for "the model
and serving configuration of each step", and after an escalation those differ. The labels say
`outside-provenance`, rightly, while the receipt's model is a local one. Kind: spec defect, for
the owner (the step names the model of the attempt whose output the result is, or each attempt's). Issue #177.
**Corrected** 2026-10-27: FS-283 and ARCHITECTURE.md, a step names the model of the attempt
whose output is on the lineage; BS-449 (area 5.6). In fixes-6 (`specs-fixes-6-v1`).
**Fixed** by PR #181 (edbb4be, 2026-10-27); homelab's drome rebuilt from it.
**Seen fixed** in `06-code-tests/runs/2026-10-27-fixed.md`: the receipt names `qwen3-coder-30b-openrouter`, the model of the attempt that passed.

## F17 — An answered concern does not resume its node

`06-code-tests/runs/2026-10-27-concern.md`, second job. Qwen3-Coder raised a concern naming no
call; the node was `blocked` on `jf86e7a07b8ae-a2-concern`. The owner's answer was recorded
(`answer`, `by` the person) and no attempt followed: the node stayed `blocked` until the job's
deadline abandoned it 3 minutes later. `approval.rs` `answered_question` restarts a node only
when the question is `<attempt>-q`; `proxy.rs` `concern` names a concern without a call
`<attempt>-concern` (and one with a call `<call>-q`), so neither matches and the answer only
lands in the log. FS-212 says an answer resumes the node, with a new attempt that reads it; its
check, like FS-44's, does not raise a concern and then answer it. Kind: bug. Issue #178.
**In** fixes-6 (`specs-fixes-6-v1`): regression scenario BS-448 (area 4.2), a concern naming no
call and one naming a call, each answered; ARCHITECTURE.md names `<attempt>-concern`.
**Fixed** by PR #181 (edbb4be, 2026-10-27); homelab's drome rebuilt from it.
**Seen fixed** in `06-code-tests/runs/2026-10-27-fixed.md`: four answered concerns, each resuming the node within 0.2 s.

## F18 — `seeFailure` tells the next model only the check's name

`06-code-tests/runs/2026-10-27-concern.md`. After a test failure the next attempt is told "its
output did not pass the check duration-tests", and the check's detail (the failing cases) is
evidence drome keeps but does not give it (FS-116). Twice Qwen3-Coder stopped with a concern
instead of writing code: "I don't have access to the previous attempt's output to understand
what went wrong". gpt-5.4-nano in run 1 passed without it. Kind: enhancement, for the owner (a
contract's `seeFailure` carries the failing check's detail, or a part of it, where its labels
allow). Issue #179.
**Decided** by the owner, 2026-10-27 (OPEN.md, OQ-42, 3a): the next attempt also reads what the
check wrote, up to 4000 bytes: area 1.9, FS-499, BS-451 (`specs-1.9-v1`).
**Fixed** by PR #181 (edbb4be, 2026-10-27); homelab's drome rebuilt from it.
**Seen fixed** in `06-code-tests/runs/2026-10-27-fixed.md`: every escalated attempt read the check's 17 lines, and its concern named the exact cause.

## F19 — An agent's tool choice is always `auto`, so a provider without tool calls cannot serve one

`06-code-tests/runs/2026-10-27-concern.md`. Hugging Face's provider for Qwen2.5-Coder-3B refused
every request: "\"auto\" tool choice requires --enable-auto-tool-choice and --tool-call-parser to
be set". drome offers every agent its own tools (`remember`, `read`, `concern` …) with
`tool_choice` `auto`, so such a model can say hello to no job, and the hello of drome-add-model
fails `policy` with the provider's words. Kind: for the owner: an enhancement (the skill says a
Model's server must serve tool calls, and endpoint_models or the hello names it) or as specified.
Kind: enhancement, the owner's choice (2026-10-28). Issue #191.
**Decided** as OPEN.md, OQ-48, 1a and 2a: a Model may declare `toolCalls: false` (FS-510), and
the skill names it (FS-511). **Resolved** by PR #196 (bc83f9e, 2026-10-28).
**Seen resolved** in `06-code-tests/runs/2026-10-28-tool-calls.md`: Qwen2.5-Coder-3B v2, `toolCalls: false`, said hello with no tools in its request.

## F20 — An answer's attempt does not read the check's output

`06-code-tests/runs/2026-10-27-fixed.md`. `seeFailure` gives a retry or an escalation the failed
attempt's class and reason and, from area 1.9, what the check wrote (FS-116, FS-499); the attempt
an answer starts reads only the question and its answer ("drome: your node asked: … The answer:
…"; ARCHITECTURE.md, "Counting recovery"). Qwen3-Coder's a2 saw the failing cases and raised a
concern; after the answer, its a3 saw none of them and raised the same concern again, until the
next answer wrote the cases out. When a concern follows a failure, the attempt that answers it
loses what the concern was about. Kind: for the owner: an enhancement (an answer's attempt also
carries the `seeFailure` message of the failure before the concern) or as specified. Issue #183.
**Opened** as OPEN.md, OQ-43, 2026-10-27; **decided** by the owner the same day, 1a and 2a: area
4.7, FS-502 (the answer's attempt reads the failure) and FS-503 (the entry names it).
**Fixed** by PR #186 (a69c692, 2026-10-27); homelab's drome rebuilt from it.
**Seen fixed** in `06-code-tests/runs/2026-10-28-area-4.7.md`: the answer's attempt read the failure before the question, and both inbox entries named theirs.

## F21 — After an answer the pool starts again, and models ask before they write

`06-code-tests/runs/2026-10-27-fixed.md`. Retries, escalations and the models that failed
`capability` are counted since the last attempt an answer started (ARCHITECTURE.md, "Counting
recovery"), so after each answer `qwen3-4b-hf`, which had failed, was a candidate again: the pool
went 4b, coder, coder, coder, 4b, 4b, coder, coder, and `devstral2-24b-homelab`, third, was never
tried. And every escalated attempt of both Qwen models raised a concern instead of writing code,
though the task says to answer with the code alone: four answers, 16 minutes of the run's 18
waiting on a person. Two questions for the owner: whether a model that failed a node's contract
stays failed across an answer (FS-100 says it "is not chosen for it again"), and whether a node
may forbid its agent's `concern` tool, or the task's words should do it. Kind: for the owner
(spec defect or enhancement). Issue #184.
**Opened** as OPEN.md, OQ-44, 2026-10-27; **decided** by the owner the same day, 1a and 2a: area
4.7, FS-504 (a failed model stays failed) and FS-505 (a concern names a call; offered only to a
node with a tool).
**Fixed** by PR #186 (a69c692, 2026-10-27); homelab's drome rebuilt from it.
**Seen fixed** in `06-code-tests/runs/2026-10-28-area-4.7.md`: no request offered `drome_concern`, no attempt asked before writing, and the escalations passed over the failed models; a failed model across an answer was not reached.

## F22 — drome's messages are user messages in a row, which some chat templates refuse

`06-code-tests/runs/2026-10-28-area-4.7.md`. drome gives an attempt what it adds to the task as
user messages of their own: the `seeFailure` message (FS-116, FS-499), a remembered note, the
question and its answer (FS-502). So an escalation's first request is system, user, user, and an
answer's after a failure system, user, user, user. Devstral's chat template on homelab's
llama-server refuses any request whose roles do not alternate after the system message (500,
"Jinja Exception: … conversation roles must alternate user and assistant roles"), so Devstral
can do the first attempt of a node and nothing after it: six attempts refused, and two questions
to a person. The 500 is classed `transient` (F4), so each refusal is retried twice the same.
Like F2, drome's request shape breaks a model's template. Kind: for the owner: a bug (drome joins
what it adds into one user message, or into the task's, so that roles alternate) or an
enhancement (a Model declares that its template needs alternating roles). Issue #187.
**Opened** as OPEN.md, OQ-45, 2026-10-28, with a recommendation: drome joins a `user` message to
the one before it, so that every request alternates; **decided** by the owner, 2026-10-28, 1a:
area 1.10, FS-506, BS-459 and BS-460.
**Fixed** by PR #189 (f853f4c, 2026-10-28); homelab's drome rebuilt from it.
**Seen fixed** in `06-code-tests/runs/2026-10-28-area-1.10.md`: every request's roles alternated, and Devstral's template accepted the request it had refused (its server, stuck since 2026-10-26, did not answer).

## F23 — A call's catalogue entry carries no labels, though its detail may hold private content

`07-trust-boundary/runs/2026-10-28-first.md`. ARCHITECTURE.md gives a catalogue entry `labels`
(its "Catalogue" row and the `catalogue` record), but drome writes `"labels": {}` in every one
(gateway.rs, proxy.rs, questions.rs, staleness.rs, growth.rs), and the detail's digest has no
labels of its own. The local model's call in example 07 read a record private to `c-0001`, and
its detail on homelab holds the customer's name; its entry says nothing of that. Erasure still
reaches the detail, since it also takes every call whose records name an artifact it erases
(erasure.rs; the request arguments are labelled private), so nothing is left behind, and only
the owner reads detail today. What is missing is the record: whoever reads the catalogue cannot
tell private detail from public, and erasure's first rule (an entry private to the principal)
never matches. Kind: for the owner: a bug (the entry carries the attempt's labels when the call
settles, as "What drome labels" does for requests and responses) or a spec defect (say the entry
has no labels, and drop the field). Bug, the owner's choice (2026-10-28). Issue #190.
**Fixed** by PR #196 (bc83f9e, 2026-10-28), FS-509; homelab's drome rebuilt from it.
**Seen fixed** in `07-trust-boundary/runs/2026-10-28-fixes-7.md`: the local model's call entry private to `c-0001`. F25.

## F24 — A job is discharged before an effect node after its result has run

`05-recurring/runs/2026-10-28-history.md`. Each firing's job had `result: tip` and an effect node
`record` reading `tip` and appending it to a Dataset. drome decided the job as soon as `tip`
passed: `discharged` at seq 24, then `record` made ready and started (seq 25 on). As specified:
"The decision runs before consumers of the result node start", and a job decided with nodes
unended stays among the unfinished jobs (ARCHITECTURE.md, area 8.3's acceptance). But
`view --follow` ends "completed", and the receipt is made, while the append is still to come; if
`record` had failed, or never appended, the job would still read discharged and accepted, and
its receipt says nothing of the effect. In UC6 the weekly history is the point of the job. The
way round today is to make the effect node the result, whose output is the model's "done".
Kind: for the owner: as specified, or an enhancement (a job is decided once every node has ended,
or a job declares the effects its result waits for, or the receipt lists the effects still
running at its decision). Enhancement, the owner's choice (2026-10-28). Issue #192.
**Opened** as OPEN.md, OQ-46, 2026-10-28, with a recommendation: the job is discharged once every
node after its result has ended, and its receipt reports them.
**Decided** by the owner, 2026-10-28, 1a and 2a: area 5.16, FS-507, FS-508, BS-461 to BS-463.
**Resolved** by PR #194 (42066b9, 2026-10-28); homelab's drome rebuilt from it.
**Seen fixed** in `05-recurring/runs/2026-10-28-after-result.md`: the job discharged after `record` had appended and ended.

## F25 — An outside model's call entry carries no `outside-provenance`

`07-trust-boundary/runs/2026-10-28-fixes-7.md`. Since fixes-7 a catalogue entry carries the labels
of the attempt that made the call, as they stood when the call settled (FS-509). The build takes
them just before the call's own result counts as read, so the entry of `template`'s call to
gpt-5.4-nano is public with no use restriction, while that call's detail holds the outside model's
answer and `template`'s output carries `outside-provenance` (FS-307). FS-509's words allow either
reading, and the tester accepted both for a tool call. Nothing reads an entry's use restrictions
today; erasure reads only confidentiality. Kind: for the owner: as specified, or a spec defect (an
entry counts its own call's result, so a call to an outside model carries `outside-provenance`).
Spec defect, the owner's choice (2026-10-28), kept for the next batch. Issue #197.
**Fixed** by fixes-8: FS-509 corrected (BS-505), PR #211, merged as 7aa9af3, 2026-10-31.

## F26 — drome-create-job reads no result's text

`08-create-job/runs/2026-10-30-home-server-name.md`. "At the outcome" says to call `view` with
`show` `result` and tell the person what the job delivered. `result` answers the artifact's
digest and its receipt, not the text; the text is `artifact` with that digest, a tool the skill
neither uses nor lists under "What this skill uses" (FS-513 lets it name only what it uses). The
session loaded `artifact` itself. A session that keeps to the skill can report that the job was
accepted, but not what it delivered. Kind: for the owner: a spec defect in the skill's text
(FS-513/514: "At the outcome" reads the result's artifact with `artifact`, and the heading names
it). Area 4.8 (FS-529) rewrites the skill's "While it runs" and could carry it.
**Decided** by the owner, 2026-10-30: folded into area 4.8, FS-513 and FS-514 amended (`artifact`
listed; a heading "At the outcome" naming `view` and `artifact`); BS-471, BS-472.
**Resolved** by area 4.8, PR #204, merged as 9e14f0d, 2026-10-31.

## F27 — A relayed message has no drome tag to sign it with

`08-create-job/runs/2026-10-30-home-server-name.md`. The skill says to relay each message "signed
as drome signs it, `[<tag>] <text>`, where the tag names who posted it" (FS-456's signing). The
MCP tool `messages` answers each message with `from` as `{job, node, attempt}` (or `as`, `by`,
`surface` for a person, area 9.3), and no tag: the alias drome signs with in a member's request
is not in it. The session signed each message with its node's name, which here was its Model's.
Kind: for the owner: the skill's words (sign with the node, or `[owner]` / `[session]`), or an
enhancement (`messages` answers the tag drome signs with).
**Decided** by the owner, 2026-10-30: `messages` gives the tag, folded into area 4.8: FS-530,
BS-492; the skill relays with it (FS-514 amended).
**Resolved** by area 4.8, PR #204, merged as 9e14f0d, 2026-10-31.

## F28 — Example 08's rerun reads the earlier round

`08-create-job/runs/2026-10-31-home-server-name.md`. Example 08 has one Conversation,
`examples-create-job-1`, so iteration 2's members read iteration 1's seven posts:
`qwen35-4b-homelab` declared at once that HomeServer-01 had been agreed, and `gpt-oss-120b-groq`
answered without posting, though the task said to agree anew. drome did as specified (FS-404,
FS-457). Kind: the example's: each iteration applies a Conversation of its own
(`examples-create-job-<n>`), as example 03 numbers its own (`examples-chat-<n>`); no spec changes.

## F29 — A cancel accepted after the job had ended replaces its outcome

`10-claude-code-wire/runs/2026-10-31-name-agree.md`, job j522453401414. The job was recorded
`abandoned` at its deadline, 18:39:21, its question closed `abandoned` (FS-265, FS-436). At
19:48:59 `cancel` answered `{"cancelled": true}`, appended `cancelled` and both unended nodes
`cancelled`, and `result` answers `state` `cancelled` since. No spec says what `cancel` does to a
job with an outcome; `suspend` and `resume` refuse one `finished` (FS-498). The abandonment also
left gemma's node `blocked` and the outcome node `admitted`, ended only by the cancel. Kind: spec
defect, issue #209: `cancel` of a job with an outcome refused `finished`, nothing recorded, and
whether an abandoned or failed job records its unended nodes ended.
**Decided** by the owner, 2026-10-31: `cancel` of a job with an outcome refused `finished`,
nothing recorded (FS-486 corrected, BS-506); an abandoned or failed job records every node not yet
ended `cancelled` (FS-435 corrected, BS-507, BS-508).
**Fixed** by fixes-8, PR #211, merged as 7aa9af3, 2026-10-31.

## F30 — Example 10's Haiku stops waiting before the other member posts

`10-claude-code-wire/runs/2026-10-31-name-agree.md`. Haiku called `drome_wait` twice, 60 s each
(the default), both `{"posts":0}` while gemma4:12b loaded on Pc, and answered that no agreement
was reached yet; its node succeeded before gemma's first post. drome did as specified. Kind: the
example's: gemma warmed before the run, and the task telling each member to call `drome_wait`
again until the other has posted; no spec changes.

## F31 — The base thinks through its whole answer, and the Check judged the thinking

`12-academia/runs/2026-11-04-first.md`. Qwen3.5-4B's chat template opens every answer with
`<think>`; asked case 1 by hand, the base wrote 7,625 characters of reasoning and no manifest in
`academia check`'s 2,048 tokens, and academia train would have taught a model to answer
`</think>` before the manifest, which the Check reads as YAML. Kind: spec defect. **Decided** by
the owner, 2026-11-03: academia lays every chat out with thinking off (FS-564, BS-539).
**Fixed** by fixes-10, PR #226, merged as 8f08354, 2026-11-04.

## F32 — A Check's unit had no /work for a weights artifact

`12-academia/runs/2026-11-04-first.md`. `academia check` unpacks the artifact it judges, 14 GB
here, and a Check's unit had only its 64 MiB `/tmp`: drome counted a Check's `diskMiB` but made
scratch space only for a program node. Kind: spec defect. **Decided** by the owner, 2026-11-03:
`/work` for any unit that declares `diskMiB` (FS-563 amended, BS-538). **Fixed** by fixes-10, PR
#226 (and #227's test fix), merged as 8f08354, 2026-11-04.

## F33 — academia wrote its scratch files to /tmp beside 60 GB of /work

`12-academia/runs/2026-11-04-first.md`, job je47935ec5cd7. `files.scratch()` took an unset
`ACADEMIA_WORK` as the temporary directory, ahead of `/work`, so reading the 14 GB base filled
the unit's 64 MiB `/tmp`. Kind: code defect. **Decided** by the owner, 2026-11-04: FS-565,
BS-540. **Fixed** by fixes-11, PR #229, merged as d62e73b, 2026-11-04.

## F34 — Training failed on a template that needs a user message

`12-academia/runs/2026-11-04-first.md`, job j476ec4828e89. `examples.laid_out` rendered each
prefix of an example, the system message alone first, and Qwen3.5's template raises "No user
query found in messages." Kind: code defect. **Decided** by the owner, 2026-11-04: FS-566,
BS-541. **Fixed** by fixes-11, PR #229, merged as d62e73b, 2026-11-04.

## F35 — 32 GiB trained the model but not its merge

`12-academia/runs/2026-11-04-first.md`, job j85dfcef43a29. All 224 steps ran within 32 GiB; the
merge and save then passed it, and drome stopped the unit (`budget`, memory). The Arc's memory is
the host's, so the unit's limit counts the model on the GPU too. drome did as specified (FS-340).
Kind: the example's: 64 GiB declared, with two of homelab's llama servers stopped for the run.

## F36 — The register program registered again after the owner's answer

`12-academia/runs/2026-11-04-first.md`, job jd9c0fb926550. After the answer drome carried out the
registration and started a new attempt, which finds the question and answer as `answered` in
`GET /v1/attempt`; the program ignored it and called `drome_register` again, starting a second
comparison against the version just registered. drome did as specified. Kind: the example's:
`train.yaml` v5 hands `answered` over and registers nothing again.

## F37 — academia pretrain holds a text item whole

`13-pretrain/runs/2026-11-04-first.md`, job ja18ce4654e05. One 174 MB item of 200,000 manifests
was killed at 16 GiB within a minute, learning the tokenizer: `learn_tokenizer` and the windowing
read each item whole. Worked around with the corpus as ten items and 32 GiB. Kind: for the owner
(whether academia streams an item, or a corpus is written as many items).

## F38 — Example 13's first registration left out contextWindow and price

`13-pretrain/runs/2026-11-04-first.md`, job ja89837b5f208. `drome_register` refused the call
`malformed`: a Model's first version is registered with both. drome did as specified. A job
cannot name an existing artifact, and the fixed `pretrain.yaml` v3 trained again from step 0, so
the weights were registered through a one-item Dataset (`register-tiny.yaml`). Kind: the
example's.

## F39 — The tokenizer stops short of --vocab, and the model does not

`13-pretrain/runs/2026-11-04-first.md`. On the manifest corpus BPE learned 1,440 tokens (1,181
merges) of the 8,192 asked, and the model kept 8,192 embedding rows, 6,752 never used, about
1.7M of its 8.4M parameters. Kind: for the owner (the shape could take the tokenizer's size).

## F40 — A registration's answer never reaches the program

`13-pretrain/runs/2026-11-04-first.md`, job j39347f96da9c. `GET /v1/attempt` gives `answered`
only for the question `<attempt>-q` or a concern's (`gateway::resuming_question`); a
registration's question is `<call>-q`, so the attempt its answer starts reads `answered: null`,
calls `drome_register` again and drome compares the version with itself. This is F36's cause:
F36's reading, that the program ignored `answered`, was wrong. Kind: for the owner, a bug or a
spec defect (ARCHITECTURE says only that the answer "starts the attempt that reads it"). Issue #236.

## F41 — Qwen3.5-4B fine-tuned on repairs scores below its base

`13-pretrain/runs/2026-11-04-first.md`, job j8cccc91062df. One epoch on 1,000 repair examples
from 103 seed manifests, loss near 0.002 for the last 130 steps: 6 of 10 held-out repairs against
the base's 9, cutting two manifests short, changing a node it should have copied and leaving the
unknown key in place. drome refused it, did-not-beat. Kind: the run's result.

## F42 — The fine-tuned tiny model ignores its input

`13-pretrain/runs/2026-11-04-first.md`, job j6c57c29be64c. repair-tiny after 3,000 LoRA steps
(rank 16) writes a valid-looking Job of its own, never the one given, and runs on to 2,048 tokens:
0 of 10. Its loss moved from 0.49 to about 0.3. Kind: for the owner (OQ-57, full fine-tuning).

## F43 — A text item of many manifests carries one end mark

`13-pretrain/runs/2026-11-04-first.md`. academia pretrain puts `<|endoftext|>` after each item,
and academia corpus writes the text corpus as one item, so pretraining saw an end once in 20,000
manifests and the model never learns where a manifest ends. Kind: for the owner (one manifest an
item, or an end mark between manifests).

## F44 — A running drome mcp keeps the old binary's tools

`16-train-model/runs/2026-11-05-first.md`. After homelab's drome was replaced and restarted, the
session's MCP server was still the `drome mcp` process started by the previous binary: it reached
the new drome over its socket, but listed no `hosts`, which the skill reads first. `drome hosts`
served instead, as the skill allows. Kind: operational (after a rebuild, reconnect the session's
MCP server or start a new session).

## F45 — The register program's output is refused once its registration waits

`16-train-model/runs/2026-11-05-first.md`, job jb0e5c310f18d. drome ends the register attempt when
its `drome_register` call waits for the owner (`"outcome": "ended"`), so the program's
`unit.output` that follows is refused, `403 identity-ended`, and its log ends in a traceback. The
node is `blocked` as specified, and the owner's answer starts the attempt that hands it over.
Kind: the examples' register program (skip the output when drome says the call waits).

## F46 — A fine-tune held near 40 GiB, not twice the base

`16-train-model/runs/2026-11-05-first.md`, job ja04217061d4e. The skill proposes `memoryMiB` of
about twice the base's size on disk (about 18 GiB for Qwen3.5-4B's 8.8 GB); the unit's
`memory.current` stood at 39.6 GB of its 40 GiB in training, page cache included, and the merge
and save in bfloat16 fitted. Whether less would do was not tried. Kind: for the owner (the
skill's sizing rule).

---
name: drome-add-model
description: Add a model to drome, the workflow engine this session drives. Use when the owner asks to add, declare or register a model, or to use a model server drome does not have yet. Asks what is needed, finds the server's model id from drome's host, keeps any API key out of the session, applies the Model, has an outside Model approved, and checks it with a minimal hello job.
---

# Adding a model to drome

A drome Model is a manifest naming an OpenAI-compatible server and one model it serves. Jobs name
it by its name. This skill takes the owner from "I have a model server" to a Model that has
answered a job, through drome's MCP tools. Work through the steps in order, and ask rather than
guess: every value you put in the Model must come from the owner or from the server itself.

Give the person a task only once they have agreed to it: say what it asks of them, and wait for their yes.

## Where the files go

Every manifest you write is a file under `drome/` in the folder this session works in, unless the
person asks for another path: one file for each object, named after it, `<name>.yaml`, in the
folder for its kind, `drome/jobs/`, `drome/schedules/`, `drome/datasets/`, `drome/models/`,
`drome/checks/`, `drome/tools/` or `drome/policies/`. A name is unique only within its kind. To
change an object, change its file and apply that file alone. The Model goes under
`drome/models/`, its hello job under `drome/jobs/`.

## 1. Ask about the model

Ask the owner, one question at a time where an answer changes the next question:

- **The endpoint**: the server's base URL as drome's host reaches it, ending where `/models` and
  `/chat/completions` hang off it, usually `/v1` (`http://127.0.0.1:8093/v1`,
  `https://api.groq.com/openai/v1`). drome sends every request from its own host, so `127.0.0.1`
  means drome's host, not the machine this session runs on.
- **Whether it needs an API key.** A hosted provider does; a local server usually does not.
- **Whether it is outside the trust boundary**: a server the owner does not run, such as a hosted
  provider. What an outside model writes is marked as coming from outside, and drome uses it only
  once the owner has approved it.
- **The context window**, in tokens: what the server is configured to serve, which may be less
  than the model's own maximum.
- **The price**, in US dollars per million input and output tokens; 0 and 0 for a server that
  costs nothing per token.
- **How many requests the server takes at once**, for a local server with few slots, such as
  llama-server's `--parallel`: the Model's `concurrency`. drome sends it no more at once and queues
  the rest. Leave it out for a hosted provider.

## 2. Keep the API key out of this session

If the server needs a key, it is stored in drome as a Secret, and its value must never pass
through this session: never ask for it, and never accept it if the owner pastes it.

1. Propose a Secret name: the provider's, such as `groq`. The owner may choose another.
2. Ask which environment variable holds the key, such as `GROQ_API_KEY`: its name, never its
   value. Ask too which shell the owner runs drome's command in: PowerShell, or a POSIX shell
   such as bash or zsh.
3. Give the owner the one line for their shell, with the variable and the Secret's name filled in.

   In PowerShell:

   ```
   $env:GROQ_API_KEY | drome secret set groq --stdin
   ```

   In a POSIX shell:

   ```
   printenv GROQ_API_KEY | drome secret set groq --stdin
   ```

   If the key is in no variable, give `drome secret set <name> --stdin` alone: the owner runs it,
   pastes the key, and ends with Ctrl-D (in PowerShell, Ctrl-Z and then Enter).

   When drome runs on another computer, which the owner reaches over ssh, as the README's connect
   command does, the line pipes the variable to drome there, with the host and the Secret's name filled in:

   ```
   printenv GROQ_API_KEY | ssh <host> drome/bin/drome secret set groq --stdin
   ```

   The key goes from the owner's shell to drome over ssh, and never through this session.

The command is `drome secret set <name> --stdin [--project <p>]`: add `--project <p>` when the
owner is a member of several projects. The owner runs it wherever they reach drome. It answers the
Secret's name, version and project, never the value. Wait until the owner says it is done.

## 3. Ask the server what it serves

Call the tool `endpoint_models` with `url`, the endpoint, and, when the server needs a key,
`credential`, the Secret's name, with `project` if the owner has several. drome sends
`GET <url>/models` from its own host and answers the ids the server lists, `models`, with the
server's whole answer, `body`. Show the owner the ids and ask which one this Model is for; the
Model's `model` is that id exactly. A server that serves one model per port (llama-server) may
ignore the id, but declare the one it reports anyway.

If it is refused, say why and ask the owner what to change:

- `endpoint-unreachable`: no connection from drome's host, a TLS failure, or no answer in time.
  Check the URL, the port, and that the server is running.
- `endpoint-status`: the server answered with that HTTP status; 401 or 403 usually means a
  missing or wrong key.
- `endpoint-not-a-list`: the server answered, but not with an OpenAI-style model list; the URL
  probably lacks its `/v1`.
- `no-credential`: the project holds no Secret by that name; go back to step 2.
- `not-the-owner`: only drome's owner may ask an endpoint; this session is not running as the
  owner.

## 4. Name the Model

Propose a name of the form model-version-size-host, in lowercase with hyphens: the model's
family and version without dots, its size, and where it runs, such as `qwen35-4b-homelab`,
`gemma4-12b-pc` or `gpt-oss-20b-groq`. The owner may choose another name; use theirs.

## 5. Apply the Model

Write the manifest to its file under `drome/models/`, show it to the owner, then call `apply` with
it:

```yaml
apiVersion: drome/v0
kind: Model
metadata: { name: qwen35-4b-homelab, version: 1 }
spec:
  endpoint: http://127.0.0.1:8093/v1
  model: Qwen3.5-4B-Q4_K_M
  contextWindow: 32768
  timeoutSeconds: 120
  price: { inputPerMTok: 0, outputPerMTok: 0 }
```

- With a key, add `credential: <the Secret's name>`. drome sends it only to this endpoint.
- Outside the trust boundary, add `outside: true`.
- `timeoutSeconds` is how long drome waits for the server's first byte: 120 for a fast server,
  300 for a slow one on modest hardware.
- `metadata.project` names the project when the owner is a member of several; a Model in `shared`
  is read by every project, and only the owner declares there.
- A Model of that name already held takes the next version: `version: 2`, and so on.
- A server that serves no tool calls: add `toolCalls: false` (step 7 says how a hello shows it).
- With `concurrency`, from step 1, where the server takes few requests at once.

This skill adds a Model that is called. To train one, its weights can be added later, as a next
version, with the skill `drome-train-model`.

`apply` answers each object `registered` or `refused`, with every reason. Fix what a refusal says
and apply again.

## 6. Approve an outside Model

Only for `outside: true`. Ask the owner, in plain words, whether drome may use this outside model
for the project; if they agree, call `approve` with `kind` `Model`, `name`, and `project` when they
have several. The owner's consent at the client's permission prompt is the approval. Without it,
jobs that name the Model are refused.

## 7. Check it with a hello job

Offer to run a minimal job that only says hello, which shows that drome reaches the model and
gets an answer. On a yes, call `apply` with:

```yaml
apiVersion: drome/v0
kind: Job
metadata: { name: hello-qwen35-4b-homelab, version: 1 }
spec:
  nodes:
    - name: hello
      executes: agent
      model: qwen35-4b-homelab
      task: Introduce yourself in two or three sentences.
  budget: { costCapUsd: 0.01, deadlineSeconds: 600 }
```

with the Model's name in `model` and in the job's name. `apply` answers the job's id, `job`;
`view` takes that id as `job`, not the manifest's name. Follow it with a held `view`:
call `view` with it, `show` `status` and `wait: true`, which answers at the next change, and again
as soon as it answers, with no sleep between, until the job has an outcome; then call it with
`show` `result`. Show the owner what the model wrote. A
job that fails names why in its status: the model's server unreachable, a wrong id, a missing
approval, or a cap too small for a priced model.

If the status lists an open question, read it with `requests`, relay what it asks to the owner,
and respond with `response`, giving `job`, `question` and the owner's own answer as `response`,
with `as` `owner`, only once they have given it.

If the hello fails with a refusal naming tool choice or tool calls, add `toolCalls: false` to
the Model and apply its next version: the model's server serves no tool calls. drome then sends it
no tools, for nodes that only answer in text, and refuses a job whose node on it is granted a tool,
or appends, exports, registers, grows or joins a Conversation. Run the hello job again.

## What this skill uses

- `endpoint_models`: the ids a server lists, asked from drome's host
- `apply`: the Model, and the hello job
- `approve`: the owner's approval of an outside Model
- `view`: the hello job as it runs, with `show` `status`, and what it delivered, with `show`
  `result`
- `requests`: a question the hello job asks, to relay to the owner
- `response`: the owner's own answer to it
- `drome secret set <name> --stdin [--project <p>]`: run by the owner, for a key, from an
  environment variable piped into it

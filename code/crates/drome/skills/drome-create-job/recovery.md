# When a node fails

Read this before you add recovery to a node, and whenever a node of a running job fails or
blocks. A failed attempt is not the end of a node: drome tries again where the node allows it, and
asks a person where it does not. A job is fixed while it runs, never by cancelling it.

## What drome does on its own

Every failed attempt has one class, which `view` shows. A node's `recovery` says what drome does
for some of them, within what the Policy allows:

```yaml
recovery:
  transient: { retries: 2, backoffSeconds: 10 }     # a server that did not answer, tried again
  capability:                                       # an output that was not good enough
    retries: 2                                      # tried again on the same model first
    pool: [qwen35-4b-homelab, gemma4-12b-pc]        # then escalated to, weakest first
    maxEscalations: 2
  seeFailure: true                                  # the next attempt is told why the last failed
  amend: true                                       # the next attempt reads its last outputs
```

- **`transient`**: a model's server unreachable or timed out. Retried on the same model, waiting
  longer each time.
- **`capability`**: the output did not pass its contract, or the model gave up, or a request
  overflowed the model's window. Tried again on the same model `retries` times, each attempt told
  why the last failed, then escalated to the next model of `pool` that has not failed the node.
  Declare `retries` for a small model with an output contract: one bad JSON answer is usually
  right the next time. The policy caps it, `maxCapabilityRetries`, 2 in the base policy.
- **`seeFailure: true`**: the next attempt's first request carries the failed attempt's class and
  reason. Declare it on every agent node with an output contract: a model told what the Check found
  fixes that, rather than guessing again.
- **`amend: true`**, on agent nodes only: the next attempt reads the node's last outputs, whole
  when they fit, and amends them rather than starting over. Declare it where an output is long and
  mostly right, such as code that failed one test; the attempt then also reads what was wrong with
  `seeFailure`.
- **`policy`** failures, such as a refused tool call or a model the labels forbid, are never
  retried: they need a change to the job or to the policy.

## When a node blocks with a question

When drome has nothing left to try, the node blocks with a question for the person, and `requests`
offers it to them: its `needed`, `why` and `options`, usually `retry` and `fail`. Relay it, and
read with the person why the node failed: `view` gives each attempt's class and reason.

- **A program that failed**: its reason ends with the last lines of its standard error, and the
  attempt's record in the log names its standard output and standard error, each read whole with
  `artifact`.
- **An output that failed its check**: the question names its digest beside the reason; read it
  with `artifact` to see what was wrong before anyone answers `retry`.
- **A node `skipped`** did not run because every input it reads is an absent optional output: it
  is not a failure, unless it is the job's result.

- **Answering `retry` starts a new attempt** of the node, under the job's declaration as it then
  is. So fix the cause first, then answer `retry` with the person's word.
- **Answering `fail` fails the node**, and no node that reads it can run.

## Fixing a running job

To change a running job, change its file and `apply` it again, on the person's yes, with the same
`metadata.name`. drome answers `reapplied` and the `changes`: a node not yet started runs as
changed, a running node takes the change at its next attempt, and a finished node that changed is
derived again, its readers marked stale. Then answer the blocked node's question with `retry`.

- **Running a job again**: a job runs again only after its outcome, or under a new name; applying a running job's file again, whatever its `metadata.version`, is a re-application.
- **A corrected Check**: a re-application takes the newest version of each Check a node's output contract names without a version, and lists them in its `changes`; one named `name@version`, and the job's `accepts`, stay as admitted.
- **The policy** stays the one the job was admitted with: a corrected policy reaches only a new job.
- **drome may start a changed node itself**: when a re-application makes a blocked node stale,
  drome starts its new attempt and closes the earlier question. A `retry` sent to that question
  is then refused `not-current`: nothing is wrong, and no answer is needed.

Only the nodes may change. A re-application that changes the `budget`, `result`, `accepts` or
`policy` is refused; a job that needs a larger budget runs again as a new job, once this one has
an outcome.

Never cancel a job to fix it: cancelling ends every node, and the work already done is not carried
into a new job. Cancel only when the person asks to stop.

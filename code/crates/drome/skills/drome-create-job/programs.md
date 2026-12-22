# Program nodes and code in a sandbox

Read this before you write a program node, or give an agent a sandbox Tool. A job runs code in two
ways: a **program node** runs a command in an image, with no model in it; an **agent granted a
sandbox Tool** writes code and runs it while it works. Both run in a unit of their own, with no
network: the code reaches drome and nothing else.

Training or registering a model is the skill `drome-train-model`'s.

## A program node

```yaml
- name: count
  executes: program
  program:
    image: docker.io/library/python:3.13-slim    # must be on drome's host: see below
    command: [python3, /app/count.py]
  inputs:
    - { dataset: notes }
  output: { strength: schema, schema: { type: object } }
  resources: { cpus: 2, memoryMiB: 2048, diskMiB: 4096, maxRunSeconds: 900, maxWaitSeconds: 600 }
```

- **The image** must already be on drome's host, as for a Check (below): ask the person which
  one, or the owner to pull it. A program node declares an output contract, `output`, always.
- **Its inputs**: `drome-input list` prints one line per input it may read, its name and digest,
  and a Dataset item's number and path; `drome-input read <name>` writes that input's bytes to
  standard output. Another node's named output is read as `<node>/<output>`.
- **Its answer**: `drome-output answer <file>` hands over the file as the node's final answer, and
  `drome-output <name> <file>` as one of its named outputs. Write the file first, then hand it
  over; a later hand-over of the same name replaces the earlier one. A named output declared
  `optional: true` may be left out (see `planning.md`).
- **What it prints**: its standard output and standard error are kept for every attempt, each up
  to 1 MiB, and readable from the job; a failed attempt's reason quotes the end of standard error.
  Print progress and the reason for a failure there.
- **Scratch space**: write working files under `/work`, which the unit has when the node declares
  `resources.diskMiB`, empty when the unit starts and removed with it. Do not write large files to
  `/tmp`.
- **A checkpoint**, `checkpoint: <path>`, is a path the attempt writes and the node's next attempt
  starts with, for long work that should resume rather than start over.

## A Check that runs a program

A Check whose `runs` names an image and a command runs that program in a container of its own,
which drome starts from the image on its own host, with no network; drome never fetches the image
for it. So the image must be in containerd's namespace `drome` on drome's host before the Check
runs, or every output it judges fails to be checked.

- **Propose an image for the program's language**: for Python, `docker.io/library/python:3.13-slim`,
  which holds Python's standard library and nothing else. A program that imports a package needs
  an image that holds it, which the person names.
- **Never assume the image is there.** Give the owner the line that shows whether it is, run on
  drome's host:

  ```
  ctr -n drome images ls | grep python:3.13-slim
  ```

- **If it is not there**, give the owner the line that pulls it, run on drome's host:

  ```
  ctr -n drome images pull docker.io/library/python:3.13-slim
  ```

  Both lines are the owner's to run, as a user who may reach containerd, never this session's.
  Wait until the owner says the image is there before the job that uses the Check is applied.

## Resources

A program node's `resources` say what its unit is given: `cpus`, `memoryMiB`, `diskMiB`, `gpus`
with `gpuKind`, and `maxRunSeconds`. Read `hosts` first: a node asking for more than the host
offers, or for more than the Policy's `maxResources`, is refused when the job is applied.

An attempt waits until all of its resources are free. It must say how long it may wait,
`maxWaitSeconds`, unless the job's Policy gives a `resourceWaitSeconds`; without either the job is
refused `no-resource-wait`. Past its wait the node blocks with a question to the person: keep
waiting, or fail.

An attempt still running at `maxRunSeconds`, or past its `memoryMiB`, is stopped and fails.

## Code an agent runs: a sandbox Tool

An agent granted a `sandbox` Tool runs commands in its own unit while it works, and the unit is
thrown away with the attempt. Its working directory is `/tmp`, and the Tool's description, which
the model is offered, already tells it how to read the node's inputs with `drome-input`. To hand
over a file as one of the node's named outputs, the node declares the output with a `file`, the
path in the working directory, and the model writes the file there and calls `drome_publish` with
the output's name:

```yaml
outputs:
  - { name: code, file: out/solution.py }
  - { name: tests, file: out/test_solution.py }
```

A VM sandbox, a sandbox Tool that boots a VM from a disk image, is in `tools-and-datasets.md`.

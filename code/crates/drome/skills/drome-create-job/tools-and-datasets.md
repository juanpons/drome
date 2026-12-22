# Datasets, Checks and Tools

Read this before you make a Dataset, a Check or a Tool, or grant a Tool that reaches a machine. A
job reads only what its project holds, so what it is missing is made first, each with its own
manifest in a file in its kind's folder under `drome/` (`drome/datasets/`, `drome/checks/`,
`drome/tools/`), shown to the person, and applied with `apply` only on their yes.
A Model, a Policy and a Secret are never this skill's to make: a Secret holds a key or a password,
and is the owner's.

## Labels

Everything drome stores carries labels, and an output carries those of everything its attempt
read:

- `confidentiality`: `public`, `internal`, or `private` to a `principal`, the person, customer or
  dataset the material belongs to.
- `use`: what it may be used for; drome adds `outside-provenance` to anything an outside Model or
  Tool touched.
- `integrity`: `trusted` or `untrusted`. Untrusted content cannot authorise an act without an
  approval.

A Dataset or Tool that declares no labels gets the most restrictive: private to the job, every use
restriction, untrusted. So declare what is true, and ask the person when you do not know. drome
never lets a model read what its labels forbid, so a private Dataset is read only by the models the
Policy allows for it, never by an outside one: say so when you plan the job.

A question about private material is shown only to its readers: the people the policy's `readers`
list for its principal, or, where they list none, the owner and this session. A `requests` entry
holding `cut` names the principals whose readers leave you out.

## A Dataset

```yaml
apiVersion: drome/v0
kind: Dataset
metadata: { name: meeting-notes, version: 1 }
spec:
  labels:
    confidentiality: { level: private, principal: team-a }
    integrity: trusted
```

Apply the manifest, then add its files:

- **A folder or files**: `drome dataset import <dataset> <path>...`, run in the folder that holds
  them, by the person or, on their yes, by you where the CLI is installed. One import is one new
  version of the Dataset.
  A file given by its path keeps that path, relative to the directory the command runs in, so
  run it where the paths will mean something to a model. A file already there unchanged is
  skipped; a changed file is a correction of the item at its path.
- **A folder as the argument**: each of its files keeps its path relative to the folder imported, not to where the command runs.
- **A short text**: `dataset_import`, with the Dataset's name and the text, one item of up to
  1 MiB.
- **Replacing an item**: import the file again at the same path, and it replaces the item there; at a new path it is added beside the old one.

A node reads a Dataset as an input, `{ dataset: <name> }`, and is given its current items, each
with its number and path: an item a later one corrects is left out. A node that compares versions,
or audits the corrections, declares `{ dataset: <name>, items: all }` and is given every item.

Deleting a Dataset is the owner's, with `delete` and the kind `Dataset`, as for any other object
the project registered. After a delete:

- **The name can be applied again**: it takes the next `metadata.version`, and starts with no
  items. `objects` leaves a deleted Dataset out, and lists it with `all`, marked `deleted`;
  `object` reads its earlier versions, each marked `deleted`.
- **An object may name an item of a deleted Dataset**, such as a Model's `weights` or a VM
  sandbox's `vm.disk`: `object` then answers `deleted`, naming the field and the digest, and
  `objects` marks its entry `names-deleted`. A job reading those bytes is refused.
- **Importing the same bytes again restores the item** under its old digest, into any Dataset, and
  every object naming it works again: the way back from a Dataset deleted by mistake. Hash the file
  first and compare it with the digest the object names.

## A Check

A Check runs a program, in its own unit, on an output it reads at `/run/drome/output`, and reports
by its exit status: 0 passes, 1 fails, 2 undecided.

```yaml
apiVersion: drome/v0
kind: Check
metadata: { name: valid-json, version: 1 }
spec:
  runs:
    image: docker.io/library/python:3.13-slim    # must be on drome's host: see programs.md
    command: [python3, -c, "import json; json.load(open('/run/drome/output'))"]
```

Its image must already be on drome's host: read "A Check that runs a program" in `programs.md`.

A Check you make is for an output contract. One used by a fuse or by the job's acceptance contract
must declare how often it passes wrong work, `falsePositiveRate` with `validatedCandidates`,
measured elsewhere: that measurement is the owner's.

A Check may judge many cases in one run: it declares `cases`, a Dataset labelled `evaluation-only`
whose items are the cases, and reports a result for each. It judges by its program, by a judge
Model (`judge: { model }`) or by a person (`judge: { person: owner }` or `session`). Held-out cases
for a trained model are the skill `drome-train-model`'s.

## A Tool

A Tool's `class` says what it may do: `reads` changes nothing, `sandbox` acts only inside the
attempt's own unit, and `acts` changes something outside, so it declares `riskClass`, such as
`send-outside` or `delete`, and `compensation`, what undoes it or why nothing can. Its
`description`, and `parameters`, a JSON Schema of its arguments, are what a model is offered with
it: write them so that a model can call it right the first time. An MCP server's Tool that declares
neither takes the server's own.

- **An MCP server**: `endpoint: mcp://<host>:<port>/<path>`, with `credential`, a Secret of the
  project, when it needs a key. A server's Tool lists its `calls`, each a tool of the server by
  the name the server gives it, with that call's `class`, and for one that acts its `riskClass`
  and `compensation`; what is the server's, its endpoint, credential and resources, is the Tool's
  once. A node is granted `<tool>.<call>`, or the Tool's name for every call it lists, and a model
  is offered a call as `<tool>_<call>`. A tool that brings its own manifest is installed with
  `install`, and a session calls an installed tool's calls itself with `calls` and `call`.
- **An outside Tool**, `outside: true`, a server the owner does not run, needs the owner's approval
  for the project before a job may use it: the owner gives it with `approve`.
- **A sandbox**: `class: sandbox` with `sandbox: { image, command }`, a program run in the
  attempt's unit for each call (see `programs.md`).

### drome's ssh Tool

A Tool whose `endpoint` is `drome:ssh` runs one command on a host its manifest lists, as that host's
user, with the key its `credential` holds, a Secret the owner makes. Each host is pinned by its
public key, so a node can reach no other.

```yaml
apiVersion: drome/v0
kind: Tool
metadata: { name: router-ssh, version: 1 }
spec:
  endpoint: drome:ssh
  class: acts
  riskClass: configure-device
  compensation: { command: "/sbin/reload_config", reason: "reloads the saved configuration" }
  credential: router-key
  ssh:
    hosts:
      - { name: router, address: 192.168.1.1, user: root, hostKey: "ssh-ed25519 AAAA..." }
```

A call names `host`, `command` and optional `stdin`, and is answered its exit status and output.
Read the host's key from the person, never from the host itself.

### drome's VM sandbox

A sandbox Tool declaring `vm` boots a fresh VM, in the attempt's own unit, from a disk image held
as a Dataset item; the VM is gone when the attempt ends, and the item is never changed. Import the
image into a Dataset first, then name its item by its digest:

```yaml
apiVersion: drome/v0
kind: Tool
metadata: { name: test-router, version: 1 }
spec:
  class: sandbox
  description: OpenWrt 25.12.6, for testing configuration changes.
  vm:
    disk: <the image item's digest>
    ports: [22, 80]
    address: 192.168.1.1     # the image's own fixed address, if it has one
    kvm: true                # only where `hosts` lists kvm
```

A model calls it with `boot` first, then `vm` to run a command in the VM, `run` to run one in the
unit beside it, and `put` to copy one of the node's inputs into the VM. Declare `kvm: true` only on
a host whose `hosts` resources list `kvm`; elsewhere `kvm: false` boots it emulated, several times
slower. A boot that answers `kvm-unusable` is fixed by `kvm: false`.

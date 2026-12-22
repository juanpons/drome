# Planning a job

Read this before you plan a job of more than one node, or one that reads many items. It is about
the shape of the graph: how much one node can do, where to split, and what goes to code or to a
model.

## Show the graph first

Before any manifest, tell the person the plan in words: each node, what it reads, what it emits,
which model or program does it, and which node's output is the result. A plan is cheap to change
and a job is not. Write the manifest only once they agree.

## How much one node can do

An agent node works within its Model's window, the tokens one request may hold, which `object`
gives as `window`. Two limits decide what a node can do in one attempt:

- **What it reads.** An input that is text and fits, beside the node's instructions and task,
  within its budget is given to the model whole. Any other input is only named, and the model reads
  it with `drome_read`, a tool call per piece. A model that must read many pieces works slowly and
  loses the thread; one that is given its input whole does not. A node's budget is its Model's
  window unless the node or the Policy says less.
- **What it writes.** The answer is one response, within the window too, and cut at the node's
  `budget.maxTokens` when it declares one: a response cut there fails the attempt. Ask a node for
  an answer of a size a model writes well, not a whole report of many parts.

The Model's `timeoutSeconds` is how long drome waits for the next byte from its server, not for the
whole answer: a slow model that keeps sending is never cut by it.

A Dataset item read as an input carries its path, as `drome: input from <dataset> item <n> <path>,
<digest>:`, so a model can tell the items apart and name them in its answer.

## Where to split

Split work into more nodes only where a limit forces it: inputs too large to be given whole, an
answer too long for one response, or work that needs a different model, a program, or a tool
another node must not have. Every edge costs an output contract and a hand-over; a graph of many
small nodes is slower and fails in more places than one node that fits.

When the inputs are too many for one node, give each node a share of them, or let a program do the
part that is exact, and keep the judgment for a model reading what the program made.

- **A split whose number of parts depends on the data**: a program declares as many named outputs
  as the largest case needs, each beyond those always there `optional: true`, and hands over only
  the parts it made. A reader of a part not handed over is skipped, and a node gathering every
  part's reader reads those that ran.
- **Many nodes on one small model**: put them side by side, never in a chain. A Model declaring
  `concurrency` gets that many requests at once and drome queues the rest; a chain made to order
  them makes every block stop all the nodes after it.
- **A mechanical node on a small model** declares `requests: none`, so its model cannot stop the
  job to ask.

## Code for exact work, models for judgment

Give a program what has one right answer: counting, sorting, parsing, converting a format,
splitting files, running tests, comparing against a list. Give a model what needs judgment:
reading, summarising, choosing, writing. A model asked to count or to copy exactly makes mistakes a
program does not. A program node, or a sandbox Tool an agent runs code in, is how a job runs code:
read `programs.md`.

## Check each output against what reads it

For each edge, say what the reader needs from the output: its format, its fields, its size. Then
make sure the producer's output contract checks exactly that, with a Check of the project or a JSON
Schema, so a bad output stops at the edge and does not reach the reader. A reader may declare the
`type` it expects on its input; drome checks it against the producer's contract when the job is
applied.

## Try a few items first

Before a job reads hundreds of items, run it on a few: a Dataset of three or four of them, or a
first version of the job that reads only those. Show the person what came out. Only when they are
satisfied, change the file to read everything and apply it as a new version.

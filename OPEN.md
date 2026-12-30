# drome — what is open

Every question drome has not answered, in one place, each with **what would settle it**. Nothing
here is a vague "later": an item either names the event that answers it or the work that would.

Opened by the owner's review, 2026-09-23, with seventeen questions. OQ-16 and OQ-17 came from
reading code/PLAN.md the same day, where they had been recorded on their own. A question once
decided moves under **Decided**, kept because files cite it. Items carry stable ids (`OQ-n`),
never renumbered or reused, so a file can cite one.

Decisions already taken are not here. Each sits beside what it decided, struck through with its
reasoning, under "Decided in …" at the end of its area or section in
[FUNCTIONAL-SPECS.md](/specs/FUNCTIONAL-SPECS.md), where they would bury the questions that are
still open.

`tools/python/specs/check_open.py` fails if a file cites an `OQ` that is not here, if an open
question is recorded in a section list instead, or if a decided list does not point back here.

## Specification

### OQ-2 — Width from measurement
Width is declared and capped by policy (#2, #122). Setting it from measured coverage and
selection accuracy needs history drome does not have.
**Settled when** drome has run enough jobs for a task class to hold selection accuracy per width.
*Was: Open in section 3, item 5.*

### OQ-3 — Provisional survivors
FlashEvolve promotes a candidate leading on the first fraction α of its evaluation and marks
everything derived from it stale if it is later removed. Its authors left it out of their main
evaluation and it was sensitive to α.
**Settled when** there is a use case whose evaluation is long enough to pay for it, and a measured
α — or never, which is also an answer.
*Was: Open in section 3, item 6.*

### OQ-4 — Checks ordered by informativeness
Cheapest-signal-first refined into most-informative-first (#23). FS-181 runs the declared checks
in the order declared.
**Settled when** check results per candidate have accumulated enough to rank checks by what they
decide, which FS-198 already records.
*Was: Open in section 3, item 7.*

### OQ-33 — drome's skills served over MCP
*Cited from this file alone: opened with OQ-30's decision, and waiting for an event.*
OQ-30 ships drome's add-model skill as a folder in SEP-2640's shape, served as plain MCP
resources under `skill://` and by `drome skill get`, which a session or the owner writes into a
project. MCP's Skills extension (`io.modelcontextprotocol/skills`, SEP-2640) adds `skills/list`
and `skills/get`, so a host would find and load drome's skills from its MCP server alone,
matching drome's version, with no copy in the project. It needs drome's MCP server to
move from the protocol revision 2025-06-18 to 2026-07-28 or later, which is stateless and starts
with `server/discover` in place of `initialize`.
**Settled when** a client the owner uses (Claude Code, Claude Desktop) supports the extension,
per the extension's client matrix (on 2026-10-21 it listed no Claude Code, and Claude Desktop
without Skills); then an area moving drome's MCP server and declaring the extension over the same
entry and files. Issue to open with it.

### OQ-57 — academia beyond LoRA and beyond Llama's shape
*Cited from this file alone: opened by the owner 2026-11-04, at OQ-56's decision, "we had a OQ
to extend fine tuning to other than LoRA, add the choice of other pre training base other than
llama on that same OQ so we will chase it latter"; no such question was open, so this one holds
both, and no file has a gap it fills yet.*
academia does one thing of each kind: area 7.4 fine-tunes with LoRA alone, the adapter merged into
its base (OQ-53, 2a), and area 7.5 will pretrain a decoder in Llama's shape alone (OQ-56, 1a). Both
were chosen as the first step, not the last, and two directions are left to chase:
1. **How it fine-tunes**, beyond LoRA: the methods OQ-53 weighed and did not take, preference
   training (DPO) from labelled pairs (OQ-53, 2b) and full fine-tuning (2c), and any that a task
   comes to need. On homelab's Arc, OQ-53 found LoRA the only method these GPUs carry for models
   of 1B to 4B; full fine-tuning becomes affordable for the tiny models area 7.5 pretrains, whose
   whole weights and optimizer state fit a few GiB (OQ-56).
2. **What it pretrains**, beyond Llama's shape: any architecture Transformers has (OQ-56, 1c), and
   encoders in BERT's shape for classifying (OQ-56, 1b). Each must still reach a weights artifact
   (area 7.4) that a Check can score, and a decoder that drome serves must convert to GGUF, which
   llama.cpp's converter does for some architectures and not others.
No choice is put yet: each waits on a task the first method or shape cannot do well, named by the
owner, as OQ-56's repair task was.
**Example 13 found such a task** (2026-11-05): LoRA at rank 16 on the 8.39M-parameter
`repair-tiny` barely moved its loss (0.49 to about 0.3 over 3,000 steps) and the model ignored the
manifest it was given; full fine-tuning (1, 2c) is the next step that run points at, along with a
corpus whose text items end after each manifest (F43). Not yet put to the owner as a choice.
**Settled by** an area that widens academia by one method or one shape, specified once the owner
names such a task; or by the owner deciding one method and one shape are enough, which is also an
answer. Not before area 7.5 is built.

### OQ-60 — A declared node reading what growth made
*Cited from this file alone: opened by the owner 2026-11-09, discussing UC1's run ([run note](/intent/use-cases/UC1/runs/2026-11-06.md),
D32, D33): "the enhancement needed to growth can be an open question to be dealt latter on".*
A declared node names its inputs at admission, so it cannot read the nodes another node creates
at run time (FS-231), and an owner's output is its own answer, not its children's, though it
finishes after them (FS-239). A job whose number of parts a model chooses therefore has no
declared node that gathers them. Ways weighed in D32: an owner declares an output set made of its
children's outputs (with node output sets, D25); a fixed number of parts instead of growth; the
owner also creating the gatherer, which then cannot read another owner's children. UC1 no longer
needs it: with output sets a node writes its output over many steps, so one node per source does
(D33).
**Settled when** a use case needs a model to choose how many parts to make and a declared node to
read them all, or by the owner deciding output sets make it unneeded.

### OQ-66 — A node amends its last output
*Cited from this file alone: opened by the owner 2026-11-09 (issue #254) from UC1's run (D16, item 8): "a
crucial change".*
A new attempt never continues the last (FS-112): after a complaint it reads the reason (FS-151)
but not the output complained about, so a coder rewrites a whole server for one failing test.
**Decided by the owner, 2026-11-09**: a node declares, beside `seeFailure`, that its next attempt
reads its own last output and amends it; for all three causes of a new attempt: a complaint, an
output that failed a Check, and an input that changed.
Choices, the first recommended in each:
1. **The declaration**: (a) `recovery: { amend: true }`; (b) `seeOutput: true`.
2. **How the attempt gets it**: (a) as an input line, `drome: your last output <digest>`, whole
   when it fits and by `drome_read` otherwise, and with a sandbox Tool also as a file there, so only
   the changes cost output (OQ-67); (b) in the request only.
3. **After an input changed**: (a) the old output and the new input, the attempt told which input
   changed; (b) the old output alone.
**Chosen by the owner, 2026-11-10**: 1a, 2a, 3a.
**Specified** 2026-11-11 as area 2.7, "A node amends its last output" (FS-677 to FS-681, BS-652 to
BS-656), in batch 3 with area 2.6. Settled at its writing: only an agent node may declare `amend`
(4a), a program carrying what it needs in its checkpoint; the last outputs are those of the most
recent attempt that handed any over.
**Settled when** area 2.7 is built.
**Built** 2026-11-11 as area 2.7, in batch 3: tests PRs #266, #268 and #269, build PR #267 (merged as
0d4d420; run 1623 green on 5c00dea's tree); area 2.7 closed on CI.

### OQ-67 — A node's several outputs
*Cited from this file alone: opened by the owner 2026-11-09 (issue #255) from UC1's run (D24, D25, D28, item 7).*
A node has one output, the model's final answer. Code an agent runs in its sandbox cannot publish
what it made (FS-375), so a model must retype it, and one node cannot hand two consumers two
different sets (UC1's train and held-out incidents).
**Decided by the owner, 2026-11-09**: a node can output several datasets, named as its inputs are,
in addition to the model's message; each output is one item (a JSON Lines file holds many records),
so a Check reads it as one file at `/run/drome/output`, unchanged; an output may add a restriction to
its labels (such as `evaluation-only`), never remove one; a consumer names the output it reads.
Choices, the first recommended in each:
1. **The declaration**: (a) `outputs: [ { name, file, checks, labels } ]` on the producer,
   `{ from: <node>, output: <name> }` on a consumer; (b) a map by name.
2. **How a sandbox's file becomes an output**: (a) the model calls drome's own `drome_publish
   <name>` once it has checked the file; (b) every declared file present at the attempt's end.
3. **Beyond the job**: (a) outputs live in the job, re-derived like any; keeping one across jobs is
   an append to a Dataset (`appendsTo`, an effect, FS-320), as UC1's held-out set needs for its
   evaluation; (b) an output names a Dataset and writing its new version is a derivation, not an
   effect (a change to FS-320).
**Chosen by the owner, 2026-11-10**: 1a, 2a, and 3a narrowed: an output has no `appendsTo` of
its own. Outputs live in the job; keeping one beyond it is a separate effect node, at the job's
end, that reads `{ from: <node>, output: <name> }`, declares `appendsTo` and appends it by
reference (`drome_append`'s `reference`, never retyped), so the producer stays a derivation.
drome-create-job is to tell a session this pattern (OQ-69).
**Specified** 2026-11-11 as area 2.6, "A node's several outputs" (FS-665 to FS-676, BS-640 to
BS-651), in batch 3 with area 2.7 and OQ-65's output sentence (FS-676). Settled at its writing: an
agent with no sandbox publishes content (1b) and a program uses `drome-output`; every declared output
is required (2a); a later publish of a name replaces the earlier, and the Checks run after the
attempt, all outputs published together or none (3a).
**Settled when** area 2.6 is built.
**Built** 2026-11-11 as area 2.6, in batch 3: tests PRs #266, #268 and #269, build PR #267 (merged as
0d4d420; run 1623 green on 5c00dea's tree); area 2.6 closed on CI.

### OQ-69 — What drome-create-job tells a session
*Cited from this file alone: opened by the owner 2026-11-09 (issue #257) from UC1's run (D3, D7, item 10);
area 5.10's skills are the owner's specs (OQ-30).*
UC1's session lacked what drome-create-job does not say: answering a failed node's question is a
retry, a change is re-applied to the running job and never cancelled (FS-275), `seeFailure` on
agent nodes with a Check; how large a node's work can be (inputs whole when they fit the Model's
`contextWindow`, named for `drome_read` otherwise; the answer's size and the Model's timeout as the
real limits); program nodes (how a program reads its inputs, `/work` not `/tmp`, `resources` and the
Policy's `resourceWaitSeconds`); private material and placement; and planning (show the graph
first, split only where a limit forces it, code for exact work and models for judgment, check each
output against what reads it, try a few items first).
**Decided by the owner, 2026-11-09**: no new skill; drome-create-job gains that information, and
OQ-61 to OQ-68's features once built; last of the nine.
Choices, the first recommended in each:
1. **When**: (a) once, after OQ-61 to OQ-68 are built, so it describes what exists; (b) recovery and
   sizing now, each feature as it lands.
2. **Shown by**: (a) UC1's next run under `test/`, a session following the skill end to end, as
   area 5.10 closed; (b) the suite's checks of the file alone.
**Chosen by the owner, 2026-11-10**: 1a, 2b: the suite's checks close the area. Later, a new
session repeats all the examples and UC1 following the skill; that run is not the area's gate.
Before it, every Dataset is made again (the owner, 2026-11-10, at area 5.21's review), so items
carry paths (FS-629) and one version an import (FS-623); since area 5.22 (OQ-71) the owner deletes
each with `drome dataset delete` and makes it again under its own name.
The skill also tells a session: keep computing nodes derivations, and put a write beyond the job
in its own effect node at the end (OQ-67, 3).
**Settled by** an area that specifies it, once the owner has chosen, and its run.
**Decided by the owner, 2026-11-12**, at the area's writing: the coordinating session drafts the
skill's text with the specs (a); the skill may also make a Dataset, a Check and a Tool, each on the
person's yes (b); `SKILL.md` keeps the steps and four reference files hold the rest (a); and a
program's `drome-input` and `drome-output answer` are specified (a). **Specified** the same day as
area 5.23, "What `drome-create-job` tells a session" (FS-684 to FS-687, BS-659 to BS-662; FS-512,
FS-513, BS-469 and BS-471 amended), the text under `specs/skills/drome-create-job/`
(`specs-5.23-v1`; `-v2` corrects ARCHITECTURE's `drome-output answer` to the build).
**Built** 2026-11-12: tests PR #273, build PR #274 (merged as ca4873d; main's run 1644 green).
**Settled** 2026-11-12 on the suite's checks (2b): area 5.23 closed, #257 closed. The wiki's
Skills page and Concepts describe the skill's new parts and `drome-output answer`.

## Architecture

### OQ-84 — The tools in folders of drome's repository
*Opened 2026-12-29 by the owner: "i am reconsidering the current git structure of drome tools. as
more tools are added, it becomes confusing." The tools left, or were born outside, because "of the
time any change takes in drome due to extensive testing".*
This reopens OQ-79's choices 1 and 7b. Four tools now have a repository each: academia, panorama,
cronica and piloto. The owner's proposal: each in a folder of `tools/`, as a direct copy, the
wikis apart; a change to a tool does not start drome's whole suite; a release tests everything.
**Measured**, 2026-12-29, from CI's runs:
- drome's suite takes 56 to 61 minutes on drome-ci and about 22 on drome-ci-2, and runs on the
  branch and again on `main`.
- academia's CI takes about 22 minutes and panorama's about 2.5. cronica (84 tests) and piloto
  (45) have no CI; each one's tests take about a minute on desktop.
- A scratch copy with the four under `tools/` passed the spec checks of drome, academia and
  panorama, and cronica's and piloto's tests. CI itself was not tried.

**What it gains.** One place for the code, the issues and the pull requests. It saves no test
time against today: a tool's change already starts nothing of drome's.
**To choose:**
1. **Which folders.** (a) academia, panorama, cronica and piloto; the agora stays in
   `code/crates`, and dromos, an operating system and no tool, in its own repository; (b) dromos
   too.
2. **The academia drome's suite runs.** (a) The released image `tools/academia.pin` names, as
   now; (b) one built from the folder, so that every change of academia's starts drome's suite.
3. **What a change runs.** (a) The suites of the folders it touches, drome's for any file that is
   in no tool's folder, and none for a short list of paths no suite reads; (b) as (a), with no
   such list, so that a README starts the suite unless its commit says `[skip ci]`.
4. **CI for cronica and piloto** (the owner, 2026-12-29: "maybe we should also add ci to piloto
   and cronica"). (a) Their own tests, on the Windows runner; (b) those and `drome tool check`,
   which needs drome's Linux binary to reach a server on Windows; (c) none.
5. **What a release tests.** (a) Every tag `drome-v*`, candidates too, runs every suite before it
   builds, the tools' against the drome of that tag; (b) the final tag alone, a candidate relying
   on `main`'s runs as now.
6. **A change of drome's that breaks a tool.** (a) It shows at the release (5); (b) a change of
   `specs/TOOLS.md` or of the tool check also runs the tools' suites against that build.
7. **The history.** (a) A direct copy in one commit that names each repository and commit it came
   from; the old repositories stay, archived, with their history, tags and releases; (b) `git
   subtree`, which brings the histories into drome's.
8. **The wikis.** A wiki belongs to its repository, and archiving a repository on GitHub makes
   its wiki read-only. (a) The tools' pages move into drome's wiki, and then the old repositories
   are archived; (b) the old repositories stay open to carry their wikis.

**Recommended** by the coordinating session, 2026-12-29: (a) in all eight. 2a is what makes 3a
safe: drome's suite reads nothing of a tool's folder, which FS-960 now requires and a scenario
checks. 6a is the owner's own rule, "only when a release is compiled everything should be
tested"; its cost is that such a fault is found late.
**Decided by the owner**, 2026-12-29, as recommended: 1a to 8a ("Approve the draft"). The agora
stays because drome starts it and is built and tested with its source (FS-823). Specified as area
12.4, FS-1000 to FS-1005, with FS-960 and BS-954 rewritten; tagged `specs-tools-folders-v1`.
`code/PLAN.md` changes with the workflows, when they are built. Nothing has moved yet.
**The names, decided by the owner**, 2026-12-29: "stop using greek names for the tools, as i add
more tools it becomes strange. i think the tools should be called by device name, like drivers.
that except drome, dromos, agora and academia." A tool is named after the device at its other
end, as specifically as its code requires: panorama becomes **`android-phone`**, cronica
**`windows-pc`** and piloto **`jumping-sumo`** ("Use these names"). They are renamed as they move,
in a commit after the copy. Above, the old names stand as they were when the question was asked.
**Tried**, the same day: the four things CI had to be shown to do work, and a skipped job still
waits for its runner (ARCHITECTURE.md, "The tools' folders and their suites"). Both are in
`specs-tools-folders-v2`.
**Built** 2026-12-29 in batch tools-folders: tests PR #406, build PR #407, merged as 22a1ce90;
ARCHITECTURE.md, "As built in batch tools-folders". Of 8a, the old repositories and their wikis
are still to be moved and archived, and the tools reinstalled under their new names, each step
with the owner.
**Settled by** area 12.4 built and one release made through it. The release is still to come.

### OQ-85 — panorama: agents read the internet
*Cited from this file alone, until its areas are specified.*
*Opened 2026-12-29 by the owner: "i want to add a new tool that will give the agents read access
to internet via playwright. it will be an integral part of drome, same as agora. written in Rust.
the name will be panorama ( old panorama is being renamed to android-phone )."*
No node can read the web today: a unit reaches drome's gateway and its tool proxy alone (FS-51).
In entries dated before this one, "panorama" is the phone tool, now `android-phone` (OQ-84).

**What it changes.**
- OQ-79 had tools "installable in runtime, not be integrated in the code". panorama is drome's
  own, as the agora is, by the owner's word above.
- The agora is no Tool and is granted to no node. panorama's calls are granted to nodes, so it is
  also one of drome's own Tools, as the ssh Tool is (area 1.14). Those list no calls (FS-870);
  panorama does, so that requirement changes.
- FS-252 has every outbound connection recorded. One call of panorama's opens many, to hosts no
  manifest names.

**To choose:**
1. **Its form.** (a) A crate of its own, `code/crates/panorama`, with one binary, an MCP server
   that depends on nothing of drome and can be used without it; drome starts it as it starts the
   agora, ships it in the same archive and supplies its Tool; a node reaches it only if granted
   it, and no browser runs before the first call; (b) part of drome's own binary.
2. **What drives the browser.** (a) Playwright, through the crate `playwright-rs`, its version
   pinned and kept behind an interface of our own; Playwright's server needs Node.js, which stays
   in the browser's image; (b) `chromiumoxide`, with no Node.js and Chromium only, where waiting
   for a page and turning it into text are ours to write.
   **Chosen** by the owner, 2026-12-29: (a) ("ok for playwright").
3. **Where the browser runs.** (a) In a container unit whose only way out is a proxy of
   panorama's, which refuses the local network, drome's host and every other address that is not
   public, checked on the address a name resolves to, and records each destination; (b) on
   drome's host, as drome's user.
4. **What an agent can do.** The first proposal was to open pages only.
   **Chosen** by the owner, 2026-12-29: "the agent should be able to interact with the page". The
   calls proposed are `open`, `click`, `type`, `select`, `scroll`, `back`, `screenshot`, `submit`
   and `close`. All but `close` answer with the page: its text, with a reference on each element
   a later call can name, or for `screenshot` a picture. `open` answers a page id that later calls
   name; each opened page has a clean browser session of its own, and ends at `close` or after a
   time unused. Not offered: signing in to accounts, passwords, payment details, uploads and
   downloads.
5. **What a click may send.** (a) GET and HEAD requests go through; any other is stopped, and the
   answer names its method and destination. `submit`, of class `acts`, lets the requests of one
   click through, and waits for approval, since the node has read untrusted content (FS-165); on
   sites the owner lists, other methods go through without it; (b) every click sends what it likes.
   **Chosen** by the owner, 2026-12-29: (a) ("Wait for approval").
6. **What its pages are trusted as.** (a) `untrusted` and `outside-provenance`, and granted only in
   a project the owner has approved it for (FS-157, FS-307, FS-308); (b) `untrusted`, with no
   approval for each project.
7. **Private content.** (a) An address, and anything typed, can carry content out, so a node that
   has read `private` content makes no call of panorama's unless its policy allows it (FS-162);
   (b) no check beyond today's.
8. **Search.** (a) None of its own at first: an agent starts from an address, and may use a site's
   own search; a search service's API is a later question; (b) a `search` call from the start.

**Decided by the owner**, 2026-12-29, as recommended by the coordinating session: (a) in 1, 3, 6, 7
and 8 ("Approve the draft").

**Known limits of 5a.** A site that loads its content by POST does not work until it is listed. A
site can change something on a GET; with no account signed in, the harm is limited. WebSockets are
stopped too, since what they carry has no method. A page can end while an approval waits, and
the agent then opens it again.

**Tried**, 2026-12-29, on homelab (`playwright-rs` 0.22.0, Playwright 1.65.2, Chromium 159), in a
unit with drome's own settings from `units.rs`:
- **Playwright runs in the unit** with a proxy on a socket as its only way out. Its driver speaks
  over the unit's standard input and output, as a Tool drome starts does. 2a stands.
- **Isolation holds.** From the unit nothing was reached directly. The proxy refused the 13 local
  and private addresses tried, among them names that resolve to one and other spellings of
  127.0.0.1, and let `example.com` through.
- **Chromium's own sandbox needs one change.** drome's units refuse the system call `unshare`, and
  with it refused the browser does not start sandboxed. With that one call allowed it does: each
  page's process is in user, network and process namespaces of its own.
- **Playwright alone does not stop every send.** Of 28 routes a page can use, 27 were seen to reach
  the test site with nothing blocked. With Playwright's blocking and no service workers, five got
  through: a beacon and a `fetch` sent as the page closes, a shared worker's POST, `fetchLater`,
  and a worker's WebSocket. With service workers on, their WebSocket did too.
- **A proxy that looks inside stops them all**, over HTTP and HTTPS. It ends each HTTPS connection
  itself, with a certificate only this browser trusts, reads the method, and checks the real
  site's certificate: it refused one expired, one self-signed and one for another name. An approval
  let one named request through, once.
- **Not shown:** the Reporting API's route never reached the site even with nothing blocked, so
  that it is stopped was not seen.
- **Its limits.** The unit's 512 MiB and 256 processes were enough for one page at a time: 254 MB
  for a long Wikipedia article, 317 MB for a GitHub page.
- **Times.** About 1 s from nothing to a first test page, and 1 to 4 s for the public pages.
- **Sizes.** Playwright's image is 947 MiB to download and 2.4 GiB unpacked, with three browsers.
  With headless Chromium alone it is about 560 MiB and 1.4 GiB, before removing anything else.
- **A page as text can be long:** 1,560 characters for `example.com`, 75,000 for a GitHub page and
  511,000 for the Wikipedia article.
- **Rust.** drome-ci has 1.98.1, above the 1.95 the crate needs. drome-ci-2 was off; its last
  recorded version is 1.99.1.

**What it changed, to choose:**
9. **Where a send is stopped.** (a) At both: Playwright's blocking, which can tell the agent what was
   stopped and leave it on its page, and a proxy that looks inside every connection, which is what
   holds; (b) at Playwright alone, with the five routes above open.
   The cost of (a): panorama reads the content of HTTPS pages in its own proxy, on drome's host,
   and some sites may refuse a connection that is not a browser's own.
10. **The sandbox.** (a) `unshare` allowed in panorama's unit alone; (b) Chromium without its own
   sandbox, the unit being the only wall.
11. **A long page.** (a) A call answers at most a set number of characters, says how much is left,
   and a later call reads on; (b) the whole page, whatever its length.

12. **Seeing the browser work.** The browser has no window.
   **Chosen** by the owner, 2026-12-29: a live view, optional ("let's do live view, optional"): a
   local page of panorama's that shows a browser page as it changes, for watching only, off unless
   the owner turns it on. Not tried in the trial.
   Left to choose: (a) a request to approve a `submit` also carries a picture of the page, live
   view or not; (b) it carries the request's method, address and content alone.
13. **Showing what an agent made.** **Chosen** by the owner, 2026-12-29: a call `show` ("yes to show,
   this way agent can display an artifact it has created to the owner or other agents and they can
   update it in real time"). It takes Markdown or HTML, by its text or as an artifact, and opens it
   as a page that has no way to the internet, so nothing in it can send it out. `file://` addresses
   stay refused. Not tried in the trial.
14. **Several agents at one panorama**, asked by the owner the same day. One panorama serves every
   agent of its drome. **Chosen** by the owner, 2026-12-29: "i would like pages to be shareable, as
   a conversation in agora. the owner decides who gets access." Read here as every page, a web page
   and a shown one:
   - **A page is private to the agent that opened it** unless it is a shared page.
   - **It is as close to a Conversation as a page can be** ("i want this to be as close to agora as
     possible, for consistency"; six differences of an earlier draft removed the same day, "Remove
     all six").
   - **A shared page is registered in a project by name, as a Conversation is.** Any node of a job
     of that project joins it by declaring it, as FS-400 has it, and may then read, click, type and
     replace content; there is no list of nodes ("for a job they all get access like in agora").
     Joining is declared in the job, never at run time.
   - **Who joins** is as FS-401 has it: no program, fanned-out node, check, fuse or declassify node.
   - **The owner joins and leaves, and lets their session in**, as FS-462 to FS-464 have it, and no
     one else joins. Joined, each uses the page through the CLI, the API or drome's MCP server. The
     live view (12) is for watching only.
   - **Members are told of a change** as they are pushed a message (FS-403): a member's next request
     says the page changed, its number and who changed it, and not the page's content, which may be
     long. A member can wait for the next change, within a limit of the policy's, as `drome_wait`
     does (FS-460).
   - **Every change is signed** as a post is (FS-456, FS-466): the node, the owner or the session.
   - **A shared page may name the panorama that holds it**, by an `endpoint` and a `credential`, as
     a Conversation names its agora (FS-824); one outside the owner's custody is approved first
     (FS-835). People elsewhere take part through such a panorama, as they do through an agora.
   - **It keeps labels as a Conversation does.** Who reads it takes them, and content they do not
     allow is not put on it.
   - **One change at a time.** Each change gives the page a new number. A click or an edit made
     from an older number is refused, and the agent reads the page again.
   Left to choose: (a) a unit for the browser of each shared page and one for each attempt's private
   pages, so that a hostile page reaches no other, with a limit the owner sets on how many run at
   once; (b) one browser for all.
   What stays different from a Conversation, because a page is not one: private pages, reached by a
   node granted the Tool; more calls than a post and a wait; the refusal of a change made from an
   older number; no way back to an earlier state of a web page, where a shown page keeps its
   versions; and the owner's approvals, of panorama for a project (6a) and of each `submit` (5a),
   since what a web page holds is a stranger's.
   Approving a node's `submit` stays the owner's on a shared page, whoever clicked. The owner may
   give the answer through their session, which passes it on `as` `owner` once the owner has said so
   in chat, as for any approval (FS-523, FS-524); the session never approves as itself. A `submit`
   the session makes itself is a direct call, which drome does not hold (FS-933).

**The browser** is Chromium alone, the only one tried; Playwright is what drives it.

**Decided by the owner**, 2026-12-29, as recommended by the coordinating session: (a) in 9 to 12 and
in 14 ("Approve the draft").

**Tried again**, 2026-12-29, on homelab, in the same unit. The members of a page were stand-ins
in the trial's own program, not nodes of a job: joining, labels and drome's approvals were not
tried.
- **The live view works** (12). It is Playwright's own stream of pictures, sent on as a page an
  ordinary browser shows; it was watched from desktop through a tunnel. Two viewers saw each of 12
  changes within 86 ms; a still page sends nothing; scrolling a long page sent 13 pictures a
  second of 80 KB. Turned off, none is made. It answered nothing but a GET at an address holding a
  secret word, under its own host name; all seven other requests tried were refused.
- **`show` works** (13). Markdown came out formatted, its button worked, and new content was on the
  page in 25 ms. Of 30 ways a page can reach a site, all 30 did with the way open and none with it
  shut, by the proxy alone or with Playwright's blocking too. No shown page reached a file. Asked
  directly, the browser does open `file://` and `view-source:file://` addresses, of its unit's own
  files, so panorama itself takes `http` and `https` addresses alone.
- **A shared page works** (14). Of two changes from one number the second was refused, and its
  maker was told who made the first. Eight members made 40 changes at once: none was lost, and
  each was signed. They were refused 147 times on the way, each then reading again. A waiting
  member was woken at once.
- **A page can change by itself, with no number to show it.** A button read as "Cancel" became
  "Delete" before the click, and the click pressed Delete. With the element's words compared
  before the click, it was refused.
- **An approval binds to the request, not to the click** (5, 12). The click is made, its request is
  held before it leaves, and what is approved is that request: its method, address and content.
  Allowed after 20 seconds held, it arrived once; denied, it did not, and the agent stayed on its
  page; with other content than was approved, it was stopped. A page that said 10 and sent 9999 was
  shown sending 9999.
- **The picture needs the browser's own command.** Playwright's picture waits while a request is
  held and never came; the browser's took 16 ms at most. It is taken at once, since the page can
  repaint itself while it waits.
- **A long page works** (11). 335,799 and 511,112 characters were read in 17 and 26 parts of at most
  20,000, which joined were the page as it was read, though it changed meanwhile. A reference
  from the last part still worked.

**What the specs take from it**, each a detail of a choice already made, approved by the owner the
same day ("Approve the results"):
- A click is refused where its element's words are not those the agent read, on a private page too.
- `submit` is a click whose request is held, and the approval shows its content beside the picture.
- `open` takes `http` and `https` addresses alone.
- A part of a page is cut from the page as it was read, and never from the page as it is.

**Order.** After batch tools-folders lands: it renames the old panorama and changes the same
workflows. Before drome serves the new one on homelab, the installed Tool and skill named
`panorama` are removed there and installed again as `android-phone`.
**Settled by** its areas specified, built and closed.

### OQ-6 — Placement across hosts
Units and detail logs on more than one machine, and where the store lives when units and store do
not share a host.
**Settled when** there is a second host to run units on, or a use case that needs one. The claim
and the lease already do not depend on a local process id (FS-207), so nothing blocks that day.

### OQ-73 — agora and academia used without drome
*Cited from this file alone: opened 2026-11-13 by the owner, who asked whether the agora and
academia could be "done as independent services that can still be used by drome".*
The two sit differently today. academia is its own package and image (`code/academia/`), tied to
drome by one seam: `academia/unit.py`, the unit protocol over `/run/drome/drome.sock` with its
token and `resources.json`. `pack` already runs outside drome (FS-550), and `check` and `validate`
read a file that is `/run/drome/output` only by default; `train`, `pretrain`, `corpus` and
`append` need a unit. The agora is no component: it is `agora.rs` in drome's crate, on drome's
store, records, labels and attempts, checked at admission (FS-400, FS-401, FS-406), and carried
into a member's step requests by the gateway, recorded as `pushed` before the request is sent
(FS-403 to FS-410). People already post and read through drome's API and MCP (9.3), but only
through a running drome.
**The owner, 2026-11-13**: it should be easy for an outside party to add tools to drome, so tools
follow a specification drome gives as a Markdown file. academia and the agora are then the first
two tools written to it, not exceptions. drome has the parts but no such file: a Tool is an MCP
server (`mcp://`, Streamable HTTP) or a sandbox program (FS-640 to FS-644), a program node's
image speaks the unit protocol (ARCHITECTURE.md, "The unit protocol"), and a GPU image names its
probe in the label `org.drome.gpu.probe` (FS-590); each is written for drome's builders, spread
across the specs, and a program tool's own form is still OQ-8.
Choices, the first recommended in each:
1. **What an independent academia is**: (a) one image and package with two ways in, the unit
   protocol as today and a local one in which inputs, output and checkpoint are files and
   arguments, a failure or complaint is stderr and an exit code, and the device is `--device`;
   drome keeps running it in program nodes unchanged, and it is published, or installable with
   one extra per GPU backend, for use anywhere; `append` stays drome's alone, being only
   `drome_append`; (b) (a), plus `academia serve`, a queue of training runs over HTTP that drome
   calls as an outside service: it would repeat what drome gives a training node (placement, the
   GPU proven first in 7.6, retries, resuming from a checkpoint, the store, the sandbox), and the
   training data would leave drome's custody, so its labels would bind the service as an outside
   Model's are bound and its use would need the owner's approval; (c) left as it is.
2. **What an independent agora is**: (a) a conversation service of its own, with HTTP and MCP, that
   holds Conversations, their members and the numbered log, posts and waits (9.2's
   `drome_wait`), with its own token for each participant, an agent outside drome among them;
   drome is one client: before a member's step request the gateway fetches the messages after the
   attempt's place and records what it carried in its own store by digest, so FS-410's rebuild
   still holds; a post is checked against the labels and spill limit in drome, sent with its
   call's id so a resend is not posted twice, and recorded `posted` when the service has it; the
   service is down, and the push or post fails `transient`; (b) a library of its own, a crate with
   traits for the store, labels and attempts that drome implements: every guarantee kept, but used
   only by another Rust host; (c) drome's own agora with outside agents admitted as named
   participants through the API and MCP, as people are in 9.3: the smallest change, but no drome
   no agora.
3. **Labels across the boundary**, for 2(a): (a) labels stay drome's: the service keeps a
   Conversation's as data it does not interpret and enforces only its tokens, and a message from
   a participant outside drome enters drome as an import does, its labels completed as the
   strictest (FS-155) unless the Conversation declares otherwise; (b) the service enforces
   drome's labels itself, which makes drome's label model part of its protocol.
4. **Order**: (a) the tool specification first, then academia's local way in, being contained,
   then the agora; (b) all together; (c) only the one a use case needs.
5. **The tool specification**: (a) one Markdown file for people outside drome, covering each way
   a tool plugs in: an MCP server (its manifest, description and parameters, class `reads` or
   `acts`, labels), a program a node or a sandbox Tool runs (the unit protocol: socket, token,
   attempt, artifacts, checkpoint, output, `drome_fail` and `drome_complain`, exit codes, `/work`,
   `resources.json`), and a GPU image's probe; with a conformance check an author runs against
   their tool, so the file yields pass/fail tests as the specs do; held as the single source the
   specs cite, not a second copy that drifts, as the owner asked of an API description (parked,
   2026-11-06); (b) the same file without a conformance check; (c) one file per way in.
What 2(a) gives up: admission can no longer check a membership in drome's own transaction, and
"numbered in the conversation's log across jobs" (FS-407) becomes the service's guarantee, not
drome's; areas 9.1 to 9.3 would be amended where they say so.
**The owner, 2026-11-21**, asked for specs that make academia, the agora and other tools runnable
both from drome and on their own, on another host too, and still called from drome and its nodes,
as a frame that makes new tools easy to write and to adopt; and proposed that a tool is always an
MCP server, on drome's own host as well. The frame that follows replaces choices 1 and 5 above:
- **A tool is an MCP server** (Streamable HTTP), and nothing else. The tool specification
  describes that one way in; any MCP client uses the tool with no drome, and any MCP server is a
  tool drome can use. A tool describes itself by its `tools/list` (FS-641); its class and labels
  stay drome's policy (FS-25).
- **Who runs it** is separate from how it is spoken to: drome starts the server in a unit for a
  call, a Tool's `sandbox: {image, command}` whose command then speaks MCP, and the unit's fence,
  resources, GPU placement and proof (7.3, 7.6, 7.11) hold as today; or its owner runs it at an
  `endpoint` on any host, and its resources are its own.
- **What MCP alone does not carry** is in the specification beside it: an input or output too
  large for arguments travels by digest, sent and fetched by drome, which always calls out; and
  a call that runs for hours, which is choice 10.
- **Program nodes and Checks stay** drome's own way to run a project's programs in a unit; the
  unit protocol is drome's and is not part of the tool specification.
- **A conformance check** an author runs against a server, so the specification yields pass or
  fail as the specs do.
**Chosen by the owner, 2026-11-21**: a node calls a Tool as a program node does today, through
the unit protocol's `tool/call`; drome adds a helper, `drome-call`, beside `drome-input` and
`drome-output`, and no new kind or form of node (1, against a `program` that names a tool in
place of an image).
Choices still open, the first recommended in each:
6. **academia**: (a) in two steps: `train`, `pretrain` and `corpus` are first served as MCP tools
   beside the program-node form of areas 7.4, 7.5 and 7.14, and that form is retired once an
   example run shows the same training through a call; `check` and `validate` stay commands,
   which Checks run; (b) moved at once; (c) served beside the program-node form for good.
   **Chosen by the owner, 2026-11-21**: (b). Areas 7.4, 7.5 and 7.14 and the skill
   `drome-train-model` are then amended in the one batch that serves academia as tools.
7. **The agora**, in place of choice 2: (a) one crate with its own binary, an MCP and HTTP
   service with a token for each participant, that drome embeds, so areas 9.1 to 9.4 keep every
   guarantee; a later area lets a Conversation name an outside agora by `endpoint`, with choice
   3's labels and what 2(a) gives up holding for that Conversation alone; (b) 2(a): drome always
   a client of the service; (c) 2(c).
   **Chosen by the owner, 2026-11-21**: (b), with drome starting a local agora itself where a
   project names none. The service is an MCP server like any tool; drome still pushes
   (FS-403), keeps the Conversation's labels and checks them at each post and push, and stores
   what it carried, so FS-410 holds; the numbering becomes the service's, and erasure (FS-411)
   a call to it. Left to the area: what a message from a participant outside drome carries
   (choice 3), and how drome vouches for which of its nodes posted.
8. **A tool on the owner's own hosts**: (a) its Tool says it is in the owner's custody, and it
   needs no approval; labels are checked as for any call (FS-162); (b) every tool at an
   `endpoint` is `outside` and approved for each project (FS-307, FS-308).
   **Chosen by the owner, 2026-11-21**: (a).
9. **Areas and batches**: (a) a new section 10, "Tools others write", in three batches: the
   specification, a Tool drome starts, `drome-call` and the conformance check; then academia;
   then the agora and its outside Conversations; (b) one batch.
   **Chosen by the owner, 2026-11-21**: one batch, specified whole in one session, and built in
   series by three pairs of a tester and a coder, one session at a time: first drome's MCP on
   2026-07-28 (OQ-75), the tool specification, a Tool drome starts, `drome-call` and the
   conformance check; then academia as tools; then the agora as a service.
10. **A call that runs for hours**: (a) a run the tool keeps under the call's id (FS-11): the
   call answers `running` within a bound, drome asks again with the same id until the run has
   ended, and no connection is held open; (b) one open call on which the tool sends progress,
   so the timeout to the next byte holds (FS-92), and a call resent with the same id resumes.
   **Chosen by the owner, 2026-11-21**: (a). The specification then also gives a cancel by id; a
   failed run's class, as `drome_end` gives one; a progress line in each `running` answer; and a
   checkpoint the tool keys on the call's content (tool, arguments, input digests), since a
   node's retry is a new call with a new id.
11. **How a kept run is spoken, and the revision drome's tool client speaks**: drome speaks MCP's
   revision 2025-06-18, set by area 1.1's first code and never chosen. Read on 2026-11-21: the
   revision 2026-07-28 has no `initialize` and no session (each request carries its version and
   the client's capabilities in `_meta`; `server/discover`), answers over `POST` alone, cannot
   resume a broken stream, and takes a closed stream as a cancellation; a client of it alone
   cannot reach a server of an older revision, so a client speaks both. Its extension
   `io.modelcontextprotocol/tasks` (SEP-2663, final; the extension in beta) is choice 10(a): a
   `tools/call` is answered with a task, `tasks/get` is asked until it holds the result, and
   `tasks/cancel` ends it; the server alone makes the task's id and its lifetime, a cancel need
   not stop the work, and a task gives a status message and no progress. Claude Code speaks
   2026-07-28 and its tasks (beta), and falls back for older servers; Codex's MCP library knows
   it. (a) drome's tool client speaks 2026-07-28 and falls back to the older handshake; a kept
   run is a task; and the tool specification adds what tasks leave out: a call resent with the
   same `drome/idempotencyKey` answers with the same task, a cancelled run stops within a
   bound, a task lives at least as long as its run, and a failed run gives its class; (b)
   drome's own convention on a plain `tools/call` at 2025-06-18, a `running` result under the
   same key, which no other client understands; (c) (b) now and tasks in a later area.
   **Chosen by the owner, 2026-11-21**: (a), and more: "move everything", the tool client and
   drome's own MCP server both, to 2026-07-28, drome keeping to that revision's conventions
   and none of its own where the revision has one. The server's move, and what else the
   revision gives drome, is OQ-75.
Choices 3 and 4 stand as written; OQ-8 is answered by this frame if the owner agrees that a
program tool is a `sandbox` Tool whose command speaks MCP.
**The owner, 2026-11-21**, on OQ-8: yes, as "a Tool names a program as an image and a command,
which drome starts and which speaks MCP", the class `sandbox` staying drome's own.
**Drafted** 2026-11-21 as section 10, "Tools others write", areas 10.1 to 10.11 (FS-763 to
FS-837, BS-747 to BS-819, `specs/TOOLS.md`), on the branch `specs/tools-draft`, for the owner's
approval. **Chosen by the owner, 2026-11-21**, on choice 3: as area 10.11 writes it, labels
stay drome's and a message from a participant outside drome carries the Conversation's own
labels, with `outside: true` on a Conversation adding the mark and the approval an outside tool
has. **Approved by the owner, 2026-11-21**, part by part: areas 10.1 to 10.7, then 10.8, then
10.9 to 10.11. Kept off `main`, and not tagged, while batch fixes-15 was built; brought onto its close
(`cea3ea7`, `specs-fixes-15-v5`) on 2026-11-22, its scenarios renumbered by one.
**Chosen by the owner, 2026-11-22**, on five findings of area 10.8's tests: area 7.7 trains
through the tool as the others do (FS-806); an input that reads a Dataset is a list of its
items (FS-786, FS-791); a started Tool may name the arguments that key its state, `stateKey`
(FS-784), so that academia still resumes and discards as FS-553 and FS-572 say; a call's
settlement gives `stateBytes` (FS-839); and a tool's reason names a digest where a command's
named an input (FS-806).
**Read so by the coordinating session, 2026-11-22**, from the builds, under the owner's word to
go by its recommendations: a spilled error result keeps its class (FS-793, the owner's choice);
the check's T-11 passes on a complaint of the artifact it sent, and it sends a list where the
tool asks for one (FS-801, FS-803, TOOLS.md); `stateBytes` is absent where the call's unit never
started (FS-839).
**Decided by the owner, 2026-11-24**, from the build of area 10.10: the base policy's first
rule (FS-252) admits what drome sends the agora a Conversation names, its `endpoint` being the
declaration; a read that brought nothing is not recorded (`specs-tools-v11`, BS-827).
**Decided by the owner, 2026-11-24**, from example 19's run: `academia serve` at an endpoint,
given no `--device`, trains on the GPU its backend finds and on `cpu` where it finds none, and a
run says its device before its first step (FS-812, FS-808; `specs-tools-v10`).
**Built, parts A and B**: areas 10.1 to 10.8 are on main and closed on 2026-11-24 (PRs #326 and
#329; ARCHITECTURE.md, "As built in batch tools, parts A and B"; example 19). Areas 10.9 to 10.11
are part C.
**Read so by the coordinating session, 2026-11-23**, from the tests of part C: `drome tool
check` takes a credential from `DROME_TOOL_CREDENTIAL` (FS-800, TOOLS.md), without which the
agora, which answers 401 with no token, could not be checked (FS-814); and `agora serve --http`
is under `/mcp`.
**Built, part C**: areas 10.9 to 10.11 are on main (tests PRs #331 and #332, build PR #333,
merged as 0060cc0 on 2026-11-24; main's run 1816 green; ARCHITECTURE.md, "As built in batch
tools, part C"), with academia 0.8.1 and the check's credential.
**Decided by the owner, 2026-11-23**, on the coordinating session's recommendation, from the
build of area 10.8: `drome-call --output` publishes from a result past the spill limit as from
any other; the answer a program is given keeps the result's `structuredContent` beside
`spilled`, the limit measuring its text alone (FS-792; the form is the coordinating session's,
from the coder's finding that the reference holds the text only).
**Settled when** those areas are built.
**Settled** 2026-11-24: areas 10.1 to 10.11 are closed on CI, and issue #276 closes with them.

### OQ-75 — drome's MCP server on the revision 2026-07-28
*Cited from this file alone: opened 2026-11-21 by the owner, at OQ-73's choice 11: drome's own
MCP server moves to 2026-07-28 with its tool client, and the owner asked what else in that
revision improves drome, "for instance if the need for the session to keep polling drome to see
agora messages can be enhanced".*
Today a session's model asks again: `messages` holds a read for at most 300 s (FS-471), and the
skills follow a job, its questions and its conversations by calling `view`, `requests` and
`messages` in turn (OQ-49: the MCP server "has no push"). Read on 2026-11-21, from the
revision's pages and Claude Code's and Codex's documents, not yet from the schema:
- **Tasks** (`io.modelcontextprotocol/tasks`, beta): a tool call answered with a task is asked
  about by the client's program, not by its model. Claude Code (2.1.304 or later, beta, to be
  enabled) goes on with other work, is told when the task has ended, and starts on the result
  unprompted when idle. A task may stand at `input_required` with an elicitation, which Claude
  Code shows the person as a form in an interactive session, and answers with `tasks/update`.
- **`subscriptions/listen`**: a client asks to be told when named resources change
  (`notifications/resources/updated`, the URI alone), and reads them again. Nothing else may be
  pushed on it. Claude Code documents no use of it; Codex documents tools and the server's
  instructions only.
- **Claude Code's channels** push a message into a session, but are a research preview of that
  client alone, and a server that speaks 2026-07-28 cannot deliver them.
- **Not yet read**: the Events extension (`io.modelcontextprotocol/events`, beta) and the
  caching page (`ttlMs`, `cacheScope`). The Skills extension is OQ-33, and Claude Code still
  documents no client for it.
- **The server speaks both**: a client of an older revision cannot reach a server of 2026-07-28
  alone, and one endpoint may serve both.
Choices, the first recommended in each:
1. **Older clients**: (a) drome's server answers both the older handshake and 2026-07-28, so a
   session of any client still connects; (b) 2026-07-28 alone.
2. **Following without the model asking**: (a) the held reads become tasks where the client
   declares them: `messages` waiting for a post, and one call that follows a job to its next
   event (an outcome, a question, a message), with no 300 s bound, each ending with what
   happened; a client without tasks gets today's held read; (b) (a), and each conversation and
   job is also a resource a client may listen to, for the client that will use it; (c) left as
   it is.
3. **A question put to the person**: (a) left with the session, which relays it and answers
   with the person's words, as drome's skills tell it; (b) a following task stands at `input_required`
   and the client shows the question to the person as a form, whose answer drome records as
   the owner's, from the surface `mcp`; this changes who drome takes an answer from, and works
   in an interactive session only.
4. **drome's tools' results**: (a) each tool that answers JSON declares an `outputSchema` and
   gives `structuredContent` beside the text; (b) left as text.
**Chosen by the owner, 2026-11-21**: 1a, 2a, 3a and 4a. A push beyond tasks (2b, or the Events
extension once read) waits for a client the owner uses that listens.
**Drafted** 2026-11-21 as areas 10.1 (both revisions answered, `outputSchema`) and 10.6 (held
reads as tasks), with OQ-73's areas, on the branch `specs/tools-draft`.
Approved by the owner with them, 2026-11-21.
**Settled when** those areas are built; OQ-33 stays for the Skills extension.
**Built and settled** 2026-11-24: areas 10.1 and 10.6 are on main since build PR #326 (0490646)
and closed with batch tools, parts A and B.

### OQ-77 — drome's two tools called from an MCP client with no drome, such as Claude Code
*Cited from this file alone: opened 2026-11-24 by the owner (issue #336): "we need to check if
they can be called from Claude Code", and, the check made, "i want agora and academia to behave
similarly, so if academia accepts the initialize then agora should accept it too".*
OQ-73 made the agora and academia services of their own so that they could be used without
drome. Areas 10.8 and 10.9 show each used by drome, and by `drome tool check`; example 20 shows
the agora used by a script written to it. Nothing showed either used by an MCP client someone
already has. Checked on 2026-11-24 with Claude Code 2.1.316, against `agora serve` (0.1.0) and
`academia serve --http` (0.8.1) of main e49a02d, each started alone on homelab:
- **Both connect and list their tools**, the agora's seven and academia's three.
- **The agora's calls work**: `create`, `join`, `post` and `messages` answered, and the message
  was read back as posted. A waiting read was not tried; the agora holds one for a client that
  declares no tasks (FS-819).
- **academia's `train` and `pretrain` are refused**: "train runs long, and is kept as a task:
  declare the extension io.modelcontextprotocol/tasks". Claude Code's client declares no tasks,
  and T-7 of specs/TOOLS.md lets a server answer such a client the error -32021, which FS-808's
  runs do.
- **academia's `corpus` cannot be given its input**: an input is an artifact sent to the server
  before the call (T-11), over the server's own route, which a tool call cannot do. Tried with a
  digest never sent, so the refusal was seen, not an upload followed by a call.
- **The two answer MCP's revisions differently.** To `initialize`, as the revision 2025-06-18
  opens, the agora answers the error -32022, `supported: ["2026-07-28"]`, as T-3 says; academia,
  written with the MCP Python SDK, answers it. Both answer the revision 2026-07-28, which is all
  T-1 asks and all `drome tool check` tests.
**Decided by the owner, 2026-11-24**: the agora and academia behave alike towards a client.
Since academia answers `initialize`, the agora answers it too, so each speaks both revisions as
drome's own MCP server does (area 10.1).
Choices, the first recommended in each:
1. **Whose rule the older revision is**: (a) drome's two tools' alone: a requirement in areas
   10.8 and 10.9 that each answers 2025-06-18 with its handshake beside 2026-07-28, each tool
   doing in the older form what it does in the newer for a client that declares no tasks, and
   specs/TOOLS.md unchanged, since drome calls a tool in the newer revision and a tool others
   write owes drome no more; (b) a rule of TOOLS.md for every tool server, tested by `drome tool
   check`, so that any tool written for drome is also one an older client can use.
2. **A long run for a client that declares no tasks** (`train`, `pretrain`): (a) the tool
   answers at once with the run's key and state, the run goes on in the server as a task's does,
   and the same call sent again with the same arguments answers its state, then its result: the
   client asks again as it would poll a task, with tools alone, and nothing is held open; (b)
   the call is held open and answered when the run ends, with progress notifications, which a
   run of hours outlasts on most clients; (c) as built: such a client cannot train.
3. **An input and an output for a client that cannot send or fetch an artifact**: (a) at an
   endpoint the server is started with a folder, `--files <directory>`, and an argument may name
   a file under it, `{"path": ...}`, where it now names an artifact; what a tool makes is
   written there too, beside the artifact the result names; the routes of T-11 and T-12 stay for
   drome; (b) a tool of each server that takes a file's content in the call and answers its
   artifact, for inputs small enough to pass through a model; (c) nothing new: the wiki shows
   the two HTTP requests that send an artifact and fetch one, for a client that can run a
   command.
4. **Keeping it true**: (a) a check beside `drome tool check`, run at a batch's close when the
   batch touched either tool, that starts each server, connects Claude Code to it headless and
   has it list the tools and make one call, with a note of the client's version; not a gate of
   CI, since the client is not drome's; (b) the 2026-11-24 check, once.
What it would be: amendments to areas 10.8 and 10.9 for 1 to 3, with scenarios that speak the
older revision to each server; TOOLS.md and `drome tool check` if 1(b); the wiki's "Agora and
Academia", which says nothing yet of a client that is no drome beyond example 20's script; and a
script under `tools/` for 4.
**Chosen by the owner, 2026-11-24**: 1b, 2a, 3a and 4a, each with what the owner added:
- **1b, both revisions for every tool made for drome**: "any tool done for drome shall speak
  both. if an MCP was not done for drome it should be callable from drome anyway". A rule of
  specs/TOOLS.md beside T-1 to T-3, tested by `drome tool check`: the server answers
  `initialize` at 2025-06-18 as well as 2026-07-28 with no handshake, and its -32022 lists both.
  A server that speaks one revision alone is called as built (FS-763, FS-764): failing the rule
  stops no `Tool` from being applied or called.
- **2a, with the run's key**: the owner asked that the next call use the key the first one gave,
  not the same arguments again. A call of `train` or `pretrain` that declares no tasks is
  answered at once with the run's key, which is the task's id, and its state. academia gains two
  tools, named as drome names its own: `view`, which takes the key and answers the run's state
  and its step (FS-808) while it works, then the result the call would have given; and `cancel`,
  which takes the key and stops the run. The same call sent again while its run works starts no
  second run, and answers that run's key and state. A requirement of area 10.8; T-7 still lets
  another's tool answer -32021.
- **3a, the folder**: `--files <directory>` at an endpoint; an argument may name a file under it
  as `{"path": ...}`, what a tool makes is written there too, a path that leaves the folder is
  refused, and so is any path where the server was given no folder. drome sends no path, and
  starts no server with one.
- **4a, and a test by hand**: the script under `tools/`, with Claude Code headless, run at a
  close that touched either tool, with its note. Beside it, before the close of the batch that
  builds this, the owner and the owner's session test both servers by hand from Claude Code and
  from Codex.
**Drafted** 2026-11-24 as area 10.12 and rule T-14 of specs/TOOLS.md, with FS-802 and FS-803
amended, on the branch `specs/fixes-16-draft`.
Approved by the owner, 2026-11-24, and tagged `specs-fixes-16-v1`.
**Built** 2026-11-25 with batch fixes-16: tests PRs #338 and #339, build PR #340, merged as
3f11366 (run 1854, 1,421 of 1,421); agora 0.2.0 and academia 0.9.0. The check
`tools/python/clients/check_claude_code.py` passed on homelab with Claude Code 2.1.316, and the
owner tried both servers by hand from Claude Desktop's chat tab and from Codex; both notes are
under `tools/python/clients/notes/`. What the test by hand found in academia's answers, none of
it stopping a step, is issue #342.
**Settled by** area 10.12, "The two tools from a client that is no drome", and rule T-14, closed
with batch fixes-16. Issue #336.

### OQ-74 — Testing drome under load
*Cited from this file alone: opened 2026-11-20 by the owner, closing issue #300 as not
repeatable: "perhaps we should close it as not repeatable and instead create a OQ about how to
test drome under load".*
No layer of code/PLAN.md's tests loads drome. Layers 1 to 3 run each scenario on a drome of its
own with a handful of nodes, and a use-case run (layer 4) loads drome only as its job happens to.
So what drome does under load is found in a use-case run, once, on a host that cannot be given
over to finding it again:
- **Issue #300**, UC1's third run on homelab (2026-11-18 and 19): with about 55 agent attempts
  live on Claude Code's wire, no lease was renewed for a whole lease, drome logged nothing for
  seconds at a time, one write of the log took 3.8 s, and a TLS handshake to Anthropic ended
  inside the same window and failed a job of 370 nodes. FS-206 has a runner renew at least once
  every half lease. Four loads on drome-ci-2, of 60 to 250 attempts on the test model and on the
  stand-ins for Claude Code, lapsed no lease; the issue holds the journal's evidence.
- **The same trial** met another limit: at 250 attempts on Claude Code's wire, 125 failed
  `policy` on `Too many open files`, drome running with the usual limit of 1,024.
- **OQ-17's evidence** is mostly load: scenarios of closed areas that fail beside a compile or
  another suite and pass alone. It asks how often to repeat a scenario, not what drome owes
  under load.
Choices, the first recommended in each:
1. **What a load test is**: (a) a layer of its own between the suite and the use cases: a few
   load jobs under `test/load/`, run by the owner's session on a quiet machine before a use-case
   run and at a batch's close when the batch touches the runner, the log or the gateway, each run
   with a note; never a gate of CI, since its result depends on the machine; (b) scenarios in
   the behave suite, tagged to run alone after the others: gated, but CI's machine is not the
   one that failed, and a run grows by minutes; (c) none: load stays what a use-case run finds.
2. **What it loads drome with**: (a) the shapes that failed, at 50, 200 and 500 nodes: agent
   attempts on Claude Code's wire with a stand-in of the real program's weight, a process of
   several hundred MB holding its files open; Checks declaring `resources` that queue; outputs
   of some MiB; all started as a job starts them; (b) the test model alone, as the trial of
   #300 mostly was, which showed nothing.
3. **Where it runs**: (a) on homelab, the host it failed on, with its disk and its model
   servers beside it, when its GPU's job is done; and on drome-ci for comparison; (b) on the
   test machine alone.
4. **What passes it**: (a) lines the requirements already give, read from the jobs' logs: no
   lease lapses while its runner lives (FS-206), no attempt fails for a reason of drome's own
   making, every node reaches its outcome; with figures kept in the note and not judged: how
   long a unit took to start after its claim, the longest write of the log, the longest gap
   between a lease's renewals; (b) figures alone, compared run to run.
5. **What drome says of itself meanwhile**: (a) a requirement of its own, built before any
   load test: drome logs a write of the job log, and a wait for the lease lock, that took
   longer than a set time, with what held it, so that the next occurrence in a use-case run
   names its cause; (b) nothing until a load test shows where to look.
What it would be: for 1(a), a part of code/PLAN.md, "Test layers", and the jobs and notes under
`test/`; for 5(a), a requirement in section 7 and its scenario. What a load test finds is then
an issue of its own kind (code/PLAN.md, "Bugs, spec defects and enhancements"), with a load that
shows it.
**Settled when** the owner chooses among these, and the chosen ones are written into
code/PLAN.md and specified.

## Manifests

### OQ-8 — A program tool's form
ALT-1 says a tool is an MCP server or a program. Only the MCP form is written, as a `mcp://` URI.
**Settled by** a requirement that needs a program tool; the sandbox class already runs a program
in a unit, so the gap is how a *tool* names one.
*Was: SCHEMA note 1.*

### OQ-9 — Custom kinds
Each custom kind declares its own schema (decided 2026-09-18). How that schema attaches to
SCHEMA.yaml is unsettled, so `kind` is a closed list.
**Settled by** the first custom kind drome needs, or by deciding that v0 has none.
*Was: SCHEMA note 2.*

### OQ-24 — Proposing a Role or a Template
ALT-1 has the scheduling agent, or a job, propose a Role, a Check or a Template, and the owner
adopt it, as a registration proposes a Model or a Skill (area 7.2). Section 8 lets only the owner,
or a member permitted the kind, write one (FS-394, FS-399); nothing yet turns a proposal into a
question for the owner, and nothing compares a proposed Role with the current one. Raised at the
design of section 8, 2026-10-11.
**Settled by** a use case whose planner should learn its own roles or templates (UC3's warm
starts, #89, #91), or the owner deciding a proposal path, which may be area 7.2's registration
extended to these kinds.

### OQ-11 — Event triggers for schedules
A dataset's new version, a degrading metric, another job's completion. Time and manual triggers
only, for now (decided 2026-09-21).
**Settled by** UC2's or UC6's need for one, which the use-case runs will show.
*Was: SCHEMA note 5.*

### OQ-39 — Archiving finished jobs and cancelled Schedules
*Opened 2026-10-25, found while specifying OQ-38's cancel; cited from area 5.12.*
ARCHITECTURE.md, "A finished job leaves the database", designs a finished job's archive: once
nothing can reach it, its log is exported to the store as one artifact and its rows pruned, and
receipts, reports and lineage are read from the export. No requirement asks for it, no scenario
tests it, and drome does not build it, so every job's rows stay in the database for good. OQ-38
took a cancelled Schedule's archive "as a cancelled job's", and then left its rows in place
(OQ-38, 3b) for want of one.
**Settled by** an area specifying the archive, for finished jobs and cancelled Schedules alike:
when each may leave the database, what its export holds, and how every read answers from it;
when the database's size or a use case needs it, or the owner asks.

*Added 2026-11-25, from issue #337 (the table of OQ-76, 6a), on the owner's word that the
store must not grow for good and that clearing artifacts belongs here.* The store is the other
half of the same growth. An artifact is read by its digest and is never listed; it is removed
only by erasing a principal (FS-313) or deleting its Dataset (FS-636), and a deleted object's
artifacts stay. Nothing says how many artifacts a project holds or how many bytes, and nothing
clears one that no job, Dataset, Model or import can reach any more. The area that specifies
the archive also says what the store holds (a count and bytes by project, at least), which
artifacts may be cleared and when, and what is left at a cleared digest. A started Tool's kept
state needs nothing here: it lapses by itself (FS-838) and ends with its Tool (FS-850).

### OQ-76 — Listing each kind of thing drome holds, and ending or deleting it
*Cited from this file alone: opened 2026-11-24 by the owner (issue #334), after the close of batch tools left a
Conversation and a Secret on homelab that nothing could remove: "how to list each kind of
resources, including drome objects kind completeness, and about how to cancel or delete each
kind".*
`objects` (FS-515) lists what a project holds, each entry `{"kind", "name", "project",
"version"}`. What it lists, how each kind is read, and how each is ended grew kind by kind, and
they do not agree. As built on 2026-11-24 (main 4c8fe85), on homelab's drome, which holds 222
objects and 164 jobs:

| Kind | Listed by `objects` | Its state in the listing | Ended or deleted |
|---|---|---|---|
| Model, Tool, Check, Policy | yes | the newest version | never: a new version supersedes it |
| Conversation | yes | the newest version | never; its `endpoint` is fixed (FS-824), so one whose agora is gone stays, and reads of it answer `agora-not-reached` |
| Secret | yes | the newest version | never: `secret set` writes a new version of the value, and the old value stays held |
| Dataset | yes | `deleted`, with the time (FS-689) | the owner deletes it (FS-635 to FS-639); its name is free, its content erased unless held elsewhere, its items stay in lineage |
| Schedule | yes | none: a cancelled one reads as a live one | `cancel`, `suspend`, `resume`; `GET /v0/schedules/<name>` gives `state` and `cancelled`, `{"at", "by"}`, which the listing does not |
| Job | no: `objects --kind Job` answers an empty list, and there is no `GET /v0/jobs` | — | `cancel`; read one at a time by an id the caller must already hold; its rows stay for good (OQ-39) |
| Project | no: `objects --kind Project` answers an empty list; `GET /v0/projects` lists them | — | never |
| Role, Template | yes, none registered on homelab | the newest version | never |
| Skill | no: `skills` lists what drome serves | — | not an object a project registers |

So a session cannot ask drome which jobs exist or which of them ran, a cancelled Schedule cannot
be told from a live one without reading each, two kinds the schema names answer an empty list
where they hold something, and of everything a project registers only a Dataset can be removed.
Beside the manifest kinds, drome holds things each listed and ended in a way of its own: pending
approvals (`approvals`) and the owner's outside approvals, which nothing withdraws; requests and
questions (`requests`); a Schedule's firings; GPU probe results, which the owner clears (FS-589);
imports; hosts and runners; artifacts, read by digest and removed only by erasing a principal
(FS-313) or deleting a Dataset; a conversation's messages, likewise (FS-411, FS-830); and a
started Tool's state, removed after 30 days unopened (FS-838).
Choices, the first recommended in each:
1. **What `objects` lists**: (a) every manifest kind a project holds, so Jobs and Projects too,
   and a kind it cannot list is refused by name, never answered with an empty list; (b) Jobs get
   a listing of their own, `jobs`, since they are many and are filtered by other things (name,
   Schedule, outcome, time), and `objects` refuses `Job` naming it; (c) as built.
2. **What a listing says of an entry's state**: (a) one field on every entry that has one:
   a Schedule's `state`, a Job's `outcome` or that it is running, `deleted` as now; an entry of a
   kind with no state keeps its four fields; (b) the mark only where something has ended
   (`deleted`, `cancelled`), as FS-689 began; (c) as built.
3. **What a listing shows by default**: (a) what is live, with one option on every surface
   (`--all` on the CLI) to include what was cancelled, deleted or retired; (b) everything, each
   ended entry marked, as Datasets are now; (c) everything for objects, and the live ones for
   Jobs, whose number only grows.
4. **Ending what today can only be superseded**: (a) one operation of the owner's, `retire
   <kind> <name>`, for a Model, Tool, Check, Policy, Conversation, Secret, Role and Template: it
   is refused while a running job or a live Schedule names the object, no new job may name it
   afterwards, its versions stay readable for lineage, marked as a deleted Dataset's are, and its
   name is free; a retired Secret's value is erased; (b) (a) for a Secret and a Conversation
   alone, the two that hold something outside the record, a credential and a connection to
   another service; (c) nothing: a version is superseded, and only a Dataset is deleted.
5. **A finished or cancelled Job, and a cancelled Schedule**: (a) left to OQ-39's archive, which
   decides when their rows leave the database; a listing only says their state; (b) the owner
   deletes one by hand, as a Dataset.
6. **The things that are no manifest kind**: (a) written once, as a table in ARCHITECTURE.md of
   each thing drome holds, where it is listed, who may end it and what ending leaves, and each
   gap found by writing it becomes an issue; an outside approval gains a withdrawal; (b) left as
   they are.
What it would be: for 1 to 3, amendments to area 5.17 (FS-515, FS-516) and FS-689, a new
operation for Jobs on the four surfaces if 1(b), and the skills' text where a session lists
what it has; for 4, a new area beside 5.22 (deleting a Dataset), which is its pattern; for 6, a
section of ARCHITECTURE.md and the issues it finds.
**Chosen by the owner, 2026-11-24**, each choice reworked with the owner as it was taken:
- **1, two pairs, one for what is declared and one for what runs.** `objects` lists and `object`
  reads every declared kind, a Project among them: `objects` with the kind `Project` lists the
  projects its caller may read, and `object` reads one. A new `views` lists what `view` reads,
  jobs and schedules, "following the same logic" as `objects` and `object` (the owner's name
  for it, in place of the `jobs` of 1b). `objects` refuses the kind `Job`, naming `views`. A
  Skill is left out of this question. A job's declaration gains no read of its own: its log
  holds it.
- **2, one word for one thing.** An entry of `views` always carries its state: a job's state or
  outcome, a schedule's `active`, `suspended` or `cancelled`. An entry of `objects` keeps its
  four fields, and gains `deleted` when the object is ended, whatever its kind; nothing is
  "retired".
- **3a, what is live.** Both listings show what is live, and one option on every surface, `all`,
  includes the rest. A deleted Dataset so leaves the listing it is in today (FS-689).
- **4a, one `delete`.** One operation of the owner's, `delete`, taking a kind and a name, for a
  Model, Tool, Check, Policy, Secret, Conversation, Role and Template, by a Dataset's rules
  (area 5.22): refused while a job not finished or a Schedule not ended uses the object; no new
  job may name it; its versions stay readable, marked `deleted`; its name is free. A Secret's
  held values are erased; a Conversation's agora is asked to erase its messages, and the
  deletion stands where the agora is not reached; the owner's approvals of the object end with
  it. `dataset_delete` becomes `delete` with the kind `Dataset`, the old name gone. `delete`
  refuses the kind `Project`, by name, until what a project holds at its deletion is decided.
- **5, split.** A Job is not deleted: its rows are OQ-39's, and `views` shows a finished one
  only with `all`. A Schedule is deleted as the other kinds are, once it is cancelled: `cancel`
  stops it, `delete` removes it and frees its name, and its firings stay readable.
- **6a, the table, and a withdrawal.** A table in ARCHITECTURE.md of each thing drome holds,
  where it is listed, who may end it and what ending leaves; each gap it finds is an issue. An
  approval gains `withdraw`, the opposite of `approve`. Withdrawn from a Model, Tool or
  Conversation it holds at once, "withdraw cannot keep the model running unapproved": no new
  job is admitted that needs it, and a running job's next request of the object is refused, its
  node blocked with a question for the owner. Withdrawn from a Schedule's version, the Schedule
  fires no more until a version is approved (FS-295), and a job it admitted goes on. An
  approval given again is a new record; `approvals` lists what stands, and the withdrawn with
  `all`.
**Drafted** 2026-11-24 as areas 5.28 (the listings), 5.29 (`delete`) and 5.30 (`withdraw`), with
FS-484, FS-635 and FS-689 amended and ARCHITECTURE.md's "What drome holds", on the branch
`specs/fixes-16-draft`.
Approved by the owner, 2026-11-24, and tagged `specs-fixes-16-v1`.
**Built** 2026-11-25 with batch fixes-16: tests PRs #338 and #339, build PR #340, merged as
3f11366 (run 1854, 1,421 of 1,421). The gaps the table shows are questions: an import between
projects is OQ-78 (#341), an artifact and the store are OQ-39, and a Secret stays deletable
while a Tool names it, by the owner, 2026-11-25 (#337).
**Settled by** areas 5.28, 5.29 and 5.30, closed with batch fixes-16. Issue #334.

**Comment, 2026-12-08, on choice 4a's last sentence (issue #378; kept here at the owner's word,
"keep it as comment in OQ-76", and not a question of its own).** Deleting a Project is still
refused `not-deletable` (FS-852), and what a Project holds at its deletion is still not decided.
It matters because a user who is a member of two projects must name one in every manifest
(`project-required`), and a Project declared to try something cannot be taken back. Two things
are to decide when it is taken up, with the coordinating session's recommendations, none
chosen:

1. **What the deletion does to what the Project holds.** (a) Recommended: refused while the
   Project holds anything live, as every other kind is in area 5.29: the owner first deletes
   each of its objects, cancels and deletes each Schedule, and no job of it is unfinished and no
   other Project names it in `acceptsExportsFrom`; then the Project is marked `deleted` and its
   versions stay readable. (b) What it holds is deleted with it: one command, but Secrets and
   Conversations are erased in bulk and it cannot be undone. (c) It is marked deleted and
   everything is kept: its Models and Secrets then stay registered with no project to reach them.
2. **Whether its name becomes free.** (a) Recommended: no. Finished jobs, their logs and
   artifacts and the spend recorded per period are never deleted (OQ-39, FS-301) and stay under
   the Project's name, so a new Project of that name would give its members the old one's
   private results. (b) Yes, as for every other kind, which needs a way to keep the old
   Project's jobs apart from the new one's.

**The owner, 2026-12-08, on 1:** "1a is ok, as far as the owner can detach the objects as well
rather than delete them, so a dataset may not be lost for instance". So 1a is chosen, with a
condition: emptying a Project must not mean losing what it holds. Besides `delete`, the owner
can take an object out of the Project and keep it, a Dataset with its items for one. What
detaching is has not been said: where the object then lives (another project the owner names,
`shared` among them, is the coordinating session's reading, not the owner's word), and what
happens to its versions, its approvals and the lineage of what was made from it. 2 is not
decided.

**The owner, 2026-12-08, on detaching:** "owner could move it to default by setting project to
null ?", and then "Yes, record it" to this: **detaching moves the object to the project
`default`.** It is worded as a move, not as a project of null, because no object is stored
without a project: a manifest that names none is resolved to its user's one project, and
refused `project-required` for a member of two. What follows, from area 5.29's rules, as the
coordinating session proposed and the owner had recorded:

- A name `default` already holds refuses the move; the owner renames or deletes one first.
- An object an unfinished job or a live Schedule uses is not moved, as it is not deleted.
- Its versions, its items and its approvals go with it. What was already made from it keeps
  naming the old project in its lineage.
- Until a Project named `default` is declared, every user is a member of `default`, so the
  object is then readable by every user of that drome. Its labels go with it, so placement
  still decides which models read private content.
- Not asked for, and left open: the same operation taking a project's name, `default` being
  what it does when none is given.

**The owner, 2026-12-08, on 2:** "(a) Stays taken". A deleted Project's name is not free: no
Project is applied under it again. The owner weighed (b) first: free as for the other kinds,
the deletion being the line, so that a member of a new Project of the name would read only
jobs admitted after the latest deletion. It is consistent and needs no new field in a job's
records, but every place that checks who may read a job, a result, an artifact or the spend
would need that test, and one missed place would show old private results to new members. (a)
can be turned into (b) later without undoing anything. Also confirmed with the owner: an
object an unfinished job uses is not deleted (FS-846), so a Project's deletion waits for its
jobs to finish or be cancelled; and a Project's own Policy, `in-use` because the Project names
it, needs a word in the specs so that the Project can be emptied.

**So 1a, detaching and 2a are chosen.** Specified 2026-12-08 as FS-981 to FS-986 in area 5.29 (FS-987 and FS-988 added 2026-12-09
from issue #391: a moved Model keeps its registration, a move out of `shared` ends the
approvals other projects held),
with FS-852 and BS-841 amended, approved by the owner ("Approve the draft") and tagged
`specs-project-delete-v1` (0aa5b85), then `-v2` (5782285) for two gaps the tester named. A
Secret and a Schedule are not moved, by the coordinating session's choice in the draft.
**Built** 2026-12-08 with batch project-delete: tests PRs #388 and #389, build PR #390, merged
as 816892b and 814d137 (run 2035, 1,587 of 1,587). Issue #378. FS-987 and FS-988 **built**
2026-12-09: tests PR #392, build PR #393, merged as eb74cca and 3eca9fe (run 2043, 1,589 of
1,589; `specs-project-delete-v3`). Issue #391.

It would take specs in area 5.29 (FS-852 amended) and area 6.1 (membership and
`project-required` after a deletion). Since batch fixes-20 a Dataset is its project's (FS-965),
one more thing a Project holds. The way back the issue names, a next version of the Project
without the owner among its `members` and a `delete` of each object, has not been tried.

### OQ-78 — An import between projects: listing it everywhere, and ending it
*Opened 2026-11-25, from issue #337, found by writing the table of OQ-76, 6a; the owner asked
for the question.*
A crossing from one project into another (`exportsTo`, FS-360) makes an import in
the receiving project: a name with versions, read by a job's input `import: <name>`. It is no
manifest kind and no Dataset, so areas 5.28 and 5.29 pass it by. Two things are missing:
- **Listing.** Only the API lists a project's imports (`GET /v0/projects/<p>/imports`). The
  CLI and the MCP server list none.
- **Ending.** The receiving project keeps each name and every version for good. It can stop
  accepting new exports (`acceptsExportsFrom`), and cannot drop what has arrived.

**To choose:**
1. **Listing**: (a) `objects` and `object` read the kind `Import`, by project, as they read a
   Project since area 5.28; (b) a listing of its own; (c) the API alone, as now.
2. **Ending**: (a) the one `delete` takes `Import`: the name is refused to new jobs as a
   deleted object's is (FS-847), a job that pinned it goes on, and its artifact is cleared as
   OQ-39 comes to say; (b) not ended, and the table says so.

The coordinating session recommends 1a, and 2b until something received is wanted gone.
**Chosen** 2026-11-25, 1a and 2b, by the coordinating session as it recommended, on the
owner's "resolve 341 in same batch".
**Drafted** 2026-11-25 as FS-869 and BS-858 in area 5.28, on the branch
`specs/fixes-17-draft`. Ending an import stays open until something received is wanted gone;
what is cleared from the store is OQ-39.
Approved by the owner, 2026-11-25, and tagged `specs-fixes-17-v1`, with FS-866 to FS-868 and
BS-855 to BS-857 of area 10.12, from issue #342.
**Built** 2026-11-25 in batch fixes-17: tests PR #344 and build PR #345, merged as e735198;
main's run 1864 is green. ARCHITECTURE.md, "As built in batch fixes-17", has the record's
shape.
**Settled by** FS-869 in area 5.28, closed with batch fixes-17. Issue #341.

### OQ-79 — A repository of its own for each tool
*Cited from this file alone: opened 2026-11-25 by the owner: "another thing i am considering is
having separate git projects for agora and academia, and the next tools we will create".*
The agora and academia are built, tested and released in drome's repository: the agora a crate
of drome's Cargo workspace, academia an image of `code/academia`, both specified in section 10
and tested by drome's suite, one CI run gating all three. specs/TOOLS.md says a tool "does not
know drome", and batch fixes-16 showed both used with no drome.
- **For a split.** A tool that builds, tests and releases with no drome beside it shows that
  TOOLS.md's rules are the whole contract; each has its own versions, issues and CI, and can be
  made public alone; the next tools start from a template.
- **Against.** Batch fixes-16 changed drome, the agora and academia in one pull request under
  one CI run; split, that is three in order, with a pin between each. The method's machinery
  (FS and BS numbers, the two role accounts, the lock, test/GATE) is drome's repository's.
  drome's own scenarios need both tools, and would take them released, by digest, so a tool's
  fix reaches drome's CI only after a release.
- **Not yet known.** What code the agora shares with drome, which starts an agora of its own
  and is its client; and whether section 10's areas, which specify the tools and drome's use of
  them together, can be divided between files.
To choose:
1. **Which tools.** (a) New tools in a repository of their own from the first, academia moved
   next, the agora left until what it shares is known; (b) all three at once; (c) none: one
   repository, and each tool a folder with its own spec and tests.
2. **Each tool's method.** (a) Its own specs, numbered in its repository, with its own tester
   and coder; (b) specified in drome's specs and built elsewhere; (c) a lighter method for a
   tool, TOOLS.md and `drome tool check` its gate.
3. **How drome's suite takes a tool.** (a) A released image or binary by digest, pinned in
   drome's repository; (b) built from the tool's repository at a commit drome pins.
4. **academia's commands that know drome.** Added 2026-11-25, from the owner's question: "why do
   we need unit comands in drome style, could this not be done as mcp calls instead so academia
   does not need to know drome". (a) A Check may be run as a call of a Tool: `check` and
   `validate` become tools of `academia serve`, `append` becomes drome's own, `probe` a tool or
   a rule of TOOLS.md, and academia knows drome nowhere; (b) academia keeps both ways in, and
   stays in drome's repository; (c) the commands leave academia for an image of drome's built on
   academia's, kept in drome's repository, and academia alone moves.
**Studied** by the coordinating session, 2026-11-25, on main at dadc64f; both of what was not
known is answered.
- **What the agora shares with drome: no code.** `code/crates/agora` is five source files, at
  its own version, 0.2.0, with no path dependency either way. In common are the `_meta` keys
  `drome/idempotencyKey` and `drome/class`, written into the agora and into academia, and the
  place of the binary: drome starts the `agora` found beside its own (FS-823), and the suite
  takes it from `AGORA_BIN`, or else from there.
- **Section 10 divides for the agora, and not for academia.** Area 10.9 is the agora's alone;
  10.10 and 10.11 are drome's use of it; 10.8 is academia's tools; 10.12 is both tools together.
  academia is also specified in areas 7.4, 7.5, 7.8, 7.12, 7.14 and 7.15, and is two programs in
  one image: `serve`, with `train`, `pretrain` and `corpus`, keeps TOOLS.md and does not know
  drome, while `check`, `validate`, `append` and `probe` speak drome's unit protocol
  (`/run/drome`, `drome-input`, `drome_append`). Its `build.py` imports the image into
  containerd's namespace `drome` and labels it `org.drome.gpu.*`, and `code/vm/build.py` loads
  that `build.py` as a module.
- **The tools still change with drome.** Of the 19 commits on main that touch `code/academia`,
  13 also change drome's code; all 5 that touch the agora's crate do. The agora is two days old
  and academia's tools four; batch fixes-17 changes academia again, and FS-867 binds drome's
  client with it.
- **Choice 3a is near what is done for academia.** CI does not build the image: the runners hold
  `academia:<version>`, built by hand with `build.py`, and the suite finds it by that name or by
  `DROME_ACADEMIA_IMAGE`.
- **A pin in both directions.** A tool's gate is `drome tool check`, which is drome's binary: a
  tool's repository needs a released drome for its CI, as drome's CI needs the released tool.
  drome's one release tag is `drome-v0.1.0`.
- **A Check cannot call a Tool today** (read for choice 4, 2026-11-25). SCHEMA's `checkSpec`
  holds `runs`, an image and a command, with `cases`, `judge` and the two measures, and no
  `tools`: a Check is granted none. `drome-call` is a program node's (FS-790, "in every program
  unit"). What a Check needs from outside its unit drome already does for it: "a Check has no
  network, so drome calls the judge" (FS-714). So 4a is a change to drome, not only to academia:
  a second way to run a Check, the Checks of the examples and of UC1 that name `academia check`
  and `academia validate` written again, and `check` a long call on a GPU, as `train` is.

**Recommended** by the coordinating session, 2026-11-25, after the study, in place of "1a, and
3a; 2 after reading what the agora shares":
- **1a, in the other order.** New tools in a repository of their own from the first; of the two
  there are, the agora first, and academia once its tools are parted from its unit commands, or
  never. Neither moves before one batch closes in which a tool changed and drome did not; none
  has yet.
- **2a and 2c together.** What a tool does alone (10.9, and the tools' part of 10.8 and 10.12)
  goes with it, under a lighter gate: its own tests, and `drome tool check` from a released
  drome. drome's use of a tool (10.10, 10.11, section 7) stays in drome's specs under the whole
  method. FS and BS numbers would then be kept in two places, which the coverage check would
  have to know.
- **3a.**
- **4a, when academia's move is wanted and not before.** It is what makes academia a tool like
  the agora, and a Check run by a tool is of use to any tool; until then 4b is what there is.

**Chosen** by the owner, 2026-11-25: "4a. 1 we do the next tool, panorama, in its own git
project first, then once this is settled we move academia and agora in one batch. 2 a and c
together."
- **1.** The next tool, panorama, is built in a repository of its own from the first. Once
  that is settled, academia and the agora move, in one batch.
- **2.** (a) and (c) together: a tool has its own specs, numbered in its repository, with its
  own tester and coder, and TOOLS.md and `drome tool check` are its gate.
- **4.** (a): a Check may be run as a call of a Tool, and academia's commands that know drome
  become tools, or drome's own.
- **3** is not chosen: the owner asked for it to be explained better.
- **3.** Chosen the same day, after the explanation: "3a, with overrides". drome's suite takes
  a tool as a released image or binary, pinned in drome's repository by its digest, and that is
  what main's gate tests; `AGORA_BIN` and `DROME_ACADEMIA_IMAGE`, which the suite has, stay, so
  that a branch or a run by hand can name a build that is not released.
- **How the pin follows a tool's releases.** The owner asked, the same day, "on the version
  pinned, can it use latest", and chose "Automatic bump PR". The pin never reads `latest`: a
  release would then fail main with no commit of drome's, and one commit tested twice could
  meet two tools. When a tool publishes a release, a pull request is opened in drome's
  repository that changes the pin to that version and its digest, and CI runs on it as on any
  other; who merges it, and what opens it, are for the specs of the batch that moves the tools.
- **drome's next release.** panorama's session asked, the same day, for a release of drome at
  the close of batch fixes-17: its CI pins a released drome for `drome tool check`, and
  `drome-v0.1.0`, of 2026-10-13, has no tool check. The owner answered "Not yet", and then: "we
  will release next drome version when OQ-79 closes". Until then a tool's sessions name a build
  of drome's main with `DROME_BIN`.

**Tools as plug-ins, and drome's front door as a relay.** Raised by the owner, 2026-11-25, after
panorama's design: "the tools should be installable in runtime, not be integrated in the code.
A drome user may not want panorama to start, or maybe he wants to install panorama latter on,
or remove it if he does not like it ... Tools should be plug-ins for drome. This also means
drome MCP calls do not need to grow as we add tools, drome can better be a rely." Opened as
OQ-80 and brought back here the same day, at the owner's word: "keep this discussion in OQ-79".
Read by the coordinating session the same day, on main at 65926a3.
- **To a job, a tool is a plug-in already.** A `Tool` is applied while drome serves, naming an
  endpoint or an image and a command (area 10.3), and deleted the same way (area 5.29).
  panorama is an endpoint its owner keeps, and nothing of it is in drome's code.
- **The agora is not.** drome starts the `agora` beside its own binary each time it serves
  (FS-823); `Conversation` is a kind of drome's, checked at admission and read into a node's
  context; and the front door has `join`, `leave`, `post` and `messages` for it.
- **The front door is a fixed list of calls.** A session cannot call a Tool of its project:
  only a node can. Each tool a session should reach is new calls in drome, as the agora's were.
- **Only the agora is started and kept.** drome starts a Tool's server for one call and removes
  it (FS-779); a server that stays up is its owner's to run, at an endpoint.
- **A tool's skill is in drome's binary.** `drome-train-model` is academia's, and drome serves
  it.
- **Not yet known.** What a relayed result may carry to a session: a Tool's results have its
  `source` labels (FS-157), a Tool anyone else runs is approved by the owner (FS-308), and what
  a job read reaches the front door only as a question to a person (OQ-1).
To choose, numbered on from the four above:
5. **What is installed.** (a) A `Tool` manifest, as today: to install is `apply`, to remove is
   `delete`; (b) a package the tool publishes, by digest, holding its `Tool`, its skills and
   its Checks, installed and removed whole.
6. **The front door as a relay.** (a) Each installed Tool's tools are listed by drome's MCP
   server under the Tool's name, and a call is relayed under the checks a node's call has;
   (b) one call of drome's, by which a session calls a named Tool, and one that lists them;
   (c) none: a session connects to a tool itself.
7. **The agora.** (a) A plug-in as any other: drome starts none unless one is installed, a job
   that names a Conversation is refused where there is none, and the front door's four calls
   give way to the relay; (b) it stays drome's own, the one tool built in.
8. **A server drome keeps.** (a) A `Tool` may declare that drome starts its server when it is
   applied and keeps it until it is deleted; (b) no: one call, or its owner's endpoint.
9. **A tool's skills.** (a) The tool serves them and drome relays them in `skills`; (b) they
   stay in drome.
What it changes in the choices made: with 7a, drome's suite needs no real tool, only test
tools, so the pin of choice 3 holds nothing, and each tool is tested in its own repository
against a released drome; choice 4a is of the same kind.
**Recommended** by the coordinating session: 5a, with 5b when a tool has more than a manifest to
bring; 6a; 7a; 8a; 9a. Specified as a section of its own, after batch fixes-17 and before
academia and the agora move.

**Chosen** by the owner, 2026-11-25, of the five: "7 should be b: agora stays drome's own. it
can still work standalone so it can run in another host, i would not change that. academia moves
alone, as panorama. on how they are called from node or from session, let's discuss with more
detail."
- **7.** (b): the agora stays drome's own, in drome's repository, started by drome, the front
  door's `join`, `leave`, `post` and `messages` kept. It stays a service of its own as OQ-73
  made it, a binary that runs with no drome and on another host. Why: a plug-in is what a node
  is granted and calls, and drome is built on the agora: `Conversation` is a kind of drome's,
  checked at admission, read into a node's context, its labels checked at each post.
- **1 is changed by it.** academia moves to a repository of its own, alone, as panorama is
  built in one; the agora does not move. This is in place of "we move academia and agora in one
  batch".
- **3 holds for the agora no longer**, which drome's suite builds with drome; it holds for
  academia, where a scenario needs the real image.
- **6 is under discussion**: how a tool is called from a node and from a session. 5, 8 and 9
  are not chosen.

**A `Tool` is a server.** Found in that discussion, 2026-11-25: a `Tool` manifest is one tool of
a server, with its own `description` and `parameters`, so to install academia is three manifests
written by hand, each repeating the server's `endpoint`, `credential`, `resources` and `outside`.
The owner asked "should a Tool represent a server instead of a server's tool", and, shown what
follows, chose it the same day: "yes we should do it this way. then the Tool server can somehow
include the drome manifest template and the skill for this tool, and the installation of the
tool in drome can read it".
10. **What a `Tool` is.** (a) A server: one manifest holds what is the server's (`endpoint` or
    `server`, `ssh`, `vm`, `resources`, `sandbox`, `credential`, `outside`, `source`) and lists
    its calls, each with only what differs between calls and drome cannot take from the
    server's word (`class`, `riskClass`, `idempotencyKey`, `targetArg`, `compensation`,
    `timeoutSeconds`); a call's description and parameters are read from the server; a call the
    manifest does not list is offered to no one; (b) one tool of a server, as today.
- **10.** (a), chosen by the owner. `apply` of one `Tool` installs panorama and `delete` removes
  it. A node's `tools` and a member's entry name a call, `panorama.post`, or the Tool for all
  its listed calls.
- **5 and 9 are answered by it, in part.** The tool brings its own `Tool` manifest, as a
  template, and its skill, and drome's installation reads them from the tool: no manifest is
  written by hand, and a tool's skill is no longer in drome's binary. This is 5b's content
  without a package of its own, and 9's skill coming from the tool. The tool still does not
  know drome: the template and the skill are files it carries, not code.
- **Not chosen, the owner's "somehow".** How the tool carries them, and what drome does with
  them:
  11. **Where the template and the skill are.** (a) Resources the server serves, the skill
      under `skill://<name>/` as drome serves its own, the template beside it, so a tool at an
      endpoint and a tool in an image are installed the same way; (b) files in the tool's
      image or release, which a tool at an endpoint does not have.
  12. **What installation is.** (a) A call of drome's that names the server, reads its
      template, shows the owner the `Tool` it would apply, with each call's class, and applies
      it on the owner's yes, the endpoint and the credential being the owner's to fill; (b) the
      owner fetches the template and applies it, as any manifest.
  13. **What drome keeps of what it read.** (a) The description and parameters of each call and
      the skill, by digest, at installation; a server that later serves others is refused until
      the owner installs it again; (b) read at each call.
  Recommended by the coordinating session: 11a, 12a, 13a. The template's classes are the tool's
  word about itself, so 12a's showing is what makes them the owner's.
- **11 and 13.** (a) and (a), chosen by the owner, 2026-11-25: "11a 13a". The server serves its
  template and its skill as resources, and drome keeps what it read by digest and refuses a
  server that later serves others.
- **12.** (a), as one call, chosen by the owner, 2026-11-25. The owner asked "why i need to
  enter the endpoint in a second call and not in same call", and to what follows answered "Yes,
  one call".
  - The call takes how the server is reached, an endpoint or an image and a command, and the
    name of a credential. drome reads the template and the skill from the server, starting it
    once where it is an image, and applies the `Tool` at once. The answer shows what was
    installed: each call with its class, and the skill's name.
  - No yes is asked at installation. What gates a tool is what gates it today: a member's
    entry lists it before that member's jobs may use it (FS-251, FS-299), and a tool anyone
    else runs is approved by the owner for the project (FS-308). A tool no one is granted does
    nothing, and `delete` removes it.
  - The call names a credential drome holds. Its secret does not pass through a session.
  - drome takes from the template only the calls and what is each call's. Where the server
    runs, its credential, its sandbox and its resources are the call's or drome's defaults,
    never the tool's word; a template that sets them is refused.
- **6.** (b), chosen by the owner, 2026-11-25, with what follows: "let's follow the same name
  convention as objects object or views view: calls call", and, of the rules below shown one by
  one, "accepted". From a node nothing changes: it is granted a Tool's call in `tools` and
  calls it as today.
  - **Two calls of the front door.** `calls` lists the calls of the installed Tools the session
    may use, each with its name, as `panorama.post`, its class, and the description and
    parameters drome kept at installation. `call` takes such a name and its arguments, and
    drome relays it. The front door grows by these two and by no tool after them.
  - **Who may call.** What gates the session's jobs gates the session: its member's entry
    lists the tool (FS-251, FS-299), and a tool anyone else runs is approved by the owner for
    the project (FS-308). `calls` lists nothing the session would be refused.
  - **The credential** is attached by drome at the call (FS-58). The session never holds it.
  - **The record.** Each call is written in the project's log as a call of the session: the
    member, the call, when, and its outcome; not its arguments or its result.
  - **What the session sends.** drome does not know what a session has read, so the check a
    node's call has (FS-162) is not made, and the specs say so.
  - **What comes back** carries the Tool's `source` labels (FS-157). What a session puts into
    drome is untrusted unless the policy trusts the session (FS-526, FS-705), so no rule is
    added.
  - **Artifacts** as for a node (FS-786): the session names one by digest, and one the tool
    makes is fetched into drome's store and answered by digest.
  - **A long call** is answered as a task, as drome's reads are (area 10.6).
  - **A tool's skill** is listed in `skills` beside drome's own.
  - **A call that acts is not held.** The owner: "as there is no way to ensure the session is
    not approving itself, a hold makes less sense", and "who my call is already a hold, isnt
    it?". It is: the gate is who may call, set before the call, and the record shows what was
    done.
  - A session may still connect to a tool itself (6c is not forbidden); drome then keeps no
    record and no artifact of it.
- **8.** (a), chosen by the owner, 2026-11-25: "Yes, 8a". A `Tool` may declare that drome
  starts its server when it is installed and keeps it until the Tool is deleted, watching and
  starting it again as drome does for the agora. Why: a tool that must stay up between calls
  could otherwise be installed only by someone who runs its server.
- **All of 1 to 13 are chosen.** What is left is to specify them, build them, build panorama
  and move academia.
- **What it costs.** `Tool` is a kind that exists: area 5.29, TOOLS.md, the FS on grants and
  classes, `drome tool check` and every `Tool` manifest in the tests and examples change. A
  `Tool` of today may stay valid as a Tool with one call.
- **Specified** as section 11 of the specs, "Tools installed while drome serves", areas 11.1 to
  11.6, each approved by the owner as it was drafted, 2026-11-25 and 26: FS-870 to FS-941 and
  BS-859 to BS-932, with TOOLS.md's T-15 and T-16. Approved at its outline: one form of server
  Tool, so no Tool of today stays valid without `calls`, and every manifest of the tests and
  examples is rewritten; and academia's move as a batch after it. The section is on main since
  2026-11-26, at the owner's word ("lets go into main straight"): drome compiles
  `specs/SCHEMA.yaml` in, and the new schema refuses every server Tool that lists no calls, so
  main fails nearly every area until the batch's build merges (code/PLAN.md, "A batch that
  breaks `main` still lands on `main`"). What a picture a tool gave does in a job is OQ-80.
- **Built** 2026-11-27 in batch plugins: tests PR #346 and #347, build PR #348, merged as
  f330678; main's run 1885 is green, and areas 11.1 to 11.6 are closed. ARCHITECTURE.md, "As
  built in batch plugins", has what the code chose and two known gaps of a kept Tool's
  `/state`. Left: panorama's template and skill batch, against f330678, and academia's move.
- **Run** 2026-11-27, with panorama's session and the owner holding the phone, on homelab's
  drome built from f330678, unchanged; panorama main fa559e4 on the phone, serving its template
  and its skill (its own run note is in panorama's repository). Two of the three conditions
  below hold: a tool installed, called and removed in a drome that serves, with no change to
  drome's code; and panorama built in a repository of its own. academia's move is left.
  - `drome install mcp://192.168.1.76:8770/mcp --credential panorama-drome`, not `--outside`
    (the owner: "phone is mine so not outside"), answered Tool `panorama` v1, calls `messages`
    (reads) and `post` (acts, `send-outside`), and skill `panorama`. `drome calls` listed both
    with the descriptions and parameters panorama serves; `drome skill get panorama` gave its
    SKILL.md.
  - Direct calls: `drome call panorama.post` with "Hello from drome" answered seq 1;
    `panorama.messages` with `wait` 300 was answered as a task, and `call --id` gave the
    owner's "Hello drome", 66 s later.
  - From a node: job `oq79-panorama-node` v3 (`j70bda5f5a836`, `claude-haiku55-anthropic`,
    `approval: {mode: each}`) held its `post` as a question offered to a person, the owner
    allowed it, and the resumed attempt read the owner's "Bread" with `messages` and answered
    it word for word; discharged in 57 s for $0.00078, with `target.call` and the Secret in each
    intent. v2 on `qwen35-4b-homelab` held and posted the same way, but the 4B model answered
    "no reply" without calling `messages` though the owner had answered.
  - `drome delete Tool panorama`: `drome calls` lists no `panorama.*` call and `drome skill get
    panorama` is refused `unknown-skill`.
  - **Found:** v1 declared no `approval`, and its `post`, an act of the reserved class
    `send-outside`, was made with no question. That is the specs as written: an act is held
    under approval mode `each` (FS-34) and outside a pre-approval's limits (FS-39), and FS-216
    says only who answers a reserved class's approval, not that one is asked. For the owner
    to decide: (a) an act of a reserved class is always held, whatever the node's approval
    mode; (b) an effect node that declares no `approval` is `each`; (c) as it is, a node's
    author asks for the hold. Recommended by the coordinating session: (a), which is what
    ALT-1's "reserved for a person" reads as. Asked why each post and not one approval, the
    session added that `preApproved` limits by target and `post` has none (FS-40), so a held
    `post` is held every time: (a′) a reserved act is held unless its node pre-approves it,
    with a pre-approval by count alone for a Tool that names no `targetArg`.
  - **For panorama, decided by the owner**, 2026-11-27: "i think panorama should drop
    sent-outside, it is sending to me like session or agora". panorama's `post` is an act
    with no risk class, held only under its node's approval mode; panorama's template and
    specs change in its own repository. The finding above stays open for Tools that delete,
    spend or send to an outside party.
  - **(a′), chosen by the owner**, 2026-11-27: "yes if the tool is actually sending something
    outside, the approve once by count is a good way to do it". An act of a reserved risk
    class is held unless its node pre-approves it, and a pre-approval may be by count alone
    for a Tool that names no `targetArg`. Left: to specify it (FS-34, FS-39, FS-40, FS-216 and
    their scenarios) and build it in a batch.
  - **Specified** as batch fixes-18, approved by the owner 2026-11-27 ("Approved") as
    `specs-fixes-18-v1`: FS-942 to FS-944 and BS-933 to BS-935 in area 1.2, with FS-39 and
    FS-216 amended; the same batch holds #350 (FS-945, FS-946, BS-936, BS-937 in area 1.8) and
    #349 (the harness).
  - **Built** in batch fixes-18, closed 2026-11-27 at the owner's word: tests PR #351 and build
    PR #352, merged as 6426025, on `specs-fixes-18-v2` (BS-933's unreserved row of risk class
    `probe`, approved by the owner); ARCHITECTURE.md, "As built in batch fixes-18". The
    finding is closed. Left for OQ-79: academia's move to its own repository; then the
    release.

**academia's move, studied** by the coordinating session, 2026-11-27, on main at 6682927. How a
tool is called from a node and from a session, left "to discuss with more detail", was settled
by choices 6 and 8 to 13 above and built as section 11; nothing of it is open.
- **What knows drome in academia.** `serve` and its tools, and `pack`, do not. `probe` speaks
  no unit protocol, and drome finds it by the image's labels `org.drome.gpu.*`. `check`,
  `validate` and `append` speak the unit protocol. And, not seen before: both Containerfiles
  copy drome's `specs/SCHEMA.yaml` into the image, against which `check --request`, `check
  --broken` and the tool `corpus` write and judge drome Job manifests, so a released academia
  would go stale with each change to drome's schema. `code/vm/build.py` loads academia's
  `build.py` as a library, and `drome-train-model`, in drome's binary, names academia's tools.
- **Three batches**: drome's, a Check that calls a Tool and a node that appends (section 12);
  academia's, its own repository as panorama's, its first release and the pin-bump PR; drome's,
  academia taken by its pin and `code/academia` gone. Each after the one before.
To choose:
- **A. How a Check runs as a call.** (a) A Check names a call in place of `runs`; drome makes
  it, sending the output and the cases as artifacts, and a program that judges the answers runs
  in a unit of its own after; (b) a Check keeps its unit, is granted `tools`, and its program
  calls with `drome-call`.
- **B. academia's drome-manifest parts.** (a) The schema becomes an argument; (b) `corpus`
  leaves academia for drome's examples, and `check`'s two manifest forms are dropped; (c)
  academia keeps a pinned copy of drome's schema.
- **C. `drome-train-model`.** (a) academia serves it (11a); (b) it stays in drome's binary.
- **D. The pin-bump PR.** (a) academia's release workflow opens it, with a token of
  `drome-coder` for drome's repository; (b) a scheduled workflow of drome's reads academia's
  releases. It merges as any pull request, on green and the owner's word.
- **E. The Checks and nodes of the examples and UC1 that run academia.** Rewrite those run again.
**Chosen** by the owner, 2026-11-28: "Take all A–E", the recommendations: A (a), B (b), C (a),
D (a), and E; and then, of E: "the examples will be restarted from scratch after academia
moved, we do not need to keep any compatibility this is a fresh start". So no example or UC1
manifest is rewritten, and nothing is kept for academia's commands that leave it.
- **Built** 2026-11-29 in batch check-call, the first of academia's move: section 12 (areas 12.1,
  a Check that calls a Tool, and 12.2, a node that appends its inputs; FS-947 to FS-953, TOOLS.md
  T-17), approved by the owner 2026-11-28 as `specs-12-v1`. Tests PR #353 and the test fixes PR
  #355, build PR #354, merged as 9129461; ARCHITECTURE.md, "As built in batch check-call". FS-947's
  Verify corrected at the close to judge-tool's calls and BS-938's `judge-tool.missing`. Left:
  academia's repository and release (batch 2, in academia's repository), then drome pinning the
  released image (batch 3).
- **academia's repository (batch 2), chosen** by the owner, 2026-11-29: "Take all F–K", the
  recommendations of the coordinating session's draft. F (a): academia's specs restate all of
  academia's own behaviour (areas 7.4 to 7.8, 7.12, 7.14 and 7.15 in part, 10.8), and batch 3
  retires it from drome's, keeping drome's use; G (a): `gitea/academia` from a `git subtree
  split` of `code/academia`, with its history; H (a): `drome-tester` and `drome-coder`, clones
  `C:\Projects\academia-tester` and `academia-coder`; I (a): CI builds the Arc image on every
  push and runs the scenarios against it, the CUDA image only at a release; J (a): a release
  publishes each image as a `ctr` archive among the Gitea release's files, with `SHA256SUMS` and
  the image digests, and drome's pin names them; K (a): this coordinating session coordinates
  academia too. Also in the draft: `answer` and `validate` become judging calls of `academia
  serve` (T-17); `corpus`, `check`, `append` and the image's copy of drome's SCHEMA.yaml go; the
  first release is `academia-v0.10.0`; drome's `tools/academia.pin` is made in batch 3.
- **academia's repository made**, 2026-11-29: `gitea/academia`, its specs approved as `specs-v1`
  and, after its first test session's questions, `specs-v2`. One question was drome's: `drome
  tool check --image` reads containerd's namespace `drome` alone, and academia keeps its image
  out of it. **Specified** as batch fixes-19, approved by the owner, 2026-11-29 ("Approve
  both"), `specs-fixes-19-v1`: the check's `--namespace` (FS-954, BS-947, area 10.7; TOOLS.md).
  academia's first batch, `move`, closes once fixes-19 is merged and academia's
  `tools/drome.pin` names a drome that has it.
- **academia's first run on a real image**, 2026-11-30: 122 of the 126 scenarios its CI runs
  passed, and BS-1's four rows alone failed. One failed for want of `--namespace` in the pinned
  drome; three because drome sends no `Mcp-Name` with `resources/read`, which academia's MCP
  library refuses (T-15, T-16). Read in drome's code the same day, and shown by no run: direct
  calls and their tasks' requests carry none, and a node's call of `<tool>.<call>` carries the
  Tool's name in place of the call's. **Added to batch fixes-19**, the owner's choice ("Add to
  fixes-19"): FS-955 and FS-956 (BS-948, BS-949, area 10.1; TOOLS.md, T-1), approved by the
  owner the same day ("Approve fixes-19 v2") as `specs-fixes-19-v2`.
- **Built** 2026-11-30 in batch fixes-19, both parts: FS-954 (tests PR #356, build PR #357, merged
  as 06903cc), and FS-955 and FS-956 (tests PR #358, build PR #359, merged as 197f0f5);
  ARCHITECTURE.md, "As built in batch fixes-19". Left of OQ-79: academia's `tools/drome.pin`
  naming a drome that has both, its batch `move` and its first release (batch 2), then drome
  pinning the released image (batch 3).
- **academia's batch `move` closed and released**, 2026-12-02, in academia's repository: its
  closing run on homelab passed its 12 GPU scenarios, and the release `academia-v0.10.0` (academia's
  db7d98f) published both images as `ctr` archives with `SHA256SUMS` and their digests; the run
  opened no pull request in drome, which held no pin. academia's `test/runs/` notes both.
- **drome's batch 3, `academia-pin`, chosen** by the owner, 2026-12-02: "Take all L–O", the
  recommendations of the coordinating session's draft. L (a): a requirement that was academia's
  own behaviour is withdrawn, keeping its number, its heading marked `(withdrawn)` and its body
  saying where in academia's specs it went; its scenarios keep their numbers under "Withdrawn
  scenarios"; an area left with none leaves `test/GATE` (7.5, 7.14, 7.15). M (a): a requirement
  that was part academia's keeps its number and drome's part alone. N (a): drome's suite runs only
  the pinned Arc image, imported by its sum and digest when missing. O (a): the examples and UC1
  are left as they are, to be restarted from scratch. Specified as area 12.3 (FS-957 to FS-960,
  BS-950 to BS-954) and TOOLS.md T-18 (the GPU labels), with 70 requirements and 79 scenarios
  withdrawn and 9 requirements rewritten; `tools/academia.pin` names 0.10.0; the lock passes
  academia's bump pull request alone (FS-959). Amended the same day as `specs-academia-pin-v2`,
  from the tester's finding (the owner: "Yes, amend to v2"): FS-960 and BS-954 leave
  `test/features/` out of the search, since area 12.3's feature file copies the paths it looks for.
- **Built** 2026-12-03 in batch `academia-pin`: tests PRs #366 and #367, build PR #368, merged as
  dc70722; main's run 1970 passed all 1,518 scenarios. drome holds no academia: `code/academia`
  is gone, drome-vm builds with its own copy of the build code, and `drome-train-model` is served
  by academia. The closing run on homelab (test/examples/21-academia-pin) took academia 0.10.0 by
  its pin, installed it, trained the tiny model through `academia.train` on the Arc, and `drome
  tool check` wrote no `fail`. ARCHITECTURE.md, "As built in batch academia-pin". Its two
  findings, drome refusing an image named `name@sha256:…` and homelab not trusting Gitea's
  certificate, are the owner's to take up.
**Settled when** a tool is installed in, called through and
removed from a drome that serves, with no change to drome's code; and panorama is built in a
repository of its own, and academia has moved to its own: asked whether this closes when
panorama is built or only after the tools move, the owner answered "After the tools move",
2026-11-25, and the same day that academia moves alone. drome's next release is made then.
**Settled** 2026-12-03: panorama has had its own repository since batch plugins (2026-11-27), and
academia now has its own, with drome taking it by `tools/academia.pin` and installing it as any
tool with no change to drome's code. drome's next release is the owner's to make.

### OQ-80 — A picture as a model's input
*Cited from this file alone: opened 2026-11-26 at the owner's word ("ok, open new OQ"), after
the owner's doubt at area 11.5, "i have doubts on how the photo is used in a job". panorama's
person sends photos, and its design has the agent read them.*
Read by the coordinating session the same day, on the branch `specs/section-11` at 10216cb.
- **No requirement sends a model a picture.** The functional specs hold nothing on an image as
  a model's input: what enters an agent node's context is text (area 1.3), and a Model declares
  no such ability.
- **A program node can read a picture's bytes** as a file, and its unit reaches no network and
  no model.
- **A picture reaches drome's store in two ways.** A node granted `panorama.messages` calls it,
  and drome fetches the artifact its result names (FS-788); `drome-call --output <field>`
  publishes the artifact a result names at one field (FS-792), and `messages` answers a list of
  entries, each with its own `image`. A session's `call` fetches it too (FS-929), and then no
  job can name it: a job's input is a node's output, a Dataset, an import or a Model.
- **A session cannot add it to a Dataset.** The MCP server's `dataset_import` takes a text of
  1 MiB at most (FS-591, FS-592).
- **Not checked.** Whether the front door's `artifact` gives a session a picture its model can
  see; which of drome's wires (area 1.6, area 1.11) carry an image, and how each counts it
  against a context budget.
To choose:
1. **A Model that takes pictures.** (a) A Model declares that it takes images, an agent node's
   input that is a picture is sent to it as one, and admission refuses such an input for a
   Model that declares none; (b) no: a picture is a program node's alone, and a tool or a
   program turns it into text first.
2. **How a picture reaches a node.** (a) The job fetches it: a node calls the tool, and
   `drome-call --output` learns to name an artifact inside a list; (b) a job's input may name
   an artifact of the project's store by its digest, so what a session's `call` fetched feeds a
   job; (c) both.
3. **A session and a Dataset.** (a) `dataset_import` takes an artifact of the store by its
   digest, beside a text; (b) no.
4. **What a session sees.** (a) `artifact` answers a picture as MCP's image content, so the
   session's model sees it; (b) as bytes alone, as today.
Not recommended yet: the two "not checked" above come first.
**Settled when** the owner chooses 1 to 4, and the chosen ones are specified and built; or the
owner decides that pictures stay outside drome, read by a session that connects to the tool
itself.

### OQ-82 — Following a job from a client that declares no tasks
*Opened 2026-12-07, from issue #375, found in the owner's walk of the README's Quick start.*
A session followed a job by calling `view` again and again, sleeping between calls. `view` of a
job's status takes `wait: true`, answered as a task for a client that declares the extension
`io.modelcontextprotocol/tasks` on the call (FS-796), and at once for any other (FS-798).
Checked on 2026-12-07 by a recording of what the clients send:
- **Claude Code** declares the extension when it discovers the server and not on `tools/call`,
  so its `view` with `wait: true` was answered at once, the job ending about 60 s later.
- **Codex** declares no tasks in any request, and its code refuses a result that is a task.
- **A held `requests` read** does not end at the job's outcome: it sat its 150 s while the job
  ended after 68 s (FS-424).
- Not known: whether Claude Code would follow a task if drome answered one.

**To choose:**
1. Skill text alone: say `view` with `wait: true`. It ends the polling in no client checked.
2. `view` with `wait: true` is held for a client that declares no tasks, until the next change
   of a node's state, the outcome or a limit, as `messages` and `requests` hold theirs; the
   skills then say one line.
3. drome remembers what a client declared at its discovery and answers its calls with tasks.
   The revision 2026-07-28 has no session to remember in, and a client that declares tasks
   only there has not been seen to follow one.

The coordinating session recommends 2, with a limit of 30 seconds, under the 60 seconds a
client commonly gives a tool call.
**Chosen** 2026-12-07, 2, by the coordinating session as it recommended, on the owner's "Yes,
draft them".
**Drafted** 2026-12-07 as FS-970 and BS-968 in area 10.6 (FS-798 and BS-780 amended), and the
skills' line as FS-973 and BS-971 in area 5.31, on the branch `specs/fixes-20-draft`.
**Approved** by the owner, 2026-12-07 ("Approve the draft"), and tagged `specs-fixes-20-v1`.
**Built** 2026-12-08 in batch fixes-20 (build PR #383, 5b32cd2): a held `view` reads the status
every 200 ms and is answered at a change or after 30 seconds; ARCHITECTURE.md, "As built in
batch fixes-20".
**Settled when** a session of Claude Code follows a job with one held call after another.

### OQ-83 — A skill's files for a client that reads no resources
*Opened 2026-12-07, from issue #373, found in the owner's walk of the README's Quick start.*
drome serves a skill's files as MCP resources alone (FS-445). Claude chat is passed a server's
tools and not its resources: it listed the three skills and could read no file. Claude Code read
them, and wrote them into the one folder its session was open in, while the server is connected
for every project of the person. Claude Code's "Skills over MCP" does not take drome's `skill://`
resources as drome serves them (tried by the owner, 2026-12-07).
**To choose:**
1. **Reading a file**: (a) the tool `skills` takes a file's URI and answers its bytes, with the
   digest and size of its entry; (b) a tool of its own; (c) resources alone, and the README
   says the step is Claude Code's.
2. **Where the files go**: (a) the instructions name the person's own folder,
   `~/.claude/skills/`, beside the project's, so that the skills reach where the server does;
   (b) the project's alone, as now.
3. **MCP's Skills extension**, so that a client takes drome's skills with no files written: (a)
   served in that form too; (b) not yet.

The coordinating session recommends 1a, 2a, and 3b until a client is seen to use that form.
**Chosen** 2026-12-07, 1a, 2a and 3b, by the coordinating session as it recommended, on the
owner's "Yes, draft them".
**Drafted** 2026-12-07 as FS-971 and FS-972, BS-969 and BS-970, in area 5.10, on the branch
`specs/fixes-20-draft`.
**Approved** by the owner, 2026-12-07 ("Approve the draft"), and tagged `specs-fixes-20-v1`.
**Built** 2026-12-08 in batch fixes-20 (build PR #383, 5b32cd2): the tool `skills` with `uri`
gives a file, and the instructions name it and `~/.claude/skills/`.
**Settled when** Claude chat installs drome's skills from drome alone; choice 3 when a client
that uses the extension is in use here (OQ-33).

## Decided

Kept here with their ids, because files cite them and the reasoning is worth finding.

### OQ-81 — The owner's policy as a fixed Policy of `shared`
*Opened 2026-12-07, from issue #377, found with the owner while writing the wiki's tutorial 2.*
The owner's policy was named by `drome serve --owner-policy <name>`: read at the start alone, so
that changing it meant a restart that ends the running jobs; empty, without a word, when the
name matched no Policy of `shared`; and set by no installation, so an installed drome had none.
**To choose:**
1. **Where it lives**: (a) one reserved name in `shared`, the Policy `owner`, read each time it
   is needed, the flag removed; (b) the flag kept, with a refusal at the start when the name
   matches nothing; (c) as now.
2. **A project's policy that a new version of the owner's leaves looser**: (a) it stays
   registered, compared again when it is next declared, and its jobs are held to the owner's
   placement all the same (FS-963); (b) the owner's new version is refused until each project's
   policy is within it.

Lost with 1a: naming a version (`--owner-policy name@1`), and choosing which Policy is the
owner's. Not part of this: an empty owner's policy is an open one, and stays so, since a
`placement` lists models by name (the owner, 2026-12-07: a Policy lists its models one by one).
**Chosen** 2026-12-07: 1a is the owner's own proposal in #377; 2a by the coordinating session,
as what the flag did when a drome was started with another Policy.
**Asked by the owner at the draft's review**, 2026-12-07: whether the layer is needed at all,
`shared` having a Policy `default` already. The two differ: `default` is what a job that names
no policy runs under (FS-426), and a job leaves it by naming another Policy, a project by
having a `default` of its own; the owner's policy is what no job leaves, whatever it names
(FS-963), and what a project's policy is compared with (FS-300). One Policy cannot be both,
since a default that bound every job could not be overridden. The owner: "Keep it".
**Drafted** 2026-12-07 as FS-961 and BS-955 and BS-956 in area 6.1, on the branch
`specs/fixes-20-draft`, with #380's FS-962 to FS-964 and #379's FS-965.
**Approved** by the owner, 2026-12-07 ("Approve the draft"), and tagged `specs-fixes-20-v1`.
**Built** 2026-12-08 in batch fixes-20: tests PR #381, build PR #383, merged as 5b32cd2;
ARCHITECTURE.md, "As built in batch fixes-20". `drome serve --owner-policy` is gone: a drome
started with it no longer starts, and its owner applies that Policy as `owner` in `shared`.
**Settled by** area 6.1, FS-961 to FS-964, built 2026-12-08.

### OQ-10 — Role and Template have no spec
ALT-1 puts instructions, skills, tools, model and contract on a reusable Role; the specs declare
them on the node, and a schedule declares its job inline. Skill has a spec since 2026-09-25, for
area 1.3: its text, loaded after a node's instructions (SCHEMA.yaml, `skillSpec`).
**Raised again by the owner, 2026-10-06:** the schema is large, and many of a job's fields could
come from defaults by project. Today a `Project` carries members, exports, a policy, a budget and
storage, and the policy layers fill only what a policy names (deadlines, context budgets,
leases, waits, retention, the notification channel); a node's model, tools and contract have no
default. A project-scoped `Template` a job or node extends, versioned and resolved at admission
like any reference, is the candidate. To be designed after section 6, not bolted on.
**Settled by** the first requirement that needs reuse across nodes or jobs, or the owner's review
of templates after section 6.
*Was: SCHEMA note 3.*
**Decided** by the owner, 2026-10-10, at the review after section 7: both kinds, as ALT-1 has
them. A `Role` is a reusable agent — instructions, skills, tools, model, output contract and
runtime options — that a node names (`role: <name>@<version>`); a `Template` is a job with
parameters, for one class of task, that a job or a schedule's job names with its `params`. Both
are project-scoped and versioned, resolved at admission to exact versions like any reference,
with the resolved declaration recorded in `admitted`; the declaration wins field by field, a
list replaced and never merged; neither extends another of its kind. Project defaults with no
reference were weighed and not taken: a job would not say it took them. To be specified, for
the owner's approval, as "drome's API, for OQ-10".
**Designed** by the owner, 2026-10-11: a new section 8, "Reuse", with area 8.1 Roles and 8.2
Templates (FS-390 to FS-399, BS-323 to BS-332). A Role carries an agent's reusable part — a
description, instructions, skills, model, tools, proposes, approval, output, context, recovery,
budget — and a node keeps its name, task, inputs, place in the graph and effects; a node created
at run time may name one, within its creator's authority. A Template's parameters are typed and
written `${name}`, a whole value taking the parameter's type and text taking strings only; a job
may set its own top-level fields beside it. A schedule may name a Template, resolved again at each
firing. By default only the owner writes either, or a member permitted the kind; proposals are
OQ-24.

### OQ-18 — How a model learns it may propose a tool
A tool under a node's `proposes` is not granted, so FS-28 keeps its definition out of every model
request, and the model has nothing but its instructions to tell it the tool exists and may be
proposed (FS-32, FS-33). BS-16 scripts the test model to call it anyway, so area 1.2 passes as
written. Found by area 1.2's implementing session, in PR #6; opened by the owner, 2026-09-25.
**Settled at** area 1.3's review, where instructions and what enters a request are specified:
either a proposable tool is presented to the model, marked as proposable only, and FS-28 says so,
or instructions are the one place a node learns of it, and 1.3 says how they name it.
**Decided** by the owner, 2026-09-25, at area 1.3's review: a proposable tool is shown to the
model, its description beginning `Proposal only:`, and FS-28 is amended to say so (FS-380).

### OQ-1 — Integrity and steering beyond effects
**Decided by the owner, 2026-09-23:** untrusted content read inside a job reaches the front door
only as a question to a person. FS-372: an attempt is never a declarer, whatever it has read.
**Settled by** that decision, with what was already written: an amendment always waits for a
person (FS-261), only a person of the project re-applies (FS-359), and only a member declares
(FS-299). FS-236 has growth wait the same way. What the scheduling agent read is outside
drome's view, so no label can gate it; its member entry (FS-299, FS-251) bounds what it may
declare, whatever steered it.
*Was: FUNCTIONAL-SPECS, Open in 2.5, item 2.*

### OQ-5 — How an export is declared
**Decided by the owner, 2026-09-23:** a node declares `exportsTo` — the receiving project and
the name the artifact takes there — and the receiving project declares `acceptsExportsFrom`.
FS-360 and FS-361; SCHEMA gains both fields, and an export joins `appendsTo` and `registers` as
something only an effect node may declare.
**Settled by** that decision. Declared rather than a tool of drome's own, because an export's
destination is known when the graph is written, so admission checks the project, the pairing,
the labels and the name before anything runs. Consent is the receiver's, written down as the
owner's approval of an outside tool is (FS-308); the pairing says two projects may exchange,
while each crossing stays an act with its labels checked and its record kept. It had been the
one open question blocking a test: FS-305 and FS-306 could not be exercised until an export
could be written down.

### OQ-7 — The database's schema
**Decided by the owner, 2026-09-24:** one append-only `log` table of typed records with a
SHA-256 hash chain; current-state tables applied in the same transaction and rebuildable from the
log; a `claim` table with generations; ordinary tables for what spans jobs, and an artifact index
that outlives any job; a finished job archived to the store as JSONL once nothing can reach it,
then pruned.
**Settled by** drafting it, in ARCHITECTURE.md, "The database". Column lists are left to the
code; which tables exist, what each is for, and what may change a row are fixed there.

### OQ-12 — Currency
**Decided by the owner, 2026-09-23:** US dollars are drome's unit of account. A price quoted in
another currency is converted by the owner before it is declared, so a Model's `price`, a node's
cost cap and a job's `costCapUsd` stay one unit and add up without a rate drome would have to
hold and date.
**Settled by** that decision. The trigger it had waited for, a second currency in a Model's
price, would only have asked the same question later: none of the specs needs a conversion.
*Was: SCHEMA note 6.*

### OQ-13 — Three cheap experiments never run
*Cited from this file alone: the alternatives record the choices, not the work outstanding.*
**Decided by the owner, 2026-09-24:** run two, record the third.
**Settled by** that, each written into its alternative. ALT-2's test-name pass, run against the
specs: 43 of 49 inventory rows have a failing test, 4 need history first, 2 are advice, so the
inventory transferred as invariants. ALT-3's contract count, on paper: of 25 deliverables in the
use cases, 12 are decided by deterministic checks, 5 need a judge and 8 a person; it found that
nothing asked an acceptance judge to be calibrated, which area 5.3 promises, and FS-373 now
does. ALT-4's harness
admission test is not run: the chosen loop does not depend on it, and it stays what would reopen
ALT-4.

### OQ-14 — The Linux runner
**Set up 2026-09-24, as a Hyper-V VM rather than in WSL2.** The VM `drome-ci` runs a second
Gitea runner, labelled `linux`, for layers 1 to 3, as an unprivileged user that may use
containerd's socket; the implementing session runs its tests there too.
**Settled by** setting it up. Doing so showed that root in a WSL2 distro can mount `C:` and write
Windows files, and containerd's socket is root in the distro, so code under test could reach
what judges it without going through Gitea. The owner moved it to a VM, which shares no drive
with Windows; root in it was checked unable to mount `C:` (code/PLAN.md, "The Linux runner is a
Hyper-V VM on the desktop").

### OQ-15 — Where a use-case run is recorded
**Decided by the owner, 2026-09-23:** both. What a run submits, and under what assumptions, is a
fixture under `test/use-cases/<UC>/`; what it showed is a dated note under
`intent/use-cases/<UC>/runs/`, beside the reading it tests.
**Settled by** that decision (code/PLAN.md, "A use-case run is a fixture and a note"). The fixture
makes a run repeatable; the note is where a reader of the intent looks. A run changes no intent
file by itself: what it shows is a finding for the owner.

### OQ-16 — The first scenario end to end, or the area in order
**Decided by the owner, 2026-09-23:** the walking skeleton. BS-1 passes through the Rust service,
containerd, the unit protocol, the Python client, behave and the Linux runner before any other
scenario of area 1.1 is started.
**Settled by** that decision (code/PLAN.md, "BS-1 goes end to end before the rest of area 1.1").
Each layer is thinnest when BS-1 crosses it, so a mismatch between them is cheapest to find
then. It makes the Linux runner (OQ-14) due before step 3 of area 1.1.

### OQ-20 — Units a hard-killed drome leaves behind
drome-ci gathered about 70 orphaned `containerd-shim` processes and 55 stuck `runc init` in 17
hours (2026-10-05 and 2026-10-07), from test dromes killed on purpose, and they slowed every unit
start until closed scenarios failed on timing; CI's cleanup step removes containers but cannot
reach these, which are root's and have no container. A real drome is killed far less often, so
it would gather a handful a year, each a shim, a stuck `runc init`, a snapshot and a cgroup; a
unit running at the crash would also hold its resources. What is not known is whether drome's own
restart, which removes what an earlier run of the same `drome.instance` left (area 1.2), also
removes a task stuck mid-creation and its shim: if not, every real crash leaks.
**Settled by** a test that hard-kills `drome serve` while it creates a unit, and while a unit runs,
restarts it, and finds nothing of the old run in containerd; if drome fails it, a fix to its
reconcile. Also a root timer on drome-ci that removes container-less shims while no drome runs
(the owner's). Raised by the owner, 2026-10-07; to be handled after section 6.
**Decided** by the owner, 2026-10-07: removing an earlier run's unit removes all of it, a task
stuck mid-creation and its shim among them (ARCHITECTURE.md, "What an earlier run left is cleaned
up"); a coder's test hard-kills drome in both places, and a fix follows if it fails. **Settled** 2026-10-07 by PR #86 (main run on eb733b8): a start removes every earlier run's
containers, snapshots, leases and orphaned shims; `code/crates/drome/tests/hard_kill.rs` passes
on CI. What it cannot reach is a killed drome that never starts again over the same state
directory, as a test drome whose directory is discarded: so drome-ci's root timer stays useful,
and is the owner's, outside drome.

### OQ-21 — The margin of a lease's renewals
BS-142 (area 4.1, FS-206) failed once in main's run 844 (2026-10-05): one gap between renewals was
5.01 s against its limit of 5 s, half of a 10 s lease. drome renews at a third of the lease
(3.33 s), which leaves 1.67 s of slack, and a delay of about 1.7 s under a loaded drome-ci used
it up. Not a regression, and not containerd's leftovers (OQ-20): a margin in drome's timing,
which a busy host of real use could also use up.
**Settled by** renewing at a quarter of the lease (2.5 s of slack), or scheduling each renewal
from the lease's deadline rather than from the last renewal, and BS-142 passing under load;
a coder's change. Raised by the owner, 2026-10-06; to be handled after section 6.
**Decided** by the owner, 2026-10-07: both. Renewals every quarter of the lease, each due a
quarter lease after the previous one was due, so one delay costs only its own renewal and has
2.5 s of slack (ARCHITECTURE.md, "Renewal"). Anchoring alone would not have saved run 844: its
one late renewal came 3.33 s + 1.7 s after the one before, however the schedule is anchored.
**Settled** 2026-10-07 by PR #86: BS-142 passed ten parallel runs on drome-ci and the whole suite.

### OQ-22 — Free text a task writes is held inline in the log
Area 6.5's audit (PR #83, 2026-10-07) found that text a task or a model writes is copied into log
records inline, not by digest: a question's `needed`, `why` and `options` when a task raises it
(`drome_fail` with options, a concern, a complaint), a `drome_fail` reason on the attempt's ending
record, and a judge's `reason`. That text may restate content private to a principal, and since
the log is never rewritten (FS-315), an erasure cannot reach it: FS-313 holds for every payload
held by digest, and not yet for these copies. The list may not be complete.
**Settled by** the owner deciding the record shape (for instance `whyRef` and `reasonRef`, digests
the API resolves), a build that moves these texts into the store, and a test session for the
closed scenarios that read them (area 4.2's among them). Raised by the owner, 2026-10-07; first
of the items to handle after section 6.
**Decided** by the owner, 2026-10-07: one digest per record, `text`, for all its written text,
including a person's answer and note; the text carries the labels of what its writer had read;
an erased text reads as the erasure, and an open question whose text is erased expires at once;
nothing is migrated (FS-387, BS-320; ARCHITECTURE.md, "drome's API, from area 6.5, for OQ-22").
**Settled** 2026-10-07 by PRs #84, #85 and #86: BS-320 passes with every closed area
(ARCHITECTURE.md, "As built in area 6.5's second round").

### OQ-19 — Releases through acts
FS-318's release query covers a job's delivered results (area 6.5). Content that left drome through
an act, such as a tool that sends mail, is a release too, and nothing yet marks what each settled
`acts` call carried out. Raised at the review of area 6.5, 2026-10-06.
**Settled by** a use case that needs to answer for what an act sent, or the owner's review after
section 7.
**Decided** by the owner, 2026-10-10, at the review after section 7: every settled `acts` call is a
release of everything its attempt had read before the call's `intent`, computed when the query is
read, from the log's `read` records, as a delivered result's lineage is; drome cannot tell what of
that the arguments carried, so it counts all of it. A release says `via`, `result` or `act`, and an
act's adds its `call`, `tool` and `arguments`. An export crosses to another project, not out of
drome, and is not a release. To be specified, for the owner's approval, as "drome's API, for
OQ-19".

### OQ-23 — drome's own tools are not shown to an agent's model
`drome_export` (area 6.2), `drome_append` (7.1) and `drome_register` (7.2) are offered to every
attempt, and a call to one is handled, but none is in the function list an agent's model is sent,
so a model is never told it exists. Each build left them out so that no closed scenario's model
request changed (ARCHITECTURE.md, "As built in area 6.2", "7.1" and "7.2"). Today only a program,
or a test model scripted to call one, uses them. Raised at the close of section 7, 2026-10-10.
**Settled by** a use case whose effect node is an agent — UC6's appending node, or UC1's or UC2's
registration — or the owner's review after section 7.
**Decided** by the owner, 2026-10-10, at the review after section 7: each is shown only to an
agent whose node could use it — `drome_export` in the function list of an effect node that
declares `exportsTo`, `drome_append` of one that declares `appendsTo`, `drome_register` of one
that declares `registers` — as `drome_create` is offered only to a node that may grow (area 4.4)
and as FS-28 keeps from a model every tool its node may not use. A call from any other node is
refused as today. To be specified, for the owner's approval, as "drome's API, for OQ-23".

### OQ-25 — Agents talking to each other directly: the agora
Agents meet only through edges: a node reads another's output once it is published. Raised by the
owner, 2026-10-13: running agents should be able to talk, through a drome tool called **agora**, in
which the user registers agents in a conversation, and every running agent registered to a
conversation reads and writes it. ALT-1 warns that most leaks in multi-agent systems are messages
between agents, and CANDIDATES #98 and #211 touch the same ground.
**Designed** by the owner, 2026-10-13, as a new section 9, "Conversations", of one area:
- **Joining is declared**: a project declares a `Conversation`, and a node declares `agora: [<conversation>]`;
  only those nodes' agents are offered the agora's tools (as OQ-23 decided for drome's own act
  tools), and the job records who joined.
- **Scope**: agents of any job of one project; never across projects, where crossing stays an
  export.
- **Who may join**: work agents only. Admission refuses a fanned-out node's candidates (FS-172), a
  check, a judge, a resolver and a declassify node, naming the node, so their independence holds.
- **Messages carry the conversation's declared labels**, as a Dataset's items do: a Conversation
  declares its confidentiality, use restrictions and integrity, its ceiling. Admission refuses a
  node whose inputs exceed it (as FS-163); a post from an attempt that has since read something
  more restrictive is refused as a tool error (as the placement fence); a message received gives
  the reader the conversation's labels, one fixed label, with no record per message. Each message
  is stored by digest, so a request is rebuilt from the log and the store (FS-62) and an erasure
  reaches it (OQ-22). A post is not an act: no approval, no intent and settlement.
- **Push**: drome puts the messages new since an agent's last request into its next request; the
  agent posts with a tool. What enters a request, and how pushed messages count against its
  context budget, is section 9's to specify.
- **Weighed and not taken**: joining at run time through the API; one job's agents only; labels per
  message (useless when every member receives every message); no labels; pull with sequence numbers.
**Specified** 2026-10-13 as area 9.1, "The agora" (FS-400 to FS-413, BS-333 to BS-346), the owner
taking every recommendation: one tool, `drome_post`; a push is a block of its own at the end of
the request, pruned as a tool result; a joining attempt receives the backlog, and any push is held
to the spill limit; a message names its job, node and attempt; a conversation's labels never
change and its messages do not expire; a retried attempt's posts stand (FS-112 amended); each push
is recorded by its messages' digests; labels are taken on receipt; people read and do not post.
A judge and a resolver have no `agora` to declare, and are never offered `drome_post` (FS-402).
**Settled by** section 9's specs, approved by the owner, and its build.
**Built** 2026-10-13: tests PRs #104 and #105, build PR #106, merged as 9ed0b55; area 9.1 closed
in `test/GATE` on main's green run (ARCHITECTURE.md, "As built in area 9.1").

### OQ-26 — The model a request asks its endpoint for
A model request is an OpenAI chat completion (ARCHITECTURE.md, "Models"), whose `model` field
names the model the server is to answer with. No spec says what drome puts there, and the gateway
sends the Model's own name. A name is drome's (lower case, digits and `-`), so a server holding
many models — Ollama's `gemma4:e2b-text`, Groq's `openai/gpt-oss-20b`, any OpenRouter id — cannot
be reached, and a name the owner chooses, `gemma4-homelab`, is sent to a server that knows no such
model. llama.cpp's server ignores the field, which is why no run showed it. Raised by the owner,
2026-10-18, preparing the use-case runs, as a design bug: a Model's name is the owner's, and what
its endpoint is asked for is a separate fact of its spec.
**Decided** by the owner, 2026-10-18: a Model's spec declares `model`, any non-empty string, sent
verbatim as every request's `model` field; it is required wherever `endpoint` is, so a version
made by registration, which has no endpoint (FS-334), declares none until the owner's serving
version names both. Nothing new is recorded: a record names the Model's version, whose `model`
never changes. Specified as area 1.6, "The model a request names" (FS-414, FS-415, BS-347 to
BS-349), approved by the owner, 2026-10-18 (`specs-1.6-v1`).
**Weighed and not taken**: `providerModel` or `serves` for the field's name; an optional field
falling back to the name, which keeps the bug as a default; an optional field left out of the
request, which Ollama and the hosted providers refuse; the `model` a server answers with recorded
beside each request, which would catch a swapped weights file behind one port, and is left to a
later question.
**Settled by** area 1.6's specs, approved by the owner, and its build.
**Built** 2026-10-19: tests PRs #107 and #108, build PR #109, merged as 4fb2821, whose run 1056
passed 534 of 534; area 1.6 closed in `test/GATE` on main's green run (ARCHITECTURE.md, "As
built in area 1.6").

### OQ-27 — The inbox: a notify channel a session polls
Every job's policy must name a notify channel (FS-354), a Tool drome calls when a question is
offered to a person (FS-222). A Claude Code session driving drome through its MCP server has no
such Tool, and homelab's drome runs without `--notify`, so the first example was refused
(test/examples/FINDINGS.md, F1). Raised by the owner, 2026-10-19: the notification should reach
the session through the same MCP server, which is passive, as something it polls.
**Decided** by the owner, 2026-10-19, every recommendation taken:
- **A built-in channel, `inbox`**, named in a policy's `notify` as a reserved word, not a Tool:
  offering a question to a person records an entry in that person's inbox, once (FS-222).
- **The base policy names `inbox`**, so a fresh drome admits a job with no channel declared; a
  policy may still name a Tool.
- **An entry lasts until its question is answered or expires**; a poll with `after: <seq>` returns
  only what is new since.
- **MCP tools `inbox` and `answer`**: `inbox` answers `{"pending": <bool>, "items": [{seq, job,
  node, question, text, offeredAt, deadline}]}`, the question's text only to a reader its labels
  allow (FS-223, as FS-413), "a question waits at <job>/<node>" to anyone else; `answer` is the
  existing `POST /v0/jobs/<job>/questions/<question>/answer`.
- **The CLI's `drome inbox --wait [--after <seq>]`** blocks until an entry arrives, so a session
  can be woken by a background check instead of polling on a timer.
Specified as area 4.6, "The inbox" (FS-419 to FS-425, BS-352 to BS-358), approved by the owner,
2026-10-19 (`specs-4.6-v1`, corrected as `-v2` and `-v4`). Issue #110.
**Settled by** area 4.6's specs, approved by the owner, and its build.
**Built** 2026-10-20: tests PRs #118 and #119, build PR #121, merged as 4733080, whose run 1091 passed; area 4.6 closed
in `test/GATE` on main's green run (ARCHITECTURE.md, "As built in area 4.6").

### OQ-28 — Defaults and built-in Checks: a drome that is simple to use
A job today declares its policy, each node's output contract, its question expiry, its acceptance
contract and its budget, or is refused. Raised by the owner, 2026-10-19, from the first example:
drome can be complex, but using it should be simple; a default policy should apply unless the
user defines one, and something like a default template should settle the basics.
**Proposed**, for the owner's decision: one convention, that a declared object named `default`
applies wherever nothing else is named, reusing what each kind already does:
- **Policy `default`**, for a job naming no `policy`: the owner's layer of area 5.2, declared by
  `apply` rather than `--owner-policy`.
- **Template `default`**, for a job naming no `template`: its `accepts`, `budget` and `result`,
  each overridden by the job's own (FS-395).
- **Role `default`**, for an agent node naming no `role`: its `output`, `context`, `recovery`,
  even `model`, each overridden by the node's own (FS-390).
- **Looked up in the job's project, then in `shared`**; whatever a default supplied is recorded
  at admission, as a Role or Template is (FS-391), so a receipt shows it.
- **The base policy gains a question default** (for instance one hour, then `fail`), beside the
  inbox of OQ-27, so that a fresh drome admits a job declaring only its nodes' tasks.
- **Built-in Checks, `drome/<name>`**, added by the owner to this question, 2026-10-19: the first
  example had to declare a Check `nonempty`, with an image pulled by hand, for the plainest
  contract there is. drome runs a built-in itself, outside every unit, as it checks a schema
  (area 1.4), so it needs no image; the names are reserved and versioned with drome, and a
  receipt names them as any Check (`drome/nonempty@1`). A first set of two: `drome/nonempty`, at
  least one byte that is not whitespace, and `drome/json`, the output parses as JSON. Each
  declares its true rate, `falsePositiveRate: 1`: it passes any wrong output that is present, or
  parses. A job accepted on built-ins alone says so on its receipt, beside what was not checked —
  "acceptance checked only that the output is present" — so that "accepted" claims no more than
  was checked. The `default` Role's `output` and the `default` Template's `accepts` may name them.
**Decided** by the owner, 2026-10-19, every recommendation taken:
1. Defaults are objects named `default`: a Policy, a Template, a Role.
2. They are looked up in the job's project, then in `shared`.
3. drome ships its own defaults where a safe value exists: questions expire after one hour with
   `fail`; a node's output and a job's acceptance are checked by `drome/nonempty`; `result` is a
   job's only node. A budget and a model have none, and stay the job's, or the owner's defaults'.
4. The first built-ins are `drome/nonempty` and `drome/json`.
5. A receipt says acceptance checked only presence when every acceptance check is a built-in.
6. Built-ins live in the reserved namespace `drome/`, which no project can shadow.
7. The base policy's `approvers` are the owner (`--owner`, or the user drome runs as without it),
   so a policy naming none still has someone who may answer (found drafting area 4.6).
Specified as area 8.3, "Defaults and built-in Checks" (FS-426 to FS-432, BS-359 to BS-365),
approved by the owner, 2026-10-19 (`specs-8.3-v1`, corrected as `-v2` and `-v3`).
**Settled by** area 8.3's specs, approved by the owner, and its build.
Issue #114.
**Built** 2026-10-20: tests PRs #120 and #122, build PR #124, merged as 451663a; area 8.3 closed
in `test/GATE` on main's green run 1111 (ARCHITECTURE.md, "As built in area 8.3").

### OQ-31 — The owner's approval of an outside object, from the CLI and MCP
The owner approves an outside Model or Tool for a project only through `POST
/v0/outside-approvals` (area 6.5); neither the CLI nor the MCP server offers it. The first
example's iteration 2 was refused `outside-not-approved` (FS-308) for `gpt-oss-20b-groq`, and the
session approved it, on the owner's word, with `curl` over drome's socket on homelab
(test/examples/01-hello). The add-model skill (OQ-30) needs it first.
**Decided** by the owner, 2026-10-20:
- **Both surfaces** (1a): MCP tools `approve` and `approvals`, and CLI commands `drome approve
  <kind> <name> [<version>] [--project <p>]` and `drome approvals`.
- **The MCP tool approves** (2a): the MCP server runs as the owner, so its `approve` is the
  owner's approval; the session asks the owner first, and the client's permission prompt for the
  call is the owner's consent. Not chosen: a tool that only shows the owner a CLI command, or an
  approval through the inbox.
- **The project** (3a): omitted, the caller's only project, as for `apply`; a caller of several
  is refused `project-required`.
- **The version** (4b): omitted, the latest version of the object in that project; the answer
  names the version approved and its digest, so the owner sees what the approval binds to.
**Settled by** area 5.9, "The owner's approval from the CLI and MCP", specified 2026-10-20 (FS-437 to
FS-439). Issue #126.
**Built** 2026-10-21: tests PRs #131 and #133, build PR #135, merged as 7e9d9d9; area 5.9 closed
in `test/GATE` on main's green run 1138 (ARCHITECTURE.md, "As built in areas 5.9 and 8.4").

### OQ-32 — A node's `executes`, inferred
Every node declares `executes` (SCHEMA.yaml, `node`), and neither a Template nor a Role can supply
it: a Template replaces a job's top-level fields whole (FS-395), and a Role applies only to an
agent node, so drome must know the kind before it looks for one (FS-390). The first example's
iteration 2 writes `executes: agent` in each of its nine nodes (test/examples/01-hello).
**Decided** by the owner, 2026-10-20: `executes` becomes optional and is inferred: a node that
declares `program` is a program node, any other an agent node; the value inferred is recorded in
the job's admission with drome's other defaults (FS-429). Not chosen: a plain default `agent`, a
program node writing `executes: program`.
**Settled by** area 8.4, "A node's kind, inferred", specified 2026-10-20 (FS-440) with area 5.9.
Issue #127.
**Built** 2026-10-21: with area 5.9, build PR #135, merged as 7e9d9d9; area 8.4 closed in
`test/GATE` on main's green run 1138.

### OQ-30 — A drome skill: adding a model from a Claude Code session
The README promises that a graph "can be created with the help of a skill", but no spec has one:
drome's MCP server offers tools only, and tells a session nothing about using them. Adding the
first example's eight Models from a session (test/examples/01-hello, iteration 2) needed what a
fresh session would not know: each server's model id, asked from drome's host for a server local
to it; a Secret's value kept out of the session; the owner's approval of an outside Model, which
no CLI command or MCP tool gives (only `POST /v0/outside-approvals`), found when a job was refused
`outside-not-approved`; a naming convention.
**Proposed** by the owner, 2026-10-20: a drome skill the session calls to add a model. It asks
about the model until it can declare it; if the model is remote, it asks the owner to approve it
for the project `default`; last, it offers to run a hello job to check the connection.
**Decided** by the owner, 2026-10-20:
- **How it ships** (1, as recommended): one `SKILL.md` in the Agent Skills format, held by drome
  and versioned with its binary; `drome skill install [--dir <path>]` writes it into a project's
  `.claude/skills/drome-add-model/`. MCP's Skills extension, `io.modelcontextprotocol/skills`
  (SEP-2640, final), would serve the same file under `skill://`, but needs the protocol revision
  2026-07-28 (drome's MCP server speaks 2025-06-18), and its client matrix listed neither Claude
  Code nor Claude Desktop on 2026-10-20: OQ-33.
  **Amended** by the owner, 2026-10-21 (A and B), in place of `drome skill install`, which would
  write on drome's host while the session's project may be on another machine (drome runs on Linux
  only; the owner's session reaches its MCP server over ssh):
  - **The skill is a folder in SEP-2640's shape**: `drome-add-model/` with `SKILL.md` and any
    supporting files, held in drome's binary, with its entry as `skills/list` would give it: the
    URI `skill://drome-add-model/SKILL.md`, the frontmatter unchanged, and each file's URI, SHA-256
    digest and size, computed from the bytes served. OQ-33 then serves the same entry and bytes.
  - **Served now as plain MCP resources** (B): under the revision drome speaks, 2025-06-18,
    `resources/list` and `resources/read` give each file under `skill://drome-add-model/`, and the
    server's `instructions` tell a session to read them and write them into its project's
    `.claude/skills/drome-add-model/`. No `skills/list`, `skills/get` or extension declaration,
    which need 2026-07-28.
  - **From the CLI** (A): `drome skill get <name>` writes the folder to stdout as a tar, checked
    against the manifest, for the owner to unpack in a project, over ssh from another machine.
- **A Secret's value from drome's host** (2a): `drome secret set <name> --stdin`, run by the owner
  on drome's host, so the value never enters a session; MCP gains no way to set one.
- **What an endpoint serves** (3a): an MCP tool `endpoint_models` and a CLI command `drome
  endpoint-models <url> [--credential <secret>]`, which ask the server's `GET <url>/models` from
  drome's host, a server local to drome included.
- **The approval** is OQ-31's (2a): the session approves on the owner's answer.
- **One skill for now** (4a): adding a model. A first job and a graph from plain goals get OQs of
  their own when wanted.
**Settled by** area 5.10, "A skill for adding a model", specified 2026-10-21 (FS-441 to FS-448),
once built and its run under test/examples/ has added a model with the skill. Issue #125.
**Built** 2026-10-21: tests PR #137, build PR #140, merged as d1910f9, whose run 1167 passed;
area 5.10 closed in `test/GATE` after its run under test/examples/ added a model with the
skill (test/examples/02-add-model; ARCHITECTURE.md, "As built in area 5.10").

### OQ-35 — A conversation that models can hold
Example 3 (test/examples/03-conversation, iterations 1 to 3, 2026-10-22) never reached an
agreement. A push names only the job, node and attempt that posted, so a job had to tell each
member to sign its posts with its drome alias and to call the others by theirs; qwen did, gpt-oss
put its proposal where its alias should go, and gemma echoed drome's alias line into its answer.
And a post reaches the others only with their next request (FS-403), while an agent moves on only
by calling a tool or answering, which ends its attempt: a member ahead of the others had nothing
to wait with, and answered at once, or posted questions to the others to pass the time.
**Decided** by the owner, 2026-10-22, signing, every recommendation taken:
- **drome signs each post** it pushes with its poster's drome alias, the posting attempt's Model
  name, in brackets: `[gpt-oss-120b-groq] ModelNest: …`. Not chosen: the node's name.
- **Two members on one Model**: the tag adds the node only when the alias alone would be
  ambiguous among the conversation's posters, `[qwen35-4b-homelab n2]`. Not chosen: always the
  node; never.
- **A push shows the model only the signed lines**: `drome: agora <conversation>`, then one
  `[alias] text` per message. The job, node, attempt and time stay recorded and readable by people
  (FS-413); the note of earlier messages left out and its reference stay. Not chosen: today's
  JSON beside the lines.
- **The agora line lists the other members** of the member's own job in the same form, the
  owner's wording: `drome: in the agora <conversation> the other members are [a] and [b]`
  (`[a], [b] and [c]`; `not yet known` when it has none), in place of `drome: in the agora you are
  node <node> of job <job>, attempt <attempt>` (FS-451). Members in other jobs appear as they post.
**Decided** by the owner, 2026-10-22, waiting: a tool (option 1), with the details as recommended,
which the owner's answer did not name one by one:
- **`drome_wait`**, offered to a member as `drome_post` is, with a number of seconds: it returns
  as soon as a new post reaches one of the member's conversations, or at the limit with none; the
  posts come with the member's next request, as every push does. The task says when to wait. Not
  chosen: the gateway holding every request after a post; nothing.
- **At most 60 seconds a call** by default, which the policy may raise; a member calls again to
  wait longer.
- **Counted as any time is**, against the job's deadline; a wait is not a stall (FS-119), and
  repeated waits are not a loop (FS-110).
**Settled by** area 9.2, "A conversation models can hold", specified 2026-10-22 (FS-456 to
FS-461; FS-403, FS-404 and FS-408 amended; FS-451 corrected), once built. Issue #152.
**Built** 2026-10-24: tests PR #153, build PR #154, merged as afb5315, whose run 1209 passed;
area 9.2 closed in `test/GATE` (ARCHITECTURE.md, "As built in area 9.2").

### OQ-29 — Telling a model who it is
A request tells a model its instructions, skills and task, but not which node, job or Model it
is: asked which model it was, the first example's qwen4b said it did not know
(test/examples/01-hello). Raised by the owner, 2026-10-19: pass the model its name, so it knows
when it is addressed. The agora (area 9.1) has the same need, its messages naming a job, a node
and an attempt.
**Proposed**, for the owner's decision: drome adds one line to the one system message (FS-416),
after its cache marker and before the instructions, such as `drome: you are node <node> of job
<job>, on the Model <name> (<model>)`; inert, counted in the request, not in the node's fixed
parts (FS-344), as the cache marker is. **To decide**: which of node, job, attempt, Model name and
served `model` it holds; whether every request carries it, or only a member of a conversation's;
whether a node may turn it off. **The owner's direction, 2026-10-20**, from the first example's
iteration 2, whose eight nodes each wrote "In drome you are `<name>`, served as `<model>`" in
their instructions: the line belongs to the Model, not the node, and drome generates it from the
Model's name and `model`; the Model declares no text for it.
**Decided** by the owner, 2026-10-20:
- **What every request carries** (1a): one line naming the Model, such as `drome: you are
  <name>, served as <model>`, the same in every job, so a cached prefix stays reusable. Not
  chosen: naming the node, job and attempt in every request, which changes the prefix with
  every job.
- **Node, job and attempt** (2a): added to the line only for a node that is a member of a
  conversation (area 9.1), whose messages name them. Not chosen: never.
- **No opt-out** (3a): the line is short and inert; a node cannot turn it off. Not chosen: a
  node's switch.
**Decided** by the owner, 2026-10-21, specifying it, every recommendation taken: the line is
`drome: you are <name>, served as <model>` (1a); a member's node, job and attempt are a line of
their own, `drome: in the agora you are node <node> of job <job>, attempt <attempt>`, last in the
system message, after the skills, so what comes before it stays the same across attempts (2a);
every request to a Model carries the Model line, steps, summaries and judges, and only a member's
step requests the agora line (3a); both are counted as the cache marker is, not as fixed parts
(4a).
**Settled by** area 1.7, "Telling a model who it is", specified 2026-10-21 (FS-450, FS-451; FS-416
amended), once built. Issue #117.
**Built** 2026-10-21: tests PR #141, build PR #142, merged as 2074689, whose run 1177 passed;
area 1.7 closed in `test/GATE` (ARCHITECTURE.md, "As built in area 1.7").
**Corrected** by the owner, 2026-10-22, issue #148: the line becomes `drome: your drome alias is
<name>`, without "served as". Told only "you are", no example model used its name; told "your
drome alias is", every one did (test/examples/01-hello/runs/2026-10-22-alias.md).

### OQ-34 — The most tokens one response may hold
No budget bounds a response: the context budget (FS-66) bounds what a request holds, and the cost
caps (FS-108, FS-264) stop the next call once a settlement records spend, never a response in
flight; a free Model's spend is 0. drome sends no response limit, so a server runs to its own:
example 3's qwen generated 16,020 tokens over 28 minutes, until its job's deadline
(test/examples/03-conversation/runs/2026-10-22-alias.md). Raised by the owner, 2026-10-22: an
optional max tokens budget.
**Decided** by the owner, 2026-10-22, recommendations 1, 2 and 4 taken, and 3 not:
- **Each response** (1): the limit is sent to the server as its response limit (`max_tokens`,
  `max_completion_tokens`, `num_predict`, `n_predict`), so the server stops at it. Not chosen: a
  node's total across its attempts, counted by drome as the stream comes.
- **On the node's `budget`** (2): optional, beside `costCapUsd`, as `budget: { maxTokens: n }`.
- **Absent, no limit is sent** (3): the server and model keep their own. Not chosen: the context
  budget less the request's size.
- **Cut at the limit** (4): a response the server ends for its length (`finish_reason: length`)
  ends the attempt `capability`, since another model or a larger limit may do it. Not chosen:
  `transient`. A reasoning model's thinking counts against the limit.
**Settled by** area 1.8, "The most tokens one response may hold", specified 2026-10-22 (FS-452
to FS-455; FS-92 amended), once built. Issue #149.
**Built** 2026-10-22: tests PR #150, build PR #151, merged as 02c8b18, whose run 1197 passed;
area 1.8 closed in `test/GATE` (ARCHITECTURE.md, "As built in area 1.8").

### OQ-36 — The owner and their session in a conversation
Raised by the owner, 2026-10-25, for example 4: the owner, and the Claude Code session driving
drome for them, joining a conversation its models hold, each only when the owner decides. Today
people read a conversation and do not post to it (FS-413), and only the API and the Python client
read it; neither the CLI nor the MCP tools reach a conversation at all. The inbox and `answer`
(area 4.6) are no substitute: an answer goes to the one node that asked, which has stopped to ask,
and no other member sees it; and a person can only answer, never speak first. Asked by the
owner, 2026-10-25: the session is signed `[session]`; joining is explicit, the owner deciding when
they and when the session join; and the CLI gains `answer`, which today only the API and MCP have.
**Decided** by the owner, 2026-10-25, every recommendation taken:
1. **Who may join**: the owner, and the owner's session, which is any caller through drome's MCP
   server acting as the owner. Not chosen, for now: any member who may read the conversation.
2. **Joining is explicit, and the owner decides both**: `drome join <conversation>` joins the
   owner, `drome join <conversation> --session` lets the session in; `leave` with the same forms
   ends either. The MCP server has `leave` but no `join`, so the session never joins by itself.
   A join lasts, across jobs, until its leave; each is recorded with who and when. Reading needs
   no join (FS-413). Not chosen: a join tool for the session, which it calls when the owner says
   so in chat; people named in the Conversation's manifest.
3. **Posting needs a join**: a post from the owner or the session not joined is refused,
   `409 {"error": "not-joined"}`.
4. **Signing**: drome signs the owner's post `[owner]` and the session's `[session]`, so the
   models tell them apart; the record names the surface it came by. A Model whose alias is
   `owner` or `session` is signed with its node added, as two members on one Model are
   (FS-457). Not chosen: one tag for both; a tag the poster chooses.
5. **The members line**: while joined, the owner and the session are in the agora line's list of
   the other members (FS-451), `the other members are [a], [b], [owner] and [session]`, so a
   model knows who may answer it before they post.
6. **Labels**: a post of the owner or the session takes the conversation's labels, as a model's
   does (FS-409), and drome does not check its text: what the owner writes is theirs to judge,
   as when they write a task. Not chosen: refusing a post to a conversation a member reads
   outside drome's trust (`outside-provenance`).
7. **What members receive**: such a post is pushed as any post is (FS-403, FS-456), wakes a
   member's `drome_wait` (FS-459), and is erased as any message is (FS-411); a member that
   starts later receives it with the earlier messages (FS-404).
8. **Surfaces**: `POST /v0/conversations/<name>/join` and `/leave` (`{"session": true}` for the
   session) and `POST /v0/conversations/<name>/messages {"text"}`, client `join`, `leave` and
   `post`; the CLI's `drome join`, `drome leave`, `drome post <conversation> <text>` and
   `drome messages <conversation> [--after <seq>] [--wait <seconds>]`; MCP tools `leave`, `post`
   and `messages`, `messages` taking `after` and `wait` as `inbox` does, so the session can
   follow a conversation as it is held.
9. **The CLI's answer**: `drome answer <job> <question> <answer> [--note <text>]`, the existing
   `POST /v0/jobs/<job>/questions/<question>/answer`, as the MCP tool `answer` is (OQ-27).
**First settled by** area 9.3, "The owner in a conversation", specified 2026-10-25 (FS-462 to FS-472,
BS-404 to BS-416; FS-413 and FS-451 amended), once built, and example 4 (test/examples/04-*) run on it with the owner and the
session joining and posting while three models hold the conversation.
**Built** 2026-10-25: tests PRs #156 and #157 (specs-9.3-v2: FS-472 and BS-416 corrected to
`not-current`), build PR #158, merged as 4236207, whose run 1224 passed; area 9.3 closed in
`test/GATE` (ARCHITECTURE.md, "As built in area 9.3"). Example 4 is still to run.

**Reopened** by the owner, 2026-10-25, preparing example 4's second iteration: run it from the
Claude Code session alone, with no shell on homelab. Point 2 above leaves the MCP server no
`join` (FS-463 refuses one `session-cannot-join`), and everything that comes through it is the
session, signed `[session]`; so letting the session in, and the owner joining and posting as
`[owner]`, need the CLI or the API on homelab. Asked by the owner: the owner joins from MCP, and
tells the session to join, so that both talk in the conversation from the session. This takes
point 2's not-chosen option, "a join tool for the session, which it calls when the owner says
so in chat", and adds the owner. OQ-31 already lets an MCP call stand for the owner's consent
(`approve`: the session asks the owner first, and the client's permission prompt is the
consent). Points 1 and 3 to 9 stand.
**Decided** again by the owner, 2026-10-25, every recommendation taken (1a, 2a, 3a, 4a):
1. **The join tool**: (a) an MCP tool `join` taking the conversation and `as`, `owner` or
   `session` (default `session`), called only on the owner's word in chat, the client's
   permission prompt for the call being the owner's consent, as for `approve`; each join recorded
   with surface `mcp`; FS-463's refusal removed. (b) `join` for the session only, the owner still
   joining from the CLI.
2. **The owner's posts through MCP**: (a) `post` takes `as` too: with `owner` the session posts
   the owner's own words, unchanged, on their word in chat; drome signs it `[owner]` and records
   `{"as": "owner", "by": …, "surface": "mcp"}`, so the record shows it came through the session.
   A post as `owner` needs the owner's join, a post as `session` the session's. (b) The owner's
   posts only from the CLI; through MCP the owner speaks via `[session]`.
3. **Leaving**: (a) `leave` takes `as` too, default `session`, so either leaves from MCP. (b)
   `leave` stays the session's only.
4. **Guarding the owner's voice**: (a) the tool descriptions say `as: owner` carries only the
   owner's own words or decision in chat, never text the session wrote, and the session's
   briefs say the same; nothing more in drome, since the MCP server already runs as the owner.
   (b) drome also asks for a confirmation the session cannot give (a question in the inbox
   answered from the CLI), which defeats running without a shell.
**Settled by** area 9.4, "The owner and the session join through MCP", specified 2026-10-25
(FS-473 to FS-475, BS-406 moved from 9.3 and rewritten, BS-417 to BS-421; FS-463 and FS-466
amended), once built, and example 4's second iteration run from the session alone.
**Built** again 2026-10-25: tests PR #159, build PR #160, merged as d2cfc80, whose run 1237
passed; area 9.4 closed in `test/GATE` (ARCHITECTURE.md, "As built in area 9.4"). Example 4's
second iteration, from the session alone, is still to run.

### OQ-37 — Fewer MCP tools for reading a job
*Opened 2026-10-25 by the owner, from a review of the MCP tools while drafting example 05
(test/examples/).*
drome's MCP server offers one tool per API operation, named as the client's methods (area 5.1,
"drome's API, from area 5.1"), and has grown to 21 tools through areas 5.9, 5.10, 9.3 and 9.4.
Five of them read one job: `job` (its current state from the state tables), `status` (a
snapshot: nodes by state, spend, open questions, digests; area 5.7), `result` (its state, its
artifact's digest and receipt; 409 `not-finished` before an outcome), `report` (figures derived
from the log; area 4.5) and `log` (records after a sequence number). Two read by digest:
`artifact` (the bytes) and `receipt`. `job` and `status` overlap the most. Every tool's name and
description sits in each session's context, and a model chooses less reliably among near
synonyms; the schedule operations of area 5.8 (read, fire, approve, suspend, resume), which the
CLI and MCP do not yet offer, would add five more in the same form.
Not in question: the acts (`apply`, `cancel`, `answer`, `approve`, `join`, `leave`, `post`) stay
tools of their own, since a client's permission prompt is per tool and `approve`'s prompt is the
owner's approval (OQ-31); and none of the acts becomes a manifest for `apply`, which is for
declarations that are versioned and can be applied again. The API itself is unchanged in every
option.
**Decided by the owner**, 2026-10-25, with OQ-38, in one batch:
- **One read tool, `view`** (option 1, named by the owner): it takes `job` or `schedule`, exactly
  one, as `cancel` does (OQ-38). For a job, `show` picks what it answers: **`all`**, the
  default, every part in one answer, the owner's addition, where a part that refuses (`result`
  before an outcome) holds its refusal in its place; or one part, `state` (what `job` answered),
  `status`, `result`, `report` or `log` (with `after`). For a Schedule it answers the schedule's read, with
  `after` and `wait` (OQ-38). `artifact` takes `receipt: true` for an artifact's receipt. The MCP
  tools go from 21 to 16, and with OQ-38's `fire`, `suspend` and `resume`, to 19.
- **The CLI and the Python client alike** (2a): `drome view <job> [--show <part>] [--after <seq>]
  [--follow]` and `drome view <name> --schedule [--after <firing>] [--wait <seconds>]`, `drome
  artifact <digest> [--receipt]`; the client's `view(job=None, schedule=None, show="all",
  after=None, wait=None, follow=False)` and `artifact(digest, receipt=False)`. The old commands
  and methods (`job`, `log`, `status`, `result`, `report`, `receipt`, `subscribe`, `schedule`) are
  removed, and the test steps that call them, some 420 calls in 39 files of closed areas, are
  rewritten in the area's tests PR: the owner chose the rename everywhere over keeping the old
  methods as wrappers. Not chosen: merging MCP alone.
- **Each part keeps its refusals** (3a): a `view` refuses as the operation it stands for does,
  `not-finished` included. Not chosen: one shared refusal.
- The API's job and artifact reads are unchanged; `view` is the surfaces' grouping of them.
**Settled by** area 5.11, "One view of a job or a schedule", specified 2026-10-25 with area 5.12
(OQ-38). Issue #162.
**Built** 2026-10-26: tests PRs #165 and #166 (specs-5.11-v2: BS-427's follow ends once the job
has an outcome; specs-5.11-v3: FS-443 and BS-379 name `view`), build PR #167, merged as 0048bee,
whose run 1254 passed; areas 5.11 and 5.12 closed in `test/GATE` (ARCHITECTURE.md, "As built in
areas 5.11 and 5.12").

### OQ-38 — A Schedule's operations from the CLI and MCP, and its end
*Opened 2026-10-25 by the owner while drafting example 05 (a recurring job, test/examples/).*
A Schedule (area 5.8) is a registered object that fires jobs: each firing admits a new job,
`<schedule>-<n>`, with a log of its own (FS-289), and the Schedule keeps its firings. Two things
are missing:
- **The CLI and MCP offer none of its operations.** The API has `GET /v0/schedules/<name>` and
  `POST …/fire`, `/approve`, `/suspend` and `/resume`, and only the Python client calls them ("As
  built in area 5.8", known limits). A session cannot learn a firing's job id, so it cannot read
  the jobs a Schedule made.
- **Nothing ends a Schedule.** Its trigger has no end time or count of firings, and it can only be
  suspended, and resumed again (FS-296). Nothing removes a registered object of any kind.
**Decided by the owner**, 2026-10-25, as recommended but the names and the archive: no general delete.
The surfaces gain the read, `fire`, `suspend` and `resume`, and a new operation **`cancel`**,
which ends a Schedule for good: no further firing is made.
1. **A job running at the cancel** (1a) runs to its outcome, as under a suspension (FS-296);
   cancelling the job stops it if wanted. Not chosen: cancelling it with the Schedule.
2. **A firing held by `overlap: queue`** (2a) is recorded `skipped` with the reason `cancelled`.
3. **The archive** (3b for now): a cancelled Schedule's rows stay, its read answering `state:
   cancelled`. The owner first took 3a, an archive as a finished job's; but that archive ("A
   finished job leaves the database", ARCHITECTURE.md) is designed and was never specified or
   built, so jobs and Schedules are to be archived together later (OQ-39).
4. **Its name afterwards** (4a): applying it again is refused `cancelled`, a name used once, as a
   job's id is. Not chosen: starting it anew with its numbers continuing.
5. **Who cancels** (5a): a person of the Schedule's project, as for a suspension (FS-296, area
   5.5's rule); not the scheduling agent.
6. **Following its firings** (6a): the read, OQ-37's `view` with `schedule`, takes `after <firing>` and `wait <seconds>` (at most
   300), held until a firing is decided, as `inbox` and `messages` are.
7. **Names**, the owner's own: API `POST /v0/schedules/<name>/cancel`. MCP tools **`fire`,
   `suspend`, `resume` and `cancel`**, the read being `view` with `schedule` (OQ-37), and `cancel`
   cancels **a job or a Schedule**: the existing tool takes either `job` or `schedule`, exactly
   one. CLI `drome view <name> --schedule [--after <firing>] [--wait <seconds>]`, `drome fire <name>`, `drome suspend <name>`, `drome
   resume <name>`, and `drome cancel <job>` or `drome cancel <name> --schedule`. **The Python
   client takes the same names**, so area 5.1's rule, a tool named as the client's method, holds:
   `suspend_schedule` and `resume_schedule` become `suspend(name)` and `resume(name)`, `cancel(job)`
   becomes `cancel(job=None, schedule=None)`, exactly one given, and `approve_outside(kind, name,
   version=None, project=None)` and `approve_schedule(name, version)` become one `approve(kind,
   name, version=None, project=None)`, as the MCP tool is, and `outside_approvals()` becomes
   `approvals()`; `fire(name)` is unchanged and `schedule(name)` becomes `view(schedule=name)`. The
   test steps that call the old names follow in the area's tests PR. Not chosen: the client's old
   names, or one `schedule` tool with an action. The acts stay tools of their own, each with its
   own permission prompt.
8. **Approving a version** (8a): only a Schedule the scheduling agent declares needs a person's
   approval (FS-295), and the CLI and MCP act as the owner; once the agent declares one, the owner
   could approve it only through the API, the gap OQ-31 closed for outside objects. The MCP tool
   `approve` and `drome approve` take `kind` `Schedule` with its `version`, bound to the version's
   digest, the client's permission prompt the owner's consent as for a Tool or Model (OQ-31), and
   `approvals` lists schedule approvals too.
After a cancel, `fire`, `suspend`, `resume` and `approve` are refused 409 `cancelled`.
**Settled by** area 5.12, "A Schedule's operations from the CLI and MCP, and its end",
specified 2026-10-25 with area 5.11 (OQ-37), before example 05 runs, so that a run reads its
firings and ends by cancelling its Schedule. Issue #163.
**Built** 2026-10-26, with OQ-37: build PR #167, merged as 0048bee, whose run 1254 passed; area
5.12 closed in `test/GATE`. Example 05 is still to run.

### OQ-61 — A Model's context window from its server
*Opened by the owner 2026-11-09 (issue #249) from UC1's run
([run note](/intent/use-cases/UC1/runs/2026-11-06.md), F14, item 12); first of nine, built in the
owner's order OQ-61 to OQ-69.*
A Model's `contextWindow` is a number the person declares, and drome never checks it: UC1's Claude
Models declared 200,000, copied from an earlier manifest, while Claude Code serves both Sonnet and
Haiku 1,000,000 (checked 2026-11-09), so drome cut every input at a fifth of what fit (F14).
**Decided by the owner, 2026-11-09**: when a Model declares no `contextWindow`, drome reads it from
the server, and takes a default when it cannot. Where a server says it: Claude Code's result
(`modelUsage.<model>.contextWindow`, and `maxOutputTokens`, after any call); llama-server's
`/props` (`n_ctx`); most other OpenAI-compatible servers, nowhere.
Choices, the first recommended in each:
1. **When drome reads it**: (a) at registration, by one call drome makes, so admission sizes jobs
   by it; (b) at a node's first request, cached per version; (c) only at drome-add-model's hello.
2. **A declared value a server contradicts**: (a) larger than served refused, smaller kept with a
   warning (an owner may want less); (b) the declared value always wins; (c) the served one does.
3. **The default**: (a) 8,192 tokens, too small to overfill any server, so a wrong guess costs only
   reading by `drome_read`; (b) 32,768; (c) none: a Model whose server says nothing must declare it.
4. **On record**: (a) the value used and where it came from (declared, served, default) on the
   Model's registration, and in a job's report; (b) the value alone.
**Chosen by the owner, 2026-11-10**: 1a, 2a, 3a, 4a.
**Specified** 2026-11-10 as area 1.12, "A Model's context window from its server" (FS-610 to
FS-620, BS-597 to BS-604), with two points settled at its writing: one `GET <endpoint>/models`
read for `meta.n_ctx`, `max_model_len` or `context_length`, rather than llama-server's `/props`
alone; and a server not reached refusing a Model that declares no window, a declared one kept.
**Settled when** area 1.12 is built.
**Built** 2026-11-10 as area 1.12, in batch 1: tests PRs #260 and #261, build PR #262 (merged as
31f0332, main's run 1574 green); area 1.12 closed on CI, the owner choosing no example run.

### OQ-62 — Importing a folder as a Dataset
*Opened by the owner 2026-11-09 (issue #250) from UC1's run (D9, item 4).*
`drome dataset import <name> <file>...` (FS-593) makes one item of each file named, keeps no name
with it, opened every file at once on UC1's 8,849 incidents (F1), and makes a Dataset version per
item (F2). A session had to build the file lists, and wrote a source line into each file so a model
could tell items apart.
**Decided by the owner, 2026-11-09**: the import takes a folder of text files, one item a file,
each item keeping its path relative to the folder, the items in path order (so a fetch that numbers
its files gives reading order); splitting one JSON Lines file into items is left out.
Choices, the first recommended in each:
1. **What is skipped**: (a) binary files, `.git` and hidden files, each listed in the answer;
   (b) nothing.
2. **Versions**: (a) one Dataset version for the whole import (F2); (b) one per item, as today.
3. **Where the path shows**: (a) wherever an item is named: `GET /v1/attempt`'s inputs, a request's
   input line for `drome_read`, `lineage()`, the store's listings; (b) in the Dataset's listing only.
4. **Opening files** (F1): (a) one at a time, streamed; (b) as today.
**Chosen by the owner, 2026-11-10**: 1a, 2a, 3a, 4a. Opening one file at a time costs no speed:
the files are already sent one after another, and UC1's 90.8 s went to a version per item (F2).
With 2a the import is one version, so nothing lands unless every file does (FS-594 kept). Skipping
binary files applies to a folder only: a file named on its own is imported whatever its bytes.
**Specified** 2026-11-10 as area 5.21, "Importing a folder as a Dataset" (FS-621 to FS-629,
BS-605 to BS-612; FS-593 and FS-594 amended), with points settled at its writing: natural
order; binary by a zero byte in the first 8 KiB, every other file imported as its bytes are
(converting from Latin-1 was offered and declined); symbolic links skipped; a file already
present at its path skipped, a changed one a correction of the latest item there; a named file's
path taken from the current directory, a file outside it refused. Whether a reader is given a
corrected item's earlier versions is OQ-70.
**Settled when** area 5.21 is built.
**Built** 2026-11-10 as area 5.21, in batch 1: tests PRs #260 and #261, build PR #262 (merged as
31f0332, main's run 1574 green); area 5.21 closed on CI, the owner choosing no example run.

### OQ-68 — academia checks a training file
*Opened by the owner 2026-11-09 (issue #256) from UC1's run (D23, D26, item 11).*
UC1's job ran its 271 nodes before `train` refused `gather`'s output, "not a training example": no
Check could tell sooner, and one written separately would drift from what `train` accepts.
**Decided by the owner, 2026-11-09**: `academia validate --kind chat` loads training data as
`train` does and prints each bad example with its reason; a Check declared on it (`academia-format`)
then accepts exactly what `train` accepts.
Choices, the first recommended in each:
1. **Kinds**: (a) every kind academia reads (chat examples, corpus text); (b) chat alone.
2. **When it fails**: (a) on any bad example, each named by line; (b) above a share the Check names.
**Chosen by the owner, 2026-11-10**: 1a, 2a.
**Specified** 2026-11-10 as area 7.8, "academia checks a training file" (FS-630 to FS-634,
BS-613 to BS-616). Settled at its writing: a Check is given no base model, so `validate` judges
an example's shape and a text item's encoding, and the base's chat template and `--max-seq-len`
stay `train`'s (FS-552); "exactly what `train` accepts" holds for the shape.
**Settled when** area 7.8 is built.
**Built** 2026-11-10 as area 7.8, in batch 1: tests PRs #260 and #261, build PR #262 (merged as
31f0332, main's run 1574 green); area 7.8 closed on CI, the owner choosing no example run.

### OQ-63 — An ssh Tool drome ships
*Opened by the owner 2026-11-09 (issue #251) from UC1's run (D17, item 5).*
A node reaches a machine only through a Tool (FS-51), and every Tool is a project's own MCP server.
UC1's evaluation needs to read and change a router's state over ssh, and so would any project
testing on a machine.
**Decided by the owner, 2026-11-09**: drome ships it, reusable by any project: an ssh MCP server
and two Tool manifests, `ssh-read` (`reads`) and `ssh-admin` (`acts`); the key a Secret sent only
to that Tool's endpoint (FS-58, FS-59); `ssh-read` read-only because its account on the host is (a
restricted user or a forced command), since drome cannot tell from a command whether it only reads.
Choices, the first recommended in each:
1. **Where the server runs**: (a) a binary drome ships and starts, serving MCP on drome's host;
   (b) a container image the person runs.
2. **Which hosts**: (a) a list in the Tool's manifest, any other refused before a connection;
   (b) the manifest's `targetArg` with a policy rule.
3. **The host's key**: (a) pinned in the manifest, a mismatch refused; (b) trusted on first use.
4. **Undoing `ssh-admin`** (FS-145): (a) a compensation command the person declares per Tool, such
   as reverting a VM to its snapshot; (b) none: a stale node always asks.
**Chosen by the owner, 2026-11-10**, changing the decision above: **one `ssh` Tool**, not two; what
it may do on a host is what the account it logs in as may do. Its manifest declares its class,
`acts` unless it says `reads`, the project's statement of that account's permissions, since drome
cannot control what a command does. 1a, 2a (a list of hosts), 3a (each host's key pinned beside it).
4: an optional compensation command in the manifest, run over the same ssh where the Tool takes
it (on each host the stale attempt called, once), not on a hypervisor; with none, a person is
asked (FS-145). A VM a vm-sandbox boots (OQ-64) is not reached through this Tool.
**Specified** 2026-11-10 as area 1.14, "An ssh Tool drome ships" (FS-646 to FS-655, BS-626 to
BS-631 and BS-639, split at its test writing, `specs-1.14-v2`), in batch 2 with areas 1.13 and 1.15. Settled at its writing: a compensation is offered to a
person as area 2.3 offers any (FS-143 to FS-145 kept: it never runs on its own); a call is one
command with optional input text, a copy of files left for a later Tool; drome's own definition.
**Settled when** area 1.14 is built.
**Built** 2026-11-11 as area 1.14, in batch 2: tests PRs #263 and #265, build PR #264 (merged as
aa8f282, main's run 1601 green); area 1.14 closed on CI.

### OQ-64 — A VM sandbox drome ships
*Opened by the owner 2026-11-09 (issue #252) from UC1's run (D30, D31, item 9).*
A node that tests on a machine with an `acts` Tool is never re-run on its own (FS-143), so a test
of that kind cannot sit in a loop a complaint drives. A `sandbox` Tool can (FS-49, FS-50), but runs
only a container. UC1's MCP job tests its server against a real OpenWrt in each round.
**Decided by the owner, 2026-11-09**: drome ships a generic `vm-sandbox`: QEMU and a driver in a
sandbox unit, booting any disk image a project supplies, fresh each attempt and gone after it; the
code under test runs beside the VM in the same unit. Found in the code: a unit allows no device
(`units.rs`), so no `/dev/kvm` and QEMU emulates; and a unit has no network, so the image must hold
what the VM needs.
Choices, the first recommended in each:
1. **KVM**: (a) `/dev/kvm` given to vm-sandbox units only, where the owner's host resources list
   it; (b) emulation only.
2. **The driver's actions**: (a) `boot`, `run` (a command beside the VM), `vm` (a command in it,
   over ssh inside the unit), `put` (an input copied into it), as one JSON object a call; (b) a
   serial console only.
3. **Where the disk image comes from**: (a) a Dataset item, pinned by digest, so lineage names it;
   (b) a file on drome's host named in the manifest; (c) inside the container image.
**Chosen by the owner, 2026-11-10**: 1a, 2a, 3a. The VM is a real VM whose QEMU runs inside the
unit, a container; KVM only makes it fast. The image is imported with `drome dataset import`
(binary is fine, FS-593), and each unit boots its own copy, never the stored item. The driver's
`vm` action accepts the host key the VM presents: inside a unit with no network nothing else can
answer, so a key made at first boot needs no pinning.
**Specified** 2026-11-10 as area 1.15, "A VM sandbox drome ships" (FS-656 to FS-664, BS-632 to
BS-638; FS-664, a VM's fixed address, added at its test writing, `specs-1.15-v2`; its answer corrected to `192.168.1.1/24` at the build, `specs-1.15-v3`), in batch 2. Settled at its writing: the VM's login a user and an optional test key, a
Dataset item and no Secret; the VM reached on forwarded ports at `127.0.0.1`; drome's definition;
CI emulating (neither CI machine has KVM), a homelab run showing KVM before the area closes.
**Settled when** area 1.15 is built and homelab's run has booted UC1's image with KVM.
**Built** 2026-11-11 as area 1.15, in batch 2: tests PRs #263 and #265, build PR #264 (merged as
aa8f282, main's run 1601 green); open until homelab's KVM run.
BS-636's `kvm: false` row (an emulated boot) failed CI twice on 2026-11-11 (run 1623, both
attempts: its unit not running within 90 s), after passing 10 of 10 at the build; looked at
before or at the homelab run.
Homelab's run, 2026-11-11 (test/examples/17-vm-kvm, runs/2026-11-11.md): UC1's stock image boots in
the VM sandbox at 192.168.1.1 and answers `uci`, but QEMU ran `-accel tcg`: in the unit's user
namespace `/dev/kvm` is the host's node, `root:kvm 0660`, which the mapped uid cannot open, and the
driver falls back to emulation without a word. So the area stays open, for the owner: `/dev/kvm`
0666 on the host, and whether a declared `kvm: true` that a unit cannot open should fail. Area 1.15's
scenarios passed 10 of 10 on homelab, and BS-636 5 of 5 alone: its CI failures are drome-ci's.
**Decided by the owner, 2026-11-12**: the GPU's solution, `/dev/kvm`'s group mapped into the VM
sandbox unit alone, nothing changed on the host; a declared `kvm: true` that cannot be used fails
`kvm-unusable`, saying that `vm.kvm: false` boots emulated; CI tests it on a stand-in `/dev/kvm`
on drome-ci (a), not nested virtualization (b). **Specified** the same day as FS-682 and FS-683,
BS-657 and BS-658, in area 1.15 (`specs-1.15-v4`); the wiki's Installation gains "Declaring KVM"
at the area's close.
**Built** 2026-11-12: tests PR #271, build PR #272 (merged as abccf3e; its run 1627 green).
**Settled** 2026-11-12: homelab's second run (test/examples/17-vm-kvm, runs/2026-11-12.md) booted
UC1's image with `-accel kvm`, drome's user in no `kvm` group; area 1.15 closed, #252 closed.

### OQ-65 — Telling a model how to use a tool
*Opened by the owner 2026-11-09 (issue #253) from UC1's run (D27, D29, item 6).*
A model is offered each granted tool as its name and "(<class> tool)", with parameters
`{"type": "object"}` (`gateway.rs`, `tool_definitions`), on the Claude Code path too; a Tool's
manifest has no field to say more. So a task must explain how to call each tool, and code a model
runs in a sandbox has nothing to tell it how to read the node's inputs.
**Decided by the owner, 2026-11-09**: in the Tool's description, and in drome's own text.
Choices, the first recommended in each:
1. **The Tool's fields**: (a) `description` and `parameters` (a JSON Schema) in its manifest, and
   for an MCP Tool that declares neither, the server's own from `tools/list`; (b) the manifest's only.
2. **drome's text for a sandbox Tool**: (a) a fixed paragraph drome adds to its description: where
   the node's inputs are and how code reads them, and how it writes an output (OQ-67), with a small
   client drome puts in every sandbox; (b) left to a skill.
**Chosen by the owner, 2026-11-10**: 1a, 2a.
**Specified** 2026-11-10 as area 1.13, "Telling a model how to use a tool" (FS-640 to FS-645,
BS-621 to BS-625), moved into batch 2 at the owner's word. Settled at its writing: an MCP
server's descriptions read once at the apply, a Tool refused when they cannot be read. How code
writes an output (2a's last part) waits for OQ-67, in batch 3; specified 2026-11-11 as FS-676 in
area 2.6.
**Settled when** area 1.13 is built.
**Built** 2026-11-11 as area 1.13, in batch 2: tests PRs #263 and #265, build PR #264 (merged as
aa8f282, main's run 1601 green); area 1.13 closed on CI. The
output sentence follows in batch 3, with OQ-67.
The output sentence built 2026-11-11 as FS-676, in area 2.6 (build PR #267).

### OQ-70 — Which items of a corrected Dataset a reader is given
*Cited from this file alone: opened by the owner 2026-11-10 (issue #259) at the writing of area 5.21, where a
changed file imported again corrects the item at its path (FS-628).*
A correction is a new item naming the item it supersedes, and both stay in every later version
(FS-321); a job reading the Dataset is given every item, the superseded ones too. A model sees each
item's path and `supersedes` (FS-629) and can tell which is current, but nothing stops it reading
the old one, and a program node must filter by itself. It concerns every Dataset: imports, a job's
appends (`drome_append`'s `supersedes`) and UC6's corrected prices alike.
**The owner, 2026-11-14:** current items by default. A reader is given only the items that no
other item supersedes; an input may declare `items: all` to be given every item, the superseded
ones too, for an audit or a node that compares versions. Nothing is lost for lineage: superseded
items stay in every later version and in the store (FS-321). A model no longer resolves
corrections, and a program node no longer filters.
**Specified** 2026-11-14 in fixes-13 as FS-691 (area 5.21, BS-670), with FS-629 amended: the
schema's `input` gains `items`, `current` (the default) or `all`.
**Built** 2026-11-16 in fixes-13: tests PRs #291, #293 and #294, build PR #292 (merged as
17113e0; main's run 1672 green).
**Settled by** area 5.21's correction, closed with the batch 2026-11-16; #259 closed.

### OQ-72 — academia check judges any task
*Cited from this file alone: opened by the owner 2026-11-13 from UC1's second run
(run note, finding 5).*
`academia check` (FS-555, FS-579) has a weights artifact answer a request and judges the answer,
but only as examples 12 and 13 need: one drome Job manifest meeting `--expect` paths, or a repair
equal to its original, under a system prompt fixed to "The answer is one drome Job manifest".
drome-train-model tells every session to write its held-out cases as Checks running it, so a
model trained for any other task, such as UC1's OpenWrt assistant, has no held-out case and no
adoption comparison.
**The owner, 2026-11-13**: `academia check` must be open to whatever task the person needs; job
manifests were one example, not the end goal. UC1's run meanwhile judges its cases with a program
of its own in academia's image, and what it learns feeds this question.
Ways the owner sees, which may be combined:
1. **A program marks the outcome**: `academia check` answers the case and gives the answer to a
   program the person supplies, which exits 0, 1 or 2 as any Check.
2. **A person marks it**: the case's question and answer are presented as requests, and the
   session or the owner marks each correct or not.
3. **A model marks it**: `academia check` asks a Model for the assessment, within the labels of the
   weights it judges.
The session's note: layered, a program first, a model where the program answers undecided, a
person where the model is unsure or for a sample, as UC1's README planned ("deterministic checks
first and a judge after them"). Today a Check makes no request and calls no Model (it runs with no
network), and the weights' labels bind the answer, so a judge of private weights must be a model
the Policy allows for them; and a session marking answers would judge work it took part in.
**The owner, 2026-11-14**, at the review of UC1's second run (whose 8 cases took one Check each,
and so 16 units, each loading the weights, for one comparison of two versions):
- **One method per Check**, of the three above: a program, a person, or a model. They are not
  layered within a Check, but a Policy may name several Checks.
- **No default.** The skill (drome-train-model) tells the session the three options, and the
  session chooses. Asking a person can be demanding: the session asks the person to confirm
  before giving them that task, as for any task given to the person.
- **A person judging** gets every case of a comparison in one question, with both versions'
  answers side by side, not one question per case.
- **A model judging** stays under placement: a judge of private weights is a Model the Policy
  allows for them, and not the Model being judged.
- **One Check may run many cases** and report a result for each, in one unit with the weights
  loaded once. Adoption counts passes case by case, and the margin stays as it is.
**The owner, 2026-11-14**, at the readiness check of UC1's findings (one batch with #275 and
#277–#290):
- **The cases are a Dataset the Check reads.** A Check declared no inputs (area 7.2), so UC1 copied
  its program into each of its 8 Checks. The cases live in a Dataset labelled `evaluation-only`,
  which the Check reads; `academia check` answers every case with the weights loaded once, and the
  Check's method judges the answers.
- **A person-judged Check names who judges it**: the owner or the session.
- **A judge Model is called through drome's gateway**, under placement, though a Check has no
  network otherwise.
**Specified** 2026-11-14 in fixes-13 as area 7.9, "Checks that judge many cases" (FS-710 to
FS-716, BS-691 to BS-697), with FS-327 amended: a Check's `cases`, an `evaluation-only` Dataset, and
its `judge`, a Model or a person, in SCHEMA.yaml; `academia check --cases`.
**Built** 2026-11-16 in fixes-13: tests PRs #291, #293 and #294, build PR #292 (merged as
17113e0; main's run 1672 green); academia 0.6.0.
**Settled by** area 7.9, closed with the batch 2026-11-16.

### OQ-71 — Deleting a Dataset
*Opened by the owner 2026-11-10 (issue #258), at the review of area 5.21: before the examples and UC1 are run
again, every Dataset is made again (OQ-69), and drome had no way to delete one.*
A Dataset only gains items (FS-321), its versions never change (FS-319), and the tables that hold
them are insert-only; erasure (area 6.5) removes a principal's payloads, not a Dataset.
Choices, the first recommended in each:
1. **What a delete removes**: (a) the name and versions, the items' content erased unless the store
   holds the same bytes for something else, lineage keeping each digest marked deleted; (b) the
   name alone, every item kept; (c) everything, lineage included (against FS-62).
2. **When it is refused**: (a) while a job not finished reads or appends to it, or a Schedule not
   ended names it, naming each; (b) the delete cancels them; (c) running jobs keep their version,
   the erasure waiting for the last.
3. **Who, and where**: (a) the owner, from the CLI and the API; (b) the owner, also from the MCP
   server (`dataset_delete`); (c) whoever may import into it, everywhere.
**Decided by the owner, 2026-11-10**: 1a, 2a, 3b.
**Specified** the same day as area 5.22, "Deleting a Dataset" (FS-635 to FS-639, BS-617 to BS-620),
in batch 1 with areas 1.12, 5.21 and 7.8: a delete is a record, and the name starts a new
generation, since the tables are insert-only.
**Settled when** area 5.22 is built.
**Built** 2026-11-10 as area 5.22, in batch 1: tests PRs #260 and #261, build PR #262 (merged as
31f0332, main's run 1574 green); area 5.22 closed on CI, the owner choosing no example run.

### OQ-58 — One GPU image per vendor
*Split from OQ-55, layer 4, by the owner's decision 2026-11-05, when layers 1 to 3 became area 7.6.*
academia's image carries PyTorch for Intel GPUs alone (`xpu`), so it trains on homelab's Arc and
on the CPU, and refuses any other GPU kind (FS-554, FS-573). Pc's RX 6700 XT needs PyTorch for
AMD (ROCm, which does not list that card), and the desktop's GTX 1650 PyTorch for NVIDIA (CUDA,
where NVIDIA's container tooling injects the host's user libraries). One image per backend,
chosen by the host's GPU, packages that; area 7.6's labels and probe then check each image on each
host. Nothing here can test a second vendor until drome runs units on a host that has one.
**Tried on the desktop**, 2026-11-05, by the owner's "Desktop drome instance deployment" session
(branch `oq58/desktop`, bed86d4; test/examples/desktop-cuda there): a second drome in WSL 2 on the
desktop, its GPU the GTX 1650 (4 GiB, Turing), ran a CUDA build of academia (torch
2.15.0+cu132): `academia pretrain` made an 8.39M-parameter model from 5M tokens in 6 min 24 s,
and `academia train` tuned it with LoRA on 300 repair examples in 41 s, both on `cuda:0`, about
17,000 tokens a second, as homelab's Arc at that size. What it took, beyond area 7.6:
- WSL gives the GPU as one device, `/dev/dxg`, whose group drome refuses until a tmpfiles rule
  gives it `render`; and CUDA's driver library is the host's, in `/usr/lib/wsl/lib`, so a unit
  needs host folders bound in, which drome does not do (FS-335 gives device nodes only).
- Area 7.6's facts are wrong or null there: `/dev/dxg` is no DRM node, and the DRM node WSL has is
  Microsoft's virtual adapter (0x1414/0x008e). The facts that tell CUDA pairs apart are the
  driver's version and the device's compute capability, which only CUDA gives.
- academia's code is XPU's (`xpu:0`, kind `arc`, bfloat16), and Turing has no bfloat16; area 7.6's
  `build.py` labels and `academia probe` are XPU's too. The branch's CUDA variant labels itself
  `backend=cuda`, `userspace=cuda-runtime 13.2.86`, and its probe passed on the 1650.
- WSL stops the distro, drome with it, once no Windows process is attached: a WSL host needs a
  keep-alive started at logon.
Choices, the first recommended in each:
1. **How a CUDA unit gets the host's driver library**: (a) the owner lists host folders per GPU in
   `--host-resources` (`libraries`), bound read-only into a unit given that GPU; (b) drome applies
   a CDI spec (`nvidia-ctk cdi generate`) of devices and mounts; (c) the image carries a copy,
   tied to one driver.
2. **Which image a node runs on which GPU**: (a) one image per backend, `academia:<v>` and
   `academia:<v>-cuda`, the node naming the one for its `gpuKind`, area 7.6's labels saying each
   image's backend so a wrong pair is refused; (b) drome picks the image from the host's GPU.
3. **The facts of a CUDA GPU**: (a) reported by the image's probe and recorded with the pair (the
   driver's version, compute capability); (b) read by drome from `nvidia-smi` on the host; (c)
   none, the pair being the image and the owner's kind.
4. **academia's precision**: (a) bfloat16 where the GPU has it natively, else float32, recorded in
   the output; (b) float16 with a loss scaler where there is no bfloat16.
**Recommendation**: 1a to 4a: one field the owner already writes beside a GPU's devices (1a, CDI
when a host has NVIDIA's tooling); images named by the node and refused by their labels when wrong
(2a); facts only the GPU's own runtime knows, from the probe that already runs on it (3a, FS-586);
the precision the hardware has, for models that fit (4a).
**Settled when** area 7.7, "A GPU of another vendor: CUDA" (specified 2026-11-05, FS-602 to
FS-609, BS-585 to BS-596; a GPU with no facts probed again after each start, FS-606, proposed at
its writing), is built and its run on the desktop's GTX 1650 under WSL has probed academia's CUDA
image, refused its XPU image, and pretrained and fine-tuned a tiny model on `cuda:0`; issue
#245. ROCm, for Pc's RX 6700 XT, still waits on OQ-6.
**Decided by the owner**, 2026-11-05: "Yes, 1a to 4a". A GPU's `libraries` in `--host-resources`,
bound read-only into a unit given it; one academia image per backend, named by the node, refused
by area 7.6's labels when wrong; a CUDA GPU's facts reported by the image's probe and recorded
with the pair; bfloat16 where native, else float32. Specified as area 7.7 the same
day, tagged `specs-7.7-v1`, issue #245.
**Built** 2026-11-05 as area 7.7: tests PRs #246 and #248 (BS-595's learning rate, `specs-7.7-v2`,
found by the build), build PR #247 (merged as 5cf90d2), academia 0.4.0 and `academia:0.4.0-cuda`.
On the desktop's GTX 1650 under WSL, example 15 probed the CUDA image `passed` (driver 610.74,
capability 7.5), refused the XPU image `gpu-backend-mismatch` with no probe, and pretrained and
tuned a tiny model on `cuda:0` in `float32` (test/examples/15-cuda-desktop/runs/2026-11-05-first.md).
Area 7.7 closed in `test/GATE` (ARCHITECTURE.md, "As built in area 7.7"); issue #245 closed. ROCm
still waits on OQ-6; a logon task for WSL's keep-alive is the owner's.

### OQ-59 — A drome skill: training a model from a Claude Code session
*Cited from this file alone: opened 2026-11-05 by the owner: "let's add a skill for fine tuning
and creating models". No file has a gap it fills yet.*
drome trains and registers models: `academia train` fine-tunes a Model's weights with LoRA on a
Dataset of chat examples (area 7.4), `academia corpus` and `academia pretrain` learn a tokenizer
and a small model from a Dataset alone (area 7.5), and an effect node declaring `registers`
proposes the weights as a Model's next version, compared with the current one on the policy's
adoption cases before the owner answers (area 7.2). drome-add-model (area 5.10, OQ-30) declares a
Model a server already serves; nothing takes a session from "I want a model that does X" to a
version that does it. Examples 12 and 13 (test/examples/12-academia, test/examples/13-pretrain)
took what a fresh session would not know: held-out cases and their Checks written before
training, kept out of the training data, and set on the policy as adoption cases with a margin
(FS-327); a base's weights packed with `academia pack` and imported on drome's host; a node's
memory, `/work` at about three times the weights (FS-563), GPU kind and `maxRunSeconds` sized
before it runs, and the host's llama.cpp services stopped to free the memory training takes; a
corpus split into items pretrain need not hold whole (F37); a registration declaring
`contextWindow` and `price` (F38); and the owner's `allow` given only in the owner's words.
**One thing drome lacks**: a Dataset item is added only by `POST /v0/datasets/<name>/items` on
drome's socket, run with `curl` on drome's host in both examples; no MCP tool or CLI command adds
one.
Choices, the first recommended in each:
1. **What the skill covers**: (a) both ways of reaching a model, chosen by the person's task:
   fine-tuning a Model drome has (7.4), and pretraining a tiny one from a corpus a program writes
   (7.5), each ending in a registration; (b) fine-tuning alone, pretraining a later skill's; (c)
   two skills, one for each.
2. **Its name**: (a) `drome-train-model`; (b) `drome-fine-tune`, with (1c)'s
   `drome-create-model`; (c) `drome-academia`.
3. **How data reaches a Dataset**: (a) an MCP tool `import`, adding one item the session holds as
   text (a training example, a seed, a case), and a CLI command `drome dataset import <name>
   <file>...`, streaming files from drome's host, a packed base of many GB among them, which the
   owner runs; (b) the CLI command alone, the session giving the owner its line; (c) neither, the
   skill giving the owner the `curl` lines the examples used.
4. **Where the base's weights come from**: (a) the owner packs them on drome's host with
   `academia pack` from files already downloaded, and imports the tar (3); the skill gives the
   lines, and never handles a Hugging Face token, as drome-add-model never handles an API key; (b)
   a node of the job downloads them, which needs a Secret and network the unit does not have.
5. **How the result is judged**: (a) before anything trains, the session asks what the model
   must do, writes held-out cases with a mechanical Check each, checks none is in the training
   data, and sets them on the policy as the Model's adoption cases with a margin, shown to the
   person in words; (b) the Checks the project already has, if any.
6. **What a run takes**: (a) the session reads the host's GPUs from drome (area 7.6) and proposes
   `gpuKind`, memory, `/work` and `maxRunSeconds` from the base's size and the measured rates
   (OQ-53, OQ-56), says what must be freed on the host and that the owner frees it, and applies
   nothing a host cannot give (FS-336); (b) the person gives every resource.
7. **The registration**: (a) every registration declares `contextWindow` and `price`; the session
   follows the comparison to drome's question, shows both versions' scores, and answers it only
   with the owner's own answer, as drome-create-job relays a question; (b) the owner answers
   with `drome response` alone.
8. **How it is shown working**: (a) as areas 5.10, 5.17 and 5.18: drome serves it beside the other
   three (`skills`, `skill://`, `drome skill get`); the suite checks what the file can show (a
   valid Agent Skill, a heading "What this skill uses" naming only tools and commands this drome
   has); the area closes after a run under test/examples/ in which a session with the skill
   fine-tunes a Model from a task in plain words to an allowed version, and, with 1a, pretrains a
   tiny one to a registration; (b) the suite alone.
**Recommendation**: 1a to 8a. Whether a task wants a fine-tune or a model from scratch is the
first question a session must help answer, so one skill holds both (1a); data and weights must
reach drome without `curl` on its socket, small items from the session and large files from the
host (3a, 4a); a model is worth registering only against cases it never trained on (5a); the
examples' runs failed first on resources and registration fields (F32, F35, F38), so the session
sizes and declares them (6a, 7a). 8a is what closed 5.10, 5.17 and 5.18.
**Not asked**: methods beyond LoRA and shapes beyond Llama's (OQ-57); GPUs of other vendors
(OQ-58); training again on a Schedule, which drome-schedule-job does once a training job exists.
**Waited on** fixes-12, merged 2026-11-05 as 8bcc104: #236 (the attempt an answered registration
starts registers again, F36, F40), and #238 and #239 (`academia pretrain`'s `--vocab` and
`--separator`).
**Decided by the owner**, 2026-11-05, in the "Model fine-tuning skill" session: "Yes, 1a to 8a".
One skill, `drome-train-model`, for fine-tuning and pretraining; an MCP tool `import` and a CLI
command `drome dataset import`; the base packed by the owner on drome's host; held-out cases set
as adoption cases before anything trains; resources sized from the host's GPUs; registrations
with `contextWindow` and `price`, allowed only in the owner's words; shown working as areas 5.10,
5.17 and 5.18 were. To be specified as an area once fixes-12 has merged. Choice 3a was taken ahead by the owner the
same day and specified as area 5.19 (FS-591 to FS-594, BS-573 to BS-576), built with fixes-12;
the skill's area uses it. Area 5.19 built with fixes-12 (PR #242, 8bcc104),
closed in `test/GATE` the same day.
**Settled by** area 5.20, "A skill for training a model", specified 2026-11-05 (FS-595 to FS-601,
BS-577 to BS-584), with the tool `hosts` and `drome hosts` added by the owner at its writing (6a),
once built and its run under test/examples/ has fine-tuned a Model from a task in plain words to an
allowed version, and pretrained a tiny model to a registration, with the skill. Approved by the
owner the same day, tagged `specs-5.20-v1`; issue #244.
**Built** 2026-11-05 as area 5.20, with area 7.7: tests PRs #246 and #248, build PR #247 (merged
as 5cf90d2). On homelab, example 16 showed the skill followed from a task in plain words: a
fine-tune of Qwen3.5-4B passing 10 of 10 held-out Checks against its base's 0, allowed by the owner
as `qwen35-4b-jobs` v2, and a tiny model pretrained from a corpus a program wrote, registered and
allowed as `manifest-tiny` v1 (test/examples/16-train-model/runs/2026-11-05-first.md). Area 5.20
closed in `test/GATE` (ARCHITECTURE.md, "As built in area 5.20"); issue #244 closed.

### OQ-56 — academia pretrain: training tiny models from scratch
*Cited from this file alone: opened by the owner 2026-11-04, "investigate the possibility of a new
tool called Genesis that creates tiny models from scratch"; no file has a gap it fills yet.*
academia (area 7.4) fine-tunes a model someone else pretrained. `academia pretrain` would
pretrain one: a tokenizer and a small model, both learned from a Dataset alone, so every token the
model ever saw is a labelled Dataset version with its lineage in drome, which no downloaded base
model can claim.
Measured on homelab's Arc iGPU on 2026-11-04, in academia:0.1.1, Llama-shaped models with bf16
autocast, sequence 512, batch 16: 7.2M parameters trained at 16,700 tokens/s in 2.1 GiB, 31.5M at
5,900 in 4.4 GiB, 91.2M at 2,400 in 9.0 GiB (0.7 to 1.3 TFLOPS achieved, against 3.3 to 4.5 for a
bare matrix multiply). At about 20 tokens per parameter, the usual compute-optimal amount, that is
about 2.5 hours for 7M, 30 hours for 31M and 9 days for 91M. Memory never binds, so a run does not
crowd the llama.cpp services (OQ-53). Two findings bound the rest: the corpus is harder than the
compute, since generating 144M tokens with a local model at desktop's measured 63.5 tokens/s takes
about 26 days; and for most tasks, academia fine-tuning a pretrained small model will beat a
from-scratch model of this size, which learns English only from its own corpus. Where pretraining can
win is a narrow, formal language (manifests, logs, tool traces), as a model small enough to run on
a CPU in milliseconds. Level Zero failed when a second model was loaded in the same process, so a
run holds one model per process.
**Decided by the owner**, 2026-11-04: no new tool and no name of its own. Pretraining is a mode of
academia, `academia pretrain`, in academia's image, whose lock already holds what it needs
(`tokenizers` trains the tokenizer). It emits a weights artifact (area 7.4) that academia's Check
scores and area 7.2's registration proposes. Fine-tuning it is a second job (decided by the owner
the same day): once registered, the model is a Model version that `academia train` reads as its
`{model: <ref>}` input (FS-546), as it reads any base, so drome needs no way to pass weights
between two nodes of one job, where a node's output arrives with no mark that it is weights.
Set aside: an image of its own, `genesis:<version>`, on academia's base layer, and a
program under `tools/` run by hand. A separate image becomes worth having only if pretraining
comes to need a base or hardware fine-tuning does not, or libraries a slimmed academia image
would drop.
**Decided by the owner**, 2026-11-04, choices 1 to 4:
1. **What it trains**: 1a for now, evolving to 1c later. Area 7.5 trains a decoder in Llama's
   shape with a BPE tokenizer trained on the same Dataset, which llama.cpp converts and serves like
   any Model and academia fine-tunes; any architecture Transformers has (1c) is held in OQ-57.
   Not taken: 1b, (1a) plus encoders in BERT's shape for classifying.
2. **How big**: 2c, no cap in academia. A model's size is fixed by its shape before training
   starts, an option of `academia pretrain`, and how long it trains is another; both are bounded
   by the node's declared memory and `maxRunSeconds` alone (area 7.3), with drome rejecting a
   node no host can give its memory (FS-336) and stopping one that exceeds it (FS-340).
   Homelab's memory does not bind (about 17 GiB estimated for 200M, of 93 GiB shared); its time
   does (about 6 weeks for 200M at 20 tokens per parameter). Since an attempt that reaches its
   `maxRunSeconds` ends `budget` and blocks its node (FS-339), a run's limit covers the whole run,
   and its checkpoint resumes it only after a `transient` end. Not taken: 2a, up to about 30M; 2b,
   up to about 100M.
3. **Where its corpus comes from**: 3a for now, evolving to 3c later. Area 7.5's corpus is a
   Dataset written by a program node, from a grammar or a schema such as `specs/SCHEMA.yaml`:
   cheap, as large as wanted, and labelled from birth. Text a model writes in a job, as
   TinyStories did with GPT-4 (3c), is a later area's, once the models here write fast enough
   (above). Not taken: 3b, a public corpus downloaded once on the owner's approval.
4. **How it is shown working**: 4a. One narrow task with a mechanical Check, named by the owner,
   and a run under test/examples/ in which a job trains the model from a Dataset and the Check
   scores it against academia's fine-tune of a pretrained small model on the same task, the tiny
   model earning its place by matching it at a fraction of the size and latency. Not taken: 4b,
   the suite alone with a training stand-in.
Recommended when the question was opened: 1a to 4a; the owner took 2c over 2a once a size was
seen to be bounded by a node's memory and run time already.
**The first task, named by the owner** the same day: **repairing a manifest**. The model is given
a Job manifest that fails validation against `specs/SCHEMA.yaml` with the validator's error, and
answers with the manifest fixed: formal in and formal out, so it needs no English, which a model
learnt from its own corpus alone cannot have. A program makes its corpus without end (3a) by
breaking valid manifests in known ways, and a Check scores an answer mechanically: valid now, and
still the same job. Weighed and not taken: completing a manifest from its start (no way to ask it
anything), and a request in plain words to a manifest, academia's 7.4 task, which matches the tiny
model against a pretrained one on English, where the pretrained one is strongest. What area 7.5
specifies for it: how a manifest is broken, what "the same job" is for the Check (a Check mode
of academia's beside its manifest one, which judges a request's manifest alone), and which
pretrained small model academia fine-tunes on the same repairs for 4a's comparison.
**Not asked yet**: whether a llama.cpp conversion keeps a tokenizer trained here token for token
(tiny-llama's tokenizer, trained by test/fixtures/tiny_llama.py, already converts and serves);
Pc's RX 6700 XT as a faster host, which waits on OQ-6.
**Specified** 2026-11-04 as area 7.5 (FS-567 to FS-580, BS-542 to BS-559), reviewed requirement
by requirement and approved by the owner the same day, tagged `specs-7.5-v1`; issue #230. The
owner then folded in academia's image stored as zstd layers under 3 GiB (FS-581, FS-582,
BS-560), tagged `specs-7.5-v2`.
**Settled by** area 7.5, "Pretraining a model: academia pretrain", which widens area 7.4's academia beyond LoRA from a Model's weights and adds a Dataset
item of plain text beside the training example; built, and shown by its run under test/examples/;
or by the owner deciding pretraining is not worth building, which is also an answer.
**Built** 2026-11-05: tests PR #231, test fixes #232 and #234, build PR #235 (with bug #233), all
merged 2026-11-04. Example 13 pretrained `repair-tiny` (8.39M parameters, 140M tokens of
manifests, 5 h 18 min on homelab's Arc) and fine-tuned it with LoRA: 0 of 10 held-out repair
Checks, against 6 for Qwen3.5-4B fine-tuned on the same examples and 9 for its base; neither was
adopted (test/examples/13-pretrain/runs/2026-11-04-first.md, F37 to F43). The owner closed the
area on that run, 2026-11-05. Area 7.5 in `test/GATE` (ARCHITECTURE.md, "As built in area 7.5");
issue #230 closed.

### OQ-55 — A GPU image and the host's driver
*Opened 2026-11-02 by the owner, when area 7.4's academia image was rebuilt with Intel GPU user
space newer than the Arc probe's: "drome will run in a variety of servers, how can we make sure
the drivers will match our code".*
A GPU's driver comes in two halves. The kernel driver is the host's (homelab's Intel `xe` or
`i915`, which comes with its Linux). The user-space half is in the image: academia:0.1.0 holds
Level Zero 1.32.0 and Intel's compute runtime 26.35, where the probe that trained on homelab's Arc
held 1.27 and 26.05 (PR #216). Each user-space release supports a range of kernel drivers and GPU
generations, so an image and a host built apart can fail together on a server neither was tried
on. drome knows neither half: a GPU is a kind the owner names (FS-336, area 7.3), and nothing
records which driver an image needs or a host has. NVIDIA's container tooling sidesteps half of it
by injecting the host's own user libraries; Intel's and AMD's do not.
Layers, each a choice, the first three recommended together:
1. **The image says what it needs**: labels set when it is built, naming its GPU backend (`xpu`,
   `cuda`, `rocm`), its user-space versions, and the oldest kernel driver they support; academia's
   `contents.txt` already lists most of it.
2. **The host says what it has**: for each declared GPU, drome reads its kernel driver, that
   driver's version and the device's model from sysfs, and shows them in `/v0/hosts` beside the
   kind.
3. **Proof on first use, remembered**: the first time an image runs a GPU on a host with a given
   kernel driver, drome runs a short probe in a unit (the backend sees the device and computes on
   it, area 7.4's Arc check made routine) and records the result for that pair of image and
   driver. A pair that failed is refused at admission, naming both, as FS-336 refuses a GPU no host
   has; a new host or a driver update brings a new probe, not a failed run.
4. **One image per backend**, chosen by the host's GPU, with NVIDIA's injected libraries where they
   exist. This packages rather than checks: two builds of one backend can still disagree with one
   host, so it needs 3 as well.
**Recommendation**: 1, 2 and 3 now in design, 4 when drome first meets a second GPU vendor. Version
ranges in 1 and 2 are claims; only 3 proves a pair, and 1 and 2 make its refusals name the cause.
With one vendor (homelab's Arc), 4 would build and keep images for hardware nothing here can test.
**Not asked here**: which GPUs a host has (the owner declares them, area 7.3); Pc's RX 6700 XT, which
waits on OQ-6.
**Settled when** drome first runs units on a host whose GPU driver differs from homelab's, or
before, if the owner chooses; until then area 7.4's example run on homelab, with academia:0.1.0,
is that host's proof, done by hand.
**Decided** by the owner, 2026-11-05, after example 13: layers 1, 2 and 3, now, folded into the
fixes-12 batch; layer 4 moved to OQ-58, to settle when drome meets a second GPU vendor, which also
waits on OQ-6 (units on other hosts, for Pc's RX 6700 XT). Five points put the same day and approved: academia's
labels `org.drome.gpu.backend`, `org.drome.gpu.userspace` and `org.drome.gpu.probe`, the probe
the image's own (`academia probe`); the facts read from sysfs (driver, kernel release, PCI vendor
and device); a probe before the first attempt of a pair, in a unit given the GPU, 120 s by
default, remembered for the image's digest and the facts; a test seam giving a stand-in GPU its
facts in CI; the real probe shown on homelab. Specified as area 7.6 (FS-584 to FS-590, BS-565 to
BS-572), issue #240. Approved by the owner the same day.
**Built** 2026-11-05 with fixes-12: tests PRs #241 and #243, build PR #242 (merged as 8bcc104),
academia 0.3.0 carrying the labels and `academia probe`. On homelab's Arc, example 14 showed the
facts (`i915`, `6.8.0-147-generic`, `0x8086:0x7d55`) and a probe `passed` in 2.7 s before the
first attempt, and none for the second (test/examples/14-gpu-probe/runs/2026-11-05-first.md).
Area 7.6 closed in `test/GATE` (ARCHITECTURE.md, "As built in fixes-12, area 5.19 and area
7.6"); issue #240 closed. Layer 4 stays open as OQ-58.

### OQ-54 — A host drome shares with other tools
*Opened 2026-11-02 by the owner, after PR #216's CI flaked twice on drome-ci-2 while Pc was busy
with other work: "in production drome may find similar situation sharing compute with other
tools".*
drome assumes the resources it hands out are its own. Area 7.3's ledger counts only drome's
units: `--host-resources` declares the host's `cpus`, `memoryMiB` and GPUs, the CPUs and memory
detected when omitted, and drome trusts the declaration ("What the host offers"). A host busy
with other programs therefore looks free. Run-time limits are on the wall clock (FS-339, decided
2026-09-21 because "the same program under the same limit would fail the same way"), and so are
waits and deadlines, so time another program takes from the CPU is spent from the attempt's
limit. homelab is already such a host: its llama.cpp services share the 96 GB with the Arc GPU,
leaving about 41 GiB free with all four loaded (OQ-53), and area 7.4's training runs beside
them.
Choices, the first recommended in each:
1. **What drome takes from the host**: (a) what the owner declares, as today, with this said in
   ARCHITECTURE: on a shared host the owner declares `cpus` and `memoryMiB` below the machine's,
   leaving the rest to the other tools, and drome reads nothing else; (b) (a), and before an
   attempt starts drome also checks the machine's available memory (`MemAvailable`), and waits,
   recorded as waiting on the host, while the machine has less than the attempt's memory, even
   when the ledger has it; (c) drome measures the host's load and shrinks what it offers as the
   load grows.
2. **A run-time limit spent under contention**: (a) the limit stays on the wall clock, a cap the
   job's owner can rely on, and an attempt stopped at it records the host's load over its run
   beside class `budget`, so the person the node asks sees whether the program or the host was
   slow; (b) (a), without the load; (c) the limit counts the unit's CPU time, not the wall clock,
   so contention never spends it, but a program blocked on I/O or a GPU could then outrun any
   bound a person sets.
3. **A GPU another tool also uses**: (a) a GPU in `--host-resources` is drome's while a unit
   holds it, and keeping other tools off it is the owner's, as with memory in 1a; (b) before an
   attempt starts drome checks that no process outside its units holds the device open, and
   waits while one does.
4. **Disk others leave behind**: drome declares and counts no disk, and what else runs on the
   host can fill it. On 2026-11-03 CI's job on PR #220 was cancelled at the runner's one-hour
   limit in the middle of BS-518 (16 GiB through the store), so the scenario's cleanup never ran
   and 17 GiB of its state stayed in `/tmp`, leaving the next runs short; drome's own unpacks had
   leaked 34 GiB the same way until issue #219. (a) Keeping the disk clear is the owner's, as
   memory is in 1a: CI clears stale test state (`/tmp/drome-bs-*`) before each run, as it already
   sweeps units left behind (`tools/ci/drome-runc-sweep.sh`), and drome checks nothing; (b) (a),
   and drome also checks the free space on its state directory before an attempt starts, and
   waits, recorded as waiting on the host, while it is below a floor the owner sets.
**Recommendation**: 1a, 2a, 3a, 4a. The owner already sizes what drome may use, and a declaration
drome trusts keeps every scenario deterministic, while a reading of the machine changes from one
second to the next. 1b is the one measurement worth adding if training beside the llama.cpp
services on homelab runs short of memory. Recording the load (2a) costs little, and it answers
the person who is asked why a node ran out of time. 4a clears the leftovers where they are made;
4b is worth adding with the scratch space a unit's real model needs (area 7.4), once drome writes
large files outside its store.
**Not asked here**: tests that assume a speed or compare times against a stepped clock, which is
OQ-17's; whether CI shares its machine (drome-ci-2 on Pc), which code/PLAN.md's runner switching
covers; placement across hosts (OQ-6).
**Settled when** the owner decides 1 to 4; any choice other than 1a, 3a and 4a alone becomes specs
in area 7.3's section, with a scenario on a host loaded from outside drome. 4a is a change to CI
(`.gitea/workflows/linux.yaml`), in the next fixes batch.
**Decided by the owner**, 2026-11-03, every recommendation taken: 1a, 2a, 3a and 4a. On a shared host
the owner declares `cpus` and `memoryMiB` below the machine's and keeps other tools off drome's GPUs;
drome reads nothing else (ARCHITECTURE.md, 7.3, "What the host offers"). A run-time limit stays on the
wall clock, and an attempt stopped at it records the host's CPU use over its run (FS-561, area
7.3). CI clears stale test state before each run. All three made in fixes-9 (ARCHITECTURE.md,
"drome's API, for fixes-9").

### OQ-53 — academia: a drome tool that fine-tunes local models
*Opened 2026-11-02 by the owner: "we will work in a new drome tool called "academia" which will
be used to fine-tune local models".*
The intent has always planned for training: UC1 delivers "a fine-tuned model" built from datasets
drome assembles, UC2 trains inside its research loop, and ALT-1, "Training models", has kept data
"assembled into a Dataset, with its labels, for a fine-tuning job", adding that "drome never
decides to train a model on its own". drome has the parts around it but not the training itself.
It has Datasets that grow, with labels (area 7.1), objects a job produces (7.2), units granted a
GPU (7.3, homelab's Arc iGPU declared as kind `arc`), and adding a Model (5.10). Nothing in drome
trains a model, and only the MCP form of a tool is written (OQ-8).
Choices, the first recommended in each:
1. **What academia is**: (a) a drome `Tool` of class `acts`, in the program form OQ-8 waits
   for, run in a unit drome fences and granted to a node of a training job, so a training run is
   an effect with an intent record, a budget and lineage like any other; (b) a client skill, like
   drome-add-model, that has a session drive a training program outside drome; (c) a program of
   its own under `tools/`, run by hand, its model added with drome-add-model afterwards; (d),
   added after reading areas 7.1 to 7.3: an image a program node runs, with the image of the
   Check that scores what it trains, inside a job like any other. Training is then a derivation,
   retried and resumed from its checkpoint (FS-113), given its GPU, memory and run time (7.3);
   the one act is the registration that follows, gated by the owner (7.2). An agent that should
   choose how to train adds such a node with `grows` (FS-229). (a) would make a computation an act,
   run at most once and never retried, and would need OQ-8's program tools and resources for a
   tool call besides.
2. **What it trains**: (a) LoRA supervised fine-tuning, QLoRA where memory requires it, the
   adapter merged into the base model; (b) (a), plus preference training (DPO) from labelled
   pairs; (c) full fine-tuning.
3. **Where its data comes from**: (a) a declared Dataset (area 7.1), read at one version as the
   node's input, its labels holding as for any reader, so private content trains only a model
   held as private; (b) a file in the project, a Dataset left for later.
4. **What it produces**: (a) a merged GGUF artifact in the store (area 7.2), with lineage to
   the base model, the Dataset's version and the hyperparameters, proposed as a new Model the
   owner approves (area 7.2's registration) and so served by llama.cpp or Ollama like any other;
   (b) the LoRA adapter alone, served on top of its base (`llama-server --lora`).
5. **Where it trains**: (a) homelab, the one host whose GPU drome already fences into a unit (the
   Arc iGPU through PyTorch's XPU backend, with 96 GB of RAM shared with it); small models first,
   slow but inside the fence; (b) Pc's RX 6700 XT (12 GB), the fastest card here, which
   needs work first: ROCm does not officially support its `gfx1031`, Ollama drives it through
   Vulkan, and WSL there has `gpuSupport=false`; (c) desktop's GTX 1650 (4 GB), with the easiest
   tooling (CUDA) but only models around 1B, and no drome unit can reach it, since PLAN.md turned
   WSL2 down on desktop.
6. **How it is shown working**: (a) a first target small enough to train in an hour on (5),
   one narrow task with a Check, and a run under test/examples/ in which a job trains it from a
   Dataset, the owner approves the new Model, and the same Check scores it above its base model;
   (b) the suite alone, with a training stand-in.
**Recommendation**: 1a to 6a. ALT-1 makes training a job drome runs and never starts on its own,
so academia belongs inside the fence, where its cost, its data's labels and the model's lineage
are recorded (1a, 3a, 4a). LoRA is the only method these GPUs can carry (2a). homelab is where a
unit can hold a GPU today (5a). A fine-tuned model is only worth having if it beats its base on
something measured (6a).
**Not asked yet**: which base model and task come first (the owner's choice once 1 to 6 are
decided); a Schedule retraining when a Dataset grows or a metric falls (OQ-11, ALT-1's "falls
below its recent best"); Pc as a second host for units (OQ-6).
**Decided by the owner**, 2026-11-02: 1d (first 1a, changed once 7.1 to 7.3 were read), 2a to
4a; then, after discussing 5 and 6 together, 5a and
6a with its task named: academia trains on homelab, inside the fence, a small base model (around
1B to 4B, plain LoRA in the shared memory, QLoRA unneeded) to write a valid drome Job manifest
from a request in plain words. The Check is mechanical: the manifest validates against
`specs/SCHEMA.yaml` ("and applies" became, at the review, the facts each request requires,
since a Check of weights runs offline). Its Dataset is drawn from test/examples/ and drome-create-job's
runs. The model trained must pass that Check more often than its base. Pc's RX 6700 XT was set
aside until it can host units (OQ-6), since it needs a Linux with the card visible and ROCm
unsupported for `gfx1031`. A training run competes on homelab with the llama.cpp services for
the shared memory (about 41 GiB free with all four loaded), which the area must account for.
**Reviewed with the owner**, 2026-11-02, requirement by requirement, which added FS-556 to
FS-559 (a Model input refused on an agent node or when its weights are not stored; a model
with no chat template refused by `academia pack`; a complaint about a Dataset item asks a
person), the GGUF type kept from base to trained model, an over-long example refused, a
checkpoint of other settings discarded, the CPU only when asked for, and expectations in each
manifest Check.
**Settled by** area 7.4, "Training a model: academia", specified 2026-11-02 (FS-546 to
FS-559, BS-514 to BS-530), once built and its run under test/examples/ has trained a small
model on homelab's Arc GPU, had it allowed by the owner, and scored it above its base on the
held-out manifest Checks; that run also picks the base model. Issue to open with the specs'
push.
**Built** 2026-11-04: tests PR #216, build PR #220 (merged 2026-11-03), and the fixes the example
run needed: fixes-9 (scratch space, #224), fixes-10 (a Check's `/work`, thinking off, #226) and
fixes-11 (academia's `/work` and system message, #229). Example 12 trained Qwen3.5-4B on homelab's
Arc in 19 min; drome scored it 5 of 10 held-out manifest Checks against the base's 0, and the
owner allowed it as `qwen35-4b-academia` v2 (test/examples/12-academia/runs/2026-11-04-first.md).
Area 7.4 closed in `test/GATE` on main's green run, d62e73b (ARCHITECTURE.md, "As built in area
7.4"); issue #215 closed.

### OQ-52 — A drome skill: scheduling a job from a Claude Code session
*Opened 2026-11-02 by the owner: "create skill for schedules". OQ-49 left a Schedule from the
same skill to a later skill.*
drome-create-job makes and runs one job; a person who wants it every Monday must write the
Schedule by hand. Example 05 (test/examples/05-recurring) took what a fresh session would not
know: a cron with a time zone, never implied (FS-290); `overlap` and `missed` and their defaults
(FS-291, FS-292); a cap per period beside each job's own budget (FS-294); that a time trigger
cannot be fired by hand (`not-manual`, FS-482); that a cancelled Schedule's name is used once
(FS-484); and that the Schedule's job must hold a budget at registration (FS-489). Every
operation the skill needs exists on MCP (area 5.12); nothing in drome is missing.
Choices, the first recommended in each:
1. **What the skill makes**: (a) one Schedule, time or manual, around one job, and the
   operations on Schedules the person asks for by name (follow, fire, suspend, resume, cancel);
   (b) a Schedule only, its operations left to the person; (c) a Schedule offered from
   drome-create-job itself, no new skill.
2. **Its name**: (a) `drome-schedule-job`; (b) `drome-create-schedule`, beside
   `drome-create-job`; (c) `drome-schedule`.
3. **Where its job comes from**: (a) a job file under `drome/jobs/` that has already run once
   to an outcome the person accepted; with none, the session makes and runs it first with
   drome-create-job, so no job runs unwatched before it has run watched; (b) written fresh inside
   the Schedule; (c) either, the person choosing.
4. **The time**: (a) the person says it in words; the session writes `cron` and an IANA
   `timeZone`, the person's own zone asked, never assumed, and says the trigger back in words
   with the next three due times before anything is applied; (b) the person gives the cron.
5. **What it may spend**: (a) the session shows each job's `costCapUsd`, how many firings fall
   in a period, and the period cap (`budget.perPeriodUsd`, `periodSeconds`), proposing a cap that
   fits the firings it expects and no more; `overlap` and `missed` are written only where the
   person wants other than `skip` and run-latest-within-24-hours, each with a comment; (b) every
   field spelled out.
6. **Before and after it is applied**: (a) as drome-create-job: the file at
   `drome/schedules/<name>.yaml`, shown with its trigger in words, its spend and its outside
   Models, applied only on the person's yes; then the session follows the Schedule with `view`,
   `after` and `wait` until its first firing, and follows that firing's job to its outcome as
   drome-create-job does, relaying questions and messages with the person's words alone; a
   manual Schedule is fired once, on the person's yes; (b) applied and left.
7. **Ending it**: (a) `cancel` with `schedule` only on the person's explicit yes, after telling
   them it ends the Schedule for good, its name not used again (FS-484), and that a running job
   runs on; `suspend` offered as the pause that can be undone; (b) cancel on request, no warning.
8. **How it is shown working**: (a) as areas 5.10 and 5.17: drome serves it beside the other
   two skills (`skills`, `skill://`, `drome skill get`); the suite checks what the file can show
   (a valid Agent Skill, a heading "What this skill uses" naming only tools and commands this
   drome has); the area closes only after a run under test/examples/ in which a session with the
   skill schedules a job from a time in plain words, follows its first firing to an outcome,
   suspends and resumes it, and cancels it; (b) the suite alone.
**Recommendation**: 1a to 8a. Someone who sets up standing work will also want to pause or end it
from the same place (1a); a Schedule spends when nobody watches (FS-294), so its job should first
have run while someone did (3a), and its time and spend should be said back in words a person can
check (4a, 5a); the first firing is where a wrong cron or zone shows, so it is watched (6a); and
cancel cannot be undone (7a). 8a is what closed 5.10 and 5.17.
**Not asked**: event triggers (OQ-11); a Schedule naming a Template, which drome allows (FS-398)
but no example uses; a Schedule's approval, which binds only one declared by the scheduling agent
(FS-295), while the session applies as the owner.
**Decided by the owner**, 2026-11-02, as recommended: 1a to 8a.
**Settled by** area 5.18, "A skill for scheduling a job", specified 2026-11-02 (FS-542 to FS-545,
BS-509 to BS-513), once built and its run under test/examples/ has scheduled a job with the skill,
followed its first firing, suspended and resumed it, and cancelled it. Issue #214.
**Built** 2026-11-02: tests PR #212, build PR #213, merged as fd1186d; its run
`test/examples/11-schedule-job/runs/2026-11-02-home-server-tips.md` (ARCHITECTURE.md, "As built
in area 5.18").

### OQ-51 — Claude Code as a model's wire
*Opened 2026-10-30 by the owner: "study the
possibility of adding Claude Code as a model, calling it from command line", then, after a
prototype was tested with drome, "potentially we could evolve shim+stub to be an adapter".*
drome's gateway speaks OpenAI chat completions, and "other wire formats are adapters", each its
own decision (ARCHITECTURE.md, "Models: the gateway speaks OpenAI chat completions"). Claude Code
run headless (`claude -p`) is one: it reaches Claude on the owner's subscription, not per token,
though it runs Claude Code's whole agent loop, not one model call. A prototype outside drome,
`tools/python/claude_shim/`, serves OpenAI chat completions by running `claude -p` once per
request. Claude Code's own tools are off, and the request's system messages replace its system
prompt. The history goes in as a transcript in one prompt. The request's tools are offered
through a stub MCP server that lists them and runs none; when Claude calls one, the shim stops
claude and answers `tool_calls`, so drome runs the call.
Tried on 2026-10-30 as the Model `claude-haiku-shim-desktop` (on the desktop, reached from
homelab through an SSH tunnel, approved by the owner): the hello job `jdf865e8d09e4` was
accepted in 5.2 s. In the agora job `jff3120cebc2f`, haiku and `gemma4-12b-pc` agreed on a name.
Haiku called `drome_post` and `drome_wait` with its own tool calling, through 5 requests, and
none was repeated. Measured against drome's rules, the prototype breaks four of them:
- **FS-62.** The model does not receive what drome sends. Claude Code adds about 850 tokens of
  its own, and in the hello job haiku named the shim's host: "a Windows environment with access
  to your primary working directory".
- **FS-252.** Run by drome, `claude` would make connections that are not drome's recorded calls.
- **Area 1.7 (OQ-29).** Claude Code tells the model who it is ("running as a Claude Code agent").
- **The history is text.** It is not structured turns. With a first wording, Claude repeated a
  tool call it had already made, and posted twice; a second wording, calling earlier calls done,
  held in 6 runs of 6.
Each request also starts Claude Code anew: 2 to 6 s.
Choices, the first recommended in each:
1. **Where it runs**: (a) in drome: the gateway runs `claude -p` itself for a Model whose
   `endpoint` names the scheme `claude-code:` (as a Tool's `mcp://` names its wire), with the
   stub served by drome's own binary; (b) a program drome ships and starts, still speaking
   OpenAI to the gateway; (c) not in drome: the shim stays a tool in `tools/python/`, and this
   question closes.
2. **What reaches Anthropic**: (a) `claude`'s own requests go through the gateway: its
   `ANTHROPIC_BASE_URL` points at a pass-through the gateway records and forwards, so FS-62 and
   FS-252 hold for the request Claude actually receives. Before it is specified, a measurement
   must show that the subscription's login works through such a base URL; (b) the gateway
   records the command, its flags, Claude Code's version and the prompt, and a Model on this
   wire is admitted only with `outside: true`, its requests recorded as not rebuildable; (c) as
   the prototype, recorded only at the shim.
3. **What Claude Code adds**: (a) the gateway runs `claude` with an empty home and working folder
   and a fixed environment, so it learns nothing of drome's host. The measurement of 2a shows
   what it still adds, and the area names it; (b) left as Claude Code makes it.
4. **The login**: (a) the Model's `credential` names a Secret holding a token from
   `claude setup-token`, given to that process alone as `CLAUDE_CODE_OAUTH_TOKEN`, never to a
   model (FS-56, FS-302); (b) the login of drome's Unix user.
5. **The history**: (a) a transcript as the prototype's, its wording in the area, with earlier
   calls marked done; (b) structured turns through `--input-format stream-json` or a session
   written for `--resume`, if a measurement shows Claude Code accepts them; (c) both, (b) where it
   works.
6. **Tool calls**: (a) relayed as the prototype does: the stub lists the request's tools, the
   gateway ends `claude` at the first message with a tool call and reads every call in it;
   (b) none, the Model declared `toolCalls: false` (FS-510).
7. **Claude Code's version**: (a) the Model names the version it was measured on, and the gateway
   refuses a request when the installed `claude` reports another, recorded `policy`; (b) recorded
   on each request, not checked.
8. **Spend**: (a) tokens counted from what `claude` reports and priced from the Model's `price`
   (FS-108), 0 for a subscription; the cost Claude Code reports, at list price, recorded beside
   it; (b) priced at list price.
9. **Errors**: (a) the prototype's mapping: a usage or rate limit is `transient` (FS-92), "not
   logged in" `policy`, "prompt is too long" a request too long (FS-76); Claude Code reports an
   error as `"subtype": "success"` with `"is_error": true`, so `is_error` decides.
10. **How it is shown working**: (a) the suite, with a fake `claude` in `test/doubles/` beside the
    test model, and a run under `test/examples/` repeating the agora job; (b) the suite alone.
**Recommendation**: 1a to 10a. In drome, the adapter is held to drome's rules (1a); the
prototype's one real gap is what Anthropic receives, so that is measured first, and if it fails,
2b is the fallback (2a). The subscription's login is a secret like any other (4a). Relaying calls
kept every action in drome's fence in the agora job (6a). A harness that changes under drome
must not change unnoticed (7a).
**Not asked**: Claude Code as a node's harness, running its own tools in a unit (ALTERNATIVE-4);
the session's model serving a node (OQ-50). Whether Anthropic's terms allow a subscription to
serve drome is the owner's to check before relying on it.
**Measured** 2026-10-31, Claude Code 2.1.316 on the desktop, through a recording pass-through at
`ANTHROPIC_BASE_URL`: the owner's subscription login works through it (2a holds). With a clean
environment Claude Code still adds the account's email, an environment block (working folder,
platform, OS version, date, model and cutoff), its own identity line and a billing line, and puts
a device id and the account's id in the request's metadata; from the desktop app's environment it
also made a second, unasked request. A token from `claude setup-token`, with an empty home, was
refused by Anthropic through the pass-through, twice; not measured further.
**Decided by the owner**, 2026-10-31: 1a to 10a, then 4b, the owner's own login copied to drome's
host, in place of 4a.
**Settled by** area 1.11, "Claude Code as a model's wire", specified 2026-10-31 (FS-531 to
FS-541, BS-493 to BS-504; FS-62 and FS-252 amended), once built and its run under
test/examples/ has repeated the agora job on it. Issue #205.
**Built** 2026-10-31: tests PRs #206 and #207, build PR #208, merged as 6d4a015 (ARCHITECTURE.md,
"As built in area 1.11"); run 2026-10-31, example 10, job j522453401414
(test/examples/10-claude-code-wire/runs/2026-10-31-name-agree.md): Haiku through Claude Code
2.1.316, every request through the pass-through, the proxy's user info sent, the stub's tool calls
run by drome, $0; no name agreed, Pc's Ollama having crashed, and area 1.11 closed on it by the
owner. Findings F29 (#209) and F30.

### OQ-50 — A request a node addresses to the session or the owner
*Opened 2026-10-30 by the owner: "study the possibility of assigning job tasks to the calling
session", then "enhance inbox>answer more like a request>response that could be addressed either
to session or to owner", by enhancing the current calls and renaming them, not adding one.*
A node cannot hand a piece of work to the session that drives drome, though the session holds
what a node lacks: the person's project, its files and its context. Running a node in the session
would break ALT-1, "Every node runs in drome's runtime", and lose the fence (area 1.2), the
records of each call (area 1.1) and the pricing of spend (area 5.4); running the session's model
as a drome Model needs MCP sampling, which Claude Code does not serve (anthropics/claude-code
issue 1785, open on 2026-10-30). A question already carries most of a request: the node blocks
and holds no unit (FS-210), the question has a deadline (FS-224) and an inbox entry (FS-420), and
the answer starts an attempt that reads it (FS-212). What it lacks is an addressee, a reply with
a form, and a way to tell the session from the owner: the session's `drome mcp` runs as the
owner's Unix user, so its answers are recorded `{"kind": "person", "identity": <owner>}`, as
example 06's concerns were, and no example names a scheduling agent (`--scheduling-agent`).
Choices, the first recommended in each:
1. **What a request is**: (a) a question raised by a node's own call, addressed `to` the session
   or the owner, with what it asks and, optionally, the form its reply must take (`expects`, a
   JSON schema); the reply is read by the node's next attempt (FS-212) and the node stays in
   drome's runtime; (b) a node declared in the manifest whose whole work is a request.
2. **The node's call**: (a) `drome_fail` renamed `drome_end`, its `class` gaining `request`,
   which is not a failure class: the attempt ends `blocked` (FS-38), and reports count it as a
   request, not a failure (areas 1.5 and 5.7); `drome_end` takes `to` and `expects` with
   `request`; (b) `drome_fail` kept, `to` and `expects` added to `underspecified`, a request
   counted as a failure; (c) `drome_stop` as the name.
3. **Telling the session from the owner**: (a) `as`, `session` or `owner`, on reading the
   requests and on the response through the MCP server, `session` when left out, as `post`
   takes it (FS-474), the record naming which; the tools' descriptions hold FS-475's sentences;
   (b) the session's `drome mcp` run as a Unix user of its own, named as the scheduling agent.
4. **The names on the surfaces**, the owner's choice for the reply: (a) `answer` renamed
   `response` on every surface (MCP tool, `drome response`, client `response()`, `POST
   /v0/jobs/<job>/questions/<question>/response`), and `inbox` renamed `requests`; (b) `answer`
   renamed `response`, `inbox` kept. Either changes `drome-add-model`'s text, which names both,
   and FS-513 and FS-514's checks of `drome-create-job`.
5. **The record's name**: (a) "question" kept in the specs and the API's paths, a request being a
   question with `to`; (b) "question" renamed "request" throughout, areas 1.5, 4.2, 4.3, 4.6 and
   9.3 with it.
6. **What never goes to the session**: (a) only a request from `drome_end` may be addressed to
   the session; an approval, a concern (FS-44), an `unknown` node's question (FS-342) and anything
   in a risk class reserved for a person (FS-215, FS-216) stay the owner's, and a node's `to`
   `session` on them is refused `reserved-for-person`; (b) concerns may go to the session too.
7. **The response**: (a) text, held inline as an answer's is (OQ-22), refused `response-too-long`
   past the policy's spill limit as a post is (FS-407), and refused `bad-response` when it does
   not meet `expects`, the request staying open; (b) a longer response kept in the store as an
   artifact, by reference.
8. **Its labels**: (a) the session's response is labelled `untrusted`, made outside drome's
   fence; the owner's carries no label of its own, theirs to judge (FS-470); (b) both
   `untrusted`.
9. **When the session does not respond**: (a) after the policy's `questions.agentSeconds` (600 in
   the base policy) the request passes to the owner, as the scheduling agent's does (FS-213);
   (b) it waits for its deadline (FS-224).
10. **Spend and the receipt**: (a) a response is unpriced; the receipt names each request, who
    responded and through which surface; (b) the owner declares a price per response.
11. **How it is shown working**: (a) the suite, and a run under test/examples/ in which a node
    asks the session for something only the session's project holds, and the session responds;
    `drome-create-job` gains the handling of requests addressed to the session; (b) the suite
    alone.
**Recommendation**: 1a to 11a. A request keeps the node in drome, so ALT-1 stands (1a); asking is
not failing, and reports should not count it so (2a); `as` is how the owner's voice is already
guarded (3a); `response` is the owner's name, and `requests` pairs with it (4a); renaming
"question" would touch most of the specs for no change in behaviour (5a); what policy reserves
for a person stays with a person (6a); a response is short, and a schema keeps its check outside
whoever made it, as FS-85 does for outputs (7a); the session works outside the fence (8a); a
closed session must not hold a node (9a).
**Not asked**: the session's model serving a node through MCP sampling, until Claude Code serves
it; a request between two nodes, which the agora already carries (area 9.1).
**Decided by the owner**, 2026-10-30, as recommended: 1a to 11a, 4a's `response` being the
owner's own name.
**Settled by** area 4.8, "Requests to the session or the owner", specified 2026-10-30 (FS-518 to
FS-530, BS-477 to BS-492; FS-530 from example 08's F27; FS-93, FS-95, FS-213, FS-218, FS-382, FS-472, FS-513 and FS-514 amended), once
built and its run under test/examples/ has shown a node's request answered by the session. Issue
#202.
**Built** 2026-10-31: tests PR #203, build PR #204, merged as 9e14f0d (ARCHITECTURE.md, "As built
in area 4.8"); its run
`test/examples/09-request-to-session/runs/2026-10-31-release-note.md`.

### OQ-49 — A drome skill: creating a job from a Claude Code session
*Opened 2026-10-30 by the owner: "let's build the skill to create a job". OQ-30 (4a) left a first
job and a graph from plain goals to OQs of their own.*
The README promises that a graph "can be created with the help of a skill, out of your project
goals in plain text". Writing the examples' jobs (test/examples/01 to 07) took what a fresh
session would not know: which Models the project has, which of them are outside or serve no tool
calls (F19), what drome supplies by default (area 8.3) and what must be written, how a Check
becomes an output contract and a pool a recovery (06), a budget that the priced models fit in, and
how to read the outcome through `view`. And a session cannot learn what a project holds: the API
reads one object by kind and name (`GET /v0/objects/<kind>/<name>`), but nothing lists them, and
no CLI command or MCP tool reads even one.
Choices, the first recommended in each:
1. **What the skill makes**: (a) one Job, a single node or a graph of them, from what the person
   wants in plain words, using the Models, Checks and Tools the project already has; a Schedule,
   a Dataset, a new Check or Model stays with the person or with a skill of its own
   (`drome-add-model`); (b) a Job and whatever it needs, a Check, a Dataset or a Schedule
   included; (c) a one-node Job only.
2. **Its name**: (a) `drome-create-job`, the owner's words; (b) `drome-write-job`; (c)
   `drome-new-job`.
3. **What a session reads of the project**: (a) two reads on every surface: `objects` (MCP tool,
   `drome objects [--kind <k>]`, client `objects(kind=None)`, `GET /v0/objects?kind=<k>`) listing
   the caller's project's registered objects and `shared`'s, each kind, name, project and newest
   version, no Secret's value ever; and `object` (MCP tool, `drome object <kind> <name>
   [<version>]`, client `object`, unchanged) reading one as registered, the route that exists;
   (b) `object` alone, the person naming each Model and Check; (c) nothing new, the person
   naming everything.
4. **Before it runs**: (a) the session shows the person the manifest and what it may spend (its
   cost cap and deadline), applies it only on their yes, then reads it with `view` until it has
   an outcome and tells them the result, or why it failed, in plain words; (b) it applies on its
   own; (c) it writes the manifest and stops.
5. **While it runs**, the owner's addition, 2026-10-30: (a) the session follows the job, the
   inbox and the job's conversations together, and relays in the session what reaches the person:
   each new question offered to them (`inbox`), with what is needed and its options, and each new
   message in a conversation a node of the job joins (`messages`), signed as drome signs it. It
   answers a question (`answer`) only with the person's own answer, and joins or posts to a
   conversation (`join`, `post`, `as` `owner`) only when the person says so, with their words
   unchanged (FS-475). The MCP server has no push, so it reads each in turn with a short wait
   (`inbox` and `messages` with seconds, FS-424, FS-471) until the job has an outcome; nothing new
   in drome. (b) questions only, the conversations left to the person; (c) neither, the session
   telling the person where to look.
6. **Where the manifest is kept**: (a) a file in the session's project, at a path the person
   chooses (proposed: `drome/jobs/<name>.yaml`), applied from that file, so it can be read,
   changed and applied again; (b) only in drome.
7. **How much it writes**: (a) as little as drome's defaults allow (area 8.3): nodes, models,
   tasks and a budget; an output contract, a Check, a recovery pool or an approval only where
   the goal asks for one, each with a comment in the manifest saying why; (b) every field
   spelled out.
8. **How it is shown working**: (a) as area 5.10: the suite checks what the file can show (a
   valid Agent Skill, served the same on every surface, a heading "What this skill uses" naming
   only tools and commands this drome has), and the area closes only after a run under
   test/examples/ in which a session with the skill makes and runs a job from a goal in plain
   words, and relays a question and a conversation's messages to the person while it runs; (b)
   the suite alone.
**Recommendation**: 1a to 8a. A job is the unit a person starts with, and
everything (b) adds already has, or deserves, its own path; a session that cannot list what the
project holds must ask the person for names it could read (3b, 3c); a job spends money and
reaches models, so the person sees it first (4a); a job waiting on a question, or talking in a
conversation the person should hear, is part of following it, and only the person speaks for
themselves (5a); a file can be reviewed and run again (6a); and the defaults are why area 8.3
exists (7a). 8a is what closed 5.10.
**Not asked**: a Schedule from the same skill, which a later skill or iteration can add once a
job is made well; serving the skill through MCP's Skills extension, which is OQ-33's for every
skill.
**Decided by the owner**, 2026-10-30, as recommended: 1a to 8a, 5 being the owner's own addition.
**Settled by** area 5.17, "A skill for creating a job", specified 2026-10-30 (FS-512 to FS-517,
BS-469 to BS-476), once built and its run under
test/examples/ has made and run a job with the skill. Issue #198.
**Built** 2026-10-30: tests PRs #199 and #200, build PR #201, merged as a275590; its run
`test/examples/08-create-job/runs/2026-10-30-home-server-name.md` (ARCHITECTURE.md, "As built
in area 5.17").

### OQ-48 — A model whose server serves no tool calls
*Opened 2026-10-28 by the owner, from example 06 (test/examples/FINDINGS.md, F19; issue #191).*
Every agent request carries drome's own tools (`drome_remember`, `drome_read`, …) with
`tool_choice` `auto`. Hugging Face's provider for Qwen2.5-Coder-3B refused every one, 400:
"\"auto\" tool choice requires --enable-auto-tool-choice and --tool-call-parser to be set"
(`06-code-tests/runs/2026-10-27-concern.md`). So such a model can serve no agent node, and
drome-add-model's hello fails `policy` with only the provider's words. drome works as specified;
the owner learns why only by reading the provider's error.
Choices, the first recommended:
1. **What drome does**: (a) a Model may declare `toolCalls: false`; a request to it carries no
   `tools` and no `tool_choice`, and admission refuses it, naming the node and the reason, for a
   node that needs a tool call: one granted a tool, or declaring an act drome carries out
   (`appendsTo`, `exportsTo`, `registers`), growth (`drome_create`), an agora, or `concern`. Such
   a model serves a node that reads its inputs whole and answers in text. (b) as now, in drome.
2. **What the skill says**: (a) drome-add-model's hello step says that a refusal naming tool
   choice or tool calls means the server serves no tool calls, and, with 1a, that the Model then
   declares `toolCalls: false`. (b) nothing more.
**Recommendation**: 1a and 2a. A small model on a provider without tool calls is still useful for
a node that only writes text, as example 06's first attempts were; today it is refused outright.
2a tells the owner the cause at the step where they meet it. 1b with 2a would be the least change,
but leaves such a model unusable.
**Not asked**: an attempt's own tools for a model without tool calls. `drome_read` and
`drome_remember` are not offered to it; an input too large to give whole is pruned as for any
model (FS-69, FS-70).
**Decided by the owner**, 2026-10-28, as recommended: 1a and 2a.
**Settled by** fixes-7 (FS-510, FS-511), specified 2026-10-28. Issue #191.
**Built** 2026-10-28: tests PR #195, build PR #196, merged as bc83f9e (ARCHITECTURE.md, "As built
in fixes-7").

### OQ-47 — A node after the result that reads a node the decision cancels
*Opened 2026-10-28 by the owner's session, from area 5.16's build (PR #194).*
From area 5.16 an accepted result cancels every running node that is not after the result, and
the job is discharged once every node after the result has ended (FS-507). A node after the
result may also read a node that is neither the result nor after it: `e1` reading `p1`, the
result, and `n2`, still running at the decision. The decision cancels `n2`, so `e1` can never
start; it stays `admitted`, the job waits for it, and only its deadline or cost cap ends the wait,
cancelling `e1` and discharging the job (ARCHITECTURE.md, "As built in area 5.16"). No scenario
has such a node, and the specs say nothing of it.
Choices, the first recommended:
1. **What the decision does to such a node**: (a) cancels `e1` at the decision too, a node after
   the result with an input that can no longer be produced; the receipt's `after` lists it
   `cancelled` with `cancelledBy` `decision`. (b) spares `n2`: the decision cancels only the
   running nodes that are neither after the result nor read, directly or through others, by a node
   after it, so `n2` runs on, `e1` starts once both are published, and the job ends when `e1` has.
   (c) as built: the job waits to its deadline.
**Recommendation**: 1b. The declaration says `e1` needs `n2`; cancelling `n2` and then `e1` drops
the effect the job declared, and (c) holds the job to its deadline for nothing. Losing branches
are unchanged: a fuse's losers are its own to stop (area 3.2), and a node no effect reads is still
cancelled at the decision (FS-262).
**Not asked**: a person's cancellation of an accepted job while a node after its result runs. It is
`cancelled`, as FS-435 says, with no receipt; the build session noted it as specified.
**Decided by the owner**, 2026-10-28, as recommended: 1b.
**Settled by** fixes-7 (FS-507 amended), specified 2026-10-28.
**Built** 2026-10-28: tests PR #195, build PR #196, merged as bc83f9e (ARCHITECTURE.md, "As built
in fixes-7").

### OQ-46 — A job decided before the effects after its result
*Opened 2026-10-28 by the owner, from example 05 (test/examples/FINDINGS.md, F24).*
A job is decided when its result passes its acceptance contract (FS-262), and "the decision runs
before consumers of the result node start" (ARCHITECTURE.md, area 8.3): a node that reads the
result, such as an effect node that appends it to a history, starts only after the job is
`discharged`, and a job decided with nodes unended stays among the unfinished jobs. In
`05-recurring/runs/2026-10-28-history.md` each firing's job had `result: tip` and an effect node
`record` appending the tip: the job was discharged, its follow ended "completed" and its receipt
was made, and only then did `record` append. Had `record` failed, or never appended, the job would
read discharged and accepted all the same, and nothing of it would reach the receipt. The way
round today is to make the effect node the result, whose output is then a model's "done".
Choices, the first recommended:
1. **When a job with nodes after its result is finished**: (a) the decision is unchanged and made
   when the result passes (FS-262: losing branches and nodes upstream of the result still running
   are cancelled), but the job is `discharged` only once every node downstream of the result has
   ended; its follow ends then, and its receipt gains `after`, each such node with its outcome, a
   failed one also in `failed`. The job stays `discharged`: its result was accepted, and a node
   after it that fails is reported, not undone. Its deadline and cost cap still bound those nodes.
   (b) as now, and the receipt and the follow's last message name the nodes after the result still
   running at the decision. (c) as now; the README of the examples and the skills say an effect
   that matters is the job's result.
2. **The words**: (a) "after the result": a node that reads the result node's output, directly or
   through another such node; (b) every node not upstream of the result.
**Recommendation**: 1a, 2a. A job whose purpose includes an effect after its result is not done
until the effect is, and a person following it should not read "completed" before it; (b) tells
them the job is not done but leaves the receipt without the outcome, and (c) makes every such job
deliver a word in place of its result. 2a keeps FS-262's cancellation of losing branches as it
is: only what consumes the result waits.
**Not asked**: limiting the number of appends an effect node makes; in the same run Qwen3.5-4B
appended a stray "done" after its tip (run note, "A stray append"). That is the model's, and a
node's contract or a person's approval already stands between a model and a Dataset where it
matters.
**Decided by the owner**, 2026-10-28, as recommended: 1a and 2a. One change in the writing, for
the owner's approval with the specs: a node after the result that fails is in the receipt's new
`after` with its class and reason, not in `failed`, which keeps area 5.6's meaning (the checks an
abandoned job's sample failed).
**Settled by** area 5.16, "Effects after the result" (FS-507, FS-508), specified 2026-10-28. Issue
#192.
**Built** 2026-10-28: tests PR #193, build PR #194, merged as 42066b9; area 5.16 closed in
`test/GATE` (ARCHITECTURE.md, "As built in area 5.16"). The build found OQ-47.

### OQ-45 — Two user messages in a row
*Opened 2026-10-28 by the owner, from example 06 (test/examples/FINDINGS.md, F22).*
A request's messages (ARCHITECTURE.md, area 1.3, "How a request is laid out") are the system
message, the task as a `user` message, then each input (area 2.1), what the attempt remembered
(FS-79), the `seeFailure` message (FS-116, FS-499), an approved call (FS-374) and the question and
its answer (FS-502), each a `user` message of its own, then the working history. Any of them
puts two `user` messages in a row. Some chat templates refuse that: in
`06-code-tests/runs/2026-10-28-area-4.7.md` Devstral's, on homelab's llama-server, answered every
escalated, retried and answered attempt 500, "conversation roles must alternate user and
assistant roles except for tool calls and results", so Devstral could do a node's first attempt
with no inputs, and nothing else. The 500 is `transient` (F4), so each refusal was retried twice
the same before a person was asked.
Choices, the first recommended:
1. **Every request alternates**: (a) a `user` message drome would place right after another
   `user` message is joined to it, after a blank line, so that the task and everything drome adds
   before the working history are one `user` message, in the order laid out now, each part
   still starting with its own words (`drome: remembered`, `drome: the attempt before this one`,
   `drome: your node asked`). What is pruned, counted and recorded is decided per part as now;
   only the rendering joins them. (b) as (a), only for a Model that declares it needs
   alternating roles. (c) as now; the skill drome-add-model says a model's template must accept
   two user messages in a row, and the owner fixes the server's template.
**Recommendation**: 1a. It holds for every model and asks nothing of the owner; a template that
accepts user messages in a row reads the joined one the same, since a model reads the parts in
the same order either way. (b) leaves the next such model to fail first, and (c) to a template
drome cannot see. As F2 corrected the system messages, 1a corrects the user ones.
**Not asked**: whether a server's 500 stays `transient` (F4). After 1a the cause here is gone, and
a 500 that is the server's own is still worth a retry.
**Decided by the owner**, 2026-10-28, as recommended: 1a.
**Settled by** area 1.10, "Requests whose roles alternate" (FS-506), specified 2026-10-28. Issue
#187.
**Built** 2026-10-28: tests PR #188, build PR #189, merged as f853f4c; area 1.10 closed in
`test/GATE` (ARCHITECTURE.md, "As built in area 1.10").

### OQ-44 — Recovery across an answer, and a concern that names no call
*Opened 2026-10-27 by the owner, from example 06 (test/examples/FINDINGS.md, F21).*
In `06-code-tests/runs/2026-10-27-fixed.md` the pool `qwen3-4b-hf`, `qwen3-coder-30b-openrouter`,
`devstral2-24b-homelab` went 4b, coder, coder, coder, 4b, 4b, coder, coder, and Devstral was never
tried; four of the eight attempts raised a concern instead of writing code, and the run spent 16
of its 18 minutes waiting on a person. Two things made it so:
- **An answer counts recovery afresh.** The attempt an answer starts "counts retries and
  escalations afresh" (ARCHITECTURE.md, area 4.2, "Counting recovery"), so a model that failed
  the node's contract is a candidate again after any answer, though FS-100 says escalation goes
  to a model "that has not already failed this node with `capability`".
- **A concern may name no call.** `drome_concern` is defined to the model as "a concern about a
  call of yours in the same response", `call` required, and FS-43 and FS-44 are about stopping
  an act; but every agent is offered it, a node with no tools included, and a concern naming no
  call is taken as a question to a person (`<attempt>-concern`, written into ARCHITECTURE.md as
  built by fixes-6). The Qwen models used it, after every failure they were told of, to ask
  whether to go on.
Choices, the first in each recommended:
1. **A model that failed the node's contract, after an answer**: (a) stays out of the pool for
   the rest of the node's life, as FS-100 reads; retries, the escalation cap and the block limit
   still count as now, and an answer's own attempt still runs on the blocked attempt's model, so
   a person can always have a failed model try again by answering; (b) as now, every model a
   candidate again after any answer; (c) as (b), but only when the answer says so.
2. **A concern that names no call**: (a) refused as `drome_concern`'s definition says: the call
   answers the model an error, "a concern names a call of yours in this response", and the
   attempt goes on; and `drome_concern` is offered only to a node holding a tool it may call, so
   a node with none, such as example 06's, never sees it. A model that cannot go on still has
   `drome_fail` with `underspecified`, which asks its question as FS-105 says. (b) as now, a
   general way to ask a person, its definition rewritten to say so; (c) as now, with a node able
   to declare that its agent is offered no `drome_concern`.
**Recommendation**: 1a and 2a. 1a makes the pool do what FS-100 says, and keeps the person in
charge through the answer; 2a takes back the case fixes-6 wrote down as built, which no
requirement asked for, and leaves a concern what FS-43 made it, the stop of an act.
**Decided by the owner**, 2026-10-27, as recommended: 1a and 2a.
**Settled by** area 4.7, "A failure, its question and its answer" (FS-504, FS-505), specified
2026-10-27 with OQ-43. Issue #184.
**Built** 2026-10-27: tests PR #185, build PR #186, merged as a69c692; area 4.7 closed in
`test/GATE` (ARCHITECTURE.md, "As built in area 4.7").

### OQ-43 — What the attempt an answer starts reads of the failure before it
*Opened 2026-10-27 by the owner, from example 06 (test/examples/FINDINGS.md, F20).*
`seeFailure` (FS-116, from area 1.9 FS-499 with what the check wrote) is given to a retry or an
escalation. The attempt an answer starts reads only the question and its answer ("drome: your
node asked: … The answer: …", area 4.2). In `06-code-tests/runs/2026-10-27-fixed.md`, a2 read the
failing cases and raised a concern; a3, started by the answer on the same model, read none of
them and asked the same again, until the next answer wrote the cases out. The person answering
saw no more: the inbox entry holds the question's `needed` and `why`, the model's words, not the
failure that came before it.
Choices, the first in each recommended:
1. **The answer's attempt**: (a) when the node declares `seeFailure: true` and the blocked
   attempt itself began after a failure, the answer's attempt carries that same `seeFailure`
   message, before the question and its answer; (b) as now, the answer alone.
2. **The person answering**: (a) the question's entry (FS-421) names the failure the blocked
   attempt was told of, its class and reason, and the check's output as the attempt read it, as
   far as the entry's labels allow (FS-423); (b) as now.
**Recommendation**: 1a and 2a: the model and the person see the same evidence, so neither
answer nor attempt has to rebuild it.
**Decided by the owner**, 2026-10-27, as recommended: 1a and 2a.
**Settled by** area 4.7, "A failure, its question and its answer" (FS-502, FS-503), specified
2026-10-27 with OQ-44. Issue #183.
**Built** 2026-10-27: tests PR #185, build PR #186, merged as a69c692; area 4.7 closed in
`test/GATE` (ARCHITECTURE.md, "As built in area 4.7").

### OQ-42 — What example 06 asked: a key from the environment, Anthropic's list, a check's output
*Opened 2026-10-27 by the owner, from example 06 (test/examples/FINDINGS.md, F13, F14 and F18).*
Three things adding models at four providers and running code against tests met:
- **The key's line** (F13): the owner keeps each key in an environment variable and stored it with
  one line piping that variable into `drome secret set <name> --stdin`; the skill drome-add-model
  gives only the line to paste a key into, "on drome's host or over ssh".
- **Anthropic's model list** (F14): `endpoint_models` on `https://api.anthropic.com/v1` answers
  `endpoint-status` 400, so the skill cannot show its ids; its chat works with drome's bearer
  token. Asked from homelab with a made-up key, Anthropic reads the bearer token as its key
  ("invalid x-api-key"), so what the 400 lacks is the header `anthropic-version`; the owner confirmed with curl that the
  bearer token and `anthropic-version: 2023-06-01` list the models.
- **What a failed check tells the next attempt** (F18): `seeFailure` gives the class and reason,
  for a check only "its output did not pass the check <name>"; Qwen3-Coder twice raised a concern
  instead of writing code, saying it could not see what went wrong.
**Decided by the owner**, 2026-10-26 and 2026-10-27:
1. **The key's line** (1a): the skill asks which variable holds the key and gives
   `$env:<VAR> | drome secret set <name> --stdin` or `printenv <VAR> | drome secret set <name>
   --stdin`, the `drome` command only: "just the drome command line is enough, not the ssh: the
   user may have drome wherever". Not chosen: the paste alone. Amended by the owner, 2026-12-08
   ("Allow the ssh line"): the two lines stay, and the skill also gives one line through `ssh`
   for a drome on another computer (FS-976, issue #376; specs-fixes-20-v2).
2. **Anthropic's list** (2a): drome learns what Anthropic's list needs; every model list request
   names `anthropic-version: 2023-06-01`, which other servers ignore. Not chosen (2b): drome stays
   OpenAI-compatible only and the skill asks the owner for the id from the provider's page.
3. **A failed check's output** (3a): the next attempt's `seeFailure` message also carries what the
   check wrote, up to 4000 bytes, when the node declares `seeFailure: true`. Not chosen: the name
   only, as now (3b); a separate `seeFailure: detail` setting (3c).
**Settled by** areas 1.9, "What a failed check tells the next attempt" (3), and 5.15, "Adding a
model, from example 06" (1 and 2), built with fixes-6. Issues #174, #175 and #179.
**Built** 2026-10-27, with fixes-6: tests PR #180, build PR #181, merged as edbb4be; areas 1.9 and
5.15 closed in `test/GATE` (ARCHITECTURE.md, "As built in areas 1.9 and 5.15, and fixes-6").

### OQ-41 — A Schedule's job and its defaults, and a finished job's view
*Opened 2026-10-26 by the owner, from examples 01 and 05 (test/examples/FINDINGS.md, F11).*
Three things the examples met:
- **A Schedule's job gets none of drome's defaults** (F11, issue #168). Area 8.3 completes a job
  by its defaults and then checks it (FS-426 to FS-429), but a Schedule's `job` is checked
  against the schema alone at registration (ARCHITECTURE.md, "A schedule's job"), so a Schedule
  whose job leaves out what a default gives is refused, and nothing says whether a firing's job
  takes the defaults.
- **A cancelled job's `result`** is refused `not-finished`, "has not finished": the read answers a
  discharged, abandoned or failed job only (ARCHITECTURE.md, "Delivering a result").
- **Following a job that already has its outcome** sends nothing and ends, so a follower who
  starts late learns nothing (FS-480 covers only following from admission).
**Decided by the owner**, 2026-10-26, as recommended:
1. **A Schedule's job** (1a) is checked at `apply` as completed by the defaults in force then,
   so what no default supplies (a model, a budget) is refused at once; each firing completes it
   again with the defaults current at that firing, and the firing's admission records them, as a
   Template is resolved again at each firing (FS-398). The Schedule's version, and an approval of
   it (FS-220), stays the declaration as applied: a default changed later changes what later
   firings run without a new approval, as an unpinned Template already does. Not chosen (1b):
   completing it once at `apply`, frozen into the version.
2. **A cancelled job's `result`** (2a) is answered, not refused: `state` `cancelled`, `artifact`
   null, with who cancelled it and when; `view`'s `all` then holds it with no refusal. Not chosen
   (2b): a refusal `cancelled` in place of `not-finished`.
3. **Following a finished job** (3a): a follow of a job that already has an outcome sends one
   message with that outcome, then ends. A follow from before the outcome is unchanged: it ends
   once the job has an outcome, with no closing message (BS-427). Not chosen: (3b) that message
   also at the end of every follow; (3c) renaming a result's states everywhere.
4. **The message** (4a) names the outcome, `completed` for a discharged job, `failed` with its
   error, `<node>: <class>: <reason>`, `abandoned` with its reason, or `cancelled`, and the text a
   person reads: "completed", "finished with error <error>", "abandoned: <reason>" or
   "cancelled". Not chosen (4b): only "completed" and "finished with error", abandoned and
   cancelled counted as errors.
**Settled by** area 5.13, "A Schedule's job and its defaults, and a finished job's view". Issues
#168 and #169.
**Built** 2026-10-26, with OQ-40: tests PRs #170 and #171 (BS-439's setup, found by the build),
build PR #172, merged as bd66698, whose main run (page #1272) passed; areas 5.13 and 5.14 closed
in `test/GATE` (ARCHITECTURE.md, "As built in areas 5.13 and 5.14").

### OQ-40 — Suspending and resuming a job
*Opened 2026-10-25 by the owner, after area 5.12 gave `cancel` a job or a schedule (OQ-38).*
A Schedule can be suspended and resumed (FS-296), and from area 5.12 `cancel` and `view` take a
job or a schedule; `suspend` and `resume` take only a schedule. A job can be cancelled (FS-435),
stopped by its deadline (FS-265) or changed by re-applying it (area 5.5), but not paused: an owner
who wants a local model's server back for a while, or to look at a job before it goes on, can only
end it. A job also waits by itself on a question (area 4.2), which is the nearest thing drome has.
Choices, the first in each recommended:
1. **Whether to add it**: (a) yes, `suspend` and `resume` take a job or a schedule, as `cancel`
   does; (b) no: cancel, then re-apply, completed work kept as history (FS-277).
2. **What a suspension stops**: (a) no new attempt starts, and the attempts running finish, as a
   Schedule's suspension leaves its running job alone; (b) the running attempts are also cancelled
   (FS-435) and started again at the resumption, which repeats their spend, and an effect node's
   attempt may only restart where nothing was invoked (FS-12); (c) as (a), with a `--now` that does
   (b).
3. **Its deadline** (FS-265): (a) keeps running, a deadline being a time on the clock that a person
   may need, so a suspension past it ends the job `abandoned` as a deadline does; (b) stops while
   suspended and goes on at the resumption.
4. **Its open questions**: (a) stay open and answerable, their expiry going on, and an answer's
   next attempt waits for the resumption; (b) their expiry stops too.
5. **Who**: (a) whoever may cancel the job; (b) only a person.
6. **What is recorded**: (a) `suspended` and `resumed` records in the job's log, its status naming
   `suspended`, and the time suspended counted in its report (area 4.5) as waiting; (b) only the
   job's state.
**Decided by the owner**, 2026-10-26, with OQ-41 in one batch: 1a, 2a, 3c, 4a, 5a and 6a.
1. **Added**: `suspend` and `resume` take a job or a schedule, exactly one, as `cancel` does
   (OQ-38): the MCP tools take `job` or `schedule`; the CLI `drome suspend <job>` and `drome
   suspend <name> --schedule`, and the same for `resume`, as `drome cancel` is; the Python client
   `suspend(job=None, schedule=None)` and `resume(job=None, schedule=None)`. Not chosen: cancel and
   re-apply.
2. **A suspension** stops new attempts: no attempt of the job starts while it is suspended, a
   retry, a next node and an answer's next attempt included, and the attempts running finish and
   publish as usual. Not chosen: cancelling the running attempts, or a `--now` that does.
3. **The deadline keeps running, and can be set again** (3c, a third option, chosen the same
   day after the owner first took 3b, then weighed it against 3a): a suspended job whose deadline
   passes is abandoned as any job is (FS-265); `suspend` and `resume` of a job may each take a
   new deadline, a number of seconds from that moment, recorded with the act, so that a job
   suspended for longer than its deadline allows is kept by saying so at the suspension. Not
   chosen: (3a) no way to move it; (3b) the deadline stopping while suspended, which leaves a
   forgotten suspension waiting without end, a Schedule's later firings skipped behind it, and
   its questions' clock running while the job's stood still.
4. **Open questions stay open and answerable**, their expiry going on; an answer's next attempt
   starts at the resumption. Not chosen: stopping their expiry.
5. **Who**: whoever may cancel the job. Not chosen: only a person.
6. **Recorded**: `suspended` and `resumed` records in the job's log, its status and state naming
   `suspended`, and the time suspended counted as waiting in its report (area 4.5). Not chosen:
   the job's state alone.
**Settled by** area 5.14, "Suspending and resuming a job". Issue #164.
**Built** 2026-10-26, with OQ-41: build PR #172, merged as bd66698; area 5.14 closed in
`test/GATE`. specs-5.13-v2 and specs-5.14-v2 (BS-441's failed row by a `policy` failure, found by
the test session).

## Work the review carried forward

### OQ-17 — Flaky scenarios

Whether a scenario that races by design (several runners, FS-205; saturation, FS-310) is run
several times per push, and what failure rate closes an area.
**Settled when** CI has enough behave reports to show how those scenarios actually behave; the
reports are already kept per run, keyed by commit and scenario (code/PLAN.md, "History").
**Evidence so far.** The first gated run after area 1.1 closed (linux run 94, 2026-09-24) failed
BS-10 on code that had passed it three times: the agent loop exited at start-up, intermittently.
Not a scenario that races by design, but a race in drome, which a single run per push caught only
by chance; the fix is to show a scenario stable over many runs, not once.
Two more on 2026-10-11, each on code that passed it before and after, and neither racing by
design: BS-124 (area 3.2) in main's run 974 on a4f0081, whose code and tests had passed all of
run 971 — the judge `tj` received 19 requests over 20 runs, so one run's fuse never asked it;
and BS-285 (area 7.2) in the OQ-19 test session's whole suite on drome-ci — drome connected to
the `base-notify` channel and j1's log recorded no call to it — which then passed 5 of 5 alone,
and passed in CI run 976, then failed again in main's run 986 on 2ae09be, the same assertion;
twice in a day. The test was at fault (PR #98, 2026-10-12): its step read j1's log before the
capture, and a notification drome recorded and made in the ~30 ms between the two reads looked
unrecorded; it now reads the capture first, and passed 20 of 20 alone and 10 of 10 under the
whole suite's load, then main's run 991. Run 966's four timeouts the same day are not evidence: drome-ci's
host slept mid-run.
Two on 2026-10-24, on drome-ci-2. BS-179 (area 5.2) in PR #153's run 1199, untouched by the PR:
drome's notification of the job's own question, 60.29 s after drome started, was classed as made
while idle, on the 60-second line between "idle" and "the job's"; it then passed 10 of 10 alone
(the test session's analysis; the report keeps no capture times to settle which side of the line
it fell). And BS-402 (area 9.2) in its build's run 1204: drome-ci-2's monotonic clock runs about
1.9% fast against its system clock (0.56 s every 30 s), and a wait timed on a tokio timer ended
at 58.96 s by the wall clock; the build now times it on drome's durable clock (As built in area
9.2). A scenario that compares a timer with the wall clock near a boundary may meet this there;
printing each time beside the boundary, in BS-179's step, would show it if it recurs.
Three on 2026-10-25, on drome-ci-2, none in code their runs changed. In PR #157's run 1217, while
area 9.3's implementing session compiled and ran `cargo test` on the same machine (load about 9
on 10 CPUs; the briefs' one-suite rule had not named builds): 2.5 "A node cannot lower its own
output's label" (its calls refused `refused` and `not-readable`, not `labels-not-settable`) and
BS-357 row 2 (area 4.6: a 2-second inbox wait answered after 0.3 s, with no entry); each passed 10
of 10 alone, and both passed in main's run 1219. BS-357 row 2 failed again in that session's own
whole suite on bb89cb8, run alone with the runner idle (0.2 s; passing 10 of 10 alone after).
drome's log for that row shows it served 1.4 s and stopped at teardown, and drome's inbox wait
answers at once, "one last look", when drome stops (inbox.rs, `wait`): a drome stopping or
restarting under the wait would give exactly this, so the place to look is what in 4.6's
scenario can stop the drome a wait is held on.
Two more on 2026-10-25, in PR #159's runs (area 9.4's tests), on drome-ci-2. Run 1226: BS-357 row 2
measured a wait of −0.1 s and BS-415's MCP row a read answered 1.72 s before its post, both timed
by the tests on `time.time()`, which only a step back of the machine's clock makes negative; the
PR moved both to `time.monotonic()` (they passed 5 of 5 after). Run 1230: BS-136 (area 3.4), a
losing candidate still resolving to its content when it should have been dropped; untouched by
the PR, it passed 5 of 5 alone and in the test session's two whole suites.
Two on 2026-10-26, on drome-ci-2, in area 5.11/5.12's build session. BS-130 (area 3.2), once in a
whole suite before the build merged main: a fuse's failure class read `policy` from `structural`,
not `transient`; untouched by the build, it passed 3 of 3 alone, and 693 of 693 passed after.
And BS-422 row 2 (area 5.11, the CLI), once in ten runs: drome's two reads of the status around
the surface's were stamped 08:10:45.595 and then 08:10:44.790, the machine's clock stepping back
0.8 s between them, so no `at` could lie between; the same step as run 1226's above. A step that
compares wall-clock times from drome's records cannot use `time.monotonic()`; how such a step
should tolerate a stepped clock is open.
Two on 2026-10-26, on drome-ci-2, in areas 5.13 and 5.14's sessions. BS-206 (area 5.7), once in the
test session's whole suite: a question answered 0.47 s before it was asked, under load; untouched
by the tests PR, it passed 5 of 5 alone. And BS-402 row 2 (area 9.2), once in build PR #172's run
(page #1264): a `drome_wait` of a 5 s limit returned after 6.02 s, past its one second; untouched
by the build, its three rows passed 5 of 5 alone with a CI run beside them (load 10 to 13), and
714 of 714 passed after. Pc itself crashed once that afternoon (Windows unclean shutdown, 14:34),
taking drome-ci-2 and a CI run with it; the owner restarted the runner.
Two on 2026-11-02, on drome-ci-2, in PR #216's linux job 1424 (area 7.4's tests), while Pc was
busy with the owner's other work (about 96% CPU), each in a closed area the PR did not touch.
BS-206 (area 5.7) failed on its report's figures, and passed 5 of 5 alone. On the re-run, BS-423
(area 5.11) failed: drome's status read made before the surface's answer was stamped
16:31:24.114, and the read made after it 16:31:22.892, the machine's clock stepping back 1.2 s
between them, as in BS-422 row 2 above; it passed 5 of 5 alone. With CI moved to drome-ci, the
same job passed every closed scenario (17 failed, all area 7.4's, 514 passed). What drome itself
should do on a host shared with other tools is OQ-54.
The clock steps are drome's to absorb, not the tests': in fixes-9 drome's durable clock never
goes back (FS-562, decided by the owner 2026-11-03), so BS-206's report and BS-423's reads keep
their order on a host whose clock steps back.
Three on 2026-11-03, BS-402 (area 9.2) on area 7.4's build (PR #220), each in a whole suite: on
drome-ci in run 1423 (a 3 s wait answered after 5.30 s, while BS-518 hashed 16 GiB and a test
session compiled drome beside it), and on drome-ci-2 in the re-run of run 1430 (rows 1 and 2: 3 s
after 4.25 s, 5 s after 7.70 s). Alone on the same code it passed 15 of 15 rows. In the second,
fixes-9's new BS-534 kept half the machine's CPUs busy beside the suite, by design; a scenario
that loads the host should run with nothing beside it, which fixes-9's test session takes up.
The owner merged #220 on that reading, unproven: no run compared BS-402 under load on main and
on #220.
Since then, on fixes-9's code (PR #224), BS-402 passed 3 of 3 in three whole suites and in
#224's CI, and 30 of 30 in ten runs. On 2026-11-03 main's run on #224's merge (page #1455)
failed BS-184 @1.4 (area 5.3): drome's log in the run's artifact shows every drome on
drome-ci-2 stalled from 22:10:32 to 22:10:54 (a unit started 11.5 s after its claim, the
run's median being 0.09 s), and the host's journal is silent through the gap, then has
"Clock change detected" at 22:10:54, with "Time jumped backwards" every 30 to 60 s all
run. The WSL host paused, which no drome can absorb. Ten runs of BS-184 alone on the same
code passed 60 of 60.
**The clock steps found** 2026-11-04: on 1dd7a64 (#226) BS-446 (5.14) counted 29.274 s suspended
where the test clock moved 30 s. drome-ci-2's journal had "Clock change detected" every ~31 s all
run, one 1.4 s before the suspension: FS-562 held drome's clock at the time it had given, so the
interval came out short. Two sources set that clock: systemd-timesyncd, following ntp.ubuntu.com,
whose poll was stuck at 32 s with an offset of -284 ms, and WSL, keeping the distro with Pc's
Windows clock, which synced only every 1024 s from time.windows.com. They disagreed by about
0.3 s and stepped the clock in turn under load. drome-ci, a Hyper-V VM, was 2.6 ms off with no
steps. **Fixed** by the owner's decision, 2026-11-04: systemd-timesyncd turned off in drome-ci-2
at 09:34 (and in Pc's setup bundle), so WSL is its one source; Pc, the desktop and homelab all
sync from pool.ntp.org since. The journal had 308 clock changes and backward jumps from 07:00 to
09:34, and none since, through two whole suites and CI runs at a load of 13.7.
On 2026-11-25 main's run on fixes-17's merge (e735198, page #1862) failed BS-402 row 3 alone,
857 of 858: the 600 s wait capped at 60 s was measured at 63.00 s. drome's log in the run's
artifact has the wait from 18:46:01.864 to 18:47:03.267, 61.4 s, and the journal no clock change
and no login beside the run; the same commit's tree had passed the row in run 1859, 33 minutes
before, and the batch changes nothing a wait runs through. Read as the load of ten workers, not
proven.
On 2026-12-08, in batch fixes-20: BS-402 row 2 failed once on drome-ci in tests PR #381's run
(1986), a 5 s wait measured at 7.28 s; and main's run on the build's merge (5b32cd2, page
#2012, on drome-ci-2) failed BS-633's second example alone, 1,559 of 1,560: the VM of area 1.15
did not boot within 600 s. drome's log has the agent unit started at 10:29:37 and nothing more
until the scenario stopped it; the same tree had passed all 1,560 in run 2010 on that machine,
forty minutes before. The owner, 2026-12-08: "Pc tends to fail timing tests because it is a
shared machine". The run's second attempt passed all 1,560, and batch fixes-20 was closed on it.
On 2026-12-29, in batch tools-folders: BS-717's row for area 1.1 failed alone in run 2361, on
drome-ci-2, 1,656 of 1,657. The Check's unit, which lives 5 s, ran and passed, but the test never
saw it: containerd took 2 to 7 s to clean up units at that time. The scenario had failed on that
machine on 2026-12-08 too (run 2030). It passed in main's run 2364 on the merge. The place to look
is the test's 5 s window, which a longer-lived unit would widen.

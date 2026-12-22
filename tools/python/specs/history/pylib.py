# SPDX-License-Identifier: Apache-2.0
import re
fs_p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
bs_p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
ar_p = r"C:\Projects\drome\specs\ARCHITECTURE.md"
s = open(fs_p, encoding="utf-8").read()

def sub(text, old, new):
    assert text.count(old) == 1, old[:90]
    return text.replace(old, new)

s = sub(s, '''The same declaration submitted through the MCP server and through the CLI produces admitted
jobs whose recorded declarations are identical.

- **Verify:** submit one manifest through each. Passes if the two admitted declarations have the
  same digest; fails if they differ. Decided by the owner, 2026-09-21: v0 has the MCP server,
  the primary surface for agents, and the CLI, which people and tests use. The Python library
  follows, and must pass this requirement when it does.''',
'''The same declaration submitted through the MCP server, the CLI and the Python library produces
admitted jobs whose recorded declarations are identical.

- **Verify:** submit one manifest through each surface. Passes if the three admitted
  declarations have the same digest; fails if any differs. Decided by the owner, 2026-09-21:
  all three are in v0. The Python library is a thin client, and the behaviour tests are written
  in Python, so it is also the tests' way in.

#### FS-240b — The Python library holds no rules of its own

A declaration submitted through the Python library reaches drome as written, and is admitted or
rejected by drome, with the same reasons as through the CLI.

- **Verify:** submit, through the library and through the CLI, a manifest that breaks three
  rules. Passes if both answers come from drome and list the same reasons; fails if the library
  refuses it before drome sees it, or changes it on the way. A client that validated or defaulted
  on its own could disagree with drome, and FS-240 would stop meaning anything.''')
s = sub(s, '''- **Verify:** fetch a discharged job's result through the MCP server and through the CLI.''',
           '''- **Verify:** fetch a discharged job's result through each surface.''')
s = sub(s, "5. ~~**Which surfaces ship first.**", "5. ~~**Which surfaces ship first.**")

heads = re.findall(r"^#### (FS-\d+\w*) ", s, re.M)
seq = [h for h in heads if not re.fullmatch(r"FS-([1-9]|1\d|2[0-4])", h)]
mapping = {old: f"FS-{25 + i}" for i, old in enumerate(seq)}
rx = re.compile(r"FS-\d+\w*\b")
s = rx.sub(lambda m: mapping.get(m.group(0), m.group(0)), s)
open(fs_p, "w", encoding="utf-8", newline="\n").write(s)
for p in (bs_p, r"C:\Projects\drome\specs\SCHEMA.yaml", ar_p):
    t = open(p, encoding="utf-8").read()
    open(p, "w", encoding="utf-8", newline="\n").write(rx.sub(lambda m: mapping.get(m.group(0), m.group(0)), t))

bs = open(bs_p, encoding="utf-8").read()
bs = sub(bs, '''  Scenario: Two surfaces, one job
    Given a manifest for the job "j1"
    When it is submitted through the MCP server and through the CLI in turn
    Then the two admitted declarations have the same digest''',
'''  Scenario: Three surfaces, one job
    Given a manifest for the job "j1"
    When it is submitted through the MCP server, the CLI and the Python library in turn
    Then the three admitted declarations have the same digest

  @BS-5-1b @FS-241
  Scenario: The Python library passes a declaration through unjudged
    Given a manifest for "j1" that breaks three rules
    When it is submitted through the Python library and through the CLI
    Then both answers come from drome
    And both list the same 3 reasons''')
bs = sub(bs, '''    When the result of "j1" is fetched through the MCP server and through the CLI''',
             '''    When the result of "j1" is fetched through the MCP server, the CLI and the Python library''')
bs = sub(bs, '''- **Failure paths are scenarios too**: refusals, re-derivation, cancellation and limits each
  get their own.''',
'''- **Failure paths are scenarios too**: refusals, re-derivation, cancellation and limits each
  get their own.
- **Run with Python's `behave`.** Decided by the owner, 2026-09-21: the tests are written in
  Python, driving drome through its Python library (FS-240, FS-241), so each step definition is
  Python over that client.''')
order, seen, seq = re.findall(r"@(BS-\d+[\w-]*)\b", bs), set(), []
for b in order:
    if b not in seen:
        seen.add(b); seq.append(b)
bm = {old: f"BS-{i + 1}" for i, old in enumerate(seq)}
bs = re.sub(r"BS-\d+[\w-]*\b", lambda m: bm.get(m.group(0), m.group(0)), bs)
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)

ar = open(ar_p, encoding="utf-8").read()
ar = sub(ar, '''## Open

Nothing for section 1.''', '''### Three surfaces in v0, and the tests in Python

- **The MCP server and the CLI** are drome's own, in Rust.
- **The Python library is a thin client**: classes generated from SCHEMA.yaml and a small
  client over drome's API. It builds, submits and reads; it validates and defaults nothing, so
  it can never disagree with drome (FS-241). Decided by the owner, 2026-09-21.
- **The behaviour tests run with Python's `behave`**, over that library. That is why the
  library is in v0: the tests need a client anyway, and this way the tests exercise a surface
  that ships. The seams of "Test seams" are reached through the same API.
- **Also weighed.** The library after v0, with MCP and the CLI first; and the tests in Rust with
  `cucumber-rs`, which would have made the library optional for now.

## Open

Nothing for section 1.''')
open(ar_p, "w", encoding="utf-8", newline="\n").write(ar)
print("ok")

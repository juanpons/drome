# SPDX-License-Identifier: Apache-2.0
import re
fs_p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
bs_p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
sc_p = r"C:\Projects\drome\specs\SCHEMA.yaml"
ar_p = r"C:\Projects\drome\specs\ARCHITECTURE.md"
s = open(fs_p, encoding="utf-8").read()

def sub(text, old, new):
    assert text.count(old) == 1, old[:90]
    return text.replace(old, new)

def block(text, fs_id):
    return re.search(rf"^#### {fs_id} .*?(?=^#### |^### )", text, re.M | re.S).group(0)

# 1. Principals live in projects.
s = sub(s, '''#### FS-294 — A project's members declare only what it lets them

drome rejects a declaration by a principal that is not a member of the project, or of a kind
the project does not let that member declare.''',
'''#### FS-294 — A project's members declare only what it lets them

drome rejects a declaration by a principal that is not a member of the project, or of a kind
the project does not let that member declare. A member's entry also lists the tools its jobs may
use (FS-248).''')
b = block(s, "FS-294")
s = sub(s, b, b.replace("fails otherwise.\n", "fails otherwise. Decided by the owner, 2026-09-21:\n  a project's members are where principals live, replacing the policy's list of section 5. A\n  policy says what jobs may do, never who may submit them.\n", 1))

# 4. Vetting: after FS-302.
b = block(s, "FS-302")
s = sub(s, b, b + '''#### FS-302b — Nothing from outside is granted before the owner approves it

drome rejects a job that grants a model or tool marked outside the trust boundary, in a project
for which the owner has not recorded approval of it.

- **Verify:** grant an outside tool in `pa` before and after the owner approves it for `pa`, and
  in `pb` after approving it for `pa` only. Passes if only the grant in `pa` after approval is
  admitted, and the approval record names the owner; fails otherwise. Decided by the owner,
  2026-09-21: vetting is the owner's recorded approval, per project. The label of FS-302 still
  follows the outputs.

''')

# 3. What erasure reaches: after FS-307.
b = block(s, "FS-307")
s = sub(s, b, b + '''#### FS-307b — Erasure reaches what still carries the label, and stops at a release

An artifact derived from several principals' data is erased when any one of them is, unless a
declassify node released it below that principal's label.

- **Verify:** an aggregate labelled private to `p-4711` and `p-1`, and a result a declassify node
  released from `p-4711`'s data to `internal`. Erase `p-4711`. Passes if the aggregate resolves to
  an erasure record and the released result still resolves; fails otherwise. Decided by the owner,
  2026-09-21: what a declassify node released no longer carries the principal's label, because
  that is what declassification established; so erasure is honoured, and approved releases
  survive it.

''')

# The open lists.
s = sub(s, '''### Open in section 6

1. **Where principals are declared.**''', '''### Open in section 6

All five were decided by the owner on 2026-09-21 and are struck through; the reasoning is kept.
Every declassification needs a person in v0 (FS-163 stands); a named transform can be added
later as a policy entry with a check that verifies it. A hard boundary gets no requirement; it
is recorded in ARCHITECTURE.md as a deployment choice.

1. ~~**Where principals are declared.**''')
for item in ("2. **Deterministic declassification.**", "3. **What erasure reaches.**",
             "4. **Vetting what comes from outside.**", "5. **Hard boundaries.**"):
    s = sub(s, item, item.replace(". **", ". ~~**", 1))
s = sub(s, "1. **What a deterministic declassification is.**", "1. ~~**What a deterministic declassification is.**")
s = sub(s, '''### Open in 2.5

''', '''### Open in 2.5

Item 1 was decided on 2026-09-21 with section 6: every declassification needs a person in v0.

''')

heads = re.findall(r"^#### (FS-\d+\w*) ", s, re.M)
seq = [h for h in heads if not re.fullmatch(r"FS-([1-9]|1\d|2[0-4])", h)]
mapping = {old: f"FS-{25 + i}" for i, old in enumerate(seq)}
rx = re.compile(r"FS-\d+\w*\b")
s = rx.sub(lambda m: mapping.get(m.group(0), m.group(0)), s)
open(fs_p, "w", encoding="utf-8", newline="\n").write(s)
for p in (bs_p, sc_p, ar_p):
    t = open(p, encoding="utf-8").read()
    open(p, "w", encoding="utf-8", newline="\n").write(rx.sub(lambda m: mapping.get(m.group(0), m.group(0)), t))
vet, erase = mapping["FS-302b"], mapping["FS-307b"]

bs = open(bs_p, encoding="utf-8").read()
def after(text, title, addition):
    m = re.search(rf"  @BS-\d+[^\n]*\n  Scenario(?: Outline)?: {re.escape(title)}\n.*?(?=\n  @|\n```)", text, re.S)
    assert m, title
    return text[:m.end()] + "\n\n" + addition.rstrip("\n") + text[m.end():]
bs = after(bs, "Outside models are marked downstream", f'''  @BS-6-11b @{vet}
  Scenario Outline: Nothing from outside is granted before the owner approves it
    Given the tool "to" is marked by "owner" as from outside the trust boundary
    And "owner" <approved>
    When a job in "<project>" granting "to" is submitted
    Then the job is <result>

    Examples:
      | approved                     | project | result   |
      | has approved nothing         | pa      | rejected |
      | has approved "to" for "pa"   | pa      | admitted |
      | has approved "to" for "pa"   | pb      | rejected |''')
bs = after(bs, "Erasure removes payloads, and leaves the record and the lineage whole", f'''  @BS-6-15b @{erase}
  Scenario: Erasure reaches what still carries the label, and stops at a release
    Given an aggregate is private to both "p-4711" and "p-1"
    And a declassify node released a result derived from data of "p-4711" to internal
    When "owner" erases "p-4711"
    Then the aggregate resolves to an erasure record
    And the released result still resolves''')
order, seen, seq = re.findall(r"@(BS-\d+[\w-]*)\b", bs), set(), []
for b_ in order:
    if b_ not in seen:
        seen.add(b_); seq.append(b_)
bm = {o: f"BS-{i + 1}" for i, o in enumerate(seq)}
bs = re.sub(r"BS-\d+[\w-]*\b", lambda m: bm.get(m.group(0), m.group(0)), bs)
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)

sc = open(sc_p, encoding="utf-8").read()
start = sc.index("      principals:\n")
end = sc.index("      questions:\n", start)
sc = sc[:start] + sc[end:]
sc = sub(sc, '''          required: [principal, kinds]
          properties:
            principal: { $ref: "#/$defs/name" }
            kinds:
              type: array
              items: { enum: [Job, Policy, Role, Tool, Secret, Model, Check, Template, Skill, Dataset, Schedule, Project] }
              uniqueItems: true''',
'''          required: [principal, kinds]
          properties:
            principal: { $ref: "#/$defs/name" }
            kinds:
              type: array
              items: { enum: [Job, Policy, Role, Tool, Secret, Model, Check, Template, Skill, Dataset, Schedule, Project] }
              uniqueItems: true
            tools:
              description: >-
                The tools this member's jobs may use; a job may use no other (FS-248). By
                default only the owner writes policies, tools, models and checks (FS-246).
              type: array
              items: { $ref: "#/$defs/ref" }''')
sc = sub(sc, '''      members:
        description: Who may declare in this project, and which kinds (FS-294).''',
'''      members:
        description: >-
          Who may declare in this project, which kinds, and which tools their jobs may use
          (FS-294). Principals live here and nowhere else.''')
open(sc_p, "w", encoding="utf-8", newline="\n").write(sc)

ar = open(ar_p, encoding="utf-8").read()
ar = sub(ar, '''## Open

Nothing for section 1.''', '''### A hard boundary is a deployment, not a feature

Two parties that must not share infrastructure get two dromes, each with its own control plane,
store and logs. One drome makes no claim about another, and nothing in the specs requires it to,
because nothing inside one drome can test what another shares. A project is a soft boundary —
separate names, members, policy, budget, secrets and caches over one control plane — and drome
never presents it as more. Decided by the owner, 2026-09-21.

## Open

Nothing for section 1.''')
open(ar_p, "w", encoding="utf-8", newline="\n").write(ar)
print("vetting", vet, "erasure", erase, "| last FS:", list(mapping.values())[-1])

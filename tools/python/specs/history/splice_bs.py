# SPDX-License-Identifier: Apache-2.0
import re
sp = r"C:\Users\Admin\AppData\Local\Temp\claude\C--Projects-drome\58b2d924-4062-4e33-839b-7354a32e6e28\scratchpad"
new = open(sp + r"\bs_1_2_to_1_5.md", encoding="utf-8").read()

def sub(text, old, new_):
    assert text.count(old) == 1, old[:80]
    return text.replace(old, new_)

new = sub(new, '''    When "j1" is admitted
    Then <started>

    Examples:
      | runtime                               | required | started                                                   |
      | with every isolation feature          | full     | an attempt of "n1" starts, recorded with isolation "full" |
      | without one of its isolation features | partial  | an attempt of "n1" starts, recorded with isolation "partial" |
      | without one of its isolation features | full     | no attempt of "n1" starts                                 |''',
'''    When "j1" is admitted
    Then "n1" has <n> started attempts
    And every started attempt of "n1" is recorded with isolation "<recorded>"

    Examples:
      | runtime                               | required | n | recorded |
      | with every isolation feature          | full     | 1 | full     |
      | without one of its isolation features | partial  | 1 | partial  |
      | without one of its isolation features | full     | 0 | none     |''')

new = sub(new, '''    Given "n1" and "n2" are program nodes''',
'''    Given "j1" also has the node "n2"
    And "n1" and "n2" are program nodes''')

bs_p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
bs = open(bs_p, encoding="utf-8").read()
bs = sub(bs, "**Status: first area drafted, for the owner's review.** Created by claude-opus-5 at the owner's\ndirection, 2026-09-18. Nothing here is verified.",
         "**Status: section 1 drafted, for the owner's review.** Created by claude-opus-5 at the owner's\ndirection, 2026-09-18; section 1 completed 2026-09-19. Nothing here is verified.")

# Drop 1.1's own coverage table; one table for the whole section is generated below.
start = bs.index("**Coverage.** Every requirement from FS-1 to FS-24")
end = bs.index("**Steps in use.**")
bs = bs[:start] + bs[end:]
bs = bs.rstrip("\n") + "\n\n" + new.rstrip("\n") + "\n"

# Coverage, from the tags.
tagrows = re.findall(r"^\s*@BS-(\d+)((?: @FS-\d+)+)\s*$", bs, re.M)
rows = [(int(b), [f"FS-{x}" for x in re.findall(r"@FS-(\d+)", t)]) for b, t in tagrows]
covered = {f for _, fs in rows for f in fs}
missing = [f"FS-{n}" for n in range(1, 106) if f"FS-{n}" not in covered]
table = "\n".join(f"| BS-{b} | {', '.join(fs)} |" for b, fs in rows)
bs += f"""
## Coverage of section 1

Generated from the tags. Every requirement from FS-1 to FS-105 is exercised by at least one
scenario{': none is missing' if not missing else '; missing: ' + ', '.join(missing)}.

| Scenario | Requirements |
|---|---|
{table}
"""
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)

# FS: regenerate every Scenarios line from the tags.
trace = {}
for b, fs in rows:
    for f in fs:
        trace.setdefault(f, []).append(f"BS-{b}")
fs_p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
text = open(fs_p, encoding="utf-8").read()
text = re.sub(r"^- \*\*Scenarios:\*\* .*\n", "", text, flags=re.M)
lines = text.split("\n")
out, current, done = [], None, set()
for i, line in enumerate(lines):
    m = re.match(r"^#### (FS-\d+) ", line)
    if m:
        current = m.group(1)
    out.append(line)
    in_verify = any(l.startswith("- **Verify:**") for l in out[-10:])
    if current and current not in done and in_verify and line.strip() and i + 1 < len(lines) and lines[i + 1] == "":
        out.append("- **Scenarios:** " + ", ".join(trace.get(current, ["none — flagged"])) + ".")
        done.add(current)
text = "\n".join(out)
text = text.replace("state it for a single call, and all of them serve that sentence. The scenarios are in\n[BEHAVIOUR-SPECS.md](BEHAVIOUR-SPECS.md), 1.1.",
                    "state it for a single call, and all of them serve that sentence.")
open(fs_p, "w", encoding="utf-8", newline="\n").write(text)
print("scenarios:", len(rows), "requirements traced:", len(done), "missing:", missing)

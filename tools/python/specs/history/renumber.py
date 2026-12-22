# SPDX-License-Identifier: Apache-2.0
import re
sp = r"C:\Users\Admin\AppData\Local\Temp\claude\C--Projects-drome\58b2d924-4062-4e33-839b-7354a32e6e28\scratchpad"
new = open(sp + r"\fs_1_2_to_1_5.md", encoding="utf-8").read()

heads = re.findall(r"^#### (FS-\d+b?) ", new, re.M)
mapping = {old: f"FS-{25 + i}" for i, old in enumerate(heads)}
new = re.sub(r"FS-\d+b?\b", lambda m: mapping.get(m.group(0), m.group(0)), new)

fs_p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
fs = open(fs_p, encoding="utf-8").read()
tail = "### Open in 1.1\n\nNone at present.\n"
assert fs.endswith(tail)
fs = fs + "\n" + new

# FS-17 pointed at area 1.5 for where a new attempt starts.
old17 = "Where the new attempt starts from — afresh or from a checkpoint — is area 1.5."
assert old17 in fs
fs = fs.replace(old17, f"The new attempt starts afresh: {mapping['FS-89']}.")
open(fs_p, "w", encoding="utf-8", newline="\n").write(fs)
open(sp + r"\mapping.txt", "w").write("\n".join(f"{k} -> {v}" for k, v in mapping.items()))
print(len(mapping), "new requirements, last", list(mapping.values())[-1])
for k, v in mapping.items():
    if k != v: print(k, "->", v)

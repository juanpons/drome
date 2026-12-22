# SPDX-License-Identifier: Apache-2.0
p = r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md"
tail = open(r"C:\Users\Admin\AppData\Local\Temp\claude\C--Projects-drome\58b2d924-4062-4e33-839b-7354a32e6e28\scratchpad\fs_tail.md", encoding="utf-8").read()
s = open(p, encoding="utf-8").read()
i = s.index("#### FS-14 ")
s = s[:i] + tail
old = "- **Derivation node** — a node given no `acts` tool. How a node's kind is established is\n  area 1.2.\n"
assert old in s
s = s.replace(old, old + "- **Effect node** — a node given at least one `acts` tool.\n")
open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")

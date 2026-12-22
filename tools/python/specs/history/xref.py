# SPDX-License-Identifier: Apache-2.0
import re
fs = open(r"C:\Projects\drome\specs\FUNCTIONAL-SPECS.md", encoding="utf-8").read()
titles = dict(re.findall(r"^#### (FS-\d+) — (.*)$", fs, re.M))
sc = open(r"C:\Projects\drome\specs\SCHEMA.yaml", encoding="utf-8").read()
for line in sc.splitlines():
    for ref in re.findall(r"FS-\d+", line):
        print(f"{ref:7} {titles.get(ref, '??? MISSING')[:55]:57} | {line.strip()[:70]}")

# SPDX-License-Identifier: Apache-2.0
import re
from collections import OrderedDict
from gherkin.parser import Parser

from pathlib import Path

SPECS = Path(__file__).resolve().parents[3] / "specs"

bs_p = str(SPECS / "BEHAVIOUR-SPECS.md")
bs = open(bs_p, encoding="utf-8").read()

def norm(t):
    t = re.sub(r'"[^"]*"', '"…"', t)
    t = re.sub(r"\{[^}]*\}", "{json}", t)
    t = re.sub(r"<[^>]+>", "<…>", t)
    t = re.sub(r"\b\d+(\.\d+)?\b", "n", t)
    t = re.sub(r"\bP\d\b", "P<n>", t)
    for w in ("invocation", "record", "request", "attempt", "retry", "question", "entry"):
        t = re.sub(rf"\b{w[:-1] + 'ies' if w.endswith('y') else w + 's'}\b", w, t)
    return t

def rows(node):
    """An outline's steps are looked up with its Examples substituted, so the inventory lists
    what behave will resolve, not placeholder text nobody can define."""
    out = []
    for ex in node.get("examples") or []:
        head = [c["value"] for c in ex["tableHeader"]["cells"]]
        for body in ex.get("tableBody") or []:
            out.append(dict(zip(head, [c["value"] for c in body["cells"]])))
    return out or [None]


def substitute(text, row):
    if not row:
        return text
    for k, v in row.items():
        text = text.replace("<%s>" % k, v)
    return text


kinds = OrderedDict((k, OrderedDict()) for k in ("Given", "When", "Then"))
for block in re.findall(r"```gherkin\n(.*?)```", bs, re.S):
    feat = Parser().parse(block)["feature"]
    for child in feat["children"]:
        node = child.get("background") or child.get("scenario")
        last = "Given"
        for st in node["steps"]:
            kw = st["keyword"].strip()
            if kw in kinds:
                last = kw
            for row in rows(node):
                t = norm(substitute(st["text"], row))
                kinds[last].setdefault(t, 0)
                kinds[last][t] += 1

lines = ["## Steps in use", "",
         "Generated from the scenarios: every distinct step wording, with quoted values shown as",
         "`\"…\"`, numbers as `n`, JSON as `{json}` and plurals as the singular. An outline's",
         "steps are listed with its Examples substituted, because that is what behave looks up.",
         "Each line needs one step definition. Two lines that mean the same thing are a defect",
         "in the scenarios.", ""]
for k, d in kinds.items():
    lines.append(f"**{k}** ({len(d)})")
    lines.append("")
    for t in sorted(d):
        lines.append(f"- {t}")
    lines.append("")
section = "\n".join(lines)

# Remove 1.1's hand-written list; the generated one replaces it.
if "**Steps in use.** Each wording below needs one step definition." in bs:
    start = bs.index("**Steps in use.** Each wording below needs one step definition.")
    end = bs.index("### 1.2 Tool classes and the fence")
    bs = bs[:start] + bs[end:]
bs = bs.replace("scenario, so that each wording needs one step definition. The steps in use are listed under\n  each feature.",
                "scenario, so that each wording needs one step definition. The steps in use are listed at the\n  end of this file, generated from the scenarios.")
if "## Steps in use" in bs:
    bs = bs[:bs.index("## Steps in use")]
bs = bs.rstrip("\n") + "\n\n" + section
open(bs_p, "w", encoding="utf-8", newline="\n").write(bs)
print({k: len(d) for k, d in kinds.items()})

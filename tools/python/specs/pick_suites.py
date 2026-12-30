# SPDX-License-Identifier: Apache-2.0
"""Which suites a push runs, and its one verdict (FUNCTIONAL-SPECS.md, area 12.4).

    python pick_suites.py <ref> <commit> [--against <commit>]
    python pick_suites.py --verdict

The first prints the suites to run, one a line, and on standard error why. `<ref>` is the full ref
that was pushed. Run in the repository, with its history:

- **A tag `drome-v...`** runs every suite (FS-1004). A tag `<tool>-v...` runs that tool's; any other
  tag, every suite.
- **`refs/heads/main`**: each suite is picked by what changed since the commit it last passed at on
  main, which CI keeps as `refs/ci/passed/<suite>`; with none kept, it runs (FS-1002).
- **Any other ref** is a branch: by what changed since it left main (`origin/main`, or `main` where
  there is no such remote). `--against` names another commit to compare with.

What a changed file runs is FS-1001's, read from `tools/SUITES` at `<commit>`. Where git cannot say
what changed, every suite runs.

The second reads the environment variable NEEDS, the workflow's `toJson(needs)`: the job `pick`, whose
output `suites` names the suites picked with spaces between them, and a job for each suite. It exits 0
where every suite picked passed, or none was picked, and 1 otherwise, naming each at fault (FS-1003).

Standard library only.
"""
import json
import os
import subprocess
import sys

DROME = "drome"
LIST = "tools/SUITES"
# These decide what runs, so a change of theirs runs everything.
DECIDES = (LIST, "tools/python/specs/pick_suites.py", ".gitea/")
MAIN = "refs/heads/main"


class Unknown(Exception):
    """git could not say what changed."""


def git(*args):
    r = subprocess.run(["git", *args], capture_output=True)
    if r.returncode != 0:
        raise Unknown(f"git {' '.join(args)}: {r.stderr.decode('utf-8', 'replace').strip()}")
    return r.stdout.decode("utf-8", "surrogateescape")


def read_list(text):
    """(the tools, the paths no suite reads) of tools/SUITES."""
    tools, none = [], []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        kind, _, value = line.partition(" ")
        value = value.strip()
        if kind == "tool" and value and "/" not in value and value != DROME:
            tools.append(value)
        elif kind == "none" and value:
            none.append(value)
        else:
            sys.exit(f"FAIL {LIST}, line {n}: {line!r} is neither `tool <name>` nor `none <path>`")
    return tools, none


def under(path, entry):
    return path.startswith(entry) if entry.endswith("/") else path == entry


def suites_of(paths, tools, none):
    """The suites the changed `paths` run, drome's first and then the tools' in the list's order."""
    picked = set()
    for path in paths:
        if any(under(path, d) for d in DECIDES):
            return [DROME, *tools]
        tool = next((t for t in tools if path.startswith(f"tools/{t}/")), None)
        if tool:
            picked.add(tool)
        elif not any(under(path, n) for n in none):
            picked.add(DROME)
    return [s for s in (DROME, *tools) if s in picked]


def changed(base, commit):
    # --no-renames: a moved file counts at both its paths.
    return [p for p in git("diff", "--no-renames", "--name-only", "-z", base, commit, "--").split("\0") if p]


def commit_of(name):
    return git("rev-parse", "--verify", "--quiet", "--end-of-options", name + "^{commit}").strip()


def left_main(commit):
    for main in ("refs/remotes/origin/main", MAIN):
        try:
            return git("merge-base", commit_of(main), commit).strip()
        except Unknown as e:
            last = e
    raise last


def pick(ref, commit, against=None):
    """(the suites, why)."""
    tools, none = read_list(git("show", f"{commit}:{LIST}"))
    every = [DROME, *tools]
    if ref.startswith("refs/tags/"):
        tag = ref[len("refs/tags/"):]
        if tag.startswith("drome-v"):
            return every, "a release of drome"
        mine = [t for t in tools if tag.startswith(f"{t}-v")]
        return (mine, f"a release of {mine[0]}") if mine else (every, f"the tag {tag} is no release known here")
    if ref == MAIN and against is None:
        picked, why = [], []
        for suite in every:
            try:
                base = commit_of(f"refs/ci/passed/{suite}")
                runs = suite in suites_of(changed(base, commit), tools, none)
                why.append(f"{suite} last passed at {base[:7]}: " + ("changed since" if runs else "nothing of its since"))
            except Unknown:
                runs = True
                why.append(f"{suite} is not known to have passed on main")
            if runs:
                picked.append(suite)
        return picked, "; ".join(why)
    try:
        base = commit_of(against) if against else left_main(commit)
        paths = changed(base, commit)
    except Unknown as e:
        return every, f"what changed cannot be told: {e}"
    return suites_of(paths, tools, none), f"{len(paths)} files changed since {base[:7]}"


def verdict(needs):
    """(the lines to print, the suites at fault) of the workflow's `needs`."""
    lines, bad = [], []
    chosen = needs.get("pick") or {}
    if chosen.get("result") != "success":
        lines.append(f"FAIL pick: {chosen.get('result') or 'no result'}, so what had to run is not known")
        bad.append("pick")
    picked = ((chosen.get("outputs") or {}).get("suites") or "").split()
    for suite in dict.fromkeys([*picked, *(s for s in needs if s != "pick")]):
        result = (needs.get(suite) or {}).get("result") or "no result"
        if suite not in picked:
            lines.append(f"     {suite}: not picked ({result})")
        elif result == "success":
            lines.append(f"ok   {suite}: passed")
        else:
            lines.append(f"FAIL {suite}: {result}")
            bad.append(suite)
    return lines, bad


def main(argv):
    if argv == ["--verdict"]:
        lines, bad = verdict(json.loads(os.environ["NEEDS"]))
        print("\n".join(lines))
        print("the push fails: " + ", ".join(bad) if bad else "the push passes")
        return 1 if bad else 0
    if len(argv) not in (2, 4) or (len(argv) == 4 and argv[2] != "--against"):
        sys.exit(__doc__)
    try:
        suites, why = pick(argv[0], argv[1], argv[3] if len(argv) == 4 else None)
    except Unknown as e:
        sys.exit(f"FAIL {LIST} cannot be read at {argv[1]}: {e}")
    print(why, file=sys.stderr)
    print("runs " + (", ".join(suites) or "no suite"), file=sys.stderr)
    for s in suites:
        print(s)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

# SPDX-License-Identifier: Apache-2.0
"""Fails a pull request from the implementing session that changes what judges its code.

    python check_lock.py <base sha> <head sha>

Reads the pull request's author and head branch from PR_AUTHOR and PR_HEAD_REF, never from the
command line: a branch name is chosen by whoever pushed it, and a shell would expand it.

The implementing session is drome-coder, pushing to build/<area> (code/PLAN.md, "One account per
role"). Its pull requests may not change test/, specs/, tools/, .gitea/ or code/PLAN.md ("The scripts, and
what the lock covers"). Every other pull request passes, so the check can be required on main.

In the folder of a tool that `tools/SUITES` lists, only what judges the tool is locked: its test/,
specs/, tools/, METHOD.md, DESIGN.md and OPEN.md (FUNCTIONAL-SPECS.md, FS-1005). The list read is the
base's, not the pull request's; where the base has none, all of tools/ is locked.

One pull request of drome-coder's passes: academia's release's, from academia/<version>, whose only
changed file is tools/academia.pin (FUNCTIONAL-SPECS.md, FS-959; academia's FS-65).
"""
import os
import subprocess
import sys

CODER = "drome-coder"
# code/PLAN.md sits under code/ but says how the code is judged, so it is locked with the rest.
LOCKED = ("test/", "specs/", "tools/", ".gitea/", "code/PLAN.md")
# academia's release moves drome's pin from this branch, and nothing else (FS-959).
PIN, PIN_BRANCH = "tools/academia.pin", "academia/"
# The tools' folders, and what of each judges it.
SUITES = "tools/SUITES"
LOCKED_IN_A_TOOL = ("test/", "specs/", "tools/", "METHOD.md", "DESIGN.md", "OPEN.md")


def tools_of(base):
    """The folders of the tools listed at `base`, as `tools/<name>/`."""
    r = subprocess.run(["git", "show", f"{base}:{SUITES}"], capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        return ()
    entries = (line.split() for line in r.stdout.splitlines())
    return tuple(f"tools/{e[1]}/" for e in entries if len(e) == 2 and e[0] == "tool")


def locked(path, tools):
    for folder in tools:
        if path.startswith(folder):
            return path[len(folder):].startswith(LOCKED_IN_A_TOOL)
    return path.startswith(LOCKED)


def main(base, head):
    author = os.environ.get("PR_AUTHOR", "")
    ref = os.environ.get("PR_HEAD_REF", "")
    if not author or not ref:
        sys.exit("FAIL PR_AUTHOR and PR_HEAD_REF must be set")
    if author != CODER and not ref.startswith("build/"):
        print(f"ok   {author} from {ref} is not the implementing session")
        return 0
    # --no-renames: a file moved out of a locked folder counts as a change to that folder.
    # -z: a name with a space or an accent is read whole.
    changed = subprocess.run(["git", "diff", "--no-renames", "--name-only", "-z", f"{base}...{head}"],
                             capture_output=True, text=True, encoding="utf-8", check=True).stdout.split("\0")[:-1]
    if author == CODER and ref.startswith(PIN_BRANCH) and changed == [PIN]:
        print(f"ok   {author} from {ref} changes {PIN} alone: academia's release moves the pin")
        return 0
    tools = tools_of(base)
    touched = [p for p in changed if locked(p, tools)]
    for p in touched:
        print(f"FAIL {p} is locked against the implementing session")
    if touched:
        print(f"{len(touched)} failures: {author} from {ref} may not change {', '.join(LOCKED)}, "
              f"but a listed tool's own code")
        return 1
    print(f"ok   {len(changed)} files changed, none that judges the code")
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    sys.exit(main(*sys.argv[1:]))

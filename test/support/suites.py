# SPDX-License-Identifier: Apache-2.0
"""Area 12.4's support: the tools in drome's repository (BEHAVIOUR-SPECS.md, 12.4; FS-1000 to FS-1005).

- **"The scenario's repository"** is a git repository in the scenario's folder. The first commit of
  its `main` holds this repository's tools/SUITES, picker, lock and linux.yaml, and a file at each
  path the scenario names. Two are left out: where a file moves to, and a file of a folder the same
  pull request lists, which is a new folder's (FS-1005, "Verify"). It has a remote `origin`, a bare
  repository beside it, to which `main` is pushed.
- **"Changes F"** is one commit that adds a comment line to each file of F, or makes it where there
  is none. `"A", moved to "B"` moves A to B; `"tools/SUITES", listing "N"` adds `tool N` to the list.
- **"The picker is asked"** runs the scenario's repository's own pick_suites.py at the commit pushed,
  as CI's job `pick` does with the commit it checked out: the full ref and the commit as arguments,
  `--against` and a commit where the step names one to compare with. The suites are the lines of its
  standard output; exiting other than 0 is no answer.
- **"A suite passed"** at a commit: the push by which the suite's job in linux.yaml records it is
  read from that job, and done from that commit to `origin`; and what the job `pick` fetches is
  fetched before the picker is asked on `main`. A job with no such push fails the step.
- **A branch** leaves `main` at its first commit, and `main` then moves on by a change of a tool the
  scenario does not name, so that measuring from `main`'s newest commit differs from measuring from
  where the branch left it (FS-1002).
- **"The verdict"** is `pick_suites.py --verdict` with the environment variable NEEDS, as the job
  `suites` runs it: what Gitea's `toJson(needs)` gives, the job `pick` with its output `suites`, each
  name between spaces, and each other job the job `suites` needs, with its result: `success`,
  `failure`, `cancelled`, `skipped`, or, for one that gave none, an empty one. "Naming" a suite is
  naming it on a line that says FAIL, as every check of tools/python/specs does, since the verdict
  also prints the suites that are not at fault; and it names no other suite there.
- **"The lock checks the pull request"** is support/pins.py's `lock_checks`, in this repository.
- **tools/SUITES is read here on its own**, not with the picker's code, which it judges.
"""
import json
import os
import re
import subprocess
import sys
import uuid

import yaml

from support import pins

ROOT = pins.ROOT
DROME = "drome"
LIST = "tools/SUITES"
PICKER = "tools/python/specs/pick_suites.py"
LOCK = "tools/python/specs/check_lock.py"
LINUX = ".gitea/workflows/linux.yaml"
RELEASE = ".gitea/workflows/release.yaml"
MAIN = "main"
BRANCH = "work/x"
PICK, VERDICT = "pick", "suites"
CHANGED = b"# changed by the scenario\n"
RESULTS = {"passed": "success", "failed": "failure", "was cancelled": "cancelled", "was skipped": "skipped",
           "gave no result": ""}


def state(w):
    return w.proj.setdefault("suites", {})


# --- the list, and the workflows


def listed(root=ROOT):
    """(the tools, the paths no suite reads) of tools/SUITES."""
    tools, none = [], []
    for n, line in enumerate((root / LIST).read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            continue
        kind, _, value = line.strip().partition(" ")
        if kind not in ("tool", "none") or not value.strip():
            raise AssertionError(f"{LIST}, line {n}, is neither `tool <name>` nor `none <path>`: {line!r}")
        (tools if kind == "tool" else none).append(value.strip())
    return tools, none


def every_suite():
    return [DROME, *listed()[0]]


def jobs(workflow, root=ROOT):
    """{the job's name: the job} of a workflow."""
    got = yaml.safe_load((root / workflow).read_text(encoding="utf-8")).get("jobs")
    if not isinstance(got, dict):
        raise AssertionError(f"{workflow} has no jobs")
    return got


def needs_of(job):
    got = job.get("needs") or []
    return [got] if isinstance(got, str) else list(got)


def runs_of(job):
    return "\n".join(s.get("run") or "" for s in job.get("steps") or [])


def list_problems(tools, files, linux):
    """What is wrong with each listed tool having a folder and a job of its name."""
    out = [] if tools else [f"{LIST} lists no tool"]
    out += [f"there is no folder tools/{t}" for t in tools if not any(f.startswith(f"tools/{t}/") for f in files)]
    return out + [f"{LINUX} has no job {t}" for t in tools if t not in linux]


def unlisted_folders(tools, files, folder, manifest):
    """The folders of `folder` that hold a file called `manifest`, at any depth, and are not listed."""
    holders = {f[len(folder):].split("/", 1)[0] for f in files
               if f.startswith(folder) and "/" in f[len(folder):] and f.rsplit("/", 1)[1] == manifest}
    if not holders:
        raise AssertionError(f"no folder of {folder} holds a {manifest}")
    return sorted(holders - set(tools))


def none_problems(none, roots, but):
    """The `none` paths that are one of `roots` or under it, but those of `but` or under it."""
    as_folder = [(p, p.rstrip("/") + "/") for p in none]
    return [p for p, f in as_folder if f.startswith(tuple(roots)) and not f.startswith(tuple(but))]


def release_problems(release, suites):
    """What is wrong with the release workflow having a job for each suite, and building only after
    the verdict passes."""
    out = [f"it has no job {s}" for s in suites if s not in release]
    if VERDICT not in release:
        return out + [f"it has no job {VERDICT}, the verdict's"]
    out += [f"the verdict does not wait for {s}" for s in (PICK, *suites) if s not in needs_of(release[VERDICT])]
    if f"{PICKER} --verdict" not in runs_of(release[VERDICT]):
        out.append(f"the job {VERDICT} does not give the verdict")
    builds = [j for j in release if j not in (PICK, VERDICT, *suites)]
    if not builds:
        out.append("it has no job that builds")
    for name in builds:
        if VERDICT not in needs_of(release[name]):
            out.append(f"the job {name} does not need {VERDICT}")
        # With one of these, a job runs though one it needs failed.
        if re.search(r"\b(always|failure|cancelled)\s*\(", str(release[name].get("if") or "")):
            out.append(f"the job {name} runs whatever {VERDICT} gave: if: {release[name]['if']}")
    return out


# --- what a step's words name


FILE = re.compile(r'"([^"]+)"(?:, (moved to|listing) "([^"]+)")?')


def changes(text):
    """[(path, None | "moved to" | "listing", its object)] of the files a step changes."""
    text = text.removesuffix(" alone")
    got = [m.groups() for m in FILE.finditer(text)]
    if not got or re.sub(r",? and |, ", "", FILE.sub("", text)):
        raise AssertionError(f"the step changes files named in quotes, not {text!r}")
    return got


def suites_named(text):
    """The suites of `every suite`, `no suite`, or `"a" and "b"`, with or without `alone`."""
    if text == "every suite":
        return every_suite()
    if text == "no suite":
        return []
    got = re.findall(r'"([^"]+)"', text)
    unknown = [s for s in got if s not in every_suite()]
    if unknown or not got:
        raise AssertionError(f"the step names suites, not {text!r}: {unknown} are none")
    return got


# --- the scenario's repository


def new_repository(w, paths=()):
    """Makes the scenario's repository, its `main` holding a file at each of `paths`."""
    where = w.tmp / f"suites-{uuid.uuid4().hex[:8]}"
    repo, origin = where / "repo", where / "origin.git"
    repo.mkdir(parents=True)
    pins.git(where, "init", "-q", "--bare", str(origin))
    pins.git(repo, "init", "-q")
    pins.git(repo, "remote", "add", "origin", str(origin))
    for rel in (LIST, PICKER, LOCK, LINUX):
        write(repo, rel, (ROOT / rel).read_bytes())
    for rel in paths:
        if not (repo / rel).exists():
            write(repo, rel, f"# {rel}, as main has it\n".encode())
    state(w).update(repo=repo, branch=MAIN)
    state(w)["base"] = commit(w, "main")
    return repo


def the_repository(w):
    got = state(w).get("repo")
    if got is None:
        raise AssertionError("the scenario made no repository before this step")
    return got


def write(repo, rel, data):
    dest = repo / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)


def commit(w, message):
    """Commits everything on the branch checked out and pushes it to origin; the commit."""
    repo = the_repository(w)
    pins.git(repo, "add", "-A")
    pins.git(repo, "commit", "-q", "-m", message)
    pins.git(repo, "push", "-q", "origin", f"HEAD:refs/heads/{state(w)['branch']}")
    state(w)["head"] = pins.git(repo, "rev-parse", "HEAD")
    return state(w)["head"]


def change(w, files):
    """One commit that changes `files`, as changes() gives them."""
    repo = the_repository(w)
    for path, how, what in files:
        if how == "moved to":
            (repo / what).parent.mkdir(parents=True, exist_ok=True)
            pins.git(repo, "mv", path, what)
        elif how == "listing":
            write(repo, path, (repo / path).read_bytes().rstrip(b"\n") + f"\ntool {what}\n".encode())
        else:
            old = (repo / path).read_bytes() if (repo / path).exists() else b""
            write(repo, path, old + CHANGED)
    return commit(w, "change " + ", ".join(p for p, _, _ in files))


def base_paths(files):
    """The paths of a step's files that `main` holds before the change."""
    new = tuple(f"tools/{what}/" for _, how, what in files if how == "listing")
    return [p for p, _, _ in files if not (new and p.startswith(new))]


def switch(w, branch):
    pins.git(the_repository(w), "checkout", "-q", "-b", branch)
    state(w)["branch"] = branch


def main_moves_on(w, tool):
    """A commit of `main` after the branch left it, changing `tool` alone; the branch stays out."""
    repo, branch, head = the_repository(w), state(w)["branch"], state(w)["head"]
    pins.git(repo, "checkout", "-q", MAIN)
    state(w)["branch"] = MAIN
    change(w, [(f"tools/{tool}/moved-on.txt", None, None)])
    pins.git(repo, "checkout", "-q", branch)
    state(w).update(branch=branch, head=head)


def branch_changing(w, files):
    new_repository(w, base_paths(files))
    switch(w, BRANCH)
    return change(w, files)


def pull_request(w, branch, files):
    """A pull request in the scenario's repository, for support/pins.py's lock_checks."""
    repo = new_repository(w, base_paths(files))
    base = state(w)["base"]
    switch(w, branch)
    head = change(w, files)
    pins.state(w)["pr"] = {"repo": repo, "base": base, "head": head, "branch": branch}


def passed(w, suite):
    """Records that `suite` passed at the commit checked out, by the push its job in linux.yaml does."""
    job = jobs(LINUX).get(suite) or {}
    got = re.findall(r'^\s*git push origin "?([^"\s]+)"?\s*$', runs_of(job), re.M)
    if len(got) != 1:
        raise AssertionError(f"{LINUX}'s job {suite} records what it passed by one push, not {got}")
    pins.git(the_repository(w), "push", "-q", "origin", got[0])


def fetch_passed(w):
    """Fetches what the suites last passed at, as linux.yaml's job `pick` does."""
    got = re.findall(r'^\s*git fetch (?:--prune )?origin "?([^"\s]+)"?\s*$', runs_of(jobs(LINUX)[PICK]), re.M)
    if len(got) != 1:
        raise AssertionError(f"{LINUX}'s job {PICK} fetches what each suite passed by one fetch, not {got}")
    pins.git(the_repository(w), "fetch", "-q", "--prune", "origin", got[0])


# --- the picker, and its verdict


def run(repo, *args, env=None):
    r = subprocess.run([sys.executable, str(repo / PICKER), *args], cwd=str(repo), capture_output=True,
                       text=True, encoding="utf-8", timeout=120,
                       env=dict(os.environ, PYTHONIOENCODING="utf-8", **(env or {})))
    return {"status": r.returncode, "out": r.stdout, "err": r.stderr}


def ask(w, ref, against=None):
    """What the picker names for `ref` at the commit pushed; kept for the steps that read it."""
    args = [ref, state(w)["head"], *(["--against", against] if against else [])]
    got = run(the_repository(w), *args)
    if got["status"] != 0:
        raise AssertionError(f"the picker, asked {' '.join(args)}, gave no answer: {pins.said(got)}")
    got["suites"] = got["out"].split()
    state(w)["answer"] = got
    return got


def answer_problems(w, want):
    got = state(w).get("answer")
    if got is None:
        raise AssertionError("the picker was asked nothing before this step")
    return names_problems(got, want)


def names_problems(got, want):
    if sorted(got["suites"]) == sorted(want):
        return []
    return [f"it names {got['suites'] or 'no suite'}, not {want or 'no suite'} (it said {got['err'].strip()!r})"]


def give_verdict(w):
    s = state(w)
    if "picked" not in s or "results" not in s:
        raise AssertionError("the scenario gave no picked suites and results before this step")
    needs = {PICK: {"result": "success", "outputs": {"suites": f" {' '.join(s['picked'])} "}}}
    needs.update({suite: {"result": r, "outputs": {}} for suite, r in s["results"].items()})
    got = run(ROOT, "--verdict", env={"NEEDS": json.dumps(needs)})
    pins.state(w)["judged"] = dict(got, who="the verdict", at_fault=at_fault(got["out"] + got["err"], every_suite()))


def at_fault(text, suites):
    """The suites named on the lines that say FAIL."""
    lines = [line for line in text.splitlines() if line.startswith("FAIL")]
    return [s for s in suites if any(re.search(rf"(?<![\w-]){re.escape(s)}(?![\w-])", line) for line in lines)]


def results(text):
    """{suite: result} of `"a" passed and "b" failed`, `"a" passed and the others were skipped` or
    `every one was skipped`; a suite the step does not name was skipped, as one not picked is."""
    out = dict.fromkeys([j for j in needs_of(jobs(LINUX)[VERDICT]) if j != PICK], RESULTS["was skipped"])
    if sorted(out) != sorted(every_suite()):
        raise AssertionError(f"{LINUX}'s job {VERDICT} needs {sorted(out)}, not {sorted(every_suite())}")
    if text == "every one was skipped":
        return out
    for part in text.removesuffix(" and the others were skipped").split(" and "):
        m = re.fullmatch(r'"([^"]+)" (.+)', part)
        if not m or m.group(1) not in out or m.group(2) not in RESULTS:
            raise AssertionError(f"the step gives a suite's result, not {part!r}")
        out[m.group(1)] = RESULTS[m.group(2)]
    return out

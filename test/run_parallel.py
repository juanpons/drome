# SPDX-License-Identifier: Apache-2.0
"""The behaviour suite in parallel: its scenarios, outline rows included, split across behave
processes, and one report holding every scenario exactly once.

    python test/run_parallel.py [--workers N] [--durations FILE] [-o REPORT] [-- BEHAVE ARGS]

Run from the repository root, as `behave test` is. Each scenario already runs over a drome, a
state directory, a socket and doubles of its own (environment.py), so scenarios of different
workers share only the host and containerd's namespace.

- The scenarios are the ones `behave test --dry-run` lists, with any BEHAVE ARGS (`--tags`, say)
  applied to it and to every worker alike.
- They are dealt longest first, each to the worker with the least work so far, by the durations
  in FILE when it holds them: a previous behave JSON report, or what this runner wrote there
  last. A scenario FILE does not know counts as the longest known. After a clean run, FILE is
  rewritten with this run's durations, so the next run is balanced by them.
- `--workers 1` is the serial run: one behave over every scenario, in the order of the features.
- **A scenario that must run alone** (ALONE, by its tag) is not dealt: once every worker has
  ended, one more behave runs these, one after another, so that no other scenario of the run is
  on the host while each runs. BS-534 measures the host's CPUs on a quiet host and then on a
  loaded one, which the other workers' scenarios would make busy (issue #308). Nothing else of
  the run waits on them, and they are reported as any worker's are.
- **academia is taken from its pin** (tools/academia.pin) before any worker starts, as
  support/academia_pin.py says (FS-958): fetched from the registry and checked by its digest where
  containerd's namespace `drome` does not hold it. A digest that differs, or an image that cannot
  be fetched, stops the run there, with status 2, before any scenario runs.
- The report, `reports/behave.json` by default, is in the form behave writes and
  check_coverage.py reads, its features and scenarios in the order the dry run listed them.
  Each worker's own report, the scenarios it was given and its console output stay under
  `reports/parallel/`; drome's log for each scenario stays under `reports/drome/`.

Exit status: 0 if every scenario passed; 1 if every scenario has one result and some did not
pass, as behave's; 2 if the run is not clean — a worker that ended other than behave does, a
report that cannot be read, a scenario with no result or with two. Then the report is still
written, with what did arrive, and what is wrong is printed.

When this runner is stopped by SIGTERM, SIGHUP or SIGINT, it sends each worker SIGTERM and waits
for it, so that each stops what its scenario started (environment.py, support/reaper.py); on
Linux each worker is also sent SIGTERM if the runner dies, even by SIGKILL (`setpriv
--pdeathsig`). Issue #270.

Standard library only, as the doubles are.
"""
import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOT_RUN = {None, "", "skipped", "untested"}
# Scenarios run after the workers have ended, one after another, by tag: {tag: why}.
ALONE = {
    "BS-534": "measures the host's CPUs busy on a quiet host, which no other scenario may load (issue #308)",
}


def behave(*args):
    return [sys.executable, "-m", "behave", *args]


SETPRIV = shutil.which("setpriv") if sys.platform.startswith("linux") else None
WORKERS = []        # the workers running, stopped with the runner (issue #270)
STOP_WAIT = 120     # seconds a worker is given to stop its scenario's drome and doubles


def tied(cmd):
    """`cmd`, sent SIGTERM when this runner dies, where setpriv can do it."""
    return [SETPRIV, "--pdeathsig", "TERM", "--", *cmd] if SETPRIV else cmd


def stop_workers(sig, frame):
    for p in WORKERS:
        if p.poll() is None:
            try:
                p.send_signal(signal.SIGTERM)
            except OSError:
                pass
    deadline = time.time() + STOP_WAIT
    for p in WORKERS:
        try:
            p.wait(max(0.1, deadline - time.time()))
        except subprocess.TimeoutExpired:
            p.kill()
    signal.signal(sig, signal.SIG_DFL)
    os.kill(os.getpid(), sig)


def on_stop():
    """A signal the runner was started ignoring, as `nohup` ignores SIGHUP, stays ignored."""
    for name in ("SIGTERM", "SIGHUP", "SIGINT"):
        sig = getattr(signal, name, None)
        if sig is not None and signal.getsignal(sig) is not signal.SIG_IGN:
            signal.signal(sig, stop_workers)


def listed(behave_args):
    """Every scenario the suite would run, in order: [(feature file, location, name)], and the
    locations of those that run alone (ALONE)."""
    fd, out = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    try:
        r = subprocess.run(behave("test", "--dry-run", "--no-summary", "--no-snippets",
                                  "-f", "json", "-o", out, *behave_args),
                           cwd=ROOT, capture_output=True, text=True)
        try:
            features = json.loads(Path(out).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            sys.exit(f"behave's dry run gave no report (status {r.returncode}):\n"
                     f"{r.stdout[-3000:]}{r.stderr[-3000:]}")
    finally:
        os.unlink(out)
    # A dry run marks what it would run "untested", and what BEHAVE ARGS leave out "skipped".
    found = [(f["location"].rsplit(":", 1)[0], el["location"], el["name"])
             for f in features for el in f.get("elements") or []
             if el.get("type") == "scenario" and el.get("status") != "skipped"]
    twice = {loc for _, loc, _ in found if sum(1 for _, l, _ in found if l == loc) > 1}
    if twice:
        sys.exit(f"behave's dry run lists these scenarios twice: {sorted(twice)}")
    return found, alone_of(features)


def alone_of(features, tags=None):
    """The locations of the listed scenarios that carry a tag of `tags` (ALONE)."""
    tags = ALONE if tags is None else tags
    return {el["location"] for f in features for el in f.get("elements") or []
            if el.get("type") == "scenario" and el.get("status") != "skipped"
            and any(str(t).lstrip("@") in tags for t in el.get("tags") or [])}


def split(scenarios, alone, workers):
    """(the scenarios dealt to the workers, those run alone after them). The serial run runs
    every scenario alone already, in the features' order."""
    if workers == 1:
        return list(scenarios), []
    return ([s for s in scenarios if s[1] not in alone], [s for s in scenarios if s[1] in alone])


def duration(element):
    return sum(((s.get("result") or {}).get("duration") or 0) for s in element.get("steps") or [])


def durations_of(path):
    """{location or "file::name": seconds} from FILE: a behave report, or what save() wrote."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if isinstance(data, dict):
        return {k: float(v) for k, v in data.items() if isinstance(v, (int, float))}
    out = {}
    for f in data:
        for el in f.get("elements") or []:
            if el.get("type") == "scenario" and el.get("status") not in NOT_RUN:
                out[el["location"]] = out[key(el)] = duration(el)
    return out


def key(element, feature_file=None):
    file = feature_file or element["location"].rsplit(":", 1)[0]
    return f"{file}::{element['name']}"


def deal(scenarios, known, workers):
    """Longest first, each to the worker with the least so far. A scenario is looked up by its
    location, then by its file and name, which survive a line moving."""
    longest = max(known.values(), default=1.0)

    def cost(s):
        file, loc, name = s
        return known.get(loc, known.get(f"{file}::{name}", longest))
    shards = [[] for _ in range(workers)]
    load = [0.0] * workers
    for s in sorted(scenarios, key=cost, reverse=True):
        i = load.index(min(load))
        shards[i].append(s)
        load[i] += cost(s)
    order = {s[1]: n for n, s in enumerate(scenarios)}
    # Within a worker, the features' own order: behave runs a location list feature by feature.
    return [sorted(sh, key=lambda s: order[s[1]]) for sh in shards], load


def run(shards, behave_args, out_dir, first=1):
    """Starts a behave for each non-empty shard and waits for all; [(worker, status, report)].
    Workers are numbered from `first`."""
    procs = []
    for i, shard in enumerate(shards, first):
        if not shard:
            continue
        locations = out_dir / f"worker-{i}.locations"
        # behave reads a location list relative to the list's own folder: absolute is plainer.
        locations.write_text("".join(f"{(ROOT / loc).as_posix()}\n" for _, loc, _ in shard),
                             encoding="utf-8")
        report = out_dir / f"worker-{i}.json"
        if report.exists():
            report.unlink()
        console = open(out_dir / f"worker-{i}.log", "wb")
        cmd = behave(f"@{locations.relative_to(ROOT).as_posix()}", "-f", "json", "-o",
                     str(report.relative_to(ROOT).as_posix()), "-f", "progress", *behave_args)
        proc = subprocess.Popen(tied(cmd), cwd=ROOT, stdout=console, stderr=subprocess.STDOUT,
                                stdin=subprocess.DEVNULL)
        WORKERS.append(proc)
        procs.append((i, proc, console, report, len(shard), time.time()))
    done = []
    for i, p, console, report, n, started in procs:
        status = p.wait()
        console.close()
        print(f"worker {i}: {n} scenarios, behave exited {status}, {time.time() - started:.0f} s",
              flush=True)
        done.append((i, status, report))
    return done


def merge(scenarios, done):
    """The one report, and what is wrong with the run: [problem]."""
    problems, features, elements, count = [], {}, {}, {}
    for i, status, report in done:
        # behave exits 0 when every scenario passed and 1 when one did not; anything else,
        # a signal included, is a worker that did not finish as behave does.
        if status not in (0, 1):
            problems.append(f"worker {i}: behave exited {status}; see {report.with_suffix('.log')}")
        try:
            got = json.loads(report.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            problems.append(f"worker {i}: its report {report} cannot be read: {e}")
            continue
        for f in got:
            file = f["location"].rsplit(":", 1)[0]
            base = features.setdefault(file, dict(f, elements=[]))
            for el in f.get("elements") or []:
                if el.get("type") == "background":
                    if not base["elements"]:
                        base["elements"].append(el)
                elif el.get("type") == "scenario" and el.get("status") not in NOT_RUN:
                    count[el["location"]] = count.get(el["location"], 0) + 1
                    elements.setdefault(el["location"], el)
    wanted = {loc for _, loc, _ in scenarios}
    for file, loc, name in scenarios:
        n = count.get(loc, 0)
        if n != 1:
            problems.append(f"{loc} ({name}): {n} results, not 1")
    for loc in sorted(set(count) - wanted):
        problems.append(f"{loc}: a result for a scenario the dry run did not list")
    out = []
    for file in dict.fromkeys(f for f, _, _ in scenarios):
        if file not in features:
            continue
        feature = features[file]
        els = [elements[loc] for f, loc, _ in scenarios if f == file and loc in elements]
        feature["elements"] = feature["elements"][:1] + els
        feature["status"] = ("passed" if all(e.get("status") == "passed" for e in els)
                             else "failed")
        out.append(feature)
    return out, problems


def save(path, report):
    data = {}
    for f in report:
        file = f["location"].rsplit(":", 1)[0]
        for el in f["elements"]:
            if el.get("type") == "scenario":
                data[el["location"]] = data[key(el, file)] = round(duration(el), 3)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")


def first_error(element):
    for s in element.get("steps") or []:
        r = s.get("result") or {}
        if r.get("status") not in (None, "passed", "skipped", "untested"):
            msg = r.get("error_message") or ""
            msg = "\n".join(msg) if isinstance(msg, list) else str(msg)
            return f"{s.get('keyword', '')}{s.get('name', '')}: {msg.strip().splitlines()[0] if msg.strip() else r.get('status')}"
    return element.get("status")


def take_academia():
    """academia taken from tools/academia.pin before any worker starts (support/academia_pin.py,
    FS-958): False, the run stopped, where it cannot be fetched or its digest differs. Nothing is taken where
    DROME_ACADEMIA_IMAGE names another image, or where the host has no ctr, whose scenarios then
    fail as their steps find no image."""
    sys.path.insert(0, str(ROOT / "test"))
    from support import academia_pin as pin
    if os.environ.get(pin.IMAGE_ENV):
        print(f"academia: {os.environ[pin.IMAGE_ENV]}, as {pin.IMAGE_ENV} names it", flush=True)
        return True
    if shutil.which("ctr") is None:
        print("academia: no ctr on this host, so none is taken", flush=True)
        return True
    try:
        name, digest, downloaded = pin.take(say=lambda m: print(f"academia: {m}", flush=True))
    except pin.Stop as e:
        print(f"academia: the run stops before any scenario: {e}", flush=True)
        return False
    print(f"academia: {name}@{digest}" + ("" if downloaded else ", already in containerd"), flush=True)
    return True


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--workers", type=int, default=4, help="behave processes (default 4)")
    ap.add_argument("--durations", help="a previous report, or durations this runner saved; "
                                        "rewritten after a clean run")
    ap.add_argument("-o", "--outfile", default="reports/behave.json")
    ap.add_argument("behave_args", nargs="*", help="after --: passed to every behave")
    a = ap.parse_args()
    if a.workers < 1:
        ap.error("--workers must be at least 1")

    started = time.time()
    on_stop()
    scenarios, alone = listed(a.behave_args)
    if not take_academia():
        return 2
    dealt, last = split(scenarios, alone, a.workers)
    known = durations_of(a.durations) if a.durations else {}
    shards, load = deal(dealt, known, a.workers)
    out_dir = ROOT / "reports" / "parallel"
    out_dir.mkdir(parents=True, exist_ok=True)
    print(f"{len(scenarios)} scenarios over {sum(1 for s in shards if s)} workers"
          + (f", balanced by {a.durations}" if known else "")
          + (f"; then {len(last)} alone: {', '.join(loc for _, loc, _ in last)}" if last else ""),
          flush=True)

    done = run(shards, a.behave_args, out_dir)
    if last:
        done += run([last], a.behave_args, out_dir, first=len(shards) + 1)
    report, problems = merge(scenarios, done)
    outfile = ROOT / a.outfile
    outfile.parent.mkdir(parents=True, exist_ok=True)
    outfile.write_text(json.dumps(report, indent=2), encoding="utf-8")

    results = [el for f in report for el in f["elements"] if el.get("type") == "scenario"]
    not_passed = [el for el in results if el.get("status") != "passed"]
    print(f"\n{len(results) - len(not_passed)} scenarios passed, {len(not_passed)} did not, "
          f"of {len(scenarios)}, in {time.time() - started:.0f} s; report: {a.outfile}")
    for el in not_passed:
        print(f"  {el.get('status')}: {el['location']}  {el['name']}\n      {first_error(el)}")
    if problems:
        print("\nTHE RUN IS NOT CLEAN:")
        for p in problems:
            print(f"  {p}")
        return 2
    if a.durations:
        save(a.durations, report)
    return 1 if not_passed else 0


if __name__ == "__main__":
    sys.exit(main())

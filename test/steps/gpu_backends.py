# SPDX-License-Identifier: Apache-2.0
"""A GPU of another vendor: CUDA (BEHAVIOUR-SPECS.md, 7.7; ARCHITECTURE.md, "drome's API, from area
7.7"): a GPU names the host folders its units need and the backend it is driven by, an image of
another backend is refused before it is probed, a probe reports what the host cannot, and academia
computes on its image's backend in the precision the device has. academia's own part (BS-593 to
BS-596) was withdrawn in batch academia-pin (OQ-79, choice L).

The Background, the nodes given a GPU and "the pair of … is recorded" are area 7.6's
(steps/gpu_probes.py), and "the job runs" is steps/jobs.py's. How the scenarios are set up is
support/gpu_backends.py's docstring.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import gpu_backends as gb  # noqa: E402
from support import gpu_probes as gp  # noqa: E402
from support import projects as pj  # noqa: E402
from support import types  # noqa: E402,F401


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- what a GPU declares


@given('the GPU "{kind:Name}" declares the library folder "{name:Name}"')
def declares_library(context, kind, name):
    the("GPU", kind, gp.KIND)
    gb.declare_library(context.world, kind, name)


@given('the GPU "{kind:Name}" declares the backend "{backend:Name}"')
def declares_backend(context, kind, backend):
    the("GPU", kind, gp.KIND)
    gb.declare_backend(context.world, kind, backend)


# --- BS-585: the library folder in the units given the GPU


@given('"{node:Name}" is a program node given {n:d} GPU, running the image "{image:Name}", which reads '
       '"{path:Name}" and then writes a file into "{folder:Name}"')
def reader_node(context, node, n, image, path, folder):
    the("node", node, gp.NODE)
    the("GPUs", n, 1)
    the("file and folder", (path, folder), ("L/marker", "L"))
    gb.reader_node(context.world, image)


@given('"{node:Name}" is a program node given no GPU, running the image "{image:Name}", which looks for '
       '"{folder:Name}"')
def looker_node(context, node, image, folder):
    the("node", node, gb.NODE2)
    the("folder", folder, "L")
    gb.looker_node(context.world, image)


@then('"{node:Name}" read the content of "{file:Name}", and its write failed, the folder being read-only')
def read_not_written(context, node, file):
    w = context.world
    the("node", node, gp.NODE)
    the("file", file, "marker")
    lib = gb.library(w)
    got = gb.one_report(w, gb.LIB_READ, node)
    problems = []
    if got.get("content") != lib["content"]:
        problems.append(f"it read {got.get('content')!r}, not {lib['content']!r}")
    said = str(got.get("write"))
    if said == gb.WRITTEN:
        problems.append("its write succeeded")
    elif "read-only" not in said.lower():
        problems.append(f"its write failed saying {said!r}, which names no read-only file system")
    if (lib["path"] / gb.WRITTEN).exists():
        problems.append(f"{lib['path'] / gb.WRITTEN} is on the host")
    no_problems(f"{gb.not_built(w)}{node} reported {got}", problems)


@then('"{node:Name}" found no "{folder:Name}"')
def found_no(context, node, folder):
    w = context.world
    the("node", node, gb.NODE2)
    the("folder", folder, "L")
    got = gb.one_report(w, gb.LIB_LOOK, node)
    assert got.get("found") == "absent", (f"{node}, given no GPU, found {gb.library(w)['path']} in its "
                                          f"unit: it reported {got}")


@then('the hosts show "{kind:Name}" with the library folder "{name:Name}"')
def hosts_library(context, kind, name):
    w = context.world
    got, g = gb.shown(w, kind, "libraries")
    want = [gb.path_of(w, name)]
    assert got == want, f"hosts() shows {kind} with the libraries {got!r}, not {want}: {g}"


@then('the hosts show "{kind:Name}" with the backend "{backend:Name}"')
def hosts_backend(context, kind, backend):
    got, g = gb.shown(context.world, kind, "backend")
    assert got == backend, f"hosts() shows {kind} with the backend {got!r}, not {backend!r}: {g}"


@then('the hosts show "{kind:Name}" with a null backend')
def hosts_null_backend(context, kind):
    got, g = gb.shown(context.world, kind, "backend")
    assert got is None, f"hosts() shows {kind} with the backend {got!r}, not null: {g}"


# --- BS-586: a library folder that is not one


@when('drome is started with the GPU "{kind:Name}" declaring the library folder "{path:Name}"')
def started_with_library(context, kind, path):
    the("GPU", kind, gp.KIND)
    gb.start_with_library(context.world, kind, path)


@then('drome refuses to start, naming "{kind:Name}" and "{path:Name}"')
def refuses_to_start(context, kind, path):
    w = context.world
    got = gb.state(w).get("start")
    if got is None:
        raise AssertionError("drome was not started with a library folder before this step")
    if got["started"]:
        raise AssertionError(f"{gb.not_built(w)}drome started with {kind}'s library folder "
                             f"{got['path']!r}, which is not an absolute path to a folder")
    missing = [t for t in (kind, got["path"]) if t not in got["said"]]
    assert not missing, (f"drome refused to start without naming {missing}: it said "
                         f"{got['said'].strip()[-800:]!r}")


# --- BS-587 to BS-589: the backend


@when('the job is submitted')
def job_submitted(context):
    """j1 submitted, its answer kept whatever it is; nothing is run on."""
    w = context.world
    w.ensure_reporter()
    w.complete_nodes()
    if w.policy is not None:
        w.apply([w.policy_manifest()])
    got = w.submit([w.job_manifest()])[0]
    if got.get("outcome") == "admitted" and got.get("job"):
        w.job_id = got["job"]
        w.on_admitted(w.api)


@then('the job is rejected "{code:Name}", naming "{node:Name}", "{image:Name}", "{ours:Name}", '
      '"{theirs:Name}" and "{kind:Name}"')
def rejected_mismatch(context, code, node, image, ours, theirs, kind):
    w = context.world
    the("image", image, gp.state(w).get("first_image"))
    answer = (w.answer or [{}])[-1]
    ref, digest = gp.image(w, image)
    try:
        pj.refused_with(answer, w.job_name, code, node, kind)
    except AssertionError as e:
        raise AssertionError(f"{gb.not_built(w)}{e}") from None
    text = pj.reasons_text(answer)
    problems = [] if gp.names_image(text, ref, digest) else [f"it does not name the image ({ref} or {digest})"]
    rest = gb.without_image(text, ref, digest)
    problems += [f"it does not name the backend {b}" for b in (ours, theirs) if not gb.word_in(b, rest)]
    no_problems(f"drome refused {w.job_name} with the reasons {answer.get('reasons')!r}", problems)


@then('no probe is recorded')
def no_probe(context):
    found = gp.probes(context.world)
    assert not found, f"a probe was recorded for an image refused before any probe: {found}"


def pair_results(w, image, kind):
    _, digest = gp.image(w, image)
    return gp.of_pair(gp.probes(w), digest, gp.facts_of(w, kind)), digest


@then('one probe is recorded, "{result:Name}", for the pair of "{image:Name}" and "{kind:Name}"')
def one_probe_for(context, result, image, kind):
    w = context.world
    got, digest = pair_results(w, image, kind)
    assert len(got) == 1, (f"gpu_probes() lists {len(got)} results for the pair of {digest} and "
                           f"{gp.facts_of(w, kind)}, not one: {gp.probes(w)}")
    assert got[0].get("result") == result, f"the pair's probe is {got[0]}, not {result}"
    gb.state(w)["probe"] = got[0]


@then('the attempt of "{node:Name}" starts')
def attempt_starts(context, node):
    w = context.world
    the("node", node, gp.NODE)
    gp.wait_started(w, w.job_name)


# --- BS-590: a probe's reported facts


def the_probe(w):
    got = gb.state(w).get("probe")
    if got is None:
        raise AssertionError("no probe was found recorded before this step")
    return got


@then('the probes show it reporting the facts "{a:Name}" as "{av}" and "{b:Name}" as "{bv}"')
def reporting_facts(context, a, av, b, bv):
    w = context.world
    got = gb.reported(w, the_probe(w))
    assert got == {a: av, b: bv}, f"the probe reported {got!r}, not {{{a!r}: {av!r}, {b!r}: {bv!r}}}"


@then('the probes show it reporting no facts')
def reporting_none(context):
    w = context.world
    got = gb.reported(w, the_probe(w))
    assert got is None, f"the probe reported {got!r}, not null"


# --- BS-591: a GPU with no facts, probed again after each start


# "drome is restarted" is steps/crashes.py's, which with drome running stops it first.


@when('a job running "{image:Name}" on "{kind:Name}" runs')
def job_on_runs(context, image, kind):
    w = context.world
    gb.state(w)["ran"] = (gp.JOB, image, kind)
    gp.run_other(w, gp.JOB, image, kind)


@then('the probes list {n:d} result for the pair of "{image:Name}" and "{kind:Name}", each "{result:Name}"')
def probes_list_one(context, n, image, kind, result):
    probes_list(context, n, image, kind, result)


@then('the probes list {n:d} results for the pair of "{image:Name}" and "{kind:Name}", each "{result:Name}"')
def probes_list(context, n, image, kind, result):
    w = context.world
    got, digest = pair_results(w, image, kind)
    problems = [] if len(got) == n else [f"it lists {len(got)} results, not {n}"]
    problems += [f"{p.get('probe')} is {p.get('result')!r}" for p in got if p.get("result") != result]
    no_problems(f"{gb.not_built(w) if kind == gp.KIND2 else ''}gpu_probes() lists for the pair of "
                f"{digest} and {gp.facts_of(w, kind)} {got}", problems)


@then('the attempt starts')
def the_attempt_starts(context):
    w = context.world
    ran = gb.state(w).get("ran")
    if not ran:
        raise AssertionError("no job was run before this step")
    gp.wait_started(w, ran[0])

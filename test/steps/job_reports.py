# SPDX-License-Identifier: Apache-2.0
"""A job's report: the strength of the contract on every edge (BS-171; ARCHITECTURE.md, "drome's
API, from area 4.5", "The job's report"). Sections 5.6 and 5.7 add their figures beside
`coverage`, and read the report through the same step.

- **A job of three edges** is three program producers, "p1", "p2" and "p3", whose output
  contracts are of the strengths `schema`, `invariants` and `executable`, each holding what backs
  it (support/contracts.py, "holding"), and a consumer "n1", the job's result, a program that
  declares each of their outputs as an input. So each edge is from a node to "n1", and its
  strength is its producer's contract as admitted.
- **An input from a declared source** is a Dataset "n1" declares as an input, registered public
  and trusted, with one item of the scenario's own imported into it; its edge has `none`.
- **The report is read once the job has settled**, so that it is read of a job that ran. The
  report lists an edge whether or not it has carried anything, so this changes nothing the
  scenario asserts.

An entry names its reading node under `to`, and its source under `from` as `{"node"}`,
`{"dataset"}` or `{"import"}`. A name is compared without a version, should drome give one.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import contracts as ct  # noqa: E402
from support import growth as gr  # noqa: E402
from support import programs, types  # noqa: E402,F401
from support.records import name_of  # noqa: E402
from support.world import TRUSTED_SOURCE  # noqa: E402

CONSUMER = "n1"
# The producers of BS-171's three edges, each with the strength of its output contract.
PRODUCERS = {"p1": "schema", "p2": "invariants", "p3": "executable"}


def of_job(w, job):
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")


def coverage(w):
    """The report's `coverage`, each entry checked for the shape ARCHITECTURE.md gives it."""
    report = w.job_report
    if report is None:
        raise AssertionError("the report of the job was not read before this step")
    if not isinstance(report, dict) or not isinstance(report.get("coverage"), list):
        raise AssertionError(f"the report of {w.job_name} holds no list under \"coverage\": "
                             f"{report!r}")
    for e in report["coverage"]:
        src = e.get("from") if isinstance(e, dict) else None
        if not (isinstance(src, dict) and len(src) == 1
                and next(iter(src)) in ("node", "dataset", "import")
                and "to" in e and "strength" in e):
            raise AssertionError(f"an entry of the coverage of {w.job_name} is not "
                                 f"{{\"to\", \"from\": {{\"node\" | \"dataset\" | \"import\"}}, "
                                 f"\"strength\"}}: {e!r}")
    return report["coverage"]


def edge(entry):
    """An entry as (to, kind of source, source), names without a version."""
    (kind, src), = entry["from"].items()
    return name_of(entry["to"]), kind, name_of(src)


def listed(w, kind, src):
    """The entries of the coverage for the edge from `src`, of `kind`, to the consumer."""
    return [e for e in coverage(w) if edge(e) == (CONSUMER, kind, src)]


# --- the job


@given('a job "{job:Name}" of three edges whose contracts are schema, invariants and executable')
def job_of_three_edges(context, job):
    w = context.world
    w.job_name, w.node_name = job, CONSUMER
    w.node = {}
    w.program(CONSUMER, programs.done())
    w.node["tools"] = []
    w.emitted[CONSUMER] = b'"done"'
    for node, strength in PRODUCERS.items():
        text = f'{{"answer": "{node}"}}'
        spec = w.program(node, programs.emit(text))
        spec["tools"] = []
        spec["output"] = ct.holding(w, strength)
        w.emitted[node] = text.encode()
    w.inputs[CONSUMER] = list(PRODUCERS)
    w.coverage_expected = dict(PRODUCERS)


@given('"{job:Name}" also reads an input from the declared source "{name:Name}"')
def also_reads_source(context, job, name):
    """"n1" declares the Dataset `name` as an input, one item imported into it."""
    w = context.world
    of_job(w, job)
    if name not in w.datasets:
        gr.dataset(w, name, dict(TRUSTED_SOURCE))
    declared = w.dataset_inputs.setdefault(CONSUMER, [])
    if name not in declared:
        declared.append(name)


# --- the report


@when('the report of "{job:Name}" is read')
def report_read(context, job):
    """Once the job is admitted and has settled: `view(job=job, show='report')`, as the client gives it."""
    w = context.world
    of_job(w, job)
    w.ensure_applied()
    w.settle()
    w.job_report = w.api.view(job=w.job_id, show="report")


@then('it lists all three edges with those strengths')
def lists_three_edges(context):
    """Each edge from a producer to "n1" once, with its producer's strength; and no edge from a
    node that is not one of them, since such an entry would be wrong (FS-242)."""
    w = context.world
    want = w.coverage_expected
    if not want:
        raise AssertionError("the scenario declared no job of three edges")
    wrong = []
    for node, strength in want.items():
        found = listed(w, "node", node)
        got = [e.get("strength") for e in found]
        if got != [strength]:
            wrong.append(f"{node} -> {CONSUMER}: listed with {got or 'nothing'}, not once with "
                         f"{strength!r}")
    extra = [e for e in coverage(w) if edge(e)[1] == "node"
             and edge(e) not in {(CONSUMER, "node", n) for n in want}]
    if extra:
        wrong.append(f"edges the job does not have: {extra}")
    assert not wrong, (f"the coverage of {w.job_name} is wrong (FS-242):\n  " + "\n  ".join(wrong)
                       + f"\nthe report: {w.job_report}")


@then('it lists the edge from "{name:Name}" with the strength "{strength:Name}"')
def lists_source_edge(context, name, strength):
    """The edge from the Dataset `name` to "n1" once, with `strength`; and no other edge from
    outside the job's nodes."""
    w = context.world
    if name not in (w.dataset_inputs.get(CONSUMER) or []):
        raise AssertionError(f"{CONSUMER} declares no input from {name}")
    found = listed(w, "dataset", name)
    got = [e.get("strength") for e in found]
    extra = [e for e in coverage(w) if edge(e)[1] != "node"
             and edge(e) != (CONSUMER, "dataset", name)]
    assert got == [strength] and not extra, (
        f"the coverage of {w.job_name} lists the edge from {name} with {got or 'nothing'}, not "
        f"once with {strength!r}" + (f", and edges the job does not have: {extra}" if extra else "")
        + f" (FS-242)\nthe report: {w.job_report}")

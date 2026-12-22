# SPDX-License-Identifier: Apache-2.0
"""Artifacts drome does not hold in memory (BEHAVIOUR-SPECS.md, 7.10; ARCHITECTURE.md, "drome's API,
from area 7.10"), in batch fixes-14: drome's peak resident memory grows by less than 256 MiB while
it handles an artifact of 1 GiB in each of seven ways (BS-706), and a drome_read of an artifact
larger than the spill limit gives its head, its tail and its own digest (BS-707).

How each handling is set up, and where each ends, is support/big_artifacts.py's docstring. Each
When runs its job to that end; the Then reads the memory of the drome process the scenario started.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import big_artifacts as ba  # noqa: E402
from support import types  # noqa: E402,F401


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


# --- BS-706: drome's memory does not grow by the size of an artifact it handles


@given("drome's peak resident memory is noted")
def peak_noted(context):
    ba.note_peak(context.world)


@when('a job registers a test weights artifact of {n:d} GiB as the next version of the Model '
      '"{model:Name}", its comparison runs, and the owner allows it')
def registers_weights(context, n, model):
    ba.registration(context.world, model, n * ba.GIB)


@when('a program node declaring no output contract emits {n:d} GiB of random bytes, and its output is '
      'published')
def emits_random(context, n):
    size = n * ba.GIB
    ba.program_hands_over(context.world, ba.random_of_size(size), size, None)


@when('a program node whose output contract is the check "{check:Name}" emits one JSON string of '
      '{n:d} GiB, and its output is published')
def emits_json_string(context, check, n):
    the("built-in Check", check, ba.JSON_CHECK)
    size = n * ba.GIB
    ba.program_hands_over(context.world, ba.json_string_of_size(size), size,
                          {"strength": "executable", "checks": [check]})


@when('a derivation node on "{model:Name}" whose input is an artifact of {n:d} GiB of text makes its '
      'first request')
def input_first_request(context, model, n):
    the("test model", model, ba.op.MODEL)
    ba.input_then_first_request(context.world, n * ba.GIB)


@when('an amending derivation node on "{model:Name}" whose first attempt published {n:d} GiB as its '
      'output "{output:Name}" starts its second attempt and makes its first request')
def amending_first_request(context, model, n, output):
    the("test model", model, ba.op.MODEL)
    ba.amending_second_attempt(context.world, n * ba.GIB, output)


@when('a derivation node on "{model:Name}", under a policy that spills results over {limit:d} bytes, '
      'reads an artifact of {n:d} GiB with drome_read')
def reads_gib(context, model, limit, n):
    the("test model", model, ba.op.MODEL)
    the("spill limit", limit, ba.SPILL["limitBytes"])
    ba.reads_with_drome_read(context.world, n * ba.GIB)


@when('a judge ranks the two candidates of "{node:Name}", each {n:d} GiB of text')
def judge_ranks_two(context, node, n):
    ba.ranked_candidates(context.world, node, 2, n * ba.GIB)


@then("drome's peak resident memory has grown by less than {n:d} MiB")
def peak_grown_less(context, n):
    grown, before, now = ba.grown_mib(context.world)
    assert grown < n, (f"drome's peak resident memory grew by {grown:.0f} MiB, from {before:.0f} to "
                       f"{now:.0f}, while it handled the artifact; the scenario expects less than {n} "
                       "(FS-727)")


# --- BS-707: a read of a large artifact gives its head, its tail and its own reference


@given('"{alias:Name}" is an artifact of {size:d} bytes that the attempt of "{node:Name}" may read')
def big_for_attempt(context, alias, size, node):
    ba.attempt_may_read(context.world, node, alias, size)


@given('"{alias:Name}" is an artifact of {size:d} bytes that the acceptance judge of "{job:Name}" may '
       'read')
def big_for_judge(context, alias, size, job):
    ba.judge_may_read(context.world, job, alias, size)


@when('the attempt of "{node:Name}" reads "{alias:Name}" with drome_read')
def attempt_reads(context, node, alias):
    w = context.world
    the("reading node", node, ba.the_big(w, alias).get("node"))
    ba.read_request(w, alias, ba.READER_ATTEMPT)


@when('the acceptance judge of "{job:Name}" reads "{alias:Name}" with drome_read')
def judge_reads(context, job, alias):
    w = context.world
    the("job", job, w.job_name)
    ba.read_request(w, alias, ba.READER_JUDGE)


def carries_head_and_tail(w, alias, n, who):
    b = ba.the_big(w, alias)
    e, s = ba.spilled_in(b)
    problems = ba.head_tail_problems(b, e, s, n)
    assert not problems, (f"the result of the drome_read of {alias} in request {e.get('n')} of {who} "
                          "(FS-728): " + "; ".join(problems))
    ba.state(w)["reference"] = s.get("reference")


@then('the next request of the attempt of "{node:Name}" carries exactly the first and last {n:d} bytes '
      'of "{alias:Name}" and a reference')
def attempt_request_carries(context, node, n, alias):
    carries_head_and_tail(context.world, alias, n, f"the attempt of {node}")


@then('the next request of the acceptance judge of "{job:Name}" carries exactly the first and last '
      '{n:d} bytes of "{alias:Name}" and a reference')
def judge_request_carries(context, job, n, alias):
    carries_head_and_tail(context.world, alias, n, f"the acceptance judge of {job}")


@then('that reference is the digest of "{alias:Name}"')
def reference_is_digest(context, alias):
    w = context.world
    b = ba.the_big(w, alias)
    ref = ba.state(w).get("reference")
    if ref is None:
        raise AssertionError("no reference was found in a request before this step")
    assert ref == b["digest"], (f"the reference is {ref}, not the digest of {alias}, {b['digest']}: "
                                "another artifact stands for the whole (FS-728)")


@then('the stored result of that call is smaller than {n:d} bytes')
def stored_result_smaller(context, n):
    w = context.world
    call, data = ba.stored_result(w)
    assert len(data) < n, (f"the stored result of the call {call} is {len(data)} bytes, not smaller "
                           f"than {n}: drome stored the artifact's text again (FS-728)")

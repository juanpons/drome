# SPDX-License-Identifier: Apache-2.0
"""Adding a Dataset's items from a session (BEHAVIOUR-SPECS.md, 5.19; ARCHITECTURE.md, "drome's
API, from area 5.19"): the MCP server's `dataset_import` adds one item as the API's import does
and refuses more than 1 MiB of text, and `drome dataset import` streams files in order and stops at
the first refusal.

How the scenarios are set up is support/session_imports.py's docstring.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import datasets as ds  # noqa: E402
from support import projects as pj  # noqa: E402
from support import session_imports as si  # noqa: E402
from support import types  # noqa: E402,F401


def the(what, got, want):
    if got != want:
        raise AssertionError(f"the scenario's {what} is {want}, not {got}")


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


@given('the Dataset "{name:Name}" holds no items')
def holds_none(context, name):
    si.background(context.world, name)


# --- the MCP server's dataset_import (BS-573, BS-574)


@when('"{who:Name}" calls "{tool:Name}" with the Dataset "{name:Name}" and the text "{a}", and then '
      'with "{b}"')
def calls_twice(context, who, tool, name, a, b):
    the("caller", who, pj.OWNER)
    the("tool", tool, si.TOOL)
    si.call(context.world, name, a)
    si.call(context.world, name, b)


@when('"{who:Name}" calls "{tool:Name}" with the Dataset "{name:Name}" and {n:d} bytes of text')
def calls_bytes(context, who, tool, name, n):
    the("caller", who, pj.OWNER)
    the("tool", tool, si.TOOL)
    si.call(context.world, name, "x" * n)


@when('"{who:Name}" calls "{tool:Name}" with the Dataset "{name:Name}" and the text "{text}"')
def calls_text(context, who, tool, name, text):
    the("caller", who, pj.OWNER)
    the("tool", tool, si.TOOL)
    si.call(context.world, name, text)


@then('the answers give versions {v1:d} and {v2:d} and items {i1:d} and {i2:d}, each digest the '
      'SHA-256 of its text')
def answers_give(context, v1, v2, i1, i2):
    got = si.calls(context.world)
    the("calls", len(got), 2)
    problems = []
    for c, v, i in zip(got, (v1, v2), (i1, i2)):
        bad = si.answer_problems(c["result"], si.sha(c["text"].encode("utf-8")), c["dataset"], v, i)
        problems += [f"the answer for {c['text']!r}: {p}" for p in bad]
    no_problems(si.TOOL, problems)


@then('item {n:d} of "{name:Name}" has the second digest and the labels "{declared:Name}" declares')
def item_has(context, n, name, declared):
    the("Dataset", declared, name)
    w = context.world
    second = si.calls(w)[1]
    rec = ds.item(w, n, name)
    problems = []
    want = si.sha(second["text"].encode("utf-8"))
    if rec.get("digest") != want:
        problems.append(f"its digest is {rec.get('digest')!r}, not {want}")
    problems += si.labels_problems(rec.get("labels"))
    no_problems(f"item {n} of {name} is {rec}", problems)


@then('the result is an error "{code:Name}", naming {limit:d} and {size:d}')
def error_too_large(context, code, limit, size):
    result = si.calls(context.world)[-1]["result"]
    doc = result.get("json") if isinstance(result.get("json"), dict) else {}
    problems = [] if result.get("isError") else ["isError is not true"]
    if doc.get("error") != code:
        problems.append(f"its error is {doc.get('error')!r}, not {code}")
    for k, v in (("limit", limit), ("size", size)):
        if doc.get(k) != v:
            problems.append(f"its {k} is {doc.get(k, 'missing')!r}, not {v}")
    no_problems(f"{si.TOOL} answered {result.get('text', '')[:300]!r}", problems)


@then('the result is an error as the API refuses it, naming "{name}"')
def error_as_api(context, name):
    result = si.calls(context.world)[-1]["result"]
    doc = result.get("json") if isinstance(result.get("json"), dict) else {}
    problems = [] if result.get("isError") else ["isError is not true"]
    if not doc.get("error") or "reasons" not in doc:
        problems.append("its text is not the API's {\"error\", \"reasons\"}")
    if name not in si.error_text(result):
        problems.append(f"it does not name {name}")
    no_problems(f"{si.TOOL} answered {result.get('text', '')[:300]!r}", problems)


@then('"{name:Name}" holds no items')
def still_none(context, name):
    no_problems(f"{name} gained items", si.no_items_problems(context.world, name))


# --- the CLI's drome dataset import (BS-575, BS-576)


@given('the files "{a}" of {sa}, "{b}" of {sb} and "{c}" of {sc}')
def three_files(context, a, sa, b, sb, c, sc):
    w = context.world
    for name, words in ((a, sa), (b, sb), (c, sc)):
        si.random_file(w, name, si.size_of(words))
    si.state(w)["order"] = [a, b, c]


@given('the file "{a}" and the file "{b}"')
def two_files(context, a, b):
    w = context.world
    for name in (a, b):
        si.make_file(w, name, si.nonce_text(name))


@when('"{who:Name}" runs "drome dataset import {args:Name}"')
def runs(context, who, args):
    the("user", who, pj.OWNER)
    si.run(context.world, f"drome dataset import {args}")


@then('"{name:Name}" holds items {first:d} to {last:d} in that order, in one version, each digest the '
      'SHA-256 of its file')
def holds_in_order(context, name, first, last):
    w = context.world
    files = si.ran(w)["args"][1:]
    the("items", (first, last), (1, len(files)))
    digests = si.state(w)["files"]
    problems = []
    for n, f in enumerate(files, start=first):
        rec = ds.item(w, n, name)
        if rec.get("digest") != digests[f]:
            problems.append(f"item {n} is {rec.get('digest')!r}, not {f}'s {digests[f]}")
    problems += si.one_version_problems(w, name, list(range(first, last + 1)))
    no_problems(f"{name}, after {si.said(si.ran(w))}", problems)


@then('the command printed one answer naming the three, and exited {status:d}')
def printed_one_answer(context, status):
    w = context.world
    got = si.ran(w)
    files = got["args"][1:]
    the("files", len(files), 3)
    problems = [] if got["status"] == status else [f"it exited {got['status']}, not {status}"]
    problems += si.one_answer_problems(got, [si.state(w)["files"][f] for f in files])
    no_problems(si.said(got), problems)


@then('its peak resident memory stayed below {n:d} MiB')
def peak_below(context, n):
    got = si.ran(context.world)
    if got["peak_kib"] is None:
        raise AssertionError(f"{si.TIME} gave no peak resident memory for the command ({si.said(got)})")
    peak = got["peak_kib"] / 1024
    assert peak < n, f"the command's peak resident memory was {peak:.1f} MiB, not below {n} MiB ({si.said(got)})"


@then('the command exited {status:d}, naming "{name}"')
def exited_naming(context, status, name):
    got = si.ran(context.world)
    problems = [] if got["status"] == status else [f"it exited {got['status']}, not {status}"]
    if name not in got["stdout"] + got["stderr"]:
        problems.append(f"it does not name {name}")
    no_problems(si.said(got), problems)


@then("the command exited {status:d}, printing the API's refusal naming \"{name}\" once")
def exited_refusal(context, status, name):
    got = si.ran(context.world)
    problems = [] if got["status"] == status else [f"it exited {got['status']}, not {status}"]
    docs = [d for d in si.json_lines(got["stdout"] + "\n" + got["stderr"]) if isinstance(d, dict)]
    refusals = [d for d in docs if d.get("error") and "reasons" in d]
    if len(refusals) != 1:
        problems.append(f"it printed {len(refusals)} refusals as the API gives them, not one")
    elif name not in str(refusals[0]):
        problems.append(f"its refusal, {refusals[0]}, does not name {name}")
    answers = [d for d in docs if d.get("digest")]
    if answers:
        problems.append(f"it printed answers for files it added: {answers}")
    no_problems(si.said(got), problems)

# SPDX-License-Identifier: Apache-2.0
"""A Model's weights as an input (BEHAVIOUR-SPECS.md, 7.4; ARCHITECTURE.md, "drome's API, from area
7.4", "A Model's weights as an input" and "Artifacts of model size"): the Background, a node reading
a Model version's weights, resolved at admission, the jobs admission rejects, the labels reading
them carries, and an artifact of 16 GiB through import, a unit and an output.

How the scenarios are set up is support/academia.py's docstring. What drome refuses is read from
apply()'s answer with the reasons its codes give: `model-has-no-weights`, `model-input-on-agent`
and `weights-not-stored`, each naming what the scenario names.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import academia as ac  # noqa: E402
from support import programs  # noqa: E402
from support import types  # noqa: E402,F401


def first(w, name):
    if name != w.node_name:
        raise AssertionError(f"{name} is not the scenario's node, {w.node_name}")


# --- BS-514, BS-515: the weights of the version resolved at admission


@given('"{node:Name}" is a program node reading the model "{ref:Name}"')
def reading_model(context, node, ref):
    ac.reader(context.world, node, ref, ac.reports_inputs(node))


@given('"{node:Name}" is a program node reading the model "{ref:Name}", and its job is admitted')
def reading_model_admitted(context, node, ref):
    w = context.world
    ac.reader(w, node, ref, ac.reports_inputs(node, gate=True))
    ac.admit_held(w, node)


@given('"{user:Name}" applies a version {v:d} of "{model:Name}" with other weights')
def applies_other_weights(context, user, v, model):
    w = context.world
    if user != "owner" or model != ac.MODEL:
        raise AssertionError(f"the area's owner declares the versions of mw, not {user} of {model}")
    ac.apply_version(w, v, data=f"other weights of {model} {programs.nonce()}".encode())


@when('"{node:Name}" runs and reports the digests of its inputs')
def runs_and_reports_digests(context, node):
    w = context.world
    first(w, node)
    ac.run_reporting(w, node)


def digests_reported(w):
    body = ac.state(w).get("attempt_body")
    if body is None:
        raise AssertionError("no node reported its inputs before this step")
    return ac.input_digests(body)


@then('they hold the weights digest of "{model:Name}" version {v:d}')
def hold_weights_digest(context, model, v):
    w = context.world
    want = ac.weights(w, model, v)
    got = digests_reported(w)
    assert want in got, (f"GET /v1/attempt gives the inputs {ac.state(w)['attempt_body'].get('inputs')!r}, "
                         f"none of them the weights of {model} version {v}, {want}")


@then('not the weights digest of "{model:Name}" version {v:d}')
def not_weights_digest(context, model, v):
    w = context.world
    want = ac.weights(w, model, v)
    got = digests_reported(w)
    assert want not in got, (f"GET /v1/attempt gives the weights of {model} version {v}, {want}, "
                             "which were applied after the job was admitted")


# --- BS-516, BS-526, BS-527: what admission rejects


@given('the Model "{model:Name}" is declared with an endpoint and no weights')
def model_endpoint_no_weights(context, model):
    w = context.world
    ac.realise(w)
    w.register_model(model)


@given('"{node:Name}" is an agent node reading the model "{ref:Name}"')
def agent_reading_model(context, node, ref):
    ac.agent_reader(context.world, node, ref)


@given('"{user:Name}" applies a version {v:d} of "{model:Name}" whose weights digest names bytes '
       'never imported')
def applies_unstored_weights(context, user, v, model):
    w = context.world
    if user != "owner" or model != ac.MODEL:
        raise AssertionError(f"the area's owner declares the versions of mw, not {user} of {model}")
    import hashlib
    digest = hashlib.sha256(f"never imported {programs.nonce()}".encode()).hexdigest()
    ac.apply_version(w, v, digest=digest)
    ac.state(w)["that_digest"] = digest


def rejected(w, code, *tokens):
    answer = ac.submitted_answer(w)
    from support import projects as pj
    pj.refused_with(answer, w.job_name, *tokens)
    text = pj.reasons_text(answer)
    if code not in text and answer.get("error") != code:
        raise AssertionError(f"drome refused {w.job_name} with {answer.get('error')!r}, "
                             f"{answer.get('reasons')!r}, not {code}")


@then('the job is rejected, naming "{node:Name}" and "{model:Name}"')
def rejected_node_model(context, node, model):
    from support import ext_tools as xt
    if xt.mine(context.world):   # area 10.3's BS-819 names its node and a Tool (FS-837)
        from support import projects as pj
        pj.refused_with(ac.submitted_answer(context.world), context.world.job_name, node, model)
        return
    rejected(context.world, "model-has-no-weights", node, model)


CODES = ("no-resource-wait",)   # what BS-722 names in place of a node (area 7.12, FS-338)


@then('the job is rejected, naming "{node:Name}"')
def rejected_node(context, node):
    """Area 7.4's BS-516 names the agent node that reads a model; area 7.12's BS-722 the code."""
    if node in CODES:
        rejected(context.world, node)
        return
    from support import server_tools as st
    if st.mine(context.world) and st.state(context.world).get("declared"):
        # Area 11.1's BS-874 names the call the member's entry does not list (FS-884).
        from support import projects as pj
        pj.refused_with((context.world.answer or [{}])[-1], "the job", node)
        return
    from support import ext_tools as xt
    if xt.mine(context.world):   # area 10.3's BS-762 names the started Tool (FS-780)
        from support import projects as pj
        pj.refused_with(ac.submitted_answer(context.world), context.world.job_name, node)
        return
    rejected(context.world, "model-input-on-agent", node)


@then('the job is rejected, naming "{node:Name}", "{model:Name}" and that digest')
def rejected_node_model_digest(context, node, model):
    w = context.world
    digest = ac.state(w).get("that_digest")
    if not digest:
        raise AssertionError("no digest of bytes never imported was declared before this step")
    rejected(w, "weights-not-stored", node, model, digest)


# --- BS-517: reading a Model's weights is using it


@given('the weights of "{model:Name}" version {v:d} are private to "{principal:Name}"')
def weights_private(context, model, v, principal):
    w = context.world
    if model != ac.MODEL or v != 1:
        raise AssertionError(f"the area's weights are those of mw version 1, not {model} version {v}")
    ac.private_base(w, principal)


@given('"{node:Name}" is a program node reading the model "{ref:Name}" and nothing else, that emits '
       '"{text:Name}"')
def reading_model_emits(context, node, ref, text):
    w = context.world
    if text != "done":
        raise AssertionError(f"the area's reader emits \"done\", not {text!r}")
    ac.reader(w, node, ref, None)

    def script():
        w.node_spec(node)["program"]["script"] = ac.reads_then_done([ac.weights(w, ref, 1)])
    w.before_apply.append(script)


# --- BS-518: an artifact of 16 GiB passes through unchanged


@given('{n:d} GiB of random bytes are imported into the Dataset "{name:Name}"')
def big_import(context, n, name):
    w = context.world
    if n != 16:
        raise AssertionError(f"the area's large artifact is 16 GiB, not {n}")
    ac.require(w)
    # The host's one turn at a large artifact, shared with area 7.10's scenarios of 1 GiB, so that
    # none of them holds the disk this one needs free while it runs (fixes-14).
    from support import big_artifacts
    big_artifacts.take_turn(w)
    ac.require_room(w.tmp)
    ac.realise(w)
    ac.declare_dataset(w, name, dict(ac.PUBLIC))
    got, sent = ac.import_stream(w, name, n * ac.GIB)
    ac.state(w)["big"] = {"name": name, "size": n * ac.GIB, "sent": sent, "answer": got,
                          "digest": got.get("digest") if isinstance(got, dict) else None}
    assert ac.state(w)["big"]["digest"], f"importing into {name} answered {got!r}, with no digest"


@given('"{node:Name}" is a program node reading the Dataset "{name:Name}", that emits what it read')
def reads_dataset_emits(context, node, name):
    w = context.world
    big = ac.state(w).get("big") or {}
    if big.get("name") != name:
        raise AssertionError(f"nothing was imported into {name} before this step")
    ac.first_node(w, node)
    spec = w.program(node, ac.relays(node, big["digest"], big["size"]))
    spec["output"] = dict(ac.WEIGHTS_OUTPUT)
    w.dataset_inputs[node] = [name]
    w.before_apply.append(lambda: ac.ensure_bytes_check(w))


@when('"{node:Name}" runs and reports the digest of what it read')
def runs_reports_read(context, node):
    w = context.world
    first(w, node)
    w.ensure_applied()
    got = w.wait_reports(f"{node} reporting what it read",
                         lambda reports: [r for r in reports
                                          if r.get("report") == "relayed" and r.get("node") == node],
                         ac.BIG_WAIT)[0]
    ac.state(w)["relayed"] = ac.relayed(got)


@then('the reported digest, the imported digest and the digest of the output of "{node:Name}" are '
      'equal')
def three_digests_equal(context, node):
    w = context.world
    s = ac.state(w)
    big, rel = s.get("big") or {}, s.get("relayed") or {}
    # The program reports what it read before it relays it (FS-55), so the output is waited for.
    ac.wait_output(w, node, ac.BIG_WAIT)
    out = ac.output_digest(w, node)
    s["big_output"] = out
    got = {"sent": big.get("sent"), "imported": big.get("digest"), "read": rel.get("sha256"),
           "output": out}
    assert len(set(got.values())) == 1 and str(rel.get("bytes")) == str(big.get("size")), (
        f"the digests differ, or the unit read {rel.get('bytes')} bytes of {big.get('size')}: {got}; "
        f"the unit printed {rel}")


@then('the output of "{node:Name}", read through the API, has that digest')
def output_read_back(context, node):
    w = context.world
    s = ac.state(w)
    digest = s.get("big_output") or ac.output_digest(w, node)
    status, got, n = ac.read_stream(w, digest)
    assert status == 200 and got == digest, (
        f"reading {digest} through the API answered {status}, {n} bytes, of the digest {got}")

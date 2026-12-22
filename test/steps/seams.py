# SPDX-License-Identifier: Apache-2.0
"""The seams, as the build that ships refuses them (FS-341). Every seam is POST
/v0/seams/<operation> (ARCHITECTURE.md, "Shape"); what is asserted is drome's answer, so each
is sent as it is, on drome's socket, with the job it would act on."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import sockets, types  # noqa: E402,F401


@given('drome was built without the feature "{feature:Name}"')
def built_without(context, feature):
    if feature != "test-seams":
        raise AssertionError(f"the builds tested are with and without test-seams, not {feature}")
    context.world.switch_to_release()


@when('the seam operation "{operation:Name}" is called')
def seam_called(context, operation):
    w = context.world
    w.log_before = len(w.log())
    body = {"job": w.job_id, "node": w.node_name}
    w.seam_answer = (operation, sockets.request(w.drome.socket, "POST",
                                                f"/v0/seams/{operation}", body))


@then('the call is refused with an error naming "{operation:Name}"')
def seam_refused(context, operation):
    w = context.world
    if not w.seam_answer or w.seam_answer[0] != operation:
        raise AssertionError(f"the seam operation {operation} was not called")
    got = w.seam_answer[1]
    body = got.json() or {}
    assert got.status >= 400 and body.get("error") == "seam-refused" and \
        body.get("operation") == operation, (
            f"drome answered the seam {operation} with {got}; the scenario expects a refusal "
            f'{{"error": "seam-refused", "operation": "{operation}"}}')


@then('the job log of "{job:Name}" holds no record of the operation')
def no_record_of_seam(context, job):
    w = context.world
    if job != w.job_name:
        raise AssertionError(f"the scenario has no job {job}")
    operation = w.seam_answer[0]
    after = w.log().records[w.log_before:]
    named = [r for r in after if operation in str(r) or "seam" in str(r).lower()]
    assert not named, f"the job log holds records of the seam {operation}: {named}"
    assert w.drome.alive(), f"drome is not running after the seam {operation} was called"

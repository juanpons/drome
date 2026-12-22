# SPDX-License-Identifier: Apache-2.0
"""behave's hooks: drome for each scenario, and the invariants of areas 1.1 and 1.5 after each
of their scenarios.

- Before every scenario, drome is started over a state directory and a socket of its own
  (support/process.py). If the client cannot be imported, or there is no binary, or its socket
  never answers, that is kept, and the first step that needs drome fails with it. Once drome
  takes them, it is started with the base policy's channel and, from area 4.3, its question
  deadline and expiry action, and for @area-4.2 with "sa" as its scheduling agent
  (support/world.py, World.base_flags); for @area-4.6 and @area-4.7 with no channel, so that
  the base policy's is the inbox; and for @area-8.3 with no question deadline, so that the base policy's is
  drome's own.
- After every scenario of @area-1.1, FS-3, FS-20 and FS-23 are checked over the whole job log
  (BEHAVIOUR-SPECS.md, 1.1, "Invariants"). A violation fails the scenario; it is not an error.
- After every scenario of @area-1.5, FS-90 and FS-91 are checked over every failed attempt of the
  job (BEHAVIOUR-SPECS.md, 1.5): one class of the seven, one source of the three, and evidence.
- After every scenario of section 4, once drome's build() names area 4.3, FS-224 is checked
  over the whole job log: every question records a deadline (FUNCTIONAL-SPECS.md, FS-224,
  "across every test in this section").
- Every scenario of @area-5.3 begins with the job j1 and its node n2, which it has no Background to
  give it (support/acceptance.py).
- Every scenario of @area-5.4 begins with the job j1 and its node n1 (support/budget.py), and so
  does every scenario of @area-5.14 (support/suspensions.py) and of @area-6.4
  (support/placement.py).
- Every job a scenario submits has the decision of its contract held, as the seam hold-acceptance
  does, and never released, unless the scenario is of area 5.3, 5.4, 5.6, 5.7, 5.8, 5.11, 5.12,
  5.13, 5.14, 5.16, 6.1, 6.2, 6.3, 6.5 or 8.3, or is BS-753, BS-778, BS-966 or BS-968 of section
  10, which read a job that succeeded (support/world.py).
- Areas 6.1's, 6.2's, 6.3's and 6.5's scenarios begin with nothing: their steps declare the
  Projects, and the jobs, that they need (support/projects.py, support/exports.py,
  support/caches.py, support/erasure.py).
- Every scenario of @area-7.4 has the Model `mw` and the Dataset `pairs` its preamble names, declared
  when first needed (support/academia.py, area_background).
- Every scenario of @area-1.11 has the fake claude first on the PATH drome is started with, and
  a login in drome's state directory (support/claude_code.py).
- Then drome and the doubles are stopped, every unit that drome left in containerd is removed,
  after a crash point as well as at the end (World.remove_units), and drome's own log is kept
  under reports/drome/. Every process the scenario started that is still running is stopped with
  them, and when the run ends, however it ends, so is every one still left (support/reaper.py,
  issue #270).
"""
import re
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from support import reaper  # noqa: E402
from support import types  # noqa: E402,F401 - registers the step parameter types
from support.answerers import SCHEDULING_AGENT  # noqa: E402
from support.world import World  # noqa: E402

# The areas of section 4, over whose every scenario FS-224 is checked: "across every test in
# this section".
SECTION_4 = {"area-4.1", "area-4.2", "area-4.3", "area-4.4", "area-4.5", "area-4.6", "area-4.7"}


def before_all(context):
    # Every drome and double a scenario started is stopped when the run ends, normally, by SIGINT,
    # SIGTERM or SIGHUP; and on Linux each is sent SIGTERM if this process dies even by SIGKILL
    # (support/reaper.py; issue #270).
    reaper.install()


def before_scenario(context, scenario):
    context.world = World(tempfile.mkdtemp(prefix="drome-bs-"))
    if "area-5.3" in scenario.effective_tags:
        # BEHAVIOUR-SPECS.md, section 5: j1 is a job whose result is n2's output.
        context.world.job_name, context.world.node_name = "j1", "n2"
    if "area-5.4" in scenario.effective_tags:
        # The same, for area 5.4: j1 and its node n1, which the steps give a job of its own to run.
        context.world.job_name, context.world.node_name = "j1", "n1"
    if "area-5.6" in scenario.effective_tags:
        # And for area 5.6: j1 is discharged by its contract, its one node n1 an agent on tm.
        context.world.job_name, context.world.node_name = "j1", "n1"
    if "area-5.7" in scenario.effective_tags:
        # And for area 5.7: j1 and its node n1, which the steps give the nodes they need.
        context.world.job_name, context.world.node_name = "j1", "n1"
    if "area-5.14" in scenario.effective_tags:
        # And for area 5.14: j1 and its node n1, which the steps make a program or hold at the gate
        # (support/suspensions.py, steps/budget.py's deadline).
        context.world.job_name, context.world.node_name = "j1", "n1"
    if "area-6.4" in scenario.effective_tags:
        # And for area 6.4: j1 and its node n1, which the steps make an agent (support/placement.py).
        context.world.job_name, context.world.node_name = "j1", "n1"
    if "BS-321" in scenario.effective_tags:
        # And for area 7.2's BS-321: n1, the one node of a job of its own, jt, beside the
        # Background's j1 (support/registrations.py, "drome's own act tools").
        context.world.job_name, context.world.node_name = "jt", "n1"
    # The harness holds the contract's decision of every job, except in the areas that exercise it
    # or read the result it delivers or the report of a job that ran (support/world.py,
    # World.hold_decisions).
    # Area 5.8's jobs are admitted by firings, and its scenarios read jobs that end.
    # Areas 6.1's, 6.2's, 6.3's and 6.5's jobs are submitted by their steps, which let them run to
    # their end; area 6.5's read the results they deliver.
    # Area 8.3's BS-365 reads the receipt of a discharged job.
    # Areas 5.11's to 5.14's read the parts and the status of jobs that end, and schedules' jobs.
    # Area 5.16's exercise what follows the decision.
    # Area 4.8's BS-489 reads the receipt of the result its job's contract accepts.
    # Area 2.8's read jobs that end, a skipped result node failing its job (BS-680, BS-681); and
    # area 3.5's BS-683 reads that both jobs were discharged (FS-702).
    context.world.hold_contract = not ({"area-2.8", "area-5.3", "area-5.4", "area-5.6", "area-5.7",
                                        "area-5.8", "area-5.11", "area-5.12", "area-5.13", "area-5.14",
                                        "area-5.16", "area-6.1", "area-6.2", "area-6.3", "area-6.5",
                                        "area-8.3", "BS-489", "BS-683",
                                        # Section 10: BS-753, BS-778, BS-966 and BS-968 read a job
                                        # that succeeded.
                                        "BS-753", "BS-778", "BS-966", "BS-968"}
                                       & set(scenario.effective_tags))
    if "area-8.3" in scenario.effective_tags:
        # Area 8.3's drome has no --question-deadline: the base policy's is drome's own (FS-429).
        context.world.with_expiry = False
    if "area-4.2" in scenario.effective_tags:
        context.world.agent = SCHEDULING_AGENT
    if {"area-4.6", "area-4.7", "area-4.8", "area-7.13"} & set(scenario.effective_tags):
        # Area 4.6's drome has no --notify: the base policy's channel is the inbox (FS-419). So
        # has area 4.7's, whose BS-456 reads a question's entry in the inbox, and area 4.8's,
        # whose requests wait in the inbox. BS-481's step starts drome again with a scheduling
        # agent (test/steps/requests_to.py). Area 7.13's BS-718 reads its question's entry in the
        # session's read of the requests, which holds an offer under the channel inbox alone.
        context.world.with_channel = False
    if "area-7.4" in scenario.effective_tags:
        # Area 7.4's mw and pairs, which its preamble names and no Background gives since
        # specs-academia-pin-v1: declared when first needed (support/academia.py, area_background).
        from support import academia
        academia.area_background(context.world)
    if {"area-1.11", "area-1.12"} & set(scenario.effective_tags):
        # The fake claude first on drome's PATH, and a login in its state (support/claude_code.py);
        # area 1.12 reads a window from its run (support/windows.py).
        from support import claude_code
        claude_code.prepare(context.world)
    context.world.start()


def after_scenario(context, scenario):
    world = getattr(context, "world", None)
    if world is None:
        return
    try:
        if "area-1.1" in scenario.effective_tags and scenario.status.name == "passed":
            violations = world.invariant_violations()
            if violations:
                fail(scenario, "the invariants of area 1.1 do not hold:\n  " +
                     "\n  ".join(violations))
        if "area-1.5" in scenario.effective_tags and scenario.status.name == "passed":
            violations = world.failure_violations()
            if violations:
                fail(scenario, "FS-90 and FS-91 do not hold:\n  " + "\n  ".join(violations))
        if SECTION_4 & set(scenario.effective_tags) and scenario.status.name == "passed":
            violations = world.deadline_violations()
            if violations:
                fail(scenario, "FS-224 does not hold:\n  " + "\n  ".join(violations))
    finally:
        world.teardown(keep_log_as=log_name(scenario))


def fail(scenario, message):
    """Fails a scenario that passed its steps: its last step is marked failed with `message`."""
    from behave.model_type import Status
    print(message)
    steps = list(scenario.all_steps)
    if steps:
        steps[-1].status = Status.failed
        steps[-1].error_message = message
    scenario.set_status(Status.failed)


def log_name(scenario):
    bs = next((t for t in scenario.effective_tags if re.fullmatch(r"BS-\d+", t)), "scenario")
    row = re.sub(r"[^A-Za-z0-9.-]+", "-", scenario.name.split("--")[-1]).strip("-")[:60]
    return f"{bs}-{row}.log"

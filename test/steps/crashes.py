# SPDX-License-Identifier: Apache-2.0
"""Crashes and restarts. A stop is set up in a Given, through the seam crash_point; the restart
is the action under test (BEHAVIOUR-SPECS.md, 1.1)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, when  # noqa: E402

from support import removals, runtime, types  # noqa: E402,F401


@given('drome stopped at {point:Point} on call "{call:Name}" of "{node:Name}" to "{target:Name}"')
def stopped_at(context, point, call, node, target):
    w = context.world
    if node != w.node_name:
        raise AssertionError(f"the job has no node {node}")
    w.declare_call(call, target)
    w.crash(call, point)


@given('drome stopped after "{model:Name}" had streamed {k:d} chunks of call "{call:Name}"')
def stopped_mid_stream(context, model, k, call):
    w = context.world
    if model != w.model():
        raise AssertionError(f"{model} is not the model of {w.node_name}")
    w.declare_call(call, model)
    w.crash(call, "P3", after_chunks=k)


@given('the current attempt of "{node:Name}" is "{attempt:Name}"')
def current_attempt(context, node, attempt):
    """Named now, resolved once drome has recorded it: the attempt that made the call drome
    stops on, or the node's first if it stops on none."""
    w = context.world
    if node != w.node_name:
        raise AssertionError(f"the job has no node {node}")
    w.attempt_aliases[attempt] = None


@given("drome is stopped")
def stopped(context):
    """Once what the earlier Givens left to be done is done, as a node waited for until it is
    blocked (area 4.3), drome is stopped as an operator stops it: SIGTERM, then SIGKILL if it has
    not exited within 10 s. Its state is kept, for "drome is restarted"."""
    w = context.world
    w.api  # noqa: B018 - drome must be running for a stop to mean anything
    w.flush_givens()
    w.drome.stop()
    if w.drome.socket.exists():
        w.drome.socket.unlink()
    w._api = None


@when("drome is restarted")
def restarted(context):
    """The same command over the same state, after "drome is stopped" or a crash point. Area 7.7
    (BS-591) restarts a drome that is running, whose jobs are all of their own: it is stopped as an
    operator stops it first, and its first answer read is the hosts', there being no job of the
    scenario's own to read the log of."""
    w = context.world
    if w.drome.alive() and not w.job_id:
        from support import gpu_probes as gp
        gp.restart(w)
        return
    w.restart()


STOP_WAIT = 60.0   # the longest drome is waited for to exit after SIGTERM


def held_unit(w):
    """The unit the seam hold-unit holds: a container of the job with the role `check`, whose task
    containerd holds `created` and not started. None until there is one."""
    for cid in runtime.containers(**{"drome.job": w.job_id, "drome.role": "check"}):
        if runtime.running_tasks().get(cid, "").lower() == "created":
            return cid
    return None


@when("drome is stopped by SIGTERM")
def stopped_by_sigterm(context):
    """The harness's own stop of the drome under test, as at teardown, once the job is admitted and
    the held unit is there to be left (ARCHITECTURE.md, "drome's API, for issue #134"): SIGTERM,
    waited for until drome has exited. The unit's instance and the job's id are kept for the Then
    steps, which read containerd and the host after the exit."""
    w = context.world
    w.flush_givens()
    held = getattr(w, "held_unit", None)
    if not held and "unit" in removals.state(w):
        # Batch fixes-21 (BS-975): a running unit, noted by its Given, in place of a held one.
        removals.stop_running(w)
        return
    w.ensure_applied()
    if not held:
        raise AssertionError("no Given held a unit before this step")
    unit = w.wait_for(f"the unit of {held['check']} for the output of {held['node']} held, created "
                      "and not started", lambda: held_unit(w))
    instance = runtime.sandbox.labels_of(unit).get("drome.instance")
    if not instance:
        raise AssertionError(f"the held unit {unit} carries no drome.instance label")
    w.drome.proc.terminate()
    status = w.drome.wait_exit(STOP_WAIT)
    w.stopped = {"unit": unit, "instance": instance, "job": w.job_id, "status": status}
    w._api = None
    if status is None:
        w.drome.stop()
        raise AssertionError(f"drome did not exit within {STOP_WAIT:.0f} s of SIGTERM, with the "
                             f"unit {unit} held\n{w.drome.tail()}")
    w.drome.stop()

# SPDX-License-Identifier: Apache-2.0
"""Stops, removals and what a run leaves (BEHAVIOUR-SPECS.md, 1.4, BS-975 to BS-978), in batch
fixes-21: a clean stop leaves no folder of an attempt, a start removes the folders an earlier run
left, a unit is removed by one removal at a time, and a task's deletion that fails is checked before
the unit is given up.

How the scenarios are set up, the seam "Removals" and the log lines read are support/removals.py's
docstring. "drome is stopped by SIGTERM" is crashes.py's and "containerd holds no container or task
of that drome" units.py's; both read the unit noted here when no unit is held.
"""
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import removals as rm  # noqa: E402
from support import types  # noqa: E402,F401


# --- the unit that runs


@given('the unit of a program node is running')
def program_unit_running(context):
    running(context, "the unit of a program node")


@given('the sandbox unit of a derivation node is running')
def sandbox_unit_running(context):
    running(context, "the sandbox unit of a derivation node")


def running(context, what):
    """The unit, noted; removed when the scenario ends, whatever the scenario left of it."""
    unit = rm.running(context.world, what)
    context.add_cleanup(rm.remove_left_unit, unit)


# --- the seam "Removals"


@given('each attempt\'s clean-up is delayed by {n:d} seconds')
def cleanup_delayed(context, n):
    rm.seam(context.world, "delay_cleanup", seconds=n)


@given('each unit\'s removal is delayed by {n:d} seconds')
def removal_delayed(context, n):
    rm.seam(context.world, "delay_removal", seconds=n)


def deletions_fail(context, n, text, when):
    if text != "ttrpc: closed":
        raise AssertionError(f"the seam fails a task's deletion as containerd does when the shim's "
                             f"connection closes, \"ttrpc: closed\", not {text!r}")
    rm.seam(context.world, "task_delete_fails", count=n, when=when)


@given('the first {n:d} deletions of a unit\'s task fail with "{text:Name}", after containerd has deleted it')
def deletions_fail_after(context, n, text):
    deletions_fail(context, n, text, "after")


@given('the first {n:d} deletions of a unit\'s task fail with "{text:Name}", before containerd is asked')
def deletions_fail_before(context, n, text):
    deletions_fail(context, n, text, "before")


# --- what is done to it


@when('the unit of the program node is killed')
def unit_killed(context):
    """Its task killed through the API, as if it had died, so that its attempt's clean-up removes
    it; the removal is the Then's to wait for."""
    w = context.world
    w.api.kill_unit(rm.that_unit(w))


@when('the unit of the program node is killed, and drome is stopped by SIGTERM within {n:d} second')
def unit_killed_then_stopped(context, n):
    """The kill, then SIGTERM KILL_TO_STOP seconds later, so that the stop's removal of the unit
    falls inside the attempt's clean-up's, delayed by the seam; drome waited for until it exits."""
    w = context.world
    unit = rm.that_unit(w)
    started = time.monotonic()
    w.api.kill_unit(unit)
    time.sleep(rm.KILL_TO_STOP)
    took = time.monotonic() - started
    if took > n:
        raise AssertionError(f"the kill of {unit} took {took:.1f} s, so drome is not stopped within {n} s of it")
    rm.stop(w, unit, rm.state(w)["instance"])


@when('drome is killed by SIGKILL and started again')
def killed_and_started(context):
    rm.killed_and_started(context.world)


# --- what is left


@then('the folders "{a:Name}" and "{b:Name}" of drome\'s state directory hold no entry')
def folders_empty(context, a, b):
    """Read once drome has exited (a step before stopped it)."""
    w = context.world
    if getattr(w, "stopped", None) is None:
        raise AssertionError("drome was not stopped before this step")
    left = {f: rm.entries(w, f) for f in (a, b) if rm.entries(w, f)}
    assert not left, (f"after drome exited (status {w.stopped['status']}), its state directory "
                      f"holds {left}; the attempt that ran was {rm.state(w).get('attempt')}")


@then('once the start has removed what earlier runs left, the folders "{a:Name}" and "{b:Name}" of '
      'drome\'s state directory hold no entry of the attempt that ran before the kill')
def folders_of_attempt_removed(context, a, b):
    w = context.world
    attempt = rm.state(w).get("attempt")
    if not attempt:
        raise AssertionError("no attempt ran before the kill")
    rm.earlier_removed(w)
    left = [f"{f}/{e}" for f in (a, b) for e in rm.entries(w, f, attempt)]
    assert not left, (f"once the start logged {rm.EARLIER_REMOVED!r}, drome's state directory still "
                      f"holds {left} of the attempt {attempt} that ran before the kill (FS-978)")


@then('drome\'s log records {n:d} deletion asked for the task of that unit')
@then('drome\'s log records {n:d} deletions asked for the task of that unit')
def deletions_asked(context, n):
    w = context.world
    unit = rm.that_unit(w)
    got = rm.settled_deletions(w, unit, n)
    assert got == n, (f"drome's log records {got} deletions asked for the task of {unit}, not {n}; "
                      f"a line of each holds \"deletion of the task of the unit {unit} asked\"\n"
                      f"{w.drome.tail(40)}")


@then('containerd holds no container or snapshot of that unit, and drome\'s log names no unit not removed')
def unit_gone_none_given_up(context):
    w = context.world
    unit = rm.that_unit(w)
    left = rm.wait_gone(w)
    assert not left, f"containerd still holds, of the unit {unit}, {', '.join(left)} (FS-980)"
    named = rm.not_removed(rm.log_text(w))
    assert not named, f"drome's log names the units {named} as not removed (FS-980)\n{w.drome.tail(40)}"


@then('drome\'s log names that unit as not removed, and containerd still holds its container')
def unit_given_up(context):
    w = context.world
    unit = rm.that_unit(w)   # left on the machine on purpose: the Given's clean-up removes it
    try:
        w.wait_for(f"drome's log naming the unit {unit} as not removed",
                   lambda: unit in rm.not_removed(rm.log_text(w)) or None, rm.REMOVAL_WAIT)
    except AssertionError as e:
        raise AssertionError(f"{e}; drome's log names {rm.not_removed(rm.log_text(w))} as not "
                             f"removed\n{w.drome.tail(40)}") from None
    assert rm.container_of(unit), (f"drome's log names {unit} as not removed, and containerd holds "
                                   "no container of it (FS-980)")

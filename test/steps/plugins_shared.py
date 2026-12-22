# SPDX-License-Identifier: Apache-2.0
"""The wordings two areas of section 11 share (BEHAVIOUR-SPECS.md, 11.3, 11.4 and 11.6): what follows
a call a scenario's node made, whichever area made it, and a row of an outline that adds nothing.

- **"The call"** and **"the attempt"** are those of the call the scenario made last: the step that
  makes it leaves, under "last call" of the section's state (support/plugins.py, `note_call`), how
  its answer and its attempt's failure are read, since the job, the node and the Tool are the
  area's own.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then  # noqa: E402

from support import plugins as pl  # noqa: E402
from support import types  # noqa: E402,F401


@given('nothing more was done')
def nothing_more(context):
    """A row of BS-889's and BS-930's outlines in which the scenario's Givens are all there is."""


@then('the call was answered')
def call_answered(context):
    w = context.world
    pl.no_problems("the call", pl.last_call(w)["answered"]())


@then('the attempt failed with class "{cls:Name}" and the reason "{code:Name}", naming "{what:Name}"')
def attempt_failed_naming(context, cls, code, what):
    w = context.world
    pl.no_problems("the attempt", pl.last_call(w)["failed"](cls, code, (what,)))

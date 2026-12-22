# SPDX-License-Identifier: Apache-2.0
"""The test clock: the seam set_clock(advance=…), test build only. drome's durable clock is real
time plus every advance (ARCHITECTURE.md, "The clock"), so the tests know where it stands by
adding up what they advanced."""
import time


def advance(w, seconds):
    w.api.seam("set_clock", advance=seconds)
    w.cascade["advanced"] = w.cascade.get("advanced", 0) + seconds


def now(w):
    """drome's durable clock, as the test moved it."""
    return time.time() + w.cascade.get("advanced", 0)

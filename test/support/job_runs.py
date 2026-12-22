# SPDX-License-Identifier: Apache-2.0
""""The job runs", for every area that says it without a wait of its own (steps/jobs.py): the job
admitted, and every node of it ended; or, where a scenario set `w.proj["run until"]` (area 1.16,
BS-675: a node that never starts, its producer waiting for a person), until that callable returns
something true. A node waiting for a person is blocked, which counts as ended here.

Moved here from area 7.5's support in batch academia-pin, when area 7.5's scenarios were withdrawn
(OQ-79, choice L); the wait is unchanged.
"""
from support import resources as rs

RUN_WAIT = 900.0   # from admission to the end of every node, as area 7.4's training node had it


def programs_running():
    """The states of a node that has not ended."""
    from support import exports as ex
    return (ex.NOT_ENDED - {"blocked"}) | {None}


def run_job(w):
    until = w.proj.get("run until")
    if until is not None:
        w.ensure_applied()
        got = w.wait_for("the scenario's run to end", until, RUN_WAIT)
        w.settle()
        return got
    w.ensure_applied()
    nodes = [n["name"] for n in w.job_manifest()["spec"]["nodes"]]
    running = programs_running()

    def ended():
        got = {n: rs.node_info(w, n).get("state") for n in nodes}
        return got if all(s not in running for s in got.values()) else None
    try:
        return w.wait_for(f"the end of {', '.join(nodes)}", ended, RUN_WAIT)
    except AssertionError:
        raise AssertionError(f"the nodes of {w.job_name} did not end within {RUN_WAIT:.0f} s: "
                             f"{ {n: rs.node_info(w, n).get('state') for n in nodes} }") from None

# SPDX-License-Identifier: Apache-2.0
"""Batch fixes-19's support: `Mcp-Name` (BEHAVIOUR-SPECS.md, 10.1, BS-948 and BS-949; FUNCTIONAL-SPECS.md,
FS-955 and FS-956).

- **A server that checks `Mcp-Name`** is any test tool server (doubles/toolserver.py): it checks it
  in every scenario. **"Refused"** is a request it answered the error -32020, and no other refusal:
  `drome tool check` is rightly refused a version the server does not speak (T-3).
- **"That server"** is the one the Given names, kept here. `kit` lists `read` and `slow`, keeps the
  runs of `slow` as tasks, and is named by the Tool `kit`, which lists both, of class `reads`: the
  Tool is applied by the When, into `pa` for a direct call (area 11.5) and where the scenario's job
  is for a node's. `judge-tool` is area 12.1's, installed by the When (support/check_calls.py). The
  conforming test tool server is the one `drome tool check` is run on in area 10.7.
- **A task** answers "working" once and then completes, or, where it is to be cancelled, works until
  it is. Its id is the one the Given says, or the server's own.
- **A node's call** is a program node's, its answer reported whole (support/ext_tools.py); the
  result reached the node when that answer holds the test tool's own.
- **"While the task works"** is once the server has received a `tasks/get`. A wait for what a
  refusal keeps from happening ends at the refusal, which the Then steps then report.
- **What the test tool servers received**, in any area's scenario, is kept beside drome's log when
  DROME_TEST_KEEP_REQUESTS is set (support/kept_requests.py).
"""
import time

from doubles import toolserver
from support import direct_calls as dc
from support import ext_tools as xt
from support import plugins as pl
from support import server_tools as st

KIT, JUDGE = pl.KIT, "judge-tool"
READ, SLOW = "read", "slow"
HEADER = "Mcp-Name"
REFUSED = toolserver.HEADER_MISMATCH
NODE = st.NODE
POLL = 250
ASKED_WAIT = 60.0
SKILL_PREFIX = f"skill://{toolserver.KIT}/"
CALLS = {READ: {"class": "reads"}, SLOW: {"class": "reads"}}


def state(w):
    return pl.state(w).setdefault("mcp names", {})


def noted(w, key):
    if key not in state(w):
        raise AssertionError(f"the scenario has no {key} before this step")
    return state(w)[key]


def checks(w, server, header):
    """`server`, which checks `header`, is the scenario's."""
    if header != HEADER:
        raise AssertionError(f"the test tool servers check {HEADER}, not {header}")
    state(w)["server"] = server
    return server


def received(w, method=None):
    got = noted(w, "server").received()
    return [e for e in got if method is None or e.get("method") == method]


def refused(entries):
    """Those of `entries` the server refused for their Mcp-Name, each as a problem says it."""
    return [f"it refused a {e.get('method')} of {value_of(e)!r} whose {HEADER} was "
            f"{(e.get('headers') or {}).get(HEADER.lower())!r}"
            for e in entries if e.get("code") == REFUSED]


def value_of(entry):
    """What FS-955 says the request's Mcp-Name holds: the field of its params, as received."""
    return entry.get(toolserver.NAMED.get(entry.get("method")))


def no_problems(w, problems):
    """`problems` and every refusal, with what the server received."""
    got = received(w)
    pl.no_problems(f"the server received {[(e.get('method') or e.get('http'), value_of(e), e.get('status')) for e in got]}",
                   refused(got) + problems)


def header_problems(entries, value, header):
    """What keeps the requests of `entries` naming `value` from being at least one, each carrying
    exactly `header`."""
    mine = [e for e in entries if value_of(e) == value]
    if not mine:
        return [f"none of its {len(entries)} requests of that method names {value!r}"]
    return [f"a {e['method']} naming {value!r} carried {HEADER} {(e.get('headers') or {}).get(HEADER.lower())!r}, "
            f"not {header!r}" for e in mine if (e.get("headers") or {}).get(HEADER.lower()) != header]


# --- the Tool `kit`


def kit(w):
    return pl.kit(w, KIT, (READ, SLOW))


def plan(w, **fields):
    """The course of the next task, its id the one the scenario's Given says."""
    if "task id" in state(w):
        fields["taskId"] = state(w)["task id"]
    noted(w, "server").control("task", dict(fields, pollIntervalMs=POLL))


def completes(w):
    plan(w, gets=[{"status": "working", "statusMessage": "at work"}], then={"status": "completed"})


def holds(w):
    plan(w, hold=True)


def call_of(reference):
    tool, _, call = reference.partition(".")
    if tool != KIT or call not in CALLS:
        raise AssertionError(f"the Tool {KIT} lists {sorted(CALLS)}, not {reference!r}")
    return call


def task_text(w):
    """The text of the result of the one task the server keeps (doubles/toolserver.py)."""
    ids = [t["taskId"] for t in dc.tool_tasks(w)]
    if len(ids) != 1:
        raise AssertionError(f"the server keeps the tasks {ids}, not one")
    return f"the result of the task {ids[0]}"


def await_asked(w):
    """Waits until the server has received a tasks/get, or has refused a request, or neither came:
    the Then steps say what there is instead."""
    deadline = time.time() + ASKED_WAIT
    while time.time() < deadline:
        got = received(w)
        if refused(got) or any(e.get("method") == "tasks/get" for e in got):
            return
        time.sleep(0.2)


def await_cancel(w):
    deadline = time.time() + 30
    while time.time() < deadline and not refused(received(w)) and not received(w, "tasks/cancel"):
        time.sleep(0.2)


# --- a node's call


def node_calls(w, reference):
    call = call_of(reference)
    pl.kit_tool(w, st.AREA, KIT, CALLS)
    st.caller(w, NODE, KIT, [reference], {"id": f"{call}-1"}, retries=0)
    state(w)["call"] = call


def node_result_problems(w, text=None):
    """What keeps the test tool's own result, holding `text` where given, from having reached the
    node."""
    found = xt.payload_n(w, NODE, 1)
    call = noted(w, "call")
    problems = [] if found.get("tool") == call else [f"the answer is of {found.get('tool')!r}, not {call}"]
    if text is not None and found.get("text") != text:
        problems.append(f"the answer holds the text {found.get('text')!r}, not {text!r}")
    return problems


# --- the owner's direct call


def direct_call(w, reference):
    """The owner's direct call of `reference`: what drome answered at once, kept."""
    dc.require(w)
    call = call_of(reference)
    if dc.PA not in w.project_specs:
        dc.project(w)
    pl.kit_tool(w, dc.AREA, KIT, CALLS, project=dc.PA)
    got = dc.call(w, dc.OWNER, reference, {"id": f"{call}-1"})
    state(w).update(call=call, answer=got)
    return got


def direct_id(w):
    """The id of the direct call where it is still working, or None."""
    got = noted(w, "answer")
    answer = got["answer"] if isinstance(got["answer"], dict) else {}
    return answer.get("id") if not got["refused"] and answer.get("outcome") == "working" else None


def follow(w, cancel=False):
    """The direct call followed to its end, cancelled first where asked, once its task works."""
    call_id = direct_id(w)
    if call_id is None:
        return
    if cancel:
        await_asked(w)
        state(w)["cancel"] = dc.read_call(w, dc.OWNER, call_id, cancel=True)
    state(w)["answer"] = dc.read_until(w, call_id)


def direct_result_problems(w):
    """What keeps the direct call from having been answered the test tool's result, not an error."""
    got = noted(w, "answer")
    answer = got["answer"] if isinstance(got["answer"], dict) else {}
    result = dc.result_of(answer)
    content = result.get("structuredContent")
    content = content if isinstance(content, dict) else {}
    problems = []
    if got["refused"] or answer.get("outcome") != "complete" or result.get("isError") is not False:
        problems.append(f"the direct call was answered {dc.text_of(got)[:500]}")
    elif content.get("tool") != noted(w, "call"):
        problems.append(f"its result's structured content is {content!r}, not that of {noted(w, 'call')}")
    elif noted(w, "call") == SLOW and content.get("text") != task_text(w):
        problems.append(f"its result's structured content is {content!r}, not the task's")
    return problems


def outcome(w):
    answer = noted(w, "answer")["answer"]
    return answer.get("outcome") if isinstance(answer, dict) else None

# SPDX-License-Identifier: Apache-2.0
"""The inbox of area 4.6: drome's own notification channel, read by a person through the client's
inbox(after=None, wait=None), `GET /v0/inbox` (ARCHITECTURE.md, "drome's API, from area 4.6").

A read is made as the answerer it names, a Unix user, as every answer of area 4.2 is
(support/answerers.py), since what the inbox gives depends on who asks. A wait is a read with
`wait`, made in a thread of its own so that the scenario can go on while drome holds it; its
start and end are the wall-clock times the answerer's own process gave around the call."""
import json
import threading

from support import answerers

CHANNEL = "inbox"   # the reserved name of drome's own channel, as an admission and a record give it
# Every entry gives these; one whose question's labels allow its reader gives the rest as well
# (FS-423).
CUT = ("seq", "job", "node", "question", "offer", "offeredAt", "deadline", "where")
FULL = CUT + ("needed", "why", "options")
JOIN_SLACK = 60     # how long past its `wait` a wait is given to answer before the step fails


def where(job, question):
    return f"/v0/jobs/{job}/questions/{question}"


def answer_of(got, who, what="inbox()"):
    """The inbox's answer in a call's outcome, `{"pending", "items"}`; a refusal fails the step."""
    if "refused" in got:
        r = got["refused"]
        raise AssertionError(f"drome refused {what} from {who}: {r.get('status')} {r.get('error')}: "
                             f"{r.get('reasons') or r.get('body')}")
    a = got.get("ok")
    if not isinstance(a, dict) or not isinstance(a.get("pending"), bool) \
            or not isinstance(a.get("items"), list):
        raise AssertionError(f"{what} answered {who} {a!r}, not {{\"pending\": <bool>, \"items\": [...]}}")
    bad = [e for e in a["items"] if not isinstance(e, dict) or any(k not in e for k in CUT)]
    if bad:
        raise AssertionError(f"{what} answered {who} entries without {', '.join(CUT)}: {bad}")
    return a


def read(w, who, after=None):
    """What the inbox gives `who` now, after the sequence number `after` if given."""
    got = answerers.call(w.drome.socket, who, "inbox", after=after)
    a = answer_of(got, who)
    w.inbox.setdefault("reads", []).append((who, after, a))
    return a


def entries_for(answer, question):
    return [e for e in answer["items"] if e.get("question") == question]


def questions_in(answer):
    return [e.get("question") for e in answer["items"]]


def text_of(entry):
    return json.dumps(entry, ensure_ascii=False)


class Wait:
    """A read with `wait`, as `who`, in a thread of its own from now on."""

    def __init__(self, w, who, after, seconds):
        self.who, self.after, self.seconds = who, after, seconds
        self.got = self.error = None
        socket = w.drome.socket

        def run():
            try:
                self.got = answerers.call(socket, who, "inbox", after=after, wait=seconds)
            except AssertionError as e:
                self.error = str(e)
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def outcome(self):
        """{"answer", "started", "ended"} once the wait has answered, "started" and "ended" on the
        monotonic clock of the answerer's process, which Linux shares with every process, so that
        a step of the machine's clock moves neither; a refusal, a call that could not be made, or
        one that never answers fails the step."""
        self.thread.join(self.seconds + JOIN_SLACK)
        if self.thread.is_alive():
            raise AssertionError(f"the wait of {self.who} on the inbox, for {self.seconds} s, had not "
                                 f"answered {self.seconds + JOIN_SLACK} s later")
        if self.error:
            raise AssertionError(self.error)
        return {"answer": answer_of(self.got, self.who, f"inbox(wait={self.seconds})"),
                "started": self.got.get("mono_started"), "ended": self.got.get("mono_ended")}

# SPDX-License-Identifier: Apache-2.0
"""A Then step's read, made again until drome has got there (issue #330).

A When step ends once its node has ended or nothing has happened for a while (World.settle). On a
loaded machine drome can be later than that: an answer cut off that it sees only when the
connection ends, a question it raises seconds after the admission, a call its model's server has
not received yet. A Then step that read once then failed on what drome was about to record,
different scenarios in each run of the whole suite.

`until(w, read, ok)` reads again, every PAUSE seconds for at most READ_WAIT, until `ok(what it
read)`, and gives the last read whatever it is: the step asserts on it as it did, so what the step
requires is unchanged, and a drome that never gets there fails it with the same message, READ_WAIT
later. It is for what a step expects to be there, a record, a request, a state: never for what it
expects to be absent, which no wait can show.

A read that raises AssertionError, such as the lookup of a call the log does not name yet, is one
drome has not got to: `tolerant(read)` gives None for it, and the step makes the read once more
after the wait, to fail with the read's own message.
"""
import time

READ_WAIT = 30.0   # the longest a Then step reads again for what a When step's settling missed
PAUSE = 0.2        # seconds between two reads


def until(w, read, ok, timeout=READ_WAIT, pause=PAUSE, clock=time.time, sleep=time.sleep):
    """read() until ok(its value), for at most `timeout` seconds and while drome runs: the last
    value read."""
    deadline = clock() + timeout
    while True:
        got = read()
        if ok(got) or clock() >= deadline or not w.drome.alive():
            return got
        sleep(pause)


def tolerant(read):
    """`read`, giving None where it raises AssertionError."""
    def once():
        try:
            return read()
        except AssertionError:
            return None
    return once

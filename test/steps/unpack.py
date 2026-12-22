# SPDX-License-Identifier: Apache-2.0
"""fixes-9 in area 1.2: an image is unpacked once on a host, and an unpack leaves nothing behind
(BS-532, BS-533; FS-560; issue #219). The world is support/unpack.py's.

- **"Six program nodes of that image start at once"** are six jobs of the test's own, `u1` to
  `u6`, each of one program node of the image that hands over an output, admitted in one apply()
  and each waited for until its node has ended; **"three more one after another"** are `u7` to
  `u9`, each admitted once the one before has ended and containerd's garbage collector has run.
- **"drome is stopped while it unpacks the image for a program node"** makes j1's "n1" a program
  node of the image, arms the seam `crash_point(job, node, unpack=True)` (test build only), admits
  j1, and waits for drome to exit with status 3. The extraction the stop left, `extract-drome
  <chain>`, gives this drome's instance.
- **BS-854** (FS-865, issue #327). **"Two dromes on one host"**: the scenario's drome is the
  first; the second is the same binary with the same flags over a state and a socket of its own,
  started beside it and waited for (support/unpack.py, start_second). **"Killed, and not started
  again"** is the unpack's crash point as above: drome exits with status 3 and no clean-up, as a
  kill leaves it, and "the kill" is when it had exited. **"Held at the crash point, alive"** arms
  the same crash point with `hold=True`, which the client does not take as this is written: the
  step fails as not implemented until it does, then waits for the first drome's extraction with
  the drome alive. **"Applied to the second drome"** registers with the second what the scenario
  registered with the first and admits a job of the test's own, `u-second`, of one program node of
  the image; the world's drome is the second from then on. **"The node's unit starts"** is a unit
  of the role `program` in the second drome's `units(job)`. In the first row "one unpacked copy"
  is the layer committed once and never missing after, read as BS-532 reads it, but for the
  extraction, which appears twice here: the one the first drome left, and the second's own. In the
  second row "90 s later" counts from the apply, and the first drome's extraction is the one the
  hold left, still carrying its instance.
"""
import inspect
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import types  # noqa: E402,F401
from support import unpack as up  # noqa: E402
from support.world import CRASH_WAIT  # noqa: E402

AT_ONCE, ONE_AFTER_ANOTHER = 6, 3
HOLD = "hold"   # the seam's argument that holds drome at the unpack's crash point (BS-854)
POLL = 0.5      # seconds between two reads of the second drome's units (BS-854)


@given("an image imported into containerd without unpacking")
def imported_without_unpacking(context):
    w = context.world
    w.api  # noqa: B018 - drome is there before the image is
    up.import_unpacked_not(w)


@when("six program nodes of that image start at once, and then three more one after another")
def nodes_start(context):
    w = context.world
    w.flush_givens()
    image = up.the_image(w)
    spec = up.node_spec(image)
    watch = up.Watch(image["chains"]).start()
    w.watchers.append(watch)
    up.state(w)["watch"] = watch
    try:
        jobs = [(f"u{i}", f"un{i}") for i in range(1, AT_ONCE + 1)]
        admitted = w.apply([w.job_doc(job, [(node, dict(spec))]) for job, node in jobs])
        ids = [a.get("job") for a in admitted]
        if not all(ids):
            raise AssertionError(f"apply() admitted the six jobs and gave the ids {ids}")
        w.helper_jobs += ids
        for (job, node), job_id in zip(jobs, ids):
            ended(w, job_id, node)
        for i in range(AT_ONCE + 1, AT_ONCE + ONE_AFTER_ANOTHER + 1):
            up.collect_garbage()
            w.run_helper(f"u{i}", [(f"un{i}", dict(spec))])
        up.collect_garbage()
    finally:
        watch.stop()


def ended(w, job_id, node):
    from support.world import RUNNING

    def state():
        nodes = (w.api.view(job=job_id, show="state") or {}).get("nodes") or {}
        return (nodes.get(node) or {}).get("state")
    w.wait_for(f"{node} of {job_id} ended", lambda: state() not in RUNNING | {None})


@then("containerd holds one unpacked copy of the image's layers")
def one_copy(context):
    w = context.world
    image = up.the_image(w)
    watch = up.state(w).get("watch")
    if watch is None:
        raise AssertionError("no unit of the image was started before this step")
    at_end = {c: up.info(c) for c in image["chains"]}
    problems = watch.problems(at_end)
    assert not problems, (f"over {watch.samples} listings of the snapshots (FS-560): "
                          + "; ".join(problems))


@then("no extraction is left")
def none_left(context):
    w = context.world
    chains = set(up.the_image(w)["chains"])
    last = {}

    def gone():
        last["left"] = up.extractions_of(up.snapshots(), chains)
        return not last["left"]
    try:
        w.wait_for("the image's extractions gone", gone, up.LEFT_WAIT)
    except AssertionError:
        raise AssertionError(f"extractions of the image are left (FS-560): {last.get('left')}") from None


# --- BS-533: a stop during an unpack


@given("an extraction of another drome, and one of another tool")
def other_extractions(context):
    up.other_extractions(context.world)


def arm_unpack(w, hold=False):
    """j1's node made a program node of the image, the unpack's crash point armed for it, and j1
    admitted: the image."""
    w.flush_givens()
    image = up.the_image(w)
    node = w.node_name
    w.node = {}
    w.program(node, None, image["name"])
    if hold:
        w.api.seam("crash_point", w.job_name, node, unpack=True, hold=True)
    else:
        w.api.seam("crash_point", w.job_name, node, unpack=True)
    w.ensure_applied()
    return image


def note_cut_off(w, image, how):
    """The extraction the first unpack left, which gives its drome's instance."""
    left = up.extractions_of(up.snapshots(), set(image["chains"]))
    labels = [((up.info(k) or {}).get("Labels") or {}) for k in left]
    instances = {lb.get("drome.instance") for lb in labels if lb.get("drome.instance")}
    if len(instances) != 1:
        raise AssertionError(f"{how} left the extractions {left}, labelled {labels}: not one "
                             "extraction of this drome, carrying its drome.instance")
    up.state(w)["instance"] = instances.pop()
    up.state(w)["cut_off"] = left


def stop_unpacking(w):
    """drome stopped by the unpack's crash point, with status 3 and no clean-up: when it had
    exited."""
    image = arm_unpack(w)
    node = w.node_name
    code = w.drome.wait_exit(CRASH_WAIT)
    at = time.time()
    w._api = None
    if code is None:
        raise AssertionError(f"drome did not stop while it unpacked {image['name']} for {node} "
                             f"within {CRASH_WAIT:.0f} s\n{w.drome.tail()}")
    if code != 3:
        raise AssertionError(f"drome exited with status {code}, not 3, while the scenario waited "
                             f"for it to stop during an unpack\n{w.drome.tail()}")
    note_cut_off(w, image, "the stop")
    return at


@when("drome is stopped while it unpacks the image for a program node")
def stopped_unpacking(context):
    stop_unpacking(context.world)


@when("drome starts again")
def starts_again(context):
    context.world.restart()


@then("no extraction of this drome is left")
def none_of_this_drome(context):
    w = context.world
    instance = up.state(w).get("instance")
    if not instance:
        raise AssertionError("drome was not stopped during an unpack before this step")
    last = {}

    def gone():
        last["left"] = up.extractions_of_instance(instance)
        return not last["left"]
    try:
        w.wait_for(f"the extractions of the drome {instance} gone", gone, up.LEFT_WAIT)
    except AssertionError:
        raise AssertionError(f"extractions of this drome, {instance}, are left once it started "
                             f"again (FS-560): {last.get('left')}; the stop left "
                             f"{up.state(w).get('cut_off')}") from None


@then("the other drome's extraction and the other tool's are still there")
def others_kept(context):
    w = context.world
    others = up.state(w).get("others") or {}
    if not others:
        raise AssertionError("no other extraction was made before this step")
    there = up.snapshots()
    gone = {who: key for who, key in others.items() if key not in there}
    assert not gone, f"drome removed extractions that are not its own (FS-560): {gone}"


# --- BS-854: an unpack whose drome is gone is taken over (FS-865, issue #327)


@given("two dromes on one host, and an image imported into containerd without unpacking")
def two_dromes(context):
    w = context.world
    w.api  # noqa: B018 - the first drome is there before the second, and before the image
    up.start_second(w)
    up.import_unpacked_not(w)


@given("the first drome is killed, and not started again while it unpacks the image for a program node")
def first_killed(context):
    w = context.world
    up.dromes(w)
    up.state(w)["killed at"] = stop_unpacking(w)


@given("the first drome is held at the crash point, alive while it unpacks the image for a program node")
def first_held(context):
    w = context.world
    first = up.dromes(w)["first"]
    crash_point = getattr(getattr(w.api.raw, "seams", None), "crash_point", None)
    if crash_point is None or HOLD not in inspect.signature(crash_point).parameters:
        raise AssertionError("not implemented: the client's seams.crash_point() takes no "
                             f"`{HOLD}`, which holds drome at the unpack's crash point, alive, where "
                             "without it drome exits (FS-865, BS-854)")
    image = arm_unpack(w, hold=True)
    chains = set(image["chains"])
    last = {}

    def extracting():
        last["left"] = up.extractions_of(up.snapshots(), chains)
        return last["left"]
    try:
        w.wait_for(f"the first drome's extraction of {image['name']}", extracting, CRASH_WAIT)
    except AssertionError as e:
        raise AssertionError(f"{e}\n{first.tail()}") from None
    if not first.alive():
        raise AssertionError(f"the first drome exited with status {first.proc.poll()} at the unpack's "
                             f"crash point, where the scenario holds it alive\n{first.tail()}")
    note_cut_off(w, image, "the hold")


@when("a program node of that image is applied to the second drome")
def applied_to_second(context):
    w = context.world
    image = up.the_image(w)
    up.to_second(w)
    watch = up.Watch(image["chains"]).start()
    w.watchers.append(watch)
    s = up.state(w)
    s["watch"] = watch
    job = w.apply([w.job_doc(up.SECOND_JOB, [(up.SECOND_NODE, dict(up.node_spec(image)))])])[0].get("job")
    if not job:
        raise AssertionError(f"apply() admitted {up.SECOND_JOB} to the second drome and gave no id")
    s["applied at"] = time.time()
    w.helper_jobs.append(job)
    w.job_id = job
    s["second job"] = job


def second_job(w):
    job = up.state(w).get("second job")
    if not job:
        raise AssertionError("no program node was applied to the second drome before this step")
    return job


@then("the node's unit starts within {seconds:d} s of the kill, containerd holds one unpacked copy of the "
      "image's layers, and no extraction is left")
def taken_over(context, seconds):
    w = context.world
    s = up.state(w)
    job = second_job(w)
    if "killed at" not in s:
        raise AssertionError("the first drome was not killed during an unpack before this step")
    image = up.the_image(w)
    chains = set(image["chains"])
    deadline = s["killed at"] + seconds
    started = None
    while True:
        started = up.program_units(w, job)
        if started or time.time() > deadline:
            break
        time.sleep(POLL)
    took = time.time() - s["killed at"]
    watch = s["watch"]
    if not started:
        watch.stop()
        left = up.extractions_of(up.snapshots(), chains)
        raise AssertionError(f"{seconds} s after the first drome was killed during its unpack of "
                             f"{image['name']}, the second drome has started no unit of {up.SECOND_NODE} "
                             f"(FS-865): the extractions {left} are there, the first drome's being "
                             f"{s.get('cut_off')}\n{w.drome.tail()}")
    ended(w, job, up.SECOND_NODE)
    watch.stop()
    at_end = {c: up.info(c) for c in chains}
    problems = watch.problems(at_end, extracted_once=False)
    assert not problems, (f"the unit started {took:.0f} s after the kill; over {watch.samples} listings "
                          "of the snapshots (FS-865): " + "; ".join(problems))
    last = {}

    def gone():
        last["left"] = up.extractions_of(up.snapshots(), chains)
        return not last["left"]
    try:
        w.wait_for("the image's extractions gone", gone, up.LEFT_WAIT)
    except AssertionError:
        raise AssertionError(f"extractions of the image are left once the second drome unpacked it "
                             f"(FS-865): {last.get('left')}; the first drome left "
                             f"{s.get('cut_off')}") from None


@then("the node's unit has not started {seconds:d} s later, and the first drome's extraction is still there")
def waited_for(context, seconds):
    w = context.world
    s = up.state(w)
    job = second_job(w)
    first = up.dromes(w)["first"]
    image = up.the_image(w)
    deadline = s["applied at"] + seconds
    while True:
        if not first.alive():
            raise AssertionError(f"the first drome, which the scenario holds alive at the unpack's crash "
                                 f"point, exited with status {first.proc.poll()}\n{first.tail()}")
        started = up.program_units(w, job)
        if started:
            raise AssertionError(f"the second drome started a unit of {up.SECOND_NODE}, "
                                 f"{time.time() - s['applied at']:.0f} s after it was applied, while the "
                                 f"first drome lives and unpacks {image['name']} (FS-865): {started}")
        if time.time() >= deadline:
            break
        time.sleep(POLL)
    left = up.left_by(s["instance"], image["chains"])
    assert left and set(s["cut_off"]) <= set(left), (
        f"the extraction of the first drome, {s['cut_off']}, which lives, is no longer there {seconds} s "
        f"later (FS-865): its extractions are {left}, and the image's "
        f"{up.extractions_of(up.snapshots(), set(image['chains']))}")

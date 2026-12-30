# SPDX-License-Identifier: Apache-2.0
"""academia taken by its pin (BEHAVIOUR-SPECS.md, 12.3; FS-957 to FS-960): drome names the academia it
uses in tools/academia.pin, the suite takes that release's image by its digest from the registry, the lock
lets the release's pull request move the pin, and drome uses no file of a tool's folder.

How each scenario is set up, and what its words are read as, is support/pins.py's docstring; how the
suite takes academia is support/academia_pin.py's.
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import academia as ac  # noqa: E402
from support import academia_pin as ap  # noqa: E402
from support import pins, suites  # noqa: E402
from support import types  # noqa: E402,F401

DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- BS-950: the pin names a release, and the suite runs it


@when('the pin is read')
def pin_read(context):
    pins.state(context.world)["read"] = pins.read_pin()


def read_of(w):
    got = pins.state(w).get("read")
    if got is None:
        raise AssertionError("the pin was not read before this step")
    return got


@then('it names {keys}, each once')
def names_each_once(context, keys):
    lines, _ = read_of(context.world)
    names = [k for k, _ in lines]
    want = pins.quoted(keys)
    problems = [f"it names {k!r} {names.count(k)} times" for k in want if names.count(k) != 1]
    no_problems(f"the pin names {names}", problems)


@then('its "{key:Name}" is "{prefix:Name}" and its "{version:Name}", with a digest')
def image_is_version(context, key, prefix, version):
    _, values = read_of(context.world)
    got = values.get(key, "")
    name, _, digest = got.partition("@")
    problems = []
    if name != f"{prefix}{values.get(version)}":
        problems.append(f"its name is {name!r}, not {prefix}{values.get(version)}")
    if not DIGEST.match(digest):
        problems.append(f"its digest is {digest!r}, not sha256: and 64 hexadecimal digits")
    no_problems(f"the pin's {key}, {got!r}", problems)


@then('the academia image the suite runs is the pin\'s "{key:Name}", with its digest, in the namespace '
      '"{namespace:Name}"')
def suite_runs_pin(context, key, namespace):
    _, values = read_of(context.world)
    ref = ap.reference(values.get(key))
    if ref is None:
        raise AssertionError(f"the pin's {key}, {values.get(key)!r}, is no <name>@sha256:<digest>")
    if namespace != ac.NAMESPACE:
        raise AssertionError(f"the suite runs academia in the namespace {ac.NAMESPACE}, not {namespace}")
    got, digest = ac.image()
    name, want = ref
    problems = []
    if not (got == name or got.endswith("/" + name)):
        problems.append(f"it is {got}, not {name}")
    if digest != want:
        problems.append(f"its digest is {digest}, not the pin's, {want}")
    no_problems(f"the academia image the suite runs, in the namespace {namespace}", problems)


# --- BS-951, BS-952: the suite takes academia from its pin


@given('a pin naming "{image:Name}" in a test registry with its true digest')
def pin_true(context, image):
    check_small(image)
    pins.pin_copy(context.world)


@given('a pin naming "{image:Name}" in a test registry with its "{key:Name}" naming an image it lacks')
def pin_names_absent(context, image, key):
    check_small(image)
    if key != "registry":
        raise AssertionError(f"the step changes the image registry names, not {key}")
    pins.pin_copy(context.world, key)


@given('a pin naming "{image:Name}" in a test registry with the digest of its "{key:Name}" changed')
def pin_digest_changed(context, image, key):
    check_small(image)
    if key != "image":
        raise AssertionError(f"the step changes the digest of image, not of {key}")
    pins.pin_copy(context.world, "image")


def check_small(image):
    if image != pins.SMALL:
        raise AssertionError(f"the area's test image is {pins.SMALL}, not {image}")


@when('the suite takes academia from it into an empty namespace')
def takes_into_empty(context):
    w = context.world
    got = pins.held(w, pins.the_pin(w)["name"])
    if got:
        raise AssertionError(f"the namespace {pins.namespace(w)} already holds {got}")
    pins.take(w)


@given('the suite has taken academia from a pin naming "{image:Name}" in a test registry into an empty namespace')
def has_taken(context, image):
    w = context.world
    check_small(image)
    pins.pin_copy(w)
    got = pins.take(w)
    problems = ([pins.said(got)] if got["status"] != 0 else []) + pins.holds_problems(w)
    no_problems("taking academia from the pin naming small-image", problems)


@when('it takes academia from that pin again')
def takes_again(context):
    pins.take(context.world)


@then('the namespace holds "{image:Name}" with the pin\'s digest')
def namespace_holds(context, image):
    w = context.world
    check_small(image)
    got = pins.last_take(w)
    problems = ([f"it stopped: {pins.said(got)}"] if got["status"] != 0 else []) + pins.holds_problems(w)
    no_problems(f"taking academia into {pins.namespace(w)}", problems)


def stops_problems(w, key, values):
    got = pins.last_take(w)
    text = got["out"] + got["err"]
    problems = []
    if got["status"] == 0:
        problems.append("it did not stop")
    if key not in text:
        problems.append(f"it does not name {key}")
    problems += [f"it does not name {v}" for v in values if v not in text]
    left = pins.held(w, pins.the_pin(w)["name"])
    if left:
        problems.append(f"the namespace holds {left}")
    return [f"{p} ({pins.said(got)})" for p in problems[:1]] + problems[1:]


@then('it stops naming "{key:Name}" and its address, and the namespace holds no image of that reference')
def stops_naming_address(context, key):
    w = context.world
    p = pins.the_pin(w)
    if key != "registry":
        raise AssertionError(f"the address is registry's, not {key}'s")
    no_problems("taking academia from a pin whose registry holds no such image",
                stops_problems(w, key, [p["values"]["registry"]]))


@then('it stops naming "{key:Name}" and both digests, and the namespace holds no image of that reference')
def stops_naming_digests(context, key):
    w = context.world
    p = pins.the_pin(w)
    if key != "image":
        raise AssertionError(f"the digests are image's, not {key}'s")
    no_problems("taking academia from a pin whose image's digest differs",
                stops_problems(w, key, [p["digest"], p["true"]["digest"]]))


@then('nothing is downloaded, and the namespace holds "{image:Name}" with the pin\'s digest')
def nothing_downloaded(context, image):
    w = context.world
    check_small(image)
    got = pins.last_take(w)
    problems = []
    if got["gets"]:
        problems.append(f"the registry had {got['gets']} requests")
    if got["status"] != 0:
        problems.append(f"it stopped: {pins.said(got)}")
    no_problems("taking academia from that pin again", problems + pins.holds_problems(w))


# --- BS-953: the lock lets the pin's bump through, and only it. "It passes" and "it fails, naming ..."
# are BS-1003's of the push's verdict too (steps/suites.py).


@given('a pull request of "{author:Name}" from the branch "{branch}", changing {files}')
def pull_request(context, author, branch, files):
    if author != pins.CODER:
        raise AssertionError(f"the lock's exception is {pins.CODER}'s, not {author}'s")
    changed = pins.quoted(files)
    if not changed or not files.rstrip().endswith(("alone", '"')):
        raise AssertionError(f"the step changes files named in quotes, not {files!r}")
    pins.pull_request(context.world, branch, changed)


@when('the lock checks it')
def lock_checks(context):
    pins.lock_checks(context.world)


@then('it passes')
def judge_passes(context):
    no_problems(*pins.passes(context.world))


@then('it fails, naming {files}')
def judge_fails(context, files):
    no_problems(*pins.fails(context.world, pins.quoted(files)))


# --- BS-954: drome uses no file of a tool's folder


@when("drome's repository is read")
def repository_read(context):
    pins.repository_read(context.world)


@then("no file under {roots}, but {but} and the tools' folders, names a path inside a tool's folder")
def no_file_names(context, roots, but):
    files = pins.files_read(context.world)
    tools, _ = suites.listed()
    if not tools:
        raise AssertionError(f"{suites.LIST} lists no tool")
    folders = [f"tools/{t}/" for t in tools]
    got = pins.naming(files, pins.quoted(roots), [*pins.quoted(but), *folders], folders)
    no_problems("drome's repository", [f"{f} names {', '.join(p)}" for f, p in sorted(got.items())])


@then('every module "{folder}" imports is of "{same}" or of Python\'s standard library')
def imports_own_or_stdlib(context, folder, same):
    if folder != same:
        raise AssertionError(f"the step reads the imports of a folder as of itself, not {folder} as of {same}")
    pins.files_read(context.world)
    got = pins.foreign_imports(pins.ROOT / folder)
    no_problems(f"the modules {folder} imports", [f"{f} imports {m}" for f, m in got])

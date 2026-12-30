# SPDX-License-Identifier: Apache-2.0
"""The tools in drome's repository (BEHAVIOUR-SPECS.md, 12.4; FS-1000 to FS-1005): the list of the
tools' folders, the suites a change runs, a push's verdict, a release's suites, and what the lock keeps
of a tool's folder.

How each scenario is set up, and what its words are read as, is support/suites.py's docstring. The
verdict's "it passes" and "it fails, naming ..." are steps/academia_pin.py's, which reads whichever of
the lock and the verdict judged last.
"""
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from behave import given, then, when  # noqa: E402

from support import pins, suites  # noqa: E402
from support import types  # noqa: E402,F401


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


# --- BS-999: the list


@when('"{listing:Name}" is read beside the folders of "{folder:Name}" and CI\'s jobs')
def list_read(context, listing, folder):
    if (listing, folder) != (suites.LIST, "tools/"):
        raise AssertionError(f"the list is {suites.LIST}, of tools/, not {listing}, of {folder}")
    tools, none = suites.listed()
    suites.state(context.world)["read"] = {"tools": tools, "none": none, "files": pins.repository_files(),
                                           "jobs": suites.jobs(suites.LINUX)}


def read_of(context):
    got = suites.state(context.world).get("read")
    if got is None:
        raise AssertionError(f"{suites.LIST} was not read before this step")
    return got


@then('every tool it lists has a folder and a job of its name')
def tools_have_folder_and_job(context):
    r = read_of(context)
    no_problems(suites.LIST, suites.list_problems(r["tools"], r["files"], r["jobs"]))


@then('every folder of "{folder:Name}" that holds a "{manifest:Name}" is listed')
def folders_listed(context, folder, manifest):
    r = read_of(context)
    no_problems(suites.LIST, [f"it does not list {folder}{t}, which holds a {manifest}"
                              for t in suites.unlisted_folders(r["tools"], r["files"], folder, manifest)])


@then('no path it lists as read by no suite is under {roots}, but {but}')
def none_paths(context, roots, but):
    r = read_of(context)
    got = suites.none_problems(r["none"], pins.quoted(roots), pins.quoted(but))
    no_problems(suites.LIST, [f"it lists {p} as read by no suite" for p in got])


# --- BS-1000, BS-1001: what a change runs


@given("the scenario's repository, and a branch that changes {files}")
def branch_changes(context, files):
    suites.branch_changing(context.world, suites.changes(files))


@when('the picker is asked what the branch runs')
def asked_branch(context):
    suites.ask(context.world, f"refs/heads/{suites.BRANCH}")


@when('the picker is asked what the branch runs, compared with a commit the repository does not hold')
def asked_against_unknown(context):
    suites.ask(context.world, f"refs/heads/{suites.BRANCH}", against=uuid.uuid4().hex + "0" * 8)


@then('it names {named:Suites}')
def it_names(context, named):
    no_problems("the picker", suites.answer_problems(context.world, suites.suites_named(named)))


# --- BS-1002: what a change is measured from


@given("the scenario's repository, where a branch's first commit changes {files}")
def branch_first_commit(context, files):
    w = context.world
    suites.branch_changing(w, suites.changes(files))
    # A tool that no row of the scenario names, so that main's own move shows if it is counted.
    suites.main_moves_on(w, "academia")


@given("the scenario's repository, where every suite passed, and then {files} changed and drome's suite did not "
       "pass")
def passed_then_changed(context, files):
    w = context.world
    changed = suites.changes(files)
    suites.new_repository(w, suites.base_paths(changed))
    for s in suites.every_suite():
        suites.passed(w, s)
    suites.change(w, changed)


@given("the scenario's repository, where {files} changed, and then every suite passed")
def changed_then_passed(context, files):
    w = context.world
    changed = suites.changes(files)
    suites.new_repository(w, suites.base_paths(changed))
    suites.change(w, changed)
    for s in suites.every_suite():
        suites.passed(w, s)


@given("the scenario's repository, where no suite is recorded as passed")
def none_passed(context):
    suites.new_repository(context.world)


@given('a later commit that changes {files} alone')
def later_commit(context, files):
    suites.change(context.world, suites.changes(files))


@when('the picker is asked what that commit runs on {ref}')
def asked_commit(context, ref):
    w = context.world
    branch = {"a branch": suites.BRANCH, f'"{suites.MAIN}"': suites.MAIN}.get(ref)
    if branch != suites.state(w)["branch"]:
        raise AssertionError(f"the scenario's commit is on {suites.state(w)['branch']}, not on {ref}")
    suites.fetch_passed(w)
    suites.ask(w, f"refs/heads/{branch}")


# --- BS-1003: the verdict


@given('the picker named {named:Suites}')
def picker_named(context, named):
    suites.state(context.world)["picked"] = suites.suites_named(named)


@given("CI's jobs ended {results}")
def jobs_ended(context, results):
    suites.state(context.world)["results"] = suites.results(results)


@when('the verdict is given')
def verdict_given(context):
    suites.give_verdict(context.world)


# --- BS-1004: a release


@when('the picker is asked what the tags "{a:Name}", "{b:Name}" and "{c:Name}" run')
def asked_tags(context, a, b, c):
    w = context.world
    repo = suites.new_repository(w)
    answers = []
    for tag in (a, b, c):
        pins.git(repo, "tag", tag)
        answers.append((tag, suites.ask(w, f"refs/tags/{tag}")))
    suites.state(w)["tags"] = answers


@then('it names every suite for the first two, and not "{suite:Name}" for the third')
def tags_named(context, suite):
    answers = suites.state(context.world).get("tags")
    if answers is None:
        raise AssertionError("the picker was asked about no tag before this step")
    problems = [f"for {tag}, {p}" for tag, got in answers[:2]
                for p in suites.names_problems(got, suites.every_suite())]
    tag, got = answers[2]
    if suite in got["suites"]:
        problems.append(f"for {tag}, it names {got['suites']}")
    no_problems("the picker", problems)


@then('the release workflow has a job for each suite, and builds only after the verdict passes')
def release_workflow(context):
    no_problems(suites.RELEASE, suites.release_problems(suites.jobs(suites.RELEASE), suites.every_suite()))


# --- BS-1005: the lock


@given('the scenario\'s repository, and a pull request of "{author:Name}" from the branch "{branch:Name}", '
       'changing {files}')
def pull_request(context, author, branch, files):
    if author != pins.CODER:
        raise AssertionError(f"the lock is against {pins.CODER}, not {author}")
    suites.pull_request(context.world, branch, suites.changes(files))


@when('the lock checks the pull request')
def lock_checks(context):
    pins.lock_checks(context.world)


@then('the lock passes')
def lock_passes(context):
    no_problems(*pins.passes(context.world))


@then('the lock fails, naming {files}')
def lock_fails(context, files):
    no_problems(*pins.fails(context.world, pins.quoted(files)))

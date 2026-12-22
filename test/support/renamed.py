# SPDX-License-Identifier: Apache-2.0
"""The names area 4.8 changed (ARCHITECTURE.md, "drome's API, from area 4.8", "What is renamed"):
drome's tool `drome_fail` is `drome_end`, the client's `inbox()` is `requests()` and its
`answer()` is `response()`, with no alias.

The closed areas' steps spell these names, and must pass against drome as it stands and against
drome once 4.8 is built, as area 2.5's `source` is declared only once 2.5 is built
(World.areas_built). So:

- **drome's tool** is `drome_end` once drome's build() lists 4.8, and `drome_fail` before. The
  World notes the areas when it starts drome (World.note_build), before any step scripts a model
  or a program.
- **The CLI's commands and the API's routes**, `drome answer` and `drome inbox`, `…/answer` and
  `/v0/inbox`, and the answer's body key `answer`, are `response` and `requests` once drome's
  build() lists 4.8, as the tool is.
- **The client's methods** are the new ones when the client has them, and the old ones before:
  a client is built with its drome, so having `response()` is the same news as 4.8 being built.

Area 4.8's own steps never come here: they call `drome_end`, `requests()` and `response()`
by name, so that, until 4.8 is built, they fail at what is not built."""

AREA = "4.8"
NEW_METHODS = {"inbox": "requests", "answer": "response"}

_built = False


def note(areas):
    """What build() said the scenario's drome has built."""
    global _built
    _built = AREA in set(map(str, areas or []))


def end_tool():
    """drome's tool that ends an attempt for a reason other than its answer, as drome offers it."""
    return "drome_end" if _built else "drome_fail"


def client_method(method, has):
    """The client's name for `method`, one of the old names: the new one when `has(new)`."""
    new = NEW_METHODS.get(method)
    return new if new and has(new) else method


def name(old):
    """The CLI's command, the API's route or the body's key for `old`, `answer` or `inbox`, as
    drome's build has it."""
    return NEW_METHODS.get(old, old) if _built else old

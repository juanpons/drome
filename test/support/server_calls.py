# SPDX-License-Identifier: Apache-2.0
"""A Tool is a server (BEHAVIOUR-SPECS.md, 11.1; FUNCTIONAL-SPECS.md, 11.1, "How the earlier areas
are read"; ARCHITECTURE.md, "A Tool is a server (area 11.1)"): what the harness of the areas
before section 11 needs of it. On the standard library alone, so that a double may use it.

- **A server Tool** names an `mcp://` endpoint or a `server`; it lists `calls`, and what differs
  between calls is each call's (FS-870, FS-871). **drome's own Tools**, its ssh Tool and the Tools
  of class `sandbox`, list none and are as they were.
- **A Tool the earlier areas name by one name**, as `probe-reads`, is a server Tool listing one
  call of that name, the name its server lists (FS-641 as FS-873 reads it): `listed()` gives its
  spec that form, the seven fields that are a call's moved into the call, the server's part left
  on the Tool.
- **The name a model is offered** for a call is `<tool>_<call>` (FS-879), so `probe-reads` is
  offered as `probe-reads_probe-reads`; a Tool's name holds no `_`, so the first `_` divides the
  two. A name with no `_` is one of drome's own Tools, and a name that begins `drome_` is a tool
  drome itself offers a model (`drome_read`, `drome_wait`), whole. On the Claude Code wire (area
  1.11) the name carries the prefix `mcp__drome__` before it.
"""

CALL_FIELDS = ("class", "riskClass", "idempotencyKey", "targetArg", "compensation", "description",
               "parameters")
BUILT_IN = "drome"
WIRE_PREFIX = "mcp__drome__"


def is_server(spec):
    """Whether `spec` is a server Tool's: it names a `server`, or an `mcp://` endpoint."""
    return isinstance(spec, dict) and (
        "server" in spec or str(spec.get("endpoint") or "").startswith("mcp://"))


def listed(spec, name):
    """`spec` in the form area 11.1 gives a server Tool: one call named `name`, holding what is a
    call's. One of drome's own Tools, and a spec that lists its calls already, is given back as it
    is. A new dict; the fields keep their order."""
    if not is_server(spec) or "calls" in spec:
        return spec
    out = {k: v for k, v in spec.items() if k not in CALL_FIELDS}
    out["calls"] = {name: {k: spec[k] for k in spec if k in CALL_FIELDS}}
    return out


def listing(manifest):
    """A Tool manifest with its spec as `listed()` gives it, its one call named as the Tool: in
    place, and returned. Any other manifest is returned as it is."""
    if isinstance(manifest, dict) and manifest.get("kind") == "Tool" and isinstance(manifest.get("spec"), dict):
        manifest["spec"] = listed(manifest["spec"], (manifest.get("metadata") or {}).get("name"))
    return manifest


def one_call(spec, name=None):
    """What is a call's in a Tool's spec, for a reader that took it from the spec itself: the call
    `name`, or the only call, of a server Tool; the spec itself for one of drome's own."""
    calls = (spec or {}).get("calls") if isinstance(spec, dict) else None
    if not isinstance(calls, dict):
        return spec or {}
    if name in calls:
        return calls[name] or {}
    return next(iter(calls.values()), None) or {} if len(calls) == 1 else {}


def offered(tool, call=None):
    """The name a model is offered for `call` of the server Tool `tool`: `<tool>_<call>`, the
    call named as the Tool where none is given. A `@version` of the Tool is left aside."""
    tool = str(tool).split("@")[0]
    return f"{tool}_{call if call is not None else tool}"


def unwired(name):
    """`name` without the Claude Code wire's prefix, if it has it."""
    name = str(name or "")
    return name[len(WIRE_PREFIX):] if name.startswith(WIRE_PREFIX) else name


def split(name):
    """(tool, call) of an offered name, divided at its first `_`; (name, None) for a name with no
    `_`, one of drome's own Tools, and for a tool drome itself offers, `drome_…`. A `@version`
    after the Tool's name is left aside."""
    name = str(name or "")
    head, sep, rest = name.partition("_")
    if not sep or not head or head == BUILT_IN:
        return name.split("@")[0], None
    return head.split("@")[0], rest


def tool_of(name):
    """The Tool an offered name is of, any `@version` left aside: `probe-reads` for
    `probe-reads_probe-reads`, for `probe-reads@2` and for `probe-reads`; `drome_read` whole."""
    return split(unwired(name))[0]


def is_offer_of(name, target):
    """Whether the offered `name` is what a step means by `target`: the Tool `target` offered
    through its one call or as one of drome's own, a call reference `<tool>.<call>`, or the
    offered name itself."""
    name, target = unwired(name), str(target)
    if name == target or name.split("@")[0] == target:
        return True
    tool, call = split(name)
    if call is None:
        return tool == target.split("@")[0]
    if "." in target:
        t, _, c = target.partition(".")
        return (tool, call) == (t.split("@")[0], c)
    return tool == target.split("@")[0] and call == tool


def chosen(names, target):
    """The name among `names`, those a request offers, that a script's `target` means, or None:
    an exact name first, then the Tool's one call or the call reference."""
    names = [n for n in names if isinstance(n, str)]
    for n in names:
        if n == target or n.split("@")[0] == target:
            return n
    for n in names:
        if is_offer_of(n, target):
            return n
    return None


def called(target):
    """The name a script sends for `target` when no request offers it: `<tool>_<call>` for a call
    reference, and `target` itself otherwise, as before area 11.1."""
    target = str(target)
    if "." in target:
        t, _, c = target.partition(".")
        return f"{t.split('@')[0]}_{c}"
    return target

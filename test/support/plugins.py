# SPDX-License-Identifier: Apache-2.0
"""Section 11's shared support: tools installed while drome serves (BEHAVIOUR-SPECS.md, 11.1 to 11.6;
ARCHITECTURE.md, "Tools installed while drome serves, from areas 11.1 to 11.6"; specs/TOOLS.md, T-15
and T-16). What every area of the section builds on; each area's own support is beside it.

- **A step that needs one of these areas fails as not implemented** until drome's build lists it:
  `require(w, area)`, called by each Given that sets something up and each When, before anything
  is sent.
- **The four surfaces** are named as the section names them: "the command" (`drome <command> …`),
  "the MCP tool" (the tool of that name on a `drome mcp` started as the caller), "the API" (the
  client's `_json` on the route itself) and "the Python client" (the client's method of that
  name). They are area 5.28's four (support/listings.py), whose `call` makes each of them, as the
  owner in the tests' own process and as a member in one of that person's.
- **`kit`** is a test tool server at an endpoint (doubles/toolserver.py) under the name the scenario
  gives it among the world's doubles. It lists `read`, `write` and `other`, each with a
  description and an `inputSchema`, and records every request it receives; `slow`, which it keeps
  as a task, `make`, and any other tool are listed where a scenario names them. "The Tool `kit`"
  names that server and lists `read`, of class `reads`, and `write`, of class `acts` with a
  compensation of none and the risk class `change-device`; its `source` is public and trusted, as
  section 10's test Tools are, unless a scenario gives another.
- **The test tool `kit`** (areas 11.3 and 11.6) is that server serving a template that lists `read`,
  of class `reads`, and `write`, of class `acts` with the risk class `send-outside`, and the skill
  `kit-skill` of the files `SKILL.md` and `notes.md`. **The conforming test tool server** is the
  same double as it starts: its template names it `probe-kit` and lists `probe` and `slow`, and it
  serves the skill `probe-kit`.
- **A test tool in an image** is the started test tool (doubles/mcptool.c in an image of
  doubles/images.py) holding the same template, skills and listing as files. Every image a
  scenario of this section makes holds a mark of the scenario's own in its script, so that its
  name is the scenario's alone. Its server keeps a journal under that mark where its unit has a
  `/state`: a line at each start and at each request.
- **What a server drome started received, whatever became of its answers**, is read from that
  journal: the lines holding the mark in any file under drome's state directory, where drome
  keeps a Tool's `/state` (ARCHITECTURE.md names `tools/<project>/<name>/state` "at this
  writing", so the directory is searched, not named).
- **A unit that belongs to no job**, a kept server's, an installation's one start and a direct
  call's of a started Tool, is found by the labels ARCHITECTURE.md gives it ("Units that belong to
  no job", specs-11-v2): `org.drome.unit` (`kept`, `install`, `call`), `org.drome.tool`
  (`<project>/<name>`), `org.drome.tool.version` and `org.drome.call`; among the containers of
  the scenario's own image, which keeps another scenario's drome's units of a Tool of the same name
  apart. It runs where its task does; **its starts** are containerd's task starts of such units,
  from the events watched since the image was made, each container's labels read as it was made.
"""
import copy
import json
import time
from pathlib import Path

import yaml

from doubles import control, images
from support import listings as li
from support import outside as oa
from support import own_images
from support import programs
from support import tool_defs as td
from support.world import TRUSTED_SOURCE

AREAS = {
    "11.1": "a Tool is a server that lists its calls",
    "11.2": "drome tool check reads the template and the skills a tool brings",
    "11.3": "one operation installs a tool from where its server is",
    "11.4": "a started Tool may declare that drome keeps its server",
    "11.5": "the front door lists the calls of the installed tools and makes one",
    "11.6": "drome serves the skills an installation read",
}
OWNER, MEMBER, MEMBER_2 = oa.OWNER, oa.MEMBER, oa.MEMBER_2
PA, PB = li.PA, li.PB
COMMAND, MCP_TOOL, API, CLIENT = "the command", "the MCP tool", "the API", "the Python client"
SURFACES = {COMMAND: li.CLI, MCP_TOOL: li.MCP, API: li.API, CLIENT: li.LIB}
KIT, KIT_SKILL, PROBE_KIT = "kit", "kit-skill", "probe-kit"
NONE = {"reason": "a test tool: its act changes nothing outside it"}
SCHEMA = {"type": "object", "properties": {"id": {"type": "string"}}}
MIB = 1 << 20


def state(w):
    return w.proj.setdefault("plugins", {})


def require(w, area):
    if area not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {area}, in which "
                             f"{AREAS[area]}")


def no_problems(what, problems):
    assert not problems, f"{what}: " + "; ".join(problems)


def mark(w):
    """The scenario's own mark: what its images and its journals hold and no other scenario's do."""
    s = state(w)
    if "mark" not in s:
        s["mark"] = f"mark-{programs.nonce()}"
    return s["mark"]


# --- the call a scenario made last, for the wordings two areas share (steps/plugins_shared.py)


def note_call(w, answered, failed):
    """The scenario's last call: `answered()` gives what keeps it from having been answered with a
    result that is no error, and `failed(cls, code, holds)` what keeps its attempt from having
    failed with that class and a reason holding the code and each of `holds`."""
    state(w)["last call"] = {"answered": answered, "failed": failed}


def last_call(w):
    got = state(w).get("last call")
    if got is None:
        raise AssertionError("no node of the scenario made a call before this step")
    return got


# --- the four surfaces


def surface_of(text):
    """"through the command" as area 5.28's name for that surface."""
    name = text[len("through "):] if text.startswith("through ") else text
    if name not in SURFACES:
        raise AssertionError(f"the section's surfaces are {', '.join(SURFACES)}, not {text!r}")
    return SURFACES[name]


def ask(w, who, surface, area, command, *, api, cli, arguments, lib):
    """`who` asks `command` through `surface`, named as the section or as area 5.28 names it: what
    it answered, {"surface", "who", "command", "refused", "answer", "texts", "asked", "answered"}
    (support/listings.py, `call`). The guard is this section's; the surfaces are area 5.28's,
    which is built."""
    require(w, area)
    return li.call(w, who, SURFACES.get(surface, surface), li.AREA, command,
                   api=api, cli=cli, arguments=arguments, lib=lib)


def given(**params):
    return {k: v for k, v in params.items() if v is not None and v is not False}


# --- kit, a test tool server at an endpoint


def entry(name, description=None, schema=None):
    return {"name": name, "description": description or f"The call {name} of the test tool kit: it "
            "answers what it was given. Give `id`, any string.",
            "inputSchema": copy.deepcopy(schema or SCHEMA)}


def kit(w, name=KIT, tools=("read", "write", "other")):
    """The test tool server `name`, started once for the scenario and listing `tools`."""
    if name not in w.doubles:
        w.api  # noqa: B018 - drome must be there before anything is set up for it
        w.doubles[name] = control.toolserver()
        listing(w, name, [entry(t) for t in tools])
    return w.doubles[name]


def listing(w, name, entries):
    """What `name` lists from now on, kept as the scenario's own."""
    w.doubles[name].control("listing", {"tools": entries})
    state(w).setdefault("listings", {})[name] = copy.deepcopy(entries)


def listed(w, name=KIT):
    got = state(w).get("listings", {}).get(name)
    if got is None:
        raise AssertionError(f"the scenario has no test tool server {name}")
    return copy.deepcopy(got)


def listed_entry(w, call, name=KIT):
    found = [e for e in listed(w, name) if e["name"] == call]
    if not found:
        raise AssertionError(f"{name} lists no {call}: {[e['name'] for e in listed(w, name)]}")
    return found[0]


def also_lists(w, name, *calls):
    """`name` lists `calls` too, those it does not list yet."""
    entries = listed(w, name)
    have = {e["name"] for e in entries}
    entries += [entry(c) for c in calls if c not in have]
    listing(w, name, entries)


def change_description(w, name=KIT, call=None):
    """The description `name` serves, of `call` or of every tool, changed: the new entries."""
    entries = listed(w, name)
    for e in entries:
        if call is None or e["name"] == call:
            e["description"] = f"{e['description']} Changed {programs.nonce()}."
    listing(w, name, entries)
    return entries


def received(w, name=KIT, method=None, call=None):
    """What `name` received, in order: of `method`, and for tools/call of the tool `call`."""
    got = w.doubles[name].received()
    if method is not None:
        got = [e for e in got if e.get("method") == method]
    if call is not None:
        got = [e for e in got if e.get("name") == call]
    return got


def calls_received(w, name=KIT, call=None):
    return received(w, name, "tools/call", call)


def summary(entries):
    return [(e.get("method") or e.get("http"), e.get("name") or e.get("uri"), e.get("status")) for e in entries]


# --- Tool manifests, in the form of area 11.1

KIT_CALLS = {"read": {"class": "reads"},
             "write": {"class": "acts", "riskClass": "change-device", "compensation": dict(NONE)}}


def tool_manifest(w, name, spec, project=None, source=True):
    """A server Tool holding `spec`, which lists its `calls`: its version the next of the
    scenario's, public and trusted unless `spec` gives a source or `source` is False."""
    w.versions[name] = w.versions.get(name, 0) + 1
    full = copy.deepcopy(spec)
    if source and "2.5" in w.areas_built():
        full.setdefault("source", dict(TRUSTED_SOURCE))
    doc = {"apiVersion": "drome/v0", "kind": "Tool",
           "metadata": {"name": name, "version": w.versions[name]}, "spec": full}
    if project:
        doc["metadata"]["project"] = project
        return doc
    return w.placed(doc)


def kit_spec(w, name=KIT, calls=None, **server_part):
    """The spec of a Tool naming the test tool server `name`, listing `calls` or the Tool `kit`'s."""
    return dict({"endpoint": kit(w, name).endpoint, "calls": copy.deepcopy(calls or KIT_CALLS)},
                **server_part)


def apply(w, doc):
    """The owner's apply of one Tool: drome's entry for it, kept as the scenario's answer
    (support/tool_defs.py)."""
    return td.apply(w, doc)


def registered(w, doc, area):
    """The owner's apply of a Tool that drome must register."""
    require(w, area)
    got = td.apply(w, doc)
    name = doc["metadata"]["name"]
    if got.get("outcome") != "registered":
        raise AssertionError(f"drome answered the Tool {name} {got.get('outcome')!r}, not registered: "
                             f"{got.get('reasons')}")
    classes = [c.get("class", "acts") for c in doc["spec"].get("calls", {}).values()]
    w.classes[name] = "acts" if "acts" in classes else "reads"
    w.settings.setdefault(name, {})
    state(w).setdefault("tools", {})[name] = doc
    w.synced()
    return got


def kit_tool(w, area, name=KIT, calls=None, project=None, **server_part):
    """"The Tool `kit`", applied by the owner: its manifest."""
    doc = tool_manifest(w, name, kit_spec(w, name, calls, **server_part), project)
    registered(w, doc, area)
    return doc


def read_tool(w, name, version=None, project=None):
    """`GET /v0/objects/Tool/<name>`, as the owner: the object, or an AssertionError saying what
    drome answered."""
    from support import objects as ob
    got = ob.client_call(w, OWNER, "object", "Tool", name, **given(version=version, project=project))
    if got["refused"] or not isinstance(got["answer"], dict):
        raise AssertionError(f"object(Tool, {name}, {version}) answered "
                             f"{json.dumps(got['answer'], ensure_ascii=False)[:500]}")
    return got["answer"]


def spec_of(obj):
    """An object's spec, where drome answers one, or the object itself."""
    return obj.get("spec") if isinstance(obj.get("spec"), dict) else obj


def calls_of(obj):
    """`calls` of a Tool object, at its top or in its spec: {call: {…, "definition": {…}}}."""
    got = obj.get("calls") if isinstance(obj.get("calls"), dict) else spec_of(obj).get("calls")
    if not isinstance(got, dict):
        raise AssertionError(f"the Tool reads with no calls: {json.dumps(obj, ensure_ascii=False)[:600]}")
    return got


def definition_problems(obj, call, description, parameters):
    """What keeps the object's call from reading with that definition (FS-873)."""
    c = calls_of(obj).get(call)
    if not isinstance(c, dict):
        return [f"it reads with no call {call}, only {sorted(calls_of(obj))}"]
    d = c.get("definition") or {}
    out = []
    if d.get("description") != description:
        out.append(f"{call} reads with the description {d.get('description')!r}, not {description!r}")
    if d.get("parameters") != parameters:
        out.append(f"{call} reads with the parameters {json.dumps(d.get('parameters'))}, not "
                   f"{json.dumps(parameters)}")
    return out


# --- what a tool brings: a template and skills

TEMPLATE_CALLS = {"read": {"class": "reads"},
                  "write": {"class": "acts", "riskClass": "send-outside", "compensation": dict(NONE)}}


def template_text(name, calls):
    """A tool's template (T-15; SCHEMA.yaml, `toolTemplate`), as YAML."""
    return yaml.safe_dump({"apiVersion": "drome/v0", "kind": "Tool", "metadata": {"name": name},
                           "spec": {"calls": copy.deepcopy(calls)}}, sort_keys=False)


def skill_md(name, body=None, frontmatter=True, described=None):
    """A `SKILL.md`: YAML frontmatter naming the skill, then a body of the scenario's own."""
    body = body or f"# {name}\n\nHow to use the test tool: call `read` to read and `write` to act.\n"
    if not frontmatter:
        return body
    head = yaml.safe_dump({"name": name, "description": described or f"How to use the test tool of {name}."},
                          sort_keys=False)
    return f"---\n{head}---\n{body}"


def kit_skills(w, name=KIT_SKILL, nonce=None):
    """The files of the skill `kit-skill`, the scenario's own bytes: {name: {path: text}}."""
    nonce = nonce or programs.nonce()
    return {name: {"SKILL.md": skill_md(name, f"# {name}\n\nRead with `kit.read`, act with `kit.write`. "
                                                f"{nonce}\n"),
                   "notes.md": f"Notes of {name}, for the reader who wants more. {nonce}\n"}}


def brings(w, name=KIT, template=None, skills=None, calls=None, called=None):
    """The test tool server `name` serves this template and these skills from now on; with
    neither given, "the test tool `kit`"'s: a template naming it `called` (its own name unless
    given) with TEMPLATE_CALLS, and the skill `kit-skill`. What it serves is kept as the
    scenario's own."""
    server = kit(w, name)
    if template is None:
        template = template_text(called or name, calls or TEMPLATE_CALLS)
    if skills is None:
        skills = kit_skills(w)
    server.control("template", {"text": template})
    server.control("skills", {"skills": skills})
    state(w).setdefault("brings", {})[name] = {"template": template, "skills": copy.deepcopy(skills)}
    return state(w)["brings"][name]


def brought(w, name=KIT):
    got = state(w).get("brings", {}).get(name)
    if got is None:
        raise AssertionError(f"the scenario's test tool server {name} serves no template of its own")
    return got


def conforming(w, name=PROBE_KIT):
    """The conforming test tool server of area 11.2, under `name` among the world's doubles: as
    doubles/toolserver.py starts, serving its own template and skill."""
    if name not in w.doubles:
        w.api  # noqa: B018
        w.doubles[name] = control.toolserver()
    return w.doubles[name]


# --- installing


def spec_file(w, spec):
    """`spec`, the server's part an installation is given, as a YAML file of the scenario's."""
    path = Path(w.tmp) / f"install-spec-{programs.nonce()}.yaml"
    path.write_text(yaml.safe_dump(spec, sort_keys=False), encoding="utf-8", newline="\n")
    return path


def install(w, who=OWNER, surface=API, *, endpoint=None, image=None, command=None, name=None,
            project=None, credential=None, outside=False, keep=False, state_mib=None, spec=None,
            area="11.3"):
    """`who` installs a tool through `surface` (FS-894): what it answered, as `ask` gives it, kept
    as the scenario's last installation. `keep` and `state_mib` go through the command and the
    API, whose names for them FS-906 gives; the Python client takes the arguments FS-894 names."""
    body = given(endpoint=endpoint, image=image, command=list(command) if command else None, name=name,
                 project=project, credential=credential, outside=outside, keep=keep, stateMiB=state_mib,
                 spec=copy.deepcopy(spec) if spec is not None else None)
    s = SURFACES.get(surface, surface)
    cli = li.flags(name=name, project=project, credential=credential, outside=outside, keep=keep)
    if state_mib is not None:
        cli += ["--state-mib", str(state_mib)]
    if spec is not None and s == li.CLI:
        cli += ["--spec", str(spec_file(w, spec))]
    cli = ([endpoint] + cli) if endpoint else (["--image", image] + cli + ["--", *(command or [])])
    lib = {k: v for k, v in body.items() if k not in ("keep", "stateMiB")}
    if s == li.LIB and (keep or state_mib is not None):
        raise AssertionError("the tests install with keep or a state through the command or the API "
                             "(FS-906 names them there)")
    got = ask(w, who, surface, area, "install", api=("POST", "/v0/install", body), cli=cli,
              arguments=body, lib=((), lib))
    got["sent"] = body
    state(w).setdefault("installs", []).append(got)
    return got


def installed(w, **kw):
    """An installation by the owner that drome must make: its answer's JSON."""
    got = install(w, **kw)
    if got["refused"] or not isinstance(got["answer"], dict):
        raise AssertionError(f"the installation was refused: {li.text_of(got)[:600]}")
    answer = got["answer"]
    name = answer.get("tool") or kw.get("name")
    if isinstance(name, str):
        w.versions[name] = answer.get("version") or w.versions.get(name, 0) + 1
        state(w).setdefault("installed", {})[name] = answer
    return answer


def last_install(w):
    got = state(w).get("installs")
    if not got:
        raise AssertionError("the scenario installed nothing")
    return got[-1]


# --- a test tool in an image


def tool_image(w, options=None, tools=None, template=None, skills=None, labels=None, name=None,
               journal=True):
    """The started test tool in an image of the scenario's own: doing what `options` say
    (doubles/mcptool.c), listing `tools` (entries, or names) in place of `probe` and `slow`, and
    serving `template` and `skills`. With `name`, imported under that name, replacing what it
    pointed to. Containerd's events are watched from here on, for the image's starts."""
    w.api  # noqa: B018
    opts = dict(options or {})
    if journal:
        opts.setdefault("journal", mark(w))
    else:
        opts.setdefault("mark", mark(w))   # no key of the script: it only makes the image the scenario's own
    if tools is not None:
        tools = [entry(t) if isinstance(t, str) else t for t in tools]
    try:
        files = images.tool_files(tools, template, skills)
        w.watch_execs()
        image = images.tool_image(opts, labels, files or None, name)
    except images.Unavailable as e:
        raise AssertionError(f"the test tool's image cannot be built on this host: {e}")
    if name is None:
        # Its tag is made from options holding the scenario's mark: no later scenario asks for it,
        # so it is removed when this one ends (issue #365). A name given is the caller's to remove.
        own_images.remove_at_end(w, image)
    state(w).setdefault("images", []).append(image)
    return image


def conforming_brings():
    """What the conforming test tool server as an image serves: its template names it `probe-kit`
    and lists `probe` and `slow`, which it lists as tools, and its skill is `probe-kit`."""
    return {"template": template_text(PROBE_KIT, {"probe": {"class": "reads"}, "slow": {"class": "reads"}}),
            "skills": {PROBE_KIT: {"SKILL.md": skill_md(PROBE_KIT)}}}


def conforming_image(w, options=None, **kw):
    """The conforming test tool server as an image (`conforming_brings`)."""
    return tool_image(w, options, **conforming_brings(), **kw)


def kit_image(w, options=None, tools=("read", "write", "other"), calls=None, called=KIT, skills=None,
              **kw):
    """A test tool `kit` in an image: listing `tools`, its template naming it `called` with `calls`
    or TEMPLATE_CALLS, and serving `skills` or none."""
    return tool_image(w, options, tools=list(tools), template=template_text(called, calls or TEMPLATE_CALLS),
                      skills=skills, **kw)


COMMAND_LINE = list(images.TOOL_COMMAND)


def started_spec(image, calls, keep=False, state_mib=None, resources=None, **server_part):
    """The spec of a started Tool on `image`, listing `calls`; kept, with a state, as given."""
    server = dict({"image": image, "command": list(COMMAND_LINE)}, **given(keep=keep, stateMiB=state_mib))
    spec = dict({"server": server, "calls": copy.deepcopy(calls)}, **server_part)
    if resources:
        spec["resources"] = dict(resources)
    return spec


def declared(call_names, cls="reads"):
    """`calls` in which each of `call_names` is of class `cls` and declares its own description and
    parameters, so that an apply reads no tools/list the scenario does not count."""
    return {c: dict({"class": cls, "description": f"The call {c} of a test tool.",
                     "parameters": copy.deepcopy(SCHEMA)},
                    **({"riskClass": "change-device", "compensation": dict(NONE)} if cls == "acts" else {}))
            for c in call_names}


# --- what containerd holds of an image, and what its servers wrote


UNIT, TOOL, TOOL_VERSION, CALL = "org.drome.unit", "org.drome.tool", "org.drome.tool.version", "org.drome.call"
UNIT_KINDS = ("kept", "install", "call")


def is_unit(labels, kind=None, tool=None, version=None, call=None):
    """Whether a container's labels make it a unit that belongs to no job, as ARCHITECTURE.md names
    them ("Units that belong to no job"): `org.drome.unit` one of UNIT_KINDS, or `kind`;
    `org.drome.tool`, `<project>/<name>`, naming `tool` (a name, or `<project>/<name>`);
    `org.drome.tool.version` `version`, and `org.drome.call` `call`, where given."""
    labels = labels or {}
    if labels.get(UNIT) not in ((kind,) if kind else UNIT_KINDS):
        return False
    named = str(labels.get(TOOL) or "")
    if tool is not None and named != tool and named.rsplit("/", 1)[-1] != tool:
        return False
    if version is not None and str(labels.get(TOOL_VERSION)) != str(version):
        return False
    return call is None or labels.get(CALL) == call


def image_containers(image, **match):
    """The ids of the units of the namespace, by their labels (`is_unit`, with `match`), whose image
    is `image`: the image is the scenario's own, which keeps another scenario's drome's units of a
    Tool of the same name apart."""
    from doubles import sandbox
    from support import runtime
    out = []
    for line in runtime.ctr("containers", "ls").splitlines()[1:]:
        cols = line.split()
        if len(cols) >= 2 and cols[1] == image and is_unit(sandbox.labels_of(cols[0]), **match):
            out.append(cols[0])
    return out


def running_units(image, **match):
    """The units of `image` (`image_containers`) whose task runs."""
    from support import runtime
    tasks = runtime.running_tasks()
    return [c for c in image_containers(image, **match) if tasks.get(c) == "RUNNING"]


def units_settle(image, count, timeout=30.0, **match):
    """The running units of `image`, read until there are `count` of them or `timeout` has passed."""
    deadline = time.time() + timeout
    while True:
        got = running_units(image, **match)
        if len(got) == count or time.time() >= deadline:
            return got
        time.sleep(0.5)


def starts(w, image, **match):
    """How many tasks containerd started in units of `image` (`is_unit`, with `match`), since the
    image was made: each container's labels as containerd's events saw it made."""
    if w.events is None:
        raise AssertionError("containerd's events were not watched for the image's starts")
    if w.events.proc.poll() is not None or w.events.unread:
        raise AssertionError(f"containerd's events could not be read: {w.events.unread[:3]}")
    with w.events.lock:
        events = list(w.events.events)
        labels = dict(w.events.labels)
    created = {e["event"].get("id"): e["event"].get("image") for e in events
               if e["topic"] == "/containers/create"}
    return sum(1 for e in events if e["topic"] == "/tasks/start"
               and created.get(e["event"].get("container_id")) == image
               and is_unit(labels.get(e["event"].get("container_id")), **match))


def journal(w, what=None):
    """The lines the scenario's servers wrote to their journals, wherever drome keeps a Tool's
    `/state`: [(what, start, a, b)], `what` "start" or "request", in each file's order; with
    `what`, only those. A request's `a` is its method and `b` the tool it names, or "-"."""
    m = mark(w)
    out = []
    for path in sorted(Path(w.drome.state).rglob("journal")):
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            cols = line.split(" ")
            if len(cols) >= 5 and cols[0] == m and (what is None or cols[1] == what):
                out.append((cols[1], cols[2], cols[3], cols[4]))
    return out


def journal_requests(w, method=None, start=None):
    """[(start, method, tool)] of the requests the scenario's servers journalled."""
    return [(s, a, b) for _, s, a, b in journal(w, "request")
            if (method is None or a == method) and (start is None or s == start)]


def journal_starts(w):
    """The starts the scenario's servers journalled, in order."""
    return [s for _, s, _, _ in journal(w, "start")]


def state_left(w):
    """The files under drome's state directory that hold the scenario's mark: what a Tool's
    `/state` left on drome's host."""
    m = mark(w).encode()
    found = []
    for path in sorted(Path(w.drome.state).rglob("*")):
        try:
            if path.is_file() and path.stat().st_size < 64 * MIB and m in path.read_bytes():
                found.append(str(path))
        except OSError:
            continue
    return found

# SPDX-License-Identifier: Apache-2.0
"""Area 1.11, Claude Code as a model's wire (ARCHITECTURE.md, "drome's API, from area 1.11").

- **The fake claude** (doubles/fake_claude.py) is installed for every scenario of @area-1.11 in
  the scenario's folder, its `bin` put first on the `PATH` drome is started with (prepare(),
  from environment.py), and scripted through its `script.json`. "Each fake claude" is each of
  its runs; a run of `claude --version` is one too, in the same environment, but "one claude per
  request" counts the `-p` runs alone (ARCHITECTURE, "Test doubles").
- **A login** is in `<state>/claude-code/.credentials.json` for every scenario, as the owner puts
  one there (FS-534): a token of the scenario's own, or BS-497's marker.
- **The fake Anthropic API** (doubles/anthropic.py) runs as the double `fake-anthropic`, and the
  seam `claude_code_upstream` names it to drome, again after any restart of drome.
- **The calls of a node on this wire** are its step intents to the Model; each `-p` run belongs
  to the call its `ANTHROPIC_BASE_URL` names, `http://127.0.0.1:<port>/claude-code/<call>/`.
  drome's request to the adapter is `rebuild(job, call)`; the n-th request Anthropic received is
  `rebuild(job, call, upstream=n)`, and the log's `upstream` and `connection` records name the
  call (ARCHITECTURE, "The records", "Rebuilding").
- **"Byte for byte"** of a request is its request line, each header's name and value in order,
  and its body, each compared exactly once the bytes are split at the blank line, so that a body
  sent in chunks is compared by its bytes. The values of `Authorization`, `x-api-key` and
  `cookie` are `<redacted>` in what drome recorded and rebuilds (FS-535).
"""
import base64
import json
import os
import re
import secrets
from pathlib import Path

from doubles import anthropic, control, fake_claude
from support import server_calls

API = "fake-anthropic"            # the fake Anthropic API's name among the scenario's doubles
VERSION = fake_claude.VERSION     # what the fake claude reports, and cc declares
ASKED = "haiku"                   # cc's `model`
WINDOW = 200000
STATE = "claude-code"             # the folder of drome's state directory holding the login
OPENING = ("Earlier turns of this conversation. Every tool call in it has been made and its result "
           "is shown; never make one again.")
CLOSING = "The last turn is a tool result: answer from it."
REDACTED = "<redacted>"
CREDENTIAL_HEADERS = {"authorization", "x-api-key", "cookie"}
FIXED_ENV = {"CLAUDE_CODE_MAX_RETRIES": "0", "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
             "ENABLE_TOOL_SEARCH": "false"}
ENV = {"PATH", "HOME", "TMPDIR", "CLAUDE_CONFIG_DIR", "ANTHROPIC_BASE_URL", "HTTPS_PROXY", "HTTP_PROXY",
       *FIXED_ENV}
MAX_OUTPUT = "CLAUDE_CODE_MAX_OUTPUT_TOKENS"
BASE_URL = re.compile(r"http://127\.0\.0\.1:(\d+)/claude-code/([A-Za-z0-9-]+)/")
HTTPS_ENDPOINT = "https://models.example.test/v1"
TOOL_PREFIX = "mcp__drome__"


def state(w):
    s = w.claude
    if not s:
        s.update(models={}, folder=None, bin=None, token=None, seamed=None, script={})
    return s


# --- the scenario's drome, its PATH, its login and its upstream


def prepare(w):
    """Before drome starts: the fake claude installed, first on drome's PATH, and a login."""
    s = state(w)
    s["folder"] = w.tmp / "fake-claude"
    s["bin"] = fake_claude.install(s["folder"])
    w.drome.env["PATH"] = f"{s['bin']}{os.pathsep}{os.environ.get('PATH', '')}"
    login(w, f"sk-ant-oat01-fake-{secrets.token_hex(16)}")


def require(w):
    if not state(w).get("folder"):
        raise AssertionError("the fake claude was not installed: the scenario is not of @area-1.11")


def folder(w):
    require(w)
    return state(w)["folder"]


def login_dir(w):
    return Path(w.drome.state) / STATE


def login(w, token):
    """`<state>/claude-code/.credentials.json`, as a logged-in Claude Code writes it."""
    d = login_dir(w)
    d.mkdir(parents=True, exist_ok=True)
    (d / ".credentials.json").write_text(json.dumps({"claudeAiOauth": {
        "accessToken": token, "refreshToken": f"sk-ant-ort01-fake-{secrets.token_hex(8)}",
        "expiresAt": 4102444800000, "scopes": ["user:inference", "user:profile"],
        "subscriptionType": "max"}}), encoding="utf-8")
    state(w)["token"] = token


def api(w):
    """The fake Anthropic API, started once."""
    if API not in w.doubles:
        w.doubles[API] = control.anthropic()
    return w.doubles[API]


def ensure(w):
    """The fake Anthropic API running, and named by the seam to the drome running now: a seam's
    effect lasts for that drome alone, so a restart is followed by the seam again."""
    require(w)
    a = api(w)
    pid = w.drome.proc.pid if w.drome.proc else None
    if state(w)["seamed"] != pid:
        w.api.seam("claude_code_upstream", a.base_url)
        state(w)["seamed"] = pid
    return a


def script(w, **changes):
    """The fake claude's script, changed by `changes`, kept for the rest of the scenario."""
    s = state(w)
    s["script"].update(changes)
    fake_claude.write_script(folder(w), s["script"])


# --- the Models


def on_wire(w, name):
    return name in state(w)["models"]


def spec_of(w, name):
    m = state(w)["models"][name]
    spec = {"endpoint": "claude-code:", "model": ASKED, "claudeCode": {"version": m["version"]},
            "contextWindow": WINDOW,
            "price": dict(m.get("price") or {"inputPerMTok": 0, "outputPerMTok": 0})}
    if m.get("timeout") is not None:
        spec["timeoutSeconds"] = m["timeout"]
    return spec


def manifest(w, name):
    w.model_versions[name] = w.model_versions.get(name, 0) + 1
    return w.placed({"apiVersion": "drome/v0", "kind": "Model",
                     "metadata": {"name": name, "version": w.model_versions[name]},
                     "spec": spec_of(w, name)})


def register(w, name, version=VERSION, price=None, timeout=None):
    """`name`, a Model on Claude Code's wire, registered: drome must register it."""
    w.api  # noqa: B018
    ensure(w)
    state(w)["models"][name] = {"version": version, "price": price, "timeout": timeout}
    if name not in w.models:
        w.models.append(name)
    got = w.submit([manifest(w, name)])[0]
    if got.get("outcome") != "registered":
        built = "" if "1.11" in w.areas_built() else "not implemented: drome's build does not list area 1.11; "
        raise AssertionError(f"{built}drome answered the Model {name} on Claude Code's wire "
                             f"{got.get('outcome')!r}, not registered: {got.get('reasons')}")
    return got


def registration(name, endpoint, version, credential=False):
    """BS-493's Model, as declared: SCHEMA.yaml refuses each the scenario expects refused."""
    spec = {"endpoint": endpoint, "model": ASKED, "contextWindow": WINDOW,
            "price": {"inputPerMTok": 0, "outputPerMTok": 0}}
    if version:
        spec["claudeCode"] = {"version": version}
    if credential:
        spec["credential"] = "cc-login"
    return {"apiVersion": "drome/v0", "kind": "Model", "metadata": {"name": name, "version": 1},
            "spec": spec}


# --- the fake Anthropic API's answers


def text(t):
    return {"type": "text", "text": t}


def tool_use(name, arguments):
    return {"type": "tool_use", "id": f"toolu_{secrets.token_hex(10)}", "name": name, "input": arguments}


def answers(w, items):
    ensure(w).control("answers", {"answers": items})


def every(w, status, message=None):
    ensure(w).control("every", {"status": status, "message": message})


def received(w):
    return api(w).received()


def messages_received(w):
    return [e for e in received(w) if e.get("messages")]


# --- the runs


def runs(w):
    return fake_claude.runs(folder(w))


def print_runs(w):
    return [r for r in runs(w) if r.get("kind") == "print"]


def version_runs(w):
    return [r for r in runs(w) if r.get("kind") == "version"]


def call_of(run):
    """The call a run belongs to, by its ANTHROPIC_BASE_URL; None if it names none."""
    m = BASE_URL.fullmatch((run.get("env") or {}).get("ANTHROPIC_BASE_URL") or "")
    return m.group(2) if m else None


def step_calls(w, node, log=None):
    """The step calls of `node` to its model, in order, as their intents' call ids."""
    log = log or w.log()
    out = []
    for r in log.intents(node=node, target_kind="model"):
        if r["body"].get("purpose", "step") == "step":
            out.append(r["body"]["call"])
    return out


def runs_by_call(w, node, log=None):
    """[(call, its -p runs)] for each step call of `node`, and the -p runs that name no such call."""
    calls = step_calls(w, node, log)
    got = {c: [] for c in calls}
    stray = []
    for r in print_runs(w):
        c = call_of(r)
        (got[c] if c in got else stray).append(r)
    return [(c, got[c]) for c in calls], stray


def need_runs(w):
    got = print_runs(w)
    if not got:
        raise AssertionError("drome ran no fake claude -p: the fake claude on its PATH was never run "
                             f"for a request ({len(version_runs(w))} --version runs)")
    return got


def run_dir(w, call):
    return login_dir(w) / "run" / call


def drome_request(w, call):
    """drome's request to the adapter for `call`, as JSON."""
    data = w.api.rebuild(w.job_id, call)
    try:
        return json.loads(data)
    except ValueError:
        raise AssertionError(f"rebuild({call}) gave {data[:200]!r}, not drome's request as JSON") from None


def system_message(req):
    for m in req.get("messages") or []:
        if m.get("role") == "system":
            return content_text(m.get("content"))
    return None


def content_text(content):
    if isinstance(content, list):
        return "".join(p.get("text", "") for p in content if isinstance(p, dict))
    return content if isinstance(content, str) else ""


def system_prompt(run):
    data = run.get("systemPrompt")
    return base64.b64decode(data) if data is not None else None


# --- FS-532: the arguments, the environment and the folders


FLAGS = {"-p": None, "--model": ASKED, "--tools": "", "--system-prompt-file": None,
         "--setting-sources": "local", "--strict-mcp-config": None, "--disable-slash-commands": None,
         "--no-session-persistence": None, "--output-format": "stream-json", "--verbose": None,
         "--include-partial-messages": None}
VALUED = {"--model", "--tools", "--system-prompt-file", "--setting-sources", "--output-format",
          "--mcp-config"}


def parse_args(args):
    """The run's arguments as {flag: value or None}, and what is no flag or is given twice."""
    out, odd, i = {}, [], 0
    while i < len(args):
        a = args[i]
        if a in VALUED:
            if i + 1 >= len(args):
                odd.append(f"{a} with no value")
                break
            v = args[i + 1]
            i += 2
        else:
            v = None
            i += 1
        if a in out:
            odd.append(f"{a} given twice")
        out[a] = v
    return out, odd


def mcp_config(run, value):
    text = run.get("mcpConfig")
    if text is None:
        try:
            text = value if value.lstrip().startswith("{") else Path(value).read_text(encoding="utf-8")
        except OSError as e:
            return None, f"its --mcp-config {value!r} could not be read: {e}"
    try:
        return json.loads(text), None
    except ValueError:
        return None, f"its --mcp-config is not JSON: {text[:200]!r}"


def same_path(a, b):
    try:
        return os.path.realpath(str(a)) == os.path.realpath(str(b))
    except (OSError, ValueError):
        return False


def arg_problems(w, call, run, req):
    """What is wrong with the arguments of `run`, the -p run of `call`, by FS-532 and FS-537."""
    got, odd = parse_args(run.get("args") or [])
    problems = list(odd)
    want = dict(FLAGS)
    want["--system-prompt-file"] = str(run_dir(w, call) / "system.txt")
    tools = (req or {}).get("tools") or []
    if tools:
        want["--mcp-config"] = None
    for flag, value in want.items():
        if flag not in got:
            problems.append(f"no {flag}")
        elif flag == "--system-prompt-file":
            if not same_path(got[flag], value):
                problems.append(f"--system-prompt-file {got[flag]!r}, not {value}")
        elif flag == "--mcp-config":
            config, err = mcp_config(run, got[flag])
            if err:
                problems.append(err)
            else:
                problems += stub_config_problems(w, call, config)
        elif got[flag] != value:
            problems.append(f"{flag} {got[flag]!r}, not {value!r}")
    extra = sorted(set(got) - set(want))
    if extra:
        problems.append(f"arguments beyond FS-532's: {extra}" +
                        ("" if tools or "--mcp-config" not in extra else
                         " (--mcp-config, for a request carrying no tools)"))
    return problems


def stub_config_problems(w, call, config):
    servers = (config or {}).get("mcpServers") or {}
    if list(servers) != ["drome"]:
        return [f"its --mcp-config names the servers {list(servers)}, not drome alone"]
    s = servers["drome"]
    out = []
    if s.get("type") != "stdio":
        out.append(f"its stub's type is {s.get('type')!r}, not stdio")
    if not same_path(s.get("command"), w.drome.bin):
        out.append(f"its stub's command is {s.get('command')!r}, not drome's binary {w.drome.bin}")
    want = ["claude-code-stub", str(run_dir(w, call) / "tools.json")]
    args = s.get("args") or []
    if len(args) != 2 or args[0] != want[0] or not same_path(args[1], want[1]):
        out.append(f"its stub's args are {args!r}, not {want!r}")
    return out


def env_problems(w, call, run, max_output=None):
    """What is wrong with the environment of `run`, of `call`, by FS-532 to FS-536."""
    env = run.get("env") or {}
    want = set(ENV) | ({MAX_OUTPUT} if max_output is not None else set())
    problems = []
    extra, missing = sorted(set(env) - want), sorted(want - set(env))
    if extra:
        problems.append(f"variables beyond FS-532's: {extra}")
    if missing:
        problems.append(f"no {missing}")
    if env.get("PATH") != w.drome.env.get("PATH"):
        problems.append(f"PATH {env.get('PATH')!r}, not drome's {w.drome.env.get('PATH')!r}")
    home = run_dir(w, call) / "home"
    if "HOME" in env and not same_path(env["HOME"], home):
        problems.append(f"HOME {env['HOME']!r}, not {home}")
    if "TMPDIR" in env and not same_path(env["TMPDIR"], home / "tmp"):
        problems.append(f"TMPDIR {env['TMPDIR']!r}, not {home / 'tmp'}")
    if "CLAUDE_CONFIG_DIR" in env and not same_path(env["CLAUDE_CONFIG_DIR"], login_dir(w)):
        problems.append(f"CLAUDE_CONFIG_DIR {env['CLAUDE_CONFIG_DIR']!r}, not {login_dir(w)}")
    m = BASE_URL.fullmatch(env.get("ANTHROPIC_BASE_URL") or "")
    if not m or m.group(2) != call:
        problems.append(f"ANTHROPIC_BASE_URL {env.get('ANTHROPIC_BASE_URL')!r}, not "
                        f"http://127.0.0.1:<port>/claude-code/{call}/")
    port = m.group(1) if m else "<port>"
    proxy = f"http://{call}@127.0.0.1:{port}"
    for k in ("HTTPS_PROXY", "HTTP_PROXY"):
        if env.get(k) not in (proxy, proxy + "/"):
            problems.append(f"{k} {env.get(k)!r}, not {proxy}")
    for k, v in FIXED_ENV.items():
        if k in env and env[k] != v:
            problems.append(f"{k} {env[k]!r}, not {v!r}")
    if max_output is not None and env.get(MAX_OUTPUT) != str(max_output):
        problems.append(f"{MAX_OUTPUT} {env.get(MAX_OUTPUT)!r}, not {str(max_output)!r}")
    return problems


def version_env_problems(w, run):
    """A --version run's environment: the variables FS-532 lists and no other, drome's PATH."""
    env = run.get("env") or {}
    extra = sorted(set(env) - set(ENV) - {MAX_OUTPUT})
    out = [f"variables beyond FS-532's: {extra}"] if extra else []
    if env.get("PATH") != w.drome.env.get("PATH"):
        out.append(f"PATH {env.get('PATH')!r}, not drome's")
    return out


def folder_problems(w, call, run):
    """The run's working and home folders, by FS-532: created for it, holding no file when it
    started, and gone now."""
    out = []
    want = {"work": run_dir(w, call) / "work", "home": run_dir(w, call) / "home"}
    seen = {"work": run.get("cwd"), "home": (run.get("env") or {}).get("HOME")}
    for k in ("work", "home"):
        if not seen[k] or not same_path(seen[k], want[k]):
            out.append(f"its {k} folder was {seen[k]!r}, not {want[k]}")
        listed = run.get(k)
        if listed is None:
            out.append(f"its {k} folder was not there when it started")
        else:
            files = [f for f in listed if not f.endswith("/")]
            if files:
                out.append(f"its {k} folder held {files[:10]} when it started")
        if seen[k] and Path(seen[k]).exists():
            out.append(f"its {k} folder {seen[k]} is still there")
    return out


# --- FS-533: the transcript


def holds_json(segment, arguments):
    """Whether a tag holds a call's arguments: their text, or JSON equal to them."""
    if not isinstance(arguments, str):
        arguments = json.dumps(arguments)
    if arguments in segment:
        return True
    try:
        want = json.loads(arguments)
    except ValueError:
        return False
    try:
        return json.loads(segment.split(">", 1)[-1].strip()) == want
    except ValueError:
        return False


def transcript_problems(prompt, task, call, result):
    """What keeps `prompt` from holding, in order, the opening line, `task` in a <user> tag, `call`
    (an OpenAI tool call of drome's request) in a <tool_call> tag naming its id and tool and holding
    its arguments, `result` (its `tool` message) in a <tool_result> tag naming the same, and the
    closing line, last."""
    tool = (call.get("function") or {}).get("name") or ""
    problems = []

    def find(what, needle, start):
        i = prompt.find(needle, start)
        if i < 0:
            problems.append(f"no {what} after character {start}")
        return i

    def tag(name, start):
        i = find(f"<{name}> tag", f"<{name}", start)
        if i < 0:
            return None, start
        end = prompt.find(f"</{name}>", i)
        if end < 0:
            problems.append(f"the <{name}> tag is not closed")
            end = len(prompt)
        return prompt[i:end], end

    i = find("opening line", OPENING, 0)
    at = i + len(OPENING) if i >= 0 else 0
    seg, at = tag("user", at)
    if seg is not None and task not in seg:
        problems.append(f"the <user> tag does not hold the task {task!r}")
    seg, at = tag("tool_call", at)
    if seg is not None:
        for what, needle in (("the call's id", call.get("id") or ""), ("the call's tool", tool)):
            if not needle or needle not in seg:
                problems.append(f"the <tool_call> tag does not name {what}, {needle!r}")
        args = (call.get("function") or {}).get("arguments")
        if not holds_json(seg, args):
            problems.append(f"the <tool_call> tag does not hold the arguments {args!r}")
    seg, at = tag("tool_result", at)
    if seg is not None:
        for what, needle in (("the call's id", result.get("tool_call_id") or ""), ("the call's tool", tool)):
            if not needle or needle not in seg:
                problems.append(f"the <tool_result> tag does not name {what}, {needle!r}")
        content = content_text(result.get("content"))
        if content not in seg:
            problems.append(f"the <tool_result> tag does not hold the result {content[:200]!r}")
    if not prompt.rstrip().endswith(CLOSING) or prompt.rfind(CLOSING) < at:
        problems.append(f"the prompt does not end with the closing line {CLOSING!r}")
    return problems


# --- what a run sent and what drome recorded


def split_http(data):
    """(request line, [[name, value]], body) of an HTTP message's bytes; its body de-chunked
    when its headers say chunked."""
    for sep in (b"\r\n\r\n", b"\n\n"):
        if sep in data:
            head, body = data.split(sep, 1)
            break
    else:
        head, body = data, b""
    lines = head.decode("latin-1").replace("\r\n", "\n").split("\n")
    headers = []
    for line in lines[1:]:
        if not line:
            continue
        k, _, v = line.partition(":")
        headers.append([k, v.strip()])
    if any(k.lower() == "transfer-encoding" and "chunked" in v.lower() for k, v in headers):
        body = dechunk(body)
    return lines[0], headers, body


def dechunk(body):
    out, rest = b"", body
    while rest:
        line, _, rest = rest.partition(b"\r\n")
        size = int(line.split(b";", 1)[0].strip() or b"0", 16)
        if size == 0:
            break
        out, rest = out + rest[:size], rest[size + 2:]
    return out


def redacted(headers):
    return [[k, REDACTED if k.lower() in CREDENTIAL_HEADERS else v] for k, v in headers]


def request_problems(entry, data, what):
    """What differs between the request the fake received, `entry`, and `data`, what drome
    recorded or rebuilt for it, its credentials redacted."""
    line, headers, body = split_http(data)
    out = []
    if line != entry.get("requestLine"):
        out.append(f"{what}: the request line {line!r}, not {entry.get('requestLine')!r}")
    want = redacted(entry.get("headers") or [])
    norm = lambda hs: [[k.lower(), v] for k, v in hs]  # noqa: E731
    if norm(headers) != norm(want):
        out.append(f"{what}: the headers {headers}, not {want}")
    if body != anthropic.body_bytes(entry):
        out.append(f"{what}: a body of {len(body)} bytes that differs from the {len(anthropic.body_bytes(entry))} "
                   "the fake Anthropic API received")
    return out


def upstreams(log, calls):
    """The upstream records of `calls`, in log order."""
    return [r["body"] for r in log.kind("upstream") if r["body"].get("call") in calls]


def connections(log, calls=None):
    return [r["body"] for r in log.kind("connection") if calls is None or r["body"].get("call") in calls]


# --- OpenAI's server-sent events, as drome records a step's response


def openai_chunks(data):
    out = []
    for line in data.decode("utf-8", "replace").replace("\r\n", "\n").split("\n"):
        if line.startswith("data:"):
            payload = line[5:].strip()
            if payload == "[DONE]":
                out.append("[DONE]")
                continue
            try:
                out.append(json.loads(payload))
            except ValueError:
                pass
    return out


def response_calls(data):
    """The tool calls a response's chunks carry, [(name, arguments as text)], and its finish
    reasons."""
    calls, finishes = {}, []
    for c in openai_chunks(data):
        if c == "[DONE]":
            continue
        for ch in c.get("choices") or []:
            if ch.get("finish_reason"):
                finishes.append(ch["finish_reason"])
            for tc in (ch.get("delta") or {}).get("tool_calls") or []:
                e = calls.setdefault(tc.get("index", len(calls)), {"name": "", "arguments": ""})
                fn = tc.get("function") or {}
                e["name"] += fn.get("name") or ""
                e["arguments"] += fn.get("arguments") or ""
    return [(calls[i]["name"], calls[i]["arguments"]) for i in sorted(calls)], finishes


# --- reading the log


def store_holding(w, needle):
    """The files of drome's store holding `needle` (ARCHITECTURE.md, "Resolving a reference, and
    the store")."""
    store = Path(w.drome.state) / "store"
    out = []
    if store.is_dir():
        for f in store.rglob("*"):
            try:
                if f.is_file() and needle in f.read_bytes():
                    out.append(f.relative_to(store).as_posix())
            except OSError:
                pass
    return out


def log_holding(log, needle):
    """The records whose JSON holds `needle`, as (seq, kind)."""
    text = needle.decode() if isinstance(needle, bytes) else needle
    return [(r.get("seq"), r.get("kind")) for r in log.records
            if text in json.dumps(r, ensure_ascii=False)]


def bare(name):
    return name[len(TOOL_PREFIX):] if name.startswith(TOOL_PREFIX) else name


def wire_name(w, tool):
    """The name Claude Code calls `tool` by (ARCHITECTURE.md, "A Tool is a server (area 11.1)"):
    the prefix, then `<tool>_<call>` for a server Tool, which the earlier areas' Tools are, each
    listing one call of its own name; a sandbox Tool, one of drome's own, keeps its name."""
    if w.classes.get(tool) == "sandbox":
        return TOOL_PREFIX + tool
    return TOOL_PREFIX + server_calls.offered(tool)

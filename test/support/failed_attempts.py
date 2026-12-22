# SPDX-License-Identifier: Apache-2.0
"""Area 1.16's support: what a failed attempt leaves (BEHAVIOUR-SPECS.md, 1.16; ARCHITECTURE.md,
"drome's API, from area 1.16").

- **A step that needs this area fails as not implemented** until drome's build lists 1.16: each
  Given, before anything is set up.
- **"A program node" `p1`** is j1's first node, running the test image's shell command. Its failure
  goes to a person (FS-102), since it declares no pool; the test does not answer it.
- **An input private to `p-4711`** is an item imported into `ds-private`, a Dataset declared
  private to it, which `p1` declares as its input. The job's policy names the tests' own user, the
  owner, as `p-4711`'s one reader, so that `member-1` — person-1 of the test machine, made a member
  of the owner's project, `default`, with drome started again before the job is admitted — is one
  the readers leave out.
- **"3 MiB to standard output"** is 3145728 bytes of "a" after the marker, built by doubling in
  the shell, as programs.emit_large builds its filler; the hand-over's own output goes to
  /dev/null, so that what the program wrote to standard output is exactly the marker and those
  bytes. drome keeps the first 1048576 and its line `drome: <n> bytes left out` after them.
- **"Through each surface"** is `GET /v0/artifacts/<digest>` through the client, `drome artifact
  <digest>` and the MCP tool `artifact`, each as the owner or as `member-1` on drome's own socket.
  The CLI and the MCP server answer the bytes as text, the CLI without its trailing line ending;
  what each answered is compared without trailing line endings.
- **`chk-unit`** is a Check run in a unit of its own (FS-366), which writes the marker to standard
  error and exits 0; `p1`'s output contract holds it alone.
- **BS-675's `n1`** is an agent node on `tm` whose contract is `drome/json` and who declares no pool,
  and `n2` an agent node on `tm` reading its output. The run ends once `n1` has an open question,
  since `n2` then never starts.
"""
from support import answerers
from support import outputs as op
from support import outside as oa
from support import programs


AREA = "1.16"
PRIVATE, PRINCIPAL = "ds-private", "p-4711"
MIB = 1048576
CUT = MIB                 # what drome keeps of a stream
LARGE = 3 * MIB           # what "3 MiB" is
SURFACES = ("the API", "the CLI", "the MCP server")
MEMBER = oa.MEMBER
QUOTE_LINES, QUOTE_BYTES = 20, 4096
QUOTED = "drome: standard error ends:"


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(f"not implemented: drome's build does not list area {AREA}, in which a "
                             "program's and a Check's streams are kept for every attempt, a failure's "
                             "reason quotes standard error, and a failed output is kept as evidence")


def state(w):
    return w.proj.setdefault("failed attempts", {})


def main_node(w, name):
    w.job_name = w.job_name or "j1"
    if w.node_name is not None and w.node_name != name:
        raise AssertionError(f"the scenario's first node is {w.node_name}, not {name}")
    w.node_name = name
    state(w)["node"] = name
    return w.node


# --- the scenario's setting


def private_input(w, node, principal):
    """`node` reads one item of ds-private, declared private to `principal`; the owner is its one
    reader, and member-1 a member of the owner's project."""
    if principal != PRINCIPAL:
        raise AssertionError(f"the scenario's principal is {PRINCIPAL}, not {principal}")
    w.member(answerers.PERSON_1, ["Job"], ["*"])
    w.api  # noqa: B018 - drome must be there before the Dataset is registered
    w.datasets[PRIVATE] = {"confidentiality": {"level": "private", "principal": principal},
                           "use": [], "integrity": "trusted"}
    w.apply([w.dataset_manifest(PRIVATE)])
    got = w.api.import_artifact(PRIVATE, f'"an item of {PRIVATE} {programs.nonce()}"'.encode())
    digest = (got or {}).get("digest") if isinstance(got, dict) else None
    if not isinstance(digest, str):
        raise AssertionError(f"the scenario cannot be set up: import_artifact({PRIVATE}) answered {got!r}")
    w.dataset_inputs.setdefault(node, []).append(PRIVATE)
    w.policy_of(w.job_name)["readers"] = [{"principal": principal, "people": [w.me()]}]


def large(marker, size):
    """Writes `marker` and then `size` bytes of "a" to standard output, with no line ending."""
    doublings = max(0, (size - 1).bit_length())
    return ("s=a; i=0; while [ $i -lt %d ]; do s=\"$s$s\"; i=$((i+1)); done; "
            "printf %%s %s; printf %%s \"$s\" | head -c %d") % (doublings, programs.q(marker), size)


def hand_over_quietly(node):
    """Hands over bytes of the attempt's own, writing nothing to standard output, and exits 0."""
    return (f"x=$(od -An -N8 -tx1 /dev/urandom | tr -d ' \\n'); "
            f'{programs.UNIT} POST /v1/output "\\"{node} $x\\"" >/dev/null 2>&1; exit 0')


def streams_program(w, node, out, err, hands_over):
    require(w)
    main_node(w, node)
    private_input(w, node, PRINCIPAL)
    ends = hand_over_quietly(node) if hands_over else "exit 1"
    script = f"{large(out, LARGE)}; printf %s {programs.q(err)} >&2; {ends}"
    w.program(node, script)
    state(w).update(out=out, err=err, hands_over=hands_over)


def unit_check(w, node, check, marker):
    """`check`, run in a unit, writing `marker` to standard error and passing; `node`'s contract
    holds it alone."""
    w.checks[check] = f"printf %s {programs.q(marker)} >&2; exit 0"
    w.apply([w.check_manifest(check)])
    w.node_spec(node)["output"] = {"strength": "executable", "checks": [check]}
    state(w).update(check=check, check_marker=marker)


def stderr_program(w, node, script):
    require(w)
    main_node(w, node)
    w.program(node, script)


def lines_script(first, last):
    return "; ".join(f"echo {programs.q(f'line {i}')} >&2" for i in range(first, last + 1)) + "; exit 1"


def long_line_script(n, char="x"):
    doublings = max(0, (n - 1).bit_length())
    return ("s=%s; i=0; while [ $i -lt %d ]; do s=\"$s$s\"; i=$((i+1)); done; "
            "printf %%s \"$s\" | head -c %d >&2; echo >&2; exit 1") % (programs.q(char), doublings, n)


def rejected_setting(w, node, reader):
    """BS-675: `node` an agent on tm whose contract is drome/json, with no pool, and `reader` an
    agent on tm reading its output."""
    require(w)
    main_node(w, node)
    w.node.update({"kind": "derivation", "model": "tm", "tools": [], "output": {"strength": "executable",
                                                         "checks": ["drome/json"]}})
    op.agent(w, reader)
    w.inputs[reader] = [node]
    state(w)["reader"] = reader

    def until():
        return [q for q in w.questions(node) if q.get("open")] or None
    w.proj["run until"] = until


# --- what drome recorded


def log(w):
    return w.log()


def attempt_of(w, node):
    started = log(w).attempts_of(node)
    if not started:
        raise AssertionError(f"the job log records no attempt of {node}")
    return started[-1].get("attempt")


def ended_record(w, node):
    a = attempt_of(w, node)
    ended = log(w).kind("attempt-ended", attempt=a)
    if not ended:
        raise AssertionError(f"the job log holds no attempt-ended record of {a}, the attempt of {node}")
    return a, ended[-1]["body"]


def stream_records(w, **fields):
    """The `stream` records whose body holds each of `fields`."""
    return [r["body"] for r in log(w).kind("stream")
            if all(r["body"].get(k) == v for k, v in fields.items())]


def streams_of_attempt(w, node):
    """{"stdout": digest, "stderr": digest} of the attempt of `node`, from its stream records."""
    a = attempt_of(w, node)
    got = {s.get("name"): s.get("digest") for s in stream_records(w, attempt=a)}
    missing = [n for n in ("stdout", "stderr") if not got.get(n)]
    if missing:
        raise AssertionError(f"the job log holds no stream record of {a}'s {', '.join(missing)}: "
                             f"{stream_records(w, attempt=a)}")
    return got


def failure_reason(w, node):
    """The failure's reason: the attempt-ended record's written text's (support/records.py, written)."""
    from support.records import written
    a, body = ended_record(w, node)
    if body.get("outcome") != "failed":
        raise AssertionError(f"the attempt {a} of {node} ended {body.get('outcome')!r}, not failed")
    reason = written(w.api, {"kind": "attempt-ended", "body": body}).get("reason")
    if not isinstance(reason, str):
        raise AssertionError(f"the attempt {a} of {node} failed with the reason {reason!r}, not a text")
    return reason


def question_reason(w, node):
    """The reason of `node`'s last question, as its record's written text gives it."""
    from support.records import written
    found = [r for r in log(w).kind("question") if r["body"].get("node") == node]
    if not found:
        raise AssertionError(f"the job log holds no question record of {node}")
    text = written(w.api, found[-1])
    # A question's written text says why it is asked (support/records.py, WRITTEN): for a failure's
    # question, its reason.
    return text.get("why") or text.get("reason"), found[-1]["body"]


def quoted(reason):
    """What the reason quotes after drome's line, or None when it quotes nothing."""
    if QUOTED not in reason:
        return None
    return reason.split(QUOTED, 1)[1].strip("\n")


# --- reading a digest through each surface


def read(w, surface, who, digest):
    """{"refused": bool, "bytes": what was answered, "said": a description}."""
    if surface == "the API":
        if who == oa.OWNER:
            drome = w.api.drome
            try:
                data = w.api.raw.artifact(digest)
                return {"refused": False, "bytes": as_bytes(data), "said": f"{len(as_bytes(data))} bytes"}
            except drome.Refused as e:
                return {"refused": True, "bytes": b"", "said": f"refused {e.error} {e.reasons}"}
        got = answerers.call(w.drome.socket, answerers.PERSON_1, "artifact", digest)
        if "refused" in got:
            return {"refused": True, "bytes": b"", "said": f"refused {got['refused']}"}
        data = as_bytes(got.get("ok"))
        return {"refused": False, "bytes": data, "said": f"{len(data)} bytes"}
    if surface == "the CLI":
        got = oa.cli(w, who, "artifact", digest)
        data = got["stdout"].encode("utf-8")
        return {"refused": got["status"] != 0, "bytes": data,
                "said": f"exited {got['status']}, {len(data)} bytes, {got['stderr'].strip()[-200:]!r}"}
    if surface == "the MCP server":
        got = oa.mcp_call(w, who, "artifact", {"digest": digest})
        data = (got.get("text") or "").encode("utf-8")
        return {"refused": bool(got.get("isError")), "bytes": data,
                "said": f"isError {got.get('isError')}, {len(data)} bytes"}
    raise AssertionError(f"the scenario has no surface {surface}")


def as_bytes(data):
    if isinstance(data, (bytes, bytearray)):
        return bytes(data)
    if isinstance(data, str):
        return data.encode("utf-8")
    import json
    return json.dumps(data).encode("utf-8")


def same(a, b):
    return a.rstrip(b"\r\n") == b.rstrip(b"\r\n")


def labels(w, digest):
    got = w.api.labels(digest)
    if not isinstance(got, dict):
        raise AssertionError(f"labels({digest}) answered {got!r}, not the three dimensions")
    return got


def private_to(labels_, principal):
    conf = labels_.get("confidentiality") or {}
    p = conf.get("principal")
    ps = sorted(p) if isinstance(p, list) else ([p] if p else [])
    return conf.get("level") == "private" and ps == [principal]



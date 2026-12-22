# SPDX-License-Identifier: Apache-2.0
"""Claude Code, headless, against drome's two tools as servers of their own (code/PLAN.md, "At a
close that touched the agora or academia"; FUNCTIONAL-SPECS.md, area 10.12; OQ-77, choice 4a).

The script starts `agora serve` and `academia serve --http --files`, connects Claude Code to
both with `claude -p`, and has it use each mechanism of area 10.12 from the tools' own
descriptions: at the agora a conversation made, joined, posted to and read; at academia `corpus`
from two files of the folder, then a small `pretrain` answered with its run key and read with
`view` to its end. It writes a note of the client's version, the tools each server listed and
what every call was sent and answered, and exits 0 only when every check passed.

It is no gate of CI: the client is not drome's. Standard library only, Python 3.10 or later.
Claude Code must be installed and logged in as the user who runs this.

    python3 check_claude_code.py --agora <agora binary> --seeds <folder of two Job manifests> \
        --academia "<command>" --note <file.md>

`--academia` is the whole command that starts academia's server, with `{port}`, `{state}` and
`{files}` where the port and the two folders go. Where academia runs from its image:

    sudo -n ctr -n drome run --rm --net-host \
      --mount type=bind,src={dir},dst={dir},options=rbind:rw academia:0.9.0 check-cc-{port} \
      academia serve --http 127.0.0.1:{port} --state {state} --files {files} --device cpu

(`{dir}` is the folder that holds both.) With `--sudo-clean` the folder is removed with
`sudo -n rm -rf` at the end, for what a container wrote there as root.
"""
import argparse
import datetime
import json
import os
import re
import secrets
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TOOL_WAIT = 900     # seconds one `claude -p` may take
CUT = 700           # characters of an argument or an answer the note keeps


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_port(port, proc, seconds, what):
    end = time.time() + seconds
    while time.time() < end:
        if proc.poll() is not None:
            raise SystemExit(f"{what} ended with status {proc.returncode} before it listened")
        try:
            socket.create_connection(("127.0.0.1", port), timeout=1).close()
            return
        except OSError:
            time.sleep(0.5)
    raise SystemExit(f"{what} did not listen on port {port} within {seconds} s")


def start_agora(binary, state, log):
    """The agora started on a port it picks, with one admin participant: (process, port, token)."""
    made = subprocess.run([binary, "participant", "add", "claude-code", "--state", str(state), "--admin"],
                          capture_output=True, text=True, timeout=30)
    if made.returncode != 0:
        raise SystemExit(f"agora participant add: {made.stderr.strip()}")
    token = made.stdout.strip()
    proc = subprocess.Popen([binary, "serve", "--http", "127.0.0.1:0", "--state", str(state)],
                            stdout=subprocess.PIPE, stderr=log, text=True)
    line = proc.stdout.readline().strip()
    m = re.fullmatch(r"listening \S*:(\d+)", line)
    if not m:
        proc.kill()
        raise SystemExit(f"agora serve wrote {line!r}, not its `listening <address>`")
    return proc, int(m.group(1)), token


def run_claude(claude, model, config, servers, prompt, cwd):
    """One `claude -p` with only the MCP servers of `config`: what its stream gave, parsed."""
    cmd = [claude, "-p", "--model", model,
           "--mcp-config", str(config), "--strict-mcp-config",
           "--allowedTools", *[f"mcp__{s}" for s in servers],
           "--tools", "",                      # none of Claude Code's own tools: only the servers'
           "--setting-sources", "local",       # no user or project settings, no CLAUDE.md
           "--disable-slash-commands", "--no-session-persistence",
           "--output-format", "stream-json", "--verbose"]
    env = dict(os.environ, ENABLE_TOOL_SEARCH="false")   # every tool loaded up front
    try:
        done = subprocess.run(cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                              cwd=cwd, env=env, timeout=TOOL_WAIT)
    except subprocess.TimeoutExpired:
        return {"error": f"claude did not end within {TOOL_WAIT} s", "tools": [], "servers": [], "calls": [],
                "final": ""}
    out = {"tools": [], "servers": [], "calls": [], "final": "", "error": None}
    by_id = {}
    for line in done.stdout.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        kind = ev.get("type")
        if kind == "system" and ev.get("subtype") == "init":
            out["tools"] = [t for t in ev.get("tools", []) if t.startswith("mcp__")]
            out["servers"] = [(s.get("name"), s.get("status")) for s in ev.get("mcp_servers", [])]
        elif kind == "assistant":
            for block in ev.get("message", {}).get("content", []):
                if block.get("type") == "tool_use":
                    call = {"name": block.get("name", ""), "input": block.get("input"), "answer": None,
                            "is_error": None}
                    by_id[block.get("id")] = call
                    out["calls"].append(call)
        elif kind == "user":
            content = ev.get("message", {}).get("content", [])
            for block in content if isinstance(content, list) else []:
                if block.get("type") == "tool_result" and block.get("tool_use_id") in by_id:
                    call = by_id[block["tool_use_id"]]
                    call["answer"] = text_of(block.get("content"))
                    call["is_error"] = bool(block.get("is_error"))
        elif kind == "result":
            out["final"] = ev.get("result") or ""
            if ev.get("is_error"):
                out["error"] = f"claude ended with an error: {out['final'][:300]}"
    if done.returncode != 0 and not out["error"]:
        out["error"] = f"claude exited {done.returncode}: {done.stderr.strip()[-300:]}"
    return out


def text_of(content):
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "\n".join(b.get("text", json.dumps(b)) if isinstance(b, dict) else str(b) for b in content)
    return json.dumps(content)


def calls_of(run, server, tool):
    return [c for c in run["calls"] if c["name"] == f"mcp__{server}__{tool}"]


def answered(call):
    return call["answer"] is not None and not call["is_error"]


def cut(value):
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= CUT else text[:CUT] + f" … ({len(text)} characters)"


def section(title, run, checks):
    lines = [f"## {title}", ""]
    if run["error"]:
        lines += [f"**{run['error']}**", ""]
    lines += ["Servers as Claude Code connected them: "
              + (", ".join(f"`{n}` {s}" for n, s in run["servers"]) or "none") + ".", "",
              "Tools it listed: " + (", ".join(f"`{t}`" for t in run["tools"]) or "none") + ".", "",
              "| Check | Result |", "|---|---|"]
    lines += [f"| {what} | {'passed' if ok else '**failed**'} |" for what, ok in checks]
    lines += ["", "Calls, in order:", ""]
    for i, c in enumerate(run["calls"], 1):
        state = "no answer" if c["answer"] is None else ("error" if c["is_error"] else "answered")
        lines += [f"{i}. `{c['name']}` ({state})", "", "   Sent:", "", "   ```json", f"   {cut(c['input'])}",
                  "   ```", "", "   Answered:", "", "   ```", *[f"   {l}" for l in cut(c['answer'] or '').splitlines()],
                  "   ```", ""]
    lines += ["What Claude Code said at the end:", "", "> " + (run["final"].strip().replace("\n", "\n> ") or "(nothing)"),
              ""]
    return lines


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    p.add_argument("--agora", required=True, help="the agora binary")
    p.add_argument("--academia", required=True, help="the command that starts academia's server, with {port}, "
                                                     "{state}, {files} and {dir}")
    p.add_argument("--seeds", required=True, help="a folder of valid drome Job manifests; the first two are used")
    p.add_argument("--note", required=True, help="where the note is written")
    p.add_argument("--claude", default="claude")
    p.add_argument("--model", default="sonnet")
    p.add_argument("--sudo-clean", action="store_true", help="remove the working folder with sudo -n rm -rf")
    args = p.parse_args()

    seeds = sorted(Path(args.seeds).glob("*.yaml"))[:2]
    if len(seeds) < 2:
        raise SystemExit(f"--seeds {args.seeds}: fewer than two *.yaml manifests")
    version = subprocess.run([args.claude, "--version"], capture_output=True, text=True).stdout.strip()
    agora_version = subprocess.run([args.agora, "--version"], capture_output=True, text=True).stdout.strip()

    work = Path(tempfile.mkdtemp(prefix="check-cc-"))
    files, state, empty = work / "files", work / "state", work / "cwd"
    for d in (files / "seeds", state, work / "agora", empty):
        d.mkdir(parents=True)
    for i, s in enumerate(seeds, 1):
        shutil.copy(s, files / "seeds" / f"seed{i}.yaml")
    nonce = secrets.token_hex(4)
    procs, checks_failed, finished = [], 0, False
    note = [f"# Claude Code against the agora and academia, {datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d %H:%MZ}",
            "", f"- Client: {version or 'unknown'}, model `{args.model}`, `claude -p` with no tools of its own.",
            f"- Agora: {agora_version or 'unknown'}.",
            f"- academia started with: `{args.academia}`", ""]
    log = open(work / "servers.log", "w", encoding="utf-8")
    try:
        agora, agora_port, token = start_agora(args.agora, work / "agora", log)
        procs.append(agora)
        port = free_port()
        command = args.academia.format(port=port, state=state, files=files, dir=work)
        academia = subprocess.Popen(shlex.split(command), stdout=log, stderr=log)
        procs.append(academia)
        wait_port(port, academia, 180, "academia's server")

        config = work / "mcp.json"
        config.write_text(json.dumps({"mcpServers": {
            "agora": {"type": "http", "url": f"http://127.0.0.1:{agora_port}/mcp",
                      "headers": {"Authorization": f"Bearer {token}"}},
            "academia": {"type": "http", "url": f"http://127.0.0.1:{port}/mcp"}}}), encoding="utf-8")
        config.chmod(0o600)

        # The agora: a conversation made, joined, posted to and read.
        said = f"hello from Claude Code {nonce}"
        run = run_claude(args.claude, args.model, config, ["agora", "academia"],
                         f"Use only the tools of the MCP server `agora`. Create a conversation named "
                         f"`check-{nonce}`, join it, post the message \"{said}\" to it, then read the "
                         f"conversation's messages. Say in one line what the read answered.", empty)
        reads = [c for c in run["calls"] if c["name"].startswith("mcp__agora__") and answered(c)
                 and said in (c["answer"] or "") and "post" not in c["name"]]
        checks = [("Claude Code connected to the agora and listed its tools",
                   any(t.startswith("mcp__agora__") for t in run["tools"])),
                  ("A post was answered", any(answered(c) for c in calls_of(run, "agora", "post"))),
                  ("A read answered the message posted", bool(reads))]
        checks_failed += sum(not ok for _, ok in checks) + bool(run["error"])
        note += section("The agora", run, checks)

        # academia: corpus from two files of the folder, then a small pretrain read with view.
        run = run_claude(args.claude, args.model, config, ["agora", "academia"],
                         "Use only the tools of the MCP server `academia`, as their descriptions say. "
                         "First call `corpus` to write text for pretraining, 40 manifests of it, from the two Job manifests "
                         "`seeds/seed1.yaml` and `seeds/seed2.yaml` of the server's folder, each given as a "
                         "path. Then call `pretrain` once on the text that result names, given as its path, "
                         "with the smallest model, a sequence length of 64 and 2 steps, on the cpu. You keep "
                         "no tasks, so the call is answered with a run key: read that run with `view` until "
                         "its state is no longer `working`. Do not call `pretrain` a second time. Say in one "
                         "line the run's last state and the path of the weights it names.", empty)
        corpus = [c for c in calls_of(run, "academia", "corpus") if answered(c)]
        written = sorted((files / "out").glob("*")) if (files / "out").is_dir() else []
        keyed = [c for c in calls_of(run, "academia", "pretrain") if answered(c) and '"run"' in (c["answer"] or "")]
        ended = [c for c in calls_of(run, "academia", "view") if answered(c) and '"completed"' in (c["answer"] or "")]
        checks = [("Claude Code connected to academia and listed `view` and `cancel`",
                   {"mcp__academia__view", "mcp__academia__cancel"} <= set(run["tools"])),
                  ("`corpus` took the two paths and was answered", bool(corpus)),
                  ("Its result was written under the folder's `out/`", bool(written)),
                  ("`pretrain` was answered with a run key", bool(keyed)),
                  ("`pretrain` was called once", len(calls_of(run, "academia", "pretrain")) == 1),
                  ("`view` read the run to `completed`", bool(ended))]
        checks_failed += sum(not ok for _, ok in checks) + bool(run["error"])
        note += section("academia", run, checks)
        note += [f"Files under the folder's `out/` at the end: {len(written)}.", ""]
        finished = True
    finally:
        for proc in procs:
            proc.terminate()
        for proc in procs:
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
        log.close()
        if not finished:
            checks_failed += 1
            note += ["**The check did not run to its end:** see what it wrote on standard error.", ""]
        note += ["## Verdict", "", "Every check passed." if not checks_failed else f"**{checks_failed} failed.**", ""]
        Path(args.note).write_text("\n".join(note), encoding="utf-8")
        if args.sudo_clean:
            subprocess.run(["sudo", "-n", "rm", "-rf", str(work)])
        else:
            shutil.rmtree(work, ignore_errors=True)
        if work.exists():
            print(f"left behind: {work}", file=sys.stderr)
    print(f"note written to {args.note}; {'every check passed' if not checks_failed else f'{checks_failed} failed'}")
    return 1 if checks_failed else 0


if __name__ == "__main__":
    sys.exit(main())

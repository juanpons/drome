# SPDX-License-Identifier: Apache-2.0
"""Copy selected Markdown docs, byte-for-byte, from git repositories at pinned tags into raw/.

The clones live outside the repo, under $DROME_SOURCES/harnesses/<clone> (default
C:\\Share\\drome-sources); a missing clone is made on first run. Selection is by path pattern;
translations are skipped. Each entry writes to raw/<dest>/<path upstream>.

usage: fetch_repo_docs.py [dest ...]     (no argument: every entry)
"""
import os
import re
import subprocess
import sys
from pathlib import Path

SOURCES = Path(os.environ.get("DROME_SOURCES", r"C:\Share\drome-sources")) / "harnesses"
RAW = Path(__file__).resolve().parents[2] / "raw"

# LangChain's narrative docs for both libraries live in one repository with no tags, so it is
# pinned by commit; each library's own repository holds only its READMEs and policy files.
LC_DOCS = ("langchain-docs", "https://github.com/langchain-ai/docs",
           "f186a4e577f8319411b940bbc827e9f20e8d68e2")

REPOS = [
    # (dest under raw/, clone name, upstream, tag or commit, path patterns)
    ("pi", "pi", "https://github.com/earendil-works/pi", "v0.85.1", [
        r"^(README|AGENTS|CONTRIBUTING|SECURITY)\.md$",
        r"^\.pi/(skills|prompts)/[^/]+\.md$",
        r"^packages/[^/]+/README\.md$",
        r"^packages/agent/docs/[^/]+\.md$",
        r"^packages/coding-agent/docs/(?!keybindings|themes|terminal-setup|termux|tmux|windows"
        r"|shell-aliases|tui)[^/]+\.md$",
        r"^packages/coding-agent/examples/extensions/(subagent|plan-mode)/.*\.md$",
    ]),
    ("deepseek-harness", "deepseek-harness", "https://github.com/deepseek-ai/deepseek-harness",
     "dsh-v0.1.6-alpha.1", [
        r"^(README|SAFETY|BENCHMARK|AGENTS)\.md$",
        r"^docs/(?!AGENTS)[^/]+\.md$",
        r"^docs/(postmortem|subsystems)/[^/]+\.md$",
        r"^docs/user/(index\.md|guide/[^/]+\.md)$",
        r"^\.agents/skills/[^/]+/SKILL\.md$",
        r"^packages/(workflow|preset)/.*\.md$",
    ]),
    ("langchain/repo", "langchain-langchain", "https://github.com/langchain-ai/langchain",
     "langchain==1.4.10", [
        r"^(README|AGENTS)\.md$",
        r"^libs/(langchain_v1|core)/README\.md$",
    ]),
    ("langchain/docs", *LC_DOCS, [
        r"^src/oss/langchain/(overview|philosophy|component-architecture|agents|models|messages"
        r"|tools|runtime|context-engineering|short-term-memory|long-term-memory|human-in-the-loop"
        r"|guardrails|structured-output|streaming|observability)\.mdx$",
        r"^src/oss/langchain/multi-agent/(index|subagents|handoffs|router|skills|custom-workflow)\.mdx$",
        r"^src/oss/langchain/middleware/(overview|built-in|custom)\.mdx$",
        r"^src/oss/concepts/[^/]+\.mdx$",
        r"^src/oss/(release-policy|versioning|security-policy)\.mdx$",
    ]),
    ("langgraph/repo", "langchain-langgraph", "https://github.com/langchain-ai/langgraph", "1.2.20", [
        r"^(README|AGENTS)\.md$",
        r"^\.github/THREAT_MODEL\.md$",
        r"^libs/(langgraph|checkpoint|checkpoint-conformance|prebuilt)/README\.md$",
    ]),
    ("langgraph/docs", *LC_DOCS, [
        r"^src/oss/langgraph/(overview|thinking-in-graph-api|graph-api|graph-api-state"
        r"|graph-api-nodes|graph-api-control-flow|graph-api-send-command|functional-api|pregel"
        r"|persistence|checkpointers|stores|fault-tolerance|interrupts|use-time-travel"
        r"|use-subgraphs|workflows-agents|streaming|application-structure|backward-compatibility"
        r"|test|deploy)\.mdx$",
    ]),
]
TRANSLATION = re.compile(r"\.zh\.|/zh/|\.i18n\.")


def git(repo, *args, text=True):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=text, check=True).stdout


wanted = set(sys.argv[1:])
for dest_name, clone, upstream, ref, patterns in REPOS:
    if wanted and dest_name not in wanted and dest_name.split("/")[0] not in wanted:
        continue
    repo = SOURCES / clone
    if not repo.is_dir():
        subprocess.run(["git", "clone", "--quiet", upstream, str(repo)], check=True)
    chosen = [f for f in git(repo, "ls-tree", "-r", "--name-only", ref).splitlines()
              if not TRANSLATION.search(f) and any(re.search(p, f) for p in patterns)]
    size = 0
    for f in chosen:
        data = git(repo, "show", f"{ref}:{f}", text=False)
        dest = RAW / dest_name / f
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        size += len(data)
    commit = git(repo, "rev-list", "-n1", ref).strip()
    print(f"{dest_name} {ref} (commit {commit[:12]}): {len(chosen)} files, {size // 1024} KB")

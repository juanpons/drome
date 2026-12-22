# SPDX-License-Identifier: Apache-2.0
"""Example 16's data for the fine-tune: training pairs and held-out cases for a model that writes
drome Job manifests from a request in plain words.

The pairs come from example 12's patterns (12-academia/make_pairs.py: its tasks, its Models and
its shapes), made more varied where example 12's trained model missed: any cap and deadline
figure rather than five of each, a job's name and the policy `examples` asked for in more
wordings, and three rounds over every task and shape rather than one. The held-out cases are ten
requests written for this example, on tasks no pair uses, each with two or three expectations.
Every manifest is validated against specs/SCHEMA.yaml, and no held-out request, nor its task,
is in any pair.

Run from the repository root: python test/examples/16-train-model/make_data.py
It writes pairs/NNN.json, cases.json and checks.yaml beside itself, the same every time (seed 16).
"""
import importlib.util
import json
import pathlib
import random
import sys

import yaml
from jsonschema import Draft202012Validator

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SEED = 16
ROUNDS = 3
IMAGE = "academia:0.4.0"

spec = importlib.util.spec_from_file_location("ex12", HERE.parent / "12-academia" / "make_pairs.py")
ex12 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ex12)

# Wider figures than example 12's five caps and five deadlines.
ex12.CAPS = [0.01, 0.02, 0.03, 0.04, 0.05, 0.06, 0.07, 0.08, 0.09, 0.1, 0.12, 0.15, 0.2, 0.25, 0.3, 0.5]
ex12.DEADLINES = [60, 120, 180, 240, 300, 450, 600, 900, 1200, 1500, 1800, 2400, 3600, 7200]

# More wordings, naming the job, the policy and the deadline.
ex12.ASK_ONE = ex12.ASK_ONE + [
    "Please make a drome job called {name}: {model} should {ask}. At most {cap} USD, within {deadline} seconds.",
    "Write a job manifest where {model} is told to {ask}, with a budget of {cap} dollars and a deadline of {deadline} seconds.",
    "I need {model} to {ask}. Make it a drome job named {name} that spends no more than {cap} dollars.",
]
ex12.ASK_CHECKED = ex12.ASK_CHECKED + [
    "Under the policy examples, write a job where {model} must {ask}; the answer passes the Check nonempty before it is accepted. Budget {cap} USD.",
    "Make a job using the policy examples: {model} is asked to {ask}, its output checked with nonempty. Spend at most {cap} dollars.",
]


def one(r, t):
    name, ask, task = t
    model, cap, deadline = r.choice(ex12.MODELS), r.choice(ex12.CAPS), r.choice(ex12.DEADLINES)
    req = r.choice(ex12.ASK_ONE).format(model=model, ask=ask, cap=cap, deadline=deadline, name=name)
    if "seconds" not in req:
        deadline = 600
    return req, ex12.job(name, [ex12.agent(name.split("-")[0], model, task)], name.split("-")[0], cap, deadline)


def checked(r, t):
    name, ask, task = t
    model, cap = r.choice(ex12.MODELS), r.choice(ex12.CAPS)
    req = r.choice(ex12.ASK_CHECKED).format(model=model, ask=ask, cap=cap)
    extra = {"policy": "examples"} if "policy" in req else {}
    return req, ex12.job(name, [ex12.agent("answer", model, task)], "answer", cap, 600, **extra)


SHAPES = [one, one, one, checked, checked, ex12.review, ex12.review, ex12.many, ex12.recovery]

# Held-out: tasks no pair uses, new wordings; two or three expectations each.
CASES = [
    ("case-01", "Write a drome job where ornith10-9b-homelab suggests three names for a home media server. Spend at most 0.05 dollars.",
     ["spec.nodes[*].model=ornith10-9b-homelab", "spec.budget.costCapUsd=0.05"]),
    ("case-02", "Make a job on gemma4-12b-pc that explains what a firewall does, with a deadline of 300 seconds and a cost cap of 0.02 USD.",
     ["spec.nodes[*].model=gemma4-12b-pc", "spec.budget.deadlineSeconds=300", "spec.budget.costCapUsd=0.02"]),
    ("case-03", "Job please: ask gpt-oss-20b-groq to write a short poem about a printer that never works. No more than 0.01 dollars.",
     ["spec.nodes[*].model=gpt-oss-20b-groq", "spec.budget.costCapUsd=0.01"]),
    ("case-04", "Create a drome job named router-reset using qwen38-27b-homelab to describe how to reset a home router, with at most 0.1 dollars.",
     ["metadata.name=router-reset", "spec.nodes[*].model=qwen38-27b-homelab", "spec.budget.costCapUsd=0.1"]),
    ("case-05", "I want a job where the model deepcoder-14b-pc is asked to write a Python function that checks whether a number is prime; cap it at 0.04 USD and 900 seconds.",
     ["spec.nodes[*].model=deepcoder-14b-pc", "spec.budget.costCapUsd=0.04", "spec.budget.deadlineSeconds=900"]),
    ("case-06", "Write a job on claude-haiku55-anthropic that is told to list four ways to save electricity at home, whose answer must pass the Check nonempty before it is accepted. Cost cap 0.08 dollars.",
     ["spec.nodes[*].model=claude-haiku55-anthropic", "spec.accepts.checks[*]=nonempty", "spec.budget.costCapUsd=0.08"]),
    ("case-07", "Make a Job manifest: one agent on devstral2-24b-homelab that is told to write a cron line that runs a backup every night at two. Budget 0.03 dollars.",
     ["spec.nodes[*].model=devstral2-24b-homelab", "spec.budget.costCapUsd=0.03"]),
    ("case-08", "Write a job where gpt54-nano-openai drafts an answer to: describe a good morning routine, and gpt-oss-120b-groq reviews the draft and gives the final answer. Cap 0.06 dollars.",
     ["spec.nodes[*].model=gpt54-nano-openai", "spec.nodes[*].model=gpt-oss-120b-groq", "spec.budget.costCapUsd=0.06"]),
    ("case-09", "Under the policy examples, write a job where qwen35-4b-homelab must explain what an IP address is; the answer passes the Check nonempty before it is accepted. Budget 0.07 USD.",
     ["spec.nodes[*].model=qwen35-4b-homelab", "spec.policy=examples", "spec.budget.costCapUsd=0.07"]),
    ("case-10", "Write a job where gemma4-12b-pc is asked to write a packing list for a weekend hike; if it fails for lack of capability, let drome try ornith10-9b-homelab and qwen38-27b-homelab instead. Cap 0.12 dollars.",
     ["spec.nodes[*].model=gemma4-12b-pc", "spec.nodes[*].recovery.capability.pool[*]=ornith10-9b-homelab", "spec.budget.costCapUsd=0.12"]),
]
# Words of each case's task, none of which may be in a pair's request.
CASE_TASKS = ["media server", "firewall", "printer that never works", "reset a home router", "is prime",
              "save electricity", "cron line", "morning routine", "IP address", "weekend hike"]


def check_doc(name, request, expect):
    command = ["academia", "check", "--request", request, "--seed", str(SEED)]
    for e in expect:
        command += ["--expect", e]
    return {"apiVersion": "drome/v0", "kind": "Check", "metadata": {"name": "jobs-" + name, "version": 1},
            "spec": {"runs": {"image": IMAGE, "command": command},
                     # The weights artifact (14 GB for Qwen3.5-4B) is unpacked under /work (FS-563).
                     "resources": {"cpus": 8, "memoryMiB": 12000, "diskMiB": 20000, "maxWaitSeconds": 7200}}}


def main():
    schema = yaml.safe_load((ROOT / "specs" / "SCHEMA.yaml").read_text(encoding="utf-8"))
    v = Draft202012Validator(schema)
    r = random.Random(SEED)
    held = {req for _, req, _ in CASES}
    out = HERE / "pairs"
    out.mkdir(exist_ok=True)
    for old in out.glob("*.json"):
        old.unlink()
    n = 0
    for _ in range(ROUNDS):
        for t in ex12.TASKS:
            for shape in SHAPES:
                req, doc = shape(r, t)
                errors = list(v.iter_errors(doc))
                if errors:
                    sys.exit(f"{shape.__name__} {t[0]}: {errors[0].message}")
                assert req not in held, req
                for words in CASE_TASKS:
                    assert words.lower() not in req.lower(), (words, req)
                text = yaml.safe_dump(doc, sort_keys=False, width=100, allow_unicode=True)
                n += 1
                (out / f"{n:03d}.json").write_text(json.dumps({"messages": [
                    {"role": "system", "content": ex12.SYSTEM},
                    {"role": "user", "content": req},
                    {"role": "assistant", "content": text}]}, ensure_ascii=False) + "\n", encoding="utf-8")
    checks = [check_doc(name, req, expect) for name, req, expect in CASES]
    for c in checks:
        errors = list(v.iter_errors(c))
        if errors:
            sys.exit(f"{c['metadata']['name']}: {errors[0].message}")
    (HERE / "checks.yaml").write_text("".join("---\n" + yaml.safe_dump(c, sort_keys=False, width=200) for c in checks),
                                      encoding="utf-8")
    (HERE / "cases.json").write_text(json.dumps([{"name": a, "request": b, "expect": c} for a, b, c in CASES], indent=1) + "\n",
                                     encoding="utf-8")
    print(f"{n} pairs, {len(checks)} held-out Checks")


if __name__ == "__main__":
    main()

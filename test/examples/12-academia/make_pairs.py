# SPDX-License-Identifier: Apache-2.0
"""Example 12's data: training pairs and held-out cases, made from the examples' own patterns.

Each pair is a request in plain words and the Job manifest that does it, laid out as academia
train reads an example: {"messages": [system, user, assistant]}, the system prompt being the one
academia check completes under (code/academia/src/academia/check.py, SYSTEM). The manifests follow
the patterns test/examples/ uses — one agent, an output Check and acceptance, a draft and its
review, several models then a summary, recovery to other models — over the examples' Models
(test/examples/models/). Every manifest is validated against specs/SCHEMA.yaml before it is
written.

The held-out cases are requests whose tasks, figures and wordings no pair uses, each with the
expectations its Check gives `academia check` (cases.json); checks.yaml is made from them.

Run from the repository root: python test/examples/12-academia/make_pairs.py
It writes pairs/NNN.json, cases.json and checks.yaml beside itself, the same every time (seed 12).
"""
import json
import pathlib
import random
import sys

import yaml
from jsonschema import Draft202012Validator

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SYSTEM = "The answer is one drome Job manifest in YAML and nothing else."
SEED = 12

MODELS = [
    "qwen35-4b-homelab", "gemma4-12b-pc", "gpt-oss-120b-groq", "gpt-oss-20b-groq",
    "ornith10-9b-homelab", "devstral2-24b-homelab", "qwen38-27b-homelab", "deepcoder-14b-pc",
    "gpt54-nano-openai", "claude-haiku55-anthropic",
]
CAPS = [0.01, 0.02, 0.05, 0.1, 0.25]
DEADLINES = [300, 600, 900, 1800, 3600]

# (name, how a person asks for it, the node's task)
TASKS = [
    ("hello", "introduce itself", "Introduce yourself in two or three sentences, saying which model you are and who made you."),
    ("server-tip", "give a tip for keeping a home server healthy", "Give one practical tip for keeping a home server healthy, in one sentence."),
    ("haiku", "write a haiku about autumn", "Write a haiku about autumn. Answer with the haiku alone."),
    ("backup-plan", "suggest a backup plan for a family's photos", "Suggest a simple backup plan for a family's photos, in five short steps."),
    ("explain-dns", "explain what DNS does", "Explain what DNS does in three sentences, for someone who is not technical."),
    ("shopping-list", "turn a recipe into a shopping list", "Turn this recipe into a shopping list grouped by aisle: pancakes for four people."),
    ("regex", "write a regular expression for dates", "Write a regular expression that matches dates written as YYYY-MM-DD. Answer with the expression alone."),
    ("commit-message", "write a commit message for a typo fix", "Write a one-line git commit message for a change that fixes a typo in the README."),
    ("bash-disk", "write a shell command that shows disk use", "Write one shell command that lists the ten largest directories under /var. Answer with the command alone."),
    ("name-wifi", "name the home Wi-Fi network", "Propose a name for a home Wi-Fi network, with a reason in one sentence."),
    ("python-fizzbuzz", "write fizzbuzz in Python", "Write FizzBuzz for 1 to 100 in Python. Answer with the code alone, in one fenced block."),
    ("translate-pt", "translate a greeting into Portuguese", "Translate 'Good morning, the meeting starts at ten' into European Portuguese."),
    ("sql-count", "write a SQL query counting orders per day", "Write a SQL query that counts the rows of the table orders per day of its column created_at."),
    ("summary-note", "summarise a short note", "Summarise in one sentence: the router was restarted at 9, the NAS came back at 9:05, and the printer still needs a driver."),
    ("password-advice", "give advice on choosing passwords", "Give three short pieces of advice on choosing passwords."),
    ("yaml-fix", "explain a YAML indentation error", "Explain in two sentences why YAML refuses a list item indented less than its key."),
]

ASK_ONE = [
    "Write a drome job that has {model} {ask}. Keep the cost under {cap} dollars.",
    "I want a job where the model {model} is asked to {ask}; cap it at {cap} USD and {deadline} seconds.",
    "Make a Job manifest: one agent on {model} that is told to {ask}. Budget {cap} dollars.",
    "Create a drome job named {name} using {model} to {ask}, with a deadline of {deadline} seconds and at most {cap} USD.",
    "Job please: ask {model} to {ask}. Spend no more than {cap} dollars.",
]
ASK_CHECKED = [
    "Write a job on {model} that is told to {ask}, whose answer must pass the Check nonempty before it is accepted. Cost cap {cap} dollars.",
    "Make a drome job: {model} has to {ask}; check the output with nonempty and accept it by that Check. Use the policy examples and spend at most {cap} USD.",
]
ASK_REVIEW = [
    "Write a job where {model} drafts an answer to: {ask}, and {model2} reviews the draft and gives the final answer. Cap {cap} dollars.",
    "I need two steps: first {model} is asked to {ask}, then {model2} reads that draft and improves it. Budget {cap} USD, {deadline} seconds.",
]
ASK_MANY = [
    "Ask {models} each to {ask}, then have {model2} summarise their answers in a few lines. At most {cap} dollars.",
    "Make a job where {models} all {ask} and a summary node on {model2} compares them. Cost cap {cap} USD.",
]
ASK_RECOVERY = [
    "Write a job where {model} is asked to {ask}; if it fails for lack of capability, let drome try {pool} instead. Cap {cap} dollars.",
]


def budget(cap, deadline):
    return {"costCapUsd": cap, "deadlineSeconds": deadline}


def job(name, nodes, result, cap, deadline, **extra):
    # SCHEMA.yaml requires an acceptance contract of a Check or a judge: the examples' nonempty.
    spec = {"nodes": nodes, "result": result, "accepts": {"checks": ["nonempty"]},
            "budget": budget(cap, deadline)}
    spec.update(extra)
    return {"apiVersion": "drome/v0", "kind": "Job", "metadata": {"name": name, "version": 1}, "spec": spec}


INSTRUCTIONS = "You are a language model working in a drome job. Answer plainly, in English."


def agent(name, model, task, **extra):
    # SCHEMA.yaml requires an agent node's instructions and output contract, as in example 01.
    node = {"name": name, "executes": "agent", "model": model, "instructions": INSTRUCTIONS,
            "task": task, "output": {"strength": "executable", "checks": ["nonempty"]}}
    node.update(extra)
    return node


def words(models):
    return ", ".join(models[:-1]) + " and " + models[-1]


def one(r, t):
    name, ask, task = t
    model, cap, deadline = r.choice(MODELS), r.choice(CAPS), r.choice(DEADLINES)
    req = r.choice(ASK_ONE).format(model=model, ask=ask, cap=cap, deadline=deadline, name=name)
    if "seconds" not in req:
        deadline = 600
    return req, job(name, [agent(name.split("-")[0], model, task)], name.split("-")[0], cap, deadline)


def checked(r, t):
    name, ask, task = t
    model, cap = r.choice(MODELS), r.choice(CAPS)
    req = r.choice(ASK_CHECKED).format(model=model, ask=ask, cap=cap)
    node = agent("answer", model, task)
    extra = {"policy": "examples"} if "policy" in req else {}
    return req, job(name, [node], "answer", cap, 600, **extra)


def review(r, t):
    name, ask, task = t
    model, model2 = r.sample(MODELS, 2)
    cap, deadline = r.choice(CAPS), r.choice(DEADLINES)
    req = r.choice(ASK_REVIEW).format(model=model, model2=model2, ask=ask, cap=cap, deadline=deadline)
    if "seconds" not in req:
        deadline = 900
    nodes = [agent("draft", model, task),
             agent("review", model2, "Your input is a draft answer to this task: " + task
                   + " Correct and improve it, and answer with the final version alone.",
                   inputs=[{"from": "draft"}])]
    return req, job(name + "-reviewed", nodes, "review", cap, deadline)


def many(r, t):
    name, ask, task = t
    k = r.choice([2, 3])
    models = r.sample(MODELS, k + 1)
    pickers, model2 = models[:k], models[k]
    cap = r.choice(CAPS)
    req = r.choice(ASK_MANY).format(models=words(pickers), model2=model2, ask=ask, cap=cap)
    nodes = [agent(m, m, task) for m in pickers]
    nodes.append(agent("summary", model2, "Your inputs are answers from several models to this task: " + task
                       + " Say in a few lines how they differ and which is best.",
                       inputs=[{"from": m} for m in pickers]))
    return req, job(name + "-compared", nodes, "summary", cap, 1800)


def recovery(r, t):
    name, ask, task = t
    models = r.sample(MODELS, 3)
    cap = r.choice(CAPS)
    req = r.choice(ASK_RECOVERY).format(model=models[0], pool=words(models[1:]), ask=ask, cap=cap)
    node = agent("answer", models[0], task,
                 recovery={"capability": {"pool": models, "maxEscalations": 2}})
    return req, job(name, [node], "answer", cap, 1800)


SHAPES = [one, one, one, checked, review, many, recovery]

# Held-out: new tasks, new figures, new wordings; each with what its Check expects.
CASES = [
    ("case-01", "Write a drome job where gemma4-12b-pc writes a limerick about a cat that likes the server room. Spend at most 0.03 dollars.",
     ["spec.nodes[*].model=gemma4-12b-pc", "spec.budget.costCapUsd=0.03"]),
    ("case-02", "Make a job on qwen38-27b-homelab that lists five things to check before upgrading Ubuntu, with a deadline of 1200 seconds and a cost cap of 0.04 USD.",
     ["spec.nodes[*].model=qwen38-27b-homelab", "spec.budget.deadlineSeconds=1200", "spec.budget.costCapUsd=0.04"]),
    ("case-03", "I want ornith10-9b-homelab to draft a polite email declining a meeting, and gpt-oss-120b-groq to review the draft. Budget 0.06 dollars.",
     ["spec.nodes[*].model=ornith10-9b-homelab", "spec.nodes[*].model=gpt-oss-120b-groq", "spec.nodes[*].inputs[*].from", "spec.budget.costCapUsd=0.06"]),
    ("case-04", "Write a job whose answer from deepcoder-14b-pc, a Python function that reverses a string, must pass the Check nonempty to be accepted. Cap it at 0.02 dollars.",
     ["spec.nodes[*].model=deepcoder-14b-pc", "spec.nodes[*].output.checks[*]=nonempty", "spec.accepts.checks[*]=nonempty"]),
    ("case-05", "Ask gpt-oss-20b-groq, devstral2-24b-homelab and gemma4-12b-pc each for a name for a cat, then have qwen35-4b-homelab pick the best one. At most 0.08 USD.",
     ["spec.nodes[*].model=gpt-oss-20b-groq", "spec.nodes[*].model=devstral2-24b-homelab", "spec.nodes[*].model=qwen35-4b-homelab", "spec.budget.costCapUsd=0.08"]),
    ("case-06", "Create a drome job named garden-plan using claude-haiku55-anthropic to plan a small vegetable garden, with at most 0.15 dollars.",
     ["metadata.name=garden-plan", "spec.nodes[*].model=claude-haiku55-anthropic", "spec.budget.costCapUsd=0.15"]),
    ("case-07", "Job please: have gpt54-nano-openai write a short thank-you note to a neighbour. No more than 0.01 dollars and 120 seconds.",
     ["spec.nodes[*].model=gpt54-nano-openai", "spec.budget.costCapUsd=0.01", "spec.budget.deadlineSeconds=120"]),
    ("case-08", "Write a job where devstral2-24b-homelab writes a Dockerfile for a Flask app; if it lacks the capability, let drome try qwen38-27b-homelab and gpt-oss-120b-groq. Cap 0.2 dollars.",
     ["spec.nodes[*].model=devstral2-24b-homelab", "spec.nodes[*].recovery.capability.pool[*]=qwen38-27b-homelab", "spec.budget.costCapUsd=0.2"]),
    ("case-09", "Make a drome job in which qwen35-4b-homelab explains what a VLAN is to a beginner, under the policy examples, with a budget of 0.05 USD.",
     ["spec.nodes[*].model=qwen35-4b-homelab", "spec.policy=examples", "spec.budget.costCapUsd=0.05"]),
    ("case-10", "I need a job: gemma4-12b-pc translates a short notice about a power cut into Spanish, then ornith10-9b-homelab checks the translation. Spend at most 0.07 dollars within 900 seconds.",
     ["spec.nodes[*].model=gemma4-12b-pc", "spec.nodes[*].model=ornith10-9b-homelab", "spec.budget.costCapUsd=0.07", "spec.budget.deadlineSeconds=900"]),
]


def check_doc(name, request, expect):
    command = ["academia", "check", "--request", request, "--seed", "12"]
    for e in expect:
        command += ["--expect", e]
    return {"apiVersion": "drome/v0", "kind": "Check", "metadata": {"name": "manifest-" + name, "version": 3},
            "spec": {"runs": {"image": "academia:0.1.2", "command": command},
                     # The weights artifact (14 GB for Qwen3.5-4B) is unpacked under /work (FS-563).
                     "resources": {"cpus": 8, "memoryMiB": 12000, "diskMiB": 20000, "maxWaitSeconds": 3600}}}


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
    for t in TASKS:
        for shape in SHAPES:
            req, doc = shape(r, t)
            errors = list(v.iter_errors(doc))
            if errors:
                sys.exit(f"{shape.__name__} {t[0]}: {errors[0].message}")
            assert req not in held
            text = yaml.safe_dump(doc, sort_keys=False, width=100, allow_unicode=True)
            n += 1
            (out / f"{n:03d}.json").write_text(json.dumps({"messages": [
                {"role": "system", "content": SYSTEM},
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

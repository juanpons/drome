#!/usr/bin/env python3
"""Tutorial 4's data, the same every time it runs.

A shop sorts each message from a customer into one of five queues, and names the queue by a code
of its own. No model knows these codes until it is trained on them.

Writes, beside this file:
  pairs.jsonl   200 training examples, one a line: a message and the queue's code
  cases/        12 held-out cases, one a file: a message no training example holds, and the
                code a right answer is

Run it with `python3 make_data.py`. It needs Python 3.9 or later and nothing else.
"""
import json
import pathlib
import random

HERE = pathlib.Path(__file__).parent
SYSTEM = "You sort messages from a shop's customers. Answer with the code of the queue for the message, and nothing else."

# What the customer writes about, for each queue. The held-out cases below use none of these.
ISSUES = {
    "Q-BILL": [
        "I was charged twice for the same order",
        "my invoice shows the wrong amount",
        "the discount code was not taken off my bill",
        "I need a copy of last month's invoice",
        "my card was charged before the order was sent",
        "you billed me for an item I cancelled",
        "the tax on my invoice looks too high",
        "I was charged in dollars and not in euros",
        "my refund has not reached my bank yet",
        "I paid by transfer and the order still says unpaid",
    ],
    "Q-SHIP": [
        "my parcel has not arrived after ten days",
        "the tracking number does not work",
        "the courier left the box with a neighbour I do not know",
        "can you send the order to another address",
        "the parcel is stuck at customs",
        "I only got one of the two boxes",
        "the tracking page says delivered and I have nothing",
        "how long does delivery to Portugal take",
        "can I choose a delivery day",
        "the driver could not find my street",
    ],
    "Q-RETN": [
        "the jacket is too small and I want to send it back",
        "the lamp arrived broken",
        "how do I return a pair of shoes",
        "I got the blue one and I ordered the red one",
        "the kettle stopped working after a week",
        "I changed my mind about the chair",
        "where is the label to send the parcel back",
        "can I swap the shirt for a larger size",
        "the screen has a scratch on it",
        "one glass of the set was in pieces",
    ],
    "Q-ACCT": [
        "I cannot log in to my account",
        "the password email never comes",
        "please change the email address on my account",
        "I want to close my account",
        "my account shows someone else's name",
        "I never get the code you send to my phone",
        "how do I change my password",
        "my account was locked after three tries",
        "please remove my saved card from my profile",
        "I have two accounts and want one",
    ],
    "Q-MISC": [
        "do you have a shop in Lisbon",
        "are you open on public holidays",
        "do you sell gift cards",
        "I would like to work for you",
        "will the green sofa be back in stock",
        "can I visit your warehouse",
        "do you give a discount to students",
        "who makes your wooden toys",
        "your newsletter is very good",
        "is the bamboo desk made in Europe",
    ],
}
OPENERS = ["Hello,", "Hi,", "Good morning,", "Hi there,", "Dear team,", "Hello again,", "", ""]
CLOSERS = ["Thanks.", "Thank you.", "Please help.", "Can you look at it?", "Kind regards.", "What should I do?", "", ""]
QUESTIONS = {"How", "Can", "Do", "Are", "Will", "Who", "Is", "Where"}
PER_QUEUE = 40

# The held-out cases: written by hand, in other words than the issues above.
CASES = [
    ("Q-BILL", "The amount you took from my card is 20 euros more than the price on the site."),
    ("Q-BILL", "Could you put our company's VAT number on the receipt?"),
    ("Q-BILL", "I returned the boots three weeks ago and I still wait for my money."),
    ("Q-SHIP", "It has been two weeks and the box is still not here."),
    ("Q-SHIP", "The link that shows where my order is gives an error."),
    ("Q-SHIP", "I will be away next week. Can the courier come on Friday instead?"),
    ("Q-RETN", "These trousers do not fit. How can I give them back?"),
    ("Q-RETN", "The teapot came with a crack in the lid."),
    ("Q-ACCT", "Your site says my password is wrong, and I am sure it is right."),
    ("Q-ACCT", "I have a new phone number. Where do I update it in my profile?"),
    ("Q-MISC", "Do you plan to open a store in Porto?"),
    ("Q-MISC", "Is there a catalogue on paper that you can post to me?"),
]


def example(code, text):
    return {"messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": text},
                         {"role": "assistant", "content": code}]}


def main():
    rng = random.Random(4)
    held_out = {text for _, text in CASES}
    pairs = []
    for code, issues in ISSUES.items():
        seen = set()
        while len(seen) < PER_QUEUE:
            issue = rng.choice(issues)
            issue = issue[0].upper() + issue[1:]
            end = "?" if issue.split()[0] in QUESTIONS else "."
            text = " ".join(part for part in (rng.choice(OPENERS), issue + end, rng.choice(CLOSERS)) if part)
            if text not in seen:
                seen.add(text)
                pairs.append(example(code, text))
        for issue in issues:
            assert not any(issue.lower() in text.lower() for text in held_out), issue
    rng.shuffle(pairs)
    assert not held_out & {p["messages"][1]["content"] for p in pairs}

    with open(HERE / "pairs.jsonl", "w", encoding="utf-8", newline="\n") as f:
        for p in pairs:
            f.write(json.dumps(p, ensure_ascii=False) + "\n")

    cases = HERE / "cases"
    cases.mkdir(exist_ok=True)
    for n, (code, text) in enumerate(CASES, 1):
        case = {"messages": example(code, text)["messages"][:2], "expect": code}
        with open(cases / f"case-{n:02d}.json", "w", encoding="utf-8", newline="\n") as f:
            f.write(json.dumps(case, ensure_ascii=False) + "\n")
    print(f"{len(pairs)} training examples in pairs.jsonl, {len(CASES)} held-out cases in cases/")


if __name__ == "__main__":
    main()

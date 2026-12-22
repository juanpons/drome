# SPDX-License-Identifier: Apache-2.0
p = r"C:\Projects\drome\specs\ARCHITECTURE.md"
s = open(p, encoding="utf-8").read()

def sub(old, new):
    global s
    assert s.count(old) == 1, old[:90]
    s = s.replace(old, new)

sub("checks what the schema cannot — a declaration against its policy, a pre-approved target against a tool's `targetArg`, an `auto` budget against a policy default — and records the job | FS-40, FS-41, FS-64, FS-74, FS-111, FS-114 |",
    "checks what the schema cannot — a declaration against its policy, a pre-approved target against a tool's `targetArg`, an `auto` budget against a policy default — and records the job | FS-40, FS-41, FS-64, FS-78, FS-111, FS-114 |")
sub("An artifact is readable only once its publication record is in the log | FS-69 to FS-73, FS-110 |",
    "An artifact is readable only once its publication record is in the log | FS-68, FS-69, FS-79, FS-83, FS-110 |")
sub("reference, digest, labels | FS-23, FS-24, FS-26 |", "reference, digest, labels | FS-20, FS-23, FS-24 |")
sub("and drives the node's states and recovery | FS-82 to FS-119 |",
    "and drives the node's states and recovery | FS-86 to FS-119 |")
sub("and closes a cut-off response as an error | FS-1, FS-2, FS-18, FS-19, FS-62, FS-94 |",
    "and closes a cut-off response as an error | FS-1, FS-2, FS-18, FS-19, FS-62, FS-104 |")
sub("and the store's reads | FS-25 to FS-44, FS-49 to FS-56 |",
    "and the store's reads | FS-25 to FS-44, FS-52 to FS-57, FS-75, FS-89, FS-102 |")
sub("records each check, and publishes the output if they pass | FS-74 to FS-81 |",
    "records each check, and publishes the output if they pass | FS-79 to FS-85 |")
sub("Gives a failure class where no structural fact and no typed reason does | FS-85 |",
    "Gives a failure class where no structural fact and no typed reason does | FS-90 |")
sub("`interrupted`, `stalled`, `unknown`), failure class with source and evidence (FS-83, FS-84).",
    "`interrupted`, `stalled`, `unknown`), failure class with source and evidence (FS-86, FS-87).")
sub("- **Check record** — artifact, check name and version, result (FS-80).",
    "- **Check record** — artifact, check name and version, result (FS-84).")
sub("- **Publication record** — artifact, the checks that passed, the one append that makes it\n  readable (FS-79).",
    "- **Publication record** — artifact, the checks that passed, the one append that makes it\n  readable (FS-83).")
sub("(FS-101, FS-105, FS-107), or a limit reached (FS-89, FS-94, FS-113).",
    "(FS-101, FS-105, FS-107), or a limit reached (FS-94, FS-98, FS-113).")
sub("""FS-79 requires that an output is readable in full or not at all, and BS-48 stops drome at each
step. There are three:

1. The attempt's output is stored, with its digest, referenced by nothing.
2. The checker runs the contract and appends a check record per check (FS-80).
3. One append records publication, and the artifact becomes readable (FS-79).""",
"""FS-83 requires that an output is readable in full or not at all, and BS-51 stops drome at each
step. There are three:

1. The attempt's output is stored, with its digest, referenced by nothing.
2. The checker runs the contract and appends a check record per check (FS-84).
3. One append records publication, and the artifact becomes readable (FS-79, FS-83).""")
sub("| **Crash points** | drome can be stopped at P1 to P4 of a named call, and at each publication step, and restarted | FS-4 to FS-10, FS-79 |",
    "| **Crash points** | drome can be stopped at P1 to P4 of a named call, and at each publication step, and restarted | FS-4 to FS-10, FS-83 |")
sub("| FS-18, FS-19, FS-62, FS-70, FS-94 |", "| FS-18, FS-19, FS-62, FS-72, FS-104 |")
sub("| **Clock** | Backoff, leases and expiry run on a clock the tests control | FS-91, FS-115 |",
    "| **Clock** | Backoff, leases and expiry run on a clock the tests control | FS-95, FS-115 |")
sub("| FS-1, FS-11, FS-25, FS-54 |", "| FS-1, FS-11, FS-25, FS-54, FS-55 |")
sub("| FS-34 to FS-39 |", "| FS-34 to FS-39, FS-99 |")
open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")

# SPDX-License-Identifier: Apache-2.0
import re
sp = r"C:\Users\Admin\AppData\Local\Temp\claude\C--Projects-drome\58b2d924-4062-4e33-839b-7354a32e6e28\scratchpad"
p = sp + r"\bs_1_2_to_1_5.md"
s = open(p, encoding="utf-8").read()

def sub(old, new, count=1):
    global s
    assert s.count(old) == count, (s.count(old), old[:80])
    s = s.replace(old, new)

# 1.3: BS-37 adds an acts tool to the background's node instead of redefining it.
sub('''    Given the policy of "j1" has a description with marker "M-P"
    And "n1" is an effect node with the tool "probe-acts" and the model "tm", declaring the approval mode "each"
    And the approval of the first call to "probe-acts" carries a note with marker "M-A"''',
'''    Given the policy of "j1" has a description with marker "M-P"
    And the tool "probe-acts" of class "acts" is registered
    And "n1" is also granted "probe-acts", declaring the approval mode "each"
    And "tm" responds with a call to "probe-acts" and then a final answer
    And "ta" allows the call, with a note holding marker "M-A"''')

# 1.4: BS-48 lives in 1.5 and needs its own node.
sub('''    Given "n1" is a program node whose output contract is the schema {"type": "object", "required": ["answer"]}
    And "n1" emits {"wrong": 1}
    When the contract check of the output of "a1" completes
    Then the failure class record of "a1" names the source "classifier"''',
'''    Given "n1" is a program node whose output contract is the schema {"type": "object", "required": ["answer"]}
    And "n1" emits {"wrong": 1}
    When the contract check of the output of "a1" completes
    Then the failure class record of "a1" names the source "classifier"'''.replace("x", "x"))

# 1.5: the background no longer fixes the node's kind; each scenario states it.
sub('''    And "n1" is a derivation node with the tool "probe-reads" and the model "tm"
    And the current attempt of "n1" is "a1"

  @BS-46''', '''    And the current attempt of "n1" is "a1"

  @BS-46''')

sec = s[s.index("### 1.5 Failure classes"):]
head = s[:s.index("### 1.5 Failure classes")]
parts = re.split(r"(?=\n  @BS-\d+)", sec)
out = [parts[0]]
for part in parts[1:]:
    bs = re.search(r"@BS-(\d+)", part).group(1)
    states_kind = re.search(r'Given "n1" is (a|an) (derivation|effect|program)', part)
    if not states_kind:
        model = '"m1"' if bs in ("51", "52") else '"tm"'
        line = f'    Given "n1" is a derivation node with the tool "probe-reads" and the model {model}\n'
        part = re.sub(r"\n    Given ", "\n" + line + "    And ", part, count=1)
    out.append(part)
s = head + "".join(out)
s = s.replace('declares the escalation pool "m1", "m2" and "m3", starting on "m1"', 'declares the escalation pool "m1", "m2" and "m3"')
s = s.replace('declares the escalation pool <pool>, starting on "m1", with at most', 'declares the escalation pool <pool>, with at most')
open(p, "w", encoding="utf-8", newline="\n").write(s)
print("ok")

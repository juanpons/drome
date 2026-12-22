# SPDX-License-Identifier: Apache-2.0
p = r"C:\Projects\drome\specs\BEHAVIOUR-SPECS.md"
s = open(p, encoding="utf-8").read()
old = '''    And <fact>
    When attempt "a1" ends
    Then attempt "a1" has exactly 1 failure class, "<class>", from source "structural"
    And the failure class record of "a1" references at least 1 evidence record

    Examples:
      | fact                                                                   | class     |
      | the spend of "n1" has reached its cap                                  | budget    |
      | the loop detector has fired on "a1"                                    | loop      |
      | the execution unit of "a1" failed to start                             | transient |
      | "tm" timed out                                                         | transient |
      | "tm" rate-limited the request                                          | transient |
      | "tm" dropped the connection                                            | transient |'''
new = '''    And the structural fact "<fact>" holds for attempt "a1"
    When attempt "a1" ends
    Then attempt "a1" has exactly 1 failure class, "<class>", from source "structural"
    And the failure class record of "a1" references at least 1 evidence record

    # Each fact is one set-up of the test harness: the node's spend reaching its cap; the
    # loop detector firing; the execution unit failing to start; "tm" timing out,
    # rate-limiting the request, or dropping the connection.
    Examples:
      | fact                    | class     |
      | spend cap reached       | budget    |
      | loop detector fired     | loop      |
      | unit failed to start    | transient |
      | model timed out         | transient |
      | model rate-limited      | transient |
      | model dropped connection | transient |'''
assert s.count(old) == 1
s = s.replace(old, new)
open(p, "w", encoding="utf-8", newline="\n").write(s)

sp = r"C:\Users\Admin\AppData\Local\Temp\claude\C--Projects-drome\58b2d924-4062-4e33-839b-7354a32e6e28\scratchpad\steps.py"
t = open(sp, encoding="utf-8").read()
t = t.replace('''    t = re.sub(r"\\b\\d+(\\.\\d+)?\\b", "n", t)
    return t''', '''    t = re.sub(r"\\b\\d+(\\.\\d+)?\\b", "n", t)
    t = re.sub(r"\\bP\\d\\b", "P<n>", t)
    for w in ("invocation", "record", "request", "attempt", "retry", "question", "entry"):
        t = re.sub(rf"\\b{w[:-1] + 'ies' if w.endswith('y') else w + 's'}\\b", w, t)
    return t''')
t = t.replace('"Generated from the scenarios: every distinct step wording, with quoted values shown as",',
              '"Generated from the scenarios: every distinct step wording, with quoted values shown as",')
t = t.replace('"`\\"…\\"`, numbers as `n`, JSON as `{json}` and outline parameters as `<…>`. Each line needs",',
              '"`\\"…\\"`, numbers as `n`, JSON as `{json}`, outline parameters as `<…>`, and plurals as the",\n         "singular. Each line needs",')
open(sp, "w", encoding="utf-8").write(t)
print("ok")

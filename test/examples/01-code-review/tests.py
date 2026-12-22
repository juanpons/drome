import re
import sys

CASES = [("45s", 45), ("1h30m", 5400), ("2d", 172800), ("1d2h3m4s", 93784),
         ("0s", 0), ("90m", 5400), ("007s", 7)]
REFUSED = ["", "1x", "30m1h", "1h1h", "h", "-1s", "1.5h", " 1h", "1H", "1h 30m"]

answer = open("/run/drome/output").read()
block = re.search(r"```\w*\n(.*?)```", answer, re.S)
space = {}
exec(block.group(1) if block else answer, space)
parse_duration = space["parse_duration"]

def run(text):
    try:
        return parse_duration(text)
    except ValueError:
        return ValueError

failed = 0
for text, want in CASES + [(text, ValueError) for text in REFUSED]:
    got = run(text)
    ok = got == want and type(got) is type(want)
    failed += not ok
    print("pass" if ok else "FAIL", repr(text), "expected", want, "got", got)
print(17 - failed, "of 17 passed")
sys.exit(1 if failed else 0)

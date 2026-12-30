# SPDX-License-Identifier: Apache-2.0
"""Parameter types for behave's default `parse` matcher, registered once for every step module.

- Name: what a scenario quotes — "j1", "probe-reads", "c1" — never a quote itself, so a short
  wording cannot swallow a longer one's quotes.
- Word: a Name with no white space, as a node's or a job's name is, so that "<node> runs" cannot
  swallow a quoted command, "academia validate … runs" (area 7.8).
- Json: a JSON object, as {"q": 1}.
- Kind: "a derivation" or "an effect", as a node is introduced.
- Point: a crash point, P1 to P4.
- Membership: "in" or "not in" a group.
- Ordinal: "first" to "tenth", as the number it names.
- Declares: "declares" or "declares no", as whether the policy declares it.
- Rejections: "the next request only" or "the next two requests", as how many are rejected.
- TooLongForm: "OpenAI's form" or "llama.cpp's form", as tm's form of a too-long rejection
  (fixes-13, issue #280): "openai" or "llama.cpp".
- Output: what a node emits, as written: a JSON object, or a quoted string with its quotes. It is
  kept as text, since those are the exact bytes the node hands over.
- Content: what a contract holds — "a schema", "one invariant", "one executable check".
- Level: a confidentiality, "public", "internal" or "private".
- Integrity: "trusted" or "untrusted".
- CacheSupport: what a row of BS-280 or BS-392 says a model's server supports, "a cache
  namespace", "no namespace, but a prefix" or "neither"; CacheApplied: the step its requests then
  carry, "the project as its namespace", "a salt of the project at the front" or "no reuse of its
  cache" (support/caches.py, SUPPORTS and APPLIED). Typed, so that "carries <applied>" cannot
  swallow another "carries …" wording.
- CasesJudge: BS-697's judge, "with a judge program passing an answer that holds "…"" or "with no
  judge" (fixes-15).
- Picture: "a JPEG", "a PNG", "a GIF" or "a WebP", as the kind the test tool server makes (batch
  artifact-read): "jpeg", "png", "gif" or "webp".
- Suites: the suites a scenario names (area 12.4), "every suite", "no suite", or names in quotes, with
  "alone" after them or not, kept as written: typed, so that "it names <suites>" cannot swallow a
  longer wording that begins so (support/suites.py, suites_named).
- Text: what a node emits as text between quotes, area 8.3's way: "hi" is the two bytes hi, and a
  quote within is escaped, as in "{\"a\": 1}". The text is the same whether behave hands over the
  table cell's backslashes or takes them out.
"""
import json
import re

import parse
from behave import register_type


@parse.with_pattern(r'[^"]+')
def name(text):
    return text


@parse.with_pattern(r'[^"\s]+')
def word(text):
    return text


@parse.with_pattern(r"\{.*\}")
def json_object(text):
    return json.loads(text)


@parse.with_pattern(r"a derivation|an effect")
def kind(text):
    return text.split()[-1]


@parse.with_pattern(r"P[1-4]")
def point(text):
    return text


@parse.with_pattern(r"in|not in")
def membership(text):
    return text == "in"


ORDINALS = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth",
            "tenth"]


@parse.with_pattern("|".join(ORDINALS))
def ordinal(text):
    return ORDINALS.index(text) + 1


@parse.with_pattern(r"declares no|declares")
def declares(text):
    return text == "declares"


REJECTIONS = {"the next request only": 1, "the next two requests": 2}


@parse.with_pattern("|".join(REJECTIONS))
def rejections(text):
    return REJECTIONS[text]


@parse.with_pattern(r'\{.*\}|"[^"]*"')
def output(text):
    return text


CONTENTS = ("a schema", "one invariant", "one executable check")


@parse.with_pattern("|".join(CONTENTS))
def content(text):
    return text


@parse.with_pattern(r"public|internal|private")
def level(text):
    return text


@parse.with_pattern(r"trusted|untrusted")
def integrity(text):
    return text


CACHE_SUPPORTS = ("a cache namespace", "no namespace, but a prefix", "neither")
CACHE_APPLIED = ("the project as its namespace", "a salt of the project at the front",
                 "no reuse of its cache")


@parse.with_pattern("|".join(re.escape(s) for s in CACHE_SUPPORTS))
def cache_support(text):
    return text


@parse.with_pattern("|".join(re.escape(s) for s in CACHE_APPLIED))
def cache_applied(text):
    return text


@parse.with_pattern(r'".*"')
def text(quoted):
    return quoted[1:-1].replace('\\"', '"')


FAILURE_REASON = " followed by the reason its result's failure gives, which is not a digest"


@parse.with_pattern(r'nothing|the reason "[^"]*"|the error "[^"]*"(?:' + re.escape(FAILURE_REASON) + r')?')
def detail(text):
    """What ended a finished job, as a follow's closing message names it (BS-441): ("error",
    value, follows), ("reason", value, None), or None for nothing. `follows` is "failure reason"
    when the reason the job's result gives for its failure follows the value (specs-fixes-6-v1,
    issue #176), or None."""
    if text == "nothing":
        return None
    m = re.fullmatch(r'the (error|reason) "([^"]*)"(' + re.escape(FAILURE_REASON) + r')?', text)
    return m.group(1), m.group(2), "failure reason" if m.group(3) else None


@parse.with_pattern(r'with a judge program passing an answer that holds "[^"]*"|with no judge')
def cases_judge(text):
    """BS-697's judge of `academia check --cases`, kept as written: typed, so that "runs on the
    echoing weights <judge>" cannot swallow BS-716's "… with a resources file listing …" (7.12)."""
    return text


@parse.with_pattern(r"OpenAI's form|llama\.cpp's form")
def too_long_form(text):
    return "openai" if text.startswith("OpenAI") else "llama.cpp"


@parse.with_pattern(r'the text "[^"]*"(?: followed by that error)?')
def closing_text(text):
    """A follow's closing message's text (BS-441): (value, whether the error follows it)."""
    m = re.fullmatch(r'the text "([^"]*)"( followed by that error)?', text)
    return m.group(1), bool(m.group(2))


@parse.with_pattern(r"a JPEG|a PNG|a GIF|a WebP")
def picture(text):
    return text.split()[-1].lower()


@parse.with_pattern(r'every suite|no suite|"[^"]+"(?:(?:, | and )"[^"]+")*(?: alone)?')
def suites(text):
    return text


register_type(Name=name, Word=word, Json=json_object, Kind=kind, Point=point, Membership=membership,
              Ordinal=ordinal, Declares=declares, Rejections=rejections, Output=output,
              Content=content, Level=level, Integrity=integrity, Text=text,
              CacheSupport=cache_support, CacheApplied=cache_applied, Detail=detail,
              ClosingText=closing_text, TooLongForm=too_long_form, CasesJudge=cases_judge,
              Picture=picture, Suites=suites)

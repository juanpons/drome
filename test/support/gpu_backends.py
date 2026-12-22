# SPDX-License-Identifier: Apache-2.0
"""Area 7.7's support: a GPU of another vendor, CUDA (BEHAVIOUR-SPECS.md, 7.7; ARCHITECTURE.md, "drome's
API, from area 7.7"). It builds on area 7.6's, support/gpu_probes.py, whose Background, h1 and g1,
test images, jobs and probes it shares.

- **A step that needs this area fails as not implemented** until drome's build lists area 7.7: each
  step that declares a GPU's library folder or backend, or reads what only this area shows (a GPU's
  `libraries` and `backend`, a probe's `reported`). area 7.6's drome reads a GPU's declaration
  field by field and ignores the two new fields, so without the check a scenario could pass on a
  drome that never read them.
- **`L`** is a folder of the scenario's own under its temporary folder (mode 0755; the folder above
  it is 0711), holding the file `marker` (0644), whose content is a nonce of the scenario's own.
  "`L/marker`" in a step is that file's path; any other path is passed to drome as written.
- **"The GPU g1 declares the library folder L"** or **"… the backend test"** starts drome again, as
  area 7.6's Givens do, with g1's entry in `--host-resources` given `libraries: [<L>]` or
  `backend: "test"` beside its devices (ARCHITECTURE.md, "What a GPU declares").
- **"drome is started with the GPU g1 declaring the library folder <path>"** starts it again the
  same way with `libraries: [<path>]`. **drome refuses to start** when its process exits before its
  socket answers; what it said is what it wrote to its log from that start on, which must name
  g1's kind and the path.
- **BS-585's programs** are shell commands in `probe-ok`, as ARCHITECTURE has them, both nodes in
  j1: n1, given 1 GPU of g1, reads `L/marker` and then tries to write `L/written`, and reports
  through REPORTER what it read and what the write said (`written` when it succeeded); n2, given no
  GPU, reports whether `L` exists in its unit. The write failed, the folder being read-only, when
  what it said names a read-only file system and no `written` appeared in L on the host.
- **"The hosts show g1 with …"** reads `hosts()` (GET /v0/hosts): g1's `libraries` is the list of
  L's path alone; its `backend` is "test", or present and null.
- **"The job is rejected gpu-backend-mismatch, naming n1, backend-other, other, test and g1"**:
  the refusal names the reason's code, the node, the image (its ref or its digest) and the kind,
  and, once the image's ref and digest are taken out of the text, the two backends as words of
  their own, since "test" is also in the test images' names.
- **A probe recorded for a pair** is area 7.6's: a result of gpu_probes() whose `image` is the
  image's digest and whose `facts` are the GPU's four (nulls for g2). **"The probes show it
  reporting …"** reads that result's `reported`: the two facts, or present and null.
- **BS-591** records its first result by a job of its own before the restart (area 7.6's `jp`);
  **"drome is restarted"** with drome running and no job of the scenario's own is drome stopped as
  an operator stops it and the same command started over the same state (steps/crashes.py); **"a
  job running probe-ok on g2 runs"** is a job of its own, j1, of one node given 1 GPU of that kind,
  run until its node has ended; **"the attempt starts"** is its program's report.
- **academia's CUDA image** and the training nodes run in it (BS-593 to BS-596) were withdrawn in
  batch academia-pin (OQ-79, choice L); the suite runs no CUDA image (FS-958, choice N).
"""
import json
import os
import re

from support import gpu_probes as gp
from support import programs

AREA = "7.7"
LIB_READ = "library-read"
LIB_LOOK = "library-look"
WRITTEN = "written"
NODE2 = "n2"


def state(w):
    return gp.state(w).setdefault("7.7", {})


def not_built(w):
    return "" if AREA in w.areas_built() else (
        "not implemented: drome's build does not list area 7.7, in which a GPU names its library "
        "folders and its backend; ")


def require(w):
    if AREA not in w.areas_built():
        raise AssertionError(not_built(w).rstrip("; "))


# --- L, the library folder


def library(w):
    """L: a folder of the scenario's own holding `marker`, made once."""
    s = state(w)
    if "library" not in s:
        path = w.tmp / f"library-{programs.nonce()[:10]}"
        path.mkdir()
        os.chmod(path, 0o755)
        content = f"marker-{programs.nonce()}"
        (path / "marker").write_text(content + "\n", encoding="utf-8")
        os.chmod(path / "marker", 0o644)
        s["library"] = {"path": path, "content": content}
    return s["library"]


def path_of(w, text):
    """A step's path as drome is given it: L and L/<file> under L's own path, any other as written."""
    if text == "L" or text.startswith("L/"):
        return str(library(w)["path"]) + text[1:]
    return text


def declare_library(w, kind, name):
    require(w)
    if name != "L":
        raise AssertionError(f"the area's library folder is L, not {name}")
    gp.declare(w, kind, libraries=[path_of(w, name)])


def declare_backend(w, kind, backend):
    require(w)
    gp.declare(w, kind, backend=backend)


# --- a library folder that is not one


def log_since_start(w):
    """What drome wrote to its log from its last start on."""
    try:
        text = w.drome.log_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    i = text.rfind("\n--- ")
    return text[i:] if i >= 0 else text


def start_with_library(w, kind, path):
    """drome started again with `kind`'s GPU declaring the library `path`: {"started", "said",
    "path"}."""
    require(w)
    given = path_of(w, path)
    try:
        gp.declare(w, kind, libraries=[given])
        started = True
    except AssertionError:
        started = False
    got = {"started": started and w.drome.alive(), "said": log_since_start(w), "path": given}
    state(w)["start"] = got
    return got


# --- BS-585: the folder in the units given the GPU


def reader_script(path):
    """n1's: reads L/marker, then tries to write into L, and reports both."""
    return "; ".join([
        f"L={programs.q(str(path))}",
        'c=$(cat "$L/marker" 2>&1)',
        f'if e=$( (echo x > "$L/{WRITTEN}") 2>&1 ); then e={WRITTEN}; fi',
        programs.report(LIB_READ, gp.NODE, content='"$c"', write='"$e"'),
        programs.done()])


def looker_script(path):
    return "; ".join([
        f"L={programs.q(str(path))}",
        'if [ -e "$L" ]; then f=found; else f=absent; fi',
        programs.report(LIB_LOOK, NODE2, found='"$f"'),
        programs.done()])


def reader_node(w, image_name):
    """n1 of j1, given 1 GPU of g1, running `image_name` with reader_script()."""
    spec = gp.first_job(w, image_name)
    spec["program"]["script"] = reader_script(library(w)["path"])
    return spec


def looker_node(w, image_name):
    """n2 of j1, given no GPU, running `image_name` and looking for L."""
    ref, _ = gp.image(w, image_name)
    return w.program(NODE2, looker_script(library(w)["path"]), ref)


def one_report(w, kind, node):
    got = w.reports(kind, node)
    if not got:
        raise AssertionError(f"{node} reported nothing of what it found: {gp.not_built(w)}"
                             f"{not_built(w)}{node} of {w.job_name} is "
                             f"{gp.rs.node_info(w, node).get('state')!r}")
    return got[-1]


# --- what the hosts show


def gpu(w, kind):
    return gp.gpu_of(gp.hosts(w), kind)


def shown(w, kind, field):
    got = gpu(w, kind)
    if field not in got:
        raise AssertionError(f"{not_built(w)}hosts() shows {kind} with no {field}: {got}")
    return got[field], got


# --- the refusal


def without_image(text, ref, digest):
    for t in (ref, digest, digest.split(":")[-1]):
        if t:
            text = text.replace(t, " ")
    return text


def word_in(word, text):
    return re.search(rf"(?<![\w.-]){re.escape(word)}(?![\w.-])", text) is not None


# --- reported facts


def reported(w, probe):
    if "reported" not in probe:
        raise AssertionError(f"{not_built(w)}the probe's result has no reported facts: {probe}")
    return probe["reported"]



def doc(got):
    return json.dumps(got, ensure_ascii=False)

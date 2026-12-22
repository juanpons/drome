# SPDX-License-Identifier: Apache-2.0
"""drome's API, from areas 1.1 to 4.2 (ARCHITECTURE.md, "drome's API, from area 1.1" and the
sections after it): HTTP/1.1 with JSON bodies under /v0/, on a Unix socket. Each method is one
request; nothing is checked or filled in here that drome would decide."""
import http.client
import json
import socket as _socket
from urllib.parse import quote, urlencode

DEFAULT_SOCKET = "/run/drome/api.sock"


class NotReachable(Exception):
    """Nothing answers on the socket: it is missing, refuses the connection, or drome went away
    before it answered."""


class Refused(Exception):
    """drome answered with an error: `error` is its code and `reasons` every reason it gave."""

    def __init__(self, error, reasons=(), status=None, body=None):
        self.error = error
        self.reasons = list(reasons or [])
        self.status = status
        self.body = body
        super().__init__(f"{error}: {'; '.join(map(str, self.reasons))}" if self.reasons else str(error))


class NotFound(Refused):
    """drome found nothing by that name or digest."""


class _Connection(http.client.HTTPConnection):
    def __init__(self, path, timeout):
        super().__init__("drome", timeout=timeout)
        self._path = path

    def connect(self):
        s = _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM)
        s.settimeout(self.timeout)
        try:
            s.connect(self._path)
        except BaseException:
            s.close()
            raise
        self.sock = s


_UNREACHABLE = (FileNotFoundError, ConnectionRefusedError, ConnectionResetError, BrokenPipeError,
                PermissionError, TimeoutError, http.client.RemoteDisconnected,
                http.client.IncompleteRead)


def _plain(obj):
    """A manifest as plain data: a generated class by its to_dict(), anything else as it is."""
    if hasattr(obj, "to_dict"):
        return obj.to_dict()
    return obj


class _Messages:
    """The status messages of a subscription, one dict for each line drome sends."""

    def __init__(self, conn, response):
        self._conn, self._response = conn, response

    def __iter__(self):
        return self

    def __next__(self):
        while True:
            try:
                line = self._response.readline()
            except _UNREACHABLE + (OSError, ValueError):
                line = b""
            if not line:
                self.close()
                raise StopIteration
            if line.strip():
                return json.loads(line)

    def close(self):
        self._conn.close()


_PARTS = ("state", "status", "result", "report", "log")
_READS = {"state": "", "status": "/status", "result": "/result", "report": "/report", "log": "/log"}


def _own(error, reason):
    """A refusal the client makes itself, before drome is called: `status` 0, the body shaped as
    drome's."""
    return Refused(error, [reason], 0, {"error": error, "reasons": [reason]})


def _view_checks(job, schedule, show, wait, follow):
    """What view() refuses before drome is called, in this order (FS-478)."""
    if (job is None) == (schedule is None):
        raise _own("job-or-schedule", "view names a job or a schedule, exactly one")
    if schedule is not None and show is not None:
        raise _own("bad-show", f"view of a schedule takes no show, and it was given {show}")
    if show is not None and show != "all" and show not in _PARTS:
        raise _own("bad-show", f"show is all or one of {', '.join(_PARTS)}, not {show}")
    if follow and schedule is not None:
        raise _own("bad-follow", "follow is for a job's status, not a schedule")
    if follow and show != "status":
        raise _own("bad-follow", f"follow is for show status, not {show or 'all'}")
    if wait is not None and job is not None:
        raise _own("bad-wait", "wait is for a schedule's next firing, not a job")


def _part_path(job, part, after, node=None, attempt=None, kind=None):
    path = f"/v0/jobs/{quote(job, safe='')}{_READS[part]}"
    if part != "log":
        return path
    path = f"{path}?after={int(after or 0)}"
    # The log's filters, each a name or a list of names (5.24, FS-707).
    for k, v in (("node", node), ("attempt", attempt), ("kind", kind)):
        if v is not None:
            v = ",".join(v) if isinstance(v, (list, tuple)) else str(v)
            path += f"&{k}={quote(v, safe='')}"
    return path


class Client:
    def __init__(self, socket=DEFAULT_SOCKET, timeout=120.0):
        self.socket = str(socket)
        self.timeout = timeout
        self.seams = _Seams(self)

    def _request(self, method, path, body=None, content_type="application/json", timeout=None):
        conn = _Connection(self.socket, self.timeout if timeout is None else timeout)
        headers = {"Content-Type": content_type} if body is not None else {}
        try:
            conn.request(method, path, body=body, headers=headers)
            response = conn.getresponse()
            data = response.read()
            status = response.status
        except _UNREACHABLE as e:
            raise NotReachable(f"{self.socket}: {type(e).__name__}: {e}") from None
        finally:
            conn.close()
        if status >= 400:
            try:
                answer = json.loads(data)
            except ValueError:
                answer = {"error": f"http-{status}", "reasons": [data.decode("utf-8", "replace")]}
            reasons = answer.get("reasons")
            if reasons is None:
                reasons = [answer[k] for k in ("reason", "operation") if k in answer]
            kind = NotFound if status == 404 else Refused
            raise kind(answer.get("error", f"http-{status}"), reasons, status, answer)
        return data

    def _json(self, method, path, body=None):
        data = self._request(method, path, None if body is None else json.dumps(body).encode())
        return json.loads(data) if data else None

    def build(self):
        """drome's version, whether it holds the seams, the areas it has built, and `agora`, the
        version of the agora binary it starts (FS-823)."""
        return self._json("GET", "/v0/build")

    def hosts(self):
        """The hosts drome runs units on, with what each offers and what is free of it now:
        {"hosts": [{"name", "cpus", "memoryMiB", "gpus": [{"index", "kind", "facts": {"driver",
        "kernel", "vendor", "device"}}], "free": {"cpus", "memoryMiB", "gpus": [<index>...]}}]}.
        A GPU's facts are what drome read of its device at start, each null when the host gives
        none (area 7.6)."""
        return self._json("GET", "/v0/hosts")

    def gpu_probes(self):
        """Every result of a probe of an image on a GPU, newest first (area 7.6): {"probes":
        [{"probe", "image", "backend", "userspace", "command", "facts", "result", "reason", "exit",
        "seconds", "at", "job", "attempt", "output"}]}."""
        return self._json("GET", "/v0/gpu-probes")

    def clear_gpu_probe(self, probe):
        """Clears the result `probe`, the owner's alone, so its pair's next use probes it again
        (area 7.6): {"cleared": <probe>}. Anyone else is refused 403, not-the-owner."""
        return self._json("DELETE", f"/v0/gpu-probes/{quote(probe, safe='')}")

    def apply(self, manifests, dry_run=False):
        """Applies manifests — a list of them, one, or YAML or JSON text — and returns drome's
        answer for each object, admitted, registered, reapplied or refused: {"objects": [...]}. A
        refused object is an answer about that object, not a failure of the call. A Job whose name
        is that of an unfinished job re-applies it, and its object says what changed: "changes".
        With `dry_run`, nothing is applied: each object says what applying it would do."""
        if isinstance(manifests, (str, bytes)):
            body = manifests.encode() if isinstance(manifests, str) else manifests
            if dry_run:
                return self._json("POST", "/v0/apply", {"manifests": body.decode(), "dry_run": True})
            return json.loads(self._request("POST", "/v0/apply", body, "application/yaml"))
        if not isinstance(manifests, (list, tuple)):
            manifests = [manifests]
        manifests = [_plain(m) for m in manifests]
        if dry_run:
            return self._json("POST", "/v0/apply", {"manifests": manifests, "dry_run": True})
        return self._json("POST", "/v0/apply", manifests)

    def object(self, kind, name, version=None, project=None):
        """A registered object as it was registered, the newest version unless `version` names
        one: {"kind", "name", "version", "project", "spec"}, read in `project`, then `shared`, when
        it is given. A Secret's spec holds no value. A Check's also carries "validated", whether it
        declares both its measurements, and "flagged", whether its newest version is flagged. A
        Model's or a Skill's carries "labels", null for none, and "registration": null, or the
        record of the version a job registered, {"job", "node", "call", "digest", "receipt",
        "comparison", "answer"}. NotFound `not-found` for an object not registered.

        The kind "Import" reads what `project`, or the caller's only one, received under `name`
        (area 5.28): {"kind", "name", "project", "version", "digest", "reference", "labels",
        "from", "at"}, "from" holding the reference to the exporting project's record; it is
        never looked for in `shared`."""
        params = {}
        if version is not None:
            params["version"] = int(version)
        if project is not None:
            params["project"] = project
        query = f"?{urlencode(params)}" if params else ""
        return self._json("GET", f"/v0/objects/{quote(kind, safe='')}/{quote(name, safe='')}{query}")

    def objects(self, kind=None, project=None, all=False):
        """What a project holds (area 5.17): {"objects": [{"kind", "name", "project",
        "version"}]}, every object registered in `project`, in `shared` and among drome's built-in
        Checks (project "drome"), each at its newest version, ordered by kind, then name, then
        project; only those of `kind` when it is given. No entry holds a spec. An omitted project
        is the caller's only one. Refused `bad-kind` for a kind that is no manifest kind,
        `project-required` for a caller of several projects naming none, `other-project` for a
        project the caller is no member of.

        It lists what is live (area 5.28): with `all`, an object that was deleted too, its entry
        gaining "deleted", {"at"}. The kind "Project" lists each declared Project the caller is a
        member of, and for the owner each one declared. The kind "Job" is refused `bad-kind`: jobs
        are listed by views(). What the project received from another (area 6.2) is listed as the
        kind "Import", under the name its export declared, at its latest version."""
        params = {k: v for k, v in (("kind", kind), ("project", project)) if v is not None}
        if all:
            params["all"] = "true"
        query = f"?{urlencode(params)}" if params else ""
        return self._json("GET", f"/v0/objects{query}")

    def views(self, kind=None, name=None, schedule=None, since=None, limit=None, all=False, project=None):
        """What runs in a project, which view() reads (area 5.28): {"views": [...], "truncated"}.
        Its Schedules, ordered by name, each {"kind": "Schedule", "name", "project", "version",
        "state"}, with "lastFiring", {"number", "at"}, where it has fired; then its jobs, the last
        admitted first, each {"kind": "Job", "id", "name", "project", "version", "state",
        "admitted"}, with "outcome" where it has one and "schedule", {"name", "firing"}, where a
        schedule's firing admitted it.

        It lists what is live: with `all`, a cancelled Schedule and a job that has its outcome
        too. `kind` keeps "Job" or "Schedule" alone, anything else refused `bad-kind`; `name` the
        entries of that exact name; `schedule` the jobs that Schedule's firings admitted; `since`,
        an RFC 3339 time, the jobs admitted at or after it; `limit` is the most jobs answered, 100
        when omitted and 1,000 at most, "truncated" saying that jobs were left out by it. An
        omitted project is the caller's only one."""
        params = {k: v for k, v in (("kind", kind), ("name", name), ("schedule", schedule), ("since", since),
                                    ("project", project)) if v is not None}
        if limit is not None:
            params["limit"] = int(limit)
        if all:
            params["all"] = "true"
        query = f"?{urlencode(params)}" if params else ""
        return self._json("GET", f"/v0/views{query}")

    def delete(self, kind, name, project=None):
        """Deletes the object `name` of `kind`, the owner's alone (area 5.29): a Model, Tool,
        Check, Policy, Secret, Conversation, Role, Template, Dataset or Schedule. {"kind", "name",
        "project", "version", "at"}: its latest version and the time; a Dataset's also what its
        deletion counted, {"dataset", "generation", "items", "erased", "kept"}; a Conversation's
        also "agora", {"state": "erased", "messages"} or {"state": "not-reached", "endpoint"}.

        Its versions stay readable, marked "deleted", its name is free, and no new job names it; a
        Secret's values, a Conversation's messages, the approvals that stand of it and a started
        Tool's kept state go with it. Refused `not-the-owner` for anyone else; `in-use` while a
        job not finished, a Schedule not cancelled or, for a Policy, a Project names it, and for a
        Schedule that is not cancelled; `built-in` for an object of the project "drome";
        `not-deletable` for a Job and an Import. An omitted project is the caller's only one.

        A Project is deleted, naming no project, once it holds nothing live (FS-981): {"kind",
        "name", "project", "version", "at"}. Refused `in-use`, naming each, while it holds an
        object not deleted, a job not finished, or another Project accepts exports from it;
        `built-in` for "default", "shared" and "drome". Its name then stays taken, and what it
        left, its finished jobs and their results, is the owner's alone to read."""
        query = f"?{urlencode({'project': project})}" if project is not None else ""
        return self._json("DELETE", f"/v0/objects/{quote(kind, safe='')}/{quote(name, safe='')}{query}")

    def move(self, kind, name, project=None):
        """Moves the object `name` of `kind` out of `project`, or the caller's only one, and into
        the project "default", the owner's alone (FS-985): a Model, Tool, Check, Policy, Role,
        Template, Dataset or Conversation. {"kind", "name", "version", "from", "to", "at"}: its
        latest version, where it was, where it is and the time.

        It then reads in "default" at each of its versions, numbered as before, with what it
        held: a Dataset's items, a Conversation's messages, a started Tool's state and each
        approval of it that stood, now for "default". Where it was, each version reads with
        "moved", {"to", "at"}, and its name is free. Refused `not-the-owner` for anyone else;
        `in-use` as a delete is; `built-in` for an object of the project "drome"; `already-there`
        for one of "default"; `not-movable` for a Secret, a Schedule, a Project, a Job and an
        Import; `name-taken` where "default" holds or has held an object of that kind and name."""
        query = f"?{urlencode({'project': project})}" if project is not None else ""
        return self._json("POST", f"/v0/objects/{quote(kind, safe='')}/{quote(name, safe='')}/move{query}")

    def view(self, job=None, schedule=None, show=None, after=None, wait=None, follow=False, node=None, attempt=None, kind=None):
        """One job, or one schedule, as drome reads it (areas 5.11 and 5.12).

        A job's `show` is "all", the default when left out, or one part: "state", "status",
        "result", "report" or "log" (its records after `after`, 0 when left out, with `node`,
        `attempt` and `kind`, each a name or a list of names, only those records (5.24, FS-707), as
        {"records": [...]}). One part answers drome's read of it, and refuses as it does; "all"
        answers {"state", "status", "result", "report", "log"}, each read in that order, a part
        drome refuses holding its refusal's body, {"error", ...}. With `show` "status" and
        `follow`, the status is pushed: an iterator of each message, one per change of a node's
        state, until the job has an outcome or `close()`.

        A schedule's view is its read: its versions, state and firings, those numbered above
        `after` when it is given; with `wait`, seconds, at most 300, drome holds the read until
        such a firing is recorded or the time passes.

        Refused, with `status` 0 and nothing sent to drome: `job-or-schedule` naming neither or
        both, `bad-show` for a show that is no part or any show with a schedule, `bad-follow` for
        `follow` with a show other than "status" or with a schedule, `bad-wait` for `wait` with a
        job."""
        _view_checks(job, schedule, show, wait, follow)
        if schedule is not None:
            query = []
            if after is not None:
                query.append(f"after={int(after)}")
            if wait is not None:
                query.append(f"wait={int(wait)}")
            path = f"/v0/schedules/{quote(schedule, safe='')}" + ("?" + "&".join(query) if query else "")
            timeout = None if wait is None else max(self.timeout or 0, int(wait) + 30)
            return json.loads(self._request("GET", path, timeout=timeout))
        if follow:
            return self._follow(job)
        if show is None or show == "all":
            out = {}
            for part in _PARTS:
                try:
                    out[part] = self._json("GET", _part_path(job, part, after))
                except Refused as e:
                    out[part] = e.body if isinstance(e.body, dict) else {"error": e.error, "reasons": e.reasons}
            return out
        return self._json("GET", _part_path(job, show, after, node, attempt, kind))

    def cancel(self, job=None, schedule=None):
        """Cancels the job, or the schedule, named: exactly one. A job ends `cancelled`; a schedule
        fires no more, for good, and a job it already admitted runs on: {"name", "state":
        "cancelled", "by", "at"}. Refused `job-or-schedule`, with `status` 0 and nothing sent,
        naming neither or both. A job that already has an outcome is refused `finished` by drome,
        and nothing is recorded."""
        if (job is None) == (schedule is None):
            raise _own("job-or-schedule", "cancel names a job or a schedule, exactly one")
        if schedule is not None:
            return self._json("POST", f"/v0/schedules/{quote(schedule, safe='')}/cancel", {})
        return self._json("POST", f"/v0/jobs/{quote(job, safe='')}/cancel", {})

    def _follow(self, job):
        conn = _Connection(self.socket, None)
        try:
            conn.request("GET", f"/v0/jobs/{quote(job, safe='')}/status?follow=1")
            response = conn.getresponse()
        except _UNREACHABLE as e:
            conn.close()
            raise NotReachable(f"{self.socket}: {type(e).__name__}: {e}") from None
        if response.status >= 400:
            data = response.read()
            conn.close()
            try:
                answer = json.loads(data)
            except ValueError:
                answer = {"error": f"http-{response.status}", "reasons": [data.decode("utf-8", "replace")]}
            kind = NotFound if response.status == 404 else Refused
            raise kind(answer.get("error", f"http-{response.status}"), answer.get("reasons"),
                       response.status, answer)
        return _Messages(conn, response)

    def artifact(self, digest, receipt=False):
        """An artifact's bytes, if a client may read it; with `receipt`, the receipt of a delivered
        result instead: what established it, what was not checked, and what stood behind it. An
        artifact that is not a delivered result has none; one private to a principal the caller is
        not allowed is refused. `digest` is the 64 hexadecimal characters, alone or after
        `sha256:` as an answer names an artifact; so it is for `labels` and `lineage`."""
        if receipt:
            return self._json("GET", f"/v0/artifacts/{digest}/receipt")
        return self._request("GET", f"/v0/artifacts/{digest}")

    def detail(self, job, call):
        """The execution detail a call's catalogue entry references."""
        return self._request("GET", f"/v0/jobs/{job}/calls/{call}/detail")

    def rebuild(self, job, call, upstream=None):
        """The model request of `call`, as drome sent it, byte for byte; with `upstream`, for a call
        on Claude Code's wire, the n-th request Anthropic received, its credentials redacted."""
        query = "" if upstream is None else f"?upstream={int(upstream)}"
        return self._request("GET", f"/v0/jobs/{job}/calls/{call}/request{query}")

    def response(self, job, question, response, note=None, as_=None):
        """Responds to a question, `answer()` until area 4.8: an approval, where "allow" allows and
        anything else denies; or any other question, with text, which for a request declaring
        `expects` must be JSON meeting it. `as_`, "owner" or "session", says whose response it is;
        left out, the owner's. The session responds only to a request offered to it. Refused
        "bad-as", "not-current", "answered", "not-an-answerer", "reserved-for-person",
        "not-offered", "response-too-long" or "bad-response"."""
        body = {"response": response}
        if note is not None:
            body["note"] = note
        if as_ is not None:
            body["as"] = as_
        return self._json("POST", f"/v0/jobs/{job}/questions/{question}/response", body)

    def pass_question(self, job, question):
        """The scheduling agent passes a question offered to it, which goes on along its route."""
        return self._json("POST", f"/v0/jobs/{job}/questions/{question}/pass", {})

    def question(self, job, question):
        """A question as its record holds it, with its labels, the offers so far, and where on its
        route it is."""
        return self._json("GET", f"/v0/jobs/{job}/questions/{question}")

    def units(self, job):
        """Every unit drome started for the job: its id, attempt, role, image digest and state."""
        return self._json("GET", f"/v0/jobs/{job}/units")["units"]

    def kill_unit(self, unit):
        """Kills a unit's task, as if it had died."""
        return self._json("POST", f"/v0/units/{unit}/kill", {})

    def start_runners(self, job, count):
        """Starts `count` runners reserved for the next job admitted under the manifest name `job`,
        which claim nothing until released: {"runners": [<ids>]}."""
        return self._json("POST", "/v0/runners", {"job": job, "count": count})

    def release_runners(self, job):
        """Releases the runners reserved for the job `job`, by its id, together: {"released": n}."""
        return self._json("POST", "/v0/runners/release", {"job": job})

    def rederive(self, job, node):
        """Starts one new attempt of a derivation node whose output is published."""
        return self._json("POST", f"/v0/jobs/{job}/nodes/{node}/rederive", {})

    def cancel_node(self, job, node):
        """Cancels a node and every node created below it, stopping their units."""
        return self._json("POST", f"/v0/jobs/{job}/nodes/{node}/cancel", {})

    def import_artifact(self, dataset, data):
        """Imports `data`, bytes or text, as an item of the Dataset `dataset`, labelled as the
        Dataset declares, as the next version of its series: {"digest", "dataset", "version",
        "item"}."""
        body = data.encode() if isinstance(data, str) else bytes(data)
        return json.loads(self._request("POST", f"/v0/datasets/{dataset}/items", body,
                                        "application/octet-stream"))

    def dataset(self, name):
        """A Dataset's series: {"name", "project", "version", "versions": [{"version", "added",
        "by", "at"}...]}, oldest first, version 0 included."""
        return self._json("GET", f"/v0/datasets/{name}")

    def dataset_version(self, name, version):
        """Every item version `version` of a Dataset holds, in order: {"name", "version",
        "items": [{"item", "digest"}...]}."""
        return self._json("GET", f"/v0/datasets/{name}/versions/{version}")

    def dataset_item(self, name, item):
        """Item `item` of a Dataset: {"item", "digest", "labels", "version", "by",
        "supersedes"}, and "erased" if it is."""
        return self._json("GET", f"/v0/datasets/{name}/items/{item}")

    def policy(self, name):
        """A policy's versions, oldest first: {"name", "versions": [{"version", "by", "at",
        "digest"}]}: who registered each, when, and the digest of its spec. NotFound for a policy
        that is not registered."""
        return self._json("GET", f"/v0/policies/{quote(name, safe='')}")

    def role(self, name):
        """A Role as the caller's project reads it, in that project or `shared`: {"name",
        "project", "versions": [{"version", "by", "at", "digest"}]}, oldest first; each digest
        resolves through artifact() to that version's spec. NotFound for a Role neither holds."""
        return self._json("GET", f"/v0/roles/{quote(name, safe='')}")

    def template(self, name):
        """A Template as the caller's project reads it, in that project or `shared`, as role()
        answers for a Role: {"name", "project", "versions": [{"version", "by", "at", "digest"}]},
        oldest first. NotFound for a Template neither holds."""
        return self._json("GET", f"/v0/templates/{quote(name, safe='')}")

    def conversation(self, name):
        """A Conversation of the caller's project, as role() answers for a Role, with "labels", its
        labels as completed, and who is joined to it: {"name", "project", "versions": [{"version",
        "by", "at", "digest"}], "labels", "joined": [{"as", "since"}], "joins": [{"as", "action",
        "surface", "at"}]}, "as" being "owner" or "session" and "action" "join" or "leave".
        NotFound for a Conversation the caller's project does not hold."""
        return self._json("GET", f"/v0/conversations/{quote(name, safe='')}")

    def join(self, name, session=False):
        """Joins the owner to a Conversation, or, with `session`, lets the owner's session in:
        {"conversation", "joined", "changed"}. Refused "owner-only" to anyone but the owner."""
        return self._json("POST", f"/v0/conversations/{quote(name, safe='')}/join", {"session": bool(session)})

    def leave(self, name, session=False):
        """Ends the owner's join of a Conversation, or, with `session`, the session's:
        {"conversation", "joined", "changed"}."""
        return self._json("POST", f"/v0/conversations/{quote(name, safe='')}/leave", {"session": bool(session)})

    def post(self, name, text):
        """Posts `text` to a Conversation as the owner, who must be joined to it: {"seq"}. Refused
        "not-joined", "message-too-long" beyond the spill limit, or "owner-only"."""
        return self._json("POST", f"/v0/conversations/{quote(name, safe='')}/messages", {"text": text})

    def messages(self, name, after=0, wait=None):
        """The messages of a Conversation numbered above `after`, oldest first: {"conversation",
        "labels", "messages": [{"seq", "from", "at", "tag", "text"}]}, "from" being {"job", "node",
        "attempt"} for a member's post and {"as", "by", "surface"} for the owner's or their
        session's, and "tag" the tag a push made now signs it with, without its brackets, such as
        "tm n5" or "owner" (area 4.8); an erased message gives "erased", the erasure, in place of
        its text. With
        `wait`, seconds, at most 300, drome holds the read until a message comes or the time
        passes. Refused 403 to a caller not allowed every principal it is private to; NotFound
        outside its project."""
        path = f"/v0/conversations/{quote(name, safe='')}/messages?after={int(after)}"
        if wait is None:
            return self._json("GET", path)
        timeout = max(self.timeout or 0, int(wait) + 30)
        return json.loads(self._request("GET", f"{path}&wait={int(wait)}", timeout=timeout))

    def requests(self, after=None, wait=None, as_=None):
        """The requests, `inbox()` until area 4.8: the entries of drome's own notification channel,
        for the open questions the caller may respond to, numbered above `after`, oldest first:
        {"pending", "items": [{"seq", "job", "node", "question", "offer", "offeredAt", "deadline",
        "where", "to", "needed", "why", "options", "expects", "failure"}]}, `to` whom the entry is
        offered to, "session", "owner" or "person", `expects` a request's JSON Schema or null, and
        `failure` the failure the question's attempt began after, {"attempt", "class", "reason",
        "checkWrote"}, or null; an entry its question's labels do not allow the caller giving only
        the first nine. `as_` "session" gives the entries offered to the session, "owner" those
        offered to the owner or a person, and None both. With `wait`, seconds, at most 300, drome
        holds the read until an entry comes or the time passes."""
        query = []
        if after is not None:
            query.append(f"after={int(after)}")
        if wait is not None:
            query.append(f"wait={int(wait)}")
        if as_ is not None:
            query.append(f"as={quote(str(as_), safe='')}")
        path = "/v0/requests" + ("?" + "&".join(query) if query else "")
        timeout = None if wait is None else max(self.timeout or 0, int(wait) + 30)
        data = self._request("GET", path, timeout=timeout)
        return json.loads(data)

    def projects(self):
        """Every project: {"projects": [{"name", "version", "implicit"}]}, `default` and `shared`
        with those the owner declared."""
        return self._json("GET", "/v0/projects")

    def project(self, name):
        """A project as drome holds it: {"name", "implicit", "version", "versions": [{"version",
        "by", "at", "digest"}], "spec", "periods": [{"index", "spentUsd", "capUsd"}]}, the current
        period of its budget first and the last ten after it. NotFound for no such project."""
        return self._json("GET", f"/v0/projects/{quote(name, safe='')}")

    def detail_hosts(self, name):
        """The hosts that hold a detail log of the project's calls: {"project", "hosts": [{"host",
        "count"}]}."""
        return self._json("GET", f"/v0/projects/{quote(name, safe='')}/detail-hosts")

    def imports(self, project):
        """What crossed into a project, by name: {"project", "imports": [{"name", "version",
        "versions", "digest"}]}, the latest version of each. NotFound for no such project."""
        return self._json("GET", f"/v0/projects/{quote(project, safe='')}/imports")

    def import_record(self, project, name):
        """Every version of an import, oldest first: {"project", "name", "versions": [{"name",
        "version", "digest", "labels", "from": {"project", "job", "node", "record"}, "at"}]}.
        `record` is a reference to the exporting project's record, which the receiving project
        cannot read. NotFound for an import the project does not hold."""
        return self._json("GET", f"/v0/projects/{quote(project, safe='')}/imports/{quote(name, safe='')}")

    def approve(self, kind, name, version=None, project=None):
        """A person's approval of one version of an object.

        Kind "Tool" or "Model": the owner's approval of a version marked as from outside the trust
        boundary, and kind "Conversation": of one whose agora is outside the owner's custody
        (FS-835), for one project: {"kind", "name", "version", "project", "digest", "by", "at"}. An
        omitted version is the latest the project reads, an omitted project the caller's only one
        (Refused 422 `project-required` for a caller of several). Refused 403 for anyone but the
        owner.

        Kind "Schedule": a person's approval of a schedule's version, which a schedule its agent
        declared needs before it fires (FS-295): {"name", "version", "digest", "by", "at"}, an
        omitted version being the latest. A schedule's project is its own: `project` with it is
        refused `bad-project`, with `status` 0 and nothing sent."""
        if kind == "Schedule":
            if project is not None:
                raise _own("bad-project", "approve of a Schedule takes no project: a schedule's project is its own")
            body = {} if version is None else {"version": int(version)}
            return self._json("POST", f"/v0/schedules/{quote(name, safe='')}/approve", body)
        body = {"kind": kind, "name": name}
        if version is not None:
            body["version"] = version
        if project is not None:
            body["project"] = project
        return self._json("POST", "/v0/outside-approvals", body)

    def withdraw(self, kind, name, version=None, project=None):
        """Takes an approval back, the owner's alone (area 5.30): the opposite of approve(), with
        its arguments. {"kind", "name", "version", "project", "digest", "by", "at"}: the version,
        its digest, who withdrew it and when. Refused `not-the-owner` for anyone else, and
        `not-approved` where no approval of that version stands.

        Kind "Tool", "Model" or "Conversation": what is outside is used no more, at once, by a job
        that runs as by a new one, until it is approved again. Kind "Schedule": the schedule fires
        as one whose version was never approved does; `project` with it is refused `bad-project`,
        with `status` 0 and nothing sent."""
        if kind == "Schedule":
            if project is not None:
                raise _own("bad-project", "withdraw of a Schedule takes no project: a schedule's project is its own")
            body = {} if version is None else {"version": int(version)}
            return self._json("POST", f"/v0/schedules/{quote(name, safe='')}/withdraw", body)
        body = {"kind": kind, "name": name}
        if version is not None:
            body["version"] = version
        if project is not None:
            body["project"] = project
        return self._json("POST", "/v0/outside-approvals/withdraw", body)

    def approvals(self, all=False):
        """The approvals that stand, oldest first: {"approvals": [...]}, each outside Tool's,
        Model's or Conversation's as approve() answered it, and each schedule's {"kind":
        "Schedule", "name", "version", "digest", "project", "by", "at"}. With `all`, those ended
        too, each with "ended", {"at", "by", "why"}, `why` being "withdrawn" or "deleted"."""
        return self._json("GET", "/v0/approvals?all=true" if all else "/v0/approvals")

    def skills(self):
        """Every client skill drome serves (area 5.10), in the shape of SEP-2640's `skills/list`:
        {"skills": [{"uri": "skill://<name>/SKILL.md", "frontmatter", "resources": [{"uri",
        "digest", "size"}]}]}."""
        return self._json("GET", "/v0/skills")

    def skill_file(self, name, path):
        """A client skill's file, as bytes. NotFound `unknown-skill` for a skill drome does not
        hold, NotFound for a path its entry does not list."""
        segments = "/".join(quote(s, safe="") for s in path.split("/"))
        return self._request("GET", f"/v0/skills/{quote(name, safe='')}/{segments}")

    def install(self, endpoint=None, image=None, command=None, name=None, project=None, credential=None,
                outside=False, spec=None, keep=False, stateMiB=None):
        """Installs a tool, the owner's alone (area 11.3): its server at `endpoint`
        ("mcp://host:port/path"), or started from `image` with `command`, a list. drome reads the
        tool's template, drome://tool.yaml, and its skills from it and applies a Tool of its calls
        as the next version of `name`, the template's when none is given; `credential` names a
        Secret sent as a bearer token, `outside` marks a server anyone else runs, `spec` holds the
        server's part alone, `keep` and `stateMiB` a started server's. {"tool", "project",
        "version", "calls": [{"name", "class", "riskClass"}], "skills": [<name>]}. Refused
        `not-the-owner`, `template-not-read`, `not-the-servers`, `server-named-twice`,
        `skill-not-read`, `skill-name-taken`, or as an apply of the Tool is."""
        body = {"endpoint": endpoint, "image": image, "command": list(command) if command is not None else None,
                "name": name, "project": project, "credential": credential, "spec": spec, "stateMiB": stateMiB}
        body = {k: v for k, v in body.items() if v is not None}
        if outside:
            body["outside"] = True
        if keep:
            body["keep"] = True
        return self._json("POST", "/v0/install", body)

    def calls(self, project=None, made=False):
        """The calls the caller may make of the server Tools of `project` (area 11.5): {"calls":
        [{"call": "<tool>.<call>", "tool", "version", "class", "riskClass", "outside",
        "description", "parameters"}]}. With `made`, the project's direct calls, the newest first:
        {"calls": [{"id", "caller", "call", "tool", "version", "at", "ended", "outcome"}]}."""
        params = {}
        if project is not None:
            params["project"] = project
        if made:
            params["made"] = "true"
        query = f"?{urlencode(params)}" if params else ""
        return self._json("GET", f"/v0/calls{query}")

    def call(self, reference=None, arguments=None, project=None, id=None, cancel=False):
        """Makes one call of a server Tool's call, `reference` "<tool>.<call>", with `arguments`,
        an empty object when None (area 11.5): {"id", "tool", "version", "outcome", "result":
        {"text", "structuredContent", "isError"}, "labels"}. A long call is answered at once with
        its "id" and the outcome "working"; with `id` alone, it is read by that id, and with
        `cancel` cancelled. Refused `unknown-call`, `not-a-server-tool`, `not-granted`,
        `not-approved`, `tool-changed` or `artifact-not-readable`, the server sent nothing."""
        if id is not None:
            if cancel:
                return self._json("DELETE", f"/v0/calls/{quote(str(id), safe='')}")
            return self._json("GET", f"/v0/calls/{quote(str(id), safe='')}")
        body = {"call": reference, "arguments": {} if arguments is None else arguments}
        if project is not None:
            body["project"] = project
        return self._json("POST", "/v0/call", body)

    def endpoint_models(self, url, credential=None, project=None):
        """What a model server serves, asked from drome's host: {"models": [{"id"}], "body": the
        server's JSON}. `credential` names a Secret of `project` (by default the caller's only
        one), sent as a bearer token. Refused for anyone but the owner, `not-the-owner`; 502
        `endpoint-unreachable`, `endpoint-status` or `endpoint-not-a-list` when the server gives
        no list."""
        body = {"url": url}
        if credential is not None:
            body["credential"] = credential
        if project is not None:
            body["project"] = project
        return self._json("POST", "/v0/endpoint-models", body)

    def set_secret(self, name, value, project=None):
        """Registers the Secret's next version with `value`: {"name", "version", "project"}, never
        the value. Refused 422 `empty-secret` for an empty value."""
        body = {"name": name, "value": value}
        if project is not None:
            body["project"] = project
        return self._json("POST", "/v0/secrets", body)

    def fire(self, name):
        """Fires a schedule's manual trigger now, as a person of its project: the firing it made.
        A schedule's read, {"name", "versions", "state", "cancelled", "approved", "firstAdmitted",
        "firings"}, is view(schedule=name)."""
        return self._json("POST", f"/v0/schedules/{quote(name, safe='')}/fire", {})

    def _suspension(self, op, job, schedule, deadline_seconds):
        """`suspend` or `resume` of a job or a schedule, exactly one (area 5.14): refused, with
        `status` 0 and nothing sent, `job-or-schedule` naming neither or both, then
        `bad-deadline` for a deadline with a schedule, or one that is not an integer of at least
        1."""
        if (job is None) == (schedule is None):
            raise _own("job-or-schedule", f"{op} names a job or a schedule, exactly one")
        if schedule is not None:
            if deadline_seconds is not None:
                raise _own("bad-deadline", f"{op} of a schedule takes no deadline: a deadline is a job's")
            return self._json("POST", f"/v0/schedules/{quote(schedule, safe='')}/{op}", {})
        body = {}
        if deadline_seconds is not None:
            if isinstance(deadline_seconds, bool) or not isinstance(deadline_seconds, int) or deadline_seconds < 1:
                raise _own("bad-deadline", f"deadline_seconds is an integer of at least 1, not {deadline_seconds!r}")
            body = {"deadlineSeconds": deadline_seconds}
        return self._json("POST", f"/v0/jobs/{quote(job, safe='')}/{op}", body)

    def suspend(self, job=None, schedule=None, deadline_seconds=None):
        """Suspends the job, or the schedule, named: exactly one.

        A suspended job starts no attempt until it is resumed: what runs finishes, its questions
        stay open and expire, and its deadline runs on, unless `deadline_seconds` sets a new one,
        that many seconds from now. Answers {"job", "state": "suspended", "changed", "deadline"},
        `changed` false for a job already suspended. A job that has ended is refused `finished`.

        A suspended schedule fires no job: a firing due while it is suspended is skipped. It takes
        no deadline."""
        return self._suspension("suspend", job, schedule, deadline_seconds)

    def resume(self, job=None, schedule=None, deadline_seconds=None):
        """Resumes the job, or the schedule, named: exactly one. A resumed job starts what its
        suspension kept waiting; `deadline_seconds` sets a new deadline, that many seconds from
        now. Answers {"job", "state": "running", "changed", "deadline"}. A resumed schedule fires
        at its next due time."""
        return self._suspension("resume", job, schedule, deadline_seconds)

    def labels(self, digest):
        """An artifact's labels: {"confidentiality": {"level", "principal"}, "use", "integrity"}."""
        return self._json("GET", f"/v0/artifacts/{digest}/labels")

    def lineage(self, digest):
        """What published an artifact, read from the log: {"artifact", "job", "node", "attempt",
        "reads", "candidates", "supersedes"}. For a fuse's output, "candidates" says why each
        candidate it did not emit lost; for a replacement, "supersedes" what it replaced and why."""
        return self._json("GET", f"/v0/artifacts/{digest}/lineage")

    def erase(self, principal):
        """Erases a principal's payloads, the owner's alone: the erasure, {"id", "principal", "by",
        "at", "reached": {"artifacts", "detail"}, "notReached": [{"host", "entries"}]}. What it
        removed then resolves to it: artifact() and detail() are refused 410, with "erased"."""
        return self._json("POST", "/v0/erasures", {"principal": principal})

    def erasure(self, id):
        """One erasure, as erase() answered it, with what it has yet to reach."""
        return self._json("GET", f"/v0/erasures/{quote(str(id), safe='')}")

    def erasures(self):
        """Every erasure, oldest first: {"erasures": [...]}."""
        return self._json("GET", "/v0/erasures")

    def registrations(self, kind=None, name=None):
        """Every version of a Model or a Skill a job registered, oldest first, or those of one
        object: {"registrations": [{"kind", "name", "version", "project", "job", "node", "call",
        "digest", "receipt", "comparison", "answer", "at"}]}."""
        query = []
        if kind is not None:
            query.append(f"kind={quote(kind, safe='')}")
        if name is not None:
            query.append(f"name={quote(name, safe='')}")
        return self._json("GET", "/v0/registrations" + ("?" + "&".join(query) if query else ""))

    def releases(self, principal):
        """Every delivered result derived from a principal's data: {"principal", "releases":
        [{"digest", "job", "at", "labels", "erased"}]}."""
        return self._json("GET", f"/v0/releases?principal={quote(principal, safe='')}")


class _Seams:
    """The seams, under /v0/seams/. A release build refuses every one (FS-341)."""

    def __init__(self, client):
        self._client = client

    def crash_point(self, job, node, target=None, point=None, nth=1, after_chunks=None,
                    publication_step=None, unpack=False, hold=False):
        """Stops drome at `point`, P1 to P4, of the `nth` call of `node` to `target`; or, with
        `publication_step`, just after that step, 1 to 3, of publishing `node`'s output; or, with
        `unpack`, during the unpack of `node`'s image for its unit, once its first layer's
        extraction is written and before it is committed (FS-560). With `unpack` and `hold`,
        drome does not exit: that unpack stays where it is, its extraction uncommitted and drome
        alive and serving, until drome is stopped (FS-865). Test build only."""
        if unpack:
            body = {"job": job, "node": node, "unpack": True}
            if hold:
                body["hold"] = True
        elif publication_step is not None:
            body = {"job": job, "node": node, "publication_step": publication_step}
        else:
            body = {"job": job, "node": node, "target": target, "point": point, "nth": nth}
            if after_chunks is not None:
                body["after_chunks"] = after_chunks
        return self._client._json("POST", "/v0/seams/crash-point", body)

    def refuse_appends(self, job):
        return self._client._json("POST", "/v0/seams/refuse-appends", {"job": job})

    def runtime_profile(self, without):
        """Starts every unit from now on without one isolation feature: user-namespace, seccomp,
        read-only-root or limits."""
        return self._client._json("POST", "/v0/seams/runtime-profile", {"without": without})

    def unit_start_fails(self, count=1):
        """The next `count` units drome starts fail to start, as if the runtime had refused
        them."""
        return self._client._json("POST", "/v0/seams/unit-start", {"count": count})

    def delay_cleanup(self, seconds):
        """From now on, each attempt's clean-up, which removes its units and deletes
        `attempts/<attempt>` and `sandboxes/<attempt>`, waits `seconds` before it does anything.
        Test build only."""
        return self._client._json("POST", "/v0/seams/delay-cleanup", {"seconds": seconds})

    def delay_removal(self, seconds):
        """From now on, each removal of a unit, once begun, waits `seconds` before it asks
        containerd for anything. Test build only."""
        return self._client._json("POST", "/v0/seams/delay-removal", {"seconds": seconds})

    def task_delete_fails(self, count, when):
        """From now on, the first `count` deletions drome asks of each unit's task fail with
        containerd's `ttrpc: closed`: `when` "before", without containerd being asked; "after",
        once containerd has deleted the task. Test build only."""
        return self._client._json("POST", "/v0/seams/task-delete-fails", {"count": count, "when": when})

    def hold_check(self, job, node, release=False):
        """Holds the checking of `node`'s next output after publication step 1, until called
        again with `release`."""
        return self._client._json("POST", "/v0/seams/hold-check",
                                  {"job": job, "node": node, "release": bool(release)})

    def hold_attempt(self, job, node, branch=None, release=False):
        """Holds `node`'s attempts at their output, or only those of `branch`, running, with
        nothing stored, until called again with `release`."""
        body = {"job": job, "node": node, "release": bool(release)}
        if branch is not None:
            body["branch"] = branch
        return self._client._json("POST", "/v0/seams/hold-attempt", body)

    def hold_request(self, job, node, n, release=False):
        """Holds `node`'s running attempt before its `n`th step request is assembled, until called
        again with `release`: nothing is pushed, counted or sent meanwhile. `job` is the job's
        manifest name, so the hold may be armed before the job is applied."""
        return self._client._json("POST", "/v0/seams/hold-request",
                                  {"job": job, "node": node, "n": int(n), "release": bool(release)})

    def hold_unit(self, job, node, check, release=False):
        """Holds the unit that runs `check` on `node`'s next output between the creation of its
        task and its start, until called again with `release` or drome stops. `job` is the job's
        manifest name, so the hold may be armed before the job is applied."""
        return self._client._json("POST", "/v0/seams/hold-unit",
                                  {"job": job, "node": node, "check": check, "release": bool(release)})

    def hold_acceptance(self, job, release=False):
        """Holds the acceptance decision of every job of the manifest name `job`: its result node
        publishes, and nothing is checked, recorded or discharged, until called again with
        `release`. The hold is kept across restarts of drome."""
        return self._client._json("POST", "/v0/seams/hold-acceptance",
                                  {"job": job, "release": bool(release)})

    def stop_renewals(self, job, node, resume=False):
        """Stops the renewals of the claim on `node`'s current attempt, as if its runner were lost;
        with `resume`, that runner renews at once: {"renewal": "renewed"} or {"renewal": "refused",
        "error": ...}."""
        return self._client._json("POST", "/v0/seams/stop-renewals",
                                  {"job": job, "node": node, "resume": bool(resume)})

    def host_unavailable(self, host, unavailable=True):
        """Makes `host` unavailable to drome, which can neither read nor delete the detail it
        holds; with `unavailable=False`, available again, when what an erasure left on it is
        swept."""
        return self._client._json("POST", "/v0/seams/host-unavailable",
                                  {"host": host, "unavailable": bool(unavailable)})

    def host_oom_kill(self, unit):
        """Kills the first process of the running unit `unit`, and has drome read that unit's
        memory.events as `oom 0`, `oom_kill 1`: a kill by the kernel when the host ran out of
        memory, the unit under its own limit (area 7.11)."""
        return self._client._json("POST", "/v0/seams/host-oom-kill", {"unit": unit})

    def unit_memory(self, unit, reading):
        """Has drome read the cgroup of the running unit `unit` as `reading` from now on (area 7.13):
        "at-limit", what the kernel cannot take back equal to its limit and `max` one higher at
        each reading; "file-cache", at its limit with half of it file cache and `max` one higher at
        each reading; None, the cgroup as it is."""
        return self._client._json("POST", "/v0/seams/unit-memory", {"unit": unit, "reading": reading})

    def claude_code_upstream(self, base_url):
        """Puts `base_url` in place of Anthropic for Claude Code's wire, for this drome: requests
        through the pass-through go there, and a let-through tunnel goes to its host and port."""
        return self._client._json("POST", "/v0/seams/claude-code-upstream", {"baseUrl": base_url})

    def redeliver(self, job, call):
        """Hands the settled call `call` of drome_append in `job` to drome again, under the same
        call id, as a second delivery would: answers its settlement's result, {"dataset",
        "version", "items"}."""
        return self._client._json("POST", "/v0/seams/redeliver", {"job": job, "call": call})

    def set_clock(self, advance):
        """Moves drome's durable clock by `advance` seconds: forward, or back with a negative
        advance, as a host's clock steps back, when drome's time holds until the clock passes it
        again (FS-562). Records' times, backoff, deadlines and leases run on it."""
        return self._client._json("POST", "/v0/seams/set-clock", {"advance": advance})

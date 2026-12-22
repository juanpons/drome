# SPDX-License-Identifier: Apache-2.0
"""The Python client `drome`, the only way the tests reach drome (ARCHITECTURE.md, "The Python
client"). Every failure it raises becomes an AssertionError, so a scenario fails for what drome
did, or for drome not being there, and never errors in the steps' own code."""
import json

from doubles.common import plain
from support import renamed

NOT_IMPORTABLE = 'not implemented: the client "drome" cannot be imported'


def module():
    try:
        import drome
    except Exception as e:  # noqa: BLE001 - any failure to import is the same failure
        raise AssertionError(f"{NOT_IMPORTABLE} ({type(e).__name__}: {e})") from None
    return drome


def reasons(e):
    for attr in ("reasons", "reason", "args"):
        v = getattr(e, attr, None)
        if v:
            return plain(v)
    return str(e)


class Api:
    """drome.Client over one socket, its answers as plain data and its failures as assertions."""

    def __init__(self, socket):
        self.drome = module()
        self.raw = self.drome.Client(socket=socket)

    def _call(self, what, fn, *args, _plain=True, **kwargs):
        try:
            out = fn(*args, **kwargs)
            return plain(out) if _plain else out
        except self.drome.NotReachable as e:
            raise AssertionError(f"drome not reachable: {what}: {e}") from None
        except self.drome.Refused as e:
            raise AssertionError(f"drome refused {what}: {reasons(e)}") from None
        except AssertionError:
            raise
        except Exception as e:  # noqa: BLE001 - the client is under test too
            raise AssertionError(f"client {what} raised {type(e).__name__}: {e}") from None

    def __getattr__(self, name):
        fn = getattr(self.raw, name, None)
        if fn is None:
            raise AssertionError(f"not implemented: the client has no {name}()")
        return lambda *a, **kw: self._call(f"{name}()", fn, *a, **kw)

    def answer(self, *args, **kwargs):
        """answer() as the closed areas call it: response() once the client has it (area 4.8)."""
        return self.__getattr__(renamed.client_method("answer", lambda n: hasattr(self.raw, n)))(*args, **kwargs)

    def inbox(self, *args, **kwargs):
        """inbox() as the closed areas call it: requests() once the client has it (area 4.8)."""
        return self.__getattr__(renamed.client_method("inbox", lambda n: hasattr(self.raw, n)))(*args, **kwargs)

    def seam(self, name, *args, **kwargs):
        fn = getattr(getattr(self.raw, "seams", None), name, None)
        if fn is None:
            raise AssertionError(f"not implemented: the client has no seams.{name}()")
        return self._call(f"seams.{name}()", fn, *args, **kwargs)

    def absent(self):
        """The client's answers that mean drome read nothing: its refusal, which is how the API
        answers an error, a missing artifact included (ARCHITECTURE.md, "Shape"), and a
        not-found of its own if the client has one. Nothing else is an absence."""
        return tuple(c for c in (self.drome.Refused, getattr(self.drome, "NotFound", None)) if c)

    def artifact_or_none(self, digest):
        """The artifact's bytes, or None if drome refuses it or finds none. Any other failure —
        unreachable, or the client breaking — fails the step, as _call does, so that a broken
        client never passes for a store that serves nothing."""
        absent = self.absent()
        try:
            data = self.raw.artifact(digest)
        except self.drome.NotReachable as e:
            raise AssertionError(f"drome not reachable: artifact({digest}): {e}") from None
        except absent:
            return None
        except Exception as e:  # noqa: BLE001 - the client is under test too
            raise AssertionError(f"client artifact({digest}) raised {type(e).__name__}: {e}") from None
        # Whatever came back was read, even nothing: FS-8 wants a refusal or a not-found.
        if data is None:
            raise AssertionError(f"client artifact({digest}) returned None, neither bytes nor "
                                 "a refusal")
        return data.encode() if isinstance(data, str) else bytes(data)

    def resolution(self, digest):
        """What resolving the artifact answers: {"data": bytes} when it resolves; otherwise
        {"status", "error", "body"} from drome's refusal, such as 410 `dropped` with the retention
        record under "retention" (ARCHITECTURE.md, "Retention"). Anything else fails the step,
        as artifact_or_none does."""
        absent = self.absent()
        try:
            data = self.raw.artifact(digest)
        except self.drome.NotReachable as e:
            raise AssertionError(f"drome not reachable: artifact({digest}): {e}") from None
        except absent as e:
            body = plain(getattr(e, "body", None))
            return {"status": getattr(e, "status", None), "error": getattr(e, "error", None),
                    "body": body if isinstance(body, dict) else {}}
        except Exception as e:  # noqa: BLE001 - the client is under test too
            raise AssertionError(f"client artifact({digest}) raised {type(e).__name__}: {e}") from None
        if data is None:
            raise AssertionError(f"client artifact({digest}) returned None, neither bytes nor "
                                 "a refusal")
        return {"data": data.encode() if isinstance(data, str) else bytes(data)}

    def detail_resolution(self, job, call):
        """What fetching the call's detail answers: {"data": bytes}, or {"status", "error",
        "body"} from drome's refusal, such as 410 with the erasure under "erased" (ARCHITECTURE.md,
        "drome's API, from area 6.5"). Anything else fails the step, as resolution() does."""
        absent = self.absent()
        try:
            data = self.raw.detail(job, call)
        except self.drome.NotReachable as e:
            raise AssertionError(f"drome not reachable: detail({job}, {call}): {e}") from None
        except absent as e:
            body = plain(getattr(e, "body", None))
            return {"status": getattr(e, "status", None), "error": getattr(e, "error", None),
                    "body": body if isinstance(body, dict) else {}}
        except Exception as e:  # noqa: BLE001 - the client is under test too
            raise AssertionError(f"client detail({job}, {call}) raised {type(e).__name__}: {e}") from None
        if data is None:
            raise AssertionError(f"client detail({job}, {call}) returned None, neither bytes nor "
                                 "a refusal")
        if isinstance(data, (dict, list)):
            data = json.dumps(data)
        return {"data": data.encode() if isinstance(data, str) else bytes(data)}

    def detail(self, job, call):
        data = self._call(f"detail({job}, {call})", self.raw.detail, job, call, _plain=False)
        return data.encode() if isinstance(data, str) else bytes(data)

    def artifact(self, digest, receipt=False):
        """The artifact's bytes; with `receipt`, its receipt (area 5.11: `artifact(digest,
        receipt=True)` is how every surface reads a receipt), as plain data."""
        if receipt:
            got = self._call(f"artifact({digest}, receipt=True)", self.raw.artifact, digest,
                             receipt=True)
            if isinstance(got, (bytes, str)):
                try:
                    got = json.loads(got)
                except ValueError:
                    raise AssertionError(f"client artifact({digest}, receipt=True) gave {got[:200]!r}, "
                                         "not the receipt's JSON") from None
            return got
        data = self._call(f"artifact({digest})", self.raw.artifact, digest, _plain=False)
        return data.encode() if isinstance(data, str) else bytes(data)

    def rebuild(self, job, call, upstream=None):
        """The model request of `call`, as drome rebuilds it (ARCHITECTURE.md, "Rebuilding a
        request"), as bytes; with `upstream`, the n-th request Anthropic received for a call on
        Claude Code's wire (area 1.11), its credentials redacted."""
        fn = getattr(self.raw, "rebuild", None)
        if fn is None:
            raise AssertionError("not implemented: the client has no rebuild()")
        if upstream is None:
            data = self._call(f"rebuild({job}, {call})", fn, job, call, _plain=False)
        else:
            data = self._call(f"rebuild({job}, {call}, upstream={upstream})", fn, job, call,
                              upstream=upstream, _plain=False)
        if isinstance(data, str):
            data = data.encode()
        if not isinstance(data, (bytes, bytearray)):
            raise AssertionError(f"client rebuild({job}, {call}) returned {type(data).__name__}, "
                                 "not the request's bytes")
        return bytes(data)

# SPDX-License-Identifier: Apache-2.0
"""drome's Python client (ARCHITECTURE.md, "The Python client").

- `drome.manifests`: the objects of SCHEMA.yaml as classes, generated from it by
  code/python/gen_manifests.py.
- `drome.Client`: drome's API over its Unix socket. It validates and defaults nothing (FS-244):
  drome's refusal is raised as `drome.Refused`, with drome's reasons, and a socket nobody
  answers as `drome.NotReachable`.
"""
from . import manifests
from .client import Client, NotFound, NotReachable, Refused

__all__ = ["Client", "NotFound", "NotReachable", "Refused", "manifests"]

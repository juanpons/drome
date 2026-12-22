# SPDX-License-Identifier: Apache-2.0
"""Test doubles for the behaviour tests: separate programs drome calls like any other.

- probe.py: probe-reads and probe-acts, MCP Streamable HTTP tools that record every invocation.
- tm.py: the test model, an OpenAI-compatible chat completions server streaming scripted chunks.
- sandbox.py: probe-sandbox's image, and the containerd events its invocations are counted from.
- tap.py: a Unix socket in front of drome's API socket that records the exchanges that pass.
- registry.py: an OCI registry on plain HTTP serving an image that is in no containerd (area 5.2).
- connect_log.c, connections.py: the capture of drome's outbound connections (area 5.2).
- anthropic.py: the fake Anthropic API of area 1.11, answering /v1/messages as scripted.
- fake_claude.py: the fake `claude` of area 1.11, run by drome's gateway, driven by files.
- control.py: starting a double and speaking to its control interface, for the steps.

Each is on the standard library alone. test_doubles.py shows each working on its own:

    python -m unittest discover -s test/doubles -t test
"""

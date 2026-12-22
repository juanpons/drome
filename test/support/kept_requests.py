# SPDX-License-Identifier: Apache-2.0
"""What a scenario's test tool servers (doubles/toolserver.py) received, kept once it has ended.

Only where DROME_TEST_KEEP_REQUESTS is set, so that CI's runs keep what they always kept: beside
drome's log of the scenario, under reports/drome/, its name ending `.requests.json` in place of
`.log`. It holds, by each server's name among the scenario's doubles, its requests in order as
control `received` gives them, or {"error"} for a server the scenario had stopped itself. A
scenario with no test tool server leaves no file. Nothing here can fail a scenario.
"""
import json
import os

KEEP = "DROME_TEST_KEEP_REQUESTS"


def keep(doubles, folder, log_name):
    """Writes them as `folder`'s file for the scenario whose log is `log_name`; its path, or None."""
    if not os.environ.get(KEEP):
        return None
    try:
        got = {}
        for name, d in doubles.items():
            if not hasattr(d, "artifacts"):   # control.toolserver() alone gives it
                continue
            try:
                got[name] = d.received()
            except Exception as e:  # noqa: BLE001 - a server the scenario stopped
                got[name] = {"error": f"{type(e).__name__}: {e}"}
        if not got:
            return None
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (log_name.removesuffix(".log") + ".requests.json")
        path.write_text(json.dumps(got, indent=1), encoding="utf-8", newline="\n")
        return path
    except Exception as e:  # noqa: BLE001 - evidence only
        print(f"the test tool servers' requests could not be kept: {type(e).__name__}: {e}")
        return None

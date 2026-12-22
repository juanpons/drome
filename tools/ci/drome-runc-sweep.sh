#!/bin/sh
# SPDX-License-Identifier: Apache-2.0
# drome-runc-sweep — stop the units drome created and never started, which containerd no longer
# lists (issue #134). Each leaves a `runc init` holding a kernel key of the units' user; at 200
# (`kernel.keys.maxkeys`) no unit can start. linux.yaml's clean-up steps call it, as root through
# one sudoers line, only while no drome runs on the machine, so every `runc init` is a leftover.
#
# Install on each test machine (drome-ci, drome-ci-2), as root:
#   install -o root -g root -m 0755 tools/ci/drome-runc-sweep.sh /usr/local/sbin/drome-runc-sweep
#   echo 'runner ALL=(root) NOPASSWD: /usr/local/sbin/drome-runc-sweep' > /etc/sudoers.d/drome-runc-sweep
#   chmod 0440 /etc/sudoers.d/drome-runc-sweep && visudo -cf /etc/sudoers.d/drome-runc-sweep
set -u

if pgrep -f 'drome serve' >/dev/null; then
    echo "a drome is running; nothing swept"
    exit 0
fi

before=$(pgrep -c -f '^runc init' || true)
for p in $(pgrep -f '^runc init'); do
    parent=$(ps -o ppid= -p "$p" | tr -d ' ')
    kill -9 "$p" 2>/dev/null || true
    # Its shim, if it still has one, serves only that unit.
    case "$(ps -o args= -p "$parent" 2>/dev/null)" in
        *containerd-shim-runc-v2*'-namespace drome '*) kill "$parent" 2>/dev/null || true ;;
    esac
done
sleep 1
# A shim left with no runc init under it, serving a task containerd no longer lists.
listed=" $(ctr -n drome tasks ls -q 2>/dev/null | tr '\n' ' ') "
for p in $(pgrep -f 'containerd-shim-runc-v2 -namespace drome '); do
    id=$(ps -o args= -p "$p" | sed -n 's/.* -id \([^ ]*\).*/\1/p')
    case "$listed" in *" $id "*) ;; *) kill "$p" 2>/dev/null || true ;; esac
done
# containerd's own record of a task whose process is gone.
for t in $(ctr -n drome tasks ls -q 2>/dev/null); do
    ctr -n drome tasks delete -f "$t" >/dev/null 2>&1 || true
done
echo "runc init: $before before, $(pgrep -c -f '^runc init' || true) after"

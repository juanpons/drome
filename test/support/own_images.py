# SPDX-License-Identifier: Apache-2.0
"""Images made under a tag of the scenario's own, removed when it ends (issue #365, batch fixes-21).

Section 11's tool images (support/plugins.py, `tool_image`, whose options always carry the
scenario's mark) and the `program` images holding a marker of the scenario's own (steps/jobs.py)
get a tag no later scenario asks for, so each is removed from containerd's namespace `drome` once
its scenario's drome has stopped, as the GPU probes' and the kept tools' own names are. The images
every scenario reuses are left: the plain `program` image, `gpu-labelled`, `probe-sandbox` and the
tool images of fixed options. Their content is left to containerd's garbage collection, as
images.remove says.
"""
from doubles import images


class Removal:
    """Stopped with the World's listeners, after its drome."""

    def __init__(self):
        self.names = []

    def stop(self):
        for name in self.names:
            try:
                images.remove(name)
            except Exception:  # noqa: BLE001 - hygiene only
                pass


def remove_at_end(w, name):
    """Notes `name`, an image of the scenario's own, for removal when the scenario ends."""
    removal = getattr(w, "own_images", None)
    if removal is None:
        removal = w.own_images = Removal()
        w.listeners.append(removal)
    if name not in removal.names:
        removal.names.append(name)
    return name

# Example 17: UC1's OpenWrt image in a VM sandbox, with KVM

Area 1.15's closing run (OPEN.md, OQ-64): homelab boots UC1's stock OpenWrt 25.12.6 image in drome's
VM sandbox with `/dev/kvm`, at its fixed address 192.168.1.1, and a model reads its LAN address over
the VM's ssh. CI cannot show this: neither CI machine has KVM, so CI emulates. The first run
(2026-11-11) found QEMU emulating, since a unit could not open the host's `/dev/kvm`; after FS-682
and FS-683, the second (2026-11-12) ran with KVM.

- `dataset.yaml`: `uc1-vm-images`, public and trusted, holding the image as one item. The image is
  `openwrt-25.12.6-x86-64-generic-ext4-combined.img`, gunzipped from the release's `.img.gz`, whose
  SHA-256 matches the release's `sha256sums`; on homelab in `~/uc1/vm/`. Import it with
  `drome dataset import uc1-vm-images <that file>`.
- `tool.yaml`: `uc1-vm`, a VM sandbox on that item's digest, `kvm: true`, `address: 192.168.1.1`,
  port 22, root with no key (the stock image's root has no password).
- `job.yaml`: one agent node on `qwen35-4b-homelab` granted `uc1-vm`, which boots the VM and runs
  `uci get network.lan.ipaddr`, under the Policy `uc1`.

Runs are noted in `runs/`.

# SPDX-License-Identifier: Apache-2.0
"""The Arc check's training (ARCHITECTURE.md, "drome's API, from area 7.4", "The device"): what
arc_probe.py's program node runs inside its unit, on homelab, given 1 GPU of the kind `arc`.

It trains FS-551's training as academia would, before academia exists: tiny-llama, LoRA of rank 8
on the attention projections through PEFT, 20 steps at a learning rate of 0.01 and seed 7, on 8
training examples laid out by the chat template, in bf16 on `xpu:0`; then merges the adapter. It
hands over, as its output, a JSON object saying what it saw and did: the unit's resources.json
and DROME_GPUS, torch's version, whether the XPU backend sees a device and its name, the device
trained on, the loss at the first and last step, whether the merge changed the base's weights,
and the seconds it took; or, if anything failed, the error. It always hands something over, so
the run says why.

It speaks the unit protocol alone, with the standard library: POST /v1/output on the unit's
socket, with the attempt's token.
"""
import http.client
import json
import os
import socket
import time
import traceback

SOCKET, TOKEN = "/run/drome/drome.sock", "/run/drome/token"
MODEL = "/opt/probe/tiny-llama"
STEPS, RANK, LR, SEED = 20, 8, 0.01, 7
COLOURS = ["red", "blue", "green", "yellow", "white", "black", "brown", "grey"]


class Unix(http.client.HTTPConnection):
    def __init__(self):
        super().__init__("drome", timeout=120)

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.sock.connect(SOCKET)


def output(doc):
    if not os.path.exists(SOCKET):  # run outside drome (arc_probe.py direct): printed only
        return
    token = open(TOKEN).read().strip()
    body = json.dumps(doc).encode()
    c = Unix()
    c.request("POST", "/v1/output", body, {"Authorization": f"Bearer {token}",
                                           "Content-Type": "application/json"})
    r = c.getresponse()
    print("POST /v1/output:", r.status, r.read()[:300])


def examples():
    return [[{"role": "user", "content": f"Say the colour of item {i}."},
             {"role": "assistant", "content": f"Item {i} is {COLOURS[i % len(COLOURS)]}."}]
            for i in range(1, 9)]


def diagnose():
    """What the unit lets the GPU's user space see, for a run where torch sees no device."""
    import ctypes
    d = {"uid": os.getuid(), "gid": os.getgid(), "groups": os.getgroups()}
    try:
        st = os.stat("/dev/dri/renderD128")
        d["device"] = {"mode": oct(st.st_mode), "uid": st.st_uid, "gid": st.st_gid}
        fd = os.open("/dev/dri/renderD128", os.O_RDWR)
        os.close(fd)
        d["opens"] = True
    except OSError as e:
        d["opens"] = f"{type(e).__name__}: {e}"
    for path in ("/sys/class/drm", "/sys/bus/pci/devices", "/sys/dev/char"):
        try:
            d[path] = sorted(os.listdir(path))[:12]
        except OSError as e:
            d[path] = f"{type(e).__name__}: {e}"
    try:
        ze = ctypes.CDLL("libze_loader.so.1")
        d["zeInit"] = ze.zeInit(0)
        n = ctypes.c_uint32(0)
        d["zeDriverGet"] = ze.zeDriverGet(ctypes.byref(n), None)
        d["zeDrivers"] = n.value
    except OSError as e:
        d["zeLoader"] = f"{type(e).__name__}: {e}"
    return d


def train(out):
    import torch
    out["torch"] = torch.__version__
    out["xpuAvailable"] = bool(hasattr(torch, "xpu") and torch.xpu.is_available())
    if not out["xpuAvailable"]:
        out["diagnosis"] = diagnose()
        raise RuntimeError("torch.xpu sees no device")
    out["xpuDevices"] = torch.xpu.device_count()
    out["deviceName"] = torch.xpu.get_device_name(0)
    device = "xpu:0"
    from peft import LoraConfig, get_peft_model
    from transformers import AutoModelForCausalLM, AutoTokenizer
    torch.manual_seed(SEED)
    tok = AutoTokenizer.from_pretrained(MODEL)
    base = AutoModelForCausalLM.from_pretrained(MODEL, torch_dtype=torch.bfloat16).to(device)
    before = {k: v.detach().float().cpu().clone() for k, v in base.state_dict().items()}
    model = get_peft_model(base, LoraConfig(r=RANK, lora_alpha=2 * RANK, lora_dropout=0.0,
                                            target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
                                            task_type="CAUSAL_LM"))
    batches = [tok(tok.apply_chat_template(m, tokenize=False), return_tensors="pt")["input_ids"].to(device)
               for m in examples()]
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=LR)
    losses = []
    started = time.time()
    model.train()
    for step in range(STEPS):
        ids = batches[step % len(batches)]
        loss = model(input_ids=ids, labels=ids).loss
        loss.backward()
        opt.step()
        opt.zero_grad()
        losses.append(float(loss.detach().float().cpu()))
    torch.xpu.synchronize()
    out["trainSeconds"] = round(time.time() - started, 2)
    out["device"] = str(next(model.parameters()).device)
    out["loss"] = {"first": losses[0], "last": losses[-1]}
    out["steps"] = STEPS
    merged = model.merge_and_unload()
    after = {k: v.detach().float().cpu() for k, v in merged.state_dict().items()}
    out["mergeChanged"] = sorted(k for k in before if k in after and not torch.equal(before[k], after[k]))[:8]


def main():
    out = {"started": time.time()}
    try:
        out["resources"] = json.load(open("/run/drome/resources.json"))
    except Exception as e:  # noqa: BLE001 - reported, not raised
        out["resources"] = f"unreadable: {e}"
    out["DROME_GPUS"] = os.environ.get("DROME_GPUS")
    out["dri"] = sorted(os.listdir("/dev/dri")) if os.path.isdir("/dev/dri") else []
    try:
        train(out)
    except Exception:  # noqa: BLE001 - the probe reports every failure
        out["error"] = traceback.format_exc()[-3000:]
    out["seconds"] = round(time.time() - out.pop("started"), 2)
    print(json.dumps(out))
    output(out)


if __name__ == "__main__":
    main()

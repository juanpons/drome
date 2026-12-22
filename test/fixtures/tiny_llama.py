# SPDX-License-Identifier: Apache-2.0
"""tiny-llama, area 7.4's test model (ARCHITECTURE.md, "drome's API, from area 7.4", "For the test
session"): a Llama of 2 layers and hidden size 64 with random weights, and a byte-level BPE
tokenizer of 512 tokens trained on this file's own text, with a chat template. Made offline, with
the standard library alone and a fixed seed, so the same bytes come out wherever it runs.

    python test/fixtures/tiny_llama.py            # writes test/fixtures/tiny-llama/
    python test/fixtures/tiny_llama.py --check    # exits 1 if what is kept differs

What is kept is the model's Hugging Face files, a few hundred KiB; the weights artifact the area
packs from them with `academia pack`, and the three test models of BS-525 trained from it, are
made when the suite runs, by the academia image the build makes (support/academia.py), and kept
in the test cache, since neither exists before academia is built (decided by the owner,
2026-11-02, in the test session of area 7.4).

The tokenizer is also implemented here, for the suite to count tokens as the model counts them:
`Tokenizer.count(text)` and `Tokenizer.chat_tokens(messages)`, the latter for a training example
laid out by the chat template, which is how BS-521 makes an example of 600 tokens.
"""
import argparse
import json
import random
import re
import struct
import sys
from array import array
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "tiny-llama"
SEED = 7411
VOCAB = 512
HIDDEN, INTERMEDIATE, LAYERS, HEADS = 64, 128, 2, 4
MAX_POSITIONS = 2048
SPECIAL = ["<|endoftext|>", "<|im_start|>", "<|im_end|>"]
EOS, PAD = "<|im_end|>", "<|endoftext|>"
CHAT_TEMPLATE = ("{% for m in messages %}<|im_start|>{{ m['role'] }}\n{{ m['content'] }}<|im_end|>\n"
                 "{% endfor %}{% if add_generation_prompt %}<|im_start|>assistant\n{% endif %}")
# The GPT-2 pattern the ByteLevel pre-tokenizer uses, in Python's re: a letter is [^\W\d_], and an
# underscore is punctuation, as \p{L} and \p{N} leave it.
PATTERN = re.compile(r"""'s|'t|'re|'ve|'m|'ll|'d| ?[^\W\d_]+| ?\d+| ?(?:[^\s\w]|_)+|\s+(?!\S)|\s+""")

# What the tokenizer is trained on: words of drome's own, and the shapes of a Job manifest, so that
# the manifests BS-525's test models learn to write are short in tokens.
TEXT = """
drome runs jobs. A job is a graph of nodes, and each node is an agent or a program. An agent node
runs on a model, with instructions, a task, tools and an output. A program node runs an image in a
unit of its own, reads its inputs from the store and hands over one output. drome records every
call before it is made and settles it after it returns, so an effect is never run twice.
A Dataset holds items, each an artifact with its labels; a Model names an endpoint or the weights
it was trained from. academia trains a model from a Dataset of training examples and the weights of
a base model, and emits the model it trained as a weights artifact. A Check judges an output.
Write the job for this request. The answer is one drome Job manifest in YAML and nothing else.
Each message has a role and a content: the system, the user and the assistant.
apiVersion: drome/v0
kind: Job
metadata:
  name: daily-report
  version: 1
spec:
  nodes:
  - name: report
    executes: agent
    model: tm
    instructions: Write the report.
    task: Summarise the day.
    tools: []
    output:
      schema: {}
      strength: schema
  result: report
  budget:
    costCapUsd: 0.01
    deadlineSeconds: 600
The quick brown fox jumps over the lazy dog, and the five boxing wizards jump quickly.
0 1 2 3 4 5 6 7 8 9 10 12 20 50 100 600 2048 0.01 0.5
"""


def bytes_to_unicode():
    """GPT-2's map of each byte to a printable character, as the ByteLevel pre-tokenizer uses."""
    bs = list(range(ord("!"), ord("~") + 1)) + list(range(ord("¡"), ord("¬") + 1)) \
        + list(range(ord("®"), ord("ÿ") + 1))
    cs = bs[:]
    n = 0
    for b in range(256):
        if b not in bs:
            bs.append(b)
            cs.append(256 + n)
            n += 1
    return {b: chr(c) for b, c in zip(bs, cs)}


BYTE = bytes_to_unicode()


def pieces(text):
    """The pre-tokens of `text`, each as its byte-level characters."""
    return ["".join(BYTE[b] for b in m.encode("utf-8")) for m in PATTERN.findall(text)]


def train(text, size):
    """A byte-level BPE vocabulary of `size` tokens, the special ones first, and its merges, learnt
    from `text`. Ties go to the pair that sorts first, so the result is the same everywhere."""
    words = {}
    for p in pieces(text):
        words[p] = words.get(p, 0) + 1
    split = {w: list(w) for w in words}
    vocab = list(SPECIAL) + [BYTE[b] for b in range(256)]
    merges = []
    while len(vocab) < size:
        pairs = {}
        for w, n in words.items():
            s = split[w]
            for a, b in zip(s, s[1:]):
                pairs[(a, b)] = pairs.get((a, b), 0) + n
        if not pairs:
            break
        best = min(pairs, key=lambda p: (-pairs[p], p))
        merges.append(best)
        vocab.append(best[0] + best[1])
        for w in words:
            s, out, i = split[w], [], 0
            while i < len(s):
                if i + 1 < len(s) and (s[i], s[i + 1]) == best:
                    out.append(s[i] + s[i + 1])
                    i += 2
                else:
                    out.append(s[i])
                    i += 1
            split[w] = out
    return vocab, merges


class Tokenizer:
    """The trained tokenizer, encoding as the Hugging Face BPE model with the ByteLevel
    pre-tokenizer does: special tokens matched first, then each pre-token merged by rank."""

    def __init__(self, vocab, merges):
        self.ids = {t: i for i, t in enumerate(vocab)}
        self.ranks = {m: i for i, m in enumerate(merges)}

    def bpe(self, piece):
        s = list(piece)
        while len(s) > 1:
            ranked = [(self.ranks.get((a, b)), i) for i, (a, b) in enumerate(zip(s, s[1:]))
                      if (a, b) in self.ranks]
            if not ranked:
                break
            _, i = min(ranked)
            s[i:i + 2] = [s[i] + s[i + 1]]
        return s

    def encode(self, text):
        out = []
        for part in re.split("(" + "|".join(re.escape(t) for t in SPECIAL) + ")", text):
            if part in SPECIAL:
                out.append(self.ids[part])
            elif part:
                for p in pieces(part):
                    out += [self.ids[t] for t in self.bpe(p)]
        return out

    def count(self, text):
        return len(self.encode(text))

    @staticmethod
    def layout(messages):
        """The chat template applied to `messages`, as academia train lays out an example."""
        return "".join(f"<|im_start|>{m['role']}\n{m['content']}<|im_end|>\n" for m in messages)

    def chat_tokens(self, messages):
        return self.count(self.layout(messages))


def tokenizer():
    return Tokenizer(*train(TEXT, VOCAB))


def tokenizer_json(vocab, merges):
    return {
        "version": "1.0",
        "truncation": None,
        "padding": None,
        "added_tokens": [{"id": i, "content": t, "single_word": False, "lstrip": False,
                          "rstrip": False, "normalized": False, "special": True}
                         for i, t in enumerate(SPECIAL)],
        "normalizer": None,
        "pre_tokenizer": {"type": "ByteLevel", "add_prefix_space": False, "trim_offsets": True,
                          "use_regex": True},
        "post_processor": {"type": "ByteLevel", "add_prefix_space": False, "trim_offsets": False,
                           "use_regex": True},
        "decoder": {"type": "ByteLevel", "add_prefix_space": False, "trim_offsets": True,
                    "use_regex": True},
        "model": {"type": "BPE", "dropout": None, "unk_token": None,
                  "continuing_subword_prefix": None, "end_of_word_suffix": None,
                  "fuse_unk": False, "byte_fallback": False, "ignore_merges": False,
                  "vocab": {t: i for i, t in enumerate(vocab)},
                  "merges": [f"{a} {b}" for a, b in merges]},
    }


def tokenizer_config():
    return {
        "tokenizer_class": "PreTrainedTokenizerFast",
        "model_max_length": MAX_POSITIONS,
        "bos_token": None,
        "eos_token": EOS,
        "pad_token": PAD,
        "unk_token": None,
        "clean_up_tokenization_spaces": False,
        "added_tokens_decoder": {str(i): {"content": t, "lstrip": False, "normalized": False,
                                          "rstrip": False, "single_word": False, "special": True}
                                 for i, t in enumerate(SPECIAL)},
        "chat_template": CHAT_TEMPLATE,
    }


def config():
    eos = SPECIAL.index(EOS)
    return {
        "architectures": ["LlamaForCausalLM"],
        "model_type": "llama",
        "vocab_size": VOCAB,
        "hidden_size": HIDDEN,
        "intermediate_size": INTERMEDIATE,
        "num_hidden_layers": LAYERS,
        "num_attention_heads": HEADS,
        "num_key_value_heads": HEADS,
        "head_dim": HIDDEN // HEADS,
        "hidden_act": "silu",
        "max_position_embeddings": MAX_POSITIONS,
        "rms_norm_eps": 1e-5,
        "rope_theta": 10000.0,
        "attention_bias": False,
        "mlp_bias": False,
        "tie_word_embeddings": False,
        "bos_token_id": SPECIAL.index(PAD),
        "eos_token_id": eos,
        "pad_token_id": SPECIAL.index(PAD),
        "torch_dtype": "float32",
    }


def generation_config():
    return {"bos_token_id": SPECIAL.index(PAD), "eos_token_id": SPECIAL.index(EOS),
            "pad_token_id": SPECIAL.index(PAD), "do_sample": False}


def tensors():
    """The model's tensors in order, (name, shape, std or None for ones): random normal, seeded."""
    out = [("model.embed_tokens.weight", [VOCAB, HIDDEN], 0.5)]
    for i in range(LAYERS):
        p = f"model.layers.{i}."
        out += [(p + "input_layernorm.weight", [HIDDEN], None)]
        out += [(p + f"self_attn.{x}_proj.weight", [HIDDEN, HIDDEN], 0.05) for x in "qkvo"]
        out += [(p + "post_attention_layernorm.weight", [HIDDEN], None),
                (p + "mlp.gate_proj.weight", [INTERMEDIATE, HIDDEN], 0.05),
                (p + "mlp.up_proj.weight", [INTERMEDIATE, HIDDEN], 0.05),
                (p + "mlp.down_proj.weight", [HIDDEN, INTERMEDIATE], 0.05)]
    out += [("model.norm.weight", [HIDDEN], None), ("lm_head.weight", [VOCAB, HIDDEN], 0.5)]
    return out


def safetensors():
    """model.safetensors: an 8-byte little-endian header length, the JSON header, padded with
    spaces to a multiple of 8, then each tensor's float32 values, little-endian."""
    rng = random.Random(SEED)
    header, blobs, offset = {"__metadata__": {"format": "pt"}}, [], 0
    for name, shape, std in tensors():
        n = 1
        for d in shape:
            n *= d
        values = array("f", [1.0] * n if std is None else [rng.gauss(0.0, std) for _ in range(n)])
        if sys.byteorder != "little":
            values.byteswap()
        blob = values.tobytes()
        header[name] = {"dtype": "F32", "shape": shape, "data_offsets": [offset, offset + len(blob)]}
        blobs.append(blob)
        offset += len(blob)
    text = json.dumps(header, separators=(",", ":")).encode()
    text += b" " * (-len(text) % 8)
    return struct.pack("<Q", len(text)) + text + b"".join(blobs)


def dumps(doc):
    return (json.dumps(doc, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def files():
    """Every file of the model's directory: {name: bytes}."""
    vocab, merges = train(TEXT, VOCAB)
    return {
        "config.json": dumps(config()),
        "generation_config.json": dumps(generation_config()),
        "tokenizer.json": dumps(tokenizer_json(vocab, merges)),
        "tokenizer_config.json": dumps(tokenizer_config()),
        "model.safetensors": safetensors(),
    }


def write(out=OUT):
    out.mkdir(parents=True, exist_ok=True)
    for name, data in files().items():
        (out / name).write_bytes(data)


def differs(out=OUT):
    """The names of the files kept in `out` that differ from what this script makes."""
    want = files()
    have = {p.name for p in out.iterdir()} if out.is_dir() else set()
    return sorted(n for n in set(want) | have
                  if n not in want or not (out / n).is_file() or (out / n).read_bytes() != want[n])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="exit 1 if what is kept differs")
    args = ap.parse_args()
    if args.check:
        bad = differs()
        if bad:
            print("tiny-llama differs from what tiny_llama.py makes: " + ", ".join(bad))
            return 1
        print("tiny-llama is what tiny_llama.py makes")
        return 0
    write()
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

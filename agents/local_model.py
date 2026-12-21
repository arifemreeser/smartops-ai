"""Optional local CPU inference against an existing Qwen2.5 GGUF file."""

import json
from functools import lru_cache
from pathlib import Path
from threading import Lock
from types import SimpleNamespace

lock = Lock()


def resolve_model(value):
    if value != "auto":
        return Path(value).expanduser()
    root = Path.home() / ".ollama/models"
    manifest = root / "manifests/registry.ollama.ai/library/qwen2.5/7b"
    layers = json.loads(manifest.read_text())["layers"]
    digest = next(
        layer["digest"]
        for layer in layers
        if layer["mediaType"] == "application/vnd.ollama.image.model"
    )
    return root / "blobs" / digest.replace(":", "-")


@lru_cache(maxsize=1)
def load(path):
    from llama_cpp import Llama
    from llama_cpp import llama_cpp
    import ctypes

    # An empty device list keeps Metal out of context creation even on mixed builds.
    devices = (ctypes.c_void_p * 1)(None)
    original = llama_cpp.llama_model_default_params

    def cpu_params():
        params = original()
        params.devices = ctypes.addressof(devices)
        return params

    try:
        llama_cpp.llama_model_default_params = cpu_params
        model = Llama(
            model_path=str(resolve_model(path)),
            n_gpu_layers=0,
            n_ctx=3072,
            n_threads=4,
            verbose=False,
        )
        model.cpu_devices = devices
        return model
    finally:
        llama_cpp.llama_model_default_params = original


class LocalQwen:
    def __init__(self, path):
        self.path = path

    def bind_tools(self, tools):
        self.tools = {
            t["function"]["name"]: t["function"]["description"] for t in tools
        }
        return self

    def invoke(self, messages):
        from llama_cpp import LlamaGrammar

        system, question = [m[1] for m in messages]
        prompt = (
            "<|im_start|>system\n"
            + system
            + "\n"
            + json.dumps(self.tools, ensure_ascii=False)
            + "\nYalnızca araç adını yaz.<|im_end|>\n<|im_start|>user\n"
            + question.replace("<|", "")
            + "<|im_end|>\n<|im_start|>assistant\n"
        )
        grammar = LlamaGrammar.from_string(
            "root ::= " + " | ".join(map(json.dumps, self.tools)), verbose=False
        )
        with lock:
            model = load(self.path)
            if len(model.tokenize(prompt.encode())) > model.n_ctx() - 32:
                return SimpleNamespace(tool_calls=[])
            response = model(prompt, grammar=grammar, max_tokens=24, temperature=0)
        return SimpleNamespace(
            tool_calls=[{"name": response["choices"][0]["text"].strip(), "args": {}}]
        )

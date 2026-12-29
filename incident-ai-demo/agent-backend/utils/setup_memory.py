"""Download pinned MiniLM assets without importing the agent or reading credentials."""
from hashlib import sha256
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parents[1] / ".memory"
REV = "751bff37182d3f1213fa05d7196b954e230abad9"
FILES = {
    "tokenizer.json": "da0e79933b9ed51798a3ae27893d3c5fa4a201126cef75586296df9b4d2c62a0",
    "onnx/model_quantized.onnx": "afdb6f1a0e45b715d0bb9b11772f032c399babd23bfc31fed1c170afc848bdb1",
}

if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True)
    for name, digest in FILES.items():
        path = ROOT / Path(name).name
        if path.exists() and sha256(path.read_bytes()).hexdigest() == digest:
            continue
        response = requests.get(f"https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/{REV}/{name}", timeout=90)
        response.raise_for_status()
        if sha256(response.content).hexdigest() != digest:
            raise ValueError(f"Unexpected download for {name}")
        path.write_bytes(response.content)
    print("MiniLM assets verified")

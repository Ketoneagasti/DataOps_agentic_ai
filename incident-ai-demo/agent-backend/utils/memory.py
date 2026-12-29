"""Local MiniLM retrieval. Only content hashes and normalized vectors persist."""
from contextlib import closing
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import sqlite3
import threading

ROOT = Path(__file__).resolve().parents[1] / ".memory"
LOCK = threading.Lock()


@lru_cache(maxsize=1)
def model():
    import onnxruntime as ort
    from tokenizers import Tokenizer

    tokenizer = Tokenizer.from_file(str(ROOT / "tokenizer.json"))
    tokenizer.enable_truncation(max_length=256)
    tokenizer.enable_padding()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    session = ort.InferenceSession(str(ROOT / "model_quantized.onnx"), options,
                                   providers=["CPUExecutionProvider"])
    return tokenizer, session


def embed(texts):
    import numpy as np
    tokenizer, session = model()
    for offset in range(0, len(texts), 16):
        tokens = tokenizer.encode_batch(texts[offset:offset+16])
        ids = np.array([t.ids for t in tokens], dtype=np.int64)
        mask = np.array([t.attention_mask for t in tokens], dtype=np.int64)
        hidden = session.run(None, {"input_ids": ids, "attention_mask": mask,
                                    "token_type_ids": np.zeros_like(ids)})[0]
        pooled = (hidden * mask[:, :, None].astype(np.float32)).sum(axis=1)
        yield from pooled / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-9)


def similarities(query, texts):
    import numpy as np
    keys = [sha256(text.encode()).hexdigest() for text in texts]
    with LOCK, closing(sqlite3.connect(ROOT / "minilm-v1.db")) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS vectors (digest TEXT PRIMARY KEY, vector BLOB)")
        cached = {key: np.frombuffer(blob, dtype=np.float32)
                  for key, blob in db.execute("SELECT digest,vector FROM vectors")}
        missing = {key: text for key, text in zip(keys, texts) if key not in cached}
        new = dict(zip(missing, embed(list(missing.values())), strict=True))
        db.executemany("INSERT OR REPLACE INTO vectors VALUES (?,?)",
                       [(key, vec.tobytes()) for key, vec in new.items()])
        db.executemany("DELETE FROM vectors WHERE digest=?", [(k,) for k in cached.keys()-set(keys)])
        cached.update(new)
        vector = next(embed([query]))
        return (np.stack([cached[key] for key in keys]) @ vector).tolist(), len(new)

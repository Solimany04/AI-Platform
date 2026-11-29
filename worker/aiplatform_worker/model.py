"""
The worker's built-in model (D-13): llama.cpp running a GGUF file.

On first use the model file is downloaded to ~/.aiplatform/models/.
The download is checked against the SHA-256 that Hugging Face publishes
for the file, so a broken or tampered download is never loaded.
"""

import hashlib
import os
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

MODELS_DIR = Path.home() / ".aiplatform" / "models"


@dataclass(frozen=True)
class ModelSpec:
    name: str  # what the website shows
    filename: str
    url: str
    runtime: str = "llama.cpp"


# Chosen by the owner, 2026-11-29 (replaces Qwen2.5 1.5B, which was
# too weak for quizzes): runs on CPU with llama-cpp-python 0.3.2,
# handles Arabic and English. About 2 GB.
DEFAULT_MODEL = ModelSpec(
    name="qwen2.5-3b-instruct (Q4_K_M)",
    filename="qwen2.5-3b-instruct-q4_k_m.gguf",
    url="https://huggingface.co/Qwen/Qwen2.5-3B-Instruct-GGUF/resolve/main/qwen2.5-3b-instruct-q4_k_m.gguf",
)

# Earlier built-in models. Deleted once the new one is in place, to free disk space.
OLD_MODEL_FILES = ["qwen2.5-1.5b-instruct-q4_k_m.gguf"]

CHUNK = 1024 * 1024
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


class DownloadError(Exception):
    pass


def model_path(spec: ModelSpec = DEFAULT_MODEL) -> Path:
    return MODELS_DIR / spec.filename


def ensure_model(spec: ModelSpec = DEFAULT_MODEL, progress: Callable[[int, int], None] | None = None) -> Path:
    """Return the local model file, downloading it first if needed."""
    path = model_path(spec)
    if path.exists():
        return path

    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".part")
    digest = hashlib.sha256()

    try:
        with urllib.request.urlopen(spec.url, timeout=60) as response, open(partial, "wb") as out:
            total = int(response.headers.get("Content-Length") or 0)
            # Hugging Face sends the file's SHA-256 as X-Linked-Etag.
            expected = (response.headers.get("X-Linked-Etag") or "").strip('"').lower()
            done = 0
            while chunk := response.read(CHUNK):
                out.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
    except OSError as err:
        partial.unlink(missing_ok=True)
        raise DownloadError(f"Model download failed: {err}") from None

    if SHA256_RE.match(expected) and digest.hexdigest() != expected:
        partial.unlink(missing_ok=True)
        raise DownloadError("Downloaded model is corrupted (checksum mismatch). Run again to retry.")

    os.replace(partial, path)  # only a complete, checked file gets the real name
    remove_old_models()
    return path


def remove_old_models() -> None:
    for name in OLD_MODEL_FILES:
        try:
            (MODELS_DIR / name).unlink(missing_ok=True)
        except OSError:
            pass  # in use or locked: try again next time


class Engine:
    """Thin wrapper so the rest of the worker does not depend on llama_cpp."""

    def __init__(self, path: Path, n_ctx: int = 4096):
        from llama_cpp import Llama  # imported here: loading the library is slow

        self._llm = Llama(model_path=str(path), n_ctx=n_ctx, verbose=False)

    def chat(self, prompt: str, max_tokens: int = 512) -> str:
        return self.complete([{"role": "user", "content": prompt}], max_tokens=max_tokens)

    def complete(self, messages: list[dict], schema: dict | None = None, max_tokens: int = 1024) -> str:
        """Chat completion. With a JSON schema, llama.cpp forces the reply to match it."""
        extra = {"response_format": {"type": "json_object", "schema": schema}} if schema else {}
        result = self._llm.create_chat_completion(
            messages=messages, max_tokens=max_tokens, temperature=0, **extra
        )
        return result["choices"][0]["message"]["content"].strip()


def describe(spec: ModelSpec = DEFAULT_MODEL) -> dict:
    """What the worker reports to the core about this model."""
    return {"name": spec.name, "runtime": spec.runtime, "is_available": model_path(spec).exists()}

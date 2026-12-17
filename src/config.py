# config.py
#
# All settings come from environment variables (loaded from ../.env by the
# start scripts). Every network listener defaults to loopback only.

import os
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
SRC_DIR = Path(__file__).resolve().parent
MODELS_DIR = ROOT_DIR / "models"


def _load_env_file(path: Path) -> None:
    """Load KEY=value lines from .env without overriding real environment variables."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip())


_load_env_file(ROOT_DIR / ".env")

# ---------------------------------------------------------------------------
# LLM models: GGUF files served by llama.cpp's llama-server.
# Each entry pins the Hugging Face repo, the exact commit, and the SHA-256 of
# the file, so scripts/setup.py refuses anything that has been swapped out.
#
#   qwen3.5-9b-q6       default. Best model that fits entirely in 12 GB VRAM.
#   qwen3.5-35b-a3b-q4  strongest. Mixture-of-experts: attention on the GPU,
#                       expert weights in system RAM (needs 32 GB+ RAM).
#   qwen3.5-4b-q8       light and fast, for 8 GB GPUs.
# ---------------------------------------------------------------------------
LLM_MODELS = {
    "qwen3.5-9b-q6": {
        "repo": "unsloth/Qwen3.5-9B-GGUF",
        "revision": "3885219b6810b007914f3a7950a8d1b469d598a5",
        "file": "Qwen3.5-9B-Q6_K.gguf",
        "sha256": "91898433cf5ce0a8f45516a4cc3e9343b6e01d052d01f684309098c66a326c59",
        "size_gb": 7.5,
        "cpu_moe": False,
    },
    "qwen3.5-35b-a3b-q4": {
        "repo": "unsloth/Qwen3.5-35B-A3B-GGUF",
        "revision": "bc014a17be43adabd7066b7a86075ff935c6a4e2",
        "file": "Qwen3.5-35B-A3B-UD-Q4_K_XL.gguf",
        "sha256": "1b0ac637dfa092bbba2793977db9485a40c4f8b42df5fe342f0076d61b66ae83",
        "size_gb": 22.2,
        "cpu_moe": True,
    },
    "qwen3.5-4b-q8": {
        "repo": "ggml-org/Qwen3.5-4B-GGUF",
        "revision": "8d43d974efc48399cb58957ad49c8b26bf5a109c",
        "file": "Qwen3.5-4B-Q8_0.gguf",
        "sha256": "1b19cef95f45262988c3a82319cc0018022ef4a930ee11182425023587cd2ca5",
        "size_gb": 4.5,
        "cpu_moe": False,
    },
}
DEFAULT_MODEL = os.getenv("LLM_MODEL", "qwen3.5-9b-q6")

# llama-server (OpenAI-compatible API), loopback only, key required.
LLAMA_HOST = os.getenv("LLAMA_HOST", "127.0.0.1")
LLAMA_PORT = int(os.getenv("LLAMA_PORT", "8081"))
LLAMA_API_KEY = os.getenv("LLAMA_API_KEY", "")
LLAMA_CTX_SIZE = int(os.getenv("LLAMA_CTX_SIZE", "16384"))
MAX_NEW_TOKENS = int(os.getenv("MAX_NEW_TOKENS", "2048"))
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.2"))

# ---------------------------------------------------------------------------
# Embeddings: pinned to an exact commit. Runs on CPU by default so the GPU
# stays free for the LLM.
# ---------------------------------------------------------------------------
EMBEDDING_MODEL = "ibm-granite/granite-embedding-small-english-r2"
EMBEDDING_REVISION = "2ab6fa8ea2d674564defd37171ae19079b864b33"
EMBEDDING_DEVICE = os.getenv("EMBEDDING_DEVICE", "cpu")
VECTOR_SIZE = 384

# CHUNK_SIZE is in tokens of the embedding model's tokenizer (max 512).
CHUNK_SIZE = int(os.getenv("CHUNK_SIZE", "384"))
CHUNK_OVERLAP_SENTENCE = int(os.getenv("CHUNK_OVERLAP_SENTENCE", "2"))

# ---------------------------------------------------------------------------
# Qdrant: loopback only, API key required.
# ---------------------------------------------------------------------------
QDRANT_HOST = os.getenv("QDRANT_HOST", "127.0.0.1")
QDRANT_PORT = int(os.getenv("QDRANT_PORT", "6333"))
QDRANT_API_KEY = os.getenv("QDRANT_API_KEY", "")
COLLECTION_NAME = os.getenv("COLLECTION_NAME", "markdown_docs")

DATA_DIR = Path(os.getenv("DATA_DIR", str(SRC_DIR / "data")))
STORAGE_DIR = SRC_DIR / "storage"

# ---------------------------------------------------------------------------
# Web app
# ---------------------------------------------------------------------------
APP_PORT = int(os.getenv("APP_PORT", "8000"))
ALLOWED_HOSTS = [h.strip() for h in os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost").split(",") if h.strip()]

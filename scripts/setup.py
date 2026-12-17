"""One-time setup: create .env with random keys, then download llama.cpp and
the chosen GGUF model, refusing anything whose SHA-256 does not match the pin.

    uv run scripts/setup.py                 # default model
    uv run scripts/setup.py --model qwen3.5-35b-a3b-q4
"""

import argparse
import hashlib
import platform
import secrets
import shutil
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from config import LLM_MODELS, DEFAULT_MODEL, MODELS_DIR  # noqa: E402

LLAMA_DIR = ROOT / "llama.cpp"

# llama.cpp release b12923 (2026-12-02), CUDA builds. Pinned by SHA-256 from
# the GitHub release metadata. Bump deliberately, never to "latest".
LLAMA_TAG = "b12923"
_BASE = f"https://github.com/ggml-org/llama.cpp/releases/download/{LLAMA_TAG}/"
LLAMA_BUILDS = {
    "Windows": [
        ("llama-b12923-bin-win-cuda-12.4-x64.zip",
         "fd0b7da409ef5e7e12befef330f562f7388856224f5b090fb06bf994b6207dd7"),
        ("cudart-llama-bin-win-cuda-12.4-x64.zip",
         "8c79a9b226de4b3cacfd1f83d24f962d0773be79f1e7b75c6af4ded7e32ae1d6"),
    ],
    "Linux": [
        ("llama-b12923-bin-ubuntu-cuda-12.8-x64.tar.gz",
         "027855f8fe69f927b78001b5ccbf77b814cb49e69415c72557a9cf497f643e3b"),
        ("cudart-llama-b12923-bin-ubuntu-cuda-12.8-x64.tar.gz",
         "87f6b042dee18af1ef697dcd7191267d153812e2cc3b9c8a51faf6ed10ed1ed5"),
    ],
}


def download_verified(url: str, dest: Path, sha256: str) -> None:
    if dest.exists() and _sha256(dest) == sha256:
        print(f"[ok] {dest.name} already present and verified")
        return
    tmp = dest.with_suffix(dest.suffix + ".part")
    print(f"[..] downloading {url}")
    digest = hashlib.sha256()
    with urllib.request.urlopen(url, timeout=60) as res, open(tmp, "wb") as out:
        while chunk := res.read(1 << 20):
            digest.update(chunk)
            out.write(chunk)
    if digest.hexdigest() != sha256:
        tmp.unlink()
        sys.exit(f"[!!] checksum mismatch for {dest.name}; refusing to use it")
    tmp.replace(dest)
    print(f"[ok] {dest.name} verified")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def _extract(archive: Path, dest: Path) -> None:
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as z:
            for name in z.namelist():  # block path traversal ("zip slip")
                if not (dest / name).resolve().is_relative_to(dest.resolve()):
                    sys.exit(f"[!!] unsafe path in {archive.name}: {name}")
            z.extractall(dest)
    else:
        with tarfile.open(archive) as t:
            t.extractall(dest, filter="data")


def setup_env() -> None:
    env = ROOT / ".env"
    if env.exists():
        print("[ok] .env exists; keeping current keys")
        return
    text = (ROOT / ".env.example").read_text(encoding="utf-8")
    text = text.replace("LLAMA_API_KEY=", f"LLAMA_API_KEY={secrets.token_urlsafe(32)}", 1)
    text = text.replace("QDRANT_API_KEY=", f"QDRANT_API_KEY={secrets.token_urlsafe(32)}", 1)
    env.write_text(text, encoding="utf-8")
    print("[ok] wrote .env with new random API keys")


def setup_llama() -> None:
    system = platform.system()
    if system not in LLAMA_BUILDS:
        sys.exit(f"[!!] no pinned llama.cpp build for {system}; build it from source")
    if any(LLAMA_DIR.rglob("llama-server*")):
        print("[ok] llama.cpp already installed")
        return
    downloads = ROOT / "downloads"
    downloads.mkdir(exist_ok=True)
    LLAMA_DIR.mkdir(exist_ok=True)
    for name, sha in LLAMA_BUILDS[system]:
        archive = downloads / name
        download_verified(_BASE + name, archive, sha)
        _extract(archive, LLAMA_DIR)
    print(f"[ok] llama.cpp {LLAMA_TAG} installed in {LLAMA_DIR}")


def setup_model(key: str) -> None:
    m = LLM_MODELS[key]
    MODELS_DIR.mkdir(exist_ok=True)
    url = f"https://huggingface.co/{m['repo']}/resolve/{m['revision']}/{m['file']}"
    print(f"[..] model {key}: {m['file']} ({m['size_gb']} GB)")
    download_verified(url, MODELS_DIR / m["file"], m["sha256"])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default=DEFAULT_MODEL, choices=sorted(LLM_MODELS))
    args = parser.parse_args()
    if not shutil.which("docker"):
        print("[warn] docker not found; Qdrant needs it (see README)")
    setup_env()
    setup_llama()
    setup_model(args.model)
    print("\nDone. Start everything with scripts/start.ps1 or scripts/start.sh")


if __name__ == "__main__":
    main()

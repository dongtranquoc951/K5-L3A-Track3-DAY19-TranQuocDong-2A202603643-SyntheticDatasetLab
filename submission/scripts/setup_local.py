"""Download a pinned portable CPU runtime and official Qwen model, then verify hashes."""
from __future__ import annotations

import hashlib
import json
import time
import urllib.request
import zipfile
from pathlib import Path

SUBMISSION = Path(__file__).resolve().parents[1]
LOCAL = SUBMISSION.parent / ".local"
RELEASE = "b12939"
ARCHIVE = f"llama-{RELEASE}-bin-win-cpu-x64.zip"
ARCHIVE_SHA256 = "68a6b1fa1c3ed2ee6e0944fb2b377b6f751c6f6942d45d12ba186773332978be"
MODEL_REPO = "Qwen/Qwen2.5-0.5B-Instruct-GGUF"
MODEL_REVISION = "9217f5db79a29953eb74d5343926648285ec7e67"
MODEL_FILE = "qwen2.5-0.5b-instruct-q4_k_m.gguf"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, path: Path, expected: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and sha256(path) == expected:
        print(f"Verified existing {path.name}", flush=True)
        return
    part = path.with_suffix(path.suffix + ".part")
    for attempt in range(3):
        try:
            offset = part.stat().st_size if part.exists() else 0
            headers = {"User-Agent": "Day19-local-lab/1.0"}
            if offset:
                headers["Range"] = f"bytes={offset}-"
            request = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(request, timeout=90) as response:
                resume = response.status == 206 and offset > 0
                total = offset if resume else 0
                next_report = total + 32 * 1024 * 1024
                with part.open("ab" if resume else "wb") as target:
                    while chunk := response.read(1024 * 1024):
                        target.write(chunk)
                        total += len(chunk)
                        if total >= next_report:
                            print(f"{path.name}: {total / 1024**2:.0f} MiB", flush=True)
                            next_report += 32 * 1024 * 1024
            actual = sha256(part)
            if actual != expected:
                raise RuntimeError(f"SHA256 mismatch for {path.name}: {actual}")
            part.replace(path)
            print(f"Downloaded and verified {path.name}", flush=True)
            return
        except Exception:
            if attempt == 2:
                raise
            time.sleep(2)


def main() -> None:
    metadata_url = (
        f"https://huggingface.co/api/models/{MODEL_REPO}/revision/{MODEL_REVISION}?blobs=true"
    )
    with urllib.request.urlopen(metadata_url, timeout=60) as response:
        metadata = json.load(response)
    model_info = next(item for item in metadata["siblings"] if item["rfilename"] == MODEL_FILE)
    model_sha = model_info["lfs"]["sha256"]
    runtime_url = f"https://github.com/ggml-org/llama.cpp/releases/download/{RELEASE}/{ARCHIVE}"
    model_url = f"https://huggingface.co/{MODEL_REPO}/resolve/{MODEL_REVISION}/{MODEL_FILE}"
    archive_path = LOCAL / "downloads" / ARCHIVE
    download(runtime_url, archive_path, ARCHIVE_SHA256)
    runtime_dir = LOCAL / "llama.cpp"
    runtime_dir.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive_path) as archive:
        for info in archive.infolist():
            resolved = (runtime_dir / info.filename).resolve()
            if not resolved.is_relative_to(runtime_dir.resolve()):
                raise ValueError("Unsafe archive path")
        archive.extractall(runtime_dir)
    download(model_url, LOCAL / "models" / MODEL_FILE, model_sha)
    lock = {
        "runtime": {"project": "ggml-org/llama.cpp", "release": RELEASE,
                    "url": runtime_url, "archive_sha256": ARCHIVE_SHA256, "backend": "CPU"},
        "model": {"repo": MODEL_REPO, "revision": MODEL_REVISION, "file": MODEL_FILE,
                  "url": model_url, "sha256": model_sha, "size_bytes": model_info["size"],
                  "license": "Apache-2.0", "quantization": "Q4_K_M"},
    }
    (SUBMISSION / "runtime.lock.json").write_text(
        json.dumps(lock, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print("Ready. Runtime and model are local to .local/; no system installation.", flush=True)


if __name__ == "__main__":
    main()

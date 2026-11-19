"""Download only the three approved, SHA-pinned portable CPU trial assets."""

import hashlib
import json
from pathlib import Path
from time import monotonic
from urllib.request import Request, urlopen
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "analysis_results/g1_small_visual_model_trial_20261119_01"
LIMIT = 512 * 1024**2
ASSETS = (
    ("SmolVLM2-256M-Video-Instruct-Q8_0.gguf",
     "https://huggingface.co/ggml-org/SmolVLM2-256M-Video-Instruct-GGUF/resolve/main/SmolVLM2-256M-Video-Instruct-Q8_0.gguf",
     "ab12ad7a42e2ed0e72e7f8136d0f71b190797f0c9834f0036c714ffb7b6617ed"),
    ("mmproj-SmolVLM2-256M-Video-Instruct-Q8_0.gguf",
     "https://huggingface.co/ggml-org/SmolVLM2-256M-Video-Instruct-GGUF/resolve/main/mmproj-SmolVLM2-256M-Video-Instruct-Q8_0.gguf",
     "05d5751132244a6ebd64cba9b34898c0d874b2cb78159d758e1d4da3aad91581"),
    ("llama-b12521-bin-win-cpu-x64.zip",
     "https://github.com/ggml-org/llama.cpp/releases/download/b12521/llama-b12521-bin-win-cpu-x64.zip",
     "bd4e093bce292452248c318d4b176fbfebe1ca43a7f3779ebb3846fe7753653e"),
)


def write(path, value):
    with Path(path).open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(value, stream, indent=2, allow_nan=False)
        stream.write("\n")


def sha(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def extract_verified(archive, destination):
    if sha(archive) != ASSETS[2][2]:
        raise ValueError("CPU archive SHA differs before extraction")
    destination = Path(destination).resolve()
    destination.mkdir(exist_ok=False)
    with zipfile.ZipFile(archive) as bundle:
        members = bundle.infolist()
        if sum(item.file_size for item in members) > LIMIT:
            raise ValueError("Expanded CPU archive exceeds 512 MiB")
        for item in members:
            target = (destination / item.filename).resolve()
            if (not target.is_relative_to(destination) or "\\" in item.filename
                    or (item.external_attr >> 16) & 0o170000 == 0o120000):
                raise ValueError("CPU archive contains an unsafe path")
        bundle.extractall(destination)
    servers = list(destination.rglob("llama-server.exe"))
    if len(servers) != 1:
        raise ValueError("Expected one portable llama-server.exe")
    return servers[0]


def main():
    OUT.mkdir(exist_ok=False)
    downloads = OUT / "downloads"
    downloads.mkdir()
    write(OUT / "download_claim.json", {"approved_assets": [list(a) for a in ASSETS],
                                      "total_download_cap_bytes": LIMIT,
                                      "new_model_calls": 0})
    started = monotonic()
    records, total = [], 0
    try:
        for name, url, expected in ASSETS:
            print(f"Downloading {name}", flush=True)
            target = downloads / name
            partial = downloads / (name + ".partial")
            request = Request(url, headers={"User-Agent": "pitch-analysis-approved-g1-trial"})
            digest = hashlib.sha256()
            with urlopen(request, timeout=60) as response, partial.open("xb") as sink:
                declared = response.headers.get("Content-Length")
                if declared is not None and int(declared) > LIMIT - total:
                    raise ValueError("Downloads exceed the approved cumulative cap")
                while chunk := response.read(1024**2):
                    total += len(chunk)
                    if total > LIMIT:
                        raise ValueError("Downloads exceed the approved cumulative cap")
                    sink.write(chunk)
                    digest.update(chunk)
            if digest.hexdigest() != expected:
                raise ValueError(f"Downloaded SHA differs: {name}")
            partial.rename(target)
            records.append({"filename": name, "url": url, "sha256": expected,
                            "size_bytes": target.stat().st_size})
            print(f"Verified {name}: {target.stat().st_size} bytes", flush=True)
        server = extract_verified(downloads / ASSETS[2][0], OUT / "runtime")
        files = [{"path": str(p.relative_to(ROOT)).replace("\\", "/"), "sha256": sha(p)}
                 for p in sorted((OUT / "runtime").rglob("*")) if p.is_file()]
        result = {"status": "portable_assets_verified", "assets": records,
                  "downloaded_bytes": total, "elapsed_seconds": monotonic() - started,
                  "server_relative_path": str(server.relative_to(ROOT)).replace("\\", "/"),
                  "runtime_files": files, "new_model_calls": 0}
    except Exception as error:
        result = {"status": "download_or_extraction_failed", "assets": records,
                  "downloaded_bytes": total, "elapsed_seconds": monotonic() - started,
                  "error": {"type": type(error).__name__, "message": str(error)}, "new_model_calls": 0}
        write(OUT / "assets.json", result)
        raise
    write(OUT / "assets.json", result)
    print(json.dumps({k: result[k] for k in ("status", "downloaded_bytes", "elapsed_seconds")}), flush=True)


if __name__ == "__main__":
    main()

"""Download the fixed trial dependencies into a local directory; verify before installation."""

import hashlib
import json
from pathlib import Path
from urllib.request import urlopen


OUT = Path(__file__).resolve().parents[1] / "analysis_results/g1_action_window_trial_20261118_01"
CAP = 128 * 1024 * 1024
MODEL = "action-recognition-0001"
BASE = f"https://storage.openvinotoolkit.org/repositories/open_model_zoo/2023.0/models_bin/1/{MODEL}"
FILES = [
    ("encoder", "xml", 265949, "530883d1b9d8e25fd4d55fb2f1b37841a7c2561a58c57401503d852e11f17c306bdd874eed4754e66123d4b88307b1c4"),
    ("encoder", "bin", 21319022, "db12d56ddb783ca2dd2020a597eba6c3c9a1501334fc60cb7d46211f45d3f35dab1bb5a4226447e8562fd0824bb74c2d"),
    ("decoder", "xml", 276509, "b03ba339cbbec1c7b44adfa6ab1092208f6525a8a620eff32bb96f5ecf5d27f7a9b4aae0e62404241b769b425e3fe438"),
    ("decoder", "bin", 7601377, "0642f7c6de528c7c9c1de47c29cf55bdc5566f671cd1aa179dcd8735cfeea8802d87001fbfd783f37913b4d9b6391d06"),
]


def main():
    artifacts = []
    for stage, ext, size, digest in FILES:
        name = f"{MODEL}-{stage}.{ext}"
        artifacts.append((name, size, "sha384", digest, f"{BASE}/{MODEL}-{stage}/FP16-INT8/{name}"))
    for package, version, tag in (("openvino", "2024.6.0", "cp312-cp312-win_amd64.whl"),
                                  ("numpy", "2.1.3", "cp312-cp312-win_amd64.whl"),
                                  ("openvino-telemetry", "2024.1.0", "none-any.whl")):
        with urlopen(f"https://pypi.org/pypi/{package}/{version}/json", timeout=20) as response:
            release = json.load(response)
        (wheel,) = [f for f in release["urls"] if f["filename"].endswith(tag) and not f["yanked"]]
        artifacts.append((wheel["filename"], wheel["size"], "sha256", wheel["digests"]["sha256"], wheel["url"]))
    if sum(row[1] for row in artifacts) > CAP:
        raise ValueError("Artifact size exceeds download budget")
    dest = OUT / "downloads"
    dest.mkdir(parents=True, exist_ok=True)
    for name, size, algo, expected, url in artifacts:
        path = dest / name
        if not path.exists():
            with urlopen(url, timeout=30) as src, path.open("xb") as target:
                remaining = size
                while remaining:
                    block = src.read(min(remaining, 1 << 18))
                    if not block:
                        break
                    target.write(block)
                    remaining -= len(block)
                if remaining or src.read(1):
                    raise ValueError(f"Invalid download length for {name}")
        with path.open("rb") as file:
            if path.stat().st_size != size or hashlib.file_digest(file, algo).hexdigest() != expected:
                raise ValueError(f"Verification failed for {name}")
        print(f"{name} {size} bytes verified", flush=True)
    (OUT / "downloads.json").write_text(json.dumps(artifacts, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

"""Step 2: run PatchProof on every labeled patch. It is never given the label or the hidden tests.

Usage: python run_patchproof.py WORK_FOLDER [PART/PARTS]
Set PATCHPROOF_DOCKER to use another container command. Finished patches are skipped on a rerun.
Also writes labels.csv next to this script.
"""

import csv
import hashlib
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).parent


def load(work: Path) -> list[dict]:
    config = json.loads((HERE / "bugs.json").read_text())
    items = []
    for bug in config["bugs"]:
        for item in json.loads((work / "labeled" / f"{bug['id']}.json").read_text()):
            if item["id"] not in config["disputed_patches"]:
                items.append({**item, "install": bug["install"], "python": config["python"]})
    return items


def review(work: Path, item: dict) -> dict:
    with tempfile.TemporaryDirectory(dir=work) as folder:
        patch, report_path = Path(folder) / "patch.diff", Path(folder) / "report.md"
        patch.write_bytes(item["diff"].encode("utf-8", "surrogateescape"))
        command = [sys.executable, "-m", "patchproof", "check",
                   "--repo", str(work / "repos" / item["bug"] / "visible"), "--diff", str(patch),
                   "--test-command", "python -m pytest " + " ".join(item["test_files"]),
                   "--python", item["python"], "--install", item["install"],
                   "--budget", "900", "--output", str(report_path), "--json"]
        for target in item["targets"]:
            command += ["--target", target]
        started = time.monotonic()
        done = subprocess.run(command, capture_output=True, text=True)
        row = {"id": item["id"], "seconds": round(time.monotonic() - started, 1)}
        try:
            report = json.loads(done.stdout)
        except ValueError:
            return {**row, "verdict": "ERROR", "error": done.stderr[-2000:]}
        return {**row, "verdict": report["verdict"]["value"], "report": report}


def main(work: Path, part: int, parts: int) -> None:
    items = load(work)
    with open(HERE / "labels.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "bug", "label", "failed_hidden", "systems"])
        for item in sorted(items, key=lambda item: item["id"]):
            writer.writerow([item["id"], item["bug"], item["label"], " ".join(item["failed_hidden"]),
                             " ".join(item["systems"])])
    verdicts = work / "verdicts"
    verdicts.mkdir(exist_ok=True)
    items.sort(key=lambda item: hashlib.sha256(item["id"].encode()).hexdigest())
    for item in items[part::parts]:
        path = verdicts / f"{item['id']}.json"
        if not path.exists():
            row = review(work, item)
            path.write_text(json.dumps(row))
            print(row["id"], row["verdict"], row["seconds"], flush=True)


if __name__ == "__main__":
    first, _, total = (sys.argv[2] if len(sys.argv) > 2 else "0/1").partition("/")
    main(Path(sys.argv[1]), int(first), int(total))

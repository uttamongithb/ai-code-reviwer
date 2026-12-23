"""Step 4: run PatchProof on one split. It is never given the label or the hidden tests.

Usage: python run_patchproof.py WORK_FOLDER calibration|test
Set PATCHPROOF_DOCKER to use another container command. Finished patches are skipped on a rerun.
"""

import difflib
import gzip
import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

NAME = "tests/test_solution.py::test_visible"


def git(folder: Path, *arguments: str) -> None:
    subprocess.run(["git", "-c", "user.name=Pilot", "-c", "user.email=pilot@example.com", *arguments],
                   cwd=folder, check=True, capture_output=True)


def review(item: dict, task: dict) -> dict:
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        repo = root / "repo"
        (repo / "tests").mkdir(parents=True)
        before = f"{task['prompt'].rstrip()}\n    raise NotImplementedError\n"
        (repo / "solution.py").write_text(before, "utf-8")
        (repo / "tests" / "test_solution.py").write_text(
            f"from solution import *\nfrom solution import {task['entry_point']}\n\n"
            f"{task['test'].strip()}\n\n\ndef test_visible():\n    check({task['entry_point']})\n", "utf-8")
        git(repo, "init", "-q")
        git(repo, "add", ".")
        git(repo, "commit", "-qm", "Function not written yet")
        after = item["code"].rstrip("\n") + "\n"
        diff = "".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                                            "a/solution.py", "b/solution.py"))
        (root / "patch.diff").write_text(diff, "utf-8")
        started = time.monotonic()
        done = subprocess.run(
            [sys.executable, "-m", "patchproof", "check", "--repo", str(repo), "--base", "HEAD",
             "--diff", str(root / "patch.diff"), "--test-command", "python -m pytest",
             "--target", NAME, "--output", str(root / "report.md"), "--json"],
            capture_output=True, text=True)
        row = {"id": item["id"], "task": item["task"], "exit": done.returncode,
               "seconds": round(time.monotonic() - started, 1)}
        try:
            report = json.loads(done.stdout)
        except ValueError:
            return {**row, "verdict": "ERROR", "error": done.stderr[-1500:]}
        return {**row, "verdict": report["verdict"]["value"], "report": report}


def main(work: Path, split: str) -> None:
    with gzip.open(work / "tasks.jsonl.gz", "rt", encoding="utf-8") as handle:
        tasks = {task["task_id"]: task for task in map(json.loads, handle)}
    items = [json.loads(line) for line in (work / "selected.jsonl").read_text("utf-8").splitlines()]
    target = work / f"verdicts-{split}.jsonl"
    finished = {json.loads(line)["id"] for line in target.read_text("utf-8").splitlines()} \
        if target.exists() else set()
    for item in items:
        if item["split"] != split or item["id"] in finished:
            continue
        row = review(item, tasks[item["task"]])
        with open(target, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")
        print(row["id"], row["verdict"], row["seconds"], flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2])

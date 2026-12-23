"""Step 3: apply the manual review, choose the patches, and split them by task.

Usage: python select_patches.py WORK_FOLDER
Writes selected.jsonl to WORK_FOLDER (no labels) and labels.csv next to this script.
"""

import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent


def order(text: str) -> str:
    return hashlib.sha256(f"patchproof-pilot:{text}".encode()).hexdigest()


def read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines()]


def main(work: Path) -> None:
    disputed = json.loads((HERE / "review.json").read_text("utf-8"))["disputed"]
    outcomes = {row["id"]: row for row in read(work / "outcomes.jsonl")}
    labels, by_task, counts = {}, defaultdict(list), Counter()
    items = {item["id"]: item for item in read(work / "candidates.jsonl")}
    for name, item in items.items():
        outcome = outcomes[name]
        if outcome.get("timed_out"):
            label = "timed out"
        elif not outcome["visible"]:
            label = "fails visible tests"
        elif name in disputed:
            label = "disputed"
        else:
            label = "wrong" if outcome["hidden_failures"] else "correct"
        counts[label] += 1
        if label in ("wrong", "correct"):
            labels[name] = label
            by_task[item["task"]].append(name)
    print(dict(counts))

    # Every wrong patch, plus one correct patch per task, chosen by hash.
    chosen = [name for name, label in labels.items() if label == "wrong"]
    for names in by_task.values():
        chosen += sorted((name for name in names if labels[name] == "correct"), key=order)[:1]
    wrong_tasks = {items[name]["task"] for name in chosen if labels[name] == "wrong"}
    split = {}
    for group in (wrong_tasks, set(by_task) - wrong_tasks):
        for index, task in enumerate(sorted(group, key=order)):
            split[task] = "test" if index % 2 else "calibration"

    chosen.sort(key=order)
    with open(work / "selected.jsonl", "w", encoding="utf-8") as handle:
        for name in chosen:
            handle.write(json.dumps({**items[name], "split": split[items[name]["task"]]}) + "\n")
    with open(HERE / "labels.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "task", "split", "label", "hidden_failures", "hidden_tests", "models"])
        for name in sorted(chosen, key=lambda name: (int(name.split("-")[0]), name)):
            item, outcome = items[name], outcomes[name]
            writer.writerow([name, item["task"], split[item["task"]], labels[name],
                             outcome["hidden_failures"], outcome["hidden_tests"], " ".join(item["models"])])
    print(Counter((split[items[name]["task"]], labels[name]) for name in chosen),
          f"{len(wrong_tasks)} tasks with a wrong patch, {len(by_task)} tasks in total")


if __name__ == "__main__":
    main(Path(sys.argv[1]))

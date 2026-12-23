"""Step 5: compare verdicts with labels.

python evaluate.py calibrate WORK_FOLDER   choose the threshold and save it in threshold.json
python evaluate.py test WORK_FOLDER        apply the saved threshold to the test split
python evaluate.py report                  print both again from the saved CSV files

A patch is flagged when its verdict is Weak. The chosen threshold is the one with the highest
(detection rate - false-alarm rate) on the calibration split. A tie goes to the lowest threshold.
"""

import csv
import json
import math
import statistics
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).parent
FIELDS = ["id", "label", "verdict_at_0.8", "rule", "caught", "not_caught", "timed_out", "invalid",
          "lines_not_run", "seconds"]


def collect(split: str, work: Path) -> None:
    """Reduce the full reports to one CSV row per patch, and check that none is missing."""
    with open(HERE / "labels.csv", encoding="utf-8") as handle:
        labels = {row["id"]: row["label"] for row in csv.DictReader(handle) if row["split"] == split}
    rows = [json.loads(line) for line in (work / f"verdicts-{split}.jsonl").read_text("utf-8").splitlines()]
    if sorted(row["id"] for row in rows) != sorted(labels):
        raise SystemExit("The verdicts do not match the selected patches. Finish the run first.")
    with open(HERE / f"results-{split}.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(FIELDS)
        for row in sorted(rows, key=lambda row: (int(row["id"].split("-")[0]), row["id"])):
            report = row.get("report", {})
            results = Counter(item["result"] for item in report.get("breaks", []))
            reasons = report["verdict"]["reasons"] if report else []
            rule = report["verdict"]["rule"] if report else ""
            writer.writerow([row["id"], labels[row["id"]], row["verdict"], rule, results["caught"],
                             results["not caught"], results["timed out"], results["invalid"],
                             len(reasons) if rule == 6 else 0, row["seconds"]])


def load(split: str) -> list[dict]:
    with open(HERE / f"results-{split}.csv", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def score(row: dict) -> float:
    caught, missed = int(row["caught"]), int(row["not_caught"])
    return caught / (caught + missed)


def flagged(row: dict, threshold: float, lines: bool = True, breaks: bool = True) -> bool:
    if row["rule"] == "6" and lines:
        return True
    return breaks and int(row["caught"]) + int(row["not_caught"]) > 0 and score(row) < threshold


def usable(rows: list[dict]) -> list[dict]:
    return [row for row in rows if row["rule"] in ("6", "8", "9")]


def rates(rows: list[dict], decide) -> tuple[int, int, int, int]:
    wrong = [row for row in rows if row["label"] == "wrong"]
    correct = [row for row in rows if row["label"] == "correct"]
    return sum(map(decide, wrong)), len(wrong), sum(map(decide, correct)), len(correct)


def show(count: int, total: int) -> str:
    """A share with its 95% Wilson interval."""
    if not total:
        return "0 of 0"
    z, share = 1.96, count / total
    middle = (share + z * z / (2 * total)) / (1 + z * z / total)
    half = z * math.sqrt(share * (1 - share) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return f"{count} of {total} = {share:.0%} ({max(0, middle - half):.0%} to {min(1, middle + half):.0%})"


def chance(a: int, wrong: int, b: int, correct: int) -> float:
    """Fisher's exact test: how often luck alone gives at least this much detection."""
    total, chosen = wrong + correct, a + b
    return sum(math.comb(wrong, k) * math.comb(correct, chosen - k)
               for k in range(a, min(wrong, chosen) + 1) if chosen - k <= correct) / math.comb(total, chosen)


def calibrate() -> float:
    rows = usable(load("calibration"))
    table = []
    for step in range(1, 21):
        threshold = step / 20
        a, wrong, b, correct = rates(rows, lambda row: flagged(row, threshold))
        table.append((a / wrong - b / correct, -threshold, threshold, a, b))
        print(f"threshold {threshold:.2f}: wrong flagged {a}/{wrong}, correct flagged {b}/{correct}, "
              f"difference {a / wrong - b / correct:+.2f}")
    best = max(table)[2]
    (HERE / "threshold.json").write_text(json.dumps({"threshold": best, "chosen_on": "calibration"}) + "\n")
    return best


def summary(split: str, threshold: float) -> None:
    everything = load(split)
    rows = usable(everything)
    print(f"\n== {split}, threshold {threshold:.2f} ==")
    print("Verdict rules:", dict(Counter(f"{row['verdict_at_0.8']} rule {row['rule']}" for row in everything)))
    print(f"No usable verdict: {show(len(everything) - len(rows), len(everything))}")
    versions = {
        "All checks": lambda row: flagged(row, threshold),
        "All checks at the original 0.80": lambda row: flagged(row, 0.8),
        "Only lines no test runs": lambda row: flagged(row, threshold, breaks=False),
        "Only the share of breaks caught": lambda row: flagged(row, threshold, lines=False),
    }
    for name, decide in versions.items():
        a, wrong, b, correct = rates(rows, decide)
        print(f"{name}\n  wrong flagged:   {show(a, wrong)}\n  correct flagged: {show(b, correct)}\n"
              f"  probability by luck alone: {chance(a, wrong, b, correct):.3f}")
    a, wrong, b, correct = rates(rows, versions["All checks"])
    print(f"Wrong patches among Strong verdicts: {show(wrong - a, wrong - a + correct - b)}")
    print(f"Wrong patches among all (trust passing tests): {show(wrong, wrong + correct)}")
    for label in ("wrong", "correct"):
        scores = [score(row) for row in rows if row["label"] == label and int(row["caught"]) + int(row["not_caught"])]
        print(f"Share of breaks caught, {label}: median {statistics.median(scores):.2f}")
    times = [float(row["seconds"]) for row in everything]
    print(f"Seconds per patch: median {statistics.median(times):.0f}, slowest {max(times):.0f}")


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "calibrate":
        collect("calibration", Path(sys.argv[2]))
        summary("calibration", calibrate())
    else:
        limit = json.loads((HERE / "threshold.json").read_text())["threshold"]
        if action == "test":
            collect("test", Path(sys.argv[2]))
        else:
            summary("calibration", limit)
        summary("test", limit)

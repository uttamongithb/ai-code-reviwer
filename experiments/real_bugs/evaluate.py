"""Step 3: compare verdicts with labels.

python evaluate.py collect WORK_FOLDER   save results.csv, then print the results
python evaluate.py report                print the results again from the saved files
"""

import csv
import json
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE.parent / "pilot"))
from evaluate import chance, show  # noqa: E402  (the pilot's interval and luck calculations)

THRESHOLD = 0.8  # PatchProof's default. It was not tuned for this experiment.


def collect(work: Path) -> None:
    with open(HERE / "labels.csv", encoding="utf-8") as handle:
        labels = list(csv.DictReader(handle))
    with open(HERE / "results.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "bug", "label", "verdict", "rule", "caught", "not_caught", "timed_out",
                         "invalid", "lines_not_run", "seconds", "reasons"])
        for item in labels:
            row = json.loads((work / "verdicts" / f"{item['id']}.json").read_text())
            report = row.get("report", {})
            results = Counter(entry["result"] for entry in report.get("breaks", []))
            verdict = report.get("verdict", {"rule": "", "reasons": [row.get("error", "")]})
            writer.writerow([item["id"], item["bug"], item["label"], row["verdict"], verdict["rule"],
                             results["caught"], results["not caught"], results["timed out"], results["invalid"],
                             len(verdict["reasons"]) if verdict["rule"] == 6 else 0, row["seconds"],
                             " | ".join(verdict["reasons"])])


def low_score(row: dict) -> bool:
    caught, missed = int(row["caught"]), int(row["not_caught"])
    return caught + missed > 0 and caught / (caught + missed) < THRESHOLD


def report() -> None:
    with open(HERE / "results.csv", encoding="utf-8") as handle:
        everything = list(csv.DictReader(handle))
    print("Verdicts:", dict(Counter(f"{row['label']}: {row['verdict']} rule {row['rule']}" for row in everything)))
    rows = [row for row in everything if row["verdict"] in ("STRONG", "WEAK")]
    print(f"No Strong or Weak verdict: {show(len(everything) - len(rows), len(everything))}")
    versions = {
        "All checks": lambda row: row["verdict"] == "WEAK",
        "Without deliberate breaks": lambda row: row["verdict"] == "WEAK" and row["rule"] != "8",
        "Only lines no test runs": lambda row: row["rule"] == "6",
        "Only the share of breaks caught": low_score,
    }
    difference = {}
    for name, decide in versions.items():
        wrong = [decide(row) for row in rows if row["label"] == "wrong"]
        correct = [decide(row) for row in rows if row["label"] == "correct"]
        difference[name] = sum(wrong) / len(wrong) - sum(correct) / len(correct)
        print(f"{name}\n  wrong flagged:   {show(sum(wrong), len(wrong))}\n"
              f"  correct flagged: {show(sum(correct), len(correct))}\n"
              f"  difference {difference[name]:+.2f}, probability by luck alone: "
              f"{chance(sum(wrong), len(wrong), sum(correct), len(correct)):.3f}")
    keep = difference["All checks"] > difference["Without deliberate breaks"]
    print("Rule set before the run: deliberate breaks", "stay in" if keep else "leave", "the verdict")

    print("\nBy bug: wrong flagged, correct flagged")
    bugs = defaultdict(lambda: {"wrong": [], "correct": []})
    for row in rows:
        bugs[row["bug"]][row["label"]].append(row["verdict"] == "WEAK")
    for bug, group in sorted(bugs.items()):
        print(f"  {bug}: {sum(group['wrong'])}/{len(group['wrong'])}, {sum(group['correct'])}/{len(group['correct'])}")
    times = [float(row["seconds"]) for row in everything]
    print(f"Seconds per patch: median {statistics.median(times):.0f}, slowest {max(times):.0f}")


if __name__ == "__main__":
    if sys.argv[1] == "collect":
        collect(Path(sys.argv[2]))
    report()

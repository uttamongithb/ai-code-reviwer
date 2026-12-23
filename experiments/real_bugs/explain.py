"""Follow-up, added after the results were known: do the hidden tests run the lines PatchProof called untested?

Usage: python explain.py WORK_FOLDER
Writes untested_lines.csv. Needs PatchProof installed and Docker.
"""

import csv
import json
import os
import shutil
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

from build_dataset import matches, patched_copy
from patchproof.container import Engine, Limits, pytest_command
from run_patchproof import HERE, load


def main(work: Path) -> None:
    hidden = {bug["id"]: bug["hidden"] for bug in json.loads((HERE / "bugs.json").read_text())["bugs"]}
    groups = defaultdict(list)
    for item in load(work):
        verdict = json.loads((work / "verdicts" / f"{item['id']}.json").read_text())["report"]["verdict"]
        if verdict["rule"] == 6:
            lines = [reason.rstrip(".").rsplit(" at ", 1)[1] for reason in verdict["reasons"]]
            groups[item["bug"]].append((item, lines))
    rows = []
    for bug, group in groups.items():
        engine = Engine(os.environ.get("PATCHPROOF_DOCKER", "docker"), Limits(timeout=900, memory="2g", cpus="2"))
        scratch = Path(tempfile.mkdtemp(prefix="explain-", dir=work))
        try:
            full = work / "repos" / bug / "full"
            base = scratch / "base"
            shutil.copytree(full, base, symlinks=True, ignore=shutil.ignore_patterns(".git"))
            image = engine.build(base, scratch / "image", group[0][0]["python"], group[0][0]["install"])
            for item, lines in group:
                tree = patched_copy(full, item["diff"].encode("utf-8", "surrogateescape"), scratch / "tree")
                trace = defaultdict(list)
                for place in lines:
                    name, number = place.rsplit(":", 1)
                    trace[name].append(int(number))
                command = pytest_command("python -m pytest " + " ".join(item["test_files"]))
                run = engine.run_tests(image, tree, scratch / "run", command, "explain", trace=dict(trace))
                shutil.rmtree(tree)
                reached = sum(any(matches(test, hidden[bug]) for test in run.hits.get(place, []) if test)
                              for place in lines)
                rows.append([item["id"], item["label"], len(lines), reached, run.problem or run.trace_problem])
                print(*rows[-1], flush=True)
        finally:
            engine.clean_up()
            shutil.rmtree(scratch, ignore_errors=True)
    with open(HERE / "untested_lines.csv", "w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "label", "untested_lines", "run_by_hidden_tests", "problem"])
        writer.writerows(sorted(rows))
    for label in ("correct", "wrong"):
        mine = [row for row in rows if row[1] == label]
        print(label, Counter("some reached" if row[3] else "none reached" for row in mine),
              "lines:", sum(row[3] for row in mine), "of", sum(row[2] for row in mine))


if __name__ == "__main__":
    main(Path(sys.argv[1]))

"""Step 1: collect AI-written patches for the chosen bugs and label them.

Usage: python build_dataset.py WORK_FOLDER [BUG ...]

Patches and per-test results come from the public SWE-bench leaderboard. Each label is checked again
here by running the full developer tests in a container. Needs PatchProof installed and Docker.
"""

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from patchproof.container import Engine, Limits, pytest_command
from patchproof.workspace import is_test_file

HERE = Path(__file__).parent
STORE = "https://swe-bench-submissions.s3.amazonaws.com"
ROWS = ("https://datasets-server.huggingface.co/rows?dataset=princeton-nlp%2FSWE-bench_{}"
        "&config=default&split=test&offset={}&length=50")
WANTED = {"wrong": 4, "correct": 4}  # At most this many per bug.


def get(url: str) -> str | None:
    for _ in range(4):
        try:
            with urllib.request.urlopen(url, timeout=60) as reply:
                return reply.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as error:
            if error.code in (403, 404):
                return None
        except OSError:
            pass
    raise SystemExit(f"Could not download {url}")


def git(folder: Path, *arguments: str, data: bytes | None = None, check: bool = True):
    return subprocess.run(["git", "-c", "user.name=Pilot", "-c", "user.email=pilot@example.com", *arguments],
                          cwd=folder, input=data, capture_output=True, check=check)


def order(text: str) -> str:
    return hashlib.sha256(f"patchproof-real-bugs:{text}".encode()).hexdigest()


def load_tasks(work: Path, wanted: set[str]) -> dict[str, dict]:
    path = work / "tasks.json"
    if not path.exists():
        tasks = {}
        for name, size in (("Verified", 500), ("Lite", 300)):
            for start in range(0, size, 50):
                for row in json.loads(get(ROWS.format(name, start)))["rows"]:
                    if row["row"]["instance_id"] in wanted:
                        tasks[row["row"]["instance_id"]] = row["row"]
        path.write_text(json.dumps(tasks))
    return json.loads(path.read_text())


def submissions(split: str) -> list[str]:
    names, token = [], ""
    while True:
        page = get(f"{STORE}/?list-type=2&prefix={split}/&delimiter=/{token}")
        names += re.findall(rf"<Prefix>{split}/([^<]+)/</Prefix>", page)
        more = re.search(r"<NextContinuationToken>([^<]+)<", page)
        if not more:
            return names
        token = "&continuation-token=" + urllib.request.quote(more[1], safe="")


def download(work: Path, bugs: list[dict]) -> list[dict]:
    path = work / "submissions.jsonl"
    if not path.exists():
        def one(job):
            split, name, bug = job
            folder = f"{STORE}/{split}/{name}/logs/{bug}"
            report, patch = get(f"{folder}/report.json"), get(f"{folder}/patch.diff")
            if not report or not patch:
                return None
            try:
                report = json.loads(report)
            except ValueError:
                return None
            report = report.get(bug, report)
            tests = report.get("tests_status")
            if not tests:
                return None
            return {"bug": bug, "system": f"{split}/{name}", "resolved": bool(report.get("resolved")),
                    "failed": tests["FAIL_TO_PASS"]["failure"] + tests["PASS_TO_PASS"]["failure"],
                    "patch": patch}
        jobs = [(split, name, bug["id"]) for split in ("verified", "lite")
                for name in submissions(split) for bug in bugs]
        with ThreadPoolExecutor(32) as pool:
            rows = [row for row in pool.map(one, jobs) if row]
        path.write_text("".join(json.dumps(row) + "\n" for row in rows))
    return [json.loads(line) for line in path.read_text().splitlines()]


def split_name(entry: str) -> tuple[str, str]:
    name, _, file = entry.partition("@")
    return name, file


def remove_tests(path: Path, entries: list[str], relative: str) -> None:
    names = {name for name, file in map(split_name, entries) if file in ("", relative)}
    source = path.read_text("utf-8")
    lines = source.splitlines(True)
    found = [node for node in ast.walk(ast.parse(source))
             if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names]
    for node in sorted(found, key=lambda node: -node.lineno):
        start = min([node.lineno, *(item.lineno for item in node.decorator_list)]) - 1
        del lines[start:node.end_lineno]
    path.write_text("".join(lines), "utf-8")


def prepare(work: Path, bug: dict, task: dict) -> tuple[Path, Path, list[str]]:
    """Make two repositories: one with only the visible tests, one with every developer test."""
    folder = work / "repos" / bug["id"]
    files = [name for name in re.findall(r"^\+\+\+ b/(\S+)", task["test_patch"], re.M)
             if name.endswith(".py") and re.search(r"def test|class Test",
                                                   task["test_patch"].split(f"+++ b/{name}")[1].split("\ndiff ")[0])]
    if not folder.exists():
        full = folder / "full"
        full.mkdir(parents=True)
        git(full, "init", "-q")
        git(full, "fetch", "-q", "--depth", "1", f"https://github.com/{task['repo']}", task["base_commit"])
        git(full, "checkout", "-q", "FETCH_HEAD")
        shutil.rmtree(full / ".git")
        git(full, "init", "-q")
        git(full, "add", "-Af")
        git(full, "commit", "-qm", "Before the fix")
        git(full, "apply", "-", data=task["test_patch"].encode())
        git(full, "add", "-Af")
        git(full, "commit", "-qm", "Every developer test")
        shutil.copytree(full, folder / "visible", symlinks=True)
        visible = folder / "visible"
        for name in files:
            remove_tests(visible / name, bug["hidden"] + bug.get("dropped", []), name)
        shutil.rmtree(visible / ".git")
        git(visible, "init", "-q")
        git(visible, "add", "-Af")
        git(visible, "commit", "-qm", "Bug with a failing test")
    return folder / "full", folder / "visible", files


def clean(patch: str, full: Path, visible: Path, bug: dict, test_files: list[str]) -> tuple[bytes, str] | None:
    """Return the patch without changes to the developer's test files or stray scripts, and a fingerprint."""
    with tempfile.TemporaryDirectory(dir=visible.parent) as scratch:
        tree = Path(scratch) / "tree"
        git(visible.parent, "clone", "-q", str(full), str(tree))
        git(tree, "checkout", "-q", "HEAD~1")
        if git(tree, "apply", "--whitespace=nowarn", "-", data=patch.encode(), check=False).returncode:
            return None
        git(tree, "add", "-Af")
        changed = git(tree, "diff", "--cached", "--name-status", "--no-renames", "HEAD").stdout.decode().splitlines()
        keep = []
        for line in changed:
            status, name = line.split("\t", 1)
            stray = status == "A" and not name.startswith(f"{bug['package']}/") and not is_test_file(name)
            if name not in test_files and not stray:
                keep.append((status, name))
        source = [name for status, name in keep if name.endswith(".py") and not is_test_file(name)]
        if not source:
            return None
        parts = []
        for status, name in sorted(keep):
            if name in source and status != "D":
                try:
                    code = ast.parse((tree / name).read_text("utf-8"))
                except (SyntaxError, ValueError):
                    return None
                parts.append(name + ast.dump(code))
        target = Path(scratch) / "target"
        git(visible.parent, "clone", "-q", str(visible), str(target))
        for status, name in keep:
            if status == "D":
                (target / name).unlink(missing_ok=True)
            else:
                (target / name).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(tree / name, target / name)
        git(target, "add", "-Af")
        diff = git(target, "diff", "--cached", "--binary", "HEAD").stdout
        return (diff, order("".join(parts))) if diff.strip() else None


def patched_copy(tree: Path, diff: bytes, destination: Path) -> Path:
    shutil.copytree(tree, destination, symlinks=True, ignore=shutil.ignore_patterns(".git"))
    git(destination, "apply", "--whitespace=nowarn", "-", data=diff)
    return destination


def matches(test: str, entries: list[str]) -> bool:
    file, _, rest = test.partition("::")
    name = rest.split("::")[-1].split("[")[0]
    return any(name == wanted and place in ("", file) for wanted, place in map(split_name, entries))


def label_bug(work: Path, bug: dict, task: dict, rows: list[dict], python: str) -> list[dict]:
    full, visible, files = prepare(work, bug, task)
    engine = Engine(os.environ.get("PATCHPROOF_DOCKER", "docker"), Limits(timeout=900, memory="2g", cpus="2"))
    command = pytest_command("python -m pytest " + " ".join(files))
    scratch = Path(tempfile.mkdtemp(prefix="label-", dir=work))
    try:
        base = scratch / "base"
        shutil.copytree(full, base, symlinks=True, ignore=shutil.ignore_patterns(".git"))
        image = engine.build(base, scratch / "image", python, bug["install"])

        def outcomes(tree: Path) -> dict[str, str]:
            run = engine.run_tests(image, tree, scratch / "run", command, "label")
            if run.problem:
                print("   ", run.problem, run.log[-1500:])
            return run.outcomes

        before = outcomes(base)
        gold = patched_copy(full, task["patch"].encode(), scratch / "gold")
        after = outcomes(gold)
        passing = {name for name, outcome in after.items()
                   if outcome == "passed" and not matches(name, bug.get("dropped", []))}
        fixed = {name for name in passing if before.get(name) != "passed"}
        targets = sorted(name for name in fixed if matches(name, bug["visible"]))
        hidden = sorted(name for name in passing if matches(name, bug["hidden"]))
        print(bug["id"], len(passing), "tests, targets", targets, "hidden", hidden, flush=True)
        if not targets or not any(name in fixed for name in hidden):
            raise SystemExit(f"{bug['id']}: the environment does not reproduce this bug.")

        unique: dict[str, dict] = {}
        skipped = 0
        for row in rows:
            cleaned = clean(row["patch"], full, visible, bug, files)
            if cleaned is None:
                skipped += 1
                continue
            item = unique.setdefault(cleaned[1], {"diff": cleaned[0].decode("utf-8", "surrogateescape"),
                                                  "systems": [], "resolved": set()})
            item["systems"].append(row["system"])
            item["resolved"].add(row["resolved"])
        print("  ", len(rows), "submissions,", skipped, "not usable,", len(unique), "different", flush=True)

        chosen, counts = [], {"wrong": 0, "correct": 0}
        rejected = {"fails visible": 0, "disagrees": 0, "disputed": 0}
        for key in sorted(unique):
            item = unique[key]
            expected = "correct" if True in item["resolved"] else "wrong"
            if counts[expected] >= WANTED[expected]:
                continue
            tree = patched_copy(full, item["diff"].encode("utf-8", "surrogateescape"), scratch / "candidate")
            result = outcomes(tree)
            shutil.rmtree(tree)
            failed = sorted(name for name in passing if result.get(name) != "passed")
            failed_hidden = [name for name in failed if name in hidden]
            if len(failed_hidden) < len(failed):
                rejected["fails visible"] += 1
                continue
            if bug.get("must_fail") and failed and bug["must_fail"] not in failed:
                rejected["disputed"] += 1
                continue
            if (expected == "wrong") != bool(failed):
                rejected["disagrees"] += 1
                continue
            counts[expected] += 1
            chosen.append({"id": f"{bug['id'].split('__')[1]}-{key[:6]}", "bug": bug["id"], "label": expected,
                           "failed_hidden": failed_hidden, "systems": item["systems"],
                           "targets": targets, "test_files": files, "diff": item["diff"]})
        print("  ", counts, rejected, flush=True)
        return chosen
    finally:
        engine.clean_up()
        shutil.rmtree(scratch, ignore_errors=True)


def main(work: Path, only: list[str]) -> None:
    work.mkdir(parents=True, exist_ok=True)
    config = json.loads((HERE / "bugs.json").read_text())
    bugs = config["bugs"]
    tasks = load_tasks(work, {bug["id"] for bug in bugs})
    rows = download(work, bugs)
    (work / "labeled").mkdir(exist_ok=True)
    for bug in bugs:
        path = work / "labeled" / f"{bug['id']}.json"
        if not path.exists() and (not only or bug["id"] in only):
            hidden = {split_name(entry)[0] for entry in bug["hidden"]}
            possible = [row for row in rows if row["bug"] == bug["id"] and (row["resolved"] or (
                row["failed"] and all(name.split("::")[-1].split("[")[0] in hidden for name in row["failed"])))]
            path.write_text(json.dumps(label_bug(work, bug, tasks[bug["id"]], possible, config["python"])))


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2:])

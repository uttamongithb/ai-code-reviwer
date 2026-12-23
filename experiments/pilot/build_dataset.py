"""Step 1: turn published AI-written solutions into unlabeled patches.

Usage: python build_dataset.py WORK_FOLDER
Downloads the sources into WORK_FOLDER and writes candidates.jsonl there.
The AI-written code is only read here, never run.
"""

import ast
import gzip
import hashlib
import json
import re
import sys
import urllib.request
import zipfile
from pathlib import Path

SAMPLES = "https://github.com/evalplus/evalplus/releases/download/v0.1.0/{}_temp_0.0.zip"
TASKS = "https://github.com/evalplus/humanevalplus_release/releases/download/v0.1.10/HumanEvalPlus.jsonl.gz"
TASKS_SHA256 = "272720b90ac375502c8ed23cd791c2a93dfb22a911641a494da74a426c09f101"
MODELS = ["chatgpt", "gpt-4", "gpt-4-1106-preview", "code-llama-7b", "code-llama-13b", "code-llama-34b",
          "mistral-7b", "codegen-16b", "codegen2-16b", "codet5p-16b", "incoder-6b"]


def fetch(url: str, path: Path) -> Path:
    if not path.exists():
        urllib.request.urlretrieve(url, path)
    return path


def load_tasks(work: Path) -> dict[str, dict]:
    path = fetch(TASKS, work / "tasks.jsonl.gz")
    if hashlib.sha256(path.read_bytes()).hexdigest() != TASKS_SHA256:
        raise SystemExit("The task file has changed since this experiment was designed.")
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        return {task["task_id"]: task for task in map(json.loads, handle)}


def keep_needed_code(code: str, entry_point: str) -> str | None:
    """Drop unrelated extras that models append, such as demo code and unused functions."""
    try:
        body = ast.parse(code).body
    except (SyntaxError, ValueError):
        return None
    owners: dict[str, list[ast.stmt]] = {}
    for node in body:
        names = []
        if isinstance(node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            names = [node.name]
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            names = [part.id for part in ast.walk(node) if isinstance(part, ast.Name)
                     and isinstance(part.ctx, ast.Store)]
        for name in names:
            owners.setdefault(name, []).append(node)
    if entry_point not in owners:
        return None
    needed, queue = set(), [entry_point]
    while queue:
        for node in owners.get(queue.pop(), []):
            if id(node) not in needed:
                needed.add(id(node))
                queue += [part.id for part in ast.walk(node) if isinstance(part, ast.Name)]
    lines = code.splitlines()
    parts = [
        "\n".join(lines[min([node.lineno, *(d.lineno for d in getattr(node, "decorator_list", []))]) - 1:
                        node.end_lineno])
        for node in body if isinstance(node, (ast.Import, ast.ImportFrom)) or id(node) in needed
    ]
    return "\n\n\n".join(parts) + "\n"


def without_docstrings(code: str) -> str:
    tree = ast.parse(code)
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and isinstance(body[0], ast.Expr) \
                and isinstance(body[0].value, ast.Constant):
            node.body = body[1:] or [ast.Pass()]
    return ast.dump(tree)


def main(work: Path) -> None:
    work.mkdir(parents=True, exist_ok=True)
    tasks = load_tasks(work)
    unique: dict[tuple[str, str], dict] = {}
    total = skipped = 0
    for model in MODELS:
        with zipfile.ZipFile(fetch(SAMPLES.format(model), work / f"{model}.zip")) as archive:
            for name in sorted(archive.namelist()):
                match = re.search(r"HumanEval_(\d+)/0\.py$", name)
                if not match:
                    continue
                total += 1
                task = f"HumanEval/{match[1]}"
                code = keep_needed_code(archive.read(name).decode("utf-8", "replace"), tasks[task]["entry_point"])
                if code is None:
                    skipped += 1
                    continue
                item = unique.setdefault((task, without_docstrings(code)), {
                    "id": f"{match[1]}-{hashlib.sha256(code.encode()).hexdigest()[:8]}",
                    "task": task, "models": [], "code": code})
                item["models"].append(model)
    items = sorted(unique.values(), key=lambda item: item["id"])
    with open(work / "candidates.jsonl", "w", encoding="utf-8") as handle:
        handle.writelines(json.dumps(item) + "\n" for item in items)
    print(f"{total} solutions, {skipped} without usable code, {len(items)} different candidates")


if __name__ == "__main__":
    main(Path(sys.argv[1]))

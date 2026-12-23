"""Step 2: run the visible and hidden tests. Runs untrusted code, so use a container:

docker run --rm --network none --read-only --tmpfs /tmp \\
  -v WORK_FOLDER:/data -v "$PWD/label.py:/label.py:ro" python:3.12-slim python /label.py

Writes /data/outcomes.jsonl. Hidden tests compare each solution with the reference solution.
"""

import copy
import gzip
import io
import json
import math
import multiprocessing
import sys
from concurrent.futures import ThreadPoolExecutor

LIMIT = 40


def same(got, expected, tolerance):
    number = (int, float)
    numbers = isinstance(got, number) and isinstance(expected, number) and \
        isinstance(got, bool) == isinstance(expected, bool)
    if type(got) is not type(expected) and not numbers:
        return False
    if got == expected:
        return True
    if numbers and (isinstance(got, float) or isinstance(expected, float)):
        return math.isnan(got) and math.isnan(expected) or \
            math.isclose(got, expected, rel_tol=1e-7, abs_tol=max(tolerance, 1e-6))
    if isinstance(expected, (list, tuple)):
        return len(got) == len(expected) and all(same(a, b, tolerance) for a, b in zip(got, expected))
    return False


def work(code, task, queue):
    sys.stdout = sys.stderr = io.StringIO()
    result = {"visible": False}
    try:
        scope = {}
        exec(code, scope)
        exec(task["test"], scope)
        solution = scope[task["entry_point"]]
        scope["check"](solution)
    except BaseException:
        queue.put(result)
        return
    result = {"visible": True, "hidden_tests": 0, "hidden_failures": 0}
    known = {}
    exec(task["prompt"] + task["canonical_solution"], known)
    inputs = task["plus_input"]
    if isinstance(inputs, str):
        inputs = eval(inputs, {"inf": math.inf, "nan": math.nan})
    for values in inputs:
        try:
            expected = known[task["entry_point"]](*copy.deepcopy(values))
        except BaseException:
            continue
        result["hidden_tests"] += 1
        try:
            got = solution(*copy.deepcopy(values))
            passed = same(got, expected, float(task["atol"]))
        except BaseException as error:
            got, passed = type(error).__name__, False
        if not passed:
            result["hidden_failures"] += 1
            result.setdefault("examples", [])
            if len(result["examples"]) < 3:
                result["examples"].append([repr(values)[:300], repr(expected)[:200], repr(got)[:200]])
    queue.put(result)


def run(item):
    queue = multiprocessing.Queue()
    process = multiprocessing.Process(target=work, args=(item["code"], tasks[item["task"]], queue))
    process.start()
    try:
        result = queue.get(timeout=LIMIT)
    except Exception:
        result = {"timed_out": True}
    process.kill()
    process.join()
    return {"id": item["id"], **result}


if __name__ == "__main__":
    with gzip.open("/data/tasks.jsonl.gz", "rt", encoding="utf-8") as handle:
        tasks = {task["task_id"]: task for task in map(json.loads, handle)}
    with open("/data/candidates.jsonl", encoding="utf-8") as handle:
        candidates = [json.loads(line) for line in handle]
    candidates += [{"id": f"reference:{name}", "task": name, "code": task["prompt"] + task["canonical_solution"]}
                   for name, task in tasks.items()]
    multiprocessing.set_start_method("fork")
    with ThreadPoolExecutor(2) as pool, open("/data/outcomes.jsonl", "w", encoding="utf-8") as output:
        for outcome in pool.map(run, candidates):
            output.write(json.dumps(outcome) + "\n")

"""Run a full review: prepare the code, run the tests, and collect the evidence."""

from __future__ import annotations

import hashlib
import shutil
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, fields, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from patchproof import __version__, breaks, checks, testdiff, workspace
from patchproof.container import (
    PYTEST_VERSION, Engine, SetupError, base_image, clean_text, pytest_command, stop_at_first_failure,
)
from patchproof.findings import exit_code, find, place
from patchproof.models import EXIT_BROKEN, EXIT_UNFINISHED, Check, Evidence, Report, TestRun, UserError

REPRODUCE, REGRESSIONS = "Reproducing the bug", "Checking the other tests"
TEST_CHANGES, BREAKS = "Looking for weakened tests", "Checking the changed lines"


def review(
    *, repo: Path, base: str, diff_data: bytes, diff_name: str, test_command: str,
    targets: list[str], engine: Engine, repeat: int, python: str, install: str | None,
    budget: float = 600, max_breaks: int = 50, workers: int = 1,
    progress: Callable[[str], None] = lambda message: None,
) -> Report:
    started = time.monotonic()
    command = pytest_command(test_command)
    commit = workspace.resolve_commit(repo, base)
    root = workspace.repo_root(repo)
    if not diff_data.strip():
        raise UserError("The diff is empty.")
    report = Report(
        repo_name=root.name, base_commit=commit, diff_name=diff_name,
        diff_sha256=hashlib.sha256(diff_data).hexdigest(),
        settings={
            "test_command": test_command, "targets": targets, "repeat": repeat, "python": python,
            "install": install, "timeout": engine.limits.timeout,
            "memory": engine.limits.memory, "cpus": engine.limits.cpus,
            "budget": budget, "max_breaks": max_breaks, "workers": workers,
        },
        environment={"patchproof": __version__},
        started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
    if workspace.has_uncommitted_changes(root):
        report.notes.append("The repository has uncommitted changes. They were not tested.")

    evidence = Evidence()
    # resolve() matters on macOS, where the temporary folder is behind a link.
    scratch = Path(tempfile.mkdtemp(prefix="patchproof-")).resolve()
    try:
        _collect(report, evidence, scratch, root, commit, diff_data, command, targets,
                 engine, repeat, python, install, budget, max_breaks, progress, workers)
    finally:
        engine.clean_up()
        shutil.rmtree(scratch, ignore_errors=True)

    report.not_checked = [
        {"name": check.name, "reason": check.summary}
        for check in report.checks if check.status == "SKIP"
    ]
    report.untested_lines = evidence.untested_lines
    report.findings = find(evidence)
    report.exit_code = exit_code(report.findings)
    report.next_step = _next_step(report, evidence)
    report.duration = time.monotonic() - started
    return _clean(report)


def _clean(value):
    """Remove control codes and likely secrets from everything that a report can show."""
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, list):
        return [_clean(item) for item in value]
    if isinstance(value, dict):
        return {_clean(key): _clean(item) for key, item in value.items()}
    if is_dataclass(value):
        for item in fields(value):
            setattr(value, item.name, _clean(getattr(value, item.name)))
    return value


def _collect(report, evidence, scratch, root, commit, diff_data, command, targets,
             engine, repeat, python, install, budget, max_breaks, progress, workers=1) -> None:
    base = scratch / "base"
    workspace.export_commit(root, commit, base, scratch)
    try:
        diff = workspace.load_diff(diff_data, base)
        report.source_files, report.test_files = diff.source_files, diff.test_files
        if any(path.rsplit("/", 1)[-1] == "conftest.py" for path in diff.files):
            report.notes.append("The diff changes a conftest.py file. Such files run inside the "
                                "tests and can change how results are reported, so read them "
                                "before trusting the results.")
        if not diff.files:
            raise workspace.DiffError("It does not change any files.")

        def variant(name: str, files: list[str]) -> Path:
            tree = scratch / name
            shutil.copytree(base, tree, symlinks=True)
            workspace.apply_files(tree, diff, files)
            return tree

        # Source and test changes are separated so each can be judged on its own.
        source_only = variant("source-only", diff.source_files) if diff.source_files else base
        tests_only = variant("tests-only", diff.test_files) if diff.test_files else base
        if not diff.test_files:
            patched = source_only
        elif not diff.source_files:
            patched = tests_only
        else:
            patched = variant("patched", diff.files)
    except workspace.DiffError as error:
        evidence.diff_error = str(error)
        for name in (REPRODUCE, REGRESSIONS, TEST_CHANGES, BREAKS):
            report.checks.append(Check(name, "SKIP", "The diff does not apply."))
        return

    if not diff.source_files:
        report.notes.append("The diff changes only test files.")

    engine.check()
    if getattr(engine, "rootless", None) is False:
        report.notes.append("Docker is running as root on this machine. If a container escape "
                            "happened, the attacker would get root here. Rootless Docker or "
                            "Podman reduces that risk.")
    progress("Installing dependencies")
    try:
        # Only the original commit is installed. A patch's own build code must not run with
        # network access, so a patch that changes dependency files is tested in the original
        # environment, and the report says so.
        old_image = engine.build(base, scratch / "image-base", python, install)
        new_image = old_image
        if diff.changes_dependencies:
            report.notes.append("The diff changes dependency files. PatchProof does not install "
                                "them, because that would run the patch's own build code with "
                                "network access. The patched code was tested with the original "
                                "dependencies. If a test fails because a package is missing, the "
                                "gap may come from this, not from the patch.")
    except SetupError as error:
        evidence.run_problems.append(str(error))
        report.runs.append(TestRun("Install dependencies", problem=str(error), log=error.log))
        for name in (REPRODUCE, REGRESSIONS):
            report.checks.append(Check(name, "ERROR", str(error)))
        report.checks.append(_test_change_check(report, evidence, base, patched, diff, None, None))
        report.checks.append(Check(BREAKS, "SKIP", "The tests could not run."))
        return
    report.environment["image"] = base_image(python)
    report.environment["pytest"] = PYTEST_VERSION
    report.environment["python"] = engine.python_version(new_image)
    report.environment["packages"] = engine.packages(new_image)

    done: dict[Path, list[TestRun]] = {}

    def run(tree: Path, image: str, label: str) -> list[TestRun]:
        if tree not in done:
            done[tree] = []
            for number in range(1, repeat + 1):
                full_label = f"{label} (run {number} of {repeat})" if repeat > 1 else label
                result = engine.run_tests(image, tree, scratch / "run", command, full_label)
                done[tree].append(result)
                report.runs.append(result)
                if result.problem:
                    break
        return done[tree]

    # Check 1: does the target test fail before the patch and pass after it?
    progress(REPRODUCE)
    clock = time.monotonic()
    before = run(tests_only, old_image, "Original source with the diff's tests")
    after = run(patched, new_image, "Patched source with the diff's tests")
    problems = _problems(before + after)
    if not problems and not before[0].outcomes and not after[0].outcomes:
        problems = (["No tests could be loaded. A dependency may be missing; see --install."]
                    if after[0].collection_errors else ["pytest did not find any tests."])
    unstable: list[str] = []
    if problems:
        check = Check(REPRODUCE, "ERROR", problems[0])
    elif not targets:
        fixed = checks.newly_fixed(before[0], after[0])
        check = Check(REPRODUCE, "WARN", "No target test was given.")
        if fixed:
            check.findings = [f"Fails before and passes after: {name}" for name in fixed]
            report.next_step = f'Run again with --target "{fixed[0]}".'
    else:
        for target in targets:
            result = checks.compare_target(target, before[0], after[0])
            if not result.before and not result.after:
                raise UserError(f"No test matches --target '{target}'. "
                                "Use a name such as tests/test_auth.py::test_login.")
            evidence.targets.append(result)
        unstable = sorted({*checks.unstable_tests(before, targets), *checks.unstable_tests(after, targets)})
        check = _target_check(evidence.targets, unstable)
    if not problems:
        named = {name for item in evidence.targets for name in item.after}
        new_failures = [
            name for name, outcome in after[0].outcomes.items()
            if outcome in checks.BROKEN and before[0].outcome(name) != "passed" and name not in named
        ]
        if new_failures:
            report.notes.append("Other tests also fail after the patch, but did not pass before it: "
                                + ", ".join(new_failures[:10]))
    check.duration = time.monotonic() - clock
    report.checks.append(check)

    # Check 2: do the original tests still pass with the new source?
    progress(REGRESSIONS)
    clock = time.monotonic()
    old = run(base, old_image, "Original source with the original tests")
    new = run(source_only, new_image, "Patched source with the original tests")
    problems += [item for item in _problems(old + new) if item not in problems]
    if own := _problems(old + new):
        check = Check(REGRESSIONS, "ERROR", own[0])
    else:
        evidence.regressions, evidence.lost_tests = checks.compare_originals(old[0], new[0])
        shaky = sorted({*checks.unstable_tests(old), *checks.unstable_tests(new)})
        check = _regression_check(old[0], evidence, shaky)
        unstable += [name for name in shaky if name not in unstable]
        if old[0].collection_errors:
            report.notes.append("Some original test files could not be loaded before the patch: "
                                + ", ".join(old[0].collection_errors))
    check.duration = time.monotonic() - clock
    report.checks.append(check)

    evidence.run_problems, evidence.unstable = problems, unstable
    report.tests = _test_table(before[0], after[0], old[0], new[0])

    # Check 3: did the patch make the tests themselves weaker?
    progress(TEST_CHANGES)
    clock = time.monotonic()
    check = _test_change_check(report, evidence, base, patched, diff,
                               *((None, None) if problems else (old[0], after[0])))
    check.duration = time.monotonic() - clock
    report.checks.append(check)

    # Check 4: would the tests notice if the changed lines were wrong?
    progress(BREAKS)
    clock = time.monotonic()
    if problems or unstable:
        check = Check(BREAKS, "SKIP", "The tests did not give reliable results.")
    elif evidence.regressions or any(item.broken for item in evidence.targets):
        check = Check(BREAKS, "SKIP", "A test already fails after the patch.")
    else:
        check = _break_check(report, evidence, engine, new_image, base, patched, scratch, command,
                             diff, after[0], budget, max_breaks, progress, workers)
    check.duration = time.monotonic() - clock
    report.checks.append(check)


def _test_change_check(report, evidence, base: Path, patched: Path, diff, old: TestRun | None,
                       after: TestRun | None) -> Check:
    changes, unreadable = testdiff.compare_test_files(base, patched, diff.test_files)
    if old and after:
        explained = {change.file for change in changes}
        changes += checks.lost_from_suite(old, after, explained)
    report.test_changes = [asdict(change) for change in changes]
    evidence.weakened = [f"{item.description} ({item.file}:{item.line})" if item.line
                         else item.description for item in changes if item.weakens]
    for file in unreadable:
        evidence.run_problems.append(f"{file} could not be compared, so weakened tests may be missed.")
    findings = [f"{item.file}:{item.line} {item.description}" if item.line else item.description
                for item in sorted(changes, key=lambda item: not item.weakens)]
    if evidence.weakened:
        return Check(TEST_CHANGES, "WARN", "The patch makes the tests weaker.", findings=findings)
    if unreadable:
        return Check(TEST_CHANGES, "ERROR", "Some test files could not be compared.", findings=unreadable)
    if changes:
        return Check(TEST_CHANGES, "PASS", "Some assertions changed, but none became weaker.",
                     findings=findings)
    return Check(TEST_CHANGES, "PASS", "No test was removed, skipped, or weakened.")


def _break_check(report, evidence, engine, image, base, patched, scratch, command, diff,
                 passing_run: TestRun, budget: float, max_breaks: int, progress,
                 workers: int = 1) -> Check:
    deadline = time.monotonic() + budget

    def stop(reason: str, status: str = "ERROR") -> Check:
        evidence.breaks_problem = reason
        return Check(BREAKS, status, reason)

    files, unreadable = breaks.analyze_files(base, patched, diff.source_files, diff.data)
    other = [name for name in diff.source_files if not name.endswith(".py")]
    if other:
        report.notes.append("Changes in these files were not broken on purpose: " + ", ".join(other))
    if unreadable:
        return stop("These files could not be read, so no breaks were made: " + ", ".join(unreadable))
    if not any(file.statements or file.breaks for file in files):
        return stop("The patch has no changed Python code to break.", "SKIP")

    # First find out which tests run each changed line.
    trace = {file.path: sorted({line for start, end in file.statements for line in range(start, end + 1)})
             for file in files}
    traced = engine.run_tests(image, patched, scratch / "run", command, "Patched source, tracking changed lines",
                              trace=trace)
    report.runs.append(traced)
    if traced.problem:
        return stop(f"Tracking the changed lines failed: {traced.problem}")
    if traced.trace_problem:
        return stop(f"The changed lines could not be tracked: {traced.trace_problem}. Try --python 3.12.")
    passing = [name for name, outcome in passing_run.outcomes.items() if outcome == "passed"]
    if any(traced.outcome(name) != "passed" for name in passing):
        return stop("The tests gave different results while lines were being tracked.")

    def tests_for(path: str, start: int, end: int) -> list[str]:
        names = {name for line in range(start, end + 1) for name in traced.hits.get(f"{path}:{line}", [])}
        # An empty name means the line ran while files were loading, so any test may depend on it.
        return passing if "" in names else [name for name in passing if name in names]

    # No test can notice a break in a line that no test runs, so only try the others.
    selected: dict[int, list[str]] = {}
    for file in files:
        evidence.untested_lines += breaks.line_groups(
            file, [item for item in file.statements if not tests_for(file.path, *item)])
        for item in file.breaks:
            # The smallest statement around the break decides which tests can notice it.
            around = min(((end - start, start, end) for start, end in file.statements
                          if start <= item.line <= end), default=None)
            selected[id(item)] = tests_for(file.path, *around[1:]) if around else passing
        file.breaks = [item for item in file.breaks if selected[id(item)]]

    chosen = breaks.choose(files, max_breaks)
    available = sum(len(file.breaks) for file in files)
    if len(chosen) < available:
        report.notes.append(f"Only {len(chosen)} of {available} possible breaks were tried (--max-breaks).")
    quick = stop_at_first_failure(command)
    # A slow break is usually an endless loop, so do not wait for the full time limit.
    limit = min(engine.limits.timeout, max(10.0, traced.duration * 3))
    reliable: dict[tuple[str, ...], bool] = {}  # Whether some tests also pass without the others.

    def attempt(select: list[str], run_dir: Path, item: breaks.Break | None = None) -> str:
        run = engine.run_tests(image, patched, run_dir, quick, "", select=select,
                               replace={item.file: item.source} if item else None, timeout=limit)
        return _break_result(run, select)

    def process(item: breaks.Break) -> bool:
        """Try one break. Returns False when the time budget ran out first."""
        if time.monotonic() >= deadline:
            return False
        select = selected[id(item)]
        # Each attempt needs its own folder, because attempts can run at the same time.
        item.result = attempt(select, scratch / f"break-{uuid.uuid4().hex[:10]}", item)
        if item.result == breaks.CAUGHT and len(select) < len(passing):
            # A test that needs the other tests to run first would fail here even without the break.
            group = tuple(select)
            if group not in reliable:
                alone = attempt(select, scratch / f"alone-{uuid.uuid4().hex[:10]}")
                reliable[group] = alone == breaks.NOT_CAUGHT
            if not reliable[group]:
                select = passing
                item.result = attempt(select, scratch / f"break-{uuid.uuid4().hex[:10]}", item)
        item.tests_run = len(select)
        return True

    processed: set[int] = set()
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futures = {pool.submit(process, item): item for item in chosen}
        finished = 0
        for future in as_completed(futures):
            finished += 1
            if future.result():
                processed.add(id(futures[future]))
            if finished % 10 == 0:
                progress(f"{BREAKS} ({finished} of {len(chosen)})")
    unfinished = len(chosen) - len(processed)
    for item in chosen:
        if id(item) not in processed:
            continue
        report.breaks.append({
            "file": item.file, "line": item.line, "original": item.original, "changed": item.changed,
            "result": item.result, "tests_run": item.tests_run, "hint": item.hint,
        })

    results = [item["result"] for item in report.breaks]
    caught, missed = results.count(breaks.CAUGHT), results.count(breaks.NOT_CAUGHT)
    evidence.breaks_caught = caught
    evidence.missed_breaks = [
        f"{item['file']}:{item['line']}: '{item['original']}' changed to '{item['changed']}'"
        for item in report.breaks if item["result"] == breaks.NOT_CAUGHT]
    left_out = [f"{results.count(kind)} {kind}" for kind in (breaks.TIMED_OUT, breaks.INVALID)
                if kind in results]
    if left_out:
        report.notes.append("Breaks without a usable result: " + ", ".join(left_out) + ".")
    findings = [f"{place(item)}: no test runs this changed code" for item in evidence.untested_lines]
    findings += evidence.missed_breaks
    if unfinished:
        check = stop(f"The time budget ran out with {unfinished} of {len(chosen)} breaks left. "
                     "Increase --budget or lower --max-breaks.")
        check.findings = findings
        return check
    if not caught + missed and (chosen or not findings):
        check = stop("No deliberate break gave a usable result." if chosen else
                     "The changed lines have nothing to break on purpose.")
        check.findings = findings
        return check
    if not findings:
        return Check(BREAKS, "PASS", "Tests run all the changed code and caught "
                                     f"{'the only' if caught == 1 else f'all {caught}'} deliberate "
                                     f"{'break' if caught == 1 else 'breaks'}.")
    summary = " ".join(item.text for item in find(evidence) if item.kind in ("untested_lines", "missed_breaks"))
    return Check(BREAKS, "WARN", summary, findings=findings)


def _break_result(run: TestRun, select: list[str]) -> str:
    if run.timed_out:
        return breaks.TIMED_OUT
    if run.collection_errors or any(run.outcomes.get(name) in checks.BROKEN for name in select):
        return breaks.CAUGHT
    if run.problem or any(run.outcomes.get(name) != "passed" for name in select):
        return breaks.INVALID
    return breaks.NOT_CAUGHT


def _problems(runs: list[TestRun]) -> list[str]:
    return list(dict.fromkeys(f"{run.label}: {run.problem}" for run in runs if run.problem))


def _target_check(results, unstable: list[str]) -> Check:
    findings = [
        f"{item.target}: before {_summary(item.before)}, after {_summary(item.after)}"
        for item in results
    ]
    if unstable:
        return Check(REPRODUCE, "ERROR", "Target tests gave different results in identical runs.",
                     findings=findings)
    if any(item.broken for item in results):
        return Check(REPRODUCE, "FAIL", "A target test fails after the patch.", findings=findings)
    if not all(item.fixed for item in results):
        return Check(REPRODUCE, "ERROR", "A target test did not run after the patch.", findings=findings)
    if not all(item.reproduced for item in results):
        return Check(REPRODUCE, "WARN", "A target test did not fail before the patch.", findings=findings)
    return Check(REPRODUCE, "PASS", "The target tests fail before the patch and pass after it.",
                 findings=findings)


def _summary(outcomes: dict[str, str]) -> str:
    if not outcomes:
        return "did not run"
    values = list(outcomes.values())
    if len(values) == 1:
        return values[0]
    return ", ".join(f"{values.count(value)} {value}" for value in dict.fromkeys(values))


def _regression_check(old: TestRun, evidence: Evidence, unstable: list[str]) -> Check:
    passed = sum(outcome == "passed" for outcome in old.outcomes.values())
    changed = {**evidence.regressions, **evidence.lost_tests}
    findings = [f"{name}: {was} before, {now} after" for name, (was, now) in changed.items()]
    if unstable:
        return Check(REGRESSIONS, "ERROR", "Some tests gave different results in identical runs.",
                     findings=unstable)
    if evidence.regressions:
        return Check(REGRESSIONS, "FAIL", f"{len(evidence.regressions)} of {passed} passing tests now fail.",
                     findings=findings)
    if evidence.lost_tests:
        return Check(REGRESSIONS, "WARN", f"{len(evidence.lost_tests)} of {passed} passing tests no longer run.",
                     findings=findings)
    if not passed:
        return Check(REGRESSIONS, "WARN", "No original test passed before the patch.")
    return Check(REGRESSIONS, "PASS", f"{passed} of {passed} passing tests still pass.")


def _test_table(before: TestRun, after: TestRun, old: TestRun, new: TestRun) -> list[dict]:
    """List every test, comparing like with like: same test files, different source."""
    names = dict.fromkeys([*after.outcomes, *before.outcomes, *old.outcomes, *new.outcomes])
    rows = []
    for name in names:
        in_patch = name in after.outcomes or name in before.outcomes
        first, second = (before, after) if in_patch else (old, new)
        rows.append({"name": name, "before": first.outcome(name), "after": second.outcome(name),
                     "tests_from": "diff" if in_patch else "original"})
    return rows


def _next_step(report: Report, evidence: Evidence) -> str:
    kinds = {item.kind for item in report.findings}
    if "diff_does_not_apply" in kinds:
        return f"Check that the diff was made from commit {report.base_commit[:7]}."
    if report.exit_code == EXIT_BROKEN:
        return "Read the failing tests first."
    if report.exit_code == EXIT_UNFINISHED and "breaks_unfinished" not in kinds:
        return "Fix the problem above, then run PatchProof again."
    if evidence.untested_lines:
        return f"Add a test that runs {place(evidence.untested_lines[0])}."
    missed = [item for item in report.breaks if item["result"] == breaks.NOT_CAUGHT]
    if missed:
        # A break with a specific hint is the most useful one to start with.
        item = next((item for item in missed if item["hint"]), missed[0])
        step = (f"Add a test that fails when '{item['original']}' at {item['file']}:{item['line']} "
                f"becomes '{item['changed']}'.")
        return f"{step} {item['hint']}".strip()
    if kinds & {"weakened_test", "lost_test"}:
        return "Check why the tests were changed. Restore them unless the old behavior was wrong."
    if "bug_not_shown" in kinds:
        return ("Choose a test that fails because of the bug." if evidence.targets
                else report.next_step or
                "Add a test that fails because of the bug, then pass it with --target.")
    if "breaks_unfinished" in kinds:
        return "Check by hand that the tests cover the changed lines."
    return "Review the diff yourself before you accept it."

"""Run a full review: prepare the code, run the tests, and collect the evidence."""

from __future__ import annotations

import hashlib
import shutil
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

from patchproof import __version__, checks, workspace
from patchproof.container import Engine, SetupError, pytest_command
from patchproof.models import Check, Evidence, Report, TestRun, UserError
from patchproof.verdict import decide

REPRODUCE, REGRESSIONS = "Reproducing the bug", "Checking the other tests"
TEST_CHANGES, BREAKS = "Looking for weakened tests", "Breaking the changed lines"
NOT_BUILT = "Not built yet."


def review(
    *, repo: Path, base: str, diff_data: bytes, diff_name: str, test_command: str,
    targets: list[str], engine: Engine, repeat: int, python: str, install: str | None,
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
        },
        environment={"patchproof": __version__},
        started_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
    if workspace.has_uncommitted_changes(root):
        report.notes.append("The repository has uncommitted changes. They were not tested.")

    evidence = Evidence(not_available=["weakened tests", "deliberate breaks"])
    # resolve() matters on macOS, where the temporary folder is behind a link.
    scratch = Path(tempfile.mkdtemp(prefix="patchproof-")).resolve()
    try:
        _collect(report, evidence, scratch, root, commit, diff_data, command, targets,
                 engine, repeat, python, install, progress)
    finally:
        engine.clean_up()
        shutil.rmtree(scratch, ignore_errors=True)

    for name in (TEST_CHANGES, BREAKS):
        report.checks.append(Check(name, "SKIP", NOT_BUILT))
    report.not_checked = [
        {"name": check.name, "reason": check.summary}
        for check in report.checks if check.status == "SKIP"
    ]
    report.verdict = decide(evidence)
    report.next_step = report.next_step or _next_step(report, evidence)
    report.duration = time.monotonic() - started
    return report


def _collect(report, evidence, scratch, root, commit, diff_data, command, targets,
             engine, repeat, python, install, progress) -> None:
    base = scratch / "base"
    workspace.export_commit(root, commit, base, scratch)
    try:
        diff = workspace.load_diff(diff_data, base)
        report.source_files, report.test_files = diff.source_files, diff.test_files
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
        for name in (REPRODUCE, REGRESSIONS):
            report.checks.append(Check(name, "SKIP", "The diff does not apply."))
        return

    if not diff.source_files:
        report.notes.append("The diff changes only test files.")

    engine.check()
    progress("Installing dependencies")
    try:
        old_image = engine.build(base, scratch / "image-base", python, install)
        new_image = old_image
        if diff.changes_dependencies:
            report.notes.append("The diff changes dependency files, so the patched code was "
                                "tested in its own environment.")
            new_image = engine.build(patched, scratch / "image-patched", python, install)
    except SetupError as error:
        evidence.run_problems.append(str(error))
        report.runs.append(TestRun("Install dependencies", problem=str(error), log=error.log))
        for name in (REPRODUCE, REGRESSIONS):
            report.checks.append(Check(name, "ERROR", str(error)))
        return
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
    rule = report.verdict.rule
    if rule == 1:
        return f"Check that the diff was made from commit {report.base_commit[:7]}."
    if rule == 2:
        return "Fix the problem above, then run PatchProof again."
    if rule == 3:
        return "Do not rely on this patch. Read the failing tests first."
    if rule == 4 and not evidence.targets:
        return "Add a test that fails because of the bug, then pass it with --target."
    if rule == 4:
        return "Choose a test that fails because of the bug."
    if rule == 5:
        return "Find out why these tests no longer run."
    return "Review the diff yourself, and check that the tests cover the changed lines."

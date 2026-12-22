"""Turn raw test runs into evidence. Nothing here runs code or decides a verdict."""

from __future__ import annotations

from patchproof.models import TargetResult, TestRun

BROKEN = ("failed", "error")
LOST = ("skipped", "xfailed", "missing")


def matching_tests(target: str, run: TestRun) -> dict[str, str]:
    """Find the tests a target names: a file, a class, a test, or one parameter set."""
    found = {
        test_id: outcome for test_id, outcome in run.outcomes.items()
        if test_id == target or test_id.startswith((target + "::", target + "["))
    }
    if not found and target.split("::")[0] in run.collection_errors:
        found[target] = "error"
    return found


def compare_target(target: str, before: TestRun, after: TestRun) -> TargetResult:
    old, new = matching_tests(target, before), matching_tests(target, after)
    return TargetResult(
        target, old, new,
        reproduced=any(outcome in BROKEN for outcome in old.values()),
        fixed=bool(new) and all(outcome == "passed" for outcome in new.values()),
        broken=any(outcome in BROKEN for outcome in new.values()),
    )


def compare_originals(before: TestRun, after: TestRun) -> tuple[dict, dict]:
    """Return (tests that broke, tests that stopped running) among those that passed."""
    broke, lost = {}, {}
    for test_id, outcome in before.outcomes.items():
        if outcome != "passed":
            continue
        now = after.outcome(test_id)
        if now in BROKEN:
            broke[test_id] = (outcome, now)
        elif now in LOST:
            lost[test_id] = (outcome, now)
    return broke, lost


def unstable_tests(runs: list[TestRun], targets: list[str] | None = None) -> list[str]:
    """List required tests whose result changed between identical runs.

    A test is required if it matches a target or, without targets, if it ever passed.
    """
    names = {test_id for run in runs for test_id in run.outcomes}
    if targets is not None:
        names = {name for target in targets for run in runs for name in matching_tests(target, run)}
    unstable = []
    for name in sorted(names):
        seen = {run.outcome(name) for run in runs}
        if len(seen) > 1 and (targets is not None or "passed" in seen):
            unstable.append(name)
    return unstable


def newly_fixed(before: TestRun, after: TestRun) -> list[str]:
    """Tests that fail before and pass after: good candidates for --target."""
    return [
        test_id for test_id, outcome in after.outcomes.items()
        if outcome == "passed" and before.outcome(test_id) in BROKEN
    ]

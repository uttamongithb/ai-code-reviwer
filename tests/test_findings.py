import pytest

from patchproof.findings import exit_code, find
from patchproof.models import Evidence, TargetResult


def target(before="failed", after="passed"):
    return TargetResult("t", {"t": before}, {"t": after}, reproduced=before == "failed",
                        fixed=after == "passed", broken=after == "failed")


BROKE = {"other": ("passed", "failed")}
LOST = {"other": ("passed", "skipped")}


LINES = [{"file": "a.py", "start": 1, "end": 3, "code": "x"}]


@pytest.mark.parametrize("evidence, code, kinds", [
    (Evidence(diff_error="conflict"), 2, ["diff_does_not_apply"]),
    (Evidence(run_problems=["timeout"]), 3, ["run_problem"]),
    (Evidence(targets=[target(after="skipped")]), 3, ["target_did_not_run"]),
    (Evidence(targets=[target(after="failed")]), 2, ["target_fails"]),
    (Evidence(targets=[target()], regressions=BROKE), 2, ["regression"]),
    (Evidence(regressions=BROKE), 2, ["regression", "bug_not_shown"]),
    (Evidence(), 1, ["bug_not_shown"]),
    (Evidence(targets=[target(), target(before="passed")]), 1, ["bug_not_shown"]),
    (Evidence(targets=[target()], lost_tests=LOST), 1, ["lost_test"]),
    (Evidence(targets=[target()], breaks_problem="no time"), 3, ["breaks_unfinished"]),
    (Evidence(targets=[target()], breaks_caught=99, missed_breaks=["x"]), 1, ["missed_breaks"]),
    (Evidence(targets=[target()], breaks_caught=8), 0, []),
])
def test_findings_and_exit_codes(evidence, code, kinds):
    found = find(evidence)
    assert [item.kind for item in found] == kinds
    assert exit_code(found) == code


def test_every_gap_is_listed_with_the_untested_lines_first():
    found = find(Evidence(targets=[target()], weakened=["x"], untested_lines=LINES, breaks_caught=7,
                          missed_breaks=["y", "z"], breaks_problem="no time"))
    assert [item.text for item in found] == [
        "3 changed lines are not run by any test.",
        "The tests missed 2 of 9 deliberate breaks.",
        "The patch makes the tests weaker in 1 place.",
        "no time",
    ]
    assert found[0].details == ["a.py:1-3"]
    assert exit_code(found) == 1  # A gap was found, even though a check did not finish.


def test_flaky_tests_are_not_blamed_on_the_patch():
    evidence = Evidence(unstable=["t", "other"], targets=[target(after="failed")], regressions=BROKE)
    found = find(evidence)
    assert [item.kind for item in found] == ["unstable_test"]
    assert exit_code(found) == 3

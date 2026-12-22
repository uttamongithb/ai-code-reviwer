import pytest

from patchproof.models import Evidence, TargetResult
from patchproof.verdict import decide


def target(before="failed", after="passed"):
    return TargetResult("t", {"t": before}, {"t": after}, reproduced=before == "failed",
                        fixed=after == "passed", broken=after == "failed")


BROKE = {"other": ("passed", "failed")}
LOST = {"other": ("passed", "skipped")}


@pytest.mark.parametrize("evidence, value, rule", [
    (Evidence(diff_error="conflict"), "FAILED", 1),
    (Evidence(run_problems=["timeout"], targets=[target()]), "INCONCLUSIVE", 2),
    (Evidence(unstable=["t"], targets=[target()], regressions=BROKE), "INCONCLUSIVE", 2),
    (Evidence(targets=[target(after="skipped")]), "INCONCLUSIVE", 2),
    (Evidence(targets=[target(after="failed")]), "FAILED", 3),
    (Evidence(targets=[target()], regressions=BROKE), "FAILED", 3),
    (Evidence(regressions=BROKE), "FAILED", 3),
    (Evidence(), "WEAK", 4),
    (Evidence(targets=[target(before="passed")]), "WEAK", 4),
    (Evidence(targets=[target(), target(before="passed")]), "WEAK", 4),
    (Evidence(targets=[target()], lost_tests=LOST), "WEAK", 5),
    (Evidence(targets=[target()], weakened=["x"], not_run_lines=["a:1"]), "WEAK", 5),
    (Evidence(targets=[target()], not_run_lines=["a:1"], breaks_problem="x"), "WEAK", 6),
    (Evidence(targets=[target()], breaks_problem="x", breaks_caught=9), "INCONCLUSIVE", 7),
    (Evidence(targets=[target()]), "INCONCLUSIVE", 7),
    (Evidence(targets=[target()], breaks_caught=7, breaks_not_caught=3), "WEAK", 8),
    (Evidence(targets=[target()], breaks_caught=8, breaks_not_caught=2), "STRONG", 9),
])
def test_rules(evidence, value, rule):
    verdict = decide(evidence)
    assert (verdict.value, verdict.rule) == (value, rule)
    assert verdict.reasons

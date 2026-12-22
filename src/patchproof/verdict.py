"""The verdict rules from section 7 of the PRD. The first matching rule wins."""

from __future__ import annotations

from patchproof.models import FAILED, INCONCLUSIVE, STRONG, WEAK, Evidence, Verdict


def decide(evidence: Evidence) -> Verdict:
    if evidence.diff_error:
        return Verdict(FAILED, 1, [f"The diff does not apply: {evidence.diff_error}"])

    reasons = list(evidence.run_problems)
    reasons += [f"{name} gave different results in identical runs." for name in evidence.unstable]
    reasons += [
        f"{item.target} did not run after the patch." for item in evidence.targets
        if not item.fixed and not item.broken
    ]
    if reasons:
        return Verdict(INCONCLUSIVE, 2, reasons)

    reasons = [f"{item.target} still fails after the patch." if item.reproduced
               else f"{item.target} fails after the patch."
               for item in evidence.targets if item.broken]
    reasons += [f"{name} passed before the patch and now fails." for name in evidence.regressions]
    if reasons:
        return Verdict(FAILED, 3, reasons)

    if not evidence.targets:
        return Verdict(WEAK, 4, ["No target test was given, so the bug was not reproduced."])
    reasons = [f"{item.target} did not fail before the patch, so it does not show the bug."
               for item in evidence.targets if not item.reproduced]
    if reasons:
        return Verdict(WEAK, 4, reasons)

    if evidence.lost_tests:
        return Verdict(WEAK, 5, [
            f"{name} passed before the patch and no longer runs ({now})."
            for name, (_, now) in evidence.lost_tests.items()
        ])

    # Rules 6 to 8 need checks that are not built yet, so Strong is out of reach for now.
    if evidence.not_available:
        return Verdict(INCONCLUSIVE, 7, [
            "The bug was reproduced and fixed, and no original test broke.",
            "How much the tests prove is still unknown, because these checks are not built yet: "
            + ", ".join(evidence.not_available) + ".",
        ])
    return Verdict(STRONG, 9, ["All checks support this patch. This is not a guarantee of correctness."])

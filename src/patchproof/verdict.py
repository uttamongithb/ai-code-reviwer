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

    reasons = [f"{name} passed before the patch and no longer runs ({now})."
               for name, (_, now) in evidence.lost_tests.items()]
    reasons += [f"A test was weakened: {item}." for item in evidence.weakened]
    if reasons:
        return Verdict(WEAK, 5, reasons)

    if evidence.not_run_lines:
        return Verdict(WEAK, 6, [f"No test runs the changed code at {place}."
                                 for place in evidence.not_run_lines])

    total = evidence.breaks_caught + evidence.breaks_not_caught
    if evidence.breaks_problem or not total:
        return Verdict(INCONCLUSIVE, 7, [
            "The bug was reproduced and fixed, and no original test broke.",
            evidence.breaks_problem or "No deliberate break gave a usable result.",
        ])
    summary = (f"The tests caught {evidence.breaks_caught} of {total} deliberate breaks "
               f"({evidence.threshold:.0%} needed, a limit that is not calibrated yet).")
    if evidence.breaks_caught / total < evidence.threshold:
        return Verdict(WEAK, 8, [summary])
    return Verdict(STRONG, 9, [
        "All checks support this patch. This is not a guarantee of correctness.", summary])

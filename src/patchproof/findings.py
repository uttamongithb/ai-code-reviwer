"""Turn evidence into plain findings and an exit code, as described in section 7 of the PRD.

Findings say what the tests did or did not show. They never say whether the patch is correct.
"""

from __future__ import annotations

from patchproof.models import (
    EXIT_BROKEN, EXIT_CLEAN, EXIT_GAPS, EXIT_UNFINISHED, Evidence, Finding,
)

BROKEN = {"diff_does_not_apply", "target_fails", "regression"}
UNRELIABLE = {"run_problem", "unstable_test", "target_did_not_run"}
GAPS = {"untested_lines", "missed_breaks", "weakened_test", "lost_test", "bug_not_shown"}
UNFINISHED = {"breaks_unfinished"}


def count(number: int, word: str, plural: str = "") -> str:
    return f"{number} {word if number == 1 else plural or word + 's'}"


def find(evidence: Evidence) -> list[Finding]:
    """List every finding, most useful first."""
    if evidence.diff_error:
        return [Finding("diff_does_not_apply", f"The diff does not apply: {evidence.diff_error}")]

    found = [Finding("run_problem", problem) for problem in evidence.run_problems]
    shaky = set(evidence.unstable)
    if shaky:
        found.append(Finding(
            "unstable_test", f"{count(len(shaky), 'test')} gave different results in identical runs.",
            sorted(shaky)))
    # A test that changes its result between identical runs says nothing about the patch.
    targets = [item for item in evidence.targets if not shaky.intersection({*item.before, *item.after})]

    def add(kind: str, items: list[str], text: str) -> None:
        if items:
            found.append(Finding(kind, text, items))

    add("target_did_not_run", items := [t.target for t in targets if not t.fixed and not t.broken],
        f"{count(len(items), 'target test')} did not run after the patch.")
    add("target_fails", items := [t.target for t in targets if t.broken],
        f"{count(len(items), 'target test')} {'fails' if len(items) == 1 else 'fail'} after the patch.")
    add("regression", items := [name for name in evidence.regressions if name not in shaky],
        f"{count(len(items), 'test')} passed before the patch and now "
        f"{'fails' if len(items) == 1 else 'fail'}.")

    lines = sum(item["end"] - item["start"] + 1 for item in evidence.untested_lines)
    add("untested_lines", [place(item) for item in evidence.untested_lines],
        f"{count(lines, 'changed line')} {'is' if lines == 1 else 'are'} not run by any test.")
    total = evidence.breaks_caught + len(evidence.missed_breaks)
    add("missed_breaks", evidence.missed_breaks,
        f"The tests missed {len(evidence.missed_breaks)} of {count(total, 'deliberate break')}.")
    add("weakened_test", evidence.weakened,
        f"The patch makes the tests weaker in {count(len(evidence.weakened), 'place')}.")
    add("lost_test", items := [name for name in evidence.lost_tests if name not in shaky],
        f"{count(len(items), 'test')} passed before the patch and no longer "
        f"{'runs' if len(items) == 1 else 'run'}.")
    if not evidence.targets and not evidence.run_problems:
        found.append(Finding("bug_not_shown", "No target test was given, so nothing shows that a bug was fixed."))
    # A target that fails or did not run after the patch is already listed above.
    add("bug_not_shown", items := [t.target for t in targets if t.fixed and not t.reproduced],
        f"{count(len(items), 'target test')} did not fail before the patch, so nothing shows that the bug was fixed.")
    if evidence.breaks_problem:
        found.append(Finding("breaks_unfinished", evidence.breaks_problem))
    return found


def exit_code(findings: list[Finding]) -> int:
    kinds = {item.kind for item in findings}
    if "diff_does_not_apply" in kinds:
        return EXIT_BROKEN
    for group, code in ((UNRELIABLE, EXIT_UNFINISHED), (BROKEN, EXIT_BROKEN),
                        (GAPS, EXIT_GAPS), (UNFINISHED, EXIT_UNFINISHED)):
        if kinds & group:
            return code
    return EXIT_CLEAN


def place(item: dict) -> str:
    lines = f"{item['start']}" if item["start"] == item["end"] else f"{item['start']}-{item['end']}"
    return f"{item['file']}:{lines}"

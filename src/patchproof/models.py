"""Data shared by the checks, the findings, and the reports."""

from __future__ import annotations

from dataclasses import dataclass, field

SCHEMA_VERSION = "0.3"

EXIT_CLEAN = 0  # Every check finished and found nothing.
EXIT_GAPS = 1  # The tests pass, but something is not tested.
EXIT_BROKEN = 2  # The diff does not apply, or a test fails.
EXIT_UNFINISHED = 3  # A check could not finish or gave unreliable results.
EXIT_ERROR = 4


class UserError(Exception):
    """Bad input or a missing requirement. Shown to the user without a traceback."""


@dataclass
class TestRun:
    """The outcome of one run of the test command."""

    __test__ = False  # Not a pytest class, despite the name.

    label: str
    outcomes: dict[str, str] = field(default_factory=dict)
    collection_errors: list[str] = field(default_factory=list)
    exit_code: int | None = None
    duration: float = 0.0
    timed_out: bool = False
    problem: str | None = None  # Set when the run gave no usable results.
    log: str = ""
    hits: dict[str, list[str]] = field(default_factory=dict)  # "path:line": tests that ran it
    trace_problem: str = ""

    def outcome(self, test_id: str) -> str:
        """Return the outcome, counting a file that failed to load as an error."""
        if test_id in self.outcomes:
            return self.outcomes[test_id]
        if test_id.split("::")[0] in self.collection_errors:
            return "error"
        return "missing"


@dataclass
class Check:
    name: str
    status: str  # PASS, WARN, FAIL, SKIP, or ERROR
    summary: str
    duration: float = 0.0
    findings: list[str] = field(default_factory=list)


@dataclass
class TargetResult:
    """How one --target behaved before and after the patch."""

    target: str
    before: dict[str, str]
    after: dict[str, str]
    reproduced: bool  # At least one matching test failed before the patch.
    fixed: bool  # Every matching test passed after the patch.
    broken: bool  # A matching test failed after the patch.


@dataclass
class Evidence:
    """Everything the findings are based on."""

    diff_error: str | None = None
    run_problems: list[str] = field(default_factory=list)
    unstable: list[str] = field(default_factory=list)
    targets: list[TargetResult] = field(default_factory=list)
    regressions: dict[str, tuple[str, str]] = field(default_factory=dict)
    lost_tests: dict[str, tuple[str, str]] = field(default_factory=dict)
    weakened: list[str] = field(default_factory=list)
    untested_lines: list[dict] = field(default_factory=list)  # Changed code that no test ran.
    breaks_problem: str | None = None  # Why Check 4 has no usable result.
    breaks_caught: int = 0
    missed_breaks: list[str] = field(default_factory=list)


@dataclass
class Finding:
    kind: str
    text: str
    details: list[str] = field(default_factory=list)


@dataclass
class Report:
    repo_name: str
    base_commit: str
    diff_name: str
    diff_sha256: str
    settings: dict
    source_files: list[str] = field(default_factory=list)
    test_files: list[str] = field(default_factory=list)
    checks: list[Check] = field(default_factory=list)
    runs: list[TestRun] = field(default_factory=list)
    tests: list[dict] = field(default_factory=list)
    environment: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)
    not_checked: list[dict] = field(default_factory=list)
    test_changes: list[dict] = field(default_factory=list)
    breaks: list[dict] = field(default_factory=list)
    untested_lines: list[dict] = field(default_factory=list)
    findings: list[Finding] = field(default_factory=list)
    exit_code: int = EXIT_ERROR
    next_step: str = ""
    started_at: str = ""
    duration: float = 0.0

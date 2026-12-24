"""Terminal, Markdown, and JSON output."""

from __future__ import annotations

import json
import re
from dataclasses import asdict

from patchproof.breaks import NOT_CAUGHT
from patchproof.findings import place
from patchproof.models import SCHEMA_VERSION, Report

COLORS = {"PASS": "32", "WARN": "33", "FAIL": "31", "ERROR": "31", "SKIP": "2"}
EXIT_STATUS = {0: "PASS", 1: "WARN", 2: "FAIL", 3: "ERROR"}
CLEAN = "No test gaps found."
LIMIT = "PatchProof looks for untested code. It cannot tell whether the patch is correct."
MAX_LINES = 5
MAX_GAPS = 10
MAX_ROWS = 50


def _paint(text: str, status: str, color: bool) -> str:
    return f"\033[{COLORS[status]}m{text}\033[0m" if color else text


def _count(items: list, word: str) -> str:
    return f"{len(items)} {word} file{'' if len(items) == 1 else 's'}"


def _first(items: list[str], limit: int) -> list[str]:
    hidden = len(items) - limit
    return items if hidden <= 0 else [*items[:limit], f"{hidden} more in the report"]


def _headline(report: Report) -> list[str]:
    return list(dict.fromkeys(item.text for item in report.findings)) or [CLEAN]


def _gaps(report: Report) -> list[str]:
    """One line for each untested place, then each break that the tests missed."""
    rows = []
    for item in report.untested_lines:
        code = item["code"].strip().split("\n")[0]
        code = code if len(code) <= 50 else code[:47] + "..."
        rows.append(f"{place(item)}  {code}  (no test runs this)")
    rows += [f"{row['file']}:{row['line']}  '{row['original']}' changed to '{row['changed']}'  (not noticed)"
             for row in report.breaks if row["result"] == NOT_CAUGHT]
    return rows


def terminal(report: Report, *, color: bool, report_path: str | None, verbose: bool) -> str:
    lines = [
        "PatchProof",
        f"Repository  {report.repo_name} at {report.base_commit[:7]}",
        f"Diff        {report.diff_name} ({_count(report.source_files, 'source')}, "
        f"{_count(report.test_files, 'test')})",
        "",
    ]
    status = EXIT_STATUS[report.exit_code]
    lines += [_paint(text, status, color) for text in _headline(report)]
    gaps = _gaps(report)
    if gaps:
        lines += ["", "Lines that need a test", *(f"  {item}" for item in _first(gaps, MAX_GAPS))]
    lines.append("")
    for number, check in enumerate(report.checks, 1):
        title = f"[{number}/{len(report.checks)}] {check.name} "
        time = f"{check.duration:6.1f}s" if check.duration else ""
        lines.append(f"{title:.<38} " + _paint(f"{check.status:<5}", check.status, color) + time)
        if number == len(report.checks) and check.status == "WARN":
            continue  # Already shown above.
        if check.status != "PASS":
            lines.append(f"      {check.summary}")
        if check.status in ("WARN", "FAIL", "ERROR") and not (gaps and number == len(report.checks)):
            lines += [f"      - {item}" for item in _first(check.findings, MAX_LINES)]
    if report.notes:
        lines += ["", "Notes", *(f"  {note}" for note in report.notes)]
    lines += ["", "Next step", f"  {report.next_step}", "", LIMIT]
    if verbose:
        for run in report.runs:
            lines += ["", f"--- {run.label} ---", run.log.rstrip()]
    if report_path:
        lines += ["", f"Report: {report_path}"]
    return "\n".join(lines) + "\n"


def to_dict(report: Report) -> dict:
    return {
        "schema_version": SCHEMA_VERSION,
        "run": {
            "repository": report.repo_name, "base_commit": report.base_commit,
            "diff": report.diff_name, "diff_sha256": report.diff_sha256,
            "source_files": report.source_files, "test_files": report.test_files,
            "settings": report.settings, "environment": report.environment,
            "started_at": report.started_at, "duration": round(report.duration, 2),
            "steps": [
                {"label": run.label, "exit_code": run.exit_code, "duration": round(run.duration, 2),
                 "timed_out": run.timed_out, "problem": run.problem} for run in report.runs
            ],
        },
        "exit_code": report.exit_code,
        "findings": [asdict(item) for item in report.findings],
        "untested_lines": report.untested_lines,
        "checks": [{**asdict(check), "duration": round(check.duration, 2)} for check in report.checks],
        "tests": report.tests,
        "test_changes": report.test_changes,
        "breaks": report.breaks,
        "not_checked": report.not_checked,
        "notes": report.notes,
        "next_step": report.next_step,
    }


def to_json(report: Report) -> str:
    return json.dumps(to_dict(report), indent=2) + "\n"


def _code(text: str) -> str:
    """Inline code that untrusted text cannot break out of, also inside tables."""
    text = re.sub(r"\s+", " ", text).replace("|", "\\|")
    ticks = "`" * (max((len(run) for run in re.findall(r"`+", text)), default=0) + 1)
    pad = " " if text.startswith("`") or text.endswith("`") else ""
    return f"{ticks}{pad}{text}{pad}{ticks}"


def _block(text: str, language: str = "text") -> str:
    ticks = "`" * max(3, max((len(run) for run in re.findall(r"`+", text)), default=0) + 1)
    return f"{ticks}{language}\n{text}\n{ticks}"


def markdown(report: Report) -> str:
    # Findings, and notes can contain test names, so they are shown as code.
    out = ["# PatchProof report", "", *(f"- {_code(text)}" for text in _headline(report)), "", LIMIT]
    missed = [row for row in report.breaks if row["result"] == NOT_CAUGHT]
    if report.untested_lines or missed:
        out += ["", "## Lines that need a test"]
    if report.untested_lines:
        out += ["", "No test runs these changed lines:"]
        for item in report.untested_lines[:MAX_ROWS]:
            out += ["", f"{_code(place(item))}", "", _block(item["code"], "python")]
        if len(report.untested_lines) > MAX_ROWS:
            out += ["", f"{len(report.untested_lines) - MAX_ROWS} more places are not shown."]
    if missed:
        out += ["", "Tests run these lines, but did not notice when PatchProof broke them:", "",
                "| Place | Original | Changed to |", "|---|---|---|"]
        out += [f"| {_code(row['file'] + ':' + str(row['line']))} | {_code(row['original'])} | "
                f"{_code(row['changed'])} |" for row in missed[:MAX_ROWS]]
        if len(missed) > MAX_ROWS:
            out += ["", f"{len(missed) - MAX_ROWS} more are not shown."]
        out += ["", "Some breaks do not change behavior, so no test can catch them. "
                    "Read each one before you add a test."]
    out += ["", "## Next step", "", _code(report.next_step)]
    out += ["", "## Checks", "", "| Check | Status | Result | Time |", "|---|---|---|---|"]
    out += [
        f"| {check.name} | {check.status} | {_code(check.summary)} | "
        f"{f'{check.duration:.1f}s' if check.duration else '-'} |" for check in report.checks
    ]
    for check in report.checks:
        if check.findings:
            out += ["", f"### {check.name}", "",
                    *(f"- {_code(item)}" for item in _first(check.findings, MAX_ROWS))]
    if report.breaks:
        rows = sorted(report.breaks, key=lambda row: row["result"] != NOT_CAUGHT)
        out += ["", "## Deliberate breaks", "",
                "PatchProof made small changes to the changed lines that tests run, to see if any test would notice.", "",
                "| Place | Original | Changed to | Result |", "|---|---|---|---|"]
        out += [f"| {_code(row['file'] + ':' + str(row['line']))} | {_code(row['original'])} | "
                f"{_code(row['changed'])} | {row['result']} |" for row in rows[:MAX_ROWS]]
        if len(rows) > MAX_ROWS:
            out += ["", f"{len(rows) - MAX_ROWS} more breaks are not shown."]
    if report.tests:
        # Changed results first, then the rest.
        rows = sorted(report.tests, key=lambda row: row["before"] == row["after"])
        out += ["", "## Tests", "", "| Test | Before | After |", "|---|---|---|"]
        out += [f"| {_code(row['name'])} | {row['before']} | {row['after']} |" for row in rows[:MAX_ROWS]]
        if len(rows) > MAX_ROWS:
            out += ["", f"{len(rows) - MAX_ROWS} more tests are not shown."]
    out += ["", "## What was not checked", ""]
    out += [f"- {item['name']}: {item['reason']}" for item in report.not_checked]
    out += ["- Whether the patch is correct in cases the tests do not cover."]
    if report.notes:
        out += ["", "## Notes", "", *(f"- {_code(note)}" for note in report.notes)]
    settings, environment = report.settings, report.environment
    out += [
        "", "## Reproduce this run", "",
        f"- Commit: {_code(report.base_commit)}",
        f"- Diff: {_code(report.diff_name)}, SHA-256 {_code(report.diff_sha256)}",
        f"- Test command: {_code(settings['test_command'])}",
        *(f"- Target: {_code(target)}" for target in settings["targets"]),
        f"- Runs of each version: {settings['repeat']}",
        f"- Environment: PatchProof {environment['patchproof']}, "
        f"{environment.get('python', 'Python ' + settings['python'])}, "
        f"image {environment.get('image', 'not built')}",
        f"- Started: {report.started_at}",
    ]
    if environment.get("packages"):
        out += ["", "<details><summary>Installed packages</summary>", "",
                _block("\n".join(environment["packages"])), "", "</details>"]
    if report.runs:
        out += ["", "## Logs"]
    for run in report.runs:
        state = f"exit code {run.exit_code}, {run.duration:.1f}s"
        if run.exit_code is None:
            state = "timed out" if run.timed_out else "failed"
        out += ["", f"<details><summary>{run.label}: {state}</summary>", "",
                _block(run.log.strip()[-8000:] or "(no output)"), "", "</details>"]
    return "\n".join(out) + "\n"

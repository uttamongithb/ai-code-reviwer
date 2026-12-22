"""Pytest plugin that runs inside the container and records each test outcome."""

import json
import os

_outcomes = {}
_collection_errors = []


def pytest_collectreport(report):
    if report.failed:
        _collection_errors.append(report.nodeid.split("::")[0])


def pytest_runtest_logreport(report):
    test_id = report.nodeid
    if report.when == "call":
        if hasattr(report, "wasxfail"):
            _outcomes[test_id] = "xfailed" if report.skipped else "passed"
        else:
            _outcomes[test_id] = report.outcome
    elif report.failed:
        _outcomes[test_id] = "error"
    elif report.when == "setup" and report.skipped:
        _outcomes[test_id] = "xfailed" if hasattr(report, "wasxfail") else "skipped"


def pytest_sessionfinish(session, exitstatus):
    if hasattr(session.config, "workerinput"):
        return  # pytest-xdist: only the main process writes the results.
    data = {
        "outcomes": _outcomes,
        "collection_errors": sorted(set(_collection_errors)),
        "exit_status": int(exitstatus),
    }
    with open(os.environ["PATCHPROOF_RESULTS"], "w", encoding="utf-8") as handle:
        json.dump(data, handle)

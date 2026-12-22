"""Pytest plugin that runs inside the container and records what the tests did.

PATCHPROOF_RESULTS  where to write the results
PATCHPROOF_TRACE    optional JSON file: {"/work/app.py": [first line, ...]} to watch
PATCHPROOF_SELECT   optional JSON file: list of test IDs to run
"""

import json
import os
import sys
import threading

import pytest

_outcomes = {}
_collection_errors = []
_current = [""]  # The running test, or "" while files are loading.
_hits = {}  # {"file:line": set of tests}
_trace_problem = [""]


def _load(name):
    path = os.environ.get(name)
    if not path:
        return None
    with open(path, encoding="utf-8") as handle:
        return json.load(handle)


_selected = _load("PATCHPROOF_SELECT")
_watched = {name: set(lines) for name, lines in (_load("PATCHPROOF_TRACE") or {}).items()}
_real_paths = {}


def _lines_for(filename):
    if filename not in _real_paths:
        _real_paths[filename] = os.path.realpath(filename)
    return _watched.get(_real_paths[filename])


def _hit(filename, line):
    key = "%s:%d" % (_real_paths[filename], line)
    _hits.setdefault(key, set()).add(_current[0])


def _on_line(code, line):
    lines = _lines_for(code.co_filename)
    if lines is None or line not in lines:
        return sys.monitoring.DISABLE
    _hit(code.co_filename, line)


def _tracer(frame, event, arg):
    lines = _lines_for(frame.f_code.co_filename)
    if lines is None:
        return None
    if event == "line" and frame.f_lineno in lines:
        _hit(frame.f_code.co_filename, frame.f_lineno)
    return _tracer


def _start_tracing():
    if hasattr(sys, "monitoring"):
        tool = 4  # Not reserved by debuggers, coverage tools, or profilers.
        try:
            sys.monitoring.use_tool_id(tool, "patchproof")
        except ValueError:
            _trace_problem[0] = "line tracking is already in use"
            return
        sys.monitoring.register_callback(tool, sys.monitoring.events.LINE, _on_line)
        sys.monitoring.set_events(tool, sys.monitoring.events.LINE)
    else:
        threading.settrace(_tracer)
        sys.settrace(_tracer)


if _watched:
    _start_tracing()


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
def pytest_runtest_protocol(item):
    _current[0] = item.nodeid
    yield
    _current[0] = ""
    if _watched and not hasattr(sys, "monitoring") and sys.gettrace() is not _tracer:
        _trace_problem[0] = "another tool, such as a coverage plugin, replaced line tracking"


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config, items):
    if _selected is not None:
        wanted = set(_selected)
        items[:] = [item for item in items if item.nodeid in wanted]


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


@pytest.hookimpl(optionalhook=True)
def pytest_testnodedown(node, error):
    """pytest-xdist: collect the lines seen by each worker process."""
    data = getattr(node, "workeroutput", {}).get("patchproof")
    if data:
        hits, problem = json.loads(data)
        for key, tests in hits.items():
            _hits.setdefault(key, set()).update(tests)
        _trace_problem[0] = _trace_problem[0] or problem


def pytest_sessionfinish(session, exitstatus):
    hits = {key: sorted(tests) for key, tests in _hits.items()}
    if hasattr(session.config, "workerinput"):
        session.config.workeroutput["patchproof"] = json.dumps([hits, _trace_problem[0]])
        return  # Only the main process writes the results.
    data = {
        "outcomes": _outcomes,
        "collection_errors": sorted(set(_collection_errors)),
        "exit_status": int(exitstatus),
        "hits": hits,
        "trace_problem": _trace_problem[0],
    }
    with open(os.environ["PATCHPROOF_RESULTS"], "w", encoding="utf-8") as handle:
        json.dump(data, handle)

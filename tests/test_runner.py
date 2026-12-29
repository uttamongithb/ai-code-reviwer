"""The review logic, with scripted test results instead of containers."""

import json

import pytest

from patchproof import report as output
from patchproof.container import Limits, SetupError
from patchproof.models import TestRun, UserError
from patchproof.runner import review

FILES = {"app.py": "value = 1\n", "tests/test_app.py": "def test_old(): pass\n"}  # "2" marks the new source.
CHANGES = {"app.py": "value = 2\n", "tests/test_app.py": "def test_old(): pass\ndef test_new(): pass\n"}
OLD, NEW = "tests/test_app.py::test_old", "tests/test_app.py::test_new"


class FakeEngine:
    """Returns the scripted runs for each version of the code, in order."""

    limits = Limits()

    def __init__(self, results=None, build_error=False, traced=None, broken=None):
        self.results, self.build_error, self.built = results or {}, build_error, 0
        self.traced = {"hits": {"app.py:1": [NEW]}} if traced is None else traced
        self.broken = broken or {"outcomes": {NEW: "failed"}}
        self.selected = []
        self.alone = {"exit_code": 0, "outcomes": {NEW: "passed"}}  # The selected tests, without a break.

    def check(self):
        pass

    def build(self, *args):
        self.built += 1
        if self.build_error:
            raise SetupError("Installing dependencies failed.", "log")
        return f"image-{self.built}"

    def python_version(self, image):
        return "Python 3.12"

    def packages(self, image):
        return ["pytest==9"]

    def run_tests(self, image, tree, scratch, command, label, *, trace=None, select=None,
                  replace=None, timeout=None):
        if select and not replace:
            return TestRun(label, **self.alone)
        if replace:
            self.selected.append(select)
            return TestRun(label, **{"exit_code": 1, **self.broken})
        source = "new" if "2" in (tree / "app.py").read_text() else "old"
        tests = "new" if "test_new" in (tree / "tests/test_app.py").read_text() else "old"
        scripted = self.results[source, tests]
        result = scripted.pop(0) if len(scripted) > 1 else scripted[0]
        extra = self.traced if trace else {}
        return TestRun(label, **{"exit_code": 0, **result, **extra})

    def clean_up(self):
        pass


def good_results():
    return {
        ("old", "old"): [{"outcomes": {OLD: "passed"}}],
        ("new", "old"): [{"outcomes": {OLD: "passed"}}],
        ("old", "new"): [{"outcomes": {OLD: "passed", NEW: "failed"}}],
        ("new", "new"): [{"outcomes": {OLD: "passed", NEW: "passed"}}],
    }


@pytest.fixture
def run(make_repo, make_diff):
    def run(results=None, targets=(NEW,), changes=CHANGES, engine=None, **options):
        repo = make_repo(FILES)
        return review(
            repo=repo, base="HEAD", diff_data=make_diff(repo, changes), diff_name="x.diff",
            test_command="pytest", targets=list(targets),
            engine=engine or FakeEngine(results or good_results()),
            repeat=2, python="3.12", install=None, **options,
        )
    return run


def result(report):
    return report.exit_code, [item.kind for item in report.findings]


def test_good_patch(run):
    engine = FakeEngine(good_results())
    report = run(engine=engine)
    assert result(report) == (0, [])
    assert [check.status for check in report.checks] == ["PASS"] * 4
    assert engine.selected == [[NEW]]  # Only the test that runs the changed line.
    assert report.breaks[0]["result"] == "caught"


def test_break_that_no_test_notices(run):
    report = run(engine=FakeEngine(good_results(), broken={"outcomes": {NEW: "passed"}, "exit_code": 0}))
    assert result(report) == (1, ["missed_breaks"])
    assert "'2' at app.py:1 becomes '3'" in report.next_step


def test_changed_line_that_no_test_runs(run):
    engine = FakeEngine(good_results(), traced={"hits": {}})
    report = run(engine=engine)
    assert result(report) == (1, ["untested_lines"])
    assert engine.selected == []  # Nothing to run: no test could notice.
    assert report.untested_lines == [{"file": "app.py", "start": 1, "end": 1, "code": "value = 2"}]
    assert report.next_step == "Add a test that runs app.py:1."
    plain = output.terminal(report, color=False, report_path=None, verbose=False)
    assert plain.index("1 changed line is not run by any test.") < plain.index("app.py:1  value = 2")
    text = output.markdown(report)
    assert "`app.py:1`\n\n```python\nvalue = 2\n```" in text
    assert text.index("## Lines that need a test") < text.index("## Checks")


def test_no_report_judges_the_patch(run):
    report = run()
    for text in (output.terminal(report, color=False, report_path=None, verbose=False), output.markdown(report)):
        assert output.LIMIT in text
        assert not any(word in text.lower() for word in ("strong", "weak ", "verdict"))


def test_line_that_runs_while_loading_uses_every_test(run):
    engine = FakeEngine(good_results(), traced={"hits": {"app.py:1": [""]}})
    assert result(run(engine=engine)) == (0, [])
    assert engine.selected == [[OLD, NEW]]


@pytest.mark.parametrize("broken, code", [
    ({"outcomes": {}, "collection_errors": ["tests/test_app.py"], "exit_code": 2}, 0),
    ({"timed_out": True, "problem": "timeout", "exit_code": None}, 3),
    ({"problem": "crashed", "exit_code": 139}, 3),
])
def test_unusual_break_results(run, broken, code):
    assert run(engine=FakeEngine(good_results(), broken=broken)).exit_code == code


@pytest.mark.parametrize("traced", [
    {"trace_problem": "already in use"}, {"problem": "crashed"}, {"outcomes": {OLD: "passed", NEW: "failed"}},
])
def test_unreliable_line_tracking(run, traced):
    assert result(run(engine=FakeEngine(good_results(), traced=traced))) == (3, ["breaks_unfinished"])


def test_no_time_for_breaks(run):
    assert result(run(budget=1e-9)) == (3, ["breaks_unfinished"])


def test_renamed_test(run):
    changes = {**CHANGES, "tests/test_app.py": "def test_new(): pass\n"}
    report = run(changes=changes)
    # The renamed body is identical, so this is a rename, not a deletion.
    assert report.checks[2].status == "PASS"


def test_new_test_file_that_cannot_load_before_counts_as_failing(run):
    results = good_results()
    results["old", "new"] = [{"collection_errors": ["tests/test_app.py"], "exit_code": 2}]
    assert result(run(results)) == (0, [])


def test_original_tests_that_cannot_load_after_are_regressions(run):
    results = good_results()
    results["new", "old"] = [{"collection_errors": ["tests/test_app.py"], "exit_code": 2}]
    report = run(results)
    assert result(report) == (2, ["regression"])
    assert report.checks[1].status == "FAIL"


def test_nothing_loads_means_a_setup_problem(run):
    broken = [{"collection_errors": ["tests/test_app.py"], "exit_code": 2}]
    report = run({key: broken for key in good_results()})
    assert result(report) == (3, ["run_problem"])
    assert "--install" in report.findings[0].text


def test_flaky_target(run):
    results = good_results()
    results["new", "new"] = [{"outcomes": {OLD: "passed", NEW: "passed"}},
                             {"outcomes": {OLD: "passed", NEW: "failed"}}]
    assert result(run(results)) == (3, ["unstable_test"])


def test_flaky_original_test(run):
    results = good_results()
    results["old", "old"] = [{"outcomes": {OLD: "passed"}}, {"outcomes": {OLD: "failed"}}]
    assert result(run(results)) == (3, ["unstable_test"])


def test_timeout(run):
    results = good_results()
    results["new", "new"] = [{"timed_out": True, "problem": "Tests timed out.", "exit_code": None}]
    report = run(results)
    assert result(report) == (3, ["run_problem"])
    assert report.checks[0].status == "ERROR"
    assert report.checks[1].status == "PASS"  # Completed evidence is kept.


def test_original_test_that_stops_running(run):
    results = good_results()
    results["new", "old"] = [{"outcomes": {OLD: "skipped"}}]
    assert result(run(results)) == (1, ["lost_test"])


def test_missing_target_suggests_one(run):
    report = run(targets=())
    assert result(report) == (1, ["bug_not_shown"])
    assert NEW in report.next_step


def test_unknown_target(run):
    with pytest.raises(UserError, match="No test matches"):
        run(targets=["tests/test_app.py::typo"])


def test_other_failing_tests_are_mentioned(run):
    results = good_results()
    extra = "tests/test_app.py::test_extra"
    for key in (("old", "new"), ("new", "new")):
        results[key][0]["outcomes"][extra] = "failed"
    assert any(extra in note for note in run(results).notes)


def test_failed_setup_keeps_the_log(run):
    report = run(engine=FakeEngine(build_error=True))
    assert result(report) == (3, ["run_problem"])
    assert report.runs[0].log == "log"


def test_dependency_change_does_not_install_the_patch(run):
    engine = FakeEngine(good_results())
    report = run(engine=engine, changes={**CHANGES, "requirements.txt": "attrs\n"})
    assert engine.built == 1
    assert any("does not install" in note for note in report.notes)


def test_reports_are_valid_and_escape_test_names(run):
    results = good_results()
    odd = "tests/test_app.py::test_old[a|b `x` <img src=x>]"
    results["new", "new"][0]["outcomes"][odd] = "passed"
    results["new", "new"][0]["log"] = "``` </details> <b>log</b>"
    report = run(results)
    data = json.loads(output.to_json(report))
    assert data["exit_code"] == 0 and data["findings"] == []
    assert data["breaks"][0]["line"] == 1
    assert len(data["run"]["diff_sha256"]) == 64
    text = output.markdown(report)
    assert "`` tests/test_app.py::test_old[a\\|b `x` <img src=x>] ``" in text or \
        "``tests/test_app.py::test_old[a\\|b `x` <img src=x>]``" in text
    assert "````text\n``` </details>" in text
    plain = output.terminal(report, color=False, report_path=None, verbose=True)
    assert "\033" not in plain and "No test gaps found." in plain


def test_a_test_that_fails_alone_does_not_count_as_catching_a_break(run):
    engine = FakeEngine(good_results())
    engine.alone = {"exit_code": 1, "outcomes": {NEW: "failed"}}
    run(engine=engine)
    assert engine.selected == [[NEW], [OLD, NEW]]  # Tried again with every test.


def test_diff_that_changes_only_tests(run):
    report = run(changes={"tests/test_app.py": CHANGES["tests/test_app.py"]}, targets=())
    assert "The diff changes only test files." in report.notes
    assert report.checks[3].status == "SKIP" and report.exit_code == 1


def test_diff_without_python_code(run):
    report = run(changes={"README.md": "text\n"}, targets=())
    assert "README.md" in " ".join(report.notes)
    assert report.untested_lines == [] and report.breaks == []
    assert "The patch has no changed Python code to break." in [item.text for item in report.findings]


def test_reports_hide_secrets_and_control_codes_in_code(run):
    secret = "ghp_" + "a" * 36
    changes = {**CHANGES, "app.py": f"value = 2\nkey = '{secret}'\nx = 1  # \x1b[31mred\n"}
    report = run(changes=changes, engine=FakeEngine(good_results(), traced={"hits": {}}))
    shown = output.terminal(report, color=False, report_path=None, verbose=True) + output.markdown(report) \
        + output.to_json(report)
    assert "[redacted]" in shown
    assert secret not in shown and "\x1b" not in shown and "\\u001b" not in shown


def test_conftest_change_is_called_out(run):
    report = run(good_results(), changes={**CHANGES, "tests/conftest.py": "x = 1\n"})
    assert any("conftest.py" in note for note in report.notes)


@pytest.mark.parametrize("workers", [1, 4])
def test_missed_breaks_are_reported_the_same_way(run, workers):
    # Every deliberate break goes unnoticed, so each one must be reported as missed.
    engine = FakeEngine(good_results(), broken={"exit_code": 0, "outcomes": {NEW: "passed"}})
    report = run(engine=engine, workers=workers)
    assert [b["result"] for b in report.breaks] == ["not caught"]
    assert result(report) == (1, ["missed_breaks"])


def test_parallel_breaks_still_respect_the_budget(run):
    assert result(run(budget=1e-9, workers=4)) == (3, ["breaks_unfinished"])

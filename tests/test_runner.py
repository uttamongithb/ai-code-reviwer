"""The review logic, with scripted test results instead of containers."""

import json

import pytest

from patchproof import report as output
from patchproof.container import Limits, SetupError
from patchproof.models import TestRun, UserError
from patchproof.runner import review

FILES = {"app.py": "value = 1\n", "tests/test_app.py": "def test_old(): pass\n"}
CHANGES = {"app.py": "value = 2\n", "tests/test_app.py": "def test_old(): pass\ndef test_new(): pass\n"}
OLD, NEW = "tests/test_app.py::test_old", "tests/test_app.py::test_new"


class FakeEngine:
    """Returns the scripted runs for each version of the code, in order."""

    limits = Limits()

    def __init__(self, results=None, build_error=False):
        self.results, self.build_error, self.built = results or {}, build_error, 0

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

    def run_tests(self, image, tree, scratch, command, label):
        source = "new" if "2" in (tree / "app.py").read_text() else "old"
        tests = "new" if "test_new" in (tree / "tests/test_app.py").read_text() else "old"
        scripted = self.results[source, tests]
        result = scripted.pop(0) if len(scripted) > 1 else scripted[0]
        return TestRun(label, **{"exit_code": 0, **result})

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
    def run(results=None, targets=(NEW,), changes=CHANGES, engine=None):
        repo = make_repo(FILES)
        return review(
            repo=repo, base="HEAD", diff_data=make_diff(repo, changes), diff_name="x.diff",
            test_command="pytest", targets=list(targets),
            engine=engine or FakeEngine(results or good_results()),
            repeat=2, python="3.12", install=None,
        )
    return run


def result(report):
    return report.verdict.value, report.verdict.rule


def test_good_patch_is_not_called_strong_yet(run):
    report = run()
    assert result(report) == ("INCONCLUSIVE", 7)
    assert [check.status for check in report.checks] == ["PASS", "PASS", "SKIP", "SKIP"]
    assert len(report.runs) == 8


def test_new_test_file_that_cannot_load_before_counts_as_failing(run):
    results = good_results()
    results["old", "new"] = [{"collection_errors": ["tests/test_app.py"], "exit_code": 2}]
    assert result(run(results)) == ("INCONCLUSIVE", 7)


def test_original_tests_that_cannot_load_after_are_regressions(run):
    results = good_results()
    results["new", "old"] = [{"collection_errors": ["tests/test_app.py"], "exit_code": 2}]
    report = run(results)
    assert result(report) == ("FAILED", 3)
    assert report.checks[1].status == "FAIL"


def test_nothing_loads_means_a_setup_problem(run):
    broken = [{"collection_errors": ["tests/test_app.py"], "exit_code": 2}]
    report = run({key: broken for key in good_results()})
    assert result(report) == ("INCONCLUSIVE", 2)
    assert "--install" in report.verdict.reasons[0]


def test_flaky_target(run):
    results = good_results()
    results["new", "new"] = [{"outcomes": {OLD: "passed", NEW: "passed"}},
                             {"outcomes": {OLD: "passed", NEW: "failed"}}]
    assert result(run(results)) == ("INCONCLUSIVE", 2)


def test_flaky_original_test(run):
    results = good_results()
    results["old", "old"] = [{"outcomes": {OLD: "passed"}}, {"outcomes": {OLD: "failed"}}]
    assert result(run(results)) == ("INCONCLUSIVE", 2)


def test_timeout(run):
    results = good_results()
    results["new", "new"] = [{"timed_out": True, "problem": "Tests timed out.", "exit_code": None}]
    report = run(results)
    assert result(report) == ("INCONCLUSIVE", 2)
    assert report.checks[0].status == "ERROR"
    assert report.checks[1].status == "PASS"  # Completed evidence is kept.


def test_original_test_that_stops_running(run):
    results = good_results()
    results["new", "old"] = [{"outcomes": {OLD: "skipped"}}]
    assert result(run(results)) == ("WEAK", 5)


def test_missing_target_suggests_one(run):
    report = run(targets=())
    assert result(report) == ("WEAK", 4)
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
    assert result(report) == ("INCONCLUSIVE", 2)
    assert report.runs[0].log == "log"


def test_dependency_change_builds_a_second_environment(run):
    engine = FakeEngine(good_results())
    run(engine=engine, changes={**CHANGES, "requirements.txt": "attrs\n"})
    assert engine.built == 2


def test_reports_are_valid_and_escape_test_names(run):
    results = good_results()
    odd = "tests/test_app.py::test_old[a|b `x` <img src=x>]"
    results["new", "new"][0]["outcomes"][odd] = "passed"
    results["new", "new"][0]["log"] = "``` </details> <b>log</b>"
    report = run(results)
    data = json.loads(output.to_json(report))
    assert data["verdict"]["exit_code"] == 3
    assert len(data["run"]["diff_sha256"]) == 64
    text = output.markdown(report)
    assert "`` tests/test_app.py::test_old[a\\|b `x` <img src=x>] ``" in text or \
        "``tests/test_app.py::test_old[a\\|b `x` <img src=x>]``" in text
    assert "````text\n``` </details>" in text
    plain = output.terminal(report, color=False, report_path=None, verbose=True)
    assert "\033" not in plain and "VERDICT: INCONCLUSIVE" in plain

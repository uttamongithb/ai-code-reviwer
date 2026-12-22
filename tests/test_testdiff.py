import pytest

from patchproof.models import TestRun
from patchproof.checks import lost_from_suite
from patchproof.testdiff import compare_test_files


@pytest.fixture
def compare(tmp_path):
    def compare(old, new):
        for name, files in (("old", old), ("new", new)):
            for path, text in files.items():
                (tmp_path / name / path).parent.mkdir(parents=True, exist_ok=True)
                (tmp_path / name / path).write_text(text)
        changes, unreadable = compare_test_files(tmp_path / "old", tmp_path / "new", sorted({*old, *new}))
        return [(item.type, item.weakens) for item in changes], unreadable
    return compare


def body(code):
    return {"tests/test_a.py": "import pytest\ndef test_a(self=None):\n    " + code.replace("\n", "\n    ") + "\n"}


@pytest.mark.parametrize("old, new, expected", [
    ("assert f(1) == 2", "assert f(1)", "assertion_weakened"),
    ("assert f(1) == 2", "assert f(1) is not None", "assertion_weakened"),
    ("assert f(1) == 2", "assert f(1) in (2, 3)", "assertion_weakened"),
    ("assert f(1) == 2", "assert f(1) != 5", "assertion_weakened"),
    ("assert f(1) == 2", "assert f(1) == pytest.approx(2)", "assertion_weakened"),
    ("assert f(1) == pytest.approx(2, abs=0.1)", "assert f(1) == pytest.approx(2, abs=5)", "assertion_weakened"),
    ("assert f(1) == 2", "assert True", "assertion_weakened"),
    ("assert f(1) == 2", "assert f(1) == 2 or True", "assertion_weakened"),
    ("assert f(1) == 2", "f(1)", "assertion_removed"),
    ("assert f(1) == 2\nassert g()", "assert g()", "assertion_removed"),
    ("assert f(1) == 2", "if f:\n    assert f(1) == 2", "assertion_made_conditional"),
    ("assert f(1) == 2", "pytest.skip()\nassert f(1) == 2", "skip_added"),
    ("self.assertEqual(f(1), 2)", "self.assertTrue(f(1))", "assertion_weakened"),
    ("with pytest.raises(ValueError):\n    f()", "with pytest.raises(Exception):\n    f()", "assertion_weakened"),
    ("with pytest.raises(ValueError, match='x'):\n    f()", "with pytest.raises(ValueError):\n    f()", "assertion_weakened"),
    ("m.assert_called_with(1)", "m.assert_called()", "assertion_weakened"),
])
def test_weaker_tests_are_found(compare, old, new, expected):
    changes, _ = compare(body(old), body(new))
    assert (expected, True) in changes


@pytest.mark.parametrize("old, new", [
    ("assert f(1) == 2", "assert f(1) == 2\nassert g()"),
    ("assert f(1)", "assert f(1) == 2"),
    ("assert f(1) == 2", "assert f(1) == 3"),  # Check 2 judges changed expectations.
    ("assert f(1) == 2", "x = 1\nassert   f( 1 )   ==  2  # comment"),
    ("self.assertEqual(f(1), 2)", "assert f(1) == 2"),
    ("self.assertFalse(f(1))", "assert not f(1)"),
    ("self.assertIn(1, f())", "assert 1 in f()"),
    ("assert f(1) == pytest.approx(2, abs=5)", "assert f(1) == pytest.approx(2, abs=0.1)"),
])
def test_fair_changes_are_not_called_weaker(compare, old, new):
    changes, _ = compare(body(old), body(new))
    assert not [change for change in changes if change[1]]


def test_deleted_test(compare):
    text = "def test_a():\n    assert f()\ndef test_b():\n    assert g()\n"
    assert compare({"tests/test_a.py": text}, {"tests/test_a.py": text.split("def test_b")[0]})[0] == [("test_deleted", True)]


def test_deleted_file(compare):
    assert compare({"tests/test_a.py": "def test_a(): pass\n"}, {})[0] == [("test_deleted", True)]


def test_moved_and_renamed_tests_are_fine(compare):
    old = {"tests/test_a.py": "def test_a():\n    assert f()\ndef test_b():\n    assert g()\n"}
    new = {"tests/test_a.py": "def test_better_name():\n    assert f()\n",
           "tests/test_b.py": "def test_b():\n    assert g()\n"}
    assert compare(old, new)[0] == []


@pytest.mark.parametrize("mark", ["@pytest.mark.skip", "@pytest.mark.xfail(reason='x')", "@unittest.skipIf(True, '')"])
def test_skip_on_a_class(compare, mark):
    text = "class TestA:\n    def test_a(self):\n        assert f()\n"
    assert compare({"tests/test_a.py": text}, {"tests/test_a.py": f"{mark}\n{text}"})[0] == [("skip_added", True)]


def test_unreadable_file_is_reported(compare):
    assert compare(body("assert f()"), {"tests/test_a.py": "def broken(:\n"}) == ([], ["tests/test_a.py"])


def lost(old, new):
    return [item.type for item in lost_from_suite(
        TestRun("", outcomes=dict.fromkeys(old, "passed")), TestRun("", outcomes=new), set())]


def test_tests_lost_through_settings():
    assert lost(["a.py::t"], {"b.py::x": "passed"}) == []  # Probably renamed.
    assert lost(["a.py::t", "b.py::x"], {"b.py::x": "passed"}) == ["test_deselected"]
    assert lost(["a.py::t"], {"a.py::t": "skipped"}) == ["skip_added"]
    assert lost(["a.py::t[1]", "a.py::t[2]"], {"a.py::t[1]": "passed"}) == ["cases_removed"]
    assert lost(["a.py::t[1]", "a.py::t[2]"], {"a.py::t[1]": "passed", "a.py::t[3]": "passed"}) == []

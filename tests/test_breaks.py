import ast

import pytest

from patchproof.breaks import analyze, analyze_files, changed_lines, choose, line_groups, renames


def made(new, old=""):
    return {(item.original, item.changed) for item in analyze("a.py", old, new).breaks}


@pytest.mark.parametrize("code, original, changed", [
    ("x = a > b", "a > b", "a >= b"), ("x = a > b", "a > b", "a <= b"),
    ("x = a == b", "a == b", "a != b"), ("x = a in b", "a in b", "a not in b"),
    ("x = a and b", "a and b", "a or b"), ("x = a + b", "a + b", "a - b"),
    ("x += 1", "x += 1", "x -= 1"), ("x = not a", "not a", "a"),
    ("x = True", "True", "False"), ("x = 5", "5", "6"),
    ("if a: b = c", "a", "not a"), ("save(a)", "save(a)", "(removed)"),
    ("def f():\n    return a", "return a", "return None"),
    ("def f():\n    raise E(1)", "raise E(1)", "(removed)"),
])
def test_kinds_of_breaks(code, original, changed):
    assert (original, changed) in made(code + "\n")


@pytest.mark.parametrize("code", [
    '"""Text 5."""\n', "x: int\n", "def f(a: List[3]): pass\n", 'log.debug("x")\n', "__version__ = 5\n",
    'x = "a" + b\n', 'if __name__ == "__main__":\n    main(1)\n', 'x = f"{a + 1}"\n', "import a\n",
])
def test_pointless_breaks_are_not_made(code):
    assert made(code) == set()


def test_only_changed_lines_are_broken():
    old = "a = 1\nb = 2\nc = 3\n"
    file = analyze("a.py", old, "a = 1\nb = 20\nc = 3\n")
    assert file.lines == {2} and {item.line for item in file.breaks} == {2}
    assert changed_lines(old, old) == set()
    assert changed_lines(old, "a = 1\nc = 3\n") == set()  # A pure deletion adds no lines.


def test_each_break_is_one_valid_change_and_keeps_other_text():
    new = "# café\r\ndef f(a, b):\r\n    é = (a +\r\n         b) * 2  # note\r\n    return 'é' if é > 1 else -é\r\n"
    file = analyze("a.py", "", new)
    assert len(file.breaks) >= 6
    for item in file.breaks:
        text = item.source.decode()
        ast.parse(text)
        assert text != new and text.startswith("# café\n")
    assert len({item.source for item in file.breaks}) == len(file.breaks)


def test_statement_ranges():
    code = "def f(a):\n    '''Doc.'''\n    if (a and\n            b):\n        return 1\n    try:\n        x = 1\n    finally:\n        pass\n"
    assert analyze("a.py", "", code).statements == [(3, 4), (5, 5), (7, 7)]


def test_match_statement():
    assert analyze("a.py", "", "match a:\n    case 1:\n        b = 2\n").statements == [(1, 1), (3, 3)]


def test_choose_spreads_over_lines():
    file = analyze("a.py", "", "".join(f"x{n} = a > {n}\n" for n in range(10)))
    assert {item.line for item in choose([file], 10)} == set(range(1, 11))
    assert len(choose([file], 4)) == 4
    assert max(item.line for item in choose([file], 4)) > 5
    assert len(choose([file], 999)) == len(file.breaks)


def test_renamed_file_only_counts_real_changes(tmp_path):
    for folder, name, text in (("old", "a.py", "x = 1\ny = 2\n"), ("new", "b.py", "x = 1\ny = 3\n")):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / name).write_text(text)
    diff = b"rename from a.py\nrename to b.py\n"
    assert renames(diff) == {"b.py": "a.py"}
    files, _ = analyze_files(tmp_path / "old", tmp_path / "new", ["b.py", "gone.py", "x.txt"], diff)
    assert [file.lines for file in files] == [{2}]


def test_untested_lines_are_joined_into_ranges():
    new = "a = 1\nb = f(\n    2,\n)\n\nc = 3\nd = 4\n"
    file = analyze("a.py", "a = 1\nd = 4\n", new)
    groups = line_groups(file, [(2, 4), (6, 6), (7, 7)])
    assert [(item["start"], item["end"]) for item in groups] == [(2, 4), (6, 6)]  # Line 7 did not change.
    assert groups[0]["code"] == "b = f(\n    2,\n)"

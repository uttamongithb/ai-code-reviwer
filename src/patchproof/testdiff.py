"""Check 3: compare test files before and after the patch without running them.

Every test function is reduced to its assertions and skip markers. Each assertion
gets a rough strength, so replacing an exact comparison with a vague one is visible.
"""

from __future__ import annotations

import ast
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

EXACT, PARTIAL, VAGUE, EMPTY = 3, 2, 1, 0

_EXACT_METHODS = {
    "assertEqual", "assertIs", "assertAlmostEqual", "assertDictEqual", "assertListEqual",
    "assertTupleEqual", "assertSetEqual", "assertSequenceEqual", "assertMultiLineEqual",
    "assertCountEqual", "assertIsNone",
}
_VAGUE_METHODS = {"assertTrue", "assertIsNotNone", "assertNotEqual", "assertIsNot"}
_BROAD_ERRORS = {"Exception", "BaseException"}


@dataclass
class TestChange:
    __test__ = False

    type: str
    file: str
    line: int
    description: str
    weakens: bool = True  # False: worth showing, but does not affect the verdict.


@dataclass
class _Assertion:
    key: str  # The normalized code.
    subjects: set[str]  # What is being checked, used to pair old and new assertions.
    strength: float
    line: int
    guarded: bool  # Inside an if or try, so it may never run.
    text: str


@dataclass
class _Test:
    name: str
    line: int
    body: str
    skips: set[str]
    assertions: list[_Assertion] = field(default_factory=list)


def _name(node: ast.AST) -> str:
    """The last part of a dotted name: pytest.mark.skip becomes "skip"."""
    if isinstance(node, ast.Call):
        return _name(node.func)
    if isinstance(node, ast.Attribute):
        return node.attr
    return node.id if isinstance(node, ast.Name) else ""


def _dump(*nodes: ast.AST) -> set[str]:
    return {ast.dump(node) for node in nodes if not isinstance(node, ast.Constant)}


def _tolerance(node: ast.AST) -> float:
    """A small penalty for approx(): 0 for none, more for a wider tolerance."""
    for part in ast.walk(node):
        if isinstance(part, ast.Call) and _name(part) == "approx":
            given = [item.value.value for item in part.keywords
                     if item.arg in ("rel", "abs") and isinstance(item.value, ast.Constant)
                     and isinstance(item.value.value, (int, float))]
            return 0.1 + min(max(given, default=0) / (1 + max(given, default=0)), 1) * 0.8
    return 0


def _strength(test: ast.expr) -> tuple[float, set[str]]:
    if isinstance(test, ast.Constant):
        return EMPTY, set()
    if isinstance(test, ast.UnaryOp) and isinstance(test.op, ast.Not):
        # "not x" accepts only empty values, so it says more than a plain "x".
        strength, subjects = _strength(test.operand)
        return max(strength, PARTIAL) if subjects else EMPTY, subjects
    if isinstance(test, ast.BoolOp):
        parts = [_strength(value) for value in test.values]
        pick = max if isinstance(test.op, ast.And) else min
        return pick(part[0] for part in parts), set().union(*(part[1] for part in parts))
    if isinstance(test, ast.Compare):
        sides = [test.left, *test.comparators]
        subjects = _dump(*sides)
        if len({ast.dump(side) for side in sides}) == 1 and not any(
                isinstance(part, ast.Call) for part in ast.walk(test)):
            return EMPTY, subjects  # "x == x" is always true.
        if all(isinstance(op, (ast.Eq, ast.Is)) for op in test.ops):
            return EXACT - _tolerance(test), subjects
        if all(isinstance(op, (ast.NotEq, ast.IsNot)) for op in test.ops):
            return VAGUE, subjects
        return PARTIAL, subjects
    if isinstance(test, ast.Call) and test.args and _name(test) in ("isinstance", "len", "bool", "any", "all"):
        return (PARTIAL if _name(test) != "bool" else VAGUE), _dump(test.args[0])
    return VAGUE, _dump(test)


def _error_strength(call: ast.Call) -> float:
    broad = not call.args or _name(call.args[0]) in _BROAD_ERRORS
    has_match = len(call.args) > 2 or any(item.arg == "match" for item in call.keywords)
    return (VAGUE if broad else PARTIAL) + (0.5 if has_match else 0)


class _Collector(ast.NodeVisitor):
    """Find the assertions and skip calls inside one test."""

    def __init__(self) -> None:
        self.assertions: list[_Assertion] = []
        self.skips: set[str] = set()
        self.guards = 0

    def _add(self, node: ast.AST, strength: float, subjects: set[str]) -> None:
        self.assertions.append(_Assertion(
            ast.dump(node), subjects, strength, node.lineno, self.guards > 0,
            " ".join(ast.unparse(node).split()),
        ))

    def visit_Assert(self, node: ast.Assert) -> None:
        self._add(node.test, *_strength(node.test))

    def visit_Call(self, node: ast.Call) -> None:
        name = _name(node)
        if name in ("skip", "skipTest", "xfail", "importorskip"):
            self.skips.add(f"{name}()")
        elif name in ("raises", "warns", "assertRaises", "assertRaisesRegex", "deprecated_call"):
            self._add(node, _error_strength(node), {"raises"})
        elif name in _EXACT_METHODS:
            self._add(node, EXACT, _dump(*node.args[:2]))
        elif name in _VAGUE_METHODS and len(node.args) == 1 and isinstance(node.args[0], ast.Constant):
            self._add(node, EMPTY, set())
        elif name in _VAGUE_METHODS:
            self._add(node, VAGUE, _dump(*node.args[:2]))
        elif name.startswith("assert") and isinstance(node.func, ast.Attribute):
            strength = EXACT if name.endswith("_with") else PARTIAL
            self._add(node, strength, _dump(node.func.value) if name.startswith("assert_") else _dump(*node.args[:2]))
        self.generic_visit(node)

    def _guarded(self, node: ast.AST) -> None:
        self.guards += 1
        self.generic_visit(node)
        self.guards -= 1

    visit_If = visit_Try = _guarded


def _marks(nodes: list[ast.expr]) -> set[str]:
    found = set()
    for node in nodes:
        for part in ast.walk(node):
            if isinstance(part, (ast.Attribute, ast.Name)) and _name(part) in (
                    "skip", "skipif", "skipIf", "skipUnless", "xfail", "expectedFailure"):
                found.add(f"@{_name(part)}")
    return found


def read_tests(source: str) -> dict[str, _Test]:
    """Return every test in a file, named like "TestClass::test_name"."""
    tests: dict[str, _Test] = {}

    def visit(body: list[ast.stmt], prefix: str, inherited: set[str]) -> None:
        marks = set(inherited)
        for node in body:
            if isinstance(node, ast.Assign) and any(_name(item) == "pytestmark" for item in node.targets):
                marks |= _marks([node.value])
            elif isinstance(node, ast.Expr) and isinstance(node.value, ast.Call) and not prefix \
                    and _name(node.value) in ("skip", "importorskip"):
                marks.add(f"{_name(node.value)}()")
        for node in body:
            if isinstance(node, ast.ClassDef):
                visit(node.body, f"{prefix}{node.name}::", marks | _marks(node.decorator_list))
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                collector = _Collector()
                for statement in node.body:
                    collector.visit(statement)
                tests[prefix + node.name] = _Test(
                    prefix + node.name, node.lineno, "\n".join(ast.dump(item) for item in node.body),
                    marks | _marks(node.decorator_list) | collector.skips, collector.assertions,
                )

    visit(ast.parse(source).body, "", set())
    return tests


def _compare_assertions(old: _Test, new: _Test, file: str) -> list[TestChange]:
    changes: list[TestChange] = []

    def add(kind: str, line: int, text: str, weakens: bool = True) -> None:
        changes.append(TestChange(kind, file, line, f"{new.name}: {text}", weakens))

    kept = Counter(item.key for item in old.assertions) & Counter(item.key for item in new.assertions)

    def split(items: list[_Assertion]) -> tuple[list[_Assertion], list[_Assertion]]:
        left, same, rest = Counter(kept), [], []
        for item in items:
            if left[item.key]:
                left[item.key] -= 1
                same.append(item)
            else:
                rest.append(item)
        return same, rest

    same_old, removed = split(old.assertions)
    same_new, added = split(new.assertions)
    for key in kept:
        before = [item for item in same_old if item.key == key]
        after = [item for item in same_new if item.key == key]
        if sum(item.guarded for item in after) > sum(item.guarded for item in before):
            line = next(item.line for item in after if item.guarded)
            add("assertion_made_conditional", line, f"'{after[0].text}' may no longer run")

    # Pair each removed assertion with its closest replacement.
    pairs: list[tuple[_Assertion, _Assertion | None]] = []
    unmatched = []
    for item in removed:
        match = max((new_item for new_item in added if new_item.subjects & item.subjects),
                    key=lambda new_item: new_item.strength, default=None)
        if match:
            added.remove(match)
            pairs.append((item, match))
        else:
            unmatched.append(item)
    for item in unmatched:
        pairs.append((item, added.pop(0) if added else None))
    for item, match in pairs:
        if match is None:
            if item.strength > EMPTY:
                add("assertion_removed", new.line, f"'{item.text}' was removed")
        elif match.strength < item.strength or (match.guarded and not item.guarded):
            add("assertion_weakened", match.line, f"'{item.text}' became '{match.text}'")
        else:
            add("assertion_changed", match.line, f"'{item.text}' became '{match.text}'", weakens=False)
    return changes


def compare_test_files(before: Path, after: Path, files: list[str]) -> tuple[list[TestChange], list[str]]:
    """Return (changes, files that could not be compared)."""
    old_files: dict[str, dict[str, _Test]] = {}
    new_files: dict[str, dict[str, _Test]] = {}
    unreadable = []
    for file in files:
        if not file.endswith(".py"):
            continue
        try:
            for tree, found in ((before, old_files), (after, new_files)):
                path = tree / file
                if path.is_symlink():
                    raise ValueError("link")
                found[file] = read_tests(path.read_text("utf-8")) if path.is_file() else {}
        except (SyntaxError, ValueError, OSError, RecursionError):
            old_files.pop(file, None)
            unreadable.append(file)

    changes: list[TestChange] = []
    # Tests that are new to a file may have been moved or renamed from somewhere else.
    arrivals = {(file, name): test for file, tests in new_files.items() for name, test in tests.items()
                if name not in old_files.get(file, {})}
    for file, tests in old_files.items():
        for name, old in tests.items():
            new, new_file = new_files[file].get(name), file
            if new is None:
                key = next((key for key, test in arrivals.items() if key[1] == name), None) or \
                    next((key for key, test in arrivals.items() if test.body == old.body), None)
                if key is None:
                    changes.append(TestChange("test_deleted", file, old.line, f"{name} was deleted"))
                    continue
                new, new_file = arrivals.pop(key), key[0]
            if added := sorted(new.skips - old.skips):
                changes.append(TestChange("skip_added", new_file, new.line,
                                          f"{name} now has {', '.join(added)}"))
            changes += _compare_assertions(old, new, new_file)
    return changes, unreadable

"""Check 4: make small, deliberate breaks in the changed lines.

This is mutation testing, limited to the patch. The breaks are generated here, outside
the container, so untrusted code cannot influence which ones are made.
"""

from __future__ import annotations

import ast
import copy
import difflib
import re
from dataclasses import dataclass
from pathlib import Path

CAUGHT, NOT_CAUGHT, TIMED_OUT, INVALID = "caught", "not caught", "timed out", "invalid"

_BOUNDARY = {ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt}
_OPPOSITE = {
    ast.Lt: ast.GtE, ast.LtE: ast.Gt, ast.Gt: ast.LtE, ast.GtE: ast.Lt, ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq, ast.Is: ast.IsNot, ast.IsNot: ast.Is, ast.In: ast.NotIn, ast.NotIn: ast.In,
}
_ARITHMETIC = {
    ast.Add: ast.Sub, ast.Sub: ast.Add, ast.Mult: ast.Div, ast.Div: ast.Mult,
    ast.FloorDiv: ast.Div, ast.Mod: ast.Mult, ast.Pow: ast.Mult,
}
_LOG_CALLS = {"print", "debug", "info", "warning", "warn", "error", "exception", "critical", "log"}


@dataclass
class Break:
    file: str
    line: int
    original: str
    changed: str
    source: bytes  # The whole file with the break applied.
    hint: str = ""
    result: str = ""
    tests_run: int = 0


@dataclass
class ChangedFile:
    path: str
    lines: set[int]
    statements: list[tuple[int, int]]  # Changed statements that can run, as line ranges.
    breaks: list[Break]
    source: list[str]  # The new file, line by line.


def changed_lines(old: str, new: str) -> set[int]:
    """Line numbers in new that differ from old."""
    matcher = difflib.SequenceMatcher(None, old.split("\n"), new.split("\n"), autojunk=False)
    return {number + 1 for tag, _, _, start, end in matcher.get_opcodes()
            if tag != "equal" for number in range(start, end)}


def renames(diff: bytes) -> dict[str, str]:
    """Map new names to old names."""
    pairs = re.findall(rb"^rename from (.+?)\r?\nrename to (.+?)\r?$", diff, re.MULTILINE)
    return {new.decode("utf-8", "replace"): old.decode("utf-8", "replace") for old, new in pairs}


def _header(node: ast.stmt) -> tuple[int, int]:
    """The lines of a statement itself, without the statements nested inside it."""
    nested = getattr(node, "body", None) or getattr(node, "cases", None)
    if not isinstance(nested, list):
        return node.lineno, node.end_lineno
    first = getattr(nested[0], "pattern", nested[0])
    start = min([first.lineno, *(item.lineno for item in getattr(first, "decorator_list", []))])
    return node.lineno, max(node.lineno, start - 1)


def _can_run(node: ast.AST) -> bool:
    if isinstance(node, (ast.Pass, ast.Global, ast.Nonlocal, ast.FunctionDef,
                         ast.AsyncFunctionDef, ast.ClassDef, ast.Import, ast.ImportFrom)):
        return False  # Nothing to test, or it only runs while the file is loading.
    if isinstance(node, ast.Try) or type(node).__name__ == "TryStar":
        return False
    if isinstance(node, ast.AnnAssign) and node.value is None:
        return False
    return not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant))


class _Finder(ast.NodeVisitor):
    """Collect (original node, replacement, hint) for every break in the chosen lines."""

    def __init__(self, lines: set[int]):
        self.lines = lines
        self.found: list[tuple[ast.AST, ast.AST | None, str]] = []

    def _add(self, node: ast.AST, replacement: ast.AST | None, hint: str = "") -> None:
        if self.lines.intersection(range(node.lineno, node.end_lineno + 1)):
            self.found.append((node, replacement, hint))

    def _with(self, node: ast.AST, hint: str = "", **fields) -> None:
        changed = copy.copy(node)
        for name, value in fields.items():
            setattr(changed, name, value)
        self._add(node, changed, hint)

    # Parts where a break would say nothing about behavior.
    def visit_JoinedStr(self, node): pass

    def visit_TemplateStr(self, node): pass

    def visit_arg(self, node): pass

    def visit_AnnAssign(self, node):
        if node.value:
            self.visit(node.value)

    def _function(self, node):
        for item in [*node.decorator_list, node.args, *node.body]:
            self.visit(item)

    visit_FunctionDef = visit_AsyncFunctionDef = _function

    def visit_Assign(self, node):
        if not any(isinstance(item, ast.Name) and re.fullmatch(r"__\w+__", item.id) for item in node.targets):
            self.generic_visit(node)

    def visit_If(self, node):
        names = {part.id for part in ast.walk(node.test) if isinstance(part, ast.Name)}
        names |= {part.attr for part in ast.walk(node.test) if isinstance(part, ast.Attribute)}
        if names & {"TYPE_CHECKING", "__name__"}:
            for item in node.orelse:
                self.visit(item)
            return
        self._condition(node.test)
        self.generic_visit(node)

    def visit_While(self, node):
        self._condition(node.test)
        self.generic_visit(node)

    def visit_IfExp(self, node):
        self._condition(node.test)
        self.generic_visit(node)

    def _condition(self, test):
        if isinstance(test, (ast.Name, ast.Attribute, ast.Call, ast.Subscript)):
            self._add(test, ast.UnaryOp(ast.Not(), test), "Test this condition both ways.")

    def visit_Compare(self, node):
        for index, op in enumerate(node.ops):
            for table, hint in ((_BOUNDARY, "Test the case where both sides are equal."), (_OPPOSITE, "")):
                if type(op) in table:
                    ops = [*node.ops]
                    ops[index] = table[type(op)]()
                    self._with(node, hint, ops=ops)
        self.generic_visit(node)

    def visit_BoolOp(self, node):
        self._with(node, "Test the case where only one condition is true.",
                   op=ast.Or() if isinstance(node.op, ast.And) else ast.And())
        self.generic_visit(node)

    def visit_BinOp(self, node):
        text = any(isinstance(side, ast.JoinedStr) or isinstance(side, ast.Constant) and
                   isinstance(side.value, (str, bytes)) for side in (node.left, node.right))
        if type(node.op) in _ARITHMETIC and not text:
            self._with(node, op=_ARITHMETIC[type(node.op)]())
        self.generic_visit(node)

    def visit_AugAssign(self, node):
        if type(node.op) in _ARITHMETIC:
            self._with(node, op=_ARITHMETIC[type(node.op)]())
        self.generic_visit(node)

    def visit_UnaryOp(self, node):
        if isinstance(node.op, ast.Not):
            self._add(node, node.operand, "Test this condition both ways.")
        self.generic_visit(node)

    def visit_Constant(self, node):
        if isinstance(node.value, bool):
            self._with(node, value=not node.value)
        elif isinstance(node.value, (int, float)):
            self._with(node, value=node.value + 1)

    def visit_Return(self, node):
        if node.value and not (isinstance(node.value, ast.Constant) and
                               (node.value.value is None or isinstance(node.value.value, bool))):
            self._with(node, "Check the returned value.", value=ast.Constant(None))
        self.generic_visit(node)

    def visit_Raise(self, node):
        self._add(node, None, "Test that this error is raised.")
        self.generic_visit(node)

    def visit_Expr(self, node):
        if isinstance(node.value, ast.Constant):
            return
        call = node.value
        if isinstance(call, ast.Call):
            name = getattr(call.func, "attr", getattr(call.func, "id", ""))
            if name in _LOG_CALLS:
                return
            self._add(node, None, "Test the effect of this call.")
        self.generic_visit(node)


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= 80 else text[:77] + "..."


def analyze(path: str, old: str, new: str) -> ChangedFile:
    """Find the changed statements in a file and every break to try in them."""
    new = new.replace("\r\n", "\n")
    lines = changed_lines(old.replace("\r\n", "\n"), new)
    tree = ast.parse(new)
    data = new.encode("utf-8")
    starts = [0]
    for line in data.split(b"\n"):
        starts.append(starts[-1] + len(line) + 1)

    statements = sorted({
        _header(node) for node in ast.walk(tree)
        if isinstance(node, ast.stmt) and _can_run(node)
        and lines.intersection(range(_header(node)[0], _header(node)[1] + 1))
    })
    finder = _Finder(lines)
    finder.visit(tree)
    original_tree = ast.dump(tree)
    breaks, seen = [], {original_tree}
    for node, replacement, hint in sorted(finder.found, key=lambda item: (item[0].lineno, item[0].col_offset)):
        start = starts[node.lineno - 1] + node.col_offset
        end = starts[node.end_lineno - 1] + node.end_col_offset
        text = "pass" if replacement is None else ast.unparse(replacement)
        if isinstance(node, ast.expr):
            replacement_code = f"({text})"
        else:
            replacement_code = text
        source = data[:start] + replacement_code.encode("utf-8") + data[end:]
        try:
            result = ast.dump(ast.parse(source))
        except (SyntaxError, ValueError):
            continue
        if result in seen:
            continue
        seen.add(result)
        breaks.append(Break(path, node.lineno, _short(data[start:end].decode("utf-8")),
                            "(removed)" if replacement is None else _short(text), source, hint))
    return ChangedFile(path, lines, statements, breaks, new.split("\n"))


def analyze_files(before: Path, after: Path, files: list[str], diff: bytes) -> tuple[list[ChangedFile], list[str]]:
    """Return (changed Python files, files that could not be read)."""
    old_names = renames(diff)
    found, unreadable = [], []
    for file in files:
        path, old_path = after / file, before / old_names.get(file, file)
        if not file.endswith(".py") or not path.exists():
            continue
        try:
            if path.is_symlink() or old_path.is_symlink():
                raise ValueError("link")
            old = old_path.read_bytes().decode("utf-8") if old_path.is_file() else ""
            found.append(analyze(file, old, path.read_bytes().decode("utf-8")))
        except (SyntaxError, ValueError, OSError, RecursionError):
            unreadable.append(file)
    return found, unreadable


def line_groups(file: ChangedFile, statements: list[tuple[int, int]]) -> list[dict]:
    """Join the changed lines of some statements into ranges, with their code."""
    numbers = sorted({number for start, end in statements for number in range(start, end + 1)} & file.lines)
    groups: list[dict] = []
    for number in numbers:
        text = file.source[number - 1]
        if not text.strip():
            continue
        if groups and groups[-1]["end"] == number - 1:
            groups[-1]["end"] = number
            groups[-1]["code"] += "\n" + text
        else:
            groups.append({"file": file.path, "start": number, "end": number, "code": text})
    return groups


def choose(files: list[ChangedFile], limit: int) -> list[Break]:
    """Pick at most limit breaks, spread evenly over the changed lines."""
    by_line: dict[tuple[str, int], list[Break]] = {}
    for file in files:
        for item in file.breaks:
            by_line.setdefault((item.file, item.line), []).append(item)
    chosen: list[Break] = []
    depth = 0
    while len(chosen) < limit and any(len(items) > depth for items in by_line.values()):
        chosen += [items[depth] for items in by_line.values() if len(items) > depth]
        depth += 1
    if len(chosen) > limit:
        # Keep an even spread rather than only the first files.
        step = len(chosen) / limit
        chosen = [chosen[int(index * step)] for index in range(limit)]
    return sorted(chosen, key=lambda item: (item.file, item.line))

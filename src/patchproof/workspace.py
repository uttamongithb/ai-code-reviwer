"""Export the base commit and apply diffs without touching the user's files."""

from __future__ import annotations

import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from patchproof.models import UserError

DEPENDENCY_FILES = re.compile(
    r"(^|/)(pyproject\.toml|setup\.py|setup\.cfg|poetry\.lock|uv\.lock|Pipfile(\.lock)?"
    r"|[^/]*requirements[^/]*\.(txt|in)|requirements/[^/]+\.(txt|in))$"
)


class DiffError(Exception):
    """The diff is malformed, unsafe, or does not match the base commit."""


# The repository being reviewed is untrusted, so its own config must not run commands:
# core.fsmonitor and hooks are disabled, and global and system config are ignored.
_SAFE_CONFIG = ["-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null"]
_SAFE_ENV = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0"}


def _git(args: list[str], cwd: Path, *, env: dict | None = None, data: bytes | None = None):
    try:
        return subprocess.run(
            ["git", *_SAFE_CONFIG, "--no-optional-locks", *args],
            cwd=cwd, env={**os.environ, **_SAFE_ENV, **(env or {})}, input=data, capture_output=True,
        )
    except FileNotFoundError:
        raise UserError("Git is not installed. Install Git, then run the command again.") from None


def _message(result) -> str:
    return result.stderr.decode("utf-8", "replace").strip()


def resolve_commit(repo: Path, base: str) -> str:
    if _git(["rev-parse", "--git-dir"], repo).returncode:
        raise UserError(f"{repo} is not a Git repository that Git can read.")
    result = _git(["rev-parse", "--verify", "--quiet", "--end-of-options", f"{base}^{{commit}}"], repo)
    if result.returncode:
        raise UserError(f"Commit '{base}' was not found in {repo}. Check the value of --base.")
    return result.stdout.decode().strip()


def repo_root(repo: Path) -> Path:
    result = _git(["rev-parse", "--show-toplevel"], repo)
    return Path(result.stdout.decode().strip()) if result.returncode == 0 else repo


def has_uncommitted_changes(repo: Path) -> bool:
    return bool(_git(["status", "--porcelain"], repo).stdout.strip())


def export_commit(repo: Path, commit: str, destination: Path, scratch: Path) -> None:
    """Write the files of a commit to destination, using a temporary Git index."""
    destination.mkdir(parents=True)
    env = {"GIT_INDEX_FILE": str(scratch / "index")}
    for args in (["read-tree", commit], ["checkout-index", "--all", f"--prefix={destination}/"]):
        result = _git(args, repo, env=env)
        if result.returncode:
            raise UserError(f"Git could not export commit {commit[:7]}: {_message(result)}")


def is_test_file(path: str) -> bool:
    parts = PurePosixPath(path).parts
    name = parts[-1]
    return (
        any(part in ("test", "tests") for part in parts[:-1])
        or name == "conftest.py"
        or (name.endswith(".py") and (name.startswith("test_") or name.endswith("_test.py")))
    )


@dataclass
class Diff:
    data: bytes
    strip: int
    files: list[str]

    @property
    def test_files(self) -> list[str]:
        return [path for path in self.files if is_test_file(path)]

    @property
    def source_files(self) -> list[str]:
        return [path for path in self.files if not is_test_file(path)]

    @property
    def changes_dependencies(self) -> bool:
        return any(DEPENDENCY_FILES.search(path) for path in self.files)


def _apply(tree: Path, data: bytes, args: list[str]):
    # The ceiling stops Git from finding a repository above the workspace.
    return _git(
        ["-c", "core.quotePath=false", "apply", *args, "-"],
        tree, env={"GIT_CEILING_DIRECTORIES": str(tree.parent)}, data=data,
    )


def load_diff(data: bytes, tree: Path) -> Diff:
    """Check that a diff is safe and applies cleanly to tree."""
    if re.search(rb"^(new file mode|new mode) (120000|160000)\s*$", data, re.MULTILINE):
        raise DiffError("The diff adds a symbolic link or submodule, which is not allowed.")
    first_error = ""
    for strip in (1, 0):  # "a/file.py" style first, then plain "file.py".
        check = _apply(tree, data, ["--check", f"-p{strip}"])
        if check.returncode == 0:
            listing = _apply(tree, data, ["--numstat", "-z", f"-p{strip}"])
            files = [
                entry.split("\t", 2)[2]
                for entry in listing.stdout.decode("utf-8", "surrogateescape").split("\0")
                if entry.count("\t") >= 2
            ]
            return Diff(data, strip, list(dict.fromkeys(files)))
        first_error = first_error or _message(check)
    raise DiffError(first_error.replace("error: ", "") or "Git could not apply the diff.")


def apply_files(tree: Path, diff: Diff, files: list[str]) -> None:
    """Apply only the parts of the diff that change the given files."""
    if not files:
        return
    include = ["--include=" + re.sub(r"([\\*?\[])", r"\\\1", path) for path in files]
    result = _apply(tree, diff.data, [f"-p{diff.strip}", *include])
    if result.returncode:
        raise DiffError(_message(result).replace("error: ", ""))

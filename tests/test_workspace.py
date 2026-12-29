import pytest

from conftest import git
from patchproof import workspace
from patchproof.models import UserError
from patchproof.workspace import DiffError, apply_files, export_commit, is_test_file, load_diff

FILES = {"app.py": "value = 1\n", "tests/test_app.py": "def test_one():\n    assert True\n"}


@pytest.fixture
def exported(make_repo, tmp_path):
    repo = make_repo(FILES)
    tree = tmp_path / "tree"
    export_commit(repo, workspace.resolve_commit(repo, "HEAD"), tree, tmp_path)
    return repo, tree


@pytest.mark.parametrize("path, expected", [
    ("tests/test_app.py", True), ("tests/data/input.json", True), ("app/conftest.py", True),
    ("test_app.py", True), ("app_test.py", True), ("app.py", False), ("contest.py", False),
    ("latest/app.py", False),
])
def test_is_test_file(path, expected):
    assert is_test_file(path) is expected


def test_export_ignores_and_keeps_uncommitted_work(make_repo, tmp_path):
    repo = make_repo(FILES)
    (repo / "app.py").write_text("value = 'draft'\n")
    (repo / "new.py").write_text("")
    before = git(repo, "status", "--porcelain")
    export_commit(repo, workspace.resolve_commit(repo, "HEAD"), tmp_path / "tree", tmp_path)
    assert (tmp_path / "tree/app.py").read_text() == "value = 1\n"
    assert not (tmp_path / "tree/new.py").exists()
    assert (repo / "app.py").read_text() == "value = 'draft'\n"
    assert git(repo, "status", "--porcelain") == before
    assert workspace.has_uncommitted_changes(repo)


def test_diff_is_split_into_source_and_test_changes(exported, make_diff):
    repo, tree = exported
    diff = load_diff(make_diff(repo, {"app.py": "value = 2\n", "tests/test_[new].py": "x = 1\n"}), tree)
    assert diff.source_files == ["app.py"]
    assert diff.test_files == ["tests/test_[new].py"]
    apply_files(tree, diff, diff.test_files)
    assert (tree / "tests/test_[new].py").exists()
    assert (tree / "app.py").read_text() == "value = 1\n"
    apply_files(tree, diff, diff.source_files)
    assert (tree / "app.py").read_text() == "value = 2\n"


def test_diff_without_path_prefixes(exported):
    _, tree = exported
    diff = load_diff(b"--- app.py\n+++ app.py\n@@ -1 +1 @@\n-value = 1\n+value = 2\n", tree)
    assert diff.files == ["app.py"]
    apply_files(tree, diff, diff.files)
    assert (tree / "app.py").read_text() == "value = 2\n"


@pytest.mark.parametrize("data", [
    b"not a diff\n",
    b"--- a/app.py\n+++ b/app.py\n@@ -1 +1 @@\n-value = 9\n+value = 2\n",
    b"diff --git a/link b/link\nnew file mode 120000\n--- /dev/null\n+++ b/link\n@@ -0,0 +1 @@\n+/etc/passwd\n\\ No newline at end of file\n",
    b"--- /dev/null\n+++ b/../escape.py\n@@ -0,0 +1 @@\n+x = 1\n",
    b"diff --git a/.git/config b/.git/config\nnew file mode 100644\n--- /dev/null\n+++ b/.git/config\n@@ -0,0 +1 @@\n+x\n",
], ids=["malformed", "conflict", "symlink", "parent-folder", "git-folder"])
def test_bad_diffs_are_rejected(exported, data):
    _, tree = exported
    with pytest.raises(DiffError):
        load_diff(data, tree)
    assert not (tree.parent / "escape.py").exists()


def test_unknown_commit_and_folder(make_repo, tmp_path):
    repo = make_repo(FILES)
    with pytest.raises(UserError, match="not found"):
        workspace.resolve_commit(repo, "nope")
    with pytest.raises(UserError, match="not found"):
        workspace.resolve_commit(repo, "--help")
    (tmp_path / "plain").mkdir()
    with pytest.raises(UserError, match="not a Git repository"):
        workspace.resolve_commit(tmp_path / "plain", "HEAD")


def test_dependency_changes_are_detected():
    diff = workspace.Diff(b"", 1, ["requirements-dev.txt"])
    assert diff.changes_dependencies
    assert not workspace.Diff(b"", 1, ["app.py"]).changes_dependencies


def test_repository_config_cannot_run_commands(make_repo, tmp_path):
    """A cloned repository's own Git config must not execute anything on the reviewer's machine."""
    repo = make_repo(FILES)
    marker = tmp_path / "ran"
    git(repo, "config", "core.fsmonitor", f"touch {marker}")
    workspace.has_uncommitted_changes(repo)
    workspace.resolve_commit(repo, "HEAD")
    assert not marker.exists()

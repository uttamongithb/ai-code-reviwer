import subprocess
from pathlib import Path

import pytest

EXAMPLE = Path(__file__).parent.parent / "examples" / "token-expiry"


def git(repo, *args):
    result = subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
        cwd=repo, capture_output=True, text=True, check=True,
    )
    return result.stdout


@pytest.fixture
def make_repo(tmp_path):
    def make(files, name="project"):
        repo = tmp_path / name
        repo.mkdir()
        git(repo, "init", "-q")
        write(repo, files)
        git(repo, "add", ".")
        git(repo, "commit", "-qm", "Start")
        return repo
    return make


def write(repo, files):
    for path, text in files.items():
        (repo / path).parent.mkdir(parents=True, exist_ok=True)
        (repo / path).write_text(text)


@pytest.fixture
def make_diff():
    """Return the diff for some changes, leaving the repository as it was."""
    def make(repo, files):
        write(repo, files)
        git(repo, "add", "-A")
        diff = git(repo, "diff", "--cached").encode()
        git(repo, "reset", "-q", "--hard")
        return diff
    return make


@pytest.fixture
def token_repo(tmp_path):
    repo = tmp_path / "token-demo"
    subprocess.run([EXAMPLE / "make_repo.sh", repo], check=True, capture_output=True)
    return repo

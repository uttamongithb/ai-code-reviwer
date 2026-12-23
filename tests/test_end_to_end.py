"""Full reviews in real containers. Skipped when no container engine is running."""

import json
import os
import shutil
import subprocess

import pytest

from conftest import EXAMPLE, git
from patchproof.cli import main

DOCKER = os.environ.get("PATCHPROOF_DOCKER", "docker")
REAL_DOCKER = "PATCHPROOF_DOCKER" not in os.environ
AVAILABLE = shutil.which(DOCKER) and subprocess.run([DOCKER, "version"], capture_output=True).returncode == 0
# CI sets this so that a missing engine is an error, not a silent skip.
REQUIRED = os.environ.get("PATCHPROOF_REQUIRE_CONTAINER") == "1"

pytestmark = [pytest.mark.container,
              pytest.mark.skipif(not AVAILABLE and not REQUIRED, reason="no container engine")]
AT_EXPIRY = "tests/test_auth.py::test_token_is_invalid_at_expiry"


def kinds_in(data):
    return [item["kind"] for item in data["findings"]]


@pytest.fixture
def check(tmp_path, capsys):
    def check(repo, diff, *args):
        code = main(["check", "--repo", str(repo), "--diff", str(diff), "--json",
                     "--output", str(tmp_path / "report.md"), *args])
        captured = capsys.readouterr()
        return code, json.loads(captured.out) if captured.out else captured.err
    return check


@pytest.mark.parametrize("name, target, code, kinds", [
    ("fixed", AT_EXPIRY, 0, []),
    ("weakens-a-test", AT_EXPIRY, 1, ["weakened_test"]),
    ("adds-untested-limit", AT_EXPIRY, 1, ["missed_breaks"]),
    ("not-fixed", AT_EXPIRY, 2, ["target_fails"]),
    ("breaks-another-test", AT_EXPIRY, 2, ["regression"]),
    ("no-new-test", "tests/test_auth.py::test_token_is_invalid_after_expiry", 1, ["missed_breaks", "bug_not_shown"]),
    ("does-not-apply", AT_EXPIRY, 2, ["diff_does_not_apply"]),
])
def test_token_expiry_example(check, token_repo, name, target, code, kinds):
    head = git(token_repo, "rev-parse", "HEAD")
    actual, data = check(token_repo, EXAMPLE / f"diffs/{name}.diff", "--target", target, "--repeat", "1")
    assert (actual, kinds_in(data)) == (code, kinds), data
    assert git(token_repo, "status", "--porcelain") == ""
    assert git(token_repo, "rev-parse", "HEAD") == head


PROBE = '''
import os, socket
import pytest

def test_no_network():
    with pytest.raises(OSError):
        socket.create_connection(("1.1.1.1", 443), timeout=3)

def test_host_environment_is_hidden():
    assert "PATCHPROOF_TEST_SECRET" not in os.environ

def test_system_files_are_read_only():
    with pytest.raises(OSError):
        open("/usr/local/probe", "w")

def test_no_docker_socket():
    assert not os.path.exists("/var/run/docker.sock")

def test_no_capabilities():
    status = open("/proc/self/status").read()
    assert "CapEff:\\t0000000000000000" in status
    assert "NoNewPrivs:\\t1" in status

def test_workspace_is_writable():
    open("/work/probe", "w").close()
'''
LIMITS = '''
def test_not_root():
    assert os.getuid() != 0

def test_memory_and_process_limits():
    assert int(open("/sys/fs/cgroup/memory.max").read()) == 1024 ** 3
    assert int(open("/sys/fs/cgroup/pids.max").read()) == 256
'''


def test_isolation(check, make_repo, make_diff, tmp_path, monkeypatch):
    monkeypatch.setenv("PATCHPROOF_TEST_SECRET", "hidden")
    repo = make_repo({"app.py": "x = 1\n", "tests/test_probe.py": PROBE + (LIMITS if REAL_DOCKER else "")})
    diff = tmp_path / "x.diff"
    diff.write_bytes(make_diff(repo, {"app.py": "x = 2\n"}))
    _, data = check(repo, diff, "--repeat", "1")
    assert data["tests"] and all(row["after"] == "passed" for row in data["tests"]), data["tests"]


def test_endless_test_is_stopped(check, make_repo, make_diff, tmp_path):
    repo = make_repo({"app.py": "x = 1\n", "tests/test_app.py": "import app\ndef test_x():\n    while app.x == 2: pass\n"})
    diff = tmp_path / "x.diff"
    diff.write_bytes(make_diff(repo, {"app.py": "x = 2\n"}))
    code, data = check(repo, diff, "--repeat", "1", "--timeout", "15",
                       "--test-command", "python -m pytest")
    assert code == 3 and "run_problem" in kinds_in(data)
    assert any(step["timed_out"] for step in data["run"]["steps"])
    names = subprocess.run([DOCKER, "ps", "-a", "--format", "{{.Names}}"], capture_output=True, text=True).stdout
    assert "patchproof-run-" not in names


def test_dependencies_are_installed_before_the_network_is_removed(check, make_repo, make_diff, tmp_path):
    repo = make_repo({"app.py": "x = 1\n", "requirements.txt": "iniconfig\nsix\n",
                      "tests/test_app.py": "import six\ndef test_x(): pass\n"})
    diff = tmp_path / "x.diff"
    diff.write_bytes(make_diff(repo, {"app.py": "x = 2\n"}))
    _, data = check(repo, diff, "--repeat", "1")
    assert data["checks"][1]["status"] == "PASS"
    assert any(item.startswith("six==") for item in data["run"]["environment"]["packages"])


def test_files_generated_by_the_install_are_kept(check, make_repo, make_diff, tmp_path):
    repo = make_repo({"app.py": "x = 1\n", "tests/test_app.py": "import generated\ndef test_x(): pass\n"})
    diff = tmp_path / "x.diff"
    diff.write_bytes(make_diff(repo, {"app.py": "x = 2\n"}))
    _, data = check(repo, diff, "--repeat", "1", "--install", "echo y=1 > generated.py",
                    "--test-command", "python -m pytest")
    assert data["checks"][1]["status"] == "PASS", data


@pytest.mark.parametrize("python, extra", [("3.12", ""), ("3.10", ""), ("3.12", "pytest-xdist pytest-cov")])
def test_changed_line_that_no_test_runs(check, make_repo, make_diff, tmp_path, python, extra):
    repo = make_repo({"app.py": "def f(a):\n    return a\n",
                      "tests/test_app.py": "import app\ndef test_f():\n    assert app.f(1) == 1\n"})
    diff = tmp_path / "x.diff"
    diff.write_bytes(make_diff(repo, {
        "app.py": "def f(a):\n    if a > 5:\n        return 5\n    return a\n",
        "tests/test_app.py": "import app\ndef test_f():\n    assert app.f(1) == 1\n"
                             "def test_g():\n    assert app.f(2) == 2\n",
    }))
    options = "-n 2 --cov=app" if extra else ""
    _, data = check(repo, diff, "--repeat", "1", "--python", python, "--target", "tests/test_app.py::test_g",
                    "--install", f"pip install {extra}" if extra else "",
                    "--test-command", f"python -m pytest {options}")
    assert data["untested_lines"] == [{"file": "app.py", "start": 3, "end": 3, "code": "        return 5"}], data
    assert all(item["tests_run"] for item in data["breaks"])
    assert any(item["result"] == "caught" for item in data["breaks"])

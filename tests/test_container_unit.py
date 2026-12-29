import json
import os

import pytest

from patchproof.cli import main
from patchproof.container import add_generated_files, clean_text, default_install, pytest_command, read_results
from patchproof.models import TestRun, UserError


def test_pytest_command_keeps_user_options():
    command = pytest_command('python -m pytest -q -k "a or b"')
    assert command[:5] == ["python", "-m", "pytest", "-p", "patchproof_plugin"]
    assert command[5:8] == ["-q", "-k", "a or b"]


@pytest.mark.parametrize("command", ["", "make test", "sh -c pytest", 'pytest "'])
def test_other_commands_are_rejected(command):
    with pytest.raises(UserError):
        pytest_command(command)


def test_default_install(tmp_path):
    assert default_install(tmp_path) == ""
    (tmp_path / "pyproject.toml").write_text("[tool.black]\n")
    assert default_install(tmp_path) == ""
    (tmp_path / "requirements.txt").write_text("")
    (tmp_path / "pyproject.toml").write_text("[project]\n")
    assert default_install(tmp_path) == "pip install -r requirements.txt && pip install -e ."


def test_clean_text_removes_control_codes_and_secrets():
    fake = "ghp_" + "a" * 36
    assert clean_text(f"\x1b[31mred\x1b[0m\x07 {fake}\nnext") == "red [redacted]\nnext"


@pytest.mark.parametrize("content", [
    "not json", "[]", '{"outcomes": [], "collection_errors": []}',
    '{"outcomes": {"t": "great"}, "collection_errors": []}',
    '{"outcomes": {"t": []}, "collection_errors": []}',
])
def test_untrusted_results_are_validated(tmp_path, content):
    path = tmp_path / "results.json"
    path.write_text(content)
    run = TestRun("x", exit_code=0)
    read_results(path, run)
    assert run.problem and not run.outcomes


def test_results_link_is_not_followed(tmp_path):
    (tmp_path / "real.json").write_text(json.dumps({"outcomes": {"t": "passed"}, "collection_errors": []}))
    os.symlink(tmp_path / "real.json", tmp_path / "results.json")
    run = TestRun("x", exit_code=0)
    read_results(tmp_path / "results.json", run)
    assert run.problem


@pytest.mark.parametrize("args", [
    ["check"], ["check", "--diff", "missing.diff"], ["check", "--diff", "x", "--repeat", "0"],
    ["check", "--diff", "x", "--repo", "/no/such/folder"], ["check", "--diff", "x", "--python", "3; rm"],
])
def test_bad_input_uses_exit_code_4(args, capsys):
    try:
        code = main(args)
    except SystemExit as stop:
        code = stop.code
    assert code == 4
    assert "Error" in capsys.readouterr().err


def test_missing_docker(token_repo, monkeypatch, capsys, tmp_path):
    from conftest import EXAMPLE
    monkeypatch.setenv("PATCHPROOF_DOCKER", "no-such-docker")
    code = main(["check", "--repo", str(token_repo), "--diff", str(EXAMPLE / "diffs/fixed.diff"),
                 "--output", str(tmp_path / "r.md")])
    assert code == 4
    assert "Install Docker" in capsys.readouterr().err


def test_generated_files_are_added_safely(tmp_path):
    installed, original, work, outside = (tmp_path / name for name in ("i", "o", "w", "outside"))
    for folder in (installed / "pkg", installed / "link", original / "pkg", work / "pkg", outside):
        folder.mkdir(parents=True)
    (installed / "pkg/_version.py").write_text("generated")
    (installed / "pkg/app.py").write_text("old")
    (work / "pkg/app.py").write_text("patched")
    (installed / "pkg/removed.py").write_text("old")
    (original / "pkg/removed.py").write_text("old")
    (installed / "link/evil.py").write_text("evil")
    (work / "link").symlink_to(outside)
    add_generated_files(installed, original, work)
    assert (work / "pkg/_version.py").read_text() == "generated"
    assert (work / "pkg/app.py").read_text() == "patched"
    assert not (work / "pkg/removed.py").exists()  # Deleted by the diff, so it stays deleted.
    assert not list(outside.iterdir())


@pytest.mark.parametrize("exit_code, outcomes, trusted", [
    (0, {"t::a": "passed"}, True),
    (1, {"t::a": "failed"}, True),
    (0, {"t::a": "failed"}, False),   # edited to hide a failure
    (1, {"t::a": "passed"}, False),   # edited to hide the reason for a failure
])
def test_results_must_agree_with_pytest_exit_code(tmp_path, exit_code, outcomes, trusted):
    import json
    from patchproof.container import read_results
    from patchproof.models import TestRun
    path = tmp_path / "results.json"
    path.write_text(json.dumps({"outcomes": outcomes, "collection_errors": [], "hits": {}}))
    run = TestRun("x", exit_code=exit_code)
    read_results(path, run)
    assert (run.problem is None) is trusted


@pytest.mark.parametrize("info, rootless", [("[\"name=seccomp\"]", False), ("[\"name=rootless\"]", True)])
def test_engine_reports_rootless_docker(monkeypatch, info, rootless):
    from patchproof import container
    from patchproof.container import Engine, Limits
    monkeypatch.setattr(container.shutil, "which", lambda name: "/usr/bin/docker")
    replies = iter([(0, "Docker version"), (0, info)])
    monkeypatch.setattr(container, "_capture", lambda command, timeout: next(replies))
    engine = Engine("docker", Limits())
    engine.check()
    assert engine.rootless is rootless


@pytest.mark.parametrize("sample", [
    "ghp_" + "a" * 36, "github_pat_" + "B" * 40, "AKIAABCDEFGHIJKLMNOP", "sk-" + "x" * 30,
    "sk_live_" + "1" * 24, "xoxb-1234567890-abcdef", "AIza" + "Q" * 35,
    "npm_" + "a" * 36, "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.dozjgNryP4J3jVmNHl0w5N_XgL0n3I9PlFUP0THsR8U",
    "https://user:hunter2hunter2@example.com/repo.git",
    "password = 'hunter2hunter2'", "AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG",
    "Authorization: Bearer abcdefghijklmnop1234",
    "-----BEGIN RSA PRIVATE KEY-----\nMIIE\n-----END RSA PRIVATE KEY-----",
])
def test_common_secret_formats_are_redacted(sample):
    from patchproof.container import clean_text
    cleaned = clean_text(f"before {sample} after")
    assert "redacted" in cleaned
    assert sample not in cleaned
    assert "before" in cleaned and "after" in cleaned


def test_ordinary_text_is_not_redacted():
    from patchproof.container import clean_text
    text = "The password field is required. Set secret_length = 3 in config. 2 tests passed."
    assert clean_text(text) == text


def test_container_has_a_per_file_size_limit(monkeypatch):
    from patchproof import container
    from patchproof.container import Engine, Limits
    seen = []
    monkeypatch.setattr(container, "_capture", lambda command, timeout: seen.append(command) or (0, ""))
    Engine("docker", Limits())._isolated("image", ["true"], [])
    assert "fsize=" in " ".join(seen[0])


def test_workspace_size_is_checked(tmp_path):
    from patchproof.container import tree_size
    (tmp_path / "a.bin").write_bytes(b"x" * 1000)
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "b.bin").write_bytes(b"y" * 500)
    assert tree_size(tmp_path, 10_000) == 1500
    assert tree_size(tmp_path, 100) > 100


def test_base_image_is_pinned_by_digest_for_known_versions():
    from patchproof.container import PYTHON_IMAGES, base_image
    for version, digest in PYTHON_IMAGES.items():
        assert base_image(version) == f"python:{version}-slim@{digest}"
        assert digest.startswith("sha256:") and len(digest) == 71
    assert base_image("3.99") == "python:3.99-slim"

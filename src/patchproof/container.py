"""Build the test image and run tests in isolated, disposable containers."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from patchproof.models import TestRun, UserError

PLUGIN_DIR = Path(__file__).parent / "container_plugin"
LOG_LIMIT = 64 * 1024
NOBODY = "65534:65534"
RESULT_LIMIT = 20 * 1024 * 1024
# Base images and the test runner are pinned, so two runs of the same patch use the same environment.
# Digests were read from Docker Hub; update them together with the Python versions.
PYTHON_IMAGES = {
    "3.10": "sha256:6ff506466f8b1e981719b468cc0023b8ef000b983cdec0eafe119d01f379e31d",
    "3.11": "sha256:460ebf263e489b10d56154d7e3f4380623a3dbbb28c1c71d49a0a9766864801d",
    "3.12": "sha256:df5f432ededef71dda688441d1e57f631b2427541ac6cce5cf65da41745d3f76",
    "3.13": "sha256:8ecf205d1da0963036b80808e1d91b2a92c6eb305ecf9e663b5b4934e33d0f1f",
}
PYTEST_VERSION = "9.0.3"
FILE_LIMIT = 1024 ** 3  # Largest single file a container may write (bytes).
WORKSPACE_LIMIT = 2 * 1024 ** 3  # Largest total size of a test workspace after a run (bytes).
OUTCOMES = {"passed", "failed", "error", "skipped", "xfailed"}

# Best-effort: common token formats, private keys, credentials in URLs, and "password = value" lines.
_SECRETS = [
    (re.compile(r"github_pat_\w{20,}|gh[pousr]_\w{20,}|glpat-[\w-]{20,}"), "[redacted]"),
    (re.compile(r"AKIA[0-9A-Z]{16}|ASIA[0-9A-Z]{16}"), "[redacted]"),
    (re.compile(r"sk-[\w-]{20,}|(?:sk|rk)_(?:live|test)_[0-9a-zA-Z]{16,}"), "[redacted]"),
    (re.compile(r"xox[abprs]-[0-9A-Za-z-]{10,}"), "[redacted]"),
    (re.compile(r"AIza[0-9A-Za-z_-]{35}"), "[redacted]"),
    (re.compile(r"npm_[0-9A-Za-z]{36}|pypi-[0-9A-Za-z_-]{50,}"), "[redacted]"),
    (re.compile(r"eyJ[\w-]{10,}\.eyJ[\w-]{10,}\.[\w-]{10,}"), "[redacted]"),
    (re.compile(r"(?i)\bbearer\s+[A-Za-z0-9._~+/=-]{16,}"), "Bearer [redacted]"),
    (re.compile(r"(?<=://)[^/\s:@]+:[^/\s@]+@"), "[redacted]@"),
    (re.compile(r"(?is)-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"),
     "[redacted]"),
    (re.compile(r"(?i)((?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|"
                r"private[_-]?key|aws_secret_access_key|client_secret)[\"']?\s*[:=]\s*[\"']?)"
                r"[^\s\"',;]{6,}"), r"\1[redacted]"),
]
_CONTROL = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|[\x00-\x08\x0b-\x1f\x7f-\x9f]")


def clean_text(text: str) -> str:
    """Remove terminal control codes and likely secrets from untrusted text."""
    text = _CONTROL.sub("", text)
    for pattern, replacement in _SECRETS:
        text = pattern.sub(replacement, text)
    return text


@dataclass
class Limits:
    timeout: float = 300
    build_timeout: float = 900
    memory: str = "1g"
    cpus: str = "2"
    processes: int = 256


class SetupError(Exception):
    def __init__(self, message: str, log: str = ""):
        super().__init__(message)
        self.log = log


def base_image(python: str) -> str:
    """The Python base image. Pinned by digest when PatchProof knows it, otherwise by tag."""
    digest = PYTHON_IMAGES.get(python)
    return f"python:{python}-slim@{digest}" if digest else f"python:{python}-slim"


def pytest_command(command: str) -> list[str]:
    """Add the result recorder to a pytest command."""
    try:
        words = shlex.split(command)
    except ValueError as error:
        raise UserError(f"--test-command could not be read: {error}.") from None
    if words[:1] == ["pytest"]:
        start = 1
    elif len(words) >= 3 and words[0] in ("python", "python3") and words[1:3] == ["-m", "pytest"]:
        start = 3
    else:
        raise UserError('--test-command must start with "pytest" or "python -m pytest".')
    # Every test must run, so stop-on-first-failure settings are overridden.
    return [
        *words[:start], "-p", "patchproof_plugin", *words[start:],
        "--continue-on-collection-errors", "--maxfail=0",
    ]


def stop_at_first_failure(command: list[str]) -> list[str]:
    """One failing test is enough to show that a break was caught."""
    return [*command[:-1], "--maxfail=1"]


def default_install(tree: Path) -> str:
    """Pick install commands from the files in the repository."""
    steps = []
    for name in ("requirements.txt", "requirements-dev.txt", "requirements-test.txt"):
        if (tree / name).is_file() and not (tree / name).is_symlink():
            steps.append(f"pip install -r {name}")
    project = tree / "pyproject.toml"
    has_project = project.is_file() and not project.is_symlink() and re.search(
        r"^\s*\[(project|build-system|tool\.poetry)\]", project.read_text("utf-8", "replace"), re.M
    )
    if has_project or (tree / "setup.py").is_file():
        steps.append("pip install -e .")
    return " && ".join(steps)


def _capture(command: list[str], timeout: float) -> tuple[int | None, str]:
    """Run a command, keeping only the end of its output. Exit code None means timeout."""
    process = subprocess.Popen(
        command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT
    )
    tail = bytearray()

    def read() -> None:
        while chunk := process.stdout.read1(65536):
            tail.extend(chunk)
            del tail[:-LOG_LIMIT]

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    try:
        code = process.wait(timeout)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait()
        code = None
    except BaseException:
        process.kill()
        process.wait()
        raise
    reader.join(5)
    return code, clean_text(bytes(tail).decode("utf-8", "replace"))


class Engine:
    """A Docker command-line client."""

    def __init__(self, executable: str, limits: Limits):
        self.executable = executable
        self.limits = limits
        self._images: list[str] = []
        self._installed: dict[str, tuple[Path, Path]] = {}  # image: (exported files, installed files)

    def check(self) -> str:
        if not shutil.which(self.executable):
            raise UserError("Docker was not found. Install Docker, then run the command again.")
        code, output = _capture([self.executable, "version"], 30)
        if code != 0:
            raise UserError("Docker is not running, or you do not have permission to use it. "
                            "Start Docker, then run the command again.\n" + output[-500:].strip())
        # A container escape from a root daemon gives root on this machine. Rootless Docker or
        # Podman limits the damage, so the report says when it is not in use.
        code, info = _capture([self.executable, "info", "--format", "{{json .SecurityOptions}}"], 30)
        self.rootless = code == 0 and "rootless" in info
        return self.executable

    def build(self, tree: Path, context: Path, python: str, install: str | None) -> str:
        """Install dependencies. This is the only step with network access."""
        context.mkdir()
        shutil.copytree(tree, context / "repo", symlinks=True)
        install = default_install(tree) if install is None else install
        lines = [
            f"FROM {base_image(python)}",
            # Exported files have no Git history, so tools that read it need a stand-in.
            "ENV PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_ROOT_USER_ACTION=ignore "
            "SETUPTOOLS_SCM_PRETEND_VERSION=0.0.0",
            "WORKDIR /work",
            f"RUN pip install pytest=={PYTEST_VERSION}",
            "COPY repo /work",
        ]
        if install:
            lines.append("RUN " + json.dumps(["/bin/sh", "-c", install]))
        (context / "Dockerfile").write_text("\n".join(lines) + "\n", encoding="utf-8")
        image = f"patchproof-{uuid.uuid4().hex[:12]}"
        code, log = _capture(
            [self.executable, "build", "-t", image, str(context)], self.limits.build_timeout
        )
        if code is None:
            raise SetupError(f"Installing dependencies took longer than "
                             f"{self.limits.build_timeout:g} seconds.", log)
        if code:
            raise SetupError("Installing dependencies failed. See the log in the report, or set "
                             "the command with --install.", log)
        self._images.append(image)
        if install:
            self._installed[image] = (tree, self._export_work(image, context.with_name(context.name + "-files")))
        return image

    def _export_work(self, image: str, destination: Path) -> Path:
        """Copy /work out of the image, so files generated by the install are not lost."""
        destination.mkdir()
        if _container_user() == NOBODY:
            destination.chmod(0o777)
        code, log = self._isolated(image, ["cp", "-R", "/work/.", "/patchproof-files/"],
                                   ["--volume", f"{destination}:/patchproof-files"])
        if code != 0:
            raise SetupError("The installed files could not be read.", log)
        return destination

    def _isolated(self, image: str, command: list[str], options: list[str],
                  timeout: float | None = None) -> tuple[int | None, str]:
        name = f"patchproof-run-{uuid.uuid4().hex[:12]}"
        limits = self.limits
        full = [
            self.executable, "run", "--rm", "--name", name,
            "--network", "none",
            "--read-only", "--tmpfs", "/tmp:rw,exec,size=512m",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
            "--memory", limits.memory, "--memory-swap", limits.memory,
            "--cpus", limits.cpus, "--pids-limit", str(limits.processes),
            "--ulimit", f"fsize={FILE_LIMIT}",
            "--user", _container_user(),
            "--env", "HOME=/tmp", "--env", "PYTHONDONTWRITEBYTECODE=1",
            *options, image, *command,
        ]
        code: int | None = None
        try:
            code, log = _capture(full, timeout or limits.timeout)
            return code, log
        finally:
            if code is None:  # Timed out or interrupted: the container may still be alive.
                subprocess.run([self.executable, "rm", "-f", name], capture_output=True)

    def packages(self, image: str) -> list[str]:
        code, output = self._isolated(image, ["pip", "freeze", "--exclude-editable"], [])
        return output.split("\n")[:-1] if code == 0 else []

    def python_version(self, image: str) -> str:
        code, output = self._isolated(image, ["python", "--version"], [])
        return output.strip() if code == 0 else "unknown"

    def run_tests(
        self, image: str, tree: Path, scratch: Path, command: list[str], label: str, *,
        trace: dict[str, list[int]] | None = None, select: list[str] | None = None,
        replace: dict[str, bytes] | None = None, timeout: float | None = None,
    ) -> TestRun:
        """Run the tests on a fresh copy of tree.

        trace: changed lines to watch. select: the only tests to run.
        replace: file contents to swap in, used for deliberate breaks.
        """
        timeout = timeout or self.limits.timeout
        work, results = scratch / "work", scratch / "results"
        shutil.copytree(tree, work, symlinks=True)
        if image in self._installed:
            original, installed = self._installed[image]
            add_generated_files(installed, original, work)
        for name, content in (replace or {}).items():
            (work / name).write_bytes(content)
        results.mkdir()
        inputs = scratch / "inputs"
        inputs.mkdir()
        options = []
        if trace is not None:
            watched = {f"/work/{name}": lines for name, lines in trace.items()}
            (inputs / "trace.json").write_text(json.dumps(watched), encoding="utf-8")
            options += ["--env", "PATCHPROOF_TRACE=/patchproof-inputs/trace.json"]
        if select is not None:
            (inputs / "select.json").write_text(json.dumps(select), encoding="utf-8")
            options += ["--env", "PATCHPROOF_SELECT=/patchproof-inputs/select.json"]
        if _container_user() == NOBODY:
            _open_permissions(work)
            results.chmod(0o777)
        started = time.monotonic()
        try:
            code, log = self._isolated(image, command, [
                "--volume", f"{work}:/work",
                "--volume", f"{results}:/patchproof-results",
                "--volume", f"{PLUGIN_DIR}:/patchproof-plugin:ro",
                "--volume", f"{inputs}:/patchproof-inputs:ro",
                "--workdir", "/work", *options,
                "--env", "PYTHONPATH=/patchproof-plugin",
                "--env", "PATCHPROOF_RESULTS=/patchproof-results/results.json",
            ], timeout)
            run = TestRun(label, exit_code=code, log=log, duration=time.monotonic() - started)
            if code is None:
                run.timed_out = True
                run.problem = (f"Tests timed out after {timeout:g} seconds. "
                               "Increase --timeout or choose fewer tests.")
            elif tree_size(work, WORKSPACE_LIMIT) > WORKSPACE_LIMIT:
                run.problem = ("The tests wrote more than "
                               f"{WORKSPACE_LIMIT // 1024 ** 3} GB to the workspace, so the run was "
                               "stopped and its results are not used.")
            else:
                read_results(results / "results.json", run)
            return run
        finally:
            shutil.rmtree(scratch, ignore_errors=True)

    def clean_up(self) -> None:
        for image in self._images:
            subprocess.run([self.executable, "rmi", "-f", image], capture_output=True)
        self._images.clear()


def tree_size(path: Path, stop_above: int) -> int:
    """Total size of the regular files under path. Stops counting once the total passes stop_above."""
    total = 0
    for folder, _, files in os.walk(path):
        for name in files:
            full = os.path.join(folder, name)
            if not os.path.islink(full):
                total += os.lstat(full).st_size
                if total > stop_above:
                    return total
    return total


def add_generated_files(installed: Path, original: Path, work: Path) -> None:
    """Copy files that the install created, and that the repository does not have, into work.

    The installed files are untrusted: links are never followed, and nothing is overwritten.
    """
    for entry in os.scandir(installed):
        if entry.name == "__pycache__":
            continue  # Compiled copies of the old source.
        source, target = Path(entry.path), work / entry.name
        if entry.is_dir(follow_symlinks=False):
            if target.is_symlink() or (target.exists() and not target.is_dir()):
                continue
            if not target.exists():
                if os.path.lexists(original / entry.name):
                    continue  # The diff removed this folder.
                target.mkdir()
            add_generated_files(source, original / entry.name, target)
        elif not os.path.lexists(target) and not os.path.lexists(original / entry.name):
            if entry.is_symlink() or entry.is_file(follow_symlinks=False):
                shutil.copy2(source, target, follow_symlinks=False)


def _container_user() -> str:
    if not hasattr(os, "getuid") or os.getuid() == 0:
        return NOBODY
    return f"{os.getuid()}:{os.getgid()}"


def _open_permissions(tree: Path) -> None:
    """Let the unprivileged container user write to a workspace created by root."""
    for folder, _, files in os.walk(tree):
        os.chmod(folder, 0o777)
        for name in files:
            path = os.path.join(folder, name)
            if not os.path.islink(path):
                os.chmod(path, stat.S_IMODE(os.stat(path).st_mode) | 0o666)


def read_results(path: Path, run: TestRun) -> None:
    """Read results written by untrusted code: no links, no devices, limited size."""
    try:
        handle = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(handle, "rb") as file:
            info = os.fstat(file.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > RESULT_LIMIT:
                raise ValueError("unexpected results file")
            data = json.loads(file.read(RESULT_LIMIT))
        outcomes, errors = data["outcomes"], data["collection_errors"]
        if not isinstance(outcomes, dict) or not isinstance(errors, list):
            raise ValueError("unexpected results format")
        if not set(outcomes.values()) <= OUTCOMES:
            raise ValueError("unexpected test outcome")
        run.outcomes = {clean_text(str(key)): value for key, value in outcomes.items()}
        run.collection_errors = [clean_text(str(item)) for item in errors]
        run.hits = {str(place).removeprefix("/work/"): [clean_text(str(test)) for test in tests]
                    for place, tests in dict(data.get("hits") or {}).items()}
        run.trace_problem = clean_text(str(data.get("trace_problem") or ""))
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        run.problem = f"pytest stopped before reporting results (exit code {run.exit_code})."
        return
    if run.exit_code not in (0, 1, 2, 5):
        run.problem = f"pytest did not finish normally (exit code {run.exit_code})."
        return
    # The recorded outcomes must agree with pytest's own exit code. This does not stop a patch
    # that controls pytest itself, but it catches results that were edited without the exit code.
    failed = any(value in ("failed", "error") for value in run.outcomes.values())
    if (run.exit_code == 0 and failed) or (run.exit_code == 1 and not failed and not run.collection_errors):
        run.problem = (f"The recorded results do not match pytest's exit code ({run.exit_code}), "
                       "so they cannot be trusted.")

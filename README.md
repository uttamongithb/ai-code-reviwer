# PatchProof

**Tests passed. But what did they prove?**

PatchProof reviews a Python patch by running your tests before and after it, inside isolated Docker containers. It tells you whether the bug was really reproduced, whether the patch fixed it, and whether anything else broke.

> **Early version.** Two of the four planned checks work today, so PatchProof cannot give a **Strong** verdict yet. No accuracy results have been measured.

| Check | Status |
|---|---|
| 1. Does the test fail before the patch and pass after it? | Working |
| 2. Do the original tests still pass? | Working |
| 3. Did the patch weaken, skip, or delete tests? | Planned |
| 4. Do the tests notice deliberate breaks in the changed lines? | Planned |

## Install

You need Python 3.10 or newer, Git, and Docker, on Linux or macOS.

```sh
git clone https://github.com/uttamongithb/ai-code-reviwer.git
cd ai-code-reviwer
python3 -m venv .venv
. .venv/bin/activate
pip install -e ".[dev]"
```

## Try it

Create a small repository with a real bug: a token is still accepted at the moment it expires.

```sh
./examples/token-expiry/make_repo.sh /tmp/token-demo

patchproof check \
  --repo /tmp/token-demo \
  --diff examples/token-expiry/diffs/breaks-another-test.diff \
  --target "tests/test_auth.py::test_token_is_invalid_at_expiry"
```

This patch makes the target test pass by rejecting every token:

```text
[1/4] Reproducing the bug ............ PASS    3.7s
[2/4] Checking the other tests ....... FAIL    3.4s
      1 of 3 passing tests now fail.
      - tests/test_auth.py::test_token_is_valid_before_expiry: passed before, failed after

VERDICT: FAILED
```

The full details are saved in `patchproof-report.md`. Try the other files in `examples/token-expiry/diffs` too.

## Use it on your own repository

```sh
patchproof check --repo ./my-project --base COMMIT --diff change.diff --target "tests/test_x.py::test_bug"
```

- `--base` is the commit the diff was made from. The default is `HEAD`.
- Leave out `--target` and PatchProof suggests tests that fail before the patch and pass after it.
- Dependencies are detected from `requirements*.txt`, `pyproject.toml`, and `setup.py`. For test extras, use `--install "pip install -e .[tests]"`.
- `--json` prints the result for scripts. Run `patchproof check --help` for all options.

| Exit code | Verdict | Meaning |
|---|---|---|
| 0 | Strong | All checks support the patch (not possible yet) |
| 1 | Weak | Tests pass, but they prove little |
| 2 | Failed | The diff does not apply, the bug remains, or another test broke |
| 3 | Inconclusive | The checks could not finish or are not built yet |
| 4 | Error | Invalid input or an internal error |

## Safety

- Your repository is never changed. PatchProof works on temporary copies.
- Tests run without network access, as a non-root user, on a read-only system, with memory, CPU, process, and time limits.
- Installing dependencies does need the network. It happens inside a Docker build, not on your machine.
- Containers reduce risk but do not make hostile code completely safe.
- Patched code runs in the same process as the tests, so a deliberately malicious patch could fake its results.

## Known limits

- Only `pytest` is supported, and Windows is untested.
- Tests that need the network, Git history, submodules, or an outside service such as a database will not work.
- Files count as tests if they are in a `test` or `tests` folder, or are named `test_*.py`, `*_test.py`, or `conftest.py`.
- Disk use inside the test folder is not limited.

## Development

```sh
pytest                       # everything; container tests are skipped without Docker
pytest -m "not container"    # fast tests only
```

The design and plan are in [docs](docs/README.md).

# PatchProof

**Tests passed. But what did they prove?**

PatchProof reviews a Python patch by running your tests before and after it, inside isolated Docker containers. Then it breaks the changed lines on purpose to see whether your tests would notice.

| Check | Question |
|---|---|
| 1. Reproduction | Does the test fail before the patch and pass after it? |
| 2. Regressions | Do the original tests still pass? |
| 3. Weakened tests | Did the patch delete, skip, or loosen any tests? |
| 4. Deliberate breaks | Do the tests notice when the changed lines are wrong? |

> **PatchProof finds untested code. It cannot tell you whether a patch is correct.** On [66 AI-written patches for real bugs](experiments/real_bugs/README.md), it flagged 26 of 35 correct patches and only 17 of 30 wrong ones. A [smaller first test](experiments/pilot/README.md) was not convincing either. Weak means part of the change is untested, not that the patch is wrong. Strong does not mean correct.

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
  --diff examples/token-expiry/diffs/adds-untested-limit.diff \
  --target "tests/test_auth.py::test_token_is_invalid_at_expiry"
```

This patch fixes the bug and passes every test, but it also adds a one-hour limit that nothing tests:

```text
[1/4] Reproducing the bug ............ PASS    5.6s
[2/4] Checking the other tests ....... PASS    6.5s
[3/4] Looking for weakened tests ..... PASS    0.0s
[4/4] Breaking the changed lines ..... WARN   12.0s
      The tests caught 5 of 7 deliberate breaks.
      - shop/auth.py:4: '3600' changed to '3601'
      - shop/auth.py:9: 'now < expires_at <= now + MAX_AGE' changed to 'now < expires_at < now + MAX_AGE'

VERDICT: WEAK
```

The full details are saved in `patchproof-report.md`. The other files in `examples/token-expiry/diffs` show the other results:

| Diff | Verdict | Why |
|---|---|---|
| `fixed.diff` | Strong | All checks support it |
| `adds-untested-limit.diff` | Weak | Tests miss 2 of 7 breaks |
| `weakens-a-test.diff` | Weak | An exact assertion became a vague one |
| `breaks-another-test.diff` | Failed | It rejects every token |
| `not-fixed.diff` | Failed | The bug is still there |
| `does-not-apply.diff` | Failed | It was made for different code |

## Use it on your own repository

```sh
patchproof check --repo ./my-project --base COMMIT --diff change.diff --target "tests/test_x.py::test_bug"
```

- `--base` is the commit the diff was made from. The default is `HEAD`.
- Leave out `--target` and PatchProof suggests tests that fail before the patch and pass after it.
- Dependencies are detected from `requirements*.txt`, `pyproject.toml`, and `setup.py`. For test extras, use `--install "pip install -e .[tests]"`.
- Large patches take longer. Limit the work with `--max-breaks` and `--budget`.
- `--json` prints the result for scripts. Run `patchproof check --help` for all options.

| Exit code | Verdict | Meaning |
|---|---|---|
| 0 | Strong | All checks support the patch; this is not a guarantee |
| 1 | Weak | Tests pass, but they prove little |
| 2 | Failed | The diff does not apply, the bug remains, or another test broke |
| 3 | Inconclusive | The checks could not finish or gave unreliable results |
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
- Some deliberate breaks do not change behavior, so no test can catch them. Read the missed ones in the report.
- Text, f-strings, and files other than Python are not broken on purpose. Patches that only delete lines have nothing to break.
- Check 3 reads test code by rules, so it can miss a weakened assertion hidden in a helper function.
- Disk use inside the test folder is not limited.

## Development

```sh
pytest                       # everything; container tests are skipped without Docker
pytest -m "not container"    # fast tests only
```

The design and plan are in [docs](docs/README.md).

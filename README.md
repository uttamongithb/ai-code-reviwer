# PatchProof

**Tests passed. But what did they prove?**

PatchProof finds the parts of a Python patch that your tests do not check. It runs your tests before and after the patch, inside isolated Docker containers, then lists the changed lines that need a test.

| Check | Question |
|---|---|
| 1. Reproduction | Does the test fail before the patch and pass after it? |
| 2. Regressions | Do the original tests still pass? |
| 3. Weakened tests | Did the patch delete, skip, or loosen any tests? |
| 4. Changed lines | Do tests run each changed line, and notice when it is broken on purpose? |

> **PatchProof cannot tell you whether a patch is correct.** Earlier versions gave an overall verdict, Strong or Weak. On [66 AI-written patches for real bugs](experiments/real_bugs/README.md), Weak was given to 26 of 35 correct patches and only 17 of 30 wrong ones, so the verdict was removed. A [smaller first test](experiments/pilot/README.md) was not convincing either.

## Install

You need Python 3.10 or newer, Git, and Docker. PatchProof is tested on Linux. macOS should work but has not been tested.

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
The tests missed 2 of 7 deliberate breaks.

Lines that need a test
  shop/auth.py:4  '3600' changed to '3601'  (not noticed)
  shop/auth.py:9  'now < expires_at <= now + MAX_AGE' changed to 'now < expires_at < now + MAX_AGE'  (not noticed)

[1/4] Reproducing the bug ............ PASS    4.1s
[2/4] Checking the other tests ....... PASS    4.0s
[3/4] Looking for weakened tests ..... PASS    0.0s
[4/4] Checking the changed lines ..... WARN    8.1s
```

The full details are saved in `patchproof-report.md`. The other files in `examples/token-expiry/diffs` show other results:

| Diff | Result | Exit code |
|---|---|---|
| `fixed.diff` | No test gaps found | 0 |
| `adds-untested-limit.diff` | The tests missed 2 of 7 deliberate breaks | 1 |
| `weakens-a-test.diff` | The patch makes the tests weaker in 1 place | 1 |
| `breaks-another-test.diff` | 1 test passed before the patch and now fails | 2 |
| `not-fixed.diff` | 1 target test fails after the patch | 2 |
| `does-not-apply.diff` | The diff does not apply | 2 |
| `fixed.diff` with `--timeout 0.1` | Tests timed out | 3 |

## Use it on your own repository

```sh
patchproof check --repo ./my-project --base COMMIT --diff change.diff --target "tests/test_x.py::test_bug"
```

- `--base` is the commit the diff was made from. The default is `HEAD`.
- Leave out `--target` and PatchProof suggests tests that fail before the patch and pass after it.
- Dependencies are detected from `requirements*.txt`, `pyproject.toml`, and `setup.py`. For test extras, use `--install "pip install -e .[tests]"`.
- Large patches take longer. Limit the work with `--max-breaks` and `--budget`. Breaks run two at a time by default; `--workers 1` runs them one by one. Each container gets `--cpus 2`, so on a 2-CPU machine use `--workers 1` or `--cpus 1` if timings look unreliable.
- `--json` prints the result for scripts. Run `patchproof check --help` for all options.

| Exit code | Meaning |
|---|---|
| 0 | Every check finished and found nothing; this does not mean the patch is correct |
| 1 | The tests pass, but something is not tested |
| 2 | The diff does not apply, the bug remains, or another test broke |
| 3 | A check could not finish or gave unreliable results |
| 4 | Invalid input or an internal error |

One missed break is enough for exit code 1, and some breaks cannot be caught by any test. Read the findings before you make a script depend on this code.

## Safety

- Your repository is never changed. PatchProof works on temporary copies.
- Tests run without network access, as a non-root user, on a read-only system, with memory, CPU, process, and time limits. Each file a test can write is limited to 1 GB, and the workspace is checked after each run against a 2 GB total.
- Only the **original commit's** dependencies are installed, inside a Docker build, with network access. That install runs the repository's build code, so only review repositories you trust.
- A patch that changes dependency files is **not** installed. Its code is tested with the original dependencies, and the report says so.
- The Python base images are pinned by digest, and pytest is pinned to a fixed version. The report records the image and versions.
- A repository's own Git config cannot run commands on your machine. PatchProof disables Git hooks and fsmonitor for every Git call.
- Containers reduce risk but do not make hostile code completely safe.
- Access to Docker is effectively root on this machine. Use rootless Docker or Podman if you can. The report says when Docker runs as root.
- Patched code runs in the same process as the tests, so a deliberately malicious patch could fake its results. PatchProof checks that the recorded results agree with pytest's exit code, and it notes when a diff changes a `conftest.py` file, but a patch that controls pytest can still mislead it.
- Secret redaction in reports is pattern-based and best-effort. Check reports before you share them.
- Report any security problem privately, as described in `SECURITY.md`.

## Known limits

- Only `pytest` is supported. macOS and Windows are untested.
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

## License

[MIT](LICENSE)

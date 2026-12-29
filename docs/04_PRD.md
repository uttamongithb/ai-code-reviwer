# PatchProof — Product Requirements Document (PRD)

**Version:** 0.3  
**Status:** Four checks built; reports test gaps, not a verdict, after two [accuracy](../experiments/pilot/README.md) [experiments](../experiments/real_bugs/README.md)  
**Owner:** Uttam Kumar Bhartiya  
**Related documents:** [Project Idea](01_Project_Idea.md) · [End Goal](02_End_Goal_and_Success_Metrics.md) · [Design System](03_Design_System.md)

## 1. Product summary

PatchProof is a command-line tool for reviewing AI-written Python patches. It applies a diff in a disposable workspace, runs four checks, and lists the changed lines that the tests do not check. It gives no overall verdict, because an experiment showed that a verdict did not identify wrong patches.

**Product promise:** show exactly which parts of a patch are not tested.  
**Explicit non-promise:** PatchProof cannot tell whether a patch is correct or secure.

## 2. Goals

- G1: Review a diff from any source without needing to know which tool made it.
- G2: Support every finding with reproducible evidence.
- G3: Point to the exact changed lines that need a test.
- G4: Test claims about what the findings mean on labeled patches, and publish the results.
- G5: Show which checks are useful and which are not.
- G6: Run untrusted code only in isolation.

## 3. Non-goals for the MVP

- Generating or repairing patches with AI.
- A web dashboard, code graph, database server, or user accounts.
- Languages other than Python, or test frameworks other than `pytest`.
- Hosted execution of user code.
- Automatic merging, pushing, or approval.
- Proving correctness or security.

## 4. Users

- **Python developer reviewing a patch:** "Tell me whether I can rely on these passing tests, and what they missed."
- **Maintainer:** "Give me a consistent report I can attach to a pull request."

## 5. User stories and acceptance criteria

| ID | User story | Acceptance criteria |
|---|---|---|
| US-01 | As a reviewer, I want to check a diff against a local repository. | One command accepts a repository, base commit, diff, and test command; my working files are not changed. |
| US-02 | As a reviewer, I want to know if the bug was reproduced. | The report shows the target test result before and after the patch. |
| US-03 | As a reviewer, I want to know if the patch broke anything. | Tests that passed before and fail after are listed by name. |
| US-04 | As a reviewer, I want to know if tests were weakened. | Removed, skipped, or weakened tests are listed with file and line. |
| US-05 | As a reviewer, I want to know what the tests would miss. | Each untested line shows its place and code. Each unnoticed break shows its file, line, and exact change. |
| US-06 | As a reviewer, I want to see what to do first. | The report starts with the lines that need a test and gives one next step. |
| US-07 | As a maintainer, I want to use the result in scripts. | JSON output and documented exit codes are available. |
| US-08 | As a reader, I want to know what the findings cannot tell me. | Every report states the limit, and the published results include missed bad patches, false alarms, and denominators. |

## 6. Functional requirements

| ID | Priority | Requirement |
|---|---|---|
| FR-01 | P0 | **Input:** accept a local Git repository, base commit, unified diff, test command, and optional target tests. Validate inputs before running code. |
| FR-02 | P0 | **Workspace:** copy the repository at the base commit into a disposable workspace. Never modify the user's working files. |
| FR-03 | P0 | **Diff handling:** confirm that the diff applies cleanly, and separate its test-file changes from its source changes. |
| FR-04 | P0 | **Environment:** install the original commit's dependencies while building the container image, then run all tests with the network disabled. Never install a patch's own dependency files, because that runs its build code with network access. Record the image and package versions. |
| FR-05 | P0 | **Check 1, bug reproduction:** run the target tests on the original source and again on the patched source. If the diff adds the target tests, add only those test changes to the original source for the "before" run. |
| FR-06 | P0 | **Check 2, regressions:** run the original test files before and after the source changes. Report tests that change from pass to fail. |
| FR-07 | P0 | **Check 3, test changes:** compare test files using Python syntax trees. Report deleted tests, added skips, removed assertions, and assertions that became less strict. |
| FR-08 | P0 | **Check 4, deliberate breaks:** list the changed source lines that no test runs. Make small changes to the other changed lines and rerun the tests that run them. Record caught, not caught, timed out, and invalid breaks. |
| FR-09 | P0 | **Flaky tests:** repeat baseline runs a configurable number of times. Exclude nothing silently; disagreement is reported as described in section 7. |
| FR-10 | P0 | **Findings:** apply the documented rules without using an AI model, and give no overall verdict. |
| FR-11 | P0 | **Reports:** produce terminal, Markdown, and JSON output as described in the Design System. |
| FR-12 | P0 | **Evidence identity:** store the commit, diff hash, settings, and tool versions with each report. A changed diff requires a new run. |
| FR-13 | P0 | **Limits:** support configurable time, memory, CPU, and total-break limits. |
| FR-14 | P0 | **Experiment runner:** run a versioned dataset without exposing labels to the checks, then calculate the results separately. |
| FR-15 | P1 | **GitHub Action:** run the tool and post the report on a pull request with minimal permissions. |
| FR-16 | P1 | **Suggested tests:** propose tests for unnoticed breaks. A person must review them, and they never change the findings automatically. |

## 7. Finding rules

Every finding is listed, in this order. The exit code comes from the first group below that has a finding.

| Finding | Condition | Group |
|---|---|---|
| `diff_does_not_apply` | The diff does not apply cleanly; no check runs | Does not apply |
| `run_problem` | Setup fails, a test run times out, or a test file cannot be read | Unreliable |
| `unstable_test` | Repeated runs disagree on a required test | Unreliable |
| `target_did_not_run` | A target test did not run after the patch | Unreliable |
| `target_fails` | A target test fails after the patch | Broken |
| `regression` | A previously passing original test now fails | Broken |
| `untested_lines` | No test runs some changed source lines | Gap |
| `missed_breaks` | The tests did not notice at least one deliberate break | Gap |
| `weakened_test` | A test was deleted, skipped, or weakened | Gap |
| `lost_test` | A previously passing original test no longer runs | Gap |
| `bug_not_shown` | No target test was given, or it already passed before the patch | Gap |
| `breaks_unfinished` | Check 4 did not finish, or produced no usable breaks | Unfinished |

| Order | Group | Exit code |
|---|---|---|
| 1 | Does not apply | 2 |
| 2 | Unreliable | 3 |
| 3 | Broken | 2 |
| 4 | Gap | 1 |
| 5 | Unfinished | 3 |
| 6 | No findings | 0 |

- A test that gives different results in identical runs is not also reported as broken or lost.
- PatchProof makes no breaks in lines that no test runs, because no test could notice them.
- **Missed breaks** are counted as missed ÷ (caught + missed). Timed-out and invalid breaks are reported separately.
- There is no threshold. A share of caught breaks did not separate wrong patches from correct ones in the experiments.

A legitimate patch may intentionally change old behavior and its tests, so `regression` and `weakened_test` can describe a valid change. The report must show the evidence so the reviewer can judge it.

## 8. Command-line interface

```text
patchproof check \
  --repo ./shop-api \
  --base 4f2a91c \
  --diff fix-token.diff \
  --test-command "pytest -q" \
  --target "tests/test_auth.py::test_expired_token"
```

| Option | Purpose |
|---|---|
| `--json` | Print the result as JSON. |
| `--output PATH` | Choose the Markdown report location. |
| `--timeout SECONDS` | Set the limit for each test run. |
| `--budget SECONDS` | Set the total limit for Check 4. |
| `--max-breaks N` | Set the most breaks to try. |
| `--repeat N` | Set the number of baseline runs. |
| `--no-color` | Turn off terminal color. |
| `--verbose` | Show detailed logs. |

| Exit code | Meaning |
|---|---|
| `0` | Every check finished and found nothing |
| `1` | The tests pass, but something is not tested |
| `2` | The diff does not apply, or a test fails |
| `3` | A check could not finish or gave unreliable results |
| `4` | Invalid input or an internal error |

## 9. Architecture

```text
Command-line interface
        ↓
Input validation + diff parser
        ↓
Disposable workspace
        ↓
Container runner (network disabled for tests)
        ↓
Reproduction | Regressions | Test changes | Changed lines
        ↓
Finding rules
        ↓
Terminal + Markdown + JSON

Experiment runner → runs the same tool → compares results with hidden labels
```

- **Language:** Python.
- **Isolation:** Docker containers.
- **Test runner:** `pytest`.
- **Deliberate breaks:** a small built-in generator based on Python's `ast` module. In a trial, `mutmut` 3.10 could limit its work to files but not to changed lines. `cosmic-ray` could limit by line, but added about 30 packages and made 23 breaks for a four-line function. A built-in generator also stays outside the container, so untrusted code cannot influence it.
- **Storage:** JSON files. No database is needed for the MVP.

Each check returns the same result structure, so it can be tested, removed, or evaluated on its own.

## 10. Report data

| Field | Contents |
|---|---|
| `schema_version` | Version of the report format |
| `run` | Commit, diff hash, settings, tool versions, start time, and duration |
| `exit_code` | The same number as the command's exit code |
| `findings[]` | Kind, text, and details |
| `untested_lines[]` | File, first line, last line, and code |
| `checks[]` | Name, status, summary, duration, and findings |
| `tests[]` | Test name with before and after results |
| `test_changes[]` | Type, file, line, and description |
| `breaks[]` | File, line, original code, changed code, and result |
| `not_checked[]` | Checks that did not run and why |

## 11. Edge cases

- The repository has uncommitted changes.
- The diff changes only tests, only documentation, or non-Python files.
- The target test does not exist until the diff is applied.
- The original test suite already has failures.
- A test passes alone but fails with the full suite.
- A deliberate break causes an endless loop.
- A break does not change behavior, so no test can catch it.
- Dependencies cannot be installed or have changed since the base commit.
- The diff changes test settings, CI files, or `conftest.py`.
- The diff tries to write outside the repository.

Each case needs a defined result and an automated test.

## 12. Security and privacy

| Threat | Required protection |
|---|---|
| Malicious repository or patch code | Disposable container, non-root user, no Docker socket, and no access to the user's home folder |
| Data sent out by tests | Network disabled during test runs |
| Malicious dependency during installation | Install inside the image build, never on the host, and without user credentials. Only the original commit is installed; a patch's dependency files are not |
| Resource exhaustion | CPU, memory, process, and time limits |
| Diff writing outside the workspace | Reject absolute paths, parent-folder paths, and unsafe links |
| Secrets in logs | Do not pass host environment variables; redact likely secrets |
| Misleading text in code or logs | Finding rules do not use an AI model |

PatchProof sends no code or usage data to outside services. Containers reduce risk but do not make untrusted code completely safe.

## 13. Evaluation requirements

These requirements applied to the two completed experiments, which used the verdicts of PatchProof 0.2.0. A new claim about what the findings mean needs a test of the same standard.

**Question:** Among AI-written patches that pass the visible tests, can PatchProof identify the ones that are wrong?

### Dataset

- Use Python bugs with known fixes, clear sources, and suitable licenses.
- Record the bug, base commit, patch, patch source, visible tests, hidden tests, and label.
- Include only patches that pass their visible tests, and record how many were excluded.
- Include both correct and incorrect patches, and state the balance.
- Split by bug into calibration and test sets.
- Choose the dataset size before running the test set, and explain what a sample of that size can and cannot show.

### Labels

- A patch is **incorrect** if it fails a valid hidden test or manual review confirms wrong behavior.
- A patch is **correct** if it passes the hidden tests and manual review finds no wrong behavior.
- Mark unclear cases **disputed** and report them separately.
- Finish labeling before viewing PatchProof's verdicts.

### Reporting

- Report every measure defined in End Goal and Success Metrics.
- Publish each patch's verdict, label, and reasons where licenses allow.
- Describe missed bad patches and false alarms individually.
- Do not change thresholds or labels after seeing the test results. Record any correction publicly.

## 14. Non-functional requirements

- **Reliability:** a failed step produces a clear status and preserves completed evidence.
- **Repeatability:** the same inputs, image, and settings should produce the same findings.
- **Performance:** Check 4 stays within its configured time budget. Measure run times before setting targets.
- **Compatibility:** support Linux first; document macOS and Windows support after testing them.
- **Maintainability:** typed code, separate check modules, and automated tests.

## 15. Build order

| Phase | Focus | Exit criterion |
|---|---|---|
| 1 | Input, disposable workspace, container, and Checks 1 and 2 | One known bug produces a correct before-and-after report |
| 2 | Checks 3 and 4, result rules, and full reports | Each result has a reproducible example |
| 3 | Dataset, labels, calibration, and experiment | Results and failures are published |
| 4 | Developer feedback, documentation, and release checks | At least one feedback-based change is complete |

## 16. Risks

| Risk | Response |
|---|---|
| Too few incorrect patches for a useful result | Collect patches from several tools, and state the uncertainty |
| Visible or hidden tests are flawed | Use manual review and publish disputed cases |
| Check 4 is too slow | Limit it to changed lines and relevant tests |
| Some deliberate breaks change nothing, so they are reported as missed | Show each one, and say in the report that no test can catch some of them |
| Similar tools improve or add the same features | Focus on exact lines, clear reports, and published limits |
| Known bugs may have appeared in AI training data | Record patch sources and state this limitation |

## 17. Release checklist

- [x] All P0 requirements have automated tests or recorded evidence.
- [x] Setup works on a clean machine. *Works from a fresh copy and on GitHub's test runners.*
- [x] The user's working files are never changed.
- [x] Tests run without network access.
- [x] Every finding and exit code matches the rules in section 7.
- [x] The experiment can be reproduced from documented commands.
- [x] Results include missed bad patches, false alarms, and limitations.
- [x] No secrets or private data appear in the repository or reports.
- [x] Every public claim is supported by measured evidence.

## 18. Experiment decisions

**Pilot (done):** 185 AI-written solutions to small HumanEval tasks. The result could be luck. See the [pilot report](../experiments/pilot/README.md).

**Real bugs (done):** 66 AI-written patches for 10 bugs from SWE-bench. PatchProof flagged correct patches more often than wrong ones. See the [real-bug report](../experiments/real_bugs/README.md).

**Outcome:** following the decision rule in End Goal and Success Metrics, version 0.3 removed the Strong, Weak, Failed, and Inconclusive verdicts and the `--threshold` option. The four checks now report separate findings. Untested changed lines are useful to show, but they do not separate wrong patches from correct ones.

**Next to measure:** whether developers find the reported gaps useful enough to add a test.

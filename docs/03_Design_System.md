# PatchProof — Design System

**Document version:** 0.3  
**Status:** Four checks built; reports test gaps, not a verdict, after two [accuracy](../experiments/pilot/README.md) [experiments](../experiments/real_bugs/README.md)  
**Related documents:** [Project Idea](01_Project_Idea.md) · [End Goal](02_End_Goal_and_Success_Metrics.md) · [PRD](04_PRD.md)

## 1. Design purpose

PatchProof has two interfaces in the MVP: **terminal output** and a **Markdown report**. Both should let a reviewer see which lines need a test, why, and what to do next, without reading raw logs.

### Principles

1. **Findings first, evidence next.** Put the lines that need a test at the top and the detail below.
2. **Facts, not grades.** Say what was found. Never give the patch a label or a score.
3. **Point to the line.** Show the file, line, and change that went unnoticed.
4. **Quiet by default.** Show logs on request or on failure.
5. **Honest language.** Every report says that PatchProof cannot tell whether the patch is correct.
6. **Never rely on color alone.** Every status includes text.

## 2. Status language

### Findings

Show each finding as one plain sentence with a number. The color follows the exit code.

| Exit code | Terminal color | Example |
|---|---|---|
| 0 | Green | No test gaps found. |
| 1 | Yellow | 3 changed lines are not run by any test. |
| 2 | Red | 1 target test fails after the patch. |
| 3 | Red | Tests timed out after 300 seconds. |

### Checks

| Status | Meaning |
|---|---|
| `PASS` | The check found nothing. |
| `WARN` | The check found something that is not tested. |
| `FAIL` | The check found a broken result. |
| `SKIP` | The check did not run; the reason is shown. |
| `ERROR` | The check could not finish; the reason is shown. |

Do not use labels such as "strong", "weak", "100% safe", "fully verified", or "ready to merge".

## 3. Terminal output

The values in these examples are illustrative.

```text
PatchProof
Repository  shop-api at 4f2a91c
Diff        fix-token.diff (1 source file, 1 test file)

1 changed line is not run by any test.
The tests missed 2 of 9 deliberate breaks.

Lines that need a test
  auth.py:51  return refresh(token)  (no test runs this)
  auth.py:42  'now >= expires_at' changed to 'now > expires_at'  (not noticed)
  auth.py:47  '3600' changed to '3601'  (not noticed)

[1/4] Reproducing the bug ............ PASS    2.1s
[2/4] Checking the other tests ....... PASS    8.4s
[3/4] Looking for weakened tests ..... PASS    0.2s
[4/4] Checking the changed lines ..... WARN   21.7s

Next step
  Add a test that runs auth.py:51.

PatchProof looks for untested code. It cannot tell whether the patch is correct.

Report: patchproof-report.md
```

### Rules

- Fit the main output within 80 columns where possible.
- Show progress for work lasting more than a few seconds.
- Use color only in an interactive terminal, and respect `NO_COLOR` and `--no-color`.
- Avoid animation when output is redirected or running in CI.
- Send results to standard output and errors to standard error.
- With `--json`, print only valid JSON to standard output.

## 4. Markdown report

Use this order:

1. **Findings**, one sentence each, and the limit of what they mean.
2. **Lines that need a test:** untested code, then each deliberate break that no test noticed.
3. **Suggested next step.**
4. **Checks** table: check, status, result, and duration, followed by the findings of each check.
5. **Deliberate breaks** and **test results** in full.
6. **What was not checked** and notes.
7. **Reproduce this run:** commit, diff hash, commands, tool versions, and settings.
8. **Logs** in collapsed sections.

The report must remain readable as plain text and when posted as a pull-request comment. Long lists show the most important items first and state how many are hidden.

## 5. Error messages

Every error states **what happened**, **why if known**, and **what to do next**.

| Avoid | Prefer |
|---|---|
| "Something went wrong." | "Tests timed out after 300 seconds. Increase `--timeout` or choose fewer tests." |
| "Invalid diff." | "The diff does not apply to `auth.py` at line 40. Check that it was made from commit 4f2a91c." |
| "Docker error." | "Docker is not running. Start Docker, then run the command again." |

Error messages must not show secrets. Stack traces appear only with `--verbose`.

## 6. Content voice

| Avoid | Prefer |
|---|---|
| "The patch is correct." | "No test gaps found." |
| "The AI made a mistake." | "This patch still fails the target test." |
| "Mutant survived." | "The tests did not notice this change." |
| "Bad tests." | "These tests do not check line 42." |

Use plain language in the main result. Technical terms such as "mutation testing" may appear in detailed sections.

## 7. Accessibility

- Status is always written as text.
- Output remains understandable without color, icons, or animation.
- Reports use real headings, table headers, and descriptive links.
- Code locations use the `path:line` format.
- Demo videos include captions.

## 8. Design acceptance checklist

- [ ] The findings and the first line that needs a test are visible without scrolling the terminal. *True for the examples (21 lines). A report with many gaps can be longer than a small window.*
- [x] Every status includes text.
- [x] Output is clear with color disabled.
- [x] `--json` output contains no extra text.
- [x] Every finding points to a specific line or test.
- [x] Skipped and failed checks explain why.
- [ ] Reports display correctly on GitHub. *GitHub's Markdown parser reads the example report correctly; still to be viewed on GitHub.*
- [x] No output claims that a patch is correct or incorrect.

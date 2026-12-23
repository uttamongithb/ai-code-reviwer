# PatchProof — Design System

**Document version:** 0.2  
**Status:** Phases 1 and 2 built (all four checks); two [accuracy](../experiments/pilot/README.md) [experiments](../experiments/real_bugs/README.md) done; the verdict does not predict correctness  
**Related documents:** [Project Idea](01_Project_Idea.md) · [End Goal](02_End_Goal_and_Success_Metrics.md) · [PRD](04_PRD.md)

## 1. Design purpose

PatchProof has two interfaces in the MVP: **terminal output** and a **Markdown report**. Both should let a reviewer understand the verdict, the reason for it, and the next step without reading raw logs.

### Principles

1. **Verdict first, evidence next.** Put the result at the top and the detail below it.
2. **Every verdict has a reason.** Never show a label on its own.
3. **Point to the line.** Show the file, line, and change that went unnoticed.
4. **Quiet by default.** Show logs on request or on failure.
5. **Honest language.** Strong evidence is not the same as correct code.
6. **Never rely on color alone.** Every status includes text.

## 2. Status language

### Verdicts

| Verdict | Terminal color | Meaning shown to the user |
|---|---|---|
| **STRONG** | Green | All checks support this patch. This is not a guarantee of correctness. |
| **WEAK** | Yellow | Tests pass, but they prove little. |
| **FAILED** | Red | The patch does not apply, does not fix the bug, or breaks another test. |
| **INCONCLUSIVE** | Blue | The checks could not run reliably. |

### Checks

| Status | Meaning |
|---|---|
| `PASS` | The check supports the patch. |
| `WARN` | The check found weak evidence. |
| `FAIL` | The check found a broken result. |
| `SKIP` | The check did not run; the reason is shown. |
| `ERROR` | The check could not finish; the reason is shown. |

Do not use labels such as "100% safe", "fully verified", or "ready to merge".

## 3. Terminal output

The values in these examples are illustrative.

### While running

```text
PatchProof
Repository  ./shop-api at 4f2a91c
Diff        fix-token.diff (1 source file, 1 test file)

[1/4] Reproducing the bug ........... PASS   2.1s
[2/4] Checking the other tests ...... PASS   8.4s
[3/4] Looking for weakened tests .... PASS   0.2s
[4/4] Breaking the changed lines .... WARN  21.7s
```

### Result

```text
VERDICT: WEAK
The tests caught 3 of 8 deliberate breaks.

Not caught
  auth.py:42   ">=" changed to ">"
  auth.py:47   "return False" changed to "return True"
  3 more in the report

Next step
  Add a test for a token that expires at exactly the current time.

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

1. **Verdict** and a one-sentence reason.
2. **Check summary** table: check, status, result, and duration.
3. **What the tests missed:** file, line, original code, and deliberate break.
4. **Test changes:** tests removed, skipped, or weakened.
5. **Suggested next step.**
6. **What was not checked** and known limitations.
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
| "The patch is correct." | "All checks support this patch." |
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

- [ ] The verdict and main reason are visible without scrolling the terminal.
- [ ] Every status includes text.
- [ ] Output is clear with color disabled.
- [ ] `--json` output contains no extra text.
- [ ] Every Weak verdict points to a specific reason.
- [ ] Skipped and failed checks explain why.
- [ ] Reports display correctly on GitHub.
- [ ] No output claims that a patch is guaranteed to be correct.

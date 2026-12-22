# PatchProof — Project Idea

**Document version:** 0.2  
**Status:** Proposed — not implemented  
**Related documents:** [End Goal](02_End_Goal_and_Success_Metrics.md) · [Design System](03_Design_System.md) · [PRD](04_PRD.md)

> This version changes the product direction. The related documents still describe version 0.1; where they differ, this document is the current idea.

## 1. Elevator pitch

**PatchProof tells a reviewer how much a passing test run really proves about an AI-written patch, and publishes how often its own verdict is right.**

It takes a Python diff from any AI coding tool, runs a set of independent checks, and returns one evidence verdict: **Strong**, **Weak**, **Failed**, or **Inconclusive**.

**Tagline:** *Tests passed. But what did they prove?*

## 2. Problem

AI coding tools produce patches that look right and pass the tests, but a passing test is only as good as the test itself. A patch can pass because:

- The tests never exercise the changed lines.
- The tests run those lines but would not notice if they were wrong.
- The patch weakened, skipped, or deleted a test.
- The original bug was never reproduced in the first place.

Tools already exist for several of these checks separately. The open question for a reviewer is: **which of these signals can I rely on, and how often are they wrong?**

## 3. Target users

- **Primary: Python developers reviewing AI-written changes.** They want a clear reason to trust, question, or reject a patch.
- **Secondary: maintainers and engineering leads.** They want a consistent evidence report on each pull request.

## 4. Proposed solution

```text
Python repository + diff from any AI tool
      ↓
Apply the diff in a disposable copy
      ↓
Check 1: Does the test fail before the patch and pass after it?
Check 2: Do the previously passing tests still pass?
Check 3: Did the patch weaken, skip, or delete any tests?
Check 4: Do the tests catch deliberate breaks in the changed lines?
      ↓
Evidence verdict + line-level reasons
      ↓
Human decision
```

Check 4 is mutation testing limited to the changed lines. PatchProof should reuse an established engine such as `mutmut` where practical instead of rebuilding one.

### Verdicts

| Verdict | Meaning |
|---|---|
| **Strong** | The bug was reproduced, tests pass, no test was weakened, and most deliberate breaks were caught. |
| **Weak** | Tests pass, but at least one check shows they prove little. |
| **Failed** | The diff does not apply, the bug remains, or a previously passing test now fails. |
| **Inconclusive** | The checks could not run reliably, for example because of a flaky test, a timeout, or a setup error. |

The threshold for "most" must be chosen on one set of cases and measured on a separate set. A **Strong** verdict is evidence, not a guarantee of correctness.

## 5. Example report

The values below are illustrative, not measured results.

```text
Patch: fix token expiry check

Bug reproduced before patch    yes
Target test passes after       yes
Other tests still pass         yes (42 of 42)
Tests weakened or removed      none
Deliberate breaks caught       3 of 8

VERDICT: WEAK
Changing ">=" to ">" on auth.py:42 was not caught by any test.
Suggested check: a token that expires at exactly the current time.
```

## 6. What makes it different

| Differentiator | What PatchProof does |
|---|---|
| **Measured verdicts** | Compares its verdicts with hidden tests it never uses, and publishes missed bad patches and false alarms. |
| **Signals compared** | Reports which checks actually help identify bad patches, and which add little. |
| **Works with any AI tool** | Reviews a diff without needing to generate it. |
| **Specific reasons** | Points to the line and the change that the tests failed to notice. |
| **Runs locally** | Code runs on the user's machine or CI, so PatchProof does not host strangers' code. |

Mutation testing on pull requests and detection of weakened tests are existing techniques with existing tools. PatchProof does not claim to have invented them. Its contribution is combining them into one verdict and measuring whether that verdict can be relied on.

## 7. Core experiment

**Question:** Among AI-written patches that pass the visible tests, can PatchProof identify the ones that are actually wrong?

1. Collect AI-written patches for Python bugs that have known correct fixes.
2. Keep the patches that pass the visible tests.
3. Label each one correct or incorrect using hidden tests and manual review.
4. Run PatchProof without giving it access to those labels.
5. Compare the verdicts with the labels.

Report, with numerators and denominators:

- Bad patches flagged ÷ all bad patches.
- Good patches wrongly flagged ÷ all good patches.
- The same two results for each check on its own.
- A baseline that trusts every patch with passing tests.

A negative result is still useful and must be published.

## 8. MVP scope

### Included

- A command-line tool that takes a local Python repository, a diff, and a test command.
- Support for projects that use `pytest`.
- The four checks and the evidence verdict.
- Reports in Markdown and JSON.
- An isolated container run: dependencies are installed first, then tests run with network access disabled.
- The core experiment on a small, versioned set of patches.
- A new run whenever the diff changes, so old evidence is never attached to new code.

### Not included

- Generating patches with AI.
- A web dashboard, code graph, or user accounts.
- Languages other than Python.
- Hosted execution of user code.
- Automatic merging or approval.

### Later candidates

- A GitHub Action that posts the report on a pull request.
- Suggested tests for breaks that were not caught, reviewed by a human.
- A web viewer for reports and additional languages.

## 9. Known risks

| Risk | Response |
|---|---|
| Some deliberate breaks do not change behavior, so no test can catch them | List them for review and avoid treating the score as exact. |
| Mutation testing is slow | Limit it to changed lines and relevant tests, with a time budget. |
| Flaky tests produce false verdicts | Repeat runs and return **Inconclusive** when results disagree. |
| Hidden tests can also be incomplete | Add manual review and publish disputed cases. |
| The verdict does not predict bad patches | Publish the result and keep only the checks that help. |

## 10. Product principles

1. **Evidence before persuasion.** Show commands, results, and uncertainty.
2. **Measure the tool as well as the patch.** Every verdict type has a published error rate.
3. **A human decides.** PatchProof reports; it never merges.
4. **Failures are product data.** Publish them rather than hiding them.
5. **Untrusted input stays untrusted.** Diffs and repository code run only in isolation.
6. **No inflated claims.** Strong evidence is not proof of complete correctness.

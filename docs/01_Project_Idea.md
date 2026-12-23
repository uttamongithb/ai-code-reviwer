# PatchProof — Project Idea

**Document version:** 0.3  
**Status:** Four checks built; reports test gaps, not a verdict, after two [accuracy](../experiments/pilot/README.md) [experiments](../experiments/real_bugs/README.md)  
**Related documents:** [End Goal](02_End_Goal_and_Success_Metrics.md) · [Design System](03_Design_System.md) · [PRD](04_PRD.md)

## 1. Elevator pitch

**PatchProof shows a reviewer which parts of an AI-written patch the tests do not check.**

It takes a Python diff from any AI coding tool, runs four independent checks, and reports what each one found. The main result is the list of changed lines that need a test.

**Tagline:** *Tests passed. But what did they prove?*

## 2. Problem

AI coding tools produce patches that look right and pass the tests, but a passing test is only as good as the test itself. A patch can pass because:

- The tests never exercise the changed lines.
- The tests run those lines but would not notice if they were wrong.
- The patch weakened, skipped, or deleted a test.
- The original bug was never reproduced in the first place.

Tools already exist for several of these checks separately. PatchProof runs them together on one diff and points to the exact lines.

## 3. Target users

- **Primary: Python developers reviewing AI-written changes.** They want to know what the passing tests did not check.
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
Check 4: Do tests run each changed line, and catch deliberate breaks in it?
      ↓
Lines that need a test + findings from each check
      ↓
Human decision
```

Check 4 is mutation testing limited to the changed lines. PatchProof uses its own small generator; the PRD explains why.

### Findings

Each check reports plain facts, for example "3 changed lines are not run by any test" or "The tests missed 2 of 9 deliberate breaks". There is no overall verdict on the patch, and no score.

An earlier version combined the checks into a Strong or Weak verdict. The experiment in section 7 showed that this verdict did not identify wrong patches, so it was removed.

## 5. Example report

The values below are illustrative, not measured results.

```text
1 changed line is not run by any test.
The tests missed 2 of 9 deliberate breaks.

Lines that need a test
  auth.py:51  return refresh(token)  (no test runs this)
  auth.py:42  'now >= expires_at' changed to 'now > expires_at'  (not noticed)
  auth.py:47  '3600' changed to '3601'  (not noticed)

Next step
  Add a test that runs auth.py:51.
```

## 6. What makes it different

| Differentiator | What PatchProof does |
|---|---|
| **Honest about its limits** | Its first verdict was tested against hidden tests, failed, and was removed. The results are published. |
| **Tests and code together** | Looks at the changed code and at what the patch did to the tests. |
| **Works with any AI tool** | Reviews a diff without needing to generate it. |
| **Specific reasons** | Points to the line and the change that the tests failed to notice. |
| **Runs locally** | Code runs on the user's machine or CI, so PatchProof does not host strangers' code. |

Mutation testing on pull requests and detection of weakened tests are existing techniques with existing tools. PatchProof does not claim to have invented them. Its contribution is running them together on one diff, and publishing evidence about what they can and cannot show.

## 7. Core experiment

**Question:** Among AI-written patches that pass the visible tests, can PatchProof identify the ones that are actually wrong?

**Answer: no.** It flagged 17 of 30 wrong patches and 26 of 35 correct ones. See the [real-bug report](../experiments/real_bugs/README.md).

The method was:

1. Collect AI-written patches for Python bugs that have known correct fixes.
2. Keep the patches that pass the visible tests.
3. Label each one correct or incorrect using hidden tests and manual review.
4. Run PatchProof without giving it access to those labels.
5. Compare the verdicts with the labels.

The report gives, with numerators and denominators:

- Bad patches flagged ÷ all bad patches.
- Good patches wrongly flagged ÷ all good patches.
- The same two results for each check on its own.
- A baseline that trusts every patch with passing tests.

A more complete fix often adds code that the visible tests do not run. That code is a real test gap, but it is not a sign of a wrong patch.

## 8. MVP scope

### Included

- A command-line tool that takes a local Python repository, a diff, and a test command.
- Support for projects that use `pytest`.
- The four checks and their findings.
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
| Flaky tests produce false findings | Repeat runs, and report disagreement instead of blaming the patch. |
| Hidden tests can also be incomplete | Add manual review and publish disputed cases. |
| Readers take a test gap as proof that the patch is wrong | State in every report that PatchProof cannot tell whether a patch is correct. |

## 10. Product principles

1. **Evidence before persuasion.** Show commands, results, and uncertainty.
2. **Measure the tool as well as the patch.** Test every claim about what the results mean, and drop it if it fails.
3. **A human decides.** PatchProof reports; it never merges.
4. **Failures are product data.** Publish them rather than hiding them.
5. **Untrusted input stays untrusted.** Diffs and repository code run only in isolation.
6. **No inflated claims.** No test gaps found is not proof of correctness.

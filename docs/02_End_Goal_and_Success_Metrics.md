# PatchProof — End Goal and Success Metrics

**Document version:** 0.3  
**Status:** Four checks built; reports test gaps, not a verdict, after two [accuracy](../experiments/pilot/README.md) [experiments](../experiments/real_bugs/README.md)  
**Related documents:** [Project Idea](01_Project_Idea.md) · [Design System](03_Design_System.md) · [PRD](04_PRD.md)

## 1. Product end goal

Given a **Python repository, a diff, and a test command**, PatchProof should give a reviewer:

- The changed lines that no test runs, and the deliberate breaks that no test noticed.
- A separate finding from each check, without an overall verdict.
- The commands, results, and durations needed to reproduce the findings.
- A clear statement of what was not checked.

**The end goal is not automatic approval. It is a short list of lines that need a test.**

## 2. MVP deliverables

1. A public source repository with setup instructions that work on a clean machine.
2. A command-line tool that runs the four checks in an isolated container.
3. Markdown and JSON reports.
4. At least one complete, reproducible example for each exit code from 0 to 3.
5. A versioned dataset of labeled patches with sources and licenses.
6. An experiment report with results, failures, and limitations.
7. Feedback from developers who tried the tool, and at least one change made because of it.

## 3. Main measure

Two things matter for a test-gap finder. Neither has been measured yet.

| Measure | Definition |
|---|---|
| **Real gaps** | Reported lines that a person confirms are untested ÷ all reported lines checked |
| **Useful gaps** | Reported gaps that a developer would add a test for ÷ all reported gaps shown to them |

### Completed experiment: does the old verdict find wrong patches?

The measures below, and sections 4 and 5, describe how the experiments were judged. They used PatchProof 0.2.0, which still had verdicts.

A patch counts as **flagged** when it passes the visible tests but receives a **Weak** verdict.

| Measure | Definition |
|---|---|
| **Bad-patch detection rate** | Incorrect patches flagged ÷ all incorrect patches with a Strong or Weak verdict |
| **False-alarm rate** | Correct patches flagged ÷ all correct patches with a Strong or Weak verdict |

Always report the two together. Flagging every patch would give perfect detection and be useless.

Report **Inconclusive** patches separately as a share of all patches, so they cannot hide poor results.

**Baseline:** trusting every patch that passes its visible tests detects no incorrect patches and raises no false alarms. PatchProof had to show what it added and what that cost in false alarms. It did not beat this baseline on real bugs.

## 4. Supporting measures for the experiment

- **Results by check:** detection and false-alarm rates for each check on its own.
- **Results without each check:** the change in both rates when one check is removed.
- **Strong-verdict error rate:** incorrect patches rated Strong ÷ all patches rated Strong.
- **Inconclusive rate:** inconclusive runs ÷ all runs, with reasons.
- **Repeatability:** patches with the same verdict on repeated runs ÷ patches repeated.
- **Run time:** median and slowest run, with the machine described.

Every percentage needs its numerator and denominator. Small samples also need a confidence interval.

## 5. Quality gates

### Experiment

- Thresholds are chosen on a calibration set and frozen before the test set is run.
- Patches for the same bug never appear in both sets.
- Labels are hidden from PatchProof during runs.
- Every attempted patch is reported, including exclusions and disputed labels.

### Security and trust

- Repository code runs only inside a disposable container.
- Test runs have no network access.
- Reports contain no known secrets or private paths.
- Changing the diff always requires a new run.

### Usability

- A developer can install the tool and get a first report using only the README.
- A developer can explain which line needs a test, and why, after reading the report.

## 6. Definition of done

- [ ] A clean setup works using only the public README. *Works from a fresh copy; repeat from GitHub after this version is published.*
- [x] All four checks run on a real repository.
- [x] Each exit code from 0 to 3 has a reproducible example.
- [x] Every finding follows the documented rules and points to its evidence.
- [x] Reports include commands, exit codes, durations, and checks that did not run.
- [x] The dataset, labels, and sources are published where licenses allow.
- [x] The experiment can be rerun from documented commands.
- [x] Missed bad patches and false alarms are published.
- [x] Limitations are stated next to the results.
- [x] No unsupported claims appear in public material.

## 7. Anti-metrics

Do not optimize for:

- Lines of code or number of features.
- A single accuracy number without its dataset and denominator.
- A high detection rate that ignores false alarms.
- The number of deliberate breaks generated.
- The number of gaps reported.

## 8. Decision rule when results are weak

If a check does not help identify incorrect patches, remove it from the verdict and publish the finding. If the combined verdict does not beat the baseline, report that plainly and present PatchProof as an evidence report without a reliability claim.

**Applied:** the verdict did not beat the baseline on real bugs, so it was removed in version 0.3. The four checks stay as separate findings.

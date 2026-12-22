# PatchProof — End Goal and Success Metrics

**Document version:** 0.1  
**Status:** Proposed  
**Related documents:** [Project Idea](01_Project_Idea.md) · [Design System](03_Design_System.md) · [PRD](04_PRD.md)

## 1. Product end goal

Given a **small public Python repository and a reproducible issue**, PatchProof should help a reviewer reach an **evidence-backed human decision** with:

- Cited and inspectable code context.
- A proposed diff that applies to the pinned commit.
- Reproduced before-test evidence where a runnable failure exists.
- After-test evidence for the proposed change.
- Sanitized commands, logs, exit codes, and durations.
- A recorded accept/reject/edit decision and exportable diff.
- Clear statements about checks that were not run and remaining uncertainty.

**The end goal is not autonomous merging. It is a trustworthy review workflow.**

## 2. Four-week portfolio end goal

By the end of the MVP window, the intended portfolio package is:

1. A clean public source repository with reproducible setup instructions.
2. A safe public demo using pre-approved repositories and limited or recorded worker capacity.
3. Three indexed Python demo repositories.
4. One reliable end-to-end demonstration case, with additional cases attempted honestly.
5. A ten-issue evaluation dataset and report containing actual results and failures.
6. Five consented developer feedback sessions and at least one implemented feedback-driven change.
7. An architecture diagram, design-system reference, test evidence, and a 3–5 minute technical walkthrough.
8. A public explanation of limitations, security boundaries, and future work.

## 3. Long-term product vision — not MVP commitments

A future version could support more languages, semantic code search, generated regression tests, IDE/CI integrations, and team review workflows. These are vision items only. They must not delay or be implied by the four-week MVP.

## 4. North-star measure

### Evidence-Backed Review Completion (EBRC)

**Definition:** Percentage of attempted evaluation cases that complete the full auditable workflow:

```text
Cited context → applicable diff → reproduced before failure where runnable
→ after-test evidence → human decision → complete sanitized audit record
```

```text
EBRC = fully documented cases ÷ all attempted evaluation cases × 100
```

EBRC measures **workflow completion and evidence quality**, not whether the patch is correct. A case can complete the workflow and still receive a human rejection; that rejection must remain visible.

## 5. Success scorecard

### A. Delivery gates

| Measure | MVP target | Evidence required |
|---|---|---|
| Demo repositories | 3 small public Python repositories indexed | Repository URLs, pinned commits, licenses, index logs |
| Evaluation coverage | 10 cases attempted and reported | Dataset, per-case results, failures, denominators |
| Reliable demonstration | At least 1 complete end-to-end case | Recorded demo plus reproducible local steps |
| Public package | Demo, source, README, architecture, evaluation report, video | Working links and clean-setup test |
| Developer feedback | 5 consented sessions | Feedback notes without private code or personal data |
| Iteration | At least 1 feedback-driven change | Before/after issue, commit, and affected test result |

### B. Quality measures

Report these measures with exact numerators and denominators:

- **File localization@5:** ground-truth file appears in the top five search results.
- **Failure-reproduction rate:** original failure reproduced ÷ cases with a runnable failure test.
- **Clean-apply rate:** proposed diffs that apply cleanly ÷ all proposed diffs.
- **After-test pass rate:** passing after-runs ÷ runnable after-runs, with test selection disclosed.
- **Human-approval rate:** accepted patches ÷ reviewed patches; rejections remain visible.
- **Unsupported-answer rate:** manually confirmed unsupported answers ÷ manually reviewed answers.
- **EBRC:** fully documented workflow cases ÷ attempted cases.

**Baseline first.** Do not tune the dataset, hide difficult cases, or repeatedly revise ground truth merely to improve the score. Any initial quality target must be labeled as a target, not an achieved result.

### C. Security and trust gates

- Zero known secrets or private credentials in the public repository, demo data, logs, or screenshots.
- No unrestricted public code-execution endpoint.
- Every executed test run has a sandbox record, command, exit code, duration, and sanitized log.
- Every exported patch has a human decision record.
- Repository content, issue text, and model output are treated as untrusted.
- Public claims match the implemented deployment mode and measured evidence.

### D. Usability goal

- Target: at least **4 of 5** developer participants can complete the defined core task without verbal rescue.
- Record where participants hesitate, what they misunderstand, and what changed afterward.
- If the target is missed, report it and iterate; do not convert the session into a testimonial.

## 6. Definition of done

PatchProof is ready to showcase only when all applicable items are true:

- [ ] A clean setup works using only the public README.
- [ ] The demo repository imports at a pinned commit and builds its graph.
- [ ] Search results open real file/line citations.
- [ ] The context manifest shows what was supplied to the model.
- [ ] A proposed diff applies in a disposable workspace or fails with a clear error.
- [ ] Before/after commands, exit codes, durations, and sanitized logs are visible.
- [ ] A human can reject/edit/export the patch; no auto-merge exists.
- [ ] All ten evaluation cases have actual outcomes and failure notes.
- [ ] Security boundaries match the deployed demo; no open arbitrary execution exists.
- [ ] Five feedback sessions and at least one resulting iteration are documented.
- [ ] The builder can explain the schema, retrieval, diff validation, sandbox, one bug/fix, and one evaluation failure.
- [ ] No unsupported performance, security, autonomy, or superiority claims appear in public material.

## 7. Anti-metrics

Do not optimize for:

- Lines of code or number of AI features.
- GitHub stars as a substitute for technical evidence.
- A single accuracy percentage without its dataset and denominator.
- Hiding rejected patches or failed test runs.
- Calling selected test passes “complete correctness.”
- Adding languages or integrations before the core workflow is reliable.

## 8. Decision rule when results are weak

If the baseline is weak, **narrow the demo and publish the limitation**. For example, demonstrate cited search and human-written patch verification while automated patch generation remains experimental. A smaller honest system is a stronger portfolio artifact than a hidden-failure demo.

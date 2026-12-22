# PatchProof — Project Idea

**Document version:** 0.1  
**Status:** Proposed  
**Related documents:** [End Goal](02_End_Goal_and_Success_Metrics.md) · [Design System](03_Design_System.md) · [PRD](04_PRD.md)

## 1. Elevator pitch

**PatchProof helps a developer review AI-generated code changes with evidence instead of trust.** It indexes a small public Python repository, retrieves cited code context, proposes a unified diff for a reported issue, runs before/after tests in an isolated workspace, and requires human approval before the patch is exported.

**Tagline:** *Review AI-generated code with evidence, not trust.*

## 2. Problem

AI coding tools can produce plausible explanations and patches, but a plausible answer is not necessarily a correct or safe change. A reviewer still needs to answer:

- Which files and lines are relevant to the issue?
- What context was given to the model?
- Does the proposed diff apply cleanly to the pinned repository commit?
- Can the original failure be reproduced?
- What happens to relevant tests after the change?
- Which checks were not run, and what remains uncertain?
- Who approved the change, and what evidence did they see?

A chat interface alone does not provide a reliable audit trail for these questions.

## 3. Target users

### Primary user: Python developer or technical reviewer

- Works with small public repositories.
- Wants to understand where an issue lives before changing code.
- Needs to inspect a proposed diff and run reproducible checks.
- Values explicit limitations over confident but unsupported answers.

### Secondary user: maintainer or engineering lead

- Wants a reviewable diff, test evidence, and a record of human decisions.
- Needs to understand what was and was not verified.

### Portfolio viewer

- A recruiter, engineer, or developer evaluating Uttam's technical ability.
- Should be able to understand the problem, explore a safe demo, read the evaluation, and inspect the implementation without relying on marketing claims.

## 4. Proposed solution

PatchProof organizes the workflow as one evidence-producing loop:

```text
Public repository
      ↓
Python code graph + cited search
      ↓
Issue-specific context manifest
      ↓
AI-proposed unified diff
      ↓
Disposable before/after test runs
      ↓
Human review + exported decision
      ↓
Evaluation report + documented limitations
```

The system never treats a model response as proof. Tests provide evidence about the selected checks, not a guarantee that the whole program is correct or secure.

## 5. Example use case

A synthetic public Python repository contains a token-expiry bug and a failing test.

1. The reviewer imports the repository at a pinned commit.
2. PatchProof builds a file/symbol/dependency graph.
3. The reviewer searches for token-expiry logic and opens exact source citations.
4. The reviewer enters the issue and selects the reproducible failing test.
5. The system shows the exact context manifest supplied to the model.
6. The model proposes a diff; PatchProof validates that it applies in a disposable copy.
7. The worker records the original failure and the post-patch test result with sanitized logs.
8. The reviewer inspects the diff and evidence, then accepts, rejects, edits, or exports it.
9. The case is added to the evaluation report with its actual outcome.

## 6. Differentiators

| Differentiator | What PatchProof does differently |
|---|---|
| **Cited context** | Shows the files, lines, and retrieval path used for an answer instead of hiding context behind a chat response. |
| **Executable evidence** | Records commands, exit codes, duration, and sanitized before/after logs for selected tests. |
| **Human control** | Requires review and never auto-merges in the MVP. |
| **Security by design** | Uses approved public repositories, pinned commits, secret exclusion, isolated workers, and limited public-demo capabilities. |
| **Transparent evaluation** | Publishes a ten-case benchmark with denominators, failures, and limitations rather than a single impressive accuracy number. |
| **Defensible engineering** | Gives the builder concrete parsing, retrieval, diff, sandbox, database, and UI decisions to explain in an interview. |

## 7. Four-week MVP scope

### Included

- Public GitHub repository import at a pinned commit.
- Three small, appropriately licensed Python demo repositories.
- Python file, symbol, and dependency indexing.
- File tree and interactive graph with an accessible list alternative.
- Keyword/symbol/graph search with exact citations and a retrieval trace.
- Issue input and visible context manifest with a token budget.
- AI-proposed unified diff with clean-apply validation.
- Existing failing-test selection and relevant test-suite execution.
- Isolated before/after test runs with human review and diff export.
- Ten-case evaluation set and downloadable report.
- Safe public demo, README, architecture diagram, setup instructions, and demo video.
- Five developer feedback sessions and at least one documented iteration.

### Not included in the MVP

- Auto-merge or direct pushes to a repository.
- Unrestricted public code execution.
- Private repositories or production credentials.
- TypeScript/JavaScript parsing.
- Custom model training or fine-tuning.
- Multi-tenant billing, teams, or enterprise administration.
- Kubernetes or a distributed production platform.
- Claims of complete correctness, security, or autonomous reliability.

### Later candidates, only after the MVP works

- ZIP upload, semantic embeddings search, generated regression tests, TypeScript parsing, IDE/CI integrations, and additional languages.

## 8. Product principles

1. **Evidence before persuasion.** Show sources, commands, logs, and uncertainty.
2. **Human decision before export.** The model proposes; the reviewer decides.
3. **Small and reproducible before large and impressive.** Three working repositories beat thirty broken demos.
4. **Failures are product data.** Record and display them rather than hiding them.
5. **Untrusted input stays untrusted.** Repository code, issue text, and model output must not gain trusted capabilities automatically.
6. **No inflated claims.** A passing selected test is not proof of complete correctness.

## 9. Intended portfolio outcome

A reviewer should be able to open the project and think: **“This person built a focused system, understands its trade-offs, tested it honestly, and can defend the implementation.”** The goal is not to claim that PatchProof is better than every other tool or that Uttam is better than every candidate.

# PatchProof — Product Requirements Document (PRD)

**Version:** 0.1  
**Status:** Proposed — implementation has not started  
**Owner:** Uttam Kumar Bhartiya  
**Date:** 18 December 2026  
**MVP window:** Four weeks  
**Related documents:** [Project Idea](01_Project_Idea.md) · [End Goal](02_End_Goal_and_Success_Metrics.md) · [Design System](03_Design_System.md)

## 1. Product summary

PatchProof is a developer workspace for reviewing AI-proposed code changes with inspectable context and reproducible test evidence. The MVP imports a small public Python repository at a pinned commit, builds a code graph, retrieves cited context, proposes a unified diff, runs selected before/after tests in an isolated worker, and records a human review decision.

**Product promise:** make the review evidence inspectable.  
**Explicit non-promise:** do not guarantee correctness, security, or autonomous reliability.

## 2. Problem and opportunity

A model can produce a plausible patch without giving the reviewer enough evidence to evaluate it. PatchProof addresses this by connecting four artifacts that are often separated:

1. Source citations and the exact model-context manifest.
2. A validated unified diff.
3. Before/after test commands, exit codes, durations, and sanitized logs.
4. A human decision and evaluation outcome.

The MVP is also a portfolio engineering project. Its value depends on working software, honest evaluation, and the builder's ability to defend the design.

## 3. Goals

### Product goals

- G1: Help a reviewer locate relevant code with exact citations.
- G2: Make model context visible and bounded.
- G3: Produce a reviewable diff that applies to the pinned commit or fails clearly.
- G4: Reproduce available failures and collect after-test evidence in isolation.
- G5: Require a human decision and preserve an audit trail.
- G6: Publish a small evaluation with failures and limitations.

### Portfolio goals

- G7: Deliver a clean repository, safe demo, documentation, and technical walkthrough.
- G8: Obtain five developer feedback sessions and implement at least one iteration.
- G9: Demonstrate full-stack, AI-systems, security, testing, and evaluation judgment without inflated claims.

## 4. Non-goals for the MVP

- Auto-merge, direct push, or autonomous approval.
- Unrestricted public code execution.
- Private repositories, production credentials, or customer data.
- TypeScript/JavaScript parsing.
- Custom model training/fine-tuning.
- Multi-tenant billing, teams, or enterprise administration.
- Kubernetes or a distributed production platform.
- A guarantee that passing tests prove correctness or security.
- Connecting the product or demo to any previous personal/client project.

## 5. Users and jobs to be done

### Primary persona: Python developer/reviewer

**Job:** “When I investigate an issue, help me find the relevant code, inspect a proposed change, and see reproducible evidence before I decide.”

### Secondary persona: maintainer/engineering lead

**Job:** “Show me the diff, test evidence, uncertainty, and human decision so I can review efficiently.”

### Portfolio viewer

**Job:** “Understand what was built, inspect real evidence, and assess the builder's technical judgment.”

## 6. Release scope

### P0 — MVP required

- Approved public GitHub import at a pinned commit.
- Three small public Python repositories with suitable licenses.
- Python file/symbol/dependency indexing and PostgreSQL metadata.
- File tree, graph, and accessible list alternative.
- Keyword/symbol/graph search with exact citations and retrieval trace.
- Issue input, failing-test selection, and visible context manifest.
- LLM unified-diff proposal and clean-apply validation.
- Isolated before/after test execution with resource limits and sanitized logs.
- Human accept/reject/edit/export and decision record.
- Ten-case evaluation dataset, dashboard, and exportable report.
- Safe public demo, README, architecture, setup, tests, and demo video.

### P1 — Add only after P0 is stable

- Semantic/embedding search.
- AI-generated regression-test proposal with human review.
- Saved feedback and additional reviewer notes.
- Additional visualization polish.

### P2 / later

- ZIP import, TypeScript parsing, more languages, IDE/CI integrations, and team workflows.

## 7. User stories and acceptance criteria

| ID | User story | Acceptance criteria |
|---|---|---|
| US-01 | As a reviewer, I want to import an approved public repository at a pinned commit. | Valid URL/commit succeeds; invalid/private/unsupported input gives a safe error; commit and license are stored. |
| US-02 | As a reviewer, I want to explore the repository structure and symbol graph. | File tree and graph show real indexed data; list alternative works by keyboard; empty/error states are clear. |
| US-03 | As a reviewer, I want cited code search. | Every result opens a real file/line at the pinned commit; retrieval trace is visible; no fabricated citation is presented as valid. |
| US-04 | As a reviewer, I want to describe an issue and select a failing test. | Issue, expected behavior, and test selection are saved; missing test is handled as inconclusive rather than fabricated success. |
| US-05 | As a reviewer, I want to inspect model context. | Manifest lists included files/lines, exclusions, token estimate, and retrieval rationale before generation. |
| US-06 | As a reviewer, I want an AI-proposed diff. | Output is a unified diff; it is validated in a disposable copy; invalid output produces a clear failure, not a fake success. |
| US-07 | As a reviewer, I want before/after test evidence. | Commands, phase, exit code, duration, timeout, and sanitized logs are stored and displayed. |
| US-08 | As a reviewer, I want the final decision to remain mine. | Accept/reject/edit/export require explicit action; no auto-merge exists; decision references the evidence version. |
| US-09 | As a maintainer, I want an honest evaluation. | Ten cases have actual outcomes, denominators, failure notes, and downloadable results. |
| US-10 | As a portfolio viewer, I want a safe demo and reproducible setup. | Public demo matches its security mode; clean setup works from README; no secrets or open arbitrary execution exist. |

## 8. Functional requirements

| ID | Priority | Requirement |
|---|---|---|
| FR-01 | P0 | **Repository import:** accept an approved public GitHub URL and full commit SHA; store URL, commit, license, status, and timestamps. Reject unsupported/private input safely. |
| FR-02 | P0 | **Preflight screening:** check repository size/file limits and obvious secret patterns before indexing; exclude `.env`, credentials, keys, and unrelated binary/large files. Screening limitations must be documented. |
| FR-03 | P0 | **Python indexing:** parse approved Python files into files, symbols, and dependency edges using tree-sitter or Python AST; store source hashes and line ranges. |
| FR-04 | P0 | **Repository explorer:** provide file tree, graph, and accessible list; show indexing progress and partial-failure details. |
| FR-05 | P0 | **Cited search:** support keyword/symbol/graph retrieval; return path, line range, commit, score/rank rationale, and a retrieval trace. Semantic search is P1. |
| FR-06 | P0 | **Issue intake:** capture problem, expected behavior, actual behavior, and selected existing test; validate required fields. |
| FR-07 | P0 | **Context manifest:** assemble a bounded context pack; display included/excluded files, line ranges, token estimate, and retrieval rationale before model calls. |
| FR-08 | P0 | **Diff proposal:** request a unified diff using a versioned prompt template and configurable model; treat output as untrusted and validate syntax/application in a disposable copy. |
| FR-09 | P0 | **Test selection:** select an existing reproducible failing test and relevant suite; if none exists, mark verification inconclusive. Generated tests are P1. |
| FR-10 | P0 | **Sandbox execution:** run before/after phases in disposable isolated workspaces with non-root user where feasible, no host mounts/Docker socket, disabled network by default, resource/time limits, and sanitized logs. |
| FR-11 | P0 | **Human review:** provide diff navigation, evidence summary, missing-check warnings, and accept/reject/edit/export actions; store decision and evidence version. |
| FR-12 | P0 | **Evaluation:** maintain ten ground-truth cases and per-case metrics; export JSON and Markdown with failures and denominators. |
| FR-13 | P0 | **Deployment modes:** local full workflow; public portfolio demo restricted to pre-approved data and read-only/recorded or owner-controlled execution. |
| FR-14 | P0 | **Documentation:** README, architecture, design reference, setup, test commands, evaluation method, limitations, and security boundaries. |
| FR-15 | P0 | **Accessibility/responsive behavior:** implement the Design System keyboard, contrast, status, alternative-view, and responsive requirements. |
| FR-16 | P1 | **Feedback:** collect consented reviewer ratings/comments and link them to a patch/evidence version without collecting unnecessary personal data. |
| FR-17 | P1 | **Regression-test proposal:** generate a test only with human review and sandbox execution; never count an unreviewed generated test as independent proof. |

## 9. Core workflows and edge cases

### Happy path

1. Import approved repository at pinned commit.
2. Complete preflight and indexing.
3. Search/explore code and open citations.
4. Enter issue and select existing failing test.
5. Review/edit context manifest.
6. Generate and validate diff.
7. Run before and after phases in isolation.
8. Review diff, logs, and missing checks.
9. Accept/reject/edit/export and record decision.
10. Include actual outcome in evaluation.

### Required edge cases

- Invalid URL, commit, license, or unsupported repository size.
- Private repository or detected likely secret.
- Parsing failure on one file; show partial index rather than silent success.
- No search result or low-confidence retrieval.
- Context exceeds token budget; require user reduction or deterministic truncation with disclosure.
- Model timeout, malformed output, or diff that does not apply.
- Missing/flaky test, timeout, infrastructure failure, or inconclusive result.
- Prompt-injection text in code comments, issue text, or model output.
- Log containing a likely secret; redact and flag rather than display raw content.
- Public-demo user attempts an unauthorized import or execution.

## 10. Technical architecture

```text
Next.js / React / TypeScript
              │ HTTPS
        FastAPI application
          │             │
     PostgreSQL     Context/diff orchestration
          │             │
     Metadata       Configurable LLM API
          │
   Background worker ── disposable isolated test workspace
          │
   Sanitized logs + test evidence
```

- **Frontend:** Next.js/React/TypeScript; graph and diff views follow the Design System.
- **Backend:** FastAPI; versioned prompt templates, context manifests, diff validation, and audit records.
- **Database:** PostgreSQL for metadata and evidence references.
- **Repository snapshots:** private disposable workspace storage; public demo uses approved data only.
- **Worker:** background job with isolated test execution and strict resource boundaries.
- **Model:** configurable provider; record provider/model/version and prompt-template version without logging secrets.

## 11. Data model overview

| Entity | Essential fields |
|---|---|
| `repositories` | id, approved URL, commit SHA, license, size, status, created_at |
| `files` | id, repository_id, path, content_hash, language, line_count |
| `symbols` | id, file_id, name, kind, start_line, end_line |
| `graph_edges` | id, repository_id, source_id, target_id, edge_type |
| `analyses` | id, repository_id, issue_text, context_manifest, token_estimate, model_version, prompt_template_version, created_at |
| `patches` | id, analysis_id, unified_diff, validation_status, review_status, evidence_version, created_at |
| `test_runs` | id, patch_id, phase, command, status, exit_code, duration_ms, timeout, sanitized_log_ref, created_at |
| `evaluation_cases` | id, repository_id, issue, ground_truth_json, expected_test, license/source |
| `evaluation_results` | id, case_id, analysis_id, metrics_json, failure_category, notes |
| `review_decisions` | id, patch_id, decision, reviewer_note, evidence_version, created_at |
| `feedback` | id, patch_id, consent, rating, comment, created_at |

Sensitive raw repository content and raw logs must not be placed in public analytics or public evaluation exports.

## 12. API outline

| Method / endpoint | Purpose |
|---|---|
| `POST /api/v1/repositories` | Import an approved repository at a pinned commit. |
| `GET /api/v1/repositories/{id}` | Retrieve status, commit, license, and index summary. |
| `GET /api/v1/repositories/{id}/graph` | Retrieve graph data; provide list alternative. |
| `POST /api/v1/repositories/{id}/search` | Return ranked cited results and retrieval trace. |
| `POST /api/v1/analyses` | Create issue/context manifest and optionally request a diff. |
| `GET /api/v1/analyses/{id}` | Retrieve manifest, model metadata, and status. |
| `POST /api/v1/patches` | Validate/store a proposed unified diff. |
| `POST /api/v1/patches/{id}/test-runs` | Start an authorized before/after sandbox run. |
| `GET /api/v1/test-runs/{id}` | Retrieve status, exit code, duration, and sanitized log. |
| `POST /api/v1/patches/{id}/review` | Record accept/reject/edit/export decision. |
| `GET /api/v1/evaluations/{id}` | Retrieve aggregate and per-case evaluation evidence. |

Public-demo write/execute endpoints must be disabled or owner-authenticated and rate-limited according to the deployment mode.

## 13. AI and context requirements

- Treat repository code, comments, issue text, retrieved documents, and model output as **untrusted data**.
- Separate instructions from data; never allow repository text to grant tools, secrets, network access, or approval authority.
- Use a versioned prompt template and a bounded context manifest.
- Require citations to resolve to actual indexed file/line ranges; invalid citations are flagged.
- Require unified-diff output and validate it before display/execution.
- Record model/provider/version and prompt-template version; avoid logging secrets or unnecessary raw code.
- Display uncertainty and missing checks; never convert model confidence into a correctness score.
- Generated tests are not independent proof until reviewed and executed; they can share the same misunderstanding as the patch.

## 14. Security, privacy, and abuse prevention

### Threat model

| Threat | Required mitigation |
|---|---|
| Malicious repository or prompt injection | Approved repos, untrusted-data handling, no automatic tool authority, human review |
| Secret exposure | Preflight screening, exclusions, log redaction, public-repo scan before release |
| Arbitrary code execution | Isolated disposable worker, non-root where feasible, no host mounts/Docker socket, network disabled by default |
| Resource exhaustion | Repository/file limits, CPU/memory/time limits, queues, rate limits, timeouts |
| Malicious diff | Disposable-copy validation, diff review, no auto-merge, restricted file scope |
| Data leakage in logs/exports | Sanitization, private raw storage, public-export review |
| Demo abuse | Read-only/pre-approved public mode; owner authentication for any enabled execution |
| Benchmark manipulation | Versioned dataset, all cases reported, denominators and failures visible |

These controls reduce risk; they do **not** justify a claim that the system is completely secure.

## 15. Evaluation requirements

Create ten small public Python issues with versioned ground truth. For each case store repository/commit, issue, expected file(s), runnable test, and source/license.

Report:

- File localization@5.
- Failure-reproduction rate among runnable cases.
- Clean-apply rate among proposed diffs.
- Before/after test outcomes with selected commands.
- Human approval/rejection rate.
- Unsupported-answer rate from manual review.
- EBRC workflow-completion rate.
- Failure categories and limitations.

Every percentage needs a numerator and denominator. Do not remove difficult cases or alter ground truth to improve results. A passing test is evidence about that test, not proof of complete correctness.

## 16. Non-functional requirements

- **Performance targets for the small demo dataset:** interactive search target under 2 seconds at p95 after indexing; test timeout configurable with a documented maximum. Measure and report actual results rather than claiming targets were met.
- **Reliability:** failed imports/indexing/test runs must produce explicit statuses and preserve available evidence.
- **Compatibility:** current versions of major desktop browsers; responsive single-column layout on smaller screens.
- **Accessibility:** WCAG 2.2 AA target as specified in the Design System.
- **Maintainability:** typed API contracts, modular parser/retrieval/worker components, automated tests, and reproducible setup.
- **Observability:** structured status/events and sanitized diagnostic logs; no sensitive code content in analytics.
- **Cost control:** configurable model provider, context budgets, cached indexing where safe, and usage limits for public demos.

## 17. Privacy-preserving product events

Record only necessary events such as `repository_imported`, `index_completed`, `search_completed`, `diff_validated`, `test_run_completed`, `review_decision_recorded`, and `evaluation_exported`, with timestamp, status, duration, and non-sensitive identifiers. Do not send source code, issue text, logs, secrets, or feedback content to third-party analytics.

## 18. Milestones and exit criteria

| Week | Build focus | Exit criterion |
|---|---|---|
| 1 | Import, preflight, Python indexing, graph, cited search | One repository can be explored with real citations and an accessible alternative |
| 2 | Issue/context manifest, diff proposal/validation, sandbox before/after, human review | One known issue completes the full evidence workflow |
| 3 | Ten-case evaluation, dashboard, safe deployment, documentation | Public demo and reproducible evaluation report exist |
| 4 | Five developer sessions, iteration, tests, video, final audit | Feedback-driven change is implemented and all release gates are reviewed |

## 19. Risks and mitigations

| Risk | Mitigation |
|---|---|
| Scope creep | Python only, three repos, ten cases; defer semantic search and extra languages |
| Hallucinated citations/patches | Resolve citations, validate diffs, show uncertainty, require human review |
| Prompt injection | Untrusted-data boundaries, no automatic authority, restricted tools |
| Sandbox escape or abuse | Isolation, limits, no public arbitrary execution, security review |
| Flaky tests | Record repeats/environment, mark inconclusive, avoid cherry-picking |
| Evaluation overfitting | Versioned held-out cases where feasible, publish all failures |
| Model/API cost | Context budgets, caching, usage limits, configurable provider |
| Repository license/privacy issue | Use approved appropriately licensed public repos and synthetic data |
| Weak baseline | Narrow the demo and publish limitations rather than hiding results |

## 20. Release acceptance checklist

- [ ] All P0 user stories have implemented acceptance evidence.
- [ ] Clean setup and documented tests pass in a fresh environment.
- [ ] Public demo matches its declared read-only/owner-controlled mode.
- [ ] No known secrets, private data, host paths, or unrestricted execution are exposed.
- [ ] Citations resolve and diffs are validated.
- [ ] Before/after evidence includes commands, exit codes, durations, and sanitized logs.
- [ ] Human review is mandatory; no auto-merge exists.
- [ ] Ten evaluation cases and actual failures are published with denominators.
- [ ] Five feedback sessions and at least one iteration are documented.
- [ ] Design accessibility checklist is complete.
- [ ] README, architecture, limitations, security boundaries, and video/transcript are available.
- [ ] Every public claim is supported by the implementation and measured results.

## 21. Decisions to confirm before implementation

1. Final three public repositories and their licenses/pinned commits.
2. LLM provider and local development budget.
3. Hosting/worker arrangement and whether the public demo uses recorded evidence or owner-controlled execution.
4. Test-framework choices for each demo repository.
5. Five independent developer reviewers and consent/feedback method.
6. Final performance targets after measuring the small-demo baseline.

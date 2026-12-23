# PatchProof — Product Documentation

**Version:** 0.2  
**Status:** Phases 1 and 2 built (all four checks); two [accuracy](../experiments/pilot/README.md) [experiments](../experiments/real_bugs/README.md) done; the verdict does not predict correctness  
**Owner:** Uttam Kumar Bhartiya  

## Product one-liner

**PatchProof is a command-line tool that tells a reviewer how much a passing test run really proves about an AI-written Python patch, and publishes how often its own verdict is right.**

## Documents

Read in this order:

1. **[Project Idea](01_Project_Idea.md)** — problem, users, solution, differentiators, core experiment, scope, and principles.
2. **[End Goal and Success Metrics](02_End_Goal_and_Success_Metrics.md)** — intended outcome, measures, quality gates, and definition of done.
3. **[Design System](03_Design_System.md)** — command-line and report design, status language, accessibility, and content voice.
4. **[Product Requirements Document (PRD)](04_PRD.md)** — authoritative requirements, verdict rules, architecture, data model, security, evaluation, and build order.

If the documents disagree, the PRD takes priority.

## Scope guardrail

The MVP is limited to **local Python repositories that use `pytest`**, a **command-line tool**, **four checks**, and **one core experiment**. It does not include AI patch generation, a web dashboard, a code graph, hosted code execution, user accounts, or automatic merging.

## Claim guardrail

These documents describe the full planned product. See the [main README](../README.md) for what works today. No feature, benchmark result, user count, security property, or performance level may be described as achieved until it has been implemented and measured.

# PatchProof — Design System

**Document version:** 0.1  
**Status:** Proposed  
**Related documents:** [Project Idea](01_Project_Idea.md) · [End Goal](02_End_Goal_and_Success_Metrics.md) · [PRD](04_PRD.md)

## 1. Design purpose

PatchProof is a **developer evidence workspace**, not a consumer chatbot. The interface must make it easy to move from code context to a proposed diff to test evidence to a human decision without hiding uncertainty.

### Design principles

1. **Evidence first:** citations, commands, exit codes, and logs are primary content.
2. **Calm technical UI:** dense where useful, quiet where possible; no gamified AI styling.
3. **Human control:** review actions are explicit, reversible where feasible, and never disguised as automatic approval.
4. **Progressive disclosure:** show a summary first; reveal logs, graph details, and raw context on demand.
5. **Accessible status:** never communicate meaning through color alone.
6. **Honest language:** distinguish “checks passed” from “correct,” “secure,” or “ready to merge.”

## 2. MVP appearance

- **Theme:** dark-first developer workspace; one polished theme for the MVP rather than two incomplete themes.
- **Layout:** desktop-first three-panel workspace with responsive tablet/mobile summaries.
- **Visual character:** restrained surfaces, thin borders, monospace evidence, one accent color, minimal animation.
- **Motion:** short and functional; respect `prefers-reduced-motion`.

## 3. Color tokens

All final foreground/background pairs must be checked with a contrast tool. Target **WCAG 2.2 AA**: 4.5:1 for normal text, 3:1 for large text and meaningful UI boundaries.

| Token | Proposed value | Use |
|---|---|---|
| `canvas` | `#0B1020` | Application background |
| `surface` | `#121A2B` | Panels and cards |
| `surfaceRaised` | `#1A2438` | Menus, dialogs, raised evidence panels |
| `textPrimary` | `#F4F7FB` | Primary text |
| `textSecondary` | `#B7C3D4` | Supporting text |
| `textMuted` | `#8996AB` | Metadata; validate contrast before use |
| `border` | `#2B3A52` | Separators and control boundaries |
| `accent` | `#8AB4FF` | Primary actions, focus, selected state |
| `accentHover` | `#A5C0FF` | Primary-action hover |
| `success` | `#3DDC97` | Passed-check icon/text with explicit label |
| `warning` | `#F6C85F` | Inconclusive or needs-attention state |
| `danger` | `#FF7B8A` | Failed check or destructive action |
| `info` | `#67C7FF` | Running state and informational notices |
| `diffAddBg` | `#123B32` | Added-line background |
| `diffAddText` | `#B8F5D6` | Added-line text |
| `diffRemoveBg` | `#472532` | Removed-line background |
| `diffRemoveText` | `#FFD1D8` | Removed-line text |

**Rule:** added/removed lines also include `+`/`−` markers and accessible labels. Status badges always include text.

## 4. Typography

| Role | Font | Size / line height | Use |
|---|---|---|---|
| Display | Inter or system sans | 32 / 40 | Rare page title |
| Page title | Inter or system sans | 24 / 32 | Repository or evaluation title |
| Section title | Inter or system sans | 20 / 28 | Major workspace section |
| Body | Inter or system sans | 14–16 / 22–24 | Explanations and forms |
| Metadata | Inter or system sans | 12–13 / 18 | Commit, duration, timestamps |
| Code | JetBrains Mono or `ui-monospace` | 13–14 / 21 | Source, diffs, commands, logs |

- Use real headings in semantic order.
- Avoid long paragraphs in all caps or monospace.
- Code blocks support horizontal scrolling without breaking the page layout.

## 5. Spacing, shape, and layout tokens

### Spacing scale

`4, 8, 12, 16, 24, 32, 48, 64` pixels. Use 4px as the base unit.

### Shape

- Control radius: **6px**
- Card radius: **10px**
- Dialog radius: **16px**
- Standard border: **1px**
- Focus ring: **2px accent + 2px offset**
- Shadows: subtle and secondary to borders; never the only boundary indicator

### Layout

- Maximum content width: **1440px**
- Desktop grid: **12 columns**, 24px gutters
- Repository sidebar: **280px**
- Evidence/review panel: **360–420px**
- Breakpoints: **768px**, **1024px**, **1440px**
- Below 1024px: collapse secondary panels into tabs/drawers.
- Below 768px: provide repository summary, citations, diff, and test status in a single-column flow; complex graph exploration may remain desktop-optimized with a list alternative.

## 6. Component specifications

| Component | Required behavior |
|---|---|
| **Button** | Primary, secondary, ghost, and danger variants; default/hover/focus/active/disabled/loading states; destructive actions require clear labels. |
| **Input / textarea** | Visible label, help text, error text, character limit where relevant, and accessible error association. |
| **Select / combobox** | Keyboard operable, searchable for long repository/file lists, and labeled. |
| **Card** | Title, optional metadata, optional actions; not used to hide essential evidence behind decoration. |
| **StatusBadge** | Text + icon + color for Not run, Running, Passed, Failed, Inconclusive, and Needs review. |
| **CitationLink** | Displays `path:line-line`; opens the exact source location and identifies the pinned commit. |
| **CodeBlock** | Line numbers, horizontal scroll, copy action, wrapping option, and accessible label. |
| **DiffViewer** | Hunks, add/remove markers, file navigation, whitespace toggle, and collapsed unchanged regions. |
| **ContextManifest** | Expandable list of included files/lines, token estimate, exclusions, and retrieval rationale. |
| **GraphCanvas** | Zoom, pan, reset, node selection, and loading/empty/error states; provide a keyboard-accessible list/tree alternative. |
| **TestRunCard** | Phase (before/after), command, status, exit code, duration, timeout, and expandable sanitized log. |
| **EvaluationTable** | Sortable/filterable cases with numerator/denominator, failure category, and link to raw evidence. |
| **EmptyState** | Explains the next action; never shows a blank panel without guidance. |
| **ErrorState** | Plain-language cause, safe retry action, and support/diagnostic reference where useful. |
| **Toast** | Brief confirmation with an accessible live region; critical decisions also remain visible in the audit record. |
| **Dialog** | Focus trap, Escape close, labeled title/description, and focus restoration. |

## 7. Status language

| Status | Label | Meaning |
|---|---|---|
| Neutral | **Not run** | No check has been executed. |
| Info | **Running** | A check is in progress; show elapsed time where useful. |
| Success | **Checks passed** | The selected checks passed; this is not a correctness guarantee. |
| Danger | **Checks failed** | At least one selected check failed; show the log. |
| Warning | **Inconclusive** | Timeout, infrastructure error, missing test, or insufficient evidence. |
| Accent | **Needs review** | A human decision is required. |

Avoid badges such as **“100% safe,” “fully verified,” “bug destroyed,”** or **“ready to merge”** based only on model output or selected tests.

## 8. Core screens

### Screen A — Repository overview

```text
┌──────────────┬─────────────────────────────────────┬──────────────────┐
│ Repository   │ File / symbol / dependency graph    │ Cited search     │
│ pinned commit│                                     │ path:line links  │
│ file tree    │ [Graph] [Accessible list]           │ retrieval trace  │
└──────────────┴─────────────────────────────────────┴──────────────────┘
```

- Primary action: **Analyze an issue**.
- Show import status, commit, license, file count, and indexing errors.

### Screen B — Issue and context

```text
┌────────────────────┬───────────────────────────────┬──────────────────┐
│ Issue description  │ Context manifest              │ Proposed action  │
│ failing test       │ included files/lines          │ token budget     │
│ expected behavior  │ exclusions + retrieval trace  │ Generate diff    │
└────────────────────┴───────────────────────────────┴──────────────────┘
```

- The user can inspect/remove context before generation.
- Repository instructions are displayed as untrusted data, not system commands.

### Screen C — Patch review and evidence

```text
┌───────────────────────────────────────┬───────────────────────────────┐
│ Unified diff with file/hunk navigation│ Before/after TestRunCards     │
│                                       │ commands, exit codes, logs    │
│                                       │ uncertainty + missing checks  │
├───────────────────────────────────────┴───────────────────────────────┤
│ [Reject] [Edit] [Export diff]                 [Accept after review]   │
└───────────────────────────────────────────────────────────────────────┘
```

- Accept is never the default focused action.
- Export remains available after rejection for audit/learning where appropriate.
- The decision record stores the evidence version reviewed.

### Screen D — Evaluation report

- Summary cards show numerator/denominator, not just percentages.
- Filters: repository, failure category, human decision, test availability.
- Every aggregate links to per-case evidence.
- A visible **Limitations** section explains dataset size and selection bias.

## 9. Interaction and accessibility requirements

- Full keyboard operation for search, file tree, diff navigation, dialogs, and review actions.
- `Ctrl/Cmd+K` opens search; `Escape` closes non-critical overlays.
- Visible focus indicator and a skip-to-content link.
- Semantic headings, labels, tables, live regions, and accessible names.
- Graph has a list/tree alternative; diff meaning is not color-only.
- Respect reduced motion; avoid flashing content.
- Logs and code remain readable at 200% zoom without two-dimensional page scrolling except inside code/log regions.
- Demo video includes captions and a text transcript.
- Error messages never expose secrets, tokens, host paths, or stack traces containing credentials.

## 10. Content voice

| Avoid | Prefer |
|---|---|
| “AI fixed it.” | “AI proposed a diff. Review the evidence.” |
| “100% verified.” | “The selected checks passed.” |
| “No problems found.” | “No problems were found by the checks that ran.” |
| “Trust the agent.” | “Inspect the context, diff, and logs before deciding.” |
| “Something went wrong.” | “The test worker timed out after 10 minutes. Retry or inspect the log.” |

## 11. Design acceptance checklist

- [ ] Every core flow works by keyboard.
- [ ] Final color pairs pass the selected contrast target.
- [ ] Every status has text and an icon/marker.
- [ ] Diff and graph have non-color/non-visual alternatives.
- [ ] Loading, empty, error, timeout, and inconclusive states are designed.
- [ ] Review actions clearly show that a human decision is required.
- [ ] Mobile layouts preserve citations, diff markers, and test status.
- [ ] Public screens contain no secrets, private paths, or unsupported claims.

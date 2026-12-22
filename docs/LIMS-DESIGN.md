# LIMS — Product and UI Design Specification

**Version:** 1.1 — Cross-platform visual consistency  
**Date:** 22 December 2026  
**Status:** Implementation baseline for Codex  
**Target:** React + TypeScript web application, desktop-first, with equally consistent Apple and non-Apple experiences on Edge, Chrome, Safari and Firefox, and responsive tablet/mobile views  
**Audience:** Materials scientists, laboratory technicians, laboratory supervisors, quality engineers, quality managers, executives and knowledge authors

> Build an original, premium laboratory workspace informed by Apple's Human Interface Guidelines (HIG): precise typography, familiar interactions, deliberate hierarchy, restrained color, clear feedback, accessibility and respect for the user's context. Do not reproduce any existing Apple application or proprietary UI. This is an enterprise web design system, not an attempt to implement Apple's native frameworks in a browser.

## Contents

- [0. Instructions to Codex](#0-instructions-to-codex)
- [1. Design vision](#1-design-vision)
- [2. Users and high-priority jobs](#2-users-and-high-priority-jobs)
- [3. Information architecture](#3-information-architecture)
- [4. Application shell and composition](#4-application-shell-and-composition)
- [5. Visual system](#5-visual-system)
- [6. Component system — primitive contract](#6-component-system--primitive-contract)
- [7. Data grid — core scientific component](#7-data-grid--core-scientific-component)
- [8. Laboratory operations screens](#8-laboratory-operations-screens)
- [9. Analysis workbench — scientist's environment](#9-analysis-workbench--scientists-environment)
- [10. Comparison workflows](#10-comparison-workflows)
- [11. Statistical analysis and quality engineering](#11-statistical-analysis-and-quality-engineering)
- [12. Data visualization system](#12-data-visualization-system)
- [13. Dashboards and KPI system](#13-dashboards-and-kpi-system)
- [14. Reporting, exports and scientific presentation](#14-reporting-exports-and-scientific-presentation)
- [15. Wiki and technical documentation](#15-wiki-and-technical-documentation)
- [16. Universal states, transactions and interaction feedback](#16-universal-states-transactions-and-interaction-feedback)
- [17. Accessibility, localization and inclusive use](#17-accessibility-localization-and-inclusive-use)
- [18. React architecture and implementation contract](#18-react-architecture-and-implementation-contract)
- [19. Performance and UI reliability targets](#19-performance-and-ui-reliability-targets)
- [20. Verification matrix and release acceptance criteria](#20-verification-matrix-and-release-acceptance-criteria)
- [21. Implementation plan for Codex](#21-implementation-plan-for-codex)
- [22. Design decisions needing product-owner confirmation](#22-design-decisions-needing-product-owner-confirmation)
- [23. References and rationale](#23-references-and-rationale)

---

## 0. Instructions to Codex

This document is normative for presentation and interaction design; **MUST** indicates a release requirement, **SHOULD** a preferred default, **MAY** an optional capability. Functional modules listed here describe desired experience and screen contracts, not permission to invent backend capabilities or statistical results.

1. Inspect the existing project, routing, authentication, role model, API clients, business rules, data types, tests, fonts and component library before modifying anything. If this is a greenfield project, use the architecture in §18.
2. Preserve business workflows, API interfaces, data validation, authorization, numeric precision, audit events and existing integrations. A styling task MUST NOT rewrite domain logic, rename a product, change credentials, reset data, or alter the meaning of an approval.
3. Establish the shared tokens, typography, component primitives, application shell and state patterns first. Every route, including authentication, administration, wiki, documentation, exported previews and keyboard-accessible dialogs, MUST consume them.
4. Build and verify the role-specific workflows using representative, clearly marked synthetic fixtures only in development/demo. Never silently substitute demo data for failed production requests.
5. Use actual API results in production. Where an API, computation, approval policy or data source is missing, display an honest unsupported/unavailable state and record the integration dependency. Do not implement fictional endpoints or use randomly generated metrics.
6. Implement high-value screens in the order in §21. Test them across the Apple/non-Apple browser and device matrix, at the viewport sizes and zoom levels in §20.4. Do not claim HIG alignment or accessibility conformance solely from a screenshot.
7. Maintain a component catalog, token inventory, and visual regression fixtures. Make theme, density, input modes, permissions, error handling and export behavior consistent.
8. Resolve conflicts in this order: user/data safety and integrity → actual approved business requirements → accessibility → this specification → library defaults. Ask for clarification when a conflict changes workflow or scientific meaning. Keep a short decision log.

### Output expected from Codex

- Reusable React components and tokens; accessible navigation and page templates.
- Working permission-aware routes with responsive layouts; states from the existing application wired end to end.
- A role-aware workbench for repeatable data entry, exploratory analysis, comparison, review and reporting.
- A complete component explorer (Storybook or an equivalent protected development route), visual snapshots and functional tests.
- No placeholder controls that appear interactive but do nothing, no silent mock data, no arbitrary charts or KPI definitions.

---

## 1. Design vision

### 1.1 Product character

The experience should feel like a carefully designed professional instrument: quiet, assured, accurate and fast. The data, not the interface, is the visual centerpiece. Think of a scientific notebook, instrument console, analytics workspace and structured knowledge base sharing one visual language.

| Attribute | Translation into web UI |
|---|---|
| Clarity | Strong reading order, explicit units, labels near data, human-readable statuses, restrained typography |
| Familiarity | Predictable sidebar, browser URLs, searchable tables, standard input patterns, conventional selection and editing |
| Consistency | One set of tokens, icons, button behavior, filters, status semantics and date/number formats |
| Feedback | Visible save state, actionable validation, specific errors, durable confirmation of important actions |
| Precision | Right-aligned numbers, tabular figures, traceable methods, stable axis scales, clear provenance |
| Adaptability | Compact and comfortable densities, keyboard access, responsive panes, light/dark themes, reduced motion |
| Focus | One leading task per view; disclose expert controls progressively; avoid decorative panels |
| Trust | Distinguish raw data from calculated results, draft from approved, specifications from control limits, and genuinely unavailable data from zero |

### 1.2 Product design rules

- A page has one primary heading, one main task, one primary action where needed. Secondary actions stay adjacent to the relevant task. Do not add marketing-style hero copy to an operational workspace.
- Dense tables are expected: do not sacrifice meaningful rows to oversized padding, labels or cards. Conversely, do not make the text tiny to fit arbitrary information.
- Visually group related information with alignment, proximity and whitespace. Add borders only when useful. Use surface elevation chiefly for floating controls, dialogs and quick information.
- Prefer neutral surfaces and a single cool blue accent for interaction. Semantic status colors and chart palettes are separate from branding.
- Avoid artificial glass effects over data, gradients, excessive blur, bright shadows, neon, large rounded containers inside other cards and decorative illustrations. Translucency may be used sparingly in a floating overlay only if contrast and performance are preserved; solid surfaces are the default.
- Use normal browser navigation, text selection, scrolling, zoom, context menus and standard shortcuts. Do not imitate macOS title bars, window controls, Apple branding or private design assets.
- Show full values on demand. Do not hide scientific uncertainty, missingness, exclusions or source version behind attractive visuals.

### 1.3 HIG mapping and web interpretation

| Apple HIG theme | Requirement in this application |
|---|---|
| Familiarity and consistency | Common app shell, action ordering, native-feeling accessible controls and keyboard behavior |
| Feedback | Inline validation and clear pending/saved/submitted/error results |
| Flexibility | User-controlled density, reflow, zoom and different input methods |
| Layout and hierarchy | Content-led grid, aligned columns, adaptable panes and prominent current task |
| Typography | One coherent family, clear type scale; resize and reflow rather than truncate critical content |
| Color | Semantic roles; labels, icons and shape reinforce color; themes are tested separately |
| Charts | Data-first legibility, familiar chart types, progressive inspection, accessible data equivalents |
| Accessibility | WCAG 2.2 AA as the applicable web target; HIG as design guidance, not native-platform certification |

Official references are linked in §23. All dimensions, tokens, scientific patterns and architecture below are **LIMS-specific design decisions**, not values prescribed by Apple.

---

## 2. Users and high-priority jobs

| Persona | First screen | Most frequent job | Visual emphasis | Avoid |
|---|---|---|---|---|
| Lab technician | My work / Result entry | Identify sample, record measurements, attach evidence, submit for review | Queue, method, remaining results, validity, save state | Executive dashboards, unnecessary statistical controls, ambiguous zeros |
| Materials scientist | Analysis workspace / Experiments | Design experiment if supported, inspect replicate observations, compare batches and continuous variables, run analyses | Query, methods, sample counts, chart, data provenance | Hiding assumptions or exclusions |
| Laboratory supervisor | Review queue | Investigate exceptions, review submissions, return for correction or approve if authorized | Due dates, conflicts, deviations, audit and evidence | One-click irreversible bulk approvals without validation |
| Quality engineer | Quality / SPC workbench | Monitor stability, compare to specs, review trends and deviations | Limit versions, rules, affected observations, context | Conflating control violations and spec failures |
| Manager / executive | Management dashboard | Understand workload, service levels, result quality, time trends and exceptions | KPI definition, benchmark, trend and drilldown | Unexplained traffic lights, unlabeled averages, fake freshness |
| Knowledge author / administrator | Knowledge / Admin | Maintain methods, SOP references, technical docs, instruments, permissions (where supported) | Version, status, scope, dependencies | Accidental edits to published records or self-granted privileges |

### 2.1 Permission and integrity contract

Roles are illustrative and MUST map to the existing server-authorized permissions. Do not infer access from the client role name. Hide unusable navigation and restricted data; for an action the user expects to find, disable it with a concise reason when disclosure is permitted. Server-side verification remains authoritative, including exports, data query filters and bulk actions. Never return sensitive hidden rows to the browser. A manager's read-only view MUST not expose result editing. Sample labels, methods and specifications MUST be pulled from records with stable IDs, not typed as free text where authoritative lookup is available.

Proposed separation of duties (configure according to approved policy): technician records/submits; authorized supervisor reviews; independent reviewer approves when required; a scientist may analyze eligible data without changing raw measurements; administrator maintains configuration, not necessarily result approval.

### 2.2 Role defaults vs preferences

Default landing route may differ by role, but navigation and names stay consistent. Users may save personal views, filters, column widths, density and dashboard layout where supported. Keep role and facility scope visible in the application context. Preferences do not grant permissions. Key operational screens must remain discoverable without memorizing shortcuts.

---

## 3. Information architecture

### 3.1 Navigation

Use a left sidebar for primary destinations. Organize into stable groups; hide whole groups without accessible destinations. Minimize nested levels. Proposed routes (adapt to existing router):

| Group | Destination | Route | Purpose |
|---|---|---|---|
| Workspace | Overview | `/overview` | Personal or management overview depending on role |
| Workspace | My work | `/work` | Assignments, due dates, drafts and recently touched tasks |
| Laboratory | Samples | `/samples` | Search, accession if supported, sample details and traceability |
| Laboratory | Experiments | `/experiments` | Experiment design/metadata, runs, sample allocation and results |
| Laboratory | Result entry | `/results/entry` | Technician-focused recording and import |
| Laboratory | Review | `/review` | Pending, returned, exceptions, eligible approvals |
| Laboratory | Instruments | `/instruments` | Instrument queue, method and calibration/maintenance status if available |
| Analysis | Analysis workbench | `/analysis` | Query builder, visual exploration, statistical methods |
| Analysis | Batch comparison | `/analysis/batches` | Cohort comparisons including distributions and inference |
| Analysis | Continuous variables | `/analysis/continuous` | X/Y analysis, trends, curves, correlation and relationships |
| Analysis | Quality / SPC | `/analysis/spc` | Statistical process monitoring, rule events and capability |
| Reporting | Dashboards | `/dashboards` | Operational, quality and management dashboards |
| Reporting | Reports | `/reports` | Saved reports, templates, generation history and exports |
| Knowledge | Wiki | `/wiki` | Searchable team and laboratory knowledge |
| Knowledge | Product documentation | `/docs` | Controlled technical/reference content and product guides |
| System | Administration | `/admin` | Authorized methods, specs, units, users, facilities, integrations, audits |
| System | Settings | `/settings` | Theme, density, locale and personal preferences |

Deep-link patterns: `/samples/:id`, `/experiments/:id`, `/results/:id`, `/analysis/:sessionId`, `/review/:submissionId`, `/wiki/:slug`, `/docs/:version/:slug`. Preserve stable resource IDs, meaningful page titles and browser history. Sanitize any URL filters and do not include sensitive information in URL parameters.

### 3.2 Terminology

Use names that match laboratory practice. The following dictionary clarifies proposed UI nouns; actual entity model wins.

| Term | Meaning |
|---|---|
| Sample | Identified physical specimen or received material |
| Batch / lot / heat | Group of material or specimens using the organization's authoritative identifier |
| Experiment | Planned investigation or recorded study with protocol and variables |
| Test / run | Execution of a test method or experimental run |
| Replicate | Repeated measurement with recorded replicate type and identity |
| Observation | Individual recorded measurement or qualitative outcome |
| Result | An observation or method-defined derived outcome, linked to inputs |
| Specification | Approved engineering/quality requirements, with effective version |
| Control limit | Statistical monitoring boundary derived by a configured method and baseline |
| Disposition | Authorized quality decision; distinct from measurement workflow and statistical signals |
| Analysis | Saved dataset, configuration and computation output; not an edit to raw data |

Avoid interchangeable use of “batch”, “sample”, “test” and “result”. Show clear hierarchy: material → batch/lot/heat → sample → test/run → replicate/observation → derived result (relationships may be many-to-many; do not force this hierarchy if the domain differs).

### 3.3 Global search and notifications

- Search with `Ctrl/Cmd+K` as an additive shortcut (not the only path). Label the search field “Search samples, experiments, reports and knowledge”. Show result type, title/ID, context and relevant timestamp; group by type. Debounce, cancel stale requests and respect authorization. Keyboard selection, Enter opens, Escape closes.
- A search result leads to a deep link; no misleading fuzzy match for exact sample identifier scanning. Offer explicit “Exact ID” for barcode/sample lookup.
- Notifications show real pending reviews, job completions or exceptions. Use accessible unread indicator, meaningful title and linked entity. No alert badge for a count not supported by data. Provide notification settings if supported.
- Breadcrumbs appear when drilling into detail, not redundantly on every top-level screen. Respect browser Back, restore scroll position, filters and selection where practical.
- Keep recently opened or pinned records optional and accessible; no separate decorative sidebar section if unused.

---

## 4. Application shell and composition

### 4.1 Desktop shell

Dimensions are CSS pixels at 100% zoom (use rem-compatible typography and reflow).

| Region | Default | Behavior |
|---|---:|---|
| App top bar | 56 px min height | Brand/name, scope, search, notifications, profile; labels wrap/reflow if needed |
| Sidebar | 232 px wide | 200–264 px resize range if required; collapsed rail 64 px only when icons have accessible labels/tooltips; no purely hidden required action |
| Page content | fluid | Standard 24–32 px inline padding; data-heavy workbenches 24 px; fullscreen chart/table available |
| Inspector panel | 336 px wide | 300–420 px; optional, collapses independently; non-modal unless interrupting decision |
| Page heading row | content height, ~72 px initial | Title, essential metadata and contextual primary action; no fixed height clipping |
| Toolbar | 44–52 px min | Search, selected view, filter, sort, export, columns; wrap or overflow secondary actions |
| Status bar (entry/analysis only) | 36–44 px min | Current save/job state, selection or count, optional contextual shortcuts |
| Scroll | independently intentional | Main content scrolls; persist top bar; sticky table headers where appropriate; do not create competing nested scroll regions for ordinary pages |

Left navigation: group labels small neutral, 36–40 px rows, 12 px inline padding, 8 px icon/text gap. Active row has subtle accent-tinted fill, accent text/icon, and programmatic current state. In narrow rail, accessible tooltips supplement labels, not replace aria-labels. Sidebar should not look like a cluster of independent cards.

Header: reserved for app-level navigation; app title “LIMS” or current actual product name, optional facility selector, command/search control, inbox, profile. Do not add top header cards, fake window controls or decorative product slogans. All screens share header unless an approved dedicated scanning/focus workflow needs a compact shell.

### 4.2 Workbench layout

```text
┌────────────────────────────────────────────────────────────────────────────┐
│ LIMS   Facility / lab           Search                   Inbox  Account   │
├──────────────┬─────────────────────────────────────────────────────────────┤
│ Workspace    │ Samples / S-1042                         [Primary action]  │
│   Overview   │ S-1042 · Hot-rolled steel · Lab A                          │
│   My work    ├─────────────────────────────────────────────────────────────┤
│ Laboratory   │ [Overview] [Tests & results] [Files] [History]              │
│   Samples ●  ├───────────────────────────────────────────┬─────────────────┤
│   Experiments│ Toolbar / filters / view                  │ Inspector       │
│   Result entry│                                           │ Sample details  │
│   Review     │ Data grid or chart / selected workspace  │ Method / limits │
│ Analysis     │                                           │ Audit / evidence│
│ Knowledge    │                                           │                 │
│              ├───────────────────────────────────────────┴─────────────────┤
│ Settings     │ 42 observations · Last saved 10:21                            │
└──────────────┴─────────────────────────────────────────────────────────────┘
```

Inspector is context-aware: a single click on the designated row action or selected row (if non-conflicting) reveals details without navigating away; explicit Open detail gives the full record. Selection, inspection and editing are distinct states. Preserve selected entity after data refresh unless removed or access changes; announce removal.

### 4.3 Grid, breakpoints and density

Use CSS Grid/Flexbox and intrinsic sizing. Do NOT fix viewport height or assume all 1440 px screens have the same vertical space.

| Available viewport width | Shell | Dashboard | Data-heavy views |
|---|---|---|---|
| ≥1600 | expanded sidebar, optional inspector | 12-column content grid; up to 4 KPI columns | side-by-side or large chart + data |
| 1280–1599 | expanded sidebar, inspector on demand | 12-column; 3–4 KPI columns based on actual width | chart + collapsible inspector; full-width grid |
| 1024–1279 | compact or collapsed sidebar | 2–3 KPI columns | inspector drawer; avoid forcing 3 panes |
| 768–1023 | drawer/rail | 2 KPI columns | switch chart/data tabs; forms use 1–2 columns |
| <768 | accessible navigation drawer, compact header | 1 KPI column | list/card summary with detail; table scroll for true tabular data; no core interactions hidden |
| 320 CSS px or equivalent zoom | linear reflow, single main column | single column | retain all functionality; component-local horizontal scroll only for essential two-dimensional data |

Use container queries to choose internal card layouts based on available content width, not viewport alone. Column gap 16 or 24px. Content readable width for long wiki/docs prose approximately 72 characters; data tables and charts benefit from full width. Typical form readable maximum 720–960px; side-by-side groups when space permits.

**Density:** Comfortable default: table 40 px min row, controls 36–40 px min, 24 px section padding. Compact optional for desktop power users: table 32 px min row, controls 32 px min, 16 px section padding. Touch mode: controls and main targets at least 44 × 44 CSS px, larger where gloves/field use requires. Density MUST NOT reduce body text or contrast. Rows expand for multiline text, errors, zoom or accessibility settings.

---

## 5. Visual system

### 5.1 Color tokens

The primary experience is light-neutral, monochromatic with a single blue accent. Dark theme is deliberately designed, not inverted. Theme choices: System (default), Light, Dark; store user choice without exposing sensitive data. Use CSS semantic tokens; no route-specific random hex or opacity values. These are proposed LIMS colors, not official Apple system tokens. Validate contrast for every pairing, including hover, disabled where information is needed, focus, data labels and print.

| Semantic token | Light | Dark | Use |
|---|---|---|---|
| canvas | #F5F6F8 | #101216 | app background |
| surface | #FFFFFF | #181B20 | primary pages, cards, tables |
| surface-subtle | #F7F8FA | #20242A | section headers / selected neutral areas |
| surface-raised | #FFFFFF | #252A31 | popover, floating inspector |
| text-primary | #1A1D23 | #F1F3F5 | body, titles, numeric results |
| text-secondary | #4E5968 | #B2BAC6 | metadata, captions, headers |
| text-muted | #626D7C | #9CA6B4 | secondary timestamps, helper text |
| border | #D8DEE6 | #39414D | dividers and table separators |
| control-border | #838D9B | #778391 | essential control outline |
| hover | #EDF1F5 | #2B313A | hover surface |
| accent | #145BC2 | #79B1FF | links/active text |
| accent-solid | #145BC2 | #286BCA | primary button fill |
| on-accent | #FFFFFF | #FFFFFF | primary button text |
| accent-hover | #104B9F | #2059B1 | primary hover |
| accent-soft | #E9F1FF | #172F4D | selection/navigation background |
| focus | #145BC2 | #9CC5FF | focus outline |
| success | #146B43 | #71D5A0 | success/pass semantic text |
| success-soft | #EAF6EE | #173527 | success surface |
| warning | #855100 | #FFC66D | attention/outstanding |
| warning-soft | #FFF3D9 | #3E2C13 | attention surface |
| danger | #B12632 | #FF9BA3 | error/fail semantic text |
| danger-soft | #FCEBEC | #442327 | error surface |
| info | #185BA6 | #8CBFFF | informational message |
| info-soft | #EDF4FC | #18314B | informational surface |
| overlay | rgba(15,23,42,.38) | rgba(0,0,0,.60) | modal scrim |

Use separate qualitative chart palette (§12), not status colors for unrelated test series. Keep color semantics stable; never treat blue as simultaneously “selected” and “failed”.

### 5.2 Typography — one family everywhere

Use **Inter Variable** (approved, self-hosted WOFF2 distribution with its font license retained) consistently across Windows, macOS, Linux, iOS/iPadOS and Android, and across Edge, Chrome, Safari and Firefox. Serve the identical font asset and version to all supported browsers. It provides an original clean and restrained typographic identity. Do not redistribute Apple SF Pro/SF Symbols downloads in a general web application without applicable rights. The OS system fallback is a degraded resilience state only if the web font fails, NEVER the expected design on any particular OS/browser. Verify successful loading of the same Inter binary across every supported platform. Do not prefer SF Pro on Apple or Segoe UI on Windows; changing typeface by OS is prohibited. Self-host fonts to avoid external CDN reliance in internal networks. If the organization already has an approved corporate typeface, define it centrally and replace Inter globally rather than mixing.

```css
@font-face {
  font-family: "Inter";
  src: url("/fonts/InterVariable.woff2") format("woff2");
  font-weight: 100 900;
  font-style: normal;
  font-display: swap;
}
:root {
  font-family: "Inter", system-ui, -apple-system, BlinkMacSystemFont,
    "Segoe UI", Roboto, sans-serif;
  font-size: 100%;
  color: var(--text-primary);
}
body, button, input, textarea, select {
  font-family: inherit;
}
button, input, textarea, select { font-size: inherit; }
.numeric, [data-numeric="true"] {
  font-variant-numeric: tabular-nums lining-nums;
}
```

Use locally hosted italic font only when available/needed. Do not set global typography with multiple contradictory CSS resets. Base font and family apply to all components, charts, axes, KPI values, grids, forms, popovers, sidebars, tooltips, tables, login, PDFs where embedded and icons' associated labels. For technical documentation code blocks and literal machine identifiers only, use `ui-monospace, SFMono-Regular, Consolas, monospace`.

| Role | Size / line height | Weight | Letter spacing | Use |
|---|---|---:|---|---|
| Display metric (large) | 32px / 40px (2rem / 2.5rem) | 600 | −0.025em | Key KPI numbers, not page headline by default |
| Page title | 28 / 36 | 600 | −0.025em | One primary heading |
| Section heading | 20 / 28 | 600 | −0.015em | Major panels |
| Panel title | 16 / 24 | 600 | −0.005em | Card/chart name |
| Body | 14 / 22 | 400 | normal | Main UI text and input |
| Body emphasis | 14 / 22 | 500–600 | normal | Buttons, selected values, row labels |
| Table data | 14 / 20 | 400 | normal | Numeric/text cells |
| Table header | 13 / 20 | 500–600 | normal | Column headings |
| Navigation | 14 / 20 | 500 | normal | Sidebar, tabs |
| Metadata / helper | 12 / 18 | 400–500 | normal | Non-primary labels, timestamps |
| Axis / legend | 12 / 18 minimum | 400–500 | normal | Chart tick labels, legends |
| Long-form docs | 16 / 26 | 400 | normal | Wiki article content |
| Code | 13 / 21 | 400 | normal | Examples and identifiers |

Use rem units derived from a user-respecting root; px table is design reference. Do not set `font-size: 62.5%` or prevent browser text scaling. Avoid uppercase headings, ultra-light weights, excessive tracking and wide letter spacing for ordinary labels. Use title case sparingly; use sentence case in labels/buttons. Avoid semibold entire data rows. Use tabular numbers for column and KPI consistency. Left-align text and labels, right-align comparable numeric values; align decimal places through formatting, not by losing raw precision. Never align all values center.

### 5.3 Spacing and sizing

Base rhythm: 4 px. Spacing scale: 0, 4, 8, 12, 16, 20, 24, 32, 40, 48, 64. Use 8–12 px between related fields, 16–24 px between groups, 24–32 px between sections, 24 px page padding standard. A data-dense view may reduce gaps while retaining semantic grouping. Never insert large empty vertical space solely to appear premium.

| Radius | Value | Use |
|---|---:|---|
| xs | 4 px | status chip internal details, tiny input elements |
| sm | 6 px | dense controls |
| md | 8 px | buttons, input fields, menus |
| lg | 12 px | cards, chart panels, inspectors |
| xl | 16 px | modals and substantial floating panels |
| full | 999 px | small status chip only when useful, toggle track; not every button |

Use 1 px borders (logic responsive to high-contrast modes). Cards generally subtle border and no shadow; reserve elevation for hierarchy:
- low: `0 1px 2px rgba(16,24,40,.05)` (optional card)
- medium: `0 4px 12px rgba(16,24,40,.08)` (popover)
- high: `0 12px 36px rgba(16,24,40,.13)` (dialog/overlay)
- dark: use discernible borders plus subdued black shadow; avoid white glow.

### 5.4 Iconography and imagery

Use one licensed outline icon library, proposed Lucide, at 16px in dense controls, 18px navigation, 20px main toolbar, 24px for empty/error illustrations only where meaningful. Consistent stroke ~1.75–2; match optical size across components. Every icon-only actionable element has an accessible name; tooltip after ~400–600ms plus focus support, not the sole label. Prefer visible icon + text for uncommon or consequential actions. No multicolor emoji, custom imitation of SF Symbols, brand logos, stock photos, or ornamental icons in working views. Real specimen photos, microscopy or instrument plots belong in record evidence, not decorative backgrounds.

### 5.5 Motion

Immediate (~100–150ms) hover/press transition; 150–220ms for panel open/close; 200–250ms for purposeful rearrangements; avoid moving a data point or changing chart position dramatically when new data arrives. Use opacity/transform where feasible. No chart animation that implies evolving measurements; chart transitions not required for accuracy. Respect `prefers-reduced-motion: reduce` with no nonessential motion, and ensure final state is immediately understandable.

## 6. Component system — primitive contract

All components must have a default, hover (where relevant), focus-visible, pressed, disabled, loading, read-only and validation state where applicable. Never rely on hover alone. Each exposes an accessible label/name and follows native keyboard conventions. Visible focus ring: 2 px solid focus token with 2 px offset (or equivalent discernible treatment); avoid being obscured by sticky headers, footers and overlays.

### 6.1 Action controls

| Component | Specification | Interaction |
|---|---|---|
| Primary button | 36–40 px minimum height, padding 10–16px; solid accent, white text | One prominent action per task region; pending disables duplicate submission, preserves dimensions |
| Secondary button | Neutral surface, control border, normal text | For Cancel, Reset, Compare, Export where appropriate |
| Tertiary / text | Transparent or link style | Low prominence; clear hover and keyboard focus |
| Destructive | Danger emphasis only for actual irreversible action | Confirmation names object, scope, outcome; no accidental default |
| Icon button | ≥32px desktop, ≥44px touch, accessible label and tooltip | Only intuitive actions; uncommon action has text |
| Split button / menu | Primary action separate from options | E.g., Export with CSV/PDF choices; keyboard accessible |
| Segmented control | 2–4 mutually exclusive short choices, contained neutral surface | E.g., Chart / Data; selected visible and announced; no fake tabs |
| Tabs | Text labels; subtle selected underline and weight | Related views of same entity; selected state, arrows/keys; lazy fetch only as needed |
| Toggle switch | Immediate binary preference with label | Do not use for an irreversible result submission or multi-step configuration |
| Checkbox | Multi-select or independent options | Include indeterminate state for partial selection; select-all scope explicit |
| Radio group | Small mutually exclusive options | Group with legend; avoid dropdown when 2–5 choices are easy to scan |
| Overflow menu | Labeled ellipsis button | Low-frequency row/section actions; standard focus and dismissal |
| Link | Underline or other non-color affordance on hover/focus and in prose | Navigate, not mutate; opens in same tab by default; external/new tab indicated |

Button labels = active verb + object if ambiguous (“Save draft”, “Submit for review”, “Run analysis”, “Apply filters”, “Download CSV”). Do not use “OK” or “Click here” for domain operations when a specific label is possible.

### 6.2 Input and form controls

| Component | Requirements |
|---|---|
| Text field | Persistent label top, optional hint below; placeholder is example, not label; error line with fix; no forced capitalization |
| Scientific numeric field | Preserve typed decimal text until validated; explicit unit, configured precision/range; scientific notation only if method permits; no default 0; localized display with defined parsing behavior |
| Measurement with qualifier | Input qualifier (e.g. exact, <LOD, >ULOQ, not detected, not tested); numeric value required or withheld per method; show relevant limit; never silently turn censored values into numeric zero |
| Select / combobox | Searchable for large master data; show label plus code, disambiguating metadata; stable IDs; loading/no matches/error; keyboard arrows, Enter, Escape |
| Multi-select | Selected count and chips only when useful; search, remove, clear, apply; long lists virtualized where necessary |
| Date/time picker | Facility timezone visible; exact typed date allowed; calendar optional; ISO timestamps in transport; validate start≤end; clearable only for nullable fields |
| Date range | Presets Today, Last 7 days, MTD, YTD or actual configured fiscal year plus custom range; display inclusive/exclusive semantics; no ambiguous date parsing |
| Text area | Multiline notes, deviation reasons, observations; character count only if limit matters |
| Tag input | Controlled vocabulary when required; free tags only where supported; prevent accidental duplicates |
| File uploader | Drag and drop plus keyboard-accessible browse; allowed file types and limits, queue progress, scan state, retry, cancel, removal permissions; link uploaded file to record |
| Barcode/ID field | Focusable scanning entry and manual fallback; separate exact lookup from text search; no automatic action on arbitrary scanner strings |
| Slider/range | Exploratory numeric filter only, paired with typed bounds; not sole input for validated precise measurements |
| Stepper | For discrete low-range quantities only, no scientific rounding by convenience |
| Color picker | Optional chart customization only; accessible choices; no user change to semantic status colors |
| Form section | Group semantically with headings / fieldsets, persistent labels, explicit required/optional; layout follows reading order |

**Field state:** untouched → editing → valid/invalid → pending server verification → saved/error. Distinguish field validation from out-of-specification: a real measured result outside engineering spec is not necessarily an invalid entry. Allow recording actual observations and flag for review according to policy; do not clamp, “correct”, or reject solely to force compliance.

Required field indicator: use “Required” in accessible label or explained asterisk convention. On submit, show an error summary linked to fields plus inline errors. Avoid validation while a partial numeric string is being typed; validate on blur or when committing the cell, and on submission. Keep user input after backend errors.

### 6.3 Information/feedback components

| Component | Use / behavior |
|---|---|
| Badge / status chip | Icon or readable text plus semantic tone, compact; never badges as decorative labels; sentence case |
| Inline alert | Within relevant section; title, specific impact, corrective action; persist for blocking condition |
| Page banner | Cross-page scope incident, read-only mode, unavailable dependency, data stale with timestamp |
| Toast | Noncritical transient confirmation; announced; no essential error or irreversible approval details solely in toast |
| Dialog | Consequential confirmation, blocking multi-field decision or focused task; focus trap, accessible title, restore focus on close, Escape behavior appropriate to risk |
| Drawer / inspector | Nonblocking record context, editable filters, history and evidence; no trap when modeless |
| Popover | Small contextual controls, date/calendar, definitions, field help; dismissal and focus handling |
| Tooltip | Definition or ambiguous icon help; hover + focus; not necessary to complete a task; no interactive content inside ordinary tooltip |
| Empty state | Explain absence (“No tests assigned to you”), distinguish filter-empty vs truly empty, next appropriate action |
| Skeleton | Same geometry as intended content; avoid fake text or shimmer with reduced motion; set busy state |
| Progress bar | Determinate only with actual progress; name operation and stage; jobs may be indeterminate when total unknown |
| Spinner | Small pending state in relevant context; preserve button label or name |
| Pagination | Show current range, total if known, page size, previous/next; server-side semantics, preserve filter |
| Breadcrumbs | Ancestor links, current entity nonlink; adapt on narrow viewport |
| Timeline | Chronological audit/event list, actor/time/event/source, filter; select event to inspect details |
| Accordion / disclosure | Hide rarely needed advanced controls; make expansion state keyboard accessible; do not hide essential validation |
| Avatar / user | Initials or approved organizational image; name and role in context; no assumption personal image is needed |
| Split pane / divider | Adjustable keyboard-accessible separator and reset; no required drag-only interaction |

### 6.4 Semantic statuses

Use distinct sets; do not collapse independent meanings into one badge. Labels below are suggested; server codes map through a centralized formatter.

| Domain | Example states | Tone |
|---|---|---|
| Result workflow | Draft, In progress, Submitted, Under review, Returned, Approved, Superseded, Cancelled | Neutral / info / warning / success; map only approved transitions |
| Measurement QC | Not evaluated, Within specification, Outside specification, Inconclusive, Missing | Neutral / success / danger / warning / neutral |
| SPC | No detected rule violation, Rule violation, Insufficient baseline, Not evaluated | Neutral or info / warning or danger per rule policy / neutral |
| Review due | On time, Due soon, Overdue, No due date | Neutral / warning / danger / neutral |
| Data freshness | Updated, Refreshing, Stale, Unavailable | Neutral / info / warning / danger |
| Instrument | Available, In use, Calibration due, Out of service, Unknown | Neutral/success / info / warning / danger / neutral |
| Job | Queued, Running, Completed, Failed, Cancelled | Neutral / info / success / danger / neutral |

Show compact label + icon where meaningful. “Approved” is workflow; “Within specification” is compliance; “No detected rule violation” is an SPC interpretation; none implies the others. Avoid green coloring for “higher than last period” until directionality is defined.

---

## 7. Data grid — core scientific component

The data grid is the principal instrument for laboratory work. Use a semantic HTML table for read-only tabular records. Use an accessible grid widget for spreadsheet-style cell editing only where necessary; implement the grid keyboard pattern rather than bolting arbitrary key listeners onto a table.

### 7.1 Anatomy and layout

```text
Results                                               [New result]
[Search by sample / batch] [Filters (2)] [Saved view ▾] [Columns] [Export]
42 records · Material: HR steel · Method: Tensile v3         [Clear filters]
┌───┬──────────┬─────────┬──────────┬────────────┬─────────┬──────────┬──────┐
│ □ │ Sample   │ Batch   │ Property │ Value MPa  │ Spec    │ QC       │ ...  │
├───┼──────────┼─────────┼──────────┼────────────┼─────────┼──────────┼──────┤
│ □ │ S-1042   │ H-291   │ Yield    │     352.40 │ 330–380 │ Within   │ ⋯    │
│ □ │ S-1043   │ H-291   │ Yield    │     391.20 │ 330–380 │ Outside  │ ⋯    │
└───┴──────────┴─────────┴──────────┴────────────┴─────────┴──────────┴──────┘
1–2 of 42                                               [Previous] [Next]
```

Illustrative fictional values only. Values in actual UI are method-, material- and unit-dependent.

- Sticky header within grid. Pin identifying columns only if space and per-user need justify it (sample ID, selection); right edge row actions optional. Pinning and wide tables scroll horizontally within grid region.
- Default row minimum 40/32px; clear horizontal separators; avoid dense vertical line clutter except spreadsheet entry. Optional subtle alternating rows only for long dense tables; test hover/selection separately.
- Column header: label, unit where constant, sort arrow + announced sort state, accessible resize controls, filter indicator when applied. Group headers for related measurements if data warrants; full screen-reader context.
- Natural initial widths: selector 44px, IDs 120–160px, property 140–180px, numeric 100–132px, status 128–160px, timestamps 150–190px, note 220–300px; allow resize/reorder if supported. Use minimum widths and content-based sizing.
- No truncation of sample ID without easy full value access. Long notes may ellipsize in grid with accessible detail. Do not truncate unit or minus sign; value tooltip and full-precision detail where permissions allow.
- Foreground colors stay neutral except status indicators or explicitly relevant flags. Selected row tinted accent-soft with leading checked state; row hover is separate. Editing focus visible; error cell border plus message. Approved or locked records read-only with explicit reason.
- Grid toolbar: search, filter, saved view, sort/column chooser, density, export. Keep export and advanced configuration in overflow on constrained widths. Applied filters summarized with removable tokens; a count without filter context is insufficient.
- Sorting and filtering MUST operate on underlying values, not formatted strings. Server-side where dataset is paginated. Multi-sort order visible. Preserve sort and filters during data refresh without claiming unsupported functionality.
- Empty, loading, failed, permission-denied and stale states replace only affected content; preserve toolbar and scope choices to recover.

### 7.2 Interaction, selection and keyboard

| Action | Behavior |
|---|---|
| Click row action / Open | Opens detail or inspector; selectable checkbox does not open editor |
| Click editable cell / Enter | Enter edit mode only if allowed; expose label/context |
| Tab / Shift+Tab | Move between editable fields or out of grid according to implemented keyboard pattern |
| Arrow keys | Move focus among cells in navigation mode; in edit mode allow normal caret/selection behavior |
| Escape | Cancel current uncommitted cell edit first; close temporary overlay next; do not erase already-saved observations |
| Enter | Commit cell if valid; move as configured for entry workbench; never implicitly approve full submission |
| Ctrl/Cmd+C | Standard selection copy; exported content sanitized appropriately |
| Ctrl/Cmd+V | Paste into authorized editable selection; show mapping/preview for multi-cell paste; never allow writes to locked cells |
| Ctrl/Cmd+Z | Undo uncommitted local edit where supported; cannot undo an approved/audited server decision silently |
| Header checkbox | Select current page by default. Explicit separate “Select all N matching records” if supported and authorized |
| Shift selection | Range selection only if supported; provide non-keyboard equivalent |
| Resize/reorder | Mouse and keyboard-accessible alternatives, restore defaults option |

Bulk selection action bar appears only when selection exists. Include selected count, scope, eligibility and Clear selection. Review affected count before bulk edits or submissions; partial failures list exact IDs and reasons. Avoid implicit “all results” updates. Export selected vs filtered vs all permitted rows explicitly. Do not fetch unauthorized rows to implement select all.

### 7.3 Scientific formatting and data integrity

- Store/transport full precision according to backend contract; display method-configured decimals/significant figures. Show original entered value, canonical value and conversion where relevant. Never apply JS binary float rounding to persist measured decimal values; prefer server-defined decimal string types if warranted.
- Numeric sort uses canonical compatible unit/underlying numeric value where domain supports conversion. Display unit in every column header when fixed; otherwise include adjacent unit column/cell label.
- Distinguish actual zero, blank/unrecorded, missing, not applicable, excluded, below detection limit, above quantitation range and failed measurement; represent as explicit labels/qualifiers, not interchangeable dashes. Include legend/help for symbols.
- Repeated measurements show replicate number, method, specimen identity, run/date and aggregation status. Raw data never overwritten by summary values.
- Spec boundary and comparison rule use effective approved version; allow see “evaluated against v3” and “current v4” separately, never silently recalculate historical disposition on current version.
- Show rounded display and exact underlying detail with clear distinction if they could produce different visual interpretations at limits.
- Column filters support text, exact match, number range with units, date interval, category multi-select, missing/qualified state, workflow/QC status, and saved views.
- Spreadsheet import: preview mappings, validate units, duplicates, IDs, qualifiers, required columns and permissions; explicit import confirmation; failed rows downloadable; do not invent transaction semantics if API cannot guarantee atomic import.

### 7.4 Scale and accessibility

Use server filtering, sorting and cursor pagination whenever supported. Optional client-side virtualization for thousands of loaded rows must preserve stable row IDs, logical focus, keyboard scrolling, row counts, accessible indices, filter state and a non-virtualized/paginated accessible alternative. Target 50 rows/page by default; choices 25, 50, 100, 200 subject to backend. Avoid blocking UI by rendering huge tables. Request only needed data. Provide consistent empty and permission states.

---

## 8. Laboratory operations screens

### 8.1 Authentication and initial session

Keep login focused: app name, existing sign-in method, clear instructions and support link. Neutral surface, no decorative claims, no changed credentials or auth mechanism during styling. Handle failed authentication without exposing sensitive details. After login restore permitted intended route or role landing. Expired session: protect unsaved work according to policy, prompt reauthentication; never silently lose edits. Explicit facility/site selector when scope needs clarification; do not assume facility.

### 8.2 Technician — My work

Primary desktop view: compact overview row with counts (Assigned, Due today, Overdue, Drafts) only if real definitions exist; queue occupies majority of screen. Default filter My assignments, actionable statuses; sorting by priority/urgency only according to policy, then due time.

Columns: task ID, sample ID/barcode, material / batch, required method or test, pending measurements, priority, due time, workflow status, assigned analyst; explicit “Open entry”. Group views Assigned / In progress / Returned / Submitted. Include quick exact sample scan; preserve queue state when returning from entry. Row detail includes method version, instrument, notes and linked SOP. Ineligible task communicates why (locked, calibration, authorization, missing method, etc.).

### 8.3 Sample search and detail

Sample register view: search sample/lot/heat IDs, received date, material, origin, grade, status, test requested, assigned laboratory; filter facets. Show count, result table, optional import/action if supported. Sample detail tabs:
- Overview: identifiers, origin, collection/receipt timestamps, sampling location, material and method scope, custodian if available.
- Tests & results: method list, replicate/results, QC, status and analyst; jump to eligible entry or view.
- Attachments: evidence photos, instrument outputs, worksheets; file metadata and permissions.
- Traceability: sample lineage, parent/child samples, lot/heat, operations, chain of custody where supported.
- History: chronological immutable audit entries and relevant version changes.

Inspector shows selected row's identity, original spec/method, result count and relevant flags. Important warnings (sample hold, missing identification or incompatible method) appear in page context; don't hide in an inspector.

### 8.4 Experiment detail and planning

Workspace header: experiment title/ID, owner, study status, protocol version, date range and primary context action. Tabs Overview / Design / Runs & samples / Results / Analysis / Files / History. Only show Design action if existing workflow supports creating/changing experiments. Fields: objective, hypothesis or investigation question (optional), material groups, factor definitions and units, controlled settings, levels, response variables, replicate plan, sample assignment and protocol attachment. Support categorical and numerical factors, with explicit level order and unit. Do not create fictional randomization or statistical guarantees; surface configured design and deviations.

Runs table shows actual conditions vs planned, timestamps, instrument, sample IDs, replicate identifiers and completion. Editable draft plan is distinct from immutable executed conditions. Preserve linkage across refresh. Results tab allows compare selected run groups and open analysis. Analysts can annotate and save derived analysis without changing measured data.

### 8.5 Result entry — technician focus mode

This is the highest-frequency, highest-integrity screen. Optimize for repeated keyboard entry and barcode scanner operation, with touch alternatives for tablets.

```text
My work / Result entry / S-1042                         [Back to queue]
S-1042   HR steel · H-291 · Test: Tensile · Method v3     [View SOP]
Sample matched ✓   Instrument: selected     Lab: A      Draft
─────────────────────────────────────────────────────────────────────────
Record measurements                            3 of 5 required recorded
Property / replicate          Value        Unit    Requirement    QC
Yield strength · Rep 1        [352.40   ]  MPa     330–380        Within
Yield strength · Rep 2        [        ]  MPa     330–380        Not evaluated
Tensile strength · Rep 1      [468.10   ]  MPa     ...            ...
Elongation · Rep 1            [        ]  %       ...            ...
[+ Add authorized replicate]                 [Attach evidence]
Method deviation [Select or enter reason if applicable]
Notes [                                                                ]
─────────────────────────────────────────────────────────────────────────
Draft saved 10:21    2 required incomplete   [Save draft] [Submit for review]
```

Illustrative UI only. Unit/spec/required rows are loaded from the applicable configured method.

Flow:
1. Locate exact sample via scanning or queue. Display matched ID, material, batch and test. If multiple matches, show explicit choice; if none, preserve input and offer manual lookup. Never direct-enter arbitrary new ID unless approved registration workflow.
2. Method/version and instrument assignment are displayed before measurements. If unavailable, block only actions that truly require it; explain impact and correction path.
3. Autofocus first eligible blank field only after context is confirmed and without stealing focus from another user interaction. Label fields with property, replicate, unit and input qualifier when present.
4. Entry respects method-specific precision, limits, mandatory fields, allowed qualitative values, instrument/calibration policy and replicates. Prepopulate from instrument only when actual ingestion supported; show source, time, mapping and whether verified. Manual values remain traceable.
5. Use Tab/Enter to move to next eligible input; no repetitive modal per measurement. Out-of-spec or method deviation is flagged visibly with reason workflow only if required. Actual observation must not disappear.
6. Save draft explicit, plus optional autosave only if supported. Show Dirty/Saving/Saved at timestamp/Save failed. Never label local edits as server-saved. Persist server revision. In-flight save cannot overwrite newer input. Save failure keeps values and allows retry; navigation prompts only if data could be lost.
7. Preview before submission if consequential: sample/test, result count, missing required fields, QC exceptions, deviations, attachments, actual target review stage. Show Submit for review when eligibility confirmed; server revalidates. Duplicate submit protected.
8. On success announce submission ID/time and status; provide next assigned task or queue action. If partially accepted or conflicting, show exactly which records saved/failed; no false success.

Result entry may support single sample form, multi-replicate matrix, and controlled bulk worksheet. Switch view without losing draft, preserving context. For bulk, columns may be properties and rows samples/replicates; unit and method versions must be unambiguous. If samples use unlike methods/units, split homogeneous worksheets or label per cell.

### 8.6 Review and approval

Queue: Submitted / In review / Returned / Approved / exceptions with real counts, overdue filtering, assignment and scope. Detail split layout: review summary and results evidence on left, inspection/audit on right (drawer on smaller screen), sticky contextual action footer. Include:
- submission identity, author/time, method and spec effective versions;
- raw values, replicates, derived values, units, comparison logic, qualitative flags, QC findings;
- supporting evidence, deviation comments and audit/history;
- differences since last submitted version (previous vs current, exact values);
- reviewer notes and clear Return for correction / Approve actions according to permission.

Return requires reason per policy; approval confirmation shows scope and action effect, optional acknowledgment/e-signature only if existing backend and validated policy support. Do not implement a checkbox pretending to be a legally compliant electronic signature. Approval state is server-authoritative; prevents duplicate attempts. Locked approved records support request correction/amendment (new revision) according to actual policy; never overwrite old revision or hide changes. If two reviewers act on different versions, show conflict and require refresh/review.

### 8.7 Instruments / methods / specs / administrative screens

Use same grid-detail template for configuration masters and instruments. Version methods and specs, display effective dates, units, valid scopes (material/grade/test), owner, approval/published state and historical links if supported. Edit version in draft; preview impact; server-confirm publish; prohibit accidental deletion of referenced records. Archive rather than delete if backend allows. For instrument detail show actual status, calibration record, maintenance reference, and linked tests; indicate data freshness and unknown status. Enforce permission scopes in administrative screens and API. No ambiguous “Configure all” action.

---

## 9. Analysis workbench — scientist's environment

Analysis is an investigation environment, not a static dashboard. Keep configurable steps reproducible and expose the evidence behind conclusions.

### 9.1 Layout and flow

```text
Analysis workbench    Untitled analysis / Saved analysis       [Save analysis]
Dataset: [Material ▼] [Property ▼] [Time range] [Filters (3)] [Run query]
Dataset summary: 1,240 observations · 12 batches · 18 missing · Method v3
┌──────────────────────┬───────────────────────────────────────┬─────────────┐
│ Configuration        │ Visualization                         │ Findings    │
│ Chart / analysis type│ Yield strength by batch (MPa)         │ N / excluded│
│ X axis / grouping    │        distribution / scatter         │ Statistics  │
│ Y property / unit    │                                       │ Warnings    │
│ Replicate handling   │                                       │ Methods     │
│ Method / assumptions │                                       │ Provenance  │
│ [Run analysis]       │ [Chart] [Data] [Statistics]             │             │
└──────────────────────┴───────────────────────────────────────┴─────────────┘
Query executed ... · Dataset snapshot / as-of ...                 [Export ...]
```

On smaller viewports, move configuration into an expandable panel, findings below chart, Chart/Data/Statistics as tabs. On large monitors, allow chart full-screen and resizable panes. Default no chart until a meaningful dataset is selected; never render random trend.

### 9.2 Dataset selector and filter builder

- Choose authoritative data source/record type, time or experiment scope, material/grade, batch/heat, sample type, method/spec versions, property, unit, test lab/instrument, status and other available dimensions.
- Default to eligible approved results when relevant; allow explicit Draft/Other only if authorized and with obvious indicator. Never mix workflow status invisibly.
- Query builder supports typed operators (equals, in, between, exists, missing, contains) where appropriate, AND/OR groups with readable summary; no arbitrary SQL path through UI. Show total queried, filters, date field/timezone and data freshness.
- Distinguish “data loaded” and “analysis run”. Config changes mark output “Configuration changed — run again” until new run; don't show previous chart under a new label as if recomputed.
- Summary preflight: observation count (N), unique samples, unique batches, missing/qualified observations and exclusions, eligible date range, units, method/spec versions, group counts. Warn when mixing methods/units/specs or comparing incomparable conditions.
- State how replicates and missing/censored data are handled: raw observations, one per sample, defined aggregate, paired observations, etc. Display effective N for each output; do not infer independence from repeated readings. Any exclusion has field/rule/reason and count. Require user action where policy mandates.
- Saved configurations preserve filters, decisions, statistical method, parameters and dataset snapshot reference, version and run timestamp when backend supports. If not snapshot-capable, label “rerun against current data” and do not imply exact reproducibility.

### 9.3 Running computations

Use actual validated backend/analysis service or explicitly reviewed deterministic client calculation where architecturally appropriate. Do not turn display-format helpers into statistical algorithms. State machine: Idle → Querying → Ready → Running → Completed / Failed / Cancelled; indicate stale after changes. Large jobs may queue; show job ID, actual stage and evidence of completion, cancel if supported. Previous results are labeled and optionally retained for comparison with their original conditions. Do not show false progress percentages or confidence when the method result is unavailable.

Result region includes selected method, dataset, N, parameters, assumptions/diagnostics, numerical output with units, chart, warnings, exact data/table and citation to internal method documentation where available. Provide interpretation cautiously: “difference observed” instead of automatically claiming causality or a practically important difference.

---

## 10. Comparison workflows

### 10.1 Batch / lot / heat comparison

**Question:** Are distributions of a material property different across batches under comparable conditions?

Components:
- Cohort A / B or multiple named groups selected by actual batch IDs, time range or metadata; show group labels, membership count and unit. Avoid “Batch 1” if real IDs available.
- Property/test method, specimen conditions and specification version compatibility filters; explain when comparison has mixed definitions.
- Default box plot plus individual observations (jitter only for visibility), group summary (N, median, mean, SD if appropriate, IQR, min/max), and exact data view. Use common axis range for side-by-side charts; show group N on category labels or adjacent table.
- Overlay shared specification band only when valid for all selected groups, otherwise show group-specific limits annotated or compare as separate panels. A reference line cannot imply a shared limit if spec versions differ.
- Optional histogram/density faceting, grouped bar/dot plots with uncertainty, pairwise difference/interval table, ANOVA or appropriate alternative if computed. If statistical assumptions not met or insufficient data, surface warning and suggest an appropriate method rather than auto-declaring a winner.
- Distinguish sample-weighted and batch-weighted summaries; display aggregation rule. Trend “better/worse” only if agreed directionality exists.
- Clicking a group or observation opens accessible supporting record list, with filter context. Clear selection restores complete groups.

```text
Batch comparison — Yield strength (MPa)
Cohorts: [H-291 ×] [H-292 ×] [H-305 ×]   Method: Tensile v3
N by cohort: 24 / 21 / 19 · excluded: 2 (view)
┌─────────────────────────────────┬───────────────────────────────┐
│ Box plot + raw points           │ Summary                       │
│ Common Y-scale; Spec if shared  │ Batch  N  Median  IQR  Mean   │
│     H-291  H-292  H-305         │ ...                           │
└─────────────────────────────────┴───────────────────────────────┘
[Distribution] [Statistical test] [Data] [Methods & provenance]
```

### 10.2 Continuous variable analysis

**Question:** How does a material response vary with another measured quantity, process variable or time?

- X and Y selectors show property and unit, numerical/temporal type. Color, symbol or facet by batch/material/test method; no unbounded color proliferation. Optional third variable via size only when scientifically meaningful and legend explains it.
- Pair data using recorded sample/run/time keys; explicitly show alignment rule, join type, paired N, unmatched observations and time tolerance if applicable. Never zip unrelated series row-wise. Never silently interpolate measurements.
- Default scatter plot for two continuous variables, line plot for genuinely ordered series/time or response curves; show markers, actual points and gaps. For curves across specimens, distinguish each specimen/test run; do not connect independent points as a single continuous line.
- Fit/trend line optional after user chooses method. Display method, parameters, confidence or prediction interval type/level as returned, diagnostics, sample size and domain. Do not extrapolate outside observed data silently.
- Support zoom/pan, reset, brush selection and linked selected rows; keyboard or typed range alternative. Keep original range accessible. Log scale optional only with allowed values; warn or block nonpositive values rather than dropping silently. Mark transformed scale clearly.
- Correlation matrix, scatter matrix, residual plots, marginal distributions and faceting available only with adequate data and computation support. Correlation is an association, not causal evidence.
- For continuous time-series analysis, distinguish irregular observations vs regular series, missing gaps, aggregation/resampling interval and timezone. If resampling/interpolation is used, show original points, method and derived-data marker.

### 10.3 Materials science examples (illustrative, not dataset requirements)

| Investigation | X / grouping | Y / response | Recommended view |
|---|---|---|---|
| Mechanical property differences across heats | Heat/batch | Yield strength (MPa) | Box + points; summary table |
| Stress–strain curves | Strain (% or dimensionless, labeled) | Stress (MPa) | Line per specimen, synchronized cursor, defined sampling/alignment |
| Temperature vs hardness | Test temperature (°C) | Hardness (scale specified, e.g. HV) | Scatter + optional fit, facet by grade/method |
| Chemical composition vs elongation | Carbon (mass %) | Elongation (%) | Scatter with grade/batch grouping |
| Thickness vs tensile strength | Thickness (mm) | Tensile strength (MPa) | Scatter, actual paired observations |
| Test completion over time | Day/week | Tests completed (count) | Line or bar, complete intervals |
| Chemistry profile across elements | Element category | Measured composition with unit | Dot/interval panels; avoid combining unlike scales without clear normalization |

Do not hardcode example ranges or engineering criteria. A method may use different units, precision and eligibility; those are authoritative configuration.

---

## 11. Statistical analysis and quality engineering

The UI must present a method-specific input form, preflight, numerical/graphical result and scientific metadata. Implement methods only with validated calculation support. Default alpha, confidence level, estimator, baseline, distribution, sample size and missing handling MUST be visible and configurable where supported; no implied universal defaults. Examples below are candidate methods, not guarantees of availability or appropriateness.

| Analysis family | Inputs / decisions exposed | Output components / details |
|---|---|---|
| Descriptive statistics | Groups, N policy, replicate treatment, estimator, missing/qualified values | N, excluded count, mean, SD (sample/population labeled), median, quartiles, IQR, range, optional CI with method |
| Distribution | Bin width/count or rule, density bandwidth if computed, grouping, weights | Histogram, ECDF, KDE, box/violin, quantile table; compare consistent bins/scales |
| Normality / distribution assessment | Selected method, minimum N, significance level | QQ plot, statistic, p-value if available, limitations; lack of rejection does not prove normality |
| Two-group inference | Paired vs independent, method/assumptions, confidence level, alternative hypothesis | Difference/effect size and interval, statistic/p-value, N, test assumptions and warnings |
| Multi-group inference | Response/group, factors, interactions if supported, method, multiplicity handling | Group estimates/intervals, ANOVA/alternative table, post-hoc comparisons with correction and effect sizes |
| Regression | Response, predictors, transformations, fit model, handling of missing/collinearity | Coefficients and units, intervals, fit diagnostics, residual plots, prediction limits when available |
| Correlation | Pairing, Pearson/Spearman/etc. method, pairwise vs complete cases | Correlation matrix, scatter, effective N per pair, uncertainty or p-value where computed |
| DOE / factor analysis | Factor levels, run order, planned vs actual, replicate/blocking structure | Main effects/interaction plots, model table, residuals, deviations; actual design limitations |
| SPC | Chart family, subgroup, time ordering, baseline version, rule set, exclusions | Centerline, UCL/LCL, rule events, subgroup sizes, control state, versioned baseline |
| Capability | Specification version, distribution/estimator, within vs overall variation, stable-process context | Cp/Cpk or Pp/Ppk when valid; method, N, limits, uncertainty if supplied, caution when unsupported/unstable |
| Measurement-system analysis | Operator/instrument/part/replicate design; crossed vs nested if relevant | Variation components, repeatability/reproducibility metrics, assumptions and method-specific thresholds |
| Multivariate / PCA | Feature list/units, scaling, missing handling, model choices | Explained variance, score/loading plots, component axes, preprocessing and caveats |
| Time-series analysis | Timefield, sampling interval, aggregation, seasonality/trend/model options | Actual series, decomposition/forecast if available, validation, uncertainty bands; clearly mark future/derived |

### 11.1 Statistical output rules

- Present estimate, uncertainty, effect size and effective N together if returned; p-value alone is not a decision. Distinguish statistical significance from engineering significance. Do not label non-significance as equivalence without an appropriate equivalence procedure.
- Show test null/alternative and chosen parameters, actual implementation/version, data scope, diagnostics and warnings. If test cannot be computed, state reason (e.g. insufficient observations, no variation, unsupported dataset).
- Display p-values with sensible precision; never render a tiny nonzero value as `0.000` as if exact; use bounded notation while retaining raw output. Use symbols and labels consistently.
- No auto-imputation, outlier removal, normalization, weighting or averaging without explicit recorded policies. Outliers are observations; flag, don't silently discard. If transformed, clearly show transform and raw data access.
- Reports contain analysis configuration and relevant warnings so exported chart/table is not detached from its scientific meaning.

### 11.2 SPC workbench

Selections: material/property/test, time interval, chart family (I-MR or X-bar/R/S and appropriate attribute chart when supported), subgroup definition, ordering dimension, baseline period/version and configured rule policies (e.g. Western Electric, Nelson; label exact subset/definition). Surface current baseline sample count, eligibility, version, creation/effective date, center and limits, method and exclusions.

- Centerline, calculated control limits (UCL/LCL), and engineering spec limits (USL/LSL) have different labels and styles. Tooltips show exact type and source/version. Never present a spec as a calculated process control limit or vice versa.
- Overlay spec only when relevant and compatible. Separate line styles: centerline solid neutral, UCL/LCL dashed distinct neutral/blue-gray, spec dashed/dotted contrasting color; direct labels and legend plus accessible text.
- Highlight triggered observations using shape + color + event marker; selected rule shows definition, affected sequence, timestamp/subgroup, related observations and baseline. Provide event list below chart, with drilldown into authorized measurements.
- Handle missing data, insufficient baseline, changed spec, varying subgroup sizes and multiple rule violations explicitly. Do not silently connect gaps or infer control limits when unavailable.
- Baseline setup/re-baseline: preview selected observations, exclusions and method; identify previous and proposed baseline, reasons and effective interval; save approved new version via actual policy. Do not recalculate historical flagged state silently or auto-baseline without visibility. If recalculating for exploration, mark as “Exploratory baseline” with its own configuration.
- Capability cards include dataset period, N, spec, estimator, process stability context, and reason if not applicable. No generic threshold judgment until approved thresholds/assumptions configured.
- Distinguish rule signal, specification failure, missing data and workflow approval in event/table styling.

## 12. Data visualization system

### 12.1 Chart selection catalog

Every chart is chosen for the analytical task. Render the simplest valid chart first; progressively reveal advanced visualizations. Do not place every chart type on a dashboard because the library supports it.

| Intent | Preferred type | Alternatives / guardrails |
|---|---|---|
| Compare categorical counts | Horizontal bar or column | Start at zero; order meaningful, labels/units visible |
| Track change over ordered time | Line with points | Clearly label gaps, interval and aggregation; no fabricated smooth curve |
| Compare actual vs target | Dot/bullet, paired bar or line with target | Show both benchmark and actual, same scale; label baseline |
| Show distribution | Histogram, ECDF | Bins and N visible; KDE only with bandwidth/assumptions disclosed |
| Compare distributions | Box + observations, faceted histogram | Violin only with meaningful density support; whisker definition visible |
| Compare estimates/uncertainty | Dot + interval, error bar | Specify interval type (SD, SE, CI, quantiles) and level |
| Examine bivariate relationship | Scatter | Optional fit supported by computation; area/density for overplotting with disclosed binning |
| Examine factors or curves | Grouped lines / interaction plot / faceting | Match axes for comparable panels; group by actual run or specimen |
| Understand multivariate association | Correlation heatmap, scatter matrix | Diverging centered scale, numeric values, N per pair |
| Monitor process stability | Control chart | Distinguish control vs spec limits; event list |
| Show cumulative contribution | Pareto bar + cumulative line | Dual scales labeled; no unrelated dual axis |
| Show composition | Stacked bar or 100% stacked | Denominator and totals explicit; donut only for few, mutually exclusive parts and total |
| Compare shift/waterfall effects | Waterfall | Each contribution mathematically reconciles to start/end; show signs and units |
| Show workflow or lineage | Sankey/alluvial, tree, directed graph | Flows reconcile whenever representing counts; don't confuse repeated tests with distinct samples; table equivalent |
| Visualize spatial/material map | Heatmap with labeled coordinates, calibrated image overlay | Real scale/resolution, legend, dataset-specific orientation and scale bar |
| Show workload by time | Calendar/heatmap, time-bar or Gantt | Distinct status/lateness from quantity; show date/timezone |
| Display forecast / uncertainty | Actual and forecast lines plus interval fan | Mark forecast start, horizon, interpretation/coverage, intervals and model validation if available |
| Show multivariate profiles | Aligned small multiples / parallel coordinates | Radar optional only for fixed common normalized scales with disclosed normalization; not main statistical comparison |

### 12.2 Common chart frame

A reusable `ChartPanel` includes:
1. Title that identifies metric and grouping (e.g., “Yield strength by heat”).
2. Context line (unit, date, lab, scope, N, aggregation or applied method when relevant).
3. Plot and clearly placed axis titles/units, ticks and legend.
4. Context controls (chart-type switch where meaningful, legend toggles, fit, time range, zoom/reset, full screen, export).
5. Accessible summary/data table link, warning/footer with provenance or freshness if needed.
6. Loading/empty/error/unsupported/stale states with honest text.

Avoid card decoration and gratuitous icons. Default chart height ~300–360px for dashboard, 380–560px analysis; adjustable/full screen when detailed. Mini sparklines ~56–72px only with nearby timeframe/delta/value and accessible equivalent. Plot area gets priority over labels and large padding; avoid chart title duplicated by page title. Fit long labels via wrapping/rotation judiciously, or horizontal bar. Input-to-plot interactions do not move focus unpredictably.

### 12.3 Plot styling defaults

| Element | Specification |
|---|---|
| Background | surface token; no gradient or plot backdrop decoration |
| Grid lines | low-contrast neutral, major grid only by default, enough to estimate values |
| Axes | neutral, legible labels 12–13px minimum; unit explicitly visible; correct zero handling for bars |
| Line | 1.75–2.25px; avoid arbitrary smoothing; optional dashed style for series/derived/forecast |
| Point | ~5–7px visual diameter, bigger interactive hit target; actual data, opacity for overplotting with count |
| Bars | 4px max subtle radius (not misleading end shapes); consistent spacing; true baseline |
| Legend | labels plus pattern/shape; keyboard accessible visibility; don't rely solely on legend color |
| Reference | distinct line style and direct annotation; tooltip source/value |
| Tooltip | neutral raised panel with formatted value, exact unit, sample/group ID, timestamp when relevant, status/source; no essential hover-only info |
| Selection | accent outline/crosshair; preserve series identity; selected marks plus count |
| Axis bounds | dynamic for lines/scatter when justified; zero for ordinary bars; common scale across comparable charts; visible scale type |
| Range breaks | Do not silently break axis or alter scale; explicit gap/break treatment if method supports |
| Chart title | neutral text; avoid all caps; data source in supporting context |
| Annotation | meaningful events, limit changes, tests or selected observations; no decoration |

Categorical palette (starting order; validate for plot background and neighboring series, augment with symbols/dashes/direct labels):

| Series | Light | Dark |
|---|---|---|
| 1 | #235FB8 | #80B4FF |
| 2 | #007D80 | #66D2D1 |
| 3 | #9B4D9E | #D5A6EA |
| 4 | #A86B16 | #FFC477 |
| 5 | #3F7044 | #8ACF91 |
| 6 | #855E45 | #E0AD91 |
| 7 | #546680 | #AEBFD9 |
| 8 | #AD4967 | #F1A6BE |

More than ~6–8 simultaneous series: filter, facet or label directly; do not depend on indistinguishable hues. Keep stable series color keyed to identity throughout a session and across related charts, independent of sorting. Use perceptually ordered sequential ramp for intensity/quantity and diverging for signed deviation/correlation with meaningful midpoint (e.g. 0). Show numeric legend scale, unit, missing-data treatment (neutral hatch or labeled blank), and exact value on focus.

### 12.4 Interactions and accessibility

- Hover/focus inspect values; click/tap selects; clear selection explicit. Tooltips never intercept chart navigation. Crosshair for continuous variables, synchronized among relevant aligned charts when selected.
- Interactive legend toggles visibility and announces state. “Show all”/reset. Never recompute statistics silently based on visual series visibility; if visibility changes analysis dataset, require explicit apply/rerun and label.
- Brush selection updates linked table with a count and range; provide alternative numeric range controls. General zoom/pan via controls and reset; do not hijack browser zoom/scroll. Provide keyboard steps/selection and no drag-only action.
- Alternative data table includes displayed precision, actual values/qualifiers and filters; a concise accessible chart summary names measure, axes, groups/time span, source and key known pattern (computed only if supported).
- Mark missing gaps, rejected points and derived/imputed values explicitly; never connect unrelated observations. Downsampling must preserve visible extremes when scientifically relevant and disclose rendered points vs total; detailed points retrievable or table accessible.
- PNG/SVG/PDF export includes readable title, legend, units, selected range and relevant annotation; CSV/data export includes actual permitted dataset and metadata/config where applicable. Chart export must not use screenshot-only for data access.
- Respect theme and reduced motion; print/light PDF view verified independently.

---

## 13. Dashboards and KPI system

### 13.1 Design for decisions

A dashboard answers a defined set of questions for its audience. Top row shows the few most actionable metrics, not all possible measures. Below, combine trend, breakdown and exception list with direct drilldown. Use layout proportional to significance; do not create a wall of identical tiny cards.

```text
Management dashboard                       [Lab / facility] [Period] [Export]
Updated 11:05 · 1–22 Dec · Compared with previous equivalent period
[Samples received] [Tests completed] [On-time completion] [Pending review]
[Lab workload and completion trend             ][Review backlog by age    ]
[Turnaround distribution / actual vs SLA       ][Exceptions by category   ]
[Recent material/test exceptions — actionable, filterable table           ]
```

Technician home emphasizes tasks, scientist home recent experiments/analyses, supervisor home review/exception backlog; management overview uses shared KPI components and actual accessible metrics. A global date/facility selector must propagate to all relevant panels; panels with fixed or incomparable time windows display their own scope. Drilldown carries date, facility, filters and selected measure/segment.

### 13.2 KPI contract

```ts
type KpiTrend = "up" | "down" | "flat" | "unknown";
type Directionality = "higher-is-better" | "lower-is-better" | "neutral" | "unknown";
type KpiDisplay = {
  id: string;
  label: string;
  definition: string;
  value: number | string | null; // null is not zero
  unit?: string;
  formattedValue?: string;
  periodLabel: string;
  scopeLabel: string;
  computedAt?: string;
  dataAsOf?: string;
  baselineLabel?: string;
  baselineValue?: number | null;
  deltaLabel?: string; // prepared with correct absolute/relative or percentage-point meaning
  trend: KpiTrend;
  directionality: Directionality;
  status: "ready" | "loading" | "stale" | "unavailable" | "error";
  numerator?: number;
  denominator?: number;
  definitionVersion?: string;
  drilldownUrl?: string;
};
```

KPI card: 12px secondary descriptive label or 14px medium title, 28–32px value, adjacent unit 14px, baseline/period plus delta icon/label, optional trend plot, definition link/popover and detail action. Height usually 120–160px without sparkline, 170–200px with trend. All comparable cards aligned on value baseline; never grow a card to fill empty space. Use neutral values, status tint only when agreed directionality or target matters. If declining performance is good, use sign and semantic interpretation separately. If baseline zero/missing, show “No comparable baseline” or actual supported absolute delta, not infinite percentage.

### 13.3 Suggested metrics requiring business definition approval

No KPI may go live without an approved numerator/denominator, entity grain, time field, inclusion/exclusion rules, timezone, aggregation and scope. Example candidates (adapt to actual workflows):

| Metric | Candidate definition / grain | Suggested follow-up |
|---|---|---|
| Samples received | Distinct accessioned sample IDs received in period | Intake register |
| Tests completed | Distinct test execution IDs reaching defined completion event in period | Completed test list |
| Pending tests | Eligible nonterminal test IDs at selected as-of time; backlog, not period flow | Task queue |
| Pending review | Distinct submitted records awaiting authorized final disposition at as-of time | Review queue |
| On-time completion | Eligible due tests completed by due timestamp / eligible completed-with-due tests in selected cohort; decide whether overdue open belongs in a separate SLA metric | Due-completion cohorts |
| Turnaround time | Completion timestamp minus defined start event; show median, P90 and N; working-time vs elapsed clearly labeled | Distribution and delayed records |
| Retest/re-sample rate | Distinct eligible original tests/samples with documented repeat reason / eligible original cohort, defined per domain | Repeat/retest evidence |
| Outside-spec rate | Eligible evaluated observations/results outside effective spec / eligible evaluated observations/results, explicit grain | QC detail and method/spec |
| First-pass approval | Eligible initial submissions approved without return / eligible initial submission cohort; settle cohort maturity | Returned records |
| Instrument utilization | Actual eligible occupied time / configured available time, with maintenance treatment | Instrument timeline |
| Data completeness | Required measurement fields validly recorded / required applicable fields for eligible records | Missing fields |
| Active experiments | Distinct studies meeting approved active-state definition at as-of time | Experiment list |

MTD/YTD and FYTD: use organization-defined fiscal start (if configured, e.g. April 1) and timezone. Distinguish stock/as-of metrics from flow/during-period; avoid adding them together. A count of observations is not the count of samples. Percentages show denominator; zero denominator is N/A, not 0%. “Last updated” means data-as-of where provided, separate from render time.

### 13.4 Dashboard customization

If supported, allow add/remove/filter panels from catalog, drag/reorder plus keyboard controls, reset layout, saved view. Do not let a user change enterprise KPI definitions through personal layout. Loading isolated by panel; retain previous dataset labeled stale if failed, not silent. Export uses same scope and definitions, not screenshot assembled from unrelated refresh timestamps; report partial unavailable panels.

---

## 14. Reporting, exports and scientific presentation

Reports page uses list/grid with name, type, creator, modified/run time, period, status; filter by authorized scope. Report builder (if supported): choose approved template → data source and filters → content sections → preview → generate/export. Report title, scope and data cutoff prominent. Show actual generation job and errors. Favorites and scheduled generation only if underlying feature exists.

### 14.1 Report types

- Sample/test result worksheet and authorized certificate/report of results (if domain supports; no fabricated accreditation/signature).
- Experiment summary with protocol/method version, conditions, raw/derived result tables, plots, exclusions and conclusions.
- Batch comparison with cohort details, units, distributions, selected tests, assumptions and significance vs engineering interpretation.
- Quality/SPC summary with baseline, rule definitions, spec version, events, status and applicable capability.
- Management briefing with approved KPI definitions, comparison periods, trends, exceptions and as-of time.

### 14.2 Export requirements

| Format | Contents / behavior |
|---|---|
| CSV | Permitted rows as typed values, units, qualifiers, keys/versions and relevant timestamps; safe quoting and spreadsheet-injection safeguards for untrusted text; no hidden UI data |
| XLSX | If supported: structured tables with numeric cells when appropriate, unit/metadata sheet, filters/scope, exact value strings where required for precision; no surprise macros |
| PDF | Paginated, print-ready light style, repeated table headers, readable chart legends, scope, generation time, page numbers, method/spec versions; do not cut off columns |
| PNG/SVG | Clear resolution or vector, chart title, axis/legend/units, relevant reference lines; accessibility equivalent remains separate |
| Saved analysis | Configuration and snapshot/run references plus methods; permissioned shareable link if supported |

Export dialog shows exact scope (Selected rows / Current filtered results / Current report), row count if known, format, included evidence and sensitivity warnings if required. Follow backend-authorized limits; generate asynchronously for large results with progress/failure and expiring links if policy. Exported data is never based only on visible page unless “current page” explicitly selected. Do not include unauthorized columns, private attachment URLs or hidden internal fields.

---

## 15. Wiki and technical documentation

These are two related experiences sharing one design system, but different publication semantics.

### 15.1 Wiki — team knowledge

Use left topic tree or category list within Knowledge route, content reading pane and optional small “On this page” right index (collapse on narrow viewport). Global search plus section search by title/body/tags; results show context and updated date. Article header: meaningful title, author/owner where allowed, last reviewed/updated, version or revision if actual, status (Draft/Published/Archived), edit action conditional on permission. Body readable max ~72ch, H2/H3 hierarchy, anchored headings, tables, lists, code, figures, accessible alt text, related docs. No hero art or huge cover images.

Authoring: accessible rich text or Markdown editor with preview, toolbar for common formatting, internal record/document links, validation of attachments and external links, saved draft and unsaved changes state. Show diff/history and restore/version action only if backend provides it. Sanitize untrusted content and links; don't render arbitrary HTML/JS in articles. Print/export accessible readable layout.

### 15.2 Controlled documentation

Technical product documentation organizes product/version → topic → article, with explicit product version selector, doc status (current, superseded, deprecated), effective date and owner/approval metadata from backend. If viewing historical version, banner and link to current release; retain old links for reproducibility and historical records. Controlled SOP/method content uses separate approved workflow and never editable as ordinary wiki by default.

Template:
- Task/reference title, brief scope, prerequisites/permissions where useful.
- Steps with actual UI terminology, parameter table, example, expected result and troubleshooting.
- Related topics, method/SOP links, change history.
- Code/API docs only if applicable: syntax highlighted sections, code copy action with accessible confirmation, request/response types, version and error examples. Use actual doc contracts, no invented endpoints.

```text
Knowledge / Product documentation / Laboratory / Test methods       [Version]
┌────────────────────┬────────────────────────────────────┬──────────────────┐
│ Topics             │ Record a tensile test              │ On this page     │
│   Getting started │ Applies to ... · Version ...       │ Prerequisites    │
│   Sample lifecycle │ Prerequisites                      │ Steps             │
│   Test methods ●   │ 1. ...                             │ Troubleshooting  │
│   Analysis         │ ...                                │                  │
│   Reporting        │ Related: Result entry / Review     │                  │
└────────────────────┴────────────────────────────────────┴──────────────────┘
```

Wiki and docs links may appear contextually in entry/review/statistics screens (e.g. “View method”, “How this statistic is calculated”). Open a separate panel/tab only if it preserves the user's draft and clearly indicates navigation.

---

## 16. Universal states, transactions and interaction feedback

Design these states for every page and component, not as an afterthought.

| State | UI requirement |
|---|---|
| Initial load | Stable layout/skeleton with accessible busy state; no fake number |
| Background refresh | Existing content remains if still valid; subtle refreshing label; updated as-of if successful |
| No records | Clear absent-record message and allowed next action |
| Filter no matches | Explain current filters and Clear / Edit filters |
| Partial result | Explicitly identify unavailable or failed portions; show actual completed result separately |
| API/network error | Explain failed operation in task language; retry; preserve context/data entry |
| Stale data | Timestamp, stale indicator, retry/refresh; prevent consequential actions on invalid data according to policy |
| Unknown or absent value | Label Not recorded/Unknown/N/A according to meaning; never silently zero |
| Access denied | Explain access limitation without exposing restricted record existence or details; contact approved support/channel |
| Offline | Network indicator; no “Saved” unless acknowledged; local draft only if approved security policy permits, clearly marked unsynced |
| Unsaved edits | Visible indicator; safe retry or discard confirmation for loss; preserve on recoverable errors |
| Version conflict | Show that record changed; refresh latest / review differences / keep local unsaved values per policy; never blind overwrite |
| Job running | Actual stage/time and cancellation where supported; no fake determinate progress |
| Destructive or irreversible action | Explicit outcome, object and count, permission, review/confirmation; server confirmed outcome |
| Session expiration | Reauthenticate with safe handling of unsaved work; no data leakage |
| Not implemented / unsupported | Hide truly unavailable actions or show truthful unavailable reason if expected; never inert controls |

Use clear status microcopy:
- “Draft saved at 10:21” only after server acknowledgment.
- “Could not save 2 measurements. Your changes are still here. Retry.”
- “3 of 5 required measurements recorded.”
- “This result was updated by another user. Review the latest version before submitting.”
- “Analysis not run: 2 selected groups have incompatible units.”
- “No results match the selected lab and date range.”
- “Report generation failed. Retry or contact laboratory support with reference ID ...” (reference from actual service).

Do not use vague “Something went wrong” without more context or expose server stack traces, secrets, or irrelevant internal errors. Screen-reader announcements should be concise and not repeated continuously. Inline errors persist until resolved; toast alone insufficient. Do not auto-scroll unexpectedly; focus error summary on invalid submit and enable jump to individual field.

---

## 17. Accessibility, localization and inclusive use

### 17.1 WCAG 2.2 AA target

Implement and verify the applicable WCAG 2.2 AA success criteria. Selected operational requirements:

- Normal text contrast ≥4.5:1; large text ≥3:1 (WCAG definition of large text); essential non-text UI component/state graphics target ≥3:1 contrast against adjacent colors. Validate themes, selected states, disabled information and chart marks; visual color never sole signal.
- Keyboard complete workflows: browse, search, filter, select, edit, submit, review, compare, chart range selection, export and knowledge navigation. Tab order logical, visible focus, no traps except intentional modal with dismissal. Focus is not obscured by sticky content; aim for fully visible focus.
- Minimum target size 24×24 CSS px unless applicable documented WCAG exception; LIMS defaults exceed that for ordinary controls (32–40 px desktop, 44+ touch). Provide keyboard/simple click alternatives to dragging.
- Text zoom/resizing up to 200%; layout reflow at 320 CSS px equivalent (e.g. browser zoom), except essential two-dimensional grid/chart content with localized scroll. No loss of controls or unintended horizontal body scroll.
- Semantic landmarks (header/nav/main/complementary), skip-to-main link, headings in logical order, labels for inputs, correct native controls, appropriate ARIA only where needed, logical live regions. Accessible name includes visible text.
- Data tables have meaningful headers, captions/context and associations. Any complex interactive grid supports appropriate roles, indices, selection states and keyboard pattern. Avoid relying on a canvas-only chart for information.
- Every chart offers equivalent accessible data/summary, not only visual details on hover. Focus/dialog/tooltip patterns tested in screen readers.
- Support prefers-reduced-motion, forced-colors where feasible, readable system settings, browser font settings, no autoplay, flashing or unnecessary animation. Do not override native high-contrast affordances.
- Authentication and forms use accessible labels, allow pasted credentials where appropriate and don't create unnecessary cognitive barriers.

Test with keyboard, NVDA + Edge on Windows, and VoiceOver + Safari on macOS and iOS/iPadOS; automated axe checks supplement but do not replace manual evaluation. Validate alert announcements and reflow with actual workflow data and long labels.

### 17.2 Locale, numeric and units

Use `Intl.NumberFormat` and `Intl.DateTimeFormat` or approved equivalents for display while preserving canonical transport/storage. Keep selected facility timezone visible for schedules, date windows and critical timestamps; show timezone/offset in detail when ambiguity matters. Proposed date format for lab records: 22 Dec 2026, 14:35 IST or configured facility zone; ISO 8601 for machine-readable exports where agreed. Avoid ambiguous 12/11/26 without locale context.

India locale may use grouping like 1,23,456 for counts if organizational preference, but scientific tables follow approved precision/format, with consistent decimal separators and parsers. Unit symbols follow scientific conventions (MPa, mm, °C, mass %, strain %, actual hardness scale); preserve casing and unit basis. Use proper minus, superscripts/subscripts where supported, and accessible text equivalents. Never convert without known compatible units and explicit display rules; mixed-unit columns label each.

---

## 18. React architecture and implementation contract

### 18.1 Technology choices

Prefer existing maintained stack. If greenfield, React + TypeScript + Vite, React Router, TanStack Query (server state), TanStack Table with virtualization when needed or an existing suitable licensed enterprise grid, Radix UI or React Aria primitives, React Hook Form plus Zod (validation schemas aligned with APIs), Lucide icons, Apache ECharts (or existing appropriate chart library) with accessible summary/table; Storybook or equivalent catalog; Playwright and axe for acceptance. These are proposed implementations, not version mandates. Verify current package compatibility/licensing before installing. Do not introduce overlapping component libraries, multiple CSS frameworks or multiple chart engines without reason. No runtime remote font/CDN dependency.

### 18.2 Suggested structure

```text
src/
  app/                    # router, providers, error boundaries, auth, shell
  design/
    tokens.css            # single semantic token source, light/dark, density
    typography.css
    base.css              # focus, reset, layout and accessibility
    charts.ts             # theme, series palette, unified formatters
  components/
    primitives/           # Button, Input, Select, Dialog, Popover, Tabs...
    feedback/             # StatusBadge, Alert, Loading, Empty, Error, JobProgress
    layout/               # AppShell, SideNav, PageHeader, Inspector, Toolbar
    data/                 # DataGrid, ColumnChooser, FilterBar, ValueCell
    scientific/           # MeasurementInput, UnitValue, SpecIndicator,
                          # ReplicateMatrix, MethodContext, LimitLegend
    visualization/        # ChartPanel, ChartToolbar, ChartDataTable, KpiCard
    knowledge/            # ArticleLayout, DocTree, VersionBanner, Editor
  features/
    auth/
    overview/
    work/
    samples/
    experiments/
    results/
    review/
    instruments/
    analysis/
    spc/
    dashboards/
    reports/
    wiki/
    docs/
    administration/
  domain/                 # domain types, validation/adapters (no visualization)
  lib/
    api/                  # existing clients, request/errors, auth
    format/               # date, decimal display, unit, qualifier formats
    permissions/
  stories/
  tests/
```

### 18.3 CSS token baseline (implement complete §5 table)

```css
:root {
  color-scheme: light;
  --canvas: #F5F6F8;
  --surface: #FFFFFF;
  --surface-subtle: #F7F8FA;
  --surface-raised: #FFFFFF;
  --text-primary: #1A1D23;
  --text-secondary: #4E5968;
  --text-muted: #626D7C;
  --border: #D8DEE6;
  --control-border: #838D9B;
  --hover: #EDF1F5;
  --accent: #145BC2;
  --accent-solid: #145BC2;
  --on-accent: #FFFFFF;
  --accent-hover: #104B9F;
  --accent-soft: #E9F1FF;
  --focus: #145BC2;
  --success: #146B43;
  --success-soft: #EAF6EE;
  --warning: #855100;
  --warning-soft: #FFF3D9;
  --danger: #B12632;
  --danger-soft: #FCEBEC;
  --info: #185BA6;
  --info-soft: #EDF4FC;
  --overlay: rgba(15,23,42,.38);
  --space-1: .25rem;
  --space-2: .5rem;
  --space-3: .75rem;
  --space-4: 1rem;
  --space-5: 1.25rem;
  --space-6: 1.5rem;
  --space-8: 2rem;
  --space-10: 2.5rem;
  --space-12: 3rem;
  --space-16: 4rem;
  --radius-xs: 4px;
  --radius-sm: 6px;
  --radius-md: 8px;
  --radius-lg: 12px;
  --radius-xl: 16px;
  --radius-full: 999px;
  --shadow-low: 0 1px 2px rgba(16,24,40,.05);
  --shadow-medium: 0 4px 12px rgba(16,24,40,.08);
  --shadow-high: 0 12px 36px rgba(16,24,40,.13);
  --control-min: 2.5rem;
  --row-min: 2.5rem;
  --page-padding: 1.5rem;
  --sidebar-width: 14.5rem;
  --inspector-width: 21rem;
}
[data-theme="dark"] {
  color-scheme: dark;
  --canvas: #101216;
  --surface: #181B20;
  --surface-subtle: #20242A;
  --surface-raised: #252A31;
  --text-primary: #F1F3F5;
  --text-secondary: #B2BAC6;
  --text-muted: #9CA6B4;
  --border: #39414D;
  --control-border: #778391;
  --hover: #2B313A;
  --accent: #79B1FF;
  --accent-solid: #286BCA;
  --on-accent: #FFFFFF;
  --accent-hover: #2059B1;
  --accent-soft: #172F4D;
  --focus: #9CC5FF;
  --success: #71D5A0;
  --success-soft: #173527;
  --warning: #FFC66D;
  --warning-soft: #3E2C13;
  --danger: #FF9BA3;
  --danger-soft: #442327;
  --info: #8CBFFF;
  --info-soft: #18314B;
  --overlay: rgba(0,0,0,.60);
  --shadow-low: 0 1px 2px rgba(0,0,0,.18);
  --shadow-medium: 0 4px 12px rgba(0,0,0,.28);
  --shadow-high: 0 12px 36px rgba(0,0,0,.36);
}
[data-density="compact"] {
  --control-min: 2rem;
  --row-min: 2rem;
  --page-padding: 1rem;
}
@media (pointer: coarse) {
  :root, [data-density="compact"] {
    --control-min: 2.75rem;
    --row-min: 2.75rem;
  }
}
*, *::before, *::after { box-sizing: border-box; }
body { margin: 0; background: var(--canvas); color: var(--text-primary); }
:focus-visible { outline: 2px solid var(--focus); outline-offset: 2px; }
@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after {
    animation-duration: .01ms !important;
    transition-duration: .01ms !important;
    scroll-behavior: auto !important;
  }
}
```

Resolve browser system preference in ThemeProvider to explicit effective light/dark attribute while respecting user override and changes in OS preference. Ensure chart options respond to theme token changes; synchronize axis font family. Portaled components inherit theme/density from root. CSS custom properties are the source of truth, with typed token adapters for charts only when library requires values. Do not replace focus indicators globally. Use logical CSS properties and flexible widths.

### 18.4 Component interfaces (illustrative, adapt to API)

```ts
type AsyncStatus = "idle" | "loading" | "ready" | "stale" | "error" | "empty";
type MeasurementQualifier =
  | "exact" | "below_detection" | "above_quantitation"
  | "not_detected" | "not_tested" | "missing" | "not_applicable";

type MeasurementValue = {
  value: string | null; // exact decimal representation when contract supports it
  unit: string;
  qualifier: MeasurementQualifier;
  qualifiedLimit?: string;
  displayPrecision?: number;
};

type MeasurementContext = {
  sampleId: string;
  testRunId: string;
  replicateId?: string;
  propertyId: string;
  methodVersionId: string;
  specVersionId?: string;
  instrumentId?: string;
  revision?: string;
};

type ChartPanelProps = {
  title: string;
  context?: string;
  status: AsyncStatus;
  accessibleSummary: string;
  dataTableAction?: () => void;
  annotations?: readonly unknown[]; // type by chosen chart engine
  onRetry?: () => void;
  onExport?: () => void;
  children: React.ReactNode;
};

type FilterSummary = {
  label: string;
  removable: boolean;
  onRemove?: () => void;
};

type ResultGridProps<Row> = {
  rows: readonly Row[];
  getRowId: (row: Row) => string;
  columns: readonly unknown[]; // library-specific typed definition
  status: AsyncStatus;
  rowCount?: number;
  density: "comfortable" | "compact";
  canEdit: (row: Row, columnId: string) => boolean;
  onOpenRecord: (row: Row) => void;
  onRetry?: () => void;
};
```

Each entry component exposes dedicated display, edit, validation and save states. Separate workflow and QC types. Backend payloads map through typed adapters rather than components directly inventing field names. Chart library's default palette/font/tooltip should never override this spec.

### 18.5 Data fetching, state and architecture

- React Query or existing equivalent for server state, query keys include authorized scope and filters. Local component state for transient toolbar/UI; URL or saved view for persistent navigation where safe. Isolate drafts; don't store sensitive scientific content in localStorage by default.
- Cancel/ignore outdated requests; prevent races between filter changes; keep previous data with stale label when appropriate. Invalidate relevant queries only after actual mutation success. Use error boundaries for rendering failures and recoverable per-panel states.
- Do not optimistically mark reviewed/approved/submitted records, or update scientific results, before acknowledgment. Prevent duplicate mutation submissions, including double clicks. Use supported idempotency/revision semantics, not frontend guesses. Detect unauthorized, conflicts and expired session distinctly.
- Debounce search approximately 200–350ms, configure based on actual performance. Avoid making requests per keystroke in result-entry unless validated autosave. Preserve typed value and user focus on refresh.
- Typed formatters centralize units, qualifiers, dates, labels, decimal display, percentages, missing states, status mappings. No ad-hoc per-screen abbreviations or rounding.

---

## 19. Performance and UI reliability targets

These are proposed engineering objectives, not measured capabilities. Measure on representative internal Windows/Edge and macOS/Safari workstations, plus tablet/mobile and additional browser/device targets in §20.4, using normal enterprise networks and realistic record counts. Record dataset, hardware, API timing, browser and chart sizes.

- Local interaction feedback within ~100ms; typing, focus and grid navigation remain responsive without waiting for network. Skeleton/pending indicators promptly for asynchronous operations.
- Target route initial usable render within 2.5 seconds on agreed test conditions; separately measure API and UI. No false success/fake data to meet performance goal.
- Table sorting/filtering/pagination performed server-side for large datasets. Avoid fetching all results for page displaying 50 rows. Bounded caches and virtualization with accessibility fallback.
- Lazy-load route-specific scientific/chart/editor features; code-split heavy libraries and optimize assets/fonts. Use stable row IDs, memoize expensive transforms, avoid whole-grid re-render on each cell keystroke.
- Large statistical runs and export jobs handled asynchronously via actual services, progress/cancel when supported. No long computation on main UI thread; if client-only computation approved, use worker for heavy work with reproducible inputs.
- Charts use appropriate aggregation/downsampling or server aggregation for large series; annotate exact and displayed counts, preserve scientific extrema and selected points when required. Never decimate silently for interpretation or recompute stats from rendered subset.
- Ensure consistent UX if API slow, server restart, refresh, validation errors, interrupted upload or partial result. Never drop unsaved input on avoidable transitions.
- Test multiple windows/sessions editing same record, permission change during action, and concurrent job refresh. Log useful frontend errors without leaking laboratory data, credentials, private identifiers or unredacted payloads.

---

## 20. Verification matrix and release acceptance criteria

Run tests with representative synthetic fixtures: long sample/experiment names, large counts, missing data, true zero, negatives where valid, very small/large scientific values, decimal precision, mixed units, censored measurements, repeated replicates, multiple method/spec versions, large data tables, partial responses, slow API, denied permission and concurrent edits.

### 20.1 Visual and responsive tests

- [ ] All routes use same approved font family, sizes, weights and token system; computed styles verified on login, nav, heading, KPI, grid, chart ticks, tooltip, dialog, article and report preview.
- [ ] Every screen respects reading order, aligned columns, consistent padding, restrained color and contrast; no decorative whitespace or excessive panel chrome.
- [ ] Screenshots at 1920×1080, 1440×900, 1280×720, 1024×768, 768×1024 and 390×844; verify actual UI on every release-supported browser/device, chart rendering and scrolling; see §20.4.
- [ ] At 200% text zoom and equivalent 320 CSS px reflow, no content/control loss or clipped labels. Only essential two-dimensional component scroll.
- [ ] Light, dark, system, compact, comfortable and touch states verified with long labels, max value and errors. Color contrast checked, not inferred from screenshots.
- [ ] Reduced-motion and forced-colors/high contrast checked; focus visible and unobscured.
- [ ] No CSS overrides that inadvertently alter existing business logic, form behavior or navigation.

### 20.2 Functional scenarios

| Scenario | Expected |
|---|---|
| Scan sample, manual fallback, wrong/ambiguous ID | Exact match context or clear choice/error; no unintended record creation |
| Record replicate values, decimal and qualifier | Correct values preserved, labels and unit clear, no incorrect zero/rounding |
| Enter actual outside-spec observation | Value preserved, true QC state shown, review requirements correctly applied |
| Save, fail, retry, change during save | No lost edits, truthful status and latest revision |
| Submit invalid/incomplete result | Error summary and inline correction; no backend or UI false success |
| Reviewer returns or approves record | Explicit scope/reason, server-confirmed status, audit/revision visible |
| Two users edit same record | Conflict indicated, no silent overwrite |
| Large grid; filter/search/sort/select/export | Underlying values correct, stable focus, authorized scope, correct export row count |
| Compare batches with unequal group sizes, mixed specs | N and eligibility visible; limits and conditions not silently conflated |
| Continuous analysis with unpaired values | Explicit alignment rule; unmatched count; no accidental row-wise pairing |
| Missing statistics/insufficient N | Unavailable reason; no invented numbers or significance |
| SPC baseline/spec version change | Distinct lines, recorded version and reason, historical interpretation retained |
| Dashboard missing numerator/denominator, stale or baseline zero | N/A/no baseline/stale visible; no infinite delta or fake trend |
| Chart keyboard selection and export | Accessible summary/data table, clear units and provenance |
| Wiki and doc historical links | Correct version/state, accessible search and heading anchors |
| Unauthorized access/deep link/export | Permission respected at server; no restricted data returned |
| PDF/XLSX/CSV output | Correct scope, units, records, title, readable table/chart, meaningful metadata |
| Screen-reader operation | Announced labels, status, validation and focus; no trap/hidden required controls |

### 20.3 Design-system delivery gate

Require a fixture/story for each primitive state and each key composite; screenshot test key role landing pages and entry/analysis states. Use automated accessibility checks plus manual keyboard/screen-reader runs; report unresolved findings and test conditions honestly. No claim of WCAG conformance until appropriate audit of actual implementation. Document exceptions to this specification and owner approval required before release.

### 20.4 Mandatory cross-platform design parity — release gate

**Product requirement:** The LIMS MUST look and behave like the same product on Apple and non-Apple hardware. Apple HIG informs the original design language; the browser implementation is independent of the host platform's native aesthetic. The user should recognize the application instantly on a MacBook, Windows laptop, Linux workstation, iPad, iPhone, Android tablet or phone. An Edge user on Windows must not see a derivative, stripped-down or visually different version of the design. At an equal CSS viewport, zoom, density, theme, locale and dataset, layout, typography, color, data representation and component hierarchy MUST remain equivalent.

Pixel-identical physical output across different displays, operating-system text rasterizers, GPU/image pipelines, color profiles and accessibility preferences is not guaranteed. Preserve deliberate responsive differences, platform-standard input affordances, user accessibility settings and actual scientific content; do not enforce parity by degrading accessibility or disabling native behavior.

#### 20.4.1 Single shared rendering system

- All app routes (login, dashboards, entry worksheets, results, analysis, review, wiki, docs, reporting, admin) MUST import the same root design tokens, typography and primitives. No operating-system-specific theme, font-family, spacing, border radius, shadows, chart palette or component substitution. No user-agent sniffing to select a visual design. Use media/container queries and feature detection only for meaningful capability or viewport adaptation.
- Self-host one pinned Inter Variable WOFF2 release and its properly licensed italic companion when used. Declare exact font-face weights/styles; preload the principal font if beneficial, and wait for the font to load before visual snapshots. Define font fallback metrics to limit layout shift where supported. Verify actual font loaded (network/asset plus computed font and document font checks); declaring a font-family alone is not proof. Do not import an OS-native font first, mix chart-specific fonts, or use unlicensed Apple fonts. If the asset fails, use resilient accessible fallback temporarily, expose this in QA, and treat missing font assets on a supported browser as release-blocking.
- Use one centralized CSS reset/base stylesheet and shared primitives. Establish consistent box sizing, input/button typography, line heights, focus-visible treatment, field borders, row-height minima, icon viewboxes, radii, shadows, and sizing. Browser default appearances (e.g. select, search cancel, number spinner, date input) may differ; use consistent accessible primitives where visual parity is important, while preserving correct semantics, keyboard, zoom, autofill and mobile input behavior. Do not globally remove focus styles or native control accessibility. Keep scrollbar behavior accessible; account for reserved scrollbar width where supported without forcing identical OS scrollbars.
- All interactive components use the same icon set and stroke widths. Icons anchored to their CSS dimensions; no OS-dependent emoji as primary status/action glyphs. Use SVG or standard CSS chrome consistently for application icons, with accessible labels. For data graphics, select one chart rendering engine and consistent configuration/renderer across supported browsers.
- Use a fixed semantic color palette with identical sRGB token values for each theme. Dark/light mode are explicit user or system-derived choices; compare the same theme across platforms. Respect forced-colors/high contrast and other user preferences; do not suppress them for screenshot parity. If a browser lacks a modern visual feature, the fallback should match the established solid surface and preserve layout and contrast. Avoid relying on backdrop-filter, vendor-specific blur or shadows for structural separation.
- Use rem-based text/spacing and CSS logical sizing; viewport/container width drives composition, never device brand. Account for dynamic browser viewport bars and safe-area insets on small/touch screens with progressive enhancement and tested fallback. Test portrait/landscape. No device-specific fixed canvas scaling or forced zoom.
- Charts and exports must share fonts, tick formats, units, legends, series identity, axis bounds, aggregation, selected values, limit semantics and accessible data alternatives. Preserve precise underlying values independent of locale formatting. Use explicit dimensions, device-pixel-ratio-aware rendering and responsive resize handling; never silently switch chart type or data density by OS/browser. Chart/report screenshot testing is not a substitute for checking exact numbers and records.
- Support mouse/trackpad, keyboard and touch as appropriate; interactive targets adapt to input size, not manufacturer. Cross-platform shortcuts use Ctrl/Cmd equivalents and visible alternatives; never trap or override browser/system shortcuts. Do not change business logic, API behavior, approval, statistics, result rounding, export content or auth based on operating system/browser.

#### 20.4.2 Release-supported browser/device test matrix

Maintain an explicit browser-support policy agreed with IT. Baseline: current and previous supported major releases of desktop Chrome, Edge, Safari and Firefox, including the actual enterprise-managed Windows Edge version where different. Test current supported mobile targets, plus relevant previous mobile versions where in the approved device fleet. Record exact OS, browser version, hardware/emulation, viewport, zoom, locale, DPR, theme and result in the release checklist. Do not equate an automated WebKit run with verification on actual Safari.

| OS / device | Required browsers | Reference viewport(s), CSS px | Verification |
|---|---|---|---|
| Windows 11 desktop / laptop (non-Apple) | Edge, Chrome, Firefox | 1920×1080, 1440×900, 1280×720 | Full-page, grids/charts, entry/review, reports, keyboard, high contrast, NVDA/Edge |
| macOS / MacBook (Apple) | Safari, Chrome, Edge, Firefox | 1920×1080 or available equivalent, 1440×900, 1280×720 | Same fixture/viewport as Windows, real Safari, VoiceOver, trackpad and keyboard |
| Linux workstation (non-Apple), if in deployment fleet | Chrome/Chromium, Firefox, Edge where deployed | 1440×900, 1280×720 | Full-page parity, font, scrolling, grid/chart, exports |
| iPadOS / iPad (Apple) | Safari; Chrome/Edge if deployed | 768×1024, 1024×768, plus actual device viewport | Portrait/landscape, tablet entry, touch, dialogs/keyboard, scroll/focus |
| Android tablet (non-Apple) | Chrome, Edge/Firefox if deployed | 768×1024, 1024×768, plus actual device viewport | Same responsive design; touch and virtual keyboard |
| iOS / iPhone (Apple) | Safari; Chrome/Edge if deployed | 390×844 plus actual device viewport | Mobile layouts, responsive table, touch, zoom, VoiceOver |
| Android phone (non-Apple) | Chrome; Edge/Firefox if deployed | 390×844 and actual device viewport | Mobile layout, scrolling, touch, keyboard and form validation |
| All supported platforms | Applicable browsers above | 320px reflow equivalent, 200% text zoom; comfortable/compact and both themes | Essential functionality retained, no lost labels or controls |

Screenshots must be captured on actual Apple and non-Apple browser/OS combinations for the full primary route set. In CI use Playwright Chromium, Firefox and WebKit projects and Edge browser channels when available. Supplement browser-engine emulation with actual Windows/Edge and macOS/Safari checks, and real iPad/iPhone/Android smoke testing when those devices are release targets. If a required environment is not available, mark **Not tested — release blocker or explicit owner-approved exception**; never claim parity from emulation alone. Use representative real lab device/scanner setup as appropriate.

#### 20.4.3 Visual regression and explicit comparison procedure

1. Create deterministic, synthetic fixture datasets shared across all test platforms. Capture same role, route, data, filter/date scope, chart series, width/height, theme, density, locale, and 100% zoom; allow only explicit user-selected/accessibility differences. Freeze volatile timestamps and animations in tests, wait for data, fonts, chart rendering, and layout to settle.
2. Capture standard desktop view(s) for all primary routes in Windows/Edge as an enterprise reference and compare against macOS/Safari, Windows/Chrome/Firefox and macOS Chrome/Edge/Firefox at the same CSS dimensions. Repeat at matching tablet/mobile viewport for Apple vs non-Apple devices. Store engine- and OS-specific approved baselines for unavoidable rasterization differences; retain a side-by-side product-parity comparison to prevent baselines drifting independently.
3. Verify computed font-family and successful font asset load, type size/weight, row/control dimensions, color values, icon dimensions, panel alignment, chart axis and data/table contents. At matching viewport conditions, target equal declared token values and matching component/column geometry (allow small rounding differences of ~1–2 CSS px where inherent; substantive row wrapping/layout divergence is not acceptable). Compare screenshots with documented tolerance for font rasterization and anti-aliasing, not broad masking. Different text wraps, truncation, misaligned headers, oversized controls, unwanted page scroll or omitted data MUST be fixed regardless of automated pixel-diff score.
4. Cross-browser functional checks MUST include keyboard navigation and entry, clipboard paste, exact ID lookup, save/load error states, date/time inputs, chart hover/focus/selection/reset, tooltip/overlay placement, sticky table headers, virtualized rows, search/select, file upload/download, PDF/CSV export, and zoom/responsive layout. Confirm equivalent data and authorized actions.
5. Run visual checks for light/dark, comfortable/compact, populated/loading/empty/error, long labels/values and typical scientific chart fixtures. Approve baselines deliberately; changes to tokens/components require rerunning affected routes on all supported engines.
6. Generate an internal review artifact: screenshots paired by platform/browser at matching CSS viewport, comparison notes, any visual differences and their reason, test execution results, known limitations and remediations. Include actual browser/OS labels; never present emulated screenshots as real-device captures.

#### 20.4.4 Non-negotiable acceptance criteria

- [ ] Same successfully loaded font and type scale across browser/OS, including chart axes and legends, numeric grids, KPI metrics, docs and dialogs.
- [ ] Same visual identity (colors, neutral surfaces, subtle shadows, meaningful hierarchy, icon sizing, borders, alignment and spacing) across matching viewport, theme and density settings.
- [ ] Same content, accessible interactions and scientific accuracy; no OS/browser-specific loss of features or data.
- [ ] No unexpected overflow, clipping, layout shifts, unreadable labels, mismatched component dimensions or inaccessible substitutions.
- [ ] Every supported browser/device tested, actual Safari/Windows Edge validated, and screen-level visual regression and a11y results recorded. Unsupported/untested scope explicitly disclosed before release.

---

## 21. Implementation plan for Codex

Implement incrementally; preserve functionality and run tests after each stage.

| Phase | Scope | Exit criteria |
|---|---|---|
| 0 — Inventory | Route/component/API/permission and business rule audit; identify actual screen coverage and gaps | Mapping and assumptions recorded; no existing feature removed |
| 1 — Foundation | Fonts, tokens, themes, density, reset, shell, navigation, layout, focus, errors | Consistent styles across existing simple pages; component stories |
| 2 — Lab core | DataGrid, filters, sample/detail, task queue, result entry, review states, evidence | Technician and reviewer complete real workflow with permission checks; precision intact |
| 3 — Scientific workbench | Dataset selector, method input, chart frame, batch/continuous analysis, SPC | Real supported calculations and chart/data crosslinks; methods/provenance and warnings exposed |
| 4 — Dashboard/reporting | KPI, trends, exceptions, report list/preview/export | Definitions and scope explicit, drilldowns and exports verified |
| 5 — Knowledge/config | Wiki/docs, article layout/editor/versions, admin masters | Linked methods/docs, authorized edits and accessible search |
| 6 — Hardening | Integration, errors/concurrency, performance, a11y, responsive tests, cross-browser/OS visual regression | Acceptance matrix including §20.4 passed or explicit release blockers documented; no mock production data |

Suggested Codex instruction:

> Read this specification in full and inspect the existing repository. First produce a route/component/API inventory and map every existing feature to these patterns. Implement the shared design foundations and reusable app shell across all pages, selecting Inter as the consistent self-hosted web typeface unless the organization approves another. Then refactor pages incrementally in the specified priority order without altering functional logic, persistence, authentication, permissions, statistical calculations, data precision or APIs unless explicitly authorized. Implement scientific UI contracts only for supported computations and preserve raw data, validation and audit. Show genuine loading, empty, error, stale and permission states. Write component stories and Playwright/axe tests; test Apple and non-Apple operating systems across Edge, Chrome, Firefox and Safari, light/dark, zoom, keyboard and representative scientific datasets, following the mandatory §20.4 matrix. Flag every unsupported feature or design deviation, rather than inventing data or adding inert controls.

---

## 22. Design decisions needing product-owner confirmation

The UI can be built against this baseline while these are explicitly resolved. Do not infer policy from the visual spec.

1. Laboratory entity model (sample/test/run/result relationships), identity and accession/label scanning.
2. Exact roles/permissions, review routing, segregation of duties, approval amendments and any regulated signature/audit requirements.
3. Measurement precision, canonical units, conversion, signed/qualified values, LOD/LOQ, allowed method metadata and specification effective-date policy.
4. Supported statistical engines and validated methods, SPC subgrouping/baseline rules, engineering limits, capability criteria and approved interpretation guidance.
5. Default dashboard scope, real KPI definitions including date fields, numerator/denominator and fiscal-year calendar.
6. Actual report/export authorization, formats, metadata, retention, sensitive attachments, performance and offline/draft policy.
7. Integration availability (instruments, imports, identity, document storage, analysis jobs).
8. Corporate brand name, approved fonts/icon licenses, device fleet and accessibility test requirements; tablet/glove/scanner ergonomics validated with technicians.
9. Wiki vs controlled SOP/product documentation publishing and revision policies, links to authoritative document repository.
10. Browser versions, expected dataset sizes and measurable performance criteria.

The proposed palette, typography, dimensions, routes, component libraries, workflow names and KPI examples are defaults chosen for an original cross-platform LIMS. They are not Apple proprietary assets or mandatory HIG literal values. Regulatory compliance, statistical validity, workflow semantics and system security depend on the actual domain implementation, not UI style alone.

---

## 23. References and rationale

Consulted primary design guidance (22 December 2026); use as principles for this web app, not native SwiftUI API requirements. Design decisions in this document are original adaptations.

- Apple Human Interface Guidelines — [Design principles](https://developer.apple.com/design/human-interface-guidelines/design-principles): familiarity, consistent feedback and adaptability.
- Apple HIG — [Layout](https://developer.apple.com/design/human-interface-guidelines/layout): hierarchy and adaptable composition.
- Apple HIG — [Typography](https://developer.apple.com/design/human-interface-guidelines/typography): legible scaling, consistency, appropriate type choices.
- Apple HIG — [Color](https://developer.apple.com/design/human-interface-guidelines/color): semantic colors, accessibility and restrained emphasis.
- Apple HIG — [Buttons](https://developer.apple.com/design/human-interface-guidelines/buttons): understandable action controls.
- Apple HIG — [Accessibility](https://developer.apple.com/design/human-interface-guidelines/accessibility): perceivable, intuitive, adaptable interfaces.
- Apple HIG — [Charting data](https://developer.apple.com/design/human-interface-guidelines/charting-data) and [Charts](https://developer.apple.com/design/human-interface-guidelines/charts): clarity, purposeful charts, meaningful axes and accessible exploration.
- Apple Developer — [Fonts and licensing](https://developer.apple.com/fonts/): native font resources and distribution terms; use a properly licensed web alternative for general React deployment.
- W3C — [WCAG 2.2 Recommendation](https://www.w3.org/TR/WCAG22/): applicable web accessibility success criteria. Treat WCAG AA as a verification target, not an asserted certification.

**End of specification.**

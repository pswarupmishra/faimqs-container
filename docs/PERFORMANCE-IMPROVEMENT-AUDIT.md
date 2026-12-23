# FAiQMS performance improvement audit and approval checklist

**Audit date:** 23 December 2026  
**Repository:** `pswarupmishra/faimqs-container`  
**Baseline:** [main at 9acc778](https://github.com/pswarupmishra/faimqs-container/commit/9acc7789e1478852d5bcab2177f2398e9e2b9814)  
**Review branch:** `performance-improvement-audit`  
**Status:** Recommendations for Swarup and Niveditha to review one at a time. This branch is documentation only. Do not apply code, DDL, database tuning or deployment changes without separate approval.

## 1. Executive decision

**Objective: the normal interactive page must be usable within 4.0 seconds.** A page must display its real first screen of authorized, correctly filtered data (or a valid, informative empty state); showing a skeleton, placeholder zero, or spinner indefinitely does not count. This is a design target, not a verified production SLA.

No finite system can return an unlimited number of records or perform arbitrary exact statistical calculations in four seconds regardless of data size, concurrency and hardware. Make the work of each interactive request bounded. The total history may grow independently of first-page size. For explicitly requested full-history analyses or large exports, accept the request and display the job state within four seconds, calculate the exact result asynchronously, and provide progress, cancellation and download or drilldown when ready. The job completion time is a separate measured metric. Never silently substitute a partial result for an exact KPI or statistical test.

### Main conclusions

1. **Fix query shape and data volume first.** Home criticality loads all observations despite a finite baseline. TAT loads global child tables even for small receipt cohorts. Summary ranks global families before applying the cohort. Several reports return all MID evidence in the first response. These paths grow with database or cohort size.
2. **Index the actual access paths.** The current models and optional SQL do not establish that all useful indexes are installed. Validate existing live index metadata and actual plans on a disposable representative database; avoid duplicate indexes.
3. **Stop unnecessary browser work.** Login triggers sequential requests including up to 5,000 blocked receipts even when Home is active. Move page-specific fetches, filters and paging to their owning routes. Split large code bundles and virtualize only where pagination is insufficient.
4. **Keep statistical correctness, material identity and audit history.** Optimize selection, not business rules. Western Electric and Nelson flags, sample populations, historical specification limits, date clocks, resampling sequences, and as-of reconstruction must match baseline.
5. **Partition only where measurements justify it.** Range partitioning is not a universal fix. The current primary keys and unique MID/sequence contracts cannot simply be repartitioned by date. Prefer targeted indexes, bounded scans, incremental summaries and measured resource isolation first.
6. **Instrument before changing configuration.** The current deployment is a single Uvicorn worker with default SQLAlchemy pooling and a broad Nginx timeout. Neither more workers nor longer timeouts alone solve query complexity. Test multi-user contention and preserve authentication/session behavior.

An earlier authorized narrow Home optimization is on [i-performance-one, commit 8db5cbd](https://github.com/pswarupmishra/faimqs-container/commit/8db5cbdb5e25d89e1163312054b2fd19770906fa); **it is not included in this audit branch or main**. It reduced seven-day extracted observations 48,120 → 7,655 and direct handler time 5.034 → 0.975 s; thirty-day 48,120 → 8,950 and 4.350 → 1.373 s, identical returned results in an isolated synthetic PostgreSQL test. Those were not browser or production timings. The approach only bounds finite LAST_DAYS Home extraction and does not remove every upstream scan or optimize LAST_SAMPLES, ALL, or detailed Alerts history. See section 4 / A02.

## 2. Acceptance contract and measurement protocol

Proposed test envelope; confirm actual plant peak concurrency, retention, host resources and dataset shape before release. Record the agreed values here, not as hard-coded application limits.

| Scenario | Proposed test matrix |
|---|---|
| Data growth | 1k / 10k / 50k / 100k / 500k / 1M original MRs; realistic resample distribution, result counts, logs, suppliers and locations; record real resulting row counts |
| Date scope | 1/7/30/90/365 days; all history only as an explicit job or indexed precomputed view; MR/sample/event date clocks and late resamples |
| Users | 1, 5, 20, 50 concurrent sessions, including lab writes and report reads; confirm target later |
| Networks/browsers | Same 1366×768 and 1920×1080 desktop viewport, 100% zoom; Windows Edge/Chrome, macOS Safari and Firefox; realistic plant LAN and slower remote scenario |
| States | Cold browser + cold app cache, warm browser, warm request, navigating back, filter change, long-id search, first and deep pages |
| Workloads | Home, Summary, Overview, Receipts, New Receipt, lab workflow/detail, Analysis, SQI, Attention, Predictive Insights, every report, Configuration, Documentation, User Management, native Superset landing and representative charts |

**Measured user journey:** page navigation or filter action to fully rendered first meaningful result; include request queueing, DNS/TLS if relevant, TTFB, payload transfer, parsing, React commit, chart/table paint and required dependent calls. For login, measure authenticated navigation separately from password verification but record both. For heavy jobs, measure acceptance and completion separately. Time every API dependency rather than only the slowest endpoint.

- Aim: p95 <= 4.0 s **and no tested normal interactive action > 4.0 s** in each agreed envelope; report p50/p95/p99/max, failure/timeouts, sample count and confidence limitations. Do not describe a single warm call as a steady-state SLO. Track misses and actual production envelope; no guarantee outside it.
- Initial planning budget: 0.5 s browser/bootstrap and request overhead, 2.0 s backend/DB, 0.5 s transfer/serialization, 0.75 s browser render, 0.25 s slack. Adjust using real traces; overlapping calls are measured as critical path rather than summed mechanically.
- Proposed grid first page 50 rows (user-selectable 25/50/100/200), deterministic cursor, server-side filters and total counts or explicit count status. Charts initially at a bounded rendering resolution; retain exact source observations available by zoom/drilldown/export. Preserve minimum/maximum, limits and violations when visual downsampling.
- For pages with exact aggregates, no unverified zeros, stale figures without timestamps or silently truncated results. Show scope, freshness, last update, and reason for any queued computation.
- Performance gate: record baseline and after-change on the **same frozen disposable fixture**, same filters, versioned configuration, hardware, browser and concurrency; require existing tests, domain parity, permissions, data integrity, then page timing. No green label if CI has a failing test even if independent.

### Evidence to collect (A01)

- Browser DevTools network waterfall/HAR with auth tokens and sensitive identifiers removed; Web Vitals/LCP and performance marks for page-ready and table/chart paint; long tasks, React Profiler, bundle composition, transfer/decoded payload sizes.
- FastAPI request IDs and route duration/status, DB pool wait, auth time, SQL statement count/time, encoding time and response bytes. Structured metrics by route/status (avoid high-cardinality identities in metrics); no raw sample values or secrets in logs.
- DBA-approved read-only catalog and query statistics, e.g. `pg_stat_user_tables`, `pg_stat_user_indexes`, sizes, row estimates, connection counts and lock waits. `pg_stat_statements` if already enabled, otherwise request DBA approval for extension/setup. Capture `EXPLAIN (ANALYZE, BUFFERS)` only for representative **SELECT** on a disposable environment, not mutating or unbounded production statements. Record rows estimates/actual, loops, buffer hits/reads, temp I/O and sort spill. Capture planning vs execution.
- Use a browser load-test plus concurrent API test and actual lab submission/approval workflow to expose interference from analytics. Record CPU, RSS/heap, database I/O, locks and pool saturation. Establish target and capacity headroom before tuning.
- Define CI test fixtures and a regression benchmark harness with page names and timings; use a controlled runner for latency gates, not arbitrary shared-runner timing. Report relative regressions and absolute four-second gates in the agreed environment.

## 3. Current architecture and code-level findings

Source locations refer to the pinned parent commit above. They are static review findings unless explicitly identified as measured. Existing DB settings/indexes may differ from repository defaults. No production database access occurred.

| ID | Priority | Observed path / reason | Proposed change & acceptance test |
|---|---|---|---|
| A01 | P0 | No complete measured browser-to-DB latency budget in current code; `backend/app/database.py`, `backend/Dockerfile`, `frontend/nginx.conf`. | Implement scoped metrics and repeatable test matrix above; review results before applying more invasive changes. |
| A02 | P0 | [alerts_evaluation.py:46,105](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/alerts_evaluation.py#L46) gets every historical observation then applies saved finite days in Python; Home also reads all Receipt metadata. | Review the prior branch; where baseline is LAST_DAYS, select requisite observations with correct clock and cohort lookback; move selection of relevant families/groups into SQL without changing ranking. LAST_SAMPLES retrieves exact N predecessors per group; ALL explicitly full-history and remains exact. Historical detailed Alerts job retains full evidence. Compare all three clocks, four populations, date boundary/tie and resample cases; baseline and rule results identical. |
| A03 | P0 | [tat_report.py:105,328](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/tat_report.py#L105) date scopes receipts but pulls all samples, dispositions and workflow logs; some supplier/material/person/location filtering occurs in Python. | Scope child queries by selected complete MID member IDs in SQL, project required fields. Apply filters at correct original/family grain and preserve excluded-location logic. Historical as-of vs live status and all process durations remain unchanged. Compare narrow/large periods and all configurations. |
| A04 | P0 | [main.tsx:316](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/frontend/src/main.tsx#L316) eight global sequential requests at auth/after transactions, including blocked 5,000. Home needs separate data anyway. | Route-level lazy fetch; only pages needing block grid query it; independent required masters parallel with limits and authorization checks, use deduplication and abort stale requests. Refresh affected keys only after a mutation. Do not fetch forbidden pages or change master visibility; show real loading/error states. Compare login, Home, new receipt and post-save waterfall. |
| A05 | P0 | [main.py:693](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/main.py#L693) receipts joined-loads samples, orders then limits to 500/5000. Client local filters/sorting do not search outside cap. Overview uses seven COUNTs at line 1404. | Provide server-side paging/search/filter/sort, lightweight receipt summary projection and separate detail endpoint. Count in one conditional aggregate or maintained exact summary if necessary. Stable tie-breaker `receipt_datetime,id`; exact totals, no duplicate/missing row; avoid pagination changing meaning of blocked count. |
| A06 | P0 | [summary.py:38,58,84](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/summary.py#L38) ranks entire receipts and orders all dispositions/sample aggregates before cohort restrictions; Python rolls up supplier/material rows; drilldowns use OFFSET. | Preselect original MIDs then rank all members of those families (never rank only date-filtered members). Aggregate with SQL or incremental grain-specific summary. Cursor-based drilldowns, preserve all status/marking/reconciliation counts and supplier/material MR vs Sampling vs distinct MID. |
| A07 | P1 | [executive_resampling.py:60](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/executive_resampling.py#L60) database already scopes family members; pulls all relevant samples, dispositions and results into Python, recomputes dimensions each request. Home location selection is largely display scope. | SQL conditional aggregate/summary with filter pushdown only if location-fault semantics preserved; defer detailed material/elements evidence until drilldown. Keep Sankey, lifecycle and value-driver totals identical even across later resample. |
| A08 | P1 | Daily, Calendar, Worklist, Resampling Workload already use selected original receipt cohort; [worklist_report.py:236](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/worklist_report.py#L236) replays logs for as-of, [resampling_workload.py:237](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/resampling_workload.py#L237) pulls results/events and returns MID evidence. Daily/Worklist/Resampling build grouped payload with drilldown details. | Keep initial response aggregate only; request paginated MID evidence and first-three-row info-icon examples from same snapshot. SQL-filter by authorized cohort, date-bounded event reconstruction with checkpoint + replay only after correctness proof; historical results cannot use current status. Separate receipt-MID vs activity dates. Preserve exact exclusions for sequence gaps and cross-location families. |
| A09 | P1 | [main.py:711](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/main.py#L711) material quality register joinedloads receipt→samples→test results→attribute+spec plus other masters; limits up to 5,000 receipt rows but joined result fanout. Supplier reports at 753/789/841 use aggregations and trend caps. | First page receipt-level summary; fetch just failing test projections in bulk, details on demand, count/aggregate in SQL. Paginate supplier drilldowns; preserve historical spec limits and full sample filter eligibility. |
| A10 | P1 | [analysis_report.py:75,160](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/analysis_report.py#L75) server pages references but OFFSET and expensive computed reference/search; [main.py:883](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/main.py#L883) batch analysis loads joined receipt histories. [batch_history.py:36](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/batch_history.py#L36) loads all historical receipts/samples in group, then applies configured period. | Bound historical clock/window in database after selecting correct population. Search via exact IDs/prefix and approved trigram for contains; keep chosen configurable reference grain. Chart summary before full evidence; ensure historical cutoff excludes current and future, no fallback to older approved test when last is unapproved. |
| A11 | P1 | [sqi/data.py:20](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/sqi/data.py#L20) window rank and correlated MR date, up to 1M rows; [sqi/api.py:259](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/sqi/api.py#L259) on-demand matrix up to 20k cells, in-process semaphore and immutable snapshots (max two per process), drilldown pagination. | Preserve on-demand Western Electric/Nelson independent outcomes, approved-baseline version and spec history. Bound candidate families and context in SQL, group per supplier/material/attribute, return exact matrix asynchronously if needed. Durable owner-authorized run snapshot shared across workers; paged cells/details, version and expiry. Test simultaneous runs, expiry and role isolation. |
| A12 | P1 | [attention/api.py:39,49,87,100](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/attention/api.py#L39) full receipt profiler/preview and event summary/report. [attention/engine.py:142](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/attention/engine.py#L142) loads observations and existing fingerprints; repeatedly processes series prefixes (quadratic risk in large groups). | Replace profiler counts and duplicate reference lists by SQL aggregates/paged drilldowns. Separate bounded rolling windows and idempotent incremental evaluation/checkpoints by config version, with backfill job on rule changes. Unique fingerprints still enforce deduplication. Exact all-history replay available as job. Prove old/new event IDs/severity/evidence equivalent. |
| A13 | P1 | Predictive Insights `AlertsDashboard.tsx` loads entities, both mappings and saved evaluation; detailed `alerts_evaluation.run_evaluation(include_history=True)` can serialize all violation histories. | Load required entity perspective only; paged latest status, severity faceting, detail/history on demand. Separate summary from heavy explicit evaluation job. Never modify statistical definition or hide older alerts. |
| A14 | P1 | [ilog.py:48,71](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/ilog.py#L71) already pages 50 rows or whole families, but OFFSET, JSON casts/paths for filters, pivot can fan out many rows. | Stable keyset cursor; typed event/action/status projection or functional indexes only for approved exact filter shapes. Pivot paginate nested events while preserving MIDs and chronology. Show exact filter options and page boundaries; compare all grouped events and original audit JSON. |
| A15 | P1 | [element_report.py:17,66](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/element_report.py#L66) returns up to 20,000 points and rejects larger with 413; `ElementReports.tsx` calculates boxes/timestamp means and SVG series client-side. Element insight does count+limit. | Server-side visible-window series with exact mean for duplicate timestamps, exact weekly/monthly quartiles, preserve spec-version transitions, min/max and outliers. Use bounded chart rendering, zoom fetch full fidelity, accessible raw data pages and exact exports. Avoid misleading decimation. |
| A16 | P1 | `main.py:1136`, `workflow_log.py:55,113` loads receipt family and per-member history; batch comparison can fetch much more than current lab workflow needs. | Eager/bulk projected child fetches for current receipt; chain/history/lab result comparisons separate lazy panels, eliminate N+1 queries. Never weaken required test/approval locking; benchmark new receipt, search, sample creation, lab save and disposition under analytics concurrency. |
| A17 | P1 | `FilterableTable.tsx:26,43,58` materializes/matches child rows and clones render tree; grid data can grow on daily, worklist, resampling and material report. | Server-side filters, sorting, paginated numeric facets; use memoized column definitions and row virtualization for bounded pages where justified. Retain Excel-style filter correctness, info icons, header stickiness, keyboard navigation, visible-row exports and exact counts. |
| A18 | P1 | `main.tsx` statically imports numerous pages; frontend uses multiple font families, charts, PDF tools, React Flow; `nginx.conf` has no explicit gzip/static cache policy. | Measure production bundle and waterfall; split by route/expensive dialog, dynamically import PDF and graph editors, preload only active font subset, immutable hashed assets, index HTML revalidation, gzip/br where available. Keep authenticated API private/no shared caching and cross-browser Apple-inspired appearance. |
| A19 | P1 | [main.py:154](https://github.com/pswarupmishra/faimqs-container/blob/9acc778/backend/app/main.py#L154) async auth middleware runs synchronous DB operations; `database.py` creates engine with pool_pre_ping and default pool; session factory instantiated per call. One Uvicorn process. | Instrument pool and event-loop stalls; move sync DB/auth off event loop or use coherent async approach, reuse session factory, scope short transactions. Tune workers/pool based on DB connection budget; never multiply in-process SQI snapshots/semaphores unknowingly. Keep RBAC and token expiry/revocation. |
| A20 | P1 | Exports recompute Daily/Worklist/Resampling data and use in-memory openpyxl; Summary export builds workbook from supplied rows. | Snapshot scope, queue large exports, stream/file output, bounded retention; row counts/headers/numeric fields/filter criteria and freeze panes identical. User sees explicit job state. Fix pre-existing 16 vs 17 Summary Excel contract separately (see section 8). |
| A21 | P1 | `reporting/provision.py`, `reporting/api.py`, Superset native charts share backend/database resources; backend lifecycle schema checks and reporter provisioning on startup. | Separate resource budgets for interactive API, analytics jobs and Superset connections. Use authorized read-only reporting views, indexes/materialized aggregates as appropriate, dashboard-level query limits and access scopes; move planned schema changes out of normal restart only after migration design approved. Test deployed Docker and lab transactions during reporting. |
| A22 | P2 | Administration/Configuration/Documentation: master lists, specification version logs, user/group lists, model/graph documentation are comparatively low volume today but not universally paged. | Page version/audit lists, load tabs on selection, immutable versioned docs with appropriate caching, lazy-load graph render; keep admin-only fields protected. Measure with high number of suppliers/specification versions/users. |
| A23 | P2 | Baseline results and repeated filters recalculate expensive deterministic summaries. | Add versioned read model/cache only after defining invalidation and consistency requirements (section 6). No stale silent acceptance decisions. |
| A24 | P2 | PostgreSQL missing/optional access-path indexes; see section 5. | Benchmark candidates one at a time, record plans and write amplification, only apply approved DDL with DBA rollout. |
| A25 | P3 | Date partitioning not currently present in models; PK, unique and FK constraints span original MR/resample history. | Design a partitioning pilot only after indexes, pre-aggregation and query scope; logs/derived facts first, not receipt core. Explicit migration, validation and rollback approval. |

P0 = first review and high-confidence bottleneck; P1 = high-value follow-up; P2 = measured scale/platform improvement; P3 = invasive design only with evidence. Priorities are not permissions.

## 4. Query and data-contract design

### 4.1 One query plan per screen, not per button

For each route identify what must be visible initially, what is a dropdown/master lookup, what is a drilldown, and what is an explicit calculation. Avoid pulling all history just to render summaries. Example: Receipts first request returns the first 50 rows including status, receipt/MID, supplier, material, spec version and required sample count flags; sample details fetched on opening row. Overview KPI count and latest matching grid are separate scoped results. A worklist row takes its exact aggregate and three worked examples from the same versioned dataset; MID evidence is requested separately.

SQL first determines original MID IDs by receipt/date/location; second finds complete family members, then ranks and aggregates. A date filter on member rows before ranking is wrong for reporting by original receipt date. Preserve both event date and sample date paths. Push filters by correct grain, not by whichever field is easiest to index.

An illustrative finite-window Home plan: choose each tested series' latest eligible result (including its locked spec and correct population); read its preceding 30 days based on the configured clock, inclusive lower boundary, exclude the tested observation, and apply current rules. For LAST_SAMPLES take exact ordered predecessors; for ALL run exact historical computation. Use deterministic timestamp/ID tie breaks. Do not apply a fixed now-minus-30-days cutoff to an old cohort. The earlier narrow branch uses conservative cohort-wide min/max bounds and per-series filtering for correctness; next steps should reduce unnecessary family metadata and window rankings within the bounded range.

### 4.2 Integrity test examples

- Original MID A received 17 Dec, resampled 20 and 22 Dec; MID B received 17 Dec with same-sample retest. Receipt cohort contains two MIDs, one resampled MID, two extra sequences; activity dates have one sequence each. Do not count same-sample retest as a new resampling sequence.
- A family with observed sequences [0,2] missing 1 may be included in Daily but excluded from Resampling Workload by its existing contract. Reconcile eligible ID sets and explicit exclusions, not forced equality.
- Worklist as of 20 Dec must reflect state known by cutoff even if approved on 22 Dec; preserve event order, final sample, stage, reason and actor. Exports on same frozen data must match visible filter and date basis.
- Compare independent Western Electric/Nelson severity, violations, evidence, baseline size/mean/sigma, specification version, first/final/last/all populations, boundary-day IST, tied timestamp, dependent measurements, insufficient observations and zero variation. Statistical decisions cannot change because fewer rows were loaded.
- Maintain authorization and workflow tests (lab results locked after approval, unique sample/receipt identifiers, resampling sequence, status validation, database target). No write-side performance change without separate transaction correctness/concurrency testing.

## 5. PostgreSQL index and partitioning recommendations

**Recommendations only; do not execute from this document.** Source: `backend/app/models.py`, `backend/app/receipt_identity.py`, `backend/sql/sqi_indexes.sql`, `backend/app/reporting/provision.py`, `backend/app/sqi/models.py`. Repository declares unique/business ID and status indexes, workflow receipt ID, unique result sample/attribute, optional SQI supplier-date/sample-time/approved numeric indexes, and reporting receipt-stage/sample-stage/disposition indexes. Some are conditional or optional. Confirm `pg_indexes` and actual index sizes/usage on test clone before recommending creation. A foreign key by itself does not create an index on the referencing columns.

### 5.1 Candidate index checklist, not migration script

B-tree unless stated. Given in priority order; equivalent existing indexes may satisfy the shape. Pick the smallest useful set, not every permutation. In all tests include the existing primary and unique indexes.

| ID | Table | Proposed key / condition | Query or purpose; validation |
|---|---|---|---|
| IX01 | receipts | `(receipt_datetime DESC, id DESC)` | Latest receipt register and stable keyset. Verify index scan + no sort for first page. |
| IX02 | receipts | `(release_state, receipt_datetime DESC, id DESC)` | Blocked register; compare against a partial `(receipt_datetime DESC,id DESC) WHERE release_state='BLOCKED'` if selective. Choose one based on distribution. |
| IX03 | receipts | `(receipt_datetime, material_identity) WHERE resample_sequence=0` | Original date cohort. Test with and without date ranges, exact original sequence. |
| IX04 | receipts | `(store_id, receipt_datetime, material_identity) WHERE resample_sequence=0` | Location+original date cohorts. Verify plan with selected and all stores; don't deploy both IX03/04 blindly if unnecessary. |
| IX05 | samples | `(receipt_id, sample_datetime, id)` | Family joins, history detail and first/latest sample ordering. Optional `ix_sqi_samples_receipt_time` already in SQL; verify installed and don't duplicate. |
| IX06 | samples | `(sample_datetime, receipt_id, id)` | Sample-date report scope. Verify on selectivity, write overhead. |
| IX07 | quality_dispositions | `(receipt_id, decided_at DESC, id DESC)` | Latest disposition and history; reporting existing `(receipt_id, decided_at)` may be enough. Assess replacing only after verification, avoid redundant index. |
| IX08 | receipt_workflow_log | `(receipt_id, changed_at, id)` | Worklist replay/TAT/iLog/drilldown. Existing receipt_id and receipt-stage indexes are not necessarily ordered for this query. |
| IX09 | receipt_workflow_log | `(changed_at, receipt_id, id)` | Event-date reports; compare BRIN on changed_at if log is date-ordered and range scans justify. |
| IX10 | receipt_workflow_log | `(sample_id, changed_at, id)` | Sample chronology; test only if sample-log latency significant. Existing sample-stage index may cover some access. |
| IX11 | receipts | `(supplier_id, material_id, receipt_datetime, id)` | Supplier-material batch baseline and trend queries. Compare optional SQI `(supplier_id, receipt_datetime, material_id, specification_id)` for actual predicates. |
| IX12 | test_results | `(entered_at, sample_id, id) WHERE result_status='APPROVED' AND numeric_result IS NOT NULL` | Event-date numeric quality trends/statistics. Test selective ranges vs existing unique sample/attribute index and optional approved numeric partial index. |
| IX13 | specification_attributes | `(specification_id, attribute_id)` | Required tests and locked-spec join; check existing constraints before add. For historical master lookup, separately consider specifications `(material_id,status,created_at DESC,id DESC)`. |
| IX14 | attention_events | `(status, event_time DESC, id DESC)` or `(supplier_id, material_id, event_time DESC, id DESC)` | Open/acknowledged event register; use actual selective filters; unique fingerprint retained. |
| IX15 | receipts / search tables | targeted trigram GIN expression/column index on approved normalized text search fields | Leading-wildcard ILIKE may not use ordinary B-tree; first prefer indexed exact ID/prefix. Require DBA approval for `pg_trgm` extension and weigh storage/write cost; avoid broad GIN on every field. |
| IX16 | receipts | expression index on exact `coalesce(nullif(material_identity,''),id)` only if measured on identity-based cohort queries | Existing unique `(material_identity,resample_sequence)` is not necessarily usable for this expression. Prefer proving invariant and equivalent simplification first; no change to legacy NULL/blank behavior without test. |
| IX17 | test_results | retain unique `(sample_id,specification_attribute_id)` | Already supports sample lookup; don't create redundant `(sample_id)` automatically. Assess attribute-first access only after plans identify need. |

Suggested plan/measurement template per candidate: query fingerprint, baseline plan+rows+buffers+time, proposed index key/current overlap, index bytes/build time, changed plan, 30 runs at each dataset size, concurrent write p95/locks, WAL/storage increase, choose accept/reject, rollback steps. Confirm operator type, collation and WHERE predicate match. Review actual stats after ANALYZE; a sequential scan may be optimal for broad ranges.

If approved later, use versioned PostgreSQL migration reviewed by DBA; for large active tables consider `CREATE INDEX CONCURRENTLY` outside a transaction, one index at a time, with lock/statement timeouts, disk/WAL capacity and invalid-index check. It is slower and still consumes DB resources. Roll back only the newly introduced index after checking dependencies. Never run heavyweight DDL during startup or against current plant data just to benchmark. Report existing equivalent indices and do not drop them without approval.

### 5.2 Table partitioning decision

| Table | Recommendation | Rationale / prerequisites |
|---|---|---|
| receipt_workflow_log | **First conditional pilot** at multi-million event volume, monthly range on changed_at | Large append-heavy audit trail with date-oriented queries; must retain creation/actor/history. Currently id is PK, receipt FK; partitioned unique/PK must include partition key. Queries by receipt ID alone may touch many partitions, so benchmark pruning and historical replay. Validate no orphan/duplicate event, retention policy, archival, and audit access across months. If PK contract cannot change, prefer BRIN or separate derived event fact. |
| derived reporting facts / daily MID summaries | **Good candidate** by original receipt day or event day as separate facts | Designed from scratch with proper key (date, location, supplier, material, supported clock/version). Aggregate snapshots and late updates without changing transactional PK. Maintain idempotent updates and verify exact recomputation. |
| test_results | **Defer** date partitions | Unique (sample_id,specification_attribute_id), id PK and historical spec association. Entered date may not align receipt date. Partition by time would alter uniqueness/identity and require migration and API/FK review. Prefer selective indexes and bounded analysis first. |
| receipts | **Do not date-partition now** | UUID PK, unique receipt number, unique material_identity/resample_sequence across dates, and samples/dispositions/logs FKs. Cross-month resampling is normal. Partitioned unique keys would need partition key; naive date partition violates global identity guarantee. Any later redesign must retain global identity e.g. verified registry, all references and cross-period queries. |
| samples | **Defer** | UUID PK/unique sample number + FK receipt and result relationship, final/first/latest semantics span dates. |
| quality_dispositions | **Defer** | Often queried per receipt for latest outcome; date partition may undermine efficient group access. Target composite index first. |
| supplier/material/spec/master/auth/config | **Keep unpartitioned** | Low cardinality/static; unique keys, business identity and security are primary concerns. |
| attention/rule-evaluation runs & persisted exports | **Consider** date partition or retention of derived/run storage only when measured | Preserve owner ACL, history evidence, fingerprint uniqueness and policy version; explicit retention and audit policy. |

Gate: measured queries with a selective date predicate actually benefit from partition pruning; define monthly vs other granularity by data distribution and retention, pre-create future partitions, catch late records, verify defaults, monitoring/autovacuum, backup/PITR and maintenance. Have a tested copy/backfill + consistency check and reversible cutover plan with downtime agreed; no in-place production conversion proposed.

PostgreSQL 16 primary references: [CREATE INDEX and concurrency](https://www.postgresql.org/docs/16/sql-createindex.html), [declarative partitioning and constraints](https://www.postgresql.org/docs/16/ddl-partitioning.html), [constraints and referencing-column indexes](https://www.postgresql.org/docs/16/ddl-constraints.html), [EXPLAIN](https://www.postgresql.org/docs/16/using-explain.html).

## 6. Bounded serving architecture (future design, no implementation in this branch)

- **Transactional API:** preserve receipt/sample/result writes and low-latency current status. Transaction scope and locks are narrow, auth remains checked, no statistical/Excel processing on these requests.
- **Interactive read path:** fetch only first page plus exact relevant summaries. Cursor-based stable keys; query by appropriate clock/location within a realistic interval. Query timeout budgets, explicit retry/cancel; prevent stale requests from consuming workers, avoid retries causing a thundering herd.
- **Read models:** optional incremental current MID lifecycle projection keyed by MID (one authoritative latest state), separate daily original-MR summary, daily sample/event fact, and historical checkpoint/replay projections. Do not use one count to stand for different grains. Transactionally write source data first; update read models idempotently from durable event/checkpoint with monitored freshness and catch-up. Periodically reconcile totals with source. An out-of-date projection is labelled and refreshed or falls back to bounded authoritative read. Keep full audit history; not a replacement for current schema.
- **Cache:** versioned per query with location scope, user/permissions, date clock/filter, selected spec/baseline/rule/config revision, data snapshot/watermark; shared across workers only with scoped authorization. Invalidate on new/modified receipts, samples, results/approval, disposition, master or rule changes. No globally cached sensitive authorized data; no stale acceptance/approval decisions. Separate static asset caching from API results.
- **Job workers:** user-triggered SQI/Predictive Insights/attention full-history, large report/export jobs with durable run_id, owner ACL, deduplication and idempotency keyed by parameters and data snapshot, timeout/cancel, bounded worker/DB concurrency, progress and error handling. Preserve explicit on-demand SQI, exact result and independent WE/N categories. Never silently notify an external party or run an unrequested batch. Display accurate last successful snapshot and freshness while computing only if clearly labelled. Plan shared snapshot storage before increasing API worker count.
- **Observability:** monitor job backlog, read-model lag, error rate, queue delay and database connections, buffer and I/O, API p95/p99, slow query fingerprints; trace page readiness to responsible call. Alert before hot workloads impact lab workflows.

## 7. Stepwise review and implementation order

Each item starts unchecked. Mark only after evidence and owner approval. For each step: review diagnosis, approve isolated branch change, implement smallest diff, test functional parity + performance, record measured improvement and rollback, then decide whether to merge. No bulk approval implied.

- [ ] A01 Freeze representative test fixture, define page-ready marks, capture baseline trace and target concurrency.
- [ ] A02 Review/cherry-pick the already tested narrow Home fix from i-performance-one; verify current main parity and broad clock/volume/role tests. Decide LAST_SAMPLES/ALL approach separately.
- [ ] A03 Limit TAT and TAT Summary child queries to relevant MID families; test report process mapping and historical cutoff.
- [ ] A04 Eliminate login sequential unnecessary requests; validate master permissions and post-write refresh.
- [ ] A05 Overview conditional count, blocked receipt server pagination and receipt listing/search contract.
- [ ] A06 Summary cohort-first ranking and exact aggregate/drilldown optimizations.
- [ ] A24-1 Test IX01–IX05 one by one with before/after query plans, write contention and existing overlap. Approve each deployment separately.
- [ ] A07 Home resampling and value-driver exact aggregate + lazy evidence.
- [ ] A08 Daily, Calendar, Worklist, Resampling Workload aggregate-only first page, paged evidence and exact as-of replay.
- [ ] A09 Material quality/supplier reports projected fields, measured join fanout.
- [ ] A10 Analysis and selected-clock historical comparisons.
- [ ] A11 SQI scope/async decision, durable authorized drilldown, exact WE/N regression.
- [ ] A12 Attention Engine bounded/incremental evaluation and event list.
- [ ] A13 Alerts dashboard lazy views and exact rule detail.
- [ ] A14 iLog keyset, typed filters and nested pivot pages.
- [ ] A15 Element chart visible-window and exact statistical/limit overlays.
- [ ] A16 Lab/receipt workflow child query and lock latency under concurrent analytics.
- [ ] A17 Reusable grid server paging and memoization/virtualization; preserve report filters/info icons.
- [ ] A18 Frontend route split, font/asset caching and compression; cross-browser regression.
- [ ] A19 Auth/event-loop/pool and worker sizing; security and multi-worker state parity.
- [ ] A20 Export job lifecycle; reconcile against frozen report snapshot; separate Summary Excel test contract.
- [ ] A21 Superset resource and connection budgets; startup migrations separation.
- [ ] A22 Configuration/docs/admin lazy loading/paging and metrics.
- [ ] A23 Review incremental read models/caching and invalidation, if still needed after query fixes.
- [ ] A24-2 Test remaining IX06–IX17 only if associated plans justify them.
- [ ] A25 Partitioning pilot design and independent approval only if scaling evidence remains.
- [ ] R01 Run end-to-end cold/warm browser and concurrent API matrix at agreed maximum volume on UAT.
- [ ] R02 Functional regression, permissions, integrity, backup/restore and rollback rehearsal; no CI failures.
- [ ] R03 Review measured results and approve release. Verify deployed target explicitly; no production rollout from this audit branch.

### Decision record to update per item

| Field | Enter after review |
|---|---|
| ID / owner / date | |
| Current behavior and affected page/API | |
| Exact old/new query and plan, data volume | |
| Proposed change and rationale | |
| Expected benefit (hypothesis), measured p50/p95/p99/max | |
| Correctness fixtures and results (counts, statuses, statistical rules, RBAC) | |
| Database or schema impact / downtime / recovery | |
| Risk, rollback, approval by Swarup/Niveditha | |
| Commit SHA / CI link / UAT result | |
| Approved to merge? (yes/no) | |

## 8. Deployment and safety gates

- Current branch is **report-only**, starts from current main. No branch merges, operational code changes, database migrations, partitioning or index application are authorized by this report.
- Git fetch/worktree is separate from application runtime. A second checkout alone is not isolated: Compose uses project name `faimqs`, named postgres and bootstrap volumes; existing database settings can override an environment DATABASE_URL. Starting backend invokes schema initialization, default seeding and reporting provisioning. **No reset required does not mean no writes.** Use disposable PostgreSQL and fresh, separately verified bootstrap volume and unique project/ports; preferably separate Docker engine/host. Do not use existing .env/bootstrap connection files or rerun deploy.sh on current stack for testing. Verify database target, volumes, backup/restore and no plant data before start.
- Do not copy production data or credentials into Git; this project already has a public repository, so reports contain only source-level analysis and synthetic aggregate measurements. Do not publish production trace, endpoint, credential, customer, employee or supplier records.
- Before a code merge, verify CI, build, and representative workload on actual target OS/browser/database. The exact parent main CI [run 51313546498](https://github.com/pswarupmishra/faimqs-container/actions/runs/51313546498) fails Summary Excel column-count test (expected 16, actual 17 after intended MID-count addition). The Home branch [run 51320717097](https://github.com/pswarupmishra/faimqs-container/actions/runs/51320717097) has the same failure; Docker persistence/native Superset and new parity tests passed. Do not call either green. Confirm intended 17-column contract, test exact header order and numeric values including distinct MID, and get separate approval to fix it.
- Rebuild only on isolated test environment after authorization; never reset or reload the existing database. Use rollback to previously verified image/version if rollout later fails; schema changes require their own compatible migration and backup restore plan.

## 9. Baseline measurements

The following appendix records direct handler benchmarks on a disposable PostgreSQL test database and notes what has not yet been measured. They inform prioritization, **not** the browser SLO or plant capacity.


### 9.1 Measured direct handlers on the exact main baseline

PostgreSQL 16.2, disposable cloud PostgreSQL, locally loaded repository synthetic demo generator v2, three locations, eight materials, twelve suppliers. 1,000 original MRs → 1,850 receipts, 1,813 samples, 8,770 tests, 20,409 workflow events. 10,000 original MRs → 18,500 receipts, 18,127 samples, 87,805 tests, 204,188 workflow events. Synthetic datasets generated independently at same approximate anchor and parameters; do not use them to reconcile business totals. Each call was executed twice, same session with expired ORM state between calls, after ANALYZE; no concurrency. Most requests seven-day range, all locations, MR basis; Calendar current month; receipt grids global capped; attention reference profiler global; Home saved policy LAST_DAYS 30. Actual startup/provisioning indexes in plant may differ; this direct fixture creates modeled schema, not a configured production stack. Timings include synchronous handler and SQL processing, exclude authentication middleware, response-model serialization, network, browser painting and concurrency. Dict JSON byte count measured by local compact encoding after the call (not actual HTTP transfer); dash indicates not measured. Two observations show order of magnitude, not p95/p99.

| Handler / scope | 1k MR seconds (range) | 10k MR seconds (range) | 10k SQL statements | 10k compact response bytes |
|---|---:|---:|---:|---:|
| overview-counts | 0.019–0.075 | 0.026–0.037 | 7 | 121 |
| receipt-500 | 0.096–0.138 | 0.118–0.128 | 1 | — |
| blocked-5000 | 0.032–0.052 | 0.182–0.439 | 1 | — |
| home-resampling | 0.063–0.072 | 0.392–0.518 | 4 | 15,294 |
| home-criticality | 0.416–0.536 | 3.014–3.386 | 8 | 4,368 |
| summary-MR | 0.299–0.307 | 0.322–0.342 | 1 | 7,891 |
| daily | 0.038–0.056 | 0.249–0.285 | 3 | 426,271 |
| calendar | 0.026–0.037 | 0.168–0.174 | 3 | 2,812 |
| worklist-asof-7-day-receipts | 0.103–0.248 | 1.321–1.508 | 5 | 661,699 |
| resampling-workload | 0.103–0.151 | 0.848–1.130 | 5 | 1,115,072 |
| TAT | 0.120–0.347 | 2.019–2.438 | 4 | 33,511 |
| TAT-summary | 0.284–0.294 | 1.884–2.679 | 5 | 40,697 |
| iLog-first-page | 0.006–0.010 | 0.006–0.009 | 1 | 18,200 |
| material-register | 0.096–0.191 | 0.331–0.392 | 1 | — |
| supplier-performance | 0.020–0.022 | 0.090–0.102 | 2 | 6,333 |
| attention-reference-profiler | 0.059–0.061 | 0.842–0.979 | 1 | — |

**Measured priorities:** Home criticality alone reaches 3.014–3.386 s at only 10k original MRs, absorbing most of the total page budget. Seven-day TAT and TAT Summary reach 2.019–2.438 s and 1.884–2.679 s respectively. Worklist grows to 1.321–1.508 s and sends ~662 KB compact JSON; Resampling Workload sends ~1.12 MB, despite just seven days. Daily is ~426 KB. These confirm the need to defer evidence payloads. The iLog first page is a useful existing bounded pattern (~6–9 ms here), not evidence that deep pages/pivot/JSON filters are equally fast. Summary remained under 0.35 s in this limited fixture; global rank is a scale risk, not a demonstrated current blocker. No unsupported speedup estimated for proposed indexes, partitions or other fixes.

### 9.2 Frontend build evidence

Production Vite/TypeScript build on exact parent main completed successfully in the isolated checkout. Initial emitted JS chunk 1,272.79 kB (gzip estimate 366.52 kB); initial stylesheet 527.75 kB (gzip estimate 92.55 kB). Both referenced from index.html. Build warns about chunks exceeding 500 kB. Other PDF chunks are lazy in existing code; do not attribute their full size to login without inspecting waterfall. Total dist ~11 MiB including fonts/docs/assets, not initial transfer. The Docker Nginx config does not explicitly configure asset cache or gzip; size estimates are not observed production transfer. A18 should use route breakdown and measured network trace before changing asset delivery.

### 9.3 One browser validation on the 10k fixture

A single isolated Chromium/Playwright run at 1366×768 using the exact main build with local Vite preview and actual FastAPI/PostgreSQL API. Not a native Edge/Safari run, not Docker/Nginx, not production network. The same disposable 10k dataset had LAST_DAYS 30 saved policy. Successful login and all Home requests returned HTTP 200. Page-ready proxy: Home's Download PDF button became enabled (location, KPI and criticality states resolved), not a complete performance mark for final chart repaint. One run only.

| Measured event | Seconds |
|---|---:|
| Cold navigation to login button | 0.763 |
| Sign-in click to authenticated shell | 0.346 |
| Sign-in click to 30-day Home readiness proxy | 3.588 |
| Change Home filter to 7 days, same readiness proxy | 3.089 |

Browser-observed resource durations: 30-day criticality 3.209 s, resampling 1.040 s; seven-day criticality 2.977 s, resampling 0.669 s. The eight global authenticated requests also occurred: dashboard 0.381 s, receipt register 0.533 s, blocked receipts 0.555 s, materials/suppliers/plants/SMS/stores together five other calls. This directly verifies the unnecessary startup request pattern, while the criticality route is the dominant dependent Home request. The local Home proxy is already close to four seconds on only 10k MRs; there is insufficient evidence or headroom to claim SLA compliance on plant hardware, more data, concurrency or a slower LAN.

### 9.4 Items not yet verified

No actual plant DB plan, hardware description, production network trace, concurrent user/transaction benchmark, native browser acceptance, 50k–1M scalability, actual Superset dashboards or end-to-end four-second SLA have been verified. Full-history SQI/Attention explicit jobs, selected analysis history, export throughput, deeply paginated grids and workflow mutations still require representative timing tests. Prior measured Home branch parity is isolated evidence, not a merge or production release.

# Lab Performance Report

Reports → Performance Summary → Lab Performance Report. No operational data or existing workflow is modified.

## Filters and dates

- Selected date (0) is the historical end-of-day snapshot in IST (for today, the report uses the current time). Yesterday is relative to that date; MTD includes the selected date; YTD supports financial year (April 1) and calendar year (January 1).
- Basis 1: one original sequence-0 material identity (MID), by the transaction receipt date, matching the existing MR date convention. Every resample is excluded from intake count.
- Basis 2: the explicit marked-final sample timestamp, converted to IST, with exactly one dated final sample per MID. Finalization is not inferred from approvals or dispositions. Missing/duplicate final evidence is disclosed separately.
- Authorized Plant/SMS/Store data restrictions are applied to every receipt and joined record. Location filters can only narrow authorization.

## KPIs

1. **MID count**: basis 1 for Yesterday, Today, MTD, YTD.
2. **Sampling completed**: basis 2; every eligible unique final-marked MID counts once.
3. **Sampling WIP**: original receipt strictly before selected day, and no final mark by snapshot cutoff. WIP includes known unmarked MIDs and marks dated after cutoff. Unknown/duplicate final evidence is excluded, not silently inferred. Buckets are 0–3, >3–7, >7 calendar days.
4. **Sampling result**: final-marked MID's latest recorded disposition at cutoff: Accepted, Rejected, Accepted with deviation, Conditionally Accepted. Pending disposition is separately shown so totals reconcile. Confirmatory is not a disposition and is not counted as a fifth quality outcome.
5. **Supplier and material sampled**: final-marked MIDs grouped by original supplier and material with the above outcome breakdown, selected period.
6. **Element deviations**: one MID per failed element, based on approved result evaluation against the locked specification. Divide by all final samples for the material in that period. Material total (Any element) deduplicates failures across elements. Applicable/evaluated/missing counts are available separately. Nonapplicable elements show no inferred percentage.
7. **Turnaround time**: existing full-lifecycle definition, original receipt to latest terminal disposition, including all resampling intervals. Only contiguous, fully approved and dispositioned chains with a final sample on the latest sequence qualify. Future decisions are excluded from historical snapshots. Mean is per MID; total samples includes all sequences. Group rows and matrix show actual eligible MID and sample counts. Example: two MIDs at 10 h and 30 h (1 and 3 samples) yield 20 h average over two MIDs and four samples, not a 25 h sample-weighted mean.

## Print and exports

The **Print / Export Report** button is available in both views. Exports are generated on demand from the same authorized selected date/location and snapshot cutoff; they are not HTML screenshots:
- **PDF**: branded, A4 landscape, numbered pages with executive outcome visualization, complete printable summary and details.
- **PowerPoint**: editable 16:9 PowerPoint slides and tables covering the same data.
- **Excel**: native data sheets, filterable headers, frozen rows, numeric percentages, print titles and fit-to-width landscape layout.

The period selector controls detailed supplier/material and TAT matrices; the four period summary and deviation table appear in each format. In-app info controls explain the calculation logic and examples. Reports contain aggregate data only; no new database schema, no migrations, no changes to receipt or release logic.

API: GET /api/v1/reports/lab-performance?day=YYYY-MM-DD&year_basis=fy|cy. Optional store_ids (comma-separated), as_of (ISO timestamp). GET /api/v1/reports/lab-performance/export adds format=pdf|pptx|xlsx and detail_period=yesterday|today|mtd|ytd. Page permission: report:lab-performance or full Reports permission.

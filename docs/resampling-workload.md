# FAiQMS — Resampling Workload Report

Navigation: **Reports → Resampling Workload**. All figures are read-only; quality rules, workflow actions and release controls are unchanged.

## Scope and clocks

* **MID receipt date** selects original sequence-0 ferroalloy receipts by the inclusive original receipt calendar date (receipt wall time, IST convention). All observed linked resampling receipts, samples and entered result records are included, even those after the selected receipt interval. Supplier, material and location are taken from the original receipt. This is the supplier-quality perspective.
* **Resampling activity date** includes extra MR receipt transactions, additional sample creation timestamps, entered additional test-result timestamps and recorded additional-sample laboratory approval timestamps in the inclusive date interval. MR dates use receipt wall time; sample/result/audit timestamps are UTC converted to IST before grouping. Older receipt MIDs are included if they have matching activity. An active MID can appear on multiple dates; the total and all derived MID distributions count it once. Each workload unit is assigned to exactly one activity date. Undated sample/result records, if any, are included in receipt mode but cannot be attributed to an activity day.
* Both modes report **current** chain frequencies, current quality dispositions and current pending actions; this is not a historical as-of status reconstruction. For historical pending state, use MID Worklist.
* Only ferroalloy originals with complete and consistent plant/SMS/store locations and contiguous unique sequences starting at zero qualify. Invalid chains are disclosed in the report footer. A draft additional receipt is an observed sequence, not a created sample. A MID simply eligible for a resample is not included unless its additional receipt is recorded.

## Counts and denominators

* Count distinct MID identities, never the number of samples, as the business population.
* R0 = zero additional sequences, whether or not an initial sample exists. R1/R2/R3/R4+ are mutually exclusive current-chain counts. Total = R0 + R1 + R2 + R3 + R4+ in receipt mode. Resampled = R1 + R2 + R3 + R4+.
* Resampling rate = resampled / original MIDs × 100. Sequence workload increase = additional receipt count / original MIDs × 100. Activity mode has no comparable original-receipt denominator; omit these rates rather than show a misleading 100%.
* Additional samples count actual sample records on sequence > 0. Additional tests count distinct stored result records with a numeric value (including zero) or nonempty text result on those samples. This measures saved test-result records, not instrument runs or edits to an existing result.
* The initial-to-latest outcome matrix partitions distinct resampled MIDs. Use matching terminal decisions and approved samples; otherwise WIP. Rejection is a terminal quality decision but never means release. Current MID lifecycle completion follows the homepage (original INITIAL sample, approved latest-sequence sample, matching terminal disposition and eligible final flag). Pending stages use the Worklist's mutually exclusive next-action partition.
* Additional TAT is the original recorded terminal disposition to the latest recorded matching terminal disposition, in elapsed hours. Resampling TAT is first additional receipt creation audit event to latest matching terminal disposition. Only resolved MIDs with valid timestamp pairs and nonnegative elapsed duration contribute. Show sample eligibility counts; undefined mean = N/A. These MID-specific TAT metrics are deduplicated across activity dates.
* Laboratory elapsed hours sum each additional sample's recorded laboratory receipt to recorded result-approval event. Allocate hours to approval day in activity mode. Show the number of approvals and valid timed pairs. This is residence/queue-inclusive elapsed time, not hands-on laboratory effort or an estimate of labour hours.

## Dashboard, filters and evidence

The grid is grouped by selected date basis, original supplier ID and ferroalloy ID. Column filters use the shared Daily Report Excel-style control. Cards, frequency chart, supplier/material matrix, disposition transition matrix, pending actions, element counts and location counts all use the currently visible groups. Ratios and means recalculate from distinct MID contributions and eligible denominators instead of averaging row percentages. Matrix rate thresholds are adjustable display cues (defaults 15% and 30%), not specification limits. Count/intensity views scale to visible values. Empty denominators are N/A.

Every grid column and dashboard metric/visual has an **ⓘ** explanation. Dialogs calculate worked examples from the first three visible rows after sorting/filtering, with expandable MID evidence. Click nonzero cells or matrix values to inspect contributing original MID and latest MR, cycle, workload, dispositions and TAT. The Excel export includes selected visible groups with header logic notes, filtered distinct totals and a MID detail sheet. Export refreshes selected groups against current database state; it is not an immutable snapshot of a previous request.

## API and testing

`GET /api/v1/reports/resampling-workload?date_from=YYYY-MM-DD&date_to=YYYY-MM-DD&basis=mr|activity&store_ids=...`

`POST /api/v1/reports/resampling-workload/export` uses the same scope and body `{"groups":[["YYYY-MM-DD","supplier_id","material_id"]]}`. It uses the existing Reports permission and store selector contract.

Backend tests cover receipt versus activity boundaries, multiple samples, entered zero values, missing test results, sequence/location exclusions, unique MID reconciliation, TAT evidence, status partition and XLSX export. Frontend math tests cover weighted percentages, unique MID aggregation on overlapping event dates, missing values and filtered calculations.

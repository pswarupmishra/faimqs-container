# FAiQMS – SQI training dataset

This additive loader is designed for the SQI implementation with Automatic Baselining. All values, names, specification limits and transactions are synthetic training examples, not actual supplier performance or approved commercial specifications. The data is intentionally constructed to demonstrate the rules, so it is not suitable for benchmarking real process stability.

## Already loaded the earlier SQI demo?

Do not load the dataset again. Use the naming-only script against the same dedicated PostgreSQL demo database you currently use. Stop the backend, back up the database and run from `backend` with the existing virtual environment and correct `DATABASE_URL`:

```powershell
python rename_sqi_demo.py
python rename_sqi_demo.py --apply
```

The first command previews all 17 master name/code mappings without writing. The second commits the changes in one transaction. If any target code is already used by a different master, the script refuses the entire update rather than merging or overwriting existing data. The script only recognizes the original synthetic master set. Existing IDs, receipt/sample reference numbers, chemistry results, specification versions, baseline IDs and approvals remain unchanged. Location display names and redundant location codes on receipts are synchronized. Historical audit text is not rewritten. Restart the backend, refresh the browser and run a new SQI analysis to discard old cached labels. Do not run automatic baselining again solely because of this rename.

| Previous supplier | New supplier |
|---|---|
| SQIDEMO-A | SUP001 · Bharat Alloy Resources |
| SQIDEMO-B | SUP002 · Deccan Ferro Minerals |
| SQIDEMO-C | SUP003 · Eastern Metals & Alloys |

These are the fictional training names used in the original FAiQMS demo, not actual supplier quality assessments. Materials use FA000124 (High Carbon Ferro Manganese), FA000131 (Low Carbon Ferro Manganese, a new demo code), FA000125 (Silico Manganese), FA000126 (High Carbon Ferro Chrome). Element codes are C, MN, SI, P, S, CR. The walkthrough uses A/B/C and abbreviated grades as shorthand for these names.

## Install and load a fresh demo (Windows PowerShell)

1. Ensure the SQI enhancement and Automatic Baselining updates are installed. Extract this ZIP at the FAIMQS project root. It contains the revised demo generator, naming-only migration script, updated walkthrough and tests. No application source or settings are replaced.
2. Recommended: create a separate empty PostgreSQL database, `faimqs_sqi_demo`, using DBeaver/pgAdmin connected to `postgres`. Execute `CREATE DATABASE faimqs_sqi_demo;` outside a transaction. Use a database user that can create tables and insert rows.
3. Open a PowerShell terminal in the backend directory, activate your existing Python environment, and set the database URL for **this terminal only** (substitute your actual host, port, username and URL-encoded password):

```powershell
cd D:\MyCodeDump\FAIMQS\backend
.\.venv\Scripts\Activate.ps1
$env:DATABASE_URL = "postgresql+psycopg://postgres:YOUR_PASSWORD@localhost:5432/faimqs_sqi_demo"
python seed_sqi_demo.py --load --end-date 2026-12-09
```

Omit `--end-date` to use yesterday as the last date; the program prints the exact baseline and monitoring windows for that run. Check the printed database name before continuing. The script creates missing application/SQI tables and inserts all demo rows in a single transaction. It refuses existing master/receipt data by default and refuses a second load if the synthetic demo material marker or the original demo codes already exist. No pre-existing rows are deleted or modified by the loader. Do not run the existing Load Demo Data / Reset App controls; they clear business data.

4. Stop any existing backend on port 8000 before starting this one. **Use the same PowerShell terminal** so the backend uses the demo database:

```powershell
python -m uvicorn app.main:app --reload --port 8000
```

Start the frontend normally in another terminal if not running (`npm run dev` from frontend). Sign out/in; the normal backend startup creates the administrator account in a fresh database using the application's existing defaults and seeds SQI rule configuration. Sign in as an administrator with SQI and Configuration access. Do not reuse a default password for production.

5. To return to your normal database, stop the demo backend, close this terminal (or execute `Remove-Item Env:DATABASE_URL` if the original URL is only in `.env`), and start the backend using your original environment. Your `.env` is not edited. If you previously had a different process-level DATABASE_URL, restore that value instead. Sign out/in again to refresh the session.

This revised generator is intended for a separate empty demo database only. The classic master codes can collide with the original dataset, so `--allow-existing` is not supported for the revised loader. Freshly generated transactions use standard FA-RCV, GRN, PO, IB and FA-VJNR reference formats; existing transaction references are not rewritten by the naming-only script.

## Data generated

- 3 fictional suppliers (SUP001, SUP002 and SUP003), 4 FA grades, 6 chemistry elements; each grade has 5 applicable elements, 60 applicable supplier-grade-element cells and 12 not-applicable combinations across the 3 suppliers.
- 1,800 receipts, 1,800 initial samples, 31 additional resamples, 8,965 approved numeric laboratory results, 1,800 dispositions.
- 60 historical days + 90 monitoring days; one receipt per supplier/grade/day. A few intentionally missing chemistry results model sparse or absent histories, rather than completed full laboratory coverage. No workflow audit events or baseline approvals are fabricated.
- FeMn HC has V1 and V2 with a tightened upper specification limit, while the process baseline remains unchanged. Other grades have V1 only.
- The deterministic seed is 20261210. The final date changes calendar labels, not the designed sequences.

### Dates for the fixed command above

| Window | Start | End (inclusive) |
|---|---|---|
| Historical baseline | 2026-07-13 | 2026-09-10 |
| Monitoring | 2026-09-11 | 2026-12-09 |
| Specification change | 2026-10-11 | |

Use Custom dates instead of the preset 90 days if today is later than the dataset anchor; the same dates are printed by the loader. The baseline window must precede monitoring.

## Guided exercises: all six SQI screens

### 1. Supplier Stability Matrix before baseline approval

Select all three demo suppliers (SUP001, SUP002 and SUP003) (Ctrl/Shift multi-select), Custom monitoring dates above, First sample only, Cross-version. Run SQC Analysis. The cells with observations show unknown because there is no approved baseline; non-applicable grade/element combinations display a dash. This is intentional.

### 2. Baseline Management and Automatic Baselining

Select First sample only and the historical dates. Enter a justification such as `Representative synthetic training population`. On the automatic control, choose All active suppliers **only in the empty dedicated demo database** (or select each demo supplier separately). Enable Automatic approval and tick the representative-population confirmation. Run Automatic Baselining. With unmodified demo data the expected totals are 56 approved, 1 review required, 2 skipped. One cell has no historical data and is not returned by the bulk baseline run; it remains unknown in the matrix. Run again to demonstrate retention of 56 existing approved baselines. If you prefer to practise manual approval first, leave automatic approval off to create drafts, review one stable candidate, tick review confirmation, enter an investigation note of at least 10 characters and approve it. Do not approve the deliberately unstable candidate just to clear a warning.

| Supplier C, FeMn LC | Expected fitting result |
|---|---|
| Carbon | Historical trend, review required |
| Manganese | Zero moving-range variation, skipped |
| Silicon | 12 fitting observations, skipped; 8 monitoring observations |
| Phosphorus | No fitting observations; absent from automatic run |

### 3. Supplier Stability Matrix and Element SQC Workbench

Run the same monitoring analysis again after approval. With default rule severity settings, these are verified examples (other rules may also trigger in some scenarios):

| Supplier | Grade | Element | Main pattern | Period W/N | Current W/N |
|---|---|---|---|---|---|
| A | SiMn | C | Stable; capability available | 0/0 | 0/0 |
| B | FeMn HC | C | N3 upward trend | 0/2 | 0/2 |
| B | FeMn HC | Mn | WE2 / N5 | 2/2 | 2/2 |
| B | FeMn HC | Si | WE3 / N6 | 2/2 | 2/2 |
| B | FeMn HC | P | WE4 eight above mean | 1/0 | 1/0 |
| B | FeMn HC | S | N2 nine below mean | 1/2 | 1/2 |
| B | SiMn | C | WE1 / N1 beyond 3 sigma | 3/3 | 3/3 |
| B | SiMn | Mn | N4 alternating | 0/1 | 0/1 |
| B | SiMn | Si | N7 stratification | 0/1 | 0/1 |
| B | SiMn | P | N8 mixture | 0/2 | 0/2 |
| B | FeCr HC | Cr | Early spike, recovered | 3/3 | 0/0 |
| C | FeMn HC | C | Initial failure, retest passes | 3/3 | 3/3 |

Supplier B FeMn HC carbon has 100% specification conformance despite a warning; click this cell to see the I chart, MR chart, N3 evidence and chronological sample/GRN references. Click supplier A SiMn carbon to see stable Cp/Cpk/Pp/Ppk. Select supplier B FeCr HC chromium and toggle Period/Current to see the earlier spike disappear from current criticality, without erasing its historical evidence. Cross-version capability can be withheld when the specification limits change even for a stable process.

With all three demo suppliers, default rules, exact monitoring window and approved eligible baselines, the period matrix totals are WE: stable 49, watch 2, warning 2, critical 3, unknown 4; Nelson: stable 46, watch 2, warning 5, critical 3, unknown 4. 5,318 initial chemistry observations. Additional real masters, edited severities, extra approvals or different date windows change totals.

### 4. Specification versioning

For any supplier FeMn HC cell, run Cross-version (90 points), Current specification (V2, 60 points), Selected historical version V1 (30 points). The revision occurs 2026-10-11. Compare the chart's applicable specification limits; the approved FIRST baseline ID and its control limits should stay the same across all modes. Run again for each filter change.

### 5. Resampling and sample populations

Select supplier C, FeMn HC, Carbon. On the same monitoring dates:

| Population | Observations | Conformance |
|---|---:|---:|
| First sample only | 90 | 98.89% |
| Final accepted sample (proxy) | 90 | 100% |
| Resamples only | 31 | 100% |
| All samples | 121 | 99.17% |

The final receipt has an initial carbon result of 8.2% (fails V2) and two passing resamples. The initial failure is retained. Because each population needs its own approved baseline, other population options initially show unknown statistical criticality. To demonstrate the independence safeguard, create a manual ALL baseline for supplier C / FeMn HC / Carbon using the historical window, review and approve it (only one sample per receipt in that fitting window). Run ALL in the later monitoring window: it shows dependent samples, and I-MR rule calculations are withheld. You can similarly create a separate FINAL baseline from the historical period and compare to FIRST. RESAMPLES alone has no fitting-period data in this scenario, so it remains descriptive only. FINAL is the existing schema's proxy, not proof of a sample linked to final disposition.

### 6. Supplier Comparison Matrix, alerts and configuration

Use the same multi-supplier analysis to compare suppliers A, B and C. In Supplier Quality Alerts, change minimum severity and Period/Current, and use Inspect to open the evidence. In Statistical Rule Configuration, change WE4 from Watch (1) to Warning (2), save, rerun the analysis and compare B / FeMn HC / P (W2 instead of W1; Nelson remains independent). Restore WE4 to Watch afterward. Configuration is global, so do this only in the dedicated demo database. Alerts are on demand, not notifications. Re-run if the drilldown snapshot expires.

## Validation and boundaries

The loader and these examples were exercised against the actual latest SQI engine/API with an isolated SQLite in-memory test database and foreign-key enforcement. This is an offline integration rehearsal only; the deployed loader uses the existing PostgreSQL-only connection. No live PostgreSQL server or browser was available for testing. The naming migration was also tested for preservation of baseline IDs, chemistry values, existing receipt references and exact criticality totals, as well as repeat-run and collision handling. No new Python/npm dependencies or application code changes are required beyond the installed SQI features. To repeat the integration test from backend: `python -m unittest discover -s tests -p test_sqi_demo.py -v`.

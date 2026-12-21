# Lifecycle demonstration data (v2)

Configuration → Masters → Data Management offers two complete dataset loaders:

- **Load Complete Demo Dataset** (`POST /api/v1/config/load-demo-complete`): 1,000 original MRs for routine functional demonstrations.
- **Load Large Demo Data (50,100 MRs)** (`POST /api/v1/config/load-demo`): the existing 50,100-original-MR volume testing dataset.

Both create all operational masters before generating linked receipt/sample histories. Final receipt, sample, result and audit-event totals are reported after generation and include resampling sequences. Both replace operational data in the active database after confirmation; use a dedicated demo database.

The generator is deterministic for a fixed anchor timestamp and random seed. All chemistry limits and business scenarios are synthetic and illustrative.

## Master-only setup

Configuration → Masters → Data Management → **Load Demo Master Data** loads the same catalogue without generating receipts, results, resamples or audit events. It creates two plants (VJNR and DLVI), three plant/SMS/store combinations, eight ferro-alloy grades, twelve illustrative suppliers, ten chemical elements and eight approved demo V1 specification sheets (40 mandatory numeric limits). Each element is measured in weight percent and has a grade-specific LSL, aim and USL.

The action is transactional and repeatable: identical existing master rows are reused; identical archived catalogue rows are restored. A conflicting master or specification aborts the entire operation with a conflict message, rather than changing production masters or historical specifications. The full demo generation timestamp is not updated by a master-only load. Use a dedicated demonstration database; these limits are illustrative and are not JSW procurement or QA-approved specifications.

## Coverage

- Two plants, three Plant/SMS/Store combinations, eight materials and twelve suppliers.
- Straight-through decisions; rejected → accepted; rejected → accepted with deviation; rejected → rejected → accepted; rejected → deviation → conditional; repeated rejection; accepted → rejected → accepted.
- Zero to three additional sampling rounds. Each resample points to its predecessor receipt and sample, retains material identity and the original locked specification, and starts after its predecessor's disposition.
- Explicit final flags on eligible latest approved samples only. Earlier sequences remain unflagged. Some completed samples intentionally remain non-final so dashboards can demonstrate the difference between disposition and final designation.
- Pending draft, sampling, laboratory, review and on-hold stages. A final flag is never inferred from release state.
- TAT varies with supplier queue, material complexity, location, sampling round, random stage duration and inter-round waiting time. Events use a consistent naive-UTC convention and never occur after the generation anchor.
- Actual stage audit events with simulated store, laboratory and QA usernames; recorded final designation; immutable results for each sequence. Accepted samples pass the locked limits; rejection/deviation samples contain failures.

## Dashboard interpretation

The homepage period selects the original-receipt cohort. Samples, resamples and current outcomes belong to that cohort. Recent pending work is deliberately generated for the latest three days. Completed histories span approximately two years.

The final-disposition donut includes only explicitly final-flagged, approved latest samples with matching terminal dispositions. End-to-end TAT includes only complete approved/dispositioned chains and includes the wait between resampling rounds. Use TAT Report supplier/material grouping to explore the deliberately different timing profiles.

## Replacement and safety

The UI loader replaces operational masters, receipts, samples, results, workflow history and saved evaluation runs in its **active database**; it retains user accounts, groups and configuration. Its confirmation describes the replacement. Generation and replacement commit atomically; errors roll back instead of leaving a partially populated dataset.

Use a dedicated demo database. During this local rebuild, the prior database was retained intact and the local application was switched to a separate persistent demo database. The private previous-connection record is kept locally outside Git, with restricted permissions. Future container deployments obtain these scenarios through either full demo-data action; they do not import this Mac's records automatically.

## Validation

Tests check multiround links, contiguous sequences, final flags only on latest approved samples, changing dispositions, varied lifecycle durations, per-stage actor/timestamp coverage, no future events and rollback of a failed replacement. Full-size PostgreSQL generation is checked separately before activating the new local database.

# MID Lifecycle Calendar (review branch)

## Purpose
The Report → MID Lifecycle screen shows the recorded lifecycle of one to five material identities, as a date-based process graph. It is a new read-only report, not a replacement for MID Calendar, iLog, or the receipt workflow.

## Selection
- Date from/to are inclusive **original sequence-0 material receipt dates**, in the app's MR date convention. Location selects the original receipt's store. The selection query is paginated (8 displayed rows, API cap 50).
- Search MID, receipt/sample number, supplier, material, batch or GRN. Add AND conditions with a field, Contains/Equals, and value. Receipt/sample/batch/status/release-state filters match a member of the family; material, supplier and MID refer to original identity. Multiple conditions may match different members of a family. Status column displays the latest sequence's current inspection status.
- Select up to five distinct MIDs across result pages and searches. Deselect to replace. Backend enforces the five-MID limit as well. Date filter is a selection scope only: after selecting, display all recorded events for the complete family, including resampling after the selected receipt date.

## Calendar graph
- One independent rolling calendar strip per selected MID. Its first event anchors a rolling 7-day window. Short lifecycles use only necessary dates; long histories continue down the **same page** and inactive weeks are labelled/omitted. Empty intervening dates remain visible. No month navigation is required.
- Date is the actual workflow log timestamp interpreted in IST, not receipt date or status-update inference. All 11 recorded workflow stage numbers use the existing stage definitions. Final marking is separately identified as an additional recorded action, not a twelfth workflow stage nor a substitution for result approval.
- One graph node per MID / IST date / stage. Repeated stage occurrences on the same date are grouped into a single node, with the count and the contributing sequence labels. S0 = initial; R1, R2, … = resampling. Colour is redundant with text; palette repeats for many sequences but labels stay unique.
- Directional arrows connect adjacent distinct grouped nodes in order of first recorded occurrence. Within a day they point down; cross-date links route into the reserved gutter; continuation labels connect rolling windows. Grouping avoids loops and overlapping repeated arrows. This is a grouped chronological visualization, not a claim that repeated stages happened only once or that one distinct node is the direct predecessor in every resampling sequence.
- Hover, keyboard focus or tap a node for exact event times, sequence, receipt/sample IDs, locked spec version, supplier/internal batch, recorded actor and actual workflow changes. All repeated occurrences remain available. Unknown or absent timestamps are not invented; only recorded timestamped events appear. Counts per sequence show recorded workflow stage coverage, not inferred completion.
- The backend fetches only selected families and their workflow logs. No new database schema, indexes, partitions, data writes, or business logic.

## Acceptance
1. Verify date/identifier/AND filters, paging, location and one-to-five selection cap.
2. Verify late resamples outside the search range are plotted, one MID remains one MID, exact timestamp/IST date and repeated stages group correctly, final marker distinct from stage approval.
3. Verify tooltips, chronological arrows, date windows, long histories, responsive horizontal calendar scrolling, light/dark themes and keyboard interaction.
4. Preview using synthetic data only. Main and the running database remain unchanged until separately approved.

## Version 2 (compact)
The distinct Report → MID Lifecycle v2 option shares the same search, read-only backend, and grouping semantics as v1. It uses numbered coloured stage symbols with a single stage legend rather than repeating labels. The small S0/Rn badges retain sequence identity, and repeated occurrences retain their count and exact tooltip evidence. Graph arrows follow a serpentine compact layout inside each active day and route to the next date without crossing other MIDs. Version 1 remains available unchanged.

## Disposition quality check (both versions)
- Each recorded disposition node has a small quality-check icon. Green means all displayed quality attributes passed, red means at least one failed, amber means results are incomplete, and grey means no approved result data is available. A grouped node shows the most adverse result across its contributing disposition events; mixed available/missing data is incomplete unless a failure exists. Final-sample marks are not dispositions. A shared, compact quality-check legend above the calendars explains all four icons in both report versions.
- Click the icon to expand the read-only Specification vs Actual table below that calendar week. It uses the compact MID Network-style six-column comparison (Attribute with unit, Min, Aim / Target, Max, Actual, Evaluation) and the same stored evaluations, with column-header filters. The inline table uses the full calendar width, with single-line attribute details where space permits and dense rows; it remains horizontally scrollable for narrow layouts. Only one comparison can be open across the report.
- The initial lifecycle response includes the status only. The comparison is fetched when opened. For repeated/grouped dispositions, select the recorded event, then a sample if needed. Results are tied to the event's receipt, locked specification and sample approval recorded no later than the decision; receipt-level events use all qualifying samples on that receipt. No later resample is substituted, and missing approval evidence is displayed as unavailable rather than inferred from the disposition outcome.
- There are no database schema changes and no changes to the quality or release workflow.

# FAIQMS working guide
Updated 20 December 2026.

The published PDF is available at /docs/FAIQMS-Working-Guide.pdf. Content definitions are shared with the in-app documentation.

## Create and identify the receipt

1. Open Receipts and select + New Receipt. Choose Plant, SMS and Store in that order.
2. Select material and supplier. Verify receipt date, batch references, quantity and UOM.
3. Select Create Receipt. The specification effective on the receipt transaction date is locked to the receipt.
4. Open the Batch Quality Record. Check the material identity, sampling sequence, specification version and BLOCKED release state.

![Current Create Incoming Receipt form. Demonstration view; no receipt was created for this guide.](../frontend/public/docs/user-new-receipt.png)

## Submit, create and collect the sample

1. Select Submit for Sampling. The receipt moves from DRAFT to PENDING_SAMPLING.
2. Select Create Sample. A laboratory sample number is allocated and the receipt moves to SAMPLING_IN_PROGRESS.
3. Select Mark Sample Collected, Send to Laboratory, Receive at Laboratory, then Start Testing in order.
4. Use the current sample shown on the record. Buttons are available only for the applicable stage and your permissions; never skip a step through another interface.

![Submitted example FA-RCV-20261219-089685 shows Create Sample. The screenshot was captured without creating a sample.](../frontend/public/docs/user-create-sample.png)

## Enter and submit laboratory results

1. Select Open Laboratory Workbench when the sample is in TESTING. Check the sample number and locked specification.
2. Enter numeric values or configured categorical values for each required attribute. Review PASS, FAIL and PENDING evaluations.
3. Use Save Draft to retain work while testing. Resolve all missing mandatory results before selecting Submit Results.
4. Submission moves the sample to RESULTS_SUBMITTED and the receipt to RESULTS_AVAILABLE. Submitted results are locked; do not overwrite a failed result.

![Current Laboratory workbench on testing example FA-RCV-20261219-92686. No results were changed.](../frontend/public/docs/user-laboratory.png)

## Approve results and record disposition

1. After laboratory submission, an authorised reviewer selects Approve Lab Results. The sample becomes RESULTS_APPROVED and the receipt becomes UNDER_REVIEW.
2. Review Specification vs Actual and the disposition remarks. All mandatory approved quality results must be complete.
3. Use Accept Batch only when there are no approved failures. Use Accept with Deviation or Reject for an off-spec batch, with mandatory remarks.
4. Accepted, deviation-accepted and conditionally accepted decisions set RELEASED. Rejection sets REJECTED. Review the saved decision and audit trail.

![Review example FA-RCV-20261219-081286 has approved results and normal acceptance available. No decision was saved.](../frontend/public/docs/user-disposition.png)

## Classify deviation or conditional acceptance

1. For an off-spec batch under review, enter the deviation justification in Disposition remarks, then select Accept with Deviation.
2. Leave Applicable only for grade blank to save ACCEPTED_WITH_DEVIATION.
3. Enter a permitted grade, such as Grade X, to save CONDITIONALLY_ACCEPTED. The original remarks and grade restriction are stored separately.
4. Confirm the displayed classification only after review. Both outcomes release the batch; the grade condition is recorded for reference and is not automatically enforced during downstream material use.

![Illustrative preview of the current deviation popup. Grade X and remarks are training text; no transaction or decision was saved.](../frontend/public/docs/user-deviation-classification.png)

## Mark the eligible sample as final

1. Recommended sequence: complete the quality disposition, then confirm that no more samples or resamples are needed for this material identity.
2. On the latest sampling receipt, select its latest sample by sample time and ID. It must have RESULTS_APPROVED.
3. Select Mark sample as final. The backend permits only one final designation across the material identity and stores the user and timestamp.
4. Final marking alone does not release the batch. The backend allows it after sample approval even before disposition; do not mistake that flag for Quality acceptance.

![The final-mark button is separate from disposition. This approved review-stage example was not marked final during documentation capture.](../frontend/public/docs/user-mark-final.png)

## Verify final designation and manage resampling

1. Verify the Final sample marked panel and the marked-by / marked-at information. Check release state independently.
2. A final designation prevents all further sample creation and resampling for the material identity, not just the current receipt. There is no routine unmark action in the current UI.
3. Before final marking, eligible resampling requires an initial sample, a completed matching disposition on the latest receipt, and enabled resampling configuration. ON_HOLD cannot resample.
4. Create Resample retains the material identity and applicable specification, increments the sequence and starts a new workflow with fresh results. Earlier results and audit events remain unchanged.

![Existing completed example FA-RCV-20261218-013510 shows Final sample marked, Released and Results Approved.](../frontend/public/docs/user-final-marked.png)

## Receipt statuses

| Status | Meaning | Action | Release |
| --- | --- | --- | --- |
| DRAFT | Receipt created; not submitted for sampling. | Submit for Sampling | BLOCKED |
| PENDING_SAMPLING | Receipt submitted; sample creation is next. | Create Sample | BLOCKED |
| SAMPLING_IN_PROGRESS | Sample created or collected; sampling activities are in progress. | Mark Sample Collected / Send to Laboratory | BLOCKED |
| SAMPLE_SENT_TO_LAB | Sample dispatched; laboratory receipt is pending. | Receive at Laboratory | BLOCKED |
| LAB_IN_PROGRESS | Sample received at the laboratory or testing is underway. | Start Testing / Open Laboratory Workbench | BLOCKED |
| RESULTS_AVAILABLE | Laboratory results submitted and locked, awaiting approval. | Approve Lab Results | BLOCKED |
| UNDER_REVIEW | Sample results approved; Quality must record the batch decision. | Review results and record disposition | BLOCKED |
| ACCEPTED | Mandatory approved results are complete and no approved result fails. | Released; mark the latest approved sample final when sampling is complete | RELEASED |
| ACCEPTED_WITH_DEVIATION | An authorised exception accepts an off-spec batch. Remarks are required; grade restriction is blank. | Released with the recorded deviation justification | RELEASED |
| CONDITIONALLY_ACCEPTED | Acceptance subject to a recorded grade restriction. In the deviation popup, enter Applicable only for grade. | Released subject to the documented usage condition | RELEASED |
| REJECTED | Off-spec batch rejected with mandatory remarks. | Do not use; resampling is possible only if eligible and not final | REJECTED |
| ON_HOLD | Decision held with a reason; use and resampling are not allowed. Backend supports this state; the current batch screen does not expose a Hold button. | Escalate to the authorised Quality workflow; do not bypass the hold | BLOCKED |

## Sample statuses

| Status | Meaning | Next action |
| --- | --- | --- |
| CREATED | Sample registered; collection is pending. | Mark Sample Collected |
| COLLECTED | Physical collection recorded. | Send to Laboratory |
| SENT_TO_LAB | Dispatch recorded. | Receive at Laboratory |
| RECEIVED_AT_LAB | Laboratory receipt recorded. | Start Testing |
| TESTING | Result entry and draft saving allowed. | Save Draft, then Submit Results |
| RESULTS_SUBMITTED | Submitted results locked for review. | Approve Lab Results |
| RESULTS_APPROVED | Approved analytical results; batch disposition is a separate action. | Quality disposition; optionally mark the eligible latest sample final |

## Release states

| State | Meaning |
| --- | --- |
| BLOCKED | Material is unavailable for use while workflow or review is incomplete, or the batch is on hold. |
| RELEASED | Set by Accepted, Accepted with Deviation, or Conditionally Accepted. No separate release button is required. |
| REJECTED | Set by a rejected quality disposition. Material is unavailable for use. |

## Results and final flag

| Dimension | Meaning |
| --- | --- |
| PASS / FAIL / PENDING | Attribute evaluation against the receipt's locked specification. A FAIL is analytical evidence, not a batch disposition. |
| DRAFT / SUBMITTED / APPROVED | Result record workflow. Draft values can be saved during TESTING; submitted and approved values are locked. |
| is_final = true | Independent sample flag with finalized_by and finalized_at. Locks further sampling for the entire material identity; does not change release state. |

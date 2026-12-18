CREATE OR REPLACE VIEW faiqm_reporting.sample_results WITH (security_barrier=true) AS
SELECT s.id AS sample_id, s.sample_no, s.parent_sample_id, s.sample_type, s.sample_status,
 s.is_final, s.finalized_at, s.finalized_by, s.sample_datetime,
 s.sampling_location, s.sampling_method, s.remarks AS sample_remarks,
 r.id AS receipt_id, r.receipt_no, r.receipt_datetime, r.material_identity,
 r.resample_sequence, r.resample_of_id, (r.resample_sequence>0) AS is_resample,
 r.supplier_batch_no, r.internal_batch_no, r.grn_no, r.po_no, r.vehicle_no,
 r.quantity, r.uom AS receipt_unit, r.inspection_status, r.release_state,
 r.plant_code, r.sms_code, r.store_code,
 m.material_code, m.material_name, p.supplier_code, p.supplier_name,
 sp.version AS specification_version, sp.effective_from, sp.effective_to,
 a.attribute_code, a.attribute_name, a.data_type, a.uom AS result_unit,
 sa.mandatory, sa.lsl, sa.aim_value, sa.usl, sa.target_value,
 tr.id AS result_id, tr.numeric_result, tr.text_result, tr.evaluation_status,
 tr.result_status, tr.entered_at AS result_entered_at,
 d.disposition, d.decided_at AS disposition_at, d.reason_text AS disposition_reason,
 EXTRACT(EPOCH FROM (d.decided_at-r.receipt_datetime))/3600 AS receipt_tat_hours,
 audit.sample_created_at, audit.collected_at, audit.sent_to_lab_at,
 audit.received_at_lab_at, audit.testing_started_at, audit.results_saved_at,
 audit.results_submitted_at, audit.results_approved_at,
 actor.username AS disposition_username, actor.display_name AS disposition_user,
 EXTRACT(EPOCH FROM (audit.results_approved_at-audit.testing_started_at))/3600 AS testing_to_approval_hours
FROM public.samples s
JOIN public.receipts r ON r.id=s.receipt_id
JOIN public.materials m ON m.id=r.material_id
JOIN public.suppliers p ON p.id=r.supplier_id
JOIN public.specifications sp ON sp.id=r.specification_id
LEFT JOIN public.specification_attributes sa ON sa.specification_id=sp.id
LEFT JOIN public.quality_attributes a ON a.id=sa.attribute_id
LEFT JOIN public.test_results tr ON tr.sample_id=s.id AND tr.specification_attribute_id=sa.id
LEFT JOIN LATERAL (SELECT disposition,decided_at,reason_text FROM public.quality_dispositions WHERE receipt_id=r.id ORDER BY decided_at DESC,id DESC LIMIT 1) d ON true
LEFT JOIN LATERAL (SELECT
 MIN(changed_at) FILTER (WHERE stage=3) AS sample_created_at,
 MIN(changed_at) FILTER (WHERE stage=4) AS collected_at,
 MIN(changed_at) FILTER (WHERE stage=5) AS sent_to_lab_at,
 MIN(changed_at) FILTER (WHERE stage=6) AS received_at_lab_at,
 MIN(changed_at) FILTER (WHERE stage=7) AS testing_started_at,
 MAX(changed_at) FILTER (WHERE stage=8) AS results_saved_at,
 MIN(changed_at) FILTER (WHERE stage=9) AS results_submitted_at,
 MIN(changed_at) FILTER (WHERE stage=10) AS results_approved_at
 FROM public.receipt_workflow_log WHERE sample_id=s.id) audit ON true
LEFT JOIN LATERAL (SELECT username,display_name FROM public.receipt_workflow_log WHERE receipt_id=r.id AND stage=11 ORDER BY changed_at DESC,id DESC LIMIT 1) actor ON true

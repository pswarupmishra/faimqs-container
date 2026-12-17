-- OPTIONAL PostgreSQL tuning candidates. Review EXPLAIN (ANALYZE, BUFFERS)
-- on representative data first. Execute individually with auto-commit enabled.
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_sqi_receipts_supplier_date
ON receipts (supplier_id, receipt_datetime, material_id, specification_id);
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_sqi_samples_receipt_time
ON samples (receipt_id, sample_datetime, id);
CREATE INDEX CONCURRENTLY IF NOT EXISTS ix_sqi_approved_numeric_results
ON test_results (sample_id, specification_attribute_id)
WHERE result_status = 'APPROVED' AND numeric_result IS NOT NULL;

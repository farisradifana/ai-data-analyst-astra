-- Remove the inflated November 2026 loads (decision 2026-11-29, approved by the user).
--
-- Two runs loaded source files that carry about 75 times the normal daily volume:
--   345aa8fe-878c-4c70-aa1c-46f5dade5836  SCHEDULED 2026-11-22  30 files <table>_20261119/20/21.csv
--   ea088f44-d6ff-443e-9555-82cf926426b8  MANUAL    2026-11-28  10 files <table>_202611.csv
--
-- This migration:
--   1. deletes every data row those runs loaded, EXCEPT
--      - the 3 products from products_202611.csv (master data), and
--      - the rows from the base files (<table>.csv, pre-November history) that were in quarantine and
--        graduated in ea088f44 because those products arrived. quarantine_archive keeps no raw row, so
--        these rows could not be put back in quarantine; their parents (the 3 products) stay too;
--   2. deletes the quarantine rows and archive rows that came from those 40 files;
--   3. removes the 40 files from dataset.source_file, so corrected files with the same names can load;
--   4. keeps etl_run, etl_run_file and dq_check_result as history and adds a note on both runs.
-- The source files are moved out of raw-data/ by hand (see docs/21-change-log.md).
-- On a database without these runs every statement is a no-op.

BEGIN;

CREATE TEMP TABLE nov_run ON COMMIT DROP AS
SELECT run_id FROM dataset.etl_run
WHERE run_id IN ('345aa8fe-878c-4c70-aa1c-46f5dade5836', 'ea088f44-d6ff-443e-9555-82cf926426b8');

CREATE TEMP TABLE nov_file ON COMMIT DROP AS
SELECT DISTINCT table_name, file_name FROM dataset.etl_run_file WHERE run_id IN (SELECT run_id FROM nov_run);

-- Base-file rows that graduated in these runs: kept.
CREATE TEMP TABLE keep_key ON COMMIT DROP AS
SELECT table_name, record_key FROM dataset.quarantine_archive a
WHERE a.resolved_run_id IN (SELECT run_id FROM nov_run)
  AND a.resolution = 'GRADUATED'
  AND NOT EXISTS (SELECT 1 FROM nov_file f WHERE f.table_name = a.table_name AND f.file_name = a.source_file);

-- 1. Data rows, children before parents.
DELETE FROM dataset.sales_transactions t WHERE etl_run_id IN (SELECT run_id FROM nov_run)
  AND NOT EXISTS (SELECT 1 FROM keep_key k WHERE k.table_name = 'sales_transactions' AND k.record_key = t.transaction_id);
DELETE FROM dataset.service_orders t WHERE etl_run_id IN (SELECT run_id FROM nov_run)
  AND NOT EXISTS (SELECT 1 FROM keep_key k WHERE k.table_name = 'service_orders' AND k.record_key = t.service_order_id);
DELETE FROM dataset.procurement t WHERE etl_run_id IN (SELECT run_id FROM nov_run)
  AND NOT EXISTS (SELECT 1 FROM keep_key k WHERE k.table_name = 'procurement' AND k.record_key = t.procurement_id);
DELETE FROM dataset.inventory t WHERE etl_run_id IN (SELECT run_id FROM nov_run)
  AND NOT EXISTS (SELECT 1 FROM keep_key k WHERE k.table_name = 'inventory' AND k.record_key = t.inventory_id);
DELETE FROM dataset.attendance t WHERE etl_run_id IN (SELECT run_id FROM nov_run)
  AND NOT EXISTS (SELECT 1 FROM keep_key k WHERE k.table_name = 'attendance' AND k.record_key = t.attendance_id);
DELETE FROM dataset.expenses t WHERE etl_run_id IN (SELECT run_id FROM nov_run)
  AND NOT EXISTS (SELECT 1 FROM keep_key k WHERE k.table_name = 'expenses' AND k.record_key = t.expense_id);
-- Masters: customers, employees and suppliers loaded no rows in these runs; products are kept.

-- 2. Quarantine and archive rows from the 40 files.
DELETE FROM dataset.quarantine_record q
WHERE EXISTS (SELECT 1 FROM nov_file f WHERE f.table_name = q.table_name AND f.file_name = q.source_file);
DELETE FROM dataset.quarantine_archive a
WHERE EXISTS (SELECT 1 FROM nov_file f WHERE f.table_name = a.table_name AND f.file_name = a.source_file);

-- 3. File registration.
DELETE FROM dataset.source_file s
WHERE EXISTS (SELECT 1 FROM nov_file f WHERE f.table_name = s.table_name AND f.file_name = s.file_name);

-- 4. History note.
UPDATE dataset.etl_run
SET notes = left(coalesce(notes || ' | ', '') || 'Loaded rows removed 2026-11-29 (migration 20261129090000): '
                 || 'inflated November source files. Kept: 3 products and the base-file rows that graduated.', 2000)
WHERE run_id IN (SELECT run_id FROM nov_run);

-- Checks: nothing from these files is left, and the kept rows are exactly the expected ones.
DO $$
DECLARE n bigint;
BEGIN
  SELECT (SELECT count(*) FROM dataset.sales_transactions WHERE etl_run_id IN (SELECT run_id FROM nov_run))
       + (SELECT count(*) FROM dataset.service_orders WHERE etl_run_id IN (SELECT run_id FROM nov_run))
       + (SELECT count(*) FROM dataset.procurement WHERE etl_run_id IN (SELECT run_id FROM nov_run))
       + (SELECT count(*) FROM dataset.inventory WHERE etl_run_id IN (SELECT run_id FROM nov_run))
       + (SELECT count(*) FROM dataset.attendance WHERE etl_run_id IN (SELECT run_id FROM nov_run))
       + (SELECT count(*) FROM dataset.expenses WHERE etl_run_id IN (SELECT run_id FROM nov_run))
    INTO n;
  IF n <> (SELECT count(*) FROM keep_key) THEN
    RAISE EXCEPTION 'kept rows % do not match the graduated base-file rows %', n, (SELECT count(*) FROM keep_key);
  END IF;
  IF EXISTS (SELECT 1 FROM dataset.sales_transactions WHERE etl_run_id IN (SELECT run_id FROM nov_run)
             AND transaction_date >= DATE '2026-11-01') THEN
    RAISE EXCEPTION 'November sales from the removed runs are still present';
  END IF;
END $$;

COMMIT;

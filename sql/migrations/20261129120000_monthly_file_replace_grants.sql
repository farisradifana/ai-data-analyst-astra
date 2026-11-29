-- Monthly files replace their month (decision 2026-11-29, owner request).
--
-- raw-data/<table>_YYYYMM.csv for a transaction table may grow during the month. When its checksum changes
-- after it was loaded, the ETL (src/astra_etl/load.py, replace_month) in one transaction:
--   1. deletes the rows of that table dated in that month,
--   2. deletes the open quarantine rows of that file,
--   3. loads the new version and updates the file's checksum in dataset.source_file.
-- For that, astra_analyst gets DELETE on the 6 transaction tables only (not on masters, audit or archive
-- tables) and UPDATE on dataset.source_file. Row policies are `true`, like the existing analyst policies:
-- the role is the single-tenant ETL writer; the ETL code limits each DELETE to one table and one month.
-- astra_reporting is unchanged (read-only).

BEGIN;

DO $$
DECLARE
  t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['sales_transactions', 'service_orders', 'procurement', 'inventory', 'expenses',
                           'attendance'] LOOP
    EXECUTE format('GRANT DELETE ON dataset.%I TO astra_analyst', t);
    EXECUTE format('DROP POLICY IF EXISTS analyst_delete ON dataset.%I', t);
    EXECUTE format('CREATE POLICY analyst_delete ON dataset.%I FOR DELETE TO astra_analyst USING (true)', t);
  END LOOP;
END
$$;

GRANT UPDATE (file_sha256, rows_read, run_id, ingested_at) ON dataset.source_file TO astra_analyst;
DROP POLICY IF EXISTS analyst_update ON dataset.source_file;
CREATE POLICY analyst_update ON dataset.source_file FOR UPDATE TO astra_analyst USING (true) WITH CHECK (true);

COMMIT;

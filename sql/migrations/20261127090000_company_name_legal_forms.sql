-- Company names: Indonesian legal-entity forms keep their standard spelling.
--
-- The ETL used Title Case for every name, so 'PT PRIMA SAPUTRA INDONESIA' was loaded as
-- 'Pt Prima Saputra Indonesia'. From 2026-11-27 the ETL cleaner astra_etl.clean.company_name()
-- writes 'PT Prima Saputra Indonesia' (PT, CV, UD, PD in capitals; Tbk as 'Tbk').
-- This migration applies the same rule to rows already loaded, so new and old rows match
-- (the ETL compares a re-sent key with the loaded row; different values would be quarantined
-- as DUPLICATE_PRIMARY_KEY).
--
-- Columns: dataset.suppliers.supplier_name, dataset.expenses.vendor_name.
-- Data-only change (UPDATE of existing rows). No schema, grant or RLS change.
-- Idempotent: a second run updates 0 rows.
-- Approved by the owner on 2026-11-27 (request: fix supplier names on the existing database).

BEGIN;

UPDATE dataset.suppliers AS s
SET supplier_name = f.fixed
FROM (
  SELECT supplier_id,
         (SELECT string_agg(CASE upper(rtrim(w, '.'))
                              WHEN 'PT' THEN 'PT' WHEN 'CV' THEN 'CV' WHEN 'UD' THEN 'UD'
                              WHEN 'PD' THEN 'PD' WHEN 'TBK' THEN 'Tbk' ELSE w END, ' ' ORDER BY i)
          FROM unnest(string_to_array(supplier_name, ' ')) WITH ORDINALITY AS u(w, i)) AS fixed
  FROM dataset.suppliers
) AS f
WHERE s.supplier_id = f.supplier_id
  AND s.supplier_name IS DISTINCT FROM f.fixed;

UPDATE dataset.expenses AS e
SET vendor_name = f.fixed
FROM (
  SELECT expense_id,
         (SELECT string_agg(CASE upper(rtrim(w, '.'))
                              WHEN 'PT' THEN 'PT' WHEN 'CV' THEN 'CV' WHEN 'UD' THEN 'UD'
                              WHEN 'PD' THEN 'PD' WHEN 'TBK' THEN 'Tbk' ELSE w END, ' ' ORDER BY i)
          FROM unnest(string_to_array(vendor_name, ' ')) WITH ORDINALITY AS u(w, i)) AS fixed
  FROM dataset.expenses
) AS f
WHERE e.expense_id = f.expense_id
  AND e.vendor_name IS DISTINCT FROM f.fixed;

COMMIT;

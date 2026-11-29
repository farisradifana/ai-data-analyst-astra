-- Master files update rows by key (decision 2026-11-29, owner request).
--
-- A new or changed file of customers, employees, suppliers or products no longer quarantines a row whose key
-- is already loaded with other values (DUPLICATE_PRIMARY_KEY). The ETL (src/astra_etl/load.py, _update_rows)
-- UPDATEs that row by its primary key in the run's one transaction. Master rows are never deleted, because
-- the transaction tables point at them.
-- For that, astra_analyst gets UPDATE on the non-key columns of the 4 master tables, plus etl_run_id,
-- source_row_number and loaded_at (lineage). The primary key columns stay read-only. Row policies are `true`,
-- like the existing analyst policies: the role is the single-tenant ETL writer.
-- No DELETE on masters. astra_reporting is unchanged (read-only).

BEGIN;

GRANT UPDATE (customer_name, customer_type, email, phone, city, registration_date, customer_status,
              etl_run_id, source_row_number, loaded_at) ON dataset.customers TO astra_analyst;
GRANT UPDATE (employee_name, email, department, job_title, branch, hire_date, employment_status, monthly_salary,
              manager_id, etl_run_id, source_row_number, loaded_at) ON dataset.employees TO astra_analyst;
GRANT UPDATE (supplier_name, contact_name, email, phone, city, payment_terms, supplier_status,
              etl_run_id, source_row_number, loaded_at) ON dataset.suppliers TO astra_analyst;
GRANT UPDATE (product_name, product_category, unit_of_measure, list_price, standard_cost, is_active,
              etl_run_id, source_row_number, loaded_at) ON dataset.products TO astra_analyst;

DO $$
DECLARE
  t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['customers', 'employees', 'suppliers', 'products'] LOOP
    EXECUTE format('DROP POLICY IF EXISTS analyst_update ON dataset.%I', t);
    EXECUTE format('CREATE POLICY analyst_update ON dataset.%I FOR UPDATE TO astra_analyst '
                   'USING (true) WITH CHECK (true)', t);
  END LOOP;
END
$$;

COMMIT;

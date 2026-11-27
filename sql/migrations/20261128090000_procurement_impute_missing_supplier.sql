-- Procurement rows loaded without a supplier get the most-used PT supplier of the same product.
--
-- 23 rows in dataset.procurement were loaded with supplier_id NULL: raw-data/procurement.csv has
-- an empty supplier_id on those rows, and no other data names the supplier (each product is
-- bought from about 7 suppliers). At the owner's request (2026-11-28) each row gets an imputed
-- supplier instead of a blank, chosen on 2026-11-28 by this rule:
--   among suppliers whose name starts with 'PT ', the one that supplied the same product_id in
--   the most other procurement rows; a tie goes to the lowest supplier_id.
-- 21 of the 23 picks are ties of 1 row each, so they are estimates, not source data.
--
-- The pairs are fixed below, so the change is auditable. To revert, set supplier_id back to NULL
-- for these procurement_id values.
-- Data-only change: no schema, grant or RLS change. Idempotent: only rows whose supplier_id is
-- still NULL are updated; a second run changes 0 rows.

BEGIN;

UPDATE dataset.procurement AS pr
SET supplier_id = v.supplier_id
FROM (VALUES
  ('PO0002577', 'SUP0046'), ('PO0003080', 'SUP0058'), ('PO0007422', 'SUP1365'),
  ('PO0008703', 'SUP0064'), ('PO0009398', 'SUP0223'), ('PO0010231', 'SUP0017'),
  ('PO0011911', 'SUP0328'), ('PO0012562', 'SUP0140'), ('PO0014036', 'SUP0213'),
  ('PO0017948', 'SUP0718'), ('PO0018542', 'SUP0292'), ('PO0018701', 'SUP0180'),
  ('PO0018953', 'SUP0411'), ('PO0019698', 'SUP0014'), ('PO0020258', 'SUP0249'),
  ('PO0020384', 'SUP0417'), ('PO0020744', 'SUP0028'), ('PO0021951', 'SUP0186'),
  ('PO0022780', 'SUP0218'), ('PO0027802', 'SUP0049'), ('PO0029320', 'SUP0587'),
  ('PO0029606', 'SUP0498'), ('PO0029718', 'SUP0544')
) AS v (procurement_id, supplier_id)
WHERE pr.procurement_id = v.procurement_id
  AND pr.supplier_id IS NULL;

COMMIT;

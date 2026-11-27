# ETL run summary (dry-run)

Generated: 2026-11-27T17:41:27+00:00  
Run id: n/a (dry run)

New files are read once. Quarantine rows are rechecked on every run.

| Table | New files | Read | Loaded | Quarantined | Duplicate | Rechecked | Graduated | In quarantine after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| customers | 0 | 0 | 0 | 0 | 0 | 6,000 | 0 | 6,000 |
| employees | 0 | 0 | 0 | 0 | 0 | 1,500 | 0 | 1,500 |
| suppliers | 0 | 0 | 0 | 0 | 0 | 900 | 0 | 900 |
| products | 0 | 0 | 0 | 0 | 0 | 3,069 | 0 | 3,069 |
| sales_transactions | 0 | 0 | 0 | 0 | 0 | 4,867 | 0 | 4,867 |
| service_orders | 0 | 0 | 0 | 0 | 0 | 477 | 0 | 477 |
| procurement | 0 | 0 | 0 | 0 | 0 | 776 | 0 | 776 |
| inventory | 0 | 0 | 0 | 0 | 0 | 952 | 0 | 952 |
| expenses | 0 | 0 | 0 | 0 | 0 | 165 | 0 | 165 |
| attendance | 0 | 0 | 0 | 0 | 0 | 195 | 0 | 195 |
| **TOTAL** | | **0** | **0** | **0** | **0** | **18,901** | **0** | **18,901** |

Rules of the rows in quarantine after the run:

- customers: DUPLICATE_PRIMARY_KEY 6000
- employees: DUPLICATE_PRIMARY_KEY 1500
- suppliers: DUPLICATE_PRIMARY_KEY 900
- products: CATEGORY_VALUE_INVALID 3000, NEGATIVE_AMOUNT 32, REQUIRED_FIELD_MISSING 37
- sales_transactions: NUMERIC_VALUE_INVALID 348, ORPHAN_KEY_NOT_IN_SOURCE 917, ORPHAN_PARENT_QUARANTINED 3589, REQUIRED_FIELD_MISSING 13
- service_orders: ORPHAN_KEY_NOT_IN_SOURCE 168, ORPHAN_PARENT_QUARANTINED 309
- procurement: ORPHAN_KEY_NOT_IN_SOURCE 245, ORPHAN_PARENT_QUARANTINED 531
- inventory: NUMERIC_VALUE_INVALID 81, ORPHAN_PARENT_QUARANTINED 762, REQUIRED_FIELD_MISSING 109
- expenses: NEGATIVE_AMOUNT 47, REQUIRED_FIELD_MISSING 118
- attendance: ORPHAN_KEY_NOT_IN_SOURCE 118, REQUIRED_FIELD_MISSING 77

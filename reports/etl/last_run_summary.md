# ETL run summary (dry-run)

Generated: 2026-11-21T01:40:11+00:00  
Run id: n/a (dry run)

New files are read once. Quarantine rows are rechecked on every run.

| Table | New files | Read | Loaded | Quarantined | Duplicate | Rechecked | Graduated | In quarantine after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| customers | 3 | 6,030 | 0 | 6,000 | 30 | 0 | 0 | 6,000 |
| employees | 3 | 1,512 | 0 | 1,500 | 12 | 0 | 0 | 1,500 |
| suppliers | 3 | 909 | 0 | 900 | 9 | 0 | 0 | 900 |
| products | 3 | 3,015 | 0 | 3,000 | 15 | 69 | 0 | 3,069 |
| sales_transactions | 3 | 45,075 | 44,129 | 871 | 75 | 3,996 | 0 | 4,867 |
| service_orders | 3 | 4,512 | 4,410 | 90 | 12 | 387 | 0 | 477 |
| procurement | 3 | 7,524 | 7,323 | 177 | 24 | 599 | 0 | 776 |
| inventory | 3 | 18,030 | 17,641 | 359 | 30 | 593 | 0 | 952 |
| expenses | 3 | 6,015 | 5,955 | 45 | 15 | 120 | 0 | 165 |
| attendance | 3 | 9,015 | 8,955 | 45 | 15 | 150 | 0 | 195 |
| **TOTAL** | | **101,637** | **88,413** | **12,987** | **237** | **5,914** | **0** | **18,901** |

Rules of the rows in quarantine after the run:

- customers: DUPLICATE_PRIMARY_KEY 6000, EXACT_DUPLICATE_ROW 30
- employees: DUPLICATE_PRIMARY_KEY 1500, EXACT_DUPLICATE_ROW 12
- suppliers: DUPLICATE_PRIMARY_KEY 900, EXACT_DUPLICATE_ROW 9
- products: CATEGORY_VALUE_INVALID 3000, EXACT_DUPLICATE_ROW 15, NEGATIVE_AMOUNT 32, REQUIRED_FIELD_MISSING 37
- sales_transactions: EXACT_DUPLICATE_ROW 75, NUMERIC_VALUE_INVALID 348, ORPHAN_KEY_NOT_IN_SOURCE 917, ORPHAN_PARENT_QUARANTINED 3589, REQUIRED_FIELD_MISSING 13
- service_orders: EXACT_DUPLICATE_ROW 12, ORPHAN_KEY_NOT_IN_SOURCE 168, ORPHAN_PARENT_QUARANTINED 309
- procurement: EXACT_DUPLICATE_ROW 24, ORPHAN_KEY_NOT_IN_SOURCE 245, ORPHAN_PARENT_QUARANTINED 531
- inventory: EXACT_DUPLICATE_ROW 30, NUMERIC_VALUE_INVALID 81, ORPHAN_PARENT_QUARANTINED 762, REQUIRED_FIELD_MISSING 109
- expenses: EXACT_DUPLICATE_ROW 15, NEGATIVE_AMOUNT 47, REQUIRED_FIELD_MISSING 118
- attendance: EXACT_DUPLICATE_ROW 15, ORPHAN_KEY_NOT_IN_SOURCE 118, REQUIRED_FIELD_MISSING 77

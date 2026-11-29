# ETL run summary (dry-run)

Generated: 2026-11-29T01:31:11+00:00  
Run id: n/a (dry run)

New files are read once. Quarantine rows are rechecked on every run.

| Table | New files | Read | Loaded | Quarantined | Duplicate | Rechecked | Graduated | In quarantine after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| customers | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| employees | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| suppliers | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| products | 0 | 0 | 0 | 0 | 0 | 69 | 0 | 69 |
| sales_transactions | 0 | 0 | 0 | 0 | 0 | 3,951 | 0 | 3,951 |
| service_orders | 0 | 0 | 0 | 0 | 0 | 380 | 0 | 380 |
| procurement | 0 | 0 | 0 | 0 | 0 | 588 | 0 | 588 |
| inventory | 0 | 0 | 0 | 0 | 0 | 584 | 0 | 584 |
| expenses | 0 | 0 | 0 | 0 | 0 | 123 | 0 | 123 |
| attendance | 0 | 0 | 0 | 0 | 0 | 157 | 0 | 157 |
| **TOTAL** | | **0** | **0** | **0** | **0** | **5,852** | **0** | **5,852** |

Rules of the rows in quarantine after the run:

- products: NEGATIVE_AMOUNT 32, REQUIRED_FIELD_MISSING 37
- sales_transactions: NUMERIC_VALUE_INVALID 305, ORPHAN_KEY_NOT_IN_SOURCE 765, ORPHAN_PARENT_QUARANTINED 2881
- service_orders: ORPHAN_KEY_NOT_IN_SOURCE 139, ORPHAN_PARENT_QUARANTINED 241
- procurement: ORPHAN_KEY_NOT_IN_SOURCE 194, ORPHAN_PARENT_QUARANTINED 394
- inventory: NUMERIC_VALUE_INVALID 38, ORPHAN_PARENT_QUARANTINED 483, REQUIRED_FIELD_MISSING 63
- expenses: NEGATIVE_AMOUNT 49, REQUIRED_FIELD_MISSING 74
- attendance: ORPHAN_KEY_NOT_IN_SOURCE 77, REQUIRED_FIELD_MISSING 80

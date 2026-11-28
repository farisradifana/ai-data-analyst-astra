# ETL run summary (load)

Generated: 2026-11-28T18:01:58+00:00  
Run id: 81beb88d-1902-498b-a27b-9451b015cdb3

New files are read once. Quarantine rows are rechecked on every run.

| Table | New files | Read | Loaded | Quarantined | Duplicate | Rechecked | Graduated | In quarantine after |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| customers | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| employees | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| suppliers | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| products | 0 | 0 | 0 | 0 | 0 | 69 | 0 | 69 |
| sales_transactions | 1 | 4,212 | 4,144 | 68 | 0 | 3,876 | 0 | 3,944 |
| service_orders | 1 | 339 | 334 | 5 | 0 | 375 | 0 | 380 |
| procurement | 1 | 536 | 526 | 10 | 0 | 578 | 0 | 588 |
| inventory | 1 | 681 | 666 | 15 | 0 | 569 | 0 | 584 |
| expenses | 1 | 465 | 462 | 3 | 0 | 120 | 0 | 123 |
| attendance | 1 | 1,490 | 1,483 | 7 | 0 | 150 | 0 | 157 |
| **TOTAL** | | **7,723** | **7,615** | **108** | **0** | **5,737** | **0** | **5,845** |

Rules of the rows in quarantine after the run:

- products: NEGATIVE_AMOUNT 32, REQUIRED_FIELD_MISSING 37
- sales_transactions: NUMERIC_VALUE_INVALID 304, ORPHAN_KEY_NOT_IN_SOURCE 765, ORPHAN_PARENT_QUARANTINED 2875
- service_orders: ORPHAN_KEY_NOT_IN_SOURCE 139, ORPHAN_PARENT_QUARANTINED 241
- procurement: ORPHAN_KEY_NOT_IN_SOURCE 194, ORPHAN_PARENT_QUARANTINED 394
- inventory: NUMERIC_VALUE_INVALID 38, ORPHAN_PARENT_QUARANTINED 483, REQUIRED_FIELD_MISSING 63
- expenses: NEGATIVE_AMOUNT 49, REQUIRED_FIELD_MISSING 74
- attendance: ORPHAN_KEY_NOT_IN_SOURCE 77, REQUIRED_FIELD_MISSING 80

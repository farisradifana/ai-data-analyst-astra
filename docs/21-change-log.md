# 21 — Change log

Last checked: 2026-12-01

Built from `git log` (date, short hash, subject). Newest first. Dates are commit dates.

## 2026-12-01

- `repair_month.py --append-day` added 29 and 30 Nov to the 6 `_202611` files (320 sales, 34 service,
  37 procurement, 49 inventory, 100 attendance, 32 expense rows). Run 3cd63343 replaced November (4,694 sales).
- `scripts/impute_quarantine.py` (owner request: fill blanks with close values, fix bad values): 1,861 edits
  on 1,855 open quarantine rows, logged in `dataset.quarantine_edit` with reason "estimate (impute_quarantine)".
  Examples: `two` -> 2, `-1` -> 1, list price from standard cost x category ratio, missing amounts and stock
  from medians or the nearest snapshot, placeholder keys (`EMP99999`, `PRD99999`, `CUS999999`, `SUP9999`) from
  the closest price, the most-used supplier or buyer, or a stable pick within the branch. Run a2dfaf16 loaded
  5,856 rows. 3 duplicate-key products dropped (a different product is loaded under the id). Open quarantine 0.
  These values are estimates. 2025 references in doc 34 and `REFERENCE_2025` recomputed.

## 2026-12-01

- Telegram bot stopped answering after 29 Nov 21:11: the bridge reached its 24 h limit normally, but cmd.exe then
  exited 2 because `astra.cmd` had been edited while it ran (cmd reads a running batch file by byte position).
  The supervisor treats 2 as a configuration error and did not restart it. `scripts/background.ps1` now treats
  exit 2 as fatal only within 2 minutes of the start. Background services restarted; bridge running again
  (messages sent while it was stopped are skipped by design: resend them)

## 2026-11-29

- Master files (customers, employees, suppliers, products; owner decision): a row of a new or changed file whose key is already loaded with other values updates that row by its key (no `DUPLICATE_PRIMARY_KEY`). New keys are inserted. Master rows are never deleted, because the transaction tables point at them. A changed master file is read again (its open quarantine rows are replaced). Rows already in quarantine keep the strict rule. Needs migration `20261129140000_master_update_grants.sql` (H14) (docs 04, 07, 31)
- H14 run by the user and checked. `astra_analyst` already had table-level UPDATE on the master tables
  since `20261117090300_dataset_rls_and_grants.sql`, so the H14 column grants add nothing and the key columns
  remain updatable for that role (the migration's comment says otherwise; applied migrations are not edited).
  The ETL never sets a key column
- Raw-data watch (owner decision): Task Scheduler `Astra Raw-Data Watch` runs `scripts\daily_etl.ps1 -IfChanged`
  every 10 minutes with no window (`scripts\etl_watch.vbs`). The ETL runs only when a file it reads was added
  or changed (`.\astra etl-watch check`: name, size, modification time; waits 2 minutes after the last write).
  The state is saved after each finished run, so a failed run is not repeated every 10 minutes. Registered with
  `.\astra schedule -Watch -Every 10`; the current files were saved as the starting state (doc 16)
- Monthly files replace their month (owner decision): a changed `raw-data/<table>_YYYYMM.csv` of a transaction
  table no longer stops the run. In the run's one transaction the ETL deletes that table's rows dated in that
  month and the file's open quarantine rows, loads the new version and updates the file's checksum; the run's
  `notes` record what was replaced. Works for any month and year (`_202612`, `_202701`, ...). Other changed files
  still stop the run. Needs migration `20261129120000_monthly_file_replace_grants.sql` (H13: DELETE on the 6
  transaction tables, UPDATE on `source_file` for `astra_analyst`) (docs 04, 07, 31)
- `scripts/repair_month.py --append-day 2026-11-28` added 28 Nov to the 6 `_202611` files (162 sales, 15 service
  orders, 16 procurement, 23 inventory, 73 attendance, 19 expenses; resampled like 1–27 Nov). Dry run: November
  is replaced, 4,299 sales load
- H13 applied by the user (grants checked). Scheduled run `2b53928b` (08:30) replaced the 6 `_202611` files'
  months: 4,299 November sales, last date 28 Nov
- November 2026 loads to be removed (user decision): runs of 2026-11-22 (30 daily `_20261119/20/21` files) and
  2026-11-28 (10 `_202611` files) loaded about 75 times the normal volume (363,704 November sales vs about
  4,700 a month). Migration `20261129090000_remove_november_bulk_loads.sql` deletes their rows, quarantine and
  archive rows and file registration; it keeps the 3 new products and 177 older base-file rows that graduated with
  them. The `_202611` files moved to `raw-data/_hold_2026-11/`. The user runs the migration in the SQL editor (H12):
  the ETL role has no DELETE
- Applied by the user in the SQL editor (H12 done); checked: 0 November sales, 0 November files registered,
  5,737 open quarantine rows, no sales without a product
- Delivered files come from a different generator (about 95× the daily volume, prices about 6% of `list_price`,
  4 of 6 branches, only the first 2,000 customers, other category mix, `8:00 AM` times, other ID scheme)
- Owner decision (later the same day): rebuild November so it matches the other data.
  `scripts/repair_month.py --month 2026-11` (seed 20261129) writes `raw-data/<table>_202611.csv` for the
  6 transaction tables: for each 1–27 Nov day, the row count of a random day of the previous 12 months, each row
  a random base row of those 12 months moved to that day (same date format; procurement
  `expected_delivery_date` moved by the same days), new ids after the base maximum (e.g. `SAL00220001`).
  Result: 4,212 sales, 339 service orders, 536 procurement, 681 inventory, 1,490 attendance, 465 expenses;
  volume, prices and category mix within a few % of the base. These are resampled synthetic rows, not delivered
  data. The 4 master files are not used (they only re-send existing ids with other values). The delivered files
  are kept unchanged in `raw-data/_original_2026-11/` (not read by the ETL)


## 2026-11-28

- `.stra migrate-db check|schema|roles|data|verify` moves schema `dataset` to a new Supabase project: migrations in order, role passwords as SCRAM verifiers, one-transaction `COPY` of every table, per-table count + hash check; old project read-only (doc 38). Run the same day: 1,330,940 rows to the new project, 18/18 tables identical
- ETL reads any `raw-data/<table>_<suffix>.csv` (was 8-digit date only, so the monthly `<table>_202611.csv` files were skipped and the scheduled run reported no new files) (doc 04)
- 23 procurement rows with an empty `supplier_id` in `raw-data/procurement.csv` now point to an imputed supplier: the most-used PT supplier of the same product (tie: lowest `supplier_id`; 21 of 23 are ties). Owner request; estimate, not source data. Migration `20261128090000_procurement_impute_missing_supplier.sql` lists the 23 pairs (applied 2026-11-28 via the Supabase connector)

## 2026-11-27

- ETL cleaner `company_name()` for `suppliers.supplier_name` and `expenses.vendor_name`: legal forms keep standard spelling (`PT Prima Saputra Indonesia`, not `Pt ...`); migration `20261127090000_company_name_legal_forms.sql` fixed 1,500 supplier and 30,835 expense rows (applied 2026-11-27 via the Supabase connector)

## 2026-11-21

- ETL reads daily files directly in `raw-data/` named `<table>_YYYYMMDD.csv` (no sub-folder needed); replaces the 2026-11-18 decision (doc 04)

## 2026-11-28

- New Supabase database (H11): daily ETL task re-enabled, background services back at sign-in, live checks against the new database
- Supabase project removal started (H11): daily ETL task disabled, background services stopped and removed from sign-in

## 2026-11-18

- Telegram failure replies name the reason (Gemini overloaded, quota, n8n down, timeout, ...): agent error output → `Reply error` node; bridge `FAILURE_REASONS` (doc 36). Needs a re-import of the Telegram workflow
- Background at sign-in: `.\astra background install|start|status|stop|uninstall` runs n8n, the Laya API and the Telegram bridge hidden, with restarts (Startup-folder VBS, doc 36)
- Telegram answers in plain text: system-message rule 9 (no `*`, `#`, backticks) and the bridge strips leftover Markdown (doc 36)
- Laya in n8n: gateway workflow `ASTRA_LAYA_DECISION_ENGINE` and a route hint in the Telegram assistant workflow; Laya API reads `LAYA_*` from `.env` (doc 37, H10)
- H9 done: live Telegram question answered through the bridge; 404 and webhook troubleshooting notes (doc 36, H9)
- Telegram bridge: answer @mentions and replies to the bot in the group (topics too); privacy-mode note (doc 36, H9)
- Telegram chat for the data assistant: local bridge `.\astra telegram-bot` (doc 36) and webhook workflow `ASTRA_TELEGRAM_ASSISTANT`; Looker Studio CUSTOM QUERY note (doc 34, H5); spec cases 16 and 17 recorded
- `3a52dc3` Phase 12: global Claude Code skill astra-enterprise-data-platform
- Phase 12: global Claude Code skill `astra-enterprise-data-platform` (repo copy in `skill/`, installed to the user skills folder); STATUS phase table refreshed
- `9b38885` Phase 11: spec test cases, live reconciliation, final report
- `9bbd556` Docs: dated top-level raw files are intentionally not loaded (user decision)
- `f69310d` Phase 10: docs 00-21, CLAUDE.md, requirements.txt
- `e2cdb03` Docs: Phase 9 data assistant verified live in n8n (H4 done)
- `7b0ea91` n8n-start: set N8N_SECURE_COOKIE=false for the loopback-only astra.localhost editor
- `d32a282` n8n-start: open the Astra n8n as astra.localhost:5698
- `10beb2b` n8n-start: separate Astra n8n (own data folder, task runner port 5699)
- `20cd85f` Add .\astra n8n-start: n8n editor on 127.0.0.1:5698 with the Supabase CA trusted
- `3ac5ff0` Docs: n8n Postgres credential has no CA field; trust the Supabase CA via NODE_EXTRA_CA_CERTS
- `4a653d6` Add n8n data assistant workflow (Phase 9, doc 35)
- `cd6fbf7` Add KPI and quarantine-monitor views for Looker Studio (migration 0010, doc 34)
- `88fb018` Record H6 done: daily ETL task registered at 08:30 WIB
- `58a8c46` Add daily ETL job for Task Scheduler; fix launcher exit codes
- `35179b4` Record H3 done: Telegram test delivered to the configured topic
- `f1fa212` Add Telegram ETL alerts (counts only, retry and rate limit)
- `836e2a6` Drop unused legacy quarantine_correction table (migration 0009)
- `0bcf7cc` Read each file once; fix and graduate rows inside quarantine
- `7204e15` Add astra.cmd launcher; Windows-ready commands in docs
- `7df0f07` Fix quarantined rows in the database, not the CSV

## 2026-11-17

- `dcbb332` Load ETL to Supabase with labelled, graduating quarantine
- `5cbdfd5` Mark H1 done: both Supabase roles verified with verify-full SSL
- `27d6205` Add DB connection check; fix pooler host and n8n key guidance
- `41bfaf5` Apply Supabase migrations; record test and advisor results
- `637c527` Add Supabase migrations for schema dataset (not yet applied)
- `97ef2a2` Add local Laya FastAPI service (127.0.0.1, bearer token)
- `b1dc7e7` Add Laya local decision engine, Supabase plan, provider-neutral LLM vars
- `5a7d041` Phase 1: environment discovery and raw data profiling
- `7582de7` Initial commit

Later work is not listed until it is committed. Status of each phase: [STATUS](STATUS.md).

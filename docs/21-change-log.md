# 21 — Change log

Last checked: 2026-11-28

Built from `git log` (date, short hash, subject). Newest first. Dates are commit dates.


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

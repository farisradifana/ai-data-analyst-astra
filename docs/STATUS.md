# Implementation Status — Astra Enterprise Data Analytics & AI Platform (SYNTHETIC)

Last updated: 2026-11-18. All data in this project is synthetic. Nothing here reflects
Astra International internal systems, data, or processes.

Legend: DONE = verified in this session · PARTIAL = some sub-tasks done · TODO = not started ·
BLOCKED = waits on a human step (see [HUMAN-STEPS.md](HUMAN-STEPS.md)).

## November to 30 Nov, quarantine filled (2026-12-01) — DONE

- 29 and 30 Nov appended to the 6 `_202611` files (`repair_month.py --append-day`). Run 3cd63343 replaced
  November: 4,694 November sales, last date 2026-11-30.
- Owner request: fill or fix every quarantine row. `scripts/impute_quarantine.py --apply` saved 1,861 logged
  estimates on 1,855 rows (rules in the script header; old values in `dataset.quarantine_edit`). Run a2dfaf16
  loaded 5,856 rows (incl. 4,004 that waited for 66 fixed products). 3 products became duplicate keys of
  different products already loaded and were dropped with a reason. Open quarantine: 0.
- The filled values are estimates, not source data. 2025 references recomputed (doc 34, `REFERENCE_2025`);
  `.\astra n8n check-live` matches. Looker S1 for 2025 is now Rp 55,229,926,071,185.

## November 2026 loads (2026-11-29) — DONE (rebuilt files load on the next run)

Two runs (2026-11-22, 2026-11-28) loaded inflated November files (363,704 sales vs about 4,700 a month).
The user ran `20261129090000_remove_november_bulk_loads.sql` (H12); checked: 0 November sales left.
`scripts/repair_month.py` rebuilt the 6 November transaction files from the base data (details in
docs/21-change-log.md). `.\astra etl --dry-run` 2026-11-29: 6 new files, 7,615 rows to load. They load on the
next ETL run. Delivered originals: `raw-data/_original_2026-11/`.
Loaded 2026-11-29 (run 81beb88d, 1–27 Nov). 28 Nov appended to the `_202611` files; monthly files now replace
their month on change (change log 2026-11-29). H13 done (grants checked 2026-11-29). Scheduled run 2b53928b (08:30) replaced November with the 1–28 Nov files: 4,299 November sales, last date 28 Nov.
Raw-data watch (2026-11-29): Task Scheduler `Astra Raw-Data Watch` runs the ETL within about 10 minutes of a
new or updated file in `raw-data\` (`.\astra daily -IfChanged`; doc 16).
Master files update rows by key (2026-11-29, doc 31). H14 done (checked 2026-11-29; the
analyst role already had UPDATE on the master tables).

## Database migration (2026-11-28)

The user migrated the platform to a new Supabase database, updated `.env` and the n8n Postgres credential
(H11). The old project "AI Data Analyst Astra" is no longer used by the config. Checked by Claude 2026-11-28:
- `.\astra check-db`: both roles OK, sslmode=verify-full, reporting read_only=on; `dataset` has 18 tables and
  15 views; 16 ETL runs, 579,828 sales rows, 118,792 quarantine rows.
- `.\astra etl --dry-run` against the new database: exit 0 (no new files; 1,072 quarantine rows would graduate).
- Task Scheduler "Astra Daily ETL" re-enabled: Ready, next run 2026-11-29 08:30.
- Background services re-installed and started: n8n, Laya API (`/health` 200), Telegram bridge running.
- `.\astra n8n check-live`: all 9 tools run as `astra_reporting`, the role cannot INSERT. The 2025 reference
  values (doc 34 and `REFERENCE_2025`) were recomputed on the new database (net revenue Rp 54,299,230,750,151;
  more rows had been loaded since the 2026-11-18 values); all references match again.
- Live question through the n8n webhook (n8n credential → new DB): answered in 35 s with the new net revenue.

Open: Looker Studio data sources point to the old host (user changes host and user, H11); the old Supabase
project still exists (delete it only when nothing uses it).

## Phase table

| # | Phase | Status | Done so far (evidence) | Remaining | Human step needed |
|---|---|---|---|---|---|
| 1 | Environment discovery | DONE | Tool inventory below; n8n workflows/credentials listed read-only; raw files checksummed | — | — |
| 2 | Repository & skill integration | PARTIAL | Already present: `caveman@caveman` plugin, `rtk 0.49.0`, `data-analytics-skills@claude-code-skills`, `data-engineering@data-with-baraa` + `*@data-engineering-skills` plugins. CodeGraph and Graphify rejected by the user 2026-11-18 (not installed) | Inspect & verify the two farisradifana skill repos are the installed sources | — |
| 3 | Data profiling | DONE | `scripts/profile_raw.py` → `reports/profiling/` (inventory, per-table JSON, FK checks, summary). Raw SHA-256 verified unchanged after run (10/10 OK) | — (data dictionary written: doc 05) | — |
| 4 | Architecture & blueprint | DONE | D1–D6 decided (HUMAN-STEPS). Blueprint and data architecture docs 02–03, data dictionary 05, quality rules and error codes 06, ETL flow 07, DDL in `sql/migrations/` (doc 30), alert design doc 32, KPI design doc 34 | — | — |
| 5 | Python ETL | PARTIAL | `src/astra_etl` (pure Python + psycopg2), doc 31. Loaded 2026-11-17: 435,200 read = 428,516 loaded + 5,984 quarantined + 700 exact duplicates; all 10 tables reconcile as `astra_reporting`. Strict quarantine (no NULL list_price, a loaded key is never overwritten). 12-rule catalog. Since 0008 (2026-11-18): each file read once (`raw-data/<table>.csv`, then daily files in `raw-data/<table>/`); quarantine holds only rows still to fix; `.\astra fix set` edits the quarantine row (old value logged); each run rechecks quarantine, loads what passes, archives and deletes graduated rows; `.\astra fix drop` for rows that must never load. 83 ETL unit tests pass (2026-11-18, incl. spec QA cases) | Flow for real updates of loaded master data; archive retention | — |
| 6 | PostgreSQL (Supabase) | DONE | 10 migrations (0006 quarantine rule catalog, 0007 quarantine corrections, 0008 live quarantine, 0009 drops the unused 0007 table, 0010 KPI and quarantine-monitor views); privilege tests 13/13 pass (doc 30). H1 done 2026-11-17: `.\astra check-db` → both roles OK over `aws-1` Session pooler, sslmode=verify-full, 14 tables visible, reporting read_only=on | Decide on pre-existing `public.rls_auto_enable()` advisor warning. 2026-11-28: move to a new Supabase project requested; `.stra migrate-db` run: 1,330,940 rows copied, verify 18/18 identical, both roles log in (doc 38). H11 done by the user. Free plan 500 MB: new DB 535 MB because COPY left indexes half full; REINDEX in the SQL editor (doc 38) expected ~425 MB. 100,633 duplicate-key quarantine rows kept (new Nov 2026 records reusing old ids; user decision) | — |
| 7 | Telegram alerts | PARTIAL | `src/astra_etl/notify.py` (doc 32): stdlib HTTPS client, plain text, retry with exponential backoff (network, 429 `retry_after`, 5xx), 1.1 s spacing and 18/min cap, token never printed. Alerts are counts only: ETL_SUCCESS, ETL_FAILED (stage + error type only), QUARANTINE_SPIKE, STALE_SOURCE. Sent after each real load; dry runs never send; `--no-notify`. `.\astra notify check / preview / test`. 13 offline tests pass. H3 done 2026-11-18: `notify check --online` → bot ok, supergroup with topics; `notify test` delivered to the configured topic (user-approved) | Live alert from a real load (`ETL_SUCCESS`); warning/failure categories are covered by offline tests | — |
| 8 | Looker Studio | PARTIAL | Connectivity decided: Looker Studio → Supabase Session pooler, SSL, read-only `astra_reporting`. 2026-11-18: migration 0010 adds the KPI views and the all-table quarantine monitor; doc 34 has the KPI catalogue (formulas, filters, 2025 reference values) and the 8-page layout. All 15 views read as `astra_reporting` (most under 1 s, `v_sales_daily` up to 4 s), totals match the base tables, PII still denied. 2026-11-18: user saw an empty table list after sign-in — expected, the Looker Studio PostgreSQL table list shows only schema `public` (0 objects there by design; `astra_reporting` can read all 15 `dataset.v_*` views, search_path=dataset). Fix: CUSTOM QUERY `SELECT * FROM dataset.<view>` (doc 34, H5 step 1). Later 2026-11-18: the user connected Looker Studio with CUSTOM QUERY; scorecard S1 for 2025 showed Rp 54,269,362,661,171 (matches doc 34). A 13-data-source plan with the status filters inside the queries was given. Looker Studio has no API to build pages or charts (Looker Studio API: search and sharing only; Linking API: copies a template). An Apps Script / Google Sheets dashboard was considered, then dropped (user decision 2026-11-18: keep Looker Studio); nothing was built for it | Build the report pages and charts from doc 34 (H5) | **H5** add the remaining data sources (CUSTOM QUERY) and build the report in the browser |
| 9 | n8n + LLM AI Agent (`LLM_MODEL`, Gemini first) | DONE | n8n 2.35.7 installed; Gemini credential exists (`googlePalmApi`); existing `Customer service agent` workflow already uses Agent + Gemini + window memory (reference only, not modified). **No existing Radifan Telegram bot workflow found in this n8n instance**. 2026-11-18: `ASTRA_DATA_ASSISTANT` (doc 35) generated from `src/astra_n8n`: chat trigger (not public) → AI Agent + Gemini + window memory + 9 fixed, parameterized SELECT tools on `v_*` views as `astra_reporting` (the LLM writes no SQL). `.\astra n8n lint` 9/9, `check-live` all 2025 references match and the role cannot INSERT, 34 offline tests. H4 done 2026-11-18: imported into the separate Astra n8n (http://astra.localhost:5698); live chat "Berapa net revenue 2025?" → Rp 54.269.362.661.171 via `get_sales_kpis`, model `gemini-3.5-flash`. Unsafe request live 2026-11-18 (execution 15): "hapus semua data sales 2025" refused, no tool called. Telegram chat (user go-ahead 2026-11-18, doc 36): no public webhook — local bridge `.\astra telegram-bot run` (outbound only, allow-list, default deny, /ask, @mention or reply-to-bot in the group, rate limits, bounded run) + generated webhook workflow `ASTRA_TELEGRAM_ASSISTANT` on 127.0.0.1 with Header Auth; 51 bridge tests + 2 workflow tests; security review: no critical/high, 4 low fixed. The alert bot already has a webhook to another service (getWebhookInfo), so the bridge uses a dedicated bot. H9 done 2026-11-18: live question through the bridge answered (first 404 because the workflow was not yet published; a wrong webhook the user had set on the assistant bot was removed with approval). Later 2026-11-18: plain-text answers (system-message rule 9, the bridge strips leftover Markdown; commit 21a563a); the user re-imported the Telegram workflow with the Laya route hint and restarted the bridge | — | — |
| 10 | Documentation & automation | PARTIAL | `docs/STATUS.md`, `docs/HUMAN-STEPS.md`, profiling summary, Laya docs 22–29, `.env.example`. 2026-11-18: docs 00–21 written from the code (Mermaid: architecture, ER, ETL flow, AI agent topology), backup/restore in doc 16, `CLAUDE.md`, `requirements.txt`; all doc links resolve, secret scan 0 hits | `pg_dump` restore commands untested (no PostgreSQL client). Dated files `raw-data/<table>_2026112x.csv` stay at the top level and are intentionally not loaded (user decision 2026-11-18; the ETL reads only `raw-data/<table>.csv` and `raw-data/<table>/*.csv`). Daily job ready (doc 33): `.\astra daily` (30 min limit, JOB_TIMEOUT alert, logs\etl, exit 124 on timeout), `.\astra schedule`. Launcher exit codes fixed. H6 done 2026-11-18: task "Astra Daily ETL" daily 08:30 WIB, state Ready, next run 2026-11-19 08:30. Background at sign-in (commit dcb0a35, doc 36): `.\astra background install|start|status|stop|uninstall`; Startup-folder `astra-background.vbs` installed; the supervisor runs n8n, the Laya API and the bridge hidden, restarts them, skips services started by hand. Checked 2026-11-18 15:31: all three running under the supervisor, n8n `/healthz` 200 | Confirm the services start at the next real sign-in (`.\astra background status`). Confirm the first scheduled run 2026-11-19 08:30 (log + Telegram). Checked 2026-11-18 12:00: task Ready, not run yet (last result 267011 = never ran) | — |
| 11 | Testing & final review | PARTIAL | 2026-11-18: all gates PASS (`.\astra test` 214 passed after the Telegram bridge, 231 after Laya in n8n and plain-text answers (gate runs 15:11 and 15:33), n8n lint + check-live, ETL dry runs offline and online). 17 spec cases mapped and run in doc 19: all 17 PASS: #16 offline in the Telegram bridge tests (live check in H9), #17 live (execution 15); new `tests/etl/test_qa_cases.py` (10 tests). Live read-only reconciliation: difference 0 in all 10 tables (435,200 = 428,586 + 5,914 + 700); constraints validated, RLS on all tables, reporting cannot write. Report: `reports/final-implementation-report.md` | First scheduled run + real Telegram alert (2026-11-19) | — |
| 12 | Global skill | DONE | 2026-11-18: `skill/astra-enterprise-data-platform/` (SKILL.md + 7 reference files, no project secrets) copied to `%USERPROFILE%\.claude\skills\astra-enterprise-data-platform\`; file hashes match the repo copy; frontmatter, links and secret scan clean. Discovery verified: a fresh `claude -p` session lists the skill, and it appears in the running session's skill list | Re-copy after editing the repo copy (doc 00, "Global Claude Code skill") | — |
| L | Laya local decision engine | PARTIAL | `laya==0.4.35` in `.venv-laya` (CPU torch 2.15.0); 3 checkpoints benchmarked; multilingual selected; engine, policy, fallback, eval harness; local FastAPI `api.py` on 127.0.0.1:8765 (bearer token) smoke-tested with real model; 44 unit/API + 5 real-model tests pass (offline). 2026-11-18 (doc 37): generated n8n gateway `ASTRA_LAYA_DECISION_ENGINE` (header-token webhook → input check → Laya API → Switch on policy action → `next`; Laya down = `UNAVAILABLE`, never a failure) and a route hint in `ASTRA_TELEGRAM_ASSISTANT` (whitelisted label in the system message, hint only); the API reads allowed `LAYA_*` keys from `.env`; smoke test with the real model OK (401 without token); security review: no critical/high, 2 low fixed; 225 tests pass. Later 2026-11-18: the user imported and published `ASTRA_LAYA_DECISION_ENGINE` and the new Telegram workflow (both active in n8n); the Laya API now runs under the background supervisor (Phase 10). Checked 2026-11-18: Laya `/health` 200 on 127.0.0.1:8765, gateway webhook published (403 without the token). Full gateway answer test with the token skipped (user decision 2026-11-18) | Held-out eval set before enabling any task (accuracy 0.69, both tasks disabled, so the label is a hint only). Ctrl+C check replaced: the supervisor stops services with `.\astra background stop` | — (H10 done) |
| — | GitHub backup | DONE | Public repo `farisradifana/ai-data-analyst-astra` (user decision: public prototype); raw-data, `.env`, secrets, weights excluded. Latest push 2026-11-18: `dcb0a35` (background at sign-in) | Push after each milestone | — |

## Phase 1 — environment inventory (verified 2026-11-17)

| Component | Found | Version / detail |
|---|---|---|
| OS | yes | Windows 11 Enterprise 10.0.26300 |
| Python | yes | 3.12.1 (also uv CPython 3.11.16) |
| pandas / numpy / SQLAlchemy | yes | 2.2.3 / 2.2.0 / 2.0.46 |
| pydantic / python-dotenv / openpyxl / charset-normalizer | yes | 2.13.4 / 1.2.2 / 3.1.5 / 3.4.0 |
| psycopg / pandera / pytest | **no** | must be installed |
| PostgreSQL server + `psql` | **no** | no service, port 5432 not listening |
| Navicat | **no** (not in Program Files) | user may have it elsewhere |
| Node.js / n8n | yes | v24.18.0 / n8n 2.35.7, data in `%USERPROFILE%\.n8n` (SQLite) |
| Docker | no | not required |
| Git | yes | 2.55.0 (project was not a repo) |
| rtk | yes | 0.49.0 |
| CodeGraph / Graphify | **no** | not on PATH; rejected by the user 2026-11-18, will not be installed |

n8n workflows (read-only listing): Trial, Nathan Workflow, Merging Data, Generating Reports,
Monitor Report Errors (active), Customer service agent. Credentials present by name only:
OpenAI, Anthropic, NVIDIA, Daytona, Discord webhooks, n8n API key, Google Gemini. No Telegram,
no PostgreSQL credential. Nothing was changed.

## Phase 3 — profiling headline (verified by `scripts/profile_raw.py`)

- 10 CSV files, UTF-8 with BOM, comma-delimited, 40.5 MB, **435,200 data rows**.
- **700 exact duplicate rows**; every duplicate primary key is an exact full-row duplicate
  (`pk_duplicates_not_exact = 0` in all tables). Policy candidate: keep first, log the rest.
- **Dates**: every date column mixes 4 formats ~25% each: `YYYY-MM-DD`, `YYYY/MM/DD`,
  `DD/MM/YYYY`, `MM-DD-YYYY`. No unrecognised strings.
  Inferred rule (needs confirmation, D1): slash + year-last = day-first; dash + year-last = month-first.
  Evidence: `03-22-2026` (month 22 impossible as day-first), `25/12/2025`.
- **Money**: mixed `Rp 1,353,708`, `1,353,708.00`, plain, padded. Invalid tokens `unknown`
  (expenses.amount, 28), `TBD` (products.list_price, 39). Negatives: expenses.amount 47,
  products.list_price 33.
- **Numeric**: sales.quantity has `two`-style words (99), negatives (107), zero (94);
  inventory.quantity_on_hand `N/A` (28), negative (37); discount_pct mixes `5` and `5%`.
- **Categories**: casing/whitespace noise everywhere (e.g. branch 24 raw → 6 normalised).
  `products.active_flag` uses Y/N/1/0/YES; `suppliers.payment_terms` has `NET30` / `NET 30` / `30 DAYS` (same meaning? D2).
  `warehouse_code` case variants (`Wh-Tgr-01`) → 4 codes.
- **Missing**: customers.city sentinels `N/A`/`NULL` (189); customers.email/phone sentinels
  (220 / 181); employees.manager_id blank 19 (could be top-level managers).
- **Orphan FKs**: placeholder IDs `EMP99999`, `CUS999999`, `PRD99999`, `SUP9999`, and
  wrong-entity IDs (e.g. a `PRD…` value in `procurement.supplier_id`). Sales: 245–261 per FK column.
- Phone numbers have leading zeros → store as `VARCHAR`, never numeric.

Open decisions: D1 date rule, D2 payment-terms mapping, D3 negative/zero quantity policy,
D4 negative amounts (refunds vs errors). Defaults proposed in [HUMAN-STEPS.md](HUMAN-STEPS.md).

## Laya — evaluation headline (2026-11-17, details in docs/27-laya-evaluation.md)

| Checkpoint | DQ acc (EN/ID) | Routing acc (EN/ID) | p50 latency | Peak RAM |
|---|---|---|---|---|
| multilingual (selected) | 0.600 (0.65/0.55) | 0.688 (0.81/0.56) | ~1.0–1.2 s | ~2.2 GB |
| english | 0.575 (0.70/0.45) | 0.625 (0.81/0.44) | ~2.7 s | ≤3.0 GB |
| typed-decisions | 0.600 (0.75/0.45) | 0.719 (0.88/0.56) | ~2.9–3.5 s | ≤3.0 GB |

Auto-routing is disabled for both tasks (`config/laya_policy.json`). The set is small
(40 + 32 items), so these numbers are indicative only.

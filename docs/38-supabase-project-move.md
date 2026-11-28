# 38 — Moving the database to a new Supabase project

Status 2026-11-28: **data moved and verified.** The new project already had schema `dataset`
(applied before the run, not by this tool): identical to the old one by views, policies, grants,
constraints, indexes and role settings (md5 of each list compared), so `schema` was skipped.
`roles` set both passwords; `data` copied 1,330,940 rows in one transaction (sales 580k rows, 152 s);
`verify` 18/18 tables identical (count + content hash). Both app roles log in to the new project;
`astra_reporting` is read-only and PII is denied. Remaining: H11 steps 6–8 (switch `.env`, n8n,
Looker Studio). The old project stays untouched (user decision).

Run notes: a target table that already holds exactly the source rows (the `quarantine_rule` seed
from migration 0006) is skipped, not copied twice. The first `data` run hit the 2-minute default
`statement_timeout` (the pooler ignores startup `options`) and rolled back with no rows kept; the
tool now sets `statement_timeout = 30min` in the session.

## Size on the free plan (500 MB)

After the copy the new database is 535 MB against 436 MB in the old project. Table data is the same;
the indexes are ~262 MB against 149 MB, because `COPY` filled tables whose indexes already existed
(split pages, about half full). Fix: `REINDEX TABLE dataset.<table>` for each big table, smallest
first and `sales_transactions` last, in the new project's SQL editor (owner role); expected ~425 MB.
A future copy should create indexes after the data instead.

Decision 2026-11-28 (user): keep the 100,633 `DUPLICATE_PRIMARY_KEY` quarantine rows. They are not
copies: they come from the monthly/daily files (`<table>_202611.csv`, `customers_202611xx.csv`, ...),
dated 19–21 Nov 2026, and nearly every column differs from the loaded row with the same id. The source
reuses old ids for new records. Dropping them would save only ~40–50 MB net (each drop adds an archive
row) and lose November data. Open item: give these rows their own keys.

## Why a local tool

The Supabase connector Claude uses is signed in to the old account and cannot reach the new
project. The PC has no `pg_dump`/`psql`. So `src/astra_etl/supabase_migrate.py` (system Python,
psycopg2) does the move over two Session-pooler connections.

| Side | Login | Rights used |
|---|---|---|
| Source (old project, the current `DATABASE_*` keys) | `astra_analyst`, read-only session | `SELECT` on schema `dataset` |
| Target (new project, `TARGET_*` keys) | `postgres.<new ref>` | create roles, schema, tables; `COPY`; `setval` |

Both use `sslmode=verify-full` with `secrets/supabase-ca.crt` (the Supabase root CA is the same for every project;
`TARGET_DATABASE_SSLROOTCERT` overrides it if needed). Nothing is written to the source.

## Steps (`.\astra migrate-db <step>`)

| Step | Does | Safety |
|---|---|---|
| `check` | Shows which keys are filled (names only), logs in to both sides, reports the target state | No writes |
| `schema` | Applies the 12 files in `sql/migrations/` in name order. A file with its own `BEGIN;`/`COMMIT;` runs as written, every other file in one transaction. Records each version in `supabase_migrations.schema_migrations`, so the connector's migration list matches the old project | Stops if the target already has schema `dataset`. Ends with a count of tables, views, policies and tables without RLS (must be 0) |
| `roles` | Sets the passwords of `astra_analyst` and `astra_reporting` on the target to the values already in `.env` | Sends a SCRAM-SHA-256 verifier computed locally, never the plain password, so server logs cannot hold it |
| `data` | Copies every `dataset` table, parents before children (from the foreign keys), with `COPY`; stored columns only (generated amounts are recomputed). Identity ids are kept and the sequences moved past them; `ANALYZE` after | Stops if the table or column lists differ, or any target table has rows. One transaction: on any error the target keeps no rows |
| `verify` | For each table: row count and `sum(hashtext(row::text))` on both sides | Exit 1 on any difference |

The migrations that change data (0008 history move, 0011 company names, 0012 supplier imputation)
run on an empty target and change nothing; the copied rows already carry their results.
Quarantine edits (`quarantine_edit`), the archive and ETL run history are copied as they are.

## After the move

Switch `.env` to the new project (`SUPABASE_PROJECT_REF`, `DATABASE_HOST`), then repoint n8n and
Looker Studio (H11 steps 6–8). Remove the `TARGET_*` keys afterwards: `TARGET_DB_PASSWORD` is the
new project's owner password and no app needs it.

## Tests

`tests/etl/test_supabase_migrate.py` (offline): migration order and names, transaction detection,
SCRAM verifier against the PostgreSQL format, foreign-key order and cycle detection, `.env`
validation (ref not URL, not the old ref, pooler host only), identifier quoting, error hints that
never echo host or user.

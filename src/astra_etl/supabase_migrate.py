"""Move schema `dataset` from the current Supabase project to a new one (doc 38).

Source = the project in .env today (DATABASE_* / SUPABASE_PROJECT_REF), read as astra_analyst,
read-only session. Target = the new project (TARGET_* keys), as its `postgres` role through the
Session pooler, because only that role can create roles, the schema and identity values.

    python -m astra_etl.supabase_migrate check     names of filled keys, both logins, target state
    python -m astra_etl.supabase_migrate schema    apply sql/migrations/*.sql in order to the target
    python -m astra_etl.supabase_migrate roles     set astra_* passwords on the target (from .env)
    python -m astra_etl.supabase_migrate data      copy every dataset table, one transaction
    python -m astra_etl.supabase_migrate verify    row count + content hash per table, both sides

Writes go to the target only; the source is never changed. `schema` refuses a target that
already has schema `dataset`; `data` refuses a target table that already has rows.
Never prints passwords, hosts or project refs.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import os
import pathlib
import re
import sys
import tempfile
import time

from astra_etl.db import ROOT, load_env

MIGRATIONS = ROOT / "sql" / "migrations"
SCHEMA = "dataset"
REF_RE = re.compile(r"^[a-z0-9]{20}$")
POOLER_RE = re.compile(r"^aws-[0-9]-[a-z0-9-]+\.pooler\.supabase\.com$")
TARGET_KEYS = ["TARGET_SUPABASE_PROJECT_REF", "TARGET_DATABASE_HOST", "TARGET_DB_PASSWORD"]
CONNECT_TIMEOUT = 20
TARGET_STATEMENT_TIMEOUT = "30min"


# ---------- pure helpers (unit-tested, no network) ----------

def migration_files(folder: pathlib.Path = MIGRATIONS) -> list[pathlib.Path]:
    files = sorted(folder.glob("*.sql"))
    for f in files:
        if not re.match(r"^\d{14}_[a-z0-9_]+\.sql$", f.name):
            raise RuntimeError(f"unexpected migration file name: {f.name}")
    return files


def migration_version_name(path: pathlib.Path) -> tuple[str, str]:
    version, name = path.stem.split("_", 1)
    return version, name


def has_own_transaction(sql: str) -> bool:
    """A file with its own BEGIN;/COMMIT; runs in autocommit; any other file is wrapped in one."""
    return bool(re.search(r"^\s*BEGIN\s*;", sql, re.IGNORECASE | re.MULTILINE))


def scram_verifier(password: str, salt: bytes | None = None, iterations: int = 4096) -> str:
    """PostgreSQL SCRAM-SHA-256 verifier, so the plain password never reaches the server or its logs."""
    if not password:
        raise ValueError("empty password")
    salt = salt or os.urandom(16)
    salted = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    client_key = hmac.new(salted, b"Client Key", hashlib.sha256).digest()
    stored_key = hashlib.sha256(client_key).digest()
    server_key = hmac.new(salted, b"Server Key", hashlib.sha256).digest()
    b64 = lambda b: base64.b64encode(b).decode("ascii")  # noqa: E731
    return f"SCRAM-SHA-256${iterations}:{b64(salt)}${b64(stored_key)}:{b64(server_key)}"


def fk_order(tables: list[str], edges: list[tuple[str, str]]) -> list[str]:
    """Parents before children. edges = (child, parent); self references are ignored."""
    deps = {t: set() for t in tables}
    for child, parent in edges:
        if child != parent and child in deps and parent in deps:
            deps[child].add(parent)
    order: list[str] = []
    while deps:
        ready = sorted(t for t, d in deps.items() if not d)
        if not ready:
            raise RuntimeError(f"foreign key cycle between: {sorted(deps)}")
        for t in ready:
            order.append(t)
            del deps[t]
        for d in deps.values():
            d.difference_update(ready)
    return order


def target_settings(env: dict[str, str]) -> dict[str, str]:
    missing = [k for k in TARGET_KEYS if not env.get(k)]
    if missing:
        raise RuntimeError("empty in .env: " + ", ".join(missing))
    ref = env["TARGET_SUPABASE_PROJECT_REF"]
    if not REF_RE.match(ref):
        raise RuntimeError("TARGET_SUPABASE_PROJECT_REF must be the 20-char ref (not the URL)")
    if ref == env.get("SUPABASE_PROJECT_REF"):
        raise RuntimeError("TARGET_SUPABASE_PROJECT_REF equals SUPABASE_PROJECT_REF: target must be the NEW project")
    if not POOLER_RE.match(env["TARGET_DATABASE_HOST"]):
        raise RuntimeError("TARGET_DATABASE_HOST must be the Session pooler host (aws-N-<region>.pooler.supabase.com)")
    return {"ref": ref, "host": env["TARGET_DATABASE_HOST"],
            "port": env.get("TARGET_DATABASE_PORT") or "5432",
            "cert": env.get("TARGET_DATABASE_SSLROOTCERT") or env.get("DATABASE_SSLROOTCERT") or "secrets/supabase-ca.crt"}


def q(ident: str) -> str:
    if not re.match(r"^[a-z_][a-z0-9_]{0,62}$", ident):
        raise RuntimeError(f"unexpected identifier: {ident!r}")
    return '"' + ident + '"'


# ---------- connections ----------

def connect_source():
    from astra_etl.db import connect

    conn = connect("analyst")
    conn.set_session(readonly=True, autocommit=False)
    return conn


def connect_target():
    import psycopg2

    env = load_env()
    t = target_settings(env)
    cert = ROOT / t["cert"]
    if not cert.exists():
        raise RuntimeError("CA certificate for the target not found")
    conn = psycopg2.connect(
        host=t["host"], port=int(t["port"]), dbname="postgres", user=f"postgres.{t['ref']}",
        password=env["TARGET_DB_PASSWORD"], sslmode="verify-full", sslrootcert=str(cert),
        connect_timeout=CONNECT_TIMEOUT, application_name="astra_migrate")
    # Set in the session: the pooler drops startup `options`, and the role default (2 min) is too
    # short for the 580k-row sales COPY with its foreign-key checks.
    with conn.cursor() as cur:
        cur.execute("SET statement_timeout = %s", (TARGET_STATEMENT_TIMEOUT,))
    conn.commit()
    return conn


def schema_exists(cur) -> bool:
    cur.execute("SELECT 1 FROM pg_namespace WHERE nspname = %s", (SCHEMA,))
    return cur.fetchone() is not None


def base_tables(cur) -> list[str]:
    cur.execute("SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = %s AND c.relkind = 'r' ORDER BY 1", (SCHEMA,))
    return [r[0] for r in cur.fetchall()]


def fk_edges(cur) -> list[tuple[str, str]]:
    cur.execute("SELECT ch.relname, pa.relname FROM pg_constraint k "
                "JOIN pg_class ch ON ch.oid = k.conrelid JOIN pg_class pa ON pa.oid = k.confrelid "
                "JOIN pg_namespace n ON n.oid = ch.relnamespace WHERE k.contype = 'f' AND n.nspname = %s",
                (SCHEMA,))
    return [(a, b) for a, b in cur.fetchall()]


def copy_columns(cur, table: str) -> list[str]:
    """Stored columns only: generated columns are recomputed by the target."""
    cur.execute("SELECT a.attname FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid "
                "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = %s AND c.relname = %s "
                "AND a.attnum > 0 AND NOT a.attisdropped AND a.attgenerated = '' ORDER BY a.attnum",
                (SCHEMA, table))
    return [r[0] for r in cur.fetchall()]


def table_fingerprint(cur, table: str) -> tuple[int, int]:
    cur.execute(f"SELECT count(*), coalesce(sum(hashtext(t::text)::bigint), 0) FROM {SCHEMA}.{q(table)} t")
    n, h = cur.fetchone()
    return int(n), int(h)


# ---------- commands ----------

def cmd_check(_args) -> int:
    env = load_env()
    for k in ["SUPABASE_PROJECT_REF", "DATABASE_HOST", "DATABASE_PASSWORD", "REPORTING_DB_PASSWORD",
              *TARGET_KEYS, "TARGET_DATABASE_PORT"]:
        print(f"  {k}: {'filled' if env.get(k) else 'EMPTY'}")
    ok = True
    try:
        target_settings(env)
    except RuntimeError as e:
        print(f"target settings: FAIL ({e})")
        return 1
    try:
        with connect_source() as s, s.cursor() as cur:
            print(f"source login (astra_analyst, old project): OK, {len(base_tables(cur))} tables in {SCHEMA}")
    except Exception as e:  # noqa: BLE001
        print(f"source login: FAIL ({type(e).__name__}{failure_hint(e)})")
        ok = False
    try:
        with connect_target() as t, t.cursor() as cur:
            cur.execute("SELECT current_setting('server_version')")
            ver = cur.fetchone()[0]
            exists = schema_exists(cur)
            print(f"target login (postgres, new project): OK, PostgreSQL {ver}, schema {SCHEMA} "
                  f"{'EXISTS' if exists else 'absent'}")
            if exists:
                for tb in base_tables(cur):
                    n, _ = table_fingerprint(cur, tb)
                    if n:
                        print(f"  target {tb}: {n} rows")
    except Exception as e:  # noqa: BLE001
        print(f"target login: FAIL ({type(e).__name__}{failure_hint(e)})")
        ok = False
    return 0 if ok else 1


def failure_hint(e: Exception) -> str:
    """A known cause only; the raw driver message names hosts and is not printed."""
    msg = str(e).lower()
    for needle, hint in [("password authentication failed", "wrong TARGET_DB_PASSWORD"),
                         ("tenant or user not found", "wrong ref or pooler host (try aws-0 vs aws-1)"),
                         ("certificate", "SSL certificate problem"),
                         ("timeout", "connection timed out"),
                         ("could not translate host name", "unknown host")]:
        if needle in msg:
            return f": {hint}"
    return ""


def cmd_schema(_args) -> int:
    files = migration_files()
    conn = connect_target()
    try:
        with conn.cursor() as cur:
            if schema_exists(cur):
                print(f"target already has schema {SCHEMA}: stopping (nothing applied)")
                return 1
            cur.execute("SELECT to_regclass('supabase_migrations.schema_migrations') IS NOT NULL")
            track = cur.fetchone()[0]
        conn.commit()
        for f in files:
            sql = f.read_text(encoding="utf-8")
            version, name = migration_version_name(f)
            start = time.monotonic()
            if has_own_transaction(sql):
                conn.autocommit = True
                with conn.cursor() as cur:
                    cur.execute(sql)
                conn.autocommit = False
            else:
                with conn.cursor() as cur:
                    cur.execute(sql)
                conn.commit()
            if track:
                with conn.cursor() as cur:
                    cur.execute("INSERT INTO supabase_migrations.schema_migrations (version, name) "
                                "VALUES (%s, %s) ON CONFLICT (version) DO NOTHING", (version, name))
                conn.commit()
            print(f"  applied {f.name} ({time.monotonic() - start:.1f}s)")
        with conn.cursor() as cur:
            n_tables = len(base_tables(cur))
            cur.execute("SELECT count(*) FROM pg_views WHERE schemaname = %s", (SCHEMA,))
            n_views = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM pg_policies WHERE schemaname = %s", (SCHEMA,))
            n_pol = cur.fetchone()[0]
            cur.execute("SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                        "WHERE n.nspname = %s AND c.relkind = 'r' AND NOT c.relrowsecurity", (SCHEMA,))
            no_rls = cur.fetchone()[0]
        print(f"schema: {len(files)} migrations applied; {n_tables} tables, {n_views} views, "
              f"{n_pol} policies, tables without RLS: {no_rls}")
        return 0 if no_rls == 0 else 1
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def cmd_roles(_args) -> int:
    env = load_env()
    pairs = [("astra_analyst", "DATABASE_PASSWORD"), ("astra_reporting", "REPORTING_DB_PASSWORD")]
    if [k for _, k in pairs if not env.get(k)]:
        print("DATABASE_PASSWORD and REPORTING_DB_PASSWORD must be filled")
        return 1
    with connect_target() as conn, conn.cursor() as cur:
        for role, key in pairs:
            cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (role,))
            if not cur.fetchone():
                print(f"role {role} missing on target: run `schema` first")
                return 1
            # SCRAM verifier, not the password: the statement text is safe to appear in server logs.
            cur.execute(f"ALTER ROLE {q(role)} PASSWORD %s", (scram_verifier(env[key]),))
            print(f"  password set for {role} (same value as in .env)")
    return 0


def cmd_data(_args) -> int:
    src = connect_source()
    dst = connect_target()
    try:
        with src.cursor() as s, dst.cursor() as d:
            if not schema_exists(d):
                print("target has no schema dataset: run `schema` first")
                return 1
            tables = base_tables(d)
            if sorted(tables) != sorted(base_tables(s)):
                print("table lists differ between source and target: stopping")
                return 1
            same = set()  # seeded by a migration (quarantine_rule): already identical, not copied again
            for t in tables:
                fp = table_fingerprint(d, t)
                if fp[0] and fp == table_fingerprint(s, t):
                    same.add(t)
                elif fp[0]:
                    print(f"target {t} already has rows that differ from the source: stopping (nothing copied)")
                    return 1
            order = fk_order(tables, fk_edges(d))
            total = 0
            for t in order:
                if t in same:
                    print(f"  {t}: already identical on target, skipped")
                    continue
                cols = copy_columns(d, t)
                if cols != copy_columns(s, t):
                    print(f"columns of {t} differ between source and target: stopping")
                    dst.rollback()
                    return 1
                collist = ", ".join(q(c) for c in cols)
                start = time.monotonic()
                with tempfile.TemporaryFile() as buf:
                    s.copy_expert(f"COPY (SELECT {collist} FROM {SCHEMA}.{q(t)}) TO STDOUT", buf)
                    buf.seek(0)
                    # COPY FROM writes identity values as given (like OVERRIDING SYSTEM VALUE).
                    d.copy_expert(f"COPY {SCHEMA}.{q(t)} ({collist}) FROM STDIN", buf)
                n = d.rowcount
                total += max(n, 0)
                print(f"  {t}: {n} rows ({time.monotonic() - start:.1f}s)")
            # Identity sequences continue after the copied ids.
            d.execute("SELECT c.relname, a.attname FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid "
                      "JOIN pg_namespace n ON n.oid = c.relnamespace "
                      "WHERE n.nspname = %s AND a.attidentity <> '' AND NOT a.attisdropped", (SCHEMA,))
            for t, col in d.fetchall():
                d.execute(f"SELECT setval(pg_get_serial_sequence(%s, %s), "
                          f"coalesce((SELECT max({q(col)}) FROM {SCHEMA}.{q(t)}), 0) + 1, false)",
                          (f"{SCHEMA}.{t}", col))
            for t in order:
                d.execute(f"ANALYZE {SCHEMA}.{q(t)}")
        dst.commit()
        print(f"data: {total} rows copied in one transaction (committed)")
        return 0
    except Exception:
        dst.rollback()
        print("data: FAILED, target rolled back (no rows kept)")
        raise
    finally:
        src.rollback()
        src.close()
        dst.close()


def cmd_verify(_args) -> int:
    with connect_source() as src, connect_target() as dst, src.cursor() as s, dst.cursor() as d:
        tables = base_tables(d)
        bad = 0
        for t in tables:
            a, b = table_fingerprint(s, t), table_fingerprint(d, t)
            same = a == b
            bad += not same
            print(f"  {'OK  ' if same else 'DIFF'} {t}: source {a[0]} rows, target {b[0]} rows"
                  f"{'' if same or a[0] != b[0] else ' (same count, different content)'}")
        src.rollback()
    print(f"verify: {len(tables) - bad}/{len(tables)} tables identical")
    return 0 if bad == 0 else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="astra migrate-db", description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in [("check", cmd_check), ("schema", cmd_schema), ("roles", cmd_roles),
                     ("data", cmd_data), ("verify", cmd_verify)]:
        sub.add_parser(name).set_defaults(fn=fn)
    args = p.parse_args(argv)
    try:
        return args.fn(args)
    except RuntimeError as e:
        print(f"error: {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())

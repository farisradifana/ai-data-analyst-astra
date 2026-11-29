"""Database side of the ETL (as astra_analyst): read state, then write one run in one transaction.

read_state():   registered files, rows in quarantine, primary keys already loaded.
new_files():    files under raw-data not registered yet. A registered name whose checksum changed is
                an error: an ingested file is never read again, so new data must come as a new file.
                Exception, monthly files (decision 2026-11-29): raw-data/<table>_YYYYMM.csv of a transaction
                table may grow during the month. changed_monthly() finds them, prepare_replacements() makes the
                state look as if that month were not loaded yet, and load() first deletes the table's rows
                dated in that month and the file's open quarantine rows, then loads the new version and
                updates the file's checksum. All in the run's one transaction.
                Exception, master files (decision 2026-11-29): a changed file of customers, employees,
                suppliers or products is read again (changed_masters(); its open quarantine rows are
                replaced). Master rows are never deleted: a row whose key is loaded and whose values differ
                is UPDATEd by its key (transform.MASTER_TABLES), new keys are INSERTed.
load():
- etl_run row is committed first (status RUNNING) so a crash stays visible.
- Per table, parents first:
    INSERT the rows that passed (plain INSERT: a key that is already loaded never gets here, it is
      quarantined as DUPLICATE_PRIMARY_KEY or dropped as EXACT_DUPLICATE_ROW), except master updates,
      which UPDATE the loaded row by its key.
    Quarantine rows that passed -> copied to quarantine_archive (GRADUATED) and deleted.
    Quarantine rows that became exact duplicates -> archived (DUPLICATE_DROPPED) and deleted.
    Quarantine rows that still fail -> labels refreshed (rule, columns, depends_on, last check).
    New failing rows -> INSERTed into quarantine; new exact duplicates -> archived directly.
    New files -> dataset.source_file; etl_run_file per file; dq_check_result per rule.
- commit=False leaves the transaction open (caller inspects, then rolls back).
- Any error -> ROLLBACK, etl_run marked FAILED (error class only).
A session advisory lock (lock()) keeps two runs from working on the same state.
"""
from __future__ import annotations

import datetime as dt
import pathlib
import re
import time
from dataclasses import dataclass

from psycopg2.extras import Json, execute_values

from .rules import RULES
from .spec import SPECS
from .transform import MASTER_TABLES, OpenRecord, SourceFile, TableResult, discover, read_source, sha256_file

PAGE = 2000
LOCK_KEY = 730_420_118  # pg advisory lock: one ETL run at a time


# Transaction tables whose monthly file replaces its month, with the date column that defines the month.
MONTH_COLUMN = {"sales_transactions": "transaction_date", "service_orders": "service_date",
                "procurement": "po_date", "inventory": "snapshot_date", "expenses": "expense_date",
                "attendance": "attendance_date"}


@dataclass(frozen=True)
class Replacement:
    """A changed monthly file: its table's rows dated first <= date < end are replaced by the new version.
    A changed master file has no period (first = end = None): no row is deleted, the new version updates
    the rows by key."""
    table: str
    file_name: str
    first: dt.date | None = None
    end: dt.date | None = None


def monthly_period(table: str, file_name: str) -> tuple[dt.date, dt.date] | None:
    """[first day, first day of next month) for raw-data/<table>_YYYYMM.csv of a transaction table."""
    if table not in MONTH_COLUMN:
        return None
    m = re.fullmatch(rf"{re.escape(table)}_(\d{{4}})(\d{{2}})\.csv", file_name, re.IGNORECASE)
    if not m or not 1 <= int(m.group(2)) <= 12:
        return None
    first = dt.date(int(m.group(1)), int(m.group(2)), 1)
    return first, dt.date(first.year + first.month // 12, first.month % 12 + 1, 1)


def changed_monthly(raw_dir: pathlib.Path, registered: dict) -> list[Replacement]:
    out = []
    for table, found in discover(raw_dir).items():
        for name, path in found:
            period = monthly_period(table, name)
            if period and (table, name) in registered and sha256_file(path) != registered[(table, name)]:
                out.append(Replacement(table, name, *period))
    return out


def changed_masters(raw_dir: pathlib.Path, registered: dict) -> list[Replacement]:
    """Registered master files whose content changed: they are read again and update rows by key."""
    return [Replacement(table, name)
            for table, found in discover(raw_dir).items() if table in MASTER_TABLES
            for name, path in found
            if (table, name) in registered and sha256_file(path) != registered[(table, name)]]


def prepare_replacements(conn, replacements: list[Replacement], registered: dict,
                         open_records: dict[str, list[OpenRecord]], db_keys: dict[str, set[str]]) -> None:
    """Change the read state in place as if each month were already removed: the file is new again,
    its quarantine rows are gone and the keys of the table's rows in that month are free."""
    if not replacements:
        return
    with conn.cursor() as cur:
        for r in replacements:
            registered.pop((r.table, r.file_name))
            open_records[r.table] = [o for o in open_records.get(r.table, []) if o.source_file != r.file_name]
            if r.first is None:
                continue  # master file: keys stay loaded, so changed rows become updates
            pk = next(s.pk for s in SPECS if s.name == r.table)
            col = MONTH_COLUMN[r.table]
            cur.execute(f"SELECT {pk} FROM dataset.{r.table} WHERE {col} >= %s AND {col} < %s", (r.first, r.end))
            db_keys[r.table] -= {k for (k,) in cur.fetchall()}
    conn.rollback()


def lock(conn) -> None:
    with conn.cursor() as cur:
        cur.execute("SELECT pg_try_advisory_lock(%s)", (LOCK_KEY,))
        ok = cur.fetchone()[0]
    conn.commit()
    if not ok:
        raise RuntimeError("another ETL run is in progress; try again when it has finished")


def read_state(conn) -> tuple[dict, dict[str, list[OpenRecord]], dict[str, set[str]]]:
    """(registered {(table, name): sha}, open records per table, loaded keys per table)."""
    with conn.cursor() as cur:
        cur.execute("SELECT table_name, file_name, file_sha256 FROM dataset.source_file")
        registered = {(t, n): s for t, n, s in cur.fetchall()}
        cur.execute("SELECT quarantine_id, table_name, source_file, source_row_number, raw_record, corrected_columns "
                    "FROM dataset.quarantine_record ORDER BY table_name, source_file, source_row_number")
        open_records: dict[str, list[OpenRecord]] = {}
        for qid, t, f, line, raw, edited in cur.fetchall():
            open_records.setdefault(t, []).append(OpenRecord(qid, f, line, raw, list(edited or [])))
        keys = {}
        for spec in SPECS:
            cur.execute(f"SELECT {spec.pk} FROM dataset.{spec.name}")
            keys[spec.name] = {k for (k,) in cur.fetchall()}
    conn.rollback()
    return registered, open_records, keys


def existing_rows(conn):
    def fetch(table: str, keys: list[str]) -> dict[str, tuple]:
        spec = next(s for s in SPECS if s.name == table)
        cols = [c.target for c in spec.columns]
        with conn.cursor() as cur:
            cur.execute(f"SELECT {', '.join(cols)} FROM dataset.{table} WHERE {spec.pk} = ANY(%s)", (keys,))
            return {row[cols.index(spec.pk)]: tuple(row) for row in cur.fetchall()}
    return fetch


def new_files(raw_dir: pathlib.Path, registered: dict, log=print) -> dict[str, list[SourceFile]]:
    out: dict[str, list[SourceFile]] = {}
    known_sha = {(t, s) for (t, _), s in registered.items()}
    for table, found in discover(raw_dir).items():
        for name, path in found:
            if (table, name) in registered:
                if sha256_file(path) != registered[(table, name)]:
                    raise RuntimeError(f"{name} changed after it was loaded. Ingested files are never re-read "
                                       f"(only a monthly transaction file raw-data/<table>_YYYYMM.csv or a "
                                       f"master file may change): restore "
                                       f"it, and put new data in a new file raw-data/{table}_<suffix>.csv")
                continue
            src = read_source(table, name, path)
            if (table, src.sha256) in known_sha:
                log(f"  skip {name}: same content as a file already loaded")
                continue
            known_sha.add((table, src.sha256))
            out.setdefault(table, []).append(src)
    return out


# --- writes ----------------------------------------------------------------------------------

def _insert_rows(cur, res: TableResult, run_id: str) -> None:
    rows = [r for r in res.rows if not r.update]
    if not rows:
        return
    spec = res.spec
    cols = [c.target for c in spec.columns] + ["etl_run_id", "source_row_number"]
    data = [tuple(r.row[c.target] for c in spec.columns) + (run_id, r.line) for r in rows]
    execute_values(cur, f"INSERT INTO dataset.{spec.name} ({', '.join(cols)}) VALUES %s", data, page_size=PAGE)


def _update_rows(cur, res: TableResult, run_id: str) -> None:
    """Master rows with a loaded key and new values: UPDATE by key (never DELETE, children point at them)."""
    spec = res.spec
    cols = [c.target for c in spec.columns if c.target != spec.pk]
    sets = ", ".join(f"{c} = %s" for c in cols)
    sql = (f"UPDATE dataset.{spec.name} SET {sets}, etl_run_id = %s, source_row_number = %s, loaded_at = now() "
           f"WHERE {spec.pk} = %s")
    for r in res.updated:
        cur.execute(sql, tuple(r.row[c] for c in cols) + (run_id, r.line, r.row[spec.pk]))
        if cur.rowcount != 1:
            raise RuntimeError(f"{spec.name}: a row to update was not found ({r.source_file} line {r.line})")


def _leave_quarantine(cur, ids: list[int], resolution: str, run_id: str) -> None:
    """Copy to the archive (labels only, no raw values) and delete, in one statement."""
    if not ids:
        return
    cur.execute(
        "WITH gone AS (DELETE FROM dataset.quarantine_record WHERE quarantine_id = ANY(%(ids)s) "
        "  RETURNING quarantine_id, table_name, source_file, source_row_number, record_key, rule_id, issue_code, "
        "            failed_columns, depends_on, corrected_columns, run_id, created_at) "
        "INSERT INTO dataset.quarantine_archive (quarantine_id, table_name, source_file, source_row_number, "
        "  record_key, rule_id, issue_code, failed_columns, depends_on, edited_columns, first_run_id, created_at, "
        "  resolution, resolved_run_id) "
        "SELECT quarantine_id, table_name, source_file, source_row_number, record_key, rule_id, issue_code, "
        "       failed_columns, depends_on, corrected_columns, run_id, created_at, %(res)s, %(run)s FROM gone",
        {"ids": ids, "res": resolution, "run": run_id})
    if cur.rowcount != len(ids):
        raise RuntimeError(f"quarantine changed during the run ({cur.rowcount} of {len(ids)} rows archived)")


def _quarantine(cur, res: TableResult, run_id: str) -> None:
    name = res.spec.name
    _leave_quarantine(cur, res.graduated, "GRADUATED", run_id)
    _leave_quarantine(cur, [q.quarantine_id for q in res.duplicates if q.quarantine_id is not None],
                      "DUPLICATE_DROPPED", run_id)
    if res.still_open:
        execute_values(
            cur, "UPDATE dataset.quarantine_record q SET record_key = v.key, rule_id = v.rule, issue_code = v.code, "
                 "failed_columns = v.cols, depends_on = v.dep, issue_detail = v.detail, "
                 "last_checked_run_id = v.run, last_checked_at = now() "
                 "FROM (VALUES %s) AS v(id, key, rule, code, cols, dep, detail, run) WHERE q.quarantine_id = v.id",
            [(q.quarantine_id, q.record_key, q.rule_id, q.issue_code, q.failed_columns, q.depends_on,
              q.issue_detail, run_id) for q in res.still_open],
            template="(%s::bigint, %s::text, %s::text, %s::text, %s::text[], %s::text, %s::text, %s::uuid)",
            page_size=PAGE)
    if res.new_quarantine:
        execute_values(
            cur, "INSERT INTO dataset.quarantine_record (run_id, table_name, source_file, source_row_number, "
                 "record_key, issue_code, rule_id, failed_columns, depends_on, issue_detail, raw_record, status, "
                 "last_checked_run_id, last_checked_at) VALUES %s",
            [(run_id, name, q.source_file, q.line, q.record_key, q.issue_code, q.rule_id, q.failed_columns,
              q.depends_on, q.issue_detail, Json(q.raw), "OPEN", run_id) for q in res.new_quarantine],
            template="(%s,%s,%s,%s,%s,%s,%s,%s::text[],%s,%s,%s,%s,%s,now())", page_size=PAGE)
    new_dups = [q for q in res.duplicates if q.quarantine_id is None]
    if new_dups:
        execute_values(
            cur, "INSERT INTO dataset.quarantine_archive (table_name, source_file, source_row_number, record_key, "
                 "rule_id, issue_code, failed_columns, depends_on, first_run_id, created_at, resolution, "
                 "resolved_run_id) VALUES %s",
            [(name, q.source_file, q.line, q.record_key, q.rule_id, q.issue_code, q.failed_columns, q.depends_on,
              run_id, "DUPLICATE_DROPPED", run_id) for q in new_dups],
            template="(%s,%s,%s,%s,%s,%s,%s::text[],%s,%s,now(),%s,%s)", page_size=PAGE)


def _replace_month(cur, r: Replacement, log) -> str:
    """Delete what the earlier version of a monthly file stands for. The new version is loaded next.
    A master file deletes only its open quarantine rows: its rows are updated by key."""
    if r.first is None:
        cur.execute("DELETE FROM dataset.quarantine_record WHERE table_name = %s AND source_file = %s",
                    (r.table, r.file_name))
        log(f"  refresh {r.file_name}: {cur.rowcount} quarantine rows removed, rows update by key")
        return f"{r.file_name} read again (-{cur.rowcount} quarantine)"
    col = MONTH_COLUMN[r.table]
    cur.execute(f"DELETE FROM dataset.{r.table} WHERE {col} >= %s AND {col} < %s", (r.first, r.end))
    rows = cur.rowcount
    cur.execute("DELETE FROM dataset.quarantine_record WHERE table_name = %s AND source_file = %s",
                (r.table, r.file_name))
    open_rows = cur.rowcount
    log(f"  replace {r.file_name}: {rows} {r.table} rows of {r.first:%Y-%m} and {open_rows} quarantine rows removed")
    return f"{r.file_name} replaced {r.first:%Y-%m} (-{rows} rows, -{open_rows} quarantine)"


def _audit(cur, res: TableResult, run_id: str, replaced: set[tuple[str, str]] = frozenset()) -> None:
    name = res.spec.name
    for f in res.files:
        if (name, f.name) in replaced:
            cur.execute("UPDATE dataset.source_file SET file_sha256 = %s, rows_read = %s, run_id = %s, "
                        "ingested_at = now() WHERE table_name = %s AND file_name = %s",
                        (f.sha256, f.rows_read, run_id, name, f.name))
            if cur.rowcount != 1:
                raise RuntimeError(f"{f.name}: registration changed during the run")
        else:
            cur.execute("INSERT INTO dataset.source_file (table_name, file_name, file_sha256, rows_read, run_id) "
                        "VALUES (%s,%s,%s,%s,%s)", (name, f.name, f.sha256, f.rows_read, run_id))
        cur.execute("INSERT INTO dataset.etl_run_file (run_id, table_name, file_name, file_sha256, rows_read, "
                    "rows_loaded, rows_quarantined, rows_duplicate) VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
                    (run_id, name, f.name, f.sha256, f.rows_read, f.rows_loaded, f.rows_quarantined,
                     f.rows_duplicate))
    checks = []
    read = sum(f.rows_read for f in res.files)
    if res.files:
        counts = res.rule_counts(new_only=True)
        checks += [(r.lower(), counts.get(r, 0), read,
                    "INFO" if RULES[r].graduation_path == "NOT_NEEDED" else "ERROR")
                   for r in sorted(set(counts) | {"EXACT_DUPLICATE_ROW"})]
    if res.rechecked:
        checks.append(("quarantine_recheck", len(res.still_open), res.rechecked, "INFO"))
    if checks:
        execute_values(cur, "INSERT INTO dataset.dq_check_result (run_id, table_name, check_name, failed_rows, "
                            "checked_rows, severity) VALUES %s",
                       [(run_id, name, c, n, total, sev) for c, n, total, sev in checks])


def load(conn, results: dict[str, TableResult], trigger: str, code_version: str | None, log=print,
         commit: bool = True, replacements: list[Replacement] = ()) -> str:
    with conn.cursor() as cur:
        cur.execute("INSERT INTO dataset.etl_run (trigger_type, code_version) VALUES (%s, %s) RETURNING run_id",
                    (trigger, code_version))
        run_id = cur.fetchone()[0]
    if commit:
        conn.commit()
    log(f"run {run_id} started")
    try:
        with conn.cursor() as cur:
            notes = [_replace_month(cur, r, log) for r in replacements]
            replaced = {(r.table, r.file_name) for r in replacements}
            for spec in SPECS:
                res = results[spec.name]
                t0 = time.perf_counter()
                _insert_rows(cur, res, run_id)
                _update_rows(cur, res, run_id)
                if res.updated:
                    notes.append(f"{spec.name}: {len(res.updated)} rows updated by key")
                _quarantine(cur, res, run_id)
                _audit(cur, res, run_id, replaced)
                log(f"  {spec.name:20} files={len(res.files)} loaded={len(res.rows):>7} "
                    f"graduated={len(res.graduated):>5} in_quarantine={len(res.quarantined):>5} "
                    f"duplicate={len(res.duplicates):>4} updated={len(res.updated):>4} {time.perf_counter() - t0:5.1f}s")
            cur.execute("UPDATE dataset.etl_run SET status = 'SUCCEEDED', finished_at = now(), notes = %s "
                        "WHERE run_id = %s", ("; ".join(notes)[:2000] or None, run_id))
        if commit:
            conn.commit()
    except Exception as exc:
        conn.rollback()
        if not commit:
            raise
        with conn.cursor() as cur:
            cur.execute("UPDATE dataset.etl_run SET status = 'FAILED', finished_at = now(), notes = %s "
                        "WHERE run_id = %s", (f"error: {type(exc).__name__}", run_id))
        conn.commit()
        raise
    return run_id

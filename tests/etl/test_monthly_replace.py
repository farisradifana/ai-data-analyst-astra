"""Monthly files raw-data/<table>_YYYYMM.csv replace their month when they change (decision 2026-11-29)."""
import csv
import datetime as dt

import pytest

from astra_etl.transform import OpenRecord, sha256_file

from .test_qa_cases import load  # installs the psycopg2 stub the test venv needs
from .test_transform import HEADERS, _write

Replacement, changed_monthly = load.Replacement, load.changed_monthly
monthly_period, prepare_replacements = load.monthly_period, load.prepare_replacements


def test_monthly_period_rolls_over_the_year():
    assert monthly_period("sales_transactions", "sales_transactions_202611.csv") == (dt.date(2026, 11, 1),
                                                                                       dt.date(2026, 12, 1))
    assert monthly_period("expenses", "expenses_202612.csv") == (dt.date(2026, 12, 1), dt.date(2027, 1, 1))
    assert monthly_period("attendance", "attendance_202701.csv") == (dt.date(2027, 1, 1), dt.date(2027, 2, 1))


@pytest.mark.parametrize("table,name", [
    ("customers", "customers_202611.csv"),                     # masters never replace a month
    ("sales_transactions", "sales_transactions_202613.csv"),   # no month 13
    ("sales_transactions", "sales_transactions_20261128.csv"),  # daily file
    ("sales_transactions", "sales_transactions/202611.csv"),   # sub-folder file
    ("sales_transactions", "sales_transactions.csv"),
])
def test_monthly_period_only_for_transaction_monthly_files(table, name):
    assert monthly_period(table, name) is None


def _add(raw, name, table):
    with (raw / name).open("w", encoding="utf-8", newline="") as f:
        csv.writer(f).writerow(HEADERS[table])
    return raw / name


def test_changed_monthly_finds_only_changed_registered_monthly_files(tmp_path):
    _write(tmp_path)
    month = _add(tmp_path, "sales_transactions_202611.csv", "sales_transactions")
    same = _add(tmp_path, "expenses_202611.csv", "expenses")
    _add(tmp_path, "inventory_202611.csv", "inventory")                       # not registered: plain new file
    registered = {("sales_transactions", "sales_transactions_202611.csv"): "0" * 64,
                  ("expenses", "expenses_202611.csv"): sha256_file(same)}
    assert changed_monthly(tmp_path, registered) == [
        Replacement("sales_transactions", month.name, dt.date(2026, 11, 1), dt.date(2026, 12, 1))]


def test_changed_non_monthly_file_still_stops_the_run(tmp_path):
    _write(tmp_path)
    _add(tmp_path, "sales_transactions_20261128.csv", "sales_transactions")
    with pytest.raises(RuntimeError, match="changed after it was loaded"):
        load.new_files(tmp_path, {("sales_transactions", "sales_transactions_20261128.csv"): "0" * 64},
                       log=lambda *a: None)


class FakeCursor:
    def __init__(self, fetch=(), rowcounts=()):
        self.sql, self._fetch, self._rc = [], list(fetch), list(rowcounts)
        self.rowcount = 0

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def execute(self, sql, params=None):
        self.sql.append((sql, params))
        self.rowcount = self._rc.pop(0) if self._rc else 1

    def fetchall(self):
        return self._fetch.pop(0)


class FakeConn:
    def __init__(self, cur):
        self.cur, self.rolled_back = cur, False

    def cursor(self):
        return self.cur

    def rollback(self):
        self.rolled_back = True


def test_prepare_replacements_makes_the_month_look_unloaded():
    r = Replacement("sales_transactions", "sales_transactions_202611.csv", dt.date(2026, 11, 1), dt.date(2026, 12, 1))
    registered = {(r.table, r.file_name): "a" * 64, ("sales_transactions", "sales_transactions.csv"): "b" * 64}
    keep = OpenRecord(1, "sales_transactions.csv", 2, {})
    open_records = {r.table: [keep, OpenRecord(2, r.file_name, 3, {})]}
    db_keys = {r.table: {"SAL1", "SAL2", "SAL3"}}
    conn = FakeConn(FakeCursor(fetch=[[("SAL2",), ("SAL3",)]]))
    prepare_replacements(conn, [r], registered, open_records, db_keys)
    assert list(registered) == [("sales_transactions", "sales_transactions.csv")]
    assert open_records[r.table] == [keep]
    assert db_keys[r.table] == {"SAL1"}
    sql, params = conn.cur.sql[0]
    assert "transaction_date >= %s AND transaction_date < %s" in sql and params == (r.first, r.end)
    assert conn.rolled_back


def test_replace_month_deletes_one_month_and_the_file_quarantine():
    r = Replacement("expenses", "expenses_202612.csv", dt.date(2026, 12, 1), dt.date(2027, 1, 1))
    cur = FakeCursor(rowcounts=[465, 3])
    note = load._replace_month(cur, r, log=lambda *a: None)
    (rows_sql, rows_p), (q_sql, q_p) = cur.sql
    assert rows_sql.startswith("DELETE FROM dataset.expenses WHERE expense_date >= %s AND expense_date < %s")
    assert rows_p == (dt.date(2026, 12, 1), dt.date(2027, 1, 1))
    assert q_sql.startswith("DELETE FROM dataset.quarantine_record") and q_p == ("expenses", "expenses_202612.csv")
    assert note == "expenses_202612.csv replaced 2026-12 (-465 rows, -3 quarantine)"


def test_audit_updates_the_registration_of_a_replaced_file():
    from astra_etl.spec import SPEC_BY_NAME
    from astra_etl.transform import TableResult

    class F:
        name, sha256, rows_read, rows_loaded, rows_quarantined, rows_duplicate = (
            "expenses_202611.csv", "c" * 64, 10, 9, 1, 0)

    res = TableResult(spec=SPEC_BY_NAME["expenses"])
    res.files.append(F())
    cur = FakeCursor()
    load._audit(cur, res, "run", {("expenses", "expenses_202611.csv")})
    assert cur.sql[0][0].startswith("UPDATE dataset.source_file SET file_sha256")
    assert cur.sql[1][0].startswith("INSERT INTO dataset.etl_run_file")

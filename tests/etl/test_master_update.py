"""Master files update rows by key; master rows are never deleted (decision 2026-11-29)."""
from astra_etl.spec import SPEC_BY_NAME
from astra_etl.transform import Loaded, OpenRecord, SourceFile, TableResult, sha256_file, transform

from .test_monthly_replace import FakeConn, FakeCursor
from .test_qa_cases import load  # installs the psycopg2 stub the test venv needs
from .test_transform import HEADERS, _write

PRD = dict(zip(HEADERS["products"], ["PRD00001", "pad", "Autoparts", "pcs", "120", "80", "Y"]))
LOADED_PRD = ("PRD00001", "PAD", "AUTOPARTS", "PCS", 100, 80, True)  # different list_price


def _existing(rows):
    return lambda table, keys: {k: v for k, v in rows.get(table, {}).items() if k in keys}


def _sale(tid):
    return dict(zip(HEADERS["sales_transactions"],
                    [tid, "08/07/2024", "", "PRD00001", "", "Sunter", "1", "1000", "0", "cash", "pending"]))


def test_master_row_with_loaded_key_and_new_values_is_an_update():
    files = {"products": [SourceFile("products", "products_202612.csv", "a" * 64, ((2, PRD),))]}
    db = {"products": {"PRD00001"}}
    # compare with whatever the cleaner makes of the row: only list_price differs from the loaded row
    res = transform(files, {}, db, lambda t, keys: {"PRD00001": ("PRD00001",)})["products"]
    assert [(r.row["product_id"], r.update) for r in res.rows] == [("PRD00001", True)]
    assert not res.quarantined and res.files[0].rows_loaded == 1
    assert len(res.updated) == 1


def test_same_values_stay_a_duplicate_not_an_update():
    files = {"products": [SourceFile("products", "products_202612.csv", "a" * 64, ((2, PRD),))]}
    first = transform(files)["products"].rows[0].row
    same = tuple(first[c.target] for c in SPEC_BY_NAME["products"].columns)
    res = transform(files, {}, {"products": {"PRD00001"}}, _existing({"products": {"PRD00001": same}}))["products"]
    assert not res.rows and [q.rule_id for q in res.duplicates] == ["EXACT_DUPLICATE_ROW"]


def test_quarantined_master_row_keeps_the_strict_rule():
    opened = {"products": [OpenRecord(7, "products.csv", 3, PRD)]}
    res = transform({}, opened, {"products": {"PRD00001"}}, _existing({"products": {"PRD00001": LOADED_PRD}}))
    q = res["products"].quarantined
    assert [(x.rule_id, x.quarantine_id) for x in q] == [("DUPLICATE_PRIMARY_KEY", 7)]
    assert not res["products"].rows


def test_transaction_row_with_loaded_key_stays_strict():
    files = {"sales_transactions": [SourceFile("sales_transactions", "sales_transactions_20261201.csv", "b" * 64,
                                               ((2, _sale("SAL00000009")),))]}
    db = {"sales_transactions": {"SAL00000009"}, "products": {"PRD00001"}}
    res = transform(files, {}, db, lambda t, keys: {"SAL00000009": ("other",)})["sales_transactions"]
    assert not res.rows and [q.rule_id for q in res.quarantined] == ["DUPLICATE_PRIMARY_KEY"]


def test_changed_masters_finds_changed_registered_master_files(tmp_path):
    _write(tmp_path)
    same = tmp_path / "suppliers.csv"
    registered = {("customers", "customers.csv"): "0" * 64, ("suppliers", "suppliers.csv"): sha256_file(same),
                  ("sales_transactions", "sales_transactions.csv"): "0" * 64}   # not a master
    assert load.changed_masters(tmp_path, registered) == [load.Replacement("customers", "customers.csv")]


def test_prepare_master_refresh_keeps_keys_and_drops_the_file_quarantine():
    r = load.Replacement("customers", "customers.csv")
    registered = {(r.table, r.file_name): "a" * 64}
    keep = OpenRecord(1, "customers_202611.csv", 2, {})
    open_records = {"customers": [keep, OpenRecord(2, "customers.csv", 5, {})]}
    db_keys = {"customers": {"CUS000001"}}
    conn = FakeConn(FakeCursor())
    load.prepare_replacements(conn, [r], registered, open_records, db_keys)
    assert registered == {} and open_records["customers"] == [keep]
    assert db_keys == {"customers": {"CUS000001"}} and conn.cur.sql == []


def test_replace_master_deletes_only_its_quarantine_rows():
    cur = FakeCursor(rowcounts=[4])
    note = load._replace_month(cur, load.Replacement("products", "products.csv"), log=lambda *a: None)
    assert len(cur.sql) == 1 and cur.sql[0][0].startswith("DELETE FROM dataset.quarantine_record")
    assert note == "products.csv read again (-4 quarantine)"


def test_update_rows_updates_by_key_and_insert_skips_updates(monkeypatch):
    spec = SPEC_BY_NAME["products"]
    row = {c.target: f"v_{c.target}" for c in spec.columns}
    res = TableResult(spec=spec, rows=[Loaded("products_202612.csv", 2, row, None, True),
                                       Loaded("products_202612.csv", 3, dict(row, product_id="PRD9"), None, False)])
    cur = FakeCursor()
    load._update_rows(cur, res, "run")
    (sql, params), = cur.sql
    assert sql.startswith("UPDATE dataset.products SET product_name = %s") and sql.endswith("WHERE product_id = %s")
    assert "product_id = %s," not in sql and params[-3:] == ("run", 2, "v_product_id")
    calls = []
    monkeypatch.setattr(load, "execute_values", lambda c, q, data, **k: calls.append(data))
    load._insert_rows(cur, res, "run")
    assert [d[0] for d in calls[0]] == ["PRD9"]

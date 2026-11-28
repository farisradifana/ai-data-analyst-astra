"""Offline checks for the Supabase project move (doc 38). No database, no network."""
import base64
import hashlib
import hmac

import pytest

from astra_etl import supabase_migrate as m


def test_migration_files_sorted_and_named():
    files = m.migration_files()
    assert files, "sql/migrations is empty"
    assert [f.name for f in files] == sorted(f.name for f in files)
    assert m.migration_version_name(files[0]) == ("20261117090000", "astra_roles")


def test_own_transaction_detection():
    assert m.has_own_transaction("-- x\nBEGIN;\nUPDATE a SET b = 1;\nCOMMIT;\n")
    assert not m.has_own_transaction("CREATE TABLE a (b int);\n-- BEGIN; in a comment mid-line")


def test_scram_verifier_matches_postgres_format():
    salt = b"0123456789abcdef"
    v = m.scram_verifier("s3cret", salt=salt, iterations=4096)
    head, keys = v.split("$", 1)[1].split("$")
    assert v.startswith("SCRAM-SHA-256$4096:")
    assert head == "4096:" + base64.b64encode(salt).decode()
    stored, server = (base64.b64decode(x) for x in keys.split(":"))
    salted = hashlib.pbkdf2_hmac("sha256", b"s3cret", salt, 4096)
    assert stored == hashlib.sha256(hmac.new(salted, b"Client Key", hashlib.sha256).digest()).digest()
    assert server == hmac.new(salted, b"Server Key", hashlib.sha256).digest()
    assert "s3cret" not in v
    with pytest.raises(ValueError):
        m.scram_verifier("")


def test_fk_order_parents_first_and_self_reference_ignored():
    tables = ["sales", "customers", "etl_run", "employees"]
    edges = [("sales", "customers"), ("sales", "employees"), ("customers", "etl_run"),
             ("employees", "etl_run"), ("employees", "employees")]
    order = m.fk_order(tables, edges)
    assert order.index("etl_run") < order.index("customers") < order.index("sales")
    assert order.index("employees") < order.index("sales")
    with pytest.raises(RuntimeError):
        m.fk_order(["a", "b"], [("a", "b"), ("b", "a")])


GOOD = {"TARGET_SUPABASE_PROJECT_REF": "abcdefghijklmnopqrst", "SUPABASE_PROJECT_REF": "zzzzzzzzzzzzzzzzzzzz",
        "TARGET_DATABASE_HOST": "aws-0-ap-southeast-1.pooler.supabase.com", "TARGET_DB_PASSWORD": "x"}


def test_target_settings_accepts_valid():
    t = m.target_settings(GOOD)
    assert t["port"] == "5432" and t["ref"] == GOOD["TARGET_SUPABASE_PROJECT_REF"]


@pytest.mark.parametrize("change", [
    {"TARGET_DB_PASSWORD": ""},
    {"TARGET_SUPABASE_PROJECT_REF": "https://abcdefghijklmnopqrst.supabase.co"},
    {"TARGET_SUPABASE_PROJECT_REF": "zzzzzzzzzzzzzzzzzzzz"},  # same as the old project
    {"TARGET_DATABASE_HOST": "db.abcdefghijklmnopqrst.supabase.co"},
    {"TARGET_DATABASE_HOST": "evil.example.com"},
])
def test_target_settings_rejects(change):
    with pytest.raises(RuntimeError):
        m.target_settings({**GOOD, **change})


def test_identifier_quoting_rejects_injection():
    assert m.q("sales_transactions") == '"sales_transactions"'
    for bad in ['x"; DROP TABLE y; --', "Upper", "a b", ""]:
        with pytest.raises(RuntimeError):
            m.q(bad)


def test_failure_hint_never_echoes_message():
    e = Exception('connection to server at "aws-1-x.pooler.supabase.com" failed: '
                  'FATAL: password authentication failed for user "postgres.abc"')
    hint = m.failure_hint(e)
    assert "TARGET_DB_PASSWORD" in hint and "pooler" not in hint and "postgres." not in hint
    assert m.failure_hint(Exception("something else at host h")) == ""

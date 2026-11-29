"""Raw-data change check for the file-watch job (decision 2026-11-29)."""
import os
import time

from astra_etl import watch

from .test_transform import _write

OLD = time.time() - 10 * 60  # one fixed "written long ago" time for these tests


def _all_old(raw):
    """Give every CSV the same old modification time; a changed size still shows as a change."""
    for p in raw.rglob("*.csv"):
        os.utime(p, (OLD, OLD))


def test_first_check_sees_every_file_as_changed(tmp_path):
    raw, state = tmp_path / "raw", tmp_path / "state"
    raw.mkdir()
    _write(raw)
    _all_old(raw)
    code, names = watch.check(raw, state)
    assert code == watch.CHANGED and "sales_transactions.csv" in names
    assert (state / "raw_state.pending.json").is_file() and not (state / "raw_state.json").exists()


def test_no_change_after_save(tmp_path):
    raw, state = tmp_path / "raw", tmp_path / "state"
    raw.mkdir()
    _write(raw)
    _all_old(raw)
    watch.check(raw, state)
    assert watch.save(state)
    assert watch.check(raw, state) == (watch.UNCHANGED, [])
    assert not watch.save(state)  # nothing pending any more


def test_new_and_edited_files_count_but_other_folders_do_not(tmp_path):
    raw, state = tmp_path / "raw", tmp_path / "state"
    raw.mkdir()
    _write(raw)
    _all_old(raw)
    watch.check(raw, state)
    watch.save(state)
    (raw / "_original_2026-11").mkdir()
    (raw / "_original_2026-11" / "sales_transactions_202611.csv").write_text("x\n", encoding="utf-8")
    (raw / "notes.csv").write_text("x\n", encoding="utf-8")
    _all_old(raw)
    assert watch.check(raw, state)[0] == watch.UNCHANGED
    new = raw / "expenses_202611.csv"
    new.write_text((raw / "expenses.csv").read_text(encoding="utf-8"), encoding="utf-8")
    with (raw / "sales_transactions.csv").open("a", encoding="utf-8") as f:
        f.write("\n")
    _all_old(raw)
    code, names = watch.check(raw, state)
    assert code == watch.CHANGED and names == ["expenses_202611.csv", "sales_transactions.csv"]


def test_waits_while_a_file_is_still_being_written(tmp_path):
    raw, state = tmp_path / "raw", tmp_path / "state"
    raw.mkdir()
    _write(raw)
    _all_old(raw)
    watch.check(raw, state)
    watch.save(state)
    (raw / "expenses_202611.csv").write_text((raw / "expenses.csv").read_text(encoding="utf-8"), encoding="utf-8")
    code, names = watch.check(raw, state, settle_s=120)
    assert code == watch.SETTLING and names == ["expenses_202611.csv"]
    assert not (state / "raw_state.pending.json").exists()
    assert watch.check(raw, state, settle_s=120, now_ns=time.time_ns() + 121 * 10**9)[0] == watch.CHANGED


def test_main_exit_codes(tmp_path, capsys):
    raw, state = tmp_path / "raw", tmp_path / "state"
    raw.mkdir()
    _write(raw)
    _all_old(raw)
    args = ["--raw-dir", str(raw), "--state-dir", str(state)]
    assert watch.main(["check", *args]) == 0
    assert watch.main(["save", "--state-dir", str(state)]) == 0
    assert watch.main(["check", *args]) == 3
    assert "no change" in capsys.readouterr().out

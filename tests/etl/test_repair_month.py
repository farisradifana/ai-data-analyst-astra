"""scripts/repair_month.py: rebuilt month files keep the base formats, ids and volume."""
import datetime as dt
import importlib.util
import pathlib
import random

_PATH = pathlib.Path(__file__).resolve().parents[2] / "scripts" / "repair_month.py"
_spec = importlib.util.spec_from_file_location("repair_month", _PATH)
rm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rm)


def test_render_keeps_source_format():
    day = dt.date(2026, 11, 5)
    assert rm.render(day, "2025-03-09") == "2026-11-05"
    assert rm.render(day, "2025/03/09") == "2026/11/05"
    assert rm.render(day, "09/03/2025") == "05/11/2026"
    assert rm.render(day, "03-09-2025") == "11-05-2026"


def test_next_ids_continue_base_scheme():
    assert rm.next_ids(["SAL00000009", "SAL00000010", "junk"], 2) == ["SAL00000011", "SAL00000012"]
    assert rm.next_ids(["PO0030000"], 1) == ["PO0030001"]


def _base():
    rows, d = [], dt.date(2025, 11, 1)
    while d < dt.date(2026, 11, 1):
        for i in range(3):
            rows.append({"po_id": f"PO{len(rows) + 1:07d}", "po_date": d.strftime("%d/%m/%Y"),
                         "expected_delivery_date": (d + dt.timedelta(7)).isoformat(), "x": str(i)})
        d += dt.timedelta(1)
    rows.append({"po_id": "PO0005000", "po_date": "not a date", "expected_delivery_date": "", "x": "0"})
    return rows


def test_rebuild_moves_rows_into_the_month(monkeypatch):
    monkeypatch.setitem(rm.TABLES, "t", ("po_date", ("expected_delivery_date",)))
    base = _base()
    days = [dt.date(2026, 11, 1), dt.date(2026, 11, 2)]
    out = rm.rebuild("t", base, ["po_id", "po_date", "expected_delivery_date", "x"], days, random.Random(1))
    assert len(out) == 6                                         # 3 rows a day in the base
    assert {rm.parse(r["po_date"]) for r in out} == set(days)
    assert all("/" in r["po_date"] for r in out)                 # same format as the source rows
    assert all(rm.parse(r["expected_delivery_date"]) - rm.parse(r["po_date"]) == dt.timedelta(7) for r in out)
    assert [r["po_id"] for r in out] == [f"PO{i:07d}" for i in range(5001, 5007)]
    again = rm.rebuild("t", base, ["po_id", "po_date", "expected_delivery_date", "x"], days, random.Random(1))
    assert out == again                                          # deterministic for a seed

r"""Rebuild a month of transaction files so they match the base data (SYNTHETIC data only).

Why: the delivered November 2026 files (raw-data\<table>_202611.csv) came from a different generator
(about 95x the daily volume, prices about 6% of list price, 4 of 6 branches, only the first 2,000 customers,
other ID scheme, other category mix). See docs/21-change-log.md, 2026-11-29.

How, per transaction table:
  1. the days come from the original file (the dates it covers in that month);
  2. rows per day: the row count of a random day in the 12 months before the month (base file);
  3. each row is a random base row of those 12 months, moved to the target day, its date kept in the
     same one of the four source formats; a second date column moves by the same number of days;
     a date the cleaner cannot read stays as it is (it is quarantined, like in the base file);
  4. new primary keys continue the base scheme (e.g. SAL00220001).
Master files (customers, employees, products, suppliers) are not rebuilt: the delivered ones only re-send
existing ids with other values, so they stay with the originals.

Deterministic: the same --seed and inputs give the same files. Read-only on the originals and base files.

  python scripts\repair_month.py --month 2026-11 [--seed 20261129] [--raw-dir raw-data]
      [--originals raw-data\_original_2026-11] [--force]
  python scripts\repair_month.py --month 2026-11 --append-day 2026-11-28
      adds the rows of one more day to the rebuilt files already in --raw-dir (ids continue after them;
      the random stream is seeded with --seed and the day, so a rerun gives the same rows). A file that was
      already loaded must then be unregistered in dataset.source_file before the ETL reads it again; rows
      already loaded or in quarantine come back as EXACT_DUPLICATE_ROW and are not loaded twice.
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import pathlib
import random
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from astra_etl import clean  # noqa: E402

# table -> (date column, other date columns moved by the same offset)
TABLES = {
    "sales_transactions": ("transaction_date", ()),
    "service_orders": ("service_date", ()),
    "procurement": ("po_date", ("expected_delivery_date",)),
    "inventory": ("snapshot_date", ()),
    "attendance": ("attendance_date", ()),
    "expenses": ("expense_date", ()),
}
_FORMATS = (
    (re.compile(r"\d{4}-\d{1,2}-\d{1,2}"), "{y:04d}-{m:02d}-{d:02d}"),
    (re.compile(r"\d{4}/\d{1,2}/\d{1,2}"), "{y:04d}/{m:02d}/{d:02d}"),
    (re.compile(r"\d{1,2}/\d{1,2}/\d{4}"), "{d:02d}/{m:02d}/{y:04d}"),
    (re.compile(r"\d{1,2}-\d{1,2}-\d{4}"), "{m:02d}-{d:02d}-{y:04d}"),
)
_ID = re.compile(r"([A-Za-z]+)(\d+)")


def parse(v: str) -> dt.date | None:
    try:
        return clean.date(v)
    except clean.CleanError:
        return None


def render(day: dt.date, like: str) -> str:
    """`day` written in the same source format as `like`."""
    s = like.strip()
    for rx, fmt in _FORMATS:
        if rx.fullmatch(s):
            return fmt.format(y=day.year, m=day.month, d=day.day)
    raise ValueError(f"unknown date format: {like!r}")


def next_ids(keys, n: int) -> list[str]:
    """n new keys after the largest existing one, same prefix and width."""
    parsed = [m.groups() for m in (_ID.fullmatch(k.strip()) for k in keys) if m]
    prefix = collections.Counter(p for p, _ in parsed).most_common(1)[0][0]
    width = collections.Counter(len(d) for p, d in parsed if p == prefix).most_common(1)[0][0]
    start = max(int(d) for p, d in parsed if p == prefix) + 1
    if len(str(start + n - 1)) > width:
        raise ValueError(f"{prefix}: {n} new ids do not fit in {width} digits")
    return [f"{prefix}{i:0{width}d}" for i in range(start, start + n)]


def read(path: pathlib.Path) -> tuple[list[str], list[dict]]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        r = csv.DictReader(f)
        return list(r.fieldnames or []), list(r)


def rebuild(table: str, base_rows: list[dict], header: list[str], days: list[dt.date],
            rng: random.Random, taken: list[str] = ()) -> list[dict]:
    date_col, moved = TABLES[table]
    first = min(days).replace(day=1)
    window_start = first.replace(year=first.year - 1)
    window = [(d, r) for r in base_rows if (d := parse(r[date_col])) and window_start <= d < first]
    if not window:
        raise ValueError(f"{table}: no base rows in the 12 months before {first}")
    per_day = collections.Counter(d for d, _ in window)
    counts = [per_day.get(window_start + dt.timedelta(i), 0) for i in range((first - window_start).days)]
    out: list[dict] = []
    for day in days:
        for src_day, src in rng.sample(window, min(rng.choice(counts), len(window))):
            row = dict(src)
            row[date_col] = render(day, src[date_col])
            for col in moved:
                other = parse(src[col])
                if other is not None:
                    row[col] = render(other + (day - src_day), src[col])
            out.append(row)
    pk = header[0]
    for row, key in zip(out, next_ids([r[pk] for r in base_rows] + list(taken), len(out))):
        row[pk] = key
    return out


def append_day(raw: pathlib.Path, tag: str, month: tuple[int, int], day: dt.date, seed: int) -> int:
    if (day.year, day.month) != month:
        print(f"--append-day {day} is not in month {tag}", file=sys.stderr)
        return 2
    for table, (date_col, _) in TABLES.items():
        dst = raw / f"{table}_{tag}.csv"
        if not dst.is_file():
            print(f"{table:20} {dst} missing; run the rebuild first", file=sys.stderr)
            return 1
        header, rows = read(dst)
        if any(parse(r[date_col]) == day for r in rows):
            print(f"{table:20} {dst.name} already has {day}; nothing added")
            continue
        _, base_rows = read(raw / f"{table}.csv")
        rng = random.Random(f"{seed}:{table}:{day.isoformat()}")
        new = rebuild(table, base_rows, header, [day], rng, taken=[r[header[0]] for r in rows])
        with dst.open("a", encoding="utf-8", newline="") as f:
            csv.DictWriter(f, fieldnames=header, lineterminator="\n").writerows(new)
        print(f"{table:20} +{len(new):>4} rows for {day} -> {len(rows) + len(new)} rows "
              f"({new[0][header[0]]}..{new[-1][header[0]]})")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="repair_month")
    ap.add_argument("--month", required=True, help="YYYY-MM")
    ap.add_argument("--seed", type=int, default=20261129)
    ap.add_argument("--raw-dir", default=str(ROOT / "raw-data"))
    ap.add_argument("--originals", help=r"folder with the delivered files (default raw-data\_original_YYYY-MM)")
    ap.add_argument("--force", action="store_true", help="overwrite rebuilt files already in --raw-dir")
    ap.add_argument("--append-day", help="YYYY-MM-DD: append this day to the rebuilt files in --raw-dir")
    a = ap.parse_args(argv)
    if not re.fullmatch(r"\d{4}-\d{2}", a.month):
        ap.error("--month must be YYYY-MM")
    y, m = map(int, a.month.split("-"))
    tag = f"{y:04d}{m:02d}"
    raw = pathlib.Path(a.raw_dir)
    orig = pathlib.Path(a.originals) if a.originals else raw / f"_original_{a.month}"
    if a.append_day:
        return append_day(raw, tag, (y, m), dt.date.fromisoformat(a.append_day), a.seed)
    rng = random.Random(a.seed)
    for table, (date_col, _) in TABLES.items():
        src = orig / f"{table}_{tag}.csv"
        dst = raw / f"{table}_{tag}.csv"
        if not src.is_file():
            print(f"{table:20} skipped (no {src.name} in {orig})")
            continue
        if dst.exists() and not a.force:
            print(f"{table:20} {dst} exists; use --force to overwrite", file=sys.stderr)
            return 1
        _, orig_rows = read(src)
        days = sorted({d for r in orig_rows if (d := parse(r[date_col])) and (d.year, d.month) == (y, m)})
        header, base_rows = read(raw / f"{table}.csv")
        rows = rebuild(table, base_rows, header, days, rng)
        with dst.open("w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=header, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        print(f"{table:20} {len(orig_rows):>7} delivered -> {len(rows):>6} rebuilt over {len(days)} days "
              f"({days[0]}..{days[-1]})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

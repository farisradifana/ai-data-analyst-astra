"""Raw-data change check for the file-watch job (decision 2026-11-29).

    python -m astra_etl.watch check   exit 0: the ETL files changed since the last saved state
                                      exit 3: no change      exit 4: a file changed in the last minutes (wait)
    python -m astra_etl.watch save    the state seen by the last `check` becomes the saved state

The state is the name, size and modification time of every file the ETL reads (transform.discover),
so files in other folders (e.g. raw-data/_original_2026-11/) do not count. Nothing is read from the files
and nothing goes to the database. State files: logs/etl/raw_state.json and raw_state.pending.json.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys
import time

from .transform import discover

ROOT = pathlib.Path(__file__).resolve().parents[2]
CHANGED, UNCHANGED, SETTLING = 0, 3, 4


def snapshot(raw_dir: pathlib.Path) -> dict[str, list[int]]:
    """{relative file name: [size, mtime_ns]} for every file the ETL would read."""
    out: dict[str, list[int]] = {}
    for files in discover(raw_dir).values():
        for name, path in files:
            st = path.stat()
            out[name] = [st.st_size, st.st_mtime_ns]
    return out


def _read(path: pathlib.Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def check(raw_dir: pathlib.Path, state_dir: pathlib.Path, settle_s: int = 120,
          now_ns: int | None = None) -> tuple[int, list[str]]:
    """Compare the files with the saved state. Writes the pending state when something changed and
    nothing was written in the last `settle_s` seconds. Returns (exit code, changed names)."""
    now_ns = time.time_ns() if now_ns is None else now_ns
    snap = snapshot(raw_dir)
    saved = _read(state_dir / "raw_state.json") or {}
    changed = sorted(n for n, v in snap.items() if saved.get(n) != v)
    if not changed:
        return UNCHANGED, []
    newest = max(snap[n][1] for n in changed)
    if now_ns - newest < settle_s * 1_000_000_000:
        return SETTLING, changed
    state_dir.mkdir(parents=True, exist_ok=True)
    (state_dir / "raw_state.pending.json").write_text(json.dumps(snap, sort_keys=True), encoding="utf-8")
    return CHANGED, changed


def save(state_dir: pathlib.Path) -> bool:
    """Make the pending state the saved state. False when there is no pending state."""
    pending = state_dir / "raw_state.pending.json"
    if _read(pending) is None:
        return False
    pending.replace(state_dir / "raw_state.json")
    return True


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="astra etl-watch")
    ap.add_argument("action", choices=["check", "save"])
    ap.add_argument("--raw-dir", type=pathlib.Path, default=ROOT / "raw-data")
    ap.add_argument("--state-dir", type=pathlib.Path, default=ROOT / "logs" / "etl")
    ap.add_argument("--settle-seconds", type=int, default=120, choices=range(0, 3601), metavar="0..3600")
    a = ap.parse_args(argv)
    if a.action == "save":
        ok = save(a.state_dir)
        print("raw-data state saved" if ok else "no pending raw-data state")
        return 0
    code, names = check(a.raw_dir, a.state_dir, a.settle_seconds)
    shown = ", ".join(names[:5]) + (f" (+{len(names) - 5} more)" if len(names) > 5 else "")
    print({CHANGED: f"changed: {shown}", UNCHANGED: "no change",
           SETTLING: f"still being written: {shown}"}[code])
    return code


if __name__ == "__main__":
    sys.exit(main())

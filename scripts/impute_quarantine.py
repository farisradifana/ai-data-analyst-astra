r"""Fill or fix open quarantine rows with estimated values (SYNTHETIC data only; owner request 2026-12-01).

Each change is the same edit as `.\astra fix set`: the value changes inside dataset.quarantine_record and the old
value is logged in dataset.quarantine_edit with the reason "estimate (impute_quarantine): <rule>". The next
`.\astra etl` rechecks the rows and loads the ones that now pass. Rows waiting for a quarantined parent
(ORPHAN_PARENT_QUARANTINED) are not edited: they load with their parent.

Estimates (all deterministic; a "stable pick" chooses from the candidates by a hash of the row key):
  products.list_price (TBD, negative)       standard_cost x median list/cost ratio of loaded products of the
                                            category; no usable cost: category median list price
  sales_transactions.quantity               "two" -> 2, negative -> its absolute value, 0 -> the most common
                                            quantity of that product in loaded sales (else of all sales)
  inventory.quantity_on_hand (blank, N/A,   quantity of the same product x warehouse at the nearest loaded
    negative)                               snapshot; else median of the product; else median of all
  expenses.amount (blank, unknown,          median amount of loaded expenses of the same department x
    negative)                               category; else of the category
  attendance.employee_id (blank, unknown)   stable pick of an ACTIVE employee of the branch with no
                                            attendance that day
  sales_transactions.product_id             loaded product whose list price is closest to the row's unit price
  sales_transactions.customer_id            stable pick of a customer who bought at that branch
  sales_transactions.employee_id            stable pick of an employee with sales at that branch
  service_orders.product_id                 latest product the customer bought; else stable pick of a product
                                            serviced at that branch
  service_orders.customer_id                stable pick of a customer who bought that product; else of one
                                            serviced at that branch
  service_orders.technician_employee_id     stable pick of a technician of that branch
  procurement.product_id                    product of the supplier whose standard cost is closest to the row's
                                            unit cost (else of all products)
  procurement.supplier_id                   most-used supplier of the product (tie: lowest id), as in
                                            migration 20261128090000
  procurement.buyer_employee_id             most frequent buyer of the product; else of the supplier; else overall

  python scripts\impute_quarantine.py            dry run: counts and examples, writes nothing
  python scripts\impute_quarantine.py --apply    saves the edits (as astra_analyst), one transaction
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import statistics
import sys
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from astra_etl import clean  # noqa: E402
from astra_etl.db import connect  # noqa: E402

BRANCHES = frozenset({"BEKASI", "SUNTER", "SURABAYA", "CAKUNG", "TANGERANG", "BANDUNG"})
DEPARTMENTS = frozenset({"SALES", "SERVICE", "PROCUREMENT", "WAREHOUSE", "HR", "FINANCE", "AFTER SALES"})
EXP_CATEGORIES = frozenset({"TRAINING", "TRAVEL", "MARKETING", "MAINTENANCE", "UTILITIES", "OFFICE SUPPLIES"})
PRD_CATEGORIES = frozenset({"POWERGEN", "FLEETCARE", "ASTRAMOBIL", "MOTOPRIMA", "AUTOPARTS"})
REASON = "estimate (impute_quarantine): "


def _try(fn, *a, **k):
    try:
        return fn(*a, **k)
    except (clean.CleanError, ValueError, TypeError, ArithmeticError):
        return None


def ident(v):
    return _try(clean.identifier, v)


def pick(key: str, candidates):
    """Stable pick: the same key always gets the same candidate."""
    c = sorted(set(candidates))
    if not c:
        return None
    return c[int(hashlib.sha256(key.encode()).hexdigest(), 16) % len(c)]


def mode(values):
    """Most common value; tie: the smallest."""
    cnt = collections.Counter(values)
    if not cnt:
        return None
    top = max(cnt.values())
    return min(v for v, n in cnt.items() if n == top)


def money_text(d: Decimal) -> str:
    return f"{d.quantize(Decimal('0.01'))}"


class Ref:
    """Loaded (clean) rows used to estimate values. Reads ids and numbers only, no personal data."""

    def __init__(self, cur):
        def q(sql):
            cur.execute(sql)
            return cur.fetchall()

        self.products = {p: (cat, lp, sc) for p, cat, lp, sc in
                         q("SELECT product_id, product_category, list_price, standard_cost FROM dataset.products")}
        self.employees = {e: (dep, br, st) for e, dep, br, st in
                          q("SELECT employee_id, department, branch, employment_status FROM dataset.employees")}
        self.customers = {r[0] for r in q("SELECT customer_id FROM dataset.customers")}
        self.suppliers = {r[0] for r in q("SELECT supplier_id FROM dataset.suppliers")}
        self.sales = q("SELECT product_id, customer_id, employee_id, branch, quantity, transaction_date "
                       "FROM dataset.sales_transactions")
        self.service = q("SELECT customer_id, product_id, technician_employee_id, branch FROM dataset.service_orders")
        self.proc = q("SELECT supplier_id, product_id, buyer_employee_id FROM dataset.procurement")
        self.inv = q("SELECT product_id, warehouse_code, snapshot_date, quantity_on_hand FROM dataset.inventory")
        self.exp = q("SELECT department, expense_category, amount FROM dataset.expenses")
        self.att = {(e, d) for e, d in q("SELECT employee_id, attendance_date FROM dataset.attendance")}

        # derived lookups
        ratio = collections.defaultdict(list)
        price = collections.defaultdict(list)
        for cat, lp, sc in self.products.values():
            if lp and sc and lp > 0 and sc > 0:
                ratio[cat].append(lp / sc)
            if lp and lp > 0:
                price[cat].append(lp)
        self.cat_ratio = {c: statistics.median(v) for c, v in ratio.items()}
        self.cat_price = {c: statistics.median(v) for c, v in price.items()}
        self.by_price = sorted((lp, p) for p, (_, lp, _) in self.products.items() if lp and lp > 0)
        self.qty_by_product = collections.defaultdict(list)
        self.cust_by_branch = collections.defaultdict(set)
        self.emp_by_branch_sales = collections.defaultdict(set)
        self.buyers_of_product = collections.defaultdict(set)
        self.cust_products = collections.defaultdict(list)
        for p, c, e, br, qty, d in self.sales:
            if qty:
                self.qty_by_product[p].append(qty)
            if c:
                self.cust_by_branch[br].add(c)
                if p:
                    self.buyers_of_product[p].add(c)
                    self.cust_products[c].append((d, p))
            if e:
                self.emp_by_branch_sales[br].add(e)
        self.all_qty = [q_ for v in self.qty_by_product.values() for q_ in v]
        self.tech_by_branch = collections.defaultdict(set)
        self.svc_prod_by_branch = collections.defaultdict(set)
        self.svc_cust_by_branch = collections.defaultdict(set)
        for c, p, t, br in self.service:
            if t:
                self.tech_by_branch[br].add(t)
            if p:
                self.svc_prod_by_branch[br].add(p)
            if c:
                self.svc_cust_by_branch[br].add(c)
        self.sup_of_product = collections.defaultdict(collections.Counter)
        self.products_of_sup = collections.defaultdict(set)
        self.buyer_of_product = collections.defaultdict(collections.Counter)
        self.buyer_of_sup = collections.defaultdict(collections.Counter)
        self.buyer_all = collections.Counter()
        for s, p, b in self.proc:
            if s and p:
                self.sup_of_product[p][s] += 1
                self.products_of_sup[s].add(p)
            if b:
                self.buyer_all[b] += 1
                if p:
                    self.buyer_of_product[p][b] += 1
                if s:
                    self.buyer_of_sup[s][b] += 1
        self.sup_all = collections.Counter(s for s, _, _ in self.proc if s)
        self.inv_by_pw = collections.defaultdict(list)
        self.inv_by_p = collections.defaultdict(list)
        for p, w, d, qty in self.inv:
            if qty is not None:
                self.inv_by_pw[(p, w)].append((d, qty))
                self.inv_by_p[p].append(qty)
        self.inv_all = [q_ for v in self.inv_by_p.values() for q_ in v]
        self.exp_dc = collections.defaultdict(list)
        self.exp_c = collections.defaultdict(list)
        for dep, cat, amt in self.exp:
            if amt and amt > 0:
                self.exp_dc[(dep, cat)].append(amt)
                self.exp_c[cat].append(amt)
        self.active_by_branch = collections.defaultdict(set)
        for e, (_, br, st) in self.employees.items():
            if (st or "").upper() == "ACTIVE":
                self.active_by_branch[br].add(e)

    def closest(self, pairs, target):
        best = min(pairs, key=lambda x: (abs(x[0] - target), x[1]), default=None)
        return best[1] if best else None


def most_common(counter: collections.Counter):
    if not counter:
        return None
    top = max(counter.values())
    return min(k for k, n in counter.items() if n == top)


def estimate(ref: Ref, table: str, key: str, col: str, raw: dict, taken_att: set):
    """(new value as source text, rule text) or (None, why not)."""
    v = (raw.get(col) or "").strip()
    br = _try(clean.code, raw.get("branch"), BRANCHES)

    if table == "products" and col == "list_price":
        cat = _try(clean.code, raw.get("product_category"), PRD_CATEGORIES)
        sc = _try(clean.money, raw.get("standard_cost"))
        if cat in ref.cat_ratio and sc and sc > 0:
            return money_text(sc * ref.cat_ratio[cat]), f"list_price = standard_cost x {cat} median list/cost ratio"
        if cat in ref.cat_price:
            return money_text(ref.cat_price[cat]), f"list_price = {cat} median list price"
        return None, "no category"

    if table == "sales_transactions" and col == "quantity":
        if v.lower() == "two":
            return "2", "quantity written as a word"
        n = _try(int, v)
        if n is not None and n < 0:
            return str(-n), "quantity sign flipped"
        p = ident(raw.get("product_id"))
        m = mode(ref.qty_by_product.get(p, [])) or mode(ref.all_qty)
        return str(m), "quantity 0 -> most common quantity of the product"

    if table == "inventory" and col == "quantity_on_hand":
        p, w = ident(raw.get("product_id")), (raw.get("warehouse_code") or "").strip().upper()
        d = _try(clean.date, raw.get("snapshot_date"))
        hist = ref.inv_by_pw.get((p, w))
        if hist and d:
            return str(min(hist, key=lambda x: (abs((x[0] - d).days), x[0]))[1]), "quantity of the nearest snapshot"
        if ref.inv_by_p.get(p):
            return str(int(statistics.median(ref.inv_by_p[p]))), "median quantity of the product"
        return str(int(statistics.median(ref.inv_all))), "median quantity of all stock"

    if table == "expenses" and col == "amount":
        dep = _try(clean.code, raw.get("department"), DEPARTMENTS)
        cat = _try(clean.code, raw.get("expense_category"), EXP_CATEGORIES)
        if ref.exp_dc.get((dep, cat)):
            return money_text(statistics.median(ref.exp_dc[(dep, cat)])), "median amount of department x category"
        if ref.exp_c.get(cat):
            return money_text(statistics.median(ref.exp_c[cat])), "median amount of category"
        return None, "no department/category"

    if table == "attendance" and col == "employee_id":
        d = _try(clean.date, raw.get("attendance_date"))
        free = [e for e in ref.active_by_branch.get(br, ()) if (e, d) not in ref.att and (e, d) not in taken_att]
        e = pick(key, free)
        if e:
            taken_att.add((e, d))
            return e, "active employee of the branch with no attendance that day"
        return None, "no free employee"

    if table == "sales_transactions":
        if col == "product_id":
            up = _try(clean.money, raw.get("unit_price"))
            p = ref.closest(ref.by_price, up) if up else None
            return (p, "product with the closest list price") if p else (None, "no unit price")
        if col == "customer_id":
            c = pick(key, ref.cust_by_branch.get(br, ()))
            return (c, "customer who bought at that branch") if c else (None, "no branch")
        if col == "employee_id":
            e = pick(key, ref.emp_by_branch_sales.get(br, ()))
            return (e, "employee with sales at that branch") if e else (None, "no branch")

    if table == "service_orders":
        if col == "product_id":
            c = ident(raw.get("customer_id"))
            d = _try(clean.date, raw.get("service_date"))
            bought = sorted(x for x in ref.cust_products.get(c, []) if d is None or x[0] <= d)
            if bought:
                return bought[-1][1], "latest product the customer bought"
            p = pick(key, ref.svc_prod_by_branch.get(br, ()))
            return (p, "product serviced at that branch") if p else (None, "no branch")
        if col == "customer_id":
            p = ident(raw.get("product_id"))
            c = pick(key, ref.buyers_of_product.get(p, ())) if p in ref.products else None
            if c:
                return c, "customer who bought that product"
            c = pick(key, ref.svc_cust_by_branch.get(br, ()))
            return (c, "customer serviced at that branch") if c else (None, "no branch")
        if col == "technician_employee_id":
            t = pick(key, ref.tech_by_branch.get(br, ()))
            return (t, "technician of that branch") if t else (None, "no branch")

    if table == "procurement":
        if col == "product_id":
            s = ident(raw.get("supplier_id"))
            uc = _try(clean.money, raw.get("unit_cost"))
            pool = ref.products_of_sup.get(s) if s in ref.suppliers else None
            pairs = [(ref.products[p][2], p) for p in (pool or ref.products) if ref.products[p][2]]
            p = ref.closest(pairs, uc) if uc else None
            return (p, "product with the closest standard cost" + (" of the supplier" if pool else "")) \
                if p else (None, "no unit cost")
        if col == "supplier_id":
            p = ident(raw.get("product_id"))
            s = most_common(ref.sup_of_product.get(p, collections.Counter())) or most_common(ref.sup_all)
            return s, "most-used supplier of the product"
        if col == "buyer_employee_id":
            p, s = ident(raw.get("product_id")), ident(raw.get("supplier_id"))
            b = (most_common(ref.buyer_of_product.get(p, collections.Counter()))
                 or most_common(ref.buyer_of_sup.get(s, collections.Counter())) or most_common(ref.buyer_all))
            return b, "most frequent buyer of the product"
    return None, "no rule"


# procurement: fix product before supplier and buyer, so they can use it
COL_ORDER = {"product_id": 0, "supplier_id": 1}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="impute_quarantine")
    ap.add_argument("--apply", action="store_true", help="save the edits (default: dry run)")
    a = ap.parse_args(argv)
    conn = connect("analyst")
    try:
        cur = conn.cursor()
        ref = Ref(cur)
        cur.execute("SELECT quarantine_id, table_name, record_key, rule_id, failed_columns, raw_record, "
                    "source_file, source_row_number FROM dataset.quarantine_record "
                    "WHERE status = 'OPEN' AND rule_id <> 'ORPHAN_PARENT_QUARANTINED' "
                    "ORDER BY table_name, quarantine_id FOR UPDATE")
        rows = cur.fetchall()
        taken_att: set = set()
        stats = collections.Counter()
        skipped = collections.Counter()
        examples = collections.defaultdict(list)
        edits = []
        for qid, table, key, rule, cols, raw, src, line in rows:
            raw = dict(raw)
            for col in sorted(cols, key=lambda c: COL_ORDER.get(c, 9)):
                new, why = estimate(ref, table, key or str(qid), col, raw, taken_att)
                if new is None:
                    skipped[(table, col, why)] += 1
                    continue
                old = raw.get(col)
                raw[col] = new
                edits.append((qid, table, src, line, key, col, old, new, REASON + why))
                stats[(table, col, why)] += 1
                if len(examples[(table, col, why)]) < 2:
                    examples[(table, col, why)].append(f"{key}: {old!r} -> {new!r}")
        for k, n in sorted(stats.items()):
            print(f"{k[0]:19} {k[1]:23} {n:>5}  {k[2]}   e.g. {'; '.join(examples[k])}")
        for k, n in sorted(skipped.items()):
            print(f"SKIPPED {k[0]} {k[1]} {n}: {k[2]}")
        print(f"{len(edits)} edits on {len(rows)} rows" + ("" if a.apply else " (dry run, nothing saved)"))
        if not a.apply:
            conn.rollback()
            return 0
        for qid, table, src, line, key, col, old, new, reason in edits:
            cur.execute("UPDATE dataset.quarantine_record SET raw_record = jsonb_set(raw_record, ARRAY[%s], "
                        "to_jsonb(%s::text)), corrected_columns = (SELECT array_agg(DISTINCT c ORDER BY c) "
                        "FROM unnest(corrected_columns || %s::text) c) WHERE quarantine_id = %s",
                        (col, new, col, qid))
            cur.execute("INSERT INTO dataset.quarantine_edit (quarantine_id, table_name, source_file, "
                        "source_row_number, record_key, column_name, old_value, new_value, reason) "
                        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)", (qid, table, src, line, key, col, old, new, reason))
        conn.commit()
        print(f"saved {len(edits)} edits; run .\\astra etl to load the rows")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())

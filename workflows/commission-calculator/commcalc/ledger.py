"""Month locking. A closed month's lines are written once, hashed, and read back on later runs, never recomputed over."""
import json
import shutil
from decimal import Decimal

from .common import InputError, months_between, read_csv, sha256_bytes, write_csv
from .engine import LINE_FIELDS, Ledger, compute_month


def lines_to_bytes(lines):
    import io
    import csv
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=LINE_FIELDS, lineterminator="\n")
    w.writeheader()
    for ln in lines:
        w.writerow({k: ln.get(k, "") for k in LINE_FIELDS})
    return buf.getvalue().encode("utf-8")


def state_to_json(state):
    return {k: str(v) for k, v in sorted(state.items())}


def state_from_json(d):
    return {k: Decimal(v) for k, v in d.items()}


def run_months(ctx, out_dir, lock=True, rebuild=False):
    """Walk the months in order. Returns (ledger, per-month info, drift rows, final state)."""
    cfg = ctx.cfg
    ledger = Ledger()
    state = {}
    info = {}
    drift = []
    locks_dir, ledger_dir = out_dir / "locks", out_dir / "ledger"
    if lock and rebuild:
        for d in (locks_dir, ledger_dir):
            if d.exists():
                shutil.rmtree(d)
    months = months_between(cfg["first_attainment_month"], cfg["last_month"])
    first = cfg["first_statement_month"]
    prev_hash = ""
    gap = False
    for m in months:
        if m < first:
            _, state = compute_month(ctx, m, state, ledger)
            continue
        lf, cf = locks_dir / f"{m}.json", ledger_dir / f"{m}.csv"
        if lock and lf.exists():
            if gap:
                raise InputError(f"Lock for {m} exists but an earlier month has no lock. Locks must form an unbroken chain.")
            if not cf.exists():
                raise InputError(f"Month {m} is locked but its ledger file {cf.name} is missing.")
            raw = cf.read_bytes()
            rec = json.loads(lf.read_text(encoding="utf-8"))
            if sha256_bytes(raw) != rec["ledger_sha256"]:
                raise InputError(f"Locked month {m}: ledger file {cf.name} no longer matches its lock record. Restore the file, do not edit closed months.")
            if rec.get("prev_ledger_sha256", "") != prev_hash:
                raise InputError(f"Locked month {m}: the lock chain is broken at this month.")
            lines = read_csv(cf, optional=True) or []
            shadow, _ = compute_month(ctx, m, state, ledger)
            same = lines_to_bytes(shadow) == raw
            drift.append({"month": m, "locked_total_eur": rec["total_eur"], "recomputed_total_eur": str(sum((Decimal(x["amount_eur"]) for x in shadow), Decimal(0))),
                          "locked_lines": len(lines), "recomputed_lines": len(shadow), "status": "matches" if same else "differs"})
            ledger.add(lines)
            state = state_from_json(rec["state"])
            info[m] = {"locked": True, "sha": rec["ledger_sha256"], "total": rec["total_eur"], "state": state}
            prev_hash = rec["ledger_sha256"]
        else:
            lines, state = compute_month(ctx, m, state, ledger)
            ledger.add(lines)
            total = sum((Decimal(x["amount_eur"]) for x in lines), Decimal(0))
            should_lock = lock and m < ctx.open_month
            if should_lock:
                raw = lines_to_bytes(lines)
                ledger_dir.mkdir(parents=True, exist_ok=True)
                locks_dir.mkdir(parents=True, exist_ok=True)
                cf.write_bytes(raw)
                rec = {"month": m, "ledger_sha256": sha256_bytes(raw), "prev_ledger_sha256": prev_hash, "lines": len(lines),
                       "total_eur": str(total), "state": state_to_json(state)}
                lf.write_text(json.dumps(rec, indent=2, sort_keys=True) + "\n", encoding="utf-8")
                info[m] = {"locked": True, "sha": rec["ledger_sha256"], "total": str(total), "state": state}
                prev_hash = rec["ledger_sha256"]
            else:
                info[m] = {"locked": False, "sha": "", "total": str(total), "state": state}
                gap = True
    return ledger, info, drift, state

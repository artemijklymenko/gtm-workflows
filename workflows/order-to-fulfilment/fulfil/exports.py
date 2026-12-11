"""Write the files in out/ from the store. Deterministic order everywhere."""
import csv
import json
from pathlib import Path

from .analysis import order_facts
from .config import dt, hours, iso


def _write(path, header, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        for r in rows:
            w.writerow(r)


def write_all(cfg, store, out_dir, as_of):
    out = Path(out_dir)
    ex = []
    for e in store.q("SELECT e.*, o.account_id FROM exceptions e LEFT JOIN orders o ON o.order_id=e.order_id ORDER BY e.opened_at, e.id"):
        end = dt(e["resolved_at"]) if e["resolved_at"] else as_of
        ex.append([f"X{e['id']:05d}", e["order_id"], e["account_id"] or "", e["code"], e["owner"], "yes" if e["blocking"] else "no", e["opened_at"], e["status"], e["resolved_at"] or "",
                   f"{hours(dt(e['opened_at']), end):.1f}", e["detail"], e["suggested_fix"], e["resolution"] or ""])
    _write(out / "exceptions.csv", ["exception_id", "order_id", "account_id", "reason_code", "owner_role", "blocks_order", "opened_at", "status", "resolved_at", "hours_waited", "what_was_found", "suggested_fix", "how_it_ended"], ex)
    _write(out / "autofix_log.csv", ["order_id", "rule", "field", "before", "after", "applied", "at"],
           [[r["order_id"], r["rule"], r["field"], r["before"], r["after"], "yes" if r["applied"] else "skipped", r["at"]] for r in store.q("SELECT * FROM fixes ORDER BY at, id")])
    _write(out / "transitions.csv", ["order_id", "from_state", "to_state", "at", "reason"],
           [[r["order_id"], r["from_state"], r["to_state"], r["at"], r["reason"]] for r in store.q("SELECT * FROM transitions ORDER BY id")])
    _write(out / "notifications.csv", ["order_id", "account_id", "kind", "at", "detail"],
           [[r["order_id"], r["account_id"], r["kind"], r["at"], r["detail"]] for r in store.q("SELECT * FROM notifications ORDER BY at, dedupe_key")])
    hold = []
    for h in store.q("SELECT h.*, l.order_id, l.status lstatus, l.redrives FROM holding_log h JOIN lines l ON l.key=h.key ORDER BY h.id"):
        hold.append([h["key"], h["order_id"], h["reason"], h["at"], h["event"], h["lstatus"], h["redrives"]])
    _write(out / "holding_list.csv", ["line_key", "order_id", "reason", "at", "event", "line_status_now", "redrives"], hold)
    _write(out / "quarantine.csv", ["at", "what", "reason"], [[r["at"], r["raw"], r["reason"]] for r in store.q("SELECT * FROM quarantine ORDER BY id")])
    _write(out / "reconciliation.csv", ["check", "ref", "detail", "first_day", "last_day", "open_now"],
           [[r["check_name"], r["ref"], r["detail"], r["first_day"], r["last_day"], "yes" if r["open"] else "no"] for r in store.q("SELECT * FROM recon ORDER BY first_day, check_name, ref")])
    _write(out / "alerts.csv", ["signal", "started_at", "cleared_at", "detail"],
           [[r["signal"], r["started_at"], r["cleared_at"] or "", r["detail"]] for r in store.q("SELECT * FROM alerts ORDER BY id")])
    facts = order_facts(store)
    _write(out / "orders_final.csv", ["order_id", "account_id", "state", "path", "created_at", "paid_at", "first_submitted_at", "shipped_at", "exceptions", "auto_fixed"],
           [[f["order_id"], f["account_id"], f["state"], f["path"], f["created_at"], f["paid_at"], f["first_submitted_at"], f["shipped_at"], f["exceptions"], f["auto_fixed"]] for f in facts])
    _write(out / "batches.csv", ["batch_day", "cut_at", "lines", "file_hash"], [[b["batch_day"], b["cut_at"], b["n_lines"], b["file_hash"]] for b in store.q("SELECT * FROM batches ORDER BY batch_day")])
    return facts

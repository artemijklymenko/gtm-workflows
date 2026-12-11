"""Deal hygiene after the writes: quiet deals, next steps in the past, close dates in the past. One digest per rep."""
import csv
from datetime import date
from pathlib import Path

FLAG_COLS = ["deal_id", "account_name", "owner_ae_id", "flag", "detail", "days"]
FLAG_TEXT = {"quiet": "No meeting and no next step", "next_step_overdue": "Next step date has passed", "close_date_past": "Close date has passed"}


def _d(v):
    return date.fromisoformat(v) if v else None


def compute_flags(deals, as_of, cfg):
    """`deals`: deal_id -> record with close_date, next_step, next_step_date, last_meeting_date. Returns flag rows in deal order."""
    stale = cfg["hygiene"]["stale_days"]
    rows = []
    for did in sorted(deals):
        d = deals[did]
        last, nsd, close = _d(d["last_meeting_date"]), _d(d["next_step_date"]), _d(d["close_date"])
        base = {"deal_id": did, "account_name": d["account_name"], "owner_ae_id": d["owner_ae_id"]}
        since = (as_of - last).days if last else None
        if (since is None or since > stale) and not d["next_step"]:
            rows.append({**base, "flag": "quiet", "detail": f"last meeting {last or 'never'}", "days": since if since is not None else ""})
        if nsd and nsd < as_of and not (last and last >= nsd):          # a meeting on or after the due date counts as the follow-up
            rows.append({**base, "flag": "next_step_overdue", "detail": f"{d['next_step']} was due {nsd}", "days": (as_of - nsd).days})
        if close and close < as_of:
            rows.append({**base, "flag": "close_date_past", "detail": f"close date {close}", "days": (as_of - close).days})
    return rows


def write_flags(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FLAG_COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def by_rep(rows):
    out = {}
    for r in rows:
        out.setdefault(r["owner_ae_id"], []).append(r)
    return out


def digest_text(rep, rows, pending, as_of, deals):
    """Markdown digest for one rep. `pending`: that rep's open approval cards, as dicts with deal_id, field, old, new, quote."""
    lines = [f"# Deal hygiene digest: {rep['name']}", "", f"As of {as_of.isoformat()}. {len(set(r['deal_id'] for r in rows))} of your open deals need a look.", ""]
    lines += ["## Waiting for your approval", ""]
    if pending:
        lines += ["| Deal | Field | Now | Proposed | Evidence |", "| --- | --- | --- | --- | --- |"]
        lines += [f"| {p['deal_id']} | {p['field']} | {p['old']} | {p['new']} | \"{p['quote']}\" |" for p in pending]
    else:
        lines.append("Nothing is waiting.")
    for flag, title in (("quiet", "Quiet deals"), ("next_step_overdue", "Next step date has passed"), ("close_date_past", "Close date has passed")):
        sel = [r for r in rows if r["flag"] == flag]
        lines += ["", f"## {title} ({len(sel)})", ""]
        if not sel:
            lines.append("None.")
            continue
        lines += ["| Deal | Account | Detail | Days |", "| --- | --- | --- | --- |"]
        lines += [f"| {r['deal_id']} | {r['account_name']} | {r['detail']} | {r['days']} |" for r in sorted(sel, key=lambda r: (-(r['days'] if r['days'] != '' else 9999), r['deal_id']))]
    return "\n".join(lines) + "\n"

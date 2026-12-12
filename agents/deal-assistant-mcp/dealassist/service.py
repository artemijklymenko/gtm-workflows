"""The tool logic. Plain Python, no protocol code, so it can be tested directly and wrapped by the server.

`DealService.call(tool, args)` is the one door: role check, argument check, the tool, the size cap, the audit entry.
A tool never touches the raw tables. It receives a `ScopedData` that holds only what the caller may see.
"""
import json
import re
from datetime import date, timedelta

from agentkit.approval import ApprovalError, ApprovalQueue
from agentkit.audit import AuditLog, verify
from agentkit.clock import FixedClock
from agentkit.guard import FENCE_NOTE, clean_text

from .overlay import EDITABLE, Overlay
from .permissions import MATRIX, TOOLS, WRITE_TOOLS, AccessDenied, Caller, ScopedData, check_role
from .textsafe import TextGuard

STAGES = ("Discovery", "Qualified", "Solution Fit", "Proposal", "Negotiation", "Closed Won", "Closed Lost")
CATEGORIES = ("Pipeline", "Best Case", "Commit", "Closed")
STATUSES = ("open", "won", "lost", "any")
SORTS = ("amount_desc", "close_date_asc", "close_date_desc")
GROUPS = ("owner", "team", "segment", "total")
RULES = ("past_close_date", "pushed_repeatedly", "stalled")
QUARTER_RE = re.compile(r"^(\d{4})-Q([1-4])$")


class Refusal(Exception):
    """A tool call that must not or cannot be done. `code` is stable. The text is safe to show the person."""

    def __init__(self, code, message):
        super().__init__(message)
        self.code, self.message = code, message


def parse_date(value, field):
    try:
        return date.fromisoformat(str(value).strip())
    except (ValueError, TypeError):
        raise Refusal("invalid_argument", f"{field} must be a date written YYYY-MM-DD, got {str(value)[:30]!r}")


def quarter_bounds(text):
    m = QUARTER_RE.match(str(text).strip())
    if not m:
        raise Refusal("invalid_argument", f"quarter must look like 2026-Q4, got {str(text)[:20]!r}")
    year, q = int(m.group(1)), int(m.group(2))
    start = date(year, 3 * q - 2, 1)
    end = (date(year + (q == 4), 1 if q == 4 else 3 * q + 1, 1)) - timedelta(days=1)
    return start, end


def quarter_of(d):
    return f"{d.year}-Q{(d.month - 1) // 3 + 1}"


def pick_enum(value, allowed, field):
    if value is None:
        return None
    for a in allowed:
        if str(value).strip().casefold() == a.casefold():
            return a
    raise Refusal("invalid_argument", f"{field} must be one of: {', '.join(allowed)}")


def _int_arg(value, field, low, high):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value:
        raise Refusal("invalid_argument", f"{field} must be a number")
    if not low <= value <= high:
        raise Refusal("invalid_argument", f"{field} must be between {low} and {high}")
    return value


class DealService:
    def __init__(self, cfg, dataset, caller_id, state_dir):
        self.cfg, self.ds = cfg, dataset
        self.as_of = cfg["as_of"]
        self.caller = Caller.from_id(dataset, caller_id)
        self.state = state_dir
        self.clock = FixedClock(self.as_of)
        self.audit = AuditLog(self.state / "audit.jsonl", self.clock)
        entries = self.audit.entries()
        if entries:                                           # simulated time never runs backward across sessions
            last = FixedClock(entries[-1]["ts"])
            self.clock.advance(minutes=max(0, int((last.now() - self.clock.now()).total_seconds() // 60) + 1))
        self.queue = ApprovalQueue(self.state / "queue", self.audit, self.clock,
                                   policy={"expiry_days": cfg["proposals"]["expiry_days"], "allow_self_approval": False})
        self.overlay = Overlay(self.state / "overlay.jsonl", self.queue)
        self.rules, self.limits = cfg["rules"], cfg["limits"]

    # ---- the one door -------------------------------------------------------------------------------------------

    def call(self, tool, args=None):
        """Run one tool. Returns the result dict, or raises Refusal. Every call, allowed or refused, is audited."""
        args = dict(args or {})
        self.clock.advance(minutes=self.cfg["minutes_per_call"])
        try:
            if tool not in TOOLS:
                raise Refusal("unknown_tool", f"no tool named {str(tool)[:40]!r}")
            try:
                check_role(self.caller, tool)
            except AccessDenied as e:
                raise Refusal("role_not_allowed", f"{e}. No access for this role.")
            audit_ok = verify(self.audit.path) if self.audit.path.is_file() else None
            if audit_ok is not None and not audit_ok.ok and tool in WRITE_TOOLS:
                raise Refusal("audit_broken", f"writes are stopped: the audit log failed its check at line {audit_ok.line} ({audit_ok.reason})")
            scope = ScopedData(self.ds, self.caller, self.overlay)
            tg = TextGuard(self.limits["name_chars"], self.limits["note_chars"])
            try:
                result = getattr(self, f"_{tool}")(scope, tg, **args)
            except TypeError as e:
                if "unexpected keyword" in str(e) or "required positional" in str(e) or "missing" in str(e):
                    raise Refusal("invalid_argument", f"{tool}: {str(e).split(')', 1)[-1].strip() or 'wrong arguments'}")
                raise
            result = self._envelope(result, scope, tg, audit_ok)
        except Refusal as r:
            self.audit.append(self.caller.rep_id, "tool_refused", tool, {"code": r.code, "args": self._args_for_log(args)})
            raise
        self.audit.append(self.caller.rep_id, "tool_call", tool, {"args": self._args_for_log(args), "rows": result.get("count_returned"),
                                                                  "truncated": bool(result.get("truncated"))})
        return result

    @staticmethod
    def _args_for_log(args):
        return {str(k): (str(v)[:80] if not isinstance(v, (int, float, bool, type(None))) else v) for k, v in sorted(args.items(), key=lambda kv: str(kv[0]))}

    def _envelope(self, result, scope, tg, audit_check):
        out = {"as_of": self.as_of.isoformat(), "viewing_as": {"rep_id": self.caller.rep_id, "name": self.caller.name, "role": self.caller.role}}
        out.update(result)
        notes = scope.data_notes()
        if audit_check is not None and not audit_check.ok:
            notes.append(f"the audit log failed its check at line {audit_check.line}: writes are stopped")
        if notes:
            out["data_notes"] = notes
        if tg.fenced:
            out["notice"] = FENCE_NOTE
        if tg.flags:
            out["text_flags"] = tg.flags
        return self._cap(out)

    def _cap(self, out):
        limit = self.limits["max_result_chars"]
        size = lambda: len(json.dumps(out, ensure_ascii=True))               # noqa: E731
        cut = False
        while size() > limit:
            lists = [(k, v) for k, v in out.items() if isinstance(v, list) and len(v) > 1]
            if not lists:
                break
            k, v = max(lists, key=lambda kv: len(json.dumps(kv[1])))
            v.pop()
            cut = True
            if "count_returned" in out:
                out["count_returned"] = len(v) if k == "rows" else out["count_returned"]
        if cut:
            out["truncated"] = True
            out["truncation_note"] = f"rows were cut to keep the result under {limit} characters"
        return out

    # ---- shared pieces ------------------------------------------------------------------------------------------

    def _owner_arg(self, scope, owner):
        if owner is None:
            return None
        rid = scope.rep_lookup(owner)
        if rid is None:
            raise Refusal("invalid_argument", f"no rep matches {str(owner)[:40]!r}. Use a rep id such as R04 or a full name.")
        if not scope.can_see_owner(rid):
            allowed = ", ".join(f"{r} {scope.rep_name(r)}" for r in scope.owner_ids())
            raise Refusal("owner_outside_scope", f"{rid} is outside the deals this role can see. Owners in scope: {allowed or 'none'}.")
        return rid

    def _segment_arg(self, scope, segment):
        if segment is None:
            return None
        t = str(segment).strip().casefold()
        for sid in scope.segment_ids():
            if t in (sid.casefold(), scope.segment_name(sid).casefold()):
                return sid
        raise Refusal("invalid_argument", "segment must be a segment id or name: " + ", ".join(f"{s} ({scope.segment_name(s)})" for s in scope.segment_ids()))

    def _limit(self, limit):
        if limit is None:
            return self.limits["default_rows"]
        return int(_int_arg(limit, "limit", 1, self.limits["max_rows"]))

    def _days_in_stage(self, scope, d):
        if d["outcome"] != "open":
            return None
        if d.get("stage_changed_on"):
            since = date.fromisoformat(d["stage_changed_on"])
        else:
            hist = scope.history(d["deal_id"])
            if not hist:
                return None
            since = date.fromisoformat(hist[-1]["date"])
        return (self.as_of - since).days

    def _row(self, scope, tg, d, extra=None):
        acct = scope.account(d["account_id"])
        row = {"deal_id": d["deal_id"], "account_id": d["account_id"], "account_name": tg.name("account_name", acct["name"] if acct else "unknown"),
               "owner_id": d["owner_ae_id"], "owner_name": scope.rep_name(d["owner_ae_id"]), "segment": scope.segment_name(d["segment_id"]),
               "stage": d["current_stage"], "forecast_category": d["forecast_category"], "close_date": d["close_date"],
               "amount_eur": d["amount_eur"], "status": d["outcome"]}
        if extra:
            row.update(extra)
        return row

    def attention(self, scope, d, stalled_days=None):
        """The attention reasons for an open deal. Each reason names its rule and the numbers behind it."""
        if d["outcome"] != "open":
            return []
        out, r = [], self.rules
        stalled_days = stalled_days or r["stalled_days"]
        if d["close_date"] < self.as_of.isoformat():
            out.append({"rule": "past_close_date", "detail": f"expected close {d['close_date']} is {(self.as_of - date.fromisoformat(d['close_date'])).days} days before {self.as_of.isoformat()}"})
        pushes = scope.pushes(d["deal_id"], r["push_min_days"])
        if len(pushes) >= r["pushed_repeatedly"]:
            out.append({"rule": "pushed_repeatedly", "detail": f"expected close moved {r['push_min_days']}+ days later {len(pushes)} times"})
        dis = self._days_in_stage(scope, d)
        if dis is not None and dis >= stalled_days:
            out.append({"rule": "stalled", "detail": f"{dis} days in {d['current_stage']} (threshold {stalled_days})"})
        return out

    def rules_text(self, stalled_days=None):
        r = self.rules
        return {"past_close_date": f"open deal with an expected close date before {self.as_of.isoformat()}",
                "pushed_repeatedly": f"expected close moved {r['push_min_days']} or more days later between weekly snapshots, {r['pushed_repeatedly']} or more times",
                "stalled": f"no stage movement for {stalled_days or r['stalled_days']} days or more"}

    def _snapshot_for(self, scope, since):
        dates = [d for d in scope.snapshot_dates() if d <= since.isoformat()]
        return dates[-1] if dates else None

    def _changes_vs_snapshot(self, scope, d, snap_date):
        """Changes between the weekly snapshot on snap_date and the deal as it stands now."""
        snaps = {s["date"]: s for s in scope.snapshots(d["deal_id"])}
        s = snaps.get(snap_date)
        out = []
        if s is None:
            if d["created_date"] > snap_date:
                out.append({"kind": "new", "field": "deal", "from": None, "to": d["current_stage"]})
            return out
        if d["outcome"] != "open":
            out.append({"kind": "closed_won" if d["outcome"] == "won" else "closed_lost", "field": "stage", "from": s["stage"], "to": d["current_stage"]})
            return out
        days = (date.fromisoformat(d["close_date"]) - date.fromisoformat(s["close_date"])).days
        if days != 0:
            kind = "pushed" if days >= self.rules["push_min_days"] else "pulled_in" if days < 0 else "close_date_moved"
            out.append({"kind": kind, "field": "close_date", "from": s["close_date"], "to": d["close_date"], "days": days})
        if d["amount_eur"] != s["amount_eur"]:
            out.append({"kind": "amount_changed", "field": "amount_eur", "from": s["amount_eur"], "to": d["amount_eur"], "delta_eur": d["amount_eur"] - s["amount_eur"]})
        if d["current_stage"] != s["stage"]:
            order = {st: i for i, st in enumerate(STAGES)}
            out.append({"kind": "stage_advanced" if order[d["current_stage"]] > order.get(s["stage"], -1) else "stage_regressed", "field": "stage",
                        "from": s["stage"], "to": d["current_stage"]})
        if d["forecast_category"] != s["forecast_category"]:
            out.append({"kind": "category_changed", "field": "forecast_category", "from": s["forecast_category"], "to": d["forecast_category"]})
        return out

    # ---- read tools ---------------------------------------------------------------------------------------------

    def _find_deals(self, scope, tg, owner=None, segment=None, stage=None, forecast_category=None, close_date_from=None, close_date_to=None,
                    min_amount_eur=None, account_name_contains=None, status="open", sort_by="amount_desc", limit=None):
        owner_id = self._owner_arg(scope, owner)
        seg = self._segment_arg(scope, segment)
        stage = pick_enum(stage, STAGES, "stage")
        cat = pick_enum(forecast_category, CATEGORIES, "forecast_category")
        status = pick_enum(status if status is not None else "open", STATUSES, "status")
        sort_by = pick_enum(sort_by if sort_by is not None else "amount_desc", SORTS, "sort_by")
        if stage in ("Closed Won", "Closed Lost") or cat == "Closed":
            status = "any" if status == "open" else status
        d_from = parse_date(close_date_from, "close_date_from") if close_date_from else None
        d_to = parse_date(close_date_to, "close_date_to") if close_date_to else None
        if d_from and d_to and d_from > d_to:
            raise Refusal("invalid_argument", "close_date_from is after close_date_to")
        if min_amount_eur is not None:
            _int_arg(min_amount_eur, "min_amount_eur", 0, 1_000_000_000)
        text = None
        if account_name_contains is not None:
            text = clean_text(account_name_contains, 60).casefold()
            if len(text) < 2:
                raise Refusal("invalid_argument", "account_name_contains needs at least 2 characters")
        n = self._limit(limit)
        rows = []
        for d in scope.deals():
            if owner_id and d["owner_ae_id"] != owner_id:
                continue
            if seg and d["segment_id"] != seg:
                continue
            if stage and d["current_stage"] != stage:
                continue
            if cat and d["forecast_category"] != cat:
                continue
            if status != "any" and d["outcome"] != status:
                continue
            if d_from and d["close_date"] < d_from.isoformat():
                continue
            if d_to and d["close_date"] > d_to.isoformat():
                continue
            if min_amount_eur is not None and d["amount_eur"] < min_amount_eur:
                continue
            if text:
                acct = scope.account(d["account_id"])
                if text not in (acct["name"] if acct else "").casefold():
                    continue
            rows.append(d)
        key = {"amount_desc": lambda d: (-d["amount_eur"], d["deal_id"]), "close_date_asc": lambda d: (d["close_date"], d["deal_id"]),
               "close_date_desc": lambda d: (d["close_date"], d["deal_id"])}[sort_by]
        rows.sort(key=key, reverse=(sort_by == "close_date_desc"))
        shown = rows[:n]
        applied = {k: v for k, v in {"owner": owner_id, "segment": seg, "stage": stage, "forecast_category": cat, "status": status,
                                     "close_date_from": close_date_from, "close_date_to": close_date_to, "min_amount_eur": min_amount_eur,
                                     "account_name_contains": text, "sort_by": sort_by}.items() if v is not None}
        return {"filters_applied": applied, "total_matching": len(rows), "total_amount_eur": sum(d["amount_eur"] for d in rows),
                "count_returned": len(shown), "truncated": len(rows) > len(shown), "rows": [self._row(scope, tg, d) for d in shown]}

    def _get_deal(self, scope, tg, deal_id):
        d = scope.deal(str(deal_id).strip().upper()) if deal_id is not None else None
        if d is None:
            raise Refusal("not_found_or_not_visible", f"no deal {str(deal_id)[:20]!r} that this role can see (it may not exist, or it is outside this role's scope)")
        did = d["deal_id"]
        hist = scope.history(did)[-self.limits["stage_history_rows"]:]
        pushes = scope.pushes(did, self.rules["push_min_days"])
        snap = self._snapshot_for(scope, self.as_of - timedelta(days=7))
        record = self._row(scope, tg, d, {"created_date": d["created_date"], "seats": d["seats"], "tier": d.get("tier"), "source": d.get("source"),
                                          "cohort": d.get("cohort"), "contract_term_months": d.get("contract_term_months"),
                                          "payment_terms_days": d.get("payment_terms_days"), "discount_pct": d["discount_pct"],
                                          "close_date_type": d.get("close_date_type"), "loss_reason": tg.loss_reason(d.get("loss_reason")),
                                          "next_step": tg.text("next_step", d["next_step"]) if d.get("next_step") else None})
        notes = [{"note_id": n["note_id"], "date": n["date"], "author_id": n["author_id"], "text": tg.text("note", n["text"])}
                 for n in scope.notes(did)[-self.limits["notes_per_deal"]:]]
        return {"deal": record, "days_in_stage": self._days_in_stage(scope, d),
                "stage_history": [{"date": h["date"], "from": h["from"], "to": h["to"], "amount_eur": h["amount_eur"]} for h in hist],
                "pushes": {"count": len(pushes), "rule": f"expected close moved {self.rules['push_min_days']} or more days later between weekly snapshots",
                           "latest": pushes[-self.limits["push_history_rows"]:]},
                "since_last_week": {"compared_with_snapshot": snap, "changes": self._changes_vs_snapshot(scope, d, snap) if snap else []},
                "attention": self.attention(scope, d), "notes": notes, "overlay_proposals_applied": d["overlay_proposals"]}

    def _get_account(self, scope, tg, account):
        text = str(account or "").strip()
        accts = scope.accounts()
        hit = accts.get(text.upper())
        matches = [hit] if hit else [a for a in accts.values() if len(text) >= 2 and text.casefold() in a["name"].casefold()]
        if not matches:
            raise Refusal("not_found_or_not_visible", f"no account {text[:40]!r} that this role can see (it may not exist, or it is outside this role's scope)")
        if len(matches) > 1:
            return {"ambiguous": True, "count_returned": min(len(matches), 5), "total_matching": len(matches),
                    "matches": [{"account_id": a["account_id"], "name": tg.name("account_name", a["name"])} for a in matches[:5]],
                    "note": "More than one account matches. Call again with one account_id."}
        a = matches[0]
        cust = next((c for c in scope.customers().values() if c["account_id"] == a["account_id"]), None)
        deals = [d for d in scope.deals() if d["account_id"] == a["account_id"]]
        open_deals = sorted([d for d in deals if d["outcome"] == "open"], key=lambda d: (-d["amount_eur"], d["deal_id"]))
        won = [d for d in deals if d["outcome"] == "won"]
        out = {"account": {"account_id": a["account_id"], "name": tg.name("account_name", a["name"]), "segment": scope.segment_name(a["segment_id"]),
                           "industry": a["industry"], "employees": int(a["employees"]) if str(a["employees"]).isdigit() else None, "country": a["country"],
                           "owner_id": a["owner_ae_id"], "owner_name": scope.rep_name(a["owner_ae_id"]), "is_customer": a["is_customer"],
                           "field_workers": a.get("field_workers"), "current_tooling": a.get("current_tooling")},
               "customer": None, "open_deals_total": len(open_deals), "open_deals_amount_eur": sum(d["amount_eur"] for d in open_deals),
               "won_deals_total": len(won), "won_deals_amount_eur": sum(d["amount_eur"] for d in won), "count_returned": min(len(open_deals), 10),
               "truncated": len(open_deals) > 10, "open_deals": [self._row(scope, tg, d) for d in open_deals[:10]]}
        if cust:
            out["customer"] = {"customer_id": cust["customer_id"], "status": cust["status"], "renewal_date": cust["renewal_date"],
                               "arr_current_eur": cust["arr_current_eur"], "contract_term_months": cust.get("contract_term_months"),
                               "csm_id": cust["csm_id"], "csm_name": scope.rep_name(cust["csm_id"])}
        return out

    def _pipeline_summary(self, scope, tg, quarter=None, group_by="total", owner=None):
        q = quarter or quarter_of(self.as_of)
        start, end = quarter_bounds(q)
        group_by = pick_enum(group_by if group_by is not None else "total", GROUPS, "group_by")
        if group_by == "team" and self.caller.role == "ae":
            raise Refusal("owner_outside_scope", "an account executive sees own pipeline only. Use group_by total or owner.")
        owner_id = self._owner_arg(scope, owner)
        weights = self.rules["category_weights"]
        groups = {}

        def gkey(d):
            if group_by == "owner":
                return d["owner_ae_id"], scope.rep_name(d["owner_ae_id"])
            if group_by == "team":
                m = scope.manager_of(d["owner_ae_id"])
                return m or "none", scope.rep_name(m) + " (team)" if m else "no manager"
            if group_by == "segment":
                return d["segment_id"], scope.segment_name(d["segment_id"])
            return "all", "all visible deals"

        def new(gid, name):
            return {"group_id": gid, "group_name": name, "open_deals": 0, "open_amount_eur": 0, "weighted_amount_eur": 0.0,
                    "by_stage": {s: {"deals": 0, "amount_eur": 0} for s in self.rules["open_stages"]},
                    "by_forecast_category": {c: {"deals": 0, "amount_eur": 0} for c in ("Commit", "Best Case", "Pipeline")},
                    "closed_won_deals": 0, "closed_won_eur": 0, "_owners": set()}
        if group_by == "owner":                                   # every owner in scope appears, even with no deals
            for oid in scope.owner_ids():
                if not owner_id or oid == owner_id:
                    groups[oid] = new(oid, scope.rep_name(oid))
        for d in scope.deals():
            if owner_id and d["owner_ae_id"] != owner_id:
                continue
            if not (start.isoformat() <= d["close_date"] <= end.isoformat()):
                continue
            gid, gname = gkey(d)
            g = groups.setdefault(gid, new(gid, gname))
            if d["outcome"] == "open":
                g["open_deals"] += 1
                g["open_amount_eur"] += d["amount_eur"]
                g["weighted_amount_eur"] += d["amount_eur"] * weights.get(d["forecast_category"], 0.0)
                if d["current_stage"] in g["by_stage"]:
                    g["by_stage"][d["current_stage"]]["deals"] += 1
                    g["by_stage"][d["current_stage"]]["amount_eur"] += d["amount_eur"]
                if d["forecast_category"] in g["by_forecast_category"]:
                    g["by_forecast_category"][d["forecast_category"]]["deals"] += 1
                    g["by_forecast_category"][d["forecast_category"]]["amount_eur"] += d["amount_eur"]
            elif d["outcome"] == "won":
                g["closed_won_deals"] += 1
                g["closed_won_eur"] += d["amount_eur"]
        # quota: annual / 4 for every owner in the group that the caller may see
        for gid, g in groups.items():
            owners = [o for o in scope.owner_ids() if (owner_id is None or o == owner_id) and self._owner_in_group(scope, group_by, gid, o)]
            quotas = [scope.quota(o) for o in owners]
            if group_by == "segment" or any(x is None for x in quotas) or not owners:
                g["quota_eur"] = None
            else:
                g["quota_eur"] = round(sum(quotas) / self.rules["quarters_per_year"])
        rows = []
        for gid in sorted(groups):
            g = groups[gid]
            g.pop("_owners")
            g["weighted_amount_eur"] = round(g["weighted_amount_eur"])
            if g["quota_eur"]:
                g["attainment_pct"] = round(100.0 * g["closed_won_eur"] / g["quota_eur"], 1)
                g["gap_to_quota_eur"] = max(g["quota_eur"] - g["closed_won_eur"], 0)
            else:
                g["attainment_pct"], g["gap_to_quota_eur"] = None, None
            rows.append(g)
        tot = {"open_deals": sum(g["open_deals"] for g in rows), "open_amount_eur": sum(g["open_amount_eur"] for g in rows),
               "weighted_amount_eur": sum(g["weighted_amount_eur"] for g in rows), "closed_won_deals": sum(g["closed_won_deals"] for g in rows),
               "closed_won_eur": sum(g["closed_won_eur"] for g in rows)}
        qs = [g["quota_eur"] for g in rows]
        tot["quota_eur"] = sum(qs) if qs and all(x is not None for x in qs) else None
        tot["attainment_pct"] = round(100.0 * tot["closed_won_eur"] / tot["quota_eur"], 1) if tot["quota_eur"] else None
        return {"quarter": q, "quarter_start": start.isoformat(), "quarter_end": end.isoformat(), "group_by": group_by, "count_returned": len(rows),
                "rows": rows, "totals": tot,
                "rules": {"open": "open deals whose expected close date falls in the quarter", "won": "won deals whose close date falls in the quarter",
                          "weighted": "amount times the category weight " + ", ".join(f"{k} {v}" for k, v in weights.items()),
                          "quota": f"annual quota divided by {self.rules['quarters_per_year']}, summed over the owners in the group; empty for segment groups"}}

    def _owner_in_group(self, scope, group_by, gid, owner_id):
        if group_by == "owner":
            return owner_id == gid
        if group_by == "team":
            return (scope.manager_of(owner_id) or "none") == gid
        return True

    def _deals_needing_attention(self, scope, tg, rules=None, owner=None, stalled_days=None, limit=None):
        owner_id = self._owner_arg(scope, owner)
        chosen = [pick_enum(r, RULES, "rules") for r in (rules or RULES)]
        if stalled_days is not None:
            _int_arg(stalled_days, "stalled_days", 7, 365)
        n = self._limit(limit)
        hits = []
        for d in scope.deals():
            if owner_id and d["owner_ae_id"] != owner_id:
                continue
            reasons = [r for r in self.attention(scope, d, stalled_days) if r["rule"] in chosen]
            if reasons:
                hits.append((d, reasons))
        hits.sort(key=lambda x: (-x[0]["amount_eur"], x[0]["deal_id"]))
        counts = {r: sum(1 for _, rs in hits if any(x["rule"] == r for x in rs)) for r in chosen}
        shown = hits[:n]
        return {"rules": {r: t for r, t in self.rules_text(stalled_days).items() if r in chosen}, "total_matching": len(hits),
                "total_amount_eur": sum(d["amount_eur"] for d, _ in hits), "counts_by_rule": counts, "count_returned": len(shown),
                "truncated": len(hits) > len(shown), "rows": [self._row(scope, tg, d, {"reasons": rs, "days_in_stage": self._days_in_stage(scope, d)}) for d, rs in shown]}

    def _risk(self, h, status):
        if status == "churned":
            return [], "not assessed (already churned)"
        r, flags = self.rules["renewal_risk"], []
        if h is None:
            return ["no health data"], "unknown"
        if h["seats_purchased"] and h["active_seats"] / h["seats_purchased"] < r["seat_use_below"]:
            flags.append(f"seat use {round(100 * h['active_seats'] / h['seats_purchased'])}% (below {round(100 * r['seat_use_below'])}%)")
        if h["usage_trend_pct"] <= r["usage_trend_at_or_below"]:
            flags.append(f"weekly usage trend {h['usage_trend_pct']}% (at or below {r['usage_trend_at_or_below']}%)")
        if h["invoice_days_late"] >= r["invoice_days_late_at_least"]:
            flags.append(f"invoices {h['invoice_days_late']:g} days late in 90 days (limit {r['invoice_days_late_at_least']})")
        if h["survey_score"] is not None and h["survey_score"] <= r["survey_at_or_below"]:
            flags.append(f"survey score {h['survey_score']:g} (at or below {r['survey_at_or_below']})")
        return flags, "high" if len(flags) >= 2 else "medium" if flags else "low"

    def _renewals_due(self, scope, tg, from_date=None, to_date=None, status=None, risk=None, limit=None):
        d_from = parse_date(from_date, "from_date") if from_date else self.as_of
        d_to = parse_date(to_date, "to_date") if to_date else self.as_of + timedelta(days=90)
        if d_from > d_to:
            raise Refusal("invalid_argument", "from_date is after to_date")
        status = pick_enum(status, ("active", "downgraded", "churned"), "status")
        risk = pick_enum(risk, ("high", "medium", "low"), "risk")
        n = self._limit(limit)
        rows = []
        for c in scope.customers().values():
            if not (d_from.isoformat() <= c["renewal_date"] <= d_to.isoformat()) or (status and c["status"] != status):
                continue
            h = scope.health(c["customer_id"])
            flags, level = self._risk(h, c["status"])
            if risk and level != risk:
                continue
            acct = scope.account(c["account_id"]) if scope.account(c["account_id"]) else None
            rows.append({"customer_id": c["customer_id"], "account_id": c["account_id"], "account_name": tg.name("account_name", acct["name"] if acct else "unknown"),
                         "segment": scope.segment_name(c["segment_id"]), "status": c["status"], "renewal_date": c["renewal_date"],
                         "arr_current_eur": c["arr_current_eur"], "csm_id": c["csm_id"], "csm_name": scope.rep_name(c["csm_id"]),
                         "latest_health_month": h["month"] if h else None, "risk": level, "risk_flags": flags})
        rows.sort(key=lambda r: (r["renewal_date"], r["customer_id"]))
        shown = rows[:n]
        by_risk = {k: sum(1 for r in rows if r["risk"] == k) for k in ("high", "medium", "low")}
        r = self.rules["renewal_risk"]
        return {"range": {"from": d_from.isoformat(), "to": d_to.isoformat()}, "total_matching": len(rows), "total_arr_eur": sum(x["arr_current_eur"] for x in rows),
                "counts_by_risk": by_risk, "count_returned": len(shown), "truncated": len(rows) > len(shown),
                "rules": {"high": "two or more flags", "medium": "one flag",
                          "flags": f"seat use below {round(100 * r['seat_use_below'])} percent, usage trend at or below {r['usage_trend_at_or_below']} percent, "
                                   f"invoices {r['invoice_days_late_at_least']} or more days late, survey score {r['survey_at_or_below']} or below"},
                "rows": shown}

    def _pipeline_changes(self, scope, tg, since=None, owner=None, limit=None):
        owner_id = self._owner_arg(scope, owner)
        want = parse_date(since, "since") if since else self.as_of - timedelta(days=7)
        snap = self._snapshot_for(scope, want)
        if snap is None:
            raise Refusal("invalid_argument", f"no weekly snapshot on or before {want.isoformat()}. The first is {scope.snapshot_dates()[0]}.")
        n = self._limit(limit)
        hits = []
        for d in scope.deals():
            if owner_id and d["owner_ae_id"] != owner_id:
                continue
            ch = self._changes_vs_snapshot(scope, d, snap)
            if ch:
                hits.append((d, ch))
        hits.sort(key=lambda x: (-x[0]["amount_eur"], x[0]["deal_id"]))
        kinds = {}
        for _, ch in hits:
            for c in ch:
                kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
        delta = sum(c.get("delta_eur", 0) for _, ch in hits for c in ch)
        shown = hits[:n]
        return {"compared_with_snapshot": snap, "total_matching": len(hits), "counts_by_kind": dict(sorted(kinds.items())),
                "net_amount_change_eur": delta, "count_returned": len(shown), "truncated": len(hits) > len(shown),
                "rules": {"basis": f"each deal today against the weekly snapshot of {snap}", "pushed": f"expected close later by {self.rules['push_min_days']} or more days"},
                "rows": [self._row(scope, tg, d, {"changes": ch}) for d, ch in shown]}

    # ---- writes: proposals only -----------------------------------------------------------------------------------

    def _validate_changes(self, scope, d, next_step, close_date, amount_eur, stage):
        p, out = self.cfg["proposals"], {}
        if next_step is not None:
            t = clean_text(next_step, p["max_next_step_chars"] + 1)
            if not t or len(t) > p["max_next_step_chars"]:
                raise Refusal("invalid_argument", f"next_step must be 1 to {p['max_next_step_chars']} characters")
            out["next_step"] = t
        if close_date is not None:
            cd = parse_date(close_date, "close_date")
            horizon = self.as_of + timedelta(days=round(30.44 * p["max_close_date_months"]))
            if cd < self.as_of or cd > horizon:
                raise Refusal("invalid_argument", f"close_date must be between {self.as_of.isoformat()} and {horizon.isoformat()}")
            out["close_date"] = cd.isoformat()
        if amount_eur is not None:
            a = _int_arg(amount_eur, "amount_eur", 1, p["max_amount_eur"])
            out["amount_eur"] = int(round(a))
        if stage is not None:
            st = pick_enum(stage, STAGES, "stage")
            if st not in self.rules["open_stages"]:
                raise Refusal("invalid_argument", "stage can only be an open stage: " + ", ".join(self.rules["open_stages"]) + ". Closing a deal is done in the CRM with the order form.")
            out["stage"] = st
        if not out:
            raise Refusal("invalid_argument", "give at least one of next_step, close_date, amount_eur, stage")
        cur = {"next_step": d.get("next_step"), "close_date": d["close_date"], "amount_eur": d["amount_eur"], "stage": d["current_stage"]}
        out = {k: v for k, v in out.items() if cur[k] != v}
        if not out:
            raise Refusal("no_change", "every value given is already the current value, so there is nothing to propose")
        return out, {k: cur[k] for k in out}

    def _approvers(self, scope, d, exclude):
        owner, mgr = scope.authority(d)
        return [r for r in dict.fromkeys([owner, mgr]) if r and r != exclude]

    def _risk_of(self, d, changes):
        order = {s: i for i, s in enumerate(self.rules["open_stages"])}
        if "amount_eur" in changes and d["amount_eur"] and abs(changes["amount_eur"] - d["amount_eur"]) / d["amount_eur"] >= self.cfg["proposals"]["amount_change_high_risk_share"]:
            return "high"
        if "stage" in changes and order.get(changes["stage"], 0) < order.get(d["current_stage"], 0):
            return "high"
        return "medium"

    def _change_list(self, changes, previous):
        return [{"field": k, "from": previous.get(k), "to": v} for k, v in changes.items()]

    def _propose_deal_update(self, scope, tg, deal_id, reason, next_step=None, close_date=None, amount_eur=None, stage=None):
        d = scope.deal(str(deal_id).strip().upper()) if deal_id is not None else None
        if d is None:
            raise Refusal("not_found_or_not_visible", f"no deal {str(deal_id)[:20]!r} that this role can see (it may not exist, or it is outside this role's scope)")
        if d["outcome"] != "open":
            raise Refusal("invalid_argument", f"{d['deal_id']} is closed. Closed deals are changed in the CRM, not here.")
        why = clean_text(reason, 300)
        if not why:
            raise Refusal("invalid_argument", "reason is required: one sentence on why the change is needed")
        changes, previous = self._validate_changes(scope, d, next_step, close_date, amount_eur, stage)
        approvers = self._approvers(scope, d, self.caller.rep_id)
        if not approvers:
            raise Refusal("no_approver", "nobody other than the proposer could approve this change, so it is not created")
        payload = {"deal_id": d["deal_id"], "changes": changes, "previous": previous}
        try:
            prop = self.queue.propose("update_deal", f"crm:deal/{d['deal_id']}", payload, why, [why], self.caller.rep_id, self._risk_of(d, changes))
        except ApprovalError as e:
            raise Refusal("proposal_invalid", str(e))
        return {"proposal_id": prop["id"], "status": prop["status"], "written": False, "deal_id": d["deal_id"], "risk": prop["risk"],
                "changes": self._change_list(prop["payload"]["changes"], prop["payload"]["previous"]), "reason": tg.text("reason", why),
                "can_be_decided_by": [{"rep_id": r, "name": scope.rep_name(r)} for r in approvers], "expires_at": prop["expires_at"],
                "note": "Nothing has been changed in the CRM data. The change is applied only if an approver accepts this proposal."}

    def _proposal_view(self, scope, tg, prop, d):
        stale = d is not None and any(self._current(d).get(k) != v for k, v in prop["payload"]["previous"].items())
        acct = scope.account(d["account_id"]) if d else None
        return {"proposal_id": prop["id"], "status": prop["status"], "deal_id": prop["payload"]["deal_id"], "account_name": tg.name("account_name", acct["name"] if acct else "unknown"),
                "changes": self._change_list(prop["payload"]["changes"], prop["payload"]["previous"]), "risk": prop["risk"], "proposed_by": prop["proposed_by"],
                "proposed_by_name": scope.rep_name(prop["proposed_by"]), "reason": tg.text("reason", prop["reason"]), "created_at": prop["created_at"],
                "expires_at": prop["expires_at"], "stale": bool(stale)}

    @staticmethod
    def _current(d):
        return {"next_step": d.get("next_step"), "close_date": d["close_date"], "amount_eur": d["amount_eur"], "stage": d["current_stage"]}

    def _my_proposals(self, scope):
        """(to_decide, proposed_by_me): pending proposals the caller may decide, and ones the caller made."""
        to_decide, mine = [], []
        for prop in self.queue.list("pending"):
            if prop["action"] != "update_deal":
                continue
            d = self._deal_for_proposal(scope, prop)
            if prop["proposed_by"] == self.caller.rep_id and d is not None:
                mine.append((prop, d))
            elif d is not None and self.caller.rep_id in self._approvers(scope, d, prop["proposed_by"]):
                to_decide.append((prop, d))
        return to_decide, mine

    def _deal_for_proposal(self, scope, prop):
        return scope.deal(prop["payload"]["deal_id"])

    def _list_my_pending_approvals(self, scope, tg):
        to_decide, mine = self._my_proposals(scope)
        return {"count_returned": len(to_decide), "to_decide_count": len(to_decide), "proposed_by_me_count": len(mine), "to_decide": [self._proposal_view(scope, tg, p, d) for p, d in to_decide],
                "proposed_by_me": [self._proposal_view(scope, tg, p, d) for p, d in mine]}

    def _find_decidable(self, scope, proposal_id, verb):
        try:
            prop = self.queue.get(str(proposal_id))
        except ApprovalError:
            raise Refusal("no_such_proposal", f"no proposal {str(proposal_id)[:20]!r} that this person can decide")
        d = self._deal_for_proposal(scope, prop) if prop["action"] == "update_deal" else None
        if d is None:
            raise Refusal("no_such_proposal", f"no proposal {str(proposal_id)[:20]!r} that this person can decide")
        me = self.caller.rep_id
        if prop["proposed_by"] == me:
            raise Refusal("self_approval", f"{me} made this proposal, so another person has to {verb} it: {', '.join(self._approvers(scope, d, me)) or 'nobody else can'}")
        if me not in self._approvers(scope, d, prop["proposed_by"]):
            raise Refusal("no_such_proposal", f"no proposal {str(proposal_id)[:20]!r} that this person can decide")
        if prop["status"] != "pending":
            raise Refusal("not_pending", f"{prop['id']} is {prop['status']}, so it cannot be {verb}d")
        return prop, d

    def _approve(self, scope, tg, proposal_id, note="", edited_changes=None):
        prop, d = self._find_decidable(scope, proposal_id, "approve")
        stale = {k: v for k, v in prop["payload"]["previous"].items() if self._current(d).get(k) != v}
        if stale:
            raise Refusal("stale_proposal", "the deal has changed since this was proposed (" + ", ".join(sorted(stale)) + "). Reject it and ask for a new proposal.")
        note = clean_text(note, 200)
        try:
            if edited_changes is not None:
                if not isinstance(edited_changes, dict) or not edited_changes or set(edited_changes) - set(EDITABLE):
                    raise Refusal("invalid_argument", "edited_changes must be a mapping with some of: " + ", ".join(EDITABLE))
                changes, previous = self._validate_changes(scope, d, edited_changes.get("next_step"), edited_changes.get("close_date"),
                                                           edited_changes.get("amount_eur"), edited_changes.get("stage"))
                payload = {"deal_id": d["deal_id"], "changes": changes, "previous": previous}
                self.queue.edit_and_approve(prop["id"], self.caller.rep_id, payload, note)
            else:
                self.queue.approve(prop["id"], self.caller.rep_id, note)
            done = self.queue.execute(prop["id"], self._writer, by=self.caller.rep_id)
        except ApprovalError as e:
            raise Refusal("approval_refused", str(e))
        res = done["result"]
        return {"proposal_id": done["id"], "status": done["status"], "deal_id": res["deal_id"], "approved_by": self.caller.rep_id,
                "edited": edited_changes is not None, "applied": self._change_list(res["changes"], res["previous"]), "applied_on": res["applied_on"],
                "written_to": "overlay file (the shared data is never edited)"}

    def _writer(self, proposal):
        pl = proposal["payload"]
        entry = self.overlay.apply(proposal["id"], pl["deal_id"], pl["changes"], pl["previous"], proposal["decided_by"], self.clock.now().date().isoformat())
        return {"deal_id": pl["deal_id"], "changes": pl["changes"], "previous": pl["previous"], "applied_on": entry["applied_on"], "overlay_seq": entry["seq"]}

    def _reject(self, scope, tg, proposal_id, note=""):
        prop, d = self._find_decidable(scope, proposal_id, "reject")
        try:
            done = self.queue.reject(prop["id"], self.caller.rep_id, clean_text(note, 200))
        except ApprovalError as e:
            raise Refusal("approval_refused", str(e))
        return {"proposal_id": done["id"], "status": done["status"], "deal_id": done["payload"]["deal_id"], "rejected_by": self.caller.rep_id,
                "applied": [], "note": "Nothing was changed."}

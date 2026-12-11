"""Calculation, month by month. One pure function per month, fed by the ledger of earlier months."""
from dataclasses import replace
from decimal import Decimal

from .common import (add_months, cents, dec, fmt, month_of, next_month, parse_date, pct1, quarter_months,
                     quarter_of)
from .crediting import exc, quota_for

LINE_FIELDS = ["line_id", "period", "rep_id", "rep_name", "role", "kind", "token", "component", "group", "deal_id", "account_id",
               "close_date", "plan_version", "quarter", "quota_eur", "credit_before_eur", "credit_after_eur",
               "attainment_before_pct", "attainment_after_pct", "basis_eur", "rate", "amount_eur", "needs_review",
               "pay_not_before", "ref_line_id", "explanation"]

COMPONENT = {"T1": "tier_low", "T2": "tier_base", "T3": "tier_accelerator", "T4": "tier_super_accelerator",
             "EXP": "expansion_flat", "BON": "multiyear_bonus", "QUAL": "sdr_qualified", "SDR": "sdr_sourced_share",
             "MGR": "manager_team", "RAMP": "ramp_guarantee", "DSP": "dispute"}
GROUP = {"T1": "base", "T2": "base", "EXP": "base", "T3": "accelerator", "T4": "accelerator", "BON": "bonus", "QUAL": "bonus",
         "RAMP": "bonus", "SDR": "sdr_share", "MGR": "manager", "DSP": "dispute"}
AE_TOKENS = ["T1", "T2", "T3", "T4", "EXP", "BON"]
CLAWBACK_TOKENS = ["T1", "T2", "T3", "T4", "EXP", "BON", "SDR", "MGR"]
TIER_TEXT = {"T1": "below 50% of quota", "T2": "50% to 100% of quota", "T3": "100% to 125% of quota", "T4": "above 125% of quota"}


def ds(x):
    """Exact decimal as plain text with no exponent."""
    x = Decimal(x)
    if x == 0:
        return "0"
    s = format(x.normalize(), "f")
    return s


def rate_text(r):
    return f"{(Decimal(r) * 100).normalize():f}%".replace("E", "e")


class Ledger:
    """All lines posted so far, indexed for the lookups the rules need."""

    def __init__(self):
        self.lines = []
        self.by_deal = {}
        self.by_id = {}

    def add(self, lines):
        for ln in lines:
            if ln["line_id"] in self.by_id:
                raise AssertionError(f"duplicate line id {ln['line_id']}")
            self.lines.append(ln)
            self.by_id[ln["line_id"]] = ln
            if ln["deal_id"]:
                self.by_deal.setdefault(ln["deal_id"], []).append(ln)

    def fork(self):
        f = Ledger()
        f.lines = list(self.lines)
        f.by_id = dict(self.by_id)
        f.by_deal = {k: list(v) for k, v in self.by_deal.items()}
        return f

    def net(self, rep_id, deal_id, token):
        return sum((dec(ln["amount_eur"]) for ln in self.by_deal.get(deal_id, [])
                    if ln["rep_id"] == rep_id and ln["token"] == token), Decimal(0))

    def deal_lines(self, deal_id, kind=None):
        return [ln for ln in self.by_deal.get(deal_id, []) if kind is None or ln["kind"] == kind]


class Ctx:
    """Everything the calculation needs, already cleaned."""

    def __init__(self, cfg, plan, reps, deals, qualified, churn, changes, disputes, approvals, all_deal_ids):
        self.cfg, self.plan, self.reps = cfg, plan, reps
        self.deals = {d.deal_id: d for d in deals}
        self.qualified = qualified          # list of dicts: deal_id, sdr_id, date, account_id
        self.churn = churn                  # list of dicts: account_id, churn_date, known_date, source
        self.changes = changes              # list of dicts: post-close changes, validated
        self.disputes = disputes
        self.approvals = approvals          # deal_id -> approved date
        self.all_deal_ids = all_deal_ids
        self.exceptions = []
        self.deals_by_month = {}
        for d in sorted(deals, key=lambda x: (x.close_date, x.deal_id)):
            self.deals_by_month.setdefault(month_of(d.close_date), []).append(d)
        self.deals_by_account = {}
        for d in deals:
            self.deals_by_account.setdefault(d.account_id, []).append(d)
        self.open_month = cfg["open_month"]


def _credit(deal):
    ae = deal.plan["ae"]
    credit = deal.amount * (ae["short_term_factor"] if deal.term < ae["short_term_months"] else Decimal(1))
    share = deal.plan["sdr"]["credit_share"] if deal.sdr_id else Decimal(0)
    return credit, credit * (1 - share), credit * share


def pay_not_before(period, deal, kind):
    nxt = next_month(period)
    if kind == "earn" and deal is not None:
        from datetime import timedelta
        due = month_of(deal.close_date + timedelta(days=deal.terms_days))
        return max(nxt, next_month(due))
    return nxt


def mk(ctx, period, rep_id, kind, token, deal, amount, ref="", suffix="", basis=None, rate=None, quarter="", quota=None,
       before=None, after=None, explanation="", review=False, version=""):
    rep = ctx.reps[rep_id]
    did = deal.deal_id if deal else ""
    grp = GROUP.get(token, "")
    if kind == "clawback":
        grp = "clawback"
    lid = f"{period}-{rep_id}-{did or 'NA'}-{token}{suffix}" if token != "RAMP" else f"{period}-{rep_id}-RAMP"
    return {
        "line_id": lid, "period": period, "rep_id": rep_id, "rep_name": rep.name, "role": rep.role, "kind": kind,
        "token": token, "component": COMPONENT.get(token, token), "group": grp, "deal_id": did,
        "account_id": deal.account_id if deal else "", "close_date": deal.close_date.isoformat() if deal else "",
        "plan_version": version or (deal.plan["id"] if deal else ""), "quarter": quarter,
        "quota_eur": fmt_or_blank(quota), "credit_before_eur": ds(before) if before is not None else "",
        "credit_after_eur": ds(after) if after is not None else "",
        "attainment_before_pct": str(pct1(before / quota)) if before is not None and quota else "",
        "attainment_after_pct": str(pct1(after / quota)) if after is not None and quota else "",
        "basis_eur": ds(basis) if basis is not None else "", "rate": ds(rate) if rate is not None else "",
        "amount_eur": str(cents(amount)), "needs_review": "true" if review else "false",
        "pay_not_before": pay_not_before(period, deal, kind), "ref_line_id": ref, "explanation": explanation,
    }


def fmt_or_blank(q):
    return "" if q is None else str(cents(q))


def deal_lines(ctx, deal, owner_id, position, quota, period, kind, suffix="", parts=("ae", "mgr", "sdr"), credit_quarter=""):
    """The lines one deal earns. position is the AE's credit in the quarter before this deal (None when the AE side is held)."""
    plan = deal.plan
    ae, sdr, mgr = plan["ae"], plan["sdr"], plan["manager"]
    credit, ae_credit, sdr_credit = _credit(deal)
    review = credit >= ae["large_deal_review_eur"]
    ver = plan["id"]
    out = []
    head = (f"Deal {deal.deal_id} ({deal.account_id}), closed {deal.close_date}, plan {ver}. Annual amount EUR {fmt(deal.amount)}"
            + (f", term {deal.term} months counts at {rate_text(ae['short_term_factor'])}" if deal.term < ae["short_term_months"] else "")
            + f". Credit EUR {fmt(credit)}.")
    if "ae" in parts and position is not None and quota is not None:
        qtxt = f"{credit_quarter or quarter_of(deal.close_date)} quota EUR {fmt(quota)}"
        split = f" AE share {rate_text(1 - sdr['credit_share'])} of credit = EUR {fmt(ae_credit)} (an SDR sourced the deal)." if deal.sdr_id else ""
        if deal.is_expansion:
            amt = ae_credit * ae["expansion_rate"]
            out.append(mk(ctx, period, owner_id, kind, "EXP", deal, amt, suffix=suffix, basis=ae_credit, rate=ae["expansion_rate"],
                          quarter=credit_quarter, quota=quota, before=position, after=position + ae_credit, review=review,
                          explanation=f"{head}{split} Expansion deal: flat {rate_text(ae['expansion_rate'])}, no tiers. {qtxt}. "
                                      f"Attainment {pct1(position / quota)}% to {pct1((position + ae_credit) / quota)}%. "
                                      f"EUR {fmt(ae_credit)} x {rate_text(ae['expansion_rate'])} = EUR {fmt(cents(amt))}."))
        else:
            base = ae["base_rate"]
            tiers = [("T1", Decimal(0), ae["low_below"] * quota, base * ae["low_multiplier"]),
                     ("T2", ae["low_below"] * quota, ae["accel_above"] * quota, base),
                     ("T3", ae["accel_above"] * quota, ae["super_above"] * quota, base * ae["accel_multiplier"]),
                     ("T4", ae["super_above"] * quota, None, base * ae["super_multiplier"])]
            end = position + ae_credit
            for tok, lo, hi, rate in tiers:
                top = end if hi is None else min(end, hi)
                bottom = max(position, lo)
                if top <= bottom:
                    continue
                size = top - bottom
                amt = size * rate
                out.append(mk(ctx, period, owner_id, kind, tok, deal, amt, suffix=suffix, basis=size, rate=rate,
                              quarter=credit_quarter, quota=quota, before=bottom, after=top, review=review,
                              explanation=f"{head}{split} {qtxt}. Attainment {pct1(bottom / quota)}% to {pct1(top / quota)}% "
                                          f"({TIER_TEXT[tok]}, rate {rate_text(rate)}). EUR {fmt(size)} x {rate_text(rate)} = EUR {fmt(cents(amt))}."))
        if deal.term >= 24:
            years = deal.term // 12 - 1
            r = ae["multiyear_bonus_per_extra_year"] * years
            amt = ae_credit * r
            out.append(mk(ctx, period, owner_id, kind, "BON", deal, amt, suffix=suffix, basis=ae_credit, rate=r, review=review,
                          explanation=f"{head}{split} Multi-year bonus: {years} extra year(s) at {rate_text(ae['multiyear_bonus_per_extra_year'])} each = {rate_text(r)}. "
                                      f"EUR {fmt(ae_credit)} x {rate_text(r)} = EUR {fmt(cents(amt))}."))
    if "sdr" in parts and deal.sdr_id:
        amt = sdr_credit * sdr["sourced_rate"]
        out.append(mk(ctx, period, deal.sdr_id, kind, "SDR", deal, amt, suffix=suffix, basis=sdr_credit, rate=sdr["sourced_rate"], review=review,
                      explanation=f"{head} SDR credit share {rate_text(sdr['credit_share'])} of credit = EUR {fmt(sdr_credit)}. "
                                  f"EUR {fmt(sdr_credit)} x {rate_text(sdr['sourced_rate'])} = EUR {fmt(cents(amt))}."))
    if "mgr" in parts:
        m = ctx.reps[owner_id].manager_id if owner_id in ctx.reps else ""
        if m and m in ctx.reps and ctx.reps[m].role == "Sales Manager":
            amt = credit * mgr["team_rate"]
            out.append(mk(ctx, period, m, kind, "MGR", deal, amt, suffix=suffix, basis=credit, rate=mgr["team_rate"], review=review,
                          explanation=f"{head} Team deal of {ctx.reps[owner_id].name} ({owner_id}). "
                                      f"EUR {fmt(credit)} x {rate_text(mgr['team_rate'])} = EUR {fmt(cents(amt))}."))
        else:
            ctx.exceptions.append(exc("deal", "warning", "reps.csv", deal.deal_id, f"owner {owner_id} has no Sales Manager: no manager line"))
    return out


def _quota(ctx, owner_id, credit_date, deal, label):
    rep = ctx.reps[owner_id]
    q = quarter_of(credit_date)
    quota = quota_for(rep, q, ctx.plan)
    if quota is None and not deal.ae_held:
        ctx.exceptions.append(exc("deal", "quarantine", label, deal.deal_id,
                                  f"AE {owner_id} has no quota in {q}: AE-side lines held (manager and SDR lines are still paid)"))
    return q, quota


def _events(ctx, month, first_statement):
    """Regular and re-assigned credit events of the month, in the order the ledger takes them."""
    items = []
    for d in ctx.deals_by_month.get(month, []):
        items.append((d.close_date.isoformat(), d.deal_id, 0, "regular", d, None))
    if month >= first_statement:
        for ch in ctx.changes:
            if ch["change_type"] == "reassigned" and month_of(ch["recorded"]) == month and ch["deal_id"] in ctx.deals:
                items.append((ch["recorded"].isoformat(), ch["deal_id"], 1, "reassign", ctx.deals[ch["deal_id"]], ch))
    items.sort(key=lambda t: t[:3])
    return items


def compute_month(ctx, month, state, ledger):
    """Lines of one month. ledger holds the lines of earlier months. state maps 'rep|quarter' to cumulative AE credit."""
    first_statement = ctx.cfg["first_statement_month"]
    emit = month >= first_statement
    state = dict(state)
    view = ledger.fork()
    new = []

    def post(lines):
        view.add(lines)
        new.extend(lines)

    for _, _, _, how, deal, ch in _events(ctx, month, first_statement):
        if how == "regular":
            owner, credit_date = deal.owner_id, deal.close_date
            suffix, kind, parts = "", "earn", ("ae", "mgr", "sdr")
        else:
            owner, credit_date = ch["new_value"], ch["recorded"]
            suffix, kind, parts = f"-ADJ-{ch['change_id']}", "adjustment", ("ae", "mgr")
        if how == "reassign":
            if owner not in ctx.reps or ctx.reps[owner].role != "Account Executive":
                continue
            if view.deal_lines(deal.deal_id, "clawback"):
                ctx.exceptions.append(exc("change", "quarantine", "post_close_changes.csv", ch["change_id"],
                                          f"deal {deal.deal_id} was already clawed back: the new owner is not credited"))
                continue
        qtr = quarter_of(credit_date)
        _, ae_credit, _ = _credit(deal)
        held = deal.ae_held and how == "regular"
        quota = None if held else quota_for(ctx.reps[owner], qtr, ctx.plan)
        if how == "reassign" and quota is None:
            ctx.exceptions.append(exc("change", "quarantine", "post_close_changes.csv", ch["change_id"],
                                      f"new owner {owner} has no quota in {qtr}: AE-side lines held"))
        if how == "regular" and not held and quota is None and emit and not deal.pre_window:
            ctx.exceptions.append(exc("deal", "quarantine", "reps.csv", deal.deal_id,
                                      f"AE {owner} has no quota in {qtr}: AE-side lines held (manager and SDR lines are still paid)"))
        key = f"{owner}|{qtr}"
        position = state.get(key, Decimal(0)) if quota is not None else None
        if (emit and not deal.pre_window) or how == "reassign":
            if how == "reassign":
                post(_reversals(ctx, view, ch, month, deal))
            old_parts = parts
            if how == "reassign":
                old_mgr = ctx.reps[deal.owner_id].manager_id
                if ctx.reps[owner].manager_id == old_mgr:
                    old_parts = ("ae",)
            lines = deal_lines(ctx, deal, owner, position, quota, month, kind, suffix, old_parts, credit_quarter=qtr)
            if how == "reassign":
                for ln in lines:
                    want_mgr = ln["token"] == "MGR"
                    src = [o for o in view.deal_lines(deal.deal_id, "earn") if (o["token"] == "MGR" if want_mgr else o["token"] in AE_TOKENS)]
                    if src:
                        ln["ref_line_id"] = src[0]["line_id"]
                    ln["explanation"] = (f"Deal re-assigned from {deal.owner_id} to {owner} (change {ch['change_id']}, recorded {ch['recorded']}). "
                                         f"Credited in {month} at the new owner's attainment. " + ln["explanation"])
            post(lines)
        if quota is not None:
            state[key] = state.get(key, Decimal(0)) + ae_credit
    if emit:
        for q in sorted(ctx.qualified, key=lambda x: (x["date"], x["deal_id"])):
            if month_of(q["date"]) != month:
                continue
            ver = ctx.plan.at(q["date"])
            if ver is None:
                continue
            deal = ctx.deals.get(q["deal_id"])
            rep = ctx.reps[q["sdr_id"]]
            amt = ver["sdr"]["qualified_fixed_eur"]
            ln = mk(ctx, month, rep.rep_id, "earn", "QUAL", None, amt, version=ver["id"],
                    explanation=f"Deal {q['deal_id']} ({q['account_id']}) sourced by {rep.name} reached Qualified on {q['date']}. "
                                f"Plan {ver['id']}: fixed EUR {fmt(amt)} per sourced deal reaching Qualified, paid once.")
            ln["deal_id"], ln["account_id"] = q["deal_id"], q["account_id"]
            ln["line_id"] = f"{month}-{rep.rep_id}-{q['deal_id']}-QUAL"
            ln["pay_not_before"] = next_month(month)
            post([ln])
        post(_amount_adjustments(ctx, view, month))
        post(_clawbacks(ctx, view, month))
        post(_ramp(ctx, new, month))
        post(_disputes(ctx, view, month))
    new.sort(key=lambda ln: (ln["rep_id"], ln["close_date"], ln["deal_id"], ln["token"], ln["line_id"]))
    return new, state


def _reversals(ctx, view, ch, month, deal):
    """Reverse the old owner's AE lines and the old manager's lines when the new manager differs."""
    old = deal.owner_id
    new_owner = ch["new_value"]
    old_mgr = ctx.reps[old].manager_id
    out = []
    targets = [(old, t) for t in AE_TOKENS]
    if ctx.reps.get(new_owner) and ctx.reps[new_owner].manager_id != old_mgr and old_mgr in ctx.reps:
        targets.append((old_mgr, "MGR"))
    for rep_id, tok in targets:
        net = view.net(rep_id, deal.deal_id, tok)
        if net == 0:
            continue
        orig = [ln for ln in view.deal_lines(deal.deal_id, "earn") if ln["rep_id"] == rep_id and ln["token"] == tok]
        ref = orig[0]["line_id"] if orig else ""
        ln = mk(ctx, month, rep_id, "adjustment", tok, deal, -net, ref=ref, suffix=f"-ADJ-{ch['change_id']}",
                explanation=f"Deal {deal.deal_id} was re-assigned from {old} to {new_owner} (change {ch['change_id']}, recorded {ch['recorded']}). "
                            f"Reverses EUR {fmt(net)} paid on line {ref or 'n/a'}. The closed month is not rewritten.")
        out.append(ln)
    return out


def _amount_adjustments(ctx, view, month):
    out = []
    for ch in sorted(ctx.changes, key=lambda c: c["change_id"]):
        if ch["change_type"] != "amount_corrected" or month_of(ch["recorded"]) != month:
            continue
        deal = ctx.deals.get(ch["deal_id"])
        if deal is None:
            continue
        orig = view.deal_lines(deal.deal_id, "earn")
        if not orig:
            ctx.exceptions.append(exc("change", "quarantine", "post_close_changes.csv", ch["change_id"],
                                      f"deal {deal.deal_id} has no original lines to adjust"))
            continue
        if any(c["change_type"] == "reassigned" and c["deal_id"] == deal.deal_id and c["recorded"] <= ch["recorded"] for c in ctx.changes):
            ctx.exceptions.append(exc("change", "quarantine", "post_close_changes.csv", ch["change_id"],
                                      f"deal {deal.deal_id} was re-assigned before this correction: adjust by hand"))
            continue
        new_amount = dec(ch["new_value"])
        variant = replace(deal, amount=new_amount)
        ae_orig = [ln for ln in orig if ln["token"] in ("T1", "T2", "T3", "T4", "EXP") and ln["credit_before_eur"] != ""]
        if ae_orig:
            owner = ae_orig[0]["rep_id"]
            position = min(dec(ln["credit_before_eur"]) for ln in ae_orig)
            quota = dec(ae_orig[0]["quota_eur"])
            qtr = ae_orig[0]["quarter"]
        else:
            owner, position, quota, qtr = deal.owner_id, None, None, ""
        recomputed = deal_lines(ctx, variant, owner, position, quota, month, "adjustment", "", ("ae", "mgr", "sdr"), credit_quarter=qtr)
        # the recomputation only replaces the owner and manager lines that existed originally
        want = {}
        for ln in recomputed:
            want[(ln["rep_id"], ln["token"])] = want.get((ln["rep_id"], ln["token"]), Decimal(0)) + dec(ln["amount_eur"])
        have_keys = {(ln["rep_id"], ln["token"]) for ln in view.deal_lines(deal.deal_id) if ln["kind"] != "clawback"}
        for key in sorted(set(want) | have_keys):
            if key[1] in ("QUAL", "DSP", "RAMP"):
                continue
            net_paid = sum((dec(ln["amount_eur"]) for ln in view.deal_lines(deal.deal_id)
                            if (ln["rep_id"], ln["token"]) == key and ln["kind"] in ("earn", "adjustment")), Decimal(0))
            clawed = sum((dec(ln["amount_eur"]) for ln in view.deal_lines(deal.deal_id)
                          if (ln["rep_id"], ln["token"]) == key and ln["kind"] == "clawback"), Decimal(0))
            target = want.get(key, Decimal(0))
            if clawed != 0:
                # already clawed back: only the share the clawback left standing is still owed on the corrected amount
                target = target * (1 - deal.plan["clawback"]["pct"])
            diff = target - (net_paid + clawed)
            if diff == 0:
                continue
            same = [ln for ln in orig if (ln["rep_id"], ln["token"]) == key]
            fallback = [ln for ln in orig if ln["rep_id"] == key[0]]
            ref = (same or fallback or orig)[0]["line_id"]
            rep_name = ctx.reps[key[0]].name
            ln = mk(ctx, month, key[0], "adjustment", key[1], deal, diff, ref=ref, suffix=f"-ADJ-{ch['change_id']}",
                    explanation=f"Deal {deal.deal_id} amount corrected from EUR {fmt(deal.amount)} to EUR {fmt(new_amount)} "
                                f"(change {ch['change_id']}, recorded {ch['recorded']}). Recomputed at the attainment position of the original lines"
                                f"{'' if position is None else f' ({pct1(position / quota)}% of {qtr} quota before the deal)'}. "
                                f"Should be EUR {fmt(target)}, paid EUR {fmt(net_paid + clawed)}, difference EUR {fmt(diff)} for {rep_name}. Original line {ref}.")
            out.append(ln)
    return out


def _clawbacks(ctx, view, month):
    out = []
    clawed = {(ln["rep_id"], ln["deal_id"], ln["token"]) for ln in view.lines if ln["kind"] == "clawback"}
    for ev in sorted(ctx.churn, key=lambda e: (e["known_date"], e["account_id"], e["churn_date"])):
        if month_of(ev["known_date"]) != month:
            continue
        for deal in sorted(ctx.deals_by_account.get(ev["account_id"], []), key=lambda d: d.deal_id):
            if deal.pre_window or deal.close_date > ev["churn_date"]:
                continue
            cb = deal.plan["clawback"]
            if ev["churn_date"] > add_months(deal.close_date, cb["months"]):
                continue
            reps_on_deal = sorted({ln["rep_id"] for ln in view.deal_lines(deal.deal_id) if ln["token"] in CLAWBACK_TOKENS})
            for rep_id in reps_on_deal:
                for tok in CLAWBACK_TOKENS:
                    if (rep_id, deal.deal_id, tok) in clawed:
                        continue
                    net = view.net(rep_id, deal.deal_id, tok)
                    if net <= 0:
                        continue
                    orig = [ln for ln in view.deal_lines(deal.deal_id, "earn") if ln["rep_id"] == rep_id and ln["token"] == tok]
                    ref = orig[0]["line_id"] if orig else ""
                    amt = net * cb["pct"]
                    ln = mk(ctx, month, rep_id, "clawback", tok, deal, -amt, ref=ref, suffix="-CLAW",
                            basis=net, rate=cb["pct"],
                            explanation=f"Customer account {deal.account_id} churned on {ev['churn_date']} (known {ev['known_date']}), "
                                        f"inside {cb['months']} months of the close date {deal.close_date}. Reverses {rate_text(cb['pct'])} of the "
                                        f"EUR {fmt(net)} paid on deal {deal.deal_id}. Original line {ref or 'n/a'}.")
                    out.append(ln)
                    clawed.add((rep_id, deal.deal_id, tok))
    return out


def _ramp(ctx, new, month):
    out = []
    ms = None
    for rep in sorted(ctx.reps.values(), key=lambda r: r.rep_id):
        if rep.role != "Account Executive" or rep.start_date is None:
            continue
        from datetime import date as _d
        first_full = rep.start_date if rep.start_date.day == 1 else add_months(rep.start_date.replace(day=1), 1)
        ver = ctx.plan.at(_d(int(month[:4]), int(month[5:7]), 1))
        if ver is None:
            continue
        n = ver["ae"]["ramp_months"]
        ramp = [month_of(add_months(first_full, i)) for i in range(n)]
        if month not in ramp:
            continue
        floor = ver["ae"]["ramp_guarantee_eur"]
        earned = sum((dec(ln["amount_eur"]) for ln in new if ln["rep_id"] == rep.rep_id and ln["kind"] == "earn" and ln["token"] in AE_TOKENS), Decimal(0))
        top = max(Decimal(0), floor - earned)
        if top > 0:
            out.append(mk(ctx, month, rep.rep_id, "earn", "RAMP", None, top, version=ver["id"],
                          explanation=f"Ramp guarantee, month {ramp.index(month) + 1} of {n}. Floor EUR {fmt(floor)}, commission earned this month "
                                      f"EUR {fmt(earned)}, top-up EUR {fmt(top)}."))
    return out


def evaluate_dispute(ctx, d, lines_by_id):
    """Returns (status, reason). status: open, rejected, applied, invalid."""
    if not (d.get("resolved_date") or "").strip():
        return "open", "not resolved yet"
    try:
        filed = parse_date(d["filed_date"])
        resolved = parse_date(d["resolved_date"])
    except ValueError:
        return "invalid", "filed or resolved date is not a valid date"
    if resolved < filed:
        return "invalid", "resolved before it was filed"
    if resolved > ctx.cfg["as_of"]:
        return "open", "resolution is dated after the as-of date"
    if d.get("rep_id") not in ctx.reps:
        return "invalid", f"unknown rep {d.get('rep_id')}"
    decision = (d.get("decision") or "").strip()
    if decision not in ("upheld", "partially_upheld", "rejected"):
        return "invalid", f"decision '{decision}' is not upheld, partially_upheld or rejected"
    if (d.get("approver_role") or "").strip() not in ctx.cfg["approver_roles"]:
        return "invalid", f"resolved by '{d.get('approver_role')}', which is not an approver role"
    lid = (d.get("line_id") or "").strip()
    if lid:
        ln = lines_by_id.get(lid)
        if ln is None or ln["period"] > month_of(resolved):
            return "invalid", f"line {lid} does not exist"
        if ln["rep_id"] != d["rep_id"]:
            return "invalid", f"line {lid} belongs to {ln['rep_id']}, not {d['rep_id']}"
    else:
        if (d.get("deal_id") or "").strip() not in ctx.all_deal_ids:
            return "invalid", "no line id and the deal id is unknown"
    if decision == "rejected":
        return "rejected", "no change to pay"
    try:
        amt = dec(d.get("adjustment_eur") or "")
    except Exception:
        return "invalid", "adjustment_eur is not a number"
    if not amt.is_finite() or amt == 0:
        return "invalid", "an upheld dispute needs a non-zero adjustment"
    return "applied", "adjustment line created"


def _disputes(ctx, view, month):
    out = []
    for d in sorted(ctx.disputes, key=lambda x: x["dispute_id"]):
        if not (d.get("resolved_date") or "").strip():
            continue
        try:
            if month_of(parse_date(d["resolved_date"])) != month:
                continue
        except ValueError:
            continue
        status, _ = evaluate_dispute(ctx, d, view.by_id)
        if status != "applied":
            continue
        lid = (d.get("line_id") or "").strip()
        orig = view.by_id.get(lid)
        did = (d.get("deal_id") or "").strip() or (orig["deal_id"] if orig else "")
        deal = ctx.deals.get(did)
        amt = dec(d["adjustment_eur"])
        ln = mk(ctx, month, d["rep_id"], "dispute", "DSP", deal, amt, ref=lid,
                explanation=f"Dispute {d['dispute_id']} filed {d['filed_date']}: {d.get('reason', '')}. Resolved {d['resolved_date']} by "
                            f"{d['approver_role']} ({d['decision'].replace('_', ' ')}): {d.get('resolution_note', '')}. "
                            f"Adjustment EUR {fmt(amt)}." + (f" Original line {lid}." if lid else f" Deal {did}."))
        if not deal:
            ln["deal_id"] = did
        ln["line_id"] = f"{month}-{d['rep_id']}-{did or 'NA'}-{d['dispute_id']}"
        out.append(ln)
    return out

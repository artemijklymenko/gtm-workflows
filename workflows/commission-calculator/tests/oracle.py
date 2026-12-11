"""A second, separate implementation of the plan, written from PLAN.md and used only to check the main code.

It shares no code with commcalc. It reads the raw csv files itself, does its sums with exact fractions, and holds
the plan numbers as plain constants. If PLAN.md is misread, both versions can be wrong in the same way."""
import csv
import datetime as dt
from fractions import Fraction as F
from pathlib import Path


def r2(x):
    """Round half up to the cent, away from zero for negatives, exact."""
    s = 1 if x >= 0 else -1
    x = abs(x)
    return s * F((x * 100 + F(1, 2)).__floor__(), 100)


def to_date(s):
    s = s.strip()
    if len(s) != 10:
        raise ValueError
    return dt.date(int(s[0:4]), int(s[5:7]), int(s[8:10]))


def num(s):
    s = (s or "").strip()
    if not s:
        return None
    try:
        v = F(s)
    except (ValueError, ZeroDivisionError):
        return None
    return v


def mon(d):
    return d.year * 12 + d.month - 1


def label(i):
    return f"{i // 12:04d}-{i % 12 + 1:02d}"


def plus_months(d, n):
    i = d.year * 12 + d.month - 1 + n
    y, m = i // 12, i % 12 + 1
    day = d.day
    while True:
        try:
            return dt.date(y, m, day)
        except ValueError:
            day -= 1


def rows(path):
    p = Path(path)
    if not p.exists():
        return []
    return list(csv.DictReader(open(p, newline="", encoding="utf-8")))


V2 = dt.date(2026, 7, 1)
BASE = {1: F(7, 100), 2: F(8, 100)}
QUAL = {1: F(150), 2: F(175)}
LOW, ACC, SUP = F(1, 2), F(5, 4), F(3, 2)
EXP_RATE, BON_RATE, SHORT_F, REVIEW = F(5, 100), F(15, 1000), F(1, 2), F(250000)
SDR_SHARE, SDR_RATE, MGR_RATE = F(15, 100), F(6, 100), F(1, 100)
RAMP_FLOOR = F(3000)
APPROVERS = ("Head of Finance", "VP Sales")
FIRST_MONTH = mon(dt.date(2025, 10, 1))
WINDOW = dt.date(2025, 12, 1)
ASOF = dt.date(2026, 11, 30)


def ver(d):
    return 2 if d >= V2 else 1


def compute(root, build):
    """Returns {(period, rep, deal, token, kind): amount as Fraction}, plus the list of quarantined deal ids."""
    data, inp = Path(root) / "data" / "out", Path(build) / "inputs"
    reps = {}
    for r in rows(data / "reps.csv") + rows(inp / "extra_reps.csv"):
        if r["rep_id"] and r["rep_id"] not in reps:
            reps[r["rep_id"]] = r
    quota = {}
    for k, r in reps.items():
        q = num(r["annual_quota_eur"])
        quota[k] = q if q and q > 0 else None

    # --- changes
    changes = []
    seen = set()
    raw = {}
    allrows = rows(data / "deals.csv") + rows(inp / "extra_deals.csv")
    for r in allrows:
        raw.setdefault(r["deal_id"].strip(), r)
    churn = []
    for r in rows(inp / "post_close_changes.csv"):
        cid = r["change_id"].strip()
        if not cid or cid in seen:
            continue
        seen.add(cid)
        try:
            rec = to_date(r["recorded_date"])
        except ValueError:
            continue
        if rec > ASOF or r["change_type"].strip() not in ("amount_corrected", "reassigned", "churned") or r["deal_id"].strip() not in raw:
            continue
        row, val, t = raw[r["deal_id"].strip()], r["new_value"].strip(), r["change_type"].strip()
        if t == "amount_corrected":
            v = num(val)
            if v is None or v <= 0:
                continue
        elif t == "reassigned":
            if val not in reps or reps[val]["role"] != "Account Executive" or val == row["owner_ae_id"].strip():
                continue
        else:
            try:
                cd = to_date(val)
            except ValueError:
                continue
            churn.append((row["account_id"].strip(), cd, rec))
            continue
        try:
            cm = mon(to_date(row["close_date"]))
        except ValueError:
            continue
        changes.append({"id": cid, "rec": rec, "deal": r["deal_id"].strip(), "type": t, "val": val, "same": mon(rec) <= cm})
    for r in rows(data / "customers.csv"):
        if r["status"].strip() == "churned":
            try:
                d = to_date(r["churn_or_downgrade_date"])
            except ValueError:
                continue
            churn.append((r["account_id"].strip(), d, d))

    # --- deals
    groups = {}
    for r in allrows:
        groups.setdefault(r["deal_id"].strip(), []).append(r)
    deals = {}
    quarantined = set()
    fields = list(allrows[0].keys())
    for did in sorted(groups):
        g = groups[did]
        if not did or any(any((x.get(f) or "").strip() != (g[0].get(f) or "").strip() for f in fields) for x in g):
            quarantined.add(did)
            continue
        r = g[0]
        if r["outcome"].strip() != "won":
            continue
        try:
            close = to_date(r["close_date"])
        except ValueError:
            quarantined.add(did)
            continue
        if mon(close) < FIRST_MONTH:
            continue
        amount_text, owner = r["amount_eur"], r["owner_ae_id"].strip()
        for c in sorted([c for c in changes if c["same"] and c["deal"] == did], key=lambda c: (c["rec"], c["id"])):
            if c["type"] == "amount_corrected":
                amount_text = c["val"]
            elif c["type"] == "reassigned":
                owner = c["val"]
        amount = num(amount_text)
        term = r["contract_term_months"].strip()
        ok = (close <= ASOF and amount is not None and amount > 0 and owner in reps and reps[owner]["role"] == "Account Executive"
              and term.isdigit() and int(term) >= 1)
        if ok:
            st = reps[owner]["start_date"].strip()
            if st and close < to_date(st):
                ok = False
        if not ok:
            quarantined.add(did)
            continue
        try:
            tdays = int(r["payment_terms_days"].strip())
            if tdays < 0:
                raise ValueError
        except ValueError:
            tdays = 30
        sdr = r["sourced_by_sdr_id"].strip() if r["source"].strip() == "outbound_sdr" else ""
        if sdr and (sdr not in reps or reps[sdr]["role"] != "SDR"):
            sdr = ""
        deals[did] = {"id": did, "acct": r["account_id"].strip(), "owner": owner, "source": r["source"].strip(), "sdr": sdr, "close": close,
                      "amount": amount, "term": int(term), "tdays": tdays}

    out = {}
    pos_used = {}          # deal -> (rep, position, quota_q, quarter)

    def put(period, rep, deal, token, kind, amt):
        k = (period, rep, deal, token, kind)
        out[k] = out.get(k, F(0)) + amt

    def net(rep, deal, token):
        return sum((v for (p, r, d, t, k), v in out.items() if r == rep and d == deal and t == token and k in ("earn", "adjustment", "clawback")), F(0))

    def credit(d, amount=None):
        a = d["amount"] if amount is None else amount
        c = a * SHORT_F if d["term"] < 12 else a
        sh = SDR_SHARE if d["sdr"] else F(0)
        return c, c * (1 - sh), c * sh

    def quarter_quota(rep, year, q):
        if quota[rep] is None:
            return None
        base = quota[rep] / 4
        st = reps[rep]["start_date"].strip()
        if st:
            s = to_date(st)
            first = dt.date(s.year, s.month, 1) if s.day == 1 else plus_months(dt.date(s.year, s.month, 1), 1)
            sq = (s.year, (s.month - 1) // 3 + 1)
            if sq == (year, q):
                full = [m for m in range(3 * q - 2, 3 * q + 1) if mon(dt.date(year, m, 1)) >= mon(first)]
                base = base * len(full) / 3
            elif (year, q) < sq:
                return None
        return base if base > 0 else None

    def ae_pieces(d, owner, position, qq, amount=None):
        """AE lines for a deal as {token: amount}."""
        c, ae_c, _ = credit(d, amount)
        v = ver(d["close"])
        res = {}
        if position is not None and qq is not None:
            if d["source"] == "expansion":
                res["EXP"] = r2(ae_c * EXP_RATE)
            else:
                cuts = [(F(0), qq / 2, BASE[v] * LOW, "T1"), (qq / 2, qq, BASE[v], "T2"), (qq, qq * F(5, 4), BASE[v] * ACC, "T3"),
                        (qq * F(5, 4), None, BASE[v] * SUP, "T4")]
                end = position + ae_c
                for lo, hi, rate, tok in cuts:
                    top = end if hi is None else min(end, hi)
                    bot = max(position, lo)
                    if top > bot:
                        res[tok] = r2((top - bot) * rate)
            if d["term"] >= 24:
                res["BON"] = r2(ae_c * BON_RATE * (d["term"] // 12 - 1))
        return res

    def mgr_of(rep):
        m = reps[rep]["manager_id"].strip()
        return m if m in reps and reps[m]["role"] == "Sales Manager" else None

    cum = {}
    qualified = {}
    hist = rows(data / "deal_stage_history.csv") + rows(inp / "extra_stage_history.csv")
    for h in hist:
        if h["to_stage"].strip() != "Qualified":
            continue
        try:
            when = to_date(h["changed_at"][:10])
        except ValueError:
            continue
        if h["deal_id"] not in qualified or when < qualified[h["deal_id"]]:
            qualified[h["deal_id"]] = when
    approvals = {}
    disputes = rows(inp / "disputes.csv")
    post = [c for c in changes if not c["same"] and c["deal"] in deals and mon(c["rec"]) >= mon(WINDOW)]
    position_of = {}
    reassigned_on = {}

    for m in range(FIRST_MONTH, mon(ASOF) + 1):
        period = label(m)
        paying = m >= mon(WINDOW)
        events = [(d["close"], d["id"], 0, d, None) for d in deals.values() if mon(d["close"]) == m]
        if paying:
            events += [(c["rec"], c["deal"], 1, deals[c["deal"]], c) for c in post if c["type"] == "reassigned" and mon(c["rec"]) == m]
        events.sort(key=lambda e: (e[0], e[1], e[2]))
        for when, did, _, d, ch in events:
            owner = d["owner"] if ch is None else ch["val"]
            q = (when.year, (when.month - 1) // 3 + 1)
            qq = quarter_quota(owner, *q)
            held = ch is None and quota[owner] is None
            if held:
                qq = None
            pos = cum.get((owner, q), F(0)) if qq is not None else None
            kind = "earn" if ch is None else "adjustment"
            _, ae_c, sdr_c = credit(d)
            if ch is not None and any(k == "clawback" and dd == did for (_, _, dd, _, k) in out):
                continue
            if ch is not None and paying:
                old = d["owner"]
                oldm, newm = mgr_of(old), mgr_of(owner)
                for tok in ("T1", "T2", "T3", "T4", "EXP", "BON"):
                    n = net(old, did, tok)
                    if n != 0:
                        put(period, old, did, tok, "adjustment", -n)
                if oldm and newm != oldm:
                    n = net(oldm, did, "MGR")
                    if n != 0:
                        put(period, oldm, did, "MGR", "adjustment", -n)
                reassigned_on[did] = ch["rec"]
            if paying and (not d["close"] < WINDOW or ch is not None):
                if pos is not None:
                    if ch is None:
                        position_of[did] = (owner, pos, qq, q)
                    for tok, amt in ae_pieces(d, owner, pos, qq).items():
                        put(period, owner, did, tok, kind, amt)
                if ch is None and d["sdr"]:
                    put(period, d["sdr"], did, "SDR", "earn", r2(sdr_c * SDR_RATE))
                c = credit(d)[0]
                if ch is None:
                    mg = mgr_of(owner)
                    if mg:
                        put(period, mg, did, "MGR", "earn", r2(c * MGR_RATE))
                else:
                    mg, oldm = mgr_of(owner), mgr_of(d["owner"])
                    if mg and mg != oldm:
                        put(period, mg, did, "MGR", "adjustment", r2(c * MGR_RATE))
            if qq is not None:
                cum[(owner, q)] = cum.get((owner, q), F(0)) + ae_c
        if not paying:
            continue
        for did in sorted(qualified):
            when = qualified[did]
            r = raw.get(did)
            if not r or r["source"].strip() != "outbound_sdr" or mon(when) != m or when > ASOF:
                continue
            s = r["sourced_by_sdr_id"].strip()
            if s in reps and reps[s]["role"] == "SDR":
                put(period, s, did, "QUAL", "earn", QUAL[ver(when)])
        for c in sorted([c for c in post if c["type"] == "amount_corrected" and mon(c["rec"]) == m], key=lambda c: c["id"]):
            did = c["deal"]
            d = deals[did]
            if did in position_of and not (did in reassigned_on and reassigned_on[did] <= c["rec"]):
                owner, pos, qq, q = position_of[did]
                newamt = F(c["val"])
                want = {}
                for tok, amt in ae_pieces(d, owner, pos, qq, newamt).items():
                    want[(owner, tok)] = amt
                cnew, _, sdrn = credit(d, newamt)
                if d["sdr"]:
                    want[(d["sdr"], "SDR")] = r2(sdrn * SDR_RATE)
                if mgr_of(owner):
                    want[(mgr_of(owner), "MGR")] = r2(cnew * MGR_RATE)
                have = {(r, t) for (p, r, dd, t, k) in out if dd == did and k != "clawback" and t not in ("QUAL", "RAMP")}
                for key in sorted(set(want) | have):
                    paid = sum((v for (p, r, dd, t, k), v in out.items() if dd == did and (r, t) == key and k in ("earn", "adjustment")), F(0))
                    claw = sum((v for (p, r, dd, t, k), v in out.items() if dd == did and (r, t) == key and k == "clawback"), F(0))
                    diff = (F(0) if claw != 0 else want.get(key, F(0))) - (paid + claw)
                    if diff != 0:
                        put(period, key[0], did, key[1], "adjustment", diff)
        for acct, cd, known in sorted(churn, key=lambda x: (x[2], x[0], x[1])):
            if mon(known) != m:
                continue
            for did in sorted(d["id"] for d in deals.values() if d["acct"] == acct):
                d = deals[did]
                if d["close"] < WINDOW or d["close"] > cd or cd > plus_months(d["close"], 6):
                    continue
                who = sorted({r for (p, r, dd, t, k) in out if dd == did and t not in ("QUAL", "RAMP")})
                for rep in who:
                    for tok in ("T1", "T2", "T3", "T4", "EXP", "BON", "SDR", "MGR"):
                        if any(k == "clawback" and r == rep and dd == did and t == tok for (p, r, dd, t, k) in out):
                            continue
                        n = net(rep, did, tok)
                        if n > 0:
                            put(period, rep, did, tok, "clawback", -n)
        for rep in sorted(reps):
            if reps[rep]["role"] != "Account Executive" or not reps[rep]["start_date"].strip():
                continue
            s = to_date(reps[rep]["start_date"])
            first = mon(s) if s.day == 1 else mon(s) + 1
            if first <= m < first + 3:
                earned = sum((v for (p, r, dd, t, k), v in out.items() if p == period and r == rep and k == "earn" and t in ("T1", "T2", "T3", "T4", "EXP", "BON")), F(0))
                if RAMP_FLOOR > earned:
                    put(period, rep, "", "RAMP", "earn", RAMP_FLOOR - earned)
        # disputes
        all_lines = {}
        for (p, r, dd, t, k), v in out.items():
            all_lines.setdefault((r, dd), []).append(p)
        for dsp in sorted(disputes, key=lambda x: x["dispute_id"]):
            try:
                filed, res_d = to_date(dsp["filed_date"]), to_date(dsp["resolved_date"])
            except ValueError:
                continue
            if mon(res_d) != m or res_d < filed or res_d > ASOF or dsp["rep_id"] not in reps:
                continue
            if dsp["approver_role"].strip() not in APPROVERS or dsp["decision"].strip() not in ("upheld", "partially_upheld"):
                continue
            amt = num(dsp["adjustment_eur"])
            if amt is None or amt == 0:
                continue
            lid = dsp["line_id"].strip()
            if lid:
                parts = lid.split("-")
                p_, r_, d_, t_ = "-".join(parts[0:2]), parts[2], parts[3], parts[4]
                if not any(kk == (p_, r_, d_, t_, "earn") or kk[:4] == (p_, r_, d_, t_) for kk in out) or r_ != dsp["rep_id"] or p_ > period:
                    continue
                deal_id = d_
            else:
                deal_id = dsp["deal_id"].strip()
                if deal_id not in raw:
                    continue
            put(period, dsp["rep_id"], deal_id, "DSP:" + dsp["dispute_id"], "dispute", amt)
    return {k: r2(v) if k[4] in ("earn",) else v for k, v in out.items()}, quarantined

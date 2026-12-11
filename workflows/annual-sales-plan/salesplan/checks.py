"""Consistency checks. Used by the tests and printed in reports/CHECKS.md."""
import datetime as dt

from . import capacity as C


def run_checks(res):
    cfg, data, terr, q = res["cfg"], res["data"], res["territory"], res["quotas"]
    tgt = res["target"]
    out = []

    def add(name, ok, detail):
        out.append({"check": name, "passed": bool(ok), "detail": detail})

    stated = int(round(tgt["total"] * (1 + cfg["quota"]["over_assignment"])))
    ae_rows = [r for r in q["rows"]]
    s = sum(r["quota"] for r in ae_rows)
    add("Quotas sum to the stated figure to the euro", s == stated and q["total"] == stated,
        "sum of quotas EUR %d, stated EUR %d (target %d x %.2f)" % (s, stated, tgt["total"], 1 + cfg["quota"]["over_assignment"]))
    add("Every quota is a whole number of euros", all(isinstance(r["quota"], int) for r in ae_rows), "%d rows" % len(ae_rows))
    seg_sum = sum(tgt["segment"].values())
    add("Segment targets sum to the target", seg_sum == tgt["total"], "EUR %d against EUR %d" % (seg_sum, tgt["total"]))
    owners = terr["owner"]
    ids = set(data["accounts"])
    add("Every account has exactly one owner after the rebalance",
        set(owners) == ids and all(o in terr["slots"] for o in owners.values()) and sum(terr["n_accounts"].values()) == len(ids),
        "%d accounts, %d owned after" % (len(ids), sum(terr["n_accounts"].values())))
    cover_bad = [a for a, o in owners.items() if data["accounts"][a]["segment"] not in terr["slots"][o]["segments"]]
    add("Every owner covers the account's segment", not cover_bad, "%d violations" % len(cover_bad))
    viol = move_violations(res)
    add("No move breaks a constraint", not viol, "%d moves checked, %d violations" % (len(terr["moves"]), len(viol)))
    tot_ok = True
    worst = 0.0
    for s_ in res["base"]["seg_order"]:
        rows = [r for r in res["monthly"] if r[0] == s_]
        m_sum = sum(r[3] + r[4] for r in rows)
        a = next(r for r in res["eval"]["segments"] if r["segment"] == s_)["capacity"]
        worst = max(worst, abs(m_sum - a))
        tot_ok &= abs(m_sum - a) < 0.01
    all_rows = [r for r in res["monthly"] if r[0] == "ALL"]
    all_sum = sum(r[3] + r[4] for r in all_rows)
    tot_ok &= abs(all_sum - res["eval"]["capacity"]) < 0.01
    add("Capacity by month sums to the annual figure", tot_ok, "annual EUR %.0f, largest difference EUR %.4f" % (res["eval"]["capacity"], worst))
    t_sum = sum(r[2] for r in all_rows)
    add("Monthly target sums to the annual target", abs(t_sum - tgt["total"]) < 0.01, "EUR %.0f" % t_sum)
    mg = {}
    for r in q["rows"]:
        mg[r["manager_id"]] = mg.get(r["manager_id"], 0) + r["quota"]
    mgr_rows = res["quota_sheet_managers"] if "quota_sheet_managers" in res else None
    if mgr_rows is not None:
        ok = all(m["quota"] == mg.get(m["rep_id"], 0) for m in mgr_rows if m["role"] == "Sales Manager")
        vp = [m for m in mgr_rows if m["role"] == "VP Sales"]
        ok &= bool(vp) and vp[0]["quota"] == s
        add("Manager quotas equal the sum of their team, and the VP row equals the total", ok, "%d manager rows" % len(mg))
    band = cfg["quota"]["band"]
    out_band = [r["rep_id"] for r in q["rows"] if r["last_year"] and abs(r["quota"] / r["last_year"] - 1) > band + 1e-4 and not r["note"]]
    add("Every quota outside the band against last year carries a note", not out_band, "%d without a note" % len(out_band))
    add("Every move has a reason", all(m.get("reason") for m in terr["moves"]), "%d moves" % len(terr["moves"]))
    sse = lambda b: sum((b[k] - terr["fair"][k]) ** 2 for k in b)
    add("The rebalance brings slots closer to their fair share", sse(terr["after"]) < sse(terr["before"]),
        "squared distance EUR2 %.3g before, %.3g after" % (sse(terr["before"]), sse(terr["after"])))
    return out


def move_violations(res):
    """Re-derive every constraint for every move from the raw data, independently of the rebalance code."""
    cfg, data, terr = res["cfg"], res["data"], res["territory"]
    t = cfg["territory"]
    lim = cfg["as_of"] - dt.timedelta(days=t["recent_close_days"])
    bad = []
    out_by = {}
    for m in terr["moves"]:
        acc = data["accounts"][m["account_id"]]
        for d in data["deals"]:
            if d["account_id"] != m["account_id"]:
                continue
            if d["outcome"] == "open" and d["stage"] in t["blocked_stages"]:
                bad.append((m["account_id"], "open late-stage deal"))
            if (acc["is_customer"] and d["outcome"] == "won" and d["closed"] and d["closed"] >= lim
                    and d["owner"] == acc["owner"] and acc["owner"] == m["from"]):
                bad.append((m["account_id"], "recent close by owner"))
        if m["segment"] not in terr["slots"][m["to"]]["segments"]:
            bad.append((m["account_id"], "recipient does not cover segment"))
        out_by[m["from"]] = out_by.get(m["from"], 0.0) + m["potential"]
    for k, v in out_by.items():
        if v > t["move_cap_share"] * terr["before"][k] + 1e-6:
            bad.append((k, "move cap exceeded"))
    return bad

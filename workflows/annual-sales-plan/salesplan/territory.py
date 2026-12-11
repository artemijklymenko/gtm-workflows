"""Account potential, imbalance measures and the minimum-move rebalance."""
import datetime as dt
import statistics


def _blend(vals, company, k):
    n = len(vals)
    if not n:
        return company
    return (n * statistics.median(vals) + k * company) / (n + k)


def size_factors(data, cfg, base):
    """Seats per field worker and price per seat per year by segment, blended toward the company median."""
    t = cfg["territory"]
    nb = set(cfg["baseline"]["new_business_sources"])
    ratio, price = {}, {}
    for d in data["deals"]:
        if d["outcome"] != "won" or d["source"] not in nb or d["seats"] <= 0:
            continue
        fw = data["accounts"][d["account_id"]]["field_workers"]
        if fw <= 0:
            continue
        ratio.setdefault(d["segment"], []).append(d["seats"] / fw)
        price.setdefault(d["segment"], []).append(d["amount"] / d["seats"])
    all_r = [x for v in ratio.values() for x in v]
    all_p = [x for v in price.values() for x in v]
    co_r = statistics.median(all_r) if all_r else 0.5
    co_p = statistics.median(all_p) if all_p else 250.0
    out = {}
    for s in data["segments"]:
        out[s] = {"seats_per_worker": _blend(ratio.get(s, []), co_r, t["seat_ratio_blend_k"]),
                  "price_per_seat": _blend(price.get(s, []), co_p, t["seat_ratio_blend_k"]),
                  "deals": len(ratio.get(s, []))}
    return out


def score_accounts(data, cfg, base, factors):
    """Expected annual bookings per account. Prospects and customers are scored with different formulas."""
    t = cfg["territory"]
    rows = []
    for a in sorted(data["accounts"].values(), key=lambda x: x["account_id"]):
        s = a["segment"]
        f = factors[s]
        seg = base["segments"][s]
        seats_full = max(t["min_seats"], a["field_workers"] * f["seats_per_worker"])
        prospect = seg["win_rate"] * seats_full * f["price_per_seat"]
        cust = data["customers"].get(a["account_id"])
        kind, pot = "prospect", prospect
        if a["is_customer"] and cust is not None and t["expansion_score"]:
            if cust["status"] == "churned":
                kind, pot = "win_back", t["churned_factor"] * prospect
            else:
                price = (cust["arr"] / cust["seats"]) if cust["seats"] > 0 and cust["arr"] > 0 else f["price_per_seat"]
                head = max(t["headroom_floor_share"] * cust["seats"], a["field_workers"] * f["seats_per_worker"] - cust["seats"])
                kind, pot = "customer_expansion", seg["expansion_rate"] * head * price
        elif a["is_customer"] and cust is None:
            kind = "customer_unmatched"
        rows.append({"account_id": a["account_id"], "segment": s, "kind": kind, "owner": a["owner"],
                     "is_customer": a["is_customer"], "field_workers": a["field_workers"], "potential": pot})
    return rows


def gini(vals):
    v = sorted(vals)
    n = len(v)
    tot = sum(v)
    if n == 0 or tot <= 0:
        return 0.0
    return sum((2 * (i + 1) - n - 1) * x for i, x in enumerate(v)) / (n * tot)


def imbalance(vals):
    pos = [x for x in vals]
    lo = min(pos)
    return {"ratio": (max(pos) / lo) if lo > 0 else float("inf"), "gini": gini(pos),
            "max": max(pos), "min": lo}


def blockers(data, cfg):
    """Accounts that may not move, with the reason."""
    t = cfg["territory"]
    lim = cfg["as_of"] - dt.timedelta(days=t["recent_close_days"])
    block = {}
    for d in data["deals"]:
        acc = data["accounts"].get(d["account_id"])
        if acc is None:
            continue
        if d["outcome"] == "open" and d["stage"] in t["blocked_stages"]:
            block.setdefault(d["account_id"], "open deal %s in %s" % (d["deal_id"], d["stage"]))
        if (d["outcome"] == "won" and d["closed"] and d["closed"] >= lim and d["owner"] == acc["owner"]
                and acc["is_customer"]):
            block.setdefault(d["account_id"], "customer closed by its owner on %s" % d["closed"].isoformat())
    return block


def early_open_deals(data, cfg):
    t = cfg["territory"]
    out = {}
    for d in data["deals"]:
        if d["outcome"] == "open" and d["stage"] not in t["blocked_stages"]:
            out[d["account_id"]] = out.get(d["account_id"], 0) + 1
    return out


def rebalance(data, cfg, scored, hires):
    """Greedy minimum-move rebalance. Returns dict with owners, moves, slot table, metrics."""
    t = cfg["territory"]
    slots = {}
    for ae in sorted(data["aes"].values(), key=lambda a: a["rep_id"]):
        slots[ae["rep_id"]] = {"segments": set(ae["segments"]), "weight": 1.0, "hire": False}
    for h in hires:
        slots[h["hire_id"]] = {"segments": {h["segment"]}, "weight": t["hire_weight"], "hire": True}
    owner = {r["account_id"]: r["owner"] for r in scored}
    pot = {r["account_id"]: r["potential"] for r in scored}
    seg = {r["account_id"]: r["segment"] for r in scored}
    cust = {r["account_id"]: r["is_customer"] for r in scored}
    block = blockers(data, cfg)
    early = early_open_deals(data, cfg)
    total = sum(pot.values())
    wsum = sum(s["weight"] for s in slots.values())
    fair = {k: total * v["weight"] / wsum for k, v in slots.items()}
    book = {k: 0.0 for k in slots}
    for a, o in owner.items():
        book[o] += pot[a]
    before = dict(book)
    cap_out = {k: t["move_cap_share"] * before[k] for k in slots}
    moved_out = {k: 0.0 for k in slots}
    moves = []
    sse0 = sum((book[k] - fair[k]) ** 2 for k in slots)
    min_gain = t["min_gain_share"] * sse0
    accts = sorted(owner)
    moved = set()
    hire_slots = [k for k in slots if slots[k]["hire"]]
    # Phase 1 gives new hires their book first, so the move cap of a donor is not used up elsewhere.
    # Phase 2 balances all slots.
    for phase_slots in (hire_slots, list(slots)):
        for _ in range(10 * len(owner)):
            dev = {k: book[k] - fair[k] for k in slots}
            if all(abs(dev[k]) <= t["tolerance"] * fair[k] for k in phase_slots):
                break
            best = None
            for acc in accts:
                d = owner[acc]
                p = pot[acc]
                if acc in block or acc in moved or p <= 0 or moved_out[d] + p > cap_out[d] + 1e-9:
                    continue
                for r in phase_slots:
                    if r == d or seg[acc] not in slots[r]["segments"] or book[r] + p > fair[r] * (1 + t["tolerance"]):
                        continue
                    gain = 2 * p * (dev[d] - dev[r] - p)
                    if gain > min_gain and (best is None or gain > best[0] + 1e-9):
                        best = (gain, acc, r)
            if best is None:
                break
            _, acc, r = best
            d, p = owner[acc], pot[acc]
            moves.append({"account_id": acc, "segment": seg[acc], "from": d, "to": r, "potential": p,
                          "is_customer": cust[acc], "early_open_deals": early.get(acc, 0),
                          "from_pct_of_fair": book[d] / fair[d], "to_pct_of_fair": book[r] / fair[r],
                          "gain": best[0]})
            owner[acc] = r
            moved.add(acc)
            book[d] -= p
            book[r] += p
            moved_out[d] += p
    for m in moves:
        m["from_slot_after_pct"] = book[m["from"]] / fair[m["from"]]
        m["to_slot_after_pct"] = book[m["to"]] / fair[m["to"]]
    existing = [k for k in slots if not slots[k]["hire"]]
    norm_after = [book[k] / slots[k]["weight"] for k in slots]
    result = {
        "owner": owner, "moves": moves, "slots": slots, "fair": fair, "before": before, "after": book,
        "blocked": block, "total": total, "moved_out": moved_out, "cap_out": cap_out,
        "metrics_before": imbalance([before[k] for k in existing]),
        "metrics_after": imbalance(norm_after),
        "metrics_after_existing": imbalance([book[k] for k in existing]),
        "unresolved": sorted(k for k in slots if abs(book[k] - fair[k]) > t["tolerance"] * fair[k]),
        "n_accounts": {k: sum(1 for o in owner.values() if o == k) for k in slots},
        "n_accounts_before": {k: sum(1 for r in scored if r["owner"] == k) for k in slots},
    }
    return result


def move_reason(m, data, cfg, res):
    t = cfg["territory"]
    d, r = m["from"], m["to"]
    nm = lambda k: data["aes"][k]["name"] if k in data["aes"] else "new hire " + k
    kind = "customer (expansion potential)" if m["is_customer"] else "prospect"
    txt = ("%s held %d%% of fair share and %s held %d%%. The %s account is worth about EUR %d a year in potential. "
           "No open deal in %s and no recent close by the owner, and %s covers %s."
           % (nm(d), round(100 * m["from_pct_of_fair"]), nm(r), round(100 * m["to_pct_of_fair"]), kind,
              round(m["potential"]), " or ".join(t["blocked_stages"]), nm(r), m["segment"]))
    if m["early_open_deals"]:
        txt += " %d early-stage open deal(s) move with it." % m["early_open_deals"]
    return txt


def hire_support(base, scored, cfg, existing_slots):
    """Most hires a segment's account potential can carry: potential per slot must stay above a floor."""
    floor = cfg["territory"]["support_floor"]
    pot = {}
    for r in scored:
        pot[r["segment"]] = pot.get(r["segment"], 0.0) + r["potential"]
    avg = sum(pot.values()) / sum(existing_slots.values())
    out = {}
    for s in base["seg_order"]:
        room = pot.get(s, 0.0) / (floor * avg) - existing_slots[s] if avg > 0 else 0.0
        out[s] = max(0, int(room + 1e-9))
    return out, pot, avg

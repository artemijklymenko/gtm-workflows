"""The consolidation plan: quick wins, medium and large items with savings dated at renewal."""
import math

from .config import dec, eur
from .overlap import lost_when_retired, weighted_cover
from .renewals import act_by_for, effective_date, notice_by, status_for
from .rightsize import in_year, rightsize, seat_counts
from .usage import annual_cost, renewal_cost, renewal_unit_price

RUNGS = {"quick": "Q", "medium": "M", "large": "L"}


def effort_points(kind, users_to_move, tool, uncovered, cfg):
    e = cfg["plan"]["effort"]
    pts = e["base"][kind] + math.ceil(users_to_move / e["users_per_point"])
    if kind in ("retire", "replace"):
        pts += (e["writes_to_crm"] if tool["crm_link"] in ("writes", "both") else 0) + (e["personal_data"] if tool["personal"] else 0)
        pts += e["uncovered_points"] if uncovered > e["uncovered_share"] else 0
    label = "low" if pts <= e["low_max"] else "medium" if pts <= e["medium_max"] else "high"
    return pts, label


def risk_label(users, uncovered, tool, cfg, moves_a_tool=True):
    r = cfg["plan"]["risk"]
    if users >= r["high_users"] or (uncovered > r["high_uncovered"] and users >= r["high_uncovered_users"]):
        return "high"
    if users >= r["medium_users"] or (uncovered > r["medium_uncovered"] and users >= 1) or (moves_a_tool and tool["crm_link"] in ("writes", "both")):
        return "medium"
    return "low"


def leave_alone_set(data, cfg, tc):
    total = sum(r["annual_cost"] for r in tc.values() if r["annual_cost"] is not None)
    la = cfg["plan"]["leave_alone"]
    out = {}
    for tid, r in tc.items():
        if data.tools[tid]["category"] in cfg["plan"]["protected_categories"]:
            out[tid] = "System of record: never retired or replaced"
        elif r["annual_cost"] is not None and r["active_share"] >= la["min_active_share"] and r["annual_cost"] >= total * dec(str(la["min_cost_share"])):
            out[tid] = (f"Heavily used ({r['active_share']:.0%} of its standard seats active) and {r['annual_cost'] / total:.0%} of total spend. "
                        "Retiring it would cost more than it saves")
    return out


def _tool_seats(seat_rows):
    by = {}
    for s in seat_rows:
        by.setdefault(s["tool_id"], []).append(s)
    return by


def migration_sets(retire_id, keep_id, by_tool):
    """Users of the retired tool who would need a seat on the keeper. High case: active users. Low case: also under-used users and admins."""
    keep_users = {s["user_id"] for s in by_tool.get(keep_id, [])} if keep_id else set()
    high, low = [], []
    for s in by_tool.get(retire_id, []):
        if s["user_id"] in keep_users:
            continue
        if s["class"] == "active":
            high.append(s["user_id"])
            low.append(s["user_id"])
        elif s["class"] in ("underused", "quiet") or (s["class"] == "protected" and s["seat_type"] == "admin"):
            low.append(s["user_id"])
    return high, low


def build_plan(data, cfg, tc_rows, seat_rows, pairs, cal_rows, rs_rows):
    tc = {r["tool_id"]: r for r in tc_rows}
    cal = {r["tool_id"]: r for r in cal_rows}
    rs = {r["tool_id"]: r for r in rs_rows}
    by_tool = _tool_seats(seat_rows)
    la = leave_alone_set(data, cfg, tc)
    thr = cfg["overlap"]["threshold"]
    notes = []
    retire = {}    # tool -> dict(keep, reason, pair)
    keeps = set()

    # medium: retire the weaker tool of a flagged pair, strongest evidence first
    for p in sorted([p for p in pairs if p["flag_weighted"] and p["retire_weighted"] and p["tool_a"] in data.contracts and p["tool_b"] in data.contracts], key=lambda p: (-p["weighted_score"], p["tool_a"], p["tool_b"])):
        r, k = p["retire_weighted"], p["keep_weighted"]
        if r in la:
            notes.append((r, "leave_alone", la[r]))
            continue
        if r in retire or k in retire or r in keeps:
            continue
        retire[r] = {"keep": k, "why": f"Overlap with {data.tools[k]['name']}: {p['weighted_score']:.2f} of its use is covered", "pair": p}
        keeps.add(k)
    # medium: a tool with almost no use and no integration keeping it alive
    for tid in sorted(tc):
        if tid in retire or tid in keeps or tid in la or data.tools[tid]["category"] in cfg["plan"]["protected_categories"] or tid not in data.contracts:
            continue
        r = tc[tid]
        window_actions = sum(s["actions_window"] for s in by_tool.get(tid, []) if s["class"] in ("active", "underused", "quiet", "unused_lapsed"))
        integration_live = any(s["class"] == "protected" and s["seat_type"] == "integration" and s["actions_window"] > 0 for s in by_tool.get(tid, []))
        if r["seats_active"] <= cfg["plan"]["low_use_max_active"] and window_actions <= cfg["plan"]["low_use_max_actions"] and not integration_live:
            retire[tid] = {"keep": None, "why": f"Low use: {r['seats_active']} active user and {window_actions} key actions in the last two months", "pair": None}
    # large: one other tool carries more than half of the use but not enough to retire safely
    replace = {}
    for tid in sorted(tc):
        if tid in retire or tid in keeps or tid in la or tid not in data.caps or tid not in data.contracts:
            continue
        best, bk = 0.0, None
        for o in sorted(data.caps):
            if o == tid or o in retire or o not in data.contracts:
                continue
            c = weighted_cover(data.caps[tid], data.caps[o])
            if c > best:
                best, bk = c, o
        cost = tc[tid]["annual_cost"]
        if cfg["plan"]["replace_min_cover"] <= best < thr:
            if cost >= cfg["plan"]["replace_min_cost_eur"] and tc[tid]["active_share"] < cfg["plan"]["replace_max_active_share"]:
                replace[tid] = {"keep": bk, "cover": best}
            elif cost < cfg["plan"]["replace_min_cost_eur"]:
                notes.append((tid, "not_recommended", f"{data.tools[bk]['name']} carries {best:.2f} of its use, but at {cost:,.0f} a year a replacement project does not pay"))
            else:
                notes.append((tid, "not_recommended", f"{data.tools[bk]['name']} carries {best:.2f} of its use, but {tc[tid]['active_share']:.0%} of its standard seats are active, so there is no sign it is surplus"))
    for tid, why in la.items():
        if not any(n[0] == tid for n in notes):
            notes.append((tid, "leave_alone", why))
    for tid in sorted(cal):
        if cal[tid]["status"] == "missed":
            notes.append((tid, "locked_in", f"Notice deadline {cal[tid]['notice_deadline']} has passed. Renews on {cal[tid]['renewal_date']} and again for a full term. Nothing is booked until {cal[tid]['saving_starts']}"))

    items = []

    def owner(tid):
        return cfg["plan"]["owner_roles"].get(data.tools[tid]["owner_team"], cfg["plan"]["default_owner_role"]) if data.tools[tid]["owner_team"] else cfg["plan"]["default_owner_role"]

    def base_item(kind, rung, tid, action, detail, low, high, in_low, in_high, eff, users, uncovered, lost_text, moves=True):
        c = data.contracts[tid]
        pts, label = effort_points(kind, len(users) if isinstance(users, list) else users, data.tools[tid], uncovered, cfg)
        n_users = len(users) if isinstance(users, list) else users
        return {"rung": rung, "kind": kind, "tool_id": tid, "tool_name": data.tools[tid]["name"], "action": action, "detail": detail,
                "saving_low": eur(low), "saving_high": eur(high), "in_year_low": eur(in_low), "in_year_high": eur(in_high), "effective_date": eff,
                "effort": label, "effort_points": pts, "risk": risk_label(n_users, uncovered, data.tools[tid], cfg, moves), "users_affected": n_users,
                "lost": lost_text, "notice_by": notice_by(c, cfg), "act_by": act_by_for(c, cfg), "owner_role": owner(tid), "status": cal[tid]["status"]}

    extra_by_keeper_high, extra_by_keeper_low = {}, {}

    def keeper_delta(k, extra_high, extra_low):
        """Seat cost the keeper takes on. Returns (delta_high_case, delta_low_case, effective date of the keeper's renewal)."""
        if k is None or data.contracts[k]["price_model"] != "per_seat_month":
            return eur(0), eur(0), None
        c = data.contracts[k]
        cnt = seat_counts(seat_rows, k)
        base = rightsize(c, cnt, cfg)["saving_base"]
        prev_h, prev_l = extra_by_keeper_high.get(k, 0), extra_by_keeper_low.get(k, 0)
        def sav(extra):
            return rightsize(c, cnt, cfg, extra=extra)["saving_base"] if extra else base
        dh = sav(prev_h + extra_high) - sav(prev_h)
        dl = sav(prev_l + extra_low) - sav(prev_l)
        extra_by_keeper_high[k] = prev_h + extra_high
        extra_by_keeper_low[k] = prev_l + extra_low
        return eur(dh), eur(dl), effective_date(c, cfg)

    # medium items
    for tid in sorted(retire):
        info = retire[tid]
        c = data.contracts[tid]
        k = info["keep"]
        high_u, low_u = migration_sets(tid, k, by_tool)
        dh, dl, keff = keeper_delta(k, len(high_u), len(low_u))
        dh, dl = eur(-dh), eur(-dl)   # saving lost on the keeper: base saving minus saving with extra seats
        gross = renewal_cost(c)
        eff = effective_date(c, cfg)
        lost, unused_held = lost_when_retired(data.caps[tid], data.caps[k]) if (k and tid in data.caps) else ([], [])
        if not k and tid in data.caps:
            lost = [(cap, "none", sh) for cap, (lv, sh) in sorted(data.caps[tid].items()) if sh > 0]
        uncovered = sum(x[2] for x in lost)
        lost_text = "; ".join(f"{cap.replace('_', ' ')} ({how}, {sh:.0%} of its use)" for cap, how, sh in lost) or "Nothing that is used. Held but unused: " + (", ".join(u.replace("_", " ") for u in unused_held) or "none")
        net_high, net_low = gross - dh, gross - dl
        keff = keff or eff
        in_high = in_year(gross, eff, cfg) - in_year(dh, keff, cfg)
        in_low = in_year(gross, eff, cfg) - in_year(dl, keff, cfg)
        action = f"Retire {data.tools[tid]['name']}" + (f" and move its users to {data.tools[k]['name']}" if k else "")
        need = str(len(high_u)) if len(high_u) == len(low_u) else f"{len(high_u)} to {len(low_u)}"
        detail = info["why"] + (f". {need} {'user needs' if need == '1' else 'users need'} a seat on {data.tools[k]['name']}" if k else "")
        it = base_item("retire", "medium", tid, action, detail, net_low, net_high, in_low, in_high, eff, sorted(
            s["user_id"] for s in by_tool.get(tid, []) if s["class"] in ("active", "underused", "quiet")), uncovered, lost_text)
        it["keeper"] = k or ""
        it["users_low"] = len(low_u)
        items.append(it)

    # large items
    for tid in sorted(replace):
        info = replace[tid]
        c = data.contracts[tid]
        k = info["keep"]
        r = rs.get(tid)
        after_rs = renewal_cost(c, r["target_base"]) if r else renewal_cost(c)
        high_u, low_u = migration_sets(tid, k, by_tool)
        dh, dl, keff = keeper_delta(k, len(high_u), len(low_u))
        eff = effective_date(c, cfg)
        lost, unused_held = lost_when_retired(data.caps[tid], data.caps[k])
        uncovered = sum(x[2] for x in lost)
        lost_text = "; ".join(f"{cap.replace('_', ' ')} ({how}, {sh:.0%} of its use)" for cap, how, sh in lost)
        hi = after_rs - dh
        it = base_item("replace", "large", tid, f"Replace {data.tools[tid]['name']} with {data.tools[k]['name']} after a pilot",
                       f"{info['cover']:.2f} of its use is covered by {data.tools[k]['name']}. The low case books nothing until a pilot shows the rest can be dropped or rebuilt. "
                       f"The saving is counted after the seat right-sizing item for the same tool",
                       0, hi, 0, in_year(after_rs, eff, cfg) - in_year(dh, keff or eff, cfg), eff,
                       [s["user_id"] for s in by_tool.get(tid, []) if s["class"] in ("active", "underused", "quiet")], uncovered, lost_text)
        it["keeper"] = k
        it["users_low"] = len(low_u)
        items.append(it)

    # quick wins
    retired_ids = set(retire)
    quick_by_contract = {}
    for tid in sorted(rs):
        if tid in retired_ids:
            continue
        r = rs[tid]
        if r["removed_base"] <= 0 and r["removed_high"] <= 0:
            continue
        c = data.contracts[tid]
        eff = effective_date(c, cfg)
        cnt = r["counts"]
        parts = [f"{n} {w}" for n, w in ((r["unassigned"], "unassigned"), (cnt["leaver"], "held by leavers"), (cnt["unused_never"], "never used"), (cnt["unused_lapsed"], "unused for two months")) if n]
        extra_txt = f". Up to {r['removed_high'] - r['removed_base']} more under-used seats could go" if r["removed_high"] > r["removed_base"] else ""
        it = base_item("right_size", "quick", tid, f"Cut {c['seats_bought']} seats to {r['target_base']} at renewal",
                       "Seats not needed: " + ", ".join(parts) + f" ({r['headroom_note'] if 'headroom_note' in r else '10 percent headroom kept'})" + extra_txt,
                       r["saving_base"], r["saving_high"], in_year(r["saving_base"], eff, cfg), in_year(r["saving_high"], eff, cfg), eff, 0, 0.0,
                       "No active user loses access", moves=False)
        quick_by_contract.setdefault(tid, []).append(it)
        items.append(it)
    sh = cfg["plan"]["uplift_negotiation_share"]
    for tid in sorted(data.contracts):
        c = data.contracts[tid]
        if tid in retired_ids or c["uplift_pct"] < cfg["plan"]["uplift_flag_pct"]:
            continue
        seats_after = rs[tid]["target_base"] if tid in rs else None
        base_cost = annual_cost(c) if seats_after is None else eur(c["unit_price"] * seats_after * 12)
        uplift_eur = eur(base_cost * c["uplift_pct"] / 100)
        lo, hi = eur(uplift_eur * dec(str(sh["low"]))), eur(uplift_eur * dec(str(sh["high"])))
        eff = effective_date(c, cfg)
        it = base_item("uplift_negotiation", "quick", tid, f"Negotiate the {c['uplift_pct']} percent renewal uplift on {data.tools[tid]['name']}",
                       f"The uplift adds {uplift_eur:,.2f} a year on the seats that stay. Range assumes {sh['low']:.0%} to {sh['high']:.0%} of it is won back",
                       lo, hi, in_year(lo, eff, cfg), in_year(hi, eff, cfg), eff, 0, 0.0, "Nothing", moves=False)
        quick_by_contract.setdefault(tid, []).append(it)
        items.append(it)
    for tid in sorted(data.contracts):
        c = data.contracts[tid]
        if not c["auto_renew"] or tid in retired_ids:
            continue
        related = quick_by_contract.get(tid, [])
        missed = cal[tid]["status"] == "missed"
        if cal[tid]["status"] == "later" or (not related and not missed):
            continue
        protects = sum((i["saving_high"] for i in related), eur(0))
        eff = effective_date(c, cfg)
        action = ("Diarise the next notice date and ask the vendor for a mid-term reduction" if missed else "Turn off auto-renew, or send notice in writing")
        detail = (f"The notice deadline {cal[tid]['notice_deadline']} has passed, so this term rolls over. Nothing is booked before {eff}" if missed
                  else f"Notice protects the items above (up to {protects:,.2f} a year). A contract that rolls over silently keeps the old seat count and price")
        it = base_item("auto_renew_off", "quick", tid, action, detail, 0, 0, 0, 0, eff, 0, 0.0, "Nothing", moves=False)
        items.append(it)

    # order and number
    order = {"quick": 0, "medium": 1, "large": 2}
    items.sort(key=lambda i: (order[i["rung"]], i["act_by"], i["tool_id"], i["kind"]))
    n = {}
    for it in items:
        n[it["rung"]] = n.get(it["rung"], 0) + 1
        it["item_id"] = f"{RUNGS[it['rung']]}{n[it['rung']]:02d}"
    return items, sorted(set(notes))


def totals_by_rung(items):
    out = {}
    for rung in ("quick", "medium", "large"):
        its = [i for i in items if i["rung"] == rung]
        out[rung] = {"items": len(its), "low": sum((i["saving_low"] for i in its), eur(0)), "high": sum((i["saving_high"] for i in its), eur(0)),
                     "in_year_low": sum((i["in_year_low"] for i in its), eur(0)), "in_year_high": sum((i["in_year_high"] for i in its), eur(0))}
    out["all"] = {k: sum((out[r][k] for r in ("quick", "medium", "large")), 0 if k == "items" else eur(0)) for k in ("items", "low", "high", "in_year_low", "in_year_high")}
    return out

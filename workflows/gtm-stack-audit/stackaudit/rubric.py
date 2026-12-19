"""A scoring rubric for the next tool request, and the scorer."""
from .config import eur

CRITERIA = [
    ("capability_exists", "Does the stack already hold the capability?",
     "2 if no tool holds it, 1 if a tool holds it in part or does not use it, 0 if a tool in use already holds it in full"),
    ("pilot", "Is there a pilot on the company's own data before buying?", "2 yes, 1 planned, 0 no"),
    ("first_term", "Is the first term 12 months or shorter?", "2 for 12 months or less, 1 for up to 24, 0 for longer"),
    ("requirements", "Are the requirements written down?", "2 yes, 1 in part, 0 no"),
    ("support_reference", "Has post-sale support been reference-checked?", "2 for two or more customer references, 1 for one, 0 for none"),
    ("open_api", "Does it have an open API and let data move freely?", "2 open, 1 limited, 0 none"),
    ("crm_mapping", "Does every record it creates map back to the CRM?", "2 all, 1 some, 0 none"),
]


def capability_points(cap, data, tc):
    """Returns (points, tools that hold it)."""
    holders = []
    full_in_use = False
    partial = False
    for tid in sorted(data.caps):
        if cap in data.caps[tid]:
            lvl, share = data.caps[tid][cap]
            holders.append((tid, lvl, share))
            active = tc[tid]["seats_active"] if tid in tc else 0
            if lvl == 2 and share >= 0.05 and active > 0:
                full_in_use = True
            else:
                partial = True
    if full_in_use:
        return 0, holders
    return (1 if partial else 2), holders


def score_request(req, data, cfg, tc):
    pts = {}
    pts["capability_exists"], holders = capability_points(req["capability"], data, tc)
    pts["pilot"] = {"yes": 2, "planned": 1, "no": 0}[req["pilot"]]
    pts["first_term"] = 2 if req["term"] <= 12 else 1 if req["term"] <= 24 else 0
    pts["requirements"] = {"yes": 2, "partial": 1, "no": 0}[req["requirements"]]
    pts["support_reference"] = 2 if req["references"] >= 2 else req["references"]
    pts["open_api"] = {"open": 2, "limited": 1, "none": 0}[req["api"]]
    pts["crm_mapping"] = {"all": 2, "some": 1, "none": 0}[req["mapping"]]
    total = sum(pts.values())
    r = cfg["rubric"]
    blocking = [k for k in r["blocking"] if pts[k] == 0]
    zeros = [k for k, v in pts.items() if v == 0]
    if blocking:
        outcome = "decline"
        why = "Blocked: " + ", ".join(k.replace("_", " ") for k in blocking)
        if "capability_exists" in blocking:
            why += " (" + ", ".join(data.tools[h[0]]["name"] for h in holders if h[1] == 2) + " already holds it)"
    elif total >= r["approve_min"] and not zeros:
        outcome, why = "approve", "Every criterion scores at least 1 and the total reaches the approval mark"
    elif total >= r["pilot_min"]:
        outcome = "pilot first"
        why = (f"Total {total} is under the approval mark of {r['approve_min']}" if total < r["approve_min"] else f"Total {total} reaches the approval mark") + (
            ", and it scores zero on " + ", ".join(k.replace("_", " ") for k in zeros) if zeros else "")
    else:
        outcome, why = "decline", "Total is below the pilot mark"
    return {"request_id": req["request_id"], "title": req["title"], "capability": req["capability"], "annual_cost": eur(req["cost"]),
            "points": pts, "total": total, "outcome": outcome, "reason": why, "holders": holders}


def score_all(data, cfg, tc_rows):
    tc = {r["tool_id"]: r for r in tc_rows}
    return [score_request(r, data, cfg, tc) for r in data.requests]

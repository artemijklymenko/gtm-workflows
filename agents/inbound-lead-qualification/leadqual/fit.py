"""Step 5: fit from transparent rules. Segment and size from the CRM, then enrichment, then the message, then the form band."""
import re

from .read_message import fold_keep

VERTICALS = ("Logistics", "Field Services", "Retail", "Healthcare")


def vertical_from_text(text, cfg):
    """Vertical by keyword in the company text or message. 'Other' for a listed outside word. None when nothing matches."""
    t = fold_keep(text or "")
    words = set(re.findall(r"[a-z]+", t))
    for w in cfg["fit"]["outside_vertical_keywords"]:
        if w in words:
            return "Other"
    best, best_n = None, 0
    for v, kws in cfg["fit"]["vertical_keywords"].items():
        n = sum(1 for k in kws if fold_keep(k) in t)
        if n > best_n:
            best, best_n = v, n
    return best


def size_band(employees, cfg):
    sb = cfg["fit"]["size_bands"]
    return "SMB" if employees <= sb["smb_max"] else "Mid-Market" if employees <= sb["mid_max"] else "Enterprise"


def band_conflict(band, team_size, cfg):
    """True when the number in the message sits two or more bands away from the form band."""
    order = list(cfg["fit"]["band_ranges"])
    if not band or band not in order or not team_size:
        return False
    idx = next(i for i, b in enumerate(order) if cfg["fit"]["band_ranges"][b][0] <= team_size <= cfg["fit"]["band_ranges"][b][1])
    return abs(idx - order.index(band)) >= cfg["fit"]["conflict_band_steps"]


def assess(lead, match, enrichment, facts, crm, cfg):
    """Returns {fit, segment_id, vertical, employees, field_workers, basis, conflict, notes}.

    fit: strong, possible, below_minimum, outside_segments, unknown.
    strong needs the vertical from the CRM, enrichment or the company name, and the worker count from the CRM, enrichment or a number in the message.
    possible means a segment is found but the vertical rests on words in the message, or the size on the form band alone.
    """
    fc = cfg["fit"]
    minimum = fc["min_field_workers"]
    team = (facts or {}).get("team_size")
    notes = []
    vertical = vbasis = emp = fw = wbasis = None
    if match.get("account_id"):
        acct = crm.accounts[match["account_id"]]
        vertical, vbasis = crm.vertical_of_segment[acct["segment_id"]], "crm"
        emp, fw, wbasis = int(acct["employees"]), int(acct["field_workers"]), "crm"
    else:
        d = (enrichment or {}).get("data", {})
        if d.get("vertical"):
            vertical, vbasis = d["vertical"], "enrichment"
        if d.get("employees"):
            emp = d["employees"]
        if d.get("field_workers"):
            fw, wbasis = d["field_workers"], "enrichment"
    if vertical is None:
        v = vertical_from_text(lead["company"], cfg)
        if v:
            vertical, vbasis = v, "company"
        else:
            v = vertical_from_text(lead["message"], cfg)
            if v:
                vertical, vbasis = v, "message"
    if fw is None and team:
        fw, wbasis = team, "message"
        notes.append("workers from the message")
    lo = hi = None
    if fw is None and lead.get("team_size_band") in fc["band_ranges"]:
        lo, hi = fc["band_ranges"][lead["team_size_band"]]
        wbasis = "form"
    conflict = band_conflict(lead.get("team_size_band"), team, cfg)
    base = {"vertical": vertical, "employees": emp, "field_workers": fw, "basis": {"vertical": vbasis, "workers": wbasis}, "conflict": conflict, "segment_id": "", "notes": notes}
    if vertical == "Other":
        return {**base, "fit": "outside_segments"}
    known_below = (fw is not None and fw < minimum) or (hi is not None and hi < minimum)
    if known_below:
        return {**base, "fit": "below_minimum"}
    if vertical is None:
        return {**base, "fit": "unknown"}
    if fw is None and lo is None:
        return {**base, "fit": "unknown"}
    employees = emp if emp else (round(fw * fc["employees_per_field_worker"]) if fw is not None else lo)
    if not emp:
        notes.append("employees estimated" if fw is not None else "employees from the form band")
    seg = fc["segments"].get(vertical, {}).get(size_band(employees, cfg))
    if not seg:
        return {**base, "fit": "outside_segments"}
    strong = vbasis in ("crm", "enrichment", "company") and wbasis in ("crm", "enrichment", "message")
    return {**base, "fit": "strong" if strong else "possible", "segment_id": seg}

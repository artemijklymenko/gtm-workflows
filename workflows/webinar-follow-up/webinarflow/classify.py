"""Classify each registrant with transparent rules. Order and reason codes are in config.yaml and DESIGN.md."""
import re
from pathlib import Path

from .common import read_csv
from .intake import domain_kind, domain_of

CATEGORIES = ["open_deal", "customer", "target_account", "new_company_in_profile", "outside_profile", "competitor", "student_or_job_seeker", "unknown"]
CODE_RE = re.compile(r"\bk[- ]?(\d{2})\b")


def load_competitors(inputs_dir):
    rows = read_csv(Path(inputs_dir) / "competitors.csv")
    return {"domains": {r["domain"]: r["competitor_code"] for r in rows}, "codes": {r["competitor_code"] for r in rows}}


def _title_hit(title, keywords):
    t = (title or "").lower()
    return any(k in t for k in keywords)


def competitor_reason(reg, enr, comps, cfg):
    for e in reg["emails"]:
        if domain_of(e) in comps["domains"]:
            return "competitor_domain"
    m = CODE_RE.search((reg["company"] or "").lower())
    if m and f"K-{m.group(1)}" in comps["codes"]:
        return "competitor_company_text"
    if enr and enr["industry"] in cfg["enrichment"]["competitor_industries"]:
        return "competitor_industry"
    return None


def classify(reg, match, enr, crm, comps, cfg, event_end):
    """event_end: 'YYYY-MM-DDTHH:MM:SS'. enr: enrichment result or None. Returns a dict with category and reason."""
    out = {"category": "unknown", "reason": "", "account_id": "", "deal": None, "customer": None, "segment_id": "", "vertical": ""}
    c = cfg["classification"]
    r = competitor_reason(reg, enr, comps, cfg)
    if r:
        out.update(category="competitor", reason=r)
        return out
    kinds = {domain_kind(domain_of(e), cfg) for e in reg["emails"]}
    if "academic" in kinds:
        out.update(category="student_or_job_seeker", reason="student_domain")
        return out
    if _title_hit(reg["job_title"], c["student_title_keywords"]):
        out.update(category="student_or_job_seeker", reason="student_title")
        return out
    if match["status"] == "matched":
        a = match["account_id"]
        acc = crm.accounts[a]
        out.update(account_id=a, segment_id=acc["segment_id"], vertical=crm.segments[acc["segment_id"]]["vertical"])
        deal = crm.open_deal(a, event_end)
        cust = crm.customer_at(a, event_end)
        out["customer"], out["deal"] = cust, deal
        if deal:
            out.update(category="open_deal", reason="open_deal_" + deal["stage"].lower().replace(" ", "_"))
        elif cust:
            out.update(category="customer", reason="customer_active")
        else:
            out.update(category="target_account", reason="account_no_open_deal")
        return out
    # no account attached
    if _title_hit(reg["job_title"], c["consultant_title_keywords"]) and match["status"] != "unmatched":
        out.update(category="outside_profile", reason="outside_consultancy_title")
        return out
    if match["status"] == "queue":
        out.update(category="unknown", reason="unknown_" + match["reason"])
        return out
    # business domain, no account: the enrichment result decides
    if enr is None or enr["gaps"]:
        gap = "no_row" if enr is None or "no_row" in enr["gaps"] else "_".join(enr["gaps"])
        out.update(category="unknown", reason="unknown_enrichment_gap_" + gap)
        return out
    if enr["industry"] in cfg["enrichment"]["consulting_industries"]:
        out.update(category="outside_profile", reason="outside_consultancy")
    elif enr["vertical"] and enr["segment_id"]:
        out.update(category="new_company_in_profile", reason="in_profile_" + enr["segment_id"], segment_id=enr["segment_id"], vertical=enr["vertical"])
    elif enr["vertical"]:
        out.update(category="outside_profile", reason="outside_size", vertical=enr["vertical"])
    else:
        out.update(category="outside_profile", reason="outside_industry")
    return out

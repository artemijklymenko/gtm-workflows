"""Suppression and routing: from a classified, scored registrant to a list of follow-up actions (no timing yet)."""
import datetime as dt
from pathlib import Path

from .common import read_csv
from .compose import facts, opening_line
from .intake import domain_of
from .score import is_engaged

SALES_TEAMS = ("AE", "SDR")


def load_lists(inputs_dir):
    """Optional lists. A missing file gives an empty list and a message."""
    inputs_dir, messages, out = Path(inputs_dir), [], {}
    spec = {"do_not_contact.csv": "dnc", "support_escalations.csv": "escalations", "recent_touches.csv": "touches"}
    for fn, key in spec.items():
        p = inputs_dir / fn
        if p.exists():
            try:
                out[key] = read_csv(p)
            except Exception as e:   # unreadable file: treat as missing and say so
                out[key] = []
                messages.append(f"optional list {fn} could not be read ({type(e).__name__}); continuing with an empty list")
        else:
            out[key] = []
            messages.append(f"optional list {fn} is missing; continuing with an empty list")
    out["dnc_emails"] = {r["value"].strip().lower() for r in out["dnc"] if r["kind"] == "email"}
    out["dnc_domains"] = {r["value"].strip().lower() for r in out["dnc"] if r["kind"] == "domain"}
    return out, messages


def suppression(rec, lists, event_end, cfg):
    """Returns dict(reason, teams): reason is do_not_contact, open_escalation, recent_touch or ''. teams: set of teams with a recent touch."""
    emails = rec["reg"]["emails"]
    if any(e in lists["dnc_emails"] or domain_of(e) in lists["dnc_domains"] for e in emails):
        return {"reason": "do_not_contact", "teams": set()}
    day = dt.date.fromisoformat(event_end[:10])
    acc = rec["cls"]["account_id"]
    if acc:
        for r in lists["escalations"]:
            if r["account_id"] != acc or r["status"] not in cfg["routing"]["suppression"]["escalation_open_statuses"]:
                continue
            opened = dt.date.fromisoformat(r["opened_on"])
            closed = dt.date.fromisoformat(r["closed_on"]) if r["closed_on"] else None
            if opened <= day and (closed is None or closed > day):
                return {"reason": "open_escalation", "teams": set()}
    teams = set()
    for r in lists["touches"]:
        if r["email"].strip().lower() in emails:
            d = dt.date.fromisoformat(r["touched_on"])
            if 0 <= (day - d).days <= cfg["routing"]["suppression"]["recent_touch_days"]:
                teams.add(r["team"])
    return {"reason": "recent_touch" if teams else "", "teams": teams}


def sdr_for(segment_id, cfg):
    for sid in sorted(cfg["routing"]["sdr_segments"]):
        if segment_id in cfg["routing"]["sdr_segments"][sid]:
            return sid
    return ""


def _action(team, kind, owner_id, crm, title, body, **kw):
    a = {"team": team, "kind": kind, "owner_id": owner_id, "owner_name": crm.rep_name(owner_id) if owner_id else "Marketing nurture", "title": title, "body": body, "priority": "normal", "pool": ""}
    a.update(kw)
    return a


def plan(rec, lists, webinar, crm, cfg):
    """Fills rec['actions'], rec['follow_up'], rec['suppression']. Actions carry no times."""
    reg, cls, eng = rec["reg"], rec["cls"], rec["eng"]
    cat = cls["category"]
    duration = int(webinar["duration_minutes"])
    sup = suppression(rec, lists, webinar["end"], cfg)
    rec["suppression"] = sup["reason"]
    acts = []
    who = f"{reg['name']} ({reg['job_title'] or 'title not given'})"
    acc_name = crm.accounts[cls["account_id"]]["name"] if cls["account_id"] else reg["company"] or "company not given"
    base = " ".join(facts(reg, duration))
    if cat == "open_deal":
        d = cls["deal"]
        deal_txt = f"Deal {d['deal_id']}, stage {d['stage']}, EUR {d['amount_eur']:,.0f}."
        if reg["attended"]:
            acts.append(_action("AE", "ae_task", d["owner_ae_id"], crm, f"Buyer attended the webinar: {reg['name']} at {acc_name}",
                                f"{who} at {acc_name}. {deal_txt} {base}", priority="high", deal_id=d["deal_id"]))
        else:
            acts.append(_action("AE", "ae_note", d["owner_ae_id"], crm, f"Contact registered, did not attend: {reg['name']} at {acc_name}", f"{who} at {acc_name}. {deal_txt} {base}", deal_id=d["deal_id"]))
            acts.append(_action("MKT", "nurture_no_show", "", crm, "Nurture: missed the webinar", "Recording and slides.", pool="nurture"))
        if cls["customer"]:
            acts.append(_action("CSM", "csm_note", cls["customer"]["csm_id"], crm, f"Customer contact in an open deal attended: {reg['name']}", f"{who} at {acc_name}. {deal_txt} {base}"))
    elif cat == "customer":
        csm = cls["customer"]["csm_id"]
        acts.append(_action("CSM", "csm_note", csm, crm, f"Customer contact at the webinar: {reg['name']} at {acc_name}", f"{who} at {acc_name}. {base}"))
        if reg["attended"] and reg["question"]:
            acts.append(_action("CSM", "csm_task", csm, crm, f"Customer question: {reg['name']} at {acc_name}", f'{who} at {acc_name}. Asked: "{reg["question"]}" {base}', priority="high"))
    elif cat in ("target_account", "new_company_in_profile"):
        seg = cls["segment_id"]
        sdr = sdr_for(seg, cfg)
        if reg["attended"] and is_engaged(reg, eng, cfg):
            if sdr:
                acts.append(_action("SDR", "sdr_task", sdr, crm, f"Engaged attendee: {reg['name']} at {acc_name}",
                                    f"{who} at {acc_name}. Segment {seg}. Score {eng['score']:.1f} ({eng['band']}). {base} Suggested opening: {opening_line(reg, webinar['title'], duration)}",
                                    pool="sdr", rank=(-eng["score"], -reg["minutes"], rec["person_key"])))
            else:
                rec["held_reason"] = "no_sdr_for_segment"
        elif reg["attended"]:
            acts.append(_action("MKT", "nurture_attended", "", crm, "Nurture: attended, low engagement", "Recording, slides and one related resource.", pool="nurture"))
        else:
            acts.append(_action("MKT", "nurture_no_show", "", crm, "Nurture: missed the webinar", "Recording and slides.", pool="nurture"))
    # categories with no sales follow-up or held for a person produce no actions
    # suppression
    status = ""
    if sup["reason"] == "do_not_contact":
        acts, status = [], "suppressed_do_not_contact"
    elif sup["reason"] == "open_escalation":
        acts, status = [a for a in acts if a["team"] == "CSM"], "suppressed_open_escalation"
    elif sup["reason"] == "recent_touch":
        out, affected = [], False
        for a in acts:
            if a["team"] in sup["teams"]:
                affected = True
                if a["team"] == "MKT":
                    continue
                a = dict(a, kind=a["kind"].replace("_task", "_note_recent_touch"), pool="", title="No new outreach, recent contact: " + a["title"])
                a.pop("rank", None)
            out.append(a)
        if affected:
            acts, status = out, "recent_touch_" + "_".join(sorted(sup["teams"])).lower()
        else:
            rec["suppression"] = ""     # a touch by a team that had nothing to send changes nothing
    rec["actions"] = acts
    if status:
        rec["follow_up"] = status
    elif cat in ("outside_profile", "competitor", "student_or_job_seeker"):
        rec["follow_up"] = "no_follow_up_" + cls["reason"]
    elif cat == "unknown":
        rec["follow_up"] = "held_for_review_" + cls["reason"]
    elif rec.get("held_reason"):
        rec["follow_up"] = "held_for_review_" + rec["held_reason"]
    else:
        rec["follow_up"] = "+".join(a["kind"] for a in acts)
    return rec

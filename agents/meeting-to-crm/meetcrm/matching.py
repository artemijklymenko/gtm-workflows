"""Match a meeting note to one open deal. Ambiguous or missing matches go to a person. Nothing is guessed."""
from dataclasses import dataclass

from .names import INTERNAL_DOMAIN, domain_of, email_domain


@dataclass
class Match:
    status: str            # matched | manual
    deal_id: str = ""
    reason: str = ""       # for manual: conflict | no_match | ambiguous | unknown_deal | deal_closed | no_external_attendee | no_open_deal | bad_metadata


def external_domains(attendees):
    out = []
    for a in attendees:
        d = email_domain(a)
        if d and d != INTERNAL_DOMAIN and d not in out:
            out.append(d)
    return out


def match_note(meeting, deals, accounts):
    """`meeting`: dict with deal_id and attendees (list of emails). `deals`: deal_id -> record with account_id and status.
    `accounts`: account_id -> account name. Returns a Match."""
    domains = external_domains(meeting.get("attendees") or [])
    by_domain = {domain_of(name): aid for aid, name in accounts.items()}
    did = (meeting.get("deal_id") or "").strip()
    if did:
        deal = deals.get(did)
        if deal is None:
            return Match("manual", "", "unknown_deal")
        if deal.get("status", "open") != "open":
            return Match("manual", "", "deal_closed")
        if not domains:
            return Match("manual", "", "no_external_attendee")
        if any(by_domain.get(d) == deal["account_id"] for d in domains):
            return Match("matched", did)
        return Match("manual", "", "conflict")
    if not domains:
        return Match("manual", "", "no_external_attendee")
    known = sorted({by_domain[d] for d in domains if d in by_domain})
    if not known:
        return Match("manual", "", "no_match")
    if len(known) > 1:
        return Match("manual", "", "ambiguous")
    open_deals = sorted(d for d, r in deals.items() if r["account_id"] == known[0] and r.get("status", "open") == "open")
    if len(open_deals) == 1:
        return Match("matched", open_deals[0])
    return Match("manual", "", "ambiguous" if open_deals else "no_open_deal")

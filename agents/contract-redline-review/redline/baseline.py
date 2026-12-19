"""The rules baseline for the `classify_change` step: keywords and numbers, written the way a careful person would in an afternoon.

For each changed sentence it takes the stricter of two readings. One reading is numeric (digits and words placed
in the playbook bands). The other is a list of phrases per clause that signal a playbook position. When neither
reading finds anything, it answers "cannot tell", which routes to Legal.

It is the comparison point a model has to beat. It is not a strawman and it is not a lookup of the answers:
the phrases below come from the playbook's own descriptions.

Known blind spots, each shown by the eval set: a sentence with one recognised part and one unrecognised part
(only the recognised part is read), a serious edit that keeps the standard phrase, and a change spread over two clauses.
"""
import re

from . import numeric
from .playbook import SEVERITY
from .text import quantities

I = re.I

# (position id, pattern, kinds). Kinds "modified" and "added" read the new text. Kind "deleted" reads the removed text.
SIGNALS = {
    "fees_payment": [
        ("late_interest_removed", r"\bno interest\b|interest[^.]*(?:waived|not be charged|shall not (?:accrue|apply)|will not)", ("modified", "added")),
        ("late_interest_removed", r"interest on late", ("deleted",)),
    ],
    "term_renewal": [
        ("auto_renewal_removed", r"not renew automatically|no automatic renewal|ends at the end of the initial term|renews? only (?:by|if|with|upon)|by mutual (?:written )?agreement|expires? at the end", ("modified", "added")),
        ("auto_renewal_removed", r"renews automatically", ("deleted",)),
    ],
    "termination": [
        ("tfc_with_refund", r"for convenience[^.]*refund|refund[^.]*for convenience", ("modified", "added")),
        ("tfc_added", r"(?:terminate|termination)[^.]*(?:for convenience|without cause)|for convenience", ("modified", "added")),
    ],
    "liability": [
        ("cap_carve_out", r"not count|excluded from|outside the (?:limit|cap)|in addition to the (?:limit|cap)|does not apply|shall not apply|except for|exceptions? to the (?:limit|cap)", ("modified", "added")),
    ],
    "indemnities": [
        ("indemnity_cap_removed", r"not (?:be )?subject to (?:the|any) (?:limit|cap)|uncapped|unlimited|in addition to the (?:limit|cap)|without limit", ("modified", "added")),
        ("indemnity_cap_removed", r"subject to the limit", ("deleted",)),
        ("indemnity_scope_broad", r"all (?:losses|claims|damages|liabilities|costs)|any breach of|data breach|regulatory (?:fine|penalt)|including (?:consequential|indirect)", ("modified", "added")),
    ],
    "data_protection": [
        ("residency_eu", r"within the european union", ("modified", "added")),
        ("residency_country", r"(?:store|stored|hosted|located|processed)[^.]*(?:within|in) (?!the european (?:economic area|union))(?:[A-Z][a-z]+)", ("modified", "added")),
    ],
    "service_levels": [
        ("sla_sole_remedy_removed", r"only remedy", ("deleted",)),
        ("sla_sole_remedy_removed", r"in addition to (?:any )?(?:other )?(?:rights|remedies)|not (?:the )?(?:sole|only|exclusive) remedy", ("modified", "added")),
    ],
    "intellectual_property": [
        ("ip_assignment", r"assigns? to the customer|customer (?:shall )?owns? (?:all|the)[^.]*(?:services|platform|improvements)|ownership of the services", ("modified", "added")),
        ("ip_custom_work", r"bespoke|custom(?:ised)? (?:development|work|features)|specially (?:developed|built)|developed (?:for|specifically for) the customer", ("modified", "added")),
    ],
    "assignment": [
        ("assign_reasonable_consent", r"unreasonably withheld", ("modified", "added")),
        ("assign_restricted", r"supplier (?:may|shall) not assign|consent,? including (?:to )?(?:an )?(?:affiliate|successor)", ("modified", "added")),
    ],
    "publicity": [
        ("pub_no_use", r"(?:shall|will) not (?:use|name|display|refer)|may not (?:use|name|display)|without the customer's (?:prior )?(?:written )?(?:consent|approval)", ("modified", "added")),
    ],
    "audit_rights": [
        ("audit_notice_under_10", r"at any time|without notice|no notice", ("modified", "added")),
        ("audit_onsite", r"on-?site|more than once|twice|two audits|three audits", ("modified", "added")),
    ],
    "security": [
        ("sec_customer_pentest", r"customer[^.]*(?:conduct|carry out|run)[^.]*penetration|penetration test[^.]*(?:by|on behalf of) the customer", ("modified", "added")),
        ("sec_pentest_summary", r"summary of[^.]*penetration test", ("modified", "added")),
        ("sec_questionnaire", r"security questionnaire", ("modified", "added")),
        ("sec_cert_removed", r"certification", ("deleted",)),
    ],
    "subcontractors": [
        ("sub_prior_consent", r"prior (?:written )?(?:consent|approval)", ("modified", "added")),
        ("sub_objection", r"object to[^.]*subcontractor", ("modified", "added")),
    ],
    "service_changes": [
        ("changes_consent", r"customer's (?:prior )?(?:written )?(?:consent|approval)|(?:consent|approval) of the customer", ("modified", "added")),
        ("changes_notice", r"\d+ days' notice of any (?:update|change)|notice of any update that materially", ("modified", "added")),
    ],
    "notices": [
        ("notices_contact_update", r"copy to|attention of|addressed to|legal department", ("modified", "added")),
    ],
    "new_clause": [
        ("new_mfc", r"most[- ]favou?red|no higher than|lower price|price[- ]match|best price|no less favourable", ("modified", "added")),
        ("new_exclusivity", r"exclusiv|non-compete|shall not (?:sell|provide|offer)[^.]*competitor", ("modified", "added")),
    ],
}


def _signal_hits(playbook, clause_id, kind, before, after):
    hits = []
    for pid, pattern, kinds in SIGNALS.get(clause_id, []):
        if kind not in kinds:
            continue
        text = before if kind == "deleted" else after
        m = re.search(pattern, text, I if pid != "residency_country" else 0)
        if m:
            hits.append((pid, m.group(0)))
    if clause_id == "confidentiality" and kind != "deleted":
        years = [q.value for q in quantities(after) if q.unit == "years"]
        if years and max(years) > 5 or re.search(r"indefinite|perpetual", after, I):
            hits.append(("conf_perpetual", after))
        elif years and max(years) == 5 and not numeric.residual_words(before, after):
            hits.append(("conf_5_years", after))
    if clause_id == "governing_law" and kind != "deleted":
        named = playbook.named_country(after)
        if named:
            hits.append(("law_customer_eu", after))
        elif re.search(r"laws? of ireland|courts? of dublin", after, I):
            if not numeric.residual_words(before, after):       # the standard place, with nothing else changed
                hits.append(("law_standard", after))
        elif re.search(r"governed by|laws? of|courts? of|jurisdiction", after, I):
            hits.append(("law_other", after))
    return hits


def baseline_classify(payload):
    """Handler for the `classify_change` step. `payload` carries the playbook, clause id, change and deal."""
    pb, cid, ch, deal = payload["playbook"], payload["clause_id"], payload["change"], payload.get("deal")
    kind, before, after = ch["kind"], ch.get("before", ""), ch.get("after", "")
    quote = before if kind == "deleted" else after
    residual = None
    candidates = []                                        # (severity, order, position id, matched text)
    if kind != "deleted":
        f = numeric.strictest(numeric.findings(pb, cid, after, deal, payload.get("cfg"), before=before))
        if f is not None and f.position_id:
            candidates.append((SEVERITY[f.outcome], 0, f.position_id, after))
        elif f is not None and f.residual:
            residual = f
        elif f is not None:                                # implausible or inconsistent number
            return {"outcome": "needs_approval", "position_id": None, "description": f.reason, "quote": after}
    for i, (pid, matched) in enumerate(_signal_hits(pb, cid, kind, before, after), 1):
        pos = pb.position(cid, pid)
        if pos:
            res = pb.resolve(pos, deal, after)[0]
            candidates.append((SEVERITY[res], i, pid, matched))
    if residual is not None and (not candidates or max(c[0] for c in candidates) < SEVERITY["cannot_tell"]):
        return {"outcome": "cannot_tell", "position_id": None, "description": residual.reason, "quote": after}
    if not candidates:
        if cid == "new_clause":
            return {"outcome": "needs_approval", "position_id": "new_other", "description": "A clause that is not in the standard agreement.", "quote": quote}
        return {"outcome": "cannot_tell", "position_id": None, "description": "The change could not be matched to a playbook position.", "quote": quote}
    candidates.sort(key=lambda c: (-c[0], c[1]))
    _, _, pid, matched = candidates[0]
    pos = pb.position(cid, pid)
    verb = {"modified": "Changed", "added": "Added", "deleted": "Removed"}[kind]
    return {"outcome": pos["outcome"], "position_id": pid, "description": f"{verb} text matches the position: {pos['description']}",
            "quote": quote if len(matched) > 200 else (matched if matched in quote else quote)}

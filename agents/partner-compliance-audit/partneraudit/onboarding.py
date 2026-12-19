"""Part A: read an application against the onboarding requirements. Rules only, no model.

Reads text documents, extracts dates, names and amounts with patterns, and reports each requirement as met or not,
with the requirement quoted and the line that was read. A missing document, an empty one and one whose date cannot
be read are three different findings. Nothing is guessed.

Does not protect against: a document that is well formed and false. Legal still reads what the applicant signed.
"""
import re
from datetime import date
from pathlib import Path

from .textutil import entity_key, find_amounts, find_dates

DOCS = ("registration", "insurance", "data_protection", "code_of_conduct", "consultants", "references")
NOT_A_PERSON = re.compile(r"mailbox|team|department|office|privacy|info\b|support|generic|shared|dpo@|admin", re.IGNORECASE)


def load_application(folder):
    """{document: text or None (missing) or '' (empty) or False (unreadable)} for one applicant folder."""
    out = {}
    for d in DOCS:
        p = Path(folder) / f"{d}.txt"
        if not p.is_file():
            out[d] = None
            continue
        try:
            out[d] = p.read_text(encoding="utf-8").strip()
        except (UnicodeDecodeError, OSError):
            out[d] = False
    return out


def _field(text, label):
    """The first line that starts with `label:` and its value, or (None, None)."""
    for line in (text or "").splitlines():
        m = re.match(rf"\s*{re.escape(label)}\s*:\s*(.*)$", line, re.IGNORECASE)
        if m:
            return line.strip(), m.group(1).strip()
    return None, None


def _cutoff(as_of, months):
    y, m = divmod(as_of.year * 12 + as_of.month - 1 - months, 12)
    day = min(as_of.day, [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m])
    return date(y, m + 1, day)


def _state(docs, key):
    v = docs.get(key)
    if v is None:
        return "missing"
    if v is False or v == "":
        return "unreadable" if v is False else "empty"
    return "ok"


def _doc_problem(req, name, state):
    words = {"missing": f"The {name} was not received.", "empty": f"The {name} was received but it is empty.",
             "unreadable": f"The {name} was received but could not be read as text."}
    asks = {"missing": f"Send the {name}.", "empty": f"Send the {name} again with its content.", "unreadable": f"Send the {name} again as a plain text or PDF with text."}
    return {"req": req, "kind": state, "found": "", "problem": words[state], "ask": asks[state]}


def check_application(applicant, docs, rulebook, cfg, as_of):
    """Return {applicant, entity, status, issues, passed}. Each issue has req, kind, found (a quote), problem, ask."""
    on = cfg["onboarding"]
    issues, passed = [], []
    names = {}

    # O1 registration
    st = _state(docs, "registration")
    if st != "ok":
        issues.append(_doc_problem("O1", "company registration document", st))
    else:
        line, val = _field(docs["registration"], "Date of issue")
        dates = find_dates(val or "")
        if not dates:
            issues.append({"req": "O1", "kind": "unreadable_date", "found": line or "", "problem": "The date of issue cannot be read.",
                           "ask": "Give the date of issue as day month year, for example 2 March 2026."})
        else:
            issued = dates[0][0]
            cutoff = _cutoff(as_of, on["registration_max_age_months"])
            if issued > as_of:
                issues.append({"req": "O1", "kind": "future_date", "found": line, "problem": f"The date of issue {issued} is after the review date {as_of}.", "ask": "Send the registration document with the correct date."})
            elif issued < cutoff:
                issues.append({"req": "O1", "kind": "too_old", "found": line, "problem": f"The document was issued on {issued}. It must be dated {cutoff} or later.", "ask": "Send a registration document issued in the last 12 months."})
            else:
                passed.append(("O1", line))
        _, nm = _field(docs["registration"], "Registered name")
        if nm:
            names["registration"] = nm

    # O3 insurance
    st = _state(docs, "insurance")
    if st != "ok":
        issues.append(_doc_problem("O3", "liability insurance certificate", st))
    else:
        text = docs["insurance"]
        _, nm = _field(text, "Insured")
        if nm:
            names["insurance"] = nm
        cl, cv = _field(text, "Cover per claim")
        amounts = find_amounts(cv or "")
        problems = []
        if not amounts:
            problems.append({"req": "O3", "kind": "unreadable_amount", "found": cl or "", "problem": "The cover amount cannot be read.", "ask": "State the cover per claim in euro, for example EUR 2,000,000."})
        elif amounts[0][0] < on["min_cover_eur"]:
            problems.append({"req": "O3", "kind": "cover_below_minimum", "found": cl, "problem": f"The cover is EUR {amounts[0][0]:,.0f} per claim. The minimum is EUR {on['min_cover_eur']:,.0f}.", "ask": "Send a certificate with cover at or above the minimum."})
        fl, fv = _field(text, "Valid from")
        tl, tv = _field(text, "Valid to")
        fd, td = find_dates(fv or ""), find_dates(tv or "")
        if not td or not fd:
            problems.append({"req": "O3", "kind": "unreadable_date", "found": (tl or fl or ""), "problem": "The validity dates cannot be read.", "ask": "Send a certificate that shows valid from and valid to dates."})
        elif td[0][0] < as_of:
            problems.append({"req": "O3", "kind": "expired", "found": tl, "problem": f"The certificate ended on {td[0][0]}, before the review date {as_of}.", "ask": "Send a certificate that is in date on the review date."})
        elif fd[0][0] > as_of:
            problems.append({"req": "O3", "kind": "not_yet_valid", "found": fl, "problem": f"The certificate starts on {fd[0][0]}, after the review date {as_of}.", "ask": "Send a certificate that is already in force."})
        if problems:
            issues.extend(problems)
        else:
            passed.append(("O3", f"{cl}; {tl}"))

    # O4 data protection contact
    st = _state(docs, "data_protection")
    if st != "ok":
        issues.append(_doc_problem("O4", "data protection contact", st))
    else:
        nl, nv = _field(docs["data_protection"], "Name")
        el, ev = _field(docs["data_protection"], "Email")
        if not nv or NOT_A_PERSON.search(nv) or len(nv.split()) < 2:
            issues.append({"req": "O4", "kind": "not_named", "found": nl or "", "problem": "The contact is not a named person.", "ask": "Name one person as data protection contact."})
        elif not ev or "@" not in ev:
            issues.append({"req": "O4", "kind": "no_email", "found": nl, "problem": "The contact has no work email address.", "ask": "Add the work email address of the named person."})
        else:
            passed.append(("O4", nl))

    # O5 code of conduct
    st = _state(docs, "code_of_conduct")
    if st != "ok":
        issues.append(_doc_problem("O5", "signed code of conduct", st))
    else:
        text = docs["code_of_conduct"]
        _, nm = _field(text, "Partner")
        if nm:
            names["code of conduct"] = nm
        sl, sv = _field(text, "Status")
        dl, dv = _field(text, "Signature date")
        if not sv or sv.strip().lower() != "signed" or not find_dates(dv or ""):
            issues.append({"req": "O5", "kind": "not_signed", "found": sl or dl or "", "problem": "The code of conduct is not signed, or the signature date is missing.", "ask": "Send the code of conduct signed and dated."})
        else:
            passed.append(("O5", sl))

    # O6 certified consultants
    st = _state(docs, "consultants")
    if st != "ok":
        issues.append(_doc_problem("O6", "list of certified consultants", st))
    else:
        valid, expired, unreadable = [], [], []
        for line in docs["consultants"].splitlines():
            if not re.match(r"\s*\d+\.", line):
                continue
            ds = find_dates(line.split("valid until", 1)[-1]) if "valid until" in line.lower() else []
            if not ds:
                unreadable.append(line.strip())
            elif ds[0][0] >= as_of:
                valid.append(line.strip())
            else:
                expired.append(line.strip())
        if len(valid) >= on["min_certified_consultants"]:
            passed.append(("O6", valid[0]))
        else:
            found = "; ".join((unreadable + expired)[:2])
            why = []
            if expired:
                why.append(f"{len(expired)} certificate(s) expired before the review date")
            if unreadable:
                why.append(f"{len(unreadable)} date(s) cannot be read")
            if not why:
                why.append("no consultant is listed")
            issues.append({"req": "O6", "kind": "no_valid_consultant", "found": found, "problem": "No consultant has a certificate that is in date: " + ", ".join(why) + ".",
                           "ask": "List at least one consultant whose certificate is valid on the review date, with the date written as day month year."})

    # O7 references
    st = _state(docs, "references")
    if st != "ok":
        issues.append(_doc_problem("O7", "customer references", st))
    else:
        good = [ln.strip() for ln in docs["references"].splitlines() if re.match(r"\s*\d+\.", ln) and re.search(r"role:", ln, re.IGNORECASE) and re.search(r"project year:", ln, re.IGNORECASE)]
        if len(good) >= on["min_references"]:
            passed.append(("O7", good[0]))
        else:
            issues.append({"req": "O7", "kind": "too_few", "found": good[0] if good else "", "problem": f"{len(good)} complete reference(s) given. At least {on['min_references']} are needed.",
                           "ask": "Add references with a customer label, a role and a project year."})

    # O2 entity names across the documents that were received
    keys = {doc: entity_key(n) for doc, n in names.items()}
    if len(set(keys.values())) > 1:
        shown = "; ".join(f"{doc}: {names[doc]}" for doc in sorted(names))
        issues.append({"req": "O2", "kind": "name_mismatch", "found": shown, "problem": "The legal entity name is not the same on every document.", "ask": "Send documents that all name the same legal entity, or explain the difference in writing."})
    elif len(keys) >= 2:
        passed.append(("O2", "; ".join(f"{d}: {names[d]}" for d in sorted(names))))

    order = {r["id"]: i for i, r in enumerate(rulebook["onboarding"])}
    issues.sort(key=lambda x: order[x["req"]])
    entity = next(iter(names.values()), "") if names else ""
    return {"applicant": applicant, "entity": names.get("registration") or entity, "status": "ready" if not issues else "not_ready",
            "issues": issues, "passed": sorted(passed, key=lambda x: order[x[0]])}


def render_result(res, rulebook, as_of):
    """The text that can be sent to the applicant. Third person only."""
    req = {r["id"]: r for r in rulebook["onboarding"]}
    a = res["applicant"]
    lines = [f"# Partner application {a}: result", "", f"Review date: {as_of}", f"Result: {'ready' if res['status'] == 'ready' else 'not ready'}", ""]
    if res["status"] == "ready":
        lines += [f"Nethbrook has reviewed the documents received for application {a}. All seven requirements are met. The application goes to Legal for the partner agreement.", ""]
    else:
        n = len(res["issues"])
        lines += [f"Nethbrook has reviewed the documents received for application {a}. {n} item{'s need' if n != 1 else ' needs'} attention before the application can go to Legal.", "",
                  "## Items to fix", ""]
        for i, it in enumerate(res["issues"], 1):
            r = req[it["req"]]
            lines += [f"### {i}. {r['name']} (requirement {it['req']})", "", f"Requirement: \"{r['text']}\"", ""]
            if it["found"]:
                lines += [f"Read in the documents: \"{it['found']}\"", ""]
            lines += [f"Problem: {it['problem']}", "", f"What to send: {it['ask']}", ""]
    if res["passed"]:
        lines += ["## Checked and fine", ""]
        lines += [f"- {req[rid]['name']} (requirement {rid}): \"{q}\"" for rid, q in res["passed"]]
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"

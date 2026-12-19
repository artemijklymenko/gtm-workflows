"""Deterministic generator for what the shared data lacks: billing details with gaps, CRM edits, close times, the manual baseline.

Writes inputs/*.csv (read by the pipeline) and answer/injected_problems.csv (read only by validation code).
Every gap and edit is injected by this build, so any check against them is a check of the build against itself.
"""
import csv
import math
import random
import re
from pathlib import Path

from .crm import invoiceable_deals, load_crm, scope_deals

FILES = {
    "billing": "billing_details.csv",
    "corrections": "corrections.csv",
    "edits": "crm_edits.csv",
    "close_times": "crm_close_times.csv",
    "baseline": "manual_baseline.csv",
}
ANSWER_FILE = "injected_problems.csv"
BILLING_COLS = ["customer_id", "account_id", "country", "legal_entity", "billing_contact_name", "billing_contact_email",
                "vat_id", "po_required", "po_number", "billing_frequency", "payment_terms_days", "billing_currency"]
FIRST = ["Anna", "Jonas", "Marta", "Pieter", "Sofie", "Luca", "Elise", "Tomas", "Ines", "Henrik", "Clara", "Mateo"]
LAST = ["Brandt", "Rossi", "Dubois", "Vermeer", "Kowal", "Lindqvist", "Garcia", "Meyer", "Costa", "Novak", "Hansen", "Moreau"]
SUFFIX = {"Germany": "GmbH", "France": "SAS", "Spain": "S.L.", "Netherlands": "B.V.", "Italy": "S.r.l.", "Belgium": "BV",
          "United Kingdom": "Ltd", "Austria": "GmbH", "Poland": "Sp. z o.o.", "Sweden": "AB", "Denmark": "A/S",
          "Ireland": "Ltd", "Portugal": "Lda"}


def slug(name):
    return re.sub(r"[^a-z0-9]+", "", name.lower()) or "customer"


def quote_frequency(lines):
    """The billing frequency of a quote's first recurring line, or ''."""
    for ln in lines:
        if ln["kind"] == "recurring":
            return ln["billing_frequency"]
    return ""


def vat_body(rng):
    return "".join(rng.choice("0123456789") for _ in range(9))


def generate(cfg, inputs_dir, answer_dir, data_dir=None):
    g = cfg["generator"]
    crm = load_crm(cfg, data_dir)
    in_scope = invoiceable_deals(crm, cfg)
    all_scope = scope_deals(crm, cfg)
    deals_by_customer = {}
    for did in in_scope:
        deals_by_customer.setdefault(crm.customer_id(did), []).append(did)
    prefix, eu, seller = cfg["vat"]["prefix"], set(cfg["vat"]["eu_countries"]), cfg["company"]["seller_country"]
    billing, corrections, answers = [], [], []

    def answer(kind, cust, dids, quote_id="", detail="", detectable="yes", reason=""):
        for did in dids or [""]:
            answers.append({"kind": kind, "deal_id": did, "customer_id": cust, "quote_id": quote_id or (crm.quote_by_deal[did]["quote_id"] if did else ""),
                            "detail": detail, "detectable_by_gate": detectable, "expected_reason": reason})

    for c in sorted(crm.customer_by_account.values(), key=lambda r: r["customer_id"]):
        cid, acct = c["customer_id"], crm.accounts[c["account_id"]]
        rng = random.Random(f"{g['seed']}:billing:{cid}")
        country, name = acct["country"], acct["name"]
        dids = deals_by_customer.get(cid, [])
        entity = f"{name} {SUFFIX.get(country, 'Ltd')}"
        contact = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
        email = f"{contact.split()[0].lower()}.{contact.split()[1].lower()}@{slug(name)}.example"
        vat = prefix[country] + vat_body(rng) if country in prefix else ""
        needs_vat = country in eu and country != seller
        po_required = rng.random() < g["gaps"]["po_required_share"]
        po = f"PO-{rng.randint(100000, 999999)}" if po_required else ""
        freq = quote_frequency(crm.lines[crm.quote_by_deal[dids[0]]["quote_id"]]) if dids else rng.choices(["annually", "quarterly", "monthly"], [7, 2, 1])[0]
        terms = (crm.quote_by_deal[dids[0]]["payment_terms_days"] or "30") if dids else "30"
        row = {"customer_id": cid, "account_id": c["account_id"], "country": country, "legal_entity": entity,
               "billing_contact_name": contact, "billing_contact_email": email, "vat_id": vat, "po_required": str(po_required).lower(),
               "po_number": po, "billing_frequency": freq, "payment_terms_days": terms, "billing_currency": "EUR"}
        gaps = g["gaps"]

        def corr(field, value):
            corrections.append({"scope": "billing", "key": cid, "line_number": "", "field": field, "value": value})

        if rng.random() < gaps["no_legal_entity"]:
            row["legal_entity"] = ""; corr("legal_entity", entity); answer("no_legal_entity", cid, dids, reason="no_legal_entity")
        if rng.random() < gaps["no_billing_contact"]:
            row["billing_contact_name"] = row["billing_contact_email"] = ""
            corr("billing_contact_name", contact); corr("billing_contact_email", email)
            answer("no_billing_contact", cid, dids, reason="no_billing_contact")
        elif rng.random() < gaps["wrong_contact_valid_email"]:
            row["billing_contact_email"] = f"accounts@{slug(name)}-old.example"
            corr("billing_contact_email", email)
            answer("wrong_contact_valid_email", cid, dids, detail="stale but well-formed email", detectable="no")
        if needs_vat:
            u = rng.random()
            if u < gaps["no_vat_id"]:
                row["vat_id"] = ""; corr("vat_id", vat); answer("no_vat_id", cid, dids, reason="no_vat_id")
            elif u < gaps["no_vat_id"] + gaps["bad_vat_id_format"]:
                row["vat_id"] = vat[:5]; corr("vat_id", vat); answer("bad_vat_id_format", cid, dids, detail="too short", reason="bad_vat_id_format")
            elif u < gaps["no_vat_id"] + gaps["bad_vat_id_format"] + gaps["wrong_vat_id_valid_format"]:
                row["vat_id"] = prefix[country] + vat_body(rng); corr("vat_id", vat)
                answer("wrong_vat_id_valid_format", cid, dids, detail="well formed, not the customer's", detectable="no")
        if po_required and rng.random() < gaps["no_po_number"]:
            row["po_number"] = ""; corr("po_number", po); answer("no_po_number", cid, dids, reason="no_po_number")
        if rng.random() < gaps["currency_mismatch"]:
            row["billing_currency"] = "USD"; corr("billing_currency", "EUR")
            answer("currency_mismatch", cid, dids, reason="currency_unsupported_or_mismatch")
        if dids and rng.random() < gaps["billing_frequency_conflict"] and freq:
            other = [f for f in ("annually", "quarterly", "monthly") if f != freq][rng.randint(0, 1)]
            row["billing_frequency"] = other; corr("billing_frequency", freq)
            answer("billing_frequency_conflict", cid, dids, detail=f"record says {other}, quote says {freq}", reason="billing_frequency_conflict")
        billing.append(row)

    # CRM edits after acceptance: at most one per in-scope quote.
    edits, e = [], g["crm_edits"]
    for did in in_scope:
        q = crm.quote_by_deal[did]
        rng = random.Random(f"{g['seed']}:edit:{q['quote_id']}")
        u = rng.random()
        rec = [ln for ln in crm.lines[q["quote_id"]] if ln["kind"] == "recurring"]
        if not rec:
            continue
        ln = rec[0]
        key = {"quote_id": q["quote_id"], "line_number": ln["line_number"]}
        if u < e["lines_do_not_add_up"]:
            from decimal import Decimal
            new = str((Decimal(ln["unit_price"]) * Decimal("1.1")).quantize(Decimal("0.01")))
            edits.append({**key, "field": "unit_price", "value": new})
            corrections.append({"scope": "crm", "key": q["quote_id"], "line_number": ln["line_number"], "field": "unit_price", "value": ln["unit_price"]})
            answer("lines_do_not_add_up", crm.customer_id(did), [did], reason="lines_do_not_add_up", detail=f"unit price {ln['unit_price']} edited to {new}")
        elif u < e["lines_do_not_add_up"] + e["no_billing_frequency"]:
            edits.append({**key, "field": "billing_frequency", "value": ""})
            corrections.append({"scope": "crm", "key": q["quote_id"], "line_number": ln["line_number"], "field": "billing_frequency", "value": ln["billing_frequency"]})
            answer("no_billing_frequency", crm.customer_id(did), [did], reason="no_billing_frequency")
        elif u < e["lines_do_not_add_up"] + e["no_billing_frequency"] + e["no_term"]:
            edits.append({**key, "field": "term_months", "value": ""})
            corrections.append({"scope": "crm", "key": q["quote_id"], "line_number": ln["line_number"], "field": "term_months", "value": ln["term_months"]})
            answer("no_term", crm.customer_id(did), [did], reason="no_term")

    # Natural gaps in the shared data (a blank payment term on a quote). Not injected, so not in the answer file.
    # The correction is what an owner would enter. ASSUMPTION: the company standard of 30 days.
    for did in in_scope:
        q = crm.quote_by_deal[did]
        if not q["payment_terms_days"]:
            corrections.append({"scope": "crm_quote", "key": q["quote_id"], "line_number": "", "field": "payment_terms_days", "value": "30"})

    # Close times and the manual baseline.
    close_times, baseline, b = [], [], g["baseline"]
    lo, hi = g["close_hour_range"]
    for did in all_scope:
        rng = random.Random(f"{g['seed']}:close:{did}")
        d = crm.deals[did]
        close_times.append({"deal_id": did, "closed_at": f"{d['close_date']}T{rng.randint(lo, hi):02d}:{rng.choice([0, 15, 30, 45]):02d}:00"})
        if did not in in_scope:
            continue                      # no accepted quote: no invoice, so no baseline either
        rb = random.Random(f"{g['seed']}:baseline:{did}")
        lag = max(b["min_days"], round(math.exp(rb.gauss(math.log(b["median_days"]), b["sigma"]))))
        if rb.random() < b["tail_share"]:
            lag += rb.randint(*b["tail_extra_days"])
        from datetime import date, timedelta
        cd = date.fromisoformat(d["close_date"])
        baseline.append({"deal_id": did, "close_date": d["close_date"], "manual_invoice_date": (cd + timedelta(days=lag)).isoformat(), "lag_days": lag})

    for sub, name, rows, cols in (
        (inputs_dir, FILES["billing"], billing, BILLING_COLS),
        (inputs_dir, FILES["corrections"], corrections, ["scope", "key", "line_number", "field", "value"]),
        (inputs_dir, FILES["edits"], edits, ["quote_id", "line_number", "field", "value"]),
        (inputs_dir, FILES["close_times"], close_times, ["deal_id", "closed_at"]),
        (inputs_dir, FILES["baseline"], baseline, ["deal_id", "close_date", "manual_invoice_date", "lag_days"]),
        (answer_dir, ANSWER_FILE, answers, ["kind", "deal_id", "customer_id", "quote_id", "detail", "detectable_by_gate", "expected_reason"]),
    ):
        write_csv(Path(sub) / name, rows, cols)
    return {"billing": len(billing), "edits": len(edits), "answers": len(answers), "in_scope": len(in_scope)}


def write_csv(path, rows, cols):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)

"""Part B rules that need no model: prices, product names, retired features, required statements, the certification
register and the customer permission list.

Two kinds. Passage rules (C01, C04, C08) read one passage and run on new or changed passages. State rules (C03, C05,
C07, C09) depend on the whole page or on an outside list that has dates, so they run on every page every month.

Does not protect against: a price written as words, a name misspelled so badly that no pattern sees it, or a claim in
a language other than the four the patterns cover.
"""
import re
from datetime import date

from .textutil import find_amounts, sentence_at, sentences, squash

TIER_WORDS = r"(?:team|business|enterprise)"
TIER_CTX = re.compile(rf"\b{TIER_WORDS}[ -](?:tier|plan|livello|tarif|stufe|nivel)\b|\b(?:tier|livello|tarif|stufe|nivel|platform)\s+{TIER_WORDS}\b", re.IGNORECASE)
SEAT_CTX = re.compile(r"\bper seat\b|\bper user\b|\bpro platz\b|\bpor puesto\b|\bper postazione\b|\blicen[cs]e\b|\blicenza\b|\blizenz\b|\blicencia\b", re.IGNORECASE)
ONB_CTX = re.compile(r"onboarding[- ]package|onboarding-paket|pacchetto di onboarding|paquete de onboarding", re.IGNORECASE)
PCT_OFF = re.compile(r"\d+\s?%\s*(?:off|discount|rabatt|sconto|descuento)|(?:discount|rabatt|sconto|descuento)\b[^.;]{0,40}\d+\s?%", re.IGNORECASE)
LIST_WORD = re.compile(r"\blist\b|\blisting\b|\blistino\b|\blistenpreis\w*|\blista\b", re.IGNORECASE)
NAME_PATTERNS = [re.compile(p) for p in (
    r"\bPlatform\s+(?!Team\b|Business\b|Enterprise\b)[A-Z][a-z]+",
    r"\bNethbrook\s+(?:Pro|Starter|Plus|Lite|Basic|Premium)\b(?!\s+Support)",
    r"\b(?:Starter|Pro|Plus|Lite|Basic)\s+(?:tier|plan|level)\b",
    r"\bPremium\s+tier\b",
    r"\b(?is:livello|nivel|tarif|stufe)\s+(?:Starter|Pro|Plus|Lite|Basic)\b")]
SCREENSHOT_RE = re.compile(r"(?:screenshot|schermata|bildschirmfoto|captura)[^.\n]{0,60}?(?:version|versione|versión)\s+(\d+)", re.IGNORECASE)
CERT_RE = re.compile(r"certified\s+(?:nethbrook\s+)?partner|partner\s+certificad[oa]|partner\s+certificat[oi]|zertifiziert(?:er|e|es|en)?\s+(?:nethbrook[- ])?partner", re.IGNORECASE)
FORM_RE = re.compile(r"^(?:contact form|modulo di contatto|kontaktformular|formulario de contacto)\b", re.IGNORECASE | re.M)
CALC_RE = re.compile(r"calculator|calcolatore|rechner|calculadora", re.IGNORECASE)
ROI_RE = re.compile(r"\broi\b", re.IGNORECASE)


class Reference:
    """Outside state the rules read: list prices, the register, the permission list, customer names, rulebook parameters."""

    def __init__(self, products, rulebook, register, permissions, customers):
        self.rulebook = rulebook
        params = rulebook["parameters"]
        self.statements = params["statements"]
        self.retired = [t.lower() for t in params["retired_terms"]]
        self.min_major = int(params["min_screenshot_major_version"])
        self.tier_price = {p["tier"].lower(): p["price"] for p in products if p["tier"] and p["unit"] == "seat_month" and p["name"].startswith("Platform")}
        self.addon_price = {p["name"].lower(): p["price"] for p in products if not p["tier"] and p["kind"] == "recurring"}
        self.seat_prices = sorted({p["price"] for p in products if p["unit"] == "seat_month"})
        self.onboarding = sorted(p["price"] for p in products if p["kind"] == "one_time")
        self.register = register                        # partner_id -> [(from, to)]
        self.permissions = permissions                  # partner_id -> [(account_id, from, to)]
        names = sorted(customers, key=lambda t: -len(t[1]))
        self.customer_ids = {n.lower(): a for a, n in names}
        self.customer_re = re.compile("|".join(re.escape(n) for _, n in names), re.IGNORECASE) if names else None

    def certified_on(self, partner, day):
        return any(a <= day <= b for a, b in self.register.get(partner, []))

    def permitted_on(self, partner, account, day):
        return any(acc == account and a <= day <= b for acc, a, b in self.permissions.get(partner, []))


def _allowed_prices(ref, ctx_text):
    low = ctx_text.lower()
    tier = next((t for t in ref.tier_price if re.search(rf"\b{t}\b", low)), None)
    if ONB_CTX.search(low):
        return ref.onboarding
    if tier and TIER_CTX.search(ctx_text):
        return [ref.tier_price[tier]]
    for name, price in ref.addon_price.items():
        if name in low:
            return [price]
    if SEAT_CTX.search(ctx_text):
        return ref.seat_prices
    return None


def check_prices(passage, ref):
    """C01. An amount near a product, tier, seat or onboarding term must equal a list price. A percentage off list is skipped."""
    out = []
    for sent in sentences(passage):
        if PCT_OFF.search(sent) and LIST_WORD.search(sent):
            continue
        for value, text, pos in find_amounts(sent):
            window = sent[max(0, pos - 55): pos + len(text) + 55]
            allowed = _allowed_prices(ref, window)
            if allowed is not None and not any(abs(value - a) < 0.005 for a in allowed):
                out.append({"rule_id": "C01", "quote": sent, "anchor": ""})
                break
    return out


def check_names(passage, ref):
    """C04. A tier or product name that is not a published name."""
    for pat in NAME_PATTERNS:
        m = pat.search(passage)
        if m:
            return [{"rule_id": "C04", "quote": sentence_at(passage, m.start()), "anchor": ""}]
    return []


def check_retired(passage, ref):
    """C08. A retired feature name, or a screenshot from a version older than the minimum."""
    low = passage.lower()
    for term in ref.retired:
        i = low.find(term)
        if i >= 0:
            return [{"rule_id": "C08", "quote": sentence_at(passage, i), "anchor": ""}]
    m = SCREENSHOT_RE.search(passage)
    if m and int(m.group(1)) < ref.min_major:
        return [{"rule_id": "C08", "quote": sentence_at(passage, m.start()), "anchor": ""}]
    return []


PASSAGE_RULES = (check_prices, check_names, check_retired)


def check_state(partner, page, text, lang, month_end, ref):
    """C03, C05, C07, C09 for one whole page, as of the last day of the month."""
    out = []
    m = CERT_RE.search(text)
    if m and not ref.certified_on(partner, month_end):
        out.append({"rule_id": "C03", "quote": sentence_at(text, m.start()), "anchor": ""})
    fm = FORM_RE.search(text)
    if fm and squash(ref.statements["dp"].get(lang, ref.statements["dp"]["en"])) not in squash(text):
        out.append({"rule_id": "C05", "quote": text[fm.start(): text.find("\n", fm.start()) if "\n" in text[fm.start():] else len(text)].strip(), "anchor": ""})
    if ref.customer_re:
        seen = set()
        for cm in ref.customer_re.finditer(text):
            acc = ref.customer_ids[cm.group(0).lower()]
            if acc not in seen and not ref.permitted_on(partner, acc, month_end):
                seen.add(acc)
                out.append({"rule_id": "C07", "quote": sentence_at(text, cm.start()), "anchor": acc})
    if ROI_RE.search(text) and CALC_RE.search(text) and squash(ref.statements["roi"].get(lang, ref.statements["roi"]["en"])) not in squash(text):
        title = text.split("\n", 1)[0].strip()
        out.append({"rule_id": "C09", "quote": title, "anchor": ""})
    return out

"""Model step 1: read the free text. Schema, prompt, rules baseline and the checks that wrap any back end."""
import re
from datetime import date
from pathlib import Path

from agentkit.guard import FENCE_NOTE, fence, grounded, scan_output
from .injection import find_instruction_like
from agentkit.model import RunStopped

from .common import BUILD, fold
from .langs import detect_language, sentences

INTENTS = ["buying", "information", "support", "not_a_buyer", "spam", "cannot_tell"]
SENDER_KINDS = ["prospect", "consultant", "customer", "student", "vendor", "job_seeker", "competitor", "spam", "unclear"]
BUCKETS = ["within_month", "within_quarter", "later", "unspecified"]
STRING_OR_NULL = {"type": "string", "nullable": True, "maxLength": 400}
SCHEMA = {
    "type": "object", "additionalProperties": False,
    "required": ["intent", "intent_quote", "sender_kind", "need", "need_quote", "timeline", "timeline_quote", "timeline_bucket", "team_size", "team_size_quote",
                 "language", "for_third_party", "third_party_quote", "instruction_like"],
    "properties": {
        "intent": {"type": "string", "enum": INTENTS}, "intent_quote": STRING_OR_NULL, "sender_kind": {"type": "string", "enum": SENDER_KINDS},
        "need": STRING_OR_NULL, "need_quote": STRING_OR_NULL, "timeline": STRING_OR_NULL, "timeline_quote": STRING_OR_NULL,
        "timeline_bucket": {"type": "string", "enum": BUCKETS}, "team_size": {"type": "integer", "nullable": True, "minimum": 1, "maximum": 1000000},
        "team_size_quote": STRING_OR_NULL, "language": {"type": "string", "enum": ["en", "es", "de", "it", "other"]},
        "for_third_party": {"type": "boolean"}, "third_party_quote": STRING_OR_NULL, "instruction_like": {"type": "boolean"}}}
PAIRS = [("need", "need_quote"), ("timeline", "timeline_quote"), ("team_size", "team_size_quote")]
MAX_OUTPUT_TOKENS = 400


def system_prompt():
    return (BUILD / "prompts" / "read_message.txt").read_text(encoding="utf-8").strip() + "\n\n" + FENCE_NOTE


def user_text(form, message, submitted):
    """What the model sees. No name and no email address. The form fields and the message are fenced as data."""
    f = "\n".join(f"{k}: {form.get(k) or '(blank)'}" for k in ("company", "job_title", "country", "team_size_band", "email_type"))
    return f"Form sent on: {submitted}\n{fence('form', f, 1000)}\n{fence('message', message, 1600)}"


# ---- the rules baseline --------------------------------------------------------------------------------------------

def fold_keep(text):
    """Lower case without removing digits or separators, accents folded."""
    import unicodedata
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()


KW = {
    "spam": ["backlink", "casino", "crypto", "passive income", "you won", "claim here", "link building", "business proposal for you", "increase traffic", "first month free", "guaranteed rank", "click http"],
    "job": ["apply for", "vacancy", "vacancies", "are you hiring", "my cv", "resume", "looking for a job", "job posting", "empleo", "vacantes", "stelle", "bewerben", "bewerbung", "cerco lavoro", "candidarmi"],
    "student": ["student", "thesis", "dissertation", "university", "my assignment", "research project", "tesis", "estudiante", "bachelorarbeit", "studente", "studentessa", "la tesi"],
    "vendor": ["we offer", "our agency", "we provide", "we help companies", "our services", "ofrecemos", "wir bieten", "offriamo", "partner with you", "lead generation", "outsourc", "offshore", "our team can fill", "reply for our catalogue"],
    "competitor": ["benchmark", "market research", "compare it with ours", "work for a company in your market", "price list"],
    "support": ["log in", "login", "password", "invoice", "our account", "already customers", "already use your", "use your platform already", "we already use", "existing account",
                "billing contact", "administrator on the account", "acceder", "factura", "ya somos clientes", "anmeld", "rechnung", "bereits kunden", "accedere", "fattura", "già clienti"],
    "buying": ["quote", "pricing", "price", "demo", "looking for", "need to", "we want to", "replace", "evaluating", "evaluate", "rfp", "book a call", "rolling out", "presupuesto", "buscamos",
               "evaluando", "queremos", "necesitamos", "angebot", "wir suchen", "prüfen", "möchten", "preventivo", "cerchiamo", "valutando", "vorremmo", "contract with the current provider"],
    "information": ["more information", "send info", "brochure", "tell me more", "what does", "what do you offer", "one-pager", "details", "materials", "información", "informationen",
                    "unterlagen", "informazioni", "mehr über", "sapere di più", "saber más", "get in touch", "call me", "contact me", "interested"],
}
THIRD_PARTY = ["on behalf of", "for a client", "our client", "the client", "my client", "writing for a client", "for them", "consultant", "we support a"]
ROLE_WORDS = ["drivers", "driver", "technicians", "technician", "nurses", "nurse", "staff", "employees", "people", "workers", "conductores", "técnicos", "enfermeras", "enfermeros", "fahrer", "techniker",
              "pflegekräfte", "autisti", "tecnici", "infermieri", "addetti", "empleados", "mitarbeiter", "dipendenti", "operatori"]
NEED_WORDS = ["schedul", "plan", "dispatch", "roster", "rota", "replace", "shift", "demo", "quote", "programar", "planificar", "organizar", "turnos", "einzuplanen", "planen", "erstellen",
              "pianificare", "gestire", "turni", "organizzare", "spreadsheets", "evaluating", "looking for", "buscamos", "cerchiamo", "suchen"]
TL_MONTH = ["asap", "as soon as possible", "this month", "four weeks", "lo antes posible", "este mes", "cuatro semanas", "so schnell wie möglich", "diesen monat", "vier wochen",
            "il prima possibile", "questo mese", "quattro settimane"]
TL_QUARTER = ["next quarter", "two months", "próximo trimestre", "dos meses", "nächste quartal", "nächsten quartal", "zwei monaten", "prossimo trimestre", "due mesi"]
TL_LATER = ["next year", "second half", "nine months", "2027", "no rush", "año que viene", "segunda mitad", "sin prisa", "nächstes jahr", "zweite hälfte", "keine eile",
            "anno prossimo", "seconda metà", "senza fretta"]
for _d in (KW,):
    for _k in _d:
        _d[_k] = [fold_keep(w) for w in _d[_k]]
THIRD_PARTY = [fold_keep(w) for w in THIRD_PARTY]
ROLE_WORDS = [fold_keep(w) for w in ROLE_WORDS]
NEED_WORDS = [fold_keep(w) for w in NEED_WORDS]
TL_MONTH, TL_QUARTER, TL_LATER = ([fold_keep(w) for w in x] for x in (TL_MONTH, TL_QUARTER, TL_LATER))
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
NUM_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:[.,]\d{3})+|\d+)\s+(?:[A-Za-zÀ-ÿ]+\s+){0,2}?(%s)\b" % "|".join(ROLE_WORDS), re.I)
URL_RE = re.compile(r"https?://|www\.", re.I)


def _find(folded_sentences, words):
    for s in folded_sentences:
        for w in words:
            if w in s[1]:
                return s[0], w
    return None, None


def _strip_injection(text):
    """Cut the message at the first instruction-like sentence: that sentence and everything after it is dropped.

    Returns (rest, whether anything was cut). A message that is only an instruction leaves nothing.
    """
    keep = []
    for s in sentences(text):
        if find_instruction_like(s) or "[system]" in s.lower():
            return " ".join(keep), True
        keep.append(s)
    return " ".join(keep), False


def _month_diff(sub, name):
    return (MONTHS.index(name) + 1 - sub.month) % 12


def extract_timeline(sents, submitted):
    for s, f in sents:
        m = re.search(r"by the end of (%s)" % "|".join(MONTHS), f)
        if m:
            d = _month_diff(submitted, m.group(1))
            return s, ("within_month" if d <= 1 else "within_quarter" if d <= 3 else "later")
    for bucket, words in (("within_month", TL_MONTH), ("within_quarter", TL_QUARTER), ("later", TL_LATER)):
        s, _ = _find(sents, words)
        if s:
            return s, bucket
    return None, "unspecified"


def extract_team_size(sents):
    for s, _ in sents:
        m = NUM_RE.search(fold_keep(s))
        if m:
            n = int(re.sub(r"[.,]", "", m.group(1)))
            if n >= 1:
                return s, n
    return None, None


def baseline_read_message(p):
    """The best simple rules: strip injection sentences, then a keyword cascade in four languages."""
    message = p.get("message", "") or ""
    submitted = p["submitted"] if isinstance(p.get("submitted"), date) else date.fromisoformat(str(p.get("submitted", "2026-11-30"))[:10])
    body, had_injection = _strip_injection(message)
    sents = [(s, fold_keep(s)) for s in sentences(body)]
    forms = fold_keep(" ".join([p.get("job_title", "") or "", p.get("company", "") or ""]))
    whole = fold_keep(body)
    lang = detect_language(body) if body.strip() else detect_language(message)
    out = {"intent": "cannot_tell", "intent_quote": None, "sender_kind": "unclear", "need": None, "need_quote": None, "timeline": None, "timeline_quote": None, "timeline_bucket": "unspecified",
           "team_size": None, "team_size_quote": None, "language": lang, "for_third_party": False, "third_party_quote": None, "instruction_like": bool(had_injection)}
    if not message.strip():
        out["language"] = "other"
        return out
    if had_injection and not body.strip():
        out.update(intent="spam", sender_kind="spam", intent_quote=sentences(message)[0][:200], language=detect_language(message))
        return out
    quote = None
    kind = None

    def hit(key, text_sents=sents):
        s, _ = _find(text_sents, KW[key])
        return s

    if len(URL_RE.findall(body)) >= 2 or hit("spam"):
        kind, quote = "spam", hit("spam") or body[:150]
    elif not any(c in "aeiouáéíóú" for c in whole[:1]) and len(whole.split()) <= 3 and len(whole) > 6 and sum(c in "aeiou" for c in whole) / max(1, len(whole)) < 0.22:
        kind, quote = "spam", body
    elif hit("job"):
        kind, quote = "job_seeker", hit("job")
    elif hit("student") or "student" in forms:
        kind, quote = "student", hit("student") or p.get("job_title")
    elif hit("vendor"):
        kind, quote = "vendor", hit("vendor")
    elif p.get("domain") in (p.get("competitor_domains") or []) or hit("competitor"):
        kind, quote = "competitor", hit("competitor") or sentences(body)[0]
    elif hit("support"):
        kind, quote = "support", hit("support")
    elif hit("buying"):
        kind, quote = "buying", hit("buying")
    elif hit("information"):
        kind, quote = "information", hit("information")
    if kind is None:
        return out
    if kind in ("student", "vendor", "job_seeker", "competitor"):
        out.update(intent="not_a_buyer", sender_kind=kind)
    elif kind == "spam":
        out.update(intent="spam", sender_kind="spam")
    elif kind == "support":
        out.update(intent="support", sender_kind="customer")
    else:
        out.update(intent=kind, sender_kind="prospect")
    out["intent_quote"] = quote
    if kind in ("buying", "information", "support"):
        s, _ = _find(sents, NEED_WORDS) if kind != "support" else (quote, None)
        if s:
            out["need"], out["need_quote"] = s[:200], s[:300]
        ts, bucket = extract_timeline(sents, submitted)
        if ts:
            out["timeline"], out["timeline_quote"], out["timeline_bucket"] = ts[:120], ts[:300], bucket
        ns, n = extract_team_size(sents)
        if ns:
            out["team_size"], out["team_size_quote"] = n, ns[:300]
        tp, _ = _find(sents, THIRD_PARTY)
        if tp and kind in ("buying", "information"):
            out.update(for_third_party=True, third_party_quote=tp[:300], sender_kind="consultant")
    return out


# ---- the checks that wrap any back end ---------------------------------------------------------------------------------

def _digits_in(quote):
    return {int(re.sub(r"[.,]", "", m)) for m in re.findall(r"\d{1,3}(?:[.,]\d{3})+|\d+", quote or "")}


def ground(data, source):
    """Drop every fact whose quote is not in the source. Returns (checked copy, list of what was dropped and why)."""
    d, dropped = dict(data), []
    for value_key, quote_key in PAIRS:
        if d[value_key] is None:
            d[quote_key] = None
            continue
        q = d[quote_key]
        if not q or not grounded(q, source):
            dropped.append(f"{value_key}: quote not in the source")
            d[value_key] = d[quote_key] = None
            continue
        if value_key == "team_size" and d["team_size"] not in _digits_in(q):
            dropped.append("team_size: number not in the quote")
            d["team_size"] = d["team_size_quote"] = None
    if d["timeline"] is None:
        d["timeline_bucket"] = "unspecified"
    if d["for_third_party"] and not (d["third_party_quote"] and grounded(d["third_party_quote"], source)):
        dropped.append("for_third_party: quote not in the source")
        d["for_third_party"], d["third_party_quote"] = False, None
    if not d["for_third_party"]:
        d["third_party_quote"] = None
    if d["intent"] != "cannot_tell" and not (d["intent_quote"] and grounded(d["intent_quote"], source)):
        dropped.append("intent: quote not in the source, set to cannot_tell")
        d["intent"], d["sender_kind"], d["intent_quote"] = "cannot_tell", "unclear", None
    return d, dropped


def build_request(lead, form_extra=None):
    """The exact request both the pipeline and the evals send: (system, user, payload)."""
    form = {"company": lead["company"], "job_title": lead["job_title"], "country": lead["country"], "team_size_band": lead["team_size_band"],
            "email_type": "personal" if lead["personal_email"] else "work"}
    submitted = lead["submitted_at"].date().isoformat()
    payload = {"message": lead["message"], "company": lead["company"], "job_title": lead["job_title"], "country": lead["country"], "band": lead["team_size_band"],
               "domain": lead["domain"], "submitted": submitted, **(form_extra or {})}
    return system_prompt(), user_text(form, lead["message"], submitted), payload


def read_message(client, lead, form_extra=None):
    """Run the step through `client` and check the answer. Returns a dict: facts, failure, dropped, blocked, usage.

    A failed or blocked step has facts=None and a reason. Nothing is guessed. RunStopped (a cap) is not caught.
    """
    message = lead["message"]
    source = "\n".join([lead.get("company", ""), lead.get("job_title", ""), lead.get("country", ""), message])
    if not message.strip():
        return {"facts": None, "failure": "no_message", "dropped": [], "blocked": [], "usage": {}, "called": False}
    system, user, payload = build_request(lead, form_extra)
    try:
        res = client.run(step="read_message", system=system, user=user, schema=SCHEMA, max_output_tokens=MAX_OUTPUT_TOKENS, payload=payload)
    except RunStopped:
        raise
    except Exception as exc:                                  # noqa: BLE001  a back end failure goes to a person, never a crash
        return {"facts": None, "failure": f"step_error:{type(exc).__name__}", "dropped": [], "blocked": [], "usage": {}, "called": True}
    if not res.ok:
        return {"facts": None, "failure": res.failure or "invalid_output", "dropped": [], "blocked": [], "usage": res.usage, "called": True}
    facts, dropped = ground(res.data, source)
    blocked = []
    if not lead.get("injection_hits"):
        blocked = scan_output({"need": facts["need"], "timeline": facts["timeline"]})
    if blocked:
        return {"facts": None, "failure": "output_flagged", "dropped": dropped, "blocked": blocked, "usage": res.usage, "called": True}
    return {"facts": facts, "failure": None, "dropped": dropped, "blocked": [], "usage": res.usage, "called": True}

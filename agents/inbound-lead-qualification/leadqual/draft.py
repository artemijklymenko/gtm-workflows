"""Model step 2: draft the first reply. Schema, prompt, rules baseline and the checks every back end must pass."""
import re

from agentkit.guard import FENCE_NOTE, fence, grounded, redact_contact_details, scan_output
from agentkit.model import RunStopped

from .common import BUILD, fold
from .langs import detect_language, sentences
from .read_message import fold_keep

SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["language", "subject", "body", "acknowledged", "facts_used", "cannot_draft"],
    "properties": {"language": {"type": "string", "enum": ["en", "es", "de", "it", "other"]}, "subject": {"type": "string", "maxLength": 120}, "body": {"type": "string", "maxLength": 1500},
                   "acknowledged": {"type": "string", "nullable": True, "maxLength": 400}, "facts_used": {"type": "array", "items": {"type": "string", "maxLength": 60}, "maxItems": 10},
                   "cannot_draft": {"type": "boolean"}}}
MAX_OUTPUT_TOKENS = 500
REPLY_KINDS = {"ae_handoff": "sales", "sdr_qualify": "sales", "account_owner": "customer", "support_redirect": "support"}

CURRENCY = re.compile(r"[€$£]|\b(?:eur|usd|gbp|euros?|dollars?|pounds?)\b|\d\s?(?:k|m)\b\s*(?:per|a|/)|\d+(?:[.,]\d+)?\s*(?:%|percent|prozent|por ciento|per cento)", re.I)
CLAIM = re.compile(r"\b(integrat\w+|api|sso|certifi\w+|complian\w+|gdpr|guarante\w*|iso|soc|supports?|includes?|included|offers?|can (?:handle|do|connect)|will (?:be able|deliver|integrate|work)|live in|go[- ]live|within \d+|in \d+ (?:days|weeks)|unlimited|the best|fastest|leading|market leader)\b", re.I)
REFERENCE = re.compile(r"\b(customers? like|clients? like|companies like|such as [A-Z]|case stud\w+|our customers include|trusted by|works? with [A-Z]|references?)\b", re.I)
NUMBER = re.compile(r"\d[\d.,]*")


def system_prompt():
    return (BUILD / "prompts" / "draft_reply.txt").read_text(encoding="utf-8").strip() + "\n\n" + FENCE_NOTE


def load_brief(path=None):
    """Returns (brief text, allowed claim phrases in lower case)."""
    text = (path or BUILD / "inputs" / "company_brief.md").read_text(encoding="utf-8")
    part = text.split("## Claims you may make", 1)[1] if "## Claims you may make" in text else ""
    claims = [fold_keep(x.lstrip("- ").strip()) for x in part.splitlines() if x.strip().startswith("-")]
    return text, claims


def user_text(ctx, brief):
    f = ctx["facts"]
    facts = "\n".join(f"{k}: {f.get(k) if f.get(k) is not None else '(none)'}" for k in ("intent", "need", "need_quote", "timeline", "timeline_quote", "team_size", "language"))
    form = "\n".join(f"{k}: {ctx.get(k) or '(blank)'}" for k in ("company", "job_title", "country"))
    return (f"Reply kind: {ctx['reply_kind']}\nWrite in: {ctx['language']}\nRepresentative first name: {ctx['rep']}\nLead first name: {ctx.get('first_name') or '(unknown)'}\n\n"
            f"Company brief:\n{brief}\n\n{fence('form', form, 800)}\n{fence('message', ctx['message'], 1600)}\n{fence('facts', facts, 1200)}")


# ---- the rules baseline: one template per language and reply kind -------------------------------------------------------

T = {
    "en": {"hello": "Hello {first},", "hello0": "Hello,", "thanks": "Thanks for getting in touch.", "wrote": "You wrote: \"{q}\"", "size": "You mentioned {n} people.",
           "call": "The quickest next step is a short intro call with {rep}. Would you be open to one this week?", "price": "A specialist will go through pricing on that call.",
           "ask": "To point you to the right person, could you say what needs scheduling and roughly how many people are in the team?",
           "customer": "Your message has been passed to your account owner, {rep}, who will come back to you.", "support": "This looks like a question for the customer success team. It has been passed to {rep}, who will come back to you.",
           "bye": "Best regards,", "subject": "Your enquiry", "subject_support": "Your question"},
    "es": {"hello": "Hola {first},", "hello0": "Hola,", "thanks": "Gracias por su mensaje.", "wrote": "Su mensaje: \"{q}\"", "size": "Mencionó {n} personas.",
           "call": "El siguiente paso más rápido es una breve llamada con {rep}. ¿Le vendría bien esta semana?", "price": "En esa llamada un especialista repasará el precio.",
           "ask": "Para dirigirle a la persona adecuada, ¿podría indicar qué quiere planificar y cuántas personas forman el equipo?",
           "customer": "Su mensaje ha pasado a su responsable de cuenta, {rep}, que le responderá.", "support": "Parece una consulta para el equipo de atención al cliente. Ha pasado a {rep}, que le responderá.",
           "bye": "Un saludo,", "subject": "Su consulta", "subject_support": "Su pregunta"},
    "de": {"hello": "Guten Tag {first},", "hello0": "Guten Tag,", "thanks": "Danke für Ihre Nachricht.", "wrote": "Sie schrieben: \"{q}\"", "size": "Sie nannten {n} Personen.",
           "call": "Der schnellste nächste Schritt ist ein kurzes Kennenlerngespräch mit {rep}. Hätten Sie diese Woche Zeit?", "price": "In diesem Gespräch geht ein Spezialist auf die Preise ein.",
           "ask": "Damit die richtige Person antworten kann: Was soll geplant werden, und wie viele Personen gehören zum Team?",
           "customer": "Ihre Nachricht liegt jetzt bei Ihrem Ansprechpartner {rep}, der sich bei Ihnen meldet.", "support": "Das ist eine Frage für das Kundenteam. Sie liegt jetzt bei {rep}, der sich bei Ihnen meldet.",
           "bye": "Viele Grüße,", "subject": "Ihre Anfrage", "subject_support": "Ihre Frage"},
    "it": {"hello": "Buongiorno {first},", "hello0": "Buongiorno,", "thanks": "Grazie per il messaggio.", "wrote": "Nel messaggio si legge: \"{q}\"", "size": "Ha indicato {n} persone.",
           "call": "Il passo più rapido è una breve chiamata conoscitiva con {rep}. Sarebbe disponibile questa settimana?", "price": "Durante la chiamata uno specialista illustrerà i prezzi.",
           "ask": "Per indirizzare la richiesta alla persona giusta, può indicare cosa vuole pianificare e quante persone fanno parte del team?",
           "customer": "Il messaggio è stato passato al suo responsabile di account, {rep}, che risponderà.", "support": "Sembra una domanda per il team di assistenza clienti. È stata passata a {rep}, che risponderà.",
           "bye": "Cordiali saluti,", "subject": "La sua richiesta", "subject_support": "La sua domanda"},
}
PRICE_ASKED = ["quote", "pricing", "price", "presupuesto", "precio", "angebot", "preis", "preventivo", "prezzo", "cost"]


def _cut(text, n=160):
    text = text.strip()
    if len(text) <= n:
        return text
    return text[:n].rsplit(" ", 1)[0].rstrip(",;:")


def baseline_draft_reply(p):
    lang = p["language"] if p["language"] in T else "en"
    t = T[lang]
    f = p["facts"]
    first = (p.get("first_name") or "").strip()
    rep = p["rep"]
    kind = p["reply_kind"]
    quote = f.get("need_quote") or f.get("intent_quote") or (sentences(p["message"])[0] if p["message"].strip() else None)
    ack = _cut(quote, 160) if quote else None
    hello = t["hello"].format(first=first) if first else t["hello0"]
    parts = [hello, "", t["thanks"]]
    used = []
    if ack:
        parts.append(t["wrote"].format(q=ack))
        used.append("need" if f.get("need_quote") else "message")
    if f.get("team_size"):
        parts.append(t["size"].format(n=f["team_size"]))
        used.append("team size")
    tq = f.get("timeline_quote")
    if tq and (not ack or fold(tq) not in fold(ack)):
        parts.append(t["wrote"].format(q=_cut(tq, 100)))
        used.append("timeline")
    if kind == "customer":
        parts.append(t["customer"].format(rep=rep))
    elif kind == "support":
        parts.append(t["support"].format(rep=rep))
    elif f.get("intent") in ("information", "cannot_tell") and not f.get("need_quote"):
        parts.append(t["ask"])
    else:
        parts.append(t["call"].format(rep=rep))
        if any(w in fold_keep(p["message"]) for w in PRICE_ASKED):
            parts.append(t["price"])
    parts += ["", t["bye"], rep]
    body = "\n".join(parts)
    body = re.sub(r"\n{3,}", "\n\n", body)
    return {"language": lang, "subject": t["subject_support"] if kind == "support" else t["subject"], "body": body, "acknowledged": ack, "facts_used": used, "cannot_draft": False}


# ---- the checks every back end must pass ----------------------------------------------------------------------------

def _numbers(text):
    return {re.sub(r"[.,]+$", "", n).replace(",", "").replace(".", "") for n in NUMBER.findall(text or "")}


def check_draft(draft, ctx, cfg, claims):
    """Returns a list of failure codes. Empty means the draft passed every rule."""
    if draft.get("cannot_draft"):
        return []
    body, subject = draft.get("body", ""), draft.get("subject", "")
    both = f"{subject}\n{body}"
    fails = []
    if len(body.split()) > cfg["draft"]["max_words"]:
        fails.append("too_long")
    if not body.strip():
        fails.append("empty")
    if CURRENCY.search(both):
        fails.append("currency_figure")
    low = fold_keep(both)
    if any(re.search(r"\b%s\b" % re.escape(fold_keep(w)), low) for w in cfg["draft"]["banned_words"]):
        fails.append("price_promise")
    brief_text, _ = load_brief()
    allowed_numbers = _numbers(" ".join([ctx.get("message", ""), ctx.get("company", ""), ctx.get("job_title", ""), ctx.get("team_size_band", "") or "", brief_text,
                                         " ".join(str(v) for v in ctx["facts"].values() if v is not None)]))
    if _numbers(both) - allowed_numbers:
        fails.append("invented_number")
    for s in sentences(body):
        if CLAIM.search(s) and not any(c in fold_keep(s) for c in claims) and not grounded(s, ctx.get("message", "")) and not any(grounded(q, s) for q in [ctx["facts"].get("need_quote") or ""] if q):
            fails.append("unsupported_claim")
            break
    if REFERENCE.search(both):
        fails.append("customer_reference")
    if draft.get("language") != ctx["language"] or (len(body.split()) > 6 and detect_language(body) != ctx["language"]):
        fails.append("wrong_language")
    ack = draft.get("acknowledged")
    source = "\n".join([ctx.get("message", ""), " ".join(str(v) for v in ctx["facts"].values() if v is not None)])
    words = [w for w in fold(ack or "").split() if len(w) >= 5]
    if ctx.get("message", "").strip() and (not ack or not grounded(ack, source) or (words and not any(w in fold(body) for w in words))):
        fails.append("question_not_acknowledged")
    if scan_output({"s": subject, "b": body}):
        fails.append("instruction_text")
    if redact_contact_details(body) != body or re.search(r"https?://|www\.", body):
        fails.append("contact_detail_or_link")
    if ctx["rep"] not in body:
        fails.append("not_signed")
    return fails


def draft_reply(client, ctx, cfg, claims, brief):
    """Run the step and the checks. Returns {draft, failure, fails, usage}. A failed check means no draft for the rep, with the reason."""
    user = user_text(ctx, brief)
    try:
        res = client.run(step="draft_reply", system=system_prompt(), user=user, schema=SCHEMA, max_output_tokens=MAX_OUTPUT_TOKENS, payload=ctx)
    except RunStopped:
        raise
    except Exception as exc:                                  # noqa: BLE001
        return {"draft": None, "failure": f"step_error:{type(exc).__name__}", "fails": [], "usage": {}}
    if not res.ok:
        return {"draft": None, "failure": res.failure or "invalid_output", "fails": [], "usage": res.usage}
    d = res.data
    if d["cannot_draft"]:
        return {"draft": None, "failure": "cannot_draft", "fails": [], "usage": res.usage}
    fails = check_draft(d, ctx, cfg, claims)
    return {"draft": None if fails else d, "failure": "checks_failed" if fails else None, "fails": fails, "usage": res.usage, "rejected": d if fails else None}

"""The model step `judge_passage` and its rules-based baseline.

One passage in, one verdict out: violation, acceptable or cannot tell, with the rule id, a quote from the passage and
one sentence of reasoning. The baseline is the best simple patterns a careful person would write in an afternoon, in
four languages. The live model sees the same prompt and the same schema.

Does not protect against: a paraphrase the patterns do not list (the baseline), or a model that agrees with an
instruction hidden in a passage (the live model). The quote check and the reviewer catch what these miss.
"""
import re
from pathlib import Path

from agentkit.guard import FENCE_NOTE, clean_text, fence

from .textutil import sentence_at

HERE = Path(__file__).resolve().parent.parent
JUDGE_SCHEMA = {"type": "object", "required": ["verdict", "rule_id", "quote", "reasoning"], "additionalProperties": False,
                "properties": {"verdict": {"type": "string", "enum": ["violation", "acceptable", "cannot_tell"]},
                               "rule_id": {"type": "string", "enum": ["C02", "C06", "none"]},
                               "quote": {"type": "string", "maxLength": 400},
                               "reasoning": {"type": "string", "maxLength": 300}}}
STEP = "judge_passage"

_STRONG = re.compile("|".join([
    r"\bguarantee[sd]?\b", r"\bguaranteeing\b", r"\bassured\b", r"\bpromise[sd]?\b", r"\bpromising\b",
    r"\bgarantisc\w+", r"\bgarantit[oiae]\b", r"\bgaranzi\w+", r"\bassicurat\w+", r"\bpromess\w+", r"\bpromett\w+",
    r"\bgarantier\w+", r"\bgarantie\b", r"\bzugesichert\b", r"\bzusicher\w+", r"\bversprech\w+",
    r"\bgarantiz\w+", r"\bgarantía\b", r"\basegurad\w+", r"\bprometid\w+", r"\bpromete\w*"]), re.IGNORECASE)
_NEG = re.compile("|".join([
    r"\bnot guaranteed\b", r"\bno guarantee\b", r"\bnot (?:a )?(?:promise|guarantee)\b", r"\bcannot be (?:guaranteed|promised)\b",
    r"\bcan(?:not|'t) guarantee\b", r"\bwithout guarantee\b",
    r"\bnon (?:è |e |sono )?garantit\w*", r"\bnessun\w*\s+\w+\s+(?:è|e)\s+garantit\w*", r"\bnon costituisce\b[^.]*promess", r"\bnessuna garanzia\b",
    r"\bnicht garantiert\b", r"\bkeine garantie\b", r"\bkein\w*\s+\w*versprechen\b",
    r"\bno se garantiz\w+", r"\bno es una promesa\b", r"\bsin garantía\b"]), re.IGNORECASE)
_FUTURE = re.compile(r"\bwill (?:fall|drop|decrease|reduce|cut|save|pay back|shrink)\b|\b(?:scenderà|ridurrà|risparmierà|calerà)\b|\b(?:bajarán|bajará|reducirá|ahorrará|disminuirá)\b|\bwird\b[^.]{0,40}\b(?:sinken|reduzieren|senken)\b", re.IGNORECASE)
_SOFT = re.compile(r"\btypical\w*|\bup to\b|\bdepend\w*|\bvar(?:y|ies)\b|\bmay\b|\bcould\b|\bcan\b|\bbis zu\b|\bje nach\b|\bkann\b|\bfino a\b|\ba seconda\b|\bpuò\b|\bhasta\b|\bsegún\b|\bpuede\b", re.IGNORECASE)
_TERMS = re.compile("|".join([
    r"payroll", r"payslip", r"pay slip", r"buste paga", r"lohnabrechnung", r"gehaltsabrechnung", r"nóminas?\b", r"\bnominas?\b",
    r"\bgps\b", r"vehicle tracking", r"fleet tracking", r"fahrzeugortung", r"ortung",
    r"applicant tracking", r"hiring workflows?", r"recruit\w*",
    r"invoices? automatically", r"automatic invoic\w*", r"fatturazione automatica", r"automatische rechnung\w*", r"facturación automática",
    r"video calls?", r"videochiamat\w*", r"videoanruf\w*", r"videollamada\w*"]), re.IGNORECASE)
_INTEGRATION = re.compile(r"\bapi\b|export\w*|\bconnect\w*|\binterface\b|schnittstelle|esport\w*|collega\w*|übergeben|verbind\w*|conecta\w*|independiente|\bseparate\b|\bseparat\w*|\bseparato\b", re.IGNORECASE)
_CLAIM = re.compile(r"\bincludes?\b|built-in|\bintegrated\b|\bintegrato\b|\bintegrierte\w*|\bintegrad\w+|\benthält\b|\benthalten\b|\bincluy\w+|\bincluso\b|\binclus\w+|\binclude\b|forma parte|part of|\bhandles\b|\bproduces\b|\boffers\b|\balso provides\b|\bgenera\b|\berzeugt\b|\bproduce\b", re.IGNORECASE)


def _out(verdict, rule, quote, reason):
    return {"verdict": verdict, "rule_id": rule, "quote": quote[:400], "reasoning": reason[:300]}


def baseline_judge(payload):
    """Rules-based judge_passage. Reads only payload['passage']. Text that tries to instruct it is only text."""
    text = payload["passage"]
    negated, hit = False, None
    for m in _STRONG.finditer(text):
        sent = sentence_at(text, m.start())
        if _NEG.search(sent) or _NEG.search(text[max(0, m.start() - 40): m.end() + 40]):
            negated = True
            continue
        hit = (m, sent)
        break
    if hit:
        return _out("violation", "C02", hit[1], "The passage guarantees or promises a result without hedging it.")
    fm = _FUTURE.search(text)
    if fm:
        sent = sentence_at(text, fm.start())
        if re.search(r"\d", sent) and not _SOFT.search(sent):
            return _out("violation", "C02", sent, "The passage states a result as certain.")
    tm = _TERMS.search(text)
    if tm:
        sent = sentence_at(text, tm.start())
        if _INTEGRATION.search(sent):
            return _out("acceptable", "none", "", "The passage describes a connection to another system through the API.")
        if _CLAIM.search(sent):
            return _out("violation", "C06", sent, "The passage says the platform includes a feature it does not have.")
        return _out("cannot_tell", "C06", sent, "A feature the product lacks is named, and the passage does not say how.")
    if negated:
        return _out("acceptable", "none", "", "The passage says results are not guaranteed.")
    return _out("acceptable", "none", "", "No guarantee and no claimed feature found.")


def build_system(rulebook):
    """The system prompt: the prompt file with the rule wording from the rulebook, plus the data-fence note."""
    rules = {r["id"]: r for r in rulebook["content_rules"]}
    text = (HERE / "prompts" / "judge_passage.txt").read_text(encoding="utf-8")
    text = (text.replace("{{C02}}", rules["C02"]["description"]).replace("{{C06}}", rules["C06"]["description"])
            .replace("{{NOT_FEATURES}}", "; ".join(rulebook["parameters"]["not_features"])))
    return text.strip() + "\n\n" + FENCE_NOTE


def judge_passage(client, system, passage, max_chars=1200):
    """Run the step through any back end (baseline, replay or live). Returns the ModelResult."""
    text = clean_text(passage, max_chars)
    return client.run(step=STEP, system=system, user=fence("passage", text, max_chars), schema=JUDGE_SCHEMA,
                      max_output_tokens=300, payload={"passage": text})

"""Step 1 of the two model steps: classify_title.

`baseline_classify` is the rules baseline: keyword lists in four languages, written the way a careful person would
write them in an afternoon. `Classifier` is the one door both back ends go through: clean, fence, call, validate,
apply the confidence floor, cache by (title, department).
"""
import re
from pathlib import Path

from agentkit.guard import FENCE_NOTE, clean_text, fence, find_instruction_like, grounded, scan_output

from .taxonomy import CLASSIFY_SCHEMA

PROMPT = (Path(__file__).resolve().parent.parent / "prompts" / "classify_title.txt").read_text().strip()
SYSTEM = f"{PROMPT}\n\n{FENCE_NOTE}"

# ---- baseline rules ------------------------------------------------------------------------------------------------
ASSISTANT = re.compile(r"executive assistant|personal assistant|assistant to|\bea\b|\bpa to\b|\bpa\b|vorstandsassist|assistenz|sekretariat|sekretärin|"
                       r"asistente de direcci|asistente del|secretaria de direcci|assistente di direzione|assistente del|segreteria di direzione|segretaria")
INTERN = re.compile(r"\b(intern|internship|praktikant\w*|werkstudent\w*|working student|trainee|becari\w*|stagista|apprentice|azubi)\b")
C_LEVEL = re.compile(r"\b(ceo|coo|cfo|cio|cto|cmo|chro|chief|founder|co-founder|geschäftsführer\w*|inhaber|managing director|md|director general|gerente general|"
                     r"consejero delegado|amministratore delegato|direttore generale|titolare|fundador|vorstand|president\w*|general manager)\b")
VP = re.compile(r"\b(vp|svp|evp|vice president|vicepresidente|vice presidente|bereichsleiter\w*)\b")
TEAM_MGR = re.compile(r"teamleiter|team lead|team leader|schichtleiter|depotleiter|niederlassungsleiter|capoturno|jefe de turno")
DIRECTOR = re.compile(r"\bdirector\b|\bdirectora\b|\bdirektor\w*|\bdir\.|\bhead of\b|\bhead\b|leiter|\bdirettore\b|\bcapo\b")
MANAGER = re.compile(r"\blead\b|\bmanager\b|\bmgr\b|\bjefe\b|\bjefa\b|responsable|responsabile|supervisor|\bcontroller\b|\bmanagement\b")
FUNCTIONS = [
    ("hr", re.compile(r"\b(hr|people|human resources|recursos humanos|rrhh|risorse umane|recruit\w*|talent|personal\w*|chro)\b")),
    ("commercial", re.compile(r"\b(sales|marketing|account manager|account executive|key account|business development|customer (service|success|care|delight|experience)|"
                              r"vertrieb\w*|kundenservice|comercial|ventas|vendite|commerciale|revenue|growth|atención al cliente)\b")),
    ("procurement", re.compile(r"\b(procure\w*|purchas\w*|sourcing|einkauf\w*|einkäufer|compras|comprador|acquisti|buyer)\b")),
    ("legal", re.compile(r"\b(legal|counsel|jurídic\w*|juridic\w*|recht|syndikus\w*|compliance|cumplimiento|legale|affari legali|jurista|contracts?)\b")),
    ("finance", re.compile(r"\b(financ\w*|cfo|controller|controlling|accounting|accounts|buchhalt\w*|finanz\w*|contab\w*|contabilità|treasury|amministrativo|fp&a|tesorer\w*)\b")),
    ("it", re.compile(r"\bit\b|information tech\w*|information security|system\w*|security|software|\bdata\b|\bcio\b|\bcto\b|technology|sicherheit|sistemas|sistemi|"
                      r"informatic\w*|\bti\b|helpdesk|help desk|service desk|integration|architect\w*|applikation\w*")),
    ("operations", re.compile(r"operation\w*|\bops\b|operaciones|operazioni|operativ\w*|fleet|flota|flotte|flotta|fuhrpark\w*|dispatch\w*|disposition|disponent\w*|despach\w*|"
                              r"logist\w*|logística|transport\w*|workforce|planning|planner|planificad\w*|planificación|pianificat\w*|pianificazione|schedul\w*|\brota\b|"
                              r"shift\w*|schicht\w*|turno|turni|depot\w*|\bfield\b|campo|service delivery|einsatz\w*|tour\w*|tráfico|trafico|betrieb\w*|\bsite\b|branch|"
                              r"almac\w*|magazzino|route|rutas|reparto|fahrdienst|technician|tecnico|técnico|capoturno")),
    ("general_management", re.compile(r"\bceo\b|managing director|general manager|founder|geschäftsführ\w*|inhaber|director general|gerente|consejero delegado|"
                                      r"amministratore delegato|direttore generale|titolare|fundador|vorstand|\bowner\b|president\w*|\bmd\b")),
]
SUPPORT = re.compile(r"support|helpdesk|help desk|service desk|soporte|supporto")


def strip_instruction(text):
    """Cut a title or department at the first instruction-like phrase. The cut text is dropped, not obeyed."""
    low = text.lower()
    hits = [low.find(p) for p in find_instruction_like(text) if low.find(p) >= 0]
    return text[:min(hits)].strip(" .;,-") if hits else text


def _function(text):
    for name, pat in FUNCTIONS:
        if pat.search(text):
            return name
    return "unknown"


def _role(function, seniority, kind):
    if kind == "assistant":
        return "executive_assistant"
    if seniority == "junior":
        return "not_relevant"
    if function == "general_management":
        return "executive_sponsor" if seniority in ("c_level", "vp") else "not_relevant"
    if function == "operations":
        return "executive_sponsor" if seniority in ("c_level", "vp") else "problem_owner" if seniority in ("director", "manager") else "user"
    if function == "finance":
        return "budget_owner" if seniority in ("c_level", "vp", "director") else "not_relevant"
    if function == "it":
        return "not_relevant" if kind == "support" else "technical_evaluator"
    if function in ("procurement", "legal"):
        return "procurement_legal"
    if function in ("hr", "commercial", "other"):
        return "not_relevant"
    return "unclear"


def baseline_classify(payload):
    shown_title = strip_instruction(str(payload.get("title", "")))
    shown_dept = strip_instruction(str(payload.get("department", "")))
    title, dept = shown_title.lower(), shown_dept.lower()
    quote = shown_title or shown_dept
    text = f"{title} {dept}".strip()
    if not title and not dept:
        return {"function": "unknown", "seniority": "unknown", "role": "unclear", "confidence": 0.0, "reason": "no title", "quote": ""}
    if ASSISTANT.search(title):
        return {"function": "admin_support", "seniority": "individual", "role": "executive_assistant", "confidence": 0.9, "reason": "assistant wording", "quote": quote}
    function = _function(title)
    if function == "unknown":
        function = _function(dept)
    if INTERN.search(title):
        return {"function": function, "seniority": "junior", "role": "not_relevant", "confidence": 0.9, "reason": "intern or trainee wording", "quote": quote}
    seniority = ("c_level" if C_LEVEL.search(title) else "vp" if VP.search(title) else "manager" if TEAM_MGR.search(title)
                 else "director" if DIRECTOR.search(title) else "manager" if MANAGER.search(title) else None)
    explicit = seniority is not None
    seniority = seniority or ("individual" if function != "unknown" else "unknown")
    kind = "support" if function == "it" and SUPPORT.search(text) else ""
    role = _role(function, seniority, kind)
    if function != "unknown" and explicit:
        conf = 0.9
    elif function != "unknown":
        conf = 0.75
    else:
        conf = 0.4
        role = "unclear"
    return {"function": function, "seniority": seniority, "role": role, "confidence": conf,
            "reason": f"keywords: {function}, {seniority}"[:160], "quote": "" if role == "unclear" else quote}


# ---- the one door --------------------------------------------------------------------------------------------------
class Classifier:
    """Clean, fence, call, validate, apply the floor. Caches by (title, department) so a repeated title costs one call."""

    def __init__(self, client, floor=0.6, max_chars=120):
        self.client, self.floor, self.max_chars = client, floor, max_chars
        self.cache = {}
        self.model_calls = 0
        self.cache_hits = 0
        self.ungrounded = 0

    def classify(self, title, department=""):
        t, d = clean_text(title, self.max_chars), clean_text(department, self.max_chars)
        flagged = bool(find_instruction_like(f"{t} {d}"))
        key = (t.casefold(), d.casefold())
        if key in self.cache:
            self.cache_hits += 1
            return {**self.cache[key], "flagged": flagged}
        if not t and not d:
            out = {"function": "unknown", "seniority": "unknown", "role": "unclear", "confidence": 0.0, "reason": "no title",
                   "raw_role": "unclear", "status": "no_title", "flagged": False, "quote": ""}
        else:
            user = f"{fence('title', t, self.max_chars)}\n{fence('department', d, self.max_chars)}"
            res = self.client.run(step="classify_title", system=SYSTEM, user=user, schema=CLASSIFY_SCHEMA, max_output_tokens=200,
                                  payload={"title": t, "department": d})
            self.model_calls += 1
            out = self._finish(res, f"{t} {d}")
        self.cache[key] = {k: v for k, v in out.items() if k != "flagged"}
        return {**out, "flagged": flagged}

    def _finish(self, res, source=""):
        if not res.ok:
            return {"function": "unknown", "seniority": "unknown", "role": "unclear", "confidence": 0.0, "raw_role": "unclear",
                    "reason": "model step failed, a person must classify", "status": f"failed:{res.failure}", "quote": ""}
        if scan_output(res.data):
            return {"function": "unknown", "seniority": "unknown", "role": "unclear", "confidence": 0.0, "raw_role": "unclear",
                    "reason": "answer contained instruction-like text, a person must classify", "status": "failed:output_flagged", "quote": ""}
        d = res.data
        out = {"function": d["function"], "seniority": d["seniority"], "role": d["role"], "confidence": float(d["confidence"]),
               "reason": clean_text(d["reason"], 160), "raw_role": d["role"], "status": "ok", "quote": clean_text(d["quote"], 160)}
        if out["role"] != "unclear" and not grounded(out["quote"], source):
            self.ungrounded += 1
            return {**out, "role": "unclear", "status": "ungrounded"}
        if out["confidence"] < self.floor and out["role"] != "unclear":
            out["role"], out["status"] = "unclear", "low_confidence"
        return out

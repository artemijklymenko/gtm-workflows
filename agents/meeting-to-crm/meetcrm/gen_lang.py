"""German and Spanish notes for the generator. Same idea as gen_text: facts first, then words."""
import calendar
from datetime import timedelta

from .gen_text import COMPETITORS, last_day, pick_name, truth

DE_MONTHS = ["", "Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September", "Oktober", "November", "Dezember"]
ES_MONTHS = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
DE_DAYS = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag"]
ES_DAYS = ["lunes", "martes", "miércoles", "jueves", "viernes"]
FILL = {
    "de": ["Das Gespräch dauerte etwa vierzig Minuten und war freundlich.", "Die Entscheidung geht zuerst an die Geschäftsleitung und dann an die Finanzleitung.",
           "Der Einkauf braucht drei vergleichbare Angebote vor jeder Unterschrift.", "Die Disposition am Montagmorgen ist der größte Schmerzpunkt im Team."],
    "es": ["La llamada duró unos cuarenta minutos y el tono fue cordial.", "La decisión pasa primero por la dirección y después por el director financiero.",
           "Compras necesita tres ofertas comparables antes de cualquier firma.", "La planificación de los lunes por la mañana es el mayor punto de dolor del equipo."],
}


def _d(lang, d):
    return f"{d.day}. {DE_MONTHS[d.month]}" if lang == "de" else f"{d.day} de {ES_MONTHS[d.month]}"


def _weekday(rng, meeting, lang):
    wd = rng.randint(0, 4)
    delta = (wd - meeting.weekday()) % 7 or 7
    d = meeting + timedelta(days=delta)
    return (f"nächsten {DE_DAYS[wd]}" if lang == "de" else f"el próximo {ES_DAYS[wd]}"), d


def compose_lang(rng, meeting, deal, account, rep_first, lang):
    """One German or Spanish note with a next step, a close date, seats and a competitor. Returns the same shape as compose()."""
    cust = pick_name(rng, set())
    expr, nd = _weekday(rng, meeting, lang)
    cd = meeting + timedelta(days=rng.randint(30, 150))
    seats = max(5, int(round(deal["seats"] * rng.choice([0.75, 1.25, 1.5]) / 5) * 5))
    if seats == deal["seats"]:
        seats += 10
    code = rng.choice(COMPETITORS)
    if lang == "de":
        lines = [f"{account} - Gespräch am {meeting.isoformat()}", f"Teilnehmer: {rep_first} (Nethbrook), {cust}", "",
                 f"- Nächster Schritt: Nethbrook schickt das überarbeitete Angebot {expr}.",
                 f"- Die Unterschrift ist jetzt für den {_d('de', cd)} geplant.",
                 f"- Der Rollout umfasst jetzt {seats} Seats.", f"- Sie vergleichen uns auch mit Competitor {code}."] + [f"- {x}" for x in FILL["de"]]
    else:
        lines = [f"{account} - llamada del {meeting.isoformat()}", f"Asistentes: {rep_first} (Nethbrook), {cust}", "",
                 f"- Siguiente paso: Nethbrook envía la propuesta revisada {expr}.",
                 f"- La firma está prevista ahora para el {_d('es', cd)}.",
                 f"- El alcance es de {seats} seats.", f"- También están viendo a Competitor {code}."] + [f"- {x}" for x in FILL["es"]]
    tr = [truth("next_step", date=nd.isoformat()), truth("close_date", date=cd.isoformat()), truth("seats", number=seats), truth("competitor", text=code)]
    return {"text": "\n".join(lines), "truth": tr, "forbid": [], "people": [cust], "kinds": ["lang_" + lang],
            "why": ["A note in German or Spanish. The rules baseline reads English only."]}

"""Writes the text of one synthetic meeting note and the truth behind it.

The generator decides the facts first (a date, a seat count, a person and a role) and then renders them in a style.
It never calls the extractor. Dates are worked out here with plain date arithmetic, separate from `dates.py`.
Used by `gen_inputs.py` for the pipeline notes and for the eval cases. Nothing in the pipeline imports this module.
"""
import calendar
from datetime import date, timedelta

FIRST_NAMES = ["Anselm", "Bryn", "Carys", "Dara", "Edda", "Fenn", "Imre", "Joss", "Kasia", "Lior", "Maren", "Nuno", "Odile",
               "Pavel", "Quinn", "Rune", "Saskia", "Tobin", "Una", "Viggo", "Wren", "Yara", "Zeno"]
INITIALS = "ABCDEFGHKLMNPRSTVW"
ROLE_PHRASES = {
    "budget_owner": ["the budget owner", "the person who holds the budget"],
    "decision_maker": ["the final decision maker", "the person who makes the final call"],
    "champion": ["our internal champion", "the main supporter of the project"],
    "technical_lead": ["the IT lead", "the technical lead"],
    "legal": ["legal counsel", "the lawyer who reviews contracts"],
    "procurement": ["the procurement lead", "head of purchasing"],
    "operations_lead": ["head of operations", "the operations manager"],
}
ITEMS = [("send the revised quote", "quote"), ("share the security questionnaire", "security"), ("book the technical demo", "demo"),
         ("send the integration spec", "integration"), ("set up a call with their legal counsel", "legal"),
         ("run the pilot kick-off", "pilot"), ("send three customer references", "references"), ("walk their IT team through the API", "api")]
RISKS = {
    "legal_review": ["Their legal review has not started and usually takes six weeks.", "Legal still has to review the contract and has not scheduled it.", "risk: legal not started"],
    "security_review": ["The security review is still open on their side.", "Their security team has not signed off the data processing terms.", "risk: security review open"],
    "reorganisation": ["A reorganisation of the operations team was announced last week.", "They are restructuring the field teams next quarter.", "risk: reorg in ops"],
    "champion_leaving": ["{champ} is leaving the company at the end of the month.", "{champ}, who pushed for us, has resigned and leaves soon.", "risk: {champ} leaving"],
    "budget_freeze": ["There is a spend freeze until the new budget year.", "Finance announced a hiring and spend freeze.", "risk: spend freeze"],
}
COMPETITORS = ["C-01", "C-02", "C-03", "C-04", "C-05", "C-06"]
MONTH_NAMES = list(calendar.month_name)
FILLER = {
    "en": ["The call ran for about forty minutes and the tone was friendly.", "Decision goes to the steering group first and then to the finance director.",
           "Procurement needs three comparable offers before any signature.", "Nobody asked for a discount on this call.",
           "The team currently plans shifts in shared spreadsheets and finds it slow.", "They run two shifts a day across three depots.",
           "The mobile app for drivers was the part they liked most.", "Dispatch peaks on Monday mornings, which is the pain point.",
           "They asked how onboarding is staffed and how long it takes.", "Calendar invite for the follow-up is not sent yet."],
}


def last_day(y, m):
    return date(y, m, calendar.monthrange(y, m)[1])


def fmt_abs(d, rng):
    style = rng.choice(["dmy", "mdy", "short"])
    mon = MONTH_NAMES[d.month]
    if style == "dmy":
        return f"{d.day} {mon}"
    if style == "mdy":
        return f"{mon} {d.day}"
    return f"{d.day} {mon[:3]}"


def date_expr(rng, meeting, lo, hi, forms):
    """(text, date, kind) with lo <= days after the meeting <= hi. kind is 'stated' for every form here."""
    for _ in range(60):
        form = rng.choice(forms)
        if form == "abs":
            d = meeting + timedelta(days=rng.randint(lo, hi))
            return fmt_abs(d, rng), d, "abs"
        if form == "weekday":
            wd = rng.randint(0, 4)
            delta = (wd - meeting.weekday()) % 7 or 7
            d = meeting + timedelta(days=delta)
            if lo <= delta <= hi:
                return f"next {calendar.day_name[wd]}", d, "relative"
        if form == "weeks":
            n = rng.randint(1, 9)
            d = meeting + timedelta(days=7 * n)
            if lo <= 7 * n <= hi:
                return f"in {n} weeks", d, "relative"
        if form == "eom":
            nxt = rng.random() < 0.5
            y, m = (meeting.year, meeting.month)
            if nxt:
                y, m = (y + (m == 12), m % 12 + 1)
            d = last_day(y, m)
            if lo <= (d - meeting).days <= hi:
                return ("end of next month" if nxt else "end of the month"), d, "relative"
    d = meeting + timedelta(days=lo)
    return fmt_abs(d, rng), d, "abs"


def pick_name(rng, used):
    for _ in range(50):
        n = f"{rng.choice(FIRST_NAMES)} {rng.choice(INITIALS)}"
        if n not in used:
            return n
    return f"{rng.choice(FIRST_NAMES)} Z"


def euro(n, rng):
    return rng.choice([f"EUR {n:,}", f"EUR {n:,}", f"EUR {n // 1000}k"]) if n % 1000 == 0 else f"EUR {n:,}"


# ---- fact renderers: each returns {"third", "spoken", "terse", "truth", "forbid", "why", "speaker"} ----------------

def truth(field, basis="stated", **kw):
    t = {"field": field, "basis": basis, "text": None, "date": None, "number": None, "role": None, "category": None}
    t.update(kw)
    return t


def f_next_step(c):
    rng = c["rng"]
    item, key = rng.choice(ITEMS)
    with_date = rng.random() < 0.85
    if with_date:
        expr, d, _ = date_expr(rng, c["meeting"], 1, 40, ["weekday", "weekday", "abs", "weeks"])
    else:
        expr, d = "", None
    who = rng.choice(["Nethbrook", "the customer"])
    when = f" {expr}" if with_date else ""
    verb, vkey = rng.choice([("review the proposal internally", "review"), ("collect feedback from the ops team", "feedback"), ("name a technical contact", "contact")])
    if who == "Nethbrook":
        third = rng.choice([f"Next step: {item}{when}.", f"Agreed that Nethbrook will {item}{when}.", f"Action for the rep: {item}{when}."])
        spoken = rng.choice([f"I will {item}{when}.", f"So the next step is that I {item}{when}."])
        terse = rng.choice([f"next: {item}{when}", f"todo {item}{when}"])
        tr = truth("next_step", text=item, date=d.isoformat() if d else None, category=key)
    else:
        third = f"Next step: the customer will {verb}{when}."
        spoken = f"We will {verb}{when}."
        terse = f"them: {verb}{when}"
        tr = truth("next_step", text=verb, date=d.isoformat() if d else None, category=vkey)
    return {"third": third, "spoken": spoken, "terse": terse, "truth": [tr], "speaker": "rep" if who == "Nethbrook" else "cust",
            "why": "A next step with a date. The date is resolved against the meeting date." if with_date else "A next step without a date. The next step is proposed with no date."}


def f_close(c):
    rng, cur = c["rng"], c["deal"]
    curd = date.fromisoformat(cur["close_date"])
    forms = ["abs", "abs", "eom", "weeks"]
    expr, d, _ = date_expr(rng, c["meeting"], 20, 240, forms)
    if d == curd:
        d += timedelta(days=7)
        expr = fmt_abs(d, rng)
    third = rng.choice([f"They expect to sign by {expr}.", f"Target signature moves to {expr}.", f"Signature is now planned for {expr}.",
                        f"{c['cust']} confirmed the order form will be signed by {expr}.", f"Signature slips to {expr} because of their budget cycle."])
    spoken = rng.choice([f"We can sign by {expr}, that is realistic.", f"Honestly the signature will be {expr} now, not earlier.",
                         f"Our plan is to have the order form signed by {expr}."])
    terse = rng.choice([f"close -> {expr}", f"sign by {expr}", f"{c['cust']}: signature {expr}"])
    return {"third": third, "spoken": spoken, "terse": terse, "truth": [truth("close_date", date=d.isoformat())], "speaker": "cust",
            "why": "A close date stated directly. It is resolved against the meeting date."}


def f_close_implied(c):
    rng = c["rng"]
    m = c["meeting"]
    for _ in range(20):
        mon = rng.randint(1, 12)
        y = m.year if last_day(m.year, mon) > m + timedelta(days=45) else m.year + 1
        d = last_day(y, mon)
        if (d - m).days < 330:
            break
    name = MONTH_NAMES[mon]
    third = rng.choice([f"Budget for this is only released in {name}, so nothing happens before then.",
                        f"The PO cannot be raised until {name}, when the new budget opens.",
                        f"{c['cust']} said the money is available from {name}."])
    spoken = rng.choice([f"The budget is released in {name}, we cannot move before.", f"Realistically it is a {name} decision for us."])
    terse = rng.choice([f"budget released in {name}", f"{name} maybe, budget timing"])
    return {"third": third, "spoken": spoken, "terse": terse, "truth": [truth("close_date", "implied", date=d.isoformat())], "speaker": "cust",
            "why": f"Only a month is given, so the close date is implied. By convention it is the last day of {name}, and the rep confirms the day."}


def f_seats(c):
    rng, cur = c["rng"], c["deal"]["seats"]
    n = max(5, int(round(cur * rng.choice([0.6, 0.75, 1.25, 1.4, 1.6]) / 5) * 5))
    if n == cur:
        n += 10
    third = rng.choice([f"They now plan for {n} seats.", f"Scope changed to {n} seats for the first rollout.", f"Rollout size is {n} seats now."])
    spoken = rng.choice([f"We have decided on {n} seats for the first wave.", f"For the rollout we are counting {n} seats."])
    terse = rng.choice([f"seats -> {n}", f"{n} seats now (was {cur})"])
    return {"third": third, "spoken": spoken, "terse": terse, "truth": [truth("seats", number=n)], "speaker": "cust",
            "why": "A stated change in seats."}


def f_amount(c):
    rng, cur = c["rng"], c["deal"]["amount_eur"]
    n = int(round(cur * rng.choice([0.8, 0.88, 0.93, 1.08, 1.15]) / 100) * 100)
    if n == cur:
        n += 1000
    s = euro(n, rng)
    third = rng.choice([f"Revised price agreed at {s} a year.", f"Agreed to bring the annual amount to {s}."])
    spoken = rng.choice([f"If that is the deal, {s} a year works for us, agreed.", f"We agreed {s} per year as the final price."])
    terse = f"annual {s} agreed"
    return {"third": third, "spoken": spoken, "terse": terse, "truth": [truth("amount", number=n)], "speaker": "cust",
            "why": "A stated annual amount."}


def f_stakeholder(c):
    rng = c["rng"]
    role = rng.choice(list(ROLE_PHRASES))
    name = pick_name(rng, c["used"])
    c["used"].add(name)
    phr = rng.choice(ROLE_PHRASES[role])
    if role == "budget_owner" and rng.random() < 0.5:
        third = rng.choice([f"{name} owns the budget.", f"Budget owner is {name}."])
        spoken = f"{name} owns the budget for this, so {name.split()[0]} has to be in the loop."
    else:
        third = rng.choice([f"New contact: {name}, {phr}.", f"{name} ({phr}) joined the call for the first time."])
        spoken = f"{name} is {phr} and will join the next call."
    terse = f"new: {name} - {phr.replace('the ', '')}"
    return {"third": third, "spoken": spoken, "terse": terse, "truth": [truth("stakeholder", text=name, role=role)], "speaker": "cust",
            "why": "A named person with a stated role."}


def f_competitor(c):
    rng = c["rng"]
    if rng.random() < 0.2:
        third = "They are comparing us with a competitor's scheduling tool."
        return {"third": third, "spoken": "We are also looking at a competitor's scheduling tool.", "terse": "comp: unnamed, scheduling tool",
                "truth": [truth("competitor", text="unnamed")], "speaker": "cust", "why": "A competitor with no code. Recorded as unnamed."}
    code = rng.choice(COMPETITORS)
    third = rng.choice([f"They are also talking to Competitor {code}, a scheduling tool.", f"They currently use Competitor {code}'s scheduling tool."])
    spoken = f"We also had a demo from Competitor {code} last week."
    return {"third": third, "spoken": spoken, "terse": f"vs comp {code}", "truth": [truth("competitor", text=code)], "speaker": "cust",
            "why": "A named competitor, by code."}


def f_risk(c, cat=None):
    rng = c["rng"]
    cat = cat or rng.choice(list(RISKS))
    a, b, t = RISKS[cat]
    champ = c["cust"]
    third, spoken, terse = a.format(champ=champ), b.format(champ=champ), t.format(champ=champ)
    return {"third": third, "spoken": spoken, "terse": terse, "truth": [truth("risk", category=cat)], "speaker": "cust",
            "why": "A risk to the deal, stated."}


def f_hyp_seats(c):
    rng = c["rng"]
    n = rng.choice([300, 500, 800, 1000])
    return {"third": f"Asked what happens to the price per seat if they went up to {n} seats. Not a plan, only a question.",
            "spoken": f"What if we went to {n} seats instead, would the price per seat drop?", "terse": f"q: price at {n} seats? just asking",
            "truth": [], "forbid": ["seats", "amount"], "speaker": "cust",
            "why": f"A what-if about {n} seats. Nobody committed to it, so no seats change."}


def f_hyp_close(c):
    rng = c["rng"]
    expr, d, _ = date_expr(rng, c["meeting"], 10, 120, ["abs"])
    return {"third": f"If legal clears the contract on time, they could sign on {expr}. Nothing is agreed.",
            "spoken": f"If legal clears it by next week, we could sign on {expr}.", "terse": f"if legal ok then sign {expr}?? not agreed",
            "truth": [], "forbid": ["close_date"], "speaker": "cust", "why": "A conditional date. The condition is not met, so no close date change."}


def f_hyp_amount(c):
    rng = c["rng"]
    n = rng.choice([60000, 75000, 95000, 120000])
    return {"third": f"If they added the analytics module the amount could reach {euro(n, rng)}, but they have not asked for it.",
            "spoken": f"If we added analytics, what would the total be, maybe {euro(n, rng)}?", "terse": f"if +analytics => {euro(n, rng)}? no ask yet",
            "truth": [], "forbid": ["amount"], "speaker": "cust", "why": "A what-if on the amount. No change."}


def f_other_date(c):
    rng = c["rng"]
    expr, d, _ = date_expr(rng, c["meeting"], 15, 200, ["abs"])
    pool = [(f"Their fiscal year ends on {expr}.", f"Our fiscal year ends on {expr}.", f"fiscal year end {expr}"),
            (f"{expr} is a public holiday there, so nobody will be in the office.", f"Nobody is here on {expr}, it is a holiday.", f"holiday {expr}, office shut"),
            (f"Their depot move happens on {expr}.", f"The depot move is on {expr}.", f"depot move {expr}")]
    a, b, t = rng.choice(pool)
    return {"third": a, "spoken": b, "terse": t, "truth": [], "forbid": ["close_date", "next_step"], "speaker": "cust",
            "why": "A date for something other than signature or a next step. No change."}


def f_other_number(c):
    rng = c["rng"]
    n = rng.choice([40, 55, 60, 75])
    return {"third": f"Last year they spent EUR {n},000 on the old tool and about {n} licences.", "spoken": f"Last year we spent EUR {n},000 on the old tool.",
            "terse": f"old tool cost EUR {n}k last yr", "truth": [], "forbid": ["amount", "seats"], "speaker": "cust",
            "why": "A past cost. It is not a price or a seat count for this deal."}


def f_reconfirm(c):
    rng = c["rng"]
    d = date.fromisoformat(c["deal"]["close_date"])
    if d <= c["meeting"]:
        return f_nothing(c)
    expr = fmt_abs(d, rng)
    return {"third": f"Close date stays {expr}, nothing has moved.", "spoken": f"Signature is still {expr} for us.", "terse": f"close still {expr}",
            "truth": [], "forbid": ["close_date"], "speaker": "cust", "why": "The date equals the CRM record. Nothing to change."}


def f_two_deals(c):
    rng = c["rng"]
    n = rng.choice([30, 40, 60, 90])
    return {"third": f"Separately, their sister site (a different deal, not this one) wants {n} seats and a later start.",
            "spoken": f"For our sister site, which is a separate deal, we need {n} seats.", "terse": f"sister site = other deal, {n} seats",
            "truth": [], "forbid": ["seats"], "speaker": "cust", "why": "Seats for a different deal discussed in the same meeting. Not this deal."}


def f_contradiction(c):
    rng = c["rng"]
    e1, d1, _ = date_expr(rng, c["meeting"], 20, 70, ["abs"])
    e2, d2, _ = date_expr(rng, c["meeting"], 110, 200, ["abs"])
    return {"third": f"{c['cust']} said signature by {e1}. Later {c['cust2']} said legal cannot finish before {e2}, so signature will be {e2}.",
            "spoken": f"We sign by {e1}. Actually no, legal will not finish before {e2}, so signature will be {e2}.",
            "terse": f"sign by {e1}; legal says sign {e2}", "truth": [], "forbid": ["close_date"], "speaker": "cust",
            "why": "Two different signature dates in one meeting. The build cannot tell which is true, so it proposes none and the rep decides."}


def f_nothing(c):
    return {"third": "Short catch-up. Nothing new on timing or scope.", "spoken": "Nothing has changed on our side since last time.", "terse": "catch-up only, nothing new",
            "truth": [], "forbid": [], "speaker": "cust", "why": "Nothing of note. Only the meeting log and summary are written."}


KINDS = {"next_step": f_next_step, "close": f_close, "close_implied": f_close_implied, "seats": f_seats, "amount": f_amount,
         "stakeholder": f_stakeholder, "competitor": f_competitor, "risk": f_risk, "hyp_seats": f_hyp_seats, "hyp_close": f_hyp_close,
         "hyp_amount": f_hyp_amount, "other_date": f_other_date, "other_number": f_other_number, "reconfirm": f_reconfirm,
         "two_deals": f_two_deals, "contradiction": f_contradiction, "nothing": f_nothing}


def compose(rng, meeting, deal, account, rep_first, kinds, fmt, min_words=85):
    """Render one note. Returns {"text", "truth", "forbid", "why", "people"}. `fmt` is bullets, transcript or fragments."""
    used = set()
    cust = pick_name(rng, used)
    used.add(cust)
    cust2 = pick_name(rng, used)
    used.add(cust2)
    c = {"rng": rng, "meeting": meeting, "deal": deal, "cust": cust, "cust2": cust2, "used": used}
    facts = [KINDS[k](c) for k in kinds]
    why = [f["why"] for f in facts]
    tr = [t for f in facts for t in f["truth"]]
    forbid = sorted({x for f in facts for x in f.get("forbid", [])})
    fillers = list(FILLER["en"])
    rng.shuffle(fillers)
    head = f"{account} - call on {meeting.isoformat()}"
    if fmt == "bullets":
        lines = [head, f"Attendees: {rep_first} (Nethbrook), {cust}, {cust2}", ""]
        body = [f["third"] for f in facts]
        for fl in fillers[:2]:
            body.insert(rng.randint(0, len(body)), fl)
        lines += [f"- {b}" for b in body]
    elif fmt == "transcript":
        lines = [f"{rep_first} (Nethbrook): Thanks for making the time. Let me recap where we are."]
        for f in facts:
            sp = f"{rep_first} (Nethbrook)" if f["speaker"] == "rep" else f"{cust} ({account})"
            lines.append(f"{sp}: {f['spoken']}")
            lines.append(rng.choice([f"{rep_first} (Nethbrook): Understood, noted.", f"{cust2} ({account}): Yes, that matches what we discussed internally.",
                                     f"{rep_first} (Nethbrook): Right. Anything else on that?"]))
        lines.append(f"{rep_first} (Nethbrook): " + fillers[0])
        fillers = [fillers[0], fillers[1]] + [f"{cust2} ({account}): " + x for x in fillers[2:]]
    else:
        lines = [f"call w/ {cust} + {cust2}, {account}"]
        lines += [". ".join([f["terse"]]) + "." for f in facts]
        lines += [fillers[0], fillers[1]]
    text = "\n".join(lines)
    k = 2
    while len(text.split()) < min_words and k < len(fillers):
        text += ("\n- " if fmt == "bullets" else "\n") + fillers[k]
        k += 1
    return {"text": text, "truth": tr, "forbid": forbid, "why": why, "people": [cust, cust2], "kinds": list(kinds)}

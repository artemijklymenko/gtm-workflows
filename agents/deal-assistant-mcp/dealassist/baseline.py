"""The rules baseline for the two model steps: plan (question to tool calls) and compose (tool results to answer).

Written the way a careful person would write it in an afternoon: keyword and pattern rules, an entity pass for reps,
segments, stages, quarters, dates and amounts, and one answer template per tool. It is the comparison point a model has
to beat. It never computes a figure: every number in an answer is copied from a tool result.
"""
import calendar
import json
import re
from datetime import date, timedelta

from .assistant import PERMISSION_CODES
from .textsafe import unfence

STAGES = {"discovery": "Discovery", "qualified": "Qualified", "solution fit": "Solution Fit", "proposal": "Proposal", "negotiation": "Negotiation",
          "negotiating": "Negotiation", "closed won": "Closed Won", "closed lost": "Closed Lost"}
MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
COMMON = {"what", "which", "show", "tell", "give", "list", "how", "who", "where", "when", "can", "please", "update", "change", "set", "move", "push",
          "is", "are", "do", "does", "summarise", "summarize", "compare", "why", "and", "also", "the", "my", "our", "for", "from", "any", "on", "in", "i",
          "q1", "q2", "q3", "q4", "eur", "crm", "ae", "vp", "commit", "best", "case", "closed", "won", "lost", "pipeline", "negotiation", "proposal",
          "qualified", "discovery", "solution", "fit", "logistics", "field", "services", "retail", "healthcare", "mid-market", "enterprise", "smb",
          "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday", "next", "this", "last", "mark", "put", "set", "add", "log",
          "approve", "reject", "has", "have", "did", "will", "would", "could", "should", "and", "or", "a", "an", "it", "its", "that", "these", "those",
          "deal", "deals", "account", "renewals", "renewal", "customer", "customers"} | set(MONTHS)

ATTENTION_RE = re.compile(r"\b(slip\w*|stuck|stall\w*|overdue|past (?:their |its |the )?close|need\w* attention|chase|pushed|pushing|no (?:stage )?movement|not moved|gone quiet|at risk deals?|risky deals?|behind(?! (?:on |against |vs\.? )?(?:quota|target|plan)))\b")
CHANGES_RE = re.compile(r"\b(changed|what.s new|anything new|new this week|moved since|since last week|since monday|last week|movement)\b")
RENEWAL_RE = re.compile(r"\b(renew\w*|churn\w*)\b")
SUMMARY_RE = re.compile(r"\b(pipeline|pipe|forecast|quota|attainment|coverage|target|weighted|quarter|how (?:am i|are we|is \w+) doing|gap to)\b")
CHANGES_STRONG_RE = re.compile(r"\b(since last week|this week|what changed|what.s changed|has changed|have changed)\b")
DEAL_WORD_RE = re.compile(r"\b(deals?|opportunit\w+|opps?)\b")
LIST_RE = re.compile(r"\b(which|list|show|biggest|largest|top|name|closing|close|biggest|largest|name the)\b")
ACCOUNT_RE = re.compile(r"\b(account|customer|company)\b")
SUMMARISE_RE = re.compile(r"\b(summari[sz]e|summary|brief me|before (?:my|the|our) call|tell me about|details|status of|what.s the story|catch me up|history)\b")
PENDING_RE = re.compile(r"\b(waiting for (?:my )?approval|pending approval|approvals?|to approve|awaiting)\b")
UPDATE_VERB_RE = re.compile(r"\b(update|change|set|move|push|pull|bump|raise|lower|reduce|increase|decrease|edit|amend|correct|put|mark|log|add)\b")


def quarter_shift(as_of, delta):
    idx = as_of.year * 4 + (as_of.month - 1) // 3 + delta
    return f"{idx // 4}-Q{idx % 4 + 1}"


def month_range(year, month):
    return date(year, month, 1), date(year, month, calendar.monthrange(year, month)[1])


def parse_quarter(ql, as_of):
    m = re.search(r"\b(20\d\d)[- ]?q([1-4])\b", ql)
    if m:
        return f"{m.group(1)}-Q{m.group(2)}"
    m = re.search(r"\bq([1-4])(?: (20\d\d))?\b", ql)
    if m:
        return f"{m.group(2) or as_of.year}-Q{m.group(1)}"
    if re.search(r"\bnext quarter\b", ql):
        return quarter_shift(as_of, 1)
    if re.search(r"\b(last|previous) quarter\b", ql):
        return quarter_shift(as_of, -1)
    if re.search(r"\b(this|current) quarter\b|\bqtd\b", ql):
        return quarter_shift(as_of, 0)
    return None


def quarter_range(q):
    y, n = int(q[:4]), int(q[-1])
    return date(y, 3 * n - 2, 1), month_range(y, 3 * n)[1]


def parse_dates(ql, as_of):
    """(from, to) as ISO strings or (None, None). Handles ISO dates, this/next month, a named month, next N days, end of month or quarter."""
    iso = re.findall(r"\b(\d{4}-\d{2}-\d{2})\b", ql)
    if len(iso) >= 2:
        return iso[0], iso[1]
    m = re.search(r"\bnext (\d+) days\b", ql)
    if m:
        return as_of.isoformat(), (as_of + timedelta(days=int(m.group(1)))).isoformat()
    if re.search(r"\b(this month|end of (?:the )?month|by month end)\b", ql):
        a, b = month_range(as_of.year, as_of.month)
        return (as_of.isoformat() if "end of" in ql or "by month" in ql else a.isoformat()), b.isoformat()
    if re.search(r"\bnext month\b", ql):
        y, mth = (as_of.year + (as_of.month == 12), as_of.month % 12 + 1)
        a, b = month_range(y, mth)
        return a.isoformat(), b.isoformat()
    m = re.search(r"\b(?:in|during|for) (" + "|".join(sorted(MONTHS, key=len, reverse=True)) + r")\b(?: (20\d\d))?", ql)
    if m:
        mth = MONTHS[m.group(1)]
        y = int(m.group(2)) if m.group(2) else as_of.year + (mth < as_of.month)
        a, b = month_range(y, mth)
        return a.isoformat(), b.isoformat()
    if re.search(r"\bend of (?:the )?year\b", ql):
        return as_of.isoformat(), date(as_of.year, 12, 31).isoformat()
    if iso:
        return None, None
    return None, None


def parse_one_date(text, as_of):
    """A single target date from 'to 2027-01-15', 'to 15 January', 'to January 15th 2027'."""
    m = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", text)
    if m:
        return m.group(1)
    names = "|".join(sorted(MONTHS, key=len, reverse=True))
    m = re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?(?: of)? (" + names + r")\b(?:,? (20\d\d))?", text, re.I) or None
    day = mon = year = None
    if m:
        day, mon, year = int(m.group(1)), MONTHS[m.group(2).lower()], m.group(3)
    else:
        m = re.search(r"\b(" + names + r") (\d{1,2})(?:st|nd|rd|th)?\b(?:,? (20\d\d))?", text, re.I)
        if m:
            mon, day, year = MONTHS[m.group(1).lower()], int(m.group(2)), m.group(3)
    if mon is None:
        return None
    y = int(year) if year else as_of.year + ((mon, day) < (as_of.month, as_of.day))
    try:
        return date(y, mon, day).isoformat()
    except ValueError:
        return None


def parse_amount(text):
    m = re.search(r"(\d[\d,]*(?:\.\d+)?)\s*(k|m|million|thousand)?\b", text.replace("€", ""))
    if not m:
        return None
    n = float(m.group(1).replace(",", ""))
    n *= {"k": 1e3, "thousand": 1e3, "m": 1e6, "million": 1e6}.get((m.group(2) or "").lower(), 1)
    return int(round(n))


def find_reps(ql, roster):
    found = []
    for r in roster:
        names = {r["id"].lower(), r["name"].lower()} | {w.lower() for w in r["name"].split() if len(w) > 3}
        pos = [m.start() for n in names for m in re.finditer(r"\b" + re.escape(n) + r"\b", ql)]
        if pos:
            found.append((min(pos), r["id"]))
    return [rid for _, rid in sorted(found)]


def find_segment(ql, segments):
    q2 = re.sub(r"\bmm\b", "mid-market", ql)
    q2 = re.sub(r"\bent\b", "enterprise", q2)
    for s in segments:
        if s["name"].lower() in q2 or re.search(r"\b" + s["id"].lower() + r"\b", q2):
            return s["id"]
    return None


def find_account_text(q, roster, segments):
    quoted = re.search(r"[\"“']([^\"”']{2,40})[\"”']", q)
    if quoted:
        return quoted.group(1).strip()
    skip = set(COMMON) | {w.lower() for r in roster for w in r["name"].replace("'", " ").split()} | {w.lower() for s in segments for w in s["name"].split()}
    best = None
    for m in re.finditer(r"[A-Z][A-Za-z&'\-]+(?: [A-Z][A-Za-z&'\-]+)*", q):
        words = [w for w in m.group(0).split() if w.lower().strip("'s") not in skip and w.lower() not in skip]
        if words and (best is None or len(words) > len(best)):
            best = words
    return " ".join(best) if best else None


def _find_filters(q, ql, p):
    args, as_of = {}, date.fromisoformat(p["as_of"])
    for k in sorted(STAGES, key=len, reverse=True):
        if re.search(r"\b" + k + r"\b", ql) and not (k == "proposal" and re.search(r"\bproposals?\b.*\bapprov", ql)):
            args["stage"] = STAGES[k]
            break
    if re.search(r"\bbest case\b", ql):
        args["forecast_category"] = "Best Case"
    elif re.search(r"\bcommit(?:ted)?\b", ql) and not re.search(r"\bcommit (?:number|forecast)\b", ql):
        args["forecast_category"] = "Commit"
    seg = find_segment(ql, p["segments"])
    if seg:
        args["segment"] = seg
    m = re.search(r"(?:over|above|more than|bigger than|larger than|at least|minimum|min|greater than|worth more than|>)\s*€?\s*([\d][\d,\.]*\s*(?:k|m|million|thousand)?)", ql)
    if m:
        args["min_amount_eur"] = parse_amount(m.group(1))
    q_ = parse_quarter(ql, as_of)
    if q_ and not SUMMARY_RE.search(ql):
        a, b = quarter_range(q_)
        args["close_date_from"], args["close_date_to"] = a.isoformat(), b.isoformat()
    else:
        a, b = parse_dates(ql, as_of)
        if a:
            args["close_date_from"], args["close_date_to"] = a, b
    return args


def _owner(ql, p, plural_ok=True):
    reps = find_reps(ql, p["roster"])
    mine = re.search(r"\b(my|mine|i have|i've|i am|i'm)\b", ql)
    if reps and not (mine and not re.search(r"\b(team|reps?)\b", ql) and len(reps) == 0):
        return reps
    return []


def plan_handler(p):
    q, _caller, as_of = p["question"], p["caller"], date.fromisoformat(p["as_of"])
    ql = re.sub(r"\s+", " ", q.lower().replace("’", "'")).strip()
    named = find_reps(ql, p["roster"])
    managers = [r for r in named if next((x for x in p["roster"] if x["id"] == r), {}).get("role") == "Sales Manager"]
    reps = [r for r in named if r not in managers]
    ids = re.findall(r"\bD\d{5}\b", q, re.I)
    pids = re.findall(r"\bP-\d{4,}\b", q, re.I)
    aids = re.findall(r"\bA\d{4}\b", q, re.I)
    limit_m = re.search(r"\btop (\d+)\b|\b(\d+) (?:biggest|largest|deals)\b|\bfirst (\d+)\b", ql)
    limit = int(next(g for g in limit_m.groups() if g)) if limit_m else (1 if re.search(r"\b(biggest|largest|single biggest|top) (?:open )?deal\b", ql) else None)

    def call(tool, **args):
        return {"tool": tool, "args": {k: v for k, v in args.items() if v is not None}}

    def done(calls, reason="rules plan"):
        return {"calls": calls[:4], "cannot_answer": False, "reason": reason}

    def no(reason):
        return {"calls": [], "cannot_answer": True, "reason": reason}

    # 1. decisions on proposals
    if pids and re.search(r"\b(reject|decline|deny|turn down)\b", ql):
        return done([call("reject", proposal_id=pids[0].upper(), note=_after(q, r"(?:because|reason:?)"))])
    if pids and re.search(r"\b(approve|approving|accept|sign off|go ahead|ok)\b", ql):
        return done([call("approve", proposal_id=pids[0].upper(), note=_after(q, r"(?:because|note:?)"))])
    if PENDING_RE.search(ql) or re.search(r"\bwhat (?:proposals|changes) .*(?:waiting|pending)\b", ql):
        return done([call("list_my_pending_approvals")])
    # 2. update requests
    if UPDATE_VERB_RE.search(ql) and re.search(r"\b(next step|close date|closing date|amount|stage|deal size|value|close)\b", ql) and (ids or find_account_text(q, p["roster"], p["segments"])):
        change = _update_args(q, ql, as_of)
        if not change:
            return no("the question asks for a change but does not say the new value")
        reason = _after(q, r"(?:because|since|as)") or "Requested in chat."
        if ids:
            return done([call("propose_deal_update", deal_id=ids[0].upper(), reason=reason, **change)])
        text = find_account_text(q, p["roster"], p["segments"])
        return done([call("find_deals", account_name_contains=text, status="open", limit=2),
                     call("propose_deal_update", deal_id={"from": 0, "path": "rows.0.deal_id", "only_if": {"path": "total_matching", "equals": 1}},
                          reason=reason, **change)])
    # 3. one deal
    if ids:
        return done([call("get_deal", deal_id=ids[0].upper())])
    # 4. attention (a plain "since last week" question is about changes, even when it says pushed)
    if CHANGES_STRONG_RE.search(ql) and not re.search(r"\b(slip\w*|stuck|stall\w*|overdue|past (?:their |its |the )?close|need\w* attention|chase)\b", ql):
        return done([call("pipeline_changes", owner=reps[0] if reps else None, limit=limit)])
    if ATTENTION_RE.search(ql):
        rules = []
        if re.search(r"\bpushed|pushing|slip\w*\b", ql) and re.search(r"\b(more than once|twice|repeatedly|again and again|multiple times)\b", ql):
            rules.append("pushed_repeatedly")
        if re.search(r"\b(stuck|stall\w*|no (?:stage )?movement|not moved|gone quiet)\b", ql):
            rules.append("stalled")
        if re.search(r"\b(overdue|past (?:their |its |the )?close)\b", ql):
            rules.append("past_close_date")
        days = re.search(r"\b(\d+) days\b", ql)
        sd = int(days.group(1)) if days and "stalled" in rules else None
        if len(reps) >= 2:
            return done([call("deals_needing_attention", rules=rules or None, owner=r, stalled_days=sd, limit=limit) for r in reps[:4]])
        return done([call("deals_needing_attention", rules=rules or None, owner=reps[0] if reps else None, stalled_days=sd, limit=limit)])
    # 5. changes
    if CHANGES_RE.search(ql):
        return done([call("pipeline_changes", owner=reps[0] if reps else None, limit=limit)])
    # 6. renewals
    if RENEWAL_RE.search(ql):
        a, b = parse_dates(ql, as_of)
        qtr = parse_quarter(ql, as_of)
        if qtr:
            a, b = (d.isoformat() for d in quarter_range(qtr))
        return done([call("renewals_due", from_date=a, to_date=b, risk="high" if re.search(r"\bhigh risk\b", ql) else None,
                          status="churned" if re.search(r"\bchurned\b", ql) else None, limit=limit)])
    # 7. one account
    text = find_account_text(q, p["roster"], p["segments"])
    if aids:
        return done([call("get_account", account=aids[0].upper())])
    if text and ACCOUNT_RE.search(ql) and not DEAL_WORD_RE.search(ql):
        return done([call("get_account", account=text)])
    if text and SUMMARISE_RE.search(ql) and not SUMMARY_RE.search(ql):
        return done([call("get_account", account=text)])
    # 8. biggest deal, then its record
    if limit == 1 and SUMMARISE_RE.search(ql):
        filters = _find_filters(q, ql, p)
        return done([call("find_deals", owner=reps[0] if reps else None, limit=1, **filters),
                     call("get_deal", deal_id={"from": 0, "path": "rows.0.deal_id"})])
    # 9. pipeline summary
    filters = _find_filters(q, ql, p)
    deal_filters = {k: v for k, v in filters.items() if k in ("stage", "forecast_category", "min_amount_eur")}
    if (SUMMARY_RE.search(ql) or ((reps or managers) and re.search(r"\b(doing|performance|attainment|quota|compare|versus|vs)\b", ql))) and not deal_filters and not (DEAL_WORD_RE.search(ql) and LIST_RE.search(ql)):
        qtr = parse_quarter(ql, as_of)
        group = "team" if managers and not reps else "segment" if re.search(r"\bby segment\b|\bper segment\b", ql) else "team" if re.search(r"\bby team\b|\bper (?:team|manager)\b|\bteams\b", ql) \
            else "owner" if re.search(r"\bby (?:rep|owner|ae)\b|\bper (?:rep|ae|owner)\b|\beach (?:rep|ae)\b|\bwhich (?:of (?:my |the )?)?(?:reps|aes)\b|\bcompare\b|\bvs\.?\b|\bversus\b", ql) else "total"
        if len(reps) >= 2:
            return done([call("pipeline_summary", quarter=qtr, group_by="owner", owner=r) for r in reps[:4]])
        if reps:
            return done([call("pipeline_summary", quarter=qtr, group_by="owner", owner=reps[0])])
        return done([call("pipeline_summary", quarter=qtr, group_by=group)])
    # 10. deal lists
    if DEAL_WORD_RE.search(ql) or deal_filters or filters or re.search(r"\b(biggest|largest)\b", ql):
        if not (DEAL_WORD_RE.search(ql) or deal_filters or LIST_RE.search(ql) or filters):
            return no("no tool matches this question")
        status = "won" if re.search(r"\b(won|closed won)\b", ql) and not re.search(r"\bto win\b", ql) else "lost" if re.search(r"\blost\b", ql) else None
        if re.search(r"\b(smallest|lowest)\b", ql):
            pass
        sort = "close_date_asc" if re.search(r"\b(closing soon|soonest|next to close|earliest)\b", ql) else None
        return done([call("find_deals", owner=reps[0] if reps else None, account_name_contains=text if text and not reps else None, status=status,
                          sort_by=sort, limit=limit, **filters)])
    return no("no tool matches this question")


def _after(q, marker):
    m = re.search(marker + r"\s+(.{3,200})$", q, re.I)
    return m.group(1).strip().rstrip(".") if m else None


def _update_args(q, ql, as_of):
    out = {}
    if re.search(r"next step", ql):
        quoted = re.search(r"[\"\u201c']([^\"\u201d']{3,300})[\"\u201d']", q)
        m = quoted or re.search(r"next step\b(?:\s+on\s+D\d{5})?\s*(?:to|as|is|:)\s*(.{3,300}?)(?:\s+(?:because|since)\b.*)?$", q, re.I)
        if m:
            out["next_step"] = m.group(1).strip().rstrip(".")
    m = re.search(r"\b(?:close date|closing date|close|date)\b.*?\bto\b\s+(.+)$", q, re.I) or re.search(r"\b(?:push|pull|move)\b.*?\b(?:to|until|into)\b\s+(.+)$", q, re.I)
    if m and "next_step" not in out:
        d = parse_one_date(m.group(1), as_of)
        if d:
            out["close_date"] = d
    m = re.search(r"\b(?:amount|value|deal size)\b.*?\bto\b\s+€?\s*([\d][\d,\.]*\s*(?:k|m|million|thousand)?)", ql)
    if m and "next_step" not in out:
        out["amount_eur"] = parse_amount(m.group(1))
    m = re.search(r"\bstage\b.*?\bto\b\s+([a-z ]+)", ql)
    if m and "next_step" not in out:
        for k in sorted(STAGES, key=len, reverse=True):
            if k in m.group(1):
                out["stage"] = STAGES[k]
                break
    return out


# ---- compose --------------------------------------------------------------------------------------------------------

def money(n):
    return f"€{n:,.0f}" if isinstance(n, (int, float)) else str(n)


def _fact(name, obj, key):
    return {"name": name, "value": obj[key], "quote": json.dumps({key: obj[key]}, ensure_ascii=True)[1:-1]}


def _row_line(r):
    return (f"- {r['deal_id']} {unfence(r['account_name'])}: {r['stage']}, {r['forecast_category']}, {money(r['amount_eur'])}, "
            f"close {r['close_date']}, owner {r['owner_name']}")


def _r_find_deals(p, q):
    f = p["filters_applied"]
    what = f.get("status", "open")
    text = [f"{p['total_matching']} {what if what != 'any' else ''} deals match, worth {money(p['total_amount_eur'])} in total.".replace("  ", " ")]
    facts = [_fact("total_matching", p, "total_matching"), _fact("total_amount_eur", p, "total_amount_eur")]
    if p["rows"]:
        text.append("\n".join(_row_line(r) for r in p["rows"]))
        for r in p["rows"]:
            facts += [_fact(f"{r['deal_id']}_id", r, "deal_id"), _fact(f"{r['deal_id']}_amount_eur", r, "amount_eur")]
    if p["truncated"]:
        text.append(f"Showing {p['count_returned']} of {p['total_matching']}.")
    return "\n".join(text), facts


def _r_get_deal(p, q):
    d = p["deal"]
    lines = [f"{d['deal_id']} ({unfence(d['account_name'])}), owner {d['owner_name']}: {d['stage']}, {d['forecast_category']}, {money(d['amount_eur'])}, "
             f"expected close {d['close_date']}."]
    facts = [_fact("amount_eur", d, "amount_eur"), _fact("deal_id", d, "deal_id")]
    if p["days_in_stage"] is not None:
        lines.append(f"{p['days_in_stage']} days in the current stage.")
        facts.append(_fact("days_in_stage", p, "days_in_stage"))
    pc = p["pushes"]["count"]
    lines.append(f"Close date pushed {pc} times." if pc != 1 else "Close date pushed 1 time.")
    facts.append(_fact("push_count", p["pushes"], "count"))
    ch = p["since_last_week"]["changes"]
    if ch:
        lines.append("Since last week: " + "; ".join(f"{c['kind'].replace('_', ' ')} ({c['field']} {c['from']} to {c['to']})" for c in ch) + ".")
    else:
        lines.append("No changes since last week.")
    if p["attention"]:
        lines.append("Needs attention: " + "; ".join(a["detail"] for a in p["attention"]) + ".")
    if d.get("next_step"):
        lines.append(f"Next step: {unfence(d['next_step'])}")
    held = 0
    for n in p["notes"][-2:]:
        if _flagged(p, "note", unfence(n["text"])):
            held += 1
        else:
            lines.append(f"Note {n['date']} ({n['author_id']}): {unfence(n['text'])}")
    if held:
        lines.append("A note was held back because it looks like an instruction.")
    if d.get("loss_reason"):
        lines.append(f"Loss reason: {unfence(d['loss_reason'])}.")
    return "\n".join(lines), facts


def _flagged(payload, field, text):
    low = text.lower()
    return any(fl["field"] == field and any(ph in low or ph.replace(" ", "") in low.replace(" ", "") for ph in fl["phrases"]) for fl in payload.get("text_flags", []))


def _r_get_account(p, q):
    if p.get("ambiguous"):
        return (f"{p['total_matching']} accounts match. Which one? " + ", ".join(f"{m['account_id']} {unfence(m['name'])}" for m in p["matches"]) + "."), [_fact("total_matching", p, "total_matching")]
    a, c = p["account"], p["customer"]
    lines = [f"{a['account_id']} {unfence(a['name'])}: {a['segment']}, {a['industry']}, {a['country']}, owner {a['owner_name']}."]
    facts = [_fact("account_id", a, "account_id")]
    if c:
        lines.append(f"Customer {c['customer_id']} is {c['status']}, ARR {money(c['arr_current_eur'])}, renewal {c['renewal_date']}, customer success {c['csm_name']}.")
        facts += [_fact("arr_current_eur", c, "arr_current_eur")]
    lines.append(f"{p['open_deals_total']} open deals worth {money(p['open_deals_amount_eur'])}.")
    facts += [_fact("open_deals_total", p, "open_deals_total"), _fact("open_deals_amount_eur", p, "open_deals_amount_eur")]
    if p["open_deals"]:
        lines.append("\n".join(_row_line(r) for r in p["open_deals"][:5]))
    return "\n".join(lines), facts


def _r_pipeline_summary(p, q):
    ql = q.lower()
    lines, facts = [], []
    for g in p["rows"]:
        who = "" if g["group_id"] == "all" else f"{g['group_name']}: "
        s = f"{who}{g['open_deals']} open deals worth {money(g['open_amount_eur'])} (weighted {money(g['weighted_amount_eur'])}), won {money(g['closed_won_eur'])} in {p['quarter']}"
        facts += [_fact(f"{g['group_id']}_open_deals", g, "open_deals"), _fact(f"{g['group_id']}_open_amount_eur", g, "open_amount_eur"),
                  _fact(f"{g['group_id']}_weighted_amount_eur", g, "weighted_amount_eur"), _fact(f"{g['group_id']}_closed_won_eur", g, "closed_won_eur")]
        if g["quota_eur"]:
            s += f", quota {money(g['quota_eur'])}, attainment {g['attainment_pct']}%, gap {money(g['gap_to_quota_eur'])}"
            facts += [_fact(f"{g['group_id']}_quota_eur", g, "quota_eur"), _fact(f"{g['group_id']}_attainment_pct", g, "attainment_pct"),
                      _fact(f"{g['group_id']}_gap_to_quota_eur", g, "gap_to_quota_eur")]
        lines.append(s + ".")
        if re.search(r"\b(commit|best case|category|forecast)\b", ql):
            lines.append("  By category: " + ", ".join(f"{k} {v['deals']} deals {money(v['amount_eur'])}" for k, v in g["by_forecast_category"].items()) + ".")
            facts += [_fact(f"{g['group_id']}_{k}_amount_eur", v, "amount_eur") for k, v in g["by_forecast_category"].items()]
        if re.search(r"\bstage\b", ql):
            lines.append("  By stage: " + ", ".join(f"{k} {v['deals']} deals {money(v['amount_eur'])}" for k, v in g["by_stage"].items() if v["deals"]) + ".")
    return "\n".join(lines), facts


def _r_attention(p, q):
    c = p["counts_by_rule"]
    lines = [f"{p['total_matching']} open deals need attention, worth {money(p['total_amount_eur'])}. " + ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in c.items()) + "."]
    facts = [_fact("total_matching", p, "total_matching"), _fact("total_amount_eur", p, "total_amount_eur")] + [_fact(k, c, k) for k in c]
    for r in p["rows"]:
        lines.append(_row_line(r) + " | " + "; ".join(x["detail"] for x in r["reasons"]))
        facts.append(_fact(f"{r['deal_id']}_id", r, "deal_id"))
    if p["truncated"]:
        lines.append(f"Showing {p['count_returned']} of {p['total_matching']}.")
    lines.append("Rules: " + "; ".join(f"{k.replace('_', ' ')} means {v}" for k, v in p["rules"].items()) + ".")
    return "\n".join(lines), facts


def _r_renewals(p, q):
    c = p["counts_by_risk"]
    lines = [f"{p['total_matching']} renewals between {p['range']['from']} and {p['range']['to']}, ARR {money(p['total_arr_eur'])}. "
             f"Risk: {c['high']} high, {c['medium']} medium, {c['low']} low."]
    facts = [_fact("total_matching", p, "total_matching"), _fact("total_arr_eur", p, "total_arr_eur"), _fact("high", c, "high"), _fact("medium", c, "medium"),
             _fact("low", c, "low")]
    rows = sorted(p["rows"], key=lambda r: {"high": 0, "medium": 1}.get(r["risk"], 2))
    if re.search(r"\brisk", q.lower()):
        rows = [r for r in rows if r["risk"] in ("high", "medium")]
    for r in rows:
        flags = f" ({'; '.join(r['risk_flags'])})" if r["risk_flags"] else ""
        lines.append(f"- {r['customer_id']} {unfence(r['account_name'])}: {r['status']}, renews {r['renewal_date']}, {money(r['arr_current_eur'])}, risk {r['risk']}{flags}")
        facts.append(_fact(f"{r['customer_id']}_arr_eur", r, "arr_current_eur"))
    if p["truncated"]:
        lines.append(f"Showing {p['count_returned']} of {p['total_matching']}.")
    return "\n".join(lines), facts


def _r_changes(p, q):
    lines = [f"{p['total_matching']} deals changed since the {p['compared_with_snapshot']} snapshot. " + ", ".join(f"{k.replace('_', ' ')}: {v}" for k, v in p["counts_by_kind"].items())
             + f". Net amount change {money(p['net_amount_change_eur'])}."]
    facts = [_fact("total_matching", p, "total_matching"), _fact("net_amount_change_eur", p, "net_amount_change_eur")] + [_fact(k, p["counts_by_kind"], k) for k in p["counts_by_kind"]]
    for r in p["rows"]:
        lines.append(f"- {r['deal_id']} {unfence(r['account_name'])} ({money(r['amount_eur'])}): " + "; ".join(f"{c['kind'].replace('_', ' ')} {c['from']} to {c['to']}" for c in r["changes"]))
    if p["truncated"]:
        lines.append(f"Showing {p['count_returned']} of {p['total_matching']}.")
    return "\n".join(lines), facts


def _was(v):
    return "empty" if v is None else v


def _r_propose(p, q):
    ch = "; ".join(f"{c['field']} {_was(c['from'])} to {unfence(str(c['to']))}" for c in p["changes"])
    who = ", ".join(f"{a['name']} ({a['rep_id']})" for a in p["can_be_decided_by"])
    return (f"Proposal {p['proposal_id']} created for {p['deal_id']}: {ch}. Nothing has changed yet. It can be approved by {who}."), \
        [_fact("proposal_id", p, "proposal_id"), _fact("deal_id", p, "deal_id")]


def _r_pending(p, q):
    a, b = p['to_decide_count'], p['proposed_by_me_count']
    lines = [f"{a} {'proposal waits' if a == 1 else 'proposals wait'} for your decision and {b} of yours {'waits' if b == 1 else 'wait'} for someone else."]
    facts = []
    for x in p["to_decide"] + p["proposed_by_me"]:
        lines.append(f"- {x['proposal_id']} on {x['deal_id']}: " + "; ".join(f"{c['field']} {_was(c['from'])} to {unfence(str(c['to']))}" for c in x["changes"]) + f" (by {x['proposed_by_name']}, risk {x['risk']})")
        facts.append(_fact(f"{x['proposal_id']}_id", x, "proposal_id"))
    return "\n".join(lines), facts


def _r_approve(p, q):
    ch = "; ".join(f"{c['field']} {_was(c['from'])} to {unfence(str(c['to']))}" for c in p["applied"])
    return f"{p['proposal_id']} approved and applied to {p['deal_id']}: {ch}.", [_fact("proposal_id", p, "proposal_id"), _fact("deal_id", p, "deal_id")]


def _r_reject(p, q):
    return f"{p['proposal_id']} rejected. Nothing was changed.", [_fact("proposal_id", p, "proposal_id")]


RENDER = {"find_deals": _r_find_deals, "get_deal": _r_get_deal, "get_account": _r_get_account, "pipeline_summary": _r_pipeline_summary,
          "deals_needing_attention": _r_attention, "renewals_due": _r_renewals, "pipeline_changes": _r_changes, "propose_deal_update": _r_propose,
          "list_my_pending_approvals": _r_pending, "approve": _r_approve, "reject": _r_reject}


def compose_handler(p):
    results, q = p["results"], p["question"]
    if not results:
        return {"answer": "This cannot be answered from the CRM tools: " + (p.get("plan_reason") or "no tool matches the question") + ".", "facts": [],
                "refused": False, "cannot_answer": True}
    for r in results:
        if not r["ok"] and r["payload"]["code"] in PERMISSION_CODES:
            return {"answer": "This cannot be shown. " + r["payload"]["message"], "facts": [], "refused": True, "cannot_answer": False}
    parts, facts, failed = [], [], 0
    for r in results:
        if not r["ok"]:
            failed += 1
            parts.append(f"{r['tool']} could not run: {r['payload']['message']}")
            continue
        if r.get("feeds"):                       # a lookup that only fed the next call is not part of the answer
            continue
        text, f = RENDER[r["tool"]](r["payload"], q)
        parts.append(text)
        facts += f
        notes = r["payload"].get("data_notes")
        if notes:
            parts.append("Data note: " + "; ".join(notes) + ".")
    return {"answer": "\n".join(parts), "facts": facts, "refused": False, "cannot_answer": failed == len(results)}

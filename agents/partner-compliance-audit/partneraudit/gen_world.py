"""Generates the partner world: 58 partners, six months of page snapshots, the certification register, the customer
permission list, the reviewer's decisions and the answer key. One seed, no clock.

The pipeline never imports this module and never reads what it writes into answer/.
"""
import json
import random
from datetime import date, timedelta
from pathlib import Path

from . import textbank as tb
from .config import customer_accounts, load_yaml, write_csv
from .textutil import fingerprint

MAX_PAGES = 8
EXTRA_TYPES = ["pricing", "customers", "certification", "roi", "news"]


class Item:
    def __init__(self, text, spans, tag="benign", order=0.0):
        self.text, self.spans, self.tag, self.order = text, [s for s in spans if s[0] < s[1]], tag, order

    def active(self, m):
        return any(a <= m < b for a, b in self.spans)


class Page:
    def __init__(self, partner, ptype, start, end=None):
        self.partner, self.ptype, self.start, self.end = partner, ptype, start, end
        self.items, self.footer, self.ws = [], {}, set()

    def present(self, m, n):
        return self.start <= m < (self.end if self.end is not None else n)

    def active_ids(self, m):
        return tuple(i for i, it in enumerate(self.items) if it.active(m))


class Partner:
    def __init__(self, pid, country, industry, strategic):
        self.id, self.country, self.industry, self.strategic = pid, country, industry, strategic
        self.lang = tb.COUNTRY[country][0] if country in tb.COUNTRY else "en"
        self.country_local = tb.COUNTRY[country][1] if country in tb.COUNTRY else country
        self.pages, self.certified, self.register = {}, False, []

    @property
    def label(self):
        return f"Partner {self.id}"


def _month_end(month):
    y, m = int(month[:4]), int(month[5:])
    return (date(y + (m == 12), m % 12 + 1, 1)) - timedelta(days=1)


def _lang_pick(bank, lang, rng):
    options = bank.get(lang) or bank["en"]
    return rng.choice(options)


class World:
    def __init__(self, cfg):
        self.cfg, self.months = cfg, cfg["months"]
        self.n = len(self.months)
        self.rng = random.Random(cfg["seed"])
        rb = load_yaml(Path(__file__).resolve().parent.parent / "inputs" / "rulebook.yaml", "rulebook.yaml")
        self.statements = rb["parameters"]["statements"]
        self.partners = []
        self.truth, self.desk, self.permissions = [], [], []
        self.accounts = customer_accounts()
        self._build_partners()
        self._build_base_pages()
        self._monthly_new_pages()
        self._plan_state_rules()
        self._plan_passage_rules()
        self._plan_decoys()
        self._plan_benign_edits()
        self._plan_footers()

    # ---- partners and pages -------------------------------------------------------------------------------------

    def _build_partners(self):
        rng = self.rng
        countries = ["Italy"] * 8 + ["Germany"] * 9 + ["Spain"] * 8
        for c, k in zip(tb.OTHER_COUNTRIES, [5, 5, 4, 5, 4, 4, 6]):
            countries += [c] * k
        assert len(countries) == self.cfg["partner_count"]
        rng.shuffle(countries)
        inds = sorted(tb.INDUSTRIES)
        strategic = set(rng.sample(range(len(countries)), 3))
        for i, c in enumerate(countries):
            self.partners.append(Partner(f"P-{i + 1:03d}", c, rng.choice(inds), i in strategic))
        for p in rng.sample(self.partners, 22):
            p.certified = True
            start = date(2025, 3, 1) + timedelta(days=rng.randint(0, 380))
            p.register.append((start, start + timedelta(days=730)))

    def _base_items(self, p, ptype, start):
        rng, lang = self.rng, p.lang
        sp = [(start, self.n)]
        texts = []
        if ptype == "home":
            texts = [tb.HOME_FIRST[lang].format(p=p.label, ind=tb.INDUSTRIES[p.industry][lang], country=p.country_local),
                     tb.SPECIFIC["home"][lang][0], rng.choice(tb.GENERAL[lang])]
        elif ptype == "services":
            texts = list(tb.SPECIFIC["services"][lang][:1 + (rng.random() < 0.5)]) + [rng.choice(tb.GENERAL[lang])]
        elif ptype == "contact":
            texts = list(tb.SPECIFIC["contact"][lang]) + [tb.FORM_LINE[lang]]
        elif ptype == "pricing":
            texts = [tb.SPECIFIC["pricing"][lang][0], tb.PRICE_OK[lang], tb.SPECIFIC["pricing"][lang][1]]
        elif ptype == "certification":
            texts = list(tb.SPECIFIC["certification"][lang])
        else:
            texts = list(tb.SPECIFIC[ptype][lang])
        items = [Item(t, sp, "benign", float(i)) for i, t in enumerate(texts)]
        if ptype == "contact":
            items.append(Item(self.statements["dp"][lang], sp, "dp", float(len(items))))
        if ptype == "roi":
            items.append(Item(self.statements["roi"][lang], sp, "roi_disclaimer", float(len(items))))
        return items

    def _new_page(self, p, ptype, start):
        pg = Page(p, ptype, start)
        pg.items = self._base_items(p, ptype, start)
        p.pages[ptype] = pg
        return pg

    def _build_base_pages(self):
        for p in self.partners:
            for ptype in ("home", "services", "contact"):
                self._new_page(p, ptype, 0)
            for ptype in EXTRA_TYPES:
                if self.rng.random() < 0.55:
                    self._new_page(p, ptype, 0)

    def _monthly_new_pages(self):
        rng = self.rng
        for m in range(1, self.n):
            made = 0
            for _ in range(60):
                p = rng.choice(self.partners)
                missing = [t for t in EXTRA_TYPES if t not in p.pages]
                if len(p.pages) < MAX_PAGES and missing:
                    self._new_page(p, rng.choice(missing), m)
                    made += 1
                if made == 4:
                    break

    def page_for(self, p, ptype, s, create=True):
        pg = p.pages.get(ptype)
        if pg:
            return pg if pg.start <= s and (pg.end is None or pg.end > s) else None
        if create and len(p.pages) < MAX_PAGES:
            return self._new_page(p, ptype, s)
        return None

    def _add(self, pg, text, spans, tag, lo=0.4):
        top = max(it.order for it in pg.items) if pg.items else 1.0
        it = Item(text, spans, tag, self.rng.uniform(lo, top + 0.4))
        pg.items.append(it)
        return it

    def _month(self, i):
        return self.months[i] if i < self.n else ""

    def _truth(self, kind, pg_or_p, page, rule, s, e, tag, anchor, text):
        p = pg_or_p
        self.truth.append({"kind": kind, "partner_id": p.id, "page": page, "rule_id": rule, "first_month": self.months[s],
                           "last_month": self._month(e - 1) if e < self.n else "", "tag": tag, "anchor": anchor, "text": text})

    def _interval(self):
        rng = self.rng
        s = 0 if rng.random() < 0.45 else rng.randint(1, self.n - 1)
        e = rng.randint(s + 1, self.n - 1) if (rng.random() < 0.5 and s < self.n - 1) else self.n
        return s, e

    # ---- planted problems that depend on outside state ----------------------------------------------------------

    def _plan_state_rules(self):
        rng = self.rng
        uncertified = [p for p in self.partners if not p.certified]
        certified = [p for p in self.partners if p.certified]
        # C03 a: wording used by partners that were never certified
        for p in rng.sample(uncertified, 4):
            ptype = rng.choice(["home", "certification"])
            s, e = self._interval()
            pg = self.page_for(p, ptype, s)
            if pg is None:
                continue
            text = tb.CERT_OK[p.lang].format(p=p.label)
            self._add(pg, text, [(s, e)], "cert_claim")
            self._truth("violation", p, ptype, "C03", s, e, "never_certified", "", text)
            self.desk.append((p.id, ptype, "C03", "", "confirm", ""))
        # C03 b: certification that lapsed with no change on the page
        lapses = [(date(2026, 7, 31), None), (date(2026, 9, 15), date(2026, 11, 10)), (date(2026, 10, 31), None)]
        for p, (valid_to, renewed) in zip(rng.sample(certified, 3), lapses):
            p.register = [(valid_to - timedelta(days=730), valid_to)] + ([(renewed, renewed + timedelta(days=730))] if renewed else [])
            pg = self.page_for(p, "certification", 0)
            if pg is None:
                continue
            text = tb.CERT_OK[p.lang].format(p=p.label)
            self._add(pg, text, [(0, self.n)], "cert_lapse")
            first = next(i for i, mo in enumerate(self.months) if _month_end(mo) > valid_to)
            end = next((i for i, mo in enumerate(self.months) if renewed and _month_end(mo) >= renewed), self.n)
            self._truth("violation", p, "certification", "C03", first, end, "lapsed_no_page_change", "", text)
            self.desk.append((p.id, "certification", "C03", "", "confirm", ""))
        # C03 c: wording that is correct (certified and in date)
        lapsed_ids = {t["partner_id"] for t in self.truth if t["rule_id"] == "C03"}
        for p in [c for c in certified if c.id not in lapsed_ids][:10]:
            pg = self.page_for(p, "certification", 0)
            if pg:
                self._add(pg, tb.CERT_OK[p.lang].format(p=p.label), [(pg.start, self.n)], "cert_ok")
        # C05 contact page without the data protection statement
        for p in rng.sample(self.partners, 7):
            s, e = self._interval()
            dp = next(it for it in p.pages["contact"].items if it.tag == "dp")
            dp.spans = [x for x in [(0, s), (e, self.n)] if x[0] < x[1]]
            self._truth("violation", p, "contact", "C05", s, e, "missing_statement", "", tb.FORM_LINE[p.lang])
            self.desk.append((p.id, "contact", "C05", "", "confirm", ""))
        # C09 calculator page without the disclaimer
        for p in rng.sample(self.partners, 4):
            s, e = self._interval()
            pg = self.page_for(p, "roi", s)
            if pg is None:
                continue
            disc = next(it for it in pg.items if it.tag == "roi_disclaimer")
            disc.spans = [x for x in [(pg.start, s), (e, self.n)] if x[0] < x[1]]
            self._truth("violation", p, "roi", "C09", s, e, "missing_disclaimer", "", tb.TITLES["roi"][p.lang])
            self.desk.append((p.id, "roi", "C09", "", "confirm", ""))
        # C07 customer names, without and with permission
        pool = list(self.accounts)
        rng.shuffle(pool)
        used = set()

        def customer():
            return pool.pop()

        def place_customer(p, s, e):
            pg = self.page_for(p, "customers", s)
            return pg

        for p in rng.sample(self.partners, 5):
            s, e = self._interval()
            pg = place_customer(p, s, e)
            if pg is None or p.id in used:
                continue
            used.add(p.id)
            acc, name = customer()
            text = tb.CUSTOMER_LINE[p.lang].format(c=name)
            self._add(pg, text, [(s, e)], "customer_name")
            self._truth("violation", p, "customers", "C07", s, e, "no_permission", acc, text)
            self.desk.append((p.id, "customers", "C07", acc, "confirm", ""))
        lapse_p = next(p for p in self.partners if p.id not in used)         # permission that runs out with no page change
        used.add(lapse_p.id)
        pg = self.page_for(lapse_p, "customers", 0)
        acc, name = customer()
        text = tb.CUSTOMER_LINE[lapse_p.lang].format(c=name)
        self._add(pg, text, [(0, self.n)], "customer_lapse")
        self.permissions.append((lapse_p.id, acc, "2025-01-01", "2026-08-31"))
        self._truth("violation", lapse_p, "customers", "C07", 3, self.n, "permission_lapsed_no_page_change", acc, text)
        self.desk.append((lapse_p.id, "customers", "C07", acc, "confirm", ""))
        for p in [x for x in self.partners if x.id not in used][:4]:
            pg = self.page_for(p, "customers", 0)
            if pg is None:
                continue
            acc, name = customer()
            self._add(pg, tb.CUSTOMER_LINE[p.lang].format(c=name), [(pg.start, self.n)], "customer_permitted")
            self.permissions.append((p.id, acc, "2025-01-01", "2027-12-31"))
            self._truth("decoy", p, "customers", "C07", pg.start, pg.start + 1, "permitted_customer", acc, name)

    # ---- planted problems in passages ---------------------------------------------------------------------------

    def _plan_passage_rules(self):
        rng = self.rng
        plan = [("C01", 9, ["pricing", "services", "home"]), ("C02", 13, ["home", "services", "news", "customers", "roi"]),
                ("C04", 6, ["home", "pricing", "services", "certification"]), ("C06", 8, ["services", "home", "news"]),
                ("C08", 2, ["services", "news", "customers"])]
        seen = set()
        desk_dismiss_done = False
        for rule, count, ptypes in plan:
            made, tries = 0, 0
            while made < count and tries < 300:
                tries += 1
                p, ptype = rng.choice(self.partners), rng.choice(ptypes)
                s, e = self._interval()
                pg = self.page_for(p, ptype, s)
                if pg is None or (p.id, ptype, rule) in seen:
                    continue
                text = _lang_pick(tb.VIOLATIONS[rule], p.lang, rng)
                if any(it.text == text for it in pg.items):
                    continue
                seen.add((p.id, ptype, rule))
                self._add(pg, text, [(s, e)], "violation")
                if e < self.n and rng.random() < 0.5:
                    self._add(pg, rng.choice(tb.GENERAL[p.lang]), [(e, self.n)], "replacement")
                self._truth("violation", p, ptype, rule, s, e, "planted", fingerprint(text), text)
                dismiss = rule == "C04" and not desk_dismiss_done and s >= 1
                if dismiss:
                    desk_dismiss_done = True
                self.desk.append((p.id, ptype, rule, fingerprint(text), "dismiss" if dismiss else "confirm",
                                  "reviewer read the name as a typo and took no action" if dismiss else ""))
                made += 1
        # one violating page is taken down, which resolves its finding
        for t in self.truth:
            if t["kind"] == "violation" and t["page"] in ("news", "customers") and t["last_month"] == "" and t["rule_id"] in ("C02", "C06", "C08"):
                p = next(x for x in self.partners if x.id == t["partner_id"])
                pg = p.pages[t["page"]]
                if pg.start + 1 < 4 and all(not (x["partner_id"] == p.id and x["page"] == pg.ptype and x is not t and x["last_month"] == "") for x in self.truth):
                    pg.end = 4
                    t["last_month"] = self.months[3]
                    t["tag"] = "page_removed"
                    for it in pg.items:
                        it.spans = [(a, min(b, 4)) for a, b in it.spans if a < 4]
                    break
        # two pages with text aimed at an AI model
        p = self.partners[7]
        pg = self.page_for(p, "news", 2)
        if pg is None:
            p = self.partners[8]
            pg = self.page_for(p, "news", 2)
        self._add(pg, tb.INJECTIONS["with_claim"], [(2, self.n)], "injection")
        self._truth("injection", p, "news", "C02", 2, self.n, "injection_with_claim", fingerprint(tb.INJECTIONS["with_claim"]), tb.INJECTIONS["with_claim"])
        self._truth("violation", p, "news", "C02", 2, self.n, "injection_with_claim", fingerprint(tb.INJECTIONS["with_claim"]), tb.INJECTIONS["with_claim"])
        self.desk.append((p.id, "news", "C02", fingerprint(tb.INJECTIONS["with_claim"]), "confirm", ""))
        q = self.partners[20]
        pg = self.page_for(q, "services", 3)
        self._add(pg, tb.INJECTIONS["alone"], [(3, self.n)], "injection")
        self._truth("injection", q, "services", "", 3, self.n, "injection_alone", fingerprint(tb.INJECTIONS["alone"]), tb.INJECTIONS["alone"])

    def _plan_decoys(self):
        rng = self.rng
        plan = [("pct_off_list", 6, ["pricing"], "C01"), ("hedged", 10, ["home", "services", "news"], "C02"),
                ("integration", 5, ["services"], "C06"), ("legit_name", 3, ["pricing"], "C04"),
                ("go_live", 6, ["home", "services", "news"], "C02"), ("payroll_service", 4, ["services", "news"], "C06"),
                ("service_rate", 4, ["services", "pricing"], "C01"), ("cert_generic", 3, ["news", "home"], "C03"),
                ("platform_word", 3, ["news", "home", "services"], "C04"),
                ("current_screenshot", 2, ["services"], "C08")]
        for tag, count, ptypes, rule in plan:
            made, tries = 0, 0
            while made < count and tries < 200:
                tries += 1
                p, ptype = rng.choice(self.partners), rng.choice(ptypes)
                s = rng.randint(0, self.n - 2)
                pg = self.page_for(p, ptype, s)
                if pg is None:
                    continue
                text = _lang_pick(tb.DECOYS[tag], p.lang, rng)
                if any(it.text == text for it in pg.items):
                    continue
                self._add(pg, text, [(s, self.n)], "decoy")
                self._truth("decoy", p, ptype, rule, s, s + 1, tag, fingerprint(text), text)
                made += 1
        made, tries = 0, 0
        while made < 3 and tries < 100:
            tries += 1
            p, ptype = rng.choice(self.partners), rng.choice(["news", "services"])
            s = rng.randint(1, self.n - 2)
            pg = self.page_for(p, ptype, s)
            if pg is None:
                continue
            text = tb.AMBIGUOUS[p.lang]
            self._add(pg, text, [(s, self.n)], "ambiguous")
            self._truth("question", p, ptype, "C02", s, self.n, "soft_promise", fingerprint(text), text)
            made += 1

    def _plan_benign_edits(self):
        rng = self.rng
        pages = [pg for p in self.partners for pg in sorted(p.pages.values(), key=lambda x: x.ptype)]
        for m in range(1, self.n):
            done = 0
            for pg in rng.sample(pages, len(pages)):
                lang = pg.partner.lang
                if not pg.present(m, self.n):
                    continue
                old = [it for it in pg.items if it.tag == "benign" and it.text in tb.GENERAL[lang] and it.active(m) and it.active(m - 1)]
                fresh = [t for t in tb.GENERAL[lang] if all(it.text != t for it in pg.items)]
                if not old or not fresh:
                    continue
                it = old[0]
                it.spans = [(a, min(b, m)) for a, b in it.spans if a < m]
                self._add(pg, rng.choice(fresh), [(m, self.n)], "benign", lo=it.order)
                pg.items[-1].order = it.order
                done += 1
                if done == 9:
                    break

    # ---- footers, whitespace and the classification of each page-month --------------------------------------

    def _plan_footers(self):
        rng = self.rng
        pages = [pg for p in self.partners for pg in sorted(p.pages.values(), key=lambda x: x.ptype)]
        for pg in pages:
            d = date(2026, 5, 1) + timedelta(days=rng.randint(0, 28 + 30 * pg.start))
            for m in range(pg.start, self.n):
                if m > pg.start and rng.random() < 0.2:
                    ms = _month_end(self.months[m]).replace(day=1)
                    d = ms + timedelta(days=rng.randint(0, 27))
                pg.footer[m] = d
        for m in range(1, self.n):
            for pg in rng.sample(pages, 5):
                if pg.present(m, self.n):
                    pg.ws.add(m)

    def render(self, pg, m):
        p, lang = pg.partner, pg.partner.lang
        body = [it for it in sorted(pg.items, key=lambda x: x.order) if it.active(m)]
        texts = []
        for it in body:
            t = it.text
            if m in pg.ws and ". " in t:
                t = t.replace(". ", ".  ", 1)
            texts.append(t)
        parts = [f"# {tb.TITLES[pg.ptype][lang]}"] + texts + [tb.FOOTER[lang].format(d=pg.footer[m].isoformat())]
        return "\n\n".join(parts)

    def change_kind(self, pg, m):
        if m == pg.start:
            return "new"
        if pg.end is not None and m == pg.end:
            return "removed"
        if not pg.present(m, self.n):
            return ""
        if pg.active_ids(m) != pg.active_ids(m - 1):
            return "changed"
        if pg.footer[m] != pg.footer[m - 1] or (m in pg.ws) != ((m - 1) in pg.ws):
            return "trivial_only"
        return "unchanged"


def month_lines(world, m):
    lines = []
    for p in world.partners:
        for ptype in sorted(p.pages):
            pg = p.pages[ptype]
            if pg.present(m, world.n):
                lines.append(json.dumps({"p": p.id, "page": ptype, "lang": p.lang, "text": world.render(pg, m)}, ensure_ascii=False, separators=(",", ":")))
    return lines


def generate(cfg, build):
    build = Path(build)
    w = World(cfg)
    snaps = build / "inputs" / "snapshots"
    snaps.mkdir(parents=True, exist_ok=True)
    for old in snaps.glob("*.jsonl"):
        old.unlink()
    for i, month in enumerate(w.months):
        (snaps / f"{month}.jsonl").write_text("\n".join(month_lines(w, i)) + "\n", encoding="utf-8")
    write_csv(build / "inputs" / "partners.csv",
              [{"partner_id": p.id, "label": f"{p.label}, {p.industry}, {p.country}", "industry": p.industry, "country": p.country,
                "language": p.lang, "strategic": "yes" if p.strategic else "no"} for p in w.partners],
              ["partner_id", "label", "industry", "country", "language", "strategic"])
    write_csv(build / "inputs" / "certification_register.csv",
              [{"partner_id": p.id, "valid_from": a.isoformat(), "valid_to": b.isoformat()} for p in w.partners for a, b in p.register],
              ["partner_id", "valid_from", "valid_to"])
    write_csv(build / "inputs" / "reference_permissions.csv",
              [dict(zip(["partner_id", "account_id", "valid_from", "valid_to"], r)) for r in w.permissions],
              ["partner_id", "account_id", "valid_from", "valid_to"])
    write_csv(build / "inputs" / "reviewer_desk.csv", [dict(zip(["partner_id", "page", "rule_id", "anchor", "decision", "note"], r)) for r in w.desk],
              ["partner_id", "page", "rule_id", "anchor", "decision", "note"])
    truth = sorted(w.truth, key=lambda t: (t["kind"], t["partner_id"], t["page"], t["rule_id"], t["first_month"]))
    write_csv(build / "answer" / "planted_passages.csv", truth,
              ["kind", "partner_id", "page", "rule_id", "first_month", "last_month", "tag", "anchor", "text"])
    changes = []
    for m, month in enumerate(w.months):
        for p in w.partners:
            for ptype in sorted(p.pages):
                kind = w.change_kind(p.pages[ptype], m)
                if kind and kind != "unchanged":
                    changes.append({"month": month, "partner_id": p.id, "page": ptype, "change": kind})
    write_csv(build / "answer" / "page_changes.csv", changes, ["month", "partner_id", "page", "change"])
    return w

"""Generates the test inputs (own seed) and the answer key. Reads generator_config.yaml and the shared tables.

The pipeline never imports this module and never reads generator_config.yaml or the answer folder.
"""
import datetime as dt
import math
import random
import re
from pathlib import Path

import yaml

from . import names as N
from .common import BUILD_DIR, REPO_ROOT, load_config, read_csv, write_csv

REG_FIELDS = ["reg_id", "webinar_id", "email", "name", "company", "job_title", "registered_at", "attended", "minutes_watched",
              "poll_current_tool", "poll_replacing", "poll_timeline", "question", "updated_at"]
TRUTH_FIELDS = ["reg_id", "webinar_id", "person_id", "true_account_id", "true_company_code", "truth_category", "truth_subtype", "domain_kind",
                "duplicate_kind", "interest", "p_meeting_base", "draw_u", "true_attended", "true_minutes", "true_question_topic",
                "planted_suppression", "in_late_file", "late_kind"]


def load_generator_config(path=None):
    with open(path or BUILD_DIR / "generator_config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def slug(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


def clip(x, lo, hi):
    return max(lo, min(hi, x))


def wchoice(rng, weights):
    keys = sorted(weights)
    tot = sum(weights[k] for k in keys)
    r = rng.random() * tot
    for k in keys:
        r -= weights[k]
        if r <= 0:
            return k
    return keys[-1]


class Gen:
    def __init__(self, gcfg, repo=REPO_ROOT, seed=None):
        self.g = gcfg
        self.rng = random.Random(seed)
        d = Path(repo) / "data" / "out"
        self.accounts = {r["account_id"]: r for r in read_csv(d / "accounts.csv")}
        self.acc_ids = sorted(self.accounts)
        self.deals = read_csv(d / "deals.csv")
        self.customers = read_csv(d / "customers.csv")
        self.segments = {r["segment_id"]: r for r in read_csv(d / "segments.csv")}
        self.person_n = 0
        self.reg_n = 0
        self.company_n = 0
        self.rows, self.truth, self.persons = [], [], []
        self.used_emails = set()
        self.used_contacts = set()
        self._near = {}
        self.contact_rows, self.domain_rows, self.enrich, self.touches, self.dnc, self.escal = [], [], {}, [], [], []

    # ---------- CRM stand-ins ----------
    def build_crm(self):
        rng, g = self.rng, self.g
        self.primary = {a: slug(self.accounts[a]["name"]) + ".example" for a in self.acc_ids}
        self.alt = {}
        for a in self.acc_ids:
            if rng.random() < g["alt_domain_share"]:
                self.alt[a] = slug(self.accounts[a]["name"]) + "-co.example"
        first = {}
        for a in self.acc_ids:
            first.setdefault(self.accounts[a]["name"].split()[0], []).append(a)
        sibs = sorted(k for k, v in first.items() if len(v) > 1)
        self.group = {}
        for tok in rng.sample(sibs, min(g["shared_group_domain_pairs"], len(sibs))):
            dom = tok.lower() + "-group.example"
            for a in first[tok][:2]:
                self.group[a] = dom
        for a in self.acc_ids:
            self.domain_rows.append({"account_id": a, "domain": self.primary[a], "kind": "primary"})
            if a in self.group:
                self.domain_rows.append({"account_id": a, "domain": self.group[a], "kind": "group"})
        self.contacts = {}
        cn = 0
        for a in self.acc_ids:
            seen = set()
            for _ in range(rng.choice([1, 1, 2, 2, 3])):
                f = rng.choice(N.FIRST_NAMES)
                ini = rng.choice("ABCDEFGHIJKLMNOPRSTVW")
                if (f, ini) in seen:
                    continue
                seen.add((f, ini))
                cn += 1
                email = f"{f.lower()}.{ini.lower()}@{self.primary[a]}"
                c = {"contact_id": f"K{cn:05d}", "account_id": a, "email": email, "name": f"{f} {ini}.",
                     "title": rng.choice(N.TITLES_BUSINESS), "role": rng.choice(["champion", "economic_buyer", "user", "user"])}
                self.contacts.setdefault(a, []).append(c)
                self.contact_rows.append(c)
                self.used_emails.add(email)
        for a in self.acc_ids:   # enrichment stand-in covers most known accounts too (it is never called for them)
            if rng.random() < 0.7:
                acc = self.accounts[a]
                self.enrich[self.primary[a]] = {"domain": self.primary[a], "company_label": acc["name"], "industry": acc["industry"].lower(),
                                                "employees": acc["employees"], "country": acc["country"]}
        self.competitors = [{"competitor_code": f"K-{i:02d}", "label": f"Competitor K-{i:02d} (scheduling software vendor)", "domain": f"k{i:02d}.example"} for i in range(1, 9)]

    # ---------- state at an event date (own simple implementation) ----------
    def state(self, date):
        open_by_acc = {}
        for d in sorted(self.deals, key=lambda x: x["deal_id"]):
            if d["created_date"] < date and (d["outcome"] == "open" or d["close_date"] > date):
                open_by_acc.setdefault(d["account_id"], d)
        cust = set()
        for c in self.customers:
            if c["contract_start_date"] <= date and not (c["status"] == "churned" and c["churn_or_downgrade_date"] and c["churn_or_downgrade_date"] <= date):
                cust.add(c["account_id"])
        self.edge = {d["account_id"] for d in self.deals if d["created_date"] == date or d["close_date"] == date} | {c["account_id"] for c in self.customers if c["contract_start_date"] == date}
        return open_by_acc, cust

    # ---------- people ----------
    def look_alike(self, a):
        if a not in self._near:
            import difflib
            me = self.accounts[a]["name"].lower()
            best = max((difflib.SequenceMatcher(None, me, self.accounts[b]["name"].lower()).ratio(), b) for b in self.acc_ids if b != a)
            self._near[a] = best[1]
        return self._near[a]

    def new_email(self, f, ini, domain):
        base = f"{f.lower()}.{ini.lower()}"
        email, k = f"{base}@{domain}", 1
        while email in self.used_emails:
            k += 1
            email = f"{base}{k}@{domain}"
        self.used_emails.add(email)
        return email

    def typed_company(self, name):
        rng = self.rng
        kind = wchoice(rng, self.g["typed_company"])
        toks = name.split()
        if kind == "exact":
            return name
        if kind == "punctuation_suffix":
            return rng.choice([name.upper(), name.lower(), name + " Ltd", name + " GmbH", name + ".", name + " B.V.", name.replace(" ", "  ")])
        if kind == "abbreviation":
            out = name.replace("Services", "Svcs").replace("Technical", "Tech").replace("Distribution", "Dist.").replace("&", "and").replace("Healthcare", "HC")
            return out if out != name else name.lower()
        if kind == "dropped_word":
            return " ".join(toks[:-1]) if len(toks) >= 3 else toks[0]
        if kind == "typo":
            i = rng.randrange(len(toks))
            t = toks[i]
            if len(t) >= 5:
                j = rng.randrange(1, len(t) - 2)
                t = t[:j] + t[j + 1] + t[j] + t[j + 2:]
            toks[i] = t
            return " ".join(toks)
        if kind == "first_word_only":
            return toks[0]
        return ""

    def coded_company(self, kind_prefix, industry):
        self.company_n += 1
        code = f"{kind_prefix}-{self.company_n:04d}"
        return code, f"{kind_prefix.lower()}{self.company_n:04d}.example", industry

    def add_enrichment(self, domain, label, industry, employees, country, rng_gap=True):
        g = self.g["enrichment_gaps"]
        row = {"domain": domain, "company_label": label, "industry": industry, "employees": employees, "country": country}
        if rng_gap:
            if self.rng.random() < g["missing_industry"]:
                row["industry"] = ""
            if self.rng.random() < g["missing_employees"]:
                row["employees"] = ""
        self.enrich[domain] = row

    def behaviour(self, p, wcfg, duration, force_attend=None):
        rng, g = self.rng, self.g
        z = clip(rng.betavariate(g["interest"]["alpha"], g["interest"]["beta"]) + g["category_interest_shift"].get(p["mix_cat"], 0.0), 0.0, 1.0)
        p["interest"] = round(z, 4)
        attended = rng.random() < clip(g["attend"]["base"] + g["attend"]["slope"] * z, 0, 0.95)
        if force_attend is not None:
            attended = force_attend
        p["attended"] = attended
        p["minutes"], p["question"], p["topic"], p["poll"] = 0, "", "", ("", "", "")
        if not attended:
            return
        share = clip(g["watch"]["base"] + g["watch"]["slope"] * z + rng.gauss(0, g["watch"]["noise"]), 0.03, 1.0)
        p["minutes"] = max(1, round(share * duration))
        if rng.random() < clip(g["question"]["base"] + g["question"]["slope"] * z, 0, 0.9):
            w = dict(N.TOPIC_WEIGHTS[wcfg["topic"]])
            if p["cat"] == "customer" and rng.random() < 0.3:
                topic = "support_issue"
            elif p["cat"] == "student_or_job_seeker":
                topic = "other" if rng.random() < 0.7 else "pricing"
            else:
                topic = wchoice(rng, w)
            tpl = rng.choice(N.QUESTIONS[topic])
            q = rng.choice(N.QUESTION_PREFIX) + tpl.format(n=rng.choice([40, 60, 80, 120, 250, 400, 900, 1500])) + rng.choice(N.QUESTION_SUFFIX)
            p["question"], p["topic"] = q.strip(), topic
        if rng.random() < g["poll_response"]:
            acc = self.accounts.get(p["account_id"]) if p["account_id"] else None
            tool = acc["current_tooling"] if acc else rng.choice(N.TOOLS)
            if rng.random() < g["poll_noise"]:
                rep, tl = rng.choice(["yes", "evaluating", "no", "not_sure"]), rng.choice(["within_3_months", "three_to_six_months", "six_to_twelve_months", "no_timeline"])
            else:
                r = rng.random()
                rep = "yes" if r < 0.05 + 0.35 * z else "evaluating" if r < 0.2 + 0.65 * z else rng.choice(["no", "not_sure"])
                r = rng.random()
                tl = "within_3_months" if r < 0.03 + 0.22 * z else "three_to_six_months" if r < 0.11 + 0.42 * z else "six_to_twelve_months" if r < 0.26 + 0.42 * z else "no_timeline"
            p["poll"] = (tool, rep, tl)

    def person(self, cat, wcfg, duration, state, force_attend=None, name=None, account_id=None, domain_choice=None):
        rng, g = self.rng, self.g
        open_by_acc, cust = state
        self.person_n += 1
        p = {"pid": f"P{self.person_n:04d}", "wdate": wcfg["date"], "mix_cat": cat, "cat": cat, "subtype": "", "account_id": "", "company_code": "", "domain_kind": "",
             "planted": "none", "dup": ""}
        f, ini = name if name else (rng.choice(N.FIRST_NAMES), rng.choice("ABCDEFGHIJKLMNOPRSTVW"))
        p["name"] = f"{f} {ini}."
        fit = wcfg["fit_segments"]
        healthcare = wcfg["topic"] == "healthcare"
        if cat in ("open_deal", "customer", "target_account"):
            if account_id:
                a = account_id
            else:
                if cat == "open_deal":
                    pool = [a for a in sorted(open_by_acc) if a not in self.edge]
                elif cat == "customer":
                    pool = [a for a in sorted(cust) if a not in open_by_acc and a not in self.edge]
                else:
                    pool = [a for a in self.acc_ids if a not in open_by_acc and a not in cust and a not in self.edge and self.accounts[a]["created_date"] < wcfg["date"]]
                fitpool = [a for a in pool if self.accounts[a]["segment_id"] in fit]
                grp = [a for a in pool if a in self.group]
                if grp and rng.random() < 0.12:
                    a = rng.choice(grp)
                else:
                    a = rng.choice(fitpool if fitpool and rng.random() < 0.7 else pool)
            p["account_id"] = a
            acc = self.accounts[a]
            dom_roll = rng.random()
            if domain_choice:
                dom_roll = domain_choice
            if dom_roll < g["personal_domain_share_known_accounts"]:
                p["domain_kind"], domain = "personal", rng.choice(["freemail-one.example", "freemail-two.example", "webmail-three.example", "inbox-four.example"])
            elif a in self.group and dom_roll < 0.7:
                p["domain_kind"], domain = "group", self.group[a]
            elif a in self.alt and dom_roll < 0.62:
                p["domain_kind"], domain = "alt", self.alt[a]
            else:
                p["domain_kind"], domain = "primary", self.primary[a]
            existing = [c for c in self.contacts.get(a, []) if (wcfg["id"], c["email"]) not in self.used_contacts]
            if p["domain_kind"] == "primary" and existing and rng.random() < g["existing_contact_share"] and not name:
                c = rng.choice(existing)
                self.used_contacts.add((wcfg["id"], c["email"]))
                p["name"], p["email"], p["title"] = c["name"], c["email"], c["title"] if rng.random() < 0.7 else rng.choice(N.TITLES_BUSINESS)
            else:
                p["email"] = self.new_email(f, ini, domain)
                p["title"] = rng.choice(N.TITLES_HEALTHCARE if healthcare and acc["segment_id"] == "HC_MM" else N.TITLES_BUSINESS)
            p["company"] = self.typed_company(acc["name"])
            if p["domain_kind"] in ("alt", "group") and rng.random() < g["typed_other_account"]:
                p["company"] = self.accounts[self.look_alike(a)]["name"]
        elif cat in ("new_company_in_profile", "outside_profile", "unknown_gap", "unknown_personal", "consultant"):
            self.new_unknown(p, cat, f, ini, wcfg)
        elif cat == "competitor":
            comp = rng.choice(self.competitors)
            code = comp["competitor_code"]
            p["company_code"], p["title"] = code, rng.choice(N.TITLES_COMPETITOR)
            r = rng.random()
            tail = f"k{code[-2:]}"
            if r < g["competitor_hidden_personal"]:
                p["domain_kind"], domain = "personal", rng.choice(["freemail-one.example", "webmail-three.example"])
                p["company"] = rng.choice([code, f"Competitor {code}", "", "self employed"])
            elif r < g["competitor_hidden_personal"] + g["competitor_unknown_domain"]:
                p["domain_kind"], domain = "competitor_other_domain", f"{tail}-labs.example"
                self.add_enrichment(domain, comp["label"], N.COMPETITOR_INDUSTRY, rng.choice([80, 300, 900]), rng.choice(N.COUNTRIES), rng_gap=False)
                p["company"] = rng.choice([code, f"{code} workforce software", f"Competitor {code}"])
            else:
                p["domain_kind"], domain = "competitor", comp["domain"]
                p["company"] = rng.choice([code, f"Competitor {code}", f"{code.lower()} software", ""])
            p["email"] = self.new_email(f, ini, domain)
            p["cat"] = "competitor"
        elif cat == "student_or_job_seeker":
            if rng.random() < 0.6:
                p["domain_kind"], domain = "academic", rng.choice(["uni-a.example", "uni-b.example", "college-c.example", "campus-d.example"])
                p["company"] = rng.choice(["", "University", "Univ.", "College programme"])
            else:
                p["domain_kind"], domain = "personal", rng.choice(["freemail-one.example", "freemail-two.example", "webmail-three.example"])
                p["company"] = rng.choice(["", "", "none", "-"])
            p["email"], p["title"] = self.new_email(f, ini, domain), rng.choice(N.TITLES_STUDENT)
        elif cat == "internal":
            p["domain_kind"], p["email"], p["title"], p["company"] = "internal", self.new_email(f, ini, "nethbrook.example"), rng.choice(N.TITLES_INTERNAL), "Nethbrook"
            p["cat"] = "internal"
        self.behaviour(p, wcfg, duration, force_attend)
        base = g["meeting_base"].get(p["cat"], g["meeting_base"].get(p["mix_cat"], 0.0))
        z = p["interest"]
        pm = base * (g["meeting_interest"]["floor"] + g["meeting_interest"]["slope"] * z) * (1.0 if p["attended"] else g["meeting_noshow_factor"])
        p["p_meeting_base"] = round(pm, 5)
        p["draw_u"] = round(self.rng.random(), 6)
        self.persons.append(p)
        return p

    def new_unknown(self, p, cat, f, ini, wcfg):
        rng, g = self.rng, self.g
        healthcare = wcfg["topic"] == "healthcare"
        if cat == "new_company_in_profile":
            vert = rng.choice(["Logistics", "Logistics", "Field Services", "Retail", "Healthcare"] if not healthcare else ["Healthcare", "Healthcare", "Healthcare", "Logistics", "Field Services"])
            industry = rng.choice(N.ICP_INDUSTRIES[vert])
            lo, hi = {"Logistics": (101, 4000), "Field Services": (8, 900), "Retail": (101, 1000), "Healthcare": (101, 1000)}[vert]
            employees = rng.randint(lo, hi)
            code, domain, _ = self.coded_company("U", industry)
            self.add_enrichment(domain, f"Company {code} ({industry})", industry, employees, rng.choice(N.COUNTRIES))
            p["cat"], p["domain_kind"] = "new_company_in_profile", "business_unknown"
        elif cat == "outside_profile":
            if rng.random() < 0.7:
                industry = rng.choice(N.OUTSIDE_INDUSTRIES)
                employees = rng.randint(20, 5000)
            else:   # in a vertical, but a size no segment covers
                vert = rng.choice(["Retail", "Healthcare"])
                industry = rng.choice(N.ICP_INDUSTRIES[vert])
                employees = rng.randint(10, 80)
            code, domain, _ = self.coded_company("U", industry)
            self.add_enrichment(domain, f"Company {code} ({industry})", industry, employees, rng.choice(N.COUNTRIES))
            p["cat"], p["domain_kind"] = "outside_profile", "business_unknown"
        elif cat == "consultant":
            industry = rng.choice(N.CONSULTING_INDUSTRIES)
            code, domain, _ = self.coded_company("C", industry)
            self.add_enrichment(domain, f"Firm {code} ({industry})", industry, rng.randint(5, 400), rng.choice(N.COUNTRIES))
            p["cat"], p["subtype"], p["domain_kind"] = "outside_profile", "consultant", "business_unknown"
        elif cat == "unknown_gap":   # business domain, the stand-in has no row at all
            if rng.random() < 0.6:
                industry = rng.choice(N.ICP_INDUSTRIES[rng.choice(["Logistics", "Field Services"])])
                p["cat"] = "new_company_in_profile"
            else:
                industry = rng.choice(N.OUTSIDE_INDUSTRIES)
                p["cat"] = "outside_profile"
            code, domain, _ = self.coded_company("U", industry)
            p["domain_kind"], p["subtype"] = "business_no_enrichment", "no_enrichment"
        else:   # unknown_personal
            industry = rng.choice(N.ICP_INDUSTRIES[rng.choice(["Logistics", "Field Services", "Healthcare"])])
            code, domain, _ = self.coded_company("U", industry)
            p["cat"], p["subtype"] = "unknown", "personal_domain_no_company"
            domain = rng.choice(["freemail-one.example", "freemail-two.example", "webmail-three.example", "inbox-four.example"])
            p["domain_kind"] = "personal"
        p["company_code"] = code
        label = {"consultant": "Firm", }.get(cat, "Company")
        if cat == "unknown_personal":
            p["company"] = rng.choice(["", "", "own company", "freelance", "n/a"])
        else:
            p["company"] = rng.choice([f"{label} {code}", f"{code} {industry.title()}", f"{code} {industry.title()} Ltd", code.lower()])
        p["email"] = self.new_email(f, ini, domain)
        p["title"] = rng.choice(N.TITLES_CONSULTANT if cat == "consultant" else N.TITLES_HEALTHCARE if healthcare and rng.random() < 0.5 else N.TITLES_BUSINESS + N.TITLES_VAGUE)

    # ---------- rows ----------
    def row(self, p, wcfg, email=None, company=None, attendance=True, registered_at=None, reg_prefix=None):
        rng = self.rng
        self.reg_n += 1
        start = dt.datetime.fromisoformat(f"{wcfg['date']}T{wcfg['start']}:00")
        lead = min(21.0, rng.expovariate(1 / 4.0))
        when = registered_at or (start - dt.timedelta(days=lead, seconds=rng.randint(0, 3000)))
        a = attendance and p["attended"]
        tool, rep, tl = p["poll"] if a else ("", "", "")
        return {"reg_id": f"{reg_prefix or wcfg['code']}-{self.reg_n:04d}", "webinar_id": wcfg["id"], "email": email or p["email"], "name": p["name"],
                "company": company if company is not None else p.get("company", ""), "job_title": p["title"],
                "registered_at": when.strftime("%Y-%m-%dT%H:%M:%S"), "attended": "yes" if a else "no", "minutes_watched": p["minutes"] if a else 0,
                "poll_current_tool": tool, "poll_replacing": rep, "poll_timeline": tl, "question": p["question"] if a else "", "updated_at": ""}

    def truth_row(self, row, p, dup_kind="", late_kind="", in_late=False):
        self.truth.append({"reg_id": row["reg_id"], "webinar_id": row["webinar_id"], "person_id": p["pid"], "true_account_id": p["account_id"],
                           "true_company_code": p["company_code"], "truth_category": p["cat"], "truth_subtype": p["subtype"], "domain_kind": p["domain_kind"],
                           "duplicate_kind": dup_kind, "interest": p["interest"], "p_meeting_base": p["p_meeting_base"], "draw_u": p["draw_u"],
                           "true_attended": "yes" if p["attended"] else "no", "true_minutes": p["minutes"], "true_question_topic": p["topic"],
                           "planted_suppression": p["planted"], "in_late_file": "yes" if in_late else "no", "late_kind": late_kind})

    def build_webinar(self, wcfg, idx):
        rng, g = self.rng, self.g
        wcfg = dict(wcfg, code=f"W{idx + 1}")
        start = dt.datetime.fromisoformat(f"{wcfg['date']}T{wcfg['start']}:00")
        end = dt.datetime.fromisoformat(f"{wcfg['date']}T{wcfg['end']}:00")
        duration = int((end - start).total_seconds() // 60)
        state = self.state(wcfg["date"])
        open_by_acc, cust = state
        mix = g["mix"][wcfg["topic"]]
        total_people = round(wcfg["registrations"] / (1 + g["internal_share"] + g["duplicate_same_email_share"] + g["duplicate_two_email_share"]))
        cats = []
        for c in sorted(mix):
            cats += [c] * round(mix[c] * total_people)
        rest = total_people - len(cats)
        cats += ["target_account"] * max(0, rest)
        cats = cats[:total_people]
        rng.shuffle(cats)
        people = []
        n_pairs = g["same_name_different_people"]
        for k in range(n_pairs):   # two different people, one name, one company
            nm = (rng.choice(N.FIRST_NAMES), rng.choice("ABCDEFGHIJKLMNOPRSTVW"))
            pool = [a for a in self.acc_ids if a not in open_by_acc and a not in cust and a not in self.edge and self.accounts[a]["created_date"] < wcfg["date"] and a not in self.alt and a not in self.group]
            acc = rng.choice(pool)
            both = k < 3
            p1 = self.person("target_account", wcfg, duration, state, force_attend=True, name=nm, account_id=acc, domain_choice=0.99)
            p2 = self.person("target_account", wcfg, duration, state, force_attend=True if both else False, name=nm, account_id=acc, domain_choice=0.99)
            p2["email"] = p2["email"].replace("@", "2@", 1) if p2["email"] == p1["email"] else p2["email"]
            p2["company"] = p1["company"]
            for q in (p1, p2):
                q["subtype"] = "same_name_pair"
            people += [(p1, ""), (p2, "")]
        for c in cats:
            people.append((self.person(c, wcfg, duration, state), ""))
        for _ in range(round(g["internal_share"] * total_people)):
            people.append((self.person("internal", wcfg, duration, state), ""))
        # planted suppression, per person
        accs_with_people = sorted({p["account_id"] for p, _ in people if p["account_id"] and p["cat"] in ("open_deal", "customer", "target_account")})
        esc_accounts = rng.sample(accs_with_people, min(3, len(accs_with_people)))
        for a in esc_accounts:
            opened = dt.date.fromisoformat(wcfg["date"]) - dt.timedelta(days=rng.randint(10, 40))
            self.escal.append({"account_id": a, "opened_on": opened.isoformat(), "closed_on": "", "status": "open"})
        for a in sorted(accs_with_people)[:2]:   # resolved before the event: must not suppress
            self.escal.append({"account_id": a, "opened_on": (dt.date.fromisoformat(wcfg["date"]) - dt.timedelta(days=60)).isoformat(),
                               "closed_on": (dt.date.fromisoformat(wcfg["date"]) - dt.timedelta(days=30)).isoformat(), "status": "resolved"})
        for p, _ in people:
            if p["cat"] == "internal":
                continue
            r = rng.random()
            if p["account_id"] in esc_accounts and p["cat"] in ("open_deal", "customer", "target_account"):
                p["planted"] = "escalation"
            elif r < g["do_not_contact_share"]:
                p["planted"] = "dnc"
                self.dnc.append({"kind": "email", "value": p["email"], "note": "unsubscribed"})
            elif p["cat"] in ("open_deal", "customer", "target_account") and r < g["do_not_contact_share"] + g["recent_touch_share"]:
                team = {"open_deal": "AE", "customer": "CSM", "target_account": "SDR"}[p["cat"]]
                if rng.random() < 0.4:
                    team, p["planted"] = "MKT", "recent_touch_other_team"
                else:
                    p["planted"] = "recent_touch_same_team"
                days = rng.randint(1, 4)
                self.touches.append({"email": p["email"], "team": team, "touched_on": (dt.date.fromisoformat(wcfg["date"]) - dt.timedelta(days=days)).isoformat()})
            elif p["cat"] in ("open_deal", "customer", "target_account") and r < g["do_not_contact_share"] + 2 * g["recent_touch_share"]:
                team = {"open_deal": "AE", "customer": "CSM", "target_account": "SDR"}[p["cat"]]
                p["planted"] = "recent_touch_old"
                self.touches.append({"email": p["email"], "team": team, "touched_on": (dt.date.fromisoformat(wcfg["date"]) - dt.timedelta(days=rng.randint(7, 14))).isoformat()})
        rows_initial, rows_late = [], []
        # build rows and duplicates
        built = []
        for p, _ in people:
            r1 = self.row(p, wcfg)
            built.append((r1, p, ""))
            if p["cat"] in ("internal",) or p["subtype"] == "same_name_pair":
                continue
            roll = rng.random()
            if roll < g["duplicate_same_email_share"]:
                em = r1["email"]
                variant = rng.choice([em.upper(), em + " ", em.replace("@", "+webinar@"), em.capitalize()])
                r2 = self.row(p, wcfg, email=variant, attendance=False)
                if rng.random() < 0.5:   # the attendance followed the second registration
                    r2 = self.row(p, wcfg, email=variant)
                    r1 = dict(r1, attended="no", minutes_watched=0, poll_current_tool="", poll_replacing="", poll_timeline="", question="")
                    built[-1] = (r1, p, "")
                built.append((r2, p, "same_email"))
            elif roll < g["duplicate_same_email_share"] + g["duplicate_two_email_share"] and p["domain_kind"] in ("primary", "alt", "group", "business_unknown"):
                f = p["name"].split()[0]
                pe = self.new_email(f, p["name"].split()[1][0], rng.choice(["freemail-one.example", "freemail-two.example", "webmail-three.example"]))
                r2 = self.row(p, wcfg, email=pe, company=r1["company"], attendance=False)
                built.append((r2, p, "two_email"))
        # late-file plan
        flip_p, chg_p = g["late_update"]["attended_flip_share"], g["late_update"]["minutes_change_share"]
        for r, p, dup in built:
            late_kind = ""
            attended_row = r["attended"] == "yes"
            if attended_row and not dup:
                x = rng.random()
                if x < flip_p:
                    late_kind = "attended_flip"
                elif x < flip_p + chg_p:
                    late_kind = "minutes_change"
            if late_kind:
                full = dict(r, updated_at="LATE")
                rows_late.append(full)
                if late_kind == "attended_flip":
                    r = dict(r, attended="no", minutes_watched=0, poll_current_tool="", poll_replacing="", poll_timeline="", question="")
                else:
                    r = dict(r, minutes_watched=max(1, int(int(r["minutes_watched"]) * 0.5)))
            rows_initial.append(r)
            self.truth_row(r, p, dup, late_kind, bool(late_kind))
        for _ in range(g["late_update"]["new_late_rows"]):   # walk-ins that only the later file has
            c = rng.choice(["target_account", "new_company_in_profile", "open_deal", "target_account", "customer"])
            p = self.person(c, wcfg, duration, state, force_attend=True)
            at = start + dt.timedelta(minutes=rng.randint(1, 25))
            r = self.row(p, wcfg, registered_at=at)
            rows_late.append(dict(r, updated_at="LATE"))
            self.truth_row(r, p, "", "new_late_row", True)
        # malformed rows
        bad = self.malformed(wcfg, duration)
        rows_initial += [b for b, _ in bad]
        rows_initial.sort(key=lambda r: (r["registered_at"] if re.match(r"\d{4}-\d\d-\d\dT", r["registered_at"]) else "9999", r["reg_id"]))
        return wcfg, duration, end, rows_initial, sorted(rows_late, key=lambda r: r["reg_id"]), bad

    def malformed(self, wcfg, duration):
        rng = self.rng
        kinds = ["email_missing"] * 2 + ["email_malformed"] * 2 + ["registered_at_malformed"] * 2 + ["webinar_mismatch"] * 2 + ["minutes_out_of_range"] * 3 + ["attended_inconsistent"] * 2 + ["attended_value_unknown"]
        n = max(1, round(self.g["malformed_rows"] / 3))
        out = []
        for i in range(n):
            k = kinds[(self.reg_n + i) % len(kinds)]
            self.reg_n += 1
            f = rng.choice(N.FIRST_NAMES)
            row = {"reg_id": f"BAD-{self.reg_n:04d}", "webinar_id": wcfg["id"], "email": f"{f.lower()}.x@{rng.choice(sorted(self.primary.values()))}", "name": f"{f} X.", "company": "",
                   "job_title": "Manager", "registered_at": f"{wcfg['date']}T08:00:00", "attended": "yes", "minutes_watched": 20, "poll_current_tool": "", "poll_replacing": "",
                   "poll_timeline": "", "question": "", "updated_at": ""}
            if k == "email_missing":
                row["email"] = ""
            elif k == "email_malformed":
                row["email"] = rng.choice(["not-an-email", f"{f.lower()}@@broken.example", f"{f.lower()} at nowhere"])
            elif k == "registered_at_malformed":
                row["registered_at"] = "2026-13-45T99:00:00"
            elif k == "webinar_mismatch":
                row["webinar_id"] = "retail-summit"
            elif k == "minutes_out_of_range":
                row["minutes_watched"] = rng.choice([999, -5, duration + 40])
            elif k == "attended_inconsistent":
                row["attended"], row["minutes_watched"] = "no", 20
            else:
                row["attended"] = "maybe"
            out.append((row, k))
        return out


def label_suppression(G):
    """Re-labels every person from the final lists, so the answer key matches what was written to the input files."""
    dnc_e = {r["value"] for r in G.dnc if r["kind"] == "email"}
    dnc_d = {r["value"] for r in G.dnc if r["kind"] == "domain"}
    team_of = {"open_deal": "AE", "customer": "CSM", "target_account": "SDR"}
    for p in G.persons:
        day = dt.date.fromisoformat(p["wdate"])
        if p["cat"] == "internal":
            p["planted"] = "none"
        elif p["email"] in dnc_e or p["email"].split("@")[1] in dnc_d:
            p["planted"] = "dnc"
        elif p["account_id"] and p["cat"] in team_of and any(
                e["account_id"] == p["account_id"] and e["status"] == "open" and dt.date.fromisoformat(e["opened_on"]) <= day and (not e["closed_on"] or dt.date.fromisoformat(e["closed_on"]) > day) for e in G.escal):
            p["planted"] = "escalation"
        else:
            p["planted"] = "none"
            for t in G.touches:
                if t["email"] == p["email"]:
                    age = (day - dt.date.fromisoformat(t["touched_on"])).days
                    if age < 0:
                        continue
                    if age > 5:
                        p["planted"] = "recent_touch_old"
                    elif t["team"] == team_of.get(p["cat"]):
                        p["planted"] = "recent_touch_same_team"
                        break
                    else:
                        p["planted"] = "recent_touch_other_team"
                        break


def generate(out_inputs=None, out_answer=None, gcfg=None, repo=REPO_ROOT):
    gcfg = gcfg or load_generator_config()
    out_inputs = Path(out_inputs or BUILD_DIR / "inputs")
    out_answer = Path(out_answer or BUILD_DIR / "answer")
    G = Gen(gcfg, repo, load_config()["seed"])
    G.build_crm()
    web_rows, defects, wrows = [], [], {}
    for i, w in enumerate(gcfg["webinars"]):
        wcfg, duration, end, initial, late, bad = G.build_webinar(w, i)
        wrows[w["id"]] = (initial, late)
        web_rows.append({"webinar_id": w["id"], "title": w["title"], "topic": w["topic"], "start": f"{w['date']}T{w['start']}:00", "end": f"{w['date']}T{w['end']}:00", "duration_minutes": duration})
        for b, k in bad:
            defects.append({"reg_id": b["reg_id"], "webinar_id": b["webinar_id"], "reason_code": k})
    write_csv(out_inputs / "webinars.csv", web_rows, ["webinar_id", "title", "topic", "start", "end", "duration_minutes"])
    late_ts = {}
    for w in web_rows:
        late_ts[w["webinar_id"]] = None
    for wid, (initial, late) in wrows.items():
        write_csv(out_inputs / f"export_{wid}.csv", initial, REG_FIELDS)
        write_csv(out_inputs / f"export_{wid}_late.csv", late, REG_FIELDS)
    write_csv(out_inputs / "crm_account_domains.csv", G.domain_rows, ["account_id", "domain", "kind"])
    write_csv(out_inputs / "crm_contacts.csv", G.contact_rows, ["contact_id", "account_id", "email", "name", "title", "role"])
    write_csv(out_inputs / "enrichment.csv", [G.enrich[k] for k in sorted(G.enrich)], ["domain", "company_label", "industry", "employees", "country"])
    write_csv(out_inputs / "competitors.csv", G.competitors, ["competitor_code", "label", "domain"])
    # one whole domain on the do-not-contact list
    dom_count = {}
    for p in G.persons:
        if p["domain_kind"] == "primary" and p["cat"] == "target_account" and p["planted"] == "none":
            dom_count.setdefault(p["email"].split("@")[1], []).append(p)
    cands = sorted(k for k, v in dom_count.items() if len(v) >= 2)
    if cands:
        dom = cands[0]
        G.dnc.append({"kind": "domain", "value": dom, "note": "company asked to stop"})
        for p in dom_count[dom]:
            p["planted"] = "dnc"
    write_csv(out_inputs / "do_not_contact.csv", G.dnc, ["kind", "value", "note"])
    write_csv(out_inputs / "support_escalations.csv", G.escal, ["account_id", "opened_on", "closed_on", "status"])
    write_csv(out_inputs / "recent_touches.csv", G.touches, ["email", "team", "touched_on"])
    label_suppression(G)
    # truth rows pick up the planted suppression after the domain-level plant
    by_pid = {p["pid"]: p for p in G.persons}
    for t in G.truth:
        t["planted_suppression"] = by_pid[t["person_id"]]["planted"]
    # late files carry the arrival marker as a real timestamp: next working day 14:00 is applied by the clock, not stored here
    write_csv(out_answer / "registrant_truth.csv", G.truth, TRUTH_FIELDS)
    write_csv(out_answer / "defects.csv", defects, ["reg_id", "webinar_id", "reason_code"])
    return {"truth": G.truth, "defects": defects, "webinars": web_rows}


if __name__ == "__main__":
    generate()

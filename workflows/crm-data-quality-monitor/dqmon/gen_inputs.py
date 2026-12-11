"""Builds the CRM export, 45 days of arrivals, scripted owner edits and admin decisions, and the answer key.

The answer key (answer/) is written here and read only by validation and tests. The pipeline never reads it.
All randomness comes from one seeded generator, and every loop runs over sorted ids.
"""
import csv
import difflib
import json
import math
import random
import re
from datetime import date, timedelta
from pathlib import Path

import yaml

from . import textnorm as tn
from .config import BUILD, repo_root
from .crmio import write_csv
from .schema import (ACCOUNT_COLS, ARRIVAL_COLS, CONTACT_COLS, DEAL_COLS, DECISION_COLS, EDIT_COLS, ENROL_COLS,
                     USER_COLS)

FIRST = ["Mira", "Ines", "Karel", "Lena", "Piotr", "Anika", "Joris", "Sana", "Matteo", "Elin", "Bruno", "Hana", "Luca",
         "Freya", "Nils", "Petra", "Davor", "Alma", "Rui", "Katja", "Ilan", "Marta", "Oskar", "Vera", "Dario", "Yara",
         "Emil", "Noor", "Teo", "Selma", "Kasper", "Livia", "Anton", "Zora", "Milan", "Aino", "Cato", "Dalia", "Enzo",
         "Fiona", "Gus", "Hedda", "Ivo", "Jana", "Kian", "Lotte", "Mads", "Nika", "Olek", "Pia"]
ROLES = [("Head of Operations", True), ("Chief Operating Officer", True), ("Finance Director", True),
         ("Operations Manager", False), ("Dispatch Coordinator", False), ("Scheduling Lead", False),
         ("Fleet Manager", False), ("IT Manager", False), ("HR Manager", False), ("Regional Manager", False),
         ("Workforce Planner", False), ("Depot Supervisor", False)]
CITIES = {"Austria": ["Vienna", "Graz", "Linz"], "Belgium": ["Brussels", "Antwerp", "Ghent"],
          "Denmark": ["Copenhagen", "Aarhus", "Odense"], "France": ["Paris", "Lyon", "Lille", "Toulouse"],
          "Germany": ["Berlin", "Munich", "Hamburg", "Cologne", "Frankfurt"], "Ireland": ["Dublin", "Cork", "Galway"],
          "Italy": ["Milan", "Rome", "Turin", "Bologna"], "Netherlands": ["Amsterdam", "Rotterdam", "Utrecht", "Eindhoven"],
          "Poland": ["Warsaw", "Krakow", "Wroclaw"], "Portugal": ["Lisbon", "Porto", "Braga"],
          "Spain": ["Madrid", "Barcelona", "Valencia", "Seville"], "Sweden": ["Stockholm", "Gothenburg", "Malmo"],
          "United Kingdom": ["London", "Manchester", "Leeds", "Glasgow"]}
DIAL = {"Austria": "43", "Belgium": "32", "Denmark": "45", "France": "33", "Germany": "49", "Ireland": "353",
        "Italy": "39", "Netherlands": "31", "Poland": "48", "Portugal": "351", "Spain": "34", "Sweden": "46",
        "United Kingdom": "44"}
SUFFIX = {"Austria": "GmbH", "Germany": "GmbH", "Belgium": "BV", "Netherlands": "BV", "Denmark": "ApS", "France": "SAS",
          "Ireland": "Ltd", "United Kingdom": "Ltd", "Italy": "S.p.A.", "Poland": "Sp. z o.o.", "Portugal": "Lda",
          "Spain": "S.L.", "Sweden": "AB"}
CC = {"Austria": "at", "Belgium": "be", "Denmark": "dk", "France": "fr", "Germany": "de", "Ireland": "ie", "Italy": "it",
      "Netherlands": "nl", "Poland": "pl", "Portugal": "pt", "Spain": "es", "Sweden": "se", "United Kingdom": "uk"}
NEXT_STEPS = ["Send revised quote", "Book technical call with dispatch lead", "Confirm pilot sites", "Get budget owner on call",
              "Share security questionnaire", "Review order form with buyer", "Run demo on customer scenarios",
              "Agree rollout dates", "Collect seat count per depot", "Follow up on legal review"]
SEQS = ["SEQ-A", "SEQ-B", "SEQ-C", "SEQ-D"]
OBJ_ORDER = {"user": 0, "account": 1, "contact": 2, "deal": 3, "enrolment": 4}
EDIT_LAG = {"critical": (1, 3), "high": (2, 8), "medium": (4, 15), "low": (10, 30)}


def _read(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def slug(name):
    return "-".join(tn.norm_name(name).split())


class Gen:
    def __init__(self, cfg):
        self.cfg = cfg
        self.rng = random.Random(cfg["seed"])
        self.start = cfg["start_date"]
        self.export = self.start - timedelta(days=1)
        self.asof = cfg["as_of_date"]
        self.rules = {r["id"]: r for r in yaml.safe_load(open(BUILD / "rules.yaml", encoding="utf-8"))["rules"]}
        self.maps = yaml.safe_load(open(BUILD / "inputs" / "mappings.yaml", encoding="utf-8"))
        self.accounts, self.contacts, self.deals, self.enrol, self.users = {}, {}, {}, {}, {}
        self.arrive = {}          # (obj, id) -> arrival date for records created inside the window
        self.sets = []            # (date, obj, id, {field: value})
        self.planted = []         # answer key rows
        self.pairs = []           # duplicate key rows
        self.edits = []
        self.decisions = []
        self.used = set()
        self.n_acc = self.n_con = self.n_deal = self.n_enr = 0

    # ---------- small helpers ----------
    def d(self, n):
        return self.start + timedelta(days=n - 1)

    def iso(self, d):
        return d.isoformat()

    def rday(self, lo=1, hi=None):
        return self.d(self.rng.randint(lo, hi or self.cfg["days"]))

    def pick(self, pool, n, obj):
        cands = [x for x in sorted(pool) if (obj, x) not in self.used]
        if len(cands) < n:
            raise RuntimeError(f"not enough candidates for {obj}: need {n}, have {len(cands)}")
        chosen = self.rng.sample(cands, n)
        for c in chosen:
            self.used.add((obj, c))
        return sorted(chosen)

    def phone(self, country):
        r = self.rng
        return f"+{DIAL[country]} {r.randint(200, 899)} {r.randint(100, 999)} {r.randint(100, 999)}"

    def aes_for(self, seg, exclude=()):
        return [r["rep_id"] for r in self.reps if r["role"] == "Account Executive" and seg in r["segments_covered"].split(";")
                and r["rep_id"] not in exclude]

    def plant(self, rule, obj, rec, arrives, kind, fix, note="", edit=None):
        arrives = max(arrives, self.start)
        self.planted.append({"planted_id": f"P{len(self.planted) + 1:04d}", "rule_id": rule, "object": obj, "record_id": rec,
                             "arrives": self.iso(arrives), "kind": kind, "expected_fix": fix, "note": note})
        if edit and self.rng.random() < self.cfg["owner_edit_share"]:
            sev = self.rules[rule]["severity"]
            lo, hi = EDIT_LAG[sev]
            when = max(arrives, self.start) + timedelta(days=self.rng.randint(lo, hi))
            if when <= self.asof:
                self.edit(when, rule, rec, **edit)

    def edit(self, when, rule, rec, target_object, target_id, field, value):
        self.edits.append({"edit_id": f"E{len(self.edits) + 1:04d}", "earliest_day": self.iso(when), "finding_rule": rule,
                           "finding_record": rec, "target_object": target_object, "target_id": target_id, "field": field,
                           "value": value})

    def set_at(self, when, obj, rec, **fields):
        self.sets.append((when, obj, rec, fields))
        if when <= self.export:
            apply = self.table(obj)[rec]
            apply.update({k: str(v) for k, v in fields.items()})

    def table(self, obj):
        return {"account": self.accounts, "contact": self.contacts, "deal": self.deals, "enrolment": self.enrol, "user": self.users}[obj]

    # ---------- base records ----------
    def build_base(self, root):
        r = self.rng
        self.reps = _read(root / "data" / "out" / "reps.csv")
        sh_acc = _read(root / "data" / "out" / "accounts.csv")
        sh_deals = _read(root / "data" / "out" / "deals.csv")
        left = self.cfg["users"]["deactivated_before_start"]
        for u in self.reps:
            self.users[u["rep_id"]] = {"rep_id": u["rep_id"], "name": u["name"], "role": u["role"], "manager_id": u["manager_id"],
                                       "active": "false" if u["rep_id"] == left else "true",
                                       "deactivated_on": self.iso(self.start - timedelta(days=40)) if u["rep_id"] == left else ""}
        seg_of = {}
        for a in sh_acc:
            seg_of[a["account_id"]] = a["segment_id"]
            created = date.fromisoformat(a["created_date"])
            dom = "" if r.random() < 0.04 else slug(a["name"]) + ".example"
            row = {"account_id": a["account_id"], "name": a["name"], "domain": dom,
                   "city": r.choice(CITIES[a["country"]]), "country": a["country"], "industry": a["industry"],
                   "phone": "" if r.random() < 0.25 else self.phone(a["country"]), "segment_id": a["segment_id"],
                   "employees": a["employees"], "owner_id": a["owner_ae_id"],
                   "lifecycle": "customer" if a["is_customer"] == "true" else "prospect", "created_date": a["created_date"],
                   "last_activity_date": self.iso(self.export - timedelta(days=r.randint(0, 120))),
                   "do_not_contact": "true" if r.random() < 0.015 else "false"}
            self.accounts[a["account_id"]] = row
            if created > self.export:
                self.arrive[("account", a["account_id"])] = created
        self.n_acc = len(sh_acc)
        self.seg_of = seg_of
        # contacts
        ids = sorted(self.accounts)
        w = [max(1.0, math.sqrt(float(self.accounts[i]["employees"] or 1))) for i in ids]
        counts = {i: 1 for i in ids}
        for i in r.choices(ids, weights=w, k=self.cfg["contacts_target"] - len(ids)):
            counts[i] += 1
        for i in ids:
            for _ in range(counts[i]):
                self.new_contact(i, base=True)
        # deals
        for d in sh_deals:
            self.n_deal += 1
            amt = d["amount_eur"]
            row = {"deal_id": d["deal_id"], "account_id": d["account_id"], "owner_id": d["owner_ae_id"],
                   "stage": d["current_stage"], "outcome": d["outcome"], "amount_eur": amt,
                   "close_date": d["close_date"], "next_step": "", "created_date": d["created_date"],
                   "last_activity_date": ""}
            if d["outcome"] == "open":
                if d["current_stage"] != "Discovery" or r.random() < 0.5:
                    row["next_step"] = r.choice(NEXT_STEPS)
                row["last_activity_date"] = self.iso(self.export - timedelta(days=r.randint(0, 20)))
            else:
                row["last_activity_date"] = d["close_date"]
            self.deals[d["deal_id"]] = row
            created = date.fromisoformat(d["created_date"])
            acc_arr = self.arrive.get(("account", d["account_id"]))
            if created > self.export or (acc_arr and acc_arr > self.export):
                self.arrive[("deal", d["deal_id"])] = max(created, acc_arr or created)
                if d["outcome"] == "open":
                    row["last_activity_date"] = self.iso(max(created, acc_arr or created))
        # reassign the leaver's records except a few that stay behind
        left_accts = [a for a in sorted(self.accounts) if self.accounts[a]["owner_id"] == left]
        left_open = [d for d in sorted(self.deals) if self.deals[d]["owner_id"] == left and self.deals[d]["outcome"] == "open"]
        keep_a, keep_d = set(left_accts[:3]), set(left_open[:6])
        for a in left_accts:
            if a not in keep_a:
                self.accounts[a]["owner_id"] = r.choice(self.aes_for(self.accounts[a]["segment_id"], (left,)))
        for d in sorted(self.deals):
            if self.deals[d]["owner_id"] == left and d not in keep_d:
                self.deals[d]["owner_id"] = self.accounts[self.deals[d]["account_id"]]["owner_id"] \
                    if self.accounts[self.deals[d]["account_id"]]["owner_id"] != left else r.choice(self.aes_for(self.seg_of[self.deals[d]["account_id"]], (left,)))
        for a in sorted(keep_a):
            self.used.add(("account", a))
            self.plant("ACC-OWNER-INACTIVE", "account", a, self.start, "left_before_start", "owner",
                       edit={"target_object": "account", "target_id": a, "field": "owner_id",
                             "value": r.choice(self.aes_for(self.accounts[a]["segment_id"], (left,)))})
        for d in sorted(keep_d):
            self.used.add(("deal", d))
            self.plant("DEAL-OWNER-INACTIVE", "deal", d, self.start, "left_before_start", "owner",
                       edit={"target_object": "deal", "target_id": d, "field": "owner_id",
                             "value": r.choice(self.aes_for(self.seg_of[self.deals[d]["account_id"]], (left,)))})
        # decision maker on accounts that have a Negotiation deal
        for d in sorted(self.deals):
            dl = self.deals[d]
            if dl["outcome"] == "open" and dl["stage"] == "Negotiation":
                cons = [c for c in sorted(self.contacts.values(), key=lambda x: x["contact_id"]) if c["account_id"] == dl["account_id"]]
                if cons and not any(c["is_decision_maker"] == "true" for c in cons):
                    cons[0]["role_label"], cons[0]["is_decision_maker"] = "Head of Operations", "true"
        # enrolments
        live = [c for c in sorted(self.contacts) if self.contacts[c]["do_not_contact"] == "false"
                and ("contact", c) not in self.arrive and self.accounts[self.contacts[c]["account_id"]]["do_not_contact"] == "false"]
        for c in r.sample(live, 240):
            self.new_enrol(c, r.choice(["active", "active", "active", "finished", "paused"]))

    def new_enrol(self, contact, status):
        self.n_enr += 1
        eid = f"E{self.n_enr:05d}"
        self.enrol[eid] = {"enrolment_id": eid, "contact_id": contact, "sequence": self.rng.choice(SEQS),
                           "owner_id": self.rng.choice(["R12", "R13", "R14", "R15"]), "status": status}
        return eid

    def new_contact(self, acc, base=False, created=None, name=None, role=None):
        r = self.rng
        self.n_con += 1
        cid = f"K{self.n_con:05d}"
        a = self.accounts[acc]
        taken = {c["name"] for c in self.contacts.values() if c["account_id"] == acc}
        while True:
            nm = name or f"{r.choice(FIRST)} {r.choice('ABCDEFGHIJKLMNOPRSTVWZ')}."
            if nm not in taken:
                break
            name = None
        role = role or r.choices(ROLES, weights=[3, 2, 2, 5, 5, 5, 4, 3, 2, 3, 3, 3])[0]
        first = tn.key(nm.split()[0]); ini = tn.key(nm.split()[1])
        dom = a["domain"] or slug(a["name"]) + "-mail.example"
        email = f"{first}.{ini}@{dom}"
        n = 1
        used = {c["email"] for c in self.contacts.values()}
        while email in used:
            n += 1
            email = f"{first}.{ini}{n}@{dom}"
        acc_created = date.fromisoformat(a["created_date"])
        if created is None:
            span = max(0, (self.asof - acc_created).days)
            created = acc_created + timedelta(days=r.randint(0, span))
        row = {"contact_id": cid, "account_id": acc, "name": nm, "role_label": role[0],
               "is_decision_maker": "true" if role[1] else "false", "email": email,
               "phone": "" if r.random() < 0.4 else self.phone(a["country"]), "country": a["country"],
               "do_not_contact": "true" if (base and r.random() < 0.03) else "false", "created_date": self.iso(created),
               "last_activity_date": self.iso(min(created, self.export) if created <= self.export else created)}
        self.contacts[cid] = row
        if created > self.export:
            self.arrive[("contact", cid)] = created
        if base and not created > self.export:
            row["last_activity_date"] = self.iso(self.export - timedelta(days=r.randint(0, 150)))
        return cid


def activity_touches(g):
    r = g.rng
    dormant = set()
    cand = [d for d in sorted(g.deals) if g.deals[d]["outcome"] == "open" and ("deal", d) not in g.arrive
            and ("deal", d) not in g.used]
    for d in g.pick(cand, 12, "deal"):
        dormant.add(d)
        gap = r.randint(25, 50)
        last = g.export - timedelta(days=gap)
        g.deals[d]["last_activity_date"] = g.iso(last)
        arrives = max(g.start, last + timedelta(days=31))
        g.plant("DEAL-STALE", "deal", d, arrives, "no_activity", "owner",
                edit={"target_object": "deal", "target_id": d, "field": "last_activity_date", "value": "TODAY"})
    for d in sorted(g.deals):
        dl = g.deals[d]
        if dl["outcome"] != "open" or d in dormant:
            continue
        t = date.fromisoformat(dl["last_activity_date"])
        while True:
            t = t + timedelta(days=r.randint(4, 22))
            if t > g.asof:
                break
            if t >= g.start:
                g.sets.append((t, "deal", d, {"last_activity_date": g.iso(t)}))
    return dormant


def make_country_variant(g, canon, mapped=True):
    r = g.rng
    if not mapped:
        return canon[:-2] + canon[-1]  # drops a letter, not in the map
    variants = g.maps["country"][canon] + [canon.upper(), canon.lower(), f" {canon} "]
    v = r.choice(variants)
    return v


def make_industry_variant(g, canon, mapped=True):
    r = g.rng
    if not mapped:
        return r.choice(["Misc services", "Field operations", "Other"])
    vs = g.maps["industry"].get(canon, []) + [canon.lower(), canon.upper(), canon.replace(" and ", " & "), f"{canon} "]
    return r.choice([v for v in vs if v != canon])


def plant_field_problems(g):
    r = g.rng
    A, K, D = sorted(g.accounts), sorted(g.contacts), sorted(g.deals)
    base_acc = [a for a in A if ("account", a) not in g.arrive]
    base_con = [c for c in K if ("contact", c) not in g.arrive]
    open_deals = [d for d in D if g.deals[d]["outcome"] == "open" and ("deal", d) not in g.arrive]

    def day_for(base):
        return g.export if base else g.rday(2)

    def chunks(n_base, n_arr):
        return [(True, n_base), (False, n_arr)]

    # accounts: country, industry, city, name format, phone
    for base, n in chunks(30, 10):
        for a in g.pick(base_acc, n, "account"):
            canon = g.accounts[a]["country"]
            when = day_for(base)
            g.set_at(when, "account", a, country=make_country_variant(g, canon))
            g.plant("ACC-COUNTRY-VARIANT", "account", a, when, "spelling", "auto")
    for a in g.pick(base_acc, 3, "account"):
        canon, when = g.accounts[a]["country"], g.export
        g.set_at(when, "account", a, country=make_country_variant(g, canon, mapped=False))
        g.plant("ACC-COUNTRY-VARIANT", "account", a, when, "unmapped_spelling", "owner",
                edit={"target_object": "account", "target_id": a, "field": "country", "value": canon})
    for base, n in chunks(25, 10):
        for a in g.pick(base_acc, n, "account"):
            canon, when = g.accounts[a]["industry"], day_for(base)
            g.set_at(when, "account", a, industry=make_industry_variant(g, canon))
            g.plant("ACC-INDUSTRY-VARIANT", "account", a, when, "spelling", "auto")
    for a in g.pick(base_acc, 3, "account"):
        canon, when = g.accounts[a]["industry"], g.export
        g.set_at(when, "account", a, industry=make_industry_variant(g, canon, mapped=False))
        g.plant("ACC-INDUSTRY-VARIANT", "account", a, when, "unmapped_spelling", "owner",
                edit={"target_object": "account", "target_id": a, "field": "industry", "value": canon})
    for base, n in chunks(10, 4):
        for a in g.pick(base_acc, n, "account"):
            c, when = g.accounts[a]["city"], day_for(base)
            g.set_at(when, "account", a, city=r.choice([c.upper(), c.lower(), f"  {c}", f"{c} "]))
            g.plant("ACC-CITY-FORMAT", "account", a, when, "format", "auto")
    for base, n in chunks(6, 3):
        for a in g.pick(base_acc, n, "account"):
            nm, when = g.accounts[a]["name"], day_for(base)
            bad = r.choice([nm.upper(), nm.lower(), nm.replace(" ", "  ", 1), f" {nm}"])
            g.set_at(when, "account", a, name=bad)
            g.plant("ACC-NAME-FORMAT", "account", a, when, "format", "owner",
                    edit={"target_object": "account", "target_id": a, "field": "name", "value": nm})
    BADPH = ["n/a", "12345", "+34 6xx 123", "0000000", "call office", "+49 30 1234 5678 9012 3456"]
    for base, n in chunks(6, 3):
        for a in g.pick(base_acc, n, "account"):
            when = day_for(base)
            good = g.phone(g.accounts[a]["country"])
            g.set_at(when, "account", a, phone=r.choice(BADPH))
            g.plant("ACC-PHONE-FORMAT", "account", a, when, "malformed", "owner",
                    edit={"target_object": "account", "target_id": a, "field": "phone", "value": good})
    # lifecycle
    won_accts = {d["account_id"] for d in g.deals.values() if d["outcome"] == "won"}
    non_cust = [a for a in base_acc if a not in won_accts and g.accounts[a]["lifecycle"] == "prospect"]
    cust = [a for a in base_acc if a in won_accts and g.accounts[a]["lifecycle"] == "customer"]
    for base, n in chunks(8, 3):
        for a in g.pick(non_cust, n, "account"):
            when = day_for(base)
            g.set_at(when, "account", a, lifecycle="customer")
            g.plant("ACC-CUSTOMER-NO-WON", "account", a, when, "flag_without_deal", "owner",
                    edit={"target_object": "account", "target_id": a, "field": "lifecycle", "value": "prospect"})
    for base, n in chunks(6, 2):
        for a in g.pick(cust, n, "account"):
            when = day_for(base)
            g.set_at(when, "account", a, lifecycle="prospect")
            g.plant("ACC-WON-NOT-CUSTOMER", "account", a, when, "deal_without_flag", "owner",
                    edit={"target_object": "account", "target_id": a, "field": "lifecycle", "value": "customer"})
    # contacts
    for base, n in chunks(12, 8):
        for c in g.pick(base_con, n, "contact"):
            when, acc = day_for(base), g.contacts[c]["account_id"]
            g.set_at(when, "contact", c, account_id="")
            g.plant("CON-NO-ACCOUNT", "contact", c, when, "blank_account", "owner",
                    edit={"target_object": "contact", "target_id": c, "field": "account_id", "value": acc})
    for base, n in chunks(15, 8):
        for c in g.pick(base_con, n, "contact"):
            when, em = day_for(base), g.contacts[c]["email"]
            bad = r.choice([em.replace("@", "@@"), em.replace("@", "."), em.split("@")[0] + "@" + em.split("@")[1].split(".")[0],
                            em.replace(".", " ", 1), em.split("@")[0]])
            g.set_at(when, "contact", c, email=bad)
            g.plant("CON-EMAIL-MALFORMED", "contact", c, when, "malformed", "owner",
                    edit={"target_object": "contact", "target_id": c, "field": "email", "value": em})
    for base, n in chunks(30, 15):
        for c in g.pick(base_con, n, "contact"):
            when, em = day_for(base), g.contacts[c]["email"]
            g.set_at(when, "contact", c, email=r.choice([em.upper(), em.title(), f"{em} ", f" {em}"]))
            g.plant("CON-EMAIL-FORMAT", "contact", c, when, "case_or_space", "auto")
    for base, n in chunks(12, 6):
        for c in g.pick(base_con, n, "contact"):
            when = day_for(base)
            good = g.phone(g.contacts[c]["country"])
            g.set_at(when, "contact", c, phone=r.choice(BADPH))
            g.plant("CON-PHONE-FORMAT", "contact", c, when, "malformed", "owner",
                    edit={"target_object": "contact", "target_id": c, "field": "phone", "value": good})
    for base, n in chunks(25, 8):
        for c in g.pick(base_con, n, "contact"):
            when, canon = day_for(base), g.contacts[c]["country"]
            g.set_at(when, "contact", c, country=make_country_variant(g, canon))
            g.plant("CON-COUNTRY-VARIANT", "contact", c, when, "spelling", "auto")
    # do-not-contact in a sequence
    dnc = [c for c in base_con if g.contacts[c]["do_not_contact"] == "true" and not any(e["contact_id"] == c for e in g.enrol.values())]
    for c in g.pick(dnc, 6, "contact"):
        e = g.new_enrol(c, "active")
        g.plant("CON-DNC-IN-SEQUENCE", "enrolment", e, g.start, "dnc_enrolled", "owner",
                edit={"target_object": "enrolment", "target_id": e, "field": "status", "value": "paused"})
    live_enrolled = [e["contact_id"] for e in sorted(g.enrol.values(), key=lambda x: x["enrolment_id"])
                     if e["status"] == "active" and g.contacts[e["contact_id"]]["do_not_contact"] == "false"
                     and ("contact", e["contact_id"]) not in g.arrive]
    for c in g.pick(live_enrolled, 3, "contact"):
        when = g.rday(2)
        e = [x for x in g.enrol.values() if x["contact_id"] == c and x["status"] == "active"][0]["enrolment_id"]
        g.set_at(when, "contact", c, do_not_contact="true")
        g.plant("CON-DNC-IN-SEQUENCE", "enrolment", e, when, "opt_out_after_enrolment", "owner",
                edit={"target_object": "enrolment", "target_id": e, "field": "status", "value": "paused"})
    dnc2 = [c for c in base_con if g.contacts[c]["do_not_contact"] == "true" and ("contact", c) not in g.used]
    for c in g.pick(dnc2, 2, "contact"):
        when = g.rday(2)
        eid = f"E{g.n_enr + 1:05d}"
        g.new_enrol(c, "active")
        payload = dict(g.enrol.pop(eid))
        g.pending_enrol = getattr(g, "pending_enrol", []) + [(when, eid, payload)]
        g.plant("CON-DNC-IN-SEQUENCE", "enrolment", eid, when, "enrolled_after_opt_out", "owner",
                edit={"target_object": "enrolment", "target_id": eid, "field": "status", "value": "paused"})
    # deals
    stage_pool = lambda stages: [d for d in open_deals if g.deals[d]["stage"] in stages]
    late = ("Proposal", "Negotiation")
    for base, n in chunks(5, 4):
        for d in g.pick(stage_pool(late), n, "deal"):
            when, amt = day_for(base), g.deals[d]["amount_eur"]
            g.set_at(when, "deal", d, amount_eur="")
            g.plant("DEAL-NO-AMOUNT", "deal", d, when, "blank_at_proposal", "owner",
                    edit={"target_object": "deal", "target_id": d, "field": "amount_eur", "value": amt})
    for base, n in chunks(5, 3):
        for d in g.pick(open_deals, n, "deal"):
            when, amt = day_for(base), g.deals[d]["amount_eur"]
            g.set_at(when, "deal", d, amount_eur=r.choice(["0", "0", "-500"]))
            g.plant("DEAL-AMOUNT-ZERO", "deal", d, when, "zero_or_negative", "owner",
                    edit={"target_object": "deal", "target_id": d, "field": "amount_eur", "value": amt})
    for base, n in chunks(4, 3):
        for d in g.pick(open_deals, n, "deal"):
            when, amt = day_for(base), g.deals[d]["amount_eur"]
            g.set_at(when, "deal", d, amount_eur=r.choice(["99999999", "5", "12", "250000000", "30"]))
            g.plant("DEAL-AMOUNT-ABSURD", "deal", d, when, "typing_error", "owner",
                    edit={"target_object": "deal", "target_id": d, "field": "amount_eur", "value": amt})
    for base, n in chunks(8, 5):
        for d in g.pick(open_deals, n, "deal"):
            when, cd = day_for(base), g.deals[d]["close_date"]
            g.set_at(when, "deal", d, close_date="")
            fut = g.iso(max(when, g.start) + timedelta(days=r.randint(25, 70)))
            g.plant("DEAL-NO-CLOSE-DATE", "deal", d, when, "blank", "owner",
                    edit={"target_object": "deal", "target_id": d, "field": "close_date", "value": fut})
    for base, n in chunks(12, 5):
        for d in g.pick(open_deals, n, "deal"):
            when = day_for(base)
            past = (g.export if base else when) - timedelta(days=r.randint(3, 60 if base else 20))
            g.set_at(when, "deal", d, close_date=g.iso(past))
            g.plant("DEAL-CLOSE-DATE-PAST", "deal", d, when, "past_date", "owner")
    for base, n in chunks(10, 6):
        for d in g.pick(stage_pool(("Solution Fit", "Proposal", "Negotiation")), n, "deal"):
            when, ns = day_for(base), g.deals[d]["next_step"]
            g.set_at(when, "deal", d, next_step="")
            g.plant("DEAL-NO-NEXT-STEP", "deal", d, when, "blank", "owner",
                    edit={"target_object": "deal", "target_id": d, "field": "next_step", "value": ns or r.choice(NEXT_STEPS)})
    # no decision maker at Negotiation
    for base, n in chunks(4, 3):
        for d in g.pick(stage_pool(("Negotiation",)), n, "deal"):
            when, acc = day_for(base), g.deals[d]["account_id"]
            cons = sorted(c for c in g.contacts if g.contacts[c]["account_id"] == acc)
            dms = [c for c in cons if g.contacts[c]["is_decision_maker"] == "true"]
            for c in dms:
                g.used.add(("contact", c))
                g.set_at(when, "contact", c, is_decision_maker="false")
            fixer = dms[0]
            g.plant("DEAL-NO-DECISION-MAKER", "deal", d, when, "flag_removed", "owner",
                    edit={"target_object": "contact", "target_id": fixer, "field": "is_decision_maker", "value": "true"})


def plant_wave(g):
    """A second user leaves on the configured day. Records stay with them until a manager reassigns."""
    r = g.rng
    u, day = g.cfg["users"]["leaver_event"]["user"], g.d(g.cfg["users"]["leaver_event"]["day"])
    g.set_at(day, "user", u, active="false", deactivated_on=g.iso(day))
    for obj, tab, rule in (("account", g.accounts, "ACC-OWNER-INACTIVE"), ("deal", g.deals, "DEAL-OWNER-INACTIVE")):
        for rec in sorted(tab):
            row = tab[rec]
            if row["owner_id"] != u or (obj, rec) in g.arrive or (obj == "deal" and row["outcome"] != "open"):
                continue
            seg = row["segment_id"] if obj == "account" else g.seg_of[row["account_id"]]
            g.used.add((obj, rec))
            g.plant(rule, obj, rec, day, "owner_left_mid_period", "owner",
                    edit={"target_object": obj, "target_id": rec, "field": "owner_id", "value": r.choice(g.aes_for(seg, (u,)))})


def plant_duplicates(g):
    r = g.rng
    base_acc = [a for a in sorted(g.accounts) if ("account", a) not in g.arrive and g.accounts[a]["do_not_contact"] == "false"]
    pairs = []

    def clone(orig, name, domain, city, country, phone, kind, when, deal=False, owner_same=True, is_dup=True, hard=""):
        g.n_acc += 1
        aid = f"A{g.n_acc:04d}"
        o = g.accounts[orig]
        row = dict(o, account_id=aid, name=name, domain=domain, city=city, country=country, phone=phone,
                   owner_id=o["owner_id"] if owner_same else r.choice(g.aes_for(o["segment_id"])),
                   lifecycle="prospect", created_date=g.iso(min(when, g.export) if when <= g.export else when),
                   last_activity_date=g.iso(g.export - timedelta(days=r.randint(0, 100))), do_not_contact="false")
        if row["owner_id"] == g.cfg["users"]["deactivated_before_start"]:
            row["owner_id"] = r.choice(g.aes_for(o["segment_id"], (g.cfg["users"]["deactivated_before_start"],)))
        if when > g.export:
            row["last_activity_date"] = g.iso(when)
        g.accounts[aid] = row
        if when > g.export:
            g.arrive[("account", aid)] = when
        for _ in range(r.randint(1, 2)):
            g.new_contact(aid, created=when if when > g.export else g.export - timedelta(days=r.randint(1, 80)))
        if deal:
            g.n_deal += 1
            did = f"D{g.n_deal:05d}"
            st = r.choice(["Discovery", "Qualified", "Solution Fit", "Proposal"])
            g.deals[did] = {"deal_id": did, "account_id": aid, "owner_id": row["owner_id"], "stage": st, "outcome": "open",
                            "amount_eur": str(r.randint(8, 60) * 1000), "close_date": g.iso(g.asof + timedelta(days=r.randint(15, 90))),
                            "next_step": r.choice(NEXT_STEPS), "created_date": row["created_date"],
                            "last_activity_date": row["last_activity_date"]}
            g.used.add(("deal", did))
            if when > g.export:
                g.arrive[("deal", did)] = when
        pairs.append({"pair_id": f"DP{len(pairs) + 1:03d}", "object": "account", "id_a": orig, "id_b": aid, "kind": kind,
                      "is_duplicate": "true" if is_dup else "false", "arrives": g.iso(max(when, g.start) if when > g.export else g.start),
                      "hard_case": hard})
        return aid

    def typo(name):
        toks = name.split(" ")
        i = max(range(len(toks)), key=lambda k: len(toks[k]))
        w = toks[i]
        p = r.randint(1, len(w) - 2)
        w = r.choice([w[:p] + w[p + 1:], w[:p] + w[p + 1] + w[p] + w[p + 2:] if p + 2 <= len(w) else w, w[:p] + w[p] + w[p:]])
        toks[i] = w
        return " ".join(toks)

    def other_domain(o):
        return slug(o["name"]).split("-")[0] + "-group.example"

    kinds = [("suffix", 8, 3), ("spacing", 5, 2), ("typo", 6, 3), ("same_domain", 5, 2), ("same_name_city", 5, 2)]
    for kind, nb, na in kinds:
        for base, n in ((True, nb), (False, na)):
            for orig in g.pick(base_acc, n, "account"):
                o = g.accounts[orig]
                when = g.start - timedelta(days=r.randint(1, 80)) if base else g.rday(2)
                same_phone = o["phone"] if r.random() < 0.55 else g.phone(o["country"])
                has_deal = r.random() < 0.35
                if kind == "suffix":
                    clone(orig, f"{o['name']} {SUFFIX[o['country']]}", o["domain"] if r.random() < 0.7 else "", o["city"], o["country"],
                          same_phone, kind, when, has_deal, r.random() < 0.6)
                elif kind == "spacing":
                    nm = r.choice([o["name"].upper(), o["name"].replace(" ", "  "), o["name"].replace(" ", ", ", 1), f"{o['name']} "])
                    clone(orig, nm, o["domain"] if r.random() < 0.6 else "", o["city"], o["country"], same_phone, kind, when, has_deal, r.random() < 0.6)
                elif kind == "typo":
                    clone(orig, typo(o["name"]), o["domain"] if r.random() < 0.5 else "", o["city"], o["country"], same_phone, kind, when, has_deal, r.random() < 0.6)
                elif kind == "same_domain":
                    nm = o["name"].split(" ")[0] + " " + r.choice(["Holdings", "Operations", "Services Group", "International"])
                    clone(orig, nm, o["domain"], o["city"], o["country"], o["phone"] if r.random() < 0.4 else g.phone(o["country"]),
                          kind, when, has_deal, r.random() < 0.6)
                else:
                    clone(orig, o["name"], other_domain(o), o["city"], o["country"], o["phone"] if r.random() < 0.3 else g.phone(o["country"]),
                          kind, when, has_deal, r.random() < 0.6)
    # hard cases: real duplicates with little in common, and lookalikes that are different companies
    hard = g.pick(base_acc, 3, "account")
    o = g.accounts[hard[0]]
    clone(hard[0], f"{o['name'].split(' ')[0][:3].upper()} {r.choice(['Group', 'Holding'])}", o["domain"], o["city"], o["country"], o["phone"],
          "little_in_common_domain_city_phone", g.start - timedelta(days=30), True, False, hard="real duplicate, few signals agree")
    o = g.accounts[hard[1]]
    clone(hard[1], f"{o['name'].split(' ')[0][:3].upper()} Servicios", o["domain"], r.choice([c for c in CITIES[o["country"]] if c != o["city"]] or [o["city"]]),
          o["country"], g.phone(o["country"]), "little_in_common_domain_only", g.start - timedelta(days=30), False, False,
          hard="real duplicate, only the domain agrees")
    o = g.accounts[hard[2]]
    clone(hard[2], f"{o['name'].split(' ')[0][:3].upper()} Partners", other_domain(o), o["city"], o["country"], o["phone"],
          "little_in_common_phone_city", g.start - timedelta(days=30), False, False, hard="real duplicate, phone and city agree")
    # lookalikes
    look_pool = [a for a in base_acc if ("account", a) not in g.used]
    for base, n in ((True, 2), (False, 1)):
        for orig in g.pick(look_pool, n, "account"):
            o = g.accounts[orig]
            ctry = r.choice([c for c in CITIES if c != o["country"]])
            when = g.start - timedelta(days=r.randint(5, 60)) if base else g.rday(2)
            nm = o["name"] if r.random() < 0.5 else f"{o['name']} {SUFFIX[ctry]}"
            dom = slug(o["name"]) + f"-{CC[ctry]}.example"
            clone(orig, nm, dom, r.choice(CITIES[ctry]), ctry, g.phone(ctry), "lookalike_different_company", when, True, False, is_dup=False,
                  hard="two different companies with the same name in different countries")
    # do-not-contact on one side of four duplicate pairs that are meant to reach a merge plan and be confirmed
    cand = [p for p in pairs if p["is_duplicate"] == "true" and p["kind"] in ("suffix", "spacing") and p["object"] == "account"
            and p["arrives"] == g.iso(g.start) and g.accounts[p["id_a"]]["domain"]]
    forced = r.sample(cand, 4)
    for p in forced:
        g.accounts[p["id_b"]]["domain"] = g.accounts[p["id_a"]]["domain"]
        side = p["id_a"] if r.random() < 0.5 else p["id_b"]
        g.accounts[side]["do_not_contact"] = "true"
        p["hard_case"] = (p["hard_case"] + "; " if p["hard_case"] else "") + f"do-not-contact set on {side}"
    forced_keys = {(p["id_a"], p["id_b"]) for p in forced}
    # natural lookalikes in the shared data (key only)
    names = [(a, g.accounts[a]["name"].casefold()) for a in sorted(g.accounts) if int(a[1:]) <= 600]
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            if names[i][1][:5] == names[j][1][:5] and difflib.SequenceMatcher(None, names[i][1], names[j][1]).ratio() >= 0.90:
                pairs.append({"pair_id": f"DP{len(pairs) + 1:03d}", "object": "account", "id_a": names[i][0], "id_b": names[j][0],
                              "kind": "natural_near_name", "is_duplicate": "false", "arrives": g.iso(g.start), "hard_case": "names alike, different company"})
    # contact duplicates
    base_con = [c for c in sorted(g.contacts) if ("contact", c) not in g.arrive and g.contacts[c]["account_id"]
                and ("contact", c) not in g.used and g.contacts[c]["do_not_contact"] == "false"]
    for kind, nb, na in (("email_case", 15, 6), ("two_emails", 15, 6)):
        for base, n in ((True, nb), (False, na)):
            for c in g.pick(base_con, n, "contact"):
                o = g.contacts[c]
                when = g.start - timedelta(days=r.randint(1, 70)) if base else g.rday(2)
                g.n_con += 1
                nid = f"K{g.n_con:05d}"
                if kind == "email_case":
                    em = r.choice([o["email"].upper(), o["email"].title()])
                else:
                    em = o["email"].split("@")[0].split(".")[0] + "@" + o["email"].split("@")[1]
                row = dict(o, contact_id=nid, email=em, phone=o["phone"] if r.random() < 0.5 else "",
                           created_date=g.iso(when if when > g.export else when), last_activity_date=g.iso(when))
                g.contacts[nid] = row
                if when > g.export:
                    g.arrive[("contact", nid)] = when
                pairs.append({"pair_id": f"DP{len(pairs) + 1:03d}", "object": "contact", "id_a": c, "id_b": nid, "kind": kind,
                              "is_duplicate": "true", "arrives": g.iso(max(when, g.start)), "hard_case": ""})
    g.pairs = pairs
    # scripted admin: confirms most true pairs, rejects the lookalikes, silent on the rest
    for p in pairs:
        if p["is_duplicate"] == "true" and ((p["id_a"], p["id_b"]) in forced_keys or r.random() < g.cfg["admin_confirm_share"]):
            g.decisions.append({"object": p["object"], "id_a": p["id_a"], "id_b": p["id_b"], "decision": "confirmed", "lag_days": r.randint(1, 6)})
        elif p["kind"] == "lookalike_different_company":
            g.decisions.append({"object": p["object"], "id_a": p["id_a"], "id_b": p["id_b"], "decision": "rejected", "lag_days": r.randint(1, 4)})


def overdue_edits(g):
    """Owners also push past close dates. Covers planted, natural and time-driven overdue deals alike."""
    r = g.rng
    for d in sorted(g.deals):
        dl = g.deals[d]
        if dl["outcome"] != "open" or not dl["close_date"]:
            continue
        close = date.fromisoformat(dl["close_date"])
        if ("deal", d) in g.arrive:
            continue
        # a close date set later by an arrival is handled through the planted rows
        later = [s for s in g.sets if s[1] == "deal" and s[2] == d and "close_date" in s[3]]
        if later:
            close = date.fromisoformat(later[-1][3]["close_date"]) if later[-1][3]["close_date"] else None
            if close is None:
                continue
        overdue_from = max(close + timedelta(days=1), g.start)
        if overdue_from > g.asof or r.random() >= g.cfg["owner_edit_share"]:
            continue
        when = overdue_from + timedelta(days=r.randint(*EDIT_LAG["high"]))
        if when <= g.asof:
            g.edit(when, "DEAL-CLOSE-DATE-PAST", d, "deal", d, "close_date", g.iso(when + timedelta(days=r.randint(20, 60))))


def generate(cfg, inputs_dir, answer_dir):
    g = Gen(cfg)
    root = repo_root()
    g.build_base(root)
    activity_touches(g)
    plant_field_problems(g)
    plant_wave(g)
    plant_duplicates(g)
    overdue_edits(g)
    inputs_dir, answer_dir = Path(inputs_dir), Path(answer_dir)
    exp = g.export
    def base_rows(obj, tab, cols, idc):
        return [tab[k] for k in sorted(tab) if (obj, k) not in g.arrive]
    write_csv(inputs_dir / "crm_accounts.csv", ACCOUNT_COLS, base_rows("account", g.accounts, ACCOUNT_COLS, "account_id"))
    write_csv(inputs_dir / "crm_contacts.csv", CONTACT_COLS, base_rows("contact", g.contacts, CONTACT_COLS, "contact_id"))
    write_csv(inputs_dir / "crm_deals.csv", DEAL_COLS, base_rows("deal", g.deals, DEAL_COLS, "deal_id"))
    write_csv(inputs_dir / "crm_users.csv", USER_COLS, [g.users[k] for k in sorted(g.users)])
    write_csv(inputs_dir / "sequence_enrolments.csv", ENROL_COLS, [g.enrol[k] for k in sorted(g.enrol)])
    ev = []
    for (obj, rec), when in g.arrive.items():
        ev.append((when, 0, OBJ_ORDER[obj], rec, "create", obj, rec, g.table(obj)[rec]))
    for when, obj, rec, fields in g.sets:
        if when > exp:
            ev.append((when, 1, OBJ_ORDER[obj], rec, "set", obj, rec, fields))
    for when, eid, payload in getattr(g, "pending_enrol", []):
        ev.append((when, 0, OBJ_ORDER["enrolment"], eid, "create", "enrolment", eid, payload))
    ev.sort(key=lambda x: (x[0], x[1], x[2], x[3], json.dumps(x[7], sort_keys=True)))
    rows = [{"date": g.iso(e[0]), "op": e[4], "object": e[5], "id": e[6], "payload": json.dumps(e[7], sort_keys=True)} for e in ev]
    write_csv(inputs_dir / "arrivals.csv", ARRIVAL_COLS, rows)
    write_csv(inputs_dir / "owner_edits.csv", EDIT_COLS, sorted(g.edits, key=lambda e: (e["earliest_day"], e["edit_id"])))
    for dcn in g.decisions:
        dcn["id_a"], dcn["id_b"] = sorted([dcn["id_a"], dcn["id_b"]])
    write_csv(inputs_dir / "admin_decisions.csv", DECISION_COLS, sorted(g.decisions, key=lambda x: (x["object"], x["id_a"], x["id_b"])))
    write_csv(answer_dir / "planted_problems.csv", ["planted_id", "rule_id", "object", "record_id", "arrives", "kind", "expected_fix", "note"],
              g.planted)
    write_csv(answer_dir / "duplicate_pairs.csv", ["pair_id", "object", "id_a", "id_b", "kind", "is_duplicate", "arrives", "hard_case"], g.pairs)
    return {"accounts": len(g.accounts), "contacts": len(g.contacts), "deals": len(g.deals), "planted": len(g.planted), "pairs": len(g.pairs)}

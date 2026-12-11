"""Deterministic synthetic buying signals over the shared Nethbrook data.

Reads data/out/*.csv. Writes:
  inputs/signals.csv, inputs/account_domains.csv, inputs/account_flags.csv, inputs/rep_status.csv
      read by the pipeline;
  answer/signals_truth.csv
      the answer file. The pipeline never reads it.

How the relationship was planted: for some signal types, a share of the signals is placed a few days to a few
weeks BEFORE the created_date of a real new-business deal in deals.csv, on the same account. Deal dates are read
and never changed.
"""
import random
import re
from collections import defaultdict
from datetime import datetime, timedelta

import yaml

from .common import HERE, REPO_ROOT, daterange, fmt_ts, parse_date, read_csv, write_csv

SIGNAL_FIELDS = ["signal_id", "feed", "signal_type", "company_name", "domain", "event_at", "arrived_at", "detail"]
TRUTH_FIELDS = ["row_number", "signal_id", "true_account_id", "event_id", "is_second_report", "is_copy", "burst_id",
                "tied_deal_id", "planted_kind", "true_type", "true_feed", "name_variant", "is_stale", "malformed_reason",
                "true_customer", "true_open_deal", "true_dnc", "true_owner", "true_owner_state"]


def load_generator_config(path=None):
    with open(path or HERE / "generator_config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def _tokens(name):
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).split()


def _compact(name):
    return re.sub(r"[^a-z0-9]", "", name.lower())


class World:
    """The shared tables, indexed the simple way. The truth flags are computed here by plain scans."""

    def __init__(self, data_dir):
        self.accounts = {a["account_id"]: a for a in read_csv(data_dir / "accounts.csv")}
        self.deals = read_csv(data_dir / "deals.csv")
        self.customers = read_csv(data_dir / "customers.csv")
        self.reps = {r["rep_id"]: r for r in read_csv(data_dir / "reps.csv")}
        self.deals_by_account = defaultdict(list)
        for d in self.deals:
            self.deals_by_account[d["account_id"]].append(d)
        self.churn = {c["account_id"]: parse_date(c["churn_or_downgrade_date"]) for c in self.customers
                      if c["status"] == "churned" and c["churn_or_downgrade_date"]}

    def is_customer(self, acct, day):
        won = any(d["outcome"] == "won" and parse_date(d["close_date"]) <= day for d in self.deals_by_account[acct])
        churned = acct in self.churn and self.churn[acct] <= day
        return won and not churned

    def has_open_deal(self, acct, day):
        for d in self.deals_by_account[acct]:
            if parse_date(d["created_date"]) <= day and (d["outcome"] == "open" or parse_date(d["close_date"]) >= day):
                return True
        return False


def account_domains(world, gcfg, rng):
    out = {}
    for aid in sorted(world.accounts):
        out[aid] = "" if rng.random() < gcfg["p_account_without_domain"] else _compact(world.accounts[aid]["name"]) + ".example"
    return out


def _weighted(rng, weights):
    keys = sorted(weights)
    return rng.choices(keys, weights=[weights[k] for k in keys])[0]


def _typo(rng, name):
    toks = name.split(" ")
    cand = [i for i, t in enumerate(toks) if len(t) >= 5]
    if not cand:
        return name
    i = rng.choice(cand)
    t = toks[i]
    j = rng.randint(1, len(t) - 2)
    toks[i] = t[:j] + t[j + 1] + t[j] + t[j + 2:]
    return " ".join(toks)


def _format(rng, name):
    pick = rng.choice(["upper", "spaces", "amp", "comma"])
    if pick == "upper":
        return name.upper()
    if pick == "spaces":
        return "  ".join(name.split(" ")) + " "
    if pick == "amp":
        return name.replace(" & ", " and ") if " & " in name else name.replace(" and ", " & ") if " and " in name else name.lower()
    return name.replace(" ", ", ", 1)


class Builder:
    def __init__(self, gcfg, world):
        self.g = gcfg
        self.w = world
        self.rng = random.Random(gcfg["seed"])
        self.start, self.end = gcfg["window"]["start"], gcfg["window"]["end"]
        self.domains = account_domains(world, gcfg, self.rng)
        self.prefix_groups = defaultdict(list)
        for aid, a in world.accounts.items():
            t = _tokens(a["name"])
            if len(t) >= 3:
                self.prefix_groups[" ".join(t[:2])].append(aid)
        self.all_names = {" ".join(_tokens(a["name"])) for a in world.accounts.values()}
        self.event_no = 0
        self.rows = []   # (arrived_ts, order, signal row dict, truth dict)

    # ---- time helpers
    def rand_day_ts(self, day, lo_h=6, hi_h=20):
        return datetime(day.year, day.month, day.day) + timedelta(seconds=self.rng.randint(lo_h * 3600, hi_h * 3600 - 1))

    def lag(self, feed):
        g = self.g
        if self.rng.random() < g["feeds"][feed]["p_stale"]:
            return timedelta(days=self.rng.uniform(*g["stale"]["lag_days"])), True
        return timedelta(hours=self.rng.uniform(*g["normal_lag_hours"])), False

    # ---- names
    def other_domain(self, acct):
        while True:
            other = self.rng.choice(sorted(self.domains))
            if other != acct and self.domains[other]:
                return self.domains[other]

    def name_for(self, feed, acct):
        """Return (company_name, domain, variant) for a report from `feed` about account `acct`."""
        g, rng = self.g["feeds"][feed], self.rng
        name = self.w.accounts[acct]["name"]
        dom = self.domains[acct]
        variant = _weighted(rng, g["variants"])
        if feed == "site_analytics":
            if variant == "domain_only" and dom:
                return "", dom, "domain_only"
            if variant == "wrong_domain":
                return "", self.other_domain(acct), "wrong_domain"
            return rng.choice([name + " " + rng.choice(self.g["legal_suffixes"]), name.upper()]), "", "ip_name"
        toks = _tokens(name)
        shown = name
        if variant == "suffix":
            shown = name + " " + rng.choice(self.g["legal_suffixes"])
        elif variant == "format":
            shown = _format(rng, name)
        elif variant == "typo":
            shown = _typo(rng, name)
        elif variant == "drop_word":
            if len(toks) >= 3:
                shown = " ".join(name.split(" ")[:-1])
            else:
                variant = "clean"
        elif variant == "truncated":
            if len(toks) >= 3 and len(self.prefix_groups[" ".join(toks[:2])]) >= 2:
                shown = " ".join(name.split(" ")[:2])
            else:
                variant = "clean"
        elif variant == "wrong_domain":
            return name, self.other_domain(acct), "wrong_domain"
        show_domain = dom if rng.random() < g["p_domain"] else ""
        return shown, show_domain, variant

    def fake_company(self, near_miss):
        rng, fw = self.rng, self.g["fake_words"]
        for _ in range(100):
            if near_miss:
                base = rng.choice(sorted(self.w.accounts.values(), key=lambda a: a["account_id"]))["name"].split(" ")
                if len(base) < 3:
                    continue
                base[rng.randrange(len(base) - 1)] = rng.choice(fw["mid"] + fw["first"])
                name = " ".join(base)
            else:
                name = f"{rng.choice(fw['first'])} {rng.choice(fw['mid'])} {rng.choice(fw['last'])}"
            if " ".join(_tokens(name)) not in self.all_names:
                return name
        return "Unlisted Holdings"

    # ---- events
    def new_event_id(self):
        self.event_no += 1
        return f"E{self.event_no:06d}"

    def truth_state(self, acct, day):
        if acct is None:
            return {"true_customer": "", "true_open_deal": "", "true_dnc": "", "true_owner": "", "true_owner_state": ""}
        owner = self.w.accounts[acct]["owner_ae_id"]
        state = ""
        for rs in self.g["rep_status"]:
            if rs["rep_id"] == owner and rs["from"] <= day and (rs["to"] is None or day <= rs["to"]):
                state = rs["status"]
        dnc = self.dnc.get(acct)
        return {"true_customer": int(self.w.is_customer(acct, day)), "true_open_deal": int(self.w.has_open_deal(acct, day)),
                "true_dnc": int(dnc is not None and dnc <= day), "true_owner": owner, "true_owner_state": state}

    def add(self, feed, typ, acct, arrived, event_at, event_id, kind, stale, tied_deal="", second=0, burst="", forced_name=None):
        rng = self.rng
        name, dom, variant = forced_name if forced_name else self.name_for(feed, acct)
        row = {"signal_id": "", "feed": feed, "signal_type": typ, "company_name": name, "domain": dom,
               "event_at": fmt_ts(event_at), "arrived_at": fmt_ts(arrived), "detail": rng.choice(self.g["details"][typ])}
        truth = {"true_account_id": acct or "", "event_id": event_id, "is_second_report": second, "is_copy": 0, "burst_id": burst,
                 "tied_deal_id": tied_deal, "planted_kind": kind, "true_type": typ, "true_feed": feed, "name_variant": variant,
                 "is_stale": int(stale), "malformed_reason": ""}
        truth.update(self.truth_state(acct, arrived.date()))
        self.rows.append((arrived, len(self.rows), row, truth))
        return row

    def place_tied(self, deal):
        """Arrival date for a signal tied to this deal, or None when it cannot be placed inside the window."""
        acct = self.w.accounts[deal["account_id"]]
        created = parse_date(deal["created_date"])
        lo = max(self.start, parse_date(acct["created_date"]))
        lead_min, lead_max = self.g["lead_days"]["min"], self.g["lead_days"]["max"]
        room = (created - lo).days
        if room < lead_min:
            return None
        return created - timedelta(days=self.rng.randint(lead_min, min(lead_max, room)))

    def random_place(self, acct):
        lo = max(self.start, parse_date(self.w.accounts[acct]["created_date"]))
        days = (self.end - lo).days
        return lo + timedelta(days=self.rng.randint(0, days))

    def report(self, typ, acct, day, kind, tied_deal="", forced_name=None):
        """One real-world event, reported by the primary feed and sometimes by a second feed."""
        tc, rng = self.g["types"][typ], self.rng
        event_id = self.new_event_id()
        feed = tc["primary_feed"]
        lag, stale = self.lag(feed)
        arrived = self.rand_day_ts(day)
        event_at = arrived - lag
        self.add(feed, typ, acct, arrived, event_at, event_id, kind, stale, tied_deal, forced_name=forced_name)
        if tc["second_feed"] and acct is not None and rng.random() < tc["p_second_report"]:
            skew = self.g["second_report_skew"]
            if rng.random() < skew["p_same_event_time"]:
                ev2 = event_at + timedelta(hours=rng.uniform(-2, 2))
            else:
                ev2 = event_at + timedelta(hours=rng.uniform(*skew["late_hours"]))
            arr2 = arrived + timedelta(hours=rng.uniform(*self.g["second_report_lag_hours"]))
            if arr2 < ev2:
                arr2 = ev2 + timedelta(hours=1)
            if arr2.date() <= self.end:
                self.add(tc["second_feed"], typ, acct, arr2, ev2, event_id, kind, stale, tied_deal, second=1)

    def build(self):
        g, rng, w = self.g, self.rng, self.w
        accts = sorted(w.accounts)
        # reference lists
        non_customers = [a for a in accts if w.accounts[a]["is_customer"] == "false"]
        dnc_ids = rng.sample(non_customers, g["dnc"]["accounts"])
        self.dnc = {}
        for a in sorted(dnc_ids):
            if rng.random() < g["dnc"]["from_window_start_share"]:
                self.dnc[a] = self.start
            else:
                self.dnc[a] = self.start + timedelta(days=rng.randint(30, 240))
        new_deals = sorted((d for d in w.deals if d["cohort"] == "in_window" and d["source"] != "expansion"), key=lambda d: d["deal_id"])
        # events by type
        for typ in sorted(g["types"]):
            tc = g["types"][typ]
            n_tied = round(tc["events"] * tc["tied_fraction"])
            placed = 0
            if n_tied:
                order = rng.sample(new_deals, len(new_deals))
                for deal in order:
                    if placed == n_tied:
                        break
                    day = self.place_tied(deal)
                    if day is None:
                        continue
                    self.report(typ, deal["account_id"], day, "tied", tied_deal=deal["deal_id"])
                    placed += 1
            for _ in range(tc["events"] - placed):
                if rng.random() < g["p_non_account"]:
                    name = self.fake_company(rng.random() < g["p_non_account_near_miss"])
                    day = self.start + timedelta(days=rng.randint(0, (self.end - self.start).days))
                    dom = "" if rng.random() < 0.7 else _compact(name) + ".example"
                    self.report(typ, None, day, "non_account", forced_name=(name, dom, "non_account"))
                else:
                    acct = rng.choice(accts)
                    self.report(typ, acct, self.random_place(acct), "random")
        # do-not-contact extra signals
        types = sorted(g["types"])
        for _ in range(g["dnc"]["extra_signals"]):
            acct = rng.choice(sorted(self.dnc))
            self.report(rng.choice(types), acct, self.random_place(acct), "dnc_extra")
        # bursts: many website visits on one account in one day
        for b in range(g["bursts"]["count"]):
            acct = rng.choice(accts)
            day = self.random_place(acct)
            burst = f"B{b + 1:03d}"
            feed = "site_analytics"
            name, dom, variant = self.name_for(feed, acct)
            for _ in range(g["bursts"]["size"]):
                arrived = self.rand_day_ts(day, 7, 19)
                self.add(feed, "web_visit", acct, arrived, arrived - timedelta(hours=rng.uniform(0, 3)), self.new_event_id(),
                         "burst", False, burst=burst, forced_name=(name, dom, variant))
        return self.finish()

    def finish(self):
        g, rng = self.g, self.rng
        self.rows.sort(key=lambda t: (t[0], t[1]))
        out_rows, truths = [], []
        for i, (_, _, row, truth) in enumerate(self.rows, start=1):
            row["signal_id"] = f"S{i:06d}"
            out_rows.append(row)
            truths.append(truth)
        # malformed rows
        final = []
        for row, truth in zip(out_rows, truths):
            final.append((row, truth))
            if rng.random() >= g["malformed_rate"]:
                continue
            reason = _weighted(rng, g["malformed_weights"])
            truth["malformed_reason"] = reason
            if reason == "missing_type":
                row["signal_type"] = ""
            elif reason == "unknown_type":
                row["signal_type"] = "intent_spike"
            elif reason == "bad_timestamp":
                row["arrived_at"] = "2026-02-30T25:61:00"
            elif reason == "arrival_before_event":
                row["arrived_at"], row["event_at"] = row["event_at"], row["arrived_at"]
            elif reason == "no_company_identifier":
                row["company_name"], row["domain"] = "", ""
            elif reason == "unknown_feed":
                row["feed"] = "legacy_export"
            elif reason == "duplicate_signal_id":
                truth["malformed_reason"] = ""
                copy_t = dict(truth)
                copy_t["malformed_reason"] = "duplicate_signal_id"
                copy_t["is_copy"] = 1
                final.append((dict(row), copy_t))
        rows, truth_rows = [], []
        for n, (row, truth) in enumerate(final, start=1):
            rows.append(row)
            t = dict(truth)
            t["row_number"] = n
            t["signal_id"] = row["signal_id"]
            truth_rows.append(t)
        return rows, truth_rows


def rep_status_rows(gcfg):
    return [{"rep_id": r["rep_id"], "status": r["status"], "from_date": r["from"].isoformat(),
             "to_date": r["to"].isoformat() if r["to"] else ""} for r in gcfg["rep_status"]]


def generate(out_inputs=None, out_answer=None, data_dir=None, gcfg=None):
    """Write the inputs and the answer file. Returns (signal rows, truth rows)."""
    gcfg = gcfg or load_generator_config()
    out_inputs = out_inputs or HERE / "inputs"
    out_answer = out_answer or HERE / "answer"
    world = World(data_dir or REPO_ROOT / "data" / "out")
    b = Builder(gcfg, world)
    rows, truth = b.build()
    write_csv(out_inputs / "signals.csv", SIGNAL_FIELDS, rows)
    write_csv(out_inputs / "account_domains.csv", ["account_id", "domain"],
              [{"account_id": a, "domain": d} for a, d in sorted(b.domains.items())])
    write_csv(out_inputs / "account_flags.csv", ["account_id", "do_not_contact_from"],
              [{"account_id": a, "do_not_contact_from": d.isoformat()} for a, d in sorted(b.dnc.items())])
    write_csv(out_inputs / "rep_status.csv", ["rep_id", "status", "from_date", "to_date"], rep_status_rows(gcfg))
    write_csv(out_answer / "signals_truth.csv", TRUTH_FIELDS, truth)
    return rows, truth


if __name__ == "__main__":
    generate()

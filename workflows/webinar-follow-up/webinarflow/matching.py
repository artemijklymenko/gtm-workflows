"""Match a registrant to an account and a contact. Domain first, then company name. Personal domains are never attached."""
import difflib
import re
from functools import lru_cache
from pathlib import Path

from .common import read_csv
from .intake import domain_kind, domain_of


def norm_name(s, cfg):
    m = cfg["matching"]
    s = (s or "").lower().replace("&", " and ")
    toks = re.sub(r"[^a-z0-9 ]", " ", s).split()
    toks = [m["abbreviations"].get(t, t) for t in toks]
    toks = [t for t in toks if t not in set(m["legal_suffixes"])]
    return " ".join(toks)


class Matcher:
    def __init__(self, crm, inputs_dir, cfg):
        self.cfg, self.crm = cfg, crm
        inputs_dir = Path(inputs_dir)
        self.domains = {}
        for r in read_csv(inputs_dir / "crm_account_domains.csv"):
            self.domains.setdefault(r["domain"], []).append(r["account_id"])
        self.contacts = {r["email"]: r for r in read_csv(inputs_dir / "crm_contacts.csv")}
        self.norm_accounts = {a: norm_name(crm.accounts[a]["name"], cfg) for a in sorted(crm.accounts)}
        # one matcher per account with the account name fixed as the second sequence: the typed name is swapped in, so the account side is indexed once
        self._sm = {a: difflib.SequenceMatcher(None, "", n) for a, n in self.norm_accounts.items()}
        self._cache = {}

    def scores(self, typed, candidates=None):
        """Sorted list of (score, account_id), best first, for the typed company name."""
        t = norm_name(typed, self.cfg)
        if not t:
            return []
        key = (t, tuple(candidates) if candidates else None)
        if key in self._cache:
            return self._cache[key]
        out = []
        for a in (candidates or sorted(self.norm_accounts)):
            sm = self._sm[a]
            sm.set_seq1(t)
            if not candidates and (sm.real_quick_ratio() < 0.5 or sm.quick_ratio() < 0.5):
                continue
            out.append((round(sm.ratio(), 4), a))
        out.sort(key=lambda x: (-x[0], x[1]))
        self._cache[key] = out
        return out

    def _known(self, ranked, as_of):
        if not as_of:
            return ranked
        return [x for x in ranked if self.crm.accounts[x[1]]["created_date"] <= as_of]

    def _decide_by_name(self, ranked):
        m = self.cfg["matching"]
        if not ranked:
            return "none", None, 0.0, None, 0.0
        best = ranked[0]
        second = ranked[1][0] if len(ranked) > 1 else 0.0
        if best[0] >= m["auto_threshold"] and best[0] - second >= m["min_gap"]:
            return "attach", best[1], best[0], None, second
        if best[0] >= m["queue_floor"]:
            return "queue", None, best[0], best[1], second
        return "none", None, best[0], None, second

    def match(self, reg, as_of=None):
        """as_of: accounts created after this date did not exist for the event and are ignored. Returns a dict: status (matched | queue | unmatched), method, account_id, contact_id, guess_account_id, guess_score, reason."""
        cfg = self.cfg
        res = {"status": "unmatched", "method": "", "account_id": "", "contact_id": "", "guess_account_id": "", "guess_score": 0.0, "reason": "", "domain_kind": ""}
        kinds = [(e, domain_kind(domain_of(e), cfg)) for e in reg["emails"]]
        biz = [e for e, k in kinds if k == "business"]
        res["domain_kind"] = "business" if biz else sorted({k for _, k in kinds})[0]
        for e in reg["emails"]:
            if e in self.contacts:
                res["contact_id"] = self.contacts[e]["contact_id"]
        if biz:
            dom = domain_of(biz[0])
            cands = [a for a in self.domains.get(dom, []) if not as_of or self.crm.accounts[a]["created_date"] <= as_of] or None
            if cands and len(cands) == 1:
                res.update(status="matched", method="domain", account_id=cands[0])
                return res
            if cands:   # a group domain shared by sibling accounts: the typed name decides
                ranked = self._known(self.scores(reg["company"], sorted(cands)), as_of)
                kind, acc, sc, guess, _ = self._decide_by_name(ranked)
                if kind == "attach":
                    res.update(status="matched", method="domain+name", account_id=acc, guess_score=sc)
                else:
                    g = ranked[0] if ranked else (0.0, "")
                    res.update(status="queue", method="shared_domain", reason="shared_domain_ambiguous", guess_account_id=g[1], guess_score=g[0])
                return res
            if cfg["matching"]["name_only_on_business_domain"]:
                kind, acc, sc, guess, _ = self._decide_by_name(self._known(self.scores(reg["company"]), as_of))
                if kind == "attach":
                    res.update(status="matched", method="name", account_id=acc, guess_score=sc)
                elif kind == "queue":
                    res.update(status="queue", method="name", reason="weak_name_match", guess_account_id=guess, guess_score=sc)
                else:
                    res.update(status="unmatched", reason="no_account", guess_score=sc)
            return res
        # personal or academic domain: never attached
        ranked = self._known(self.scores(reg["company"]), as_of)
        g = ranked[0] if ranked else (0.0, "")
        res.update(status="queue", method="personal_domain", reason="personal_domain" if res["domain_kind"] == "personal" else "academic_domain",
                   guess_account_id=g[1] if g[0] >= self.cfg["matching"]["queue_floor"] else "", guess_score=g[0] if g[0] >= self.cfg["matching"]["queue_floor"] else 0.0)
        return res

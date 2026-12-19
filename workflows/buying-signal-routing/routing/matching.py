"""Stage 2: entity matching. A confidence rule, and a queue for a person instead of a guess."""
import re
import unicodedata
from difflib import SequenceMatcher


def normalize(name, cfg):
    """Lower case, no accents, '&' read as 'and', punctuation out, legal suffixes dropped, spaces collapsed."""
    s = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " and ")
    s = re.sub(r"(?<=\w)\.(?=\w)", "", s)       # b.v. -> bv, s.r.l. -> srl
    s = re.sub(r"[^a-z0-9]+", " ", s)
    toks = s.split()
    if cfg["drop_leading_the"] and toks and toks[0] == "the":
        toks = toks[1:]
    suffixes = set(cfg["legal_suffixes"])
    while len(toks) > 1 and toks[-1] in suffixes:
        toks.pop()
    return " ".join(toks)


def normalize_domain(domain):
    d = domain.strip().lower()
    d = re.sub(r"^[a-z]+://", "", d)
    d = d.split("/")[0]
    return d[4:] if d.startswith("www.") else d


class Matcher:
    def __init__(self, ctx, cfg):
        self.ctx = ctx
        self.cfg = cfg["matching"]
        self.norm = {aid: normalize(a["name"], self.cfg) for aid, a in ctx.accounts.items()}
        self.by_letter = {}
        for aid in sorted(ctx.accounts):
            self.by_letter.setdefault(self.norm[aid][:1], []).append(aid)
        self._cache = {}

    def _scored(self, norm_name):
        """All accounts that share the first letter with a score of at least the floor, best first. Cached."""
        if norm_name not in self._cache:
            out = []
            for aid in self.by_letter.get(norm_name[:1], []):
                sm = SequenceMatcher(None, norm_name, self.norm[aid])
                if sm.real_quick_ratio() < self.cfg["ambiguous_floor"] or sm.quick_ratio() < self.cfg["ambiguous_floor"]:
                    continue
                ratio = round(sm.ratio(), 4)
                if ratio >= self.cfg["ambiguous_floor"]:
                    out.append((ratio, aid))
            out.sort(key=lambda t: (-t[0], t[1]))
            self._cache[norm_name] = out
        return self._cache[norm_name]

    def match(self, name, domain, day):
        """Return a dict: status (matched, ambiguous, no_account), account_id, confidence, method, reason, candidates."""
        c = self.cfg
        norm = normalize(name, c) if name else ""
        host = normalize_domain(domain) if domain else ""
        dom_acct = self.ctx.domain_to_account.get(host) if host else None
        if dom_acct is not None and not self.ctx.known(dom_acct, day):
            dom_acct = None
        cands = [(s, a) for s, a in self._scored(norm) if self.ctx.known(a, day)] if norm else []
        res = {"status": "", "account_id": "", "confidence": 0.0, "method": "", "reason": "", "candidates": cands[:3], "domain_account": dom_acct or ""}
        if not norm:
            if dom_acct:
                res.update(status="matched", account_id=dom_acct, confidence=c["domain_only_confidence"], method="domain_only")
            else:
                res.update(status="no_account", reason="domain_unknown")
            return res
        if not cands:
            if dom_acct:
                res.update(status="ambiguous", reason="domain_name_conflict", account_id="")
            else:
                res.update(status="no_account", reason="name_not_found")
            return res
        best_s, best_a = cands[0]
        second_s = cands[1][0] if len(cands) > 1 else 0.0
        if dom_acct and dom_acct != best_a:
            res.update(status="ambiguous", reason="domain_name_conflict")
            return res
        if dom_acct == best_a:
            conf = best_s if best_s >= c["auto_threshold"] else c["domain_confirm_confidence"]
            res.update(status="matched", account_id=best_a, confidence=conf, method="name_and_domain")
            return res
        exact = best_s >= 1.0 and second_s < 1.0      # the only account whose normalised name is identical
        if best_s >= c["auto_threshold"] and (exact or best_s - second_s >= c["min_gap"]):
            res.update(status="matched", account_id=best_a, confidence=best_s, method="name_exact" if exact else "name")
            return res
        res.update(status="ambiguous", reason="close_second" if best_s >= c["auto_threshold"] else "low_confidence")
        return res

"""Step 2: match a lead to an existing account. Contact email first, then account domain, then company name."""
from difflib import SequenceMatcher

from .common import fold

STOP = {"the", "and", "of", "group", "services", "svcs", "service"}


def normalise_name(text, legal):
    toks = [t for t in fold(text).split() if t not in set(legal)]
    return " ".join(toks)


class Matcher:
    def __init__(self, crm, cfg):
        self.crm = crm
        self.threshold = cfg["matching"]["name_similarity"]
        self.legal = cfg["matching"]["legal_suffixes"]
        self.index, self.norm = {}, {}
        for aid in sorted(crm.accounts):
            n = normalise_name(crm.accounts[aid]["name"], self.legal)
            self.norm[aid] = n
            for tok in set(n.split()) - STOP:
                self.index.setdefault(tok, []).append(aid)

    def _status(self, aid):
        crm = self.crm
        if aid in crm.customers:
            status = "customer"
        elif aid in crm.open_deals:
            status = "open_deal"
        else:
            status = "known_prospect"
        acct = crm.accounts[aid]
        deal = crm.open_deals.get(aid)
        return {"account_id": aid, "status": status, "owner_ae": acct["owner_ae_id"], "deal_owner": deal["owner_ae_id"] if deal else "",
                "csm": crm.customers[aid]["csm_id"] if aid in crm.customers else "", "segment_id": acct["segment_id"], "account_name": acct["name"]}

    def by_name(self, company, country):
        """Best account by name. Ambiguous or country-conflicting names give no match."""
        typed = normalise_name(company, self.legal)
        if not typed:
            return None, "no_company_text"
        cands = {a for tok in set(typed.split()) - STOP for a in self.index.get(tok, [])}
        scored = []
        for aid in sorted(cands):
            if country and self.crm.accounts[aid]["country"] != country:
                continue
            r = SequenceMatcher(None, typed, self.norm[aid]).ratio()
            if r >= self.threshold:
                scored.append((r, aid))
        scored.sort(key=lambda x: (-x[0], x[1]))
        if not scored:
            return None, "no_name_match"
        if len(scored) > 1 and scored[0][0] - scored[1][0] < 0.03:
            return None, "ambiguous_name"
        return scored[0][1], "name"

    def match(self, lead):
        """Returns a dict: account_id (or ''), how, confidence, status, owner_ae, csm, flags."""
        none = {"account_id": "", "how": "none", "confidence": "", "status": "none", "owner_ae": "", "deal_owner": "", "csm": "", "segment_id": "", "account_name": "", "flags": []}
        crm = self.crm
        aid = crm.contact_account.get(lead["email"])
        if aid:
            return {**self._status(aid), "how": "contact", "confidence": "exact", "flags": []}
        aid = crm.domain_account.get(lead["domain"])
        if aid and not lead["personal_email"]:
            return {**self._status(aid), "how": "domain", "confidence": "exact", "flags": []}
        aid, how = self.by_name(lead["company"], lead["country"])
        if aid:
            return {**self._status(aid), "how": "name", "confidence": "probable", "flags": ["name_match_only"]}
        return {**none, "flags": [how] if how in ("ambiguous_name",) else []}

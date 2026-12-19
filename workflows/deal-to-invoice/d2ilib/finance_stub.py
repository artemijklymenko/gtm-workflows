"""A stand-in for a finance system. Not a model of any real product.

A small file-backed store with an API-like interface (create invoice, get invoice, list invoices) and a fault injector driven by
config and a seed: timeouts, a success whose response is lost, duplicate delivery, rejected payloads with a reason, an outage window
and a slow period. All faults are decided from the seed and the call number, so a run repeats exactly.
"""
import hashlib
import json
import os
import random
from datetime import date, timedelta
from pathlib import Path


class FinanceError(Exception):
    pass


class Timeout(FinanceError):
    """The caller cannot tell whether the invoice was created."""


class Unavailable(FinanceError):
    """Nothing was created and nothing was read."""


class Rejected(FinanceError):
    def __init__(self, reason):
        super().__init__(reason)
        self.reason = reason


def payload_hash(payload):
    """Hash of the whole payload, as sent. A key reused with a payload that differs in any field is a different request."""
    return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _in(window, now):
    return bool(window) and window["start"] <= now <= window["end"]


class FinanceStub:
    def __init__(self, path, cfg, faults=None, seed=1, honors=None):
        self.path = Path(path)
        self.cfg = cfg
        self.faults = faults if faults is not None else cfg["faults"]
        self.seed = seed
        self.honors = cfg["finance_stub"]["honors_idempotency_key"] if honors is None else honors
        self.reject_reasons = cfg["finance_stub"]["reject_reasons"]
        self.stats = {"calls": 0, "unavailable": 0, "timeout_not_created": 0, "lost_response": 0, "duplicate_delivered": 0,
                      "rejected": 0, "replayed": 0, "created": 0, "slow_calls": 0}
        if self.path.exists():
            self.state = json.loads(self.path.read_text(encoding="utf-8"))
        else:
            self.state = {"next_number": 1, "invoices": [], "creation_log": []}
            self._save()
        self.state.setdefault("creation_log", [])

    # ---- storage ----
    def _save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(self.state, sort_keys=True, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)          # atomic: a reader never sees a half-written file

    def snapshot(self):
        """Every stored invoice, with no faults. For tests, the error injector and validation. Not part of the API."""
        return [dict(i) for i in self.state["invoices"]]

    def replace_all(self, invoices, next_number=None):
        self.state["invoices"] = [dict(i) for i in invoices]
        if next_number:
            self.state["next_number"] = next_number
        self._save()

    # ---- faults ----
    def _call(self, now):
        self.stats["calls"] += 1
        rng = random.Random(f"{self.seed}:call:{self.stats['calls']}")
        if _in(self.faults.get("outage"), now):
            self.stats["unavailable"] += 1
            raise Unavailable("service unavailable")
        slow = self.faults.get("slow")
        self.stats["slow_calls"] += _in(slow, now)
        rate = slow["timeout_rate"] if _in(slow, now) else self.faults.get("timeout_rate", 0.0)
        if rng.random() < rate:
            self.stats["timeout_not_created"] += 1
            raise Timeout("timed out")
        return rng

    def _reject_reason(self, deal_id):
        r = random.Random(f"{self.seed}:reject:{deal_id}")
        if r.random() < self.faults.get("reject_rate", 0.0):
            return self.reject_reasons[r.randrange(len(self.reject_reasons))]
        return None

    # ---- API ----
    def create_invoice(self, payload, idempotency_key, now):
        rng = self._call(now)
        reason = self._reject_reason(payload["deal_id"])
        if reason and not self._find(idempotency_key):
            self.stats["rejected"] += 1
            raise Rejected(reason)
        replayed = bool(self.honors and self._find(idempotency_key))
        inv = self._create_once(payload, idempotency_key, now, "request")
        if rng.random() < self.faults.get("duplicate_delivery_rate", 0.0):
            self.stats["duplicate_delivered"] += 1
            self._create_once(payload, idempotency_key, now, "duplicate_delivery")
        if rng.random() < self.faults.get("lost_response_rate", 0.0):
            self.stats["lost_response"] += 1
            raise Timeout("response lost")
        return dict(inv, replayed=replayed)          # `replayed` is in the response only, never stored

    def _find(self, key):
        return [i for i in self.state["invoices"] if i["idempotency_key"] == key]

    def creations(self, key):
        """How each stored invoice for this key came to be: 'request' (a create call from the caller) or 'duplicate_delivery' (the same request arriving twice).
        Test and validation view, not part of the API. A replay of a known key is not a creation."""
        return [e["via"] for e in self.state["creation_log"] if e["key"] == key]

    def _create_once(self, payload, key, now, via="request"):
        known = self._find(key)
        if known and self.honors:
            if known[0].get("payload_hash") != payload_hash(payload):
                self.stats["rejected"] += 1
                raise Rejected("idempotency_key_reused_with_different_payload")
            self.stats["replayed"] += 1
            return known[0]
        n = self.state["next_number"]
        self.state["next_number"] = n + 1
        slow = self.faults.get("slow")
        created = now + timedelta(minutes=slow["latency_minutes"]) if _in(slow, now) else now
        inv_date = payload["invoice_date"] or created.date().isoformat()
        inv = dict(payload)
        inv.update({"payload_hash": payload_hash(payload), "invoice_id": f"FIN-{n:06d}", "invoice_number": f"INV-{n:06d}", "invoice_date": inv_date, "created_at": created.isoformat(),
                    "due_date": (date.fromisoformat(inv_date) + timedelta(days=int(payload["payment_terms_days"]))).isoformat(),
                    "status": "issued" if inv_date <= created.date().isoformat() else "scheduled"})
        self.state["invoices"].append(inv)
        self.state["creation_log"].append({"key": key, "via": via})
        self.stats["created"] += 1
        self._save()
        return inv

    def get_invoice(self, invoice_id, now):
        self._call(now)
        for i in self.state["invoices"]:
            if i["invoice_id"] == invoice_id:
                return dict(i)
        return None

    def list_invoices(self, now, **filters):
        self._call(now)
        return [dict(i) for i in self.state["invoices"] if all(i.get(k) == v for k, v in filters.items())]

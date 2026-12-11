"""The whole pipeline on a simulated clock: close, gate, fix queue, build, send, redrive, reconcile, monitor.

Nothing sleeps. One tick is `sim.tick_minutes`. Everything the run reads comes from the CRM tables and inputs/. 
"""
import json
import random
import tempfile
from collections import Counter, defaultdict
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path

from .builder import build_invoices, totals
from .crm import load_crm, scope_deals
from .finance_stub import FinanceStub, FinanceError, payload_hash
from .gate import Failure, check_deal, warnings_for
from .inputs import RecordStore, load_inputs
from .money import D
from .monitor import Monitor
from .reconcile import expected_from_invoices, reconcile
from .sender import ProcessKilled, Sender


class DealRec:
    def __init__(self, deal_id, closed_at):
        self.deal_id, self.closed_at = deal_id, closed_at
        self.reasons_at_close = []
        self.ready_at_close = False
        self.ready_at = None
        self.keys = []
        self.fix_rows = []
        self.warnings = []             # (reason, detail) findings that did not stop the deal


class Result:
    pass


class RequoteBlocked(Exception):
    """A built invoice would take a deal and period that another quote's invoice already holds."""


class KillPlan:
    """Kills the sender at the nth time it reaches a point (counted over the whole run, restarts included). plan: list of (point, n)."""

    def __init__(self, plan):
        self.plan, self.counts, self.fired = list(plan), Counter(), []

    def __call__(self, point, item):
        self.counts[point] += 1
        if (point, self.counts[point]) in self.plan:
            self.plan.remove((point, self.counts[point]))
            self.fired.append((point, item.key))
            raise ProcessKilled(point)


def run_pipeline(cfg, crm, inputs, store_factory, workdir, seed=None, faults=None, worker_down=(), name="run", honors=None, state_dir=None, kills=(), events=()):
    """Run one simulation. `store_factory()` returns a fresh RecordStore. Returns a Result.

    The finance file and the send queue live in `state_dir`. Without it a new empty folder is made inside `workdir`, so a run never meets old state
    and nothing is deleted. Passing a `state_dir` that already holds state resumes it: that is how replay and restart are tested.
    `kills` is a list of (point, n): the sender process is killed the nth time it reaches the point and restarted from the queue on disk.
    `events` is a list of (time, deal_id, kind, fn): at that tick `fn(crm, store)` changes the CRM side. kind "edit" changes it silently (nothing is told);
    kind "requote" also sends the deal through the gate again, as a new accepted quote would."""
    seed = cfg["seed"] if seed is None else seed
    faults = deepcopy(cfg["faults"]) if faults is None else faults
    tick = timedelta(minutes=cfg["sim"]["tick_minutes"])
    store = store_factory()
    Path(workdir).mkdir(parents=True, exist_ok=True)
    state = Path(state_dir) if state_dir else Path(tempfile.mkdtemp(prefix=f"{name}_{seed}_", dir=workdir))
    state.mkdir(parents=True, exist_ok=True)
    finance = FinanceStub(state / "finance.json", cfg, faults, seed, honors)
    plan = KillPlan(kills)
    queue_path = state / "queue.sqlite"
    sender, monitor = Sender(finance, cfg, queue_path, hook=plan, guard=lambda item, now: guard(item, now)), Monitor(cfg)
    restarts = 0
    pending_events = sorted(events, key=lambda e: e[0])
    guard_cache = {}
    ids = sorted(scope_deals(crm, cfg), key=lambda d: (inputs.close_times[d], d))
    recs = {d: DealRec(d, inputs.close_times[d]) for d in ids}
    t = (min(r.closed_at for r in recs.values()) - timedelta(days=cfg["sim"]["lead_days"])).replace(hour=0, minute=0)
    t_end = max(r.closed_at for r in recs.values()) + timedelta(days=cfg["sim"]["tail_days"])
    t0 = t
    waiting_close = list(ids)
    fix_rows, expected, recon_runs = [], {}, []
    last_recon, recon_due = [], False
    mon_every = cfg["monitor"]["interval_minutes"]
    redrive_hour, recon_hour = cfg["dlq"]["redrive_hour"], cfg["reconciliation"]["run_hour"]
    owner_delay = cfg["gate"]["fix_delay_hours"]
    redriven, recon_failed = 0, 0

    def make_ready(rec, now):
        invs = build_invoices(rec.deal_id, crm, store, cfg, datetime.fromisoformat(crm.deals[rec.deal_id]["close_date"]).date())
        held = [sender.slot_conflict(i) for i in invs if sender.slot_conflict(i)]
        if held:
            raise RequoteBlocked(f"{invs[0]['quote_id']} would take periods already held by {held[0]}")
        rec.ready_at = now                       # only after the build worked: a failed build leaves the deal where it was
        rec.keys = [i["idempotency_key"] for i in invs]
        expected.update(expected_from_invoices(invs, now))
        for i in invs:
            sender.enqueue(i, now)

    def run_gate(rec, now):
        """Gate, then build, for one deal. Whatever goes wrong with this deal (a failed check, an error in the gate, an error in the builder)
        becomes fix-queue failures for this deal. Nothing here can stop the other deals."""
        roles = cfg["gate"]["owner_roles"]
        try:
            failures = check_deal(rec.deal_id, crm, store, cfg)
        except Exception as e:
            return [Failure(rec.deal_id, "gate_error", roles["gate_error"], f"{type(e).__name__}: {e}")]
        if failures:
            return failures
        try:
            rec.warnings = warnings_for(rec.deal_id, crm, store, cfg)
            make_ready(rec, now)
        except RequoteBlocked as e:
            return [Failure(rec.deal_id, "requote_after_invoice", roles["requote_after_invoice"], str(e))]
        except Exception as e:
            return [Failure(rec.deal_id, "build_failed", roles["build_failed"], f"{type(e).__name__}: {e}")]
        return []

    def fingerprint(deal_id):
        q = crm.quote_by_deal.get(deal_id)
        qid = q["quote_id"] if q else ""
        return json.dumps([store.billing(crm.customer_id(deal_id)), store.quote(qid), store.lines(qid), crm.deals[deal_id]["amount_eur"], qid], sort_keys=True, default=str)

    def guard(item, now):
        """Before a create call: is the deal still what it was when it became ready? Returns a reason to stop, or None."""
        fp = fingerprint(item.deal_id)
        hit = guard_cache.get(item.deal_id)
        if hit is None or hit[0] != fp:
            try:
                failures = check_deal(item.deal_id, crm, store, cfg)
                if failures:
                    result = ("gate:" + "+".join(sorted(f.reason for f in failures)), {})
                else:
                    invs = build_invoices(item.deal_id, crm, store, cfg, datetime.fromisoformat(crm.deals[item.deal_id]["close_date"]).date())
                    result = (None, {i["idempotency_key"]: payload_hash(i) for i in invs})
            except Exception as e:
                result = (f"error:{type(e).__name__}", {})
            hit = guard_cache[item.deal_id] = (fp, result)
        reason, hashes = hit[1]
        if reason is None and item.key not in hashes:
            reason = "quote_changed"
        elif reason is None and hashes[item.key] != payload_hash(item.payload):
            reason = "payload_changed"
        if reason:
            rec = recs[item.deal_id]
            if not any(r["reason"] == "changed_after_ready" for r in rec.fix_rows):
                open_rows(rec, [Failure(item.deal_id, "changed_after_ready", cfg["gate"]["owner_roles"]["changed_after_ready"], f"{reason} (first seen on {item.key})")], now)
        return reason

    def open_rows(rec, failures, now):
        for f in failures:
            r = random.Random(f"{seed}:fix:{rec.deal_id}:{f.reason}:{len(rec.fix_rows)}")
            lo, hi = owner_delay[f.owner_role]
            manual = f.reason in cfg["gate"]["manual_only"]          # no owner correction in this simulation can close it: the row stays open
            row = {"deal_id": rec.deal_id, "reason": f.reason, "owner_role": f.owner_role, "detail": f.detail, "opened_at": now,
                   "due_at": None if manual else now + timedelta(hours=r.uniform(lo, hi)), "resolved_at": None}
            rec.fix_rows.append(row)
            fix_rows.append(row)

    while t <= t_end:
        # 0. changes on the CRM side that the test scenario schedules
        while pending_events and pending_events[0][0] <= t:
            _, ev_deal, ev_kind, ev_fn = pending_events.pop(0)
            ev_fn(crm, store)
            if ev_kind == "requote":
                failures = run_gate(recs[ev_deal], t)
                if failures:
                    open_rows(recs[ev_deal], failures, t)
        # 1. deals that closed since the last tick enter the gate
        while waiting_close and recs[waiting_close[0]].closed_at <= t:
            rec = recs[waiting_close.pop(0)]
            failures = run_gate(rec, t)
            rec.reasons_at_close = [f.reason for f in failures]
            rec.ready_at_close = not failures
            if failures:
                open_rows(rec, failures, t)
        # 2. fix rows that are due: the owner corrects the record, then the gate runs again for that deal
        touched = set()
        for row in fix_rows:
            if row["resolved_at"] is None and row["due_at"] is not None and row["due_at"] <= t:
                store.fix(row["deal_id"], row["reason"])
                row["resolved_at"] = t
                touched.add(row["deal_id"])
        for d in sorted(touched):
            rec = recs[d]
            if rec.ready_at is None and all(r["resolved_at"] for r in rec.fix_rows):
                failures = run_gate(rec, t)
                if failures:
                    open_rows(rec, failures, t)
        # 3. sender, unless the worker is down
        if not any(a <= t <= b for a, b in worker_down):
            while True:
                try:
                    sender.step(t)
                    break
                except ProcessKilled:
                    old, log = sender, sender.call_log
                    old.close()
                    sender = Sender(finance, cfg, queue_path, hook=plan, guard=guard)      # a new process reads the queue from disk
                    sender.call_log, sender._call_times = log, [x for x, _ in log]
                    sender.stats = old.stats
                    sender.recovered += old.recovered
                    restarts += 1
        # 4. daily redrive
        if t.hour == redrive_hour and t.minute < cfg["sim"]["tick_minutes"]:
            redriven += sender.redrive(t)
        # 5. daily reconciliation. If finance cannot be read, it tries again on the next tick.
        if t.hour == recon_hour and t.minute < cfg["sim"]["tick_minutes"]:
            recon_due = True
        if recon_due:
            try:
                listing = finance.list_invoices(t)
                last_recon = reconcile(expected, listing, t, cfg, sender.queue_states())
                recon_runs.append((t, last_recon))
                recon_due = False
            except FinanceError:
                recon_failed += 1
        # 6. monitor
        if int((t - t0).total_seconds() // 60) % mon_every == 0:
            monitor.evaluate(t, sender, last_recon)
        t += tick

    out = Result()
    out.cfg, out.seed, out.faults, out.recs, out.fix_rows = cfg, seed, faults, recs, fix_rows
    out.sender, out.finance, out.monitor, out.expected = sender, finance, monitor, expected
    out.recon_runs, out.t0, out.t_end, out.redriven, out.store = recon_runs, t0, t_end, redriven, store
    out.worker_down, out.recon_failed = list(worker_down), recon_failed
    out.state_dir, out.restarts, out.kills_fired = state, restarts, plan.fired
    return out


def deal_state(res, deal_id):
    """The one named place a deal is in at the end: fix_queue, send_queue, dead_letter or invoiced."""
    rec = res.recs[deal_id]
    if rec.ready_at is None:
        return "fix_queue"
    items = [res.sender.items[k] for k in rec.keys]
    if all(i.state == "sent" for i in items):
        return "invoiced"
    if any(i.state == "dead" for i in items):
        return "dead_letter"
    return "send_queue"


def issued_at(res, deal_id):
    """When finance created invoice 1 of the deal (finance's own stamp), or None."""
    for inv in res.finance.snapshot():
        if inv["deal_id"] == deal_id and inv["period_no"] == 1:
            return datetime.fromisoformat(inv["created_at"])
    return None


def check_invariants(res):
    """Violations as a list of strings. Empty means the invariants hold. Which ones apply depends on whether finance honors idempotency keys.

    Finance honors keys:  1. every deal is in one named place and a deal that is invoiced has each key once in finance;
                          2. no key appears twice; 3. finance equals the schedule built from the quote for invoiced deals;
                          4. no item ever goes past its attempt limit (it must be dead-lettered).
    Finance ignores keys: 2 becomes two claims. The sender created no key twice (every extra invoice came from a duplicate delivery, which the
                          stand-in logs), and the extras are exactly what reconciliation reports as duplicates. 3 is checked on the first
                          invoice per key.
    Both:                 5. reconciliation finds nothing but duplicates and missing invoices that sit in a named queue.
    """
    bad = []
    honors = res.finance.honors
    snap = res.finance.snapshot()
    by_key, by_slot = Counter(i["idempotency_key"] for i in snap), Counter((i["deal_id"], i["period_no"]) for i in snap)
    log = {k: res.finance.creations(k) for k in by_key}
    if honors:
        for s_, n in sorted(by_slot.items()):
            if n > 1:
                bad.append(f"duplicate invoices for {s_[0]} period {s_[1]}: {n}")
    else:
        for k, via in sorted(log.items()):
            if via.count("request") > 1:
                bad.append(f"sender created key {k} {via.count('request')} times")
            if by_key[k] != len(via):
                bad.append(f"key {k} has {by_key[k]} invoices but {len(via)} creations were logged")
    for d, rec in res.recs.items():
        state = deal_state(res, d)
        if state == "fix_queue" and not any(r["resolved_at"] is None for r in rec.fix_rows) and rec.ready_at is None:
            bad.append(f"{d} in the fix queue with no open row")
        if rec.ready_at is None:
            if any(i["deal_id"] == d for i in snap):
                bad.append(f"{d} not ready but has an invoice")
            continue
        if state == "invoiced":
            for k in rec.keys:
                if by_key.get(k, 0) < 1 or (honors and by_key[k] != 1):
                    bad.append(f"{d} invoiced but key {k} has {by_key.get(k, 0)} invoices")
            first = {}
            for i in snap:
                if i["deal_id"] == d:
                    first.setdefault(i["idempotency_key"], i)
            exp_net = sum((D(res.expected[k]["net"]) for k in rec.keys), D(0))
            exp_gross = sum((D(res.expected[k]["gross"]) for k in rec.keys), D(0))
            if sum((D(i["net"]) for i in first.values()), D(0)) != exp_net or sum((D(i["gross"]) for i in first.values()), D(0)) != exp_gross:
                bad.append(f"{d} totals in finance differ from the schedule built from the quote")
    seen, max_attempts = res.sender.stats["max_attempts_seen"], res.cfg["sender"]["max_attempts"]
    if seen > max_attempts:
        bad.append(f"an item used {seen} attempts in one go, more than the limit of {max_attempts}, and was not dead-lettered")
    found = reconcile(res.expected, snap, res.t_end, res.cfg, res.sender.queue_states())
    dup = {f.key: int(f.detail.split()[0]) for f in found if f.kind == "duplicate"}
    want = {k: len(v) for k, v in log.items() if len(v) > 1}
    if honors:
        want = {}
    if dup != want:
        bad.append(f"reconciliation reports duplicates {dup}, delivery duplicates were {want}")
    for f in found:
        if f.kind not in ("duplicate", "missing") or (f.kind == "missing" and f.queue_state == "no_queue"):
            bad.append(f"reconciliation finding {f.kind} {f.key} ({f.queue_state})")
    return bad


def summary(res):
    states = Counter(deal_state(res, d) for d in res.recs)
    return {"states": dict(states), "invoices_in_finance": len(res.finance.snapshot()), "violations": check_invariants(res)}


def load_env(cfg, data_dir=None, inputs_dir=None):
    """(crm, inputs, store_factory) for run_pipeline."""
    crm, inputs = load_crm(cfg, data_dir), load_inputs(cfg, inputs_dir)
    return crm, inputs, (lambda: RecordStore(crm, inputs, cfg))

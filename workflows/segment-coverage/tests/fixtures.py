"""Tiny hand-made tables for tests."""
import datetime as dt

D = dt.date


def make_deal(did, ae, seg, outcome, amount=100.0, source="inbound", created="2026-01-05", close="2026-03-05",
              cohort="in_window"):
    return {"deal_id": did, "owner_ae_id": ae, "segment_id": seg, "source": source, "cohort": cohort,
            "outcome": outcome, "amount_eur": float(amount), "created_date": D.fromisoformat(created),
            "close_date": D.fromisoformat(close) if close else None}


def history_for(deals):
    rows = []
    for d in deals:
        start = dt.datetime.combine(d["created_date"], dt.time(9))
        rows.append({"deal_id": d["deal_id"], "change_seq": 1, "from_stage": "", "to_stage": "Discovery",
                     "changed_at": start, "amount_eur": d["amount_eur"]})
        if d["outcome"] != "open":
            end = dt.datetime.combine(d["close_date"], dt.time(9))
            rows.append({"deal_id": d["deal_id"], "change_seq": 2, "from_stage": "Discovery",
                         "to_stage": "Closed Won" if d["outcome"] == "won" else "Closed Lost",
                         "changed_at": end, "amount_eur": d["amount_eur"]})
    return rows


def rep(rid, segs, start="2023-01-02", mgr="M1", role="Account Executive"):
    return {"rep_id": rid, "role": role, "manager_id": mgr, "start_date": D.fromisoformat(start),
            "covered": list(segs), "segments_covered": ";".join(segs), "quota": 100.0}


def tiny_tables():
    """One segment S1, two AEs. R1: 4 closed, 2 won. R2: 6 closed, 1 won. All inbound.
    Segment: 10 closed, 3 won, rate 0.30."""
    deals = []
    deals += [make_deal(f"a{i}", "R1", "S1", "won" if i < 2 else "lost", amount=100 * (i + 1)) for i in range(4)]
    deals += [make_deal(f"b{i}", "R2", "S1", "won" if i < 1 else "lost", amount=300) for i in range(6)]
    deals += [make_deal("o1", "R2", "S1", "open", close=None)]
    return {"deals": deals, "history": history_for(deals), "snapshots": [],
            "reps": [rep("R1", ["S1"]), rep("R2", ["S1"])],
            "segments": [{"segment_id": "S1"}], "accounts": []}

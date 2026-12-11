"""The pipeline: intake, match, enrich, classify, score, route, schedule on the simulated clock, write to the CRM stand-in."""
import datetime as dt
from pathlib import Path

from .classify import classify, load_competitors
from .clock import Clock
from .common import BUILD_DIR, REPO_ROOT, fmt_dt, parse_dt, read_csv, write_csv
from .compose import question_topic
from .crm import CRMStore
from .crmstate import CRMState
from .enrich import Enricher
from .intake import InputError, domain_of, intake, overlay_late, read_rows
from .matching import Matcher
from .route import load_lists, plan
from .score import engagement, share_watched

TASK_TARGET_KINDS = ("ae_task", "sdr_task")


class Context:
    def __init__(self, cfg, inputs_dir=None, repo=REPO_ROOT):
        self.cfg = cfg
        self.inputs_dir = Path(inputs_dir) if inputs_dir else Path(repo) / cfg["inputs_dir"]
        self.crm = CRMState(Path(repo) / cfg["data_dir"])
        self.matcher = Matcher(self.crm, self.inputs_dir, cfg)
        self.comps = load_competitors(self.inputs_dir)
        self.lists, self.messages = load_lists(self.inputs_dir)
        self.clock = Clock(cfg)
        ws = read_rows(self.inputs_dir / "webinars.csv", ["webinar_id", "title", "topic", "start", "end", "duration_minutes"])
        self.webinars = {w["webinar_id"]: w for w in sorted(ws, key=lambda w: w["start"])}
        self.out_of_window = []
        for wid in list(self.webinars):
            end = self.webinars[wid]["end"][:10]
            if not cfg["window"]["start"] <= end <= cfg["as_of"]:
                self.out_of_window.append(wid)


def build_records(ctx, webinar, rows):
    cfg, crm = ctx.cfg, ctx.crm
    res = intake(rows, webinar, cfg)
    enricher = Enricher(ctx.inputs_dir, crm)
    duration = int(webinar["duration_minutes"])
    recs, matched = [], 0
    for reg in res["registrants"]:
        m = ctx.matcher.match(reg, webinar["end"][:10])
        enr = None
        if m["status"] == "unmatched" and m["domain_kind"] == "business":
            enr = enricher.lookup(domain_of(reg["email"]), cfg)
        if m["status"] == "matched":
            matched += 1
        cls = classify(reg, m, enr, crm, ctx.comps, cfg, webinar["end"])
        eng = engagement(reg, duration, cfg)
        rec = {"person_key": reg["person_key"], "webinar_id": webinar["webinar_id"], "reg": reg, "match": m, "enr": enr, "cls": cls, "eng": eng,
               "topic": question_topic(reg["question"], cfg), "share": share_watched(reg, duration)}
        plan(rec, ctx.lists, webinar, crm, cfg)
        recs.append(rec)
    return {"recs": recs, "intake": res, "enrich_lookups": enricher.lookups, "enrich_avoided": matched}


def _frozen_sdr_counts(store, run_end):
    counts = {}
    for t in store.data["task"].values():
        if t["kind"] == "sdr_task" and t["status"] == "open" and parse_dt(t["queued_at"]) <= run_end:
            k = (t["owner_id"], t["queued_at"][:10])
            counts[k] = counts.get(k, 0) + 1
    return counts


def allocate_sdr(items, counts, run_end, clock, cap):
    """items: list of (key, sdr_id, rank). Returns {key: queued_at}. No SDR gets more than `cap` per working day. Overflow moves to the next working day in rank order."""
    out, first = {}, clock.next_open(run_end)
    for sdr in sorted({i[1] for i in items}):
        mine = sorted((i for i in items if i[1] == sdr), key=lambda i: (i[2], i[0]))
        day = first.date()
        for key, _, _ in mine:
            while counts.get((sdr, day.isoformat()), 0) >= cap:
                day = clock.next_working_day(day)
            counts[(sdr, day.isoformat())] = counts.get((sdr, day.isoformat()), 0) + 1
            out[key] = first if day == first.date() else clock.at(day, clock.c["work_start"])
    return out


def write_crm(ctx, webinar, built, store, run_id, run_end):
    """A task or note already queued at or before this run's end keeps its queue time. Only an SDR task planned for a later day can still move."""
    cfg, clock = ctx.cfg, ctx.clock
    recs = built["recs"]
    wid = webinar["webinar_id"]
    cap = cfg["routing"]["sdr_daily_cap"]
    counts = _frozen_sdr_counts(store, run_end)
    pending, planned_keys = [], {"task": set(), "note": set()}
    for rec in recs:
        for a in rec["actions"]:
            is_note = "note" in a["kind"]
            obj = "note" if is_note else "task"
            key = f"{rec['person_key']}|{a['team']}" + (f"|{a['kind']}" if is_note else "")
            a["key"], a["obj"] = key, obj
            planned_keys[obj].add(key)
            old = store.get(obj, key)
            frozen = bool(old and parse_dt(old["queued_at"]) <= run_end and old.get("status", "open") == "open")
            a["frozen"] = frozen
            if a["kind"] == "sdr_task" and not frozen:
                pending.append((key, a["owner_id"], a["rank"]))
    slots = allocate_sdr(pending, counts, run_end, clock, cap)
    c = {"created": 0, "updated": 0, "unchanged": 0}
    for rec in recs:
        reg, cls = rec["reg"], rec["cls"]
        for a in rec["actions"]:
            key, obj = a["key"], a["obj"]
            is_note = obj == "note"
            if a["kind"] == "sdr_task":
                qt = slots.get(key)
            elif a["team"] == "MKT":
                qt = clock.next_batch(run_end)
            else:
                qt = run_end
            old = store.get(obj, key)
            keep = ("queued_at", "due_by") if (a["frozen"] and old) else ()
            if qt is None and old:
                qt = parse_dt(old["queued_at"])
            visible = clock.next_open(qt)
            days = {"ae_task": cfg["routing"]["ae_due_days"], "csm_task": cfg["routing"]["customer_question_due_days"], "sdr_task": cfg["routing"]["sdr_due_days"]}.get(a["kind"])
            due = fmt_dt(clock.at(clock.add_working_days(visible.date(), days), clock.c["work_end"])) if days is not None else ""
            fields = {"webinar_id": wid, "person_key": rec["person_key"], "team": a["team"], "kind": a["kind"], "owner_id": a["owner_id"], "owner_name": a["owner_name"],
                      "account_id": cls["account_id"], "deal_id": a.get("deal_id", ""), "title": a["title"], "body": a["body"], "priority": a["priority"],
                      "queued_at": fmt_dt(qt), "due_by": due, "status": "open"}
            if obj == "note":
                fields = {k: v for k, v in fields.items() if k in ("webinar_id", "person_key", "team", "owner_id", "owner_name", "account_id", "deal_id", "title", "body", "queued_at", "status")}
                keep = ("queued_at",) if (a["frozen"] and old) else ()
            r = store.upsert(obj, key, fields, run_id, run_end, keep=keep)
            c[r] += 1
    # tasks and notes planned earlier that no longer apply: superseded, never deleted
    people = {r["person_key"] for r in recs}
    for obj in ("task", "note"):
        for key in sorted(store.data[obj]):
            t = store.data[obj][key]
            if t["person_key"] in people and t["status"] == "open" and key not in planned_keys[obj]:
                nt = dict(t, status="superseded", updated_at=fmt_dt(run_end))
                store.log.append({"run_id": run_id, "object": obj, "key": key, "action": "updated", "detail": "status"})
                store.data[obj][key] = nt
                c["updated"] += 1
    for rec in recs:
        reg, cls, eng = rec["reg"], rec["cls"], rec["eng"]
        fields = {"webinar_id": wid, "email": reg["email"], "name": reg["name"], "company_typed": reg["company"], "account_id": cls["account_id"],
                  "member_status": "attended" if reg["attended"] else "no_show", "category": cls["category"], "category_reason": cls["reason"], "score": f"{eng['score']:.1f}",
                  "band": eng["band"], "follow_up": rec["follow_up"], "suppression": rec["suppression"]}
        c[store.upsert("member", rec["person_key"], fields, run_id, run_end)] += 1
    return c


def review_queue(ctx, webinar, recs):
    rows = []
    for rec in recs:
        if not rec["follow_up"].startswith("held_for_review"):
            continue
        m, cls, reg = rec["match"], rec["cls"], rec["reg"]
        guess = m["guess_account_id"]
        gname = ctx.crm.accounts[guess]["name"] if guess else ""
        guess_open = bool(guess and ctx.crm.open_deal(guess, webinar["end"]))
        rows.append({"webinar_id": webinar["webinar_id"], "person_key": rec["person_key"], "name": reg["name"], "email": reg["email"], "company_typed": reg["company"],
                     "title_typed": reg["job_title"], "reason": cls["reason"], "best_guess_account_id": guess, "best_guess_name": gname, "guess_score": f"{m['guess_score']:.2f}",
                     "guess_has_open_deal": "yes" if guess_open else "no", "attended": "yes" if reg["attended"] else "no", "score": f"{rec['eng']['score']:.1f}", "band": rec["eng"]["band"],
                     "priority": "high" if guess_open and rec["eng"]["band"] in ("high", "medium") else "normal", "question": reg["question"]})
    rows.sort(key=lambda r: (r["priority"] != "high", r["webinar_id"], -float(r["score"]), r["person_key"]))
    return rows


def run_all(cfg, inputs_dir=None, out_dir=None, repo=REPO_ROOT, store=None, only=None):
    """Runs every webinar: the export, then the late reconciliation, then the same job again. Returns a result dict. Never raises on a bad webinar input."""
    ctx = Context(cfg, inputs_dir, repo)
    out_dir = Path(out_dir) if out_dir else Path(repo) / cfg["out_dir"]
    store = store if store is not None else CRMStore()
    messages = [("info", m) for m in ctx.messages]
    result = {"ctx": ctx, "store": store, "webinars": {}, "run_log": [], "messages": messages, "failed": []}
    for wid, w in ctx.webinars.items():
        if only and wid not in only:
            continue
        if wid in ctx.out_of_window:
            messages.append(("error", f"{wid}: the webinar ends outside the window or after the as-of date {cfg['as_of']}; this webinar was skipped"))
            result["failed"].append(wid)
            continue
        E = parse_dt(w["end"])
        try:
            initial = read_rows(ctx.inputs_dir / f"export_{wid}.csv")
        except InputError as e:
            messages.append(("error", f"{wid}: {e}; this webinar was skipped"))
            result["failed"].append(wid)
            continue
        late = None
        try:
            late = read_rows(ctx.inputs_dir / f"export_{wid}_late.csv")
        except InputError as e:
            messages.append(("warning", f"{wid}: {e}; only the first export was processed"))
        steps = [("1_export", initial, ctx.clock.export_arrival(E))]
        if late is not None:
            steps.append(("2_late", overlay_late(initial, late), ctx.clock.late_arrival(E)))
            steps.append(("3_rerun", overlay_late(initial, late), ctx.clock.late_arrival(E)))
        built = None
        for label, rows, start in steps:
            built = build_records(ctx, w, rows)
            end = ctx.clock.run_end(start, len(rows))
            run_id = f"{wid}/{label}"
            c = write_crm(ctx, w, built, store, run_id, end)
            result["run_log"].append({"webinar_id": wid, "run": label, "run_start": fmt_dt(start), "run_end": fmt_dt(end), "rows_in": len(rows),
                                      "rejected": built["intake"]["counts"]["rejected"], "internal_dropped": built["intake"]["counts"]["internal"],
                                      "registrants": built["intake"]["counts"]["registrants"], "records_created": c["created"], "records_updated": c["updated"],
                                      "records_unchanged": c["unchanged"], "enrichment_lookups": built["enrich_lookups"], "lookups_avoided": built["enrich_avoided"]})
        result["webinars"][wid] = built
    return result


def timing_rows(ctx, store, webinars_built):
    """One row per follow-up: when it was queued, when a person can see it, working hours from the event end."""
    clock, cfg = ctx.clock, ctx.cfg
    cat_of = {}
    for wid, built in webinars_built.items():
        for rec in built["recs"]:
            cat_of[rec["person_key"]] = rec
    rows = []
    for obj in ("task", "note"):
        for key in sorted(store.data[obj]):
            t = store.data[obj][key]
            if t["status"] != "open":
                continue
            rec = cat_of.get(t["person_key"])
            if not rec:
                continue
            kind = t.get("kind") or key.rsplit("|", 1)[1]
            E = parse_dt(ctx.webinars[t["webinar_id"]]["end"])
            q = parse_dt(t["queued_at"])
            vis = clock.next_open(q)
            wh = clock.working_minutes(E, vis) / 60.0
            target = cfg["clock"]["target_working_hours"]
            in_group = kind in TASK_TARGET_KINDS
            rows.append({"webinar_id": t["webinar_id"], "person_key": t["person_key"], "kind": kind, "team": t["team"], "category": rec["cls"]["category"], "band": rec["eng"]["band"],
                         "event_end": fmt_dt(E), "queued_at": t["queued_at"], "visible_at": fmt_dt(vis), "clock_hours": f"{(q - E).total_seconds() / 3600:.2f}", "working_hours": f"{wh:.2f}",
                         "target_group": "yes" if in_group else "no", "within_target": ("yes" if wh <= target else "no") if in_group else ""})
    return rows

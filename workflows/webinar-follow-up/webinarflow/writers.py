"""Writes the pipeline's files in out/. All text is deterministic."""
from pathlib import Path

from .common import write_csv
from .pipeline import review_queue, timing_rows

REG_COLS = ["webinar_id", "person_key", "reg_ids", "name", "email", "company_typed", "job_title", "attended", "minutes_watched", "share_watched", "question", "question_topic",
            "match_status", "match_method", "account_id", "contact_id", "guess_account_id", "guess_score", "enrichment_lookup", "category", "category_reason", "segment_id",
            "score", "band", "suppression", "follow_up", "merge_notes"]


def registrant_rows(result):
    rows = []
    for wid, built in result["webinars"].items():
        for rec in built["recs"]:
            r, m, c, e = rec["reg"], rec["match"], rec["cls"], rec["eng"]
            rows.append({"webinar_id": wid, "person_key": rec["person_key"], "reg_ids": ";".join(r["reg_ids"]), "name": r["name"], "email": r["email"], "company_typed": r["company"],
                         "job_title": r["job_title"], "attended": "yes" if r["attended"] else "no", "minutes_watched": r["minutes"], "share_watched": f"{rec['share']:.2f}",
                         "question": r["question"], "question_topic": rec["topic"], "match_status": m["status"], "match_method": m["method"], "account_id": m["account_id"],
                         "contact_id": m["contact_id"], "guess_account_id": m["guess_account_id"], "guess_score": f"{m['guess_score']:.2f}" if m["guess_account_id"] else "",
                         "enrichment_lookup": "yes" if rec["enr"] is not None else "no", "category": c["category"], "category_reason": c["reason"], "segment_id": c["segment_id"],
                         "score": f"{e['score']:.1f}", "band": e["band"], "suppression": rec["suppression"], "follow_up": rec["follow_up"], "merge_notes": ";".join(r["merge_notes"])})
    return rows


def write_all(result, out_dir):
    out = Path(out_dir)
    ctx, store = result["ctx"], result["store"]
    store.save(out)
    write_csv(out / "registrants.csv", registrant_rows(result), REG_COLS)
    rq, rej, intern, merges = [], [], [], []
    for wid, built in result["webinars"].items():
        rq += review_queue(ctx, ctx.webinars[wid], built["recs"])
        rej += built["intake"]["rejects"]
        intern += built["intake"]["internal"]
        merges += built["intake"]["merges"]
    write_csv(out / "review_queue.csv", rq, ["webinar_id", "person_key", "name", "email", "company_typed", "title_typed", "reason", "best_guess_account_id", "best_guess_name", "guess_score",
                                            "guess_has_open_deal", "attended", "score", "band", "priority", "question"])
    write_csv(out / "rejects.csv", rej, ["reg_id", "webinar_id", "reason_code", "email", "detail"])
    write_csv(out / "internal_dropped.csv", intern, ["reg_id", "webinar_id", "email"])
    write_csv(out / "merged_duplicates.csv", merges, ["webinar_id", "kind", "kept", "reg_ids"])
    write_csv(out / "timing.csv", timing_rows(ctx, store, result["webinars"]),
              ["webinar_id", "person_key", "kind", "team", "category", "band", "event_end", "queued_at", "visible_at", "clock_hours", "working_hours", "target_group", "within_target"])
    write_csv(out / "run_log.csv", result["run_log"], ["webinar_id", "run", "run_start", "run_end", "rows_in", "rejected", "internal_dropped", "registrants", "records_created",
                                                       "records_updated", "records_unchanged", "enrichment_lookups", "lookups_avoided"])
    write_csv(out / "run_messages.csv", [{"level": a, "message": b} for a, b in result["messages"]], ["level", "message"])

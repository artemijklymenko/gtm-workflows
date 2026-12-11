"""Found against planted. The only module besides the generator that reads answer/."""
import csv
from pathlib import Path

from .config import money_short, to_date
from .reports import table


def _read(path):
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def check(res, cfg, answer_dir):
    answer = Path(answer_dir)
    planted = _read(answer / "planted.csv")
    behaviour = _read(answer / "seat_behaviour.csv")
    seats = {(s["tool_id"], s["user_id"]): s for s in res["seats"]}
    rows = []   # (what, planted, found, missed, extra)

    def seat_set(kind):
        return {(p["tool_id"], p["other"]) for p in planted if p["kind"] == kind}

    def compare(label, planted_set, found_set, note=""):
        rows.append((label, len(planted_set), len(planted_set & found_set), sorted(planted_set - found_set), sorted(found_set - planted_set), note))

    for label, kind, cls in (("Seats never used", "seat_never_used", "unused_never"), ("Seats that lapsed", "seat_lapsed", "unused_lapsed"),
                             ("Seats of leavers", "seat_of_leaver", "leaver")):
        compare(label, seat_set(kind), {k for k, s in seats.items() if s["class"] == cls})
    flagged_unused = {k for k, s in seats.items() if s["class"] in ("unused_never", "unused_lapsed")}
    for label, kind in (("New joiner inside grace, wrongly called unused", "seat_in_grace_not_unused"),
                        ("Idle integration seat, wrongly called unused", "integration_seat_idle_not_unused"), ("Admin seat, wrongly called unused", "admin_seat_not_unused"),
                        ("Quarterly user, wrongly called unused", "periodic_user_not_unused")):
        s = seat_set(kind)
        rows.append((label, len(s), len(s - flagged_unused), sorted(s & flagged_unused), [], "found means not flagged"))
    flagged = {(p["tool_a"], p["tool_b"]) for p in res["pairs"] if p["flag_weighted"]}
    pp = {(p["tool_id"], p["other"]) for p in planted if p["kind"] == "overlap_pair"}
    compare("Overlap pairs flagged", pp, flagged)
    direction = {(p["tool_a"], p["tool_b"]): p["retire_weighted"] for p in res["pairs"]}
    want = {("T03", "T04"): "T04", ("T06", "T15"): "T06"}
    rows.append(("Retire direction of those pairs", len(want), sum(1 for k, v in want.items() if direction.get(k) == v), [k for k, v in want.items() if direction.get(k) != v], [], ""))
    decoy = {(p["tool_id"], p["other"]) for p in planted if p["kind"] == "overlap_decoy_not_flagged"}
    rows.append(("Near-threshold decoy left unflagged", len(decoy), len(decoy - flagged), sorted(decoy & flagged), [], "found means not flagged"))
    plain_only = {(p["tool_id"], p["other"]) for p in planted if p["kind"] == "overlap_plain_only"}
    pl = {(p["tool_a"], p["tool_b"]) for p in res["pairs"] if p["flag_plain"] and not p["flag_weighted"]}
    pl |= {(b, a) for a, b in pl}
    rows.append(("Pair only the plain count flags", len(plain_only), len(plain_only & pl), sorted(plain_only - pl), [], ""))
    cal = {r["tool_id"]: r["status"] for r in res["cal"]}
    for label, kind, st in (("Notice already missed", "renewal_missed", "missed"), ("Inside the window to act", "renewal_act_now", "act now")):
        s = {(p["tool_id"], "") for p in planted if p["kind"] == kind}
        compare(label, s, {(t, "") for t, v in cal.items() if v == st})
    risks = {(r[0], r[2]) for r in res["risks"]}
    compare("Personal data with no CRM link or no write-back", {(p["tool_id"], "") for p in planted if p["kind"] in ("personal_data_no_crm_link", "personal_data_reads_only")},
            {(r[0], "") for r in res["risks"] if r[2] == "personal_data_not_in_crm"})
    compare("CRM writer with no owner", {(p["tool_id"], "") for p in planted if p["kind"] == "crm_writer_no_owner"}, {(r[0], "") for r in res["risks"] if r[2] == "crm_writer_no_owner"})
    compare("Tools nobody administers", {(p["tool_id"], "") for p in planted if p["kind"] == "no_administrator"}, {(r[0], "") for r in res["risks"] if r[2] == "no_administrator"})
    compare("Administrator who left", {(p["tool_id"], "") for p in planted if p["kind"] == "administrator_left"}, {(r[0], "") for r in res["risks"] if r[2] == "administrator_left"})
    la = {(p["tool_id"], "") for p in planted if p["kind"] == "leave_alone"}
    found_la = {(n[0], "") for n in res["notes"] if n[1] == "leave_alone"}
    cut = {(i["tool_id"], "") for i in res["items"] if i["kind"] in ("retire", "replace")}
    rows.append(("Heavily used expensive tool left alone", len(la), len(la & found_la - cut), sorted(la - found_la | la & cut), sorted(found_la - la), "extra is the system of record"))
    upl = {(p["tool_id"], "") for p in planted if p["kind"] == "uplift_clause"}
    compare("Uplift clause found and priced", upl, {(i["tool_id"], "") for i in res["items"] if i["kind"] == "uplift_negotiation"})
    rep = {(p["tool_id"], "") for p in planted if p["kind"] == "replace_candidate"}
    compare("Large-rung replace candidate", rep, {(i["tool_id"], "") for i in res["items"] if i["rung"] == "large"}, "thresholds were set after seeing the data")
    q = {(p["tool_id"], p["other"]) for p in planted if p["kind"].startswith("quarantine_")}
    got = set()
    for x in res["data"].quarantine:
        kv = dict(part.split("=", 1) for part in x[3].split(";") if "=" in part)
        got.add((kv.get("tool_id", ""), kv.get("user_id", "")))
    compare("Bad input rows set aside", q, got, "duplicate seat, unknown user, negative count")
    # intended seat behaviour against the class the pipeline gave
    conf = {}
    for b in behaviour:
        got_cls = seats[(b["tool_id"], b["user_id"])]["class"] if (b["tool_id"], b["user_id"]) in seats else "missing"
        conf[(b["expected_class"], got_cls)] = conf.get((b["expected_class"], got_cls), 0) + 1
    intended = {(b["tool_id"], b["user_id"]): b["behaviour"] for b in behaviour}
    return {"rows": rows, "confusion": conf, "behaviour_n": len(behaviour), "intended": intended}


def write(res, cfg, answer_dir, path):
    v = check(res, cfg, answer_dir)
    L = ["# Validation: found against planted", "",
         "The generator planted these problems on purpose and wrote them to `answer/`. The pipeline never reads that folder. This page compares what the pipeline found with what was planted. "
         "The same build made both, so finding them shows the code agrees with its own test data. It does not show the rules would work on a real stack.", "",
         "## Planted problems", ""]
    out = []
    for label, n, found, missed, extra, note in v["rows"]:
        out.append((label, n, found, len(missed), len(extra), ", ".join(str(m) for m in missed) or "none", note))
    L.append(table(["Problem", "Planted", "Found", "Missed", "Extra", "Missed items", "Note"], out))
    L.append("")
    extras = [(label, extra) for label, n, found, missed, extra, note in v["rows"] if extra]
    L.append("Extra means flagged by the pipeline and not planted. " + ("Each one is checked here." if extras else "There are none."))
    for label, extra in extras:
        L.append("")
        names = [f"{e[0]} {e[1]} (generated as {v['intended'].get(e, 'unknown')})" if len(e) == 2 and e[1] else f"{e[0]}" for e in extra]
        L.append(f"- {label}: {', '.join(names)}")
    L.append("")
    L.append("## Intended seat behaviour against the class the pipeline assigned")
    L.append("")
    L.append("Each seat was generated with a behaviour. Light users are generated to make a few key actions a month, so some land under the under-used line and some above it. "
             "That boundary case is noise on purpose.")
    L.append("")
    exp = sorted({k[0] for k in v["confusion"]})
    got = ["active", "underused", "quiet", "unused_never", "unused_lapsed", "leaver", "protected", "grace"]
    L.append("Quarterly users are the planted false alarm. The two-month window alone cannot tell them from people who stopped, so a seat idle for two months but used within four is called quiet and is never cut. A user who comes back less often than every four months would still look unused.")
    L.append("")
    L.append(table(["Intended"] + got, [(e,) + tuple(v["confusion"].get((e, g), 0) for g in got) for e in exp]))
    L.append("")
    L.append("## What this does not show")
    L.append("")
    L.append("- The large-rung thresholds (cover from 0.50, cost from EUR 10,000, under 65% of seats active) were set after seeing which tool they picked. Finding that tool is not independent evidence.")
    L.append("- The overlap threshold of 0.70 and the decoy at 0.69 were set together. A reader who moves the line moves the result. The line is in `config.yaml`.")
    L.append("- Usage is simulated from fixed behaviours. Real usage exports have gaps, renamed users and shared logins that are not modelled.")
    L.append("- Capability levels and usage shares were typed by the generator. In practice they would come from vendor documentation and event exports, and would be less clean.")
    L.append("")
    Path(path).write_text("\n".join(L), encoding="utf-8")
    return v

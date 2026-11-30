"""End-to-end demo with the OFFLINE STAND-IN brief writer. No network, no model.

new accounts -> score -> stand-in brief -> checks -> review queue -> (simulated) reviewer -> CRM stand-in file.
The reviewer's decisions here are scripted for the demo. In use, a person runs the review CLI.
Usage: python ai-account-scoring/run_demo.py
"""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from acctscore import queue as q                                  # noqa: E402
from acctscore.config import ROOT, load_config                    # noqa: E402
from acctscore.crm import NotApproved, write_approved             # noqa: E402
from acctscore.data import load_accounts, read_csv                # noqa: E402
from acctscore.model_interface import standin_writer              # noqa: E402
from acctscore.pipeline import make_proposal                      # noqa: E402
from acctscore.rubric import load_rubric                          # noqa: E402

DEMO_ACCOUNTS = ["A0166", "A0238", "A0106", "A0263", "A0026", "A0031", "A0163", "A0207"]
REVIEWER = "mina.okafor"


def main():
    cfg = load_config()
    folder = (ROOT / cfg["data"]["folder"]).resolve()
    accounts = load_accounts(folder)
    segments = {r["segment_id"]: r["name"] for r in read_csv(folder / "segments.csv")}
    rubric = load_rubric(ROOT / "rubric" / "rubric.yaml")
    qdir = q.default_dir(cfg)
    crm_path = ROOT / cfg["review"]["crm_standin_file"]
    for p in (qdir, crm_path.parent):                     # start the demo from empty folders (both are git-ignored)
        shutil.rmtree(p, ignore_errors=True)

    print("1. Scoring all accounts and writing briefs with the OFFLINE STAND-IN (no live model)")
    ok = 0
    tiers = {"A": 0, "B": 0, "C": 0}
    for a in accounts.values():
        prop = make_proposal(a, rubric, cfg, segments, "2026-11-30", standin_writer)
        ok += prop["checks"]["passed"]
        tiers[prop["scored"]["tier"]] += 1
    print(f"   {len(accounts)} accounts: tiers {tiers}, output checks passed {ok}/{len(accounts)}")

    print(f"2. Submitting {len(DEMO_ACCOUNTS)} proposals to the review queue")
    for aid in DEMO_ACCOUNTS:
        q.submit(qdir, make_proposal(accounts[aid], rubric, cfg, segments, "2026-11-30", standin_writer))
    print("   pending:", ", ".join(q.list_items(qdir)))

    print("3. Trying to write a PENDING proposal to the CRM stand-in")
    try:
        write_approved(qdir, "P-A0166", crm_path, cfg)
    except NotApproved as e:
        print(f"   refused: {e}")

    print(f"4. Simulated reviewer '{REVIEWER}': approve 5, edit then approve 1, reject 2")
    for aid in ("A0166", "A0238", "A0106", "A0263", "A0026"):
        q.approve(qdir, f"P-{aid}", REVIEWER, cfg, "reviewed in demo")
    _, p = q.find(qdir, "P-A0031")
    q.edit(qdir, "P-A0031", REVIEWER, "headline", p["brief"]["headline"] + " (borderline, one point under tier A)", cfg)
    q.approve(qdir, "P-A0031", REVIEWER, cfg, "edited headline")
    q.reject(qdir, "P-A0163", REVIEWER, cfg, "demo: sits exactly on the C cut-off; wants a second look")
    q.reject(qdir, "P-A0207", REVIEWER, cfg, "demo: under 20 field workers, not ready for outreach")
    print("   approved:", len(q.list_items(qdir, "approved")), " rejected:", len(q.list_items(qdir, "rejected")),
          " pending:", len(q.list_items(qdir, "pending")))

    print("5. Writing approved proposals to the CRM stand-in; trying a rejected one")
    for pid in q.list_items(qdir, "approved"):
        write_approved(qdir, pid, crm_path, cfg)
    try:
        write_approved(qdir, "P-A0163", crm_path, cfg)
    except NotApproved as e:
        print(f"   refused: {e}")
    crm = json.loads(crm_path.read_text())
    print(f"   CRM stand-in holds {len(crm)} records: {', '.join(sorted(crm))}")
    print(f"6. Audit log lines: {len(q.audit_entries(qdir))} (submitted, edited, approved, rejected)")
    print("Done. Briefs came from the OFFLINE STAND-IN template; no live model has been run.")


if __name__ == "__main__":
    main()

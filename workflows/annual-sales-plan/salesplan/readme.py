"""README text, filled from the run so that every number matches the files."""
from .report import eur, facts, month_name, pct


def _line(text, header=False):
    return text


def jun_share(f):
    return pct(f["jun"] / f["jan"]) if f["jan"] else "n/a"


def worked_example(res, files):
    """Pick one account that moves and follow it to the hiring plan and quota sheet. Lines are copied from the CSV text."""
    if not res["territory"]["moves"]:
        return None
    mv = res["territory"]["moves"][0]
    pot = files["out/account_potential.csv"].splitlines()
    moves = files["out/territory_moves.csv"].splitlines()
    hp = files["out/hiring_plan.csv"].splitlines()
    qs = files["out/quota_sheet.csv"].splitlines()
    pot_line = next(l for l in pot if l.startswith(mv["account_id"] + ","))
    to = mv["to"]
    q_line = next(l for l in qs if l.startswith(to + ","))
    from_line = next(l for l in qs if l.startswith(mv["from"] + ","))
    hp_line = next((l for l in hp if l.startswith(to + ",")), None)
    return {"mv": mv, "pot_header": pot[0], "pot": pot_line, "mv_header": moves[0], "mv_line": moves[1],
            "qs_header": qs[0], "q_line": q_line, "from_line": from_line, "hp_header": hp[0], "hp_line": hp_line}


def _full_md(res, files):
    """The long page as the run used to write it. It now becomes notes/DETAIL.md."""
    cfg, base, _tgt, _t, _q = res["cfg"], res["base"], res["target"], res["territory"], res["quotas"]
    f = facts(res)
    ex = worked_example(res, files)
    mv = ex["mv"] if ex else None
    y = cfg["plan_year"]
    ae = [r for r in f["sheet"] if r["role"] == "Account Executive"]
    clamped = sum(1 for r in ae if "clamped" in r["note"])
    s_slip, s_wr = res["scenarios"][1], res["scenarios"][2]
    ref = {r["refinement"]: r for r in res["refinements"]}
    least = ref[f["least"]]
    other = [r for r in res["refinements"] if r["refinement"] != f["least"]][0]
    top = res["sensitivity"][0]
    name = lambda k: res["data"]["aes"][k]["name"] if k in res["data"]["aes"] else "new hire " + k
    L = []
    a = L.append
    a("# One FY%d plan where the target, the hires, the quotas and the territories agree" % y)
    a("")
    a("## What this does for a revenue team")
    a("")
    a("A head of sales and a head of revenue operations must answer four linked questions each autumn: the bookings target, how many reps it takes and when they start, what quota each rep carries, and which accounts each owns. Answered in separate spreadsheets, the answers drift apart. This build answers all four from one set of assumptions in `config.yaml`. Sales gets a target, a hiring plan with latest start months, a territory move list and a quota sheet. Finance gets capacity by month. Every figure names its assumption, and the plan is checked by tests for internal consistency.")
    a("")
    a("## The workflow on one page")
    a("")
    a("```mermaid")
    a("flowchart TD")
    a('  A["Shared deal, account, customer and rep data"] --> B["Check and quarantine bad rows"]')
    a('  B --> C["Last twelve months: bookings, win rates, productivity"]')
    a('  C --> D["Target: growth and segment split"]')
    a('  C --> E["Capacity by month: ramp, attrition, seasonality"]')
    a('  D --> F["Gap and hiring plan with latest start months"]')
    a('  E --> F')
    a('  B --> G["Account potential: prospects and customers"]')
    a('  G --> F')
    a('  G --> H["Rebalance territories, fewest moves"]')
    a('  F --> H')
    a('  H --> I["Quotas scaled to target plus over-assignment"]')
    a('  F --> J["Scenarios and sensitivity"]')
    a('  I --> K["Consistency checks"]')
    a('  J --> K')
    a('  K --> L["Memo, assumptions, CSV files"]')
    a("```")
    a("")
    a("## See it run")
    a("")
    if ex is None:
        a("No account moves in this run, so there is no single move to follow. The territory rebalance found nothing that passes the rules.")
        a("")
    else:
        a("One account, followed through. Account %s (%s) is held by %s, who holds %s of a fair share of potential. Its potential is scored from the segment win rate, its field workers and the price per seat."
          % (mv["account_id"], base["segments"][mv["segment"]]["name"], name(mv["from"]), pct(mv["from_pct_of_fair"])))
        a("")
        a("```csv")
        a(ex["pot_header"])
        a(ex["pot"])
        a("```")
        a("")
        a("The rebalance moves it, with the reason written next to the move. No open Proposal or Negotiation deal sits on it and no recent close ties it to its owner.")
        a("")
        a("```csv")
        a(ex["mv_header"])
        a(ex["mv_line"])
        a("```")
        a("")
        if ex["hp_line"]:
            a("%s is a planned hire. The hiring plan gives the planned start and the latest start month that still closes the segment gap. A June start is worth %s of a January start in the first year, because of the ramp." % (mv["to"], jun_share(f)))
            a("")
            a("```csv")
            a(ex["hp_header"])
            a(ex["hp_line"])
            a("```")
            a("")
        a("The receiving slot's quota follows from the potential it now holds, ramped for the part of the year it is productive.")
        a("")
        a("```csv")
        a(ex["qs_header"])
        a(ex["q_line"])
        a("```")
        a("")
    a("## Results on the test data")
    a("")
    a("The data is synthetic and the company is invented, so these are results on made-up numbers.")
    a("")
    a("- Last twelve months booked %s. A %s growth target for %d is **%s**." % (eur(f["baseline"]), pct(f["growth"]), y, eur(f["target"])))
    a("- The current %d AEs have capacity for %s after attrition, %s short. Two planned hires bring it to %s, still **%s short**, %s of target." % (
        len(res["data"]["aes"]), eur(f["cap_no_hires"]), eur(f["target"] - f["cap_no_hires"]), eur(f["cap_hires"]), eur(f["shortfall"]), pct(f["shortfall_pct"], 1)))
    fl = {round(r["floor"], 4): r for r in f["floors"]}
    a("- The gap alone calls for %d hires. The territory support floor limits the plan to %d. The count is sensitive to the floor: %s without one, %s at a floor of 34%%. The rest of the gap sits in Field Services and Retail, and the plan says so." % (
        f["gap_hires"], f["n_hires"], "%d hires" % fl[0.0]["hires"] if 0.0 in fl else "n/a", "%d hires" % fl[0.34]["hires"] if 0.34 in fl else "n/a"))
    a("- A hire in %s starting in June adds %s in the year, %s of what a January start adds." % (base["segments"][f["curve_segment"]]["name"], eur(f["jun"]), jun_share(f)))
    a("- Territories: the biggest book held %.1f times the potential of the smallest. After %d moves of %d accounts it is %.1f times, and the Gini figure falls from %.2f to %.2f." % (
        f["ratio_before"], f["moves"], f["accounts"], f["ratio_after"], f["gini_before"], f["gini_after"]))
    a("- Quotas sum to %s, target plus %s. %d of %d current AEs sit at the edge of the band around last year's quota, so their quotas follow last year's more than their territory. The current AEs carry %s of quota against %s of modelled capacity." % (eur(f["quota_total"]), pct(cfg["quota"]["over_assignment"]), clamped, len(ae), eur(f["ae_quota_sum"]), eur(f["cap_no_hires"])))
    a("- If hiring slips a quarter the shortfall is %s. If the win rate drops two points it is %s. %s moves it most." % (eur(s_slip["shortfall"]), eur(s_wr["shortfall"]), top["assumption"]))
    a("")
    a("![Capacity against target by month, with hires](reports/charts/capacity_vs_target.png)")
    a("")
    a("![Territory potential per AE before and after](reports/charts/territory_before_after.png)")
    a("")
    a("![Sensitivity of the shortfall to each assumption](reports/charts/sensitivity.png)")
    a("")
    a("The memo is [reports/PLAN_MEMO.md](reports/PLAN_MEMO.md). Assumptions and their sensitivity are in [reports/ASSUMPTIONS.md](reports/ASSUMPTIONS.md). Checks are in [reports/CHECKS.md](reports/CHECKS.md). Whether the planted patterns in the data distort the baseline is in [VALIDATION.md](notes/VALIDATION.md). Terms are in the [glossary](../../docs/GLOSSARY.md). The company is described in the [company brief](../../company/README.md).")
    a("")
    a("## How the parts work")
    a("")
    a("| Part | What it does | Where |")
    a("|---|---|---|")
    a("| Loader | Reads five shared files, quarantines bad rows | `salesplan/dataio.py` |")
    a("| Baseline | Bookings, win rates on matured deals, productivity per slot, quarter shares | `salesplan/baseline.py` |")
    a("| Capacity and hiring | Monthly capacity, gap, hires, latest start months | `salesplan/capacity.py` |")
    a("| Territories | Scores accounts, rebalances with the fewest moves | `salesplan/territory.py` |")
    a("| Quotas | Scales potential to target plus over-assignment, applies the band | `salesplan/quota.py` |")
    a("| Scenarios | Three scenarios, sensitivity, comparison of two refinements | `salesplan/scenarios.py` |")
    a("| Checks | Consistency checks that also run as tests | `salesplan/checks.py` |")
    a("| Reports | CSV files, memo, assumptions, charts | `salesplan/outputs.py`, `report.py`, `charts.py` |")
    a("")
    a("## Run it")
    a("")
    a("```")
    a("pip install -r workflows/annual-sales-plan/requirements.txt")
    a("python workflows/annual-sales-plan/run.py")
    a("python -m pytest workflows/annual-sales-plan -q")
    a("```")
    a("")
    a("Every rule is in `config.yaml`. The run takes about a second. See the [running guide](../../docs/RUNNING.md).")
    a("")
    a("## When it stops working")
    a("")
    a("| Feed or output | How the build notices | What it does | Check first |")
    a("|---|---|---|---|")
    a("| A shared file is missing, empty or lacks a column | File and header checks | Stops with one sentence, writes nothing | The export job that writes `data/out` |")
    a("| A deal, account or rep row is malformed, duplicated, dated after the as-of date or out of range | Row checks | Row goes to `out/quarantine.csv` with its reason, the run continues | The row count in `out/quarantine.csv` against the last run |")
    a("| Every deal row is bad | Count after validation | Stops with a message | The amount and date columns |")
    a("| `config.yaml` has bad shares, ramp or dates | Config checks | Stops naming the key | The key named in the message |")
    a("| A consistency check fails | `reports/CHECKS.md` | Writes only the checks page, exits with code 1, writes no plan files | The failed row in the checks page |")
    a("| The segment gap cannot be met inside the quota band | Band solver | The total wins, rows outside the band carry a note | The notes column in `out/quota_sheet.csv` |")
    a("")
    a("## The step to cut")
    a("")
    a("%s. It changes annual capacity by %s (%s of target) and changes no hire count, no move and no quota. The %s changes %s of quota between AEs and %s, which is a different kind of change, so the two figures are not a like-for-like ranking. Every quarter's bootstrap interval contains a flat 25 percent share, so one year of data cannot show a seasonal pattern. The plan keeps it halfway shrunk toward flat. Cutting it would change the monthly phasing and the timing value of a hire, and nothing else."
      % (f["least"], eur(least["eur_changed"]), pct(least["pct_of_target"], 1), other["refinement"].lower(), eur(other["eur_changed"]), other["detail"].split(". ")[-1].rstrip(".").replace("moves differ", "account moves differ")))
    a("")
    a("## Limits")
    a("")
    a("- The data is synthetic and the company is invented. Nothing here is a real-world result.")
    a("- One year of history. The Logistics Enterprise segment is %s of the target and rests on %d won deals. Win rates use closed deals only, and counting old open deals as lost lowers the company rate (see [VALIDATION.md](notes/VALIDATION.md))." % (pct(cfg["target"]["segment_share"]["LOG_ENT"]), base["segments"]["LOG_ENT"]["won_deals"]))
    a("- Capacity uses segment averages and does not model a rep's own skill. A hire in %s is credited with %s a year when fully ramped, more than any current AE booked last year (the highest is %s). Accounts move to balance potential, not to reward performance. The segment coverage build found no rep move that the data supports." % (base["segments"]["LOG_ENT"]["name"], eur(base["segments"]["LOG_ENT"]["productivity"]), eur(max(r["bookings"] for r in base["reps"]))))
    a("- Potential counts only the %d accounts that exist today, and adds up to %s, %s of the target. New accounts created next year are not scored." % (len(res["data"]["accounts"]), eur(f["potential_total"]), pct(f["potential_total"] / f["target"])))
    a("- No cost data, so the hiring plan states count and timing and not return.")
    a("- Quotas and capacity are built separately and do not agree: the quota total is above modelled capacity, and the 50% band decides most current AE quotas.")
    a("")
    a("## Decisions a team would need to make")
    a("")
    a("1. The growth rate (%s) and the split by segment. Both are policy, not data." % pct(f["growth"]))
    a("2. Whether to hire into a segment where the gap needs a hire but account potential does not support one (the %s support floor). The hire count moves from %s to %s across the floors tested." % (pct(cfg["territory"]["support_floor"]), min(r["hires"] for r in f["floors"]), max(r["hires"] for r in f["floors"])))
    a("3. The ramp (%s) and the earliest hire start (%s)." % (", ".join(pct(x) for x in cfg["capacity"]["ramp"]), month_name(cfg, cfg["hiring"]["earliest_start_month"])))
    a("4. Expected attrition (%s a year) and whether backfills are counted as hires." % pct(cfg["capacity"]["attrition_annual"]))
    a("5. The over-assignment (%s) and the quota band (%s around last year)." % (pct(cfg["quota"]["over_assignment"]), pct(cfg["quota"]["band"])))
    a("6. How far a book may be disturbed: tolerance %s, at most %s of a book moving, %d days of protection for a recent close." % (pct(cfg["territory"]["tolerance"]), pct(cfg["territory"]["move_cap_share"]), cfg["territory"]["recent_close_days"]))
    a("7. The share of a full book a new hire is given (%.1f)." % cfg["territory"]["hire_weight"])
    a("")
    a("## What broke while building it")
    a("")
    a("A separate review of the build found these, and each is fixed or written into the page above.")
    a("")
    a("- Bad input crashed the run. Feeding it a file with no won deals, a file with no deals in one segment and an AE with a blank quota each ended in a traceback. Found by editing copies of the shared files. Each now ends in a one-sentence message or a clean run, and a test covers each.")
    a("- A bad AE row was dropped without a word, leaving the plan one AE short. Found the same way. An unusable AE row now stops the run, the run prints how many rows were quarantined, and a deal above EUR 5,000,000 is quarantined as a data error.")
    a("- The hire count rested on a knife edge. The support floor of 35%% sat one point above the floor at which a third hire appears, and it was missing from the sensitivity table. Found by re-running with other floors. The memo and assumptions page now show hires and shortfall for six floors, and the decision list says the count moves from %d to %d." % (min(r["hires"] for r in f["floors"]), max(r["hires"] for r in f["floors"])))
    a("- The sensitivity table understated some effects. Switching the thin-segment blend off raised capacity by about EUR 727,000 but showed a shortfall change of EUR 97,000, because surplus in one segment is not counted against the gap in another. A column with the plain capacity change was added.")
    a("- The memo did not say that today's accounts hold only 71% of the target in potential, that the current AEs' quotas sit well above their modelled capacity, or that the 25% cap on a book leaving was never reached. All three are now stated, and the wording of the step to cut no longer ranks two changes of different kinds in one unit.")
    a("")
    return "\n".join(L)


INTRO = "The full write-up behind the build's page: method, worked examples and every result."


def _fix_links(text):
    """Links written for README.md, rewritten for notes/DETAIL.md."""
    text = text.replace("](../../", "](../../../")
    text = text.replace("](reports/", "](../reports/")
    text = text.replace("](notes/", "](")
    return text


def detail_md(res, files):
    full = _full_md(res, files)
    parts = full.split("\n## ")
    keep = [p for p in parts[1:] if not p.startswith("The workflow on one page")]
    body = "\n## ".join(keep)
    return INTRO + "\n\n## " + _fix_links(body)


def readme_md(res, files):
    cfg, base = res["cfg"], res["base"]
    f = facts(res)
    full = _full_md(res, files).split("\n")
    title = full[0]
    i = full.index("## The workflow on one page")
    j = full.index("## See it run")
    diagram = full[i + 1:j]
    y = cfg["plan_year"]
    ae = [r for r in f["sheet"] if r["role"] == "Account Executive"]
    clamped = sum(1 for r in ae if "clamped" in r["note"])
    s_slip, s_wr = res["scenarios"][1], res["scenarios"][2]
    top = res["sensitivity"][0]
    hires = [r["hires"] for r in f["floors"]]
    L = []
    a = L.append
    a("# Annual sales plan")
    a("")
    a("*" + title[2:] + "*")
    a("")
    a("**From my work.** I plan the fiscal year with the CEO and Head of Sales: targets and quotas, capacity and hiring, segments and territories. My analysis reprioritised segments and changed the hiring plan.")
    a("")
    a("## What this does for a revenue team")
    a("")
    a("Each autumn a head of sales and a head of revenue operations must set the bookings target, how many reps it takes and when they start, each rep's quota and each rep's accounts. Done in separate spreadsheets, the answers drift apart. This build answers all four from one set of assumptions in `config.yaml` and checks the plan for consistency. Sales gets a hiring plan, a territory move list and a quota sheet. Finance gets capacity by month.")
    a("")
    a("## In short")
    a("")
    a("- Rule: the target is last twelve months of bookings grown by %s and split by segment. Capacity is built by month with ramp and attrition. Hires start at the latest month that still closes the gap. Territories are rebalanced with the fewest moves. Quotas add up to target plus %s." % (pct(f["growth"]), pct(cfg["quota"]["over_assignment"])))
    a("- Boundary: the build produces a plan and writes no CRM field. It has no cost data, so it states hire count and timing, not return. Potential counts only the %d accounts that exist today." % len(res["data"]["accounts"]))
    a("- Decision for a team: the growth rate (%s), the territory support floor (%s), the over-assignment (%s) and the quota band (%s around last year)." % (pct(f["growth"]), pct(cfg["territory"]["support_floor"]), pct(cfg["quota"]["over_assignment"]), pct(cfg["quota"]["band"])))
    a("- Result on the synthetic data: two planned hires still leave capacity %s short of the %s target, and the territory rebalance moves %d of %d accounts." % (eur(f["shortfall"]), eur(f["target"]), f["moves"], f["accounts"]))
    a("")
    a("## The workflow on one page")
    a("")
    L.extend(diagram[:-1] if diagram and diagram[-1] == "" else diagram)
    a("")
    a("## What it found")
    a("")
    a("The data is synthetic and the company is invented, so these are results on made-up numbers.")
    a("")
    a("- Last twelve months booked %s. A %s growth target for %d is %s." % (eur(f["baseline"]), pct(f["growth"]), y, eur(f["target"])))
    a("- The current %d AEs have capacity for %s after attrition, %s short. Two planned hires bring it to %s, still %s short, %s of target." % (
        len(res["data"]["aes"]), eur(f["cap_no_hires"]), eur(f["target"] - f["cap_no_hires"]), eur(f["cap_hires"]), eur(f["shortfall"]), pct(f["shortfall_pct"], 1)))
    a("- The gap alone calls for %d hires. The territory support floor limits the plan to %d, and the plan says the rest of the gap sits in Field Services and Retail." % (f["gap_hires"], f["n_hires"]))
    a("- Territories: the biggest book held %.1f times the potential of the smallest. After %d moves of %d accounts it is %.1f times." % (f["ratio_before"], f["moves"], f["accounts"], f["ratio_after"]))
    a("- Quotas sum to %s, target plus %s. %d of %d current AEs sit at the edge of the band around last year's quota. The current AEs carry %s of quota against %s of modelled capacity." % (eur(f["quota_total"]), pct(cfg["quota"]["over_assignment"]), clamped, len(ae), eur(f["ae_quota_sum"]), eur(f["cap_no_hires"])))
    a("- If hiring slips a quarter the shortfall is %s. If the win rate drops two points it is %s. %s moves it most." % (eur(s_slip["shortfall"]), eur(s_wr["shortfall"]), top["assumption"]))
    a("")
    a("![Capacity against target by month, with hires](reports/charts/capacity_vs_target.png)")
    a("")
    a("## Limits")
    a("")
    a("- The data is synthetic and the company is invented. Nothing here is a real-world result.")
    a("- One year of history. The Logistics Enterprise segment is %s of the target and rests on %d won deals." % (pct(cfg["target"]["segment_share"]["LOG_ENT"]), base["segments"]["LOG_ENT"]["won_deals"]))
    a("- Capacity uses segment averages and does not model a rep's own skill. Accounts move to balance potential, not to reward performance.")
    a("- Potential adds up to %s, %s of the target. New accounts created next year are not scored." % (eur(f["potential_total"]), pct(f["potential_total"] / f["target"])))
    a("- The hire count rests on the support floor: it moves from %d to %d across the floors tested." % (min(hires), max(hires)))
    a("- Quotas and capacity are built separately and do not agree: the quota total is above modelled capacity, and the %s band decides most current AE quotas." % pct(cfg["quota"]["band"]))
    a("")
    a("## In a real stack")
    a("")
    a("The deal, account, customer and rep data would come from the CRM (HubSpot or Salesforce), and the plan itself would live in a planning spreadsheet that Finance also reads. Territory moves and quotas would be reviewed there before any CRM owner or quota field changes. Revenue operations would own it, with sales leadership and finance.")
    a("")
    a("## Run it")
    a("")
    a("```")
    a("python workflows/annual-sales-plan/run.py")
    a("python -m pytest workflows/annual-sales-plan -q")
    a("```")
    a("")
    a("A run rebuilds every output.")
    a("")
    a("## More")
    a("")
    a("- [DESIGN.md](DESIGN.md): the thinking before the code.")
    a("- [notes/DETAIL.md](notes/DETAIL.md): the full write-up: method, worked examples and every result.")
    a("- [notes/VALIDATION.md](notes/VALIDATION.md) and [notes/CHANGELOG.md](notes/CHANGELOG.md).")
    a("- [reports/PLAN_MEMO.md](reports/PLAN_MEMO.md), [reports/ASSUMPTIONS.md](reports/ASSUMPTIONS.md), [reports/CHECKS.md](reports/CHECKS.md).")
    a("")
    return "\n".join(L)

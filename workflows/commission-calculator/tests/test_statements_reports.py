import csv
from decimal import Decimal

from commcalc import plancost
from commcalc.common import BUILD
from commcalc.reports import totals_by_group

D = Decimal


def stmt(built, month, rep):
    return (built.out / "statements" / month / f"{rep}.md").read_text()


def test_a_statement_reads_like_a_receipt(built):
    t = stmt(built, "2026-08", "R91")
    for part in ("# Commission statement: Mats K. (R91), August 2026", "## Summary", "## Quota position", "## Lines", "## How each line was worked out",
                 "## Payment timing", "Total for the month"):
        assert part in t
    assert "plan v2" in t and "50,000.00" in t


def test_a_locked_month_says_so_and_the_open_month_says_so(built):
    locked = next((built.out / "statements" / "2026-03").glob("*.md")).read_text()
    assert "closed and locked (lock hash " + built.info["2026-03"]["sha"][:12] + ")" in locked
    assert "open, not yet closed" in next((built.out / "statements" / "2026-11").glob("*.md")).read_text()


def test_adjustment_statement_names_the_original_line(built):
    t = stmt(built, "2026-05", "R07")
    assert "-ADJ-C01" in t and "Original line 2026-02-R07-" in t


def test_held_lines_are_marked_on_the_statement(built):
    t = next(p for p in (built.out / "statements" / "2026-11").glob("*.md") if "D00550" in p.read_text()).read_text()
    assert "Held for large-deal review" in t and "after approval" in t


def test_statement_lines_csv_has_every_line_once(built):
    rows = list(csv.DictReader(open(built.out / "statement_lines.csv")))
    assert len(rows) == len(built.ledger.lines) and len({r["line_id"] for r in rows}) == len(rows)


def test_what_if_with_nothing_changed_equals_the_earned_lines_until_the_first_late_change_lands(built):
    """After a re-assignment the new owner's quarter holds more credit, which the what-if run leaves out, so compare the months before it."""
    scenario = plancost.run_lines(plancost.rebuild(built.ctx))
    cut = "2026-08"
    mine = sorted((x["line_id"], x["amount_eur"]) for x in scenario if x["period"] < cut and x["kind"] == "earn" and x["period"] >= "2025-12")
    real = sorted((x["line_id"], x["amount_eur"]) for x in built.ledger.lines if x["period"] < cut and x["kind"] == "earn")
    assert mine == real


def test_doubling_every_amount_never_lowers_the_bill(built):
    from dataclasses import replace
    deals = [replace(d, amount=d.amount * 2) if not d.pre_window else d for d in built.ctx.deals.values()]
    assert plancost.cost_of(built.ctx, deals) > plancost.cost_of(built.ctx)


def test_cost_curve_rows_and_actual_point(built):
    rows, att = plancost.curve(built.ctx)
    assert [r["team_attainment_pct"] for r in rows][0] == "40.0" and len(rows) == 13
    # the even-attainment curve sits below the spread curve at every level on this data
    assert all(D(r["even_cost_pct"]) <= D(r["spread_cost_pct"]) for r in rows)
    assert abs(att * 100 - D("110.9")) < D("0.1")


def test_component_value_names_the_lowest_euros_per_parameter(built):
    comps = plancost.components(built.cfg, totals_by_group(built.ledger.lines), D(0))
    vals = [c["euros_per_parameter"] for c in comps]
    assert vals == sorted(vals)
    assert {c["component"] for c in comps} == set(built.cfg["rule_components"])


def test_the_step_to_cut_does_not_depend_on_test_names(built):
    import csv
    from commcalc.common import BUILD
    head = next(csv.reader(open(BUILD / "reports" / "component_value.csv")))
    assert head == ["component", "rules", "euros_moved", "euros_per_parameter"]
    assert "component_test_keywords" not in (BUILD / "config.yaml").read_text()

import pytest

from redline import gen_template as g
from redline.align import align_clauses
from redline.diff import detect_renames, diff_clause
from redline.parse import ParseError, parse_agreement
from redline.text import normal_form, quantities, split_sentences


def q(text):
    return [(x.value, x.unit) for x in quantities(text)]


@pytest.mark.parametrize("text,expected", [
    ("payable within forty-five (45) days of invoice", [(45.0, "days")]),
    ("within ninety days", [(90.0, "days")]),
    ("within one hundred and twenty days", [(120.0, "days")]),
    ("twice the annual Fees", [(2.0, "times")]),
    ("one and a half times the Fees", [(1.5, "times")]),
    ("cover of EUR 5 million", [(5.0, "eur_million")]),
    ("cover of EUR 5,000,000", [(5.0, "eur_million")]),
    ("at least 99.7 percent", [(99.7, "percent")]),
    ("a credit of 15%", [(15.0, "percent")]),
    ("under clause 4 within 30 days", [(30.0, "days")]),
    ("18 months' fees", [(18.0, "months")]),
    ("within 48 hours", [(48.0, "hours")]),
])
def test_numbers_in_digits_and_words(text, expected):
    assert q(text) == expected


def test_words_and_digits_that_disagree_are_flagged():
    (only,) = quantities("payable within ninety (60) days")
    assert only.conflict


def test_normal_form_ignores_style_not_meaning():
    a = normal_form("4.2 Payable within thirty (30) days; e-mail  sent.")
    b = normal_form("Payable within 30 days: email sent")
    assert a == b
    assert normal_form("Payable within 45 days") != normal_form("Payable within 30 days")
    assert normal_form("see clause 4") != normal_form("see clause 5")      # a changed reference is a change, see test_pipeline


def test_sentences_split_on_full_stops_not_decimals():
    assert split_sentences("Available 99.5 percent monthly. Credits apply.") == ["Available 99.5 percent monthly.", "Credits apply."]


def test_template_parses_to_18_clauses():
    a = parse_agreement(g.render())
    assert len(a.clauses) == 18 and a.clauses[0].heading == "Fees and Payment"
    assert all(c.lines for c in a.clauses)


@pytest.mark.parametrize("style", ["hash", "bold", "plain", "caps"])
def test_every_heading_style_parses(style):
    text = "\n".join(g.render_clause(i, h, ls, style) for i, (_, h, ls) in enumerate(g.CLAUSES, 1))
    a = parse_agreement(text)
    assert len(a.clauses) == 18
    assert a.clauses[3].lines[0].startswith("Each party's total liability")


@pytest.mark.parametrize("bad", ["", "   \n ", "just prose, no headings at all", None])
def test_unreadable_documents_raise_a_clear_error(bad):
    with pytest.raises(ParseError):
        parse_agreement(bad)


def _clauses(text):
    return parse_agreement(text).clauses


def test_renumbered_and_moved_clauses_still_align():
    t = _clauses(g.render())
    items = list(g.CLAUSES)
    moved = items.pop(11)                 # publicity moves to position 3
    items.insert(2, moved)
    c = _clauses(g.render(items))
    al = align_clauses(t, c)
    assert len(al.pairs) == 18 and not al.deleted and not al.added
    for ti, ci, _ in al.pairs:
        assert t[ti].heading == c[ci].heading
    assert al.moved >= 1 and al.renumbered >= 1


def test_deleted_and_new_clauses_are_reported():
    t = _clauses(g.render())
    items = [x for x in g.CLAUSES if x[0] != "insurance"]
    items.append(("mfc", "Most Favoured Pricing", ["The Supplier shall offer the Customer prices no higher than those given to any other customer."]))
    c = _clauses(g.render(items))
    al = align_clauses(t, c)
    assert [t[i].heading for i in al.deleted] == ["Insurance"]
    assert [c[i].heading for i in al.added] == ["Most Favoured Pricing"]


def test_heading_reworded_still_aligns_on_content():
    t = _clauses(g.render())
    items = [(i, "Liability" if i == "liability" else h, ls) for i, h, ls in g.CLAUSES]
    c = _clauses(g.render(items))
    al = align_clauses(t, c)
    pairs = {t[ti].heading: c[ci].heading for ti, ci, _ in al.pairs}
    assert pairs["Limitation of Liability"] == "Liability"


def _pair(heading_id, new_lines):
    base = {i: (h, ls) for i, h, ls in g.CLAUSES}
    h, ls = base[heading_id]
    t = _clauses(g.render_clause(1, h, ls))[0]
    c = _clauses(g.render_clause(1, h, new_lines))[0]
    return t, c


def test_identical_clause_has_no_change_and_no_cosmetic():
    t, c = _pair("fees_payment", dict((i, ls) for i, _, ls in g.CLAUSES)["fees_payment"])
    d = diff_clause(t, c)
    assert not d.changes and not d.cosmetic


def test_cosmetic_edits_are_counted_not_raised():
    lines = [l.replace("30 days", "thirty (30) days").replace("annually", "ANNUALLY") for l in dict((i, ls) for i, _, ls in g.CLAUSES)["fees_payment"]]
    t, c = _pair("fees_payment", lines)
    d = diff_clause(t, c)
    assert not d.changes and sum(d.cosmetic.values()) >= 1


def test_a_changed_number_is_a_change():
    lines = [l.replace("30 days", "45 days") for l in dict((i, ls) for i, _, ls in g.CLAUSES)["fees_payment"]]
    t, c = _pair("fees_payment", lines)
    d = diff_clause(t, c)
    assert [x.kind for x in d.changes] == ["modified"] and "45 days" in d.changes[0].after


def test_added_and_deleted_sentences():
    base = dict((i, ls) for i, _, ls in g.CLAUSES)["publicity"]
    t, c = _pair("publicity", base[:1] + ["The Supplier shall pay the Customer a royalty."])
    kinds = sorted(x.kind for x in diff_clause(t, c).changes)
    assert kinds in (["added", "deleted"], ["modified"])


def test_rename_applied_widely_is_cosmetic_and_applied_once_is_not():
    t = _clauses(g.render())
    wide = _clauses(g.render().replace("Customer", "Client"))
    ren = detect_renames([(a.sentences, b.sentences) for a, b in zip(t, wide)])
    assert ren == {"Client": "Customer"}
    d = diff_clause(t[0], wide[0], ren)
    assert not d.changes
    one = _clauses(g.render().replace("Customer shall defend the Supplier", "Client shall defend the Supplier"))
    assert detect_renames([(a.sentences, b.sentences) for a, b in zip(t, one)]) == {}
    d = diff_clause(t[4], one[4], {})
    assert len(d.changes) == 1


def test_typo_that_looks_like_a_typo_is_cosmetic_but_a_party_swap_is_not():
    base = dict((i, ls) for i, _, ls in g.CLAUSES)["confidentiality"]
    t, c = _pair("confidentiality", [base[0].replace("secret", "secrett")] + base[1:])
    assert not diff_clause(t, c).changes
    t, c = _pair("confidentiality", [base[0].replace("Each party", "Each Customer")] + base[1:])
    assert diff_clause(t, c).changes


def test_negation_is_never_a_typo():
    base = dict((i, ls) for i, _, ls in g.CLAUSES)["security"]
    t, c = _pair("security", [base[0].replace("shall maintain", "shall not maintain")] + base[1:])
    assert diff_clause(t, c).changes

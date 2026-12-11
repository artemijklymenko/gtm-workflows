import pytest

from helpers import CUSTOMER, DEAL, MATCHED, StubCRM, cfg, reg
from webinarflow.classify import classify, competitor_reason, load_competitors
from webinarflow.common import BUILD_DIR
from webinarflow.crmstate import CRMState
from webinarflow.enrich import Enricher
from webinarflow.matching import Matcher, norm_name

C = cfg()
INPUTS = BUILD_DIR / "inputs"


@pytest.fixture(scope="module")
def crm():
    return CRMState()


@pytest.fixture(scope="module")
def matcher(crm):
    return Matcher(crm, INPUTS, C)


def acct(crm, name):
    return next(a for a, r in crm.accounts.items() if r["name"] == name)


def test_name_normalisation_handles_suffix_abbreviation_and_ampersand():
    assert norm_name("CLEARWELL Tech Svcs Ltd.", C) == "clearwell technical services"
    assert norm_name("Glenmoor Vale Home & Garden", C) == "glenmoor vale home and garden"


def test_known_business_domain_attaches_whatever_company_was_typed(crm, matcher):
    a = acct(crm, "Clearwell Technical Services")
    dom = next(d for d, v in matcher.domains.items() if v == [a])
    m = matcher.match(reg(emails=[f"x.y@{dom}"], email=f"x.y@{dom}", company="Totally Different Name"))
    assert m["status"] == "matched" and m["method"] == "domain" and m["account_id"] == a


def test_personal_domain_is_never_attached_and_shows_a_guess(crm, matcher):
    m = matcher.match(reg(emails=["x.y@freemail-one.example"], email="x.y@freemail-one.example", company="Clearwell Technical Services"))
    assert m["status"] == "queue" and m["reason"] == "personal_domain" and m["account_id"] == ""
    assert m["guess_account_id"] == acct(crm, "Clearwell Technical Services") and m["guess_score"] == 1.0


def test_personal_domain_with_no_company_has_no_guess(matcher):
    m = matcher.match(reg(emails=["x.y@webmail-three.example"], email="x.y@webmail-three.example", company=""))
    assert m["status"] == "queue" and m["guess_account_id"] == ""


def test_name_only_match_on_an_unknown_business_domain_needs_threshold_and_gap(crm, matcher):
    strong = matcher.match(reg(emails=["x.y@unknown-sister.example"], email="x.y@unknown-sister.example", company="Clearwell Technical Servics"))   # one typo
    assert strong["status"] == "matched" and strong["method"] == "name" and strong["account_id"] == acct(crm, "Clearwell Technical Services")
    weak = matcher.match(reg(emails=["x.y@unknown-sister.example"], email="x.y@unknown-sister.example", company="Clearwell Technical"))
    assert weak["status"] == "queue" and weak["reason"] == "weak_name_match" and weak["account_id"] == "" and weak["guess_account_id"]
    first_word = matcher.match(reg(emails=["x.y@unknown-sister.example"], email="x.y@unknown-sister.example", company="Clearwell"))
    assert first_word["status"] != "matched"


def test_blank_company_on_an_unknown_domain_is_unmatched(matcher):
    m = matcher.match(reg(emails=["x.y@unknown-sister.example"], email="x.y@unknown-sister.example", company=""))
    assert m["status"] == "unmatched" and m["domain_kind"] == "business"


def test_shared_group_domain_is_decided_by_name_or_queued(crm, matcher):
    dom = next(d for d, v in matcher.domains.items() if len(v) == 2)
    a, b = matcher.domains[dom]
    ok = matcher.match(reg(emails=[f"x.y@{dom}"], email=f"x.y@{dom}", company=crm.accounts[a]["name"]))
    assert ok["status"] == "matched" and ok["account_id"] == a and ok["method"] == "domain+name"
    vague = matcher.match(reg(emails=[f"x.y@{dom}"], email=f"x.y@{dom}", company=""))
    assert vague["status"] == "queue" and vague["reason"] == "shared_domain_ambiguous"


def test_accounts_created_after_the_event_are_ignored(crm, matcher):
    a = acct(crm, "Clearwell Technical Services")
    dom = next(d for d, v in matcher.domains.items() if v == [a])
    created = crm.accounts[a]["created_date"]
    before = matcher.match(reg(emails=[f"x.y@{dom}"], email=f"x.y@{dom}", company=""), as_of="2000-01-01")
    after = matcher.match(reg(emails=[f"x.y@{dom}"], email=f"x.y@{dom}", company=""), as_of=created)
    assert before["status"] != "matched" and after["status"] == "matched"


def test_known_contact_is_recognised(crm, matcher):
    email = sorted(matcher.contacts)[0]
    m = matcher.match(reg(emails=[email], email=email))
    assert m["contact_id"] == matcher.contacts[email]["contact_id"]


def test_enrichment_is_a_lookup_that_counts_and_reports_gaps(crm):
    en = Enricher(INPUTS, crm)
    r = en.lookup("u0001.example", C)
    assert en.lookups == 1
    miss = en.lookup("nowhere.example", C)
    assert miss["found"] is False and miss["gaps"] == ["no_row"] and en.lookups == 2
    assert r["found"] in (True, False)


def test_enrichment_maps_industry_and_size_to_a_segment(crm):
    en = Enricher(INPUTS, crm)
    en.rows["t.example"] = {"domain": "t.example", "industry": "freight forwarder", "employees": "400", "country": "Spain", "company_label": "x"}
    en.rows["s.example"] = {"domain": "s.example", "industry": "grocery chain", "employees": "40", "country": "Spain", "company_label": "x"}
    en.rows["g.example"] = {"domain": "g.example", "industry": "", "employees": "40", "country": "Spain", "company_label": "x"}
    assert en.lookup("t.example", C)["segment_id"] == "LOG_MM"
    assert en.lookup("s.example", C)["segment_id"] == "" and en.lookup("s.example", C)["vertical"] == "Retail"
    assert en.lookup("g.example", C)["gaps"] == ["industry"]


# ---- classification with a stub CRM
COMPS = {"domains": {"k03.example": "K-03"}, "codes": {"K-03", "K-05"}}


def cl(r, m, enr=None, crm=None):
    return classify(r, m, enr, crm or StubCRM(), COMPS, C, "2026-02-17T11:00:00")


def test_open_deal_outranks_customer():
    out = cl(reg(), MATCHED, crm=StubCRM(open_deals={"A1": DEAL}, customers={"A1": CUSTOMER}))
    assert out["category"] == "open_deal" and out["deal"]["deal_id"] == "D1" and out["customer"]


def test_customer_and_target_account():
    assert cl(reg(), MATCHED, crm=StubCRM(customers={"A1": CUSTOMER}))["category"] == "customer"
    assert cl(reg(), MATCHED)["category"] == "target_account"


def test_competitor_beats_a_customer_domain():
    r = reg(company="K-03 workforce software")
    assert cl(r, MATCHED, crm=StubCRM(customers={"A1": CUSTOMER}))["category"] == "competitor"
    assert competitor_reason(reg(emails=["a@k03.example"]), None, COMPS, C) == "competitor_domain"
    assert competitor_reason(reg(company="Competitor K-03"), None, COMPS, C) == "competitor_company_text"
    assert competitor_reason(reg(company="K-99"), None, COMPS, C) is None
    assert competitor_reason(reg(), {"industry": "scheduling software vendor"}, COMPS, C) == "competitor_industry"


def test_students_by_title_or_academic_domain():
    assert cl(reg(job_title="MSc student"), MATCHED)["category"] == "student_or_job_seeker"
    assert cl(reg(emails=["a@uni-a.example"], email="a@uni-a.example"), {"status": "queue", "method": "personal_domain", "reason": "academic_domain", "guess_account_id": "", "guess_score": 0.0, "account_id": ""})["reason"] == "student_domain"


def test_new_company_in_profile_outside_profile_and_consultancy():
    un = {"status": "unmatched", "method": "", "reason": "no_account", "account_id": "", "domain_kind": "business", "guess_account_id": "", "guess_score": 0.0}
    base = {"found": True, "country": "Spain", "gaps": []}
    inp = cl(reg(), un, dict(base, industry="freight forwarder", employees=500, vertical="Logistics", segment_id="LOG_MM"))
    assert inp["category"] == "new_company_in_profile" and inp["segment_id"] == "LOG_MM"
    assert cl(reg(), un, dict(base, industry="grocery chain", employees=40, vertical="Retail", segment_id=""))["reason"] == "outside_size"
    assert cl(reg(), un, dict(base, industry="retail bank", employees=900, vertical="", segment_id=""))["reason"] == "outside_industry"
    assert cl(reg(), un, dict(base, industry="management consultancy", employees=30, vertical="", segment_id=""))["reason"] == "outside_consultancy"


def test_enrichment_gaps_make_the_registrant_unknown_with_the_gap_named():
    un = {"status": "unmatched", "method": "", "reason": "no_account", "account_id": "", "domain_kind": "business", "guess_account_id": "", "guess_score": 0.0}
    assert cl(reg(), un, None)["reason"] == "unknown_enrichment_gap_no_row"
    assert cl(reg(), un, {"found": True, "industry": "", "employees": 5, "vertical": "", "segment_id": "", "country": "", "gaps": ["industry"]})["reason"] == "unknown_enrichment_gap_industry"


def test_queued_registrants_are_unknown_and_consultant_titles_are_outside_profile():
    q = {"status": "queue", "method": "personal_domain", "reason": "personal_domain", "account_id": "", "domain_kind": "personal", "guess_account_id": "A1", "guess_score": 0.8}
    assert cl(reg(), q)["category"] == "unknown" and cl(reg(), q)["reason"] == "unknown_personal_domain"
    assert cl(reg(job_title="Independent advisor"), q)["reason"] == "outside_consultancy_title"


def test_every_classification_carries_a_reason():
    un = {"status": "unmatched", "method": "", "reason": "no_account", "account_id": "", "domain_kind": "business", "guess_account_id": "", "guess_score": 0.0}
    for r, m in [(reg(), MATCHED), (reg(job_title="student"), MATCHED), (reg(), un)]:
        assert cl(r, m)["reason"]


def test_load_competitors_reads_codes_and_domains():
    c = load_competitors(INPUTS)
    assert "K-01" in c["codes"] and "k01.example" in c["domains"]


def test_crm_state_uses_history_for_stage_and_amount(crm):
    did = next(d for d, h in crm.history.items() if len(h) >= 3)
    h = crm.history[did]
    assert crm.deal_at(did, h[0]["changed_at"])[0] == h[0]["to_stage"]
    assert crm.deal_at(did, h[-1]["changed_at"])[0] == h[-1]["to_stage"]
    assert crm.deal_at(did, "1999-01-01T00:00:00") is None


def test_customer_status_uses_contract_dates_not_the_current_flag(crm):
    c = next(r for r in crm.customers.values() if r["status"] == "churned")
    assert crm.customer_at(c["account_id"], c["contract_start_date"] + "T12:00:00") is not None
    assert crm.customer_at(c["account_id"], c["churn_or_downgrade_date"] + "T12:00:00") is None
    assert crm.customer_at(c["account_id"], "2000-01-01T00:00:00") is None


def test_a_close_runner_up_blocks_an_automatic_name_match(matcher, cfg):
    gap = cfg["matching"]["min_gap"]
    kind, acc, *_ = matcher._decide_by_name([(0.95, "A1"), (0.95 - gap + 0.01, "A2")])
    assert kind == "queue" and acc is None
    kind, acc, *_ = matcher._decide_by_name([(0.95, "A1"), (0.95 - gap - 0.01, "A2")])
    assert kind == "attach" and acc == "A1"
    kind, *_ = matcher._decide_by_name([(cfg["matching"]["auto_threshold"] - 0.01, "A1")])
    assert kind == "queue"

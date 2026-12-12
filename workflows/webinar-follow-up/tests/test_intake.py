import pytest
from webinarflow.intake import InputError, intake, normalise_email, overlay_late, read_rows, validate_row

from helpers import WEBINAR, cfg, raw

C = cfg()


def run(rows):
    return intake(rows, WEBINAR, C)


@pytest.mark.parametrize("change,reason", [
    ({"email": ""}, "email_missing"), ({"email": "nope"}, "email_malformed"), ({"email": "a@@b.example"}, "email_malformed"),
    ({"webinar_id": "other"}, "webinar_mismatch"), ({"at": "2026-13-01T00:00:00"}, "registered_at_malformed"), ({"attended": "maybe"}, "attended_value_unknown"),
    ({"minutes": "abc"}, "minutes_out_of_range"), ({"minutes": "-1"}, "minutes_out_of_range"), ({"minutes": "66"}, "minutes_out_of_range"),
    ({"attended": "no", "minutes": "10"}, "attended_inconsistent"),
])
def test_each_malformed_row_gets_its_own_reason(change, reason):
    assert validate_row(raw(**change), WEBINAR, C) == reason


def test_boundary_minutes_are_accepted():
    assert validate_row(raw(minutes="65"), WEBINAR, C) is None
    assert validate_row(raw(minutes="0", attended="no"), WEBINAR, C) is None


def test_email_normalisation():
    assert normalise_email(" Alex.B+x@Firm.Example ") == "alex.b@firm.example"


def test_same_email_in_three_spellings_merges_and_keeps_the_attending_row():
    rows = [raw("R1", "a.b@firm.example", attended="no", minutes="0"), raw("R2", "A.B@Firm.example ", minutes="40", at="2026-02-11T09:00:00"),
            raw("R3", "a.b+webinar@firm.example", attended="no", minutes="0", at="2026-02-12T09:00:00")]
    out = run(rows)
    assert len(out["registrants"]) == 1
    r = out["registrants"][0]
    assert r["attended"] and r["minutes"] == 40 and r["reg_ids"] == ["R1", "R2", "R3"]
    assert out["merges"][0]["kind"] == "same_email"


def test_two_emails_one_person_merge_when_only_one_attended():
    rows = [raw("R1", "a.b@firm.example", attended="no", minutes="0"), raw("R2", "alex.b@freemail-one.example", minutes="20")]
    out = run(rows)
    assert len(out["registrants"]) == 1
    assert out["registrants"][0]["email"] == "a.b@firm.example"          # the business address is the primary one
    assert out["registrants"][0]["minutes"] == 20 and len(out["registrants"][0]["emails"]) == 2


def test_two_people_with_one_name_who_both_attended_stay_two():
    rows = [raw("R1", "a.b@firm.example", minutes="20"), raw("R2", "a.b2@firm.example", minutes="30")]
    assert len(run(rows)["registrants"]) == 2


def test_same_name_different_company_is_not_merged():
    rows = [raw("R1", "a.b@firm.example", company="Firm", attended="no", minutes="0"), raw("R2", "a.b@other.example", company="Other", minutes="30")]
    assert len(run(rows)["registrants"]) == 2


def test_placeholder_company_never_merges_people():
    rows = [raw("R1", "a.b@firm.example", company="n/a", attended="no", minutes="0"), raw("R2", "a.b@freemail-one.example", company="n/a", minutes="30")]
    assert len(run(rows)["registrants"]) == 2


def test_internal_staff_are_dropped_and_counted():
    out = run([raw("R1", "x.y@nethbrook.example"), raw("R2")])
    assert out["counts"]["internal"] == 1 and len(out["registrants"]) == 1 and out["internal"][0]["reg_id"] == "R1"


def test_every_row_ends_in_exactly_one_place():
    rows = [raw("R1"), raw("R2", "a.b@FIRM.example"), raw("R3", email=""), raw("R4", "x.y@nethbrook.example"), raw("R5", "q.r@other.example", name="Quin R.")]
    out = run(rows)
    merged_away = sum(len(m["reg_ids"].split(";")) - 1 for m in out["merges"])
    assert out["counts"]["rejected"] + out["counts"]["internal"] + merged_away + out["counts"]["registrants"] == len(rows)


def test_late_overlay_replaces_and_adds():
    first = [raw("R1", attended="no", minutes="0"), raw("R2", "c.d@x.example", name="Cleo D.")]
    late = [raw("R1", minutes="45"), raw("R9", "n.n@y.example", name="Nico N.")]
    out = overlay_late(first, late)
    assert [r["reg_id"] for r in out] == ["R1", "R2", "R9"]
    assert out[0]["attended"] == "yes" and out[0]["minutes_watched"] == "45"


def test_missing_file_gives_a_clear_message(tmp_path):
    with pytest.raises(InputError, match="input file missing: nothing.csv"):
        read_rows(tmp_path / "nothing.csv")


def test_empty_file_and_missing_columns(tmp_path):
    p = tmp_path / "e.csv"
    p.write_text("", encoding="utf-8")
    with pytest.raises(InputError, match="empty"):
        read_rows(p)
    p.write_text("reg_id,email\n1,a@b.example\n", encoding="utf-8")
    with pytest.raises(InputError, match="lacks columns"):
        read_rows(p)


def test_header_only_file_gives_no_registrants(tmp_path):
    p = tmp_path / "h.csv"
    p.write_text("reg_id,webinar_id,email,name,company,job_title,registered_at,attended,minutes_watched\n", encoding="utf-8")
    assert run(read_rows(p))["registrants"] == []

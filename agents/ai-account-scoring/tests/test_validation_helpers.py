import random

from validation_power import multiplier, simulate_outcomes, two_prop_z


def test_multiplier_hand_computed():
    assert multiplier({"current_tooling": "spreadsheets", "hiring_field_staff": "yes"}) == 1.2 * 1.3
    assert multiplier({"current_tooling": "none", "hiring_field_staff": "no"}) == 0.9


def test_two_prop_z_hand_computed():
    # A 30/100, C 10/100: pooled p=0.2, se=sqrt(0.2*0.8*0.02)=0.05657, z=0.2/0.05657=3.536
    assert round(two_prop_z(30, 100, 10, 100), 3) == 3.536
    assert two_prop_z(0, 0, 1, 10) == 0.0


def test_simulation_keeps_segment_rate_on_average():
    accts = {"a": {"current_tooling": "spreadsheets", "hiring_field_staff": "yes"},
             "b": {"current_tooling": "competitor_tool", "hiring_field_staff": "no"}}
    deals = [{"account_id": "a", "segment_id": "S"}, {"account_id": "b", "segment_id": "S"}]
    rng = random.Random(1)
    total = sum(sum(simulate_outcomes(deals, accts, {"S": 0.2}, rng)) for _ in range(20000))
    assert abs(total / 40000 - 0.2) < 0.01

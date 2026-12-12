"""The scanner against a separately written implementation, on every simulated day."""


def test_scanner_agrees_with_the_oracle_on_every_day(built, isolated):
    assert len(isolated["days"]) == built["cfg"]["days"]
    assert isolated["mismatches"] == []
    assert not isolated["quarantine"]

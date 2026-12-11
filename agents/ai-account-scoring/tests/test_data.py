from acctscore.config import load_config
from acctscore.data import training_deals

CFG = load_config()


def deal(cohort="in_window", source="inbound", outcome="won"):
    return {"cohort": cohort, "source": source, "outcome": outcome}


def test_training_filter_keeps_only_closed_new_business_in_window():
    deals = [deal(), deal(outcome="lost"), deal(outcome="open"),
             deal(source="expansion"), deal(cohort="pre_window"),
             deal(cohort="legacy_customer")]
    assert len(training_deals(deals, CFG)) == 2

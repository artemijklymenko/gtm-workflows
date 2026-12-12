"""Derive rubric/rubric.yaml from closed deals before the evaluation cut-off.

Usage: python derive_rubric.py [--through-latest]
Default uses only deals closed before evaluation.cutoff_date, so the shipped rubric is the one that
was tested. --through-latest uses all closed deals (what a real deployment would do after review).
"""
import sys

from acctscore.config import REPO_ROOT, ROOT, load_config
from acctscore.data import load_accounts, load_deals, training_deals
from acctscore.evaluate import labels_for, time_split
from acctscore.rubric import build_rubric, save_rubric


def main(through_latest=False):
    cfg = load_config()
    folder = (REPO_ROOT / cfg["data"]["folder"]).resolve()
    accounts = load_accounts(folder)
    deals = training_deals(load_deals(folder), cfg)
    if not through_latest:
        deals, _ = time_split(deals, cfg["evaluation"]["cutoff_date"])
    labels, cuts = labels_for(accounts, cfg, deals)      # size cuts from the training deals' accounts only
    rubric = build_rubric(deals, accounts, labels, cuts, cfg)
    save_rubric(rubric, ROOT / "rubric" / "rubric.yaml")
    print(f"rubric written from {rubric['derived_from']['deals']} deals, tiers {rubric['tiers']}")


if __name__ == "__main__":
    main("--through-latest" in sys.argv)

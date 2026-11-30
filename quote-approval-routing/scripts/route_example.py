"""Route one example quote and print the result in a readable way.

Usage (from the quote-approval-routing folder):
    python scripts/route_example.py examples/quotes/02_sales_manager_discount.json
"""

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # so "routing" can be imported

from routing import load_policy, route_quote


def print_result(quote, result, policy):
    labels = policy["approver_labels"]
    print(f"Quote:     {quote.get('quote_id', '(no id)')}  {quote.get('name', '')}")
    print(f"Outcome:   {result['outcome'].replace('_', ' ').upper()}")
    if result["outcome"] == "approval_required":
        print(f"Approver:  {labels[result['required_approver']]}")
    print("Why:")
    for reason in result["reasons"]:
        print(f"  - {reason}")
    if result["numbers"] is None:
        return
    numbers = result["numbers"]
    print("Numbers:")
    print(f"  Annual list value    {numbers['annual_list']:>12,.2f} {policy['currency']}")
    print(f"  Annual net value     {numbers['annual_net']:>12,.2f} {policy['currency']}")
    print(f"  Effective discount   {numbers['effective_discount_pct']:>12.2f} %")
    print(f"  Band                 {numbers['band']:>12}")
    unit = "month" if numbers["term_months"] == 1 else "months"
    print(f"  Term                 {numbers['term_months']:>5} {unit} ({numbers['term_type']})")
    print(f"  Payment terms        {'Net ' + str(numbers['payment_terms_days']):>12}")
    print("What each rule said on its own:")
    for rule, approver in result["rule_results"].items():
        print(f"  {rule:<14} {labels[approver]}")


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    with open(sys.argv[1], encoding="utf-8") as file:
        quote = json.load(file)
    policy = load_policy()
    print_result(quote, route_quote(quote, policy), policy)


if __name__ == "__main__":
    main()

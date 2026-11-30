# Quote approval routing

**Write-up in progress.**

A small routing engine for a fictional company, Nethbrook: given one quote, it decides who must approve it and explains why. The policy is written out in plain words in [docs/policy.md](docs/policy.md).

## Run the tests

```
pip install -r requirements.txt
python -m pytest -q
python scripts/exhaustive_check.py
python scripts/route_example.py examples/quotes/02_sales_manager_discount.json
```

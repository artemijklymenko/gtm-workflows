"""Safe automatic fixes. Only the fields listed in ALLOWED can ever be written, and only by the rules listed."""
from . import textnorm as tn

# rule -> (object, field, function giving the fixed value or None to leave the value alone)
ALLOWED = {
    "ACC-COUNTRY-VARIANT": ("account", "country", lambda v: tn.canonical("country", v)),
    "ACC-INDUSTRY-VARIANT": ("account", "industry", lambda v: tn.canonical("industry", v)),
    "ACC-CITY-FORMAT": ("account", "city", lambda v: tn.city_clean(v)),
    "CON-COUNTRY-VARIANT": ("contact", "country", lambda v: tn.canonical("country", v)),
    "CON-EMAIL-FORMAT": ("contact", "email", lambda v: tn.email_clean(v)),
}
PROTECTED = {"name", "amount_eur", "owner_id", "close_date", "created_date", "last_activity_date", "deactivated_on", "stage",
             "outcome", "do_not_contact", "is_decision_maker", "lifecycle", "account_id"}


def apply_auto_fixes(state, findings, day, rules):
    """Fix findings of rules whose auto_fix is true. Returns the log rows (before and after for every change)."""
    log = []
    for f in findings:
        rule = f["rule_id"]
        if rule not in ALLOWED or not rules[rule]["auto_fix"]:
            continue
        obj, field, fn = ALLOWED[rule]
        assert field not in PROTECTED, field
        row = state.table(obj).get(f["record"])
        if row is None:
            continue
        before = row[field]
        after = fn(before)
        if after is None or after == before:
            continue
        row[field] = after
        log.append({"day": day.isoformat(), "rule_id": rule, "object": obj, "record": f["record"], "field": field,
                    "before": before, "after": after})
    return log

"""A second, separately written statement of the playbook's numeric bands. Used only by tests.

It shares no code with redline.numeric and it does not read playbook.yaml, so a slip in either shows up as a disagreement.
Each entry: (limit, direction, [(upper bound or lower bound, outcome, approver, fallback condition)...], else outcome).
"""


def _band(value, rows, last, deal_eur, higher=True):
    for limit, outcome, approver, min_eur in rows:
        inside = value <= limit + 1e-9 if higher else value >= limit - 1e-9
        if inside:
            if outcome == "fallback" and min_eur is not None and deal_eur < min_eur:
                return "needs_approval", approver
            if outcome == "fallback":
                return "fallback", "Deal owner"
            return outcome, (None if outcome == "standard" else approver)
    return last


def payment_days(v, eur):
    return _band(v, [(30, "standard", None, None), (45, "fallback", "Finance", 20000), (60, "needs_approval", "Finance", None)], ("never_accepted", "Legal"), eur)


def price_notice_days(v, eur):
    return _band(v, [(60, "standard", None, None), (90, "fallback", None, None), (120, "needs_approval", "Finance", None)], ("never_accepted", "Legal"), eur)


def liability_cap_multiple(v, eur):
    return _band(v, [(1.0, "standard", None, None), (1.5, "fallback", "Legal", 60000), (2.0, "needs_approval", "Legal", None)], ("never_accepted", "Legal"), eur)


def breach_notice_hours(v, eur):
    return _band(v, [(72, "standard", None, None), (48, "fallback", None, None), (24, "needs_approval", "Security", None)], ("never_accepted", "Legal"), eur, higher=False)


def sla_credit_pct(v, eur):
    return _band(v, [(10, "standard", None, None), (15, "fallback", "Finance", 30000), (25, "needs_approval", "Finance", None)], ("never_accepted", "Legal"), eur)


def uptime_pct(v, eur):
    return _band(v, [(99.5, "standard", None, None), (99.7, "fallback", "Finance", 25000), (99.9, "needs_approval", "Finance", None)], ("never_accepted", "Legal"), eur)


def audit_notice_days(v, eur):
    return _band(v, [(30, "standard", None, None), (20, "fallback", None, None), (10, "needs_approval", "Security", None)], ("never_accepted", "Legal"), eur, higher=False)


def insurance_eur_m(v, eur):
    return _band(v, [(2, "standard", None, None), (5, "fallback", "Finance", 100000), (10, "needs_approval", "Finance", None)], ("never_accepted", "Legal"), eur)


ORACLES = {"payment_days": payment_days, "price_notice_days": price_notice_days, "liability_cap_multiple": liability_cap_multiple,
           "breach_notice_hours": breach_notice_hours, "sla_credit_pct": sla_credit_pct, "uptime_pct": uptime_pct,
           "audit_notice_days": audit_notice_days, "insurance_eur_m": insurance_eur_m}

# One sentence per metric with a single number slot.
SENTENCES = {
    "payment_days": ("fees_payment", "Each invoice is payable within {v} days of the invoice date.", [10, 30, 31, 45, 46, 60, 61, 90, 120]),
    "price_notice_days": ("term_renewal", "The Supplier shall give the Customer written notice of any increase in the Fees at least {v} days before renewal.", [30, 60, 61, 90, 91, 120, 121, 180]),
    "liability_cap_multiple": ("liability", "Each party's total liability under this Agreement in any contract year is limited to {v} times the Fees paid or payable for that contract year.", [0.5, 1, 1.25, 1.5, 1.75, 2, 3, 10]),
    "breach_notice_hours": ("data_protection", "The Supplier shall notify the Customer within {v} hours of becoming aware of a personal data breach affecting Customer Data.", [96, 72, 71, 48, 47, 36, 24, 23, 12, 4]),
    "sla_credit_pct": ("service_levels", "If availability falls below that level in a month, the Customer is entitled to a service credit of {v} percent of the monthly Fees for that month.", [5, 10, 11, 15, 16, 25, 26, 50]),
    "uptime_pct": ("service_levels", "The Supplier shall make the Services available at least {v} percent of each calendar month, excluding planned maintenance.", [99, 99.5, 99.6, 99.7, 99.8, 99.9, 99.95, 99.99]),
    "audit_notice_days": ("audit_rights", "The Customer may audit the Supplier's compliance with this Agreement once in any 12 month period on at least {v} days' written notice.", [60, 30, 29, 20, 19, 10, 9, 2]),
    "insurance_eur_m": ("insurance", "The Supplier shall maintain professional indemnity and cyber insurance with cover of at least EUR {v} million per claim during the term.", [1, 2, 3, 5, 6, 10, 11, 50]),
}

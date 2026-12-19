"""Naming helpers shared by the generator and the pipeline: account domains and rep email addresses."""
import re

INTERNAL_DOMAIN = "nethbrook.example"


def slug(name):
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def domain_of(account_name):
    """The email domain of an account in the synthetic data: its slugged name on the reserved .example domain."""
    return slug(account_name) + ".example"


def rep_email(name):
    parts = name.lower().replace("'", "").split(" ")
    return f"{parts[0]}.{parts[-1]}@{INTERNAL_DOMAIN}"


def email_domain(address):
    return address.rsplit("@", 1)[-1].strip().lower() if "@" in address else ""

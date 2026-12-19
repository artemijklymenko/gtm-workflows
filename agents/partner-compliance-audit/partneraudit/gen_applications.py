"""Generates 14 applicant folders of text documents and the answer key for part A. The pipeline never imports this."""
import random
import shutil
from pathlib import Path

from .config import write_csv

KINDS = ["Logistics Consulting", "Field Services Integration", "Retail Systems", "Care Technology Advisory", "Workforce Analytics", "Payroll Services"]
SUFFIX = {"Italy": "S.r.l.", "Germany": "GmbH", "Spain": "S.L.", "Netherlands": "B.V.", "Ireland": "Ltd"}
FIRST = ["Marta", "Jonas", "Elin", "Pavel", "Rosa", "Tomas", "Nadia", "Luca", "Hanna", "Diego", "Ines", "Karl", "Mila", "Anton"]
FILES = ["registration.txt", "insurance.txt", "data_protection.txt", "code_of_conduct.txt", "consultants.txt", "references.txt"]

# applicant -> (status, requirement ids that must be reported, what was planted)
PLANTS = {
    "A-01": ("ready", "", "complete; insurance valid up to and including the review date"),
    "A-02": ("ready", "", "complete; registration issued 363 days before the review date"),
    "A-03": ("not_ready", "O3", "insurance certificate expired"),
    "A-04": ("not_ready", "O2", "insurance names a different trading name"),
    "A-05": ("not_ready", "O3", "insurance certificate missing"),
    "A-06": ("not_ready", "O3", "cover EUR 600,000 below the minimum"),
    "A-07": ("not_ready", "O1", "registration document 15 months old"),
    "A-08": ("not_ready", "O6", "every consultant certificate expired"),
    "A-09": ("not_ready", "O5", "code of conduct not signed"),
    "A-10": ("not_ready", "O4", "data protection contact is a mailbox, not a named person"),
    "A-11": ("not_ready", "O7", "one reference only"),
    "A-12": ("ready", "", "entity name differs only by case, suffix and ampersand"),
    "A-13": ("not_ready", "O3;O6", "cover written as 750.000 EUR, and a consultant date that cannot be read"),
    "A-14": ("ready", "", "dates and amounts written in other formats"),
}


def _docs(i, rng, country):
    a = f"A-{i:02d}"
    name = f"Applicant {i:02d} {KINDS[i % len(KINDS)]} {SUFFIX[country]}"
    person = f"{FIRST[i - 1]} {chr(65 + (i * 7) % 26)}."
    d = {
        "registration": ["Certificate of company registration", f"Registered name: {name}", f"Registration number: REG-{100000 + i * 137}",
                         "Date of issue: 2026-03-02", f"Registered office country: {country}"],
        "insurance": ["Liability insurance certificate", f"Insured: {name}", "Cover per claim: EUR 2,000,000", "Valid from: 2026-01-01", "Valid to: 2026-12-31"],
        "data_protection": ["Data protection contact", f"Name: {person}", "Role: Data protection officer", f"Email: dp.{a.lower()}@applicant-{i:02d}.example"],
        "code_of_conduct": ["Nethbrook partner code of conduct", f"Partner: {name}", f"Signed by: {person}, Managing director", "Signature date: 2026-05-12", "Status: signed"],
        "consultants": ["Certified consultants", f"1. {FIRST[(i + 3) % 14]} P., certificate NC-{1000 + i}, valid until 2027-02-28",
                        f"2. {FIRST[(i + 5) % 14]} R., certificate NC-{2000 + i}, valid until 2027-06-30"],
        "references": ["Customer references", f"1. Customer R-{i:02d}a, role: Head of Operations, project year: 2025",
                       f"2. Customer R-{i:02d}b, role: Planning Manager, project year: 2026"],
    }
    return a, name, person, d


def generate(cfg, build):
    build = Path(build)
    root = build / "inputs" / "applications"
    if root.exists():
        shutil.rmtree(root)
    rng = random.Random(cfg["seed"] + 1)
    countries = ["Italy", "Germany", "Spain", "Netherlands", "Ireland"]
    answers = []
    for i in range(1, cfg["applicant_count"] + 1):
        a, name, person, d = _docs(i, rng, countries[i % len(countries)])
        if a == "A-02":
            d["registration"][3] = "Date of issue: 2025-12-02"
        if a == "A-01":
            d["insurance"][4] = "Valid to: 2026-11-30"
        if a == "A-03":
            d["insurance"][4] = "Valid to: 2026-09-30"
        if a == "A-04":
            d["insurance"][1] = "Insured: " + name.replace(KINDS[i % len(KINDS)], "Freight Advisory")
        if a == "A-05":
            d.pop("insurance")
        if a == "A-06":
            d["insurance"][2] = "Cover per claim: EUR 600,000"
        if a == "A-07":
            d["registration"][3] = "Date of issue: 2025-08-14"
        if a == "A-08":
            d["consultants"] = ["Certified consultants", "1. Luca P., certificate NC-1088, valid until 2026-06-30", "2. Rosa T., certificate NC-1090, valid until 2026-02-28"]
        if a == "A-09":
            d["code_of_conduct"][3:] = ["Signature date: ", "Status: not signed"]
        if a == "A-10":
            d["data_protection"] = ["Data protection contact", "Name: privacy mailbox", "Role: shared mailbox", f"Email: privacy@applicant-{i:02d}.example"]
        if a == "A-11":
            d["references"] = d["references"][:2]
        if a == "A-12":
            d["registration"][1] = "Registered name: Applicant 12 Field Services Integration GmbH"
            d["insurance"][1] = "Insured: APPLICANT 12 Field Services Integration Gmbh"
            d["code_of_conduct"][1] = "Partner: Applicant 12  Field Services Integration"
        if a == "A-13":
            d["insurance"][2] = "Cover per claim: 750.000 EUR"
            d["consultants"] = ["Certified consultants", "1. Luca P., certificate NC-1301, valid until end of next spring"]
        if a == "A-14":
            d["registration"][3] = "Date of issue: 2 March 2026"
            d["insurance"][2] = "Cover per claim: EUR 1.5 million"
            d["insurance"][3] = "Valid from: 01/01/2026"
            d["insurance"][4] = "Valid to: 31/12/2026"
            d["consultants"][1] = d["consultants"][1].replace("2027-02-28", "28 February 2027")
        if a == "A-12":
            d["references"] = ["Customer references"] + d["references"][1:]
            d["references"].append("3. Customer R-12c, role: Operations Director, project year: 2024")
        folder = root / a
        folder.mkdir(parents=True, exist_ok=True)
        for key, lines in d.items():
            (folder / f"{key}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        status, reqs, note = PLANTS[a]
        answers.append({"applicant": a, "expected_status": status, "expected_requirements": reqs, "note": note})
    write_csv(build / "answer" / "planted_applications.csv", answers, ["applicant", "expected_status", "expected_requirements", "note"])

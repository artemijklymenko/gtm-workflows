"""The invented standard subscription agreement. Generator side only: the pipeline reads the rendered file."""

PREAMBLE = ("# Subscription Agreement\n\n"
            "This Agreement is made between Nethbrook (the Supplier) and the customer named in the Order Form (the Customer).\n")

# (clause id, heading, [sub-clause lines]). Each line is one numbered sub-clause of one or two sentences.
CLAUSES = [
    ("fees_payment", "Fees and Payment", [
        "The Customer shall pay the Fees set out in the Order Form. The Supplier shall invoice the Fees annually in advance.",
        "Each invoice is payable within 30 days of the invoice date.",
        "The Supplier may charge interest on late payments at 1 percent per month.",
        "Fees exclude taxes, which the Customer shall pay where applicable.",
    ]),
    ("term_renewal", "Term and Renewal", [
        "This Agreement starts on the Effective Date and continues for the initial term set out in the Order Form.",
        "After the initial term, this Agreement renews automatically for successive periods of 12 months unless either party gives written notice of non-renewal at least 60 days before the end of the current period.",
        "The Supplier shall give the Customer written notice of any increase in the Fees at least 60 days before renewal.",
    ]),
    ("termination", "Termination", [
        "Either party may terminate this Agreement by written notice if the other party commits a material breach and does not remedy it within 30 days of notice.",
        "Either party may terminate this Agreement immediately by written notice if the other party becomes insolvent.",
        "The Customer has no right to terminate this Agreement for convenience during the term. On termination for any reason the Customer shall pay all Fees due up to the date of termination.",
    ]),
    ("liability", "Limitation of Liability", [
        "Each party's total liability under this Agreement in any contract year is limited to the Fees paid or payable for that contract year.",
        "Neither party is liable for indirect or consequential loss, or for loss of profit.",
        "Nothing in this Agreement limits liability that cannot be limited by law.",
    ]),
    ("indemnities", "Indemnities", [
        "The Supplier shall defend the Customer against any third party claim that the Services infringe that third party's intellectual property rights, and shall pay the damages finally awarded.",
        "The Customer shall defend the Supplier against any third party claim arising from the Customer's use of the Services in breach of this Agreement.",
        "The indemnities in this clause are subject to the limit in clause 4.",
        "The indemnified party shall notify the other party promptly of any claim and allow it to control the defence.",
    ]),
    ("data_protection", "Data Protection", [
        "The Supplier shall process Customer Data only on the Customer's documented instructions and in line with applicable data protection law.",
        "The Supplier shall store Customer Data within the European Economic Area.",
        "The Supplier shall notify the Customer without undue delay and in any event within 72 hours of becoming aware of a personal data breach affecting Customer Data.",
        "On termination the Supplier shall delete or return Customer Data within 90 days on request.",
    ]),
    ("confidentiality", "Confidentiality", [
        "Each party shall keep the other party's Confidential Information secret and use it only to perform or receive the Services.",
        "Confidential Information excludes information that is public, already known to the recipient or independently developed.",
        "These obligations continue for 3 years after the end of this Agreement.",
    ]),
    ("service_levels", "Service Levels", [
        "The Supplier shall make the Services available at least 99.5 percent of each calendar month, excluding planned maintenance.",
        "If availability falls below that level in a month, the Customer is entitled to a service credit of 10 percent of the monthly Fees for that month.",
        "Service credits are the Customer's only remedy for failure to meet the availability level.",
    ]),
    ("intellectual_property", "Intellectual Property", [
        "The Supplier and its licensors own all intellectual property rights in the Services.",
        "The Customer owns all rights in Customer Data.",
        "The Supplier grants the Customer a non-exclusive licence to use the Services during the term for its internal business purposes.",
    ]),
    ("governing_law", "Governing Law and Jurisdiction", [
        "This Agreement is governed by the laws of Ireland.",
        "The courts of Dublin have exclusive jurisdiction over any dispute arising from this Agreement.",
    ]),
    ("assignment", "Assignment", [
        "Neither party may assign this Agreement without the other party's written consent, except to an affiliate or to a successor to all or substantially all of its business.",
    ]),
    ("publicity", "Publicity", [
        "The Supplier may name the Customer as a customer and display the Customer's logo on its website and in sales materials.",
        "Any press release naming the Customer needs the Customer's prior approval.",
    ]),
    ("audit_rights", "Audit Rights", [
        "The Customer may audit the Supplier's compliance with this Agreement once in any 12 month period on at least 30 days' written notice.",
        "The Supplier shall also provide its latest independent assurance report on request.",
    ]),
    ("insurance", "Insurance", [
        "The Supplier shall maintain professional indemnity and cyber insurance with cover of at least EUR 2 million per claim during the term.",
    ]),
    ("security", "Security", [
        "The Supplier shall maintain technical and organisational security measures that match good industry practice.",
        "The Supplier shall keep an independent information security certification in force throughout the term.",
        "The Supplier shall carry out penetration testing of the Services at least once a year.",
    ]),
    ("subcontractors", "Subcontractors", [
        "The Supplier may use subcontractors to deliver the Services and remains responsible for their performance.",
        "The Supplier shall publish a list of subcontractors that process Customer Data and shall give the Customer 30 days' notice of any addition.",
    ]),
    ("service_changes", "Changes to the Service", [
        "The Supplier may update the Services from time to time.",
        "No update shall materially reduce the functionality of the Services during the term.",
    ]),
    ("notices", "Notices", [
        "Notices shall be in writing and sent to the addresses in the Order Form.",
        "Notices sent by email are treated as received on the next business day.",
    ]),
]


def clause_ids():
    return [c[0] for c in CLAUSES]


def render_clause(number, heading, lines, style="hash"):
    """One clause as markdown. `style` is the heading style: hash, bold, plain or caps."""
    title = {"hash": f"## {number}. {heading}", "bold": f"**{number}. {heading}**",
             "plain": f"Clause {number}: {heading}", "caps": f"## {number}. {heading.upper()}"}[style]
    body = "\n\n".join(f"{number}.{i} {text}" for i, text in enumerate(lines, 1))
    return f"{title}\n\n{body}\n"


def render(clauses=None, preamble=PREAMBLE):
    clauses = CLAUSES if clauses is None else clauses
    return preamble + "\n" + "\n".join(render_clause(i, h, ls) for i, (_, h, ls) in enumerate(clauses, 1))

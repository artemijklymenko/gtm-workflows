"""The invented stack: tools, contracts, seat plans and capability matrix. Plain data, read only by the generator."""

# tool_id: name, category, owner_team, purpose, crm_link, personal data, creates own records, administrator
TOOLS = [
    ("T01", "CRM", "CRM", "Sales", "System of record for accounts, deals and customers", "self", True, True, "R17"),
    ("T02", "Sales engagement A", "Sales engagement", "Sales", "Email and call sequences for outbound and follow-up", "both", True, True, "R17"),
    ("T03", "Data enrichment A", "Data enrichment", "RevOps", "Adds contact and company fields to CRM records", "writes", True, False, "R17"),
    ("T04", "Data enrichment B", "Data enrichment", "Marketing", "Adds contact and company fields to leads", "writes", True, False, "R17"),
    ("T05", "Conversation recording", "Conversation recording", "Sales", "Records and analyses sales calls", "writes", True, True, "R17"),
    ("T06", "E-signature", "E-signature", "Sales", "Signs order forms and amendments", "writes", True, True, "R17"),
    ("T07", "Scheduling links", "Scheduling links", "Sales", "Lets prospects book meetings", "writes", True, True, "R17"),
    ("T08", "Intent data", "Intent data", "Marketing", "Shows which accounts are researching the category", "writes", False, False, "R17"),
    ("T09", "BI dashboards", "BI dashboards", "RevOps", "Dashboards over CRM and finance data", "reads", False, False, "R17"),
    ("T10", "CPQ add-on", "CPQ add-on", "Sales", "Builds quotes with price rules inside the CRM", "writes", False, True, "R17"),
    ("T11", "Dialler", "Dialler", "Sales", "Phone calling with call logging", "both", True, True, "R17"),
    ("T12", "Marketing automation", "Marketing automation", "Marketing", "Email campaigns, forms and landing pages", "both", True, True, "M01"),
    ("T13", "Webinar platform", "Webinar platform", "Marketing", "Hosts webinars and collects registrations", "reads", True, True, "X03"),
    ("T14", "Customer success platform", "Customer success platform", "Customer Success", "Health scores and renewal tracking for customers", "reads", True, True, "R18"),
    ("T15", "Contract storage", "Contract storage", "Finance", "Stores signed contracts and tracks renewal dates", "writes", True, True, "R16"),
    ("T16", "Chat widget", "Chat widget", "Marketing", "Live chat on the website", "writes", True, True, ""),
    ("T17", "Lead routing add-on", "Lead routing add-on", "", "Assigns inbound leads to owners in the CRM", "writes", False, False, "R17"),
    ("T18", "Sales content library", "Sales content library", "Sales", "Shared decks, one-pagers and battle cards", "none", False, False, "R02"),
    ("T19", "Prospect video", "Prospect video", "Sales", "Records and sends short personal videos to prospects", "none", True, True, "R12"),
    ("T20", "Survey tool", "Survey tool", "Customer Success", "Customer and prospect surveys", "none", False, False, ""),
    ("T21", "Data warehouse sync", "Data warehouse sync", "RevOps", "Copies CRM tables to the warehouse", "reads", True, False, ""),
    ("T22", "List cleaning", "List cleaning", "Marketing", "Validates and de-duplicates email and phone lists", "none", True, False, "M07"),
]

# tool_id: seats_bought (blank for flat), price_model, unit_price, billing, term_months, renewal, notice_days, auto_renew, uplift_pct, seat_floor_pct
CONTRACTS = {
    "T01": (40, "per_seat_month", "75.00", "annual", 12, "2027-06-30", 90, True, 5, None),
    "T02": (22, "per_seat_month", "95.00", "annual", 12, "2027-04-15", 60, True, 5, None),
    "T03": (16, "per_seat_month", "70.00", "annual", 12, "2027-03-10", 45, True, 20, None),
    "T04": (12, "per_seat_month", "55.00", "annual", 12, "2027-02-20", 30, True, None, None),
    "T05": (20, "per_seat_month", "60.00", "quarterly", 12, "2027-01-24", 30, True, None, None),
    "T06": (14, "per_seat_month", "30.00", "annual", 12, "2027-02-05", 30, True, None, None),
    "T07": (22, "per_seat_month", "10.00", "monthly", 12, "2027-08-01", 30, True, None, None),
    "T08": (None, "flat_year", "24000.00", "annual", 12, "2027-01-09", 60, True, None, None),
    "T09": (15, "per_seat_month", "20.00", "annual", 12, "2027-05-31", 30, True, None, None),
    "T10": (None, "flat_year", "9600.00", "annual", 12, "2027-03-15", 30, False, None, None),
    "T11": (12, "per_seat_month", "70.00", "monthly", 12, "2027-02-14", 30, True, None, None),
    "T12": (None, "flat_year", "18000.00", "annual", 24, "2027-09-30", 60, True, 4, None),
    "T13": (None, "flat_year", "6000.00", "annual", 12, "2027-02-28", 30, True, None, None),
    "T14": (8, "per_seat_month", "140.00", "annual", 12, "2027-05-01", 60, True, None, None),
    "T15": (None, "flat_year", "7200.00", "annual", 12, "2027-10-01", 30, True, None, None),
    "T16": (None, "flat_year", "3600.00", "annual", 12, "2027-01-31", 14, True, None, None),
    "T17": (None, "flat_year", "4800.00", "annual", 12, "2027-04-30", 30, False, None, None),
    "T18": (20, "per_seat_month", "12.00", "monthly", 12, "2027-03-20", 30, True, None, 60),
    "T19": (10, "per_seat_month", "30.00", "annual", 12, "2027-06-15", 30, True, None, None),
    "T20": (None, "flat_year", "1200.00", "annual", 12, "2027-04-01", 30, True, None, None),
    "T21": (None, "flat_year", "8400.00", "annual", 12, "2027-07-31", 30, True, None, None),
    "T22": (3, "per_seat_month", "50.00", "monthly", 12, "2027-02-01", 30, True, None, None),
}

# user groups
AE = [f"R{n:02d}" for n in range(4, 12)]
SDR = ["R12", "R13", "R14", "R15"]
MGR = ["R02", "R03"]
CSM = ["R18", "R19", "R20"]
MKT = [f"M{n:02d}" for n in range(1, 10)]
SUP = [f"S{n:02d}" for n in range(1, 9)]
CSO = [f"C{n:02d}" for n in range(1, 6)]
FIN = [f"F{n:02d}" for n in range(1, 4)]
SVC = ["SVC01", "SVC02", "SVC03", "SVC04"]

# seat plans: list of (user or group, behaviour), behaviour may be a dict of weights drawn once per user.
# admin / integration / idle_integration set the seat type. new: assigned 2026-11-12. lapsed:k last active month index (0 = Dec 2025).
H, R_, L_ = "heavy", "regular", "light"
SEATS = {
    "T01": [(AE, {H: .7, R_: .3}), (SDR, H), (MGR, R_), ("R01", R_), ("R16", L_), ("R17", "admin"), (CSM, {R_: .7, L_: .3}),
            (MKT[:5], R_), (CSO[:4], R_), ("C05", "new"), ("S01", R_), ("S02", "dormant"), ("X01", "leaver"), ("X02", "leaver"), ("X04", "leaver"), ("X05", "leaver")],
    "T02": [(AE, {H: .75, R_: .25}), (SDR, H), (MGR, R_), ("R18", R_), ("R19", R_), ("R20", L_), ("R17", "admin"), ("X01", "leaver"), ("X02", "leaver"), ("SVC01", "integration")],
    "T03": [(SDR, R_), (AE[:5], {R_: .6, L_: .4}), ("R09", "dormant"), ("R17", "admin"), ("SVC02", "integration"), ("M01", R_), ("M02", R_)],
    "T04": [("M03", R_), ("M04", R_), ("R12", R_), ("R05", L_), ("R13", "dormant"), ("R14", "dormant"), ("R15", "lapsed:3"), ("X03", "leaver"), ("R17", "admin"), ("SVC04", "idle_integration")],
    "T05": [(AE, {H: .5, R_: .5}), (MGR, R_), ("R18", R_), ("R19", "lapsed:6"), ("R20", "new"), ("R12", "lapsed:5"), ("R13", "lapsed:7"), ("R17", "admin"), ("X01", "leaver"), ("X02", "leaver")],
    "T06": [(AE[:5], R_), (MGR, R_), ("R16", R_), ("F01", "quarterly"), ("F02", L_), ("R17", "admin"), ("X02", "leaver")],
    "T07": [(AE, R_), (SDR, R_), (CSM, {R_: .5, L_: .5}), (MGR, R_), ("X01", "leaver")],
    "T08": [("M01", R_), ("M02", L_), ("R12", R_), ("R13", R_), ("R14", L_), ("R17", "admin"), ("R02", "dormant")],
    "T09": [("R01", R_), ("R02", R_), ("R03", R_), ("R16", "quarterly"), ("R17", "admin"), (FIN, L_), ("C01", L_), ("C02", "dormant"), ("M04", L_), ("M05", "dormant"), ("X03", "leaver")],
    "T10": [(AE, {H: .5, R_: .5}), (MGR, R_), ("R16", L_), ("R17", "admin"), ("X02", "leaver")],
    "T11": [(SDR, H), ("R04", R_), ("R05", R_), ("R06", L_), ("R07", "dormant"), ("R08", "lapsed:4"), ("R17", "admin"), ("X01", "leaver")],
    "T12": [(MKT[:8], {H: .5, R_: .5}), ("M09", "new"), ("X03", "leaver"), ("R17", "admin")],
    "T13": [("M01", R_), ("M02", L_), ("M03", L_), ("M06", "dormant"), ("X03", "leaver")],
    "T14": [("R18", R_), ("R19", R_), ("R20", L_), ("C01", R_), ("C02", "dormant"), ("C03", "lapsed:6"), ("C04", "late:9"), ("X05", "leaver")],
    "T15": [("R16", R_), ("F01", R_), ("F02", R_), ("F03", "quarterly"), ("R01", L_), (AE[:3], R_), ("R17", "admin"), (MGR, L_)],
    "T16": [("M01", R_), ("M02", R_), (SUP[:3], R_), ("S04", "dormant"), ("X04", "leaver")],
    "T17": [("R17", "admin"), ("R02", L_), ("R03", L_), ("M04", L_)],
    "T18": [(AE, {L_: .6, R_: .4}), (SDR, L_), (MGR, "dormant"), ("X01", "leaver"), ("X02", "leaver")],
    "T19": [(SDR, R_), (AE[:3], L_), ("M05", R_), ("X01", "leaver")],
    "T20": [("C01", L_), ("C02", "dormant"), ("M06", "dormant")],
    "T21": [("R17", "admin"), ("F01", L_), ("SVC03", "integration")],
    "T22": [("R17", "admin"), ("M07", R_), ("M08", "dormant")],
}

CAPABILITIES = ["sequencing", "contact_enrichment", "company_enrichment", "call_recording", "call_analysis", "e_signature",
                "meeting_scheduling", "intent_signals", "dashboards", "quote_generation", "phone_dialling", "email_campaigns",
                "forms_landing_pages", "webinar_hosting", "health_scoring", "document_storage", "live_chat", "lead_routing",
                "content_sharing", "video_messages", "surveys", "data_export", "list_cleaning", "contract_tracking", "pipeline_management"]

# tool_id: {capability: (level, usage share)}. Usage shares add to 1 per tool.
CAPS = {
    "T01": {"pipeline_management": (2, .45), "dashboards": (1, .15), "lead_routing": (1, .08), "quote_generation": (1, .04), "document_storage": (1, .06),
            "health_scoring": (1, .06), "meeting_scheduling": (1, .06), "email_campaigns": (1, 0), "contract_tracking": (1, .04), "data_export": (1, .06)},
    "T02": {"sequencing": (2, .55), "phone_dialling": (1, .08), "email_campaigns": (1, .05), "meeting_scheduling": (1, .06), "contact_enrichment": (1, .10),
            "call_recording": (1, .04), "content_sharing": (1, .06), "video_messages": (1, 0), "dashboards": (1, .06)},
    "T03": {"contact_enrichment": (2, .45), "company_enrichment": (2, .35), "list_cleaning": (1, .08), "intent_signals": (1, .04), "data_export": (1, .08)},
    "T04": {"contact_enrichment": (2, .55), "company_enrichment": (2, .30), "list_cleaning": (1, .15)},
    "T05": {"call_recording": (2, .50), "call_analysis": (2, .38), "dashboards": (1, .06), "document_storage": (1, .06)},
    "T06": {"e_signature": (2, .85), "document_storage": (1, .10), "contract_tracking": (1, .05)},
    "T07": {"meeting_scheduling": (2, .90), "dashboards": (1, .10)},
    "T08": {"intent_signals": (2, .80), "company_enrichment": (1, .12), "dashboards": (1, .08)},
    "T09": {"dashboards": (2, .85), "data_export": (1, .15)},
    "T10": {"quote_generation": (2, .80), "document_storage": (1, .10), "e_signature": (1, .10)},
    "T11": {"phone_dialling": (2, .60), "call_recording": (2, .20), "sequencing": (1, .08), "call_analysis": (1, .05), "contact_enrichment": (1, .07)},
    "T12": {"email_campaigns": (2, .50), "forms_landing_pages": (2, .25), "surveys": (1, .05), "lead_routing": (1, .05), "dashboards": (1, .08),
            "list_cleaning": (1, .02), "content_sharing": (1, .05)},
    "T13": {"webinar_hosting": (2, .85), "email_campaigns": (1, .05), "forms_landing_pages": (1, .05), "surveys": (1, .05)},
    "T14": {"health_scoring": (2, .35), "dashboards": (1, .20), "pipeline_management": (1, .10), "surveys": (1, .15), "document_storage": (1, .05), "email_campaigns": (1, .15)},
    "T15": {"document_storage": (2, .35), "contract_tracking": (2, .35), "e_signature": (2, .30)},
    "T16": {"live_chat": (2, .85), "forms_landing_pages": (1, .10), "lead_routing": (1, .05)},
    "T17": {"lead_routing": (2, .95), "data_export": (1, .05)},
    "T18": {"content_sharing": (2, .80), "document_storage": (1, .12), "video_messages": (1, .08)},
    "T19": {"video_messages": (2, .80), "content_sharing": (1, .12), "sequencing": (1, .08)},
    "T20": {"surveys": (2, .90), "forms_landing_pages": (1, .10)},
    "T21": {"data_export": (2, .90), "dashboards": (1, .10)},
    "T22": {"list_cleaning": (2, .90), "contact_enrichment": (1, .10)},
}

REQUESTS = [
    # id, title, capability, team, annual cost, first term, pilot, requirements, references, api, crm mapping
    ("RQ1", "Call summary add-on", "call_analysis", "Sales", "9000.00", 12, "planned", "partial", 1, "limited", "some"),
    ("RQ2", "Partner portal", "partner_portal", "Sales", "14000.00", 12, "yes", "yes", 2, "open", "all"),
    ("RQ3", "Revenue forecasting add-on", "forecasting", "RevOps", "16000.00", 12, "planned", "partial", 1, "open", "some"),
]

LEAVER_TEAM = {"X01": "Sales", "X02": "Sales", "X03": "Marketing", "X04": "Support", "X05": "Customer Success"}
ROLE_TEAM = {"VP Sales": "Sales", "Sales Manager": "Sales", "Account Executive": "Sales", "SDR": "Sales",
             "Head of Finance": "Finance", "RevOps Lead": "RevOps", "Customer Success Manager": "Customer Success"}

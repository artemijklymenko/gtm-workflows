"""Word lists for generated people, titles, questions and industries. No real company or product names."""

FIRST_NAMES = [
    "Alex", "Sam", "Robin", "Jules", "Kai", "Noor", "Mika", "Ren", "Sasha", "Eli", "Nico", "Ari", "Luca", "Mara", "Ines", "Tove",
    "Anja", "Pavel", "Dara", "Lena", "Yara", "Teo", "Ivo", "Rosa", "Hana", "Milo", "Nina", "Otto", "Vera", "Zoe", "Bram", "Cleo",
    "Dina", "Emil", "Fenn", "Gia", "Hedi", "Ilan", "Jana", "Kirsi", "Leif", "Maren", "Nils", "Odile", "Petra", "Quin", "Rune", "Sanne",
    "Timo", "Una", "Viggo", "Wanda", "Xavi", "Yusra", "Zeno", "Alma", "Bruno", "Carin", "Dario", "Edda", "Floor", "Greta", "Hugo", "Iris",
]

TITLES_BUSINESS = [
    "Head of Operations", "Operations Director", "Dispatch Manager", "Fleet Operations Lead", "Workforce Planner", "VP Operations",
    "Planning Manager", "HR Business Partner", "Scheduling Coordinator", "Depot Manager", "Ops Mgr", "head of ops",
    "Director, Field Operations", "Finance Director", "IT Manager", "Service Delivery Manager", "Regional Manager", "COO",
    "Transport Planner", "Operations Analyst", "Customer Operations Lead", "Site Manager",
]
TITLES_HEALTHCARE = [
    "Clinical Rostering Lead", "Nurse Manager", "Compliance Manager", "Head of Workforce", "Care Operations Director", "HR Manager",
    "Rostering Coordinator", "Quality and Compliance Lead", "Practice Manager", "Operations Manager",
]
TITLES_CONSULTANT = ["Consultant", "Senior Consultant", "Independent advisor", "Freelance planner", "Partner, advisory", "Business advisor"]
TITLES_STUDENT = ["MSc student", "Student", "Graduate student", "Looking for new role", "Job seeker", "Thesis researcher", "Seeking operations roles", "Student, logistics programme"]
TITLES_COMPETITOR = ["Product Manager", "Sales Executive", "Solutions Engineer", "Marketing Manager", "Business Development", "Competitive Analyst"]
TITLES_INTERNAL = ["Account Executive", "SDR", "Marketing Manager", "Solutions Consultant", "RevOps"]
TITLES_VAGUE = ["Manager", "Owner", "Director", "Coordinator", "", "Team lead", "Analyst"]

ICP_INDUSTRIES = {
    "Logistics": ["freight forwarder", "courier operator", "warehouse operator", "last-mile carrier"],
    "Field Services": ["field maintenance contractor", "technical installer", "facilities services"],
    "Retail": ["grocery chain", "fashion retailer", "electronics retailer"],
    "Healthcare": ["private clinic group", "home care provider", "diagnostic lab group"],
}
OUTSIDE_INDUSTRIES = ["software house", "retail bank", "education provider", "manufacturer", "media agency", "public body"]
CONSULTING_INDUSTRIES = ["management consultancy", "staffing agency", "systems integrator"]
COMPETITOR_INDUSTRY = "scheduling software vendor"
COUNTRIES = ["Germany", "France", "Spain", "Netherlands", "Italy", "United Kingdom", "Sweden", "Poland", "Belgium", "Portugal", "Ireland", "Austria", "Denmark"]

TOOLS = ["spreadsheets", "legacy_scheduling_software", "competitor_tool", "in_house_tool", "none"]

# Question templates by topic. {n} is a headcount. Wording varies on purpose.
QUESTIONS = {
    "pricing": [
        "How is pricing structured for about {n} field workers?", "Is there a per-seat price for a team of {n}?",
        "What does it cost to add {n} more users?", "Do you give a discount for annual billing?", "Can you share the licence cost for {n} people?",
        "What would our budget need to be for {n} seats?",
    ],
    "overtime_and_rules": [
        "Does it flag overtime before it happens?", "How does it handle working-time rules across countries?",
        "Can it enforce rest periods between shifts?", "Does the tool warn about labour law limits when we plan?",
        "How do you cut overtime without leaving gaps in cover?",
    ],
    "compliance_and_audit": [
        "Can we export an audit trail for an inspection?", "How do you keep evidence for compliance checks?",
        "Does it record who changed a shift and when, for audit?", "Is there a report we can hand to a regulator?",
        "Which certifications does the platform hold?",
    ],
    "payroll_and_integrations": [
        "Can it export approved hours to payroll?", "Does it integrate with our HR system?", "Is there an API for our own tools?",
        "How do you connect to payroll providers?", "Can hours flow to finance without retyping?",
    ],
    "routes_and_dispatch": [
        "Does the route planning account for travel time between visits?", "Can dispatch reassign a driver from the map?",
        "How does the new route feature handle depots in several cities?", "Can it plan routes and shifts together?",
        "Does it handle drivers who start at different depots?",
    ],
    "migration_and_pilot": [
        "How long does migration from spreadsheets take?", "Can we run a pilot with one depot first?", "What does onboarding look like for {n} people?",
        "Is there a trial we can try with our own rota?", "How hard is it to switch from our current tool?",
    ],
    "mobile_and_offline": [
        "Does the mobile app work offline?", "Can staff see shifts on their phone?", "What happens on the app when there is no signal?",
    ],
    "shift_swaps_and_planning": [
        "Can staff swap shifts without a manager?", "How does it handle sickness and absence at short notice?", "Can staff set their availability?",
        "How do you plan a roster for night shifts?",
    ],
    "data_and_security": [
        "Where is our data hosted?", "Is the platform GDPR compliant?", "Can data stay in the EU?", "How is access to personal data controlled?",
    ],
    "support_issue": [
        "Our export failed last week, who should I contact?", "The mobile app is not working for two of our teams, is there a fix coming?",
        "We saw an error on the shift planner, who should I contact?", "A report is broken for our depot, can someone look?",
    ],
    "other": [
        "Will the slides be shared?", "Is there a recording?", "Do you have a partner programme?", "Do you offer internships?", "Is there a student licence?",
    ],
}
QUESTION_PREFIX = ["", "", "", "Quick question: ", "Hi, ", "One more thing: ", "Sorry if covered already, "]
QUESTION_SUFFIX = ["", "", "", " Thanks", " Thanks!", " (for our team)"]

TOPIC_WEIGHTS = {
    "logistics": {"overtime_and_rules": 3, "routes_and_dispatch": 3, "pricing": 3, "payroll_and_integrations": 2, "migration_and_pilot": 2, "mobile_and_offline": 1, "shift_swaps_and_planning": 1, "data_and_security": 1, "other": 1},
    "healthcare": {"compliance_and_audit": 4, "overtime_and_rules": 3, "shift_swaps_and_planning": 3, "pricing": 2, "payroll_and_integrations": 2, "data_and_security": 2, "migration_and_pilot": 1, "other": 1},
    "launch": {"routes_and_dispatch": 4, "pricing": 3, "migration_and_pilot": 2, "payroll_and_integrations": 2, "mobile_and_offline": 2, "data_and_security": 1, "other": 1},
}

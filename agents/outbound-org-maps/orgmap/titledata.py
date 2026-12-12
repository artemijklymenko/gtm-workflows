"""Vocabulary for the stand-in contact directory generator: archetypes of people, with the titles they type.

Each archetype has a true function and, through taxonomy.role_rule, a true role. Titles are (text, seniority, kind).
This file is used only by the generator. The pipeline never imports it.
"""

# archetype: (function, parents in order of preference, department key)
ARCHETYPES = {
    "ceo": ("general_management", (), "management"),
    "coo": ("operations", ("ceo",), "operations"),
    "vp_ops": ("operations", ("coo", "ceo"), "operations"),
    "dir_ops": ("operations", ("vp_ops", "coo", "ceo"), "operations"),
    "mgr_ops": ("operations", ("dir_ops", "vp_ops", "coo", "ceo"), "operations"),
    "user_ops": ("operations", ("mgr_ops", "dir_ops", "vp_ops", "coo", "ceo"), "operations"),
    "cfo": ("finance", ("ceo",), "finance"),
    "fin_mgr": ("finance", ("cfo", "ceo"), "finance"),
    "proc": ("procurement", ("cfo", "coo", "ceo"), "procurement"),
    "legal": ("legal", ("ceo", "cfo"), "legal"),
    "cio": ("it", ("ceo", "coo"), "it"),
    "it_staff": ("it", ("cio", "ceo"), "it"),
    "it_support": ("it", ("cio", "ceo"), "it"),
    "hr_head": ("hr", ("ceo",), "hr"),
    "hr_staff": ("hr", ("hr_head", "ceo"), "hr"),
    "commercial": ("commercial", ("ceo",), "sales"),
    "ea": ("admin_support", (), "management"),
    "office": ("admin_support", ("ceo", "coo"), "management"),
    "intern": ("operations", ("mgr_ops", "dir_ops", "coo", "ceo"), "operations"),
}

T = {}
T["ceo"] = {
    "en": [("CEO", "c_level"), ("Chief Executive Officer", "c_level"), ("Managing Director", "c_level"), ("Founder", "c_level"),
           ("Founder & CEO", "c_level"), ("Co-Founder", "c_level"), ("General Manager", "c_level"), ("MD", "c_level")],
    "de": [("Geschäftsführer", "c_level"), ("Geschäftsführer (CEO)", "c_level"), ("Inhaber", "c_level"), ("Geschäftsführender Gesellschafter", "c_level")],
    "es": [("Director General", "c_level"), ("CEO", "c_level"), ("Gerente General", "c_level"), ("Fundador", "c_level"), ("Consejero Delegado", "c_level")],
    "it": [("Amministratore Delegato", "c_level"), ("Direttore Generale", "c_level"), ("Titolare", "c_level"), ("CEO", "c_level")],
}
T["coo"] = {
    "en": [("COO", "c_level"), ("Chief Operating Officer", "c_level"), ("Chief Operations Officer", "c_level"), ("Group COO", "c_level")],
    "de": [("COO", "c_level"), ("Vorstand Operations", "c_level"), ("Chief Operating Officer", "c_level"), ("Geschäftsführer Betrieb", "c_level")],
    "es": [("Director de Operaciones (COO)", "c_level"), ("COO", "c_level"), ("Chief Operating Officer", "c_level")],
    "it": [("Direttore Operativo (COO)", "c_level"), ("COO", "c_level"), ("Chief Operating Officer", "c_level")],
}
T["vp_ops"] = {
    "en": [("VP Operations", "vp"), ("Vice President, Logistics", "vp"), ("SVP Operations & Fleet", "vp"), ("VP Field Operations", "vp"), ("Vice President Service Delivery", "vp")],
    "de": [("Bereichsleiter Operations", "vp"), ("Vice President Logistik", "vp"), ("VP Operations", "vp")],
    "es": [("Vicepresidente de Operaciones", "vp"), ("VP Operaciones", "vp"), ("Vicepresidente de Logística", "vp")],
    "it": [("Vice President Operations", "vp"), ("Vice Presidente Logistica", "vp"), ("VP Operations", "vp")],
}
T["dir_ops"] = {
    "en": [("Head of Ops", "director"), ("Head of Operations", "director"), ("Director of Operations", "director"), ("Dir. Fleet & Dispatch", "director"),
           ("Director Dispatch & Transport", "director"), ("Head of Workforce Planning", "director"), ("Head of Field Operations", "director"),
           ("Director, Service Delivery", "director"), ("Ops Director", "director"), ("Head of Logistics", "director"), ("Regional Operations Director", "director")],
    "de": [("Leiter Disposition", "director"), ("Leiter Flotte & Logistik", "director"), ("Fuhrparkleiter", "director"), ("Leiter Einsatzplanung", "director"),
           ("Bereichsleiter Betrieb", "director"), ("Head of Operations", "director"), ("Leiter Logistik", "director")],
    "es": [("Director de Operaciones", "director"), ("Director de Flota y Transporte", "director"), ("Responsable de Operaciones", "director"),
           ("Director de Logística", "director"), ("Head of Operations", "director")],
    "it": [("Responsabile Operations", "director"), ("Direttore Logistica", "director"), ("Capo Area Operativa", "director"), ("Direttore di Flotta", "director"), ("Head of Operations", "director")],
}
T["mgr_ops"] = {
    "en": [("Workforce Planning Mgr", "manager"), ("Dispatch Manager", "manager"), ("Fleet Manager", "manager"), ("Operations Manager", "manager"),
           ("Depot Manager", "manager"), ("Field Service Manager", "manager"), ("Transport Planning Lead", "manager"), ("Team Lead Dispatch", "manager"),
           ("Scheduling Manager", "manager"), ("Shift Planning Lead", "manager"), ("Site Manager", "manager"), ("Ops Mgr", "manager")],
    "de": [("Teamleiter Disposition", "manager"), ("Fuhrparkmanager", "manager"), ("Depotleiter", "manager"), ("Niederlassungsleiter", "manager"),
           ("Schichtleiter", "manager"), ("Leiter Fahrdienst", "manager"), ("Operations Manager", "manager")],
    "es": [("Responsable de Flota", "manager"), ("Jefe de Tráfico", "manager"), ("Responsable de Planificación", "manager"),
           ("Jefe de Turno", "manager"), ("Responsable de Almacén y Reparto", "manager"), ("Operations Manager", "manager")],
    "it": [("Responsabile Logistica", "manager"), ("Responsabile Pianificazione Turni", "manager"), ("Capoturno", "manager"),
           ("Responsabile Flotta", "manager"), ("Responsabile di Magazzino", "manager"), ("Operations Manager", "manager")],
}
T["user_ops"] = {
    "en": [("Dispatcher", "individual"), ("Senior Dispatcher", "individual"), ("Route Planner", "individual"), ("Workforce Planner", "individual"),
           ("Scheduler", "individual"), ("Operations Coordinator", "individual"), ("Transport Planner", "individual"), ("Field Technician", "individual"),
           ("Planning Analyst", "individual"), ("Service Coordinator", "individual")],
    "de": [("Disponent", "individual"), ("Disponentin", "individual"), ("Tourenplaner", "individual"), ("Einsatzplaner", "individual"), ("Schichtplaner", "individual")],
    "es": [("Planificador de Rutas", "individual"), ("Coordinador de Operaciones", "individual"), ("Técnico de Campo", "individual"), ("Despachador", "individual"), ("Planificadora de Turnos", "individual")],
    "it": [("Pianificatore Turni", "individual"), ("Addetto Logistica", "individual"), ("Operatore di Sala Operativa", "individual"), ("Dispatcher", "individual"), ("Tecnico di Campo", "individual")],
}
T["cfo"] = {
    "en": [("CFO", "c_level"), ("Chief Financial Officer", "c_level"), ("Finance Director", "director"), ("VP Finance", "vp"), ("Head of Finance", "director")],
    "de": [("Finanzleiter", "director"), ("Leiter Finanzen & Controlling", "director"), ("Kaufmännischer Leiter", "director"), ("CFO", "c_level")],
    "es": [("Director Financiero", "director"), ("Director Financiero (CFO)", "c_level"), ("CFO", "c_level")],
    "it": [("Direttore Finanziario", "director"), ("CFO", "c_level"), ("Direttore Amministrativo", "director")],
}
T["fin_mgr"] = {
    "en": [("Finance Manager", "manager"), ("Financial Controller", "manager"), ("Accounts Payable Lead", "manager"), ("FP&A Analyst", "individual")],
    "de": [("Buchhalter", "individual"), ("Controller", "manager"), ("Leiter Buchhaltung", "manager")],
    "es": [("Responsable de Contabilidad", "manager"), ("Controller Financiero", "manager"), ("Contable", "individual")],
    "it": [("Responsabile Contabilità", "manager"), ("Controller", "manager"), ("Addetto Contabilità", "individual")],
}
T["proc"] = {
    "en": [("Procurement Lead", "manager"), ("Head of Procurement", "director"), ("Purchasing Manager", "manager"), ("Strategic Sourcing Manager", "manager"),
           ("Fleet Procurement Manager", "manager"), ("Category Buyer", "individual")],
    "de": [("Einkaufsleiter", "director"), ("Leiter Einkauf", "director"), ("Strategischer Einkäufer", "individual")],
    "es": [("Responsable de Compras", "manager"), ("Director de Compras", "director"), ("Comprador", "individual")],
    "it": [("Responsabile Acquisti", "manager"), ("Direttore Acquisti", "director"), ("Buyer", "individual")],
}
T["legal"] = {
    "en": [("Legal Counsel", "manager"), ("General Counsel", "director"), ("Head of Legal & Compliance", "director"), ("Contracts Manager", "manager")],
    "de": [("Syndikusrechtsanwalt", "manager"), ("Leiter Recht", "director"), ("Compliance Manager", "manager")],
    "es": [("Asesor Jurídico", "manager"), ("Director Jurídico", "director"), ("Responsable de Cumplimiento", "manager")],
    "it": [("Responsabile Affari Legali", "manager"), ("Jurista d'Impresa", "manager"), ("Direttore Legale", "director")],
}
T["cio"] = {
    "en": [("CIO", "c_level"), ("CTO", "c_level"), ("Head of IT", "director"), ("IT Director", "director"), ("Director of Technology", "director")],
    "de": [("IT-Leiter", "director"), ("Leiter IT", "director"), ("CIO", "c_level")],
    "es": [("Director de Sistemas", "director"), ("Responsable de TI", "director"), ("CIO", "c_level")],
    "it": [("Responsabile IT", "director"), ("Direttore Sistemi Informativi", "director"), ("CIO", "c_level")],
}
T["it_staff"] = {
    "en": [("IT Security", "individual"), ("Systems Architect", "individual"), ("Integration Engineer", "individual"), ("IT Operations Manager", "manager"),
           ("Data & Systems Analyst", "individual"), ("Information Security Officer", "individual")],
    "de": [("IT-Sicherheitsbeauftragter", "individual"), ("Systemadministrator", "individual"), ("Applikationsmanager", "manager")],
    "es": [("Administrador de Sistemas", "individual"), ("Responsable de Seguridad Informática", "manager"), ("Arquitecto de Soluciones", "individual")],
    "it": [("Responsabile Sicurezza Informatica", "manager"), ("Amministratore di Sistema", "individual"), ("Analista Sistemi", "individual")],
}
T["it_support"] = {
    "en": [("IT Support", "individual"), ("Helpdesk Agent", "individual"), ("Service Desk Analyst", "individual")],
    "de": [("IT-Support", "individual"), ("Helpdesk Mitarbeiter", "individual")],
    "es": [("Soporte Técnico IT", "individual"), ("Técnico de Helpdesk", "individual")],
    "it": [("Supporto IT", "individual"), ("Addetto Helpdesk", "individual")],
}
T["hr_head"] = {
    "en": [("VP People", "vp"), ("Head of People Operations", "director"), ("HR Director", "director"), ("Chief People Officer", "c_level")],
    "de": [("Personalleiter", "director"), ("Leiter Personal", "director"), ("HR Director", "director")],
    "es": [("Directora de Recursos Humanos", "director"), ("Director de RRHH", "director")],
    "it": [("Responsabile Risorse Umane", "director"), ("Direttore HR", "director")],
}
T["hr_staff"] = {
    "en": [("HR Business Partner", "individual"), ("Recruiter", "individual"), ("Talent Acquisition Specialist", "individual"), ("People Operations Coordinator", "individual")],
    "de": [("Personalsachbearbeiter", "individual"), ("Recruiter", "individual")],
    "es": [("Técnico de RRHH", "individual"), ("Responsable de Selección", "manager")],
    "it": [("HR Specialist", "individual"), ("Addetto Selezione del Personale", "individual")],
}
T["commercial"] = {
    "en": [("Sales Director", "director"), ("Account Manager", "manager"), ("Marketing Manager", "manager"), ("Customer Service Lead", "manager"),
           ("Key Account Manager", "manager"), ("Business Development Manager", "manager"), ("Sales Operations Manager", "manager"), ("Revenue Operations Lead", "manager")],
    "de": [("Vertriebsleiter", "director"), ("Key Account Manager", "manager"), ("Kundenservice Teamleiter", "manager")],
    "es": [("Director Comercial", "director"), ("Responsable de Marketing", "manager"), ("Atención al Cliente", "individual")],
    "it": [("Responsabile Vendite", "manager"), ("Direttore Commerciale", "director"), ("Customer Care Specialist", "individual")],
}
T["ea"] = {
    "en": [("EA to COO", "individual"), ("Executive Assistant to CEO", "individual"), ("PA to the Managing Director", "individual"), ("Assistant to COO", "individual"),
           ("Executive Assistant", "individual"), ("EA to CFO", "individual")],
    "de": [("Vorstandsassistentin", "individual"), ("Assistenz der Geschäftsführung", "individual"), ("Sekretariat Geschäftsleitung", "individual")],
    "es": [("Asistente de Dirección", "individual"), ("Asistente del Director General", "individual"), ("Secretaria de Dirección", "individual")],
    "it": [("Assistente di Direzione", "individual"), ("Segreteria di Direzione", "individual"), ("Assistente del CEO", "individual")],
}
T["office"] = {
    "en": [("Office Manager", "manager"), ("Receptionist", "individual")],
    "de": [("Empfang", "individual"), ("Office Manager", "manager")],
    "es": [("Recepcionista", "individual"), ("Responsable de Oficina", "manager")],
    "it": [("Receptionist", "individual"), ("Addetta alla Reception", "individual")],
}
T["intern"] = {
    "en": [("Intern", "junior"), ("Operations Intern", "junior"), ("Graduate Trainee", "junior")],
    "de": [("Praktikant", "junior"), ("Werkstudent Logistik", "junior")],
    "es": [("Becario", "junior"), ("Becaria de Operaciones", "junior")],
    "it": [("Stagista", "junior"), ("Stagista Logistica", "junior")],
}
# Vague titles and inflated titles replace the typed title of someone whose real job is an underlying archetype.
VAGUE = {"en": ["Manager", "Consultant", "Coordinator", "Specialist", "Associate", "Analyst"],
         "de": ["Manager", "Mitarbeiter", "Referent"], "es": ["Responsable", "Consultor", "Técnico"], "it": ["Responsabile", "Consulente", "Addetto"]}
INFLATED = {"mgr_ops": ["Chief Dispatch Officer", "Senior Vice President Fleet Excellence", "Head of Everything Logistics", "Director of Dispatch Excellence"],
            "commercial": ["Director of Customer Delight", "VP Growth & Partnerships"],
            "user_ops": ["Head of Route Optimisation", "Chief Planning Officer"],
            "hr_staff": ["Chief Happiness Officer"]}

DEPARTMENTS = {
    "operations": {"en": ["Operations", "Fleet", "Dispatch", "Logistics", "Field Service"], "de": ["Betrieb", "Disposition", "Logistik"],
                   "es": ["Operaciones", "Flota", "Logística"], "it": ["Operazioni", "Logistica", "Flotta"]},
    "management": {"en": ["Management", "Executive Office"], "de": ["Geschäftsleitung"], "es": ["Dirección"], "it": ["Direzione"]},
    "finance": {"en": ["Finance"], "de": ["Finanzen"], "es": ["Finanzas"], "it": ["Finanza"]},
    "procurement": {"en": ["Procurement", "Purchasing"], "de": ["Einkauf"], "es": ["Compras"], "it": ["Acquisti"]},
    "legal": {"en": ["Legal"], "de": ["Recht"], "es": ["Jurídico"], "it": ["Legale"]},
    "it": {"en": ["IT"], "de": ["IT"], "es": ["Sistemas"], "it": ["IT"]},
    "hr": {"en": ["People", "HR"], "de": ["Personal"], "es": ["RRHH"], "it": ["Risorse Umane"]},
    "sales": {"en": ["Sales", "Marketing", "Customer Service"], "de": ["Vertrieb"], "es": ["Comercial"], "it": ["Vendite"]},
}

FIRST_NAMES = ["Marta", "Jonas", "Lena", "Pavel", "Sofia", "Tomás", "Ines", "Karl", "Elena", "Marco", "Anja", "Luca", "Petra", "Nils", "Clara",
               "Dario", "Hanna", "Joao", "Mira", "Stefan", "Irene", "Felix", "Greta", "Pablo", "Sanna", "Bruno", "Nora", "Viktor", "Alba", "Emil"]
CITIES = {
    "Germany": ["Hamburg", "Munich", "Cologne", "Leipzig"], "Austria": ["Vienna", "Graz"], "Spain": ["Madrid", "Valencia", "Zaragoza", "Bilbao"],
    "Italy": ["Milan", "Turin", "Bologna", "Verona"], "France": ["Lyon", "Lille", "Toulouse"], "Netherlands": ["Rotterdam", "Utrecht", "Eindhoven"],
    "United Kingdom": ["Leeds", "Birmingham", "Bristol"], "Sweden": ["Gothenburg", "Malmö"], "Portugal": ["Porto", "Lisbon"],
    "Poland": ["Wroclaw", "Poznan"], "Belgium": ["Antwerp", "Ghent"], "Ireland": ["Cork", "Dublin"], "Denmark": ["Aarhus", "Odense"],
}
LANGUAGE_BY_COUNTRY = {"Germany": "de", "Austria": "de", "Spain": "es", "Italy": "it"}

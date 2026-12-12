from orgmap.common import load_config

CFG = load_config()


def P(cid, title, function, seniority, role, reports_to="", name="Ana B."):
    return {"contact_id": cid, "name": name, "title": title, "department": "", "reports_to": reports_to,
            "cls": {"function": function, "seniority": seniority, "role": role, "confidence": 0.9, "status": "ok"}}


def acct(segment="LOG_MM", aid="A0001"):
    return {"account_id": aid, "name": "Test Account", "segment_id": segment, "country": "Spain", "employees": "500", "owner_ae_id": "R04"}


def standard():
    return [P("K1", "CEO", "general_management", "c_level", "executive_sponsor"),
            P("K2", "COO", "operations", "c_level", "executive_sponsor"),
            P("K3", "Head of Ops", "operations", "director", "problem_owner"),
            P("K4", "Dispatch Manager", "operations", "manager", "problem_owner"),
            P("K5", "Dispatcher", "operations", "individual", "user"),
            P("K6", "CFO", "finance", "c_level", "budget_owner"),
            P("K7", "Head of IT", "it", "director", "technical_evaluator"),
            P("K8", "Procurement Lead", "procurement", "manager", "procurement_legal")]

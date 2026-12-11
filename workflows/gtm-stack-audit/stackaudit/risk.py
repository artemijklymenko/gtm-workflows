"""Data-flow risks: personal data that never reaches the CRM, CRM writers without an owner, tools nobody administers."""

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


def data_flow_risks(data, cfg):
    rows = []
    for tid in sorted(data.tools):
        t = data.tools[tid]
        name = t["name"]
        if t["personal"] and t["creates_records"] and t["crm_link"] in ("none", "reads"):
            sev = "high" if t["crm_link"] == "none" else "medium"
            link = "has no link to the CRM" if t["crm_link"] == "none" else "reads the CRM but does not write back"
            rows.append((tid, name, "personal_data_not_in_crm", sev, f"Stores personal data in records it creates and {link}",
                         "Write the records back to the CRM, or hold them in the CRM instead"))
        if t["crm_link"] in ("writes", "both") and not t["owner_team"]:
            rows.append((tid, name, "crm_writer_no_owner", "medium", "Writes to the CRM and no team owns the tool", "Name an owner team and a budget holder"))
        adm = t["admin_user"]
        sev_admin = "high" if t["personal"] else "medium"
        if not adm:
            rows.append((tid, name, "no_administrator", sev_admin, "Nobody administers the tool", "Name an administrator and review who has access"))
        elif adm not in data.users:
            rows.append((tid, name, "no_administrator", sev_admin, f"Administrator {adm} is not in the user list", "Name a current administrator"))
        elif data.users[adm]["status"] == "left" and data.users[adm]["left_date"] <= cfg["as_of"]:
            rows.append((tid, name, "administrator_left", sev_admin, f"Administrator {adm} left on {data.users[adm]['left_date']}", "Hand the admin role to a current employee"))
    rows.sort(key=lambda r: (SEVERITY_ORDER[r[3]], r[2], r[0]))
    return rows

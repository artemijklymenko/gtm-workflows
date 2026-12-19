"""Coverage check: which roles of the committee a deal of this size needs are found, missing or covered by a substitute."""
from .taxonomy import RELEVANT_ROLES


def coverage(account, amap, cfg):
    seg = account["segment_id"]
    spec = cfg["committees"].get(seg, cfg["committees"]["LOG_MM"])
    by_role = {}
    for cid, p in sorted(amap["nodes"].items()):
        by_role.setdefault(p["cls"]["role"], []).append(cid)
    found, missing, substituted = [], [], {}
    for role in spec["needs"]:
        if by_role.get(role):
            found.append(role)
            continue
        sub = next((s for s in spec.get("substitutes", {}).get(role, []) if by_role.get(s)), None)
        if sub:
            substituted[role] = sub
        else:
            missing.append(role)
    relevant = [c for r in RELEVANT_ROLES for c in by_role.get(r, [])]
    threads = len({amap["nodes"][c]["cls"]["function"] for c in relevant})
    unclear = by_role.get("unclear", [])
    return {"account_id": account["account_id"], "segment_id": seg, "needs": list(spec["needs"]), "found": found, "missing": missing,
            "substituted": substituted, "full": not missing and not substituted, "covered": not missing, "contacts": len(amap["nodes"]),
            "relevant_contacts": len(relevant), "unclear_contacts": len(unclear), "threads": threads, "single_threaded": threads < 2,
            "assistants": len(by_role.get("executive_assistant", [])), "roles": {r: len(v) for r, v in sorted(by_role.items())}}

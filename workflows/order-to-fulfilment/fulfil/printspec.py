"""Per-badge print data and the batch file rows. One row per badge, with a preview line."""
import hashlib
import json

TEMPLATES = {"BADGE-STD": "STD-86x54", "BADGE-PLUS": "PLUS-86x54-LANYARD"}
COLUMNS = ["batch_day", "key", "row_type", "order_id", "line_no", "sku", "qty", "badge_no", "template", "name_line", "role_line", "staff_no", "photo_ref",
           "ship_company", "ship_line1", "ship_city", "ship_postcode", "ship_country", "customs_value_eur", "tariff_code", "preview"]


def line_key(order_id, line_no, rev):
    return f"{order_id}:{line_no}:r{rev}"


def build_payload(order_id, doc, line, rev, cfg):
    """Everything the vendor needs for one line. Raises ValueError on data that cannot be printed."""
    ship = doc["ship_to"]
    kind = cfg["catalogue"][line["sku"]]["kind"]
    base = {"key": line_key(order_id, line["line_no"], rev), "order_id": order_id, "line_no": line["line_no"], "sku": line["sku"], "qty": line["qty"], "kind": kind,
            "ship_to": {k: ship.get(k, "") for k in ("company", "line1", "city", "postcode", "country")},
            "customs": doc.get("customs") if ship.get("country") not in cfg["validation"]["eu_countries"] else None,
            "badges": []}
    if kind == "badge":
        t = TEMPLATES[line["sku"]]
        for i, r in enumerate(line["personalisation"], 1):
            b = {"badge_no": i, "template": t, "name_line": r["name"], "role_line": r["role_line"], "staff_no": r["staff_no"], "photo_ref": r["photo_ref"]}
            b["preview"] = f"{order_id} L{line['line_no']} badge {i}/{line['qty']}: {b['name_line']} | {b['role_line']} | no. {b['staff_no']} | {b['photo_ref']} | {t}"
            base["badges"].append(b)
    return base


def payload_hash(payload):
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def rows_for(payload, batch_day):
    s, c = payload["ship_to"], payload.get("customs") or {}
    head = {"batch_day": batch_day, "key": payload["key"], "row_type": "LINE", "order_id": payload["order_id"], "line_no": payload["line_no"], "sku": payload["sku"], "qty": payload["qty"],
            "ship_company": s["company"], "ship_line1": s["line1"], "ship_city": s["city"], "ship_postcode": s["postcode"], "ship_country": s["country"],
            "customs_value_eur": c.get("declared_value_eur", ""), "tariff_code": c.get("tariff_code", "")}
    rows = [head]
    for b in payload["badges"]:
        rows.append({"batch_day": batch_day, "key": payload["key"], "row_type": "BADGE", "order_id": payload["order_id"], "line_no": payload["line_no"], "sku": payload["sku"], "qty": payload["qty"],
                     "badge_no": b["badge_no"], "template": b["template"], "name_line": b["name_line"], "role_line": b["role_line"], "staff_no": b["staff_no"], "photo_ref": b["photo_ref"], "preview": b["preview"]})
    return rows

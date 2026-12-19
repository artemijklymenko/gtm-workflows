"""Safe automatic fixes and the validation rule catalogue. Pure functions: no database, no clock."""
import copy
import re
from dataclasses import dataclass, field


@dataclass
class Failure:
    code: str
    subject: str
    params: dict = field(default_factory=dict)
    detail: str = ""


# ---------------------------------------------------------------- safe fixes
def _walk_strings(node, path=()):
    if isinstance(node, dict):
        for k in sorted(node):
            yield from _walk_strings(node[k], path + (k,))
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _walk_strings(v, path + (i,))
    elif isinstance(node, str):
        yield path, node


def _set(node, path, value):
    for p in path[:-1]:
        node = node[p]
    node[path[-1]] = value


def title_case_name(name, particles):
    words = []
    for i, w in enumerate(name.split()):
        low = w.lower()
        if i > 0 and low in particles:
            words.append(low)
        else:
            words.append("-".join(part.capitalize() for part in low.split("-")))
    return " ".join(words)


def name_case_is_safe(name):
    """Upper or lower case only, and nothing a plain capitalise would mangle."""
    if not (name.isupper() or name.islower()):
        return False
    if "'" in name or "’" in name or any(c.isdigit() for c in name):
        return False
    for w in re.split(r"[\s-]+", name.lower()):
        if w.startswith(("mc", "mac")):
            return False
    return True


def apply_fixes(doc, cfg):
    """Returns (new_doc, fixes). Each fix: rule, field, before, after, applied (1 or 0 for a skipped fix)."""
    v = cfg["validation"]
    enabled = set(v["fixes"])
    doc = copy.deepcopy(doc)
    fixes = []
    aliases = v["country_aliases"]
    canon = {c.lower(): c for c in v["ship_countries"]}
    if "trim_whitespace" in enabled:
        for path, s in list(_walk_strings(doc)):
            if s != s.strip():
                _set(doc, path, s.strip())
                fixes.append({"rule": "trim_whitespace", "field": ".".join(map(str, path)), "before": s, "after": s.strip(), "applied": 1})
    if "normalise_country" in enabled and isinstance(doc.get("ship_to"), dict) and isinstance(doc["ship_to"].get("country"), str):
        c = doc["ship_to"]["country"]
        key = c.strip().lower()
        new = canon.get(key) or aliases.get(key)
        if new and new != c:
            doc["ship_to"]["country"] = new
            fixes.append({"rule": "normalise_country", "field": "ship_to.country", "before": c, "after": new, "applied": 1})
    if "upper_postcode" in enabled and isinstance(doc.get("ship_to"), dict) and isinstance(doc["ship_to"].get("postcode"), str):
        p = doc["ship_to"]["postcode"]
        if p != p.upper():
            doc["ship_to"]["postcode"] = p.upper()
            fixes.append({"rule": "upper_postcode", "field": "ship_to.postcode", "before": p, "after": p.upper(), "applied": 1})
    if "title_case_name" in enabled:
        for li, line in enumerate(doc.get("lines") or []):
            rows = line.get("personalisation") if isinstance(line, dict) else None
            if not isinstance(rows, list):
                continue
            for ri, row in enumerate(rows):
                if not isinstance(row, dict) or not isinstance(row.get("name"), str):
                    continue
                n = row["name"]
                if n and (n.isupper() or n.islower()):
                    fld = f"lines.{li}.personalisation.{ri}.name"
                    if name_case_is_safe(n):
                        new = title_case_name(n, set(v["name_particles"]))
                        row["name"] = new
                        fixes.append({"rule": "title_case_name", "field": fld, "before": n, "after": new, "applied": 1})
                    else:
                        fixes.append({"rule": "title_case_name", "field": fld, "before": n, "after": n, "applied": 0})
    return doc, fixes


# ---------------------------------------------------------------- validation
def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def propose_name(name, limit):
    parts = name.split()
    if len(parts) >= 2:
        short = f"{parts[0]} {parts[-1][0]}."
        if len(short) <= limit:
            longest = f"{parts[0]} {parts[-1]}"
            return longest if len(longest) <= limit else short
    return name[: limit - 1].rstrip() + "."


def validate(doc, cfg, payments=(), available=None, known_accounts=None, stock_override=False):
    """Returns a list of Failure. `available(sku)` gives stock left for a terminal SKU."""
    v = cfg["validation"]
    cat = cfg["catalogue"]
    out = []
    ship = doc.get("ship_to")
    if not isinstance(ship, dict):
        return [Failure("VALIDATION_ERROR", "order", {"why": "no ship_to block"}, "no ship_to block")]
    country = str(ship.get("country") or "").strip()
    post = str(ship.get("postcode") or "").strip()
    if post.lower() in v["postcode_placeholders"]:
        out.append(Failure("ADDR_POSTCODE_MISSING", "address", {"country": country or "the destination"}, repr(ship.get("postcode"))))
    elif country in v.get("postcode_formats", {}) and not re.match(v["postcode_formats"][country]["pattern"], post):
        out.append(Failure("ADDR_POSTCODE_FORMAT", "address", {"country": country, "value": post, "example": v["postcode_formats"][country]["example"]}, repr(ship.get("postcode"))))
    if country not in v["ship_countries"]:
        out.append(Failure("COUNTRY_NOT_SHIPPED", "address", {"country": country or "(blank)"}, country))
    elif country not in v["eu_countries"]:
        c = doc.get("customs") if isinstance(doc.get("customs"), dict) else {}
        missing = [f for f in v["customs_fields"] if c.get(f) in (None, "") or (isinstance(c.get(f), str) and not c.get(f).strip())]
        if missing:
            out.append(Failure("CUSTOMS_MISSING", "customs", {"country": country, "missing": ", ".join(missing)}, "missing " + ", ".join(missing)))
    lines = doc.get("lines")
    if not isinstance(lines, list) or not lines:
        out.append(Failure("VALIDATION_ERROR", "order", {"why": "no lines"}, "no lines"))
        lines = []
    for line in lines:
        if not isinstance(line, dict):
            out.append(Failure("VALIDATION_ERROR", "order", {"why": "a line is not an object"}, "line not an object"))
            continue
        ln = line.get("line_no")
        sub = f"L{ln}"
        sku, qty = line.get("sku"), line.get("qty")
        if sku not in cat:
            out.append(Failure("VALIDATION_ERROR", sub, {"why": f"unknown product {sku!r}"}, f"unknown sku {sku!r}"))
            continue
        if not _is_int(qty) or not (v["qty_min"] <= qty <= v["qty_max"]):
            out.append(Failure("QTY_OUT_OF_RANGE", sub, {"line_no": ln, "qty": qty, "min": v["qty_min"], "max": v["qty_max"]}, repr(qty)))
            continue
        if cat[sku]["kind"] == "terminal":
            if available is not None and not stock_override:
                have = available(sku)
                if have < qty:
                    out.append(Failure("OUT_OF_STOCK", sub, {"sku": sku, "qty": qty, "available": max(have, 0)}, f"{sku} x{qty}, {max(have, 0)} available"))
            continue
        rows = line.get("personalisation")
        if not isinstance(rows, list) or any(not isinstance(r, dict) for r in rows):
            out.append(Failure("VALIDATION_ERROR", sub, {"why": "personalisation is not a list of rows"}, "bad personalisation"))
            continue
        if len(rows) != qty:
            out.append(Failure("PERSONALISATION_COUNT", sub, {"line_no": ln, "qty": qty, "rows": len(rows)}, f"qty {qty}, rows {len(rows)}"))
        long_rows, photo_rows, fmt_rows, blank_rows = [], [], [], []
        seen = {}
        for i, r in enumerate(rows, 1):
            name = str(r.get("name") or "").strip()
            role = str(r.get("role_line") or "").strip()
            no = str(r.get("staff_no") if r.get("staff_no") is not None else "").strip()
            ph = str(r.get("photo_ref") or "").strip()
            if not name or not role:
                blank_rows.append(i)
            if len(name) > v["name_max_chars"]:
                long_rows.append((i, len(name), v["name_max_chars"], propose_name(name, v["name_max_chars"])))
            elif len(role) > v["role_max_chars"]:
                long_rows.append((i, len(role), v["role_max_chars"], propose_name(role, v["role_max_chars"])))
            if ph.lower() in v["photo_ref_placeholders"]:
                photo_rows.append(i)
            if not re.match(v["staff_no_pattern"], no):
                fmt_rows.append((i, no))
            else:
                seen.setdefault(no.lower(), []).append(i)
        if blank_rows:
            out.append(Failure("VALIDATION_ERROR", f"{sub}.blank", {"why": f"line {ln} rows {blank_rows} have no name or role line"}, "blank name or role"))
        if long_rows:
            i, n, m, prop = long_rows[0]
            out.append(Failure("NAME_TOO_LONG", sub, {"n": n, "max": m, "proposal": prop}, f"line {ln} row {i}" + (f" and {len(long_rows) - 1} more" if len(long_rows) > 1 else "")))
        if photo_rows:
            out.append(Failure("PHOTO_REF_MISSING", sub, {"line_no": ln, "badge_no": photo_rows[0]}, f"line {ln} rows {photo_rows}"))
        if fmt_rows:
            out.append(Failure("STAFF_NO_FORMAT", sub, {"value": fmt_rows[0][1], "line_no": ln}, f"line {ln} row {fmt_rows[0][0]}"))
        for no, idx in sorted(seen.items()):
            if len(idx) > 1:
                out.append(Failure("DUPLICATE_STAFF_NO", f"{sub}.{no}", {"value": no, "n": len(idx), "line_no": ln}, f"line {ln} rows {idx}"))
    # payments
    total = doc.get("total_eur")
    tol = v["amount_tolerance_eur"]
    if payments and isinstance(total, (int, float)):
        amounts = [float(p["amount_eur"]) for p in payments]
        paid = sum(amounts)
        if len(payments) >= 2 and sum(amounts[1:]) >= total - tol and abs(amounts[0] - total) <= tol:
            out.append(Failure("DOUBLE_PAYMENT", "payment", {"first": payments[0]["payment_id"], "second": payments[1]["payment_id"]}, f"{len(payments)} captures"))
        elif abs(paid - total) > tol:
            out.append(Failure("PAYMENT_AMOUNT_MISMATCH", "payment", {"paid": paid, "total": float(total)}, f"paid {paid:.2f}, total {float(total):.2f}"))
    if known_accounts is not None and doc.get("customer_ref") and doc["customer_ref"] not in known_accounts:
        out.append(Failure("ACCOUNT_NOT_FOUND", "account", {"ref": doc["customer_ref"]}, str(doc["customer_ref"])))
    return sorted(out, key=lambda f: (f.code, f.subject))

"""Reference tables that come straight from company.yaml: reps, segments, products."""

REP_COLUMNS = ["rep_id", "name", "role", "manager_id", "start_date", "segments_covered", "annual_quota_eur"]
SEGMENT_COLUMNS = ["segment_id", "name", "vertical", "size_band", "min_employees", "max_employees"]
PRODUCT_COLUMNS = ["product_id", "name", "kind", "unit", "list_price", "tier", "currency"]


def build_reps(company):
    rows = []
    for person in company["team"]:
        rows.append({
            "rep_id": person["id"],
            "name": person["name"],
            "role": person["role"],
            "manager_id": person["manager_id"],
            "start_date": person["start_date"],
            "segments_covered": ";".join(person.get("segments", [])),
            "annual_quota_eur": person.get("quota_eur"),
        })
    return rows


def build_segments(company):
    bands = company["size_bands"]
    rows = []
    for seg in company["segments"]:
        band = bands[seg["size_band"]]
        rows.append({
            "segment_id": seg["id"],
            "name": seg["name"],
            "vertical": seg["vertical"],
            "size_band": seg["size_band"],
            "min_employees": band["min_employees"],
            "max_employees": band["max_employees"],
        })
    return rows


def build_products(company):
    currency = company["company"]["currency"]
    return [{
        "product_id": p["id"], "name": p["name"], "kind": p["kind"], "unit": p["unit"],
        "list_price": p["list_price"], "tier": p["tier"], "currency": currency,
    } for p in company["products"]]


def aes(company):
    """The account executives, as a list of team entries."""
    return [p for p in company["team"] if p["role"] == "Account Executive"]


def covering_aes(company):
    """segment id -> list of AE ids that cover it."""
    mapping = {seg["id"]: [] for seg in company["segments"]}
    for ae in aes(company):
        for seg_id in ae["segments"]:
            mapping[seg_id].append(ae["id"])
    return mapping


def segment_lookup(company):
    return {seg["id"]: seg for seg in company["segments"]}


def product_lookup(company):
    return {p["name"]: p for p in company["products"]}

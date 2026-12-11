"""Remove everything this project created in the sandbox. NOT run as part of the build.

It touches only objects it can prove are ours:
- properties whose internal name starts with nb_ and that sit in the nb_approval group
- quotes, line items, deals, companies and products whose name starts with "NB-TEST"
- the nb_approval property group itself

Default is a dry run that only lists what it would remove. Pass --really to delete.
It is not listed in run.py on purpose: someone must run it by hand, on purpose.

    python workflows/quote-approval-routing/hubspot/teardown.py            # dry run
    python workflows/quote-approval-routing/hubspot/teardown.py --really   # delete
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from client import run_main  # noqa: E402
from render_formulas import GROUP  # noqa: E402

PREFIX = "NB-TEST"
NAME_PROPERTY = {"quotes": "hs_title", "line_items": "name", "deals": "dealname", "companies": "name", "products": "name"}


def our_properties(client, object_type):
    """Names of nb_ properties in our group on one object type."""
    reply = client.get(f"/crm/v3/properties/{object_type}")
    return [p["name"] for p in reply["results"] if p["name"].startswith("nb_") and p.get("groupName") == GROUP]


def our_records(client, object_type):
    """IDs of records whose name starts with NB-TEST."""
    ids, after = [], None
    while True:
        body = {"filterGroups": [{"filters": [{"propertyName": NAME_PROPERTY[object_type], "operator": "CONTAINS_TOKEN",
                                               "value": f"{PREFIX}*"}]}],
                "properties": [NAME_PROPERTY[object_type]], "limit": 100}
        if after:
            body["after"] = after
        reply = client.post(f"/crm/v3/objects/{object_type}/search", body)
        ids += [r["id"] for r in reply["results"]
                if str(r["properties"].get(NAME_PROPERTY[object_type], "")).startswith(PREFIX)]
        after = reply.get("paging", {}).get("next", {}).get("after")
        if not after:
            return ids


def teardown(client):
    really = "--really" in sys.argv
    print("DELETING" if really else "DRY RUN (nothing is deleted; pass --really to delete)")
    for object_type in NAME_PROPERTY:
        for record_id in our_records(client, object_type):
            print(f"record {object_type} {record_id}")
            if really:
                client.request("DELETE", f"/crm/v3/objects/{object_type}/{record_id}")
    for object_type in ("quotes", "line_items"):
        for name in our_properties(client, object_type):
            print(f"property {object_type}.{name}")
            if really:
                client.request("DELETE", f"/crm/v3/properties/{object_type}/{name}")
    for object_type in ("quotes", "line_items"):
        print(f"property group {object_type}.{GROUP}")
        if really:
            client.request("DELETE", f"/crm/v3/properties/{object_type}/groups/{GROUP}", ok_statuses=(404,))


if __name__ == "__main__":
    run_main(teardown)

"""Convert between the engine's quote shape and HubSpot's raw property values.

Two directions:
- `quote_to_hubspot` turns an engine-format quote (the JSON examples) into the property
  values to write to a HubSpot quote and its line items.
- `hubspot_to_quote` rebuilds an engine-format quote from the raw values read back from
  HubSpot (all strings). The compare step uses this, so the engine sees exactly what
  HubSpot holds.

Property names come from render_formulas.py, so there is one place to change them.
"""

from decimal import Decimal, InvalidOperation

from render_formulas import LINE_INPUTS, QUOTE_INPUTS


def text(value):
    """HubSpot property values are strings. Numbers are written without float noise."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def quote_to_hubspot(quote):
    """Return (quote properties, [line properties]) ready to write. Missing values are left out."""
    quote_props = {"hs_title": f"NB-TEST {quote.get('name') or quote.get('quote_id')}"}
    for key, spec in QUOTE_INPUTS.items():
        if quote.get(key) is not None:
            quote_props[spec["name"]] = text(quote[key])
    lines = []
    for line in quote.get("line_items", []):
        props = {"name": f"NB-TEST {line.get('name')}"}
        for key, spec in LINE_INPUTS.items():
            if line.get(key) is not None:
                props[spec["name"]] = text(line[key])
        lines.append(props)
    return quote_props, lines


def parse_number(raw):
    """'12' becomes 12, '7.5' becomes 7.5, blank becomes None. Whole numbers stay whole."""
    if raw is None or str(raw).strip() == "":
        return None
    try:
        value = Decimal(str(raw))
    except InvalidOperation:
        return str(raw)           # keep the text; the engine sends unreadable values to deal desk
    return int(value) if value == value.to_integral_value() else float(value)


def hubspot_to_quote(quote_props, line_props_list):
    """Build the engine's input from raw HubSpot values (strings)."""
    quote = {"quote_id": quote_props.get("hs_title"), "line_items": []}
    for key, spec in QUOTE_INPUTS.items():
        raw = quote_props.get(spec["name"])
        if raw not in (None, ""):
            quote[key] = raw if key == "currency" else parse_number(raw)
    for raw_line in line_props_list:
        line = {"name": raw_line.get("name")}
        for key, spec in LINE_INPUTS.items():
            raw = raw_line.get(spec["name"])
            if raw in (None, ""):
                continue
            if key in ("kind", "billing_frequency"):
                line[key] = raw
            elif key == "auto_renew":
                line[key] = str(raw).lower() == "true"
            else:
                line[key] = parse_number(raw)
        quote["line_items"].append(line)
    return quote


def typed_values(raw_props):
    """Raw strings to the typed values the simulator expects: numbers become Decimal, 'true' stays text."""
    typed = {}
    for name, raw in raw_props.items():
        if raw in (None, ""):
            typed[name] = None
            continue
        try:
            typed[name] = Decimal(str(raw))
        except InvalidOperation:
            typed[name] = {"true": True, "false": False}.get(str(raw).lower(), str(raw))
    return typed

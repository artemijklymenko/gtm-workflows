"""Which changes the build writes by itself and which wait for the deal owner. All of it comes from config.yaml."""
from .dates import quarter
from .validate import parse_date

ACTIONS = {"next_step": "crm_set_next_step", "stakeholder": "crm_add_stakeholder", "risk": "crm_add_risk", "competitor": "crm_set_competitor",
           "close_date": "crm_update_close_date", "amount": "crm_update_amount", "seats": "crm_update_seats", "meeting_log": "crm_log_meeting",
           "stage": "crm_update_stage", "forecast_category": "crm_update_forecast_category"}
REVIEW_SUFFIX = "_review"


def base_route(field, cfg):
    spec = cfg["policy"]["fields"].get(field)
    if spec is None:
        return "approval"                        # an unknown field is never auto-applied
    return spec["route"]


def decide(field, basis, note_flagged, cfg):
    """(route, reason). route is 'auto' or 'approval'."""
    route = base_route(field, cfg)
    if route == "approval":
        return "approval", f"{field} moves the forecast or the price"
    if basis == "implied" and cfg["policy"]["implied_needs_approval"]:
        return "approval", "the note only implies it"
    if note_flagged and cfg["policy"]["flagged_note_needs_approval"]:
        return "approval", "the note contains instruction-like text"
    return "auto", "low risk, stated, reversible"


def action_name_for(field, route, cfg):
    name = ACTIONS[field]
    return name + REVIEW_SUFFIX if route == "approval" and base_route(field, cfg) == "auto" else name


def auto_actions(cfg):
    return sorted(ACTIONS[f] for f, s in cfg["policy"]["fields"].items() if s["route"] == "auto" and f in ACTIONS)


def leaves_quarter(old_close, new_close, meeting):
    """True when the close date sits in the meeting's quarter now and the new date is in a later quarter."""
    old, new = parse_date(old_close), parse_date(new_close)
    return bool(old and new and quarter(old) == quarter(meeting) and quarter(new) > quarter(meeting))

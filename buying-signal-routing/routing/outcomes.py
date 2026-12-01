"""Stage 8: outcome states, and a simulated rep response model.

The simulation exists only to exercise the states. No real rep saw an alert. It draws from fixed probabilities in
config, seeded per alert, and does not look at anything else. It supports no conclusion about rep behaviour.
"""
import random
from datetime import datetime, timedelta


# Final state of a digest item whose delivery falls after the end of the data. It has no history inside the window.
NOT_DELIVERED = "not_delivered_in_window"


def check_transitions(history, cfg):
    """True when every step in a list of (state, at, reason) follows the allowed transitions."""
    allowed = cfg["outcomes"]["transitions"]
    for (a, _, _), (b, _, _) in zip(history, history[1:]):
        if b not in allowed.get(a, []):
            return False
    return True


def simulate_states(alert, cfg, cutoff):
    """History of (state, time, reason) for one alert, cut off at `cutoff` (the end of the data)."""
    o = cfg["outcomes"]
    s = o["simulation"]
    rng = random.Random(f"{s['seed']}:{alert['alert_id']}")
    if alert["delivery"] == "digest":
        start, first = alert["deliver_at"], "digested"
    else:
        start, first = alert["arrived_at"], "sent"
    hist = [(first, start, "")]
    expire = timedelta(hours=o["expire_after_hours"])
    if rng.random() < s["p_acknowledge"]:
        ack = start + timedelta(hours=rng.uniform(*s["ack_hours"]))
        hist.append(("acknowledged", ack, ""))
        r = rng.random()
        if r < s["p_act_given_ack"]:
            hist.append(("acted", ack + timedelta(hours=rng.uniform(*s["act_hours"])), ""))
        elif r < s["p_act_given_ack"] + s["p_dismiss_given_ack"]:
            hist.append(("dismissed", ack + timedelta(hours=rng.uniform(1, 24)), rng.choice(o["dismiss_reasons"])))
        else:
            hist.append(("expired", ack + expire, ""))
    elif rng.random() < s["p_dismiss_without_ack"]:
        hist.append(("dismissed", start + timedelta(hours=rng.uniform(*s["ack_hours"])), rng.choice(o["dismiss_reasons"])))
    else:
        hist.append(("expired", start + expire, ""))
    return [h for h in hist if h[1] <= cutoff]


def end_of_day(d):
    return datetime(d.year, d.month, d.day, 23, 59, 59)

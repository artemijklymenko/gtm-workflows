"""Stage 5: scoring from rules in config. Uses only the signal, the account's own fields and earlier signals."""


def fit_points(account, cfg):
    f = cfg["scoring"]["fit"]
    pts = 0
    for tier in f["field_workers"]:          # highest tier first; the first that holds is used
        if account["field_workers"] >= tier["min"]:
            pts += tier["points"]
            break
    pts += f["tooling"].get(account["tooling"], 0)
    return pts


def fit_band(points, cfg):
    for b in cfg["scoring"]["fit"]["bands"]:
        if points <= b["max"]:
            return b["name"]
    return cfg["scoring"]["fit"]["bands"][-1]["name"]


def freshness_multiplier(age_days, cfg):
    for band in cfg["scoring"]["freshness"]:
        if age_days <= band["max_days"]:
            return band["multiplier"]
    return 0.0


class Scorer:
    def __init__(self, ctx, cfg):
        self.ctx = ctx
        self.cfg = cfg
        self.seen = {}   # account -> list of (arrived date, type, row, age_days) for signals that survived dedupe

    def observe(self, sig, acct):
        """Remember a deduped signal so later signals on the account can stack with it."""
        age = (sig["arrived_at"] - sig["event_at"]).total_seconds() / 86400
        if age <= self.cfg["suppression"]["too_old_days"]:
            self.seen.setdefault(acct, []).append((sig["arrived_at"].date(), sig["type"], sig["row"], sig["detail"]))

    def stacked_types(self, sig, acct):
        """Other distinct types seen on the account in the stacking window, with the date of the latest one."""
        day = sig["arrived_at"].date()
        win = self.cfg["scoring"]["stacking"]["window_days"]
        latest = {}
        for d, typ, row, _ in self.seen.get(acct, []):
            if row != sig["row"] and typ != sig["type"] and 0 <= (day - d).days <= win:
                latest[typ] = max(latest.get(typ, d), d)
        return latest

    def score(self, sig, acct):
        s = self.cfg["scoring"]
        age = (sig["arrived_at"] - sig["event_at"]).total_seconds() / 86400
        type_pts = s["type_points"][sig["type"]]
        mult = freshness_multiplier(age, self.cfg)
        fit = fit_points(self.ctx.accounts[acct], self.cfg)
        stacked = self.stacked_types(sig, acct)
        stack_pts = min(len(stacked) * s["stacking"]["points_per_other_type"], s["stacking"]["max_points"])
        total = round(type_pts * mult + fit + stack_pts, 2)
        solo_blocked = sig["type"] in s.get("solo_blocked_types", []) and not stacked    # experiment switch, empty by default
        return {"score": total, "type_points": type_pts, "freshness": mult, "fit": fit, "stacking": stack_pts,
                "stacked": stacked, "age_days": round(age, 2), "solo_blocked": solo_blocked,
                "alert": total >= s["alert_threshold"] and not solo_blocked}

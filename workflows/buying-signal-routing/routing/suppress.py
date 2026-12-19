"""Stage 4: suppression rules. Each has its own reason code. Everything is decided as of the arrival date."""


def is_dnc(ctx, acct, day):
    d = ctx.dnc.get(acct)
    return d is not None and d <= day


def is_customer(ctx, acct, day):
    """A won deal closed on or before the day, and no churn on or before it."""
    won = any(d["outcome"] == "won" and d["close"] is not None and d["close"] <= day for d in ctx.deals_by_account.get(acct, []))
    churned = acct in ctx.churn and ctx.churn[acct] <= day
    return won and not churned


def has_open_deal(ctx, acct, day):
    """Created on or before the day and not closed before it. Closing on the day itself still counts as open."""
    for d in ctx.deals_by_account.get(acct, []):
        if d["created"] <= day and (d["outcome"] == "open" or d["close"] is None or d["close"] >= day):
            return True
    return False


class Suppressor:
    def __init__(self, ctx, cfg):
        self.ctx = ctx
        self.cfg = cfg["suppression"]
        self.last_alert = {}   # account -> date of its latest alert (instant or digest)

    def record_alert(self, acct, day):
        self.last_alert[acct] = day

    def reason(self, sig, acct):
        """First rule that fires, in the configured order, or None."""
        day = sig["arrived_at"].date()
        for rule in self.cfg["order"]:
            if rule == "do_not_contact" and is_dnc(self.ctx, acct, day):
                return rule
            if rule == "existing_customer" and is_customer(self.ctx, acct, day):
                return rule
            if rule == "open_deal" and has_open_deal(self.ctx, acct, day):
                return rule
            if rule == "too_old" and (sig["arrived_at"] - sig["event_at"]).total_seconds() > self.cfg["too_old_days"] * 86400:
                return rule
            if rule == "recently_alerted" and sig["type"] not in self.cfg.get("breakthrough_types", []):     # experiment switch, empty by default
                last = self.last_alert.get(acct)
                if last is not None and (day - last).days <= self.cfg["recently_alerted_days"]:
                    return rule
        return None

    def eligible_without_signal(self, acct, day):
        """Account-level rules only (no signal age). Used by the backtest to find comparable accounts."""
        if not self.ctx.known(acct, day):
            return False
        if is_dnc(self.ctx, acct, day) or is_customer(self.ctx, acct, day) or has_open_deal(self.ctx, acct, day):
            return False
        return True

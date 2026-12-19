"""Stage 7: the alert as plain text from a template. No model writes it."""


def build_alert_text(alert, sig, account, cfg, rep_names):
    t = cfg["alert_templates"]
    sc = alert["score"]
    what = t["what"].format(detail=sig["detail"], feed=sig["feed"], event_date=sig["event_at"].date().isoformat(),
                            arrival_date=sig["arrived_at"].date().isoformat())
    parts = [f"{sc['type_points']} type x {sc['freshness']} freshness", f"{sc['fit']} account fit", f"{sc['stacking']} stacking"]
    lines = [
        f"ALERT {alert['alert_id']} | {account['name']} | {sig['detail']}",
        f"What happened: {what}",
        f"Why it matters: {t['why'][sig['type']]} Score {sc['score']:g} ({', '.join(parts)}). Threshold {cfg['scoring']['alert_threshold']}.",
    ]
    if sc["stacked"]:
        seen = ", ".join(f"{k} ({v.isoformat()})" for k, v in sorted(sc["stacked"].items()))
        lines.append(f"Also on this account in the last {cfg['scoring']['stacking']['window_days']} days: {seen}.")
    lines.append(f"Suggested next step: {t['next_step'][sig['type']]}")
    who = f"Owner {alert['owner'] or 'none'}; sent to {alert['receiver']} ({rep_names.get(alert['receiver'], '')})"
    if alert["reason"]:
        who += f"; routing note: {alert['reason']}"
    lines.append(f"Account: {account['field_workers']} field workers, tooling {account['tooling']}, segment {account['segment']}. {who}.")
    lines.append(f"Delivery: {alert['delivery']}" + (f", due {alert['deliver_at']}" if alert["delivery"] == "digest" else "") + ".")
    lines.append(f"Source: {sig['feed']}, signal {sig['signal_id']}.")
    return "\n".join(lines)

"""Engagement score from config. 0 to 100. A registrant who did not attend scores 0."""


def share_watched(reg, duration):
    return max(0.0, min(1.0, reg["minutes"] / duration)) if duration else 0.0


def engagement(reg, duration, cfg):
    s = cfg["score"]
    parts = {"attended": 0.0, "share_watched": 0.0, "asked_question": 0.0, "replacing_tool": 0.0, "timeline": 0.0}
    unrecognised = []
    if reg["attended"]:
        parts["attended"] = float(s["attended"])
        parts["share_watched"] = round(s["share_watched"] * share_watched(reg, duration), 2)
        if reg["question"]:
            parts["asked_question"] = float(s["asked_question"])
        for field, key in (("poll_replacing", "replacing_tool"), ("poll_timeline", "timeline")):
            v = reg[field].strip()
            if not v:
                continue
            if v in s[key]:
                parts[key] = float(s[key][v])
            else:
                unrecognised.append(f"{field}={v}")
    total = round(sum(parts.values()), 1)
    b = s["bands"]
    band = "none" if not reg["attended"] else "high" if total >= b["high"] else "medium" if total >= b["medium"] else "low"
    return {"score": total, "band": band, "parts": parts, "unrecognised": unrecognised}


def is_engaged(reg, eng, cfg):
    if cfg["score"]["engaged_rule"] == "attended":
        return reg["attended"]
    return eng["band"] in ("high", "medium")

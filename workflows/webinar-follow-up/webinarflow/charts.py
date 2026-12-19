"""Three charts. matplotlib with the Agg backend, 8 by 4.5 inches, 150 dpi."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from .analysis import CAT_LABEL, CATS, ROUTE_ORDER  # noqa: E402

MAIN, SECOND, NEUTRAL = "#2F5D8A", "#C8553D", "#9AA5B1"


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.yaxis.grid(True, color="#E3E7EB", linewidth=0.8)
    ax.set_axisbelow(True)


def _save(fig, path):
    fig.savefig(path, dpi=150, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def funnel_chart(R, path):
    tot = {c: {"registered": 0, "attended": 0, "engaged": 0} for c in CATS}
    for e in R["events"].values():
        for c in CATS:
            for k in tot[c]:
                tot[c][k] += e["by_category"][c][k]
    fig, ax = plt.subplots(figsize=(8, 4.5), facecolor="white")
    ys = list(range(len(CATS)))[::-1]
    h = 0.26
    for off, key, col, lab in ((h, "registered", NEUTRAL, "Registered"), (0, "attended", MAIN, "Attended"), (-h, "engaged", SECOND, "Engaged (score 35 or more)")):
        ax.barh([y + off for y in ys], [tot[c][key] for c in CATS], height=h, color=col, label=lab)
    ax.set_yticks(ys)
    ax.set_yticklabels([CAT_LABEL[c].replace(", held for a person", "") for c in CATS])
    ax.set_xlabel("People, all three webinars")
    rates = [100 * tot[c]["attended"] / tot[c]["registered"] for c in CATS if tot[c]["registered"]]
    ax.set_title(f"Attendance runs from {min(rates):.0f}% to {max(rates):.0f}% of registrants across the categories", loc="left", fontsize=11)
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    ax.xaxis.grid(True, color="#E3E7EB", linewidth=0.8)
    ax.yaxis.grid(False)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.set_axisbelow(True)
    _save(fig, path)


def routing_chart(R, path):
    vals = [R["routes"].get(r, 0) for r in ROUTE_ORDER]
    fig, ax = plt.subplots(figsize=(8, 4.5), facecolor="white")
    cols = [MAIN if "Task" in r else NEUTRAL for r in ROUTE_ORDER]
    ax.bar(range(len(ROUTE_ORDER)), vals, color=cols)
    for i, v in enumerate(vals):
        ax.text(i, v + max(vals) * 0.01, str(v), ha="center", fontsize=8)
    ax.set_xticks(range(len(ROUTE_ORDER)))
    ax.set_xticklabels([r.replace(", ", ",\n").replace(" (", "\n(").replace("Task for the ", "Task:\n").replace("Note only", "Note\nonly").replace("No sales follow-up", "No sales\nfollow-up").replace("Held for a person", "Held for\na person") for r in ROUTE_ORDER], fontsize=7.5)
    ax.set_ylabel("People")
    tasks = sum(R["routes"].get(r, 0) for r in ROUTE_ORDER if "Task" in r)
    ax.set_title(f"{tasks} of {sum(vals)} people reach a named person with a task", loc="left", fontsize=11)
    _style(ax)
    _save(fig, path)


def band_chart(R, path):
    A = R["outcomes"]
    labels = ["high", "medium", "low", "none"]
    rows = A["by_band"]
    xs = range(len(rows))
    fig, ax = plt.subplots(figsize=(8, 4.5), facecolor="white")
    rates = [100 * r["rate"] for r in rows]
    err_lo = [100 * (r["rate"] - r["lo"]) for r in rows]
    err_hi = [100 * (r["hi"] - r["rate"]) for r in rows]
    ax.bar(xs, rates, color=[NEUTRAL if r["too_small"] else MAIN for r in rows], yerr=[err_lo, err_hi], capsize=4, ecolor="#52606D")
    base = 100 * A["base"]["rate"]
    ax.axhline(base, color=SECOND, linewidth=1.5)
    ax.text(len(rows) - 0.5, base + 0.4, f"all registrants {base:.1f}%", color=SECOND, ha="right", fontsize=8)
    ax.set_xticks(list(xs))
    ax.set_xticklabels([f"{l}\n(n={r['n']})" + ("\nsample too small" if r["too_small"] else "") for l, r in zip(labels, rows)], fontsize=8)
    ax.set_ylabel("Simulated meetings booked, % of people")
    ax.set_xlabel("Engagement band (score 60 or more is high, 35 to 59 medium)")
    r_ = [r["rate"] for r in rows]
    ax.set_title("Simulated meetings fall with each lower band (invented data)" if r_ == sorted(r_, reverse=True) else "Simulated meetings by band do not fall cleanly (invented data)", loc="left", fontsize=11)
    _style(ax)
    _save(fig, path)

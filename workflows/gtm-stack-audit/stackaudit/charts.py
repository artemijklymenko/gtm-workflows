"""Three charts. PNG bytes can differ between matplotlib builds. The text files do not."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.ticker  # noqa: E402,F401  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402

BLUE, ORANGE, GREY = "#2F5D8A", "#C8553D", "#9AA5B1"
OFFSETS = {"T09": (6, 4, "left"), "T19": (3, -12, "right"), "T03": (6, -9, "left"), "T05": (6, 5, "left"), "T14": (6, 4, "left")}


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="y", color="#E3E7EB", linewidth=0.6)
    ax.set_axisbelow(True)


def _save(fig, path):
    fig.tight_layout()
    fig.savefig(path, dpi=150, facecolor="white", metadata={"Software": None})
    plt.close(fig)


def cost_vs_use(res, cfg, path):
    tc = res["tc_rows"]
    retire = {i["tool_id"] for i in res["items"] if i["kind"] == "retire"}
    replace = {i["tool_id"] for i in res["items"] if i["kind"] == "replace"}
    rsz = {i["tool_id"] for i in res["items"] if i["kind"] == "right_size" and i["saving_high"] > 0} - retire
    total = sum(float(r["annual_cost"]) for r in tc)
    top3 = sorted(tc, key=lambda r: -r["annual_cost"])[:3]
    top3_share = sum(float(r["annual_cost"]) for r in top3) / total * 100
    cand = [r["tool_id"] for r in top3 if r["tool_id"] in retire | replace]
    title = (f"The three dearest tools take {top3_share:.0f}% of spend, and none is a retire candidate" if not cand
             else f"The three dearest tools take {top3_share:.0f}% of spend")
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for r in tc:
        t = r["tool_id"]
        col = ORANGE if t in retire | replace else BLUE if t in rsz else GREY
        ax.scatter(r["seats_active"], float(r["annual_cost"]), s=46, color=col, zorder=3)
        if t in retire | replace | rsz or float(r["annual_cost"]) > 20000:
            dx, dy, ha = OFFSETS.get(t, (5, 4, "left"))
            ax.annotate(r["name"], (r["seats_active"], float(r["annual_cost"])), textcoords="offset points", xytext=(dx, dy), ha=ha, fontsize=6.5, color="#333333")
    ax.set_yscale("log")
    ax.set_yticks([2000, 5000, 10000, 20000, 40000])
    ax.get_yaxis().set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    ax.minorticks_off()
    ax.set_xlabel("Active users (a key action in the last two months)")
    ax.set_ylabel("Annual cost, EUR (log scale)")
    ax.set_title(title, loc="left", fontsize=11)
    _style(ax)
    ax.scatter([], [], color=ORANGE, label="Retire or replace candidate")
    ax.scatter([], [], color=BLUE, label="Right-size seats at renewal")
    ax.scatter([], [], color=GREY, label="No action on cost")
    ax.legend(frameon=False, fontsize=7, loc="lower right")
    _save(fig, path)


def renewal_timeline(res, cfg, path):
    cal = sorted(res["cal"], key=lambda r: r["renewal_date"], reverse=True)
    colours = {"missed": ORANGE, "act now": ORANGE, "upcoming": BLUE, "later": GREY}
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for y, r in enumerate(cal):
        ax.barh(y, (r["renewal_date"] - cfg["as_of"]).days, left=mdates.date2num(cfg["as_of"]), color=colours[r["status"]], alpha=0.35, height=0.6)
        if r["notice_deadline"]:
            ax.plot(mdates.date2num(r["notice_deadline"]), y, marker="D", color="black", markersize=3.2, zorder=3)
        ax.plot(mdates.date2num(r["act_by"]), y, marker="o", color=colours[r["status"]], markersize=3.2, zorder=3)
    ax.axvline(mdates.date2num(cfg["as_of"]), color="black", linewidth=0.8)
    ax.set_yticks(range(len(cal)))
    ax.set_yticklabels([r["name"] for r in cal], fontsize=6)
    ax.xaxis_date()
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.xaxis.set_major_locator(mdates.MonthLocator(interval=2))
    ax.tick_params(axis="x", labelsize=7)
    n_missed = sum(1 for r in cal if r["status"] == "missed")
    n_now = sum(1 for r in cal if r["status"] == "act now")
    ax.set_title(f"{n_missed} notice deadline{'s have' if n_missed != 1 else ' has'} passed and {n_now} more {'are' if n_now != 1 else 'is'} open now", loc="left", fontsize=11)
    ax.set_xlabel("Bar runs from the as-of date to renewal. Diamond: last day for notice. Dot: act-by date")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", color="#E3E7EB", linewidth=0.6)
    ax.set_axisbelow(True)
    _save(fig, path)


def savings_by_rung(res, cfg, path):
    t = res["totals"]
    rungs = [("quick", "Quick wins"), ("medium", "Medium"), ("large", "Large")]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    for x, (k, label) in enumerate(rungs):
        lo, hi = float(t[k]["low"]), float(t[k]["high"])
        ax.bar(x - 0.2, lo, width=0.38, color=BLUE, label="Annual run-rate, low" if x == 0 else None)
        ax.bar(x - 0.2, hi - lo, bottom=lo, width=0.38, color=BLUE, alpha=0.35, label="Annual run-rate, up to high" if x == 0 else None)
        il, ih = float(t[k]["in_year_low"]), float(t[k]["in_year_high"])
        ax.bar(x + 0.2, il, width=0.38, color=ORANGE, label="Inside the next 12 months, low" if x == 0 else None)
        ax.bar(x + 0.2, ih - il, bottom=il, width=0.38, color=ORANGE, alpha=0.35, label="Inside the next 12 months, up to high" if x == 0 else None)
        ax.text(x - 0.2, hi + 400, f"{lo:,.0f}" if lo == hi else f"{lo:,.0f} to {hi:,.0f}", ha="center", fontsize=6.5)
        ax.text(x + 0.2, ih + 400, f"{il:,.0f}" if il == ih else f"{il:,.0f} to {ih:,.0f}", ha="center", fontsize=6.5)
    ax.set_xticks(range(3))
    ax.set_xticklabels([f"{label}\n({t[k]['items']} items)" for k, label in rungs], fontsize=8)
    ax.set_ylabel("EUR a year")
    ax.get_yaxis().set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:,.0f}"))
    share = float(t["quick"]["low"]) / float(t["all"]["low"]) * 100
    ax.set_title(f"Quick wins are {share:.0f}% of the certain saving, and the saving lands at renewal", loc="left", fontsize=11)
    _style(ax)
    ax.legend(frameon=False, fontsize=7)
    _save(fig, path)


def make_all(res, cfg, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    cost_vs_use(res, cfg, folder / "cost_vs_use.png")
    renewal_timeline(res, cfg, folder / "renewal_timeline.png")
    savings_by_rung(res, cfg, folder / "savings_by_rung.png")

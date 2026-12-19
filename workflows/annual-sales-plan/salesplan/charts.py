"""Three charts. matplotlib, Agg backend."""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BLUE, RED, GREY = "#2F5D8A", "#C8553D", "#9AA5B1"
MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def _style(ax):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.yaxis.grid(True, color="#E3E7EB", linewidth=0.8)
    ax.set_axisbelow(True)


def _eur_m(x, _=None):
    return "%.1fm" % (x / 1e6) if abs(x) >= 1e6 else "%dk" % round(x / 1e3)


def capacity_chart(res, path):
    rows = [r for r in res["monthly"] if r[0] == "ALL"]
    rows.sort(key=lambda r: r[1])
    tc, ec, hc, cum_t, cum_e, cum_h = [], [], [], 0.0, 0.0, 0.0
    for _, m, t, e, h in rows:
        cum_t += t
        cum_e += e
        cum_h += h
        tc.append(cum_t)
        ec.append(cum_e)
        hc.append(cum_e + cum_h)
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    fig.patch.set_facecolor("white")
    x = list(range(1, 13))
    ax.plot(x, tc, color=RED, linewidth=2.2, label="Target (running total)")
    ax.plot(x, hc, color=BLUE, linewidth=2.2, label="Capacity with planned hires")
    ax.plot(x, ec, color=GREY, linewidth=2, linestyle="--", label="Capacity, current team only")
    for h in res["hires"]:
        ax.axvline(h["planned_start"], color=BLUE, alpha=0.25, linewidth=1)
    if res["hires"]:
        ax.annotate("%d hires start" % len(res["hires"]), (res["hires"][0]["planned_start"], tc[-1] * 0.08),
                    fontsize=8, color=BLUE, rotation=90, va="bottom", ha="right")
    short = res["eval"]["shortfall"]
    ax.set_title("Capacity ends the year EUR %s short of target even with the planned hires" % _eur_m(short),
                 loc="left", fontsize=11, fontweight="bold")
    ax.set_xticks(x)
    ax.set_xticklabels(MON)
    ax.set_ylabel("Bookings, running total (EUR)")
    ax.set_xlabel("Month of %d" % res["cfg"]["plan_year"])
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(_eur_m))
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def territory_chart(res, path):
    t = res["territory"]
    keys = sorted(t["slots"])
    labels = []
    for k in keys:
        a = res["data"]["aes"].get(k)
        labels.append(a["name"].split()[0] if a else k)
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    fig.patch.set_facecolor("white")
    xs = range(len(keys))
    w = 0.38
    ax.bar([i - w / 2 for i in xs], [t["before"][k] for k in keys], w, color=GREY, label="Before")
    ax.bar([i + w / 2 for i in xs], [t["after"][k] for k in keys], w, color=BLUE, label="After the rebalance")
    ax.plot([i + 0.0 for i in xs], [t["fair"][k] for k in keys], linestyle="none", marker="_", markersize=18,
            markeredgewidth=2, color=RED, label="Fair share")
    mb, ma = t["metrics_before"], t["metrics_after_existing"]
    ax.set_title("Highest to lowest book falls from %.1f to %.1f times across the current AEs" % (mb["ratio"], ma["ratio"]),
                 loc="left", fontsize=11, fontweight="bold")
    ax.set_xticks(list(xs))
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel("Account potential (EUR a year)")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(_eur_m))
    ax.legend(frameon=False, fontsize=8)
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def sensitivity_chart(res, path):
    items = res["sensitivity"]
    labels = [i["assumption"] for i in items][::-1]
    vals = [i["swing"] for i in items][::-1]
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    fig.patch.set_facecolor("white")
    cols = [BLUE if i == len(vals) - 1 else GREY for i in range(len(vals))]
    ax.barh(labels, vals, color=cols)
    ax.set_title("%s moves the shortfall most, seasonality least" % items[0]["assumption"], loc="left", fontsize=11, fontweight="bold")
    ax.set_xlabel("Swing in the EUR shortfall to target across the tested range")
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(_eur_m))
    ax.tick_params(axis="y", labelsize=8)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.xaxis.grid(True, color="#E3E7EB", linewidth=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def make_all(res, folder):
    os.makedirs(folder, exist_ok=True)
    capacity_chart(res, os.path.join(folder, "capacity_vs_target.png"))
    territory_chart(res, os.path.join(folder, "territory_before_after.png"))
    sensitivity_chart(res, os.path.join(folder, "sensitivity.png"))

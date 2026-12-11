"""Three charts. matplotlib, Agg backend, 8 x 4.5 inches at 150 dpi."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap  # noqa: E402

from . import cal  # noqa: E402
from .load import STAGES, WON  # noqa: E402

BLUE, RED, GREY = "#2F5D8A", "#C8553D", "#9AA5B1"


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.yaxis.grid(True, color="#E5E8EB", linewidth=0.8)
    ax.set_axisbelow(True)


def stage_funnel(rows, won, path, months_label):
    rates = [(r["rate"], r["stage"]) for r in rows if r["rate"] is not None]
    worst = min(rates)[1]
    title = "About 1 in %d deals reaches Closed Won, and %s loses the most" % (round(rows[0]["reached"] / won), worst)
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150, facecolor="white")
    labels = [r["stage"] for r in rows] + [WON]
    values = [r["reached"] for r in rows] + [won]
    ys = list(range(len(labels)))[::-1]
    ax.barh(ys, values, color=BLUE, height=0.62)
    for k, (y, v) in enumerate(zip(ys, values)):
        text = "%d" % v if k == 0 else "%d  (%.0f%% of the stage above)" % (v, 100 * rows[k - 1]["rate"])
        ax.text(v + max(values) * 0.01, y, text, va="center", fontsize=9, color="#333333")
    ax.set_yticks(ys)
    ax.set_yticklabels(labels)
    ax.set_xlabel("Deals that reached the stage (mature creation months %s)" % months_label)
    ax.set_title(title, loc="left", fontsize=11)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_xlim(0, max(values) * 1.45)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def cohort_heat(rows, maturity_days, path):
    title = "Cohorts keep winning for about %d months, so young rows read low" % round(maturity_days / 30.4)
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150, facecolor="white")
    cmap = LinearSegmentedColormap.from_list("blues", ["#FFFFFF", BLUE])
    n, m = len(rows), len(rows[0]["cells"])
    top = 0.2
    for i, r in enumerate(rows):
        for k, c in enumerate(r["cells"]):
            if c is None:
                ax.add_patch(plt.Rectangle((k, n - 1 - i), 1, 1, facecolor="#F3F4F6", edgecolor="white"))
                continue
            v = c["rate"].value
            col = cmap(min(v / top, 1.0))
            ax.add_patch(plt.Rectangle((k, n - 1 - i), 1, 1, facecolor=col, edgecolor="white",
                                       hatch=None if c["settled"] else "////", linewidth=0.5))
            ax.text(k + 0.5, n - 1 - i + 0.5, "%.0f" % (100 * v), ha="center", va="center", fontsize=7,
                    color="white" if (c["settled"] and v / top > 0.6) else "#222222", style="normal" if c["settled"] else "italic")
    ax.set_xlim(0, m)
    ax.set_ylim(0, n)
    ax.set_xticks([k + 0.5 for k in range(m)])
    ax.set_xticklabels(["M%d" % k for k in range(m)], fontsize=8)
    ax.set_yticks([n - 1 - i + 0.5 for i in range(n)])
    ax.set_yticklabels([cal.label(r["month"]) + ("" if r["mature"] else "*") for r in rows], fontsize=8)
    ax.set_xlabel("Months since creation. Hatched cells are younger than %d days. * creation month not yet mature." % maturity_days, fontsize=8)
    ax.set_title(title, loc="left", fontsize=11)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def naive_vs_matured(rows, matured_rate, path):
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150, facecolor="white")
    xs = list(range(len(rows)))
    vals = [100 * (r["to_date"].value or 0) for r in rows]
    cols = [BLUE if r["mature"] else RED for r in rows]
    ax.bar(xs, vals, color=cols, width=0.65)
    ax.axhline(100 * matured_rate, color=GREY, linestyle="--", linewidth=1.2)
    ax.text(len(rows) - 0.5, 100 * matured_rate + 0.6, "Matured win rate %.1f%%" % (100 * matured_rate), ha="right", fontsize=8, color="#555555")
    for x, v in zip(xs, vals):
        ax.text(x, v + 0.3, "%.1f" % v, ha="center", fontsize=7)
    ax.set_xticks(xs)
    ax.set_xticklabels([cal.label(r["month"]) for r in rows], rotation=45, ha="right", fontsize=8)
    ax.set_ylabel("Won so far, % of deals created")
    ax.set_xlabel("Creation month (blue: mature, red: still closing)")
    last = vals[-3:]
    ax.set_title("The last three months read %.0f%% to %.0f%% only because their deals have not had time to close"
                 % (min(last), max(last)), loc="left", fontsize=11)
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)

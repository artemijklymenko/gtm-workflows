"""Three charts. matplotlib, Agg backend, 8 x 4.5 inches at 150 dpi."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from . import forecast as fc  # noqa: E402

BLUE, RED, GREY = "#2F5D8A", "#C8553D", "#9AA5B1"
LIGHT = "#C9D6E4"


def _style(ax, ylabel, xlabel=""):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.yaxis.grid(True, color="#E3E7EB", linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_ylabel(ylabel)
    ax.set_xlabel(xlabel)


def _new():
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150, facecolor="white")
    ax.set_facecolor("white")
    return fig, ax


def _save(fig, path):
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def forecast_vs_actual(rows, path, title):
    fig, ax = _new()
    by = {}
    for m, h, v, f, a in rows:
        if h == 4:
            by.setdefault(v, []).append((m, float(f) / 1000, float(a) / 1000))
    act = by["B"]
    ax.plot([x[0] for x in act], [x[2] for x in act], color="black", linewidth=2.2, label="Actual collected")
    for v, col, ls in (("A", GREY, "-"), ("B", BLUE, "-"), ("C", RED, "--")):
        ax.plot([x[0] for x in by[v]], [x[1] for x in by[v]], color=col, linestyle=ls, linewidth=1.6, label={"A": "A: due date", "B": "B: own lateness", "C": "C: plus trend"}[v])
    ax.set_title(title, loc="left", fontsize=11, fontweight="bold")
    _style(ax, "Cash over the next 4 weeks (EUR thousand)", "Monday the forecast was made")
    ax.legend(frameon=False, fontsize=8, loc="upper left")
    fig.autofmt_xdate()
    _save(fig, path)


def error_by_horizon(met, horizons, path, title):
    fig, ax = _new()
    w = 0.26
    for i, (v, col, lab) in enumerate((("A", GREY, "A: due date"), ("B", BLUE, "B: own lateness"), ("C", RED, "C: plus trend"))):
        xs = [j + (i - 1) * w for j in range(len(horizons))]
        vals = [met[(v, h)]["wape"] * 100 for h in horizons]
        bars = ax.bar(xs, vals, width=w, color=col, label=lab)
        for b, val in zip(bars, vals):
            ax.text(b.get_x() + b.get_width() / 2, val + 1, f"{val:.0f}", ha="center", fontsize=7)
    ax.set_xticks(range(len(horizons)))
    ax.set_xticklabels([f"{h} week{'s' if h > 1 else ''}\n(n={met[('B', h)]['n']})" for h in horizons])
    ax.set_title(title, loc="left", fontsize=11, fontweight="bold")
    _style(ax, "Error, percent of cash received", "Horizon of the forecast (Mondays scored)")
    ax.legend(frameon=False, fontsize=8)
    _save(fig, path)


def stacked_view(fcst, path, title):
    fig, ax = _new()
    by = fcst.by_week()
    bottom = [0.0] * fcst.horizon
    cols = {"invoiced_expected": BLUE, "invoiced_at_risk": RED, "scheduled": GREY, "renewal": LIGHT}
    xs = list(range(1, fcst.horizon + 1))
    for cat in fc.CATEGORIES:
        vals = [float(x) / 1000 for x in by[cat]]
        ax.bar(xs, vals, bottom=bottom, color=cols[cat], label=fc.CATEGORY_LABEL[cat], width=0.75)
        bottom = [b + v for b, v in zip(bottom, vals)]
    ax.set_xticks(xs)
    ax.set_title(title, loc="left", fontsize=11, fontweight="bold")
    _style(ax, "Expected cash (EUR thousand)", "Week from the Monday of the forecast")
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    _save(fig, path)

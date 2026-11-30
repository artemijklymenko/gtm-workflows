"""Charts. One message per chart, the title states the finding, axes are labelled with units.

Palette: Okabe-Ito colours (colourblind-safe), used sparingly. Plain white background, no decoration.
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.ticker import FuncFormatter, MaxNLocator  # noqa: E402

BLUE, ORANGE, VERMILLION, GREY, SKY = "#0072B2", "#E69F00", "#D55E00", "#6e6e6e", "#56B4E9"
METHOD_STYLE = {"raw_commit": ("Raw rep Commit", GREY, "-"), "team_cb": ("Team weights, Commit + Best Case", ORANGE, "-"),
                "team_all": ("Team weights incl. Pipeline", BLUE, "-")}


def eur(x, _pos=None):
    """12,345 -> 'EUR 12k'; 1,200,000 -> 'EUR 1.2M'."""
    if abs(x) >= 1e6:
        return f"EUR {x / 1e6:.1f}M"
    return f"EUR {x / 1e3:.0f}k"


def pct(x, _pos=None):
    """0.25 -> '25%'."""
    return f"{x * 100:.0f}%"


def _frame(title, xlabel, ylabel, size=(8, 4.5)):
    fig, ax = plt.subplots(figsize=size, dpi=150)
    fig.suptitle(title, x=0.01, y=0.985, ha="left", va="top", fontsize=10.5, fontweight="bold")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.grid(axis="y", color="#e5e5e5", linewidth=0.8)
    ax.set_axisbelow(True)
    return fig, ax


def _save(fig, path):
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(path)
    plt.close(fig)


def backtest_error_chart(by_week, path, title):
    """Mean absolute % error by weeks to quarter end, three methods. `by_week` = {method: {week: mape}}."""
    fig, ax = _frame(title, "Weeks to quarter end (13 = start of quarter, 1 = last week)", "Mean absolute error vs final bookings")
    for method, (label, colour, style) in METHOD_STYLE.items():
        weeks = sorted(by_week[method], reverse=True)
        ax.plot(weeks, [by_week[method][w] for w in weeks], style, color=colour, label=label, linewidth=2)
    ax.invert_xaxis()
    ax.set_xticks(range(13, 0, -1))
    ax.yaxis.set_major_formatter(FuncFormatter(pct))
    ax.legend(frameon=False, fontsize=8)
    _save(fig, path)


def forecast_chart(items, quota, path, title, won, band=None):
    """One dot per method with its exact EUR, a dashed quota line and the closed-won line.

    items = [(label, expected)]. No probability range is drawn. `band` = (low, high) draws a pale scenario band
    (challenge figure to raw Commit), labelled as a scenario and not a probability. The axis does not start at zero,
    so points are used, not bars.
    """
    fig, ax = _frame(title, "Quarter bookings (EUR)", "", size=(8, 3.4))
    ys = list(range(len(items)))[::-1]
    if band:
        ax.axvspan(band[0], band[1], color=SKY, alpha=0.18, linewidth=0)
        ax.text((band[0] + band[1]) / 2, len(items) - 0.35, "Scenario band, not a probability", ha="center", fontsize=8, color=BLUE)
    for y, (label, expected) in zip(ys, items):
        ax.plot(expected, y, "o", color=BLUE if "Raw" not in label else GREY, markersize=9)
        ax.text(expected, y + 0.25, f"EUR {expected:,.0f}", ha="center", va="bottom", fontsize=8)
    ax.axvline(quota, color=VERMILLION, linestyle="--", linewidth=1.2)
    ax.text(quota, -0.5, " Quota", color=VERMILLION, fontsize=8, ha="left")
    ax.axvline(won, color=GREY, linestyle=":", linewidth=1.2)
    ax.text(won, -0.85, " Closed won so far", color=GREY, fontsize=8, ha="left")
    ax.set_yticks(ys)
    ax.set_yticklabels([i[0] for i in items], fontsize=8)
    ax.xaxis.set_major_formatter(FuncFormatter(eur))
    ax.xaxis.set_major_locator(MaxNLocator(5))
    lo = min(quota, won, min(i[1] for i in items))
    hi = max(max(i[1] for i in items), quota)
    pad = (hi - lo) * 0.1
    ax.set_xlim(lo - pad, hi + pad)
    ax.set_ylim(-1.1, len(items) - 0.1)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color="#e5e5e5")
    _save(fig, path)


def bias_components_chart(series, path, title, labels):
    """Grouped bars: mean signed error by component, one bar per method. series = {method: {component: share, "total": share}}."""
    comps = ["weighting", "ignored", "pull_in", "new", "total"]
    names = {"weighting": "Weighting of\ncounted deals", "ignored": "Categories\nnot counted", "pull_in": "Pull-ins\n(dated next quarter)",
             "new": "Created and\nclosed in quarter", "total": "Total\n(mean bias)"}
    colours = {"team_cb": ORANGE, "team_all": BLUE, "team_all_pullin": SKY}
    fig, ax = _frame(title, "", "Share of final bookings (negative = forecast too low)", size=(8.5, 4.6))
    width = 0.8 / len(series)
    for i, (m, vals) in enumerate(series.items()):
        xs = [j + (i - (len(series) - 1) / 2) * width for j in range(len(comps))]
        ys = [vals[c] for c in comps]
        ax.bar(xs, ys, width=width * 0.92, color=colours[m], label=labels[m])
        for x, y in zip(xs, ys):
            ax.text(x, y + (0.006 if y >= 0 else -0.006), f"{y * 100:.1f}", ha="center", va="bottom" if y >= 0 else "top", fontsize=7)
    ax.axhline(0, color="black", linewidth=0.8)
    ax.set_xticks(range(len(comps)))
    ax.set_xticklabels([names[c] for c in comps], fontsize=8)
    ax.yaxis.set_major_formatter(FuncFormatter(pct))
    ax.set_ylim(min(-0.28, min(min(v[c] for c in comps) for v in series.values()) - 0.03), 0.08)
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    _save(fig, path)


def commit_by_rep_chart(rows, team, small, path, title):
    """Bars: share of each rep's Commit deals that closed won in the quarter. rows = [(label, won, deals)], team = (won, deals).

    Every bar carries its count ("4 of 67"). Bars resting on fewer than `small` deals are muted and hatched."""
    fig, ax = _frame(title, "Account executive", "Commit deals closed in the same quarter", size=(8.5, 4.3))
    for i, (label, won, n) in enumerate(rows):
        muted = n < small
        ax.bar(i, won / n, color=BLUE, width=0.6, alpha=0.3 if muted else 1.0, hatch="//" if muted else None, edgecolor="white")
        ax.text(i, won / n + 0.02, f"{won} of {n}" + ("\nsmall sample" if muted else ""), ha="center", va="bottom", fontsize=8)
    rate = team[0] / team[1]
    ax.axhline(rate, color=VERMILLION, linestyle="--", linewidth=1.2)
    ax.text(0.995, 0.97, f"Dashed line: whole team, {team[0]} of {team[1]} ({rate * 100:.0f}%)", transform=ax.transAxes, color=VERMILLION, ha="right", va="top", fontsize=8)
    ax.set_xticks(range(len(rows)))
    ax.set_xticklabels([r[0] for r in rows], fontsize=8)
    ax.yaxis.set_major_formatter(FuncFormatter(pct))
    ax.set_ylim(0, 1.1)
    _save(fig, path)


def early_warning_chart(groups, base, small, path, title):
    """Two panels (all forecast deals, Commit only). Bars: share of deals in the group that missed the quarter.

    groups = {scope: [(label, misses, deals_in_group, deals_in_scope)]}; base = {scope: base miss rate}.
    Bars resting on fewer than `small` deals are muted. Every bar carries its count ("19 of 20")."""
    fig, axes = plt.subplots(1, 2, figsize=(9, 4.4), dpi=150, sharey=True)
    fig.suptitle(title, x=0.01, y=0.985, ha="left", va="top", fontsize=10.5, fontweight="bold")
    colours = [BLUE, ORANGE, GREY]
    for ax, (scope, name) in zip(axes, (("all", "All forecast deals"), ("commit", "Commit deals only"))):
        for i, (label, miss, n, total) in enumerate(groups[scope]):
            muted = n < small
            ax.bar(i, miss / n if n else 0, color=colours[i], alpha=0.35 if muted else 1.0, hatch="//" if muted else None, width=0.62, edgecolor="white")
            ax.text(i, (miss / n if n else 0) + 0.02, f"{miss} of {n}" + ("\nsmall sample" if muted else ""), ha="center", va="bottom", fontsize=8)
        ax.axhline(base[scope], color=VERMILLION, linestyle="--", linewidth=1.2)
        ax.set_xticks(range(3))
        ax.set_xticklabels([f"{g[0]}\n({g[2] / g[3] * 100:.0f}% of deals)" for g in groups[scope]], fontsize=8)
        ax.set_title(f"{name} (dashed line: base rate {base[scope] * 100:.0f}%)", loc="left", fontsize=9)
        ax.set_ylim(0, 1.18)
        ax.yaxis.set_major_formatter(FuncFormatter(pct))
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        ax.grid(axis="y", color="#e5e5e5", linewidth=0.8)
        ax.set_axisbelow(True)
    axes[0].set_ylabel("Deals in the group that missed the quarter")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(path)
    plt.close(fig)


def push_rate_chart(by_weeks, path, title):
    """Bars: share of in-quarter deals pushed in a week, by weeks to quarter end."""
    fig, ax = _frame(title, "Weeks to quarter end (13 = start of quarter, 1 = last week)",
                     "In-quarter deals pushed that week")
    weeks = sorted(by_weeks, reverse=True)
    ax.bar(range(len(weeks)), [by_weeks[w]["rate"] for w in weeks], color=BLUE, width=0.7)
    ax.set_xticks(range(len(weeks)))
    ax.set_xticklabels([str(w) for w in weeks])
    ax.yaxis.set_major_formatter(FuncFormatter(pct))
    _save(fig, path)


def win_by_pushes_chart(rows, path, title):
    """Bars: win rate of resolved deals by number of pushes. rows = [(label, rate, n)]."""
    fig, ax = _frame(title, "Pushes before the deal closed (number of deals in brackets)", "Resolved deals that were won", size=(6.5, 4))
    ax.bar(range(len(rows)), [r[1] for r in rows], color=BLUE, width=0.55)
    ax.set_xticks(range(len(rows)))
    ax.set_xticklabels([f"{r[0]}\n({r[2]})" for r in rows])
    ax.yaxis.set_major_formatter(FuncFormatter(pct))
    ax.set_ylim(0, max(r[1] for r in rows) * 1.25)
    _save(fig, path)


def coverage_chart(series, path, title, reference):
    """Lines: pipeline coverage by weeks to quarter end, one per quarter. series = {label: {week: coverage}}."""
    fig, ax = _frame(title, "Weeks to quarter end (13 = start of quarter)", "Open pipeline due this quarter / remaining quota (x)")
    colours = [BLUE, ORANGE, VERMILLION]
    for (label, pts), colour in zip(series.items(), colours):
        weeks = sorted(pts, reverse=True)
        ax.plot(weeks, [pts[w] for w in weeks], color=colour, linewidth=2, label=label)
    ax.axhline(reference, color=GREY, linestyle="--", linewidth=1)
    ax.text(13, reference + 0.15, f"{reference:.0f}x reference", color=GREY, fontsize=8)
    ax.invert_xaxis()
    ax.set_xticks(range(13, 0, -1))
    ax.legend(frameon=False, fontsize=8)
    _save(fig, path)

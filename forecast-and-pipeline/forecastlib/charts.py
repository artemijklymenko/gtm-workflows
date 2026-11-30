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


MAX_TITLE = 100


def _check_title(title):
    """Titles stay on one line: no wrapping, no truncation."""
    assert len(title) <= MAX_TITLE and "\n" not in title, f"chart title too long ({len(title)}): {title}"


def _frame(title, xlabel, ylabel, size=(8, 4.5)):
    _check_title(title)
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


def backtest_error_chart(rows, by_week, path, title):
    """Mean absolute % error by weeks to quarter end. Thin lines: single quarters. Thick lines: the mean of the quarters.

    `rows` are backtest rows (method, quarter, weeks_to_end, abs_pct_error). `by_week` = {method: {week: mean mape}}.
    Each point on a thick line is the mean of one forecast per quarter, so of three forecasts for three quarters.
    """
    n_q = len({r["quarter"] for r in rows})
    fig, ax = _frame(title, "Weeks to quarter end (13 = start of quarter, 1 = last week)\n"
                     f"Thin lines: single quarters. Each point on a thick line is the mean of {n_q} forecasts, one per quarter.",
                     "Absolute error vs final bookings")
    for method, (label, colour, style) in METHOD_STYLE.items():
        for q in sorted({r["quarter"] for r in rows}):
            pts = sorted(((r["weeks_to_end"], r["abs_pct_error"]) for r in rows if r["method"] == method and r["quarter"] == q), reverse=True)
            ax.plot([w for w, _ in pts], [e for _, e in pts], style, color=colour, alpha=0.22, linewidth=0.9)
        weeks = sorted(by_week[method], reverse=True)
        ax.plot(weeks, [by_week[method][w] for w in weeks], style, color=colour, label=label + " (mean)", linewidth=2.2)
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
        ax.text(band[1], len(items) - 0.35, "Scenario band, not a probability", ha="right", fontsize=8, color=BLUE)
    for y, (label, expected) in zip(ys, items):
        ax.plot(expected, y, "o", color=BLUE if "Raw" not in label else GREY, markersize=9)
        ax.text(expected, y + 0.25, f"EUR {expected:,.0f}", ha="center", va="bottom", fontsize=8)
    ax.axvline(quota, color=VERMILLION, linestyle="--", linewidth=1.2)
    ax.text(quota, -0.5, " Quota", color=VERMILLION, fontsize=8, ha="left")
    ax.axvline(won, color=GREY, linestyle=":", linewidth=1.2)
    ax.text(won, -0.85, " Closed won so far", color=GREY, fontsize=8, ha="left", bbox=dict(facecolor="white", edgecolor="none", pad=1.0, alpha=0.85))
    ax.set_yticks(ys)
    ax.set_yticklabels([i[0] for i in items], fontsize=8)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _p=None: f"EUR {x / 1e6:.2f}M"))     # two decimals so no tick label is rounded onto a different value
    ax.xaxis.set_major_locator(MaxNLocator(5, steps=[1, 2, 5, 10]))
    lo = min(quota, won, min(i[1] for i in items))
    hi = max(max(i[1] for i in items), quota)
    pad = (hi - lo) * 0.1
    ax.set_xlim(lo - pad, hi + pad)
    ax.set_ylim(-1.1, len(items) - 0.1)
    ax.grid(axis="y", visible=False)
    ax.grid(axis="x", color="#e5e5e5")
    _save(fig, path)


def bias_components_chart(series, path, title, labels, note=""):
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
    if note:
        ax.text(0.01, 0.02, note, transform=ax.transAxes, fontsize=7.5, color=GREY)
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
    _check_title(title)
    fig, axes = plt.subplots(1, 2, figsize=(9, 4.4), dpi=150, sharey=True)
    fig.suptitle(title, x=0.01, y=0.985, ha="left", va="top", fontsize=10.5, fontweight="bold")
    colours = [BLUE, ORANGE, GREY]
    for ax, (scope, name) in zip(axes, (("all", "All forecast deals"), ("commit", "Commit deals only"))):
        for i, (label, miss, n, total) in enumerate(groups[scope]):
            muted = n < small
            ax.bar(i, miss / n if n else 0, color=colours[i], alpha=0.35 if muted else 1.0, hatch="//" if muted else None, width=0.62, edgecolor="white")
            ax.text(i, (miss / n if n else 0) + 0.02, f"{miss} of {n}" + ("\nsmall sample" if muted else ""), ha="center", va="bottom", fontsize=8, bbox=dict(facecolor="white", edgecolor="none", pad=1.0, alpha=0.85))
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

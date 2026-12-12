"""Three charts. matplotlib, Agg backend, white background."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BLUE, RED, GREY = "#2F5D8A", "#C8553D", "#9AA5B1"


def _style(ax, title):
    ax.set_title(title, loc="left", fontsize=12, fontweight="bold")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.yaxis.grid(True, color="#E6E9ED", linewidth=0.8)
    ax.set_axisbelow(True)


def _save(fig, path):
    fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)


def attainment_and_payout(rows, title, path):
    """rows: list of (name, attainment_pct, payout_eur) sorted by payout."""
    fig, (a, b) = plt.subplots(1, 2, figsize=(8, 4.5), sharey=True, facecolor="white")
    names = [r[0] for r in rows]
    y = range(len(rows))
    a.barh(list(y), [r[1] for r in rows], color=BLUE)
    a.axvline(100, color=RED, linewidth=1)
    a.set_yticks(list(y))
    a.set_yticklabels(names, fontsize=8)
    a.set_xlabel("Attainment of quota, Dec 2025 to Nov 2026 (%)", fontsize=8)
    b.barh(list(y), [r[2] / 1000 for r in rows], color=GREY)
    b.set_xlabel("Commission paid to the AE (thousand EUR)", fontsize=8)
    for ax in (a, b):
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.xaxis.grid(True, color="#E6E9ED", linewidth=0.8)
        ax.set_axisbelow(True)
        ax.tick_params(labelsize=8)
    fig.suptitle(title, x=0.01, ha="left", fontsize=11, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.94))
    _save(fig, path)


def payout_by_component(items, title, path):
    """items: list of (label, eur)."""
    fig, ax = plt.subplots(figsize=(8, 4.5), facecolor="white")
    labels = [i[0] for i in items]
    vals = [i[1] / 1000 for i in items]
    ax.bar(labels, vals, color=[BLUE if v >= 0 else RED for v in vals])
    for i, v in enumerate(vals):
        ax.text(i, v + (1 if v >= 0 else -1), f"{v:,.1f}", ha="center", va="bottom" if v >= 0 else "top", fontsize=8)
    ax.set_ylabel("Thousand EUR, Dec 2025 to Nov 2026", fontsize=9)
    _style(ax, title)
    ax.tick_params(labelsize=8)
    fig.tight_layout()
    _save(fig, path)


def cost_curve(rows, actual_att, actual_cost, title, path):
    fig, ax = plt.subplots(figsize=(8, 4.5), facecolor="white")
    x = [float(r["team_attainment_pct"]) for r in rows]
    ax.plot(x, [float(r["spread_cost_pct"]) for r in rows], color=BLUE, linewidth=2, label="Actual spread between reps, scaled")
    ax.plot(x, [float(r["even_cost_pct"]) for r in rows], color=GREY, linewidth=2, linestyle="--", label="Every rep at the same attainment")
    ax.scatter([actual_att], [actual_cost], color=RED, zorder=5, label="Dec 2025 to Nov 2026 actual")
    ax.set_xlabel("Team attainment (% of quota)", fontsize=9)
    ax.set_ylabel("Commission cost (% of bookings)", fontsize=9)
    ax.set_ylim(0, max(float(r["spread_cost_pct"]) for r in rows) + 2)
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    _style(ax, title)
    ax.tick_params(labelsize=8)
    fig.tight_layout()
    _save(fig, path)

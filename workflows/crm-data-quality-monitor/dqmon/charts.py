"""Three charts. matplotlib, Agg backend, house style from the repo conventions."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

MAIN, SECOND, NEUTRAL = "#2F5D8A", "#C8553D", "#9AA5B1"


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.yaxis.grid(True, color="#E3E7EB", linewidth=0.8)
    ax.set_axisbelow(True)


def _fig():
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    fig.patch.set_facecolor("white")
    return fig, ax


def score_chart(worlds, path):
    fig, ax = _fig()
    for k, col, lab in (("A", NEUTRAL, "No monitor"), ("B", SECOND, "Automatic fixes only"), ("C", MAIN, "Full monitor")):
        d = worlds[k].daily
        ax.plot([r["n"] for r in d], [r["overall"] for r in d], color=col, linewidth=2.2, label=lab)
        ax.annotate(f"{d[-1]['overall']:.0f}", (d[-1]["n"], d[-1]["overall"]), xytext=(5, 0), textcoords="offset points", color=col, va="center")
    a, b, c = (worlds[k].daily[-1]["overall"] for k in "ABC")
    ax.set_title(f"With the full monitor the score ends at {c:.0f}, against {b:.0f} with fixes alone and {a:.0f} with none", loc="left", fontsize=10.5)
    ax.set_xlabel("Day of the 45-day run")
    ax.set_ylabel("Quality score (share of records with no open finding)")
    ax.set_xlim(1, 47)
    _style(ax)
    ax.legend(frameon=False, loc="lower left", fontsize=9)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def rules_chart(rows, path):
    """rows: list of (rule_id, count) for the last day, largest first."""
    fig, ax = _fig()
    rows = rows[:12][::-1]
    ax.barh([r[0] for r in rows], [r[1] for r in rows], color=MAIN)
    for i, r in enumerate(rows):
        ax.text(r[1], i, f" {r[1]}", va="center", fontsize=8)
    top = rows[-1]
    ax.set_title(f"{top[0]} is the largest open group on the last day, with {top[1]} findings", loc="left", fontsize=10.5)
    ax.set_xlabel("Open findings on the last day (full monitor)")
    ax.tick_params(axis="y", labelsize=8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.xaxis.grid(True, color="#E3E7EB", linewidth=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def dup_chart(sweep, likely, possible, path, rec_likely, rec_possible, prec_likely, prec_possible):
    fig, ax = _fig()
    t = [r["threshold"] for r in sweep]
    ax.plot(t, [100 * r["precision"] for r in sweep], color=MAIN, marker="o", linewidth=2, label="Precision")
    ax.plot(t, [100 * r["recall"] for r in sweep], color=SECOND, marker="s", linewidth=2, label="Recall")
    for x, lab in ((possible, "possible"), (likely, "likely")):
        ax.axvline(x, color=NEUTRAL, linestyle="--", linewidth=1)
        ax.text(x, 3, f" {lab} {x:.2f}", color="#52606D", fontsize=8)
    ax.set_title(f"At the likely line {100*prec_likely:.0f}% of pairs are right but {100*rec_likely:.0f}% are found. At the possible line it is {100*prec_possible:.0f}% and {100*rec_possible:.0f}%",
                 loc="left", fontsize=9.5)
    ax.set_xlabel("Score threshold for flagging an account pair")
    ax.set_ylabel("Percent")
    ax.set_ylim(0, 105)
    _style(ax)
    ax.legend(frameon=False, loc="center left", fontsize=9)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)

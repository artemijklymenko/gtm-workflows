"""Charts in the house style: 8 by 4.5 inches, 150 dpi, white, one main colour, light horizontal grid only."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

MAIN, SECOND, NEUTRAL = "#2F5D8A", "#C8553D", "#9AA5B1"


def _frame(title, xlabel="", ylabel=""):
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150, facecolor="white")
    ax.set_facecolor("white")
    ax.set_title(title, loc="left", fontsize=12, fontweight="bold")
    ax.set_xlabel(xlabel)
    ax.set_ylabel(ylabel)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.yaxis.grid(True, color="#E3E7EB", linewidth=0.8)
    ax.set_axisbelow(True)
    return fig, ax


def _save(fig, path):
    fig.tight_layout()
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def gaps_chart(gaps, path, top=8):
    rows = gaps[:top][::-1]
    fig, ax = _frame(f"{rows[-1]['count']} questions on the most asked gap" if rows else "No documentation gaps", "Questions in the log")
    ax.yaxis.grid(False)
    ax.xaxis.grid(True, color="#E3E7EB", linewidth=0.8)
    ax.barh([r["label"] for r in rows], [r["count"] for r in rows], color=MAIN)
    _save(fig, path)


def by_type_chart(rows, path, title):
    """rows: [(label, baseline pass rate)] as fractions."""
    fig, ax = _frame(title, "", "Share of cases passed")
    ax.bar([r[0] for r in rows], [r[1] for r in rows], color=[MAIN if r[1] >= 0.85 else SECOND for r in rows])
    ax.set_ylim(0, 1.05)
    ax.axhline(0.85, color=NEUTRAL, linewidth=1, linestyle="--")
    ax.text(len(rows) - 0.5, 0.865, "pass bar 0.85", ha="right", fontsize=8, color="#52606D")
    plt.setp(ax.get_xticklabels(), rotation=20, ha="right")
    for i, r in enumerate(rows):
        ax.text(i, r[1] + 0.015, f"{r[1]:.2f}", ha="center", fontsize=8)
    _save(fig, path)


def retrieval_chart(points, ceiling, path, title):
    """points: [(k, hit rate)]."""
    fig, ax = _frame(title, "Number of passages looked at (k)", "Share of questions with a supporting passage")
    ax.plot([p[0] for p in points], [p[1] for p in points], color=MAIN, marker="o")
    ax.axhline(ceiling, color=SECOND, linewidth=1, linestyle="--")
    ax.text(points[0][0], ceiling + 0.015, f"ceiling at k={points[-1][0]}: {ceiling:.2f}", fontsize=8, color=SECOND)
    ax.set_ylim(0, 1.05)
    ax.set_xticks([p[0] for p in points])
    _save(fig, path)

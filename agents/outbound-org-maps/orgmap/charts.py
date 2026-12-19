"""The three charts. matplotlib, Agg backend, house style from the conventions."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

MAIN, SECOND, NEUTRAL = "#2F5D8A", "#C8553D", "#9AA5B1"
ROLE_NAMES = {"problem_owner": "Owns the problem", "budget_owner": "Budget owner", "executive_sponsor": "Executive sponsor", "technical_evaluator": "Technical evaluator",
              "procurement_legal": "Procurement or legal", "user": "User"}


def _frame(title):
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    fig.patch.set_facecolor("white")
    ax.set_facecolor("white")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.yaxis.grid(True, color="#E3E7EB", linewidth=0.8)
    ax.set_axisbelow(True)
    fig.suptitle(title, x=0.02, ha="left", fontsize=12.5, fontweight="bold")
    return fig, ax


def coverage_chart(path, stats):
    fig, ax = _frame(stats["title"])
    ax.yaxis.grid(False)
    ax.xaxis.grid(True, color="#E3E7EB", linewidth=0.8)
    roles = stats["roles"]
    labels = [ROLE_NAMES[r["role"]] for r in roles][::-1]
    found = [r["found"] for r in roles][::-1]
    sub = [r["substituted"] for r in roles][::-1]
    miss = [r["missing"] for r in roles][::-1]
    ax.barh(labels, found, color=MAIN, label="Found")
    ax.barh(labels, sub, left=found, color=NEUTRAL, label="Covered by the executive sponsor")
    ax.barh(labels, miss, left=[a + b for a, b in zip(found, sub)], color=SECOND, label="Missing")
    ax.set_xlabel("Target accounts that need the role")
    ax.legend(frameon=False, loc="lower right", fontsize=8)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def accuracy_chart(path, stats):
    fig, ax = _frame(stats["title"])
    names = [t["tag"] for t in stats["tags"]]
    vals = [t["accuracy"] for t in stats["tags"]]
    colours = [MAIN if v >= stats["bar"] else SECOND for v in vals]
    bars = ax.bar(names, vals, color=colours)
    ax.axhline(stats["bar"], color="#444", linestyle="--", linewidth=1)
    ax.text(-0.45, stats["bar"] + 0.012, f"declared bar {stats['bar']:.2f}", ha="left", fontsize=8)
    for b, t in zip(bars, stats["tags"]):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.01, f"{t['right']}/{t['n']}", ha="center", fontsize=7.5)
    ax.set_ylim(0, 1.12)
    ax.set_ylabel("Share with the right role")
    ax.set_xlabel("Kind of title (hand-labelled cases)")
    plt.setp(ax.get_xticklabels(), fontsize=8)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def removed_chart(path, stats):
    fig, ax = _frame(stats["title"])
    names = [r["label"] for r in stats["rows"]]
    vals = [r["count"] for r in stats["rows"]]
    bars = ax.bar(names, vals, color=[MAIN if v == max(vals) else NEUTRAL for v in vals])
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width() / 2, v + max(vals) * 0.01, str(v), ha="center", fontsize=8)
    ax.set_ylabel("Contacts removed")
    ax.set_xlabel("Reason")
    plt.setp(ax.get_xticklabels(), fontsize=8, rotation=15, ha="right")
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.savefig(path, facecolor="white")
    plt.close(fig)

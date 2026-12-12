"""Three charts. matplotlib, Agg backend, fixed size and colours."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

MAIN, SECOND, NEUTRAL = "#2F5D8A", "#C8553D", "#9AA5B1"


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.set_facecolor("white")
    ax.grid(axis="y", color="#E6E9ED", linewidth=0.8)
    ax.set_axisbelow(True)


def _save(fig, path):
    fig.savefig(path, dpi=150, facecolor="white", metadata={"Software": None})
    plt.close(fig)


def path_chart(counts, title, path):
    labels = ["Straight through", "Auto-fixed", "Needed a person", "Cancelled by buyer"]
    keys = ["straight_through", "auto_fixed", "needed_a_person", "cancelled_by_buyer"]
    vals = [counts.get(k, 0) for k in keys]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.bar(labels, vals, color=[MAIN, MAIN, SECOND, NEUTRAL])
    for i, v in enumerate(vals):
        ax.text(i, v + max(vals) * 0.01, str(v), ha="center", va="bottom", fontsize=9)
    ax.set_title(title, loc="left", fontsize=12)
    ax.set_ylabel("Orders")
    ax.set_xlabel("What happened to the order")
    ax.tick_params(axis="x", labelsize=8)
    _style(ax)
    _save(fig, path)


def reasons_chart(rows, title, path):
    rows = sorted(rows, key=lambda r: (-r[1], r[0]))[:12][::-1]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.barh([r[0] for r in rows], [r[1] for r in rows], color=MAIN)
    for i, r in enumerate(rows):
        ax.text(r[1] + 0.2, i, str(r[1]), va="center", fontsize=8)
    ax.set_title(title, loc="left", fontsize=12)
    ax.set_xlabel("Exceptions raised")
    ax.set_ylabel("Reason code")
    ax.tick_params(axis="y", labelsize=7)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.grid(axis="x", color="#E6E9ED", linewidth=0.8)
    ax.set_axisbelow(True)
    _save(fig, path)


def hist_chart(values, title, path, xlabel):
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.hist(values, bins=list(range(0, int(max(values) // 4 + 2) * 4, 4)), color=MAIN, edgecolor="white")
    ax.set_title(title, loc="left", fontsize=12)
    ax.set_xlabel(xlabel)
    ax.set_ylabel("Orders")
    _style(ax)
    _save(fig, path)

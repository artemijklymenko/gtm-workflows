"""Three charts. matplotlib, Agg backend, house style."""
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

MAIN, SECOND, NEUTRAL = "#2F5D8A", "#C8553D", "#9AA5B1"
OUTCOME_COLOURS = {"standard": "#D5DCE3", "fallback": "#9AA5B1", "cannot_tell": "#E3B5A8", "needs_approval": "#2F5D8A", "never_accepted": "#C8553D", "not found": "#333333"}


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.yaxis.grid(True, color="#E5E8EB", linewidth=0.8)
    ax.set_axisbelow(True)


def _save(fig, path):
    fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)


def outcomes_by_type(vsum, path):
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150, facecolor="white")
    types = list(vsum["by_type"])
    bottoms = [0] * len(types)
    for outcome in ["standard", "fallback", "cannot_tell", "needs_approval", "never_accepted", "not found"]:
        vals = [vsum["by_type"][t]["got"].get(outcome, 0) for t in types]
        if any(vals):
            ax.bar(types, vals, bottom=bottoms, color=OUTCOME_COLOURS[outcome], label=outcome.replace("_", " "), width=0.65)
            bottoms = [b + v for b, v in zip(bottoms, vals)]
    miss = sum(v["missed_as_routine"] for v in vsum["by_type"].values())
    ax.set_title(f"The rules read numbers well and miss what hides beside them ({miss} misses)", loc="left", fontsize=12)
    ax.set_ylabel("Planted changes")
    ax.set_xlabel("Kind of planted change (colour is what the rules answered)")
    ax.legend(frameon=False, fontsize=8, ncol=3, loc="upper right")
    _style(ax)
    fig.tight_layout()
    _save(fig, path)


def escalations(vsum, path):
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150, facecolor="white")
    kept = vsum["routine_handled_without_an_approver"]
    sent = vsum["needing_an_approver_reached_one"]
    needless = vsum["routine_escalated"]
    missed = len(vsum["missed"])
    labels = ["Kept from Legal,\ncorrectly", "Sent on,\ncorrectly", "Sent on,\nnot needed", "Needed an approver,\npassed as routine"]
    vals = [kept, sent, needless, missed]
    ax.bar(labels, vals, color=[MAIN, MAIN, NEUTRAL, SECOND], width=0.6)
    for i, v in enumerate(vals):
        ax.text(i, v + 0.8, str(v), ha="center", fontsize=10)
    ax.set_title(f"{kept} routine changes stayed with the deal owner. {missed} serious ones got through", loc="left", fontsize=12)
    ax.set_ylabel("Planted changes")
    _style(ax)
    fig.tight_layout()
    _save(fig, path)


def most_changed(ranked, n_contracts, path):
    top = ranked[:10][::-1]
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150, facecolor="white")
    ax.barh([h for h, _ in top], [g["changes"] for _, g in top], color=MAIN, height=0.65)
    ax.barh([h for h, _ in top], [g["standard"] + g["fallback"] for _, g in top], color=NEUTRAL, height=0.65, label="accepted without an approver")
    lead = ranked[0]
    ax.set_title(f"{lead[0]} is changed in {len(lead[1]['contracts'])} of {n_contracts} contracts", loc="left", fontsize=12)
    ax.set_xlabel("Changes across the contracts (grey: routine or pre-approved fallback)")
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    ax.xaxis.grid(True, color="#E5E8EB", linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.tight_layout()
    _save(fig, path)

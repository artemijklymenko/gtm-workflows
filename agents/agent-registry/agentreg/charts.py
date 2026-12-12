"""Three charts from the registry. matplotlib with the Agg backend, fixed size, no gridlines but light horizontal ones."""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

MAIN, SECOND, NEUTRAL = "#2F5D8A", "#C8553D", "#9AA5B1"


def _style(ax, title):
    ax.set_title(title, loc="left", fontsize=12, fontweight="bold")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)


def eval_chart(reg, path):
    rows = []
    for a in reg["agents"]:
        usable = [r for r in a["evals"]["rows"] if r["baseline"] is not None and r["bar"] is not None]
        steps = [r for r in usable if r["name"] != "overall"] or usable
        rows += [(f"{a['name']}: {r['name']}", r["baseline"], r["bar"]) for r in steps]
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150, facecolor="white")
    ys = list(range(len(rows)))[::-1]
    for y, (label, got, bar) in zip(ys, rows):
        ax.barh(y, got * 100, color=MAIN if got >= bar else SECOND, height=0.6)
        ax.plot([bar * 100, bar * 100], [y - 0.4, y + 0.4], color="black", linewidth=1.5)
    ax.set_yticks(ys)
    ax.set_yticklabels([r[0] for r in rows], fontsize=7)
    ax.set_xlim(0, 105)
    ax.set_xlabel("Cases passed by the rules baseline (%). Black mark is the declared bar.")
    met = sum(1 for r in rows if r[1] >= r[2])
    _style(ax, f"The baseline met its bar on {met} of {len(rows)} measured steps")
    ax.xaxis.grid(True, color="#E5E8EB", linewidth=0.6)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def proposals_chart(reg, path):
    from matplotlib.patches import Patch

    parts = [("approved", "approved", MAIN), ("edited", "edited", "#6C9BC4"), ("rejected", "rejected", SECOND), ("expired", "expired", NEUTRAL),
             ("auto_applied", "applied without a person", "#D9C7A0")]
    agents = [a for a in reg["agents"] if sum(a["stats"][k] for k, _, _ in parts)]
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150, facecolor="white")
    ys = list(range(len(agents)))[::-1]
    for y, a in zip(ys, agents):
        total = sum(a["stats"][k] for k, _, _ in parts)
        left = 0.0
        for key, _, colour in parts:
            share = 100 * a["stats"][key] / total
            ax.barh(y, share, left=left, color=colour, height=0.6)
            left += share
        ax.text(101, y, f"n={total}", va="center", fontsize=7)
    ax.set_yticks(ys)
    ax.set_yticklabels([a["name"] for a in agents], fontsize=8)
    ax.set_xlim(0, 112)
    ax.set_xlabel("Share of decisions and automatic writes in the committed audit logs (%)")
    total = sum(a["stats"]["decisions_by_people"] for a in agents)
    changed = sum(a["stats"]["edited_or_rejected"] for a in agents)
    _style(ax, f"People edited or rejected {changed} of {total} decided proposals")
    ax.legend(handles=[Patch(color=c, label=lbl) for _, lbl, c in parts], frameon=False, fontsize=7, loc="lower center", ncol=5, bbox_to_anchor=(0.45, -0.32))
    fig.tight_layout()
    fig.savefig(path, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def tier_chart(reg, path):
    tiers = ("low", "medium", "high")
    statuses = (("shadow", NEUTRAL), ("assisted", MAIN), ("live-with-approval", SECOND))
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150, facecolor="white")
    bottoms = [0] * len(tiers)
    for status, colour in statuses:
        counts = [sum(1 for a in reg["agents"] if a["risk_tier"] == t and a["status"] == status) for t in tiers]
        ax.bar(tiers, counts, bottom=bottoms, color=colour, label=status, width=0.5)
        bottoms = [b + c for b, c in zip(bottoms, counts)]
    ax.set_xlabel("Risk tier")
    ax.set_ylabel("Agents")
    ax.set_yticks(range(0, max(bottoms + [1]) + 1))
    ax.set_ylim(0, max(bottoms + [1]) + 0.6)
    live = sum(1 for a in reg["agents"] if a["status"] == "live-with-approval")
    _style(ax, f"{live} of {len(reg['agents'])} agents are live with approval")
    ax.legend(frameon=False, fontsize=8)
    ax.yaxis.grid(True, color="#E5E8EB", linewidth=0.6)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(path, facecolor="white")
    plt.close(fig)


def draw_all(reg, folder):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    eval_chart(reg, folder / "baseline_vs_bar.png")
    proposals_chart(reg, folder / "proposals_by_outcome.png")
    tier_chart(reg, folder / "agents_by_tier_and_status.png")

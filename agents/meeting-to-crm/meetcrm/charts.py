"""Three charts, matplotlib with the Agg backend. Titles state the point and every number in them comes from the run."""
from collections import Counter
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

MAIN, SECOND, NEUTRAL = "#2F5D8A", "#C8553D", "#9AA5B1"


def _style(ax, title):
    ax.set_title(title, loc="left", fontsize=11, fontweight="bold")
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.yaxis.grid(True, color="#E3E7EB", linewidth=0.8)
    ax.set_axisbelow(True)


def _save(fig, path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(path, dpi=150, facecolor="white")
    plt.close(fig)


def baseline_by_field(metrics, path):
    fields = [f for f, m in metrics["fields"].items() if m["expected"] or m["proposed"]]
    prec = [metrics["fields"][f]["precision"] or 0 for f in fields]
    rec = [metrics["fields"][f]["recall"] or 0 for f in fields]
    worst = min(fields, key=lambda f: metrics["fields"][f]["recall"] if metrics["fields"][f]["recall"] is not None else 1)
    fig, ax = plt.subplots(figsize=(8, 4.5))
    x = range(len(fields))
    ax.bar([i - 0.2 for i in x], prec, 0.4, color=MAIN, label="Precision")
    ax.bar([i + 0.2 for i in x], rec, 0.4, color=SECOND, label="Recall")
    ax.set_xticks(list(x))
    ax.set_xticklabels([f.replace("_", " ") for f in fields], fontsize=9)
    ax.set_ylim(0, 1.05)
    ax.set_ylabel("Share of cases")
    ax.legend(frameon=False, loc="lower left")
    _style(ax, f"The rules baseline is weakest on {worst.replace('_', ' ')} (recall {metrics['fields'][worst]['recall']:.2f})")
    _save(fig, path)


def proposals_by_outcome(rows, path):
    from .reports import OUTCOMES
    asked = [r for r in rows if not r["auto"]]
    fields = sorted({r["field"] for r in asked})
    colours = {"approved": MAIN, "edited": "#6E9BC7", "rejected": SECOND, "expired": NEUTRAL, "pending at as-of": "#D5DAE0", "approved, write refused": "#7A3E2E"}
    fig, ax = plt.subplots(figsize=(8, 4.5))
    left = [0] * len(fields)
    for o in OUTCOMES:
        vals = [sum(1 for r in asked if r["field"] == f and r["outcome"] == o) for f in fields]
        if any(vals):
            ax.barh([f.replace("_", " ") for f in fields], vals, left=left, color=colours[o], label=o)
            left = [a + b for a, b in zip(left, vals)]
    ax.set_xlabel("Proposals put to a deal owner")
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    top = max(fields, key=lambda f: sum(1 for r in asked if r["field"] == f))
    total = Counter(r["outcome"] for r in asked)
    _style(ax, f"{len(asked)} proposals reached deal owners, {total['approved'] + total['edited']} were written, most of them {top.replace('_', ' ')}")
    ax.yaxis.grid(False)
    ax.xaxis.grid(True, color="#E3E7EB", linewidth=0.8)
    _save(fig, path)


def stale_by_rep(flags, reps, path):
    ids = sorted({f["owner_ae_id"] for f in flags} | set())
    kinds = [("quiet", "Quiet", SECOND), ("next_step_overdue", "Next step passed", MAIN), ("close_date_past", "Close date passed", NEUTRAL)]
    fig, ax = plt.subplots(figsize=(8, 4.5))
    bottom = [0] * len(ids)
    for k, label, colour in kinds:
        vals = [sum(1 for f in flags if f["owner_ae_id"] == r and f["flag"] == k) for r in ids]
        ax.bar([reps[r]["name"].split(" ")[0] for r in ids], vals, bottom=bottom, color=colour, label=label)
        bottom = [a + b for a, b in zip(bottom, vals)]
    ax.set_ylabel("Flags on open deals")
    ax.legend(frameon=False)
    top = max(range(len(ids)), key=lambda i: bottom[i])
    _style(ax, f"{reps[ids[top]]['name'].split(' ')[0]} has the most flagged deals ({bottom[top]} flags of {sum(bottom)})")
    _save(fig, path)

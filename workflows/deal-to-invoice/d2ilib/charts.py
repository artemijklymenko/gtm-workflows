"""Two charts. PNG bytes may differ between matplotlib versions; the text reports do not."""
from datetime import timedelta

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

BLUE, ORANGE, GREY = "#1f5fa8", "#c4620a", "#888888"


def detection_chart(res, det, cfg, path):
    a, b = det["window"]
    lo, hi = a - timedelta(days=1), b + timedelta(days=3)
    pts = [(t, age) for t, age, _, _ in res.monitor.series if lo <= t <= hi]
    fig, ax = plt.subplots(figsize=(10, 4))
    ax.plot([t for t, _ in pts], [v for _, v in pts], color=BLUE, linewidth=1.8)
    ax.axhline(cfg["monitor"]["queue_age_minutes"], color=GREY, linestyle=":", linewidth=1)
    ax.text(lo, cfg["monitor"]["queue_age_minutes"], " queue age threshold", va="bottom", fontsize=8, color=GREY)
    ax.axvspan(a, b, color=ORANGE, alpha=0.15)
    ax.text(a, ax.get_ylim()[1] * 0.97, " finance outage", va="top", fontsize=9, color=ORANGE)
    if det["monitor_first"]:
        ax.axvline(det["monitor_first"], color=BLUE, linestyle="--")
        ax.text(det["monitor_first"], ax.get_ylim()[1] * 0.80, " first monitor alert", fontsize=9, color=BLUE)
    if det["recon_first"]:
        ax.axvline(det["recon_first"], color="black", linestyle="--")
        ax.text(det["recon_first"], ax.get_ylim()[1] * 0.60, " first reconciliation finding", fontsize=9)
    ax.set_ylabel("Age of oldest waiting invoice (minutes)")
    ax.set_title("Simulated outage: what the monitor and the daily reconciliation see", fontsize=10)
    ax.grid(alpha=0.25)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=130, metadata={"Software": None})
    plt.close(fig)

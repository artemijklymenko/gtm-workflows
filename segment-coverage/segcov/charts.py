"""Charts as PNG. One message per chart, the title states the finding, restrained colourblind-safe palette."""
import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

BLUE, ORANGE, VERMILLION, GREY, DARK = "#0072B2", "#E69F00", "#D55E00", "#8A8A8A", "#222222"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False,
                     "axes.spines.right": False})


def eur_k(x, _pos=None):
    """Format EUR in thousands."""
    return f"€{x / 1000:,.0f}k"


def save(fig, path):
    """Save a figure tight and close it."""
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def heatmap(res, path):
    """Rep-by-segment shrunk win rate, annotated with deal counts. Thin cells are muted and hatched."""
    cfg, a = res["cfg"], res["analysis"]
    segs = sorted(a["segment_rate"], key=lambda s: -a["segment_rate"][s])
    aes = sorted(res["current"])
    n_cells = sum(1 for c in a["cells"].values())
    strong = sum(c["label"] == "strong" for c in a["cells"].values())
    thin = sum(c["label"] == "thin" for c in a["cells"].values())
    fig, ax = plt.subplots(figsize=(10, 5.6))
    vmax = 0.30
    cmap = plt.get_cmap("Blues")
    for i, ae in enumerate(aes):
        for j, s in enumerate(segs):
            c = a["cells"].get((ae, s))
            if c is None:
                ax.add_patch(Rectangle((j, i), 1, 1, fc="#F4F4F4", ec="white", lw=2))
                continue
            val = c["shrunk_adj_rate"]
            thin_cell = c["label"] == "thin"
            ax.add_patch(Rectangle((j, i), 1, 1, fc=cmap(0.12 + 0.75 * min(val / vmax, 1)), ec="white", lw=2,
                                   alpha=0.35 if thin_cell else 1.0, hatch="///" if thin_cell else None))
            dark = val / vmax > 0.55 and not thin_cell
            ax.text(j + 0.5, i + 0.42, f"{val:.1%}", ha="center", va="center", fontsize=10,
                    color="white" if dark else DARK, weight="bold" if not thin_cell else "normal")
            ax.text(j + 0.5, i + 0.72, f"n={c['closed']}", ha="center", va="center", fontsize=8,
                    color="white" if dark else "#555555")
            if not c["covers_now"]:
                ax.add_patch(Rectangle((j + 0.04, i + 0.04), 0.92, 0.92, fill=False, ec=GREY, lw=1, ls=(0, (3, 2))))
    ax.set_xlim(0, len(segs))
    ax.set_ylim(len(aes), 0)
    ax.set_xticks([j + 0.5 for j in range(len(segs))])
    ax.set_xticklabels([f"{res['seg_names'][s].replace(' ', chr(10), 1)}\nsegment {a['segment_rate'][s]:.1%}" for s in segs])
    ax.set_yticks([i + 0.5 for i in range(len(aes))])
    ax.set_yticklabels([res["names"][ae] for ae in aes])
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_xlabel("Segment, with its overall win rate (share of closed new-business deals won)")
    ax.set_ylabel("Account executive")
    ax.set_title(f"Only {strong} of {n_cells} rep-by-segment cells rest on 25 or more closed deals;\n"
                 f"{thin} are thin and shown muted", loc="left", fontsize=12, weight="bold")
    fig.text(0.01, -0.03, "Cell value: mix-adjusted win rate pulled toward the segment rate (k = %d deals). n = closed deals. "
             "Hatched and pale: thin (under %d deals). Dashed border: AE does not cover the segment today." %
             (a["k"], cfg["evidence"]["label_moderate_min_deals"]), fontsize=8, color="#555555")
    save(fig, path)


def scorecard_chart(res, path):
    """Bookings per coverage slot by segment against the company figure."""
    rows = res["scorecard"]
    order = sorted(rows, key=lambda s: rows[s]["bookings_per_slot"])
    company = next(iter(rows.values()))["company_bookings_per_slot"]
    fig, ax = plt.subplots(figsize=(9, 4.2))
    colours = [VERMILLION if rows[s]["status"] == "sunset_candidate" else BLUE for s in order]
    ax.barh([res["seg_names"][s] for s in order], [rows[s]["bookings_per_slot"] for s in order], color=colours, height=0.6)
    ax.axvline(company, color=DARK, lw=1, ls="--")
    ax.text(company, -0.62, f" company average {eur_k(company)}", fontsize=8, va="center")
    for i, s in enumerate(order):
        r = rows[s]
        ax.annotate(f"{eur_k(r['bookings_per_slot'])} | win rate {r['win_rate']:.0%} ({r['wins']} of {r['closed']})",
                    (r["bookings_per_slot"], i), xytext=(6, 0), textcoords="offset points", va="center", fontsize=8,
                    bbox={"fc": "white", "ec": "none", "pad": 1})
    ax.xaxis.set_major_formatter(eur_k)
    ax.set_xlim(0, max(r["bookings_per_slot"] for r in rows.values()) * 1.6)
    ax.set_ylim(-0.9, len(order) - 0.4)
    ax.set_xlabel("New-business bookings per coverage slot, last 12 months (EUR, annual recurring)")
    ax.set_ylabel("Segment")
    cands = [s for s in order if rows[s]["status"] == "sunset_candidate"]
    if cands:
        s = cands[0]
        title = (f"{res['seg_names'][s]} books {eur_k(rows[s]['bookings_per_slot'])} per slot, "
                 f"{rows[s]['bookings_ratio']:.0%} of the company figure")
    else:
        title = "No segment fails both the win-rate and the bookings test"
    ax.set_title(title, loc="left", fontsize=12, weight="bold")
    save(fig, path)


def coverage_chart(res, path):
    """Current versus proposed coverage grid."""
    segs = sorted(res["scorecard"])
    aes = sorted(res["current"])
    cur, prop = res["current"], res["proposed"]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    for i, ae in enumerate(aes):
        for j, s in enumerate(segs):
            kept = s in cur[ae] and s in prop[ae]
            dropped = s in cur[ae] and s not in prop[ae]
            added = s not in cur[ae] and s in prop[ae]
            if kept:
                ax.add_patch(Rectangle((j + 0.1, i + 0.1), 0.8, 0.8, fc=BLUE, ec="none", alpha=0.55))
            elif dropped:
                ax.add_patch(Rectangle((j + 0.1, i + 0.1), 0.8, 0.8, fc="white", ec=VERMILLION, lw=2))
                ax.text(j + 0.5, i + 0.5, "out", ha="center", va="center", color=VERMILLION, weight="bold")
            elif added:
                ax.add_patch(Rectangle((j + 0.1, i + 0.1), 0.8, 0.8, fc=ORANGE, ec="none"))
                ax.text(j + 0.5, i + 0.5, "in", ha="center", va="center", color=DARK, weight="bold")
            else:
                ax.add_patch(Rectangle((j + 0.1, i + 0.1), 0.8, 0.8, fc="#F4F4F4", ec="none"))
    ax.set_xlim(0, len(segs))
    ax.set_ylim(len(aes), 0)
    ax.set_xticks([j + 0.5 for j in range(len(segs))])
    ax.set_xticklabels([res["seg_names"][s].replace(" ", "\n", 1) for s in segs], fontsize=8)
    ax.set_yticks([i + 0.5 for i in range(len(aes))])
    ax.set_yticklabels([res["names"][ae] for ae in aes])
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_xlabel("Segment (blue: unchanged, orange: added, outlined: removed)")
    ax.set_ylabel("Account executive")
    n_changes = len(res["result"]["changes"])
    total = sum(len(v) for v in cur.values())
    ax.set_title(f"The proposal changes {n_changes} of {total} coverage slots; all other slots stay as they are",
                 loc="left", fontsize=12, weight="bold")
    save(fig, path)


def impact_chart(res, path):
    """Range of the expected change in bookings."""
    d = res["impact"]["eur_diff"]
    fig, ax = plt.subplots(figsize=(8, 2.6))
    ax.errorbar([d["median"]], [0], xerr=[[d["median"] - d["lo"]], [d["hi"] - d["median"]]], fmt="o", color=BLUE,
                ecolor=BLUE, elinewidth=3, capsize=6, markersize=8)
    ax.axvline(0, color=DARK, lw=1)
    ax.set_yticks([])
    ax.xaxis.set_major_formatter(eur_k)
    ax.set_xlabel("Change in expected annual new-business bookings, proposed minus current (EUR)")
    ax.spines["left"].set_visible(False)
    span = "includes zero" if d["lo"] < 0 < d["hi"] else "stays on one side of zero"
    ax.set_title(f"Median change {eur_k(d['median'])}; the 80% range ({eur_k(d['lo'])} to {eur_k(d['hi'])}) {span}",
                 loc="left", fontsize=12, weight="bold")
    save(fig, path)


def make_all(res, out_dir):
    """Write all charts. Returns the file names."""
    os.makedirs(out_dir, exist_ok=True)
    heatmap(res, os.path.join(out_dir, "heatmap_shrunk_win_rate.png"))
    scorecard_chart(res, os.path.join(out_dir, "segment_scorecard.png"))
    coverage_chart(res, os.path.join(out_dir, "coverage_current_vs_proposed.png"))
    impact_chart(res, os.path.join(out_dir, "expected_impact_range.png"))
    return ["heatmap_shrunk_win_rate.png", "segment_scorecard.png", "coverage_current_vs_proposed.png",
            "expected_impact_range.png"]

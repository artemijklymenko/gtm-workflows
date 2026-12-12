"""Charts as PNG. One message per chart, the title states the finding, restrained colourblind-safe palette.
Money is written the way the memo writes it: 'EUR 69k', with a minus sign in front of a negative amount."""
import os
import textwrap

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

from . import stats  # noqa: E402

BLUE, ORANGE, VERMILLION, GREEN, GREY, DARK = "#0072B2", "#E69F00", "#D55E00", "#009E73", "#8A8A8A", "#222222"
ORANGE_TEXT = "#9A6700"                      # darker orange for text on white
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 9, "axes.spines.top": False,
                     "axes.spines.right": False})


def eur_k(x, _pos=None):
    """EUR in thousands, minus sign in front: 'EUR 69k', '-EUR 23k'."""
    return f"{'-' if x < -500 else ''}EUR {abs(x) / 1000:,.0f}k"


def save(fig, path):
    """Save a figure tight and close it."""
    fig.savefig(path, dpi=150, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def segment_label(res, s):
    """Segment name broken over two lines."""
    return res["seg_names"][s].replace(" ", "\n", 1)


def heatmap(res, path):
    """Rep-by-segment shrunk win rate. Colour is the rate. Evidence is a separate bar under the number (full width at
    the strong label), so a pale cell means a low rate and a short bar means a thin sample. Flagged cells are outlined."""
    cfg, a = res["cfg"], res["analysis"]
    strong_min = cfg["evidence"]["label_strong_min_deals"]
    segs = sorted(a["segment_rate"], key=lambda s: -a["segment_rate"][s])
    aes = sorted(res["current"])
    flagged = {(w["cell"]["rep_id"], w["cell"]["segment_id"]): w["call"] for w in res["decision"]["watch"]}
    n_cells = len(a["cells"])
    strong = sum(c["label"] == "strong" for c in a["cells"].values())
    fig, ax = plt.subplots(figsize=(10.5, 6.2))
    vmax, cmap = 0.30, plt.get_cmap("Blues")
    for i, ae in enumerate(aes):
        for j, s in enumerate(segs):
            c = a["cells"].get((ae, s))
            if c is None:
                ax.add_patch(Rectangle((j, i), 1, 1, fc="#F4F4F4", ec="white", lw=2))
                continue
            val = c["shrunk_adj_rate"]
            ax.add_patch(Rectangle((j, i), 1, 1, fc=cmap(0.12 + 0.75 * min(val / vmax, 1)), ec="white", lw=2))
            dark = val / vmax > 0.55
            ax.text(j + 0.5, i + 0.36, f"{val:.1%}", ha="center", va="center", fontsize=10.5, weight="bold", color="white" if dark else DARK)
            ax.text(j + 0.5, i + 0.62, f"{c['wins']} of {c['closed']}", ha="center", va="center", fontsize=8, color="white" if dark else "#444444")
            width = 0.8 * min(c["closed"] / strong_min, 1.0)                      # evidence bar
            ax.add_patch(Rectangle((j + 0.1, i + 0.82), 0.8, 0.06, fc="white", ec="none", alpha=0.55))
            ax.add_patch(Rectangle((j + 0.1, i + 0.82), width, 0.06, fc=DARK if c["label"] != "thin" else VERMILLION, ec="none"))
            if not c["covers_now"]:
                ax.add_patch(Rectangle((j + 0.05, i + 0.05), 0.9, 0.9, fill=False, ec=GREY, lw=1, ls=(0, (3, 2))))
            if (ae, s) in flagged:
                ax.add_patch(Rectangle((j + 0.04, i + 0.04), 0.92, 0.92, fill=False, ec=GREEN if flagged[(ae, s)] == "above" else VERMILLION, lw=3.2))
    ax.set_xlim(0, len(segs))
    ax.set_ylim(len(aes), 0)
    ax.set_xticks([j + 0.5 for j in range(len(segs))])
    ax.set_xticklabels([f"{segment_label(res, s)}\nsegment {a['segment_rate'][s]:.1%}" for s in segs])
    ax.set_yticks([i + 0.5 for i in range(len(aes))])
    ax.set_yticklabels([res["names"][ae] for ae in aes])
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_title(f"{len(flagged)} cell{' is' if len(flagged) == 1 else 's are'} flagged (shuffled owners flag {res['null']['null_total_mean']:.1f} on average); "
                 f"only {strong} of {n_cells} rest on {strong_min}+ closed deals",
                 loc="left", fontsize=12, weight="bold")
    handles = [Line2D([0], [0], color=GREEN, lw=3.2, label="flagged above the segment's other reps"),
               Line2D([0], [0], color=VERMILLION, lw=3.2, label="flagged below the segment's other reps"),
               Line2D([0], [0], color=GREY, lw=1, ls=(0, (3, 2)), label="AE does not cover the segment today"),
               Line2D([0], [0], color=DARK, lw=4, label=f"evidence bar: full width at {strong_min}+ closed deals"),
               Line2D([0], [0], color=VERMILLION, lw=4, label="short red evidence bar: thin cell (under %d deals)" % cfg["evidence"]["label_moderate_min_deals"])]
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.13), ncol=2, frameon=False, fontsize=8)
    fig.text(0.01, -0.15, "Cell: win rate after mix adjustment and shrinkage toward the rate of the segment's other reps (k = %d deals), then wins of closed deals. "
             "Colour is the rate; the bar is the evidence." % a["k"], fontsize=8, color="#555555")
    save(fig, path)
    return {"outlined": sorted(flagged), "strong": strong, "cells": n_cells}


def scorecard_chart(res, path):
    """Bookings per coverage slot by segment. Values sit in a column to the right of the axis, so the company line never crosses a label."""
    rows = res["scorecard"]
    order = sorted(rows, key=lambda s: rows[s]["bookings_per_slot"])
    company = next(iter(rows.values()))["company_bookings_per_slot"]
    top = max(max(r["bookings_per_slot"] for r in rows.values()), company)
    fig, ax = plt.subplots(figsize=(10, 4.4))
    colours = [VERMILLION if rows[s]["status"] == "sunset_candidate" else ORANGE if rows[s]["status"] == "lead" else BLUE for s in order]
    ax.barh([res["seg_names"][s] for s in order], [rows[s]["bookings_per_slot"] for s in order], color=colours, height=0.6)
    ax.axvline(company, color=DARK, lw=1, ls="--")
    ax.text(company + top * 0.01, len(order) - 0.3, f"company average {eur_k(company)}", fontsize=8, va="center", ha="left")
    ax.set_xlim(0, top * 1.08)
    ax.set_ylim(-0.6, len(order) - 0.1)
    ax.xaxis.set_major_formatter(eur_k)
    trans = ax.get_yaxis_transform()
    ax.text(1.02, len(order) - 0.42, "bookings per slot (won deals)", fontsize=8, weight="bold", transform=trans, va="bottom")
    ax.text(1.27, len(order) - 0.42, "win rate (won of closed)", fontsize=8, weight="bold", transform=trans, va="bottom")
    for i, s in enumerate(order):
        r = rows[s]
        ax.text(1.02, i, f"{eur_k(r['bookings_per_slot'])} ({r['won_deals']} won)", transform=trans, va="center", fontsize=8.5)
        ax.text(1.27, i, f"{r['win_rate']:.0%} ({r['wins']} of {r['closed']})", transform=trans, va="center", fontsize=8.5)
    ax.set_xlabel("New-business bookings per coverage slot, last 12 months (EUR, annual recurring)")
    cands = [s for s in order if rows[s]["status"] == "sunset_candidate"]
    leads = [s for s in order if rows[s]["status"] == "lead"]
    bar = res["cfg"]["sunset"]["win_rate_probability"]
    if cands:
        title = (f"{res['seg_names'][cands[0]]} books {eur_k(rows[cands[0]]['bookings_per_slot'])} per slot, "
                 f"{rows[cands[0]]['bookings_ratio']:.0%} of the company figure, from {rows[cands[0]]['won_deals']} won deal")
    elif leads:
        r0 = rows[leads[0]]
        title = f"No segment clears the {100 * bar:g}% bar; {res['seg_names'][leads[0]]} is closest ({stats.prob_text(r0['p_below_company'])})"
    else:
        title = f"No segment clears the {100 * bar:g}% bar"
    ax.set_title(title, loc="left", fontsize=12, weight="bold")
    if leads:
        ax.legend(handles=[Rectangle((0, 0), 1, 1, fc=ORANGE, label="lead: under the segment bar, no cut recommended"),
                           Rectangle((0, 0), 1, 1, fc=BLUE, label="no finding")], loc="lower right", frameon=False, fontsize=8)
    save(fig, path)
    return {"order": order, "label_x_axes_fraction": 1.02}


def coverage_chart(res, path):
    """The default recommendation: no rep moves. A segment that clears the bar goes down to the minimum number of AEs (managers choose who);
    a segment that is only a lead is marked and nothing changes for it."""
    segs = sorted(res["scorecard"])
    aes = sorted(res["current"])
    cur = res["current"]
    dec = res["decision"]
    acts = {a["segment_id"]: a for a in dec["segment_actions"] if a["acts"]}
    leads = {a["segment_id"]: a for a in dec["segment_actions"] if not a["acts"]}
    targets = {s: g for a in acts.values() for s, g in a["capacity_targets"]}
    bar = res["cfg"]["sunset"]["win_rate_probability"]
    fig, ax = plt.subplots(figsize=(10, 5.4))
    for i, ae in enumerate(aes):
        for j, s in enumerate(segs):
            if s not in cur[ae]:
                ax.add_patch(Rectangle((j + 0.1, i + 0.1), 0.8, 0.8, fc="#F4F4F4", ec="none"))
            elif s in acts:
                ax.add_patch(Rectangle((j + 0.1, i + 0.1), 0.8, 0.8, fc="white", ec=VERMILLION, lw=2.2, ls=(0, (4, 2))))
                ax.text(j + 0.5, i + 0.5, "one of\nthree leaves", ha="center", va="center", color=VERMILLION, fontsize=8, weight="bold")
            else:
                ax.add_patch(Rectangle((j + 0.1, i + 0.1), 0.8, 0.8, fc=BLUE, ec="none", alpha=0.55))
    ax.set_xlim(0, len(segs))
    ax.set_ylim(len(aes), 0)
    ax.set_xticks([j + 0.5 for j in range(len(segs))])
    ax.set_xticklabels([segment_label(res, s) for s in segs], fontsize=8)
    for j, s in enumerate(segs):
        if s in acts:
            ax.text(j + 0.5, -0.1, f"{acts[s]['from_aes']} AEs now,\n{acts[s]['to_aes']} recommended", ha="center", va="bottom", fontsize=8, color=VERMILLION, weight="bold")
        elif s in leads:
            p = res["scorecard"][s]["p_below_company"]
            ax.text(j + 0.5, -0.1, f"lead, no cut:\n{stats.prob_text(p)} against {100 * bar:g}%", ha="center", va="bottom", fontsize=8, color=ORANGE_TEXT, weight="bold")
        elif s in targets:
            ax.text(j + 0.5, -0.1, f"largest capacity gap\n{targets[s]:+.2f} AE", ha="center", va="bottom", fontsize=8, color="#555555")
    ax.set_yticks([i + 0.5 for i in range(len(aes))])
    ax.set_yticklabels([res["names"][ae] for ae in aes])
    ax.tick_params(length=0)
    for sp in ax.spines.values():
        sp.set_visible(False)
    sl = dec["slots"]
    title = "No rep moves this cycle; " + ("; ".join(f"{res['seg_names'][s]} goes from {a_['from_aes']} AEs to {a_['to_aes']}" for s, a_ in acts.items()) if acts else "no segment is cut")
    ax.set_title(title, loc="left", fontsize=12, weight="bold", pad=34)
    handles = [Rectangle((0, 0), 1, 1, fc=BLUE, alpha=0.55, label="covers the segment today, unchanged")]
    if acts:
        handles.append(Rectangle((0, 0), 1, 1, fc="white", ec=VERMILLION, ls=(0, (4, 2)), lw=2, label="one of these AEs leaves; managers choose which"))
    ax.legend(handles=handles, loc="upper center", bbox_to_anchor=(0.5, -0.07), ncol=2, frameon=False, fontsize=8)
    note = f"Slots: {sl['dropped']} dropped, {sl['added']} added, {sl['unchanged']} unchanged. "
    for s, a_ in {**leads, **acts}.items():
        eff = a_["what_if"]
        counts = sorted({len(cur[x]) for x in eff["covering"]})
        if eff["added"] == 0:
            keep = (f"each of the {len(eff['covering'])} AEs who cover it covers {counts[0]} segments" if len(counts) == 1
                    else f"the {len(eff['covering'])} AEs who cover it cover {counts[0]} to {counts[-1]} segments")
            note += (f"{res['seg_names'][s]}{'' if a_['acts'] else ' (if it were cut)'}: {eff['dropped']} slot dropped, none added, because {keep}, "
                     "so whoever leaves keeps at least two. ")
        else:
            note += (f"{res['seg_names'][s]}{'' if a_['acts'] else ' (if it were cut)'}: {eff['dropped']} dropped and at least {eff['added']} added, "
                     "because an AE with no spare segment would need another one. ")
    if acts:
        note += "Where the freed capacity goes (the two segments with the largest capacity gap are marked) is a manager decision."
    fig.text(0.01, -0.1, textwrap.fill(note, 150), fontsize=8, color="#555555", va="top")
    save(fig, path)
    return {"leaving_segments": sorted(acts), "lead_segments": sorted(leads), "slots": sl, "note": note}


def impact_chart(res, path):
    """Expected change in bookings for the optional line only: one row per removal-side flag, with the median and both ends labelled."""
    opts = res["decision"]["optional"]
    fig, ax = plt.subplots(figsize=(9.5, 1.5 + 1.1 * max(len(opts), 1)))
    for i, o in enumerate(opts):
        d = o["impact"]["eur_diff"]
        ax.plot([d["lo"], d["hi"]], [i, i], color=BLUE, lw=3, solid_capstyle="butt")
        ax.plot([d["median"]], [i], "o", color=BLUE, ms=8)
        ax.text(d["median"], i - 0.22, f"median {eur_k(d['median'])}", ha="center", va="bottom", fontsize=8.5, weight="bold")
        ax.text(d["lo"], i + 0.12, eur_k(d["lo"]), ha="center", va="top", fontsize=8.5)
        ax.text(d["hi"], i + 0.12, eur_k(d["hi"]), ha="center", va="top", fontsize=8.5)
    ax.axvline(0, color=DARK, lw=1)
    ax.set_yticks(range(len(opts)))
    ax.set_yticklabels([f"{res['names'][o['cell']['rep_id']]}\nin {res['seg_names'][o['cell']['segment_id']]}" for o in opts])
    ax.set_ylim(len(opts) - 0.4, -0.7)
    ax.xaxis.set_major_formatter(eur_k)
    ax.set_xlabel("Change in expected annual new-business bookings if the AE is replaced by an AE at the other reps' rate (80% range)")
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    both = all(o["impact"]["eur_diff"]["lo"] < 0 < o["impact"]["eur_diff"]["hi"] for o in opts) if opts else False
    ax.set_title("Optional line only: " + ("both ranges include zero" if both and len(opts) > 1 else "the range includes zero" if both else "see ranges"),
                 loc="left", fontsize=12, weight="bold", pad=22)
    ax.text(0, 1.04, "Not a recommendation. Excludes ramp time, hand-over cost, deal-size differences and relationships; flow uses closed deals only, so it is understated.",
            transform=ax.transAxes, fontsize=8, color="#555555", va="bottom")
    save(fig, path)
    return {"rows": len(opts)}


def make_all(res, out_dir):
    """Write all charts and return the file names. The impact chart is written only when there is an optional line;
    a stale file from an earlier run is removed."""
    os.makedirs(out_dir, exist_ok=True)
    heatmap(res, os.path.join(out_dir, "heatmap_shrunk_win_rate.png"))
    scorecard_chart(res, os.path.join(out_dir, "segment_scorecard.png"))
    coverage_chart(res, os.path.join(out_dir, "coverage_current_vs_proposed.png"))
    names = ["heatmap_shrunk_win_rate.png", "segment_scorecard.png", "coverage_current_vs_proposed.png"]
    impact_path = os.path.join(out_dir, "expected_impact_range.png")
    if res["decision"]["optional"]:
        impact_chart(res, impact_path)
        names.append("expected_impact_range.png")
    elif os.path.exists(impact_path):
        os.remove(impact_path)
    return names

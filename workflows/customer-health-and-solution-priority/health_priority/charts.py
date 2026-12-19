"""Charts. Each chart has one message and a title that states what this data shows."""
import math

import matplotlib
import matplotlib.cm
import matplotlib.ticker
from matplotlib.colors import Normalize, to_rgb

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from . import style  # noqa: E402


def month_label(m):
    """'2026-03-01' -> 'Mar 26'."""
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return f"{names[int(m[5:7]) - 1]} {m[2:4]}"


def text_colour_for(background):
    """Black or white, whichever reads better on the given background colour (WCAG contrast)."""
    def lin(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in to_rgb(background))
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    return "black" if (lum + 0.05) / 0.05 >= 1.05 / (lum + 0.05) else "white"


def pick_heatmap_rows(scores, customers, cfg_hm, as_of_month):
    """Rows for the heatmap: current at-risk customers first, then customers that left, then the largest by revenue, capped.

    Largest revenue first within each group. The cap keeps the picture readable.
    """
    def arr(cid):
        c = customers[cid]
        return c["arr_current_eur"] or c["arr_booked_eur"]

    at_risk = [cid for cid, m in scores.items()
               if customers[cid]["status"] != "churned" and as_of_month in m
               and (m[as_of_month]["band"] == "red" or m[as_of_month]["silent_decline"])]
    recent_loss = [cid for cid, c in customers.items() if c["status"] != "active" and cid in scores]
    top = sorted(scores, key=lambda c: -arr(c))[:cfg_hm["top_by_arr"]]
    chosen = []
    for group in (sorted(at_risk, key=lambda c: -arr(c)),
                  sorted(recent_loss, key=lambda c: -arr(c)),
                  top):
        for cid in group:
            if cid not in chosen:
                chosen.append(cid)
    chosen = chosen[:cfg_hm["max_rows"]]
    return sorted(chosen, key=lambda c: -arr(c))


def health_heatmap(scores, customers, accounts, rows, months, path, title="Customer health by month", bands=None):
    """Customers by month, coloured by band, with a letter in each cell and * for the second opinion flag.

    bands is the config pair {green_min, amber_min}, used for the score ranges in the legend.
    """
    style.apply_style()
    bands = bands or {"green_min": 70, "amber_min": 55}
    fig, ax = plt.subplots(figsize=(11.5, 0.26 * len(rows) + 2.8))
    for i, cid in enumerate(rows):
        for j, m in enumerate(months):
            r = scores[cid].get(m)
            if r is None:
                ax.add_patch(plt.Rectangle((j, i), 1, 1, facecolor="#f2f2f2", edgecolor="white", lw=1))
                continue
            if r["too_new"]:   # neutral hatched cell: not a band, not "no data"
                ax.add_patch(plt.Rectangle((j, i), 1, 1, facecolor=style.TOO_NEW_COLOUR, edgecolor="#8a8aa0",
                                           hatch="////", lw=0))
                ax.add_patch(plt.Rectangle((j, i), 1, 1, fill=False, edgecolor="white", lw=1))
            else:
                ax.add_patch(plt.Rectangle((j, i), 1, 1, facecolor=style.BAND_COLOURS[r["band"]],
                                           edgecolor="white", lw=1))
            txt = style.BAND_LETTERS[r["band"]] + ("*" if r["silent_decline"] else "")
            ax.text(j + 0.5, i + 0.52, txt, ha="center", va="center", fontsize=6.5,
                    color="black" if r["band"] in ("amber", "too_new") else "white")
    ax.set_xlim(0, len(months))
    ax.set_ylim(len(rows), 0)
    ax.set_xticks([j + 0.5 for j in range(len(months))])
    ax.set_xticklabels([month_label(m) for m in months], rotation=0, fontsize=8)
    ax.xaxis.tick_top()
    labels = []
    for cid in rows:
        c = customers[cid]
        tag = {"churned": " (churned)", "downgraded": " (downgraded)"}.get(c["status"], "")
        arr = c["arr_current_eur"] or c["arr_booked_eur"]
        labels.append(f"{cid}  {accounts[c['account_id']]['name']}{tag}  {style.eur(arr)}")
    ax.set_yticks([i + 0.5 for i in range(len(rows))])
    ax.set_yticklabels(labels, fontsize=7.5)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xlabel("")
    ax.set_title(title, pad=50, loc="left")
    ax.annotate("Synthetic data with strong planted signals: a real version should be expected to catch fewer leavers and raise more false alarms.",
                xy=(0, 1), xycoords="axes fraction", xytext=(0, 26), textcoords="offset points",
                fontsize=8, color=style.GREY, ha="left", va="bottom")
    g, a = bands["green_min"], bands["amber_min"]
    ax.legend(handles=[Patch(color=style.BAND_COLOURS["green"], label=f"G  healthy (score {g} and above)"),
                       Patch(color=style.BAND_COLOURS["amber"], label=f"A  watch (score {a} to {g - 1})"),
                       Patch(color=style.BAND_COLOURS["red"], label=f"R  at risk (score under {a})"),
                       Patch(facecolor=style.TOO_NEW_COLOUR, edgecolor="#8a8aa0", hatch="////", label="N  too new to score (no band)"),
                       Patch(color="#f2f2f2", label="blank  no data (not yet a customer, or already left)"),
                       Line2D([], [], color="none", label="*  second opinion flag (large account)")],
              loc="upper center", bbox_to_anchor=(0.3, -0.01), ncol=2, frameon=False, fontsize=8)
    left = [cid for cid, c in customers.items() if c["status"] in ("churned", "downgraded") and cid in scores]
    shown_left = [cid for cid in left if cid in rows]
    note = (f"Rows were chosen, not sampled: {len(shown_left)} of the {len(left)} customers that churned or downgraded"
            + (" (all of them)" if len(shown_left) == len(left) else "") + ", the current at-risk customers, and the largest by ARR "
            f"({len(rows)} rows of {len(scores)} customers). Label: id, name, ARR (EUR). Colours are blue, yellow and red.")
    fig.text(0.01, -0.012, note, fontsize=7, color=style.GREY)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def spread_bubbles(items, sx, sy, max_shift=0.46, gap=3.0, rounds=400):
    """Move bubbles sideways until none overlap. Returns {id: x}.

    items: list of (id, x, y, radius_in_points). sx and sy are points per axis unit. Only x moves, so the
    y position (the value score) stays exact; x stays within max_shift of the effort value.
    """
    pos = {i: x for i, x, _, _ in items}
    base = dict(pos)
    for _ in range(rounds):
        moved = False
        for a in range(len(items)):
            for b in range(a + 1, len(items)):
                ia, _, ya, ra = items[a]
                ib, _, yb, rb = items[b]
                dy = (ya - yb) * sy
                need = math.sqrt(max(0.0, (ra + rb + gap) ** 2 - dy * dy))
                dx = (pos[ia] - pos[ib]) * sx
                if abs(dx) >= need:
                    continue
                push = (need - abs(dx)) / 2 / sx + 1e-4
                sign = 1 if dx > 0 else -1 if dx < 0 else (1 if a < b else -1)
                pos[ia] = min(base[ia] + max_shift, max(base[ia] - max_shift, pos[ia] + sign * push))
                pos[ib] = min(base[ib] + max_shift, max(base[ib] - max_shift, pos[ib] - sign * push))
                moved = True
        if not moved:
            break
    return pos


MARKER_RADIUS = {"o": 0.564, "s": 0.707, "D": 0.707}   # circumscribed radius per sqrt(marker area, points squared)


def label_slots(items, shapes, label_w=24.0, label_h=10.0, gap=3.0):
    """Pick a spot for the ids of small bubbles so that no label touches a bubble or another label.

    items: list of (id, x, y, radius) in points (x right, y up). shapes: ids that need an outside label.
    Tries right, left, above, below. Returns {id: (dx, dy, ha, va)} as point offsets from the bubble centre.
    """
    placed = []
    out = {}

    def hits(cx, cy, w, h, other_id):
        for oid, ox, oy, orad in items:
            if oid == other_id:
                continue
            nx, ny = max(cx - w / 2, min(ox, cx + w / 2)), max(cy - h / 2, min(oy, cy + h / 2))
            if (nx - ox) ** 2 + (ny - oy) ** 2 < (orad + 1.5) ** 2:
                return True
        return any(abs(cx - px) < (w + pw) / 2 and abs(cy - py) < (h + ph) / 2 for px, py, pw, ph in placed)
    for sid, x, y, r in items:
        if sid not in shapes:
            continue
        for dx, dy, ha, va in ((r + gap, 0, "left", "center"), (-(r + gap), 0, "right", "center"),
                               (0, r + gap + 4, "center", "bottom"), (0, -(r + gap + 4), "center", "top")):
            cx = x + dx + (label_w / 2 if ha == "left" else -label_w / 2 if ha == "right" else 0)
            cy = y + dy + (label_h / 2 if va == "bottom" else -label_h / 2 if va == "top" else 0)
            if not hits(cx, cy, label_w, label_h, sid):
                placed.append((cx, cy, label_w, label_h))
                out[sid] = (dx, dy, ha, va)
                break
        else:
            out[sid] = (r + gap, 0, "left", "center")
    return out


def bubble_chart(rows, path, min_built_requests=2):
    """One bubble per solution: x effort, y value score, size revenue behind it, colour share at risk.

    Layout: the plot on the left; on the right a key panel (solution key, then shape and size legends,
    drawn in points so nothing overlaps); the colour bar at the far right. Nothing sits over the bubbles.
    Small bubbles carry their id beside them instead of inside.
    """
    style.apply_style()
    max_rev = max(r["revenue_eur"] for r in rows)
    norm = Normalize(0, max(0.3, max(r["risk_share"] for r in rows)))
    cmap = matplotlib.colormaps["YlOrBr"]

    def area(rev):
        return 50 + 700 * rev / max_rev

    def marker_of(r):
        return "s" if r["built"] else ("D" if r.get("verify") else "o")

    # key panel layout in points, worked out first so the figure is tall enough
    key_rows = sorted(rows, key=lambda r: r["solution_id"])
    y_key = 28 + 16 * len(key_rows)
    y_shape = y_key + 12 + 22 + 3 * 20
    size_rows = []
    y = y_shape + 12 + 16
    for rev in (500_000, 1_500_000, 2_500_000):
        diam = 2 * MARKER_RADIUS["o"] * math.sqrt(area(rev))
        size_rows.append((rev, y + diam / 2 + 5, diam))
        y += diam + 12
    y_total = y + 8
    plot_h = 5.6
    fig_h = max(plot_h + 1.9, y_total / 72 + 1.9)
    fig = plt.figure(figsize=(13.4, fig_h))
    top, bottom = 1 - 0.9 / fig_h, 1.0 / fig_h
    gs = fig.add_gridspec(1, 3, width_ratios=[6.2, 3.7, 0.25], wspace=0.06, left=0.06, right=0.90, top=top, bottom=bottom)
    ax, kp, cax = fig.add_subplot(gs[0]), fig.add_subplot(gs[1]), fig.add_subplot(gs[2])

    xlim, ylim = (0.4, 5.6), (1.6, 5.1)
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    fig.canvas.draw()
    bb = ax.get_window_extent()
    sx = bb.width * 72 / fig.dpi / (xlim[1] - xlim[0])
    sy = bb.height * 72 / fig.dpi / (ylim[1] - ylim[0])
    radius = {r["solution_id"]: MARKER_RADIUS[marker_of(r)] * math.sqrt(area(r["revenue_eur"])) for r in rows}
    items = [(r["solution_id"], r["effort"], r["value_score"], radius[r["solution_id"]]) for r in rows]
    xs = spread_bubbles(items, sx, sy, gap=5.0)
    small = {sid for sid, rad in radius.items() if rad < 15}
    slots = label_slots([(sid, xs[sid] * sx, y * sy, radius[sid]) for sid, _, y, _ in items], small)
    for r in rows:
        sid, x, y = r["solution_id"], xs[r["solution_id"]], r["value_score"]
        colour = cmap(0.15 + 0.85 * norm(r["risk_share"]))
        ax.scatter(x, y, s=area(r["revenue_eur"]), c=[colour], marker=marker_of(r), edgecolors="#333333", linewidths=0.8, zorder=3)
        if sid in small:   # small bubble: the id goes beside it, never on top of it
            dx, dy, ha, va = slots[sid]
            ax.annotate(sid, (x, y), xytext=(dx, dy), textcoords="offset points", ha=ha, va=va, fontsize=7.5, zorder=4)
        else:
            ax.text(x, y, sid, ha="center", va="center", fontsize=7, zorder=4, color=text_colour_for(colour))
    ax.set_xticks([1, 2, 3, 4, 5])
    ax.set_xlabel("Build effort (1 = small, 5 = large). Solutions with the same effort are moved sideways so they do not overlap.")
    ax.set_ylabel("Value score (1 to 5, ARR-weighted)")
    ax.grid(color=style.LIGHT_GREY, lw=0.6, zorder=0)
    ranked = sorted(rows, key=lambda r: -r["risk_share"])
    most, second = ranked[0], ranked[1]
    fig.suptitle(f"{most['name']} has the most requested revenue at risk ({most['risk_share']:.0%} of its EUR {most['revenue_eur'] / 1000:,.0f}k); "
                 f"every other solution is at {second['risk_share']:.0%} or less", x=0.06, ha="left", y=1 - 0.25 / fig_h,
                 fontsize=12, fontweight="bold")

    kp.set_xlim(0, 3.7 * 72 * 0.97)
    kp.set_ylim(y_total, 0)
    kp.axis("off")
    kp.text(0, 6, "Key (customers still waiting)", fontsize=8.5, fontweight="bold", va="top")
    for i, r in enumerate(key_rows):
        kp.text(0, 28 + 16 * i, f"{r['solution_id']}   {r['name']}  ({r['customers']})", fontsize=8, va="top")
    kp.text(0, y_key + 12, "Shape", fontsize=8.5, fontweight="bold", va="top")
    for i, (marker, label) in enumerate((("o", "Not built"), ("D", "Verify release status (1 request at Built)"),
                                         ("s", f"Released ({min_built_requests} or more requests at Built)"))):
        yy = y_key + 12 + 22 + 20 * i + 8
        kp.scatter([12], [yy], s=60, marker=marker, facecolor="white", edgecolor="#333333", linewidths=0.9, clip_on=False)
        kp.text(34, yy, label, fontsize=8, va="center")
    kp.text(0, y_shape + 12, "Size = revenue behind the solution", fontsize=8.5, fontweight="bold", va="top")
    for rev, yy, diam in size_rows:
        kp.scatter([30], [yy], s=area(rev), marker="o", facecolor="#dddddd", edgecolor="#333333", linewidths=0.9, clip_on=False)
        kp.text(30 + 26, yy, style.eur(rev), fontsize=8, va="center")
    cb = fig.colorbar(matplotlib.cm.ScalarMappable(norm=norm, cmap=cmap), cax=cax)
    cb.set_label("Share of the revenue behind the solution that is at risk")
    cb.ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    fig.text(0.01, 0.012, "Revenue is the ARR of customers still waiting, counted once per solution; customers overlap across solutions, so sizes do not add up. "
             "Value score = average of value to customer and value to the company.", fontsize=7.5, color=style.GREY)
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


STAGES = ["Open", "Qualified", "Committed", "Built", "Sold", "Declined"]
STAGE_COLOURS = {"Open": "#e3eef9", "Qualified": "#b3d3ea", "Committed": "#6aaed6", "Built": "#2a7ab9",
                 "Sold": "#1c4f8a", "Declined": "#d0d0d0"}
STAGE_HATCH = {"Open": "", "Qualified": "..", "Committed": "\\\\", "Built": "xx", "Sold": "++", "Declined": "//"}


def stage_bars(rows, path):
    """Stacked bars: requests per stage for each solution, with a count in every segment and a total at the end.

    Each stage has its own hatch pattern as well as its own colour, so neighbouring stages can be told apart
    without colour. This is a stacked bar chart, not a funnel: stages are not steps that every request passes.
    """
    style.apply_style()
    rows = list(reversed(rows))
    fig, ax = plt.subplots(figsize=(11, 6.6))
    left = [0] * len(rows)
    plt.rcParams["hatch.linewidth"] = 0.6
    for st in STAGES:
        vals = [r["stages"][st] for r in rows]
        ax.barh([r["name"] for r in rows], vals, left=left, color=STAGE_COLOURS[st], edgecolor="#555555", linewidth=0.6,
                label=st, hatch=STAGE_HATCH[st])
        for i, v in enumerate(vals):
            if v:
                ax.text(left[i] + v / 2, i, str(v), ha="center", va="center", fontsize=7.5, color="black",
                        bbox={"boxstyle": "round,pad=0.12", "facecolor": "white", "edgecolor": "none", "alpha": 0.85})
        left = [a + b for a, b in zip(left, vals)]
    for i, tot in enumerate(left):
        ax.text(tot + 0.4, i, f"{tot}", va="center", fontsize=8, fontweight="bold")
    total = sum(left)
    late = sum(r["stages"]["Built"] + r["stages"]["Sold"] for r in rows)
    open_q = sum(r["stages"]["Open"] + r["stages"]["Qualified"] for r in rows)
    ax.set_title(f"Requests by stage: {open_q} of {total} are Open or Qualified and {late} are Built or Sold", pad=12)
    ax.set_xlabel("Number of requests (all stages, all customers). Bold number at the end of each bar is the total.")
    ax.set_ylabel("")
    ax.set_xlim(0, max(left) + 3)
    ax.legend(ncol=6, loc="upper center", bbox_to_anchor=(0.45, -0.12), frameon=False, fontsize=8.5)
    fig.text(0.01, 0.005, "Stacked bars, one per solution, in the recommended order of the report (best first). Each stage has its own pattern as well as its own colour.",
             fontsize=7.5, color=style.GREY)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def grid_counts(requests, path):
    """Request counts per grid cell (effort by value to customer): the request-level view without hidden overlap."""
    style.apply_style()
    counts = {}
    for r in requests:
        counts[(r["effort"], r["value_to_customer"])] = counts.get((r["effort"], r["value_to_customer"]), 0) + 1
    fig, ax = plt.subplots(figsize=(6.8, 5.2))
    mx = max(counts.values())
    for e in range(1, 6):
        for v in range(1, 6):
            n = counts.get((e, v), 0)
            colour = matplotlib.cm.Blues(0.08 + 0.8 * n / mx) if n else "#f7f7f7"
            ax.add_patch(plt.Rectangle((e - 0.5, v - 0.5), 1, 1, facecolor=colour, edgecolor="white", lw=2))
            if n:
                ax.text(e, v, str(n), ha="center", va="center", fontsize=11, color=text_colour_for(colour))
    ax.set_xlim(0.5, 5.5)
    ax.set_ylim(0.5, 5.5)
    ax.set_xlabel("Build effort of the solution (1 = small, 5 = large)")
    ax.set_ylabel("Value to the customer (1-5)")
    occupied = len(counts)
    ax.set_title(f"All {len(requests)} requests fall on {occupied} of 25 grid cells; the busiest holds {mx}", pad=12)
    ax.tick_params(length=0)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)

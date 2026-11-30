"""Charts. Each chart has one message and a title that states the finding."""
import matplotlib
import matplotlib.cm
import matplotlib.ticker

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

from . import style  # noqa: E402


def month_label(m):
    """'2026-03-01' -> 'Mar 26'."""
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return f"{names[int(m[5:7]) - 1]} {m[2:4]}"


def pick_heatmap_rows(scores, customers, cfg_hm, as_of_month):
    """Rows for the heatmap: current at-risk customers first, then the largest by revenue, capped.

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


def health_heatmap(scores, customers, accounts, rows, months, path, title="Customer health by month"):
    """Customers by month, coloured by band, with a letter in each cell and * for silent decline."""
    style.apply_style()
    fig, ax = plt.subplots(figsize=(10.5, 0.26 * len(rows) + 2.6))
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
        labels.append(f"{accounts[c['account_id']]['name'][:30]}{tag}  {style.eur(arr)}")
    ax.set_yticks([i + 0.5 for i in range(len(rows))])
    ax.set_yticklabels(labels, fontsize=7.5)
    ax.tick_params(length=0)
    for s in ax.spines.values():
        s.set_visible(False)
    ax.set_xlabel("")
    ax.set_title(title, pad=34, loc="left")
    ax.legend(handles=[Patch(color=style.BAND_COLOURS["green"], label="G  green (70+)"),
                       Patch(color=style.BAND_COLOURS["amber"], label="A  amber (55-69)"),
                       Patch(color=style.BAND_COLOURS["red"], label="R  red (under 55)"),
                       Patch(facecolor=style.TOO_NEW_COLOUR, edgecolor="#8a8aa0", hatch="////", label="N  too new to score (no band)"),
                       Patch(color="#f2f2f2", label="no data (not yet a customer, or already left)"),
                       Line2D([], [], color="none", label="*  second opinion flag (large account)")],
              loc="upper center", bbox_to_anchor=(0.4, -0.01), ncol=3, frameon=False, fontsize=8)
    fig.text(0.01, 0.005, "Rows: current at-risk customers, customers that left, and the largest by ARR. "
             "Label shows ARR (EUR).", fontsize=7, color=style.GREY)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def effort_offsets(rows):
    """Deterministic x offset per solution so equal efforts do not sit on top of each other.

    Solutions with the same effort are spread evenly around the whole number, ordered by value score.
    """
    groups = {}
    for r in rows:
        groups.setdefault(r["effort"], []).append(r)
    off = {}
    for members in groups.values():
        members.sort(key=lambda r: r["value_score"])
        for i, r in enumerate(members):
            off[r["solution_id"]] = (i - (len(members) - 1) / 2) * 0.16
    return off


def bubble_chart(rows, path):
    """One bubble per solution: x effort, y value score, size revenue behind it, colour share at risk."""
    style.apply_style()
    import matplotlib.cm as cm
    from matplotlib.colors import Normalize
    fig, ax = plt.subplots(figsize=(10, 6.4))
    off = effort_offsets(rows)
    norm = Normalize(0, max(0.3, max(r["risk_share"] for r in rows)))
    cmap = matplotlib.colormaps["YlOrBr"]
    max_rev = max(r["revenue_eur"] for r in rows)
    for r in rows:
        x, y = r["effort"] + off[r["solution_id"]], r["value_score"]
        ax.scatter(x, y, s=60 + 1100 * r["revenue_eur"] / max_rev, c=[cmap(0.15 + 0.85 * norm(r["risk_share"]))],
                   marker="s" if r["built"] else ("D" if r.get("verify") else "o"), edgecolors="#333333", linewidths=0.8, zorder=3)
        ax.text(x, y, r["solution_id"], ha="center", va="center", fontsize=7, zorder=4)
    key = sorted(rows, key=lambda r: r["solution_id"])
    ax.text(5.55, 5.1, "Key (customers asking)", fontsize=7.5, fontweight="bold", va="top")
    for i, r in enumerate(key):
        ax.text(5.55, 4.9 - i * 0.2, f"{r['solution_id']}  {r['name'][:30]} ({r['customers']})", fontsize=7, va="top")
    ax.set_xlim(0.5, 6.9)
    ax.set_ylim(1.4, 5.2)
    ax.set_xticks([1, 2, 3, 4, 5])
    ax.set_xlabel("Build effort (1 = small, 5 = large); same-effort solutions are spread slightly")
    ax.set_ylabel("Value score (1-5, ARR-weighted)")
    ax.grid(color=style.LIGHT_GREY, lw=0.6, zorder=0)
    most = max(rows, key=lambda r: r["risk_share"])
    ax.set_title(f"Most requested revenue is healthy; {most['name']} has the most at risk "
                 f"({most['risk_share']:.0%} of its EUR {most['revenue_eur'] / 1000:,.0f}k)", pad=12)
    sm = cm.ScalarMappable(norm=norm, cmap=cmap)
    cb = fig.colorbar(sm, ax=ax, fraction=0.03, pad=0.02)
    cb.set_label("Share of the revenue behind the solution that is at risk")
    cb.ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
    handles = [Line2D([], [], marker="o", ls="", mfc="white", mec="#333333", label="Not built yet"),
               Line2D([], [], marker="s", ls="", mfc="white", mec="#333333", label="Released (2 or more requests at Built)"),
               Line2D([], [], marker="D", ls="", mfc="white", mec="#333333", label="Verify release status (1 request at Built)")]
    for rev in (500_000, 1_500_000, 2_500_000):
        handles.append(Line2D([], [], marker="o", ls="", mfc="#dddddd", mec="#333333",
                              markersize=(60 + 1100 * rev / max_rev) ** 0.5 * 1.128, label=f"Revenue behind it: {style.eur(rev)}"))
    ax.legend(handles=handles, loc="lower center", fontsize=7.5, frameon=False, labelspacing=1.4)
    fig.text(0.01, 0.005, "Revenue is ARR of customers asking, counted once per solution; "
             "customers overlap across solutions. Value score = average of value to customer and value to us.", fontsize=7, color=style.GREY)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


STAGE_COLOURS = {"Open": "#c6dbef", "Qualified": "#9ecae1", "Committed": "#4292c6", "Built": "#08519c",
                 "Sold": "#08306b", "Declined": "#bdbdbd"}


def stage_funnel(rows, path):
    """Stacked bars: requests per stage for each solution, in the recommended order."""
    style.apply_style()
    rows = list(reversed(rows))
    fig, ax = plt.subplots(figsize=(10, 6))
    stages = ["Open", "Qualified", "Committed", "Built", "Sold", "Declined"]
    left = [0] * len(rows)
    for st in stages:
        vals = [r["stages"][st] for r in rows]
        ax.barh([r["name"] for r in rows], vals, left=left, color=STAGE_COLOURS[st], edgecolor="white",
                label=st, hatch="//" if st == "Declined" else None)
        for i, v in enumerate(vals):
            if v >= 2:
                ax.text(left[i] + v / 2, i, str(v), ha="center", va="center", fontsize=7,
                        color="white" if st in ("Committed", "Built", "Sold") else "black")
        left = [a + b for a, b in zip(left, vals)]
    total = sum(sum(r["stages"].values()) for r in rows)
    late = sum(r["stages"]["Built"] + r["stages"]["Sold"] for r in rows)
    open_q = sum(r["stages"]["Open"] + r["stages"]["Qualified"] for r in rows)
    ax.set_title(f"{open_q} of {total} requests are still Open or Qualified; only {late} reached Built or Sold", pad=12)
    ax.set_xlabel("Number of requests (all stages, all customers)")
    ax.set_ylabel("")
    ax.legend(ncol=6, loc="lower center", bbox_to_anchor=(0.4, -0.2), frameon=False, fontsize=8)
    fig.text(0.01, 0.005, "Solutions in recommended order, best at the top. Declined requests shown hatched.",
             fontsize=7, color=style.GREY)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)


def grid_counts(requests, path):
    """Request counts per grid cell (effort by value to customer): the request-level view without hidden overlap."""
    style.apply_style()
    counts = {}
    for r in requests:
        counts[(r["effort"], r["value_to_customer"])] = counts.get((r["effort"], r["value_to_customer"]), 0) + 1
    fig, ax = plt.subplots(figsize=(6.5, 5))
    mx = max(counts.values())
    for e in range(1, 6):
        for v in range(1, 6):
            n = counts.get((e, v), 0)
            shade = 0.08 + 0.8 * n / mx
            ax.add_patch(plt.Rectangle((e - 0.5, v - 0.5), 1, 1, facecolor=matplotlib.cm.Blues(shade) if n else "#f7f7f7",
                                       edgecolor="white", lw=2))
            ax.text(e, v, str(n) if n else "", ha="center", va="center", fontsize=11,
                    color="white" if shade > 0.5 else "black")
    ax.set_xlim(0.5, 5.5)
    ax.set_ylim(0.5, 5.5)
    ax.set_xlabel("Build effort of the solution (1 = small, 5 = large)")
    ax.set_ylabel("Value to the customer (1-5)")
    busiest = max(counts.values())
    ax.set_title(f"All {len(requests)} requests fall on 25 grid cells; the busiest holds {busiest}", pad=12)
    ax.tick_params(length=0)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)

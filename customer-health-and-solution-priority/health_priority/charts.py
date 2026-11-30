"""Charts. Each chart has one message and a title that states the finding."""
import matplotlib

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


def health_heatmap(scores, customers, accounts, rows, months, path):
    """Customers by month, coloured by band, with a letter in each cell and * for silent decline."""
    style.apply_style()
    fig, ax = plt.subplots(figsize=(10.5, 0.26 * len(rows) + 2.6))
    for i, cid in enumerate(rows):
        for j, m in enumerate(months):
            r = scores[cid].get(m)
            if r is None:
                ax.add_patch(plt.Rectangle((j, i), 1, 1, facecolor="#f2f2f2", edgecolor="white", lw=1))
                continue
            ax.add_patch(plt.Rectangle((j, i), 1, 1, facecolor=style.BAND_COLOURS[r["band"]],
                                       edgecolor="white", lw=1))
            txt = style.BAND_LETTERS[r["band"]] + ("*" if r["silent_decline"] else "")
            ax.text(j + 0.5, i + 0.52, txt, ha="center", va="center", fontsize=6.5,
                    color="black" if r["band"] == "amber" else "white")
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
    ax.set_title("Health turns red months before customers leave", pad=34)
    ax.legend(handles=[Patch(color=style.BAND_COLOURS["green"], label="G  green (70+)"),
                       Patch(color=style.BAND_COLOURS["amber"], label="A  amber (55-69)"),
                       Patch(color=style.BAND_COLOURS["red"], label="R  red (under 55)"),
                       Patch(color="#f2f2f2", label="no data (not yet a customer, or already left)"),
                       Line2D([], [], color="none", label="*  silent decline flag")],
              loc="upper center", bbox_to_anchor=(0.4, -0.01), ncol=3, frameon=False, fontsize=8)
    fig.text(0.01, 0.005, "Rows: current at-risk customers, customers that left, and the largest by ARR. "
             "Label shows ARR (EUR).", fontsize=7, color=style.GREY)
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)

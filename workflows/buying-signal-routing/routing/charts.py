"""Charts. PNG bytes can differ between matplotlib versions. The text reports do not."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

INK, TEAL, GREY = "#222222", "#1f6f8b", "#8a8a8a"


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(colors=INK)
    ax.yaxis.grid(True, color="#e6e6e6")
    ax.set_axisbelow(True)


def volume_chart(table, path):
    rows = [r for r in table["rows"] if r["stage"] != "digest"]
    labels = ["Matched\n(today)", "After\ndedupe", "After\nsuppression", "After\nscoring", "After the cap\n(individual)"]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    x = range(len(rows))
    bars = ax.bar([i - 0.2 for i in x], [r["mean"] for r in rows], 0.4, color=TEAL, label="Mean per rep per day")
    ax.bar([i + 0.2 for i in x], [r["p95"] for r in rows], 0.4, color=GREY, label="95th percentile rep-day")
    for b, r in zip(bars, rows):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.08, f"{r['mean']:.2f}", ha="center", fontsize=8, color=INK)
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel("Items per rep per day")
    first, last = rows[0]["mean"], rows[-1]["mean"]
    ax.set_title(f"Items per rep per day fall from {first:.2f} to {last:.2f} on average", loc="left", fontsize=11, color=INK)
    ax.legend(frameon=False, fontsize=8)
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def distribution_chart(table, path):
    rows = {r["stage"]: r for r in table["rows"]}
    fig, ax = plt.subplots(figsize=(8, 4.2))
    n = table["rep_days"]
    labels = ["0", "1", "2", "3", "4", "5", "6 or more"]
    for off, key, color, name in ((-0.2, "matched", GREY, "Matched (today)"), (0.2, "instant", TEAL, "After the cap: individual alerts")):
        ax.bar([i + off for i in range(7)], [100 * rows[key]["dist"].get(i, 0) / n for i in range(7)], 0.4, color=color, label=name)
    ax.set_xticks(range(7))
    ax.set_xticklabels(labels)
    ax.set_xlabel("Items on one rep-day")
    ax.set_ylabel("Share of rep-days (%)")
    ax.set_title("Share of rep-days by number of items, before and after", loc="left", fontsize=11, color=INK)
    ax.legend(frameon=False, fontsize=8)
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def backtest_chart(groups, path, order):
    fig, ax = plt.subplots(figsize=(8, 4.2))
    for i, name in enumerate(order):
        g = groups[name]
        ax.errorbar(i, 100 * g["rate"], yerr=[[100 * (g["rate"] - g["ci"][0])], [100 * (g["ci"][1] - g["rate"])]], fmt="o", color=TEAL, capsize=4,
                    label="Alerted accounts, 95% interval" if i == 0 else None)
        ax.plot(i, 100 * g["matched_rate"], "D", color=GREY, label="Comparable accounts, not alerted" if i == 0 else None)
        ax.text(i, 100 * g["ci"][1] + 1.5, f"n={g['units']}\np={g['p_value']:.4f}", ha="center", fontsize=7, color=INK)
    ax.set_xticks(range(len(order)))
    ax.set_xticklabels(order, fontsize=8)
    ax.set_ylabel("Opened a new deal within 60 days (%)")
    ax.set_ylim(0, 100)
    ax.set_title("Alerted accounts against comparable accounts, by trigger type", loc="left", fontsize=11, color=INK)
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def cap_chart(rows, path):
    fig, ax = plt.subplots(figsize=(6, 3.6))
    ax.bar([str(r["cap"]) for r in rows], [100 * r["digest_share"] for r in rows], color=TEAL)
    for i, r in enumerate(rows):
        ax.text(i, 100 * r["digest_share"] + 0.4, f"{r['digest']}", ha="center", fontsize=8, color=INK)
    ax.set_xlabel("Daily cap per rep")
    ax.set_ylabel("Alerts sent as a digest item (%)")
    ax.set_title("Share of alerts that overflow into the digest, by cap", loc="left", fontsize=11, color=INK)
    _style(ax)
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)

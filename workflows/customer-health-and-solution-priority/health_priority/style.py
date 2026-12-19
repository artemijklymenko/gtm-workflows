"""Shared chart style: restrained, colourblind-safe, no decoration."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

TOO_NEW_COLOUR = "#c9c9d6"   # neutral grey-lilac, hatched in charts, so it is not mistaken for a band or for no data
BAND_COLOURS = {"green": "#3b78b5", "amber": "#f0c04a", "red": "#c23b22", "too_new": TOO_NEW_COLOUR}  # blue / yellow / vermillion
BAND_LETTERS = {"green": "G", "amber": "A", "red": "R", "too_new": "N"}
GREY = "#6b6b6b"
LIGHT_GREY = "#d9d9d9"


def apply_style():
    """Set plain defaults once."""
    plt.rcParams.update({
        "font.size": 10, "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": GREY,
        "axes.labelcolor": "#222222", "xtick.color": "#222222", "ytick.color": "#222222",
        "figure.facecolor": "white", "axes.facecolor": "white", "savefig.dpi": 150,
    })


def eur(value, _pos=None):
    """Format EUR with thousands separator, e.g. EUR 1,250,000 -> '1.25m' style kept simple."""
    if abs(value) >= 1_000_000:
        return f"EUR {value / 1_000_000:.2f}m"
    if abs(value) >= 1_000:
        return f"EUR {value / 1_000:,.0f}k"
    return f"EUR {value:,.0f}"

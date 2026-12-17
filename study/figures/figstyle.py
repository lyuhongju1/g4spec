"""Shared look for the paper's figures, in the manner of standard physics-journal matplotlib figures.
Computer Modern text and math, closed axes box, no grid, frameless legends, muted categorical colours."""
import matplotlib.pyplot as plt

TEAL, ORANGE, GREEN, PURPLE, GOLD = "#2b7a8b", "#ee6a1c", "#4e8a1e", "#b27cf2", "#f6b10f"
INK, INK2, GRID, PALE = "#000000", "#333333", "#d9d9d9", "#cfcfcf"
BLUE, AQUA = TEAL, GREEN  # names kept by the plotting scripts

plt.rcParams.update({
    "font.family": "serif", "font.serif": ["cmr10", "Computer Modern Roman", "DejaVu Serif"],
    "mathtext.fontset": "cm", "axes.formatter.use_mathtext": True, "axes.unicode_minus": False,
    "font.size": 9, "axes.labelsize": 9.5, "axes.titlesize": 9, "xtick.labelsize": 8.5, "ytick.labelsize": 8.5,
    "legend.fontsize": 8, "legend.frameon": False,
    "axes.edgecolor": INK, "axes.labelcolor": INK, "axes.linewidth": 0.8, "text.color": INK,
    "xtick.color": INK, "ytick.color": INK, "xtick.direction": "out", "ytick.direction": "out",
    "xtick.major.size": 3.5, "ytick.major.size": 3.5, "xtick.minor.size": 2, "ytick.minor.size": 2,
    "axes.spines.top": True, "axes.spines.right": True, "axes.grid": False, "axes.axisbelow": True,
    "savefig.bbox": "tight", "savefig.dpi": 200, "pdf.fonttype": 42,
})

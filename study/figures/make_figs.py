"""Figures for the g4spec paper. Run with .venv-ana:  python -I make_figs.py
Palette: blue, orange, aqua; every series is labeled in text."""
import json, pathlib
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = pathlib.Path(__file__).parent
EXP = HERE.parent / "exp5_agents"
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.6,
                     "axes.axisbelow": True, "legend.frameon": False, "savefig.bbox": "tight", "pdf.fonttype": 42})


def bars(ax, groups, series, colors, labels, fmt="{:.0f}", width=0.26, gap=0.02):
    x = np.arange(len(groups))
    for i, (vals, c, lab) in enumerate(zip(series, colors, labels)):
        pos = x + (i - (len(series) - 1) / 2) * (width + gap)
        ax.bar(pos, vals, width, color=c, label=lab, edgecolor="white", linewidth=1.0)
        for p, v in zip(pos, vals):
            ax.text(p, v + 1.5, fmt.format(v), ha="center", va="bottom", fontsize=7, color=INK2)
    ax.set_xticks(x, groups)


# Figure 1: curved-contact detection by depth band (Exp 1, untouched evaluation set)
fig, ax = plt.subplots(figsize=(4.6, 2.6))
bands = ["1-10 µm", "10-100 µm", "0.1-1 mm"]
det = {"g4spec validation": [36 / 36, 54 / 54, 54 / 54], "Geant4, 10 000 points": [29 / 36, 53 / 54, 54 / 54],
       "Geant4, 1000 points": [13 / 36, 45 / 54, 54 / 54]}
bars(ax, bands, [100 * np.array(v) for v in det.values()], [BLUE, ORANGE, AQUA], list(det))
ax.set_ylim(0, 112); ax.set_ylabel("Overlaps found (%)"); ax.set_xlabel("Overlap depth")
ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=3, fontsize=7.5, handlelength=1.2, columnspacing=1.0)
fig.savefig(HERE / "fig_overlap_detection.pdf"); plt.close(fig)

# Figure 2: result shift caused by each silent geometry mistake (Exp 4)
fig, ax = plt.subplots(figsize=(4.6, 2.2))
cases = ["Scintillator 1 mm\ninto lead", "NaI crystal beside\nits can", "Si sensor beside\nits module",
         "Crystal pitch\n0.5 mm too small"]
shift = [-17.9, -100.0, -100.0, 0.05]
y = np.arange(len(cases))[::-1]
ax.barh(y, shift, 0.55, color=BLUE, edgecolor="white")
for yy, s in zip(y, shift):
    ax.text(s - 2 if s < 0 else s + 2, yy, f"{s:+.2f}%" if abs(s) < 1 else f"{s:+.0f}%",
            va="center", ha="right" if s < 0 else "left", fontsize=8, color=INK)
ax.set_yticks(y, cases); ax.axvline(0, color=INK2, lw=0.8)
ax.set_xlim(-118, 12); ax.set_xlabel("Change in the reported quantity (%)")
ax.grid(axis="x", color=GRID, lw=0.6); ax.grid(axis="y", visible=False)
fig.savefig(HERE / "fig_silent_errors.pdf"); plt.close(fig)

# Figure 3: agent outcomes per model and arm (Exp 5, 6 and 8 pooled per model)
rows = []
for d in ("main", "main_h", "main_oa/partA", "main_oa/partB"):
    rows += json.load(open(EXP / d / "graded.json"))
models = [("claude-opus-5-5", "Opus 5.5"), ("claude-sonnet-5-5", "Sonnet 5.5"), ("claude-haiku-5-5", "Haiku 5.5"),
          ("qwen/qwen3.6-27b", "Qwen3.6-27B")]
fig, (a1, a2) = plt.subplots(1, 2, figsize=(7.4, 2.6))
acc = {arm: [] for arm in ("raw", "g4spec")}; turns = {arm: [] for arm in ("raw", "g4spec")}
for m, _ in models:
    for arm in ("raw", "g4spec"):
        s = [r for r in rows if r["model"] == m and r["arm"] == arm]
        acc[arm].append(100 * sum(r["verdict"] == "correct" for r in s) / len(s))
        turns[arm].append(float(np.median([r["turns"] for r in s])))
names = [n for _, n in models]
bars(a1, names, [acc["raw"], acc["g4spec"]], [ORANGE, BLUE], ["raw geant4-pybind", "g4spec"], width=0.36)
a1.set_ylim(0, 112); a1.set_ylabel("Correct final answers (%)"); a1.set_title("(a) Accuracy", fontsize=9, loc="left")
bars(a2, names, [turns["raw"], turns["g4spec"]], [ORANGE, BLUE], ["raw geant4-pybind", "g4spec"], fmt="{:g}", width=0.36)
a2.set_ylim(0, 57); a2.set_ylabel("Median turns per run"); a2.set_title("(b) Effort", fontsize=9, loc="left")
for a in (a1, a2):
    a.tick_params(axis="x", labelsize=7.5)
a1.legend(loc="lower left", fontsize=8, bbox_to_anchor=(0, -0.38), ncol=2)
fig.tight_layout(); fig.savefig(HERE / "fig_agents.pdf"); plt.close(fig)
for arm in ("raw", "g4spec"):
    print(arm, "acc", [round(v, 1) for v in acc[arm]], "turns", turns[arm])
print("written", sorted(p.name for p in HERE.glob("*.pdf")))

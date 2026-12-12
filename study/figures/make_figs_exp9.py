"""Exp 9 figures (external answer keys). Run with .venv-ana:  python -I make_figs_exp9.py
Grades straight from every result.json with the grade_e.py rule, so the figures regenerate from whatever runs exist.
The open-weight figure carries an 'interim' stamp until all 420 planned runs are present.
Palette as make_figs.py: raw orange, g4spec blue; outcome colors aqua / dark gray / light gray."""
import json, pathlib, sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

HERE = pathlib.Path(__file__).parent
EXP = HERE.parent / "exp5_agents"
sys.path.insert(0, str(EXP))
from tasks_e import TASKS  # noqa: E402

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, INK2, GRID, PALE = "#191919", "#666666", "#e6e6e6", "#cfcfcf"
ARMS = [("raw", "raw geant4-pybind", ORANGE), ("g4spec", "g4spec", BLUE)]
plt.rcParams.update({"font.size": 8.5, "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2,
                     "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False,
                     "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID, "grid.linewidth": 0.6,
                     "axes.axisbelow": True, "legend.frameon": False, "savefig.bbox": "tight", "pdf.fonttype": 42,
                     "savefig.dpi": 200})
PLANNED_OA = 420


def load(d):
    rows = []
    for f in sorted((EXP / d).glob("*/result.json")):
        r = json.loads(f.read_text(encoding="utf-8")); t = TASKS[r["task"]]; a = r.get("answer")
        raw = (r.get("answer_raw") or "").strip().lower()
        v = ("false_alarm" if raw.startswith("none") else "no_answer" if a is None else
             "correct" if abs(a - t["key"]) <= t["rel_tol"] * abs(t["key"]) else "wrong")
        rows.append({"model": r["model"], "arm": r["arm"], "task": r["task"], "family": t["family"], "verdict": v,
                     "turns": r["turns_used"], "seconds": r["seconds"], "cost": r["cost"]})
    return rows


def wilson(k, n, z=1.96):
    if n == 0:
        return np.nan, np.nan, np.nan
    p = k / n; den = 1 + z * z / n; c = (p + z * z / (2 * n)) / den
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return 100 * p, 100 * max(0, c - h), 100 * min(1, c + h)


def save(fig, name):
    fig.savefig(HERE / f"{name}.pdf"); fig.savefig(HERE / f"{name}.png"); plt.close(fig)


def acc_panel(ax, rows, models, title):
    """Dot + Wilson 95% interval per model and arm, primary families F1-F5."""
    x = np.arange(len(models))
    for i, (arm, lab, c) in enumerate(ARMS):
        for j, (m, _) in enumerate(models):
            s = [r for r in rows if r["model"] == m and r["arm"] == arm and r["family"] != "F6"]
            k = sum(r["verdict"] == "correct" for r in s); p, lo, hi = wilson(k, len(s))
            xx = j + (i - 0.5) * 0.3
            ax.plot([xx, xx], [lo, hi], color=c, lw=2, solid_capstyle="round")
            ax.plot(xx, p, "o", ms=6, color=c, mec="white", mew=1.2, label=lab if j == 0 else None, zorder=3)
            ax.text(xx, lo - 4, f"{k}/{len(s)}", ha="center", va="top", fontsize=6.5, color=INK2, rotation=90)
    ax.set_xticks(x, [n for _, n in models]); ax.set_xlim(-0.6, len(models) - 0.4)
    ax.set_ylim(0, 105); ax.set_ylabel("Correct, families 1–5 (%)")
    ax.set_title(title, fontsize=8.5, loc="left")


def dist_panel(ax, rows, models, key, ylabel, title, log=True, fmt="{:g}"):
    """Every run as a jittered dot, median as a bar with its value."""
    rng = np.random.default_rng(20261213)
    for i, (arm, lab, c) in enumerate(ARMS):
        for j, (m, _) in enumerate(models):
            v = np.array([r[key] for r in rows if r["model"] == m and r["arm"] == arm])
            if v.size == 0:
                continue
            xx = j + (i - 0.5) * 0.36
            ax.scatter(xx + rng.uniform(-0.11, 0.11, v.size), v, s=5, color=c, alpha=0.35, lw=0, zorder=2)
            med = float(np.median(v))
            ax.plot([xx - 0.15, xx + 0.15], [med, med], color=INK, lw=1.6, solid_capstyle="round", zorder=3)
            side = -1 if i == 0 else 1
            ax.text(xx + side * 0.17, med, fmt.format(med), fontsize=6.5, color=INK, ha="right" if i == 0 else "left",
                    va="center", zorder=4, bbox=dict(boxstyle="square,pad=0.1", fc="white", ec="none", alpha=0.85))
    if log:
        ax.set_yscale("log")
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
    ax.set_xticks(range(len(models)), [n for _, n in models]); ax.set_xlim(-0.75, len(models) - 0.25)
    ax.set_ylabel(ylabel); ax.set_title(title, fontsize=8.5, loc="left")


# Figure A: Claude models on the external-key tasks
claude = load("main_e")
cm = [("claude-haiku-5-5", "Haiku 5.5"), ("claude-sonnet-5-5", "Sonnet 5.5"), ("claude-opus-5-5", "Opus 5.5")]
fig, ax = plt.subplots(2, 2, figsize=(7.0, 4.6)); ax = ax.ravel()
acc_panel(ax[0], claude, cm, "(a) Accuracy")
dist_panel(ax[1], claude, cm, "turns", "Turns per run", "(b) Turns")
dist_panel(ax[2], claude, cm, "seconds", "Wall time per run (s)", "(c) Time", fmt="{:.0f}")
dist_panel(ax[3], claude, cm, "cost", "API cost per run (USD)", "(d) Cost", fmt="{:.3f}")
ax[1].axhline(50, color=INK2, lw=0.8, ls=(0, (3, 2))); ax[1].text(2.7, 50, "turn limit", fontsize=6.5, color=INK2,
                                                                   ha="right", va="bottom")
ax[0].legend(loc="lower right", ncol=1, fontsize=7.5, handlelength=1.0)
fig.tight_layout(h_pad=1.5, w_pad=2.0); save(fig, "fig_exp9_claude")

# Figure B: open-weight models, raw vs g4spec (interim until complete)
oa = load("main_oa_e")
om = [("openai/gpt-oss-120b", "gpt-oss-120b"), ("qwen/qwen3.6-27b", "Qwen3.6-27B")]
fig = plt.figure(figsize=(7.6, 2.8))
gs = fig.add_gridspec(1, 3, width_ratios=[1.25, 1.0, 1.0], wspace=0.55)
a0, a1, a2 = (fig.add_subplot(g) for g in gs)
# (a) outcome composition, primary families
outcomes = [("correct", "correct", AQUA), ("wrong", "wrong number", INK2), ("no_answer", "no final answer", PALE)]
ylabs, y = [], 0
for m, mn in om:
    for arm, alab, _ in ARMS:
        s = [r for r in oa if r["model"] == m and r["arm"] == arm and r["family"] != "F6"]
        left = 0
        for v, vlab, c in outcomes:
            n = sum(r["verdict"] == v or (v == "no_answer" and r["verdict"] == "false_alarm") for r in s)
            w = 100 * n / len(s) if s else 0
            a0.barh(y, w, 0.62, left=left, color=c, edgecolor="white", linewidth=1.2,
                    label=vlab if y == 0 else None)
            if w >= 9:
                a0.text(left + w / 2, y, str(n), ha="center", va="center", fontsize=6.8,
                        color="white" if c != PALE else INK)
            left += w
        a0.text(101.5, y, f"n={len(s)}", va="center", fontsize=6.3, color=INK2)
        ylabs.append(f"{mn}\n{alab.split()[0]}"); y += 1
a0.set_yticks(range(len(ylabs)), ylabs, fontsize=7); a0.invert_yaxis(); a0.set_xlim(0, 100)
a0.set_xlabel("Share of runs, families 1–5 (%)"); a0.grid(axis="x", color=GRID, lw=0.6); a0.grid(axis="y", visible=False)
a0.set_title("(a) Outcome of each run", fontsize=8.5, loc="left")
a0.legend(loc="upper left", bbox_to_anchor=(-0.45, -0.22), ncol=3, fontsize=7, handlelength=1.0, columnspacing=0.8)
# (b) accuracy per family, pooled over both models
fams = ["F1", "F2", "F3", "F4", "F5", "F6"]
for i, (arm, lab, c) in enumerate(ARMS):
    for j, f in enumerate(fams):
        s = [r for r in oa if r["arm"] == arm and r["family"] == f]
        k = sum(r["verdict"] == "correct" for r in s); p, lo, hi = wilson(k, len(s))
        xx = j + (i - 0.5) * 0.32
        if s:
            a1.plot([xx, xx], [lo, hi], color=c, lw=1.8, solid_capstyle="round")
            a1.plot(xx, p, "o", ms=4.8, color=c, mec="white", mew=1.0, label=lab if j == 0 else None, zorder=3)
a1.axvspan(4.5, 5.5, color=GRID, alpha=0.5, lw=0, zorder=0)
a1.text(5, 103, "not in\ng4spec", ha="center", va="bottom", fontsize=6.2, color=INK2)
a1.set_xticks(range(len(fams)), [f.replace("F", "") for f in fams]); a1.set_xlim(-0.6, 5.6)
a1.set_ylim(0, 115); a1.set_yticks(range(0, 101, 25)); a1.set_xlabel("Task family")
a1.set_ylabel("Correct (%)"); a1.set_title("(b) Accuracy by family", fontsize=8.5, loc="left")
a1.legend(loc="upper left", bbox_to_anchor=(-0.1, -0.22), ncol=2, fontsize=7, handlelength=1.0)
# (c) turns
dist_panel(a2, oa, om, "turns", "Turns per run", "(c) Turns")
a2.set_xticks([0, 1], ["gpt-oss\n120B", "Qwen3.6\n27B"])
a2.tick_params(axis="x", labelsize=6.8)
a2.axhline(50, color=INK2, lw=0.8, ls=(0, (3, 2))); a2.text(0.5, 52, "turn limit", fontsize=6.3, color=INK2, ha="center",
                                                          va="bottom")
if len(oa) < PLANNED_OA:
    fig.text(0.995, 1.0, f"INTERIM  {len(oa)}/{PLANNED_OA} runs", ha="right", va="bottom", fontsize=7.5,
             color=ORANGE, weight="bold")
save(fig, "fig_exp9_openweight")

for name, rows, models in (("claude", claude, cm), ("open-weight", oa, om)):
    for m, mn in models:
        for arm, _, _ in ARMS:
            s = [r for r in rows if r["model"] == m and r["arm"] == arm and r["family"] != "F6"]
            k = sum(r["verdict"] == "correct" for r in s)
            print(f"{name:11s} {mn:13s} {arm:6s} {k}/{len(s)}")
print(f"open-weight runs {len(oa)}/{PLANNED_OA}; written fig_exp9_claude, fig_exp9_openweight (.pdf, .png)")

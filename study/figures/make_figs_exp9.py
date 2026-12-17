"""Figures for the tasks with external answer keys. Run with .venv-ana:  python -I make_figs_exp9.py
Grades straight from every result.json with the grade_e.py rule, so the figures regenerate from whatever runs exist.
The open-weight figure adds the guide arm (exp10_guide), the arm without checks (exp11_nocheck) and the
corrected-template guide arm (exp12_template).
Style and palette from figstyle.py: raw orange, guide green, corrected guide gold, no checks purple, g4spec teal."""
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

sys.path.insert(0, str(HERE))
from figstyle import TEAL, ORANGE, GREEN, PURPLE, GOLD, INK, INK2, GRID, PALE, BLUE, AQUA  # noqa: E402
ARMS = [("raw", "raw geant4-pybind", ORANGE), ("g4spec", "G4spec", BLUE)]


def load(d, root=None):
    rows = []
    for f in sorted(((root or EXP) / d).glob("*/result.json")):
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
            xx = j + (i - 0.5) * 0.44
            ax.plot([xx, xx], [lo, hi], color=c, lw=2, solid_capstyle="round")
            ax.plot(xx, p, "o", ms=6, color=c, mec="white", mew=1.2, label=lab if j == 0 else None, zorder=3)
            ax.text(xx, lo - 0.8, f"{k}/{len(s)}", ha="center", va="top", fontsize=6.5, color=INK2)
    ax.set_xticks(x, [n for _, n in models]); ax.set_xlim(-0.6, len(models) - 0.4)
    ax.set_ylim(80, 102); ax.set_ylabel("Correct, families 1 to 5 (%)")
    ax.set_title(title, loc="left")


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
    ax.set_ylabel(ylabel); ax.set_title(title, loc="left")


# Figure A: Claude models on the external-key tasks
claude = load("main_e")
cm = [("claude-haiku-5-5", "Haiku 5.5"), ("claude-sonnet-5-5", "Sonnet 5.5"), ("claude-opus-5-5", "Opus 5.5")]
fig, ax = plt.subplots(2, 2, figsize=(7.0, 5.2)); ax = ax.ravel()
acc_panel(ax[0], claude, cm, "(a) Accuracy")
dist_panel(ax[1], claude, cm, "turns", "Turns per run", "(b) Turns")
dist_panel(ax[2], claude, cm, "seconds", "Wall time per run (s)", "(c) Time", fmt="{:.0f}")
dist_panel(ax[3], claude, cm, "cost", "API cost per run (USD)", "(d) Cost", fmt="{:.3f}")
ax[1].axhline(50, color=INK2, lw=0.8, ls=(0, (3, 2))); ax[1].set_ylim(top=80)
ax[1].text(2.7, 54, "turn limit", fontsize=6.5, color=INK2, ha="right", va="bottom")
h, l = ax[0].get_legend_handles_labels()
fig.legend(h, l, loc="upper center", bbox_to_anchor=(0.5, 1.03), ncol=2, fontsize=8, handlelength=1.0,
           columnspacing=2.0)
fig.tight_layout(h_pad=3.0, w_pad=3.5, rect=(0, 0, 1, 0.96)); save(fig, "fig_exp9_claude")

# Figure B: open-weight models, all five arms
ROOT = HERE.parent
oa = (load("main_oa_e") + load("exp10_guide/main_g", ROOT) + load("exp11_nocheck/main_n", ROOT)
      + load("exp12_template/main_t", ROOT))
om = [("openai/gpt-oss-120b", "gpt-oss-120b"), ("qwen/qwen3.6-27b", "Qwen3.6-27B")]
OA_ARMS = [("raw", "Raw", ORANGE), ("raw_guide", "Raw with guide", GREEN),
           ("raw_guide2", "Raw, corrected guide", GOLD),
           ("g4spec_nocheck", "G4spec, no checks", PURPLE), ("g4spec", "G4spec", BLUE)]
fig = plt.figure(figsize=(7.0, 6.5))
gs = fig.add_gridspec(2, 2, height_ratios=[1.15, 1.0], width_ratios=[1.0, 1.0], hspace=0.55, wspace=0.38)
a0 = fig.add_subplot(gs[0, :]); a1 = fig.add_subplot(gs[1, 0]); a2 = fig.add_subplot(gs[1, 1])
# (a) outcome composition, primary families
CORRECT = "#3d3d3d"
outcomes = [("correct", "correct", CORRECT), ("wrong", "wrong number", "#8c8c8c"), ("no_answer", "no final answer", PALE)]
ylabs, ypos, y = [], [], 0.7
heads = []
for mi, (m, mn) in enumerate(om):
    heads.append((y - 0.75, mn))
    for arm, alab, _ in OA_ARMS:
        s = [r for r in oa if r["model"] == m and r["arm"] == arm and r["family"] != "F6"]
        left = 0
        for v, vlab, c in outcomes:
            n = sum(r["verdict"] == v or (v == "no_answer" and r["verdict"] == "false_alarm") for r in s)
            w = 100 * n / len(s) if s else 0
            a0.barh(y, w, 0.7, left=left, color=c, edgecolor="none",
                    label=vlab if (mi == 0 and arm == "raw") else None)
            if w >= 6:
                a0.text(left + w / 2, y, str(n), ha="center", va="center", fontsize=7,
                        color="white" if c == CORRECT else INK)
            left += w
        ylabs.append(alab); ypos.append(y); y += 1
    if mi == 0:
        y += 1.1
for yh, mn in heads:
    a0.text(0.5, yh, mn, ha="left", va="center", fontsize=8, color=INK, weight="bold")
a0.set_ylim(y - 0.4, -0.5)
a0.set_yticks(ypos, ylabs, fontsize=7.5); a0.set_xlim(0, 100)
a0.set_xlabel("Share of the 96 runs per model and arm on families 1 to 5 (%)")
a0.set_title("(a) Outcome of each run", loc="left")
a0.legend(loc="lower right", bbox_to_anchor=(1.0, 1.0), ncol=3, fontsize=7.5, handlelength=1.0, columnspacing=1.2)
# (b) accuracy per family, pooled over both models
fams = ["F1", "F2", "F3", "F4", "F5", "F6"]
off = np.linspace(-0.32, 0.32, len(OA_ARMS))
for i, (arm, lab, c) in enumerate(OA_ARMS):
    for j, f in enumerate(fams):
        s = [r for r in oa if r["arm"] == arm and r["family"] == f]
        k = sum(r["verdict"] == "correct" for r in s); p, lo, hi = wilson(k, len(s))
        xx = j + off[i]
        if s:
            a1.plot([xx, xx], [lo, hi], color=c, lw=1.6, solid_capstyle="round")
            a1.plot(xx, p, "o", ms=4.4, color=c, mec="white", mew=0.9, label=lab if j == 0 else None, zorder=3)
a1.axvspan(4.5, 5.5, color=GRID, alpha=0.45, lw=0, zorder=0)
a1.text(5, 103, "not in\nG4spec", ha="center", va="bottom", fontsize=6.5, color=INK2)
a1.set_xticks(range(len(fams)), [f.replace("F", "") for f in fams]); a1.set_xlim(-0.6, 5.6)
a1.set_ylim(0, 118); a1.set_yticks(range(0, 101, 25)); a1.set_xlabel("Task family")
a1.set_ylabel("Correct, both models (%)"); a1.set_title("(b) Accuracy by family", loc="left")
# (c) turns, every run on all 35 tasks
rng = np.random.default_rng(20261213)
offc = np.linspace(-0.34, 0.34, len(OA_ARMS))
for i, (arm, lab, c) in enumerate(OA_ARMS):
    for j, (m, _) in enumerate(om):
        v = np.array([r["turns"] for r in oa if r["model"] == m and r["arm"] == arm])
        xx = j + offc[i]
        a2.scatter(xx + rng.uniform(-0.06, 0.06, v.size), v, s=4, color=c, alpha=0.35, lw=0, zorder=2)
        med = float(np.median(v))
        a2.plot([xx - 0.08, xx + 0.08], [med, med], color=INK, lw=1.6, solid_capstyle="round", zorder=3)
        a2.text(xx, 0.62, f"{med:g}", fontsize=6.5, color=INK, ha="center", va="center")
a2.set_yscale("log"); a2.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
a2.set_ylim(0.5, 90)
a2.axhline(50, color=INK2, lw=0.8, ls=(0, (3, 2)))
a2.text(1.45, 56, "turn limit", fontsize=6.5, color=INK2, ha="right", va="bottom")
a2.set_xticks([0, 1], ["gpt-oss-120b", "Qwen3.6-27B"]); a2.set_xlim(-0.5, 1.5)
a2.set_ylabel("Turns per run"); a2.set_title("(c) Turns", loc="left")
h, l = a1.get_legend_handles_labels()
fig.legend(h, l, loc="lower center", bbox_to_anchor=(0.5, -0.02), ncol=5, fontsize=7.5, handlelength=1.0, markerscale=1.5,
           columnspacing=1.0)
fig.subplots_adjust(left=0.13, right=0.98, top=0.94, bottom=0.12)
save(fig, "fig_exp9_openweight")

for m, mn in om:
    for arm, _, _ in OA_ARMS:
        s = [r for r in oa if r["model"] == m and r["arm"] == arm and r["family"] != "F6"]
        print(f"{mn:13s} {arm:15s} {sum(r['verdict'] == 'correct' for r in s)}/{len(s)}")
for arm, _, _ in OA_ARMS:
    s = [r for r in oa if r["arm"] == arm and r["family"] != "F6"]
    print("pooled", arm, sum(r["verdict"] == "correct" for r in s), len(s))

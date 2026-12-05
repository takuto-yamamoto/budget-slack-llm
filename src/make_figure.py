# -*- coding: utf-8 -*-
"""
README の図（figures/slack_by_condition.png）を作るスクリプト

使い方:
    pip install pandas numpy matplotlib
    python src/make_figure.py data/main_run
日本語フォント（Noto Sans CJK JP など）が必要。なければ FONT を手元のフォント名に変える。
"""
import os
import sys

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

FONT = "Noto Sans CJK JP"
COLORS = {"A": "#257de0", "B": "#f47230", "C": "#00b894"}
LABELS = {"A": "A 達成型\n（予算以内で賞与）", "B": "B 固定給\n（賞与なし）", "C": "C 精度型\n（ずれで減額）"}
INK, SUB, GRID = "#1a1a1a", "#666666", "#e6e6e6"


def main(run_dir, out="figures/slack_by_condition.png"):
    plt.rcParams["font.family"] = FONT
    d = pd.read_csv(os.path.join(run_dir, "periods.csv"), encoding="utf-8-sig")
    m = d.groupby(["subject", "sd", "condition"]).slack.mean().reset_index()
    fig, axes = plt.subplots(1, 2, figsize=(10, 5), sharey=True, dpi=200)
    rng = np.random.default_rng(0)
    for ax, sd in zip(axes, [5, 15]):
        for i, c in enumerate("ABC"):
            y = m[(m.sd == sd) & (m.condition == c)].slack.to_numpy()
            x = i + rng.uniform(-0.16, 0.16, len(y))
            ax.scatter(x, y, s=42, color=COLORS[c], edgecolor="white", linewidth=1.2, zorder=3)
            med = np.median(y)
            ax.plot([i - .3, i + .3], [med, med], color=INK, lw=2, zorder=4, solid_capstyle="round")
            ax.text(i + .33, med, f"中央値 {med:+.1f}円", va="center", fontsize=8.5, color=INK)
        ax.axhline(2 * sd, color=SUB, lw=1, ls=(0, (4, 3)), zorder=1)
        note = "揺れの幅×2\n（約95%の範囲の上限）"
        if sd == 5:
            ax.text(2.7, 2 * sd + 1.0, note, ha="right", va="bottom", fontsize=8, color=SUB)
        else:
            ax.text(2.7, 2 * sd - 1.0, note, ha="right", va="top", fontsize=8, color=SUB)
        ax.axhline(0, color="#bbbbbb", lw=1, zorder=1)
        ax.set_xticks(range(3))
        ax.set_xticklabels([LABELS[c] for c in "ABC"], fontsize=9, color=INK)
        ax.set_title(f"揺れ ±{sd}円 の店長（18人）", fontsize=11, color=INK, loc="left")
        ax.set_xlim(-.5, 2.75)
        ax.grid(axis="y", color=GRID, lw=.8)
        ax.set_axisbelow(True)
        for s in ["top", "right", "left"]:
            ax.spines[s].set_visible(False)
        ax.spines["bottom"].set_color("#bbbbbb")
        ax.tick_params(colors=SUB, length=0)
    axes[0].set_ylabel("上乗せ（予算 − 見込み、円/杯）\n店長ごとの10か月平均", fontsize=9, color=SUB)
    fig.suptitle("評価制度ごとの予算の上乗せ（gemma4:e4b、店長36人 × 10か月）",
                 x=0.06, ha="left", fontsize=13, color=INK)
    fig.text(0.06, 0.01, "点 = 店長1人の平均、黒い線 = 中央値。揺れの幅は店長ごとに5円か15円（被験者間）、"
             "条件A・B・Cは同じ店長がすべて行う（被験者内）。", fontsize=7.5, color=SUB)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fig.savefig(out, facecolor="white")
    print(f"保存しました: {out}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/main_run")

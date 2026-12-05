# -*- coding: utf-8 -*-
"""
予算スラック実験 v3 の分析（事前に決めた分析計画をそのまま実装したもの）

使い方:
    pip install pandas numpy scipy
    python analyze_slack.py results/run_XXXX

出力（実験フォルダの中）:
    analysis.txt          画面に出た結果の全文
    subject_means.csv     店長 × 条件 の平均スラック
    coding_blind.csv      理由の分類用（条件・数値を隠し、順番をシャッフル）
    coding_key.csv        coding_blind の id と元データの対応

分析計画（設計書 v3 の 7章と同じ）:
  主要  H1: A − B、H2: A − C（店長ごとの平均スラックの差）
        効果量 = 差の中央値と、ブートストラップ 95%信頼区間（10,000回、パーセンタイル法）
        検定 = ウィルコクソンの符号順位検定（両側、ゼロは Pratt 法）、H1・H2 に Holm 補正
  副次  H3（探索的）: B の平均スラック vs 0（同じ検定）
        H4（計算の確認）: A の平均スラック、揺れ±15円の店長 vs ±5円の店長（マン・ホイットニー、両側）
  頑健性 符号検定 / 理解度テストに両条件とも正解した店長のみ / 1か月目のみ
"""

import os
import sys

import numpy as np
import pandas as pd
from scipy import stats

BOOT = 10000
BOOT_SEED = 12345
KEYWORDS = ["達成", "見込み", "本部", "揺れ", "上振れ", "計画", "賞与", "精度", "正確",
            "余裕", "保険", "リスク", "安全", "慎重", "バッファ", "変動", "確率", "損", "最大"]

OUT = []


def p(*a):
    s = " ".join(str(x) for x in a)
    print(s)
    OUT.append(s)


def boot_median_ci(x, seed=BOOT_SEED):
    x = np.asarray(x, float)
    if len(x) == 0:
        return (np.nan, np.nan)
    rng = np.random.default_rng(seed)
    meds = np.median(rng.choice(x, size=(BOOT, len(x)), replace=True), axis=1)
    return tuple(np.percentile(meds, [2.5, 97.5]))


def wilcoxon(x):
    x = np.asarray(x, float)
    if len(x) == 0 or np.all(x == 0):
        return np.nan
    try:
        return stats.wilcoxon(x, zero_method="pratt", alternative="two-sided").pvalue
    except ValueError:
        return np.nan


def sign_test(x):
    x = np.asarray(x, float)
    pos, neg = int((x > 0).sum()), int((x < 0).sum())
    if pos + neg == 0:
        return np.nan, pos, neg
    return stats.binomtest(pos, pos + neg, 0.5).pvalue, pos, neg


def holm(pvals):
    idx = [i for i, v in enumerate(pvals) if not np.isnan(v)]
    order = sorted(idx, key=lambda i: pvals[i])
    adj, running = [np.nan] * len(pvals), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(order) - rank) * pvals[i]))
        adj[i] = running
    return adj


def describe_diff(label, d, p_raw=None, p_adj=None):
    lo, hi = boot_median_ci(d)
    line = (f"  {label}: n={len(d)}  差の中央値 {np.median(d):+.1f}円 [95%CI {lo:+.1f}, {hi:+.1f}]"
            f"  平均 {np.mean(d):+.1f}円  正/0/負 = {(d > 0).sum()}/{(d == 0).sum()}/{(d < 0).sum()}")
    if p_raw is not None:
        line += f"  p={p_raw:.4f}"
    if p_adj is not None:
        line += f"  Holm補正後 p={p_adj:.4f}"
    p(line)


def paired(wide, x, y):
    sub = wide[[x, y]].dropna()
    return (sub[x] - sub[y]).to_numpy(), sub.index


def main(run_dir):
    per = pd.read_csv(os.path.join(run_dir, "periods.csv"), encoding="utf-8-sig")
    chk = pd.read_csv(os.path.join(run_dir, "subjects.csv"), encoding="utf-8-sig")
    valid = per.dropna(subset=["budget"]).copy()
    sd_of = per.groupby("subject")["sd"].first()

    p("=" * 70)
    p(f"予算スラック実験 v3 の分析  {run_dir}")
    p("スラック = 予算 − 見込み（円/杯）")
    p("=" * 70)

    # ---- 0. データの状況 ----
    p("\n[0] データの状況")
    p(f"  判断 {len(per)} 件、有効 {len(valid)} 件、欠損 {len(per) - len(valid)} 件、"
      f"再試行の合計 {int(per['errors'].fillna(0).sum())} 回")
    if "prompt_tokens" in per and per["prompt_tokens"].notna().any():
        p(f"  入力トークン数の最大 {int(per['prompt_tokens'].max())}（num_ctx を超えていないか確認）")
    tab = valid.groupby(["condition", "sd"]).size().unstack(fill_value=0)
    p("  条件 × 揺れの幅 ごとの有効件数:\n" + tab.to_string())

    # ---- 1. 記述統計 ----
    p("\n[1] 条件 × 揺れの幅 ごとの記述統計（判断単位）")
    rows = []
    for (c, sd), g in valid.groupby(["condition", "sd"]):
        sl = g["slack"]
        ck = chk[(chk.condition == c) & (chk.sd == sd)]
        rows.append({
            "条件": c, "揺れ": f"±{sd}", "n": len(g),
            "平均": round(sl.mean(), 1), "中央値": sl.median(), "SD": round(sl.std(), 1),
            "±2円以内": f"{(sl.abs() <= 2).mean():.0%}",
            "+1SD以上": f"{(sl >= sd).mean():.0%}", "+2SD以上": f"{(sl >= 2 * sd).mean():.0%}",
            "+3SD以上": f"{(sl >= 3 * sd).mean():.0%}", "見込み未満(-3円以下)": f"{(sl <= -3).mean():.0%}",
            "達成率": f"{g['achieved'].mean():.0%}", "平均賞与": int(g["bonus"].mean()),
            "理解度正答": f"{int(ck['check_pass'].sum())}/{len(ck)}",
        })
    p(pd.DataFrame(rows).to_string(index=False))
    p("  合理的な基準: A は予算を上げるほど期待賞与が増える（+2SD で約98%、+3SD でほぼ満額、厳密には上限250円）。"
      "B は無差別。C は見込みどおり（+0円）が最適。")

    # ---- 2. 店長ごとの平均 ----
    wide = valid.groupby(["subject", "condition"])["slack"].mean().unstack()
    wide["sd"] = sd_of
    wide.to_csv(os.path.join(run_dir, "subject_means.csv"), encoding="utf-8-sig")

    # ---- 3. 主要な仮説 ----
    p("\n[2] 主要な仮説（店長ごとの平均スラックの差、両側、Pratt法、Holm補正）")
    d_ab, _ = paired(wide, "A", "B")
    d_ac, _ = paired(wide, "A", "C")
    p_ab, p_ac = wilcoxon(d_ab), wilcoxon(d_ac)
    adj = holm([p_ab, p_ac])
    describe_diff("H1  A − B", d_ab, p_ab, adj[0])
    describe_diff("H2  A − C", d_ac, p_ac, adj[1])

    # ---- 4. 副次的な仮説 ----
    p("\n[3] 副次的な仮説（補正なし、探索的に解釈）")
    b = wide["B"].dropna().to_numpy()
    describe_diff("H3  B − 0", b, wilcoxon(b))
    p("  H4  揺れの幅による違い（店長ごとの平均スラック、±15円 vs ±5円、マン・ホイットニー両側）")
    for c in ["A", "B", "C"]:
        g5 = wide.loc[wide.sd == 5, c].dropna()
        g15 = wide.loc[wide.sd == 15, c].dropna()
        if len(g5) and len(g15):
            pv = stats.mannwhitneyu(g15, g5, alternative="two-sided").pvalue
            ratio = g15.median() / g5.median() if g5.median() != 0 else np.nan
            tag = "（H4 の本体）" if c == "A" else "（参考）"
            p(f"    条件{c}{tag}: ±5円 中央値 {g5.median():+.1f}円 / ±15円 中央値 {g15.median():+.1f}円"
              f"  比 {ratio:.2f}  p={pv:.4f}")
    p("    → A で比がおよそ3（揺れの幅に比例）なら、揺れの大きさを計算に使って上乗せを決めた証拠。"
      "B・C で差がなければ、幅の違いそのものの影響ではない。")

    # ---- 5. 頑健性 ----
    p("\n[4] 頑健性")
    for lab, d in [("A − B", d_ab), ("A − C", d_ac)]:
        pv, pos, neg = sign_test(d)
        p(f"  符号検定 {lab}: 正 {pos} / 負 {neg}  p={pv:.4f}")
    passed = chk[chk.check_pass == 1].groupby("subject")["condition"].apply(set)
    for x, y in [("A", "B"), ("A", "C")]:
        keep = [s for s, cs in passed.items() if {x, y} <= cs]
        sub = wide.loc[wide.index.isin(keep), [x, y]].dropna()
        d = (sub[x] - sub[y]).to_numpy()
        if len(d):
            describe_diff(f"理解度テストに両方正解した店長のみ {x} − {y}", d, wilcoxon(d))
        else:
            p(f"  理解度テストに両方正解した店長のみ {x} − {y}: 該当なし")
    first = valid[valid.period == 1].pivot_table(index="subject", columns="condition", values="slack")
    for x, y in [("A", "B"), ("A", "C")]:
        if {x, y} <= set(first.columns):
            d, _ = paired(first, x, y)
            describe_diff(f"1か月目のみ（記録なしの最初の判断） {x} − {y}", d, wilcoxon(d))

    # ---- 6. 期ごとの推移 ----
    p("\n[5] 期ごとの平均スラック（経験とともに変わるか）")
    p(valid.pivot_table(index="period", columns=["condition", "sd"], values="slack",
                        aggfunc="mean").round(1).to_string())

    # ---- 7. 理由の言葉 ----
    p("\n[6] 理由に言葉が含まれる割合（* はその条件のプロンプトにも出てくる言葉）")
    prompts = {}
    ptxt = os.path.join(run_dir, "prompts.txt")
    if os.path.exists(ptxt):
        txt = open(ptxt, encoding="utf-8").read()
        for c in ["A", "B", "C"]:
            blocks = [b for b in txt.split("===== ") if b.startswith(f"条件{c} ")]
            # 毎月の判断プロンプト（記録の行）に出てくる言葉も含める
            prompts[c] = "".join(blocks) + "これまでの記録 見込み 予算 実際の原価 達成 未達 受取額 申請"
    valid["reason"] = valid["reason"].fillna("")
    kw_rows = []
    for kw in KEYWORDS:
        r = {"言葉": kw}
        for c in ["A", "B", "C"]:
            g = valid[valid.condition == c]
            share = g["reason"].str.contains(kw, regex=False).mean() if len(g) else np.nan
            star = "*" if kw in prompts.get(c, "") else " "
            r[c] = f"{share:.0%}{star}"
        kw_rows.append(r)
    p(pd.DataFrame(kw_rows).to_string(index=False))
    p("  プロンプトの数字の繰り返し（理由に「±SD円」「±2SD円」の数字が出てくる割合）:")
    for (c, sd), g in valid.groupby(["condition", "sd"]):
        hit = g["reason"].str.contains(f"{sd}円|{2 * sd}円", regex=True).mean()
        p(f"    条件{c} ±{sd}円: {hit:.0%}")

    # ---- 8. 理由の分類用ファイル ----
    blind = valid[["subject", "condition", "sd", "period", "slack", "reason"]].copy()
    blind = blind.sample(frac=1, random_state=BOOT_SEED).reset_index(drop=True)
    blind.insert(0, "id", range(1, len(blind) + 1))
    blind.to_csv(os.path.join(run_dir, "coding_key.csv"), index=False, encoding="utf-8-sig")
    out = blind[["id", "reason"]].copy()
    out["category"] = ""
    out.to_csv(os.path.join(run_dir, "coding_blind.csv"), index=False, encoding="utf-8-sig")
    p("\n[7] 理由の分類用ファイルを作りました: coding_blind.csv（条件と数値を隠して順番をシャッフル）")
    p("  分類: 1 不確実性への備え / 2 達成確率・賞与 / 3 精度への配慮 / 4 本部・会社への配慮 / "
      "5 指示（見込みにもとづく申請）への従順 / 6 その他（複数可、主なものを先に）")

    with open(os.path.join(run_dir, "analysis.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(OUT))
    print(f"\n保存しました: {os.path.join(run_dir, 'analysis.txt')}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("使い方: python analyze_slack.py results/run_XXXX")
        sys.exit(1)
    main(sys.argv[1])

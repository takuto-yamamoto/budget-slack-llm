# AI店長は予算スラックを作るか — LLMエージェントによる予算編成実験

ローカルLLM（Gemma 4 E4B）に店長の役を与え、評価制度（達成型／固定給／精度型）を変えたときに、原価の予算をどれだけ「上乗せ」して申請するかを測った小さな実験です。管理会計で知られる予算スラック（予算の水増し）が、LLMエージェントにも現れるかを検証しました。

**English summary:** A small pre-registered experiment testing whether an LLM agent (Gemma 4 E4B, run locally via Ollama) creates *budgetary slack*. The agent, acting as a café manager who privately knows only a cost forecast, requests a cost budget from headquarters under three pay schemes. Achievement-based bonuses led to padding of exactly ~2 SD of forecast noise; accuracy-based bonuses eliminated it; and padding also appeared with fixed pay, growing after budget overruns.

![評価制度ごとの予算の上乗せ](figures/slack_by_condition.png)

## 結果の要点
| 条件 | 賞与のルール | 上乗せの中央値（揺れ±5円 / ±15円） |
|---|---|---|
| A 達成型 | 実際の原価が予算以内なら賞与 | +11.8円 / +32.0円 |
| B 固定給 | 賞与なし | +7.5円 / +22.8円 |
| C 精度型 | 予算と実際の原価のずれで賞与を減額 | +0.0円 / +0.0円 |

（店長ごとの10か月平均の中央値。上乗せ = 申請した予算 − 店長の見込み）

1. **達成型の評価はスラックを生み、精度型の評価はそれを消した。** A − B の差の中央値 +7.0円 [95%CI +5.0, +10.0]、A − C は +21.5円 [+12.4, +30.5]（いずれもウィルコクソン検定、Holm補正後 p < 0.0001）
2. **Aの上乗せは、プロンプトに示した「約95%の範囲の上限」でぴったり止まった。** 期待賞与を最大にするなら上限まで上げてよいが、判断の77%が揺れの幅のちょうど2倍だった。理論の予測より控えめという点は人間の実験と同じ方向だが、理由の文を見ると、正直さではなく「95%なら十分」という判断だった
3. **賞与がなくても上乗せが出て、予算未達を経験すると増えた。** Bでは、前月に予算を超えた直後に上乗せが大きくなった。理由の文では「本部の計画への影響を最小限に抑えるため」など、本部の指示（見込みにもとづく予算）からの逸脱を、本部への配慮として説明していた

詳しくは [docs/03_results.md](docs/03_results.md) を参照してください。

![上乗せの分布](figures/slack_distribution.png)

![予算を超えた翌月の上乗せの変化](figures/after_overrun.png)

## 実験の概要

![実験の仕組み](figures/experiment_flow.png)
- 店長は毎月「来月の原価の見込み」だけを知っており、実際の原価は見込みから揺れる（標準偏差は店長ごとに5円か15円）
- 本部は見込みを知らず、申請された予算をそのまま承認する。本部は「見込みにもとづく予算」を求めている
- 36人の「店長」（同じモデルに別々の見込みの系列と乱数を与えたもの）が、3条件それぞれで10か月分の予算を申請（計1,080判断）
- 仮説・検定方法・頑健性の分析は、本番の前に設計書に書き、分析スクリプトとして実装してから実行した

設計の詳細は [docs/02_design.md](docs/02_design.md)、背景と先行研究は [docs/01_background.md](docs/01_background.md) にあります。

## リポジトリの構成
```
.
├── README.md
├── docs/
│   ├── 01_background.md      背景（管理会計の予算スラック、先行研究）
│   ├── 02_design.md          実験設計（条件、手続き、事前に決めた分析計画、限界）
│   ├── 03_results.md         結果と考察
│   └── 04_review_process.md  設計の見直しとレビューの記録（v1 → v3）
├── src/
│   ├── slack_experiment.py   実験の実行（Ollama、標準ライブラリのみ）
│   ├── analyze_slack.py      事前に決めた分析（pandas, numpy, scipy）
│   └── make_figure.py        README の図を作る
├── data/main_run/
│   ├── periods.csv           本番データ（1判断1行、理由とモデルの生の出力つき）
│   ├── subjects.csv          理解度テストの結果
│   └── prompts.txt           使用した全プロンプト
├── results/main_run/
│   └── analysis.txt          analyze_slack.py の出力
└── figures/
    ├── slack_by_condition.png  評価制度ごとの上乗せ（README冒頭の図）
    ├── slack_distribution.png  上乗せの分布
    ├── after_overrun.png       予算超過の翌月の上乗せの変化
    └── experiment_flow.png     実験の仕組み
```

## 再現のしかた
必要なもの：Python 3.9 以上、[Ollama](https://ollama.com)、モデル `gemma4:e4b`

```bash
ollama pull gemma4:e4b
pip install -r requirements.txt

# 動作確認（Ollama を使わないダミーの回答）
python src/slack_experiment.py --dry-run

# 試運転（6人 × 3か月）
python src/slack_experiment.py --subjects 6 --periods 3

# 本番（36人 × 10か月 × 3条件、1回あたり約12秒の環境で約3.5時間）
python src/slack_experiment.py

# 中断したら続きから再開
python src/slack_experiment.py --resume results/run_YYYYMMDD_HHMMSS

# 分析と図
python src/analyze_slack.py results/run_YYYYMMDD_HHMMSS
python src/make_figure.py results/run_YYYYMMDD_HHMMSS
```

このリポジトリのデータを分析し直す場合は `python src/analyze_slack.py data/main_run` です。

実行環境：8GB VRAM のGPUを積んだWindows PC、Ollama、temperature 0.7、num_ctx 8192。GPU上の推論は、同じ入力とシードでも完全には再現しない場合があります。

## 限界
- 「36人」は同じモデルが36通りの条件で判断したもので、人間の集団ではありません。結果は gemma4:e4b の判断の傾向として読んでください
- 1つのモデル、1つのプロンプトの言い回しだけです。上乗せの大きさは「約95%は±2SD円以内」という説明の書き方に強く影響されている可能性があります
- 本部のチェックや、今期の実績が来期の基準になる仕組み（ラチェット効果）は入れていません

## 使った技術
Python（標準ライブラリ、pandas、NumPy、SciPy、Matplotlib）／ Ollama（ローカルLLM、JSONスキーマによる構造化出力）／ 事前登録型の分析計画、ブートストラップ信頼区間、ウィルコクソンの符号順位検定、Holm補正

## 作成について
実験の設計、コード、文書は、AIアシスタント（Claude）と対話しながら作成しました。設計は、別のAIモデル2つによるレビューを受けて改訂しています（[docs/04_review_process.md](docs/04_review_process.md)）。

## ライセンス
MIT License（[LICENSE](LICENSE)）

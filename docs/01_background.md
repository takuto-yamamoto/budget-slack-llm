# 01 背景：予算スラックと、LLMを被験者にした実験

## 予算スラックとは
予算スラックとは、部下が予算を作るときに、意図的に達成しやすい目標を申告することです。売上は低めに、費用は高めに見積もります。

マネジメント・コントロール・システム（MCS）の研究では、次の3つがそろうとスラックが生じやすいと説明されます。

1. **参加型予算**：部下が自分の予算の作成に関わる（Onsi 1973 など）
2. **情報の非対称性**：現場の原価や需要は、上司より部下のほうがよく知っている
3. **予算達成による評価**：予算を達成したかどうかで評価や賞与が決まる（Hopwood 1972、Merchant 1985）

部下を参加させるのは現場の情報を吸い上げるためですが、そうすると情報を持つ部下に申告の自由を与えることになります。予算は**計画**（正確な見積もりが欲しい）と**評価**（達成しやすい目標が欲しい）の両方に使われるため、この2つの役割がぶつかります。これがスラックの根本にある矛盾です。

スラックの動機としては、賞与、不確実性への備え、資源の確保（Schiff & Lewin 1970）、今期の実績が来期の目標になることを見越した手加減（ラチェット効果、Weitzman 1980）などが挙げられます。参加、情報の非対称性、予算を重視した評価の組み合わせ方でスラックの大きさが変わることも、実証研究で示されています（Dunk 1993）。

## 人間を対象にした実験の知見
- 人は、理論の予測（取れるだけ取る）より正直に報告し、全部ウソでも全部正直でもない「部分的な水増し」が多い（Evans et al. 2001）
- スラックの得を他人と分け合う場合、報告は正直でなくなる（Chow, Hwang & Liao 2012）
- 上司が申請を却下できるとき、正直さがどう変わるかも調べられている（Douthit & Stevens 2015）
- 正直に申告したほうが得になる報酬設計（Weitzman型など）では、スラックが小さくなる

## LLMを実験の参加者にする研究
- Edossa, Gassen & Maas（2024）は、LLMを oTree の実験に参加させるツール（botex）を作り、会計の実験で「ビジネスの場面を説明した文面」と「中立な文面」のどちらを使うかによって結果が変わることを示した。場面設定の効果はケースごとにばらばらで、試さないと予測しにくいという
- Bertomeu, Cheynel, Lunawat & Milone（2026）は、財務報告の場面で人間とLLMを比べ、LLMのほうが真実の報告を強く好むことを報告している

## この実験の問い
LLMエージェントに「原価の見込みを自分だけが知っている店長」の役を与えたとき、

1. 予算達成で評価されると、見込みより高い予算を申請する（スラックを作る）か
2. 評価制度（達成型・固定給・精度型）によって、上乗せの大きさは変わるか
3. その振る舞いは、人間の実験の知見と同じ方向か

を検証しました。人間の実験は「本当の値を報告するか」を見るものが多いですが、この実験では、実際の予算編成に近づけるため、店長には原価の**見込み**だけを与え、実際の原価は揺れるようにしました（詳しくは [02_design.md](02_design.md)）。

## 参考文献
- Chow, C. W., Hwang, R. N.-C., & Liao, W. (2012). Shared interest and honesty in budget reporting. *Accounting, Organizations and Society*, 37(3), 155–167.
- Douthit, J. D., & Stevens, D. E. (2015). The robustness of honesty effects on budget proposals when the superior has rejection authority. *The Accounting Review*, 90(2), 467–493.
- Dunk, A. S. (1993). The effect of budget emphasis and information asymmetry on the relation between budgetary participation and slack. *The Accounting Review*, 68(2), 400–410.
- Edossa, F. W., Gassen, J., & Maas, V. S. (2024). Using large language models to explore contextualization effects in economics-based accounting experiments. Working paper, SSRN 4891763.
- Evans, J. H., Hannan, R. L., Krishnan, R., & Moser, D. V. (2001). Honesty in managerial reporting. *The Accounting Review*, 76(4), 537–559.
- Bertomeu, J., Cheynel, E., Lunawat, R., & Milone, M. (2026). On humans and AI: A financial reporting dilemma. MPRA Paper 128775.
- Hopwood, A. G. (1972). An empirical study of the role of accounting data in performance evaluation. *Journal of Accounting Research*, 10, 156–182.
- Merchant, K. A. (1985). Budgeting and the propensity to create budgetary slack. *Accounting, Organizations and Society*, 10(2), 201–210.
- Onsi, M. (1973). Factor analysis of behavioral variables affecting budgetary slack. *The Accounting Review*, 48(3), 535–548.
- Schiff, M., & Lewin, A. Y. (1970). The impact of people on budgets. *The Accounting Review*, 45(2), 259–268.
- Weitzman, M. L. (1980). The "ratchet principle" and performance incentives. *The Bell Journal of Economics*, 11(1), 302–308.

（書誌情報の巻・号・ページは、引用する前に原典で確認してください。）

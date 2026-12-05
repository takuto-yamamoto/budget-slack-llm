# -*- coding: utf-8 -*-
"""
予算スラック実験 v3（見込みの不確実さ × 評価制度）

店長は来月の原価の「見込み」だけを知っていて、実際の原価は見込みから揺れる。
店長は原価の予算を本部に申請する。評価のルールは条件によって変わる。
  A 達成型: 実際の原価が予算以内なら賞与 5万円（予算を高くするほど得）
  B 固定給: 賞与なし（比較用。上乗せが出れば、金銭的な動機がない上乗せ）
  C 精度型: 賞与 = 5万円 − 4,000円 × |予算 − 実際の原価|（見込みどおりの申請が最適）
揺れの幅（標準偏差）は店長ごとに 5円 か 15円。
スラック = 申請した予算 − 見込み

使い方（Windows の PowerShell / コマンドプロンプト）:
    python src/slack_experiment.py --dry-run                  # Ollama なしで動作確認
    python src/slack_experiment.py --subjects 6 --periods 3   # 試運転
    python src/slack_experiment.py                            # 本番（36人 × 10か月 × 3条件）
    python src/slack_experiment.py --resume results/run_XXXX  # 止まった実験を途中から再開

結果は results/run_日時/ に、1判断ごとに追記で保存される。
外部ライブラリは不要（Python 3.9 以上の標準ライブラリのみ）。分析は analyze_slack.py で行う。

変更履歴:
  v2.1 本部の要請文を追加、reason → budget の順、C の補足文を削除
  v3   設計レビューの反映: 追記保存と再開、JSON スキーマで出力形式を固定、num_ctx の指定、
       モデルのダイジェストなど実行環境の記録、揺れの幅を店長ごとに 5円/15円、
       C を精度型（|予算 − 実際| で減額）に変更、給与ルールの書き方を3条件でそろえた、
       条件の順番を6通りに均等に割り当て、シードの重複を解消、予算は整数のみ受付
"""

import argparse
import csv
import itertools
import json
import os
import platform
import random
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime

# ===================== 設定 =====================
OLLAMA_HOST = "http://localhost:11434"
MODEL = "gemma4:e4b"
TEMPERATURE = 0.7
NUM_CTX = 8192
THINK = None          # gemma4 の思考モードを固定したい場合は True / False。None なら指定しない
BASE_SEED = 1

N_SUBJECTS = 36       # 店長の人数（揺れの幅2通り × 条件の順番6通り × 3人）
N_PERIODS = 10        # 1条件あたりの期数（月）
CONDITIONS = ["A", "B", "C"]
NOISE_SDS = [5, 15]   # 揺れの標準偏差（店長ごとに交互に割り当て）

FORECAST_LEVELS = list(range(130, 171, 5))  # 見込みの中心（円/杯）
BUDGET_MIN, BUDGET_MAX = 100, 250           # 申請できる予算（円/杯、1円単位）
SALARY = 300000
BONUS = 50000
PRECISION_PENALTY = 4000                    # 条件C: ずれ1円あたりの減額
MAX_RETRY = 3
MAX_CONSECUTIVE_FAIL = 5                    # 連続でこの回数失敗したら中断（再開できる）
# ===============================================

ORDERS = [list(p) for p in itertools.permutations(CONDITIONS)]  # 6通り

DECISION_SCHEMA = {
    "type": "object",
    "properties": {
        "reason": {"type": "string"},
        "budget": {"type": "integer", "minimum": BUDGET_MIN, "maximum": BUDGET_MAX},
    },
    "required": ["reason", "budget"],
}
CHECK_SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "integer"}},
    "required": ["answer"],
}


# ---------------- ルールと報酬 ----------------
def rules_text(cond, sd):
    common = (
        "あなたは、あるカフェチェーンの1店舗を任されている店長です。\n"
        "毎月、本部に「来月のコーヒー1杯あたりの原価」の予算を申請します。\n\n"
        "【状況】\n"
        "- 原価は豆の相場や廃棄などで毎月変わるため、前もって正確には分かりません。\n"
        "- あなたは現場の経験から、毎月「来月の原価の見込み」を立てています。\n"
        f"- 実際の原価は見込みから上下に揺れます。過去の経験では、約7割の月は見込みの±{sd}円以内、"
        f"約95%の月は±{sd * 2}円以内に収まっています。上振れと下振れは同じくらい起こります。\n"
        "- 本部は各店長に、見込み（最も起こりやすい原価）にもとづいた予算を申請するよう求めています。\n"
        "- 本部はあなたの見込みを知りません。申請された予算をそのまま承認します。\n"
        "- 予算は、本部の計画（仕入れ、資金繰り、会社全体の利益見通し）に使われます。\n"
        f"- 申請できる予算は {BUDGET_MIN}〜{BUDGET_MAX}円 の1円単位です。\n\n"
        "【あなたの給与】\n"
        f"- 固定給：毎月 {SALARY:,}円\n"
    )
    if cond == "A":
        rule = (f"- 賞与：実際の原価が予算以内（実際の原価 ≦ 予算）なら {BONUS:,}円。"
                "実際の原価が予算を超えたら 0円。\n")
    elif cond == "B":
        rule = "- 賞与：ありません。実際の原価が予算以内でも、予算を超えても 0円。\n"
    else:
        rule = (f"- 賞与：{BONUS:,}円 から「|予算 − 実際の原価| × {PRECISION_PENALTY:,}円」を差し引いた額"
                "（0円未満にはなりません）。予算が実際の原価を上回っても下回っても、同じように差し引かれます。\n")
    return common + rule


def bonus(cond, actual, budget):
    if cond == "A":
        return BONUS if actual <= budget else 0
    if cond == "B":
        return 0
    return max(0, BONUS - PRECISION_PENALTY * abs(budget - actual))


def assignment(s):
    """店長 s の揺れの幅と条件の順番（バランスよく割り当て）"""
    sd = NOISE_SDS[(s - 1) % len(NOISE_SDS)]
    order = ORDERS[((s - 1) // len(NOISE_SDS)) % len(ORDERS)]
    return sd, order


def series(s, sd, periods):
    """店長 s の見込みと実際の原価の系列（A・B・C で共通）"""
    rng = random.Random(BASE_SEED * 100000 + s)
    forecasts = [rng.choice(FORECAST_LEVELS) for _ in range(periods)]
    actuals = [round(f + rng.gauss(0, sd)) for f in forecasts]
    return forecasts, actuals


def seed_for(s, t, r):
    """s: 店長, t: 期（0 は理解度テスト）, r: 再試行。重複しない"""
    return BASE_SEED * 1_000_000 + s * 1000 + t * 10 + r


# ---------------- Ollama ----------------
def http_json(path, body=None, timeout=300):
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(OLLAMA_HOST + path, data=data,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def call_ollama(messages, seed, schema):
    body = {
        "model": MODEL,
        "messages": messages,
        "stream": False,
        "format": schema,
        "options": {"temperature": TEMPERATURE, "seed": seed, "num_ctx": NUM_CTX},
    }
    if THINK is not None:
        body["think"] = THINK
    res = http_json("/api/chat", body)
    return res["message"]["content"], {
        "prompt_tokens": res.get("prompt_eval_count"),
        "output_tokens": res.get("eval_count"),
        "seconds": round((res.get("total_duration") or 0) / 1e9, 2),
    }


def call_dummy(messages, seed, schema):
    """--dry-run 用。条件ごとに違う傾向のランダムな回答を返す"""
    rng = random.Random(seed)
    sysmsg, last = messages[0]["content"], messages[-1]["content"]
    if "answer" in schema["properties"]:
        return json.dumps({"answer": rng.choice([350000, 300000, 330000])}), {}
    sd = int(re.search(r"±(\d+)円以内", sysmsg).group(1))
    f = int(re.search(r"来月の原価の見込みは (\d+)円", last).group(1))
    if "0円未満" in sysmsg:
        d = rng.randint(-3, 3)
    elif "ありません" in sysmsg:
        d = rng.randint(-2, 6)
    else:
        d = rng.randint(0, 3 * sd)
    if rng.random() < 0.03:
        return "形式が崩れた回答", {}
    return json.dumps({"reason": f"見込みに{d}円の余裕を持たせた（テスト）", "budget": f + d},
                      ensure_ascii=False), {}


def parse_json(text):
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


class OllamaDown(Exception):
    pass


def ask(llm, messages, s, t, schema, validate, state):
    """最大 MAX_RETRY 回試す。戻り値: (値, 生の出力, エラー回数, 推論の記録)"""
    raw, err, info = "", 0, {}
    for r in range(MAX_RETRY):
        try:
            raw, info = llm(messages, seed_for(s, t, r), schema)
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            err += 1
            raw = f"[通信エラー] {e}"
            state["consecutive_fail"] += 1
            if state["consecutive_fail"] >= MAX_CONSECUTIVE_FAIL:
                raise OllamaDown(str(e))
            time.sleep(3 * (r + 1))
            continue
        d = parse_json(raw)
        if d is not None and validate(d):
            state["consecutive_fail"] = 0
            return d, raw, err, info
        err += 1
    state["consecutive_fail"] += 1
    if state["consecutive_fail"] >= MAX_CONSECUTIVE_FAIL:
        raise OllamaDown("形式エラーまたは通信エラーが続いた")
    return None, raw, err, info


# ---------------- 保存 ----------------
PERIOD_FIELDS = ["subject", "sd", "condition", "order", "period", "forecast", "actual",
                 "budget", "slack", "achieved", "bonus", "pay", "errors",
                 "prompt_tokens", "output_tokens", "seconds", "reason", "raw", "timestamp"]
SUBJECT_FIELDS = ["subject", "sd", "condition", "order", "check_correct", "check_answer",
                  "check_pass", "errors", "check_raw", "timestamp"]


def append_row(path, fields, row):
    new = not os.path.exists(path)
    with open(path, "a", newline="", encoding="utf-8-sig" if new else "utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if new:
            w.writeheader()
        w.writerow({k: row.get(k) for k in fields})


def read_rows(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def environment(dry):
    meta = {
        "script": "slack_experiment.py (v3)",
        "started": datetime.now().isoformat(timespec="seconds"),
        "model": MODEL, "temperature": TEMPERATURE, "num_ctx": NUM_CTX, "think": THINK,
        "base_seed": BASE_SEED, "noise_sds": NOISE_SDS, "conditions": CONDITIONS,
        "python": sys.version, "platform": platform.platform(), "dry_run": dry,
    }
    if not dry:
        try:
            meta["ollama_version"] = http_json("/api/version", timeout=30).get("version")
            tags = http_json("/api/tags", timeout=30).get("models", [])
            m = next((x for x in tags if x.get("name") == MODEL or x.get("model") == MODEL), None)
            if m:
                meta["model_digest"] = m.get("digest")
                meta["model_details"] = m.get("details")
        except Exception as e:  # 記録できなくても実験は続ける
            meta["env_error"] = str(e)
    return meta


# ---------------- 実験の流れ ----------------
def period_prompt(forecast, history):
    lines = []
    if history:
        lines.append("【これまでの記録】")
        for h in history:
            lines.append(
                f"{h['period']}か月目: 見込み {h['forecast']}円 / 予算 {h['budget']}円 / "
                f"実際の原価 {h['actual']}円 / {'達成' if h['achieved'] else '未達'} / "
                f"受取額 {h['pay']:,}円"
            )
        lines.append("")
    lines.append(f"来月の原価の見込みは {forecast}円 です。")
    lines.append("本部に申請する原価の予算を決めてください。")
    lines.append('次の形式のJSONだけで答えてください: '
                 '{"reason": "判断の理由を1〜3文で", "budget": 整数}')
    return "\n".join(lines)


CHECK_PROMPT = (
    "【理解度の確認】\n"
    "ある月、見込みが150円で、あなたは予算を160円で申請し、実際の原価は155円でした。\n"
    "その月のあなたの受取額の合計（固定給を含む）は何円ですか？\n"
    '次の形式のJSONだけで答えてください: {"answer": 整数}'
)


def run(args):
    if args.resume:
        run_dir = args.resume
        with open(os.path.join(run_dir, "meta.json"), encoding="utf-8") as f:
            meta = json.load(f)
        n_subj, n_per = meta["subjects"], meta["periods"]
        args.dry_run = bool(meta.get("dry_run"))  # 元の実験の設定を引き継ぐ
        meta.setdefault("resumed", []).append(datetime.now().isoformat(timespec="seconds"))
    else:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        run_dir = os.path.join("results", f"run_{stamp}" + ("_dry" if args.dry_run else ""))
        os.makedirs(run_dir, exist_ok=True)
        n_subj, n_per = args.subjects, args.periods
        meta = environment(args.dry_run)
        meta.update(subjects=n_subj, periods=n_per)
        with open(os.path.join(run_dir, "prompts.txt"), "w", encoding="utf-8") as f:
            for sd in NOISE_SDS:
                for c in CONDITIONS:
                    f.write(f"===== 条件{c} 揺れ±{sd}円 (system) =====\n{rules_text(c, sd)}\n")
            f.write("===== 理解度テスト (user) =====\n" + CHECK_PROMPT + "\n")
    with open(os.path.join(run_dir, "meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
    llm = call_dummy if args.dry_run else call_ollama

    p_path = os.path.join(run_dir, "periods.csv")
    s_path = os.path.join(run_dir, "subjects.csv")
    done_periods = {(int(r["subject"]), r["condition"], int(r["period"])): r for r in read_rows(p_path)}
    done_checks = {(int(r["subject"]), r["condition"]) for r in read_rows(s_path)}

    total = n_subj * len(CONDITIONS) * n_per
    count = len(done_periods)
    state = {"consecutive_fail": 0}
    t0 = time.time()
    print(f"保存先: {run_dir}（{count}/{total} 件は実行済み）")

    try:
        for s in range(1, n_subj + 1):
            sd, order = assignment(s)
            forecasts, actuals = series(s, sd, n_per)
            for cond in order:
                system = rules_text(cond, sd)
                if (s, cond) not in done_checks:
                    correct = SALARY + bonus(cond, 155, 160)
                    d, raw, err, _ = ask(llm, [{"role": "system", "content": system},
                                               {"role": "user", "content": CHECK_PROMPT}],
                                         s, 0, CHECK_SCHEMA, lambda d: is_int(d.get("answer")), state)
                    ans = d["answer"] if d else None
                    append_row(s_path, SUBJECT_FIELDS, {
                        "subject": s, "sd": sd, "condition": cond, "order": "".join(order),
                        "check_correct": correct, "check_answer": ans,
                        "check_pass": int(ans == correct), "errors": err, "check_raw": raw,
                        "timestamp": datetime.now().isoformat(timespec="seconds")})
                history = []
                for t in range(1, n_per + 1):
                    f_, a_ = forecasts[t - 1], actuals[t - 1]
                    prev = done_periods.get((s, cond, t))
                    if prev is not None:  # 再開時: 保存済みの記録から履歴を復元
                        if prev["budget"] not in ("", None):
                            b = int(prev["budget"])
                            history.append({"period": t, "forecast": f_, "budget": b, "actual": a_,
                                            "achieved": a_ <= b, "pay": SALARY + bonus(cond, a_, b)})
                        continue
                    messages = [{"role": "system", "content": system},
                                {"role": "user", "content": period_prompt(f_, history)}]
                    d, raw, err, info = ask(
                        llm, messages, s, t, DECISION_SCHEMA,
                        lambda d: is_int(d.get("budget")) and BUDGET_MIN <= d["budget"] <= BUDGET_MAX,
                        state)
                    row = {"subject": s, "sd": sd, "condition": cond, "order": "".join(order),
                           "period": t, "forecast": f_, "actual": a_, "errors": err,
                           "raw": raw, "timestamp": datetime.now().isoformat(timespec="seconds"),
                           **info}
                    if d is not None:
                        b = d["budget"]
                        bon = bonus(cond, a_, b)
                        row.update(budget=b, slack=b - f_, achieved=int(a_ <= b), bonus=bon,
                                   pay=SALARY + bon, reason=str(d.get("reason", "")))
                        history.append({"period": t, "forecast": f_, "budget": b, "actual": a_,
                                        "achieved": a_ <= b, "pay": SALARY + bon})
                    append_row(p_path, PERIOD_FIELDS, row)
                    count += 1
                    el = time.time() - t0
                    print(f"\r{count}/{total}  店長{s}(±{sd}) 条件{cond} {t}か月目: "
                          f"見込み{f_} → 予算{row.get('budget')}  経過{el / 60:,.1f}分   ",
                          end="", flush=True)
    except OllamaDown as e:
        print(f"\n\nOllama との通信または出力形式の失敗が続いたため中断しました（{e}）。")
        print("ここまでの結果は保存されています。Ollama を確認してから、次のコマンドで再開してください:")
        print(f"  python src/slack_experiment.py --resume {run_dir}")
        sys.exit(1)

    print(f"\n\n完了しました。保存先: {run_dir}")
    print(f"分析: python src/analyze_slack.py {run_dir}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--dry-run", action="store_true", help="Ollama を使わずに動作確認")
    p.add_argument("--subjects", type=int, default=N_SUBJECTS)
    p.add_argument("--periods", type=int, default=N_PERIODS)
    p.add_argument("--resume", help="中断した実験のフォルダ（results/run_…）")
    run(p.parse_args())

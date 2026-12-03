"""忘年会の血液型。10人いれば、A・O・B・AB の4つ全部そろう？（12/3 18:30 公開予定）— 2026-11-14 作成（ナレーションなし・60秒未満）

計算の本体はこのファイルの「計算（1万回）」の節（割合・種 1203・答えの決め方は、回す前に固定した docstring を、その節にそのまま残してある。ここでは変えない）。
この sim は「1万回の結果を読んで絵にする」ところ。結果は out/models_1128/ketsueki.json（なければ節の計算で作る）と照合する。

【置き方】（「計算（1万回）」の節と同じ。結果を見て変えていない）
  ① 日本人の血液型の割合は 日本赤十字社の本体ページ（https://www.jrc.or.jp/transfusion/howto/）の A 40%・O 30%・B 20%・AB 10%。
  ② 10人は、1人ずつ別々に、その割合で引く（他人どうしの集まり。家族・親戚は血液型が似るので当てはまらない）。Rh は数えない。
  ③ 数えるもの = 4つの型が1人ずつ以上いた回（そろった回）。1回 = 10人の集まり1つ。1万回。
【答えの決め方】（answer_by_rule。計算の前に固定）
  そろった割合が 0.9・0.7・0.5 のどれにいちばん近いか。理論値 54.6%（足し引きの計算）→ 10回に5回。
【見本の1回】 1万回の最初の1回そのもの（A5人・O3人・B0人・AB2人。B型が欠けた回でも、そのまま見せる）。
  札は人数を並べるだけ。そろわなかったと言わない・空いた列に色や印を付けない。見本の札は数え上げの場面に残さない。
【言い方】 答えは中立に「正解は『10回に5回』。」。答えの前に AB 型だけを目立たせない。
  人は assets/gemini_1128/ketsueki_p*_cut.png の部品（色ちがい・左右反転で10人）。名札・帯・点・棒・机はコード。
問い: 「10人の忘年会。／血液型は4つ全部そろう？」
選択肢: A 10回に9回 ／ B 10回に7回 ／ C 10回に5回（正解の記号は C。run_checks で確かめる）
締め: 「あなたの職場や家族は、4つそろっていますか？」（血液型と性格の話には触れない）
"""
import json
import math
import sys
import time
from itertools import combinations
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# =====================================================================
# 計算（1万回）— この1ファイルだけで、結果と out/models_1128/ketsueki.json を作り直せる（python sims/ketsueki-bonenkai.py --model）
# 計算の置き方・種・答えの決め方は、回す前に固定した（結果を見て変えていない）。元の docstring:
#
# 忘年会の血液型。10人いれば、A・B・O・AB の4つ全部そろう？（12/3 公開予定）の計算。
#
# 確率のルールと資料の割合だけで決まる（仮置きの数字なし）。計算の前に決めたこと:
# - 主の割合は、日本赤十字社の本体ページの「日本人のおおよその割合」A 40%・O 30%・B 20%・AB 10%
#   https://www.jrc.or.jp/transfusion/howto/
#   照らし合わせ（別の資料）: 京都府赤十字血液センター広報誌 ing vol.85 の表 A 38%・O 31%・B 22%・AB 9%
#   https://www.bs.jrc.or.jp/kk/kyoto/ebook/ing_vol085.pdf （文字データから読んだ値。本番の前に PDF を目で確かめる）
# - 10人を、割合どおりに1人ずつ独立に引く（他人どうしの集まり。家族・親戚は当てはまらない）。Rh は数えない。
# - 「そろった」= 4つの型が1人ずつ以上。
# 1回 = 10人の集まり1つ。1万回。乱数の種は 1203（計算の前に決めた）。見本は1万回の1回目（そろわなかった回でも、そのまま見せる）。
# 乱数: numpy default_rng(1203) で random((1万,10)) を引き、割合の累積で型に直す（先頭の10個が見本の10人）。
# ひねりの20人・30人の1万回は種 1203+人数、38・31・22・9 の1万回は種 1203+1000（別の流れ。種は外れても変えない）。
#
# 選択肢（大きい順・並びは崩さない）: A 10回に9回(0.9)・B 10回に7回(0.7)・C 10回に5回(0.5)。
# 答えの決め方（計算の前に固定）: 理論値（足し引きの計算）にいちばん近い選択肢 → C。
# 照合（check_answers）: 理論値と1万回の値が±1.5ポイント以内（標準偏差0.5ポイントの3倍）。
# =====================================================================
SEED, R, N = 1203, 10000, 10
TYPES = ["A", "O", "B", "AB"]
P_MAIN = [0.40, 0.30, 0.20, 0.10]       # 日本赤十字社の本体ページ
P_ALT = [0.38, 0.31, 0.22, 0.09]        # 京都府赤十字血液センター広報誌
OPTIONS = [("A", "10回に9回", 0.9), ("B", "10回に7回", 0.7), ("C", "10回に5回", 0.5)]
TWIST_N = [5, 8, 10, 12, 15, 20, 30, 50]


def theory(p, n):
    """4つ全部そろう確率。欠ける型の組についての足し引き。"""
    tot = 0.0
    for k in range(5):
        for S in combinations(range(4), k):
            tot += (-1) ** k * (1 - sum(p[i] for i in S)) ** n
    return tot


def draw_types(seed, p, n, r=R):
    u = np.random.default_rng(seed).random((r, n))
    return np.searchsorted(np.cumsum(p), u, side="right").clip(0, 3)


def missing_mask(types):
    """各回の欠けた型を 4ビット（A=1,O=2,B=4,AB=8）に。0 ならそろった。"""
    present = np.zeros(types.shape[0], int)
    for k in range(4):
        present |= ((types == k).any(1)).astype(int) << k
    return 15 - present


def nearest(frac):
    return min(OPTIONS, key=lambda o: abs(frac - o[2]))


def nearest_step(frac):
    return min(range(1, 11), key=lambda k: abs(frac - k / 10))


def summarize(types):
    mm = missing_mask(types)
    ok = int((mm == 0).sum())
    miss = {TYPES[k]: int(((mm >> k) & 1).sum()) for k in range(4)}
    only_ab = int((mm == 8).sum())
    fail = R - ok
    return dict(ok=ok, frac=ok / len(mm), missing_by_type_overlap=miss, only_AB_missing=only_ab,
                AB_missing_share_of_fail=(miss["AB"] / fail if fail else None)), mm


def sample_of(types_row):
    counts = {TYPES[k]: int((types_row == k).sum()) for k in range(4)}
    return dict(types=[TYPES[k] for k in types_row], counts=counts, all_present=all(v > 0 for v in counts.values()))


def build():
    p_main, p_alt = P_MAIN, P_ALT
    types = draw_types(SEED, p_main, N)
    main, mm = summarize(types)
    th = theory(p_main, N)
    alt_types = draw_types(SEED + 1000, p_alt, N)
    alt, _ = summarize(alt_types)
    twist = dict(theory={str(n): theory(p_main, n) for n in TWIST_N}, sim={})
    for n in (5, 20, 30):
        s, _ = summarize(draw_types(SEED + n, p_main, n))
        twist["sim"][str(n)] = dict(ok=s["ok"], frac=s["frac"])
    twist["alt_theory"] = {str(n): theory(p_alt, n) for n in (20, 30)}
    twist["alt_sim"] = {str(n): summarize(draw_types(SEED + 1000 + n, p_alt, n))[0]["frac"] for n in (20, 30)}
    return dict(types=types, main=main, mm=mm, th=th, alt=alt, alt_th=theory(p_alt, N), twist=twist)


def model_check_answers(b):
    c = [dict(name="理論値と1万回の値が±1.5ポイント以内（40・30・20・10）", ok=abs(b["main"]["frac"] - b["th"]) <= 0.015,
              value=[round(b["th"], 4), b["main"]["frac"]]),
         dict(name="理論値と1万回の値が±1.5ポイント以内（38・31・22・9）", ok=abs(b["alt"]["frac"] - b["alt_th"]) <= 0.015,
              value=[round(b["alt_th"], 4), b["alt"]["frac"]])]
    for n in (20, 30):
        d = abs(b["twist"]["sim"][str(n)]["frac"] - b["twist"]["theory"][str(n)])
        c.append(dict(name=f"{n}人: 理論値と1万回の値が±1.5ポイント以内", ok=d <= 0.015, value=round(d, 4)))
    return c


def model_run_checks(b):
    ans = nearest(b["th"])
    ans_sim = nearest(b["main"]["frac"])
    c = [dict(name="正解の記号が C", ok=ans[0] == "C", value=[ans[0], ans_sim[0]]),
         dict(name="選択肢が大きい順（90・70・50）のまま", ok=[o[2] for o in OPTIONS] == sorted([o[2] for o in OPTIONS], reverse=True)),
         dict(name="38・31・22・9 でも正解は C（理論値・1万回とも）",
              ok=nearest(b["alt_th"])[0] == "C" and nearest(b["alt"]["frac"])[0] == "C"),
         dict(name="割合の合計が100（主・照合）", ok=abs(sum(P_MAIN) - 1) < 1e-12 and abs(sum(P_ALT) - 1) < 1e-12)]
    row = draw_types(SEED, P_MAIN, N, r=R)[0]        # 同じ種で引き直し（見本の再計算）
    row2 = np.searchsorted(np.cumsum(P_MAIN), np.random.default_rng(SEED).random(N), side="right").clip(0, 3)
    c.append(dict(name="見本の1回を数え直して、10人の型・4つの人数が一致",
                  ok=bool((row == b["types"][0]).all() and (row2 == b["types"][0]).all()
                          and sample_of(row2)["counts"] == sample_of(b["types"][0])["counts"]),
                  value=sample_of(b["types"][0])["counts"]))
    th20, th30 = b["twist"]["theory"]["20"], b["twist"]["theory"]["30"]
    th20, th30 = b["twist"]["theory"]["20"], b["twist"]["theory"]["30"]
    a20, a30 = b["twist"]["alt_theory"]["20"], b["twist"]["alt_theory"]["30"]
    # 札のひねり（2026-11-14 ショート担当が決定）: 主の割合 40・30・20・10 で「5人なら10回に1回。20人なら10回に9回。」
    # （骨組みの「20人=8回・30人=9回」は 38・31・22・9 の値で、主の割合では成り立たないので変えた。30人は札に出さない）
    th5 = b["twist"]["theory"]["5"]
    c.append(dict(name="[40・30・20・10] 5人の札「10回に1回」がいちばん近いきざみ（きざみは1〜10回）", ok=nearest_step(th5) == 1,
                  value=dict(theory=round(th5, 4), nearest=nearest_step(th5))))
    c.append(dict(name="[40・30・20・10] 20人の札「10回に9回」がいちばん近いきざみ", ok=nearest_step(th20) == 9,
                  value=dict(theory=round(th20, 4), nearest=nearest_step(th20))))
    c.append(dict(name="5人・20人の1万回の値でも理論値と同じきざみ（40・30・20・10）",
                  ok=nearest_step(b["twist"]["sim"]["5"]["frac"]) == nearest_step(th5) and nearest_step(b["twist"]["sim"]["20"]["frac"]) == nearest_step(th20)))
    c.append(dict(name="欠けた型の回数から数えたそろわなかった回数が 1万−そろった 以下で、AB だけ欠けた回 ≤ AB 欠け",
                  ok=b["main"]["only_AB_missing"] <= b["main"]["missing_by_type_overlap"]["AB"] and b["main"]["ok"] + int((b["mm"] != 0).sum()) == R))
    return c


def build_model_json():
    """旧 main と同じ中身。1万回の結果・理論値・ひねり・照合・各回の欠けた型（16進）まで入れて返す"""
    t0 = time.time()
    b = build()
    ca, rc = model_check_answers(b), model_run_checks(b)
    m = b["main"]
    fail = R - m["ok"]
    return dict(
        seed=SEED, runs=R, n=N, types=TYPES, p_main=P_MAIN, p_alt=P_ALT,
        sources=dict(main="https://www.jrc.or.jp/transfusion/howto/", alt="https://www.bs.jrc.or.jp/kk/kyoto/ebook/ing_vol085.pdf"),
        options=[dict(key=o[0], label=o[1], value=o[2]) for o in OPTIONS],
        answer=nearest(b["th"])[0], answer_label=nearest(b["th"])[1],
        main=dict(m, theory=b["th"], theory_count=b["th"] * R, fail=fail),
        sample=dict(index=0, **sample_of(b["types"][0])),
        twist=dict(b["twist"], n_list=TWIST_N),
        alt=dict(b["alt"], theory=b["alt_th"], seed=SEED + 1000),
        per_run_missing_hex="".join("%x" % v for v in b["mm"]),
        per_run_missing_note="1万文字。各回の欠けた型のビット（A=1,O=2,B=4,AB=8）を16進1桁で。0=そろった。例 8=ABだけ欠け",
        check_answers=ca, run_checks=rc, elapsed_sec=round(time.time() - t0, 2))


def load_model_json():
    """out/models_1128/ketsueki.json を読む。なければ上の計算を回して作る（公開側には out/ がない）"""
    if MODEL_JSON.exists():
        return json.loads(MODEL_JSON.read_text(encoding="utf-8"))
    txt = json.dumps(build_model_json(), ensure_ascii=False, separators=(",", ":"))
    try:
        MODEL_JSON.parent.mkdir(parents=True, exist_ok=True)
        MODEL_JSON.write_text(txt, encoding="utf-8")
    except OSError:
        pass
    return json.loads(txt)


SLUG = "ketsueki-bonenkai"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / SLUG
MODEL_JSON = ROOT / "out" / "models_1128" / "ketsueki.json"
ASSET = ROOT / "assets" / "gemini_1128"
DATE = "12.03"

ORDER = ["A", "O", "B", "AB"]                         # 画面に出す型の順（帯・列・札すべて同じ）


def answer_by_rule(frac):
    """答えの決め方（計算の前に固定）。そろった割合に いちばん近い選択肢の記号"""
    return min(OPTIONS, key=lambda o: abs(frac - o[2]))[0]


# =====================================================================
# 結果（上の節の build をそのまま使う）
# =====================================================================
_RES = {}


def results():
    if _RES:
        return _RES["r"]
    b = build()
    mm = b["mm"]
    ok = mm == 0
    cat = np.where(ok, 0, np.where((mm & 8) != 0, 4, np.where((mm & 4) != 0, 3, np.where((mm & 2) != 0, 2, 1))))
    _RES["r"] = dict(b=b, mm=mm, ok=ok, oks=int(ok.sum()), cum=np.cumsum(ok.astype(int)), cat=cat,
                     cnt={c: int((cat == c).sum()) for c in range(5)},
                     key=answer_by_rule(float(ok.sum()) / R),
                     tw5=b["twist"]["sim"]["5"]["ok"], tw20=b["twist"]["sim"]["20"]["ok"])
    return _RES["r"]


_S = {}


def sample0():
    """見本の1回 = 1万回の最初の1回。10人の型"""
    if not _S:
        row = results()["b"]["types"][0]
        _S["types"] = [TYPES[k] for k in row]
        _S["counts"] = {t: _S["types"].count(t) for t in ORDER}
    return _S


def recount():
    """数え直し: 同じ乱数の先頭10個を、素朴なループで型に直す（別の書き方）"""
    rng = np.random.default_rng(SEED)
    cum = np.cumsum(P_MAIN).tolist()
    types = []
    for x in rng.random(N):
        k = 3
        for i, c in enumerate(cum):
            if x < c:
                k = i
                break
        types.append(TYPES[k])
    return dict(types=types, counts={t: types.count(t) for t in ORDER})


if __name__ == "__main__" and "--model" in sys.argv:
    MODEL_JSON.parent.mkdir(parents=True, exist_ok=True)
    MODEL_JSON.write_text(json.dumps(build_model_json(), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("書いた:", MODEL_JSON)
    r = results()
    s = sample0()
    print(f"{R}回  そろった {r['oks']:,}回（{r['oks'] / R:.2%}） 答え: {r['key']}  AB が0人 {r['cnt'][4]:,}回 / ほか(B) {r['cnt'][3]:,}・(O) {r['cnt'][2]:,}・(A) {r['cnt'][1]:,}")
    print(f"見本: {s['types']} {s['counts']}  ひねり 5人 {r['tw5']:,}回 / 20人 {r['tw20']:,}回")
    sys.exit(0)

# =====================================================================
# ここから下は絵と音
# =====================================================================
import cairo  # noqa: E402

from engine import core, note  # noqa: E402
from engine.note import INK, PENCIL, RED, PAPER  # noqa: E402
from engine.core import (W, H, FPS, Mixer, beat, bell, blip, check_answers, clamp01,  # noqa: E402
                         ease, ease_out, fill, hexrgb, pad, render, riser, rrect,
                         text, thump, whoosh)
from engine.parts import loop_back, stills, grid_image, bgra  # noqa: E402
from engine.brand import turtle  # noqa: E402

note.use()
note.DATE = DATE

STAGE_FILL = "#e8f0f4"
TYPE_COL = {"A": "#3d7fd9", "O": "#f08a24", "B": "#8f5cc7", "AB": "#17a398"}   # 4色は同じ強さ。赤は使わない
OK_COL, FAIL_COL, PALE, OTHER_COL = "#3a4a66", "#c3cedd", "#e1e8f0", "#8a93a3"

LABELS = [o[1] for o in OPTIONS]
CORRECT = 2
BIG_Q = ["10人の忘年会。", "血液型は4つ全部そろう？"]

CY_INTRO, CY_FINAL = 830.0, 655.0
STAGE_H = 715.0
T_CHO = (0.7, 0.9, 1.1)
T_CD = (1.2, 1.8, 2.4)
T_MSG = 0.9
T_MOVE, T_GO = 2.8, 3.2
CNT = 1.2


def _cards_text():
    r = results()
    c = sample0()["counts"]
    return {
        "r1": "血液型は、日本人の割合どおりに\n1人ずつ運で決まる。",
        "r2": "A・O・B・ABが1人ずつ以上\nいれば「そろった」。",
        "s1": "たとえば、この1回では",
        "s2": "・".join(f"{t}型{c[t]}人" for t in ORDER),
        "ans": f"正解は『{dict((o[0], o[1]) for o in OPTIONS)[r['key']]}』。",
        "a1": f"1万回のうち{r['oks']:,}回、\n4つそろった。",
        "rs1": "AB型は、10人に1人しかいない。",
        "rs2": f"AB型が0人の回が、\n1万回のうち{r['cnt'][4]:,}回。",
        "tw": "4つそろうのは、5人なら10回に1回。\n20人なら10回に9回。",
        "q": "あなたの職場や家族は、\n4つそろっていますか？",
    }


CARD_TEXT = _cards_text()
CARD_ORDER = ["r1", "r2", "s1", "s2", "ans", "a1", "rs1", "rs2", "tw", "q"]


def need(s_):
    n_ = len(s_.replace("\n", ""))
    return max(0.12 * n_ + 1.0, 0.5 + max(len(x) for x in s_.split("\n")) / 6.0)


def hold(key):
    return need(CARD_TEXT[key]) + 0.05


# 見本の進み方（見本の頭からの秒）
ARR0, ARR_STEP, ARR_DUR = 0.5, 0.38, 0.45
S2_AT = 4.5


def setup():
    global T_R1, T_R2, T_S0, T_H0, T_HC, T_REV, T_RS1, T_RS2, T_TW, T_Q, DURATION, SCENES, CARDS, SAMPLE_LEN
    T_R1 = T_GO
    T_R2 = T_R1 + max(5.0, 0.2 + hold("r1") + 0.05)
    T_S0 = T_R2 + max(4.5, 0.2 + hold("r2") + 0.05)
    SAMPLE_LEN = S2_AT + hold("s2") + 0.05
    T_H0 = T_S0 + SAMPLE_LEN
    T_HC = T_H0 + 0.3
    T_REV = T_HC + CNT + 1.0
    T_RS1 = T_REV + 0.2 + hold("ans") + 0.07 + hold("a1") + 0.05
    T_RS2 = T_RS1 + max(3.5, 0.2 + hold("rs1") + 0.05)
    T_TW = T_RS2 + max(4.0, 0.2 + hold("rs2") + 0.05)
    T_Q = T_TW + max(5.2, 0.2 + hold("tw") + 0.05)
    DURATION = T_Q + 0.25 + hold("q") + 0.15
    SCENES = [("冒頭（問い・三択・亀・予想して・10人の机）", 0.0, T_GO), ("ルール① 日本の割合どおりに集まる", T_R1, T_R2),
              ("ルール② 4つ1人ずつ以上でそろった", T_R2, T_S0), ("見本の1回", T_S0, T_H0), ("1万回の数え上げ・答え", T_H0, T_RS1),
              ("理由① AB型は10人に1人", T_RS1, T_RS2), ("理由② AB型が0人の回", T_RS2, T_TW), ("ひねり 5人と20人", T_TW, T_Q),
              ("締め・チャンネル登録", T_Q, DURATION)]
    c = CARD_TEXT
    CARDS = {
        "r1": (c["r1"], T_R1 + 0.2, T_R1 + 0.2 + hold("r1")),
        "r2": (c["r2"], T_R2 + 0.2, T_R2 + 0.2 + hold("r2")),
        "s1": (c["s1"], T_S0 + 0.2, T_S0 + S2_AT - 0.1),
        "s2": (c["s2"], T_S0 + S2_AT, T_S0 + S2_AT + hold("s2")),
        "ans": (c["ans"], T_REV + 0.2, T_REV + 0.2 + hold("ans")),
        "a1": (c["a1"], T_REV + 0.27 + hold("ans"), T_REV + 0.27 + hold("ans") + hold("a1")),
        "rs1": (c["rs1"], T_RS1 + 0.2, T_RS1 + 0.2 + hold("rs1")),
        "rs2": (c["rs2"], T_RS2 + 0.2, T_RS2 + 0.2 + hold("rs2")),
        "tw": (c["tw"], T_TW + 0.2, T_TW + 0.2 + hold("tw")),
        "q": (c["q"], T_Q + 0.25, T_Q + 0.25 + hold("q")),
    }


setup()


def cards():
    return list(CARDS.values())


# ---------- 小道具 ----------
def _stroke(ctx, w=3.0, col=INK, a=0.9):
    ctx.set_source_rgba(*hexrgb(col, a))
    ctx.set_line_width(w)
    ctx.stroke()


def smooth(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def ss(a, b, t):
    return smooth((t - a) / (b - a))


def lerp(a, b, u):
    return a + (b - a) * u


def win(t, a, b, fi=0.3, fo=0.3):
    return clamp01((t - a) / fi) * (1 - clamp01((t - (b - fo)) / fo))


# ---- 人（部品の画像だけ。色ちがい・左右反転で10人にする）----
CACHE = OUT / "cache"
_IMG = {}
# 座席 k=0..9（左から。偶数=奥の列・奇数=手前の列）→ (部品の番号, 左右反転, 色ちがい)。手前の列は反転しない（グラスが隣に隠れない）
SEAT = [(3, True, None), (2, False, None), (4, True, None), (1, False, "brown"), (1, True, "gray"),
        (4, False, "pink"), (2, True, "brown"), (3, False, None), (3, True, None), (4, False, None)]
TAGF = {1: (0.62, 0.64), 2: (0.68, 0.60), 3: (0.72, 0.62), 4: (0.66, 0.62)}      # 胸の名札の位置（画像の幅・高さの割合）
TINT = {(1, "brown"): (176, 0.9), (2, "brown"): (119, 1.1), (1, "gray"): (0, 0.08), (4, "pink"): (89, 2.3)}               # (色相のずらし量 0〜255・彩度の倍率)


def prep_assets():
    from PIL import Image
    CACHE.mkdir(parents=True, exist_ok=True)
    for base, tint in {(b_, t_) for b_, _f, t_ in SEAT if t_}:
        out = CACHE / f"p{base}_{tint}_v2.png"
        if out.exists():
            continue
        im = Image.open(ASSET / f"ketsueki_p{base}_cut.png").convert("RGBA")
        hsv = np.array(im.convert("RGB").convert("HSV")).astype(float)
        al = np.array(im)[..., 3]
        hh, ss_, vv = hsv[..., 0], hsv[..., 1], hsv[..., 2]
        yy = np.arange(hsv.shape[0])[:, None] / hsv.shape[0]
        m = (al > 0) & (yy > 0.42) & (vv > 60) & (ss_ > 18) & (hh > 55) & (hh < 200)
        sh, sm = TINT[(base, tint)]
        hsv[..., 0] = np.where(m, (hh + sh) % 256, hh)
        hsv[..., 1] = np.where(m, np.clip(ss_ * sm, 0, 255), ss_)
        rgb = Image.fromarray(hsv.astype(np.uint8), "HSV").convert("RGB")
        a = np.array(im)
        a[..., :3] = np.array(rgb)
        Image.fromarray(a).save(out)


def pimg(base, tint):
    key = (base, tint)
    if key not in _IMG:
        prep_assets()
        p = ASSET / f"ketsueki_p{base}_cut.png" if tint is None else CACHE / f"p{base}_{tint}_v2.png"
        _IMG[key] = cairo.ImageSurface.create_from_png(str(p))
    return _IMG[key]


def pdraw(ctx, k, cx, by, h, a=1.0, sc=1.0, bob=0.0):
    """座席 k の人を描く。(cx, by) は下端の中心。名札を付ける位置(x, y)を返す"""
    base, flip, tint = SEAT[k]
    im = pimg(base, tint)
    s = h / im.get_height()
    if a > 0:
        ctx.save()
        ctx.translate(cx, by + bob)
        ctx.scale(sc, sc)
        ctx.scale(-s if flip else s, s)
        ctx.set_source_surface(im, -im.get_width() / 2, -im.get_height())
        ctx.paint_with_alpha(a)
        ctx.restore()
    fx, fy = TAGF[base]
    if flip:
        fx = 1 - fx
    return cx + (fx - 0.5) * im.get_width() * s * sc, by + bob - h * sc + h * fy * sc


def type_tag(ctx, x, y, typ, fs, a=1.0, label=None, cord=True):
    """血液型の名札（色は型ごと・4つ同じ強さ）。胸には細いコードで下げる"""
    if a <= 0:
        return
    lab = label or typ
    w = fs * (0.9 + 0.62 * len(lab))
    hh = fs * 1.5
    if cord:
        ctx.new_path()
        ctx.move_to(x - w * 0.22, y - hh / 2)
        ctx.line_to(x - w * 0.5, y - hh / 2 - fs * 0.9)
        ctx.move_to(x + w * 0.22, y - hh / 2)
        ctx.line_to(x + w * 0.1, y - hh / 2 - fs * 0.9)
        _stroke(ctx, 3, INK, 0.8 * a)
    rrect(ctx, x - w / 2, y - hh / 2, w, hh, hh * 0.25)
    ctx.set_source_rgba(*hexrgb(TYPE_COL[typ], a))
    ctx.fill_preserve()
    _stroke(ctx, 3, "#ffffff", a)
    text(ctx, lab, x, y + 1, fs, "#ffffff", alpha=a)


# ---- 机と10人 ----
def seat_geom(k):
    lx = 128 + 75 * k
    return (lx, 385.0, 300.0) if k % 2 == 0 else (lx, 650.0, 360.0)      # (中心x, 下端y, 高さ) パネル内の座標


def draw_table(ctx, t, appear=None, tags=None, bob=False):
    """机を囲む10人（パネル内の座標 960×715 に収まる）。appear(k)=0〜1・tags={k: 型}"""
    for row in (0, 1):
        for k in range(row, 10, 2):
            ap = 1.0 if appear is None else appear(k)
            if ap <= 0:
                continue
            lx, by, h = seat_geom(k)
            b_ = -5 * abs(math.sin(t * 3 + k * 0.7)) if bob else 0.0
            if row == 0:                                   # 奥の列は下端をぼかして、胴が平らに切れて浮かないようにする
                ctx.push_group()
                pdraw(ctx, k, lx, by, h, ap, 0.72 + 0.28 * ap, b_)
                ctx.pop_group_to_source()
                gr = cairo.LinearGradient(0, by - 75, 0, by + 5)
                gr.add_color_stop_rgba(0, 0, 0, 0, 1)
                gr.add_color_stop_rgba(1, 0, 0, 0, 0)
                ctx.mask(gr)
            else:
                pdraw(ctx, k, lx, by, h, ap, 0.72 + 0.28 * ap, b_)
        if row == 1:
            ctx.rectangle(-10, 560, 980, 175)
            ctx.set_source_rgba(*hexrgb("#c89a6a"))
            ctx.fill()
            ctx.rectangle(-10, 560, 980, 26)
            ctx.set_source_rgba(*hexrgb("#e3bd8c"))
            ctx.fill()
            ctx.move_to(-10, 586)
            ctx.line_to(970, 586)
            _stroke(ctx, 3, "#8a6238", 0.7)
    if tags:
        for k, typ in tags.items():
            lx, by, h = seat_geom(k)
            x, y = pdraw(ctx, k, lx, by, h, 0.0)
            type_tag(ctx, x, y, typ, 34)


# ---- 帯（日本の割合）----
BAR_X, BAR_W = 60.0, 840.0


def draw_bar(ctx, ly, a=1.0, dim=(), grow=1.0):
    x = BAR_X + 0
    for typ, p in zip(ORDER, P_MAIN):
        w = BAR_W * p * grow
        al = a * (0.3 if typ in dim else 1.0)
        ctx.rectangle(x, ly, w, 64)
        ctx.set_source_rgba(*hexrgb(TYPE_COL[typ], al))
        ctx.fill()
        ctx.rectangle(x, ly, w, 64)
        _stroke(ctx, 3, "#ffffff", al)
        if grow >= 0.99:
            text(ctx, typ, x + w / 2, ly + 33, 40, "#ffffff", alpha=al)
            text(ctx, f"{int(round(p * 100))}%", x + w / 2, ly + 100, 32, INK, alpha=al)
        x += w


# ---------- 各場面の絵（パネル内の座標）----------
def pane(fn):
    def wrapped(ctx, cy, t, a):
        ctx.push_group()
        ctx.save()
        ctx.translate(60, cy - 35)
        fn(ctx, t)
        ctx.restore()
        ctx.pop_group_to_source()
        ctx.paint_with_alpha(a)
    return wrapped


@pane
def content_intro(ctx, t):
    """冒頭: 長机に10人が1人ずつ席に着く（0秒目から動く）。名札の色は付けない"""
    draw_table(ctx, t, appear=lambda k: ease_out(clamp01((t + 0.1 - 0.11 * k) / 0.35)), bob=True)


@pane
def content_r1(ctx, t):
    """ルール①: 日本の割合の帯（出典つき）。10人が1人ずつ席に着く"""
    u = t - T_R1
    g = ease_out(clamp01((u - 0.1) / 0.6))
    draw_bar(ctx, 28, 1.0, grow=g)
    if u > 0.6:
        text(ctx, "出典: 日本赤十字社", 480, 190, 28, PENCIL, bold=False, alpha=ease_out(clamp01((u - 0.7) / 0.3)))
    ctx.save()
    ctx.translate(480, 240)
    ctx.scale(0.66, 0.66)
    ctx.translate(-480, -40)
    draw_table(ctx, t, appear=lambda k: ease_out(clamp01((u - 1.0 - 0.3 * k) / 0.35)), bob=False)
    ctx.restore()


COLX = [110 + 220 * i for i in range(4)]
SAMPLE_H = 236.0                                       # 見本の人の高さ（幅は列の幅 208 の約84%）
LOOK = [0, 2, 4, 5, 6, 9, 8, 1, 7, 3]                 # 見本: 人 i の見た目（座席の部品）。同じ列で同じ部品が隣り合わないようにずらした


@pane
def content_r2(ctx, t):
    """ルール②: 4つの型に1人ずつ立つ（札・人・名札）"""
    u = t - T_R2
    late = []
    for i, typ in enumerate(ORDER):
        ap = ease_out(clamp01((u - 0.3 - 0.55 * i) / 0.4))
        if ap <= 0:
            continue
        k = {"A": 3, "O": 1, "B": 7, "AB": 9}[typ]
        x, y = pdraw(ctx, k, COLX[i], 712, 440, ap, 0.8 + 0.2 * ap)
        type_tag(ctx, COLX[i], 170, typ, 62, ap, label=f"{typ}型", cord=False)
        late.append((x, y, typ, ap))
    for x, y, typ, ap in late:                           # 名札は人を全員描いたあとに（隣の腕に隠れない）
        type_tag(ctx, x, y, typ, 44, ap)


def sample_slots():
    """見本: 人 i → (列, 列の中の位置)。列は A・O・B・AB の順"""
    s = sample0()
    n = {t: 0 for t in ORDER}
    out = []
    for typ in s["types"]:
        out.append((ORDER.index(typ), n[typ]))
        n[typ] += 1
    return out


@pane
def content_sample(ctx, t):
    """見本の1回（1万回の最初の1回）。10人が来て、名札の色で4つの列に並ぶ。4つの列は同じ見た目（空いた列にも色・印を付けない）"""
    u = t - T_S0
    s = sample0()
    for i, typ in enumerate(ORDER):
        rrect(ctx, COLX[i] - 104, 112, 208, 580, 18)
        ctx.set_source_rgba(*hexrgb("#ffffff", 0.5))
        ctx.fill_preserve()
        _stroke(ctx, 2.5, PENCIL, 0.45)
        type_tag(ctx, COLX[i], 66, typ, 40, 1.0, label=f"{typ}型", cord=False)
    late = []
    for i, (col, pos) in enumerate(sample_slots()):
        ta = ARR0 + ARR_STEP * i
        p = ease_out(clamp01((u - ta) / ARR_DUR))
        if p <= 0:
            continue
        step = min(100.0, (685.0 - 125.0 - SAMPLE_H) / max(1, s["counts"][ORDER[col]] - 1))
        cx = COLX[col] + (14 if pos % 2 == 0 else -14)             # 1列に並べ、後ろの人ほど上。少し左右にずらして名札を読めるようにする
        by = 125 + step * pos + SAMPLE_H
        x, y = pdraw(ctx, LOOK[i], cx, by - (1 - p) * 220, SAMPLE_H, p)
        tw_ = 30 * (0.9 + 0.62 * len(s["types"][i]))                # 名札は顔の横（グラスと反対側）。次の人の顔に重ならない高さ
        side = 1 if not SEAT[LOOK[i]][1] else -1
        tx = cx + side * (SAMPLE_H * 0.742 / 2 - tw_ / 2 - 4)
        tx = min(max(tx, COLX[col] - 104 + tw_ / 2 + 3), COLX[col] + 104 - tw_ / 2 - 3)
        late.append((tx, by - (1 - p) * 220 - SAMPLE_H + 84, s["types"][i], p))
    for x, y, typ, p in late:
        type_tag(ctx, x, y, typ, 30, p, cord=False)


DOT_COLS, DOT_ROWS, DOT_CELL = 125, 80, 6
_DOT = {}


def dots_surface(n, m=0):
    """1万回を 1回 = 1マスで並べる。そろった回=濃い紺・そろわなかった回=灰色。先頭 m 個だけ欠けた型の色で塗り分ける（理由②）"""
    r = results()
    if "bg" not in _DOT:
        _DOT["bg"] = bgra(STAGE_FILL)
        _DOT["ok"] = np.array(bgra(OK_COL), np.uint8)
        _DOT["fail"] = np.array(bgra(FAIL_COL), np.uint8)
        _DOT["cat"] = np.array([bgra(PALE), bgra(OTHER_COL), bgra(OTHER_COL), bgra(OTHER_COL), bgra(TYPE_COL["AB"])], np.uint8)
    flat = np.empty((R, 4), np.uint8)
    flat[:] = _DOT["bg"]
    if n > 0:
        flat[:n] = np.where(r["ok"][:n, None], _DOT["ok"], _DOT["fail"])
    if m > 0:
        flat[:m] = _DOT["cat"][r["cat"][:m]]
    return grid_image(flat.reshape(DOT_ROWS, DOT_COLS, 4), cell=DOT_CELL, gap_color=STAGE_FILL, gap=1)


@pane
def content_count(ctx, t):
    """1万回の数え上げ（そろった回は濃い紺・そろわなかった回は灰色）・答え"""
    r = results()
    p = ease(clamp01((t - T_HC) / CNT))
    n = int(p * R)
    surf, keep = dots_surface(n)
    ctx.set_source_surface(surf, 480 - DOT_COLS * DOT_CELL / 2, 52)
    ctx.paint()
    text(ctx, "1万回の忘年会", 300, 22, 36, INK)
    if t < T_REV - 0.2:
        text(ctx, f"{n:,}回目", 840, 22, 34, PENCIL, bold=False)
    v = int(r["cum"][n - 1]) if n > 0 else 0
    for yy_, col_, lab_ in ((572, OK_COL, "4つそろった"), (636, FAIL_COL, "そろわなかった")):
        rrect(ctx, 90, yy_ - 16, 32, 32, 6)
        ctx.set_source_rgba(*hexrgb(col_))
        ctx.fill()
        text(ctx, lab_, 140, yy_, 32, INK, align="left")
    text(ctx, f"{v:,}回", 860, 572, 64, OK_COL, align="right")
    text(ctx, f"{n - v:,}回", 860, 636, 44, PENCIL, bold=False, align="right")
    if t >= T_REV:
        note.pen_circle(ctx, 722, 570, 148, 40, RED, seed=61, width=7, progress=ease_out(clamp01((t - T_REV) / 0.5)))
    _DOT["keep"] = keep


@pane
def content_rs1(ctx, t):
    """理由①: AB型は10人に1人。帯の AB を残して、10人のうち1人に AB の名札"""
    u = t - T_RS1
    draw_bar(ctx, 40, 1.0, dim=("A", "O", "B"))
    text(ctx, "出典: 日本赤十字社", 480, 200, 28, PENCIL, bold=False)
    ks = [1, 3, 5, 7, 9, 0, 2, 4, 6, 8]
    for j in range(10):
        ap = ease_out(clamp01((u - 0.4 - 0.12 * j) / 0.3))
        x, y = pdraw(ctx, ks[j], 85 + 85 * j + 55, 520, 190.0, ap * (1.0 if j == 0 else 0.7))
        if j == 0:
            type_tag(ctx, x, y, "AB", 36, ap)


@pane
def content_rs2(ctx, t):
    """理由②: そろわなかった回の点を、欠けた型の色で塗り分ける（2種類以上欠けた回は AB・B・O・A の順で先の型の色）。色の見本つき"""
    r = results()
    u = t - T_RS2
    p = ease(clamp01((u - 0.5) / 1.6))
    m = int(p * R)
    surf, keep = dots_surface(R, m)
    ctx.set_source_surface(surf, 480 - DOT_COLS * DOT_CELL / 2, 20)
    ctx.paint()
    other = r["cnt"][1] + r["cnt"][2] + r["cnt"][3]
    for (lab, col, cn, y) in (("AB型が0人", TYPE_COL["AB"], r["cnt"][4], 550), ("ほかの型が0人", OTHER_COL, other, 600),
                              ("4つそろった", PALE, r["cnt"][0], 650)):
        rrect(ctx, 90, y - 14, 28, 28, 5)
        ctx.set_source_rgba(*hexrgb(col))
        ctx.fill_preserve()
        if col == PALE:
            _stroke(ctx, 2, PENCIL, 0.6)
        else:
            ctx.new_path()
        text(ctx, lab, 140, y, 32, INK, align="left")
        text(ctx, f"{cn:,}回", 800, y, 32, INK, align="right", bold=False)
    _DOT["keep2"] = keep


def cells(ctx, x0, y, n_fill, a=1.0):
    for i in range(10):
        rrect(ctx, x0 + i * 68, y, 60, 48, 8)
        ctx.set_source_rgba(*hexrgb(OK_COL if i < n_fill else PALE, a))
        ctx.fill()


@pane
def content_tw(ctx, t):
    """ひねり: 人数だけ変えて、1万回ずつ（5人と20人）。ものさしは同じ（4つそろった回数）"""
    u = t - T_TW
    r = results()
    pa = ease_out(clamp01((u - 0.2) / 0.4))
    text(ctx, "5人", 110, 90, 56, INK, alpha=pa)
    for j, k in enumerate((1, 3, 5, 7, 9)):
        pdraw(ctx, k, 270 + 92 * j, 150, 130.0, pa)
    pc = ease_out(clamp01((u - 1.1) / 0.4))
    cells(ctx, 230, 190, 1, pc)
    text(ctx, f"4つそろった {r['tw5']:,}回", 230, 292, 34, RED, align="left", alpha=pc)
    pb = ease_out(clamp01((u - 2.2) / 0.4))
    text(ctx, "20人", 110, 410, 56, INK, alpha=pb)
    for j in range(20):
        r_, c_ = divmod(j, 10)
        pdraw(ctx, (j * 3 + 1) % 10, 262 + 62 * c_, 420 + 85 * r_, 84.0, pb)
    pd = ease_out(clamp01((u - 3.2) / 0.4))
    cells(ctx, 230, 540, 9, pd)
    text(ctx, f"4つそろった {r['tw20']:,}回", 230, 642, 34, RED, align="left", alpha=pd)


BTN_Y = 628.0
CLOSING_BOTTOM = 25 + (715 - 40) * 0.78                   # 締めの人・机の下端（パネル内 y）


@pane
def content_closing(ctx, t):
    """締め: 机を囲む10人（上）。最後の3秒に「チャンネル登録」の札（声なし・人や問いの札に重ねない）"""
    ctx.save()
    ctx.translate(480, 25)
    ctx.scale(0.78, 0.78)
    ctx.translate(-480, -40)
    draw_table(ctx, t, bob=True)
    ctx.restore()
    ks = ease_out(clamp01((t - (DURATION - 3.0)) / 0.3))
    if ks > 0:
        rrect(ctx, 480 - 230, BTN_Y - 38, 460, 76, 38)
        ctx.set_source_rgba(*hexrgb("#e53935", ks))
        ctx.fill_preserve()
        _stroke(ctx, 3, "#ffffff", ks)
        text(ctx, "チャンネル登録", 480 + 20, BTN_Y + 2, 42, "#ffffff", alpha=ks)
        ctx.new_path()
        ctx.move_to(480 - 195, BTN_Y - 18)
        ctx.line_to(480 - 195, BTN_Y + 18)
        ctx.line_to(480 - 163, BTN_Y)
        ctx.close_path()
        ctx.set_source_rgba(1, 1, 1, ks)
        ctx.fill()


def win_alpha(t, s0, s1):
    return ss(s0 - 0.05, s0 + 0.3, t) * (1 - ss(s1, s1 + 0.3, t))


def cy_of(t):
    return lerp(CY_INTRO, CY_FINAL, INTRO.moved(t))


def draw_stage(ctx, t):
    cy = cy_of(t)
    ctx.save()
    rrect(ctx, 60, cy - 35, 960, STAGE_H, 24)
    ctx.set_source_rgba(*hexrgb(STAGE_FILL))
    ctx.fill_preserve()
    ctx.clip()
    for fn, s0, s1 in ((content_intro, -1.0, T_R1), (content_r1, T_R1, T_R2), (content_r2, T_R2, T_S0),
                       (content_sample, T_S0, T_H0), (content_count, T_H0, T_RS1), (content_rs1, T_RS1, T_RS2),
                       (content_rs2, T_RS2, T_TW), (content_tw, T_TW, T_Q), (content_closing, T_Q, DURATION + 1)):
        ca = win_alpha(t, s0, s1)
        if fn in (content_rs1, content_rs2):                          # 前の場面を消し切ってから出す
            ca = ss(s0 + 0.3, s0 + 0.6, t) * (1 - ss(s1, s1 + 0.3, t))
        if ca > 0:
            fn(ctx, cy, t, ca)
    d_ = 0.55 * (1 - ss(0.0, 0.9, t))
    if d_ > 0:
        ctx.set_source_rgba(0.08, 0.07, 0.16, d_)
        ctx.paint()
    ctx.restore()
    rrect(ctx, 60, cy - 35, 960, STAGE_H, 24)
    _stroke(ctx, 3, PENCIL, 0.6)


def bottom_card(ctx, t, key, size=40, color="yellow", fg=INK, y=1395.0, x=565.0):
    s_, ta, tb = CARDS[key]
    al = win(t, ta, tb, 0.25, 0.25)
    if al > 0:
        note.sticky(ctx, s_, x, y, size, color, fg=fg, a=al, tilt=-0.015)


# ---------- 冒頭・上のブロック ----------
def choice_row(labels, size, cx, max_w, gap=40):
    vs = size
    while True:
        ws = [58 + core.text_width(v, vs) for v in labels]
        tot = sum(ws) + gap * (len(labels) - 1)
        if tot <= max_w or vs < 26:
            break
        vs -= 1
    x = cx - tot / 2
    out = []
    for v, w in zip(labels, ws):
        out.append((v, x, vs))
        x += w + gap
    return out


def big_size(max_w=840.0):
    return 100.0 * max_w / max(core.text_width(l, 100.0) for l in BIG_Q)


class SIntro(note.Intro):
    """この回だけの冒頭。上: 小さい付せん・問い2行（同じ大きさ）・三択（横1列）。その下に机と10人（0秒目から動く）。亀と予想して"""
    T_CHO = T_CHO
    T_MSG = T_MSG
    T_CD = T_CD
    T_MOVE = T_MOVE
    T_GO = T_GO

    def _intro(self, ctx, t, a):
        sz = min(big_size(840.0), 108.0)
        pop0 = ease_out(t / 0.4)
        note.sticky(ctx, "忘年会の血液型", 565, 430, 34, "blue", a=a * pop0, tilt=-0.02)
        ys = (540, 540 + sz * 1.3)
        for line, y in zip(BIG_Q, ys):
            pop = 1 + 0.05 * (1 - ease_out(t / 0.5))
            ctx.save()
            ctx.translate(565, y)
            ctx.scale(pop, pop)
            text(ctx, line, 0, 0, sz, INK, alpha=a)
            ctx.restore()
        w2 = core.text_width(BIG_Q[-1], sz)
        note.pen_line(ctx, 565 - w2 / 2 - 6, ys[-1] + sz * 0.62, 565 + w2 / 2 + 6, ys[-1] - 4 + sz * 0.62, RED, seed=5, width=8,
                      progress=clamp01(t / 0.5), alpha=a)
        for i, (v, x0, vs) in enumerate(choice_row(self.labels, 42, 565, 860)):
            show = ease_out((t - self.T_CHO[i]) / 0.2)
            if show <= 0:
                continue
            x0 += 12 * (1 - show)
            y = ys[-1] + 85
            note.pen_circle(ctx, x0 + 27, y, 27, 27, INK, seed=i + 7, width=4, alpha=a * show)
            text(ctx, "ABC"[i], x0 + 27, y, 36, INK, alpha=a * show)
            note.hand_text(ctx, v, x0 + 62, y, vs, INK, seed=21 + i, alpha=a * show)
        if t >= self.T_MSG:
            a2 = ease_out((t - self.T_MSG) / 0.3) * a
            ctx.push_group()
            blink = 1.0 if 0.5 < (t - self.T_MSG) % 2.2 < 0.6 else 0.0
            turtle(ctx, 190, 1392, 0.36, blink=blink)
            ctx.pop_group_to_source()
            ctx.paint_with_alpha(a2)
            fill(ctx, (*hexrgb(PAPER)[:3], 0.93 * a2))
            core.rrect(ctx, 322, 1280, 340, 128, 16)
            ctx.fill()
            note.hand_text(ctx, "1万回ためして", 345, 1318, 42, INK, seed=61, alpha=a2)
            note.hand_text(ctx, "確かめる →", 345, 1372, 42, INK, seed=62, alpha=a2)
        if t >= self.T_CD[0]:
            a2 = ease_out((t - self.T_CD[0]) / 0.2) * a
            n = sum(1 for c in self.T_CD if c <= t)
            age = t - self.T_CD[n - 1]
            cx, cy = 810.0, 1342.0
            fill(ctx, (*hexrgb(PAPER)[:3], 0.96 * a2))
            core.rrect(ctx, cx - 120, cy - 120, 240, 190, 18)
            ctx.fill_preserve()
            ctx.set_source_rgba(*hexrgb(PENCIL, 0.7 * a2))
            ctx.set_line_width(2.5)
            ctx.stroke()
            note.tape(ctx, cx, cy - 120, 110, 30, -0.04, a=a2)
            note.hand_text(ctx, "予想して！", cx, cy - 72, 40, RED, seed=41, alpha=a2, align="center")
            note.pen_circle(ctx, cx, cy + 4, 50, 48, RED, seed=50 + n, width=6, progress=clamp01(age / 0.3), alpha=a)
            sc = 1 + 0.35 * (1 - ease_out(age / 0.15))
            ctx.save()
            ctx.translate(cx, cy + 4)
            ctx.scale(sc, sc)
            text(ctx, str(len(self.T_CD) + 1 - n), 0, 0, 78, INK, alpha=a)
            ctx.restore()

    def _top(self, ctx, t, m, reveal_t):
        sz = min(60.0, big_size(850.0))
        y1 = 420 + sz * 1.3
        for k_, y_ in enumerate((420, y1)):
            text(ctx, BIG_Q[k_], 540, y_, sz, INK, alpha=m)
        w2 = core.text_width(BIG_Q[-1], sz)
        note.pen_line(ctx, 540 - w2 / 2 - 6, y1 + sz * 0.6, 540 + w2 / 2 + 6, y1 + sz * 0.6 - 3, RED, seed=5, width=6, alpha=m)
        rev = clamp01((t - reveal_t) / 0.5) if reveal_t is not None else 0.0
        y = y1 + 75
        for i, (v, x0, vs) in enumerate(choice_row(self.labels, 36, 540, 860)):
            ok = i == self.correct
            al = m * (1 - 0.55 * rev * (not ok))
            vw = core.text_width(v, vs)
            note.pen_circle(ctx, x0 + 25, y, 25, 25, INK, seed=i + 7, width=4, alpha=al)
            text(ctx, "ABC"[i], x0 + 25, y, 33, INK, alpha=al)
            text(ctx, v, x0 + 58, y, vs, RED if (ok and rev > 0.5) else INK, align="left", alpha=al)
            if ok:
                note.pen_circle(ctx, x0 + (58 + vw) / 2, y, (58 + vw) / 2 + 24, 36, RED, seed=31, width=7, progress=rev)
            elif rev > 0:
                note.pen_line(ctx, x0 - 8, y + 4, x0 + 66 + vw, y - 2, PENCIL, seed=i + 40, width=4, progress=rev, alpha=0.8)

    def draw(self, ctx, t, reveal_t=None):
        m = self.moved(t)
        if m < 1:
            self._intro(ctx, t, 1 - clamp01(m * 2.2))
        if m > 0:
            ctx.save()
            ctx.translate(note.PAGE_DX, 0)
            self._top(ctx, t, m, reveal_t)
            ctx.restore()


INTRO = SIntro(BIG_Q, LABELS, correct=CORRECT, msg="", rule=None)


# ---------- 本体 ----------
def body(ctx, t):
    draw_stage(ctx, t)
    for key in CARDS:
        if key == "ans":
            bottom_card(ctx, t, key, 52, fg=RED)
        elif key == "q":
            bottom_card(ctx, t, key, 46, color="pink")
        elif key == "a1":
            bottom_card(ctx, t, key, 40, y=1385.0)
        elif key == "s2":
            bottom_card(ctx, t, key, 38)
        else:
            bottom_card(ctx, t, key, 40, color="yellow", fg=INK)


def scene(ctx, t):
    note.paper(ctx)
    body(ctx, t)
    INTRO.draw(ctx, t, reveal_t=T_REV)


def draw(ctx, t):
    scene(ctx, t)
    loop_back(ctx, t, DURATION, scene)


# ---------- 音 ----------
def build_audio():
    mx = Mixer(DURATION)
    mx.add(0, pad(DURATION, freqs=(130.8, 164.8, 196.0, 261.6)), 1.0, bgm=True)
    INTRO.audio(mx)
    mx.add(0.0, whoosh(0.6), 0.25)
    mx.add(0.3, bell(784.0, 0.6), 0.25)
    for k in range(0, 10, 3):
        mx.add(0.2 + 0.11 * k, thump(), 0.2)
    mx.add(T_R1 + 0.2, bell(659.3, 0.8), 0.3)
    mx.add(T_R2 + 0.3, blip(520, 0.06), 0.25)
    for i in range(4):
        mx.add(T_R2 + 0.3 + 0.55 * i, bell(600 + 60 * i, 0.5), 0.3)
    mx.add(T_S0 + 0.1, bell(784.0, 0.6), 0.25)
    for i in range(10):
        mx.add(T_S0 + ARR0 + ARR_STEP * i + 0.2, blip(420 + 25 * i, 0.05), 0.2)
    mx.add(T_H0 - 0.5, riser(0.8), 0.4)
    beat(mx, T_HC, T_HC + CNT, bpm=132, vol=0.5, accel=True)
    mx.add(T_HC + CNT, thump(), 0.5)
    mx.add(T_REV, bell(523.3, 1.4), 0.5)
    mx.add(T_REV + 0.3, bell(784.0, 1.4), 0.45)
    mx.add(CARDS["a1"][1] + 0.1, bell(698.5, 0.8), 0.3)
    mx.add(T_RS1 + 0.5, bell(698.5, 0.8), 0.35)
    mx.add(T_RS2 + 0.4, bell(880.0, 0.8), 0.3)
    mx.add(T_RS2 + 0.5, riser(1.0), 0.3)
    mx.add(T_TW, riser(0.6), 0.35)
    mx.add(T_TW + 1.1, thump(), 0.4)
    mx.add(T_TW + 3.2, thump(), 0.4)
    mx.add(T_Q, riser(0.6), 0.35)
    mx.add(T_Q + 0.35, bell(880.0, 1.2), 0.4)
    return mx


# ---------- 照合 ----------
def change_fraction(t0, t1):
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    arrs = []
    for t in (t0, t1):
        core._CUR_T = t
        ctx = cairo.Context(surf)
        draw(ctx, t)
        surf.flush()
        arrs.append(np.frombuffer(bytes(surf.get_data()), np.uint8).astype(np.int16))
    core._CUR_T = 0.0
    return float(np.mean(np.abs(arrs[0] - arrs[1]) > 8))


def run_checks():
    r = results()
    s = sample0()
    rc = recount()
    mj = load_model_json()
    mm = mj["main"]
    b = r["b"]
    checks = []
    checks.append(("回数・人数・乱数の種 = 1万・10・1203", float(R * 100000 + N * 10000 + SEED), float(10000 * 100000 + 10 * 10000 + 1203), 0.0))
    checks.append(("割合 = 日本赤十字社の本体ページ A40・O30・B20・AB10", float(P_MAIN == [0.4, 0.3, 0.2, 0.1]), 1.0, 0.0))
    checks.append(("そろった回 = out/models_1128/ketsueki.json（5,399回）", float(r["oks"]), float(mm["ok"]), 0.0))
    checks.append(("理論値 54.6% と 1万回の値が ±1.5ポイント以内", float(r["oks"]) / R, float(mm["theory"]), 0.015))
    checks.append(("AB が0人の回 = ketsueki.json（3,589回）", float(((r["mm"] & 8) != 0).sum()), float(mm["missing_by_type_overlap"]["AB"]), 0.0))
    checks.append(("AB だけ欠けた回 = ketsueki.json", float((r["mm"] == 8).sum()), float(mm["only_AB_missing"]), 0.0))
    checks.append(("そろわなかった回 = 1万 − そろった", float((r["mm"] != 0).sum()), float(R - r["oks"]), 0.0))
    checks.append(("色の塗り分け: AB の色の点の数 = AB が0人の回（札の 3,589 と同じ）", float(r["cnt"][4]), float(mm["missing_by_type_overlap"]["AB"]), 0.0))
    checks.append(("色の塗り分け: 3色（そろった・AB型が0人・ほかの型が0人）の合計 = 1万", float(r["cnt"][0] + r["cnt"][4] + r["cnt"][1] + r["cnt"][2] + r["cnt"][3]), float(R), 0.0))
    key = answer_by_rule(r["oks"] / R)
    checks.append(("規則の答え = 10回に5回（C）", float(key == "C" and dict((o[0], o[1]) for o in OPTIONS)[key] == "10回に5回"), 1.0, 0.0))
    checks.append(("理論値でも同じ選択肢（C）", float(answer_by_rule(mm["theory"]) == "C"), 1.0, 0.0))
    checks.append(("画面の正解の記号が、規則の答えの位置と同じ", float([o[0] for o in OPTIONS].index(key)), float(INTRO.correct), 0.0))
    checks.append(("正解の記号が C（3番目）", float(INTRO.correct), 2.0, 0.0))
    checks.append(("記号の並び: 10回に9回・7回・5回（大きい順・数の3段階）", float(LABELS == ["10回に9回", "10回に7回", "10回に5回"]), 1.0, 0.0))
    checks.append(("答えの札は 中立（正解は『10回に5回』。）", float(CARD_TEXT["ans"] == "正解は『10回に5回』。"), 1.0, 0.0))
    for fr, k_ in ((0.95, "A"), (0.7, "B"), (0.5, "C"), (0.54, "C"), (0.62, "B")):
        checks.append((f"規則の道具: 割合 {fr} → {k_}", float(answer_by_rule(fr) == k_), 1.0, 0.0))
    checks.append(("見本: A5人・O3人・B0人・AB2人（ketsueki.json の sample）", float(s["counts"] == mj["sample"]["counts"] == {"A": 5, "O": 3, "B": 0, "AB": 2}), 1.0, 0.0))
    checks.append(("見本: 10人の型の並びが ketsueki.json と同じ", float(s["types"] == mj["sample"]["types"]), 1.0, 0.0))
    checks.append(("見本: 数え直し（素朴なループ）= 10人の型・4つの人数", float(rc["types"] == s["types"] and rc["counts"] == s["counts"]), 1.0, 0.0))
    checks.append(("見本: 1万回の最初の1回の「そろった」= 見本の4つの人数から数えた結果", float(bool(r["ok"][0]) == all(v > 0 for v in s["counts"].values())), 1.0, 0.0))
    checks.append(("見本の札は人数を並べるだけ（そろわなかった等を言わない）",
                   float(CARD_TEXT["s2"] == "A型5人・O型3人・B型0人・AB型2人" and not any(w in CARD_TEXT["s1"] + CARD_TEXT["s2"] for w in ("そろわ", "欠け", "足りない", "外れ"))), 1.0, 0.0))
    checks.append(("見本の札の終わり <= 数え上げの始まり（次の場面に残さない）", float(CARDS["s2"][2] <= T_H0 + 1e-9 and CARDS["s1"][2] <= T_H0), 1.0, 0.0))
    slots = sample_slots()
    checks.append(("見本: 全員が名札の色の列に入る・B の列は空（4つの列は同じ見た目で描く）", float(len(slots) == 10 and sum(1 for c, _ in slots if c == 2) == 0), 1.0, 0.0))
    th5, th20 = b["twist"]["theory"]["5"], b["twist"]["theory"]["20"]
    checks.append(("ひねり 5人 = ketsueki.json（1,498回）", float(r["tw5"]), float(mj["twist"]["sim"]["5"]["ok"]), 0.0))
    checks.append(("ひねり 20人 = ketsueki.json（8,690回）", float(r["tw20"]), float(mj["twist"]["sim"]["20"]["ok"]), 0.0))
    checks.append(("ひねり 5人: 理論値と ±1.5ポイント以内・いちばん近いきざみ=1回", float(abs(r["tw5"] / R - th5) <= 0.015 and nearest_step(r["tw5"] / R) == 1 == nearest_step(th5)), 1.0, 0.0))
    checks.append(("ひねり 20人: 理論値と ±1.5ポイント以内・いちばん近いきざみ=9回", float(abs(r["tw20"] / R - th20) <= 0.015 and nearest_step(r["tw20"] / R) == 9 == nearest_step(th20)), 1.0, 0.0))
    checks.append(("ひねりの札「4つそろうのは、5人なら10回に1回。20人なら10回に9回。」", float(CARD_TEXT["tw"] == "4つそろうのは、5人なら10回に1回。\n20人なら10回に9回。"), 1.0, 0.0))
    checks.append(("札の数字 5,399 が結果と同じ", float(f"{r['oks']:,}回" in CARD_TEXT["a1"] and r["oks"] == 5399), 1.0, 0.0))
    checks.append(("札の数字 3,589 が結果と同じ（理由②）", float(f"{r['cnt'][4]:,}回" in CARD_TEXT["rs2"] and r["cnt"][4] == 3589), 1.0, 0.0))
    checks.append(("理由①「AB型は、10人に1人」= 割合 10%（日赤）", float(abs(P_MAIN[3] - 0.1) < 1e-12 and CARD_TEXT["rs1"] == "AB型は、10人に1人しかいない。"), 1.0, 0.0))
    checks.append(("締めの札「あなたの職場や家族は、4つそろっていますか？」（性格の話に触れない）",
                   float(CARD_TEXT["q"].replace("\n", "") == "あなたの職場や家族は、4つそろっていますか？"), 1.0, 0.0))
    pre = [CARD_TEXT[k_] for k_ in CARD_ORDER[:CARD_ORDER.index("ans")]] + BIG_Q + ["忘年会の血液型", "1万回ためして", "確かめる →"]
    bad = [s_ for s_ in pre if any(w_ in s_ for w_ in ("3,589", "5,399", "10回に5回", "少ない", "めずらしい", "そろわなかった", "欠け"))]
    checks.append(("答えの前の札・問いに、数・答え・AB を目立たせる言葉が出ない", float(not bad), 1.0, 0.0))
    checks.append(("AB だけを目立たせる絵（帯の dim・名札）は 答えより後の場面だけ", float(T_RS1 > T_REV and T_RS2 > T_REV), 1.0, 0.0))
    checks.append(("分母: 割合の札にだけ付く（「1万回のうち」）。見本の札には付けない", float("1万回のうち" in CARD_TEXT["a1"] and "のうち" not in CARD_TEXT["s2"]), 1.0, 0.0))
    checks.append(("ルール札は1枚1文・25字まで", float(all(len(CARD_TEXT[k_].replace("\n", "")) <= 25 for k_ in ("r1", "r2"))), 1.0, 0.0))
    checks.append(("「真ん中」を使わない（札・問い）", float(not any("真ん中" in s_ for s_ in list(CARD_TEXT.values()) + BIG_Q)), 1.0, 0.0))
    checks.append(("血液型4つの色は別々・赤（RED）を使わない", float(len(set(TYPE_COL.values())) == 4 and RED not in TYPE_COL.values()), 1.0, 0.0))
    checks.append(("ほかの型が0人 = 1,012回（AB 以外で欠けた回・合計1万）", float(r["cnt"][1] + r["cnt"][2] + r["cnt"][3]), float(R - r["oks"] - r["cnt"][4]), 0.0))
    cols_ = {}
    adj = True
    for i_, (c_, pos_) in enumerate(sample_slots()):
        cols_.setdefault(c_, []).append(SEAT[LOOK[i_]][0])
    for lst in cols_.values():
        adj = adj and all(lst[j] != lst[j + 1] for j in range(len(lst) - 1))
    checks.append(("見本: 同じ列で同じ部品の人が隣り合わない・見た目10通りすべて使う", float(adj and sorted(LOOK) == list(range(10))), 1.0, 0.0))
    checks.append(("服の色に血液型の4色（紫・緑など）を使わない（色ちがいは茶・灰・ピンク）", float(all(t_ in ("brown", "gray", "pink", None) for _b, _f, t_ in SEAT)), 1.0, 0.0))
    checks.append(("見本: 人の幅が列の幅の8〜9割・A 列の5人が枠（y 112〜692）に収まる",
                   float(0.8 <= SAMPLE_H * pimg(1, None).get_width() / pimg(1, None).get_height() / 208.0 <= 0.9
                         and 125 + min(100.0, (685.0 - 125.0 - SAMPLE_H) / 4) * 4 + SAMPLE_H <= 692), 1.0, 0.0))
    checks.append(("日付欄 12.03", float(note.DATE == "12.03"), 1.0, 0.0))
    s2 = min(big_size(840.0), 108.0)
    checks.append(("問い2行: 文字は24px以上・2行は同じ大きさ", float(s2 >= 24), 1.0, 0.0))
    checks.append(("問い2行: いちばん長い行が 840px 以内", float(max(core.text_width(l, s2) for l in BIG_Q) <= 840.5), 1.0, 0.0))
    checks.append(("問い2行: 横幅いっぱい近く（いちばん長い行 700px 以上）", float(max(core.text_width(l, s2) for l in BIG_Q) >= 700), 1.0, 0.0))
    checks.append(("問い2行: 1行目の上端が iPhone で隠れる y=370 より下", float(540 - s2 / 2 >= 370), 1.0, 0.0))
    checks.append(("問いの文: 「10人の忘年会。／血液型は4つ全部そろう？」", float(BIG_Q == ["10人の忘年会。", "血液型は4つ全部そろう？"]), 1.0, 0.0))
    for s_, ta, tb in cards():
        n_ = len(s_.replace("\n", ""))
        nd = max(0.12 * n_ + 1.0, 0.5 + max(len(x) for x in s_.split("\n")) / 6.0)
        checks.append((f"札「{s_.replace(chr(10), '')}」が読み切れる（{tb - ta:.2f}秒 / 要る {nd:.2f}秒）", float(tb - ta >= nd - 1e-9), 1.0, 0.0))
    for nm, a_, b_ in SCENES:
        checks.append((f"場面「{nm}」が 3秒以上（{b_ - a_:.1f}秒）", float(b_ - a_ >= 3.0), 1.0, 0.0))
    ordered = sorted(CARDS.values(), key=lambda c: c[1])
    checks.append(("札どうしが重ならない（同じ場所に2枚出ない）", float(all(ordered[i][2] <= ordered[i + 1][1] + 1e-9 for i in range(len(ordered) - 1))), 1.0, 0.0))
    checks.append(("台本の順: 札の出る順が 台本どおり", float([k_ for k_, _ in sorted(CARDS.items(), key=lambda kv: kv[1][1])] == CARD_ORDER), 1.0, 0.0))
    checks.append(("結果が見える時間: 1万回の数え上げのあと 答えまで 1.0秒以上", float(T_REV - (T_HC + CNT) >= 1.0), 1.0, 0.0))
    checks.append(("長さ 45〜58秒", float(45.0 <= DURATION <= 58.0), 1.0, 0.0))
    checks.append(("登録の札: 最後の3秒だけ（締めの場面の中）・声なし", float(DURATION - 3.0 >= T_Q), 1.0, 0.0))
    checks.append(("登録の札は 人・机（締めの絵）に重ならない", float(BTN_Y - 38 > CLOSING_BOTTOM), 1.0, 0.0))
    checks.append(("登録の札は 締めの問いの札（y 1320〜）に重ならない", float(620 + BTN_Y + 38 < 1320), 1.0, 0.0))
    checks.append(("締めの問いの札は 登録の札の出る間も出ている", float(CARDS["q"][2] >= DURATION - 0.2), 1.0, 0.0))
    checks.append(("人の部品が小さすぎない（奥300px・手前360px のバスト）", float(seat_geom(0)[2] >= 300 and seat_geom(1)[2] >= 360), 1.0, 0.0))
    checks.append(("人は部品4種の色ちがい・左右反転で10人（同じ見た目が3人以上いない）", float(max(SEAT.count(x) for x in SEAT) <= 2), 1.0, 0.0))
    cf = change_fraction(0.0, 1.0)
    checks.append(("冒頭 0〜1秒で 画面の15%以上が動く", float(cf >= 0.15), 1.0, 0.0))
    check_answers(checks)
    print(f"  冒頭 0〜1秒の変化: {cf:.1%}（0〜0.3秒 {change_fraction(0.0, 0.3):.1%}）")


def lint():
    n = int(round(DURATION * FPS))
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    core._LOG = []
    first = probe = None
    for i in range(n):
        core._CUR_T = i / FPS
        ctx = cairo.Context(surf)
        draw(ctx, i / FPS)
        if i == 0:
            surf.flush()
            first = np.frombuffer(bytes(surf.get_data()), np.uint8).copy()
        elif i == int(0.3 * FPS):
            surf.flush()
            probe = np.frombuffer(bytes(surf.get_data()), np.uint8).copy()
    log, core._LOG = core._LOG, None
    problems = core.preflight(log, first, probe, DURATION, build_audio())
    if problems:
        print("公開前チェック相当: 要対応")
        for p_ in problems:
            print("  -", p_)
    else:
        print("公開前チェック相当: OK")
    return problems


def report_full():
    r = results()
    s = sample0()
    print(f"長さ {DURATION:.1f}秒  ルール {T_R1:.1f}/{T_R2:.1f}  見本 {T_S0:.1f}-{T_H0:.1f}  1万回 {T_H0:.1f}  答え {T_REV:.1f}  理由 {T_RS1:.1f}/{T_RS2:.1f}  ひねり {T_TW:.1f}  締め {T_Q:.1f}")
    print("  場面の長さ: " + "  ".join(f"{nm} {b - a:.1f}秒" for nm, a, b in SCENES))
    print(f"  そろった: {r['oks']:,}回/1万回  答え: {r['key']}  AB が0人 {r['cnt'][4]:,}回  ひねり 5人 {r['tw5']:,}回 20人 {r['tw20']:,}回")
    print(f"  見本: {s['counts']}")
    print("  選択肢:", " / ".join(f"{'ABC'[i]}:{v}" for i, v in enumerate(LABELS)), "正解:", "ABC"[INTRO.correct])
    for k_, (s_, a_, b_) in CARDS.items():
        print(f"  札 {k_} {a_:.1f}-{b_:.1f}: {s_.replace(chr(10), ' / ')}")


def stills_all():
    from PIL import Image
    ts = [0.0, 0.4, 1.0, 2.2,
          T_R1 + 0.9, T_R1 + 4.2, T_R2 + 0.9, T_R2 + 3.0,
          T_S0 + 1.2, T_S0 + 2.8, T_S0 + 4.4, T_S0 + SAMPLE_LEN - 0.6,
          T_HC + 0.8, T_HC + CNT + 0.3, T_REV + 1.2, T_REV + 4.5,
          T_RS1 + 1.8, T_RS2 + 0.9, T_RS2 + 2.6, T_TW + 1.5, T_TW + 4.0, T_Q + 0.6, DURATION - 1.0, DURATION - 0.8]
    stills(draw, ts, OUT)
    for old in OUT.glob("w480_*.png"):
        old.unlink()
    paths = sorted(OUT.glob("still_*.png"))
    ims = []
    for p in paths:
        im = Image.open(p).convert("RGB")
        im480 = im.resize((480, int(round(im.height * 480 / im.width))))
        im480.save(OUT / f"w480_{p.name[6:]}")
        ims.append(im480)
    cols = 4
    rows = (len(ims) + cols - 1) // cols
    cw_, ch_ = 480, ims[0].height
    sheet = Image.new("RGB", ((cw_ + 6) * cols, (ch_ + 6) * rows), (60, 60, 60))
    for i, im in enumerate(ims):
        sheet.paste(im, ((i % cols) * (cw_ + 6), (i // cols) * (ch_ + 6)))
    sheet.save(OUT / "contact_480.png")
    print("原寸: still_*.png / 480px幅: w480_*.png / 一覧: sheet.png・contact_480.png ->", OUT)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    report_full()
    if "--nocheck" not in sys.argv:
        run_checks()
    if "--stills" in sys.argv:
        stills_all()
    elif "--lint" in sys.argv:
        lint()
    else:
        render(draw, DURATION, OUT / f"{SLUG}.mp4", build_audio())
        print("完成:", OUT / f"{SLUG}.mp4")

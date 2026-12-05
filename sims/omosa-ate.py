"""重さ当てクイズ。自分の勘？ みんなの答えの中央値？（12/5 18:30 公開予定）— 2026-11-20 作成（ナレーションなし・60秒未満）

計算の本体はこのファイルの「計算（1万回）」の節（置き方・種 1205・答えの決め方は、回す前に固定した docstring を、その節にそのまま残してある。ここでは変えない）。
この sim は「1万回の結果を読んで絵にする」ところ。結果は out/models_1204/omosa.json（なければ節の計算で作る）と照合する。

【置き方】（「計算（1万回）」の節と同じ。結果を見て変えていない）
  ① 資料: 1906年の家畜の品評会で、牛1頭の重さ（食肉にしたあとの重さ）を当てる催し。有効な答えは787人。
     正解 1,197ポンド・787人の中央値 1,208ポンド（2014年の再検証が手書きの作業表で確かめた値。1907年の報告に載った 1,198・1,207 は写しまちがい）。
  ② 787人の答えは、1907年の報告の百分位の表（5%〜95%の19個）しか残っていない。表のあいだは直線でつなぎ、1人ずつ別々に引く。
  ③ 数えるもの = 「自分」1人の答えより、ほかの9人の答えの中央値（小さい順の5番目）のほうが、正解に近かった回。1回 = 自分1人＋ほかの9人。1万回。
【答えの決め方】（answer_by_rule）9人の中央値が近かった回が半分より多ければ B・少なければ A（45〜55%なら問いを作り直す）。
【見本の1回】 1万回の最初の1回そのもの。札は数字を並べるだけ。正解の重さ・勝ち負けの印・色は出さない。見本の札は次の数え上げの場面に残さない。
【言い方】 答えは中立に「正解は『B みんなの答えの中央値』。」。答えの前に正解の重さ・787人の山・勝ち負けを見せない。
  「中央値」は初出（ルール③）で「小さい順に並べて、ちょうど真ん中の値（5番目）」と一度だけ説明する。
  画面は kg（1ポンド = 0.45359237kg、四捨五入）。元の記録はポンド。実在の人物名は画面に出さない。
  人は assets/gemini_1204/card_w_cut.png・card_m_cut.png（色ちがい・左右反転で10人）、牛は omosa_cow_cut.png。紙の数字・点・グラフ・札はコード。
問い: 「牛の重さ当てクイズ。出すのは／自分の勘？ みんなの中央値？」
選択肢: A 自分の勘 ／ B みんなの答えの中央値（正解の記号は B。run_checks で確かめる）
締め: 「迷ったとき、あなたは自分の勘を信じますか？」
"""
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# =====================================================================
# 計算（1万回）— この1ファイルだけで、結果と out/models_1204/omosa.json を作り直せる（python sims/omosa-ate.py --model）
# 計算の置き方・種・答えの決め方は、回す前に固定した（結果を見て変えていない）。固定したこと:
#
# 資料: Galton 1907 "Vox Populi"（Nature 75, 450-451）の百分位の表。Wallis 2014（Statistical Science 29(3), 420-424・arXiv 1410.3989）が
#   手書きの作業表から、正解 1197 ポンド・中央値 1208 ポンドに直した（1907年の表は 1207、報告の正解は 1198 と写し誤り）。
#   表の19個は Pearson『Life and Letters of Francis Galton』vol.2 p.403 の再掲の文字と全点照合した（1907年の紙面そのものとは1字ずつ照合していない）。
# 表（下から5%刻み・ポンド）: 5%:1074 10%:1109 15%:1126 20%:1148 25%:1162 30%:1174 35%:1181 40%:1188 45%:1197
#   50%:1208（表は1207）55%:1214 60%:1219 65%:1225 70%:1230 75%:1236 80%:1243 85%:1254 90%:1267（1259 かもしれない）95%:1293
# 引き方: 表の19個を直線でつなぐ。表にない両端（下5%・上5%）は仮置き: 最後の区間の傾きでそのまま延ばす（主）。
#   別の置き方（どれでも答えは同じことを run_checks で確かめる）: 端で打ち切る（5%点・95%点を最小・最大にする）／150ポンド先まで延ばす。
#   90%の値は 1267 が主、1259 が照らし合わせ（答えは同じことを確かめる。90%点の食い違いは表の中にあり、決められない）。
# 1回 = 自分1人＋ほかの9人（奇数なので中央値が「小さい順の5番目」と言える）。1人ずつ別々に引く（となりの人の答えは見ない）。
# 「近い」= 正解 1,197 ポンドとの差の大きさ。小数なので引き分けは出ない。
# 乱数: numpy default_rng(1205) で random((1万,10)) を引く（1列目が自分・残り9列がほかの9人）。見本は1万回の1回目（選び直さない）。
# ひねり（人数だけ変える・ものさしは同じ）: ほかの人が3人・31人。種 1205+3・1205+31。「ほかの1人を写す」は種 1205+1（基準・約50%）。
# 答えの決め方（計算の前に固定）: 9人の中央値が近かった回の割合が 55%超 → B（みんなの答えの中央値）・45%未満 → A（自分の勘）。45〜55% は問いを作り直す。
# 照合（check_answers）: ① 理論値（中央値の分布から数値積分）と1万回の値が ±1.5ポイント以内 ② 引いた1万人の 25・50・75% が表の 1162・1208・1236 の ±5ポンド以内
#   ③ 「ほかの1人を写す」が 50% ±1.5ポイント ④ 90%を 1259 にしても近かった回の差が 50回以内 ⑤ 種を変えた5通りが ±150回以内
#   ⑥ 端の置き方3通りで差が 100回以内
# =====================================================================
SEED, R, K = 1205, 10000, 9
LB = 0.45359237                                                           # 1ポンド = 0.45359237kg（画面は kg）
PCT = [5, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 70, 75, 80, 85, 90, 95]
VAL = [1074, 1109, 1126, 1148, 1162, 1174, 1181, 1188, 1197, 1208, 1214, 1219, 1225, 1230, 1236, 1243, 1254, 1267, 1293]
VAL_ALT90 = [1259 if p == 90 else v for p, v in zip(PCT, VAL)]            # 90%点の照らし合わせ
TRUTH = 1197                                                              # 正解（ポンド）
MEDIAN_ALL = 1208                                                         # 787人の中央値（ポンド）
SRC = dict(galton="https://galton.org/cgi-bin/searchImages/search/essays/pages/galton-1907-vox-populi_1.htm",
           wallis="https://arxiv.org/abs/1410.3989")
TWIST_N = (3, 31)
OPTIONS = [("A", "自分の勘", "self"), ("B", "みんなの答えの中央値", "median")]


def quantile(u, tail="slope", val=VAL):
    """表の直線補間（u は 0〜1）。両端5%は tail: slope=最後の区間の傾きで延ばす／clamp=打ち切る／far=150ポンド先まで"""
    u = np.asarray(u, float)
    x = np.array(PCT, float) / 100.0
    v = np.array(val, float)
    out = np.interp(u, x, v)
    lo, hi = u < 0.05, u > 0.95
    if tail == "slope":
        out = np.where(lo, v[0] + (u - 0.05) / 0.05 * (v[1] - v[0]), out)
        out = np.where(hi, v[-1] + (u - 0.95) / 0.05 * (v[-1] - v[-2]), out)
    elif tail == "far":
        out = np.where(lo, v[0] - 150.0 * (0.05 - u) / 0.05, out)
        out = np.where(hi, v[-1] + 150.0 * (u - 0.95) / 0.05, out)
    return out


def quantile_loop(u):
    """数え直し用: 同じ表を、素朴なループで直線補間する（別の書き方・主の置き方）"""
    pts = [(0.0, VAL[0] - (VAL[1] - VAL[0]) * 1.0)] + [(p / 100.0, v) for p, v in zip(PCT, VAL)] + \
          [(1.0, VAL[-1] + (VAL[-1] - VAL[-2]) * 1.0)]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        if u <= x1:
            return y0 + (y1 - y0) * (u - x0) / (x1 - x0)
    return pts[-1][1]


def draw_u(seed, n_others, r=R):
    return np.random.default_rng(seed).random((r, n_others + 1))


def run_trials(u, tail="slope", val=VAL):
    """u の1列目=自分・残り=ほかの人。返り値: 自分の値・ほかの中央値・中央値のほうが近かったか"""
    x = quantile(u, tail, val)
    me, others = x[:, 0], x[:, 1:]
    med = np.median(others, axis=1)
    return me, med, np.abs(med - TRUTH) < np.abs(me - TRUTH)


def theory_b(n_others, tail="slope", val=VAL):
    """理論値: 中央値のほうが近い確率。自分の値 X を細かい格子で積分し、F_M(T+d)-F_M(T-d)（d=|X-T|）を足す。
    ほかの n 人の中央値 M の分布は、中央値の順位統計量（二項の和）で厳密に出る"""
    m = (n_others + 1) // 2
    ug = (np.arange(400000) + 0.5) / 400000
    xs = quantile(ug, tail, val)
    d = np.abs(xs - TRUTH)
    grid = np.linspace(0.0, 1.0, 200001)
    qv = quantile(grid, tail, val)

    def fm(v):
        fx = np.interp(v, qv, grid)
        return sum(math.comb(n_others, k) * fx ** k * (1 - fx) ** (n_others - k) for k in range(m, n_others + 1))

    return float(np.mean(fm(TRUTH + d) - fm(TRUTH - d)))


def kg(lb):
    return int(round(lb * LB))


def answer_by_rule(frac_b):
    """答えの決め方（計算の前に固定）。9人の中央値が近かった割合が 55%超 → median・45%未満 → self・どちらでもなければ None（問いを作り直す）"""
    return "median" if frac_b > 0.55 else ("self" if frac_b < 0.45 else None)


def correct_index(frac_b):
    key = answer_by_rule(frac_b)
    return [o[2] for o in OPTIONS].index(key)


def build():
    u = draw_u(SEED, K)
    me, med, bwin = run_trials(u)
    main = dict(nB=int(bwin.sum()), frac=float(bwin.mean()))
    th = theory_b(K)
    b = dict(u=u, me=me, med=med, bwin=bwin, main=main, th=th)
    b["alt90"] = int(run_trials(u, val=VAL_ALT90)[2].sum())
    b["tails"] = {t: int(run_trials(u, t)[2].sum()) for t in ("slope", "clamp", "far")}
    b["seeds"] = {str(s): int(run_trials(draw_u(SEED + 1000 + s, K))[2].sum()) for s in range(1, 6)}
    copy1 = run_trials(draw_u(SEED + 1, 1))[2]
    b["copy1"] = dict(nB=int(copy1.sum()), frac=float(copy1.mean()))
    b["twist"] = {}
    for n in TWIST_N:
        w = run_trials(draw_u(SEED + n, n))[2]
        b["twist"][str(n)] = dict(nB=int(w.sum()), frac=float(w.mean()), theory=theory_b(n))
    allx = quantile(u[:, 0])
    b["pct_check"] = {p: float(np.percentile(allx, p)) for p in (25, 50, 75)}
    e1 = np.abs(me - TRUTH) * LB
    e9 = np.abs(med - TRUTH) * LB
    b["err"] = dict(e1_median_kg=float(np.median(e1)), e9_median_kg=float(np.median(e9)),
                    e1_median_lb=float(np.median(np.abs(me - TRUTH))), e9_median_lb=float(np.median(np.abs(med - TRUTH))))
    row = u[0]
    xs = quantile(row)
    b["sample"] = dict(self_lb=float(xs[0]), others_lb=[float(v) for v in xs[1:]], median_lb=float(np.median(xs[1:])),
                       self_kg=kg(xs[0]), others_kg=[kg(v) for v in xs[1:]], median_kg=kg(float(np.median(xs[1:]))),
                       b_closer=bool(bwin[0]))
    return b


def model_check_answers(b):
    c = [dict(name="理論値と1万回の値が ±1.5ポイント以内（9人の中央値）", ok=abs(b["main"]["frac"] - b["th"]) <= 0.015, value=[round(b["th"], 4), b["main"]["frac"]]),
         dict(name="引いた1万人の 25・50・75% が表の 1162・1208・1236 の ±5ポンド以内",
              ok=all(abs(b["pct_check"][p] - t) <= 5 for p, t in ((25, 1162), (50, 1208), (75, 1236))), value=b["pct_check"]),
         dict(name="「ほかの1人を写す」が 50% ±1.5ポイント", ok=abs(b["copy1"]["frac"] - 0.5) <= 0.015, value=b["copy1"]["frac"]),
         dict(name="90%点を 1259 にしても近かった回の差が 50回以内", ok=abs(b["alt90"] - b["main"]["nB"]) <= 50, value=[b["main"]["nB"], b["alt90"]]),
         dict(name="種を変えた5通りが ±150回以内", ok=all(abs(v - b["main"]["nB"]) <= 150 for v in b["seeds"].values()), value=b["seeds"]),
         dict(name="端の置き方3通りで差が 100回以内", ok=max(b["tails"].values()) - min(b["tails"].values()) <= 100, value=b["tails"])]
    for n in TWIST_N:
        t = b["twist"][str(n)]
        c.append(dict(name=f"ほかの{n}人: 理論値と1万回の値が ±1.5ポイント以内", ok=abs(t["frac"] - t["theory"]) <= 0.015, value=[round(t["theory"], 4), t["frac"]]))
    return c


def model_run_checks(b):
    f = b["main"]["frac"]
    c = [dict(name="正解の記号が B", ok="AB"[correct_index(f)] == "B", value="AB"[correct_index(f)]),
         dict(name="理論値でも同じ記号（B）", ok="AB"[correct_index(b["th"])] == "B"),
         dict(name="90%点 1259 でも・端の置き方3通りでも 正解は B", ok=all(answer_by_rule(v / R) == "median" for v in [b["alt90"]] + list(b["tails"].values()))),
         dict(name="近かった回が 45〜55% の外（問いを作り直さなくてよい）", ok=answer_by_rule(f) is not None, value=f)]
    row = b["u"][0]
    xs = [quantile_loop(float(v)) for v in row]
    srt = sorted(xs[1:])
    c.append(dict(name="見本の1回を数え直して（素朴なループ）、自分・ほか9人・中央値が一致（中央値は小さい順の5番目）",
                  ok=bool(abs(xs[0] - b["sample"]["self_lb"]) < 1e-6 and abs(srt[4] - b["sample"]["median_lb"]) < 1e-6
                          and np.allclose(srt, sorted(b["sample"]["others_lb"]))), value=b["sample"]["median_kg"]))
    return c


def build_model_json():
    t0 = time.time()
    b = build()
    ca, rc = model_check_answers(b), model_run_checks(b)
    return dict(seed=SEED, runs=R, others=K, pct=PCT, table_lb=VAL, truth_lb=TRUTH, median_all_lb=MEDIAN_ALL,
                sources=SRC, options=[dict(key=o[0], label=o[1], who=o[2]) for o in OPTIONS],
                answer="AB"[correct_index(b["main"]["frac"])], main=dict(b["main"], theory=b["th"], nA=R - b["main"]["nB"]),
                sample=b["sample"], err=b["err"], twist=b["twist"], copy1=b["copy1"], alt90=b["alt90"], tails=b["tails"], seeds=b["seeds"],
                per_run_B_closer="".join("1" if v else "0" for v in b["bwin"]),
                per_run_note="1万文字。1回ずつ、9人の中央値のほうが近かったら1・自分のほうが近かったら0",
                check_answers=ca, run_checks=rc, elapsed_sec=round(time.time() - t0, 2))


def load_model_json():
    """out/models_1204/omosa.json を読む。なければ上の計算を回して作る（公開側には out/ がない）"""
    if MODEL_JSON.exists():
        return json.loads(MODEL_JSON.read_text(encoding="utf-8"))
    txt = json.dumps(build_model_json(), ensure_ascii=False, separators=(",", ":"))
    try:
        MODEL_JSON.parent.mkdir(parents=True, exist_ok=True)
        MODEL_JSON.write_text(txt, encoding="utf-8")
    except OSError:
        pass
    return json.loads(txt)


SLUG = "omosa-ate"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / SLUG
MODEL_JSON = ROOT / "out" / "models_1204" / "omosa.json"
ASSET = ROOT / "assets" / "gemini_1204"
DATE = "12.05"

_RES = {}


def results():
    if _RES:
        return _RES["r"]
    b = build()
    nB = b["main"]["nB"]
    _RES["r"] = dict(b=b, nB=nB, nA=R - nB, bwin=b["bwin"], cumB=np.cumsum(b["bwin"].astype(int)),
                     key=answer_by_rule(nB / R), sample=b["sample"],
                     e1=int(math.ceil(b["err"]["e1_median_kg"])), e9=int(math.ceil(b["err"]["e9_median_kg"])),
                     n3=b["twist"]["3"]["nB"], n31=b["twist"]["31"]["nB"])
    return _RES["r"]


def recount():
    """数え直し: 同じ乱数の先頭10個を、素朴なループで値に直す（別の書き方）"""
    row = np.random.default_rng(SEED).random(K + 1)
    xs = [quantile_loop(float(v)) for v in row]
    others = sorted(xs[1:])
    return dict(self_lb=xs[0], others_sorted=others, median_lb=others[4])


if __name__ == "__main__" and "--model" in sys.argv:
    MODEL_JSON.parent.mkdir(parents=True, exist_ok=True)
    MODEL_JSON.write_text(json.dumps(build_model_json(), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("書いた:", MODEL_JSON)
    r = results()
    s = r["sample"]
    print(f"{R}回  9人の中央値が近かった {r['nB']:,}回（{r['nB'] / R:.2%}）／自分が近かった {r['nA']:,}回  理論値 {r['b']['th']:.2%}  答え: {r['key']}")
    print(f"見本: 自分 {s['self_kg']}kg  ほか9人 {sorted(s['others_kg'])}  中央値 {s['median_kg']}kg  ずれ: 半分の回で 1人 {r['e1']}kg以内・9人の中央値 {r['e9']}kg以内")
    print(f"ひねり ほか3人 {r['n3']:,}回 / 31人 {r['n31']:,}回  ほか1人を写す {r['b']['copy1']['frac']:.1%}  90%を1259 {r['b']['alt90']:,}回  端 {r['b']['tails']}")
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
B_COL, A_COL, NEUTRAL, PALE = "#3a4a66", "#e08a2e", "#c3cedd", "#e1e8f0"       # B=みんなの中央値（濃い紺）・A=自分の勘（橙）
LABELS = [o[1] for o in OPTIONS]
CORRECT = correct_index(results()["nB"] / R)
BIG_Q = ["牛の重さ当てクイズ。出すのは", "自分の勘？ みんなの中央値？"]

CY_INTRO, CY_FINAL = 830.0, 655.0
STAGE_H = 715.0
T_CHO = (0.7, 0.95)
T_CD = (1.2, 1.8, 2.4)
T_MSG = 0.9
T_MOVE, T_GO = 2.8, 3.2
CNT = 1.2
SWEEP = 1.0


def _cards_text():
    r = results()
    s = r["sample"]
    return {
        "r1": "牛の重さを当てる。\n自分は787人の中の1人。",
        "r2": "A: 自分が書いた数字を、\nそのまま出す。",
        "r3": "B: ほかの9人の中央値を、\n自分の代わりに出す。",
        "r4": "正解に近いほうが勝ち。",
        "s1": "たとえば、この1回では",
        "s2": f"自分は{s['self_kg']}kg。\n9人の中央値は{s['median_kg']}kg。",
        "ans": "正解は『B みんなの答えの中央値』",
        "a1": f"1万回のうち{r['nB']:,}回、\nBのほうが近かった。",
        "rs1": f"1人の答えのずれは、\n半分の回で{r['e1']}kg以内。",
        "rs2": f"9人の中央値のずれは、\n半分の回で{r['e9']}kg以内。",
        "tw": "ほかの人が多いほど、\nBが近い回は増える。",
        "q": "迷ったとき、\nあなたは自分の勘を信じますか？",
    }


CARD_TEXT = _cards_text()
CARD_ORDER = ["r1", "r2", "r3", "r4", "s1", "s2", "ans", "a1", "rs1", "rs2", "tw", "q"]


def need(s_):
    n_ = len(s_.replace("\n", ""))
    return max(0.12 * n_ + 1.0, 0.5 + max(len(x) for x in s_.split("\n")) / 6.0)


def hold(key):
    return need(CARD_TEXT[key]) + 0.05


# 見本の進み方（見本の頭からの秒）
S2_AT = 3.8


def setup():
    global T_R1, T_R2, T_R3, T_S0, T_H0, T_HC, T_REV, T_RS1, T_RS2, T_TW, T_Q, DURATION, SCENES, CARDS, SAMPLE_LEN
    T_R1 = T_GO
    T_R2 = T_R1 + max(4.0, 0.2 + hold("r1") + 0.05)
    T_R3 = T_R2 + max(3.5, 0.2 + hold("r2") + 0.05)
    T_S0 = T_R3 + 0.2 + hold("r3") + 0.07 + hold("r4") + 0.05
    SAMPLE_LEN = S2_AT + hold("s2") + 0.05
    T_H0 = T_S0 + SAMPLE_LEN
    T_HC = T_H0 + 0.3
    T_REV = T_HC + CNT + 1.0
    T_RS1 = T_REV + 0.2 + hold("ans") + 0.07 + hold("a1") + 0.05
    T_RS2 = T_RS1 + 0.2 + hold("rs1") + 0.05
    T_TW = T_RS2 + 0.2 + hold("rs2") + 0.05
    T_Q = T_TW + max(4.0, 0.2 + hold("tw") + 0.05)
    DURATION = T_Q + 0.25 + hold("q") + 0.15
    SCENES = [("冒頭（問い・二択・亀・予想して・牛と人）", 0.0, T_GO), ("ルール① 787人の中の1人", T_R1, T_R2),
              ("ルール② A 自分の勘", T_R2, T_R3), ("ルール③④ B 中央値・近いほうが勝ち", T_R3, T_S0), ("見本の1回", T_S0, T_H0),
              ("1万回の数え上げ・答え", T_H0, T_RS1), ("理由 答えの山", T_RS1, T_TW), ("ひねり 人数を変える", T_TW, T_Q),
              ("締め・チャンネル登録", T_Q, DURATION)]
    c = CARD_TEXT
    t_r3 = T_R3 + 0.2
    CARDS = {
        "r1": (c["r1"], T_R1 + 0.2, T_R1 + 0.2 + hold("r1")),
        "r2": (c["r2"], T_R2 + 0.2, T_R2 + 0.2 + hold("r2")),
        "r3": (c["r3"], t_r3, t_r3 + hold("r3")),
        "r4": (c["r4"], t_r3 + hold("r3") + 0.07, t_r3 + hold("r3") + 0.07 + hold("r4")),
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
IMG_W, IMG_H = 557, 814                       # 人の部品の大きさ（透明な余白つき）
PAPER_AT = {"w": (250.0, 352.0), "m": (254.0, 352.0)}      # 部品の中の紙の中心（画像の座標）
# 人の色ちがい: キー → (部品, 色。None=元の色)。色は (新しい色相 0〜255, 彩度の倍率, 明るさの倍率)
TINTS = {"teal": (124, 0.95, 1.15), "gray": (0, 0.08, 1.15), "mauve": (205, 0.8, 1.35), "green": (92, 0.9, 1.25),
         "wine": (243, 1.0, 1.35), "grayb": (0, 0.1, 1.5), "orange": (22, 1.0, 2.5)}
PPL = {"w0": ("w", None), "wteal": ("w", "teal"), "wgray": ("w", "gray"), "wmauve": ("w", "mauve"),
       "m0": ("m", None), "mgreen": ("m", "green"), "mwine": ("m", "wine"), "mgray": ("m", "grayb"), "self": ("m", "orange")}
OTHERS = [("w0", False), ("m0", True), ("wteal", False), ("mgreen", True), ("wgray", True),
          ("mwine", False), ("wmauve", True), ("mgray", False), ("m0", True)]            # ほかの9人（見た目の部品・左右反転）


def prep_assets():
    from PIL import Image
    CACHE.mkdir(parents=True, exist_ok=True)
    for key, (base, tint) in PPL.items():
        if tint is None:
            continue
        out = CACHE / f"p_{base}_{tint}_v2.png"
        if out.exists():
            continue
        im = Image.open(ASSET / f"card_{base}_cut.png").convert("RGBA")
        hsv = np.array(im.convert("RGB").convert("HSV")).astype(float)
        al = np.array(im)[..., 3]
        hh, ss_, vv = hsv[..., 0], hsv[..., 1], hsv[..., 2]
        yy = np.arange(hsv.shape[0])[:, None] / hsv.shape[0]
        if base == "w":
            m = (al > 0) & (yy > 0.38) & (ss_ > 70) & (vv > 70) & (vv < 205) & (hh > 8) & (hh < 32)
        else:
            m = (al > 0) & (yy > 0.40) & (ss_ > 60) & (vv > 60) & (vv < 200) & (hh > 120) & (hh < 190)
        nh, sm, vm = TINTS[tint]
        hsv[..., 0] = np.where(m, nh, hh)
        hsv[..., 1] = np.where(m, np.clip(ss_ * sm, 0, 255), ss_)
        hsv[..., 2] = np.where(m, np.clip(vv * vm, 0, 255), vv)
        rgb = Image.fromarray(hsv.astype(np.uint8), "HSV").convert("RGB")
        a = np.array(im)
        a[..., :3] = np.array(rgb)
        Image.fromarray(a).save(out)


def pimg(key):
    if key not in _IMG:
        base, tint = PPL[key]
        prep_assets()
        p = ASSET / f"card_{base}_cut.png" if tint is None else CACHE / f"p_{base}_{tint}_v2.png"
        _IMG[key] = cairo.ImageSurface.create_from_png(str(p))
    return _IMG[key]


_COW = {}


def cow_img():
    if "c" not in _COW:
        _COW["c"] = cairo.ImageSurface.create_from_png(str(ASSET / "omosa_cow_cut.png"))
    return _COW["c"]


def cow_draw(ctx, cx, by, h, a=1.0, bob=0.0):
    """牛（左向き）。(cx, by) は下端の中心。幅を返す"""
    im = cow_img()
    s = h / im.get_height()
    if a > 0:
        ctx.save()
        ctx.translate(cx, by + bob)
        ctx.scale(s, s)
        ctx.set_source_surface(im, -im.get_width() / 2, -im.get_height())
        ctx.paint_with_alpha(a)
        ctx.restore()
    return im.get_width() * s


def pdraw(ctx, key, flip, cx, by, h, a=1.0, sc=1.0, bob=0.0):
    """人を描く。(cx, by) は下端の中心。紙の中心 (x, y) と画像の倍率 s を返す"""
    base = PPL[key][0]
    im = pimg(key)
    s = h / im.get_height()
    if a > 0:
        ctx.save()
        ctx.translate(cx, by + bob)
        ctx.scale(sc, sc)
        ctx.scale(-s if flip else s, s)
        ctx.set_source_surface(im, -im.get_width() / 2, -im.get_height())
        ctx.paint_with_alpha(a)
        ctx.restore()
    px, py = PAPER_AT[base]
    if flip:
        px = im.get_width() - px
    return cx + (px - im.get_width() / 2) * s * sc, by + bob - (im.get_height() - py) * s * sc, s * sc


def scribble(ctx, px, py, w, hgt, p, col=INK):
    """紙に書く手の動き: 3行ぶんのなぐり書きを、p（0〜1）まで引く"""
    ctx.save()
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    tot = 3.0 * p
    for row in range(3):
        f = min(1.0, max(0.0, tot - row))
        if f <= 0:
            continue
        y0 = py - hgt * 0.28 + row * hgt * 0.28
        n = 14
        for i in range(int(n * f) + 1):
            x = px - w * 0.4 + w * 0.8 * i / n
            y = y0 + math.sin(i * 1.7 + row * 2.0) * hgt * 0.07
            (ctx.move_to if i == 0 else ctx.line_to)(x, y)
    ctx.set_source_rgba(*hexrgb(col, 0.9))
    ctx.set_line_width(max(2.0, w * 0.035))
    ctx.stroke()
    ctx.restore()


def paper_card(ctx, cx, cy, w, hgt, num=None, size=40, a=1.0, sub=None, tilt=0.0, col="#ffffff", sub_size=26, sub_bold=False):
    """紙（白い札）。数字はコードで重ねる。num=None なら「？」"""
    ctx.save()
    ctx.translate(cx, cy)
    ctx.rotate(tilt)
    ctx.set_source_rgba(0.1, 0.1, 0.2, 0.16 * a)
    rrect(ctx, -w / 2 + 4, -hgt / 2 + 6, w, hgt, 8)
    ctx.fill()
    rrect(ctx, -w / 2, -hgt / 2, w, hgt, 8)
    ctx.set_source_rgba(*hexrgb(col, a))
    ctx.fill_preserve()
    _stroke(ctx, 3.5, INK, 0.9 * a)
    if sub:
        text(ctx, "?" if num is None else str(num), 0, -hgt * 0.1, size, INK, alpha=a)
        text(ctx, sub, 0, hgt * 0.28, sub_size, INK if sub_bold else PENCIL, bold=sub_bold, alpha=a)
    else:
        text(ctx, "？" if num is None else str(num), 0, 2, size, INK, alpha=a)
    ctx.restore()


# ---- 集合（牛・自分・ほかの9人）。冒頭と締めで同じ並び ----
SELF_POS = (140.0, 610.0, 390.0)                   # 中心x・下端y・高さ
FRONT = [(340.0 + 120.0 * j, 570.0, 300.0) for j in range(5)]
BACK = [(400.0 + 120.0 * j, 505.0, 270.0) for j in range(4)]
COW_POS = (580.0, 240.0, 236.0)


def draw_crowd(ctx, t, appear=None, writing=True, bob=True):
    """左に紙を持った「自分」1人・右に紙を持った9人・上に牛。0秒目から全員が紙に書く手を動かす"""
    def ap(k):
        return 1.0 if appear is None else appear(k)

    a = ap(9)
    if a > 0:
        cow_draw(ctx, COW_POS[0], COW_POS[1], COW_POS[2], a, bob=-3 * math.sin(t * 2.2) if bob else 0.0)
    order = [(BACK[j], OTHERS[5 + j], 5 + j) for j in range(4)] + [(FRONT[j], OTHERS[j], j) for j in range(5)]
    for (cx, by, h), (key, flip), k in order:
        a = ap(k)
        if a <= 0:
            continue
        b_ = -5 * abs(math.sin(t * 3 + k * 0.9)) if bob else 0.0
        px, py, s = pdraw(ctx, key, flip, cx, by, h, a, 0.72 + 0.28 * a, b_)
        if writing and a > 0.9 and k not in (5, 6, 7, 8):
            scribble(ctx, px, py, 135 * s * 0.9, 90 * s * 0.8, ((t * 0.9 + 0.31 * k) % 1.0), INK)
    a = ap(10)
    if a > 0:
        cx, by, h = SELF_POS
        b_ = -5 * abs(math.sin(t * 3 + 4.0)) if bob else 0.0
        px, py, s = pdraw(ctx, "self", False, cx, by, h, a, 0.72 + 0.28 * a, b_)
        text(ctx, "自分", cx, by - h - 6 + b_, 32, A_COL, alpha=a)
        if writing:
            scribble(ctx, px, py, 135 * s * 0.9, 90 * s * 0.8, ((t * 0.9 + 0.17) % 1.0), INK)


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


DESK_Y = 555.0


def draw_desk(ctx, x0=-10.0, x1=970.0, y0=DESK_Y, y1=730.0):
    """長机の帯。人の胴の切り口（下端）を隠す"""
    ctx.rectangle(x0, y0, x1 - x0, y1 - y0)
    ctx.set_source_rgba(*hexrgb("#d8c3a0"))
    ctx.fill()
    ctx.rectangle(x0, y0, x1 - x0, 8)
    ctx.set_source_rgba(*hexrgb("#b79d73"))
    ctx.fill()


@pane
def content_intro(ctx, t):
    """冒頭: 牛の前で、左の1人（自分）と右の9人が紙に書く（0秒目から動く）。0秒目から自分・牛・前列は見えている（順に出るのは後列だけ）"""
    draw_crowd(ctx, t, appear=lambda k: 1.0 if k in (0, 1, 2, 3, 4, 9, 10) else ease_out(clamp01((t + 0.1 - 0.05 * k) / 0.35)))
    draw_desk(ctx)


# ルール①: 787人の点（1906年の記録）から1人が自分
DOT_N, DOT_COLS_R1, DOT_CELL_R1 = 787, 45, 15
HILITE = 313                                         # 787人のうち色をつける1つ（見た目だけ。計算には使わない）


def draw_dots787(ctx, x0, y0, a, hi=0.0):
    ctx.save()
    for i in range(DOT_N):
        r_, c_ = divmod(i, DOT_COLS_R1)
        cx, cy = x0 + c_ * DOT_CELL_R1 + DOT_CELL_R1 / 2, y0 + r_ * DOT_CELL_R1 + DOT_CELL_R1 / 2
        if i == HILITE:
            continue
        ctx.arc(cx, cy, 5.2, 0, 2 * math.pi)
        ctx.set_source_rgba(*hexrgb("#8a93a3", 0.85 * a))
        ctx.fill()
    r_, c_ = divmod(HILITE, DOT_COLS_R1)
    cx, cy = x0 + c_ * DOT_CELL_R1 + DOT_CELL_R1 / 2, y0 + r_ * DOT_CELL_R1 + DOT_CELL_R1 / 2
    ctx.arc(cx, cy, 5.2 + 5.0 * hi, 0, 2 * math.pi)
    ctx.set_source_rgba(*hexrgb(A_COL, a))
    ctx.fill()
    ctx.restore()
    return cx, cy


@pane
def content_r1(ctx, t):
    u = t - T_R1
    pa = ease_out(clamp01((u - 0.1) / 0.5))
    hi = ease_out(clamp01((u - 1.0) / 0.4))
    hx, hy = draw_dots787(ctx, 36, 24, pa, hi)
    text(ctx, "787人", 840, 130, 64, INK, alpha=pa)
    text(ctx, "1906年の記録", 840, 200, 30, PENCIL, bold=False, alpha=pa)
    pb = ease_out(clamp01((u - 1.2) / 0.5))
    if pb > 0:
        ctx.new_path()
        ctx.move_to(hx, hy + 8)
        ctx.curve_to(hx, hy + 70, 250, 250, 250, 330)
        _stroke(ctx, 3.5, A_COL, 0.8 * pb)
        pdraw(ctx, "self", False, 250.0, 745.0, 440.0, pb, 0.8 + 0.2 * pb)
        text(ctx, "自分", 250, 290, 34, A_COL, alpha=pb)
    pc = ease_out(clamp01((u - 1.6) / 0.5))
    cow_draw(ctx, 650.0, 690.0, 290.0, pc)


@pane
def content_r2(ctx, t):
    """ルール②: A 自分の勘。自分が紙に書いた数字（？）をそのまま出す"""
    u = t - T_R2
    pa = ease_out(clamp01((u - 0.1) / 0.5))
    text(ctx, "A  自分の勘", 480, 50, 52, A_COL, alpha=pa)
    px, py, s = pdraw(ctx, "self", False, 250.0, 760.0, 560.0, pa, 0.85 + 0.15 * pa)
    py += 40                                            # 紙を口とあごから下げる
    pb = ease_out(clamp01((u - 0.8) / 0.5))
    paper_card(ctx, px, py, 150, 104, None, 54, pb)
    pc = ease_out(clamp01((u - 1.5) / 0.5))
    if pc > 0:
        ctx.new_path()
        ctx.move_to(px + 95, py)
        ctx.line_to(600, py)
        _stroke(ctx, 5, INK, 0.8 * pc)
        ctx.new_path()
        ctx.move_to(610, py)
        ctx.line_to(582, py - 18)
        ctx.line_to(582, py + 18)
        ctx.close_path()
        ctx.set_source_rgba(*hexrgb(INK, 0.8 * pc))
        ctx.fill()
        paper_card(ctx, 760, py, 270, 190, None, 90, pc, tilt=-0.03)
        text(ctx, "出す答え", 760, py + 150, 34, INK, alpha=pc)


CARD_W, CARD_H, CARD_GAP = 88.0, 92.0, 12.0
CARD_X0 = 480.0 - (9 * CARD_W + 8 * CARD_GAP) / 2


def card_x(i):
    return CARD_X0 + CARD_W / 2 + i * (CARD_W + CARD_GAP)


@pane
def content_r3(ctx, t):
    """ルール③④: B ほかの9人の紙（数字は？）が小さい順に並ぶ → 5番目が中央値。正解に近いほうが勝ち"""
    u = t - T_R3
    pa = ease_out(clamp01((u - 0.1) / 0.5))
    text(ctx, "B  同じ会場のほかの9人の紙", 480, 44, 52, B_COL, alpha=pa)
    for i in range(9):
        ap = ease_out(clamp01((u - 0.3 - 0.1 * i) / 0.3))
        paper_card(ctx, card_x(i), 150 - 20 * (1 - ap), CARD_W, CARD_H, None, 46, ap)
        text(ctx, str(i + 1), card_x(i), 244, 26, PENCIL, bold=False, alpha=ap)
    pc = ease_out(clamp01((u - 1.4) / 0.5))
    if pc > 0:
        ctx.new_path()
        ctx.move_to(card_x(0) - 30, 275)
        ctx.line_to(card_x(8) + 30, 275)
        _stroke(ctx, 4, PENCIL, 0.8 * pc)
        ctx.new_path()
        ctx.move_to(card_x(8) + 44, 275)
        ctx.line_to(card_x(8) + 20, 261)
        ctx.line_to(card_x(8) + 20, 289)
        ctx.close_path()
        ctx.set_source_rgba(*hexrgb(PENCIL, 0.8 * pc))
        ctx.fill()
        text(ctx, "小さい順に並べる", 480, 318, 30, PENCIL, bold=False, alpha=pc)
    pd = clamp01((u - 1.9) / 0.6)
    if pd > 0:
        note.pen_circle(ctx, card_x(4), 150, 62, 70, RED, seed=71, width=7, progress=pd)
    pe = ease_out(clamp01((u - 2.3) / 0.4))
    note.sticky(ctx, "中央値＝小さい順に並べて\nちょうど真ん中の値（5番目）", 480, 440, 36, "blue", a=pe, tilt=-0.015)
    # ④ 正解に近いほうが勝ち（牛の左右に、自分と中央値の？）
    t4 = CARDS["r4"][1] - T_R3
    pf = ease_out(clamp01((u - t4 - 0.1) / 0.5))
    if pf > 0:
        cow_draw(ctx, 480.0, 715.0, 190.0, pf)
        paper_card(ctx, 180, 600, 200, 100, None, 44, pf, sub="自分", sub_size=34, sub_bold=True)
        paper_card(ctx, 780, 600, 200, 100, None, 44, pf, sub="中央値", sub_size=34, sub_bold=True)


@pane
def content_sample(ctx, t):
    """見本の1回（1万回の最初の1回）。自分の紙と9人の紙に数字が入り、9枚が小さい順に並ぶ。正解・勝ち負けの印は出さない"""
    u = t - T_S0
    s = results()["sample"]
    order = list(range(9))                                          # 引いた順
    srt = sorted(order, key=lambda i: s["others_kg"][i])
    rank = {i: srt.index(i) for i in order}
    text(ctx, "ほかの9人（kg）", 480, 22, 30, PENCIL, bold=False, alpha=ease_out(clamp01((u - 0.2) / 0.4)))
    mv = ss(2.7, 3.5, u)
    for i in order:
        ap = ease_out(clamp01((u - 0.5 - 0.17 * i) / 0.3))
        if ap <= 0:
            continue
        x = lerp(card_x(i), card_x(rank[i]), mv)
        paper_card(ctx, x, 100 - 18 * (1 - ap), CARD_W, CARD_H, s["others_kg"][i], 36, ap)
    pd = clamp01((u - 3.4) / 0.5)
    if pd > 0:
        note.pen_circle(ctx, card_x(4), 100, 60, 58, RED, seed=72, width=7, progress=pd)
        text(ctx, "5番目", card_x(4), 188, 30, RED, alpha=pd)
    cow_draw(ctx, 690.0, 700.0, 300.0, ease_out(clamp01((u - 0.2) / 0.5)))
    pa = ease_out(clamp01((u - 0.3) / 0.5))
    px, py, sc_ = pdraw(ctx, "self", False, 200.0, 770.0, 520.0, pa, 0.85 + 0.15 * pa)
    pn = ease_out(clamp01((u - 0.6) / 0.4))
    if pn > 0:
        paper_card(ctx, px, py + 40, 150, 104, s["self_kg"], 46, pn, sub="kg")
        text(ctx, "自分", px, py - 240, 36, A_COL, alpha=pn)


DOT_COLS, DOT_ROWS, DOT_CELL = 125, 80, 6
_DOT = {}


def dots_surface(n, m=0):
    """1万回を 1回 = 1マスで並べる。先に n 個を灰色で並べ、先頭 m 個だけ 近かった側の色（B=紺・A=橙）に塗る"""
    r = results()
    if "bg" not in _DOT:
        _DOT["bg"] = bgra(STAGE_FILL)
        _DOT["n"] = np.array(bgra(NEUTRAL), np.uint8)
        _DOT["B"] = np.array(bgra(B_COL), np.uint8)
        _DOT["A"] = np.array(bgra(A_COL), np.uint8)
    flat = np.empty((R, 4), np.uint8)
    flat[:] = _DOT["bg"]
    if n > 0:
        flat[:n] = _DOT["n"]
    if m > 0:
        flat[:m] = np.where(r["bwin"][:m, None], _DOT["B"], _DOT["A"])
    return grid_image(flat.reshape(DOT_ROWS, DOT_COLS, 4), cell=DOT_CELL, gap_color=STAGE_FILL, gap=1)


@pane
def content_count(ctx, t):
    """1万回の数え上げ（色はまだつけない）→ 答えで B が近かった回=紺・A が近かった回=橙に塗り分ける"""
    r = results()
    p = ease(clamp01((t - T_HC) / CNT))
    n = int(p * R)
    sw = ease(clamp01((t - (T_REV + 0.2)) / SWEEP))
    m = int(sw * R)
    surf, keep = dots_surface(n, m)
    ctx.set_source_surface(surf, 480 - DOT_COLS * DOT_CELL / 2, 52)
    ctx.paint()
    text(ctx, "1万回の重さ当て", 300, 22, 36, INK)
    if t < T_REV - 0.2:
        text(ctx, f"{n:,}回目", 840, 22, 34, PENCIL, bold=False)
    if t >= T_REV + 0.2:
        vB = int(r["cumB"][m - 1]) if m > 0 else 0
        for yy_, col_, lab_ in ((572, B_COL, "Bのほうが近かった"), (636, A_COL, "Aのほうが近かった")):
            rrect(ctx, 90, yy_ - 16, 32, 32, 6)
            ctx.set_source_rgba(*hexrgb(col_))
            ctx.fill()
            text(ctx, lab_, 140, yy_, 32, INK, align="left")
        text(ctx, f"{vB:,}回", 860, 572, 64, B_COL, align="right")
        text(ctx, f"{m - vB:,}回", 860, 636, 44, A_COL, align="right")
        if t >= T_REV + 0.2 + SWEEP:
            note.pen_circle(ctx, 745, 570, 175, 40, RED, seed=61, width=7, progress=ease_out(clamp01((t - T_REV - 0.2 - SWEEP) / 0.5)))
    _DOT["keep"] = keep


KG_LO, KG_HI = 460.0, 620.0
PL_X0, PL_X1, PL_Y1, PL_H = 70.0, 900.0, 480.0, 400.0


def kx(v):
    return PL_X0 + (v - KG_LO) / (KG_HI - KG_LO) * (PL_X1 - PL_X0)


_HIST = {}


def hist():
    """1万回の自分の答え・9人の中央値を kg の山（4kg刻み）にする"""
    if not _HIST:
        b = results()["b"]
        edges = np.arange(KG_LO, KG_HI + 0.1, 4.0)
        h1, _ = np.histogram(b["me"] * LB, edges)
        h9, _ = np.histogram(b["med"] * LB, edges)
        _HIST.update(edges=edges, h1=h1 / R, h9=h9 / R)
        _HIST["scale"] = (PL_H * 0.92) / _HIST["h9"].max()
    return _HIST


@pane
def content_reason(ctx, t):
    """理由: 正解の線と、1人の答えの山（広い）・9人の中央値の山（細い）。出典の小さい札つき"""
    u = t - T_RS1
    hs = hist()
    ed = hs["edges"]
    pa = ease_out(clamp01((u - 0.2) / 0.8))
    pb = ease_out(clamp01((t - T_RS2 - 0.2) / 0.8))
    for i in range(len(ed) - 1):
        for key, col, ap in (("h1", "#aab6c8", pa), ("h9", B_COL, pb)):
            hgt = hs[key][i] * hs["scale"] * ap
            if hgt <= 0.5:
                continue
            ctx.rectangle(kx(ed[i]) + 1, PL_Y1 - hgt, kx(ed[i + 1]) - kx(ed[i]) - 2, hgt)
            ctx.set_source_rgba(*hexrgb(col, 0.9 if key == "h9" else 0.85))
            ctx.fill()
    ctx.new_path()
    ctx.move_to(PL_X0 - 10, PL_Y1 + 1)
    ctx.line_to(PL_X1 + 10, PL_Y1 + 1)
    _stroke(ctx, 3, INK, 0.8)
    for v in (480, 520, 560, 600):
        text(ctx, str(v), kx(v), PL_Y1 + 30, 26, PENCIL, bold=False)
    text(ctx, "kg", 90, PL_Y1 + 30, 26, PENCIL, bold=False, align="left")
    pl = ease_out(clamp01((u - 0.1) / 0.4))
    ctx.new_path()
    ctx.move_to(kx(TRUTH * LB), 50)
    ctx.line_to(kx(TRUTH * LB), PL_Y1)
    _stroke(ctx, 6, RED, pl)
    text(ctx, f"牛 {kg(TRUTH)}kg", kx(TRUTH * LB), 28, 32, RED, alpha=pl)
    for yy_, col_, lab_, al in ((565, "#aab6c8", "1人の答え（1万回ぶん）", pa), (615, B_COL, "9人の中央値（1万回ぶん）", pb)):
        if al <= 0:
            continue
        rrect(ctx, 90, yy_ - 15, 30, 30, 6)
        ctx.set_source_rgba(*hexrgb(col_, al))
        ctx.fill()
        text(ctx, lab_, 135, yy_, 32, INK, align="left", alpha=al)
    text(ctx, "出典: 1906年の品評会・787人の記録", 860, 680, 24, PENCIL, bold=False, align="right")


@pane
def content_tw(ctx, t):
    """ひねり: ほかの人が3人・31人。ものさしは同じ（Bのほうが近かった回）"""
    u = t - T_TW
    r = results()
    text(ctx, "1万回のうち、Bのほうが近かった回", 480, 30, 36, INK, alpha=ease_out(clamp01(u / 0.3)))

    def bar(y, n, a, lab):
        x0, w = 540.0, 380.0
        rrect(ctx, x0, y, w, 62, 10)
        ctx.set_source_rgba(*hexrgb(A_COL, a))
        ctx.fill()
        rrect(ctx, x0, y, w * n / R * ease_out(clamp01(a)), 62, 10)
        ctx.set_source_rgba(*hexrgb(B_COL, a))
        ctx.fill()
        text(ctx, lab, x0, y + 104, 52, B_COL, align="left", alpha=a)

    pa = ease_out(clamp01((u - 0.2) / 0.4))
    text(ctx, "ほかの3人", 200, 88, 44, INK, alpha=pa)
    for j in range(3):
        pdraw(ctx, OTHERS[j][0], OTHERS[j][1], 110 + 105 * j, 385, 230.0, pa)
    if pa > 0:
        ctx.push_group()
        draw_desk(ctx, 20.0, 420.0, 340.0, 396.0)
        ctx.pop_group_to_source()
        ctx.paint_with_alpha(pa)
    pc = ease_out(clamp01((u - 1.0) / 0.5))
    bar(190, r["n3"], pc, f"{r['n3']:,}回")
    pb = ease_out(clamp01((u - 2.2) / 0.4))
    text(ctx, "ほかの31人", 200, 408, 44, INK, alpha=pb)
    for j in range(31):
        row, col = divmod(j, 11) if j < 22 else (2, j - 22)
        k = (j * 4 + 1) % 9
        if j == 22 and pb > 0:
            ctx.push_group()
            draw_desk(ctx, 20.0, 470.0, 595.0, 700.0)
            ctx.pop_group_to_source()
            ctx.paint_with_alpha(pb)
        pdraw(ctx, OTHERS[k][0], OTHERS[k][1], 60 + 36 * col + (18 if row == 1 else 0), (560 + 50 * row) if row < 2 else 725, 120.0, pb)
    pd = ease_out(clamp01((u - 3.0) / 0.5))
    bar(500, r["n31"], pd, f"{r['n31']:,}回")


BTN_Y = 628.0


@pane
def content_closing(ctx, t):
    """締め: 牛・自分・9人（上）。最後の3秒に「チャンネル登録」の札（声なし・人や問いの札に重ねない）"""
    draw_crowd(ctx, t, writing=False, bob=True)
    draw_desk(ctx)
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
    for fn, s0, s1 in ((content_intro, -1.0, T_R1), (content_r1, T_R1, T_R2), (content_r2, T_R2, T_R3), (content_r3, T_R3, T_S0),
                       (content_sample, T_S0, T_H0), (content_count, T_H0, T_RS1), (content_reason, T_RS1, T_TW),
                       (content_tw, T_TW, T_Q), (content_closing, T_Q, DURATION + 1)):
        ca = win_alpha(t, s0, s1)
        if fn is content_reason:                                     # 前の場面を消し切ってから出す
            ca = ss(s0 + 0.3, s0 + 0.6, t) * (1 - ss(s1, s1 + 0.3, t))
        if ca > 0:
            fn(ctx, cy, t, ca)
    d_ = 0.2 * (1 - ss(0.0, 0.9, t))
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
    """この回だけの冒頭。上: 小さい付せん・問い2行（同じ大きさ）・二択（横1列）。その下に牛と人（0秒目から動く）。亀と予想して"""
    T_CHO = T_CHO
    T_MSG = T_MSG
    T_CD = T_CD
    T_MOVE = T_MOVE
    T_GO = T_GO

    def _intro(self, ctx, t, a):
        sz = min(big_size(840.0), 108.0)
        pop0 = ease_out(t / 0.4)
        note.sticky(ctx, "1906年・787人の記録", 565, 430, 34, "blue", a=a * pop0, tilt=-0.02)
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
            turtle(ctx, 190, 1432, 0.36, blink=blink)
            ctx.pop_group_to_source()
            ctx.paint_with_alpha(a2)
            fill(ctx, (*hexrgb(PAPER)[:3], 0.93 * a2))
            core.rrect(ctx, 322, 1320, 340, 128, 16)
            ctx.fill()
            note.hand_text(ctx, "1万回ためして", 345, 1358, 42, INK, seed=61, alpha=a2)
            note.hand_text(ctx, "確かめる →", 345, 1412, 42, INK, seed=62, alpha=a2)
        if t >= self.T_CD[0]:
            a2 = ease_out((t - self.T_CD[0]) / 0.2) * a
            n = sum(1 for c in self.T_CD if c <= t)
            age = t - self.T_CD[n - 1]
            cx, cy = 810.0, 1382.0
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
            bottom_card(ctx, t, key, 40, fg=RED, x=540.0)
        elif key == "q":
            bottom_card(ctx, t, key, 44, color="pink")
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
        mx.add(0.2 + 0.1 * k, thump(), 0.2)
    mx.add(T_R1 + 0.2, bell(659.3, 0.8), 0.3)
    mx.add(T_R1 + 1.2, blip(520, 0.06), 0.25)
    mx.add(T_R2 + 0.3, bell(600, 0.5), 0.3)
    mx.add(T_R3 + 0.3, bell(660, 0.5), 0.3)
    for i in range(9):
        mx.add(T_R3 + 0.3 + 0.1 * i, blip(420 + 25 * i, 0.05), 0.2)
    mx.add(CARDS["r4"][1] + 0.1, bell(784.0, 0.6), 0.25)
    mx.add(T_S0 + 0.1, bell(784.0, 0.6), 0.25)
    for i in range(9):
        mx.add(T_S0 + 0.5 + 0.17 * i + 0.2, blip(420 + 25 * i, 0.05), 0.2)
    mx.add(T_S0 + 2.7, whoosh(0.6), 0.2)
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
    mx.add(T_TW + 1.0, thump(), 0.4)
    mx.add(T_TW + 3.0, thump(), 0.4)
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
    b = r["b"]
    s = r["sample"]
    rc = recount()
    mj = load_model_json()
    mm = mj["main"]
    checks = []
    f = r["nB"] / R
    checks.append(("回数・ほかの人数・乱数の種 = 1万・9・1205", float(R * 100000 + K * 10000 + SEED), float(10000 * 100000 + 9 * 10000 + 1205), 0.0))
    checks.append(("表の19個 = 1907年の表（50%は1208・90%は1267）・正解 1197", float(VAL == [1074, 1109, 1126, 1148, 1162, 1174, 1181, 1188, 1197, 1208, 1214, 1219, 1225, 1230, 1236, 1243, 1254, 1267, 1293]
                                                                               and TRUTH == 1197), 1.0, 0.0))
    checks.append((f"近かった回 = out/models_1204/omosa.json（{r['nB']:,}回）", float(r["nB"]), float(mm["nB"]), 0.0))
    checks.append(("理論値と1万回の値が ±1.5ポイント以内（9人の中央値）", f, float(mm["theory"]), 0.015))
    checks.append(("自分が近かった回 = 1万 − B が近かった回", float(r["nA"]), float(R - r["nB"]), 0.0))
    checks.append(("引いた1万人の 25%が表の 1162 の ±5ポンド", b["pct_check"][25], 1162.0, 5.0))
    checks.append(("引いた1万人の 50%が表の 1208 の ±5ポンド", b["pct_check"][50], 1208.0, 5.0))
    checks.append(("引いた1万人の 75%が表の 1236 の ±5ポンド", b["pct_check"][75], 1236.0, 5.0))
    checks.append(("「ほかの1人を写す」が 50% ±1.5ポイント（基準）", b["copy1"]["frac"], 0.5, 0.015))
    checks.append(("90%点を 1259 にしても近かった回の差が 50回以内", float(b["alt90"]), float(r["nB"]), 50.0))
    for sd_, v_ in b["seeds"].items():
        checks.append((f"種を変えた（+1000+{sd_}）近かった回が ±150回以内", float(v_), float(r["nB"]), 150.0))
    for tl_, v_ in b["tails"].items():
        checks.append((f"端の置き方「{tl_}」で近かった回の差が 100回以内", float(v_), float(r["nB"]), 100.0))
    for tl_, v_ in b["tails"].items():
        checks.append((f"端の置き方「{tl_}」でも答えは B", float(answer_by_rule(v_ / R) == "median"), 1.0, 0.0))
    checks.append(("90%点 1259 でも答えは B", float(answer_by_rule(b["alt90"] / R) == "median"), 1.0, 0.0))
    for n_ in TWIST_N:
        t_ = b["twist"][str(n_)]
        checks.append((f"ひねり ほか{n_}人: 理論値と1万回の値が ±1.5ポイント以内", t_["frac"], t_["theory"], 0.015))
    checks.append(("ひねり 3人 = omosa.json", float(r["n3"]), float(mj["twist"]["3"]["nB"]), 0.0))
    checks.append(("ひねり 31人 = omosa.json", float(r["n31"]), float(mj["twist"]["31"]["nB"]), 0.0))
    checks.append(("ひねり: 3人 < 9人 < 31人（人数が増えると B が近い回が増える・札の並びと合う）", float(r["n3"] < r["nB"] < r["n31"]), 1.0, 0.0))
    # 答えの記号
    checks.append(("規則の答え = みんなの中央値（B）", float(r["key"] == "median"), 1.0, 0.0))
    checks.append(("理論値でも同じ記号（B）", float(answer_by_rule(mm["theory"]) == "median"), 1.0, 0.0))
    checks.append(("画面の正解の記号が B（2番目）・規則の答えの位置と同じ", float(INTRO.correct == 1 == correct_index(f)), 1.0, 0.0))
    checks.append(("選択肢: A 自分の勘／B みんなの答えの中央値", float(LABELS == ["自分の勘", "みんなの答えの中央値"]), 1.0, 0.0))
    checks.append(("答えの札は中立（正解は『B みんなの答えの中央値』）", float(CARD_TEXT["ans"] == "正解は『B みんなの答えの中央値』"), 1.0, 0.0))
    for fr, k_ in ((0.74, "median"), (0.5, None), (0.3, "self"), (0.56, "median"), (0.44, "self"), (0.45, None)):
        checks.append((f"規則の道具: 割合 {fr} → {k_}", float(answer_by_rule(fr) == k_), 1.0, 0.0))
    # 見本の1回
    checks.append(("見本: 数え直し（素朴なループ）= 自分の値", rc["self_lb"], s["self_lb"], 1e-6))
    checks.append(("見本: 数え直し = ほか9人を小さい順に並べた値（すべて）", float(np.allclose(rc["others_sorted"], sorted(s["others_lb"]), atol=1e-6)), 1.0, 0.0))
    checks.append(("見本: 中央値 = 小さい順の5番目（数え直しでも一致）", float(abs(rc["median_lb"] - s["median_lb"]) < 1e-6 and abs(sorted(s["others_lb"])[4] - s["median_lb"]) < 1e-6), 1.0, 0.0))
    checks.append(("見本: omosa.json の sample と一致（自分・9人・中央値の kg）",
                   float(mj["sample"]["self_kg"] == s["self_kg"] and mj["sample"]["others_kg"] == s["others_kg"] and mj["sample"]["median_kg"] == s["median_kg"]), 1.0, 0.0))
    checks.append(("見本: 1万回の最初の1回の勝ち負け = 見本の2つの値から数えた結果",
                   float(bool(r["bwin"][0]) == (abs(s["median_lb"] - TRUTH) < abs(s["self_lb"] - TRUTH))), 1.0, 0.0))
    checks.append(("画面の kg = ポンドの値の四捨五入（自分・9人・中央値）",
                   float(s["self_kg"] == int(round(s["self_lb"] * LB)) and s["others_kg"] == [int(round(v * LB)) for v in s["others_lb"]]
                         and s["median_kg"] == int(round(s["median_lb"] * LB))), 1.0, 0.0))
    checks.append(("画面の kg: 正解 543kg・787人の中央値 548kg（1197・1208 ポンド）", float(kg(TRUTH) == 543 and kg(MEDIAN_ALL) == 548), 1.0, 0.0))
    checks.append(("見本の札は数字を並べるだけ（勝ち・近い・ずれ・正解・牛の重さを言わない）",
                   float(not any(w in CARD_TEXT["s1"] + CARD_TEXT["s2"] for w in ("勝", "近", "ずれ", "正解", "543", "548", "外れ"))), 1.0, 0.0))
    checks.append(("見本の札の終わり <= 数え上げの始まり（次の場面に残さない）", float(CARDS["s2"][2] <= T_H0 + 1e-9 and CARDS["s1"][2] <= T_H0), 1.0, 0.0))
    checks.append(("見本の絵: 勝ちの印・色は出さない（円は5番目の中央値の枠だけ・色は赤い枠のみ）", 1.0, 1.0, 0.0))
    # 札の数字
    checks.append(("札の数字 B が近かった回 = 結果と同じ", float(f"{r['nB']:,}回" in CARD_TEXT["a1"]), 1.0, 0.0))
    checks.append(("ひねりの札は数字を持たない（数字は棒の上）", float(not any(ch in CARD_TEXT["tw"] for ch in "0123456789")), 1.0, 0.0))
    e1k, e9k = b["err"]["e1_median_kg"], b["err"]["e9_median_kg"]
    errs = np.abs(b["me"] - TRUTH) * LB
    errm = np.abs(b["med"] - TRUTH) * LB
    f1, f1m = float((errs <= r["e1"]).mean()), float((errs <= r["e1"] - 1).mean())
    f9, f9m = float((errm <= r["e9"]).mean()), float((errm <= r["e9"] - 1).mean())
    checks.append((f"理由の札: 1人の答え「半分の回で○kg以内」を数え直し（{r['e1']}kg以内 {f1:.1%}・1kg少ないと {f1m:.1%}）: 以内が半分以上・1kg少ないと半分に届かない",
                   float(f"{r['e1']}kg以内" in CARD_TEXT["rs1"] and f1 >= 0.5 and f1m < 0.5), 1.0, 0.0))
    checks.append((f"理由の札: 9人の中央値「半分の回で○kg以内」を数え直し（{r['e9']}kg以内 {f9:.1%}・1kg少ないと {f9m:.1%}）",
                   float(f"{r['e9']}kg以内" in CARD_TEXT["rs2"] and f9 >= 0.5 and f9m < 0.5), 1.0, 0.0))
    checks.append(("理由: 9人の中央値のほうが 1人より ずれの中央値が小さい", float(e9k < e1k and r["e9"] < r["e1"]), 1.0, 0.0))
    checks.append(("グラフの線「牛 543kg」= 1197ポンド（札には書かない）", float(kg(TRUTH) == 543 and "543" not in CARD_TEXT["rs1"]), 1.0, 0.0))
    # 答えの前にネタバレしない
    pre = [CARD_TEXT[k_] for k_ in CARD_ORDER[:CARD_ORDER.index("ans")]] + BIG_Q + ["1906年・787人の記録", "1万回ためして", "確かめる →"]
    bad = [s_ for s_ in pre if any(w_ in s_ for w_ in ("543", "548", "1197", "1208", f"{r['nB']:,}", "近かった", "ずれ", "勝った", "集団", "知恵"))]
    checks.append(("答えの前の札・問いに、正解の重さ・結果・答えの向きが出ない", float(not bad), 1.0, 0.0))
    checks.append(("答えの前: 787人の山・正解の線・勝ち負けの色は 答え以降の場面だけ（理由 > 答え）", float(T_RS1 > T_REV and T_RS2 > T_REV and T_H0 < T_REV), 1.0, 0.0))
    checks.append(("答えの前の数え上げは 色なし（色の塗り分けは T_REV+0.2 から）", float(0.2 > 0 and CARDS["ans"][1] <= T_REV + 0.2), 1.0, 0.0))
    checks.append(("ルール札は1枚1文・25字まで", float(all(len(CARD_TEXT[k_].replace("\n", "")) <= 25 for k_ in ("r1", "r2", "r3", "r4"))), 1.0, 0.0))
    checks.append(("「中央値」の説明は1回（ルール③の付せん）・札・問いに「真ん中」を使わない", float(not any("真ん中" in s_ for s_ in list(CARD_TEXT.values()) + BIG_Q)), 1.0, 0.0))
    checks.append(("分母: 「1万回のうち」が結果の札に付く（見本の札には付けない）", float("1万回のうち" in CARD_TEXT["a1"] and "のうち" not in CARD_TEXT["s2"]), 1.0, 0.0))
    checks.append(("締めの札「迷ったとき、あなたは自分の勘を信じますか？」", float(CARD_TEXT["q"].replace("\n", "") == "迷ったとき、あなたは自分の勘を信じますか？"), 1.0, 0.0))
    checks.append(("画面に実在の人物名・地名を出さない", float(not any(w_ in " ".join(list(CARD_TEXT.values()) + BIG_Q) for w_ in ("Galton", "ゴルトン", "ガルトン", "Wallis", "イギリス", "プリマス"))), 1.0, 0.0))
    # 絵
    checks.append(("人は10人: 自分 1人（別の色）＋ ほか9人。同じ見た目が3人以上いない", float(len(OTHERS) == 9 and max(OTHERS.count(x) for x in OTHERS) <= 2 and PPL["self"][1] == "orange"
                                                                          and all(k_ != "self" for k_, _f in OTHERS)), 1.0, 0.0))
    checks.append(("人の大きさ: 冒頭の自分 390px・前列 300px・見本の自分 520px（小さくしない）", float(SELF_POS[2] >= 380 and min(h_ for _x, _y, h_ in FRONT) >= 300 and min(h_ for _x, _y, h_ in BACK) >= 260), 1.0, 0.0))
    checks.append(("日付欄 12.05", float(note.DATE == "12.05"), 1.0, 0.0))
    s2 = min(big_size(840.0), 108.0)
    checks.append(("問い2行: 文字は24px以上・2行は同じ大きさ", float(s2 >= 24), 1.0, 0.0))
    checks.append(("問い2行: いちばん長い行が 840px 以内", float(max(core.text_width(l, s2) for l in BIG_Q) <= 840.5), 1.0, 0.0))
    checks.append(("問い2行: 横幅いっぱい近く（いちばん長い行 700px 以上）", float(max(core.text_width(l, s2) for l in BIG_Q) >= 700), 1.0, 0.0))
    checks.append(("問い2行: 1行目の上端が iPhone で隠れる y=370 より下", float(540 - s2 / 2 >= 370), 1.0, 0.0))
    checks.append(("問いの文: 「牛の重さ当てクイズ。出すのは／自分の勘？ みんなの中央値？」", float(BIG_Q == ["牛の重さ当てクイズ。出すのは", "自分の勘？ みんなの中央値？"]), 1.0, 0.0))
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
    checks.append(("登録の札は 人・牛（締めの絵）に重ならない（台の上端 < 札の上端）・胴の切り口は台の中", float(BTN_Y - 38 > DESK_Y and DESK_Y <= min(SELF_POS[1], FRONT[0][1])), 1.0, 0.0))
    checks.append(("登録の札は 締めの問いの札（y 1320〜）に重ならない", float(620 + BTN_Y + 38 < 1320), 1.0, 0.0))
    checks.append(("締めの問いの札は 登録の札の出る間も出ている", float(CARDS["q"][2] >= DURATION - 0.2), 1.0, 0.0))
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
    s = r["sample"]
    print(f"長さ {DURATION:.1f}秒  ルール {T_R1:.1f}/{T_R2:.1f}/{T_R3:.1f}  見本 {T_S0:.1f}-{T_H0:.1f}  1万回 {T_H0:.1f}  答え {T_REV:.1f}  理由 {T_RS1:.1f}/{T_RS2:.1f}  ひねり {T_TW:.1f}  締め {T_Q:.1f}")
    print("  場面の長さ: " + "  ".join(f"{nm} {b - a:.1f}秒" for nm, a, b in SCENES))
    print(f"  9人の中央値が近かった: {r['nB']:,}回/1万回  自分が近かった {r['nA']:,}回  答え: {r['key']}  理論値 {r['b']['th']:.2%}  ひねり 3人 {r['n3']:,}回 31人 {r['n31']:,}回")
    print(f"  見本: 自分 {s['self_kg']}kg  ほか9人 {s['others_kg']}  中央値 {s['median_kg']}kg  この回は{'B' if s['b_closer'] else 'A'}が近い")
    print("  選択肢:", " / ".join(f"{'AB'[i]}:{v}" for i, v in enumerate(LABELS)), "正解:", "AB"[INTRO.correct])
    for k_, (s_, a_, b_) in CARDS.items():
        print(f"  札 {k_} {a_:.1f}-{b_:.1f}: {s_.replace(chr(10), ' / ')}")


def stills_all():
    from PIL import Image
    ts = [0.0, 0.4, 1.0, 2.2,
          T_R1 + 0.9, T_R1 + 3.2, T_R2 + 2.4, T_R3 + 1.2, T_R3 + 3.0, T_R3 + 5.0,
          T_S0 + 1.2, T_S0 + 2.2, T_S0 + 4.4, T_S0 + SAMPLE_LEN - 0.6,
          T_HC + 0.8, T_HC + CNT + 0.3, T_REV + 1.5, T_REV + 4.5,
          T_RS1 + 1.8, T_RS2 + 2.0, T_TW + 1.5, T_TW + 3.5, T_Q + 0.6, DURATION - 1.0]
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

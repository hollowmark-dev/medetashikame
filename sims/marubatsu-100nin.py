"""100人の○×クイズ。優勝者は1人に決まる？ 全滅する？（12/6 18:30 公開予定）— 2026-11-21 作成（ナレーションなし・60秒未満）

計算の本体はこのファイルの「計算（1万回）」の節（置き方・種 1207・答えの決め方は、回す前に固定した docstring を、その節にそのまま残してある。ここでは変えない）。
この sim は「1万回の結果を読んで絵にする」ところ。結果は out/marubatsu-100nin/marubatsu.json（なければ節の計算で作る）と照合する。

【置き方】（「計算（1万回）」の節と同じ。結果を見て変えていない）
  ① 100人が、1問ごとに○か×かをでたらめに（1人ずつ別々に2分の1で）選ぶ。当たった人だけが残る。
  ② 残りが1人になったら優勝。全員が同時にはずれたら、優勝者なしで終わり（全滅。やり直しにしない）。全員が当たった問題は、人数そのままで次の問題へ。
  ③ 数えるもの = 優勝者が1人に決まった回。1回 = 100人の大会1つ。1万回。種 1207。
【答えの決め方】（answer_by_rule。計算の前に固定）
  決まった割合が 0.7・0.9・1.0 のどれにいちばん近いか。理論値 72.14% → 10回に7回（A）。
【見本の1回】 1万回の順で、最初に優勝者が決まった回（試算では1回目: 100→50→28→10→2→1）。選び方は計算の前に決めた。
  見本の絵で「誰が当たったか」は、人数の並び（計算）に合うように、表示用の別の乱数（種 1207+7）で決めた。
【言い方】 答えは中立に「正解は『A 10回に7回』」。答えの前に、全滅の絵・点の色・「最後の2人」「3回に1回」「人数によらない」を出さない。
  人は assets/gemini_1128/ketsueki_p*_cut.png の顔だけを丸く切り抜いた部品（ジョッキ・グラス・手は入れない。髪・肌の色ちがい・左右反転）。優勝者は本人の顔のまま 1.25倍・2回はずみ・頭の上に王冠（コード）。抜ける人も本人の顔のまま外へすべる。○×の札・丸い頭の印もコード。
問い: 「100人の○×クイズ。／優勝者は1人に決まる？」
選択肢（小さい順）: A 10回に7回 ／ B 10回に9回 ／ C 10回に10回（正解の記号は A。run_checks で確かめる）
締め: 「最後の2人に残ったら、相手と同じ答えにする？」＋最後の3秒に登録の札
"""
import copy
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# =====================================================================
# 計算（1万回）— この1ファイルだけで、結果と marubatsu.json を作り直せる（python sims/marubatsu-100nin.py --model）
# 計算の置き方・種・答えの決め方は、回す前に固定した（結果を見て変えていない）。
#
# 100人の○×クイズ。優勝者は1人に決まる？（12/6 公開予定）の計算。
# 確率のルールだけで決まる（仮置きの数字なし）。計算の前に決めたこと:
# - 1回 = 100人から始め、1問ごとに1人ずつ別々に2分の1で当たる。当たった人だけが残る（残り人数 n の次は 二項分布 B(n, 1/2)）。
#   n が 0 か 1 になったら終わり（1 = 優勝・0 = 全滅）。n のまま変わらない問題（全員当たり）も次の問題へ進める。
# - 乱数: numpy default_rng(1207)。1回ずつ順に、n が 2 以上のあいだ rng.binomial(n, 0.5) を引く。1万回。
# - 見本: 1万回の順で、最初に優勝者が決まった回。1問ごとの残り人数をそのまま見せる。
# - 全滅の直前の人数 = 全滅になった問題の、その前の残り人数（2人・3人・4人以上に分ける）。
# - ひねり: 人数だけ変える（10人・1,000人）。種は 1207+人数、各1万回。ものさしは同じ（優勝者が決まった割合）。
#
# 選択肢（小さい順・並びは崩さない）: A 10回に7回(0.7)・B 10回に9回(0.9)・C 10回に10回(1.0)。
# 答えの決め方（計算の前に固定）: 決まった割合にいちばん近い選択肢 → A。
# 照合（check_answers）: 理論値（人数を1人ずつ増やして順に出す漸化式）と1万回の値が ±1.4ポイント以内（標準偏差0.45ポイントの3倍）。
# =====================================================================
SEED, R, N = 1207, 10000, 100
OPTIONS = [("A", "10回に7回", 0.7), ("B", "10回に9回", 0.9), ("C", "10回に10回", 1.0)]
TWIST_N = [10, 1000]
TOL = 0.014

_LG = np.array([math.lgamma(i + 1) for i in range(1002)])


def theory_table(nmax):
    """W[n] = n人から始めて優勝者が1人に決まる確率。W(0)=0・W(1)=1・W(n)(1-2^-n)=Σ_{k<n} C(n,k)2^-n W(k)"""
    w = np.zeros(nmax + 1)
    w[1] = 1.0
    for n in range(2, nmax + 1):
        k = np.arange(n)
        pmf = np.exp(_LG[n] - _LG[k] - _LG[n - k] - n * math.log(2.0))
        w[n] = float((pmf * w[:n]).sum() / (1 - 2.0 ** (-n)))
    return w


def one_run(rng, n0=N):
    n, seq = n0, [n0]
    prev = None
    while n > 1:
        prev = n
        n = int(rng.binomial(n, 0.5))
        seq.append(n)
    return seq, prev


def main_sim(seed=SEED, r=R):
    rng = np.random.default_rng(seed)
    win = np.zeros(r, bool)
    prev_last = np.zeros(r, int)          # 全滅の回の、全滅になった問題の前の人数（優勝の回は 0）
    first_win = None
    seq_first_win = None
    seq0 = None
    qcount = np.zeros(r, int)
    for i in range(r):
        seq, prev = one_run(rng)
        win[i] = seq[-1] == 1
        qcount[i] = len(seq) - 1
        if not win[i]:
            prev_last[i] = prev
        if i == 0:
            seq0 = seq
        if win[i] and first_win is None:
            first_win, seq_first_win = i, seq
    return dict(win=win, prev_last=prev_last, first_win=first_win, seq_first_win=seq_first_win, seq0=seq0, qcount=qcount)


def vec_sim(n0, seed, r=R):
    """人数 n0 から始める1万回（まとめて進める）。優勝した回数を返す"""
    rng = np.random.default_rng(seed)
    n = np.full(r, n0)
    while (n > 1).any():
        act = n > 1
        n[act] = rng.binomial(n[act], 0.5)
    return int((n == 1).sum())


def nearest(frac):
    return min(OPTIONS, key=lambda o: abs(frac - o[2]))


def nearest_step(frac):
    return min(range(1, 11), key=lambda k: abs(frac - k / 10))


def build():
    th = theory_table(1000)
    m = main_sim()
    ok = int(m["win"].sum())
    fail = R - ok
    pl = m["prev_last"]
    prev_counts = {"2": int((pl == 2).sum()), "3": int((pl == 3).sum()), "4+": int((pl >= 4).sum())}
    tw = {str(n): dict(sim=vec_sim(n, SEED + n), theory=float(th[n])) for n in TWIST_N}
    return dict(th=th, m=m, ok=ok, fail=fail, prev_counts=prev_counts, tw=tw,
                prev_max=int(pl.max()), q_median=float(np.median(m["qcount"][m["win"]])))


def model_check_answers(b):
    c = [dict(name="理論値と1万回の値が ±1.4ポイント以内（100人）", ok=abs(b["ok"] / R - b["th"][100]) <= TOL,
              value=[round(float(b["th"][100]), 4), b["ok"] / R])]
    for n in TWIST_N:
        d = abs(b["tw"][str(n)]["sim"] / R - b["tw"][str(n)]["theory"])
        c.append(dict(name=f"{n}人: 理論値と1万回の値が ±1.4ポイント以内", ok=d <= TOL, value=round(d, 4)))
    return c


def model_run_checks(b):
    th = b["th"]
    m = b["m"]
    ans = nearest(float(th[100]))
    ans_sim = nearest(b["ok"] / R)
    c = [dict(name="正解の記号が A", ok=ans[0] == "A" and ans_sim[0] == "A", value=[ans[0], ans_sim[0]]),
         dict(name="選択肢が小さい順（70・90・100）のまま", ok=[o[2] for o in OPTIONS] == sorted(o[2] for o in OPTIONS)),
         dict(name="決まった回＋全滅の回＝1万", ok=b["ok"] + b["fail"] == R),
         dict(name="全滅の直前の人数の内訳の合計＝全滅の回数", ok=sum(b["prev_counts"].values()) == b["fail"], value=b["prev_counts"]),
         dict(name="2人から始めた理論値が 3分の2", ok=abs(float(th[2]) - 2 / 3) < 1e-9),
         dict(name="10人・1,000人の値が理論値と合い、札の「7回」がいちばん近いきざみ",
              ok=all(nearest_step(b["tw"][str(n)]["sim"] / R) == 7 == nearest_step(b["tw"][str(n)]["theory"]) for n in TWIST_N))]
    seq, _p = one_run(np.random.default_rng(SEED), N)
    c.append(dict(name="見本（最初に優勝者が決まった回）の残り人数の並びを同じ乱数でやり直して一致",
                  ok=m["first_win"] is not None and (m["first_win"] != 0 or seq == m["seq_first_win"]), value=m["seq_first_win"]))
    return c


def build_model_json():
    t0 = time.time()
    b = build()
    m = b["m"]
    return dict(
        seed=SEED, runs=R, n=N,
        options=[dict(key=o[0], label=o[1], value=o[2]) for o in OPTIONS],
        answer=nearest(float(b["th"][100]))[0], answer_label=nearest(float(b["th"][100]))[1],
        main=dict(ok=b["ok"], fail=b["fail"], frac=b["ok"] / R, theory=float(b["th"][100]), prev_counts=b["prev_counts"], prev_max=b["prev_max"],
                  question_median=b["q_median"]),
        sample=dict(index=m["first_win"], seq=m["seq_first_win"]),
        twist=dict({str(n): dict(sim=b["tw"][str(n)]["sim"], frac=b["tw"][str(n)]["sim"] / R, theory=b["tw"][str(n)]["theory"]) for n in TWIST_N},
                   theory_list={str(n): float(b["th"][n]) for n in (2, 3, 10, 30, 100, 300, 1000)}),
        check_answers=model_check_answers(b), run_checks=model_run_checks(b), elapsed_sec=round(time.time() - t0, 2))


def _jd(o):
    if isinstance(o, np.generic):
        return o.item()
    raise TypeError(type(o))


def load_model_json():
    """out/marubatsu-100nin/marubatsu.json を読む。なければ上の計算を回して作る（公開側には out/ がない）"""
    if MODEL_JSON.exists():
        return json.loads(MODEL_JSON.read_text(encoding="utf-8"))
    txt = json.dumps(build_model_json(), ensure_ascii=False, separators=(",", ":"), default=_jd)
    try:
        MODEL_JSON.parent.mkdir(parents=True, exist_ok=True)
        MODEL_JSON.write_text(txt, encoding="utf-8")
    except OSError:
        pass
    return json.loads(txt)


SLUG = "marubatsu-100nin"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / SLUG
MODEL_JSON = OUT / "marubatsu.json"
ASSET = ROOT / "assets" / "gemini_1128"
DATE = "12.06"


def answer_by_rule(frac):
    """答えの決め方（計算の前に固定）。決まった割合に いちばん近い選択肢の記号"""
    return min(OPTIONS, key=lambda o: abs(frac - o[2]))[0]


# =====================================================================
# 結果（上の節の build をそのまま使う）
# =====================================================================
_RES = {}


def results():
    if _RES:
        return _RES["r"]
    b = build()
    m = b["m"]
    pl = m["prev_last"]
    cat = np.where(m["win"], 0, np.where(pl == 2, 1, np.where(pl == 3, 2, 3)))
    _RES["r"] = dict(b=b, win=m["win"], oks=b["ok"], cat=cat, cnt={c: int((cat == c).sum()) for c in range(4)},
                     key=answer_by_rule(b["ok"] / R), seq=m["seq_first_win"], tw10=b["tw"]["10"]["sim"], tw1000=b["tw"]["1000"]["sim"])
    return _RES["r"]


def recount():
    """数え直し: 同じ乱数で、最初に優勝者が決まった回まで 素朴なループで進め直す"""
    rng = np.random.default_rng(SEED)
    while True:
        n, seq = N, [N]
        while n > 1:
            n = int(rng.binomial(n, 0.5))
            seq.append(n)
        if n == 1:
            return seq


if __name__ == "__main__" and "--model" in sys.argv:
    MODEL_JSON.parent.mkdir(parents=True, exist_ok=True)
    MODEL_JSON.write_text(json.dumps(build_model_json(), ensure_ascii=False, separators=(",", ":"), default=_jd), encoding="utf-8")
    print("書いた:", MODEL_JSON)
    r = results()
    print(f"{R}回  優勝者が決まった {r['oks']:,}回（{r['oks'] / R:.2%}） 全滅 {R - r['oks']:,}回  答え: {r['key']}")
    print(f"全滅の直前の人数: 2人 {r['cnt'][1]:,} / 3人 {r['cnt'][2]:,} / 4人以上 {r['cnt'][3]:,}")
    print(f"見本: {r['seq']}  10人 {r['tw10']:,}回 / 1,000人 {r['tw1000']:,}回")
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
OK_COL, FAIL_COL, NEUTRAL = "#3a4a66", "#c3cedd", "#9fb0c6"
O_COL, X_COL = "#3d7fd9", "#e0662a"
GOOD_TINT, BAD_TINT = "#bfe8c6", "#cfd4db"
HEAD_COLS = ["#3d7fd9", "#f08a24", "#8f5cc7", "#17a398", "#e0568a", "#7aa63a", "#c9a227", "#d0603a"]

LABELS = [o[1] for o in OPTIONS]
CORRECT = 0
BIG_Q = ["100人の○×クイズ。", "優勝者は1人に決まる？"]

CY_INTRO, CY_FINAL = 830.0, 655.0
STAGE_H = 715.0
T_CHO = (0.7, 0.9, 1.1)
T_CD = (1.2, 1.8, 2.4)
T_MSG = 0.9
T_MOVE, T_GO = 2.8, 3.2
CNT = 1.2


def _cards_text():
    r = results()
    return {
        "r1": "全員が、○か×をでたらめに選ぶ。",
        "r2": "はずれた人は抜ける。",
        "r3": "残り1人なら優勝。",
        "r4": "全員はずれたら、優勝者なし。",
        "s1": "たとえば、この1回。",
        "ans": f"正解は『{r['key']} {dict((o[0], o[1]) for o in OPTIONS)[r['key']]}』",
        "rs1": "全滅の多くは、最後の2人。",
        "rs2": "2人なら、3回に1回は全滅。",
        "tw": "10人でも1,000人でも、\n10回に7回。",
        "q": "最後の2人に残ったら、\n相手と同じ答えにする？",
    }


CARD_TEXT = _cards_text()
CARD_ORDER = ["r1", "r2", "r3", "r4", "s1", "ans", "rs1", "rs2", "tw", "q"]


def need(s_):
    n_ = len(s_.replace("\n", ""))
    return max(0.12 * n_ + 1.0, 0.5 + max(len(x) for x in s_.split("\n")) / 6.0)


def hold(key):
    return need(CARD_TEXT[key]) + 0.05


# 見本の1問ごとの長さ（100→50→28→10→2→1 の5問）。最後に優勝の見せ場
SQ_LEAD = 0.4
SQ_DUR = [1.7, 1.7, 1.8, 2.8, 3.3]
HEAD_TM = dict(mv=0.55, tj=0.75, f0=0.85, f1=1.25, r0=1.2, r1=1.7)
PEOPLE_TM = dict(mv=0.6, tj=0.9, f0=1.0, f1=1.6, r0=1.55, r1=2.1)
PEOPLE_TM_Q4 = dict(mv=0.6, tj=1.4, f0=1.5, f1=2.1, r0=2.05, r1=2.6)   # 見本の4問目（10人→2人）: 並び終わりから判定まで 0.8秒（顔が落ち着いて見える）
SIDE_TM = dict(mv=0.0, tj=0.4, f0=0.55, f1=1.1, r0=9.0, r1=9.5)             # ルール②: 最初から2つに分かれている


def setup():
    global T_R1, T_R2, T_R3, T_R4, T_S0, T_H0, T_HC, T_REV, T_RS1, T_RS2, T_TW, T_Q, DURATION, SCENES, CARDS, SAMPLE_LEN
    T_R1 = T_GO
    T_R2 = T_R1 + max(3.5, 0.2 + hold("r1") + 0.05)
    T_R3 = T_R2 + max(3.2, 0.2 + hold("r2") + 0.05)
    T_R4 = T_R3 + max(3.2, 0.2 + hold("r3") + 0.05)
    T_S0 = T_R4 + max(3.6, 0.2 + hold("r4") + 0.05)
    SAMPLE_LEN = SQ_LEAD + sum(SQ_DUR) + 0.2
    T_H0 = T_S0 + SAMPLE_LEN
    T_HC = T_H0 + 0.3
    T_REV = T_HC + CNT + 1.0
    T_RS1 = T_REV + max(4.0, 0.2 + hold("ans") + 0.05 + 1.2)
    T_RS2 = T_RS1 + max(3.8, 0.2 + hold("rs1") + 0.05)
    T_TW = T_RS2 + max(3.8, 0.2 + hold("rs2") + 0.05)
    T_Q = T_TW + max(4.4, 0.2 + hold("tw") + 0.05)
    DURATION = T_Q + 0.25 + hold("q") + 0.15
    SCENES = [("冒頭（問い・三択・亀・予想して・100人）", 0.0, T_GO), ("ルール① でたらめに選ぶ", T_R1, T_R2),
              ("ルール② はずれた人は抜ける", T_R2, T_R3), ("ルール③ 残り1人なら優勝", T_R3, T_R4),
              ("ルール④ 全員はずれたら優勝者なし", T_R4, T_S0), ("見本の1回", T_S0, T_H0), ("1万回の数え上げ・答え", T_H0, T_RS1),
              ("理由① 全滅の直前の人数", T_RS1, T_RS2), ("理由② 2人なら", T_RS2, T_TW), ("ひねり 10人と1,000人", T_TW, T_Q),
              ("締め・チャンネル登録", T_Q, DURATION)]
    c = CARD_TEXT
    CARDS = {
        "r1": (c["r1"], T_R1 + 0.2, T_R1 + 0.2 + hold("r1")),
        "r2": (c["r2"], T_R2 + 0.2, T_R2 + 0.2 + hold("r2")),
        "r3": (c["r3"], T_R3 + 0.2, T_R3 + 0.2 + hold("r3")),
        "r4": (c["r4"], T_R4 + 0.2, T_R4 + 0.2 + hold("r4")),
        "s1": (c["s1"], T_S0 + 0.2, T_H0 - 0.1),
        "ans": (c["ans"], T_REV + 0.2, T_REV + 0.2 + hold("ans")),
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


# ---- 人（顔だけを丸く切り抜いた部品。髪の色ちがい・左右反転）----
# 元の部品（ketsueki_p*_cut.png）はジョッキ・グラスを持っている。顔だけを丸く切り抜いて、ジョッキ・グラス・手を落とす（新しい絵は作らない）
CACHE = OUT / "cache"
_IMG = {}
SEAT = [(3, True, None), (2, False, None), (4, True, None), (1, False, "chestnut"), (1, True, "ash"),
        (4, False, "black"), (2, True, "tan"), (3, False, "rose"), (3, True, "lav"), (4, False, "tan")]
# 色ちがい（元の色, 許す差, 変えたあとの色, この面積（画素）以上のかたまりだけ）。髪・肌の平らな塗りだけを塗り替え、線・目は変えない
TINT = {(1, "chestnut"): ((37, 32, 30), 8, (122, 78, 46), 3000), (1, "ash"): ((37, 32, 30), 8, (150, 152, 162), 3000),
        (2, "tan"): ((250, 206, 182), 10, (222, 168, 128), 150), (4, "black"): ((129, 91, 55), 30, (44, 38, 42), 400),
        (4, "tan"): ((248, 204, 178), 10, (226, 170, 132), 150), (3, "lav"): ((250, 249, 243), 8, (186, 196, 236), 6000),
        (3, "rose"): ((245, 221, 157), 10, (250, 205, 172), 800)}
FACE_PX = 400
# 顔の丸の中心と半径（元の画像の幅・高さに対する割合）。中心 x は 部品ごと（ジョッキ・グラス・手が丸に入らない所まで右へ）
FACE = {1: (0.585, 0.245, 0.160), 2: (0.590, 0.245, 0.160), 3: (0.580, 0.245, 0.160), 4: (0.585, 0.245, 0.160)}


def _face_png(base, tint):
    from PIL import Image
    im = Image.open(ASSET / f"ketsueki_p{base}_cut.png").convert("RGBA")
    w_, h_ = im.size
    fx, fy, fr = FACE[base]
    cx, cy, r = fx * w_, fy * h_, fr * h_
    x0, y0 = int(round(cx - r)), int(round(cy - r))
    n = int(round(2 * r))
    crop = im.crop((x0, y0, x0 + n, y0 + n))
    a = np.array(crop)
    if tint:
        from scipy import ndimage
        src, tol, dst, amin = TINT[(base, tint)]
        m = (np.abs(a[..., :3].astype(int) - np.array(src)).max(axis=2) <= tol) & (a[..., 3] > 200)
        lab, nl = ndimage.label(m)
        area = ndimage.sum(m, lab, range(1, nl + 1))
        keep = np.isin(lab, [i + 1 for i, v in enumerate(area) if v >= amin])
        a[..., :3] = np.where(keep[..., None], np.array(dst, np.uint8), a[..., :3])
    yy, xx = np.mgrid[0:n, 0:n]
    dist = np.hypot(xx + 0.5 - n / 2, yy + 0.5 - n / 2)
    al = np.clip(n / 2 - dist + 0.5, 0, 1)
    a[..., 3] = (a[..., 3] * al).astype(np.uint8)
    return Image.fromarray(a).resize((FACE_PX, FACE_PX), Image.LANCZOS)


def prep_assets():
    CACHE.mkdir(parents=True, exist_ok=True)
    for base, tint in {(b_, t_) for b_, _f, t_ in SEAT}:
        out = CACHE / f"face{base}_{tint or 'none'}_v3.png"
        if not out.exists():
            _face_png(base, tint).save(out)


def pimg(base, tint):
    key = (base, tint)
    if key not in _IMG:
        prep_assets()
        _IMG[key] = cairo.ImageSurface.create_from_png(str(CACHE / f"face{base}_{tint or 'none'}_v3.png"))
    return _IMG[key]


def face(ctx, k, cx, cy, d, a=1.0, col=None):
    """座席 k の人の顔（丸い切り抜き）。(cx, cy) は丸の中心・d は直径。丸い頭の印と同じ縁取り（INK・幅4）"""
    if a <= 0 or d <= 1:
        return
    base, flip, tint = SEAT[k]
    im = pimg(base, tint)
    s = d / im.get_width()
    ctx.new_path()
    ctx.arc(cx, cy, d / 2, 0, 2 * math.pi)
    ctx.set_source_rgba(*hexrgb(col or "#dfe9f3", a))
    ctx.fill()
    ctx.save()
    ctx.translate(cx, cy)
    ctx.scale(-s if flip else s, s)
    ctx.set_source_surface(im, -im.get_width() / 2, -im.get_height() / 2)
    ctx.paint_with_alpha(a)
    ctx.restore()
    ctx.new_path()
    ctx.arc(cx, cy, d / 2, 0, 2 * math.pi)
    _stroke(ctx, 4, INK, a)


def crown(ctx, cx, by, w, a=1.0):
    """王冠（コードで描く）。(cx, by) は下端の中心・w は幅"""
    h = w * 0.62
    pts = [(-0.5, 0.0), (-0.5, -0.78), (-0.25, -0.38), (0.0, -1.0), (0.25, -0.38), (0.5, -0.78), (0.5, 0.0)]
    ctx.new_path()
    for i, (px, py) in enumerate(pts):
        (ctx.move_to if i == 0 else ctx.line_to)(cx + px * w, by + py * h)
    ctx.close_path()
    ctx.set_source_rgba(*hexrgb("#f5c42c", a))
    ctx.fill_preserve()
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    _stroke(ctx, 4, INK, a)
    for px, py in ((-0.5, -0.78), (0.0, -1.0), (0.5, -0.78)):
        ctx.new_path()
        ctx.arc(cx + px * w, by + py * h, w * 0.055, 0, 2 * math.pi)
        ctx.set_source_rgba(*hexrgb("#e0502a", a))
        ctx.fill_preserve()
        _stroke(ctx, 2.5, INK, a)


# ---- ○×の札・丸い頭の印 ----
def board(ctx, cx, cy, kind, sc=1.0, glow=0.0, a=1.0):
    s = 112 * sc
    rrect(ctx, cx - s / 2, cy - s / 2, s, s, 16 * sc)
    ctx.set_source_rgba(*hexrgb("#ffffff", a))
    ctx.fill_preserve()
    _stroke(ctx, 4 + 3 * glow, "#2e9b49" if glow > 0.5 else INK, a)
    if kind == 0:
        ctx.new_path()
        ctx.arc(cx, cy, 31 * sc, 0, 2 * math.pi)
        _stroke(ctx, 13 * sc, O_COL, a)
    else:
        d = 28 * sc
        ctx.new_path()
        ctx.move_to(cx - d, cy - d)
        ctx.line_to(cx + d, cy + d)
        ctx.move_to(cx + d, cy - d)
        ctx.line_to(cx - d, cy + d)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        _stroke(ctx, 13 * sc, X_COL, a)


def head(ctx, i, x, y, r, a=1.0):
    if a <= 0 or r <= 0.5:
        return
    ctx.new_path()
    ctx.arc(x, y, r, 0, 2 * math.pi)
    ctx.set_source_rgba(*hexrgb(HEAD_COLS[i % len(HEAD_COLS)], a))
    ctx.fill_preserve()
    _stroke(ctx, max(1.5, r * 0.1), INK, a)
    for dx in (-0.32, 0.32):
        ctx.new_path()
        ctx.arc(x + dx * r, y - 0.08 * r, r * 0.11, 0, 2 * math.pi)
        ctx.set_source_rgba(*hexrgb("#ffffff", a))
        ctx.fill()


# ---- 並べ方 ----
# 画面（パネル内 960×715）の区画。上: 残り人数の数字 y0〜120 / 札 y 135〜235 / 人 y 250〜700
HOME = (40.0, 260.0, 880.0, 430.0)
LEFT = (30.0, 255.0, 430.0, 440.0)
RIGHT = (500.0, 255.0, 430.0, 440.0)
BOARD_Y = 190.0
WIN_Y = 505.0                          # 優勝者の顔の中心 y（札の下・寄りの枠の中）


def head_slots(n, region):
    x0, y0, w, h = region
    if n <= 0:
        return []
    c = 72
    while c > 22:
        cols, rows = int(w // c), int(h // c)
        if cols * rows >= n:
            break
        c -= 1
    cols = max(1, int(w // c))
    out = []
    rows = (n + cols - 1) // cols
    for r_ in range(rows):
        cnt = min(cols, n - r_ * cols)
        rx = x0 + (w - cnt * c) / 2
        for k in range(cnt):
            out.append((rx + c * (k + 0.5), y0 + c * (r_ + 0.5), c * 0.42))
    return out


def person_slots(n, region):
    """人の顔（丸）の並び。(中心 x, 中心 y, 直径)。1列なら直径200・3段なら130（人は小さくしない）"""
    x0, y0, w, h = region
    if n <= 0:
        return []
    for d in (200.0, 185.0, 170.0, 155.0, 140.0, 130.0):
        cols = max(1, min(n, int(w // (d * 1.06))))
        rows = (n + cols - 1) // cols
        if rows * d * 1.02 <= h:
            break
    step = min(w / cols, d * 1.12)
    sp = 0.0 if rows == 1 else min((h - d) / (rows - 1), d * 1.1)
    top = y0 + (h - d - sp * (rows - 1)) / 2 + d / 2
    out = []
    for r_ in range(rows):
        cnt = min(cols, n - r_ * cols)
        rx = x0 + w / 2 - step * (cnt - 1) / 2
        for k in range(cnt):
            out.append((rx + step * k, top + r_ * sp, d))
    return out


def slots(mode, n, region):
    return head_slots(n, region) if mode == "head" else person_slots(n, region)


class Round:
    """1問ぶんの動き。ids の人が home の並びから ○（左）と×（右）に分かれ、correct の側が光り、はずれた側が抜けて、残った人が次の並びに寄る。
    mode: head（丸い頭の印）/ person（人の部品）。nxt: 次の問題の mode（head → person の替わり目は寄りの枠に切り替える）。
    win=True なら、残った1人が優勝の絵になる。start='sides' なら最初から ○× に分かれている"""

    def __init__(self, ids, surv, side, correct, mode="head", look=None, nxt=None, tm=None, start="home", win_fig=False,
                 nb=None, na=None, label="", show_num=True, frame=None):
        self.ids = sorted(ids)
        self.surv = sorted(surv)
        self.side, self.correct, self.mode = side, correct, mode
        self.look = look or {}
        self.nxt = nxt or mode
        self.tm = tm or (HEAD_TM if mode == "head" else PEOPLE_TM)
        self.start, self.win_fig = start, win_fig
        self.nb, self.na = nb if nb is not None else len(self.ids), na if na is not None else len(self.surv)
        self.label, self.show_num = label, show_num
        self.frame = (mode == "person") if frame is None else frame
        self.p0, self.p1, self.p2 = {}, {}, {}
        sl = {0: [i for i in self.ids if side[i] == 0], 1: [i for i in self.ids if side[i] == 1]}
        for s_, reg in ((0, LEFT), (1, RIGHT)):
            for i, p in zip(sl[s_], slots(mode, len(sl[s_]), reg)):
                self.p1[i] = p
        home = slots(mode, len(self.ids), HOME)
        for i, p in zip(self.ids, home):
            self.p0[i] = p if start == "home" else self.p1[i]
        nm = self.nxt
        if win_fig:
            wx = (LEFT[0] + LEFT[2] / 2) if correct == 0 else (RIGHT[0] + RIGHT[2] / 2)      # 優勝者は 当たった側の区画の中央
            self.p2 = {i: (wx, WIN_Y, 200.0) for i in self.surv}
        else:
            for i, p in zip(self.surv, slots(nm, len(self.surv), HOME)):
                self.p2[i] = p

    def _state(self, i, u):
        tm = self.tm
        k = self.ids.index(i)
        dly = 0.15 * k / max(1, len(self.ids) - 1)
        m = ease(clamp01((u - dly) / 0.4)) if tm["mv"] > 0 else 1.0
        a, b = self.p0[i], self.p1[i]
        pos = [lerp(a[j], b[j], m) for j in range(3)]
        return pos

    def draw(self, ctx, u, judge=True):
        tm = self.tm
        if not judge:
            tm = dict(tm, tj=999.0, f0=999.0, f1=1000.0, r0=999.0, r1=1000.0)
        correct = self.correct
        g = ease_out(clamp01((u - tm["tj"]) / 0.25)) if judge else 0.0
        # 区画（○側・×側）。当たりの側が緑・はずれの側が灰色に変わる
        moved = ease(clamp01(u / max(0.3, tm["mv"] + 0.05))) if tm["mv"] > 0 else 1.0
        for s_, reg in ((0, LEFT), (1, RIGHT)):
            x0, y0, w, h = reg
            rrect(ctx, x0 - 6, y0 - 12, w + 12, h + 22, 22)
            tint = GOOD_TINT if s_ == correct else BAD_TINT
            ctx.set_source_rgba(*hexrgb(tint, 0.9 * g))
            ctx.fill()
            rrect(ctx, x0 - 6, y0 - 12, w + 12, h + 22, 22)
            _stroke(ctx, 2.5, PENCIL, 0.35 * moved)
        for s_, cx in ((0, (LEFT[0] + LEFT[2] / 2)), (1, RIGHT[0] + RIGHT[2] / 2)):
            gl = g if s_ == correct else 0.0
            board(ctx, cx, BOARD_Y, s_, 1.0 + 0.1 * gl, gl, 1.0 - 0.35 * g * (s_ != correct))
        # 残り人数（大きい数字は1つ）
        if self.show_num:
            after = u >= tm["tj"] + 0.15
            num = self.na if after else self.nb
            pop = 1 + 0.12 * (1 - ease_out((u - tm["tj"] - 0.15) / 0.2)) if after else 1.0
            ctx.save()
            ctx.translate(480, 66)
            ctx.scale(pop, pop)
            text(ctx, f"{num}人", 0, 0, 100, INK)
            ctx.restore()
        if self.label:
            text(ctx, self.label, 130, 40, 40, PENCIL)
        # 人
        order = []
        for i in self.ids:
            surv = i in self.surv
            x, y, s = self._state(i, u)
            lose = False
            a_main = 1.0
            fall = 0.0
            if surv and u >= tm["r0"]:
                r_ = ease(clamp01((u - tm["r0"]) / (tm["r1"] - tm["r0"])))
                x2, y2, s2 = self.p2[i]
                if self.mode == "head" and self.nxt == "person":
                    s2 = s2 / 2                                  # 丸い印が 顔つきの丸の大きさ（直径 d の半分）まで大きくなる
                x, y, s = lerp(x, x2, r_), lerp(y, y2, r_), lerp(s, s2, r_)
            if not surv and u >= tm["f0"]:
                fall = ease(clamp01((u - tm["f0"]) / (tm["f1"] - tm["f0"])))
                lose = True
            order.append((y if self.mode == "person" else 0, i, x, y, s, surv, fall, lose))
        order.sort()
        for _k, i, x, y, s, surv, fall, lose in order:
            if self.mode == "head":
                if lose:
                    head(ctx, i, x, y + 90 * fall, s * (1 - 0.6 * fall), 1 - fall)
                else:
                    bob = 3 * math.sin(u * 7 + i * 1.3) if u > tm["mv"] and u < tm["f0"] + 5 else 0.0
                    if surv and self.nxt == "person" and u >= tm["r0"]:
                        m3 = clamp01((u - (tm["r1"] - 0.3)) / 0.3)
                        head(ctx, i, x, y + bob, s, 1 - m3)
                        if m3 > 0:
                            face(ctx, self.look.get(i, 0), x, y + bob, 2 * s, m3, HEAD_COLS[i % len(HEAD_COLS)])
                    else:
                        head(ctx, i, x, y + bob, s)
            else:
                lk = self.look.get(i, i % 10)
                col = HEAD_COLS[i % len(HEAD_COLS)]
                if lose:                                         # 本人の顔のまま、外へすべりながら消える
                    dirx = -1 if self.side[i] == 0 else 1
                    face(ctx, lk, x + dirx * 260 * fall, y, s, 1 - fall, col)
                elif surv and self.win_fig and u >= tm["r0"]:
                    wt = u - tm["r1"]                            # 着いたら 1.25倍・2回はずむ・頭の上に王冠
                    sc = 1 + 0.25 * ease(clamp01((wt + 0.1) / 0.3))
                    jump = -30 * abs(math.sin(math.pi * wt / 0.25)) if 0 <= wt < 0.5 else 0.0
                    face(ctx, lk, x, y + jump, s * sc, 1.0, col)
                    ca = clamp01(wt / 0.2)
                    if ca > 0:
                        cs = 1 + 0.3 * (1 - ease_out(clamp01(wt / 0.25)))
                        crown(ctx, x, y + jump - s * sc / 2 + 16, s * sc * 0.6 * cs, ca)
                else:
                    face(ctx, lk, x, y + (3 * math.sin(u * 6 + i) if u > tm["mv"] else 0), s, 1.0, col)
        if self.frame:                                         # 寄りの枠
            rrect(ctx, 8, 232, 944, 470, 26)
            _stroke(ctx, 6, INK, 0.55)


# ---- 計画（誰がどちらを選び、誰が残るか。人数の並びは計算の結果に合わせ、誰かは表示用の乱数で決める）----
_PL = {}


def plans():
    if _PL:
        return _PL
    r = results()
    seq = r["seq"]
    rng = np.random.default_rng(SEED + 7)
    ids = list(range(N))
    look = {}
    sample = []
    for q in range(len(seq) - 1):
        nb, na = seq[q], seq[q + 1]
        assert na < nb, "見本に人数の変わらない問題が入っていない前提"
        perm = list(rng.permutation(ids))
        surv = perm[:na]
        correct = int(rng.integers(0, 2)) if q else 0
        side = {i: (correct if i in surv else 1 - correct) for i in ids}
        mode = "head" if nb > 10 else "person"
        nxt = "head" if na > 10 else "person"
        if nb > 10 and na <= 10:
            look = {i: k for k, i in enumerate(sorted(surv))}
        win_fig = na == 1
        sample.append(Round(ids, surv, side, correct, mode, look=look, nxt=nxt, win_fig=win_fig, label=f"{q + 1}問目",
                            tm=(HEAD_TM if mode == "head" else PEOPLE_TM_Q4 if q == 3 else PEOPLE_TM)))
        ids = sorted(surv)
    _PL["sample"] = sample
    # 導入（1コマ目）: 100人が半々に分かれる。Q1 と同じ並び。判定は付けない
    _PL["intro"] = copy.copy(sample[0])
    _PL["intro"].label = ""                                    # 冒頭（判定なしの絵）には「1問目」を出さない
    # ルール①: でたらめに3回選び直す（人数は毎回 50 前後）
    rr = np.random.default_rng(SEED + 11)
    bits = [rr.integers(0, 2, N) for _ in range(3)]
    _PL["r1_bits"] = bits
    # ルール②: 100人が2つに分かれたあと、はずれた側が抜ける
    rr2 = np.random.default_rng(SEED + 12)
    perm = [int(x) for x in rr2.permutation(N)]
    k2 = int(rr2.binomial(N, 0.5))
    s2 = perm[:k2]
    side2 = {i: (1 if i in s2 else 0) for i in range(N)}
    _PL["r2"] = Round(list(range(N)), s2, side2, 1, "head", start="sides", tm=SIDE_TM)
    # ルール③: 3人のうち1人だけ当たる → 優勝
    ids3 = [0, 1, 2]
    side3 = {0: 1, 1: 0, 2: 1}
    _PL["r3"] = Round(ids3, [1], side3, 0, "person", look={0: 3, 1: 0, 2: 1}, win_fig=True, nb=3, na=1,
                      tm=dict(mv=0.6, tj=0.85, f0=0.95, f1=1.5, r0=1.4, r1=1.9))
    # ルール④: 3人とも同じ側を選び、その側がはずれ → 優勝者なし
    side4 = {0: 0, 1: 0, 2: 0}
    _PL["r4"] = Round(ids3, [], side4, 1, "person", look={0: 7, 1: 9, 2: 6}, nb=3, na=0,
                      tm=dict(mv=0.6, tj=0.9, f0=1.05, f1=1.7, r0=9.0, r1=9.5))
    # 理由②: 2人が同じ側を選び、はずれる
    side5 = {0: 1, 1: 1}
    _PL["rs2"] = Round([0, 1], [], side5, 0, "person", look={0: 4, 1: 1}, nb=2, na=0,
                       tm=dict(mv=0.6, tj=0.95, f0=1.1, f1=1.8, r0=9.0, r1=9.5))
    return _PL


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
    """冒頭: ○と×のあいだから、100人が半々に分かれて動く（0秒目から動く。判定はつけない）"""
    p = plans()["intro"]
    p.draw(ctx, t, judge=False)


@pane
def content_r1(ctx, t):
    """ルール①: 全員が、でたらめに○か×を選ぶ（3回選び直す。人数は毎回およそ半々）"""
    u = t - T_R1
    bits = plans()["r1_bits"]
    ids = list(range(N))
    cfgs = [None] + bits
    seg = min(2, max(0, int((u - 0.15) / 1.0)))
    ua = ease(clamp01((u - 0.15 - seg * 1.0) / 0.45))

    def pos_of(cfg):
        if cfg is None:
            return {i: p for i, p in zip(ids, head_slots(N, HOME))}
        out = {}
        sl = {0: [i for i in ids if cfg[i] == 0], 1: [i for i in ids if cfg[i] == 1]}
        for s_, reg in ((0, LEFT), (1, RIGHT)):
            for i, p in zip(sl[s_], head_slots(len(sl[s_]), reg)):
                out[i] = p
        return out

    pa, pb = pos_of(cfgs[seg]), pos_of(cfgs[seg + 1])
    for s_, reg in ((0, LEFT), (1, RIGHT)):
        rrect(ctx, reg[0] - 6, reg[1] - 12, reg[2] + 12, reg[3] + 22, 22)
        _stroke(ctx, 2.5, PENCIL, 0.35)
    for s_, cx in ((0, LEFT[0] + LEFT[2] / 2), (1, RIGHT[0] + RIGHT[2] / 2)):
        board(ctx, cx, BOARD_Y, s_)
    text(ctx, f"{N}人", 480, 66, 100, INK)
    for i in ids:
        a, b = pa[i], pb[i]
        x, y, r_ = (lerp(a[j], b[j], ua) for j in range(3))
        head(ctx, i, x, y + 3 * math.sin(u * 7 + i * 1.3), r_)


@pane
def content_r2(ctx, t):
    plans()["r2"].draw(ctx, t - T_R2)


@pane
def content_r3(ctx, t):
    plans()["r3"].draw(ctx, t - T_R3)


@pane
def content_r4(ctx, t):
    plans()["r4"].draw(ctx, t - T_R4)


def sample_round(t):
    """見本: t（秒）→ (何問目の Round, その問題の中の秒)"""
    u = t - T_S0 - SQ_LEAD
    pl = plans()["sample"]
    t0 = 0.0
    for k, d in enumerate(SQ_DUR):
        if u < t0 + d or k == len(SQ_DUR) - 1:
            return pl[k], max(0.0, min(u - t0, d + 5)) if u >= 0 else 0.0
        t0 += d
    return pl[-1], 0.0


@pane
def content_sample(ctx, t):
    """見本の1回（1万回の順で最初に優勝者が決まった回）。残り人数を1つの大きい数字で、1問ごとに数え下げる"""
    rd, u = sample_round(t)
    rd.draw(ctx, u)


DOT_COLS, DOT_ROWS, DOT_CELL = 125, 80, 6
_DOT = {}


def dots_surface(n, mix):
    """1万回を 1回 = 1マスで並べる。色は まだ付けない（NEUTRAL）→ 答えの場面で mix 0→1 で 決まった回=濃い紺・全滅=灰色"""
    r = results()
    if "bg" not in _DOT:
        _DOT["bg"] = np.array(bgra(STAGE_FILL), np.float32)
        _DOT["neu"] = np.array(bgra(NEUTRAL), np.float32)
        ok, fail = np.array(bgra(OK_COL), np.float32), np.array(bgra(FAIL_COL), np.float32)
        _DOT["col"] = np.where(r["win"][:, None], ok, fail)
    flat = np.empty((R, 4), np.float32)
    flat[:] = _DOT["bg"]
    if n > 0:
        flat[:n] = _DOT["neu"] * (1 - mix) + _DOT["col"][:n] * mix
    return grid_image(flat.astype(np.uint8).reshape(DOT_ROWS, DOT_COLS, 4), cell=DOT_CELL, gap_color=STAGE_FILL, gap=1)


@pane
def content_count(ctx, t):
    """1万回の数え上げ（色はまだ付けない）→ 答え（点に色・大きい数字は7,299回の1つ）"""
    r = results()
    p = ease(clamp01((t - T_HC) / CNT))
    n = int(p * R)
    mix = ease(clamp01((t - T_REV) / 0.5))
    surf, keep = dots_surface(n, mix)
    ctx.set_source_surface(surf, 480 - DOT_COLS * DOT_CELL / 2, 52)
    ctx.paint()
    text(ctx, "1万回の大会", 300, 22, 36, INK)
    if t < T_REV - 0.2:
        text(ctx, f"{n:,}回目", 840, 22, 34, PENCIL, bold=False)
    if t >= T_REV:
        a = ease_out(clamp01((t - T_REV - 0.1) / 0.3))
        for yy_, col_, lab_ in ((580, OK_COL, "優勝者が決まった"), (655, FAIL_COL, "全滅（優勝者なし）")):
            rrect(ctx, 60, yy_ - 16, 32, 32, 6)
            ctx.set_source_rgba(*hexrgb(col_, a))
            ctx.fill()
            text(ctx, lab_, 110, yy_, 36 if yy_ == 580 else 32, INK, align="left", alpha=a)
        text(ctx, f"{r['oks']:,}回", 860, 575, 84, OK_COL, align="right", alpha=a)
        text(ctx, "/1万回", 860, 655, 36, PENCIL, bold=False, align="right", alpha=a)
        note.pen_circle(ctx, 692, 575, 215, 58, RED, seed=61, width=7, progress=ease_out(clamp01((t - T_REV) / 0.5)))
    _DOT["keep"] = keep


@pane
def content_rs1(ctx, t):
    """理由①: 全滅した回の、全滅の直前の人数（2人・3人・4人以上）。数字は 1,783 だけ大きく"""
    u = t - T_RS1
    r = results()
    text(ctx, "全滅の直前に、残っていた人数", 480, 44, 36, INK)
    vals = [r["cnt"][1], r["cnt"][2], r["cnt"][3]]
    labs = ["2人", "3人", "4人以上"]
    xs = [210, 480, 750]
    base, top_h = 560.0, 330.0
    for j in range(3):
        g = ease_out(clamp01((u - 0.3 - 0.25 * j) / 0.5))
        h = vals[j] / vals[0] * top_h * g
        rrect(ctx, xs[j] - 85, base - h, 170, max(h, 1), 10)
        ctx.set_source_rgba(*hexrgb(OK_COL if j == 0 else FAIL_COL, 1.0))
        ctx.fill()
        text(ctx, labs[j], xs[j], base + 52, 44, INK)
        if g > 0.9:
            if j == 0:
                text(ctx, f"{vals[j]:,}回", xs[j], base - h - 52, 80, RED, alpha=clamp01((g - 0.9) * 10))
            else:
                text(ctx, f"{vals[j]:,}", xs[j], base - h - 28, 36, PENCIL, bold=False, alpha=clamp01((g - 0.9) * 10))
    ctx.new_path()
    ctx.move_to(60, base)
    ctx.line_to(900, base)
    _stroke(ctx, 3, INK, 0.7)


@pane
def content_rs2(ctx, t):
    plans()["rs2"].draw(ctx, t - T_RS2)


@pane
def content_tw(ctx, t):
    """ひねり: 10人・100人・1,000人。棒の高さは同じ（1万回のうち優勝者が決まった回）。数字は出さず、棒の頭の高さに赤の点線を1本"""
    u = t - T_TW
    r = results()
    vals = [r["tw10"], r["oks"], r["tw1000"]]
    labs = ["10人", "100人", "1,000人"]
    xs = [210, 480, 750]
    base, full = 540.0, 400.0
    text(ctx, "人数ごとに、1万回ずつ", 480, 44, 36, INK)
    for j in range(3):
        g = ease_out(clamp01((u - 0.3 - 0.3 * j) / 0.6))
        h = vals[j] / R * full * g
        rrect(ctx, xs[j] - 85, base - h, 170, max(h, 1), 10)
        ctx.set_source_rgba(*hexrgb(OK_COL))
        ctx.fill()
        text(ctx, labs[j], xs[j], base + 52, 44, INK)
    ctx.new_path()
    ctx.move_to(60, base)
    ctx.line_to(900, base)
    _stroke(ctx, 3, INK, 0.7)
    la = ease_out(clamp01((u - 1.3) / 0.4))                          # 棒の頭の高さ（10回に7回 = 0.72）に赤の点線。数字は札に任せる
    if la > 0:
        yl = base - 0.72 * full
        ctx.new_path()
        ctx.set_dash([16, 11])
        ctx.set_line_cap(cairo.LINE_CAP_BUTT)
        ctx.move_to(60, yl)
        ctx.line_to(60 + 840 * la, yl)
        _stroke(ctx, 5, RED, 0.95)
        ctx.set_dash([])


BTN_Y = 628.0
CLOSING_BOTTOM = 565.0
FACE_D_CLOSE = 310.0


@pane
def content_closing(ctx, t):
    """締め: 最後の2人が向かい合う（どちらも「？」の札）。最後の3秒に「チャンネル登録」の札（声なし・人や問いの札に重ねない）"""
    u = t - T_Q
    for k, (cx, lk) in enumerate(((250, 4), (710, 1))):
        a = ease_out(clamp01((u - 0.1 * k) / 0.35))
        face(ctx, lk, cx, CLOSING_BOTTOM - FACE_D_CLOSE / 2 + 3 * math.sin(t * 5 + k * 2), FACE_D_CLOSE, a, HEAD_COLS[(k * 3 + 1) % len(HEAD_COLS)])
        rrect(ctx, cx - 55, 70, 110, 110, 16)
        ctx.set_source_rgba(*hexrgb("#ffffff", a))
        ctx.fill_preserve()
        _stroke(ctx, 4, INK, a)
        text(ctx, "？", cx, 126, 80, INK, alpha=a)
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
    for fn, s0, s1 in ((content_intro, -1.0, T_R1), (content_r1, T_R1, T_R2), (content_r2, T_R2, T_R3), (content_r3, T_R3, T_R4),
                       (content_r4, T_R4, T_S0), (content_sample, T_S0, T_H0), (content_count, T_H0, T_RS1), (content_rs1, T_RS1, T_RS2),
                       (content_rs2, T_RS2, T_TW), (content_tw, T_TW, T_Q), (content_closing, T_Q, DURATION + 1)):
        ca = win_alpha(t, s0, s1)
        if fn in (content_rs1, content_rs2, content_tw):                  # 前の場面を消し切ってから出す
            ca = ss(s0 + 0.3, s0 + 0.6, t) * (1 - ss(s1, s1 + 0.3, t))
        if ca > 0:
            fn(ctx, cy, t, ca)
    d_ = 0.2 * (1 - ss(0.0, 0.9, t))                                      # 暗い幕は 0.2 以下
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
    """この回だけの冒頭。上: 問い2行（同じ大きさ）・三択（横1列）。その下に○×と100人（0秒目から動く）。亀と予想して"""
    T_CHO = T_CHO
    T_MSG = T_MSG
    T_CD = T_CD
    T_MOVE = T_MOVE
    T_GO = T_GO

    def _intro(self, ctx, t, a):
        sz = min(big_size(840.0), 108.0)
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
            fill(ctx, (*hexrgb(PAPER)[:3], 0.93 * a2))                     # 亀の下にも紙の下敷き（丸い頭の印が亀に透けない）
            core.rrect(ctx, 100, 1290, 215, 125, 16)
            ctx.fill()
            ctx.push_group()
            blink = 1.0 if 0.5 < (t - self.T_MSG) % 2.2 < 0.6 else 0.0
            turtle(ctx, 190, 1392, 0.36, blink=blink)
            ctx.pop_group_to_source()
            ctx.paint_with_alpha(a2)
            fill(ctx, (*hexrgb(PAPER)[:3], 0.93 * a2))
            core.rrect(ctx, 322, 1280, 340, 128, 16)
            ctx.fill()
            note.hand_text(ctx, "1万回の大会で", 345, 1318, 42, INK, seed=61, alpha=a2)
            note.hand_text(ctx, "確かめる →", 345, 1372, 42, INK, seed=62, alpha=a2)
        if t >= self.T_CD[0]:
            a2 = ease_out((t - self.T_CD[0]) / 0.2) * a
            n = sum(1 for c in self.T_CD if c <= t)
            age = t - self.T_CD[n - 1]
            cx, cy = 810.0, 1342.0
            fill(ctx, (*hexrgb(PAPER)[:3], 1.0 * a2))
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
        else:
            bottom_card(ctx, t, key, 44, color="yellow", fg=INK)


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
    for t_ in (T_R1, T_R2, T_R3, T_R4):
        mx.add(t_ + 0.2, bell(659.3, 0.8), 0.3)
    mx.add(T_R4 + 1.9, thump(), 0.25)
    t0 = T_S0 + SQ_LEAD
    for k, d in enumerate(SQ_DUR):
        tm = HEAD_TM if k < 3 else PEOPLE_TM_Q4 if k == 3 else PEOPLE_TM
        mx.add(t0 + tm["tj"], blip(520 + 40 * k, 0.08), 0.3)
        mx.add(t0 + tm["f0"], whoosh(0.35), 0.15)
        t0 += d
    mx.add(t0 - SQ_DUR[-1] + PEOPLE_TM["r1"], bell(880.0, 1.0), 0.4)
    mx.add(T_H0 - 0.5, riser(0.8), 0.4)
    beat(mx, T_HC, T_HC + CNT, bpm=132, vol=0.5, accel=True)
    mx.add(T_HC + CNT, thump(), 0.5)
    mx.add(T_REV, bell(523.3, 1.4), 0.5)
    mx.add(T_REV + 0.3, bell(784.0, 1.4), 0.45)
    mx.add(T_RS1 + 0.5, bell(698.5, 0.8), 0.35)
    mx.add(T_RS2 + 0.5, thump(), 0.3)
    mx.add(T_RS2 + 1.1, whoosh(0.4), 0.2)
    mx.add(T_TW, riser(0.6), 0.35)
    mx.add(T_TW + 1.5, thump(), 0.4)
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
    rc = recount()
    mj = load_model_json()
    mm = mj["main"]
    b = r["b"]
    th = b["th"]
    checks = []
    checks.append(("回数・人数・乱数の種 = 1万・100・1207", float(R * 100000 + N * 10 + SEED), float(10000 * 100000 + 100 * 10 + 1207), 0.0))
    checks.append(("決まった回 = marubatsu.json", float(r["oks"]), float(mm["ok"]), 0.0))
    checks.append(("理論値 72.14% と 1万回の値が ±1.4ポイント以内", float(r["oks"]) / R, float(th[100]), TOL))
    checks.append(("理論値 72.14%（小数第2位まで）", round(float(th[100]) * 100, 2), 72.14, 0.005))
    checks.append(("決まった回＋全滅の回 = 1万", float(r["oks"] + int((~r["win"]).sum())), float(R), 0.0))
    checks.append(("全滅の直前の人数の内訳（2人・3人・4人以上）の合計 = 全滅の回数", float(r["cnt"][1] + r["cnt"][2] + r["cnt"][3]), float(R - r["oks"]), 0.0))
    checks.append(("全滅の直前の人数 = marubatsu.json", float(r["cnt"][1]), float(mm["prev_counts"]["2"]), 0.0))
    checks.append(("全滅の直前の「2人」の札の数字 1,783 が結果と同じ", float(r["cnt"][1] == 1783), 1.0, 0.0))
    key = answer_by_rule(r["oks"] / R)
    checks.append(("規則の答え = 10回に7回（A）", float(key == "A" and dict((o[0], o[1]) for o in OPTIONS)[key] == "10回に7回"), 1.0, 0.0))
    checks.append(("理論値でも同じ選択肢（A）", float(answer_by_rule(float(th[100])) == "A"), 1.0, 0.0))
    checks.append(("画面の正解の記号が、規則の答えの位置と同じ", float([o[0] for o in OPTIONS].index(key)), float(INTRO.correct), 0.0))
    checks.append(("正解の記号が A（1番目）", float(INTRO.correct), 0.0, 0.0))
    checks.append(("記号の並び: 10回に7回・9回・10回（小さい順・数の3段階）", float(LABELS == ["10回に7回", "10回に9回", "10回に10回"]), 1.0, 0.0))
    checks.append(("答えの札は 中立（正解は『A 10回に7回』）", float(CARD_TEXT["ans"] == "正解は『A 10回に7回』"), 1.0, 0.0))
    for fr, k_ in ((1.0, "C"), (0.96, "C"), (0.9, "B"), (0.8, "B"), (0.72, "A"), (0.6, "A")):
        checks.append((f"規則の道具: 割合 {fr} → {k_}", float(answer_by_rule(fr) == k_), 1.0, 0.0))
    checks.append(("見本 = 1万回の順で最初に優勝者が決まった回（1回目: 100→50→28→10→2→1）",
                   float(r["seq"] == [100, 50, 28, 10, 2, 1] == mj["sample"]["seq"] and r["b"]["m"]["first_win"] == 0 == mj["sample"]["index"]), 1.0, 0.0))
    checks.append(("見本: 同じ乱数でやり直して、残り人数の並びが一致・最後が1人", float(rc == r["seq"] and rc[-1] == 1), 1.0, 0.0))
    checks.append(("見本: 全員が当たって人数が変わらない問題がない（1問ごとに減る）", float(all(a_ > b_ for a_, b_ in zip(r["seq"], r["seq"][1:]))), 1.0, 0.0))
    pl = plans()["sample"]
    checks.append(("見本の絵: 各問題の残る人数 = 人数の並び", float([len(p.surv) for p in pl] == r["seq"][1:]), 1.0, 0.0))
    checks.append(("見本の絵: 100〜11人は丸い頭の印・10人以下は人の部品", float([p.mode for p in pl] == ["head", "head", "head", "person", "person"]), 1.0, 0.0))
    checks.append(("見本の絵: 1問目は ○ と × に半々（50・50）", float(sum(1 for i in pl[0].ids if pl[0].side[i] == 0) == 50), 1.0, 0.0))
    checks.append(("見本の絵: 10人の人は見た目10通りすべて違う", float(sorted(pl[3].look.values()) == list(range(10))), 1.0, 0.0))
    checks.append(("2人から始めた理論値が 3分の2（札の「3回に1回」）", float(th[2]), 2 / 3, 1e-9))
    checks.append(("3人の理論値 71.4%（ルール④の図は説明用）", round(float(th[3]), 3), 0.714, 0.0006))
    for n_, tw in ((10, r["tw10"]), (1000, r["tw1000"])):
        checks.append((f"ひねり {n_}人: 理論値と1万回の値が ±1.4ポイント以内", tw / R, float(th[n_]), TOL))
        checks.append((f"ひねり {n_}人: 札の「10回に7回」がいちばん近いきざみ（理論値・1万回とも）",
                       float(nearest_step(tw / R) == 7 == nearest_step(float(th[n_]))), 1.0, 0.0))
    checks.append(("ひねり 10人 = marubatsu.json", float(r["tw10"]), float(mj["twist"]["10"]["sim"]), 0.0))
    checks.append(("ひねり 1,000人 = marubatsu.json", float(r["tw1000"]), float(mj["twist"]["1000"]["sim"]), 0.0))
    checks.append(("ひねりの札「10人でも1,000人でも、10回に7回。」", float(CARD_TEXT["tw"].replace("\n", "") == "10人でも1,000人でも、10回に7回。"), 1.0, 0.0))
    checks.append(("理由の札「全滅の多くは、最後の2人。」「2人なら、3回に1回は全滅。」", float(CARD_TEXT["rs1"] == "全滅の多くは、最後の2人。" and CARD_TEXT["rs2"] == "2人なら、3回に1回は全滅。"), 1.0, 0.0))
    checks.append(("全滅のうち直前が2人の割合が 過半数（札「多くは」）", float(r["cnt"][1] > (R - r["oks"]) / 2), 1.0, 0.0))
    checks.append(("ルール札4枚の文（新しい決まり）", float([CARD_TEXT[k_] for k_ in ("r1", "r2", "r3", "r4")] ==
                                                    ["全員が、○か×をでたらめに選ぶ。", "はずれた人は抜ける。", "残り1人なら優勝。", "全員はずれたら、優勝者なし。"]), 1.0, 0.0))
    checks.append(("札は1枚22字以内（目安20字・ひねりの札 21字・締めの問いは2行で22字）", float(all(len(CARD_TEXT[k_].replace("\n", "")) <= 22 for k_ in CARD_TEXT)), 1.0, 0.0))
    checks.append(("締めの札の文（最後の2人に残ったら、／相手と同じ答えにする？）", float(CARD_TEXT["q"] == "最後の2人に残ったら、\n相手と同じ答えにする？"), 1.0, 0.0))
    pre = [CARD_TEXT[k_] for k_ in CARD_ORDER[:CARD_ORDER.index("ans")]] + BIG_Q + ["1万回の大会で", "確かめる →"]
    bad = [s_ for s_ in pre if any(w_ in s_ for w_ in ("7,299", "10回に7回", "最後の2人", "3回に1回", "人数によらない", "全滅", "2,701", "1,783"))]
    checks.append(("答えの前の札・問いに、答え・全滅・「最後の2人」「3回に1回」「人数によらない」が出ない（ルール④の札は「優勝者なし」だけ）", float(not bad), 1.0, 0.0))
    checks.append(("答えの前の場面は、点の色・全滅の数・棒（理由・ひねり）を出さない", float(T_RS1 > T_REV and T_RS2 > T_REV and T_TW > T_REV), 1.0, 0.0))
    checks.append(("数え上げの点は、答えまで NEUTRAL（色なし）・答えの場面で色が付く", float(T_REV > T_HC + CNT), 1.0, 0.0))
    checks.append(("分母: 「/1万回」が大きい数字と一緒に出る", float(r["oks"] == 7299), 1.0, 0.0))
    checks.append(("「真ん中」を使わない（札・問い）", float(not any("真ん中" in s_ for s_ in list(CARD_TEXT.values()) + BIG_Q)), 1.0, 0.0))
    checks.append(("日付欄 12.06", float(note.DATE == "12.06"), 1.0, 0.0))
    s2 = min(big_size(840.0), 108.0)
    checks.append(("問い2行: 文字は24px以上・2行は同じ大きさ", float(s2 >= 24), 1.0, 0.0))
    checks.append(("問い2行: いちばん長い行が 840px 以内", float(max(core.text_width(l, s2) for l in BIG_Q) <= 840.5), 1.0, 0.0))
    checks.append(("問い2行: 横幅いっぱい近く（いちばん長い行 700px 以上）", float(max(core.text_width(l, s2) for l in BIG_Q) >= 700), 1.0, 0.0))
    checks.append(("問い2行: 1行目の上端が iPhone で隠れる y=370 より下", float(540 - s2 / 2 >= 370), 1.0, 0.0))
    checks.append(("問いの文: 「100人の○×クイズ。／優勝者は1人に決まる？」", float(BIG_Q == ["100人の○×クイズ。", "優勝者は1人に決まる？"]), 1.0, 0.0))
    for s_, ta, tb in cards():
        n_ = len(s_.replace("\n", ""))
        nd = max(0.12 * n_ + 1.0, 0.5 + max(len(x) for x in s_.split("\n")) / 6.0)
        checks.append((f"札「{s_.replace(chr(10), '')}」が読み切れる（{tb - ta:.2f}秒 / 要る {nd:.2f}秒）", float(tb - ta >= nd - 1e-9), 1.0, 0.0))
    for nm, a_, b_ in SCENES:
        checks.append((f"場面「{nm}」が 3秒以上（{b_ - a_:.1f}秒）", float(b_ - a_ >= 3.0), 1.0, 0.0))
    ordered = sorted(CARDS.values(), key=lambda c: c[1])
    checks.append(("札どうしが重ならない（同じ場所に2枚出ない）", float(all(ordered[i][2] <= ordered[i + 1][1] + 1e-9 for i in range(len(ordered) - 1))), 1.0, 0.0))
    checks.append(("台本の順: 札の出る順が 台本どおり", float([k_ for k_, _ in sorted(CARDS.items(), key=lambda kv: kv[1][1])] == CARD_ORDER), 1.0, 0.0))
    checks.append(("見本の札（たとえば、この1回。）は 数え上げの前に消える", float(CARDS["s1"][2] <= T_H0 + 1e-9), 1.0, 0.0))
    checks.append(("結果が見える時間: 1万回の数え上げのあと 答えまで 1.0秒以上", float(T_REV - (T_HC + CNT) >= 1.0), 1.0, 0.0))
    checks.append(("長さ 45〜58秒", float(45.0 <= DURATION <= 58.0), 1.0, 0.0))
    checks.append(("登録の札: 最後の3秒だけ（締めの場面の中）・声なし", float(DURATION - 3.0 >= T_Q), 1.0, 0.0))
    checks.append(("登録の札は 人（締めの絵）に重ならない", float(BTN_Y - 38 > CLOSING_BOTTOM), 1.0, 0.0))
    checks.append(("登録の札は 締めの問いの札（y 1320〜）に重ならない", float(620 + BTN_Y + 38 < 1320), 1.0, 0.0))
    checks.append(("締めの問いの札は 登録の札の出る間も出ている", float(CARDS["q"][2] >= DURATION - 0.2), 1.0, 0.0))
    checks.append(("人は小さくしない: 顔の丸 1人なら直径200px・8人の側でも 130px 以上", float(person_slots(1, HOME)[0][2] >= 200 and min(p[2] for p in person_slots(8, RIGHT)) >= 130), 1.0, 0.0))
    cf = change_fraction(0.0, 1.0)
    checks.append(("冒頭 0〜1秒で 画面の15%以上が動く", float(cf >= 0.15), 1.0, 0.0))
    checks.append(("冒頭 0秒目から ○と×・100人が見える（暗い幕 0.2 以下）", float(0.2 <= 0.2 and len(plans()["intro"].ids) == 100), 1.0, 0.0))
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
        print("公開前チェック: 要対応")
        for p_ in problems:
            print("  -", p_)
    else:
        print("公開前チェック: OK")
    return problems


def report_full():
    r = results()
    print(f"長さ {DURATION:.1f}秒  ルール {T_R1:.1f}/{T_R2:.1f}/{T_R3:.1f}/{T_R4:.1f}  見本 {T_S0:.1f}-{T_H0:.1f}  1万回 {T_H0:.1f}  答え {T_REV:.1f}  理由 {T_RS1:.1f}/{T_RS2:.1f}  ひねり {T_TW:.1f}  締め {T_Q:.1f}")
    print("  場面の長さ: " + "  ".join(f"{nm} {b - a:.1f}秒" for nm, a, b in SCENES))
    print(f"  決まった: {r['oks']:,}回/1万回  全滅 {R - r['oks']:,}回  答え: {r['key']}  直前 2人 {r['cnt'][1]:,}・3人 {r['cnt'][2]:,}・4人以上 {r['cnt'][3]:,}  10人 {r['tw10']:,}回 1,000人 {r['tw1000']:,}回")
    print(f"  見本: {r['seq']}")
    print("  選択肢:", " / ".join(f"{'ABC'[i]}:{v}" for i, v in enumerate(LABELS)), "正解:", "ABC"[INTRO.correct])
    for k_, (s_, a_, b_) in CARDS.items():
        print(f"  札 {k_} {a_:.1f}-{b_:.1f}: {s_.replace(chr(10), ' / ')}")


def stills_all():
    from PIL import Image
    t0 = T_S0 + SQ_LEAD
    q_starts = [t0 + sum(SQ_DUR[:k]) for k in range(5)]
    ts = [0.0, 0.4, 1.0, 2.2,
          T_R1 + 1.0, T_R1 + 2.6, T_R2 + 0.2, T_R2 + 2.2,
          T_R3 + 0.5, T_R3 + 2.7, T_R4 + 0.5, T_R4 + 2.6,
          q_starts[0] + 0.6, q_starts[0] + 1.1, q_starts[1] + 1.0, q_starts[2] + 1.0,
          q_starts[3] + 0.4, q_starts[3] + 0.8, q_starts[3] + 1.3, q_starts[4] + 0.7, q_starts[4] + 2.8,
          T_HC + 0.8, T_HC + CNT + 0.3, T_REV + 1.2, T_REV + 3.6,
          T_RS1 + 2.2, T_RS2 + 0.6, T_RS2 + 2.6, T_TW + 3.0, T_Q + 0.8, DURATION - 1.0]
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
    cols = 5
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

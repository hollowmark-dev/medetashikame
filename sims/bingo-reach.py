"""リーチ一番乗りの人が、最初にビンゴする？（ビンゴ大会30人）— 2026-11-13 作成（ナレーションなし・60秒未満）

台本は research/shorts_1128_fable_prob_2026-11-13.md の「A. ビンゴ」（札の文は骨組みどおり。数字はモデルから入れる）。
計算の本体はこのファイルの「計算（1万回）」の節（置き方・seed 1128・答えの決め方は、1万回を回す前に固定した docstring を、その節にそのまま残してある。ここでは変えない）。
この sim は「1万回の結果を読んで絵にする」ところ。結果は out/models_1128/bingo.json と照合する。

【置き方】（「計算（1万回）」の節と同じ。結果を見て変えていない）
  ① 30人のビンゴ大会。75個式のカード（5×5・列ごとの範囲あり・まん中はフリー）。球は1〜75をでたらめな順に1個ずつ。
  ② リーチ＝どれかの列であと1つで揃う状態。ビンゴ＝列が全部開く。たて5・よこ5・ななめ2。
  ③ 主役＝いちばん早くリーチになった人。同じ球で複数人がリーチなら、カード番号の若い1人。
  ④ 当たり＝主役が、いちばん早くビンゴになった人たちの中にいる（同じ球で同時にビンゴなら全員が一番乗り）。
  1回 = 30人の大会1回。1万回。
【答えの決め方】（answer_by_rule。計算の前に固定）
  当たりの割合が 0.8・0.5・0.2 のどれにいちばん近いか。
【見本の1回】 1万回の最初の1回そのもの（主役は12個目でリーチ・最初のビンゴは22個目・別の人が先）。
  同じ乱数で、別の書き方（カードを1枚ずつ開けていく）で数え直し（recount）、run_checks で照合する。
【言い方】 答えは中立に「正解は『10回に2回』。」。答えの前に 10個目・21個目・8人（中央値）を出さない。
  割合の札だけ分母を付ける（「1万回のうち」「100回に」）。数だけの札には付けない。
  絵は カード・球・数字・グラフだけ（人や生き物は描かない）。
問い: 「リーチ一番乗りの人が、／最初にビンゴする？」
選択肢: A 10回に8回 ／ B 10回に5回 ／ C 10回に2回（数の3段階。正解の記号は C。run_checks で確かめる）
締め: 「あなたは、リーチから何個待ったことがありますか？」
"""
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# =====================================================================
# 計算（1万回）— この1ファイルだけで、結果と out/models_1128/bingo.json を作り直せる（python sims/bingo-reach.py --model）
# 計算の置き方・種・答えの決め方は、回す前に固定した（結果を見て変えていない）。元の docstring:
#
# ビンゴ30人。リーチ一番乗りの人が、最初にビンゴする？（slug: bingo-reach 予定）の計算。
#
# 確率のルールだけで決まる（仮置きの数字なし）。計算の前に決めたこと:
# - カード: ふつうの75個式。5×5、列ごとに 1〜15・16〜30・31〜45・46〜60・61〜75 から5個ずつ（重なりなし）。まん中はフリー（最初から開いている）。
# - 球: 1〜75 を1個ずつ、でたらめな順に引く。全員のカードを同時に開ける。
# - 列: たて5・よこ5・ななめ2の12本。リーチ＝どれかの列で、あと1つで揃う状態（フリーを含む列は球3個でリーチ）。ビンゴ＝どれかの列が全部開く。
# - 主役＝いちばん早くリーチになった人。同じ球で何人も同時にリーチになったら、カード番号の若い人を主役にする。
# - 当たり＝主役が「いちばん早くビンゴになった人たち」の中にいる（同じ球で同時にビンゴなら、その全員が一番乗り）。
# 1回 = 30人のビンゴを1回。1万回。乱数の種は 1128（計算の前に決めた）。見本は1万回の最初の1回。
#
# 答え（問い「リーチ一番乗りの人が、最初にビンゴする？」A 10回に8回 / B 10回に5回 / C 10回に2回）の決め方（計算の前に固定）:
# 当たりの割合が 0.8・0.5・0.2 のどれにいちばん近いか（差の大きさ）で決める。
# ひねり: 人数だけ変えて（5人・10人・100人）同じ数え方で当たりの割合を出す。
# =====================================================================
R, SEED, P = 10000, 1128, 30
OPTIONS = [("10回に8回", 0.8), ("10回に5回", 0.5), ("10回に2回", 0.2)]
LINES = [[(r, c) for c in range(5)] for r in range(5)] + [[(r, c) for r in range(5)] for c in range(5)] \
    + [[(i, i) for i in range(5)], [(i, 4 - i) for i in range(5)]]


def make_cards(rng, n):
    g = np.zeros((n, 5, 5), int)
    for c in range(5):
        g[:, :, c] = rng.random((n, 15)).argsort(1)[:, :5] + 15 * c + 1
    return g


def game(rng, n=P):
    g = make_cards(rng, n)
    order = rng.permutation(np.arange(1, 76))
    pos = np.empty(76, int)
    pos[order] = np.arange(75)
    t = pos[g].astype(float)               # 何番目の球で開くか（0から）
    t[:, 2, 2] = -1                        # フリー
    lt = np.stack([np.sort(np.stack([t[:, r, c] for r, c in L], 1), 1) for L in LINES], 1)   # (n,12,5)
    reach = lt[:, :, 3].min(1)             # 4つ開いた時刻（＝リーチ）
    bingo = lt[:, :, 4].min(1)
    star = int(np.nonzero(reach == reach.min())[0][0])
    firsts = np.nonzero(bingo == bingo.min())[0]
    reach_before_bingo = int((reach < bingo.min()).sum())     # 最初のビンゴの球より前にリーチになっていた人数
    return dict(win=bool(star in firsts), star=star, firsts=[int(x) for x in firsts],
                reach_call=int(reach.min()) + 1, bingo_call=int(bingo.min()) + 1, reach_by_bingo=reach_before_bingo,
                cards=g, order=order, reach=reach, bingo=bingo)


def run(n=P, seed=SEED, r=R, keep_first=False):
    rng = np.random.default_rng(seed)
    out = [game(rng, n) for _ in range(r)]
    first = out[0]
    s = dict(n=n, win=int(sum(o["win"] for o in out)),
             reach_call_median=float(np.median([o["reach_call"] for o in out])),
             bingo_call_median=float(np.median([o["bingo_call"] for o in out])),
             reach_by_bingo_median=float(np.median([o["reach_by_bingo"] for o in out])))
    if keep_first:
        s["sample"] = dict(win=first["win"], star=first["star"], firsts=first["firsts"], reach_call=first["reach_call"],
                           bingo_call=first["bingo_call"], order=[int(x) for x in first["order"]],
                           star_card=first["cards"][first["star"]].tolist(),
                           winner_card=first["cards"][first["firsts"][0]].tolist())
    return s


def build_model_json():
    """旧 main と同じ中身（1万回の主な数・ひねり（人数だけ変える）・別の種5通り）"""
    main_ = run(keep_first=True)
    frac = main_["win"] / R
    ans = min(OPTIONS, key=lambda o: abs(frac - o[1]))[0]
    tw = {str(n): run(n, seed=SEED + n)["win"] for n in (5, 10, 100)}
    seeds = [run(seed=s, r=2000)["win"] / 2000 for s in range(200, 205)]
    return dict(main=main_, answer=ans, frac=round(frac, 4), twist=tw, other_seeds_2000=seeds,
                random_one=round(1 / P, 4))


def load_model_json():
    """out/models_1128/bingo.json を読む。なければ上の計算を回して作る（公開側には out/ がない）"""
    if MODEL_JSON.exists():
        return json.loads(MODEL_JSON.read_text(encoding="utf-8"))
    txt = json.dumps(build_model_json(), ensure_ascii=False, indent=1)
    try:
        MODEL_JSON.parent.mkdir(parents=True, exist_ok=True)
        MODEL_JSON.write_text(txt, encoding="utf-8")
    except OSError:
        pass
    return json.loads(txt)


SLUG = "bingo-reach"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / SLUG
MODEL_JSON = ROOT / "out" / "models_1128" / "bingo.json"
DATE = "11.29"                                       # 日付欄（公開予定日の仮置き。あとで変える）


def answer_by_rule(frac):
    """答えの決め方（計算の前に固定）。当たりの割合に いちばん近い選択肢"""
    return min(OPTIONS, key=lambda o: abs(frac - o[1]))[0]


# =====================================================================
# 結果（上の節の game をそのまま使う）
# =====================================================================
_RES = {}


def _play(n, seed, r):
    rng = np.random.default_rng(seed)
    win, rc, bc, rbb, tie, later = [], [], [], [], [], []
    for _ in range(r):
        o = game(rng, n)
        win.append(o["win"])
        rc.append(o["reach_call"])
        bc.append(o["bingo_call"])
        rbb.append(o["reach_by_bingo"])
        rch = o["reach"]
        tie.append(o["star"] == int(np.flatnonzero(rch == rch.min())[0]))      # 主役 = 同時なら番号の若い人
        later.append(o["bingo_call"] > o["reach_call"])
    return dict(win=np.array(win), rc=np.array(rc), bc=np.array(bc), rbb=np.array(rbb), tie=np.array(tie), later=np.array(later))


def results():
    """1万回の結果。1回ごとの当たり・最初のリーチ・最初のビンゴの球の番号・ひねり（10人・100人）"""
    if _RES:
        return _RES["r"]
    p = OUT / "cache" / "games.npz"
    if p.exists():
        z = np.load(p)
        d = {k: z[k] for k in z.files}
    else:
        d = _play(P, SEED, R)
        for n in (10, 100):
            d[f"tw{n}"] = np.array(int(_play(n, SEED + n, R)["win"].sum()))
        p.parent.mkdir(parents=True, exist_ok=True)
        np.savez(p, **d)
    wins = int(d["win"].sum())
    key = answer_by_rule(wins / R)
    _RES["r"] = dict(d=d, wins=wins, key=key, cum=np.cumsum(d["win"].astype(int)),
                     rc_med=float(np.median(d["rc"])), bc_med=float(np.median(d["bc"])), rbb_med=float(np.median(d["rbb"])),
                     tw10=int(d["tw10"]), tw100=int(d["tw100"]))
    return _RES["r"]


_G = {}


def game0():
    """見本の1回 = 1万回の最初の1回（同じ乱数の使い方）。カード30枚・球の順つき"""
    if _G:
        return _G["g"]
    rng = np.random.default_rng(SEED)
    o = game(rng, P)
    pos = np.empty(76, int)
    pos[o["order"]] = np.arange(75)
    o["pos"] = pos
    _G["g"] = o
    return o


def opened(k):
    """球を k 個引いたあとの (30,5,5) 開いているか（まん中はフリー）"""
    o = game0()
    op = o["pos"][o["cards"]] < k
    op[:, 2, 2] = True
    return op


def star_line():
    """主役のカードの、リーチの列（球 reach_call 個の時点）と、待っているマス"""
    o = game0()
    op = opened(o["reach_call"])[o["star"]]
    for L in LINES:
        if sum(bool(op[r, c]) for r, c in L) == 4:
            w = [(r, c) for r, c in L if not op[r, c]][0]
            return L, w
    raise RuntimeError("リーチの列がない")


def recount():
    """数え直し: カードを1枚ずつ開けていく書き方（上の節 game の 列ごとの並べ替えとは別の数え方）。見本の1回だけ"""
    rng = np.random.default_rng(SEED)
    g = make_cards(rng, P)
    order = rng.permutation(np.arange(1, 76))
    op = [[[(r == 2 and c == 2) for c in range(5)] for r in range(5)] for _ in range(P)]
    reach_k = bingo_k = None
    star = None
    firsts = []
    before = None
    for k, ball_ in enumerate(order, 1):
        for i in range(P):
            for r in range(5):
                for c in range(5):
                    if g[i][r][c] == ball_:
                        op[i][r][c] = True
        mx = [max(sum(op[i][r][c] for r, c in L) for L in LINES) for i in range(P)]
        if reach_k is None and max(mx) >= 4:
            reach_k = k
            star = min(i for i in range(P) if mx[i] >= 4)
        if max(mx) >= 5:
            bingo_k = k
            firsts = [i for i in range(P) if mx[i] >= 5]
            break
        before = sum(1 for i in range(P) if mx[i] >= 4)           # 球 k 個の時点でリーチの人数
    return dict(reach_call=reach_k, bingo_call=bingo_k, star=star, firsts=firsts, win=star in firsts,
                reach_by_bingo=before, order=[int(x) for x in order])


# ---- --model（絵は読み込まない） ----
if __name__ == "__main__" and "--model" in sys.argv:
    MODEL_JSON.parent.mkdir(parents=True, exist_ok=True)
    MODEL_JSON.write_text(json.dumps(build_model_json(), ensure_ascii=False, indent=1), encoding="utf-8")
    print("書いた:", MODEL_JSON)
    r = results()
    o = game0()
    print(f"{R}回  主役が最初にビンゴ {r['wins']:,}回（{r['wins'] / R:.2%}） 答え: {r['key']}  ひねり 10人 {r['tw10']:,}回 / 100人 {r['tw100']:,}回")
    print(f"  最初のリーチ 中央値 {r['rc_med']} 個目 / 最初のビンゴ 中央値 {r['bc_med']} 個目 / ビンゴまでにリーチ 中央値 {r['rbb_med']} 人")
    print(f"見本: 主役{o['star']}番カード・リーチ{o['reach_call']}個目・最初のビンゴ{o['bingo_call']}個目・先にビンゴ{o['firsts']}・主役の勝ち {o['win']}")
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

ORANGE, ORANGE_D = "#e8902c", "#b5651d"
GOLD, GOLD_D = "#f4b400", "#b07d00"
BCOL = {"B": "#4c8fd6", "I": "#d8434e", "N": "#8a93a6", "G": "#3d9a6a", "O": "#e8902c"}
STAGE_FILL = "#eaf1f6"
CARD_FILL = "#fffdf6"
MARK_FILL = "#f5a3ab"

# 記号の並び・正解は ここだけ（数の3段階なので並びは崩さない）。正解の記号は C
LABELS = [o[0] for o in OPTIONS]
CORRECT = 2
BIG_Q = ["リーチ一番乗りの人が、", "最初にビンゴする？"]

CY_INTRO, CY_FINAL = 830.0, 655.0                    # ステージの枠の上端 y
STAGE_H = 715.0

T_CHO = (0.7, 0.9, 1.1)
T_CD = (1.2, 1.8, 2.4)
T_MSG = 0.9
T_MOVE, T_GO = 2.8, 3.2
CNT = 1.4                                            # 1万回の数え上げの秒数

# 見本の1回: 球 k 個目が出る時刻（見本の頭からの秒）。12個目まで早回し → 少し間 → 22個目まで
BT_A, BT_B = 0.30, 0.20
BT_C, BT_D = 3.35, 0.14
K_REACH = game0()["reach_call"]
K_BINGO = game0()["bingo_call"]


def ball_time(k):
    return BT_A + BT_B * k if k <= K_REACH else BT_A + BT_B * K_REACH + (BT_C - BT_A - BT_B * K_REACH) + BT_D * (k - K_REACH)


def fmt_int(x):
    x = float(x)
    return str(int(x)) if abs(x - round(x)) < 1e-9 else f"{x:g}"


def _cards_text():
    r = results()
    return {
        "r1": "球は75個。1個ずつ引く。",
        "r2": "あと1マスで1列そろう。\nそれが「リーチ」。",
        "r3": "30人の中で、いちばん早く\nリーチになった人が主役。",
        "s0": "たとえば、この1回では",
        "s1": f"主役は{K_REACH}個目でリーチ。",
        "s2": f"最初のビンゴは{K_BINGO}個目。\n別の人が先にビンゴした。",
        "ans": f"正解は『{r['key']}』。",
        "a1": f"1万回のうち、\n主役が最初にビンゴしたのは\n{r['wins']:,}回。",
        "rs1": "主役が待つ球は、たった1個。\nなかなか出ない。",
        "rs2": f"最初のビンゴが出るまでに、\nリーチの人は{fmt_int(r['rbb_med'])}人に増える。（中央値）",
        "tw1": f"10人の大会なら、\n100回に{round(r['tw10'] / R * 100)}回。",
        "tw2": f"100人の大会なら、\n100回に{round(r['tw100'] / R * 100)}回。",
        "q": "リーチ一番乗りなのに、\nビンゴを逃したことはありますか？",
    }


CARD_TEXT = _cards_text()
CARD_ORDER = ["r1", "r2", "r3", "s0", "s1", "s2", "ans", "a1", "rs1", "rs2", "tw1", "tw2", "q"]


def need(s_):
    """札が読み切れる最短の秒数（「1文字0.12秒＋1秒以上」と 公開前チェックの「0.5秒＋行の文字数÷6秒」の大きいほう）"""
    n_ = len(s_.replace("\n", ""))
    return max(0.12 * n_ + 1.0, 0.5 + max(len(x) for x in s_.split("\n")) / 6.0)


def hold(key):
    return need(CARD_TEXT[key]) + 0.1


def setup():
    global T_R1, T_R2, T_R3, T_S0, T_H0, T_HC, T_REV, T_RS1, T_RS2, T_TW, T_TWB, T_Q, DURATION
    global SCENES, CARDS, SAMPLE_LEN
    T_R1 = T_GO
    T_R2 = T_R1 + max(3.0, 0.2 + hold("r1") + 0.1)
    T_R3 = T_R2 + max(3.0, 0.2 + hold("r2") + 0.1)
    T_S0 = T_R3 + max(3.0, 0.2 + hold("r3") + 0.1)
    s0_a = 0.2
    s1_a = max(ball_time(K_REACH) + 0.02, s0_a + hold("s0") + 0.05)      # 12個目の旗と同時に
    s2_a = max(ball_time(K_BINGO) + 0.1, s1_a + hold("s1") + 0.05)
    SAMPLE_LEN = s2_a + hold("s2") + 0.2
    T_H0 = T_S0 + SAMPLE_LEN
    T_HC = T_H0 + 0.3
    T_REV = T_HC + CNT + 1.0
    T_RS1 = T_REV + 0.2 + hold("ans") + 0.07 + hold("a1") + 0.1
    T_RS2 = T_RS1 + max(3.0, 0.2 + hold("rs1") + 0.1)
    T_TW = T_RS2 + max(3.0, 0.2 + hold("rs2") + 0.1 + 0.7)
    T_TWB = T_TW + max(3.0, 0.2 + hold("tw1") + 0.1)
    T_Q = T_TWB + max(3.0, 0.2 + hold("tw2") + 0.1)
    DURATION = T_Q + 0.25 + hold("q") + 0.15
    SCENES = [("冒頭（問い・三択・亀・予想して・30人のカード）", 0.0, T_GO), ("ルール① 球は75個・1個ずつ引く", T_R1, T_R2),
              ("ルール② あと1マスでリーチ", T_R2, T_R3), ("ルール③ いちばん早いリーチの人が主役", T_R3, T_S0),
              ("見本の1回", T_S0, T_H0), ("1万回の数え上げ・答え", T_H0, T_RS1),
              ("理由① 待つ球は1個", T_RS1, T_RS2), ("理由② 8人がリーチ（中央値）", T_RS2, T_TW),
              ("ひねり① 10人の大会", T_TW, T_TWB), ("ひねり② 100人の大会", T_TWB, T_Q), ("締め", T_Q, DURATION)]
    c = CARD_TEXT
    CARDS = {
        "r1": (c["r1"], T_R1 + 0.2, T_R1 + 0.2 + hold("r1")),
        "r2": (c["r2"], T_R2 + 0.2, T_R2 + 0.2 + hold("r2")),
        "r3": (c["r3"], T_R3 + 0.2, T_R3 + 0.2 + hold("r3")),
        "s0": (c["s0"], T_S0 + s0_a, T_S0 + s0_a + hold("s0")),
        "s1": (c["s1"], T_S0 + s1_a, T_S0 + s1_a + hold("s1")),
        "s2": (c["s2"], T_S0 + s2_a, T_S0 + s2_a + hold("s2")),
        "ans": (c["ans"], T_REV + 0.2, T_REV + 0.2 + hold("ans")),
        "a1": (c["a1"], T_REV + 0.27 + hold("ans"), T_REV + 0.27 + hold("ans") + hold("a1")),
        "rs1": (c["rs1"], T_RS1 + 0.2, T_RS1 + 0.2 + hold("rs1")),
        "rs2": (c["rs2"], T_RS2 + 0.2, T_RS2 + 0.2 + hold("rs2")),
        "tw1": (c["tw1"], T_TW + 0.2, T_TW + 0.2 + hold("tw1")),
        "tw2": (c["tw2"], T_TWB + 0.2, T_TWB + 0.2 + hold("tw2")),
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


def letter(n):
    return "BINGO"[(n - 1) // 15]


def ball(ctx, x, y, r, n, a=1.0, big=False):
    """ビンゴの球。r が大きいときだけ 列の文字（B〜O）も入れる"""
    if a <= 0:
        return
    col = BCOL[letter(n)]
    ctx.new_path()
    ctx.arc(x, y, r, 0, 2 * math.pi)
    ctx.set_source_rgba(*hexrgb(col, a))
    ctx.fill_preserve()
    _stroke(ctx, max(2.5, r * 0.06), INK, 0.9 * a)
    ctx.new_path()
    ctx.arc(x, y, r * 0.68, 0, 2 * math.pi)
    ctx.set_source_rgba(1, 1, 1, 0.96 * a)
    ctx.fill()
    if big:
        text(ctx, letter(n), x, y - r * 0.40, max(24, r * 0.42), col, alpha=a)
        text(ctx, str(n), x, y + r * 0.14, r * 0.72, INK, alpha=a)
    else:
        text(ctx, str(n), x, y, max(24, r * 0.95), INK, alpha=a)


def blank_ball(ctx, x, y, r, i, a=1.0):
    col = list(BCOL.values())[i % 5]
    ctx.new_path()
    ctx.arc(x, y, r, 0, 2 * math.pi)
    ctx.set_source_rgba(*hexrgb(col, a))
    ctx.fill_preserve()
    _stroke(ctx, 3, INK, 0.9 * a)
    ctx.new_path()
    ctx.arc(x, y, r * 0.42, 0, 2 * math.pi)
    ctx.set_source_rgba(1, 1, 1, 0.9 * a)
    ctx.fill()


def flag(ctx, x, y, s=1.0, a=1.0):
    """旗（(x, y) は旗ざおの根もと）"""
    ctx.new_path()
    ctx.move_to(x, y)
    ctx.line_to(x, y - 38 * s)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    _stroke(ctx, 3.6 * s, INK, 0.95 * a)
    ctx.new_path()
    ctx.move_to(x, y - 38 * s)
    ctx.line_to(x + 27 * s, y - 30 * s)
    ctx.line_to(x, y - 21 * s)
    ctx.close_path()
    ctx.set_source_rgba(*hexrgb(RED, a))
    ctx.fill_preserve()
    _stroke(ctx, 2.6 * s, INK, 0.9 * a)


def small_card(ctx, x, y, w, h, op, state=0, a=1.0):
    """ビンゴカードの小さい絵（数字なし）。op = 5×5 の開いている印。state 1=リーチ（橙の枠）2=ビンゴ（金の枠）"""
    if a <= 0:
        return
    if state == 2:
        rrect(ctx, x - 5, y - 5, w + 10, h + 10, 8)
        ctx.set_source_rgba(*hexrgb(GOLD, 0.55 * a))
        ctx.fill()
    elif state == 1:
        rrect(ctx, x - 4, y - 4, w + 8, h + 8, 8)
        ctx.set_source_rgba(*hexrgb(ORANGE, 0.75 * a))
        ctx.fill()
    rrect(ctx, x, y, w, h, 5)
    ctx.set_source_rgba(*hexrgb(CARD_FILL, a))
    ctx.fill_preserve()
    _stroke(ctx, 2.2, INK, 0.85 * a)
    hh = h * 0.2
    for c, col in enumerate(BCOL.values()):
        ctx.rectangle(x + 3 + c * (w - 6) / 5, y + 3, (w - 6) / 5, hh - 3)
        ctx.set_source_rgba(*hexrgb(col, 0.85 * a))
        ctx.fill()
    cw, ch = (w - 6) / 5, (h - hh - 5) / 5
    for r_ in range(5):
        for c_ in range(5):
            cx_, cy_ = x + 3 + c_ * cw, y + hh + 2 + r_ * ch
            if op[r_][c_]:
                ctx.rectangle(cx_ + 1, cy_ + 1, cw - 2, ch - 2)
                ctx.set_source_rgba(*hexrgb(GOLD if (r_, c_) == (2, 2) else MARK_FILL, 0.95 * a))
                ctx.fill()
            else:
                ctx.rectangle(cx_ + 1, cy_ + 1, cw - 2, ch - 2)
                ctx.set_source_rgba(*hexrgb(PENCIL, 0.16 * a))
                ctx.fill()


def card_grid(ctx, top, k, lay, a=1.0, flag_prog=0.0, lit=None, star_k=None):
    """30人のカードを 6×5 で並べる。k = 引いた球の数。flag_prog > 0 で主役の旗。lit = 光らせる番号の集合（絵の例）"""
    o = game0()
    op = opened(k)
    w, h, px, py = lay
    x0 = 540 - (5 * px + w) / 2
    flags = []
    for i in range(P):
        col_, row_ = i % 6, i // 6
        x, y = x0 + col_ * px, top + row_ * py
        if lit is not None:
            st = 1 if i in lit else 0
        else:
            st = 2 if o["bingo"][i] + 1 <= k else (1 if o["reach"][i] + 1 <= k else 0)
        small_card(ctx, x, y, w, h, op[i], st, a)
        if i == o["star"] and flag_prog > 0:
            flags.append((x + w - 12, y + 6))
    for fx, fy in flags:
        ctx.save()
        ctx.translate(fx, fy)
        s_ = 1.0 + 0.5 * (1 - ease_out(flag_prog))
        ctx.scale(s_, s_)
        flag(ctx, 0, 0, 1.0, a * clamp01(flag_prog * 3))
        ctx.restore()


def tag(ctx, x, y, s_, a, col=RED, size=26):
    """カードの上に小さく字を貼る（白い地つき）"""
    if a <= 0:
        return
    w = core.text_width(s_, size) + 18
    rrect(ctx, x - w / 2, y - size * 0.75, w, size * 1.5, 6)
    ctx.set_source_rgba(1, 1, 1, 0.94 * a)
    ctx.fill_preserve()
    _stroke(ctx, 2.2, col, 0.9 * a)
    text(ctx, s_, x, y, size, col, alpha=a)


def card_pos(i, top, lay):
    w, h, px, py = lay
    x0 = 540 - (5 * px + w) / 2
    return x0 + (i % 6) * px, top + (i // 6) * py


def big_card(ctx, cx, top, cw, nums, op, show, glow=None, pulse=0.0, a=1.0):
    """数字入りの大きなカード。show[r][c] = 0〜1（開いた印が出る度合い）。glow = 待っているマス（橙の枠が脈打つ）"""
    pad_ = 10
    wd, hh = 5 * cw + 2 * pad_, cw * 0.8
    ht = pad_ * 2 + hh + 5 * cw
    x0 = cx - wd / 2
    rrect(ctx, x0, top, wd, ht, 14)
    ctx.set_source_rgba(*hexrgb(CARD_FILL, a))
    ctx.fill_preserve()
    _stroke(ctx, 4, INK, 0.9 * a)
    for c_, (L, col) in enumerate(BCOL.items()):
        rrect(ctx, x0 + pad_ + c_ * cw + 2, top + pad_ + 2, cw - 4, hh - 4, 8)
        ctx.set_source_rgba(*hexrgb(col, 0.92 * a))
        ctx.fill()
        text(ctx, L, x0 + pad_ + (c_ + 0.5) * cw, top + pad_ + hh / 2, hh * 0.62, "#ffffff", alpha=a)
    for r_ in range(5):
        for c_ in range(5):
            xc, yc = x0 + pad_ + (c_ + 0.5) * cw, top + pad_ + hh + (r_ + 0.5) * cw
            ctx.rectangle(xc - cw / 2, yc - cw / 2, cw, cw)
            _stroke(ctx, 1.6, PENCIL, 0.45 * a)
            free = (r_, c_) == (2, 2)
            sh = show[r_][c_]
            if op[r_][c_] and sh > 0:
                ctx.new_path()
                ctx.arc(xc, yc, cw * 0.40 * (0.6 + 0.4 * ease_out(sh)), 0, 2 * math.pi)
                ctx.set_source_rgba(*hexrgb(GOLD if free else MARK_FILL, 0.92 * a * sh))
                ctx.fill_preserve()
                _stroke(ctx, 3, RED if not free else GOLD_D, 0.85 * a * sh)
            if free:
                text(ctx, "FREE", xc, yc, max(26, cw * 0.28), INK, alpha=a)
            else:
                text(ctx, str(nums[r_][c_]), xc, yc, cw * 0.48, INK, alpha=a)
    if glow is not None and pulse > 0:
        gr, gc = glow
        xc, yc = x0 + pad_ + (gc + 0.5) * cw, top + pad_ + hh + (gr + 0.5) * cw
        pl = 0.55 + 0.45 * math.sin(pulse * 7.0)
        rrect(ctx, xc - cw / 2 + 2, yc - cw / 2 + 2, cw - 4, cw - 4, 10)
        ctx.set_source_rgba(*hexrgb(ORANGE, 0.30 * pl * a))
        ctx.fill_preserve()
        _stroke(ctx, 7, ORANGE, (0.55 + 0.45 * pl) * a)
    return x0, top, wd, ht


def card_cell_xy(cx, top, cw, r_, c_):
    pad_, hh = 10, cw * 0.8
    return cx - (5 * cw + 2 * pad_) / 2 + pad_ + (c_ + 0.5) * cw, top + pad_ + hh + (r_ + 0.5) * cw


def star_card_state(u, t_abs):
    """主役のカード（見本の1回・球12個の時点）の、開いた印の出る度合い（球の順に ぽん ぽん と）"""
    o = game0()
    st = o["star"]
    op = opened(K_REACH)[st]
    cells = sorted([(int(o["pos"][o["cards"][st][r][c]]), r, c) for r in range(5) for c in range(5)
                    if op[r][c] and (r, c) != (2, 2)])
    show = [[0.0] * 5 for _ in range(5)]
    show[2][2] = ease_out(clamp01((u - 0.1) / 0.3))
    for rank, (_, r, c) in enumerate(cells):
        show[r][c] = clamp01((u - 0.25 - 0.13 * rank) / 0.25)
    return op, show, len(cells)


def line_mark(ctx, cx, top, cw, line, prog, a=1.0):
    """リーチの列を赤ペンで囲む"""
    rs = {r for r, _ in line}
    cs = {c for _, c in line}
    mx = sum(card_cell_xy(cx, top, cw, r, c)[0] for r, c in line) / 5
    my = sum(card_cell_xy(cx, top, cw, r, c)[1] for r, c in line) / 5
    if len(rs) == 1:
        note.pen_circle(ctx, mx, my, 2.85 * cw, 0.64 * cw, RED, seed=14, width=6, progress=prog, alpha=a)
    elif len(cs) == 1:
        note.pen_circle(ctx, mx, my, 0.64 * cw, 2.85 * cw, RED, seed=15, width=6, progress=prog, alpha=a)
    else:
        (x1, y1), (x2, y2) = card_cell_xy(cx, top, cw, *line[0]), card_cell_xy(cx, top, cw, *line[-1])
        note.pen_line(ctx, x1 - 0.5 * (x2 - x1) / 4, y1 - 0.5 * (y2 - y1) / 4, x2 + 0.5 * (x2 - x1) / 4, y2 + 0.5 * (y2 - y1) / 4,
                      RED, seed=16, width=9, progress=prog, alpha=0.8 * a)


# ---------- 各場面の中身（ステージの中） ----------
LAY_INTRO = (126, 66, 150, 74)
LAY_BIG = (132, 98, 152, 108)
LAY_MID = (132, 98, 152, 110)


def content_intro(ctx, cy, t, a):
    """冒頭: 30人のカード。球が次々出て、印がついていく（見本の1回そのまま）。12個目で主役に旗"""
    ctx.push_group()
    k = sum(1 for j in range(1, K_REACH + 1) if 0.12 + 0.18 * j <= t)
    fp = clamp01((t - (0.12 + 0.18 * K_REACH) - 0.05) / 0.5)
    card_grid(ctx, cy + 22, k, LAY_INTRO, flag_prog=fp)
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def drum(ctx, cx, cy, r, t):
    # 台
    for sg in (-1, 1):
        ctx.move_to(cx + sg * r * 0.55, cy + r * 0.8)
        ctx.line_to(cx + sg * r * 0.9, cy + r * 1.3)
        _stroke(ctx, 9, INK, 0.9)
    ctx.new_path()
    ctx.arc(cx, cy, r, 0, 2 * math.pi)
    ctx.set_source_rgba(1, 1, 1, 0.55)
    ctx.fill_preserve()
    _stroke(ctx, 6, INK, 0.9)
    ang = t * 0.9
    for j in range(6):                                           # かごの線（回る）
        a_ = ang + j * math.pi / 3
        ctx.move_to(cx + math.cos(a_) * r * 0.1, cy + math.sin(a_) * r * 0.1)
        ctx.line_to(cx + math.cos(a_) * r, cy + math.sin(a_) * r)
        _stroke(ctx, 3, PENCIL, 0.55)
    for j in range(13):                                          # 中の球
        a_ = j * 2 * math.pi / 13 + t * (0.7 + 0.12 * (j % 3))
        rr = r * (0.36 + 0.22 * ((j * 7) % 5) / 4) + 8 * math.sin(t * 3 + j)
        blank_ball(ctx, cx + math.cos(a_) * rr, cy + math.sin(a_) * rr * 0.9, 27, j)
    ctx.new_path()                                               # 取っ手
    hx, hy = cx + r + 34, cy
    ctx.move_to(cx + r, cy)
    ctx.line_to(hx, hy)
    _stroke(ctx, 9, INK, 0.9)
    ctx.new_path()
    ctx.arc(hx + 8 * math.cos(ang * 2), hy + 8 * math.sin(ang * 2) + 34, 16, 0, 2 * math.pi)
    ctx.set_source_rgba(*hexrgb(RED, 0.95))
    ctx.fill_preserve()
    _stroke(ctx, 3, INK, 0.9)
    ctx.move_to(hx, hy)                                           # 出口
    ctx.line_to(cx, cy + r + 46)
    _stroke(ctx, 1, INK, 0.0)
    rrect(ctx, cx - 38, cy + r - 6, 76, 62, 10)
    ctx.set_source_rgba(*hexrgb("#c8d2de"))
    ctx.fill_preserve()
    _stroke(ctx, 5, INK, 0.9)


def content_r1(ctx, cy, t, a):
    """ルール①: 抽選器から球が1個出る（見本の1回の 最初の球）"""
    ctx.push_group()
    u = t - T_R1
    drum(ctx, 540, cy + 250, 190, t)
    n0 = int(game0()["order"][0])
    p = clamp01((u - 0.9) / 0.9)
    if p > 0:
        by = lerp(cy + 330, cy + 590, p * p)
        bounce = abs(math.sin(clamp01((u - 1.8) / 0.5) * math.pi)) * 14 * (1 - clamp01((u - 1.8) / 0.5))
        ball(ctx, 540, by - bounce, 62, n0, a=ease_out(clamp01((u - 0.9) / 0.2)), big=True)
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def content_r2(ctx, cy, t, a):
    """ルール②: カードの1列で4マスが開いて、あと1マス = リーチ"""
    ctx.push_group()
    u = t - T_R2
    o = game0()
    L, wc = star_line()
    op, show, n_cells = star_card_state(u, t)
    cw, top, cx = 92.0, cy + 32, 480.0
    big_card(ctx, cx, top, cw, o["cards"][o["star"]].tolist(), op, show, glow=wc, pulse=max(0.0, u - 2.3))
    t_line = 0.3 + 0.13 * n_cells + 0.4
    line_mark(ctx, cx, top, cw, L, ease_out(clamp01((u - t_line) / 0.5)))
    text(ctx, "リーチ", 880, cy + 150, 66, RED, alpha=ease_out(clamp01((u - t_line - 0.4) / 0.3)))
    text(ctx, "あと1マス", 880, cy + 232, 40, ORANGE_D, alpha=ease_out(clamp01((u - 2.2) / 0.3)))
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def content_r3(ctx, cy, t, a):
    """ルール③: 30枚のカード。球が出て、いちばん早くリーチになったカードに旗"""
    ctx.push_group()
    u = t - T_R3
    k = sum(1 for j in range(1, K_REACH + 1) if 0.25 + 0.13 * j <= u)
    t_fl = 0.25 + 0.13 * K_REACH + 0.1
    fp = clamp01((u - t_fl) / 0.5)
    card_grid(ctx, cy + 70, k, LAY_MID, flag_prog=fp)
    o = game0()
    if fp >= 1:
        x, y = card_pos(o["star"], cy + 70, LAY_MID)
        note.pen_circle(ctx, x + LAY_MID[0] / 2, y + LAY_MID[1] / 2, LAY_MID[0] * 0.78, LAY_MID[1] * 0.85, RED, seed=22, width=6,
                        progress=ease_out(clamp01((u - t_fl - 0.5) / 0.5)))
        tag(ctx, x + LAY_MID[0] / 2, y + LAY_MID[1] * 0.62, "主役", ease_out(clamp01((u - t_fl - 0.5) / 0.4)))
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def content_r4(ctx, cy, t, a):
    """ルール④: 主役のカードと、ほかの29枚"""
    ctx.push_group()
    u = t - T_R4
    o = game0()
    op = opened(K_REACH)
    g = ease_out(clamp01((u - 0.1) / 0.4))
    sx, sy, sw, sh = 85.0, cy + 175, 290.0, 320.0
    small_card(ctx, sx, sy, sw, sh, op[o["star"]], 1, g)
    flag(ctx, sx + sw - 24, sy + 14, 1.6, g)
    text(ctx, "主役", sx + sw / 2, sy - 50, 56, RED, alpha=g)
    lay = (96, 84, 108, 98)
    others = [i for i in range(P) if i != o["star"]]
    for j, i in enumerate(others):
        gx = ease_out(clamp01((u - 0.4 - 0.03 * j) / 0.3))
        x, y = 455 + (j % 5) * lay[2], cy + 60 + (j // 5) * lay[3]
        small_card(ctx, x, y, lay[0], lay[1], op[i], 0, gx)
    text(ctx, "ほかの29人", 722, cy + 22, 38, INK, alpha=ease_out(clamp01((u - 0.6) / 0.3)))
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def draw_strip(ctx, cy, k, u):
    """引いた球の列（新しい球ほど右・大きい）と 何個目か"""
    o = game0()
    order = [int(x) for x in o["order"]]
    ctx.save()
    for m in range(0, 7):                                         # m=0 が いちばん新しい
        kk = k - m
        if kk < 1:
            break
        if m == 0:
            age = u - ball_time(kk)
            sc = 1 + 0.25 * (1 - ease_out(age / 0.12))
            ball(ctx, 620, cy + 50, 42 * sc, order[kk - 1])
        else:
            ball(ctx, 620 - 42 - 27 - 8 - 62 * (m - 1), cy + 50, 27, order[kk - 1], a=1.0 - 0.09 * m)
    ctx.restore()
    if k > 0:
        text(ctx, f"{k}個目", 850, cy + 30, 42, INK)


def content_sample(ctx, cy, t, a):
    """見本の1回（1万回の最初の1回）: 球を早回しで引く。リーチの人のカードが光り、最初のビンゴが出る"""
    ctx.push_group()
    u = t - T_S0
    o = game0()
    k = sum(1 for j in range(1, K_BINGO + 1) if ball_time(j) <= u)
    fp = clamp01((u - ball_time(K_REACH) - 0.02) / 0.4)
    card_grid(ctx, cy + 105, k, LAY_BIG, flag_prog=fp)
    draw_strip(ctx, cy, k, u)
    w_, h_ = LAY_BIG[0], LAY_BIG[1]
    if fp > 0:                                                    # 主役の札
        x, y = card_pos(o["star"], cy + 105, LAY_BIG)
        tag(ctx, x + w_ / 2, y + h_ * 0.62, "主役", fp)
        text(ctx, "橙の枠 ＝ リーチ", 540, cy + 658, 28, ORANGE_D, alpha=fp)
    if k >= K_BINGO:                                              # ビンゴした人を赤ペンで囲む
        pg = ease_out(clamp01((u - ball_time(K_BINGO) - 0.05) / 0.4))
        for i in o["firsts"]:
            x, y = card_pos(i, cy + 105, LAY_BIG)
            note.pen_circle(ctx, x + w_ / 2, y + h_ / 2, w_ * 0.74, h_ * 0.86, RED, seed=71, width=6, progress=pg)
            tag(ctx, x + w_ / 2, y + h_ * 0.62, "ビンゴ", pg)
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


DOT_COLS, DOT_ROWS, DOT_CELL = 125, 80, 6
_DOT = {}


def dots_surface(n):
    """1万回の大会を 1回 = 1マスで並べる。主役が最初にビンゴした回だけ赤"""
    r = results()
    if "base" not in _DOT:
        _DOT["bg"] = bgra(STAGE_FILL)
        _DOT["win"] = bgra(RED)
        _DOT["lose"] = bgra("#c3cedd")
    flat = np.empty((R, 4), np.uint8)
    flat[:] = _DOT["bg"]
    if n > 0:
        flat[:n] = np.where(r["d"]["win"][:n, None], np.array(_DOT["win"], np.uint8), np.array(_DOT["lose"], np.uint8))
    return grid_image(flat.reshape(DOT_ROWS, DOT_COLS, 4), cell=DOT_CELL, gap_color=STAGE_FILL, gap=1)


def content_count(ctx, cy, t, a):
    """1万回の数え上げ（主役が最初にビンゴした回が赤）・答え"""
    ctx.push_group()
    r = results()
    p = ease(clamp01((t - T_HC) / CNT))
    n = int(p * R)
    surf, keep = dots_surface(n)
    ctx.set_source_surface(surf, 540 - DOT_COLS * DOT_CELL / 2, cy + 52)
    ctx.paint()
    text(ctx, "1万回の大会", 300, cy + 22, 36, INK)
    if t < T_REV - 0.2:
        text(ctx, f"{n:,}回目", 840, cy + 22, 34, PENCIL, bold=False)
    v = int(r["cum"][n - 1]) if n > 0 else 0
    text(ctx, "主役が最初にビンゴ", 330, cy + 570, 36, INK)
    text(ctx, f"{v:,}回", 760, cy + 570, 64, RED)
    if t >= T_REV:
        note.pen_circle(ctx, 760, cy + 570, 125, 46, RED, seed=61, width=7, progress=ease_out(clamp01((t - T_REV) / 0.5)))
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)
    _DOT["keep"] = keep


def content_rs1(ctx, cy, t, a):
    """理由①: リーチのカードと、待っている球が1個"""
    ctx.push_group()
    u = t - T_RS1
    o = game0()
    L, wc = star_line()
    op = opened(K_REACH)[o["star"]]
    show = [[1.0 if op[r][c] else 0.0 for c in range(5)] for r in range(5)]
    cw, top, cx = 92.0, cy + 32, 400.0
    big_card(ctx, cx, top, cw, o["cards"][o["star"]].tolist(), op, show, glow=wc, pulse=u)
    line_mark(ctx, cx, top, cw, L, 1.0)
    n_wait = int(o["cards"][o["star"]][wc[0]][wc[1]])
    bp = ease_out(clamp01((u - 0.6) / 0.4))
    text(ctx, "待つ球", 850, cy + 190, 42, ORANGE_D, alpha=bp)
    ball(ctx, 850, cy + 330, 78 * (0.7 + 0.3 * bp), n_wait, a=bp, big=True)
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


LIT_8 = None


def lit_set(m):
    """絵の例: 光らせるカード（主役を含めて m 枚）"""
    rng = np.random.default_rng(7)
    o = game0()
    rest = [i for i in range(P) if i != o["star"]]
    pick = [int(x) for x in rng.permutation(rest)[:max(0, m - 1)]]
    return [o["star"]] + pick


def content_rs2(ctx, cy, t, a):
    """理由②: 最初のビンゴまでに、リーチになった人が中央値で8人（絵は例）"""
    ctx.push_group()
    u = t - T_RS2
    r = results()
    m = int(round(r["rbb_med"]))
    order = lit_set(m)
    k_ = sum(1 for j in range(m) if 0.5 + 0.18 * j <= u)
    lit = set(order[:k_])
    card_grid(ctx, cy + 95, K_REACH, LAY_MID, flag_prog=0.0, lit=lit)
    text(ctx, "中央値 ＝ 1万回の ちょうど真ん中の値", 405, cy + 36, 34, INK, alpha=ease_out(clamp01((u - 0.3) / 0.4)))
    text(ctx, "絵は例", 860, cy + 82, 24, PENCIL, bold=False, alpha=ease_out(clamp01((u - 0.5) / 0.4)))
    text(ctx, f"{m}人", 860, cy + 30, 72, RED, alpha=ease_out(clamp01((u - 0.5 - 0.18 * m) / 0.3)))
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


TW_X0, TW_BAR_X, TW_K = 70.0, 330.0, 17.0


def tiny_cards(ctx, x, y, n, a):
    cols = {10: 5, 30: 10, 100: 20}[n]
    for i in range(n):
        xx, yy = x + (i % cols) * 12, y + (i // cols) * 12
        rrect(ctx, xx, yy, 9, 10, 2)
        ctx.set_source_rgba(*hexrgb(RED if i == 0 else "#7a8aa3", 0.95 * a))
        ctx.fill()


def content_tw(ctx, cy, t, a):
    """ひねり: 人数だけ変える（10人・30人・100人）。同じものさし = 100回のうち、主役が最初にビンゴした回"""
    ctx.push_group()
    r = results()
    vals = {10: r["tw10"] / R * 100, 30: r["wins"] / R * 100, 100: r["tw100"] / R * 100}
    text(ctx, "人数だけ変えて、1万回ずつ", 540, cy + 40, 40, INK)
    rows = ((10, cy + 110, T_TW + 0.2, ORANGE, ORANGE_D, "10人"), (30, cy + 280, T_TW + 0.6, "#9aa6ba", PENCIL, "30人（今回）"),
            (100, cy + 450, T_TWB + 0.2, "#8fbbe8", "#2a5a85", "100人"))
    for n, ry, ts, col, dcol, lab in rows:
        g = ease_out(clamp01((t - ts) / 0.4))
        if g <= 0:
            continue
        text(ctx, lab, TW_X0, ry - 6, 38, dcol, align="left", alpha=g)
        tiny_cards(ctx, TW_X0, ry + 32, n, g)
        ln = vals[n] * TW_K * ease_out(clamp01((t - ts - 0.3) / 0.8))
        rrect(ctx, TW_BAR_X, ry + 18, max(ln, 1), 62, 8)
        ctx.set_source_rgba(*hexrgb(col, 0.95 * g))
        ctx.fill_preserve()
        _stroke(ctx, 3.2, INK, 0.9 * g)
        text(ctx, f"100回に{round(vals[n])}回", TW_BAR_X + 16, ry + 49, 32, INK, align="left",
             alpha=ease_out(clamp01((t - ts - 0.9) / 0.3)))
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def content_q(ctx, cy, t, a):
    """締め: 主役のカード。待っているマスが脈打つ"""
    ctx.push_group()
    u = t - T_Q
    o = game0()
    L, wc = star_line()
    op = opened(K_REACH)[o["star"]]
    show = [[1.0 if op[r][c] else 0.0 for c in range(5)] for r in range(5)]
    cw, top, cx = 92.0, cy + 32, 440.0
    big_card(ctx, cx, top, cw, o["cards"][o["star"]].tolist(), op, show, glow=wc, pulse=t)
    line_mark(ctx, cx, top, cw, L, 1.0)
    text(ctx, "？", 820, cy + 280 + 6 * math.sin(t * 4), 130, RED, alpha=ease_out(clamp01((u - 0.2) / 0.3)))
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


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
                       (content_sample, T_S0, T_H0), (content_count, T_H0, T_RS1),
                       (content_rs1, T_RS1, T_RS2), (content_rs2, T_RS2, T_TW), (content_tw, T_TW, T_Q), (content_q, T_Q, DURATION + 1)):
        ca = win_alpha(t, s0, s1)
        if ca > 0:
            fn(ctx, cy, t, ca)
    d_ = 0.55 * (1 - ss(0.0, 0.9, t))                                # 冒頭: 暗い会場に明かりがつく
    if d_ > 0:
        ctx.set_source_rgba(0.08, 0.07, 0.16, d_)
        ctx.paint()
    ctx.restore()
    rrect(ctx, 60, cy - 35, 960, STAGE_H, 24)
    _stroke(ctx, 3, PENCIL, 0.6)


def bottom_card(ctx, t, key, size=40, color="yellow", fg=INK, y=1385.0, x=565.0):
    s_, ta, tb = CARDS[key]
    al = win(t, ta, tb, 0.25, 0.25)
    if al > 0:
        note.sticky(ctx, s_, x, y, size, color, fg=fg, a=al, tilt=-0.015)


# ---------- 絵: 冒頭・上のブロック ----------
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
    """この回だけの冒頭。上: 小さい付せん・問い2行（同じ大きさ）・三択（横1列）。その下に30人のカード（0秒目から動く）。亀と予想して"""
    T_CHO = T_CHO
    T_MSG = T_MSG
    T_CD = T_CD
    T_MOVE = T_MOVE
    T_GO = T_GO

    def _intro(self, ctx, t, a):
        sz = min(big_size(840.0), 108.0)
        pop0 = ease_out(t / 0.4)
        note.sticky(ctx, "30人のビンゴ大会", 565, 430, 34, "blue", a=a * pop0, tilt=-0.02)
        ys = (535, 632)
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
            y = 742
            note.pen_circle(ctx, x0 + 27, y, 27, 27, INK, seed=i + 7, width=4, alpha=a * show)
            text(ctx, "ABC"[i], x0 + 27, y, 36, INK, alpha=a * show)
            note.hand_text(ctx, v, x0 + 62, y, vs, INK, seed=21 + i, alpha=a * show)
        if t >= self.T_MSG:                                              # 亀「1万回の大会で確かめる →」
            a2 = ease_out((t - self.T_MSG) / 0.3) * a
            ctx.push_group()
            blink = 1.0 if 0.5 < (t - self.T_MSG) % 2.2 < 0.6 else 0.0
            turtle(ctx, 190, 1392, 0.36, blink=blink)
            ctx.pop_group_to_source()
            ctx.paint_with_alpha(a2)
            note.hand_text(ctx, "1万回の大会で\n確かめる →".split("\n")[0], 345, 1318, 42, INK, seed=61, alpha=a2)
            note.hand_text(ctx, "確かめる →", 345, 1372, 42, INK, seed=62, alpha=a2)
        if t >= self.T_CD[0]:                                           # 予想して！と 3・2・1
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
        for k_, y_ in enumerate((420, 490)):
            text(ctx, BIG_Q[k_], 540, y_, sz, INK, alpha=m)
        w2 = core.text_width(BIG_Q[-1], sz)
        note.pen_line(ctx, 540 - w2 / 2 - 6, 524, 540 + w2 / 2 + 6, 521, RED, seed=5, width=6, alpha=m)
        rev = clamp01((t - reveal_t) / 0.5) if reveal_t is not None else 0.0
        y = 580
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
            bottom_card(ctx, t, key, 40)
        elif key == "a1":
            bottom_card(ctx, t, key, 40, y=1360.0)
        else:
            bottom_card(ctx, t, key, 40, color="pink" if key == "tw2" else "yellow", fg=INK)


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
    for j in range(1, K_REACH + 1, 2):                                   # 冒頭: 球が出る音
        mx.add(0.12 + 0.18 * j, blip(520 + 20 * j, 0.05), 0.22)
    mx.add(T_R1 + 0.9, thump(), 0.4)                                    # 球が出る
    mx.add(T_R1 + 1.9, bell(659.3, 0.8), 0.3)
    mx.add(T_R2 + 0.4, blip(660, 0.08), 0.3)
    mx.add(T_R2 + 2.3, bell(784.0, 0.8), 0.35)                          # リーチ
    mx.add(T_R3 + 0.6, blip(600, 0.06), 0.3)
    mx.add(T_R3 + 0.25 + 0.13 * K_REACH + 0.1, bell(698.5, 0.8), 0.35)  # 旗
    mx.add(T_S0 + 0.1, bell(784.0, 0.6), 0.25)
    for j in range(1, K_BINGO + 1):
        if j % 2 == 0 or j in (K_REACH, K_BINGO):
            mx.add(T_S0 + ball_time(j), blip(520 + 12 * j, 0.05), 0.25)
    mx.add(T_S0 + ball_time(K_REACH), bell(784.0, 0.8), 0.35)
    mx.add(T_S0 + ball_time(K_BINGO), bell(1046.5, 1.0), 0.45)
    mx.add(T_H0 - 0.5, riser(0.8), 0.4)                                  # 1万回
    beat(mx, T_HC, T_HC + CNT, bpm=132, vol=0.5, accel=True)
    mx.add(T_HC + CNT, thump(), 0.5)
    mx.add(T_REV, bell(523.3, 1.4), 0.5)
    mx.add(T_REV + 0.3, bell(784.0, 1.4), 0.45)
    mx.add(CARDS["a1"][1] + 0.1, bell(698.5, 0.8), 0.3)
    mx.add(T_RS1 + 0.6, bell(698.5, 0.8), 0.35)
    mx.add(T_RS2 + 0.5, blip(700, 0.08), 0.3)
    mx.add(T_TW, riser(0.6), 0.35)                                       # ひねり
    mx.add(T_TW + 1.5, thump(), 0.4)
    mx.add(T_TWB + 0.3, bell(659.3, 0.8), 0.35)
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
    d = r["d"]
    o = game0()
    rc = recount()
    mj = load_model_json()
    mm = mj["main"]
    checks = []
    # (1) 条件・モデルとの照合
    checks.append(("回数 = 1万", float(len(d["win"])), float(R), 0.0))
    checks.append(("大会の人数 = 30", float(P), 30.0, 0.0))
    checks.append(("主役が最初にビンゴ = out/models_1128/bingo.json（2,183回）", float(r["wins"]), float(mm["win"]), 0.0))
    checks.append(("最初のリーチの球 中央値 = bingo.json（10）", r["rc_med"], float(mm["reach_call_median"]), 0.0))
    checks.append(("最初のビンゴの球 中央値 = bingo.json（21）", r["bc_med"], float(mm["bingo_call_median"]), 0.0))
    checks.append(("ビンゴまでにリーチの人数 中央値 = bingo.json（8）", r["rbb_med"], float(mm["reach_by_bingo_median"]), 0.0))
    checks.append(("ひねり 10人 = bingo.json（3,184回）", float(r["tw10"]), float(mj["twist"]["10"]), 0.0))
    checks.append(("ひねり 100人 = bingo.json（1,492回）", float(r["tw100"]), float(mj["twist"]["100"]), 0.0))
    checks.append(("札の数字 2,183 が結果と同じ", float(f"{r['wins']:,}回" in CARD_TEXT["a1"]), 1.0, 0.0))
    checks.append(("札の数字（10人・100人）が ひねりの結果の四捨五入と同じ", float(
        f"100回に{round(mj['twist']['10'] / R * 100)}回" in CARD_TEXT["tw1"] and f"100回に{round(mj['twist']['100'] / R * 100)}回" in CARD_TEXT["tw2"]), 1.0, 0.0))
    checks.append(("札の8人（中央値）が bingo.json の中央値と同じ", float(f"リーチの人は{fmt_int(mm['reach_by_bingo_median'])}人に増える。（中央値）" in CARD_TEXT["rs2"]), 1.0, 0.0))
    checks.append(("定義: 主役 = 同時なら番号の若い人（1万回すべて）", float(bool(d["tie"].all())), 1.0, 0.0))
    # 主役の定義の道具: 同時なら若い番号
    checks.append(("定義の道具: 同時リーチ [3,2,2,5] → 主役は番号1（若いほう）", float(int(np.flatnonzero(np.array([3, 2, 2, 5]) == 2)[0]) == 1), 1.0, 0.0))
    checks.append(("リーチと同じ球でビンゴにはならない（最初のビンゴ > 最初のリーチ・1万回すべて）", float(bool(d["later"].all())), 1.0, 0.0))
    checks.append(("リーチの球 ≦ ビンゴの球（1万回すべて・球は75個まで）", float(bool((d["rc"] <= d["bc"]).all() and (d["bc"] <= 75).all())), 1.0, 0.0))
    # カードが75個式（列ごとの範囲・重なりなし）
    ok = True
    for c in range(5):
        col = o["cards"][:, :, c]
        ok &= bool(((col >= 15 * c + 1) & (col <= 15 * c + 15)).all())
    ok &= all(len(set(o["cards"][i].flatten().tolist())) == 25 for i in range(P))
    checks.append(("カード: 列ごとに 1〜15・16〜30…の範囲・1枚の中で重ならない（見本の30枚）", float(ok), 1.0, 0.0))
    checks.append(("球: 1〜75 が1回ずつ", float(sorted(o["order"].tolist()) == list(range(1, 76))), 1.0, 0.0))
    # 種を変えた別の1000回で 割合が外れ値でない
    sub = [(_play(P, s, 2000)["win"].sum() / 2000) for s in (200, 201)]
    checks.append(("別の種の2000回でも 割合は 0.2〜0.23（外れ値でない）", float(all(0.19 <= x <= 0.24 for x in sub)), 1.0, 0.0))
    # (2) 答え
    key = answer_by_rule(r["wins"] / R)
    checks.append(("規則の答え = 10回に2回", float(key == "10回に2回"), 1.0, 0.0))
    checks.append(("画面の正解の記号が、規則の答えの位置と同じ", float(LABELS.index(key)), float(INTRO.correct), 0.0))
    checks.append(("正解の記号が C（3番目）", float(INTRO.correct), 2.0, 0.0))
    checks.append(("記号の並び: 10回に8回・10回に5回・10回に2回（数の3段階）", float(LABELS == ["10回に8回", "10回に5回", "10回に2回"]), 1.0, 0.0))
    checks.append(("答えの札は 中立（正解は『10回に2回』。）", float(CARD_TEXT["ans"] == "正解は『10回に2回』。"), 1.0, 0.0))
    for fr, k_ in ((0.20, "10回に2回"), (0.34, "10回に2回"), (0.36, "10回に5回"), (0.9, "10回に8回")):
        checks.append((f"規則の道具: 割合 {fr} → {k_}", float(answer_by_rule(fr) == k_), 1.0, 0.0))
    # 定義を変えても答えは同じ（Fable の試算: 同時の扱いを変えても 10回に2回がいちばん近い）
    checks.append(("割合が 0.2〜0.25（どの数え方でも 10回に2回がいちばん近い幅）", float(0.2 <= r["wins"] / R <= 0.25), 1.0, 0.0))
    # (3) 見本は1万回の最初の1回そのもの
    checks.append(("見本: 主役は12番カード・リーチ12個目・最初のビンゴ22個目・先にビンゴは2番カード・主役の勝ちではない（bingo.json の sample）",
                   float((o["star"], o["reach_call"], o["bingo_call"], o["firsts"], o["win"]) ==
                         (mm["sample"]["star"], mm["sample"]["reach_call"], mm["sample"]["bingo_call"], mm["sample"]["firsts"], mm["sample"]["win"])
                         == (12, 12, 22, [2], False)), 1.0, 0.0))
    checks.append(("見本: 球の順が bingo.json の sample と同じ", float(o["order"].tolist() == mm["sample"]["order"]), 1.0, 0.0))
    checks.append(("見本: 数え直し（カードを1枚ずつ開ける）= リーチ・ビンゴ・主役・同時ビンゴ・勝ち負け・球の順",
                   float((rc["reach_call"], rc["bingo_call"], rc["star"], rc["firsts"], rc["win"], rc["order"]) ==
                         (o["reach_call"], o["bingo_call"], o["star"], o["firsts"], o["win"], o["order"].tolist())), 1.0, 0.0))
    checks.append(("見本: 最初のビンゴまでにリーチの人数 数え直し = モデル", float(rc["reach_by_bingo"]), float(o["reach_by_bingo"]), 0.0))
    checks.append(("見本: 1万回の最初の1回の当たり（数え上げの先頭）= 見本の勝ち負け", float(bool(d["win"][0]) == o["win"]), 1.0, 0.0))
    checks.append(("見本の札 12個目・22個目が 数え直しと同じ", float(f"主役は{rc['reach_call']}個目でリーチ" in CARD_TEXT["s1"] and f"最初のビンゴは{rc['bingo_call']}個目" in CARD_TEXT["s2"]), 1.0, 0.0))
    L, wc = star_line()
    checks.append(("主役のカード: リーチの列は4マス開き・待つマスは1つ", float(sum(bool(opened(K_REACH)[o["star"]][r_][c_]) for r_, c_ in L) == 4 and wc in L), 1.0, 0.0))
    # (4) 答えの前にネタバレの数字が札に出ない
    pre = [CARD_TEXT[k_] for k_ in CARD_ORDER[:CARD_ORDER.index("ans")]] + BIG_Q + ["30人のビンゴ大会"]
    bad = [s_ for s_ in pre if any(w_ in s_ for w_ in ("中央値", "21個", "10個目", "8人", "2,183", "2183", "32回", "15回", "21%", "22%"))]
    checks.append(("答えの前の札・問いに ネタバレ（中央値・21個目・10個目・8人・2,183・ひねりの数字）が出ない", float(len(bad) == 0), 1.0, 0.0))
    checks.append(("分母: 割合の札にだけ付く（「1万回のうち」「100回に」）。数だけの札（8人・12個目）には付けない",
                   float("1万回のうち" in CARD_TEXT["a1"] and "100回に" in CARD_TEXT["tw1"] and "100回に" in CARD_TEXT["tw2"]
                         and "のうち" not in CARD_TEXT["rs2"] and "のうち" not in CARD_TEXT["s1"] and "100回に" not in CARD_TEXT["rs2"]), 1.0, 0.0))
    # (5) 問い（2行）が収まる
    s2 = min(big_size(840.0), 108.0)
    checks.append(("問い2行: 文字は24px以上・2行は同じ大きさ", float(s2 >= 24), 1.0, 0.0))
    checks.append(("問い2行: いちばん長い行が 840px 以内", float(max(core.text_width(l, s2) for l in BIG_Q) <= 840.5), 1.0, 0.0))
    checks.append(("問い2行: 横幅いっぱい近く（いちばん長い行 700px 以上）", float(max(core.text_width(l, s2) for l in BIG_Q) >= 700), 1.0, 0.0))
    checks.append(("問い2行: 1行目の上端が iPhone で隠れる y=370 より下", float(535 - s2 / 2 >= 370), 1.0, 0.0))
    checks.append(("問いの文: 「リーチ一番乗りの人が、／最初にビンゴする？」", float(BIG_Q == ["リーチ一番乗りの人が、", "最初にビンゴする？"]), 1.0, 0.0))
    # (6) 札の読める長さ・場面の長さ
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
    checks.append(("長さ 50〜58.9秒（目安 50〜55・lint は60秒未満）", float(50.0 <= DURATION <= 58.9), 1.0, 0.0))
    checks.append(("見本の球は 時刻順・間隔 0.1秒以上", float(all(ball_time(j + 1) - ball_time(j) >= 0.1 for j in range(1, K_BINGO))), 1.0, 0.0))
    # (7) 冒頭の動き
    cf = change_fraction(0.0, 1.0)
    checks.append(("冒頭 0〜1秒で 画面の15%以上が動く", float(cf >= 0.15), 1.0, 0.0))
    check_answers(checks)
    print(f"  冒頭 0〜1秒の変化: {cf:.1%}（0〜0.3秒 {change_fraction(0.0, 0.3):.1%}）")


def lint():
    """mp4 は書かずに、全コマの文字を記録して 公開前チェックと同じ点検（位置・大きさ・読み切れる長さ・0秒目の動き・長さ・冒頭の音）をする"""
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
    o = game0()
    print(f"長さ {DURATION:.1f}秒  ルール {T_R1:.1f}/{T_R2:.1f}/{T_R3:.1f}  見本 {T_S0:.1f}-{T_H0:.1f}  1万回 {T_H0:.1f}  答え {T_REV:.1f}  理由 {T_RS1:.1f}/{T_RS2:.1f}  ひねり {T_TW:.1f}/{T_TWB:.1f}  締め {T_Q:.1f}")
    print("  場面の長さ: " + "  ".join(f"{nm} {b - a:.1f}秒" for nm, a, b in SCENES))
    print(f"  主役が最初にビンゴ: {r['wins']:,}回/1万回  答え: {r['key']}  中央値 リーチ{r['rc_med']:g}個目・ビンゴ{r['bc_med']:g}個目・リーチの人数{r['rbb_med']:g}人  ひねり 10人{r['tw10']:,}回 100人{r['tw100']:,}回")
    print(f"  見本: 主役{o['star']}番カード リーチ{o['reach_call']}個目・最初のビンゴ{o['bingo_call']}個目（{o['firsts']}番カード）・主役の勝ち {o['win']}")
    print(f"  問い2行の文字 {min(big_size(840.0), 108.0):.0f}px  最長行 {max(core.text_width(l, min(big_size(840.0), 108.0)) for l in BIG_Q):.0f}px")
    print("  選択肢:", " / ".join(f"{'ABC'[i]}:{v}" for i, v in enumerate(LABELS)), "正解:", "ABC"[INTRO.correct])


def stills_all():
    from PIL import Image
    ts = [0.0, 0.4, 1.0, 2.2,
          T_R1 + 1.0, T_R1 + 2.4, T_R2 + 2.8, T_R3 + 3.0,
          T_S0 + 0.8, T_S0 + ball_time(K_REACH) + 0.5, T_S0 + ball_time(K_BINGO) + 0.6,
          T_HC + 0.8, T_HC + CNT + 0.3, T_REV + 1.2, T_REV + 4.2,
          T_RS1 + 2.0, T_RS2 + 3.2, T_TW + 2.6, T_TWB + 2.6, T_Q + 2.0]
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

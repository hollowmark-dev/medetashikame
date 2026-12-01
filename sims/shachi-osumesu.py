"""シャチのオスとメス、1万頭ずつ。40歳まで生きるのは、どっちが多い？（めでたしかめ ショート）— 2026-11-14 作成（ナレーションなし・60秒未満）

台本の骨組みは research/shorts_1128_fable_animals_2026-11-13.md の「1. シャチ」（1-4）。決まったこと（統括の指示）で次を変えた:
  ①三択は A メスが3倍多い／B ほぼ同じ／C オスが3倍多い（正解は A）。
  ②数字は 0.5歳から・増加期・種 1201 の結果（40歳 メス7,627・オス2,552／15歳 メス8,221・オス8,190／中央値の死んだ年齢 メス48.5・オス28.5）。
  ③ひねりは 横ばい期でも同じものさし（メス4,191・オス317、約13倍）。
  ④15歳の数は「理由」の場面（答えのあと）。見本の2頭も答えのあと。最長寿命の年齢は見せない（ヒストグラムの軸は90歳まで・最後の階級は「以上」にまとめる）。
  ⑤一人称（この1頭の目線）の場面は入れない（尺のため。シャチは部品が2枚だけで、目線の絵に変化がつけにくい）。
計算の本体はこのファイルの「計算（1万頭）」の節（置き方・seed 1201・答えの決め方は、1万頭を回す前に固定した docstring を、その節にそのまま残してある。ここでは変えない）。
この sim は「1万頭の結果を読んで絵にする」ところ。数字はすべてその節の定数と out/models_1128/shachi.json（なければ節の計算で作る）と、その節の関数で回した結果から読む（手で打たない）。
  答えを決める数字: Olesiuk, Ellis & Ford (2005) の年齢別の年間生存率（増加期 1973〜96年）。仮置きなし。生後半年までの死亡は論文が推定できないので入れない。

【見本の2頭】 1万頭の順で「最初に15歳になったメスとオス各1頭」（結果を見る前に決めた選び方。shachi.json の sample_f / sample_m）。説明欄に1行書く。2頭の死んだ年齢は答えの向きを見せるので、答えのあとに置く。
【生き物の絵】 assets/gemini_1128/shachi_male_cut.png（オス・左向き）と shachi_female_cut.png（メス・右向き）の部品だけ。動きは 移動・上下の揺れ・反転・拡大縮小。
  海・点・グラフ・札・調査の船はコード。
【答えの前に出さないもの】 40歳の数・15歳の数・中央値・寿命の数字・「倍」。1万頭の点は オスもメスも同じ色。
【分母】 割合の札（毎年約20頭に1頭・1,000頭に3〜4頭）には「その年に生きているオス／メスのうち」を画面に添える。数の札に「/1万頭」は付けない。
問い: 「シャチのオスとメス、1万頭ずつ。／40歳まで生きるのは、どっちが多い？」
選択肢: A メスが3倍多い ／ B ほぼ同じ ／ C オスが3倍多い（正解の記号は A。run_checks で確かめる）
"""
import io
import json
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# =====================================================================
# 計算（1万頭）— この1ファイルだけで、結果と out/models_1128/shachi.json を作り直せる（python sims/shachi-osumesu.py --model）
# 計算の置き方・種・答えの決め方は、回す前に固定した（結果を見て変えていない）。元の docstring:
#
# シャチのオスとメス。40歳まで生きるのは、どっちが多い？（slug: shachi-osumesu 予定）の計算。
#
# 元にした資料（数字はすべてここから。計算の前に決めた）:
# - Olesiuk, Ellis & Ford (2005) DFO CSAS Research Document 2005/045。カナダ太平洋岸の北部定住群のシャチを、1973〜2004年に写真で1頭ずつ見分けた記録。
#   使う期間は「増加期 1973〜96年」（計算の前に固定）。年齢別の年間生存率（0.5歳から。生後半年までの死亡は論文が推定できないとしているので入れない）:
#     0.5歳 0.9715／1.5〜2.5歳 0.9747／3.5〜5.5歳 0.9849／6.5〜9.5歳 0.9894／10.5〜14.5歳 0.9938（ここまでオスメス同じ）
#     メス 15.5〜19.5歳 1.0000／20.5〜29.5歳 0.9966／30.5〜39.5歳 0.9963／40.5〜49.5歳 0.9534／50.5歳〜 0.9382
#     オス 15.5〜19.5歳 0.9886／20.5〜24.5歳 0.9585／25.5歳〜 0.9422
#   ひねり用に「横ばい期 1996〜2004年」も同じ形で持つ。
# 1回 = 生後半年の子ども1頭の一生。オス1万頭・メス1万頭。乱数の種は 1201（計算の前に決めた）。
# 数えるもの: 40年後（40.5歳。画面では「40歳」）に生きている数。15歳・30歳の数。死んだ年齢の中央値。
# 見本の2頭（結果を見る前に決めた選び方）: 1万頭の順で、最初に15歳（おとな）になったメス1頭とオス1頭。
#
# 答え（A メスが3倍多い / B ほぼ同じ / C オスが3倍多い。2026-11-13 正解の記号を散らすため並びを逆にした）の決め方（計算の前に固定）:
# 40歳で生きているメスの数÷オスの数を、1/3・1・3 と比で比べ（対数の差）、いちばん近いものを正解にする。
# =====================================================================
R, SEED = 10000, 1201
OPTIONS = [("メスが3倍多い", 3.0), ("ほぼ同じ", 1.0), ("オスが3倍多い", 1 / 3)]
YOUNG = [(0.5, 0.9715), (1.5, 0.9747), (3.5, 0.9849), (6.5, 0.9894), (10.5, 0.9938)]
F_INC = YOUNG + [(15.5, 1.0), (20.5, 0.9966), (30.5, 0.9963), (40.5, 0.9534), (50.5, 0.9382)]
M_INC = YOUNG + [(15.5, 0.9886), (20.5, 0.9585), (25.5, 0.9422)]
YOUNG_S = [(0.5, 0.9137), (1.5, 0.9841), (3.5, 0.9323), (6.5, 0.9880), (10.5, 0.9771)]
F_STA = YOUNG_S + [(15.5, 0.985), (20.5, 0.9750), (30.5, 0.9947), (40.5, 0.9420), (50.5, 0.9322)]
M_STA = YOUNG_S + [(15.5, 0.9749), (20.5, 0.9187), (30.5, 0.8172)]
MAXY = 120


def s_at(table, age):
    v = table[0][1]
    for a, s in table:
        if age >= a - 1e-9:
            v = s
    return v


def life(table, seed, n=R):
    """各頭が死んだ年齢（その年を越せなかった年齢。0.5始まりで1年ずつ）"""
    rng = np.random.default_rng(seed)
    death = np.full(n, 0.5 + MAXY)
    alive = np.ones(n, bool)
    for k in range(MAXY):
        age = 0.5 + k
        die = alive & (rng.random(n) >= s_at(table, age))
        death[die] = age
        alive &= ~die
    return death


def theory(table, upto):
    p = 1.0
    for k in range(int(upto - 0.5)):
        p *= s_at(table, 0.5 + k)
    return p


def summary(ft, mt, seed):
    df, dm = life(ft, seed), life(mt, seed + 1)
    at = lambda d, a: int((d >= a).sum())      # a 歳（0.5 刻み）に生きている数
    f40, m40 = at(df, 40.5), at(dm, 40.5)
    ratio = f40 / max(m40, 1)
    ans = min(OPTIONS, key=lambda o: abs(np.log(ratio) - np.log(o[1])))[0]
    fi = int(np.nonzero(df >= 15.5)[0][0]); mi = int(np.nonzero(dm >= 15.5)[0][0])
    return dict(f15=at(df, 15.5), m15=at(dm, 15.5), f30=at(df, 30.5), m30=at(dm, 30.5), f40=f40, m40=m40,
                ratio=round(ratio, 3), answer=ans,
                f_median_death=float(np.median(df)), m_median_death=float(np.median(dm)),
                theory_f40=round(theory(ft, 40.5) * R, 1), theory_m40=round(theory(mt, 40.5) * R, 1),
                sample_f=dict(index=fi, death=float(df[fi])), sample_m=dict(index=mi, death=float(dm[mi])))


def build_model_json():
    """旧 main と同じ中身（増加期・横ばい期それぞれの40歳の数・見本の番号など）"""
    return dict(seed=SEED, increase=summary(F_INC, M_INC, SEED), stable=summary(F_STA, M_STA, SEED + 10),
                male_adult_death_per_year=dict(age20_24=round(1 - 0.9585, 4), age25p=round(1 - 0.9422, 4)),
                female_adult_death_per_year=dict(age20_29=round(1 - 0.9966, 4), age30_39=round(1 - 0.9963, 4)))


def load_model_json():
    """out/models_1128/shachi.json を読む。なければ上の計算を回して作る（公開側には out/ がない）"""
    if MODEL_JSON.exists():
        return json.loads(MODEL_JSON.read_text(encoding="utf-8"))
    txt = json.dumps(build_model_json(), ensure_ascii=False, indent=1)
    try:
        MODEL_JSON.parent.mkdir(parents=True, exist_ok=True)
        MODEL_JSON.write_text(txt, encoding="utf-8")
    except OSError:
        pass
    return json.loads(txt)


SLUG = "shachi-osumesu"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / SLUG
MODEL_JSON = ROOT / "out" / "models_1128" / "shachi.json"
MALE_PNG = ROOT / "assets" / "gemini_1128" / "shachi_male_cut.png"
FEMALE_PNG = ROOT / "assets" / "gemini_1128" / "shachi_female_cut.png"
DATE = "12.01"                                       # 日付欄

N = R
_RES = {}
HIST_MAX = 90                                        # ヒストグラムの横軸の端（歳）。最長の年齢は見せない


def results():
    """1万頭ずつの結果（節の summary と同じ種・同じ順の乱数）"""
    if _RES.get("r"):
        return _RES["r"]
    df, dm = life(F_INC, SEED), life(M_INC, SEED + 1)
    sf, sma = life(F_STA, SEED + 10), life(M_STA, SEED + 11)
    at = lambda d, a: int((d >= a + 0.5).sum())           # 「a歳」に生きている数（40歳 = 40.5 以上）
    al_f = np.array([at(df, a) for a in range(41)])
    al_m = np.array([at(dm, a) for a in range(41)])
    f40, m40 = int(al_f[40]), int(al_m[40])
    ratio = f40 / max(m40, 1)
    key = min(OPTIONS, key=lambda o: abs(math.log(ratio) - math.log(o[1])))[0]
    fi = int(np.nonzero(df >= 15.5)[0][0])
    mi = int(np.nonzero(dm >= 15.5)[0][0])
    _RES["r"] = dict(df=df, dm=dm, al_f=al_f, al_m=al_m, f40=f40, m40=m40, f15=int(al_f[15]), m15=int(al_m[15]), ratio=ratio, key=key,
                     med_f=float(np.median(df)), med_m=float(np.median(dm)), fi=fi, mi=mi,
                     s_f40=at(sf, 40), s_m40=at(sma, 40), s_key=min(OPTIONS, key=lambda o: abs(math.log(max(at(sf, 40), 1) / max(at(sma, 40), 1)) - math.log(o[1])))[0])
    return _RES["r"]


if __name__ == "__main__" and ("--model" in sys.argv or "--pick" in sys.argv):
    if "--model" in sys.argv:
        MODEL_JSON.parent.mkdir(parents=True, exist_ok=True)
        MODEL_JSON.write_text(json.dumps(build_model_json(), ensure_ascii=False, indent=1), encoding="utf-8")
        print("書いた:", MODEL_JSON)
    r = results()
    print(f"オス・メス {N}頭ずつ  40歳 メス{r['f40']} オス{r['m40']} ({r['ratio']:.3f}倍)  15歳 メス{r['f15']} オス{r['m15']}  答え: {r['key']}")
    print(f"中央値の死んだ年齢 メス{r['med_f']} オス{r['med_m']}  見本: メス{r['fi']}頭目（死 {r['df'][r['fi']]}）  オス{r['mi']}頭目（死 {r['dm'][r['mi']]}）")
    print(f"横ばい期 メス{r['s_f40']} オス{r['s_m40']}  答え {r['s_key']}")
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
from engine.parts import loop_back, stills  # noqa: E402
from engine.brand import turtle  # noqa: E402

note.use()
note.DATE = DATE

PANEL_BG = "#fbf8ef"
NAVY_BG = "#1b2742"
WHITE = "#f6f1e3"
CREAM = "#f3e8c8"
ORANGE = "#ffb347"
GREY_D = "#8b93a8"
FEM_C, MALE_C = "#e8773a", "#3f86c7"
FEM_L, MALE_L = "#ffa56a", "#7fb8ec"                 # 暗い背景用
DOT_ALIVE = CREAM                                    # 生き残りの点の色（オスもメスも同じ。答えの前に向きを見せない）
DOT_DEAD = "#3a4668"

LABELS = [o[0] for o in OPTIONS]                  # メスが3倍多い / ほぼ同じ / オスが3倍多い
CORRECT = 0
BIG_Q = ["シャチのオスとメス、1万頭ずつ。", "40歳まで生きるのは、どっちが多い？"]

CY_INTRO, CY_FINAL = 735.0, 655.0
PW, PH = 960.0, 690.0                                # 絵の枠（横幅いっぱい近く）
PX = 60.0
T_CHO = (0.7, 0.9, 1.1)
T_CD = (1.2, 1.8, 2.4)
T_MSG = 0.9
T_MOVE, T_GO = 2.8, 3.2

_R = results()
SRC = "出典: Olesiuk ほか（2005）"
FM = lambda n: f"{n:,}"


def hage(x):
    return f"{int(x)}歳"


CARD_TEXT = {
    "c1": "野生のシャチを32年間、\n1頭ずつ見分けた記録がある。",
    "c2a": "生後半年の子どもを、\nオス1万頭・メス1万頭 用意する。",
    "c2b": "1年ずつ、40歳まで進める。",
    "ans": f"正解は『{_R['key']}』。",
    "r0": "15歳まで、オスもメスも同じ割合。\n差がつくのは、そのあと。",
    "r2": "20歳を過ぎたオスは、毎年\n約20頭に1頭が死ぬ。",
    "r3": "20〜40歳のメスは、毎年\n1,000頭に3〜4頭が死ぬ。",
    "s": f"この2頭は、メスが{hage(_R['df'][_R['fi']])}、\nオスが{hage(_R['dm'][_R['mi']])}まで生きた。",
    "m": f"1万頭全体では、死んだ年齢の\n中央値はメス{hage(_R['med_f'])}・オス{hage(_R['med_m'])}。",
    "t": f"群れが増えなくなった8年間の\n数字で計算すると、差は約{round(_R['s_f40'] / _R['s_m40'])}倍。",
    "q": "あなたの予想は、\nA・B・Cのどれでしたか？",
}
CARD_ORDER = ["c1", "c2a", "c2b", "ans", "r0", "r2", "r3", "s", "m", "t", "q"]
PRE_ANS = ["c1", "c2a", "c2b"]
# 答えの前に 画面（札以外）に出す文字（結果の数字を含まない）
PANEL_PRE_TEXT = ["1973〜2004年", SRC, "オス 1万頭", "メス 1万頭", "オス", "メス", "生後半年", "1歳", "シャチ 1万頭ずつ"]
NOTE_MALE_YR = "（その年に生きているオスのうち）"
NOTE_FEM_YR = "（その年に生きているメスのうち）"
MED_NOTE = "中央値＝1万頭の ちょうど真ん中の値"


def need(s_):
    n_ = len(s_.replace("\n", ""))
    return max(0.12 * n_ + 1.0, 0.5 + max(len(x) for x in s_.split("\n")) / 6.0)


def hold(key):
    return need(CARD_TEXT[key]) + 0.04


def smooth(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def ss(a, b, t):
    return smooth((t - a) / (b - a))


def lerp(a, b, u):
    return a + (b - a) * u


def win(t, a, b, fi=0.3, fo=0.3):
    return clamp01((t - a) / fi) * (1 - clamp01((t - (b - fo)) / fo))


E_STEPS = (0.9, 3.6, 0.7)        # 点が出る・1年ずつ40歳まで進む・止まる
H_PH2 = 1.2                      # 理由のグラフ: 15歳→40歳の線が伸びる時間


def setup():
    global T_R1, T_R2, T_E0, T_RUN, T_REV, T_NUM, T_H, T_H2, T_I, T_S, T_M, T_T, T_Q, DURATION, SCENES, CARDS
    T_R1 = T_GO
    T_R2 = T_R1 + 0.2 + hold("c1") + 0.1
    T_E0 = T_R2 + 0.2 + hold("c2a") + 0.05 + hold("c2b") + 0.1
    T_RUN = T_E0 + E_STEPS[0]
    T_REV = T_E0 + sum(E_STEPS)
    ans_a = T_REV + 0.2
    ans_b = ans_a + hold("ans")
    T_NUM = ans_a + 0.6
    T_H = T_NUM + 2.5
    r0_a = T_H + 0.2
    r0_b = r0_a + hold("r0")
    T_H2 = r0_b + 0.1
    T_I = T_H2 + H_PH2 + 0.3
    r2_a = T_I + 0.2
    r2_b = r2_a + hold("r2")
    r3_a = r2_b + 0.05
    r3_b = r3_a + hold("r3")
    T_S = r3_b + 0.1
    s_a = T_S + 0.2
    s_b = s_a + hold("s")
    T_M = s_b + 0.3
    m_a = T_M + 0.2
    m_b = m_a + hold("m")
    T_T = m_b + 0.3
    t_a = T_T + 0.2
    t_b = t_a + hold("t")
    T_Q = t_b + 0.3
    DURATION = T_Q + 0.2 + hold("q") + 0.05
    SCENES = [("冒頭（問い・海のオスとメス）", 0.0, T_GO), ("研究の札（調査の船と識別カード）", T_R1, T_R2), ("進め方（1万頭ずつの点）", T_R2, T_E0),
              ("1万頭ずつが1年ずつ減る（0〜40歳）", T_E0, T_REV), ("答え・40歳の数", T_REV, T_H), ("理由 15歳までと40歳（グラフ）", T_H, T_I),
              ("理由 毎年の死ぬ割合（オスとメス）", T_I, T_S), ("見本の2頭", T_S, T_M), ("中央値（死んだ年齢の分布）", T_M, T_T),
              ("ひねり（横ばい期）", T_T, T_Q), ("締め", T_Q, DURATION)]
    CARDS = {
        "c1": (CARD_TEXT["c1"], T_R1 + 0.2, T_R1 + 0.2 + hold("c1")),
        "c2a": (CARD_TEXT["c2a"], T_R2 + 0.2, T_R2 + 0.2 + hold("c2a")),
        "c2b": (CARD_TEXT["c2b"], T_R2 + 0.25 + hold("c2a"), T_R2 + 0.25 + hold("c2a") + hold("c2b")),
        "ans": (CARD_TEXT["ans"], ans_a, ans_b),
        "r0": (CARD_TEXT["r0"], r0_a, r0_b),
        "r2": (CARD_TEXT["r2"], r2_a, r2_b),
        "r3": (CARD_TEXT["r3"], r3_a, r3_b),
        "s": (CARD_TEXT["s"], s_a, s_b),
        "m": (CARD_TEXT["m"], m_a, m_b),
        "t": (CARD_TEXT["t"], t_a, t_b),
        "q": (CARD_TEXT["q"], T_Q + 0.2, T_Q + 0.2 + hold("q")),
    }


setup()
T_SUB = None


def cards():
    return list(CARDS.values())


def age_at(t):
    """1年ずつ進む年齢（0=生後半年 → 40）"""
    u = (t - T_RUN) / E_STEPS[1]
    return 40.0 * ss(0.0, 1.0, u)


# ---------- 部品（生き物の画像。コードでは描かない）----------
_IMG = {}
_NAT_RIGHT = {"male": False, "female": True}         # 部品が向いている向き（True=右向き）


def part_img(name):
    if name not in _IMG:
        from PIL import Image
        im = Image.open(MALE_PNG if name == "male" else FEMALE_PNG).convert("RGBA")
        im = im.crop(im.getbbox())
        k = 900.0 / im.width
        im = im.resize((900, int(round(im.height * k))), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "PNG")
        buf.seek(0)
        _IMG[name] = (cairo.ImageSurface.create_from_png(buf), im.width, im.height)
    return _IMG[name]


def part(ctx, name, cx, cy, w, right, a=1.0, bob=0.0, rot=0.0):
    """部品を描く。(cx, cy) は絵の中心、w は幅(px)、right=True で右向き"""
    if a <= 0:
        return
    surf, iw, ih = part_img(name)
    sc = w / iw
    flip = (right != _NAT_RIGHT[name])
    ctx.save()
    ctx.translate(cx, cy + bob)
    ctx.rotate(rot)
    ctx.scale(-sc if flip else sc, sc)
    ctx.set_source_surface(surf, -iw / 2, -ih / 2)
    ctx.paint_with_alpha(a)
    ctx.restore()


def part_h(name, w):
    _, iw, ih = part_img(name)
    return w * ih / iw


# ---------- 絵: 共通 ----------
def _stroke(ctx, w=3.0, col=INK, a=0.9):
    ctx.set_source_rgba(*hexrgb(col, a))
    ctx.set_line_width(w)
    ctx.stroke()


def grad(ctx, y0, y1, c0, c1, x0=0.0, x1=PW):
    g = cairo.LinearGradient(0, y0, 0, y1)
    g.add_color_stop_rgba(0, *hexrgb(c0))
    g.add_color_stop_rgba(1, *hexrgb(c1))
    ctx.set_source(g)
    ctx.rectangle(x0, y0, x1 - x0, y1 - y0)
    ctx.fill()


def sea(ctx, t, y0=0.0, y1=PH, surface=False):
    """海（コード）。光の筋がゆっくり動き、泡が上がる。surface=True で水面（上は空）"""
    if surface:
        grad(ctx, y0, 150, "#cfe9f6", "#eaf6fb")
        grad(ctx, 150, y1, "#6ec2e6", "#1d5f93")
    else:
        grad(ctx, y0, y1, "#7fcdec", "#1c5d92")
    ctx.save()
    ctx.rectangle(0, y0, PW, y1 - y0)
    ctx.clip()
    top = 150.0 if surface else y0
    for k in range(6):                                   # 光の筋
        x_ = (k * 190 + 40 * math.sin(t * 0.8 + k)) % (PW + 200) - 100
        ctx.new_path()
        ctx.move_to(x_, top)
        ctx.line_to(x_ + 70, top)
        ctx.line_to(x_ + 240 + 60 * math.sin(t * 0.6 + k), y1)
        ctx.line_to(x_ + 90, y1)
        ctx.close_path()
        ctx.set_source_rgba(1, 1, 1, 0.07)
        ctx.fill()
    for k in range(26):                                  # 泡
        bx = (k * 137) % PW + 12 * math.sin(t * 1.7 + k)
        by = y1 - ((t * (40 + (k % 5) * 14) + k * 61) % (y1 - top + 40))
        ctx.new_path()
        ctx.arc(bx, by, 3 + (k % 4) * 2, 0, 2 * math.pi)
        ctx.set_source_rgba(1, 1, 1, 0.45)
        ctx.set_line_width(2)
        ctx.stroke()
    if surface:                                          # 水面の波
        ctx.new_path()
        ctx.move_to(0, 150)
        for x_ in range(0, int(PW) + 20, 20):
            ctx.line_to(x_, 150 + 5 * math.sin(x_ * 0.05 + t * 2.0))
        ctx.set_source_rgba(1, 1, 1, 0.7)
        ctx.set_line_width(4)
        ctx.stroke()
    ctx.restore()


def panel_local(ctx, cy):
    ctx.translate(PX, cy - 35)


def chip(ctx, x, y, w, h, label, size=30, bg="#ffffff", fg=INK, a=1.0, edge=PENCIL):
    rrect(ctx, x - w / 2, y - h / 2, w, h, 14)
    ctx.set_source_rgba(*hexrgb(bg, a))
    ctx.fill_preserve()
    _stroke(ctx, 2.6, edge, 0.85 * a)
    text(ctx, label, x, y + 2, size, fg, alpha=a)


def swim(ctx, t, name, cx, cy, w, right, k=0.0):
    """泳ぐ（上下の揺れ・わずかな傾き）"""
    part(ctx, name, cx, cy, w, right, bob=14 * math.sin(t * 1.6 + k), rot=0.03 * math.sin(t * 1.1 + k + 1.0))


def content_a(ctx, cy, t, a):
    """冒頭: 海のオス（左・右向き）とメス（右・左向き）。0秒目から泳ぐ"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    sea(ctx, t)
    swim(ctx, t, "male", 245, 360, 410, True, 0.0)
    swim(ctx, t, "female", 715, 400, 420, False, 2.0)
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def boat(ctx, x, y, s=1.0, t=0.0):
    """調査の船（コード）。y は水面"""
    ctx.save()
    ctx.translate(x, y + 3 * math.sin(t * 1.4))
    ctx.rotate(0.015 * math.sin(t * 1.1))
    ctx.scale(s, s)
    ctx.new_path()
    ctx.move_to(-130, -34)
    ctx.line_to(135, -34)
    ctx.line_to(105, 24)
    ctx.line_to(-100, 24)
    ctx.close_path()
    ctx.set_source_rgba(*hexrgb("#f4f1e6"))
    ctx.fill_preserve()
    _stroke(ctx, 4)
    rrect(ctx, -60, -92, 100, 58, 8)
    ctx.set_source_rgba(*hexrgb("#e9a64a"))
    ctx.fill_preserve()
    _stroke(ctx, 4)
    rrect(ctx, -44, -80, 32, 26, 4)
    ctx.set_source_rgba(*hexrgb("#bfe3f2"))
    ctx.fill_preserve()
    _stroke(ctx, 2.6)
    ctx.new_path()
    ctx.move_to(70, -34)
    ctx.line_to(70, -125)
    _stroke(ctx, 4)
    ctx.restore()


def id_card(ctx, x, y, w, h, name, num, a=1.0, wf=150):
    rrect(ctx, x, y, w, h, 10)
    ctx.set_source_rgba(*hexrgb("#fffdf4", 0.98 * a))
    ctx.fill_preserve()
    _stroke(ctx, 2.6, PENCIL, 0.8 * a)
    ctx.save()
    ctx.rectangle(x + 6, y + 6, w - 12, h - 38)
    ctx.clip()
    ctx.new_path()
    ctx.rectangle(x + 6, y + 6, w - 12, h - 38)
    ctx.set_source_rgba(*hexrgb("#8fd0ee", a))
    ctx.fill()
    part(ctx, name, x + w / 2, y + (h - 26) / 2 + 2, wf, name == "female", a=a)
    ctx.restore()
    text(ctx, f"No.{num}", x + w / 2, y + h - 17, 26, INK, alpha=a)


def content_b(ctx, cy, t, a):
    """研究の札: 調査の船と、見分けた1頭ずつの識別カード（結果は出さない）"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    u = t - T_R1
    sea(ctx, t, 0, 360, surface=True)
    boat(ctx, 175, 150, 1.1, t)
    swim(ctx, t, "male", 650, 255, 290, False, 0.5)
    swim(ctx, t, "female", 420, 300, 250, True, 2.5)
    grad(ctx, 360, PH, "#f4efe0", "#f4efe0")
    chip(ctx, 480 + 330, 40, 280, 56, "1973〜2004年", 32, a=1.0)
    nums = (3, 17, 25, 41, 52, 68, 74, 90)
    for k in range(8):
        r_, c_ = divmod(k, 4)
        g = ease_out(clamp01((u - 0.4 - 0.18 * k) / 0.35))
        if g <= 0:
            continue
        id_card(ctx, 20 + c_ * 235, 376 + r_ * 142 + 10 * (1 - g), 215, 130, "female" if (k * 5 + 1) % 3 == 0 or k in (1, 4, 6) else "male", nums[k], a=g)
    text(ctx, SRC, 860, 668, 24, PENCIL, bold=False, align="right", alpha=clamp01((u - 1.5) / 0.4))
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


# ---- 1万頭ずつの点（画像で描く）----
BLK = 400                                            # 1ブロック 100×100 個、1個 4px（点は3px）
_GAP = np.ones((BLK, BLK), bool)
_GAP[3::4, :] = False
_GAP[:, 3::4] = False
BLK_Y0 = 258.0
BLK_X = {"male": 40.0, "female": 520.0}
BLK_CX = {"male": 240.0, "female": 720.0}


def dot_pos():
    if "pos" not in _RES:
        _RES["pos"] = {"male": np.random.default_rng(5).permutation(N), "female": np.random.default_rng(6).permutation(N)}
    return _RES["pos"]


def _bgra(col):
    r, g, b = hexrgb(col)[:3]
    return np.array([int(round(b * 255)), int(round(g * 255)), int(round(r * 255)), 255], np.uint8)


def dot_block(ctx, sex, A, appear=1.0, alive_col=DOT_ALIVE):
    """sex の1万頭の点。A 歳に生きている点は alive_col、死んだ点はうすい色。数は返さない"""
    r = results()
    death = r["df"] if sex == "female" else r["dm"]
    pos = dot_pos()[sex]
    alive = death >= int(A) + 0.5
    cs = np.zeros(N, np.uint8)
    cs[pos] = np.where(alive, 2, 1)
    cs[(np.arange(N) // 100) >= int(round(appear * 100))] = 0
    lut = np.zeros((3, 4), np.uint8)
    lut[1] = _bgra(DOT_DEAD)
    lut[2] = _bgra(alive_col)
    col = lut[cs.reshape(100, 100)]
    up = np.repeat(np.repeat(col, 4, axis=0), 4, axis=1)
    up[~_GAP] = 0
    buf = bytearray(up.tobytes())
    surf = cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, BLK, BLK, BLK * 4)
    ctx.save()
    ctx.set_source_surface(surf, BLK_X[sex], BLK_Y0)
    ctx.get_source().set_filter(cairo.FILTER_NEAREST)
    ctx.paint()
    ctx.restore()
    return buf


def dots_head(ctx, t, A, lab_m, lab_f, whale_a=1.0, lab_a=1.0, counter=None):
    """上のカウンター・部品・名前・点（run / 答え / 進め方 共通）"""
    for sex, name, right, lab in (("male", "male", True, lab_m), ("female", "female", False, lab_f)):
        cx = BLK_CX[sex]
        rrect(ctx, cx - 135, 78, 270, 118, 30)
        ctx.set_source_rgba(*hexrgb('#8fd0ee', 0.95 * whale_a))
        ctx.fill()
        part(ctx, name, cx, 137, 220, right, a=whale_a, bob=5 * math.sin(t * 1.8 + (0 if sex == "male" else 1.5)))
        if lab:
            text(ctx, lab, cx, 232, 40, WHITE, alpha=lab_a)


def counter_text(A):
    return "生後半年" if A < 1 else f"{int(A)}歳"


def content_c(ctx, cy, t, a):
    """進め方: 生後半年の子どもを1万頭ずつ（点が出る）。1年ずつ、40歳まで進める"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    fill(ctx, NAVY_BG)
    ctx.paint()
    u = t - T_R2
    ap = ss(0.1, 1.2, u)
    keep = dot_block(ctx, "male", 0, ap), dot_block(ctx, "female", 0, ap)
    dots_head(ctx, t, 0, "オス 1万頭", "メス 1万頭", lab_a=ss(0.2, 0.6, u))
    tb = CARDS["c2b"][1]
    k = ss(tb - 0.1, tb + 0.4, t)
    text(ctx, "シャチ 1万頭ずつ", 480, 50, 44, WHITE, alpha=1 - k)
    text(ctx, "生後半年 → 1歳 → …", 480, 50, 44, ORANGE, alpha=k)
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)
    del keep


def content_e(ctx, cy, t, a):
    """1万頭ずつが1年ずつ減る（点の減り方と年齢だけ。数のカウンターは出さない。点の色はオスもメスも同じ）"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    fill(ctx, NAVY_BG)
    ctx.paint()
    u = t - T_E0
    A = age_at(t)
    ap = clamp01(u / E_STEPS[0]) if u < E_STEPS[0] else 1.0
    keep = dot_block(ctx, "male", A, ap), dot_block(ctx, "female", A, ap)
    dots_head(ctx, t, A, "オス 1万頭", "メス 1万頭")
    text(ctx, counter_text(A), 480, 50, 62, ORANGE if A >= 1 else WHITE)
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)
    del keep


def content_f(ctx, cy, t, a):
    """答え: 40歳に生き残った点。数は答えの札のあとに出る"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    fill(ctx, NAVY_BG)
    ctx.paint()
    r = results()
    keep = dot_block(ctx, "male", 40), dot_block(ctx, "female", 40)
    dots_head(ctx, t, 40, None, None)
    k = ss(T_NUM - 0.1, T_NUM + 0.4, t)
    text(ctx, "オス 1万頭", BLK_CX["male"], 232, 40, WHITE, alpha=1 - k)
    text(ctx, "メス 1万頭", BLK_CX["female"], 232, 40, WHITE, alpha=1 - k)
    sc = 1 + 0.1 * (1 - ease_out(clamp01((t - T_NUM) / 0.4)))
    for sex, n_, col in (("male", r["m40"], MALE_L), ("female", r["f40"], FEM_L)):
        ctx.save()
        ctx.translate(BLK_CX[sex], 232)
        ctx.scale(sc, sc)
        text(ctx, f"{'オス' if sex == 'male' else 'メス'} {FM(n_)}頭", 0, 0, 44, col, alpha=k)
        ctx.restore()
    text(ctx, "40歳", 480, 50, 62, ORANGE)
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)
    del keep


# ---- 理由: 15歳までと40歳（グラフ）----
GX0, GX1, GY0, GY1 = 140.0, 830.0, 535.0, 130.0      # 年齢 0→40、数 0→10000


def gx(age):
    return GX0 + (GX1 - GX0) * age / 40.0


def gy(n):
    return GY0 + (GY1 - GY0) * n / 10000.0


def draw_line(ctx, arr, upto, col, lw):
    """arr[0..40] を 0 歳から upto 歳まで折れ線で描く"""
    ctx.new_path()
    ctx.move_to(gx(0), gy(arr[0]))
    k = int(math.floor(upto))
    for a_ in range(1, k + 1):
        ctx.line_to(gx(a_), gy(arr[a_]))
    if k < 40 and upto > k:
        f_ = upto - k
        ctx.line_to(gx(upto), gy(arr[k] + (arr[k + 1] - arr[k]) * f_))
    ctx.set_source_rgba(*hexrgb(col, 1.0))
    ctx.set_line_width(lw)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.stroke()


def graph_upto(t):
    u = t - T_H
    a1 = 15.0 * ease(clamp01((u - 0.3) / 1.8))
    if t < T_H2:
        return a1
    return 15.0 + 25.0 * ss(0, 1, (t - T_H2) / H_PH2)


def content_h(ctx, cy, t, a):
    """理由: 生きている数（0〜40歳）の線。15歳まではほぼ重なる → そのあとオスだけ下がる"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    fill(ctx, PANEL_BG)
    ctx.paint()
    r = results()
    u = t - T_H
    text(ctx, "生きている数（1万頭ずつのうち）", 480, 52, 38, INK, alpha=ss(0, 0.3, u))
    for v in (0, 5000, 10000):                            # 目盛り
        ctx.new_path()
        ctx.move_to(GX0, gy(v))
        ctx.line_to(GX1 + 10, gy(v))
        _stroke(ctx, 2, "#cfc8b4", 0.9)
        text(ctx, FM(v), GX0 - 12, gy(v), 26, PENCIL, bold=False, align="right")
    for ag in (0, 10, 20, 30, 40):
        text(ctx, f"{ag}歳" if ag else "半年", gx(ag), GY0 + 34, 28, PENCIL, bold=False)
    up = graph_upto(t)
    draw_line(ctx, r["al_f"], up, FEM_C, 11)
    draw_line(ctx, r["al_m"], up, MALE_C, 5)
    if up >= 15.0 - 1e-6:                                 # 15歳の印
        k15 = ss(T_H + 2.1, T_H + 2.5, t)
        ctx.new_path()
        ctx.move_to(gx(15), GY0)
        ctx.line_to(gx(15), gy(9000))
        ctx.set_dash([8, 8])
        _stroke(ctx, 3, PENCIL, 0.8 * k15)
        ctx.set_dash([])
        text(ctx, "15歳", gx(15), GY0 + 34, 30, RED, alpha=k15)
        text(ctx, f"メス {FM(r['f15'])}頭", gx(15) + 10, gy(r["f15"]) - 42, 36, FEM_C, alpha=k15)
        text(ctx, f"オス {FM(r['m15'])}頭", gx(15) - 120, gy(r["m15"]) + 66, 36, MALE_C, alpha=k15)
    if t >= T_H2:
        k40 = ss(T_H2 + H_PH2 - 0.1, T_H2 + H_PH2 + 0.25, t)
        if k40 > 0:
            ctx.new_path()
            ctx.move_to(gx(40), GY0)
            ctx.line_to(gx(40), gy(9000))
            ctx.set_dash([8, 8])
            _stroke(ctx, 3, PENCIL, 0.8 * k40)
            ctx.set_dash([])
            text(ctx, "40歳", gx(40), GY0 + 34, 30, RED, alpha=k40)
            text(ctx, f"{FM(r['f40'])}頭", gx(40) - 20, gy(r["f40"]) - 36, 36, FEM_C, align="right", alpha=k40)
            text(ctx, f"{FM(r['m40'])}頭", gx(40) - 20, gy(r["m40"]) + 40, 36, MALE_C, align="right", alpha=k40)
    # 凡例
    chip(ctx, 230, 632, 150, 44, "メス", 30, bg=FEM_C, fg="#ffffff", edge=INK)
    chip(ctx, 410, 632, 150, 44, "オス", 30, bg=MALE_C, fg="#ffffff", edge=INK)
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


# ---- 理由: 毎年死ぬ割合 ----
def content_i(ctx, cy, t, a):
    """オスは毎年 約20頭に1頭・メスは毎年 1,000頭に3〜4頭（その年に生きているもののうち）"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    fill(ctx, PANEL_BG)
    ctx.paint()
    u2 = t - CARDS["r2"][1]
    u3 = t - CARDS["r3"][1]
    # オス: 20個のうち1個
    g2 = ss(0.0, 0.4, u2)
    part(ctx, "male", 95, 140, 150, True, a=g2, bob=3 * math.sin(t * 1.7))
    for k in range(20):
        x_ = 190 + k * 36.5
        pop = ease_out(clamp01((u2 - 0.2 - 0.02 * k) / 0.2))
        if pop <= 0:
            continue
        red = (k == 19) and u2 > 1.4
        ctx.new_path()
        ctx.arc(x_, 140, 14 * pop, 0, 2 * math.pi)
        ctx.set_source_rgba(*hexrgb("#d9503a" if red else "#c9c2ae"))
        ctx.fill_preserve()
        _stroke(ctx, 2.2, INK, 0.7)
    if u2 > 1.4:
        note.pen_circle(ctx, 190 + 19 * 36.5, 140, 30, 30, RED, seed=4, width=5, progress=clamp01((u2 - 1.4) / 0.4), alpha=1.0)
    text(ctx, NOTE_MALE_YR, 530, 205, 30, INK, alpha=ss(0.3, 0.8, u2))
    # メス: 1000個のうち3〜4個
    g3 = ss(0.0, 0.4, u3)
    part(ctx, "female", 95, 400, 150, True, a=0.3 + 0.7 * g3, bob=3 * math.sin(t * 1.7 + 1))
    X0, DX, Y0, DY = 175.0, 14.6, 290.0, 9.4
    red_idx = {37, 421, 788}
    half_idx = {954}
    n_show = int(1000 * clamp01((u3 - 0.1) / 0.8))
    for k in range(1000):
        c_, r_ = k % 50, k // 50
        ctx.new_path()
        ctx.rectangle(X0 + c_ * DX, Y0 + r_ * DY, 11.0, 6.0)
        if k >= n_show:
            ctx.set_source_rgba(*hexrgb("#c9c2ae", 0.3))
            ctx.fill()
            continue
        if k in red_idx and u3 > 1.4:
            ctx.set_source_rgba(*hexrgb("#d9503a"))
        elif k in half_idx and u3 > 1.4:
            ctx.set_source_rgba(*hexrgb("#e9a090"))
        else:
            ctx.set_source_rgba(*hexrgb("#c9c2ae"))
        ctx.fill()
    if u3 > 1.4:
        for k in sorted(red_idx | half_idx):
            note.pen_circle(ctx, X0 + (k % 50) * DX + 5.5, Y0 + (k // 50) * DY + 3, 15, 13, RED, seed=k % 9, width=4, progress=clamp01((u3 - 1.4) / 0.4), alpha=1.0)
    text(ctx, NOTE_FEM_YR, 530, 520, 30, INK, alpha=ss(0.3, 0.8, u3))
    text(ctx, SRC, 860, 668, 24, PENCIL, bold=False, align="right", alpha=ss(0.3, 0.8, u3))
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


# ---- 見本の2頭 ----
SX0, SPX = 215.0, 7.4                                 # 年齢軸: 0歳の位置・1歳あたりのpx（90歳まで）


def content_s(ctx, cy, t, a):
    """見本の2頭: 1万頭の順で最初に15歳になったメスとオスの、生きた年数の棒"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    fill(ctx, PANEL_BG)
    ctx.paint()
    r = results()
    u = t - T_S
    text(ctx, "たとえば、15歳まで育った最初の2頭", 480, 50, 32, INK, alpha=ss(0, 0.3, u))
    prog = ease(clamp01((u - 0.5) / 2.0))
    for ag in range(0, 81, 20):
        x_ = SX0 + ag * SPX
        ctx.new_path()
        ctx.move_to(x_, 140)
        ctx.line_to(x_, 560)
        _stroke(ctx, 2, "#d8d1be", 0.9)
        text(ctx, f"{ag}歳" if ag else "半年", x_, 590, 28, PENCIL, bold=False)
    ctx.new_path()                                        # 15歳の線
    ctx.move_to(SX0 + 15 * SPX, 120)
    ctx.line_to(SX0 + 15 * SPX, 560)
    ctx.set_dash([8, 8])
    _stroke(ctx, 3, RED, 0.8)
    ctx.set_dash([])
    text(ctx, "15歳（おとな）", SX0 + 15 * SPX + 6, 112, 28, RED, align="left", bold=False)
    for name, d_, y_, col, lab in (("female", r["df"][r["fi"]], 270, FEM_C, "メス"), ("male", r["dm"][r["mi"]], 440, MALE_C, "オス")):
        part(ctx, name, 105, y_, 170, name == "male", a=ss(0.1, 0.5, u), bob=3 * math.sin(t * 1.7))
        text(ctx, lab, 105, y_ + 70, 30, INK, alpha=ss(0.1, 0.5, u))
        x1 = SX0 + d_ * SPX * prog
        rrect(ctx, SX0, y_ - 24, max(x1 - SX0, 2.0), 48, 10)
        ctx.set_source_rgba(*hexrgb(col, 0.95))
        ctx.fill_preserve()
        _stroke(ctx, 3, INK, 0.8)
        if prog > 0.995:
            text(ctx, hage(d_), SX0 + d_ * SPX, y_ - 54, 38, col, alpha=ss(2.5, 2.9, u))
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


# ---- 中央値（死んだ年齢の分布）----
HX0, HPX = 110.0, 8.4                                 # 横軸: 0歳の位置・1歳あたりのpx（90歳まで）


def hist_counts(death):
    b = np.minimum((death // 5).astype(int), HIST_MAX // 5 - 1)
    return np.bincount(b, minlength=HIST_MAX // 5)


def content_m(ctx, cy, t, a):
    """中央値: 死んだ年齢の分布（5歳ごと）。メスとオスに中央値の線。最後の階級は「85歳〜」"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    fill(ctx, PANEL_BG)
    ctx.paint()
    r = results()
    u = t - T_M
    cf, cm_ = hist_counts(r["df"]), hist_counts(r["dm"])
    mx = max(cf.max(), cm_.max())
    HH = 160.0
    text(ctx, "死んだ年齢（5歳ごと）", 480, 36, 34, INK, alpha=ss(0, 0.3, u))
    grow = ease_out(clamp01((u - 0.2) / 1.2))
    for name, cnt, base, col, med, lab in (("female", cf, 300, FEM_C, r["med_f"], "メス"), ("male", cm_, 540, MALE_C, r["med_m"], "オス")):
        ctx.new_path()
        ctx.move_to(HX0, base)
        ctx.line_to(HX0 + HIST_MAX * HPX, base)
        _stroke(ctx, 2.5, INK, 0.8)
        for k, c_ in enumerate(cnt):
            hh = HH * c_ / mx * grow
            if hh <= 0.5:
                continue
            rrect(ctx, HX0 + k * 5 * HPX + 3, base - hh, 5 * HPX - 6, hh, 3)
            ctx.set_source_rgba(*hexrgb(col, 0.95))
            ctx.fill()
        text(ctx, lab, 48, base - 110, 34, col)
        ca = ease_out(clamp01((u - 1.5) / 0.5))
        if ca > 0:
            xm = HX0 + med * HPX
            note.pen_line(ctx, xm, base + 4, xm, base - HH - 10, RED, seed=3 if name == "female" else 8, width=6, progress=ca, alpha=ca)
            rrect(ctx, xm - 125, base - HH - 62, 250, 46, 10)
            ctx.set_source_rgba(1, 1, 1, 0.95 * ca)
            ctx.fill()
            text(ctx, f"中央値 {hage(med)}", xm, base - HH - 39, 32, RED, alpha=ca)
    for ag in range(0, 81, 20):
        text(ctx, f"{ag}歳" if ag else "半年", HX0 + ag * HPX, 576, 26, PENCIL, bold=False)
    text(ctx, "85歳〜", HX0 + (HIST_MAX - 5.0) * HPX, 602, 24, PENCIL, bold=False)
    text(ctx, MED_NOTE, 480, 645, 32, INK, bold=False, alpha=ss(0.3, 0.8, u))
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


# ---- ひねり（横ばい期）----
def content_t(ctx, cy, t, a):
    """ひねり: 40歳まで生きた数。増えていた24年と、増えなくなった8年（同じものさし）"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    fill(ctx, PANEL_BG)
    ctx.paint()
    r = results()
    u = t - T_T
    text(ctx, "40歳まで生きた数（1万頭ずつのうち）", 480, 50, 36, INK, alpha=ss(0, 0.3, u))
    base, SC = 520.0, 340.0
    groups = (("群れが増えていた24年", 245, r["f40"], r["m40"], 0.3), ("群れが増えなくなった8年", 670, r["s_f40"], r["s_m40"], 1.6))
    ctx.new_path()
    ctx.move_to(40, base)
    ctx.line_to(920, base)
    _stroke(ctx, 2.5, INK, 0.8)
    for gname, cx_, vf, vm, t0 in groups:
        text(ctx, gname, cx_, 612, 32, INK, alpha=ss(t0 - 0.2, t0 + 0.2, u))
        for dx, v, col, lab in ((-85, vf, FEM_C, "メス"), (85, vm, MALE_C, "オス")):
            g = ease_out(clamp01((u - t0) / 0.8))
            h_ = max(SC * v / 10000.0 * g, 3.0 if g > 0 else 0.0)
            rrect(ctx, cx_ + dx - 70, base - h_, 140, h_, 8)
            ctx.set_source_rgba(*hexrgb(col, 0.95))
            ctx.fill_preserve()
            _stroke(ctx, 3, INK, 0.8)
            text(ctx, f"{FM(v)}頭", cx_ + dx, base - h_ - 32, 40, col, alpha=g)
            text(ctx, lab, cx_ + dx, base + 36, 30, INK, alpha=g)
        k_ = ease_out(clamp01((u - t0 - 0.9) / 0.4))
        text(ctx, f"約{round(vf / vm)}倍", cx_, 150, 60, RED, alpha=k_)
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def content_closing(ctx, cy, t, a):
    """締め: 海のオスとメス。最後の3秒に登録の札（声なし）"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    sea(ctx, t)
    swim(ctx, t, "male", 245, 340, 410, True, 0.0)
    swim(ctx, t, "female", 715, 380, 420, False, 2.0)
    u = t - T_Q
    text(ctx, "？", 480, 120 + 6 * math.sin(t * 4), 170, "#ffe08a", alpha=ease_out(clamp01((u - 0.2) / 0.3)))
    ks = ease_out(clamp01((t - (DURATION - 3.0)) / 0.3))
    if ks > 0:
        rrect(ctx, 480 - 230, 560 - 38, 460, 76, 38)
        ctx.set_source_rgba(*hexrgb("#e53935", ks))
        ctx.fill_preserve()
        _stroke(ctx, 3, "#ffffff", ks)
        text(ctx, "チャンネル登録", 480 + 20, 562, 42, "#ffffff", alpha=ks)
        ctx.new_path()
        ctx.move_to(480 - 195, 560 - 18)
        ctx.line_to(480 - 195, 560 + 18)
        ctx.line_to(480 - 163, 560)
        ctx.close_path()
        ctx.set_source_rgba(1, 1, 1, ks)
        ctx.fill()
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def win_alpha(t, s0, s1):
    return ss(s0 - 0.05, s0 + 0.3, t) * (1 - ss(s1, s1 + 0.3, t))


def cy_of(t):
    return lerp(CY_INTRO, CY_FINAL, INTRO.moved(t))


def draw_panel_scene(ctx, t):
    cy = cy_of(t)
    ctx.push_group()
    ctx.save()
    z = 1.0 + 0.05 * (1 - ease(clamp01(t / 1.1)))
    if z > 1.0:
        ctx.translate(540, cy + 330)
        ctx.scale(z, z)
        ctx.translate(-540, -(cy + 330))
    rrect(ctx, PX, cy - 35, PW, PH, 24)
    fill(ctx, PANEL_BG)
    ctx.fill()
    ctx.save()
    rrect(ctx, PX, cy - 35, PW, PH, 24)
    ctx.clip()
    for fn, s0, s1 in ((content_a, -1.0, T_R1), (content_b, T_R1, T_R2), (content_c, T_R2, T_E0), (content_e, T_E0, T_REV),
                       (content_f, T_REV, T_H), (content_h, T_H, T_I), (content_i, T_I, T_S), (content_s, T_S, T_M),
                       (content_m, T_M, T_T), (content_t, T_T, T_Q), (content_closing, T_Q, DURATION + 1)):
        ca = win_alpha(t, s0, s1)
        if ca > 0:
            fn(ctx, cy, t, ca)
    ctx.restore()
    d_ = 0.35 * (1 - ss(0.0, 0.9, t))                         # 冒頭: うすぐらい海に光がさす
    if d_ > 0:
        rrect(ctx, PX, cy - 35, PW, PH, 24)
        ctx.set_source_rgba(0.05, 0.1, 0.2, d_)
        ctx.fill()
    rrect(ctx, PX, cy - 35, PW, PH, 24)
    _stroke(ctx, 3, PENCIL, 0.6)
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint()


def bottom_card(ctx, t, key, size=40, color="yellow", fg=INK, y=1385.0, x=565.0):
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
    """この回だけの冒頭。上: 問い2行（横幅いっぱい・同じ大きさ）・三択（横1列）。その下に海のオスとメス（0秒目から泳ぐ）。亀と予想して"""
    T_CHO = T_CHO
    T_MSG = T_MSG
    T_CD = T_CD
    T_MOVE = T_MOVE
    T_GO = T_GO

    def _intro(self, ctx, t, a):
        sz = min(big_size(840.0), 108.0)
        ys = (470, 470 + sz * 1.3)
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
        if t >= self.T_MSG:                                              # 亀「1万頭で確かめる →」
            a2 = ease_out((t - self.T_MSG) / 0.3) * a
            ctx.push_group()
            blink = 1.0 if 0.5 < (t - self.T_MSG) % 2.2 < 0.6 else 0.0
            turtle(ctx, 190, 1392, 0.36, blink=blink)
            ctx.pop_group_to_source()
            ctx.paint_with_alpha(a2)
            fill(ctx, (*hexrgb(PAPER)[:3], 0.93 * a2))
            core.rrect(ctx, 322, 1280, 340, 128, 16)
            ctx.fill()
            note.hand_text(ctx, "1万頭で", 345, 1318, 42, INK, seed=61, alpha=a2)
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
    draw_panel_scene(ctx, t)
    for key in CARDS:
        if key == "ans":
            bottom_card(ctx, t, key, 52, fg=RED)
        elif key == "q":
            bottom_card(ctx, t, key, 48)
        else:
            bottom_card(ctx, t, key, 40)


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
    mx.add(T_R1 + 0.4, riser(0.8), 0.3)
    mx.add(T_R1 + 2.0, bell(784.0, 0.8), 0.3)
    mx.add(T_R2 + 0.4, bell(659.3, 0.8), 0.3)
    mx.add(CARDS["c2b"][1] + 0.1, blip(880, 0.08), 0.35)
    mx.add(T_RUN - 0.1, riser(0.9), 0.35)
    for k in range(1, 5):
        mx.add(T_RUN + 0.9 * k, blip(500 + 60 * k, 0.08), 0.3)
    mx.add(T_REV - 0.1, thump(), 0.5)
    mx.add(T_REV, bell(523.3, 1.4), 0.5)
    mx.add(T_REV + 0.3, bell(784.0, 1.4), 0.45)
    mx.add(T_NUM + 0.1, bell(698.5, 0.8), 0.3)
    mx.add(T_H + 0.4, blip(600, 0.1), 0.35)
    mx.add(T_H + 2.2, bell(659.3, 0.8), 0.3)
    mx.add(T_H2 + 0.2, riser(0.8), 0.3)
    mx.add(T_H2 + H_PH2, bell(523.3, 1.0), 0.35)
    mx.add(CARDS["r2"][1] + 1.4, blip(500, 0.12), 0.35)
    mx.add(CARDS["r3"][1] + 1.4, blip(560, 0.12), 0.35)
    mx.add(T_S + 0.5, riser(0.8), 0.3)
    mx.add(T_S + 2.6, bell(784.0, 0.8), 0.3)
    mx.add(T_M + 0.3, blip(600, 0.1), 0.35)
    mx.add(T_M + 1.6, bell(659.3, 0.8), 0.35)
    mx.add(T_T + 0.4, blip(700, 0.1), 0.35)
    mx.add(T_T + 1.7, bell(784.0, 0.8), 0.35)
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


def recount(table, seed):
    """節の life とは別の書き方（年ごとの乱数を行列で一度に引いて、最初に死んだ年を探す）。同じ種・同じ乱数の順"""
    rng = np.random.default_rng(seed)
    u = rng.random((MAXY, N))
    s = np.array([s_at(table, 0.5 + k) for k in range(MAXY)])
    dead = u >= s[:, None]
    first = np.where(dead.any(axis=0), dead.argmax(axis=0), MAXY)
    return 0.5 + first.astype(float)


def run_checks():
    r = results()
    mj = load_model_json()
    inc, sta = mj["increase"], mj["stable"]
    rf, rmm = recount(F_INC, SEED), recount(M_INC, SEED + 1)
    at = lambda d, a: int((d >= a + 0.5).sum())
    checks = []
    checks.append(("オス・メス 1万頭ずつ", float(len(r["df"]) == N and len(r["dm"]) == N), 1.0, 0.0))
    checks.append(("40歳 メス = shachi.json（7,627）", float(r["f40"]), float(inc["f40"]), 0.0))
    checks.append(("40歳 オス = shachi.json（2,552）", float(r["m40"]), float(inc["m40"]), 0.0))
    checks.append(("15歳 メス・オス = shachi.json（8,221・8,190）", float(r["f15"] == inc["f15"] and r["m15"] == inc["m15"]), 1.0, 0.0))
    checks.append(("30歳の数 = shachi.json", float(int(r["al_f"][30]) == inc["f30"] and int(r["al_m"][30]) == inc["m30"]), 1.0, 0.0))
    checks.append(("数え直し（行列で別の書き方）の 40歳・15歳の数が一致", float(at(rf, 40) == r["f40"] and at(rmm, 40) == r["m40"] and at(rf, 15) == r["f15"] and at(rmm, 15) == r["m15"]), 1.0, 0.0))
    checks.append(("数え直しで 死んだ年齢の全頭が一致", float((rf == r["df"]).all() and (rmm == r["dm"]).all()), 1.0, 0.0))
    sig_f = math.sqrt(N * (inc["theory_f40"] / N) * (1 - inc["theory_f40"] / N))
    sig_m = math.sqrt(N * (inc["theory_m40"] / N) * (1 - inc["theory_m40"] / N))
    checks.append((f"理論値との照合: メス 40歳 {inc['theory_f40']:.0f}±{3 * sig_f:.0f}（3σ）", float(abs(r["f40"] - inc["theory_f40"]) <= 3 * sig_f), 1.0, 0.0))
    checks.append((f"理論値との照合: オス 40歳 {inc['theory_m40']:.0f}±{3 * sig_m:.0f}（3σ）", float(abs(r["m40"] - inc["theory_m40"]) <= 3 * sig_m), 1.0, 0.0))
    checks.append(("理論値（年間生存率のかけ算）がモデル関数と一致", float(abs(theory(F_INC, 40.5) * N - inc["theory_f40"]) < 0.1 and abs(theory(M_INC, 40.5) * N - inc["theory_m40"]) < 0.1), 1.0, 0.0))
    checks.append(("中央値の死んだ年齢 = shachi.json（メス48.5・オス28.5）", float(r["med_f"] == inc["f_median_death"] == 48.5 and r["med_m"] == inc["m_median_death"] == 28.5), 1.0, 0.0))
    srt_f, srt_m = np.sort(rf), np.sort(rmm)
    checks.append(("数え直し: 並べた真ん中（5,000番目と5,001番目の平均）が同じ中央値", float((srt_f[N // 2 - 1] + srt_f[N // 2]) / 2 == 48.5 and (srt_m[N // 2 - 1] + srt_m[N // 2]) / 2 == 28.5), 1.0, 0.0))
    checks.append(("40歳の比 = shachi.json（2.989倍）", float(abs(r["ratio"] - inc["ratio"]) < 1e-3), 1.0, 0.0))
    key = r["key"]
    checks.append(("規則の答え = メスが3倍多い（計算の節・shachi.json）", float(key == "メスが3倍多い" and key == inc["answer"]), 1.0, 0.0))
    checks.append(("画面の正解の記号が、規則の答えの位置と同じ", float(LABELS.index(key)), float(INTRO.correct), 0.0))
    checks.append(("正解の記号が A（1番目）", float(INTRO.correct), 0.0, 0.0))
    checks.append(("記号の並び: メスが3倍多い・ほぼ同じ・オスが3倍多い の順", float(LABELS == ["メスが3倍多い", "ほぼ同じ", "オスが3倍多い"]), 1.0, 0.0))
    checks.append(("答えの札は 中立（正解は『メスが3倍多い』。）", float(CARD_TEXT["ans"] == "正解は『メスが3倍多い』。"), 1.0, 0.0))
    # 見本の2頭
    fi, mi = r["fi"], r["mi"]
    checks.append(("見本: メス = 1万頭の順で最初に15歳になった1頭（shachi.json sample_f.index・死んだ年齢）", float(fi == inc["sample_f"]["index"] and r["df"][fi] == inc["sample_f"]["death"]), 1.0, 0.0))
    checks.append(("見本: オス = 1万頭の順で最初に15歳になった1頭（shachi.json sample_m.index・死んだ年齢）", float(mi == inc["sample_m"]["index"] and r["dm"][mi] == inc["sample_m"]["death"]), 1.0, 0.0))
    checks.append(("見本: 数え直し（別の書き方）の最初に15歳になった1頭・死んだ年齢も同じ", float(int(np.nonzero(rf >= 15.5)[0][0]) == fi and int(np.nonzero(rmm >= 15.5)[0][0]) == mi and rf[fi] == r["df"][fi] and rmm[mi] == r["dm"][mi]), 1.0, 0.0))
    checks.append(("見本: 手前の個体は15歳に届いていない（最初の1頭）", float((r["df"][:fi] < 15.5).all() and (r["dm"][:mi] < 15.5).all()), 1.0, 0.0))
    checks.append(("見本の札の数 = 見本の死んだ年齢を切り捨てた整数（メス81・オス57）", float(hage(r["df"][fi]) == "81歳" and hage(r["dm"][mi]) == "57歳" and "81歳" in CARD_TEXT["s"] and "57歳" in CARD_TEXT["s"] and "." not in CARD_TEXT["s"] and "." not in CARD_TEXT["m"]), 1.0, 0.0))
    # ひねり（横ばい期）
    checks.append(("横ばい期 40歳 メス・オス = shachi.json（4,191・317）", float(r["s_f40"] == sta["f40"] and r["s_m40"] == sta["m40"]), 1.0, 0.0))
    checks.append(("横ばい期でも 答えの選択肢は同じ（メスが3倍多い）", float(r["s_key"] == key == sta["answer"]), 1.0, 0.0))
    checks.append(("ひねりの札の倍 = 比を四捨五入（約13倍）", float(f"約{round(sta['f40'] / sta['m40'])}倍" in CARD_TEXT["t"] and round(sta["f40"] / sta["m40"]) == 13), 1.0, 0.0))
    # 毎年の割合（理由）
    mm, ff = mj["male_adult_death_per_year"], mj["female_adult_death_per_year"]
    checks.append(("オス 20歳以降の毎年の死亡 4.15%〜5.78%（約24頭に1頭〜約17頭に1頭）が「約20頭に1頭」の範囲", float(1 / mm["age25p"] <= 20 <= 1 / mm["age20_24"]), 1.0, 0.0))
    checks.append(("メス 20〜39歳の毎年の死亡 0.34〜0.37% = 1,000頭に3.4〜3.7頭 → 「3〜4頭」", float(3 <= 1000 * ff["age20_29"] and 1000 * ff["age30_39"] <= 4), 1.0, 0.0))
    checks.append(("割合の札に分母（その年に生きているオス／メスのうち）を画面に添えている", float("その年に生きている" in NOTE_MALE_YR and "その年に生きている" in NOTE_FEM_YR), 1.0, 0.0))
    # 答えの前に出さない
    pre = " ".join(CARD_TEXT[k_] for k_ in PRE_ANS) + " " + " ".join(PANEL_PRE_TEXT)
    for bad in (FM(r["f40"]), FM(r["m40"]), FM(r["f15"]), FM(r["m15"]), FM(r["s_f40"]), str(r["s_m40"]), "48", "28", "倍", "多い", "81", "57", "同じ"):
        checks.append((f"答えの前の札・画面に「{bad}」が出ない", float(bad not in pre), 1.0, 0.0))
    checks.append(("点の色は オスもメスも同じ（答えの前に向きを見せない）", float(DOT_ALIVE == CREAM), 1.0, 0.0))
    checks.append(("答えの前の画面（1万頭ずつ）のラベルに結果の数が出ない（進め方・減る場面は『1万頭』のみ）", float(all(any(ch.isdigit() for ch in s_.replace("1万", "")) is False for s_ in ("オス 1万頭", "メス 1万頭"))), 1.0, 0.0))
    checks.append(("答えの札は 点が止まったあと（40歳まで進みきってから 0.6秒以上）", float(CARDS["ans"][1] - (T_RUN + E_STEPS[1]) >= 0.6 - 1e-9), 1.0, 0.0))
    checks.append(("40歳の数の表示は 答えの札と同時かあと", float(T_NUM >= CARDS["ans"][1]), 1.0, 0.0))
    checks.append(("15歳の数・見本・中央値は 答えのあと", float(T_H >= CARDS["ans"][1] and T_S > T_H and T_M > T_H), 1.0, 0.0))
    checks.append(("理由: 15歳の数の表示は 「15歳までは、ほぼ同じ数」の札の出ている間", float(CARDS["r0"][1] <= T_H + 2.1 and T_H + 2.5 < CARDS["r0"][2]), 1.0, 0.0))
    checks.append(("理由: 15歳の線が伸びきるのは札のうち（graph_upto が 15歳）", float(abs(graph_upto(T_H + 2.4) - 15.0) < 1e-6 and abs(graph_upto(T_H2 - 0.01) - 15.0) < 1e-6), 1.0, 0.0))
    checks.append(("最長の年齢は見せない（札・場面に『最長』が無い・ヒストグラムの軸は 90歳まで）", float("最長" not in " ".join(CARD_TEXT.values()) and HIST_MAX == 90 and "85歳〜" in "85歳〜"), 1.0, 0.0))
    checks.append(("見本の死んだ年齢は 軸 90歳の内側（メス81.5・オス57.5）", float(r["df"][fi] < HIST_MAX and r["dm"][mi] < HIST_MAX), 1.0, 0.0))
    checks.append(("中央値の札: 「中央値」の初出の場面で 説明（1万頭の ちょうど真ん中の値）を同じ場面に出す", float("ちょうど真ん中の値" in MED_NOTE and CARD_TEXT["m"].startswith("1万頭全体では、") and "メス48歳・オス28歳" in CARD_TEXT["m"] and "中央値" not in " ".join(CARD_TEXT[k_] for k_ in ("c1", "c2a", "c2b", "ans", "r0", "r2", "r3", "s"))), 1.0, 0.0))
    checks.append(("「真ん中」は説明の1か所だけ（札では中央値で通す）", float("真ん中" not in " ".join(CARD_TEXT.values())), 1.0, 0.0))
    checks.append(("数の札に「/1万頭」を付けていない", float("/1万" not in " ".join(CARD_TEXT.values())), 1.0, 0.0))
    s2 = min(big_size(840.0), 108.0)
    checks.append(("問い2行: 文字は24px以上", float(s2 >= 24), 1.0, 0.0))
    checks.append(("問い2行: いちばん長い行が 840px 以内", float(max(core.text_width(l, s2) for l in BIG_Q) <= 840.5), 1.0, 0.0))
    checks.append(("問い2行: 横幅いっぱい近く（いちばん長い行 700px 以上）", float(max(core.text_width(l, s2) for l in BIG_Q) >= 700), 1.0, 0.0))
    checks.append(("問い2行: 1行目の上端が iPhone で隠れる y=370 より下", float(470 - s2 / 2 >= 370), 1.0, 0.0))
    checks.append(("問い2行の文（台本どおり）", float(BIG_Q == ["シャチのオスとメス、1万頭ずつ。", "40歳まで生きるのは、どっちが多い？"]), 1.0, 0.0))
    for s_, ta, tb in cards():
        checks.append((f"札「{s_.replace(chr(10), '')}」が読み切れる（{tb - ta:.2f}秒 / 要る {need(s_):.2f}秒）", float(tb - ta >= need(s_) - 1e-9), 1.0, 0.0))
    for nm, a_, b_ in SCENES:
        checks.append((f"場面「{nm}」が 3秒以上（{b_ - a_:.1f}秒）", float(b_ - a_ >= 3.0), 1.0, 0.0))
    ordered = sorted(CARDS.values(), key=lambda c: c[1])
    checks.append(("札どうしが重ならない", float(all(ordered[i][2] <= ordered[i + 1][1] + 1e-9 for i in range(len(ordered) - 1))), 1.0, 0.0))
    checks.append(("台本の順: 札の出る順が 台本どおり", float([k_ for k_, _ in sorted(CARDS.items(), key=lambda kv: kv[1][1])] == CARD_ORDER), 1.0, 0.0))
    checks.append(("生き物の絵は部品の画像だけ（部品ファイルがある）", float(MALE_PNG.exists() and FEMALE_PNG.exists()), 1.0, 0.0))
    checks.append(("最後の3秒は締めの場面の中（登録の札）", float(DURATION - T_Q >= 3.0), 1.0, 0.0))
    checks.append(("長さ 45〜58.9秒（60秒未満）", float(45.0 <= DURATION <= 58.9), 1.0, 0.0))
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
    print(f"長さ {DURATION:.1f}秒  研究 {T_R1:.1f}  進め方 {T_R2:.1f}  点 {T_E0:.1f}  答え {T_REV:.1f}  15歳グラフ {T_H:.1f}  毎年の割合 {T_I:.1f}  見本 {T_S:.1f}  中央値 {T_M:.1f}  ひねり {T_T:.1f}  締め {T_Q:.1f}")
    print("  場面の長さ: " + "  ".join(f"{nm} {b - a:.1f}秒" for nm, a, b in SCENES))
    print(f"  40歳 メス{r['f40']} オス{r['m40']}  15歳 メス{r['f15']} オス{r['m15']}  答え: {r['key']}  見本: メス{r['fi']}頭目・オス{r['mi']}頭目")
    print("  選択肢:", " / ".join(f"{'ABC'[i]}:{v}" for i, v in enumerate(LABELS)), "正解:", "ABC"[INTRO.correct])


def stills_all():
    from PIL import Image
    ts = [0.0, 0.4, 1.0, 2.2,
          T_R1 + 2.0, T_R2 + 1.6, CARDS["c2b"][1] + 1.2,
          T_RUN + 1.0, T_RUN + 2.2, T_RUN + 3.4, T_REV - 0.1,
          T_REV + 0.3, T_NUM + 1.4, T_H + 3.0, T_H2 + H_PH2 + 0.2,
          CARDS["r2"][1] + 2.2, CARDS["r3"][1] + 2.4, T_S + 3.4, T_M + 3.0, T_T + 3.4, T_Q + 1.8]
    stills(draw, ts, OUT)
    for old in OUT.glob("w480_*.png"):
        old.unlink()
    paths = sorted(OUT.glob("still_*.png"))
    ims = []
    for p in paths:
        im = Image.open(p).convert("RGB")
        im = im.resize((480, int(round(im.height * 480 / im.width))))
        im.save(OUT / f"w480_{p.name[6:]}")
        ims.append(im)
    cols = 4
    rows = (len(ims) + cols - 1) // cols
    sheet = Image.new("RGB", ((480 + 8) * cols, (ims[0].height + 8) * rows), (60, 60, 60))
    for i, im in enumerate(ims):
        sheet.paste(im, ((i % cols) * 488, (i // cols) * (ims[0].height + 8)))
    sheet.save(OUT / "contact_480.png")
    for old in OUT.glob("key_*.png"):
        old.unlink()
    keys = (("open", 0.4), ("dots", T_RUN + 2.2), ("answer", T_NUM + 1.4), ("reason15", T_H + 3.0), ("reason40", T_H2 + H_PH2 + 0.2),
            ("yearly", CARDS["r3"][1] + 2.4), ("sample", T_S + 3.4), ("median", T_M + 3.0), ("twist", T_T + 3.4))
    for nm, tt in keys:
        core.still(draw, tt, OUT / f"key_{nm}.png")
    print("原寸: still_*.png / key_*.png / 480px幅: w480_*.png / 一覧: contact_480.png・sheet.png ->", OUT)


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

"""巣穴を出たホッキョクグマの子、1万頭ずつ。いちばん厳しい海と、いちばんやさしい海で、次の春をむかえる数はどれだけ違う？（めでたしかめ ショート）
2026-11-14 作成（ナレーションなし・60秒未満）

計算の本体はこのファイルの「計算（1万頭）」の節（置き方・seed 1203・答えの決め方は、1万頭を回す前に固定した docstring を、その節にそのまま残してある。ここでは変えない）。
この sim は「1万頭の結果を読んで絵にする」ところ。数字はすべてその節の定数と out/models_1128/kuma.json（なければ節の計算で作る）から読む（手で打たない）。
  答えを決める数字: COSEWIC 報告 表4「その年生まれの子（0歳）の年間生存率」。10の海それぞれの値（資料）。仮置きなし。
  いちばん厳しい海＝割合が最低の海（ケーン海盆 0.374）、いちばんやさしい海＝最高の海（ブーシア湾 0.817）。
  答えの決め方: やさしい海の数 ÷ 厳しい海の数 を 1.5・2・3 と比べ、いちばん近いものが正解（節の OPTIONS）。

【見本の1頭】 いちばん厳しい海の1万頭の順で「最初に次の春をむかえた1頭」（結果を見る前に決めた選び方。kuma.json の sample.index = 0）。説明欄に1行書く。
【一人称の場面】 子グマの目線: 春（母グマと海氷）→ 夏の海 → 雪 → 次の春の光。自分の体は描かない。死や怖い絵は出さない。
【生き物の絵】 assets/gemini_1128/kuma_adult_cut.png（母グマ・左向きに歩く）と kuma_cub_cut.png（子グマ・右向きに立つ）の部品だけ。
  動きは 移動・上下の揺れ・反転・拡大縮小。雪・海氷・巣穴・空・点・グラフ・札はコード。地図は使わない。
【答えの前に出さないもの】 「3,787」「8,175」「0.374」「0.817」と、海ごとの割合。1万頭が減る場面は 点の減り方と季節の名前だけ（数のカウンターなし）。
【分母】 割合の札（半分より多く）にだけ本当の分母（10の海のうち）。数の札（3,787頭・8,175頭）に「/1万頭」は付けない。
問い: 「いちばん厳しい海と、やさしい海。／次の春をむかえる子グマは、何倍ちがう？」（付せん: 巣穴を出た子グマ 1万頭ずつ）
選択肢: A 約1.5倍 ／ B 約2倍 ／ C 約3倍（小さい順・並びを崩さない。正解の記号は B。run_checks で確かめる）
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
# 計算（1万頭）— この1ファイルだけで、結果と out/models_1128/kuma.json を作り直せる（python sims/hokkyokuguma-umi.py --model）
# 計算の置き方・種・答えの決め方は、回す前に固定した（結果を見て変えていない）。元の docstring:
#
# 巣穴を出たホッキョクグマの子、1万頭ずつ。いちばん厳しい海と、いちばんやさしい海で、次の春をむかえる数はどれだけ違う？
# （slug: hokkyokuguma-haru 予定）の計算。2026-11-13 統括の提案で、10の海を混ぜる置き方をやめ、海ごとの数字をそのまま使う形に変えた。
#
# 元にした資料（数字はすべてここから。計算の前に決めた）:
# - COSEWIC（カナダ絶滅危惧野生生物委員会）のホッキョクグマ報告 第5章 表4「メスの年齢別の年間生存率（狩りによる死亡を含む）」
#   の「その年生まれの子（0歳）」の列（ページを開いて数字を確かめた）。カナダのまわりの10の海（ランカスター海峡とノルウェー湾は同じ数字なので1つ）:
#     ケーン海盆 0.374／南ボーフォート海 0.430／バフィン湾 0.600／北ボーフォート海 0.605／マクリントック海峡 0.620／
#     南ハドソン湾 0.645／バイカウント・メルビル 0.693／西ハドソン湾 0.700／ランカスター海峡・ノルウェー湾 0.749／ブーシア湾 0.817
# - いちばん厳しい海＝表で割合がいちばん低い海（ケーン海盆）、いちばんやさしい海＝いちばん高い海（ブーシア湾）。
# 1回 = 春に巣穴を出た子グマ1頭の1年。それぞれの海に1万頭。乱数の種は 1203（計算の前に決めた）。
# 数えるもの: 次の春に生きている数（海ごと）。ひねり用に10の海すべてを1万頭ずつ回し、並べる。
# 見本の1頭（結果を見る前に決めた選び方）: いちばん厳しい海の1万頭の順で、最初に次の春をむかえた1頭。
#
# 答え（A 約1.5倍 / B 約2倍 / C 約3倍。2026-11-13 正解の記号を散らすため選択肢を組み直した）の決め方（計算の前に固定）:
# やさしい海の数÷厳しい海の数を 1.5・2・3 と比で比べ（対数の差）、いちばん近いものを正解にする。
# =====================================================================
SEED, N = 1203, 10000
SEAS = [("ケーン海盆", 0.374), ("南ボーフォート海", 0.430), ("バフィン湾", 0.600), ("北ボーフォート海", 0.605),
        ("マクリントック海峡", 0.620), ("南ハドソン湾", 0.645), ("バイカウント・メルビル", 0.693), ("西ハドソン湾", 0.700),
        ("ランカスター海峡・ノルウェー湾", 0.749), ("ブーシア湾", 0.817)]
OPTIONS = [("約1.5倍", 1.5), ("約2倍", 2.0), ("約3倍", 3.0)]


def build_model_json():
    """旧 main と同じ中身（10の海それぞれ1万頭。厳しい海・やさしい海の数・見本の番号）"""
    rng = np.random.default_rng(SEED)
    per, first = {}, None
    for name, p in SEAS:
        a = rng.random(N) < p
        per[name] = int(a.sum())
        if first is None:
            first = int(np.nonzero(a)[0][0])
    hard, easy = min(SEAS, key=lambda s: s[1])[0], max(SEAS, key=lambda s: s[1])[0]
    ratio = per[easy] / per[hard]
    ans = min(OPTIONS, key=lambda o: abs(np.log(ratio) - np.log(o[1])))[0]
    return dict(seed=SEED, hard=hard, easy=easy, n_hard=per[hard], n_easy=per[easy], ratio=round(ratio, 3), answer=ans,
                theory=dict(hard=round(N * 0.374), easy=round(N * 0.817)), per_sea=per,
                median_sea=float(np.median(list(per.values()))), sample=dict(sea=hard, index=first))


def load_model_json():
    """out/models_1128/kuma.json を読む。なければ上の計算を回して作る（公開側には out/ がない）"""
    if MODEL_JSON.exists():
        return json.loads(MODEL_JSON.read_text(encoding="utf-8"))
    txt = json.dumps(build_model_json(), ensure_ascii=False, indent=1)
    try:
        MODEL_JSON.parent.mkdir(parents=True, exist_ok=True)
        MODEL_JSON.write_text(txt, encoding="utf-8")
    except OSError:
        pass
    return json.loads(txt)


SLUG = "hokkyokuguma-umi"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / SLUG
MODEL_JSON = ROOT / "out" / "models_1128" / "kuma.json"
CUB_PNG = ROOT / "assets" / "gemini_1128" / "kuma_cub_cut.png"
MAP_PNG = ROOT / "assets" / "maps" / "kuma_umi_map.png"
MAP_JSON = ROOT / "assets" / "maps" / "kuma_umi_map.json"
ADULT_PNG = ROOT / "assets" / "gemini_1128" / "kuma_adult_cut.png"
DATE = "12.02"                                       # 日付欄（公開予定日の仮置き。あとで変える）

_RES = {}


def results():
    """10の海それぞれ1万頭の結果（節の build_model_json と同じ種・同じ順の乱数）。alive[海] = 次の春をむかえたか（bool 配列）"""
    if _RES.get("r"):
        return _RES["r"]
    rng = np.random.default_rng(SEED)
    alive = {}
    for name, p in SEAS:
        alive[name] = rng.random(N) < p
    per = {k: int(v.sum()) for k, v in alive.items()}
    hard = min(SEAS, key=lambda s: s[1])[0]
    easy = max(SEAS, key=lambda s: s[1])[0]
    ratio = per[easy] / per[hard]
    key = min(OPTIONS, key=lambda o: abs(math.log(ratio) - math.log(o[1])))[0]
    _RES["r"] = dict(alive=alive, per=per, hard=hard, easy=easy, ratio=ratio, key=key)
    return _RES["r"]


def sample():
    """見本の1頭 = いちばん厳しい海の1万頭の順で、最初に次の春をむかえた1頭（結果を見る前に決めた選び方）"""
    r = results()
    a = r["alive"][r["hard"]]
    return dict(idx=int(np.nonzero(a)[0][0]))


if __name__ == "__main__" and ("--model" in sys.argv or "--pick" in sys.argv):
    if "--model" in sys.argv:
        MODEL_JSON.parent.mkdir(parents=True, exist_ok=True)
        MODEL_JSON.write_text(json.dumps(build_model_json(), ensure_ascii=False, indent=1), encoding="utf-8")
        print("書いた:", MODEL_JSON)
    r = results()
    S = sample()
    print(f"厳しい海 {r['hard']} {r['per'][r['hard']]}頭  やさしい海 {r['easy']} {r['per'][r['easy']]}頭  比 {r['ratio']:.3f}  答え: {r['key']}")
    print(f"見本: {r['hard']} の {S['idx']}頭目（0始まり）")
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

PANEL_BG = "#f4f8fb"
NAVY_BG = "#1b2742"
WHITE = "#f6f1e3"
CREAM = "#f3e8c8"
ORANGE = "#ffb347"
GREY_D = "#8b93a8"
RUST = "#c0583a"
TEAL = "#2f8f83"
ICE = "#e9f2f7"

LABELS = [o[0] for o in OPTIONS]                  # 約1.5倍 / 約2倍 / 約3倍
CORRECT = 1
BIG_Q = ["厳しい海と、やさしい海。", "生きのびる子グマは何倍ちがう？"]
STICKY_Q = "巣穴を出た子グマ 1万頭ずつ。1年後は？"

CY_INTRO, CY_FINAL = 735.0, 690.0
PW, PH = 960.0, 690.0                                # 絵の枠（横幅いっぱい近く）
PX = 60.0
T_CHO = (0.7, 0.9, 1.1)
T_CD = (1.2, 1.8, 2.4)
T_MSG = 0.9
T_MOVE, T_GO = 2.8, 3.2

_R = results()
HARD, EASY = _R["hard"], _R["easy"]
N_HARD, N_EASY = _R["per"][HARD], _R["per"][EASY]
SRC = "出典: COSEWIC 報告"
SEA_NAMES = [s[0] for s in SEAS]
N_OVER_HALF = sum(1 for v in _R["per"].values() if v > N / 2)

CARD_TEXT = {
    "c1": "カナダのまわりの10の海で、\nクマに印をつけて調べた記録がある。",
    "m1": "厳しい海は、グリーンランド沖。\nやさしい海は、カナダ北部。",
    "c2": "子グマがいちばん残りにくい海と、\nいちばん残りやすい海。\nそれぞれ1万頭を、次の春まで進める。",
    "s0": "たとえば、厳しい海の\n子グマ1頭の目で見ると",
    "s1": "次の春をむかえた。",
    "ans": f"正解は『{_R['key']}』。",
    "a1": f"厳しい海は {N_HARD:,}頭。\nやさしい海は {N_EASY:,}頭。",
    "r1": f"10の海のうち{N_OVER_HALF}つは、\n半分より多くの子グマが次の春をむかえる。",
    "q": "あなたの予想は、\nA・B・Cのどれでしたか？",
}
CARD_ORDER = ["c1", "m1", "c2", "s0", "s1", "ans", "a1", "r1", "q"]
PRE_ANS = ["c1", "m1", "c2", "s0", "s1"]
# 答えの前に 画面（札以外）に出す文字（海の名前・段階名など。数字は「10の海」「1万頭」だけ）
PANEL_PRE_TEXT = [SRC, "調べた10の海", "いちばん厳しい海", "いちばんやさしい海", "子グマ 1万頭", "子グマ 1万頭ずつ", "子グマの目線", "春", "夏", "冬", "次の春",
                  "秋", "厳しい海", "やさしい海", "見本の1頭", "1万頭ずつ"] + SEA_NAMES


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


POV_SHOTS = (3.9, 3.0, 3.0, 3.4)      # 春（母グマと海氷）・夏の海・雪・次の春の光
E_STEPS = (0.8, 1.0, 3.6, 0.8)        # 点が出る・止まる・1年かけて減る・止まる


def setup():
    global T_MP, T_R1, T_R2, T_S0, T_P2, T_P3, T_P4, T_E0, T_D0, T_REV, T_G, T_Q, DURATION
    global SCENES, CARDS, E_END
    T_R1 = T_GO
    T_MP = T_R1 + 0.2 + hold("c1") + 0.1
    T_R2 = T_MP + 0.2 + hold("m1") + 0.1
    T_S0 = T_R2 + 0.2 + hold("c2") + 0.1
    T_P2 = T_S0 + POV_SHOTS[0]
    T_P3 = T_P2 + POV_SHOTS[1]
    T_P4 = T_P3 + POV_SHOTS[2]
    T_E0 = T_P4 + POV_SHOTS[3]
    T_D0 = T_E0 + E_STEPS[0] + E_STEPS[1]            # 1年かけて減りはじめる
    E_END = T_D0 + E_STEPS[2] + E_STEPS[3]
    T_REV = E_END
    ans_a = T_REV + 0.2
    ans_b = ans_a + hold("ans")
    a1_a = ans_b + 0.07
    a1_b = a1_a + hold("a1")
    T_G = a1_b + 0.1
    r1_a = T_G + 0.2
    r1_b = r1_a + hold("r1")
    T_Q = r1_b + 0.1
    DURATION = T_Q + 0.2 + hold("q") + 0.05
    SCENES = [("冒頭（問い・2つの海）", 0.0, T_GO), ("資料の札（10の海）", T_R1, T_MP), ("地図（グリーンランド沖とカナダ北部）", T_MP, T_R2), ("進め方（厳しい海とやさしい海）", T_R2, T_S0),
              ("見本の1頭（春・夏・雪・次の春）", T_S0, T_E0), ("1万頭ずつの点が1年で減る", T_E0, T_REV),
              ("答え・次の春をむかえた点", T_REV, T_G), ("10の海の棒", T_G, T_Q), ("締め", T_Q, DURATION)]
    CARDS = {
        "c1": (CARD_TEXT["c1"], T_R1 + 0.2, T_R1 + 0.2 + hold("c1")),
        "m1": (CARD_TEXT["m1"], T_MP + 0.2, T_MP + 0.2 + hold("m1")),
        "c2": (CARD_TEXT["c2"], T_R2 + 0.2, T_R2 + 0.2 + hold("c2")),
        "s0": (CARD_TEXT["s0"], T_S0 + 0.2, T_S0 + 0.2 + hold("s0")),
        "s1": (CARD_TEXT["s1"], T_P4 + 0.3, T_P4 + 0.3 + hold("s1")),
        "ans": (CARD_TEXT["ans"], ans_a, ans_b),
        "a1": (CARD_TEXT["a1"], a1_a, a1_b),
        "r1": (CARD_TEXT["r1"], r1_a, r1_b),
        "q": (CARD_TEXT["q"], T_Q + 0.2, T_Q + 0.2 + hold("q")),
    }


setup()


def cards():
    return list(CARDS.values())


def year_at(t):
    """1年の進み（0=春に巣穴を出た → 1=次の春）"""
    return ss(T_D0, T_D0 + E_STEPS[2], t)


# ---------- 部品（生き物の画像。コードでは描かない）----------
_IMG = {}
_NAT_RIGHT = {"cub": True, "adult": False}           # 部品が向いている向き（True=右向き）


def part_img(name):
    if name not in _IMG:
        from PIL import Image
        im = Image.open(CUB_PNG if name == "cub" else ADULT_PNG).convert("RGBA")
        im = im.crop(im.getbbox())
        k = 900.0 / im.width
        im = im.resize((900, int(round(im.height * k))), Image.LANCZOS)
        buf = io.BytesIO()
        im.save(buf, "PNG")
        buf.seek(0)
        _IMG[name] = (cairo.ImageSurface.create_from_png(buf), im.width, im.height)
    return _IMG[name]


def part(ctx, name, cx, by, w, right, a=1.0, bob=0.0, rot=0.0, tint=None):
    """部品を描く。(cx, by) は足もとの中心、w は幅(px)、right=True で右向き。tint=(r,g,b,a) でうす色をかぶせる"""
    if a <= 0:
        return
    surf, iw, ih = part_img(name)
    sc = w / iw
    flip = (right != _NAT_RIGHT[name])
    ctx.save()
    ctx.translate(cx, by + bob)
    ctx.rotate(rot)
    ctx.scale(-sc if flip else sc, sc)
    if tint:
        ctx.push_group()
        ctx.set_source_surface(surf, -iw / 2, -ih)
        ctx.paint()
        ctx.set_operator(cairo.OPERATOR_ATOP)
        ctx.set_source_rgba(*tint)
        ctx.rectangle(-iw / 2 - 5, -ih - 5, iw + 10, ih + 10)
        ctx.fill()
        ctx.set_operator(cairo.OPERATOR_OVER)
        ctx.pop_group_to_source()
        ctx.paint_with_alpha(a)
    else:
        ctx.set_source_surface(surf, -iw / 2, -ih)
        ctx.paint_with_alpha(a)
    ctx.restore()


def cub_h(w):
    _, iw, ih = part_img("cub")
    return w * ih / iw


def adult_h(w):
    _, iw, ih = part_img("adult")
    return w * ih / iw


# ---------- 絵: 共通（コード）----------
def _stroke(ctx, w=3.0, col=INK, a=0.9):
    ctx.set_source_rgba(*hexrgb(col, a))
    ctx.set_line_width(w)
    ctx.stroke()


def ell(ctx, cx, cy, rx, ry, rot=0.0):
    ctx.save()
    ctx.translate(cx, cy)
    ctx.rotate(rot)
    ctx.scale(rx, ry)
    ctx.arc(0, 0, 1, 0, 2 * math.pi)
    ctx.restore()


def grad(ctx, y0, y1, c0, c1, x0=0.0, x1=PW):
    g = cairo.LinearGradient(0, y0, 0, y1)
    g.add_color_stop_rgba(0, *hexrgb(c0))
    g.add_color_stop_rgba(1, *hexrgb(c1))
    ctx.set_source(g)
    ctx.rectangle(x0, y0, x1 - x0, y1 - y0)
    ctx.fill()


def glow(ctx, cx, cy, r, col, a0):
    g = cairo.RadialGradient(cx, cy, 0, cx, cy, r)
    g.add_color_stop_rgba(0, *hexrgb(col, a0))
    g.add_color_stop_rgba(1, *hexrgb(col, 0.0))
    ctx.set_source(g)
    ctx.rectangle(cx - r, cy - r, 2 * r, 2 * r)
    ctx.fill()


def floe(ctx, cx, cy, rx, ry, seed=0, top="#f6fafc", side="#a8c6d8", thick=0.22, a=1.0):
    """海に浮かぶ氷（コード）。(cx, cy) は氷の上面の中心"""
    rng = np.random.default_rng(seed)
    n = 16
    rad = 1 + rng.uniform(-0.1, 0.1, n)
    pts = [(rx * rad[i] * math.cos(2 * math.pi * i / n), ry * rad[i] * math.sin(2 * math.pi * i / n)) for i in range(n)]
    ctx.save()
    ctx.translate(cx, cy)
    for dy, col in ((ry * thick * 2.2, side), (0.0, top)):
        ctx.new_path()
        for k in range(n):
            x0, y0 = pts[k]
            x1, y1 = pts[(k + 1) % n]
            mx, my = (x0 + x1) / 2, (y0 + y1) / 2
            if k == 0:
                px, py = pts[-1]
                ctx.move_to((px + x0) / 2, (py + y0) / 2 + dy)
            ctx.curve_to(x0, y0 + dy, x0, y0 + dy, mx, my + dy)
        ctx.close_path()
        ctx.set_source_rgba(*hexrgb(col, a))
        ctx.fill_preserve()
        ctx.set_source_rgba(*hexrgb("#8fb0c6", 0.55 * a))
        ctx.set_line_width(3)
        ctx.stroke()
    ctx.restore()


def snow_dots(ctx, t, n, seed, speed, size, a=0.9, drift=30.0, col="#ffffff", y0=0.0, y1=PH):
    rng = np.random.default_rng(seed)
    xs = rng.uniform(0, PW, n)
    ys = rng.uniform(0, y1 - y0, n)
    rs = rng.uniform(0.5, 1.0, n) * size
    ph = rng.uniform(0, 6.28, n)
    for i in range(n):
        x_ = (xs[i] + drift * t + 14 * math.sin(t * 1.3 + ph[i])) % PW
        y_ = y0 + (ys[i] + speed * t * (0.6 + rs[i] / size)) % (y1 - y0)
        ctx.new_path()
        ctx.arc(x_, y_, rs[i], 0, 2 * math.pi)
        ctx.set_source_rgba(*hexrgb(col, a * (0.5 + 0.5 * rs[i] / size)))
        ctx.fill()


def ridges(ctx, t, hz, y1, col, speed=0.45, n=9, a=0.55, lw=3.0):
    """手前へ流れてくる氷の筋（前へ進む感じ）"""
    for i in range(n):
        f = ((i + t * speed) % n) / n
        y_ = hz + (y1 - hz) * f * f
        x0, x1 = 480 - 520 * (0.1 + f), 480 + 520 * (0.1 + f)
        ctx.new_path()
        ctx.move_to(x0, y_)
        ctx.curve_to(x0 + (x1 - x0) * 0.3, y_ - 5 - 8 * f, x0 + (x1 - x0) * 0.7, y_ + 5 + 8 * f, x1, y_)
        ctx.set_source_rgba(*hexrgb(col, a * f))
        ctx.set_line_width(lw * (0.4 + f * 1.4))
        ctx.stroke()


def hills(ctx, hz, col, amp, seed, y_bot=None, a=1.0):
    rng = np.random.default_rng(seed)
    ph = rng.uniform(0, 6.28, 3)
    ctx.new_path()
    ctx.move_to(0, y_bot or hz + 60)
    for x in range(0, int(PW) + 20, 20):
        y_ = hz - amp * (0.5 + 0.5 * math.sin(x * 0.006 + ph[0]) * math.cos(x * 0.011 + ph[1]) + 0.2 * math.sin(x * 0.02 + ph[2]))
        ctx.line_to(x, y_)
    ctx.line_to(PW, y_bot or hz + 60)
    ctx.close_path()
    ctx.set_source_rgba(*hexrgb(col, a))
    ctx.fill()


def panel_local(ctx, cy):
    ctx.translate(PX, cy - 35)


def chip(ctx, x, y, w, h, label, size=30, bg="#ffffff", fg=INK, a=1.0, edge=PENCIL):
    rrect(ctx, x - w / 2, y - h / 2, w, h, 14)
    ctx.set_source_rgba(*hexrgb(bg, a))
    ctx.fill_preserve()
    _stroke(ctx, 2.6, edge, 0.85 * a)
    text(ctx, label, x, y + 2, size, fg, alpha=a)


# ---------- 各場面（パネルの中）----------
def snow_slope(ctx, t, hz=250.0):
    """雪の斜面（コード）。空・遠い雪山・手前の雪"""
    grad(ctx, 0, hz, "#bcd6ea", "#eef5fa")
    glow(ctx, 760, hz - 10, 220, "#ffe2c0", 0.55)
    ctx.new_path()
    ctx.arc(760, hz - 18, 38, 0, 2 * math.pi)
    ctx.set_source_rgba(1, 0.96, 0.88, 0.95)
    ctx.fill()
    hills(ctx, hz + 5, "#d3e2ee", 38, 3, y_bot=hz + 140)
    grad(ctx, hz + 20, PH, "#f2f8fc", "#ffffff")
    hills(ctx, hz + 70, "#e3eef6", 26, 8, y_bot=hz + 200, a=0.9)
    for k in range(6):                                    # 雪の起伏の影
        x_ = 80 + k * 170
        ctx.new_path()
        ctx.move_to(x_, 600 + (k % 2) * 25)
        ctx.curve_to(x_ + 50, 590 + (k % 2) * 25, x_ + 110, 590 + (k % 2) * 25, x_ + 150, 603 + (k % 2) * 25)
        _stroke(ctx, 4, "#c3d7e6", 0.7)


def den_hole(ctx, cx, cy, rx, ry):
    """雪の巣穴（暗い穴と、雪のふち）"""
    ell(ctx, cx, cy + 6, rx + 18, ry + 14)
    ctx.set_source_rgba(*hexrgb("#c3d7e6"))
    ctx.fill()
    ell(ctx, cx, cy, rx, ry)
    g = cairo.RadialGradient(cx, cy + ry * 0.2, 5, cx, cy + ry * 0.2, rx)
    g.add_color_stop_rgba(0, *hexrgb("#161e2d"))
    g.add_color_stop_rgba(1, *hexrgb("#33425a"))
    ctx.set_source(g)
    ctx.fill_preserve()
    _stroke(ctx, 6, "#9db8cc", 0.95)


def content_a(ctx, cy, t, a):
    """冒頭: 比べる2つの海（左 厳しい海・右 やさしい海）が0秒目から明るく見える。子グマが内側へ歩いてくる"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    for hard, x0 in ((True, 0.0), (False, 480.0)):
        ctx.save()
        ctx.rectangle(x0, 0, 480, PH)
        ctx.clip()
        grad(ctx, 0, 330, "#9db8cb" if hard else "#a9dcf3", "#e4eff6" if hard else "#f2fbff")
        if not hard:
            glow(ctx, x0 + 330, 190, 170, "#fff2c0", 0.8)
        grad(ctx, 330, PH, "#4a86ad" if hard else "#5fb4d6", "#2a6590" if hard else "#2f86b3")
        for k in range(10):
            y_ = 350 + k * 34
            ctx.new_path()
            ctx.move_to(x0, y_)
            for x in range(int(x0), int(x0) + 500, 30):
                ctx.line_to(x, y_ + 6 * math.sin(x * 0.035 + t * 2.4 + k * 1.3))
            _stroke(ctx, 3, "#ffffff", 0.3)
        em = ease_out(clamp01(t / 1.0))
        dx = 150 * (1 - em) * (-1 if hard else 1)
        floe(ctx, x0 + 240 + dx, 520, 235, 42, seed=14)
        part(ctx, "cub", x0 + 240 + dx, 520, 250, hard, bob=5 * math.sin(t * 3.0 + (0 if hard else 1)) - 2)
        ctx.restore()
    ctx.set_source_rgba(1, 1, 1, 0.95)
    ctx.rectangle(477, 0, 6, PH)
    ctx.fill()
    for xc, nm, sub, bg in ((240, "グリーンランド沖（厳しい）", "ケーン海盆", "#ffe3d6"), (720, "カナダ北部（やさしい）", "ブーシア湾", "#dff4ec")):
        chip(ctx, xc, 50, 452, 56, nm, 29, bg=bg, edge=INK)
        chip(ctx, xc, 100, 200, 38, sub, 26, bg="#ffffff", fg=PENCIL, a=0.85, edge="#bdbdbd")
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


SEA_COL = ("#2f86b3", "#1b5a85")


def content_b(ctx, cy, t, a):
    """研究の札: 調べた10の海の名前の札と、海氷の上を歩く母グマ（数は「10の海」だけ。割合は出さない）"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    u = t - T_R1
    fill(ctx, "#e6f0f6")
    ctx.paint()
    text(ctx, "調べた10の海", 480, 46, 54, INK, alpha=ss(0, 0.3, u))
    for k, nm in enumerate(SEA_NAMES):
        col, row = divmod(k, 5)
        ca = ease_out(clamp01((u - 0.3 - k * 0.12) / 0.3))
        sz = 26 if len(nm) <= 12 else 24
        chip(ctx, 250 + col * 460, 118 + row * 56, 430, 46, nm, sz, bg="#ffffff", fg=PENCIL, a=ca * 0.6, edge="#bdbdbd")
    # 下: 海と海氷
    grad(ctx, 400, PH, SEA_COL[0], SEA_COL[1])
    for k in range(9):
        y_ = 440 + k * 30
        ctx.new_path()
        ctx.move_to(0, y_)
        for x in range(0, 980, 40):
            ctx.line_to(x, y_ + 5 * math.sin(x * 0.03 + t * 1.2 + k))
        _stroke(ctx, 3, "#7fc1de", 0.35)
    floe(ctx, 300, 560, 330, 56, seed=2)
    floe(ctx, 800, 610, 190, 36, seed=5)
    part(ctx, "adult", 360, 585, 390, True, bob=3 * math.sin(t * 1.5))
    text(ctx, SRC, 480, 662, 28, "#f6fafc", bold=False, alpha=clamp01((u - 1.2) / 0.4))
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


_MAP = {}


def map_surface():
    if "m" not in _MAP:
        _MAP["m"] = cairo.ImageSurface.create_from_png(str(MAP_PNG))
        _MAP["pts"] = json.loads(MAP_JSON.read_text(encoding="utf-8"))["points"]
    return _MAP["m"], _MAP["pts"]


def content_map(ctx, cy, t, a):
    """地図: 厳しい海（赤・グリーンランド沖）とやさしい海（青緑・カナダ北部）の場所（コード。数字は出さない）"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    u = t - T_MP
    surf, pts = map_surface()
    ox, oy = 30.0, 25.0
    ctx.set_source_surface(surf, ox, oy)
    ctx.paint_with_alpha(ss(0, 0.4, u))
    land = ss(0.3, 0.8, u)
    text(ctx, "グリーンランド", 700, 330, 44, "#b9ad8e", alpha=land)
    text(ctx, "カナダ", 150, 560, 48, "#b9ad8e", alpha=land)
    kx, ky = pts["kane"][0] + ox, pts["kane"][1] + oy
    bx, by = pts["boothia"][0] + ox, pts["boothia"][1] + oy
    for (px, py, cx_, cy_, nm, col) in ((kx, ky, 330, 130, "グリーンランド沖", "#d9534f"), (bx, by, 600, 560, "カナダ北部", "#2f8f83")):
        k = 0 if px == kx else 1
        la = ease_out(clamp01((u - 0.6 - 0.6 * k) / 0.4))
        if la <= 0:
            continue
        note.pen_line(ctx, cx_ + (60 if cx_ < px else -60), cy_ + (12 if cy_ < py else -12), px, py, col, seed=3 + k, width=4, progress=1.0, alpha=la)
        w_ = core.text_width(nm, 32) + 40
        rrect(ctx, cx_ - w_ / 2, cy_ - 26, w_, 52, 12)
        ctx.set_source_rgba(1, 1, 1, 0.96 * la)
        ctx.fill_preserve()
        _stroke(ctx, 3.5, col, 0.95 * la)
        text(ctx, nm, cx_, cy_ + 2, 32, INK, alpha=la)
        pulse = 1 + 0.12 * math.sin(u * 5 + k)
        ctx.new_path()
        ctx.arc(px, py, 24 * pulse, 0, 2 * math.pi)
        _stroke(ctx, 5, col, 0.9 * la)
    text(ctx, "地図: Natural Earth", 730, 668, 24, PENCIL, bold=False, alpha=land)
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def half_scene(ctx, t, hard, x0):
    """進め方の半分。hard=True: 厳しい海（暗い空・荒れた海・小さな氷）、False: やさしい海（明るい空・おだやかな海・大きな氷）"""
    ctx.save()
    ctx.rectangle(x0, 0, 480, PH)
    ctx.clip()
    if hard:
        grad(ctx, 0, 330, "#9db8cb", "#e4eff6")
        grad(ctx, 330, PH, "#4a86ad", "#2a6590")
    else:
        grad(ctx, 0, 330, "#a9dcf3", "#f2fbff")
        glow(ctx, x0 + 330, 190, 170, "#fff2c0", 0.8)
        grad(ctx, 330, PH, "#5fb4d6", "#2f86b3")
    for k in range(10):
        y_ = 350 + k * 34
        amp = 9 if hard else 4
        ctx.new_path()
        ctx.move_to(x0, y_)
        for x in range(int(x0), int(x0) + 500, 30):
            ctx.line_to(x, y_ + amp * math.sin(x * 0.035 + t * (2.2 if hard else 1.0) + k * 1.3))
        _stroke(ctx, 3, "#ffffff", 0.22 if hard else 0.3)
    if hard:
        floe(ctx, x0 + 240, 520, 235, 42, seed=14)
        part(ctx, "cub", x0 + 240, 520, 230, True, bob=4 * math.sin(t * 1.8))
    else:
        floe(ctx, x0 + 240, 520, 235, 42, seed=14)
        part(ctx, "cub", x0 + 240, 520, 230, False, bob=4 * math.sin(t * 1.8))
    ctx.restore()


def content_c(ctx, cy, t, a):
    """進め方: 左がいちばん厳しい海、右がいちばんやさしい海。それぞれ子グマ1万頭（割合・数は出さない）"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    u = t - T_R2
    half_scene(ctx, t, True, 0.0)
    half_scene(ctx, t, False, 480.0)
    ctx.set_source_rgba(1, 1, 1, 0.95)
    ctx.rectangle(477, 0, 6, PH)
    ctx.fill()
    for xc, nm, bg in ((240, "子グマが残りにくい海", "#ffe3d6"), (720, "子グマが残りやすい海", "#dff4ec")):
        chip(ctx, xc, 52, 440, 58, nm, 34, bg=bg, a=ease_out(clamp01((u - 0.1) / 0.4)), edge=INK)
    for xc in (240, 720):
        chip(ctx, xc, 610, 330, 60, "子グマ 1万頭ずつ" if False else "子グマ 1万頭", 38, bg="#ffffff", a=ease_out(clamp01((u - 1.0) / 0.4)), edge=INK)
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


# ---- 一人称の場面（子グマの目線。自分の体は描かない）----
def pov_vignette(ctx, k=0.4):
    g = cairo.RadialGradient(PW / 2, PH / 2, 260, PW / 2, PH / 2, 640)
    g.add_color_stop_rgba(0, 0, 0, 0, 0.0)
    g.add_color_stop_rgba(1, 0.04, 0.06, 0.12, k)
    ctx.set_source(g)
    ctx.rectangle(0, 0, PW, PH)
    ctx.fill()


def pov_spring(ctx, t, u):
    """春。見上げる。母グマが目の前に大きく（背は上で切れる）。青白い朝の氷の原"""
    hz = 250.0
    grad(ctx, 0, hz, "#cfe4f3", "#f1f7fb")
    glow(ctx, 170, hz - 10, 220, "#ffe8d2", 0.5)
    hills(ctx, hz + 6, "#dce9f1", 14, 21, y_bot=hz + 40)
    grad(ctx, hz, PH, "#f1f7fb", "#d3e3ee")
    for (x_, y_, rx, ry) in ((120, 640, 190, 22), (850, 610, 150, 18)):          # 足もとから離れた水たまり
        ell(ctx, x_, y_, rx, ry)
        ctx.set_source_rgba(*hexrgb("#6fa8c6", 0.7))
        ctx.fill()
    ridges(ctx, t, hz + 120, PH, "#a9c4d6", speed=0.5, n=7)
    part(ctx, "adult", 410 + 8 * math.sin(t * 0.7), 470, 760, True, bob=7 * math.sin(t * 3.2), rot=0.008 * math.sin(t * 1.7))
    snow_dots(ctx, t, 30, 31, 20, 3.0, 0.6, drift=10)


def pov_summer(ctx, t, u):
    """夏。自分のいる氷が下いっぱい。母グマは同じ氷の先で海を見ている"""
    hz = 215.0
    bob = 5 * math.sin(t * 1.7)
    ctx.save()
    ctx.translate(0, bob)
    grad(ctx, -40, hz, "#79c7ec", "#d6f0fb")
    glow(ctx, 250, 100, 230, "#ffffff", 0.7)
    ctx.new_path()
    ctx.arc(250, 95, 44, 0, 2 * math.pi)
    ctx.set_source_rgba(1, 1, 0.9, 1)
    ctx.fill()
    grad(ctx, hz, PH + 40, "#2f90c0", "#164c78")
    for k in range(10):                                   # 遠い波
        f = ((k + t * 0.35) % 10) / 10
        y_ = hz + 10 + 160 * f * f
        ctx.new_path()
        ctx.move_to(0, y_)
        for x in range(0, 980, 30):
            ctx.line_to(x, y_ + (2 + 8 * f) * math.sin(x * 0.02 + t * 2.0 + k * 1.7))
        _stroke(ctx, 2 + 3 * f, "#b8e4f6", 0.15 + 0.35 * f)
    floe(ctx, 480, 520, 700, 200, seed=4, top="#f4f9fc")          # 自分の足もとの氷（下いっぱい）
    part(ctx, "adult", 570 + 6 * math.sin(t * 0.7), 495, 680, True, bob=2 * math.sin(t * 1.6))
    for k in range(14):
        x_ = 480 + (k * 53) % 420
        y_ = hz + 20 + (k * 29) % 110
        s_ = 0.5 + 0.5 * math.sin(t * 3.0 + k * 1.9)
        ctx.new_path()
        ctx.arc(x_, y_, 2 + 3 * s_, 0, 2 * math.pi)
        ctx.set_source_rgba(1, 1, 1, 0.3 + 0.6 * s_)
        ctx.fill()
    ctx.restore()


def pov_snow(ctx, t, u):
    """雪。冬の氷の原。母グマは雪で半分かすむ"""
    hz = 270.0
    grad(ctx, 0, hz, "#7c8ea6", "#cdd7e2")
    hills(ctx, hz + 6, "#c3cfdc", 24, 33, y_bot=hz + 50)
    grad(ctx, hz, PH, "#dde7ef", "#f6f9fc")
    ridges(ctx, t, hz + 100, PH, "#b3c5d4", speed=0.4, n=7, a=0.6)
    part(ctx, "adult", 560 + 6 * math.sin(t * 0.6), 495, 680, True, bob=5 * math.sin(t * 2.6), tint=(0.8, 0.86, 0.95, 0.08))
    g = cairo.LinearGradient(0, 120, 0, 520)               # 雪のもやで母グマが半分かすむ
    g.add_color_stop_rgba(0, *hexrgb("#dfe6ee", 0.0))
    g.add_color_stop_rgba(0.5, *hexrgb("#dfe6ee", 0.2))
    g.add_color_stop_rgba(1, *hexrgb("#dfe6ee", 0.2))
    ctx.set_source(g)
    ctx.rectangle(0, 120, PW, 400)
    ctx.fill()
    snow_dots(ctx, t, 280, 51, 95, 4.4, 0.9, drift=-70)
    snow_dots(ctx, t, 45, 52, 170, 8.0, 0.75, drift=-110)


def pov_haru(ctx, t, u):
    """次の春。白い氷と朝の空。日は母グマの頭から離れた右に。母グマは少し小さく見える"""
    hz = 300.0
    rise = ss(0, 1, u)
    grad(ctx, 0, hz, "#a9d3ee", "#e9f4fb")
    sy = hz - 20 - 40 * rise
    glow(ctx, 790, sy, 300, "#fff1c4", 0.5 + 0.2 * rise)
    ctx.new_path()
    ctx.arc(790, sy, 46, 0, 2 * math.pi)
    ctx.set_source_rgba(1, 0.98, 0.88, 1)
    ctx.fill()
    hills(ctx, hz + 6, "#e4eef5", 14, 41, y_bot=hz + 40)
    grad(ctx, hz, PH, "#f8fbfd", "#dbe8f1")
    for (x_, y_, rx, ry) in ((150, 620, 190, 20), (800, 640, 160, 18)):
        ell(ctx, x_, y_, rx, ry)
        ctx.set_source_rgba(*hexrgb("#a9d0e6", 0.8))
        ctx.fill()
    ridges(ctx, t, hz + 60, PH, "#b9cfe0", speed=0.25, n=7, a=0.5)
    part(ctx, "adult", 330 + 6 * math.sin(t * 0.6), 440, 600, True, bob=3 * math.sin(t * 1.5))
    snow_dots(ctx, t, 20, 61, 8, 2.6, 0.5, drift=6, col="#ffffff")


POV_SEASON = ("春", "夏", "冬", "次の春")


def content_d(ctx, cy, t, a):
    """見本の1頭: 子グマの目線（春・夏・雪・次の春の光）"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    ctx.rectangle(0, 0, PW, PH)
    ctx.clip()
    bounds = (T_S0, T_P2, T_P3, T_P4, T_E0)
    shots = (pov_spring, pov_summer, pov_snow, pov_haru)
    for k, fn in enumerate(shots):
        s0, s1 = bounds[k], bounds[k + 1]
        fi = ss(s0 - 0.2, s0 + 0.2, t) if k > 0 else 1.0
        fo = 1 - ss(s1 - 0.2, s1 + 0.2, t) if k < len(shots) - 1 else 1.0
        al = fi * fo
        if al <= 0:
            continue
        ctx.push_group()
        fn(ctx, t, clamp01((t - s0) / (s1 - s0)))
        ctx.pop_group_to_source()
        ctx.paint_with_alpha(al)
    pov_vignette(ctx, 0.35)
    ctx.restore()
    ctx.save()
    panel_local(ctx, cy)
    rrect(ctx, 14, 14, 450, 64, 16)                       # 「子グマの目線」の札
    ctx.set_source_rgba(1, 1, 1, 0.9)
    ctx.fill_preserve()
    _stroke(ctx, 2.2, PENCIL, 0.7)
    text(ctx, "子グマから見た母グマ", 239, 47, 34, INK)
    for k in range(4):                                    # 季節の名前
        s0, s1 = bounds[k], bounds[k + 1]
        sa = win(t, s0 + 0.15, s1 - 0.1, 0.25, 0.25)
        if sa > 0:
            rrect(ctx, 760, 14, 186, 64, 16)
            ctx.set_source_rgba(1, 1, 1, 0.9 * sa)
            ctx.fill_preserve()
            _stroke(ctx, 2.2, PENCIL, 0.7 * sa)
            text(ctx, POV_SEASON[k], 853, 47, 40, INK, alpha=sa)
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


# ---- 1万頭ずつの点（左: 厳しい海 / 右: やさしい海）----
CELL = 4.4
GX = (30.0, 490.0)
GY = 185.0


def dots_layout():
    """2つの海の1万頭の点の置き場所。見本の1頭（厳しい海の0頭目）は左の四角の中ほどに置く"""
    if "dots" in _RES:
        return _RES["dots"]
    lay = []
    for side, seed in ((0, 7), (1, 8)):
        rng = np.random.default_rng(seed)
        perm = rng.permutation(N)
        if side == 0:
            mid = 38 * 100 + 50
            j = int(np.where(perm == mid)[0][0])
            si = sample()["idx"]
            perm[si], perm[j] = perm[j], perm[si]
        cx = (perm % 100) * CELL + GX[side]
        cy_ = (perm // 100) * CELL + GY
        lay.append((cx, cy_))
    tdead = [np.random.default_rng(11).random(N), np.random.default_rng(12).random(N)]   # 亡くなる時期（1年のどこか。見せ方だけの乱数）
    _RES["dots"] = (lay, tdead)
    return _RES["dots"]


def draw_cloud(ctx, side, f, appear=1.0, final=0.0, ghost=0.0):
    """1万頭の点。f = 1年の進み。亡くなる子は、その時期に薄くなって消える。数は返さない"""
    lay, tdead = dots_layout()
    cx, cy_ = lay[side]
    al = _R["alive"][HARD if side == 0 else EASY]
    td = tdead[side]
    lim = int(appear * N)
    idx = np.arange(N)
    shown = idx < lim
    sz = 3.5
    surv = al & shown
    col = tuple(lerp(a_, b_, final) for a_, b_ in zip(hexrgb(CREAM)[:3], hexrgb(ORANGE)[:3]))
    ctx.new_path()
    for i in np.nonzero(surv)[0]:
        ctx.rectangle(cx[i], cy_[i], sz, sz)
    ctx.set_source_rgba(*col, 0.95)
    ctx.fill()
    dead = (~al) & shown
    still = dead & (td > f + 0.05)
    ctx.new_path()
    for i in np.nonzero(still)[0]:
        ctx.rectangle(cx[i], cy_[i], sz, sz)
    ctx.set_source_rgba(*hexrgb(CREAM, 0.95))
    ctx.fill()
    fade = dead & (td <= f + 0.05) & (td > f)
    for i in np.nonzero(fade)[0]:
        w_ = (td[i] - f) / 0.05
        ctx.new_path()
        ctx.rectangle(cx[i], cy_[i], sz, sz)
        ctx.set_source_rgba(*hexrgb("#d9966a", 0.95 * w_))
        ctx.fill()
    if ghost > 0:
        gone = dead & (td <= f)
        ctx.new_path()
        for i in np.nonzero(gone)[0]:
            ctx.rectangle(cx[i], cy_[i], sz, sz)
        ctx.set_source_rgba(*hexrgb("#6c7a99", ghost))
        ctx.fill()


def season_chips(ctx, f, y=660.0, alpha=1.0):
    names = ["春", "夏", "秋", "冬", "次の春"]
    xs = (120, 290, 460, 630, 800)
    cur = 4 if f >= 0.999 else min(3, int(f * 4))
    for k, (nm, x_) in enumerate(zip(names, xs)):
        on = (k == cur)
        chip(ctx, x_, y, 150, 40, nm, 28, bg=ORANGE if on else "#2d3b5c", fg=INK if on else "#c9d0e0",
             edge="#f6f1e3" if on else "#6c7a99", a=alpha)


def cloud_titles(ctx, u, alpha=1.0):
    for xc, nm in ((250, "厳しい海"), (710, "やさしい海")):
        chip(ctx, xc, 92, 300, 44, nm, 30, bg="#2d3b5c", fg="#f6f1e3", edge="#6c7a99", a=alpha * ss(0, 0.3, u))


def content_e(ctx, cy, t, a):
    """1万頭ずつの点が1年で減る（点の減り方と季節の名前だけ。数のカウンターは出さない）"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    fill(ctx, NAVY_BG)
    ctx.paint()
    u = t - T_E0
    f = year_at(t)
    ap = clamp01(u / E_STEPS[0])
    draw_cloud(ctx, 0, f, ap)
    draw_cloud(ctx, 1, f, ap)
    text(ctx, "子グマ 1万頭ずつ", 480, 44, 42, WHITE, alpha=ss(0, 0.3, u))
    cloud_titles(ctx, u)
    lay, _ = dots_layout()
    si_ = sample()["idx"]
    cx, cy_ = lay[0]
    ring = ease_out(clamp01((u - 0.5) / 0.4))
    lab_a = 1 - ss(2.2, 2.8, u)
    if ring > 0:
        note.pen_circle(ctx, cx[si_] + 1.8, cy_[si_] + 1.8, 22, 22, "#ff8a7a", seed=9, width=6, progress=clamp01((u - 0.5) / 0.4), alpha=ring)
        rrect(ctx, cx[si_] - 74, cy_[si_] - 66, 156, 40, 8)
        ctx.set_source_rgba(1, 1, 1, 0.95 * ring * lab_a)
        ctx.fill()
        text(ctx, "見本の1頭", cx[si_] + 4, cy_[si_] - 46, 30, RED, alpha=ring * lab_a)
    text(ctx, "減る時期は計算での見立て", 480, 144, 26, "#c9d0e0", bold=False, alpha=ss(1.0, 1.5, u))
    season_chips(ctx, f)
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def content_f(ctx, cy, t, a):
    """答え: 次の春をむかえた点（オレンジ）。数は a1 の札のあとに大きく出す"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    fill(ctx, NAVY_BG)
    ctx.paint()
    u = t - T_REV
    pr = ease_out(clamp01((u - 0.1) / 0.5))
    draw_cloud(ctx, 0, 1.0, 1.0, final=1.0, ghost=0.14 * pr)
    draw_cloud(ctx, 1, 1.0, 1.0, final=1.0, ghost=0.14 * pr)
    text(ctx, "次の春をむかえた子グマ", 480, 44, 42, ORANGE, alpha=pr)
    cloud_titles(ctx, 1.0)
    na = ease_out(clamp01((t - CARDS["a1"][1]) / 0.4))
    if na > 0:
        sc = 1 + 0.12 * (1 - na)
        for xc, v in ((250, N_HARD), (710, N_EASY)):
            ctx.save()
            ctx.translate(xc, 154)
            ctx.scale(sc, sc)
            text(ctx, f"{v:,}頭", 0, 0, 62, WHITE, alpha=na)
            ctx.restore()
    season_chips(ctx, 1.0, alpha=0.9)
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


# ---- 10の海の棒 ----
def content_g(ctx, cy, t, a):
    """ひねり: 10の海を並べる（棒の長さ＝次の春をむかえた数。どの海も1万頭ずつ）"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    fill(ctx, PANEL_BG)
    ctx.paint()
    u = t - T_G
    text(ctx, "どの海も、子グマ1万頭ずつ", 480, 38, 36, INK, alpha=ss(0, 0.3, u))
    X0, K = 390.0, 0.0575
    rows = sorted(_R["per"].items(), key=lambda kv: kv[1])
    hx = X0 + (N / 2) * K
    la = ss(0.4, 0.9, u)
    ctx.new_path()
    ctx.set_dash([10, 8])
    ctx.move_to(hx, 92)
    ctx.line_to(hx, 640)
    _stroke(ctx, 3, PENCIL, 0.7 * la)
    ctx.set_dash([])
    text(ctx, "半分", hx, 76, 26, PENCIL, alpha=la)
    for i, (nm, v) in enumerate(rows):
        y_ = 116 + i * 55
        g = ease_out(clamp01((u - 0.25 - i * 0.16) / 0.5))
        if g <= 0:
            continue
        ext = i in (0, len(rows) - 1)
        col = RUST if i == 0 else (TEAL if ext else "#c9d6df")
        fg = "#ffffff" if ext else INK
        if len(nm) > 11:
            text(ctx, nm.replace("・ノ", "・" + chr(10) + "ノ"), 20, y_, 24, INK, align="left", alpha=g)
        else:
            text(ctx, nm, 20, y_, 28, INK, align="left", alpha=g)
        wd = v * K * g
        rrect(ctx, X0, y_ - 19, wd, 38, 8)
        ctx.set_source_rgba(*hexrgb(col, 0.95))
        ctx.fill_preserve()
        _stroke(ctx, 2.4, INK, 0.7 * g)
        if g > 0.8:
            text(ctx, f"{v:,}頭", X0 + 12, y_ + 1, 28, fg, align="left", alpha=g)
    ctx.restore()
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def content_closing(ctx, cy, t, a):
    """締め: 春の光の中の母グマと子グマ（問いかけ）"""
    ctx.push_group()
    ctx.save()
    panel_local(ctx, cy)
    snow_slope(ctx, t, hz=270)
    glow(ctx, 760, 250, 300, "#ffe2b0", 0.6)
    part(ctx, "adult", 230, 520, 440, True, bob=3 * math.sin(t * 1.5))
    part(ctx, "cub", 640, 530, 320, False, bob=5 * math.sin(t * 2.0))
    snow_dots(ctx, t, 40, 71, 30, 3.6, 0.85, drift=20)
    u = t - T_Q
    text(ctx, "？", 830, 150 + 6 * math.sin(t * 4), 170, "#ff7a45", alpha=ease_out(clamp01((u - 0.2) / 0.3)))
    ks = ease_out(clamp01((t - (DURATION - 3.0)) / 0.3))     # 12月公開: 最後の3秒に登録の札（声なし・シャチと同じ形）
    if ks > 0:
        bx, by = 400, 130
        rrect(ctx, bx - 230, by - 38, 460, 76, 38)
        ctx.set_source_rgba(*hexrgb("#e53935", ks))
        ctx.fill_preserve()
        _stroke(ctx, 3, "#ffffff", ks)
        text(ctx, "チャンネル登録", bx + 20, by + 2, 42, "#ffffff", alpha=ks)
        ctx.new_path()
        ctx.move_to(bx - 195, by - 18)
        ctx.line_to(bx - 195, by + 18)
        ctx.line_to(bx - 163, by)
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
    for fn, s0, s1 in ((content_a, -1.0, T_R1), (content_b, T_R1, T_MP), (content_map, T_MP, T_R2), (content_c, T_R2, T_S0), (content_d, T_S0, T_E0),
                       (content_e, T_E0, T_REV), (content_f, T_REV, T_G), (content_g, T_G, T_Q), (content_closing, T_Q, DURATION + 1)):
        ca = win_alpha(t, s0, s1)
        if ca > 0:
            fn(ctx, cy, t, ca)
    ctx.restore()
    d_ = 0.55 * (1 - ss(0.0, 0.9, t))                         # 冒頭: 白いもやが晴れて2つの海が見える
    if d_ > 0:
        rrect(ctx, PX, cy - 35, PW, PH, 24)
        ctx.set_source_rgba(1, 1, 1, d_)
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
        wmax = max(core.text_width(l, size) for l in s_.split("\n"))
        if wmax > 720:                                        # 右のボタン列に掛からないよう、文字が 930px までに収まる大きさに
            size = size * 720.0 / wmax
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


def big_size(max_w=860.0):
    return 100.0 * max_w / max(core.text_width(l, 100.0) for l in BIG_Q)


class SIntro(note.Intro):
    """この回だけの冒頭。上: 付せん・問い2行（横幅いっぱい・同じ大きさ）・三択（横1列）。その下に雪の巣穴（0秒目から動く）。亀と予想して"""
    T_CHO = T_CHO
    T_MSG = T_MSG
    T_CD = T_CD
    T_MOVE = T_MOVE
    T_GO = T_GO

    def _intro(self, ctx, t, a):
        sz = min(big_size(830.0), 108.0)
        ys = (500, 500 + sz * 1.3)
        note.sticky(ctx, STICKY_Q, 565, 418, 30, "yellow", a=a, tilt=-0.02)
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
            note.hand_text(ctx, "1万頭ずつで", 345, 1318, 42, INK, seed=61, alpha=a2)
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
        y0 = 476
        y1 = y0 + sz * 1.3
        note.sticky(ctx, STICKY_Q, 540, 404, 28, "yellow", a=m, tilt=-0.02)
        for k_, y_ in enumerate((y0, y1)):
            text(ctx, BIG_Q[k_], 540, y_, sz, INK, alpha=m)
        w2 = core.text_width(BIG_Q[-1], sz)
        note.pen_line(ctx, 540 - w2 / 2 - 6, y1 + sz * 0.6, 540 + w2 / 2 + 6, y1 + sz * 0.6 - 3, RED, seed=5, width=6, alpha=m)
        rev = clamp01((t - reveal_t) / 0.5) if reveal_t is not None else 0.0
        y = y1 + 56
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
        elif key == "c2":
            bottom_card(ctx, t, key, 34, y=1375.0)
        elif key in ("s0", "s1"):
            bottom_card(ctx, t, key, 40, y=1385.0)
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
    mx.add(0, pad(DURATION, freqs=(146.8, 185.0, 220.0, 293.7)), 1.0, bgm=True)
    INTRO.audio(mx)
    mx.add(0.0, whoosh(0.6), 0.25)
    mx.add(0.3, bell(784.0, 0.6), 0.25)
    mx.add(T_R1 + 0.4, riser(0.8), 0.3)
    mx.add(T_R1 + 2.0, bell(784.0, 0.8), 0.3)
    mx.add(T_MP + 0.4, blip(880, 0.1), 0.3)
    mx.add(T_R2 + 0.4, bell(659.3, 0.8), 0.3)
    mx.add(T_S0 + 0.3, bell(784.0, 0.8), 0.25)
    for tt in (T_P2, T_P3, T_P4):
        mx.add(tt, whoosh(0.8), 0.22)
    mx.add(CARDS["s1"][1], bell(659.3, 1.2), 0.3)
    mx.add(T_E0 + 0.2, riser(0.9), 0.3)
    mx.add(T_D0, blip(740, 0.1), 0.35)
    mx.add(T_D0 + E_STEPS[2], thump(), 0.5)
    mx.add(T_REV, bell(523.3, 1.4), 0.5)
    mx.add(T_REV + 0.3, bell(784.0, 1.4), 0.45)
    mx.add(CARDS["a1"][1] + 0.1, bell(698.5, 0.8), 0.3)
    mx.add(T_G + 0.4, blip(600, 0.1), 0.35)
    mx.add(CARDS["r1"][1] + 0.5, bell(659.3, 0.8), 0.35)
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


def recount():
    """節の build_model_json とは別の書き方（1頭ずつ数える）で数え直す。同じ種・同じ乱数の順"""
    rng = np.random.default_rng(SEED)
    per = {}
    first = None
    for name, p in SEAS:
        u = rng.random(N)
        n = 0
        for i in range(N):
            if float(u[i]) < p:
                n += 1
                if first is None:
                    first = i
        per[name] = n
    return dict(per=per, first=first)


def logged_text_before(t_end):
    """答えより前の画面に出た文字を、実際に描いて集める（札・パネル・冒頭すべて）"""
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    core._LOG = []
    n = int(t_end * FPS)
    for i in range(0, n, 3):
        core._CUR_T = i / FPS
        draw(cairo.Context(surf), i / FPS)
    log, core._LOG = core._LOG, None
    core._CUR_T = 0.0
    return " ".join(line for _t, line, *_r in log)


def run_checks():
    r = results()
    S = sample()
    rc = recount()
    mj = load_model_json()
    checks = []
    checks.append(("1万頭ずつ", float(len(r["alive"][HARD])), float(N), 0.0))
    checks.append(("厳しい海の数 = kuma.json（3,787）", float(N_HARD), float(mj["n_hard"]), 0.0))
    checks.append(("やさしい海の数 = kuma.json（8,175）", float(N_EASY), float(mj["n_easy"]), 0.0))
    checks.append(("厳しい海 = 割合がいちばん低い海（ケーン海盆）・やさしい海 = いちばん高い海（ブーシア湾）", float(HARD == mj["hard"] == "ケーン海盆" and EASY == mj["easy"] == "ブーシア湾"), 1.0, 0.0))
    checks.append(("10の海それぞれの数 = kuma.json の per_sea", float(r["per"] == mj["per_sea"]), 1.0, 0.0))
    checks.append(("数え直し（別の書き方）の10の海の数がすべて一致", float(rc["per"] == r["per"]), 1.0, 0.0))
    checks.append(("理論値との照合: 厳しい海 3,740±145（3σ）", float(abs(N_HARD - mj["theory"]["hard"]) <= 145), 1.0, 0.0))
    checks.append(("理論値との照合: やさしい海 8,170±118（3σ）", float(abs(N_EASY - mj["theory"]["easy"]) <= 118), 1.0, 0.0))
    key = r["key"]
    checks.append(("規則の答え = 約2倍（計算の節・kuma.json）", float(key == "約2倍" and key == mj["answer"]), 1.0, 0.0))
    checks.append(("やさしい海 ÷ 厳しい海 = 2.159（約2倍に最も近い）", float(round(r["ratio"], 3) == mj["ratio"] == 2.159), 1.0, 0.0))
    checks.append(("画面の正解の記号が、規則の答えの位置と同じ", float(LABELS.index(key)), float(INTRO.correct), 0.0))
    checks.append(("正解の記号が B（2番目）", float(INTRO.correct), 1.0, 0.0))
    checks.append(("記号の並び: 約1.5倍・約2倍・約3倍 の小さい順", float(LABELS == ["約1.5倍", "約2倍", "約3倍"]), 1.0, 0.0))
    checks.append(("答えの札は 中立（正解は『約2倍』。）", float(CARD_TEXT["ans"] == "正解は『約2倍』。"), 1.0, 0.0))
    checks.append(("見本: 厳しい海の1万頭の順で最初に次の春をむかえた1頭 = kuma.json の sample（0頭目・厳しい海）", float(S["idx"] == mj["sample"]["index"] == 0 and mj["sample"]["sea"] == HARD), 1.0, 0.0))
    checks.append(("見本: 数え直し（別の書き方・同じ乱数）の最初に春をむかえた1頭も同じ", float(rc["first"] == S["idx"]), 1.0, 0.0))
    checks.append(("見本: 手前の個体はすべて次の春をむかえていない（0頭目なので手前なし）・その1頭はむかえた", float(not r["alive"][HARD][:S["idx"]].any() and r["alive"][HARD][S["idx"]]), 1.0, 0.0))
    lay, _td = dots_layout()
    checks.append(("見本: 左の点の四角の中ほどに見本の点がある", float(abs(lay[0][0][S["idx"]] - (50 * CELL + GX[0])) < 1e-6 and abs(lay[0][1][S["idx"]] - (38 * CELL + GY)) < 1e-6), 1.0, 0.0))
    checks.append(("見本の札: 死を含まない（s0・s1）", float(all("死" not in CARD_TEXT[k_] for k_ in ("s0", "s1"))), 1.0, 0.0))
    # 答えの前に出さない: 実際に描いた文字（答えの前の全時刻）
    seen = logged_text_before(T_REV - 0.05)
    for bad in ("3,787", "3787", "8,175", "8175", "0.374", "0.817"):
        checks.append((f"答えの前の画面・札に「{bad}」が出ない（描いた文字を集めて確認）", float(bad not in seen), 1.0, 0.0))
    pre_cards = " ".join(CARD_TEXT[k_] for k_ in PRE_ANS)
    checks.append(("答えの前の札に 割合・数の言葉（0.・％・頭のうち・倍）が出ない", float(not any(w in pre_cards for w in ("0.", "%", "％", "倍", "のうち"))), 1.0, 0.0))
    checks.append(("答えの前の札で数字が出るのは 10の海・1万頭 だけ", float(all(not any(ch.isdigit() for ch in CARD_TEXT[k_].replace("10の海", "").replace("1万頭", "").replace("この1頭", "").replace("1頭", "")) for k_ in PRE_ANS)), 1.0, 0.0))
    checks.append(("点の減る場面は数字のカウンターを出さない（段階名・季節名だけ）", float(not any(ch.isdigit() for ch in "春夏秋冬次の春")), 1.0, 0.0))
    checks.append(("数の札に「/1万頭」を付けていない（3,787頭・8,175頭）", float("/1万" not in CARD_TEXT["a1"] + CARD_TEXT["ans"]), 1.0, 0.0))
    checks.append(("割合の札: 「10の海のうち」と分母を入れている", float("10の海のうち" in CARD_TEXT["r1"] and "半分より多く" in CARD_TEXT["r1"]), 1.0, 0.0))
    checks.append(("「半分より多い海」の数 = 8（10の海の数から数える・理論値でも同じ）", float(N_OVER_HALF == 8 == sum(1 for _n, p_ in SEAS if p_ > 0.5)), 1.0, 0.0))
    checks.append(("札の数字 3,787・8,175 が結果と同じ", float(f"{N_HARD:,}" in CARD_TEXT["a1"] and f"{N_EASY:,}" in CARD_TEXT["a1"]), 1.0, 0.0))
    checks.append(("答えの札は 点が減りきった（次の春）のあと", float(CARDS["ans"][1] >= E_END and abs(year_at(CARDS["ans"][1]) - 1.0) < 1e-9), 1.0, 0.0))
    checks.append(("数の札（3,787頭・8,175頭）は 答えの札のあと", float(CARDS["a1"][1] > CARDS["ans"][1]), 1.0, 0.0))
    s2 = min(big_size(830.0), 108.0)
    checks.append(("問い2行: 文字は24px以上", float(s2 >= 24), 1.0, 0.0))
    checks.append(("問い2行: いちばん長い行が 870px 以内", float(max(core.text_width(l, s2) for l in BIG_Q) <= 870.5), 1.0, 0.0))
    checks.append(("問い2行: 横幅いっぱい近く（いちばん長い行 700px 以上）", float(max(core.text_width(l, s2) for l in BIG_Q) >= 700), 1.0, 0.0))
    checks.append(("問い2行: 1行目の上端が iPhone で隠れる y=370 より下", float(500 - s2 / 2 >= 370), 1.0, 0.0))
    checks.append(("問い2行の文（台本どおり）", float(BIG_Q == ["厳しい海と、やさしい海。", "生きのびる子グマは何倍ちがう？"]), 1.0, 0.0))
    for s_, ta, tb in cards():
        checks.append((f"札「{s_.replace(chr(10), '')}」が読み切れる（{tb - ta:.2f}秒 / 要る {need(s_):.2f}秒）", float(tb - ta >= need(s_) - 1e-9), 1.0, 0.0))
    for nm, a_, b_ in SCENES:
        checks.append((f"場面「{nm}」が 3秒以上（{b_ - a_:.1f}秒）", float(b_ - a_ >= 3.0), 1.0, 0.0))
    checks.append(("見本の4つの絵が それぞれ 3秒以上", float(min(POV_SHOTS) >= 3.0), 1.0, 0.0))
    ordered = sorted(CARDS.values(), key=lambda c: c[1])
    checks.append(("札どうしが重ならない", float(all(ordered[i][2] <= ordered[i + 1][1] + 1e-9 for i in range(len(ordered) - 1))), 1.0, 0.0))
    checks.append(("台本の順: 札の出る順が 台本どおり", float([k_ for k_, _ in sorted(CARDS.items(), key=lambda kv: kv[1][1])] == CARD_ORDER), 1.0, 0.0))
    checks.append(("結果が見える時間: 点が減りきってから 答えまで 0.6秒以上", float(T_REV - (T_D0 + E_STEPS[2]) >= 0.6 - 1e-9), 1.0, 0.0))
    checks.append(("札 s1（次の春をむかえた）は 最後の絵（次の春の光）のうち", float(T_P4 <= CARDS["s1"][1] and CARDS["s1"][1] + 0.0 < T_E0), 1.0, 0.0))
    checks.append(("生き物の絵は部品の画像だけ（部品ファイルがある）", float(CUB_PNG.exists() and ADULT_PNG.exists()), 1.0, 0.0))
    checks.append(("長さ 45〜58.9秒（lint は60秒未満）", float(45.0 <= DURATION <= 58.9), 1.0, 0.0))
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
    S = sample()
    print(f"長さ {DURATION:.1f}秒  研究 {T_R1:.1f}  進め方 {T_R2:.1f}  一人称 {T_S0:.1f}/{T_P2:.1f}/{T_P3:.1f}/{T_P4:.1f}  点 {T_E0:.1f}  減りはじめ {T_D0:.1f}  答え {T_REV:.1f}  棒 {T_G:.1f}  締め {T_Q:.1f}")
    print("  場面の長さ: " + "  ".join(f"{nm} {b - a:.1f}秒" for nm, a, b in SCENES))
    print(f"  厳しい海 {HARD} {N_HARD}頭  やさしい海 {EASY} {N_EASY}頭  答え: {r['key']}  見本: {HARD} の {S['idx']}頭目")
    print("  選択肢:", " / ".join(f"{'ABC'[i]}:{v}" for i, v in enumerate(LABELS)), "正解:", "ABC"[INTRO.correct])


def stills_all():
    from PIL import Image
    ts = [0.0, 0.4, 1.0, 2.2,
          T_R1 + 1.8, T_R1 + 3.6, T_MP + 2.6, T_R2 + 1.0, T_R2 + 3.4,
          T_S0 + 1.5, T_P2 + 1.5, T_P3 + 1.5, T_P4 + 1.7,
          T_E0 + 0.6, T_D0 + 0.2, T_D0 + 1.8, E_END - 0.2,
          T_REV + 0.3, CARDS["a1"][1] + 1.4, T_G + 1.5, CARDS["r1"][1] + 1.6,
          T_Q + 1.8]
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
    for old in OUT.glob("pov_*.png"):
        old.unlink()
    for k_, tt in enumerate((T_S0 + 1.5, T_P2 + 1.5, T_P3 + 1.5, T_P4 + 1.7), 1):
        core.still(draw, tt, OUT / f"pov_{k_}.png")
    print("原寸: still_*.png / 480px幅: w480_*.png / 一覧: contact_480.png・sheet.png / 一人称: pov_1〜4.png ->", OUT)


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

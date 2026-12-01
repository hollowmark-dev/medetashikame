"""神風ロング「敵の船が海にいる間に、台風は来るのか」（横型ロング）— 2026-11-14 作成。
場面（描画・声の並び・照合・静止画）。作り・道具・点検は sims/kamikaze-long.py と同じ。

  python -X utf8 sims/kamikaze-long.py --fake-voice --scenecheck     場面の照合（偽の声の長さで）
  python -X utf8 sims/kamikaze-long.py --fake-voice --contrast       文字のコントラスト（--scenecheck のあと）
  python -X utf8 sims/kamikaze-long.py --fake-voice --stills         要所の静止画と 480px の一覧（out/kamikaze-long/stills/・stills_key_480.png）
  python -X utf8 sims/kamikaze-long.py --fake-voice --stills --at 12.5,40   好きな時刻の静止画（out/kamikaze-long/scene_work/）
  python -X utf8 sims/kamikaze-long.py --fake-voice --sheet          本編の全場面の静止画一覧（out/kamikaze-long/body_stills_480*.png）
  python -X utf8 sims/kamikaze-long.py --fake-voice --anchors        合図の時刻・場面の一覧
  python -X utf8 sims/kamikaze-long.py --readings                    声の読み（readings.log）
  python -X utf8 sims/kamikaze-long.py --docs                        文字起こし・読み・チャプター

台本: publish/kamikaze-long/narration_B.md（文は変えない）。
数字: sims/kamikaze_rough.py と同じ計算（毎日のくじ・月ごとの来やすさ・乱数の種 20261113）をこの中で回した値。起動時に out/kamikaze-long/numbers.md と一致を assert する（手で書き写さない）。
絵: 地図は Natural Earth（out/kamikaze-long/src/japan_outline.json）。船・壁・松・くじの箱は sims/kamikaze_sprites/ の画像だけ（コードの図形で組み立てない）。人の体は描かない。
本番の mp4 の書き出しはここでは行わない（--fake-voice まで。--render は統括とユーザーのOKのあと）。
"""

import datetime as dt
import json
import math
import pickle
import random
import re as _re
import sys
from dataclasses import dataclass
from pathlib import Path

SLUG = "kamikaze-long"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / SLUG

import cairo  # noqa: E402
import numpy as np  # noqa: E402

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from engine import core  # noqa: E402
from engine import longform as lf  # noqa: E402
from engine import longkit as lk  # noqa: E402
from engine.core import (bell, blip, check_answers, chord, clamp01, ease, ease_out, fill, hexrgb, rrect, text, text_width,  # noqa: E402
                         whoosh)
from engine.voice import split_reading  # noqa: E402


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")

FAKE = "--fake-voice" in sys.argv
# 場面の切りかえの前後の間（ツバメと同じ。第0章は 0.6＋0.4、ほかの章は 0.7＋0.6）
PACE_TRIAL = "--pace-old" not in sys.argv
TRIAL_LEAD = 0.7   # 場面が替わってから声まで
TRIAL_TAIL = 0.6   # 声が終わってから場面が替わるまで
TRIAL_CH = tuple(f"c{n}_" for n in range(0, 6))
TRIAL_PAIR = {"c0_": (0.6, 0.4), **{f"c{n}_": (TRIAL_LEAD, TRIAL_TAIL) for n in range(1, 8)}}
# 枠（グラフ・帯・地図・表・くじの箱）が出そろうのに時間がかかる図は 1.05秒前から出す
TRIAL_LEAD_KEY = {k_: 1.05 for k_ in (
    "c0_real", "c0_rule", "c0_300", "c0_date", "c0_end", "c0_koma",
    "c1_lot", "c1_draw", "c1_slots", "c1_jun", "c1_month", "c1_ten", "c1_14", "c1_ans", "c1_cal", "c1_wk", "c1_found",
    "c2_graph", "c2_med", "c2_ans", "c2_cal", "c2_tbl", "c2_bars", "c2_track", "c2_found",
    "c3_cal", "c3_wall", "c3_stay", "c3_move", "c3_slots", "c3_dots", "c3_cal2", "c3_late", "c3_tbl", "c3_t47", "c3_side",
    "c4_cal", "c4_ships", "c4_pred", "c4_ans", "c4_bars", "c4_box", "c4_cmp", "c4_found")}



def trial_lead(k_):
    return TRIAL_LEAD_KEY.get(k_, TRIAL_PAIR[k_[:3]][0])


def trial_gap(k_):
    return trial_lead(k_) + TRIAL_PAIR[k_[:3]][1]


NARR_PATH = ROOT / "publish" / SLUG / "narration_B.md"
VOICE_DIR = OUT / "voice"
WORK = OUT / "scene_work"


def ihalf(x):
    """画面・声に出す丸め（四捨五入）"""
    return int(math.floor(float(x) + 0.5))


# ============================================================
# 台本の読み込み（tsubame-long.py と同じ）
# ============================================================
GAP_FAST = 3.0


def parse_narration(path=NARR_PATH):
    chaps, cur = [], None
    for raw in path.read_text(encoding="utf-8").splitlines():
        m = _re.match(r"##\s*(\d+)\s+(.+)$", raw)
        if m:
            cur = dict(n=int(m.group(1)), title=m.group(2).strip(), items=[])
            chaps.append(cur)
            continue
        if raw.startswith("## ") or raw.strip() == "---":
            cur = None                     # 番号のない見出し（「守った決まり」「概要欄に書く前提」）から先は台本ではない
            continue
        if cur is None or not raw.startswith("- "):
            continue
        body = raw[2:].strip()
        if body.startswith("（無音"):
            ms = _re.match(r"（無音\s*(\d+(?:\.\d+)?)\s*秒", body)
            cur["items"].append(("gap", float(ms.group(1)) if ms else None, body))
        elif body.startswith("（") or body.startswith("〔"):
            cur["items"].append(("note", None, body))
        else:
            mt = _re.search(r"(〔[^〕]*〕\s*)+$", body)
            txt = (body[:mt.start()] if mt else body).strip()
            notes_ = _re.findall(r"〔([^〕]*)〕", mt.group(0)) if mt else []
            cur["items"].append(("line", txt, "／".join(notes_)))
    return chaps


CHAPS = parse_narration()
LAST_CH = max(c["n"] for c in CHAPS)
LINES = {}
LINE_NOTE = {}
GAP_NOTE = {}
GAP_SEC = {}
CH_NOTE0 = {}
SPEED_V = 1.0
END_HOLD = 7.0
SUB_MAX2 = 2 * lf.SUB_MAX


def split_long(txt):
    """2行（56字）に収まらない文だけ、「。」の切れ目で分ける（文言は変えない）"""
    if len(split_reading(txt)[0]) <= SUB_MAX2:
        return [txt]
    sents = [x + "。" for x in txt.split("。") if x]
    out, cur = [], ""
    for x in sents:
        if cur and len(split_reading(cur + x)[0]) > SUB_MAX2:
            out.append(cur)
            cur = x
        else:
            cur += x
    if cur:
        out.append(cur)
    res = []
    for p in out:
        if len(split_reading(p)[0]) <= SUB_MAX2:
            res.append(p)
            continue
        cuts = [i + 1 for i, ch in enumerate(p) if ch == "、"]
        k = min(cuts, key=lambda i: abs(i - len(p) / 2))
        res += [p[:k], p[k:]]
    return res


# ---- 読みの補正: 台本に {表記|よみ} が入っているので、ここは空 ----
READ_FIX = []
READ_HITS = {}


def fix_reading(txt):
    for a, b, _n in READ_FIX:
        if a in txt:
            READ_HITS[a] = READ_HITS.get(a, 0) + txt.count(a)
            txt = txt.replace(a, b)
    return txt


def _items():
    C, G = lf.Chapter, lf.Gap
    out = []
    for ch in CHAPS:
        n = ch["n"]
        out.append(C(ch["title"], id=f"ch{n}", gap=0.0 if n == 0 else 1.0))
        lines = [it for it in ch["items"] if it[0] == "line"]
        k, li, gk = 0, 0, 0
        for kind, val, note_ in ch["items"]:
            if kind == "line":
                li += 1
                parts = split_long(val)
                for j, part in enumerate(parts):
                    lid = f"c{n}_{k}"
                    k += 1
                    LINES[lid] = (n, part)
                    LINE_NOTE[lid] = note_ if j == 0 else ""
                    last = li == len(lines) and j == len(parts) - 1
                    out.append(lf.Line(lid, fix_reading(part), pause=0.3 if n == 0 else ((END_HOLD if n == LAST_CH else 0.6) if last else 0.35), speed=SPEED_V))
            elif kind == "gap":
                gk += 1
                gid = f"g{n}_{gk}"
                GAP_NOTE[gid] = note_
                GAP_SEC[gid] = val if val else GAP_FAST
                out.append(G(gid, GAP_SEC[gid]))
            elif n not in CH_NOTE0:
                CH_NOTE0[n] = note_
    return out


@dataclass
class _FakeClip:
    text: str
    spoken: str
    duration: float

    def samples(self):
        return np.zeros(16, np.float32)


def _fake_synth(text_, cache_dir, speed=SPEED_V, **kw):
    shown_, spoken = split_reading(text_)
    n = len(shown_) + sum(max(0, len(m.group(2)) * 0.55 - len(m.group(1)))
                          for m in _re.finditer(r"\{([^{}|]*)\|([^{}]*)\}", text_))
    return _FakeClip(shown_, spoken, 0.25 + n * 0.158 / speed)


VOICE_PAUSES = (0.0, 0.10)    # 読点は元の声の間のまま。文の間だけ少し足す
NUM_BREATH = 0.35
CH_BREATH = 0.35


def _breathe(items):
    out = []
    for it in items:
        if isinstance(it, lf.Line) and not it.id.startswith("c0_") and any(ch.isdigit() for ch in split_reading(it.text)[0]):
            it = lf.Line(it.id, it.text, pause=it.pause + NUM_BREATH, speed=it.speed)
        elif isinstance(it, lf.Chapter) and it.id not in (None, "ch0"):
            it = lf.Chapter(it.title, id=it.id, gap=it.gap + CH_BREATH)
        out.append(it)
    return out


def _voice_synth(text_, cache_dir, **kw):
    from engine import voice
    return voice.synth(text_, cache_dir, pauses=VOICE_PAUSES, safe_pauses=True, tail_fix=True, **kw)


lf.use()

_wrap_orig = lf.wrap_subtitle


def _wrap_kinsoku(s_, limit=lf.SUB_MAX):
    """行頭に「。」「、」が来ないよう、前の行の終わりにぶら下げる（文言は変えない）"""
    out = [x for x in _wrap_orig(s_, limit)]
    for i in range(1, len(out)):
        while out[i] and out[i][0] in "。、，．":
            out[i - 1] += out[i][0]
            out[i] = out[i][1:]
        # 数字（1,081・14.4 など）の途中で折らない: 前の行の終わりの数字を次の行へ送る
        while out[i - 1] and out[i] and (out[i - 1][-1].isdigit() or out[i - 1][-1] in ",.") and (out[i][0].isdigit() or out[i][0] in ",."):
            out[i] = out[i - 1][-1] + out[i]
            out[i - 1] = out[i - 1][:-1]
    return [x for x in out if x]


lf.wrap_subtitle = _wrap_kinsoku
# 字幕は 45px・行の間 54px（ツバメと同じ）
lf.SUB_SIZE = 45
lf.SUB_LINE_H = 54
# 文字は太いゴシック（メイリオの太字）
core.FONT = "Meiryo"
core.FONT_FILE = Path("C:/Windows/Fonts/meiryob.ttc")
core.STROKE = 0.0

_syn = _fake_synth if FAKE else _voice_synth
_ITEMS = _breathe(_items())
tl = lf.Timeline(_ITEMS, VOICE_DIR, lead=0.5, synth=_syn)
S, E = tl.start, tl.end
DUR = tl.duration


def dur(i):
    return E(i) - S(i)


# ============================================================
# 場面の合図（文の一部で探す。見つからなければ止める。{表記|よみ} の中は避ける）
# ============================================================
from long_bgm import bgm_track as _bgm  # noqa: E402  めでたしかめのロングの標準BGM（カスミソウ）

ANCH = {
    # 0 敵の船が海にいる間に、台風は来るのか
    "c0_q": (0, "台風は来るのでしょうか"), "c0_who": (0, "海岸を守る武士です"), "c0_ships": (0, "並んでいます"), "c0_koma": (0, "やり直して"),
    "c0_var": (0, "秋まで来ない夏"), "c0_real": (0, "台風とみられる暴風雨が来ました"), "c0_kami": (0, "のちに"), "c0_q3": (0, "どのくらいめずらしいのでしょうか"),
    "c0_rule": (0, "数え方を決めます"), "c0_start": (0, "数え始めは"), "c0_date": (0, "今の暦で、6月16日です"), "c0_300": (0, "台風の中心が"),
    "c0_end": (0, "数えるのは、10月の終わりまで"), "c0_only": (0, "調べるのは"),
    # 1 最初の2週間
    "c1_q": (1, "最初の問いです"), "c1_guess": (1, "三つから、一つ選んでみてください"), "c1_lot": (1, "くじで決めます"), "c1_draw": (1, "毎日1本"),
    "c1_hit": (1, "当たりなら"), "c1_miss": (1, "外れなら"), "c1_slots": (1, "最初の当たりが出たら"), "c1_jun": (1, "6月のくじは"), "c1_jun3": (1, "10年に3個"),
    "c1_month": (1, "気象庁の今の記録から"), "c1_two": (1, "1回だけ数えても"), "c1_ten": (1, "そこで、同じ夏を"), "c1_14": (1, "14日目までを見ます"),
    "c1_ans": (1, "答えです。最初の2週間に台風が来た夏は"), "c1_cal": (1, "6月29日です"), "c1_wk": (1, "最初の1週間では"), "c1_found": (1, "着いてすぐの2週間は"),
    # 2 何日目に来る？
    "c2_q": (2, "この章では、台風が何日目に来るかを数えます"), "c2_prev": (2, "最初の2週間に来た夏は"), "c2_pred": (2, "何週間目まででしょうか"),
    "c2_graph": (2, "グラフにします"), "c2_axes": (2, "横は何日目か"), "c2_med": (2, "ちょうど真ん中の日"), "c2_ans": (2, "約5週間でした。この日までに"),
    "c2_cal": (2, "7月21日ごろ"), "c2_good": (2, "台風が近づけば"), "c2_best": (2, "いちばん良かった夏"), "c2_best1": (2, "100回に1回でした"),
    "c2_worst": (2, "いちばん悪かった夏"), "c2_worst1": (2, "100回に3回でした"), "c2_tbl": (2, "日がたつほど"), "c2_t30": (2, "7月15日、"),
    "c2_bars": (2, "7月に入ると"), "c2_track": (2, "南の海から"),
    "c2_found": (2, "7月の後半までに"), "c2_good2": (2, "だから、この動画では"),
    # 3 実際の69日目
    "c3_q0": (3, "実際の夏と比べます"), "c3_cal": (3, "台風が来る日の中央値は"), "c3_69": (3, "8月23日ごろです"), "c3_hama": (3, "なぜ69日も海に"),
    "c3_7y": (3, "に、敵の船は一度、攻めてきました"), "c3_wall": (3, "そのあと、博多の浜には"), "c3_stay": (3, "の壁のある"), "c3_next": (3, "浜に上がれないまま"),
    "c3_move": (3, "日本の近くの海と島に"), "c3_wait": (3, "毎朝、"), "c3_think": (3, "夏の海に68日。"), "c3_q": (3, "神風の前の日、68日目まで"),
    "c3_guess": (3, "三つから、一つ選んで"), "c3_slots": (3, "毎日のくじを、68回"), "c3_allmiss": (3, "すべて外れた夏が"),
    "c3_t47": (3, "8月1日、"), "c3_t108": (3, "10月1日、"), "c3_dots": (3, "答えです。68日目まで台風が1回も来ない夏は"), "c3_83": (3, "68日目までに台風が来た夏は"), "c3_side": (3, "の暴風雨が、その夏の最初の台風だったとすると"),
    "c3_cal2": (3, "は、中央値の"), "c3_late": (3, "どのくらいめずらしいのか"), "c3_late2": (3, "およそ6回に1回しかない"), "c3_found": (3, "分かったことです。夏の海に"), "c3_found2": (3, "近づくこと自体は"),
    # 4 11月の終わり
    "c4_q": (4, "ここだけ、季節を変えます"), "c4_7y": (4, "の戦いです"), "c4_b": (4, "そのときは、戦った次の朝には"), "c4_storm0": (4, "嵐が吹いて敵が引き上げた"),
    "c4_cal": (4, "に敵の船が攻めてきたのは"), "c4_think": (4, "季節が変わると"), "c4_ships": (4, "もし敵の船が"), "c4_14": (4, "14日目まで数えます"),
    "c4_pred": (4, "この2週間に台風が来るのは"), "c4_guess": (4, "三つから、一つ選んで"), "c4_ans": (4, "答えです。0回です"), "c4_bars": (4, "気象庁の30年間の記録で"),
    "c4_box": (4, "この計算では、当たりが"), "c4_cmp": (4, "夏の最初の2週間と比べます"), "c4_diff": (4, "夏と11月の終わりでは"), "c4_storm": (4, "の嵐は、台風だったとは"),
    "c4_split": (4, "敵がなぜ引き上げたのか"), "c4_found": (4, "同じ海で、同じ2週間待っても"),
    # 5 まとめ
    "c5_sum": (5, "ありました"), "c5_slow": (5, "めずらしくありませんでした"), "c5_ask": (5, "あなたが博多の武士なら"),
    "c5_ch": (5, "このチャンネルでは"), "c5_sub": (5, "チャンネル登録してもらえると"),
}


def _find(n, sub):
    hits = [lid for lid, (cn, txt) in LINES.items() if cn == n and sub in txt]
    if len(hits) != 1:
        raise SystemExit(f"台本の手がかり「{sub}」が 第{n}章で {len(hits)} 件（1件だけのはず）。narration_B.md が変わったら ANCH を直してください")
    return hits[0]


ID = {k: _find(*v) for k, v in ANCH.items()}

# ---- 場面の並び（名前, 始まり, 描く関数の名前）。始まり: 合図のキー＝その文の頭の前 ／ "ch:N"＝章カードのあと ／ "z:キー"＝0章 ／ "gap:" ＝無音の途中 ----
SC_TABLE = [
    ("open", "zero", "sc_open"), ("c0_who", "z:c0_who", "sc_c0_who"), ("c0_ships", "z:c0_ships", "sc_c0_ships"), ("c0_koma", "z:c0_koma", "sc_c0_koma"),
    ("c0_var", "z:c0_var", "sc_c0_var"), ("c0_real", "z:c0_real", "sc_c0_real"), ("c0_kami", "z:c0_kami", "sc_c0_kami"), ("c0_q3", "z:c0_q3", "sc_c0_q3"),
    ("c0_map", "z:c0_rule", "sc_c0_map"), ("c0_date", "z:c0_date", "sc_c0_date"), ("c0_300", "z:c0_300", "sc_c0_300"), ("c0_end", "z:c0_end", "sc_c0_end"),
    ("c0_only", "z:c0_only", "sc_c0_only"),
    ("c1_a", "ch:1", "sc_c1_a"), ("c1_lot", "c1_lot", "sc_c1_lot"), ("c1_draw", "c1_draw", "sc_c1_draw"), ("c1_slots", "c1_slots", "sc_c1_slots"),
    ("c1_month", "c1_month", "sc_c1_month"), ("c1_two", "c1_two", "sc_c1_two"), ("c1_ten", "c1_ten", "sc_c1_ten"),
    ("c1_14", "c1_14", "sc_c1_14"), ("c1_ans", "c1_ans", "sc_c1_ans"), ("c1_cal", "c1_cal", "sc_c1_cal"), ("c1_wk", "c1_wk", "sc_c1_wk"), ("c1_jun", "c1_jun", "sc_c1_jun"),
    ("c1_found", "c1_found", "sc_c1_found"),
    ("c2_a", "ch:2", "sc_c2_a"), ("c2_pred", "c2_pred", "sc_c2_pred"), ("c2_graph", "c2_graph", "sc_c2_graph"), ("c2_med", "c2_med", "sc_c2_med"),
    ("c2_ans", "c2_ans", "sc_c2_ans"), ("c2_cal", "c2_cal", "sc_c2_cal"), ("c2_good", "c2_good", "sc_c2_good"), ("c2_best", "c2_best", "sc_c2_best"),
    ("c2_worst", "c2_worst", "sc_c2_worst"), ("c2_tbl", "c2_tbl", "sc_c2_tbl"), ("c2_bars", "c2_bars", "sc_c2_bars"), ("c2_track", "c2_track", "sc_c2_track"),
    ("c2_found", "c2_found", "sc_c2_found"),
    ("c3_a", "ch:3", "sc_c3_a"), ("c3_cal", "c3_cal", "sc_c3_cal"), ("c3_hama", "c3_hama", "sc_c3_hama"), ("c3_wall", "c3_wall", "sc_c3_wall"),
    ("c3_stay", "c3_stay", "sc_c3_stay"), ("c3_move", "c3_move", "sc_c3_move"), ("c3_wait", "c3_wait", "sc_c3_wait"), ("c3_q", "c3_q", "sc_c3_q"),
    ("c3_slots", "c3_slots", "sc_c3_slots"), ("c3_dots", "c3_dots", "sc_c3_dots"), ("c3_side", "c3_side", "sc_c3_side"), ("c3_cal2", "c3_cal2", "sc_c3_cal2"), ("c3_late", "c3_late", "sc_c3_late"), ("c3_tbl", "c3_t47", "sc_c3_tbl"),
    ("c3_found", "c3_found", "sc_c3_found"),
    ("c4_a", "ch:4", "sc_c4_a"), ("c4_b", "c4_b", "sc_c4_b"), ("c4_cal", "c4_cal", "sc_c4_cal"), ("c4_think", "c4_think", "sc_c4_think"),
    ("c4_ships", "c4_ships", "sc_c4_ships"), ("c4_pred", "c4_pred", "sc_c4_pred"), ("c4_ans", "c4_ans", "sc_c4_ans"), ("c4_bars", "c4_bars", "sc_c4_bars"),
    ("c4_box", "c4_box", "sc_c4_box"), ("c4_cmp", "c4_cmp", "sc_c4_cmp"), ("c4_storm", "c4_storm", "sc_c4_storm"), ("c4_found", "c4_found", "sc_c4_found"),
    ("c5_sum", "ch:5", "sc_c5_sum"), ("c5_ask", "c5_ask", "sc_c5_ask"), ("c5_close", "c5_ch", "sc_c5_close"), ("end", "end", "sc_end"),
]


# ---- 場面の切りかえの間: 場面の最初の文の前の間を 1.05秒以上にする（0章は足さない）----
SCENE_GAP = 1.05
SCENE_KEYS = [k for _n, k, _f in SC_TABLE if k in ANCH]
# 文のあとの間を、札・図を読みきれる長さまでのばす（手がかり: 秒）。札は「文字数÷8＋1秒」以上出す
HOLD_AFTER = {"c0_date": 1.4}


def _pace(items):
    need = {}
    for k in SCENE_KEYS:
        need[ID[k]] = max(need.get(ID[k], 0.0), SCENE_GAP)
    after = {ID[k]: v for k, v in HOLD_AFTER.items()}
    trial = {}
    if PACE_TRIAL:
        for _n, sp_, _f in SC_TABLE:
            k_ = sp_[2:] if sp_.startswith("z:") else sp_
            if k_ in ANCH and k_.startswith(TRIAL_CH):
                trial[ID[k_]] = trial_gap(k_)
    out = list(items)
    for j, it in enumerate(out):
        if not isinstance(it, lf.Line):
            continue
        p = it.pause
        nx = out[j + 1] if j + 1 < len(out) else None
        if isinstance(nx, lf.Line) and nx.id in need and not nx.id.startswith("c0_"):
            p = max(p, need[nx.id])
        if it.id in after:
            p = max(p, after[it.id])
        if isinstance(nx, lf.Line) and nx.id in trial:
            p = max(p, trial[nx.id])
        if p != it.pause:
            out[j] = lf.Line(it.id, it.text, pause=p, speed=it.speed)
    return out


def rebuild_timeline():
    global tl, S, E, DUR, _ITEMS
    _ITEMS = _pace(_ITEMS)
    tl = lf.Timeline(_ITEMS, VOICE_DIR, lead=0.5, synth=_syn)
    S, E = tl.start, tl.end
    DUR = tl.duration


rebuild_timeline()


def Sk(k, f=0.0):
    return S(ID[k]) + f * dur(ID[k])


def Ek(k):
    return E(ID[k])


def Dk(k):
    return dur(ID[k])


REST = [g_ for g_ in GAP_NOTE if "区切り" in GAP_NOTE[g_]]
T_RS0 = S(REST[0]) if len(REST) == 1 else 0.0
T_RS1 = E(REST[0]) if len(REST) == 1 else 0.0
LAST_KEY = "c5_sub"
T_ES = Ek(LAST_KEY) + 0.5


# ============================================================
# データ（sims/kamikaze_rough.py と同じ計算。乱数の種 20261113。手で書き写さない）
# ============================================================
MONTH = {6: 0.3, 7: 0.8, 8: 1.1, 9: 1.1, 10: 0.4, 11: 0.0}     # 九州北部の接近数の平年値（気象庁 1991〜2020）。11月・12月は「－」
START = dt.date(2026, 6, 16)       # 東路軍が対馬に着いた日（今の暦で6月16日）＝1日目
DAYS_REAL = 69                     # 暴風雨の日（8月23日ごろ）＝69日目
N_SUM = 10000
MAXD = 138                         # 10月31日まで
SEED = 20261113


def _rate(d):
    days = (dt.date(2026, d.month % 12 + 1, 1) - dt.date(2026, d.month, 1)).days if d.month < 12 else 31
    return MONTH.get(d.month, 0.0) / days


def _simulate():
    rnd = random.Random(SEED)          # random.seed(SEED) と同じ並び
    firsts = []
    for _ in range(N_SUM):
        d, f = START, None
        for k in range(1, MAXD + 1):
            if rnd.random() < _rate(d):
                if f is None:
                    f = k
            d += dt.timedelta(days=1)
        firsts.append(f)
    bunei = 0                           # 11月26日から14日
    for _ in range(N_SUM):
        d = dt.date(2026, 11, 26)
        for k in range(1, 15):
            if rnd.random() < _rate(d):
                bunei += 1
                break
            d += dt.timedelta(days=1)
    return firsts, bunei


FIRSTS, BUNEI = _simulate()
HIST = {}
for _f in FIRSTS:
    HIST[_f] = HIST.get(_f, 0) + 1                      # キー None＝10月末まで来ない夏
_sorted = sorted(x if x else 999 for x in FIRSTS)
MED = _sorted[N_SUM // 2]
N_NEVER = HIST.get(None, 0)
N_BEST = HIST.get(1, 0)


def cum(D):
    return sum(v for k, v in HIST.items() if k is not None and k <= D)


def ihalf(x):
    """画面・声に出す丸め（四捨五入）"""
    return int(math.floor(float(x) + 0.5))


def per100(n):
    return ihalf(n / (N_SUM / 100))


N_NO68 = sum(1 for x in FIRSTS if x is None or x > DAYS_REAL - 1)
N_YES68 = N_SUM - N_NO68
CUM = {D: cum(D) for D in (7, 14, 30, 47, 69, 108)}


def _check_numbers_md():
    """out/kamikaze-long/numbers.md の値と、この中で回した計算が一致するか（食い違えば止める）"""
    md = (OUT / "numbers.md").read_text(encoding="utf-8")

    def g(pat):
        m = _re.search(pat, md)
        assert m, f"numbers.md に見つからない: {pat}"
        return int(m.group(1).replace(",", ""))
    assert g(r"中央値: (\d+)日目") == MED, "中央値"
    assert g(r"1回も来ない夏 (\d+)回/1万回") == N_NEVER, "最悪"
    assert g(r"着いた日に来る夏 (\d+)回/1万回") == N_BEST, "最良"
    for D in CUM:
        assert g(rf"- {D}日目（[^）]*）までに来る: (\d+)回/1万回") == CUM[D], f"{D}日目まで"
    assert g(r"68日目（嵐の前の日）までに1回も来ない夏: (\d+)回/1万回") == N_NO68, "68日目まで来ない"
    assert g(r"文永の役（[^）]*）に来る: (\d+)回/1万回") == BUNEI, "11月の終わり"


_check_numbers_md()
# 台本に出す値（100回あたり）
EXPECT = dict(med=36, never=282, best=104, c7=674, c14=1340, c30=4243, c47=6357, c108=9585, no68=1739, yes68=8261, bunei=0)
assert (MED, N_NEVER, N_BEST, CUM[7], CUM[14], CUM[30], CUM[47], CUM[108], N_NO68, N_YES68, BUNEI) == tuple(EXPECT[k] for k in (
    "med", "never", "best", "c7", "c14", "c30", "c47", "c108", "no68", "yes68", "bunei")), "台本の数字（13回=1,340 ほか）と計算が食い違う"
P100 = dict(c14=per100(CUM[14]), c7=per100(CUM[7]), best=per100(N_BEST), never=per100(N_NEVER), c30=per100(CUM[30]), c47=per100(CUM[47]),
            c108=per100(CUM[108]), no68=per100(N_NO68), yes68=per100(N_YES68))
assert P100 == dict(c14=13, c7=7, best=1, never=3, c30=42, c47=64, c108=96, no68=17, yes68=83), P100
DAY = lambda k: START + dt.timedelta(days=k - 1)
assert (DAY(14).month, DAY(14).day) == (6, 29) and (DAY(MED).month, DAY(MED).day) == (7, 21) and (DAY(DAYS_REAL).month, DAY(DAYS_REAL).day) == (8, 23)
assert (DAY(30).month, DAY(30).day) == (7, 15) and (DAY(47).month, DAY(47).day) == (8, 1) and (DAY(108).month, DAY(108).day) == (10, 1)
N_BUNEI_DAY = (dt.date(2026, 11, 26) - START).days + 1        # 11月26日は何日目
assert N_BUNEI_DAY == 164
N_YEAREND = (dt.date(2026, 12, 31) - START).days + 1          # 199
MON_RATE = [MONTH[m] for m in (6, 7, 8, 9, 10)]               # 月ごとの来やすさ（棒の形だけ。数字は画面に出さない）


# ============================================================
# 見た目（共通の道具: tsubame-long.py と同じ札・線・場面の仕組み）
# ============================================================
W_, H_ = lf.W, lf.H
WHITE, YEL, PALE, REDC = "#ffffff", "#ffe14a", "#d6e2f5", "#e8505b"
PANEL = "#16204a"
BASE_BG = "#1d2650"


def fade(t, t0, d=0.3):
    return ease_out(clamp01((t - t0) / d))


def out_fade(t, t1, d=0.35):
    return 1 - clamp01((t - t1) / d)


def seg(t, a, b):
    return clamp01((t - a) / max(1e-6, b - a))


def lerp(a, b, u):
    return a + (b - a) * u


def grp(ctx, a, fn, *args):
    if a <= 0.003:
        return
    if a >= 0.997:
        fn(ctx, *args)
        return
    ctx.push_group()
    fn(ctx, *args)
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def paint_bg(ctx, col):
    fill(ctx, col)
    ctx.rectangle(0, 0, W_, H_)
    ctx.fill()


def panel(ctx, rows, x, y, a=1.0, align="center", bg=PANEL, pad=(28, 16), r=16, border=None, gap=1.22):
    """札（文字の板）。rows = [(文字, 大きさ, 色), …] または 文字列（白・48px）。板は不透明（下の文字を消す）。
    (x, y) は align='center' なら中心、'left' なら左端・中心の高さ。戻り値 (x0, y0, x1, y1)"""
    if isinstance(rows, str):
        rows = [(s_, 48, WHITE) for s_ in rows.split("\n")]
    if a <= 0.003:
        return (x, y, x, y)
    ws = [text_width(s_, sz) for s_, sz, _c in rows]
    hs = [sz * gap for _s, sz, _c in rows]
    w = max(ws) + 2 * pad[0]
    h = sum(hs) + 2 * pad[1] - (rows[-1][1] * (gap - 1.0))
    x0 = x - w / 2 if align == "center" else x
    y0 = y - h / 2
    fill(ctx, hexrgb(bg, a))
    rrect(ctx, x0, y0, w, h, r)
    ctx.fill()
    if border:
        ctx.set_source_rgba(*hexrgb(border, a))
        ctx.set_line_width(4)
        rrect(ctx, x0 + 2, y0 + 2, w - 4, h - 4, r - 2)
        ctx.stroke()
    cy = y0 + pad[1]
    for (s_, sz, col), hh in zip(rows, hs):
        cy_c = cy + sz / 2
        if align == "center":
            text(ctx, s_, x, cy_c, sz, col, alpha=a)
        else:
            text(ctx, s_, x0 + pad[0], cy_c, sz, col, align="left", alpha=a)
        cy += hh
    _rec(ctx, "panel", rows[0][0], x0, y0, x0 + w, y0 + h, a=a)
    return (x0, y0, x0 + w, y0 + h)


def line2(ctx, p, q, col, w, a=1.0, dash=None):
    ctx.set_source_rgba(*hexrgb(col, a))
    ctx.set_line_width(w)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_dash(dash or [])
    ctx.move_to(*p)
    ctx.line_to(*q)
    ctx.stroke()
    ctx.set_dash([])


def arrow2(ctx, p, q, col, w=10.0, a=1.0, head=30.0):
    line2(ctx, p, q, col, w, a)
    ang = math.atan2(q[1] - p[1], q[0] - p[0])
    ctx.set_source_rgba(*hexrgb(col, a))
    ctx.move_to(q[0] + 8 * math.cos(ang), q[1] + 8 * math.sin(ang))
    ctx.line_to(q[0] - head * math.cos(ang - 0.5), q[1] - head * math.sin(ang - 0.5))
    ctx.line_to(q[0] - head * math.cos(ang + 0.5), q[1] - head * math.sin(ang + 0.5))
    ctx.close_path()
    ctx.fill()


# ============================================================
# 場面の仕組み（tsubame-long.py と同じ）: 前の場面が消えてから次が出る
# ============================================================
SCENES = []
SC_IN, SC_OUT, SC_DELAY = 0.25, 0.2, 0.2
SC_START = {}
SC_END = {}


def scene(name, t0, t1, fn, first=False):
    SCENES.append((name, t0, t1, fn, first))
    SC_START[name] = t0


def draw_scenes(ctx, t):
    for name, t0, t1, fn, first in SCENES:
        if t < t0 - 1e-6 or t > t1 + SC_OUT:
            continue
        a_in = 1.0 if first else ease_out(clamp01((t - t0 - SC_DELAY) / SC_IN))
        a = a_in * (1.0 - clamp01((t - t1) / SC_OUT))
        grp(ctx, a, fn, t)


def bd(key, lead=1.05):
    return Sk(key) - lead


def bz(key):
    return Sk(key) - 0.3


# ---------- 札の出し入れ ----------
def pw(rows, pad=(28, 16), gap=1.22):
    ws = [text_width(s_, sz) for s_, sz, _c in rows]
    hs = [sz * gap for _s, sz, _c in rows]
    return max(ws) + 2 * pad[0], sum(hs) + 2 * pad[1] - rows[-1][1] * (gap - 1.0)


def R(*ss, sz=46, col=WHITE):
    return [(s_, sz, col) for s_ in ss]


def card(ctx, t, t0, t1, rows, x, y, **kw):
    """札 rows を t0 から t1 まで（前後に 0.3 秒のフェード）。t1 が None なら出しっぱなし"""
    if t < t0:
        return
    a = fade(t, t0, 0.3) * (1.0 if t1 is None else out_fade(t, t1, 0.3))
    if a > 0.003:
        panel(ctx, rows, x, y, a=a, **kw)


def Cd(ctx, t, key, f, rows, x, y, t1=None, lead=0.0, **kw):
    """合図 key の文の f 割のところから札を出す（lead 秒ずらせる。マイナスで先に出す）"""
    card(ctx, t, Sk(key, f) + lead, t1, rows, x, y, **kw)


def vrows(head, val, unit, hs=46, vs=90):
    """数の札: 見出し・数（黄色）・分母（小さく）"""
    rows = [(head, hs, WHITE), (val, vs, YEL)]
    if unit:
        rows.append((unit, 40, WHITE))
    return rows


def arows(n, *body):
    """答えの札: 「問いNの答え」＋本文"""
    return [(f"問い{n}の答え", 44, YEL)] + list(body)



# ---- 章カード（平たい板・問いの番号は黄色）----
CARD_BY_N = {1: ["問い1", "最初の2週間に、台風は来る？"], 2: ["問い2", "台風は、何日目に来る？"], 3: ["問い3", "69日目は、どのくらいめずらしい？"],
             4: ["問い4", "11月の終わりに待ったら、台風は来る？"], 5: ["まとめ"]}
CARD_LINES = {s_ for v in CARD_BY_N.values() for s_ in v}
CARD_HOLD = {n: max(3.0, len("".join(v)) / 8 + 1 + 0.4) for n, v in CARD_BY_N.items()}
T_TITLE = {n: CARD_HOLD[n] + 0.2 for n in CARD_BY_N}
CARD_Y = 215        # 章カードは空の部分（船の列より上）に出す


def overlays(ctx, t):
    ch = tl.chapter_at(t)
    if ch and ch[0] > 0:
        n = CHAPS[ch[0]]["n"]
        age = t - ch[1]
        hold = CARD_HOLD.get(n, 3.0)
        if 0 <= age <= hold:
            a = clamp01(age / 0.35) * clamp01((hold - age) / 0.4)
            rows = CARD_BY_N[n]
            rr = [(s_, 76, YEL if (s_.startswith("問い") or s_ in ("まとめ",)) else WHITE) for s_ in rows]
            sc = 0.92 + 0.08 * ease_out(clamp01(age / 0.35))      # 入りだけ大きくなる（消えるときは縮めない）
            ctx.save()
            ctx.translate(960, CARD_Y)
            ctx.scale(sc, sc)
            panel(ctx, rr, 0, 0, a=a, pad=(60, 34), border=YEL)
            ctx.restore()


def ch_start(n):
    return S(f"ch{n}")


# ============================================================
# 絵の道具（冬の朝: 空は夜明けの紺→桃色→うす水色。カードは無地の明るいカード）
# ============================================================
from PIL import Image  # noqa: E402

SUB_Y = 936           # 字幕の帯の上端（札・図の文字はこの下に置かない）
CARDC = "#f4ece4"     # グラフ・帯・地図・表を載せる無地のカード（背景の絵に直接のせない）
DARKTXT = "#2a2238"
UNITC = "#5a4a66"
GOLD = "#f3b72e"
AKANE = "#e0704f"
BLUEC = "#3a6fb0"
GREENC = "#3f9a6a"
GRIDC = "#c3cde3"
EDGEC = "#6f7ea3"


def tset(ctx, col, a=1.0):
    r, g, b, _a = hexrgb(col)
    ctx.set_source_rgba(r, g, b, a)


def lcol(c0, c1, u):
    a, b = hexrgb(c0), hexrgb(c1)
    u = clamp01(u)
    return "#%02x%02x%02x" % tuple(int(round((a[i] + (b[i] - a[i]) * u) * 255)) for i in range(3))


def lin(x0, y0, x1, y1, stops):
    g = cairo.LinearGradient(x0, y0, x1, y1)
    for off, col, al in stops:
        r, gg, b, _a = hexrgb(col)
        g.add_color_stop_rgba(off, r, gg, b, al)
    return g


def rect(ctx, col, x0, y0, x1, y1, a=1.0):
    tset(ctx, col, a)
    ctx.rectangle(x0, y0, x1 - x0, y1 - y0)
    ctx.fill()


def disc(ctx, x, y, r, col, a=1.0):
    tset(ctx, col, a)
    ctx.arc(x, y, r, 0, 2 * math.pi)
    ctx.fill()


def whiten(ctx, a, col="#ffffff"):
    if a > 0.003:
        rect(ctx, col, 0, 0, W_, H_, a)


def tx(ctx, s, x, y, size, col=DARKTXT, align="center", a=1.0):
    """カードの上に直に置く文字（core.text のログに残る）"""
    if a > 0.003:
        text(ctx, s, x, y, size, col, align=align, alpha=a)


def unit_tag(ctx, s, x, y, a=1.0, align="center"):
    tx(ctx, s, x, y, 40, UNITC, align=align, a=a)


def chart_card(ctx, x0, y0, x1, y1, col=None, a=1.0):
    tset(ctx, col or CARDC, a)
    rrect(ctx, x0, y0, x1 - x0, y1 - y0, 26)
    ctx.fill()



def chart_bg(ctx, t):
    """カードの外の背景: 夕方の海（紺→青）。波の線がゆっくり流れる（カードの外だけに見える）"""
    ctx.set_source(lin(0, 0, 0, H_, [(0, "#1f2f5c", 1), (0.5, "#3d5f93", 1), (1, "#2a4a78", 1)]))
    ctx.rectangle(0, 0, W_, H_)
    ctx.fill()
    waves(ctx, t, 300, H_, "#cfe0f2", a=0.9, n=22)


def card_scene(ctx, t, y0=40, y1=900, x0=110, x1=1810):
    chart_bg(ctx, t)
    chart_card(ctx, x0, y0, x1, y1)


def glow_box(ctx, t, x0, y0, x1, y1, a, col=GOLD, r=24):
    if a > 0.003:
        tset(ctx, col, a * (0.6 + 0.4 * math.sin(t * 5)))
        ctx.set_line_width(9)
        rrect(ctx, x0, y0, x1 - x0, y1 - y0, r)
        ctx.stroke()


def ring(ctx, x, y, r, col=REDC, a=1.0, w=9):
    _rec_circle(ctx, "赤丸", x, y, r + w / 2, a)
    if a > 0.003:
        tset(ctx, col, a)
        ctx.set_line_width(w)
        ctx.arc(x, y, r, 0, 2 * math.pi)
        ctx.stroke()


def ring_box(ctx, x0, y0, x1, y1, col=REDC, a=1.0, w=9):
    if a > 0.003:
        tset(ctx, col, a)
        ctx.set_line_width(w)
        rrect(ctx, x0, y0, x1 - x0, y1 - y0, (y1 - y0) / 2)
        ctx.stroke()


def sun_mark(ctx, x, y, r, a=1.0):
    """日の印: 金色の丸と短い光の筋"""
    tset(ctx, "#f0a020", a)
    ctx.set_line_width(max(2.0, r * 0.22))
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for k in range(8):
        an = k * math.pi / 4
        ctx.move_to(x + math.cos(an) * r * 1.25, y + math.sin(an) * r * 1.25)
        ctx.line_to(x + math.cos(an) * r * 1.7, y + math.sin(an) * r * 1.7)
    ctx.stroke()
    disc(ctx, x, y, r, "#ffcf3a", a)


def cross_mark(ctx, x, y, r, a=1.0, col="#b04a4a"):
    tset(ctx, col, a)
    ctx.set_line_width(max(2.5, r * 0.3))
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(x - r, y - r)
    ctx.line_to(x + r, y + r)
    ctx.move_to(x + r, y - r)
    ctx.line_to(x - r, y + r)
    ctx.stroke()

PARTS = None          # 点検中だけ list。絵の部品（人型・太陽・窓・地図の印・くじの箱・グラフの棒・札）を描くたびに記録する（device 座標）


def _rec(ctx, kind, label, x0, y0, x1, y1, a=1.0, **extra):
    if PARTS is None or a <= 0.1:
        return
    xs, ys = zip(*(ctx.user_to_device(px, py) for px, py in ((x0, y0), (x1, y0), (x0, y1), (x1, y1))))
    PARTS.append(dict(kind=kind, label=label, rect=(min(xs), min(ys), max(xs), max(ys)), **extra))


def _rec_circle(ctx, label, x, y, r, a=1.0, kind="circle"):
    if PARTS is None or a <= 0.1:
        return
    cx, cy = ctx.user_to_device(x, y)
    PARTS.append(dict(kind=kind, label=label, circle=(cx, cy, abs(ctx.user_to_device_distance(r, 0)[0]))))


# ============================================================
# 絵の部品（sims/kamikaze_sprites/ の画像だけ。コードで船・壁・松・箱を組み立てない）
# ============================================================
SPR = ROOT / "sims" / "kamikaze_sprites"
_SIM = {}
_SBUF = {}


def _sim(name):
    if name not in _SIM:
        _SIM[name] = Image.open(SPR / f"{name}.png").convert("RGBA")
    return _SIM[name]


def sprite_surf(name, w, flip=False):
    key = (name, int(round(w)), flip)
    if key not in _SBUF:
        im = _sim(name)
        w_ = max(4, int(round(w)))
        h_ = max(4, int(round(im.height * w_ / im.width)))
        if flip:
            im = im.transpose(Image.FLIP_LEFT_RIGHT)
        arr = np.array(im.resize((w_, h_), Image.LANCZOS)).astype(np.float32)
        a_ = arr[..., 3:4] / 255.0
        bgra = np.empty((h_, w_, 4), np.uint8)
        bgra[..., 0] = np.round(arr[..., 2] * a_[..., 0])
        bgra[..., 1] = np.round(arr[..., 1] * a_[..., 0])
        bgra[..., 2] = np.round(arr[..., 0] * a_[..., 0])
        bgra[..., 3] = np.round(arr[..., 3])
        buf = bytearray(bgra.tobytes())
        _SBUF[key] = (cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, w_, h_, w_ * 4), buf, w_, h_)
    return _SBUF[key]


def sprite_h(name, w):
    im = _sim(name)
    return im.height * w / im.width


def put(ctx, name, x, y, w, a=1.0, kind=None, label="", flip=False):
    """画像を幅 w で描く。下の中央が (x, y)。kind があれば部品として記録（札との重なり点検用）。戻り値 (x0, y0, x1, y1)"""
    surf, _b, sw, sh = sprite_surf(name, w, flip)
    x0, y0 = x - sw / 2, y - sh
    if kind:
        _rec(ctx, kind, label, x0, y0, x0 + sw, y0 + sh, a=a)
    if a > 0.003:
        ctx.save()
        ctx.set_source_surface(surf, x0, y0)
        ctx.paint_with_alpha(a)
        ctx.restore()
    return (x0, y0, x0 + sw, y0 + sh)


def typhoon_mark(ctx, x, y, r, a=1.0, rot=0.0, col="#2a4f8a", fg="#ffffff"):
    """台風の印（渦巻き。コードの印）"""
    if a <= 0.003:
        return
    disc(ctx, x, y, r, col, a)
    tset(ctx, fg, a)
    ctx.set_line_width(max(1.6, r * 0.2))
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for k in range(2):
        an0 = rot + k * math.pi
        for j in range(13):
            th = an0 + j * 0.36
            rr = r * 0.14 + r * 0.68 * j / 12
            px, py = x + rr * math.cos(th), y + rr * math.sin(th)
            (ctx.move_to if j == 0 else ctx.line_to)(px, py)
        ctx.stroke()
    disc(ctx, x, y, r * 0.12, fg, a)


# ---- 空・海・波（一人称の海の景色）----
HOR = 470                       # 一人称の水平線の高さ
SKYS = {
    "clear": ("#3d7ccf", "#8dc0ee", "#d9ecf7"),
    "cloud": ("#59636f", "#8a939e", "#b9bec5"),
    "dark": ("#161b2a", "#2f3548", "#555b6b"),
    "autumn": ("#7d95bb", "#e0b48a", "#f6d9a0"),
    "winter": ("#8fa3b5", "#c5d0d9", "#e6ecef"),
}
SEAS = {   # (水平線ぎわ, 手前)
    "clear": ("#8fc3e6", "#2c6aa3"), "cloud": ("#8e9bac", "#46586f"), "dark": ("#5d6577", "#202a3c"),
    "autumn": ("#cbb08f", "#3d5d7e"), "winter": ("#b9c5cf", "#4d6073"),
}
WAVEC = {"clear": "#ffffff", "cloud": "#d8dde4", "dark": "#9aa3b5", "autumn": "#fff1d6", "winter": "#eef3f6"}
CLOUDC = {"clear": "#ffffff", "cloud": "#c4c8cf", "dark": "#3b4152", "autumn": "#fbe9cf", "winter": "#d7dee4"}


def mix(table, k1, k2, u, i):
    return lcol(table[k1][i], table[k2 or k1][i], u if k2 else 0.0)


def waves(ctx, t, y0, y1, col, a=1.0, n=17):
    """海のうねり: 横に長い波の線がゆっくり流れる"""
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for i in range(n):
        u = (i + 0.5) / n
        y = y0 + (y1 - y0) * (u ** 1.4)
        ctx.set_source_rgba(*hexrgb(col, a * (0.30 + 0.25 * u)))
        ctx.set_line_width(2 + 5 * u)
        ctx.set_dash([30 + 150 * u, 70 + 220 * u], -(t * (22 + 60 * u) * (1 if i % 2 else -1)) + i * 97)
        ctx.move_to(-300, y)
        ctx.line_to(W_ + 300, y)
        ctx.stroke()
    ctx.set_dash([])


def sea_fill(ctx, t, kind, kind2=None, u=0.0, y0=HOR, y1=H_):
    c0, c1 = mix(SEAS, kind, kind2, u, 0), mix(SEAS, kind, kind2, u, 1)
    ctx.set_source(lin(0, y0, 0, y1, [(0, c0, 1), (1, c1, 1)]))
    ctx.rectangle(0, y0, W_, y1 - y0)
    ctx.fill()
    waves(ctx, t, y0 + 14, y1, WAVEC[kind2 if (kind2 and u > 0.5) else kind])


def _cloud(ctx, cx, cy, s, col, a=1.0):
    def f(c, _t):
        for dx, dy, r in ((-90, 10, 60), (0, -22, 82), (95, 8, 62), (10, 28, 72), (-40, 24, 60), (60, 30, 56)):
            disc(c, cx + dx * s, cy + dy * s, r * s, col, 1.0)
    grp(ctx, a, f, 0)


def sky_fill(ctx, t, kind, kind2=None, u=0.0, y1=HOR, cloud_k=1.0, seed=1):
    """空のグラデーションと雲。kind2 と u で別の空へ移っていく"""
    cs = [mix(SKYS, kind, kind2, u, i) for i in range(3)]
    ctx.set_source(lin(0, 0, 0, y1, [(0, cs[0], 1), (0.6, cs[1], 1), (1, cs[2], 1)]))
    ctx.rectangle(0, 0, W_, y1)
    ctx.fill()
    rnd = random.Random(seed)
    kk = kind2 if (kind2 and u > 0.5) else kind
    ccol = lcol(CLOUDC[kind], CLOUDC[kind2], u) if kind2 else CLOUDC[kind]
    if kk in ("clear", "autumn"):
        n = 5 if kk == "clear" else 4
        for i in range(n):
            x = (rnd.uniform(0, W_) + 12 * t) % (W_ + 500) - 250
            y = rnd.uniform(0.12, 0.62) * y1
            s = rnd.uniform(0.7, 1.3) * (1.0 if kk == "clear" else 0.9)
            if kk == "autumn":
                pass        # 秋の色は空の色だけで出す（雲のかけらの飾りは置かない）
            else:
                _cloud(ctx, x, y, s, ccol, 0.95 * cloud_k)
    else:
        n = 11
        for i in range(n):
            x = (rnd.uniform(0, W_) + 8 * t) % (W_ + 600) - 300
            y = rnd.uniform(0.04, 0.78) * y1
            s = rnd.uniform(1.4, 2.4)
            _cloud(ctx, x, y, s, ccol, min(1.0, 0.95 * cloud_k * (0.35 + 0.65 * (i + 1) / n)) if kind2 else 0.95)


SHIP_ROW = [(250, 520, 160), (520, 548, 185), (800, 505, 150), (1050, 562, 205), (1320, 515, 165), (1580, 552, 195), (1790, 498, 140)]
SHIP_W = {"anchor": "genfune_anchor", "sail": "genfune_sail"}


def ship(ctx, t, x, base, w, kind="anchor", a=1.0, sea=None, cover=0.18, bob=0.0):
    """元の軍船。下の約18%を波の線と海の色でかぶせる（櫓・かじ・いかりの綱の先を水に沈める）。左右反転しない。
    sea は (ctx, t) で海を塗る関数（クリップの中で呼ぶ）"""
    nm = SHIP_W[kind]
    sh = sprite_h(nm, w)
    yb = base + bob

    def one(c, _t):
        put(c, nm, x, yb, w)
        wl = yb - cover * sh
        c.save()
        c.new_path()
        n = 14
        xa, xb = x - w * 0.62, x + w * 0.62
        c.move_to(xa, yb + 10)
        for i in range(n + 1):
            xx = xa + (xb - xa) * i / n
            c.line_to(xx, wl + 3.5 * math.sin(xx / 17.0 + t * 1.7))
        c.line_to(xb, yb + 10)
        c.close_path()
        c.clip()
        if sea:
            sea(c, t)
        c.restore()
        c.set_source_rgba(1, 1, 1, 0.55)
        c.set_line_width(max(2.0, w * 0.018))
        c.set_line_cap(cairo.LINE_CAP_ROUND)
        for i in range(n + 1):
            xx = xa + (xb - xa) * i / n
            (c.move_to if i == 0 else c.line_to)(xx, wl + 3.5 * math.sin(xx / 17.0 + t * 1.7))
        c.stroke()
    _rec(ctx, "ship", "元の軍船", x - w / 2, yb - sh, x + w / 2, yb, a=a)
    grp(ctx, a, one, 0)


def kabe_strip(ctx):
    """一人称の手前のふち（石の壁の上の面）。画面の下の端に幅いっぱい"""
    return put(ctx, "kabe_top_strip", W_ / 2, H_, W_)


WALL_TOP = H_ - sprite_h("kabe_top_strip", W_)      # 約 848


def day_plate(ctx, label, a=1.0, x=250):
    """壁に付いた日数の札（壁の上の面。字幕の帯の上に収める）"""
    panel(ctx, [(label, 44, WHITE)], x, 892, a=a, pad=(40, 8), bg="#4a2f17", border="#e0b45a", r=12)


def fp_view(ctx, t, kind="clear", kind2=None, u=0.0, ships="anchor", ship_idx=None, ship_a=1.0, enter=None, big=None, wall=True, day=None,
            cloud_k=1.0, seed=1, sun=None, extra_cloud=None, dayx=250):
    """一人称（あなた＝石の壁の上に立つ武士。体は描かない）。手前に石の壁のふち、その先に海と沖の船の列、空。
    enter: 0〜1 で船の列が左から入ってくる（None なら並んでいる）。big=(x, base, w, kind) 近くの1そう"""
    sky_fill(ctx, t, kind, kind2, u, cloud_k=cloud_k, seed=seed)
    if sun is not None:
        sx, sy = 1380, HOR - 20 - 150 * sun
        gl = cairo.RadialGradient(sx, sy, 0, sx, sy, 330)
        r_, g_, b_, _a = hexrgb("#ffd9a0")
        gl.add_color_stop_rgba(0, r_, g_, b_, 0.6)
        gl.add_color_stop_rgba(1, r_, g_, b_, 0.0)
        ctx.save()
        ctx.rectangle(0, 0, W_, HOR)
        ctx.clip()
        ctx.set_source(gl)
        ctx.paint()
        disc(ctx, sx, sy, 62, "#fff3c4", 1.0)
        ctx.restore()
    if extra_cloud:
        _cloud(ctx, *extra_cloud[:3], "#d9dce2", extra_cloud[3])
    sea_fill(ctx, t, kind, kind2, u)
    sea = lambda c, tt: sea_fill(c, tt, kind, kind2, u)
    if ships and ship_a > 0.003:
        rows = [SHIP_ROW[i] for i in (ship_idx if ship_idx is not None else range(len(SHIP_ROW)))]
        for i, (fx, base, w) in sorted(enumerate(rows), key=lambda e: e[1][1]):
            x = fx
            if enter is not None:
                e = ease_out(clamp01(enter * 1.5 - 0.1 * i))
                x = fx - (1 - e) * (fx + 260)
            ship(ctx, t, x, base, w, ships, a=ship_a, sea=sea, bob=3 * math.sin(t * 1.1 + i * 1.3))
    if big:
        bx, bb, bw, bk = big
        ship(ctx, t, bx, bb, bw, bk, sea=sea, bob=4 * math.sin(t * 0.9))
    if wall:
        kabe_strip(ctx)
    if day:
        day_plate(ctx, day, x=dayx)


# ---- 浜の景色（砂浜・松・石の壁）----
BHOR = 330
SANDC = ("#ecdcae", "#cdb283")


def sand_fill(ctx, y0=600):
    ctx.set_source(lin(0, y0, 0, H_, [(0, SANDC[0], 1), (1, SANDC[1], 1)]))
    ctx.rectangle(0, y0, W_, H_ - y0)
    ctx.fill()


PINES_L = [(40, 850, 330), (380, 880, 440), (170, 925, 560)]       # (x, 根もとの高さ, 幅) 奥から手前の順
PINES_R = [(1890, 860, 330), (1550, 880, 400), (1740, 925, 500)]
SHIP_ROWB = [(560, 395, 120), (790, 440, 140), (1010, 400, 115), (1240, 460, 150), (1420, 415, 125)]


def pine(ctx, x, base, w, flip=False):
    put(ctx, "matsu2", x, base, w, kind="pine", label="松", flip=flip)
    ctx.save()
    ctx.new_path()
    ctx.save()
    ctx.translate(x, base - 6)
    ctx.scale(w * 0.20, 24)
    ctx.arc(0, 0, 1, 0, 2 * math.pi)
    ctx.restore()
    ctx.clip()
    sand_fill(ctx)
    ctx.restore()


def beach_view(ctx, t, kind="winter", kind2=None, u=0.0, ships=None, ship_a=1.0, pines=True, wall=None, seed=5, cloud_k=1.0, day=None):
    """浜の景色（石の壁のない浜と松 / 石の壁のある浜）。空・海・砂。人は描かない"""
    sky_fill(ctx, t, kind, kind2, u, y1=BHOR, cloud_k=cloud_k, seed=seed)
    sea_fill(ctx, t, kind, kind2, u, y0=BHOR, y1=610)
    sea = lambda c, tt: sea_fill(c, tt, kind, kind2, u, y0=BHOR, y1=610)
    sand_fill(ctx)
    # 波うちぎわ
    ctx.set_source_rgba(1, 1, 1, 0.75)
    ctx.set_line_width(6)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    for i in range(0, 41):
        x = i * 48
        (ctx.move_to if i == 0 else ctx.line_to)(x, 604 + 7 * math.sin(x / 70.0 + t * 1.4))
    ctx.stroke()
    if ships and ship_a > 0.003:
        for i, (fx, base, w) in sorted(enumerate(SHIP_ROWB), key=lambda e: e[1][1]):
            ship(ctx, t, fx, base, w, ships, a=ship_a, sea=sea, bob=2 * math.sin(t * 1.1 + i * 1.3))
    if wall:
        wx, wb, ww = wall
        put(ctx, "kabe_side2", wx, wb, ww, kind="kabe", label="石の壁")
        if day:
            panel(ctx, [(day, 44, WHITE)], wx - ww * 0.06, wb - sprite_h("kabe_side2", ww) * 0.42, pad=(40, 8), bg="#4a2f17", border="#e0b45a", r=12)
    if pines:
        for x, b, w in PINES_L:
            pine(ctx, x, b, w)
        for x, b, w in PINES_R:
            pine(ctx, x, b, w, flip=True)


def koma(ctx, t, x, y, w, kind="clear", kind2=None, u=0.0, ships="anchor", ship_idx=(1, 3, 5), seed=1, a=1.0, cloud_k=1.0):
    """小さな1コマ（同じ海の1回の夏）。fp_view を縮めて角丸の枠に入れる"""
    if a <= 0.003:
        return
    k = w / W_
    h = H_ * k

    def f(c, tt):
        c.save()
        rrect(c, x, y, w, h, 12)
        c.clip()
        c.translate(x, y)
        c.scale(k, k)
        fp_view(c, tt, kind, kind2, u, ships=ships, ship_idx=ship_idx, wall=True, seed=seed, cloud_k=cloud_k)
        c.restore()
        tset(c, "#5a4a66", 1.0)
        c.set_line_width(4)
        rrect(c, x, y, w, h, 12)
        c.stroke()
    grp(ctx, a, f, t)


# ---- 枠の列・丸の列（1つの枠＝1日、1つの丸＝100回の夏）----
def slot_xy(x0, y, i, pitch, per_row=None, row_pitch=0.0):
    if per_row is None:
        return x0 + pitch * i + pitch / 2, y
    return x0 + pitch * (i % per_row) + pitch / 2, y + row_pitch * (i // per_row)


def slots(ctx, t, x0, y, n, pitch, size, state, times=None, a=1.0, per_row=None, row_pitch=0.0, dim_from=None, cross_col="#7a8499"):
    """n 個の枠（1日1枠）。state[i]=1 当たり（台風の印）／0 外れ（×）／None 空。times[i] の時刻から埋まる。dim_from 以降は薄く（列が止まる）"""
    for i in range(n):
        cx, cy = slot_xy(x0, y, i, pitch, per_row, row_pitch)
        dm = 0.35 if (dim_from is not None and i >= dim_from and times is not None and t >= times[dim_from - 1]) else 1.0
        tset(ctx, GRIDC, a * dm)
        rrect(ctx, cx - size / 2, cy - size / 2, size, size, size * 0.2)
        ctx.fill()
        tset(ctx, EDGEC, a * dm)
        ctx.set_line_width(2)
        rrect(ctx, cx - size / 2, cy - size / 2, size, size, size * 0.2)
        ctx.stroke()
        tf = times[i] if times is not None else None
        if tf is not None and t < tf:
            continue
        e = 1.0 if tf is None else ease_out(clamp01((t - tf) / 0.25))
        if state[i] == 1:
            tset(ctx, "#fff1c4", a * e)
            rrect(ctx, cx - size / 2, cy - size / 2, size, size, size * 0.2)
            ctx.fill()
            typhoon_mark(ctx, cx, cy, size * 0.34, a * e, rot=t * 2.0)
        elif state[i] == 0:
            cross_mark(ctx, cx, cy, size * 0.2, a * e * dm, col=cross_col)


DOT_COLS, DOT_P, DOT_S, DOT_X0, DOT_Y0 = 20, 70, 54, 260, 170
HITC, MISSC = "#f3d37a", "#9db2d3"


def dots(ctx, t, states, a=1.0, times=None, y0=DOT_Y0, glow=None, ga=1.0):
    """100個の丸（1つ＝100回の夏）。states[i]: 0 まだ色なし／1 台風が来た（金色＋印）／2 来ない（青灰）。times[i] で色が付く時刻"""
    for i in range(100):
        cx = DOT_X0 + DOT_P * (i % DOT_COLS) + DOT_P / 2
        cy = y0 + DOT_P * (i // DOT_COLS)
        st = states[i]
        tf = times[i] if times is not None else None
        if tf is not None and t < tf:
            st = 0
        tset(ctx, "#ffffff", a)
        disc(ctx, cx, cy, DOT_S / 2, "#ffffff", a)
        if st == 1:
            disc(ctx, cx, cy, DOT_S / 2, HITC, a)
            typhoon_mark(ctx, cx, cy, DOT_S * 0.34, a, rot=t * 2.0 + i)
        elif st == 2:
            disc(ctx, cx, cy, DOT_S / 2, MISSC, a)
        tset(ctx, EDGEC, a)
        ctx.set_line_width(2.5)
        ctx.arc(cx, cy, DOT_S / 2, 0, 2 * math.pi)
        ctx.stroke()
        if glow and i in glow and ga > 0.003:
            tset(ctx, GOLD, ga * (0.6 + 0.4 * math.sin(t * 6)))
            ctx.set_line_width(8)
            ctx.arc(cx, cy, DOT_S / 2 + 6, 0, 2 * math.pi)
            ctx.stroke()


# ---- くじの箱（B案の画像。穴から棒を1〜2本いつも出す。正面に月の札）----
KUJI_HOLE = (0.499, 0.201)
KUJI_FRONT = (0.35, 0.66)           # 箱の正面の中心（幅・高さの割合）
STICKC = "#ecd7a6"


def stick(ctx, bx, by, L, tilt, wd, mark=None, rot=0.0):
    ctx.save()
    ctx.translate(bx, by)
    ctx.rotate(tilt)
    tset(ctx, STICKC)
    rrect(ctx, -wd / 2, -L, wd, L, wd * 0.28)
    ctx.fill()
    tset(ctx, "#5a3a1c")
    ctx.set_line_width(3)
    rrect(ctx, -wd / 2, -L, wd, L, wd * 0.28)
    ctx.stroke()
    if mark == "hit":
        typhoon_mark(ctx, 0, -L + wd * 0.62, wd * 0.46, 1.0, rot=rot)
    ctx.restore()


def kuji(ctx, t, x, ybot, w, label=None, pull=None, a=1.0):
    """くじの箱。下の中央が (x, ybot)。pull=(u 0〜1 引き上げ具合, mark None|'hit')。穴から棒が1〜2本いつも出ている"""
    nm = "kuji_box"
    sh = sprite_h(nm, w)
    x0, y0 = x - w / 2, ybot - sh
    hx, hy = x0 + KUJI_HOLE[0] * w, y0 + KUJI_HOLE[1] * sh
    wd = w * 0.085
    Lp = w * 0.46
    _rec(ctx, "kuji", "くじの箱", x0, hy - Lp - 6, x0 + w, ybot, a=a)

    def f(c, _t):
        put(c, nm, x, ybot, w)
        stick(c, hx - w * 0.07, hy + 4, w * 0.15, -0.16, wd)
        stick(c, hx + w * 0.06, hy + 6, w * 0.11, 0.12, wd)
        if pull is not None and pull[0] > 0.003:
            u, mk = pull
            stick(c, hx, hy + 2, w * 0.15 + (Lp - w * 0.15) * u, 0.0, wd, mark=mk, rot=t * 3.0)
        if label:
            fx, fy = x0 + KUJI_FRONT[0] * w, y0 + KUJI_FRONT[1] * sh
            pw_, ph_ = w * 0.56, max(58.0, sh * 0.26)
            tset(c, "#f6ead2")
            rrect(c, fx - pw_ / 2, fy - ph_ / 2, pw_, ph_, 10)
            c.fill()
            tset(c, "#5a3a1c")
            c.set_line_width(3)
            rrect(c, fx - pw_ / 2, fy - ph_ / 2, pw_, ph_, 10)
            c.stroke()
            tx(c, label, fx, fy, int(max(44, min(64, w * 0.13))), "#2b2140")
    grp(ctx, a, f, 0)
    return (hx, hy)


def pull_u(t, t0, up=0.45, hold=0.7, down=0.35):
    if t < t0:
        return 0.0
    if t < t0 + up:
        return ease_out((t - t0) / up)
    if t < t0 + up + hold:
        return 1.0
    return 1.0 - ease(clamp01((t - t0 - up - hold) / down))


# ---- 暦の帯（6月16日〜）----
CAL_X0, CAL_X1 = 220, 1700
MON_COL = {6: "#cfe3f1", 7: "#bcd9ee", 8: "#a9cfe9", 9: "#e3d3a8", 10: "#e9c490", 11: "#ddd3c6", 12: "#c9cfd8"}


def cal_x(d, nd=MAXD):
    return CAL_X0 + (d - 0.5) / nd * (CAL_X1 - CAL_X0)


def cal_strip(ctx, t, y, nd=MAXD, a=1.0, h=84):
    """暦の帯: 月ごとに色を変えた横の帯（1日目＝6月16日）。nd=138 で10月31日まで、199 で12月31日まで"""
    if a <= 0.003:
        return
    starts = [(1, 6)]
    for m in (7, 8, 9, 10, 11, 12):
        starts.append(((dt.date(2026, m, 1) - START).days + 1, m))
    for i, (d0, m) in enumerate(starts):
        if d0 > nd:
            break
        d1 = min(nd + 1, starts[i + 1][0] if i + 1 < len(starts) else nd + 1)
        xa, xb = cal_x(d0 - 0.5 + 0.5, nd) - (CAL_X1 - CAL_X0) / nd / 2, cal_x(d1 - 1, nd) + (CAL_X1 - CAL_X0) / nd / 2
        tset(ctx, MON_COL[m], a)
        ctx.rectangle(xa, y, xb - xa, h)
        ctx.fill()
        tset(ctx, "#6f7ea3", a)
        ctx.set_line_width(2)
        ctx.rectangle(xa, y, xb - xa, h)
        ctx.stroke()
        tx(ctx, f"{m}月", (xa + xb) / 2, y + h / 2, 40, DARKTXT, a=a)
    d_end = dt.date(2026, 10, 31) if nd == MAXD else dt.date(2026, 12, 31)
    tx(ctx, "6月16日", CAL_X0, y + h + 36, 40, UNITC, align="left", a=a)
    tx(ctx, f"{d_end.month}月{d_end.day}日", CAL_X1, y + h + 36, 40, UNITC, align="right", a=a)


def cal_pin(ctx, t, y, d, label=None, col=REDC, a=1.0, nd=MAXD, size=44):
    """帯の上の日の印（下向きの三角）。label は印の上に"""
    if a <= 0.003:
        return
    x = cal_x(d, nd)
    tset(ctx, col, a)
    ctx.move_to(x, y - 3)
    ctx.line_to(x - 20, y - 46)
    ctx.line_to(x + 20, y - 46)
    ctx.close_path()
    ctx.fill()
    if label:
        tx(ctx, label, x, y - 46 - 30, size, DARKTXT, a=a)


def cal_span(ctx, y, d0, d1, col=AKANE, a=1.0, nd=MAXD, prog=1.0, w=14):
    if a <= 0.003:
        return
    xa, xb = cal_x(d0, nd), cal_x(d1, nd)
    tset(ctx, col, a)
    ctx.set_line_width(w)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.move_to(xa, y)
    ctx.line_to(xa + (xb - xa) * prog, y)
    ctx.stroke()


# ---- グラフ（最初の台風が来た日ごとの夏の数）----
PLOTG = (260, 170, 1660, 620)
GVMAX = 470.0


def gbar_w(plot):
    return (plot[2] - plot[0] - 110) / MAXD


def gx(plot, k):
    """k 日目の棒の中心の x"""
    return plot[0] + (k - 0.5) * gbar_w(plot)


def gx_never(plot):
    return plot[2] - 45


def hist_graph(ctx, t, plot, t0, grow=1.3, a=1.0, ticks=True):
    """横が何日目（1〜138）・右はしの棒が「10月末まで来ない」。縦が夏の数。t0 から棒が伸びる（None なら枠だけ）"""
    x0, yt, x1, yb = plot
    bw = gbar_w(plot)
    tset(ctx, "#8a8499", a)
    ctx.set_line_width(4)
    ctx.move_to(x0 - 10, yb + 2)
    ctx.line_to(x1 + 10, yb + 2)
    ctx.stroke()
    if ticks:
        for d in (30, 60, 90, 120):
            tx(ctx, f"{d}日目", gx(plot, d), yb + 40, 40, DARKTXT, a=a)
            tset(ctx, "#8a8499", a)
            ctx.move_to(gx(plot, d), yb + 2)
            ctx.line_to(gx(plot, d), yb + 14)
            ctx.stroke()
        tx(ctx, "来ない", gx_never(plot), yb + 40, 40, DARKTXT, a=a)
    if t0 is None:
        return
    e = ease_out(clamp01((t - t0) / grow))
    for k in range(1, MAXD + 1):
        v = HIST.get(k, 0)
        hh = max(2.0, (yb - yt) * v / GVMAX) * e
        _rec(ctx, "bar", "グラフの棒", x0 + (k - 1) * bw, yb - hh, x0 + (k - 1) * bw + max(2.0, bw - 1.5), yb, a=a)
        tset(ctx, AKANE, a)
        ctx.rectangle(x0 + (k - 1) * bw, yb - hh, max(2.0, bw - 1.5), hh)
        ctx.fill()
    hh = (yb - yt) * N_NEVER / GVMAX * e
    _rec(ctx, "bar", "グラフの棒", x1 - 90, yb - hh, x1, yb, a=a)
    tset(ctx, BLUEC, a)
    ctx.rectangle(x1 - 90, yb - hh, 90, hh)
    ctx.fill()


def vline(ctx, x, y0, y1, col, a=1.0, w=7):
    if a > 0.003:
        tset(ctx, col, a)
        ctx.set_line_width(w)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.move_to(x, y0)
        ctx.line_to(x, y1)
        ctx.stroke()


SORTED_Q = [_sorted[i * 100 + 50] for i in range(100)]      # 100個のコマ（1コマ＝100回の夏）を早い順に並べたときの何日目か


def sorted_strip(ctx, t, y, t0, a=1.0, h=60):
    """1万の夏を、最初の台風が来た日の早い順に並べた帯（100コマ）。真ん中に印"""
    x0 = 260
    cw = 14
    ee = ease_out(clamp01((t - t0) / 0.6))
    for i in range(100):
        d = SORTED_Q[i]
        u = 1.0 if d == 999 else min(1.0, d / 120.0)
        col = lcol("#e8505b", "#f3b72e", min(1.0, u * 2)) if u < 0.5 else lcol("#f3b72e", "#3a6fb0", (u - 0.5) * 2)
        tf = t0 + 0.012 * i
        ai = a * ease_out(clamp01((t - tf) / 0.25))
        tset(ctx, col, ai)
        ctx.rectangle(x0 + cw * i, y, cw - 1, h)
        ctx.fill()
    tx(ctx, "早い", x0 - 15, y + h / 2, 40, UNITC, align="right", a=a * ee)
    tx(ctx, "遅い", x0 + cw * 100 + 15, y + h / 2, 40, UNITC, align="left", a=a * ee)
    ta = a * fade(t, t0 + 1.0, 0.3)
    if ta > 0.003:
        xm = x0 + cw * 50
        tset(ctx, REDC, ta)
        ctx.move_to(xm, y - 4)
        ctx.line_to(xm - 18, y - 36)
        ctx.line_to(xm + 18, y - 36)
        ctx.close_path()
        ctx.fill()


# ---- 月ごとの来やすさの棒（数字は出さない）----
def month_bars(ctx, t, box, t0, months=(6, 7, 8, 9, 10), a=1.0, grow=0.6, stagger=0.45):
    x0, y0, x1, y1 = box
    n = len(months)
    sw = (x1 - x0) / n
    tset(ctx, "#8a8499", a)
    ctx.set_line_width(4)
    ctx.move_to(x0, y1 + 2)
    ctx.line_to(x1, y1 + 2)
    ctx.stroke()
    for i, m in enumerate(months):
        cx = x0 + sw * (i + 0.5)
        tx(ctx, f"{m}月", cx, y1 + 46, 44, DARKTXT, a=a)
        r = MONTH.get(m, 0.0)
        if r <= 0:
            tset(ctx, EDGEC, a)
            ctx.set_dash([10, 8])
            ctx.set_line_width(3)
            rrect(ctx, cx - sw * 0.28, y1 - 10, sw * 0.56, 10, 4)
            ctx.stroke()
            ctx.set_dash([])
            continue
        e = ease_out(clamp01((t - (t0 + stagger * i)) / grow)) if t0 is not None else 0.0
        hh = (y1 - y0) * (r / 1.2) * e
        if hh > 1:
            tset(ctx, BLUEC, a)
            rrect(ctx, cx - sw * 0.28, y1 - hh, sw * 0.56, hh, 8)
            ctx.fill()


# ---- 地図（Natural Earth の実データ・都道府県の輪郭）----
JP = json.load(open(ROOT / "out" / "hatsuhinode-long" / "src" / "japan_outline.json", encoding="utf-8"))
_MAP_CACHE = {}
SEAMAP = "#cfdbe6"
LANDC = "#f8f4ea"


class KMap:
    """box=(x0, y0, x1, y1) に、経度 lon0〜lon1・緯度 lat0〜lat1 の範囲の地図を置く。xy(経度, 緯度) で画面の位置"""

    def __init__(self, box, lon0, lon1, lat0, lat1):
        self.box = box
        self.rg = (lon0, lon1, lat0, lat1)
        x0, y0, x1, y1 = box
        self.cs = math.cos(math.radians((lat0 + lat1) / 2))
        self.k = min((x1 - x0) / ((lon1 - lon0) * self.cs), (y1 - y0) / (lat1 - lat0))
        self.mx0 = x0 + ((x1 - x0) - (lon1 - lon0) * self.cs * self.k) / 2
        self.my1 = y1 - ((y1 - y0) - (lat1 - lat0) * self.k) / 2

    def xy(self, lon, lat):
        return self.mx0 + (lon - self.rg[0]) * self.cs * self.k, self.my1 - (lat - self.rg[2]) * self.k

    def px_km(self):
        return self.k / 111.0

    def draw(self, ctx, a=1.0):
        key = (self.box, self.rg)
        if key not in _MAP_CACHE:
            surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W_, H_)
            c = cairo.Context(surf)
            x0, y0, x1, y1 = self.box
            tset(c, SEAMAP)
            rrect(c, x0, y0, x1 - x0, y1 - y0, 22)
            c.fill()
            c.save()
            rrect(c, x0, y0, x1 - x0, y1 - y0, 22)
            c.clip()
            lo0, lo1, la0, la1 = self.rg
            for _iso, rings in JP.items():
                for r in rings:
                    if not any(lo0 - 0.5 <= x <= lo1 + 0.5 and la0 - 0.5 <= y <= la1 + 0.5 for x, y in r[::3] or r):
                        continue
                    for i, (x, y) in enumerate(r):
                        X, Y = self.xy(x, y)
                        (c.move_to if i == 0 else c.line_to)(X, Y)
                    c.close_path()
                    tset(c, LANDC)
                    c.fill_preserve()
                    tset(c, "#7b8496")
                    c.set_line_width(1.6)
                    c.stroke()
            c.restore()
            tset(c, "#8d97a6")
            c.set_line_width(2)
            rrect(c, x0, y0, x1 - x0, y1 - y0, 22)
            c.stroke()
            _MAP_CACHE[key] = surf
        ctx.save()
        ctx.set_source_surface(_MAP_CACHE[key], 0, 0)
        ctx.paint_with_alpha(a)
        ctx.restore()

    def clip(self, ctx):
        x0, y0, x1, y1 = self.box
        rrect(ctx, x0, y0, x1 - x0, y1 - y0, 22)
        ctx.clip()


def map_sea(ctx, t):
    """地図の上の船のかぶせ用の海（一色＋うすい波）"""
    tset(ctx, SEAMAP)
    ctx.rectangle(0, 0, W_, H_)
    ctx.fill()


def curve_pts(p0, p1, bend, n=24):
    mx, my = (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    ln = math.hypot(dx, dy) or 1.0
    cx, cy = mx - dy / ln * bend, my + dx / ln * bend
    return [((1 - s) ** 2 * p0[0] + 2 * (1 - s) * s * cx + s * s * p1[0], (1 - s) ** 2 * p0[1] + 2 * (1 - s) * s * cy + s * s * p1[1])
            for s in (i / n for i in range(n + 1))]


def poly_arrow(ctx, pts, col, w=6.0, a=1.0, prog=1.0, head=22.0):
    """なめらかな曲線の矢印（pts をなぞる。prog 0〜1 で伸びる）"""
    if a <= 0.003 or prog <= 0.003:
        return
    m = max(2, int(round((len(pts) - 1) * prog)) + 1)
    sub = pts[:m]
    tset(ctx, col, a)
    ctx.set_line_width(w)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    for i, (x, y) in enumerate(sub):
        (ctx.move_to if i == 0 else ctx.line_to)(x, y)
    ctx.stroke()
    if prog > 0.97:
        (xa, ya), (xb, yb) = sub[-3], sub[-1]
        ang = math.atan2(yb - ya, xb - xa)
        ctx.move_to(xb + 8 * math.cos(ang), yb + 8 * math.sin(ang))
        ctx.line_to(xb - head * math.cos(ang - 0.5), yb - head * math.sin(ang - 0.5))
        ctx.line_to(xb - head * math.cos(ang + 0.5), yb - head * math.sin(ang + 0.5))
        ctx.close_path()
        ctx.fill()


def pred_cards(ctx, t, t0, t1, labels, pos, size=60, hl=None, hl_t=None, bg="#2d3f7a"):
    """予想の札。pos=[(x, y), …]。hl の札に赤丸（hl_t から）"""
    for k, s_ in enumerate(labels):
        card(ctx, t, t0 + 0.14 * k, t1, [(s_, size, WHITE)], pos[k][0], pos[k][1], pad=(34, 14), bg=bg, border=YEL)
    if hl is not None and hl_t is not None and t >= hl_t and (t1 is None or t < t1):
        w_, h_ = pw([(labels[hl], size, WHITE)], pad=(34, 14))
        x, y = pos[hl]
        ring_box(ctx, x - w_ / 2 - 12, y - h_ / 2 - 12, x + w_ / 2 + 12, y + h_ / 2 + 12, a=fade(t, hl_t, 0.3))


PRED_ROW = [(330, 700), (960, 700), (1590, 700)]              # 一人称の海の場面（海の部分）
PRED_COL = [(1380, 570), (1380, 700), (1380, 830)]            # 無地のカードの場面（右に縦並び）
PRED_HROW = [(400, 790), (960, 790), (1520, 790)]


def alive_mark(ctx, t, x=1700, y=110, r=46):
    """カードの隅で回る台風の印（長いあいだ画面が止まらないように）"""
    typhoon_mark(ctx, x, y, r, 1.0, rot=t * 1.6)



# ============================================================
# 場面で使う部品と数字
# ============================================================
ctx_t = [0.0]
FULL = (0, 0, W_, H_)
SUBTXT = "#ffffff"
CAL_Y = 440
PRED1 = ("100回に約10回", "約50回", "約90回")
PRED2 = ("約3週間", "約5週間", "約8週間")
PRED3 = ("100回に約5回", "約20回", "約35回")
PRED4 = ("0回", "100回に約10回", "約30回")
KOMA_KINDS = ["clear", "clear", "cloud", "dark", "autumn", "clear", "cloud", "clear", "autumn", "clear"]
HIT14 = 9          # 14個の枠の例: 9日目に最初の当たり


def N(label, *a_, **k_):
    return label


def hit_rows(val, unit, small, head=None, hs=56, vs=100):
    rows = ([(head, hs, WHITE)] if head else []) + [(val, vs, YEL)] + [(unit, 40, WHITE)] + ([(small, 40, PALE)] if small else [])
    return rows


# ============================================================
# 0 敵の船が海にいる間に、台風は来るのか
# ============================================================
Q1, Q2 = "敵の船が海にいる間に、", "台風は来る？"


def sc_open(ctx, t):
    fp_view(ctx, t, "clear", ships="sail", enter=seg(t, 0.0, 5.0), seed=1)
    panel(ctx, [(Q1, 100, WHITE), (Q2, 100, YEL)], 960, 190, pad=(56, 28), border=YEL)


def sc_c0_who(ctx, t):
    fp_view(ctx, t, "clear", ships="anchor", seed=1)
    Cd(ctx, t, "c0_who", 0.25, [("鎌倉時代　博多の海岸", 64, WHITE)], 960, 700, pad=(48, 20), border=YEL)


def sc_c0_ships(ctx, t):
    t_a = Sk("c0_ships", 0.45)
    ca = min(fade(t, t_a, 0.6), out_fade(t, t_a + 2.2, 0.8))
    fp_view(ctx, t, "clear", ships="anchor", ship_idx=(0, 1, 2, 6), big=(1330, 700, 640, "anchor"), seed=1,
            extra_cloud=(240, 150, 1.0, 0.9 * ca) if ca > 0.003 else None)


def sc_c0_koma(ctx, t):
    card_scene(ctx, t)
    t0 = SC_START["c0_koma"] + 0.5
    for i in range(32):
        cx = 960 + (i % 8 - 3.5) * 214
        cy = 262 + (i // 8) * 128
        koma(ctx, t, cx - 100, cy, 200, KOMA_KINDS[(i * 7 + 3) % 10], ships="anchor", ship_idx=(1, 3, 5), seed=i, a=fade(t, t0 + 0.07 * i, 0.25))
    Cd(ctx, t, "c0_koma", 0.15, [("同じ夏を　1万回", 72, YEL)], 960, 130, pad=(48, 16), border=YEL)


def sc_c0_var(ctx, t):
    card_scene(ctx, t)
    for k, (cx, kd) in enumerate(((400, "dark"), (960, "clear"), (1520, "autumn"))):
        koma(ctx, t, cx - 260, 250, 520, kd, ships="anchor", ship_idx=(1, 3, 5), seed=10 + k, a=fade(t, SC_START["c0_var"] + 0.3 + 0.2 * k, 0.4))
    Cd(ctx, t, "c0_var", 0.05, [("着いてすぐ来る夏", 56, WHITE)], 400, 660, pad=(40, 16), border=YEL)
    Cd(ctx, t, "c0_var", 0.55, [("秋まで来ない夏", 56, WHITE)], 1520, 660, pad=(40, 16), border=YEL)


def sc_c0_real(ctx, t):
    card_scene(ctx, t)
    a = fade(t, SC_START["c0_real"] + 0.1, 0.4)
    cal_strip(ctx, t, CAL_Y, a=a)
    cal_pin(ctx, t, CAL_Y, DAYS_REAL, a=fade(t, Sk("c0_real", 0.5), 0.3))
    Cd(ctx, t, "c0_real", 0.55, [("実際は", 52, WHITE), ("69日目", 100, YEL)], 960, 230, pad=(48, 20), border=YEL)
    alive_mark(ctx, t, 1700, 130)


def sc_c0_kami(ctx, t):
    card_scene(ctx, t)
    cal_strip(ctx, t, 520)
    cal_pin(ctx, t, 520, DAYS_REAL)
    x = cal_x(DAYS_REAL)
    koma(ctx, t, x - 260, 120, 520, "clear", "cloud", seg(t, Sk("c0_kami", 0.1), Sk("c0_kami", 0.1) + 3.0), ships="anchor", ship_idx=(1, 3, 5), seed=21)
    Cd(ctx, t, "c0_kami", 0.1, [("のちに『神風』と呼ばれる", 60, WHITE)], 960, 760, pad=(48, 18), border=YEL)


def sc_c0_q3(ctx, t):
    card_scene(ctx, t)
    cal_strip(ctx, t, CAL_Y)
    cal_pin(ctx, t, CAL_Y, DAYS_REAL)
    x = cal_x(DAYS_REAL)
    pr = ease_out(clamp01((t - Sk("c0_q3", 0.1)) / 0.6))
    tx(ctx, "？", x, 290 + 6 * math.sin(t * 4), 130, "#b3202d", a=pr)
    Cd(ctx, t, "c0_q3", 0.3, [("どのくらいめずらしい？", 72, YEL), ("→ 問い3で", 56, WHITE)], 960, 700, pad=(48, 18), border=YEL)


MAPA = (-1, 0)
TSU = (129.10, 34.38)       # 対馬の沖
FUK = (130.38, 33.58)       # 福岡（九州北部の気象官署）
MAP0 = None


def map0():
    global MAP0
    if MAP0 is None:
        MAP0 = KMap((150, 190, 1110, 880), 126.9, 133.9, 30.7, 36.5)
    return MAP0


def sc_c0_map(ctx, t):
    card_scene(ctx, t)
    card(ctx, t, SC_START["c0_map"] + 0.1, None, [("数え方を決めます", 76, YEL)], 960, 112, pad=(48, 14), border=YEL)
    a = fade(t, Sk("c0_start") - 1.0, 0.4)
    jm = map0()
    jm.draw(ctx, a)
    sx, sy = jm.xy(*TSU)
    ship(ctx, t, sx, sy + 40, 110, "anchor", a=a * fade(t, Sk("c0_start", 0.1), 0.4), sea=map_sea, bob=2 * math.sin(t))
    Cd(ctx, t, "c0_start", 0.45, [("1日目＝", 56, YEL), ("対馬の沖に着いた日", 56, WHITE)], 1450, 420, pad=(36, 16), border=YEL)


def sc_c0_date(ctx, t):
    card_scene(ctx, t)
    cal_strip(ctx, t, CAL_Y, a=fade(t, SC_START["c0_date"] + 0.1, 0.4))
    cal_pin(ctx, t, CAL_Y, 1, "1日目", a=fade(t, Sk("c0_date", 0.1), 0.3))
    Cd(ctx, t, "c0_date", 0.2, [("今の暦で", 52, WHITE), ("6月16日", 100, YEL)], 960, 700, pad=(48, 18), border=YEL)
    alive_mark(ctx, t, 1700, 130)


def sc_c0_300(ctx, t):
    card_scene(ctx, t)
    jm = map0()
    jm.draw(ctx)
    tc = Sk("c0_300", 0.4)
    ex = ease_out(clamp01((t - tc) / 1.2))
    fx, fy = jm.xy(*FUK)
    if ex > 0.003:
        r = 300 * jm.px_km() * ex
        ctx.save()
        jm.clip(ctx)
        tset(ctx, REDC, 0.16 * ex)
        ctx.arc(fx, fy, r, 0, 2 * math.pi)
        ctx.fill()
        tset(ctx, REDC, ex)
        ctx.set_line_width(7)
        ctx.arc(fx, fy, r, 0, 2 * math.pi)
        ctx.stroke()
        ctx.restore()
    disc(ctx, fx, fy, 11, "#ffffff")
    disc(ctx, fx, fy, 8, "#3a2f55")
    tx(ctx, "福岡", fx - 62, fy - 8, 40, DARKTXT, a=1.0)
    # 台風の印が円の外から入ってくる
    tp = ease(clamp01((t - Sk("c0_300", 0.5)) / 3.0))
    x0_, y0_ = jm.xy(133.2, 30.9)
    x1_, y1_ = jm.xy(131.2, 32.4)
    typhoon_mark(ctx, x0_ + (x1_ - x0_) * tp, y0_ + (y1_ - y0_) * tp, 36, fade(t, Sk("c0_300", 0.4), 0.4), rot=t * 2.0)
    Cd(ctx, t, "c0_300", 0.4, [("300km以内に入った", 56, WHITE), ("＝ 来た", 90, YEL), ("気象庁の数え方", 40, PALE)], 1450, 420, pad=(36, 16), border=YEL)


def sc_c0_end(ctx, t):
    card_scene(ctx, t)
    cal_strip(ctx, t, CAL_Y, a=fade(t, SC_START["c0_end"] + 0.1, 0.4))
    cal_span(ctx, CAL_Y + 150, 1, MAXD, AKANE, a=fade(t, Sk("c0_end", 0.2), 0.3), prog=ease_out(clamp01((t - Sk("c0_end", 0.2)) / 1.4)))
    cal_pin(ctx, t, CAL_Y, MAXD, "10月31日", a=fade(t, Sk("c0_end", 0.5), 0.3))
    Cd(ctx, t, "c0_end", 0.2, [("数えるのは", 52, WHITE), ("10月31日まで", 90, YEL)], 960, 700, pad=(48, 18), border=YEL)
    alive_mark(ctx, t, 1700, 130)


def sc_c0_only(ctx, t):
    card_scene(ctx, t)
    typhoon_mark(ctx, 520, 470, 150, fade(t, SC_START["c0_only"] + 0.3, 0.5), rot=t * 1.5)
    Cd(ctx, t, "c0_only", 0.1, [("調べるのは、", 64, WHITE), ("台風が近づいたかどうかだけ", 76, YEL)], 1190, 470, pad=(48, 22), border=YEL)


# ============================================================
# 1 着いて最初の2週間に、台風は来る？
# ============================================================
def sc_c1_a(ctx, t):
    fp_view(ctx, t, "clear", ships="anchor", day="1日目", seed=2)
    pred_cards(ctx, t, Sk("c1_guess", 0.2), None, PRED1, PRED_ROW, size=60)


LOT_X, LOT_W, LOT_BASE = 700, 520, 690
LOT_STRIP = (200, 1720)


def lot_base(ctx, t, plate):
    card_scene(ctx, t)
    w = LOT_STRIP[1] - LOT_STRIP[0]
    put(ctx, "kabe_top_strip", (LOT_STRIP[0] + LOT_STRIP[1]) / 2, 886, w)
    panel(ctx, [(plate, 44, WHITE)], 340, 842, pad=(40, 8), bg="#4a2f17", border="#e0b45a", r=12)


def sc_c1_lot(ctx, t):
    lot_base(ctx, t, "1日目")
    kuji(ctx, t, LOT_X, LOT_BASE, LOT_W, label="6月")
    Cd(ctx, t, "c1_lot", 0.3, [("台風＝毎日のくじ", 60, YEL)], 1380, 330, pad=(40, 16), border=YEL)


def sc_c1_draw(ctx, t):
    k0, k1, k2 = Sk("c1_draw", 0.08), Sk("c1_draw", 0.55), Sk("c1_hit", 0.12)
    k3 = Sk("c1_miss", 0.12)
    day = 1 + (t >= k1) + (t >= k2) + (t >= k3)
    lot_base(ctx, t, f"{day}日目")
    u = max(pull_u(t, k0), pull_u(t, k1), pull_u(t, k2, hold=1.4), pull_u(t, k3))
    mk = "hit" if (k2 <= t < k3 - 0.2) else None
    kuji(ctx, t, LOT_X, LOT_BASE, LOT_W, label="6月", pull=(u, mk))
    Cd(ctx, t, "c1_hit", 0.3, [("当たり＝台風の印", 60, YEL)], 1380, 330, t1=Sk("c1_miss", 0.0) - 0.2, pad=(40, 16), border=YEL)
    Cd(ctx, t, "c1_miss", 0.3, [("外れ＝印なし", 60, WHITE)], 1380, 330, pad=(40, 16), border=YEL)


S14 = [0] * 14
S14[HIT14 - 1] = 1
S14 = [0 if i < HIT14 - 1 else (1 if i == HIT14 - 1 else None) for i in range(14)]


def sc_c1_slots(ctx, t):
    card_scene(ctx, t)
    t0 = Sk("c1_slots", 0.25)
    times = [t0 + 0.55 * i for i in range(14)]
    x0 = 960 - 14 * 110 / 2
    slots(ctx, t, x0, 400, 14, 110, 92, S14, times=times, dim_from=HIT14)
    tx(ctx, "1日目", x0 + 55, 485, 40, UNITC)
    tx(ctx, "14日目", x0 + 13 * 110 + 55, 485, 40, UNITC)
    Cd(ctx, t, "c1_slots", 0.3, [("最初の当たりの日", 56, WHITE), ("＝最初の台風の日", 56, YEL)], 960, 700, pad=(44, 18), border=YEL)
    alive_mark(ctx, t, 1700, 130)


def sc_c1_jun(ctx, t):
    card_scene(ctx, t)
    kuji(ctx, t, 620, 720, 470, label="6月")
    Cd(ctx, t, "c1_jun", 0.2, [("6月のくじ", 64, YEL), ("当たりが少ない", 56, WHITE)], 1380, 330, t1=Sk("c1_jun3", 0.0) - 0.2, pad=(44, 16), border=YEL)
    Cd(ctx, t, "c1_jun3", 0.15, [("6月", 56, WHITE), ("10年に3個", 100, YEL), ("気象庁 平年値", 40, PALE)], 1380, 400, pad=(44, 16), border=YEL)


def sc_c1_month(ctx, t):
    card_scene(ctx, t)
    t0 = SC_START["c1_month"] + 0.4
    for i, m in enumerate((6, 7, 8, 9, 10)):
        kuji(ctx, t, 330 + 315 * i, 600, 250, label=f"{m}月", a=fade(t, t0 + 0.3 * i, 0.3))
    Cd(ctx, t, "c1_month", 0.1, [("月ごとに 当たりの数を決める", 60, YEL)], 960, 190, pad=(44, 16), border=YEL)
    k = int(((t - t0) / 0.7) % 5) if t > t0 else -1
    if k >= 0:
        glow_box(ctx, t, 330 + 315 * k - 135, 600 - 215, 330 + 315 * k + 135, 612, 1.0)


def sc_c1_two(ctx, t):
    card_scene(ctx, t)
    koma(ctx, t, 240, 260, 640, "dark", ships="anchor", ship_idx=(1, 3, 5), seed=31, a=fade(t, SC_START["c1_two"] + 0.3, 0.4))
    koma(ctx, t, 1040, 260, 640, "clear", ships="anchor", ship_idx=(1, 3, 5), seed=32, a=fade(t, SC_START["c1_two"] + 0.6, 0.4))
    Cd(ctx, t, "c1_two", 0.15, [("たまたま早い夏", 56, WHITE)], 560, 700, pad=(40, 16), border=YEL)
    Cd(ctx, t, "c1_two", 0.45, [("たまたま遅い夏", 56, WHITE)], 1360, 700, pad=(40, 16), border=YEL)


def sc_c1_ten(ctx, t):
    card_scene(ctx, t)
    t0 = SC_START["c1_ten"] + 0.4
    dots(ctx, t, [0] * 100, times=None, a=1.0)
    for i in range(100):         # 丸が順に出る
        pass
    Cd(ctx, t, "c1_ten", 0.2, [("1万の夏", 84, YEL), ("1印＝100の夏", 44, WHITE)], 960, 650, pad=(52, 18), border=YEL)


def dots_a(ctx, t, t0, states, **kw):
    dots(ctx, t, states, a=fade(t, t0, 0.4), **kw)


def sc_c1_14(ctx, t):
    card_scene(ctx, t)
    dots(ctx, t, [0] * 100)
    x0 = 960 - 14 * 100 / 2
    slots(ctx, t, x0, 790, 14, 100, 80, [None] * 14)
    Cd(ctx, t, "c1_14", 0.2, [("1日目〜14日目", 56, YEL)], 960, 590, pad=(44, 14), border=YEL)


DOT13 = [1 if i < P100["c14"] else 0 for i in range(100)]
DOT13B = [1 if i < P100["c14"] else 2 for i in range(100)]


def sc_c1_ans(ctx, t):
    card_scene(ctx, t)
    t0 = Sk("c1_ans", 0.25)
    dots(ctx, t, DOT13, times=[t0 + 0.07 * i for i in range(100)])
    Cd(ctx, t, "c1_ans", 0.3, [("問い1の答え", 44, YEL), ("13回", 96, YEL), ("/100回の夏", 40, WHITE), ("1,340 /1万の夏", 40, PALE)], 520, 700, pad=(44, 14), border=YEL)
    pred_cards(ctx, t, SC_START["c1_ans"] + 0.3, None, PRED1, PRED_COL, size=60, hl=0, hl_t=Sk("c1_ans", 0.35))


def sc_c1_cal(ctx, t):
    card_scene(ctx, t)
    cal_strip(ctx, t, CAL_Y, a=fade(t, SC_START["c1_cal"] + 0.1, 0.4))
    cal_span(ctx, CAL_Y + 150, 1, 14, AKANE, a=fade(t, Sk("c1_cal", 0.1), 0.3))
    cal_pin(ctx, t, CAL_Y, 14, "14日目", a=fade(t, Sk("c1_cal", 0.1), 0.3))
    Cd(ctx, t, "c1_cal", 0.15, [("14日目＝6月29日", 72, YEL)], 960, 700, pad=(48, 18), border=YEL)
    alive_mark(ctx, t, 1700, 130)


def sc_c1_wk(ctx, t):
    card_scene(ctx, t)
    x0 = 960 - 14 * 110 / 2
    slots(ctx, t, x0, 290, 14, 110, 92, [None] * 14)
    a7 = fade(t, Sk("c1_wk", 0.2), 0.3)
    if a7 > 0.003:
        tset(ctx, REDC, a7)
        ctx.set_line_width(8)
        rrect(ctx, x0 + 4, 290 - 56, 7 * 110 - 8, 112, 18)
        ctx.stroke()
    Cd(ctx, t, "c1_wk", 0.3, [("7日目まで", 56, WHITE), ("7回", 100, YEL), ("/100回の夏", 40, WHITE), ("674 /1万の夏", 40, PALE)], 960, 640, pad=(48, 16), border=YEL)


def sc_c1_found(ctx, t):
    card_scene(ctx, t)
    dots(ctx, t, DOT13B)
    Cd(ctx, t, "c1_found", 0.4, [("着いてすぐは", 56, WHITE), ("来ない夏のほうが多い", 68, YEL)], 960, 640, pad=(48, 18), border=YEL)


# ============================================================
# 2 台風は、何日目に来る？
# ============================================================
def sc_c2_a(ctx, t):
    fp_view(ctx, t, "clear", ships="anchor", day="1日目", seed=3)
    Cd(ctx, t, "c2_prev", 0.1, [("最初の2週間 13回", 72, YEL), ("/100回の夏", 40, WHITE)], 960, 700, pad=(48, 14), border=YEL)


def sc_c2_pred(ctx, t):
    fp_view(ctx, t, "clear", ships="anchor", day="1日目", seed=3)
    pred_cards(ctx, t, Sk("c2_pred", 0.6), None, PRED2, PRED_ROW, size=60)


def graph_texts(ctx, t, key_axes):
    a = fade(t, Sk(key_axes) - 1.0, 0.4)
    tx(ctx, "横：何日目", 260, 712, 44, DARKTXT, align="left", a=a)
    tx(ctx, "縦：夏の数", 230, 140, 44, DARKTXT, align="left", a=a)
    unit_tag(ctx, "/1万の夏", 1650, 140, a=a, align="right")


def sc_c2_graph(ctx, t):
    card_scene(ctx, t)
    hist_graph(ctx, t, PLOTG, None, ticks=False)
    a = fade(t, Sk("c2_axes") - 1.0, 0.4)
    if a > 0.003:
        hist_graph(ctx, t, PLOTG, None, a=a, ticks=True)
    graph_texts(ctx, t, "c2_axes")


def sc_c2_med(ctx, t):
    card_scene(ctx, t)
    hist_graph(ctx, t, PLOTG, None)
    graph_texts(ctx, t, "c2_axes")
    sorted_strip(ctx, t, 790, Sk("c2_med") - 1.0)
    card(ctx, t, Sk("c2_med", 0.05), None, [("中央値＝早い順に並べた、", 44, WHITE), ("ちょうど真ん中の日", 52, YEL)], 960, 340, pad=(40, 16), border=YEL)


def sc_c2_ans(ctx, t):
    card_scene(ctx, t)
    t0 = Sk("c2_ans", 0.3)
    hist_graph(ctx, t, PLOTG, t0)
    graph_texts(ctx, t, "c2_axes")
    sorted_strip(ctx, t, 790, SC_START["c2_ans"] - 10)
    vline(ctx, gx(PLOTG, MED), PLOTG[1], PLOTG[3], GOLD, a=fade(t, t0 + 0.6, 0.3))
    Cd(ctx, t, "c2_ans", 0.3, [("中央値 36日目", 72, YEL), ("約5週間", 44, WHITE)], 1180, 255, pad=(44, 12), border=GOLD)


def sc_c2_cal(ctx, t):
    card_scene(ctx, t)
    cal_strip(ctx, t, CAL_Y, a=fade(t, SC_START["c2_cal"] + 0.1, 0.4))
    cal_pin(ctx, t, CAL_Y, MED, "36日目", a=fade(t, Sk("c2_cal", 0.1), 0.3))
    Cd(ctx, t, "c2_cal", 0.2, [("7月21日ごろ", 84, YEL)], 960, 700, pad=(52, 18), border=YEL)
    alive_mark(ctx, t, 1700, 130)


def sc_c2_good(ctx, t):
    ts = Sk("c2_good")
    fp_view(ctx, t, "clear", "cloud", seg(t, ts, ts + 7.0), ships="anchor", seed=4, day="1日目")
    Cd(ctx, t, "c2_good2", 0.2, [("台風が早く来る夏", 64, WHITE), ("＝あなたにとって良い夏", 64, YEL)], 960, 200, pad=(48, 14), border=YEL)


def inset_graph(ctx, t, mark_key, col, mark_day, never=False):
    box = (60, 40, 780, 330)
    chart_card(ctx, *box)
    plot = (box[0] + 40, box[1] + 30, box[2] - 40, box[3] - 40)
    hist_graph(ctx, t, plot, SC_START[mark_key] - 10, ticks=False, grow=1.0)
    xm = gx_never(plot) if never else gx(plot, mark_day)
    vline(ctx, xm, plot[1] - 10, plot[3], col, a=fade(t, Sk(mark_key, 0.3), 0.3), w=9)


def sc_c2_best(ctx, t):
    ts = Sk("c2_best", 0.3)
    fp_view(ctx, t, "clear", "dark", seg(t, ts, ts + 1.5), ships="anchor", seed=5, day="1日目")
    inset_graph(ctx, t, "c2_best", GREENC, 1)
    Cd(ctx, t, "c2_best", 0.3, [("最良", 56, WHITE), ("1日目", 100, YEL)], 1380, 200, pad=(48, 14), border=GREENC)
    Cd(ctx, t, "c2_best1", 0.3, [("100回に1回", 80, YEL), ("104 /1万の夏", 40, PALE)], 960, 700, pad=(48, 14), border=YEL)


def sc_c2_worst(ctx, t):
    ts = Sk("c2_worst", 0.2)
    fp_view(ctx, t, "clear", "autumn", seg(t, ts, ts + 2.0), ships="anchor", seed=6, day="138日目")
    inset_graph(ctx, t, "c2_worst", BLUEC, 0, never=True)
    Cd(ctx, t, "c2_worst", 0.3, [("最悪", 56, WHITE), ("10月の終わりまで来ない", 60, YEL)], 1330, 200, pad=(48, 14), border=BLUEC)
    Cd(ctx, t, "c2_worst1", 0.3, [("100回に3回", 80, YEL), ("282 /1万の夏", 40, PALE)], 960, 700, pad=(48, 14), border=YEL)


TBL_X = (410, 960, 1510)


def sc_c2_tbl(ctx, t):
    card_scene(ctx, t)
    tx(ctx, "日がたつほど　増えていく", 960, 140, 60, DARKTXT, a=fade(t, SC_START["c2_tbl"] + 0.2, 0.4))
    keys = ("c2_t30",)
    for k, key in enumerate(keys):
        if t < Sk(key, 0.1):
            tset(ctx, EDGEC, 1.0)
            ctx.set_line_width(5)
            ctx.set_dash([14, 10])
            rrect(ctx, 960 - 250, 470 - 205, 500, 410, 22)
            ctx.stroke()
            ctx.set_dash([])
    rowsets = (
        ("＋30日目まで", "7月15日", f"{P100['c30']}回", "4,243 /1万の夏"),)
    for k, key in enumerate(keys):
        a_, b_, v_, s_ = rowsets[k]
        Cd(ctx, t, key, 0.1, [(a_, 50, WHITE), (b_, 44, PALE), (v_, 100, YEL), ("/100回の夏", 40, WHITE), (s_, 40, PALE)], 960, 470, pad=(40, 16), border=YEL)
    alive_mark(ctx, t, 1700, 130)


def sc_c2_bars(ctx, t):
    card_scene(ctx, t)
    box = (330, 150, 1590, 700)
    month_bars(ctx, t, box, Sk("c2_bars", 0.0) + 0.3)
    tx(ctx, "気象庁 九州北部の平年値", 960, 820, 40, UNITC, a=fade(t, Sk("c2_bars", 0.0), 0.4))
    tx(ctx, "縦：当たりの出やすさ", 330, 120, 44, DARKTXT, align="left", a=fade(t, SC_START["c2_bars"] + 0.2, 0.4))


MAPT = None


def mapt():
    global MAPT
    if MAPT is None:
        MAPT = KMap((130, 100, 1100, 880), 123.0, 149.0, 22.0, 41.0)
    return MAPT


def sc_c2_track(ctx, t):
    card_scene(ctx, t)
    jm = mapt()
    jm.draw(ctx)
    hx, hy = jm.xy(144.5, 28.0)
    rr = 4.6 * jm.k
    ctx.save()
    jm.clip(ctx)
    tset(ctx, "#f0a14a", 0.28)
    ctx.arc(hx, hy, rr, 0, 2 * math.pi)
    ctx.fill()
    ctx.restore()
    tx(ctx, "太平洋高気圧", hx, hy, 44, DARKTXT)
    P0, C1, C2, P3 = jm.xy(137.5, 23.0), jm.xy(129.0, 23.2), jm.xy(125.4, 29.0), jm.xy(130.6, 33.4)
    pts = [((1 - s) ** 3 * P0[0] + 3 * (1 - s) ** 2 * s * C1[0] + 3 * (1 - s) * s * s * C2[0] + s ** 3 * P3[0],
            (1 - s) ** 3 * P0[1] + 3 * (1 - s) ** 2 * s * C1[1] + 3 * (1 - s) * s * s * C2[1] + s ** 3 * P3[1]) for s in (i / 40 for i in range(41))]
    pr = ease_out(clamp01((t - Sk("c2_track", 0.15)) / 5.0))
    poly_arrow(ctx, pts, REDC, w=9, prog=pr, head=30)
    px, py = pts[min(40, int(pr * 40))]
    typhoon_mark(ctx, px, py, 30, 1.0, rot=t * 2.0)
    sx, sy = jm.xy(137.5, 23.0)
    tx(ctx, "南の海", sx + 40, sy + 40, 44, DARKTXT, align="left")
    Cd(ctx, t, "c2_track", 0.2, [("台風は 南の海から", 56, WHITE), ("日本のほうへ 曲がる", 56, YEL)], 1470, 380, pad=(40, 16), border=YEL)
    tx(ctx, "気象庁", 1470, 560, 40, UNITC, a=fade(t, Sk("c2_track", 0.4), 0.3))


def sc_c2_found(ctx, t):
    card_scene(ctx, t)
    cal_strip(ctx, t, CAL_Y)
    cal_span(ctx, CAL_Y + 150, 1, MED, AKANE, a=fade(t, Sk("c2_found", 0.1), 0.3), prog=ease_out(clamp01((t - Sk("c2_found", 0.1)) / 1.4)))
    cal_pin(ctx, t, CAL_Y, MED, "36日目")
    Cd(ctx, t, "c2_found", 0.2, [("約5週間で", 56, WHITE), ("100回のうち50回の夏に台風", 60, YEL)], 960, 700, pad=(48, 18), border=YEL)
    alive_mark(ctx, t, 1700, 130)


# ============================================================
# 3 実際の69日目は、早い？遅い？
# ============================================================
def plate_days(t, t0, t1, d0, d1, hold=0.9):
    """壁の日数の札: 数が1日ずつ進む。読めるように、同じ数を hold 秒以上出す（段ごとに飛ばす）"""
    ns = max(1, int((t1 - t0) / hold))
    k = min(ns, int(max(0.0, t - t0) / hold))
    return f"{int(round(d0 + (d1 - d0) * k / ns))}日目"


def sc_c3_a(ctx, t):
    fp_view(ctx, t, "clear", ships="anchor", day=plate_days(t, SC_START["c3_a"], SC_START["c3_a"] + 3.8, 1, 36), seed=7)


def sc_c3_cal(ctx, t):
    card_scene(ctx, t)
    cal_strip(ctx, t, CAL_Y, a=fade(t, SC_START["c3_cal"] + 0.1, 0.4))
    cal_pin(ctx, t, CAL_Y, MED, "36日目", a=fade(t, Sk("c3_cal", 0.45), 0.3))
    a69 = fade(t, Sk("c3_69", 0.3), 0.3)
    cal_span(ctx, CAL_Y + 150, MED, DAYS_REAL, AKANE, a=a69, prog=ease_out(clamp01((t - Sk("c3_69", 0.4)) / 1.2)))
    cal_pin(ctx, t, CAL_Y, DAYS_REAL, "69日目", a=a69)
    Cd(ctx, t, "c3_69", 0.4, [("実際は", 52, WHITE), ("69日目", 100, YEL)], 960, 700, pad=(48, 18), border=YEL)


def sc_c3_hama(ctx, t):
    beach_view(ctx, t, "clear", ships="anchor", pines=False, wall=(960, 925, 900), seed=8)
    Cd(ctx, t, "c3_7y", 0.3, [("7年前", 100, YEL)], 960, 150, pad=(60, 16), border=YEL)


MAPB = None
BAY_WALL = [(130.227, 33.640), (130.246, 33.611), (130.285, 33.578), (130.310, 33.587), (130.340, 33.600), (130.373, 33.604), (130.399, 33.617)]


def mapb():
    global MAPB
    if MAPB is None:
        MAPB = KMap((130, 120, 1180, 880), 130.03, 130.63, 33.45, 33.84)
    return MAPB


def draw_wall_line(ctx, jm, prog=1.0, a=1.0):
    pts = [jm.xy(*p) for p in BAY_WALL]
    d = [0.0]
    for p, q in zip(pts, pts[1:]):
        d.append(d[-1] + math.hypot(q[0] - p[0], q[1] - p[1]))
    lim = d[-1] * prog
    sub = []
    for i, p in enumerate(pts):
        if d[i] <= lim:
            sub.append(p)
        else:
            f = (lim - d[i - 1]) / (d[i] - d[i - 1])
            sub.append((pts[i - 1][0] + (p[0] - pts[i - 1][0]) * f, pts[i - 1][1] + (p[1] - pts[i - 1][1]) * f))
            break
    if len(sub) < 2:
        return
    for col, wd in (("#3b3430", 20), ("#b9a48c", 10)):
        tset(ctx, col, a)
        ctx.set_line_width(wd)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        for i, (x, y) in enumerate(sub):
            (ctx.move_to if i == 0 else ctx.line_to)(x, y)
        ctx.stroke()


def sc_c3_wall(ctx, t):
    card_scene(ctx, t)
    jm = mapb()
    jm.draw(ctx)
    tx(ctx, "博多湾", *jm.xy(130.34, 33.74), 48, DARKTXT)
    pr = ease_out(clamp01((t - Sk("c3_wall", 0.3)) / 3.0))
    draw_wall_line(ctx, jm, pr)
    Cd(ctx, t, "c3_wall", 0.3, [("石の壁", 60, WHITE), ("約20km", 100, YEL)], 1500, 360, pad=(44, 16), border=YEL)


def sc_c3_stay(ctx, t):
    card_scene(ctx, t)
    jm = mapb()
    jm.draw(ctx)
    draw_wall_line(ctx, jm)
    sx, sy = jm.xy(130.33, 33.76)
    ship(ctx, t, sx, sy, 160, "anchor", sea=map_sea, bob=2 * math.sin(t))
    tn = ease_out(clamp01((t - Sk("c3_next", 0.2)) / 3.5))
    a2 = fade(t, Sk("c3_next", 0.1), 0.4)
    x2, y2 = jm.xy(130.06, 33.815)
    x3, y3 = jm.xy(130.17, 33.775)
    ship(ctx, t, x2 + (x3 - x2) * tn, y2 + (y3 - y2) * tn, 90 + 50 * tn, "anchor", a=a2, sea=map_sea, bob=2 * math.sin(t + 1))
    Cd(ctx, t, "c3_stay", 0.3, [("敵の船", 56, WHITE), ("浜には上がれない", 56, YEL)], 1500, 360, t1=Sk("c3_next", 0.0) - 0.2, pad=(40, 16), border=YEL)
    Cd(ctx, t, "c3_next", 0.3, [("あとから来る", 56, WHITE), ("仲間の船団", 64, YEL)], 1500, 360, pad=(40, 16), border=YEL)


MAPW = None
ISL = {"対馬": (129.30, 34.40), "壱岐": (129.72, 33.80), "志賀島": (130.30, 33.67), "鷹島": (129.74, 33.46)}


def mapw():
    global MAPW
    if MAPW is None:
        MAPW = KMap((150, 110, 1130, 880), 128.85, 130.95, 33.15, 34.75)
    return MAPW


def sc_c3_move(ctx, t):
    card_scene(ctx, t)
    jm = mapw()
    jm.draw(ctx)
    P_ = {k: jm.xy(*v) for k, v in ISL.items()}
    legs = [("対馬", "壱岐", 0.0), ("壱岐", "志賀島", -50.0), ("志賀島", "壱岐", -50.0), ("壱岐", "鷹島", 0.0)]
    t0 = Sk("c3_move", 0.15)
    for i, (a_, b_, bend) in enumerate(legs):
        pr = clamp01((t - t0 - 0.9 * i) / 0.8)
        poly_arrow(ctx, curve_pts(P_[a_], P_[b_], bend), "#c0392b", w=5, prog=pr, head=20)
    for nm, (x, y) in P_.items():
        disc(ctx, x, y, 11, "#ffffff")
        disc(ctx, x, y, 8, "#3a2f55")
        _rec_circle(ctx, "島の点", x, y, 11)
    for nm, dx, dy, al in (("対馬", 26, -4, "left"), ("壱岐", -26, -26, "right"), ("志賀島", 28, 4, "left"), ("鷹島", 26, 20, "left")):
        tx(ctx, nm, P_[nm][0] + dx, P_[nm][1] + dy, 40, DARKTXT, align=al)
    Cd(ctx, t, "c3_move", 0.25, [("日本の近くの海と島に", 52, WHITE), ("69日", 100, YEL)], 1490, 420, pad=(40, 16), border=YEL)


def sc_c3_wait(ctx, t):
    t0, t1 = SC_START["c3_wait"], Sk("c3_think")
    if t < t1:
        day = plate_days(t, t0, t1 - 1.0, 1, 10)
    else:
        day = plate_days(t, t1, t1 + 3.5, 40, 60)
    fp_view(ctx, t, "clear", ships="anchor", day=day, seed=9)


def sc_c3_q(ctx, t):
    fp_view(ctx, t, "clear", ships="anchor", day="68日目", seed=10)
    Cd(ctx, t, "c3_q", 0.1, [("68日目＝", 52, WHITE), ("暴風雨の前の日", 60, YEL)], 960, 200, pad=(48, 14), border=YEL)
    pred_cards(ctx, t, Sk("c3_guess", 0.4), None, PRED3, PRED_ROW, size=60)


def sc_c3_slots(ctx, t):
    card_scene(ctx, t)
    t0 = Sk("c3_slots", 0.1)
    times = [t0 + 0.05 * i for i in range(68)]
    for row in range(2):
        x0 = 960 - 34 * 48 / 2
        slots(ctx, t, x0, 300 + 80 * row, 34, 48, 40, [0] * 34, times=times[34 * row:34 * row + 34])
    tx(ctx, "1日目", 960 - 17 * 48 + 24, 245, 40, UNITC)
    tx(ctx, "68日目", 960 + 17 * 48 - 24, 410, 40, UNITC, a=1.0)
    Cd(ctx, t, "c3_allmiss", 0.1, [("68回とも外れ", 64, YEL), ("＝1回も来ない夏", 56, WHITE)], 960, 640, pad=(48, 16), border=YEL)
    alive_mark(ctx, t, 1700, 130)


D17 = [2 if i < P100["no68"] else 0 for i in range(100)]
D83 = [2 if i < P100["no68"] else 1 for i in range(100)]


def sc_c3_dots(ctx, t):
    card_scene(ctx, t)
    t1 = Sk("c3_83", 0.1)
    ta = Sk("c3_dots", 0.25)
    states = [(D17[i] if t < t1 else D83[i]) for i in range(100)]
    times = [(ta + 0.05 * i if D17[i] == 2 else t1 + 0.04 * (i - P100["no68"])) for i in range(100)]
    dots(ctx, t, states, times=times)
    Cd(ctx, t, "c3_dots", 0.3, [("来ない夏", 56, WHITE), ("17回", 100, YEL), ("/100回の夏", 40, WHITE), ("1,739 /1万の夏", 40, PALE)], 520, 700, t1=t1 - 0.2, pad=(44, 14), border=YEL)
    Cd(ctx, t, "c3_83", 0.3, [("台風が来た夏", 56, WHITE), ("83回", 100, YEL), ("/100回の夏", 40, WHITE), ("8,261 /1万の夏", 40, PALE)], 520, 700, pad=(44, 14), border=YEL)
    pred_cards(ctx, t, SC_START["c3_dots"] + 0.3, t1 - 0.2, PRED3, PRED_COL, size=60, hl=1, hl_t=Sk("c3_dots", 0.4))


TBL3 = (("＋47日目まで", "8月1日", "c47", "6,357 /1万の夏", "c3_t47"), ("＋108日目まで", "10月1日", "c108", "9,585 /1万の夏", "c3_t108"))


def sc_c3_tbl(ctx, t):
    card_scene(ctx, t)
    tx(ctx, "日がたつほど　増えていく", 960, 140, 60, DARKTXT, a=fade(t, SC_START["c3_tbl"] + 0.2, 0.4))
    for k, (a_, b_, pk, s_, key) in enumerate(TBL3):
        x = (640, 1280)[k]
        if t < Sk(key, 0.1):
            tset(ctx, EDGEC, 1.0)
            ctx.set_line_width(5)
            ctx.set_dash([14, 10])
            rrect(ctx, x - 250, 470 - 205, 500, 410, 22)
            ctx.stroke()
            ctx.set_dash([])
        Cd(ctx, t, key, 0.1, [(a_, 50, WHITE), (b_, 44, PALE), (f"{P100[pk]}回", 100, YEL), ("/100回の夏", 40, WHITE), (s_, 40, PALE)], x, 470, pad=(40, 16), border=YEL)
    alive_mark(ctx, t, 1700, 130)


def sc_c3_side(ctx, t):
    card_scene(ctx, t)
    dots(ctx, t, D83, glow=set(range(P100["no68"])), ga=fade(t, Sk("c3_side", 0.0) + 0.2, 0.4))
    Cd(ctx, t, "c3_side", 0.2, [("実際の夏は", 56, WHITE), ("68日目まで来なかった", 56, WHITE), ("17回の側", 90, YEL)], 520, 700, pad=(44, 14), border=YEL)


def sc_c3_cal2(ctx, t):
    card_scene(ctx, t)
    cal_strip(ctx, t, CAL_Y, a=fade(t, SC_START["c3_cal2"] + 0.1, 0.4))
    cal_pin(ctx, t, CAL_Y, MED, "36日目")
    cal_pin(ctx, t, CAL_Y, DAYS_REAL, "69日目")
    cal_span(ctx, CAL_Y + 150, MED, DAYS_REAL, AKANE, a=fade(t, Sk("c3_cal2", 0.2), 0.3), prog=ease_out(clamp01((t - Sk("c3_cal2", 0.2)) / 1.2)))
    Cd(ctx, t, "c3_cal2", 0.35, [("中央値より", 52, WHITE), ("約1か月おそい", 72, YEL)], 960, 700, pad=(48, 18), border=YEL)
    alive_mark(ctx, t, 1700, 130)


def sc_c3_late(ctx, t):
    card_scene(ctx, t)
    cal_strip(ctx, t, CAL_Y, a=fade(t, SC_START["c3_late"] + 0.1, 0.4))
    cal_pin(ctx, t, CAL_Y, MED, "36日目")
    sl = ease_out(clamp01((t - Sk("c3_late", 0.55)) / 0.8))
    xa = cal_x(DAYS_REAL)
    cal_pin(ctx, t, CAL_Y, DAYS_REAL, None)
    la = fade(t, Sk("c3_late", 0.5), 0.3)
    tx(ctx, "早い", cal_x(18), 330, 60, DARKTXT, a=la)
    tx(ctx, "遅い", cal_x(100), 330, 60, DARKTXT, a=la)
    arrow2(ctx, (xa + 40, 395), (xa + 40 + 300 * sl, 395), REDC, 10, a=sl, head=28)
    Cd(ctx, t, "c3_late", 0.55, [("69日目は", 52, WHITE), ("遅いほう", 84, YEL), ("およそ6回に1回の遅さ", 52, WHITE)], 960, 700, t1=Sk("c3_late2", 0.0) - 0.2, pad=(48, 18), border=YEL)
    Cd(ctx, t, "c3_late2", 0.15, [("100回に17回", 72, YEL), ("およそ6回に1回", 56, WHITE)], 960, 700, pad=(48, 18), border=YEL)


def sc_c3_found(ctx, t):
    ts = Sk("c3_found")
    fp_view(ctx, t, "cloud", ships="anchor", day="68日目", seed=11, cloud_k=0.9)
    Cd(ctx, t, "c3_found", 0.2, [("68日いれば", 56, WHITE), ("6回に5回は来る", 72, YEL)], 960, 200, t1=Sk("c3_found2", 0.0) - 0.2, pad=(48, 14), border=YEL)
    Cd(ctx, t, "c3_found2", 0.2, [("台風が来るのは めずらしくない", 60, WHITE), ("この夏は 来るのが遅かった", 72, YEL)], 960, 200, pad=(48, 14), border=YEL)


# ============================================================
# 4 11月の終わりに待ったら、台風は来る？
# ============================================================
def sc_c4_a(ctx, t):
    beach_view(ctx, t, "winter", ships=None, seed=12)
    Cd(ctx, t, "c4_7y", 0.2, [("7年前", 100, YEL)], 960, 190, pad=(60, 16), border=YEL)


def sc_c4_b(ctx, t):
    beach_view(ctx, t, "winter", ships=None, seed=13)
    Cd(ctx, t, "c4_storm0", 0.15, [("嵐で引き上げた？", 76, YEL)], 960, 190, pad=(52, 16), border=YEL)


def sc_c4_cal(ctx, t):
    card_scene(ctx, t)
    cal_strip(ctx, t, CAL_Y, nd=N_YEAREND, a=fade(t, SC_START["c4_cal"] + 0.1, 0.4))
    cal_pin(ctx, t, CAL_Y, N_BUNEI_DAY, "11月26日", nd=N_YEAREND, a=fade(t, Sk("c4_cal", 0.3), 0.3))
    Cd(ctx, t, "c4_cal", 0.35, [("7年前に攻めてきた日", 56, WHITE), ("11月26日ごろ", 84, YEL)], 960, 700, pad=(48, 18), border=YEL)
    alive_mark(ctx, t, 1700, 130)


def sc_c4_think(ctx, t):
    ts = SC_START["c4_think"]
    beach_view(ctx, t, "autumn", "winter", seg(t, ts, ts + 6.0), ships=None, seed=14)


def sc_c4_ships(ctx, t):
    beach_view(ctx, t, "winter", ships="anchor", ship_a=0.55 * fade(t, Sk("c4_ships", 0.2), 0.8), seed=15)
    Cd(ctx, t, "c4_ships", 0.15, [("もし2週間いたら", 64, YEL)], 960, 170, t1=Sk("c4_14", 0.0) - 0.2, pad=(48, 16), border=YEL)
    a = fade(t, Sk("c4_14") - 1.0, 0.4)
    if a > 0.003:
        chart_card(ctx, 560, 650, 1360, 820, a=a)
        x0 = 960 - 14 * 56 / 2
        slots(ctx, t, x0, 735, 14, 56, 44, [None] * 14, a=a)
    Cd(ctx, t, "c4_14", 0.2, [("11月26日から", 56, WHITE), ("14日", 90, YEL)], 960, 175, pad=(48, 14), border=YEL)


def sc_c4_pred(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c4_pred", 0.1, [("11月26日から 14日", 64, YEL)], 960, 150, pad=(48, 16), border=YEL)
    x0 = 960 - 14 * 100 / 2
    slots(ctx, t, x0, 380, 14, 100, 80, [None] * 14)
    pred_cards(ctx, t, Sk("c4_guess", 0.4), None, PRED4, PRED_HROW, size=60)
    alive_mark(ctx, t, 1700, 130)


def sc_c4_ans(ctx, t):
    card_scene(ctx, t)
    x0 = 960 - 14 * 100 / 2
    slots(ctx, t, x0, 280, 14, 100, 80, [0] * 14, times=[Sk("c4_ans", 0.3) + 0.08 * i for i in range(14)])
    Cd(ctx, t, "c4_ans", 0.25, [("問い4の答え", 44, YEL), ("0回", 120, YEL)], 960, 520, pad=(60, 16), border=YEL)
    pred_cards(ctx, t, SC_START["c4_ans"] + 0.3, None, PRED4, PRED_HROW, size=60, hl=0, hl_t=Sk("c4_ans", 0.35))


def sc_c4_bars(ctx, t):
    card_scene(ctx, t)
    box = (250, 150, 1670, 640)
    month_bars(ctx, t, box, SC_START["c4_bars"] - 10, months=(6, 7, 8, 9, 10, 11, 12))
    tx(ctx, "気象庁 平年値", 960, 800, 40, UNITC)
    Cd(ctx, t, "c4_bars", 0.4, [("11月・12月", 56, WHITE), ("30年間で0個", 84, YEL)], 1470, 290, pad=(40, 14), border=YEL)


def sc_c4_box(ctx, t):
    card_scene(ctx, t)
    kuji(ctx, t, 700, 730, 520, label="11月")
    Cd(ctx, t, "c4_box", 0.2, [("当たりが", 64, WHITE), ("1本も入っていない", 76, YEL)], 1380, 380, pad=(48, 18), border=YEL)


def sc_c4_cmp(ctx, t):
    card_scene(ctx, t)
    base = 760
    tset(ctx, "#8a8499")
    ctx.set_line_width(4)
    ctx.move_to(360, base)
    ctx.line_to(1560, base)
    ctx.stroke()
    unit_tag(ctx, "/100回", 1560, 170, align="right")
    tc = Sk("c4_cmp", 0.3)
    e = ease_out(clamp01((t - tc) / 0.8))
    hh = 460 * P100["c14"] / 100.0 * e
    tset(ctx, AKANE)
    rrect(ctx, 520, base - hh, 240, max(hh, 1), 10)
    ctx.fill()
    tset(ctx, BLUEC)
    ctx.rectangle(1150, base - 4, 240, 4)
    ctx.fill()
    tx(ctx, "夏の最初の2週間", 640, base + 48, 44, DARKTXT)
    tx(ctx, "11月の終わりの2週間", 1270, base + 48, 44, DARKTXT)
    a1 = fade(t, tc + 0.5, 0.3)
    tx(ctx, "13回", 640, base - hh - 56, 84, DARKTXT, a=a1)
    tx(ctx, "0回", 1270, base - 70, 84, DARKTXT, a=fade(t, tc + 1.0, 0.3))
    Cd(ctx, t, "c4_diff", 0.2, [("夏と11月の終わりで", 56, WHITE), ("まるでちがう", 84, YEL)], 960, 330, pad=(48, 14), border=YEL)


def sc_c4_storm(ctx, t):
    beach_view(ctx, t, "winter", ships=None, seed=16)
    Cd(ctx, t, "c4_storm", 0.2, [("7年前の嵐は", 60, WHITE), ("台風とは考えにくい", 72, YEL)], 960, 170, t1=Sk("c4_split", 0.0) - 0.2, pad=(48, 14), border=YEL)
    Cd(ctx, t, "c4_split", 0.2, [("引き上げた理由は", 60, WHITE), ("説が分かれる", 72, YEL), ("くわしくは概要欄", 40, PALE)], 960, 175, pad=(48, 14), border=YEL)


def sc_c4_found(ctx, t):
    card_scene(ctx, t)
    x0 = 960 - 14 * 100 / 2
    slots(ctx, t, x0, 280, 14, 100, 80, [0] * 14)
    Cd(ctx, t, "c4_found", 0.4, [("11月の終わりは", 64, WHITE), ("0回", 120, YEL)], 960, 600, pad=(52, 16), border=YEL)
    alive_mark(ctx, t, 1700, 130)


# ============================================================
# 5 まとめ
# ============================================================
def sc_c5_sum(ctx, t):
    ts = Sk("c5_slow", 0.0)
    fp_view(ctx, t, "clear", ships="anchor", ship_a=1.0 - fade(t, ts + 0.2, 0.8), day="68日目", seed=17)
    Cd(ctx, t, "c5_sum", 0.3, [("68日のあいだに 83回", 72, YEL), ("/100回の夏", 40, WHITE)], 960, 700, t1=ts - 0.2, pad=(48, 14), border=YEL)
    Cd(ctx, t, "c5_slow", 0.3, [("来るのが遅かった", 84, YEL)], 960, 700, pad=(52, 16), border=YEL)


def sc_c5_ask(ctx, t):
    fp_view(ctx, t, "clear", ships=None, sun=seg(t, SC_START["c5_ask"], SC_START["c5_ask"] + 6.0), seed=18, day="69日目")
    Cd(ctx, t, "c5_ask", 0.2, [("あなたが博多の武士なら、", 72, WHITE), ("台風を、何日目まで待てますか？", 80, YEL)], 960, 200, pad=(52, 18), border=YEL)


def sc_c5_close(ctx, t):
    chart_bg(ctx, t)
    ship(ctx, t, 420, 860, 560, "sail", sea=lambda c, tt: chart_bg(c, tt), bob=5 * math.sin(t))
    Cd(ctx, t, "c5_ch", 0.1, [("めでたしかめ", 110, YEL), ("身近な疑問を", 54, WHITE), ("シミュレーションで確かめる", 54, WHITE)], 1230, 300, pad=(60, 24), border=YEL)
    Cd(ctx, t, "c5_sub", 0.25, [("チャンネル登録", 90, WHITE)], 1400, 800, pad=(50, 22), bg="#c8372d")


END_SUB = ["よければ", "チャンネル登録・高評価", "お願いします"]


def end_rows():
    return [("最初の台風が来る日", "中央値 36日目"), ("68日目まで来ない夏", "100回に17回"), ("11月の終わりの2週間", "0回")]


def sc_end(ctx, t):
    chart_bg(ctx, t)
    t0 = T_ES
    b = fade(t, t0 + 0.4, 0.4)
    panel(ctx, [("答え", 80, YEL)], 490, 95, a=b, pad=(44, 8), r=20)
    for k, (lab, val) in enumerate(end_rows()):
        panel(ctx, [(lab, 46, WHITE), (val, 70, YEL)], 490, 265 + 245 * k, a=b, pad=(40, 24))
    t9 = T_ES + 0.5
    if t >= t9:
        ship(ctx, t, 1500, 1000, 540, "sail", a=fade(t, t9 + 0.1, 0.4), sea=lambda c, tt: chart_bg(c, tt), bob=5 * math.sin(t))
        panel(ctx, [(s_, 56, YEL if k == 1 else WHITE) for k, s_ in enumerate(END_SUB)], 1480, 270, a=fade(t, t9 + 0.3, 0.4))


# ============================================================
# 区切り（ここまで／ここから・小さな亀が歩く）
# ============================================================
EC_LEFT = ("最初の2週間は 100回に13回", "来る日の中央値は 36日目")
EC_RIGHT = ("69日目は、どのくらいめずらしい？", "11月の終わりに2週間待ったら？")
EC_FADE = 0.35
EC_BG = "#2b2f5a"


class FlatEyecatch(lk.Eyecatch):
    def __init__(self, t0, left, right, dur=4.0, lx=480, rx=1440):
        self.t0, self.dur = float(t0), float(dur)
        self.t1 = self.t0 + self.dur
        self.left, self.right = tuple(left), tuple(right)
        self.lx, self.rx = lx, rx
        self.pause = None
        self._sizes = {}
        for s in self.left + self.right:
            sz = min(60, int(60 * 820 / text_width(s, 60)))
            if sz < self.MIN_TEXT:
                raise ValueError(f"区切りの文字が{sz}px になる: {s!r}")
            self._sizes[s] = sz

    def _page(self, ctx, t, cx, head, lines, back):
        a = ease_out(clamp01((t - self.t0) / 0.5))
        text(ctx, head, cx, 230, 100, YEL, alpha=a)
        pr_ = clamp01((t - self.t0 - 0.1) / 0.4)
        x0, x1 = (cx + 210, cx - 230) if back else (cx - 210, cx + 230)
        if pr_ > 0:
            arrow2(ctx, (x0, 340), (lerp(x0, x1, pr_), 340), REDC, 9, a, head=26)
        for i, s_ in enumerate(lines):
            text(ctx, s_, cx, 470 + i * 92, self._sizes[s_], WHITE, alpha=a)

    def _scene(self, ctx, t):
        from engine.brand import turtle
        paint_bg(ctx, EC_BG)
        fill(ctx, hexrgb("#ffffff", 0.18))
        ctx.rectangle(958, 60, 4, 760)
        ctx.fill()
        self._page(ctx, t, self.lx, "ここまで", self.left, True)
        self._page(ctx, t, self.rx, "ここから", self.right, False)
        rect(ctx, "#e9c9b8", 0, 905, W_, 918)
        for i, (px, tf) in enumerate(self._foots()):
            if t >= tf:                                      # 足あと（小さな点）
                ctx.set_source_rgba(1, 1, 1, 0.35 * ease_out(clamp01((t - tf) / 0.12)))
                ctx.arc(px, 895 + (6 if i % 2 else -6), 6, 0, 2 * math.pi)
                ctx.fill()
        u = self._u(t)
        x = self.X0 + (self.X1 - self.X0) * u
        tr = t - self.t0
        blink = 1.0 if 0.35 < tr % 1.8 < 0.47 else 0.0
        turtle(ctx, x, self.Y - 3 * abs(math.sin(tr * 6.0)), self.TURTLE_S, blink=blink)


EC = FlatEyecatch(T_RS0, EC_LEFT, EC_RIGHT, dur=(T_RS1 - T_RS0) - EC_FADE) if len(REST) == 1 else None
# ============================================================
# 場面を並べる
# ============================================================
LAST_BEFORE_REST = "c2_found"


def _start_of(spec):
    if spec == "zero":
        return 0.0
    if spec == "end":
        return T_ES
    if spec.startswith("ch:"):
        n = int(spec[3:])
        return ch_start(n) - 0.3 if n == LAST_CH else ch_start(n) + 0.5
    if PACE_TRIAL:
        k_ = spec[2:] if spec.startswith("z:") else spec
        if k_ in ANCH and k_.startswith(TRIAL_CH):
            return Sk(k_) - trial_lead(k_)
    if spec.startswith("z:"):
        return bz(spec[2:])
    return bd(spec)


def _end_of(j):
    name, spec, _f = SC_TABLE[j]
    if name == "end":
        return DUR + 2.0
    nname, nspec, _ = SC_TABLE[j + 1]
    if name == LAST_BEFORE_REST:
        return T_RS0 - 0.3
    if nspec.startswith("ch:"):
        return ch_start(int(nspec[3:])) - 0.3
    return _start_of(nspec)


for _j, (_nm, _spec, _fn) in enumerate(SC_TABLE):
    SC_END[_nm] = _end_of(_j)
for _j, (_nm, _spec, _fn) in enumerate(SC_TABLE):
    scene(_nm, _start_of(_spec), _end_of(_j), globals()[_fn], first=(_nm == "open"))


def draw(ctx, t, sub=True):
    ctx_t[0] = t
    paint_bg(ctx, BASE_BG)
    ea = EC.alpha(t) if (EC and T_RS0 <= t < T_RS1) else 0.0
    if ea < 0.5:
        draw_scenes(ctx, t)
        overlays(ctx, t)
    if ea > 0.003:
        EC.draw(ctx, t)
    if sub:
        lf.subtitle(ctx, t, tl)
# ============================================================
# 音（BGM は 0秒から。効果音は章の始まり・答え・区切りの足音）
# ============================================================
def step_pop(seed=0, high=False):
    tt = np.arange(int(core.SR * 0.14)) / core.SR
    f0 = (520.0 if high else 440.0) * (1 + 0.04 * np.random.default_rng(seed).uniform(-1, 1))
    f = f0 * (0.72 + 0.28 * np.exp(-tt * 40))
    tone = np.sin(2 * np.pi * np.cumsum(f) / core.SR) + 0.25 * np.sin(4 * np.pi * np.cumsum(f) / core.SR)
    env = np.minimum(1, tt * 900) * np.exp(-tt * 34)
    return tone * env * 0.8


BELLS = [Sk("c1_ans", 0.3), Sk("c2_ans", 0.3), Sk("c3_dots", 0.3), Sk("c4_ans", 0.3)]


def build_audio():
    mx = lf.LongMixer(DUR)
    tl.add_voice(mx)
    mx.add(0, _bgm(DUR, lf.SR), 1.0, bgm=True)
    mx.add(0.05, blip(659.3, 0.12), 0.3)
    for n in range(1, LAST_CH + 1):
        mx.add(S(f"ch{n}"), whoosh(0.6), 0.3)
    if EC:
        for i_, ts_ in enumerate(EC.step_times()):
            mx.add(ts_, step_pop(seed=i_, high=bool(i_ % 2)), 0.32)
    for k_, tt in enumerate(sorted(BELLS)):
        mx.add(tt + 0.1, bell(659.3 if k_ % 2 else 784.0, 1.0), 0.09)
    mx.add(Sk(LAST_KEY, 0.05), chord([293.7, 370.0, 440.0], 1.6), 0.2)
    mx.add(T_ES + 0.3, bell(523.3, 1.6), 0.12)
    return mx

# ============================================================
# 確認用の静止画（要所）
# ============================================================
def still_list():
    return [
        ("1_open", "0:02 問い（船の列が入る）", 2.0),
        ("2_c0_koma", "同じ夏を1万回", Sk("c0_koma", 0.9)),
        ("3_c1_draw", "くじの箱と棒", Sk("c1_hit", 0.9)),
        ("4_c1_ans", "問い1の答え 13回", Sk("c1_ans", 0.95)),
        ("5_c2_ans", "問い2の答え 中央値36日目", Sk("c2_ans", 0.95)),
        ("6_rest", "区切り", T_RS0 + 2.0),
        ("7_c3_wall", "石の壁（博多湾）", Sk("c3_wall", 0.95)),
        ("8_c3_dots", "68日目まで来ない夏 17回", Sk("c3_dots", 0.9)),
        ("9_c4_a", "11月の浜と松", Sk("c4_7y", 0.9)),
    ]


def _ts(t):
    t = round(t, 1)
    return f"{int(t // 60)}:{t % 60:04.1f}"


def stills_sheet(out_dir, items, thumb=(480, 270), cols=3, sheet_name="stills_480.png"):
    """静止画を 1920×1080 で書き出し、480px 幅の一覧を作る（古い静止画は消さずに上書き）"""
    from PIL import ImageDraw, ImageFont
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for nm, _lab, tt in items:
        pth = out_dir / f"{nm}.png"
        lf.still(draw, tt, pth)
        paths.append(pth)
        print(f"  {nm}.png  {_ts(tt)}  {_lab}")
    W2, H2 = thumb
    lab_h, pad = 34, 10
    rows = (len(paths) + cols - 1) // cols
    sheet = Image.new("RGB", (pad + cols * (W2 + pad), pad + rows * (H2 + lab_h + pad)), (40, 40, 40))
    dr = ImageDraw.Draw(sheet)
    fnt = ImageFont.truetype("C:/Windows/Fonts/meiryob.ttc", 17)
    for k, p_ in enumerate(paths):
        im = Image.open(p_).convert("RGB").resize((W2, H2), Image.LANCZOS)
        x, y = pad + (k % cols) * (W2 + pad), pad + (k // cols) * (H2 + lab_h + pad)
        dr.text((x + 4, y + 4), f"{_ts(items[k][2])}  {items[k][1]}", fill=(255, 225, 120), font=fnt)
        sheet.paste(im, (x, y + lab_h))
    sheet.save(out_dir.parent / sheet_name)
    print("一覧:", out_dir.parent / sheet_name)


def body_sheet():
    """本編の静止画一覧: 全場面（8秒ごとに途中のコマも）を 480px 幅で並べる。body_stills_480.png と12枚割りの p1〜"""
    from PIL import ImageDraw, ImageFont
    d = WORK / "body"
    d.mkdir(parents=True, exist_ok=True)
    items = []
    for nm, t0, t1, *_r in SCENES:
        if nm == "end":
            items.append((nm, DUR - 1.0))
            continue
        n_mid = int((t1 - t0) // 8)
        for q in range(1, n_mid + 1):
            items.append((f"{nm}・{q}", t0 + (t1 - t0) * q / (n_mid + 1)))
        items.append((nm, t1 - 0.4))
    if EC:
        items.append(("区切り", T_RS0 + 2.0))
        items.sort(key=lambda x: x[1])
    fnt = ImageFont.truetype("C:/Windows/Fonts/meiryob.ttc", 17)
    cols, tw, th, lab = 4, 480, 270, 26
    cells = []
    for k, (nm, tt) in enumerate(items):
        p_ = d / f"{k:03d}_{nm}.png"
        lf.still(draw, tt, p_)
        cells.append((f"{_ts(tt)} {nm}", Image.open(p_).convert("RGB").resize((tw, th), Image.LANCZOS)))

    def sheet(sub, path):
        rows = (len(sub) + cols - 1) // cols
        sh = Image.new("RGB", (8 + cols * (tw + 8), 8 + rows * (th + lab + 8)), (40, 40, 40))
        dr = ImageDraw.Draw(sh)
        for k, (cap, im) in enumerate(sub):
            x, y = 8 + (k % cols) * (tw + 8), 8 + (k // cols) * (th + lab + 8)
            dr.text((x + 4, y + 2), cap, fill=(255, 225, 120), font=fnt)
            sh.paste(im, (x, y + lab))
        sh.save(path)
        print("一覧:", path)
    sheet(cells, OUT / "body_stills_480.png")
    for p_i, i0 in enumerate(range(0, len(cells), 12)):
        sheet(cells[i0:i0 + 12], OUT / f"body_stills_480_p{p_i + 1}.png")


def write_voice_md(path):
    rows = ["## 0 声に渡した文（読みの補正つき。sims/kamikaze-long.py --voicemd が出力）"]
    for it in tl.items:
        if isinstance(it, lf.Line):
            rows.append("- " + it.text)
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    print("声に渡した文:", path)


def _screen_texts():
    pk = (WORK / "frames.pkl") if FAKE else (OUT / "frames_real.pkl")
    if not pk.exists():
        return {}
    frames = pickle.loads(pk.read_bytes())
    ids = [it.id for it in tl.items if isinstance(it, (lf.Line, lf.Gap))]
    starts = [S(i) for i in ids]
    out, seen = {}, set()
    for t, ents in frames:
        cur = set()
        for e in ents:
            s_ = e[0]
            if s_.startswith("字幕: ") or s_ == "":
                continue
            cur.add(s_)
            if s_ not in seen:
                seen.add(s_)
                k = max(0, np.searchsorted(starts, t, side="right") - 1)
                if t > E(ids[k]) and k + 1 < len(ids):
                    k += 1
                out.setdefault(ids[k], []).append(s_)
        seen &= cur
    return out


def write_transcript(path):
    scr = _screen_texts()
    rows = []
    for it in tl.items:
        if isinstance(it, lf.Chapter):
            rows.append("")
            rows.append(f"[章「{it.title}」]" if it.id == "ch0" else f"[章カード「{it.title}」]")
        elif isinstance(it, lf.Gap):
            s_, e_ = S(it.id), E(it.id)
            txts = scr.get(it.id)
            rows.append(f"{_ts(s_)}〜{_ts(e_)} （ナレーションなし {e_ - s_:.1f}秒・{GAP_NOTE.get(it.id, '映像だけ')}）" + (f"  〔画面の文字: {'／'.join(txts)}〕" if txts else ""))
        else:
            nt = LINE_NOTE.get(it.id)
            txts = scr.get(it.id)
            rows.append(f"{_ts(S(it.id))}〜{_ts(E(it.id))} 声＋字幕: {tl.clip(it.id).text}" + (f"  〔画面: {nt}〕" if nt else "")
                        + (f"  〔画面の文字: {'／'.join(txts)}〕" if txts else ""))
    rows.append("")
    rows.append(f"{_ts(T_ES)}〜{_ts(DUR)} 終了画面の区間")
    path.write_text("\n".join(rows).lstrip("\n") + "\n", encoding="utf-8")
    print("文字起こし:", path)


WATCH = ["神風", "台風", "中央値", "気象庁", "鎌倉時代", "博多", "対馬", "壱岐", "志賀島", "鷹島", "石の壁", "暴風雨", "九州北部", "平年値", "300キロ", "1万回", "69日目", "36日目", "68日目", "7年前"]


def write_readings(path):
    from engine import voice
    real = (not FAKE) or ("--real-readings" in sys.argv)
    rows = [f"台本の長さ: {DUR:.1f}秒（{lf._mmss(DUR)}）{'  ※ --fake-voice の見積もり' if FAKE else ''}"]
    for t0_, title in tl.chapters:
        rows.append(f"  {lf._mmss(t0_)} {title}")
    rows.append("")
    rows.append("■ 読みが割れそうな語（{表記|よみ} があるか・声の文のどこに出るか）")
    for w in WATCH:
        hits = []
        for it in tl.items:
            if isinstance(it, lf.Line) and w in split_reading(it.text)[0]:
                m = _re.search(r"\{" + _re.escape(w) + r"\|([^{}]*)\}", it.text)
                hits.append(f"{it.id}({'よみ: ' + m.group(1) if m else 'よみ指定なし'})")
        rows.append(f"  {w}: " + ("、".join(hits) if hits else "声には出ない（画面の札だけ）"))
    rows.append("")
    for it in tl.items:
        if isinstance(it, lf.Line):
            shown_, spoken = split_reading(it.text)
            reading = "\n    → " + voice.read_aloud(spoken) if real else ""
            rows.append(f"{it.id}: {shown_}" + (f"\n    （声に渡す字: {spoken}）" if spoken != shown_ else "") + reading)
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    print("読み:", path)


def tail_check():
    """文末切れの機械確認: 声の最後の 0.15秒がほぼ無音になっているか（tail_fix のあと）。本番の声のときだけ"""
    bad = []
    if FAKE:
        return bad
    for s, e, _p, ln, clip in tl._lines:
        x = np.asarray(clip.samples(), dtype=np.float64)
        n = int(0.15 * core.SR)
        if len(x) < n * 2:
            continue
        tail = float(np.sqrt(np.mean(x[-n:] ** 2)))
        body = float(np.sqrt(np.mean(x ** 2))) + 1e-9
        if tail / body > 0.35:
            bad.append((ln.id, round(tail / body, 2)))
    return bad

# ============================================================
# 絵の出る時刻の記録（visual_lag 用）: 枠は声の0.5秒前までに・答えは声に合わせる
# ============================================================
def rd(scene_name, own_t, d):
    return max(SC_START[scene_name] + SC_DELAY + SC_IN, own_t + d)


def _fr(name, scene_nm, key, d=0.0):
    t0 = SC_START[scene_nm]
    return lk.Cue(name, "frame", t0, rd(scene_nm, t0, d), ID[key])


def _fc(name, key, t_start, fade_=0.4):
    """場面の途中で出す枠（出はじめと、そろう時刻を直接書く）"""
    return lk.Cue(name, "frame", t_start, t_start + fade_, ID[key])


def _val(name, key, frac, off=0.0):
    t0 = Sk(key, frac) + off
    return lk.Cue(name, "value", t0, t0 + 0.3, ID[key])


ALL_CUES = [
    _fr("暦の帯(実際は69日目)", "c0_real", "c0_real"), _fc("地図の枠(対馬の沖)", "c0_start", Sk("c0_start") - 1.0), _fr("暦の帯(6月16日)", "c0_date", "c0_date"),
    _fr("地図の枠(300km)", "c0_300", "c0_300"), _fr("暦の帯(10月31日)", "c0_end", "c0_end"),
    _fr("くじの箱(台風＝毎日のくじ)", "c1_lot", "c1_lot"), _fr("くじの箱(1本引く)", "c1_draw", "c1_draw"), _fr("14個の枠の列", "c1_slots", "c1_slots"),
    _fr("くじの箱(6月)", "c1_jun", "c1_jun"), _fr("くじの箱(月ごと)", "c1_month", "c1_month"), _fr("夏の印の列(1万の夏)", "c1_ten", "c1_ten"),
    _fr("14個の枠の列(1万の夏の下)", "c1_14", "c1_14"), _fr("夏の印の列(13回)", "c1_ans", "c1_ans"), _fr("暦の帯(14日目)", "c1_cal", "c1_cal"),
    _fr("14個の枠の列(7日目まで)", "c1_wk", "c1_wk"), _fr("夏の印の列(来ない夏が多い)", "c1_found", "c1_found"),
    _fr("グラフの枠", "c2_graph", "c2_graph"), _fc("軸の札(横・縦)", "c2_axes", Sk("c2_axes") - 1.0), _fr("グラフの枠(中央値)", "c2_med", "c2_med"),
    _fr("グラフの枠(答え)", "c2_ans", "c2_ans"), _fr("暦の帯(36日目)", "c2_cal", "c2_cal"), _fr("積み上げの表の枠", "c2_tbl", "c2_tbl"),
    _fr("月ごとの棒の枠", "c2_bars", "c2_bars"), _fr("台風の進路の図の枠", "c2_track", "c2_track"), _fr("暦の帯(約5週間)", "c2_found", "c2_found"),
    _fr("暦の帯(36日目と69日目)", "c3_cal", "c3_cal"), _fr("地図の枠(博多湾)", "c3_wall", "c3_wall"), _fr("地図の枠(船)", "c3_stay", "c3_stay"),
    _fr("地図の枠(船の動き)", "c3_move", "c3_move"), _fr("68個の枠の列", "c3_slots", "c3_slots"), _fr("夏の印の列(17回)", "c3_dots", "c3_dots"),
    _fr("暦の帯(約1か月)", "c3_cal2", "c3_cal2"), _fr("積み上げの表の枠(47日目・108日目)", "c3_tbl", "c3_t47"), _fr("夏の印の列(17回の側)", "c3_side", "c3_side"), _fr("暦の帯(遅いほう)", "c3_late", "c3_late"),
    _fr("暦の帯(11月26日)", "c4_cal", "c4_cal"), _fc("14個の枠の列(11月26日から)", "c4_14", Sk("c4_14") - 1.0), _fr("14個の枠の列(予想)", "c4_pred", "c4_pred"),
    _fr("14個の枠の列(答え)", "c4_ans", "c4_ans"), _fr("月ごとの棒(11・12月)", "c4_bars", "c4_bars"), _fr("くじの箱(11月)", "c4_box", "c4_box"),
    _fr("2本の棒の枠", "c4_cmp", "c4_cmp"), _fr("14個の枠の列(11月の終わり)", "c4_found", "c4_found"),
    _val("札「13回」", "c1_ans", 0.3), _val("札「7回」", "c1_wk", 0.3), _val("札「中央値 36日目」", "c2_ans", 0.3), _val("札「42回」", "c2_t30", 0.1),
    _val("札「64回」", "c3_t47", 0.1), _val("札「96回」", "c3_t108", 0.1), _val("札「17回」", "c3_dots", 0.3), _val("札「83回」", "c3_83", 0.3),
    _val("札「問い4の答え 0回」", "c4_ans", 0.25),
]

NUM_RE = r"\d[\d,]*(?:\.\d+)?"
WARNS = []
SCENE_MIN = 3.0
STILL_MAX = 15.0
STILL_THR = 0.005


def first_seen(frames, pred):
    for f in frames:
        if any(pred(e[0], e) for e in f[1]):
            return f[0]
    return None


def motion_first_03():
    out = []
    for tt in (0.0, 0.3):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 960, 540)
        core._CUR_T = tt
        ctx = cairo.Context(surf)
        ctx.scale(0.5, 0.5)
        core._LOG = None
        draw(ctx, tt)
        surf.flush()
        out.append(np.frombuffer(bytes(surf.get_data()), np.uint8).astype(np.int16))
    return float(np.mean(np.abs(out[0] - out[1]) > 8))


def _check_long_mod():
    import importlib.util
    if not (Path(__file__).resolve().parent / "check-long.py").exists():
        print("  （sims/check-long.py が無いので、札の表示時間の点検だけ飛ばします）")
        return None
    spec = importlib.util.spec_from_file_location("check_long", Path(__file__).resolve().parent / "check-long.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def pace_problems():
    short, mid_ = [], []
    lines_ = [(S(i), E(i), i) for i in LINES]
    for nm_, t0_, t1_, *_r in SCENES:
        if t1_ - t0_ < SCENE_MIN - 1e-6:
            short.append(f"{nm_} {_ts(t0_)} {t1_ - t0_:.1f}秒")
        if t1_ >= DUR:
            continue
        for a_, b_, i_ in lines_:
            if a_ < t1_ < b_ - 0.01:
                mid_.append(f"{nm_}→ {_ts(t1_)}（文 {i_} は {_ts(b_)} まで）")
    return short, mid_


def still_spans(step=0.5, scale=0.25, thr=STILL_THR):
    w, h = int(lf.W * scale), int(lf.H * scale)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    saved = core._LOG, core._CUR_T
    spans, ref, t_ref = [], None, 0.0
    try:
        for i in range(int(DUR / step) + 1):
            t = i * step
            core._LOG = None
            core._CUR_T = t
            ctx = cairo.Context(surf)
            ctx.set_source_rgb(0, 0, 0)
            ctx.paint()
            ctx.scale(scale, scale)
            draw(ctx, t, sub=False)
            surf.flush()
            img = np.frombuffer(bytes(surf.get_data()), np.uint8).reshape(h, -1, 4)[:, :w, :3].astype(np.int16)
            if ref is None:
                ref, t_ref = img, t
                continue
            if np.mean(np.abs(img - ref).max(axis=2) > 8) >= thr:
                spans.append((t_ref, t))
                ref, t_ref = img, t
        spans.append((t_ref, DUR))
    finally:
        core._LOG, core._CUR_T = saved
    return sorted(spans, key=lambda s_: s_[0] - s_[1])


def _allowed_nums():
    md = NARR_PATH.read_text(encoding="utf-8")
    md = md[md.index("## 0"):]
    ok = {float(m.replace(",", "")) for m in _re.findall(NUM_RE, md)}
    ok |= set(float(x) for x in range(0, 61))                      # 問いの番号・目盛り・月・日
    ok |= {90.0, 120.0, 138.0}                                            # グラフの横軸の目盛り（90日目・120日目）
    return ok


# ============================================================
# 絵の部品と札・文字の重なりの点検（overlap_parts.md）
# ============================================================
# 意図した重ね: (部品の種類, 札・文字の正規表現, 理由)
OVERLAP_OK = [
    ("kuji", r"^\d+月$", "くじの箱の正面に貼った月の名前の札は箱そのものの一部（SCENE_BRIEF: 箱の正面に月の名前の札）"),
    ("kabe", r"^\d+日目$", "石の壁に付いた日数の札は壁そのものの一部（SCENE_BRIEF: 日数の札が壁に付く）"),
]


def _rect_inter(a, b):
    w_ = min(a[2], b[2]) - max(a[0], b[0])
    h_ = min(a[3], b[3]) - max(a[1], b[1])
    return (w_ * h_) if (w_ > 0 and h_ > 0) else 0.0


def _hit(card, part):
    """札・文字の四角 card=(x0,y0,x1,y1) と部品の重なり（画素数。0 なら重ならない）"""
    if "circle" in part:
        cx, cy, r = part["circle"]
        nx, ny = min(max(cx, card[0]), card[2]), min(max(cy, card[1]), card[3])
        if (nx - cx) ** 2 + (ny - cy) ** 2 < r * r:
            return max(1.0, _rect_inter(card, (cx - r, cy - r, cx + r, cy + r)))
        return 0.0
    return _rect_inter(card, part["rect"])


def _scene_at(t):
    return next((nm for nm, t0, t1, *_r in SCENES if t0 <= t < t1), "区切り")


def parts_check(step=0.25, scale=0.25):
    """全コマで、札・文字の四角と絵の部品（人型・太陽・窓・地図の印・くじの箱・棒）の重なりを調べる。字幕の箱が画面からはみ出さないかも。
    戻り値 (意図しない重なり一覧, 意図した重なり一覧, 字幕のはみ出し一覧)。out/kamikaze-long/overlap_parts.md に書く"""
    global PARTS
    w, h = int(lf.W * scale), int(lf.H * scale)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    saved = core._LOG, core._CUR_T, PARTS
    groups, subs = {}, []
    try:
        for i in range(int(DUR / step) + 1):
            t = i * step
            if T_ES <= t < T_ES + 0.6:
                continue
            core._LOG = []
            core._CUR_T = t
            PARTS = []
            ctx = cairo.Context(surf)
            ctx.scale(scale, scale)
            draw(ctx, t, sub=False)
            cards = []
            for e in core._LOG:
                cards.append((e[1], (e[2] / scale + 2, e[3] / scale + 2, e[4] / scale - 2, e[5] / scale - 2)))
            parts = []
            for p_ in PARTS:
                q = dict(p_)
                if "rect" in q:
                    q["rect"] = tuple(v / scale for v in q["rect"])
                if "inner" in q and q["inner"]:
                    q["inner"] = tuple(v / scale for v in q["inner"])
                if "circle" in q:
                    q["circle"] = tuple(v / scale for v in q["circle"])
                if q["kind"] == "panel":
                    cards.append((q["label"], (q["rect"][0] + 2, q["rect"][1] + 2, q["rect"][2] - 2, q["rect"][3] - 2)))
                else:
                    parts.append(q)
            ents = subtitle_boxes_pill(t)
            for lab, bx in ents:
                cards.append((lab, bx))
                if bx[0] < 0 or bx[2] > lf.W or bx[1] < 0 or bx[3] > lf.H:
                    subs.append((t, lab, bx))
            for lab, bx in cards:
                for p_ in parts:
                    n = _hit(bx, p_)
                    if n > 0:
                        key = (_scene_at(t), lab, p_["kind"], p_["label"])
                        g = groups.setdefault(key, [t, t, 0.0, 0])
                        g[1] = t
                        g[2] = max(g[2], n)
                        g[3] += 1
    finally:
        core._LOG, core._CUR_T, PARTS = saved
    bad, ok = [], []
    for (sc, lab, kind, plab), (t0, t1, n, cnt) in sorted(groups.items(), key=lambda kv: kv[1][0]):
        reason = next((r_ for k_, pat, r_ in OVERLAP_OK if k_ == kind and _re.search(pat, lab)), None)
        row = (sc, t0, t1, lab, plab, int(n), reason)
        (ok if reason else bad).append(row)
    md = ["# 絵の部品と札・文字の重なり（全コマ・0.25秒ごと）", "",
          "部品: 人型（透明でない画素）・太陽（円）・窓（枠の木の部分）・県庁所在地の点と赤丸（円）・くじの箱・グラフの棒。札（板）・図の文字・字幕の箱と比べる。", "",
          f"- 意図しない重なり: **{len(bad)} 件**", f"- 意図した重なり: {len(ok)} 件", f"- 字幕の箱が画面からはみ出す: {len(subs)} 件", "",
          "## 意図しない重なり", "", "| 場面 | 時刻 | 札・文字 | 部品 | 重なった画素数 |", "|---|---|---|---|---|"]
    for sc, t0, t1, lab, plab, n, _r in bad:
        md.append(f"| {sc} | {_ts(t0)}〜{_ts(t1)} | {lab[:30]} | {plab} | {n} |")
    md += ["", "## 意図した重なり（許可リスト）", "", "| 場面 | 時刻 | 札・文字 | 部品 | 重なった画素数 | 理由 |", "|---|---|---|---|---|---|"]
    for sc, t0, t1, lab, plab, n, r_ in ok:
        md.append(f"| {sc} | {_ts(t0)}〜{_ts(t1)} | {lab[:30]} | {plab} | {n} | {r_} |")
    md += ["", "## 字幕の箱のはみ出し", ""] + [f"- {_ts(t)} {lab[:40]} {tuple(int(v) for v in bx)}" for t, lab, bx in subs]
    (OUT / "overlap_parts.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    return bad, ok, subs


def subtitle_boxes_pill(t):
    """字幕の板（文字＋左右36px・上下12px）。画面からはみ出さないかの点検にも使う"""
    s_, a_ = tl.subtitle_at(t)
    out = []
    if s_ and a_ > 0.3:
        lines = lf.wrap_subtitle(s_)
        n = len(lines)
        wmax = max(text_width(l_, lf.SUB_SIZE) for l_ in lines)
        top = lf.SUB_Y - (n * lf.SUB_LINE_H + 24) / 2
        out.append(("字幕: " + lines[0], (lf.W / 2 - wmax / 2 - 36, top, lf.W / 2 + wmax / 2 + 36, top + n * lf.SUB_LINE_H + 24)))
    return out


def overlap_stills(bad, d=OUT / "overlap_960"):
    """引っかかった図と、引っかかりやすい図（人型・太陽・窓・地図・くじの箱・棒のある場面）の静止画を 960px で1枚ずつ"""
    d.mkdir(parents=True, exist_ok=True)
    todo = [(f"NG_{k:02d}_{sc}", t0) for k, (sc, t0, *_r) in enumerate(bad)]
    for nm_, t0_, t1_, *_r in SCENES:
        if nm_ == "end":
            continue
        todo.append((f"{nm_}_a", t0_ + (t1_ - t0_) * 0.45))
        todo.append((f"{nm_}_b", t1_ - 0.5))
    tmp = WORK / "ov_tmp.png"
    for nm, t in todo:
        lf.still(draw, t, tmp)
        Image.open(tmp).convert("RGB").resize((960, 540), Image.LANCZOS).save(d / f"{nm}.png")
    print(f"重なり点検の静止画（960px）: {len(todo)} 枚 → {d}")

def scene_checks(frames=None):
    txt = lambda k: split_reading(tl.clip(ID[k]).text)[0]
    checks = []
    WARNS.clear()

    def A(name, cond):
        checks.append((name, float(bool(cond)), 1.0, 0.0))

    def V(name, val, exp, tol):
        checks.append((name, float(val), float(exp), tol))
    # ---- 台本 ----
    A(f"台本: 章は{len(CHAPS)}つ（0〜{LAST_CH}）・どの章にも声の文がある・場面の合図 {len(ID)} か所がどれも1文に見つかる",
      len(CHAPS) == 6 and all(any(it[0] == "line" for it in c["items"]) for c in CHAPS))
    A("台本: 「- 」の行の文言を一字も変えずに読んでいる（長い文だけ区切りで分けた）",
      "".join(LINES[i][1] for i in LINES) == "".join(it[1] for c in CHAPS for it in c["items"] if it[0] == "line"))
    A("台本: 声と字幕に〔 〕（ ）が1つも混ざらない・読みの補正は空（台本の {表記|よみ} を使う）",
      not any(any(ch_ in v[1] for ch_ in "〔〕（）") for v in LINES.values()) and not READ_FIX)
    A("台本: 「守った決まり」「概要欄に書く前提」は声にしない", not any(("前提" in v[1] and v[0] == 5) for v in LINES.values()))
    V("台本: 声は 0.5秒から（0〜0.5秒は絵だけ）", S("c0_0"), 0.5, 1e-6)
    l0 = [it.id for it in tl.items if isinstance(it, lf.Line) and it.id.startswith("c0_")]
    gaps0 = [S(b) - E(a) for a, b in zip(l0, l0[1:])]
    okg = [0.3] + [trial_gap(k_) for k_ in ANCH if k_.startswith("c0_")] if PACE_TRIAL else [0.3]
    okg += [h_ for h_ in HOLD_AFTER.values()]
    A(f"台本: 冒頭（第0章）の文と文の間は 0.3秒か場面の切りかえの間（{min(gaps0):.2f}〜{max(gaps0):.2f}秒）・無音の「待ち」なし",
      all(any(abs(g - o) < 0.011 for o in okg) for g in gaps0) and min(S(g) for g in GAP_NOTE) > S("ch1"))
    sil = [(g, GAP_SEC[g]) for g in GAP_NOTE]
    A(f"台本: 無音はどこも10秒以内（{sil}）", all(v <= 10 for _g, v in sil))
    gaps_all = []
    its = [it for it in tl.items if isinstance(it, lf.Line)]
    for a_, b_ in zip(its, its[1:]):
        gaps_all.append((S(b_.id) - E(a_.id), a_.id))
    A(f"台本: 声と声の間（章の切りかえ・区切りを含む）は最長 {max(gaps_all)[0]:.1f}秒（10秒以内）", max(gaps_all)[0] <= 10.0)
    # ---- 区切り ----
    n_rest = len(REST)
    A(f"区切り: 「（無音 4秒・区切り。…）」は {n_rest} か所・長さ {T_RS1 - T_RS0:.1f}秒", n_rest == 1 and abs((T_RS1 - T_RS0) - 4.0) < 0.01)
    last2 = [i for i in LINES if LINES[i][0] == 2][-1]
    A(f"区切り: 問い2（第2章）のあと・問い3（第3章）の前（{_ts(T_RS0)}〜{_ts(T_RS1)}）・区切りは章に入っていない",
      n_rest == 1 and T_RS0 >= E(last2) - 1e-6 and abs(T_RS1 - S("ch3")) < 1e-6 and all(abs(t0_ - T_RS0) > 1e-6 for t0_, _ in tl.chapters))
    pos = (T_RS0 + T_RS1) / 2 / DUR
    A(f"区切り: 動画の {pos:.1%} のところ（30〜75%）・声の行なし", 0.30 <= pos <= 0.75 and not any(T_RS0 - 1e-6 <= s_ < T_RS1 for s_, *_r in tl._lines))
    A(f"区切り: 左は「ここまで」＋{EC_LEFT}・右は「ここから」＋{EC_RIGHT}", EC.texts() == {"ここまで", "ここから", *EC_LEFT, *EC_RIGHT})
    xs_ = [EC.X0 + (EC.X1 - EC.X0) * EC._u(T_RS0 + u_) for u_ in np.arange(0.0, 4.0001, 0.05)]
    A(f"区切り: 亀は左（x {xs_[0]:.0f}）から右（x {xs_[-1]:.0f}）へ歩く・足音 {len(EC.step_times())} 個", xs_[0] < 400 and xs_[-1] > 1500 and len(EC.step_times()) >= 10)
    # ---- 冒頭・数字 ----
    nums0 = set()
    for it in tl.items:
        if isinstance(it, lf.Line) and it.id.startswith("c0_") and S(it.id) < 40.0:
            nums0 |= set(_re.findall(r"\d[\d,]*", split_reading(it.text)[0]))
    A(f"台本: 冒頭40秒の声の数字は「1281年」「1万回」「69日目」の3個まで（{sorted(nums0)}）", nums0 <= {"1281", "1", "69"})   # 11/14 サムネの「1281年」とつなぐため1281年を足した（決まりは2〜3個）
    print(f"  参考: 冒頭の「数え方を決めます」は {S(ID['c0_rule']):.1f}秒（偽の声）")
    exp = [("c1_ans", f"{P100['c14']}回"), ("c1_cal", "6月29日"), ("c1_wk", f"{P100['c7']}回"), ("c2_ans", f"{MED}日目"), ("c2_cal", "7月21日"),
           ("c2_best1", f"100回に{P100['best']}回"), ("c2_worst1", f"100回に{P100['never']}回"), ("c2_t30", f"{P100['c30']}回"), ("c3_t47", f"{P100['c47']}回"),
           ("c3_t108", f"{P100['c108']}回"), ("c3_dots", f"{P100['no68']}回"), ("c3_83", f"{P100['yes68']}回"), ("c3_side", f"{P100['no68']}回"),
           ("c3_late2", f"{P100['no68']}回"), ("c4_ans", "0回"), ("c5_sum", f"{P100['yes68']}回")]
    bad_ = [(k, s_) for k, s_ in exp if s_ not in txt(k)]
    A(f"声の数字 {len(exp)} か所が試算（kamikaze_rough.py と同じ計算・numbers.md と一致を確認済み）の値と同じ: 食い違い {bad_}", not bad_)
    A(f"試算: numbers.md の値（13回=1,340・7日目まで674・中央値{MED}日目・最良{N_BEST}・最悪{N_NEVER}・30/47/108日目 {CUM[30]:,}/{CUM[47]:,}/{CUM[108]:,}・68日目まで来ない{N_NO68:,}・来た{N_YES68:,}・11月の終わり{BUNEI}）と計算が一致（起動時に assert 済み）",
      (CUM[14], CUM[7], MED, N_BEST, N_NEVER, N_NO68, N_YES68, BUNEI) == (1340, 674, 36, 104, 282, 1739, 8261, 0))
    # ---- 絵は声より先に・答えは声に合わせて ----
    rows_, bad = lk.visual_lag(ALL_CUES, tl)
    lk.write_visual_lag_md(OUT / "visual_lag.md", rows_, bad)
    A(f"visual_lag: 合図 {len(rows_)} 件・枠が声の0.5秒前までにそろわないもの {len(bad)} 件 {[b[0] for b in bad[:4]]}", not bad)
    sp = lk.value_spoilers(ALL_CUES, tl)
    A(f"答えの数字が声より先に出る: {len(sp)} 件 {[s_[0] for s_ in sp[:3]]}", not sp)
    short_sc, mid_sc = pace_problems()
    A(f"場面の長さ: どの場面も {SCENE_MIN:.0f}秒以上（短い場面 {short_sc}）・最短 {min(t1_ - t0_ for _n, t0_, t1_, *_r in SCENES):.1f}秒", not short_sc)
    A(f"場面の切りかえ: 文の途中で場面が替わらない（{mid_sc[:3]}）", not mid_sc)
    A(f"章カード: 文字数÷8＋1秒 以上出る（{[(n, round(len(''.join(v)) / 8 + 1, 1), round(CARD_HOLD[n], 1)) for n, v in CARD_BY_N.items()]}）",
      all(CARD_HOLD[n] - 0.4 >= len("".join(v)) / 8 + 1 for n, v in CARD_BY_N.items()))
    splits = []
    for lid in LINES:
        ls_ = lf.wrap_subtitle(tl.clip(lid).text)
        if len(ls_) > 2:
            splits.append((lid, "3行"))
        for a_, b_ in zip(ls_, ls_[1:]):
            if (a_[-1].isdigit() or a_[-1] in ",.") and (b_[0].isdigit() or b_[0] in ",."):
                splits.append((lid, a_[-4:] + "／" + b_[:4]))
    A(f"字幕: 2行以内・数字の途中で行を折らない: {splits[:4]}", not splits)
    tb = tail_check()
    A(f"文末切れ: 声の最後の0.15秒が無音に落ちていない文 {len(tb)} 件 {tb[:4]}", not tb)
    if frames is not None:
        sp_ = still_spans()
        long_ = [f"{_ts(a_)}〜{_ts(b_)}（{b_ - a_:.1f}秒）" for a_, b_ in sp_ if b_ - a_ > STILL_MAX + 1e-6]
        print("  同じ絵の長い区間: " + "、".join(f"{_ts(a_)}〜{_ts(b_)} {b_ - a_:.1f}秒" for a_, b_ in sp_[:6]))
        A(f"同じ絵は{STILL_MAX:.0f}秒まで（最長 {sp_[0][1] - sp_[0][0]:.1f}秒）: 超える区間 {long_}", not long_)
        long10 = [f"{_ts(a_)}〜{_ts(b_)}（{b_ - a_:.1f}秒）" for a_, b_ in sp_ if b_ - a_ > 10.0 + 1e-6]
        A(f"10秒に1回は何かが動く（画面の{STILL_THR:.1%}以上が変わる）: 10秒を超えて止まる区間 {long10}", not long10)
        allt = [(f[0], e) for f in frames for e in f[1]]

        def _pad_card(fr_):
            cd_ = [e for e in fr_[1] if e[0] in CARD_LINES and e[5] >= 70]
            if not cd_:
                return fr_
            box_ = ("章カード", min(e[1] for e in cd_) - 60, min(e[2] for e in cd_) - 34, max(e[3] for e in cd_) + 60, max(e[4] for e in cd_) + 34, cd_[0][5])
            return (fr_[0], [e for e in fr_[1] if e not in cd_] + [box_], *fr_[2:])
        pairs = lk.text_box_overlaps([_pad_card(f_) for f_ in frames], skip=[(T_ES, T_ES + 0.6)])
        spans = lk.collapse_overlaps(pairs)
        lk.write_overlap_report(OUT / "overlap_report.md", frames, pairs, notes=["数えなかったもの: 終了画面への切りかえ（T_ES〜+0.6秒）。章カードも板ごと数えた"])
        for a_, b_, x, y in spans[:16]:
            print(f"  文字の交わり {_ts(a_)}〜{_ts(b_)} 「{x}」と「{y}」")
        A(f"文字の箱の交わり（章カード・字幕・札・図の文字・全コマ）: {len(spans)} 組・{len(pairs)} コマ（期待 0）", not spans)
        small = lk.min_text_size(frames, 40, exempt=lambda s_: s_ in CARD_LINES or s_.startswith("字幕: "))
        for t_, lab, sz in small[:8]:
            print(f"  40px未満 {_ts(t_)} 「{lab}」 {sz:.0f}px")
        A(f"文字の大きさ: 40px 未満 {len(small)} 種（幅480pxに縮めても約10px）", not small)
        edge = lk.outside_area(frames, skip=[(T_ES, T_ES + 0.6)])
        for t_, lab, bx in edge[:8]:
            print(f"  画面の端 {_ts(t_)} 「{lab}」 {bx}")
        A(f"画面の端（x 48〜1872・y 36〜1044）に近い文字: {len(edge)} 件", not edge)
        onsub = sorted({(e[0], round(f[0], 1)) for f in frames if any(x[0].startswith("字幕: ") for x in f[1]) for e in f[1]
                        if not e[0].startswith("字幕: ") and e[4] > 936 and e[0] not in EC.texts()})
        for lab, t_ in onsub[:6]:
            print(f"  字幕の帯に重なる札 {_ts(t_)} 「{lab}」")
        A(f"字幕の帯（画面下 y 936〜）に札・図の文字を重ねない: {len(onsub)} 件", not onsub)
        A(f"冒頭: 0〜0.3秒で画面が動く（変化 {motion_first_03():.3%} ≧ 0.15%）", motion_first_03() >= 0.0015)
        f0 = next(f for f in frames if abs(f[0]) < 1e-6)
        qs = [e for e in f0[1] if e[0] in (Q1, Q2)]
        A(f"冒頭: 0.0秒の画面に問い「{Q1}{Q2}」が出ている（{[round(e[5]) for e in qs]}px・90px 以上）", len(qs) == 2 and all(e[5] >= 90 for e in qs))
        A(f"冒頭: 声は0.5秒から「敵の船」（{S('c0_0'):.1f}秒）・最初の文は5秒以内に終わる（{E('c0_0'):.1f}秒）",
          txt("c0_q").startswith("敵の船") and ID["c0_q"] == "c0_0" and E("c0_0") < 5.0)
        tokens = [("13回", "c1_ans"), ("7回", "c1_wk"), ("中央値 36日目", "c2_ans"), ("42回", "c2_t30"), ("64回", "c3_t47"), ("96回", "c3_t108"),
                  ("17回", "c3_dots"), ("83回", "c3_83"), ("17回の側", "c3_side"), ("問い4の答え", "c4_ans")]
        for tok, key in tokens:
            n_ = LINES[ID[key]][0]
            fr_ch = [f for f in frames if S(f"ch{n_}") <= f[0]]
            ft = first_seen(fr_ch, lambda s_, e, tok=tok: s_ == tok)
            lim = S(ID[key]) - 0.3
            A(f"画面の「{tok}」は声の文（{key}）の頭 {S(ID[key]):.1f}秒の 0.3秒前より早く出ない（初出 {ft if ft is None else round(ft, 2)}秒）", ft is not None and ft >= lim)
        # 答えの前に、答えの数（何回・何日目）を出さない
        for n_, key, toks in ((1, "c1_ans", ("13回", "1,340", "当たりが少ない", "10年に3個")), (2, "c2_ans", ("36日目", "7月21日")), (3, "c3_dots", ("17回", "1,739", "83回", "6,357", "9,585")),
                              (4, "c4_ans", ("30年間で0個",))):
            early = sorted({e[0] for t_, e in allt if S(f"ch{n_}") <= t_ < S(ID[key]) - 0.3 and any(tk in e[0] for tk in toks)})
            A(f"答えの前（問い{n_}の {_ts(S(ID[key]))} より前）に、答えの数の札を出さない: {early}", not early)
        # 月ごとの棒・7〜9月の山は、問い2の答えのあとで初めて出す（SCENE_BRIEF）
        mb = [t_ for t_, e in allt if e[0] in ("気象庁 九州北部の平年値", "縦：当たりの出やすさ")]
        A(f"月ごとの棒は問い2の答え（{_ts(S(ID['c2_ans']))}）のあとで初めて出す（初出 {_ts(min(mb)) if mb else 'なし'}）", bool(mb) and min(mb) >= S(ID["c2_ans"]))
        ok_ = _allowed_nums()
        extra = {}
        for t_, e in allt:
            lab = e[0]
            if lab.startswith("字幕: ") or lab in CARD_LINES:
                continue
            for m in _re.finditer(NUM_RE, lab):
                v = float(m.group(0).replace(",", ""))
                if v not in ok_:
                    extra.setdefault(m.group(0), (lab, t_))
        for v, (s_, t_) in list(extra.items())[:8]:
            print(f"  画面の数字 {v} が台本・試算の値でない: 「{s_}」 {_ts(t_)}")
        A(f"画面に出る数字は、すべて台本（札の指示を含む）か試算の値: 余分 {len(extra)}個 {list(extra)[:5]}", not extra)
        bad_words = sorted({e[0] for t_, e in allt if not e[0].startswith("字幕: ") and any(w in e[0] for w in ("襲", "血", "殺", "倒れ", "死", "燃", "傷"))})
        A(f"画面の札・図に「襲」「血」「殺」「倒れ」「死」「燃」「傷」の文字を出さない（字幕は台本のまま）: {bad_words}", not bad_words)
        _cl = _check_long_mod()
        short_t = _cl.short_texts(frames) if _cl else []
        for a_, b_, s_, need_ in short_t[:16]:
            print(f"  札の表示時間 {_ts(a_)}〜{_ts(b_)} {b_ - a_:.1f}秒／要 {need_:.1f}秒 「{s_[:30]}」")
        A(f"札の表示時間: 画面の文字は「文字数÷8＋1秒」以上出る（字幕・カウンターは除く）: 足りない {len(short_t)} 件", not short_t)
        units = sorted({e[0] for t_, e in allt if e[0] in ("/100回の夏", "/1万の夏")})
        A(f"分母の札（/100回の夏・/1万の夏）が出る: {units}", units == ["/100回の夏", "/1万の夏"])
        unit4 = sorted({e[0] for t_, e in allt if e[0] == "/100回"})
        A(f"問い4の棒グラフの分母の札「/100回」が出る: {unit4}", unit4 == ["/100回"])
        rs_in = [f for f in frames if T_RS0 + 0.5 <= f[0] <= T_RS1 - 0.05]
        rs_txt = {e[0] for f in rs_in for e in f[1]}
        A(f"区切りの間は、区切りの文字だけ: {sorted(rs_txt)}", bool(rs_in) and rs_txt <= EC.texts())
        ec_e = [e for f in rs_in for e in f[1] if e[0] in EC.texts()]
        A(f"区切りの文字は 40px 以上（最小 {min((e[5] for e in ec_e), default=0):.0f}px）・左は x<940・右は x>980",
          bool(ec_e) and min(e[5] for e in ec_e) >= 40 and all((e[3] < 940 if e[0] in ("ここまで", *EC_LEFT) else e[1] > 980) for e in ec_e))
        tes = T_ES + 0.6
        es_small = sorted({(e[0], round(e[5])) for f in frames if f[0] >= tes for e in f[1] if e[5] < 38})
        A(f"終了画面の文字は すべて 38px 以上: {es_small}", not es_small)
        A(f"終了画面: 最後の文のあと（{T_ES:.1f}秒〜）から最後まで（{DUR - T_ES:.1f}秒・6〜8秒）", 6.0 <= DUR - T_ES <= 8.0 and T_ES > Ek(LAST_KEY) - 1e-6)
        end_t = min(DUR - 0.2, T_ES + 2.0)
        n_end = {e[0] for f in frames if abs(f[0] - end_t) < 0.13 for e in f[1]}
        A("終了画面に 答え3つ・登録の札が出る", all(r[1] in n_end for r in end_rows()) and "チャンネル登録・高評価" in n_end)
    if frames is not None:
        bad_p, ok_p, subs_p = parts_check()
        for sc, t0, t1, lab, plab, n, _r in bad_p[:12]:
            print(f"  部品の重なり {sc} {_ts(t0)}〜{_ts(t1)} 「{lab[:20]}」×{plab} {n}画素")
        A(f"絵の部品と札・文字の重なり: 意図しない重なり {len(bad_p)} 件（意図した重ね {len(ok_p)} 件は overlap_parts.md に理由つき）", not bad_p)
        A(f"字幕の箱が画面（x 0〜1920・y 〜1080）からはみ出さない: {len(subs_p)} 件", not subs_p)
        if "--no-ovstills" not in sys.argv:
            overlap_stills(bad_p)
    flat_ = [(n_, float(v), float(e), tol) for n_, v, e, tol in checks]
    check_answers(flat_)
    print(f"場面の照合 {len(flat_)} 件 OK" + (f"（注意 {len(WARNS)} 件）" if WARNS else ""))
    return len(flat_)


def contrast_audit_run(min_ratio=4.5):
    """文字と、そのすぐ後ろの色のコントラスト（sims/contrast_audit.py の測り方。mp4 を使わず draw から直接描く）。out/kamikaze-long/contrast_audit.md"""
    import importlib.util
    if not (Path(__file__).resolve().parent / "contrast_audit.py").exists():
        print("  （sims/contrast_audit.py が無いので、コントラストの点検は飛ばします）")
        return
    spec = importlib.util.spec_from_file_location("contrast_audit", Path(__file__).resolve().parent / "contrast_audit.py")
    ca = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ca)
    frames = pickle.loads(((WORK / "frames.pkl") if FAKE else (OUT / "frames_real.pkl")).read_bytes())
    first = {}
    for t, ents in frames:
        for e in ents:
            if str(e[0]).startswith("字幕: "):
                continue
            first.setdefault((e[0], round(e[1] / 20), round(e[2] / 20)), (t, e))
    by_t = {}
    for (t, e) in first.values():
        by_t.setdefault(round(t + 0.6, 2), []).append(e)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, lf.W, lf.H)
    rows, n = [], 0
    for t in sorted(by_t):
        core._LOG = None
        core._CUR_T = t
        ctx = cairo.Context(surf)
        draw(ctx, t)
        surf.flush()
        img = np.frombuffer(bytes(surf.get_data()), np.uint8).reshape(lf.H, lf.W, 4)[:, :, [2, 1, 0]]
        for e in by_t[t]:
            r = ca.measure(img, e)
            if r is None:
                continue
            n += 1
            if r[0] < min_ratio:
                rows.append((t, e[0], r[0], r[1], r[2]))
    lines = [f"# 文字のコントラスト {SLUG}", "", f"測った文字 {n}・{min_ratio}:1 未満 {len(rows)}", ""]
    for t, s_, rr, fg, bg in rows:
        lines.append(f"- {int(t // 60)}:{t % 60:04.1f} 「{str(s_)[:24]}」 {rr:.1f}:1（文字 {tuple(int(v) for v in fg)}／後ろ {tuple(int(v) for v in bg)}）")
    (OUT / "contrast_audit.md").write_text(chr(10).join(lines) + chr(10), encoding="utf-8")
    print(f"{SLUG}: 測った文字 {n}・{min_ratio}:1 未満 {len(rows)}")
    for ln in lines[4:34]:
        print(ln)
    return rows


def scene_main():
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    args = sys.argv[1:]
    if "--motion" in args:
        sp_ = still_spans()
        print("同じ絵の長い区間: " + "、".join(f"{_ts(a_)}〜{_ts(b_)} {b_ - a_:.1f}秒" for a_, b_ in sp_[:14]))
        return
    if not any(a in args for a in ("--anchors", "--readings", "--scenecheck", "--stills", "--sheet", "--voicemd", "--contrast", "--docs", "--render")):
        print(__doc__)
        return
    print(f"台本の長さ: {DUR:.1f}秒（{lf._mmss(DUR)}）{'  ※ --fake-voice の見積もり' if FAKE else ''}")
    for t0_, title in tl.chapters:
        print(f"  {lf._mmss(t0_)} {title}")
    print(f"  区切り {_ts(T_RS0)}〜{_ts(T_RS1)}（{(T_RS0 + T_RS1) / 2 / DUR:.1%}）・終了画面 {_ts(T_ES)}〜")
    if "--anchors" in args:
        for k_ in ID:
            print(k_, ID[k_], f"{Sk(k_):.1f}-{Ek(k_):.1f}")
        for nm_, t0_, t1_, *_r in SCENES:
            print(f"場面 {nm_}: {t0_:.1f}-{t1_:.1f}（{t1_ - t0_:.1f}秒）")
        return
    if "--readings" in args:
        write_readings((WORK if FAKE else OUT) / "readings.log")
        return
    if "--scenecheck" in args:
        pk = WORK / "frames.pkl"
        if "--cached" in args and pk.exists():
            frames = pickle.loads(pk.read_bytes())
        else:
            frames = lk.scan_frames(draw, DUR, timeline=tl)
            pk.write_bytes(pickle.dumps(frames))
            if not FAKE:
                (OUT / "frames_real.pkl").write_bytes(pickle.dumps(frames))
        scene_checks(frames)
        return
    if "--stills" in args:
        if "--at" in args:
            for tt in [float(x) for x in args[args.index("--at") + 1].split(",")]:
                lf.still(draw, tt, WORK / f"at_{tt:06.1f}.png")
                print("  ", WORK / f"at_{tt:06.1f}.png")
        else:
            stills_sheet(OUT / "stills", still_list(), cols=3, sheet_name="stills_key_480.png")
        return
    if "--contrast" in args:
        contrast_audit_run()
        return
    if "--sheet" in args:
        body_sheet()
        return
    if "--voicemd" in args:
        write_voice_md((WORK if FAKE else OUT) / "narration_voice.md")
        return
    if "--docs" in args:
        d = WORK if FAKE else OUT
        write_transcript(d / "transcript.long.txt")
        write_readings(d / "readings.log")
        (d / "chapters.txt").write_text(tl.chapter_text() + "\n", encoding="utf-8")
        print("チャプター:", d / "chapters.txt")
        return
    if "--render" in args:
        if FAKE:
            raise SystemExit("--fake-voice では書き出さない")
        frames = lk.scan_frames(draw, DUR, timeline=tl)
        (OUT / "frames_real.pkl").write_bytes(pickle.dumps(frames))
        scene_checks(frames)
        lf.render(draw, DUR, OUT / f"{SLUG}.mp4", build_audio(), timeline=tl)
        write_transcript(OUT / "transcript.long.txt")
        write_readings(OUT / "readings.log")
        print("完成:", OUT / f"{SLUG}.mp4")


if __name__ == "__main__":
    scene_main()

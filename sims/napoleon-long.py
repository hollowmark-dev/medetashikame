"""ナポレオンの兵ロング「ナポレオンの兵を減らしたのは、本当にロシアの冬？」（横型ロング）— 2026-11-20 作成。
場面（描画・声の並び・照合・静止画）。作り・道具・点検は sims/sanbai-long.py と同じ。地図は Natural Earth（zip の shp をそのまま読む）。

  python -X utf8 sims/napoleon-long.py --fake-voice --scenecheck     場面の照合（偽の声の長さで）
  python -X utf8 sims/napoleon-long.py --fake-voice --contrast       文字のコントラスト（--scenecheck のあと）
  python -X utf8 sims/napoleon-long.py --fake-voice --stills         要所の静止画と 480px の一覧（out/napoleon-long/stills/・stills_key_480.png）
  python -X utf8 sims/napoleon-long.py --fake-voice --stills --at 12.5,40   好きな時刻の静止画（out/napoleon-long/scene_work/）
  python -X utf8 sims/napoleon-long.py --fake-voice --sheet          本編の全場面の静止画一覧（out/napoleon-long/body_stills_480*.png）
  python -X utf8 sims/napoleon-long.py --fake-voice --textcount --tag before|after   字幕を除く画面の文字数・大きい数字を場面ごとに数える（one_message_check_<tag>.md）
  python -X utf8 sims/napoleon-long.py --fake-voice --anchors       合図の時刻・場面の一覧
  python -X utf8 sims/napoleon-long.py --readings                    声の読み（readings.log）
  python -X utf8 sims/napoleon-long.py --docs                        文字起こし・読み・チャプター

台本: publish/napoleon-long/narration_C.md（文は変えない。〔 〕が画面の指示）。
数字: sims/napoleon_rough.py の segments() と同じくじ（種 20261116・1万人）を、起動時にここで回して出す（手で書き写さない）。out/napoleon-long/numbers.md と一致を assert する。
絵: 人は sims/napoleon_sprites/soldier.png だけで描く。ミナールの図は research/napoleon/minard/minard_commons.png（Commons・PD）の切り出し（箱は MINARD_BOX に名前つきで書く）。
    地図は research/napoleon/ne/ の Natural Earth 10m（今の国境は描かない）。帯・棒・札・印・道の線はコード。
声の速さ（2026-11-20 ユーザー決定）: speed 0.95・文と文の間 1.0秒・読点に0.25秒（voice.synth(..., pauses=(0.25, 0.0), safe_pauses=True)）。
本番の声・--render・mp4 の書き出しはここでは行わない（--fake-voice まで）。
"""

import datetime as dt
import json
import math
import pickle
import random
import re as _re
import struct
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path

SLUG = "napoleon-long"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / SLUG
RES = ROOT / "research" / "napoleon"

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
# 場面の切りかえの前後の間（言い終わり→切替 0.6秒・切替→声 0.7秒。冒頭は 0.4／0.6）
PACE_TRIAL = "--pace-old" not in sys.argv
TRIAL_LEAD = 0.7   # 場面が替わってから声まで
TRIAL_TAIL = 0.6   # 声が終わってから場面が替わるまで
TRIAL_CH = tuple(f"c{n}_" for n in range(0, 8))
TRIAL_PAIR = {"c0_": (0.6, 0.4), **{f"c{n}_": (TRIAL_LEAD, TRIAL_TAIL) for n in range(1, 8)}}
# 枠（地図・帯・棒・印の並び）が出そろうのに時間がかかる場面は 1.05秒前から出す（FRAME_LEAD_KEYS は場面の表から自動で決める）
TRIAL_LEAD_KEY = {}


def trial_lead(k_):
    return TRIAL_LEAD_KEY.get(k_, TRIAL_PAIR[k_[:3]][0])


def trial_gap(k_):
    return trial_lead(k_) + TRIAL_PAIR[k_[:3]][1]


NARR_PATH = ROOT / "publish" / SLUG / "narration_C.md"
VOICE_DIR = OUT / "voice"
WORK = OUT / "scene_work"


def ihalf(x):
    """画面・声に出す丸め（四捨五入）"""
    return int(math.floor(float(x) + 0.5))


# ============================================================
# 台本の読み込み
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
SPEED_V = 0.95          # 声の速さ（2026-11-20 ユーザー決定）
LINE_PAUSE = 1.0        # 文と文の間（同上）
VOICE_PAUSES = (0.25, 0.0)   # (読点に足す間, 句点に足す間)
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
                    out.append(lf.Line(lid, fix_reading(part), pause=(END_HOLD if (n == LAST_CH and last) else LINE_PAUSE), speed=SPEED_V))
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
    """偽の声の長さ（0.95 の速さ・読点に 0.25秒）。文字数 × 0.158 秒 ÷ speed ＋ 読点 0.25秒 ＋ 前後 0.25秒"""
    shown_, spoken = split_reading(text_)
    n = len(shown_) + sum(max(0, len(m.group(2)) * 0.55 - len(m.group(1)))
                          for m in _re.finditer(r"\{([^{}|]*)\|([^{}]*)\}", text_))
    return _FakeClip(shown_, spoken, 0.25 + n * 0.158 / speed + VOICE_PAUSES[0] * shown_.count("、"))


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
        # 11/23: 数字と助数詞（10｜人 など）の間でも折らない
        while out[i - 1] and out[i] and (out[i - 1][-1].isdigit() or out[i - 1][-1] in ",.") and (out[i][0].isdigit() or out[i][0] in ",." or out[i][0] in "人万千百倍日月度年か週キ"):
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
_ITEMS = _items()
tl = lf.Timeline(_ITEMS, VOICE_DIR, lead=0.5, synth=_syn)
S, E = tl.start, tl.end
DUR = tl.duration


def dur(i):
    return E(i) - S(i)


from long_bgm import bgm_track as _bgm  # noqa: E402  めでたしかめのロングの標準BGM（カスミソウ）


# ============================================================
# 場面の合図（文の一部で探す。見つからなければ止める。{表記|よみ} の入った所は避ける）
# ============================================================
ANCH = {
    # 0 冒頭
    "c0_q": (0, "国境の川を渡りました"), "c0_you": (0, "あなたも、その1人です"), "c0_lost": (0, "冬に負けた"),
    "c0_q2": (0, "本当に冬でしょうか"), "c0_each": (0, "兵1人ずつでちがいます"),
    "c0_shrink": (0, "に縮めて、数えてみます"),
    # 1 数え方
    "c1_a": (1, "数え方の決まりを"), "c1_minard": (1, "1枚の図にしました"), "c1_band": (1, "帯の太さが"), "c1_422": (1, "途中でわきへ分かれた隊"),
    "c1_ten": (1, "この本隊を、"), "c1_six": (1, "戦いで倒れる"), "c1_sum": (1, "まとめて「隊列からいなくなる」"), "c1_kuji": (1, "くじを引かせます"),
    "c1_out": (1, "外れたら"), "c1_snow": (1, "雪が降り始めたのは"),
    "c1_count": (1, "いなくなった日が、雪の前か"),
    # 2 主の問い
    "c2_a": (2, "最初の問いです"), "c2_q": (2, "いなくなった{10人"), "c2_pick": (2, "三つから、一つ選んでみてください"), "c2_dots": (2, "の点が、くじを引きながら"),
    "c2_ans": (2, "答えです。約9人でした"), "c2_8863": (2, "いなくなったのは、{8,863"), "c2_scatter": (2, "大きくちがいます"), "c2_rank": (2, "早い順に並べます"),
    "c2_med": (2, "ちょうど真ん中の人の日"), "c2_early": (2, "いちばん早い兵は"), "c2_median": (2, "中央値の兵が"), "c2_wit": (2, "ヴィテプスクという町"),
    "c2_before": (2, "雪が降る日より"), "c2_not": (2, "冬ではありませんでした"),
    # 3 なぜ1 夏の道
    "c3_a": (3, "なぜこれほど多くの兵"), "c3_bars": (3, "どの月にいなくなったか"), "c3_jun": (3, "渡ってからの1週間"), "c3_jul": (3, "7月は、"), "c3_aug": (3, "8月は、"),
    "c3_half": (3, "7月だけで"), "c3_walk": (3, "日付と町を、順に歩きます"), "c3_km": (3, "国境の川から、モスクワまでは"), "c3_82": (3, "着くまでに、"),
    "c3_cross": (3, "国境の川を渡ります"), "c3_wilna": (3, "に、ヴィルナに入ります"), "c3_month": (3, "ちょうど1か月"), "c3_wit": (3, "に、ヴィテプスクに入ります"),
    "c3_3w": (3, "およそ3週間"), "c3_smo": (3, "ごろ、スモレンスクに入ります"), "c3_1m": (3, "さらに、およそ1か月"), "c3_nobattle": (3, "大きな戦いのない"),
    "c3_heat": (3, "夏の暑さの中"), "c3_ill": (3, "病気が広がります"), "c3_food": (3, "食べ物は足りず"), "c3_stray": (3, "逃げ出す兵も出ます"),
    "c3_left": (3, "補給所に、残されます"), "c3_five": (3, "この5つが重なる"), "c3_unknown": (3, "図からは分かりません"), "c3_one": (3, "また1人と"),
    "c3_summer": (3, "雪どころか"),
    # 4 なぜ2 戦いか、道のりか
    "c4_a": (4, "大きな戦いで、どれだけ"), "c4_q0": (4, "では、いちばん大きな戦い"), "c4_boro": (4, "ボロジノの戦いです"), "c4_sep7": (4, "のことでした"),
    "c4_two": (4, "二つに分けます"), "c4_battle": (4, "一つは、ボロジノの戦いの前後"), "c4_road": (4, "もう一つは"), "c4_fig": (4, "図にある本当の人数"),
    "c4_q": (4, "何倍でしょうか"), "c4_pick": (4, "三つから、一つ選んでみてください"), "c4_ans": (4, "答えです。約8倍でした"), "c4_213": (4, "図の数で見ます"),
    "c4_27": (4, "戦いの前後では"), "c4_rate": (4, "およそ2倍"), "c4_days": (4, "でも、道のりは約"), "c4_8x": (4, "道のりの約70日には"), "c4_8y": (4, "それでも、いちばん大きな戦い"),
    "c4_moscow": (4, "あなたはモスクワに入ります"), "c4_2888": (4, "モスクワに着いたのは"), "c4_long": (4, "長い道のりでした"),
    # 5 試し1 帰り道は1日あたりなら
    "c5_a": (5, "ここまでで、行きの"), "c5_think": (5, "同じでしょうか"), "c5_cmp": (5, "1日あたりで比べます"), "c5_stay": (5, "モスクワにいた1か月あまり"),
    "c5_55": (5, "ごじゅうごにちかん"), "c5_82": (5, "はちじゅうにちかん"), "c5_incl": (5, "ふくまれます"),
    "c5_q": (5, "行きの何倍でしょうか"), "c5_pick": (5, "三つから、一つ選んでみてください"),
    "c5_ans": (5, "答えです。約5倍でした"), "c5_count": (5, "人数だけを見ると"), "c5_div": (5, "その日に残っていた人で割ると"), "c5_split": (5, "雪のあとに分かれます"),
    "c5_1751": (5, "モスクワを出たのは"), "c5_nosnow": (5, "まだ雪は降っていません"), "c5_1137": (5, "隊列に残っていたのは"), "c5_sum": (5, "行きの道の"),
    "c5_pursuit": (5, "追ってくるロシアの軍"), "c5_conc": (5, "ずっと高い道でした"),
    # 6 試し2 雪の日まで残れたら
    "c6_a": (6, "雪の日まで、残れたら"), "c6_1137": (6, "雪の日に残っていた"), "c6_def": (6, "「戻れた」と数えます"), "c6_stray": (6, "はぐれてあとから"),
    "c6_q": (6, "戻れるのは"), "c6_pick": (6, "三つから、一つ選んでみてください"), "c6_walk": (6, "雪の日から、国境の川まで歩きます"), "c6_fire": (5, "降参しませんでした"),
    "c6_leave": (5, "あなたは、モスクワを出ます"), "c6_four": (6, "そして川を渡る所です"), "c6_cossack": (6, "コサックと呼ばれる"), 
    "c6_temp": (6, "帰り道の気温も"), "c6_m11": (6, "マイナス11度"), "c6_m26": (6, "マイナス26度"), 
    "c6_bere": (6, "ベレジナ川を渡ります"), "c6_m38": (6, "マイナス38度"), 
    "c6_q2": (6, "戻れたのは、何人"), "c6_ans": (6, "答えです。"), "c6_walked": (6, "歩ききった人です"), "c6_best": (6, "いちばん長く歩いた兵"),
    "c6_15": (6, "さっきの約5倍を"), "c6_74": (6, "いなくなる道でした"), "c6_most": (6, "ほとんどは"), "c6_cap": (6, "生き延びた人もいました"),
    "c6_unknown": (6, "この図からは分かりません"), "c6_general": (6, "冬将軍"), "c6_few2": (6, "少しの人でした"),
    # 7 締め
    "c7_a": (7, "冬ではありませんでした"), "c7_b": (7, "雪のあとの道は"), "c7_c": (7, "あなたが兵なら"), "c7_ch": (7, "このチャンネルでは"), "c7_sub": (7, "チャンネル登録"),
}


def _find(n, sub):
    hits = [lid for lid, (cn, txt) in LINES.items() if cn == n and sub in txt]
    if len(hits) != 1:
        raise SystemExit(f"台本の手がかり「{sub}」が 第{n}章で {len(hits)} 件（1件だけのはず）。narration_C.md が変わったら ANCH を直してください")
    return hits[0]


ID = {k: _find(*v) for k, v in ANCH.items()}

# ---- 場面の並び（名前, 始まり, 描く関数の名前）。始まり: 合図のキー＝その文の頭の前 ／ "ch:N"＝章カードのあと ／ "z:キー"＝0章 ／ "zero"・"end" ----
SC_TABLE = [
    ("open", "zero", "sc_open"), ("c0_you", "z:c0_you", "sc_c0_you"), ("c0_lost", "z:c0_lost", "sc_c0_lost"),
    ("c0_each", "z:c0_each", "sc_c0_each"), ("c0_shrink", "z:c0_shrink", "sc_c0_shrink"),
    ("c1_a", "ch:1", "sc_c1_a"), ("c1_minard", "c1_minard", "sc_c1_minard"), ("c1_422", "c1_422", "sc_c1_422"), ("c1_ten", "c1_ten", "sc_c1_ten"), ("c1_six", "c1_six", "sc_c1_six"),
    ("c1_kuji", "c1_kuji", "sc_c1_kuji"), ("c1_snow", "c1_snow", "sc_c1_snow"),
    ("c1_count", "c1_count", "sc_c1_count"),
    ("c2_q", "ch:2", "sc_c2_q"), ("c2_dots", "c2_dots", "sc_c2_dots"), ("c2_ans", "c2_ans", "sc_c2_ans"), ("c2_8863", "c2_8863", "sc_c2_8863"),
    ("c2_scatter", "c2_scatter", "sc_c2_scatter"), ("c2_rank", "c2_rank", "sc_c2_rank"), ("c2_med", "c2_med", "sc_c2_med"), ("c2_early", "c2_early", "sc_c2_early"),
    ("c2_median", "c2_median", "sc_c2_median"), ("c2_before", "c2_before", "sc_c2_before"), ("c2_not", "c2_not", "sc_c2_not"),
    ("c3_a", "ch:3", "sc_c3_a"), ("c3_bars", "c3_bars", "sc_c3_bars"), ("c3_half", "c3_half", "sc_c3_half"), ("c3_walk", "c3_walk", "sc_c3_walk"), ("c3_82", "c3_82", "sc_c3_82"), ("c3_cross", "c3_cross", "sc_c3_cross"),
    ("c3_wilna", "c3_wilna", "sc_c3_wilna"), ("c3_month", "c3_month", "sc_c3_month"), ("c3_wit", "c3_wit", "sc_c3_wit"), ("c3_3w", "c3_3w", "sc_c3_3w"),
    ("c3_smo", "c3_smo", "sc_c3_smo"), ("c3_1m", "c3_1m", "sc_c3_1m"), ("c3_nobattle", "c3_nobattle", "sc_c3_nobattle"), ("c3_five", "c3_heat", "sc_c3_five"),
    ("c3_unknown", "c3_unknown", "sc_c3_unknown"), ("c3_one", "c3_one", "sc_c3_one"), ("c3_summer", "c3_summer", "sc_c3_summer"),
    ("c4_a", "ch:4", "sc_c4_a"), ("c4_q0", "c4_q0", "sc_c4_q0"), ("c4_boro", "c4_boro", "sc_c4_boro"), ("c4_two", "c4_two", "sc_c4_two"), ("c4_fig", "c4_fig", "sc_c4_fig"),
    ("c4_ans", "c4_ans", "sc_c4_ans"), ("c4_213", "c4_213", "sc_c4_213"), ("c4_gzh", "c4_27", "sc_c4_gzh"), ("c4_rate", "c4_rate", "sc_c4_rate"), ("c4_days", "c4_days", "sc_c4_days"), ("c4_8x", "c4_8x", "sc_c4_8x"), ("c4_moscow", "c4_moscow", "sc_c4_moscow"), ("c4_long", "c4_long", "sc_c4_long"),
    ("c5_a", "ch:5", "sc_c5_a"), ("c5_think", "c5_think", "sc_c5_think"), ("c5_cmp", "c5_cmp", "sc_c5_cmp"), ("c6_fire", "c6_fire", "sc_c6_fire"), ("c6_leave", "c6_leave", "sc_c6_leave"), ("c5_stay", "c5_stay", "sc_c5_stay"), ("c5_55", "c5_55", "sc_c5_55"), ("c5_82", "c5_82", "sc_c5_82"), ("c5_incl", "c5_incl", "sc_c5_incl"),
    ("c5_q", "c5_q", "sc_c5_q"), ("c5_ans", "c5_ans", "sc_c5_ans"), ("c5_count", "c5_count", "sc_c5_count"),
    ("c5_split", "c5_split", "sc_c5_split"), ("c5_1751", "c5_1751", "sc_c5_1751"), ("c5_1137", "c5_1137", "sc_c5_1137"), ("c5_sum", "c5_sum", "sc_c5_sum"),
    ("c5_pursuit", "c5_pursuit", "sc_c5_pursuit"), ("c5_conc", "c5_conc", "sc_c5_conc"),
    ("c6_a", "ch:6", "sc_c6_a"), ("c6_1137", "c6_1137", "sc_c6_1137"), ("c6_def", "c6_def", "sc_c6_def"), ("c6_stray", "c6_stray", "sc_c6_stray"), ("c6_q", "c6_q", "sc_c6_q"), ("c6_walk", "c6_walk", "sc_c6_walk"), 
    ("c6_four", "c6_four", "sc_c6_four"), ("c6_cossack", "c6_cossack", "sc_c6_cossack"), ("c6_temp", "c6_temp", "sc_c6_temp"), ("c6_m11", "c6_m11", "sc_c6_m11"), ("c6_m26", "c6_m26", "sc_c6_m26"),
    ("c6_bere", "c6_bere", "sc_c6_bere"), ("c6_m38", "c6_m38", "sc_c6_m38"), 
    ("c6_q2", "c6_q2", "sc_c6_q2"), ("c6_ans", "c6_ans", "sc_c6_ans"), ("c6_walked", "c6_walked", "sc_c6_walked"), ("c6_15", "c6_15", "sc_c6_15"), ("c6_74", "c6_74", "sc_c6_74"),
    ("c6_most", "c6_most", "sc_c6_most"), ("c6_cap", "c6_cap", "sc_c6_cap"), ("c6_unknown", "c6_unknown", "sc_c6_unknown"), ("c6_general", "c6_general", "sc_c6_general"), ("c6_few2", "c6_few2", "sc_c6_few2"),
    ("c7_a", "ch:7", "sc_c7_a"), ("c7_b", "c7_b", "sc_c7_b"), ("c7_c", "c7_c", "sc_c7_c"), ("c7_close", "c7_ch", "sc_c7_close"), ("c7_sub", "c7_sub", "sc_c7_sub"), ("end", "end", "sc_end"),
]

# ---- 枠（地図・帯・棒・印の並び）が要る場面は、場面が替わってから声まで 1.05秒にする（枠は声の0.5秒前までにそろえる）----
FRAME_SCENES = {
    "c1_ten", "c1_minard", "c1_six", "c1_kuji", "c1_snow", "c1_count", "c2_dots", "c2_scatter", "c2_rank", "c2_med", "c2_early", "c2_median", "c2_before",
    "c3_bars", "c3_walk", "c3_cross", "c3_wilna", "c3_month", "c3_wit", "c3_3w", "c3_smo", "c3_1m", "c3_nobattle", "c3_five", "c3_summer",
    "c4_boro", "c4_two", "c4_213", "c4_moscow", "c5_cmp", "c5_stay", "c5_55", "c5_count", "c5_split", "c5_1751", "c5_1137",
    "c6_1137", "c6_walk", "c6_leave", "c6_four", "c6_temp", "c6_bere", "c6_m38", "c6_ans", "c6_15", "c6_74", "c6_few2",
    "c1_422", "c3_half", "c3_82", "c4_gzh", "c4_days", "c4_8x", "c5_82", "c5_incl", "c6_def", "c6_stray", "c6_m11", "c6_m26",
}
for _n, _sp, _f in SC_TABLE:
    _k = _sp[2:] if _sp.startswith("z:") else _sp
    if _n in FRAME_SCENES and _k in ANCH:
        TRIAL_LEAD_KEY[_k] = 1.05

# ---- 場面の切りかえの間: 場面の最初の文の前の間を 1.05秒以上にする（0章は足さない）----
SCENE_GAP = 1.05
SCENE_KEYS = [k for _n, k, _f in SC_TABLE if k in ANCH]
HOLD_AFTER = {}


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
LAST_KEY = "c7_sub"
T_ES = Ek(LAST_KEY) + 0.5

# ============================================================
# データ（sims/napoleon_rough.py と同じくじ。種 20261116・1万人。手で書き写さない）
# ============================================================
from napoleon_rough import MOSCOW, N as N_SIM, SEED as SEED_SIM, SNOW, START, segments  # noqa: E402

D = dt.date
LEAVE = D(1812, 10, 19)
END_D = D(1812, 12, 13)
assert (N_SIM, SEED_SIM) == (10_000, 20261116)


def _simulate():
    segs = segments()
    rng = np.random.default_rng(SEED_SIM)
    gone = []
    for _ in range(N_SIM):
        out = None
        for d0, d1, keep, _nm in segs:
            if rng.random() > keep:
                out = d0 + dt.timedelta(days=int(rng.integers(0, (d1 - d0).days + 1)))
                break
        gone.append(out)
    return gone


GONE = _simulate()
LOST = sorted(g for g in GONE if g)
BACK = N_SIM - len(LOST)
N_LOST = len(LOST)
N_BEFORE_SNOW = sum(1 for g in LOST if g < SNOW)                 # 雪（11/6）より前にいなくなった
N_OUTBOUND = sum(1 for g in LOST if g <= MOSCOW)                 # 行き（9/14 まで）
N_RET_PRE = N_BEFORE_SNOW - N_OUTBOUND                           # 帰りの雪の前
N_AFTER_SNOW = sum(1 for g in LOST if g >= SNOW)                  # 雪の日（11/6）以後にいなくなった
N_SNOWDAY = N_SIM - N_BEFORE_SNOW                                # 雪の日に隊列にいた
N_MOSCOW = sum(1 for g in GONE if g is None or g > MOSCOW)       # モスクワに着いた（9/14 に隊列にいた）
MONTHS = {}
for _g in LOST:
    MONTHS[_g.month] = MONTHS.get(_g.month, 0) + 1
EARLIEST, MEDIAN_D = LOST[0], LOST[N_SIM // 2 - 1]
_battle = (D(1812, 9, 1), D(1812, 9, 9))


def _hz(a, b):
    n0 = sum(1 for g in GONE if g is None or g >= a)
    n1 = sum(1 for g in GONE if g is None or g > b)
    return 1 - (n1 / n0) ** (1 / (b - a).days), n0, n1


HZ_OUT, _n0_out, _n1_out = _hz(START, MOSCOW)
HZ_RET, _n0_ret, _n1_ret = _hz(LEAVE, END_D)
# 起動時の照合（手で書き写さない。値は briefs と numbers.md の数）
assert N_LOST == 9958, N_LOST
assert N_BEFORE_SNOW == 8863 and N_OUTBOUND == 7112 and N_RET_PRE == 1751 and N_SNOWDAY == 1137, (N_BEFORE_SNOW, N_OUTBOUND, N_RET_PRE, N_SNOWDAY)
assert N_AFTER_SNOW == 1095 and N_AFTER_SNOW == N_LOST - N_BEFORE_SNOW, N_AFTER_SNOW
assert BACK == 42 and N_MOSCOW == 2888, (BACK, N_MOSCOW)
assert (MONTHS[6], MONTHS[7], MONTHS[8]) == (500, 4564, 1211), MONTHS
assert EARLIEST == D(1812, 6, 28) and (EARLIEST - START).days == 4, EARLIEST
assert MEDIAN_D == D(1812, 7, 30) and (MEDIAN_D - START).days == 36, MEDIAN_D
assert round(HZ_OUT * 100, 2) == 1.50 and round(HZ_RET * 100, 2) == 7.40 and round(HZ_RET / HZ_OUT) == 5, (HZ_OUT, HZ_RET)
assert (MOSCOW - START).days == 82 and (END_D - LEAVE).days == 55 and (SNOW - LEAVE).days == 18
# 図の数（手書きの数から計算）
FIG_START, FIG_WIT, FIG_GZH, FIG_MOS = 340_000, 175_000, 127_100, 100_000
FIG_ROAD, FIG_BATTLE = FIG_START - FIG_GZH, FIG_GZH - FIG_MOS
assert FIG_ROAD // 10000 == 21 and ihalf((FIG_ROAD % 10000) / 1000) == 3        # 21万3千
assert FIG_BATTLE // 10000 == 2 and ihalf((FIG_BATTLE % 10000) / 1000) == 7      # 2万7千
FIG_RATIO = FIG_ROAD / FIG_BATTLE
assert round(FIG_RATIO) == 8                                                           # 約8倍
_hz_road = 1 - (FIG_GZH / FIG_START) ** (1 / (_battle[0] - START).days)
_hz_battle = 1 - (FIG_MOS / FIG_GZH) ** (1 / (_battle[1] - _battle[0]).days)
assert 1.8 < _hz_battle / _hz_road < 2.3, (_hz_road, _hz_battle)                       # 戦いの週のほうが およそ2倍
assert round(N_SNOWDAY / BACK) == 27                                                   # 雪の日に残っていた人では 約27人に1人
assert (MOSCOW - START).days - (END_D - LEAVE).days == 27                              # 行きより27日短い
_NM = (OUT / "numbers.md").read_text(encoding="utf-8")
for _s in ("2888人", "42人", "9958人", "1812-06-28", "1812-07-30", "6月 500人", "7月 4564人", "8月 1211人",
           "1.50%", "7.40%", "1095人", "7112人"):
    assert _s in _NM, f"numbers.md に「{_s}」が無い"


def fmt(n):
    return f"{n:,}"


# 1万人を「いなくなった日が早い順」に並べた100個の印（1印＝100人。印の日＝その100人の真ん中の人の日。いなくならなかった人は最後）
_ORDER = sorted(range(N_SIM), key=lambda i: (GONE[i] is None, GONE[i] or D(2000, 1, 1)))
ICON_DATE = [GONE[_ORDER[k * 100 + 50]] for k in range(100)]

# ============================================================
# 見た目（共通の道具・sanbai-long.py と同じ）
# ============================================================
ctx_t = [0.0]
W_, H_ = lf.W, lf.H
WHITE, YEL, PALE, REDC = "#ffffff", "#ffe14a", "#d6e2f5", "#e8505b"
PANEL = "#1c2a2e"
BASE_BG = "#3a2a1a"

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


def snowfall(ctx, t, a=0.55, n=110, seed=8):
    """ゆっくり降る雪（カードの外の夜明けの空に）。10秒に1回は画面が動くように"""
    rnd = random.Random(seed)
    for i in range(n):
        x0, y0 = rnd.uniform(0, W_), rnd.uniform(0, H_ + 40)
        sp = rnd.uniform(35, 80)
        r = rnd.uniform(3.0, 7.0)
        x = (x0 + 14 * t + 22 * math.sin(t * 0.6 + i)) % W_
        y = (y0 + sp * t) % (H_ + 40) - 20
        disc(ctx, x, y, r, "#ffffff", a * rnd.uniform(0.45, 1.0))


def chart_bg(ctx, t):
    """グラフ・表・地図の場面の後ろ: 夜明けの空（紺→紫→あかね）と、ゆっくり降る雪（カードの外だけに見える）"""
    ctx.set_source(lin(0, 0, 0, H_, [(0, "#1a2250", 1), (0.55, "#4a3770", 1), (1, "#c8635c", 1)]))
    ctx.rectangle(0, 0, W_, H_)
    ctx.fill()
    snowfall(ctx, t)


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
# 章カード（平たい板・番号の字は黄色）。章見出しは7字まで
# ============================================================
CARD_BY_N = {1: ["数え方"], 2: ["問い", "雪の前？あと？"], 3: ["なぜ", "夏の道"], 4: ["なぜ", "戦いでは？"], 5: ["帰り道は", "1日あたり？"],
             6: ["雪の日まで", "残れたら？"], 7: ["まとめ"]}
CARD_LINES = {s_ for v in CARD_BY_N.values() for s_ in v}
CARD_HOLD = {n: max(3.0, len("".join(v)) / 8 + 1 + 0.4) for n, v in CARD_BY_N.items()}
FIRST_SC = {1: "c1_a", 3: "c3_a", 4: "c4_a", 5: "c5_a", 6: "c6_a"}
YEL_WORDS = {"問い", "なぜ", "まとめ", "数え方", "帰り道は"}


def overlays(ctx, t):
    ch = tl.chapter_at(t)
    if ch and ch[0] > 0:
        n = CHAPS[ch[0]]["n"]
        age = t - ch[1]
        hold = CARD_HOLD.get(n, 3.0)
        fs_ = FIRST_SC.get(n)
        if fs_ and fs_ in SC_END:                                  # 章の頭の場面が終わるまで、章の名前の札を出しておく
            hold = max(hold, SC_END[fs_] - ch[1] - 0.2)
        if 0 <= age <= hold:
            a = clamp01(age / 0.35) * clamp01((hold - age) / 0.4)
            rows = CARD_BY_N[n]
            rr = [(s_, 76, YEL if s_ in YEL_WORDS else WHITE) for s_ in rows]
            sc = 0.92 + 0.08 * ease_out(clamp01(age / 0.35))      # 入りだけ大きくなる（消えるときは縮めない）
            ctx.save()
            ctx.translate(960, 440)
            ctx.scale(sc, sc)
            panel(ctx, rr, 0, 0, a=a, pad=(60, 34), border=YEL)
            ctx.restore()


def ch_start(n):
    return S(f"ch{n}")


# ============================================================
# 色・背景
# ============================================================
ORANGE, NAVY = "#d9622b", "#2b4a7c"
ORANGE_D = "#a8421a"                      # 白い文字をのせる濃いだいだい（4.5:1 以上）
SUMMERC, STAYC, AUTUMNC, WINTERC = "#f0a64e", "#cfc6b4", "#a8621f", "#8dbbe0"
PLAINC, TRACKC = "#b9c4cd", "#e1e5e8"
LANDC, WATERC, RIVERC = "#ece4cf", "#bfd6e2", "#7fa9c6"
GREYC = "#9a9a9a"


def chart_bg(ctx, t, snow=False):
    ctx.set_source(lin(0, 0, 0, H_, [(0, "#1d2733", 1), (1, "#3b4b5d", 1)]))
    ctx.rectangle(0, 0, W_, H_)
    ctx.fill()
    if snow:
        snowfall(ctx, t, 0.5)


def card_scene(ctx, t, y0=40, y1=900, x0=110, x1=1810, snow=False):
    chart_bg(ctx, t, snow)
    chart_card(ctx, x0, y0, x1, y1)


# ============================================================
# 兵の画像（sims/napoleon_sprites/soldier.png だけ。人をコードの図形で組み立てない）
# ============================================================
_SPR_DIR = ROOT / "sims" / "napoleon_sprites"
_SPRITES = {}
_SBUF = {}
_SMASK = {}
SOLD_STAT = {"n": 0}
COLD = (118, 150, 196)


def _spr(name):
    if name not in _SPRITES:
        base = Image.open(_SPR_DIR / "soldier.png").convert("RGBA")
        base = base.crop(base.getbbox())
        px_ = np.array(base)                      # 帽子の右上の白い三日月（紋に見える）を帽子の紺で塗る（元ファイルは変えない）
        sx, sy = base.width / 1307.0, base.height / 2243.0
        reg = px_[int(120 * sy):int(175 * sy), int(865 * sx):int(895 * sx)]
        reg[reg[..., 3] > 0, :3] = (28, 32, 56)
        base = Image.fromarray(px_, "RGBA")
        kind = name
        if name.endswith("_l"):
            base = base.transpose(Image.FLIP_LEFT_RIGHT)
            kind = name[:-2]
        arr = np.array(base).astype(np.float32)
        if kind == "cold":                       # 冬の兵: 白いズボン・帯だけ灰色の外套の色へ。肌と紺は変えない。上に積もった雪
            rgb = arr[..., :3]
            lum = rgb.mean(axis=2)
            sat = rgb.max(axis=2) - rgb.min(axis=2)
            whiteish = (lum >= 200) & (sat < 40) & (arr[..., 3] > 20)
            rgb[whiteish] = rgb[whiteish] * 0.4 + np.array((183, 188, 196), np.float32) * 0.6
            h_, w_ = arr.shape[:2]
            lim = int(h_ * 0.36)
            sn = max(3, int(h_ * 0.02))
            for cx in range(w_):
                col = np.where(arr[:lim, cx, 3] > 128)[0]
                if len(col):
                    y0_ = int(col[0])
                    arr[y0_:y0_ + sn, cx, :3] = (255, 255, 255)
                    arr[y0_ + sn:y0_ + sn + 1, cx, :3] = (174, 191, 210)
        elif kind == "gray":                     # いなくなった印: 灰色
            lum = arr[..., :3].mean(axis=2, keepdims=True)
            arr[..., :3] = lum * 0.45 + 80
        _SPRITES[name] = Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8), "RGBA")
    return _SPRITES[name]


def _ssurf(name, w):
    w = max(6, int(round(w)))
    key = (name, w)
    if key not in _SBUF:
        im = _spr(name)
        h = max(4, int(round(im.height * w / im.width)))
        arr = np.array(im.resize((w, h), Image.LANCZOS)).astype(np.float32)
        a_ = arr[..., 3:4] / 255.0
        bgra = np.empty((h, w, 4), np.uint8)
        bgra[..., 0] = np.round(arr[..., 2] * a_[..., 0])
        bgra[..., 1] = np.round(arr[..., 1] * a_[..., 0])
        bgra[..., 2] = np.round(arr[..., 0] * a_[..., 0])
        bgra[..., 3] = np.round(arr[..., 3])
        buf = bytearray(bgra.tobytes())
        _SBUF[key] = (cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, w, h, w * 4), buf, w, h)
    return _SBUF[key]


def _spr_mask(name, w, h):
    k = (name, int(round(w)), int(round(h)))
    if k not in _SMASK:
        _SMASK[k] = np.array(_spr(name).resize(k[1:], Image.LANCZOS))[..., 3] > 20
    return _SMASK[k]


SOLD_RATIO = None


def sold_ratio():
    im = _spr("soldier")
    return im.height / im.width


def sprite(ctx, name, x, y, w, a=1.0, anchor="c", label="兵", rec=True):
    """兵の画像を幅 w で描く。anchor: 'c'＝中心が (x, y)／'b'＝足もと中央が (x, y)。戻り値 (x0, y0, x1, y1)"""
    surf, _b, sw, sh = _ssurf(name, w)
    x0 = x - sw / 2
    y0 = y - sh / 2 if anchor == "c" else y - sh
    if a <= 0.003:
        return (x0, y0, x0 + sw, y0 + sh)
    SOLD_STAT["n"] += 1
    if rec:
        _rec(ctx, "soldier", label, x0, y0, x0 + sw, y0 + sh, a=a, spr=name)
    ctx.set_source_surface(surf, x0, y0)
    ctx.paint_with_alpha(a)
    return (x0, y0, x0 + sw, y0 + sh)


def soldier(ctx, x, yfeet, h, a=1.0, name="soldier", label="兵", snow=0.0):
    """兵。h＝高さ。足もと中央が (x, yfeet)。snow>0 なら帽子と肩に雪の粒を重ねる"""
    w = h / sold_ratio()
    if name.startswith("cold") and h < 100 and a > 0.003:       # 小さいとき: 雪の地面（水色の丸い台）を敷いて「雪の中の兵」と分かるように
        ctx.save()
        ctx.translate(x, yfeet - h * 0.42)
        ctx.scale(1.0, 0.85)
        ctx.arc(0, 0, h * 0.6, 0, 2 * math.pi)
        ctx.restore()
        tset(ctx, "#dce8f3", a)
        ctx.fill_preserve()
        tset(ctx, "#8fb0cf", a)
        ctx.set_line_width(3)
        ctx.stroke()
    box = sprite(ctx, name, x, yfeet, w, a, anchor="b", label=label)
    if name.startswith("cold") and a > 0.003:                   # 息（顔の前に白い丸2つ）
        x0, y0, x1, y1 = box
        dirx = -1 if name.endswith("_l") else 1
        bx = (x0 + x1) / 2 + dirx * (x1 - x0) * 0.42
        by = y0 + (y1 - y0) * 0.19
        disc(ctx, bx + dirx * h * 0.03, by, h * 0.03, "#ffffff", 0.7 * a)
        disc(ctx, bx + dirx * h * 0.09, by - h * 0.02, h * 0.02, "#ffffff", 0.6 * a)


# ============================================================
# ミナールの図（Commons・PD）の切り出し。箱は図を目で見て決めた（x0, y0, x1, y1・2003×955 の画素）
# ============================================================
MINARD_PNG = RES / "minard" / "minard_commons.png"
MINARD_CREDIT = "C. J. Minard 1869（PD）"
MINARD_BOX = {
    # 冒頭・数え方: 左端（422,000 だけ。400,000・わきの隊の 22,000 と 6,000・帰りの帯は枠の外）
    "left_422000": (30, 292, 190, 552),
    # なぜ1: ヴィテプスクの東（175,000 だけ。145,000・帰りの黒い帯は枠の外）
    "wit_175": (935, 300, 1184, 486),
    # なぜ1: スモレンスクの手前（145,000 だけ。175,000・帰りの黒い帯は枠の外）
    "smo_145": (1115, 320, 1268, 478),
    # なぜ2: モスクワの手前の行きの帯（127,100 と 100,000 だけ。帰りの黒い帯は枠の外）
    "gzh_127": (1545, 92, 1795, 270),
    # 数え方: 本隊の帯の途中（数字なし。わきの隊・帰りの帯は枠の外）
    "band_mid": (560, 335, 790, 548),
    # 試し2の答え: 帰りの帯（モスクワから西へ。帯の終わりの手書きの数（4.000・10.000・8.000）は枠の外）
    "ret_band": (880, 150, 2003, 625),
}
_MINARD_IM = None
_MSURF = {}


def minard_surface(name):
    global _MINARD_IM
    if name not in _MSURF:
        if _MINARD_IM is None:
            _MINARD_IM = Image.open(MINARD_PNG).convert("RGB")
        im = _MINARD_IM.crop(MINARD_BOX[name])
        arr = np.array(im)
        h, w = arr.shape[:2]
        bgra = np.empty((h, w, 4), np.uint8)
        bgra[..., 0], bgra[..., 1], bgra[..., 2], bgra[..., 3] = arr[..., 2], arr[..., 1], arr[..., 0], 255
        buf = bytearray(bgra.tobytes())
        _MSURF[name] = (cairo.ImageSurface.create_for_data(buf, cairo.FORMAT_ARGB32, w, h, w * 4), buf, w, h)
    return _MSURF[name]


def minard(ctx, name, box, k=1.0, a=1.0, focus=(0.5, 0.5), paint=(), label="ミナールの図"):
    """切り出した図を、箱 (x0, y0, x1, y1) の中に収める（k>1 でゆっくり寄る。focus は寄る中心の割合）。paint=[(割合の箱, 色)] は紙の色で塗りつぶす"""
    surf, _b, cw, chh = minard_surface(name)
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    s0 = min(bw / cw, bh / chh)
    dw, dh = cw * s0, chh * s0
    ox, oy = x0 + (bw - dw) / 2, y0 + (bh - dh) / 2                 # 収めた図の左上
    _rec(ctx, "fig", label, ox, oy, ox + dw, oy + dh, a=a)
    if a <= 0.003:
        return (ox, oy, ox + dw, oy + dh)
    ctx.save()
    ctx.rectangle(ox, oy, dw, dh)
    ctx.clip()
    fx, fy = ox + dw * focus[0], oy + dh * focus[1]
    ctx.translate(fx, fy)
    ctx.scale(k, k)
    ctx.translate(-fx, -fy)
    ctx.translate(ox, oy)
    ctx.scale(s0, s0)
    ctx.set_source_surface(surf, 0, 0)
    ctx.get_source().set_filter(cairo.FILTER_BEST)
    ctx.paint_with_alpha(a)
    for (bx0, by0, bx1, by1), col in paint:
        tset(ctx, col, a)
        ctx.rectangle(bx0 * cw, by0 * chh, (bx1 - bx0) * cw, (by1 - by0) * chh)
        ctx.fill()
    ctx.restore()
    ctx.save()
    tset(ctx, "#8b8472", a)
    ctx.set_line_width(3)
    ctx.rectangle(ox, oy, dw, dh)
    ctx.stroke()
    ctx.restore()
    return (ox, oy, ox + dw, oy + dh)


class MZ:
    """地図だけの場面で、地図まわりを大きく見せる（地図の左上を中心に k 倍）。中で描く印・線・文字もいっしょに大きくなる"""

    def __init__(self, ctx, k=1.34):
        self.ctx, self.k = ctx, k

    def __enter__(self):
        self.ctx.save()
        self.ctx.translate(MAP_X, MAP_Y)
        self.ctx.scale(self.k, self.k)
        self.ctx.translate(-MAP_X, -MAP_Y)

    def __exit__(self, *a):
        self.ctx.restore()


def minard_credit2(ctx, x, y, a=1.0):
    """右の列用: 2行（C. J. Minard／1869（PD））"""
    tx(ctx, "C. J. Minard", x, y, 40, UNITC, align="right", a=a)
    tx(ctx, "1869（PD）", x, y + 46, 40, UNITC, align="right", a=a)


def minard_credit(ctx, x, y, a=1.0, align="right", plate=False):
    if plate and a > 0.003:                                   # 絵の背景が地面などのとき: 無地の板を敷く
        w = text_width(MINARD_CREDIT, 40) + 36
        x0 = x - w if align == "right" else x
        tset(ctx, CARDC, a)
        rrect(ctx, x0, y - 30, w, 60, 14)
        ctx.fill()
        tx(ctx, MINARD_CREDIT, x0 + w / 2, y, 40, DARKTXT, a=a)
        return
    tx(ctx, MINARD_CREDIT, x, y, 40, UNITC, align=align, a=a)


# ============================================================
# 地図（Natural Earth 10m を zip のまま読む）。今の国境は描かない
# ============================================================
BB = (21.0, 51.5, 40.5, 58.5)                 # 読む範囲（経度・緯度）
LON0, LON1, LAT0, LAT1 = 21.0, 39.0, 52.5, 57.0
K_LAT = math.cos(math.radians(55.0))
MAP_X, MAP_Y, MAP_W = 130, 62, 1240
MAP_S = MAP_W / ((LON1 - LON0) * K_LAT)       # 緯度1度あたりの画素
MAP_H = int(round((LAT1 - LAT0) * MAP_S))


def mxy(lon, lat):
    return (MAP_X + (lon - LON0) * K_LAT * MAP_S, MAP_Y + (LAT1 - lat) * MAP_S)


def _read_shp(zip_stem):
    z = zipfile.ZipFile(RES / "ne" / f"ne_10m_{zip_stem}.zip")
    b = z.read(f"ne_10m_{zip_stem}.shp")
    names = []
    try:
        d = z.read(f"ne_10m_{zip_stem}.dbf")
        nrec, hl, rl = struct.unpack("<IHH", d[4:12])
        fields, o = [], 32
        while d[o] != 0x0D:
            fields.append((d[o:o + 11].split(b"\0")[0].decode(), d[o + 16]))
            o += 32
        off0 = 1
        for n_, l_ in fields:
            if n_ == "name":
                break
            off0 += l_
        l_name = dict(fields).get("name", 0)
        for i in range(nrec):
            rec = d[hl + i * rl:hl + (i + 1) * rl]
            names.append(rec[off0:off0 + l_name].split(b"\0")[0].decode("latin1", "replace").strip() if l_name else "")
    except KeyError:
        pass
    out, o, idx = [], 100, 0
    while o < len(b):
        _, cl = struct.unpack(">ii", b[o:o + 8])
        o += 8
        st = struct.unpack("<i", b[o:o + 4])[0]
        if st in (3, 5):
            xmin, ymin, xmax, ymax = struct.unpack("<4d", b[o + 4:o + 36])
            if xmax >= BB[0] and xmin <= BB[2] and ymax >= BB[1] and ymin <= BB[3]:
                nparts, npts = struct.unpack("<ii", b[o + 36:o + 44])
                parts = struct.unpack("<%di" % nparts, b[o + 44:o + 44 + 4 * nparts])
                pts = np.frombuffer(b[o + 44 + 4 * nparts:o + 44 + 4 * nparts + 16 * npts], "<f8").reshape(npts, 2)
                out.append((st, parts, pts, names[idx] if idx < len(names) else ""))
        o += 2 * cl
        idx += 1
    return out


_MAPSURF = {}


def _local(pts):
    return ((pts[:, 0] - LON0) * K_LAT * MAP_S, (LAT1 - pts[:, 1]) * MAP_S)


def _trace(ctx, parts, pts, close):
    xs, ys = _local(pts)
    n = len(pts)
    for k, a in enumerate(parts):
        e = parts[k + 1] if k + 1 < len(parts) else n
        ctx.move_to(xs[a], ys[a])
        for i in range(a + 1, e):
            ctx.line_to(xs[i], ys[i])
        if close:
            ctx.close_path()


def map_surface(cold=False):
    """陸・湖・川・海岸線を1枚の絵にして、毎コマ貼る（out/napoleon-long/scene_work/map_base.png にも書く）"""
    if cold in _MAPSURF:
        return _MAPSURF[cold]
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, MAP_W, MAP_H)
    c = cairo.Context(surf)
    c.rectangle(0, 0, MAP_W, MAP_H)
    c.clip()
    tset(c, WATERC)
    c.paint()
    land = _read_shp("land")
    tset(c, "#dfe6ea" if cold else LANDC)
    c.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    for _st, parts, pts, _nm in land:
        _trace(c, parts, pts, True)
    c.fill()
    for _st, parts, pts, _nm in _read_shp("lakes"):
        _trace(c, parts, pts, True)
        tset(c, WATERC)
        c.fill_preserve()
        tset(c, "#9ebccb")
        c.set_line_width(1.5)
        c.stroke()
    tset(c, "#9bb3bd")
    c.set_line_width(2.0)
    for _st, parts, pts, _nm in _read_shp("coastline"):
        _trace(c, parts, pts, False)
    c.stroke()
    c.set_line_cap(cairo.LINE_CAP_ROUND)
    c.set_line_join(cairo.LINE_JOIN_ROUND)
    for _st, parts, pts, nm in _read_shp("rivers_lake_centerlines"):
        neman = nm.startswith("Neman")
        tset(c, "#2f6f9f" if neman else RIVERC)
        c.set_line_width(8.0 if neman else 2.6)
        _trace(c, parts, pts, False)
        c.stroke()
    if not cold:
        surf.write_to_png(str(WORK / "map_base.png"))
    _MAPSURF[cold] = surf
    return surf


def draw_map(ctx, a=1.0, cold=False):
    s_ = map_surface(cold)
    ctx.save()
    rrect(ctx, MAP_X, MAP_Y, MAP_W, MAP_H, 18)
    ctx.clip()
    ctx.set_source_surface(s_, MAP_X, MAP_Y)
    ctx.paint_with_alpha(a)
    ctx.restore()
    tset(ctx, "#7c8a90", a)
    ctx.set_line_width(3)
    rrect(ctx, MAP_X, MAP_Y, MAP_W, MAP_H, 18)
    ctx.stroke()


class Poly:
    """道の線（点の並び）。弧の長さで 0〜1 の位置や途中の部分を取り出す"""

    def __init__(self, pts):
        self.pts = list(pts)
        self.cum = [0.0]
        for i in range(1, len(self.pts)):
            self.cum.append(self.cum[-1] + math.hypot(self.pts[i][0] - self.pts[i - 1][0], self.pts[i][1] - self.pts[i - 1][1]))
        self.len = self.cum[-1]

    def at_idx(self, f):
        f = max(0.0, min(len(self.pts) - 1.0, f))
        i = min(int(f), len(self.pts) - 2)
        r = f - i
        return (self.pts[i][0] + (self.pts[i + 1][0] - self.pts[i][0]) * r, self.pts[i][1] + (self.pts[i + 1][1] - self.pts[i][1]) * r)

    def u_idx(self, f):
        f = max(0.0, min(len(self.pts) - 1.0, f))
        i = min(int(f), len(self.pts) - 2)
        r = f - i
        return (self.cum[i] + (self.cum[i + 1] - self.cum[i]) * r) / self.len

    def at(self, u):
        d = max(0.0, min(1.0, u)) * self.len
        i = max(1, min(len(self.pts) - 1, next((k for k in range(1, len(self.cum)) if self.cum[k] >= d), len(self.cum) - 1)))
        r = (d - self.cum[i - 1]) / max(1e-9, self.cum[i] - self.cum[i - 1])
        return (self.pts[i - 1][0] + (self.pts[i][0] - self.pts[i - 1][0]) * r, self.pts[i - 1][1] + (self.pts[i][1] - self.pts[i - 1][1]) * r)

    def part(self, u0, u1):
        d0, d1 = max(0.0, u0) * self.len, min(1.0, u1) * self.len
        out = [self.at(u0)]
        out += [p for p, c in zip(self.pts, self.cum) if d0 < c < d1]
        out.append(self.at(u1))
        return out


def _load_troops():
    import csv
    rows = list(csv.DictReader(open(RES / "minard_troops.csv", encoding="utf-8")))
    out = [(float(r["long"]), float(r["lat"])) for r in rows if r["group"] == "1" and r["direction"] == "A"]
    ret = [(float(r["long"]), float(r["lat"])) for r in rows if r["group"] == "1" and r["direction"] == "R"]
    return out, ret


_A, _R = _load_troops()
OUT_P = Poly([mxy(*p) for p in _A])        # 行き（コヴノ→モスクワ）
RET_P = Poly([mxy(*p) for p in _R])        # 帰り（モスクワ→コヴノ）
# 日付 → 道の線の上の位置（点の番号。napoleon_rough.py の STEPS の地点と同じ）
OUT_WP = [(D(1812, 6, 24), 0.0), (D(1812, 6, 28), 2.5), (D(1812, 7, 28), 9.0), (D(1812, 8, 16), 10.0), (D(1812, 9, 1), 12.0), (D(1812, 9, 7), 13.5),
          (D(1812, 9, 9), 14.0), (D(1812, 9, 14), 15.0)]
RET_WP = [(D(1812, 10, 19), 0.0), (D(1812, 10, 24), 3.0), (D(1812, 10, 28), 4.0), (D(1812, 11, 3), 5.0), (D(1812, 11, 6), 6.0), (D(1812, 11, 9), 7.0),
          (D(1812, 11, 19), 8.0), (D(1812, 11, 23), 9.0), (D(1812, 11, 29), 11.0), (D(1812, 12, 3), 13.0), (D(1812, 12, 9), 15.0), (D(1812, 12, 13), 17.5)]


def _o(d):
    return d if isinstance(d, (int, float)) else d.toordinal()


def _wp_idx(wps, d):
    x = _o(d)
    if x <= _o(wps[0][0]):
        return wps[0][1]
    for (da, ia), (db, ib) in zip(wps, wps[1:]):
        if x <= _o(db):
            return ia + (ib - ia) * (x - _o(da)) / max(1, _o(db) - _o(da))
    return wps[-1][1]


def pos_out(d):
    return OUT_P.at_idx(_wp_idx(OUT_WP, d))


def pos_ret(d):
    return RET_P.at_idx(_wp_idx(RET_WP, d))


def u_out(d):
    return OUT_P.u_idx(_wp_idx(OUT_WP, d))


def u_ret(d):
    return RET_P.u_idx(_wp_idx(RET_WP, d))


def route(ctx, poly, u0, u1, col, w=9.0, a=1.0, dash=None):
    if u1 <= u0 + 1e-4 or a <= 0.003:
        return
    pts = poly.part(u0, u1)
    if PARTS is not None:                       # 道の線も部品として記録（札・文字との重なりを数える）
        for (xa, ya), (xb, yb) in zip(pts, pts[1:]):
            n_ = max(1, int(math.hypot(xb - xa, yb - ya) / 14))
            for q in range(n_ + 1):
                xx, yy = xa + (xb - xa) * q / n_, ya + (yb - ya) * q / n_
                _rec(ctx, "route", "道の線", xx - 5, yy - 5, xx + 5, yy + 5, a=a)
    ctx.set_source_rgba(*hexrgb(col, a))
    ctx.set_line_width(w)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_dash(dash or [])
    ctx.move_to(*pts[0])
    for p in pts[1:]:
        ctx.line_to(*p)
    ctx.stroke()
    ctx.set_dash([])


# 町（research/napoleon/minard_cities.csv の位置）。札は日本語。label=(dx, dy, align)
CITY_KEY = {"kowno": "Kowno", "wilna": "Wilna", "witebsk": "Witebsk", "smolensk": "Smolensk", "dorogobouge": "Dorogobouge", "wixma": "Wixma",
            "mojaisk": "Mojaisk", "moscou": "Moscou", "studienska": "Studienska"}
CITY_JP = {"kowno": "コヴノ", "wilna": "ヴィルナ", "witebsk": "ヴィテプスク", "smolensk": "スモレンスク", "dorogobouge": "ドロゴブージ", "wixma": "ヴャジマ",
           "mojaisk": "モジャイスク", "moscou": "モスクワ", "studienska": "ストゥジェンカ"}
CITY_LABEL = {"kowno": (-18, -48, "center"), "wilna": (0, 50, "center"), "witebsk": (0, -48, "center"), "smolensk": (0, -52, "center"),
              "dorogobouge": (0, 52, "center"), "wixma": (0, -48, "center"), "mojaisk": (0, 52, "center"), "moscou": (-20, -52, "right"),
              "studienska": (0, 48, "center")}
CITY_XY = {}


def _load_cities():
    import csv
    for r in csv.DictReader(open(RES / "minard_cities.csv", encoding="utf-8")):
        for k, nm in CITY_KEY.items():
            if r["city"] == nm:
                CITY_XY[k] = mxy(float(r["long"]), float(r["lat"]))


_load_cities()
BORODINO_XY = mxy(35.82, 55.52)


def ring_mark(ctx, x, y, r=13, col=NAVY, a=1.0, fillc="#ffffff"):
    _rec_circle(ctx, "町の印", x, y, r + 3, a)
    if a > 0.003:
        disc(ctx, x, y, r + 3, col, a)
        disc(ctx, x, y, r - 3, fillc, a)


def town(ctx, t, key, t0, label=True, d=0.35, lab=None, text=None):
    """町の印と名前（t0 から出る）。text で名前を言いかえられる"""
    if t < t0 or key not in CITY_XY:
        return
    a = fade(t, t0, d)
    x, y = CITY_XY[key]
    ring_mark(ctx, x, y, a=a)
    if label:
        dx, dy, al = lab or CITY_LABEL[key]
        s_ = text or CITY_JP[key]
        w_ = text_width(s_, 40)
        cx_ = x + dx - (w_ / 2 if al == "center" else (w_ if al == "right" else 0))
        tset(ctx, LANDC, 0.93 * a)                              # 札の地の色の箱（線が字を横切って見えないように）
        rrect(ctx, cx_ - 8, y + dy - 26, w_ + 16, 52, 10)
        ctx.fill()
        tx(ctx, s_, x + dx, y + dy, 40, DARKTXT, align=al, a=a)


def march_pos(d, ret=False):
    return pos_ret(d) if ret else pos_out(d)


def prog(t, k0, f0, k1=None, f1=None, e=True):
    """t が 合図 k0 の f0 割 から k1 の f1 割 まで進む間の 0→1（k1 省略なら k0 の文の終わりまで）"""
    a = Sk(k0, f0)
    b = Sk(k1, f1) if k1 else Ek(k0)
    u = clamp01((t - a) / max(1e-6, b - a))
    return ease(u) if e else u


# ============================================================
# 暦の帯（6月24日〜12月13日の横の帯）
# ============================================================
CAL_X0, CAL_X1 = 150, 1770


def season_segments(d0, d1):
    """帯の色: 行き（夏の色）→モスクワ滞在（うす）→帰りの雪の前（秋の色）→雪のあと（冬の色）"""
    cuts = [(START, MOSCOW, SUMMERC), (MOSCOW, LEAVE, STAYC), (LEAVE, SNOW, AUTUMNC), (SNOW, END_D, WINTERC)]
    out = []
    for a, b, c in cuts:
        a2, b2 = max(_o(a), _o(d0)), min(_o(b), _o(d1))
        if b2 > a2:
            out.append((a2, b2, c))
    return out


def cal(ctx, t, y, d0=START, d1=END_D, x0=CAL_X0, x1=CAL_X1, fill_to=None, mode="season", a=1.0, h=44, marks=(), months=True, dens=None):
    """暦の帯。mode: 'season'＝日付に合わせた色／'plain'＝無地／'dens'＝月ごとの濃さ（dens={月: 0〜1}）。
    fill_to＝そこまで色をつける（日付）。marks=[(日付, 種類, 色)]（種類: 'snow'・'tri'・'dot'）"""
    if a <= 0.003:
        return

    def X(d):
        return x0 + (_o(d) - _o(d0)) / (_o(d1) - _o(d0)) * (x1 - x0)
    tset(ctx, TRACKC, a)
    rrect(ctx, x0, y, x1 - x0, h, 12)
    ctx.fill()
    xf = X(fill_to) if fill_to is not None else x1
    ctx.save()
    rrect(ctx, x0, y, x1 - x0, h, 12)
    ctx.clip()
    ctx.rectangle(x0, y - 2, max(0.0, xf - x0), h + 4)
    ctx.clip()
    if mode == "plain":
        rect(ctx, PLAINC, x0, y, x1, y + h, a)
    elif mode == "dens":
        for m in range(6, 13):
            ma, mb = D(1812, m, 1), D(1812, m + 1, 1) if m < 12 else D(1812, 12, 31)
            a2, b2 = max(_o(ma), _o(d0)), min(_o(mb), _o(d1))
            if b2 > a2:
                v = (dens or {}).get(m, 0.0)
                rect(ctx, lcol("#e8edf1", "#b5522a", v), X(a2), y, X(b2) + 1, y + h, a)
    else:
        for a2, b2, c in season_segments(d0, d1):
            rect(ctx, c, X(a2), y, X(b2) + 1, y + h, a)
    ctx.restore()
    tset(ctx, "#7d8791", a)
    ctx.set_line_width(2.5)
    rrect(ctx, x0, y, x1 - x0, h, 12)
    ctx.stroke()
    if months:                                                  # 月の名前は、出す月だけ（months=(7, 9, 11) など）。既定は出さない（画面の文字を減らす）
        shown = months if isinstance(months, (tuple, list, set)) else range(6, 13)
        for m in range(6, 13):
            dm = D(1812, m, 1)
            if m in shown and _o(d0) < _o(dm) < _o(d1) - 3:
                xm = X(dm)
                line2(ctx, (xm, y + h - 4), (xm, y + h + 14), "#7d8791", 3, a)
                tx(ctx, f"{m}月", xm, y + h + 36, 40, UNITC, a=a)
    for d, kind, col in marks:
        xm = X(d)
        if kind == "snow":
            disc(ctx, xm, y + h / 2, 30, "#ffffff", a)
            disc(ctx, xm, y + h / 2, 25, "#5b97c9", a)
            tset(ctx, "#ffffff", a)
            ctx.set_line_width(3.5)
            ctx.set_line_cap(cairo.LINE_CAP_ROUND)
            for k in range(3):
                an = k * math.pi / 3
                ctx.move_to(xm - 17 * math.cos(an), y + h / 2 - 17 * math.sin(an))
                ctx.line_to(xm + 17 * math.cos(an), y + h / 2 + 17 * math.sin(an))
            ctx.stroke()
            _rec_circle(ctx, "雪の印", xm, y + h / 2, 30, a)
        elif kind == "tri":
            tset(ctx, col, a)
            ctx.move_to(xm - 15, y - 36)
            ctx.line_to(xm + 15, y - 36)
            ctx.line_to(xm, y - 4)
            ctx.close_path()
            ctx.fill()
        elif kind == "dot":
            disc(ctx, xm, y + h / 2, 14, col, a)
            ring(ctx, xm, y + h / 2, 14, "#ffffff", a, 4)
    return X


def cal_x(d, d0=START, d1=END_D, x0=CAL_X0, x1=CAL_X1):
    return x0 + (_o(d) - _o(d0)) / (_o(d1) - _o(d0)) * (x1 - x0)


# ============================================================
# 1万人の印（1印＝100人・100個）
# ============================================================
GR = dict(x0=215, y0=135, px=58, py=75, h=66)      # 10×10 の並び（左上の印の中心・間隔・高さ）


def crowd(ctx, fn, x0=GR["x0"], y0=GR["y0"], px=GR["px"], py=GR["py"], h=GR["h"], cols=10, rows=10, a=1.0, label="1万人の印", rec=True):
    """fn(k) -> (画像名, 濃さ) か None。k = 0〜99（左上から右へ・下へ）。全体の外枠を1つの部品として記録する"""
    if a <= 0.003:
        return
    if rec:
        _rec(ctx, "crowd", label, x0 - px / 2, y0 - py / 2, x0 + (cols - 0.5) * px, y0 + (rows - 0.5) * py, a=a)
    w = h / sold_ratio()
    for k in range(cols * rows):
        r = fn(k)
        if r is None:
            continue
        nm, al = r
        if al * a > 0.003:
            sprite(ctx, nm, x0 + (k % cols) * px, y0 + (k // cols) * py, w, al * a, label=label, rec=False)


def line_crowd(ctx, fn, x0, x1, y, h, n=100, a=1.0, label="1万人の印"):
    """1万人の印を一列に並べる（1印＝100人。重なってよい）"""
    w = h / sold_ratio()
    pitch = (x1 - x0) / (n - 1)
    _rec(ctx, "crowd", label, x0 - w / 2, y - h / 2, x1 + w / 2, y + h / 2, a=a)
    for k in range(n):
        r = fn(k)
        if r is None:
            continue
        nm, al = r
        if al * a > 0.003:
            sprite(ctx, nm, x0 + k * pitch, y, w, al * a, label=label, rec=False)


# ============================================================
# 棒
# ============================================================
def bar(ctx, x, ybase, w, h, col, a=1.0, label="棒"):
    if a <= 0.003 or h <= 0.5:
        return
    _rec(ctx, "bar", label, x - w / 2, ybase - h, x + w / 2, ybase, a=a)
    tset(ctx, col, a)
    rrect(ctx, x - w / 2, ybase - h, w, h, 10)
    ctx.fill()


# ============================================================
# 絵札（コードで描く記号。人の形は描かない）
# ============================================================
def pict(ctx, kind, x, y, s=1.0, col="#2a3a52", a=1.0):
    """記号（サイズ s=1 で約 130px 角）。人・倒れた人・けが・血は描かない"""
    if a <= 0.003:
        return
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(s, s)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    tset(ctx, col, a)
    ctx.set_line_width(9)
    if kind == "flag":                              # 戦い: 旗
        ctx.move_to(-30, 62)
        ctx.line_to(-30, -62)
        ctx.stroke()
        ctx.move_to(-30, -62)
        ctx.line_to(46, -42)
        ctx.line_to(-30, -20)
        ctx.close_path()
        tset(ctx, "#c0392b", a)
        ctx.fill()
    elif kind == "ill":                             # 病気: ばい菌の印（紫の丸・とげ・目）。十字の形は使わない
        tset(ctx, "#7a4a8a", a)
        ctx.set_line_width(9)
        for k in range(8):
            an = k * math.pi / 4
            ctx.move_to(40 * math.cos(an), 40 * math.sin(an))
            ctx.line_to(62 * math.cos(an), 62 * math.sin(an))
            ctx.stroke()
            disc(ctx, 68 * math.cos(an), 68 * math.sin(an), 8, "#7a4a8a", a)
        disc(ctx, 0, 0, 44, "#7a4a8a", a)
        disc(ctx, -15, -8, 9, "#ffffff", a)
        disc(ctx, 15, -8, 9, "#ffffff", a)
        disc(ctx, -15, -8, 4, "#2a2238", a)
        disc(ctx, 15, -8, 4, "#2a2238", a)
        tset(ctx, "#ffffff", a)
        ctx.set_line_width(5)
        ctx.arc(0, 14, 14, 0.2, math.pi - 0.2)
        ctx.stroke()
    elif kind == "stray":                           # はぐれる: 列から離れる点
        for k in range(4):
            disc(ctx, -52 + k * 30, 30, 11, col, a)
        disc(ctx, 52, -32, 14, "#c0392b", a)
        ctx.set_dash([6, 12])
        tset(ctx, "#c0392b", a)
        ctx.set_line_width(5)
        ctx.move_to(20, 30)
        ctx.line_to(48, -24)
        ctx.stroke()
        ctx.set_dash([])
    elif kind == "run":                             # 逃げる: 矢印と速い筋
        arrow2(ctx, (-60, 10), (56, 10), "#c0392b", 14, a, head=32)
        for k, yy in enumerate((-26, -4, 40)):
            line2(ctx, (-70, yy), (-34, yy), col, 6, a * 0.8)
    elif kind == "caught":                          # 捕まる: 柵
        ctx.rectangle(-52, -40, 104, 80)
        ctx.stroke()
        for k in range(-1, 2):
            ctx.move_to(k * 28, -40)
            ctx.line_to(k * 28, 40)
        ctx.stroke()
        disc(ctx, 0, 0, 10, "#c0392b", a)
    elif kind == "town":                            # 町に残る: 家
        tset(ctx, "#8a6a4a", a)
        ctx.rectangle(-44, -8, 88, 62)
        ctx.fill()
        tset(ctx, "#b5522a", a)
        ctx.move_to(-58, -6)
        ctx.line_to(0, -58)
        ctx.line_to(58, -6)
        ctx.close_path()
        ctx.fill()
        rect(ctx, "#f4ece4", -12, 14, 12, 54, a)
    elif kind == "sun":                             # 暑さ: 太陽
        sun_mark(ctx, 0, 0, 38, a)
    elif kind == "food":                            # 食べ物の不足: 空の皿
        tset(ctx, "#8a6a4a", a)
        ctx.arc(0, -4, 56, 0, math.pi)
        ctx.close_path()
        ctx.fill()
        tset(ctx, "#cdb892", a)
        ctx.save()
        ctx.translate(0, -4)
        ctx.scale(1.0, 0.28)
        ctx.arc(0, 0, 56, 0, 2 * math.pi)
        ctx.fill()
        ctx.restore()
        tset(ctx, "#c0392b", a)
        ctx.set_line_width(10)
        ctx.move_to(-34, -52)
        ctx.line_to(34, -14)
        ctx.move_to(34, -52)
        ctx.line_to(-34, -14)
        ctx.stroke()
    elif kind == "water":                           # 汚れた水: にごったしずく
        tset(ctx, "#8a7a4a", a)
        ctx.move_to(0, -62)
        ctx.curve_to(52, 6, 44, 56, 0, 56)
        ctx.curve_to(-44, 56, -52, 6, 0, -62)
        ctx.fill()
        tset(ctx, "#ffffff", a * 0.5)
        ctx.arc(-14, 20, 10, 0, 2 * math.pi)
        ctx.fill()
    elif kind == "snow":                            # 寒さ・雪: 雪の結晶
        tset(ctx, "#5b97c9", a)
        ctx.set_line_width(10)
        for k in range(3):
            an = k * math.pi / 3
            ctx.move_to(-56 * math.cos(an), -56 * math.sin(an))
            ctx.line_to(56 * math.cos(an), 56 * math.sin(an))
        ctx.stroke()
        for k in range(6):
            an = k * math.pi / 3
            bx, by = 38 * math.cos(an), 38 * math.sin(an)
            ctx.move_to(bx, by)
            ctx.line_to(bx + 14 * math.cos(an + 2.2), by + 14 * math.sin(an + 2.2))
            ctx.move_to(bx, by)
            ctx.line_to(bx + 14 * math.cos(an - 2.2), by + 14 * math.sin(an - 2.2))
        ctx.stroke()
    elif kind == "chase":                           # 追ってくる軍: 赤い矢印が青い印を追う
        disc(ctx, 28, 0, 16, NAVY, a)
        disc(ctx, 56, 0, 16, NAVY, a)
        arrow2(ctx, (-66, 0), (-6, 0), "#c0392b", 16, a, head=34)
    elif kind == "river":                           # 川を渡る所: 波線
        tset(ctx, "#2f6f9f", a)
        ctx.set_line_width(13)
        for yy in (-30, 4, 38):
            ctx.move_to(-62, yy)
            ctx.curve_to(-36, yy - 26, -14, yy + 26, 10, yy)
            ctx.curve_to(26, yy - 14, 44, yy + 10, 62, yy - 4)
            ctx.stroke()
    elif kind == "fire":                            # モスクワの火事: 火の印
        ctx.move_to(0, -60)
        ctx.curve_to(46, -20, 54, 22, 0, 54)
        ctx.curve_to(-54, 22, -46, -20, 0, -60)
        tset(ctx, "#e8742a", a)
        ctx.fill()
        ctx.move_to(0, -18)
        ctx.curve_to(24, 4, 24, 30, 0, 44)
        ctx.curve_to(-24, 30, -24, 4, 0, -18)
        tset(ctx, "#ffd25a", a)
        ctx.fill()
    elif kind == "cossack":                         # コサック・農民の襲撃（人は描かない）: 旗の札
        ctx.move_to(-40, 56)
        ctx.line_to(-40, -56)
        ctx.stroke()
        ctx.move_to(-40, -56)
        ctx.line_to(48, -36)
        ctx.line_to(-40, -14)
        ctx.close_path()
        tset(ctx, "#7a4a2a", a)
        ctx.fill()
    ctx.restore()


def pict_card(ctx, kind, label, cx, cy, w=400, h=300, a=1.0, col="#2a3a52", lsize=56, border=None):
    """絵札: 白い板の上に記号と名前"""
    if a <= 0.003:
        return
    tset(ctx, "#fffaf2", a)
    rrect(ctx, cx - w / 2, cy - h / 2, w, h, 22)
    ctx.fill()
    tset(ctx, border or "#b7a98f", a)
    ctx.set_line_width(5)
    rrect(ctx, cx - w / 2 + 2, cy - h / 2 + 2, w - 4, h - 4, 21)
    ctx.stroke()
    pict(ctx, kind, cx, cy - h * 0.15, 1.0, col, a)
    tx(ctx, label, cx, cy + h * 0.33, lsize, DARKTXT, a=a)
    _rec(ctx, "panel", label, cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2, a=a)


# ============================================================
# 一人称の道（作り物の絵ではなく、遠近の道だけ。人は描かない・数字なし）
# ============================================================
def road_view(ctx, t, evening=True, west=False):
    """目線の高さの道。evening＝西日・west＝向きを左右反転（西へ向かう道）。歩きの揺れで地平線がゆれる"""
    bob = 5 * math.sin(t * 3.0)
    hy = 470 + bob
    if evening:
        ctx.set_source(lin(0, 0, 0, hy, [(0, "#3d4a7a", 1), (0.55, "#8a7aa0", 1), (1, "#f0c4b4", 1)]))
    else:
        ctx.set_source(lin(0, 0, 0, hy, [(0, "#6f8396", 1), (0.6, "#aebcc8", 1), (1, "#d8dfe2", 1)]))
    ctx.rectangle(0, 0, W_, hy)
    ctx.fill()
    # （東へ進む道なので、正面に夕日は置かない。背中から夕日が当たる東の空: 上が藍・地平線が薄い桃色）
    ctx.set_source(lin(0, hy, 0, H_, [(0, "#6b6a3e" if evening else "#7a7e66", 1), (1, "#3f4a2a" if evening else "#4d5a3e", 1)]))
    ctx.rectangle(0, hy, W_, H_ - hy)
    ctx.fill()
    tset(ctx, "#4a4a3a" if evening else "#5a5e54")                       # 遠い木々
    rnd = random.Random(5)
    for i in range(30):
        x = i * 68 + rnd.uniform(-20, 20)
        hh = rnd.uniform(30, 70)
        ctx.move_to(x - 24, hy + 2)
        ctx.line_to(x, hy - hh)
        ctx.line_to(x + 24, hy + 2)
        ctx.close_path()
        ctx.fill()
    tset(ctx, "#a78f6a" if evening else "#9d9a8c")                        # 道
    ctx.move_to(960 - 14, hy)
    ctx.line_to(960 + 14, hy)
    ctx.line_to(1500, H_)
    ctx.line_to(420, H_)
    ctx.close_path()
    ctx.fill()
    tset(ctx, "#8b7550" if evening else "#85826f", 0.8)                   # わだち
    ctx.set_line_width(6)
    for off in (-0.18, 0.18):
        ctx.move_to(960 + off * 40, hy)
        ctx.line_to(960 + off * 1400, H_)
        ctx.stroke()
    rnd = random.Random(11)
    for i in range(60):                                                   # 道ばたの草
        u = rnd.uniform(0.05, 1.0)
        side = -1 if i % 2 else 1
        x = 960 + side * (20 + (560 + rnd.uniform(0, 380)) * u ** 1.4)
        y = hy + (H_ - hy) * u ** 1.4
        tset(ctx, "#56602f" if evening else "#8a8358")
        ctx.arc(x, y, 3 + 14 * u, 0, 2 * math.pi)
        ctx.fill()
    for k in range(0):                                                    # 土ぼこり（道の中央の点に見えるので描かない）
        u = (t * 0.11 + k / 7.0) % 1.0
        y = hy + (H_ - hy) * u ** 1.6
        x = 960 + (k - 3) * 55 * u ** 1.6
        tset(ctx, "#fff0cf" if evening else "#e8eef0", 0.35 * (1 - u))
        ctx.arc(x, y, 6 + 26 * u, 0, 2 * math.pi)
        ctx.fill()
    return hy


def road_dots(ctx, t, hy, n=5, col="#2a2f45"):
    """道の先を歩く仲間の「点の印」（大きさをそろえた紺の丸だけ）"""
    for k in range(n):
        u = 0.12 + 0.05 * k
        y = hy + (H_ - hy) * u ** 1.6 + 4 * math.sin(t * 3.0 + k)
        disc(ctx, 960 + (-1) ** k * 26 * (k + 1), y, 9, col)


# ============================================================
# 温度計（図の気温。レオミュール度を今の目盛りに直した値）
# ============================================================
def thermometer(ctx, x, y0, y1, a=1.0, temp=None, tmin=-40, tmax=0):
    """縦の温度計。temp（℃）まで赤い液が下がる。目盛りは 0・−10・−20・−30・−40（40px）"""
    if a <= 0.003:
        return
    top, bot = y0 + 30, y1 - 70

    def Y(v):
        return top + (tmax - v) / (tmax - tmin) * (bot - top)
    tset(ctx, "#ffffff", a)
    rrect(ctx, x - 34, y0, 68, (y1 - y0) - 20, 34)
    ctx.fill()
    tset(ctx, "#8b8472", a)
    ctx.set_line_width(5)
    rrect(ctx, x - 34, y0, 68, (y1 - y0) - 20, 34)
    ctx.stroke()
    disc(ctx, x, y1 - 36, 50, "#ffffff", a)
    for v in range(0, -41, -10):
        line2(ctx, (x + 40, Y(v)), (x + 76, Y(v)), "#6f7a84", 4, a)
        tx(ctx, f"{v}", x + 92, Y(v), 40, UNITC, align="left", a=a)
    # 液
    lv = Y(temp) if temp is not None else bot
    tset(ctx, "#c0392b", a)
    ctx.rectangle(x - 11, lv, 22, (y1 - 36) - lv)
    ctx.fill()
    disc(ctx, x, y1 - 36, 38, "#c0392b", a)
    tset(ctx, "#8b8472", a)
    ctx.set_line_width(5)
    ctx.arc(x, y1 - 36, 50, 0, 2 * math.pi)
    ctx.stroke()
    _rec(ctx, "bar", "温度計", x - 34, y0, x + 34, y1 + 14, a=a)
    return Y


# ============================================================
# 予想の札（三択）
# ============================================================
def pred_cards(ctx, t, t0, t1, labels, xs, y, size=72, hl=None, hl_t=None, bg="#2d3f7a"):
    for k, s_ in enumerate(labels):
        card(ctx, t, t0 + 0.14 * k, t1, [(s_, size, WHITE)], xs[k], y, pad=(34, 14), bg=bg, border=YEL)
    if hl is not None and hl_t is not None and t >= hl_t:
        w_, h_ = pw([(labels[hl], size, WHITE)], pad=(34, 14))
        ring_box(ctx, xs[hl] - w_ / 2 - 12, y - h_ / 2 - 12, xs[hl] + w_ / 2 + 12, y + h_ / 2 + 12, a=fade(t, hl_t, 0.3))


# ============================================================
# 場面の部品（札の位置・分母・三択・兵の列など）
# ============================================================
RC_X = 1570                # 右の列（地図の右・幅 約410px）の中心
BAND_Y = 716               # 地図の下の暦の帯


def mapstage(ctx, t, snow=False):
    card_scene(ctx, t, snow=snow)
    draw_map(ctx)


def panel_w(ctx, rows, x, y, w, h, a=1.0, **kw):
    """幅 w・高さ h に合わせた札（2枚を同じ大きさにしたいとき）"""
    gap = kw.get("gap", 1.22)
    mw = max(text_width(s_, sz) for s_, sz, _c in rows)
    th = sum(sz * gap for _s, sz, _c in rows) - rows[-1][1] * (gap - 1.0)
    pad = (max(8.0, (w - mw) / 2), max(6.0, (h - th) / 2))
    return panel(ctx, rows, x, y, a=a, pad=pad, **kw)


def Cw(ctx, t, key, f, rows, x, y, w, h, t1=None, lead=0.0, **kw):
    t0 = Sk(key, f) + lead
    if t < t0:
        return
    a = fade(t, t0, 0.3) * (1.0 if t1 is None else out_fade(t, t1, 0.3))
    if a > 0.003:
        panel_w(ctx, rows, x, y, w, h, a=a, **kw)


def scene_t0(name):
    return SC_START[name] + SC_DELAY


def Sc(name, f=0.0):
    return SC_START[name] + SC_DELAY + SC_IN + f


def ten_row(ctx, t, y, t0, a=1.0, x0=400, x1=1520, h=150, n=10, nine=9):
    """10個の印（9個に色・1個は灰色）"""
    w = h / sold_ratio()
    pitch = (x1 - x0) / (n - 1)
    _rec(ctx, "crowd", "10個の印", x0 - w / 2, y - h, x1 + w / 2, y, a=a)
    for k in range(n):
        al = fade(t, t0 + 0.12 * k, 0.3) * a
        if al > 0.003:
            sprite(ctx, "soldier" if k < nine else "gray", x0 + k * pitch, y, w, al if k < nine else al * 0.55, anchor="b", rec=False)


def q3(ctx, t, q_rows, labels, xs, tq, tp, hl=None, thl=None, y_q=400, y_p=770, qsz=0):
    """大きな問い（90px）と三択の札"""
    card(ctx, t, tq, None, q_rows, 960, y_q, pad=(50, 22), border=YEL)
    pred_cards(ctx, t, tp, None, labels, xs, y_p, size=72, hl=hl, hl_t=thl)


# ------------------------------------------------------------
# 冒頭の「国境の川を渡る隊列」
# ------------------------------------------------------------
def cross_bg(ctx, t):
    ctx.set_source(lin(0, 0, 0, 640, [(0, "#4c6a8c", 1), (1, "#e8cfa8", 1)]))
    ctx.rectangle(0, 0, W_, 640)
    ctx.fill()
    tset(ctx, "#7d8f8a")                               # 遠い丘
    ctx.move_to(0, 600)
    for i in range(0, 21):
        ctx.line_to(i * 100, 560 + 26 * math.sin(i * 1.3) + 14 * math.sin(i * 0.5))
    ctx.line_to(W_, 640)
    ctx.line_to(0, 640)
    ctx.close_path()
    ctx.fill()
    ctx.set_source(lin(0, 600, 0, H_, [(0, "#6d7c48", 1), (1, "#3d4a2a", 1)]))     # 地面
    ctx.rectangle(0, 600, W_, H_ - 600)
    ctx.fill()
    tset(ctx, "#4f86b0")                                # 川（奥へ細くなる）
    ctx.move_to(930, 600)
    ctx.line_to(990, 600)
    ctx.line_to(1330, H_)
    ctx.line_to(590, H_)
    ctx.close_path()
    ctx.fill()
    tset(ctx, "#ffffff", 0.28)
    ctx.set_line_width(4)
    for k in range(6):
        y = 640 + k * 70 + 12 * math.sin(t * 1.6 + k)
        u = (y - 600) / (H_ - 600)
        xa, xb = 960 - 30 - 340 * u, 960 + 30 + 370 * u
        ctx.move_to(xa + 30, y)
        ctx.curve_to(xa + (xb - xa) * 0.3, y - 8, xa + (xb - xa) * 0.6, y + 8, xb - 30, y)
        ctx.stroke()
    tset(ctx, "#8b6a45")                                # 舟橋
    ctx.rectangle(430, 868, 1060, 36)
    ctx.fill()
    tset(ctx, "#6d5232")
    for x in range(430, 1490, 46):
        ctx.rectangle(x, 868, 4, 36)
        ctx.fill()


XING_N, XING_PITCH, XING_V = 9, 250, 78.0


def xing_x(i, t):
    return (i * XING_PITCH + XING_V * t) % (XING_N * XING_PITCH) - 120


def crossing(ctx, t, you=None, ring_a=0.0):
    for i in range(XING_N):
        x = xing_x(i, t)
        soldier(ctx, x, 900 + 3 * math.sin(t * 4 + i), 230, 1.0, "soldier", "兵")
    if you is not None and ring_a > 0.003:
        x = xing_x(you, t)
        ring(ctx, x, 785, 112, REDC, ring_a, 10)


def you_index(t_ref):
    return min(range(XING_N), key=lambda i: abs(xing_x(i, t_ref) - 760))


def sc_open(ctx, t):
    cross_bg(ctx, t)
    crossing(ctx, t)
    panel(ctx, [(Q1, 96, WHITE), (Q2, 120, YEL)], 960, 215, a=1.0, pad=(54, 24), border=YEL)
    a = fade(t, 0.3, 0.5)
    minard(ctx, "left_422000", (1480, 70, 1800, 560), a=a, label="ミナールの図（左端）")
    minard_credit(ctx, 1800, 604, a=a, plate=True)


Q1, Q2 = "兵を減らしたのは、", "本当に冬？"


def sc_c0_you(ctx, t):
    cross_bg(ctx, t)
    i = you_index(Sk("c0_you", 0.4))
    crossing(ctx, t, i, fade(t, Sk("c0_you", 0.45), 0.3))
    Cd(ctx, t, "c0_you", 0.45, R("あなた", sz=84, col=YEL), 960, 250, pad=(54, 20), border=YEL)


def sc_c0_lost(ctx, t):
    cross_bg(ctx, t)
    crossing(ctx, t)
    t2 = Sk("c0_q2", 0.0)
    if t < t2 - 0.2:
        Cd(ctx, t, "c0_lost", 0.35, R("冬に負けた？", sz=110, col=WHITE), 960, 260, t1=t2 - 0.3, pad=(60, 24), border=YEL)
    else:
        bump = 8 * math.sin(clamp01((t - t2 - 1.0) / 0.5) * math.pi)
        panel(ctx, [("冬", 170, WHITE)], 740 + bump, 280, a=fade(t, t2 + 0.1, 0.3), pad=(70, 22), border=YEL)
        panel(ctx, [("？", 170, YEL)], 1180 - bump, 280, a=fade(t, t2 + 0.4, 0.3), pad=(70, 22), border=YEL)


def _routes(ctx, a=1.0):
    route(ctx, OUT_P, 0.0, 1.0, ORANGE, 10, a)
    route(ctx, RET_P, 0.0, 1.0, NAVY, 10, a)


def stop_soldiers(ctx, t, t0, t1, n=9, seed=4, ret=False):
    """小さな兵の印が道の上で、ばらばらの位置で止まる（数字は出さない）"""
    rnd = random.Random(seed)
    for k in range(n):
        us = rnd.uniform(0.08, 0.98)
        ts = t0 + (t1 - t0) * (0.15 + 0.8 * k / max(1, n - 1))
        u = us * ease(clamp01((t - t0 - 0.2 * k) / max(0.5, ts - t0 - 0.2 * k)))
        xy = OUT_P.at(u)
        done = t >= ts
        soldier(ctx, xy[0], xy[1] + 4, 80, 1.0 if not done else 0.9, "gray" if done else "soldier", "兵の印")


def sc_c0_each(ctx, t):
    card_scene(ctx, t)
    with MZ(ctx):
        draw_map(ctx)
        _routes(ctx)
        town(ctx, t, "moscou", Sk("c0_each", 0.0), lab=(0, -64, "center"))
        stop_soldiers(ctx, t, Sk("c0_each", 0.05), Ek("c0_each") - 0.2)
    Cd(ctx, t, "c0_each", 0.1, R("行き →", sz=56, col=WHITE), 640, 845, bg=ORANGE_D, pad=(30, 10))
    Cd(ctx, t, "c0_each", 0.3, R("← 帰り", sz=56, col=WHITE), 1120, 845, bg=NAVY, pad=(30, 10))



def sc_c0_shrink(ctx, t):
    card_scene(ctx, t)
    u = ease(clamp01((t - Sk("c0_shrink", 0.2)) / 1.6))
    px, py, h = lerp(84, GR["px"], u), lerp(82, GR["py"], u), lerp(76, GR["h"], u)
    crowd(ctx, lambda k: ("soldier", 1.0), x0=GR["x0"], y0=lerp(110, GR["y0"], u), px=px, py=py, h=h, a=fade(t, Sc("c0_shrink") - 0.3, 0.4))
    Cd(ctx, t, "c0_shrink", 0.4, [("1万人に縮める", 72, YEL)], 1420, 470, pad=(36, 20), border=YEL)


# ------------------------------------------------------------
# 1 数え方
# ------------------------------------------------------------
def sc_c1_a(ctx, t):
    card_scene(ctx, t)


def sc_c1_minard(ctx, t):
    card_scene(ctx, t)
    t0 = scene_t0("c1_minard")
    box = minard(ctx, "left_422000", (170, 90, 660, 880), a=fade(t, t0 - 0.1, 0.4))
    minard_credit(ctx, 1790, 868)
    Cd(ctx, t, "c1_minard", 0.1, [("1869年", 80, YEL), ("ミナールの図", 60, WHITE)], 1300, 170, pad=(50, 20), border=YEL)
    ta = Sk("c1_band", 0.2)
    if t >= ta:
        arrow2(ctx, (930, 720), (box[2] - 60, 600), REDC, 12, fade(t, ta, 0.3), head=30)
        Cd(ctx, t, "c1_band", 0.2, R("帯の太さ＝兵の数", sz=52), 1330, 790, pad=(36, 16))


def sc_c1_422(ctx, t):
    card_scene(ctx, t)
    t0 = scene_t0("c1_422")
    box = minard(ctx, "left_422000", (170, 90, 660, 880), a=fade(t, t0 - 0.1, 0.4))
    minard_credit(ctx, 1790, 868)
    ta0 = Sk("c1_422", 0.05)
    line2(ctx, (box[0] + 0.72 * (box[2] - box[0]) + 20, box[1] + 0.26 * (box[3] - box[1])), (900, 340), REDC, 6, fade(t, ta0, 0.3))
    Cd(ctx, t, "c1_422", 0.05, [("川を渡った兵", 44, WHITE), ("422,000", 84, YEL)], 1130, 350, pad=(40, 14), border=YEL)
    Cd(ctx, t, "c1_422", 0.55, [("本隊 34万人", 56, WHITE)], 1330, 560, pad=(44, 18), border=YEL)


def sc_c1_ten(ctx, t):
    card_scene(ctx, t)
    t0 = Sk("c1_ten", 0.05)
    crowd(ctx, lambda k: ("soldier", fade(t, t0 + 0.012 * k, 0.3)), a=1.0)
    ty = Sk("c1_ten", 0.6)
    if t >= ty:
        gx, gy = GR["x0"] + (37 % 10) * GR["px"], GR["y0"] + (37 // 10) * GR["py"]
        ring(ctx, gx, gy, 46, REDC, fade(t, ty, 0.3), 8)
    Cd(ctx, t, "c1_ten", 0.2, [("1万人", 130, YEL), ("/本隊", 52, WHITE)], 1330, 380, pad=(56, 20), border=YEL)
    Cd(ctx, t, "c1_ten", 0.6, R("1印＝100人", sz=52), 1330, 600, pad=(36, 14))


SIX = [("flag", "戦い"), ("ill", "病気"), ("stray", "はぐれる"), ("run", "逃げる"), ("caught", "捕まる"), ("town", "町に残る")]
SIX_XY = [(410, 300), (960, 300), (1510, 300), (410, 640), (960, 640), (1510, 640)]


def sc_c1_six(ctx, t):
    card_scene(ctx, t)
    ts = [Sk("c1_six", f) for f in (0.0, 0.12, 0.25, 0.4, 0.55, 0.72)]
    tj = Sk("c1_sum", 0.25)
    for (kind, lab), (x, y), t0 in zip(SIX, SIX_XY, ts):
        a = fade(t, t0, 0.3) * (1 - clamp01((t - tj) / 0.4))
        pict_card(ctx, kind, lab, x, y, 400, 300, a)
    card(ctx, t, tj + 0.45, None, [("隊列からいなくなる", 92, YEL)], 960, 470, pad=(60, 30), border=YEL)   # 6つの札が消えてから出す（同じ画面に重ねない）


def kuji_box(ctx, x, y, w, a=1.0, t=0.0, wob=0.0):
    """くじの箱（コードの図形。人ではない）。上の穴からくじの棒が出ている"""
    if a <= 0.003:
        return
    h = w * 0.78
    _rec(ctx, "bar", "くじの箱", x - w / 2, y - h / 2, x + w / 2, y + h / 2, a=a)
    ctx.save()
    ctx.translate(x, y + wob)
    tset(ctx, "#6d4a2a", a)
    rrect(ctx, -w / 2, -h / 2 + 24, w, h - 24, 18)
    ctx.fill()
    tset(ctx, "#8a6238", a)
    rrect(ctx, -w / 2 - 8, -h / 2, w + 16, 40, 12)
    ctx.fill()
    tset(ctx, "#1a1208", a)
    ctx.save()
    ctx.translate(0, -h / 2 + 20)
    ctx.scale(1.0, 0.45)
    ctx.arc(0, 0, w * 0.17, 0, 2 * math.pi)
    ctx.fill()
    ctx.restore()
    for k, (dx, ang, hh) in enumerate(((-26, -0.12, 60), (0, 0.05, 86), (28, 0.14, 64))):
        tset(ctx, "#f4ece4", a)
        ctx.save()
        ctx.translate(dx, -h / 2 + 22)
        ctx.rotate(ang)
        ctx.rectangle(-8, -hh, 16, hh)
        ctx.fill()
        tset(ctx, "#c0392b", a)
        ctx.rectangle(-8, -hh, 16, 14)
        ctx.fill()
        ctx.restore()
    ctx.restore()


def sc_c1_kuji(ctx, t):
    card_scene(ctx, t)
    t1 = Sk("c1_out", 0.2)
    rnd = random.Random(7)
    out_set = {k for k in range(100) if rnd.random() < 0.30}

    def fn(k):
        if k in out_set and t >= t1 + 0.02 * (k % 12):
            return ("gray", 0.5)
        return ("soldier", 1.0)
    crowd(ctx, fn)
    kuji_box(ctx, 1330, 470, 340, wob=3 * math.sin(t * 3.0))
    card(ctx, t, Sk("c1_kuji", 0.3), Sk("c1_out", 0.05), R("町から町へ くじ", sz=56), 1330, 190, pad=(36, 16))
    card(ctx, t, Sk("c1_out", 0.15), Sk("c1_out", 0.5), [("外れ → いなくなる", 56, WHITE)], 1330, 190, pad=(36, 16))
    card(ctx, t, Sk("c1_out", 0.58), None, [("外れる割合は", 44, WHITE), ("図の人数の減り方", 56, YEL)], 1330, 190, pad=(36, 14), border=YEL)


def sc_c1_snow(ctx, t):
    card_scene(ctx, t)
    cal(ctx, t, 700, START, SNOW, h=56, marks=[(SNOW, "snow", None)])
    pict(ctx, "snow", 960, 330, 1.7)
    Cd(ctx, t, "c1_snow", 0.3, [("雪が降り始めた日", 48, WHITE), ("11月6日", 100, YEL)], 1500, 360, pad=(50, 20), border=YEL)


def sc_c1_count(ctx, t):
    card_scene(ctx, t)
    crowd(ctx, lambda k: ("soldier", 1.0))
    ta = Sk("c1_count", 0.2)
    for x0, lab in ((1100, "雪の前"), (1480, "雪のあと")):
        a = fade(t, ta, 0.4)
        if a > 0.003:
            tset(ctx, "#7d8791", a)
            ctx.set_line_width(6)
            ctx.set_dash([18, 12])
            rrect(ctx, x0 - 170, 220, 340, 520, 24)
            ctx.stroke()
            ctx.set_dash([])
    Cd(ctx, t, "c1_count", 0.2, R("雪の前", sz=72, col=WHITE), 1100, 160, pad=(36, 12), border=YEL)
    Cd(ctx, t, "c1_count", 0.35, R("雪のあと", sz=72, col=WHITE), 1480, 160, pad=(36, 12), border=YEL)
    tb = Sk("c1_count", 0.55)
    if t >= tb:
        arrow2(ctx, (820, 480), (920, 480), REDC, 12, fade(t, tb, 0.3), head=30)


# ------------------------------------------------------------
# 2 主の問い
# ------------------------------------------------------------
def sc_c2_a(ctx, t):
    mapstage(ctx, t)
    route(ctx, OUT_P, 0.0, 1.0, ORANGE, 10, 0.55)


Q_MAIN = [("いなくなった10人のうち、", 90, WHITE), ("雪が降る前は何人？", 96, YEL)]
PRED_MAIN = ("約3人", "約6人", "約9人")
PRED_X = (480, 960, 1440)


def sc_c2_q(ctx, t):
    card_scene(ctx, t)
    card(ctx, t, Sk("c2_q", 0.05), None, Q_MAIN, 960, 400, pad=(56, 24), border=YEL)
    t10 = Sk("c2_q", 0.45)          # 11/23 声を長くした分、問いの途中で「いなくなった10人」の印を出す（数字は出さない）
    for k in range(10):
        a = fade(t, t10 + k * 0.08, 0.3)
        if a > 0:
            soldier(ctx, 645 + k * 70, 690, 95, a=a * 0.55)
    pred_cards(ctx, t, Sk("c2_pick", 0.1), None, PRED_MAIN, PRED_X, 780, size=72)


def dots_stream(ctx, t, n=100, speed=0.075, col="#d9622b", umax=1.0):
    for k in range(n):
        u = ((t * speed + k / n * 1.0 + 0.37 * ((k * 7) % 5) / 5.0 / n) % 1.0) * umax
        x, y = OUT_P.at(u)
        a = 1.0 if 0.03 < u < 0.97 else 0.0
        disc(ctx, x + ((k * 13) % 7 - 3) * 2.2, y + ((k * 17) % 9 - 4) * 2.4, 7, col, a)


def sc_c2_dots(ctx, t):
    mapstage(ctx, t)
    route(ctx, OUT_P, 0.0, 1.0, "#e9b497", 8)
    dots_stream(ctx, t)
    cal(ctx, t, BAND_Y, START, SNOW, marks=[(SNOW, "snow", None)])
    Cd(ctx, t, "c2_dots", 0.2, R("1印＝100人", sz=48), RC_X, 480, pad=(30, 12))


def sc_c2_ans(ctx, t):
    card_scene(ctx, t)
    card(ctx, t, scene_t0("c2_ans"), None, Q_MAIN, 960, 400, pad=(56, 24), border=YEL)
    pred_cards(ctx, t, scene_t0("c2_ans"), None, PRED_MAIN, PRED_X, 780, size=72, hl=2, hl_t=Sk("c2_ans", 0.45))


def sc_c2_8863(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c2_8863", 0.35, [("雪の前にいなくなった人", 44, WHITE), ("8,863人", 120, YEL), ("/1万人", 44, WHITE)], 960, 230, pad=(60, 18), border=YEL)
    ten_row(ctx, t, 760, Sk("c2_8863", 0.6))


def sc_c2_scatter(ctx, t):
    card_scene(ctx, t)
    cal(ctx, t, 640, START, SNOW, h=64, marks=[(SNOW, "snow", None)])
    rnd = random.Random(9)
    k_ = 0
    for k in range(100):
        d = ICON_DATE[k]
        if d is None or d >= SNOW:
            continue
        x = cal_x(d, START, SNOW)
        yy = 600 - 18 - rnd.uniform(0, 320)
        t0 = Sk("c2_scatter", 0.05) + 0.02 * k_
        disc(ctx, x, yy, 11, NAVY, fade(t, t0, 0.25))
        k_ += 1
    Cd(ctx, t, "c2_scatter", 0.3, R("いなくなる日は 1人ずつちがう", sz=58), 960, 120, pad=(40, 16), border=YEL)


def _sortstrip(ctx, t, t0, with_icons=True):
    """日の早い順に並べた帯（上の色の帯＝いなくなった日・下の印の列。1印＝200人・重ならない間隔）"""
    x0, x1 = 215, 1705
    n = 50
    pitch = (x1 - x0) / (n - 1)
    a = fade(t, t0, 0.4)
    tx(ctx, "早い", x0, 330, 44, UNITC, a=a)
    tx(ctx, "おそい", x1, 330, 44, UNITC, a=a)
    for k in range(100):
        d = ICON_DATE[k]
        col = SUMMERC if d is None else (SUMMERC if d <= MOSCOW else (STAYC if d < LEAVE else (AUTUMNC if d < SNOW else WINTERC)))
        tset(ctx, col, a)
        ctx.rectangle(x0 - pitch / 2 + k * (x1 - x0 + pitch) / 100, 370, (x1 - x0 + pitch) / 100 + 0.8, 56)
        ctx.fill()
    if with_icons:
        line_crowd(ctx, lambda k: ("soldier", 1.0), x0, x1, 650, 58, n=n, a=a)
        return x0, x1


def sc_c2_rank(ctx, t):
    card_scene(ctx, t)
    _sortstrip(ctx, t, scene_t0("c2_rank") - 0.2)
    Cd(ctx, t, "c2_rank", 0.2, R("いなくなった日が早い順", sz=60), 960, 150, pad=(44, 16), border=YEL)


def sc_c2_med(ctx, t):
    card_scene(ctx, t)
    x0, x1 = _sortstrip(ctx, t, scene_t0("c2_med") - 0.2)
    xm = (x0 + x1) / 2
    ta = Sk("c2_med", 0.3)
    if t >= ta:
        a = fade(t, ta, 0.3)
        tset(ctx, REDC, a)
        ctx.move_to(xm - 22, 450)
        ctx.line_to(xm + 22, 450)
        ctx.line_to(xm, 490)
        ctx.close_path()
        ctx.fill()
        ring(ctx, xm, 650, 50, REDC, a, 9)
    Cd(ctx, t, "c2_med", 0.4, [("中央値", 52, WHITE), ("真ん中の人の日", 56, YEL)], 960, 832, pad=(40, 12), border=YEL)


def _bandmark(ctx, t, d_mark, d1=SNOW, extra=()):
    cal(ctx, t, BAND_Y, START, d1, marks=[(d_mark, "tri", REDC)] + list(extra))


def sc_c2_early(ctx, t):
    mapstage(ctx, t)
    route(ctx, OUT_P, 0.0, u_out(D(1812, 6, 28)), ORANGE, 10)
    town(ctx, t, "wilna", Sk("c2_early", 0.15), lab=(0, 52, "center"))
    town(ctx, t, "kowno", Sk("c2_early", 0.0), lab=(0, -60, "center"))
    x, y = pos_out(D(1812, 6, 28))
    soldier(ctx, x, y - 20, 56, fade(t, Sk("c2_early", 0.3), 0.3), "gray", "いなくなった兵")
    _bandmark(ctx, t, D(1812, 6, 28), SNOW, [(SNOW, "snow", None)])
    Cd(ctx, t, "c2_early", 0.3, [("いちばん早い兵は", 44, WHITE), ("4日後", 110, YEL)], RC_X, 250, pad=(40, 16), border=YEL)


def sc_c2_median(ctx, t):
    mapstage(ctx, t)
    d36 = START + dt.timedelta(days=36)
    route(ctx, OUT_P, 0.0, u_out(d36), ORANGE, 10)
    town(ctx, t, "wilna", scene_t0("c2_median"), lab=(0, 52, "center"))
    town(ctx, t, "witebsk", Sk("c2_wit", 0.0), lab=(0, 52, "center"))
    x, y = pos_out(d36)
    soldier(ctx, x, y - 20, 56, fade(t, Sk("c2_median", 0.5), 0.3), "gray", "いなくなった兵")
    _bandmark(ctx, t, d36, SNOW, [(SNOW, "snow", None)])
    Cd(ctx, t, "c2_median", 0.5, [("中央値の兵は", 52, WHITE), ("36日後", 110, YEL)], RC_X, 250, pad=(40, 16), border=YEL)


def sc_c2_before(ctx, t):
    card_scene(ctx, t)
    d36 = START + dt.timedelta(days=36)
    cal(ctx, t, 600, START, SNOW, h=64, marks=[(d36, "tri", REDC), (SNOW, "snow", None)])
    xa, xb = cal_x(d36, START, SNOW), cal_x(SNOW, START, SNOW)
    tb = Sk("c2_before", 0.25)
    if t >= tb:
        a = fade(t, tb, 0.3)
        arrow2(ctx, (xa + 20, 480), (lerp(xa + 20, xb - 40, ease(clamp01((t - tb) / 1.2))), 480), REDC, 10, a, head=28)
    Cd(ctx, t, "c2_before", 0.2, [("中央値の日は、", 52, WHITE), ("雪が降る日より", 60, WHITE), ("ずっと前", 100, YEL)], 960, 250, pad=(50, 18), border=YEL)


def sc_c2_not(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c2_not", 0.2, R("冬ではない", sz=130, col=YEL), 960, 230, pad=(70, 24), border=YEL)
    Cd(ctx, t, "c2_not", 0.55, [("10人に9人は", 72, WHITE), ("雪の前", 96, YEL)], 960, 480, pad=(60, 20), border=YEL)
    ten_row(ctx, t, 780, Sk("c2_not", 0.55), h=130)


# ------------------------------------------------------------
# 3 なぜ1 夏の道
# ------------------------------------------------------------
def sc_c3_a(ctx, t):
    card_scene(ctx, t)
    with MZ(ctx):
        draw_map(ctx)
        pass



MB_X = {6: 520, 7: 960, 8: 1400}
MB_SCALE = 520.0 / 4564.0


def sc_c3_bars(ctx, t):
    card_scene(ctx, t)
    base = 760
    line2(ctx, (260, base), (1660, base), "#7d8791", 5)
    tx(ctx, "/1万人", 300, 130, 44, UNITC, align="left")
    for m, key, col in ((6, "c3_jun", "#8fa3b8"), (7, "c3_jul", ORANGE), (8, "c3_aug", "#8fa3b8")):
        tx(ctx, f"{m}月", MB_X[m], base + 50, 56, DARKTXT)
        t0 = Sk(key, 0.15)
        h = MONTHS[m] * MB_SCALE * ease(clamp01((t - t0) / 0.9))
        bar(ctx, MB_X[m], base, 220, h, col, label=f"{m}月の棒")
        if t >= t0 + 0.9:
            tx(ctx, fmt(MONTHS[m]) + "人", MB_X[m], base - h - 40, 56, DARKTXT, a=fade(t, t0 + 0.9, 0.3))


def sc_c3_half(ctx, t):
    card_scene(ctx, t)
    base = 760
    line2(ctx, (260, base), (1660, base), "#7d8791", 5)
    for m, col in ((6, "#8fa3b8"), (7, ORANGE), (8, "#8fa3b8")):
        tx(ctx, f"{m}月", MB_X[m], base + 50, 56, DARKTXT)
        bar(ctx, MB_X[m], base, 220, MONTHS[m] * MB_SCALE, col, label=f"{m}月の棒")
    Cd(ctx, t, "c3_half", 0.2, [("7月だけで", 54, WHITE), ("1万人の半分近く", 64, YEL)], 1500, 250, pad=(44, 16), border=YEL)


# ---- 行きの行進（日付 → 位置）----
def out_date(t):
    kf = [(Sk("c3_cross", 0.55), D(1812, 6, 24)), (Sk("c3_wilna", 0.45), D(1812, 6, 28)), (Sk("c3_wit", 0.40), D(1812, 7, 28)),
          (Sk("c3_smo", 0.30), D(1812, 8, 16)), (Ek("c3_1m") - 0.3, MOSCOW)]
    if t <= kf[0][0]:
        return float(kf[0][1].toordinal())
    for (ta, da), (tb, db) in zip(kf, kf[1:]):
        if t <= tb:
            u = ease(clamp01((t - ta) / max(1e-6, tb - ta)))
            return da.toordinal() + (db.toordinal() - da.toordinal()) * u
    return float(kf[-1][1].toordinal())


def march(ctx, t, towns=(), band=True, snow=False, soldier_on=True):
    """地図（行きの道・今いる日までの線・兵）と、82日の暦の帯"""
    mapstage(ctx, t, snow)
    d = out_date(t)
    route(ctx, OUT_P, 0.0, u_out(d), ORANGE, 10)
    for key, tt, lab in towns:
        town(ctx, t, key, tt, lab=lab)
    if soldier_on:
        x, y = pos_out(d)
        soldier(ctx, x, y - 6, 50, 1.0, "soldier", "兵")
    if band:
        cal(ctx, t, BAND_Y, START, MOSCOW, fill_to=d, marks=[(d, "tri", REDC)])


LBL_DN = (0, 52, "center")


def sc_c3_walk(ctx, t):
    mapstage(ctx, t)
    u = prog(t, "c3_km", 0.1, "c3_km", 0.9)
    route(ctx, OUT_P, 0.0, u, ORANGE, 10)
    town(ctx, t, "kowno", Sk("c3_km", 0.0), lab=(0, 52, "center"))
    town(ctx, t, "moscou", Sk("c3_km", 0.15), lab=(0, 52, "center"))
    Cd(ctx, t, "c3_km", 0.35, [("900キロ", 84, YEL), ("あまり", 52, WHITE)], RC_X, 220, pad=(40, 16), border=YEL)


def sc_c3_82(ctx, t):
    mapstage(ctx, t)
    route(ctx, OUT_P, 0.0, 1.0, ORANGE, 10)
    town(ctx, t, "kowno", scene_t0("c3_82"), lab=(0, 52, "center"))
    town(ctx, t, "moscou", scene_t0("c3_82"), lab=(0, 52, "center"))
    cal(ctx, t, BAND_Y, START, MOSCOW)
    Cd(ctx, t, "c3_82", 0.2, [("着くまでに", 48, WHITE), ("82日", 110, YEL)], RC_X, 430, pad=(40, 16), border=YEL)


def sc_c3_cross(ctx, t):
    march(ctx, t, [("kowno", scene_t0("c3_cross"), (0, 52, "center"))])
    ta = Sk("c3_cross", 0.3)
    arrow2(ctx, (270, 200), (236, 280), REDC, 8, fade(t, ta, 0.4), head=20)
    Cd(ctx, t, "c3_cross", 0.3, R("当時の国境", sz=56, col=WHITE), 330, 150, pad=(36, 14), border=YEL)
    Cd(ctx, t, "c3_cross", 0.5, [("川を渡る日", 44, WHITE), ("6月24日", 100, YEL)], RC_X, 250, pad=(40, 16), border=YEL)


def sc_c3_wilna(ctx, t):
    march(ctx, t, [("kowno", 0.0, (0, 52, "center")), ("wilna", scene_t0("c3_wilna"), (70, 56, "center"))])
    Cd(ctx, t, "c3_wilna", 0.25, [("渡って", 44, WHITE), ("4日後", 100, YEL), ("6月28日", 56, WHITE)], RC_X, 250, pad=(40, 16), border=YEL)


def sc_c3_month(ctx, t):
    march(ctx, t, [("wilna", 0.0, (70, 56, "center"))])
    # 帯の上に、6月28日から7月28日までの線がのびる
    u = prog(t, "c3_month", 0.2, "c3_month", 0.9)
    xa, xb = cal_x(D(1812, 6, 28), START, MOSCOW), cal_x(D(1812, 7, 28), START, MOSCOW)
    if u > 0:
        line2(ctx, (xa, BAND_Y + 52), (lerp(xa, xb, u), BAND_Y + 52), REDC, 8)
    Cd(ctx, t, "c3_month", 0.2, [("ヴィテプスクまで", 40, WHITE), ("ちょうど1か月", 64, YEL)], RC_X, 250, pad=(24, 16), border=YEL)


def sc_c3_wit(ctx, t):
    march(ctx, t, [("wilna", 0.0, (70, 56, "center")), ("witebsk", scene_t0("c3_wit"), LBL_DN)])
    t0 = scene_t0("c3_wit")
    minard(ctx, "wit_175", (1040, 60, 1800, 540), a=fade(t, t0 - 0.1, 0.4), label="ミナールの図（ヴィテプスク）")
    minard_credit2(ctx, 1800, 566, a=fade(t, t0, 0.4))
    Cd(ctx, t, "c3_wit", 0.25, [("図の人数", 44, WHITE), ("175,000", 76, YEL)], 1330, 630, pad=(36, 12), border=YEL)


def sc_c3_3w(ctx, t):
    march(ctx, t, [("witebsk", 0.0, (0, -84, "center"))])
    Cd(ctx, t, "c3_3w", 0.25, [("スモレンスクまで", 40, WHITE), ("およそ3週間", 64, YEL)], RC_X, 250, pad=(24, 16), border=YEL)


def sc_c3_smo(ctx, t):
    march(ctx, t, [("smolensk", scene_t0("c3_smo"), LBL_DN)])
    t0 = scene_t0("c3_smo")
    minard(ctx, "smo_145", (1040, 60, 1800, 540), a=fade(t, t0 - 0.1, 0.4), label="ミナールの図（スモレンスク）")
    minard_credit2(ctx, 1800, 566, a=fade(t, t0, 0.4))
    Cd(ctx, t, "c3_smo", 0.25, [("図の人数", 44, WHITE), ("145,000", 76, YEL)], 1330, 630, pad=(36, 12), border=YEL)


def sc_c3_1m(ctx, t):
    march(ctx, t, [("moscou", Sk("c3_1m", 0.6), LBL_DN)])
    Cd(ctx, t, "c3_1m", 0.25, [("モスクワまで さらに", 40, WHITE), ("およそ1か月", 64, YEL)], RC_X, 250, pad=(24, 16), border=YEL)


def sc_c3_nobattle(ctx, t):
    march(ctx, t, [("moscou", 0.0, LBL_DN)])
    Cd(ctx, t, "c3_nobattle", 0.25, [("戦いのない日も", 48, WHITE), ("隊の人数は 減る", 52, YEL)], RC_X, 260, pad=(28, 14), border=YEL)


FIVE = [("sun", ["暑さ"], "c3_heat", 0.15), ("ill", ["病気"], "c3_ill", 0.2), ("food", ["食べ物"], "c3_food", 0.1),
        ("stray", ["はぐれる", "逃げる"], "c3_stray", 0.25), ("town", ["町に残す"], "c3_left", 0.2)]
FIVE_X = [300, 630, 960, 1290, 1620]


def five_cards(ctx, t, show_all=False, y=430, a=1.0, labels=True):
    for (kind, labs, key, f), x in zip(FIVE, FIVE_X):
        aa = (1.0 if show_all else fade(t, Sk(key, f), 0.35)) * a
        if aa <= 0.003:
            continue
        w, h = 300, 360
        tset(ctx, "#fffaf2", aa)
        rrect(ctx, x - w / 2, y - h / 2, w, h, 22)
        ctx.fill()
        tset(ctx, "#b7a98f", aa)
        ctx.set_line_width(5)
        rrect(ctx, x - w / 2 + 2, y - h / 2 + 2, w - 4, h - 4, 21)
        ctx.stroke()
        pict(ctx, kind, x, y - 70, 1.0, "#2a3a52", aa)
        for i, lab in enumerate(labs if labels else ()):
            tx(ctx, lab, x, y + 70 + 52 * i, 48 if i == 0 else 40, DARKTXT, a=aa)
        _rec(ctx, "panel", labs[0], x - w / 2, y - h / 2, x + w / 2, y + h / 2, a=aa)


def sc_c3_five(ctx, t):
    card_scene(ctx, t)
    five_cards(ctx, t)
    # 食べ物の補給: 先頭と補給のおくれ
    tf = Sk("c3_food", 0.25)
    if t >= tf:
        a = fade(t, tf, 0.4)
        line2(ctx, (330, 790), (1620, 790), "#b7a98f", 6, a)
        u = (t - tf) * 0.18
        xh = 330 + (u * 1290) % 1000
        disc(ctx, xh + 160, 790, 16, NAVY, a)
        disc(ctx, xh, 790, 16, ORANGE, a)
        arrow2(ctx, (xh + 20, 740), (xh + 120, 740), ORANGE, 6, a, head=18)
    tb = Sk("c3_five", 0.2)
    if t >= tb:
        a = fade(t, tb, 0.4)
        rect(ctx, GOLD, 170, 640, 1750, 654, a)


def sc_c3_unknown(ctx, t):
    card_scene(ctx, t)
    five_cards(ctx, t, show_all=True, y=400, a=0.9, labels=False)
    Cd(ctx, t, "c3_unknown", 0.3, [("5つの内訳は", 56, WHITE), ("図から分からない", 72, YEL)], 960, 760, pad=(50, 18), border=YEL)


def sc_c3_one(ctx, t):
    card_scene(ctx, t)
    with MZ(ctx):
        draw_map(ctx)
        route(ctx, OUT_P, 0.0, 1.0, ORANGE, 10)
        stop_soldiers(ctx, t, Sk("c3_one", 0.05), Ek("c3_one") - 0.2, n=7, seed=11)



def sc_c3_summer(ctx, t):
    card_scene(ctx, t)
    cal(ctx, t, 640, START, SNOW, h=64, marks=[(SNOW, "snow", None)])
    xa, xb = cal_x(START, START, SNOW), cal_x(MOSCOW, START, SNOW)
    ta = Sk("c3_summer", 0.25)
    if t >= ta:
        a = fade(t, ta, 0.4)
        tset(ctx, ORANGE, a)
        ctx.set_line_width(10)
        ctx.move_to(xa, 570)
        ctx.line_to(xa, 590)
        ctx.line_to(xb, 590)
        ctx.line_to(xb, 570)
        ctx.stroke()
    Cd(ctx, t, "c3_summer", 0.2, [("まだ夏のうちに", 64, WHITE), ("多くの兵がいなくなった", 64, YEL)], 960, 280, pad=(60, 20), border=YEL)


# ------------------------------------------------------------
# 4 なぜ2 戦いか、道のりか
# ------------------------------------------------------------
def sc_c4_a(ctx, t):
    card_scene(ctx, t)
    with MZ(ctx):
        draw_map(ctx)
        pass



def sc_c4_q0(ctx, t):
    road_view(ctx, t, evening=True)


def sc_c4_boro(ctx, t):
    mapstage(ctx, t)
    route(ctx, OUT_P, 0.0, u_out(D(1812, 9, 7)), ORANGE, 10)
    town(ctx, t, "moscou", scene_t0("c4_boro"), lab=(0, 52, "center"))
    dots_stream(ctx, t, n=60, speed=0.07, umax=u_out(D(1812, 9, 7)))
    tb = Sk("c4_boro", 0.3)
    if t >= tb:
        a = fade(t, tb, 0.4)
        x, y = BORODINO_XY
        ring_mark(ctx, x, y, 14, REDC, a)
        tx(ctx, "ボロジノ", x, y - 84, 40, DARKTXT, align="center", a=a)
    d_ = D(1812, 9, 1).toordinal() + 6 * prog(t, "c4_boro", 0.0, "c4_sep7", 0.9)
    x, y = pos_out(d_)
    soldier(ctx, x, y - 6, 50, 1.0, "soldier", "兵")
    Cd(ctx, t, "c4_sep7", 0.1, [("9月7日", 100, YEL)], RC_X, 250, pad=(40, 16), border=YEL)


def sc_c4_two(ctx, t):
    card_scene(ctx, t)
    Cw(ctx, t, "c4_battle", 0.2, [("戦いの前後", 72, YEL), ("9/1〜9日ごろ", 54, WHITE)], 560, 440, 700, 300, border=YEL)
    Cw(ctx, t, "c4_road", 0.2, [("道のり", 72, YEL), ("〜9/1", 54, WHITE)], 1360, 440, 700, 300, border=YEL)


Q_FIG = [("道のりで減った人は、", 90, WHITE), ("戦いの何倍？", 90, YEL)]
PRED_FIG = ("約3倍", "約8倍", "約20倍")


def sc_c4_fig(ctx, t):
    card_scene(ctx, t)
    card(ctx, t, Sk("c4_fig", 0.2), Sk("c4_q", 0.0) - 0.1, R("図の人数", sz=64, col=YEL), 960, 400, pad=(50, 20), border=YEL)
    card(ctx, t, Sk("c4_q", 0.1), None, Q_FIG, 960, 400, pad=(50, 20), border=YEL)
    pred_cards(ctx, t, Sk("c4_pick", 0.1), None, PRED_FIG, PRED_X, 790, size=72)


def sc_c4_ans(ctx, t):
    card_scene(ctx, t)
    panel(ctx, Q_FIG, 960, 400, pad=(50, 20), border=YEL)
    pred_cards(ctx, t, scene_t0("c4_ans"), None, PRED_FIG, PRED_X, 790, size=72, hl=1, hl_t=Sk("c4_ans", 0.45))


BAR_BASE = 780
BAR_K = 540.0 / FIG_ROAD


C4_XR, C4_XB = 640, 1280                           # 道のりの棒・戦いの前後の棒の中心


def c4_bars(ctx, t, road=1.0, battle=1.0, names=True):
    """道のり（21万3千人）と戦いの前後（2万7千人）の棒。数字は出さない（約8倍だけを大きく出す）。road・battle は 0〜1 の伸び"""
    line2(ctx, (C4_XR - 200, BAR_BASE), (C4_XB + 200, BAR_BASE), "#7d8791", 5)
    if names:
        tx(ctx, "道のり", C4_XR, BAR_BASE + 44, 44, DARKTXT)
        tx(ctx, "戦いの前後", C4_XB, BAR_BASE + 44, 44, DARKTXT)
    if road > 0.003:
        bar(ctx, C4_XR, BAR_BASE, 260, FIG_ROAD * BAR_K * road, ORANGE, label="道のりの棒")
    if battle > 0.003:
        bar(ctx, C4_XB, BAR_BASE, 260, FIG_BATTLE * BAR_K * battle, "#8fa3b8", label="戦いの前後の棒")


def sc_c4_213(ctx, t):
    card_scene(ctx, t)
    t0 = Sk("c4_213", 0.35)
    c4_bars(ctx, t, road=ease(clamp01((t - t0) / 1.0)), battle=0.0, names=False)
    tx(ctx, "道のり", C4_XR, BAR_BASE + 44, 44, DARKTXT)
    Cd(ctx, t, "c4_213", 0.4, [("道のりで減った人", 48, WHITE), ("21万3千人", 100, YEL)], 1100, 420, pad=(50, 20), border=YEL)


def sc_c4_gzh(ctx, t):
    card_scene(ctx, t)
    ca = fade(t, scene_t0("c4_gzh") - 0.1, 0.4)
    minard(ctx, "gzh_127", (1150, 330, 1750, 626), a=ca, label="ミナールの図（モスクワの手前）")
    minard_credit(ctx, 1750, 654, a=ca)
    Cd(ctx, t, "c4_27", 0.3, [("戦いの前後で減った人", 48, WHITE), ("2万7千人", 100, YEL)], 600, 450, pad=(50, 20), border=YEL)


def sc_c4_rate(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c4_rate", 0.15, [("1日あたり いなくなる割合", 52, WHITE), ("戦いの週が 高い", 80, YEL)], 960, 440, pad=(60, 24), border=YEL)


def sc_c4_days(ctx, t):
    card_scene(ctx, t)
    c4_bars(ctx, t)
    Cd(ctx, t, "c4_days", 0.1, R("約70日", sz=48), C4_XR, 882, pad=(24, 8))
    Cd(ctx, t, "c4_days", 0.55, R("約1週間", sz=48), C4_XB, 882, pad=(24, 8))


def sc_c4_8x(ctx, t):
    card_scene(ctx, t)
    c4_bars(ctx, t)
    tm_ = Sk("c4_8x", 0.55)                                   # 道のりの棒の高さを、戦いの前後の棒へ下ろす（動きを足す）
    if t >= tm_:
        am_ = fade(t, tm_, 0.3)
        line2(ctx, (C4_XR + 140, 250), (C4_XB, 250), REDC, 16, am_, dash=[30, 18])
        arrow2(ctx, (C4_XB, 262), (C4_XB, 680), REDC, 16, am_, head=34)
    Cd(ctx, t, "c4_8y", 0.4, [("道のりの減りは", 44, WHITE), ("約8倍", 110, YEL)], 960, 520, pad=(20, 14), border=YEL)


def sc_c4_moscow(ctx, t):
    mapstage(ctx, t)
    route(ctx, OUT_P, 0.0, 1.0, ORANGE, 10)
    town(ctx, t, "moscou", scene_t0("c4_moscow"), lab=(0, 52, "center"))
    x, y = pos_out(MOSCOW)
    soldier(ctx, x - 40, y - 6, 60, 1.0, "soldier", "兵")
    cal(ctx, t, BAND_Y, START, MOSCOW, marks=[(MOSCOW, "tri", REDC)])
    Cd(ctx, t, "c4_2888", 0.3, [("モスクワに着いた", 44, WHITE), ("2,888人", 90, YEL), ("/1万人", 40, WHITE)], RC_X, 280, pad=(32, 14), border=YEL)


def sc_c4_long(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c4_long", 0.1, [("冬でも", 80, WHITE), ("戦いでも なく", 80, WHITE), ("長い道のり", 120, YEL)], 960, 450, pad=(70, 28), border=YEL)


# ------------------------------------------------------------
# 5 試し1 帰り道は1日あたりなら
# ------------------------------------------------------------
def sc_c5_a(ctx, t):
    card_scene(ctx, t)
    arrow2(ctx, (260, 640), (1660, 640), REDC, 22, a=fade(t, scene_t0("c5_a"), 0.6), head=60)


def sc_c5_think(ctx, t):
    hy = road_view(ctx, t, evening=False, west=True)
    road_dots(ctx, t, hy)


def sc_c5_cmp(ctx, t):
    mapstage(ctx, t)
    _routes(ctx)
    Cd(ctx, t, "c5_cmp", 0.1, R("行き →", sz=52, col=WHITE), 690, 150, bg=ORANGE_D, pad=(30, 10))
    Cd(ctx, t, "c5_cmp", 0.25, R("← 帰り", sz=52, col=WHITE), 690, 555, bg=NAVY, pad=(30, 10))
    Cd(ctx, t, "c5_cmp", 0.4, R("1日あたりで比べる", sz=52), RC_X, 330, pad=(26, 12))


def sc_c5_stay(ctx, t):
    mapstage(ctx, t)
    route(ctx, RET_P, 0.0, 1.0, NAVY, 10)
    town(ctx, t, "moscou", scene_t0("c5_stay"), lab=(0, 52, "center"))
    cal(ctx, t, BAND_Y, START, END_D, mode="plain", months=False)
    xa, xb = cal_x(MOSCOW), cal_x(LEAVE)
    tb = Sk("c5_stay", 0.2)
    if t >= tb:
        a = fade(t, tb, 0.4)
        rect(ctx, STAYC, xa, BAND_Y, xb, BAND_Y + 44, a)
        Cd(ctx, t, "c5_stay", 0.45, [("モスクワを出るとき", 40, WHITE), ("2,888人", 84, YEL), ("/1万人", 40, WHITE)], RC_X, 340, pad=(28, 12), border=YEL)


BX0 = 150
PXD = 1500.0 / 82.0


def sc_c5_55(ctx, t):
    card_scene(ctx, t)
    # 帰り道（55日）: 長さだけ・無地
    cal(ctx, t, 300, LEAVE, END_D, x0=BX0, x1=BX0 + 55 * PXD, mode="plain", months=False)
    Cd(ctx, t, "c5_55", 0.1, [("帰り道", 52, WHITE), ("55日間", 84, YEL)], 420, 190, pad=(30, 12), border=YEL)


def sc_c5_82(ctx, t):
    card_scene(ctx, t)
    # 行き（82日）: 夏の色。帰り道の長さは小さく残す
    cal(ctx, t, 300, LEAVE, END_D, x0=BX0, x1=BX0 + 55 * PXD, mode="plain", months=False)
    card(ctx, t, scene_t0("c5_82"), None, [("帰り道", 44, WHITE), ("55日間", 56, WHITE)], 420, 190, pad=(30, 12))
    cal(ctx, t, 560, START, MOSCOW, x0=BX0, x1=BX0 + 82 * PXD, mode="season", months=False)
    Cd(ctx, t, "c5_82", 0.1, [("行き", 52, WHITE), ("82日間", 84, YEL)], 420, 450, pad=(30, 12), border=YEL)


def sc_c5_incl(ctx, t):
    card_scene(ctx, t)
    cal(ctx, t, 300, LEAVE, END_D, x0=BX0, x1=BX0 + 55 * PXD, mode="plain", months=False)
    ti = Sk("c5_incl", 0.2)
    if t >= ti:
        a = fade(t, ti, 0.4)
        xs = BX0 + 18 * PXD
        disc(ctx, xs, 322, 30, "#ffffff", a)
        disc(ctx, xs, 322, 25, "#5b97c9", a)
        _rec_circle(ctx, "雪の印", xs, 322, 30, a)
    Cd(ctx, t, "c5_incl", 0.25, [("帰り道の55日には、", 48, WHITE), ("雪の前の日もふくまれる", 52, YEL)], 1230, 200, pad=(30, 12), border=YEL)


Q_RATE = [("1日あたり、帰り道は", 90, WHITE), ("行きの何倍いなくなる？", 90, YEL)]
PRED_RATE = ("約5倍", "約10倍", "約20倍")


def sc_c5_q(ctx, t):
    card_scene(ctx, t)
    q3(ctx, t, Q_RATE, PRED_RATE, PRED_X, Sk("c5_q", 0.05), Sk("c5_pick", 0.1))


def sc_c5_ans(ctx, t):
    card_scene(ctx, t)
    q3(ctx, t, Q_RATE, PRED_RATE, PRED_X, scene_t0("c5_ans"), scene_t0("c5_ans"), hl=0, thl=Sk("c5_ans", 0.45))


PPL_OUT, PPL_RET = 7112 / 82.0, (N_MOSCOW - BACK) / 55.0            # 1日にいなくなる人数（行き・帰り）


def sc_c5_count(ctx, t):
    card_scene(ctx, t)
    base = 740
    sc_p = 300.0 / PPL_OUT
    sc_r = 420.0 / (HZ_RET * 100)
    tx(ctx, "人数だけ", 480, 150, 60, DARKTXT)
    tx(ctx, "割合", 1330, 150, 60, DARKTXT)
    for x0, x1 in ((290, 700), (1140, 1550)):
        line2(ctx, (x0, base), (x1, base), "#7d8791", 5)
    for x, lab in ((380, "行き"), (600, "帰り"), (1230, "行き"), (1450, "帰り")):
        tx(ctx, lab, x, base + 44, 44, DARKTXT)
    t0, t1 = Sk("c5_count", 0.1), Sk("c5_div", 0.1)
    e0, e1 = ease(clamp01((t - t0) / 0.9)), ease(clamp01((t - t1) / 0.9))
    bar(ctx, 380, base, 150, PPL_OUT * sc_p * e0, ORANGE, label="人数の棒")
    bar(ctx, 600, base, 150, PPL_RET * sc_p * e0, NAVY, label="人数の棒")
    bar(ctx, 1230, base, 150, HZ_OUT * 100 * sc_r * e1, ORANGE, label="割合の棒")
    bar(ctx, 1450, base, 150, HZ_RET * 100 * sc_r * e1, NAVY, label="割合の棒")
    Cd(ctx, t, "c5_div", 0.55, [("帰りは", 44, WHITE), ("約5倍", 110, YEL)], 1150, 300, pad=(44, 14), border=YEL)


def sc_c5_split(ctx, t):
    card_scene(ctx, t)
    cal(ctx, t, 560, LEAVE, END_D, h=72, marks=[(SNOW, "snow", None)])
    xa, xs, xb = cal_x(LEAVE, LEAVE, END_D), cal_x(SNOW, LEAVE, END_D), cal_x(END_D, LEAVE, END_D)
    Cd(ctx, t, "c5_split", 0.15, R("雪の前", sz=80, col=WHITE), (xa + xs) / 2, 390, bg=AUTUMNC, pad=(40, 14))
    Cd(ctx, t, "c5_split", 0.4, R("雪のあと", sz=80, col=DARKTXT), (xs + xb) / 2, 390, bg=WINTERC, pad=(40, 14))
    Cd(ctx, t, "c5_split", 0.1, R("帰り道", sz=64), 960, 150, pad=(40, 14), border=YEL)


GR2 = dict(x0=200, y0=130, px=46, py=58, h=52)


def sc_c5_1751(ctx, t):
    mapstage(ctx, t)
    uend = u_ret(SNOW)
    p = prog(t, "c5_1751", 0.15, "c5_1751", 0.8)
    route(ctx, RET_P, 0.0, uend * p, NAVY, 10)
    town(ctx, t, "moscou", scene_t0("c5_1751"), lab=(0, -118, "center"))
    town(ctx, t, "dorogobouge", scene_t0("c5_1751"), lab=(0, 52, "center"))
    x, y = RET_P.at(uend * p)
    soldier(ctx, x, y - 6, 60, 1.0, "cold_l", "兵")
    cal(ctx, t, BAND_Y, LEAVE, SNOW, fill_to=LEAVE + dt.timedelta(days=18 * p), marks=[(SNOW, "snow", None)])
    Cd(ctx, t, "c5_1751", 0.45, [("帰り道・雪の前", 44, WHITE), ("1,751人", 90, YEL), ("/1万人", 40, WHITE)], RC_X, 290, pad=(28, 14), border=YEL)


def sc_c5_1137(ctx, t):
    card_scene(ctx, t)

    def fn(k):
        if k < 11:
            return ("soldier", 1.0)
        if k == 11:
            return ("soldier", 0.37)
        return ("gray", 0.22)
    crowd(ctx, fn, GR2["x0"], GR2["y0"], GR2["px"], GR2["py"], GR2["h"])
    cal(ctx, t, 770, LEAVE, END_D, marks=[(SNOW, "snow", None)])
    Cd(ctx, t, "c5_1137", 0.3, [("雪の日に隊列にいた", 48, WHITE), ("1,137人", 110, YEL), ("/1万人", 44, WHITE)], 1230, 330, pad=(44, 16), border=YEL)


def sc_c5_sum(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c5_sum", 0.0, [("雪の前", 52, WHITE), ("8,863人", 110, YEL), ("/1万人", 40, WHITE)], 960, 210, pad=(60, 18), border=YEL, lead=-0.6)
    Cw(ctx, t, "c5_sum", 0.35, [("行き 7,112人", 56, WHITE)], 560, 560, 520, 190, border=YEL)
    Cw(ctx, t, "c5_sum", 0.6, [("帰り 1,751人", 56, WHITE)], 1360, 560, 520, 190, border=YEL)


def sc_c5_pursuit(ctx, t):
    card_scene(ctx, t)
    for (kind, lab), x, f in ((("chase", "追ってくる軍"), 400, 0.05), (("food", "食べ物の不足"), 960, 0.45), (("snow", "寒さ"), 1520, 0.75)):
        pict_card(ctx, kind, lab, x, 440, 440, 340, fade(t, Sk("c5_pursuit", f), 0.4))


def sc_c5_conc(ctx, t):
    card_scene(ctx, t)
    card(ctx, t, Sk("c5_conc", 0.15), Sk("c5_conc", 0.5), [("1日あたり いなくなる割合は", 48, WHITE), ("帰り道が 高い", 96, YEL)], 960, 400, pad=(56, 20), border=YEL)
    Cd(ctx, t, "c5_conc", 0.6, [("いなくなった人の", 48, WHITE), ("10人に9人は 雪の前", 84, YEL)], 960, 440, pad=(56, 20), border=YEL)


# ------------------------------------------------------------
# 6 試し2 雪の日まで残れたら
# ------------------------------------------------------------
def sc_c6_a(ctx, t):
    card_scene(ctx, t)
    with MZ(ctx):
        draw_map(ctx)



def _crowd1137(ctx):
    def fn(k):
        if k < 11:
            return ("soldier", 1.0)
        if k == 11:
            return ("soldier", 0.37)
        return ("gray", 0.22)
    crowd(ctx, fn, GR2["x0"], GR2["y0"], GR2["px"], GR2["py"], GR2["h"])


def sc_c6_1137(ctx, t):
    card_scene(ctx, t)
    _crowd1137(ctx)
    Cd(ctx, t, "c6_1137", 0.3, [("雪の日に隊列にいた", 48, WHITE), ("1,137人", 100, YEL), ("/1万人", 44, WHITE)], 1230, 330, pad=(44, 14), border=YEL)


def sc_c6_def(ctx, t):
    card_scene(ctx, t)
    _crowd1137(ctx)
    Cd(ctx, t, "c6_def", 0.25, [("戻れた＝隊列にいたまま", 48, WHITE), ("国境の川まで", 48, YEL)], 1230, 470, pad=(36, 14), border=YEL)


def sc_c6_stray(ctx, t):
    card_scene(ctx, t)
    _crowd1137(ctx)
    Cd(ctx, t, "c6_stray", 0.2, [("はぐれて後から戻った人は", 44, WHITE), ("「戻れた」に入らない", 48, YEL)], 1230, 470, pad=(32, 12), border=YEL)


Q_RET = [("1,137人のうち", 88, WHITE), ("戻れるのは？", 88, YEL)]
PRED_RET = ("約10人", "約40人", "約200人")


def sc_c6_q(ctx, t):
    card_scene(ctx, t)
    q3(ctx, t, Q_RET, PRED_RET, PRED_X, Sk("c6_q", 0.05), Sk("c6_pick", 0.1), y_q=380)


def ret_date(t):
    kf = [(Sk("c6_bere", 0.0), D(1812, 11, 26)), (Ek("c6_bere") - 0.2, D(1812, 11, 29)), (Sk("c6_q2", 0.0), END_D)]
    if t <= kf[0][0]:
        return float(kf[0][1].toordinal())
    for (ta, da), (tb, db) in zip(kf, kf[1:]):
        if t <= tb:
            u = ease(clamp01((t - ta) / max(1e-6, tb - ta)))
            return da.toordinal() + (db.toordinal() - da.toordinal()) * u
    return float(kf[-1][1].toordinal())


def rmarch(ctx, t, towns=(), band=True, fire=False):
    d = ret_date(t)
    card_scene(ctx, t)
    draw_map(ctx, cold=d >= SNOW.toordinal())
    route(ctx, RET_P, 0.0, u_ret(d), NAVY, 10)
    for tw in towns:
        key, tt, lab = tw[:3]
        town(ctx, t, key, tt, lab=lab, text=tw[3] if len(tw) > 3 else None)
    x, y = pos_ret(d)
    soldier(ctx, x, y - 6, 84, 1.0, "cold_l" if d >= LEAVE.toordinal() else "soldier", "兵")
    if d >= SNOW.toordinal():                                           # 雪のあと: まわりに雪の粒（コード）が降る
        for k in range(16):
            u_ = (t * 0.35 + k / 16.0) % 1.0
            disc(ctx, x - 70 + (k * 37) % 140 + 8 * math.sin(t * 2 + k), y - 150 + 150 * u_, 3.2, "#8fa9c2", 0.9 * (1 - u_) ** 0.5)
    if band:
        cal(ctx, t, BAND_Y, LEAVE, END_D, fill_to=d, marks=[(SNOW, "snow", None)])


def sc_c6_walk(ctx, t):
    mapstage(ctx, t)
    p = prog(t, "c6_walk", 0.1, "c6_walk", 0.9)
    route(ctx, RET_P, 0.0, p, NAVY, 10)
    town(ctx, t, "moscou", scene_t0("c6_walk"), lab=(0, -118, "center"))
    town(ctx, t, "kowno", scene_t0("c6_walk"), lab=(0, -92, "center"))
    x, y = RET_P.at(p)
    soldier(ctx, x, y - 6, 84, 1.0, "cold_l", "兵")
    Cd(ctx, t, "c6_walk", 0.3, R("帰り道を 日付で歩く", sz=48), RC_X, 330, pad=(26, 12))


def sc_c6_fire(ctx, t):
    mapstage(ctx, t)
    route(ctx, RET_P, 0.0, 1.0, NAVY, 10)
    x, y = CITY_XY["moscou"]
    ring_mark(ctx, x, y, 14, NAVY, 1.0)
    pict(ctx, "fire", x, y - 70, 0.9, a=fade(t, Sk("c6_fire", 0.4), 0.5))
    tx(ctx, "モスクワ", x, y + 52, 40, DARKTXT)
    Cd(ctx, t, "c6_fire", 0.2, [("ロシアは降参しない", 44, YEL)], RC_X, 330, pad=(28, 12), border=YEL)


def sc_c6_leave(ctx, t):
    mapstage(ctx, t)
    route(ctx, RET_P, 0.0, 1.0, NAVY, 10)
    town(ctx, t, "moscou", 0.0, lab=(0, 52, "center"))
    Cd(ctx, t, "c6_leave", 0.1, [("10月19日", 56, YEL), ("モスクワを出る", 48, WHITE)], RC_X, 250, pad=(30, 12), border=YEL)


FOUR = [("snow", "寒さ", 0.05), ("food", "食べ物の不足", 0.3), ("chase", "追ってくる軍", 0.55), ("river", "川を渡る所", 0.82)]


def sc_c6_four(ctx, t):
    card_scene(ctx, t)
    xs = (300, 705, 1110, 1515)
    for (kind, lab, f), x in zip(FOUR, xs):
        a = fade(t, Sk("c6_four", f), 0.35)
        pict_card(ctx, kind, lab, x, 380, 370, 330, a, lsize=48)


def sc_c6_cossack(ctx, t):
    card_scene(ctx, t)
    pict_card(ctx, "chase", "コサック・農民", 960, 440, 560, 420, fade(t, scene_t0("c6_cossack"), 0.4), lsize=64)


TEMP = [("c6_m11", "11月9日", -11, -9), ("c6_m26", "11月14日", -26, -21), ("c6_m38", "12月6日", -38, -30)]


def _temp_now(t):
    cur = lerp(0, -11, ease(clamp01((t - Sk("c6_m11", 0.1)) / 0.9)))
    if t >= Sk("c6_m26", 0.1):
        cur = lerp(-11, -26, ease(clamp01((t - Sk("c6_m26", 0.1)) / 0.9)))
    return cur


def sc_c6_temp(ctx, t):
    card_scene(ctx, t)
    thermometer(ctx, 360, 90, 880, temp=_temp_now(t))
    Cd(ctx, t, "c6_temp", 0.2, [("図の気温を", 52, WHITE), ("今の目盛りに直す", 52, YEL)], 1250, 330, pad=(40, 14), border=YEL)


def sc_c6_m11(ctx, t):
    card_scene(ctx, t)
    thermometer(ctx, 360, 90, 880, temp=_temp_now(t))
    Cd(ctx, t, "c6_m11", 0.2, [("11月9日の気温", 52, WHITE), ("−11度", 100, YEL)], 1130, 440, pad=(40, 14), border=YEL)


def sc_c6_m26(ctx, t):
    card_scene(ctx, t)
    thermometer(ctx, 360, 90, 880, temp=_temp_now(t))
    Cd(ctx, t, "c6_m26", 0.2, [("11月14日の気温", 52, WHITE), ("−26度", 100, YEL)], 1130, 440, pad=(40, 14), border=YEL)


def sc_c6_bere(ctx, t):
    rmarch(ctx, t, [("studienska", 0.0, (0, 52, "center"), "ベレジナ川")])
    Cd(ctx, t, "c6_bere", 0.2, [("川を渡る", 44, WHITE), ("11月26日〜29日", 48, YEL)], RC_X, 250, pad=(26, 12), border=YEL)


def sc_c6_m38(ctx, t):
    card_scene(ctx, t)
    thermometer(ctx, 360, 90, 880, temp=lerp(-26, -38, ease(clamp01((t - Sk("c6_m38", 0.1)) / 1.0))))
    Cd(ctx, t, "c6_m38", 0.2, [("12月6日の気温", 56, WHITE), ("−38度", 130, YEL)], 1130, 440, pad=(50, 18), border=YEL)


def sc_c6_q2(ctx, t):
    rmarch(ctx, t, [("kowno", 0.0, (0, -92, "center"))], band=True)
    x, y = CITY_XY["kowno"]
    for k, dx in enumerate((-70, -36, 40)):
        soldier(ctx, x + dx, y + 10 + (k % 2) * 8, 84, fade(t, scene_t0("c6_q2") + 0.2 * k, 0.4), "cold_l", "兵")
    card(ctx, t, Sk("c6_q2", 0.05), None, [("12月13日", 56, WHITE), ("国境の川に", 52, WHITE), ("戻れたのは", 60, YEL), ("何人？", 96, YEL)], RC_X, 300, pad=(30, 14), border=YEL)


def sc_c6_ans(ctx, t):
    card_scene(ctx, t)
    t0 = Sk("c6_ans", 0.1)
    minard(ctx, "ret_band", (130, 90, 1330, 660), a=fade(t, t0, 0.5), label="ミナールの図（帰りの帯）")
    minard_credit(ctx, 1790, 868, a=fade(t, t0, 0.5))
    pred_cards(ctx, t, scene_t0("c6_ans"), None, PRED_RET, (330, 700, 1070), 770, size=56, hl=1, hl_t=Sk("c6_ans", 0.05))
    Cd(ctx, t, "c6_ans", 0.25, [("戻れた", 48, WHITE), ("42人", 130, YEL), ("/本隊1万人", 40, WHITE)], 1590, 330, pad=(36, 16), border=YEL)


def sc_c6_walked(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c6_walked", 0.1, [("隊列のまま", 70, WHITE), ("国境の川まで", 70, YEL)], 960, 200, pad=(56, 18), border=YEL)
    Cd(ctx, t, "c6_best", 0.35, [("いちばん長く", 44, WHITE), ("42人", 110, YEL)], 960, 560, pad=(56, 18), border=YEL)


def daily_bars(ctx, t, tr, tb, names=True):
    base = 760
    line2(ctx, (320, base), (1400, base), "#7d8791", 5)
    sc_ = 480.0 / (HZ_RET * 100)
    tx(ctx, "/100人・1日", 330, 130, 44, UNITC, align="left")
    if names:
        tx(ctx, "行き", 620, base + 50, 56, DARKTXT)
        tx(ctx, "帰り", 1100, base + 50, 56, DARKTXT)
    bar(ctx, 620, base, 200, HZ_OUT * 100 * sc_ * ease(clamp01((t - tr) / 0.9)), ORANGE, label="行きの棒")
    bar(ctx, 1100, base, 200, HZ_RET * 100 * sc_ * ease(clamp01((t - tb) / 0.9)), NAVY, label="帰りの棒")


def sc_c6_15(ctx, t):
    card_scene(ctx, t)
    daily_bars(ctx, t, Sk("c6_15", 0.45), 1e9)
    Cd(ctx, t, "c6_15", 0.45, [("行き 100人のうち", 44, WHITE), ("1.5人", 100, YEL)], 1560, 470, pad=(36, 14), border=YEL)


def sc_c6_74(ctx, t):
    card_scene(ctx, t)
    daily_bars(ctx, t, -1e9, Sk("c6_74", 0.35), names=False)
    Cd(ctx, t, "c6_15", 0.45, [("行き 1.5人", 56, WHITE)], 1560, 470, pad=(36, 12))
    Cd(ctx, t, "c6_74", 0.4, [("帰り 100人のうち", 44, WHITE), ("7.4人", 110, YEL)], 1560, 250, pad=(36, 14), border=YEL)
    Cd(ctx, t, "c6_74", 0.7, R("約5倍", sz=56), 1560, 690, pad=(36, 12))


def sc_c6_most(ctx, t):
    card_scene(ctx, t)
    n = 12
    x0, x1, y = 300, 1620, 520
    w = 190 / sold_ratio()
    _rec(ctx, "crowd", "1,137の印", x0 - w / 2, y - 190, x1 + w / 2, y, a=1.0)
    for k in range(n):
        al = fade(t, Sk("c6_most", 0.05 + 0.03 * k), 0.3)
        sprite(ctx, "gray", x0 + k * (x1 - x0) / (n - 1), y, w, al * 0.6, anchor="b", rec=False)
    sprite(ctx, "soldier", x1 + 0, y, w, 0.42 * fade(t, Sk("c6_most", 0.5), 0.3), anchor="b", rec=False)
    Cd(ctx, t, "c6_most", 0.15, [("雪の日の1,137人の", 60, WHITE), ("大半は 戻れなかった", 76, YEL)], 960, 200, pad=(50, 18), border=YEL)


def sc_c6_cap(ctx, t):
    card_scene(ctx, t)
    pict(ctx, "caught", 960, 260, 1.4, a=fade(t, Sk("c6_cap", 0.2), 0.4))
    Cd(ctx, t, "c6_cap", 0.2, [("いなくなった人には", 52, WHITE), ("捕まって生き延びた人も", 72, YEL)], 960, 600, pad=(56, 18), border=YEL)


def sc_c6_unknown(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c6_unknown", 0.15, [("生き延びた人の数は", 56, WHITE), ("図から分からない", 72, YEL)], 960, 450, pad=(50, 16), border=YEL)


def sc_c6_general(ctx, t):
    card_scene(ctx, t)
    pict(ctx, "snow", 960, 250, 1.8, a=fade(t, Sk("c6_general", 0.1), 0.4))
    Cd(ctx, t, "c6_general", 0.2, R("冬将軍", sz=150, col=YEL), 960, 560, pad=(80, 26), border=YEL)
    Cd(ctx, t, "c6_general", 0.5, R("この遠征から来たと言われる", sz=52), 960, 760, pad=(40, 14))


def sc_c6_few2(ctx, t):
    card_scene(ctx, t)
    base = 780
    xs = {m: 330 + (m - 6) * 215 for m in range(6, 13)}
    line2(ctx, (200, base), (1720, base), "#7d8791", 5)
    for m in range(6, 13):
        col = ORANGE if m <= 8 else (AUTUMNC if m <= 10 else WINTERC)
        h = MONTHS.get(m, 0) * MB_SCALE * ease(clamp01((t - Sk("c6_few2", 0.05 + 0.03 * (m - 6))) / 0.8))
        tx(ctx, f"{m}月", xs[m], base + 46, 48, DARKTXT)
        bar(ctx, xs[m], base, 150, h, col, label=f"{m}月の棒")
    xm = (xs[10] + xs[11]) / 2
    pict(ctx, "snow", xm, 520, 0.7, a=fade(t, Sk("c6_few2", 0.4), 0.4))
    Cd(ctx, t, "c6_few2", 0.15, [("雪のあとにいなくなった人", 44, WHITE), ("1,095人", 80, YEL), ("/1万人", 44, WHITE)], 1140, 220, pad=(40, 16), border=YEL)


# ------------------------------------------------------------
# 7 締め
# ------------------------------------------------------------
DENS = {m: MONTHS.get(m, 0) / max(MONTHS.values()) for m in range(6, 13)}


def sc_c7_a(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c7_a", 0.1, R("冬ではない", sz=130, col=YEL), 960, 190, pad=(70, 22), border=YEL)
    Cd(ctx, t, "c7_a", 0.5, [("10人に9人は", 72, WHITE), ("雪の前", 96, YEL)], 960, 440, pad=(60, 18), border=YEL)
    cal(ctx, t, 700, START, END_D, mode="dens", dens=DENS, h=60, marks=[(SNOW, "snow", None)])


def sc_c7_b(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c7_b", 0.1, [("雪のあとの道", 72, WHITE), ("歩いていたのは", 64, WHITE), ("少しの人", 130, YEL)], 960, 330, pad=(70, 24), border=YEL)
    cal(ctx, t, 700, START, END_D, mode="dens", dens=DENS, h=60, marks=[(SNOW, "snow", None)])


def sc_c7_c(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c7_c", 0.1, [("雪の前の道と、", 84, WHITE), ("雪のあとの道、", 84, WHITE), ("どちらに備える？", 100, YEL)], 960, 440, pad=(70, 26), border=YEL)


def sc_c7_close(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c7_ch", 0.1, [("めでたしかめ", 100, YEL), ("シミュレーションで確かめる", 52, WHITE)], 960, 450, pad=(60, 26), border=YEL)


def sc_c7_sub(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c7_sub", 0.25, [("チャンネル登録", 110, WHITE)], 960, 450, pad=(80, 30), bg="#c8372d")


END_SUB = ["よければ", "チャンネル登録・高評価", "お願いします"]


def end_rows():
    return [("雪の前にいなくなった人", "10人に9人"), ("中央値の兵がいなくなった日", "渡って36日後"), ("国境の川まで戻れた人", "42人 /1万人")]


def sc_end(ctx, t):
    card_scene(ctx, t)
    t9 = T_ES + 0.5
    if t >= t9:                                           # 最後は登録の札だけ
        soldier(ctx, 560, 905, 560, fade(t, t9 + 0.1, 0.4), "soldier", "兵")
        panel(ctx, [(s_, 72, YEL if k == 1 else WHITE) for k, s_ in enumerate(END_SUB)], 1260, 450, a=fade(t, t9 + 0.3, 0.4))


# ============================================================
# 区切り（ここまで／ここから・小さな亀が歩く）
# ============================================================
EC_LEFT = ("いなくなった人の10人に9人は、", "雪の前")
EC_RIGHT = ("それでも、", "冬はこわくないのか")
EC_FADE = 0.35
EC_BG = "#1d2733"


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
LAST_BEFORE_REST = "c4_long"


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

BASE_BG = "#1d2733"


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


BELLS = [Sk("c2_ans", 0.3), Sk("c4_ans", 0.3), Sk("c5_ans", 0.3), Sk("c6_ans", 0.3)]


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
        ("1_open", "0:02 問い＋川を渡る隊列", 2.0),
        ("2_c1_ten", "1万人の印（100個）", Sk("c1_ten", 0.9)),
        ("3_c2_dots", "主の問い 点が道を進む", Sk("c2_dots", 0.6)),
        ("4_c2_med", "並べた1万人・中央値", Sk("c2_med", 0.9)),
        ("5_c3_wit", "ヴィテプスク・17万5千人", Sk("c3_wit", 0.9)),
        ("6_c3_five", "夏の道の5つ", Sk("c3_left", 0.9)),
        ("7_c4_213", "道のり・戦いの前後の棒と約8倍", Sk("c4_8y", 0.7)),
        ("8_rest", "区切り", T_RS0 + 2.0),
        ("9_c5_count", "人数と割合の棒", Sk("c5_div", 0.9)),
        ("10_c6_temp", "温度計 −26度", Sk("c6_m26", 0.9)),
        ("11_c6_ans", "42人・帰りの帯", Sk("c6_ans", 0.95)),
        ("12_c6_few2", "月ごとの棒", Sk("c6_few2", 0.8)),
    ]


# ---- 絵の出る時刻の記録（visual_lag 用）: 枠は声の0.5秒前までに・答えは声に合わせる ----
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


def _key_of(scene_nm):
    sp = next(sp_ for n_, sp_, _f in SC_TABLE if n_ == scene_nm)
    return sp[2:] if sp.startswith("z:") else sp


ALL_CUES = [_fr(f"枠（{n_}）", n_, _key_of(n_)) for n_ in sorted(FRAME_SCENES) if _key_of(n_) in ANCH and not _key_of(n_).startswith("ch:")]
ALL_CUES += [
    _val("札「8,863人」", "c2_8863", 0.35), _val("札「4日後」", "c2_early", 0.3), _val("札「36日後」", "c2_median", 0.5), _val("札「500人」", "c3_jun", 0.15, 0.9),
    _val("札「4,564人」", "c3_jul", 0.15, 0.9), _val("札「1,211人」", "c3_aug", 0.15, 0.9), _val("札「21万3千人」", "c4_213", 0.4), _val("札「2万7千人」", "c4_27", 0.3),
    _val("札「2,888人」", "c4_2888", 0.3), _val("札「1,751人」", "c5_1751", 0.45), _val("札「1,137人」", "c5_1137", 0.3), _val("札「42人」", "c6_ans", 0.25),
    _val("札「1.5人」", "c6_15", 0.45), _val("札「7.4人」", "c6_74", 0.4),
]

NUM_RE = r"\d[\d,]*(?:\.\d+)?"
WARNS = []
SCENE_MIN = 3.0
STILL_MAX = 15.0
STILL_THR = 0.005
MINARD_LOG = []


def _allowed_nums():
    md = NARR_PATH.read_text(encoding="utf-8")
    md = md[md.index("## 0"):]
    ok = {float(m.replace(",", "")) for m in _re.findall(NUM_RE, md)}
    ok |= set(float(x) for x in range(0, 61))                      # 月・日・目盛り
    ok |= {1812.0, 1869.0, 0.0, 10.0, 20.0, 30.0, 40.0}             # 年・温度計の目盛り
    ok |= {float(N_SNOWDAY), float(N_BEFORE_SNOW), float(N_OUTBOUND), float(N_RET_PRE), float(N_MOSCOW), float(BACK), float(N_LOST)}
    ok |= {float(v) for v in MONTHS.values()} | {float(N_AFTER_SNOW)}
    return ok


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


def minard_dark_fraction(name):
    """切り出しの中の「黒い画素」の割合（帰りの黒い帯が入っていないかの目安。手書きの数字だけなら小さい）"""
    surf, buf, w, h = minard_surface(name)
    a = np.frombuffer(bytes(buf), np.uint8).reshape(h, w, 4)[..., :3].astype(int)
    return float(np.mean(a.max(axis=2) < 70))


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
      len(CHAPS) == 8 and all(any(it[0] == "line" for it in c["items"]) for c in CHAPS))
    A("台本: 「- 」の行の文言を一字も変えずに読んでいる（長い文だけ区切りで分けた）",
      "".join(LINES[i][1] for i in LINES) == "".join(it[1] for c in CHAPS for it in c["items"] if it[0] == "line"))
    A("台本: 声と字幕に〔 〕（ ）が1つも混ざらない・読みの補正は空（台本の {表記|よみ} を使う）",
      not any(any(ch_ in v[1] for ch_ in "〔〕（）") for v in LINES.values()) and not READ_FIX)
    A("台本: 「守った決まり」「概要欄に書く前提」は声にしない", not any(("守った決まり" in v[1] or "概要欄に書く前提" in v[1]) for v in LINES.values()))
    V("台本: 声は 0.5秒から（0〜0.5秒は絵だけ）", S("c0_0"), 0.5, 1e-6)
    its = [it for it in tl.items if isinstance(it, lf.Line)]
    A(f"声の速さ: speed {SPEED_V}（全 {len(its)} 文）・文と文の間は 1.0秒以上・読点に 0.25秒（pauses={VOICE_PAUSES}・safe_pauses=True）",
      all(abs(it.speed - 0.95) < 1e-9 for it in its) and VOICE_PAUSES == (0.25, 0.0) and all(it.pause >= 1.0 - 1e-9 for it in its))
    gaps_all = [(S(b_.id) - E(a_.id), a_.id) for a_, b_ in zip(its, its[1:])]
    A(f"台本: 文と文の間は 最短 {min(gaps_all)[0]:.2f}秒（1.0秒以上）・最長 {max(gaps_all)[0]:.1f}秒（10秒以内・無音の「待ち」は区切りの4秒だけ）",
      min(gaps_all)[0] >= 1.0 - 1e-6 and max(gaps_all)[0] <= 10.0)
    sil = [(g, GAP_SEC[g]) for g in GAP_NOTE]
    A(f"台本: 無音はどこも10秒以内（{sil}）", all(v <= 10 for _g, v in sil))
    # ---- 区切り ----
    n_rest = len(REST)
    A(f"区切り: 「（無音 4秒・区切り。…）」は {n_rest} か所・長さ {T_RS1 - T_RS0:.1f}秒", n_rest == 1 and abs((T_RS1 - T_RS0) - 4.0) < 0.01)
    last4 = [i for i in LINES if LINES[i][0] == 4][-1]
    A(f"区切り: なぜ2（第4章）のあと・試し1（第5章）の前（{_ts(T_RS0)}〜{_ts(T_RS1)}）・区切りは章に入っていない",
      n_rest == 1 and T_RS0 >= E(last4) - 1e-6 and abs(T_RS1 - S("ch5")) < 1e-6 and all(abs(t0_ - T_RS0) > 1e-6 for t0_, _ in tl.chapters))
    pos = (T_RS0 + T_RS1) / 2 / DUR
    A(f"区切り: 動画の {pos:.1%} のところ（30〜75%）・声の行なし", 0.30 <= pos <= 0.75 and not any(T_RS0 - 1e-6 <= s_ < T_RS1 for s_, *_r in tl._lines))
    A(f"区切り: 左は「ここまで」＋{EC_LEFT}・右は「ここから」＋{EC_RIGHT}", EC.texts() == {"ここまで", "ここから", *EC_LEFT, *EC_RIGHT})
    xs_ = [EC.X0 + (EC.X1 - EC.X0) * EC._u(T_RS0 + u_) for u_ in np.arange(0.0, 4.0001, 0.05)]
    A(f"区切り: 亀は左（x {xs_[0]:.0f}）から右（x {xs_[-1]:.0f}）へ歩く・足音 {len(EC.step_times())} 個", xs_[0] < 400 and xs_[-1] > 1500 and len(EC.step_times()) >= 10)
    # ---- 冒頭・数字 ----
    digits0 = set()
    for it in tl.items:
        if isinstance(it, lf.Line) and it.id.startswith("c0_"):
            digits0 |= set(_re.findall(r"\d[\d,]*", split_reading(it.text)[0]))
    A(f"台本: 冒頭（第0章）の声の数字は「1812」「40」「1」（1万・1人）だけ（数字の字: {sorted(digits0)}）", digits0 == {"1812", "40", "1"})
    print(f"  参考: 「数え方」の章は {S('ch1'):.1f}秒（偽の声）・「数え方の合図」c1_minard は {S(ID['c1_minard']):.1f}秒（0:30より後）")
    A("台本: 「数え方」の合図は 0:30 より後（第1章の頭）", S("ch1") > 30.0)
    exp = [("c2_8863", f"{fmt(N_BEFORE_SNOW)}人"), ("c3_jun", f"{MONTHS[6]}人"), ("c3_jul", f"{fmt(MONTHS[7])}人"), ("c3_aug", f"{fmt(MONTHS[8])}人"),
           ("c3_wit", "17万5千人"), ("c3_smo", "14万5千人"), ("c3_km", "900キロ"), ("c3_82", "82日"),
           ("c4_213", f"{FIG_ROAD // 10000}万{ihalf((FIG_ROAD % 10000) / 1000)}千人"), ("c4_27", f"{FIG_BATTLE // 10000}万{ihalf((FIG_BATTLE % 10000) / 1000)}千人"),
           ("c4_2888", f"{fmt(N_MOSCOW)}人"), ("c5_stay", f"{fmt(N_MOSCOW)}人"), ("c5_55", f"{(END_D - LEAVE).days}日間"), ("c5_82", f"{(MOSCOW - START).days}日間"),
           ("c5_1751", f"{fmt(N_RET_PRE)}人"), ("c5_1751", f"{(SNOW - LEAVE).days}日間"),
           ("c5_1137", f"{fmt(N_SNOWDAY)}人"), ("c5_sum", f"{fmt(N_BEFORE_SNOW)}人"), ("c5_sum", f"{fmt(N_OUTBOUND)}人"), ("c5_sum", f"{fmt(N_RET_PRE)}人"),
           ("c6_1137", f"{fmt(N_SNOWDAY)}人"), ("c6_ans", f"{BACK}人"), ("c6_15", f"{HZ_OUT * 100:.1f}人"), ("c6_74", f"{HZ_RET * 100:.1f}人"),
           ("c2_early", f"{(EARLIEST - START).days}日"), ("c2_median", f"{(MEDIAN_D - START).days}日後"), ("c2_median", f"{MEDIAN_D.month}月{MEDIAN_D.day}日"),
           ("c3_cross", "6月24日"), ("c3_wilna", "6月28日"), ("c3_wit", "7月28日"), ("c3_smo", "8月16日"), ("c4_moscow", "9月14日"), ("c1_snow", "11月6日"),
           ("c6_leave", "10月19日"), ("c6_q2", "12月13日"), ("c6_few2", f"{fmt(N_AFTER_SNOW)}人")]
    bad_ = [(k, s_) for k, s_ in exp if s_ not in txt(k)]
    A(f"声の数字 {len(exp)} か所が、起動時に回したくじ・図の手書きの数から計算した値と同じ: 食い違い {bad_}", not bad_)
    A(f"試算: 起動時にくじを回して numbers.md と一致を assert 済み（いなくなった {N_LOST}・雪の前 {N_BEFORE_SNOW}・行き {N_OUTBOUND}・帰りの雪の前 {N_RET_PRE}・雪の日 {N_SNOWDAY}・"
      f"モスクワ {N_MOSCOW}・戻れた {BACK}・月ごと {dict(sorted(MONTHS.items()))}・1日あたり {HZ_OUT:.2%}／{HZ_RET:.2%}）",
      (N_LOST, N_BEFORE_SNOW, N_OUTBOUND, N_RET_PRE, N_SNOWDAY, N_MOSCOW, BACK) == (9958, 8863, 7112, 1751, 1137, 2888, 42))
    # ---- 絵は声より先に・答えは声に合わせて ----
    rows_, bad = lk.visual_lag(ALL_CUES, tl)
    lk.write_visual_lag_md(OUT / "visual_lag.md", rows_, bad)
    A(f"visual_lag: 合図 {len(rows_)} 件・枠が声の0.5秒前までにそろわないもの {len(bad)} 件 {[b[0] for b in bad[:4]]}", not bad)
    sp = lk.value_spoilers(ALL_CUES, tl)
    A(f"答えの数字が声より先に出る: {len(sp)} 件 {[s_[0] for s_ in sp[:3]]}", not sp)
    short_sc, mid_sc = pace_problems()
    A(f"場面の長さ: どの場面も {SCENE_MIN:.0f}秒以上（短い場面 {short_sc}）・最短 {min(t1_ - t0_ for _n, t0_, t1_, *_r in SCENES):.1f}秒", not short_sc)
    A(f"場面の切りかえ: 文の途中で場面が替わらない（{mid_sc[:3]}）", not mid_sc)
    gl, gt = [], []
    ln_ids = [it.id for it in its]
    for nm_, t0_, _t1, *_r in SCENES:
        k_ = _key_of(nm_) if nm_ not in ("open", "end") else None
        if not k_ or k_ not in ANCH or not k_.startswith(TRIAL_CH):
            continue
        li = ln_ids.index(ID[k_])
        lead_, tail_ = (0.6, 0.4) if k_.startswith("c0_") else (0.7, 0.6)
        if S(ID[k_]) - t0_ < lead_ - 0.011:
            gl.append((nm_, round(S(ID[k_]) - t0_, 2)))
        if li > 0 and t0_ - E(ln_ids[li - 1]) < tail_ - 0.011:
            gt.append((nm_, round(t0_ - E(ln_ids[li - 1]), 2)))
    A(f"場面の切りかえ: 切替→声は 0.7秒以上（冒頭 0.6）・声の終わり→切替は 0.6秒以上（冒頭 0.4）: 足りない {gl[:3]} {gt[:3]}", not gl and not gt)
    A(f"章カード: 文字数÷8＋1秒 以上出る（{[(n, round(len(''.join(v)) / 8 + 1, 1), round(CARD_HOLD[n], 1)) for n, v in CARD_BY_N.items()]}）",
      all(CARD_HOLD[n] - 0.4 >= len("".join(v)) / 8 + 1 for n, v in CARD_BY_N.items()))
    A(f"章カード: 章見出しは7字まで（{[(n, [len(s_) for s_ in v]) for n, v in CARD_BY_N.items()]}）", all(len(s_) <= 7 for v in CARD_BY_N.values() for s_ in v))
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
    # ---- ミナールの図: 帰りの帯は試し2の答えまで出さない ----
    dark = {n_: minard_dark_fraction(n_) for n_ in MINARD_BOX}
    print("  切り出しの黒い画素の割合:", {k: f"{v:.2%}" for k, v in dark.items()})
    A(f"ミナールの図: 帰りの黒い帯が入る切り出しは ret_band だけ（黒い画素 {', '.join(f'{k} {v:.1%}' for k, v in dark.items())}）・ret_band 以外は 1.5%未満",
      all(v < 0.015 for k, v in dark.items() if k != "ret_band") and dark["ret_band"] > 0.03)
    xs_ret = MINARD_BOX["ret_band"][0]
    A(f"ミナールの図: ret_band は x {xs_ret} 以降だけ（帰りの帯の終わり 4.000・8.000・10.000 は枠の外 x<880）", xs_ret >= 880)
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
        A(f"冒頭: 声は0.5秒から「{txt('c0_q')[:6]}」（{S('c0_0'):.1f}秒）・最初の文は12秒以内に終わる（台本の1文目が長くなった）（{E('c0_0'):.1f}秒）", ID["c0_q"] == "c0_0" and E("c0_0") < 12.0)
        # 答え・数の札は、その数を言う声の文の頭の 0.3秒前より早く出さない
        tokens = [("8,863人", "c2_8863"), ("4日後", "c2_early"), ("36日後", "c2_median"), ("4,564人", "c3_jul"), ("1,211人", "c3_aug"), ("21万3千人", "c4_213"),
                  ("2万7千人", "c4_27"), ("2,888人", "c4_2888"), ("1,751人", "c5_1751"), ("1,137人", "c5_1137"), ("7,112人", "c5_sum"),
                  ("42人", "c6_ans"), ("1.5人", "c6_15"), ("1,095人", "c6_few2"), ("7.4人", "c6_74"), ("−11度", "c6_m11"), ("−26度", "c6_m26"), ("−38度", "c6_m38"),
                  ("10人に9人", "c2_8863")]
        for tok, key in tokens:
            n_ = LINES[ID[key]][0]
            fr_ch = [f for f in frames if S(f"ch{n_}") <= f[0]]
            ft = first_seen(fr_ch, lambda s_, e, tok=tok: tok in s_ and not s_.startswith("字幕: "))
            lim = S(ID[key]) - 0.3
            A(f"画面の「{tok}」は声の文（{key}）の頭 {S(ID[key]):.1f}秒の 0.3秒前より早く出ない（初出 {ft if ft is None else round(ft, 2)}秒）", ft is not None and ft >= lim)
        # 三択の答えの前に、答えの札（約9人・約8倍・約5倍・約40人）の赤丸は出さない（札は三択として前から出る）。答えの数を別の文字では出さない
        for tok, key, n_ in (("8,863人", "c2_ans", 2), ("21万3千人", "c4_ans", 4), ("7.4人", "c5_ans", 5), ("42人", "c6_q2", 6)):
            early = sorted({e[0] for t_, e in allt if S(f"ch{n_}") <= t_ < S(ID[key]) - 0.3 and tok in e[0] and not e[0].startswith("字幕: ")})
            A(f"答えの前（{key} {_ts(S(ID[key]))} より前）に、答えの数「{tok}」を出さない: {early}", not early)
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
        bad_words = sorted({e[0] for t_, e in allt if not e[0].startswith("字幕: ") and any(w in e[0] for w in ("襲", "血", "殺", "倒れ", "死", "全滅", "犠牲", "戦死"))})
        A(f"画面の札・図に「襲」「血」「殺」「倒れ」「死」「全滅」「犠牲」の文字を出さない（字幕は台本のまま）: {bad_words}", not bad_words)
        _cl = _check_long_mod()
        short_t = _cl.short_texts(frames) if _cl else []
        for a_, b_, s_, need_ in short_t[:16]:
            print(f"  札の表示時間 {_ts(a_)}〜{_ts(b_)} {b_ - a_:.1f}秒／要 {need_:.1f}秒 「{s_[:30]}」")
        A(f"札の表示時間: 画面の文字は「文字数÷8＋1秒」以上出る（字幕・カウンターは除く）: 足りない {len(short_t)} 件", not short_t)
        labs = {e[0] for t_, e in allt}
        units = sorted(u_ for u_ in ("/1万人", "/本隊1万人", "/100人・1日") if u_ in labs)
        A(f"分母の札（/1万人・/本隊1万人・/100人・1日）が出る: {units}", units == ["/100人・1日", "/1万人", "/本隊1万人"])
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
        A("終了画面は登録の札だけ（答えのまとめは締めの画面 c7_close へ移した）", "チャンネル登録・高評価" in n_end and not any(r[1] in n_end for r in end_rows()))
        n_cl = {e[0] for f in frames if abs(f[0] - (Ek("c7_sub") - 0.5)) < 0.13 for e in f[1]}
        n_ch = {e[0] for f in frames if abs(f[0] - (Ek("c7_ch") - 0.5)) < 0.13 for e in f[1]}
        A("締めの画面: チャンネル名の札（c7_close）と登録の札（c7_sub）が、1画面に1つずつ出る", "めでたしかめ" in n_ch and "チャンネル登録" in n_cl and "チャンネル登録" not in n_ch)
    if frames is not None:
        bad_p, ok_p, subs_p = parts_check()
        for sc, t0, t1, lab, plab, n, _r in bad_p[:12]:
            print(f"  部品の重なり {sc} {_ts(t0)}〜{_ts(t1)} 「{lab[:20]}」×{plab} {n}画素")
        A(f"絵の部品と札・文字の重なり: 意図しない重なり {len(bad_p)} 件（意図した重ね {len(ok_p)} 件は overlap_parts.md に理由つき）", not bad_p)
        A(f"字幕の箱が画面（x 0〜1920・y 〜1080）からはみ出さない: {len(subs_p)} 件", not subs_p)
        A(f"兵の画像: 人は sims/napoleon_sprites/soldier.png だけ（兵の描画 {SOLD_STAT['n']} 回・すべて画像から）", SOLD_STAT["n"] > 0)
        if "--no-ovstills" not in sys.argv:
            overlap_stills(bad_p)
    flat_ = [(n_, float(v), float(e), tol) for n_, v, e, tol in checks]
    check_answers(flat_)
    print(f"場面の照合 {len(flat_)} 件 OK" + (f"（注意 {len(WARNS)} 件）" if WARNS else ""))
    return len(flat_)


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
    rows = ["## 0 声に渡した文（読みの補正つき。sims/hatsuhinode-long.py --voicemd が出力）"]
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



WATCH = ["中央値", "本隊", "隊列", "冬将軍", "ミナール", "ヴィルナ", "ヴィテプスク", "スモレンスク", "ベレジナ", "ボロジノ", "コサック", "赤痢", "補給", "国境", "戻れ", "行き", "帰り", "モスクワ", "コヴノ", "チフス"]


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



def rd(scene_name, own_t, d):
    return max(SC_START[scene_name] + SC_DELAY + SC_IN, own_t + d)



OVERLAP_OK = [("route", r"^(コヴノ|ヴィルナ|ヴィテプスク|スモレンスク|ドロゴブージ|ヴャジマ|モジャイスク|モスクワ|ベレジナ川|ボロジノ)$", "町の札に地の色の箱を敷いてある")]


def _rect_inter(a, b):
    w_ = min(a[2], b[2]) - max(a[0], b[0])
    h_ = min(a[3], b[3]) - max(a[1], b[1])
    return (w_ * h_) if (w_ > 0 and h_ > 0) else 0.0


def _hit(card, part):
    """札・文字の四角 card=(x0,y0,x1,y1) と部品の重なり（画素数。0 なら重ならない）。画像の部品は透明でない画素だけ数える"""
    k = part["kind"]
    if "circle" in part:
        cx, cy, r = part["circle"]
        nx, ny = min(max(cx, card[0]), card[2]), min(max(cy, card[1]), card[3])
        if (nx - cx) ** 2 + (ny - cy) ** 2 < r * r:
            return max(1.0, _rect_inter(card, (cx - r, cy - r, cx + r, cy + r)))
        return 0.0
    rx = part["rect"]
    if _rect_inter(card, rx) <= 0:
        return 0.0
    if k == "soldier":
        x0, y0 = int(round(rx[0])), int(round(rx[1]))
        m = _spr_mask(part["spr"], rx[2] - rx[0], rx[3] - rx[1])
        h_, w_ = m.shape
        ax0, ay0 = max(int(card[0]), x0), max(int(card[1]), y0)
        ax1, ay1 = min(int(card[2]), x0 + w_), min(int(card[3]), y0 + h_)
        if ax1 <= ax0 or ay1 <= ay0:
            return 0.0
        return float(m[ay0 - y0:ay1 - y0, ax0 - x0:ax1 - x0].sum())
    return _rect_inter(card, rx)


def _scene_at(t):
    return next((nm for nm, t0, t1, *_r in SCENES if t0 <= t < t1), "区切り")


def parts_check(step=0.25, scale=0.25):
    """全コマで、札・文字の四角と絵の部品（人型・太陽・窓・地図の印・くじの箱・棒）の重なりを調べる。字幕の箱が画面からはみ出さないかも。
    戻り値 (意図しない重なり一覧, 意図した重なり一覧, 字幕のはみ出し一覧)。out/hatsuhinode-long/overlap_parts.md に書く"""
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
          "部品: 兵の画像（透明でない画素）・町の印・赤丸・雪の印（円）・ミナールの図・1万人の印の外枠・グラフの棒・くじの箱。札（板）・図の文字・字幕の箱と比べる。", "",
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
    for p_ in d.glob("*.png"):
        p_.unlink()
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


def contrast_audit_run(min_ratio=4.5):
    """文字と、そのすぐ後ろの色のコントラスト（sims/contrast_audit.py の測り方。mp4 を使わず draw から直接描く）。out/hatsuhinode-long/contrast_audit.md"""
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


# ============================================================
# 画面の文字数の点検（--textcount）: 字幕を除く文字数と、大きい数字（高さ60px以上で数字を含む文字列）を場面ごとに数える
#   数えない: 字幕・句読点・空白・かっこ・出典の小さい表記「C. J. Minard 1869（PD）」。章カードが出ている間は、板の中の文字だけ数える
#   場面の頭の 0.5秒（切り替えのフェード）と終わりの 0.3秒は見ない。場面の中で字数がいちばん多いコマ（0.25秒刻み）を採る
# ============================================================
TC_SKIP = _re.compile(r"[\s、。，．,.・！？!?「」『』（）()\[\]〔〕\-－ー:：/／]")


TC_AXIS = _re.compile(r"[-−]?\d{1,2}月?")


TC_CHOICE = _re.compile(r"約\d+[人倍]")


QCARD = ({r[0] for rows_ in (Q_MAIN, Q_FIG, Q_RATE, Q_RET) for r in rows_}
         | {"12月13日", "国境の川に", "戻れたのは", "何人？", "雪の前の道と、", "雪のあとの道、", "どちらに備える？"})


def tc_chars(s_):
    return len(TC_SKIP.sub("", s_))


def tc_visible(fr_):
    """そのコマで見える、字幕以外の文字（label, size）。章カードが出ていれば、板の中の文字だけ"""
    ents = [e for e in fr_[1] if not e[0].startswith("字幕: ") and not e[0].startswith("C. J. Minard") and e[0] != "1869（PD）"]
    cd_ = [e for e in ents if e[0] in CARD_LINES and e[5] >= 70]
    if cd_:
        bx = (min(e[1] for e in cd_) - 60, min(e[2] for e in cd_) - 34, max(e[3] for e in cd_) + 60, max(e[4] for e in cd_) + 34)
        ents = [e for e in ents if e[1] >= bx[0] - 1 and e[3] <= bx[2] + 1 and e[2] >= bx[1] - 1 and e[4] <= bx[3] + 1]
    # 問いの札（25字まで・別に数える）、目盛り（7月・温度計の数字など、48px以下）と、分母の小さい札（/1万人 など、44px以下）は、字数に数えない（別に数える）
    return [(e[0], e[5]) for e in ents if not (TC_AXIS.fullmatch(e[0]) and e[5] <= 48) and not (e[0].startswith("/") and e[5] <= 44) and e[0] not in QCARD]


def tc_scan(frames):
    """場面ごと: (名前, t0, t1, 最多のコマの時刻, 字数, 大きい数字の数（場面中の最大）, 文字列の一覧)"""
    rows_ = []
    for nm_, t0_, t1_, *_r in SCENES:
        best = None
        ties = []
        bigmax = 0
        for fr_ in frames:
            if not (t0_ + 0.5 <= fr_[0] <= t1_ - 0.3 + 1e-6):
                continue
            vis = tc_visible(fr_)
            n_ = sum(tc_chars(s_) for s_, _z in vis)
            big = len({s_ for s_, z_ in vis if z_ >= 60 and _re.search(r"\d", s_) and not (z_ <= 72 and TC_CHOICE.fullmatch(s_))})   # 三択の札（約3人 など）は選ぶ札なので大きい数字に数えない
            bigmax = max(bigmax, big)
            if best is None or n_ > best[1]:
                best = (fr_[0], n_, [s_ for s_, _z in vis])
                ties = [best]
            elif n_ == best[1]:
                ties.append((fr_[0], n_, [s_ for s_, _z in vis]))      # 同じ字数のコマが続くなら、まん中のコマ（札のフェード・字幕の切り替わりを避ける）
        if ties:
            best = ties[len(ties) // 2]
        if best is None:
            best = (t0_, 0, [])
        rows_.append((nm_, t0_, t1_, best[0], best[1], bigmax, best[2]))
    return rows_


def tc_write(rows_, title, f_):
    import statistics
    med = statistics.median(r[4] for r in rows_)
    over = [r for r in rows_ if r[4] > 20]
    bigs = [r for r in rows_ if r[5] >= 2]
    f_.write(f"## {title}\n\n- 場面 {len(rows_)}・字幕を除く字数の中央値 {med:g}・20字超え {len(over)}・大きい数字2つ以上 {len(bigs)}\n\n")
    f_.write("| 場面 | 場面の時刻 | 最多の時刻 | 字数 | 大きい数字 | 文字列 |\n|---|---|---|---|---|---|\n")
    for nm_, t0_, t1_, tm_, n_, b_, ss_ in rows_:
        f_.write(f"| {nm_} | {_ts(t0_)}〜{_ts(t1_)} | {_ts(tm_)} | {n_}{' **超**' if n_ > 20 else ''} | {b_}{' **複**' if b_ >= 2 else ''} | {'／'.join(s_.replace(chr(10), ' ') for s_ in ss_)} |\n")
    f_.write("\n")
    return med, len(over), len(bigs)


def textcount_run(tag="before", save=True):
    frames = lk.scan_frames(draw, DUR, timeline=tl)
    (WORK / "frames.pkl").write_bytes(pickle.dumps(frames))
    rows_ = tc_scan(frames)
    d_ = OUT / "one_message"
    d_.mkdir(parents=True, exist_ok=True)
    pth = OUT / f"one_message_check_{tag}.md"
    with open(pth, "w", encoding="utf-8") as f_:
        med, no, nb = tc_write(rows_, f"{'直す前' if tag == 'before' else '直したあと'}（--textcount・偽の声 {DUR:.1f}秒）", f_)
    print(f"{tag}: 場面 {len(rows_)}・中央値 {med:g}字・20字超え {no}・大きい数字2つ以上 {nb}")
    if save:
        for nm_, t0_, t1_, tm_, n_, b_, ss_ in rows_:
            if tag != "before" or n_ > 20 or b_ >= 2:          # 直す前は 20字超え・大きい数字2つ以上の場面だけ。直したあとは全場面
                lf.still(draw, tm_, d_ / f"{tag}_{nm_}.png")
    (WORK / f"textcount_{tag}.json").write_text(json.dumps(rows_, ensure_ascii=False), encoding="utf-8")
    return rows_


def scene_main():
    OUT.mkdir(parents=True, exist_ok=True)
    WORK.mkdir(parents=True, exist_ok=True)
    args = sys.argv[1:]
    if "--motion" in args:
        sp_ = still_spans()
        print("同じ絵の長い区間: " + "、".join(f"{_ts(a_)}〜{_ts(b_)} {b_ - a_:.1f}秒" for a_, b_ in sp_[:14]))
        return
    if not any(a in args for a in ("--anchors", "--readings", "--scenecheck", "--stills", "--sheet", "--voicemd", "--contrast", "--docs", "--render", "--textcount")):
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
    if "--textcount" in args:
        textcount_run(args[args.index("--tag") + 1] if "--tag" in args else "before")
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

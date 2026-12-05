"""3倍の兵ロング「兵が3倍いれば、必ず勝てる？ 将軍1万人で確かめた」（横型ロング）— 2026-11-14 作成。
場面（描画・声の並び・照合・静止画）。作り・道具・点検は sims/hatsuhinode-long.py と同じ。

  python -X utf8 sims/sanbai-long.py --fake-voice --scenecheck     場面の照合（偽の声の長さで）
  python -X utf8 sims/sanbai-long.py --fake-voice --contrast       文字のコントラスト（--scenecheck のあと）
  python -X utf8 sims/sanbai-long.py --fake-voice --stills         要所の静止画と 480px の一覧（out/sanbai-long/stills/・stills_key_480.png）
  python -X utf8 sims/sanbai-long.py --fake-voice --stills --at 12.5,40   好きな時刻の静止画（out/sanbai-long/scene_work/）
  python -X utf8 sims/sanbai-long.py --fake-voice --sheet          本編の全場面の静止画一覧（out/sanbai-long/body_stills_480*.png）
  python -X utf8 sims/sanbai-long.py --fake-voice --anchors        合図の時刻・場面の一覧
  python -X utf8 sims/sanbai-long.py --readings                    声の読み（readings.log）
  python -X utf8 sims/sanbai-long.py --docs                        文字起こし・読み・チャプター

台本: publish/sanbai-long/narration_B.md（文は変えない）。
数字: research/sanbai/DATA.md の表A（記録の割合）と、sims/sanbai_rough.py と同じ計算（乱数の種 20261113）の1万人。起動時に out/sanbai-long/numbers.md と一致を assert する（手で書き写さない）。
絵: 人と駒は sims/sanbai_sprites の画像だけ。机・帯・グラフ・表・札はコード。駒の上の面の記号（四角に×）はコードで描く。
本番の声・mp4 の書き出しはここでは行わない（--fake-voice まで。--render は統括とユーザーのOKのあと）。
"""

import json
import math
import pickle
import random
import re as _re
import sys
from dataclasses import dataclass
from pathlib import Path

SLUG = "sanbai-long"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / SLUG
RES = ROOT / "research" / "sanbai"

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
# 枠（グラフ・帯・地図・表）が出そろうのに時間がかかる図は 1.05秒前から出す
TRIAL_LEAD_KEY = {k_: 1.05 for k_ in (
    "c1_graph", "c1_rank", "c1_med", "c1_best", "c1_ten", "c2_cmp", "c2_ans", "c2_best", "c3_pick", "c3_ans", "c3_77", "c3_first", "c4_36", "c4_ans", "c4_73")}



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
# 場面の合図（文の一部で探す。見つからなければ止める）
# ============================================================

# ============================================================
# 場面の合図（文の一部で探す。見つからなければ止める）
# ============================================================
from long_bgm import bgm_track as _bgm  # noqa: E402  めでたしかめのロングの標準BGM（カスミソウ）


ANCH = {
    # 0 兵が3倍いれば、必ず勝てる？
    "c0_q": (0, "必ず勝てるのでしょうか"), "c0_say": (0, "攻めるなら、相手の3倍"), "c0_you": (0, "あなたは、いつも"), "c0_w1": (0, "最初の戦いは、勝ちました"),
    "c0_w2": (0, "次の戦いも、勝ちました"), "c0_when": (0, "では、初めて負けるのは"), "c0_comp": (0, "コンピューターの中に"), "c0_half": (0, "長く勝ち続けた将軍もいました"),
    "c0_later": (0, "あなたの予想と"), "c0_use": (0, "記録の話をします"), "c0_era": (0, "もとにしたのは"), "c0_650": (0, "およそ"),
    "c0_div": (0, "記録の中心は"), "c0_ratio": (0, "何倍いたかで"), "c0_win": (0, "勝ちと数えます"),
    # 1 同じくらいの兵で攻めたら、勝てる？
    "c1_q": (1, "最初の問いです"), "c1_def": (1, "同じくらいと呼びます"), "c1_guess": (1, "三つから、一つ選んでみてください"), "c1_ans": (1, "答えです。記録では"),
    "c1_few": (1, "少しだけ多いです"), "c1_less": (1, "相手より少ない兵で"), "c1_view": (1, "勝てそうな時を選んで"), "c1_view2": (1, "この先の数字も"),
    "c1_gen": (1, "同じくらいの兵で攻め続ける、将軍を考えます"), "c1_calc": (1, "計算の中だけの人"), "c1_pick": (1, "くじを1本引きます"), "c1_57": (1, "が当たりです"),
    "c1_hitwin": (1, "当たりなら勝ち、外れなら負けです"), "c1_same": (1, "毎回同じです"), "c1_lose": (1, "負けたら、その将軍の戦いは"), "c1_note": (1, "書きとめます"),
    "c1_many": (1, "くじの運がちがう"), "c1_graph": (1, "結果を、グラフにします"), "c1_axes": (1, "横は、何戦目で初めて負けたか"), "c1_rank": (1, "早い順に並べます"),
    "c1_med": (1, "答えです。同じくらいの兵で攻め続けた"), "c1_half": (1, "つまり、1万人のうち半分は"), "c1_worst": (1, "くじの外れは43本"),
    "c1_best": (1, "いちばん長く勝ち続けた将軍は"), "c1_lucky": (1, "いちばん運のよかった1人"), "c1_ten": (1, "10連勝以上できた将軍は"), "c1_found": (1, "分かったことです"),
    # 2 3倍にしたら、初めて負けるのは何戦目？
    "c2_q": (2, "の問いです"), "c2_all": (2, "ひとまとめに数えます"), "c2_74": (2, "攻めた側が、100回に"), "c2_think": (2, "相手の3倍いれば"), "c2_guess": (2, "三つから、一つ選んでみてください"),
    "c2_how": (2, "やり方は、同じです"), "c2_ten": (2, "将軍は、1万人です"), "c2_ans": (2, "答えです。3倍以上の兵で攻め続けた"), "c2_26": (2, "26人"),
    "c2_best": (2, "いちばん長く勝ち続けた将軍は"), "c2_ten2": (2, "10連勝以上しました"), "c2_why": (2, "なぜ、半分の将軍が"), "c2_quarter": (2, "4回に1回ほどは負けています"), "c2_1": (2, "1回ごとの勝ちやすさです"),
    "c2_100": (2, "100人の将軍がいたとします"), "c2_steps": (2, "1戦目のあと、残るのは"), "c2_half": (2, "もう、半分を下まわりました"), "c2_cmp": (2, "並べてみます"),
    "c2_one": (2, "1戦しか増えませんでした"), "c2_other": (2, "勝ち負けは、兵の数だけでは決まりません"), "c2_lab": (2, "この記録をまとめた研究所は"), "c2_found": (2, "分かったことです"),
    # 3 2倍台と3倍以上で、ちがいはある？
    "c3_q": (3, "の問いです"), "c3_def": (3, "2倍台と呼びます"), "c3_think": (3, "勝ち続けられる長さは"), "c3_pick": (3, "二つから、一つ選んでみてください"),
    "c3_gen": (3, "2倍台の将軍も、同じやり方で"), "c3_ans": (3, "答えです。2倍台の将軍も"), "c3_77": (3, "2倍台の記録では"), "c3_74": (3, "3倍以上は、100回に"),
    "c3_first": (3, "1戦目で負ける将軍は"), "c3_streak": (3, "いちばん長い連勝は、2倍台が"), "c3_luck": (3, "ゆれやすい数字です"), "c3_diff": (3, "100回に3回です"),
    "c3_weak": (3, "3倍以上のほうが弱い"), "c3_found": (3, "分かったことです"),
    # 4 何倍の兵がいれば、負けなくなる？
    "c4_q": (4, "の問いです"), "c4_think": (4, "兵をもっと増やすと"), "c4_36": (4, "3倍から6倍までは"), "c4_low": (4, "大きくは変わりません"),
    "c4_68": (4, "の戦いだけを取り出すと、どうでしょうか"), "c4_q68": (4, "中央値で何戦目でしょうか"), "c4_pick": (4, "三つから、一つ選んでみてください"), "c4_ans": (4, "答えです。"),
    "c4_17": (4, "{17回"), "c4_88": (4, "割合にすると"), "c4_guide": (4, "目安です"), "c4_12": (4, "{12人"), "c4_73": (4, "{73連勝"), "c4_28": (4, "{28人"),
    "c4_8": (4, "以上だけを取り出すと"), "c4_22": (4, "あります"), "c4_all": (4, "とも、攻めた側が勝っていました"), "c4_none": (4, "負けの記録が1つもない"),
    "c4_just": (4, "ただ、記録は"), "c4_23": (4, "23回目"), "c4_found": (4, "分かったことです"),
    # 5 まとめ
    "c5_a": (5, "1回の戦いなら"), "c5_a2": (5, "勝ち続けようとすると"), "c5_b": (5, "負けが消えたのは"), "c5_c": (5, "あなたが将軍なら"), "c5_ch": (5, "このチャンネルでは"), "c5_sub": (5, "チャンネル登録してもらえると"),
}


def _find(n, sub):
    hits = [lid for lid, (cn, txt) in LINES.items() if cn == n and sub in txt]
    if len(hits) != 1:
        raise SystemExit(f"台本の手がかり「{sub}」が 第{n}章で {len(hits)} 件（1件だけのはず）。narration_B.md が変わったら ANCH を直してください")
    return hits[0]


ID = {k: _find(*v) for k, v in ANCH.items()}

# ---- 場面の並び（名前, 始まり, 描く関数の名前）。始まり: 合図のキー＝その文の頭の前 ／ "ch:N"＝章カードのあと ／ "z:キー"＝0章 ／ "zero"・"end" ----
SC_TABLE = [
    ("open", "zero", "sc_open"), ("c0_you", "z:c0_you", "sc_c0_you"), ("c0_war", "z:c0_w1", "sc_c0_war"), ("c0_comp", "z:c0_comp", "sc_c0_comp"),
    ("c0_half", "z:c0_half", "sc_c0_half"), ("c0_later", "z:c0_later", "sc_c0_later"), ("c0_use", "z:c0_use", "sc_c0_use"), ("c0_era", "z:c0_era", "sc_c0_era"),
    ("c0_650", "z:c0_650", "sc_c0_650"), ("c0_div", "z:c0_div", "sc_c0_div"), ("c0_ratio", "z:c0_ratio", "sc_c0_ratio"), ("c0_win", "z:c0_win", "sc_c0_win"),
    ("c1_a", "ch:1", "sc_c1_a"), ("c1_def", "c1_def", "sc_c1_def"), ("c1_ans", "c1_ans", "sc_c1_ans"), ("c1_less", "c1_less", "sc_c1_less"),
    ("c1_view", "c1_view", "sc_c1_view"), ("c1_gen", "c1_gen", "sc_c1_gen"), ("c1_lot", "c1_pick", "sc_c1_lot"), ("c1_same", "c1_same", "sc_c1_same"),
    ("c1_lose", "c1_lose", "sc_c1_lose"), ("c1_many", "c1_many", "sc_c1_many"), ("c1_graph", "c1_graph", "sc_c1_graph"), ("c1_rank", "c1_rank", "sc_c1_rank"),
    ("c1_hist", "c1_med", "sc_c1_hist"), ("c1_worst", "c1_worst", "sc_c1_worst"), ("c1_best", "c1_best", "sc_c1_best"), ("c1_lucky", "c1_lucky", "sc_c1_lucky"),
    ("c1_ten", "c1_ten", "sc_c1_ten"), ("c1_found", "c1_found", "sc_c1_found"),
    ("c2_a", "ch:2", "sc_c2_a"), ("c2_all", "c2_all", "sc_c2_all"), ("c2_think", "c2_think", "sc_c2_think"), ("c2_lot", "c2_how", "sc_c2_lot"),
    ("c2_ans", "c2_ans", "sc_c2_ans"), ("c2_26", "c2_26", "sc_c2_26"), ("c2_best", "c2_best", "sc_c2_best"), ("c2_74", "c2_74", "sc_c2_74"), ("c2_why", "c2_why", "sc_c2_why"),
    ("c2_100", "c2_100", "sc_c2_100"), ("c2_steps", "c2_steps", "sc_c2_steps"), ("c2_cmp", "c2_cmp", "sc_c2_cmp"), ("c2_other", "c2_other", "sc_c2_other"),
    ("c2_found", "c2_found", "sc_c2_found"),
    ("c3_a", "ch:3", "sc_c3_a"), ("c3_def", "c3_def", "sc_c3_def"), ("c3_think", "c3_think", "sc_c3_think"), ("c3_pick", "c3_pick", "sc_c3_pick"),
    ("c3_gen", "c3_gen", "sc_c3_gen"), ("c3_ans", "c3_ans", "sc_c3_ans"), ("c3_bars", "c3_77", "sc_c3_bars"), ("c3_tbl", "c3_first", "sc_c3_tbl"),
    ("c3_luck", "c3_luck", "sc_c3_luck"), ("c3_diff", "c3_diff", "sc_c3_diff"), ("c3_weak", "c3_weak", "sc_c3_weak"), ("c3_found", "c3_found", "sc_c3_found"),
    ("c4_a", "ch:4", "sc_c4_a"), ("c4_think", "c4_think", "sc_c4_think"), ("c4_36", "c4_36", "sc_c4_36"), ("c4_68", "c4_68", "sc_c4_68"),
    ("c4_ans", "c4_ans", "sc_c4_ans"), ("c4_17", "c4_17", "sc_c4_17"), ("c4_12", "c4_12", "sc_c4_12"), ("c4_73", "c4_73", "sc_c4_73"),
    ("c4_8", "c4_8", "sc_c4_8"), ("c4_all", "c4_all", "sc_c4_all"), ("c4_just", "c4_just", "sc_c4_just"), ("c4_found", "c4_found", "sc_c4_found"),
    ("c5_a", "ch:5", "sc_c5_a"), ("c5_b", "c5_b", "sc_c5_b"), ("c5_c", "c5_c", "sc_c5_c"), ("c5_close", "c5_ch", "sc_c5_close"), ("end", "end", "sc_end"),
]

# ---- 場面の切りかえの間: 場面の最初の文の前の間を 1.05秒以上にする（0章は足さない）----
SCENE_GAP = 1.05
SCENE_KEYS = [k for _n, k, _f in SC_TABLE if k in ANCH]
# 文のあとの間を、札・図を読みきれる長さまでのばす（手がかり: 秒）。札は「文字数÷8＋1秒」以上出す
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
LAST_KEY = "c5_sub"
T_ES = Ek(LAST_KEY) + 0.5

# ============================================================
# データ（sims/sanbai_rough.py と同じ計算。乱数の種 20261113。手で書き写さない）
# ============================================================
from collections import Counter as _Counter  # noqa: E402
from scipy import ndimage as _ndi  # noqa: E402

N_SHOGUN = 10000
SEED = 20261113
DATA_MD = ROOT / "research" / "sanbai" / "DATA.md"


def _load_table_a():
    """research/sanbai/DATA.md の「表A: 全件」の行 (下限, 上限, 攻め側の勝ち%, 例数)"""
    rows, on = [], False
    for ln in DATA_MD.read_text(encoding="utf-8").splitlines():
        if ln.startswith("### 表A"):
            on = True
            continue
        if on and ln.startswith("### "):
            break
        m = _re.match(r"^\|\s*([\d.]+)〜([\d.]+)\s*\|\s*(\d+)%\s*\|\s*(\d+)\s*\|", ln) if on else None
        if m:
            rows.append((float(m.group(1)), float(m.group(2)), int(m.group(3)), int(m.group(4))))
    return rows


ROWS_A = _load_table_a()
assert len(ROWS_A) == 11 and sum(r_[3] for r_ in ROWS_A) == 651, f"表Aの読み込みが想定と違う: {len(ROWS_A)}行"


def _bundle(lo, hi):
    rs = [r_ for r_ in ROWS_A if r_[0] >= lo and r_[1] <= hi]
    n = sum(r_[3] for r_ in rs)
    w = sum(r_[2] / 100 * r_[3] for r_ in rs)
    return w / n, n


# 名前 → (下限, 上限)。sanbai_rough.py の BINS と同じ順（乱数を使う順を変えない）。「3〜6倍」は記録の割合だけ（1万人の計算はしない）
BINS = [("1倍未満", 0, 0.999), ("1〜2倍", 1.0, 1.999), ("2〜3倍", 2.0, 2.999), ("3倍以上", 3.0, 99), ("6〜8倍", 6.0, 7.99), ("8倍以上", 8.0, 99)]
REC = {nm_: _bundle(lo_, hi_) for nm_, lo_, hi_ in BINS}
REC["3〜6倍"] = _bundle(3.0, 5.99)
PCT = {k_: ihalf(v_[0] * 100) for k_, v_ in REC.items()}
NREC = {k_: v_[1] for k_, v_ in REC.items()}
assert (PCT["1倍未満"], PCT["1〜2倍"], PCT["2〜3倍"], PCT["3倍以上"], PCT["3〜6倍"], PCT["6〜8倍"], PCT["8倍以上"]) == (40, 57, 77, 74, 69, 88, 100)
assert (NREC["1倍未満"], NREC["1〜2倍"], NREC["2〜3倍"], NREC["3倍以上"], NREC["3〜6倍"], NREC["6〜8倍"], NREC["8倍以上"]) == (86, 273, 109, 183, 144, 17, 22)


def _simulate():
    cache = OUT / "sim_cache_sanbai.pkl"
    st = DATA_MD.stat()
    key = (st.st_mtime_ns, st.st_size, SEED, N_SHOGUN, 3)
    if cache.exists():
        try:
            k_, res_ = pickle.loads(cache.read_bytes())
            if k_ == key:
                return res_
        except Exception:
            pass
    random.seed(SEED)
    res = {}
    for nm_, _lo, _hi in BINS:                      # sanbai_rough.py と同じ並び・同じ乱数の使い方
        p = REC[nm_][0]
        first = []
        for _ in range(N_SHOGUN):
            k = 1
            while random.random() < p and k < 1000:
                k += 1
            first.append(k)
        res[nm_] = first
    OUT.mkdir(parents=True, exist_ok=True)
    cache.write_bytes(pickle.dumps((key, res)))
    return res


_FIRST = _simulate()
SIM = {}
for _nm in _FIRST:
    _f = sorted(_FIRST[_nm])
    SIM[_nm] = dict(med=_f[N_SHOGUN // 2], first1=sum(x == 1 for x in _FIRST[_nm]), ten=sum(x >= 11 for x in _FIRST[_nm]),
                    best=(max(_FIRST[_nm]) - 1 if max(_FIRST[_nm]) < 1000 else None), hist=_Counter(_FIRST[_nm]), first=_FIRST[_nm])


def _load_numbers_md():
    """out/sanbai-long/numbers.md の表と「1戦ごとに残る将軍」を読む"""
    rows, surv = {}, {}
    for ln in (OUT / "numbers.md").read_text(encoding="utf-8").splitlines():
        if ln.startswith("| ") and ln.count("|") >= 8:
            c = [x.strip() for x in ln.strip().strip("|").split("|")]
            if c[0] in SIM:
                rows[c[0]] = dict(pct=int(c[1].rstrip("%")), n=int(c[2]), med=int(c[3].replace("戦目", "")), first1=int(c[4]), ten=int(c[5]),
                                  best=None if "負けなし" in c[6] else int(c[6].replace("連勝", "")))
        elif ln.startswith("- ") and "戦目のあと" in ln:
            nm_ = ln[2:].split(":")[0]
            surv[nm_] = [int(x) for x in _re.findall(r"戦目のあと (\d+)人", ln)]
    return rows, surv


_NM, _SURV = _load_numbers_md()
assert len(_NM) == 6 and len(_SURV) == 2, f"numbers.md から読めた行が足りない: {len(_NM)} {len(_SURV)}"
for _n, _r in _NM.items():
    for _k in ("med", "first1", "ten", "best"):
        assert SIM[_n][_k] == _r[_k], f"numbers.md と計算が食い違う: {_n} {_k} 表 {_r[_k]} ／ 計算 {SIM[_n][_k]}"
    assert PCT[_n] == _r["pct"] and NREC[_n] == _r["n"], f"numbers.md と表Aの束ねが食い違う: {_n}"
SURV3 = {nm_: [sum(x > k for x in _FIRST[nm_]) for k in (1, 2, 3)] for nm_ in ("1〜2倍", "3倍以上")}
for _n in SURV3:
    assert SURV3[_n] == _SURV[_n], f"numbers.md の残る将軍と食い違う: {_n} {SURV3[_n]} {_SURV[_n]}"
LADDER = [ihalf(v_ / 100) for v_ in SURV3["3倍以上"]]                 # 100人あたりの残る将軍（1万人の計算から）
assert LADDER == [74, 55, 42]
assert (SIM["1〜2倍"]["med"], SIM["3倍以上"]["med"], SIM["2〜3倍"]["med"], SIM["6〜8倍"]["med"]) == (2, 3, 3, 6)
assert (SIM["1〜2倍"]["first1"], SIM["3倍以上"]["first1"], SIM["2〜3倍"]["first1"], SIM["6〜8倍"]["first1"]) == (4341, 2572, 2333, 1209)
assert (SIM["1〜2倍"]["best"], SIM["3倍以上"]["best"], SIM["2〜3倍"]["best"], SIM["6〜8倍"]["best"]) == (15, 28, 34, 73)
assert (SIM["1〜2倍"]["ten"], SIM["3倍以上"]["ten"], SIM["6〜8倍"]["ten"]) == (41, 518, 2757)
assert SIM["8倍以上"]["first1"] == 0 and SIM["8倍以上"]["best"] is None
S_SAME, S_3UP, S_2X, S_68, S_8UP = SIM["1〜2倍"], SIM["3倍以上"], SIM["2〜3倍"], SIM["6〜8倍"], SIM["8倍以上"]
VMAX = 4500           # グラフの縦軸（将軍の数）は全部の図で同じ

# ============================================================
# 見た目（共通の道具）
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


# ---- 章カード（平たい板・問いの番号は黄色）----
CARD_BY_N = {1: ["問い1", "同じくらいの兵で攻めたら、勝てる？"], 2: ["問い2", "3倍にしたら、何戦目？"], 3: ["問い3", "2倍台と3倍以上で、ちがいはある？"],
             4: ["問い4", "何倍なら、負けなくなる？"], 5: ["まとめ"]}
CARD_LINES = {s_ for v in CARD_BY_N.values() for s_ in v}
CARD_HOLD = {n: max(3.0, len("".join(v)) / 8 + 1 + 0.4) for n, v in CARD_BY_N.items()}
T_TITLE = {n: CARD_HOLD[n] + 0.2 for n in CARD_BY_N}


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
            ctx.translate(960, 440)
            ctx.scale(sc, sc)
            panel(ctx, rr, 0, 0, a=a, pad=(60, 34), border=YEL)
            ctx.restore()


def ch_start(n):
    return S(f"ch{n}")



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
# 机・板・駒・将軍・くじの箱（絵の部品は sims/sanbai_sprites の画像だけ。人と駒をコードの図形で組み立てない）
# ============================================================
INK = "#1a1a2e"
WOOD, WOOD2, PAPER = "#8c5c37", "#7b4d2c", "#f2e7ca"
PAPER_PTS = [(160, 66), (1760, 66), (1866, 912), (54, 912)]
WINC, LOSEC = "#2f9e5a", "#b03a3a"


def _poly(ctx, pts, dx=0, dy=0):
    ctx.move_to(pts[0][0] + dx, pts[0][1] + dy)
    for p_ in pts[1:]:
        ctx.line_to(p_[0] + dx, p_[1] + dy)
    ctx.close_path()


def wood_bg(ctx):
    rect(ctx, WOOD, 0, 0, W_, H_)
    tset(ctx, WOOD2, 0.55)
    ctx.set_line_width(4)
    for k in range(0, H_ + 60, 58):
        ctx.move_to(0, k + (k * 7) % 17)
        ctx.curve_to(600, k + 9, 1300, k - 9 + (k * 3) % 11, W_, k + (k * 5) % 13)
        ctx.stroke()
    ctx.set_source(lin(0, 0, 0, H_, [(0, "#000000", 0.20), (0.12, "#000000", 0.0), (0.88, "#000000", 0.0), (1, "#000000", 0.24)]))
    ctx.rectangle(0, 0, W_, H_)
    ctx.fill()


def desk(ctx, t):
    """作戦の机（上から見下ろす・奥の辺を少し短くした台形の紙。方眼とゆるい等高線だけ。地図に見える形は描かない）"""
    wood_bg(ctx)
    tset(ctx, "#000000", 0.28)
    _poly(ctx, PAPER_PTS, 10, 12)
    ctx.fill()
    tset(ctx, PAPER)
    _poly(ctx, PAPER_PTS)
    ctx.fill()
    ctx.save()
    _poly(ctx, PAPER_PTS)
    ctx.clip()
    tset(ctx, "#ddd0ac", 0.9)
    ctx.set_line_width(2)
    for i in range(0, 25):
        u = i / 24
        ctx.move_to(lerp(160, 1760, u), 66)
        ctx.line_to(lerp(54, 1866, u), 912)
        ctx.stroke()
    for j in range(0, 13):
        y = 66 + j * 70.5
        ctx.move_to(0, y)
        ctx.line_to(W_, y)
        ctx.stroke()
    tset(ctx, "#cbb98c", 0.85)
    ctx.set_line_width(4)
    ctx.move_to(60, 250)
    ctx.curve_to(500, 120, 900, 380, 1500, 200)
    ctx.curve_to(1700, 150, 1820, 260, 1900, 240)
    ctx.stroke()
    ctx.move_to(60, 520)
    ctx.curve_to(400, 440, 800, 660, 1250, 560)
    ctx.curve_to(1550, 500, 1700, 640, 1900, 590)
    ctx.stroke()
    ctx.move_to(60, 800)
    ctx.curve_to(520, 720, 1000, 860, 1900, 790)
    ctx.stroke()
    tset(ctx, "#cbb98c", 0.9)
    ctx.set_line_width(5)
    ctx.set_dash([26, 18])
    ctx.move_to(300, 912)
    ctx.curve_to(520, 700, 640, 560, 520, 66)       # 名もない道の線1本
    ctx.stroke()
    ctx.set_dash([])
    ctx.restore()


def card_scene(ctx, t, y0=40, y1=900, x0=110, x1=1810):
    wood_bg(ctx)
    tset(ctx, "#000000", 0.28)
    rrect(ctx, x0 + 8, y0 + 12, x1 - x0, y1 - y0, 26)
    ctx.fill()
    chart_card(ctx, x0, y0, x1, y1)


_SPR_DIR = ROOT / "sims" / "sanbai_sprites"
SPR_KINDS = {"koma_blue": "koma", "koma_red2": "koma", "shogun_bust": "bust", "shogun_stand2": "stand", "kuji_box": "kuji"}
_SPRITES = {}
_SBUF = {}
_SMASK = {}


def _spr(name):
    if name not in _SPRITES:
        im = Image.open(_SPR_DIR / f"{name}.png").convert("RGBA")
        _SPRITES[name] = im.crop(im.getbbox())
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


def _ratio(name):
    im = _spr(name)
    return im.height / im.width


def sprite(ctx, name, x, y, w, a=1.0, anchor="c", label="", clip_frac=None):
    """画像を幅 w で描く。anchor: 'c'＝中心が (x, y)／'b'＝足もと中央が (x, y)。戻り値 (x0, y0, x1, y1)"""
    surf, _b, sw, sh = _ssurf(name, w)
    x0 = x - sw / 2
    y0 = y - sh / 2 if anchor == "c" else y - sh
    if a <= 0.003:
        return (x0, y0, x0 + sw, y0 + sh)
    _rec(ctx, SPR_KINDS[name], label or name, x0, y0, x0 + sw, y0 + sh, a=a, spr=name)
    ctx.save()
    if clip_frac is not None:
        ctx.rectangle(x0, y0, sw * clip_frac, sh)
        ctx.clip()
    ctx.set_source_surface(surf, x0, y0)
    ctx.paint_with_alpha(a)
    ctx.restore()
    return (x0, y0, x0 + sw, y0 + sh)


def _face(name):
    """駒の上の面（明るい平行四辺形）の4つの角を、画像の中の割合で返す: 上A・右B・下C・左D"""
    im = _spr(name)
    arr = np.array(im).astype(int)
    h, w = arr.shape[:2]
    c = arr[int(h * 0.30), int(w * 0.5), :3]
    m = (np.abs(arr[..., :3] - c).sum(axis=2) < 70) & (arr[..., 3] > 200)
    lab, _n = _ndi.label(m)
    m = lab == lab[int(h * 0.30), int(w * 0.5)]
    ys, xs = np.where(m)

    def mean_at(sel):
        return (float(xs[sel].mean()) / w, float(ys[sel].mean()) / h)
    A = mean_at(ys <= ys.min() + 3)
    Cc = mean_at(ys >= ys.max() - 3)
    D = mean_at(xs <= xs.min() + 3)
    B = mean_at(xs >= xs.max() - 3)
    return A, B, Cc, D


FACE = {nm_: _face(nm_) for nm_ in ("koma_blue", "koma_red2")}


def koma(ctx, x, y, w, side="blue", a=1.0, half=None):
    """駒（木のブロック）。上の面に部隊の記号（四角に×）を太い線で必ず描く。赤は反転しない。half=0.5 なら左半分だけ"""
    if a <= 0.003:
        return
    name = "koma_blue" if side == "blue" else "koma_red2"

    def one(c_):
        x0, y0, _x1, _y1 = sprite(c_, name, x, y, w, 1.0, label="駒", clip_frac=half)
        _s, _b, sw, sh = _ssurf(name, w)
        A, B, Cc, D = FACE[name]

        def P(u, v):
            return (x0 + (A[0] + u * (B[0] - A[0]) + v * (D[0] - A[0])) * sw, y0 + (A[1] + u * (B[1] - A[1]) + v * (D[1] - A[1])) * sh)
        q = [P(.17, .20), P(.83, .20), P(.83, .80), P(.17, .80)]
        c_.save()
        if half is not None:
            c_.rectangle(x0, y0, sw * half, sh)
            c_.clip()
        tset(c_, INK)
        c_.set_line_width(max(5.0, w * 0.030))
        c_.set_line_join(cairo.LINE_JOIN_ROUND)
        c_.set_line_cap(cairo.LINE_CAP_ROUND)
        _poly(c_, q)
        c_.stroke()
        c_.move_to(*q[0])
        c_.line_to(*q[2])
        c_.move_to(*q[1])
        c_.line_to(*q[3])
        c_.stroke()
        c_.restore()
        if PARTS is not None:                       # 記号を描いた駒の印（点検用）
            for p_ in reversed(PARTS):
                if p_["kind"] == "koma":
                    p_["sym"] = True
                    break
    grp(ctx, a, one)


def bust(ctx, x, ybot, h, a=1.0):
    sprite(ctx, "shogun_bust", x, ybot, h / _ratio("shogun_bust"), a, anchor="b", label="将軍の印")


def stand(ctx, x, ybot, h, a=1.0):
    sprite(ctx, "shogun_stand2", x, ybot, h / _ratio("shogun_stand2"), a, anchor="b", label="将軍")


# ---- くじの箱 ----
KUJI_R = 1098 / 1439
HOLE = (0.499, 0.202)       # 穴の中心（箱の幅・高さに対する割合）


def lot_table(ctx, x, ytop, w):
    tset(ctx, "#000000", 0.25)
    rrect(ctx, x - w / 2 + 6, ytop + 8, w, 30, 8)
    ctx.fill()
    tset(ctx, "#6b4426")
    rrect(ctx, x - w / 2, ytop, w, 30, 8)
    ctx.fill()
    tset(ctx, "#8a5b34")
    rrect(ctx, x - w / 2, ytop, w, 10, 5)
    ctx.fill()
    tset(ctx, "#5a3820")
    for lx in (x - w / 2 + 34, x + w / 2 - 34 - 24):
        ctx.rectangle(lx, ytop + 30, 24, 912 - ytop - 30)
        ctx.fill()


def stick(ctx, x, yb, L, ang=0.0, wpx=14.0, mark=None, tag=88, a=1.0):
    """くじの棒（細い木の棒）。mark=1 なら先の札に○（当たり）、0 なら×（外れ）。yb は棒の下の端"""
    tx_, ty_ = x + math.sin(ang) * L, yb - math.cos(ang) * L
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    tset(ctx, "#3a2a1a", a)
    ctx.set_line_width(wpx + 6)
    ctx.move_to(x, yb)
    ctx.line_to(tx_, ty_)
    ctx.stroke()
    tset(ctx, "#ecd29a", a)
    ctx.set_line_width(wpx)
    ctx.move_to(x, yb)
    ctx.line_to(tx_, ty_)
    ctx.stroke()
    if mark is not None:
        tw, th = tag, tag * 0.82
        cx, cy = tx_, ty_ - th * 0.45
        tset(ctx, "#fffaf0", a)
        rrect(ctx, cx - tw / 2, cy - th / 2, tw, th, 10)
        ctx.fill()
        tset(ctx, "#8a6a4a", a)
        ctx.set_line_width(4)
        rrect(ctx, cx - tw / 2, cy - th / 2, tw, th, 10)
        ctx.stroke()
        if mark:
            tset(ctx, WINC, a)
            ctx.set_line_width(tw * 0.10)
            ctx.arc(cx, cy, th * 0.28, 0, 2 * math.pi)
            ctx.stroke()
        else:
            cross_mark(ctx, cx, cy, th * 0.26, a, LOSEC)


def kuji(ctx, x, ybot, w, a=1.0):
    """くじの箱（穴から棒を1〜2本いつも出しておく）。戻り値 穴の中心 (hx, hy)"""
    sh = w * KUJI_R
    x0, y0 = x - w / 2, ybot - sh
    sprite(ctx, "kuji_box", x, ybot, w, a, anchor="b", label="くじの箱")
    hx, hy = x0 + HOLE[0] * w, y0 + HOLE[1] * sh
    stick(ctx, hx - w * 0.06, hy + w * 0.01, w * 0.30, -0.10, max(8.0, w * 0.034), a=a)
    stick(ctx, hx + w * 0.07, hy + w * 0.02, w * 0.22, 0.14, max(8.0, w * 0.034), a=a)
    return hx, hy


def pull_pose(t, t0, hx, hy, tx_, ty_, L, dur=3.2):
    """穴から棒を1本引いて、将軍のそばへ運び、しばらく見せて戻す。None なら出ていない"""
    u = t - t0
    if u < 0 or u > dur:
        return None
    if u < 0.7:
        e = ease_out(u / 0.7)
        x, yb, ln = hx, hy - e * L * 0.9, lerp(L * 0.6, L, e)
    elif u < 1.7:
        e = ease((u - 0.7) / 1.0)
        x, yb, ln = lerp(hx, tx_, e), lerp(hy - L * 0.9, ty_, e), L
    else:
        x, yb, ln = tx_, ty_, L
    return x, yb, ln, 1.0 - clamp01((u - (dur - 0.3)) / 0.3), u >= 0.7


GEN_X, GEN_H = 370, 640
TAB_X, TAB_TOP, BOX_W = 1210, 690, 300


def lot_scene(ctx, t, pulls, t_gen=None):
    """将軍がくじの箱から棒を1本引く場面。pulls=[(引きはじめの時刻, 1 当たり／0 外れ), …]。箱は台にのせる"""
    desk(ctx, t)
    bob = 3 * math.sin(t * 2.0)
    a_g = 1.0 if t_gen is None else fade(t, t_gen, 0.5)
    stand(ctx, GEN_X, 905 + bob * 0.3, GEN_H, a_g)
    lot_table(ctx, TAB_X, TAB_TOP, 430)
    hx, hy = kuji(ctx, TAB_X, TAB_TOP, BOX_W)
    for t0, mk in pulls:
        pp = pull_pose(t, t0, hx, hy, GEN_X + 135, 720, 200)
        if pp:
            x, yb, ln, a, shown = pp
            stick(ctx, x, yb, ln, 0.0, 16.0, mark=(mk if shown else None), tag=96, a=a)


# ---- 戦歴の帯（1枠＝1戦。勝ち＝緑の○・負け＝赤の×）----
def senreki(ctx, t, x0, y, states, pitch, size, times=None, a=1.0, nums=True, dim_after=None, rng=None):
    """states[i]: 1 勝ち／0 負け／None 空の枠。times[i] からその印が出る（None なら最初から）。番号は数字だけ（「何戦目」の答えを先に見せない）"""
    for i, st in enumerate(states):
        if rng is not None and not (rng[0] <= i < rng[1]):
            continue
        cx, cy = x0 + pitch * i + pitch / 2, y
        al = a * (0.35 if (dim_after is not None and i > dim_after) else 1.0)
        tset(ctx, GRIDC, al)
        rrect(ctx, cx - size / 2, cy - size / 2, size, size, size * 0.18)
        ctx.fill()
        tset(ctx, EDGEC, al)
        ctx.set_line_width(3)
        rrect(ctx, cx - size / 2, cy - size / 2, size, size, size * 0.18)
        ctx.stroke()
        tf = times[i] if times is not None else None
        if st is not None and (tf is None or t >= tf):
            e = 1.0 if tf is None else ease_out(clamp01((t - tf) / 0.25))
            if st:
                tset(ctx, "#d8f0dc", a * e)
                rrect(ctx, cx - size / 2 + 3, cy - size / 2 + 3, size - 6, size - 6, size * 0.16)
                ctx.fill()
                tset(ctx, WINC, a * e)
                ctx.set_line_width(max(5.0, size * 0.10))
                ctx.arc(cx, cy, size * 0.27, 0, 2 * math.pi)
                ctx.stroke()
            else:
                tset(ctx, "#f6d6d6", a * e)
                rrect(ctx, cx - size / 2 + 3, cy - size / 2 + 3, size - 6, size - 6, size * 0.16)
                ctx.fill()
                cross_mark(ctx, cx, cy, size * 0.25, a * e, LOSEC)
        if nums and al >= a:
            tx(ctx, str(i + 1), cx, cy + size / 2 + 32, 40, DARKTXT, a=al)


# ---- 将軍の印の格子（1印＝100人。10×10）----
def bust_grid(ctx, t, x0, y0, a_fn, ph=72, px=64, py=80, cross_fn=None):
    """a_fn(i) → 0..1（その印の濃さ）。cross_fn(i) → 0..1（消える×の濃さ）"""
    for i in range(100):
        r_, c_ = divmod(i, 10)
        cx, yb = x0 + c_ * px + px / 2, y0 + r_ * py + ph
        a = a_fn(i)
        if a > 0.003:
            bust(ctx, cx, yb, ph, a)
        if cross_fn:
            ce = cross_fn(i)
            if ce > 0.003:
                cross_mark(ctx, cx, yb - ph * 0.45, ph * 0.30, ce, LOSEC)


def grid_fade(t, t_in, dt_in, gone, t_gone, dt_gone):
    """格子の濃さ・×の濃さの関数を返す。gone=消える印の数（左上から順）"""
    def a_fn(i):
        a = fade(t, t_in + dt_in * i, 0.25) if t_in is not None else 1.0
        if i < gone and t_gone is not None and t >= t_gone + dt_gone * i:
            a = min(a, 1.0 - 0.82 * ease_out(clamp01((t - t_gone - dt_gone * i) / 0.3)))
        return a

    def c_fn(i):
        return 0.9 * ease_out(clamp01((t - t_gone - dt_gone * i) / 0.3)) if (i < gone and t_gone is not None and t >= t_gone + dt_gone * i) else 0.0
    return a_fn, c_fn


# ---- ヒストグラム（初めて負けた戦い。縦軸は全部の図で同じ）----
PLOT = (250, 210, 1690, 590)
XMAX = 30


def hist_plot(ctx, t, hist, t0, col=AKANE, grow=1.2, a=1.0, hl=None):
    """横が何戦目で初めて負けたか（1〜30）・縦が将軍の数（目盛りの数字なし）。t0 から棒が伸びる（None なら枠だけ）"""
    x0, yt, x1, yb = PLOT
    bw = (x1 - x0) / XMAX
    tset(ctx, "#8a8499", a)
    ctx.set_line_width(4)
    ctx.move_to(x0 - 10, yb + 2)
    ctx.line_to(x1 + 10, yb + 2)
    ctx.stroke()
    for k in (1, 5, 10, 15, 20, 25, 30):
        cx = x0 + (k - 0.5) * bw
        tx(ctx, str(k), cx, yb + 40, 40, DARKTXT, a=a)
        tset(ctx, "#8a8499", a)
        ctx.move_to(cx, yb + 2)
        ctx.line_to(cx, yb + 12)
        ctx.stroke()
    if t0 is None or not hist:
        return
    e = ease_out(clamp01((t - t0) / grow))
    for k in range(1, XMAX + 1):
        v = hist.get(k, 0)
        if not v:
            continue
        hh = max(5.0, (yb - yt) * v / VMAX) * e
        _rec(ctx, "bar", "グラフの棒", x0 + (k - 1) * bw + 1, yb - hh, x0 + k * bw - 1, yb, a=a)
        tset(ctx, hl[1] if (hl and k == hl[0]) else col, a)
        ctx.rectangle(x0 + (k - 1) * bw + 1, yb - hh, max(2.0, bw - 2), hh)
        ctx.fill()


def hist_x(k):
    x0, _yt, x1, _yb = PLOT
    return x0 + (k - 0.5) * (x1 - x0) / XMAX


def vline(ctx, x, y0, y1, col, a=1.0, w=7):
    if a > 0.003:
        tset(ctx, col, a)
        ctx.set_line_width(w)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.move_to(x, y0)
        ctx.line_to(x, y1)
        ctx.stroke()


def graph_base(ctx, t, key_axes=None, a_axes=None):
    card_scene(ctx, t)
    hist_plot(ctx, t, None, None)
    a = a_axes if a_axes is not None else (1.0 if key_axes is None else fade(t, Sk(key_axes) - 1.0, 0.4))
    tx(ctx, "横：初めて負けた戦い（何戦目）", 970, 700, 44, DARKTXT, a=a)
    tx(ctx, "縦：将軍の数", 230, 150, 44, DARKTXT, align="left", a=a)
    unit_tag(ctx, "/1万人の将軍", 520, 150, a=a, align="left")


def bust_strip(ctx, t, t0, a=1.0):
    """早く負けた順に並んだ将軍の印の帯（真ん中の印に金の輪と▼）"""
    n, pitch, h = 31, 52, 95
    x0 = 960 - (n - 1) * pitch / 2
    mid = n // 2
    for i in range(n):
        if i == mid:
            disc(ctx, x0 + pitch * i, 880 - h * 0.5, h * 0.62, GOLD, 0.55 * a * fade(t, t0 + 0.8, 0.3))
        bust(ctx, x0 + pitch * i, 880, h, a * fade(t, t0 + 0.02 * i, 0.25))
    ta = a * fade(t, t0 + 0.8, 0.3)
    if ta > 0.003:
        tset(ctx, REDC, ta)
        xm = x0 + pitch * mid
        ctx.move_to(xm, 800)
        ctx.line_to(xm - 18, 770)
        ctx.line_to(xm + 18, 770)
        ctx.close_path()
        ctx.fill()
    tx(ctx, "早く負けた", 215, 745, 40, UNITC, a=a * fade(t, t0, 0.3))
    tx(ctx, "遅く負けた", 1705, 745, 40, UNITC, a=a * fade(t, t0, 0.3))


# ---- 表 ----
def draw_table(ctx, t, x0, y0, colw, hdr_h, row_h, hdr, rows, t_frame, t_rows, vsize=76, hl_col=None):
    """hdr=[列の見出し(複数行は \\n)…]・rows=[(行の名前(複数行は \\n), [セル…])…]。枠は t_frame から、行は t_rows[i] から出る"""
    af = fade(t, t_frame, 0.4)
    if af < 0.003:
        return
    tw = sum(colw)
    n = len(rows)
    tset(ctx, "#2f3d5c", af)
    rrect(ctx, x0, y0, tw, hdr_h, 14)
    ctx.fill()
    for r_ in range(n):
        yy = y0 + hdr_h + r_ * row_h
        tset(ctx, "#ebe1d3" if r_ % 2 == 0 else "#f9f3ea", af)
        ctx.rectangle(x0, yy, tw, row_h)
        ctx.fill()
    tset(ctx, EDGEC, af)
    ctx.set_line_width(3)
    rrect(ctx, x0, y0, tw, hdr_h + n * row_h, 14)
    ctx.stroke()
    xs = [x0]
    for w_ in colw:
        xs.append(xs[-1] + w_)
    for j in range(1, len(colw)):
        ctx.move_to(xs[j], y0 + hdr_h)
        ctx.line_to(xs[j], y0 + hdr_h + n * row_h)
        ctx.stroke()
    for j, h_ in enumerate(hdr):
        ls = h_.split("\n")
        for k, s_ in enumerate(ls):
            sz = 44 if len(ls) == 1 else 40
            tx(ctx, s_, (xs[j] + xs[j + 1]) / 2, y0 + hdr_h / 2 + (k - (len(ls) - 1) / 2) * 48, sz, WHITE, a=af)
    for r_, (lab, cells) in enumerate(rows):
        ar = af * (1.0 if t_rows[r_] is None else fade(t, t_rows[r_], 0.35))
        if ar < 0.003:
            continue
        yc = y0 + hdr_h + r_ * row_h + row_h / 2
        ls = lab.split("\n")
        for k, s_ in enumerate(ls):
            sz = 52 if k == 0 else 40
            col = DARKTXT if k == 0 else UNITC
            tx(ctx, s_, (xs[0] + xs[1]) / 2, yc + (k - (len(ls) - 1) / 2) * 52, sz, col, a=ar)
        for j, c_ in enumerate(cells):
            if c_:
                tx(ctx, c_, (xs[j + 1] + xs[j + 2]) / 2, yc, vsize, hl_col or DARKTXT, a=ar)


# ---- 棒グラフ（記録の割合）----
BAR_ITEMS = [("1倍未満", 40, 86), ("1〜2倍", 57, 273), ("2倍台", 77, 109), ("3倍以上", 74, 183)]
BAR_BASE, BAR_H100 = 600, 4.4


def bar_chart(ctx, t, centers, t_bars, bw=140, wob=None, a=1.0):
    """記録の割合の棒。centers=[x…]・t_bars[i]=棒が伸びる時刻（None なら伏せたまま）。枠・名前・例数は常に出す。wob[i]=ゆれ幅(px)"""
    tset(ctx, "#8a8499", a)
    ctx.set_line_width(4)
    ctx.move_to(centers[0] - bw, BAR_BASE + 2)
    ctx.line_to(centers[-1] + bw, BAR_BASE + 2)
    ctx.stroke()
    for i, (nm_, pct_, n_) in enumerate(BAR_ITEMS if len(centers) == 4 else [BAR_ITEMS[2], BAR_ITEMS[3]]):
        cx = centers[i]
        tx(ctx, nm_, cx, BAR_BASE + 44, 44, DARKTXT, a=a)
        tx(ctx, f"/{n_}例", cx, BAR_BASE + 100, 40, UNITC, a=a)
        tb = t_bars[i]
        if tb is None or t < tb:
            continue
        e = ease_out(clamp01((t - tb) / 0.9))
        hh = pct_ * BAR_H100 * e
        if wob and wob[i]:
            hh += wob[i] * math.sin((t - tb) * 7.0) * math.exp(-(t - tb) * 0.35) * e
        _rec(ctx, "bar", "棒", cx - bw / 2, BAR_BASE - hh, cx + bw / 2, BAR_BASE, a=a)
        tset(ctx, AKANE if i >= len(centers) - 2 else "#c9a58f", a)
        rrect(ctx, cx - bw / 2, BAR_BASE - hh, bw, hh, 12)
        ctx.fill()
        tx(ctx, f"{pct_}回", cx, BAR_BASE - hh - 52, 60, DARKTXT, a=a * clamp01((t - (tb + 0.75)) / 0.2))


# ---- 駒の並べ方 ----
B3 = [(560, 410), (700, 610), (560, 810)]      # 「>」の形に並べて、赤1つへ向ける（縦に重ねない）
R3 = (1000, 610)
K3 = 250
B1, R1, K1 = (640, 560), (1280, 560), 320


def draw_3v1(ctx, t, a=1.0, u=1.0, third=1.0, shake=0.0, with_red=True):
    """3対1。u＝寄る度合い（0 離れている→1 ぶつかる位置）、third＝3つ目の駒の幅の割合（0.5 で半分）"""
    for i, (x, y) in enumerate(B3):
        dx = -(1 - u) * 520 + shake
        if i == 2 and third < 0.999:
            koma(ctx, x + dx, y, K3, "blue", a=a, half=third)
        else:
            koma(ctx, x + dx, y, K3, "blue", a=a)
    if with_red:
        koma(ctx, R3[0] + (1 - u) * 520 - shake, R3[1], K3, "red", a=a)


def draw_1v1(ctx, t, a=1.0, bump=0.0):
    koma(ctx, B1[0] + bump, B1[1], K1, "blue", a=a)
    koma(ctx, R1[0] - bump, R1[1], K1, "red", a=a)


def grid_pos(i, kw=200):
    return 280 + 215 * (i % 4), 430 + 210 * (i // 4)


def draw_nv1(ctx, t, n, a=1.0, t_in=None, kw=200, ghosts=0):
    """青 n つ（4列×2段）対 赤1つ。t_in=[各駒が出る時刻]"""
    for i in range(n):
        x, y = grid_pos(i)
        ai = a if t_in is None else a * fade(t, t_in[i], 0.35)
        koma(ctx, x, y, kw, "blue", a=ai)
    for i in range(n, n + ghosts):
        x, y = grid_pos(i)
        koma(ctx, x, y, kw, "blue", a=0.22 * a)
    koma(ctx, 1500, 535, kw, "red", a=a)


def draw_ring(ctx, t, a=1.0, n=8, u=1.0, kw=190, ghost=False):
    """青が赤のまわりを囲む（問い4）。ghost なら点線風にうすく"""
    koma(ctx, 960, 540, kw, "red", a=a)
    for i in range(n):
        an = -math.pi / 2 + i * 2 * math.pi / n
        pl = 0.0 if ghost else 0.05 * math.sin(t * 1.3)
        x = 960 + 520 * math.cos(an) * (1.0 + (1 - u) * 0.5 + pl)
        y = 540 + 270 * math.sin(an) * (1.0 + (1 - u) * 0.12 + pl)
        koma(ctx, x, y, kw, "blue", a=a * (0.25 if ghost else 1.0))


def pred_cards(ctx, t, t0, t1, labels, xs, y, size=64, hl=None, hl_t=None, bg="#2d3f7a"):
    for k, s_ in enumerate(labels):
        card(ctx, t, t0 + 0.14 * k, t1, [(s_, size, WHITE)], xs[k], y, pad=(34, 14), bg=bg, border=YEL)
    if hl is not None and hl_t is not None and t >= hl_t:
        w_, h_ = pw([(labels[hl], size, WHITE)], pad=(34, 14))
        ring_box(ctx, xs[hl] - w_ / 2 - 12, y - h_ / 2 - 12, xs[hl] + w_ / 2 + 12, y + h_ / 2 + 12, a=fade(t, hl_t, 0.3))





# ============================================================
# 0 兵が3倍いれば、必ず勝てる？
# ============================================================
Q1, Q2 = "兵が3倍いれば、", "必ず勝てる？"
PRED1 = ("100回に約30回", "約60回", "約90回")
PRED1_X = (420, 930, 1330)
PRED2 = ("3戦目", "10戦目", "30戦目")
PRED2_X = (560, 960, 1360)
PRED3 = ("3倍以上のほうが、長く勝つ", "ほとんど変わらない")
PRED3_X = (580, 1380)
PRED4 = ("3戦目", "6戦目", "20戦目")
LOTC = (1600, 300)         # くじの場面の札の置き場（右）


def kp(key, f=0.0):
    return Sk(key, f)


def sc_open(ctx, t):
    desk(ctx, t)
    u = ease_out(clamp01(t / 1.6))
    sh = 6 * math.sin((t - 1.6) * 34) * math.exp(-(t - 1.6) * 5) if t > 1.6 else 0.0
    draw_3v1(ctx, t, u=u, shake=sh)
    ap = 1.0 - clamp01((t - (Sk("c0_say") - 0.6)) / 0.4)
    if ap > 0.003:
        panel(ctx, [(Q1, 92, WHITE), (Q2, 92, YEL)], 960, 165, a=ap, pad=(50, 20), border=YEL)
    Cd(ctx, t, "c0_say", 0.1, R("攻めるなら、相手の3倍", sz=80), 960, 165, pad=(44, 18), border=YEL)


def sc_c0_you(ctx, t):
    desk(ctx, t)
    draw_3v1(ctx, t)
    Cd(ctx, t, "c0_you", 0.15, [("3", 130, YEL), ("あなた", 56, WHITE)], 175, 610, pad=(34, 18), border=YEL)
    Cd(ctx, t, "c0_you", 0.30, [("1", 130, YEL), ("相手", 56, WHITE)], 1745, 610, pad=(34, 18), border=YEL)


def sc_c0_war(ctx, t):
    card_scene(ctx, t)
    t_w1, t_w2 = Sk("c0_w1", 0.55), Sk("c0_w2", 0.55)
    xw = t - Sk("c0_when", 0.0)
    e_out, e = 1.0 - clamp01(xw / 0.3), ease_out(clamp01((xw - 0.35) / 0.45))
    times = [t_w1, t_w2] + [None] * 9
    # 帯が右へ長く伸びる: 7枠の帯（幅広）から 11枠の帯（細い）へ入れ替える（文字を動かさない）
    grp(ctx, e_out, lambda c, tt: senreki(c, tt, 150, 400, [1, 1] + [None] * 5, 210, 150, times=times[:7]), t)
    def long_strip(c, tt):
        senreki(c, tt, 150, 400, [1, 1] + [None] * 9, 140, 100, times=times)
        for k in range(3):
            disc(c, 150 + 140 * 11 + 30 + 36 * k, 400, 9, "#8a8499", 1.0)
    grp(ctx, e, long_strip, t)
    Cd(ctx, t, "c0_when", 0.25, R("初めて負けるのは、何戦目？", sz=84), 960, 700, pad=(48, 22), border=YEL)


def sc_c0_comp(ctx, t):
    card_scene(ctx, t)
    a_fn, _c = grid_fade(t, Sk("c0_comp", 0.15), 0.04, 0, None, 0)
    bust_grid(ctx, t, 150, 80, a_fn)
    Cd(ctx, t, "c0_comp", 0.2, [("将軍", 60, WHITE), ("1万人", 130, YEL)], 1330, 380, pad=(50, 20), border=YEL)
    Cd(ctx, t, "c0_comp", 0.5, R("1印＝100人", sz=52), 1330, 620, pad=(40, 16))


def sc_c0_half(ctx, t):
    card_scene(ctx, t)
    t0 = Sk("c0_half", 0.15)
    senreki(ctx, t, 150, 320, [0], 210, 130, times=[t0], nums=False)
    tx(ctx, "最初の戦いで負けた将軍", 150, 205, 44, DARKTXT, align="left", a=fade(t, t0, 0.3))
    t1 = Sk("c0_half", 0.5)
    senreki(ctx, t, 150, 640, [1] * 10 + [None], 140, 100, times=[t1 + 0.13 * i for i in range(10)] + [None], nums=False)
    for k in range(3):
        disc(ctx, 150 + 140 * 11 + 30 + 36 * k, 640, 9, "#8a8499", fade(t, t1 + 1.3, 0.3))
    tx(ctx, "長く勝ち続けた将軍", 150, 545, 44, DARKTXT, align="left", a=fade(t, t1, 0.3))


def sc_c0_later(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c0_later", 0.08, [("あなたの予想と、", 70, YEL), ("1万人の結果を比べる", 70, YEL)], 960, 340, pad=(56, 24), border=YEL)


def sc_c0_use(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c0_use", 0.1, [("もとにした記録", 120, YEL)], 960, 420, pad=(64, 30), border=YEL)


def sc_c0_era(ctx, t):
    card_scene(ctx, t)
    xs = lambda yr: 200 + (yr - 1900) * 15.2
    tset(ctx, "#cdbfa8")
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_width(10)
    ctx.move_to(200, 470)
    ctx.line_to(1720, 470)
    ctx.stroke()
    e = seg(t, Sk("c0_era", 0.35), Sk("c0_era", 0.8))
    tset(ctx, GOLD)
    rrect(ctx, xs(1904), 450, (xs(1991) - xs(1904)) * e, 40, 12)
    ctx.fill()
    for yr in (1900, 1950, 2000):
        tx(ctx, str(yr), xs(yr), 545, 40, UNITC)
    a1 = fade(t, Sk("c0_era", 0.4), 0.3)
    tx(ctx, "1904", xs(1904), 415, 44, DARKTXT, a=a1)
    tx(ctx, "1991", xs(1991), 415, 44, DARKTXT, a=fade(t, Sk("c0_era", 0.8), 0.3))
    Cd(ctx, t, "c0_era", 0.12, R("戦国時代の話ではありません", sz=60), 960, 215, pad=(44, 18), border=YEL)
    Cd(ctx, t, "c0_era", 0.4, R("1904〜1991年の戦い", sz=84), 960, 740, pad=(48, 20), border=YEL)


def sc_c0_650(ctx, t):
    card_scene(ctx, t)
    t0 = Sk("c0_650", 0.1)
    n_vis = int(650 * ease_out(clamp01((t - t0) / 3.2)))
    for i in range(n_vis):
        r_, c_ = divmod(i, 26)
        disc(ctx, 190 + 20 * c_, 150 + 20 * r_, 7, AKANE)
    tx(ctx, "1点＝1回の戦い", 430, 730, 44, UNITC, a=fade(t, t0, 0.4))
    Cd(ctx, t, "c0_650", 0.0, [("およそ", 56, WHITE), ("650回の戦い", 110, YEL)], 1290, 380, pad=(50, 22), border=YEL)
    Cd(ctx, t, "c0_650", 0.05, R("The Dupuy Institute", sz=46), 1290, 620, pad=(40, 14))


def sc_c0_div(ctx, t):
    desk(ctx, t)
    koma(ctx, 620, 520, 480, "blue", a=fade(t, SC_START["c0_div"] + 0.3, 0.4))
    Cd(ctx, t, "c0_div", 0.1, R("師団", sz=120, col=YEL), 1400, 260, pad=(54, 22), border=YEL)
    Cd(ctx, t, "c0_div", 0.3, [("師団＝1万〜2万人ほど", 52, WHITE), ("（定員の目安）", 46, WHITE)], 1400, 500, pad=(40, 18))
    Cd(ctx, t, "c0_div", 0.55, R("小さな戦いも入っている", sz=44), 1400, 720, pad=(36, 14))


def sc_c0_ratio(ctx, t):
    desk(ctx, t)
    a = fade(t, SC_START["c0_ratio"] + 0.3, 0.4)
    koma(ctx, 400, 600, 280, "blue", a=a)
    koma(ctx, 700, 600, 280, "blue", a=a)
    koma(ctx, 1400, 600, 280, "red", a=a)
    Cd(ctx, t, "c0_ratio", 0.15, R("兵力の比＝攻める側 ÷ 守る側", sz=70), 960, 170, pad=(46, 18), border=YEL)
    Cd(ctx, t, "c0_ratio", 0.4, R("攻める側", sz=48), 550, 800, pad=(34, 14))
    Cd(ctx, t, "c0_ratio", 0.55, R("守る側", sz=48), 1400, 800, pad=(34, 14))


def sc_c0_win(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c0_win", 0.1, [("勝ち", 120, YEL), ("＝記録で、攻めた側の勝ちとされた戦い", 56, WHITE)], 960, 400, pad=(56, 26), border=YEL)


# ============================================================
# 1 同じくらいの兵で攻めたら、勝てる？
# ============================================================
def slide_1v1(ctx, t, t_k, a=None):
    e = ease_out(clamp01((t - t_k) / 1.0))
    aa = fade(t, t_k, 0.4) if a is None else a
    koma(ctx, B1[0] - (1 - e) * 300, B1[1], K1, "blue", a=aa)
    koma(ctx, R1[0] + (1 - e) * 300, R1[1], K1, "red", a=aa)


def sc_c1_a(ctx, t):
    desk(ctx, t)
    slide_1v1(ctx, t, ch_start(1) + CARD_HOLD[1] + 0.1)


def sc_c1_def(ctx, t):
    desk(ctx, t)
    draw_1v1(ctx, t)
    Cd(ctx, t, "c1_def", 0.1, R("同じくらい＝相手の 1倍〜2倍", sz=60), 960, 165, pad=(44, 18), border=YEL)
    pred_cards(ctx, t, Sk("c1_guess", 0.2), None, PRED1, PRED1_X, 810, size=64)


def sc_c1_ans(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c1_ans", 0.3, [("攻めた側の勝ち", 56, WHITE), ("57回", 130, YEL), ("/100回　/273例", 40, WHITE)], 960, 280, pad=(56, 22), border=YEL)
    pred_cards(ctx, t, SC_START["c1_ans"] + 0.3, None, PRED1, PRED1_X, 700, size=64, hl=1, hl_t=Sk("c1_ans", 0.4))
    Cd(ctx, t, "c1_few", 0.1, R("勝つほうが、少しだけ多い", sz=60), 960, 510, pad=(44, 16))


def sc_c1_less(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c1_less", 0.2, [("1倍未満", 60, WHITE), ("40回", 130, YEL), ("/100回　/86例", 40, WHITE)], 960, 380, pad=(56, 22), border=YEL)


def sc_c1_view(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c1_view", 0.1, [("勝てそうな時を選んで攻める、", 56, WHITE), ("という見方", 56, WHITE), ("くわしくは概要欄", 44, PALE)], 960, 290, pad=(48, 22), border=YEL)
    Cd(ctx, t, "c1_view2", 0.1, [("攻めた側の勝ちが", 52, WHITE), ("多めに出ているかもしれない", 52, WHITE)], 960, 650, pad=(46, 20))


def sc_c1_gen(ctx, t):
    desk(ctx, t)
    bob = 3 * math.sin(t * 2.0)
    stand(ctx, GEN_X, 905 + bob * 0.3, 620, fade(t, Sk("c1_gen", 0.15), 0.5))
    a = fade(t, Sk("c1_gen", 0.3), 0.4)
    koma(ctx, 1060, 560, 300, "blue", a=a)
    koma(ctx, 1560, 560, 300, "red", a=a)
    Cd(ctx, t, "c1_calc", 0.1, R("計算の中だけの将軍", sz=66), 960, 150, pad=(46, 18), border=YEL)


def sc_c1_lot(ctx, t):
    lot_scene(ctx, t, [(Sk("c1_pick", 0.35), 1), (Sk("c1_57", 0.5), 0), (Sk("c1_hitwin", 0.5), 1)])
    Cd(ctx, t, "c1_57", 0.15, [("当たり57本", 64, YEL), ("/100本", 40, WHITE)], LOTC[0], LOTC[1], t1=Sk("c1_hitwin", 0.0) - 0.2, pad=(40, 14), border=YEL)
    Cd(ctx, t, "c1_hitwin", 0.1, [("当たり＝勝ち", 60, YEL), ("外れ＝負け", 60, WHITE)], LOTC[0], LOTC[1], pad=(40, 16), border=YEL)


def sc_c1_same(ctx, t):
    lot_scene(ctx, t, [(Sk("c1_same", 0.05), 0), (Sk("c1_same", 0.55), 1)])
    Cd(ctx, t, "c1_same", 0.1, [("毎回同じ", 64, YEL), ("当たりやすさ", 64, WHITE)], LOTC[0], LOTC[1], pad=(40, 16), border=YEL)


def sc_c1_lose(ctx, t):
    card_scene(ctx, t)
    t0 = Sk("c1_lose")
    senreki(ctx, t, 150, 430, [1, 1, 0, None, None, None, None], 200, 140, times=[t0 + 0.3, t0 + 0.9, t0 + 1.7] + [None] * 4, dim_after=2)
    a = fade(t, Sk("c1_note", 0.15), 0.3)
    if a > 0.003:
        arrow2(ctx, (650, 615), (650, 548), REDC, 9, a, head=26)
    Cd(ctx, t, "c1_note", 0.15, R("負けた戦い", sz=60, col=YEL), 650, 680, pad=(40, 16), border=YEL)


def sc_c1_many(ctx, t):
    card_scene(ctx, t)
    t0 = Sk("c1_many", 0.15)
    for r_, n_ in enumerate([2, 1, 4, 2, 8, 1]):
        y = 140 + 110 * r_
        tr = t0 + 0.35 * r_
        bust(ctx, 250, y + 32, 64, fade(t, tr, 0.3))
        senreki(ctx, t, 330, y, [1] * (n_ - 1) + [0], 74, 62, times=[tr + 0.28 * i for i in range(n_)], nums=False)
    Cd(ctx, t, "c1_many", 0.3, [("将軍", 60, WHITE), ("1万人", 130, YEL)], 1450, 380, pad=(50, 20), border=YEL)


def sc_c1_graph(ctx, t):
    graph_base(ctx, t, "c1_axes")


def sc_c1_rank(ctx, t):
    graph_base(ctx, t, None)
    bust_strip(ctx, t, Sk("c1_rank", 0.1))
    Cd(ctx, t, "c1_rank", 0.45, [("中央値＝早い順に並べた、", 46, WHITE), ("ちょうど真ん中の値", 46, YEL)], 960, 400, pad=(40, 18), border=YEL)


def sc_c1_hist(ctx, t):
    graph_base(ctx, t, None)
    hist_plot(ctx, t, S_SAME["hist"], Sk("c1_med", 0.1))
    vline(ctx, hist_x(S_SAME["med"]), PLOT[1] - 30, PLOT[3], GOLD, a=fade(t, Sk("c1_med", 0.35), 0.3))
    Cd(ctx, t, "c1_med", 0.3, [("中央値", 46, WHITE), ("2戦目", 100, YEL), ("/1万人の将軍", 40, WHITE)], 1450, 250, pad=(44, 16), border=GOLD)
    Cd(ctx, t, "c1_half", 0.1, [("半分の将軍が、", 56, WHITE), ("2戦目までに負け", 56, YEL)], 1450, 470, pad=(44, 16), border=GOLD)


def sc_c1_worst(ctx, t):
    card_scene(ctx, t)
    a_fn, c_fn = grid_fade(t, None, 0, 43, Sk("c1_worst", 0.55), 0.06)
    bust_grid(ctx, t, 150, 80, a_fn, cross_fn=c_fn)
    Cd(ctx, t, "c1_worst", 0.3, [("最悪", 50, WHITE), ("1戦目で負け", 64, WHITE), ("4341人", 120, YEL), ("/1万人", 40, WHITE)], 1400, 430, pad=(50, 18), border=YEL)


def sc_c1_best(ctx, t):
    graph_base(ctx, t, None)
    hist_plot(ctx, t, S_SAME["hist"], SC_START["c1_best"] - 10)
    vline(ctx, hist_x(S_SAME["best"] + 1), PLOT[1] - 30, PLOT[3], GREENC, a=fade(t, Sk("c1_best", 0.5), 0.3))
    Cd(ctx, t, "c1_best", 0.5, R("最良 15連勝", sz=64, col=YEL), 1450, 300, pad=(44, 16), border=GREENC)


def sc_c1_lucky(ctx, t):
    card_scene(ctx, t)
    t0 = Sk("c1_lucky", 0.1)
    bust(ctx, 175, 505, 170, fade(t, t0, 0.3))
    senreki(ctx, t, 270, 450, [1] * 15 + [0], 96, 80, times=[t0 + 0.2 * i for i in range(16)], nums=False)
    Cd(ctx, t, "c1_lucky", 0.1, R("いちばん運のよかった1人", sz=66), 960, 230, pad=(46, 18), border=YEL)


def sc_c1_ten(ctx, t):
    graph_base(ctx, t, None)
    hist_plot(ctx, t, S_SAME["hist"], SC_START["c1_ten"] - 10)
    vline(ctx, PLOT[0] + 10 * (PLOT[2] - PLOT[0]) / XMAX, PLOT[1] - 30, PLOT[3], GREENC, a=fade(t, Sk("c1_ten", 0.2), 0.3))
    Cd(ctx, t, "c1_ten", 0.3, [("10連勝以上", 56, WHITE), ("41人", 110, YEL), ("/1万人", 40, WHITE)], 1450, 330, pad=(44, 16), border=GREENC)


def sc_found(ctx, t, key, kind, pts):
    """分かったことの場面。kind: '1v1'（机と駒）か None（無地のカード）"""
    if kind == "1v1":
        desk(ctx, t)
        draw_1v1(ctx, t)
        yh, yb = 150, 800
    else:
        card_scene(ctx, t)
        yh, yb = 220, 520
    Cd(ctx, t, key, 0.05, [("分かったこと", 84, YEL)], 960, yh, pad=(52, 20), border=YEL)
    for f0, f1, rows in pts:
        card(ctx, t, Sk(key, f0), (Sk(key, f1) - 0.2) if f1 else None, rows, 960, yb, pad=(46, 18), border=YEL)


def sc_c1_found(ctx, t):
    sc_found(ctx, t, "c1_found", "1v1", [(0.2, 0.58, [("同じくらいの兵でも、", 50, WHITE), ("1回なら攻めた側が勝つほうが多い", 50, WHITE)]), (0.6, None, R("ただ、勝ちは長く続かない", sz=56, col=YEL))])


# ============================================================
# 2 3倍にしたら、初めて負けるのは何戦目？
# ============================================================
def sc_c2_a(ctx, t):
    desk(ctx, t)
    t_k = ch_start(2) + CARD_HOLD[2] + 0.1
    draw_3v1(ctx, t, a=fade(t, t_k, 0.4), u=0.4 + 0.6 * ease_out(clamp01((t - t_k) / 1.4)))


def sc_c2_all(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c2_all", 0.15, [("3倍以上", 90, YEL), ("（6倍・8倍もふくむ）", 56, WHITE)], 960, 400, pad=(56, 24), border=YEL)


def sc_c2_74(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c2_74", 0.1, [("攻めた側の勝ち", 52, WHITE), ("74回", 130, YEL), ("/100回　/183例", 40, WHITE)], 960, 330, pad=(52, 20), border=YEL)
    Cd(ctx, t, "c2_quarter", 0.1, R("4回に1回は負け", sz=72, col=YEL), 960, 680, pad=(48, 18), border=YEL)


def sc_c2_think(ctx, t):
    desk(ctx, t)
    draw_3v1(ctx, t)
    pred_cards(ctx, t, Sk("c2_guess", 0.2), None, PRED2, PRED2_X, 170, size=64)


def sc_c2_lot(ctx, t):
    lot_scene(ctx, t, [(Sk("c2_how", 0.55), 1), (Sk("c2_ten", 0.05), 0)])
    Cd(ctx, t, "c2_ten", 0.0, [("将軍", 56, WHITE), ("1万人", 110, YEL)], 1600, 540, pad=(44, 16), border=YEL)


def sc_c2_ans(ctx, t):
    graph_base(ctx, t, None)
    hist_plot(ctx, t, S_3UP["hist"], Sk("c2_ans", 0.1))
    vline(ctx, hist_x(S_3UP["med"]), PLOT[1] - 30, PLOT[3], GOLD, a=fade(t, Sk("c2_ans", 0.35), 0.3))
    ts_ = [Sk("c2_ans", 0.3), Sk("c2_ans", 0.45), Sk("c2_ans", 0.6)]
    senreki(ctx, t, 640, 420, [1, 1, 0], 110, 90, times=ts_, nums=False)
    tx(ctx, "中央値の将軍", 805, 510, 40, UNITC, a=fade(t, ts_[0], 0.3))
    Cd(ctx, t, "c2_ans", 0.3, [("中央値", 46, WHITE), ("3戦目", 100, YEL), ("/1万人の将軍", 40, WHITE)], 1450, 290, pad=(44, 16), border=GOLD)
    pred_cards(ctx, t, SC_START["c2_ans"] + 0.3, None, PRED2, PRED2_X, 810, size=64, hl=0, hl_t=Sk("c2_ans", 0.4))


def sc_c2_26(ctx, t):
    card_scene(ctx, t)
    a_fn, c_fn = grid_fade(t, None, 0, 26, Sk("c2_26", 0.45), 0.07)
    bust_grid(ctx, t, 150, 80, a_fn, cross_fn=c_fn)
    Cd(ctx, t, "c2_26", 0.3, [("1戦目で負け", 64, WHITE), ("2572人", 120, YEL), ("/1万人", 40, WHITE)], 1400, 430, pad=(50, 18), border=YEL)


def sc_c2_best(ctx, t):
    graph_base(ctx, t, None)
    hist_plot(ctx, t, S_3UP["hist"], SC_START["c2_best"] - 10)
    vline(ctx, hist_x(S_3UP["best"] + 1), PLOT[1] - 30, PLOT[3], GREENC, a=fade(t, Sk("c2_best", 0.5), 0.3))
    Cd(ctx, t, "c2_best", 0.5, R("最良 28連勝", sz=64, col=YEL), 1450, 240, pad=(44, 16), border=GREENC)
    Cd(ctx, t, "c2_ten2", 0.2, [("10連勝以上", 52, WHITE), ("518人 /1万人", 64, YEL)], 1450, 420, pad=(44, 16), border=GREENC)


def sc_c2_why(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c2_why", 0.1, R("なぜ？", sz=150, col=YEL), 960, 330, pad=(70, 28), border=YEL)
    Cd(ctx, t, "c2_1", 0.1, R("74回は、1回の戦いの話", sz=66), 960, 620, pad=(48, 20), border=YEL)


def sc_c2_100(ctx, t):
    card_scene(ctx, t)
    a_fn, _c = grid_fade(t, Sk("c2_100", 0.1), 0.02, 0, None, 0)
    bust_grid(ctx, t, 150, 80, a_fn)
    Cd(ctx, t, "c2_100", 0.2, R("100人の将軍", sz=80), 1400, 400, pad=(48, 20), border=YEL)


def _ladder_times(t1, t2, t3):
    out = []
    for i in range(100):
        if i < 26:
            out.append(t1 + 0.5 + 0.02 * i)
        elif i < 45:
            out.append(t2 + 0.5 + 0.02 * (i - 26))
        elif i < 58:
            out.append(t3 + 0.5 + 0.02 * (i - 45))
        else:
            out.append(None)
    return out


def sc_c2_steps(ctx, t):
    card_scene(ctx, t)
    t1, t2, t3 = Sk("c2_steps", 0.06), Sk("c2_steps", 0.42), Sk("c2_steps", 0.78)
    tg = _ladder_times(t1, t2, t3)
    a_fn = lambda i: (1.0 - 0.82 * ease_out(clamp01((t - tg[i]) / 0.3))) if (tg[i] is not None and t >= tg[i]) else 1.0
    c_fn = lambda i: (0.9 * ease_out(clamp01((t - tg[i]) / 0.3))) if (tg[i] is not None and t >= tg[i]) else 0.0
    bust_grid(ctx, t, 150, 80, a_fn, cross_fn=c_fn)
    card(ctx, t, t1, None, [("1戦目のあと", 44, WHITE), (f"{LADDER[0]}人", 84, YEL)], 1400, 190, pad=(44, 14), border=YEL)
    card(ctx, t, t2, None, [("2戦目のあと", 44, WHITE), (f"{LADDER[1]}人", 84, YEL)], 1400, 390, pad=(44, 14), border=YEL)
    card(ctx, t, t3, None, [("3戦目のあと", 44, WHITE), (f"{LADDER[2]}人", 84, YEL)], 1400, 590, pad=(44, 14), border=YEL)
    Cd(ctx, t, "c2_half", 0.1, R("3戦目までに、半分が負け", sz=56, col=YEL), 1400, 750, pad=(44, 16), border=YEL)
    card(ctx, t, SC_START["c2_steps"] + 0.4, None, R("/100人（1万人の計算から）", sz=40), 1400, 855, pad=(30, 10))


TBL2_HDR = ["", "同じくらい", "3倍以上"]
TBL2_ROWS = [("中央値", [f"{S_SAME['med']}戦目", f"{S_3UP['med']}戦目"]), ("1戦目で負け\n/1万人の将軍", [f"{S_SAME['first1']}人", f"{S_3UP['first1']}人"]),
             ("いちばん長い連勝", [f"{S_SAME['best']}連勝", f"{S_3UP['best']}連勝"])]


def sc_c2_cmp(ctx, t):
    card_scene(ctx, t)
    tr = [Sk("c2_one", 0.15), Sk("c2_one", 0.4), Sk("c2_one", 0.65)]
    draw_table(ctx, t, 190, 110, [520, 500, 500], 100, 150, TBL2_HDR, TBL2_ROWS, SC_START["c2_cmp"] + 0.2, tr)
    Cd(ctx, t, "c2_one", 0.5, R("中央値　2戦目 → 3戦目", sz=66, col=YEL), 960, 800, pad=(46, 16), border=YEL)


def sc_c2_other(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c2_other", 0.15, [("兵の数のほかにも、", 56, WHITE), ("地形・不意打ち・空からの支援", 56, YEL)], 960, 330, pad=(48, 20), border=YEL)
    Cd(ctx, t, "c2_lab", 0.2, [("地形などの効き目を数字にした記録は、", 46, WHITE), ("見つかっていません", 46, WHITE)], 960, 640, pad=(44, 16))


def sc_c2_found(ctx, t):
    sc_found(ctx, t, "c2_found", None, [(0.15, None, [("1回ごとに勝ちやすくても、", 56, WHITE), ("勝ち続けるのは、別の話", 56, YEL)])])


# ============================================================
# 3 2倍台と3倍以上で、ちがいはある？
# ============================================================
BAR_CENTERS = [290, 530, 770, 1010]


def sc_c3_a(ctx, t):
    desk(ctx, t)
    t_k = ch_start(3) + CARD_HOLD[3] + 0.1
    third = 0.5 + 0.5 * seg(t, Sk("c3_q", 0.75), Sk("c3_q", 0.75) + 0.8)
    draw_3v1(ctx, t, a=fade(t, t_k, 0.4), u=0.4 + 0.6 * ease_out(clamp01((t - t_k) / 1.4)), third=third)


def sc_c3_def(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c3_def", 0.15, R("2倍台＝2倍から3倍", sz=90, col=YEL), 960, 400, pad=(56, 26), border=YEL)


def sc_c3_think(ctx, t):
    desk(ctx, t)
    draw_3v1(ctx, t)


def sc_c3_pick(ctx, t):
    card_scene(ctx, t)
    bar_chart(ctx, t, BAR_CENTERS, [None] * 4)
    pred_cards(ctx, t, Sk("c3_pick", 0.2), None, PRED3, PRED3_X, 810, size=64)


def sc_c3_gen(ctx, t):
    card_scene(ctx, t)
    a_fn, _c = grid_fade(t, Sk("c3_gen", 0.15), 0.03, 0, None, 0)
    bust_grid(ctx, t, 150, 80, a_fn)
    Cd(ctx, t, "c3_gen", 0.2, [("2倍台", 64, WHITE), ("将軍 1万人", 96, YEL)], 1400, 400, pad=(50, 20), border=YEL)


TBL3_HDR = ["", "2倍台", "3倍以上"]
TBL3_ROWS = [("中央値", [f"{S_2X['med']}戦目", f"{S_3UP['med']}戦目"]), ("1戦目で負け\n/1万人の将軍", [f"{S_2X['first1']}人", f"{S_3UP['first1']}人"]),
             ("いちばん長い連勝", [f"{S_2X['best']}連勝", f"{S_3UP['best']}連勝"])]


def sc_c3_ans(ctx, t):
    card_scene(ctx, t)
    draw_table(ctx, t, 190, 110, [520, 500, 500], 100, 150, TBL3_HDR, TBL3_ROWS, SC_START["c3_ans"] + 0.2, [Sk("c3_ans", 0.55), 1e9, 1e9])
    pred_cards(ctx, t, SC_START["c3_ans"] + 0.3, None, PRED3, PRED3_X, 810, size=64, hl=1, hl_t=Sk("c3_ans", 0.55))


def sc_c3_bars(ctx, t):
    card_scene(ctx, t)
    tb = [Sk("c3_74", 0.35), Sk("c3_74", 0.45), Sk("c3_77", 0.3), Sk("c3_74", 0.2)]
    bar_chart(ctx, t, BAR_CENTERS, tb)
    Cd(ctx, t, "c3_77", 0.2, [("2倍台", 50, WHITE), ("77回", 120, YEL), ("/100回　/109例", 40, WHITE)], 1570, 280, pad=(44, 16), border=YEL)
    Cd(ctx, t, "c3_74", 0.1, [("3倍以上", 50, WHITE), ("74回", 120, YEL), ("/100回　/183例", 40, WHITE)], 1570, 600, pad=(44, 16), border=YEL)


def sc_c3_tbl(ctx, t):
    card_scene(ctx, t)
    draw_table(ctx, t, 190, 110, [520, 500, 500], 100, 150, TBL3_HDR, TBL3_ROWS, SC_START["c3_tbl"] - 10, [None, Sk("c3_first", 0.4), Sk("c3_streak", 0.4)])


def sc_c3_luck(ctx, t):
    card_scene(ctx, t)
    a_fn, _c = grid_fade(t, None, 0, 0, None, 0)
    bust_grid(ctx, t, 150, 80, a_fn)
    k = 37
    r_, c_ = divmod(k, 10)
    ring(ctx, 150 + c_ * 64 + 32, 80 + r_ * 80 + 36, 44, GOLD, a=fade(t, Sk("c3_luck", 0.25), 0.3))
    Cd(ctx, t, "c3_luck", 0.1, R("最良は1人の値", sz=64, col=YEL), 1400, 330, pad=(44, 16), border=YEL)
    Cd(ctx, t, "c3_luck", 0.55, R("ゆれやすい数字", sz=64), 1400, 520, pad=(44, 16), border=YEL)


def sc_c3_diff(ctx, t):
    card_scene(ctx, t)
    tb = Sk("c3_diff", 0.05)
    bar_chart(ctx, t, [520, 880], [tb, tb], bw=200, wob=[14, 11])
    Cd(ctx, t, "c3_diff", 0.15, [("差は", 56, WHITE), ("100回に3回", 96, YEL)], 1500, 290, pad=(48, 18), border=YEL)
    Cd(ctx, t, "c3_diff", 0.55, [("この例の数では、", 46, WHITE), ("たまたまでも出る差", 46, WHITE)], 1500, 560, pad=(44, 16))


def sc_c3_weak(ctx, t):
    desk(ctx, t)
    draw_3v1(ctx, t, shake=3 * math.sin(t * 3.0))
    Cd(ctx, t, "c3_weak", 0.35, R("差が見えない", sz=110, col=YEL), 960, 160, pad=(56, 22), border=YEL)


def sc_c3_found(ctx, t):
    sc_found(ctx, t, "c3_found", None, [(0.15, 0.55, [("2倍台と3倍以上で", 60, WHITE), ("差が見えない", 90, YEL)]), (0.57, None, [("3倍以上をまとめても、", 56, WHITE), ("2倍台より勝ちやすくはならなかった", 56, YEL)])])


# ============================================================
# 4 何倍の兵がいれば、負けなくなる？
# ============================================================
def sc_c4_a(ctx, t):
    desk(ctx, t)
    t_k = ch_start(4) + CARD_HOLD[4] + 0.1
    draw_ring(ctx, t, a=fade(t, t_k, 0.4), u=ease_out(clamp01((t - t_k) / 1.4)))


def sc_c4_think(ctx, t):
    desk(ctx, t)
    draw_ring(ctx, t, ghost=True, a=0.85 + 0.15 * math.sin(t * 2.2))


TBL4_HDR = ["", "攻めた側の勝ち\n/100回", "記録の数", "中央値", "1戦目で負け\n/1万人"]
TBL4_ROWS = [("3倍以上", [f"{PCT['3倍以上']}回", f"{NREC['3倍以上']}例", f"{S_3UP['med']}戦目", f"{S_3UP['first1']}人"]),
             ("6〜8倍", [f"{PCT['6〜8倍']}回", f"{NREC['6〜8倍']}例", f"{S_68['med']}戦目", f"{S_68['first1']}人"]),
             ("8倍以上", [f"{PCT['8倍以上']}回", f"{NREC['8倍以上']}例", "負けなし", f"{S_8UP['first1']}人"]),
             ("同じくらい", [f"{PCT['1〜2倍']}回", f"{NREC['1〜2倍']}例", f"{S_SAME['med']}戦目", f"{S_SAME['first1']}人"])]
TBL4_COLW = [280, 340, 340, 340, 340]


def sc_c4_36(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c4_36", 0.45, [("3〜6倍", 56, WHITE), (f"{PCT['3〜6倍']}回", 130, YEL), (f"/100回　/{NREC['3〜6倍']}例", 40, WHITE)], 960, 330, pad=(56, 22), border=YEL)
    Cd(ctx, t, "c4_low", 0.2, R("2倍台の77回と、大きくは変わらない", sz=60), 960, 640, pad=(44, 16), border=YEL)


def sc_c4_68(ctx, t):
    desk(ctx, t)
    tin = [Sk("c4_68", 0.1 + 0.07 * i) for i in range(6)] + [Sk("c4_68", 0.8)]
    draw_nv1(ctx, t, 7, t_in=tin)
    pred_cards(ctx, t, Sk("c4_pick", 0.2), None, PRED4, PRED2_X, 170, size=64)


def sc_c4_ans(ctx, t):
    graph_base(ctx, t, None)
    hist_plot(ctx, t, S_68["hist"], Sk("c4_ans", 0.1))
    vline(ctx, hist_x(S_68["med"]), PLOT[1] - 30, PLOT[3], GOLD, a=fade(t, Sk("c4_ans", 0.35), 0.3))
    Cd(ctx, t, "c4_ans", 0.3, [("中央値", 46, WHITE), ("6戦目", 100, YEL), ("/1万人の将軍", 40, WHITE)], 1450, 290, pad=(44, 16), border=GOLD)
    pred_cards(ctx, t, SC_START["c4_ans"] + 0.3, None, PRED4, PRED2_X, 810, size=64, hl=1, hl_t=Sk("c4_ans", 0.4))


def sc_c4_17(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c4_17", 0.05, [("6〜8倍", 56, WHITE), ("記録は17回だけ", 90, YEL)], 960, 400, t1=Sk("c4_88", 0.0) - 0.2, pad=(52, 20), border=YEL)
    Cd(ctx, t, "c4_88", 0.1, [("6〜8倍", 56, WHITE), ("88回", 130, YEL), ("/100回　/17例", 40, WHITE)], 960, 400, t1=Sk("c4_guide", 0.0) - 0.2, pad=(52, 20), border=YEL)
    Cd(ctx, t, "c4_guide", 0.1, [("17例なので", 60, WHITE), ("目安", 130, YEL)], 960, 400, pad=(52, 20), border=YEL)


def sc_c4_12(ctx, t):
    card_scene(ctx, t)
    a_fn, c_fn = grid_fade(t, None, 0, 12, Sk("c4_12", 0.3), 0.08)
    bust_grid(ctx, t, 150, 80, a_fn, cross_fn=c_fn)
    Cd(ctx, t, "c4_12", 0.1, [("1戦目で負け", 52, WHITE), ("同じくらいの兵　100人に43人", 52, WHITE), ("→ 6〜8倍　100人に12人", 64, YEL), ("1209人 /1万人", 40, WHITE)], 1400, 430, pad=(44, 18), border=YEL)


def sc_c4_73(ctx, t):
    graph_base(ctx, t, None)
    hist_plot(ctx, t, S_68["hist"], SC_START["c4_73"] - 10)
    a = fade(t, Sk("c4_73", 0.4), 0.3)
    if a > 0.003:
        arrow2(ctx, (1500, 540), (1780, 540), GREENC, 9, a, head=28)
    Cd(ctx, t, "c4_73", 0.4, [("最良 73連勝", 64, YEL), ("→ グラフの外", 44, WHITE)], 1450, 250, pad=(44, 16), border=GREENC)
    Cd(ctx, t, "c4_28", 0.2, [("10連勝以上", 52, WHITE), ("2757人 /1万人", 64, YEL)], 1450, 420, pad=(44, 16), border=GREENC)


def sc_c4_8(ctx, t):
    desk(ctx, t)
    tin = [Sk("c4_8", 0.1 + 0.07 * i) for i in range(8)]
    draw_nv1(ctx, t, 8, t_in=tin)
    Cd(ctx, t, "c4_22", 0.1, [("8倍以上", 56, WHITE), ("記録は22回だけ", 84, YEL), ("/22例", 40, WHITE)], 960, 175, pad=(48, 16), border=YEL)


def sc_c4_all(ctx, t):
    card_scene(ctx, t)
    a_fn, _c = grid_fade(t, Sk("c4_all", 0.1), 0.03, 0, None, 0)
    bust_grid(ctx, t, 150, 80, a_fn)
    Cd(ctx, t, "c4_all", 0.15, R("22回すべて勝ち", sz=72, col=YEL), 1400, 330, pad=(46, 18), border=YEL)
    Cd(ctx, t, "c4_none", 0.1, [("8倍以上", 56, WHITE), ("将軍は1人も負けない", 60, YEL)], 1400, 570, pad=(46, 18), border=YEL)


def sc_c4_just(ctx, t):
    card_scene(ctx, t)
    Cd(ctx, t, "c4_just", 0.1, R("記録は22例だけ", sz=84), 960, 300, pad=(52, 22), border=YEL)
    Cd(ctx, t, "c4_23", 0.1, R("23回目は？", sz=130, col=YEL), 960, 600, pad=(60, 26), border=YEL)


def sc_c4_found(ctx, t):
    card_scene(ctx, t)
    tr = [Sk("c4_found", 0.1), Sk("c4_found", 0.3), Sk("c4_found", 0.5), Sk("c4_found", 0.7)]
    draw_table(ctx, t, 140, 100, TBL4_COLW, 110, 130, TBL4_HDR, TBL4_ROWS, SC_START["c4_found"] - 10, tr, vsize=70)
    Cd(ctx, t, "c4_found", 0.05, R("分かったこと", sz=70, col=YEL), 960, 825, pad=(48, 14), border=YEL)


# ============================================================
# 5 まとめ
# ============================================================
def sc_c5_a(ctx, t):
    tt = Sk("c5_a2", 0.0) - 0.1
    if t < tt:
        desk(ctx, t)
        t_k = ch_start(5) + CARD_HOLD[5] + 0.1
        draw_3v1(ctx, t, a=fade(t, t_k, 0.4), u=0.4 + 0.6 * ease_out(clamp01((t - t_k) / 1.4)))
        Cd(ctx, t, "c5_a", 0.35, [("1回の戦いなら", 56, WHITE), ("74回", 130, YEL), ("/100回", 40, WHITE)], 1560, 500, t1=tt, pad=(48, 18), border=YEL)
    else:
        card_scene(ctx, t)
        a_fn, c_fn = grid_fade(t, None, 0, 58, tt + 0.6, 0.04)
        bust_grid(ctx, t, 150, 80, a_fn, cross_fn=c_fn)
        card(ctx, t, tt + 0.1, None, [("3倍でも、", 64, WHITE), ("半分は3戦目までに負け", 64, YEL)], 1400, 430, pad=(48, 20), border=YEL)


def sc_c5_b(ctx, t):
    desk(ctx, t)
    tin = [Sk("c5_b", 0.1 + 0.07 * i) for i in range(8)]
    draw_nv1(ctx, t, 8, t_in=tin)
    Cd(ctx, t, "c5_b", 0.1, [("負けが消えたのは　8倍をこえてから", 64, YEL), ("/22例", 40, WHITE)], 960, 175, pad=(48, 16), border=YEL)


def sc_c5_c(ctx, t):
    desk(ctx, t)
    tin = [Sk("c5_c", 0.15 + 0.1 * i) for i in range(8)]
    draw_nv1(ctx, t, 8, t_in=tin)
    Cd(ctx, t, "c5_c", 0.1, R("あなたなら、何倍の兵をそろえてから攻めますか？", sz=60), 960, 170, pad=(48, 18), border=YEL)


def sc_c5_close(ctx, t):
    desk(ctx, t)
    stand(ctx, 330, 905 + 3 * math.sin(t * 2.0) * 0.3, 600)
    Cd(ctx, t, "c5_ch", 0.1, [("めでたしかめ", 110, YEL), ("身近な疑問を", 54, WHITE), ("シミュレーションで確かめる", 54, WHITE)], 1130, 300, pad=(60, 24), border=YEL)
    Cd(ctx, t, "c5_sub", 0.25, [("チャンネル登録", 90, WHITE)], 1400, 800, pad=(50, 22), bg="#c8372d")


END_SUB = ["よければ", "チャンネル登録・高評価", "お願いします"]


def end_rows():
    return [("同じくらいの兵", f"中央値 {S_SAME['med']}戦目"), ("3倍以上", f"中央値 {S_3UP['med']}戦目"), ("6〜8倍", f"中央値 {S_68['med']}戦目"),
            ("8倍以上", f"負けなし（{NREC['8倍以上']}例）")]


def sc_end(ctx, t):
    desk(ctx, t)
    t0 = T_ES
    b = fade(t, t0 + 0.4, 0.4)
    panel(ctx, [("答え", 64, YEL)], 490, 85, a=b, pad=(44, 6), r=20)
    for k, (lab, val) in enumerate(end_rows()):
        panel(ctx, [(lab, 42, WHITE), (val, 62, YEL)], 490, 255 + 205 * k, a=b, pad=(40, 14))
    t9 = T_ES + 0.5
    if t >= t9:
        stand(ctx, 1500, 905, 470, a=fade(t, t9 + 0.1, 0.4))
        panel(ctx, [(s_, 56, YEL if k == 1 else WHITE) for k, s_ in enumerate(END_SUB)], 1480, 270, a=fade(t, t9 + 0.3, 0.4))


# ============================================================
# 区切り（ここまで／ここから・小さな亀が歩く）
# ============================================================
EC_LEFT = ("同じくらいの兵は 中央値2戦目", "3倍以上の兵は 中央値3戦目")
EC_RIGHT = ("2倍台と3倍で、ちがいは？", "何倍なら、負けなくなる？")
EC_FADE = 0.35
EC_BG = "#3a2a1a"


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


BELLS = [Sk("c1_med", 0.3), Sk("c2_ans", 0.3), Sk("c3_ans", 0.3), Sk("c4_ans", 0.3)]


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
# 確認用の静止画（要所）
# ============================================================
def still_list():
    return [
        ("1_open", "0:02 問い（机の上の駒）", 2.0),
        ("2_war", "戦歴の帯（勝ち・勝ち・空の枠）", Sk("c0_when", 0.9)),
        ("3_c1_lot", "くじの箱と将軍", Sk("c1_57", 0.9)),
        ("4_c1_hist", "問い1の答え 中央値2戦目", Sk("c1_half", 0.8)),
        ("5_c2_steps", "100人の将軍 74→55→42", Ek("c2_half") - 0.3),
        ("6_c2_cmp", "同じくらい｜3倍以上 の表", Ek("c2_one") + 0.6),
        ("7_rest", "区切り", T_RS0 + 2.0),
        ("8_c3_bars", "2倍台と3倍以上の棒", Ek("c3_74") - 0.3),
        ("9_c4_ans", "6〜8倍の山 中央値6戦目", Ek("c4_ans") - 0.4),
        ("10_c4_found", "4段の表", Ek("c4_found") - 0.5),
        ("11_c5_close", "チャンネル紹介", Sk("c5_sub", 0.9)),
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


WATCH = ["兵力", "師団", "中央値", "何戦目", "連勝", "将軍", "攻める", "守る", "勝ち", "負け", "近代", "戦国時代", "記録", "兵が", "3倍", "6倍", "8倍", "2倍台", "目安"]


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
    _fr("グラフの枠(問い1)", "c1_graph", "c1_graph"), _fr("グラフの枠(中央値の帯)", "c1_rank", "c1_rank"), _fr("グラフの枠(問い1の答え)", "c1_hist", "c1_med"),
    _fr("グラフの枠(最良15連勝)", "c1_best", "c1_best"), _fr("グラフの枠(10連勝以上)", "c1_ten", "c1_ten"),
    _fr("表の枠(同じくらい｜3倍以上)", "c2_cmp", "c2_cmp"), _fr("グラフの枠(3倍以上)", "c2_ans", "c2_ans"), _fr("グラフの枠(3倍以上の最良)", "c2_best", "c2_best"),
    _fr("棒グラフの枠(問い3)", "c3_pick", "c3_pick"), _fr("表の枠(2倍台｜3倍以上)", "c3_ans", "c3_ans"), _fr("棒グラフ(2倍台・3倍以上)", "c3_bars", "c3_77"),
    _fr("表の枠(問い3の続き)", "c3_tbl", "c3_first"), _fr("グラフの枠(6〜8倍)", "c4_ans", "c4_ans"),
    _fr("グラフの枠(6〜8倍の最良)", "c4_73", "c4_73"),
    _val("札「57回」", "c1_ans", 0.3), _val("札「40回」", "c1_less", 0.2), _val("札「中央値 2戦目」", "c1_med", 0.3), _val("札「4341人」", "c1_worst", 0.3),
    _val("札「最良 15連勝」", "c1_best", 0.5), _val("札「74回(3倍以上)」", "c2_74", 0.1), _val("札「中央値 3戦目」", "c2_ans", 0.3), _val("札「2572人」", "c2_26", 0.3),
    _val("札「最良 28連勝」", "c2_best", 0.5), _val("札「77回」", "c3_77", 0.2), _val("札「74回」", "c3_74", 0.1), _val("札「中央値 6戦目」", "c4_ans", 0.3),
    _val("札「88回」", "c4_88", 0.1), _val("札「最良 73連勝」", "c4_73", 0.4), _val("札「22回すべて勝ち」", "c4_all", 0.15),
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
    md = md[:md.index("## 守った決まり")] if "## 守った決まり" in md else md
    ok = {float(m.replace(",", "")) for m in _re.findall(NUM_RE, md)}
    ok |= set(float(x) for x in range(0, 61))                      # 問いの番号・目盛り・年表
    ok |= {1900.0, 1950.0, 2000.0}                                 # 年表の目盛り（1900・1950・2000だけ。Fable の絵の案 2-5）
    ok |= {float(v) for nm_ in ("1〜2倍", "2〜3倍", "3倍以上", "6〜8倍", "8倍以上") for v in (SIM[nm_]["med"], SIM[nm_]["first1"], SIM[nm_]["ten"])}
    ok |= {float(v) for v in LADDER}
    return ok


# ============================================================
# 絵の部品と札・文字の重なりの点検（overlap_parts.md）
# ============================================================
# 意図した重ね: (部品の kind, 札・文字の正規表現, 理由)。駒の上の記号・将軍の印のうすい×は絵そのものの一部で、文字ではない
OVERLAP_OK = []
KOMA_STAT = {"koma": 0, "sym": 0}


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
    if k in ("koma", "bust", "stand", "kuji"):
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
            for p_ in parts:
                if p_["kind"] == "koma":
                    KOMA_STAT["koma"] += 1
                    KOMA_STAT["sym"] += 1 if p_.get("sym") else 0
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
    A("台本: 「守った決まり」「概要欄に書く前提」は声にしない", not any(("守った決まり" in v[1] or "概要欄に書く前提" in v[1]) for v in LINES.values()))
    V("台本: 声は 0.5秒から（0〜0.5秒は絵だけ）", S("c0_0"), 0.5, 1e-6)
    l0 = [it.id for it in tl.items if isinstance(it, lf.Line) and it.id.startswith("c0_")]
    gaps0 = [S(b) - E(a) for a, b in zip(l0, l0[1:])]
    okg = [0.3] + [trial_gap(k_) for k_ in ANCH if k_.startswith("c0_")] if PACE_TRIAL else [0.3]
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
    digits0 = set()
    for it in tl.items:
        if isinstance(it, lf.Line) and it.id.startswith("c0_") and S(it.id) < S(ID["c0_era"]):
            digits0 |= set(_re.findall(r"\d[\d,]*", split_reading(it.text)[0]))
    A(f"台本: 冒頭（「もとにしたのは」の前）の声の数字は「3倍」「1万人」だけ（数字の字: {sorted(digits0)}）", digits0 == {"3", "1"})
    print(f"  参考: 「もとにしたのは」は {S(ID['c0_era']):.1f}秒（偽の声）")
    exp = [("c1_ans", f"{PCT['1〜2倍']}回"), ("c1_less", f"{PCT['1倍未満']}回"), ("c1_57", f"{PCT['1〜2倍']}本"), ("c1_worst", f"{100 - round(PCT['1〜2倍'])}本"),
           ("c1_worst", f"{ihalf(S_SAME['first1'] / 100)}人"), ("c1_med", f"{S_SAME['med']}戦目"), ("c1_half", f"{S_SAME['med']}戦目"),
           ("c1_best", f"{S_SAME['best']}連勝"), ("c1_best", f"{S_SAME['best'] + 1}戦目"),
           ("c2_74", f"{PCT['3倍以上']}回"), ("c2_ans", f"{S_3UP['med']}戦目"), ("c2_26", f"{ihalf(S_3UP['first1'] / 100)}人"), ("c2_best", f"{S_3UP['best']}連勝"),
           ("c2_ten2", f"{ihalf(S_3UP['ten'] / 100)}人"), ("c2_why", f"{PCT['3倍以上']}回"), ("c2_steps", f"{LADDER[0]}人"), ("c2_steps", f"{LADDER[1]}人"),
           ("c2_steps", f"{LADDER[2]}人"), ("c2_q", f"{S_SAME['med']}戦目"),
           ("c3_ans", f"{S_2X['med']}戦目"), ("c3_77", f"{PCT['2〜3倍']}回"), ("c3_74", f"{PCT['3倍以上']}回"), ("c3_first", f"{ihalf(S_2X['first1'] / 100)}人"),
           ("c3_first", f"{ihalf(S_3UP['first1'] / 100)}人"), ("c3_streak", f"{S_2X['best']}連勝"), ("c3_streak", f"{S_3UP['best']}連勝"),
           ("c3_diff", f"{PCT['2〜3倍'] - PCT['3倍以上']}回"),
           ("c4_36", f"{PCT['3〜6倍']}回"), ("c4_36", "6倍"), ("c4_ans", f"{S_68['med']}戦目"), ("c4_17", f"{NREC['6〜8倍']}回"),
           ("c4_88", f"{PCT['6〜8倍']}回"), ("c4_12", f"{ihalf(S_68['first1'] / 100)}人"), ("c4_12", f"{ihalf(S_SAME['first1'] / 100)}人"),
           ("c4_73", f"{S_68['best']}連勝"), ("c4_28", f"{ihalf(S_68['ten'] / 100)}人"), ("c4_22", f"{NREC['8倍以上']}回"),
           ("c5_a", f"{PCT['3倍以上']}回"), ("c5_a2", f"{S_3UP['med']}戦目"), ("c5_b", "8倍")]
    bad_ = [(k, s_) for k, s_ in exp if s_ not in txt(k)]
    A(f"声の数字 {len(exp)} か所が試算（sanbai_rough.py の計算・numbers.md と一致を確認済み）・記録の割合（DATA.md 表A）の値と同じ: 食い違い {bad_}", not bad_)
    A(f"試算: numbers.md の 6行（中央値・1戦目で負け・10連勝以上・いちばん長い連勝・記録の割合・例数）と1戦ごとに残る将軍が計算と一致（起動時に assert 済み）・残る将軍 {LADDER}",
      len(_NM) == 6 and LADDER == [74, 55, 42])
    A(f"記録の割合（表Aを例数で束ねた）: 1倍未満{PCT['1倍未満']}・1〜2倍{PCT['1〜2倍']}・2倍台{PCT['2〜3倍']}・3倍以上{PCT['3倍以上']}・3〜6倍{PCT['3〜6倍']}・6〜8倍{PCT['6〜8倍']}・8倍以上{PCT['8倍以上']}／例数 {NREC['1倍未満']}・{NREC['1〜2倍']}・{NREC['2〜3倍']}・{NREC['3倍以上']}・{NREC['3〜6倍']}・{NREC['6〜8倍']}・{NREC['8倍以上']}",
      (PCT["1倍未満"], PCT["1〜2倍"], PCT["2〜3倍"], PCT["3倍以上"], PCT["3〜6倍"], PCT["6〜8倍"], PCT["8倍以上"]) == (40, 57, 77, 74, 69, 88, 100))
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
        A(f"冒頭: 声は0.5秒から「兵が」（{S('c0_0'):.1f}秒）・最初の文は5秒以内に終わる（{E('c0_0'):.1f}秒）",
          txt("c0_q").startswith("兵が") and ID["c0_q"] == "c0_0" and E("c0_0") < 5.0)
        tokens = [("57回", "c1_ans"), ("40回", "c1_less"), ("2戦目", "c1_med"), ("4341人", "c1_worst"), ("最良 15連勝", "c1_best"), ("41人", "c1_ten"),
                  ("74回", "c2_74"), ("2572人", "c2_26"), ("最良 28連勝", "c2_best"), ("77回", "c3_77"), ("74回", "c3_74"), ("88回", "c4_88"),
                  ("最良 73連勝", "c4_73"), ("22回すべて勝ち", "c4_all"), ("2757人 /1万人", "c4_28")]
        for tok, key in tokens:
            n_ = LINES[ID[key]][0]
            fr_ch = [f for f in frames if S(f"ch{n_}") <= f[0]]
            ft = first_seen(fr_ch, lambda s_, e, tok=tok: s_ == tok)
            lim = S(ID[key]) - 0.3
            A(f"画面の「{tok}」は声の文（{key}）の頭 {S(ID[key]):.1f}秒の 0.3秒前より早く出ない（初出 {ft if ft is None else round(ft, 2)}秒）", ft is not None and ft >= lim)
        # 答えの前に、答えの向き（何戦目・何人・何連勝）を出さない
        for n_, key, toks in ((1, "c1_med", ("2戦目", "4341人", "15連勝", "41人")), (2, "c2_ans", ("2572人", "28連勝", "518人", "74回", "4回に1回")),
                              (3, "c3_ans", ("2333人", "34連勝")), (4, "c4_ans", ("1209人", "73連勝", "2757人", "88回"))):
            early = sorted({e[0] for t_, e in allt if S(f"ch{n_}") <= t_ < S(ID[key]) - 0.3 and any(tk in e[0] for tk in toks)})
            A(f"答えの前（問い{n_}の {_ts(S(ID[key]))} より前）に、答えの数の札を出さない: {early}", not early)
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
        bad_words = sorted({e[0] for t_, e in allt if not e[0].startswith("字幕: ") and any(w in e[0] for w in ("襲", "血", "殺", "倒れ", "死"))})
        A(f"画面の札・図に「襲」「血」「殺」「倒れ」「死」の文字を出さない（字幕は台本のまま）: {bad_words}", not bad_words)
        _cl = _check_long_mod()
        short_t = _cl.short_texts(frames) if _cl else []
        for a_, b_, s_, need_ in short_t[:16]:
            print(f"  札の表示時間 {_ts(a_)}〜{_ts(b_)} {b_ - a_:.1f}秒／要 {need_:.1f}秒 「{s_[:30]}」")
        A(f"札の表示時間: 画面の文字は「文字数÷8＋1秒」以上出る（字幕・カウンターは除く）: 足りない {len(short_t)} 件", not short_t)
        labs = {e[0] for t_, e in allt}
        units = sorted(u_ for u_ in ("/1万人", "/100本", "/1万人の将軍") if u_ in labs)
        A(f"分母の札（/1万人・/100本・/1万人の将軍）と、記録の割合の分母（/100回　/273例 など）が出る: {units}",
          units == ["/100本", "/1万人", "/1万人の将軍"] and any(l_.startswith("/100回") for l_ in labs) and "/100回　/273例" in labs and "/100回　/183例" in labs)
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
        A(f"駒: 画面に出た駒 {KOMA_STAT['koma']} 回のどれにも、上の面の記号（四角に×）が描いてある（記号なし {KOMA_STAT['koma'] - KOMA_STAT['sym']}）",
          KOMA_STAT["koma"] > 0 and KOMA_STAT["koma"] == KOMA_STAT["sym"])
        if "--no-ovstills" not in sys.argv:
            overlap_stills(bad_p)
    flat_ = [(n_, float(v), float(e), tol) for n_, v, e, tol in checks]
    check_answers(flat_)
    print(f"場面の照合 {len(flat_)} 件 OK" + (f"（注意 {len(WARNS)} 件）" if WARNS else ""))
    return len(flat_)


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

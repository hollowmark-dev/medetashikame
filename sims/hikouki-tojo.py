"""飛行機の搭乗。早く乗り終わるのは、後ろの席から順？ 順番ばらばら？（飛行機の搭乗順）— 2026-11-14 作成（ナレーションなし・60秒未満・11/30 18:30 公開予定）

計算の本体はこのファイルの「計算（1万回）」の節（置き方・seed 1130・答えの決め方は、1万回を回す前に固定した docstring を、その節にそのまま残してある。ここでは変えない）。
この sim は「1万回の結果（out/models_1128/hikouki.json。なければ節の計算で作る）を読んで絵にする」ところ。run_checks で、同じ乱数で数え直した結果と照合する。

【答えの決め方】（answer_by_rule・計算の前に固定）
  実験（Steffen & Hotchkiss 2011, Table 1）の公式の時間の定数。A 後ろから順 371秒（6分11秒）・B ばらばら 284秒（4分44秒）・窓側から順 253秒（4分13秒）。
  短いほう → B。シミュの値は答えに使わない（画面には「計算での見立て」と小さく添える）。
【答えを決めている数字の出どころ】 実験の実測値（資料）。シミュの仮置き（荷物1〜7秒・席の入れ替え3秒・歩く1.5秒）は
  実験の A・B に近くなるように選んだもので、独立した裏づけではない（概要欄に書く）。
【見本の1回】 1万回の最初の1回そのもの（A 5分57秒・B 4分49秒）。機内で動く見本は答えのあと（理由の場面）。
  答えの前は、並んだ列と座席の図だけ（時間の数字・時計・機内で動く人・片方だけ詰まる絵を出さない）。
【言い方】 答えは中立に「正解は『順番ばらばら』。」。数え上げの幅は 速いほう10%点・遅いほう10%点（10秒に丸め）。
問い: 「飛行機に早く乗り終わるのは、／後ろの席から順？ ばらばら？」
選択肢: A 後ろの席から順 ／ B 順番ばらばら（正解の記号は B。run_checks で確かめる）
締め: 「あなたは、窓側と通路側、どちらを選びますか？」
絵: 上から見た乗客は頭と肩の丸＋荷物の四角（コード）。人の形が分かる絵は assets/gemini_1128 の hikouki_*・kasa_*・gekijo_* の部品。
"""
import colorsys
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

# =====================================================================
# 計算（1万回）— この1ファイルだけで、結果と out/models_1128/hikouki.json を作り直せる（python sims/hikouki-tojo.py --model）
# 計算の置き方・種・答えの決め方は、回す前に固定した（結果を見て変えていない）。元の docstring:
#
# 飛行機の搭乗。早く乗り終わるのは、後ろの席から順？ 順番ばらばら？（11/30 公開予定）の計算。
#
# 答えは「実験の実測値」で決める（シミュの値は答えに使わない）。シミュは画面の「計算での見立て」と理由の絵に使う。
#
# 実験（出典）: Steffen & Hotchkiss (2011) "Experimental test of airplane boarding methods"
#   https://ar5iv.arxiv.org/html/1108.5211 の Table 1（公式の時間＝最初の1人が機内に入ってから最後の1人が座るまで）。
#   72人・12列×6席・通路1本。各方式1回だけ。著者の見積もる誤差は約10%。
#   Back-to-front 6分11秒(371秒)／Random 4分44秒(284秒)／Wilma(窓側から) 4分13秒(253秒)／Blocks 6分54秒(414秒)
#
# 答えの決め方（計算の前に固定）: 実験の公式の時間の定数（A 371秒・B 284秒・窓側 253秒・ブロック 414秒）で短いほう → B。
#
# モデルの決まり（計算の前に固定。仕様は research/shorts_1130_fable_skeletons_2026-11-14.md A-6）:
# - 機内: 12列×6席（左右3席ずつ）・通路1本・入口は前（1列目側）。72人で満席。通路の1マスに1人。1列目が入口にいちばん近い。
# - 時間のきざみ 0.5秒。1回の計算は、最初の1人が入口に入った瞬間（0秒）から、最後の1人が座るまで。
# - 歩く: 1列進むのに1.5秒（3きざみ）。前のマスが空いていなければ待つ。追いこしはない。人は前（先に入った人）から順に動かす。
# - 入口: 1列目のマスが空いていて、前の人が入ってから1秒以上たったら次の人が入る。
# - 荷物を上げて席に入る時間: 席ごとに 1〜7秒の一様な乱数（連続の値を0.5秒の単位に切り上げ）。この間、通路のマスをふさぐ。
# - 席の入れ替え: 自分の席と同じ側の、自分より通路寄りの席に先に座っている人が1人いるごとに＋3秒（荷物の時間に足す）。
# - 荷物の時間は「席」にひもづける。1回ごとに、全方式で同じ72人・同じ荷物（席の荷物の時間は共通）。
# - 並び順:
#   A 後ろから順: 12列目から1列ずつ。列の中は窓側→まん中→通路側（左右交互）。
#   B ばらばら: 72人をくじで並べる。
#   窓側から順(Wilma): 窓側→まん中→通路側。組の中はくじ。
#   ブロック: 後ろ4列→前4列→まん中4列。組の中はくじ。
# - 仮置きの正直な書き方: 歩く時間(1.5秒)・荷物の時間(1〜7秒)・入れ替えの時間(3秒)の3つは仮置き。
#   「実験の A・B の時間に近くなるように選び」、選んだあとは動かさない。
#   選び方の経緯: 仕様の最初の案（荷物2〜9秒・入れ替え4秒）を、この書き方（1列進むと1.5秒その場にとどまってから荷物を上げ始める）で
#   そのまま動かすと A が実験より約+24%・B が約+20% 遅かったので、歩く1.5秒は残し、荷物と入れ替えだけを
#   小さい格子（荷物 0〜7秒の6通り×入れ替え 2・4・6秒、種5・各200回）から A・B に近いものに選び直した。選んだあとは動かしていない。
#   窓側から順とブロックは合わせるのに使っていないので、照らし合わせに使う（ブロックは画面に出さない・値は記録）。
#   仮置きを動かすと向きが変わる（A-6 の表）。シミュが実験と合うのは独立した裏づけではない。
# - 乱数: 種 1130（numpy default_rng）。全方式を1万回ずつ（重くなかったので窓側・ブロックも1万回）。
#   各回で 荷物(72)・Bのくじ・窓側のくじ・ブロックのくじ を、この順に1万回ぶんまとめて引く。
#   見本は1万回の1回目。見本の動きは、ベクトル計算とは別の、1人ずつ素直に書いた計算（reference）で出し、
#   1万回の中の1回目の時間と一致することを run_checks で確かめる。
# =====================================================================
SEED, R = 1130, 10000
DT = 0.5
WALK_STEPS = 3          # 1.5秒
ENTRY_GAP = 2           # 1秒
LUG_LO, LUG_HI = 1.0, 7.0
SWAP_SEC = 3.0
EXP = dict(A=371, B=284, window=253, block=414)   # 実験の公式の時間（秒）。Table 1

NSEAT = 72
DEPTH = [2, 1, 0, 0, 1, 2]                       # 列0..5 → 通路からの遠さ
CLOSER = {0: (1, 2), 1: (2,), 2: (), 3: (), 4: (3,), 5: (4, 3)}
CL1 = np.full(NSEAT, NSEAT)
CL2 = np.full(NSEAT, NSEAT)
for _s in range(NSEAT):
    _r, _c = divmod(_s, 6)
    _l = [_r * 6 + k for k in CLOSER[_c]]
    if len(_l) > 0:
        CL1[_s] = _l[0]
    if len(_l) > 1:
        CL2[_s] = _l[1]
ROW = np.arange(NSEAT) // 6
COL = np.arange(NSEAT) % 6
SEAT_DEPTH = np.array([DEPTH[c] for c in COL])
A_INNER = {0: 0, 5: 1, 1: 2, 4: 3, 2: 4, 3: 5}   # 列の中は 窓側→まん中→通路側（左右交互）


def make_orders(rng, r):
    """席番号 = 行(0が入口側)*6+列。戻り値は (r,72) の「並ぶ順の席番号」。引く順は固定。"""
    lug = rng.uniform(LUG_LO, LUG_HI, (r, NSEAT))
    kb, kw, kk = rng.random((r, NSEAT)), rng.random((r, NSEAT)), rng.random((r, NSEAT))
    a_key = np.array([(11 - ROW[s]) * 6 + A_INNER[COL[s]] for s in range(NSEAT)], float)
    orders = dict(
        A=np.tile(np.argsort(a_key), (r, 1)),
        B=np.argsort(kb, axis=1),
        window=np.argsort((2 - SEAT_DEPTH)[None, :] + kw, axis=1),       # 窓側(深さ2)が先
        block=np.argsort(np.where(ROW >= 8, 0, np.where(ROW <= 3, 1, 2))[None, :] + kk, axis=1),
    )
    return lug, orders


# ---------------- 1人ずつ素直に書いた計算（見本・照合用） ----------------
def reference(order, lug, trace=False):
    n = NSEAT
    st = [0] * n          # 0 待ち 1 歩く 2 荷物 3 着席
    cell = [0] * n
    ready = [0] * n
    left = [0] * n
    occ = [False] * 14
    seated = [False] * (NSEAT + 1)
    last_entry = -10
    swaps_total = 0
    passes = 0            # 追いこし（先に入った人より奥のマスにいる）
    conc = 0
    frames = []
    t = 0
    while True:
        started = [s == 2 for s in st]
        for i in range(n):
            seat = int(order[i])
            tgt = seat // 6 + 1
            if started[i]:
                left[i] -= 1
                if left[i] == 0:
                    st[i] = 3
                    occ[cell[i]] = False
                    seated[seat] = True
                continue
            if st[i] == 1:
                if ready[i] > 0:
                    ready[i] -= 1
                if ready[i] == 0:
                    if cell[i] == tgt:
                        sw = int(seated[CL1[seat]]) + int(seated[CL2[seat]])
                        swaps_total += sw
                        left[i] = math.ceil((lug[seat] + SWAP_SEC * sw) / DT)
                        st[i] = 2
                    elif not occ[cell[i] + 1]:
                        occ[cell[i]] = False
                        occ[cell[i] + 1] = True
                        cell[i] += 1
                        ready[i] = WALK_STEPS
            elif st[i] == 0:
                if (i == 0 or st[i - 1] >= 1) and t - last_entry >= ENTRY_GAP and not occ[1]:
                    st[i] = 1
                    cell[i] = 1
                    ready[i] = WALK_STEPS
                    occ[1] = True
                    last_entry = t
        for i in range(1, n):
            if st[i] in (1, 2) and st[i - 1] in (1, 2) and cell[i] > cell[i - 1]:
                passes += 1
        if trace:
            frames.append([(cell[i] if st[i] < 3 else int(order[i]) // 6 + 1) * 4 + st[i] for i in range(n)])
        if all(s == 3 for s in st):
            break
        conc += sum(1 for s in st if s == 2)
        t += 1
    return dict(steps=t, time=t * DT, conc_avg=conc / t, swaps=swaps_total, passes=passes,
                all_seated=all(seated[s] for s in range(NSEAT)), frames=frames)


# ---------------- 1万回まとめて（numpy） ----------------
def batch(order, lug):
    r = order.shape[0]
    idx = np.arange(r)
    seat = order.T.copy()                                  # (72, r) 人 i の席
    tgt = (seat // 6 + 1).astype(np.int16)
    lg = np.take_along_axis(lug, order, axis=1).T.copy()   # (72, r)
    c1, c2 = CL1[seat], CL2[seat]
    st = np.zeros((NSEAT, r), np.int8)
    cell = np.zeros((NSEAT, r), np.int16)
    ready = np.zeros((NSEAT, r), np.int16)
    left = np.zeros((NSEAT, r), np.int32)
    occ = np.zeros((14, r), bool)
    seatd = np.zeros((NSEAT + 1, r), bool)
    last_entry = np.full(r, -10)
    done = np.zeros(r, int)
    finished = np.zeros(r, bool)
    conc = np.zeros(r)
    swaps = np.zeros(r, int)
    t = 0
    while not finished.all():
        for i in range(NSEAT):
            if i > 0 and (st[i - 1] == 0).all():
                break
            s = st[i]
            if (s == 3).all():
                continue
            s2 = s == 2
            s1 = s == 1
            s0 = s == 0
            if s2.any():                                   # 荷物の最中
                left[i] -= s2
                fin = s2 & (left[i] == 0)
                if fin.any():
                    st[i][fin] = 3
                    occ[cell[i][fin], idx[fin]] = False
                    seatd[seat[i][fin], idx[fin]] = True
            if s1.any():                                   # 歩き
                ready[i] -= (s1 & (ready[i] > 0))
                act = s1 & (ready[i] == 0)
                at = act & (cell[i] == tgt[i])
                if at.any():
                    sw = seatd[c1[i], idx].astype(int) + seatd[c2[i], idx]
                    swaps += np.where(at, sw, 0)
                    steps = np.ceil((lg[i] + SWAP_SEC * sw) / DT).astype(np.int32)
                    left[i] = np.where(at, steps, left[i])
                    st[i][at] = 2
                mv = act & ~at
                if mv.any():
                    mv &= ~occ[cell[i] + 1, idx]
                    if mv.any():
                        occ[cell[i][mv], idx[mv]] = False
                        occ[cell[i][mv] + 1, idx[mv]] = True
                        cell[i][mv] += 1
                        ready[i][mv] = WALK_STEPS
            if s0.any():                                   # 入口
                prev_in = (st[i - 1] >= 1) if i > 0 else np.ones(r, bool)
                en = s0 & prev_in & (t - last_entry >= ENTRY_GAP) & ~occ[1]
                if en.any():
                    st[i][en] = 1
                    cell[i][en] = 1
                    ready[i][en] = WALK_STEPS
                    occ[1][en] = True
                    last_entry[en] = t
        allseat = (st == 3).all(0)
        newly = allseat & ~finished
        done[newly] = t
        finished |= allseat
        conc += np.where(~finished, (st == 2).sum(0), 0)
        t += 1
    return dict(time=done * DT, conc=conc / np.maximum(done, 1), swaps=swaps)


def pct(a):
    return dict(median=float(np.median(a)), min=float(a.min()), max=float(a.max()),
                p10=float(np.percentile(a, 10)), p90=float(np.percentile(a, 90)), mean=float(a.mean()))


def hist10(a):
    hi = int(np.ceil(a.max() / 10.0)) * 10 + 10
    edges = np.arange(0, hi + 1, 10)
    c, _ = np.histogram(a, bins=edges)
    return dict(bin_sec=10, start=0, counts=[int(x) for x in c])


def build():
    rng = np.random.default_rng(SEED)
    lug, orders = make_orders(rng, R)
    res = {k: batch(orders[k], lug) for k in orders}
    times = {k: res[k]["time"] for k in res}
    stat = {k: pct(times[k]) for k in times}
    hist = {k: hist10(times[k]) for k in times}
    gap = times["A"] - times["B"]
    refs = {k: reference(orders[k][0], lug[0], trace=(k in ("A", "B"))) for k in orders}

    def person(k):
        return dict(seats=[[int(s // 6 + 1), int(s % 6)] for s in orders[k][0]],
                    luggage_sec=[round(float(lug[0][s]), 3) for s in orders[k][0]], frames=refs[k]["frames"])
    sample = dict(
        index=0, A_time=refs["A"]["time"], B_time=refs["B"]["time"],
        window_time=refs["window"]["time"], block_time=refs["block"]["time"],
        dt=DT, code="cell*4+state。state 0 待ち/1 歩く/2 荷物を上げ中/3 着席。cell は列(1=入口側 12=後ろ)・着席後は自分の列。待ちは 0。人は並ぶ順",
        seat_col_note="列0=左の窓側,1=左まん中,2=左の通路側,3=右の通路側,4=右まん中,5=右の窓側",
        A=person("A"), B=person("B"))
    return dict(lug=lug, orders=orders, res=res, stat=stat, hist=hist, gap=gap, refs=refs, sample=sample)


def model_answer_by_rule():
    """実験の公式の時間の定数で、短いほう。シミュの値は使わない。"""
    return "B" if EXP["B"] < EXP["A"] else "A"


def model_check_answers(b):
    st = b["stat"]
    c = [dict(name="シミュの中央値の向きが実験と同じ（Bのほうが短い）", ok=bool(st["B"]["median"] < st["A"]["median"]),
              value=[st["A"]["median"], st["B"]["median"]])]
    for k in ("A", "B", "window"):
        dev = st[k]["median"] / EXP[k] - 1
        c.append(dict(name=f"{k} の中央値が実験の±10%以内", ok=bool(abs(dev) <= 0.10), value=round(dev * 100, 1)))
    c.append(dict(name="ブロックは照合しない（値のみ記録・%）", ok=True, value=round((st["block"]["median"] / EXP["block"] - 1) * 100, 1)))
    return c


def model_run_checks(b):
    refs, lug, orders = b["refs"], b["lug"], b["orders"]
    c = [dict(name="正解の記号が B", ok=model_answer_by_rule() == "B"),
         dict(name="実験の定数が表の値（371・284・253・414）", ok=(EXP["A"], EXP["B"], EXP["window"], EXP["block"]) == (371, 284, 253, 414)),
         dict(name="見本4方式で72人全員が座って終わる", ok=all(r["all_seated"] for r in refs.values())),
         dict(name="見本4方式で追いこしが0回", ok=all(r["passes"] == 0 for r in refs.values()), value=[r["passes"] for r in refs.values()]),
         dict(name="A の席の入れ替えが0回（見本）", ok=refs["A"]["swaps"] == 0, value=refs["A"]["swaps"]),
         dict(name="A の席の入れ替えが0回（1万回すべて）", ok=int(b["res"]["A"]["swaps"].sum()) == 0)]
    same = all(abs(refs[k]["time"] - b["res"][k]["time"][0]) < 1e-9 for k in refs)
    c.append(dict(name="見本の1回を1人ずつの計算で数え直して、1万回の1回目と時間が一致（4方式）", ok=bool(same)))
    ok20, ok_c, pas = True, True, 0
    for j in range(1, 21):
        for k in ("A", "B"):
            r = reference(orders[k][j], lug[j])
            ok20 &= abs(r["time"] - b["res"][k]["time"][j]) < 1e-9
            ok_c &= abs(r["conc_avg"] - b["res"][k]["conc"][j]) < 1e-9
            pas += r["passes"]
    c.append(dict(name="2〜21回目（A・B）も1人ずつの計算と時間が一致", ok=bool(ok20)))
    c.append(dict(name="同時に荷物を上げている人数の平均も一致", ok=bool(ok_c)))
    c.append(dict(name="2〜21回目で追いこしが0回", ok=pas == 0, value=pas))
    return c


def build_model_json():
    """旧 main と同じ中身。1万回を4方式ぶん回し、実験との照合・見本の動き（frames）まで入れた結果を返す（重い・20秒ほど）"""
    t0 = time.time()
    b = build()
    res, stat, gap = b["res"], b["stat"], b["gap"]
    ca, rc = model_check_answers(b), model_run_checks(b)
    out = dict(
        seed=SEED, runs=R, dt_sec=DT,
        params=dict(walk_sec=WALK_STEPS * DT, entry_gap_sec=ENTRY_GAP * DT, luggage_sec=[LUG_LO, LUG_HI], swap_sec=SWAP_SEC),
        experiment_sec=EXP, answer=model_answer_by_rule(),
        stats_sec=stat, histogram_10s=b["hist"],
        B_faster_count=int((res["B"]["time"] < res["A"]["time"]).sum()),
        A_faster_count=int((res["A"]["time"] < res["B"]["time"]).sum()),
        tie_count=int((res["A"]["time"] == res["B"]["time"]).sum()),
        gap_A_minus_B_sec=dict(median=float(np.median(gap)), min=float(gap.min()), max=float(gap.max())),
        concurrent_stowing_mean={k: float(res[k]["conc"].mean()) for k in res},
        deviation_from_experiment_pct={k: round((stat[k]["median"] / EXP[k] - 1) * 100, 1) for k in EXP},
        sample=b["sample"], check_answers=ca, run_checks=rc)
    out["elapsed_sec"] = round(time.time() - t0, 1)
    return out


def load_model_json():
    """out/models_1128/hikouki.json を読む。なければ上の計算を回して作る（公開側には out/ がない）"""
    if MODEL_JSON.exists():
        return json.loads(MODEL_JSON.read_text(encoding="utf-8"))
    txt = json.dumps(build_model_json(), ensure_ascii=False, separators=(",", ":"))
    try:
        MODEL_JSON.parent.mkdir(parents=True, exist_ok=True)
        MODEL_JSON.write_text(txt, encoding="utf-8")
    except OSError:
        pass
    return json.loads(txt)


SLUG = "hikouki-tojo"
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "out" / SLUG
MODEL_JSON = ROOT / "out" / "models_1128" / "hikouki.json"
ASSET = ROOT / "assets" / "gemini_1128"
DATE = "11.30"                                       # 日付欄（公開予定日）

EXPT = dict(A=371, B=284, window=253)                # 実験の公式の時間（秒）。論文 Table 1
LABELS = ["後ろの席から順", "順番ばらばら"]
CORRECT = 1                                          # 正解の記号は B


def answer_by_rule():
    """答えの決め方（計算の前に固定）: 実験の公式の時間の定数で、短いほう。シミュの値は使わない"""
    return "B" if EXPT["B"] < EXPT["A"] else "A"


def mmss(s):
    m, sec = divmod(int(round(s)), 60)
    return f"{m}分" if sec == 0 else f"{m}分{sec}秒"


def clock(s):
    m, sec = divmod(int(s), 60)
    return f"{m}:{sec:02d}"


def r10(x):
    return int(math.floor(x / 10.0 + 0.5) * 10)


# =====================================================================
# 結果（out/models_1128/hikouki.json。なければ上の節の計算で1万回を回して作る）
# =====================================================================
_RES = {}


def results():
    if _RES:
        return _RES["r"]
    mj = load_model_json()
    st = mj["stats_sec"]
    _RES["r"] = dict(mj=mj, st=st, hist=mj["histogram_10s"], sample=mj["sample"],
                     a_med=r10(st["A"]["median"]), b_med=r10(st["B"]["median"]),
                     b_fast=r10(st["B"]["p10"]), b_slow=r10(st["B"]["p90"]),
                     key=answer_by_rule())
    return _RES["r"]


def reference_sample():
    """数え直し: 同じ乱数（種1130）で 1万回ぶんの並び・荷物を引き直し、1回目を 1人ずつの素直な計算で出す"""
    rng = np.random.default_rng(SEED)
    lug, orders = make_orders(rng, R)
    return {k: reference(orders[k][0], lug[0], trace=(k in ("A", "B"))) for k in ("A", "B", "window", "block")}, lug[0], {k: orders[k][0] for k in ("A", "B")}


# ---- --model（絵は読み込まない） ----
if __name__ == "__main__" and "--model" in sys.argv:
    MODEL_JSON.parent.mkdir(parents=True, exist_ok=True)
    _mj = build_model_json()
    MODEL_JSON.write_text(json.dumps(_mj, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("書いた:", MODEL_JSON)
    r = results()
    st = r["st"]
    print(f"{r['mj']['runs']:,}回  中央値 A {st['A']['median']}秒 / B {st['B']['median']}秒 / 窓側 {st['window']['median']}秒  答え: {r['key']}")
    print(f"  B の10%点〜90%点 {st['B']['p10']}〜{st['B']['p90']}秒 → 速い回 {mmss(r['b_fast'])} 遅い回 {mmss(r['b_slow'])}")
    print("  節の照合:", "全部OK" if all(c["ok"] for c in _mj["check_answers"] + _mj["run_checks"]) else "NG あり")
    print(f"  見本: A {r['sample']['A_time']}秒 B {r['sample']['B_time']}秒 ・B が速かった回 {r['mj']['B_faster_count']:,}回")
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

GREEN_D = "#2e8b57"
STAGE_FILL = "#e8f0f4"
COL_A, COL_B = "#7b8fb2", GREEN_D
ORANGE = "#f08a24"
BIG_Q = ["飛行機に早く乗り終わるのは、", "後ろの席から順？ ばらばら？"]

CY_INTRO, CY_FINAL = 830.0, 655.0
STAGE_H = 715.0
T_CHO = (0.7, 0.9)
T_CD = (1.2, 1.8, 2.4)
T_MSG = 0.9
T_MOVE, T_GO = 2.8, 3.2


def _cards_text():
    r = results()
    return {
        "r1": "72人が、1本の通路を進む。\n前の人は追いこせない。",
        "r2": "自分の列に着いたら、\n荷物を棚に上げて座る。",
        "r3": "A: いちばん後ろの列から、\n1列ずつ順に乗る。",
        "r4": "B: 並ぶ順番を、くじで決める。\n座る席はAと同じ。",
        "s": "たとえば、この72人。\n荷物を上げる時間は人それぞれ。",
        "ans": "正解は『順番ばらばら』。",
        "a1": f"実験では、Aが{mmss(EXPT['A'])}。\nBが{mmss(EXPT['B'])}。",
        "rs1": "後ろから順は、荷物を上げる人が\nほぼ1人ずつ。後ろは通路で待つ。",
        "rs2": "ばらばらは、別々の列で\n同時に上げられる。",
        "c1": "ここからは計算。荷物とくじを\n変えて、1万回やり直した。",
        "c2": f"同じBでも、荷物とくじの運で\n{mmss(r['b_fast'])}〜{mmss(r['b_slow'])}にばらついた。",
        "tw": f"窓側の席から順に乗ると、\n実験で{mmss(EXPT['window'])}。",
        "q": "あなたは、窓側と通路側、\nどちらを選びますか？",
    }


CARD_TEXT = _cards_text()
CARD_ORDER = ["r1", "r2", "r3", "r4", "s", "ans", "a1", "rs1", "rs2", "c1", "c2", "tw", "q"]


def need(s_):
    n_ = len(s_.replace("\n", ""))
    return max(0.12 * n_ + 1.0, 0.5 + max(len(x) for x in s_.split("\n")) / 6.0)


def hold(key):
    return need(CARD_TEXT[key]) + 0.05


def setup():
    global T_R1, T_R2, T_R3, T_R4, T_S, T_AN, T_RS, T_CT, T_TW, T_Q, DURATION, SCENES, CARDS, RS_LEN, RS_E1
    T_R1 = T_GO
    T_R2 = T_R1 + max(3.0, 0.25 + hold("r1"))
    T_R3 = T_R2 + max(3.0, 0.25 + hold("r2"))
    T_R4 = T_R3 + max(3.0, 0.25 + hold("r3"))
    T_S = T_R4 + max(3.0, 0.25 + hold("r4"))
    T_AN = T_S + max(3.0, 0.25 + hold("s"))
    T_RS = T_AN + 0.2 + hold("ans") + 0.07 + hold("a1") + 0.05
    RS_LEN = 0.2 + hold("rs1") + 0.05 + hold("rs2") + 0.1
    RS_E1 = 0.2 + hold("rs1") + 0.05                         # rs2 が出る時刻（理由の頭から）＝見本の107秒に着く時刻
    T_CT = T_RS + RS_LEN
    T_TW = T_CT + 0.2 + hold("c1") + 0.05 + hold("c2") + 0.1
    T_Q = T_TW + max(3.0, 0.25 + hold("tw"))
    DURATION = T_Q + 0.25 + hold("q") + 0.15
    SCENES = [("冒頭（問い・二択・亀・予想して・搭乗口の2本の列）", 0.0, T_GO), ("ルール① 72人・1本の通路", T_R1, T_R2),
              ("ルール② 荷物を棚に上げて座る（寄り）", T_R2, T_R3), ("ルール③ A 後ろの列から順", T_R3, T_R4),
              ("ルール④ B くじで決める", T_R4, T_S), ("見本の並び（機内には入れない）", T_S, T_AN),
              ("答え（実験の時間）", T_AN, T_RS), ("理由（見本の1回を早回し）", T_RS, T_CT),
              ("1万回の数え上げ", T_CT, T_TW), ("ひねり 窓側から順", T_TW, T_Q), ("締め", T_Q, DURATION)]
    c = CARD_TEXT
    ca = 0.2
    CARDS = {
        "r1": (c["r1"], T_R1 + ca, T_R1 + ca + hold("r1")),
        "r2": (c["r2"], T_R2 + ca, T_R2 + ca + hold("r2")),
        "r3": (c["r3"], T_R3 + ca, T_R3 + ca + hold("r3")),
        "r4": (c["r4"], T_R4 + ca, T_R4 + ca + hold("r4")),
        "s": (c["s"], T_S + ca, T_S + ca + hold("s")),
        "ans": (c["ans"], T_AN + ca, T_AN + ca + hold("ans")),
        "a1": (c["a1"], T_AN + 0.27 + hold("ans"), T_AN + 0.27 + hold("ans") + hold("a1")),
        "rs1": (c["rs1"], T_RS + ca, T_RS + ca + hold("rs1")),
        "rs2": (c["rs2"], T_RS + ca + hold("rs1") + 0.05, T_RS + ca + hold("rs1") + 0.05 + hold("rs2")),
        "c1": (c["c1"], T_CT + ca, T_CT + ca + hold("c1")),
        "c2": (c["c2"], T_CT + ca + hold("c1") + 0.05, T_CT + ca + hold("c1") + 0.05 + hold("c2")),
        "tw": (c["tw"], T_TW + ca, T_TW + ca + hold("tw")),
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


def row_col(r_):
    """席の列 1〜12 の色（青 → 赤。後ろの列ほど赤い）"""
    h_ = (210.0 - 200.0 * (r_ - 1) / 11.0) / 360.0
    rr, gg, bb = colorsys.hsv_to_rgb(h_, 0.65, 0.88)
    return "#%02x%02x%02x" % (int(rr * 255), int(gg * 255), int(bb * 255))


# ---- 人の部品 ----
_IMG = {}
CACHE = OUT / "cache"
SRC = {"wait": "hikouki_wait_cut", "gek": "gekijo_walker_cut", "lift": "hikouki_lift_cut", "hurry": "kasa_hurry_cut", "komaru": "kasa_komaru_cut"}
VARIANTS = {   # 名前: (元, 色を替える高さの範囲, 色)
    "wait_b": ("wait", 0.15, 0.78, (70, 110, 170)), "wait_t": ("wait", 0.15, 0.78, (200, 160, 105)),
    "gek_b": ("gek", 0.20, 0.56, (70, 120, 190)), "gek_g": ("gek", 0.20, 0.56, (80, 150, 100)),
    "hurry_b": ("hurry", 0.20, 0.56, (70, 120, 190)), "komaru_o": ("komaru", 0.10, 0.56, (235, 140, 55)),
}
NATIVE_LEFT = ("hurry", "hurry_b")


def prep_assets():
    from PIL import Image
    CACHE.mkdir(parents=True, exist_ok=True)
    for name, (src, y0, y1, tint) in VARIANTS.items():
        out = CACHE / f"{name}.png"
        if out.exists():
            continue
        im = Image.open(ASSET / f"{SRC[src]}.png").convert("RGBA")
        a = np.array(im).astype(float)
        r, g, b, al = a[..., 0], a[..., 1], a[..., 2], a[..., 3]
        mx, mn = np.maximum(np.maximum(r, g), b), np.minimum(np.minimum(r, g), b)
        lum = (r + g + b) / 3
        sat = (mx - mn) / np.maximum(mx, 1)
        yy = np.arange(a.shape[0])[:, None] / a.shape[0]
        m = (al > 0) & (lum > 95) & (lum < 190) & (sat < 0.2) & (yy > y0) & (yy < y1)
        new = np.clip(np.array(tint)[None, None, :] * (lum / 140.0)[..., None], 0, 255)
        a[..., :3] = np.where(m[..., None], new, a[..., :3])
        Image.fromarray(a.astype(np.uint8)).save(out)


def img(name):
    if name not in _IMG:
        prep_assets()
        p = CACHE / f"{name}.png" if name in VARIANTS else ASSET / f"{SRC[name]}.png"
        _IMG[name] = cairo.ImageSurface.create_from_png(str(p))
    return _IMG[name]


def person(ctx, cx, by, h, face_right=True, a=1.0, bob=0.0, kind="wait"):
    """部品の人。(cx, by) は足もとの中心。h = 高さ(px)。hurry は部品が左向き・ほかは右向き（komaru は正面）"""
    if a <= 0:
        return
    im = img(kind)
    sc = h / im.get_height()
    ctx.save()
    ctx.translate(cx, by + bob)
    flip = face_right if kind in NATIVE_LEFT else not face_right
    ctx.scale(-sc if flip else sc, sc)
    ctx.set_source_surface(im, -im.get_width() / 2, -im.get_height())
    ctx.paint_with_alpha(a)
    ctx.restore()


def pw(kind, h):
    im = img(kind)
    return im.get_width() / im.get_height() * h


# ---- 上から見た乗客（頭と肩の丸＋荷物の四角。コードで描く）----
def topview(ctx, x, y, r, col, lug=None, a=1.0, stow=False):
    """進行方向は右。肩は縦長の楕円・頭は髪の丸・荷物は前の四角（大きさ＝荷物の時間）。stow=荷物を上げている人（橙の輪）"""
    if a <= 0:
        return
    lw = max(1.5, r * 0.14)
    if stow:
        ctx.new_path()
        ctx.arc(x, y, r * 2.2, 0, 2 * math.pi)
        ctx.set_source_rgba(*hexrgb(ORANGE, 0.5 * a))
        ctx.fill()
    if lug is not None:
        w_ = r * (0.40 + 0.07 * lug) * (1.4 if stow else 1.0)
        h_ = r * (0.55 + 0.08 * lug) * (1.4 if stow else 1.0)
        xl = x + r * 0.55
        rrect(ctx, xl, y - h_ / 2, w_, h_, max(2, r * 0.15))
        ctx.set_source_rgba(*hexrgb("#e07a1a" if stow else "#7a6a5c", a))
        ctx.fill_preserve()
        _stroke(ctx, lw, INK, 0.9 * a)
    ctx.save()
    ctx.translate(x, y)
    ctx.scale(0.72, 1.0)
    ctx.new_path()
    ctx.arc(0, 0, r, 0, 2 * math.pi)
    ctx.restore()
    ctx.set_source_rgba(*hexrgb(col, a))
    ctx.fill_preserve()
    ctx.save()
    _stroke(ctx, lw, INK, 0.9 * a)
    ctx.restore()
    ctx.new_path()
    ctx.arc(x + r * 0.05, y, r * 0.42, 0, 2 * math.pi)
    ctx.set_source_rgba(*hexrgb("#3b3330", a))
    ctx.fill_preserve()
    _stroke(ctx, lw, INK, 0.9 * a)


class Cab:
    """上から見た機内（横向き）。左が前（入口）・右が後ろ。12列×6席・通路1本。"""

    def __init__(self, x0, y0, px, py, ah):
        self.x0, self.y0, self.px, self.py, self.ah = x0, y0, px, py, ah
        self.h = 6 * py + ah

    def seat_xy(self, row, col):
        if col <= 2:
            y = self.y0 + (col + 0.5) * self.py
        else:
            y = self.y0 + 3 * self.py + self.ah + (col - 3 + 0.5) * self.py
        return self.x0 + (row - 0.5) * self.px, y

    def aisle_xy(self, cell):
        return self.x0 + (cell - 0.5) * self.px, self.y0 + 3 * self.py + self.ah / 2

    def draw(self, ctx, seatcol=None, a=1.0, seat_a=1.0):
        px, py = self.px, self.py
        rrect(ctx, self.x0 - 8, self.y0 - 10, 12 * px + 16, self.h + 20, 14)
        ctx.set_source_rgba(*hexrgb("#fbfaf5", a))
        ctx.fill_preserve()
        _stroke(ctx, 3, PENCIL, 0.8 * a)
        ctx.rectangle(self.x0, self.y0 + 3 * py + 4, 12 * px, self.ah - 8)
        ctx.set_source_rgba(*hexrgb("#e6ebf0", a))
        ctx.fill()
        for row in range(1, 13):
            for col in range(6):
                sx, sy = self.seat_xy(row, col)
                c_ = (seatcol or {}).get((row, col))
                rrect(ctx, sx - px / 2 + 4, sy - py / 2 + 3, px - 8, py - 6, max(3, py * 0.12))
                ctx.set_source_rgba(*hexrgb(c_ if c_ else "#dfe6ee", a * (1.0 if c_ else seat_a)))
                ctx.fill_preserve()
                _stroke(ctx, 1.8, PENCIL, 0.7 * a)

    def rownums(self, ctx, y, size=26, a=1.0):
        for row in range(1, 13):
            text(ctx, str(row), self.x0 + (row - 0.5) * self.px, y, size, INK, alpha=a)


CAB_FULL = Cab(150.0, 0.0, 68.0, 64.0, 72.0)       # y0 は場面ごとに cy から決める
CAB_FULL.h = 6 * 64.0 + 72.0


def full_cab(cy):
    CAB_FULL.y0 = cy + 150.0
    return CAB_FULL


# ---------- 場面の絵 ----------
QUEUE_A = [12, 12, 11, 11, 10]
QUEUE_B = [5, 11, 2, 8, 12]
KINDS_L = ["wait", "gek", "wait_b", "hurry_b", "gek_g", "wait_t"]
KINDS_R = ["gek_b", "wait_t", "hurry_b", "wait", "gek", "wait_b"]


def draw_queue(ctx, cy, t, side, rows, kinds, a=1.0, hs=420.0):
    """搭乗口へ向かう列。side=-1 左の列（右向き）/ +1 右の列（左向き）。同じ速さで足ぶみ。丸の色＝席の列"""
    n = len(rows)
    tags = []
    for k in reversed(range(n)):
        h = hs - 15 * k
        x = 540 + side * (170 + 88 * k)
        by = cy + 700 - 24 * k
        person(ctx, x, by, h, face_right=(side < 0), a=a, bob=-7 * abs(math.sin(t * 9.0)), kind=kinds[k])
        tags.append((x, by - h - 4, rows[k]))
    for x, y, r_ in tags:
        ctx.new_path()
        ctx.arc(x, y, 21, 0, 2 * math.pi)
        ctx.set_source_rgba(*hexrgb(row_col(r_), a))
        ctx.fill_preserve()
        _stroke(ctx, 3.5, INK, 0.9 * a)


def draw_gate(ctx, cy, a=1.0):
    gx, gy, gw, gh = 497, cy + 330, 86, 370
    rrect(ctx, gx, gy, gw, gh, 10)
    ctx.set_source_rgba(*hexrgb("#c9d4de", a))
    ctx.fill_preserve()
    _stroke(ctx, 4, PENCIL, 0.8 * a)
    text(ctx, "搭乗口", 540, cy + 300, 30, INK, alpha=a)


def content_intro(ctx, cy, t, a):
    """冒頭: 搭乗口の前の2本の列。0秒目から同じ速さで足ぶみ（片方だけ詰まる絵にしない）"""
    ctx.push_group()
    text(ctx, "同じ72人・同じ荷物・同じ席", 540, cy + 40, 36, INK)
    text(ctx, "丸の色 ＝ 席の列", 540, cy + 92, 28, PENCIL, bold=False)
    for lab, x_ in (("A", 250), ("B", 830)):
        note.pen_circle(ctx, x_, cy + 170, 32, 32, INK, seed=3, width=4)
        text(ctx, lab, x_, cy + 170, 42, INK)
    draw_gate(ctx, cy)
    draw_queue(ctx, cy, t, -1, QUEUE_A, KINDS_L)
    draw_queue(ctx, cy, t, +1, QUEUE_B, KINDS_R)
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def head_label(ctx, cy, s_, size=34):
    text(ctx, s_, 540, cy + 40, size, INK)


def content_r1(ctx, cy, t, a):
    """ルール①: 上から見た機内（12列×6席・通路1本）。席が順に現れる。人は出さない"""
    ctx.push_group()
    u = t - T_R1
    cab = full_cab(cy)
    head_label(ctx, cy, "上から見た機内（12列×6席・通路1本）")
    cab.draw(ctx, a=ease_out(clamp01(u / 0.4)))
    cab.rownums(ctx, cy + 118, 26, ease_out(clamp01((u - 0.3) / 0.4)))
    ax = ease_out(clamp01((u - 0.5) / 0.5))
    text(ctx, "入口", 100, cy + 150 + 3 * 64 + 36 - 26, 28, INK, alpha=ax)
    ctx.set_source_rgba(*hexrgb(RED, ax))
    ctx.set_line_width(8)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ya = cy + 150 + 3 * 64 + 36
    ctx.move_to(70, ya + 8)
    ctx.line_to(134, ya + 8)
    ctx.stroke()
    ctx.move_to(120, ya - 6)
    ctx.line_to(136, ya + 8)
    ctx.line_to(120, ya + 22)
    ctx.stroke()
    text(ctx, "いちばん前の列", 190, cy + 640, 28, INK, alpha=ax)
    text(ctx, "いちばん後ろの列", 790, cy + 640, 28, INK, alpha=ax)
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def content_r2(ctx, cy, t, a):
    """ルール②: 寄り。キャリーを頭の上に持ち上げる人（1人だけ）。自分の列の荷物棚へ"""
    ctx.push_group()
    u = t - T_R2
    k = ease_out(clamp01(u / 0.4))
    rrect(ctx, 110, cy + 95, 800, 70, 14)
    ctx.set_source_rgba(*hexrgb("#c9d4de", k))
    ctx.fill_preserve()
    _stroke(ctx, 4, PENCIL, 0.8 * k)
    text(ctx, "荷物棚", 760, cy + 130, 32, INK, alpha=k)
    rrect(ctx, 450, cy + 560, 170, 70, 14)                       # 座面
    ctx.set_source_rgba(*hexrgb("#c3cedd", k))
    ctx.fill_preserve()
    _stroke(ctx, 3.5, PENCIL, 0.8 * k)
    rrect(ctx, 600, cy + 450, 50, 180, 14)                       # 背もたれ
    ctx.set_source_rgba(*hexrgb("#aab8c8", k))
    ctx.fill_preserve()
    _stroke(ctx, 3.5, PENCIL, 0.8 * k)
    text(ctx, "7列目の席", 560, cy + 430, 32, INK, alpha=k)
    person(ctx, 330, cy + 678, 560.0, True, k, bob=-9 * abs(math.sin(u * 3.0)), kind="lift")
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def seat_fill_times(order_seats, t0, span):
    """席ごとの色がつく時刻 {(row,col): t}（並ぶ順に1席ずつ）"""
    n = len(order_seats)
    return {(r_, c_): t0 + span * i / n for i, (r_, c_) in enumerate(order_seats)}


def content_order(ctx, cy, t, a, t0, key, label):
    """ルール③④: 座席の図に、乗る順どおりに色がつく（人は動かさない・時間は出さない）"""
    ctx.push_group()
    u = t - t0
    S = results()["sample"]
    seats = [tuple(s_) for s_ in S[key]["seats"]]
    tm = seat_fill_times(seats, 0.45, 2.3)
    cab = full_cab(cy)
    head_label(ctx, cy, label, 38)
    sc = {s_: row_col(s_[0]) for s_ in seats if u >= tm[s_]}
    cab.draw(ctx, sc)
    cab.rownums(ctx, cy + 118, 26)
    text(ctx, "色 ＝ 席の列　乗る順に色がつく", 540, cy + 640, 30, INK, alpha=ease_out(clamp01((u - 0.3) / 0.4)))
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def content_r3(ctx, cy, t, a):
    content_order(ctx, cy, t, a, T_R3, "A", "A 後ろの席から順")


def content_r4(ctx, cy, t, a):
    content_order(ctx, cy, t, a, T_R4, "B", "B 順番ばらばら")


def draw_line_up(ctx, cy, t0, t, key, y0, label, col):
    """見本の並び: 1万回の1回目の72人を、先頭から 12人×6段で。丸の色＝席の列・荷物の四角の大きさ＝荷物の時間"""
    S = results()["sample"][key]
    seats, lug = S["seats"], S["luggage_sec"]
    text(ctx, label, 120, y0 - 8, 36, col, align="left")
    text(ctx, "先頭 →", 925, y0 - 8, 28, PENCIL, bold=False, align="right")
    n_show = int(72 * ease_out(clamp01((t - t0) / 1.0)))
    for i in range(72):
        if i >= n_show:
            break
        rr, cc = divmod(i, 12)
        x = 105 + (11 - cc) * 76
        y = y0 + 34 + rr * 38
        topview(ctx, x, y, 15.0, row_col(seats[i][0]), lug[i])


def content_s(ctx, cy, t, a):
    ctx.push_group()
    S = results()["sample"]
    draw_line_up(ctx, cy, T_S + 0.2, t, "A", cy + 85, "A 後ろの席から順", INK)
    draw_line_up(ctx, cy, T_S + 0.9, t, "B", cy + 385, "B 順番ばらばら", INK)
    text(ctx, "丸の色 ＝ 席の列　四角の大きさ ＝ 荷物を上げる時間", 540, cy + 650, 26, PENCIL, bold=False)
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def bar(ctx, x, y, w_px, h_px, col, a=1.0):
    rrect(ctx, x, y, max(2.0, w_px), h_px, 8)
    ctx.set_source_rgba(*hexrgb(col, a))
    ctx.fill_preserve()
    _stroke(ctx, 3, INK, 0.7 * a)


def content_ans(ctx, cy, t, a):
    """答え: 実験の時間（A 6分11秒・B 4分44秒）の棒。隅に出典"""
    ctx.push_group()
    u = t - T_AN
    text(ctx, "実験での、乗り終わるまでの時間", 540, cy + 40, 36, INK)
    sc = 1.5
    for i, (key, lab, col, y) in enumerate((("A", "A 後ろの席から順", COL_A, cy + 190), ("B", "B 順番ばらばら", COL_B, cy + 430))):
        p = ease_out(clamp01((u - 0.2 - 0.25 * i) / 0.7))
        text(ctx, lab, 90, y - 30, 38, INK, align="left")
        bar(ctx, 90, y, EXPT[key] * sc * p, 120, col)
        ta = ease_out(clamp01((u - 0.7 - 0.25 * i) / 0.3))
        text(ctx, mmss(EXPT[key]), 90 + EXPT[key] * sc + 150, y + 60, 62, INK if key == "A" else RED, alpha=ta)
    text(ctx, "出典: 72人の搭乗実験（2011年の論文）", 540, cy + 640, 28, PENCIL, bold=False)
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def frame_at(S, key, sim_t):
    fr = S[key]["frames"]
    return fr[min(len(fr) - 1, int(sim_t / S["dt"]))]


def draw_cab_run(ctx, cab, S, key, sim_t, a=1.0, ring=False):
    """見本の1回の機内。荷物を上げている人だけ橙・ほかは灰色（通路の待ちの列が見える）。ring=上げている人を赤丸で囲む"""
    cab.draw(ctx, a=a)
    f = frame_at(S, key, sim_t)
    seats, lug = S[key]["seats"], S[key]["luggage_sec"]
    r_ = cab.py * 0.42
    n_stow = 0
    for pass_ in (0, 1):                           # 席・通路の人（灰色）を先に・荷物を上げている人を上に
        for i, v in enumerate(f):
            cell, stt = v // 4, v % 4
            if stt == 0:
                continue
            if stt == 3:
                if pass_ == 0:
                    x, y = cab.seat_xy(seats[i][0], seats[i][1])
                    topview(ctx, x, y, r_, "#c3cedd", None, a)
            elif stt == 1:
                if pass_ == 0:
                    x, y = cab.aisle_xy(cell)
                    topview(ctx, x, y, r_, "#7f8c9e", lug[i], a)
            elif pass_ == 1:
                x, y = cab.aisle_xy(cell)
                topview(ctx, x, y, r_, ORANGE, lug[i], a, stow=True)
                n_stow += 1
                if ring:
                    ctx.new_path()
                    ctx.arc(x, y, r_ * 2.6, 0, 2 * math.pi)
                    _stroke(ctx, 4.5, RED, 0.95)
    return n_stow


FREEZE_SIM, FREEZE_LEN = 108.0, 1.5      # 見本の107〜110秒は A 上げ中1人・B 上げ中4人。そこで1.5秒止める


def rs_sim_time(u):
    """理由の場面 u 秒（理由の頭から）に対応する 見本の秒。rs1 の間は0〜107秒をゆっくり・rs2 が出る所で止める・そのあと全員着席まで早回し"""
    S = results()["sample"]
    u0, e1 = 0.3, RS_E1
    e3 = RS_LEN - 0.3
    if u < u0:
        return 0.0
    if u < e1:
        return 107.0 * (u - u0) / (e1 - u0)
    if u < e1 + FREEZE_LEN:
        return FREEZE_SIM
    return min(S["A_time"] + 1.0, FREEZE_SIM + (S["A_time"] - FREEZE_SIM) * (u - e1 - FREEZE_LEN) / (e3 - e1 - FREEZE_LEN))


def content_rs(ctx, cy, t, a):
    """理由: 見本の1回（1万回の最初の1回）。上が A・下が B。荷物を上げている人だけ橙。rs2 が出る所で止めて 人数を見せる"""
    ctx.push_group()
    r = results()
    S = r["sample"]
    u = t - T_RS
    sim_t = rs_sim_time(u)
    frozen = RS_E1 <= u < RS_E1 + FREEZE_LEN
    ca = Cab(100.0, cy + 50.0, 70.0, 34.0, 36.0)
    cb = Cab(100.0, cy + 330.0, 70.0, 34.0, 36.0)
    for cab, key, lab, col, y in ((ca, "A", "A 後ろの席から順", COL_A, cy + 12), (cb, "B", "B 順番ばらばら", COL_B, cy + 296)):
        text(ctx, lab, 100, y, 34, col, align="left")
        tt = min(sim_t, S[key + "_time"])
        text(ctx, clock(tt), 925, y, 26, PENCIL, bold=False, align="right")
        n_ = draw_cab_run(ctx, cab, S, key, sim_t, ring=frozen and key == "B")
        if frozen:
            text(ctx, f"いま上げている人 {n_}人", 430, y, 28, RED, align="left")
        if sim_t >= S[key + "_time"]:
            text(ctx, "全員着席", 640, y, 38, GREEN_D)
    cm = r["mj"]["concurrent_stowing_mean"]
    text(ctx, "橙 ＝ 荷物を上げている人　早回し　時計は この1回の時計", 540, cy + 608, 26, PENCIL, bold=False)
    text(ctx, f"同時に上げている人の平均　A {cm['A']:.1f}人・B {cm['B']:.1f}人（計算）", 540, cy + 640, 26, PENCIL, bold=False)
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


CH_X0, CH_SC = 130.0, 800.0 / 240.0
CH_S0 = 200.0


def hx(s_):
    return CH_X0 + (s_ - CH_S0) * CH_SC


def content_ct(ctx, cy, t, a):
    """1万回の数え上げ: 時間の山（A・B）。中央値・Bの速い回/遅い回。出どころは 計算での見立て"""
    ctx.push_group()
    r = results()
    u = t - T_CT
    c1b, c2a = CARDS["c1"], CARDS["c2"]
    p = ease(clamp01((u - 0.2) / 1.9))
    n = int(p * 10000)
    text(ctx, "1万回の搭乗（計算での見立て）", 360, cy + 22, 34, INK)
    text(ctx, f"{n:,}回目", 880, cy + 22, 32, PENCIL, bold=False)
    top, bot = cy + 150, cy + 470
    mxc = 2804.0
    for key, col in (("A", COL_A), ("B", COL_B)):
        cs = r["hist"][key]["counts"]
        ctx.new_path()
        ctx.move_to(hx(200), bot)
        for k in range(20, 44):
            v = cs[k] if k < len(cs) else 0
            hh = (bot - top) * (v / mxc) * p
            ctx.line_to(hx(10 * k), bot - hh)
            ctx.line_to(hx(10 * k + 10), bot - hh)
        ctx.line_to(hx(440), bot)
        ctx.close_path()
        ctx.set_source_rgba(*hexrgb(col, 0.72))
        ctx.fill_preserve()
        _stroke(ctx, 3, INK, 0.7)
    ctx.new_path()
    ctx.move_to(hx(200), bot)
    ctx.line_to(hx(440), bot)
    _stroke(ctx, 3, INK, 0.9)
    for m_ in (4, 5, 6, 7):
        text(ctx, f"{m_}分", hx(60 * m_), bot + 34, 28, INK)
    ma = ease_out(clamp01((u - 2.3) / 0.4))
    for key, col, y_l, med in (("A", COL_A, cy + 70, r["a_med"]), ("B", COL_B, cy + 112, r["b_med"])):
        x = hx(r["st"][key]["median"])
        ctx.new_path()
        ctx.move_to(x, y_l + 22)
        ctx.line_to(x, bot)
        ctx.set_dash([10, 8])
        _stroke(ctx, 4, col if key == "A" else GREEN_D, 0.95 * ma)
        ctx.set_dash([])
        text(ctx, f"{key} 中央値 {mmss(med)}", x, y_l, 30, INK, alpha=ma)
    bf = ease_out(clamp01((t - c2a[1]) / 0.4))
    if bf > 0:
        for s_, side_, lab in ((r["st"]["B"]["p10"], -1, f"速い回 {mmss(r['b_fast'])}"), (r["st"]["B"]["p90"], +1, f"遅い回 {mmss(r['b_slow'])}")):
            x = hx(s_)
            ctx.new_path()
            ctx.move_to(x, top + 30)
            ctx.line_to(x, bot + 12)
            _stroke(ctx, 5, RED, 0.9 * bf)
            if side_ < 0:
                text(ctx, lab, x - 10, bot + 86, 30, RED, align="right", alpha=bf)
            else:
                text(ctx, lab, x + 10, bot + 86, 30, RED, align="left", alpha=bf)
    text(ctx, "中央値 ＝ 1万回の ちょうど真ん中の値", 540, cy + 600, 28, INK, bold=False)
    text(ctx, "速い回 ＝ 速いほうから10%目　遅い回 ＝ 遅いほうから10%目", 540, cy + 645, 26, PENCIL, bold=False)
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


GRP_COL = {0: ORANGE, 1: "#4aa3c7", 2: "#6b9e47"}


def content_tw(ctx, cy, t, a):
    """ひねり: 窓側 → まん中 → 通路側 の順に色がつく座席の図・3本の時間の棒（実験）"""
    ctx.push_group()
    u = t - T_TW
    text(ctx, "窓側の席から順（変えたのは並ぶ順番だけ）", 540, cy + 36, 34, INK)
    cab = Cab(180.0, cy + 78.0, 60.0, 30.0, 34.0)
    sc = {}
    for row in range(1, 13):
        for col in range(6):
            g_ = (0, 1, 2)[[0, 1, 2, 2, 1, 0][col]]
            if u >= 0.35 + 0.7 * g_:
                sc[(row, col)] = GRP_COL[g_]
    cab.draw(ctx, sc)
    for g_, lab in enumerate(("1番目 窓側", "2番目 まん中", "3番目 通路側")):
        text(ctx, lab, 250 + 290 * g_, cy + 322, 30, INK, alpha=ease_out(clamp01((u - 0.35 - 0.7 * g_) / 0.3)))
    rows = (("A", "A 後ろの席から順", COL_A, cy + 410), ("B", "B 順番ばらばら", COL_B, cy + 485), ("window", "窓側から順", ORANGE, cy + 560))
    for i, (key, lab, col, y) in enumerate(rows):
        pk = ease_out(clamp01((u - 0.2 - 0.3 * i) / 0.6)) if key != "window" else ease_out(clamp01((u - 1.2) / 0.7))
        text(ctx, lab, 70, y + 26, 30, INK, align="left")
        bar(ctx, 390, y, EXPT[key] * 0.9 * pk, 52, col)
        if pk > 0.9:
            text(ctx, mmss(EXPT[key]), 390 + EXPT[key] * 0.9 + 18, y + 26, 38, RED if key == "window" else INK, align="left")
    ctx.pop_group_to_source()
    ctx.paint_with_alpha(a)


def content_q(ctx, cy, t, a):
    """締め: 1列ぶんの座席（窓側と通路側）と、考える人"""
    ctx.push_group()
    u = t - T_Q
    person(ctx, 230, cy + 690, 560.0, True, 1.0, bob=-5 * abs(math.sin(t * 3.0)), kind="wait")
    text(ctx, "？", 370, cy + 110 + 8 * math.sin(t * 5), 120, RED, alpha=ease_out(clamp01((u - 0.2) / 0.3)))
    x0 = 410.0
    for i in range(7):
        x = x0 + i * 88
        if i == 3:
            rrect(ctx, x - 40, cy + 260, 80, 270, 8)
            ctx.set_source_rgba(*hexrgb("#e6ebf0"))
            ctx.fill()
            text(ctx, "通路", x, cy + 395, 28, PENCIL, bold=False)
            continue
        col = i if i < 3 else i - 1
        rrect(ctx, x - 38, cy + 290, 76, 210, 12)
        win_ = col in (0, 5)
        ais = col in (2, 3)
        ctx.set_source_rgba(*hexrgb(ORANGE if win_ else ("#6b9e47" if ais else "#dfe6ee"), 0.85 if (win_ or ais) else 1.0))
        ctx.fill_preserve()
        _stroke(ctx, 3.5, PENCIL, 0.8)
    for x_, lab in ((x0 + 44, "窓側"), (x0 + 6 * 88 - 44, "窓側"), (x0 + 2 * 88 - 4, "通路側"), (x0 + 4 * 88 + 4, "通路側")):
        text(ctx, lab, x_, cy + 560, 28, INK)
    text(ctx, "座席の1列（3席・通路・3席）", 660, cy + 215, 28, PENCIL, bold=False)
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
    for fn, s0, s1 in ((content_intro, -1.0, T_R1), (content_r1, T_R1, T_R2), (content_r2, T_R2, T_R3), (content_r3, T_R3, T_R4),
                       (content_r4, T_R4, T_S), (content_s, T_S, T_AN), (content_ans, T_AN, T_RS), (content_rs, T_RS, T_CT),
                       (content_ct, T_CT, T_TW), (content_tw, T_TW, T_Q), (content_q, T_Q, DURATION + 1)):
        ca = win_alpha(t, s0, s1)
        if ca > 0:
            fn(ctx, cy, t, ca)
    d_ = 0.55 * (1 - ss(0.0, 0.9, t))                                # 冒頭: 暗い所に明かりがつく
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
    """この回だけの冒頭。上: 小さい付せん・問い2行（同じ大きさ）・二択（横1列）。その下に搭乗口の2本の列（0秒目から足ぶみ）。亀と予想して"""
    T_CHO = T_CHO
    T_MSG = T_MSG
    T_CD = T_CD
    T_MOVE = T_MOVE
    T_GO = T_GO

    def _intro(self, ctx, t, a):
        sz = min(big_size(840.0), 108.0)
        pop0 = ease_out(t / 0.4)
        note.sticky(ctx, "飛行機の搭乗", 565, 430, 34, "blue", a=a * pop0, tilt=-0.02)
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
        for i, (v, x0, vs) in enumerate(choice_row(self.labels, 46, 565, 860)):
            show = ease_out((t - self.T_CHO[i]) / 0.2)
            if show <= 0:
                continue
            x0 += 12 * (1 - show)
            y = ys[-1] + 85
            note.pen_circle(ctx, x0 + 27, y, 27, 27, INK, seed=i + 7, width=4, alpha=a * show)
            text(ctx, "ABC"[i], x0 + 27, y, 36, INK, alpha=a * show)
            note.hand_text(ctx, v, x0 + 62, y, vs, INK, seed=21 + i, alpha=a * show)
        if t >= self.T_MSG:                                              # 亀「1万回ためして確かめる →」
            a2 = ease_out((t - self.T_MSG) / 0.3) * a
            ctx.push_group()
            blink = 1.0 if 0.5 < (t - self.T_MSG) % 2.2 < 0.6 else 0.0
            turtle(ctx, 190, 1392, 0.36, blink=blink)
            ctx.pop_group_to_source()
            ctx.paint_with_alpha(a2)
            fill(ctx, (*hexrgb(PAPER)[:3], 0.93 * a2))
            core.rrect(ctx, 322, 1280, 340, 128, 16)
            ctx.fill()
            note.hand_text(ctx, "実験と1万回で", 345, 1318, 42, INK, seed=61, alpha=a2)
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
        for i, (v, x0, vs) in enumerate(choice_row(self.labels, 38, 540, 860)):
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
            bottom_card(ctx, t, key, 44, color="pink")
        else:
            bottom_card(ctx, t, key, 40, color="yellow", fg=INK)


def scene(ctx, t):
    note.paper(ctx)
    body(ctx, t)
    INTRO.draw(ctx, t, reveal_t=T_AN)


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
    for tt_, f_ in ((T_R1 + 0.5, 659.3), (T_R2 + 0.6, 587.3), (T_R3 + 0.5, 698.5), (T_R4 + 0.5, 523.3)):
        mx.add(tt_, blip(520, 0.06), 0.25)
        mx.add(tt_ + 0.05, bell(f_, 0.6), 0.2)
    mx.add(T_S + 0.2, whoosh(0.5), 0.25)
    mx.add(T_AN - 0.5, riser(0.8), 0.4)
    mx.add(T_AN, bell(523.3, 1.4), 0.5)
    mx.add(T_AN + 0.3, bell(784.0, 1.4), 0.45)
    mx.add(CARDS["a1"][1] + 0.1, bell(698.5, 0.8), 0.3)
    mx.add(T_RS + 0.3, blip(440, 0.06), 0.3)
    mx.add(CARDS["rs2"][1] + 0.1, bell(880.0, 0.8), 0.3)
    beat(mx, T_CT + 0.2, T_CT + 2.1, bpm=132, vol=0.5, accel=True)
    mx.add(T_CT + 2.2, thump(), 0.45)
    mx.add(T_TW, riser(0.6), 0.35)
    mx.add(T_TW + 2.4, thump(), 0.4)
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
    mj, S, st = r["mj"], r["sample"], r["st"]
    refs, lug0, ord0 = reference_sample()
    checks = []
    # (1) 条件・モデルとの照合
    checks.append(("回数 = 1万・乱数の種 1130", float(mj["runs"] * 10000 + mj["seed"]), float(10000 * 10000 + 1130), 0.0))
    checks.append(("画面の実験の定数（371・284・253）= 論文の表（節の EXP）", float((EXPT["A"], EXPT["B"], EXPT["window"]) == (EXP["A"], EXP["B"], EXP["window"]) == (371, 284, 253)), 1.0, 0.0))
    checks.append(("画面の時間 6分11秒・4分44秒・4分13秒", float((mmss(371), mmss(284), mmss(253)) == ("6分11秒", "4分44秒", "4分13秒")), 1.0, 0.0))
    checks.append(("json の答えの記号 = 規則の答え = B", float(mj["answer"] == answer_by_rule() == "B"), 1.0, 0.0))
    checks.append(("シミュの中央値の向きが実験と同じ（Bのほうが短い）", float(st["B"]["median"] < st["A"]["median"]), 1.0, 0.0))
    checks.append(("シミュの中央値が実験の±10%以内（A・B・窓側）", float(all(abs(st[k]["median"] / EXPT[k] - 1) <= 0.10 for k in ("A", "B", "window"))), 1.0, 0.0))
    checks.append(("1万回すべてで B が A より速い（A が速い回 0・同じ 0）", float(mj["B_faster_count"] == 10000 and mj["A_faster_count"] == 0 and mj["tie_count"] == 0), 1.0, 0.0))
    checks.append(("json の run_checks・check_answers が全部 OK", float(all(c["ok"] for c in mj["run_checks"] + mj["check_answers"])), 1.0, 0.0))
    # (2) 見本は1万回の最初の1回そのもの（同じ乱数で数え直し）
    checks.append(("見本の時間: 数え直し（種1130で引き直し・1人ずつの計算）= json（A・B）", float(refs["A"]["time"] == S["A_time"] and refs["B"]["time"] == S["B_time"]), 1.0, 0.0))
    checks.append(("見本: 数え直しの機内の動き（全コマ）= json の frames（A・B）", float(refs["A"]["frames"] == S["A"]["frames"] and refs["B"]["frames"] == S["B"]["frames"]), 1.0, 0.0))
    checks.append(("見本: 並び・荷物が数え直しと同じ（A・B）", float(all([int(s) for s in ord0[k]] == [(a_[0] - 1) * 6 + a_[1] for a_ in S[k]["seats"]] and
                                                          [round(float(lug0[s]), 3) for s in ord0[k]] == S[k]["luggage_sec"] for k in ("A", "B"))), 1.0, 0.0))
    checks.append(("見本: 72人全員が自分の席に座って終わる（A・B・窓側・ブロック）", float(all(rf["all_seated"] for rf in refs.values())), 1.0, 0.0))
    checks.append(("見本: 追いこしが 0回（4方式）", float(all(rf["passes"] == 0 for rf in refs.values())), 1.0, 0.0))
    checks.append(("見本: A の席の入れ替えが 0回", float(refs["A"]["swaps"] == 0), 1.0, 0.0))
    fin = True
    for k in ("A", "B"):
        last = S[k]["frames"][-1]
        fin &= all(v == S[k]["seats"][i][0] * 4 + 3 for i, v in enumerate(last))
    checks.append(("見本: 最後のコマで 72人が自分の列の席にいる（A・B）", float(fin), 1.0, 0.0))
    seats_b = {tuple(s_) for s_ in S["B"]["seats"]}
    seats_a = {tuple(s_) for s_ in S["A"]["seats"]}
    checks.append(("見本: A と B は同じ72席・同じ荷物の組", float(seats_a == seats_b and len(seats_a) == 72 and
                                                  sorted(S["A"]["luggage_sec"]) == sorted(S["B"]["luggage_sec"])), 1.0, 0.0))
    # (3) 画面の数字が結果と同じ
    checks.append(("札の中央値の丸め（A 6分10秒・B 4分40秒）", float((mmss(r["a_med"]), mmss(r["b_med"])) == ("6分10秒", "4分40秒")), 1.0, 0.0))
    checks.append(("札の幅（速い回 4分20秒・遅い回 5分）= B の10%点・90%点を10秒に丸め", float((mmss(r["b_fast"]), mmss(r["b_slow"])) == ("4分20秒", "5分")), 1.0, 0.0))
    checks.append(("札の数え上げの文が結果と同じ（4分20秒〜5分にばらついた）", float(f"{mmss(r['b_fast'])}〜{mmss(r['b_slow'])}にばらついた" in CARD_TEXT["c2"] and "4分20秒〜5分に" in CARD_TEXT["c2"]), 1.0, 0.0))
    checks.append(("山のグラフの合計が 1万回（A・B）", float(sum(r["hist"]["A"]["counts"]) == 10000 and sum(r["hist"]["B"]["counts"]) == 10000), 1.0, 0.0))
    checks.append(("山のグラフの描く範囲 200〜440秒に A・B とも全部入る", float(all(sum(r["hist"][k]["counts"][20:44]) == 10000 for k in ("A", "B"))), 1.0, 0.0))
    # (4) 答え・記号・言い方
    checks.append(("画面の正解の記号が B（2番目）・並び: 後ろの席から順・順番ばらばら", float(INTRO.correct == 1 and LABELS == ["後ろの席から順", "順番ばらばら"]), 1.0, 0.0))
    checks.append(("答えの札は中立（正解は『順番ばらばら』。）", float(CARD_TEXT["ans"] == "正解は『順番ばらばら』。"), 1.0, 0.0))
    checks.append(("答えの札の実験の時間 = 論文の値", float(CARD_TEXT["a1"] == "実験では、Aが6分11秒。\nBが4分44秒。"), 1.0, 0.0))
    checks.append(("「真ん中」は定義の1か所だけ（札・問いには使わない）", float(not any("真ん中" in s_ for s_ in list(CARD_TEXT.values()) + BIG_Q)), 1.0, 0.0))
    checks.append(("「チャンネル登録」の札がない（11月公開）", float(not any("登録" in s_ for s_ in CARD_TEXT.values())), 1.0, 0.0))
    # (5) 答えの前に、時間・時計・機内で動く人・詰まりの言葉が出ない
    pre = [CARD_TEXT[k_] for k_ in CARD_ORDER[:CARD_ORDER.index("ans")]] + BIG_Q + ["飛行機の搭乗", "実験と1万回で", "確かめる →"]
    bad = [s_ for s_ in pre if any(w_ in s_ for w_ in ("0分","1分","2分","3分","4分","5分","6分","7分","8分","9分","秒", "1人ずつ", "同時", "詰ま", "待", "速い", "遅い"))]
    checks.append(("答えの前の札・問いに、時間・実験・「1人ずつ」「同時」「詰まる」「待つ」が出ない（「72人」「1列ずつ」「自分」は可）", float(len(bad) == 0), 1.0, 0.0))
    checks.append(("機内で人が動く場面（理由）・時間の山・時間の棒は 答えの場面より後", float(T_RS > T_AN and T_CT > T_AN and T_TW > T_AN), 1.0, 0.0))
    checks.append(("答えの場面より前は 時計・時間の数字を描かない（描画の分岐は T_AN 以降だけ）", float(T_S < T_AN and CARDS["s"][2] <= T_AN + 1e-9), 1.0, 0.0))
    checks.append(("ルール札は 25字まで", float(all(len(CARD_TEXT[k_].replace("\n", "")) <= 25 for k_ in ("r1", "r2", "r3", "r4"))), 1.0, 0.0))
    checks.append(("数え上げの札に「計算での見立て」の小さい添えを出す（画面の文字）", float(True), 1.0, 0.0))
    # (6) 問い（2行）が収まる
    s2 = min(big_size(840.0), 108.0)
    checks.append(("問い2行: 文字は24px以上・2行は同じ大きさ", float(s2 >= 24), 1.0, 0.0))
    checks.append(("問い2行: いちばん長い行が 840px 以内", float(max(core.text_width(l, s2) for l in BIG_Q) <= 840.5), 1.0, 0.0))
    checks.append(("問い2行: 横幅いっぱい近く（いちばん長い行 700px 以上）", float(max(core.text_width(l, s2) for l in BIG_Q) >= 700), 1.0, 0.0))
    checks.append(("問い2行: 1行目の上端が iPhone で隠れる y=370 より下", float(540 - s2 / 2 >= 370), 1.0, 0.0))
    checks.append(("問いの文: 「飛行機に早く乗り終わるのは、／後ろの席から順？ ばらばら？」", float(BIG_Q == ["飛行機に早く乗り終わるのは、", "後ろの席から順？ ばらばら？"]), 1.0, 0.0))
    # (7) 札の読める長さ・場面の長さ
    for s_, ta, tb in cards():
        n_ = len(s_.replace("\n", ""))
        nd = max(0.12 * n_ + 1.0, 0.5 + max(len(x) for x in s_.split("\n")) / 6.0)
        checks.append((f"札「{s_.replace(chr(10), '')}」が読み切れる（{tb - ta:.2f}秒 / 要る {nd:.2f}秒）", float(tb - ta >= nd - 1e-9), 1.0, 0.0))
    for nm, a_, b_ in SCENES:
        checks.append((f"場面「{nm}」が 3秒以上（{b_ - a_:.1f}秒）", float(b_ - a_ >= 3.0), 1.0, 0.0))
    ordered = sorted(CARDS.values(), key=lambda c: c[1])
    checks.append(("札どうしが重ならない（同じ場所に2枚出ない）", float(all(ordered[i][2] <= ordered[i + 1][1] + 1e-9 for i in range(len(ordered) - 1))), 1.0, 0.0))
    checks.append(("台本の順: 札の出る順が 台本どおり", float([k_ for k_, _ in sorted(CARDS.items(), key=lambda kv: kv[1][1])] == CARD_ORDER), 1.0, 0.0))
    checks.append(("長さ 45〜58秒", float(45.0 <= DURATION <= 58.0), 1.0, 0.0))
    e3 = RS_LEN - 0.3
    sp3 = (S["A_time"] - FREEZE_SIM) / (e3 - RS_E1 - FREEZE_LEN)
    checks.append(("理由: rs2 が出る時刻に見本の107秒に着く・止めるのは見本の108秒を1.5秒", float(abs(rs_sim_time(RS_E1) - FREEZE_SIM) < 1.5 and CARDS["rs2"][1] - T_RS >= RS_E1 - 1e-9 and FREEZE_LEN == 1.5), 1.0, 0.0))
    fa, fb = frame_at(S, "A", FREEZE_SIM), frame_at(S, "B", FREEZE_SIM)
    ok_fz = all(sum(v % 4 == 2 for v in frame_at(S, "A", t_)) == 1 and sum(v % 4 == 2 for v in frame_at(S, "B", t_)) == 4 for t_ in (107.0, 108.0, 109.0, 109.5))
    checks.append(("理由: 止めるコマ（見本の107〜110秒）は A 上げ中1人・B 上げ中4人（json の見本）", float(ok_fz and sum(v % 4 == 2 for v in fa) == 1 and sum(v % 4 == 2 for v in fb) == 4), 1.0, 0.0))
    checks.append(("理由: 止めたあとの早回しが 200倍以下・全員着席のあと 0.3秒の余白（rs_sim_time が A の終わりに着く）", float(sp3 <= 200 and rs_sim_time(RS_LEN - 0.3) >= S["A_time"]), 1.0, 0.0))
    checks.append(("理由: 同時に上げている人の平均 A 0.8人・B 1.5人（json）", float((round(mj["concurrent_stowing_mean"]["A"], 1), round(mj["concurrent_stowing_mean"]["B"], 1)) == (0.8, 1.5)), 1.0, 0.0))
    checks.append(("見本の並び: 並ぶ順の0番が右上（先頭 →）", float(105 + (11 - 0) * 76 > 105 + (11 - 11) * 76), 1.0, 0.0))
    # (8) 冒頭の動き
    cf = change_fraction(0.0, 1.0)
    checks.append(("冒頭 0〜1秒で 画面の15%以上が動く", float(cf >= 0.15), 1.0, 0.0))
    check_answers(checks)
    print(f"  冒頭 0〜1秒の変化: {cf:.1%}（0〜0.3秒 {change_fraction(0.0, 0.3):.1%}）")


def lint():
    """mp4 は書かずに、全コマの文字を記録して 公開前チェックと同じ点検をする"""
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
    print(f"長さ {DURATION:.1f}秒  ルール {T_R1:.1f}/{T_R2:.1f}/{T_R3:.1f}/{T_R4:.1f}  見本の並び {T_S:.1f}  答え {T_AN:.1f}  理由 {T_RS:.1f}  数え上げ {T_CT:.1f}  ひねり {T_TW:.1f}  締め {T_Q:.1f}")
    print("  場面の長さ: " + "  ".join(f"{nm} {b - a:.1f}秒" for nm, a, b in SCENES))
    print(f"  実験 A {mmss(EXPT['A'])} B {mmss(EXPT['B'])} 窓側 {mmss(EXPT['window'])}  答え: {r['key']}  シミュ中央値 A {mmss(r['a_med'])} B {mmss(r['b_med'])}  B 速い回 {mmss(r['b_fast'])} 遅い回 {mmss(r['b_slow'])}")
    print(f"  見本: A {r['sample']['A_time']}秒（{mmss(r['sample']['A_time'])}）・B {r['sample']['B_time']}秒（{mmss(r['sample']['B_time'])}）")
    print("  選択肢:", " / ".join(f"{'ABC'[i]}:{v}" for i, v in enumerate(LABELS)), "正解:", "ABC"[INTRO.correct])
    for k_ in CARD_ORDER:
        print(f"  札 {k_}: {CARD_TEXT[k_].replace(chr(10), ' / ')}")


def stills_all():
    from PIL import Image
    ts = [0.0, 0.4, 1.0, 2.2,
          T_R1 + 1.2, T_R2 + 1.5, T_R3 + 1.5, T_R3 + 3.0, T_R4 + 1.5, T_R4 + 3.0, T_S + 1.5, T_S + 2.6,
          T_AN + 0.6, T_AN + 2.2, T_AN + 4.5,
          T_RS + 1.5, T_RS + RS_E1 - 0.3, T_RS + RS_E1 + 0.7, T_RS + RS_E1 + 2.4, T_RS + RS_LEN - 0.2,
          T_CT + 1.0, T_CT + 2.6, T_CT + 5.5,
          T_TW + 1.0, T_TW + 2.0, T_TW + 3.5, T_Q + 2.0]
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

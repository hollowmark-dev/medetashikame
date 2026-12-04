"""雪の中、傘なしで100m。走る？ 歩く？（12/4 18:30 公開予定）— 2026-11-20 作成（ナレーションなし・60秒未満）

計算の本体はこのファイルの「計算（1万人）」の節。式と数え方は 雨の回（sims/ame-hashiru.py）と同じ。
この節だけで、結果と out/models_1204/yuki.json を作り直せる（python sims/yuki-hashiru.py --model）。
下の「固定すること」は、回す前に決めた（結果を見て変えていない）。

【固定すること（計算の前に決めた）】
 ① 置き方
   ・雪片は空間にでたらめ（ポアソン）に分布し、鉛直にまっすぐ、一定の速さで落ちる。風はない。
   ・落ちる速さ 秒速1.0m（雪片の落ちる速さは資料により秒速0.5〜2mほど。原典の表は読めていないので「計算での見立て」）。
   ・雪の強さ 水にして1時間に1mm（雪の積もりで1時間に約1cm）。雪片1個は 0.8mg（水の体積 0.8mm³）。
     空間の雪片の数密度 n = (1mm/h) ÷ (1.0m/s × 0.8mm³) ≈ 347個/m³。これらは個数にしか効かず、減る割合は変わらない。
   ・人は直方体 幅0.45m×奥行き0.25m×高さ1.7m（雨の回と同じ）。上から見た面積0.1125m²、前から見た面積0.765m²。
   ・100mを一定の速さで進む。歩く人 1.4m/s（時速5km）・走る人 5m/s（時速18km）。1万人の速さは 1〜7m/s から一様に1人ずつ。
   ・「当たる」= 体の直方体に入った雪片の数。はじく・とける・払うは入れない。
 ② 数え方: 雪片を空間にまき、動く直方体にいつ・どの面から入るかを1個ずつ調べて数える（雨の回の _drops / _test と同じ）。
 ③ 答えの決め方（answer_by_rule）: 歩く人と走る人の理論値の減りが、10%・30%・50% のうちいちばん近いもの。
    理論値 = n×幅×（100/v）×（奥行き×落ちる速さ + 高さ×v）。減りは 6.8% → 10%（A）。
 ④ 乱数の種: 1万人の速さ・当たり方は 1204（別の1万人の確かめは 99）。見本の2人は、歩く人（1.4m/s）と走る人（5m/s）の2人を1万組回した（種1204）
    その1組目そのもの（種は選んでいない）。
 ⑤ 照合（check_answers）: 力ずくの数え方と理論値／1万人の平均とばらつき（ポアソン）／画面の数字の丸め。
    run_checks: 落ちる速さを 0.5・1.5・2.0m/s にしても A。6.49m/s（雨）にすると 29% 減（3割）。

問い: 「雪の中、傘なしで100m。／走ると、雪はどれだけ減る？」 A 1割減る ／ B 3割減る ／ C 半分に減る（小さい順・正解は A）。
締め: 「雪の日、あなたは走りますか？ 歩きますか？」（動画内で答えない。答えは概要欄に出典・置き方）
"""
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# =====================================================================
# 計算（1万人）— この1ファイルだけで、結果と out/models_1204/yuki.json を作り直せる
# =====================================================================
SEED, N_PEOPLE = 1204, 10000
D = 100.0                                          # 道のり（m）
BW, BL, BH = 0.45, 0.25, 1.70                      # 人: 幅・奥行き（進む向き）・高さ（m）
A_TOP, A_FRONT = BW * BL, BW * BH
V_WALK, V_RUN, V_TOP = 1.4, 5.0, 7.0               # 歩く人・走る人・全力（m/s）
V_LO, V_HI = 1.0, 7.0                              # 1万人の速さの範囲（m/s）
FLAKE_VOL = 0.8e-6 / 1000.0                        # 雪片1個の体積（m³）。0.8mg の水
SNOW_MMH = 1.0                                     # 雪の強さ（水にして mm/h）
U_SNOW = 1.0                                       # 雪片の落ちる速さ（m/s）。計算での見立て
U_RAIN = 6.49                                      # 雨粒の落ちる速さ（m/s）。Gunn & Kinzer 1949: 直径2mm
RAIN_MMH = 10.0
RAIN_VOL = math.pi / 6 * (2.0e-3) ** 3
OPTIONS = [("A", "1割減る", 0.10), ("B", "3割減る", 0.30), ("C", "半分に減る", 0.50)]
U_SWEEP = (0.5, 1.5, 2.0)                          # 資料の幅（確かめ用）


def ndens(U, mmh, vol):
    """空間の数密度（個/m³）= 降る量 ÷（落ちる速さ × 1個の体積）"""
    return (mmh / 1000.0 / 3600.0) / (U * vol)


def snow_at(U):
    return (U, ndens(U, SNOW_MMH, FLAKE_VOL))


SNOW = snow_at(U_SNOW)
RAIN = (U_RAIN, ndens(U_RAIN, RAIN_MMH, RAIN_VOL))


def expected(v, med=SNOW):
    """当たる個数の期待値（理論値）= 上から + 前から"""
    U, nd = med
    v = np.asarray(v, dtype=float)
    return nd * BW * (D / v) * (BL * U + BH * v)


def top_part(v, med=SNOW):
    U, nd = med
    return nd * BW * (D / np.asarray(v, dtype=float)) * BL * U


def front_part(med=SNOW):
    return med[1] * BW * D * BH


def cut_of(med=SNOW, v1=V_WALK, v2=V_RUN):
    return float(1.0 - expected(v2, med) / expected(v1, med))


def answer_by_rule(cut):
    """答えの決め方（計算の前に固定）。減った割合に いちばん近い選択肢の記号"""
    return min(OPTIONS, key=lambda o: abs(cut - o[2]))[0]


def pct(x):
    return int(math.floor(x * 100 + 0.5))


def tenths(x):
    return int(math.floor(x * 10 + 0.5))


def speeds(seed):
    return V_LO + (V_HI - V_LO) * np.random.default_rng(seed).random(N_PEOPLE)


# ---------- 1人ぶん: 雪片をまいて、体に入る雪片を数える（雨の回の _drops / _test と同じ。風なし） ----------
def _drops(v, rng, med, dx=0.2):
    """この人に当たりうる範囲に雪片をまく。その中のどれが当たるかは、あとで1個ずつ調べる"""
    U, nd = med
    c = -v
    T = D / v
    xa, xb = -BL, D
    nb = int(math.ceil((xb - xa) / dx))
    e0 = xa + dx * np.arange(nb)
    e1 = np.minimum(e0 + dx, xb)

    def tx(x):
        ta, tb = (-BL - x) / c, (-x) / c
        return np.minimum(ta, tb), np.maximum(ta, tb)
    i0, o0 = tx(e0)
    i1, o1 = tx(e1)
    t_lo = np.maximum(0.0, np.minimum(i0, i1))
    t_hi = np.minimum(T, np.maximum(o0, o1))
    ok = t_hi > t_lo
    zlo = U * t_lo
    zhi = U * t_hi + BH
    lam = np.where(ok, nd * BW * (e1 - e0) * (zhi - zlo), 0.0)
    cnt = rng.poisson(lam)
    idx = np.repeat(np.arange(nb), cnt)
    x0 = e0[idx] + rng.random(len(idx)) * (e1 - e0)[idx]
    z0 = zlo[idx] + rng.random(len(idx)) * (zhi - zlo)[idx]
    return x0, z0, c, T


def _drops_loose(v, rng, med):
    """力ずくの照合用: 広い箱（x は当たりうる範囲、高さは 0〜BH+U×T）にまるごとまく。当たらないものがほとんど"""
    U, nd = med
    c = -v
    T = D / v
    xa, xb = -BL, D
    zt = BH + U * T
    n = rng.poisson(nd * BW * (xb - xa) * zt)
    return xa + rng.random(n) * (xb - xa), rng.random(n) * zt, c, T


def _test(x0, z0, c, T, U):
    """1個ずつ、動く直方体に入るかを調べる。返り値: 当たったか、入った時刻、上から入ったか"""
    ta, tb = (-BL - x0) / c, (-x0) / c
    txi, txo = np.minimum(ta, tb), np.maximum(ta, tb)
    tzi, tzo = (z0 - BH) / U, z0 / U
    ti, to = np.maximum(txi, tzi), np.minimum(txo, tzo)
    hit = (ti < to) & (ti > 0) & (ti <= T)
    return hit, ti, tzi > txi


def person(v, seed, med=SNOW, loose=False, record=False):
    rng = np.random.default_rng(seed)
    x0, z0, c, T = (_drops_loose if loose else _drops)(v, rng, med)
    hit, ti, top = _test(x0, z0, c, T, med[0])
    if not record:
        return int(hit.sum())
    t_in = ti[hit]
    is_top = top[hit]
    zz = z0[hit] - med[0] * t_in                    # 入った瞬間の高さ（0〜BH）
    o = np.argsort(t_in)
    return dict(t=t_in[o], top=is_top[o], z=zz[o], n=int(hit.sum()))


def many(vs, seed, med=SNOW):
    """vs の1人ずつを別々の乱数で（1プロセス）"""
    return np.array([person(float(v), seed * 1000003 + k, med) for k, v in enumerate(vs)], dtype=np.int64)


def pair_seed(k, kind):
    """2人1万組の k 組目の種（歩く人 = 偶数・走る人 = 奇数）"""
    return SEED * 2000003 + 2 * k + (0 if kind == "walk" else 1)


def binned_mean(v, h, lo, hi):
    m = (v >= lo) & (v < hi)
    return float(h[m].mean()), int(m.sum())


def build_model_json():
    t0 = time.time()
    vp, vq = speeds(SEED), speeds(99)
    hp = many(vp, SEED)
    hq = many(vq, 99)
    loose = []
    for v, n in ((V_WALK, 8), (3.0, 16), (V_RUN, 20), (7.0, 20)):                 # 力ずくの数え方
        hs = np.array([person(v, 70000 + 17 * k + int(v * 10), loose=True) for k in range(n)], float)
        loose.append(dict(v=v, n=n, mean=float(hs.mean()), exact=float(expected(v)), se=float(hs.std(ddof=1) / math.sqrt(n))))
    sweep = {}
    for key, med in [(str(u), snow_at(u)) for u in U_SWEEP] + [("rain_flux_snow", snow_at(U_RAIN)), ("rain", RAIN)]:
        row = dict(U=med[0], walk=float(expected(V_WALK, med)), run=float(expected(V_RUN, med)), cut=cut_of(med),
                   walk_top_share=float(top_part(V_WALK, med) / expected(V_WALK, med)),
                   run_top_share=float(top_part(V_RUN, med) / expected(V_WALK, med)),
                   top_cut=cut_of(med, V_WALK, V_TOP))
        fs = []
        for v in (V_WALK, V_RUN):                                                    # 速い数え方の平均（各24人）
            hs = np.array([person(v, 80000 + 31 * k + int(v * 10) + int(med[0] * 100), med) for k in range(24)], float)
            fs.append(dict(v=v, mean=float(hs.mean()), exact=float(expected(v, med)), se=float(hs.std(ddof=1) / math.sqrt(24))))
        row["fast"] = fs
        sweep[key] = row
    pw = np.array([person(V_WALK, pair_seed(k, "walk")) for k in range(N_PEOPLE)])      # 2人1万組（歩く人1.4m/s・走る人5m/s）
    pr = np.array([person(V_RUN, pair_seed(k, "run")) for k in range(N_PEOPLE)])
    pcut = 1 - pr / pw
    pairs = dict(run_more=int((pr > pw).sum()), cut_median=float(np.median(pcut)), cut_min=float(pcut.min()), cut_max=float(pcut.max()),
                 first=[int(pw[0]), int(pr[0])])
    sample = {}
    for kind, v in (("walk", V_WALK), ("run", V_RUN)):
        r = person(v, pair_seed(0, kind), SNOW, record=True)
        sample[kind] = dict(seed=pair_seed(0, kind), v=v, n=r["n"], top=int(r["top"].sum()), front=int((~r["top"]).sum()))
    cen_w, _ = binned_mean(vp, hp, 1.3, 1.5)
    cen_r, _ = binned_mean(vp, hp, 4.9, 5.1)
    cen_7, _ = binned_mean(vp, hp, 6.85, 7.0 + 1e-9)
    ep, eq = expected(vp), expected(vq)
    cut_t = cut_of()
    return dict(
        seed=SEED, runs=N_PEOPLE, v_range=[V_LO, V_HI], walk=V_WALK, run=V_RUN,
        snow=dict(U=U_SNOW, mmh=SNOW_MMH, flake_mg=0.8, n_per_m3=SNOW[1]), rain=dict(U=U_RAIN, mmh=RAIN_MMH, dia_mm=2.0, n_per_m3=RAIN[1]),
        options=[dict(key=o[0], label=o[1], value=o[2]) for o in OPTIONS],
        theory=dict(walk=float(expected(V_WALK)), run=float(expected(V_RUN)), cut=cut_t, top_cut=cut_of(SNOW, V_WALK, V_TOP),
                    walk_top_share=float(top_part(V_WALK) / expected(V_WALK))),
        answer=answer_by_rule(cut_t), answer_label=dict((o[0], o[1]) for o in OPTIONS)[answer_by_rule(cut_t)],
        curve=dict(walk=cen_w, run=cen_r, top=cen_7, cut_run=1 - cen_r / cen_w, cut_top=1 - cen_7 / cen_w),
        curve_b=dict(walk=binned_mean(vq, hq, 1.3, 1.5)[0], run=binned_mean(vq, hq, 4.9, 5.1)[0], top=binned_mean(vq, hq, 6.85, 7.0 + 1e-9)[0]),
        mean_dev=float((hp - ep).mean()), var_z=float(((hp - ep) / np.sqrt(ep)).var()),
        mean_dev_b=float((hq - eq).mean()), var_z_b=float(((hq - eq) / np.sqrt(eq)).var()),
        sample=sample, pairs=pairs, loose=loose, sweep=sweep,
        hits=hp.tolist(), hits_b=hq.tolist(),
        hits_note="hits = 1万人（種1204）の当たった個数。速さは speeds(1204) から作り直す。hits_b は別の1万人（種99）",
        elapsed_sec=round(time.time() - t0, 1))


def model_checks(m):
    """モデルだけで確かめる項目（check_answers の形）"""
    c = []
    for r in m["loose"]:
        c.append((f"力ずくで数えた平均 v={r['v']:.1f}m/s vs 理論値（個）", r["mean"], r["exact"], max(4 * r["se"], 0.004 * r["exact"])))
    for key, row in m["sweep"].items():
        for f in row["fast"]:
            c.append((f"速い数え方 U={row['U']:.2f}m/s v={f['v']:.1f}m/s（24人の平均）vs 理論値（個）", f["mean"], f["exact"], max(4 * f["se"], 0.004 * f["exact"])))
    c += [("1万人: 理論値からのずれの平均（個）", m["mean_dev"], 0.0, 4.0),
          ("別の1万人: 理論値からのずれの平均（個）", m["mean_dev_b"], 0.0, 4.0),
          ("1万人: ずれ÷√理論値 の分散（ポアソンなら1）", m["var_z"], 1.0, 0.05),
          ("別の1万人: ずれ÷√理論値 の分散（ポアソンなら1）", m["var_z_b"], 1.0, 0.05),
          ("1.4→5m/s の減り: 1万人の曲線 vs 理論値", m["curve"]["cut_run"], m["theory"]["cut"], 0.006),
          ("1.4→7m/s の減り: 1万人の曲線 vs 理論値", m["curve"]["cut_top"], m["theory"]["top_cut"], 0.006)]
    return c


MODEL_JSON = ROOT / "out" / "models_1204" / "yuki.json"


def load_model_json():
    """out/models_1204/yuki.json を読む。なければ上の計算を回して作る（公開側には out/ がない）"""
    if MODEL_JSON.exists():
        return json.loads(MODEL_JSON.read_text(encoding="utf-8"))
    txt = json.dumps(build_model_json(), ensure_ascii=False, separators=(",", ":"))
    try:
        MODEL_JSON.parent.mkdir(parents=True, exist_ok=True)
        MODEL_JSON.write_text(txt, encoding="utf-8")
    except OSError:
        pass
    return json.loads(txt)


if __name__ == "__main__" and "--model" in sys.argv:
    m = build_model_json()
    MODEL_JSON.parent.mkdir(parents=True, exist_ok=True)
    MODEL_JSON.write_text(json.dumps(m, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print("書いた:", MODEL_JSON, f"（{m['elapsed_sec']}秒）")
    th = m["theory"]
    print(f"数密度 n={SNOW[1]:.1f}個/m³  理論値 歩く人 {th['walk']:.0f}個・走る人 {th['run']:.0f}個・減り {th['cut'] * 100:.2f}%  答え: {m['answer']}（{m['answer_label']}）")
    print(f"1万人の曲線: 1.4→5m/s {m['curve']['cut_run'] * 100:.2f}%減・1.4→7m/s {m['curve']['cut_top'] * 100:.2f}%減")
    print("見本（1万組の1組目）:", m["sample"])
    print("2人1万組:", m["pairs"])
    for k_, row in m["sweep"].items():
        print(f"  U={row['U']:.2f}m/s: 歩く {row['walk']:.0f}・走る {row['run']:.0f}・減り {row['cut'] * 100:.1f}%（全力 {row['top_cut'] * 100:.1f}%）→ {answer_by_rule(row['cut'])}")
    bad = [n for n, s_, e_, tol in model_checks(m) if abs(s_ - e_) > tol]
    print("モデルの照合:", "全部OK" if not bad else f"NG {bad}")
    sys.exit(1 if bad else 0)

# =====================================================================
# ここから下は絵と音
# =====================================================================
import cairo  # noqa: E402

from engine import core, note  # noqa: E402
from engine.note import INK, PENCIL, RED, PAPER  # noqa: E402
from engine.core import (W, H, FPS, Mixer, beat, bell, blip, check_answers, clamp01,  # noqa: E402
                         ease, ease_out, fill, hexrgb, pad, render, riser, rrect,
                         text, thump, tick, whoosh)
from engine.parts import loop_back, stills  # noqa: E402
from engine.brand import turtle  # noqa: E402

note.use()
SLUG = "yuki-hashiru"
OUT = ROOT / "out" / SLUG
ASSET = ROOT / "assets" / "gemini_1204"
DATE = "12.04"
note.DATE = DATE

STAGE_FILL = "#e8f0f4"
BAND, BAND_EDGE, FLAKE_EDGE = "#b4c5d4", "#8da2b6", "#7f95aa"          # 灰色がかった水色の帯・雪片の細い輪郭
SKY, ORANGE, PUR = "#3a8fd9", "#f29a2e", "#6a4fb3"                     # 青＝上から・橙＝前から・散布図
SNOW_NOTE = "計算での見立て"

LABELS = [o[1] for o in OPTIONS]
CORRECT = [o[0] for o in OPTIONS].index(answer_by_rule(cut_of()))
BIG_Q = ["雪の中、傘なしで100m。", "走ると、雪はどれだけ減る？"]

CY_INTRO, CY_FINAL = 830.0, 655.0
STAGE_H = 715.0
T_CHO = (0.7, 0.9, 1.1)
T_CD = (1.2, 1.8, 2.4)
T_MSG = 0.9
T_MOVE, T_GO = 2.8, 3.2
F_INTRO = 4.0                                      # 冒頭の早送り（世界の1秒＝動画の1/4秒）
S_GO, RACE_RUN, RACE_WALK = 0.7, 2.4, 2.0           # 見本: 走り出す／走る人がゴールまで／歩く人がゴールまで（動画の秒）
TW_RUN, TW_WALK = D / V_RUN, D / V_WALK             # 世界の秒（20・71.4）
D_DUR = 3.0                                         # 1万人の点を打つ秒


# ---------- 結果（モデルの json と、画面に出す数字） ----------
_D = {}


def data():
    if not _D:
        mj = load_model_json()
        _D.update(mj=mj, vp=speeds(SEED), hp=np.array(mj["hits"]), vq=speeds(99), hq=np.array(mj["hits_b"]))
    return _D


_REC = {}


def rec(kind):
    if kind not in _REC:
        v = V_WALK if kind == "walk" else V_RUN
        _REC[kind] = person(v, data()["mj"]["sample"][kind]["seed"], SNOW, record=True)
    return _REC[kind]


_SH = {}


def shown():
    if not _SH:
        d = data()
        rw, rr = rec("walk"), rec("run")
        nw, nr = rw["n"], rr["n"]
        cut = 1 - nr / nw
        vp, hp = d["vp"], d["hp"]
        m_w, _ = binned_mean(vp, hp, 1.3, 1.5)
        m_r, _ = binned_mean(vp, hp, 4.9, 5.1)
        m_7, _ = binned_mean(vp, hp, 6.85, 7.0 + 1e-9)
        _SH.update(nw=nw, nr=nr, cut=cut, pct=pct(cut), tenths=tenths(cut),
                   walk_top=int(rw["top"].sum()), walk_front=int((~rw["top"]).sum()),
                   run_top=int(rr["top"].sum()), run_front=int((~rr["top"]).sum()),
                   cut_curve=1 - m_r / m_w, cut_top=1 - m_7 / m_w, curve_w=m_w, curve_r=m_r, curve_7=m_7,
                   pct_top=pct(1 - m_7 / m_w), pct_curve=pct(1 - m_r / m_w))
    return _SH


def fmt_n(n):
    return f"{int(n):,}"


# ---------- 札の文 ----------
def _cards_text():
    sh = shown()
    return {
        "r1": "走る人は時速18km。\n歩く人は時速5km。",
        "r2": "体に当たった雪のかけらを、\n1個ずつ数える。",
        "r3": "雪はまっすぐ落ちる。\n風はない。",
        "s1": "たとえば、この2人で数える。",
        "s2": f"走る人 {fmt_n(sh['nr'])}個\n歩く人 {fmt_n(sh['nw'])}個",
        "ans": f"正解は『{dict((o[0], o[1]) for o in OPTIONS)[answer_by_rule(cut_of())]}』。",
        "a1": f"この2人は{sh['pct']}%減。\nいちばん近いのは1割。",
        "n1": "1万人が、好きな速さで\n100mを進んだ。",
        "n2": f"走ると{sh['pct_curve']}%減。\n全力でも{sh['pct_top']}%減。",
        "rs1": "歩く人でも、上から当たる雪は\n全体の1割だけ。",
        "rs2": "残りの9割は前から当たる。\nここは走っても減らない。",
        "tw": "雨の速さで落ちるなら、\n走ると3割減る。",
        "q": "雪の日、あなたは\n走りますか？ 歩きますか？",
    }


CARD_TEXT = _cards_text()
CARD_ORDER = ["r1", "r2", "r3", "s1", "s2", "ans", "a1", "n1", "n2", "rs1", "rs2", "tw", "q"]


def need(s_):
    n_ = len(s_.replace("\n", ""))
    return max(0.12 * n_ + 1.0, 0.5 + max(len(x) for x in s_.split("\n")) / 6.0)


def hold(key):
    return need(CARD_TEXT[key]) + 0.05


def setup():
    global T_R1, T_R2, T_R3, T_S0, S2_AT, T_REV, T_N0, T_D0, T_D1, T_RS, T_TW, T_Q, DURATION, SCENES, CARDS, STAGES
    T_R1 = T_GO
    T_R2 = T_R1 + max(3.6, 0.2 + hold("r1") + 0.1)
    T_R3 = T_R2 + max(3.8, 0.2 + hold("r2") + 0.1)
    T_S0 = T_R3 + max(3.2, 0.2 + hold("r3") + 0.1)
    S2_AT = S_GO + RACE_RUN + RACE_WALK + 0.35
    T_REV = T_S0 + S2_AT + hold("s2") + 0.15
    T_N0 = T_REV + 0.2 + hold("ans") + 0.07 + hold("a1") + 0.15
    T_D0 = T_N0 + 0.6
    T_D1 = T_D0 + D_DUR
    T_RS = T_N0 + 0.2 + hold("n1") + 0.05 + hold("n2") + 0.15
    T_TW = T_RS + 0.2 + hold("rs1") + 0.05 + hold("rs2") + 0.15
    T_Q = T_TW + max(4.6, 0.2 + hold("tw") + 0.2)
    DURATION = T_Q + 0.25 + hold("q") + 0.15
    SCENES = [("冒頭（問い・三択・亀・予想して・雪の道2本）", 0.0, T_GO), ("ルール① 歩く人と走る人の速さ", T_R1, T_R2),
              ("ルール② 当たった雪を数える（寄り）", T_R2, T_R3), ("ルール③ 雪はまっすぐ・風なし", T_R3, T_S0),
              ("見本の2人（100m）", T_S0, T_REV), ("答え", T_REV, T_N0), ("1万人の数え上げ", T_N0, T_RS),
              ("理由 上から・前から", T_RS, T_TW), ("ひねり 落ちる速さを雨と同じに", T_TW, T_Q), ("締め・チャンネル登録", T_Q, DURATION)]
    c = CARD_TEXT
    CARDS = {
        "r1": (c["r1"], T_R1 + 0.2, T_R1 + 0.2 + hold("r1")),
        "r2": (c["r2"], T_R2 + 0.2, T_R2 + 0.2 + hold("r2")),
        "r3": (c["r3"], T_R3 + 0.2, T_R3 + 0.2 + hold("r3")),
        "s1": (c["s1"], T_S0 + 0.2, T_S0 + S2_AT - 0.1),
        "s2": (c["s2"], T_S0 + S2_AT, T_S0 + S2_AT + hold("s2")),
        "ans": (c["ans"], T_REV + 0.2, T_REV + 0.2 + hold("ans")),
        "a1": (c["a1"], T_REV + 0.27 + hold("ans"), T_REV + 0.27 + hold("ans") + hold("a1")),
        "n1": (c["n1"], T_N0 + 0.2, T_N0 + 0.2 + hold("n1")),
        "n2": (c["n2"], T_N0 + 0.25 + hold("n1"), T_N0 + 0.25 + hold("n1") + hold("n2")),
        "rs1": (c["rs1"], T_RS + 0.2, T_RS + 0.2 + hold("rs1")),
        "rs2": (c["rs2"], T_RS + 0.25 + hold("rs1"), T_RS + 0.25 + hold("rs1") + hold("rs2")),
        "tw": (c["tw"], T_TW + 0.2, T_TW + 0.2 + hold("tw")),
        "q": (c["q"], T_Q + 0.25, T_Q + 0.25 + hold("q")),
    }
    # (絵, 始まり, 終わり, 出る早さ, 消える早さ)。0 は一瞬で替える（同じ絵が続く所で薄くならないように）
    STAGES = [(content_intro, -1.0, T_R1, 0.35, 0.3), (content_r1, T_R1, T_R2, 0.35, 0.3), (content_r2, T_R2, T_R3, 0.35, 0.3),
              (content_r3, T_R3, T_S0, 0.35, 0.0), (content_sample, T_S0, T_N0, 0.0, 0.3), (content_count, T_N0, T_RS, 0.35, 0.3),
              (content_why, T_RS, T_TW, 0.35, 0.3), (content_tw, T_TW, T_Q, 0.35, 0.3), (content_closing, T_Q, DURATION + 1, 0.35, 0.3)]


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


# ---- 人（部品の画像だけ。元の絵は左向きなので、右へ進む人は左右反転する）----
class Fig:
    def __init__(self, kind, h, gray=False, face_right=True):
        from PIL import Image, ImageOps
        im = Image.open(ASSET / f"yuki_{kind}_cut.png").convert("RGBA")
        if face_right:
            im = ImageOps.mirror(im)
        im = im.crop(im.getbbox())
        self.h = int(round(h))
        self.w = int(round(im.width * self.h / im.height))
        arr = np.array(im.resize((self.w, self.h), Image.LANCZOS)).astype(np.float32)
        if gray:                                    # 灰色寄り（歩く人でも走る人でもない立ち姿）
            lum = (arr[..., 0] * 0.30 + arr[..., 1] * 0.59 + arr[..., 2] * 0.11)[..., None]
            rgb = (lum + 0.15 * (arr[..., :3] - lum)) * np.array([0.97, 1.0, 1.04])
            arr[..., :3] = np.clip(rgb * 1.08 + 10, 0, 255)
        a = arr[..., 3] / 255.0
        bg = np.empty((self.h, self.w, 4), np.uint8)
        bg[..., 0] = arr[..., 2] * a
        bg[..., 1] = arr[..., 1] * a
        bg[..., 2] = arr[..., 0] * a
        bg[..., 3] = arr[..., 3]
        self.arr = np.ascontiguousarray(bg)
        self.surf = cairo.ImageSurface.create_for_data(memoryview(self.arr), cairo.FORMAT_ARGB32, self.w, self.h, self.w * 4)
        op = arr[..., 3] > 100
        has = op.any(1)
        self.left = np.where(has, op.argmax(1), self.w // 2)
        self.right = np.where(has, self.w - 1 - op[:, ::-1].argmax(1), self.w // 2)


_FIGS = {}


def fig(kind, h, gray=False, face_right=True):
    key = (kind, int(round(h)), gray, face_right)
    if key not in _FIGS:
        _FIGS[key] = Fig(kind, h, gray, face_right)
    return _FIGS[key]


class HitLayer:
    """1人ぶんの当たった雪片を、体の形の上に点で積む。青＝上から（頭と肩）・橙＝前から（体の前側）"""

    def __init__(self, r, f, seed):
        g = np.random.default_rng(seed)
        n = len(r["t"])
        top = r["top"]
        row_top = (g.random(n) * 0.14 * f.h).astype(np.int64)
        row_front = np.clip(((1 - r["z"] / BH) * (f.h - 1)).astype(np.int64), 0, f.h - 1)
        row = np.where(top, row_top, row_front)
        L, R = f.left[row].astype(float), f.right[row].astype(float)
        span = np.maximum(R - L, 1.0)
        u = g.random(n)
        x = np.where(top, L + u * span, R - u * np.minimum(span, 0.45 * f.w))
        self.ix = np.clip(x.astype(np.int64), 0, f.w - 2)
        self.iy = np.clip(row, 0, f.h - 2)
        self.t, self.top, self.f = r["t"], top, f

    def count(self, tau):
        return int(np.searchsorted(self.t, tau, side="right"))

    def image(self, tau, alpha=0.3):
        f = self.f
        k = self.count(tau)
        ix, iy, tp = self.ix[:k:10], self.iy[:k:10], self.top[:k:10]        # 点1つ＝10個
        size = f.w * f.h
        cov_t = np.zeros(size)
        cov_f = np.zeros(size)
        for dx, dy in ((0, 0), (1, 0), (0, 1), (1, 1)):
            idx = (iy + dy) * f.w + (ix + dx)
            cov_t += np.bincount(idx[tp], minlength=size)
            cov_f += np.bincount(idx[~tp], minlength=size)
        at = 1 - (1 - alpha) ** cov_t
        af = 1 - (1 - alpha) ** cov_f
        ct, cf = hexrgb(SKY), hexrgb(ORANGE)
        out = np.zeros((f.h, f.w, 4), np.uint8)
        for c, kk in ((2, 0), (1, 1), (0, 2)):
            pm = ct[c] * at + cf[c] * af * (1 - at)
            out[:, :, kk] = (pm.reshape(f.h, f.w) * 255).astype(np.uint8)
        out[:, :, 3] = ((at + af * (1 - at)).reshape(f.h, f.w) * 255).astype(np.uint8)
        out = np.ascontiguousarray(out)
        surf = cairo.ImageSurface.create_for_data(memoryview(out), cairo.FORMAT_ARGB32, f.w, f.h, f.w * 4)
        return surf, out, k


_LAYERS = {}


def layer(kind):
    if kind not in _LAYERS:
        _LAYERS[kind] = HitLayer(rec(kind), fig(kind, H_F), 5 if kind == "walk" else 6)
    return _LAYERS[kind]


# ---- 雪（白丸に細い輪郭。紙が白いので、輪郭がないと見えない）----
_RS = np.random.default_rng(4)
N_SNOW = 260
S_X = _RS.uniform(-10, 970, N_SNOW)
S_PH = _RS.uniform(0, 3000, N_SNOW)
S_SP = _RS.uniform(150, 260, N_SNOW)
S_R = _RS.uniform(4.5, 8.5, N_SNOW)
S_FRONT = _RS.random(N_SNOW) < 0.2


def draw_snow(ctx, t, y0, y1, front, a=1.0, x0=0.0, x1=960.0, dens=1.0, big=1.0):
    if a <= 0:
        return
    span = y1 - y0
    sel = np.where(S_FRONT == front)[0]
    sel = sel[:max(1, int(len(sel) * dens))]
    ctx.set_line_width(1.6)
    for i in sel:
        r = S_R[i] * (1.3 if front else 1.0) * big
        yy = y0 + ((S_PH[i] + S_SP[i] * t) % (span + 2 * r)) - r
        xx = x0 + (S_X[i] % (x1 - x0))
        ctx.arc(xx, yy, r, 0, 2 * math.pi)
        ctx.set_source_rgba(1, 1, 1, 0.96 * a)
        ctx.fill_preserve()
        ctx.set_source_rgba(*hexrgb(FLAKE_EDGE, 0.9 * a))
        ctx.stroke()


# ---- 道（2本）----
LANE = {"run": (64.0, 372.0, 360.0), "walk": (388.0, 696.0, 684.0)}      # 帯の上・下・足元
X0, X1 = 290.0, 830.0                                                    # スタート・ゴール（枠の中のx）
H_F = 250.0                                                              # 道の場面の人の高さ
STEP = {"run": 3.0, "walk": 1.6}                                         # 歩調（動画の1秒に何歩ぶんの周期か）
VEL = {"run": V_RUN, "walk": V_WALK}


def draw_lanes(ctx, flags=True):
    for kind in ("run", "walk"):
        top, bot, gy = LANE[kind]
        rrect(ctx, 0, top, 960, bot - top, 16)
        ctx.set_source_rgba(*hexrgb(BAND))
        ctx.fill()
        ctx.set_source_rgba(*hexrgb(BAND_EDGE, 0.9))
        ctx.set_line_width(4)
        ctx.move_to(12, gy + 3)
        ctx.line_to(948, gy + 2)
        ctx.stroke()
    if flags:
        for x in (X0, X1):
            ctx.set_source_rgba(*hexrgb(RED, 0.8))
            ctx.set_line_width(3)
            ctx.set_dash([8, 7])
            ctx.move_to(x, LANE["run"][0] + 6)
            ctx.line_to(x, LANE["walk"][2] + 8)
            ctx.stroke()
            ctx.set_dash([])


def lane_labels(ctx, speeds_on=0.0):
    for kind, name, spd in (("run", "走る人", "時速18km"), ("walk", "歩く人", "時速5km")):
        top = LANE[kind][0]
        text(ctx, name, 28, top + 30, 32, INK, align="left")
        if speeds_on > 0:
            text(ctx, spd, 28, top + 72, 30, RED, align="left", alpha=speeds_on)


def tau_main(t):
    """見本: 動画の時刻 → 世界の秒（走る人が100mを走りきる間はゆっくり、そのあとは早送り）"""
    u = t - (T_S0 + S_GO)
    if u <= 0:
        return 0.0
    if u < RACE_RUN:
        return TW_RUN * u / RACE_RUN
    return min(TW_WALK, TW_RUN + (TW_WALK - TW_RUN) * (u - RACE_RUN) / RACE_WALK)


def video_of_tau(tau):
    """tau_main の逆（音を合わせるため）"""
    if tau <= TW_RUN:
        return T_S0 + S_GO + RACE_RUN * tau / TW_RUN
    return T_S0 + S_GO + RACE_RUN + RACE_WALK * (tau - TW_RUN) / (TW_WALK - TW_RUN)


def draw_figs(ctx, t, tau, hits=False, alpha=1.0, idle_amp=0.3):
    for kind in ("run", "walk"):
        top, bot, gy = LANE[kind]
        p = clamp01(VEL[kind] * tau / D)
        cx = X0 + (X1 - X0) * p
        amp = idle_amp if tau <= 0 else clamp01((1 - p) * D / 2.5)
        bob = -amp * (6.0 if kind == "run" else 3.0) * abs(math.sin(2 * math.pi * STEP[kind] * t))
        f = fig(kind, H_F)
        x0, y0 = cx - f.w / 2, gy - f.h + bob
        ctx.push_group()
        ctx.set_source_surface(f.surf, x0, y0)
        ctx.paint()
        if hits:
            surf, _keep, _k = layer(kind).image(tau)
            ctx.set_operator(cairo.OPERATOR_ATOP)
            ctx.set_source_surface(surf, x0, y0)
            ctx.paint()
            ctx.set_operator(cairo.OPERATOR_OVER)
        ctx.pop_group_to_source()
        ctx.paint_with_alpha(alpha)


def draw_counters(ctx, t, tau, a=1.0):
    for kind in ("run", "walk"):
        top, bot, gy = LANE[kind]
        p = clamp01(VEL[kind] * tau / D)
        cx = X0 + (X1 - X0) * p
        s = f"当たった雪 {fmt_n(layer(kind).count(tau))}個"
        half = core.text_width(s, 32) / 2 + 4
        text(ctx, s, min(max(cx, 30 + half), X1 - 20 - half), gy - H_F - 24, 32, INK, alpha=a)


def road_scene(ctx, t, tau, hits=False, idle_amp=0.3, flags=True):
    draw_lanes(ctx, flags)
    draw_snow(ctx, t, 0, STAGE_H, False)
    draw_figs(ctx, t, tau, hits, idle_amp=idle_amp)
    draw_snow(ctx, t, 0, STAGE_H, True, a=0.9)
    ctx.rectangle(0, 0, 960, 62)                    # 上の余白（文字の行）には雪を重ねない
    ctx.set_source_rgba(*hexrgb(STAGE_FILL))
    ctx.fill()


# ---------- 各場面の絵（パネル内の座標 960×715）----------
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
    """冒頭: 雪の道が上下に2本（上が走る人・下が歩く人）。0秒目から雪が降り、2人が同時に動き出す。名札の色・点・数はなし"""
    road_scene(ctx, t, F_INTRO * t)
    lane_labels(ctx)


@pane
def content_r1(ctx, t):
    """ルール①: 2人の速さ（付せんの文字）"""
    road_scene(ctx, t, 0.0)
    u = t - T_R1
    lane_labels(ctx, ease_out(clamp01((u - 0.5) / 0.3)))
    b = ease_out(clamp01((u - 0.2) / 0.3))
    text(ctx, "スタート", X0, 40, 28, INK, bold=False, alpha=b)
    text(ctx, "ゴール", X1, 40, 28, INK, bold=False, alpha=b)
    text(ctx, "← 100m →", (X0 + X1) / 2, 40, 28, INK, bold=False, alpha=b)


CLOSE_H = 1300.0


@pane
def content_r2(ctx, t):
    """ルール②: 寄りの枠。灰色の立ち姿に、雪のかけらが肩に当たって点が1つ残る（点は1色・歩く人でも走る人でもない）"""
    u = t - T_R2
    f = fig("walk", CLOSE_H, gray=True)
    fx, fy = 330 - f.w / 2, 30.0
    row = int(0.27 * f.h)
    sx_, sy_ = fx + (f.left[row] + f.right[row]) / 2, fy + row
    draw_snow(ctx, t, 0, STAGE_H, False, x0=0, x1=960, dens=0.16, big=2.4)
    ctx.set_source_surface(f.surf, fx, fy)
    ctx.paint()
    fall0, fall = 0.4, 1.4
    q = (u - fall0) / fall
    if 0 <= q < 1:                                  # 肩へ落ちるかけら
        yy = -30 + (sy_ + 30) * q * q
        ctx.arc(sx_, yy, 20, 0, 2 * math.pi)
        ctx.set_source_rgba(1, 1, 1, 1)
        ctx.fill_preserve()
        ctx.set_source_rgba(*hexrgb(FLAKE_EDGE))
        ctx.set_line_width(3)
        ctx.stroke()
    if q >= 1:
        k = clamp01((u - fall0 - fall) / 0.25)
        pop = 1 + 0.5 * (1 - ease_out(k))
        ctx.arc(sx_, sy_, 13 * pop, 0, 2 * math.pi)
        ctx.set_source_rgba(*hexrgb("#d6246e"))
        ctx.fill_preserve()
        ctx.set_source_rgba(1, 1, 1, 1)
        ctx.set_line_width(3)
        ctx.stroke()
        b = ease_out(clamp01((u - fall0 - fall - 0.15) / 0.3))
        note.pen_line(ctx, sx_ + 24, sy_ - 8, sx_ + 190, sy_ - 70, RED, seed=9, width=5, progress=b, alpha=b)
        text(ctx, "1個", sx_ + 265, sy_ - 85, 64, RED, alpha=b)


@pane
def content_r3(ctx, t):
    """ルール③: 雪はまっすぐ落ちる・風なし。隅に小さく「計算での見立て」"""
    road_scene(ctx, t, 0.0)
    lane_labels(ctx, 1.0)
    text(ctx, f"{SNOW_NOTE}: 1時間に1cm積もる雪", 480, 36, 26, INK, bold=False, alpha=ease_out(clamp01((t - T_R3 - 0.3) / 0.3)))


LEG_Y = 36.0


def swatch_legend(ctx, items, y, size, a=1.0, cx=480.0):
    ws = [50 + core.text_width(lab, size, bold=False) for _, lab in items]
    gap = 50
    x = cx - (sum(ws) + gap * (len(items) - 1)) / 2
    for (col, lab), w in zip(items, ws):
        ctx.rectangle(x, y - 17, 34, 34)
        ctx.set_source_rgba(*hexrgb(col, a))
        ctx.fill_preserve()
        _stroke(ctx, 2, INK, 0.7 * a)
        text(ctx, lab, x + 48, y, size, INK, align="left", bold=False, alpha=a)
        x += w + gap


@pane
def content_sample(ctx, t):
    """見本の2人（種を試して理論値にいちばん近かった2人）。100m を進むあいだに当たった雪を、青＝上から・橙＝前から の点で体に残す。
    そのあと答え（大きい 7%）まで同じ道の絵が続く"""
    tau = tau_main(t)
    road_scene(ctx, t, tau, hits=True, idle_amp=0.3)
    lane_labels(ctx, 1.0)
    u = t - T_S0
    if u >= S_GO - 0.3:
        swatch_legend(ctx, [(SKY, "青＝上から当たった"), (ORANGE, "橙＝前から当たった")], LEG_Y, 28, ease_out(clamp01((u - S_GO + 0.3) / 0.3)), cx=370.0)
        draw_counters(ctx, t, tau, ease_out(clamp01((u - S_GO + 0.3) / 0.3)))
    if T_S0 + S_GO + RACE_RUN <= t < T_S0 + S_GO + RACE_RUN + RACE_WALK:
        text(ctx, "早送り ▶▶", 868, LEG_Y, 28, RED, align="right")
    k = ease_out(clamp01((t - CARDS["a1"][1]) / 0.35))
    if k > 0:
        sh = shown()
        pw, ph, pcx, pcy = 300.0, 200.0, 315.0, 366.0
        s = 0.95 + 0.05 * k
        ctx.save()
        ctx.translate(pcx, pcy)
        ctx.scale(s, s)
        rrect(ctx, -pw / 2, -ph / 2, pw, ph, 24)
        ctx.set_source_rgba(1, 1, 1, 0.94 * k)
        ctx.fill_preserve()
        _stroke(ctx, 4, RED, 0.9 * k)
        text(ctx, f"{sh['pct']}%", 0, 0, 170, RED, alpha=k)
        ctx.restore()


# ---- 1万人の散布図 ----
PX0, PX1, PY0, PY1 = 150.0, 880.0, 100.0, 520.0
VMIN, VMAX, YMAX = 0.5, 7.5, 36000.0
RX0, RY0 = int(PX0) - 20, int(PY0) - 30
RW, RH = int(PX1 - PX0) + 40, int(PY1 - PY0) + 60
_OFFS = [(dx, dy) for dx in range(-2, 3) for dy in range(-2, 3) if dx * dx + dy * dy <= 5]
_PERM = np.random.default_rng(11).permutation(N_PEOPLE)


def sx(v):
    return PX0 + (np.asarray(v, dtype=float) - VMIN) / (VMAX - VMIN) * (PX1 - PX0)


def sy(h):
    return PY1 - np.asarray(h, dtype=float) / YMAX * (PY1 - PY0)


def raster_dots(xs, ys, col, alpha=0.5):
    ix = np.round(xs - RX0).astype(np.int64)
    iy = np.round(ys - RY0).astype(np.int64)
    cov = np.zeros(RW * RH)
    for dx, dy in _OFFS:
        x2, y2 = ix + dx, iy + dy
        ok = (x2 >= 0) & (x2 < RW) & (y2 >= 0) & (y2 < RH)
        cov += np.bincount((y2 * RW + x2)[ok], minlength=RW * RH)
    al = 1 - (1 - alpha) ** cov
    c = hexrgb(col)
    out = np.zeros((RH, RW, 4), np.uint8)
    for ch, kk in ((2, 0), (1, 1), (0, 2)):
        out[:, :, kk] = (c[ch] * al * 255).reshape(RH, RW).astype(np.uint8)
    out[:, :, 3] = (al * 255).reshape(RH, RW).astype(np.uint8)
    out = np.ascontiguousarray(out)
    return cairo.ImageSurface.create_for_data(memoryview(out), cairo.FORMAT_ARGB32, RW, RH, RW * 4), out


def draw_axes(ctx, a):
    note.pen_line(ctx, PX0 - 6, PY0 - 10, PX0 - 6, PY1 + 3, INK, seed=3, width=4.5, alpha=0.85 * a)
    note.pen_line(ctx, PX0 - 6, PY1 + 3, PX1 + 10, PY1 + 3, INK, seed=4, width=4.5, alpha=0.85 * a)
    for val, lab in ((0, "0"), (10000, "1万"), (20000, "2万"), (30000, "3万")):
        yy = float(sy(val))
        ctx.set_source_rgba(*hexrgb(INK, 0.7 * a))
        ctx.set_line_width(3)
        ctx.move_to(PX0 - 14, yy)
        ctx.line_to(PX0 - 6, yy)
        ctx.stroke()
        text(ctx, lab, PX0 - 20, yy, 28, INK, align="right", bold=False, alpha=a)
    for kmh in (5, 10, 15, 20, 25):
        v = kmh / 3.6
        xx = float(sx(v))
        ctx.set_source_rgba(*hexrgb(INK, 0.7 * a))
        ctx.set_line_width(3)
        ctx.move_to(xx, PY1 + 3)
        ctx.line_to(xx, PY1 + 12)
        ctx.stroke()
        text(ctx, str(kmh), xx, PY1 + 34, 28, INK, alpha=a)
    text(ctx, "ゆっくり歩き", PX0 + 5, PY1 + 78, 28, INK, align="left", bold=False, alpha=a)
    text(ctx, "全力疾走", PX1 - 20, PY1 + 78, 28, INK, align="right", bold=False, alpha=a)
    text(ctx, "進む速さ（時速km）", (PX0 + PX1) / 2, PY1 + 118, 30, INK, bold=False, alpha=a)
    text(ctx, "当たった雪（個）", PX0 - 95, PY0 - 28, 28, INK, align="left", bold=False, alpha=a)
    text(ctx, "点1つ＝1人", 868, PY0 - 28, 28, INK, align="right", bold=False, alpha=a)


@pane
def content_count(ctx, t):
    """1万人（速さ1〜7m/s・1人ずつ別の運）の散布図。点は1色。帯がほぼ横一直線。最後に全力のところを赤丸"""
    d = data()
    sh = shown()
    draw_axes(ctx, 1.0)
    kp = int(N_PEOPLE * clamp01((t - T_D0) / D_DUR))
    if kp > 0:
        idx = _PERM[:kp]
        surf, _keep = raster_dots(sx(d["vp"][idx]), sy(d["hp"][idx]), PUR)
        ctx.set_source_surface(surf, RX0, RY0)
        ctx.paint()
    if kp < N_PEOPLE:
        s = f"ためした人 {fmt_n(kp)} / 10,000人"
        text(ctx, s, 480, 40, 34, INK, bold=True)
    t2 = CARDS["n2"][1]
    b = ease_out(clamp01((t - t2 - 0.15) / 0.3))
    if b > 0:
        for v, n, lab, sd, dy in ((V_WALK, sh["nw"], "歩く人", 61, -62), (V_RUN, sh["nr"], "走る人", 62, 62)):
            px, py = float(sx(v)), float(sy(n))
            note.pen_circle(ctx, px, py, 22, 22, INK, seed=sd, width=4, alpha=b, progress=clamp01((t - t2 - 0.15) / 0.5))
            text(ctx, lab, px + 6, py + dy, 30, INK, alpha=b)
    b2 = ease_out(clamp01((t - t2 - 0.15) / 0.3))
    if b2 > 0:
        px, py = float(sx(6.95)), float(sy(sh["curve_7"]))
        note.pen_circle(ctx, px, py, 30, 24, RED, seed=71, width=6, alpha=b2, progress=clamp01((t - t2 - 0.15) / 0.5))
        text(ctx, "全力（時速25km）", PX1, py + 120, 30, RED, align="right", alpha=b2)


# ---- 理由: 上から／前から の積み上げ棒 ----
BAR_Y, BAR_K = 600.0, 400.0 / 32000.0
BAR_X = {"walk": 330.0, "run": 650.0}
BAR_W = 200.0


def stack_bars(ctx, x, base, k, parts, a=1.0, w=BAR_W, grow=(1.0, 1.0)):
    """parts = [(個数, 色)] 下から積む"""
    y = base
    for (n, col), g in zip(parts, grow):
        hh = n * k * g
        if hh <= 0.5:
            continue
        y -= hh
        ctx.set_source_rgba(*hexrgb(col, 0.8 * a))
        ctx.rectangle(x - w / 2, y, w, hh)
        ctx.fill()
        ctx.set_source_rgba(*hexrgb(INK, 0.85 * a))
        ctx.set_line_width(4)
        ctx.set_line_join(cairo.LINE_JOIN_ROUND)
        ctx.rectangle(x - w / 2, y, w, hh)
        ctx.stroke()
    return y


@pane
def content_why(ctx, t):
    """理由: 見本の2人の当たった雪を、上から（青）と前から（橙）に分けて積む。橙は2人とも同じ高さ"""
    sh = shown()
    u = t - T_RS
    note.pen_line(ctx, 215, BAR_Y + 3, 890, BAR_Y + 2, INK, seed=8, width=4.5, alpha=0.85)
    swatch_legend(ctx, [(SKY, "青＝上から当たった"), (ORANGE, "橙＝前から当たった")], LEG_Y, 28)
    e_f = ease_out(clamp01((u - 0.3) / 0.7))
    e_t = ease_out(clamp01((u - 0.9) / 0.6))
    for kind, lab in (("walk", "歩く人"), ("run", "走る人")):
        cx = BAR_X[kind]
        nf, nt = sh[kind + "_front"], sh[kind + "_top"]
        ytop = stack_bars(ctx, cx, BAR_Y, BAR_K, [(nf, ORANGE), (nt, SKY)], 1.0, grow=(e_f, e_t))
        if u >= 1.6:
            b = ease_out(clamp01((u - 1.6) / 0.3))
            tot_ = nf + nt
            if kind == "walk":
                sf, st, lx, al_ = f"前から {tenths(nf / tot_)}割", f"上から {tenths(nt / tot_)}割", cx - BAR_W / 2 - 14, "right"
            else:
                sf, st, lx, al_ = f"前から {pct(nf / tot_)}%", f"上から {pct(nt / tot_)}%", cx + BAR_W / 2 + 14, "left"
            # 2026-11-21 画面の文字を減らす決まり: 前から・合計の数字は出さず、上からの割合だけ（9割は札が言う）
            text(ctx, st, lx, BAR_Y - nf * BAR_K - nt * BAR_K / 2, 34, INK, align=al_, alpha=b)
        text(ctx, lab, cx, BAR_Y + 44, 36, INK)


# ---- ひねり: 落ちる速さだけ雨と同じに（歩く人を100とした割合で、雪と雨を並べる）----
TW_BASE, TW_K = 560.0, 4.0                         # 歩く人=100 の高さ 400px


def tw_parts(med):
    w = float(expected(V_WALK, med))
    return {"walk": (float(top_part(V_WALK, med)) / w * 100, float(front_part(med)) / w * 100),
            "run": (float(top_part(V_RUN, med)) / w * 100, float(front_part(med)) / w * 100)}


@pane
def content_tw(ctx, t):
    u = t - T_TW
    note.pen_line(ctx, 60, TW_BASE + 3, 900, TW_BASE + 2, INK, seed=18, width=4.5, alpha=0.85)
    swatch_legend(ctx, [(SKY, "青＝上から当たった"), (ORANGE, "橙＝前から当たった")], LEG_Y, 28)
    text(ctx, "歩く人を100としたときの、当たる数", 480, 82, 30, INK, bold=False)
    groups = [("雪（秒速1m）", snow_at(U_SNOW), (215.0, 385.0), 0.5), ("雨の速さ（秒速6.5m）", snow_at(U_RAIN), (600.0, 770.0), 1.8)]
    for name, med, xs, t0 in groups:
        parts = tw_parts(med)
        g = ease_out(clamp01((u - t0) / 0.7))
        if g <= 0:
            continue
        for kind, x in zip(("walk", "run"), xs):
            top_, front_ = parts[kind]
            stack_bars(ctx, x, TW_BASE, TW_K, [(front_, ORANGE), (top_, SKY)], g, w=120.0)
            text(ctx, "歩く" if kind == "walk" else "走る", x, TW_BASE + 34, 28, INK, alpha=g)
        c = cut_of(med)
        x = xs[1]
        text(ctx, f"{pct(c)}%減", x, TW_BASE - (parts["run"][0] + parts["run"][1]) * TW_K - 34, 40, RED, alpha=g)
        text(ctx, name, (xs[0] + xs[1]) / 2, TW_BASE + 84, 30, INK, alpha=g)


BTN_Y = 628.0
CLOSE_GY = 560.0


@pane
def content_closing(ctx, t):
    """締め: 雪の中の走る人と歩く人（向かい合う）。最後の3秒に「チャンネル登録」の札（声なし・人や問いの札に重ねない）"""
    rrect(ctx, 0, 110, 960, 470, 16)
    ctx.set_source_rgba(*hexrgb(BAND))
    ctx.fill()
    ctx.set_source_rgba(*hexrgb(BAND_EDGE, 0.9))
    ctx.set_line_width(4)
    ctx.move_to(12, CLOSE_GY + 3)
    ctx.line_to(948, CLOSE_GY + 2)
    ctx.stroke()
    draw_snow(ctx, t, 0, 600, False)
    for kind, cx, right in (("run", 300.0, True), ("walk", 660.0, False)):
        f = fig(kind, 330.0, face_right=right)
        bob = -(5.0 if kind == "run" else 2.5) * abs(math.sin(2 * math.pi * STEP[kind] * t))
        ctx.set_source_surface(f.surf, cx - f.w / 2, CLOSE_GY - f.h + bob)
        ctx.paint()
    draw_snow(ctx, t, 0, 600, True, a=0.9)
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


def fade_alpha(t, s0, s1, fi, fo):
    a_in = (1.0 if t >= s0 else 0.0) if fi <= 0 else ss(s0 - 0.05, s0 - 0.05 + fi, t)
    a_out = (1.0 if t < s1 else 0.0) if fo <= 0 else 1 - ss(s1, s1 + fo, t)
    return a_in * a_out


def cy_of(t):
    return lerp(CY_INTRO, CY_FINAL, INTRO.moved(t))


def draw_stage(ctx, t):
    cy = cy_of(t)
    ctx.save()
    rrect(ctx, 60, cy - 35, 960, STAGE_H, 24)
    ctx.set_source_rgba(*hexrgb(STAGE_FILL))
    ctx.fill_preserve()
    ctx.clip()
    for fn, s0, s1, fi, fo in STAGES:
        ca = fade_alpha(t, s0, s1, fi, fo)
        if ca > 0:
            fn(ctx, cy, t, ca)
    d_ = 0.40 * (1 - ss(0.0, 0.9, t))
    if d_ > 0:
        ctx.set_source_rgba(0.08, 0.07, 0.16, d_)
        ctx.paint()
    ctx.restore()
    rrect(ctx, 60, cy - 35, 960, STAGE_H, 24)
    _stroke(ctx, 3, PENCIL, 0.6)


def win(t, a, b, fi=0.3, fo=0.3):
    return clamp01((t - a) / fi) * (1 - clamp01((t - (b - fo)) / fo))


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
    """この回だけの冒頭。上: 小さい付せん・問い2行（同じ大きさ）・三択（横1列）。その下に雪の道2本（0秒目から動く）。亀と予想して"""
    T_CHO = T_CHO
    T_MSG = T_MSG
    T_CD = T_CD
    T_MOVE = T_MOVE
    T_GO = T_GO

    def _intro(self, ctx, t, a):
        sz = min(big_size(840.0), 108.0)
        pop0 = ease_out(t / 0.4)
        note.sticky(ctx, "走る人と歩く人", 565, 430, 34, "blue", a=a * pop0, tilt=-0.02)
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
            core.rrect(ctx, 505, 1280, 225, 128, 16)
            ctx.fill()
            note.hand_text(ctx, "1万人で", 522, 1318, 34, INK, seed=61, alpha=a2)
            note.hand_text(ctx, "確かめる →", 522, 1372, 34, INK, seed=62, alpha=a2)
        if t >= self.T_CD[0]:
            a2 = ease_out((t - self.T_CD[0]) / 0.2) * a
            n = sum(1 for c in self.T_CD if c <= t)
            age = t - self.T_CD[n - 1]
            cx, cy = 832.0, 1342.0
            fill(ctx, (*hexrgb(PAPER)[:3], 0.96 * a2))
            core.rrect(ctx, cx - 100, cy - 120, 200, 190, 18)
            ctx.fill_preserve()
            ctx.set_source_rgba(*hexrgb(PENCIL, 0.7 * a2))
            ctx.set_line_width(2.5)
            ctx.stroke()
            note.tape(ctx, cx, cy - 120, 110, 30, -0.04, a=a2)
            note.hand_text(ctx, "予想して！", cx, cy - 72, 36, RED, seed=41, alpha=a2, align="center")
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
setup()


# ---------- 本体 ----------
def body(ctx, t):
    draw_stage(ctx, t)
    for key in CARDS:
        if key == "ans":
            bottom_card(ctx, t, key, 52, fg=RED)
        elif key == "q":
            bottom_card(ctx, t, key, 46, color="pink")
        elif key in ("a1", "s2", "n2", "rs1", "rs2", "tw", "n1", "r1", "r2", "r3"):
            bottom_card(ctx, t, key, 38 if key in ("s2", "tw") else 40, y=1390.0)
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
    mx.add(T_R1 + 0.2, bell(659.3, 0.8), 0.3)
    mx.add(T_R2 + 0.3, blip(520, 0.06), 0.25)
    mx.add(T_R2 + 0.4 + 1.4, thump(), 0.3)                       # かけらが肩に当たる
    mx.add(T_R2 + 0.4 + 1.4, blip(1046.5, 0.12), 0.3)
    mx.add(T_R3 + 0.2, bell(587.3, 0.8), 0.25)
    mx.add(T_S0 + 0.1, bell(784.0, 0.6), 0.25)
    mx.add(T_S0 + S_GO, blip(880.0, 0.2), 0.3)
    mx.add(T_S0 + S_GO + RACE_RUN, blip(1046.5, 0.25), 0.45)    # 走る人がゴール
    mx.add(T_S0 + S_GO + RACE_RUN + RACE_WALK, blip(784.0, 0.25), 0.45)
    for kind, f0 in (("run", 2400.0), ("walk", 1700.0)):          # 当たった雪の音（小さく）
        lay = layer(kind)
        rng = np.random.default_rng(3 if kind == "run" else 4)
        tt0 = T_S0 + S_GO
        while tt0 < T_S0 + S_GO + RACE_RUN + RACE_WALK:
            n = lay.count(tau_main(tt0 + 0.06)) - lay.count(tau_main(tt0))
            if n > 0:
                mx.add(tt0, tick(float(rng.uniform(f0, f0 * 1.5)), 0.03), 0.02 + 0.05 * min(1.0, n / 400))
            tt0 += 0.06
    mx.add(T_REV, bell(523.3, 1.4), 0.5)
    mx.add(T_REV + 0.3, bell(784.0, 1.4), 0.45)
    mx.add(CARDS["a1"][1] + 0.1, bell(698.5, 0.8), 0.3)
    mx.add(T_N0 - 0.5, riser(0.8), 0.4)
    beat(mx, T_D0, T_D1, bpm=124, vol=0.5, accel=True)
    rng = np.random.default_rng(5)
    for b in range(int(D_DUR * 8)):
        mx.add(T_D0 + b / 8, tick(float(rng.uniform(1700, 3300)), 0.03), 0.05 + 0.04 * (b / (D_DUR * 8)))
    mx.add(T_D1, thump(), 0.5)
    mx.add(CARDS["n2"][1] + 0.1, bell(880.0, 1.0), 0.35)
    mx.add(T_RS + 0.5, bell(698.5, 0.8), 0.35)
    mx.add(T_RS + 0.5 + 1.0, blip(523.3, 0.2), 0.3)
    mx.add(T_RS + 1.5, blip(784.0, 0.2), 0.3)
    mx.add(T_TW, riser(0.6), 0.35)
    mx.add(T_TW + 0.5, thump(), 0.4)
    mx.add(T_TW + 1.8, thump(), 0.4)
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
    d = data()
    mj = d["mj"]
    sh = shown()
    th = mj["theory"]
    ck = []
    ck += model_checks(mj)

    def ok(name, cond):
        ck.append((name, float(bool(cond)), 1.0, 0.0))

    ok("json: 種・人数・速さの範囲が決めた値（1204・1万・1〜7m/s）", mj["seed"] == 1204 and mj["runs"] == 10000 and mj["v_range"] == [1.0, 7.0])
    ok("json: 最初の20人を計算し直して当たった個数が一致（json が今の計算と同じ）",
       all(person(float(d["vp"][k]), SEED * 1000003 + k) == int(d["hp"][k]) for k in range(20)))
    ok("雪の置き方: 秒速1.0m・水1mm/h・雪片0.8mg → 約347個/m³", abs(SNOW[1] - 347.2) < 0.5 and U_SNOW == 1.0)
    ok("雨の置き方: 秒速6.49m・10mm/h・直径2mm → 約102個/m³（雨の回と同じ）", abs(RAIN[1] - 101.9) < 1.0 and U_RAIN == 6.49)
    # 答え
    key = answer_by_rule(th["cut"])
    ok("規則の答え = 1割減る（A）", key == "A" and dict((o[0], o[1]) for o in OPTIONS)[key] == "1割減る")
    ok("理論値の減り 6.8%（10%・30%・50% のうち 10% にいちばん近い）", abs(th["cut"] - 0.068) < 0.002)
    ok("1万人の曲線の減り（1.4→5m/s）でも同じ選択肢（A）", answer_by_rule(sh["cut_curve"]) == "A")
    ok("見本の2人の減りでも同じ選択肢（A）", answer_by_rule(sh["cut"]) == "A")
    ok("別の1万人（種99）の曲線でも同じ選択肢（A）", answer_by_rule(1 - mj["curve_b"]["run"] / mj["curve_b"]["walk"]) == "A")
    ok("画面の正解の記号が、規則の答えの位置と同じ", [o[0] for o in OPTIONS].index(key) == INTRO.correct)
    ok("正解の記号が A（1番目）", INTRO.correct == 0 and "ABC"[INTRO.correct] == "A")
    ok("記号の並び: 1割・3割・半分（小さい順・数の3段階は崩さない）", LABELS == ["1割減る", "3割減る", "半分に減る"] and [o[2] for o in OPTIONS] == sorted(o[2] for o in OPTIONS))
    ok("答えの札は 中立（正解は『1割減る』。）", CARD_TEXT["ans"] == "正解は『1割減る』。")
    for fr, k_ in ((0.07, "A"), (0.19, "A"), (0.21, "B"), (0.29, "B"), (0.41, "C"), (0.6, "C")):
        ok(f"規則の道具: 減り {fr} → {k_}", answer_by_rule(fr) == k_)
    # 資料の幅
    for u in U_SWEEP:
        row = mj["sweep"][str(u)]
        ok(f"雪片の落ちる速さ {u}m/s でも 理論値は A（減り {row['cut'] * 100:.1f}%）", answer_by_rule(row["cut"]) == "A")
        ok(f"雪片の落ちる速さ {u}m/s でも 速い数え方（24人）の減りは A", answer_by_rule(1 - row["fast"][1]["mean"] / row["fast"][0]["mean"]) == "A")
        ok(f"雪片の落ちる速さ {u}m/s でも 全力（7m/s）の減りは A", answer_by_rule(row["top_cut"]) == "A")
    ok("走る速さを変えても A（3m/s・7m/s）", all(answer_by_rule(cut_of(SNOW, V_WALK, v)) == "A" for v in (3.0, 7.0)))
    ok("落ちる速さ 6.49m/s にすると 29% 減（雨の回の 約3割 と一致）",
       abs(cut_of(snow_at(U_RAIN)) - 0.292) < 0.004 and tenths(cut_of(snow_at(U_RAIN))) == 3 and abs(cut_of(RAIN) - cut_of(snow_at(U_RAIN))) < 1e-9)
    ok("雨でも速い数え方（24人）の減りが 理論値の 29% 前後（±3ポイント）",
       abs((1 - mj["sweep"]["rain"]["fast"][1]["mean"] / mj["sweep"]["rain"]["fast"][0]["mean"]) - 0.292) < 0.03)
    # 見本
    rc_w = person(V_WALK, pair_seed(0, "walk"), SNOW)
    rc_r = person(V_RUN, pair_seed(0, "run"), SNOW)
    ok("見本: 同じ乱数で数え直して個数が一致（歩く人・走る人）", rc_w == sh["nw"] == mj["sample"]["walk"]["n"] and rc_r == sh["nr"] == mj["sample"]["run"]["n"])
    ok("見本: 上から＋前から＝合計（2人とも）", sh["walk_top"] + sh["walk_front"] == sh["nw"] and sh["run_top"] + sh["run_front"] == sh["nr"])
    ok("見本: 当たった点の数（画面の頭上の数）が 個数と同じ", layer("walk").count(1e9) == sh["nw"] and layer("run").count(1e9) == sh["nr"])
    ok("見本 = 2人1万組（種1204）の1組目そのもの（種は選んでいない）", mj["sample"]["walk"]["seed"] == pair_seed(0, "walk") and mj["sample"]["run"]["seed"] == pair_seed(0, "run")
       and [sh["nw"], sh["nr"]] == mj["pairs"]["first"])
    ok("見本: 理論値から標準偏差の4倍以内（運のずれ）", abs(sh["nw"] - th["walk"]) < 4 * math.sqrt(th["walk"]) and abs(sh["nr"] - th["run"]) < 4 * math.sqrt(th["run"]))
    ok("2人1万組: 減りの中央値が理論値 6.8% に近い（±0.3ポイント）", abs(mj["pairs"]["cut_median"] - th["cut"]) < 0.003)
    ok("2人1万組: 走った人のほうが多く当たった回数（json に記録）", mj["pairs"]["run_more"] >= 0)
    ok("見本: 画面の「%減」が 見本の実数の四捨五入で、1万組の範囲内（運でぶれる）", sh["pct"] == pct(1 - sh["nr"] / sh["nw"]) and mj["pairs"]["cut_min"] <= sh["cut"] <= mj["pairs"]["cut_max"] and sh["tenths"] == 1)
    ok("見本: 「前から」は速さによらず同じ（標準偏差の4倍以内）", abs(sh["walk_front"] - sh["run_front"]) < 4 * math.sqrt(2 * front_part()))
    ok("見本: 歩く人の「前から」が理論値に近い（標準偏差の4倍以内）", abs(sh["walk_front"] - front_part()) < 4 * math.sqrt(front_part()))
    ok("理由札「全体の1割だけ」= 歩く人の上からの割合（見本・理論値とも）の四捨五入",
       tenths(sh["walk_top"] / sh["nw"]) == 1 == tenths(th["walk_top_share"]) and "1割" in CARD_TEXT["rs1"])
    ok("理由札「残りの9割は前から」= 前からの割合の四捨五入（見本・理論値とも）",
       tenths(sh["walk_front"] / sh["nw"]) == 9 == tenths(1 - th["walk_top_share"]) and "9割" in CARD_TEXT["rs2"])
    ok("数え上げ札「時速18kmで走ると7%減／全力で走っても8%減」= 1万人の曲線（1.4→5・1.4→7m/s）・理論値とも",
       sh["pct_curve"] == 7 == pct(th["cut"]) and sh["pct_top"] == 8 == pct(th["top_cut"]) and "7%減" in CARD_TEXT["n2"] and "8%減" in CARD_TEXT["n2"])
    ok("答えの札「この2人はN%減。いちばん近いのは1割。」= 見本の実数・規則の答え",
       CARD_TEXT["a1"] == f"この2人は{pct(1 - sh['nr'] / sh['nw'])}%減。\nいちばん近いのは1割。")
    ok("理由の棒の割合: 走る人 上から3%・前から97%（見本の実数）", pct(sh["run_top"] / sh["nr"]) == 3 and pct(sh["run_front"] / sh["nr"]) == 97)
    ok("札の並びは道の順（上＝走る人・下＝歩く人）", CARD_TEXT["r1"].startswith("走る人") and CARD_TEXT["s2"].startswith("走る人") and CARD_TEXT["s1"] == "たとえば、この2人で数える。")
    ok("ひねり札「3割減る」= 29%（四捨五入で3割）", "3割減る" in CARD_TEXT["tw"] and pct(cut_of(snow_at(U_RAIN))) == 29 and tenths(cut_of(snow_at(U_RAIN))) == 3)
    ok("札の数字が結果と同じ（歩く人・走る人の個数）", fmt_n(sh["nw"]) in CARD_TEXT["s2"] and fmt_n(sh["nr"]) in CARD_TEXT["s2"])
    ok("1万人の点を打つ前の速さの範囲 1〜7m/s・点の数 1万", len(d["vp"]) == 10000 and abs(d["vp"].min() - 1) < 0.01 and abs(d["vp"].max() - 7) < 0.01)
    # 答えの前に出さないもの
    pre = [CARD_TEXT[k_] for k_ in CARD_ORDER[:CARD_ORDER.index("ans")]] + BIG_Q + ["走る人と歩く人", "1万人で", "確かめる →"]
    bad = [s_ for s_ in pre if any(w_ in s_ for w_ in ("秒速", "ゆっくり", "雨", "3割", "9割", "1割", "7%", "8%", "上から", "前から", "ほぼ同じ", "ほとんど"))]
    ok("答えの前の札・問いに、落ちる速さ・雨・割合・上から前からが出ない", not bad)
    ok("落ちる速さ・雨との比べは 答えの後の場面だけ（ひねり）", T_TW > T_REV and "雨" in CARD_TEXT["tw"] and "秒速" not in "".join(CARD_TEXT.values()))
    ok("色分け（青・橙）の見本は 見本の場面から（冒頭〜ルール③にない）", T_S0 > T_R3 and S_GO > 0)
    ok("見本の札は人数・個数を並べるだけ（優劣を言わない）", not any(w_ in CARD_TEXT["s1"] + CARD_TEXT["s2"] for w_ in ("減", "少な", "多い", "同じ")))
    ok("見本の札の終わり <= 答えの始まり（次の場面に残さない）", CARDS["s2"][2] <= T_REV + 1e-9 and CARDS["s1"][2] <= T_REV)
    ok("「計算での見立て」を画面に出す", SNOW_NOTE == "計算での見立て")
    ok("札に「真ん中」「平均」を使わない", not any(w_ in s_ for s_ in CARD_TEXT.values() for w_ in ("真ん中", "平均")))
    ok("ルール札は25字まで（1〜3枚目）", all(len(CARD_TEXT[k_].replace("\n", "")) <= 25 for k_ in ("r1", "r2", "r3")))
    ok("締めの札は 答えを言わない問いかけ", CARD_TEXT["q"].replace("\n", "") == "雪の日、あなたは走りますか？ 歩きますか？")
    # 絵
    ok("人の部品が小さすぎない（道の場面 250px・帯 308px の8割）", H_F >= 250 and H_F / (LANE["run"][1] - LANE["run"][0]) >= 0.8)
    ok("歩く人と走る人は同じ縮尺（部品の高さが同じ）", fig("walk", H_F).h == fig("run", H_F).h == int(H_F))
    ok("日付欄 12.04", note.DATE == "12.04")
    s2 = min(big_size(840.0), 108.0)
    ok("問い2行: 文字は24px以上・2行は同じ大きさ", s2 >= 24)
    ok("問い2行: いちばん長い行が 840px 以内", max(core.text_width(l, s2) for l in BIG_Q) <= 840.5)
    ok("問い2行: 横幅いっぱい近く（いちばん長い行 700px 以上）", max(core.text_width(l, s2) for l in BIG_Q) >= 700)
    ok("問い2行: 1行目の上端が iPhone で隠れる y=370 より下", 540 - s2 / 2 >= 370)
    ok("問いの文: 「雪の中、傘なしで100m。／走ると、雪はどれだけ減る？」", BIG_Q == ["雪の中、傘なしで100m。", "走ると、雪はどれだけ減る？"])
    for s_, ta, tb in cards():
        n_ = len(s_.replace("\n", ""))
        nd = max(0.12 * n_ + 1.0, 0.5 + max(len(x) for x in s_.split("\n")) / 6.0)
        ck.append((f"札「{s_.replace(chr(10), '')}」が読み切れる（{tb - ta:.2f}秒 / 要る {nd:.2f}秒）", float(tb - ta >= nd - 1e-9), 1.0, 0.0))
    for nm, a_, b_ in SCENES:
        ok(f"場面「{nm}」が 3秒以上（{b_ - a_:.1f}秒）", b_ - a_ >= 3.0)
    ordered = sorted(CARDS.values(), key=lambda c: c[1])
    ok("札どうしが重ならない（同じ場所に2枚出ない）", all(ordered[i][2] <= ordered[i + 1][1] + 1e-9 for i in range(len(ordered) - 1)))
    ok("台本の順: 札の出る順が 台本どおり", [k_ for k_, _ in sorted(CARDS.items(), key=lambda kv: kv[1][1])] == CARD_ORDER)
    ok("見本の走り: 走る人は動画の2.4秒でゴール・歩く人はそのあと2.0秒で（途中で切らない）",
       abs(tau_main(T_S0 + S_GO + RACE_RUN) - TW_RUN) < 1e-9 and abs(tau_main(T_S0 + S_GO + RACE_RUN + RACE_WALK) - TW_WALK) < 1e-9 and CARDS["s2"][1] >= T_S0 + S_GO + RACE_RUN + RACE_WALK)
    ok("長さ 45〜58秒", 45.0 <= DURATION <= 58.0)
    ok("登録の札: 最後の3秒だけ（締めの場面の中）・声なし", DURATION - 3.0 >= T_Q)
    ok("登録の札は 人（締めの絵）に重ならない", BTN_Y - 38 > CLOSE_GY)
    ok("登録の札は 締めの問いの札（y 1320〜）に重ならない", 620 + BTN_Y + 38 < 1320)
    ok("締めの問いの札は 登録の札の出る間も出ている", CARDS["q"][2] >= DURATION - 0.2)
    cf = change_fraction(0.0, 1.0)
    ok(f"冒頭 0〜1秒で 画面の15%以上が動く（{cf:.1%}）", cf >= 0.15)
    check_answers(ck)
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
    sh = shown()
    th = data()["mj"]["theory"]
    print(f"長さ {DURATION:.1f}秒  ルール {T_R1:.1f}/{T_R2:.1f}/{T_R3:.1f}  見本 {T_S0:.1f}  答え {T_REV:.1f}  1万人 {T_N0:.1f}  理由 {T_RS:.1f}  ひねり {T_TW:.1f}  締め {T_Q:.1f}")
    print("  場面の長さ: " + "  ".join(f"{nm} {b - a:.1f}秒" for nm, a, b in SCENES))
    print(f"  理論値 歩く人 {th['walk']:.0f}個・走る人 {th['run']:.0f}個・減り {th['cut'] * 100:.2f}%（全力 {th['top_cut'] * 100:.2f}%）")
    print(f"  見本: 歩く人 {sh['nw']:,}個（上 {sh['walk_top']:,}・前 {sh['walk_front']:,}）／走る人 {sh['nr']:,}個（上 {sh['run_top']:,}・前 {sh['run_front']:,}）／減り {sh['cut'] * 100:.2f}%")
    print(f"  1万人の曲線: 1.4→5m/s {sh['cut_curve'] * 100:.2f}%減・1.4→7m/s {sh['cut_top'] * 100:.2f}%減")
    print("  選択肢:", " / ".join(f"{'ABC'[i]}:{v}" for i, v in enumerate(LABELS)), "正解:", "ABC"[INTRO.correct])
    for k_, (s_, a_, b_) in CARDS.items():
        print(f"  札 {k_} {a_:.1f}-{b_:.1f}: {s_.replace(chr(10), ' / ')}")


def stills_all():
    from PIL import Image
    ts = [0.0, 0.4, 1.0, 2.2,
          T_R1 + 1.0, T_R2 + 1.0, T_R2 + 2.8, T_R3 + 1.2,
          T_S0 + 0.4, T_S0 + S_GO + 1.4, T_S0 + S_GO + RACE_RUN + 0.6, T_S0 + S_GO + RACE_RUN + RACE_WALK + 0.8,
          T_REV + 0.6, CARDS["a1"][1] + 1.0, T_D0 + 1.5, T_D1 + 0.8,
          CARDS["n2"][1] + 1.2, T_RS + 1.2, T_RS + 3.8, T_TW + 1.2, T_TW + 3.4, T_Q + 0.6, DURATION - 1.0, DURATION - 0.2]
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

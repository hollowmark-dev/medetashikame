"""ナポレオンのロシア遠征ロング（napoleon-long）の粗い試算（2026-11-16・事実確認のあとで作り直し）。

ミナールの図（1869）に「手書きで書かれた数」だけを使う（HistData の CSV の 32万・30万… は帯の幅から読んだ値なので使わない）。
あなた＝モスクワへまっすぐ向かった本隊 34万人（図の 400,000 から、ポロツクへ分かれた 60,000 を引いた数）の1人。
帰り道のボブルで、ポロツクから戻った隊（30,000）と合流して 50,000。合流のあとは、合わさった隊と同じ割合で減るとする。
スモルゴニの 12,000→14,000（増える所）は飛ばし、12,000→8,000 とする（よそから加わった兵は数えない）。
地点の日付は事実確認ずみの通説の日付（research/napoleon/DATA.md）。地点のあいだでは、いなくなる日を一様にくじで引く。

使い方: python -X utf8 sims/napoleon_rough.py
"""
import datetime as dt

import numpy as np

SEED = 20261116
N = 10_000
D = dt.date

# (日付, その地点の本隊の数［合流後は合わさった隊の数］, 地点)。合流は MERGE で割合を切り替える
STEPS = [
    (D(1812, 6, 28), 340_000, "ヴィルナ（ここで6万がポロツクへ）"),
    (D(1812, 7, 28), 175_000, "ヴィテプスク"),
    (D(1812, 8, 16), 145_000, "スモレンスクの手前"),
    (D(1812, 9, 1), 127_100, "ギジャツク"),
    (D(1812, 9, 9), 100_000, "モジャイスク（ボロジノの戦いのあと）"),
    (D(1812, 9, 14), 100_000, "モスクワ"),
    (D(1812, 10, 19), 100_000, "モスクワを出る"),
    (D(1812, 10, 24), 96_000, "マロヤロスラヴェツのあたり"),
    (D(1812, 10, 28), 87_000, "モジャイスクのあたり"),
    (D(1812, 11, 3), 55_000, "ヴャジマ"),
    (D(1812, 11, 6), 37_000, "ドロゴブージ"),
    (D(1812, 11, 9), 24_000, "スモレンスク"),
    (D(1812, 11, 19), 20_000, "オルシャ"),
    (D(1812, 11, 23), "MERGE", "ボブル（ポロツクの隊と合流 20,000＋30,000）"),
    (D(1812, 11, 29), 28_000, "ベレジナ川を渡ったあと（50,000→28,000）"),
    (D(1812, 12, 3), 12_000, "モロデチノ"),
    (D(1812, 12, 9), 8_000, "ヴィルナ"),
    (D(1812, 12, 13), 4_000, "コヴノ（国境の川）"),
]
START = D(1812, 6, 24)       # ニーメン川を渡った日（コヴノ。ヴィルナまでは図の数が減っていない）
MOSCOW = D(1812, 9, 14)
SNOW = D(1812, 11, 6)        # 雪の日（historynet）【要確認・声に使うなら】
FROST_FIG = D(1812, 11, 9)   # ミナールの図で −9°R と書かれた日


def segments():
    segs, prev_d, prev_n = [], START, 340_000
    for d, n, name in STEPS:
        if n == "MERGE":
            segs.append((prev_d, d, 1.0, name))
            prev_d, prev_n = d, 50_000
            continue
        segs.append((prev_d, d, min(1.0, n / prev_n), name))
        prev_d, prev_n = d, n
    return segs


def main():
    segs = segments()
    rng = np.random.default_rng(SEED)
    gone, where = [], []
    for _ in range(N):
        out = None
        for d0, d1, keep, name in segs:
            if rng.random() > keep:
                out = d0 + dt.timedelta(days=int(rng.integers(0, (d1 - d0).days + 1)))
                where.append(name)
                break
        gone.append(out)
    lost = sorted(g for g in gone if g)
    back = N - len(lost)
    moscow = sum(1 for g in gone if g is None or g > MOSCOW)
    left = sum(1 for g in gone if g is None or g >= D(1812, 10, 19))
    print(f"本隊1万人: モスクワに着いた {moscow}人 / 帰れた {back}人（{back/N:.2%}）")
    print(f"モスクワを出た {left}人のうち帰れた {back}人（{back/left:.1%}・{left/back:.0f}人に1人）" if back else "帰れた 0人")
    print("いなくなった順の真ん中（5,000番目）:", lost[N // 2 - 1], " 最悪:", lost[0])
    print(f"いなくなった人のうち モスクワまで {sum(g <= MOSCOW for g in lost)/len(lost):.0%}"
          f" / 11月6日（雪）以後 {sum(g >= SNOW for g in lost)/len(lost):.0%}"
          f" / 11月9日（図の−9°）以後 {sum(g >= FROST_FIG for g in lost)/len(lost):.0%}")
    for name, a, b in (("行き 6/24〜9/14", START, MOSCOW), ("帰り 10/19〜12/13", D(1812, 10, 19), D(1812, 12, 13))):
        n0 = sum(1 for g in gone if g is None or g >= a)
        n1 = sum(1 for g in gone if g is None or g > b)
        days = (b - a).days
        h = 1 - (n1 / n0) ** (1 / days)
        print(f"{name}: {n0}人→{n1}人、1日あたり（その日にいた人のうち）{h:.2%}")
    by_month = {}
    for g in lost:
        by_month[g.month] = by_month.get(g.month, 0) + 1
    print("月ごとにいなくなった人:", dict(sorted(by_month.items())))
    print("いちばん多くいなくなった区間:", max(set(where), key=where.count))


if __name__ == "__main__":
    main()

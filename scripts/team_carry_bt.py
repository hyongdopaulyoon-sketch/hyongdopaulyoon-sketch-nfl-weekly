# -*- coding: utf-8 -*-
"""team_carry_bt.py — 2026-12-28 Paul 「각 팀별 성적도 중요한데 한번 점검하고 개선」 → 「둘 다 이대로 진행해」(NBA 장부 #76 과 같은 정의): 시장 승자로 고른 성적이 기대보다 좋았던/나빴던 팀은 다음 경기도 그런가.
정의·문턱 = scripts/pending_rules.md 2026-12-28 사전 등록 줄(실행 전 670f3c0). 정규시즌 · 마감 ML 무비그 · 무승부·50:50 제외.
쓰기:  python scripts/team_carry_bt.py"""
import csv, itertools, math, os, sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MIN_N, BAND = 8, 0.10


def _imp(ml):
    ml = float(ml)
    return -ml / (-ml + 100) if ml < 0 else 100 / (ml + 100)


def load(years):
    out = []
    for g in csv.DictReader(open(os.path.join(ROOT, "data", "cache", "games.csv"), encoding="utf-8-sig")):
        if g["game_type"] != "REG" or int(g["season"]) not in years or "" in (g["home_moneyline"], g["away_moneyline"], g["result"]) or "NA" in (g["home_moneyline"], g["away_moneyline"], g["result"]):
            continue
        a, h = _imp(g["away_moneyline"]), _imp(g["home_moneyline"]); ph = h / (a + h); m = float(g["result"])
        if m == 0 or abs(ph - 0.5) < 1e-9:
            continue
        home = ph > 0.5
        out.append({"season": int(g["season"]), "t": int(g["week"]), "pick": g["home_team"] if home else g["away_team"], "opp": g["away_team"] if home else g["home_team"], "p": ph if home else 1 - ph, "won": int((m > 0) == home)})
    return out


def main():
    print("NFL 팀별 이어짐"); report(load(range(2018, 2026)), 6, [("2026 시즌", load([2026]))])


def label(hist, min_n=MIN_N, band=BAND):
    """그 날짜 전 기록 [(맞힘 0/1, 시장 기대)] → +1(기대보다 좋음) · −1(나쁨) · 0(8개 미만이거나 ±10%p 안)."""
    if len(hist) < min_n:
        return 0
    d = sum(w - p for w, p in hist) / len(hist)
    return 1 if d > band + 1e-9 else -1 if d < -band - 1e-9 else 0


def carry(rows, key="pick", judge=label):
    """rows = [{season, t(시간 순서 값), pick, opp, p(고른 팀의 시장 기대), won}] → 표시가 붙은 픽 [(시즌, 부호, 맞힘, 기대)]. 같은 날짜·같은 주 경기는 서로의 기록에 넣지 않는다."""
    out, hist = [], defaultdict(list)
    for (_s, _t), g in itertools.groupby(sorted(rows, key=lambda r: (r["season"], r["t"])), key=lambda r: (r["season"], r["t"])):
        g = list(g)
        for r in g:
            s = judge(hist[(r["season"], r[key])])
            if s:
                out.append((r["season"], s, r["won"], r["p"]))
        for r in g:
            hist[(r["season"], r[key])].append((r["won"], r["p"]))
    return out


def summ(obs):
    """→ n · 평균(부호 × (결과 − 기대)) · z(시장 확률 이항 분산) · 시즌별 평균."""
    n = len(obs)
    if not n:
        return {"n": 0, "mean": 0.0, "z": 0.0, "by": {}}
    v = sum(p * (1 - p) for _, _, _, p in obs); tot = sum(s * (w - p) for _, s, w, p in obs)
    by = defaultdict(list)
    for y, s, w, p in obs:
        by[y].append(s * (w - p))
    return {"n": n, "mean": tot / n, "z": tot / math.sqrt(v) if v else 0.0, "by": {y: (len(x), sum(x) / len(x)) for y, x in sorted(by.items())}}


def line(name, obs):
    r = summ(obs); w = sum(o[2] for o in obs); e = sum(o[3] for o in obs)
    return f"{name}: n {r['n']} · 실제 {w}-{r['n'] - w}(기대 {e:.1f}승) · 같은 방향 {100 * r['mean']:+.1f}%p · z {r['z']:+.2f}"


def report(rows, need, refs=()):
    ob = carry(rows); r = summ(ob); pos = sum(1 for _, m in r["by"].values() if m > 0)
    print(f"픽 {len(rows)} · 시즌별 " + " · ".join(f"{y} {sum(x['season'] == y for x in rows)}" for y in sorted({x['season'] for x in rows})))
    print("[판정] " + line("표시 붙은 다음 픽", ob)); print("  시즌별 " + " · ".join(f"{y}: {100 * m:+.1f}%p(n {n})" for y, (n, m) in r["by"].items()) + f" → + 시즌 {pos}/{len(r['by'])}(필요 {need})")
    ok = r["n"] >= 100 and r["mean"] >= 0.03 and r["z"] >= 2 and pos >= need
    print("  조건: n 100+ " + ("O" if r["n"] >= 100 else "X") + " · +3%p+ " + ("O" if r["mean"] >= 0.03 else "X") + " · z 2+ " + ("O" if r["z"] >= 2 else "X") + f" · 시즌 {need}+ " + ("O" if pos >= need else "X") + " → " + ("통과(상정)" if ok else "통과 못 함"))
    print("[참고 — 판정 아님]")
    for s, nm in ((1, "기대보다 좋았던 팀을 또 고름"), (-1, "기대보다 나빴던 팀을 또 고름")):
        o = [(y, 1, w, p) for y, x, w, p in ob if x == s]; q = summ(o)
        print(f"  {nm}: n {q['n']} · {sum(x[2] for x in o)}-{q['n'] - sum(x[2] for x in o)} · 시장 기대 대비 {100 * q['mean']:+.1f}%p · z {q['z']:+.2f}")
    print("  " + line("상대를 고른 기록으로", carry(rows, "opp")))
    print("  " + line("문턱 12개", carry(rows, judge=lambda h: label(h, 12))))
    for lo, hi, nm in ((0.6, 9, "적중률 60%+ 팀을 또 고름(MLB 식)"), (-1, 0.5, "적중률 50% 미만 팀을 또 고름(MLB 식 — 별을 깎던 쪽)")):
        o = carry(rows, judge=lambda h: 1 if len(h) >= MIN_N and lo <= sum(w for w, _ in h) / len(h) < hi else 0); q = summ(o); w = sum(x[2] for x in o)
        print(f"  {nm}: n {q['n']} · {w}-{q['n'] - w} · 시장 기대 대비 {100 * q['mean']:+.1f}%p · z {q['z']:+.2f}")
    for nm, rr in refs:
        print("  " + line(nm, carry(rr)))
    return ok


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    main()

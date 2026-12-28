# -*- coding: utf-8 -*-
"""line_move_lab.py — NFL 개장 라인이 갈 방향 예측(2026-12-27 Paul 「이대로 진행해」 · 사전 등록 = pending_rules a6f6a11 · NBA 장부 #75 와 같은 틀).

    python scripts/line_move_lab.py     → data/line_move_lab_2026-12-27.md
재료는 모두 두 주 앞까지의 경기 · 결장 소식 없음 · 값만(예측 확률·★·ML 판단 무변경).
"""
import csv, glob, io, json, math, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np
import nfl_pull as N

KS, KF, KM, HOME, RIDGE, MAX_MOVE, TOPQ = 0.06, 0.15, 0.20, 1.8, 10.0, 7.0, 0.50
N_MIN, HIT_MIN = 200, 0.53
FEATS = ("느린 평점 − 개장", "빠른 평점 − 개장", "마감 라인 평점 − 개장", "개장 라인", "개장 ML 어긋남", "개장 총점", "휴식일 차", "홈 직전 오차", "원정 직전 오차")
nv = lambda t: N.ESPN2NV.get(t, t)


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def imp(x):
    x = num(x)
    return None if not x else (-x / (-x + 100) if x < 0 else 100 / (x + 100))


def get(d, *path):
    for k in path:
        d = (d or {}).get(k)
    return d


def opens():
    """{(시즌, 주, 원정, 홈): (개장, 마감, 개장 ML 원정, 개장 ML 홈, 개장 총점)} — 지난 시즌 = ESPN 캐시 · 올해 = 주간 폴더 closing.csv."""
    out = {}
    for r in csv.DictReader(io.open(os.path.join(N.CACHE, "odds_openclose.csv"), encoding="utf-8-sig")):
        out[(int(r["season"]), int(r["week"]), nv(r["away"]), nv(r["home"]))] = (num(r["open_spread_home"]), num(r["close_spread_home"]), r["open_ml_away"], r["open_ml_home"], num(r["open_total"]))
    for p in glob.glob(os.path.join(os.path.dirname(HERE), "data", f"{N.SEASON}-w*", "closing.csv")):
        w = int(re.search(r"-w(\d+)", p).group(1))
        gp = os.path.join(os.path.dirname(p), "games.csv")
        wk = {r["espn_id"]: r for r in csv.DictReader(io.open(gp, encoding="utf-8-sig"))} if os.path.exists(gp) else {}
        for r in csv.DictReader(io.open(p, encoding="utf-8-sig")):
            a, h = r["game"].split("@"); g = r if num(r.get("open_spread_home")) is not None else wk.get(r["espn_id"], {})      # 옛 closing.csv 엔 개장 열이 없다 → 그 주 games.csv
            out[(N.SEASON, w, nv(a), nv(h))] = (num(g.get("open_spread_home")), num(r["spread_home"]), g.get("open_ml_away"), g.get("open_ml_home"), num(g.get("open_total")))
    for p in glob.glob(os.path.join(os.path.dirname(HERE), "data", f"{N.SEASON}-w*", "summary_*.json")):      # 4주차~ 개장·마감 = 채점 때 받은 ESPN 경기 요약
        j = json.load(io.open(p, encoding="utf-8")); T = {c["homeAway"]: nv(c["team"]["abbreviation"]) for c in j["header"]["competitions"][0]["competitors"]}
        pc = next((x for x in j.get("pickcenter") or [] if (x.get("pointSpread") or {}).get("home")), None); k = (N.SEASON, int(re.search(r"-w(\d+)", p).group(1)), T["away"], T["home"])
        if pc and (out.get(k) or (None,))[0] is None:
            g = lambda *q: get(pc, *q)
            out[k] = (num(g("pointSpread", "home", "open", "line")), num(g("pointSpread", "home", "close", "line")), g("moneyline", "away", "open", "odds"), g("moneyline", "home", "open", "odds"), num(str(g("total", "over", "open", "line") or "").lstrip("ou")))
    return {k: v for k, v in out.items() if v[0] is not None and v[1] is not None}


def build():
    O = opens(); S, F, M, last = {}, {}, {}, {}; season = None; q = 0; rows = []
    G = [r for r in csv.DictReader(io.open(os.path.join(N.CACHE, "games.csv"), encoding="utf-8")) if int(r["season"]) >= 2022 and r["game_type"] == "REG" and r["home_score"]]
    G.sort(key=lambda r: (int(r["season"]), int(r["week"])))

    def absorb(g):
        a, h = g["away_team"], g["home_team"]; m = float(g["home_score"]) - float(g["away_score"]); hv = 0 if g["location"] == "Neutral" else HOME
        for R, k in ((S, KS), (F, KF)):
            e = m - (R.get(h, 0) - R.get(a, 0) + hv); R[h] = R.get(h, 0) + k * e; R[a] = R.get(a, 0) - k * e
        c = num(g["spread_line"])                 # nflverse 부호: + 면 홈이 그만큼 이길 것으로 본 값
        if c is not None:
            e = c - (M.get(h, 0) - M.get(a, 0) + hv); M[h] = M.get(h, 0) + KM * e; M[a] = M.get(a, 0) - KM * e; last[h] = m - c; last[a] = c - m
    for r in G:
        y, w = int(r["season"]), int(r["week"])
        while q < len(G) and (int(G[q]["season"]) < y or int(G[q]["week"]) <= w - 2):
            if season is not None and int(G[q]["season"]) != season:
                for R in (S, F, M):
                    for t in R:
                        R[t] *= 0.67
                last.clear()
            season = int(G[q]["season"]); absorb(G[q]); q += 1
        a, h = r["away_team"], r["home_team"]; x0 = O.get((y, w, a, h))
        if not x0 or abs(x0[1] - x0[0]) > MAX_MOVE:
            continue
        o, c, mla, mlh, tot = x0; hv = 0 if r["location"] == "Neutral" else HOME; pa, ph = imp(mla), imp(mlh)
        mis = (math.log((ph / (pa + ph)) / (pa / (pa + ph))) / 0.15 + o) if pa and ph else 0.0      # 개장 ML 이 뜻하는 점수 차 − 개장 스프레드가 뜻하는 점수 차
        x = [S.get(h, 0) - S.get(a, 0) + hv + o, F.get(h, 0) - F.get(a, 0) + hv + o, M.get(h, 0) - M.get(a, 0) + hv + o, -o, mis, tot or 44.0,
             (num(r["home_rest"]) or 7) - (num(r["away_rest"]) or 7), last.get(h, 0), last.get(a, 0)]
        rows.append({"season": y, "date": r["gameday"], "game": f"{a}@{h}", "cup": False, "x": x, "o": o, "c": c, "mv": o - c, "m": float(r["home_score"]) - float(r["away_score"])})
    return rows


def fit(rows):
    X = np.array([r["x"] for r in rows]); y = np.array([r["mv"] for r in rows]); mu, sd = X.mean(0), X.std(0); sd[sd == 0] = 1
    Z = (X - mu) / sd; b = np.linalg.solve(Z.T @ Z + RIDGE * np.eye(Z.shape[1]), Z.T @ (y - y.mean()))
    return mu, sd, b, y.mean()


def pred(m, rows):
    mu, sd, b, y0 = m
    return (np.array([r["x"] for r in rows]) - mu) / sd @ b + y0


def run(rows, first_test, topq=TOPQ):
    out = []; coef = None
    for s in sorted({r["season"] for r in rows if r["season"] >= first_test}):
        tr = [r for r in rows if r["season"] < s and not r["cup"]]; te = [r for r in rows if r["season"] == s]
        m = fit(tr); cut = float(np.quantile(np.abs(pred(m, tr)), topq)); coef = m[2]
        for r, p in zip(te, pred(m, te)):
            out.append(dict(r, p=float(p), sel=abs(p) >= cut, cut=cut))
    return out, coef


def ats(r, line="o"):
    s = 1 if r["p"] > 0 else -1; d = s * (r["m"] + r[line])
    return "W" if d > 0 else "L" if d < 0 else "P"


HD = ["| 묶음 | 경기 | 개장 라인 승-패-무 | 적중률 | 방향 맞음(움직인 경기 중) | 평균 이동 이득(점) | 같은 쪽을 마감 라인에 잡으면 |", "|---|---|---|---|---|---|---|"]


def line(lab, rs):
    if not rs:
        return f"| {lab} | 0 | — | — | — | — | — |"
    c = [ats(r) for r in rs]; k = [ats(r, "c") for r in rs]; w, l = c.count("W"), c.count("L")
    mv = [r for r in rs if r["mv"]]; ok = sum((r["p"] > 0) == (r["mv"] > 0) for r in mv)
    return (f"| {lab} | {len(rs)} | {w}-{l}-{c.count('P')} | {w / max(1, w + l):.1%} | {ok / max(1, len(mv)):.1%} ({len(mv)}) | {np.mean([(1 if r['p'] > 0 else -1) * r['mv'] for r in rs]):+.2f} "
            f"| {k.count('W')}-{k.count('L')} {k.count('W') / max(1, k.count('W') + k.count('L')):.1%} |")


def verdict(sel, need_seasons):
    c = [ats(r) for r in sel]; w, l = c.count("W"), c.count("L"); by = {}
    for r in sel:
        by.setdefault(r["season"], []).append(ats(r))
    good = sum(v.count("W") > v.count("L") for v in by.values())
    ok = w + l >= N_MIN and w / max(1, w + l) >= HIT_MIN and good >= need_seasons
    return ok, f"**판정: {'통과' if ok else '통과 못 함'}** — 기준 = 표본 {N_MIN}+ · 개장 라인 적중 {HIT_MIN:.0%}+ · 시즌 {need_seasons}개+ 50% 초과 · 실제 = {w}-{l} {w / max(1, w + l):.1%} · 50% 초과 시즌 {good}/{len(by)}"


def report(rows, title, first_test, topq, need, feats=FEATS, by="시즌"):
    out, coef = run(rows, first_test, topq); reg = [r for r in out if not r["cup"]]; sel = [r for r in reg if r["sel"]]
    ok, v = verdict(sel, need)
    L = [f"# {title}", "", f"- 시험 경기 {len(out):,}(컵 {sum(r['cup'] for r in out)}) · 판정 묶음 = 예측 이동 크기가 학습 자료 상위 {1 - topq:.0%} 문턱을 넘는 경기", "- 결장 소식 없음 · 재료는 모두 개장 전에 끝난 경기에서 만든 값", "", v, ""] + HD
    L.append(line("판정 묶음 전체", sel))
    for s in sorted({r["season"] for r in sel}):
        L.append(line(f"{s} {by}", [r for r in sel if r["season"] == s]))
    L.append(line("참고: 나머지 경기", [r for r in reg if not r["sel"]])); L.append(line("참고: 전체 경기", reg))
    if any(r["cup"] for r in out):
        L.append(line("참고: 컵 경기 중 문턱 넘은 것", [r for r in out if r["cup"] and r["sel"]]))
    L += ["", "마지막 학습의 재료별 무게(표준화 · + 면 홈 쪽으로 이동): " + " · ".join(f"{f} {b:+.2f}" for f, b in zip(feats, coef)), ""]
    return "\n".join(L), ok


def save(p, md):
    with io.open(p + ".tmp", "w", encoding="utf-8", newline="") as fh:
        fh.write(md)
    os.replace(p + ".tmp", p)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    R = build(); print({y: sum(r["season"] == y for r in R) for y in (2024, 2025, 2026)})
    md, ok = report(R, "NFL 개장 라인이 갈 방향 예측(2026-12-27 · Paul 「이대로 진행해」 · 사전 등록 a6f6a11)", 2025, TOPQ, 2)
    save(os.path.join(os.path.dirname(HERE), "data", "line_move_lab_2026-12-27.md"), md); print(md)

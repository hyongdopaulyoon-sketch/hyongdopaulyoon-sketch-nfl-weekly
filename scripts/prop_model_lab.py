# -*- coding: utf-8 -*-
"""prop_model_lab.py — NFL 프롭 예상 기록 모델 대 Kalshi 가격(2026-12-27 Paul 「이대로 진행해」 · 사전 등록 = pending_rules a6f6a11 · NBA 장부 #74 와 같은 틀).

    python scripts/prop_model_lab.py     → data/prop_model_lab_2026-12-27.md
학습 2018~2025 · 시험 올해(Kalshi 정산 시장 · 12/24 검정과 같은 캐시·가격) — 시험 결과로 고르는 값 없음. 값만(예측 확률·★·판단 무변경).
"""
import csv, io, math, os, re, sys
from collections import defaultdict, deque
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import numpy as np
from scipy.stats import nbinom
import nfl_pull as N
import props_floor as P
import kalshi_props_lab as K
from kalshi_props_lab import HD, FEE, _row, summ

ITEMS = {k: P.ITEMS[k] for k in ("pass_att", "pass_cmp", "pass_yds", "rush_att", "rec")}; LAB = {k: v[0] for k, v in ITEMS.items()}
FIRST, GAP, N_MIN, EDGE_MIN, SHRINK = 2018, 0.05, 200, 0.03, 4
nv = lambda t: N.ESPN2NV.get(t, t)


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def build():
    """주 순서로 돌며 그 주 앞 기록만으로 재료를 만든다 → {item: [{season,week,pid,x,y}]}."""
    G = {}
    for r in csv.DictReader(io.open(os.path.join(N.CACHE, "games.csv"), encoding="utf-8")):
        if r["game_type"] == "REG" and int(r["season"]) >= FIRST - 1:
            for t, h in ((r["home_team"], 1), (r["away_team"], 0)):
                G[(int(r["season"]), int(r["week"]), nv(t))] = (h, (num(r["spread_line"]) or 0) * (1 if h else -1), num(r["total_line"]) or 44.0)
    hist = {k: defaultdict(lambda: deque(maxlen=12)) for k in ITEMS}; allow = {k: defaultdict(lambda: deque(maxlen=8)) for k in ITEMS}; lg = {k: deque(maxlen=512) for k in ITEMS}
    team = defaultdict(lambda: deque(maxlen=4)); rows = {k: [] for k in ITEMS}
    for y in range(FIRST - 1, N.SEASON + 1):
        W = defaultdict(list)
        for pid, L in P.load(y).items():
            for r in L:
                W[r["week"]].append(r)
        out = defaultdict(set); ip = os.path.join(N.CACHE if y == N.SEASON else os.path.join(N.CACHE, "hist"), f"injuries_{y}.csv")
        for r in csv.DictReader(io.open(ip, encoding="utf-8-sig")) if os.path.exists(ip) else ():
            if r["report_status"] in ("Out", "Doubtful"):
                out[(int(r["week"]), nv(r["team"]))].add(r["gsis_id"])
        for w in sorted(W):
            if y >= FIRST:
                for r in W[w]:
                    g = G.get((y, w, r["team"]))
                    if not g:
                        continue
                    home, sp, tot = g
                    for k, (_, col, role, _, poss) in ITEMS.items():
                        h = [q for q in hist[k][r["pid"]] if q[2] >= y - 1]
                        if r["pos"] not in poss or r[role] <= 0 or len(h) < 4:
                            continue
                        miss = 0.0
                        for pid in out.get((w, r["team"]), ()):
                            q = hist[k][pid]; n = sum(pid in t for t in team[r["team"]])
                            if pid != r["pid"] and q and n:
                                miss += n / len(team[r["team"]]) * sum(z[1] for z in q) / len(q)
                        L = sum(lg[k]) / len(lg[k]); al = allow[k][r["opp"]]; opp = math.log((sum(al) + SHRINK * L) / (len(al) + SHRINK) / L)
                        a4, a12 = [sum(z[0] for z in h[-n:]) / len(h[-n:]) for n in (4, 12)]; r4, r12 = [sum(z[1] for z in h[-n:]) / len(h[-n:]) for n in (4, 12)]
                        rows[k].append({"season": y, "week": w, "pid": r["pid"], "x": [math.log(a4 + .5), math.log(a12 + .5), math.log(r4 + .5), math.log(r12 + .5), opp, (tot + sp) / 2 / 10, sp / 10, miss / 10, float(home)], "y": r[col]})
            D = {k: defaultdict(float) for k in ITEMS}; who = defaultdict(set)
            for r in W[w]:
                who[r["team"]].add(r["pid"])
                for k, (_, col, role, _, _) in ITEMS.items():
                    D[k][r["opp"]] += r[col]
                    if r[role] > 0:
                        hist[k][r["pid"]].append((r[col], r[role], y))
            for t, s in who.items():
                team[t].append(s)
            for k in ITEMS:
                for t, v in D[k].items():
                    allow[k][t].append(v); lg[k].append(v)
    return rows


def poisson_fit(X, y, it=25, ridge=1.0):
    X = np.c_[np.ones(len(X)), X]; b = np.zeros(X.shape[1]); b[0] = math.log(y.mean() + 1e-9)
    for _ in range(it):
        mu = np.exp(np.clip(X @ b, -8, 8)); step = np.linalg.solve((X * mu[:, None]).T @ X + ridge * np.eye(len(b)), X.T @ (y - mu) - ridge * np.r_[0, b[1:]])
        b += step
        if np.abs(step).max() < 1e-7:
            break
    return b


def mean_of(b, X):
    return np.exp(np.clip(np.c_[np.ones(len(X)), X] @ b, -8, 8))


def tail(mu, a, line):
    """P(기록 ≥ line) — 음이항(퍼짐 a: 분산 = mu + a·mu²)."""
    r = 1 / a
    return nbinom.sf(np.asarray(line) - 1, r, r / (r + mu))


def logit(p):
    p = np.clip(p, 1e-5, 1 - 1e-5); return np.log(p / (1 - p))


def platt(p, y, it=50):
    Z = np.c_[np.ones(len(p)), logit(p)]; b = np.array([0.0, 1.0])
    for _ in range(it):
        q = 1 / (1 + np.exp(-Z @ b)); s = np.linalg.solve((Z * (q * (1 - q))[:, None]).T @ Z + 1e-6 * np.eye(2), Z.T @ (y - q)); b += s
        if np.abs(s).max() < 1e-9:
            break
    return b


def train(X, y):
    """한 항목 학습 → (계수, 퍼짐, 보정 계수)."""
    b = poisson_fit(X, y); mu = mean_of(b, X); a = max(1e-3, float((((y - mu) ** 2 - mu) * mu ** 2).sum() / (mu ** 4).sum()))
    ps, ys = [], []
    for f in (0.5, 0.75, 1.0, 1.25, 1.5):
        ln = np.maximum(1, np.round(mu * f)); ps.append(tail(mu, a, ln)); ys.append(y >= ln)
    return b, a, platt(np.concatenate(ps), np.concatenate(ys).astype(float))


def prob(m, X, line):
    b, a, c = m
    return 1 / (1 + np.exp(-(c[0] + c[1] * logit(tail(mean_of(b, X), a, line)))))


def best(rows):
    """확률 − 가격 ≥ 5%p 중 선수·항목·경기당 차가 가장 큰 하나."""
    top = {}
    for r in rows:
        if r["q"] - r["p"] >= GAP:
            k = (r["name"], r["stat"], r["date"], r["game"])
            if k not in top or r["q"] - r["p"] > top[k]["q"] - top[k]["p"]:
                top[k] = r
    return list(top.values())


def judge(sel):
    d = sorted(r["date"] for r in sel); mid = d[len(d) // 2] if d else ""; a = [r for r in sel if r["date"] < mid]; b = [r for r in sel if r["date"] >= mid]
    s, sa, sb = summ(sel), summ(a), summ(b)
    ok = bool(s and sa and sb and s[0] >= N_MIN and s[1] - s[3] >= EDGE_MIN and sa[1] - sa[3] > 0 and sb[1] - sb[3] > 0)
    return ok, mid, a, b


def report(rows, title, labels, notes, ref=()):
    sel = best(rows); ok, mid, a, b = judge(sel); s = summ(sel)
    y = np.array([r["hit"] for r in rows], float); q = np.array([r["q"] for r in rows]); p = np.array([r["p"] for r in rows])
    L = [f"# {title}", ""] + notes + ["", f"**판정: {'통과' if ok else '통과 못 함'}** — 기준 = 표본 {N_MIN}+ · 적중률 − 비용 ≥ +{EDGE_MIN:.0%}p · 앞뒤 절반 둘 다 양수"
         + (f" · 실제 = 표본 {s[0]} · {(s[1] - s[3]) * 100:+.1f}%p" if s else ""), "", "## ① 판정 묶음 — 확률 − 가격 ≥ 5%p 중 선수·항목·경기당 하나", ""] + HD
    L += [_row("전체", sel), _row(f"앞 절반(~{mid} 앞)", a), _row(f"뒤 절반({mid}~)", b)] + [_row(v, [r for r in sel if r["stat"] == k]) for k, v in labels.items()]
    if ref:
        L.append(_row("참고: 컵 경기", best(ref)))
    if sel:
        L += ["", f"판정 묶음에서 우리가 말한 확률 평균 {np.mean([r['q'] for r in sel]):.1%} · 실제 {s[1]:.1%} · 가격 {s[2]:.1%}"]
    L += ["", "## ② 확률 − 가격 구간별(전 라인)", ""] + HD
    for lab, lo, hi in (("+10%p 이상", .10, 9), ("+5~10%p", .05, .10), ("0~+5%p", 0, .05), ("−5~0%p", -.05, 0), ("−10~−5%p", -.10, -.05), ("−10%p 아래", -9, -.10)):
        L.append(_row(lab, [r for r in rows if lo <= r["q"] - r["p"] < hi]))
    L += ["", "## ③ 정확도(브라이어 — 낮을수록 정확 · 전 라인)", "", f"우리 {((q - y) ** 2).mean():.4f} · Kalshi 가격(매수 호가) {((p - y) ** 2).mean():.4f} · 라인 {len(rows):,}개", ""]
    for k, v in labels.items():
        i = [j for j, r in enumerate(rows) if r["stat"] == k]
        if i:
            L.append(f"- {v}: 우리 {((q[i] - y[i]) ** 2).mean():.4f} · 가격 {((p[i] - y[i]) ** 2).mean():.4f} ({len(i):,}개)")
    return "\n".join(L + [""]), ok


def main():
    R = build(); base, _ = K.build(); rows, drop = [], defaultdict(int)
    for k in ITEMS:
        tr = [r for r in R[k] if r["season"] < N.SEASON]; te = {(r["pid"], r["week"]): r for r in R[k] if r["season"] == N.SEASON}
        m = train(np.array([r["x"] for r in tr]), np.array([r["y"] for r in tr], float)); print(k, len(tr), "퍼짐 %.3f" % m[1], "보정", m[2].round(2), flush=True); part = []
        for b in base:
            if b["item"] != k:
                continue
            r = te.get((K.find_pid(b["name"], None, b["week"]), b["week"]))
            if r is None:
                drop["그 주 기록 없음 또는 앞 기록 4경기 미만"] += 1; continue
            part.append(dict(b, stat=k, game=b["ev"].split("-")[1], x=r["x"]))
        for r, v in zip(part, prob(m, np.array([r["x"] for r in part]), np.array([r["line"] for r in part]))):
            r["q"] = float(v)
        rows += part
    notes = [f"- 학습 {FIRST}~{N.SEASON - 1} 정규시즌 · 시험 라인 {len(rows):,}개({len({r['game'] for r in rows})}경기 · {min(r['date'] for r in rows)}~{max(r['date'] for r in rows)})",
             "- 가격 = 킥오프 1시간 전까지의 마지막 「예」 매수 호가 · 비용 = 가격 + 0.07×가격×(1−가격) · 결장 = 공식 주간 보고 Out·Doubtful · 총점·스프레드 = 마감", "- 뺀 라인: " + " · ".join(f"{a} {b:,}" for a, b in drop.items())]
    return report(rows, "NFL 프롭 예상 기록 모델 대 Kalshi 가격(2026-12-27 · 사전 등록 a6f6a11)", LAB, notes)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    md, ok = main(); out = os.path.join(os.path.dirname(HERE), "data", "prop_model_lab_2026-12-27.md")
    with io.open(out + ".tmp", "w", encoding="utf-8", newline="") as fh:
        fh.write(md)
    os.replace(out + ".tmp", out); print(md)

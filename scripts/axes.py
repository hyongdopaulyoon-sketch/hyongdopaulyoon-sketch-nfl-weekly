# -*- coding: utf-8 -*-
"""axes.py — NFL 축 8개(2026-12-28 Paul 「그리고 nfl은 축을만들어서 다시 개조해야할듯」 「농구나 야구처럼」 → 계획 → 「NFL 축 이대로 진행해」 · 사전 등록 c9e2b94).
경기마다 두 팀을 축 8개(0~100 · 50 = 리그 평균 · 그 주에 뛰는 선수)로 견주고, 축만으로 낸 이길 확률을 시장 옆에 놓는다. 표시만 — 예측 %·★·판단을 바꾸지 않는다(주 판정 C1 통과 전).
  python scripts/axes.py --build [--season 2024]   시즌별 재료 행을 만들어 data/cache/axes_rows_<시즌>.json 에(지난 시즌은 한 번만)
  python scripts/axes.py --backtest                워크포워드 검정 → data/axes_backtest_<오늘>.md + data/axes_model.json(계수·기준 분포·역사 요약)
  python scripts/axes.py --week 17 [--dry]         그 주 경기별 축 값(--dry 면 주차 폴더에 쓰지 않는다)
축(재료 · 전부 그 경기 전까지의 값 · 앞의 여섯은 육각형 team_hex 와 같은 재료):
  QB        선발 QB 드롭백당 EPA                          리시버     뛰는 타깃 상위 4명 타깃당 EPA
  러시       뛰는 러셔 상위 2명 캐리당 EPA                  QB 보호    팀 색 허용률 + 최근 3경기 공격 라인 스냅 가운데 이번 주에 뛰는 선수 몫
  QB 압박    뛰는 패스러셔 상위 3명 경기당 압박 합           패스 수비   뛰는 커버리지 4명 타깃당 허용 야드(결장으로는 못 오르는 상한)
  러시 수비   팀이 짜인 러시에 내준 캐리당 EPA(작년 값과 100캐리 혼합)   스페셜팀   킥오프·펀트·필드골·엑스트라 포인트 플레이당 EPA(작년 값과 100플레이 혼합)
점수 = 기준 분포(그 시즌 직전 3시즌 · 실제로 뛴 선수 값)에서의 백분위(동점은 가운데 순위) · 재료 둘인 축은 백분위 평균 · 재료가 없으면 50 으로 놓고 표시.
모델 = 축 8개 차(홈 − 원정 · 25점 = 1단위) + 홈 절편의 로지스틱(릿지 1) — 평가 시즌보다 앞선 시즌들로만 맞춘다(워크포워드). 시장 = 마감 ML 무비그.
실전(week_axes): 앞의 여섯 재료와 다섯 축 점수는 육각형 hex.json 값을 그대로 쓴다(보드의 육각형과 같은 숫자) · QB 보호·러시 수비·스페셜팀만 여기서 계산."""
import argparse
import bisect
import csv
import datetime as dt
import gzip
import html
import io
import json
import math
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nfl_pull as N  # noqa: E402
import team_hex as TH  # noqa: E402

AXES = ["QB", "리시버", "러시", "QB 보호", "QB 압박", "패스 수비", "러시 수비", "스페셜팀"]
MATS = {"QB": [("qb", True)], "리시버": [("wr", True)], "러시": [("rb", True)], "QB 보호": [("sack", False), ("olsh", True)],
        "QB 압박": [("rush", True)], "패스 수비": [("cov", False)], "러시 수비": [("rund", False)], "스페셜팀": [("st", True)]}
HEX = {"QB": "QB", "리시버": "패스 무기", "러시": "러시", "QB 압박": "패스러시", "패스 수비": "커버리지"}   # 육각형과 같은 값으로 쓰는 축 → 육각형 꼭짓점 이름
PLAIN = {"QB": "쿼터백이 던질 때마다 보탠 점수 가치", "리시버": "공 받는 선수 4명의 효율", "러시": "공 들고 뛰는 선수 2명의 효율",
         "QB 보호": "우리 쿼터백을 지키는 힘", "QB 압박": "상대 쿼터백을 몰아붙이는 힘", "패스 수비": "상대 패스를 막는 힘",
         "러시 수비": "상대 러시를 막는 힘", "스페셜팀": "킥·펀트·리턴에서 번 점수 가치"}
LAB = dict(TH.LAB, olsh="뛰는 공격 라인 스냅 몫", rund="러시 캐리당 허용 EPA", st="스페셜팀 플레이당 EPA")
FMT = dict(TH.FMT, olsh="{:.0%}", rund="{:+.3f}", st="{:+.3f}")
COV = "패스 수비"
K_RD, K_ST = 100.0, 100.0      # 러시 수비·스페셜팀: 작년 값과 섞는 무게(캐리·플레이 수)
UNIT, LAM = 25.0, 1.0          # 모델: 25점 차 = 1단위 · 릿지 1
GAP, GAP2, BIG = 0.05, 0.10, 15   # 주 판정 5%p · 참고 10%p · 축별 「점수 차 15+」
PASS_RESID, PASS_P, PASS_SEASONS = 0.03, 0.05, 6   # 사전 등록 문턱: +3%p · 한쪽 p < 5% · 8시즌 중 6+
TRAIN_FROM = 2018
FROM_WEEK = 17                 # 보드·발행문 표시 시작 주(2026 시즌 17주차 — 그 뒤 시즌은 1주차부터 · active())
VER = 3                        # 2 = 옛 약칭(OAK 등)을 지금 약칭으로 맞춤 · 3 = 역사의 공격 라인 출전 판정을 경기 전 공식 부상 보고로(스냅 기록은 결과를 미리 본다)
MODEL = os.path.join(N.DATA, "axes_model.json")
GAMES = os.path.join(N.CACHE, "games.csv")
esc = html.escape
ALIAS = {"OAK": "LV", "SD": "LAC", "STL": "LA"}   # pbp 는 지난 시즌도 지금 약칭(LV)으로, 일정·스냅·수비 기록은 그때 약칭(OAK)으로 적는다 — 지금 약칭으로 맞춘다


# ---------------------------------------------------------------- 재료
def _open(p):
    return (gzip.open if p.endswith(".gz") else open)(p, "rt", encoding="utf-8-sig", newline="")


def _size(p):
    return os.path.getsize(p) if p and os.path.exists(p) else 0


def _dump(obj, path):
    with io.open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def canon(t):
    return ALIAS.get(t, t)


def canon_tables(S):
    """team_hex.season_tables 결과의 팀 열쇠를 지금 약칭으로(제자리에서). 2018~19 Raiders 는 pbp 가 LV, 스냅·수비 기록이 OAK 라 한 팀의 재료가 둘로 갈려 있었다."""
    for k in ("rec", "run", "off", "def", "ol"):
        for old in [t for t in S[k] if canon(t) != t]:
            new = canon(old)
            if new in S[k]:
                for w, v in S[k][old].items():
                    S[k][new].setdefault(w, v)
                del S[k][old]
            else:
                S[k][new] = S[k].pop(old)
    for k in ("use", "dplay", "olplay", "snap_off", "snap_def", "snap_offk"):
        for gid, t in [key for key in S[k] if canon(key[1]) != key[1]]:
            S[k][(gid, canon(t))] |= S[k].pop((gid, t))
    return S


def extra_tables(season):
    """한 시즌 pbp → {"rund": {팀: {주: [캐리, 내준 EPA]}}, "st": {팀: {주: [플레이, 번 EPA]}}}(정규시즌만). 캐시 = data/cache/axes_extra_<시즌>.json(원자료 크기가 같으면 그대로)."""
    pp = TH._p("play_by_play", season)
    cp = os.path.join(N.CACHE, f"axes_extra_{season}.json")
    sig = [VER, _size(pp)]
    if os.path.exists(cp):
        try:
            j = json.load(io.open(cp, encoding="utf-8"))
            if j.get("sig") == sig:
                return {k: {t: {int(w): v for w, v in d.items()} for t, d in j[k].items()} for k in ("rund", "st")}
        except Exception:
            pass
    T = {"rund": defaultdict(lambda: defaultdict(lambda: [0.0, 0.0])), "st": defaultdict(lambda: defaultdict(lambda: [0.0, 0.0]))}
    if pp:
        with _open(pp) as f:
            r = csv.reader(f); h = next(r)
            ix = {k: h.index(k) for k in ("season_type", "week", "posteam", "defteam", "play_type", "qb_scramble", "qb_kneel", "two_point_attempt", "special", "epa")}
            for x in r:
                if x[ix["season_type"]] != "REG" or not x[ix["posteam"]] or not x[ix["defteam"]] or x[ix["epa"]] in ("", "NA"):
                    continue
                e = N.fnum(x[ix["epa"]])
                if e is None:
                    continue
                wk = int(x[ix["week"]])
                if x[ix["special"]] == "1":      # 킥오프·펀트·필드골·엑스트라 포인트 — 공 가진 쪽 +EPA · 상대 −EPA
                    for t, sg in ((x[ix["posteam"]], 1.0), (x[ix["defteam"]], -1.0)):
                        d = T["st"][canon(t)][wk]; d[0] += 1; d[1] += sg * e
                elif x[ix["play_type"]] == "run" and x[ix["qb_scramble"]] != "1" and x[ix["qb_kneel"]] != "1" and x[ix["two_point_attempt"]] != "1":
                    d = T["rund"][canon(x[ix["defteam"]])][wk]; d[0] += 1; d[1] += e      # 수비 팀이 내준 값(낮을수록 좋다)
    out = {k: {t: {w: v for w, v in d.items()} for t, d in T[k].items()} for k in ("rund", "st")}
    if pp:
        _dump({"sig": sig, **out}, cp)
    return out


def team_rate(tbl, prev, team, week, K):
    """그 주 전까지의 팀 값(플레이당) — 작년 팀 값과 K 플레이만큼 섞는다. 올해·작년 둘 다 없으면 None."""
    n = sum(v[0] for w, v in (tbl or {}).get(team, {}).items() if w < week)
    e = sum(v[1] for w, v in (tbl or {}).get(team, {}).items() if w < week)
    pn = sum(v[0] for v in (prev or {}).get(team, {}).values())
    pe = sum(v[1] for v in (prev or {}).get(team, {}).values())
    if n <= 0 and pn <= 0:
        return None
    if pn <= 0:
        return e / n
    return (e + K * pe / pn) / (n + K)


def ol_share(ol, team, week, plays, lost=None):
    """최근 3경기(그 주 전) 공격 라인 스냅 가운데 이번 주에 뛰는 선수 몫(0~1). ol = {팀: {주: {선수: 스냅}}}. lost 가 리스트면 빠지는 선수 (이름, 스냅)를 담는다."""
    wks = sorted(w for w in (ol.get(team) or {}) if w < week)[-3:]
    tot = defaultdict(float)
    for w in wks:
        for nm, v in ol[team][w].items():
            tot[nm] += v
    al = sum(tot.values())
    if al <= 0:
        return None
    out = [(nm, v) for nm, v in tot.items() if not plays("ol", nm)]
    if lost is not None:
        lost += sorted(out, key=lambda kv: -kv[1])
    return 1.0 - sum(v for _, v in out) / al


def team_mats(S, PREV, X, XP, team, week, qb, plays):
    """한 팀의 재료 값 dict(없는 재료는 키가 없다) — 육각형 재료 + 스냅 몫·러시 수비·스페셜팀."""
    m = TH.materials(S, PREV, team, week, qb, plays)
    m.pop("ol", None)       # 축은 「상위 5명 중 뛰는 수」 대신 스냅 몫
    sh = ol_share(S["ol"], team, week, plays)
    if sh is not None:
        m["olsh"] = sh
    for key, K in (("rund", K_RD), ("st", K_ST)):
        v = team_rate(X.get(key), (XP or {}).get(key), team, week, K)
        if v is not None:
            m[key] = v
    return m


def inj_out(season):
    """경기 전 공식 부상 보고의 Out·Doubtful → {(팀, 주): [이름]}(정규시즌). 파일이 없으면 None."""
    p = TH._p("injuries", season)
    if not p:
        return None
    out = defaultdict(list)
    with _open(p) as f:
        for r in csv.DictReader(f):
            if r.get("game_type", "REG") == "REG" and r.get("report_status") in ("Out", "Doubtful") and r.get("week") and r.get("full_name"):
                out[(canon(N.ESPN2NV.get(r["team"], r["team"])), int(r["week"]))].append(r["full_name"])
    return out


def _hit(nm, f):
    return N._norm_name(nm) == N._norm_name(f) or N._same_person(nm, f) or N._same_person(f, nm)


def hist_plays(S, gid, t, out=None):
    """역사의 출전 판정. 공격 라인(ol) = 경기 전 공식 부상 보고에 Out·Doubtful 로 오르지 않은 선수(out = 그 팀·그 주 이름 목록).
    스냅 기록으로 보면 결과를 미리 본다 — 크게 이긴 경기에만 후보 라인맨이 나와 「다 뛰었다」 가 된다(2026-12-28 첫 실행: 21점+ 이긴 팀의 37% 가 스냅 몫 100%, 다른 경기는 13~17%).
    나머지(공격·수비 선수)는 그 경기 스냅 기록으로 본다(team_hex.backtest 와 같은 판정 — 스냅 상위 몇 명만 쓰는 재료라 후보의 막판 출전에 흔들리지 않는다). out 이 None(부상 파일 없음)이면 ol 도 스냅 기록."""
    key = (gid, t)

    def plays(kind, nm):
        if kind == "ol":
            return (not any(_hit(nm, f) for f in out)) if out is not None else (nm in S["olplay"][key])
        if kind == "def":
            return (N._norm_name(nm) in S["snap_def"][key]) if S["snap_def"][key] else (nm in S["dplay"][key])
        if not S["snap_offk"][key]:
            return nm in S["use"][key]
        _w = [x for x in N._norm_name(nm.split(".", 1)[1] if "." in nm else nm).split() if x]
        return bool(_w) and (nm[0].lower(), _w[-1]) in S["snap_offk"][key]
    return plays


def _games(season):
    return [g for g in N.rd(GAMES) if g["game_type"] == "REG" and int(g["season"]) == season and int(g["week"]) >= 2 and g.get("result") not in ("", None)]


def _snap_games(season):
    """스냅 기록에 두 팀이 다 올라온 경기 id 모음(공격 스냅 > 0 · 정규시즌)."""
    seen = defaultdict(set)
    sp = TH._p("snap_counts", season)
    if sp:
        with _open(sp) as f:
            for r in csv.DictReader(f):
                if r.get("game_type") == "REG" and (N.fnum(r.get("offense_snaps")) or 0) > 0:
                    seen[r.get("game_id")].add(r.get("team"))
    return {g for g, ts in seen.items() if len(ts) >= 2}


def _rows_path(season):
    return os.path.join(N.CACHE, f"axes_rows_{season}.json")


def season_rows(season, force=False, build=True):
    """그 시즌 끝난 경기(정규시즌 2주차~)의 두 팀 재료 행. 끝난 경기의 행은 다시 만들지 않는다(그 경기 전까지의 값이라 뒤에 바뀌지 않는다) —
    새로 끝났고 스냅 기록이 올라온 경기만 더한다(원자료 통째 읽기는 그때만 · 수집 때마다 1분씩 걸리지 않게). build=False 면 더하지 않고 캐시에 있는 행만(캐시가 없으면 None) · force 면 전부 다시."""
    cp, have = _rows_path(season), {}
    if not force and os.path.exists(cp):
        try:
            j = json.load(io.open(cp, encoding="utf-8"))
            if j.get("ver", (j.get("sig") or [None])[0]) == VER:
                have = {r["gid"]: r for r in j["rows"]}
        except Exception:
            have = {}
    games = _games(season)
    done = lambda: [have[g["game_id"]] for g in games if g["game_id"] in have]
    if not build:
        return done() if have else None
    need = [g for g in games if g["game_id"] not in have]
    if need:
        ready = _snap_games(season)
        need = [g for g in need if g["game_id"] in ready]      # 스냅 기록이 아직 없는 경기(주중 갱신 전)는 출전 판정을 못 하니 기다린다
    if not need:
        return done()
    S = canon_tables(TH.season_tables(season)); PREV = TH.prev_tot(canon_tables(TH.season_tables(season - 1)))
    X, XP = extra_tables(season), extra_tables(season - 1)
    INJ = inj_out(season)
    for g in need:
        gid, wk = g["game_id"], int(g["week"]); g = dict(g, home_team=canon(g["home_team"]), away_team=canon(g["away_team"]))
        if not S["snap_off"][(gid, g["home_team"])] or not S["snap_off"][(gid, g["away_team"])]:
            continue
        r = {"gid": gid, "season": season, "week": wk, "home": g["home_team"], "away": g["away_team"], "res": N.fnum(g["result"]),
             "spread": N.fnum(g.get("spread_line")), "mlh": N.fnum(g.get("home_moneyline")), "mla": N.fnum(g.get("away_moneyline"))}
        for side, t, q in (("h", g["home_team"], g.get("home_qb_name")), ("a", g["away_team"], g.get("away_qb_name"))):
            r[side] = {k: round(v, 5) for k, v in team_mats(S, PREV, X, XP, t, wk, q, hist_plays(S, gid, t, None if INJ is None else INJ.get((t, wk), []))).items()}
            r[side + "f"] = {k: round(v, 5) for k, v in team_mats(S, PREV, X, XP, t, wk, q, lambda kind, nm: True).items()}
        have[gid] = r
    rows = done()
    _dump({"ver": VER, "skip": len(games) - len(rows), "rows": rows}, cp)
    return rows


# ---------------------------------------------------------------- 점수·모델
def pct(base, key, v, high=True):
    """기준 분포에서의 백분위(0~100 · 동점은 가운데 순위). high=False 면 낮을수록 좋은 재료."""
    xs = base.get(key) or []
    if not xs:
        return 50.0
    p = 50.0 * (bisect.bisect_left(xs, v) + bisect.bisect_right(xs, v)) / len(xs)
    return p if high else 100.0 - p


def scores(base, mat, full=None):
    """→ ({축: 점수 또는 None(재료 없음)}, 상한 전 패스 수비 값 또는 None). full = 전원 가용 재료(패스 수비는 결장으로 못 오른다 — team_hex.cap_cov 와 같은 규칙)."""
    def one(m, ax):
        vs = [pct(base, k, m[k], hi) for k, hi in MATS[ax] if k in m]
        return round(sum(vs) / len(vs)) if vs else None
    out = {ax: one(mat, ax) for ax in AXES}
    raw = None
    if full is not None:
        fc = one(full, COV)
        if fc is not None and out[COV] is not None and out[COV] > fc:
            raw, out[COV] = out[COV], fc
    return out, raw


def xvec(sh, sa):
    """축 점수 dict 둘 → 모델 입력(홈 − 원정 · 25점 = 1단위 · 없는 축은 50)."""
    return [((50 if sh.get(ax) is None else sh[ax]) - (50 if sa.get(ax) is None else sa[ax])) / UNIT for ax in AXES]


def predict(w, x):
    z = w[0] + sum(a * b for a, b in zip(w[1:], x))
    return 1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, z))))


def fit(X, y, lam=LAM, drop=None):
    """릿지 로지스틱(절편은 벌점 없음 · 뉴턴법) → [절편, 축 계수 8개]. drop = 빼고 맞출 축 번호(그 계수는 0)."""
    import numpy as np
    A = np.asarray(X, float)
    if drop is not None:
        A = np.delete(A, drop, axis=1)
    A = np.hstack([np.ones((len(A), 1)), A]); yv = np.asarray(y, float)
    w = np.zeros(A.shape[1]); R = np.eye(A.shape[1]) * lam; R[0, 0] = 0.0
    for _ in range(60):
        p = 1.0 / (1.0 + np.exp(-(A @ w)))
        step = np.linalg.solve((A * (p * (1 - p))[:, None]).T @ A + R, A.T @ (p - yv) + R @ w)
        w = w - step
        if float(np.abs(step).max()) < 1e-10:
            break
    w = [float(v) for v in w]
    if drop is not None:
        w.insert(drop + 1, 0.0)
    return w


def novig(mh, ma):
    """미국식 ML 둘(홈·원정) → 홈 무비그 확률 · 하나라도 없으면 None."""
    def imp(v):
        v = N.fnum(v)
        if not v:
            return None
        return 100.0 / (v + 100.0) if v > 0 else -v / (-v + 100.0)
    a, b = imp(mh), imp(ma)
    return a / (a + b) if a and b else None


def pool_of(rows):
    """행들 → {재료: 정렬한 값}(실제로 뛴 선수 값만 — 50 이 실제 라인업의 리그 평균이 되게)."""
    p = defaultdict(list)
    for r in rows:
        for side in ("h", "a"):
            for k, v in r[side].items():
                p[k].append(v)
    return {k: sorted(v) for k, v in p.items()}


def base_for(pools, season):
    """그 시즌의 기준 분포 = 직전 3시즌(있는 만큼) · 하나도 없으면 그 시즌 자신(맞춤 전용 첫 시즌)."""
    ss = [s for s in range(season - 3, season) if s in pools] or [season]
    out = defaultdict(list)
    for s in ss:
        for k, v in pools[s].items():
            out[k] += v
    return {k: sorted(v) for k, v in out.items()}


def score_rows(rows, base):
    """행마다 축 점수·모델 입력·시장 확률·결과를 붙인 dict 목록."""
    out = []
    for r in rows:
        sh, ch = scores(base, r["h"], r["hf"]); sa, ca = scores(base, r["a"], r["af"])
        out.append({"r": r, "sh": sh, "sa": sa, "x": xvec(sh, sa), "pm": novig(r.get("mlh"), r.get("mla")),
                    "y": None if not r["res"] else (1.0 if r["res"] > 0 else 0.0)})
    return out


def walk_forward(by, drop=None):
    """by = {시즌: 점수 붙은 행} → 평가 시즌(둘째 시즌부터)의 행에 "p"(축 확률 · 홈)를 붙여 돌려준다. 맞춤 = 그 시즌보다 앞선 시즌 전부."""
    out = []
    ss = sorted(by)
    for s in ss[1:]:
        tr = [d for t in ss if t < s for d in by[t] if d["y"] is not None]
        w = fit([d["x"] for d in tr], [d["y"] for d in tr], drop=drop)
        out += [dict(d, p=predict(w, d["x"]), season=s) for d in by[s]]
    return out


def cohort(items):
    """items = [(시즌, 그 팀이 이겼나 0/1, 그 팀의 시장 확률)] → 승·패·시장 기대 대비 잔차·z·한쪽 p·시즌별."""
    n = len(items)
    if not n:
        return {"n": 0, "w": 0, "l": 0, "exp": 0.0, "resid": 0.0, "z": 0.0, "p": 1.0, "plus": 0, "minus": 0, "by": {}}
    w = sum(i[1] for i in items); e = sum(i[2] for i in items); var = sum(i[2] * (1 - i[2]) for i in items)
    z = (w - e) / math.sqrt(var) if var > 0 else 0.0
    by = defaultdict(lambda: [0, 0, 0.0])
    for s, won, p in items:
        by[s][0] += won; by[s][1] += 1 - won; by[s][2] += p
    res = {s: (a - ex) / (a + b) for s, (a, b, ex) in by.items()}
    return {"n": n, "w": int(w), "l": int(n - w), "exp": e, "resid": (w - e) / n, "z": z, "p": 1.0 - N.norm_cdf(z),
            "plus": sum(1 for v in res.values() if v > 0), "minus": sum(1 for v in res.values() if v < 0),
            "by": {s: [int(a), int(b), round(res[s], 4)] for s, (a, b, ex) in sorted(by.items())}}


def gap_items(ev, gap):
    """축과 시장이 gap 이상 어긋난 경기 → 축이 시장보다 높게 본 팀 기준 (시즌, 이겼나, 시장 확률). 무승부·시장 없음은 뺀다."""
    out = []
    for d in ev:
        if d["y"] is None or d["pm"] is None or abs(d["p"] - d["pm"]) < gap:
            continue
        home = d["p"] > d["pm"]
        out.append((d["season"], d["y"] if home else 1 - d["y"], d["pm"] if home else 1 - d["pm"]))
    return out


def axis_items(ev, ax, big=BIG):
    """그 축 점수 차가 big 이상인 경기 → 앞선 팀 기준 (시즌, 이겼나, 시장 확률 또는 None)."""
    out = []
    for d in ev:
        a, h = d["sa"].get(ax), d["sh"].get(ax)
        if d["y"] is None or a is None or h is None or abs(h - a) < big:
            continue
        home = h > a
        out.append((d.get("season", d["r"]["season"]), d["y"] if home else 1 - d["y"], None if d["pm"] is None else (d["pm"] if home else 1 - d["pm"])))
    return out


def _ll(ps, ys):
    return -sum(math.log(max(1e-9, p if y else 1 - p)) for p, y in zip(ps, ys)) / max(1, len(ys))


def verdict(c, seasons):
    """사전 등록 문턱으로 본 주 판정 글."""
    need = math.ceil(seasons * 2 / 3)
    if c["resid"] >= PASS_RESID and c["p"] < PASS_P and c["plus"] >= need:
        return "통과"
    if c["resid"] <= -PASS_RESID and (1 - c["p"]) < PASS_P and c["minus"] >= need:
        return "거꾸로 통과(어긋날 땐 시장이 맞다)"
    return "통과 못 함"


RUN_NOTE = [
    "## 0. 실행 이력(사전 등록 뒤 고친 것 — 숨기지 않고 적는다)", "",
    "- 1차 실행(2026-12-28): 주 판정 C1 1,306경기 565승 741패 · 시장 기대 대비 +0.6%p · z +0.49 · + 시즌 5/8 → 통과 못 함. 그런데 QB 보호 축만 「15점+ 앞선 팀」 이 시장 기대보다 +5.2%p(z +3.97)로 튀었다.",
    "- 원인: 역사 계산에서 공격 라인의 「이번 주에 뛰는 선수」 를 그 경기 스냅 기록으로 가렸다 → 크게 이긴 경기에만 후보 라인맨이 막판에 나와 「다 뛰었다」 가 됐다(21점+ 이긴 팀의 37% 가 스냅 몫 100% · 다른 경기는 13~17%). 결과를 미리 본 값이다.",
    "- 고친 것: 공격 라인 출전 판정을 경기 전 공식 부상 보고(Out·Doubtful)로 바꿨다(점수차 구간별 「스냅 몫 100%」 비율이 71~76% 로 고르다 — 결과와 무관). 1차 실행 전에 고친 것: 2018~19 Raiders 약칭이 자료마다 달라(OAK/LV) 재료 일부가 비던 것(첫 계산에서 재료 수를 세다 찾음).",
    "- 아래는 고친 뒤의 값이다. 주 판정 결론(통과 못 함)은 1차와 같다. 사전 등록한 축 정의는 그대로이고, 역사에서 「뛰는 선수」 를 가리는 자료만 바꿨다. IR 로 빠진 선수는 부상 보고에 없어 역사 값에는 안 잡힌다(실전 값은 IR 도 뺀다 — 역사 쪽이 결장을 덜 잡는 방향).", ""]


def load_rows(seasons, build=True):
    by = {}
    for s in seasons:
        rows = season_rows(s, build=build)
        if rows:
            by[s] = rows
    return by


def backtest():
    last = N.SEASON
    raw = load_rows(range(TRAIN_FROM, last + 1))
    pools = {s: pool_of(rows) for s, rows in raw.items()}
    by = {s: score_rows(rows, base_for(pools, s)) for s, rows in raw.items()}
    ev = walk_forward(by)
    evs = sorted({d["season"] for d in ev})
    ok = [d for d in ev if d["y"] is not None and d["pm"] is not None]
    L = [f"# NFL 축 8개 검정 — {dt.date.today()} · 워크포워드(맞춤 {TRAIN_FROM}~ · 평가 {evs[0]}~{evs[-1]}) · 정규시즌 2주차~ · 실제로 뛴 선수의 경기 전 값",
         "", "사전 등록: scripts/pending_rules.md 2026-12-28 「NFL 축 8개 — 사전 등록」(커밋 c9e2b94 · 실행 전 고정).", ""] + RUN_NOTE + [
         "## 1. 자료 점검(시즌별 경기 수 · 빠진 것)", "",
         "| 시즌 | 끝난 경기(2주차~) | 계산한 경기 | 스냅 기록 없어 뺌 | 시장 ML 있음 | 무승부 | " + " | ".join(f"{ax} 재료 없음" for ax in AXES) + " |", "|---|---|---|---|---|---|" + "---|" * len(AXES)]
    for s in sorted(by):
        n_all = len(_games(s)); rows = by[s]
        miss = [sum((d["sh"][ax] is None) + (d["sa"][ax] is None) for d in rows) for ax in AXES]
        L.append(f"| {s}{'(맞춤만)' if s == min(by) else ''} | {n_all} | {len(rows)} | {n_all - len(rows)} | {sum(1 for d in rows if d['pm'] is not None)} | {sum(1 for d in rows if d['y'] is None)} | "
                 + " | ".join(str(m) for m in miss) + " |")
    L += ["", "「재료 없음」 = 팀-경기 수(그 축을 50 으로 놓고 계산). 기준 분포 = 그 시즌 직전 3시즌의 실제로 뛴 선수 값.", ""]
    # 2. 축 모델 대 시장
    pa, pm, ys = [d["p"] for d in ok], [d["pm"] for d in ok], [d["y"] for d in ok]
    acc = lambda ps: 100 * sum(1 for p, y in zip(ps, ys) if (p > 0.5) == (y == 1)) / len(ys)
    same = 100 * sum(1 for a, b in zip(pa, pm) if (a > 0.5) == (b > 0.5)) / len(ok)
    mgap = 100 * sum(abs(a - b) for a, b in zip(pa, pm)) / len(ok)
    L += ["## 2. 축 모델 대 시장(평가 경기 전체)", "", "| | 경기 | 승자 맞힘 | 로그손실(낮을수록 좋다) | 브라이어 |", "|---|---|---|---|---|",
          f"| 축 8개 모델 | {len(ok)} | {acc(pa):.1f}% | {_ll(pa, ys):.4f} | {sum((p - y) ** 2 for p, y in zip(pa, ys)) / len(ys):.4f} |",
          f"| 시장(마감 ML 무비그) | {len(ok)} | {acc(pm):.1f}% | {_ll(pm, ys):.4f} | {sum((p - y) ** 2 for p, y in zip(pm, ys)) / len(ys):.4f} |",
          "", f"축과 시장이 같은 팀을 승자로 본 경기 {same:.1f}% · 두 확률의 평균 차 {mgap:.1f}%p · 5%p 이상 어긋난 경기 {sum(1 for a, b in zip(pa, pm) if abs(a - b) >= GAP)}경기 · 10%p 이상 {sum(1 for a, b in zip(pa, pm) if abs(a - b) >= GAP2)}경기.", ""]
    # 3. 주 판정
    c1, c2 = cohort(gap_items(ev, GAP)), cohort(gap_items(ev, GAP2))

    def crow(lab, c):
        return (f"| {lab} | {c['n']} | {c['w']}-{c['l']} | {100 * c['w'] / max(1, c['n']):.1f}% | {100 * c['exp'] / max(1, c['n']):.1f}% | {100 * c['resid']:+.1f}%p | {c['z']:+.2f} | {c['p']:.3f} | "
                f"{c['plus']}/{len(c['by'])} | " + " · ".join(f"{str(s)[2:]}:{a}-{b}({100 * r:+.0f})" for s, (a, b, r) in c["by"].items()) + " |")
    head = ["| 조건 | 경기 | 축 쪽 팀 승-패 | 실제 승률 | 시장 기대 | 차(실제 − 기대) | z | 한쪽 p | + 시즌 | 시즌별 승-패(차 %p) |", "|---|---|---|---|---|---|---|---|---|---|"]
    v1 = verdict(c1, len(evs))
    L += ["## 3. 주 판정 C1 — 축과 시장이 5%p 이상 어긋난 경기에서 「축이 시장보다 높게 본 팀」", "",
          f"문턱(사전 등록): 차 +3%p 이상 & 한쪽 p < 5% & 평가 {len(evs)}시즌 중 {math.ceil(len(evs) * 2 / 3)}시즌 이상 같은 방향.", ""] + head + [crow("C1 5%p 이상 어긋남", c1), crow("C2 10%p 이상 어긋남(참고)", c2)]
    L += ["", f"**주 판정: {v1}** — 예측 %·★·판단은 그대로(표시만).", ""]
    for lab, f in (("축 쪽 팀이 시장 페이버릿", lambda p: p >= 0.5), ("축 쪽 팀이 시장 언더독", lambda p: p < 0.5)):
        L.append(crow(f"참고 · C1 중 {lab}", cohort([i for i in gap_items(ev, GAP) if f(i[2])])))
    # 4. 축별
    wf = fit([d["x"] for s in sorted(by) if s < last for d in by[s] if d["y"] is not None], [d["y"] for s in sorted(by) if s < last for d in by[s] if d["y"] is not None])
    ll0 = _ll(pa, ys)
    L += ["", "## 4. 축별(참고 · 판정 아님)", "",
          "| 축 | 재료 | 점수 차 15+ 인 팀 승-패 | 승률 | 시장 기대 | 차 | z | 25점 앞설 때 승률 변화(다른 축 같을 때) | 이 축을 빼면 로그손실 변화(×1000 · +면 나빠짐) | 올 시즌 승-패(시장 기대) |", "|---|---|---|---|---|---|---|---|---|---|"]
    hist_ax = {}
    for i, ax in enumerate(AXES):
        its = axis_items(ev, ax); allw = sum(x[1] for x in its)
        c = cohort([x for x in its if x[2] is not None])
        evd = walk_forward(by, drop=i); okd = [d for d in evd if d["y"] is not None and d["pm"] is not None]
        dll = 1000 * (_ll([d["p"] for d in okd], [d["y"] for d in okd]) - ll0)
        cur = [x for x in its if x[0] == last]
        eff = 100 * (predict([0.0] + wf[1:], [1.0 if j == i else 0.0 for j in range(len(AXES))]) - 0.5)
        hist_ax[ax] = {"w": int(allw), "l": int(len(its) - allw), "resid": round(c["resid"], 4), "z": round(c["z"], 2), "dll": round(dll, 2), "eff": round(eff, 1),
                       "rate": round(c["w"] / max(1, c["n"]), 4), "exp": round(c["exp"] / max(1, c["n"]), 4)}
        L.append(f"| {ax} | {' · '.join(LAB[k] for k, _ in MATS[ax])} | {int(allw)}-{int(len(its) - allw)} | {100 * allw / max(1, len(its)):.1f}% | {100 * c['exp'] / max(1, c['n']):.1f}% | {100 * c['resid']:+.1f}%p | {c['z']:+.2f} | "
                 f"{eff:+.1f}%p | {dll:+.2f} | {rec_text([int(sum(x[1] for x in cur)), int(len(cur) - sum(x[1] for x in cur)), round(sum(x[2] for x in cur if x[2] is not None), 1), sum(1 for x in cur if x[2] is not None)])} |")
    comp = []
    for lab, ms in (("색 허용률만", [("sack", False)]), ("공격 라인 스냅 몫만", [("olsh", True)])):      # QB 보호를 재료별로 — 어느 쪽에서 나온 값인지
        keep = MATS["QB 보호"]; MATS["QB 보호"] = ms
        try:
            e2 = [dict(d, season=s) for s in sorted(raw) if s in evs for d in score_rows(raw[s], base_for(pools, s))]
        finally:
            MATS["QB 보호"] = keep
        c = cohort([x for x in axis_items(e2, "QB 보호") if x[2] is not None])
        comp.append(f"{lab} {c['w']}-{c['l']} · 시장 기대 대비 {100 * c['resid']:+.1f}%p(z {c['z']:+.2f} · + 시즌 {c['plus']}/{len(c['by'])})")
    L += ["", "QB 보호를 재료별로 나누면: " + " / ".join(comp) + ". 색 허용률은 2026-11-25 에 지켜보기로 등록했다가 12-26 에 끝낸 「공격 색 허용률 차」 와 같은 재료다(등록 뒤 30경기 18승 12패 · 시장 기대 −0.8%p) — 새로 올리지 않는다. "
          "축 8개를 한꺼번에 보면 하나쯤 z 2 를 넘는 것은 우연으로도 나온다(참고 값).",
          "", f"실전 계수(맞춤 {min(by)}~{last - 1} · {sum(1 for s in by if s < last for d in by[s] if d['y'] is not None)}경기): 홈 절편 {wf[0]:+.3f}(= 축이 다 같을 때 홈 {100 * predict(wf, [0.0] * len(AXES)):.1f}%) · "
          + " · ".join(f"{ax} {wf[i + 1]:+.3f}" for i, ax in enumerate(AXES)), ""]
    out = os.path.join(N.DATA, f"axes_backtest_{dt.date.today()}.md")
    io.open(out, "w", encoding="utf-8", newline="\n").write("\n".join(L) + "\n")
    base = base_for(pools, last)
    hist = {"eval": [evs[0], evs[-1]], "n": len(ok), "ll_axis": round(_ll(pa, ys), 4), "ll_mkt": round(_ll(pm, ys), 4), "same": round(same, 1), "mgap": round(mgap, 1),
            "c1": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in c1.items() if k != "by"}, "c1_seasons": len(evs), "verdict": v1, "axes": hist_ax}
    _dump({"ver": VER, "made": str(dt.date.today()), "axes": AXES, "unit": UNIT, "w": [round(v, 5) for v in wf], "train": [min(by), last - 1],
           "base": {k: [round(x, 5) for x in v] for k, v in base.items()}, "hist": hist}, MODEL)
    print("\n".join(L)); print(f"\nwrote {out} · {MODEL}")


# ---------------------------------------------------------------- 실전(그 주)
_LIVE, _MODEL = {}, {}


def active(week):
    """그 주에 축 비교를 보여 주나 — 2026 시즌 17주차부터(지난 주 다이제스트·보드는 다시 만들지 않는다)."""
    return (N.SEASON, int(week)) >= (2026, FROM_WEEK)


def _started(g, now=None):
    """경기가 시작했나(games.csv kickoff_utc) — 모르면 False."""
    try:
        ko = dt.datetime.strptime(g["kickoff_utc"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=dt.timezone.utc)
    except Exception:
        return False
    return ko <= (now or dt.datetime.now(dt.timezone.utc))


def model():
    if "m" not in _MODEL:
        _MODEL["m"] = json.load(io.open(MODEL, encoding="utf-8")) if os.path.exists(MODEL) else {}
    return _MODEL["m"]


def ol_table(season):
    """스냅 기록 → {팀: {주: {공격 라인 선수: 공격 스냅}}}(team_hex.season_tables 의 ol 과 같은 값 · pbp 를 읽지 않아 빠르다)."""
    out = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    sp = TH._p("snap_counts", season)
    if sp:
        with _open(sp) as f:
            for r in csv.DictReader(f):
                if r.get("game_type") != "REG" or r.get("position") not in TH.OL_POS:
                    continue
                sn = N.fnum(r.get("offense_snaps")) or 0
                if sn > 0:
                    out[N.ESPN2NV.get(r["team"], r["team"])][int(r.get("week") or 0)][r["player"]] += sn
    return out


def season_record(season=None, build=True):
    """올 시즌 축별 기록 {축: [승, 패, 시장 기대 승수, 시장 값이 있는 경기 수]} — 점수 차 15+ 인 팀의 승-패(끝난 경기 · 실제로 뛴 선수 기준)와
    그 경기들의 마감 시장 확률을 더한 승수(승-패만 보면 시장보다 잘 맞히는 축처럼 읽힌다 — 2026-12-28 보드 세션 지적 · 📒 팀별 기록과 같은 표기). 못 만들면 {}."""
    m = model()
    if not m.get("base"):
        return {}
    rows = season_rows(season or N.SEASON, build=build)
    if not rows:
        return {}
    ev = score_rows(rows, m["base"])
    out = {}
    for ax in AXES:
        its = axis_items(ev, ax)
        w = sum(x[1] for x in its)
        mk = [x[2] for x in its if x[2] is not None]
        out[ax] = [int(w), int(len(its) - w), round(sum(mk), 1), len(mk)]
    return out


def rec_text(r):
    """축 기록 한 칸 — 「100승 52패(시장 기대 99.1승, +0.9)」 · 시장 값이 빠진 경기가 있으면 「(시장 값 있는 150경기 기대 97.0승)」 · 옛 모양 [승, 패] 는 승-패만 · 없으면 「—」."""
    if not r:
        return "—"
    s = f"{r[0]}승 {r[1]}패"
    if len(r) < 4 or r[2] is None or not r[3]:
        return s
    if r[3] != r[0] + r[1]:
        return s + f"(시장 값 있는 {r[3]}경기 기대 {r[2]:.1f}승)"
    return s + f"(시장 기대 {r[2]:.1f}승, {r[0] - r[2]:+.1f})"


def star_out(x):
    """부상 행 → 결장이 정해진 주전(스냅 60%+ · Out·Doubtful·IR) [[이름, 포지션]] — 보드 「찬성 · 반대」 칸용."""
    out = []
    for n in N.re.split(r"(?<=\))\s*·\s*", " · ".join(str(x.get(k) or "") for k in ("out", "doubtful") if x.get(k))):
        m = N.re.match(r"^(.+?)\((\w+)[^)]*★스냅", n.strip())
        if m:
            out.append([m.group(1).strip(), m.group(2)])
    return out


def week_axes(week, write=True, record=True):
    """그 주 경기별 {「A@H」: {팀: {scores, full, mat, miss, lost}, p_axis, p_mkt, up, rec}} → data/<시즌>-wNN/axes.json. 모델 파일이 없으면 {}."""
    if week in _LIVE:
        return _LIVE[week]
    m = model()
    if not m.get("base") or not m.get("w"):
        return {}
    import adv_players as AP
    base, wd = m["base"], N.week_dir(week)
    hv = TH.week_values(week)
    inj = {r["team"]: r for r in N.rd(os.path.join(wd, "injuries.csv"))}
    ol = ol_table(N.SEASON); X, XP = extra_tables(N.SEASON), extra_tables(N.SEASON - 1)
    try:
        rec = season_record() if record else {}
    except Exception:
        rec = {}
    kept = load_week(week) if write else {}
    out = {}
    for g in N.rd(os.path.join(wd, "games.csv")):
        a, h = g["away"], g["home"]; gk = f"{a}@{h}"; o = {}
        if gk in kept and _started(g):      # 시작한 경기는 킥오프 전 마지막 값 그대로(부상 보고는 경기 뒤 다음 주 것으로 바뀐다)
            out[gk] = kept[gk]
            continue
        for t in (a, h):
            hx = (hv.get(gk) or {}).get(t) or {}
            absent = [n for n, _ in TH.absent_sources(inj.get(t, {}), AP.reserve_players(t))]

            def plays(kind, nm, absent=absent):
                return not any(N._same_person(nm, f) or N._same_person(f, nm) or N._norm_name(nm) == N._norm_name(f) for f in absent)
            mat = {k: v for k, v in (hx.get("mat") or {}).items() if k != "ol"}
            lost = []
            sh = ol_share(ol, t, week, plays, lost)
            if sh is not None:
                mat["olsh"] = round(sh, 4)
            for key, K in (("rund", K_RD), ("st", K_ST)):
                v = team_rate(X.get(key), XP.get(key), t, week, K)
                if v is not None:
                    mat[key] = round(v, 4)
            sc, _ = scores(base, mat)
            fmat = dict(mat, olsh=1.0) if "olsh" in mat else dict(mat)
            full, _ = scores(base, fmat)
            hs, hf = hx.get("scores") or {}, hx.get("full") or {}
            for ax, hn in HEX.items():      # 육각형과 같은 축은 육각형 값 그대로(패스 수비 상한 포함)
                if hs.get(hn) is not None:
                    sc[ax] = hs[hn]
                if hf.get(hn) is not None:
                    full[ax] = hf[hn]
            o[t] = {"scores": {ax: (50 if sc[ax] is None else sc[ax]) for ax in AXES}, "full": {ax: (50 if full[ax] is None else full[ax]) for ax in AXES},
                    "mat": mat, "miss": [ax for ax in AXES if sc[ax] is None], "lost": [[nm, round(v)] for nm, v in lost[:4]],
                    "out": star_out(inj.get(t, {})), "bkqb": (inj.get(t, {}).get("expected_qb") or "") if inj.get(t, {}).get("qb_flag") else ""}
        x = xvec(o[h]["scores"], o[a]["scores"])
        pm = novig(g.get("ml_home"), g.get("ml_away"))
        o["p_axis"] = round(predict(m["w"], x), 4); o["p_mkt"] = None if pm is None else round(pm, 4)
        o["up"] = {t: sum(1 for ax in AXES if o[t]["scores"][ax] > o[u]["scores"][ax]) for t, u in ((a, h), (h, a))}
        o["rec"] = rec
        out[gk] = o
    if write:
        _dump(out, os.path.join(wd, "axes.json"))
    _LIVE[week] = out
    return out


def load_week(week):
    """보드용 — 주차 폴더의 axes.json 을 읽기만 한다(다시 계산하지 않는다). 없으면 {}."""
    p = os.path.join(N.week_dir(week), "axes.json")
    try:
        return json.load(io.open(p, encoding="utf-8")) if os.path.exists(p) else {}
    except Exception:
        return {}


def _pc(p, a, h):
    """홈 확률 → 「팀 NN%」(앞선 팀 기준)."""
    return f"{h} {round(100 * p)}%" if p >= 0.5 else f"{a} {round(100 * (1 - p))}%"


def head_text(a, h, v):
    """「축 8개만으로 계산하면 DET 71% · 시장 DET 77% · 차 6%p(축은 시장보다 NYG 쪽)」 — 시장 값이 없으면 축 값만."""
    pa, pm = v["p_axis"], v.get("p_mkt")
    s = f"축 8개만으로 계산하면 {_pc(pa, a, h)}"
    if pm is None:
        return s + " · 시장 값 없음"
    d = round(100 * pa) - round(100 * pm)
    side = "차 없음" if d == 0 else f"차 {abs(d)}%p(축은 시장보다 {h if d > 0 else a} 쪽)"
    return s + f" · 시장 {_pc(pm, a, h)} · {side}"


def side_text(a, h, v):
    """「시장 승자 DET 쪽 축 7개 · 반대 축 1개(패스 수비 NYG +14)」 — 시장 값이 없거나 반반이면 「높은 축 수 A n개 / H n개」."""
    pm = v.get("p_mkt")
    sa, sh = v[a]["scores"], v[h]["scores"]
    if pm is None or abs(pm - 0.5) < 1e-9:
        return f"높은 축 수 {a} {sum(1 for ax in AXES if sa[ax] > sh[ax])}개 / {h} {sum(1 for ax in AXES if sh[ax] > sa[ax])}개"
    fav, dog = (h, a) if pm > 0.5 else (a, h)
    sf, sd = v[fav]["scores"], v[dog]["scores"]
    on = sum(1 for ax in AXES if sf[ax] > sd[ax])
    off = [f"{ax} {dog} +{sd[ax] - sf[ax]}" for ax in AXES if sd[ax] > sf[ax]]
    even = len(AXES) - on - len(off)
    return f"시장 승자 {fav} 쪽 축 {on}개 · 반대 축 {len(off)}개" + (f"({' · '.join(off)})" if off else "") + (f" · 같음 {even}개" if even else "")


def hist_note():
    """역사 한 줄(모델 파일의 검정 요약)."""
    hs = (model() or {}).get("hist") or {}
    c = hs.get("c1") or {}
    if not c:
        return ""
    return (f"역사 {hs['eval'][0]}~{hs['eval'][1]} {hs['n']}경기: 축과 시장이 5%p 넘게 어긋난 {c['n']}경기에서 축 쪽 팀은 {c['w']}승 {c['l']}패 — 시장 기대보다 {100 * c['resid']:+.1f}%p"
            f"(+ 시즌 {c['plus']}/{hs['c1_seasons']}) → 사전 등록 판정 「{hs['verdict']}」")


def digest_lines(a, h, week):
    """다이제스트 경기 절 「- 🧭 축 비교」 블록(값만 · 예측 확률·★·판단 근거 아님) — 📊 스탯 비교와 같은 모양(머리 줄 → 빈 줄 → 표 → 빈 줄 → ↳ 줄). 발행문 「축 비교」 표가 이 표를 그대로 쓴다."""
    v = (week_axes(week) or {}).get(f"{a}@{h}")
    if not v:
        return ["- 🧭 축 비교: 계산 불가(모델 파일 없음)"]
    sa, sh, rec = v[a]["scores"], v[h]["scores"], v.get("rec") or {}
    hs = (model() or {}).get("hist") or {}
    hax, ev = hs.get("axes") or {}, hs.get("eval") or ["", ""]
    L = [f"- 🧭 **축 비교(이번 주에 뛰는 선수만 · 점수 0~100 · 50 = 리그 평균 · 값만 — 예측 확률·★·판단 근거 아님)**: {head_text(a, h, v)} · {side_text(a, h, v)}", "",
         f"| 축 | 뜻 | {a} | {h} | 어느 쪽 | 올 시즌 이 축이 가리킨 팀 | 역사 {ev[0]}~{ev[1]} 승률(시장 기대) |", "|---|---|---|---|---|---|---|"]
    for ax in AXES:
        d = sh[ax] - sa[ax]
        w = "같음" if d == 0 else f"{h if d > 0 else a} +{abs(d)}"
        r, x = rec.get(ax), hax.get(ax) or {}
        miss = lambda t: "(자료 없음 → 50)" if ax in v[t].get("miss", []) else ""
        hc = f"{100 * x['rate']:.1f}%({100 * x['exp']:.1f}%)" if x.get("rate") is not None and x.get("exp") is not None else "—"
        L.append(f"| {ax} | {PLAIN[ax]} | {sa[ax]}{miss(a)} | {sh[ax]}{miss(h)} | {w} | {rec_text(r)} | {hc} |")
    val = lambda t, k: FMT[k].format(v[t]["mat"][k]) if k in v[t]["mat"] else "—"
    L += ["", "  ↳ 실제 값(" + a + " / " + h + "): " + " · ".join(f"{LAB[k]} {val(a, k)} / {val(h, k)}" for ax in AXES for k, _ in MATS[ax])]
    loss = [f"{t} {ax} −{v[t]['full'][ax] - v[t]['scores'][ax]}(전원 가용이면 {v[t]['full'][ax]})" for t in (a, h) for ax in AXES if v[t]["full"][ax] - v[t]["scores"][ax] >= 5]
    lost = [f"{t} " + ", ".join(f"{nm}({n}스냅)" for nm, n in v[t]["lost"]) for t in (a, h) if v[t].get("lost")]
    L.append("  ↳ 결장으로 깎인 축: " + (" · ".join(loss) if loss else "없음") + (" · 빠지는 공격 라인(최근 3경기 스냅): " + " / ".join(lost) if lost else ""))
    hn = hist_note()
    L += ["  ↳ 읽는 법: 「올 시즌 이 축이 가리킨 팀」 = 그 축 점수가 15점 이상 앞선 팀의 올 시즌 승-패(끝난 경기 · 실제로 뛴 선수 기준) · 괄호의 「시장 기대」 = 그 경기들의 마감 시장 확률을 더한 승수와 실제 승수의 차 · "
          "「역사」 칸 = 같은 조건의 승률과 그 경기들의 시장 기대 승률 — 실제와 시장 기대가 비슷하면 시장이 이미 아는 값이다 · "
          "축 확률은 축 점수 차만으로 낸 값이고 시장을 대신하지 않는다" + (f" · {hn}" if hn else ""), ""]
    return L


def pros_cons(A, H, pick, v):
    """축 막대 아래 「찬성 · 반대」 두 칸(2026-12-30 Paul 「보드에 축나오는곳에 반대 찬성의견에 들어가도록 했음좋겠음」 → 「NFL도 못했던작업 밤사이에하자」 · 값만 — 확률·★·판단 불변).
    찬성 = 픽 팀이 앞선 축 + 상대 결장 · 반대 = 상대가 앞선 축 + 픽 팀 결장. 결장 = 깎인 축(전원 가용 → 지금 · 5점 이상) · 백업 쿼터백 선발 · 결장이 정해진 주전. 모양은 board_match 의 .pcs."""
    if pick not in (A, H):
        return ""
    opp = H if pick == A else A
    sc = {t: v[t]["scores"] for t in (A, H)}
    pct = lambda ph: round(100 * (ph if pick == H else 1 - ph))
    w = (model() or {}).get("w")

    def hurt(t):
        f, li = v[t].get("full") or sc[t], []
        cut = [f"{ax} {f[ax]} → {sc[t][ax]}".replace(" ", "\u00a0") for ax in AXES if f[ax] - sc[t][ax] >= 5]
        if cut:
            p = ""
            if w:
                g = pct(predict(w, xvec(f if t == H else sc[H], f if t == A else sc[A]))); n = pct(predict(w, xvec(sc[H], sc[A])))
                p = f" · 축만으로 본 {pick} 확률 {g}%\u00a0→\u00a0{n}%" if g != n else ""
            li.append((f"{t} 결장으로 깎인 축", " · ".join(cut) + p))
        if v[t].get("bkqb"):
            li.append((f"{t} 백업 쿼터백 선발", v[t]["bkqb"]))
        if v[t].get("out"):
            li.append((f"{t} 주전 결장 {len(v[t]['out'])}명", " · ".join(f"{nm}({ps})" for nm, ps in v[t]["out"])))
        return li
    box = ""
    for cls, lab, t, o in ((" for", "찬성", pick, opp), ("", "반대", opp, pick)):
        up = sorted(((sc[t][ax] - sc[o][ax], ax) for ax in AXES if sc[t][ax] > sc[o][ax]), key=lambda x: -x[0])
        li = [(f"앞선 축 {len(up)}개", " · ".join(f"{ax} +{d}".replace(" ", "\u00a0") for d, ax in up))] if up else [("앞선 축 없음", "")]
        box += (f'<div class="pcb{cls}"><b class="pch">{lab}<small>{esc(t)} 쪽</small></b><ul>'
                + "".join(f"<li><b>{esc(x)}</b>{f'<small>{esc(y)}</small>' if y else ''}</li>" for x, y in li + hurt(o)) + "</ul></div>")
    return f'<div class="pcs">{box}<p class="pcn">결장 선수는 위 축 점수에서 이미 빠져 있다(화살표 = 전원 가용일 때 → 지금). 확률·별·판단은 바꾸지 않는다.</p></div>'


def board_html(A, H, pick, v):
    """보드 맨 위 「축 비교」 칸 HTML — top_board.block(…, axis=이 조각). 표 모양은 top_board.axis_html 과 같다(항목 | 원정 | 홈 | 어느 쪽 → board_match 가 막대로 그린다). 값이 없으면 ""."""
    if not v or not (v.get(A) or {}).get("scores") or not (v.get(H) or {}).get("scores"):
        return ""
    sa, sh = v[A]["scores"], v[H]["scores"]
    if not all(k in sa and k in sh for k in AXES):
        return ""
    rec, trs = v.get("rec") or {}, ""
    for k in AXES:
        a, h = sa[k], sh[k]
        w = A if a > h else H if h > a else ""
        num = lambda x, t: f'<td class="n">{"<span class=better>" + str(x) + "</span>" if w == t else x}</td>'
        r = rec.get(k)
        sub = PLAIN[k] + (f" · 올 시즌 이 축이 가리킨 팀 {rec_text(r)}" if r else "") + ("".join(f" · {t} 자료 없음(50 으로 계산)" for t in (A, H) if k in v[t].get("miss", [])))
        trs += (f'<tr><td><b>{esc(k)}</b><span class="sub2">{esc(sub)}</span></td>{num(a, A)}{num(h, H)}'
                f'<td class="w">{f"{esc(w)} +{abs(a - h)}" if w else "같음"}</td></tr>')
    th = lambda t, side: f'<th class="n">{side} <b{" class=pkw" if t == pick else ""}>{esc(t)}</b></th>'
    return (f'<p class="axs">{esc(head_text(A, H, v))}</p>'
            f'<p class="axs">{esc(side_text(A, H, v))}</p>'
            f'<div class="bt"><table><thead><tr><th>항목</th>{th(A, "원정")}{th(H, "홈")}<th>어느 쪽</th></tr></thead><tbody>{trs}</tbody></table></div>'
            f'{pros_cons(A, H, pick, v)}'
            '<p class="axc">0~100 · 50 = 리그 평균 · 이번 주에 뛰는 선수만 · 축 확률은 축 점수 차만으로 낸 값(예측 확률·★·판단 근거 아님)</p>')


def board_axis(week, A, H, pick=""):
    """nfl_board 용 한 줄 — top_board.block(…, axis=AX.board_axis(주, 원정, 홈, 픽 팀)). 표시 시작 주 전이거나 값이 없으면 None(종전 육각형 여섯 항목이 그대로 나온다)."""
    try:
        return (board_html(A, H, pick, load_week(week).get(f"{A}@{H}")) or None) if active(week) else None
    except Exception:
        return None


LEGEND = ('<div><b>축 비교 · 선수 프롭</b>(펼친 줄 맨 위) — 왼쪽은 두 팀을 축 8개로 견준 점수(0~100 · 50 = 리그 평균 · 이번 주에 뛰는 선수만)이고, 「어느 쪽」은 점수가 높은 팀과 점수 차예요. '
          '맨 윗줄 「축 8개만으로 계산하면」 은 축 점수 차만으로 낸 이길 확률이고 시장 확률을 옆에 적어요. QB·리시버·러시·QB 압박·패스 수비는 아래 육각형과 같은 값이고, '
          'QB 보호는 공격 라인 스냅 가운데 이번 주에 뛰는 선수 몫으로 계산해 육각형의 패스 보호와 숫자가 다를 수 있어요. 러시 수비·스페셜팀은 팀 단위 값이에요. '
          '축 이름 아래 「올 시즌 이 축이 가리킨 팀」 은 그 축 점수가 15점 이상 앞선 팀의 올 시즌 승-패이고, 괄호의 「시장 기대」 는 그 경기들에서 시장이 본 승수예요 — 둘이 비슷하면 시장이 이미 아는 값이에요. '
          '막대 아래 「찬성 · 반대」 는 이길 팀으로 본 팀 쪽이 앞선 축과 상대 결장(찬성), 상대가 앞선 축과 그 팀 결장(반대)이에요 — 결장 선수는 축 점수에서 이미 빠져 있어요. '
          '오른쪽은 이길 팀으로 본 팀 선수마다 폴리마켓에 실제로 있는 줄 가운데 가장 낮은 것과 사는 값, 그 줄을 최근 12경기에서 넘긴 횟수와 평균이에요. '
          '우리 바닥선(최근 12경기에서 늘 넘긴 낮은 기준)은 폴리마켓에 거의 없어서 참고로만 작게 적고, 결과는 폴리마켓 줄을 넘겼는지로 적어요. '
          '둘 다 값만 보여 줘요(예측 확률·★·판단 근거 아님).</div>')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--build", action="store_true"); ap.add_argument("--season", type=int); ap.add_argument("--force", action="store_true")
    ap.add_argument("--backtest", action="store_true"); ap.add_argument("--week", type=int); ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    if a.build:
        for s in ([a.season] if a.season else range(TRAIN_FROM, N.SEASON + 1)):
            rows = season_rows(s, force=a.force)
            print(f"  {s}: {len(rows)}경기")
    if a.backtest:
        backtest()
    if a.week:
        for gk, v in week_axes(a.week, write=not a.dry).items():
            t1, t2 = gk.split("@")
            print(f"## {gk}\n" + "\n".join(digest_lines(t1, t2, a.week)))


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    main()

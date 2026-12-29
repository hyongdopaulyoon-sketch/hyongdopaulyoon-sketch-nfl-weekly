"""NFL 주간 수집·모델·다이제스트 (2026-09-28 Paul 결정: 스프레드+총점 · 별도 레포 · 무료 데이터 · 이번 주부터).

데이터(전부 무료·키 없음):
  · ESPN 공개 스코어보드 — 주간 일정·상태·점수·DraftKings 스프레드/총점/ML·날씨·실내 여부
  · nflverse(GitHub releases) — schedules(휴식일·예상 QB·지붕·마감 라인) · play_by_play(EPA) · injuries(주간 부상 보고) · depth_charts(QB1)

단계: sources → ratings → slate → injuries → model → digest   (results 는 채점용, picks.py 가 부른다)
사용: python nfl_pull.py --week 4 [--phase 이름] [--force]
출력: data/2026-wNN/  games.csv · injuries.csv · model.csv · DIGEST.md   /  data/ratings.csv(시즌 공통)

MLB 에서 가져온 교훈을 처음부터 박는다 — 표본이 1/9 이라 축 가중치 실측은 불가능: 점수는 「모델 − 시장」 하나,
시장과 같은 의견(|엣지| 작음)은 비집행(MLB C19-12), 값이 대체·얇음(※)이면 후보 제외(MLB D13-8), 리스크는 값만 적고 단정 금지.
"""
import argparse
import csv
import gzip
import io
import json
import math
import os
import re
import sys
import time
import urllib.request
from collections import defaultdict
from datetime import datetime, timedelta

SEASON = 2026
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
CACHE = os.path.join(DATA, "cache")
NFLVERSE = "https://github.com/nflverse/nflverse-data/releases/download/"
ESPN = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard"
ESPN2NV = {"WSH": "WAS", "LAR": "LA"}          # ESPN 약칭 → nflverse 약칭(정본은 nflverse)
NV2ESPN = {v: k for k, v in ESPN2NV.items()}

# ── 모델 상수(N 규칙 — 다이제스트 헤더에 그대로 실린다) ──
PLAYS = 62.0          # 팀당 경기 공격 플레이 수(EPA/플레이 → 점수 환산)
HFA = 1.5             # 홈 이점(점) — 2020년대 실측 1.5~2.0
PRIOR_PLAYS = 600.0   # 전 시즌 사전확률 가중(플레이 수 환산 ≈ 10경기)
PRIOR_SHRINK = 0.7    # 전 시즌 값은 30% 0 쪽으로 회귀(연도 간 상관)
DECAY = 0.90          # 주차 감쇠(최근 주 1.0, 한 주 전 0.9 …)
SD_MARGIN = 13.0      # 마진 잔차 표준편차(스프레드 커버 확률)
SD_TOTAL = 10.5       # 총점 잔차 표준편차
QB_ADJ = 4.5          # 예상 선발 QB 가 시즌 주전과 다르면 −4.5점(표시·판정 둘 다)
EDGE_SPREAD = (2.0, 3.5)   # (참고, 후보) 문턱 — 그 밑은 「시장 동조 — 비집행」
EDGE_TOTAL = (3.0, 5.0)
THIN_PLAYS = 150      # 2026 플레이 수가 이 밑이면 ※(값 얇음 — 후보 제외)
AS_OF_WEEK = None     # 2026-10-11 누수 차단: 주 N 작업 중엔 주 N 이상의 플레이·결과를 쓰지 않는다(main 이 --week 로 설정). None 이면 전부 사용


def _asof_ok(week_value):
    """pbp/games 행의 week 가 AS_OF_WEEK 보다 앞이면 True(AS_OF_WEEK 미설정이면 항상 True)."""
    try:
        return AS_OF_WEEK is None or int(week_value) < AS_OF_WEEK
    except (TypeError, ValueError):
        return True


# ───────────────────────── 공용 ─────────────────────────
def log(msg):
    print(msg, flush=True)


def fetch(url, path, max_age_h=6, force=False):
    """URL → path 캐시. max_age_h 시간 안이면 재사용. 실패해도 옛 캐시가 있으면 그것을 쓴다."""
    if os.path.exists(path) and not force and (time.time() - os.path.getmtime(path)) < max_age_h * 3600:
        return path
    try:
        req = urllib.request.Request(url)      # UA 는 urllib 기본값 — ESPN 이 다른 UA 문자열에 403 을 준다(2026-09-28 실측)
        with urllib.request.urlopen(req, timeout=60) as r:
            data = r.read()
        tmp = path + ".tmp"
        with open(tmp, "wb") as f:
            f.write(data)
        os.replace(tmp, path)
        log(f"  fetched {os.path.basename(path)} ({len(data):,} bytes)")
    except Exception as e:
        if os.path.exists(path):
            log(f"  ⚠️ fetch 실패({type(e).__name__}) — 캐시 사용: {os.path.basename(path)}")
        else:
            raise
    return path


def ml_show(g, wd):
    """다이제스트 시장 줄의 ML 표시 값 (원정, 홈, 꼬리). 끝난 경기는 ESPN 이 배당을 빼므로 closing.csv 마감 값으로 채운다
    (2026-12-24 — HOU@PHI 가 「ML HOU ? / PHI ?」로 나옴). 표시 전용 — games.csv·예측·픽 계산은 건드리지 않는다."""
    g2, tail = price_fill(g, wd)
    return g2.get("ml_away") or "?", g2.get("ml_home") or "?", tail


def _started(g):
    k = str(g.get("kickoff_utc") or "")
    return g.get("status") in ("STATUS_FINAL", "STATUS_IN_PROGRESS") or (bool(k) and k[:16] <= time.strftime("%Y-%m-%dT%H:%M", time.gmtime()))


def price_fill(g, wd):
    """(표시용 사본, 꼬리) — 시작·종료 경기는 ESPN 이 배당을 빼 games.csv 가격 칸이 빈다. closing.csv 마감 값 → 없으면(진행 중)
    line_history.csv 의 마지막 값 있는 판(= 킥오프 전 마지막 수집)으로 채운다(2026-12-25 수집 세션 제보 — GB@CHI 진행 중 판에서 🔮·ML·🧱 가 사라짐).
    표시 전용 — games.csv·예측 기록·픽 계산은 건드리지 않는다. 가격이 있거나 채울 값이 없으면 (g 그대로, "")."""
    if g.get("ml_away") and g.get("ml_home"):
        return g, ""
    key = f'{g.get("away")}@{g.get("home")}'
    c = next((x for x in rd(os.path.join(wd, "closing.csv")) if x.get("game") == key and x.get("ml_away") and x.get("ml_home")), None)
    tail = "(마감)"
    if not c and _started(g):
        c = next((x for x in reversed(rd(os.path.join(wd, "line_history.csv"))) if x.get("game") == key and x.get("ml_away") and x.get("ml_home")), None)
        tail = f'(킥오프 전 마지막 판 {c.get("pulled_at", "")})' if c else ""
    if not c:
        return g, ""
    return dict(g, **{k: g.get(k) or c.get(k, "") for k in ("spread_home", "total", "ml_away", "ml_home")}), tail


def rd(path):
    if not os.path.exists(path):
        return []
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rt", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def wcsv(path, hdr, rows):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f); w.writerow(hdr); w.writerows(rows)
    os.replace(path + ".tmp", path)
    log(f"  wrote {os.path.relpath(path, ROOT)} ({len(rows)} rows)")


def fnum(x):
    try:
        return float(str(x).strip())
    except (TypeError, ValueError):
        return None


def norm_cdf(z):
    return 0.5 * (1.0 + math.erf(z / math.sqrt(2.0)))


def utc_to_et(iso):
    """ESPN UTC('2026-10-02T00:15Z') → (ET datetime, PT datetime). 서머타임은 11월 첫 일요일 02:00 까지."""
    d = datetime.strptime(iso[:16], "%Y-%m-%dT%H:%M")
    yr = d.year
    nov1 = datetime(yr, 11, 1)
    dst_end = nov1 + timedelta(days=(6 - nov1.weekday()) % 7)   # 11월 첫 일요일
    mar = datetime(yr, 3, 8)
    dst_start = mar + timedelta(days=(6 - mar.weekday()) % 7)   # 3월 둘째 일요일
    off = 4 if dst_start + timedelta(hours=7) <= d < dst_end + timedelta(hours=6) else 5
    et = d - timedelta(hours=off)
    return et, et - timedelta(hours=3)


def week_dir(week):
    p = os.path.join(DATA, f"{SEASON}-w{int(week):02d}")
    os.makedirs(p, exist_ok=True)
    return p


# ───────────────────────── 단계 ─────────────────────────
def ph_sources(week, force=False):
    """nflverse 원본 5개 + ESPN 스코어보드(주간) 캐시."""
    os.makedirs(CACHE, exist_ok=True)
    fetch(NFLVERSE + "schedules/games.csv", os.path.join(CACHE, "games.csv"), 6, force)
    fetch(NFLVERSE + f"injuries/injuries_{SEASON}.csv", os.path.join(CACHE, f"injuries_{SEASON}.csv"), 6, force)
    fetch(NFLVERSE + f"depth_charts/depth_charts_{SEASON}.csv", os.path.join(CACHE, f"depth_charts_{SEASON}.csv"), 24, force)
    fetch(NFLVERSE + f"pbp/play_by_play_{SEASON}.csv.gz", os.path.join(CACHE, f"play_by_play_{SEASON}.csv.gz"), 12, force)
    fetch(NFLVERSE + f"pbp/play_by_play_{SEASON - 1}.csv.gz", os.path.join(CACHE, f"play_by_play_{SEASON - 1}.csv.gz"), 24 * 30, force)
    fetch(f"{ESPN}?week={week}&seasontype=2&dates={SEASON}", os.path.join(week_dir(week), "espn_scoreboard.json"), 0.5, force)
    # 고급 데이터(2026-10-01 — 다이제스트 서술 전용, 점수·등급엔 안 씀): 스냅 비율 · PFR 압박 · NGS QB
    for sub, name, age in (("snap_counts", f"snap_counts_{SEASON}.csv", 12),
                           ("pfr_advstats", f"advstats_week_def_{SEASON}.csv", 12), ("pfr_advstats", f"advstats_week_pass_{SEASON}.csv", 12),
                           ("pfr_advstats", f"advstats_week_def_{SEASON - 1}.csv", 24 * 30), ("pfr_advstats", f"advstats_week_pass_{SEASON - 1}.csv", 24 * 30),
                           ("nextgen_stats", "ngs_passing.csv.gz", 12), ("ftn_charting", f"ftn_charting_{SEASON}.csv", 12)):
        fetch(NFLVERSE + f"{sub}/{name}", os.path.join(CACHE, name), age, force)
    import adv_players as AP   # 2026-10-10 Paul 「넣어」 — PFR rec/rush · NGS receiving/rushing 미러(서술 전용)
    AP.fetch_all(force)


def _team_week_epa(pbp_path, season):
    """{(team, week): {off_epa, off_n, off_pass_epa, off_pass_n, off_rush_epa, off_rush_n, def_…}} — 정규시즌, 런/패스 플레이만."""
    acc = defaultdict(lambda: defaultdict(float))
    for r in rd(pbp_path):
        if r.get("season_type", "REG") != "REG" or r.get("play_type") not in ("pass", "run"):
            continue
        e = fnum(r.get("epa"))
        if e is None or not r.get("posteam") or not r.get("defteam"):
            continue
        wk = int(r["week"]); kind = "pass" if r["play_type"] == "pass" else "rush"
        if season == SEASON and not _asof_ok(wk):
            continue
        o = acc[(r["posteam"], wk)]; d = acc[(r["defteam"], wk)]
        o["off_epa"] += e; o["off_n"] += 1; o[f"off_{kind}_epa"] += e; o[f"off_{kind}_n"] += 1
        d["def_epa"] += e; d["def_n"] += 1; d[f"def_{kind}_epa"] += e; d[f"def_{kind}_n"] += 1
    return acc


def ph_ratings(week, force=False):
    """EPA/플레이 팀 레이팅 — 2026 주차 감쇠 가중 + 2025 사전확률(회귀). data/ratings.csv"""
    out = os.path.join(DATA, "ratings.csv")
    cur = _team_week_epa(os.path.join(CACHE, f"play_by_play_{SEASON}.csv.gz"), SEASON)
    prev = _team_week_epa(os.path.join(CACHE, f"play_by_play_{SEASON - 1}.csv.gz"), SEASON - 1)
    teams = sorted({t for t, _ in cur} | {t for t, _ in prev})
    last_wk = max((w for _, w in cur), default=0)
    games = [g for g in rd(os.path.join(CACHE, "games.csv")) if g["season"] == str(SEASON) and g["game_type"] == "REG" and g.get("home_score") and _asof_ok(g.get("week"))]
    pts = defaultdict(lambda: [0.0, 0.0, 0])   # for, against, games
    for g in games:
        hs, as_ = fnum(g["home_score"]), fnum(g["away_score"])
        if hs is None or as_ is None:
            continue
        pts[g["home_team"]][0] += hs; pts[g["home_team"]][1] += as_; pts[g["home_team"]][2] += 1
        pts[g["away_team"]][0] += as_; pts[g["away_team"]][1] += hs; pts[g["away_team"]][2] += 1
    rows = []
    for t in teams:
        r = {"team": t}
        for side in ("off", "def"):
            for kind in ("", "_pass", "_rush"):
                k_epa, k_n = f"{side}{kind}_epa", f"{side}{kind}_n"
                s = n = 0.0
                for (tt, wk), v in cur.items():
                    if tt == t and v.get(k_n):
                        w = DECAY ** max(0, last_wk - wk)
                        s += w * v[k_epa]; n += w * v[k_n]
                ps = pn = 0.0
                for (tt, wk), v in prev.items():
                    if tt == t and v.get(k_n):
                        ps += v[k_epa]; pn += v[k_n]
                prior = PRIOR_SHRINK * (ps / pn) if pn else 0.0
                r[f"{side}{kind}"] = round((s + prior * PRIOR_PLAYS) / (n + PRIOR_PLAYS), 4)
                if kind == "":
                    r[f"{side}_plays_{SEASON}"] = int(sum(v.get(k_n, 0) for (tt, wk), v in cur.items() if tt == t))
        gp = pts[t][2]
        r["gp"] = gp; r["pf_pg"] = round(pts[t][0] / gp, 1) if gp else ""; r["pa_pg"] = round(pts[t][1] / gp, 1) if gp else ""
        r["net_pts_per_game"] = round(PLAYS * (r["off"] - r["def"]), 1)     # 평균 상대 기준 기대 마진(홈 이점 제외)
        rows.append(r)
    hdr = ["team", "off", "off_pass", "off_rush", "def", "def_pass", "def_rush", f"off_plays_{SEASON}", f"def_plays_{SEASON}", "gp", "pf_pg", "pa_pg", "net_pts_per_game"]
    wcsv(out, hdr, [[r.get(h, "") for h in hdr] for r in rows])
    return rows


def _wx_text(wx):
    """ESPN 날씨 문구. 2026-11-22(보드 제보 · 11주차 MIA@BUF 「1 61°F」): ESPN 이 displayValue 와 conditionId 를 뒤바꿔 보내는 경기가 있다
    (displayValue "1" · conditionId "Sunny"). 글자가 있는 쪽을 쓰고, 둘 다 숫자뿐이면 빈칸(= 「예보 없음」)."""
    for k in ("displayValue", "conditionId"):
        v = str((wx or {}).get(k) or "").strip()
        if re.search(r"[A-Za-z]", v):
            return v
    return ""


def _parse_spread(details, home_abbr):
    """ESPN 'PIT -3' → 홈 기준 스프레드(홈이 3점 페이버릿이면 -3.0). 못 읽으면 None."""
    m = re.match(r"([A-Z]{2,3}) ([+-]?[\d.]+)", str(details or ""))
    if not m:
        return None
    fav, pts = m.group(1), float(m.group(2))
    fav = ESPN2NV.get(fav, fav)
    return pts if fav == home_abbr else -pts


PRICE_COLS = ["sp_home_odds", "sp_away_odds", "over_odds", "under_odds", "open_spread_home", "open_sp_home_odds", "open_sp_away_odds",
              "open_total", "open_over_odds", "open_under_odds", "open_ml_away", "open_ml_home"]


def _espn_prices(odds):
    """ESPN odds 블록(스코어보드 odds[0] 또는 summary pickcenter[0]) → 양쪽 배당·개장 값(2026-10-04 가격 블록).
    스프레드 라인은 홈 기준(홈 +2.5 = 홈 언더독). 값이 없으면 빈칸."""
    def g(*path):
        x = odds or {}
        for k in path:
            x = (x or {}).get(k) if isinstance(x, dict) else None
        return x if x not in (None, "") else ""
    num = lambda v: str(v).lstrip("ou") if v != "" else ""
    return {"sp_home_line": g("pointSpread", "home", "close", "line"), "sp_home_odds": g("pointSpread", "home", "close", "odds"),
            "sp_away_odds": g("pointSpread", "away", "close", "odds"),
            "total_line": num(g("total", "over", "close", "line")), "over_odds": g("total", "over", "close", "odds"), "under_odds": g("total", "under", "close", "odds"),
            "ml_away": g("moneyline", "away", "close", "odds"), "ml_home": g("moneyline", "home", "close", "odds"),
            "open_spread_home": g("pointSpread", "home", "open", "line"), "open_sp_home_odds": g("pointSpread", "home", "open", "odds"),
            "open_sp_away_odds": g("pointSpread", "away", "open", "odds"), "open_total": num(g("total", "over", "open", "line")),
            "open_over_odds": g("total", "over", "open", "odds"), "open_under_odds": g("total", "under", "open", "odds"),
            "open_ml_away": g("moneyline", "away", "open", "odds"), "open_ml_home": g("moneyline", "home", "open", "odds")}


def _implied(o):
    o = fnum(o)
    if o is None or o == 0:
        return None
    return (-o / (-o + 100)) if o < 0 else (100 / (o + 100))


def _novig(o1, o2):
    p1, p2 = _implied(o1), _implied(o2)
    return (p1 / (p1 + p2), p2 / (p1 + p2)) if p1 and p2 else (None, None)


def _cents_to_us(c):
    """예측시장 가격(0~1) → 미국식 배당 문자열."""
    if c is None or not 0 < c < 1:
        return "?"
    return f"{-100 * c / (1 - c):.0f}" if c >= 0.5 else f"+{100 * (1 - c) / c:.0f}"


def _poly(g):
    """Polymarket 경기 시장(gamma 공개 API · slug nfl-{원정}-{홈}-{UTC 날짜}) → 사는 가격(ask, 0~1).
    {"ml": {팀: c}, "spread": {(팀, 라인): c}, "total": {(Over|Under, 라인): c}} — 없거나 실패하면 None. 수수료 미반영."""
    try:
        day = g["kickoff_utc"][:10]
        slug = f"nfl-{g['away'].lower()}-{g['home'].lower()}-{day}"
        path = os.path.join(week_dir_from_game(g), f"poly_{slug}.json")
        # Polymarket 은 urllib 기본 UA 에 403(ESPN 과 반대) — 이 요청에만 브라우저 UA(2026-10-04 실측)
        if not (os.path.exists(path) and time.time() - os.path.getmtime(path) < 1800):
            req = urllib.request.Request(f"https://gamma-api.polymarket.com/events?slug={slug}", headers={"User-Agent": "Mozilla/5.0"})
            data = urllib.request.urlopen(req, timeout=30).read()
            open(path + ".tmp", "wb").write(data); os.replace(path + ".tmp", path)
        ev = (json.load(open(path, encoding="utf-8")) or [None])[0]
        if not ev:
            return None
    except Exception:
        return None
    out = {"ml": {}, "spread": {}, "total": {}}
    nick = {}
    for m in ev.get("markets", []) or []:
        if m.get("sportsMarketType") == "moneyline":
            oc = json.loads(m.get("outcomes") or "[]")
            if len(oc) == 2:
                nick = {oc[0]: g["away"], oc[1]: g["home"]}
    for m in ev.get("markets", []) or []:
        if m.get("closed"):
            continue
        try:
            oc = json.loads(m.get("outcomes") or "[]"); ask0 = float(m.get("bestAsk")); bid0 = float(m.get("bestBid"))
        except (TypeError, ValueError):
            continue
        ask1 = 1 - bid0                              # 두 번째 쪽을 사는 가격
        t = m.get("sportsMarketType")
        if t == "moneyline" and len(oc) == 2:
            out["ml"][nick.get(oc[0], oc[0])] = ask0; out["ml"][nick.get(oc[1], oc[1])] = ask1
        elif t == "spreads" and len(oc) == 2 and m.get("line") is not None:
            ln = float(m["line"])
            out["spread"][(nick.get(oc[0], oc[0]), ln)] = ask0; out["spread"][(nick.get(oc[1], oc[1]), -ln)] = ask1
        elif t == "totals" and len(oc) == 2 and m.get("line") is not None:
            ln = float(m["line"])
            out["total"][(oc[0], ln)] = ask0; out["total"][(oc[1], ln)] = ask1
    return out


def _poly_lines(a, h, g):
    """💵 블록 아래 「가격 비교」 — DK 와 같은 라인의 Polymarket 사는 가격, 쪽별로 더 싼 곳."""
    pm = _poly(g)
    if not pm:
        return []
    hl, tl = fnum(g.get("spread_home")), fnum(g.get("total"))
    imp = lambda o: _implied(o)
    rows, best = [], []

    def cmp(label, dk_odds, c):
        if c is None:
            return
        us = _cents_to_us(c)
        rows.append(f"{label} {c * 100:.0f}c({us})")
        d, q = imp(dk_odds), c
        if d is not None:
            best.append(f"{label}: " + (f"Polymarket {us}" if q < d - 1e-9 else f"DK {dk_odds}" if d < q - 1e-9 else f"같음 {dk_odds}"))
    cmp(f"{a} ML", g.get("ml_away"), pm["ml"].get(a)); cmp(f"{h} ML", g.get("ml_home"), pm["ml"].get(h))
    if hl is not None:
        cmp(f"{h} {hl:+g}", g.get("sp_home_odds"), pm["spread"].get((h, hl))); cmp(f"{a} {-hl:+g}", g.get("sp_away_odds"), pm["spread"].get((a, -hl)))
    if tl is not None:
        cmp(f"Over {tl:g}", g.get("over_odds"), pm["total"].get(("Over", tl))); cmp(f"Under {tl:g}", g.get("under_odds"), pm["total"].get(("Under", tl)))
    if not rows:
        return ["    ↳ Polymarket: 같은 라인 시장 없음(다른 라인만 있음)"]
    return [f"    ↳ Polymarket(사는 가격 · 조회 {datetime.now():%H:%M} PT · 수수료 미반영): " + " · ".join(rows),
            "    ↳ 쪽별 더 좋은 가격(같은 라인): " + " · ".join(best)]


def week_dir_from_game(g):
    """경기 행 → 그 주 폴더(game_id 2026_04_… 에서 주차)."""
    try:
        return week_dir(int(str(g.get("game_id", "")).split("_")[1]))
    except Exception:
        return CACHE


def _odds_stamp(g):
    """💵 「조회」 시각 = 배당이 든 ESPN 스코어보드 파일을 실제로 받은 시각(파일 수정 시각). 2026-12-26 수집 세션 값 보고: --refresh 없이 이어 돌린 실행이
    30분 안 캐시(12:01 받은 파일)를 재사용했는데 「조회 12:15」 로 찍힘 — 실행 시각이 아니라 받은 시각을 적는다. 파일을 못 읽으면 지금 시각."""
    try:
        return datetime.fromtimestamp(os.path.getmtime(os.path.join(week_dir_from_game(g), "espn_scoreboard.json")))
    except Exception:
        return datetime.now()


def _price_block(a, h, g, hist):
    """💵 가격 — DK 양쪽 배당 · 무비그 확률 · 손익분기 · 개장 → 지금 · 라인 이력(시각별). 서술·기록용(판단 근거는 발행 규칙대로)."""
    if not g.get("sp_home_odds") and not g.get("ml_home"):
        return []
    hl = fnum(g.get("spread_home"))
    pct = lambda v: f"{100 * v:.1f}%" if v is not None else "—"
    sh, sa = _novig(g.get("sp_home_odds"), g.get("sp_away_odds"))
    po, pu = _novig(g.get("over_odds"), g.get("under_odds"))
    ma, mh = _novig(g.get("ml_away"), g.get("ml_home"))
    L = []
    if hl is not None:
        L.append(f"- 💵 가격(DK · 조회 {_odds_stamp(g):%m-%d %H:%M} PT): 스프레드 {h} {hl:+g} {g.get('sp_home_odds') or '?'} / {a} {-hl:+g} {g.get('sp_away_odds') or '?'}"
                 f" · 총점 {g.get('total')} O {g.get('over_odds') or '?'} / U {g.get('under_odds') or '?'} · ML {a} {g.get('ml_away') or '?'} / {h} {g.get('ml_home') or '?'}")
        L.append(f"    ↳ 무비그 확률(수수료 뺀 시장 확률): {h} 커버 {pct(sh)} / {a} 커버 {pct(sa)} · Over {pct(po)} / Under {pct(pu)} · 승리 {a} {pct(ma)} / {h} {pct(mh)}")
        be = lambda o: pct(_implied(o))
        L.append(f"    ↳ 손익분기(지금 배당으로 이만큼 맞혀야 본전): {h} {hl:+g} {be(g.get('sp_home_odds'))} · {a} {-hl:+g} {be(g.get('sp_away_odds'))} · "
                 f"Over {be(g.get('over_odds'))} · Under {be(g.get('under_odds'))} · {a} ML {be(g.get('ml_away'))} · {h} ML {be(g.get('ml_home'))}")
        if g.get("open_spread_home") or g.get("open_total"):
            L.append(f"    ↳ 개장 → 지금: 스프레드 {h} {g.get('open_spread_home') or '?'}({g.get('open_sp_home_odds') or '?'}) → {hl:+g}({g.get('sp_home_odds') or '?'})"
                     f" · 총점 {g.get('open_total') or '?'}(O {g.get('open_over_odds') or '?'}) → {g.get('total')}(O {g.get('over_odds') or '?'})"
                     f" · ML {h} {g.get('open_ml_home') or '?'} → {g.get('ml_home') or '?'} · 주의: 올해 ESPN 개장값은 이번 주가 아니라 훨씬 앞서 걸린 값으로 보임(12/27 재점검)")
    L += _poly_lines(a, h, g)
    pts = [x for x in hist if x.get("sp_home_odds")]
    if pts:
        pick = [pts[0]] + pts[1:-1][-3:] + ([pts[-1]] if len(pts) > 1 else [])
        L.append("    ↳ 라인 이력(우리 조회 시각): " + " | ".join(
            f"{x['pulled_at']} {h} {x['spread_home']}({x.get('sp_home_odds') or '?'}) · 총점 {x['total']}(O {x.get('over_odds') or '?'})" for x in pick))
    return L


TEAM_KR = {"ARI": "애리조나 카디널스", "ATL": "애틀랜타 팰컨스", "BAL": "볼티모어 레이븐스", "BUF": "버펄로 빌스", "CAR": "캐롤라이나 팬서스",
           "CHI": "시카고 베어스", "CIN": "신시내티 벵골스", "CLE": "클리블랜드 브라운스", "DAL": "댈러스 카우보이스", "DEN": "덴버 브롱코스",
           "DET": "디트로이트 라이언스", "GB": "그린베이 패커스", "HOU": "휴스턴 텍선스", "IND": "인디애나폴리스 콜츠", "JAX": "잭슨빌 재규어스",
           "KC": "캔자스시티 치프스", "LV": "라스베이거스 레이더스", "LAC": "LA 차저스", "LA": "LA 램스", "MIA": "마이애미 돌핀스",
           "MIN": "미네소타 바이킹스", "NE": "뉴잉글랜드 패트리어츠", "NO": "뉴올리언스 세인츠", "NYG": "뉴욕 자이언츠", "NYJ": "뉴욕 제츠",
           "PHI": "필라델피아 이글스", "PIT": "피츠버그 스틸러스", "SF": "샌프란시스코 49ers", "SEA": "시애틀 시호크스", "TB": "탬파베이 버커니어스",
           "TEN": "테네시 타이탄스", "WAS": "워싱턴 커맨더스"}     # 2026-10-04 팀명 표시(다이제스트 경기 제목 · 보드)


def _predict_line(a, h, res, frozen=False):
    """🔮 예측(2026-10-04 Paul 「결과 예측을 하라」) — 경기 절 맨 위. 시장(가장 정확) + 우리 드라이브 모델(두 번째 의견)."""
    if not res:
        return []
    m, d = res.get("시장"), res.get("모델")
    L = []
    if m:
        mg = m["sh"] - m["sa"]
        fav = h if mg > 0 else a
        import predictions as _PR
        L.append(f'- 🔮 **예측**: 이길 팀 **{m["pick"]} {100 * m["p"]:.0f}% {_PR.star_str(m["p"])}**(2018~25 이 별 적중 {_PR.STAR_HIT[_PR.stars(m["p"])]}) · 예상 점수 **{a} {m["sa"]:.1f} – {h} {m["sh"]:.1f}** '
                 f'(시장 배당 기준 — 가장 정확{" · 킥오프 때 동결된 값" if frozen else ""}) · 점수 차 {fav} {abs(mg):.1f} · 총점 {m["sa"] + m["sh"]:.1f}')
    if d:
        warn = " · ⚠️ 시장과 이길 팀이 엇갈림" if m and d["pick"] != m["pick"] else ""
        L.append(f'    ↳ 우리 드라이브 모델(두 번째 의견 · 시장보다 덜 정확): {a} {d["sa"]:.1f} – {h} {d["sh"]:.1f} → {d["pick"]}'
                 + (f' {100 * d["p"]:.0f}%' if d.get("p") is not None else "") + warn)
    return L


def _espn_names(wd):
    """{약칭: ESPN 영문 팀명} — 주간 스코어보드에서."""
    try:
        j = json.load(open(os.path.join(wd, "espn_scoreboard.json"), encoding="utf-8"))
    except Exception:
        return {}
    out = {}
    for ev in j.get("events", []):
        for t in ev["competitions"][0]["competitors"]:
            out[ESPN2NV.get(t["team"]["abbreviation"], t["team"]["abbreviation"])] = t["team"].get("displayName", "")
    return out


def ph_slate(week, force=False):
    """ESPN 주간 스코어보드 + nflverse 일정 → data/2026-wNN/games.csv"""
    wd = week_dir(week)
    j = json.load(open(os.path.join(wd, "espn_scoreboard.json"), encoding="utf-8"))
    nv = {(g["away_team"], g["home_team"]): g for g in rd(os.path.join(CACHE, "games.csv"))
          if g["season"] == str(SEASON) and g["week"] == str(week)}
    rows = []
    for ev in j.get("events", []):
        c = ev["competitions"][0]
        home = away = None; hs = as_ = ""; hrec = arec = ""
        for t in c["competitors"]:
            ab = ESPN2NV.get(t["team"]["abbreviation"], t["team"]["abbreviation"])
            rec = (t.get("records") or [{}])[0].get("summary", "")
            if t["homeAway"] == "home":
                home, hs, hrec = ab, t.get("score", ""), rec
            else:
                away, as_, arec = ab, t.get("score", ""), rec
        odds = (c.get("odds") or [{}])[0]
        spread_home = _parse_spread(odds.get("details"), home)
        _px = _espn_prices(odds)
        _ml = odds.get("moneyline") or {}
        ml_a = (((_ml.get("away") or {}).get("close") or {}).get("odds") or "")
        ml_h = (((_ml.get("home") or {}).get("close") or {}).get("odds") or "")
        et, pt = utc_to_et(ev["date"])
        wx = ev.get("weather") or {}
        g = nv.get((away, home), {})
        rows.append([ev["id"], g.get("game_id", ""), ev["date"], et.strftime("%a %m-%d %H:%M"), pt.strftime("%H:%M"),
                     away, home, arec, hrec, c.get("venue", {}).get("fullName", ""), "indoor" if c.get("venue", {}).get("indoor") else g.get("roof", ""),
                     "1" if c.get("neutralSite") else "",
                     _wx_text(wx), wx.get("temperature", ""),
                     "" if spread_home is None else spread_home, odds.get("overUnder", ""), ml_a or "", ml_h or "", (odds.get("provider") or {}).get("name", ""),
                     g.get("spread_line", ""), g.get("total_line", ""), g.get("away_rest", ""), g.get("home_rest", ""),
                     g.get("away_qb_name", ""), g.get("home_qb_name", ""), g.get("div_game", ""),
                     ev["status"]["type"]["name"], as_, hs] + [_px[k] for k in PRICE_COLS])
    hdr = ["espn_id", "game_id", "kickoff_utc", "kickoff_et", "kickoff_pt", "away", "home", "away_rec", "home_rec", "venue", "roof", "neutral",
           "weather", "temp_f", "spread_home", "total", "ml_away", "ml_home", "odds_provider", "nv_spread_line", "nv_total_line",
           "away_rest", "home_rest", "away_qb", "home_qb", "div_game", "status", "away_score", "home_score"] + PRICE_COLS
    wcsv(os.path.join(wd, "games.csv"), hdr, rows)
    # 라인 이동 기록(정보 — 뉴스가 라인에 먼저 반영된다): 리프레시마다 한 줄씩 누적
    # 2026-10-04: 배당 열 추가(sp_home_odds·sp_away_odds·over_odds·under_odds) — 옛 4열 파일은 새 머리로 다시 쓴다(옛 행 배당 칸은 빈칸)
    lh = os.path.join(wd, "line_history.csv")
    LH = ["pulled_at", "game", "spread_home", "total", "ml_away", "ml_home", "sp_home_odds", "sp_away_odds", "over_odds", "under_odds"]
    old = rd(lh)
    ts = datetime.now().strftime("%m-%d %H:%M")
    ix = {k: hdr.index(k) for k in ("spread_home", "total", "ml_away", "ml_home", "sp_home_odds", "sp_away_odds", "over_odds", "under_odds")}
    new_rows = [[r.get(k, "") for k in LH] for r in old] + [[ts, f"{r[5]}@{r[6]}"] + [r[ix[k]] for k in LH[2:]] for r in rows]
    wcsv(lh, LH, new_rows)


def _qb1_by_team():
    """뎁스차트 최신 QB1 {team: name} · pbp 2026 드롭백 최다 QB {team: name}"""
    dc = defaultdict(dict)
    for r in rd(os.path.join(CACHE, f"depth_charts_{SEASON}.csv")):
        if r.get("pos_abb") == "QB" and r.get("pos_rank") == "1":
            prev = dc[r["team"]]
            if not prev or r["dt"] > prev["dt"]:
                dc[r["team"]] = {"dt": r["dt"], "name": r["player_name"]}
    db = defaultdict(lambda: defaultdict(int))
    for r in rd(os.path.join(CACHE, f"play_by_play_{SEASON}.csv.gz")):
        if r.get("play_type") == "pass" and r.get("passer_player_name") and r.get("posteam") and _asof_ok(r.get("week")):
            db[r["posteam"]][r["passer_player_name"]] += 1
    main_qb = {t: max(v, key=v.get) for t, v in db.items()}
    return {t: v["name"] for t, v in dc.items()}, main_qb


def _qb_depth_order():
    """최신 뎁스차트 QB 순서 {team: [1번, 2번, …]}."""
    dcq = [r for r in rd(os.path.join(CACHE, f"depth_charts_{SEASON}.csv")) if r.get("pos_abb") == "QB"]
    mx = {}
    for r in dcq:
        mx[r["team"]] = max(mx.get(r["team"], ""), r["dt"])
    out = defaultdict(list)
    for r in sorted(dcq, key=lambda r: int(fnum(r.get("pos_rank")) or 99)):
        if r["dt"] == mx[r["team"]] and r["player_name"] not in out[r["team"]]:
            out[r["team"]].append(r["player_name"])
    return out


def _last_starter_by_team():
    """pbp 2026 팀별 **가장 최근 주차**에 드롭백이 가장 많은 QB {team: (week, 짧은 이름)} — 일정표 예상 QB(nflverse home/away_qb_name)가 묵을 때의 정본
    (10/11 SEA: 일정표 3~5주 Drew Lock, 실제 3·4주 Darnold 선발 → 모델 −4.5 오적용)."""
    db = defaultdict(lambda: defaultdict(int))
    first = {}   # {(team, week): {passer: 그 경기 첫 드롭백 play_id}} — 실제 선발(_TRUE_STARTS) 판정용
    for r in rd(os.path.join(CACHE, f"play_by_play_{SEASON}.csv.gz")):
        if r.get("season_type", "REG") == "REG" and r.get("qb_dropback") == "1" and r.get("passer_player_name") and r.get("posteam") and _asof_ok(r.get("week")):
            db[(r["posteam"], int(r["week"]))][r["passer_player_name"]] += 1
            _pid = fnum(r.get("play_id")) or 0
            _f = first.setdefault((r["posteam"], int(r["week"])), {})
            if r["passer_player_name"] not in _f or _pid < _f[r["passer_player_name"]]:
                _f[r["passer_player_name"]] = _pid
    out = {}
    for (t, wk), v in db.items():
        if t not in out or wk > out[t][0]:
            out[t] = (wk, max(v, key=v.get))
    _STARTS.clear()
    for (t, wk), v in db.items():
        _STARTS.setdefault(t, {})[wk] = max(v, key=v.get)
    _fill_true_starts(first, db)
    return out


def _fill_true_starts(first, db, snaps=None):
    """실제 선발 {team: {week: 이름}} = 그 경기에서 **가장 먼저 드롭백한 QB**(스냅 기록 포지션 QB · 이름은 스냅 기록의 전체 이름).
    2026-12-27(발행·수집 세션 제보 · 16주차 ARI Carson Beck): 「드롭백 최다」(_STARTS)는 교체로 들어와 더 많이 던진 경기를 선발로 세고(15주차 Beck),
    일정표 qb_name 은 올 시즌 460팀-경기 중 16건이 틀렸다(10주차 ARI 는 Minshew 로 적혀 있지만 Beck 이 35스냅 100% · SEA 3~6주 Lock ← 실제 Darnold).
    스냅 기록에 그 경기 QB 가 없으면 드롭백 2회+ 인 선수 중 첫 드롭백(트릭 플레이 한 번 던진 RB·WR 제외), 그것도 없으면 첫 드롭백 선수."""
    if snaps is None:
        snaps = defaultdict(list)
        _sp = os.path.join(CACHE, f"snap_counts_{SEASON}.csv")
        for r in (rd(_sp) if os.path.exists(_sp) else []):
            if r.get("game_type", "REG") == "REG" and r.get("position") == "QB" and (fnum(r.get("offense_snaps")) or 0) > 0:
                try:
                    snaps[(r["team"], int(r["week"]))].append(r["player"])
                except (KeyError, ValueError):
                    pass
    _TRUE_STARTS.clear()
    for (t, wk), f in first.items():
        order = sorted(f, key=f.get)
        pick = ""
        for nm in order:
            full = next((q for q in snaps.get((t, wk), []) if _same_person(nm, q)), "")
            if full:
                pick = full
                break
        if not pick:
            pick = next((nm for nm in order if db[(t, wk)].get(nm, 0) >= 2), order[0])
        _TRUE_STARTS.setdefault(t, {})[wk] = pick


_TRUE_STARTS = {}   # {team: {week: 실제 선발 QB(스냅 기록 전체 이름 · 없으면 pbp 짧은 이름)}} — _fill_true_starts 가 채운다


_STARTS = {}   # {team: {week: 그 주 드롭백 최다 QB(pbp 짧은 이름)}} — _last_starter_by_team 이 채운다


QB_SETTLED_RUN = 3   # 2026-11-22 Paul 「추천대로」: 주전이 건강한데 교체된 QB 가 최근 3경기 연속 선발이면 새 주전 — N4 감점 없음


def _recent_start_run(team, exp):
    """예상 선발 exp 가 그 팀의 가장 최근 경기부터 거슬러 몇 경기 연속 선발했나(올해 · pbp 선발 기록)."""
    st = _STARTS.get(team) or {}
    run = 0
    for w in sorted(st, reverse=True):
        if not _same_person(st[w], exp):
            break
        run += 1
    return run


def _true_start_count(team, exp):
    """올해 이 팀에서 exp 가 실제로 선발한 경기 수(_TRUE_STARTS · 첫 드롭백 QB). 그 팀 기록이 없으면 None.
    2026-12-27: 처음엔 일정표 qb_name 으로 셌다가(3266840) 일정표가 틀린 경기가 있어(10주차 ARI) 같은 날 pbp·스냅 기준으로 바꿈."""
    st = _TRUE_STARTS.get(team)
    if not st:
        return None
    return sum(1 for n_ in st.values() if _same_person(n_, exp) or _same_person(exp, n_) or n_ == exp)


def _starts_phrase(n_db, n_true):
    """「올해 이 팀에서 선발 N경기」 문구 — 일정표 선발 수(n_true)가 드롭백 최다 경기 수(n_db)와 다르면 둘 다 적는다."""
    if n_true is None or n_true == n_db:
        return f"올해 이 팀에서 선발 {n_db}경기"
    return f"올해 이 팀에서 선발 {n_true}경기" + (" — 첫 선발" if n_true == 0 else "") + f" · 주로 던진 {n_db}경기(교체 출전 포함)"


def _is_qb_return(team, exp, main):
    """예상 선발 exp 가 「주전 복귀」 인가 — 올해 시즌 주전(드롭백 최다 main)의 첫 선발보다 **먼저** 선발한 적이 있을 때만 참.
    2026-11-19(수집 세션 제보 · 11주차 백업 7팀이 「주전 복귀」 로 찍혀 N4 −4.5 가 0): 주전이 IR·결장·교체돼 뎁스차트 QB1 으로 올라온 백업은
    주전보다 먼저 선발한 적이 없다 → 복귀가 아니라 백업 선발(벌점).
    2026-12-29(17주차 PHI — Hurts 1~5주 → McKee 6~8주 → Milton 9~15주(드롭백 최다 = 시즌 주전) → McKee 16주~ · Hurts·Milton 둘 다 IR 인데 McKee 가
    「주전 복귀」 로 찍혀 N4 −4.5 가 0 · 16주차엔 Milton 이 부상 보고 Out 이라 다른 가지로 벌점이 붙어 있었다): 주전보다 먼저 선발한 QB 가 여럿이면
    그중 선발이 가장 많은 QB(원래 주전)만 복귀 — 그 사이에 잠깐 선발한 백업은 백업 선발(벌점). 동률이면 종전대로 복귀."""
    st = _STARTS.get(team) or {}
    mw = [w for w, n in st.items() if n == main]
    ew = [w for w, n in st.items() if _same_person(n, exp)]
    if not (mw and ew and min(ew) < min(mw)):
        return False
    cnt = defaultdict(int)
    for w, n in st.items():
        if w < min(mw):
            cnt[n] += 1
    return sum(c for n, c in cnt.items() if _same_person(n, exp)) >= max(cnt.values())


def _same_person(short, full):
    """pbp 'J.Love' 와 뎁스차트 'Jordan Love' 대조 — 성 일치 + 이니셜."""
    if not short or not full:
        return False
    sfx = {"jr", "jr.", "sr", "sr.", "ii", "iii", "iv", "v"}
    ft = [w for w in full.replace(",", " ").split() if w.lower() not in sfx] or full.split()   # 「Michael Penix Jr.」 → 성 Penix(10/11 ATL 드롭백 0 오표시)
    m = re.match(r"([A-Z][a-z]{0,3})\.\s*(.+)", short)   # 2026-11-15: pbp 가 동명이인을 「Mi.Wilson」 처럼 적는다 — 한 글자 이니셜만 받아 상태 칸이 「—」 로 비던 것(ARI Michael Wilson IR)
    if not m:
        st = [w for w in short.split() if w.lower() not in sfx] or short.split()
        if st[-1].lower() != ft[-1].lower():
            return False
        if len(st) >= 2 and len(ft) >= 2:   # 2026-11-16(보드 제보 · LAC OL 「Logan Taylor」 ← Branson Taylor IR): 전체 이름끼리는 성만 같다고 같은 사람이 아니다 — 이름도 맞아야(Cam/Cameron 은 앞 글자 포함으로 허용)
            a_, b_ = re.sub(r"[.'\-]", "", st[0].lower()), re.sub(r"[.'\-]", "", ft[0].lower())
            return a_.startswith(b_) or b_.startswith(a_)
        return True
    return ft[0].lower().startswith(m.group(1).lower()) and ft[-1].lower() == m.group(2).split()[-1].lower()


def _norm_name(n):
    n = re.sub(r"[.'\-]", "", (n or "").lower())
    return " ".join(w for w in n.split() if w not in ("jr", "sr", "ii", "iii", "iv", "v"))


STARTER_SNAP = 0.60   # 최근 3경기 출전 경기 평균 스냅 비율 60%+ = 주전급


class _SnapMap(dict):
    """{(team, 정규화 이름): 스냅 비율} — 이름이 정확히 없으면 같은 팀·같은 성·이름 앞 두 글자가 같은 선수가 딱 한 명일 때 그 값.
    2026-12-26: ESPN 은 별명(Mike Danna · JuJu Brents · Irv Charles), PFR 스냅 표는 본명(Michael · Julius · Irvin)이라 스냅·★ 표시가 빠지던 것
    (16주차 MIA Brents 스냅 100% 가 표시 없이 Questionable 로만 나옴). 후보가 둘 이상이거나 앞 두 글자가 다르면 종전대로 값 없음."""
    def get(self, key, default=None):
        if key in self:
            return dict.get(self, key)
        try:
            t, n = key
            w = n.split()
            if len(w) < 2:
                return default
            if getattr(self, "_idx", None) is None:
                self._idx = {}
                for (t2, n2) in self:
                    w2 = n2.split()
                    if len(w2) >= 2:
                        self._idx.setdefault((t2, w2[-1]), []).append(n2)
            c = [n2 for n2 in self._idx.get((t, w[-1]), []) if n2[:2] == n[:2]]
            return dict.get(self, (t, c[0])) if len(c) == 1 else default
        except Exception:
            return default


def _snap_pct():
    """{(team, 정규화 이름): 최근 팀 3경기 중 출전 경기의 평균 max(공격, 수비) 스냅 비율} — 결장자가 「얼마나 뛰던 선수」인지."""
    rows = [r for r in rd(os.path.join(CACHE, f"snap_counts_{SEASON}.csv")) if r.get("game_type", "REG") == "REG"]
    team_weeks = defaultdict(set)
    for r in rows:
        team_weeks[r["team"]].add(int(r["week"]))
    acc = defaultdict(list)
    for r in rows:
        if int(r["week"]) in sorted(team_weeks[r["team"]])[-3:]:
            v = max(fnum(r.get("offense_pct")) or 0, fnum(r.get("defense_pct")) or 0)
            if v > 0:
                acc[(r["team"], _norm_name(r["player"]))].append(v)
    return _SnapMap({k: sum(v) / len(v) for k, v in acc.items()})


def _last_snap():
    """{(team, 정규화 이름): 그 팀 가장 최근 경기의 max(공격, 수비) 스냅 비율} — 그 경기에 없던 선수는 키 없음(= 0).
    2026-11-05 A2(Paul 승인 Ⓑ · 복기/개선/수정 동의): ★(최근 3경기 중 출전 경기 평균)는 그대로 두고, 직전 경기 미출전을 따로 본다."""
    rows = [r for r in rd(os.path.join(CACHE, f"snap_counts_{SEASON}.csv")) if r.get("game_type", "REG") == "REG"]
    last = {}
    for r in rows:
        last[r["team"]] = max(last.get(r["team"], 0), int(r["week"]))
    out = {}
    for r in rows:
        if int(r["week"]) == last.get(r["team"]):
            v = max(fnum(r.get("offense_pct")) or 0, fnum(r.get("defense_pct")) or 0)
            if v > 0:
                out[(r["team"], _norm_name(r["player"]))] = v
    return _SnapMap(out)


def _press_by_team(season):
    """PFR 주간 고급 기록 → {team: (수비 압박/경기, 공격 피압박/경기, 경기 수)}."""
    d = rd(os.path.join(CACHE, f"advstats_week_def_{season}.csv")); o = rd(os.path.join(CACHE, f"advstats_week_pass_{season}.csv"))
    dp, op, gm = defaultdict(float), defaultdict(float), defaultdict(set)
    for r in d:
        if r.get("game_type", "REG") == "REG":
            dp[r["team"]] += fnum(r.get("def_pressures")) or 0; gm[r["team"]].add(r["game_id"])
    for r in o:
        if r.get("game_type", "REG") == "REG":
            op[r["team"]] += fnum(r.get("times_pressured")) or 0
    return {t: (dp[t] / len(g), op[t] / len(g), len(g)) for t, g in gm.items() if g}


def _rank(vals, t, high_first=True):
    """동률은 같은 순위(자기보다 좋은 값 개수 + 1) — stat_compare._rank 와 같은 셈법. 2026-12-24(수집 세션 제보 · 16주차 포지션 매치업 표 「턴오버/경기」
    HOU 4위 → 2위 · PHI 14 ↔ 16위가 판마다 바뀜): 전에는 동률을 dict 순서대로 세웠는데 그 dict 가 set 순서(실행마다 다름)로 만들어져 같은 데이터에서 순위가 흔들렸다."""
    v = vals.get(t)
    if v is None:
        return None
    return 1 + sum(1 for x in vals.values() if x is not None and (x > v if high_first else x < v))


def _ngs_qb(team, qb):
    """NGS 시즌 합계(week 0) — 예상 선발 QB 의 2026 값, 없으면 2025. (시즌, 투구 시간, CPOE, 공격성%, 시도)"""
    rows = [r for r in rd(os.path.join(CACHE, "ngs_passing.csv.gz")) if r.get("week") == "0" and r.get("season_type") == "REG"]
    last = (qb or "").split()[-1].lower() if qb else ""
    for season in (str(SEASON), str(SEASON - 1)):
        for r in rows:
            if r["season"] == season and r["player_display_name"].split()[-1].lower() == last and (qb or "")[:1] == r["player_display_name"][:1] \
                    and (season != str(SEASON) or ESPN2NV.get(r["team_abbr"], {"LAR": "LA"}.get(r["team_abbr"], r["team_abbr"])) == team):
                return season, fnum(r["avg_time_to_throw"]), fnum(r["completion_percentage_above_expectation"]), fnum(r["aggressiveness"]), r["attempts"]
    return None


# 2026-10-04 실제 수치 표 — 안정성 r(홀/짝 경기 상관, 2017~2025 직접 측정 · scripts/stat_research.py)를 각 수치 옆에 적는다.
# r ≥ .45 실력(반복된다) · .30~.45 중간 · < .25 운(다음 경기를 거의 예측 못 함). 지어낸 기준 없이 이 측정값만 쓴다.
STAB = {"ppd_o": .61, "td_o": .61, "sc_o": .54, "ppd_d": .36, "qb_cmp": .40, "qb_cpoe": .41, "qb_ypa": .48, "qb_epa": .47, "qb_td": .39,
        "qb_int": .03, "qb_sack": .46, "wr_catch": .50, "wr_ypt": .34, "wr_td": .18, "rb_ypc": .27, "rb_sr": .33}


# 2026-10-05 개선안 3(Paul 승인 · MLB 「소표본 문턱 숫자 고정 + 자동 라벨 + 원값/보정 병기」): 얇은 표본 문턱
THIN_QB_DB, THIN_WR_TGT, THIN_RB_CAR = 150, 30, 40
K_QB = 150          # QB EPA/드롭백 수축 — 선수 모델 사전 등록(7e975b8)과 같은 k, 사전값 = 2026 리그 평균


def _qb_shrunk(x, P):
    """QB 한 명 합계 x → 리그 평균 쪽으로 수축한 EPA/드롭백."""
    tot_e = sum(v.get("epa", 0) for (k, _p, _g), v in P.items() if k == "qb")
    tot_d = sum(v.get("db", 0) for (k, _p, _g), v in P.items() if k == "qb") or 1
    lg = tot_e / tot_d
    return (x.get("epa", 0) + K_QB * lg) / (x.get("db", 0) + K_QB)


def traded_qb_pid(exp, t, qb_pids, NM, db_of, min_db=30):
    """예상 선발 QB 가 그 팀 기록에 없을 때(시즌 중 이적 — 2026-11-16 BAL Jacoby Brissett: 기록은 ARI 322 드롭백) 리그 전체에서 이름이 맞는 QB 가 **한 명뿐**이면 그 선수 id."""
    if not exp:
        return None
    c = [p for p in qb_pids if NM.get(p, ("", ""))[1] != t and _same_person(NM[p][0], exp) and db_of(p) >= min_db]
    return c[0] if len(c) == 1 else None


def _qb_of(t, RS, inj):
    """(이름, 드롭백, 원 EPA/드롭백, 보정 EPA) — 예상 선발 QB(없으면 드롭백 최다)."""
    if not RS:
        return None
    _T, P, NM = RS
    agg = defaultdict(lambda: defaultdict(float)); allq = defaultdict(lambda: defaultdict(float))
    for (k, pid, g), x in P.items():
        if k == "qb":
            for kk, vv in x.items():
                allq[pid][kk] += vv
                if NM.get(pid, ("", ""))[1] == t:
                    agg[pid][kk] += vv
    exp = (inj.get(t) or {}).get("expected_qb") or ""
    _tp = traded_qb_pid(exp, t, allq, NM, lambda p: allq[p].get("db", 0)) if not any(exp and _same_person(NM[pp][0], exp) for pp in agg) else None
    if _tp:
        agg[_tp] = allq[_tp]
    if not agg:
        return None
    pid = next((pp for pp in agg if exp and _same_person(NM[pp][0], exp)), None)
    if pid is None and exp:
        return exp, 0, None, None                     # 예상 선발이 2026 드롭백 0 — 다른 QB 값으로 채우지 않는다(10/5 ATL Penix ← C.Rush 오표시)
    pid = pid or max(agg, key=lambda pp: agg[pp].get("db", 0))
    x = agg[pid]; db = x.get("db", 0)
    return NM[pid][0], int(db), (x.get("epa", 0) / db if db else None), _qb_shrunk(x, P)


# ⚖️ 저울질 표(2026-10-05 개선안 1 · MLB 보드 세션 상의) — 값만. 점수 칸 = 백테스트 근거(점수 0 = 시장이 이미 반영).
# MLB 교훈: 점수 0 항목에 「유리/불리·우위·중대」 낱말을 찍으면 발행 세션이 근거로 써 버린다 → 방향 낱말 없이 값과 근거만.
BAL_EVID = {
    "qb": "0 — 2018~22 선수 모델 QB 조정 방향 45%(n370 · 시장이 더 정확, 7e975b8)",
    "press": "0 — 2018~22 압박 미스매치 −0.19점 p .64(F3 · n632)",
    "pass": "0 — 팀 EPA 모델 점수 차 오차 10.48 > 시장 9.92(1,151경기)",
    "rest": "0 — 2023~25 라인·일정 15항목 전부 잡음(BH) · 목요일 원정 48.9%",
    "wx": "0 — 바람 15mph+ 언더는 따로 관찰 중(2006~25 55%, 최근 3년 53% — 약한 신호)",
    "inj": "0 — 주전 결장 수 차 −0.15점/명 p .44(F1 · n2,110) · 라인 뒤 발표분만 「새 정보」 관찰",
    "line": "정보 — 움직였다 = 시장이 이미 소화",
}


_PRIOR = None


def _prior_and_h2h():
    """nflverse 캐시 → ({(시즌, 팀): [승, 패]}, 정규시즌 끝난 경기 목록) — 저울질 표 「작년 성적 · 최근 맞대결」(10/5 Paul 「응」)."""
    global _PRIOR
    if _PRIOR is None:
        rec = defaultdict(lambda: [0, 0]); done = []
        for x in rd(os.path.join(CACHE, "games.csv")):
            if x.get("game_type") != "REG" or x.get("result") in ("", None):
                continue
            r = int(float(x["result"])); s_ = int(x["season"]); done.append(x)
            if r:
                rec[(s_, x["home_team"])][0 if r > 0 else 1] += 1; rec[(s_, x["away_team"])][1 if r > 0 else 0] += 1
        _PRIOR = (rec, done)
    return _PRIOR


def _balance_table(a, h, g, RS, inj, P26, PRO):
    """⚖️ 저울질 표 — 경기마다 같은 7행. 표시 전용(재계산 없음 — 값은 다이제스트 다른 표와 같은 원천)."""
    L = ["- ⚖️ **저울질 표(값만 — 점수 칸은 백테스트 근거 · 점수 0 = 시장이 이미 반영 · 「유리/불리」로 읽지 않는다)**:", "",
         f"| 항목 | {a} | {h} | 점수 · 근거 |", "|---|---|---|---|"]
    q = {t: _qb_of(t, RS, inj) for t in (a, h)}

    def qcell(t):
        x = q[t]
        if x and x[2] is None:
            return f"{x[0]} — 2026 드롭백 0(기록 없음 ※ 얇음)"
        if not x:
            return "—"
        nm, db, raw, sh = x
        return f"{nm} 원 {raw:+.2f} → 보정 {sh:+.2f}(드롭백 {db}{' ※ 얇음' if db < THIN_QB_DB else ''})"
    L.append(f"| QB 수준(EPA/드롭백 · k={K_QB}) | {qcell(a)} | {qcell(h)} | {BAL_EVID['qb']} |")

    def pcell(o, d):
        if o not in P26 or d not in P26:
            return "—"
        return f"피압박 {P26[o][1]:.1f}/경기 vs {d} 압박 {P26[d][0]:.1f}/경기"
    L.append(f"| 패스 보호 vs 상대 압박 | {pcell(a, h)} | {pcell(h, a)} | {BAL_EVID['press']} |")

    def ecell(o, d):
        if o not in PRO or d not in PRO or PRO[o].get("o_pepa") is None or PRO[d].get("d_pepa") is None:
            return "—"
        return f"공격 {PRO[o]['o_pepa']:+.3f} vs {d} 수비 {PRO[d]['d_pepa']:+.3f}"
    L.append(f"| 패스 공격 vs 상대 패스 수비(드롭백 EPA) | {ecell(a, h)} | {ecell(h, a)} | {BAL_EVID['pass']} |")
    L.append(f"| 휴식 | {g.get('away_rest') or '?'}일 | {g.get('home_rest') or '?'}일{' · 디비전' if g.get('div_game') == '1' else ''} | {BAL_EVID['rest']} |")
    wx = f"{g.get('roof') or '?'} · {g.get('weather') or '예보 없음'}" + (f" {g.get('temp_f')}°F" if g.get("temp_f") else "")
    L.append(f"| 날씨 | {wx} | (같은 구장) | {BAL_EVID['wx']} |")

    def icell(t):
        x = inj.get(t) or {}
        n = str(x.get("n_starters_missing") or "0")
        return f"★주전 {'IR·명단 결장(이번 주 보고 전)' if x.get('final_pending') == NO_REPORT else '연습 불참' if x.get('final_pending') else 'Out/Doubtful'} {n}명"
    L.append(f"| 주전 결장(스냅 60%+) | {icell(a)} | {icell(h)} | {BAL_EVID['inj']} |")
    rec, done = _prior_and_h2h()
    py = SEASON - 1

    def prior(t):
        w, l = rec.get((py, t), [0, 0])
        return f"{py} {w}-{l}" + (f"({w / (w + l):.3f})" if w + l else "")
    mt = sorted([x for x in done if {x["away_team"], x["home_team"]} == {a, h} and int(x["season"]) >= SEASON - 3],
                key=lambda x: (x["season"], int(x["week"])))[-4:]
    ha = sum(1 for x in mt if (int(float(x["result"])) > 0) == (x["home_team"] == a) and int(float(x["result"])) != 0)
    hh = sum(1 for x in mt if (int(float(x["result"])) > 0) == (x["home_team"] == h) and int(float(x["result"])) != 0)
    last2 = " · ".join(f'{x["season"]} {x["away_team"]} {x["away_score"]}–{x["home_score"]} {x["home_team"]}' for x in mt[-2:])
    L.append(f"| 작년 성적 | {prior(a)} | {prior(h)} | 0 — 2007~25 작년 승률 .25+ 높은 팀 커버 50.3%(n1,934) · 시장 확률과 실제 승률 일치(37.5% vs 38.3%) |")
    L.append(f"| 최근 맞대결({SEASON - 3}~ · 최근 {len(mt)}경기) | {a} {ha}승 | {h} {hh}승{' · ' + last2 if last2 else ''} | "
             f"0 — 2006~25 직전 맞대결 진 팀 리턴매치 커버 51.5%(n2,594 · 손익분기 52.4% 미만, 우연 범위) · MLB H2H 도 기각(9/1·9/5) |")
    os_, ns_, ot_, nt_ = (fnum(g.get("open_spread_home")), fnum(g.get("spread_home")), fnum(g.get("open_total")), fnum(g.get("total")))
    mv = (f"스프레드(홈) {os_:+g} → {ns_:+g}" if os_ is not None and ns_ is not None else "스프레드 개장값 없음") +          (f" · 총점 {ot_:g} → {nt_:g}" if ot_ is not None and nt_ is not None else "")
    L.append(f"| 라인 개장 → 지금 | {mv} | | {BAL_EVID['line']} |")
    L += ["", "  ↳ 점수 합계 0 — 이 표는 🔮 시장 예측을 바꾸지 않는다. 점수를 받을 수 있는 후보는 발행 세션이 채우는 「라인 뒤 새 정보」뿐(관찰 중 · 30픽 판정).", ""]
    return L


def _stab(key):
    r = STAB[key]
    return f"r {r:.2f}·" + ("실력" if r >= .45 else "중간" if r >= .25 else "운")


def _real_stats():
    """2026 플레이별 기록 → (팀-경기 합계, 선수-경기 합계, 이름) — stat_research.load 재사용(진행 중 시즌은 캐시 안 함)."""
    import stat_research as SR
    try:
        return SR.load(SEASON, cache=False, max_week=AS_OF_WEEK)
    except Exception as e:
        log(f"  실제 수치 계산 실패: {type(e).__name__}")
        return None


def _real_stats_block(a, h, RS, inj, games_row, model_row):
    """📈 실제 수치 — 드라이브 득점 확률(공격·상대 수비) · 드라이브 기반 예상 득점 vs 시장 내재 득점 · QB·리시버·러셔 실제 성적.
    서술 전용 — 드라이브 모델은 2018~2025 1,618경기에서 시장보다 덜 정확(점수 차 오차 10.38 vs 9.92)."""
    if not RS:
        return []
    import stat_research as SR
    T, P, NM = RS
    off, de = defaultdict(list), defaultdict(list)
    for (g, wk, pt, dt), x in T.items():
        off[pt].append(x); de[dt].append(x)
    allx = list(T.values())
    lg = sum(x.get("dr_pts", 0) for x in allx) / max(sum(x.get("dr", 0) for x in allx), 1)

    def rate(rows, num, den, mult=1):
        b = sum(r.get(den, 0) for r in rows)
        if num == "score":
            a_ = sum(r.get("dr_td", 0) + r.get("dr_fg", 0) for r in rows)
        else:
            a_ = sum(r.get(num, 0) for r in rows)
        return (mult * a_ / b) if b else None

    def drives(rows):
        return int(sum(r.get("dr", 0) for r in rows))
    L = []
    ppd = {}
    for t, opp in ((a, h), (h, a)):
        ppd[t] = (SR.shrunk_ppd(off[t], lg, SR.K_OFF), SR.shrunk_ppd(de[opp], lg, SR.K_DEF))
    exp_a = SR.DRIVES_PG * (ppd[a][0] + ppd[a][1] - lg) - HFA / 2
    exp_h = SR.DRIVES_PG * (ppd[h][0] + ppd[h][1] - lg) + HFA / 2
    hl, tot = fnum(model_row.get("mkt_spread_home")), fnum(model_row.get("mkt_total"))
    mk_h = (tot - hl) / 2 if hl is not None and tot is not None else None
    mk_a = (tot + hl) / 2 if hl is not None and tot is not None else None

    def novig(ml_a, ml_h):
        def imp(o):
            o = fnum(o)
            if o is None:
                return None
            return (-o / (-o + 100)) if o < 0 else (100 / (o + 100))
        pa_, ph_ = imp(ml_a), imp(ml_h)
        return (pa_ / (pa_ + ph_), ph_ / (pa_ + ph_)) if pa_ and ph_ else (None, None)
    wa, wh = novig(games_row.get("ml_away"), games_row.get("ml_home"))
    pct = lambda v: f"{v:.0f}%" if v is not None else "—"
    num = lambda v, fm: (fm.format(v) if v is not None else "—")
    L += ["- 📈 **실제 수치(서술 — 점수 아님 · 창: 2026 정규시즌 전체(프리시즌·플레이오프 제외) · 각 수치 옆 r = 2017~2025 실측 안정성: 실력 ≥.45 / 중간 / 운 <.25 · "
          f"※ 얇음 = QB 드롭백 <{THIN_QB_DB} · 리시버 타깃 <{THIN_WR_TGT} · 러셔 캐리 <{THIN_RB_CAR} → 근거 금지)**:", "",
          f"| 수치 | {a} | {h} |", "|---|---|---|"]
    L.append(f"| 공격 드라이브당 득점({_stab('ppd_o')}) — 원값(드라이브 수) → 보정 | {num(rate(off[a], 'dr_pts', 'dr'), '{:.2f}')}({drives(off[a])}) → {ppd[a][0]:.2f} | {num(rate(off[h], 'dr_pts', 'dr'), '{:.2f}')}({drives(off[h])}) → {ppd[h][0]:.2f} |")
    L.append(f"| 공격 드라이브 TD 확률({_stab('td_o')}) | {pct(rate(off[a], 'dr_td', 'dr', 100))} | {pct(rate(off[h], 'dr_td', 'dr', 100))} |")
    L.append(f"| 공격 드라이브 득점(TD+FG) 확률({_stab('sc_o')}) | {pct(rate(off[a], 'score', 'dr', 100))} | {pct(rate(off[h], 'score', 'dr', 100))} |")
    L.append(f"| 상대 수비가 내준 드라이브당 득점({_stab('ppd_d')}) — 원값 → 보정 | {h} 수비 {num(rate(de[h], 'dr_pts', 'dr'), '{:.2f}')} → {ppd[a][1]:.2f} | {a} 수비 {num(rate(de[a], 'dr_pts', 'dr'), '{:.2f}')} → {ppd[h][1]:.2f} |")
    L.append(f"| 예상 득점 — 드라이브 모델(리그 {lg:.2f}/드라이브 · 경기당 {SR.DRIVES_PG:.0f}드라이브) / 시장 내재 | {exp_a:.1f} / {num(mk_a, '{:.1f}')} | {exp_h:.1f} / {num(mk_h, '{:.1f}')} |")
    L.append(f"| 승리 확률 — 시장(ML 무비그) | {pct(wa * 100 if wa else None)} | {pct(wh * 100 if wh else None)} |")

    def team_players(t, kind):
        agg = defaultdict(lambda: defaultdict(float))
        for (k, pid, g), x in P.items():
            if k == kind and NM.get(pid, ("", ""))[1] == t:
                for kk, vv in x.items():
                    agg[pid][kk] += vv
        return agg

    def qb_cell(t):
        agg = team_players(t, "qb")
        if not agg:
            return "—"
        exp = (inj.get(t) or {}).get("expected_qb") or ""
        pid = next((pp for pp in agg if exp and _same_person(NM[pp][0], exp)), None)
        if pid is None and exp:   # 2026-11-16(수집 제보): 시즌 중 이적 QB(BAL Brissett ← ARI 기록) — 이 표만 「기록 없음」 으로 남던 것
            allq = defaultdict(lambda: defaultdict(float))
            for (k_, p_, _g), x_ in P.items():
                if k_ == "qb":
                    for kk, vv in x_.items():
                        allq[p_][kk] += vv
            _tp = traded_qb_pid(exp, t, allq, NM, lambda p_: allq[p_].get("db", 0))
            if _tp:
                agg = {_tp: allq[_tp]}; pid = _tp
        if pid is None and exp:
            return f"{exp}: 2026 기록 없음(드롭백 0 ※ 얇음 — 근거 금지)"
        pid = pid or max(agg, key=lambda pp: agg[pp].get("db", 0))
        x = agg[pid]
        att = x.get("att", 0) or 1
        cp = (x["cpoe"] / x["cpoe_n"]) if x.get("cpoe_n") else None
        db = x.get("db", 0)
        thin = (f" · ※ 얇음(드롭백 {int(db)} < {THIN_QB_DB} — 근거 금지 · 보정 EPA {_qb_shrunk(x, P):+.2f})" if db < THIN_QB_DB else "")
        return (f"{NM[pid][0]}: 완성 {100 * x.get('cmp', 0) / att:.0f}%({_stab('qb_cmp')}) · CPOE {num(cp, '{:+.1f}')}({_stab('qb_cpoe')}) · "
                f"야드/시도 {x.get('yds', 0) / att:.1f}({_stab('qb_ypa')}) · EPA/드롭백 {x.get('epa', 0) / max(x.get('db', 1), 1):+.2f}({_stab('qb_epa')}) · "
                f"TD {100 * x.get('td', 0) / att:.1f}%({_stab('qb_td')}) · 색 {100 * x.get('sack', 0) / max(x.get('db', 1), 1):.1f}%({_stab('qb_sack')}) · "
                f"INT {100 * x.get('int', 0) / att:.1f}%({_stab('qb_int')}) · 시도 {int(att)} · 드롭백 {int(db)}{thin}")

    def rec_cell(t):
        agg = team_players(t, "rec")
        tops = sorted(agg, key=lambda pp: -agg[pp].get("tgt", 0))[:2]
        out = []
        for pp in tops:
            x = agg[pp]; tg = x.get("tgt", 0) or 1
            st = _status_of(NM[pp][0], inj.get(t, {}))
            out.append(f"{NM[pp][0]}{' ⚠️' + st if st else ''}: 타깃 {int(tg)}{f' ※ 얇음(<{THIN_WR_TGT} — 근거 금지)' if tg < THIN_WR_TGT else ''} · 캐치율 {100 * x.get('cmp', 0) / tg:.0f}%({_stab('wr_catch')}) · "
                       f"야드/타깃 {x.get('yds', 0) / tg:.1f}({_stab('wr_ypt')}) · TD {int(x.get('td', 0))}({_stab('wr_td')})")
        return " / ".join(out) or "—"

    def rush_cell(t):
        agg = team_players(t, "rush")
        if not agg:
            return "—"
        pp = max(agg, key=lambda q: agg[q].get("car", 0)); x = agg[pp]; c = x.get("car", 0) or 1
        st = _status_of(NM[pp][0], inj.get(t, {}))
        return (f"{NM[pp][0]}{' ⚠️' + st if st else ''}: 캐리 {int(c)}{f' ※ 얇음(<{THIN_RB_CAR} — 근거 금지)' if c < THIN_RB_CAR else ''} · 야드/캐리 {x.get('yds', 0) / c:.1f}({_stab('rb_ypc')}) · "
                f"성공률 {100 * x.get('suc', 0) / c:.0f}%({_stab('rb_sr')})")
    L.append(f"| QB(예상 선발 — 2026 실제 성적) | {qb_cell(a)} | {qb_cell(h)} |")
    L.append(f"| 리시버 상위 2(타깃순) | {rec_cell(a)} | {rec_cell(h)} |")
    L.append(f"| 러셔 1위(캐리순) | {rush_cell(a)} | {rush_cell(h)} |")
    L += ["", "  ↳ 읽는 법: r(안정성)이 높은 수치(드라이브당 득점·EPA·야드/시도·캐치율)는 실력이라 다음 경기에도 이어질 가능성이 크고, "
          "INT%·레드존 TD%·리시버 TD 수처럼 r 이 낮은 수치는 운이라 몇 경기 값으로 판단하지 않는다. 예상 득점은 드라이브 모델보다 **시장 내재 값이 더 정확**하다"
          "(2018~2025 1,618경기 점수 차 오차 시장 9.92 vs 드라이브 모델 10.38 · 총점 10.38 vs 10.83).", ""]
    return L


def _team_profile():
    """2026 정규시즌 pbp → 팀별 공격·수비 단위 성적(2026-10-03 포지션 매치업 표 — 서술 전용).
    공격/수비 각각: 드롭백 EPA·성공률 · 러시 EPA·성공률 · 색 비율 · 턴오버/경기 · 3rd down 전환율.
    선수: 타깃 점유율·EPA/타깃(리시버) · 캐리 점유율·EPA/캐리(러셔) — 상위 2명·1명."""
    o = defaultdict(lambda: defaultdict(float)); d = defaultdict(lambda: defaultdict(float))
    games = defaultdict(set); rec = defaultdict(lambda: defaultdict(lambda: [0, 0.0, ""])); rus = defaultdict(lambda: defaultdict(lambda: [0, 0.0, ""]))
    last = {}   # 2026-11-19(보드 제보 · IND 핵심 선수 줄에 이적한 K.Allen→SF · J.Downs→KC): 선수 id → (마지막으로 뛴 주, 그 팀) — 떠난 선수는 핵심 선수 줄에서 뺀다(선수 표와 같은 기준)

    def _seen(pid, wk, pt):
        if pid and wk >= last.get(pid, (0, ""))[0]:
            last[pid] = (wk, pt)
    for r in rd(os.path.join(CACHE, f"play_by_play_{SEASON}.csv.gz")):
        if r.get("season_type", "REG") != "REG" or not r.get("posteam") or r.get("play_type") not in ("pass", "run") or not _asof_ok(r.get("week")):
            continue
        pt, dt = r["posteam"], r["defteam"]; epa = fnum(r.get("epa")) or 0.0; suc = fnum(r.get("success")) or 0.0
        games[pt].add(r["game_id"]); games[dt].add(r["game_id"])
        db = fnum(r.get("qb_dropback")) == 1
        for side, x in (("o", o[pt]), ("d", d[dt])):
            k = "p" if db else "r"
            x[k + "n"] += 1; x[k + "epa"] += epa; x[k + "suc"] += suc
            if db:
                x["sack"] += fnum(r.get("sack")) == 1
            x["to"] += (fnum(r.get("interception")) == 1) + (fnum(r.get("fumble_lost")) == 1)
            if r.get("down") == "3":
                x["3n"] += 1; x["3c"] += fnum(r.get("first_down")) == 1 or fnum(r.get("touchdown")) == 1
        if db and r.get("receiver_player_name"):
            v = rec[pt][r["receiver_player_name"]]; v[0] += 1; v[1] += epa; o[pt]["tgt"] += 1
            v[2] = r.get("receiver_player_id") or v[2]; _seen(r.get("receiver_player_id"), int(fnum(r.get("week")) or 0), pt)
        if not db and r.get("rusher_player_name"):
            v = rus[pt][r["rusher_player_name"]]; v[0] += 1; v[1] += epa; o[pt]["car"] += 1
            v[2] = r.get("rusher_player_id") or v[2]; _seen(r.get("rusher_player_id"), int(fnum(r.get("week")) or 0), pt)
    out = {}
    for t in set(o) | set(d):
        x, y, g = o[t], d[t], max(len(games[t]), 1)
        row = {"g": g}
        for pre, z in (("o", x), ("d", y)):
            row[pre + "_pepa"] = z["pepa"] / z["pn"] if z["pn"] else None
            row[pre + "_psr"] = z["psuc"] / z["pn"] if z["pn"] else None
            row[pre + "_repa"] = z["repa"] / z["rn"] if z["rn"] else None
            row[pre + "_rsr"] = z["rsuc"] / z["rn"] if z["rn"] else None
            row[pre + "_sack"] = z["sack"] / z["pn"] if z["pn"] else None
            row[pre + "_to"] = z["to"] / g
            row[pre + "_3rd"] = z["3c"] / z["3n"] if z["3n"] else None
        _now = lambda pid: last.get(pid, (0, t))[1] if pid else t   # 그 선수가 마지막으로 뛴 팀
        row["gone"] = []
        for key, tbl, den, top in (("rec", rec[t], x["tgt"], 2), ("rus", rus[t], x["car"], 1)):
            allp = sorted(((n, c, e / c, c / den, pid) for n, (c, e, pid) in tbl.items() if den), key=lambda v: -v[1])
            row[key] = [v[:4] for v in allp if _now(v[4]) == t][:top]
            row["gone"] += [(v[0], _now(v[4])) for v in allp[:top] if _now(v[4]) != t]
        out[t] = row
    return out


def _status_of(short, inj_row):
    """pbp 짧은 이름(「J.Jefferson」) → 그 팀 부상 줄의 상태 꼬리표(Out/Doubtful/Questionable/연습 DNP·Limited) 또는 ""."""
    # 2026-11-15(보드 제보 · SEA E.Wilson 건강 제외인데 선수 표 상태 칸 「—」): ESPN 명단에만 Out 인 선수(espn_only_out 열)도 상태 칸에
    for key, lab in (("out", "Out"), ("espn_only_out", "Out(ESPN 명단)"), ("doubtful", "Doubtful"), ("questionable", "Q"), ("dnp", "연습 DNP"), ("limited", "연습 Limited")):
        if key in ("dnp", "limited") and not inj_row.get("final_pending"):
            continue   # 2026-11-15(보드 제보 · CIN Dexter Lawrence 「연습 DNP」): 최종 지정이 나온 뒤엔 주중 연습 기록만 있고 지정이 없는 선수 = 출전 — 상태 칸에 연습 꼬리표를 남기지 않는다
        for full in [x.split("(")[0].strip() for x in str(inj_row.get(key) or "").split(" · ") if x.strip()]:
            if full and _same_person(short, full):
                if key in ("questionable", "doubtful") and _is_official_active(full, inj_row):
                    return f"Active(주중 {lab})"   # 2026-12-24(보드 제보 · HOU@PHI 15:53판 Jalen Carter): 공식 비활성 발표에서 Active 로 확정된 선수가 표 상태 칸에 Q 로 남던 것
                return lab
    return ""


def _is_official_active(full, inj_row):
    """inj_row["_active_official"](ph_digest 가 inactives.csv 의 official=1 · Active 행으로 채움) 에 그 선수가 있나 — 이름 정규화 뒤 일치 또는 성 + 첫 글자 유일 일치."""
    names = inj_row.get("_active_official") or ()
    if not names:
        return False
    nk = _norm_name(full)
    return nk in names or (len(nk.split()) >= 2 and sum(1 for k in names if len(k.split()) >= 2 and k.split()[-1] == nk.split()[-1] and k[0] == nk[0]) == 1)


def _attach_official_active(wd, inj):
    """injuries 행(팀별 dict)에 공식 비활성 발표 뒤 Active 인 선수 이름 집합을 붙인다(표시 전용 — injuries.csv·결장 수·모델·각도 입력은 안 바꾼다).
    행 dict 에 붙이는 이유: nfl_pull 이 __main__ 으로 돌 때 stat_compare 가 부르는 N._status_of 는 다른 모듈 사본이라 전역 변수가 안 보인다."""
    for r in rd(os.path.join(wd, "inactives.csv")):
        if r.get("status") == "Active" and str(r.get("official") or "") == "1" and r.get("team") in inj:
            inj[r["team"]].setdefault("_active_official", set()).add(_norm_name(r.get("player")))
    return inj


def _matchup_table(a, h, PRO, P26, inj):
    """📊 포지션 매치업 — 두 방향(원정 공격 vs 홈 수비 · 홈 공격 vs 원정 수비), 영역마다 값·리그 순위. 서술 전용(N0 —
    점수·등급에 안 넣는다: 2026-10-01 특징 백테스트에서 결장·압박·CPOE 모두 마감 라인 대비 잔차 0과 미구분)."""
    if a not in PRO or h not in PRO:
        return []
    T = list(PRO)

    def rk(key, t, high=True):
        vals = {u: PRO[u][key] for u in T if PRO[u].get(key) is not None}
        return _rank(vals, t, high) if t in vals else None

    def cell(off, de, okey, dkey, fmt, o_high, d_high, unit=""):
        ov, dv = PRO[off].get(okey), PRO[de].get(dkey)
        if ov is None or dv is None:
            return "—"
        ro, rd_ = rk(okey, off, o_high), rk(dkey, de, d_high)
        return f"{off} {fmt.format(ov)}{unit}({ro}위) vs {de} {fmt.format(dv)}{unit}({rd_}위)"

    def press(off, de):
        if off not in P26 or de not in P26:
            return "—"
        ov, dv = P26[off][1], P26[de][0]
        ro = _rank({t: v[1] for t, v in P26.items()}, off, False); rd_ = _rank({t: v[0] for t, v in P26.items()}, de)
        return f"{off} 피압박 {ov:.1f}/경기({ro}위) vs {de} 압박 {dv:.1f}/경기({rd_}위)"

    def players(t):
        x, ir = PRO[t], inj.get(t, {})
        parts = [f'{n} 타깃 {sh * 100:.0f}%·EPA/타깃 {e:+.2f}' + (f' ⚠️{_status_of(n, ir)}' if _status_of(n, ir) and not _status_of(n, ir).startswith("Active") else "") for n, c, e, sh in x["rec"]]
        parts += [f'{n} 캐리 {sh * 100:.0f}%·EPA/캐리 {e:+.2f}' + (f' ⚠️{_status_of(n, ir)}' if _status_of(n, ir) and not _status_of(n, ir).startswith("Active") else "") for n, c, e, sh in x["rus"]]
        if x.get("gone"):
            parts.append("이적 제외: " + " · ".join(f"{n}→{to}" for n, to in x["gone"]))
        return " · ".join(parts) or "—"

    g = min(PRO[a]["g"], PRO[h]["g"])
    L = [f"- 📊 포지션 매치업(서술 — 점수 아님 · 2026 {g}경기{' ※ 얇음' if g < 6 else ''} · 순위는 32팀 중 · 값과 순위만(10/5 「우위」 낱말 삭제 — 점수 0 항목)):", "",
         f"| 영역 | {a} 공격 → {h} 수비 | {h} 공격 → {a} 수비 |", "|---|---|---|"]
    rows = [("패스(드롭백 EPA)", "o_pepa", "d_pepa", "{:+.3f}", True, False, ""),
            ("패스 성공률", "o_psr", "d_psr", "{:.0%}", True, False, ""),
            ("러시(EPA)", "o_repa", "d_repa", "{:+.3f}", True, False, ""),
            ("러시 성공률", "o_rsr", "d_rsr", "{:.0%}", True, False, ""),
            ("색 비율(드롭백당)", "o_sack", "d_sack", "{:.1%}", False, True, ""),
            ("턴오버/경기(공격 잃음 · 수비 뺏음)", "o_to", "d_to", "{:.1f}", False, True, ""),
            ("3rd down 전환", "o_3rd", "d_3rd", "{:.0%}", True, False, "")]
    for lab, ok, dk, fmt, oh, dh, u in rows:
        L.append(f"| {lab} | {cell(a, h, ok, dk, fmt, oh, dh, u)} | {cell(h, a, ok, dk, fmt, oh, dh, u)} |")
    L.append(f"| 패스 보호 vs 압박(PFR) | {press(a, h)} | {press(h, a)} |")
    L.append(f"| 핵심 선수(2026 점유율) | {players(a)} | {players(h)} |")
    L.append("")
    return L


def _ftn_by_team():
    """FTN 차팅 × pbp(game_id·play_id 조인) → 팀별 드롭백 성향(2026-10-01 서술 전용).
    공격: pa 플레이액션 비율 · bl_epa 블리츠 받았을 때 EPA/드롭백 · intw 가로채기 위험 패스 비율 · n 드롭백
    수비: d_bl 블리츠 비율 · d_n 상대 드롭백"""
    ftn = {(r["nflverse_game_id"], r["nflverse_play_id"]): r for r in rd(os.path.join(CACHE, f"ftn_charting_{SEASON}.csv"))}
    if not ftn:
        return {}
    o, d = defaultdict(lambda: defaultdict(float)), defaultdict(lambda: defaultdict(float))
    for r in rd(os.path.join(CACHE, f"play_by_play_{SEASON}.csv.gz")):
        if r.get("season_type", "REG") != "REG" or fnum(r.get("qb_dropback")) != 1:
            continue
        f = ftn.get((r["game_id"], str(int(fnum(r["play_id"]) or 0))))
        if not f or not r.get("posteam"):
            continue
        bl = (fnum(f.get("n_blitzers")) or 0) > 0
        x, y = o[r["posteam"]], d[r["defteam"]]
        x["n"] += 1; x["pa"] += f["is_play_action"] == "TRUE"; x["intw"] += f["is_interception_worthy"] == "TRUE"
        if bl:
            x["bl_n"] += 1; x["bl_epa"] += fnum(r.get("epa")) or 0
        y["d_n"] += 1; y["d_bl"] += bl
    out = {}
    for t in set(o) | set(d):
        x, y = o.get(t, {}), d.get(t, {})
        out[t] = {"pa": x["pa"] / x["n"] if x.get("n") else None, "intw": x["intw"] / x["n"] if x.get("n") else None,
                  "bl_epa": x["bl_epa"] / x["bl_n"] if x.get("bl_n") else None, "bl_n": int(x.get("bl_n", 0)),
                  "d_bl": y["d_bl"] / y["d_n"] if y.get("d_n") else None}
    return out


def _ftn_text(off_t, def_t, F):
    if not F or off_t not in F or def_t not in F:
        return ""
    v = lambda k: {t: x[k] for t, x in F.items() if x[k] is not None}
    o, d = F[off_t], F[def_t]
    parts = []
    if o["pa"] is not None:
        parts.append(f"{off_t} 플레이액션 {o['pa'] * 100:.0f}%(많은 순 {_rank(v('pa'), off_t)}위)")
    if o["bl_epa"] is not None:
        parts.append(f"블리츠 받을 때 EPA/드롭백 {o['bl_epa']:+.2f}(좋은 순 {_rank(v('bl_epa'), off_t)}위 · {o['bl_n']}회)")
    if o["intw"] is not None:
        parts.append(f"가로채기 위험 패스 {o['intw'] * 100:.1f}%")
    if d["d_bl"] is not None:
        parts.append(f"vs {def_t} 블리츠 {d['d_bl'] * 100:.0f}%(많은 순 {_rank(v('d_bl'), def_t)}위)")
    return " · FTN: " + " · ".join(parts) if parts else ""


def _pass_matchup_lines(off_t, def_t, qb, P26, P25, F=None):
    """「off_t 패스 공격 vs def_t 수비 압박」 한 줄 — 서술 전용."""
    dv = {t: v[0] for t, v in P26.items()}; ov = {t: v[1] for t, v in P26.items()}
    q = _ngs_qb(off_t, qb)
    qtxt = (f"QB {qb} 투구 시간 {q[1]:.2f}초 · CPOE {q[2]:+.1f} · 공격적 패스 {q[3]:.0f}%(시도 {q[4]}{', 2025' if q[0] != str(SEASON) else ''})" if q and q[1] is not None
            else f"QB {qb or '?'} NGS 기록 없음")
    def_ = P26.get(def_t); off_ = P26.get(off_t)
    dtxt = (f"{def_t} 수비 압박 경기당 {def_[0]:.1f}(리그 {_rank(dv, def_t)}위)" if def_ else f"{def_t} 수비 압박 기록 없음")
    otxt = (f"{off_t} 공격 피압박 경기당 {off_[1]:.1f}(적은 순 {_rank(ov, off_t, high_first=False)}위)" if off_ else "")
    n = min(def_[2] if def_ else 0, off_[2] if off_ else 0)
    p25 = []
    if def_t in P25:
        p25.append(f"{def_t} 압박 {P25[def_t][0]:.1f}")
    if off_t in P25:
        p25.append(f"{off_t} 피압박 {P25[off_t][1]:.1f}")
    thin = f" ※ 2026 {n}경기 — 얇음" if n and n < 6 else ""
    return (f"- 패스 매치업(서술 — 점수 아님) {off_t} 공격 → {def_t} 수비: {qtxt} · {otxt} vs {dtxt}{thin}"
            + (f" (2025 경기당: {' · '.join(p25)})" if p25 else "") + _ftn_text(off_t, def_t, F))


def _final_report_out(t, by, prac, games):
    """지정(Out/Doubtful/Questionable)이 0명인 팀의 최종 보고가 이미 나왔는가. 2026-11-22(보드 제보 · 11주차 NYG 「최종 지정 미발표 — 연습 보고만」 인데
    실제로는 금요일 최종 보고 지정 0명): nflverse 는 「아직 안 나옴」 과 「나왔는데 0명」 을 구분해 주지 않는다 — 같은 시각이나 더 늦게 킥오프하는 팀에
    지정이 올라와 있으면 이 팀 최종 보고도 나온 것(최종 보고는 킥오프 순서대로 나온다)."""
    if by.get(t) or not prac.get(t):
        return False
    ko = {}
    for g in games:
        ko[g["away"]] = ko[g["home"]] = g.get("kickoff_utc") or ""
    k = ko.get(t)
    return bool(k) and any(o != t and ko[o] >= k and by.get(o) for o in ko)


NO_REPORT = "보고 없음"   # injuries.csv final_pending 값 — 이번 주 부상 보고 행이 0개(첫 연습 보고 전)


def _no_report_pending(t, by, games):
    """이번 주 부상 보고 행(지정·연습)이 하나도 없는 팀의 final_pending. 2026-12-24(수집 세션 제보 · 16주차 14:18판 DET·NYG — 월요일 경기라 행 0개인데
    빈 값이라 「최종 지정」 으로 세어짐): 같은 시각·이후 킥오프 팀에 지정이 올라와 있으면 이 팀 최종 보고도 나온 것(0명) → "", 아니면 「보고 없음」."""
    ko = {}
    for g in games:
        ko[g["away"]] = ko[g["home"]] = g.get("kickoff_utc") or ""
    k = ko.get(t)
    if k and any(o != t and ko[o] >= k and by.get(o) for o in ko):
        return ""
    return NO_REPORT


def _report_week(week, weeks):
    """부상 보고를 읽을 주차 — 파일에 이번 주 행이 있을 때만 그 주, 없으면 None(지난주 지정을 이번 주 지정으로 쓰지 않는다).
    2026-12-29(발행 세션 제보 · 17주차 12-29 06:06판 BAL@CIN): 종전엔 이번 주 행이 없으면 「최신 주」(16주차) 지정을 그대로 읽고 final_pending 을 빈 값(= 최종 지정)으로
    적었다 → 수집 점검 「최종 지정 32팀」·★주전 결장 수·육각형·축·선수 표 상태·프롭 후보 제외·🔁 재발행 판정이 지난주 Out/Doubtful 을 이번 주 것으로 셈
    (BAL Hawkins 지난주 Out → 이번 주 ESPN Questionable · PHI Joe Milton III 지난주 Out → 「QB 보고」 표시로 모델 −4.5). 이번 주 행이 없으면 전 팀 「보고 없음」
    (12/24 규칙 그대로) · 지난 보고는 참고 열(prev_week·prev_out·prev_doubtful)로만 남긴다."""
    return week if week in weeks else None


def _prev_report(t, inj_rows, week):
    """그 팀의 이번 주보다 앞선 가장 늦은 보고 주차와 그 주 최종 지정 → (주차 | None, [Out 행], [Doubtful 행]). 행이 하나도 없는 주(바이)는 건너뛴다.
    참고 표시 전용(2026-12-29) — 결장 수·육각형·축·모델·각도 입력이 아니다."""
    mine = [r for r in inj_rows if r.get("team") == t and str(r.get("week") or "").isdigit() and int(r["week"]) < int(week)]
    if not mine:
        return None, [], []
    pw = max(int(r["week"]) for r in mine)
    rs = [r for r in mine if int(r["week"]) == pw]
    return pw, [r for r in rs if r.get("report_status") == "Out"], [r for r in rs if r.get("report_status") == "Doubtful"]


def ph_injuries(week, force=False):
    """nflverse 부상 보고(해당 주만 — 이번 주 행이 없으면 전 팀 「보고 없음」 · 지난 보고는 prev_* 참고 열로만 · 2026-12-29) + 뎁스차트 QB1 → data/2026-wNN/injuries.csv (팀별 한 줄)"""
    wd = week_dir(week)
    inj = rd(os.path.join(CACHE, f"injuries_{SEASON}.csv"))
    weeks = sorted({int(r["week"]) for r in inj})
    use = _report_week(week, weeks)
    by, prac = defaultdict(list), defaultdict(list)
    for r in inj:
        if use is not None and int(r["week"]) == use:
            if r.get("report_status"):
                by[r["team"]].append(r)
            elif r.get("practice_status"):
                prac[r["team"]].append(r)
    qb1, main_qb = _qb1_by_team()
    last_st = _last_starter_by_team()
    qbdepth = _qb_depth_order()   # 최신 뎁스차트 QB 순서(1번부터)
    games = rd(os.path.join(wd, "games.csv"))
    teams = sorted({g["away"] for g in games} | {g["home"] for g in games})
    snap = _snap_pct()

    def nm(r):
        # 「이름(포지션 · 스냅 n%)」 — 최근 3경기 출전 경기 평균, 60%+ 는 ★주전급 (2026-10-01)
        v = snap.get((r["team"], _norm_name(r["full_name"])))
        return f'{r["full_name"]}({r["position"]}' + (f' · {"★" if v >= STARTER_SNAP else ""}스냅 {v * 100:.0f}%' if v else "") + ")"

    def n_star(rs):
        return sum(1 for r in rs if (snap.get((r["team"], _norm_name(r["full_name"]))) or 0) >= STARTER_SNAP)
    rows = []
    for t in teams:
        out = [nm(r) for r in by[t] if r["report_status"] == "Out"]
        # IR·PUP 등 로스터 상태 결장(그 주 부상 보고서엔 안 나옴 — 10/11 LAC Slater): 올해 스냅이 있는 선수만, 보고서 Out 과 중복 제외
        import adv_players as AP
        _outn = {x.split("(")[0].strip().lower() for x in out}
        _res_star = 0   # 2026-12-26: 명단 상태 결장(IR·EXE·PUP·NFI·SUS …) ★주전 수 — 종전엔 「· IR)」 꼬리만 세어 EXE 등이 빠졌다(16주차 BAL Bateman EXE → 목록 ★ 4명인데 3명)
        for _n, (_pos, _st) in AP.reserve_players(t).items():
            _v = snap.get((t, _norm_name(_n)))
            if _v and _n.lower() not in _outn:
                _res_star += _v >= STARTER_SNAP
                out.append(f'{_n}({_pos} · {"★" if _v >= STARTER_SNAP else ""}스냅 {_v * 100:.0f}% · {"IR" if _st == "RES" else _st})')
        dbt = [nm(r) for r in by[t] if r["report_status"] == "Doubtful"]
        q = [nm(r) for r in by[t] if r["report_status"] == "Questionable"]
        qb_rep = next((f'{r["full_name"]} {r["report_status"]}' for r in by[t] if r["position"] == "QB" and r["report_status"] in ("Out", "Doubtful", "Questionable")), "")
        exp_sched = next((g["away_qb"] if g["away"] == t else g["home_qb"] for g in games if t in (g["away"], g["home"])), "")
        # 예상 선발 정본(10/11): 최근 경기 선발(pbp) == 뎁스차트 QB1 이고 그 QB 가 Out/Doubtful 보고에 없으면 그 선수. 일정표(nflverse)는 그 밖에만 — 일정표가 묵어 백업을 선발로 적는 일(SEA Lock) 방지
        exp = exp_sched
        ls = last_st.get(t)
        d1_ = qb1.get(t, "")
        qb_bad = {r["full_name"] for r in by[t] if r["position"] == "QB" and r["report_status"] in ("Out", "Doubtful")}
        if ls and d1_ and _same_person(ls[1], d1_) and d1_ not in qb_bad:
            if exp_sched and not _same_person(ls[1], exp_sched):
                exp = d1_
                sched_note = f"일정표 예상 {exp_sched} 는 묵은 값 — 최근 {ls[0]}주 선발·뎁스차트 QB1 {d1_} 로 정정"
            else:
                exp = exp_sched or d1_; sched_note = ""
        else:
            sched_note = ""
        # 2026-11-15(NFL 보드 제보 · MIA Willis 11/10 IR 인데 예상 선발로 남음 · ARI Minshew 동일): 예상 선발이 로스터 결장(IR 등)·보고 Out/Doubtful 이면 뎁스차트 QB1 로
        _unav = {_norm_name(_n): ("IR" if _s == "RES" else _s) for _n, (_p, _s) in AP.reserve_players(t).items() if _p == "QB"}
        _unav.update({_norm_name(_n): "보고 Out/Doubtful" for _n in qb_bad})
        ir_fix = ""
        if exp and _norm_name(exp) in _unav and d1_ and _norm_name(d1_) not in _unav:
            ir_fix = f"{exp} {_unav[_norm_name(exp)]}"
            sched_note = f"일정표 예상 {exp} 는 {_unav[_norm_name(exp)]} — 뎁스차트 QB1 {d1_} 로 정정"
            exp = d1_
        elif exp and _norm_name(exp) in _unav:
            # 2026-11-15(NFL 보드 제보 · SEA Darnold 주간 보고 Out 인데 예상 QB·선수 핵심이 Darnold — 실제 선발 Drew Lock): QB1 도 결장이면 뎁스차트 다음 가용 QB(직전 경기 선발이 그중에 있으면 그 선수)
            _cands = [n for n in qbdepth.get(t, []) if _norm_name(n) not in _unav]
            _c = next((n for n in _cands if ls and _same_person(ls[1], n)), _cands[0] if _cands else "")
            if _c:
                sched_note = (f"예상 {exp} 는 {_unav[_norm_name(exp)]} — 뎁스차트 다음 QB {_c}"
                              + (f"(직전 {ls[0]}주 선발)" if ls and _same_person(ls[1], _c) else "") + " 로 정정")
                exp = _c
        # 벌점(qb_flag): ⓐ 예상 선발이 뎁스차트 QB1 이 아니다(백업 선발) ⓑ 보고가 QB Out/Doubtful.
        # 정보(qb_note): 예상 선발 = QB1 인데 시즌 드롭백 최다 QB 와 다르다 → 주전 복귀(레이팅은 대체 QB 표본이 섞여 있음) — 벌점 아님.
        flag, note = "", ""
        d1 = qb1.get(t, "")
        _exp_is_main = bool(exp and main_qb.get(t) and _same_person(main_qb[t], exp))
        if exp and d1 and _norm_name(d1).split()[-1:] != _norm_name(exp).split()[-1:] and _exp_is_main:
            # 2026-11-21(NFL 보드 제보 · 11주차 IND: 예상 선발 Daniel Jones = 시즌 주전인데 뎁스차트 QB1 이 Anthony Richardson Sr. 라 「백업 선발」 −4.5): N4 는 「예상 선발이 시즌 주전과 다르면」 — 시즌 주전이 그대로 나오면 감점 없음
            note = f"뎁스차트 QB1 {d1} 와 다르지만 예상 선발 {exp} 는 시즌 주전(드롭백 최다) — 백업 선발 아님 · 감점 없음"
        elif exp and d1 and _norm_name(d1).split()[-1:] != _norm_name(exp).split()[-1:]:   # 2026-11-16(보드 대기 8): 「Gardner Minshew II」 vs 「Gardner Minshew」 — 접미사(Jr·II…)를 떼고 성 비교
            flag = f"백업 QB 선발 — 뎁스차트 QB1 {d1} 대신 예상 선발 {exp}"
        elif ir_fix and not (main_qb.get(t) and _same_person(main_qb[t], exp)):   # 정정된 QB1 이 시즌 주전이 아니면 백업 선발(모델 벌점 유지)
            flag = f"백업 QB 선발 — {ir_fix} · 예상 선발 {exp}(뎁스차트 QB1)"
        elif exp and main_qb.get(t) and not _same_person(main_qb[t], exp):
            if _is_qb_return(t, exp, main_qb[t]):
                note = f"주전 복귀 — 시즌 드롭백 최다 {main_qb[t]}, 예상 선발 {exp}(레이팅에 대체 QB 표본 섞임)"
            else:   # 2026-11-19: 시즌 주전보다 먼저 선발한 적이 없는 QB1 = 주전이 빠져 올라온 백업 → 벌점(N4 머리 문구 「예상 선발 QB 가 시즌 주전과 다르면 −4.5」 그대로)
                _mst = next((v_ for k_, v_ in _unav.items() if _same_person(main_qb[t], k_)), "")
                _n_st = sum(1 for n_ in (_STARTS.get(t) or {}).values() if _same_person(n_, exp))
                _run = _recent_start_run(t, exp)
                if not _mst and _run >= QB_SETTLED_RUN:
                    # 2026-11-22 Paul 「추천대로」(보드 제보 · 11주차 NYG McCarthy — Winston 은 건강한데 교체 · 최근 3경기 연속 선발): 주전이 결장(IR·보고 Out/Doubtful)이 아니고
                    # 교체된 QB 가 최근 3경기 연속 선발이면 새 주전으로 본다 — 팀 평점에 그 QB 경기가 이미 섞여 있어 −4.5 는 과하다. 주전이 결장 중이면 그대로 백업 선발(감점).
                    note = f"QB 교체 정착 — 시즌 드롭백 최다 {main_qb[t]}(결장 아님) 대신 {exp} 가 최근 {_run}경기 연속 선발 · 새 주전으로 봄 · 감점 없음"
                else:
                    flag = f"백업 QB 선발 — 시즌 주전 {main_qb[t]}{(' ' + _mst) if _mst else ''} 대신 예상 선발 {exp}(뎁스차트 QB1 · {_starts_phrase(_n_st, _true_start_count(t, exp))})"
        # ⓑ 2026-12-29: 「QB 보고」 벌점은 보고에 오른 QB 가 **예상 선발 본인**일 때만(대신 뛸 QB 를 못 찾아 예상 선발로 남은 경우). 종전엔 보고의 첫 QB 가 누구든 벌점 →
        # 주전이 그대로 뛰는데 백업 QB 가 Out/Doubtful 이면 −4.5(5·6·7주차 CLE Gabriel · 5주차 LAC Lance · 6주차 WAS Mariota — 5건), 돌아온 원래 주전 대신 뛰던 QB 가 Out 이어도 −4.5(5주차 WAS).
        # 시즌 주전이 Out/Doubtful 이고 다른 QB 가 선발이면 위 ⓐ 가 「백업 QB 선발」 로 이미 잡는다(주전 복귀만 예외). 벌점이 이미 있으면 꼬리 문구는 종전대로(문구만).
        _own = next((r for r in by[t] if r["position"] == "QB" and r["report_status"] in ("Out", "Doubtful", "Questionable")
                     and exp and (_same_person(exp, r["full_name"]) or _same_person(r["full_name"], exp))), None)
        if _own:
            qb_rep = f'{_own["full_name"]} {_own["report_status"]}'   # 예상 선발 본인 행이 대표(종전: 보고의 첫 QB — 백업이 먼저 실리면 선발의 지정이 가려졌다)
        if qb_rep and qb_rep.rsplit(" ", 1)[-1] in ("Out", "Doubtful"):
            if flag or _own or not exp:
                flag = (flag + " · " if flag else "") + f"QB 보고 {qb_rep}"
            else:
                note = (note + " · " if note else "") + f"QB 보고 {qb_rep} — 예상 선발 {exp} 본인이 아님(뛰는 QB 그대로) · 감점 없음"
        # 최종 지정(Out/Q) 전엔 nflverse 가 연습 보고만 올린다 → 「Out 0」이 아니라 「미발표」(2026-10-01 PIT@CLE: 다이제스트 0, 실제 C·G·WR Out)
        _fz = _final_report_out(t, by, prac, games)
        pending = "" if (by[t] or _fz) else ("미발표" if prac[t] else _no_report_pending(t, by, games))
        dnp = [nm(r) for r in prac[t] if r["practice_status"].startswith("Did Not")]
        lim = [nm(r) for r in prac[t] if r["practice_status"].startswith("Limited")]
        starters = n_star([r for r in by[t] if r["report_status"] in ("Out", "Doubtful")]) if (by[t] or _fz) else n_star(
            [r for r in prac[t] if r["practice_status"].startswith("Did Not")])
        starters += _res_star   # IR 등 명단 상태로 빠진 ★주전도 결장 수에(10/11 · 12/26 IR 밖 상태 포함)
        qb_prac = next((f'{r["full_name"]} {"DNP" if r["practice_status"].startswith("Did Not") else "Limited"}' for r in prac[t]
                        if r["position"] == "QB" and r["practice_status"].startswith(("Did Not", "Limited"))), "")
        if pending and qb_prac:
            note = (note + " · " if note else "") + f"QB 연습 {qb_prac}(최종 지정 미발표 — 잠정)"
        if sched_note:
            note = (note + " · " if note else "") + sched_note
        if _fz:
            note = (note + " · " if note else "") + f"최종 부상 보고 지정 0명(같은 시각·이후 킥오프 팀은 지정이 올라와 있음 — 주중 연습 DNP {len(dnp)}·Limited {len(lim)} 는 지정 없이 끝남)"
        # 2026-12-29: 이번 주 보고가 없는 팀은 지난 보고 주차의 Out/Doubtful 을 참고 열(prev_*)로만 남긴다 — 표시 전용(「- 부상 참고」 줄 · 프롭 후보 제외), 결장 수·육각형·축·모델엔 안 들어간다
        pv_w, pv_out, pv_dbt = "", [], []
        if pending == NO_REPORT:
            _pw, _po, _pd = _prev_report(t, inj, week)
            _have = {x_.split("(")[0].strip().lower() for x_ in out}
            pv_out = [nm(r) for r in _po if r["full_name"].lower() not in _have]
            pv_dbt = [nm(r) for r in _pd if r["full_name"].lower() not in _have]
            pv_w = _pw if (pv_out or pv_dbt) else ""
        rows.append([t, use or "", exp, d1, main_qb.get(t, ""), qb_rep, flag, note, len(out), len(dbt), len(q),
                     " · ".join(out), " · ".join(dbt), " · ".join(q), pending, len(dnp), len(lim), " · ".join(dnp), " · ".join(lim), starters, "",
                     pv_w, " · ".join(pv_out), " · ".join(pv_dbt), "", ""])
    wcsv(os.path.join(wd, "injuries.csv"), ["team", "report_week", "expected_qb", "depth_qb1", "season_main_qb", "qb_report", "qb_flag", "qb_note",
                                             "n_out", "n_doubtful", "n_questionable", "out", "doubtful", "questionable",
                                             "final_pending", "n_dnp", "n_limited", "dnp", "limited", "n_starters_missing", "espn_only_out",
                                             "prev_week", "prev_out", "prev_doubtful", "espn_week_doubtful", "espn_week_questionable"], rows)
    ph_inactives(week, games, snap)


ESPN_SUMMARY = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/summary?event="
ESPN_INJ = "https://site.api.espn.com/apis/site/v2/sports/football/nfl/injuries"   # 리그 전체 · 팀당 최근 25건(Active 포함) — summary 는 팀당 5건에서 잘린다(2026-11-15 실측)


OFFICIAL_MIN_OUT = 3   # 건강 제외(Coach's Decision) 행 없이 「공식 발표」 로 보려면 킥오프 2시간 안 Out 행이 이만큼은 있어야 한다


def _official_list(items, ko):
    """ESPN 행들이 「당일 공식 비활성 명단」 인가. ① 킥오프 4시간 안의 「Coach's Decision」(건강 제외) 행이 하나라도 있거나 ② 킥오프 2시간 안 Out 행이 3개 이상.
    2026-11-22(보드 제보 · 11주차 LV@DEN 12:04판): LV 는 Bowers 가 11:58 에 Q → Out 으로 바뀐 행 하나뿐인데 「공식 비활성 발표」 로 찍혀,
    웹 명단의 건강 제외 5명(Thornton·Benson·McCollum·Johnson·Cabeldue)이 아직 안 들어온 것을 「명단 완료」 처럼 읽게 했다 — Out 한두 개만으로는 명단 도착으로 보지 않는다."""
    def _dt(x):
        try:
            return datetime.strptime((x.get("date") or "")[:16], "%Y-%m-%dT%H:%M")
        except Exception:
            return None

    def _near(x, hrs):
        return bool(ko and _dt(x) and 0 <= (ko - _dt(x)).total_seconds() <= hrs * 3600)
    if any(str((x.get("details") or {}).get("type") or "").startswith("Coach") and (_near(x, 4) if ko else True) for x in items):
        return True
    return sum(1 for x in items if _near(x, 2) and x.get("status") == "Out") >= OFFICIAL_MIN_OUT


def _carry_ir_rows(rows, old):
    """ESPN 리그 injuries 는 팀당 최근 25건뿐이라, 당일 비활성 명단(6~7명 + Active 표시)이 들어오면 먼저 올라 있던 IR 행이 밀려 나간다
    (2026-11-22 보드 제보 · PHI 시즌 주전 QB Jalen Hurts(IR · Calf)가 07:58판 🏥 줄엔 있고 08:58판엔 없음 · 선수 표 상태 칸 「—」).
    앞 판 inactives.csv 에 IR Out 으로 있던 선수가 이번에 그 팀 행 어디에도 없으면 그대로 이어 붙인다(IR 은 경기 당일 풀리지 않는다 · 이번에 Active 등으로 다시 나온 선수는 새 행이 이긴다).
    rows = 이번 판 행 리스트(리스트의 리스트) · old = 앞 판 dict 행들. 붙인 수를 돌려준다."""
    have = {(r[0], r[1], _norm_name(r[2])) for r in rows}
    off = {}
    for r in rows:
        off[(r[0], r[1])] = max(off.get((r[0], r[1]), 0), int(r[8] or 0))
    n = 0
    for o in old:
        k = (o.get("game"), o.get("team"))
        if k not in off or o.get("status") != "Out" or not str(o.get("reason") or "").startswith("IR"):
            continue
        if (k[0], k[1], _norm_name(o.get("player") or "")) in have:
            continue
        rows.append([o["game"], o["team"], o["player"], o.get("pos", ""), "Out", o.get("reason", ""), o.get("detail", ""), o.get("announced_utc", ""),
                     off[k], int(o.get("star") or 0), o.get("snap_pct", "")])
        have.add((k[0], k[1], _norm_name(o["player"]))); n += 1
    return n


def ph_inactives(week, games, snap):
    """ESPN summary 의 injuries → data/2026-wNN/inactives.csv (2026-10-15 Paul 「발행세션 말고 여기서 수집」).
    킥오프 90분 전 공식 비활성 명단이 type 「Coach's Decision」·발표 시각과 함께 온다(그 전엔 주간 보고 Out 만). 매 실행 새로 받는다."""
    wd = week_dir(week)
    rows = []
    # 2026-11-15(NFL 보드 제보 · KC Walker·ATL Deablo 가 08:52판 명단에서 사라짐): summary 의 injuries 는 팀당 최근 5건만 준다 — 공식 비활성(6~7명)이 들어오면
    # 앞서 Out 이던 선수가 밀려 나간다. 리그 injuries(팀당 25건 · Active 포함)를 합쳐 쓴다. Active 행 = 주중 Q/D 선수의 출전 표시.
    league = {}
    try:
        lp = os.path.join(wd, "espn_summary_league_injuries.json")
        fetch(ESPN_INJ, lp, 0, True)
        for tb in json.load(open(lp, encoding="utf-8")).get("injuries", []) or []:
            its = tb.get("injuries", []) or []
            ab = next((((x.get("athlete") or {}).get("team") or {}).get("abbreviation") for x in its if ((x.get("athlete") or {}).get("team") or {}).get("abbreviation")), "")
            if ab:
                league[ESPN2NV.get(ab, ab)] = its
    except Exception as e:
        print(f"  inactives 리그 injuries 실패({type(e).__name__}) — summary(팀당 5건)만 사용")
    for g in games:
        if not g.get("espn_id") or g.get("status") in ("F", "final", "Final"):
            continue
        p = os.path.join(wd, f"espn_summary_{g['espn_id']}.json")
        try:
            fetch(ESPN_SUMMARY + g["espn_id"], p, 0, True)
            j = json.load(open(p, encoding="utf-8"))
        except Exception as e:
            print(f"  inactives {g['away']}@{g['home']}: summary 실패({type(e).__name__})"); continue
        try:
            ko = datetime.strptime(g["kickoff_utc"], "%Y-%m-%dT%H:%MZ")
        except Exception:
            ko = None
        _sm = {}
        for tb in j.get("injuries", []) or []:
            ab = (tb.get("team") or {}).get("abbreviation", "")
            _sm[ESPN2NV.get(ab, ab)] = tb.get("injuries", []) or []
        for t in (g["away"], g["home"]):
            _mg = {}
            for x in list(_sm.get(t, [])) + list(league.get(t, [])):   # 같은 선수는 날짜가 늦은 행
                k = _norm_name((x.get("athlete") or {}).get("displayName", ""))
                if k and (k not in _mg or (x.get("date") or "") > (_mg[k].get("date") or "")):
                    _mg[k] = x
            items = sorted(_mg.values(), key=lambda x: x.get("date") or "", reverse=True)
            if not items:
                continue
            # 공식 비활성 판정: 「Coach's Decision」(건강한 제외)이 하나라도 있거나, 발표 시각이 킥오프 2시간 안
            def _dt(x):
                try:
                    return datetime.strptime((x.get("date") or "")[:16], "%Y-%m-%dT%H:%M")
                except Exception:
                    return None
            def _near(x, hrs):
                return bool(ko and _dt(x) and 0 <= (ko - _dt(x)).total_seconds() <= hrs * 3600)
            # 2026-11-15(보드 제보 · JAX): 며칠 전 날짜의 「Coach's Decision」(지난주 건강 제외가 남은 행)만으로 「공식 발표」 로 찍던 것 → 킥오프 4시간 안 것만
            official = _official_list(items, ko)   # 2026-11-16: 킥오프 2시간 안의 Active·Injured Reserve 행은 명단이 아니다(Out 행만) · 2026-11-22: Out 한두 개만으로는 명단 도착으로 보지 않는다(_official_list)
            for x in items:
                a_ = x.get("athlete") or {}
                nm = a_.get("displayName", ""); pos = (a_.get("position") or {}).get("abbreviation", "")
                d = x.get("details") or {}
                v = snap.get((t, _norm_name(nm)))
                _st, _rs = x.get("status", ""), d.get("type", "")
                if _st == "Injured Reserve":   # 2026-11-15(보드 제보 · CIN Iosivas·Parker·Davis 가 주간 보고 Doubtful 로 남고 ESPN 표시 없음): ESPN 「Injured Reserve」 행도 결장(Out · 사유 앞에 IR)
                    _st, _rs = "Out", ("IR · " + _rs if _rs else "IR")
                rows.append([f'{g["away"]}@{g["home"]}', t, nm, pos, _st, _rs, d.get("detail", ""),
                             (x.get("date") or "")[:16], int(official), 1 if (v or 0) >= STARTER_SNAP else 0,
                             f"{v * 100:.0f}" if v else ""])
    # 2026-11-19(보드 제보 · IND Gardner 발표 15:48 → 다음 판 16:04): ESPN 이 같은 Out 행을 다시 손보면 date 가 늦어진다 — 앞 판 inactives.csv 에서 본 더 이른 시각(6시간 안)을 지킨다
    try:
        _old = {(r["game"], r["team"], _norm_name(r["player"])): r["announced_utc"] for r in rd(os.path.join(wd, "inactives.csv")) if r.get("status") == "Out" and r.get("announced_utc")}
        for r_ in rows:
            o_ = _old.get((r_[0], r_[1], _norm_name(r_[2])))
            if r_[4] == "Out" and o_ and r_[7] and o_ < r_[7]:
                if (datetime.strptime(r_[7], "%Y-%m-%dT%H:%M") - datetime.strptime(o_, "%Y-%m-%dT%H:%M")).total_seconds() <= 6 * 3600:
                    r_[7] = o_
    except Exception as e:
        print(f"  inactives 발표 시각 보존 실패({type(e).__name__})")
    try:   # 2026-12-27(수집 제보 · 16주차 NE@NYJ Geno Smith 무릎 — ESPN Out 10:45 PT, 킥오프 10:00 뒤): 킥오프 뒤에 내려진 Out 은 경기 중 이탈
        _kos = {}
        for g_ in games:
            try:
                _kos[f'{g_["away"]}@{g_["home"]}'] = datetime.strptime(g_["kickoff_utc"], "%Y-%m-%dT%H:%MZ")
            except Exception:
                pass
        _ni = _mark_in_game(rows, _kos)
        if _ni:
            print(f"  inactives: 킥오프 뒤 Out {_ni}명 = 경기 중 이탈(결장 수·QB 판정·새 정보에서 제외)")
    except Exception as e:
        print(f"  inactives 경기 중 이탈 표시 실패({type(e).__name__})")
    try:
        _nc = _carry_ir_rows(rows, rd(os.path.join(wd, "inactives.csv")))
        if _nc:
            print(f"  inactives: ESPN 25건 밖으로 밀린 IR {_nc}명 앞 판에서 이어 붙임")
    except Exception as e:
        print(f"  inactives IR 이어 붙이기 실패({type(e).__name__})")
    wcsv(os.path.join(wd, "inactives.csv"), ["game", "team", "player", "pos", "status", "reason", "detail", "announced_utc", "official", "star", "snap_pct"], rows)
    try:
        _overlay_official_out(wd)
    except Exception as e:
        print(f"  inactives 덮어쓰기 실패({type(e).__name__}: {e})")


def _requalify_expected_qb(wd, inj, offs, irn, espn, depth=None):
    """2026-11-21(NFL 수집 제보 · 11주차 ARI Carson Beck 주간 Questionable → 토요일 ESPN Out 인데 예상 QB 로 남고, 맞는 일정표 값 Josh Johnson 은
    「묵은 값」 으로 버려짐): 예상 QB 가 ESPN·공식 명단 Out 이면 다음 QB 로 바꾼다 — 일정표 예상(다른 선수 · Out 아님) → 뎁스차트 다음 가용 QB.
    qb_flag 는 비우지 않는다(모델 N4 −4.5 는 qb_flag 유무로만 건다 — 시즌 주전이 그대로 나올 때만 비움). 바꾼 팀 수를 돌려준다."""
    sched = {}
    for g in rd(os.path.join(wd, "games.csv")):
        sched[g["away"]] = g.get("away_qb") or ""; sched[g["home"]] = g.get("home_qb") or ""
    depth = depth if depth is not None else _qb_depth_order()
    n = 0
    for x in inj:
        t, old = x["team"], (x.get("expected_qb") or "").strip()
        names = offs.get(t) or set()
        if not old or _norm_name(old) not in names:
            continue
        k = (t, _norm_name(old))
        tl = "IR" if k in irn else ("ESPN Out" if k in espn else "당일 비활성")
        src, new = "", ""
        for s_, c in [("일정표 예상", sched.get(t, ""))] + [("뎁스차트 다음 QB", d) for d in depth.get(t, [])]:
            if c and _norm_name(c) not in names and _norm_name(c) != _norm_name(old):
                src, new = s_, c
                break
        x["qb_report"] = f"{old} Out({tl})"
        if not new:
            continue
        main = x.get("season_main_qb") or ""
        x["expected_qb"] = new
        x["qb_flag"] = "" if (main and _same_person(main, new)) else (
            f"백업 QB 선발 — " + (f"시즌 주전 {main} · " if main and not _same_person(main, old) else "")
            + f"{'뎁스차트 QB1 ' if _norm_name(x.get('depth_qb1') or '') == _norm_name(old) else ''}{old} Out({tl}) 대신 예상 선발 {new}")
        keep = [s for s in str(x.get("qb_note") or "").split(" · ") if s and "묵은 값" not in s and "로 정정" not in s]
        x["qb_note"] = " · ".join(keep + [f"예상 {old} 는 Out({tl}) — {src} {new} 로 정정"])
        n += 1
    return n


ESPN_FINAL_HOUR_ET = 11   # 최종 보고 날 이 시각(ET) 뒤의 ESPN 지정만 「최종 지정」 으로 본다(그 전 행은 주중 연습 기준 표시일 수 있다)


def _final_report_start(g):
    """그 경기의 최종 부상 보고가 나오는 날 11:00 ET 를 UTC 로. 목·금 경기 = 하루 전 · 그 밖(토·일·월) = 이틀 전. 못 읽으면 None."""
    try:
        ko = datetime.strptime(g["kickoff_utc"], "%Y-%m-%dT%H:%MZ")
        et = datetime.strptime(f'{ko.year} {g["kickoff_et"].split(" ", 1)[1]}', "%Y %m-%d %H:%M")
        if (et - ko).days > 180:
            et = et.replace(year=ko.year - 1)
        elif (ko - et).days > 180:
            et = et.replace(year=ko.year + 1)
    except Exception:
        return None
    off = ko - et   # UTC − ET(4 또는 5시간)
    day = et.date() - timedelta(days=1 if et.weekday() in (1, 2, 3, 4) else 2)
    return datetime(day.year, day.month, day.day, ESPN_FINAL_HOUR_ET) + off


def _week_window_start(st, ko_utc, rest):
    """이번 주 지정으로 볼 ESPN 행의 시작 시각 — 그 팀 직전 경기 다음 날 06:00 UTC(직전 경기 날 = 킥오프 날(ET) − 휴식 일수) · 최종 보고 5일 전보다 앞서지는 않는다(바이 주) ·
    휴식 일수를 모르면 종전대로 최종 보고 3일 전. 2026-12-25(수집 제보 · 16주차 CLE Tytus Howard: 월요일 저녁 Questionable 행이 「3일 전부터」 창 밖이라 Q 목록에서 빠짐)."""
    try:
        r = int(float(rest))
        if r <= 0:
            raise ValueError
        d = (datetime.strptime(ko_utc, "%Y-%m-%dT%H:%MZ") - timedelta(hours=5) - timedelta(days=r)).date() + timedelta(days=1)
        return max(datetime(d.year, d.month, d.day, 6), st - timedelta(days=5))
    except Exception:
        return st - timedelta(days=3)


def _espn_final_fill(wd, inj, rows):
    """2026-12-24(수집 세션 제보 · 16주차 16:32판 금요일 6팀): nflverse 부상 보고 파일은 하루 두 번만 갱신돼, ESPN 에는 최종 지정(Out/Doubtful/Questionable)이
    올라와 있는데도 부상·QB 줄이 「최종 지정 미발표 — 연습 보고만」 으로 남는다. final_pending == 「미발표」 인 팀에 최종 보고 날 11:00 ET 뒤의 ESPN 지정이
    하나라도 있으면 그 값으로 out·doubtful·questionable 을 채우고 미발표 표시를 지운다(★주전 결장 수 = Out·Doubtful 의 ★ — 최종 지정이 왔을 때와 같은 셈).
    주중 연습만 있고 ESPN 지정이 없는 선수 = 지정 없음(출전). nflverse 가 갱신되면 ph_injuries 가 그 값을 쓴다(이 함수는 미발표 팀만 손댄다).
    inj = injuries.csv dict 행들(제자리 수정) · rows = inactives.csv dict 행들. 채운 팀 수를 돌려준다."""
    start = {}
    for g in rd(os.path.join(wd, "games.csv")):
        st = _final_report_start(g)
        if st:
            for t_, rest_ in ((g["away"], g.get("away_rest")), (g["home"], g.get("home_rest"))):
                start[t_] = (st, g.get("kickoff_utc") or "", _week_window_start(st, g.get("kickoff_utc") or "", rest_))

    def _split(s_):
        return [y.strip() for y in re.split(r"(?<=\))\s*·\s*", str(s_ or "")) if y.strip()]

    def _nm(r):
        v = r.get("snap_pct") or ""
        return f'{r["player"]}({r["pos"]}' + (f' · {"★" if r.get("star") == "1" else ""}스냅 {v}%' if v else "") + ")"
    n = 0
    for x in inj:
        t = x["team"]
        if x.get("final_pending") != "미발표" or t not in start:
            continue
        st, ko, wk0 = start[t]
        mine = []
        for r in rows:
            if r.get("team") != t or r.get("status") not in ("Out", "Doubtful", "Questionable") or str(r.get("reason") or "").startswith(("IR", "Coach")):
                continue
            try:
                when = datetime.strptime(r.get("announced_utc") or "", "%Y-%m-%dT%H:%M")
            except Exception:
                continue
            if when.strftime("%Y-%m-%dT%H:%MZ") > ko:
                continue
            mine.append((when, r))
        fin = [r for when, r in mine if when >= st]
        if not fin:
            continue
        out = _split(x.get("out"))
        have = {_norm_name(y.split("(")[0]) for y in out}
        # Out: 최종 보고 창 안의 것 + 그 전에 이미 Out 으로 내려진 올해 스냅 있는 선수(주중에 결장이 확정된 선수 — 최종 보고에도 Out 으로 실린다)
        for when, r in mine:
            if r["status"] == "Out" and (when >= st or r.get("snap_pct")) and _norm_name(r["player"]) not in have:
                out.append(_nm(r)); have.add(_norm_name(r["player"]))
        # Doubtful·Questionable: 최종 보고가 온 팀은 ESPN 이 지정 없는 선수를 Active 로 바꾼다 — 이번 주(직전 경기 다음 날부터 · _week_window_start) 행이 아직 Q/D 면 그 지정이 살아 있는 것
        # (16주차 DEN McGlinchey: 12-22 에 Questionable 로 오른 행이 최종 보고 뒤에도 날짜 그대로 Questionable)
        wk = [r for when, r in mine if when >= wk0]
        dbt = [_nm(r) for r in wk if r["status"] == "Doubtful" and _norm_name(r["player"]) not in have]
        q = [_nm(r) for r in wk if r["status"] == "Questionable" and _norm_name(r["player"]) not in have]
        x["out"], x["doubtful"], x["questionable"] = " · ".join(out), " · ".join(dbt), " · ".join(q)
        x["n_out"], x["n_doubtful"], x["n_questionable"] = len(out), len(dbt), len(q)
        x["n_starters_missing"] = sum(1 for y in out + dbt if "★" in y)
        x["final_pending"] = ""
        # 2026-12-29: 「QB 보고」 벌점은 예상 선발 본인이 Doubtful 일 때만(ph_injuries ⓑ 와 같은 규칙) — 백업 QB 의 Doubtful 은 메모만. 예상 선발 본인 행이 있으면 그 행이 대표
        _e = str(x.get("expected_qb") or "").strip()
        _qbs = [r for r in wk if r.get("pos") == "QB"]
        _ownq = next((r for r in _qbs if _e and (_same_person(_e, r["player"]) or _same_person(r["player"], _e))), None)
        qb = _ownq or (_qbs[0] if _qbs else None)
        _qbn = []
        if qb:
            x["qb_report"] = f'{qb["player"]} {qb["status"]}'
            if qb["status"] == "Doubtful":
                if x.get("qb_flag") or _ownq or not _e:
                    x["qb_flag"] = ((x.get("qb_flag") or "") + " · " if x.get("qb_flag") else "") + f'QB 보고 {qb["player"]} Doubtful'
                else:
                    _qbn = [f'QB 보고 {qb["player"]} Doubtful — 예상 선발 {_e} 본인이 아님(뛰는 QB 그대로) · 감점 없음']
        keep = [s_ for s_ in str(x.get("qb_note") or "").split(" · ") if s_ and "최종 지정 미발표" not in s_]
        x["qb_note"] = " · ".join(keep + _qbn + [f"최종 지정 = ESPN 기준(Out {len(out)} · Doubtful {len(dbt)} · Questionable {len(q)} · nflverse 부상 보고 갱신 전 — 주중 연습만 있고 지정 없는 선수는 출전)"])
        n += 1
    return n


def _espn_week_marks(wd, inj, rows):
    """「보고 없음」 팀(이번 주 부상 보고 행 0개)에 ESPN 이 이번 주 — 그 팀 직전 경기 다음 날(_week_window_start)부터 킥오프 전까지 — 올린 Doubtful/Questionable 을
    espn_week_doubtful·espn_week_questionable 열에 적는다(제자리 수정 · 그 밖의 팀은 빈 값). 2026-12-29(발행 세션 제보 · 17주차 BAL@CIN 첫 판): 주 초엔 구단 보고가
    자료에 없어 이번 주 정보가 ESPN 표시뿐이다. 표시 전용(「- 부상 참고」 줄 · 프롭 후보 제외) — 구단 지정이 아니라 결장 수·육각형·축·모델·각도 입력은 안 바꾼다.
    inj = injuries.csv dict 행들 · rows = inactives.csv dict 행들. 채운 팀 수를 돌려준다."""
    start = {}
    for g in rd(os.path.join(wd, "games.csv")):
        st = _final_report_start(g)
        if st:
            for t_, rest_ in ((g["away"], g.get("away_rest")), (g["home"], g.get("home_rest"))):
                start[t_] = (g.get("kickoff_utc") or "", _week_window_start(st, g.get("kickoff_utc") or "", rest_))

    def _split(s_):
        return [y.strip() for y in re.split(r"(?<=\))\s*·\s*", str(s_ or "")) if y.strip()]
    n = 0
    for x in inj:
        x["espn_week_doubtful"] = x["espn_week_questionable"] = ""
        t = x["team"]
        if x.get("final_pending") != NO_REPORT or t not in start:
            continue
        ko, wk0 = start[t]
        have = {_norm_name(y.split("(")[0]) for col in ("out", "doubtful", "questionable") for y in _split(x.get(col))}
        have |= {_norm_name(y) for y in str(x.get("espn_only_out") or "").split(" · ") if y.strip()}
        got = {"Doubtful": [], "Questionable": []}
        for r in rows:
            if r.get("team") != t or r.get("status") not in got or str(r.get("reason") or "").startswith(("IR", "Coach")):
                continue
            try:
                when = datetime.strptime(r.get("announced_utc") or "", "%Y-%m-%dT%H:%M")
            except Exception:
                continue
            if when < wk0 or (ko and when.strftime("%Y-%m-%dT%H:%MZ") > ko) or _norm_name(r["player"]) in have:
                continue
            v = r.get("snap_pct") or ""
            got[r["status"]].append(f'{r["player"]}({r.get("pos") or "?"}' + (f' · {"★" if r.get("star") == "1" else ""}스냅 {v}%' if v else "") + ")")
            have.add(_norm_name(r["player"]))
        x["espn_week_doubtful"], x["espn_week_questionable"] = " · ".join(got["Doubtful"]), " · ".join(got["Questionable"])
        n += bool(got["Doubtful"] or got["Questionable"])
    return n


def _main_qb_out_flag(inj, rows):
    """2026-12-25(수집·보드 제보 · 16주차 NE): 「QB 교체 정착 — 시즌 드롭백 최다 D.Maye(결장 아님) … 감점 없음」 이 Maye Out(Lower Leg) 과 한 줄에 같이 나옴.
    N4 개정(11/22)은 「시즌 주전이 결장이 아닐 때만」 교체 정착으로 본다 — ph_injuries 는 IR·nflverse 주간 보고만 봐서, ESPN 이 부상으로 Out/Doubtful 내린 주전
    (nflverse 갱신 전의 최종 지정 · 주간 보고 밖 장기 결장)을 놓친다. 시즌 주전 QB 가 ESPN Out/Doubtful(부상 사유 — 감독 결정(건강 제외)은 결장 아님)이거나
    out·doubtful 열에 있으면 교체 정착 문구를 지우고 백업 QB 선발(qb_flag · 모델 −4.5)로 되돌린다 — nflverse 최종 보고가 왔을 때 ph_injuries 가 내는 판정과 같다(13주차 NE).
    inj = injuries.csv dict 행들(제자리 수정) · rows = inactives.csv dict 행들. 바꾼 팀 수를 돌려준다."""
    bad = defaultdict(dict)
    for r in rows:
        why = str(r.get("reason") or "")
        if r.get("pos") == "QB" and r.get("status") in ("Out", "Doubtful") and why and not why.startswith("Coach"):
            bad[r.get("team")][r.get("player") or ""] = "IR" if why.startswith("IR") else f'ESPN {r["status"]}'
    n = 0
    for x in inj:
        note, main, exp = str(x.get("qb_note") or ""), x.get("season_main_qb") or "", x.get("expected_qb") or ""
        if "QB 교체 정착" not in note or not main or (exp and _same_person(main, exp)):
            continue
        st = next((v for k, v in bad.get(x.get("team"), {}).items() if _same_person(main, k)), "")
        if not st:
            for col, lab in (("out", "보고 Out"), ("doubtful", "보고 Doubtful")):
                if any("(QB" in y and _same_person(main, y.split("(")[0].strip()) for y in re.split(r"(?<=\))\s*·\s*", str(x.get(col) or ""))):
                    st = lab; break
        if not st:
            continue
        x["qb_note"] = re.sub(r"QB 교체 정착 — .*? · 새 주전으로 봄 · 감점 없음(?: · )?", "", note).strip(" ·")
        flag = f"백업 QB 선발 — 시즌 주전 {main} {st} 대신 예상 선발 {exp}(연속 선발 중이어도 주전이 결장이면 감점 유지)"
        rep = str(x.get("qb_report") or "")
        if ("Out" in rep or "Doubtful" in rep) and "QB 보고" not in str(x.get("qb_flag") or ""):
            flag += f" · QB 보고 {rep}"
        x["qb_flag"] = ((x.get("qb_flag") or "") + " · " if x.get("qb_flag") else "") + flag
        n += 1
    return n


_POS_GROUP = {"QB": "QB", "RB": "RB", "FB": "RB", "HB": "RB", "WR": "WR", "TE": "TE", "K": "K", "PK": "K", "P": "P", "LS": "LS",
              "T": "OL", "OT": "OL", "LT": "OL", "RT": "OL", "G": "OL", "OG": "OL", "LG": "OL", "RG": "OL", "C": "OL", "OL": "OL",
              "DE": "DL", "DT": "DL", "NT": "DL", "DL": "DL", "EDGE": "DL",
              "LB": "LB", "OLB": "LB", "ILB": "LB", "MLB": "LB",
              "CB": "DB", "S": "DB", "SS": "DB", "FS": "DB", "DB": "DB", "SAF": "DB"}


def _espn_name_map(cells, epos):
    """2026-12-25(수집 제보 · 16주차 SEA 「Irvin Charles」 주간 Questionable 과 ESPN 공식 비활성 「Irv Charles」 가 다른 사람으로 읽혀 Q 에 남고
    「ESPN 명단에만 Out」 에 또 나옴): 주간 보고 칸(「이름(포지션 · …)」)의 이름 → ESPN 명단 이름(정규화) 대응표.
    ① 정규화 이름이 같으면 그대로 ② 남은 것끼리는 성 + 이름 첫 글자가 같고, 두 쪽 포지션이 다 있으면 같은 포지션 묶음(애칭 Julius/JuJu 허용),
    한쪽이라도 없으면 이름이 앞 글자 포함 관계(Irv/Irvin · Cam/Cameron)일 때만. 한 명에 한 명만(둘이 겹치면 맞추지 않는다).
    epos = {ESPN 정규화 이름: 포지션}."""
    al, left = {}, []
    for y in cells:
        nm = y.split("(")[0].strip()
        k = _norm_name(nm)
        if not k or k in al:
            continue
        if k in epos:
            al[k] = k
        else:
            mp = re.search(r"\(([A-Za-z]+)", y)
            left.append((k, mp.group(1).upper() if mp else ""))
    free = [e for e in epos if e not in set(al.values())]
    cand = {}
    for k, pos in left:
        kt = k.split()
        if len(kt) < 2:
            continue
        hit = []
        for e in free:
            et = e.split()
            if len(et) < 2 or et[-1] != kt[-1] or et[0][:1] != kt[0][:1]:
                continue
            g1, g2 = _POS_GROUP.get(pos), _POS_GROUP.get(str(epos.get(e) or "").upper())
            if g1 and g2:
                if g1 != g2:
                    continue
            elif not (et[0].startswith(kt[0]) or kt[0].startswith(et[0])):
                continue
            hit.append(e)
        if len(hit) == 1:
            cand[k] = hit[0]
    for k, e in cand.items():
        if list(cand.values()).count(e) == 1:
            al[k] = e
    return al


def _overlay_official_out(wd):
    """2026-11-15(NFL 보드 제보 · KC Walker 주간 Questionable → 08:21 PT 공식 비활성 Out 인데 부상·QB 줄·선수 표는 Q): 주간 보고 Questionable/Doubtful
    선수가 ESPN 공식 비활성(official=1 · Out)이면 injuries.csv 의 그 열에서 out 열로 옮긴다(「당일 비활성」 꼬리) — 부상·QB 줄·선수 표 상태·🆕 Out 추가·
    ★주전 결장 수가 🏥 결장 명단 줄과 같은 값을 본다. 옮긴 수를 돌려준다."""
    p = os.path.join(wd, "injuries.csv")
    inj = rd(p)
    if not inj:
        return 0
    hdr = list(inj[0].keys())
    try:
        _nf = _espn_final_fill(wd, inj, rd(os.path.join(wd, "inactives.csv")))
        if _nf:
            print(f"  injuries: 최종 지정 미발표 {_nf}팀을 ESPN 지정으로 채움(nflverse 갱신 전)")
    except Exception as e:
        print(f"  ESPN 최종 지정 채우기 실패({type(e).__name__}: {e})")
    offs = defaultdict(set); _irn = set(); _espn = set(); _epos = defaultdict(dict)
    # 2026-12-26(수집·재발행 값 보고 · 16주차 CAR Ekwonu·Horn · SF Guerendo): ESPN Out 행의 발표 시각이 구단 최종 부상 보고보다 앞서면 그 Out 은 옛 값이다 —
    # 이번 주 최종 지정(Questionable/Doubtful)이 와 있는 팀은 구단 지정을 따른다(Out 으로 옮기지 않음). 최종 보고 뒤에 내려진 ESPN Out(토요일 강등)·당일 공식 비활성은 종전대로 옮긴다.
    _fst = {}; _stale = {}; _wk0 = {}
    for g in rd(os.path.join(wd, "games.csv")):
        _s0 = _final_report_start(g)
        if _s0:
            _fst[g["away"]] = _fst[g["home"]] = _s0
            for _t0, _r0 in ((g["away"], g.get("away_rest")), (g["home"], g.get("home_rest"))):
                _wk0[_t0] = _week_window_start(_s0, g.get("kickoff_utc") or "", _r0)   # 그 팀 「이번 주」 시작(직전 경기 다음 날) — 보고 없음 팀의 이번 주 ESPN Out 기준(2026-12-29)
    _wkm = re.search(r"w(\d+)$", os.path.basename(os.path.normpath(wd)))
    for r in rd(os.path.join(wd, "inactives.csv")):
        _ir = str(r.get("reason") or "").startswith("IR")
        if r.get("status") == "Out" and r.get("official") != "1" and r.get("team") in _fst:
            try:
                _w0 = datetime.strptime(r.get("announced_utc") or "", "%Y-%m-%dT%H:%M")
                if _w0 < _fst[r["team"]]:
                    _stale[(r["team"], _norm_name(r["player"]))] = (_w0, _ir)
            except Exception:
                pass
        if r.get("status") == "Out":
            _epos[r["team"]][_norm_name(r["player"])] = r.get("pos") or ""
        if r.get("status") == "Out":   # 2026-11-16(보드 제보 · LAC McConkey 주간 Q vs ESPN Out): ESPN 이 Out 으로 내린 선수는 당일 명단 발표 전에도 Out(주간 보고보다 새 지정)
            offs[r["team"]].add(_norm_name(r["player"]))
            if _ir:
                _irn.add((r["team"], _norm_name(r["player"])))
            elif r.get("official") != "1":
                _espn.add((r["team"], _norm_name(r["player"])))

    def _split(s):
        return [y.strip() for y in re.split(r"(?<=\))\s*·\s*", str(s or "")) if y.strip()]
    n = 0
    for x in inj:
        names = offs.get(x["team"])
        if not names:
            continue
        out, moved = _split(x.get("out")), []
        _al = _espn_name_map([y for col in ("out", "doubtful", "questionable") for y in _split(x.get(col))], _epos.get(x["team"]) or {})
        _final_here = (not x.get("final_pending")) and bool(_wkm) and str(x.get("report_week") or "") == str(int(_wkm.group(1)))   # 이번 주 최종 지정이 와 있는 팀
        _old = []
        for col in ("questionable", "doubtful"):
            keep = []
            for y in _split(x.get(col)):
                _k0 = _norm_name(y.split("(")[0])
                _hit = _k0 in _al
                if _hit and _final_here and (x["team"], _al.get(_k0, _k0)) in _stale:
                    _hit = False
                    _w1, _ir1 = _stale[(x["team"], _al.get(_k0, _k0))]
                    # 부상자 명단(IR) 선수가 구단 보고에 Questionable 이면 복귀 절차 중 — 경기 전 등록돼야 뛴다(「옛 값」 이 아니라 아직 명단에 있는 것)
                    _old.append(f'{y.split("(")[0].strip()}({"Questionable" if col == "questionable" else "Doubtful"} · '
                                + ("부상자 명단(IR) 복귀 절차 — 경기 전 등록돼야 출전" if _ir1 else f"ESPN Out 발표 {_w1:%m-%d}") + ")")
                (moved if _hit else keep).append((col, y) if _hit else y)
            x[col] = " · ".join(keep); x["n_" + col] = len(keep)
        if _old:
            x["qb_note"] = ((x.get("qb_note") or "") + " · " if x.get("qb_note") else "") + (
                "구단 최종 부상 보고 지정을 따름(ESPN 은 그보다 앞서 올린 Out 그대로): " + ", ".join(_old))
        if not moved:
            continue
        for col, y in moved:
            _k = (x["team"], _al.get(_norm_name(y.split("(")[0]), _norm_name(y.split("(")[0])))
            _tl = "IR" if _k in _irn else ("ESPN Out" if _k in _espn else "당일 비활성")
            out.append((y[:-1] + f" · {_tl})") if y.endswith(")") else y + f"({_tl})")
            if col == "questionable" and "★" in y and not x.get("final_pending"):   # Doubtful ★ 은 이미 세어져 있다
                x["n_starters_missing"] = int(fnum(x.get("n_starters_missing")) or 0) + 1
            nm_ = y.split("(")[0].strip()
            if "(QB" in y and _norm_name(nm_) == _norm_name(x.get("expected_qb") or ""):
                x["qb_report"] = f"{nm_} Out({_tl})"   # 2026-11-21(수집 제보 · ARI Beck 토요일 ESPN Out 이 「당일 비활성」 으로 찍힘): 꼬리표는 실제 지정 종류
                x["qb_flag"] = ((x.get("qb_flag") or "") + " · " if x.get("qb_flag") else "") + f"QB {nm_} Out({_tl})"
        x["out"] = " · ".join(out); x["n_out"] = len(out)
        n += len(moved)
    # 2026-12-26(수집·보드 값 보고 · 16주차 BAL S Hawkins ★75% · Back): 주간 보고에 없던 선수가 최종 보고 **뒤** ESPN 에서 부상으로 Out 이 되면(당일 공식 비활성 포함)
    # 「ESPN 명단에만 Out(건강 제외·스냅 없는 장기 결장 등)」 꼬리로만 가서 부상·QB 줄·표의 ★주전 결장 수(4)와 🏥 줄·보드(5)가 달랐다 →
    # 올해 스냅이 있고 사유가 부상(IR·감독 결정 아님)이며 발표가 최종 보고 뒤(또는 공식 비활성)인 선수는 out 열로 옮긴다. 최종 지정이 와 있는 팀만.
    # 2026-12-29(17주차 첫 판 — 지난주 지정을 뺀 뒤): 이번 주 부상 보고가 아직 없는 팀(「보고 없음」)도 같은 규칙, 기준 시각만 「이번 주 시작」(그 팀 직전 경기 다음 날).
    # 구단 보고가 없는 주 초엔 ESPN 이 이번 주에 내린 부상 Out 이 유일한 이번 주 값이다(CLE Collins ★67% Achilles · PIT Rudolph · LV Linderbaum 등 7명이 「ESPN 명단에만 Out」
    # 꼬리로만 가서 표의 ★주전 결장 수가 🏥 줄·육각형보다 적었다). 그 주 시작 전에 내려진 ESPN Out(지난주 값)·IR·감독 결정·올해 스냅 없는 선수는 종전대로 꼬리에 남는다.
    # 연습 보고만 온 팀(「미발표」)은 종전대로 손대지 않는다(연습 불참 수가 그 단계의 값).
    for x in inj:
        t_ = x["team"]
        _nor = x.get("final_pending") == NO_REPORT
        if (x.get("final_pending") and not _nor) or t_ not in _fst:
            continue
        _thr = _wk0.get(t_, _fst[t_]) if _nor else _fst[t_]
        cells = [y for col in ("out", "doubtful", "questionable") for y in _split(x.get(col))]
        al_ = _espn_name_map(cells, _epos.get(t_) or {})
        have_ = {al_.get(_norm_name(y.split("(")[0]), _norm_name(y.split("(")[0])) for y in cells}
        out, add = _split(x.get("out")), 0
        for r in rd(os.path.join(wd, "inactives.csv")):
            why_ = str(r.get("reason") or "")
            if r.get("team") != t_ or r.get("status") != "Out" or not r.get("snap_pct") or why_.startswith(("IR", "Coach")) or _norm_name(r["player"]) in have_:
                continue
            if r.get("official") != "1":
                try:
                    if datetime.strptime(r.get("announced_utc") or "", "%Y-%m-%dT%H:%M") < _thr:
                        continue
                except Exception:
                    continue
            _star = r.get("star") == "1"
            out.append(f'{r["player"]}({r.get("pos") or "?"} · {"★" if _star else ""}스냅 {r["snap_pct"]}% · {"당일 비활성" if r.get("official") == "1" else "ESPN Out"})')
            have_.add(_norm_name(r["player"])); add += 1
            if _star:
                x["n_starters_missing"] = int(fnum(x.get("n_starters_missing")) or 0) + 1
        if add:
            x["out"] = " · ".join(out); x["n_out"] = len(out); n += add
    try:
        _requalify_expected_qb(wd, inj, offs, _irn, _espn)
    except Exception as e:
        print(f"  예상 QB 재지정 실패({type(e).__name__}: {e})")
    try:
        _nq = _main_qb_out_flag(inj, rd(os.path.join(wd, "inactives.csv")))
        if _nq:
            print(f"  injuries: 시즌 주전 QB 결장(ESPN) {_nq}팀 — 교체 정착 문구를 백업 QB 선발(감점)로 되돌림")
    except Exception as e:
        print(f"  주전 QB 결장 재판정 실패({type(e).__name__}: {e})")
    # ESPN 명단에만 Out(주간 부상 보고 밖 — 건강 제외·스냅 없는 장기 결장): 표시 전용 열(선수 표 상태 칸·부상·QB 줄 꼬리) — 결장 수·모델·각도 입력은 안 바꾼다
    eo = defaultdict(list)
    for r in rd(os.path.join(wd, "inactives.csv")):
        if r.get("status") == "Out" and r["player"] not in eo[r["team"]]:
            eo[r["team"]].append(r["player"])
    if "espn_only_out" not in hdr:
        hdr.append("espn_only_out")
    for x in inj:
        _cells = [y for col in ("out", "doubtful", "questionable") for y in _split(x.get(col))]
        _al2 = _espn_name_map(_cells, _epos.get(x["team"]) or {})
        have = {_al2.get(_norm_name(y.split("(")[0]), _norm_name(y.split("(")[0])) for y in _cells}
        x["espn_only_out"] = " · ".join(nm for nm in eo.get(x["team"], []) if _norm_name(nm) not in have)
    # 2026-12-29: 「보고 없음」 팀에 ESPN 이 이번 주에 올린 Doubtful/Questionable — 표시 전용 열(「- 부상 참고」 줄 · 프롭 후보 제외) · 결장 수·모델·각도·육각형·축 입력은 안 바꾼다
    for _c in ("espn_week_doubtful", "espn_week_questionable"):
        if _c not in hdr:
            hdr.append(_c)
    for x in inj:   # 지난 보고 주차 참고 열(prev_*) — 위에서 out 열로 들어간 선수(이번 주 ESPN Out)는 뺀다(같은 선수를 Out 과 「지난 보고 지정」 에 두 번 적지 않는다)
        if x.get("prev_out") or x.get("prev_doubtful"):
            _ho = {_norm_name(y.split("(")[0]) for y in _split(x.get("out"))}
            for _c in ("prev_out", "prev_doubtful"):
                x[_c] = " · ".join(y for y in _split(x.get(_c)) if _norm_name(y.split("(")[0]) not in _ho)
            if not (x["prev_out"] or x["prev_doubtful"]):
                x["prev_week"] = ""
    try:
        _espn_week_marks(wd, inj, rd(os.path.join(wd, "inactives.csv")))
    except Exception as e:
        print(f"  ESPN 이번 주 표시 채우기 실패({type(e).__name__}: {e})")
    wcsv(p, hdr, [[x.get(k, "") for k in hdr] for x in inj])
    return n


ANGLE_NOTE = {   # 2026-10-17 — 각도별 실측 한 줄(예측시장 이후 24~25 기준 · 서술용). 정의·판정 기준은 picks.py 주석
    "A3": "결장 팀 반대 3점+ 이동 → 결장 팀 ATS(역사 없음 · 성적은 옆 「2026 실시간」)",
    "A4": "작년 플옵팀 언더독 1~8주 ML(18~25 24-14 +50% · 24~25 +4.6%p)",
    "A5": "3rd down 운 회귀 → 상대 ML(24~25 54-27 실제 67% vs 시장 56%)",
    "A6": "개장→마감 키 넘버 3·7 넘김 → 반대쪽 ATS(24~25 73-50 59%)",
    "A7": "홈 언더독 +7 이상 → 홈 ATS(24~25 29-15 66% · 18~23 54%)",
    "A8": "접전 .750+ 팀 ML(24~25 실제 68% vs 시장 57% · 18~23 0)",
    "A9": "12월~ 실외 Over(24~25 60% · 18~23 49%)",
    "A10": "색률 상위 8 수비의 상대 ML(색 팀은 시장보다 못 이김: 18~23 −4.7%p · 24~25 −3.4%p)",
    "A11": "경기 당일 비·뇌우 실외 Under(18~25 n77 총점 −3.9점 · 표본 적어 방향만)",
    "A12": "첫 선발 백업 QB 상대 7+ 페이버릿 ML(11~25 n63 시장 대비 +7.8%p · 방향만)",
    "A13": "러시 결장 손실 10점+ 팀의 상대 ATS(18~25 152-109 58.2% · 22~25 53.5%)",
    "A14": "결장으로 커버리지 15점+ 오른 팀의 상대 ATS(18~25 180-148 54.9% · 22~25 100-60 · 검정 뒤 발견 — 값만)",
}


def _angles_line(week, g):
    """경기 절 「- 🔎 관찰 각도」 — 이 경기의 각도 페이퍼(picks.csv, 미채점)와 실측 한 줄. 돈 아님 · 발행 세션은 ML 각도가 예측 승자와 같으면 소액 관심 근거로, 그 밖은 변수 한 줄."""
    allp = rd(os.path.join(DATA, "picks.csv"))
    rows = [r for r in allp if r.get("id", "").startswith(str(g.get("game_id", "")) + ":") and r.get("grade", "").startswith("각도 관찰") and not r.get("result")]

    def live(key):
        xs = [r for r in allp if r.get("grade", "").startswith("각도 관찰") and r.get("id", "").split(":")[-1] == key and r.get("result") in ("W", "L")]
        w = sum(1 for r in xs if r["result"] == "W")
        return f"2026 실시간 {w}-{len(xs) - w}"
    if not rows:
        return "- 🔎 관찰 각도(페이퍼 · 돈 아님): 해당 없음"
    parts = []
    for r in sorted(rows, key=lambda r: r["id"]):
        key = r["id"].split(":")[-1]
        parts.append(f'{key} {r["side"]}' + (f'({r["odds"]})' if r.get("market") == "ml" and r.get("odds") else "") + f' — {ANGLE_NOTE.get(key, r["grade"])} · {live(key)} · {r.get("note", "").split(" · ")[0]}')
    try:
        import picks as _P
        _w, _l, _p, _n, _dup, _cf = _P.angle_game_record([r for r in allp if r.get("id", "").split(":")[-1] not in _P.RETIRED_KEYS])   # 2026-11-15: 폐기 각도(A1·A2·A10)는 경기 단위 성적에서 제외
        parts.append(f"(경기 단위 2026: {_w}-{_l} · 겹친 각도는 1건 — {_n}건 중 겹침 {_dup} · 상충 {_cf}경기 제외)" if len(rows) >= 2 else "")
        parts = [x for x in parts if x]
    except Exception:
        pass
    # 2026-11-15(NFL 보드 제보 · LA@ARI A12): 꼬리가 「ML 각도면 소액 관심 근거 가능」 이라 A12 도 근거로 읽혔다 — A11·A12 는 11/5 사전 등록(d946c54) 「서술 전용 점수 0 · 30픽 판정」.
    # 소액 관심 근거가 되는 ML 각도는 A4·A5·A8 뿐(발행 스킬 10판 목록 그대로).
    _keys = {r["id"].split(":")[-1] for r in rows}
    return ("- 🔎 관찰 각도(페이퍼 · 돈 아님 · 20픽 판정 전(A11·A12·A13·A14 는 30픽) · 예측시장 이후 실측 기준): " + " / ".join(parts)
            + " ← ML 각도 A4·A5·A8 이 🔮 예측 승자와 같은 쪽이면 「소액 관심 · ML」 근거 가능(근거에 「관찰 각도 An」), 반대쪽·ATS·총점 각도는 「변수」 한 줄"
            + (" · A11·A12·A14 는 서술 전용(점수 0 · 30픽 판정 전 — 소액 관심 근거 아님 · 스프레드 픽 조건 아님 · 「변수」·정리 줄에만)" if _keys & {"A11", "A12", "A14"} else ""))


_ESPN_ONLY = {}


def _inj_ref_line(t, x):
    """「- 부상 참고 T」 줄 — 이번 주 부상 보고가 아직 없는 팀(final_pending 「보고 없음」)의 참고 값 두 가지(2026-12-29 · 표시 전용 — ★주전 결장 수·육각형·축·모델·각도에 안 넣는다):
    ① ESPN 이 이번 주에 올린 Doubtful/Questionable(구단 지정 아님) ② 지난 보고 주차의 Out/Doubtful(이번 주 지정 아님). 둘 다 없으면 "".
    부상·QB 줄 안에 넣지 않는 이유: 발행문 생성(gen_pub.roster_short)·재발행 판정(repub_check)이 그 줄의 「— Out: 이름(포지션 …)」 토막을 줄 끝까지 결장 명단으로 읽는다."""
    if x.get("final_pending") != NO_REPORT:
        return ""
    cells = lambda s: [y.strip() for y in re.split(r"(?<=\))\s*·\s*", str(s or "")) if y.strip()]
    grp = lambda pairs: " / ".join(f"{lab} {len(v)}: {' · '.join(v)}" for lab, v in pairs if v)
    parts = []
    e = grp((("Doubtful", cells(x.get("espn_week_doubtful"))), ("Questionable", cells(x.get("espn_week_questionable")))))
    if e:
        parts.append("ESPN 이번 주 표시(구단 지정 아님) " + e)
    p = grp((("Out", cells(x.get("prev_out"))), ("Doubtful", cells(x.get("prev_doubtful")))))
    if p and x.get("prev_week"):
        parts.append(f'{x["prev_week"]}주차 지정(지난 보고 · 이번 주 지정 아님) ' + p)
    if not parts:
        return ""
    return f"- 부상 참고 {t}(이번 주 부상 보고 전 · 값만 — ★주전 결장 수·육각형·축·모델에 안 넣음 · 발행 세션 웹 확인 대상): " + " // ".join(parts)


def _espn_only_out(wd, t, x):
    """부상·QB 줄 꼬리 — ESPN 명단엔 Out 인데 주간 보고·IR(올해 스냅 있는 선수) 목록엔 없는 선수 이름들(2026-11-15 보드 제보 · SF Brandon Aiyuk Personal:
    🏥 줄 Out 4 vs 부상·QB 줄 Out 3). 표시만 — 결장 수·모델·각도 입력은 안 바꾼다."""
    if wd not in _ESPN_ONLY:
        d = defaultdict(list); dp = defaultdict(dict)
        for r in rd(os.path.join(wd, "inactives.csv")):
            if r.get("status") == "Out" and r["player"] not in d[r["team"]]:
                d[r["team"]].append(r["player"]); dp[r["team"]][_norm_name(r["player"])] = r.get("pos") or ""
        _ESPN_ONLY[wd] = d; _ESPN_ONLY[(wd, "pos")] = dp
    _cells = [y.strip() for col in ("out", "doubtful", "questionable") for y in re.split(r"(?<=\))\s*·\s*", str(x.get(col) or "")) if y.strip()]
    # 2026-12-27(수집 제보 · 16주차 MIA 「Julius Brents」 주간 보고 ↔ ESPN 「JuJu Brents」): 별명 대응표(_espn_name_map)를 이 줄에도 — 같은 선수가 Out 목록과 「ESPN 명단에만 Out」 에 두 번 나옴
    _al = _espn_name_map(_cells, (_ESPN_ONLY.get((wd, "pos")) or {}).get(t) or {})
    have = {_al.get(_norm_name(y.split("(")[0]), _norm_name(y.split("(")[0])) for y in _cells}
    return [n for n in _ESPN_ONLY[wd].get(t, []) if _norm_name(n) not in have]


ANGLE_PLAIN = {   # 2026-11-15 Paul 「A4·N4 해당 이런 거 다 설명하게끔 풀어서 · 지금 성적도」 — (쉬운 이름, 뜻)
    "A3": ("결장 팀 쪽 관찰", "주전 결장이 확정된 팀의 반대쪽으로 스프레드가 3점 넘게 움직였으면 시장이 과하게 깎았다고 보고, 결장 팀이 스프레드를 넘기는지 보는 중"),
    "A4": ("작년 플레이오프 팀 언더독 관찰", "작년 플레이오프에 간 팀이 1~8주에 언더독이면 시장 기대보다 더 이기는지 보는 중"),
    "A5": ("3rd down 운 관찰", "3rd down 성공 순위가 공격 실력 순위보다 훨씬 좋은 팀은 운이 섞였다고 보고, 그 상대가 시장 기대보다 더 이기는지 보는 중(5~9주)"),
    "A6": ("키 넘버를 넘긴 이동 관찰", "스프레드가 개장 뒤 3점이나 7점을 넘어 움직였으면, 움직인 반대쪽이 스프레드를 넘기는지 보는 중"),
    "A7": ("홈 큰 언더독 관찰", "홈팀이 7점 넘는 언더독이면 홈팀이 스프레드를 넘기는지 보는 중"),
    "A8": ("접전에 강한 팀 관찰", "한 포제션(8점 이내) 승부를 75% 넘게 이긴 팀이 시장 기대보다 더 이기는지 보는 중"),
    "A9": ("겨울 실외 오버 관찰", "12월 이후 실외 경기는 총점이 기준보다 많이 나는지 보는 중"),
    "A11": ("비 오는 날 언더 관찰", "경기 당일 비·뇌우인 실외 경기는 총점이 기준보다 적게 나는지 보는 중"),
    "A12": ("첫 선발 백업 QB 상대 관찰", "처음 선발로 나오는 백업 QB 를 만난 7점 넘는 페이버릿이 시장 기대보다 더 이기는지 보는 중"),
    "A13": ("러시 결장 손실 관찰", "주력 러셔가 빠져 러시 점수(육각형)가 10점 넘게 깎인 팀은 스프레드를 못 넘기는 일이 많아, 그 상대가 스프레드를 넘기는지 보는 중"),
    "A14": ("커버리지 주전 결장 관찰", "커버리지 주전이 빠졌는데 남은 선수 기록만 보면 점수가 15점 넘게 오르는 팀은 실제로는 스프레드를 못 넘기는 일이 많아, 그 상대가 스프레드를 넘기는지 보는 중(값만)"),
}
ANGLE_USE = {"A4": "예측 승자와 같은 쪽이면 소액 관심 근거 가능", "A5": "예측 승자와 같은 쪽이면 소액 관심 근거 가능", "A8": "예측 승자와 같은 쪽이면 소액 관심 근거 가능",
             "A6": "값만(관찰 기록)", "A7": "값만(관찰 기록)", "A13": "값만(관찰 기록)"}   # 2026-12-27 스프레드 픽 중단
SP_HIST = {"A7": "역사 2018~25 106-82 56.4%", "A6": "역사 2024~25 73-50 59.3%", "A13": "역사 2018~25 152-109 58.2%(최근 4시즌 53.5%)"}


def _live_rec(allp, pred):
    xs = [r for r in allp if pred(r) and r.get("result") in ("W", "L", "P")]
    w, l, p = (sum(1 for r in xs if r["result"] == x) for x in ("W", "L", "P"))
    return f"{w}-{l}" + (f"-{p}" if p else ""), w + l


def _first_piece(note):
    """note 의 첫 토막(「 · 」 구분) — 괄호가 안 닫힌 채 끊기면 닫힐 때까지 다음 토막을 붙인다(2026-11-21 보드 제보 · ARI@KC A13 사유 괄호 안 닫힘)."""
    parts = str(note or "").split(" · ")
    out = parts[0] if parts else ""
    for nx in parts[1:]:
        if out.count("(") <= out.count(")"):
            break
        out += " · " + nx
    return out


def _spread_pick_line(week, g):
    """경기 절 「- 📏 스프레드 픽」(2026-11-15 Paul 「스프레드픽도 내자」 · 사전 등록 SP · 11주차~) — 조건(A7 홈 언더독 +7 · A6 키 넘버 넘긴 이동 반대쪽)이 걸린 경기만.
    발행문 「- 스프레드 픽:」 줄이 값·사유를 그대로 옮긴다. 이길 팀 예측·★·ML 판단과 무관 · 기록용(돈 아님)."""
    import picks as _P
    allp = rd(os.path.join(DATA, "picks.csv"))
    rows = {r["id"].split(":")[-1]: r for r in allp if r.get("id", "").startswith(str(g.get("game_id", "")) + ":") and r["id"].split(":")[-1] in ("A6", "A7", "A13", "SP") and not r.get("result")}
    rec, n = _live_rec(allp, lambda r: r.get("grade") == _P.SP_GRADE)
    tail = f" · 조건부 · 기록용(돈 아님 · 사전 등록 SP 전향 {n}/30픽 {rec} · 이길 팀 예측·★·ML 판단과 무관)"
    cs = [(k, rows[k]) for k in ("A7", "A6", "A13") if k in rows]
    if not cs:
        return "- 📏 스프레드 픽: 없음(걸린 조건 없음 — 홈 언더독 +7 이상 · 키 넘버 3·7 을 넘긴 이동의 반대쪽 · 러시 결장 손실 10점+ 팀의 상대)" + tail

    def why(k, r):
        lr, _ = _live_rec(allp, lambda x, k=k: x.get("id", "").split(":")[-1] == k)
        return f'{ANGLE_PLAIN[k][0].replace(" 관찰", "")}({_first_piece(r.get("note", ""))} · {SP_HIST[k]} · 올해 {lr})'
    if len({r["side"].split()[0] for _, r in cs}) > 1:
        return "- 📏 스프레드 픽: 없음(조건 상충 — " + " vs ".join(f'{r["side"]} 쪽 {why(k, r)}' for k, r in cs) + ")" + tail
    return f'- 📏 스프레드 픽: **{cs[0][1]["side"]}** — ' + " + ".join(why(k, r) for k, r in cs) + tail


def _gloss_line(week, g, a, h, ia, ih, m):
    """경기 절 「- 🗒️ 규칙 풀이」(2026-11-15 Paul 「A4·N4 해당 이런 거 다 설명하게끔 풀어서 · 지금 성적도」) — 이 경기에 걸린 관찰 각도·규칙을 쉬운 이름·뜻·지금 성적으로.
    발행문은 코드(A8·N4 …)만 쓰지 않고 이 문장을 풀어 쓴다(코드는 괄호 안 한 번)."""
    import picks as _P
    allp = rd(os.path.join(DATA, "picks.csv"))
    parts = []
    for r in sorted((r for r in allp if r.get("id", "").startswith(str(g.get("game_id", "")) + ":") and r.get("grade", "").startswith("각도 관찰") and not r.get("result")), key=lambda r: r["id"]):
        k = r["id"].split(":")[-1]
        if k not in ANGLE_PLAIN:
            continue
        lr, n = _live_rec(allp, lambda x, k=k: x.get("grade", "").startswith("각도 관찰") and x.get("id", "").split(":")[-1] == k)
        nm, mean = ANGLE_PLAIN[k]
        parts.append(f'{nm}({k}) — {mean} · 이 경기 {r["side"]} · 지금 성적 올해 {lr}({n}/{_P.ANGLE_TARGET.get(k, 20)}픽 판정)'
                     + (f' · {ANGLE_USE[k]}' if k in ANGLE_USE else ' · 서술 전용(판단 근거 아님)'))
    for t, x in ((a, ia), (h, ih)):
        if x.get("qb_flag"):
            parts.append(f'백업 QB 감점(N4) — 예상 선발 QB 가 시즌 주전이 아니거나 결장 보고면 모델 점수에서 4.5점을 뺀다(발행 확률은 시장 값이라 그대로) · 이 경기 {t}: {x["qb_flag"]}')
    if m.get("thin"):
        parts.append(f'값 얇음(N3 ※) — 올해 플레이 표본이 150 미만인 팀의 숫자는 근거로 쓰지 않고 서술만 · 이 경기 {m.get("thin_teams")}')
    return ("- 🗒️ 규칙 풀이(이 경기에 걸린 것 · 발행문에서 코드는 이 쉬운 이름·뜻·지금 성적으로 풀어 쓴다): " + " / ".join(parts)) if parts else "- 🗒️ 규칙 풀이: 이 경기에 걸린 관찰 각도·규칙 없음"


_ACT_SET = {}


def _mark_active(wd, game, t, s):
    """부상·QB 줄의 Questionable/Doubtful 목록에서 ESPN 이 Active 로 표시한 선수 괄호 끝에 「 · ESPN Active」(2026-11-26 발행 제보 · CHI@DET 09:04판: 🏥 줄은
    「Stevenson(Q → Active)」 인데 부상·QB 줄은 Questionable 그대로). 표시만 — injuries.csv·결장 수·모델·각도 입력은 안 바꾼다."""
    if not s:
        return s
    if (wd, game) not in _ACT_SET:
        d = defaultdict(set)
        for r in rd(os.path.join(wd, "inactives.csv")):
            if r.get("game") == game and r.get("status") == "Active":
                d[r["team"]].add(_norm_name(r["player"]))
        _ACT_SET[(wd, game)] = d
    names = _ACT_SET[(wd, game)].get(t) or set()
    if not names:
        return s
    out = []
    for y in [z.strip() for z in re.split(r"(?<=\))\s*·\s*", str(s)) if z.strip()]:
        nk = _norm_name(y.split("(")[0])
        hit = nk in names or (len(nk.split()) >= 2 and sum(1 for k in names if len(k.split()) >= 2 and k.split()[-1] == nk.split()[-1] and k[0] == nk[0]) == 1)
        out.append((y[:-1] + " · ESPN Active)") if hit and y.endswith(")") else (y + "(ESPN Active)" if hit else y))
    return " · ".join(out)


IN_GAME = "InGame"   # inactives.csv status — 킥오프 뒤에 내려진 Out(경기 중 부상). 「Out」 을 읽는 모든 곳(결장 수·★주전 결장·QB 결장 판정·새 정보·ESPN 명단에만 Out)이 건너뛴다


def _mark_in_game(rows, kos):
    """rows = inactives.csv 행 목록([game, team, player, pos, status, reason, detail, announced_utc, …]) · kos = {경기: 킥오프(UTC)}.
    발표 시각이 킥오프 뒤인 Out(IR·건강 제외 아님)을 IN_GAME 으로 바꾼다 — 경기 전 결장이 아니라 경기 중 이탈이다(예측은 킥오프에 동결 · 복기에서 「경기 전 결장」 으로 읽히면 안 됨).
    앞 판에서 킥오프 전 시각으로 이미 본 행은 발표 시각 보존(위)으로 그 시각을 지키므로 여기 안 걸린다. 바꾼 수를 돌려준다."""
    n = 0
    for r_ in rows:
        ko = kos.get(r_[0])
        if not ko or r_[4] != "Out" or not r_[7] or str(r_[5]).startswith(("IR", "Coach")):
            continue
        try:
            when = datetime.strptime(r_[7], "%Y-%m-%dT%H:%M")
        except Exception:
            continue
        if when > ko:
            r_[4] = IN_GAME; n += 1
    return n


def _inactives_line(wd, g, a, h):
    """경기 절 「- 🏥 결장 명단」 — ESPN 당일 명단(건강 제외 등) ∪ 주간 보고 Out(injuries.csv out 열). ESPN 당일 명단은 주중에 이미 Out 인
    선수를 생략한다(10/15 SEA@DEN ESPN 5/5 vs 공식 7/7 — Thomas★·Surratt·Surtain 누락, 발행 세션 제보). 발표 시각 = 당일 행 중 가장 이른 것."""
    rows = [r for r in rd(os.path.join(wd, "inactives.csv")) if r["game"] == f"{a}@{h}"]
    inj = {r["team"]: r for r in rd(os.path.join(wd, "injuries.csv"))}
    off = bool(rows) and all(r["official"] == "1" for r in rows if r["team"] in (a, h)) and any(r["team"] == a for r in rows) and any(r["team"] == h for r in rows)
    # 2026-11-15(보드 제보 · NE@DET 05:15판): 한 팀만 공식 명단이 들어온 「부분 발표」 를 통째로 「미발표」 로 찍던 것 → 팀별 발표 여부
    off_t = {t: any(r["team"] == t for r in rows) and all(r["official"] == "1" for r in rows if r["team"] == t) for t in (a, h)}
    ann_pt = "?"
    try:
        ko = datetime.strptime(g["kickoff_utc"], "%Y-%m-%dT%H:%MZ")
        kp = datetime.strptime(g["kickoff_pt"], "%H:%M")
        ds = [datetime.strptime(r["announced_utc"], "%Y-%m-%dT%H:%M") for r in rows if r["announced_utc"] and off_t.get(r["team"])
              and r["status"] == "Out" and not str(r.get("reason") or "").startswith("IR")]   # 2026-11-16(수집 제보 · 「발표 14:48」 = Active 행 시각): 발표 시각도 당일 Out 행에서만
        ds = [d for d in ds if 0 <= (ko - d).total_seconds() <= 4 * 3600]   # 2026-11-15: 며칠 전 날짜가 시각만 남아 「17:05 PT」 로 찍히던 것(JAX) — 발표된 팀의 당일 행만, 없으면 「?」
        if ds:   # 2026-11-26(발행 제보 · CHI@DET 09:04판 머리 「발표 08:33」 — 실제 CHI 08:36 · DET 08:33~08:51): 가장 이른 시각 하나가 아니라 이른~늦은 범위
            _lo, _hi = (kp - (ko - min(ds))).strftime("%H:%M"), (kp - (ko - max(ds))).strftime("%H:%M")
            ann_pt = _lo if _lo == _hi else f"{_lo}~{_hi}"
    except Exception:
        pass
    parts, stars = [], {}
    try:
        lsnap = _last_snap()
    except Exception:
        lsnap = {}

    def _pt(u):   # 발표 UTC → PT 시각(킥오프 4시간 안 것만 · 그 밖은 "")
        try:
            d = datetime.strptime(u, "%Y-%m-%dT%H:%M")
            return (kp - (ko - d)).strftime("%H:%M") if 0 <= (ko - d).total_seconds() <= 4 * 3600 else ""
        except Exception:
            return ""
    t_ann = {}
    for t in (a, h):
        _ts = sorted(x for x in (_pt(r["announced_utc"]) for r in rows if r["team"] == t and r["status"] == "Out") if x)
        t_ann[t] = (_ts[0] if _ts[0] == _ts[-1] else f"{_ts[0]}~{_ts[-1]}") if _ts else "?"
    def _ptd(u):   # 킥오프 4시간 밖 Active 행 = PT 날짜 + 「ESPN 표시」(2026-11-26 발행 제보 · CHI@DET: UTC 날짜가 찍혀 같은 저녁이 「11-25」·「11-26」 으로 갈리고 당일 확인 시각처럼 읽힘)
        try:
            d = datetime.strptime(u, "%Y-%m-%dT%H:%M")
            return (d - timedelta(minutes=((ko.hour * 60 + ko.minute) - (kp.hour * 60 + kp.minute)) % 1440)).strftime("%m-%d") + " ESPN 표시"
        except Exception:
            return str(u)[5:10]
    act = {t: {_norm_name(r["player"]): (_pt(r["announced_utc"]) or _ptd(r["announced_utc"])) for r in rows if r["team"] == t and r["status"] == "Active"} for t in (a, h)}
    # 2026-11-19(보드 제보 · HOU 주간 보고 「Jacob Hummel」 Q ↔ ESPN 「Jake Hummel」 Active): 이름 표기가 달라 출전 표시가 안 붙던 것 — 성·이름 첫 글자가 같은 Active 행이 그 팀에 하나뿐이면 같은 선수
    for t in (a, h):
        _keys = list(act[t])
        for col in ("questionable", "doubtful", "limited", "dnp"):
            for y in re.split(r"\)\s*·\s*", str(inj.get(t, {}).get(col) or "")):
                nk = _norm_name(y.split("(")[0].strip())
                if not nk or nk in act[t] or len(nk.split()) < 2:
                    continue
                c_ = [k for k in _keys if len(k.split()) >= 2 and k.split()[-1] == nk.split()[-1] and k[0] == nk[0]]
                if len(c_) == 1:
                    act[t][nk] = act[t][c_[0]]
    for t in (a, h):
        seen, names, n_star = set(), [], 0
        # 2026-12-27(수집 제보 · MIA Julius/JuJu Brents 가 🏥 줄에 두 번 · ★주전 결장 4 ← 실제 3): 주간 보고 이름 → ESPN 명단 이름 대응표로 같은 선수를 한 번만 센다
        _alh = _espn_name_map([y.strip() for col in ("out", "doubtful", "questionable") for y in re.split(r"\)\s*·\s*", str(inj.get(t, {}).get(col) or "")) if y.strip()],
                              {_norm_name(r["player"]): (r.get("pos") or "") for r in rows if r["team"] == t and r["status"] == "Out"})
        _nk = lambda nm_: _alh.get(_norm_name(nm_), _norm_name(nm_))   # noqa: E731
        rep_names = {_nk(y.split("(")[0].strip()) for col in ("out", "doubtful", "questionable")
                     for y in re.split(r"\)\s*·\s*", str(inj.get(t, {}).get(col) or "")) if y.strip()}
        for r in rows:
            if r["team"] != t or r["status"] != "Out":
                continue
            nk = _norm_name(r["player"])
            seen.add(nk)
            lv = lsnap.get((t, nk), 0)
            healthy = str(r["reason"]).startswith("Coach")
            # A2 Ⓑ(2026-11-05): 직전 경기 스냅 0 & 그 주 부상 보고에 없음(건강 제외) = 대체 출전 표본 — ★ 정의는 그대로, ★주전 결장 수·새 정보 후보에서만 뺀다
            sub = r["star"] == "1" and healthy and lv == 0 and nk not in rep_names
            n_star += r["star"] == "1" and not sub
            names.append(("★" if r["star"] == "1" else "") + f'{r["player"]}({r["pos"]}' + (f' · 스냅 {r["snap_pct"]}%' if r["snap_pct"] else "")
                         + f' · 직전 경기 {lv * 100:.0f}%'
                         + (" · 건강 제외" if healthy else (f' · {r["reason"]}' if r["reason"] else ""))
                         + (f' · 발표 {_pt(r["announced_utc"])}' if r["star"] == "1" and _pt(r["announced_utc"]) else "")
                         + (" · 대체 출전 표본(직전 경기 미출전·부상 보고 없음 — ★주전 결장 수·새 정보에서 제외)" if sub else "") + ")")
        for x in [y.strip() for y in re.split(r"\)\s*·\s*", str(inj.get(t, {}).get("out") or "")) if y.strip()]:
            nm = x.split("(")[0].strip()
            if _nk(nm) in seen:
                continue
            seen.add(_nk(nm))
            n_star += "★" in x
            names.append((x.rstrip(")") + " · 주간 보고)") if "(" in x else x + "(주간 보고)")
        stars[t] = n_star
        unk, plays = [], []
        for col in ("questionable", "doubtful"):
            for x in [y.strip() for y in re.split(r"\)\s*·\s*", str(inj.get(t, {}).get(col) or "")) if y.strip()]:
                nm = x.split("(")[0].strip()
                if _nk(nm) in seen:
                    continue
                if _norm_name(nm) in act[t]:   # 2026-11-15: ESPN 이 Active 로 표시한 주중 Q/D — 「미확인」 경고 대신 출전 표시(값만)
                    plays.append(("★" if "★" in x else "") + f'{nm}({"Q" if col == "questionable" else "D"} → Active {act[t][_norm_name(nm)]})')
                elif "★" in x:
                    unk.append(f'{nm}({"Q" if col == "questionable" else "D"})')
        # 2026-11-19(보드 제보 · IND Heck 08:22판 Q → 13:35 ESPN Active 뒤 Q 줄에서만 사라짐): 주간 보고가 지정을 지운 선수도 연습 보고(Limited·DNP)에 남아 있고 ESPN 이 당일 Active 로 찍었으면 출전 표시에 남긴다(값만)
        _shown = {_norm_name(p_.split("(")[0].lstrip("★")) for p_ in plays}
        for col, lab in (("limited", "연습 Limited"), ("dnp", "연습 DNP")):
            for x in [y.strip() for y in re.split(r"\)\s*·\s*", str(inj.get(t, {}).get(col) or "")) if y.strip()]:
                nm = x.split("(")[0].strip(); nk = _norm_name(nm)
                if nk in seen or nk in _shown or ":" not in str(act[t].get(nk) or ""):
                    continue
                _shown.add(nk)
                plays.append(("★" if "★" in x else "") + f'{nm}({lab} → Active {act[t][nk]})')
        _ig = [f'{"★" if r["star"] == "1" else ""}{r["player"]}({r["pos"]}{" · " + r["reason"] if r["reason"] else ""})' for r in rows if r["team"] == t and r["status"] == IN_GAME]
        parts.append(f'{t} Out {len(names)}' + (f' — {" · ".join(names)}' if names else "")
                     + (f' · 경기 중 이탈(킥오프 뒤 발표 — 결장 수·새 정보·QB 판정에서 제외): {", ".join(_ig)}' if _ig else "")
                     + (f' · 주중 Q/D → ESPN 출전 표시: {", ".join(plays)}' if plays else "")
                     + (f' · ⚠️ ★ 주중 Q/D 인데 ESPN 당일 명단에 없음: {", ".join(unk)} — 출전 여부 미확인(ESPN 이 생략하는 경로 있음 · 웹 확인 필수 · 「명단에 없으니 출전」으로 읽지 말 것)' if off_t[t] and unk else ""))
    if off:
        return (f'- 🏥 결장 명단(ESPN 공식 비활성 · 발표 {ann_pt} PT ∪ 주간 보고 Out): ' + " / ".join(parts)
                + f' · ★주전 결장 {a} {stars[a]} / {h} {stars[h]} — 값만(새 정보 여부는 판 시각 뒤 확정인지로) · 팀별 발표 {a} {t_ann[a]} / {h} {t_ann[h]} PT · ESPN 명단은 팀당 최근 25건(리그 injuries)이라 ⚠️ 미확인 표시만 웹 확인')
    if off_t[a] != off_t[h]:
        _in, _no = (a, h) if off_t[a] else (h, a)
        return (f'- 🏥 결장 명단(ESPN 부분 발표 — {_in} 공식 비활성 발표 {ann_pt} PT · {_no} 미발표(들어오면 리프레시) ∪ 주간 보고 Out): ' + " / ".join(parts)
                + f' · {_in} ★주전 결장 {stars[_in]} — 값만 · {_no} 는 주간 보고 Out 기준')
    return ('- 🏥 결장 명단(ESPN): 공식 비활성 미발표(킥오프 90분 전 발표 — 그때 리프레시하면 이 줄이 채워진다) · 주간 보고 Out 기준 '
            + " / ".join(parts)
            + f' · ★주전 결장(ESPN 명단 Out ∪ 주간 보고 Out) {a} {stars[a]} / {h} {stars[h]} — 값만(공식 비활성 발표 전)')   # 2026-11-25: 📌 결론 재료가 이 수를 그대로 쓴다


def ph_model(week, force=False):
    """게임별 모델 마진·총점·승률 vs 시장 → 엣지·판정. data/2026-wNN/model.csv"""
    wd = week_dir(week)
    rt = {r["team"]: r for r in rd(os.path.join(DATA, "ratings.csv"))}
    inj = {r["team"]: r for r in rd(os.path.join(wd, "injuries.csv"))}
    games = rd(os.path.join(wd, "games.csv"))
    lg = [fnum(r["pf_pg"]) for r in rt.values() if fnum(r["pf_pg"]) is not None]
    lg_ppg = sum(lg) / len(lg) if lg else 22.0
    rows = []
    for g in games:
        a, h = g["away"], g["home"]
        ra, rh = rt.get(a), rt.get(h)
        if not ra or not rh:
            continue
        oa, da, oh, dh = fnum(ra["off"]), fnum(ra["def"]), fnum(rh["off"]), fnum(rh["def"])
        margin = PLAYS * ((oh + da) - (oa + dh)) + (0.0 if g.get("neutral") == "1" else HFA)   # 홈 기준 기대 마진(중립 구장 HFA 0)
        qb_adj_h = -QB_ADJ if (inj.get(h, {}).get("qb_flag")) else 0.0
        qb_adj_a = -QB_ADJ if (inj.get(a, {}).get("qb_flag")) else 0.0
        margin += qb_adj_h - qb_adj_a
        total = 2 * lg_ppg + PLAYS * ((oh + da) + (oa + dh)) + qb_adj_h + qb_adj_a
        p_home = norm_cdf(margin / SD_MARGIN)
        thin = [t for t, r in ((a, ra), (h, rh)) if int(r.get(f"off_plays_{SEASON}") or 0) < THIN_PLAYS]
        mk_sp = fnum(g["spread_home"]); mk_sp = mk_sp if mk_sp is not None else fnum(g["nv_spread_line"]) and -fnum(g["nv_spread_line"])
        mk_tot = fnum(g["total"]) if fnum(g["total"]) is not None else fnum(g["nv_total_line"])
        # nflverse spread_line 은 홈 기준 「홈 − 원정」 기대 마진(양수 = 홈 페이버릿) → 홈 스프레드 = −spread_line
        edge_sp = None if mk_sp is None else margin - (-mk_sp)
        edge_tot = None if mk_tot is None else total - mk_tot
        def band(e, th):
            # 2026-09-28 백테스트(2024·2025 정규시즌 ~450경기): 모델 방향 ATS ≈ 45%, 괴리 3.5점+ 구간은 시장이 맞았다(2025 31%).
            # 그래서 모델−시장 괴리는 **베팅 후보가 아니라 관찰(페이퍼) 대상**이다. 실베팅은 Paul 판단(QB·뉴스·라인 이동)으로 place.
            if e is None:
                return "시장 결측"
            return "관찰(큰 괴리 — 페이퍼)" if abs(e) >= th[1] else "참고" if abs(e) >= th[0] else "시장 동조"
        sp_side = "" if edge_sp is None else (f"{h} {mk_sp:+g}" if edge_sp > 0 else f"{a} {-mk_sp:+g}")
        tot_side = "" if edge_tot is None else (f"Over {mk_tot:g}" if edge_tot > 0 else f"Under {mk_tot:g}")
        sp_grade, tot_grade = band(edge_sp, EDGE_SPREAD), band(edge_tot, EDGE_TOTAL)
        if thin:
            sp_grade += " ※"; tot_grade += " ※"
        p_cover = "" if edge_sp is None else round(norm_cdf(abs(edge_sp) / SD_MARGIN) * 100, 1)
        p_tot = "" if edge_tot is None else round(norm_cdf(abs(edge_tot) / SD_TOTAL) * 100, 1)
        rows.append([g["game_id"] or g["espn_id"], a, h, round(margin, 1), round(p_home * 100, 1), round(total, 1),
                     "" if mk_sp is None else mk_sp, "" if mk_tot is None else mk_tot,
                     "" if edge_sp is None else round(edge_sp, 1), sp_side, sp_grade, p_cover,
                     "" if edge_tot is None else round(edge_tot, 1), tot_side, tot_grade, p_tot,
                     qb_adj_a, qb_adj_h, "※" if thin else "", ",".join(thin)])
    wcsv(os.path.join(wd, "model.csv"),
         ["game_id", "away", "home", "model_margin_home", "p_home_win", "model_total", "mkt_spread_home", "mkt_total",
          "edge_spread", "spread_side", "spread_grade", "p_cover", "edge_total", "total_side", "total_grade", "p_total",
          "qb_adj_away", "qb_adj_home", "thin", "thin_teams"], rows)


RULES = [
    "N0. **모델은 베팅 신호가 아니다(2026-09-28 백테스트 확정).** 2024·2025 정규시즌 ~450경기에서 EPA 모델 방향 ATS ≈ 45%, 모델−시장 괴리 3.5점+ 구간은 시장이 맞았다(2025 15-33). 마감 라인 MAE 는 시장 10.1 < 모델 11.3. 단순 각도(홈독·디비전독·휴식·바이·목요일·실외 12월 등 19개, 2015~25 2,895경기)도 전부 50~54%·시즌 일관성 없음. → 모델·괴리는 **정보·리스크 서술과 페이퍼 추적**에만 쓴다.",
    "N1. **모델은 두 번째 의견(정보)이다** — 🔮 줄 아래 참고로만 적고(시장과 이길 팀이 엇갈리면 ⚠️), 판단·기록·별점 근거가 아니다(10판 2026-10-16 — 모델 등급 페이퍼 폐지, 2026-10-21 문구 정리). 모델 = EPA/플레이 팀 레이팅(2026 주차 감쇠 0.9 · 2025 사전확률 600플레이·30% 회귀) × 62플레이 + 홈 1.5점 + QB 교체 −4.5점. 축·가중치 실측은 표본(주 16경기)이 안 돼 하지 않는다 — MLB 에서 배운 것.",
    "N2. **10판(2026-10-16 Paul 「ML 전용 — 추천만, 모든 경기 예측」): 스프레드·총점은 어떤 형태로도 판단·기록하지 않는다.** 조건부 스프레드 픽(11주차~)은 2026-12-27 Paul 「중단하자」 로 끝(14-20-4 41% · 기준 52.4% 미달) — 「📏 스프레드 픽」 줄도 발행문 「- 스프레드 픽:」 줄도 없다. 규칙·각도 코드는 「🗒️ 규칙 풀이」 줄의 쉬운 이름·뜻·지금 성적으로 풀어 쓴다. 모델 등급(관찰·참고)·발행 방향·예상 점수·바람 언더·A1·A2 페이퍼 전부 중단. 근거(재검): 발행 방향 23-32(42%) · 「방향 = ML 픽 쪽」 2026 37%/2018~25 48% · 모델 3.5점+ 괴리 스프레드 101-132(43%)·총점 5점+ 82-92(47%, 2024~26) — 모두 손익분기(52.4%) 아래. 남는 것 = 🔮 ML 예측·★(시장) + 발행 예측 + 새 정보 조정, 페이퍼는 A3·A4 만.",
    "N3. **※ 값 얇음** — 어느 한 팀의 2026 플레이가 150 미만이면 그 팀 값에 ※ 얇음 — 근거로 쓰지 않고 서술만(MLB D13-8). ★ 는 시장 확률이라 얇음과 무관.",
    "N4. **QB 가 전부다** — 예상 선발 QB 가 시즌 주전과 다르거나 보고가 Out/Doubtful 이면 −4.5점을 모델에 넣고 리스크 첫 줄에 쓴다(예외 11/22: 주전이 결장이 아닌데 교체된 QB 가 최근 3경기 연속 선발이면 새 주전 — 감점 없음). 일요일 아침 최종 리프레시 전엔 「잠정」.",
    "N5. **리스크는 값만 적는다** — 휴식일·디비전·날씨(바람 15mph+·강수)·부상 수는 사실로만, 「그래서 이긴다/진다」로 단정하지 않는다(MLB B14·B10-1 교훈).",
    "N6. **목표는 기록·검증** — 10판부터 스프레드·총점 판단은 없고(N2) 실베팅도 다루지 않는다(2026-10-15 Paul 「추천만」). 성적은 ML 예측 적중(시장 ★별 · 발행 예측)과 페이퍼 각도(손익분기 = 그 ML 배당의 내재 확률)로 잰다(2026-10-21 문구 정리 — 옛 「스프레드·총점 −110 52.4% · placed vs suggested」).",
    "N7. **기록(10판)** — predictions.py 가 시장·모델·발행 ML 예측을 적고 화요일 채점(📊 시즌 성적 표 = 시장 ★별 · 발행 예측). picks.py 는 각도(A3 결장 팀 반대 3점+ 이동은 2026-11-17 폐기 — 기록만 남김)·**A4(작년 플옵팀 언더독 1~8주 ML — 2018~25 24-14 +50%, 20픽 판정)**·새 정보·관심(발행)만 페이퍼로 적는다. 실베팅은 다루지 않는다(추천만).",
    "N8. **판정 개정은 주 1회(화요일)** 결과를 보고 pending_rules.md 한 줄로 남긴 뒤에만 바꾼다. 같은 주 안에서 문턱을 손대지 않는다.",
    "N9. **캐시아웃·헤지·라이브 진입은 하지 않는다** — 북의 캐시아웃 가격은 공정가보다 5~10% 나쁘고, 헤지는 수수료를 두 번 낸다. 예외는 베팅 전제가 깨졌을 때(QB 부상 등)뿐(2026-09-28 PHI@CHI 전반 7-0 질문).",
    "N10. **발행은 claude.ai NFL 발행 세션이 한다(2026-09-29 Paul)** — 이 다이제스트를 붙여넣으면 경기별 발행문(예측·시장·뉴스 확인(웹)·**맞대결·📊 스탯 비교(말로, 전 행)·팀 비교·심판(2026-10-10 Paul 필수)**·맥락·결론·판단)을 쓰고 「판단: 패스/소액 관심/관심」(돈을 거느냐)을 낸다(10판 2026-10-16: 예상 점수·방향·스프레드/총점 판단 폐지 — ML 전용). 로컬은 check_nfl.py 로 숫자·형식을 대조하고 발행 예측(ML)·판단(관심(발행))을 기록한다. 발행 세션의 몫은 **최신 뉴스(QB 확정·새 부상·라인 이동) 확인** — 다이제스트 부상 보고는 전 주차 것일 수 있다.",
    "N11. **ML(이길 팀)이 주인공이다(2026-10-10 Paul 「티저는 버리고 ML에 집중」)** — 🔮 예측(시장 ML 무비그 확률·★)이 모든 경기의 첫 줄이고, 판단은 ML 로 기록한다(「판단: 관심 · ML · 팀 배당」 · 실베팅은 다루지 않음 — 2026-10-15). 2018~25 실측: 시장 페이버릿 ML 을 배당대로 걸면 ★★★★ −1.6% · ★★★ −1.9% · ★★ −3.1% · ★ −9.6%(언더독은 ★ 구간만 +4.3%) — 별이 많을수록 잘 맞지만 수수료 때문에 자동 베팅은 손해. 그래서 ML 집중 = 예측 정확도·새 정보·가격(DK vs Polymarket 더 싼 쪽) 쪽이지 페이버릿 자동 매수가 아니다.",
    "N12. **🧩 티저 다리는 폐지(2026-10-10 Paul 「티저는 별로」)** — 다이제스트·전달문·보드·발행문에 티저를 쓰지 않는다. 과거 페이퍼 기록(4주 3-0 · 소급 10-7)은 picks.csv 에 남지만 적립을 멈췄다. 맞대결·📊 스탯 비교(말로 — 값+32팀 순위+상위/중간/하위, 발행문이 그대로 옮김)·팀 비교·키커·심판·순위·흐름 블록(🤝🏟️🦵🧑‍⚖️)은 **값만** · **스프레드 「몇 점 차면 커버」 류 설명은 발행문에 쓰지 않는다(10/10 Paul 「쓸데없는 정보」)** · — 백테스트에서 시장을 이긴 적이 없다(리턴매치 51.5% · 작년 성적 50.3% · 일정 15항목 잡음).",
]


_SKC_T = {}   # 색 맥락 줄의 그 주 순위표(한 번 실행에 한 번 계산)


def ph_digest(week, force=False):
    wd = week_dir(week)
    games = rd(os.path.join(wd, "games.csv"))
    model = {r["game_id"]: r for r in rd(os.path.join(wd, "model.csv"))}
    inj = _attach_official_active(wd, {r["team"]: r for r in rd(os.path.join(wd, "injuries.csv"))})
    rt = {r["team"]: r for r in rd(os.path.join(DATA, "ratings.csv"))}
    P26, P25, FTN = _press_by_team(SEASON), _press_by_team(SEASON - 1), _ftn_by_team()
    PRO = _team_profile()
    RS = _real_stats()
    NAMES = _espn_names(wd)
    try:
        import predictions as PR
        PRED = {k: v[1] for k, v in PR.compute(week).items()}
    except Exception as e:
        log(f"  예측 계산 실패: {type(e).__name__}")
        PRED = {}
    FROZEN = set()
    try:   # 시작·종료 경기는 가격이 빠져 시장 예측이 안 나온다 → 킥오프 때 동결된 predictions.csv 시장 행으로 🔮 를 채운다(표시 전용 · 2026-12-25)
        _stg = {f'{g["away"]}@{g["home"]}' for g in games if _started(g)}
        for r in rd(PR.path(week)):
            if r.get("src") == "시장" and r.get("game") in _stg and r.get("p_pick") and r.get("score_away") and r.get("score_home") \
                    and not (PRED.get(r["game"]) or {}).get("시장"):
                PRED[r["game"]] = dict(PRED.get(r["game"]) or {}, 시장=dict(pick=r["pick"], p=float(r["p_pick"]), sa=float(r["score_away"]), sh=float(r["score_home"])))
                FROZEN.add(r["game"])
    except Exception as e:
        log(f"  동결 예측 채우기 실패: {type(e).__name__}")
    now = datetime.now()
    L = [f"# NFL {SEASON} Week {week} — 주간 다이제스트 (생성 {now:%m-%d %H:%M} PT · ESPN DraftKings 라인 · nflverse EPA)", ""]
    _fin = sum(1 for g in games if g.get("status") in ("STATUS_FINAL", "STATUS_IN_PROGRESS"))
    if _fin:
        L += [f"> ⚠️ 이 판은 이번 주 {_fin}경기가 시작·종료된 뒤 생성됐다. 레이팅·모델·📈·📊·순위는 **{week}주차 결과를 뺀 값**(AS-OF {week}주, 2026-10-11 누수 차단)이고, 끝난 경기의 DK 가격 칸은 비어 있다. 채점·관찰 기록은 킥오프 전 판 값으로만.", ""]
    L += ["## 운용 규칙(N)", ""] + [f"- {r}" for r in RULES] + [""]
    import context_blocks as CB
    import stat_compare as SC
    L += CB.collection_check(week, games, inj, rt, wd)
    try:
        import predictions as _PR
        L += _PR.season_block(week)   # 📊 시즌 성적(2026-10-11 Paul)
    except Exception as e:
        log(f"  시즌 성적 블록 실패: {type(e).__name__}")
    prev_state = CB.load_state(week); prev_stamp = prev_state.pop("_stamp", "?"); new_state = {}
    # 서열표 — |엣지| 큰 순
    L += ["## 🏁 서열표 — 스프레드 엣지 순(모델 − 시장, 홈 기준 점)", "",
          "| # | 경기 | 킥오프 ET(PT) | 시장 스프레드(홈) | 모델 마진(홈) | 엣지 | 스프레드 판정 | 시장 총점 | 모델 총점 | 엣지 | 총점 판정 | ※ |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    order = sorted(games, key=lambda g: -abs(fnum(model.get(g["game_id"] or g["espn_id"], {}).get("edge_spread")) or 0))
    for i, g in enumerate(order, 1):
        m = model.get(g["game_id"] or g["espn_id"], {})
        L.append(f'| {i} | {g["away"]}@{g["home"]} | {g["kickoff_et"]} ({g["kickoff_pt"]} PT) | {m.get("mkt_spread_home", "")} | {m.get("model_margin_home", "")} | '
                 f'{m.get("edge_spread", "")} | {m.get("spread_side", "")} · {m.get("spread_grade", "")} | {m.get("mkt_total", "")} | {m.get("model_total", "")} | '
                 f'{m.get("edge_total", "")} | {m.get("total_side", "")} · {m.get("total_grade", "")} | {m.get("thin", "")} |')
    L.append("")
    # 레이팅 표
    L += ["## 📊 팀 레이팅(EPA/플레이 · 공격 높을수록 좋음 / 수비 낮을수록 좋음 · 순마진/경기)", "",
          "| 팀 | 공격 | 패스 | 러시 | 수비 | 패스 | 러시 | 순마진 | 2026 플레이 | PF/PA |", "|---|---|---|---|---|---|---|---|---|---|"]
    for r in sorted(rt.values(), key=lambda r: -fnum(r["net_pts_per_game"])):
        L.append(f'| {r["team"]} | {fnum(r["off"]):+.3f} | {fnum(r["off_pass"]):+.3f} | {fnum(r["off_rush"]):+.3f} | {fnum(r["def"]):+.3f} | {fnum(r["def_pass"]):+.3f} | {fnum(r["def_rush"]):+.3f} | {fnum(r["net_pts_per_game"]):+.1f} | {r[f"off_plays_{SEASON}"]} | {r["pf_pg"]}/{r["pa_pg"]} |')
    L.append("")
    # 경기별
    for g in order:
        a, h = g["away"], g["home"]
        m = model.get(g["game_id"] or g["espn_id"], {})
        L += [f'## {a}@{h}  {g["kickoff_et"]} ET ({g["kickoff_pt"]} PT) · {g["venue"]} · {g["roof"] or "?"} · {a} {g["away_rec"]} / {h} {g["home_rec"]}'
              + (" · 디비전" if g.get("div_game") == "1" else "") + (" · **중립 구장(홈 이점 0)**" if g.get("neutral") == "1" else ""), "",
              f'- 팀: **{NAMES.get(a, a)}**({TEAM_KR.get(a, a)}) @ **{NAMES.get(h, h)}**({TEAM_KR.get(h, h)}) · 로고는 보드(Artifact)에서']
        gd, _ptail = price_fill(g, wd)      # 시작·종료 경기 = 가격 칸이 비어 있다 → 표시용 사본(마감 · 없으면 킥오프 전 마지막 판 값)
        L += _predict_line(a, h, PRED.get(f"{a}@{h}"), frozen=f"{a}@{h}" in FROZEN)
        cur = CB.snapshot(gd, m, inj); _prev = prev_state.get(f"{a}@{h}")
        if _prev and gd is not g and "?" in str(_prev.get("ml", "")):
            _prev = dict(_prev, ml=cur["ml"])     # 직전 판이 빈 값(?/?)으로 찍힌 시작 경기 — 「?/? → 값」 을 변동으로 적지 않는다
        ch = CB.changes_line(_prev, cur, prev_stamp)
        if ch: L.append(ch)
        new_state[f"{a}@{h}"] = cur
        if L[-1] != "": L.append("")
        _mla, _mlh, _mlt = gd.get("ml_away") or "?", gd.get("ml_home") or "?", _ptail
        L.append(f'- 시장({g["odds_provider"] or "DK"}): 스프레드 홈 {m.get("mkt_spread_home", "?")} · 총점 {m.get("mkt_total", "?")} · ML {a} {_mla} / {h} {_mlh}{_mlt}'
                 + (f' · nflverse 라인 {g["nv_spread_line"]}/{g["nv_total_line"]}' if g["nv_spread_line"] else ""))
        L += _price_block(a, h, g, [x for x in rd(os.path.join(wd, "line_history.csv")) if x["game"] == f"{a}@{h}"])
        ra, rh = rt.get(a, {}), rt.get(h, {})
        L.append(f'- 레이팅: {a} 공격 {fnum(ra.get("off", 0)):+.3f}(패 {fnum(ra.get("off_pass", 0)):+.3f}/러 {fnum(ra.get("off_rush", 0)):+.3f}) · 수비 {fnum(ra.get("def", 0)):+.3f}(패 {fnum(ra.get("def_pass", 0)):+.3f}/러 {fnum(ra.get("def_rush", 0)):+.3f}) · 순마진 {fnum(ra.get("net_pts_per_game", 0)):+.1f} · PF/PA {ra.get("pf_pg")}/{ra.get("pa_pg")}')
        L.append(f'- 레이팅: {h} 공격 {fnum(rh.get("off", 0)):+.3f}(패 {fnum(rh.get("off_pass", 0)):+.3f}/러 {fnum(rh.get("off_rush", 0)):+.3f}) · 수비 {fnum(rh.get("def", 0)):+.3f}(패 {fnum(rh.get("def_pass", 0)):+.3f}/러 {fnum(rh.get("def_rush", 0)):+.3f}) · 순마진 {fnum(rh.get("net_pts_per_game", 0)):+.1f} · PF/PA {rh.get("pf_pg")}/{rh.get("pa_pg")}')
        L.append(f'- 모델: 홈 마진 {m.get("model_margin_home", "?")} · 홈 승률 {m.get("p_home_win", "?")}% · 총점 {m.get("model_total", "?")}'
                 + (f' · QB 조정 {a} {m.get("qb_adj_away")} / {h} {m.get("qb_adj_home")}' if (fnum(m.get("qb_adj_away")) or fnum(m.get("qb_adj_home"))) else ""))
        # 10판(2026-10-16 Paul 「ML 전용」): 스프레드·총점 엣지·등급 줄 삭제 — 재검 모델 큰 괴리 ATS 43%·총점 47%(2024~26), 발행 방향 42%
        ia, ih = inj.get(a, {}), inj.get(h, {})
        for t, x in ((a, ia), (h, ih)):
            L.append(f'- 부상·QB {t}: 예상 QB {x.get("expected_qb") or "?"}(시즌 주전 {x.get("season_main_qb") or "?"})'
                     + (f' ⚠️ {x["qb_flag"]}' if x.get("qb_flag") else "") + (f' · ⓘ {x["qb_note"]}' if x.get("qb_note") else "")
                     + (' · ⚠️ 이번 주 부상 보고 아직 없음(첫 연습 보고 전이거나 부상 보고 자료 갱신 전 — 월요일 경기·주 초 첫 판 등) — 발행 세션 웹 확인 필수' if x.get("final_pending") == NO_REPORT else
                        f' · ⚠️ 최종 지정 미발표 — 연습 보고 DNP {x.get("n_dnp", 0)}' + (f'({x["dnp"]})' if x.get("dnp") else "")
                        + f' · Limited {x.get("n_limited", 0)}' + (f'({x["limited"]})' if x.get("limited") else "") + ' — 발행 세션 웹 확인 필수'
                        if x.get("final_pending") else
                        f' · Out {x.get("n_out", 0)} / Doubtful {x.get("n_doubtful", 0)} / Questionable {x.get("n_questionable", 0)}')
                     + (f' — Out: {x["out"]}' if x.get("out") else "") + (f' — Doubtful: {_mark_active(wd, f"{a}@{h}", t, x["doubtful"])}' if x.get("doubtful") else "")
                     + (f' — Questionable: {_mark_active(wd, f"{a}@{h}", t, x["questionable"])}' if x.get("questionable") else "")
                     + (f' · ★주전급(스냅 60%+) {"Out/Doubtful" if not x.get("final_pending") else "IR·명단 결장(이번 주 보고 전)" if x.get("final_pending") == NO_REPORT else "연습 불참"} {x["n_starters_missing"]}명'
                        if str(x.get("n_starters_missing") or "0") not in ("0", "") else "")
                     + ((lambda _eo: f' · ESPN 명단에만 Out {len(_eo)}: {" · ".join(_eo)}(주간 부상 보고 밖 — 건강 제외·스냅 없는 장기 결장 등 · 🏥 줄 Out 수엔 포함)' if _eo else "")(_espn_only_out(wd, t, x)))
                     + (f' (보고 {x.get("report_week")}주차)' if x.get("report_week") and str(x.get("report_week")) != str(week) else ""))
        for t, x in ((a, ia), (h, ih)):   # 2026-12-29: 이번 주 부상 보고가 없는 팀의 참고 값(ESPN 이번 주 표시 · 지난 보고 주차 지정) — 표시 전용 줄
            _rl = _inj_ref_line(t, x)
            if _rl:
                L.append(_rl)
        try:   # 🧾 백업·대체 선수 기록 — 2026-12-24 Paul 「백업 쿼터백이 뛸 때 성적 · 대학 성적이라도 · 다른 선수들도」(값만 · scripts/backup_log.py)
            import backup_log as _BL
            L += _BL.digest_lines(a, h, ia, ih, week=week)
        except Exception as _e:
            L.append(f"- 🧾 백업·대체 선수 기록: 계산 실패({type(_e).__name__})")
        try:   # 📰 팀 소식 · 공식 선수 이동 — 2026-12-24 Paul 「수집범위 넓혀보자」 → 후보 1·2번 「ㄱㄱ」(값만 · scripts/team_news.py)
            import team_news as _TN
            L += _TN.digest_lines(a, h, wd, g.get("kickoff_utc") or "")
        except Exception as _e:
            L.append(f"- 📰 팀 소식 · 공식 선수 이동: 계산 실패({type(_e).__name__})")
        try:   # 💱 Kalshi · 🧮 ESPN FPI · 📐 스페셜팀·패스 성향 — 2026-12-24 Paul 「모두진행」(수집 범위 확대 후보 3·4·5·8번 · 값만 · scripts/wide_values.py)
            import wide_values as _WV
            L += _WV.digest_lines(a, h, wd, g, week)
        except Exception as _e:
            L.append(f"- 💱 Kalshi · 🧮 FPI · 📐 스페셜팀·패스 성향: 계산 실패({type(_e).__name__})")
        try:   # 🧱 바닥선 선수 프롭 — 2026-12-24 Paul 「nfl도 선수프롭더해줘」 → 계획 → 「이대로」(값만 · 사전 등록 2f37268 · scripts/props_floor.py)
            import props_floor as _PF
            L += _PF.digest_lines(a, h, ia, ih, gd, week)
        except Exception as _e:
            L.append(f"- 🧱 바닥선 선수 프롭: 계산 실패({type(_e).__name__})")
        L.append(_inactives_line(wd, g, a, h))    # 🏥 ESPN 공식 비활성 명단 — 2026-10-15 Paul 「여기서 수집」
        L.append(_angles_line(week, g))             # 🔎 관찰 각도(페이퍼) — 2026-10-17 Paul 「발행 시 반영되도록」
        try:
            import picks as _PK
            if week >= 11 and _PK.sp_active(g):     # 📏 스프레드 픽 — 2026-11-15 Paul(사전 등록 SP · 11주차부터) · 2026-12-27 Paul 「중단하자」 → 그 뒤 킥오프 경기는 줄 없음
                L.append(_spread_pick_line(week, g))
            L.append(_gloss_line(week, g, a, h, ia, ih, m))   # 🗒️ 규칙 풀이 — 2026-11-15 Paul 「코드 풀어서 · 지금 성적도」
            import team_hex as _TH                           # 🔷 선수 육각형 — 2026-11-15 Paul 「nfl 더 정교하게 비교 · 선수 위주로 · 보드에 육각형」(값만)
            L.append(_TH.digest_line(a, h, _TH.week_values(week).get(f"{a}@{h}")))
            import team_track as _TT                         # 📒 팀별 기록 — 2026-11-16 Paul 「nfl도 넣어」(추적기 「팀별」 시트 값 · 값만)
            L.append(_TT.digest_line(a, h, show_sp=week >= 11 and _PK.sp_active(g)))
        except Exception as _e:
            L.append(f"- 🗒️ 규칙 풀이: 계산 실패({type(_e).__name__})")
        if g.get("neutral") == "1":                 # 🌍 국제·중립 경기 — 2026-10-18 Paul 「런던 게임 확실히 반영」
            L.append(f'- 🌍 **국제·중립 경기**: {g.get("venue", "?")} · 킥오프 {g.get("kickoff_pt", "?")} PT({g.get("kickoff_et", "?")} ET) · 홈 이점 0(모델 반영) · 양 팀 모두 원정·시차 — '
                     '2018~25 중립 경기 37: 페이버릿 ML 24-13(실제 65% vs 시장 63%) · ATS 19-18 · 언더 21-16 = 시장대로(축 아님) · '
                     '**발행은 전날(토요일)** — 킥오프(런던 06:30 PT) 뒤 발행은 기록용(집계 제외)')
        try:   # 🧭 축 비교 8개 — 2026-12-28 Paul 「nfl은 축을만들어서 다시 개조」「농구나 야구처럼」「NFL 축 이대로 진행해」(값만 — 예측 확률·★·판단 근거 아님 · 사전 등록 c9e2b94 · scripts/axes.py · 2026 시즌 17주차부터)
            import axes as _AX
            if _AX.active(week):
                L += _AX.digest_lines(a, h, week)
        except Exception as _e:
            L.append(f"- 🧭 축 비교: 계산 실패({type(_e).__name__})")
        L += SC.build(a, h, RS, PRO, rt, inj, g)   # 📊 스탯 비교(말로) — 2026-10-10 Paul 「숫자만 있어 이해 어려움」
        L += SC.player_tables(a, h, RS, inj, g)    # 🧑‍🤝‍🧑 팀별 선수 표 — 2026-10-12 Paul 「선수별 스탯 표로」
        L += SC.defense_tables(a, h, RS, inj, g, week)   # 🛡️ 수비 선수 표 — 2026-10-18 Paul 「수비 비교는 안 해도 되나」
        _sec_start = max((i for i, _l in enumerate(L) if _l.startswith("## ")), default=0)
        L += SC.conclusion_line(a, h, L[_sec_start:], inj, m, g)   # 📌 결론 재료(자동) — 2026-10-14 Paul 「MLB 처럼」
        L += CB.h2h_block(a, h) + CB.team_compare_block(a, h, rt) + CB.kicker_block(a, h, g) + CB.referee_block(g)
        L += _balance_table(a, h, gd, RS, inj, P26, PRO)
        L += _real_stats_block(a, h, RS, inj, gd, m)
        L += _matchup_table(a, h, PRO, P26, inj)
        for o_, d_, x in ((a, h, ia), (h, a, ih)):
            L.append(_pass_matchup_lines(o_, d_, x.get("expected_qb"), P26, P25, FTN))
        hist = [x for x in rd(os.path.join(wd, "line_history.csv")) if x["game"] == f"{a}@{h}" and (x.get("spread_home") or x.get("total"))]   # 값 없는 판(킥오프 뒤) 제외
        if len(hist) >= 2 and (hist[0]["spread_home"] != hist[-1]["spread_home"] or hist[0]["total"] != hist[-1]["total"]):
            L.append(f'- 라인 이동: 스프레드(홈) {hist[0]["spread_home"]} → {hist[-1]["spread_home"]} · 총점 {hist[0]["total"]} → {hist[-1]["total"]} ({hist[0]["pulled_at"]} → {hist[-1]["pulled_at"]}) — 정보(뉴스 반영), 방향 근거 아님')
        wx = f'{g["weather"]} {g["temp_f"]}°F' if g["weather"] else (f'{g["temp_f"]}°F(날씨 문구 없음)' if g.get("temp_f") else "예보 없음")
        L.append(f'- 맥락(값만 — N5): 휴식 {a} {g["away_rest"] or "?"}일 / {h} {g["home_rest"] or "?"}일 · 날씨 {wx} · 지붕 {g["roof"] or "?"}'
                 + (" · ⚠️ 목요일 경기(짧은 휴식)" if any(str(x) == "4" for x in (g["away_rest"], g["home_rest"])) else ""))
        try:   # 2026-11-22 Paul 「색 관련은 더 파줘봐」 → 「추천대로」: 색 맥락 한 줄(값만 — 예측·★·판단·스프레드 픽 무관 · scripts/sack_context.py)
            import sack_context as _SKC
            if week not in _SKC_T:
                _SKC_T[week] = _SKC.week_table(week, {r_["team"]: (r_.get("expected_qb") or "") for r_ in rd(os.path.join(wd, "injuries.csv"))})
            _sl = _SKC.digest_line(a, h, week, {a: ia, h: ih}, _SKC_T[week])
            if _sl:
                L.append(_sl)
        except Exception as _e:
            L.append(f"- 🧱 색 맥락: 계산 실패({type(_e).__name__})")
        risks = []
        if ia.get("qb_flag"): risks.append(f'{a} {ia["qb_flag"]} → 모델 −{QB_ADJ}점')
        if ih.get("qb_flag"): risks.append(f'{h} {ih["qb_flag"]} → 모델 −{QB_ADJ}점')
        for t, x in ((a, ia), (h, ih)):
            if x.get("qb_note"): risks.append(f'{t} {x["qb_note"]}')
        if g.get("neutral") == "1": risks.append("중립 구장 — 홈 이점 0")
        if m.get("thin"): risks.append(f'※ 값 얇음 {m.get("thin_teams")} — 후보 제외')
        if g["roof"] in ("outdoors", "open", "") and re.search(r"rain|snow|storm|shower", g["weather"], re.I): risks.append(f'실외 강수 예보({g["weather"]}) — 총점 쪽 참고')
        L.append("- 리스크: " + (" · ".join(risks) if risks else "자동 항목 없음") + " · 〔직접 서술 — 값만, 단정 금지〕")
        L.append("")
    try:   # 2026-12-26 Paul 「진행해」: 경기 절 🔁 재발행 판정 줄(직전 발행 대비 이길 팀·별·판단 근거 각도·스프레드 픽·주전 결장 수/QB — 값만 · 시작한 경기는 없음)
        import repub_check as _RC
        L = _RC.annotate(L, wd, {f'{g["away"]}@{g["home"]}' for g in games if _started(g)})
    except Exception as e:
        log(f"  재발행 판정 줄 실패: {type(e).__name__}")
    out = os.path.join(wd, "DIGEST.md")
    txt = "\n".join(L)
    open(out + ".tmp", "w", encoding="utf-8").write(txt); os.replace(out + ".tmp", out)
    snap = os.path.join(wd, f"DIGEST-{now:%m%d-%H%M}.md")
    open(snap, "w", encoding="utf-8").write(txt)
    new_state["_stamp"] = f"{now:%m-%d %H:%M}"; CB.save_state(week, new_state)   # 🆕 직전 판 변동용(2026-10-10)
    log(f"  wrote {os.path.relpath(out, ROOT)} ({len(L)} lines) + 스냅샷 {os.path.basename(snap)}")


def ph_results(week, force=False):
    """ESPN 최종 점수 → data/2026-wNN/results.csv (picks.py grade 가 읽는다)"""
    wd = week_dir(week)
    fetch(f"{ESPN}?week={week}&seasontype=2&dates={SEASON}", os.path.join(wd, "espn_scoreboard.json"), 0, True)
    j = json.load(open(os.path.join(wd, "espn_scoreboard.json"), encoding="utf-8"))
    rows = []
    for ev in j.get("events", []):
        c = ev["competitions"][0]
        d = {t["homeAway"]: (ESPN2NV.get(t["team"]["abbreviation"], t["team"]["abbreviation"]), t.get("score")) for t in c["competitors"]}
        rows.append([ev["id"], d["away"][0], d["home"][0], ev["status"]["type"]["name"], d["away"][1], d["home"][1]])
    wcsv(os.path.join(wd, "results.csv"), ["espn_id", "away", "home", "status", "away_score", "home_score"], rows)
    # 마감 라인·배당(2026-10-04 — CLV 용): 끝난 경기만, 경기당 1콜(캐시 — 끝난 경기의 마감은 바뀌지 않는다)
    crow = []
    for r in rows:
        if r[3] != "STATUS_FINAL":
            continue
        sp = os.path.join(wd, f"summary_{r[0]}.json")
        if not os.path.exists(sp):
            fetch(f"https://site.api.espn.com/apis/site/v2/sports/football/nfl/summary?event={r[0]}", sp, 24 * 365)
        try:
            pc = (json.load(open(sp, encoding="utf-8")).get("pickcenter") or [{}])[0]
        except Exception:
            continue
        px = _espn_prices(pc)
        crow.append([r[0], f"{r[1]}@{r[2]}", px["sp_home_line"], px["sp_home_odds"], px["sp_away_odds"], px["total_line"], px["over_odds"], px["under_odds"],
                     px["ml_away"], px["ml_home"]])
    wcsv(os.path.join(wd, "closing.csv"), ["espn_id", "game", "spread_home", "sp_home_odds", "sp_away_odds", "total", "over_odds", "under_odds",
                                           "ml_away", "ml_home"], crow)


PHASES = [("sources", ph_sources), ("ratings", ph_ratings), ("slate", ph_slate), ("injuries", ph_injuries), ("model", ph_model), ("digest", ph_digest)]


def current_week():
    try:
        j = json.load(urllib.request.urlopen(ESPN, timeout=20))
        return int(j["week"]["number"])
    except Exception:
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", type=int, default=None, help="주차(기본: ESPN 현재 주차)")
    ap.add_argument("--phase", default=None, help="한 단계만(sources/ratings/slate/injuries/model/digest/results)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--skip", default="", help="건너뛸 단계(쉼표) — weekly.py 가 digest 를 각도 기록 뒤로 미룰 때(2026-11-04)")
    a = ap.parse_args()
    week = a.week or current_week()
    if not week:
        sys.exit("주차를 알 수 없다 — --week 로 지정")
    log(f"NFL {SEASON} week {week}")
    if a.phase == "results":
        ph_results(week, a.force); return
    global AS_OF_WEEK
    AS_OF_WEEK = week
    for name, fn in PHASES:
        if (a.phase and a.phase != name) or name in a.skip.split(","):
            continue
        log(f"[{name}]"); fn(week, a.force)
    log(f"DONE -> {week_dir(week)}")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    main()

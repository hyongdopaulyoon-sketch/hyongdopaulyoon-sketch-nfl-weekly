# -*- coding: utf-8 -*-
"""props_floor.py — 🧱 NFL 바닥선 선수 프롭(2026-12-24 Paul 「nfl도 선수프롭더해줘」 → 계획 10항 → 「이대로」 · 사전 등록 = pending_rules 2f37268).

값만 — 예측 확률·★·판단·스프레드 픽 근거가 아니다. NBA 장부 #49(「틀리지 않는 쪽」)와 같은 생각.
  자료   nflverse 공식 선수 주간 기록(stats_player_week_<시즌>.csv · 정규시즌)
  항목   패싱 야드·패스 성공·패스 시도(QB) / 러싱 야드·러시 시도(RB) / 리시빙 야드·리셉션(WR·TE·RB) — 터치다운 제외
  창     그 선수가 그 항목 기록을 남긴 직전 12경기(올해 + 작년 안) · 역할 조건 = 12경기 평균 패스 시도 20+ / 캐리 10+ / 타깃 4+
  확실   12경기 최저값 × 0.75 를 내림한 값 「X 이상」(1 미만 · 12경기 평균의 20% 미만이면 내지 않음)
  구간   12경기 중 둘째로 낮은 값(최저와 같으면 내지 않음 = 11/12)
  싣는 문턱(백테스트 2018~2025 · 항목별 표본 300+): 확실 95% 이상 · 구간 88% 이상 — 못 넘는 항목은 싣지 않는다(ALLOW).
누수 차단: 진행 중 시즌은 그 주 앞 주만(week 인자). 창·0.75·문턱은 결과를 보고 바꾸지 않는다.

  python scripts/props_floor.py --backtest            # data/props_floor_backtest_2026-12-24.md
  python scripts/props_floor.py --week 16 [--game HOU@PHI]   # 줄만 보기(기록 안 함)
  python scripts/props_floor.py grade --week 16       # data/props_floor.csv 채점(nflverse 공식 기록 · 기록 없는 선수 = 무효)
  python scripts/props_floor.py stats                 # 전향 성적(50개 중간 · 150개 판정)
기록: 다이제스트를 만들 때 킥오프 전 경기의 줄을 data/props_floor.csv 에 덮어쓴다(킥오프 뒤엔 동결).
"""
import csv, io, json, math, os, re, sys, time, urllib.request
from collections import defaultdict
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import nfl_pull as N

HIST = os.path.join(N.CACHE, "hist")
URL = N.NFLVERSE + "stats_player/stats_player_week_{y}.csv"
WINDOW = 12
CUT = 0.75
MIN_SHARE = 0.20           # 바닥선이 12경기 평균의 20% 미만이면 내지 않는다(가격이 안 나오는 줄)
BT_FIRST, BT_LAST = 2018, 2025
SURE_MIN, BAND_MIN, N_MIN = 0.95, 0.88, 300
PER_PLAYER, PER_GAME = 2, 5
# 2026-12-30 Paul 「부상이었던선수 예외로해...」(NBA 는 그날 적용) → 「NFL도 못했던작업 밤사이에하자」: 팀 경기를 2번 이상 빠졌다가 돌아온 선수는 첫 2경기 동안 뺀다.
# 2018~25 확실 줄(QB 는 선발 경기만): 그런 경기 467/503 92.8% ↔ 나머지 97.1% — 싣는 기준 95% 미달. 한 경기만 빠진 선수(96.0%)와 돌아온 뒤 세 번째 경기(97.4%)는 그대로 둔다.
BACK_MISS, BACK_GAMES = 2, 2
# key: (라벨, 값 열, 역할 열, 12경기 평균 역할 하한, 포지션)
ITEMS = {
    "pass_yds": ("패싱 야드", "passing_yards", "attempts", 20, ("QB",)),
    "pass_cmp": ("패스 성공", "completions", "attempts", 20, ("QB",)),
    "pass_att": ("패스 시도", "attempts", "attempts", 20, ("QB",)),
    "rush_yds": ("러싱 야드", "rushing_yards", "carries", 10, ("RB",)),
    "rush_att": ("러시 시도", "carries", "carries", 10, ("RB",)),
    "rec_yds": ("리시빙 야드", "receiving_yards", "targets", 4, ("WR", "TE", "RB")),
    "rec": ("리셉션", "receptions", "targets", 4, ("WR", "TE", "RB")),
}
COLS = sorted({v[1] for v in ITEMS.values()} | {v[2] for v in ITEMS.values()})
# 백테스트(2018~2025) 결과로 싣는 항목 — data/props_floor_backtest_2026-12-24.md. 문턱을 못 넘은 항목은 여기 없다.
# 2026-12-24 결과: 확실 = 패싱 야드 95.6%(2,671) · 패스 성공 96.8%(2,667) · 패스 시도 96.8%(2,740) · 러시 시도 96.4%(2,779) · 리셉션 95.4%(2,543) 통과 /
#   러싱 야드 91.5% · 리시빙 야드 87.4% 미달 · 구간 단은 7항목 전부 80.8~85.7% 로 미달(88%) → 구간 단은 싣지 않는다.
ALLOW = {"sure": ("pass_yds", "pass_cmp", "pass_att", "rush_att", "rec"), "band": ()}
_MEM = {}


def _f(x):
    try:
        return float(x)
    except Exception:
        return 0.0


def path(season):
    return os.path.join(N.CACHE if season == N.SEASON else HIST, f"stats_player_week_{season}.csv")


def load(season, fetch=False):
    """{pid: [행]} — 정규시즌 · QB/RB/WR/TE 만. 진행 중 시즌 파일은 fetch=True 면 6시간에 한 번 새로 받는다."""
    if season in _MEM:
        return _MEM[season]
    p = path(season)
    if fetch and season == N.SEASON:
        try:
            N.fetch(URL.format(y=season), p, max_age_h=6)
        except Exception:
            pass
    out = defaultdict(list)
    if os.path.exists(p):
        with io.open(p, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                if (r.get("season_type") or "REG") != "REG" or r.get("position") not in ("QB", "RB", "WR", "TE"):
                    continue
                x = {"season": int(r["season"]), "week": int(r["week"]), "pid": r["player_id"], "name": r.get("player_display_name") or r.get("player_name") or "",
                     "pos": r["position"], "team": N.ESPN2NV.get(r["team"], r["team"]), "opp": N.ESPN2NV.get(r.get("opponent_team", ""), r.get("opponent_team", ""))}
                for c in COLS:
                    x[c] = _f(r.get(c))
                out[x["pid"]].append(x)
    for v in out.values():
        v.sort(key=lambda x: x["week"])
    _MEM[season] = out
    return out


def window(pid, item, season, week, fetch=False):
    """그 선수가 그 항목 기록을 남긴(역할 열 > 0) 직전 12경기 — (season, week) 앞 · 올해 + 작년 안. 부족하면 []."""
    role = ITEMS[item][2]
    rows = [x for x in load(season - 1).get(pid, []) if x[role] > 0] + [x for x in load(season, fetch).get(pid, []) if x["week"] < week and x[role] > 0]
    return rows[-WINDOW:] if len(rows) >= WINDOW else []


def back_from(pid, team, season, week):
    """(빠진 팀 경기 수, 돌아온 뒤 몇 번째 경기) — 이번 주 경기가 「팀 경기 BACK_MISS 번 이상 빠졌다가 돌아온 첫 BACK_GAMES 경기」 안이면. 아니면 None.
    빠진 경기 = 그 팀은 했는데 그 선수의 공식 기록이 없는 주(시즌 첫 경기 전도 센다)."""
    S = load(season)
    if ("weeks", season) not in _MEM:
        tw = defaultdict(set)
        for v in S.values():
            for x in v:
                tw[x["team"]].add(x["week"])
        _MEM[("weeks", season)] = tw
    tw, prev, gaps = _MEM[("weeks", season)], 0, []
    for w, tm in [(x["week"], x["team"]) for x in S.get(pid, []) if x["week"] < week] + [(week, team)]:
        gaps.append(sum(1 for k in tw.get(tm, ()) if prev < k < w)); prev = w
    return next(((gaps[-k], k) for k in range(1, BACK_GAMES + 1) if len(gaps) >= k and gaps[-k] >= BACK_MISS), None)


def lines(vals, avg_role, role_min):
    """12경기 값 → (확실 라인, 구간 라인) — 조건을 못 채우면 None."""
    if len(vals) < WINDOW or avg_role < role_min:
        return None, None
    s = sorted(vals); avg = sum(vals) / len(vals)
    sure = math.floor(s[0] * CUT)
    sure = sure if sure >= 1 and sure >= avg * MIN_SHARE else None
    band = s[1] if s[1] > s[0] and s[1] >= 1 else None
    return sure, (int(band) if band is not None else None)


def player_lines(pid, pos, season, week, fetch=False):
    """[(item, tier, line, 12경기 값들)] — 포지션에 맞는 항목만."""
    out = []
    for item, (lab, col, role, rmin, poss) in ITEMS.items():
        if pos not in poss:
            continue
        w = window(pid, item, season, week, fetch)
        if not w:
            continue
        vals = [x[col] for x in w]
        sure, band = lines(vals, sum(x[role] for x in w) / len(w), rmin)
        if sure is not None:
            out.append((item, "sure", sure, vals))
        if band is not None:
            out.append((item, "band", band, vals))
    return out


# ── 백테스트 ──
def backtest():
    res = defaultdict(lambda: [0, 0]); by_year = defaultdict(lambda: [0, 0])
    for y in range(BT_FIRST, BT_LAST + 1):
        for pid, rows in load(y).items():
            for g in rows:                                    # 그 경기에 기록이 있는 선수만
                for item, tier, line, _ in player_lines(pid, g["pos"], y, g["week"]):
                    hit = g[ITEMS[item][1]] >= line
                    res[(item, tier)][0] += hit; res[(item, tier)][1] += 1
                    by_year[(tier, y)][0] += hit; by_year[(tier, y)][1] += 1
    return res, by_year


def backtest_md(res, by_year):
    L = ["# NFL 바닥선 선수 프롭 백테스트(2026-12-24 · 사전 등록 pending_rules 2f37268)", "",
         f"- 대상: {BT_FIRST}~{BT_LAST} 정규시즌 · 그 경기에 기록이 있는 QB·RB·WR·TE · 직전 {WINDOW}경기(올해 + 작년) · 역할 조건(평균 패스 시도 20+ / 캐리 10+ / 타깃 4+)",
         f"- 확실 = 최저값 × {CUT} 내림 · 구간 = 둘째로 낮은 값(11/12) · 싣는 문턱: 확실 {SURE_MIN:.0%} · 구간 {BAND_MIN:.0%} · 표본 {N_MIN}+",
         "- 한계: 출전했는데 기록이 하나도 없는 경기는 자료에 행이 없어 빠진다(적중률이 조금 높게 나올 수 있음)", "",
         "| 항목 | 확실 적중 | 확실 표본 | 싣나 | 구간 적중 | 구간 표본 | 싣나 |", "|---|---|---|---|---|---|---|"]
    ok = {"sure": [], "band": []}
    for item, v in ITEMS.items():
        cells = []
        for tier, mn in (("sure", SURE_MIN), ("band", BAND_MIN)):
            h, n = res.get((item, tier), [0, 0])
            good = n >= N_MIN and h / n >= mn
            if good:
                ok[tier].append(item)
            cells += [f"{h / n:.1%}" if n else "—", str(n), "예" if good else "아니오"]
        L.append(f"| {v[0]} | " + " | ".join(cells) + " |")
    L += ["", "| 시즌 | 확실 적중(표본) | 구간 적중(표본) |", "|---|---|---|"]
    for y in range(BT_FIRST, BT_LAST + 1):
        a, b = by_year.get(("sure", y), [0, 0]), by_year.get(("band", y), [0, 0])
        L.append(f"| {y} | " + (f"{a[0] / a[1]:.1%}({a[1]})" if a[1] else "—") + " | " + (f"{b[0] / b[1]:.1%}({b[1]})" if b[1] else "—") + " |")
    L += ["", f"- 싣는 항목 → 확실: {', '.join(ITEMS[i][0] for i in ok['sure']) or '없음'} / 구간: {', '.join(ITEMS[i][0] for i in ok['band']) or '없음'}", ""]
    return "\n".join(L), ok


# ── 다이제스트 줄 ──
def pick_team(g):
    """이길 팀으로 본 팀 = 시장 ML 페이버릿(발행 예측의 기준). 가격이 없으면 None."""
    mh, ma = N.fnum(g.get("ml_home")), N.fnum(g.get("ml_away"))
    if mh is None or ma is None or mh == ma:
        return None
    return g["home"] if mh < ma else g["away"]


def _bad(full, inj_row):
    import backup_log as BL
    # 2026-12-24(보드 세션 관찰 · TB Bucky Irving·CAR Chuba Hubbard): 최종 지정이 아직 안 나온 팀의 연습 DNP 선수도 뺀다 — 최종 지정이 나오면(final_pending 빈 값) 지정 없는 선수는 출전이라 다시 들어온다
    # 2026-12-29: 이번 주 부상 보고가 없는 팀(「보고 없음」)은 ESPN 이번 주 Doubtful/Questionable 과 지난 보고 주차 Out/Doubtful 선수도 뺀다 — 그 열은 「보고 없음」 팀에만 채워지고, 보고가 오면 비어 지정대로 간다
    keys = ("out", "espn_only_out", "doubtful", "questionable", "espn_week_doubtful", "espn_week_questionable", "prev_out", "prev_doubtful") + (
        ("dnp",) if (inj_row or {}).get("final_pending") else ())
    for key in keys:
        for nm, _ in BL._names_in((inj_row or {}).get(key)):
            if nm and (nm == full or N._same_person(nm, full) or N._same_person(full, nm)):
                return True
    return False


def candidates(team, inj_row):
    """[(gsis_id, 이름, 포지션, 뎁스 순번)] — 예상 선발 QB(백업 선발 표시면 제외) · RB 1~2 · WR 1~3 · TE 1 · Out/Doubtful/Questionable 제외."""
    import backup_log as BL
    out = []
    want = {"RB": 2, "WR": 3, "TE": 1}; seen = defaultdict(int)
    qb = (inj_row or {}).get("expected_qb") or ""
    if qb and not (inj_row or {}).get("qb_flag"):
        pid, _, full = BL.find_player(team, qb, "QB")
        if pid and not _bad(full, inj_row):
            out.append((pid, full, "QB", 1))
    for r in BL.depth_latest().get(team, []):
        pos = r["pos_abb"]
        if pos not in want or seen[pos] >= want[pos]:
            continue
        seen[pos] += 1
        if r.get("gsis_id") and not _bad(r["player_name"], inj_row):
            out.append((r["gsis_id"], r["player_name"], pos, seen[pos]))
    return out


# ── Kalshi 선수 프롭 시장(값만 — 최저 라인 실제 가격 · 2026-12-24 확인: 통과 5항목 전부 시장 있음) ──
KALSHI = "https://api.elections.kalshi.com/trade-api/v2/markets?series_ticker={s}&status=open&limit=1000"
KALSHI_SERIES = {"pass_yds": "KXNFLPASSYDS", "pass_cmp": "KXNFLPASSCOMP", "pass_att": "KXNFLPASSATT", "rush_att": "KXNFLRSHATT", "rec": "KXNFLREC"}
KALSHI_AGE_H = 0.5


def kalshi_markets(item):
    """[(선수 이름, 라인(N 이상), 예 매수 호가, 예 매도 호가)] — 실패하면 []. 30분 캐시."""
    ser = KALSHI_SERIES.get(item)
    if not ser:
        return []
    key = ("kalshi", item)
    if key in _MEM:
        return _MEM[key]
    pk = os.path.join(N.CACHE, f"kalshi_props_{ser}.json")
    ms = None
    if os.path.exists(pk) and time.time() - os.path.getmtime(pk) < KALSHI_AGE_H * 3600:
        try:
            ms = json.load(io.open(pk, encoding="utf-8"))
        except Exception:
            ms = None
    if ms is None:
        ms = []; cur = ""
        try:
            for _ in range(6):
                req = urllib.request.Request(KALSHI.format(s=ser) + (f"&cursor={cur}" if cur else ""), headers={"User-Agent": "data-fetch/1.0"})
                with urllib.request.urlopen(req, timeout=30) as r:
                    j = json.loads(r.read().decode("utf-8"))
                ms += [{k: m.get(k) for k in ("ticker", "title", "floor_strike", "yes_bid_dollars", "yes_ask_dollars")} for m in j.get("markets") or []]
                cur = j.get("cursor") or ""
                if not cur or not j.get("markets"):
                    break
            with io.open(pk + ".tmp", "w", encoding="utf-8") as fh:
                json.dump(ms, fh, ensure_ascii=False)
            os.replace(pk + ".tmp", pk)
        except Exception:
            try:
                ms = json.load(io.open(pk, encoding="utf-8")) if os.path.exists(pk) else []
            except Exception:
                ms = []
    out = []
    for m in ms:
        t = re.match(r"^(.+?):\s*(\d+)\+", str(m.get("title") or ""))
        if t:
            out.append((t.group(1).strip(), int(t.group(2)), _f(m.get("yes_bid_dollars")), _f(m.get("yes_ask_dollars"))))
    _MEM[key] = out
    return out


def kalshi_tail(name, item, line):
    """「Kalshi 최저 라인 29 이상 예 68~73센트」 — 우리 바닥선 이하 라인이 있으면 그 가격도. 시장이 없으면 ""."""
    try:
        mine = sorted((ln, b, a) for nm, ln, b, a in kalshi_markets(item) if nm == name or N._same_person(nm, name) or N._same_person(name, nm))
    except Exception:
        return ""
    if not mine:
        return ""
    ln, b, a = mine[0]
    px = lambda b, a: (f"{b * 100:.0f}~{a * 100:.0f}센트" if b and a else f"{a * 100:.0f}센트" if a else "호가 없음")
    return f" · Kalshi 최저 라인 {ln} 이상 예 {px(b, a)}" + ("(우리 바닥선보다 높은 라인)" if ln > line else "")


def _txt(name, pos, item, line, vals, tier, kalshi=True):
    lab = ITEMS[item][0]; n = sum(1 for v in vals if v >= line)
    return (f"{name}({pos}) {lab} {int(line)} 이상(최근 {WINDOW}경기 {n}/{WINDOW} · 최저 {int(min(vals))} · 평균 {sum(vals) / len(vals):.0f}"
            + (kalshi_tail(name, item, line) if kalshi else "") + ")")


HEAD = ("- 🧱 바닥선 선수 프롭(값만 — 예측 확률·★·판단·스프레드 픽 근거 아님 · 이길 팀으로 본 팀 선수 · "
        f"바닥선 = 최근 {WINDOW}경기 최저값의 {int(CUT * 100)}% · 2018~25 같은 식 적중 패스 시도 96.8%·패스 성공 96.8%·러시 시도 96.4%·패싱 야드 95.6%·리셉션 95.4% · "
        "러싱 야드·리시빙 야드는 95% 미달이라 안 실음 · Kalshi 값 = 그 선수 최저 라인 실제 호가 · 전향 50개 중간·150개 판정)")
EXPLAIN = ("🧱 바닥선 선수 프롭 풀이: 이길 팀으로 본 팀의 예상 선발 QB(백업 선발이면 제외)·뎁스 RB 1~2·WR 1~3·TE 1 중 결장·출전 불투명이 아닌 선수. "
           f"그 선수가 그 항목 기록을 남긴 직전 {WINDOW}경기(올해 + 작년)의 최저값에 {CUT} 를 곱해 내림한 값 「X 이상」(경기 중 이탈·역할 감소 대비). "
           "역할 조건 = 12경기 평균 패스 시도 20+ / 캐리 10+ / 타깃 4+. 2018~2025 백테스트에서 95% 이상 맞은 항목만 싣는다. 11/12 구간 단은 81~86% 로 문턱(88%) 미달이라 없다.")


def game_props(g, ia, ih, week, gone=None):
    """(픽 팀, [확실 줄 dict], [구간 줄 dict]) — dict: pid·name·pos·item·tier·line·vals. gone(목록)을 주면 복귀 첫 두 경기라 뺀 선수 [(이름, 포지션, 빠진 경기, 몇 번째)] 를 담는다."""
    t = pick_team(g)
    if not t:
        return None, [], []
    inj = ih if t == g["home"] else ia
    sure, band = [], []
    for pid, name, pos, rank in candidates(t, inj):
        got = [x for x in player_lines(pid, pos, N.SEASON, week, fetch=True) if x[0] in ALLOW[x[1]]]
        bk = back_from(pid, t, N.SEASON, week) if got else None
        if bk:
            if gone is not None:
                gone.append((name, pos) + bk)
            continue
        for tier, bucket in (("sure", sure), ("band", band)):
            mine = [x for x in got if x[1] == tier]
            mine.sort(key=lambda x: -(x[2] / (sum(x[3]) / len(x[3]) or 1)))   # 평균에 가까운(값어치 있는) 줄 먼저
            for item, _, line, vals in mine[:PER_PLAYER]:
                bucket.append({"pid": pid, "name": name, "pos": pos, "item": item, "tier": tier, "line": line, "vals": vals})
    return t, sure[:PER_GAME], band[:PER_GAME]


POLYUS = "https://web.polymarket.us/gateway.events.v1.EventsService/GetEventBySlug"
POLYUS_TYPE = {"pass_yds": "football_player_passing_yards", "pass_cmp": "football_player_passing_completions", "pass_att": "football_player_passing_attempts",
               "rush_att": "football_player_rushing_attempts", "rec": "football_player_receptions"}
POLYUS_AB = {"LA": "lar"}      # 우리 팀 코드와 다른 것만(그 밖은 소문자 그대로)
POLYUS_AGE_MIN = 10
POLYUS_NEAR = 2                # 선수·항목당 우리 바닥선에 가장 가까운 라인 몇 개
# 보드(props_board.py · 64fb5f2)는 시장 라인 줄을 마지막 「): 」 에서 머리와 칸으로 자른다 — 이 문구 끝이나 칸 글 안에 「): 」 모양을 만들지 말 것
MARKET_HIST = "과거 검정(10/29~12/21 Kalshi 정산 시장): 최근 12경기 12/12 넘긴 라인도 적중 82.8% vs 가격 85.7센트 — 넘긴 횟수만으로는 가격을 못 이김 · 16주차 Polymarket US 에서 살 수 있던 줄(최근 12경기 11번 이상 넘김 · 95센트 이하 · 선수·항목당 가장 높은 것) 48개도 적중 71% vs 본전 84%"


def polyus_slug(g):
    """nfl-<원정>-<홈>-<ET 경기 날짜> — polymarket.us 경기 주소 꼬리. 못 만들면 ""."""
    try:
        ko = time.strptime(g["kickoff_utc"], "%Y-%m-%dT%H:%MZ")
        mm, dd = g["kickoff_et"].split(" ")[1].split("-")
        y = ko.tm_year - 1 if (ko.tm_mon == 1 and mm == "12") else ko.tm_year
        ab = lambda t: POLYUS_AB.get(t, t.lower())
        return f'nfl-{ab(g["away"])}-{ab(g["home"])}-{y}-{mm}-{dd}'
    except Exception:
        return ""


def polyus_markets(g):
    """Polymarket US 그 경기 선수 프롭 [(항목, 선수 이름, 라인(N 이상), 사자 호가, 팔자 호가)] — 실패·시장 없음이면 []. 10분 캐시(data/cache/polyus_props_<slug>.json)."""
    slug = polyus_slug(g)
    if not slug:
        return []
    key = ("polyus", slug)
    if key in _MEM:
        return _MEM[key]
    pk = os.path.join(N.CACHE, f"polyus_props_{slug}.json")
    ms = None
    if os.path.exists(pk) and time.time() - os.path.getmtime(pk) < POLYUS_AGE_MIN * 60:
        try:
            ms = json.load(io.open(pk, encoding="utf-8"))
        except Exception:
            ms = None
    if ms is None:
        try:
            req = urllib.request.Request(POLYUS, data=json.dumps({"slug": slug}).encode(), headers={
                "Content-Type": "application/json", "connect-protocol-version": "1", "Origin": "https://polymarket.us", "User-Agent": "Mozilla/5.0 data-fetch/1.0"})
            with urllib.request.urlopen(req, timeout=30) as r:
                j = json.loads(r.read().decode("utf-8"))
            ms = [{"type": m.get("sportsMarketType"), "line": m.get("line"), "player": (m.get("metadata") or {}).get("playerName"),
                   "bid": (m.get("bestBidQuote") or {}).get("value"), "ask": (m.get("bestAskQuote") or {}).get("value"), "status": m.get("status"), "hidden": m.get("hidden")}
                  for m in (j.get("event") or {}).get("markets") or [] if m.get("sportsMarketType") in POLYUS_TYPE.values()]
            with io.open(pk + ".tmp", "w", encoding="utf-8") as fh:
                json.dump(ms, fh, ensure_ascii=False)
            os.replace(pk + ".tmp", pk)
            time.sleep(0.3)
        except Exception:
            try:
                ms = json.load(io.open(pk, encoding="utf-8")) if os.path.exists(pk) else []
            except Exception:
                ms = []
    inv = {v: k for k, v in POLYUS_TYPE.items()}
    out = []
    for m in ms:
        ln = _f(m.get("line"))
        if m.get("type") in inv and m.get("player") and ln is not None and not m.get("hidden") and str(m.get("status") or "").endswith("OPEN"):
            out.append((inv[m["type"]], m["player"], int(ln), _f(m.get("bid")), _f(m.get("ask"))))
    _MEM[key] = out
    return out


def _px(b, a):
    return f"{b * 100:.0f}~{a * 100:.0f}센트" if b and a else f"{a * 100:.0f}센트" if a else "호가 없음"


def _same(a, b):
    return a == b or N._same_person(a, b) or N._same_person(b, a)


def market_cell(g, x):
    """한 줄(선수·항목)의 시장 라인 글 — 「C.J. Stroud 패스 시도 — Polymarket US 32 이상 예 55~58센트(8/12) · 36 이상 예 36~38센트(5/12) / Kalshi 29 이상 예 68~73센트(9/12)」. 둘 다 없으면 ""."""
    vals, n = x["vals"], len(x["vals"])
    cnt = lambda ln: f"{sum(1 for v in vals if v >= ln)}/{n}"
    parts = []
    try:
        pm = sorted({(ln, b, a) for it, nm, ln, b, a in polyus_markets(g) if it == x["item"] and _same(nm, x["name"])})
    except Exception:
        pm = []
    if pm:
        near = sorted(sorted(pm, key=lambda r: (abs(r[0] - x["line"]), r[0]))[:POLYUS_NEAR])
        parts.append("Polymarket US " + " · ".join(f"{ln} 이상 예 {_px(b, a)}({cnt(ln)})" for ln, b, a in near))
    try:
        km = sorted((ln, b, a) for nm, ln, b, a in kalshi_markets(x["item"]) if _same(nm, x["name"]))
    except Exception:
        km = []
    if km:
        ln, b, a = km[0]
        parts.append(f"Kalshi {ln} 이상 예 {_px(b, a)}({cnt(ln)})")
    return f'{x["name"]} {ITEMS[x["item"]][0]} — ' + " / ".join(parts) if parts else ""


def market_line(g, rows):
    """🧱 줄 아래 「↳ 시장 라인」 한 줄 — 값만(추천 아님). 킥오프 뒤·시장 없음이면 ""."""
    if _kicked(g):
        return ""
    cells = [c for c in (market_cell(g, x) for x in rows) if c]
    if not cells:
        return ""
    return (f"    ↳ 시장 라인(값만 · 추천 아님 — 우리 바닥선은 시장에 거의 없어 가장 가까운 라인을 적는다 · 「예」 가격 = 사자~팔자 호가 · 괄호 = 그 라인을 최근 {WINDOW}경기에서 넘긴 횟수 · "
            f"{MARKET_HIST}): " + " | ".join(cells))


CSV = os.path.join(os.path.dirname(HERE), "data", "props_floor.csv")
CSV_HDR = ["season", "week", "game", "team", "pid", "name", "pos", "item", "tier", "line", "recorded_at", "actual", "hit"]


def _csv_rows():
    if not os.path.exists(CSV):
        return []
    with io.open(CSV, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def _csv_write(rows):
    with io.open(CSV + ".tmp", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_HDR); w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in CSV_HDR})
    os.replace(CSV + ".tmp", CSV)


def _kicked(g):
    k = str(g.get("kickoff_utc") or "")
    return bool(k) and k[:16] <= time.strftime("%Y-%m-%dT%H:%M", time.gmtime())


def record(g, week, t, rows_new):
    """킥오프 전 경기만 — 그 경기 행을 통째로 바꿔 쓴다(마지막 킥오프 전 판이 기록). 킥오프 뒤엔 건드리지 않는다."""
    if _kicked(g) or os.environ.get("NFL_PROPS_NO_RECORD"):
        return
    game = f'{g["away"]}@{g["home"]}'
    keep = [r for r in _csv_rows() if not (r["season"] == str(N.SEASON) and r["week"] == str(week) and r["game"] == game)]
    now = time.strftime("%Y-%m-%dT%H:%MZ", time.gmtime())
    for x in rows_new:
        keep.append({"season": N.SEASON, "week": week, "game": game, "team": t, "pid": x["pid"], "name": x["name"], "pos": x["pos"],
                     "item": x["item"], "tier": x["tier"], "line": int(x["line"]), "recorded_at": now, "actual": "", "hit": ""})
    _csv_write(keep)


def grade(week):
    """nflverse 공식 기록으로 채점 — 그 주 기록 행이 없는 선수는 hit = 무효(출전 안 함).
    2026-12-25: 그 주에 **아직 기록이 없는 경기**(두 팀 모두 그 주 기록 행 0 — 안 한 경기)는 건드리지 않는다.
    목요일 경기 기록만 올라온 채로 채점하면 금~월 경기 줄이 전부 「무효」로 찍히던 것을 막는다."""
    _MEM.pop(N.SEASON, None)
    try:
        N.fetch(URL.format(y=N.SEASON), path(N.SEASON), force=True)
    except Exception:
        pass
    got = load(N.SEASON)
    if not any(x["week"] == week for v in got.values() for x in v):
        print(f"props_floor: {week}주차 공식 기록이 아직 없음 — 채점 미룸"); return
    played = {x["team"] for v in got.values() for x in v if x["week"] == week}
    played |= {x["opp"] for v in got.values() for x in v if x["week"] == week and x.get("opp")}
    rows = _csv_rows(); n = wait = 0
    for r in rows:
        if r["season"] != str(N.SEASON) or r["week"] != str(week):
            continue
        teams = set((r.get("game") or "").split("@")) | {r.get("team", "")}
        if not ({N.ESPN2NV.get(t, t) for t in teams} | teams) & played:
            wait += 1
            continue
        x = next((y for y in got.get(r["pid"], []) if y["week"] == week), None)
        if x is None:
            r["actual"], r["hit"] = "", "무효"
        else:
            v = x[ITEMS[r["item"]][1]]
            r["actual"], r["hit"] = int(v), ("1" if v >= float(r["line"]) else "0")
        n += 1
    _csv_write(rows)
    print(f"props_floor: {week}주차 {n}줄 채점" + (f" · 아직 안 한 경기 {wait}줄 대기" if wait else "")); stats()


def stats():
    rows = [r for r in _csv_rows() if r["hit"] in ("0", "1")]
    void = sum(1 for r in _csv_rows() if r["hit"] == "무효")
    h = sum(r["hit"] == "1" for r in rows); n = len(rows)
    print(f"🧱 바닥선 선수 프롭 전향 성적: {h}/{n}" + (f"({h / n:.1%})" if n else "") + f" · 무효(출전 안 함) {void} · 중간 보고 50 · 판정 150(95% 미만이면 값만으로 내림)")
    for item, v in ITEMS.items():
        m = [r for r in rows if r["item"] == item]
        if m:
            print(f"  {v[0]}: {sum(r['hit'] == '1' for r in m)}/{len(m)}")
    for r in rows:
        if r["hit"] == "0":
            print(f"  빗나감: {r['week']}주 {r['game']} {r['name']} {ITEMS[r['item']][0]} {r['line']} 이상 → 실제 {r['actual']}")


def recorded_lines(g, week):
    """킥오프 지난 경기 — props_floor.csv 에 킥오프 전 마지막 판이 적어 둔 줄을 그대로 보여 준다(다시 고르지 않는다 · 시장 가격은 경기 중이라 안 싣는다).
    기록이 없으면 None. 2026-12-25 수집 세션 제보: 진행 중 경기 블록이 「해당 없음(ML 가격 없음)」 으로 바뀜."""
    game = f'{g["away"]}@{g["home"]}'
    rec = [r for r in _csv_rows() if r["season"] == str(N.SEASON) and r["week"] == str(week) and r["game"] == game]
    if not rec:
        return None
    L = [HEAD + f' · 픽 팀 {rec[0]["team"]}(킥오프 때 기록된 줄 그대로 · 시장 가격은 경기 중이라 안 실음):']
    for tier, lab in (("sure", "확실"), ("band", "구간(11/12 · 확실 아님)")):
        cells = []
        for r in (x for x in rec if x["tier"] == tier):
            try:
                vals = next((v for it, tr, _ln, v in player_lines(r["pid"], r["pos"], N.SEASON, week) if it == r["item"] and tr == tier), None)
            except Exception:
                vals = None
            cells.append(_txt(r["name"], r["pos"], r["item"], float(r["line"]), vals, tier, kalshi=False) if vals
                         else f'{r["name"]}({r["pos"]}) {ITEMS[r["item"]][0]} {int(float(r["line"]))} 이상')
        if cells:
            L.append(f"    ↳ {lab}: " + " | ".join(cells))
    return L


# ── 발행문·보드용: 폴리마켓에 실제로 있는 줄 먼저(2026-12-30 Paul 「확실한게 우리쪽에서만 있고 실제로 폴리마켔에선 없음」 · 16주차 45줄 가운데 똑같은 줄 1개) ──
_FLOOR = re.compile(r"^(?P<name>.+?)\((?P<pos>[A-Z]{1,3})\) (?P<item>\S.*?) (?P<line>\d+) 이상(?:\(최근 \d+경기 (?P<n>\d+)/\d+ · 최저 -?\d+ · 평균 (?P<avg>-?\d+).*\))?$")
_REAL = re.compile(r"^(?P<line>[\d.]+) 이상 예 (?:(?P<bid>\d+)~)?(?P<ask>\d+)센트\((?P<n>\d+)/\d+\)$")
PUB_NOTE = "추천 아님 — 이런 줄은 사는 값만큼 맞지 않았다: 16주차 48줄 적중 71% · 본전 84%"


def market_first(sec):
    """다이제스트 경기 절 줄 목록(또는 props_board.extract 의 줄) → [{name, pos, item, floor, n, avg, pm: [{line, bid, ask, n}], kal: […]}] — 바닥선 줄마다 폴리마켓·Kalshi 에 실제로 있는 줄. 블록이 없으면 []."""
    ls = [x.strip() for x in sec]
    i = next((k for k, x in enumerate(ls) if x.startswith("- 🧱 바닥선 선수 프롭")), None)
    if i is None:
        return []
    ls = ls[i + 1:]
    ls = ls[:next((k for k, x in enumerate(ls) if not x.startswith("↳")), len(ls))]
    mk = {}
    ml = next((x for x in ls if x.startswith("↳ 시장 라인")), "")
    for c in ml.rpartition("): ")[2].split(" | ") if ml else []:
        who, _, body = c.partition(" — ")
        for part in body.split(" / "):
            src = "pm" if part.startswith("Polymarket US ") else "kal" if part.startswith("Kalshi ") else ""
            got = [_REAL.match(e.strip()) for e in part.partition("US " if src == "pm" else "Kalshi ")[2].split(" · ")] if src else []
            mk.setdefault(who.strip(), {})[src] = [{"line": float(m["line"]), "bid": int(m["bid"]) if m["bid"] else None, "ask": int(m["ask"]), "n": int(m["n"])} for m in got if m]
    out = []
    for c in next((x for x in ls if x.startswith("↳ 확실: ")), "")[len("↳ 확실: "):].split(" | "):
        m = _FLOOR.match(c.strip())
        if m:
            x = mk.get(f'{m["name"]} {m["item"]}', {})
            out.append({"name": m["name"], "pos": m["pos"], "item": m["item"], "floor": int(m["line"]), "n": int(m["n"]) if m["n"] else None, "avg": int(m["avg"]) if m["avg"] else None,
                        "pm": sorted(x.get("pm", []), key=lambda r: r["line"]), "kal": sorted(x.get("kal", []), key=lambda r: r["line"])})
    return out


_GONE = re.compile(r"([^·()]+?)\(([A-Z]{1,3}) · (\d+)경기 빠짐 · 돌아온 뒤 (\d+)번째 경기\)")


def left_out(sec):
    """다이제스트 🧱 줄 머리의 「뺀 선수(…)」 → [{name, pos, missed, nth}] — 왜 프롭에 없는지 발행문·보드에 적는 데 쓴다(2026-12-26 Paul 「다른선수들은 프롭에 왜없지 부저랑 에디 등등」 — NBA 보드 「빠진 선수」 줄과 같은 뜻). 없으면 []."""
    head = next((x for x in sec if x.strip().startswith("- 🧱 바닥선 선수 프롭")), "")
    return [{"name": m[1].strip(), "pos": m[2], "missed": int(m[3]), "nth": int(m[4])} for m in _GONE.finditer(head.partition("· 뺀 선수(")[2].partition("에 못 미침)")[2])]


def left_txt(sec, short=lambda nm: nm):
    """「뺀 선수: Judkins(2경기 빠졌다가 돌아온 뒤 2번째 경기)」 | \"\"."""
    g = left_out(sec)
    return "" if not g else f"뺀 선수(팀 경기를 {BACK_MISS}번 이상 빠졌다가 돌아온 첫 {BACK_GAMES}경기는 싣지 않는다): " + " · ".join(f'{short(x["name"])}({x["missed"]}경기 빠짐 · 돌아온 뒤 {x["nth"]}번째 경기)' for x in g)


def pub_text(sec, short=lambda nm: nm):
    """발행문 「- 선수 프롭」 뒤에 붙일 글 — 폴리마켓에 실제로 있는 줄(선수·항목마다 가장 낮은 것 하나) 먼저, 우리 바닥선은 끝에 참고로. short = 이름 줄이는 함수(gen_pub.sur). 바닥선 줄이 없으면 ""."""
    rows, gone = market_first(sec), left_txt(sec, short)
    if not rows:
        return f"(조건을 채운 줄 없음): {gone}" if gone else ""
    real, ref, last, last2 = [], [], None, None
    for r in rows:
        who = short(r["name"])
        if r["pm"]:
            p = r["pm"][0]
            real.append(("" if who == last else who + " ") + f'{r["item"]} {p["line"]:g} 이상 {p["ask"]}센트({WINDOW}경기 중 {p["n"]}번' + (f' · 평균 {r["avg"]}' if r["avg"] is not None else "") + ")")
            last = who
        ref.append(("" if who == last2 else who + " ") + f'{r["item"]} {r["floor"]} 이상'); last2 = who
    tail = "우리 계산 줄(참고 · 폴리마켓에 거의 없음): " + " · ".join(ref) + (f" / {gone}" if gone else "")
    if not real:
        kicked = any("킥오프 때 기록된 줄" in x for x in sec if x.strip().startswith("- 🧱 바닥선 선수 프롭"))   # 2026-12-30 발행 세션 제보: 킥오프 뒤 판은 안 열린 게 아니라 값을 안 실은 것
        return f"({'킥오프 뒤 판이라 폴리마켓 값은 싣지 않음' if kicked else '폴리마켓에 이 선수들 줄이 아직 안 열림'} · 추천 아님): {tail}"
    return f"(폴리마켓에 실제로 있는 줄과 사는 값 · 최근 {WINDOW}경기에 넘긴 횟수 · {PUB_NOTE}): " + " · ".join(real) + f" / {tail}"


def digest_lines(a, h, ia, ih, g, week):
    if _kicked(g):
        try:
            rec = recorded_lines(g, week)
        except Exception:
            rec = None
        return rec or ["- 🧱 바닥선 선수 프롭: 해당 없음(킥오프 뒤 판 — 킥오프 전에 기록된 줄 없음)"]
    gone = []
    t, sure, band = game_props(g, ia or {}, ih or {}, week, gone=gone)
    out_ = ("" if not gone else f" · 뺀 선수(팀 경기 {BACK_MISS}번 이상 빠졌다가 돌아온 첫 {BACK_GAMES}경기 — 같은 식이 92.8%로 싣는 기준 95%에 못 미침) "
            + " · ".join(f"{nm}({ps} · {m}경기 빠짐 · 돌아온 뒤 {k}번째 경기)" for nm, ps, m, k in gone))
    try:
        if t:
            record(g, week, t, sure + band)
    except Exception:
        pass
    if not t:
        return ["- 🧱 바닥선 선수 프롭: 해당 없음(ML 가격 없음 — 이길 팀을 못 정함)"]
    if not ALLOW["sure"] and not ALLOW["band"]:
        return ["- 🧱 바닥선 선수 프롭: 싣는 항목 없음(백테스트 문턱 미달)"]
    if not sure and not band:
        return [f"- 🧱 바닥선 선수 프롭: 해당 없음(픽 팀 {t} — 조건을 채운 줄 없음{out_})"]
    L = [HEAD + out_ + f" · 픽 팀 {t}:"]
    if sure:
        L.append("    ↳ 확실: " + " | ".join(_txt(x["name"], x["pos"], x["item"], x["line"], x["vals"], "sure") for x in sure))
    if band:
        L.append("    ↳ 구간(11/12 · 확실 아님): " + " | ".join(_txt(x["name"], x["pos"], x["item"], x["line"], x["vals"], "band") for x in band))
    try:   # 2026-12-24 Paul 「폴리마켓에 없어 · 있는 것도 있는데 조금 다른데」 → 「이대로」: 가장 가까운 시장 라인·가격·넘긴 횟수(값만)
        _ml = market_line(g, sure + band)
        if _ml:
            L.append(_ml)
    except Exception:
        pass
    return L


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", nargs="?"); ap.add_argument("--backtest", action="store_true"); ap.add_argument("--week", type=int); ap.add_argument("--game")
    A = ap.parse_args()
    if A.cmd == "grade":
        grade(A.week)
    elif A.cmd == "stats":
        stats()
    elif A.backtest:
        res, by_year = backtest()
        md, ok = backtest_md(res, by_year)
        out = os.path.join(os.path.dirname(HERE), "data", "props_floor_backtest_2026-12-24.md")
        with io.open(out + ".tmp", "w", encoding="utf-8", newline="") as fh:
            fh.write(md)
        os.replace(out + ".tmp", out)
        print(md); print("ALLOW =", ok)
    elif A.week:
        os.environ["NFL_PROPS_NO_RECORD"] = "1"      # 보기만 — 기록은 다이제스트가 만든다
        wd = N.week_dir(A.week)
        inj = {r["team"]: r for r in N.rd(os.path.join(wd, "injuries.csv"))}
        for g in N.rd(os.path.join(wd, "games.csv")):
            if A.game and A.game != f'{g["away"]}@{g["home"]}':
                continue
            print(f'## {g["away"]}@{g["home"]}')
            print("\n".join(digest_lines(g["away"], g["home"], inj.get(g["away"]), inj.get(g["home"]), g, A.week)))

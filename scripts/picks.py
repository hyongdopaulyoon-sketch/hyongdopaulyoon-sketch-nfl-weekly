"""픽로그(data/picks.csv) — suggest(모델 후보·참고 적재) · place(실제 베팅 표시) · grade(채점) · stats(성적).

  python picks.py suggest --week 4          model.csv 의 후보·참고를 status=suggested 로 적재(같은 주 재실행 시 갱신, placed 는 보존)
  python picks.py place --week 4 --id 2026_04_PIT_CLE:spread [--line -3 --odds -110]   실제 베팅 → status=placed(라인·배당 갱신 가능)
  python picks.py place --week 4 --all-candidates                                       관찰 등급 전부 placed
  python picks.py grade --week 4            results.csv(nfl_pull --phase results) 로 W/L/P 채점
  python picks.py stats                     집행(placed) 성적 — 주별·시장별·등급별·엣지 구간별 · 손익분기 52.4%

한 행 = 한 시장(스프레드/총점). id = game_id:market. 성적은 placed 만 센다(N7). suggested 는 「모델이 그렇게 말했다」 기록.
"""
import argparse
import csv
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE); DATA = os.path.join(ROOT, "data")
PICKS = os.path.join(DATA, "picks.csv")
HDR = ["id", "season", "week", "game", "market", "side", "line", "odds", "model_value", "edge", "grade", "p_win", "status",
       "placed_at", "result", "score", "units", "note", "closing_line", "clv", "stake", "closing_odds", "clv_prob"]   # clv_prob = 마감 무비그 확률 − 잡은 배당 내재 확률(%p)   # stake = 베팅 크기(유닛, 빈칸 = 1) — 2026-10-01
SEASON = 2026


def rd(p):
    return list(csv.DictReader(open(p, encoding="utf-8-sig", newline=""))) if os.path.exists(p) else []


def save(rows):
    os.makedirs(DATA, exist_ok=True)
    with open(PICKS + ".tmp", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=HDR); w.writeheader(); w.writerows(rows)
    os.replace(PICKS + ".tmp", PICKS)


def fnum(x):
    try:
        return float(str(x).strip())
    except (TypeError, ValueError):
        return None


def suggest(week):
    wd = os.path.join(DATA, f"{SEASON}-w{week:02d}")
    # 10판(2026-10-16 Paul 「ML 전용」): 모델 스프레드·총점 페이퍼(관찰·참고) 적립 중단 — 2024~26 재검 큰 괴리 ATS 43%·총점 47%.
    # 이 주차 미채점 관찰·참고 행은 지운다(채점된 행·placed 는 둔다).
    rows0 = rd(PICKS)
    keep0 = [r for r in rows0 if not (int(r["week"]) == week and r["status"] != "placed" and not r["result"] and r["grade"].startswith(("관찰", "참고")))]
    save(keep0); print(f"suggest week {week}: 10판 — 모델 관찰·참고 페이퍼 중단(미채점 {len(rows0) - len(keep0)}행 정리)"); return
    model = rd(os.path.join(wd, "model.csv"))
    rows = rd(PICKS)
    keep = {r["id"]: r for r in rows}
    n_new = n_upd = 0
    from datetime import timezone as _tz
    _now = datetime.now(_tz.utc)
    _kick = {g["game_id"]: g.get("kickoff_utc") for g in rd(os.path.join(wd, "games.csv"))}
    for m in model:
        _k = _kick.get(m["game_id"])
        if _k and datetime.strptime(_k, "%Y-%m-%dT%H:%MZ").replace(tzinfo=_tz.utc) <= _now:
            continue   # 킥오프 지난 경기는 동결(2026-10-11 누수: 15:44 리프레시가 끝난 경기 관찰 행을 결과 포함 모델로 덮어씀)
        for market, side, line, val, edge, grade, p in (
                ("spread", m["spread_side"], m["mkt_spread_home"], m["model_margin_home"], m["edge_spread"], m["spread_grade"], m["p_cover"]),
                ("total", m["total_side"], m["mkt_total"], m["model_total"], m["edge_total"], m["total_grade"], m["p_total"])):
            pid = f'{m["game_id"]}:{market}'
            old = keep.get(pid)
            if not grade.startswith(("관찰", "참고")):
                # 리프레시로 시장 동조가 되면 미집행·미채점 페이퍼 행을 지운다(10/1 PIT@CLE 9/28 「CLE +3 참고」 잔존)
                if old and old["status"] != "placed" and not old["result"] and old["grade"].startswith(("관찰", "참고")):
                    del keep[pid]
                continue
            if old and old["status"] == "placed":
                continue                                   # 실제 베팅한 행은 모델이 바뀌어도 건드리지 않는다
            row = {"id": pid, "season": SEASON, "week": week, "game": f'{m["away"]}@{m["home"]}', "market": market, "side": side,
                   "line": line, "odds": "-110", "model_value": val, "edge": edge, "grade": grade, "p_win": p, "status": "suggested",
                   "placed_at": "", "result": "", "score": "", "units": "", "note": ""}
            if old:
                old.update(row); n_upd += 1
            else:
                keep[pid] = row; n_new += 1
    save(list(keep.values()))
    print(f"suggest week {week}: 신규 {n_new} · 갱신 {n_upd} · 전체 {len(keep)}행 → {os.path.relpath(PICKS, ROOT)}")


def lean(week, pid, side, line, odds="-110", note="", suffix="", grade="관심(설명문)"):
    """사람 판단 페이퍼 기록 — 모델·사람·실베팅을 따로 잰다. id = game_id:spread|total[suffix]
    suffix 를 주면(발행 판단 ':J' · 발행 방향 ':D') 모델 페이퍼 행(game_id:market)을 덮어쓰지 않는다(2026-10-01)."""
    rows = rd(PICKS); keep = {r["id"]: r for r in rows}
    game_id, market = pid.rsplit(":", 1)
    game = next((r["game"] for r in rows if r["id"].startswith(game_id + ":")), game_id.split("_", 2)[-1].replace("_", "@"))
    rid = pid + suffix
    old = keep.get(pid)
    row = {"id": rid, "season": SEASON, "week": week, "game": game, "market": market, "side": side, "line": line, "odds": odds,
           "model_value": old["model_value"] if old else "", "edge": old["edge"] if old else "", "grade": grade, "p_win": old["p_win"] if old else "",
           "status": "suggested" if suffix else (old["status"] if old and old["status"] == "placed" else "suggested"),
           "placed_at": "" if suffix else (old["placed_at"] if old else ""),
           "result": "", "score": "", "units": "", "note": note}
    keep[rid] = row; save(list(keep.values())); print(f"lean 기록: {rid} {side} ({row['status']})")


def place(week, pid=None, all_candidates=False, line=None, odds=None, note="", side=None, stake=None):
    rows = rd(PICKS); n = 0
    if pid and side:
        # 실베팅 쪽이 모델 페이퍼 행과 다르면(예: 모델 Over, Paul Under) 페이퍼 행은 두고 ":P" 행을 따로 만든다(2026-09-28 LA@DEN 사고)
        base = next((r for r in rows if r["id"] == pid), None)
        if base is None or base["side"].split()[0] != side.split()[0] or base["status"] == "placed" and base["side"] != side:
            game = base["game"] if base else next((r["game"] for r in rows if r["id"].startswith(pid.rsplit(":", 1)[0] + ":")), pid.rsplit(":", 1)[0].split("_", 2)[-1].replace("_", "@"))
            row = {k: "" for k in HDR}
            row.update({"id": pid + ":P", "season": SEASON, "week": week, "game": game, "market": pid.rsplit(":", 1)[1], "side": side,
                        "line": line or "", "odds": odds or "-110", "grade": "실베팅", "status": "placed",
                        "placed_at": datetime.now().strftime("%Y-%m-%d %H:%M"), "note": note, "stake": stake or ""})
            rows = [r for r in rows if r["id"] != row["id"]] + [row]
            save(rows); print(f"placed(별도 행) {row['id']} {side}"); return
    for r in rows:
        if int(r["week"]) != week:
            continue
        if (pid and r["id"] == pid) or (all_candidates and r["grade"].startswith("관찰")):
            r["status"] = "placed"; r["placed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M")
            if line is not None: r["line"] = line
            if odds is not None: r["odds"] = odds
            if note: r["note"] = note
            if stake: r["stake"] = stake
            n += 1
    save(rows); print(f"placed {n}행")


def _grade_one(r, res):
    """스프레드: side 'CLE +3' → CLE 점수 + 3 vs 상대 · 총점: 'Over 41.5'. 반환 (W/L/P, 점수 표기)."""
    a, h = r["game"].split("@")
    sa, sh = fnum(res.get("away_score")), fnum(res.get("home_score"))
    if sa is None or sh is None:
        return None, ""
    score = f"{a} {sa:g}-{sh:g} {h}"
    if r["market"] == "spread":
        team, pts = r["side"].split()[0], fnum(r["side"].split()[1])
        mine, theirs = (sa, sh) if team == a else (sh, sa)
        d = mine + pts - theirs
    elif r["market"] == "ml":                       # 머니라인(2026-10-04): side 'CIN ML' — 이기면 W, 비기면 P
        team = r["side"].split()[0]
        mine, theirs = (sa, sh) if team == a else (sh, sa)
        d = mine - theirs
    else:
        d = (sa + sh) - fnum(r["side"].split()[1]); d = d if r["side"].startswith("Over") else -d
    return ("P" if d == 0 else "W" if d > 0 else "L"), score


def _closing_dk(week):
    """{game_id: dict} — results 단계가 저장한 DK 마감(closing.csv). 없으면 빈 dict."""
    wd = os.path.join(DATA, f"{SEASON}-w{week:02d}")
    out = {}
    for r in rd(os.path.join(wd, "closing.csv")):
        out[f'{SEASON}_{week:02d}_{r["game"].replace("@", "_")}'] = r
    return out


def _imp(o):
    o = fnum(o)
    if o is None or o == 0:
        return None
    return (-o / (-o + 100)) if o < 0 else (100 / (o + 100))


def clv_price(r, c):
    """가격 CLV(%p) — 같은 라인일 때만: 마감 무비그 확률(우리 쪽) − 우리가 잡은 배당의 내재 확률. + = 우리가 싸게 샀다. (마감 배당, CLV%p)"""
    if not c:
        return None, None
    a, h = r["game"].split("@")
    parts = r["side"].split()
    mine_p = _imp(r.get("odds"))
    if mine_p is None or not parts:
        return None, None
    def nv(x, y):
        px, py = _imp(x), _imp(y)
        return px / (px + py) if px and py else None
    if r["market"] == "ml":
        o_close, o_other = (c.get("ml_home"), c.get("ml_away")) if parts[0] == h else (c.get("ml_away"), c.get("ml_home"))
    elif r["market"] == "spread":
        hl = fnum(c.get("spread_home"))
        if hl is None or len(parts) < 2:
            return None, None
        team_line = hl if parts[0] == h else -hl
        if fnum(parts[1]) != team_line:
            return None, None                        # 라인이 다르면 점 CLV 만(가격 비교 불가)
        o_close, o_other = (c.get("sp_home_odds"), c.get("sp_away_odds")) if parts[0] == h else (c.get("sp_away_odds"), c.get("sp_home_odds"))
    else:
        if len(parts) < 2 or fnum(parts[1]) != fnum(c.get("total")):
            return None, None
        o_close, o_other = (c.get("over_odds"), c.get("under_odds")) if parts[0] == "Over" else (c.get("under_odds"), c.get("over_odds"))
    p = nv(o_close, o_other)
    return (o_close, None) if p is None else (o_close, 100 * (p - mine_p))


def _closing(week):
    """{game_id: (홈 스프레드(베팅 표기, 홈 +3 = 3), 총점)} — nflverse games.csv 마감(spread_line = 홈 기대 마진 → 부호 반전),
    없으면 우리 line_history 마지막 행(DraftKings, 마감 직전이 아닐 수 있음)."""
    out = {}
    for r in rd(os.path.join(DATA, "cache", "games.csv")):
        if r.get("season") == str(SEASON) and r.get("week") == str(week) and fnum(r.get("spread_line")) is not None:
            out[r["game_id"]] = (-fnum(r["spread_line"]), fnum(r.get("total_line")))
    wd = os.path.join(DATA, f"{SEASON}-w{week:02d}")
    last = {}
    for r in rd(os.path.join(wd, "line_history.csv")):          # 시간순 누적 — 마지막 행이 이긴다
        last[f'{SEASON}_{week:02d}_{r["game"].replace("@", "_")}'] = (fnum(r["spread_home"]), fnum(r["total"]))
    for gid, v in last.items():
        out.setdefault(gid, v)
    return out


def clv_of(r, close):
    """픽 시점 라인 대비 마감 라인 이득(점, + = 우리가 더 좋은 숫자를 잡음). 스프레드 'CLE +2.5' · 총점 'Under 38.5'."""
    if not close:
        return None, None
    a, h = r["game"].split("@")
    parts = r["side"].split()
    if len(parts) < 2 or fnum(parts[1]) is None:
        return None, None
    mine = fnum(parts[1])
    if r["market"] == "spread":
        if close[0] is None:
            return None, None
        c = close[0] if parts[0] == h else -close[0]
        return c, mine - c
    if close[1] is None:
        return None, None
    c = close[1]
    return c, (c - mine) if parts[0] == "Over" else (mine - c)


TEASER_FAV, TEASER_DOG, TEASER_TOT = (-8.5, -7.5), (1.5, 2.5), 49.0   # 웡 티저 다리 — 2026-10-01 사전 등록 → **2026-10-10 폐지(Paul 「티저는 별로」)**: weekly 가 더 부르지 않는다. 기록 보존용
TEASER_GRADE = "티저 다리(관찰)"
# 다리 하나의 환산 배당(2026-10-05 정정): 2팀 티저 −120(소수 1.833)의 다리 몫 = √1.833 = 1.354 → −283(손익분기 73.9%).
# 전엔 다리마다 −120 으로 유닛을 셌다 — 손익분기 54.5% 기준이라 유닛이 부풀었다(적중률 판정은 영향 없음).
TEASER_LEG_ODDS = "-283"


def teaser(week, game=None, cents=None, src=""):
    """웡 티저 다리 페이퍼 적립(2026-10-01 Paul 「페이퍼로 기록만」) — 실베팅 아님.
    조건: 시장 스프레드(팀 기준) −7.5~−8.5 또는 +1.5~+2.5 & 총점 ≤49 → 다리 = 그 팀 라인 +6. id = game_id:spread:T.
    리프레시마다 다시 판정 — 가격이 붙었거나 채점된 행은 유지, 그 밖은 범위를 벗어나면 지운다.
    --game AWAY@HOME --cents 73 --src 'Polymarket No' 로 표시 가격을 붙인다(odds 를 미국식으로 환산 → 유닛 손익이 그 가격 기준)."""
    wd = os.path.join(DATA, f"{SEASON}-w{week:02d}")
    rows = rd(PICKS); keep = {r["id"]: r for r in rows}
    cand = {}
    for m in rd(os.path.join(wd, "model.csv")):
        hl, tot = fnum(m["mkt_spread_home"]), fnum(m["mkt_total"])
        if hl is None or tot is None or tot > TEASER_TOT:
            continue
        for team, ln in ((m["home"], hl), (m["away"], -hl)):
            if TEASER_FAV[0] <= ln <= TEASER_FAV[1] or TEASER_DOG[0] <= ln <= TEASER_DOG[1]:
                cand[f'{m["game_id"]}:spread:T'] = (f'{m["away"]}@{m["home"]}', f"{team} {ln + 6:+g}", ln, tot)
    n_new = n_del = 0
    for rid, r in list(keep.items()):
        if r["grade"] == TEASER_GRADE and int(r["week"]) == week and not r["result"] and "표시가" not in r["note"] and rid not in cand:
            del keep[rid]; n_del += 1
    for rid, (g, side, ln, tot) in cand.items():
        old = keep.get(rid)
        if old and (old["result"] or "표시가" in old["note"]):
            continue
        n_new += old is None
        keep[rid] = {k: "" for k in HDR} | {"id": rid, "season": SEASON, "week": week, "game": g, "market": "spread", "side": side,
                                           "line": side.split()[1], "odds": TEASER_LEG_ODDS, "grade": TEASER_GRADE, "status": "suggested",
                                           "note": f"원 라인 {ln:+g} · 총점 {tot:g} · 가격 미기록(2팀 −120 티저의 다리 환산 −283 · 손익분기 73.9%)"}
    if game:
        rid = next((k for k, v in keep.items() if v["grade"] == TEASER_GRADE and v["game"] == game and int(v["week"]) == week), None)
        if not rid:
            sys.exit(f"{game}: 이번 주 티저 다리 후보가 아님")
        if cents is not None:
            c = float(cents)
            keep[rid]["odds"] = f"{-100 * c / (100 - c):.0f}" if c >= 50 else f"+{100 * (100 - c) / c:.0f}"
            keep[rid]["note"] = keep[rid]["note"].split(" · 가격")[0] + f" · 가격 {src} {c:g}c(표시가 — 실베팅 아님)"
    save(list(keep.values()))
    legs = [v for v in keep.values() if v["grade"] == TEASER_GRADE and int(v["week"]) == week]
    print(f"teaser week {week}: 다리 {len(legs)}(신규 {n_new} · 제외 {n_del}) — " + " · ".join(f'{v["game"]} {v["side"]}' for v in legs))


WIND_MPH = 15.0                     # 바람 언더 — 2026-10-01 사전 등록, 조정 금지
WIND_GRADE = "바람 언더(관찰)"
# 홈 구장 좌표(2026) — 실외·개폐식 전부. 중립(해외 등) 경기는 판정하지 않는다(NWS 는 미국만).
STADIUM = {"BAL": (39.2780, -76.6227), "BUF": (42.7738, -78.7870), "CAR": (35.2258, -80.8528), "CHI": (41.8623, -87.6167),
           "CIN": (39.0955, -84.5161), "CLE": (41.5061, -81.6995), "DEN": (39.7439, -105.0201), "GB": (44.5013, -88.0622),
           "JAX": (30.3239, -81.6373), "KC": (39.0489, -94.4839), "MIA": (25.9580, -80.2389), "NE": (42.0909, -71.2643),
           "NYG": (40.8128, -74.0742), "NYJ": (40.8128, -74.0742), "PHI": (39.9008, -75.1675), "PIT": (40.4468, -80.0158),
           "SEA": (47.5952, -122.3316), "SF": (37.4030, -121.9700), "TB": (27.9759, -82.5033), "TEN": (36.1665, -86.7713),
           "WAS": (38.9077, -76.8645), "LA": (33.9535, -118.3392), "LAC": (33.9535, -118.3392), "ARI": (33.5276, -112.2626),
           "ATL": (33.7554, -84.4008), "DAL": (32.7473, -97.0945), "HOU": (29.6847, -95.4107), "IND": (39.7601, -86.1639),
           "MIN": (44.9738, -93.2581), "NO": (29.9511, -90.0812), "DET": (42.3400, -83.0456), "LV": (36.0909, -115.1833)}


def _nws_wind(lat, lon, kick_utc):
    """NWS 시간별 예보에서 킥오프 시각이 든 시간의 지속 풍속(mph, 돌풍 아님). 실패 None."""
    import json, urllib.request
    from datetime import timezone
    def get(u):
        return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "nfl-weekly-paper/1.0"}), timeout=30))
    try:
        hourly = get(f"https://api.weather.gov/points/{lat:.4f},{lon:.4f}")["properties"]["forecastHourly"]
        for p in get(hourly)["properties"]["periods"]:
            a = datetime.fromisoformat(p["startTime"]).astimezone(timezone.utc); b = datetime.fromisoformat(p["endTime"]).astimezone(timezone.utc)
            if a <= kick_utc < b:
                return fnum(str(p["windSpeed"]).split()[0])
    except Exception as e:
        print(f"  NWS 실패 {lat},{lon}: {e}")
    return None


def wind(week):
    """바람 언더 페이퍼(2026-10-01 Paul 「바람 언더도 페이퍼로 관찰해줘」) — 실베팅 아님.
    조건: 실외(roof outdoors/open) · 중립 아님 · NWS 시간별 예보 킥오프 시각 지속 풍속 ≥15mph → 그 시점 시장 총점 Under.
    판정 시점: 경기 당일(PT) 리프레시만 — 같은 날 여러 번이면 킥오프 전 마지막 판이 이긴다(미채점·킥오프 전 행은 덮어쓰기/삭제).
    킥오프가 지난 경기는 동결(소급 추가·삭제 금지). id = game_id:total:wind. 채점 때 실측 wind 를 note 에 붙인다."""
    print(f"wind week {week}: 10판(2026-10-16) — 바람 언더 페이퍼 중단"); return
    from datetime import timezone
    wd = os.path.join(DATA, f"{SEASON}-w{week:02d}")
    rows = rd(PICKS); keep = {r["id"]: r for r in rows}
    now = datetime.now(timezone.utc); today_pt = datetime.now().date()
    seen = []
    for g in rd(os.path.join(wd, "games.csv")):
        kick = datetime.strptime(g["kickoff_utc"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc)
        rid = f'{g["game_id"]}:total:wind'
        old = keep.get(rid)
        if kick <= now or (old and old["result"]):
            continue                                   # 킥오프 지남 → 동결
        if kick.astimezone().date() != today_pt:
            continue                                   # 경기 당일 판만 센다(일요일 아침 · 목/월 당일)
        if g["roof"] not in ("outdoors", "open") or g.get("neutral") == "1" or g["home"] not in STADIUM or fnum(g["total"]) is None:
            keep.pop(rid, None); continue
        mph = _nws_wind(*STADIUM[g["home"]], kick)
        seen.append(f'{g["away"]}@{g["home"]} {mph if mph is not None else "?"}mph')
        if mph is None or mph < WIND_MPH:
            keep.pop(rid, None); continue
        tot = fnum(g["total"])
        tags = [t for t, ok in (("20mph+", mph >= 20), ("총점 42+", tot >= 42)) if ok]
        keep[rid] = {k: "" for k in HDR} | {"id": rid, "season": SEASON, "week": week, "game": f'{g["away"]}@{g["home"]}', "market": "total",
                                           "side": f"Under {tot:g}", "line": f"{tot:g}", "odds": "-110", "grade": WIND_GRADE, "status": "suggested",
                                           "note": f"예보 {mph:g}mph(NWS 지속·{datetime.now():%m-%d %H:%M} PT)" + (" · " + " · ".join(tags) if tags else "")}
    save(list(keep.values()))
    print(f"wind week {week}: 오늘 경기 예보 " + (" · ".join(seen) or "대상 없음") + f" → 기록 {sum(1 for v in keep.values() if v['grade'] == WIND_GRADE and int(v['week']) == week)}")


ANGLE_GRADES = {"A1": "각도 관찰 A1(원정 큰 페이버릿 반대)", "A2": "각도 관찰 A2(드라이브 우위 언더독 반대)",
                "A3": "각도 관찰 A3(결장 팀 반대 3점+ 이동 → 결장 팀)",   # 2026-10-10 Paul 「A3는 등록해」(발행 세션 가설 — 역사 백테스트 불가, 전향만)
                "A4": "각도 관찰 A4(작년 플옵팀 언더독 1~8주 → 그 팀 ML)",   # 2026-10-16 Paul 「작년 경기를 재료로」 — 아래 A4 주석
                "A5": "각도 관찰 A5(3rd down 운 회귀 5~9주 → 상대 ML)",        # 2026-10-17 Paul 「둘 다 등록해」 — 아래 A5 주석
                "A6": "각도 관찰 A6(키 넘버 3·7 넘긴 이동 → 반대쪽 ATS)",       # 2026-10-17 — 아래 A6 주석
                "A7": "각도 관찰 A7(홈 언더독 +7 이상 → 홈 ATS)",                # 2026-10-17 「남는 종류 더」 — 아래 A7 주석
                "A8": "각도 관찰 A8(접전 .750+ 팀 → 그 팀 ML)",                  # 아래 A8 주석
                "A9": "각도 관찰 A9(12월~ 실외 → Over)",                           # 아래 A9 주석
                "A10": "각도 관찰 A10(색률 상위 8 수비 팀의 상대 → 상대 ML)",
                "A11": "각도 관찰 A11(경기 당일 비·뇌우 실외 → Under)",          # 2026-11-05 Paul 「a」 — B1 백테스트 방향만(n77 −3.9점)
                "A12": "각도 관찰 A12(첫 선발 백업 QB 상대 7+ 페이버릿 → 페이버릿 ML)"}   # 2026-11-05 Paul 「a」 — B3 방향만(n63 +7.8%p)       # 2026-10-18 수비 데이터 탐색 — 아래 A10 주석
A3_MOVE = 3.0   # 개장→현재 스프레드 이동(점) 문턱 — 사전 등록, 조정 금지
# 2026-11-15 조건부 스프레드 픽(Paul 「스프레드픽도 내자 · nfl도 스프레드 맞추는 방향으로」 → 검정 scripts/spread_lab.py → 「이대로 가자」 · 사전 등록 SP · 조정 금지):
#  A7(홈 언더독 +7 이상 → 홈 · 역사 2018~25 106-82 56.4% 6/8 시즌) 또는 A6(키 넘버 3·7 넘긴 이동 반대쪽 · 2024~25 73-50 59.3%)이 걸린 경기만 · 둘이 반대쪽이면 픽 없음.
#  11주차부터 {gid}:spread:SP 행(−110 · 현재 라인 · 킥오프 뒤 동결). 전향 30픽(푸시 제외) 52.4% 미만이면 폐기 · 조건별로도 보고 · 판정 Paul. 이길 팀 예측·★·ML 판단과 무관.
#  2026-11-15(밤) 조건 A13 추가(Paul 「nfl도 육각형 결장 손실을 스프레드 조건에 넣을 수 있는지 봐줘」 → 「넣어」 · data/hex_loss_scan_2026-11-15.md):
#  A13 = 러시 꼭짓점 결장 손실(team_hex: 전원 가용 가정 점수 − 이번 주 뛰는 러셔 기준 점수) 10점+ 인 팀의 **상대 쪽** ATS(현재 라인) · 두 팀 다 해당이면 제외.
#  역사 2018~25 152-109 58.2% 6/8 시즌(4주차 이후 59.2% · 2018~21 62.9% → 2022~25 53.5%). 11주차부터 · 30픽 판정(<50% 폐기 · ≥52.4% 유지) · 조정 금지.
A13_LOSS = 10
SP_START_WEEK = 11
SP_GRADE = "스프레드 픽(조건부 · A6·A7)"   # 이름은 그대로 둔다(보드·기록 행이 이 문자열로 찾음) — 조건은 A7·A6·A13
ANGLE_GRADES["SP"] = SP_GRADE
# 2026-12-27 Paul 「중단하자」 — 사전 등록 30픽 판정 14-20-4(41%) < 52.4% → 폐기. 이 시각 뒤 킥오프 경기부터 SP 행·📏 줄을 만들지 않는다(그 전 경기 행은 그대로 채점).
#  RETIRED_KEYS 에 넣지 않는다 — 거기 넣으면 아직 채점 안 된 12/27 행이 지워진다. A7·A13 관찰 장부는 계속(A6 은 같은 날 밤 폐기).
SP_STOP_UTC = "2026-12-28T06:00Z"
SP_VERDICT = "폐기(2026-12-27 Paul 「중단하자」 — 14-20-4 41% · 기준 52.4% 미달 · 새 픽 없음)"


def sp_active(g):
    """이 경기에 조건부 스프레드 픽을 만드나 — 킥오프가 중단 시각 전인 경기만(킥오프를 모르면 만들지 않음)."""
    ko = str((g or {}).get("kickoff_utc") or "")
    return bool(ko) and ko < SP_STOP_UTC


ANGLE_GRADES["A13"] = "각도 관찰 A13(러시 결장 손실 10점+ 팀의 상대 → 상대 ATS)"
# 2026-11-24 A14 사전 등록(Paul 「추천대로」 · data/cov_cap_lab_2026-11-24.md · 값만 — 서술 전용 점수 0 · 스프레드 픽 조건 아님 · 조정 금지):
#  A14 = 결장으로 커버리지 꼭짓점이 15점+ 오른 팀(team_hex: 뛰는 선수만의 상한 전 점수 cov_raw − 전원 가용 점수 ≥ 15 — 주전 커버리지 선수가 빠져 후보가 넷에 들어온 경우)의 **상대 쪽** ATS(현재 라인) · 두 팀 다 해당이면 제외.
#  역사 2018~25 상대 쪽 180-148 54.9%(그 팀 승률 43.1% · 스프레드 50% 미만 시즌 6/8 · 2022~25 100-60) — 검정 뒤 눈에 띈 결과라 전향 확인. 12주차부터 · 30픽 판정(<50% 폐기 · ≥55% 면 Paul 상정).
A14_RISE = 15
A14_START_WEEK = 12
ANGLE_GRADES["A14"] = "각도 관찰 A14(결장으로 커버리지 15점+ 오른 팀의 상대 → 상대 ATS)"


def a14_side(v, a, h, hl):
    """v = team_hex.week_values 의 경기 dict → (픽 문자열 「팀 ±라인」, 오른 팀, 오른 폭, 상한 전, 전원 가용) 또는 None(해당 없음·두 팀 다)."""
    def rise(t):
        x = v.get(t) or {}
        return (x["cov_raw"] - x["full"]["커버리지"]) if x.get("cov_raw") is not None and x.get("full") else None
    ra, rh = rise(a), rise(h)
    ya, yh = (ra is not None and ra >= A14_RISE), (rh is not None and rh >= A14_RISE)
    if ya == yh:
        return None
    up, r_ = (a, ra) if ya else (h, rh)
    return (f"{h} {hl:+g}" if ya else f"{a} {-hl:+g}"), up, r_, v[up]["cov_raw"], v[up]["full"]["커버리지"]


ANGLE_TARGET = {"SP": 30, "A13": 30, "A14": 30, "A3": 30, "A4": 20, "A5": 20, "A6": 20, "A7": 20, "A8": 20, "A9": 20, "A10": 20, "A11": 30, "A12": 30}
# 2026-11-15 Paul 「둘 다 추천대로」 — 9주차 채점 뒤 판정(사전 등록 조건 그대로):
#  A10 폐기: 20픽 7-13(35.0%) −6.65u · 조건 ≥50% & 수익 플러스 미달 → 10주차부터 생성 중단(기록 행은 남김 · 경기 단위 성적에서 제외 — A1·A2 와 같은 처리)
#  A6 유지: 23픽 14-9(60.9%) +3.73u · 조건 ≥52.4% 충족 → 관찰 줄 계속(서술 전용 · ATS 각도라 판단 근거 아님 · 10판 ML 전용 불변)
#  A3 폐기(2026-11-17 Paul 「a3버리자」 · 10주차 채점 뒤 30픽 도달): 16-14(53.3%) +0.54u · 평균 CLV +0.07점 — 사전 등록 「<50% 폐기 · ≥55% & CLV≥0 상정」 어느 쪽도 아님(중간) → Paul 결정으로 폐기. 11주차부터 생성 중단(기록 행은 남김 · 경기 단위 성적·관찰 줄에서 제외 — A10 과 같은 처리)
#  A6 폐기(2026-12-27 Paul 「A6 종결하자」): 67픽 32-31-4(50.8%) −1.91u · 기준 52.4% 미달 + 올해 ESPN 개장값이 그 주 개장이 아니라 역사 검정(2024~25)과 다른 것을 세어 왔음 → 생성 중단(기록 행은 남김 · 경기 단위 성적에서 제외)
#  A9 폐기(2027-01-01 Paul 「추천대로 종결하자」): 사전 등록 20픽 도달 7-13(35.0%) −6.64u · 평균 CLV −0.2점 — 조건 「20픽 ≥52.4%」 미달(14·15주차 소급 24픽 14-10 을 더해도 21-23 47.7%)
#   → 생성 중단(기록 행은 남김 · 경기 단위 성적에서 제외 · 소급 행 A9B 도 — retired_row)
RETIRED_KEYS = ("A1", "A2", "A10", "A3", "A6", "A9")
ANGLE_VERDICT = {"A10": "폐기(2026-11-15 Paul — 20픽 7-13 35% −6.65u · 조건 ≥50% & 수익 플러스 미달 · 생성 중단)",
                 "A3": "폐기(2026-11-17 Paul 「a3버리자」 — 30픽 16-14 53% +0.54u · 승격 조건 ≥55% 미달 · 생성 중단)",
                 "A8": "유지(2026-12-27 Paul 「추천대로 가자 일단은」 — 41픽 28-13 68% +2.11u · 배당 기대 25.9승 · 마감 대비 −2.95%p · 뒤 21픽 13-8 −3.16u(기대 14.3승) · 소액 관심 근거만·확률 불변 · 60픽에 재보고 / 2026-11-17 20픽 15-5 +5.27u 유지)",
                 "A6": "폐기(2026-12-27 Paul 「A6 종결하자」 — 67픽 32-31-4 51% −1.91u · 기준 52.4% 미달 · 올해 개장값이 역사 검정과 다른 정의 · 생성 중단)",
                 "A9": "폐기(2027-01-01 Paul 「추천대로 종결하자」 — 20픽 7-13 35% −6.64u · 기준 52.4% 미달 · 생성 중단)"}
# A11·A12(2026-11-05 사전 등록 · 조정 금지 · 서술 전용 점수 0 · 각 30픽 판정 — <50% 폐기 · ≥55% & 평균 CLV ≥0 이면 Paul 상정):
# A11 = 실외·open & ESPN 날씨 문자열 rain|shower|thunder|storm|drizzle(snow|sleet|flurr 제외) → 그 시점 총점 Under · 판정은 경기 당일(PT) 판만, 킥오프 뒤 동결.
# A12 = 언더독 팀 예상 선발 QB 가 2010~ 정규시즌 선발 기록 없음 & 그 팀 직전 경기 선발과 다름 & 상대가 스프레드 7+ 페이버릿 → 페이버릿 ML(현재 DK).
import re as _re
_RAIN = _re.compile(r"rain|shower|thunder|storm|drizzle", _re.I); _SNOWX = _re.compile(r"snow|sleet|flurr", _re.I)
_QBHIST = None


def retired_row(r):
    """폐기한 각도의 행인가 — 소급 행(id 끝 A9B·A8Bh 꼴)도 같은 각도로 본다. 경기 단위 성적에서 함께 뺀다
    (2027-01-01: 소급 행은 grade·id 끝이 달라 폐기 뒤에도 남았다 — A1 소급 3행 · A9 소급 24행)."""
    m = _re.match(r"A\d+", str(r.get("id") or "").split(":")[-1])
    return bool(m) and m.group() in RETIRED_KEYS


def _qkey(nm):
    nm = _re.sub(r"[.,'’]", "", str(nm or "").lower()).strip()
    return _re.sub(r"\s+(jr|sr|ii|iii|iv)$", "", nm)


def _qb_history(week):
    """(정규시즌 선발 QB 이름 키 집합 2010~ · {팀: 이번 시즌 이번 주 전 마지막 선발 키})"""
    global _QBHIST
    if _QBHIST is None:
        seen, last = set(), {}
        for g in sorted(rd(os.path.join(DATA, "cache", "games.csv")), key=lambda g: (int(g["season"]), int(g["week"]))):
            if g.get("game_type") != "REG" or not g.get("result") or int(g["season"]) < 2010:
                continue
            if int(g["season"]) == SEASON and int(g["week"]) >= week:
                continue
            for sd in ("away", "home"):
                k = _qkey(g.get(f"{sd}_qb_name"))
                if k:
                    seen.add(k)
                    if int(g["season"]) == SEASON:
                        last[g[f"{sd}_team"]] = k
        _QBHIST = (seen, last)
    return _QBHIST


_TRUE_ST = None


def _true_starters(week):
    """올 시즌 이번 주 전까지 실제 선발 {팀: {주: 이름}}(nfl_pull._TRUE_STARTS — 그 경기 첫 드롭백 QB · pbp+스냅 기록). 못 읽으면 {}.
    2026-12-27(발행·수집 세션 제보): 일정표 qb_name 이 올 시즌 16팀-경기 틀려 A12 가 이미 선발한 QB 를 「첫 선발」 로 다시 잡았다
    (10주차 LA@ARI 에 선발한 Carson Beck 이 일정표엔 Minshew → 16주차 ARI@NO 에 A12 NO ML 재발생)."""
    global _TRUE_ST
    if _TRUE_ST is None:
        try:
            import nfl_pull as _NP
            _NP._last_starter_by_team()
            _TRUE_ST = {t: dict(v) for t, v in _NP._TRUE_STARTS.items()}
        except Exception as _e:
            print(f"  A12 실제 선발 기록 실패({type(_e).__name__}) — 일정표 기준만")
            _TRUE_ST = {}
    return {t: {w: n for w, n in v.items() if w < week} for t, v in _TRUE_ST.items()}


def a12_first_start(dog, exp, week, seen, last, true_st):
    """A12 「첫 선발(직전 선발과 다름)」 판정 — 일정표(2010~ 선발 이름)에 없고, 올 시즌 실제 선발 기록(어느 팀이든)에도 없고, 그 팀 직전 선발과 다른 QB."""
    eq = _qkey(exp)
    if not eq or eq in seen:
        return False
    if any(_qkey(n) == eq for v in true_st.values() for n in v.values()):
        return False
    tl = true_st.get(dog) or {}
    prev = _qkey(tl[max(tl)]) if tl else last.get(dog)
    return prev not in (None, eq)   # 사전 등록 판정 픽 수(pending_rules)
# A4(2026-10-16 사전 등록 · 조정 금지): 작년 플레이오프 팀이 비플옵 팀 상대로 ML 언더독(무비그 <50%)인 1~8주 경기 → 그 팀 ML(현재 DK 배당).
# 근거 2018~25 정규시즌(16개 각도 탐색 중 선택 — 사후 선택 위험): 1~4주 24-14 실제 63% vs 시장 40% 수익 +50%(z +3.0) · 5~8주 19-23 +6% · 9주~ 소멸(−6%)
# · 시즌별 1~8주 6/8 플러스 · 2026 1~4주 3-2 +52%. 판정: 20픽에서 ≥50% & 수익 플러스면 유지, 아니면 폐기. 10판부터 A1·A2 는 생성 중단(기록만 남김).
A4_MAX_WEEK = 8
# A5(2026-10-17 사전 등록 · 조정 금지): 그 주 전까지 시즌 3rd down 전환율 32팀 순위가 공격 EPA/플레이 순위보다 10계단+ 좋은 팀(= 3rd down 이 실력보다 잘 풀림)의
# **상대 ML**(현재 DK 배당). 5~9주만(10주~ 는 시장이 따라잡음). 근거 2018~25 as-of: 5~18주 186-116 잔차 +5.4%p z2.05 수익 +3.4% · 5~9주 87-46 +9.6%p 수익 +13.4%
# · 10~18주 +2.1%p 수익 −4.6% · 시즌 5/8 · 2026 4-1. 같은 계열 턴오버 마진 +1/경기 상대 +3.4%p(6/8). 14개 가설 탐색 중 선택(사후 선택 위험). 판정 20픽 ≥50% & 수익 플러스.
A5_WEEKS = (5, 9); A5_GAP = 10
# A6(2026-10-17 사전 등록 · 조정 금지): 개장 스프레드 → 현재(킥오프 직전 = 마감) 스프레드가 |3| 또는 |7| 을 넘어 이동한 경기 → **이동 반대쪽**(현재 라인, −110).
# 근거 ESPN 개장·마감 2024~25 123경기: 반대쪽 ATS 73-50(59%) · 2024 63%·2025 56% · 언더독 쪽 이동일 때 65% / 페이버릿 쪽 56%. 7개 가격·타이밍 가설 중 선택.
# 개장 라인은 games.csv open_spread_home(수집 세션 첫 수집 시점 ESPN 개장값). 판정 20픽 ≥52.4%.
A6_KEYS = (3.0, 7.0)
# A7·A8·A9(2026-10-17 사전 등록 · 조정 금지 · 예측시장 이후 24~25 시대에 남은 꼴 — 전 시대엔 없거나 약했음, 「시대가 바뀌었나」 전향 검증):
#  A7 홈 언더독 +7 이상 → 홈 ATS(현재 라인): 전 18~23 77-67 53.5% · 후 24~25 29-15 65.9%(z2.1). 판정 20픽 ≥52.4%.
#  A8 그 주 전 한 포제션(8점 이내) 경기 4+ & 승률 .750+ 팀 → 그 팀 ML: 전 잔차 −0.6%p · 후 92-43 실제 68% vs 시장 57%(+11.1%p z2.8). 5주차~. 판정 20픽 ≥50% & 수익 플러스.
#  A9 12월·1월 실외 경기 → Over(현재 총점): 전 174-178 49.4% · 후 66-44 60.0%(z2.1). 판정 20픽 ≥52.4%.
A7_LINE = 7.0; A8_MIN_GAMES = 4; A8_PCT = .75
# A10(2026-10-18 사전 등록 · 조정 금지): 그 주 전까지 색률(색/상대 드롭백, PFR advstats def) 32팀 상위 8 수비 팀의 **상대 ML**. 5주차~.
# 근거 2018~25 as-of(수비 6가설 중 유일한 일관 신호 — 색 팀 쪽이 시장보다 못 이김): 색 팀 ML 잔차 전 18~23 −4.7%p(0/6 시즌 플러스) · 후 24~25 −3.4%p(1/2) · 색 팀 ATS 46%/45%.
# 해석: 색은 잡음이 큰 지표인데 시장(대중)이 「색 많은 수비 = 강함」으로 과대평가. 판정 20픽 ≥50% & 수익 플러스.
A10_TOP = 8
_SK = None


def _sack_rate(week, T):
    """{team: 색/상대 드롭백} — advstats_week_def_<SEASON>.csv(week 미만) + 연구 T 의 defteam 드롭백. 3경기 미만 팀 제외."""
    import csv as _csv2
    p = os.path.join(DATA, "cache", f"advstats_week_def_{SEASON}.csv")
    if not os.path.exists(p) or not T:
        return {}
    sacks = defaultdict(float); gms = defaultdict(set)
    for r in _csv2.DictReader(open(p, encoding="utf-8-sig")):
        if r.get("game_type") != "REG" or int(r.get("week") or 0) >= week:
            continue
        t = {"WSH": "WAS", "LAR": "LA"}.get(r["team"], r["team"]); sacks[t] += fnum(r.get("def_sacks")) or 0; gms[t].add(r["game_id"])
    db = defaultdict(float)
    for (gid, wk, pt, dt), x in T.items():
        if wk < week:
            db[dt] += x.get("db", 0)
    return {t: sacks[t] / db[t] for t in sacks if db.get(t) and len(gms[t]) >= 3}
_PO = None
_ONE = None


def _one_score():
    """{team: (승률, 경기 수)} — 올 시즌 끝난 경기 중 8점 이내(동점 제외), data/cache/games.csv."""
    global _ONE
    if _ONE is None:
        acc = {}
        for g in rd(os.path.join(DATA, "cache", "games.csv")):
            if g.get("season") != str(SEASON) or g.get("game_type") != "REG" or not g.get("result"):
                continue
            d = fnum(g["result"]) or 0
            if d == 0 or abs(d) > 8:
                continue
            for t, won in ((g["home_team"], d > 0), (g["away_team"], d < 0)):
                a_ = acc.setdefault(t, [0, 0]); a_[0] += won; a_[1] += 1
        _ONE = {t: (w / n, n) for t, (w, n) in acc.items() if n}
    return _ONE


def _last_playoff():
    """작년(SEASON−1) 플레이오프에 나간 팀 집합 — data/cache/games.csv 의 비정규시즌 경기."""
    global _PO
    if _PO is None:
        _PO = set()
        for g in rd(os.path.join(DATA, "cache", "games.csv")):
            if g.get("season") == str(SEASON - 1) and g.get("game_type") != "REG" and g.get("result"):
                _PO.add(g["home_team"]); _PO.add(g["away_team"])
    return _PO


def angles(week):
    """2026-10-04 Paul 「페이퍼 관찰로」 — 최근 3시즌 탐색(explore_recent.py)의 약한 꼴 두 개를 2026 전향으로 잰다(실베팅 아님).
    A1 원정 팀이 −7 이상 페이버릿 → 홈 언더독 쪽(홈 +라인) · A2 시즌 드라이브 득점 차(공격 − 수비 드라이브당 득점)가 상대보다 0.5+ 큰 팀이
    언더독 → 그 반대(페이버릿) 쪽. 판정: 킥오프 전 리프레시마다 다시(범위 밖이면 미채점 행 삭제), 킥오프 지난 경기는 동결.
    A3(2026-10-10) 개장→현재 스프레드가 **결장 확정 팀**(★주전 Out/Doubtful 최종 지정 또는 백업 QB 선발 — 연습 보고만이면 제외) 반대쪽으로 3점+ 이동
    → 결장 팀 쪽(현재 라인). 가설(발행 세션): 시장이 결장을 과하게 감점한다. 역사 개장 라인이 없어 백테스트 불가 — 전향만, 기존 증거는 반대(백업 QB ATS 49.9%).
    사전 등록: 각 30픽 또는 정규시즌 끝 보고 · <50% 폐기 · ≥55% & 평균 CLV ≥0 이면 Paul 상정."""
    from datetime import timezone
    import stat_research as SR
    wd = os.path.join(DATA, f"{SEASON}-w{week:02d}")
    rows = rd(PICKS); keep = {r["id"]: r for r in rows}
    games = {g["game_id"]: g for g in rd(os.path.join(wd, "games.csv"))}
    inj = {r["team"]: r for r in rd(os.path.join(wd, "injuries.csv"))}
    now = datetime.now(timezone.utc)
    try:
        T, _P, _N = SR.load(SEASON, cache=False)
    except Exception:
        T = {}
    off, de = defaultdict(list), defaultdict(list)
    for (g, wk, pt, dt), x in T.items():
        if wk < week:
            off[pt].append(x); de[dt].append(x)

    def ppd(xs):
        d = sum(x.get("dr", 0) for x in xs)
        return sum(x.get("dr_pts", 0) for x in xs) / d if d else None

    def gp(t):
        return len(off[t])
    cand = {}
    for m in rd(os.path.join(wd, "model.csv")):
        g = games.get(m["game_id"]) or {}
        a, h = m["away"], m["home"]
        hl = fnum(m["mkt_spread_home"])            # 홈 베팅 라인(+ = 홈 언더독)
        if hl is None:
            continue
        os_ = fnum(g.get("open_spread_home"))
        if os_ is not None and "A3" not in RETIRED_KEYS:   # A3 — 결장 확정 팀 반대쪽으로 3점+ 이동(2026-11-17 폐기 — 생성 중단)
            def absent(t):
                x = inj.get(t) or {}
                return bool(x.get("qb_flag")) or ((fnum(x.get("n_starters_missing")) or 0) > 0 and not x.get("final_pending"))
            mv = hl - os_                           # + = 홈 라인이 나빠짐(원정 쪽으로 이동)
            if mv >= A3_MOVE and absent(h):
                cand[f'{m["game_id"]}:spread:A3'] = (f"{a}@{h}", f"{h} {hl:+g}", "A3", f"홈 {h} 결장 확정 · 개장 {os_:+g} → 지금 {hl:+g}(홈 기준, {mv:+g}점 반대 이동)", "spread", f"{hl:+g}", "-110")
            elif -mv >= A3_MOVE and absent(a):
                cand[f'{m["game_id"]}:spread:A3'] = (f"{a}@{h}", f"{a} {-hl:+g}", "A3", f"원정 {a} 결장 확정 · 개장 {os_:+g} → 지금 {hl:+g}(홈 기준, {-mv:+g}점 반대 이동)", "spread", f"{-hl:+g}", "-110")
        if week <= A4_MAX_WEEK:                     # A4 — 작년 플옵팀이 비플옵 팀 상대 ML 언더독
            ia_, ih_ = _imp(g.get("ml_away")), _imp(g.get("ml_home"))
            if ia_ and ih_:
                pa_, ph_ = ia_ / (ia_ + ih_), ih_ / (ia_ + ih_)
                po = _last_playoff()
                for t, p_, o_ in ((a, pa_, g.get("ml_away")), (h, ph_, g.get("ml_home"))):
                    other = h if t == a else a
                    if t in po and other not in po and p_ < 0.5:
                        cand[f'{m["game_id"]}:ml:A4'] = (f"{a}@{h}", f"{t} ML", "A4", f"작년 플옵팀 {t} 언더독(무비그 {100 * p_:.0f}% · 상대 {other} 비플옵) · {week}주차", "ml", "", o_ or "+100")
        if A5_WEEKS[0] <= week <= A5_WEEKS[1] and T:          # A5 — 3rd down 운 회귀(상대 ML)
            d3r, epar = {}, {}
            for t_ in set(off):
                o_rows = off[t_]
                if len(o_rows) < 3:
                    continue
                d3 = sum(x.get("d3", 0) for x in o_rows); n_ = sum(x.get("n", 0) for x in o_rows) or 1
                d3r[t_] = (sum(x.get("d3c", 0) for x in o_rows) / d3) if d3 else None; epar[t_] = sum(x.get("epa", 0) for x in o_rows) / n_

            def _rk(vals, t_):
                xs = sorted((v for v in vals.values() if v is not None), reverse=True); v = vals.get(t_)
                return None if v is None else xs.index(v) + 1
            for t, opp, o_ in ((a, h, g.get("ml_home")), (h, a, g.get("ml_away"))):
                r3, re_ = _rk(d3r, t), _rk(epar, t)
                if r3 and re_ and re_ - r3 >= A5_GAP:
                    cand[f'{m["game_id"]}:ml:A5'] = (f"{a}@{h}", f"{opp} ML", "A5", f"{t} 3rd down {r3}위 vs 공격 EPA {re_}위(+{re_ - r3}) → 상대 {opp} · {week}주차", "ml", "", o_ or "+100")
        if week >= 5 and "A10" not in RETIRED_KEYS:             # A10 — 색률 상위 8 수비 팀의 상대 ML(2026-11-15 폐기 — 생성 중단)
            global _SK
            if _SK is None:
                _SK = _sack_rate(week, T)
            if _SK:
                order = sorted(_SK, key=lambda t_: -_SK[t_])
                for t, opp, o_ in ((a, h, g.get("ml_home")), (h, a, g.get("ml_away"))):
                    if t in order[:A10_TOP]:
                        cand[f'{m["game_id"]}:ml:A10'] = (f"{a}@{h}", f"{opp} ML", "A10", f"{t} 색률 {100 * _SK[t]:.1f}%({order.index(t) + 1}위) → 상대 {opp}", "ml", "", o_ or "+100")
        _w = str(g.get("weather") or "")
        _tl11 = fnum(m.get("mkt_total"))
        try:
            _kd = (datetime.strptime(g.get("kickoff_utc", ""), "%Y-%m-%dT%H:%MZ") - timedelta(hours=8)).date()
        except Exception:
            _kd = None
        if (_tl11 is not None and _kd == datetime.now().date() and (g.get("roof") or "").lower() in ("outdoors", "open")
                and _RAIN.search(_w) and not _SNOWX.search(_w)):                 # A11 — 경기 당일 비·뇌우 → Under
            cand[f'{m["game_id"]}:total:A11'] = (f"{a}@{h}", f"Under {_tl11:g}", "A11", f"경기 당일 날씨 「{_w}」 · 실외({g.get('roof')}) · 총점 {_tl11:g}", "total", f"{_tl11:g}", "-110")
        if abs(hl) >= 7:                                                         # A12 — 첫 선발 백업 QB 상대 7+ 페이버릿 ML
            seen_, last_ = _qb_history(week)
            dog, fav, fo = (h, a, g.get("ml_away")) if hl > 0 else (a, h, g.get("ml_home"))
            if a12_first_start(dog, (inj.get(dog) or {}).get("expected_qb"), week, seen_, last_, _true_starters(week)):
                cand[f'{m["game_id"]}:ml:A12'] = (f"{a}@{h}", f"{fav} ML", "A12", f"{dog} 예상 선발 {(inj.get(dog) or {}).get('expected_qb')} 첫 선발(직전 선발과 다름) · {fav} {-abs(hl):+g} 페이버릿", "ml", "", fo or "-300")
        if hl >= A7_LINE:                                       # A7 — 홈 언더독 +7 이상(홈 ATS)
            cand[f'{m["game_id"]}:spread:A7'] = (f"{a}@{h}", f"{h} {hl:+g}", "A7", f"홈 {h} 언더독 {hl:+g}", "spread", f"{hl:+g}", "-110")
        if week >= 5:                                           # A8 — 접전 .750+ 팀 ML
            for t, o_ in ((a, g.get("ml_away")), (h, g.get("ml_home"))):
                pct_, n1 = _one_score().get(t, (0, 0))
                if n1 >= A8_MIN_GAMES and pct_ >= A8_PCT:
                    cand[f'{m["game_id"]}:ml:A8'] = (f"{a}@{h}", f"{t} ML", "A8", f"{t} 한 포제션 경기 {round(pct_ * n1)}-{n1 - round(pct_ * n1)}({100 * pct_:.0f}%)", "ml", "", o_ or "+100")
        _kick = g.get("kickoff_utc") or ""
        _tl = fnum(m.get("mkt_total"))
        if "A9" not in RETIRED_KEYS and _tl is not None and _kick[5:7] in ("12", "01") and (g.get("roof") or "").lower() in ("outdoors", "open"):   # A9(2027-01-01 폐기 — 생성 중단) — 12월~ 실외 오버
            cand[f'{m["game_id"]}:total:A9'] = (f"{a}@{h}", f"Over {_tl:g}", "A9", f"{_kick[:10]} 실외({g.get('roof')}) · 총점 {_tl:g}", "total", f"{_tl:g}", "-110")
        if os_ is not None and hl != os_ and "A6" not in RETIRED_KEYS:                      # A6(2026-12-27 폐기 — 생성 중단) — 키 넘버 역행(이동 반대쪽, 현재 라인)
            crossed = any((abs(os_) < k <= abs(hl)) or (abs(hl) < k <= abs(os_)) for k in A6_KEYS)
            if crossed:
                moved_home = hl < os_                           # 홈 라인이 작아짐 = 홈 쪽으로 이동 → 반대 = 원정
                side_ = f"{a} {-hl:+g}" if moved_home else f"{h} {hl:+g}"
                cand[f'{m["game_id"]}:spread:A6'] = (f"{a}@{h}", side_, "A6", f"개장 {os_:+g} → 지금 {hl:+g}(홈 기준) 키 넘버 넘김 · 이동 반대쪽", "spread", side_.split()[1], "-110")
    if week >= SP_START_WEEK:   # A13 러시 결장 손실 → 상대 쪽(육각형 값 · 11주차~)
        try:
            import team_hex as _TH
            _HX = _TH.week_values(week)
        except Exception as _e:
            _HX = {}; print(f"  A13 육각형 값 실패({type(_e).__name__}) — 이번 판 A13 없음")
        for m in rd(os.path.join(wd, "model.csv")):
            a, h = m["away"], m["home"]; hl = fnum(m["mkt_spread_home"]); v = _HX.get(f"{a}@{h}") or {}
            if hl is None:
                continue

            def _loss(t):
                x = v.get(t) or {}
                return (x["full"]["러시"] - x["scores"]["러시"]) if x.get("full") and x.get("scores") else None
            la, lh = _loss(a), _loss(h)
            ya, yh = (la is not None and la >= A13_LOSS), (lh is not None and lh >= A13_LOSS)
            if ya != yh:
                lose, loss = (a, la) if ya else (h, lh)
                side_ = f"{h} {hl:+g}" if ya else f"{a} {-hl:+g}"
                cand[f'{m["game_id"]}:spread:A13'] = (f"{a}@{h}", side_, "A13", f'{lose} 러시 결장 손실 {loss}점(뛰는 러셔 기준 {v[lose]["scores"]["러시"]} · 전원 가용이면 {v[lose]["full"]["러시"]})',
                                                      "spread", side_.split()[1], "-110")
            if week >= A14_START_WEEK:   # A14 결장으로 커버리지 15점+ 오른 팀 → 상대 쪽(값만 · 스프레드 픽 조건 아님)
                _a14 = a14_side(v, a, h, hl)
                if _a14:
                    cand[f'{m["game_id"]}:spread:A14'] = (f"{a}@{h}", _a14[0], "A14", f"{_a14[1]} 커버리지 결장으로 +{_a14[2]}점(뛰는 선수만 {_a14[3]} · 전원 가용이면 {_a14[4]})", "spread", _a14[0].split()[1], "-110")
    if week >= SP_START_WEEK:   # 조건부 스프레드 픽 — A7·A6·A13 후보에서(하나뿐이거나 같은 팀이면 픽 · 반대면 없음)
        for _gid in {k.split(":")[0] for k in cand}:
            if not sp_active(games.get(_gid)):
                continue
            _c = [cand[k] for k in (f"{_gid}:spread:A7", f"{_gid}:spread:A6", f"{_gid}:spread:A13") if k in cand]
            if _c and len({c[1].split()[0] for c in _c}) == 1:
                cand[f"{_gid}:spread:SP"] = (_c[0][0], _c[0][1], "SP", " + ".join(c[2] for c in _c) + " 조건 — " + " / ".join(c[3] for c in _c), "spread", _c[0][5], "-110")
    n_new = n_del = 0
    for rid, r in list(keep.items()):
        if r["grade"] in ANGLE_GRADES.values() and int(r["week"]) == week and not r["result"] and rid not in cand:
            if rid.split(":")[-1] in RETIRED_KEYS:   # 2026-11-15: 폐기 각도의 미채점 행은 킥오프가 지났어도 지운다(A10 폐기 05:26 보다 05:25 리프레시가 먼저 돌아 10주차 5행이 남음 — 보드 제보)
                del keep[rid]; n_del += 1
                continue
            g = games.get(rid.split(":")[0]) or {}
            if g.get("kickoff_utc") and datetime.strptime(g["kickoff_utc"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc) <= now:
                continue                            # 킥오프 지남 — 동결
            del keep[rid]; n_del += 1
    for rid, (game, side, key, why, market, line, odds) in cand.items():
        g = games.get(rid.split(":")[0]) or {}
        if g.get("kickoff_utc") and datetime.strptime(g["kickoff_utc"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc) <= now and rid in keep:
            continue
        if g.get("kickoff_utc") and datetime.strptime(g["kickoff_utc"], "%Y-%m-%dT%H:%MZ").replace(tzinfo=timezone.utc) <= now:
            continue                                # 이미 시작한 경기는 새로 넣지 않는다
        n_new += rid not in keep
        keep[rid] = {k: "" for k in HDR} | {"id": rid, "season": SEASON, "week": week, "game": game, "market": market, "side": side,
                                           "line": line, "odds": odds, "grade": ANGLE_GRADES[key], "status": "suggested",
                                           "note": f"{why} · {datetime.now():%m-%d %H:%M} PT 판"}
    save(list(keep.values()))
    legs = [v for v in keep.values() if v["grade"] in ANGLE_GRADES.values() and int(v["week"]) == week]
    print(f"angles week {week}: {len(legs)}(신규 {n_new} · 제외 {n_del}) — " + " · ".join(f'{v["game"]} {v["side"]}({v["id"][-2:]})' for v in legs))


def grade(week):
    wd = os.path.join(DATA, f"{SEASON}-w{week:02d}")
    res = {f'{r["away"]}@{r["home"]}': r for r in rd(os.path.join(wd, "results.csv")) if r["status"] == "STATUS_FINAL"}
    rows = rd(PICKS); n = 0
    for r in rows:
        if int(r["week"]) != week or r["result"]:
            continue
        x = res.get(r["game"])
        if not x:
            continue
        wl, score = _grade_one(r, x)
        if wl is None:
            continue
        o = fnum(r["odds"]) or -110
        r["result"], r["score"] = wl, score
        st = fnum(r.get("stake")) or 1.0
        r["units"] = "0" if wl == "P" else (f"{-st:g}" if wl == "L" else f"{st * (100 / abs(o) if o < 0 else o / 100):.3f}")
        n += 1
    # CLV(2026-10-01) — 승패보다 잡음이 훨씬 작아 수십 건이면 「우리 정보가 시장보다 빨랐나」가 보인다
    close = _closing(week); nc = 0
    cdk = _closing_dk(week)
    for gid, c in cdk.items():                     # DK 마감이 있으면 그걸 마감 라인으로(nflverse 보다 우리 북과 같은 기준)
        hl, tl = fnum(c.get("spread_home")), fnum(c.get("total"))
        if hl is not None or tl is not None:
            close[gid] = (hl if hl is not None else (close.get(gid) or (None, None))[0], tl if tl is not None else (close.get(gid) or (None, None))[1])
    for r in rows:
        if int(r["week"]) == week and not r.get("clv_prob") and r["grade"] not in (TEASER_GRADE,):
            co, cp = clv_price(r, cdk.get(r["id"].split(":")[0]))
            if cp is not None:
                r["closing_odds"], r["clv_prob"] = co, f"{cp:+.1f}"
    act = {r["game_id"]: r.get("wind", "") for r in rd(os.path.join(DATA, "cache", "games.csv")) if r.get("season") == str(SEASON)}
    for r in rows:
        if r["grade"] == WIND_GRADE and int(r["week"]) == week and r["result"] and "실측" not in r["note"]:
            r["note"] += f' · 실측 wind {act.get(r["id"].split(":")[0]) or "결측"}' 
    for r in rows:
        if int(r["week"]) == week and not r.get("clv") and r["grade"] != TEASER_GRADE:
            c, v = clv_of(r, close.get(r["id"].split(":")[0]))
            if v is not None:
                r["closing_line"], r["clv"] = f"{c:g}", f"{v:+g}"; nc += 1
    save(rows); print(f"grade week {week}: {n}행 채점 · CLV {nc}행")


def angle_game_record(rows):
    """각도 페이퍼 경기 단위 성적(2026-11-05 Paul 승인 B2 — 같은 경기·같은 시장·같은 팀 쪽 각도 여러 개는 1건).
    각도별 적립은 그대로 두고 집계만 묶는다. → (W, L, P, 묶음 수, 2개+ 겹친 묶음 수)"""
    grp = {}
    for r in rows:
        if not str(r.get("grade", "")).startswith("각도 관찰") or r.get("result") not in ("W", "L", "P"):
            continue
        k = (r["id"].split(":")[0], r.get("market", ""), str(r.get("side", "")).split(" ")[0])
        grp.setdefault(k, []).append(r["result"])
    sides = defaultdict(set)
    for (gid, mk, team) in grp:
        sides[(gid, mk)].add(team)
    conflict = {k for k, v in sides.items() if len(v) >= 2}   # 2026-11-05 복기/개선/수정: 상충 경기는 전적에서 뺀다
    grp = {k: v for k, v in grp.items() if (k[0], k[1]) not in conflict}
    w = sum(1 for v in grp.values() if v[0] == "W"); l = sum(1 for v in grp.values() if v[0] == "L")
    return w, l, len(grp) - w - l, len(grp), sum(1 for v in grp.values() if len(v) >= 2), len(conflict)


def stats():
    rows = [r for r in rd(PICKS) if r["result"] in ("W", "L", "P")]
    def rec(xs, units=True):
        w = sum(1 for x in xs if x["result"] == "W"); l = sum(1 for x in xs if x["result"] == "L"); p = len(xs) - w - l
        u = sum(fnum(x["units"]) or 0 for x in xs)
        pct = f"{100 * w / (w + l):.1f}%" if w + l else "—"
        return f"{w}-{l}" + (f"-{p}" if p else "") + f" {pct}" + (f" {u:+.2f}u" if units else "")
    placed = [r for r in rows if r["status"] == "placed"]; sug = [r for r in rows if r["status"] != "placed"]
    # 2026-10-21 10판 정리: 각도 페이퍼를 판정 진행도와 함께 맨 위에(사전 등록 목표 — A3 30픽 · A4~A10 20픽, 조정 금지)
    print(f"📊 NFL {SEASON} 페이퍼 성적(10판 ML · 각도 판정은 사전 등록 픽 수에서 · 유닛은 그 배당 기준)")
    for k in ("A3", "A4", "A5", "A6", "A7", "A8", "A9", "A10", "A11", "A12", "A13", "A14"):
        xs = [r for r in rows if r["grade"] == ANGLE_GRADES[k]]
        print(f"  {ANGLE_GRADES[k]}: {rec(xs) if xs else '0픽'} · " + (f"판정 = {ANGLE_VERDICT[k]}" if k in ANGLE_VERDICT else f"판정까지 {len(xs)}/{ANGLE_TARGET[k]}픽"))
    # 2026-11-20 Paul 「nfl 처리해줘」(보드 복기 — IND@HOU 가 A6 관찰 행과 스프레드 픽 행에 둘 다 패로 적힘): 장부는 따로 두고(합산 없음) 겹침만 한 줄로 밝힌다
    _sp = [r for r in rows if r["grade"] == SP_GRADE]
    _spn = sum(1 for r in _sp if r["result"] in ("W", "L"))
    _a6g = {(r["id"].split(":")[0], r["side"].split()[0]) for r in rows if r["grade"] == ANGLE_GRADES["A6"]}
    _ov = sum(1 for r in _sp if (r["id"].split(":")[0], r["side"].split()[0]) in _a6g)
    print(f"  {SP_GRADE}: {rec(_sp) if _sp else '0픽'} · 판정 = {SP_VERDICT}"
          + f" · 스프레드 픽 {len(_sp)}건 중 A6 조건 {_ov}건은 A6 장부와 같은 경기(장부는 따로 — 두 줄을 합산하지 않는다)")
    _w, _l, _p, _n, _dup, _cf = angle_game_record([r for r in rows if not retired_row(r)])
    print(f"  ▶ 경기 단위(같은 경기·같은 시장·같은 팀 쪽 각도는 1건): {_w}-{_l}" + (f"-{_p}" if _p else "")
          + f" · {_n}건 중 각도 2개+ 겹친 건 {_dup} · 상충(같은 경기 반대쪽 각도) {_cf}경기는 전적 제외 — 각도별 줄은 겹침을 중복으로 센다")
    print("— 아래는 10판 전 기록(참고 · 손익분기 52.4%(−110) 기준) —")
    # 2026-10-05 Paul 승인: 모델 페이퍼(관찰·참고)는 보고에서 뺀다(기록·추적기는 유지) · 발행 방향은 동전 — 적중률만(유닛 없음)
    print(f"■ 실베팅 {len(placed)}픽 {rec(placed)}")
    _pubj = [r for r in rows if r["grade"].startswith("관심(발행)") and r.get("result")]   # 2026-11-16(보드 대기 2): 발행 판단(관심·소액 관심) 성적 줄이 보고에 없던 것
    if _pubj:
        print(f"■ 발행 판단(관심·소액 관심 · 페이퍼) {len(_pubj)}픽 {rec(_pubj)}")
    dirs = [r for r in rows if r["grade"].startswith("방향(발행)")]
    if dirs:
        print(f"■ 발행 방향(예측 쪽 · 돈 아님) {rec(dirs, units=False)}")
    for lab, xs in (("실베팅", placed), ("발행 판단", [r for r in rows if r["grade"].startswith("관심(발행)")]), ("발행 방향", dirs)):
        cv = [fnum(r.get("clv")) for r in xs if fnum(r.get("clv")) is not None]
        cp = [fnum(r.get("clv_prob")) for r in xs if fnum(r.get("clv_prob")) is not None]
        if cv:
            print(f"  평균 CLV {lab}: {sum(cv) / len(cv):+.2f}점(n {len(cv)} · 우리 쪽 이동 {sum(1 for v in cv if v > 0)} / 반대 {sum(1 for v in cv if v < 0)})")
        if cp and lab == "실베팅":
            print(f"  평균 가격 CLV {lab}: {sum(cp) / len(cp):+.1f}%p(n {len(cp)} — 마감 무비그 확률 − 잡은 배당 확률, ML 포함)")
    for lab, key in (("시장", "market"), ("등급", "grade"), ("주차", "week")):
        by = defaultdict(list)
        for r in placed: by[r[key]].append(r)
        print(f"  {lab}: " + " · ".join(f"{k} {rec(v)}" for k, v in sorted(by.items(), key=lambda kv: str(kv[0]))))
    for g in ("새 정보(관찰)", "새 정보(판 이전·대조)", TEASER_GRADE, WIND_GRADE, ANGLE_GRADES["A1"], ANGLE_GRADES["A2"]):
        xs = [r for r in rows if r["grade"] == g]
        if xs:
            print(f"  페이퍼 {g}: {rec(xs)}")
    bk = sorted({r["grade"] for r in rows if r["grade"].endswith("(소급)")})
    if bk:   # 2026-10-05 1~3주차 소급(backfill_weeks.py) — 전향 판정 표본과 따로
        print("  소급 백테스트(기록용 · 전향 판정에 안 섞음): " + " · ".join(f'{g} {rec([r for r in rows if r["grade"] == g])}' for g in bk))


def watch_obs():
    """2026-11-16 Paul 「추천대로」(NFL 보드 대기 1·3 — 관찰만 · 예측·★ 무변경):
    ① 동전 경기(시장 승자 확률 < 52%)에서 관찰 각도 2개+ 가 시장 승자의 **반대 팀**을 가리킨 경기 — 반대 팀 승-패(6주차 DAL@GB 가 계기 · 20경기 뒤 보고 · 폐기 각도·총점 각도 제외).
    ② 시장 ★★★★(75%+) 경기 승-패 — 30경기 도달 시 보고(8주차까지 11-7)."""
    import glob
    rows = rd(PICKS)
    ang = defaultdict(set)
    for r in rows:
        k = r["id"].split(":")[-1]
        if r.get("grade", "").startswith("각도 관찰") and k not in RETIRED_KEYS and r.get("market") in ("ml", "spread"):
            ang[(str(r["week"]), r["game"])].add((k, str(r["side"]).split()[0]))
    w = l = 0; s4w = s4l = 0; ex = []
    for pth in sorted(glob.glob(os.path.join(DATA, f"{SEASON}-w*", "predictions.csv"))):
        for x in rd(pth):
            if x.get("src") != "시장" or x.get("result") not in ("W", "L"):
                continue
            p_ = fnum(x.get("p_pick")) or 0
            if p_ >= 0.75:
                s4w += x["result"] == "W"; s4l += x["result"] == "L"
            if p_ < 0.52:
                a_, h_ = x["game"].split("@"); opp = h_ if x["pick"] == a_ else a_
                ks = sorted(k for k, t in ang.get((str(x["week"]), x["game"]), ()) if t == opp)
                if len(ks) >= 2:
                    won = x["result"] == "L"; w += won; l += (not won); ex.append(f'{x["week"]}주 {x["game"]} {opp}({"·".join(ks)}) {"승" if won else "패"}')
    print(f"■ 관찰(값만): 동전 경기(시장 <52%)에서 각도 2개+ 가 반대 팀 — {w + l}/20경기 반대 팀 {w}-{l}" + (" · 📣 20경기 도달 — Paul 에게 보고" if w + l >= 20 else "") + (f" · {' / '.join(ex[-4:])}" if ex else ""))
    print(f"■ 관찰(값만): 시장 ★★★★(75%+) {s4w}-{s4l}" + (f" {100 * s4w / (s4w + s4l):.0f}%" if s4w + s4l else "") + f" · {s4w + s4l}/30경기(기대 82%)" + (" · 30경기 보고 끝(12/25 Paul — 43경기 32-11 74% · 표본 작아 판단 없음 · 값만 계속)" if s4w + s4l >= 30 else ""))


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("suggest"); s.add_argument("--week", type=int, required=True)
    p = sub.add_parser("place"); p.add_argument("--week", type=int, required=True); p.add_argument("--id"); p.add_argument("--all-candidates", action="store_true")
    p.add_argument("--line"); p.add_argument("--odds"); p.add_argument("--note", default=""); p.add_argument("--stake", help="베팅 크기(유닛) — 기본 1"); p.add_argument("--side", help="모델 행과 다른 쪽이면 별도 :P 행")
    l = sub.add_parser("lean"); l.add_argument("--week", type=int, required=True); l.add_argument("--id", required=True); l.add_argument("--side", required=True)
    l.add_argument("--line", required=True); l.add_argument("--odds", default="-110"); l.add_argument("--note", default="")
    g = sub.add_parser("grade"); g.add_argument("--week", type=int, required=True)
    sub.add_parser("wind").add_argument("--week", type=int, required=True)
    sub.add_parser("angles").add_argument("--week", type=int, required=True)
    t = sub.add_parser("teaser"); t.add_argument("--week", type=int, required=True); t.add_argument("--game"); t.add_argument("--cents"); t.add_argument("--src", default="")
    sub.add_parser("stats")
    a = ap.parse_args()
    if a.cmd == "suggest": suggest(a.week)
    elif a.cmd == "place": place(a.week, a.id, a.all_candidates, a.line, a.odds, a.note, a.side, a.stake)
    elif a.cmd == "lean": lean(a.week, a.id, a.side, a.line, a.odds, a.note)
    elif a.cmd == "grade": grade(a.week)
    elif a.cmd == "teaser": teaser(a.week, a.game, a.cents, a.src)
    elif a.cmd == "wind": wind(a.week)
    elif a.cmd == "angles": angles(a.week)
    else:
        stats()
        try:
            watch_obs()
        except Exception as _e:
            print(f"■ 관찰 집계 실패({type(_e).__name__})")


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    main()

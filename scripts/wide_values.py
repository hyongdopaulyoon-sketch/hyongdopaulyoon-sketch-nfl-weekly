# -*- coding: utf-8 -*-
"""wide_values.py — 수집 범위 확대 값 줄 3종(값만 · 2026-12-24 Paul 「수집범위 넓혀보자」 → 수집 세션 후보 3·4·5·8번 → 「모두진행」).

- 💱 Kalshi 승패 가격(후보 3): 공개 API 의 그 경기 두 팀 「이긴다」 계약 매수·매도 값(수수료 미반영). DK·Polymarket 옆 세 번째 가격.
- 🧮 ESPN 전력 지수 FPI(후보 4): 경기 승률(espn_summary predictor) + 팀 FPI·효율 순위(powerindex). 앞으로 값만 — 과거 값은 경기 뒤에 고쳐졌을 수 있어 백테스트에 쓰지 않는다.
- 📐 스페셜팀·패스 성향(후보 5·8): 이미 받는 pbp 에서 계산. 스페셜팀 EPA/경기 = 스페셜팀 플레이(킥오프·펀트·필드골·추가점 — pbp special 열 · special_teams_play 는 필드골이 빠져 있어 둘 중 하나가 1 이면 센다)에서 자기 공 플레이 EPA 합 − 상대 공 플레이 EPA 합, 경기 수로 나눔.
  기대 대비 패스 비율 = nflverse pass_oe 평균(%p · 상황으로 예상한 것보다 패스를 더 고르는 정도). 누수 차단: 그 주 앞 주만.
전부 예측 확률·★·판단·스프레드 픽 근거가 아니다. 캐시: data/cache/news/(gitignore).
"""
import csv, gzip, io, json, os, sys, urllib.request
from collections import defaultdict
from datetime import datetime, timedelta, timezone
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import nfl_pull as N

NEWS = os.path.join(N.CACHE, "news")
KALSHI = "https://api.elections.kalshi.com/trade-api/v2/markets?series_ticker=KXNFLGAME&status=open&limit=400"
FPI = "https://sports.core.api.espn.com/v2/sports/football/leagues/nfl/seasons/{season}/powerindex/{id}"
NV2KALSHI = {"LA": "LAR", "JAX": "JAC"}     # nflverse 약칭 → Kalshi 티커 약칭(나머지는 같음)
_MEM = {}


def _load(url, path, max_age_h, ua=None):
    """URL → path 캐시 → json. ESPN 은 urllib 기본 UA(N.fetch), Kalshi 는 일반 브라우저 UA."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if ua is None:
        N.fetch(url, path, max_age_h=max_age_h)
    else:
        import time
        if not (os.path.exists(path) and (time.time() - os.path.getmtime(path)) < max_age_h * 3600):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": ua, "Accept": "application/json"}), timeout=40) as r:
                    data = r.read()
                with open(path + ".tmp", "wb") as fh:
                    fh.write(data)
                os.replace(path + ".tmp", path)
            except Exception:
                if not os.path.exists(path):
                    raise
    with io.open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _dt(s):
    try:
        return datetime.strptime((s or "")[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
    except Exception:
        return None


# ── 💱 Kalshi ──
def kalshi_pick(markets, a, h, kickoff_utc=""):
    """시장 목록 → {팀: (매도 bid, 매수 ask, 마지막 체결)}(0~1) — 그 두 팀 경기 중 킥오프에 가장 가까운 것. 없으면 None."""
    ka, kh = NV2KALSHI.get(a, a), NV2KALSHI.get(h, h)
    by = defaultdict(dict)
    for m in markets or []:
        tk = m.get("ticker") or ""; ev = m.get("event_ticker") or tk.rsplit("-", 1)[0]
        by[ev][tk.rsplit("-", 1)[-1]] = m
    ko = _dt(kickoff_utc); best = None
    for ev, d in by.items():
        if set(d) != {ka, kh}:
            continue
        ex = _dt(d[ka].get("expected_expiration_time")) or _dt(d[ka].get("close_time"))
        gap = abs((ex - ko).total_seconds()) if (ex and ko) else 0
        if best is None or gap < best[0]:
            best = (gap, d)
    if not best:
        return None
    def f(m, k):
        try:
            return float(m.get(k))
        except Exception:
            return None
    return {t: (f(best[1][k], "yes_bid_dollars"), f(best[1][k], "yes_ask_dollars"), f(best[1][k], "last_price_dollars")) for t, k in ((a, ka), (h, kh))}


def _c(x):
    return "—" if x is None else f"{x * 100:.0f}¢"


def kalshi_line(a, h, kickoff_utc=""):
    j = _load(KALSHI, os.path.join(NEWS, "kalshi_nfl.json"), 0.2, ua="Mozilla/5.0")
    k = kalshi_pick(j.get("markets"), a, h, kickoff_utc)
    if not k:
        return "- 💱 Kalshi 승패 가격: 해당 경기 시장 없음"
    mid = {t: ((b + s) / 2 if (b is not None and s is not None) else None) for t, (b, s, _) in k.items()}
    norm = ""
    if mid[a] and mid[h]:
        norm = f" · 중간값을 합 100% 로 맞추면 {a} {100 * mid[a] / (mid[a] + mid[h]):.1f}% / {h} {100 * mid[h] / (mid[a] + mid[h]):.1f}%"
    return (f"- 💱 Kalshi 승패 가격(값만 — 예측 확률·★·판단 근거 아님 · 수수료 미반영 · 매수 = 지금 사는 값 = 그대로 본전 확률): "
            f"{a} 매수 {_c(k[a][1])}(매도 {_c(k[a][0])}) / {h} 매수 {_c(k[h][1])}(매도 {_c(k[h][0])}){norm}")


# ── 🧮 ESPN FPI ──
def fpi_parse(j):
    """powerindex json → {이름: 값}(predictives + efficiencies)."""
    out = {}
    for k in ("predictives", "efficiencies"):
        for s in j.get(k) or []:
            if s.get("name") and s.get("value") is not None:
                out[s["name"]] = s["value"]
    return out


def predictor(wd, espn_id):
    """espn_summary 의 Matchup Predictor → (원정 %, 홈 %) 또는 None."""
    p = os.path.join(wd, f"espn_summary_{espn_id}.json")
    if not espn_id or not os.path.exists(p):
        return None
    with io.open(p, encoding="utf-8") as fh:
        pr = (json.load(fh).get("predictor") or {})
    try:
        return float(pr["awayTeam"]["gameProjection"]), float(pr["homeTeam"]["gameProjection"])
    except Exception:
        return None


def fpi_line(a, h, wd, espn_id):
    import team_news as TN
    parts = []
    pr = predictor(wd, espn_id)
    if pr:
        parts.append(f"경기 승률 {a} {pr[0]:.1f}% / {h} {pr[1]:.1f}%")
    T = {}
    for t in (a, h):
        try:
            T[t] = fpi_parse(_load(FPI.format(season=N.SEASON, id=TN.team_id(t)), os.path.join(NEWS, f"fpi_{t}.json"), 6))
        except Exception:
            T[t] = {}
    if T[a].get("fpi") is not None and T[h].get("fpi") is not None:
        r = lambda t, k: (f"{int(T[t][k])}위" if T[t].get(k) else "—")
        parts.append(f"FPI {a} {T[a]['fpi']:+.1f}({r(a, 'fpirank')}) / {h} {T[h]['fpi']:+.1f}({r(h, 'fpirank')}) · 차 {a} {T[a]['fpi'] - T[h]['fpi']:+.1f}(중립 구장 기준 점수 차)")
        parts.append(f"효율 순위 공격 {a} {r(a, 'offefficiencyrank')} / {h} {r(h, 'offefficiencyrank')} · 수비 {a} {r(a, 'defefficiencyrank')} / {h} {r(h, 'defefficiencyrank')} · "
                     f"스페셜팀 {a} {r(a, 'stefficiencyrank')} / {h} {r(h, 'stefficiencyrank')}")
    if not parts:
        return "- 🧮 ESPN 전력 지수 FPI: 값 없음"
    return ("- 🧮 ESPN 전력 지수 FPI(값만 — 예측 확률·★·판단 근거 아님 · ESPN 자체 모델 · 앞으로 값만 쌓는다 — 과거 값은 경기 뒤 고쳐졌을 수 있어 검정에 쓰지 않음): " + " · ".join(parts))


# ── 📐 스페셜팀·패스 성향 ──
def st_pass_rows(season, max_week):
    """pbp → [(team, game_id, 스페셜팀 EPA 순, pass_oe 합, pass_oe 수)] 재료 dict."""
    key = ("stp", season, max_week)
    if key in _MEM:
        return _MEM[key]
    src = os.path.join(N.CACHE, f"play_by_play_{season}.csv.gz")
    G = defaultdict(set); ST = defaultdict(float); PO = defaultdict(lambda: [0.0, 0])
    if os.path.exists(src):
        with gzip.open(src, "rt", encoding="utf-8", newline="") as fh:
            rd = csv.reader(fh); ix = {k: i for i, k in enumerate(next(rd))}
            need = [ix.get(k) for k in ("season_type", "week", "posteam", "defteam", "epa", "special_teams_play", "pass_oe", "game_id", "special")]
            for r in rd:
                st, wk, pt, dt_, epa, sp, poe, gid, sp2 = [(r[i] if i is not None and i < len(r) else "") for i in need]
                if (st or "REG") != "REG" or not pt or not dt_:
                    continue
                try:
                    if max_week is not None and int(wk) >= max_week:
                        continue
                except ValueError:
                    continue
                pt, dt_ = N.ESPN2NV.get(pt, pt), N.ESPN2NV.get(dt_, dt_)
                G[pt].add(gid); G[dt_].add(gid)
                if is_st(sp2, sp) and epa not in ("", "NA"):   # 2026-12-24 수집 세션 제보: special_teams_play 는 필드골에 0 (2026 정규 931개) → special 열도 본다
                    try:
                        e = float(epa); ST[pt] += e; ST[dt_] -= e
                    except ValueError:
                        pass
                if poe not in ("", "NA"):
                    try:
                        PO[pt][0] += float(poe); PO[pt][1] += 1
                    except ValueError:
                        pass
    _MEM[key] = st_pass_table({t: len(g) for t, g in G.items()}, ST, PO)
    return _MEM[key]


def is_st(special, special_teams_play):
    """스페셜팀 플레이 여부 — nflverse special(킥오프·펀트·필드골·추가점) 또는 special_teams_play(필드골이 빠져 있다) 어느 한쪽이 1."""
    return special in ("1", "1.0") or special_teams_play in ("1", "1.0")


def st_pass_table(games, st, po):
    """{team: {'g', 'st'(경기당), 'st_rk', 'poe'(평균 %p), 'poe_rk'}} — 순위는 큰 값이 1위."""
    T = {}
    for t, g in games.items():
        if g:
            n = po.get(t, [0.0, 0])
            T[t] = {"g": g, "st": st.get(t, 0.0) / g, "poe": (n[0] / n[1]) if n[1] else None}
    for k in ("st", "poe"):
        order = sorted((t for t in T if T[t][k] is not None), key=lambda t: -T[t][k])
        for i, t in enumerate(order, 1):
            T[t][k + "_rk"] = i
    return T


def tendency_line(a, h, week):
    T = st_pass_rows(N.SEASON, week)
    if a not in T or h not in T:
        return "- 📐 스페셜팀·패스 성향: 값 없음(올해 플레이 기록 없음)"
    v = lambda t, k, fmt, u="": (format(T[t][k], fmt) + u + f"({T[t][k + '_rk']}위)") if T[t].get(k) is not None else "—"
    return (f"- 📐 스페셜팀·패스 성향(값만 — 예측 확률·★·판단 근거 아님 · 올해 {week}주 전까지 정규시즌 · 순위 = {len(T)}팀 중 큰 값 1위): "
            f"스페셜팀 EPA/경기 {a} {v(a, 'st', '+.2f')} / {h} {v(h, 'st', '+.2f')} — 킥오프·펀트·필드골·추가점에서 경기당 번 기대 점수(자기 공 플레이 − 상대 공 플레이) · "
            f"기대 대비 패스 비율 {a} {v(a, 'poe', '+.1f', '%p')} / {h} {v(h, 'poe', '+.1f', '%p')} — 다운·거리·점수로 예상한 것보다 패스를 더 고르는 정도(높을수록 패스 위주 · 좋고 나쁨이 아니라 성향)")


def digest_lines(a, h, wd, g, week):
    out = []
    for name, fn in (("💱 Kalshi 승패 가격", lambda: kalshi_line(a, h, g.get("kickoff_utc") or "")),
                     ("🧮 ESPN 전력 지수 FPI", lambda: fpi_line(a, h, wd, g.get("espn_id"))),
                     ("📐 스페셜팀·패스 성향", lambda: tendency_line(a, h, week))):
        try:
            out.append(fn())
        except Exception as e:
            out.append(f"- {name}: 계산 실패({type(e).__name__})")
    return out


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--week", type=int, required=True); ap.add_argument("--game", default="")
    args = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    wd = N.week_dir(args.week)
    for g in N.rd(os.path.join(wd, "games.csv")):
        if args.game and args.game != f"{g['away']}@{g['home']}":
            continue
        print(f"## {g['away']}@{g['home']}")
        print("\n".join(digest_lines(g["away"], g["home"], wd, g, args.week)))

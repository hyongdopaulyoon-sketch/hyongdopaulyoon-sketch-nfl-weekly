# -*- coding: utf-8 -*-
"""kalshi_props_lab.py — Kalshi 과거 NFL 선수 프롭 검정(2026-12-24 Paul 「선수프롭은 백테스트한거야?」 → 「폴리마켓으로해봐」 → Kalshi 계획 → 「이대로」 · 사전 등록 23f15f8).

가설: 그 선수가 그 항목 기록을 남긴 직전 12경기에서 12번 모두 넘긴 Kalshi 라인(「N 이상」)은 가격보다 더 자주 맞는다.
가격 = 킥오프 1시간 전까지의 마지막 60분 봉 「예」 매수 호가 종가 · 수수료 뺀 값 = 가격 + 0.07 × 가격 × (1 − 가격) · 결과 = Kalshi 정산값.
통과(셋 다) = 12/12 묶음(선수·항목·경기당 12/12 라인 중 가장 높은 것 하나) 표본 200+ · 적중률 − 수수료 뺀 가격 ≥ +3%p · 날짜 앞뒤 절반 둘 다 양수.
창·문턱·가격 시점은 결과를 보고 바꾸지 않는다. 값만 — 예측 확률·★·판단·스프레드 픽 무변경.

  python scripts/kalshi_props_lab.py            # 캐시(data/cache/kalshi_hist) 있으면 재사용 → data/kalshi_props_lab_2026-12-24.md
"""
import csv, datetime as dt, io, json, os, re, sys, time, urllib.request
from collections import defaultdict
from zoneinfo import ZoneInfo
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import nfl_pull as N
import props_floor as P

B = "https://api.elections.kalshi.com/trade-api/v2"
D = os.path.join(N.CACHE, "kalshi_hist")
ET = ZoneInfo("America/New_York")
MAIN = {"KXNFLPASSATT": "pass_att", "KXNFLPASSCOMP": "pass_cmp", "KXNFLRSHATT": "rush_att", "KXNFLREC": "rec", "KXNFLPASSYDS": "pass_yds"}
REF = {"KXNFLRSHYDS": "rush_yds", "KXNFLRECYDS": "rec_yds"}
SERIES = dict(MAIN, **REF)
MON = {m: i + 1 for i, m in enumerate("JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split())}
ALI = {"LA": ("LA", "LAR"), "JAX": ("JAX", "JAC"), "WAS": ("WAS", "WSH"), "LV": ("LV", "LVR"), "NE": ("NE", "NEP"), "NO": ("NO", "NOS"),
       "SF": ("SF", "SFO"), "TB": ("TB", "TBB"), "GB": ("GB", "GBP"), "KC": ("KC", "KCC")}
KEEP = ("ticker", "event_ticker", "title", "floor_strike", "result", "open_time", "expected_expiration_time", "volume_fp")
FEE = 0.07
N_MIN, EDGE_MIN = 200, 0.03


def _get(u):
    err = None
    for i in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "data-fetch/1.0"}), timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            err = e; time.sleep(2 + 3 * i)
    raise err


def markets(ser):
    pk = os.path.join(D, f"markets_{ser}.json")
    if os.path.exists(pk):
        return json.load(io.open(pk, encoding="utf-8"))
    ms, cur = [], ""
    while True:
        j = _get(f"{B}/markets?series_ticker={ser}&status=settled&limit=1000" + (f"&cursor={cur}" if cur else ""))
        ms += [{k: m.get(k) for k in KEEP} for m in j.get("markets") or []]
        cur = j.get("cursor") or ""
        if not cur or not j.get("markets"):
            break
    os.makedirs(D, exist_ok=True)
    json.dump(ms, io.open(pk + ".tmp", "w", encoding="utf-8"), ensure_ascii=False); os.replace(pk + ".tmp", pk)
    return ms


def games():
    return [r for r in csv.DictReader(io.open(os.path.join(N.CACHE, "games.csv"), encoding="utf-8")) if r["season"] == str(N.SEASON) and r["game_type"] == "REG"]


def event_game(ev, G):
    m = re.match(r"(\d\d)([A-Z]{3})(\d\d)(.+)$", ev.split("-")[1])
    d = dt.date(2000 + int(m.group(1)), MON[m.group(2)], int(m.group(3))).isoformat()
    for r in G:
        if r["gameday"] == d and any(a + h == m.group(4) for a in ALI.get(r["away_team"], (r["away_team"],)) for h in ALI.get(r["home_team"], (r["home_team"],))):
            return r
    return None


def kickoff(r):
    return dt.datetime.fromisoformat(r["gameday"] + "T" + r["gametime"]).replace(tzinfo=ET).astimezone(dt.timezone.utc)


def prices(ev, tickers, ko):
    """{ticker: 예 매수 호가} — 킥오프 1시간 전까지의 마지막 60분 봉 종가. 이벤트별 캐시."""
    pk = os.path.join(D, f"px_{ev}.json")
    if os.path.exists(pk):
        return json.load(io.open(pk, encoding="utf-8"))
    end = ko - dt.timedelta(hours=1); start = end - dt.timedelta(hours=48)
    out = {}
    for i in range(0, len(tickers), 100):
        ch = tickers[i:i + 100]
        j = _get(f"{B}/markets/candlesticks?market_tickers={','.join(ch)}&start_ts={int(start.timestamp())}&end_ts={int(end.timestamp())}&period_interval=60")
        for m in j.get("markets") or []:
            cs = [c for c in m.get("candlesticks") or [] if c.get("end_period_ts", 0) <= int(end.timestamp()) and (c.get("yes_ask") or {}).get("close_dollars") is not None]
            if cs:
                c = max(cs, key=lambda c: c["end_period_ts"])
                out[m["market_ticker"]] = float(c["yes_ask"]["close_dollars"])
        time.sleep(0.08)
    json.dump(out, io.open(pk + ".tmp", "w", encoding="utf-8")); os.replace(pk + ".tmp", pk)
    return out


_IDX = {}


def find_pid(name, team, week):
    """Kalshi 제목 이름 → nflverse 선수 id(올해 기록 행에서 · 그 팀 먼저)."""
    if not _IDX:
        for pid, rows in P.load(N.SEASON).items():
            for x in rows:
                _IDX.setdefault(N._norm_name(x["name"]), set()).add((pid, x["team"]))
    nk = N._norm_name(name)
    c = _IDX.get(nk) or set()
    if not c:
        c = {v for k, vs in _IDX.items() if k.split() and nk.split() and k.split()[-1] == nk.split()[-1] and k[0] == nk[0] for v in vs}
    same = {pid for pid, t in c if t == team}
    ids = same or {pid for pid, _ in c}
    return next(iter(ids)) if len(ids) == 1 else None


def build():
    G = games(); rows = []; stat = defaultdict(int)
    for ser, item in SERIES.items():
        by_ev = defaultdict(list)
        for m in markets(ser):
            by_ev[m["event_ticker"]].append(m)
        for ev, L in sorted(by_ev.items()):
            g = event_game(ev, G)
            if not g:
                stat["경기 못 찾음"] += len(L); continue
            ko = kickoff(g); week = int(g["week"])
            px = prices(ev, [m["ticker"] for m in L], ko)
            for m in L:
                if m.get("result") not in ("yes", "no"):
                    stat["정산값 yes/no 아님"] += 1; continue
                p = px.get(m["ticker"])
                if p is None:
                    stat["가격 봉 없음"] += 1; continue
                if not (0 < p < 1):
                    stat["호가 없음(0 또는 100센트)"] += 1; continue
                t = re.match(r"^(.+?):\s*(\d+)\+", m.get("title") or "")
                if not t:
                    stat["제목 못 읽음"] += 1; continue
                name, line = t.group(1).strip(), int(t.group(2))
                tm = re.match(r"^([A-Z]+?)[A-Z]", m["ticker"].split("-")[2]).group(1) if False else None
                pid = find_pid(name, None, week)
                cnt = None
                if pid:
                    w = P.window(pid, item, N.SEASON, week)
                    if w:
                        col = P.ITEMS[item][1]
                        cnt = sum(1 for x in w if x[col] >= line)
                else:
                    stat["선수 못 찾음"] += 1
                rows.append({"ser": ser, "item": item, "ev": ev, "date": g["gameday"], "week": week, "name": name, "line": line, "p": p,
                             "cost": p + FEE * p * (1 - p), "hit": m["result"] == "yes", "cnt": cnt, "main": ser in MAIN})
    return rows, stat


def summ(rs):
    n = len(rs)
    if not n:
        return None
    h = sum(r["hit"] for r in rs) / n; p = sum(r["p"] for r in rs) / n; c = sum(r["cost"] for r in rs) / n
    return n, h, p, c


def _row(lab, rs):
    s = summ(rs)
    if not s:
        return f"| {lab} | 0 | — | — | — | — |"
    n, h, p, c = s
    return f"| {lab} | {n} | {h:.1%} | {p * 100:.1f} | {(h - p) * 100:+.1f}%p | {(h - c) * 100:+.1f}%p |"


def top12(rs):
    """선수·항목·경기당 12/12 라인 중 가장 높은 것 하나."""
    best = {}
    for r in rs:
        if r["cnt"] == P.WINDOW:
            k = (r["name"], r["item"], r["ev"])
            if k not in best or r["line"] > best[k]["line"]:
                best[k] = r
    return list(best.values())


HD = ["| 묶음 | 표본 | 적중률 | 평균 가격(센트) | 적중률 − 가격 | 적중률 − 수수료 뺀 가격 |", "|---|---|---|---|---|---|"]


def report(rows, stat):
    main = [r for r in rows if r["main"]]; ref = [r for r in rows if not r["main"]]
    t12 = top12(main)
    dates = sorted(r["date"] for r in t12); mid = dates[len(dates) // 2] if dates else ""
    a = [r for r in t12 if r["date"] < mid]; b = [r for r in t12 if r["date"] >= mid]
    s, sa, sb = summ(t12), summ(a), summ(b)
    edge = (s[1] - s[3]) if s else None
    ok = bool(s and s[0] >= N_MIN and edge >= EDGE_MIN and sa and sb and sa[1] - sa[3] > 0 and sb[1] - sb[3] > 0)
    L = ["# Kalshi 과거 NFL 선수 프롭 검정(2026-12-24 · 사전 등록 pending_rules 23f15f8)", "",
         f"- 자료: Kalshi 정산 끝난 시장 {len(rows):,}개(판정 대상 5항목 {len(main):,} · 참고 2항목 {len(ref):,}) · 경기 날짜 {min(r['date'] for r in rows)} ~ {max(r['date'] for r in rows)}",
         "- 가격 = 킥오프 1시간 전까지의 마지막 60분 봉 「예」 매수 호가 · 수수료 뺀 값 = 가격 + 0.07 × 가격 × (1 − 가격) · 결과 = Kalshi 정산값",
         "- 뺀 시장: " + (" · ".join(f"{k} {v:,}" for k, v in sorted(stat.items())) or "없음"),
         "- 한계: 한 선수의 여러 라인·여러 항목은 서로 얽혀 있다(독립 표본 아님) · 기간이 두 달 남짓", "",
         "## ① 12/12 묶음(선수·항목·경기당 12/12 라인 중 가장 높은 것 하나 · 판정 대상 5항목)", ""] + HD
    L.append(_row("전체", t12))
    L.append(_row(f"앞 절반(~{mid} 앞)", a)); L.append(_row(f"뒤 절반({mid}~)", b))
    for it in MAIN.values():
        L.append(_row(P.ITEMS[it][0], [r for r in t12 if r["item"] == it]))
    L += ["", f"**판정: {'통과' if ok else '통과 못 함'}** — 기준 = 표본 {N_MIN}+ · 적중률 − 수수료 뺀 가격 ≥ +{EDGE_MIN * 100:.0f}%p · 앞뒤 절반 둘 다 양수"
          + (f" · 실제 = 표본 {s[0]} · {edge * 100:+.1f}%p · 앞 {(sa[1] - sa[3]) * 100:+.1f}%p / 뒤 {(sb[1] - sb[3]) * 100:+.1f}%p" if s and sa and sb else ""), "",
          "## ② 직전 12경기에서 넘긴 횟수별(전 라인 · 판정 대상 5항목)", ""] + HD
    for lab, f in (("12/12", lambda c: c == 12), ("11/12", lambda c: c == 11), ("10/12", lambda c: c == 10), ("7~9/12", lambda c: c is not None and 7 <= c <= 9),
                   ("4~6/12", lambda c: c is not None and 4 <= c <= 6), ("0~3/12", lambda c: c is not None and c <= 3), ("12경기 기록 없음", lambda c: c is None)):
        L.append(_row(lab, [r for r in main if f(r["cnt"])]))
    L += ["", "## ③ 가격 구간별(전 라인 · 판정 대상 5항목)", ""] + HD
    for lab, lo, hi in (("96센트 이상", 0.96, 1.0), ("90~95센트", 0.90, 0.96), ("80~89센트", 0.80, 0.90), ("60~79센트", 0.60, 0.80), ("40~59센트", 0.40, 0.60), ("40센트 미만", 0.0, 0.40)):
        L.append(_row(lab, [r for r in main if lo <= r["p"] < hi]))
    L += ["", "## 참고: 러싱 야드·리시빙 야드(판정 대상 아님)", ""] + HD
    rt = top12(ref)
    L.append(_row("12/12 묶음(가장 높은 라인 하나)", rt))
    for lab, f in (("12/12 전 라인", lambda c: c == 12), ("11/12", lambda c: c == 11), ("10/12", lambda c: c == 10)):
        L.append(_row(lab, [r for r in ref if f(r["cnt"])]))
    L.append("")
    return "\n".join(L), ok


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    rows, stat = build()
    md, ok = report(rows, stat)
    out = os.path.join(os.path.dirname(HERE), "data", "kalshi_props_lab_2026-12-24.md")
    with io.open(out + ".tmp", "w", encoding="utf-8", newline="") as fh:
        fh.write(md)
    os.replace(out + ".tmp", out)
    print(md)

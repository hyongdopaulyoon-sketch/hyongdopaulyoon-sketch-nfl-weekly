# -*- coding: utf-8 -*-
"""team_news.py — 📰 팀 소식 · 공식 선수 이동(값만 · 2026-12-24 Paul 「수집범위 넓혀보자」 → 수집 세션 후보 1·2번 → 「ㄱㄱ」).

① ESPN 팀 뉴스(site.api.espn.com/.../nfl/news?team=<id>): 최근 DAYS 일 제목 + 발표 시각(PT). 프리뷰·경기 요약·영상·베팅·판타지·리그 전체 글은 뺀다.
② ESPN 공식 선수 이동(.../nfl/transactions · 리그 전체 한 번 호출): 그 팀 최근 TX_DAYS 일 — 날짜만(시각은 08:00Z 고정이라 발표 시각이 아니다).
키워드 꼬리(⚠️ · 값만): 부상자 명단/시즌 아웃 · QB 선발 변경 · 영입/방출 · 감독 · 징계.
예측 확률·★·판단·스프레드 픽 근거가 아니다. 캐시: data/cache/news/news_<TEAM>.json · transactions.json(gitignore · 12분 지나면 새로 받음 — 판마다 새 값).
누수 차단: 킥오프 뒤 글은 싣지 않는다(지난 주차를 다시 렌더해도 킥오프 전 것만).
"""
import io, json, os, re, sys
from datetime import datetime, timedelta, timezone
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import nfl_pull as N

BASE = "https://site.api.espn.com/apis/site/v2/sports/football/nfl"
DAYS, TX_DAYS = 5, 10
N_NEWS, N_TX = 4, 4
TX_MAX = 240                      # 이동 설명 한 건 최대 글자
MAX_TEAM_TAGS = 2                 # 팀 태그가 이보다 많으면 리그 전체 글 → 제외
KEEP_TYPES = {"HeadlineNews", "Story"}
SKIP_RX = re.compile(r"best bets|\bodds\b|betting|\bprops?\b|fantasy|power rankings|draft order|mock draft|highlights|uniforms|arrivals|trolls|picks, predictions|podcast", re.I)
KEYWORDS = [("부상자 명단/시즌 아웃", re.compile(r"injured reserve|\bon IR\b|\bto IR\b|season[- ]ending|season (is )?over|out for (the )?(rest of the )?season|torn (ACL|Achilles)|undergo(es)? surgery", re.I)),
            ("QB 선발 변경", re.compile(r"to start .{0,40}\b(at )?QB\b|\bQB\b.{0,40}\b(to start|named starter|benched)|start(s|ing)? at quarterback|named (the )?starting quarterback|\bbench(es|ed|ing)?\b.{0,30}\b(QB|quarterback)", re.I)),
            ("영입/방출", re.compile(r"\bsign(s|ed|ing)?\b|\bclaim(s|ed)?\b|\bwaive[sd]?\b|\breleas(e|es|ed)\b|\btrade[sd]?\b|\bacquire[sd]?\b", re.I)),
            ("감독", re.compile(r"\b(fire[sd]?|firing|dismiss(es|ed)?|part(s|ed)? ways with)\b.{0,40}\b(coach|coordinator)|\b(coach|coordinator)\b.{0,40}\b(fired|dismissed|out)\b|interim (head )?coach", re.I)),
            ("징계", re.compile(r"\bsuspend(s|ed)?\b|\bsuspension\b", re.I))]
_IDS = None
_TX = {}
NEWS = os.path.join(N.CACHE, "news")


def _json(url, path, max_age_h=0.2):
    N.fetch(url, path, max_age_h=max_age_h)
    with io.open(path, encoding="utf-8") as fh:
        return json.load(fh)


def team_id(ab):
    """nflverse 약칭 → ESPN 팀 번호(data/cache/espn_team_ids.json · 없으면 한 번 만든다)."""
    global _IDS
    if _IDS is None:
        j = _json(BASE + "/teams?limit=40", os.path.join(N.CACHE, "espn_teams.json"), max_age_h=24 * 30)
        _IDS = {N.ESPN2NV.get(t["team"]["abbreviation"], t["team"]["abbreviation"]): str(t["team"]["id"]) for t in j["sports"][0]["leagues"][0]["teams"]}
    return _IDS.get(ab)


def _dt(s):
    try:
        return datetime.strptime((s or "")[:16], "%Y-%m-%dT%H:%M").replace(tzinfo=timezone.utc)
    except Exception:
        return None


def _pt(d):
    """UTC → PT(12월·1월 = PST −8 · 3월 둘째 일~11월 첫 일 = PDT −7 — nfl_pull 과 같은 단순 규칙)."""
    y = d.year
    mar = datetime(y, 3, 8, 10, tzinfo=timezone.utc); mar += timedelta(days=(6 - mar.weekday()) % 7)
    nov = datetime(y, 11, 1, 9, tzinfo=timezone.utc); nov += timedelta(days=(6 - nov.weekday()) % 7)
    return d - timedelta(hours=7 if mar <= d < nov else 8)


def pick_news(articles, upper, days=DAYS, n=N_NEWS):
    """기사 목록 → [(발표 UTC, 제목)] 최신순 n개. upper(UTC) 뒤 글·프리뷰·베팅·리그 전체 글 제외 · 속보(HeadlineNews) 먼저."""
    lower = upper - timedelta(days=days)
    out = []
    for a in articles or []:
        d = _dt(a.get("published")); hl = (a.get("headline") or "").strip()
        if not d or not hl or not (lower <= d <= upper) or a.get("type") not in KEEP_TYPES or SKIP_RX.search(hl):
            continue
        if sum(1 for c in (a.get("categories") or []) if c.get("type") == "team") > MAX_TEAM_TAGS:
            continue
        out.append((0 if a.get("type") == "HeadlineNews" else 1, d, hl))
    out.sort(key=lambda x: (x[0], -x[1].timestamp()))
    seen, res = set(), []
    for _, d, hl in out:
        if hl in seen:
            continue
        seen.add(hl); res.append((d, hl))
        if len(res) >= n:
            break
    return sorted(res, key=lambda x: -x[0].timestamp())


def pick_tx(rows, team, upper, days=TX_DAYS, n=N_TX):
    """이동 목록 → [(YYYY-MM-DD, 설명)] 최신순 n개(같은 설명 중복 제거)."""
    lo, hi = (upper - timedelta(days=days)).strftime("%Y-%m-%d"), upper.strftime("%Y-%m-%d")
    out, seen = [], set()
    for x in sorted(rows or [], key=lambda x: x.get("date") or "", reverse=True):
        ab = ((x.get("team") or {}).get("abbreviation")) or ""
        day = (x.get("date") or "")[:10]; s = " ".join((x.get("description") or "").split())
        if N.ESPN2NV.get(ab, ab) != team or not (lo <= day <= hi) or not s or s in seen:
            continue
        seen.add(s); out.append((day, s if len(s) <= TX_MAX else s[:TX_MAX].rstrip() + "…"))
        if len(out) >= n:
            break
    return out


def flags(text):
    return [k for k, rx in KEYWORDS if rx.search(text or "")]


def _upper(kickoff_utc, now=None):
    now = now or datetime.now(timezone.utc)
    ko = _dt(kickoff_utc)
    return min(now, ko) if ko else now


def team_lines(team, wd, upper):
    """(하위 줄 목록, 키워드 목록) — 키워드는 뉴스 제목에서만(공식 이동의 부상자 명단 등록은 매주 거의 모든 팀에 있어 표시가 뜻을 잃는다)."""
    L, fl = [], set()
    os.makedirs(NEWS, exist_ok=True)
    try:
        tid = team_id(team)
        arts = _json(f"{BASE}/news?team={tid}&limit=20", os.path.join(NEWS, f"news_{team}.json")).get("articles", []) if tid else []
        it = pick_news(arts, upper)
        if it:
            L.append(f"    ↳ {team} 뉴스: " + " | ".join(f"{_pt(d).strftime('%m-%d %H:%M')} {hl}" for d, hl in it))
            for _, hl in it:
                fl.update(flags(hl))
        else:
            L.append(f"    ↳ {team} 뉴스: 최근 {DAYS}일 해당 없음")
    except Exception as e:
        L.append(f"    ↳ {team} 뉴스: 수집 실패({type(e).__name__})")
    try:
        if wd not in _TX:
            _TX[wd] = _json(f"{BASE}/transactions?limit=300", os.path.join(NEWS, "transactions.json")).get("transactions", [])
        tx = pick_tx(_TX[wd], team, upper)
        if tx:
            L.append(f"    ↳ {team} 공식 이동: " + " | ".join(f"{d[5:]} {s}" for d, s in tx))
        else:
            L.append(f"    ↳ {team} 공식 이동: 최근 {TX_DAYS}일 해당 없음")
    except Exception as e:
        L.append(f"    ↳ {team} 공식 이동: 수집 실패({type(e).__name__})")
    return L, sorted(fl)


HEAD = (f"- 📰 팀 소식 · 공식 선수 이동(ESPN · 뉴스 = 최근 {DAYS}일 제목과 발표 시각 PT · 공식 이동 = 최근 {TX_DAYS}일 날짜만 · 킥오프 전 것만 · 값만 — 예측 확률·★·판단·스프레드 픽 근거 아님 · "
        "발행문은 「부상·QB」 뒤에 다이제스트 부상 줄에 없는 내용만 한 문장으로 옮긴다)")


def digest_lines(a, h, wd, kickoff_utc="", now=None):
    up = _upper(kickoff_utc, now)
    sub, fl = [], []
    for t in (a, h):
        l, f = team_lines(t, wd, up)
        sub += l; fl += [f"{t} {x}" for x in f]
    return [HEAD + (" ⚠️ 키워드: " + ", ".join(fl) if fl else "") + ":"] + sub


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
        print("\n".join(digest_lines(g["away"], g["home"], wd, g.get("kickoff_utc") or "")))

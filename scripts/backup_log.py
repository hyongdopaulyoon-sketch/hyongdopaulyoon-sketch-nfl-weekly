# -*- coding: utf-8 -*-
"""backup_log.py — 🧾 백업·대체 선수 기록(2026-12-24 Paul 「백업 쿼터백이 뛸 때 성적이 필요 · 대학 성적이라도 · 다른 선수들도 그렇게 비교」 → 계획 → 「이대로 진행해」).

값만 — 예측 확률·★·판단·스프레드 픽 근거가 아니다.
  ① 백업 QB(부상·QB 줄에 qb_flag 가 있거나 올해 드롭백이 얇은 예상 선발): 그가 「주로 던진 경기」(팀 드롭백의 절반 이상 · 2017~ 정규시즌) 요약 + 최근 경기 목록 + 팀의 올해 QB별 성적 + 대학 성적.
  ② 대체 러닝백·리시버(최신 뎁스차트 RB 1~2 · WR 1~3 · TE 1 중 결장이 아니고 올해 캐리·타깃이 얇은 선수): NFL 통산 + 역할이 컸던 경기 + 대학 성적.
자료: nflverse pbp(선수-경기 합계를 data/cache/hist/player_games_<시즌>.csv 로 캐시 — 끝난 시즌은 한 번만) · nflverse games.csv(점수·스프레드) · ESPN 대학 기록(data/cache/college/<espn_id>.json).
누수 차단: 진행 중 시즌은 그 주(AS_OF) 앞 주만 — nfl_pull 이 __main__ 으로 돌 때 N.AS_OF_WEEK 는 다른 모듈 사본이라 주차를 인자로 받는다.
"""
import csv, gzip, io, json, os, sys, time
from collections import defaultdict
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import nfl_pull as N

HIST = os.path.join(N.CACHE, "hist")
COLLEGE = os.path.join(N.CACHE, "college")
FIRST = 2017
MAJOR = 0.5            # 「주로 던진 경기」 = 팀 드롭백의 절반 이상
RECENT_N = 6           # 최근 경기 목록 길이
RB_ROLE, WR_ROLE = 10, 5   # 「역할이 컸던 경기」 = 캐리 10+ / 타깃 5+
COLLEGE_MAX = {"qb": 600, "rush": 150, "rec": 100}   # NFL 통산 표본이 이보다 적을 때만 대학 성적을 붙인다
HDR = ["season", "week", "game_id", "kind", "pid", "name", "team", "opp", "n", "cmp", "att", "yds", "td", "int", "sack", "epa", "team_n"]
COLLEGE_URL = "https://site.web.api.espn.com/apis/common/v3/sports/football/college-football/athletes/{id}/stats"
_MEM = {}
AS_OF = None   # digest_lines(week=) 가 설정 — 진행 중 시즌에서 이 주 이상 플레이는 안 쓴다


def _f(x):
    try:
        return float(x)
    except Exception:
        return None


def scan(season, max_week=None):
    """pbp → 선수-경기 행(kind = qb/rush/rec · n = 드롭백/캐리/타깃 · team_n = 그 경기 팀 전체 드롭백/캐리/타깃)."""
    src = os.path.join(HIST, f"play_by_play_{season}.csv.gz")
    if not os.path.exists(src):
        src = os.path.join(N.CACHE, f"play_by_play_{season}.csv.gz")
    if not os.path.exists(src):
        return []
    P = {}; TN = defaultdict(float)
    with gzip.open(src, "rt", encoding="utf-8", newline="") as fh:
        rd = csv.reader(fh); head = next(rd); ix = {k: i for i, k in enumerate(head)}

        def col(r, k):
            i = ix.get(k)
            return r[i] if i is not None and i < len(r) else ""
        for r in rd:
            if (col(r, "season_type") or "REG") != "REG" or not col(r, "posteam") or not col(r, "defteam") or col(r, "play_type") not in ("pass", "run"):
                continue
            wk = int(col(r, "week"))
            if max_week is not None and wk >= max_week:
                continue
            e = _f(col(r, "epa"))
            if e is None:
                continue
            gid, t, o = col(r, "game_id"), N.ESPN2NV.get(col(r, "posteam"), col(r, "posteam")), N.ESPN2NV.get(col(r, "defteam"), col(r, "defteam"))
            db = _f(col(r, "qb_dropback")) == 1
            yd = _f(col(r, "yards_gained")) or 0

            def row(kind, pid, name):
                k = (kind, pid, gid)
                if k not in P:
                    P[k] = {"season": season, "week": wk, "game_id": gid, "kind": kind, "pid": pid, "name": name, "team": t, "opp": o,
                            "n": 0.0, "cmp": 0.0, "att": 0.0, "yds": 0.0, "td": 0.0, "int": 0.0, "sack": 0.0, "epa": 0.0}
                return P[k]
            if db and col(r, "passer_player_id") and _f(col(r, "pass_attempt")) == 1:
                q = row("qb", col(r, "passer_player_id"), col(r, "passer_player_name")); q["n"] += 1; q["epa"] += e; TN[("qb", gid, t)] += 1
                if _f(col(r, "sack")) != 1:
                    q["att"] += 1; q["cmp"] += _f(col(r, "complete_pass")) == 1; q["yds"] += yd
                    q["td"] += _f(col(r, "pass_touchdown")) == 1; q["int"] += _f(col(r, "interception")) == 1
                else:
                    q["sack"] += 1
            if db and col(r, "receiver_player_id"):
                w = row("rec", col(r, "receiver_player_id"), col(r, "receiver_player_name")); w["n"] += 1; w["epa"] += e; TN[("rec", gid, t)] += 1
                w["cmp"] += _f(col(r, "complete_pass")) == 1; w["yds"] += yd; w["td"] += _f(col(r, "pass_touchdown")) == 1
            if (not db) and col(r, "rusher_player_id"):
                u = row("rush", col(r, "rusher_player_id"), col(r, "rusher_player_name")); u["n"] += 1; u["epa"] += e; TN[("rush", gid, t)] += 1
                u["yds"] += yd; u["td"] += _f(col(r, "rush_touchdown")) == 1
    out = []
    for (kind, pid, gid), x in P.items():
        x["team_n"] = TN[(kind, gid, x["team"])]
        out.append(x)
    return out


def _num(r):
    for k in ("season", "week"):
        r[k] = int(float(r[k]))
    for k in ("n", "cmp", "att", "yds", "td", "int", "sack", "epa", "team_n"):
        r[k] = float(r[k] or 0)
    return r


def season_rows(season):
    """끝난 시즌 = csv 캐시(한 번만 만든다) · 진행 중 시즌 = 매번 계산(AS-OF 컷)."""
    key = (season, AS_OF if season == N.SEASON else None)
    if key in _MEM:
        return _MEM[key]
    if season == N.SEASON:
        rows = scan(season, max_week=AS_OF)
    else:
        pk = os.path.join(HIST, f"player_games_{season}.csv")
        if not os.path.exists(pk):
            rows = scan(season)
            if rows:
                with io.open(pk + ".tmp", "w", encoding="utf-8", newline="") as fh:
                    w = csv.DictWriter(fh, fieldnames=HDR); w.writeheader()
                    for r in rows:
                        w.writerow({k: (round(r[k], 3) if isinstance(r[k], float) else r[k]) for k in HDR})
                os.replace(pk + ".tmp", pk)
        else:
            with io.open(pk, encoding="utf-8", newline="") as fh:
                rows = [_num(r) for r in csv.DictReader(fh)]
    _MEM[key] = rows
    return rows


def career(pid, kind):
    key = ("idx", AS_OF)
    if key not in _MEM:
        idx = defaultdict(list)
        for y in range(FIRST, N.SEASON + 1):
            for r in season_rows(y):
                idx[(r["pid"], r["kind"])].append(r)
        _MEM[key] = idx
    return sorted(_MEM[key].get((pid, kind), []), key=lambda r: (r["season"], r["week"]))


def games_index():
    if "games" not in _MEM:
        _MEM["games"] = {r["game_id"]: r for r in N.rd(os.path.join(N.CACHE, "games.csv"))}
    return _MEM["games"]


def team_result(gid, team, G=None):
    """(홈 여부, 팀 득점, 상대 득점, 팀 스프레드(음수 = 페이버릿) 또는 None, 커버 'W'/'L'/'P'/None)."""
    g = (G or games_index()).get(gid)
    if not g or g.get("home_score") in ("", None) or g.get("away_score") in ("", None):
        return None
    home = N.ESPN2NV.get(g["home_team"], g["home_team"]) == team
    pf, pa = (float(g["home_score"]), float(g["away_score"])) if home else (float(g["away_score"]), float(g["home_score"]))
    sl = _f(g.get("spread_line"))   # nflverse: 양수 = 홈 페이버릿
    sp = None if sl is None else (-sl if home else sl)
    cov = None
    if sp is not None:
        d = pf - pa + sp
        cov = "W" if d > 0 else "L" if d < 0 else "P"
    return home, int(pf), int(pa), sp, cov


def major_games(rows):
    return [r for r in rows if r["team_n"] > 0 and r["n"] >= MAJOR * r["team_n"]]


def qb_summary(rows, G=None):
    """주로 던진 경기 묶음 → 요약 dict(경기 수 0 이면 None)."""
    if not rows:
        return None
    w = l = t = cw = cl = cp = 0; pts = []
    for r in rows:
        tr = team_result(r["game_id"], r["team"], G)
        if not tr:
            continue
        _, pf, pa, sp, cov = tr
        w += pf > pa; l += pf < pa; t += pf == pa; pts.append(pf)
        cw += cov == "W"; cl += cov == "L"; cp += cov == "P"
    n = sum(r["n"] for r in rows) or 1; att = sum(r["att"] for r in rows) or 1
    return {"g": len(rows), "w": w, "l": l, "t": t, "pts": (sum(pts) / len(pts)) if pts else None, "ats": (cw, cl, cp), "db": int(n),
            "cmp": 100 * sum(r["cmp"] for r in rows) / att, "ypa": sum(r["yds"] for r in rows) / att, "td": int(sum(r["td"] for r in rows)),
            "int": int(sum(r["int"] for r in rows)), "sack": int(sum(r["sack"] for r in rows)), "sack_pct": 100 * sum(r["sack"] for r in rows) / n,
            "epa": sum(r["epa"] for r in rows) / n}


def _wl(s):
    return f"{s['w']}승 {s['l']}패" + (f" {s['t']}무" if s["t"] else "")


def _game_txt(r, G=None, kind="qb"):
    tr = team_result(r["game_id"], r["team"], G)
    head = f"{r['season']} {r['week']}주 "
    if tr:
        home, pf, pa, sp, cov = tr
        head += f"{'vs' if home else '@'}{r['opp']} {pf}-{pa} {'승' if pf > pa else '패' if pf < pa else '무'}"
    else:
        head += f"{r['opp']}전"
    if kind == "qb":
        body = f"{int(r['cmp'])}/{int(r['att'])} {int(r['yds'])}야드 TD {int(r['td'])}·INT {int(r['int'])}·색 {int(r['sack'])} · 드롭백당 EPA {r['epa'] / (r['n'] or 1):+.2f}"
    elif kind == "rush":
        body = f"캐리 {int(r['n'])} · {int(r['yds'])}야드 · TD {int(r['td'])}"
    else:
        body = f"타깃 {int(r['n'])} · 캐치 {int(r['cmp'])} · {int(r['yds'])}야드 · TD {int(r['td'])}"
    tail = ""
    if tr and tr[3] is not None:
        tail = f" · 팀 스프레드 {tr[3]:+g} {'넘김' if tr[4] == 'W' else '못 넘김' if tr[4] == 'L' else '푸시'}"
    return f"{head} — {body}{tail}"


# ── 선수 찾기(최신 뎁스차트) ──
def depth_latest():
    if "depth" in _MEM:
        return _MEM["depth"]
    rows = [r for r in N.rd(os.path.join(N.CACHE, f"depth_charts_{N.SEASON}.csv")) if r.get("pos_abb") in ("QB", "RB", "WR", "TE")]
    mx = {}
    for r in rows:
        mx[r["team"]] = max(mx.get(r["team"], ""), r["dt"])
    out = defaultdict(list)
    for r in rows:
        t = N.ESPN2NV.get(r["team"], r["team"])
        if r["dt"] == mx[r["team"]]:
            out[t].append(r)
    for t in out:
        out[t].sort(key=lambda r: (r["pos_abb"], int(N.fnum(r.get("pos_rank")) or 99)))
    _MEM["depth"] = out
    return out


def find_player(team, name, pos="QB"):
    """뎁스차트 이름 대조 → (gsis_id, espn_id, 전체 이름) — 없으면 (None, None, name)."""
    for r in depth_latest().get(team, []):
        if r["pos_abb"] == pos and (r["player_name"] == name or N._same_person(name, r["player_name"]) or N._same_person(r["player_name"], name)):
            return r.get("gsis_id") or None, r.get("espn_id") or None, r["player_name"]
    return None, None, name


def _names_in(txt):
    return [(x.split("(")[0].strip(), (x.split("(", 1)[1] if "(" in x else "")) for x in str(txt or "").split(" · ") if x.strip()]


def is_out(full, inj_row):
    for key in ("out", "espn_only_out", "doubtful"):
        for nm, _ in _names_in(inj_row.get(key)):
            if nm and (nm == full or N._same_person(nm, full)):
                return True
    return False


def out_at(pos, inj_row):
    """부상 줄 Out 목록에서 그 포지션 선수 이름들."""
    return [nm for nm, rest in _names_in(inj_row.get("out")) if rest.split("·")[0].strip().rstrip(")") == pos]


# ── 대학 성적(ESPN) ──
def college(espn_id, cat):
    """cat = passing/rushing/receiving → [(연도, 학교, {라벨: 값})] 최근 순. 실패·없음이면 []."""
    if not espn_id:
        return []
    os.makedirs(COLLEGE, exist_ok=True)
    path = os.path.join(COLLEGE, f"{espn_id}.json")
    try:
        if not os.path.exists(path):
            time.sleep(0.3)
        N.fetch(COLLEGE_URL.format(id=espn_id), path, max_age_h=24 * 365)
        j = json.load(io.open(path, encoding="utf-8"))
    except Exception:
        return []
    return college_parse(j, cat)


def college_parse(j, cat):
    teams = {}
    tj = j.get("teams")
    for t in (tj.values() if isinstance(tj, dict) else (tj or [])):
        if isinstance(t, dict):
            teams[str(t.get("id"))] = t.get("abbreviation") or t.get("displayName") or ""
    out = []
    for c in j.get("categories") or []:
        if c.get("name") != cat:
            continue
        labels = c.get("labels") or []
        for s in c.get("statistics") or []:
            out.append((int((s.get("season") or {}).get("year") or 0), teams.get(str(s.get("teamId")), ""), dict(zip(labels, s.get("stats") or []))))
    return sorted(out, key=lambda x: -x[0])


def _ci(v):
    return int(float(str(v).replace(",", "") or 0)) if str(v).replace(",", "").replace(".", "").isdigit() else 0


def college_txt(espn_id, kind):
    cat = {"qb": "passing", "rush": "rushing", "rec": "receiving"}[kind]
    rows = college(espn_id, cat)
    vol = {"qb": ("ATT", 50), "rush": ("CAR", 30), "rec": ("REC", 10)}[kind]
    rows = [r for r in rows if _ci(r[2].get(vol[0])) >= vol[1]][:2]
    if not rows:
        return ""
    parts = []
    for y, sch, s in rows:
        if kind == "qb":
            parts.append(f"{y} {sch} {s.get('CMP')}/{s.get('ATT')}({s.get('CMP%')}%) {s.get('YDS')}야드 · 시도당 {s.get('AVG')} · TD {s.get('TD')}·INT {s.get('INT')}·색 {s.get('SACK')}")
        elif kind == "rush":
            parts.append(f"{y} {sch} 캐리 {s.get('CAR')} · {s.get('YDS')}야드 · 캐리당 {s.get('AVG')} · TD {s.get('TD')}")
        else:
            parts.append(f"{y} {sch} 캐치 {s.get('REC')} · {s.get('YDS')}야드 · 캐치당 {s.get('AVG')} · TD {s.get('TD')}")
    return "대학(ESPN): " + " / ".join(parts)


# ── 줄 만들기 ──
def team_qb_split(team, G=None):
    """올해 그 팀에서 주로 던진 QB별 팀 성적 문구."""
    by = defaultdict(list)
    for r in season_rows(N.SEASON):
        if r["kind"] == "qb" and r["team"] == team and r["team_n"] > 0 and r["n"] >= MAJOR * r["team_n"]:
            by[(r["pid"], r["name"])].append(r)
    parts = []
    for (pid, nm), rows in sorted(by.items(), key=lambda kv: min(r["week"] for r in kv[1])):
        s = qb_summary(rows, G)
        if s:
            parts.append(f"{nm} {s['g']}경기 {_wl(s)} · 평균 {s['pts']:.1f}점 · 드롭백당 EPA {s['epa']:+.2f} · 색 {s['sack_pct']:.1f}%")
    return " / ".join(parts)


def qb_lines(team, inj_row, G=None):
    exp = inj_row.get("expected_qb") or ""
    if not exp:
        return []
    pid, eid, full = find_player(team, exp, "QB")
    if not pid:
        return []
    rows = career(pid, "qb")
    cur_db = sum(r["n"] for r in rows if r["season"] == N.SEASON)
    if not (inj_row.get("qb_flag") or cur_db < N.THIN_QB_DB):
        return []
    mj = major_games(rows); s = qb_summary(mj, G)
    tot = int(sum(r["n"] for r in rows))
    L = []
    if s:
        ats = s["ats"]
        L.append(f"    ↳ {team} QB {full}(예상 선발 · 올해 드롭백 {int(cur_db)} · {FIRST}~ 통산 {tot}): 주로 던진 {s['g']}경기 팀 {_wl(s)} · 평균 {s['pts']:.1f}점 · 스프레드 {ats[0]}-{ats[1]}" + (f"-{ats[2]}" if ats[2] else "")
                 + f" · 완성 {s['cmp']:.0f}% · 시도당 {s['ypa']:.1f}야드 · TD {s['td']}·INT {s['int']} · 색 {s['sack']}번({s['sack_pct']:.1f}%) · 드롭백당 EPA {s['epa']:+.2f}")
        L.append("    ↳ 최근 주로 던진 경기: " + " | ".join(_game_txt(r, G) for r in mj[-RECENT_N:][::-1]))
    else:
        L.append(f"    ↳ {team} QB {full}(예상 선발 · 올해 드롭백 {int(cur_db)} · {FIRST}~ 통산 {tot}): NFL 에서 주로 던진 경기 없음")
    sp = team_qb_split(team, G)
    if sp:
        L.append(f"    ↳ {team} 올해 QB별 팀 성적(주로 던진 경기): {sp}")
    if tot < COLLEGE_MAX["qb"]:
        c = college_txt(eid, "qb")
        if c:
            L.append(f"    ↳ {full} {c}")
    return L


def skill_lines(team, inj_row, G=None, limit=3):
    L = []
    want = {"RB": 2, "WR": 3, "TE": 1}; seen = defaultdict(int)
    for r in depth_latest().get(team, []):
        pos = r["pos_abb"]
        if pos not in want or seen[pos] >= want[pos] or is_out(r["player_name"], inj_row):
            continue
        seen[pos] += 1
        kind = "rush" if pos == "RB" else "rec"
        pid = r.get("gsis_id")
        if not pid:
            continue
        rows = career(pid, kind)
        cur = sum(x["n"] for x in rows if x["season"] == N.SEASON)
        thin = N.THIN_RB_CAR if kind == "rush" else N.THIN_WR_TGT
        if cur >= thin:
            continue
        unit = "캐리" if kind == "rush" else "타깃"
        tot = sum(x["n"] for x in rows) or 0; yds = sum(x["yds"] for x in rows)
        role = [x for x in rows if x["n"] >= (RB_ROLE if kind == "rush" else WR_ROLE)]
        outs = out_at(pos, inj_row)
        if not outs and seen[pos] != 1:
            continue   # 「대체」 = 같은 자리에 결장이 있거나 뎁스 1번인데 기록이 얇은 선수만(평소 2·3번은 뺀다)
        txt = (f"    ↳ {team} {pos} {r['player_name']}(뎁스 {seen[pos]}번 · 올해 {unit} {int(cur)}" + (f" · 같은 자리 결장: {', '.join(outs)}" if outs else "") + f"): {FIRST}~ 통산 {unit} {int(tot)}"
               + (f" · {unit}당 {yds / tot:.1f}야드" if tot else "") + f" · {unit} {RB_ROLE if kind == 'rush' else WR_ROLE}+ 경기 {len(role)}"
               + (f"(평균 {sum(x['yds'] for x in role) / len(role):.0f}야드)" if role else ""))
        if role:
            txt += " · 최근: " + " | ".join(_game_txt(x, G, kind) for x in role[-2:][::-1])
        if tot < COLLEGE_MAX[kind]:
            c = college_txt(r.get("espn_id"), kind)
            if c:
                txt += " · " + c
        L.append(txt)
        if len(L) >= limit:
            break
    return L


HEAD = ("- 🧾 백업·대체 선수 기록(값만 — 예측 확률·★·판단·스프레드 픽 근거 아님 · NFL 기록 = 2017~ 정규시즌 · 「주로 던진 경기」 = 팀 드롭백의 절반 이상 · "
        "대체 선수 = 뎁스차트 RB 1~2·WR 1~3·TE 1 중 올해 캐리 40·타깃 30 미만이면서 같은 자리에 결장이 있거나 뎁스 1번 · 대학 = ESPN · 표본 작음 — 발행문은 「부상·QB」 뒤에 한두 문장으로 옮기고 「그래서 이긴다/진다」로 잇지 않는다)")


def digest_lines(a, h, ia, ih, week=None, G=None):
    global AS_OF
    AS_OF = week
    sub = []
    for t, x in ((a, ia or {}), (h, ih or {})):
        for fn in (qb_lines, skill_lines):
            try:
                sub += fn(t, x, G)
            except Exception as e:
                sub.append(f"    ↳ {t} {'QB' if fn is qb_lines else '대체 선수'}: 계산 실패({type(e).__name__})")
    if not sub:
        return ["- 🧾 백업·대체 선수 기록: 해당 없음(백업 QB 선발·기록 얇은 대체 러닝백·리시버 없음)"]
    return [HEAD + ":"] + sub


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("--week", type=int, required=True); ap.add_argument("--game", default="")
    args = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    wd = N.week_dir(args.week)
    inj = {r["team"]: r for r in N.rd(os.path.join(wd, "injuries.csv"))}
    for g in N.rd(os.path.join(wd, "games.csv")):
        if args.game and args.game != f"{g['away']}@{g['home']}":
            continue
        print(f"## {g['away']}@{g['home']}")
        print("\n".join(digest_lines(g["away"], g["home"], inj.get(g["away"]), inj.get(g["home"]), week=args.week)))

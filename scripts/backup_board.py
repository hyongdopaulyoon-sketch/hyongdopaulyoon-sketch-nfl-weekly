# -*- coding: utf-8 -*-
"""backup_board.py — 보드 펼침 줄 「백업·대체 선수 기록」 표(2026-12-24 Paul 「보드에도 넣어줘」 · 수정 세션 경유 · 8a3e2cb backup_log.py).

원천 = 그 경기 킥오프 전 마지막 다이제스트 판의 「- 🧾 백업·대체 선수 기록」 줄과 「    ↳」 하위 줄(다이제스트와 같은 값 · 판 시각 고정).
보드는 다시 계산하지 않는다(네트워크·뎁스차트 변동 없음 — 발행 세션이 본 값 그대로). 못 읽는 ↳ 줄은 표 아래 글로 남긴다(지우지 않음).
값만 — 예측 확률·★·판단·스프레드 픽 근거가 아니다. 표 칸 배경 색 없음 · 강조 없음(예측 승자 팀 약자만 파랑 — 다른 표와 같음).
FROM_WEEK 주차 보드부터(지난 주차는 재생성하지 않는다)."""
import html, os, re

FROM_WEEK = 16
esc = html.escape

CSS = """
.bkw{margin:2px 0 8px}
.bkw .bt table td{vertical-align:top}
.bkw .bkn{font-weight:700;white-space:nowrap}
.bkw details.bkd{margin:2px 0 6px;border-top:1px dashed var(--line);padding-top:4px}
.bkw details.bkd>summary{cursor:pointer;font-size:.8rem;color:var(--muted)}
.bkw details.bkd[open]>summary{color:var(--ink);font-weight:700}
.bkw .bkc{font-size:.8rem;margin:4px 0 6px;line-height:1.55}
.bkw .bkc b{font-weight:700}
.bkw .bkraw{font-size:.8rem;color:var(--muted);margin:4px 0;overflow-wrap:anywhere}
.bkw .bkcap{font-size:.74rem;color:var(--muted);margin:2px 0 4px;line-height:1.5}
"""

_SEC = "(?ms)^## {a}@{h} .*?(?=^## |\\Z)"
_QB = re.compile(r"^↳\s+([A-Z]{2,3}) QB (.+?)\((예상 선발[^)]*)\):\s*(.*)$")
_SK = re.compile(r"^↳\s+([A-Z]{2,3}) (RB|WR|TE|FB) (.+?)\((뎁스[^)]*)\):\s*(.*)$")
_RECENT = re.compile(r"^↳\s+최근 주로 던진 경기:\s*(.*)$")
_SPLIT = re.compile(r"^↳\s+([A-Z]{2,3}) 올해 QB별 팀 성적\(주로 던진 경기\):\s*(.*)$")
_COLL = re.compile(r"^↳\s+([^()·:|]+?) 대학\(ESPN\):\s*(.*)$")   # 이름만(괄호·콜론 없음) — 대체 선수 줄 끝 「· 대학(ESPN):」 과 헷갈리지 않게
_GAME = re.compile(r"^(\d{4}) (\d+)주 (vs|@)([A-Z]{2,3}) (\d+)-(\d+) (승|패|무) — (.+)$")


def _dig_key(fname):
    m = re.match(r"DIGEST-(\d\d)(\d\d)-(\d\d)(\d\d)\.md$", fname)
    if not m:
        return None
    mo, d, hh, mi = map(int, m.groups())
    return (mo + 12 if mo < 6 else mo, d, hh, mi)


_CACHE = {}


def _read(p):
    if p not in _CACHE:
        _CACHE[p] = open(p, encoding="utf-8").read() if os.path.exists(p) else ""
    return _CACHE[p]


def extract(wd, g):
    """→ (줄 목록, 판 파일 이름) · 킥오프 전 마지막 판 중 🧾 줄이 있는 판(없으면 DIGEST.md) · 어디에도 없으면 ([], "")."""
    A, H = g["away"], g["home"]
    m = re.match(r"\w+ (\d\d)-(\d\d)", g.get("kickoff_et", ""))
    hm = re.match(r"(\d\d):(\d\d)", g.get("kickoff_pt", ""))
    ko = (int(m.group(1)) + 12 if int(m.group(1)) < 6 else int(m.group(1)), int(m.group(2)), int(hm.group(1)), int(hm.group(2))) if m and hm else None
    try:
        names = os.listdir(wd)
    except OSError:
        return [], ""
    snaps = sorted((k, f) for f in names for k in [_dig_key(f)] if k)
    for f in [f for k, f in snaps if ko is None or k < ko][::-1] + ["DIGEST.md"]:
        sec = re.search(_SEC.format(a=re.escape(A), h=re.escape(H)), _read(os.path.join(wd, f)))
        if not sec:
            continue
        ls = sec.group(0).splitlines()
        i = next((j for j, x in enumerate(ls) if x.startswith("- 🧾")), None)
        if i is None:
            continue
        out = [ls[i]]
        for x in ls[i + 1:]:
            if x.strip().startswith("↳"):
                out.append(x.strip())
            else:
                break
        return out, f
    return [], ""


def _fields(body):
    return [x.strip() for x in body.split(" · ") if x.strip()]


def _game(s):
    """「2026 8주 @WAS 10-27 패 — 23/34 212야드 TD 0·INT 1·색 5 · 드롭백당 EPA -0.24 · 팀 스프레드 +6 못 넘김」 → dict 또는 None."""
    m = _GAME.match(s.strip())
    if not m:
        return None
    y, wk, ha, opp, pf, pa, res, body = m.groups()
    f = _fields(body)
    sp = next((x.replace("팀 스프레드 ", "") for x in f if x.startswith("팀 스프레드 ")), "—")
    epa = next((x.replace("드롭백당 EPA ", "") for x in f if x.startswith("드롭백당 EPA ")), "")
    rest = [x for x in f if not x.startswith(("팀 스프레드 ", "드롭백당 EPA "))]
    return {"g": f"{y} {wk}주 {ha}{opp}", "score": f"{pf}-{pa} {res}", "stat": " · ".join(rest), "epa": epa, "sp": sp}


def parse(lines):
    """↳ 줄 → [항목] · 항목 kind = qb / skill / raw. QB 뒤 줄(최근·QB별·대학)은 바로 앞 QB 에 붙인다."""
    items, cur = [], None
    for ln in lines[1:]:
        m = _QB.match(ln)
        if m:
            t, nm, par, body = m.groups()
            cur = {"kind": "qb", "team": t, "name": nm, "info": par.replace("예상 선발 · ", ""), "body": body, "f": {}, "recent": [], "split": [], "college": []}
            if "주로 던진 경기 없음" in body:
                cur["none"] = True
            else:
                for x in _fields(body):
                    mm = re.match(r"주로 던진 (\d+)경기 팀 (.+)$", x)
                    if mm:
                        cur["f"]["g"], cur["f"]["wl"] = mm.group(1), mm.group(2)
                    elif x.startswith("평균 "):
                        cur["f"]["pts"] = x.replace("평균 ", "")
                    elif x.startswith("스프레드 "):
                        cur["f"]["ats"] = x.replace("스프레드 ", "")
                    elif x.startswith("완성 "):
                        cur["f"]["cmp"] = x.replace("완성 ", "")
                    elif x.startswith("시도당 "):
                        cur["f"]["ypa"] = x.replace("시도당 ", "")
                    elif x.startswith("TD "):
                        cur["f"]["tdint"] = x
                    elif x.startswith("색 "):
                        cur["f"]["sack"] = x.replace("색 ", "")
                    elif x.startswith("드롭백당 EPA "):
                        cur["f"]["epa"] = x.replace("드롭백당 EPA ", "")
            items.append(cur)
            continue
        m = _SK.match(ln)
        if m:
            t, pos, nm, par, body = m.groups()
            coll, rec = "", ""
            if " · 대학(ESPN): " in body:
                body, coll = body.split(" · 대학(ESPN): ", 1)
            if " · 최근: " in body:
                body, rec = body.split(" · 최근: ", 1)
            it = {"kind": "skill", "team": t, "pos": pos, "name": nm, "f": {}, "outs": "", "depth": "", "cur": "",
                  "recent": [_game(x) or {"raw": x.strip()} for x in rec.split(" | ")] if rec else [],
                  "college": [x.strip() for x in coll.split(" / ") if x.strip()]}
            for x in [y.strip() for y in par.split(" · ")]:
                if x.startswith("뎁스"):
                    it["depth"] = x
                elif x.startswith("같은 자리 결장:"):
                    it["outs"] = x.split(":", 1)[1].strip()
                elif x.startswith("올해 "):
                    it["cur"] = x.replace("올해 ", "")
            for x in _fields(body):
                if re.match(r"\d{4}~ 통산 ", x):
                    it["f"]["tot"] = re.sub(r"^\d{4}~ 통산 ", "", x)
                elif re.match(r"(캐리|타깃)당 ", x):
                    it["f"]["per"] = x
                elif re.match(r"(캐리|타깃) \d+\+ 경기 ", x):
                    it["f"]["role"] = x
            items.append(it)
            cur = None
            continue
        m = _RECENT.match(ln)
        if m and cur and cur["kind"] == "qb":
            cur["recent"] = [_game(x) or {"raw": x.strip()} for x in m.group(1).split(" | ")]
            continue
        m = _SPLIT.match(ln)
        if m and cur and cur["kind"] == "qb" and m.group(1) == cur["team"]:
            for part in m.group(2).split(" / "):
                mm = re.match(r"^(\S+) (\d+)경기 (.+?) · 평균 ([\d.]+)점 · 드롭백당 EPA ([+-]?[\d.]+) · 색 ([\d.]+)%$", part.strip())
                cur["split"].append(mm.groups() if mm else (part.strip(),))
            continue
        m = _COLL.match(ln)
        if m and cur and cur["kind"] == "qb":
            cur["college"] = [x.strip() for x in m.group(2).split(" / ") if x.strip()]
            continue
        items.append({"kind": "raw", "text": ln.lstrip("↳ ").strip()})
    return items


def _games_table(rows, qb):
    if not rows:
        return ""
    hd = "<th>경기</th><th>점수(팀-상대)</th><th>" + ("패스 · TD·INT·색" if qb else "기록") + "</th>" + ("<th>드롭백당 EPA</th>" if qb else "") + "<th>팀 스프레드</th>"
    tb = ""
    for r in rows:
        if "raw" in r:
            tb += f'<tr><td colspan="{5 if qb else 4}">{esc(r["raw"])}</td></tr>'
            continue
        tb += (f'<tr><td class="num">{esc(r["g"])}</td><td class="num" data-l="점수">{esc(r["score"])}</td><td data-l="{"패스" if qb else "기록"}">{esc(r["stat"])}</td>'
               + (f'<td class="num" data-l="드롭백당 EPA">{esc(r["epa"])}</td>' if qb else "") + f'<td data-l="팀 스프레드">{esc(r["sp"])}</td></tr>')
    return f'<div class="bt"><table><thead><tr>{hd}</tr></thead><tbody>{tb}</tbody></table></div>'


def _tm(t, pick):
    return f'<b class="pkw">{esc(t)}</b>' if t == pick else f"<b>{esc(t)}</b>"


def block(lines, src, A, H, pick=""):
    """보드 HTML 조각 — lines = extract() 결과. 줄이 없으면 빈 문자열."""
    if not lines:
        return ""
    srcl = esc(src.replace(".md", ""))
    head = (f'<div class="bth">백업·대체 선수 기록 <span class="muted">— 값만(예측 확률·★·판단·스프레드 픽 근거 아님) · {srcl} 기준</span></div>')
    if "해당 없음" in lines[0] and len(lines) == 1:
        return f'<div class="bkw"><div class="none1">백업·대체 선수 기록: 해당 없음(백업 QB 선발·기록 얇은 대체 러닝백·리시버 없음) · {srcl} 기준</div></div>'
    items = parse(lines)
    order = {A: 0, H: 1}
    qbs = sorted([x for x in items if x["kind"] == "qb"], key=lambda x: order.get(x["team"], 2))
    sks = sorted([x for x in items if x["kind"] == "skill"], key=lambda x: order.get(x["team"], 2))
    raws = [x for x in items if x["kind"] == "raw"]
    out = [head, '<div class="bkcap">NFL 기록 = 2017~ 정규시즌 · 「주로 던진 경기」 = 그 경기 팀 드롭백의 절반 이상을 던진 경기 · 대체 선수 = 뎁스차트 RB 1~2·WR 1~3·TE 1 중 올해 캐리 40·타깃 30 미만이면서 같은 자리에 결장이 있거나 뎁스 1번 · 대학 = ESPN · 표본이 작아요</div>']
    if qbs:
        tb = ""
        for q in qbs:
            f = q["f"]
            nmc = f'{_tm(q["team"], pick)} <span class="bkn">{esc(q["name"])}</span><span class="sub2">예상 선발</span>'
            if q.get("none"):
                tb += f'<tr><td>{nmc}</td><td data-l="표본">{esc(q["info"])}</td><td colspan="4">NFL 에서 주로 던진 경기 없음</td></tr>'
                continue
            tb += (f'<tr><td>{nmc}</td><td data-l="표본">{esc(q["info"])}</td>'
                   f'<td data-l="주로 던진 경기">{esc(f.get("g", "—"))}경기 · 팀 {esc(f.get("wl", "—"))}<span class="sub2">평균 {esc(f.get("pts", "—"))}</span></td>'
                   f'<td class="num" data-l="스프레드">{esc(f.get("ats", "—"))}</td>'
                   f'<td data-l="패스">완성 {esc(f.get("cmp", "—"))} · 시도당 {esc(f.get("ypa", "—"))}<span class="sub2">{esc(f.get("tdint", ""))}</span></td>'
                   f'<td data-l="색 · EPA">색 {esc(f.get("sack", "—"))}<span class="sub2">드롭백당 EPA {esc(f.get("epa", "—"))}</span></td></tr>')
        out.append('<div class="bt"><table><thead><tr><th>QB</th><th>표본(드롭백)</th><th>주로 던진 경기 · 팀 성적</th><th>스프레드</th><th>패스</th><th>색 · EPA</th></tr></thead>'
                   f"<tbody>{tb}</tbody></table></div>")
        for q in qbs:
            parts = []
            if q["recent"]:
                parts.append(f'<div class="bkc"><b>최근 주로 던진 경기</b>(최근 → 예전)</div>' + _games_table(q["recent"], True))
            if q["split"]:
                rows = "".join((f'<tr><td>{esc(s[0])}</td><td class="num" data-l="경기">{esc(s[1])}</td><td data-l="팀">{esc(s[2])}</td><td class="num" data-l="평균 득점">{esc(s[3])}</td>'
                                 f'<td class="num" data-l="드롭백당 EPA">{esc(s[4])}</td><td class="num" data-l="색">{esc(s[5])}%</td></tr>'
                                if len(s) == 6 else f'<tr><td colspan="6">{esc(s[0])}</td></tr>') for s in q["split"])
                parts.append(f'<div class="bkc"><b>{esc(q["team"])} 올해 QB별 팀 성적</b>(그 QB 가 주로 던진 경기)</div>'
                             '<div class="bt"><table><thead><tr><th>QB</th><th>경기</th><th>팀 승패</th><th>평균 득점</th><th>드롭백당 EPA</th><th>색</th></tr></thead>'
                             f"<tbody>{rows}</tbody></table></div>")
            if q["college"]:
                parts.append(f'<div class="bkc"><b>대학 기록(ESPN)</b><br>' + "<br>".join(esc(x) for x in q["college"]) + "</div>")
            if parts:
                what = " · ".join(w for w, ok in (("최근 경기", q["recent"]), (f"{q['team']} 올해 QB별", q["split"]), ("대학", q["college"])) if ok)
                out.append(f'<details class="bkd"><summary>{esc(q["name"])} 자세히 — {esc(what)}(눌러서 펼치기)</summary>{"".join(parts)}</details>')
    if sks:
        tb = ""
        for s in sks:
            f = s["f"]
            tb += (f'<tr><td>{_tm(s["team"], pick)} {esc(s["pos"])} <span class="bkn">{esc(s["name"])}</span><span class="sub2">{esc(s["depth"])}</span></td>'
                   f'<td data-l="같은 자리 결장">{esc(s["outs"] or "—")}</td><td class="num" data-l="올해">{esc(s["cur"] or "—")}</td>'
                   f'<td data-l="2017~ 통산">{esc(f.get("tot", "—"))}<span class="sub2">{esc(f.get("per", ""))}</span></td><td data-l="역할이 컸던 경기">{esc(f.get("role", "—"))}</td></tr>')
        out.append('<div class="bt"><table><thead><tr><th>대체 선수</th><th>같은 자리 결장</th><th>올해</th><th>2017~ 통산</th><th>역할이 컸던 경기</th></tr></thead>'
                   f"<tbody>{tb}</tbody></table></div>")
        for s in sks:
            parts = []
            if s["recent"]:
                parts.append('<div class="bkc"><b>역할이 컸던 최근 경기</b></div>' + _games_table(s["recent"], False))
            if s["college"]:
                parts.append('<div class="bkc"><b>대학 기록(ESPN)</b><br>' + "<br>".join(esc(x) for x in s["college"]) + "</div>")
            if parts:
                what = " · ".join(w for w, ok in (("최근 경기", s["recent"]), ("대학", s["college"])) if ok)
                out.append(f'<details class="bkd"><summary>{esc(s["team"])} {esc(s["pos"])} {esc(s["name"])} 자세히 — {esc(what)}(눌러서 펼치기)</summary>{"".join(parts)}</details>')
    for r in raws:
        out.append(f'<div class="bkraw">{esc(r["text"])}</div>')
    return '<div class="bkw">' + "".join(out) + "</div>"

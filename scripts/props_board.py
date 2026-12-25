# -*- coding: utf-8 -*-
"""props_board.py — 보드 펼침 줄 접힘 칸 「선수 프롭(바닥선)」(2026-12-24 Paul 「nfl도 선수프롭더해줘」 → 계획 7항 「보드 접힌 칸」 → 「이대로」 · 원천 92ca033 props_floor.py).

원천 = 그 경기 킥오프 전 마지막 다이제스트 판의 「- 🧱 바닥선 선수 프롭」 줄(+ ↳) 그대로(그런 판이 없으면 DIGEST.md) — 보드는 다시 계산하지 않고 네트워크도 쓰지 않는다.
줄이 없으면 칸을 안 만든다 · 「해당 없음·싣는 항목 없음·계산 실패」 는 그 말 그대로 한 줄 · 못 읽는 항목도 글로 남긴다(지어내지 않음).
「↳ 시장 라인」 줄(e11597d · Polymarket US 가까운 라인 2개 + Kalshi 최저 라인 · 괄호 = 그 라인을 최근 12경기에서 넘긴 횟수)이 있으면 바닥선 표 아래 표 하나로 그대로 싣는다(추천 아님).
채점 결과 = data/props_floor.csv 의 actual·hit(weekly --grade 가 채움 · 라인이 다이제스트 줄과 같을 때만 붙인다). 글씨 색만(칸 배경 색 없음).
값만 — 예측 확률·★·판단·스프레드 픽 근거가 아니다. 겉 틀은 팀 소식 접힘 칸(wide_board 의 .wdb)과 같고, 표는 관찰 표와 같은 .bt.obt(핸드폰에서 줄마다 「칸 이름 값」)."""
import csv, html, io, os, re
import backup_board as BB

FROM_WEEK = 16
esc = html.escape
MARK = "- 🧱 바닥선 선수 프롭"
CSV = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "props_floor.csv")
# 다이제스트 항목 이름 → props_floor.csv 의 item 값(props_floor.ITEMS 와 같아야 한다 — test_props_board 가 대조)
ITEM_KEY = {"패싱 야드": "pass_yds", "패스 성공": "pass_cmp", "패스 시도": "pass_att", "러싱 야드": "rush_yds", "러시 시도": "rush_att", "리시빙 야드": "rec_yds", "리셉션": "rec"}

LEGEND = ('<div><b>선수 프롭(바닥선)</b>(16주차~ · 팀 소식 칸 아래 접힘 칸) = 다이제스트 「바닥선 선수 프롭」 줄 그대로(킥오프 전 마지막 판 · 이길 팀으로 본 팀 선수만). '
          '바닥선 = 최근 12경기 최저값의 75% · 2018~25 같은 식 적중 95~97% · 패스 시도·패스 성공·러시 시도·패싱 야드·리셉션만 · '
          'Kalshi 최저 라인 = Kalshi 에 올라온 그 선수의 가장 낮은 라인과 「예」 가격(우리 바닥선보다 높은 라인이면 바닥선의 가격이 아님) · '
          '시장 라인 표 = 우리 바닥선은 시장에 거의 없어서 Polymarket US 에서 바닥선에 가장 가까운 라인 2개와 Kalshi 최저 라인의 「예」 가격을 적은 것(12경기 n/12 = 그 라인을 최근 12경기에서 넘긴 횟수 · 추천 아님) · '
          '채점 뒤에는 실제 값과 넘김/못 넘김이 붙어요 · 값만(예측 확률·★·판단·스프레드 픽 근거 아님).</div>')

_ITEM = re.compile(r"^(?P<name>.+?)\((?P<pos>[A-Z]{1,3})\) (?P<lab>\S.*?) (?P<line>\d+) 이상\(최근 (?P<w>\d+)경기 (?P<n>\d+)/(?P<w2>\d+) · 최저 (?P<mn>-?\d+) · 평균 (?P<av>-?\d+)"
                   r"(?: · Kalshi 최저 라인 (?P<kl>[\d.]+) 이상 예 (?P<kp>[^()]+?)(?P<hi>\(우리 바닥선보다 높은 라인\))?)?\)$")

_MKT = "↳ 시장 라인"
_MENT = re.compile(r"^(?P<ln>[\d.]+) 이상 예 (?P<px>.+?)\((?P<n>\d+/\d+)\)$")


def extract(wd, g):
    """→ ([머리 줄, ↳ 줄 …], 판 파일 이름) · 킥오프 전 마지막 판 중 🧱 바닥선 줄이 있는 판(없으면 DIGEST.md) · 없으면 ([], "")."""
    A, H = g["away"], g["home"]
    m = re.match(r"\w+ (\d\d)-(\d\d)", g.get("kickoff_et", ""))
    hm = re.match(r"(\d\d):(\d\d)", g.get("kickoff_pt", ""))
    ko = (int(m.group(1)) + 12 if int(m.group(1)) < 6 else int(m.group(1)), int(m.group(2)), int(hm.group(1)), int(hm.group(2))) if m and hm else None
    try:
        names = os.listdir(wd)
    except OSError:
        return [], ""
    snaps = sorted((k, f) for f in names for k in [BB._dig_key(f)] if k)
    for f in [f for k, f in snaps if ko is None or k < ko][::-1] + ["DIGEST.md"]:
        sec = re.search(BB._SEC.format(a=re.escape(A), h=re.escape(H)), BB._read(os.path.join(wd, f)))
        if not sec:
            continue
        ls = sec.group(0).splitlines()
        i = next((j for j, x in enumerate(ls) if x.startswith(MARK)), None)
        if i is None:
            continue
        out = [ls[i].strip()]
        for y in ls[i + 1:]:
            if not y.strip().startswith("↳"):
                break
            out.append(y.strip())
        return out, f
    return [], ""


def parse(ls):
    """→ {"pick": 픽 팀 또는 "", "note": 표 없는 한 줄(해당 없음·계산 실패 …) 또는 "", "tiers": [(단 이름, [항목 dict 또는 못 읽은 글])]} · 줄이 없으면 {}."""
    if not ls or not ls[0].startswith(MARK):
        return {}
    head = ls[0]
    m = re.search(r"픽 팀 ([A-Z]{2,3})", head)
    d = {"pick": m.group(1) if m else "", "note": "", "tiers": [], "market": None}
    for x in ls[1:]:
        if x.startswith(_MKT):
            head, sep, body = x.rpartition("): ")
            if sep and "(" in head:
                d["market"] = {"note": head[head.index("(") + 1:], "rows": [_mkt_cell(c.strip()) for c in body.split(" | ") if c.strip()]}
            else:
                d["market"] = {"note": "", "rows": [x.lstrip("↳ ").strip()]}
            continue
        t = re.match(r"^↳\s+([^:]+): (.*)$", x)
        if not t:
            d["tiers"].append(("", [x.lstrip("↳ ").strip()]))
            continue
        items = []
        for p in t.group(2).split(" | "):
            q = _ITEM.match(p.strip())
            items.append(q.groupdict() if q else p.strip())
        d["tiers"].append((t.group(1).strip(), items))
    if not d["tiers"] and not d["market"]:
        d["note"] = head[len(MARK):].lstrip(":").strip() or "줄 모양을 읽지 못함"
    return d


def _mkt_cell(c):
    """「선수 항목 — Polymarket US 32 이상 예 57~58센트(8/12) · 36 이상 … / Kalshi 29 이상 예 67~72센트(9/12)」 → dict(who·lab·pm·kal) · 모양이 다르면 글 그대로."""
    m = re.match(r"^(.+?) — (.+)$", c)
    if not m:
        return c
    who, lab = m.group(1), ""
    for k in sorted(ITEM_KEY, key=len, reverse=True):
        if who.endswith(" " + k):
            who, lab = who[:-len(k) - 1], k
            break
    pm = kal = None
    for part in m.group(2).split(" / "):
        if part.startswith("Polymarket US "):
            pm = part[len("Polymarket US "):].split(" · ")
        elif part.startswith("Kalshi "):
            kal = part[len("Kalshi "):].split(" · ")
        else:
            return c
    if pm is None and kal is None:
        return c
    return {"who": who, "lab": lab, "pm": pm or [], "kal": kal or []}


def _mkt_ent(es):
    out = []
    for e in es:
        m = _MENT.match(e)
        out.append(f'<div><b>{esc(m.group("ln"))} 이상</b> · 예 {esc(m.group("px"))} <span class="muted">· 12경기 {esc(m.group("n"))}</span></div>' if m else f"<div>{esc(e)}</div>")
    return "".join(out) or "—"


def _mkt_table(mk):
    if not mk or not mk["rows"]:
        return ""
    cols = ["선수 · 항목", "Polymarket US(바닥선에 가까운 라인)", "Kalshi(최저 라인)"]
    trs = ""
    for r in mk["rows"]:
        if isinstance(r, str):
            trs += f'<tr><td colspan="3">{esc(r)}</td></tr>'
            continue
        trs += (f'<tr><td><b>{esc(r["who"])}</b>' + (f' <span class="muted">{esc(r["lab"])}</span>' if r["lab"] else "") + "</td>"
                f'<td data-l="Polymarket US">{_mkt_ent(r["pm"])}</td><td data-l="Kalshi">{_mkt_ent(r["kal"])}</td></tr>')
    return (f'<div class="bth">시장 라인</div>'
            + (f'<div class="wdcap">{esc(mk["note"])}</div>' if mk["note"] else "")
            + f'<div class="bt obt"><table><thead><tr>{"".join(f"<th>{esc(c)}</th>" for c in cols)}</tr></thead><tbody>{trs}</tbody></table></div>')


def results(week, gk, season, path=None):
    """채점된 줄만 → {(선수 이름, item): (라인, 실제 값, hit)} · hit = "1"·"0"·"무효" · 파일이 없으면 {}."""
    out = {}
    try:
        with io.open(path or CSV, encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                if r.get("season") == str(season) and r.get("week") == str(week) and r.get("game") == gk and r.get("hit") in ("0", "1", "무효"):
                    out[(r.get("name"), r.get("item"))] = (r.get("line", ""), r.get("actual", ""), r.get("hit"))
    except OSError:
        pass
    return out


def _result(it, res):
    r = res.get((it["name"], ITEM_KEY.get(it["lab"], "")))
    if not r or r[0] != it["line"]:      # 기록된 라인이 이 판 줄과 다르면 붙이지 않는다
        return "", None
    if r[2] == "무효":
        return '<span class="muted">무효(출전 안 함)</span>', None
    return (f'실제 {esc(r[1])} <span class="hit w">넘김</span>', True) if r[2] == "1" else (f'실제 {esc(r[1])} <span class="hit l">못 넘김</span>', False)


def block(ls, src, A, H, pick="", res=None):
    """보드 HTML 조각(접힘 칸 하나) — ls = extract() 결과 · res = results(). 줄이 없으면 빈 문자열."""
    d = parse(ls)
    if not d:
        return ""
    srcl = esc(src.replace(".md", ""))
    if d["note"]:
        return f'<div class="wdb"><div class="wdcap"><b>선수 프롭(바닥선)</b> — {esc(d["note"])} · {srcl} 기준</div></div>'
    res = res or {}
    body, n, hit, tot = [], 0, 0, 0
    for tier, items in d["tiers"]:
        for it in items:
            if isinstance(it, str):
                body.append((it,))
                continue
            n += 1
            r, ok = _result(it, res)
            if ok is not None:
                tot += 1; hit += 1 if ok else 0
            kal = (f'{esc(it["kl"])} 이상 · 예 {esc(it["kp"])}' + (' <span class="muted">우리 바닥선보다 높은 라인</span>' if it["hi"] else "")) if it["kl"] else "—"
            tag = f' <span class="muted">{esc(tier)}</span>' if tier and tier != "확실" else ""
            body.append((f'<b>{esc(it["name"])}</b> <span class="muted">{esc(it["pos"])}</span>', esc(it["lab"]), f'<b>{esc(it["line"])} 이상</b>{tag}',
                         f'{esc(it["n"])}/{esc(it["w2"])} 넘김 · 최저 {esc(it["mn"])} · 평균 {esc(it["av"])}', kal, r))
    show = any(len(x) == 6 and x[5] for x in body)
    w = next((it["w"] for _, items in d["tiers"] for it in items if not isinstance(it, str)), "12")
    cols = ["선수", "항목", "바닥선", f"최근 {w}경기", "Kalshi 최저 라인"] + (["결과"] if show else [])
    trs = ""
    for x in body:
        if len(x) == 1:
            trs += f'<tr><td colspan="{len(cols)}">{esc(x[0])}</td></tr>'
            continue
        trs += "<tr><td>" + x[0] + "</td>" + "".join(f'<td data-l="{esc(lab)}">{v}</td>' for lab, v in zip(cols[1:], x[1:])) + "</tr>"
    tm = (f'<b class="pkw">{esc(d["pick"])}</b>' if d["pick"] == pick else f'<b>{esc(d["pick"])}</b>') if d["pick"] else ""
    tail = " · ".join(x for x in (f"픽 팀 {d['pick']}" if d["pick"] else "", f"{n}줄" if n else "", f"결과 {hit}/{tot} 넘김" if tot else "") if x)
    return (f'<div class="wdb"><details><summary><b>선수 프롭(바닥선)</b> <span class="muted">— {esc(tail)} (눌러서 펼치기)</span></summary>'
            f'<div class="wdcap">값만(예측 확률·★·판단·스프레드 픽 근거 아님) · 이길 팀으로 본 팀{" " + tm if tm else ""} 선수 · {srcl} 기준</div>'
            f'<div class="bt obt"><table><thead><tr>{"".join(f"<th>{esc(c)}</th>" for c in cols)}</tr></thead><tbody>{trs}</tbody></table></div>'
            + _mkt_table(d.get("market")) + "</details></div>")

# -*- coding: utf-8 -*-
"""board_table.py — 보드 「전체 경기」 표 새 모양(2026-12-24 Paul 「보드전체표도좀 바꿔봐 최신화」 · 같은 날 「컴퓨터 표는 그대로 둬」 = 표는 표로 둔다).

표 구조(11칸 — 17주차~ 는 스프레드 픽 칸이 빠져 10칸 · 칸 순서 · 정렬 · 줄 눌러 펼치기)는 그대로 — 겉모습과 칸 안 글 모양만 바꾼다. 컴퓨터 화면(폭 880px~)에만 적용하고 핸드폰 배치(board_phone·board_card)는 건드리지 않는다.
- 경기 칸: 로고 + 팀 별칭(도시 이름은 컴퓨터에서 숨김 · 마우스를 대면 전체 이름) + 전적 + 원정/홈 → 두 줄 고정(이름이 길어 줄이 넘어가 줄 높이가 들쭉날쭉하던 것)
- 시간 칸: 요일을 한글로(목·금·토·일·월) · 요일이 바뀌는 첫 줄 위에 굵은 가로줄(정렬을 바꾸면 사라짐)
- 예측 승자 칸: 확률 밑에 가는 막대(칸 배경 색이 아니라 선 하나)
- 주전 결장 칸: 좁은 화면에서는 팀마다 한 줄
- 판단 칸: 알약 모양 테두리(관심·소액 관심만 강조 색 글씨)
- 숫자 = 고정 폭 숫자 · 머리 줄 글씨는 작고 흐리게(정렬한 칸만 진하게)
칸 배경 색 없음(11/15) · 900px 가로 스크롤 없음. 끄려면 ON = False(그러면 표·글이 예전 그대로)."""
import html, re

ON = True
FROM_WEEK = 16
esc = html.escape
DAY = {"Mon": "월", "Tue": "화", "Wed": "수", "Thu": "목", "Fri": "금", "Sat": "토", "Sun": "일"}


def on(week):
    return ON and week >= FROM_WEEK


CSS = """
/* ── 전체 경기 표 새 모양(board_table) — 컴퓨터 화면만(폭 880px~ · 그보다 좁으면 예전 표 모양) · 좁은 단(880~1059) → 중간 단(1060~) → 넓은 단(1240~) · 문턱은 16경기가 다 채점된 상태(결과 칸이 가장 넓을 때)로 쟀다 ── */
.pbar{display:none}
@media (min-width:880px){
table.cmp{font-size:.88rem;font-variant-numeric:tabular-nums}
table.cmp>thead th{padding:9px 4px 8px;font-size:.72rem;font-weight:700;letter-spacing:.01em;line-height:1.25;vertical-align:bottom;color:var(--muted);border-bottom:2px solid var(--rule,var(--ink))}
table.cmp>thead th:first-child::after{content:" 위 원정 · 아래 홈";font-weight:400}
table.cmp>thead th.s-a,table.cmp>thead th.s-d{color:var(--ink)}
table.cmp>tbody>tr[data-g]>td{padding:9px 4px;line-height:1.35;cursor:pointer}
table.cmp>tbody>tr[data-g]>td:nth-child(7){white-space:nowrap}
table.cmp>tbody>tr[data-g]>td.star{font-size:.8rem}
table.cmp>tbody>tr[data-g]>td:last-child{font-size:.8rem}
table.cmp>tbody>tr[data-g]>td:last-child .hit{white-space:nowrap}
table.cmp:not(:has(th.s-a,th.s-d))>tbody>tr.d1>td{border-top:2px solid var(--rule,var(--ink))}
/* 경기 칸 */
table.cmp>tbody>tr[data-g]>td>div.tcm{display:flex;align-items:center;gap:5px;min-width:0;white-space:nowrap}
table.cmp>tbody>tr[data-g]>td>div.tcm+div.tcm{margin-top:5px}
table.cmp>tbody>tr[data-g]>td>div.tcm>.mini{flex:none;width:22px;height:22px}
table.cmp>tbody>tr[data-g]>td>div.tcm>.tn{font-weight:600;font-size:.9rem}
table.cmp>tbody>tr[data-g]>td>div.tcm.mine>.tn{font-weight:800;color:var(--acc2)}
table.cmp>tbody>tr[data-g]>td>div.tcm>.tn>.tcy{display:none}
table.cmp>tbody>tr[data-g]>td>div.tcm>small.muted{font-family:var(--mono);font-size:.82rem}
table.cmp>tbody>tr[data-g]>td>div.tcm>.ha{display:none;order:9;margin:0 0 0 auto;min-width:0;padding:0 0 0 4px;border:0;font-size:.7rem;font-weight:500;color:var(--muted)}
/* 시간 칸 */
table.cmp .dy{display:block;font-weight:800;line-height:1.25}
table.cmp .tmv{font-family:var(--mono);font-size:.92rem;font-weight:600;white-space:nowrap}
/* 예측 승자 칸 — 확률 + 가는 막대 */
table.cmp>tbody>tr[data-g]>td:nth-child(3),table.cmp>tbody>tr[data-g]>td:nth-child(5){font-family:var(--mono);font-size:.95rem;font-weight:700}
table.cmp>tbody>tr[data-g]>td:nth-child(3)>b,table.cmp>tbody>tr[data-g]>td:nth-child(5)>b{font-family:var(--body,inherit);font-size:.86rem}
table.cmp>tbody>tr[data-g]>td:nth-child(5){font-weight:600}
.pbar{display:block;position:relative;height:4px;margin-top:5px;max-width:104px;border-radius:2px;background:var(--line)}
.pbar::after{content:"";position:absolute;left:0;top:0;bottom:0;width:var(--p);border-radius:2px;background:var(--acc2)}
/* 주전 결장 칸 — 좁은 단에서는 팀마다 한 줄 */
.sou{display:block;white-space:nowrap}.sod{display:none}
/* 숫자 칸 */
table.cmp>tbody>tr[data-g]>td:nth-child(7),table.cmp>tbody>tr[data-g]>td:nth-child(8),table.cmp>tbody>tr[data-g]>td:nth-child(10):not(:last-child){font-family:var(--mono);font-size:.86rem}
table.cmp>tbody>tr[data-g]>td:nth-child(8)>div.muted{font-size:.82rem}
/* 판단 칸 */
.jg{display:inline-block;padding:1px 5px;border:1.5px solid var(--line);border-radius:999px;font-size:.72rem;line-height:1.5;color:var(--muted)}
.jg.on{border-color:var(--acc);color:var(--acc);font-weight:700}
}
@media (min-width:1060px){
table.cmp>tbody>tr[data-g]>td:nth-child(3),table.cmp>tbody>tr[data-g]>td:nth-child(5),table.cmp>tbody>tr[data-g]>td:nth-child(6),table.cmp>tbody>tr[data-g]>td:nth-child(10):not(:last-child){white-space:nowrap}
.sou,.sod{display:inline}
.jg{white-space:nowrap}
table.cmp>tbody>tr[data-g]>td>div.tcm>.ha.h{display:inline-block}
table.cmp>tbody>tr[data-g]>td.star{font-size:.9rem}
table.cmp>tbody>tr[data-g]>td:last-child{font-size:.86rem}
table.cmp>tbody>tr[data-g]>td:nth-child(7),table.cmp>tbody>tr[data-g]>td:nth-child(8),table.cmp>tbody>tr[data-g]>td:nth-child(10):not(:last-child){font-size:.9rem}
}
@media (min-width:1240px){
table.cmp{font-size:.9rem}
table.cmp>tbody>tr[data-g]>td,table.cmp>thead th{padding-left:7px;padding-right:7px}
table.cmp>thead th:first-child::after{content:none}
table.cmp>tbody>tr[data-g]>td>div.tcm{gap:7px}
table.cmp>tbody>tr[data-g]>td>div.tcm>.mini{width:24px;height:24px}
table.cmp>tbody>tr[data-g]>td>div.tcm>.tn{font-size:.95rem}
table.cmp>tbody>tr[data-g]>td>div.tcm>.ha{display:inline-block}
table.cmp .dy{display:inline-block;min-width:1.25em}
table.cmp .tmv{font-size:.98rem}
table.cmp>tbody>tr[data-g]>td:nth-child(3),table.cmp>tbody>tr[data-g]>td:nth-child(5){font-size:1rem}
table.cmp>tbody>tr[data-g]>td:nth-child(3)>b,table.cmp>tbody>tr[data-g]>td:nth-child(5)>b{font-size:.9rem}
table.cmp>tbody>tr[data-g]>td.star{font-size:.95rem;letter-spacing:1px}
table.cmp>tbody>tr[data-g]>td:last-child{font-size:.9rem}
table.cmp>tbody>tr[data-g]>td:nth-child(7),table.cmp>tbody>tr[data-g]>td:nth-child(8),table.cmp>tbody>tr[data-g]>td:nth-child(10):not(:last-child){font-size:.95rem}
.jg{padding:1px 8px;font-size:.78rem}
}
"""

LEGEND = ('<div><b>전체 경기 표</b>(16주차~ · 컴퓨터 화면) — 팀 이름은 별칭만 적었어요(마우스를 대면 전체 이름) · 파랑 굵은 이름 = 이길 팀으로 본 쪽 · '
          '예측 승자 밑 가는 막대 = 그 확률 · 굵은 가로줄 = 요일이 바뀌는 곳(정렬을 바꾸면 사라져요) · 판단 칸은 관심·소액 관심만 색 글씨예요. 값은 예전 표와 같아요.</div>')

_TN = re.compile(r'<span class="tn">([^<>]+)</span>')
_TIME = re.compile(r'^(<td[^>]*>)(Mon|Tue|Wed|Thu|Fri|Sat|Sun) (\d\d:\d\d)$')
_PRED = re.compile(r'^(<td[^>]*>)(<b class="pkw">[^<>]+</b> (\d{1,3})%\s*)$')
_SO = re.compile(r'^(<td[^>]*>)(.+)$', re.S)
_JUDGE = re.compile(r'^(<td[^>]*>)([^<>]+?)(\s*)$')


def _name(m):
    full = html.unescape(m.group(1)).strip()
    city, _, nick = full.rpartition(" ")
    if not city:
        return m.group(0)
    return f'<span class="tn" title="{esc(full)}"><span class="tcy">{esc(city)} </span>{esc(nick)}</span>'


def _row(row):
    """주차 표 한 줄(<tr data-g> … </tr>) → (새 줄, 요일). 11칸(17주차~ 10칸 — 12/27 스프레드 픽 중단)이 아니면 그대로."""
    cells = row.split("</td>")
    if len(cells) not in (11, 12) or "<td" in cells[-1] or any(c.count("<td") != 1 for c in cells[:-1]):
        return row, ""
    cells[0] = _TN.sub(_name, cells[0])
    day = ""
    m = _TIME.match(cells[1])
    if m:
        day = DAY[m.group(2)]
        cells[1] = f'{m.group(1)}<span class="dy">{day}</span> <span class="tmv">{m.group(3)}</span>'
    m = _PRED.match(cells[2])
    if m and 0 <= int(m.group(3)) <= 100:
        cells[2] = f'{m.group(1)}{m.group(2)}<span class="pbar" style="--p:{int(m.group(3))}%"></span>'
    m = _SO.match(cells[5])
    if m and "sou" not in m.group(2):
        two = m.group(2).split(" · ")
        if len(two) == 2 and all(two):
            cells[5] = f'{m.group(1)}<span class="sou">{two[0]}</span><span class="sod"> · </span><span class="sou">{two[1]}</span>'
    m = _JUDGE.match(cells[8])
    if m and m.group(2).strip() not in ("", "—", "-"):
        v = m.group(2).strip()
        cells[8] = f'{m.group(1)}<span class="jg{" on" if v.endswith("관심") else ""}">{m.group(2)}</span>{m.group(3)}'
    return "</td>".join(cells), day


def finish(page):
    """nfl_board 가 다 만든 페이지에 표 새 모양에 필요한 표시만 더한다(값·칸 수·칸 순서는 그대로). 모양이 다르면 그 줄은 손대지 않는다."""
    parts = page.split('<tr data-g="')
    out, prev = [parts[0]], None
    for part in parts[1:]:
        i = part.find("</tr>")
        if i < 0:
            out.append(part); continue
        row, day = _row(part[:i])
        if day and day != prev and prev is not None:
            q = row.find('">')            # data-g="A@H"> 의 닫는 따옴표 뒤에 class
            row = row[:q + 1] + ' class="d1"' + row[q + 1:] if q >= 0 else row
        prev = day or prev
        out.append(row + part[i:])
    return '<tr data-g="'.join(out)

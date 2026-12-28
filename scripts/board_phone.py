# -*- coding: utf-8 -*-
"""board_phone.py — NFL 보드 핸드폰 배치(2026-12-24 Paul 「핸드폰용이랑 맞아 위에내용은」 · NBA 보드 12/23 「항상 컴퓨터용·핸드폰용 둘 다」 와 같은 뜻 · 16주차~).

폭 640px 이하에서만 켜진다 — 컴퓨터 화면·숫자·내용은 그대로(지우는 것 없음 · 칸 배경 색 없음).
  · 주차 표: 경기마다 카드 한 장(칸 이름을 값 위에 작게) · 정렬은 위 「정렬」 단추 줄 · 누르면 바로 아래 펼침(그대로)
  · 펼침: 화면 폭에 맞춤 · 육각형·최근 10경기 기둥·확률 막대는 한 줄에 하나씩(숫자 안 가림 · 육각형 기울기 줄임)
  · 백업·대체 선수 표·관찰 표: 줄마다 「칸 이름 값」 으로 접어서 옆으로 밀지 않게
  · 넓은 선수 표만 그 상자 안에서 옆으로 밀기(기존과 같음)
주차 표 칸 이름은 열 순서(nth-child)로 붙는다 — 주차 표 열을 바꾸면 여기도 같이 바꿀 것."""

FROM_WEEK = 16
META = '<meta name="viewport" content="width=device-width, initial-scale=1">'


def on(week):
    try:
        return int(week) >= FROM_WEEK
    except (TypeError, ValueError):
        return False


_LAB = ["", "시간(PT)", "예측 승자(시장)", "★", "발행 예측", "주전 결장", "ML 페이버릿", "스프레드 시장 · 우리", "판단", "스프레드 픽", "결과"]
_AREA = ["gm", "tm", "pk", "st", "pb", "so", "ml", "sp", "vd", "sk", "rs"]

_CSS = """
/* 12/24 Paul 「핸드폰용」 — 폭 640px 이하 전용 · 컴퓨터 화면은 그대로 */
@media (max-width:640px){
html{-webkit-text-size-adjust:100%;text-size-adjust:100%}
body{font-size:15px;overflow-wrap:break-word}
.wrap{padding-inline:10px;gap:14px;grid-template-columns:minmax(0,1fr)}
.wrap>*{min-width:0}
h1{font-size:1.7rem}h2{font-size:1.1rem}
.top{gap:4px}.top .muted{font-size:.8rem}
nav.dnav{flex-wrap:nowrap;overflow-x:auto;margin-inline:-10px;padding:2px 10px 6px}
nav.dnav>*{flex:none}nav.dnav a,nav.dnav .cur{display:inline-flex;align-items:center;min-height:38px;padding:0 12px}
.chips{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.stat{flex-direction:column;gap:0;padding:8px 10px}.stat .v{font-size:1.3rem}
.legend,.headline,.note{font-size:.84rem}
/* 주차 표 → 경기 카드 */
.tblwrap{overflow:visible;background:transparent;border:0;box-shadow:none;border-radius:0}
table.cmp{display:block;min-width:0;width:100%;font-size:.9rem}
table.cmp>thead{display:block;overflow-x:auto;margin:0 0 8px}
table.cmp>thead>tr{display:flex;gap:6px;width:max-content;align-items:center}
table.cmp>thead>tr::before{content:"정렬";color:var(--muted);font-size:.8rem}
table.cmp>thead th{display:none}
table.cmp>thead th.sortable{display:flex;align-items:center;min-height:36px;padding:0 10px;border:1px solid var(--line);border-radius:999px;background:var(--panel);color:var(--ink);font-size:.78rem;white-space:nowrap}
table.cmp>tbody{display:grid;grid-template-columns:minmax(0,1fr);gap:10px}
table.cmp>tbody>tr[data-g]{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 12px;padding:12px;background:var(--panel);border:1px solid var(--line);border-radius:12px;
  grid-template-areas:"gm gm" "tm rs" "pk st" "pb so" "ml sp" "vd sk";box-shadow:inset 0 1px 0 var(--hl,transparent),0 2px 0 var(--line),0 10px 18px -12px var(--sh2,rgba(0,0,0,.3))}
table.cmp>tbody>tr[data-g].open{border-color:var(--ink);border-bottom-left-radius:0;border-bottom-right-radius:0}
table.cmp>tbody>tr[data-g]>td{display:block;min-width:0;padding:0;border:0;white-space:normal;line-height:1.45}
table.cmp>tbody>tr[data-g]>td:first-child{box-shadow:none}
table.cmp>tbody>tr[data-g].open>td{background:transparent}
table.cmp tbody tr[data-g]:hover{background:var(--panel)}
table.cmp>tbody>tr[data-g]>td:not(:first-child)>div,table.cmp>tbody>tr[data-g] .num{white-space:normal}
table.cmp>tbody>tr[data-g]>td:not(:first-child)::before{display:block;color:var(--muted);font-size:.74rem;font-weight:500;line-height:1.3}
%%TD%%
table.cmp>tbody>tr.xrow{display:block;margin-top:-10px}
table.cmp>tbody>tr.xrow[hidden]{display:none}
table.cmp>tbody>tr.xrow>td{display:block;padding:0;border:1px solid var(--ink);border-top:0;border-radius:0 0 12px 12px}
.xbody{position:static;width:auto;padding:10px 8px 14px;gap:10px}
/* 펼침 안 그림: 한 줄에 하나씩 */
.hexw,.rcg{gap:10px}.hexc,.hexd,.rcb{flex:1 1 100%;min-width:0;max-width:none}
.hexc{--bx:12deg}.hexc:hover{--bx:4deg}
.hext,.hext .hsub,.hcap,.rct,.rch{font-size:.8rem}.hext th,.hext td{padding:4px 5px}
.hext td:first-child{white-space:nowrap}
.g3{gap:5px 6px;font-size:.8rem}.g3r.main .g3b{height:18px}
.bt table{font-size:.82rem}.bt th,.bt td{padding:4px 5px}
.bt td.k{white-space:normal}
/* 백업·대체 선수 표 · 관찰 표: 줄마다 「칸 이름 값」 */
.bkw .bt table,.bkw .bt tbody,.bkw .bt tr,.obt table,.obt tbody,.obt tr{display:block}
.bkw .bt thead,.obt thead{display:none}
.bkw .bt tr,.obt tr{padding:6px 0;border-bottom:1px solid var(--line)}
.bkw .bt td,.obt td{display:inline-block;padding:1px 10px 1px 0;border:0;vertical-align:top}
.bkw .bt td:first-child,.obt td:first-child{display:block}
.bkw .bt td[data-l]::before,.obt td[data-l]::before{content:attr(data-l) " ";color:var(--muted);font-size:.74rem}
.bkw .bt .sub2,.obt .sub2{display:inline;margin-left:4px}
/* 발행문 · 선수 표 */
.xbody .md{font-size:.9rem}.md ul.dl{columns:auto;padding-left:18px}.md .h2w{grid-template-columns:minmax(0,1fr)}
.cat{padding:8px 10px}
.pt2{grid-template-columns:minmax(0,1fr)}
details.pubd .md{padding:0 10px 12px}
}
"""


def css(sp_col=True):
    """sp_col=False(17주차~ · 12/27 스프레드 픽 중단) — 주차 표에 스프레드 픽 칸이 없으니 칸 이름·자리도 하나씩 당긴다."""
    cols = [(a, lab) for a, lab in zip(_AREA, _LAB) if sp_col or a != "sk"]
    t = _CSS if sp_col else _CSS.replace('"vd sk"', '"vd vd"')
    return t.replace("%%TD%%", "\n".join(
        f'table.cmp>tbody>tr[data-g]>td:nth-child({i + 1}){{grid-area:{a}}}' + (f'\ntable.cmp>tbody>tr[data-g]>td:nth-child({i + 1})::before{{content:"{lab}"}}' if lab else "")
        for i, (a, lab) in enumerate(cols)))


CSS = css()

# 허브(전체 주차 페이지) — 주차마다 한 줄 두 단: 윗줄 = 주차 · 성적 · 열기, 아랫줄 = 날짜 · 발행 성적
HUB_CSS = """
@media (max-width:640px){
html{-webkit-text-size-adjust:100%;text-size-adjust:100%}
.wrap{padding:18px 12px 40px}
h1{font-size:1.6rem}
.meta{font-size:.84rem;margin:8px 0 14px}
a.latest{padding:14px;align-items:center}
h2{margin:22px 0 8px}h2 small{display:block;margin:2px 0 0}
ol.list a{display:grid;grid-template-columns:minmax(0,1fr) auto auto;grid-template-areas:"d r go" "sp r2 go" "bar bar go";gap:2px 14px;min-height:56px;align-items:center;padding:9px 14px}
ol.list .d{grid-area:d;font-size:1rem}ol.list .sp{grid-area:sp}
ol.list .r{grid-area:r;text-align:right;font-size:1rem}ol.list .r2{grid-area:r2;text-align:right}
ol.list .go{grid-area:go;margin:0;white-space:nowrap}
.hb{height:12px;margin-top:5px}
}
"""

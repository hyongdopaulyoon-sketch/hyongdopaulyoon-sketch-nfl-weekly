# -*- coding: utf-8 -*-
"""board_card.py — NFL 보드 「팀 카드」(2026-12-24 Paul 「여기참고해서 카드형식으로 바꿔봐」 — NBA 보드의 팀 카드(board_sheet.py)를 참고 · 16주차~ · 표시 전용).

겉모습만 — 값·표 열·칸 이름·배치 순서는 그대로, 경기장 스타일(board_field) 위에 카드만 얹는다.
  ① 컴퓨터: 표 줄을 눌러 펼친 경기 맨 위에 두 팀 색 카드 두 장이 맞붙는다(왼쪽 원정 · 오른쪽 홈)
  ② 핸드폰: 경기 카드 머리의 두 팀 줄이 팀 카드 두 장으로(펼친 안의 큰 카드는 겹쳐서 숨긴다)
  카드 안 큰 숫자 = 그 경기 「이길 확률」 막대의 발행 줄(발행 전이면 시장 줄) 글자 그대로 · 파란 동그라미 = 예측 승자(막대의 파랑 쪽)
팀 색은 카드에만 — 표 칸(td·th·tr) 배경에는 넣지 않는다. 숫자를 새로 계산하지 않는다(막대 글자를 읽는다 — 못 읽으면 숫자 없는 카드, 줄 모양이 다르면 손대지 않음).
되돌리기: ON = False(또는 FROM_WEEK = 99) → 경기장 스타일만."""
import base64
import re

ON = True
FROM_WEEK = 16


def on(week):
    try:
        return ON and int(week) >= FROM_WEEK
    except (TypeError, ValueError):
        return False


# 팀 색(ESPN teams 의 color · alternateColor · 키 = nflverse 약칭). 흰 글씨가 안 읽히는 바탕은 진한 쪽을 앞에(CIN·NO·TEN) 또는 살짝 어둡게(CAR·LAC·MIA),
# 둘째 색이 흰색·검정이라 줄이 안 보이는 팀은 팀의 다른 공식 색으로(ARI·IND·NYJ·BAL·PHI)
TEAM = {"ARI": ("a40227", "000000"), "ATL": ("a71930", "000000"), "BAL": ("29126f", "9e7c0c"), "BUF": ("00338d", "d50a0a"), "CAR": ("007cbc", "000000"), "CHI": ("0b1c3a", "e64100"),
        "CIN": ("000000", "fb4f14"), "CLE": ("472a08", "ff3c00"), "DAL": ("002a5c", "b0b7bc"), "DEN": ("0a2343", "fc4c02"), "DET": ("0076b6", "bbbbbb"), "GB": ("204e32", "ffb612"),
        "HOU": ("021018", "eb0028"), "IND": ("003b75", "a2aaad"), "JAX": ("007487", "d7a22a"), "KC": ("e31837", "ffb612"), "LA": ("003594", "ffd100"), "LAC": ("007cc0", "ffc20e"),
        "LV": ("000000", "a5acaf"), "MIA": ("00838b", "fc4c02"), "MIN": ("4f2683", "ffc62f"), "NE": ("002a5c", "c60c30"), "NO": ("000000", "d3bc8d"), "NYG": ("003c7f", "c9243f"),
        "NYJ": ("115740", "000000"), "PHI": ("06424d", "a5acaf"), "PIT": ("000000", "ffb612"), "SEA": ("002a5c", "69be28"), "SF": ("aa0000", "b3995d"), "TB": ("bd1c36", "3e3a35"),
        "TEN": ("001532", "4495d2"), "WAS": ("5a1414", "ffb612")}
_NONE = ("2f3531", "9aa39b")
TINT = .14     # 로고 뒤 옅은 바탕 = 팀 색 14% + 흰색


def tint(c):
    return "".join(f"{round(255 - (255 - int(c[i:i + 2], 16)) * TINT):02x}" for i in (0, 2, 4))


def _vars(t):
    c, c2 = TEAM.get(t, _NONE)
    return f' style="--tc:#{c};--t2:#{c2};--tt:#{tint(c)}"'


def _uri(svg):
    return 'url("data:image/svg+xml;base64,' + base64.b64encode(svg.encode("utf-8")).decode("ascii") + '")'


# 펜으로 한 번 두른 동그라미(끝이 살짝 겹침) — 예측 승자 표시
_PICK = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 60" preserveAspectRatio="none"><path d="M58,5C30,1 4,12 4,31C4,49 28,57 54,56C80,55 97,45 96,28C95,12 74,3 42,7" '
         'fill="none" stroke="#1f63d6" stroke-width="3" stroke-linecap="round" vector-effect="non-scaling-stroke"/></svg>')

CSS = """
/* 12/24 Paul 「카드형식으로 바꿔봐」 — 팀 카드(board_card.py · 겉모습만 · 카드는 밝은·어두운 화면 모두 흰 종이) */
.tcw{display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);gap:14px;align-items:stretch;margin:2px 0 6px}
.tcat{align-self:center;font-family:var(--mono);font-size:1.5rem;font-weight:700;color:var(--muted)}
.tcd{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.08fr);grid-template-rows:108px auto;min-width:0;border:5px solid #fff;border-radius:8px;outline:1px solid #8d938e;overflow:hidden;background:linear-gradient(112deg,var(--tt) 0 45%,var(--t2) 45.2% 47.6%,#fff 47.8%) 0 0/100% 108px no-repeat,var(--tc)}
.tcl{grid-area:1/1;place-self:center;width:72px;height:72px;background-size:contain;background-repeat:no-repeat;background-position:50% 50%}
.tcp{grid-area:1/2;place-self:center;display:grid;justify-items:center;align-content:center;gap:3px;box-sizing:border-box;width:178px;max-width:100%;height:96px;color:var(--tc)}
.tcp small{font-size:.74rem;font-weight:600;line-height:1.2;color:#3d423e}
.tcp b{font-family:var(--mono);font-size:3.1rem;font-weight:800;line-height:1}
.tcd.mine .tcp{background:%%PICK%% 50% 50%/100% 100% no-repeat}
.tcn{grid-area:2/1/3/3;display:flex;flex-wrap:wrap;align-items:center;gap:2px 9px;padding:9px 14px 11px;border-top:3px solid var(--t2);color:#fff;line-height:1.35}
.tcn b{font-size:1.12rem;font-weight:700}.tcn small{font-size:.88rem;font-weight:500}
.tcn .ha,.tcn .ha.h{margin:0;border-color:rgba(255,255,255,.78);color:#fff}
"""

# 핸드폰(폭 640px 이하) — board_phone · board_field 의 핸드폰 규칙 뒤에 붙는다
PHONE_CSS = """
@media (max-width:640px){
.tcw{display:none}
table.cmp>tbody>tr[data-g]>td:first-child:has(>div.tcm){display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px;align-items:stretch}
table.cmp>tbody>tr[data-g]>td>div.tcm{display:grid;grid-template-columns:auto minmax(0,1fr) minmax(0,1.15fr);grid-template-rows:58px auto auto;align-items:center;min-width:0;border:3px solid #fff;border-radius:6px;outline:1px solid #8d938e;overflow:hidden;color:#fff;background:linear-gradient(112deg,var(--tt) 0 44%,var(--t2) 44.4% 47.4%,#fff 47.8%) 0 0/100% 58px no-repeat,var(--tc)}
table.cmp>tbody>tr[data-g]>td>div.tcm>.mini{grid-area:1/1/2/3;place-self:center;width:42px;height:42px}
table.cmp>tbody>tr[data-g]>td>div.tcm[data-p]::after{content:attr(data-p);grid-area:1/3;place-self:center;display:grid;place-items:center;box-sizing:border-box;width:calc(100% - 2px);height:46px;font-family:var(--mono);font-size:1.42rem;font-weight:800;line-height:1;color:var(--tc)}
table.cmp>tbody>tr[data-g]>td>div.tcm.mine[data-p]::after{background:%%PICK%% 50% 50%/100% 100% no-repeat}
table.cmp>tbody>tr[data-g]>td>div.tcm>.tn{grid-area:2/1/3/4;align-self:stretch;padding:6px 8px 0;border-top:3px solid var(--t2);font-weight:700;line-height:1.25}
table.cmp>tbody>tr[data-g]>td>div.tcm>.ha{grid-area:3/1;margin:4px 0 7px 8px;border-color:rgba(255,255,255,.78);color:#fff}
table.cmp>tbody>tr[data-g]>td>div.tcm>small.muted{grid-area:3/2/4/4;padding:4px 8px 7px 7px;color:#fff;font-size:.86rem}
}
"""
CSS, PHONE_CSS = (x.replace("%%PICK%%", _uri(_PICK)) for x in (CSS, PHONE_CSS))

LEGEND = ('<div><b>팀 카드</b>(16주차~) — 표 줄을 눌러 펼치면 맨 위에 두 팀 카드가 나와요(핸드폰은 경기마다 카드 머리가 팀 카드). 왼쪽 = 원정 · 오른쪽 = 홈 · '
          '카드 안 큰 숫자 = 발행 예측 이길 확률(발행 전이면 시장 값 — 아래 「이길 확률」 막대의 같은 줄과 같은 값) · 파란 동그라미 = 예측 승자.</div>')

_BAR = re.compile(r'<span class="g3b" role="img" aria-label="([^"]*?) ([A-Z]+) (\d+)% · ([A-Z]+) (\d+)%"><i style="width:[\d.]+%;background-color:var\(--hx([12])\)">')
_XROW = r'</tr>\s*<tr class="xrow" data-x="%s"[^>]*><td colspan="\d+"><div class="xbody">'
_NAME = re.compile(r'<span class="tn">(.*?)</span> <small class="muted">(.*?)</small>')
_AWAY, _HOME = '<div><span class="ha">원정</span>', '<div><span class="ha h">홈</span>'
END = "<!--/tc-->"


def _game(part):
    """경기 한 덩어리(표 줄 + 그 펼침): 두 팀 줄에 카드 속성을 달고, 펼침 맨 위에 카드 두 장을 넣는다. 모양이 다르면 그대로 돌려준다."""
    m = re.match(r'<tr data-g="(([A-Z]+)@([A-Z]+))"', part)
    i = part.find("</tr>")
    if not m or i < 0:
        return part
    gk, A, H = m.groups()
    row, rest = part[:i], part[i:]
    names = _NAME.findall(row)
    if len(names) != 2 or _AWAY not in row or _HOME not in row:
        return part
    x = re.match(_XROW % re.escape(gk), rest)
    bars = [b for b in _BAR.findall(rest) if b[1] == A and b[3] == H] if x else []
    bar = next((b for b in bars if b[0].startswith("발행")), bars[0] if bars else None)
    pa, ph, pick, cap = "", "", "", ""
    if bar:
        pa, ph, pick = bar[2] + "%", bar[4] + "%", (A if bar[5] == "1" else H)
        cap = "발행 예측" + bar[0][2:] if bar[0].startswith("발행") else bar[0]

    def cls(t):
        return "tcm mine" if t == pick else "tcm"

    def dp(p):
        return f' data-p="{p}"' if p else ""
    row = row.replace(_AWAY, f'<div class="{cls(A)}"{_vars(A)}{dp(pa)}><span class="ha">원정</span>', 1)
    row = row.replace(_HOME, f'<div class="{cls(H)}"{_vars(H)}{dp(ph)}><span class="ha h">홈</span>', 1)
    if not x:
        return row + rest

    def card(t, nm, p, home):
        num = f'<span class="tcp"><small>{cap}</small><b>{p}</b></span>' if p else ""
        return (f'<div class="tcd{" mine" if t == pick else ""}"{_vars(t)}><span class="tcl lg-{t}" role="img" aria-label="{t}"></span>{num}'
                f'<span class="tcn"><span class="ha{" h" if home else ""}">{"홈" if home else "원정"}</span><b>{nm[0]}</b> <small>{nm[1]}</small></span></div>')
    cards = ('<div class="tcw" role="group" aria-label="팀 카드">' + card(A, names[0], pa, False) + '<span class="tcat">@</span>' + card(H, names[1], ph, True) + "</div>" + END)
    return row + rest[:x.end()] + cards + rest[x.end():]


def finish(page):
    """만들어진 보드에 팀 카드를 입힌다 — 표 줄·펼침의 글자는 그대로 두고 속성과 카드 블록만 더한다."""
    parts = re.split(r'(?=<tr data-g=")', page)
    return parts[0] + "".join(_game(p) for p in parts[1:])

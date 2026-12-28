# -*- coding: utf-8 -*-
"""board_match.py — NFL 보드 「맞대결」 스타일(2026-12-28 Paul 「스타일도 업그레이드해줘봐」 · 16주차~ · 겉모습만).

경기장 스타일 + 팀 카드 위에 맨 끝으로 얹는다 — 값·문구·표 칸은 그대로 두고 모양만 바꾼다.
  · 「축 비교」 표 → 양방향 막대: 왼쪽 원정 · 오른쪽 홈 · 가운데에서 바깥으로 0~100 · 짧은 눈금 = 50(리그 평균) · 앞선 쪽만 색(파랑 = 이길 팀으로 본 팀 · 주황 = 상대)
  · 「선수 프롭」 = 넘길 값을 크게 · 점선 눈금 제목 → 가는 줄 · 상자 속 상자 테두리 제거
  · 지켜보기가 끝난 「공격 색 허용률 차」 문단은 맨 위에서 「숫자 자세히」 접힘 안으로(글자 그대로)
top_board.axis_html 의 표(항목 | 원정 | 홈 | 어느 쪽)를 읽는다 — 항목 수는 몇 개든 된다. 모양이 다르면 표를 그대로 둔다. 되돌리기: ON = False."""
import re

ON = True
FROM_WEEK = 16


def on(week):
    return ON and week >= FROM_WEEK


CSS = """
<style id="match">
/* 12/28 Paul 「스타일도 업그레이드해줘봐」 — 맞대결 스타일(board_match.py · 겉모습만) */
:root{--track:#e4e7e3;--off:#8d938e}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--track:#2c302d;--off:#7e8580}}
:root[data-theme="dark"]{--track:#2c302d;--off:#7e8580}
/* 제목 — 점선 눈금 대신 가는 줄 */
h2{padding-bottom:0;background:none}
.headline{border:0;padding:2px 0}
.bth{padding-bottom:7px;background:none;border-bottom:1.5px solid var(--rule);font-size:1.02rem}
.bth .muted{font-size:.8rem;font-weight:400}
/* 상자 속 상자 없애기 */
table.cmp tr.xrow>td{background:var(--panel)}
.xbody{gap:22px;padding:18px 16px 26px}.xbody>.bth{margin:10px 0 -16px}
.xbody>.bt,.xbody>.bkw,.xbody>.hexw,.xbody>.rcw,.xbody>.pred{border:0;background:none;padding-left:0;padding-right:0}
.axp .bt{padding:0;border:0;background:none}
/* 팀 카드 — 흰 테두리 없이 둥글게 */
.tcw{gap:12px;margin:0}.tcd{border:0;outline:0;border-radius:14px}
/* 두 칸 */
.axp{grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:26px 44px;margin:6px 0 4px}
.axp.one{grid-template-columns:minmax(0,1fr)}
.axp .axs{margin:10px 0 6px;font-size:.92rem;color:var(--muted)}.axp .axc{margin:10px 0 0}
/* 축 비교 = 양방향 막대 */
.bfh{display:flex;justify-content:space-between;padding:4px 0 7px;border-bottom:1px solid var(--line);font-size:.98rem}
.bfb{display:grid;grid-template-columns:46px minmax(0,1fr) 46px;gap:0 12px;align-items:center}
.bfr{padding:11px 0 12px;border-bottom:1px solid var(--line)}.bfr:last-child{border-bottom:0}
.bft{display:flex;flex-wrap:wrap;gap:1px 9px;align-items:baseline;margin-bottom:5px}.bft b{font-size:.98rem}
.bft .sub2{display:inline;font-size:.8rem;color:var(--muted)}.bft em{margin-left:auto;font-style:normal;font-size:.88rem;font-weight:600;color:var(--muted);white-space:nowrap}
.bfv{font-family:var(--mono);font-size:1.42rem;font-weight:600;line-height:1;color:var(--muted);font-variant-numeric:tabular-nums}.bfv:last-child{text-align:right}
.bfv.up,.bfv.up .better{font-weight:800;color:var(--ink)}
.bf{position:relative;display:grid;grid-template-columns:1fr 1fr;gap:4px;height:14px}
.bf span{position:relative;display:block;background:var(--track)}.bf span:first-child{border-radius:3px 0 0 3px}.bf span:last-child{border-radius:0 3px 3px 0}
.bf i{position:absolute;top:0;bottom:0;width:var(--v);background:var(--off)}
.bf span:first-child i{right:0;border-radius:3px 0 0 3px}.bf span:last-child i{left:0;border-radius:0 3px 3px 0}
.bf span::after{content:"";position:absolute;left:50%;top:-3px;bottom:-3px;width:1.5px;margin-left:-.75px;background:var(--panel);box-shadow:0 0 0 .5px var(--off)}
.bf i.pk{background:var(--hx1)}.bf i.op{background:var(--hx2)}
/* 선수 프롭 */
.axp .obt table{font-size:.9rem}.axp .obt th{padding:4px 6px 7px;border-bottom:1px solid var(--line);color:var(--muted);font-weight:600;vertical-align:bottom}
.axp .obt td{padding:9px 6px;vertical-align:baseline}.axp .obt tr:last-child td{border-bottom:0}
.axp .obt td:nth-child(3) .nb{font-family:var(--mono);font-size:1.24rem;font-weight:700}
.axp .obt td:nth-child(4){font-family:var(--mono);font-size:1.05rem;font-weight:600}
.axp .obt td:nth-child(5) .nb{font-size:.92rem}
@media (max-width:980px){.axp{grid-template-columns:minmax(0,1fr)}}
</style>
"""

PHONE_CSS = """
<style id="match-phone">
@media (max-width:640px){
.xbody{gap:20px;padding:12px 4px 20px}
.bft .sub2{order:3;flex-basis:100%}
.axp .obt tr{padding:11px 0 10px}.axp .obt td{padding:2px 14px 2px 0;vertical-align:baseline}
table.cmp>tbody>tr[data-g]>td>div.tcm{border:0;outline:0;border-radius:10px}
}
</style>
"""

_ROW = re.compile(r'<tr><td><b>(.*?)</b><span class="sub2">(.*?)</span></td><td class="n">(.*?)</td><td class="n">(.*?)</td><td class="w">(.*?)</td></tr>', re.S)


def _axis(m):
    """축 비교 표 하나 → 양방향 막대. 칸 글자는 그대로 쓴다. 한 줄이라도 못 읽으면 표를 그대로 둔다."""
    head, body = m.group(2), m.group(3)
    th = re.findall(r"<th[^>]*>(.*?)</th>", head, flags=re.S)
    rows = _ROW.findall(body)
    txt = lambda x: re.sub(r"<[^>]+>", "", x).strip()
    if len(th) != 4 or not rows or len(rows) != body.count("<tr>"):
        return m.group(0)
    pk = [("pkw" in x) for x in th[1:3]]
    out = f'<div class="bfh"><span>{th[1]}</span><span>{th[2]}</span></div>'
    for nm, sub, a, h, w in rows:
        try:
            va, vh = float(txt(a)), float(txt(h))
        except ValueError:
            return m.group(0)
        if not (0 <= va <= 100 and 0 <= vh <= 100):
            return m.group(0)
        ca = ("pk" if pk[0] else "op") if va > vh else ""
        ch = ("pk" if pk[1] else "op") if vh > va else ""
        bar = "".join('<span><i' + (f' class="{c}"' if c else "") + f' style="--v:{v:g}%"></i></span>' for c, v in ((ca, va), (ch, vh)))
        out += (f'<div class="bfr"><div class="bft"><b>{nm}</b><span class="sub2">{sub}</span><em>{w}</em></div>'
                f'<div class="bfb"><span class="bfv{" up" if ca else ""}">{a}</span><span class="bf" aria-hidden="true">{bar}</span><span class="bfv{" up" if ch else ""}">{h}</span></div></div>')
    return m.group(1) + f'<div class="bfw">{out}</div>'


_AXT = re.compile(r'(<div class="bth">축 비교 (?:(?!<table>).)*?)<div class="bt"><table><thead><tr>(.*?)</tr></thead><tbody>(.*?)</tbody></table></div>', re.S)
_SACK = re.compile(r'\n?[ ]*<div class="muted" style="margin:8px 0 0">(공격 색 허용률 차(?:(?!</div>).)*?지켜보기 종료(?:(?!</div>).)*)</div>', re.S)


LEGEND = ('<div><b>축 비교 막대</b> — 왼쪽 = 원정 · 오른쪽 = 홈. 가운데에서 바깥으로 0 → 100 이고, 짧은 눈금이 50(리그 평균)이에요. 그 항목에서 앞선 쪽만 색이 있어요: '
          '파랑 = 이길 팀으로 본 팀 · 주황 = 상대.</div>')
_LEG = re.compile(r"<div><b>축 비교 · 선수 프롭</b>.*?</div>", re.S)


def finish(page):
    """팀 카드 · 전체 경기 표까지 다 입힌 보드 맨 끝에 얹는다."""
    page = _AXT.sub(_axis, page)
    m, at = _SACK.search(page), page.find('<details class="more"><summary>숫자 자세히</summary>')
    if m and at > m.end():      # 끝난 지켜보기 문단은 맨 위 자리를 비워 준다
        k = at + len('<details class="more"><summary>숫자 자세히</summary>')
        page = page[:m.start()] + page[m.end():k] + f"\n    <p>{m.group(1)}</p>" + page[k:]
    page = _LEG.sub(lambda x: x.group(0) + "\n    " + LEGEND, page, count=1)
    return page.replace('<div class="wrap">', CSS + PHONE_CSS + '<div class="wrap">', 1)


HUB_CSS = """
/* 12/28 Paul 「스타일도 업그레이드해줘봐」 — 허브 제목 점선 눈금 제거 · 최신 주차 줄 모서리 둥글게 */
h2{padding-bottom:0;background:none}
a.latest{border-radius:14px}
"""


if __name__ == "__main__":
    import sys
    s = open(sys.argv[1], encoding="utf-8").read()
    open(sys.argv[2], "w", encoding="utf-8", newline="").write(finish(s))
    print("ok", len(s))

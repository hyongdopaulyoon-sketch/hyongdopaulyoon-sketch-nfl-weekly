# -*- coding: utf-8 -*-
"""board_match.py — NFL 보드 「맞대결」 스타일(2026-12-28 Paul 「스타일도 업그레이드해줘봐」 · 16주차~ · 겉모습만).

경기장 스타일 + 팀 카드 위에 맨 끝으로 얹는다 — 값·문구·표 칸은 그대로 두고 모양만 바꾼다.
  · 「축 비교」 표 → 양방향 막대: 왼쪽 원정 · 오른쪽 홈 · 가운데에서 바깥으로 0~100 · 짧은 눈금 = 50(리그 평균) · 앞선 쪽만 색(파랑 = 이길 팀으로 본 팀 · 주황 = 상대)
  · 「선수 프롭」 = 넘길 값을 크게 · 점선 눈금 제목 → 가는 줄 · 상자 속 상자 테두리 제거
  · 경기 줄 · 접힘 칸 = 오른쪽 「펼치기 ▾ / 접기 ▴」 단추 · 펼친 경기는 노란 테두리 + 위아래 간격 + 맨 아래 접기 단추 · 안쪽 칸은 진한 머리 줄 + 왼쪽 굵은 줄(12/28 Paul 「드롭다운 클릭하면 밑에랑 위에 구분가게 나눠야지」)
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
/* 축 비교 = 양방향 막대 · 이름 줄 = 이름 | 작은 글 | 어느 쪽(오른쪽 고정 — 작은 글이 길어도 다음 줄로 밀리지 않는다 · 12/28) · 작은 글은 띄어쓰기에서만 접힌다 */
.bfh{display:flex;justify-content:space-between;padding:4px 0 7px;border-bottom:1px solid var(--line);font-size:.98rem}
.bfb{display:grid;grid-template-columns:46px minmax(0,1fr) 46px;gap:0 12px;align-items:center}
.bfr{padding:11px 0 12px;border-bottom:1px solid var(--line)}.bfr:last-child{border-bottom:0}
.bft{display:grid;grid-template-columns:auto minmax(0,1fr) auto;gap:1px 9px;align-items:baseline;margin-bottom:5px}.bft b{grid-column:1;grid-row:1;font-size:.98rem}
.bft .sub2{grid-column:2;display:block;font-size:.8rem;color:var(--muted);word-break:keep-all;overflow-wrap:anywhere;text-wrap:balance}.bft em{grid-column:3;grid-row:1;font-style:normal;font-size:.88rem;font-weight:600;color:var(--muted);white-space:nowrap}
.bfv{font-family:var(--mono);font-size:1.42rem;font-weight:600;line-height:1;color:var(--muted);font-variant-numeric:tabular-nums}.bfv:last-child{text-align:right}
.bfv.up,.bfv.up .better{font-weight:800;color:var(--ink)}
.bf{position:relative;display:grid;grid-template-columns:1fr 1fr;gap:4px;height:14px}
.bf span{position:relative;display:block;background:var(--track)}.bf span:first-child{border-radius:3px 0 0 3px}.bf span:last-child{border-radius:0 3px 3px 0}
.bf i{position:absolute;top:0;bottom:0;width:var(--v);background:var(--off)}
.bf span:first-child i{right:0;border-radius:3px 0 0 3px}.bf span:last-child i{left:0;border-radius:0 3px 3px 0}
.bf span::after{content:"";position:absolute;left:50%;top:-3px;bottom:-3px;width:1.5px;margin-left:-.75px;background:var(--panel);box-shadow:0 0 0 .5px var(--off)}
.bf i.pk{background:var(--hx1)}.bf i.op{background:var(--hx2)}
/* 찬성 · 반대(축 칸 안 · 12/30 Paul 「보드에 축나오는곳에 반대 찬성의견에 들어가도록」) */
.pcs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0 26px;margin:20px 0 14px}
.pcb{min-width:0;padding-top:9px;border-top:4px solid var(--hx2)}.pcb.for{border-top-color:var(--hx1)}
.pch{display:block;font-size:1.04rem;font-weight:700}.pch small{margin-left:6px;font-size:.82rem;font-weight:400;color:var(--muted)}
.pcb ul{margin:5px 0 0;padding:0;list-style:none}.pcb li{margin:0;padding:8px 0;border-bottom:1px solid var(--line);font-size:.94rem;line-height:1.45;word-break:keep-all;overflow-wrap:anywhere}.pcb li:last-child{border-bottom:0}
.pcb li b{font-weight:700}.pcb li small{display:block;margin-top:2px;font-size:.84rem;line-height:1.5;color:var(--muted)}
.pcs>.pcn{grid-column:1/-1;margin:6px 0 0;font-size:.82rem;line-height:1.55;color:var(--muted)}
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
.bft .sub2{grid-column:1/-1;grid-row:2}
.axp .obt tr{padding:11px 0 10px}.axp .obt td{padding:2px 14px 2px 0;vertical-align:baseline}
table.cmp>tbody>tr[data-g]>td>div.tcm{border:0;outline:0;border-radius:10px}
}
</style>
"""

OPEN_CSS = """
<style id="match-open">
/* 12/28 Paul 「드롭다운 클릭하면 밑에랑 위에 구분가게 나눠야지 혜깔리잖아 뭘누르는지랑 눌럿는지랑」 「밑에설명에서도 마찮가지」 「색으로 차이를주면될듯」 — 회색 단추 = 접힘 · 노랑 = 펼친 곳 */
:root{--op:#ffd640;--opb:#fdeeb0;--ops:#fffcf0}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--opb:#433b14;--ops:#1f1f17}}
:root[data-theme="dark"]{--opb:#433b14;--ops:#1f1f17}
/* 누르는 곳 = 오른쪽 단추 */
details>summary{position:relative;list-style:none;cursor:pointer;padding-right:92px!important}
details>summary::-webkit-details-marker{display:none}
details>summary::after,table.cmp>tbody>tr[data-g]>td:is(:nth-child(5),:last-child)::after,table.cmp>tbody>tr[data-g]::after{padding:4px 10px;border-radius:4px;background:var(--track);color:var(--ink);font-family:var(--body);font-size:.8rem;font-weight:600;line-height:1.35;letter-spacing:0;white-space:nowrap}
details>summary::after{content:"펼치기 ▾";position:absolute;right:0;top:50%;transform:translateY(-50%)}
details[open]>summary::after{content:"접기 ▴"}
details[open]>summary::after,table.cmp>tbody>tr[data-g].open>td:is(:nth-child(5),:last-child)::after,table.cmp>tbody>tr[data-g].open::after{background:var(--op);color:#111211}
@media (hover:hover){details>summary:hover::after,table.cmp>tbody>tr[data-g]:hover>td:is(:nth-child(5),:last-child)::after{box-shadow:0 0 0 2px var(--off)}}
table.cmp>tbody>tr[data-g]:focus-visible{outline:2px solid var(--acc2);outline-offset:-2px}
/* 접힌 안쪽 칸은 모두 같은 모양 = 위 가는 줄 + 제목 + 단추 */
details>summary{padding-top:9px!important;padding-bottom:9px!important}
.xbody .wdb{padding:0;border:0;background:none}
.xbody details.bkd,.xbody .wdb>details,.xbody details.ptd,.xbody details.prevv{margin:0;padding:0;border:0;border-top:1px solid var(--line)}
.xbody details>summary{font-size:.92rem;color:var(--ink)}
/* 안쪽 칸을 펼치면 = 진한 머리 줄 + 왼쪽 굵은 줄이 내용 끝까지 */
.wrap details[open]{margin:10px 0 22px;padding:0 12px 14px 16px;border:0;border-bottom:2px solid var(--op);--panel:var(--ops);background:var(--ops);box-shadow:inset 4px 0 0 var(--op)}
.wrap details[open]>summary{margin:0 -12px 12px -16px;padding-left:16px!important;padding-right:106px!important;background:var(--opb);box-shadow:inset 4px 0 0 var(--op);color:var(--ink);font-weight:700}
.wrap details[open]>summary::after{right:12px}
.wrap details.pubd[open] .md{padding-left:0;padding-right:0}
.cls{display:block;box-sizing:border-box;border:0;background:var(--opb);color:var(--ink);font-family:var(--body);font-size:.95rem;font-weight:700;text-align:center;cursor:pointer}
@media (hover:hover){.cls:hover{text-decoration:underline;text-underline-offset:4px}}
.cls:focus-visible{outline:2px solid var(--acc2);outline-offset:-4px}
/* 경기 줄(컴퓨터 표) */
@media (min-width:641px){
table.cmp>tbody>tr[data-g]>td:nth-child(5)::after{content:"펼치기 ▾";display:block;width:max-content;margin-top:5px}
table.cmp>tbody>tr[data-g].open>td:nth-child(5)::after{content:"접기 ▴"}
table.cmp>tbody>tr.open{background:var(--opb)}
/* 14px 밀고 -10px 넓힘 = 4px 줄 하나만 — 칸 경계에 가는 세로 실선이 비치지 않는다 */
table.cmp>tbody>tr.open>td{background:none;box-shadow:inset 0 14px 0 -10px var(--op)}
table.cmp>tbody>tr.open>td:first-child{box-shadow:inset 14px 0 0 -10px var(--op),inset 0 14px 0 -10px var(--op)}
table.cmp>tbody>tr.open>td:last-child{box-shadow:inset -14px 0 0 -10px var(--op),inset 0 14px 0 -10px var(--op)}
table.cmp>tbody>tr.xrow>td{box-shadow:inset 4px 0 0 var(--op),inset -4px 0 0 var(--op),inset 0 -4px 0 var(--op)}
table.cmp>tbody>tr.xrow+tr[data-g].open>td,table.cmp>tbody>tr.xrow:not([hidden])+tr[data-g]>td{border-top:26px solid var(--bg)}
table.cmp>tbody>tr.xrow:not([hidden])+tr[data-g]:not(.open)>td{box-shadow:inset 0 1px 0 var(--off)}
.cls{width:calc(100% - 8px);margin:0 4px 4px;padding:15px}
}
%%SIDE%%
/* 경기 카드(핸드폰) */
@media (max-width:640px){
table.cmp>tbody>tr[data-g]::after{content:"펼치기 ▾";grid-column:1/-1;margin-top:4px;padding:10px;text-align:center;font-size:.92rem}
table.cmp>tbody>tr[data-g].open::after{content:"접기 ▴"}
table.cmp>tbody>tr[data-g].open{margin-top:8px;border:3px solid var(--op);border-bottom:0;background:var(--opb)}
table.cmp>tbody>tr.xrow>td{border:3px solid var(--op);border-top:0}
table.cmp>tbody>tr.xrow:not([hidden]){margin-bottom:18px}
.wrap details[open]{padding-left:12px;padding-right:8px}.wrap details[open]>summary{margin-left:-12px;margin-right:-8px;padding-left:12px!important;padding-right:98px!important}.wrap details[open]>summary::after{right:8px}
.cls{width:100%;padding:15px}
}
</style>
"""

# 컴퓨터 표의 단추 자리 — 발행 예측 칸 글 아래가 기본(폭·줄 높이가 늘지 않는 자리), 자리가 남는 폭(열 11개 = 1400px~ · 스프레드 픽 칸이 빠진 17주차~ 열 10개 = 1240px~)에서는 결과 칸 오른쪽 끝
_SIDE = """@media (min-width:%dpx){
%s>tbody>tr[data-g]>td:nth-child(5)::after{content:none!important}
%s>tbody>tr[data-g]>td:last-child{position:relative;padding-right:66px}
%s>tbody>tr[data-g]>td:last-child::after{content:"펼치기\\A ▾";position:absolute;right:8px;top:50%%;margin:0;padding:5px 7px 4px;transform:translateY(-50%%);text-align:center;line-height:1.2;white-space:pre}
%s>tbody>tr[data-g].open>td:last-child::after{content:"접기\\A ▴";padding:5px 13px 4px}
}"""
OPEN_CSS = OPEN_CSS.replace("%%SIDE%%", "\n".join(_SIDE % (w, t, t, t, t) for w, t in ((1400, "table.cmp"), (1240, "table.cmp:not(:has(>tbody>tr[data-g]>td:nth-child(11)))"))))

# 펼친 경기 맨 아래 「접기」 단추(글이 길어 위 줄이 안 보일 때 그 자리에서 접고 그 경기 줄로 돌아간다) · 키보드로도 펼치기
SCRIPT = """
<script>
(function(){
  function add(){
    [].forEach.call(document.querySelectorAll('table.cmp>tbody>tr[data-g]'),function(r){
      var g=r.getAttribute('data-g'),x=document.querySelector('tr.xrow[data-x="'+g+'"]'),b;if(!x)return;
      function st(){r.setAttribute('aria-expanded',x.hidden?'false':'true')}
      r.tabIndex=0;st();
      r.addEventListener('click',function(){setTimeout(st,0)});
      r.addEventListener('keydown',function(e){if(e.target===r&&(e.key==='Enter'||e.key===' ')){e.preventDefault();r.click()}});
      b=document.createElement('button');b.type='button';b.className='cls';b.textContent=g.replace('@',' @ ')+' 접기 ▴';
      b.addEventListener('click',function(){r.click();r.scrollIntoView({block:'nearest'})});
      x.cells[0].appendChild(b);
    });
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',add);else add();
})();
</script>
"""

_SUM = re.compile(r"(<summary[^>]*>)(.*?)(?=</summary>)", re.S)


def _summary(m):
    """접힘 칸 제목의 「(눌러서 펼치기)」 「펼치기 —」 를 뺀다 — 펼친 뒤에도 남아 눌렀는지 헷갈린다. 오른쪽 단추가 대신 말한다."""
    t = re.sub(r'\s*(?:<span class="muted">\(눌러서 펼치기\)</span>|\(눌러서 펼치기\))', "", m.group(2))
    return m.group(1) + re.sub(r"((?:선수|수비) 표) 펼치기 — ", r"\1 — ", t)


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
    page = _SUM.sub(_summary, page)
    return page.replace('<div class="wrap">', CSS + PHONE_CSS + OPEN_CSS + '<div class="wrap">', 1) + SCRIPT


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

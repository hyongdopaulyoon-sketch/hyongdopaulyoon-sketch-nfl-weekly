# -*- coding: utf-8 -*-
"""board3d.py — NFL 보드 3D 화(2026-12-24 Paul 「보드 3d화해주고 업그레이드시켜줘」 · 수정 세션 경유 · 16주차~).

입체는 그림과 판(카드)에만 — 숫자·표는 평면 그대로(11/15 Paul 「눈만 부시고 심플리파이」 이력 · 표 칸 배경 색 금지 유지).
  ① 육각형: 기울인 바닥 + 두께(층) + 그림자 · 마우스를 대면 거의 평평하게 펴지고 마우스 쪽으로 살짝 기울어짐
  ② 최근 10경기 막대: 3D 기둥(앞면·윗면·옆면) — recent_chart.team_svg(d3=True)
  ③ 예측 확률 입체 게이지(원통 막대) — 시장 · 발행 · 우리 모델, 왼쪽 원정 / 오른쪽 홈, 숫자는 막대 밖 글자
  ④ 판(카드)에 층·그림자 — 주차 표 틀 · 펼침 안 표·그림 상자 · 위쪽 숫자 칩 · 제목 글자 두께
  ⑤ 마우스를 대거나 누르면 살짝 기울어지는 반응(그림·칩만 · 표는 안 움직임 · 핸드폰은 누르는 동안만 · 「동작 줄이기」 설정이면 꺼짐)
지난 주차 보드는 재생성하지 않는다(FROM_WEEK)."""
import html, re

FROM_WEEK = 16
esc = html.escape


def on(week):
    try:
        return int(week) >= FROM_WEEK
    except (TypeError, ValueError):
        return False


CSS = """
/* 12/24 Paul 「보드 3d화」 — 입체는 그림·판에만, 숫자·표는 평면 */
:root{--hl:rgba(255,255,255,.8);--sh:rgba(16,24,40,.18);--sh2:rgba(16,24,40,.30)}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--hl:rgba(255,255,255,.06);--sh:rgba(0,0,0,.45);--sh2:rgba(0,0,0,.6)}}
:root[data-theme="dark"]{--hl:rgba(255,255,255,.06);--sh:rgba(0,0,0,.45);--sh2:rgba(0,0,0,.6)}
h1{text-shadow:0 1px 0 color-mix(in srgb,var(--ink) 22%,transparent),0 2px 0 color-mix(in srgb,var(--ink) 14%,transparent),0 3px 0 color-mix(in srgb,var(--ink) 9%,transparent),0 8px 14px var(--sh)}
.stat{border-radius:12px;background-image:linear-gradient(180deg,var(--panel),var(--soft));box-shadow:inset 0 1px 0 var(--hl),0 3px 0 var(--line),0 10px 18px -8px var(--sh2)}
.tblwrap{border-radius:12px;box-shadow:inset 0 1px 0 var(--hl),0 3px 0 var(--line),0 18px 34px -18px var(--sh2)}
.headline,.legend,details.more,details.pubd{border-radius:10px;box-shadow:inset 0 1px 0 var(--hl),0 2px 0 var(--line),0 10px 20px -12px var(--sh)}
.xbody>.bt,.xbody>.hexw,.xbody>.rcw,.xbody>.bkw,.xbody .md>.cat{border-radius:10px;background:var(--panel);border:1px solid var(--line);box-shadow:inset 0 1px 0 var(--hl),0 2px 0 var(--line),0 12px 22px -14px var(--sh2)}
.xbody>.bt{padding:2px 8px}.xbody>.hexw{padding:10px 12px}.xbody>.rcw{padding:8px 10px}.xbody>.bkw{padding:4px 10px 6px}
.xbody>.pred{border-radius:10px;border:1px solid var(--line);box-shadow:inset 0 1px 0 var(--hl),0 2px 0 var(--line),0 12px 22px -14px var(--sh2)}
.hexc{--bx:22deg;perspective:760px}
.hexc:hover{--bx:6deg}
.hexg.h3{transform:rotateX(calc(var(--bx) + var(--rx,0deg))) rotateY(var(--ry,0deg));transform-origin:50% 62%;transition:transform .35s ease;overflow:visible}
.hexg.h3 .hsx{fill-opacity:.05;stroke-opacity:.30;stroke-width:1.1;stroke-linejoin:round}
.hexg.h3 .hsr{fill-opacity:.22;filter:drop-shadow(0 5px 4px var(--sh2))}
.hexg.h3 .hdot{filter:drop-shadow(0 2px 1px var(--sh2))}
.hexg.h3 .hfl{fill:var(--soft);stroke:none}
.hcap3{font-size:.72rem;color:var(--muted);text-align:center;margin-top:2px}
.g3{display:grid;grid-template-columns:max-content max-content minmax(60px,1fr) max-content;gap:6px 8px;align-items:center;margin:8px 0 2px;font-size:.84rem}
.g3r{display:contents}
.g3l{color:var(--muted);font-weight:600}
.g3a,.g3h{font-family:var(--mono);font-variant-numeric:tabular-nums;white-space:nowrap}
.g3b{display:flex;height:14px;border-radius:7px;overflow:hidden;background:var(--line);box-shadow:inset 0 2px 3px var(--sh2),0 1px 0 var(--hl)}
.g3r.main .g3b{height:20px;border-radius:10px}
.g3b i{display:block;height:100%;background-image:linear-gradient(180deg,rgba(255,255,255,.62) 0%,rgba(255,255,255,.16) 34%,rgba(255,255,255,0) 52%,rgba(0,0,0,.24) 100%)}
.g3b i+i{box-shadow:inset 2px 0 0 var(--panel)}
.g3cap{grid-column:1/-1;font-size:.72rem;color:var(--muted)}
.rcs.d3 .rcw-s{fill:color-mix(in srgb,var(--ok) 62%,#000)}.rcs.d3 .rcw-t{fill:color-mix(in srgb,var(--ok) 62%,#fff)}
.rcs.d3 .rcl-s{fill:color-mix(in srgb,var(--bad) 62%,#000)}.rcs.d3 .rcl-t{fill:color-mix(in srgb,var(--bad) 62%,#fff)}
.rcs.d3 .rcfl{fill:var(--line);fill-opacity:.55}
.rcs.d3 .rcsh{fill:url(#rc3shine)}
.tilt3{transform:perspective(900px) rotateX(var(--rx,0deg)) rotateY(var(--ry,0deg));transition:transform .25s ease}
@media (prefers-reduced-motion: reduce){.tilt3,.hexg.h3{transition:none}}
"""

# 앞면 광택(위 밝게 → 아래 어둡게) — 페이지에 한 번
DEFS = ('<svg width="0" height="0" style="position:absolute" aria-hidden="true" focusable="false"><defs>'
        '<linearGradient id="rc3shine" x1="0" y1="0" x2="1" y2="0">'
        '<stop offset="0" stop-color="#fff" stop-opacity=".30"/><stop offset=".45" stop-color="#fff" stop-opacity=".06"/>'
        '<stop offset="1" stop-color="#000" stop-opacity=".18"/></linearGradient></defs></svg>')

JS = """
<script>
(function(){
  if(window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)').matches)return;
  function tilt(el,e){
    var r=el.getBoundingClientRect(),x=(e.clientX-r.left)/r.width-.5,y=(e.clientY-r.top)/r.height-.5,m=parseFloat(el.dataset.tm||'5');
    el.style.setProperty('--ry',(x*m*1.4).toFixed(2)+'deg');el.style.setProperty('--rx',(-y*m).toFixed(2)+'deg');
  }
  function flat(el){el.style.setProperty('--ry','0deg');el.style.setProperty('--rx','0deg');}
  function bind(el){
    el.addEventListener('pointermove',function(e){if(e.pointerType==='mouse')tilt(el,e);});
    el.addEventListener('pointerleave',function(e){if(e.pointerType==='mouse')flat(el);});
    /* 핸드폰(12/24 「핸드폰용」): 누르는 동안 살짝 기울고, 손을 떼거나 화면을 밀면 돌아온다 */
    el.addEventListener('pointerdown',function(e){if(e.pointerType!=='mouse'){clearTimeout(el._t);tilt(el,e);}});
    ['pointerup','pointercancel'].forEach(function(k){el.addEventListener(k,function(e){if(e.pointerType!=='mouse'){clearTimeout(el._t);el._t=setTimeout(function(){flat(el);},280);}});});
  }
  [].forEach.call(document.querySelectorAll('.tilt,.tilt3'),bind);
})();
</script>"""

_POLY = re.compile(r'<polygon points="([^"]+)" style="fill:var\((--hx[12])\);stroke:var\(\2\)" class="hsr"/>')
_RING100 = re.compile(r'(<polygon points="([^"]+)" class="hgr"/>)(?=<line )')


def hex3d(h):
    """team_hex.block HTML → 기울인 바닥 + 두께(층) + 그림자. 값·표·글자는 그대로."""
    if not h or 'class="hexg"' not in h:
        return h

    def rep(m):
        pts, col = m.group(1), m.group(2)
        layers = "".join(f'<polygon points="{pts}" transform="translate(0,{k * 1.6:.1f})" style="fill:var({col});stroke:var({col})" class="hsx"/>'
                         for k in range(6, 0, -1))
        return layers + m.group(0)
    h = _POLY.sub(rep, h)
    m = _RING100.search(h)   # 바깥 고리(100) = 바닥판 — 맨 아래에 옅게 채워 「판 위의 입체」로 보이게
    if m:
        fl = f'<polygon points="{m.group(2)}" class="hfl"/>'
        h = re.sub(r'(<svg class="hexg"[^>]*>)', lambda x: x.group(1) + fl, h, count=1)
    h = h.replace('<svg class="hexg"', '<svg class="hexg h3"', 1)
    h = h.replace('<div class="hexc">', '<div class="hexc tilt" data-tm="6">', 1)
    h = h.replace("</svg></div>", '</svg><div class="hcap3">마우스를 대거나 누르면 평평하게 펴져요 · 값은 옆 표</div></div>', 1)
    return h


def gauge(A, H, rows, pick):
    """rows = [(이름, 원정 팀 이길 확률 0~1 또는 None)] → 원통 막대(왼쪽 원정 · 오른쪽 홈). 색 = 팀(파랑 = 예측 승자 · 주황 = 상대)."""
    out = []
    for i, (lab, pa) in enumerate(rows):
        if pa is None:
            continue
        ca, ch = ("--hx1", "--hx2") if pick == A else ("--hx2", "--hx1") if pick == H else (("--hx1", "--hx2") if pa >= .5 else ("--hx2", "--hx1"))
        wa = max(0.0, min(100.0, pa * 100))
        out.append(f'<div class="g3r{" main" if i == 0 else ""}"><span class="g3l">{esc(lab)}</span>'
                   f'<span class="g3a">{esc(A)} {wa:.0f}%</span>'
                   f'<span class="g3b" role="img" aria-label="{esc(lab)} {esc(A)} {wa:.0f}% · {esc(H)} {100 - wa:.0f}%">'
                   f'<i style="width:{wa:.1f}%;background-color:var({ca})"></i><i style="width:{100 - wa:.1f}%;background-color:var({ch})"></i></span>'
                   f'<span class="g3h">{100 - wa:.0f}% {esc(H)}</span></div>')
    if not out:
        return ""
    return ('<div class="g3 tilt3" data-tm="4">' + "".join(out)
            + f'<div class="g3cap">이길 확률 막대 — 왼쪽 원정 {esc(A)} · 오른쪽 홈 {esc(H)} · 파랑 = 예측 승자 팀 · 주황 = 상대 · 숫자는 위 글과 같은 값</div></div>')


# ── 허브(전체 주차 페이지) — 12/24 Paul 「허브도 3D로 해줘」: 주차 칸 = 눌리는 입체 단추 · 맞힌 비율 = 원통 막대(숫자는 그 옆 글자 그대로)
HUB_CSS = """
:root{--ok:#1f8a4c;--bad:#c2362b;--hl:rgba(255,255,255,.85);--sh:rgba(16,24,40,.18);--sh2:rgba(16,24,40,.32);--edge:#b9c2cf}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--ok:#4cc27a;--bad:#ef6a5f;--hl:rgba(255,255,255,.08);--sh:rgba(0,0,0,.45);--sh2:rgba(0,0,0,.65);--edge:#273243}}
:root[data-theme="dark"]{--ok:#4cc27a;--bad:#ef6a5f;--hl:rgba(255,255,255,.08);--sh:rgba(0,0,0,.45);--sh2:rgba(0,0,0,.65);--edge:#273243}
h1{text-shadow:0 1px 0 color-mix(in srgb,var(--ink) 22%,transparent),0 2px 0 color-mix(in srgb,var(--ink) 14%,transparent),0 3px 0 color-mix(in srgb,var(--ink) 9%,transparent),0 8px 14px var(--sh)}
a.latest{border-radius:14px;box-shadow:inset 0 1px 0 var(--hl),0 5px 0 var(--edge),0 20px 30px -14px var(--sh2)}
ol.list{border:0;background:none;display:grid;gap:12px}
ol.list li+li{border-top:0}
ol.list a{display:grid;grid-template-columns:58px 100px 62px 84px minmax(0,1fr) auto;grid-template-areas:"d sp r r2 bar go";gap:0 10px;align-items:center;border:1px solid var(--line);border-radius:12px;background:var(--sur);box-shadow:inset 0 1px 0 var(--hl),0 4px 0 var(--edge),0 14px 20px -12px var(--sh2)}
ol.list .d{grid-area:d}ol.list .sp{grid-area:sp}ol.list .r{grid-area:r;white-space:nowrap}ol.list .r2{grid-area:r2;white-space:nowrap}ol.list .go{grid-area:go;margin:0;white-space:nowrap}
.hb{grid-area:bar;display:flex;height:14px;border-radius:7px;overflow:hidden;background:var(--line);box-shadow:inset 0 2px 3px var(--sh2),0 1px 0 var(--hl)}
.hb i{display:block;height:100%;background-image:linear-gradient(180deg,rgba(255,255,255,.62) 0%,rgba(255,255,255,.16) 34%,rgba(255,255,255,0) 52%,rgba(0,0,0,.24) 100%)}
.hb i+i{box-shadow:inset 2px 0 0 var(--sur)}
.hb .w{background-color:var(--ok)}.hb .l{background-color:var(--bad)}
/* 누르면 단추처럼 내려간다(translate = 기울기 transform 과 따로) */
a.latest,ol.list a{transition:translate .12s ease,box-shadow .12s ease,transform .25s ease}
a.latest:active{translate:0 4px;box-shadow:inset 0 1px 0 var(--hl),0 1px 0 var(--edge),0 6px 10px -6px var(--sh2)}
ol.list a:active{translate:0 3px;box-shadow:inset 0 1px 0 var(--hl),0 1px 0 var(--edge),0 5px 8px -6px var(--sh2)}
ol.list a:focus-visible,a.latest:focus-visible{outline:2px solid var(--acc);outline-offset:3px}
.tilt3{transform:perspective(900px) rotateX(var(--rx,0deg)) rotateY(var(--ry,0deg))}
@media (prefers-reduced-motion: reduce){a.latest,ol.list a{transition:none}}
"""


def hub_bar(w, l):
    """맞힌 비율 원통 막대(초록 = 맞힘 · 빨강 = 틀림) — 옆 「9-6」 과 같은 값. 결과가 없으면 빈 문자열."""
    n = (w or 0) + (l or 0)
    if not n:
        return ""
    p = 100 * (w or 0) / n
    seg = "".join(f'<i class="{c}" style="width:{v:.1f}%"></i>' for c, v in (("w", p), ("l", 100 - p)) if v > 0)
    return f'<span class="hb" role="img" aria-label="맞힌 비율 {p:.0f}%" title="맞힌 비율 {p:.0f}%({w}-{l})">{seg}</span>'

# -*- coding: utf-8 -*-
"""board_field.py — NFL 보드 「경기장」 스타일(2026-12-24 Paul 「nfl조금더 다른스타일로」 → 확인 답 「NFL 보드를 바꾸기」 · 수정 세션 경유 · 16주차~).

겉모습만 바꾼다 — 값·표 열·칸 이름·배치 순서·강조 뜻(초록 = 더 좋은 값 · 빨강 = 주전 결장 많은 쪽 · 파랑 = 예측 승자 · 주황 = 상대)은 그대로 · 표 칸 배경 색 없음.
  ① 맨 위 = 원근이 있는 밤 경기장 그림(잔디·야드 줄·숫자·골대·조명) 위에 제목
  ② 이길 확률 막대 = 100야드 경기장 — 땅 넓이 = 확률, 공 = 경계(광택 원통 대신)
  ③ 육각형 = 잔디 위 분필 전술판 · 최근 10경기 = 평면 막대 + 노란 첫 다운 줄(0점 차)
  ④ 판 = 그림자·둥근 단추 대신 납작한 판과 사이드라인 눈금 · 제목 = 두꺼운 경기장 글씨 · 숫자 = 좁은 전광판 글씨
되돌리기: FROM_WEEK 를 99 로 바꾸거나 이 커밋을 revert 하면 12/24 오전의 입체 스타일(board3d)로 돌아간다. 값에는 손대지 않는다."""
import base64

FROM_WEEK = 16


def on(week):
    try:
        return int(week) >= FROM_WEEK
    except (TypeError, ValueError):
        return False


FONTS = '<link href="https://fonts.googleapis.com/css2?family=Black+Han+Sans&family=Saira+Semi+Condensed:wght@400;500;600;700;800&display=swap" rel="stylesheet">'

# ── 맨 위 경기장 그림: 사이드라인에서 본 원근(야드 단위 → 화면) ──
_W, _H = 1400, 240
_HZ, _F, _FH, _D = 74, 480.0, 4650.0, 28.0   # 지평선 y · 초점 · 초점×카메라 높이 · 가까운 사이드라인까지 거리
_DIG = {"0": [(0, 0, .9, 5), (2.1, 0, 3, 5), (0, 4.1, 3, 5), (0, 0, 3, .9)], "1": [(1.05, 0, 1.95, 5), (.3, 0, 2.7, .9), (.3, 3.6, 1.95, 4.4)],
        "2": [(0, 4.1, 3, 5), (2.1, 2.05, 3, 5), (0, 2.05, 3, 2.95), (0, 0, .9, 2.95), (0, 0, 3, .9)],
        "3": [(0, 4.1, 3, 5), (.6, 2.05, 3, 2.95), (0, 0, 3, .9), (2.1, 0, 3, 5)],
        "4": [(0, 2.05, .9, 5), (0, 2.05, 3, 2.95), (2.1, 0, 3, 5)],
        "5": [(0, 4.1, 3, 5), (0, 2.05, .9, 5), (0, 2.05, 3, 2.95), (2.1, 0, 3, 2.95), (0, 0, 3, .9)]}


def _p(x, z):
    s = _D + z
    return f"{_W / 2 + _F * x / s:.1f},{_HZ + _FH / s:.1f}"


def _q(x0, z0, x1, z1):
    return f"M{_p(x0, z0)}L{_p(x1, z0)}L{_p(x1, z1)}L{_p(x0, z1)}Z"


def field_svg():
    """밤 경기장 그림(svg 글) — 장식일 뿐 값이 아니다."""
    far = 53.3
    stripes = "".join(_q(x, -6, x + 5, far) for x in range(-50, 50, 10))
    ends = _q(-60, -6, -50, far) + _q(50, -6, 60, far)
    lines = "".join(_q(x - .16, 0, x + .16, far) for x in range(-50, 51, 5)) + _q(-60, -.5, 60, 0) + _q(-60, far, 60, far + .7)
    hashes = "".join(_q(x - .07, z, x + .07, z + 1.0) for x in range(-49, 50) if x % 5 for z in (.6, 19.5, 33))
    nums = ""
    for x in range(-40, 41, 10):
        a, b = str(50 - abs(x))
        for ch, ox in ((a, -3.25), (b, .75)):     # 야드 줄을 사이에 두고 앞뒤 숫자
            nums += "".join(_q(x + ox + x0 * .83, 6 + y0 * 1.15, x + ox + x1 * .83, 6 + y1 * 1.15) for x0, y0, x1, y1 in _DIG[ch])
    posts = ""
    for sx in (-60, 60):
        s1, s2 = _D + 23.5, _D + 29.8
        pt = lambda s, h: (_W / 2 + _F * sx / s, _HZ + _FH / s - h * _F / s)
        (x1, b1), (x2, b2) = pt(s1, 3.3), pt(s2, 3.3)
        t1, t2, g = pt(s1, 11), pt(s2, 11), pt((s1 + s2) / 2, 0)
        c = pt((s1 + s2) / 2, 3.3)
        posts += f"M{x1:.1f},{t1[1]:.1f}V{b1:.1f}L{x2:.1f},{b2:.1f}V{t2[1]:.1f}M{c[0]:.1f},{c[1]:.1f}L{g[0]:.1f},{g[1]:.1f}"
    crowd = "".join(f'<circle cx="{(i * 97) % 1400}" cy="{40 + (i * 53) % 62}" r="{1.1 + (i % 3) * .35:.2f}"/>' for i in range(230))
    towers = ""
    for x in (120, 470, 930, 1280):
        lamps = "".join(f'<rect x="{x - 27 + c * 11}" y="{8 + r * 8}" width="8" height="5" rx="1"/>' for r in range(2) for c in range(5))
        towers += f'<ellipse cx="{x}" cy="16" rx="150" ry="62" fill="url(#g)"/><path d="M{x - 1.5},24h3v40h-3z" fill="#39443f"/><g fill="#fffbe8">{lamps}</g>'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_W} {_H}" preserveAspectRatio="xMidYMax slice"><defs>'
            '<radialGradient id="g"><stop offset="0" stop-color="#fffbe0" stop-opacity=".62"/><stop offset="1" stop-color="#fffbe0" stop-opacity="0"/></radialGradient>'
            '<linearGradient id="t" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1c6b35"/><stop offset="1" stop-color="#2b9a4c"/></linearGradient>'
            '<linearGradient id="v" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#000" stop-opacity=".5"/><stop offset=".55" stop-color="#000" stop-opacity=".12"/><stop offset="1" stop-color="#000" stop-opacity="0"/></linearGradient></defs>'
            f'<path fill="#0d1210" d="M0,0h{_W}v{_H}h-{_W}z"/><path fill="#1a221e" d="M0,46Q700,20 1400,46V132H0z"/><path fill="#222c27" d="M0,78Q700,56 1400,78V132H0z"/>'
            f'<g fill="#cfd8d2" fill-opacity=".34">{crowd}</g>{towers}'
            f'<path fill="#185c2e" d="M0,122h{_W}v{_H - 122}h-{_W}z"/><path fill="url(#t)" d="{_q(-60, -6, 60, far)}"/>'
            f'<path fill="#fff" fill-opacity=".075" d="{stripes}"/><path fill="#0b3d1d" fill-opacity=".55" d="{ends}"/>'
            f'<path fill="#fff" fill-opacity=".9" d="{lines}"/><path fill="#fff" fill-opacity=".7" d="{hashes}"/><path fill="#fff" fill-opacity=".94" d="{nums}"/>'
            f'<path d="{posts}" fill="none" stroke="#ffd640" stroke-width="3.4" stroke-linecap="round"/><path fill="url(#v)" d="M0,0h{_W}v{_H}h-{_W}z"/></svg>')


_BALL = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 34 22"><path d="M1,11C6,2.5 12,1 17,1s11,1.5 16,10C28,19.5 22,21 17,21S6,19.5 1,11z" fill="#8c4a20" stroke="#fff" stroke-width="1.6"/>'
         '<path d="M6,14.5C10,18.6 14,19.4 17,19.4s7,-.8 11,-4.9C24,16.4 21,17 17,17S10,16.4 6,14.5z" fill="#5f2f12"/>'
         '<path d="M10.5,10h13M13,7.6v4.8M15.7,7.6v4.8M18.4,7.6v4.8M21.1,7.6v4.8" stroke="#fff" stroke-width="1.5" stroke-linecap="round" fill="none"/></svg>')


def _uri(svg):
    return 'url("data:image/svg+xml;base64,' + base64.b64encode(svg.encode("utf-8")).decode("ascii") + '")'


_LIGHT = "--bg:#ffffff;--panel:#ffffff;--ink:#111311;--muted:#474c48;--line:#d3d6d2;--soft:#f5f6f4;--acc:#c43f0a;--acc2:#1a56c4;--ok:#137a3b;--bad:#c92a1e;--hx1:#1f63d6;--hx2:#e0561b;--rule:#111311;--fd:#e0a800;--hash:#8d938e;--sb:#111311;--sbi:#ffffff;--sbm:#c5cbc6"
_DARK = "--bg:#111211;--panel:#191b1a;--ink:#f5f6f3;--muted:#b9beb9;--line:#363a37;--soft:#1f2220;--acc:#ff8a3d;--acc2:#8ab6ff;--ok:#4fd481;--bad:#ff7566;--hx1:#4f8df5;--hx2:#ee7238;--rule:#f5f6f3;--fd:#ffd640;--hash:#7e8580;--sb:#000000;--sbi:#ffffff;--sbm:#b9beb9"

CSS = """
/* 12/24 Paul 「nfl조금더 다른스타일로」 — 경기장 스타일(board_field.py · 겉모습만 · 값·표 구조 그대로) */
:root{%%LIGHT%%;--display:"Black Han Sans","IBM Plex Sans KR","Malgun Gothic",sans-serif;--mono:"Saira Semi Condensed","IBM Plex Sans KR","Arial Narrow",sans-serif;--cut:repeating-linear-gradient(90deg,var(--hash) 0 1.5px,transparent 1.5px 12px)}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){%%DARK%%}}
:root[data-theme="dark"]{%%DARK%%}
h1,h2{font-weight:400;letter-spacing:0;text-shadow:none}
/* ① 맨 위 경기장 */
.top{min-height:206px;align-content:start;align-items:start;padding:20px 22px;border:0;border-radius:4px;color:#fff;background:#0d1210 %%FIELD%% 50% 100%/cover no-repeat}
.top h1{font-size:3rem;line-height:1.05;color:#fff}
.top .muted{color:#e8ece8;font-size:.86rem;padding-top:6px}
h2{font-size:1.6rem;line-height:1.2;padding-bottom:12px;background:var(--cut) left bottom/100% 6px no-repeat}
h2 .muted{font-family:var(--body)}
/* 주차 이동 = 야드 표시처럼 네모 칸 */
nav.dnav{gap:0 3px}
nav.dnav a,nav.dnav .cur{border:0;border-bottom:3px solid var(--line);border-radius:0;background:none;padding:4px 6px;font-family:var(--mono);font-weight:600;font-size:.95rem}
nav.dnav a:hover{border-color:var(--ink)}nav.dnav .cur{border-color:var(--fd);font-weight:800}
/* 전광판 */
.chips{gap:0}
.stat{border:0;border-radius:0;background:var(--sb);background-image:none;box-shadow:none;color:var(--sbi);padding:10px 20px;gap:14px;align-items:center}
.stat:first-child{border-radius:4px 0 0 4px}.stat:last-child{border-radius:0 4px 4px 0}.stat+.stat{border-left:1px solid rgba(255,255,255,.28)}
.stat .k{color:var(--sbm);font-size:.82rem}.stat .v{font-family:var(--mono);font-size:2rem;font-weight:700;line-height:1.05}
:root[data-theme="dark"] .chips .stat{box-shadow:inset 0 0 0 1px var(--line)}
/* ④ 판 = 납작하게 */
.tblwrap,.headline,.legend,details.more,details.pubd,.wdb,.xbody>.bt,.xbody>.hexw,.xbody>.rcw,.xbody>.bkw,.xbody>.pred,.xbody .md>.cat{border-radius:3px;box-shadow:none}
.headline{border:0;border-top:2px solid var(--rule);border-bottom:1px solid var(--line);background:none;padding:10px 2px}
.tblwrap{border:0;border-top:3px solid var(--rule);border-bottom:3px solid var(--rule);background:none}
table.cmp th{color:var(--ink);font-weight:700;border-bottom:1.5px solid var(--rule)}
table.cmp tr.open>td:first-child{box-shadow:inset 4px 0 0 var(--fd)}
.star{color:var(--ink)}
.legend{border:0;border-top:2px solid var(--rule);background:none;padding:12px 2px}
.xbody{gap:12px}
.bth{font-size:.95rem;font-weight:700;padding-bottom:9px;margin:8px 0 0;background:var(--cut) left bottom/100% 5px no-repeat}
.xbody>.bt,.xbody>.bkw,.wdb,.xbody>.hexw,.xbody>.rcw,.xbody>.pred,.xbody .md>.cat{border:1px solid var(--line);background:var(--panel)}
.bt th,.hext th{color:var(--ink);font-weight:700;border-bottom:1.5px solid var(--rule)}
.cat>h5{border:0;border-radius:2px;background:var(--sb);color:var(--sbi);letter-spacing:0;font-size:.8rem;padding:3px 10px}
.cat .cat>h5{background:none;color:var(--ink);padding:0;font-size:.8rem}
.tag,.state,.chip,.ha,.hit{border-radius:2px}
/* ② 이길 확률 = 100야드 경기장 */
.tilt3{transform:none}
.g3{gap:9px 10px;margin:12px 0 4px}
.g3l{color:var(--ink)}.g3a,.g3h{font-weight:700;font-size:1rem}
.g3b,.g3r.main .g3b{position:relative;display:flex;height:22px;padding:3px 0;border-radius:2px;overflow:visible;background:#1f7a3d;box-shadow:none}
.g3r.main .g3b{height:38px;padding:5px 0}
.g3b i{position:relative;background-image:none;box-shadow:inset 0 1.5px 0 #fff,inset 0 -1.5px 0 #fff}
.g3b i+i{box-shadow:inset 0 1.5px 0 #fff,inset 0 -1.5px 0 #fff}
.g3b::after{content:"";position:absolute;inset:3px 0;pointer-events:none;background:linear-gradient(90deg,transparent calc(50% - 1.5px),#fff calc(50% - 1.5px) calc(50% + 1.5px),transparent calc(50% + 1.5px)),repeating-linear-gradient(90deg,transparent 0 calc(10% - 1px),rgba(255,255,255,.5) calc(10% - 1px) 10%)}
.g3r.main .g3b::after{inset:5px 0}
.g3b i+i::before{content:"";position:absolute;z-index:2;left:0;top:50%;width:26px;height:17px;transform:translate(-50%,-50%);background:%%BALL%% center/contain no-repeat}
.g3r.main .g3b i+i::before{width:42px;height:27px}
.g3cap{margin-top:2px}
/* ③ 육각형 = 잔디 위 분필 전술판 */
.hexc{--bx:24deg;--hx1:#7fb4ff;--hx2:#ffa26b;perspective:700px}.hexc:hover{--bx:0deg}
.hexg.h3 .hsx{display:none}
.hexg.h3 .hfl{fill:#0f4f27;stroke:#fff;stroke-width:3;stroke-linejoin:round}
.hexg.h3 .hgr{stroke:#fff;stroke-opacity:.42}.hexg.h3 .hgm{stroke:#fff;stroke-opacity:.95;stroke-dasharray:4 3}
.hexg.h3 .hsr{fill-opacity:.34;stroke-width:3;filter:none}
.hexg.h3 .hdot{stroke:#fff;stroke-width:1.8;filter:none}
.hlb{font-size:13px;font-weight:700}
/* 최근 10경기 = 평면 막대 · 노란 첫 다운 줄 */
.rcs .rcax{stroke:var(--fd);stroke-width:2.5}
.rcs .rcv,.rcs .rcvx{font-family:var(--mono);font-size:11px}.rcs .rcvx{font-size:13px}.rcs .rcopp,.rcs .rcwk{font-family:var(--mono)}.rcs .rcopp{font-size:10.5px}.rcs .rcwk{font-size:9.5px}
"""
CSS = (CSS.replace("%%LIGHT%%", _LIGHT).replace("%%DARK%%", _DARK).replace("%%FIELD%%", _uri(field_svg())).replace("%%BALL%%", _uri(_BALL)))

# 핸드폰(폭 640px 이하) — board_phone 뒤에 붙는다
PHONE_CSS = """
@media (max-width:640px){
.top{min-height:176px;padding:14px 14px;margin-inline:-10px;border-radius:0}
.top h1{font-size:2.2rem}.top .muted{font-size:.8rem;padding-top:0}
h2{font-size:1.3rem}
.chips{gap:0}.stat{flex-direction:column;align-items:flex-start;gap:0;padding:8px 14px}.stat .v{font-size:1.8rem}
.tblwrap{border:0}
nav.dnav a,nav.dnav .cur{border-radius:0;min-height:40px;padding:0 11px}
table.cmp>thead th.sortable{border-radius:2px;border:1.5px solid var(--rule)}
table.cmp>tbody>tr[data-g]{border-radius:3px;border-top:3px solid var(--rule);box-shadow:none}
table.cmp>tbody>tr[data-g].open{border-color:var(--line);border-top-color:var(--fd)}
table.cmp>tbody>tr[data-g].open>td:first-child{box-shadow:none}
table.cmp>tbody>tr.xrow>td{border-color:var(--line);border-radius:0 0 3px 3px}
.hexc{--bx:20deg}
/* 핸드폰: 이름·숫자 한 줄, 그 아래 경기장을 화면 폭 가득 */
.g3{display:grid;grid-template-columns:minmax(0,1fr);gap:12px}.g3r{display:grid;grid-template-columns:5.4em minmax(0,1fr) auto;grid-template-areas:"l a h" "b b b";gap:3px 8px;align-items:center}
.g3r.main .g3b i+i::before{width:34px;height:22px}
.g3l{grid-area:l}.g3a{grid-area:a}.g3h{grid-area:h}.g3b{grid-area:b}
.g3b{height:22px}
.bt.obt td{border:0}
}
"""

LEGEND = ('<div><b>경기장 그림</b>(16주차~) — 이길 확률 막대는 100야드 경기장이에요: 파랑·주황 땅 넓이 = 두 팀 확률, 공 = 경계, 가운데 굵은 줄 = 50%. '
          '육각형은 누운 전술판이라 마우스를 대거나 누르면 바로 서고(핸드폰은 누르는 동안만), 최근 10경기의 노란 줄은 0점 차예요. 숫자·표는 그대로예요. '
          '핸드폰(폭 640px 이하)에서는 경기마다 카드 한 장으로 보여요.</div>')


# ── 허브(전체 주차 페이지) — 12/24 Paul 「허브도 새 스타일로 맞춰줘」: 보드와 같은 경기장 스타일(겉모습만 · 되돌리기 = HUB False 또는 커밋 revert → board3d.HUB_CSS 입체)
HUB = True
HUB_CSS = """
/* 12/24 Paul 「허브도 새 스타일로 맞춰줘」 */
:root{%%LIGHT%%;--sur:#ffffff;--ink2:#474c48;--accT:#f5f6f4;--cut:repeating-linear-gradient(90deg,var(--hash) 0 1.5px,transparent 1.5px 12px)}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){%%DARK%%;--sur:#191b1a;--ink2:#b9beb9;--accT:#1f2220}}
:root[data-theme="dark"]{%%DARK%%;--sur:#191b1a;--ink2:#b9beb9;--accT:#1f2220}
.top{padding:20px 20px 132px;border-radius:4px;color:#fff;background:linear-gradient(180deg,#090c0b 0 calc(100% - 232px),transparent calc(100% - 150px)),#0d1210 %%FIELD%% 50% 100%/auto 232px no-repeat}
h1{font-family:"Black Han Sans","IBM Plex Sans KR","Malgun Gothic",sans-serif;font-weight:400;font-size:2.7rem;letter-spacing:0;line-height:1.1;text-shadow:none}
.top .meta{color:#e8ece8;margin:8px 0 0}
a.latest,a.latest:active{margin-top:18px;border:0;border-radius:4px;background:var(--sb);color:var(--sbi);box-shadow:none;align-items:center;padding:14px 20px}
:root[data-theme="dark"] a.latest{box-shadow:inset 0 0 0 1px var(--line)}
a.latest small{color:var(--sbm);letter-spacing:0;font-size:.86rem;font-weight:400}
a.latest b{font-family:"Black Han Sans","IBM Plex Sans KR","Malgun Gothic",sans-serif;font-weight:400;font-size:2rem;line-height:1.1}
a.latest .go{color:#ffd640}
h2{font-family:"Black Han Sans","IBM Plex Sans KR","Malgun Gothic",sans-serif;font-weight:400;font-size:1.45rem;letter-spacing:0;line-height:1.2;color:var(--ink);margin:28px 0 12px;padding-bottom:12px;background:var(--cut) left bottom/100% 6px no-repeat}
h2 small{font-family:"IBM Plex Sans KR","Malgun Gothic",sans-serif;font-size:.86rem}
ol.list{gap:0;border-top:3px solid var(--rule);border-bottom:3px solid var(--rule)}
ol.list a,ol.list a:active{grid-template-columns:64px 100px 58px 84px minmax(0,1fr) auto;border:0;border-radius:0;background:none;box-shadow:none;padding:12px 4px}
ol.list li+li{border-top:1px solid var(--line)}
ol.list a:hover,ol.list a:focus-visible{background:var(--accT)}
.d{min-width:0;font-size:1.05rem;white-space:nowrap}
.sp,.r{font-family:"Saira Semi Condensed","IBM Plex Sans KR","Arial Narrow",sans-serif}
.sp{min-width:0;font-size:.95rem;white-space:nowrap}.r{font-size:1.2rem;font-weight:700}.r.none{font-size:.86rem}
.r2{font-size:.86rem}
ol.list .go{color:var(--ink);font-weight:600}
/* 맞힌 비율 = 경기장(초록 맞힘 · 빨강 틀림 · 공 = 경계) */
.hb{position:relative;height:20px;border-radius:2px;overflow:visible;background:none;box-shadow:none}
.hb i{position:relative;background-image:none;box-shadow:inset 0 1.5px 0 var(--sur),inset 0 -1.5px 0 var(--sur)}
.hb i+i{box-shadow:inset 0 1.5px 0 var(--sur),inset 0 -1.5px 0 var(--sur)}
.hb::after{content:"";position:absolute;inset:0;pointer-events:none;background:linear-gradient(90deg,transparent calc(50% - 1px),#fff calc(50% - 1px) calc(50% + 1px),transparent calc(50% + 1px)),repeating-linear-gradient(90deg,transparent 0 calc(10% - 1px),rgba(255,255,255,.45) calc(10% - 1px) 10%)}
.hb i+i::before{content:"";position:absolute;z-index:2;left:0;top:50%;width:28px;height:18px;transform:translate(-50%,-50%);background:%%BALL%% center/contain no-repeat}
.tilt3{transform:none}
@media (max-width:640px){
.wrap{padding-top:0}
.top{margin-inline:-12px;border-radius:0;padding:18px 14px 104px;background-size:auto,auto 190px;background-image:linear-gradient(180deg,#090c0b 0 calc(100% - 190px),transparent calc(100% - 122px)),%%FIELD%%}
h1{font-size:2.1rem}.top .meta{margin:8px 0 0;font-size:.84rem}
a.latest{padding:12px 16px}h2{font-size:1.3rem}
ol.list a,ol.list a:active{grid-template-columns:minmax(0,1fr) auto auto;padding:11px 2px}
.hb{height:18px;margin-top:7px}
}
"""
HUB_CSS = HUB_CSS.replace("%%LIGHT%%", _LIGHT).replace("%%DARK%%", _DARK).replace("%%BALL%%", _uri(_BALL)).replace("%%FIELD%%", "var(--field)")
HUB_CSS = HUB_CSS.replace(":root{--bg", ":root{--field:" + _uri(field_svg()) + ";--bg", 1)   # 그림은 한 번만 싣는다

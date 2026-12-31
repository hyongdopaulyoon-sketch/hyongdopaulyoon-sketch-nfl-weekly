# -*- coding: utf-8 -*-
"""top_board.py — 보드 펼침 줄 맨 위 묶음 「축 비교 · 선수 프롭」(2026-12-28 Paul 「보드스타일도 바꿔줘 선수프롭이랑 축이랑 같이나오게끔」 「위쪽에」 · 16주차~).

자리 = 팀 카드(이길 확률) 바로 아래 · 팀 상태 표 위. 접지 않는다. 컴퓨터 = 왼쪽 축 비교 | 오른쪽 선수 프롭 · 핸드폰(와 좁은 창) = 축 비교 밑에 선수 프롭.
  왼쪽  = 육각형 여섯 항목(hex.json 의 scores · 이번 주 뛰는 선수만 · 0~100 · 50 = 리그 평균). NFL 전용 축이 생기면 block(…, axis=HTML 조각) 으로 이 자리만 갈아 끼운다.
  오른쪽 = 다이제스트 「바닥선 선수 프롭」 줄(props_board.parse) + 같은 선수·항목의 시장 라인 중 바닥선에 가장 가까운 것 하나. 전체 가격 표는 아래 접힘 칸(props_board.block)에 그대로.
  17주차~(12/30 Paul 「확실한게 우리쪽에서만 있고 실제로 폴리마켔에선 없음」 → 「NFL도 못했던작업 밤사이에하자」) = 폴리마켓에 실제로 있는 줄과 사는 값 먼저 · 우리 바닥선은 참고(market_html · props_floor.market_first).
다시 계산하지 않고 네트워크도 쓰지 않는다 · 값만(예측 확률·★·판단 근거 아님) · 칸 배경 색 없음(글씨 색만)."""
import html, re
import props_board as PB
import team_hex as TH

FROM_WEEK = 16
PM_WEEK = 17      # 이 주부터 오른쪽 표 = 폴리마켓 줄 먼저(16주차까지의 보드는 그대로)
PM_GAP = 5        # 사자·팔자 호가가 이보다 많이(센트) 벌어지면 사자 호가도 작게 적는다
esc = html.escape

# 항목 이름 아래 작은 풀이(육각형 재료 team_hex.MATS 그대로 — 재료가 바뀌면 여기도)
PLAIN = {"QB": "던질 때마다 보탠 점수 가치", "패스 무기": "공 받는 선수 4명의 효율", "러시": "공 들고 뛰는 선수 2명의 효율",
         "패스 보호": "쿼터백을 지키는 힘", "패스러시": "상대 쿼터백을 압박하는 힘", "커버리지": "상대 패스를 막는 힘"}

CSS = """
/* 12/28 Paul 「선수프롭이랑 축이랑 같이나오게끔」 「위쪽에」 — 펼침 맨 위 두 칸(top_board.py) */
.axp{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,5fr);gap:10px 14px;align-items:start}
.axp.one{grid-template-columns:minmax(0,1fr)}
.axp>div{min-width:0}
.axp .bt{padding:2px 8px;border:1px solid var(--line);background:var(--panel)}
.axp .bt th,.axp .bt td{padding:4px 5px;word-break:keep-all}
.axp td.n,.axp th.n{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.axp td.w,.axp .nb{white-space:nowrap}
.axp .axs{margin:0 0 4px;font-size:.9rem}
.axp .axc{margin:0;font-size:.8rem;color:var(--muted)}
@media (max-width:820px){.axp{grid-template-columns:minmax(0,1fr)}}
/* 12/30 — 폴리마켓 줄 먼저(17주차~): 줄·횟수는 크게 · 우리 바닥선은 작게 */
.axp .pmt .pl{font-family:var(--mono);font-size:1.24rem;font-weight:700;white-space:nowrap}
.axp .pmt .sub2{word-break:keep-all}
.axp .obt.pmt td:nth-child(3){font-family:var(--mono);font-size:1.05rem;font-weight:600}.axp .obt.pmt td:nth-child(3) .sub2{font-family:var(--body);font-weight:400}
.axp .obt.pmt td:nth-child(4){font-family:inherit;font-size:.82rem;font-weight:400;color:var(--muted);white-space:nowrap}
"""

LEGEND = ('<div><b>축 비교 · 선수 프롭</b>(16주차~ · 펼친 줄 맨 위) — 왼쪽은 두 팀을 여섯 항목으로 견준 점수(0~100 · 50 = 리그 평균 · 이번 주에 뛰는 선수만 · 아래 육각형과 같은 값)이고, '
          '「어느 쪽」은 점수가 높은 팀과 점수 차예요. 오른쪽은 이길 팀으로 본 팀 선수의 바닥선(최근 12경기에서 늘 넘긴 낮은 기준)과, 같은 선수·항목으로 시장에 올라온 라인 중 바닥선에 가장 가까운 것 하나의 「예」 가격이에요 — '
          '시장 라인은 대개 바닥선보다 높아서 바닥선의 가격이 아니에요. 둘 다 값만 보여 줘요(예측 확률·★·판단 근거 아님). 전체 가격 표는 아래 「선수 프롭(바닥선)」 접힘 칸에 있어요.</div>')

_ENT = re.compile(r"^(?P<ln>[\d.]+) 이상 예 (?P<px>.+?)\((?P<n>\d+/\d+)\)$")


def axis_html(A, H, pick, v):
    """왼쪽 — v = hex.json[「A@H」]. 값이 없으면 "". 여섯 항목이 다 있어야 만든다(지어내지 않음)."""
    sa, sh = ((v or {}).get(t) or {} for t in (A, H))
    sa, sh = sa.get("scores") or {}, sh.get("scores") or {}
    if not all(k in sa and k in sh for k in TH.VERTS):
        return ""
    up = {A: 0, H: 0}
    trs = ""
    for k in TH.VERTS:
        a, h = sa[k], sh[k]
        w = A if a > h else H if h > a else ""
        if w:
            up[w] += 1
        num = lambda x, t: f'<td class="n">{"<span class=better>" + str(x) + "</span>" if w == t else x}</td>'
        trs += (f'<tr><td><b>{esc(k)}</b><span class="sub2">{esc(PLAIN[k])}</span></td>{num(a, A)}{num(h, H)}'
                f'<td class="w">{f"{esc(w)} +{abs(a - h)}" if w else "같음"}</td></tr>')
    th = lambda t, side: f'<th class="n">{side} <b{" class=pkw" if t == pick else ""}>{esc(t)}</b></th>'
    even = len(TH.VERTS) - up[A] - up[H]
    return (f'<p class="axs">높은 항목 수: {esc(A)} {up[A]}개 · {esc(H)} {up[H]}개{f" · 같음 {even}개" if even else ""}</p>'
            f'<div class="bt"><table><thead><tr><th>항목</th>{th(A, "원정")}{th(H, "홈")}<th>어느 쪽</th></tr></thead><tbody>{trs}</tbody></table></div>'
            '<p class="axc">0~100 · 50 = 리그 평균 · 이번 주에 뛰는 선수만</p>')


def nearest(it, market):
    """바닥선에 가장 가까운 시장 라인 하나 → (라인, 가격 글, 「n/12」 또는 "", 곳) · 없으면 None. 거리가 같으면 낮은 라인, 그것도 같으면 Polymarket US 먼저."""
    c, fl = [], float(it["line"])
    for r in (market or {}).get("rows") or []:
        if isinstance(r, str) or r["who"] != it["name"] or r["lab"] != it["lab"]:
            continue
        for i, (src, es) in enumerate((("Polymarket US", r["pm"]), ("Kalshi", r["kal"]))):
            for e in es:
                m = _ENT.match(e)
                if m and any(ch.isdigit() for ch in m.group("px")):      # 「호가 없음」 은 가격이 아니다
                    x = float(m.group("ln"))
                    c.append(((abs(x - fl), x, i), (m.group("ln"), m.group("px"), m.group("n"), src)))
    if not c and it.get("kl"):      # 「↳ 시장 라인」 줄이 없던 판 — 바닥선 줄 꼬리의 Kalshi 최저 라인
        return it["kl"], it["kp"].strip(), "", "Kalshi"
    return min(c)[1] if c else None


def props_html(ls, src, pick="", res=None):
    """오른쪽 — ls = props_board.extract() 의 줄 · res = props_board.results(). 줄이 없으면 ""."""
    d = PB.parse(ls)
    if not d:
        return ""
    if d["note"]:
        return f'<p class="axs">{esc(d["note"])}</p>'
    res, rows, hit, tot = res or {}, [], 0, 0
    for tier, items in d["tiers"]:
        for it in items:
            if isinstance(it, str):
                rows.append(it)
                continue
            r, ok = PB._result(it, res)
            if ok is not None:
                tot += 1; hit += bool(ok)
            nr = nearest(it, d.get("market"))
            mk = (f'<b class="nb">{esc(nr[0])} 이상</b> · <span class="nb">예 {esc(nr[1])}</span><span class="sub2">{esc(nr[3])}{f" · 최근 {esc(nr[2])}" if nr[2] else ""}</span>') if nr else "—"
            tag = f' <span class="muted">{esc(tier)}</span>' if tier and tier != "확실" else ""
            rows.append((f'<b>{esc(it["name"])}</b> <span class="muted">{esc(it["pos"])}</span>', esc(it["lab"]), f'<b class="nb">{esc(it["line"])} 이상</b>{tag}',
                         f'{esc(it["n"])}/{esc(it["w2"])}', mk, r))
    show = any(not isinstance(x, str) and x[5] for x in rows)
    w = next((it["w"] for _, items in d["tiers"] for it in items if not isinstance(it, str)), "12")
    cols = ["선수", "항목", "바닥선", f"최근 {w}경기 넘김", "가장 가까운 시장 라인"] + (["결과"] if show else [])
    trs = ""
    for x in rows:
        trs += (f'<tr><td colspan="{len(cols)}">{esc(x)}</td></tr>' if isinstance(x, str) else
                "<tr><td>" + x[0] + "</td>" + "".join(f'<td data-l="{esc(c)}">{y}</td>' for c, y in zip(cols[1:], x[1:])) + "</tr>")
    team = d["pick"]
    head = (f'이길 팀으로 본 <b{" class=pkw" if team == pick else ""}>{esc(team)}</b> 선수만' if team else "") + (f' · 결과 {hit}/{tot} 넘김' if tot else "")
    if not rows:      # 시장 라인 줄만 있는 드문 판 — 표는 아래 접힘 칸에
        return '<p class="axs">바닥선 줄 없음 — 시장 라인은 아래 접힘 칸</p>'
    return ((f'<p class="axs">{head}</p>' if head else "")
            + f'<div class="bt obt"><table><thead><tr>{"".join(f"<th>{esc(c)}</th>" for c in cols)}</tr></thead><tbody>{trs}</tbody></table></div>'
            f'<p class="axc">시장 라인 「최근」 = 그 라인을 최근 {esc(w)}경기에서 넘긴 횟수 · {esc(src.replace(".md", ""))} 기준 · 전체 가격은 아래 접힘 칸</p>')


def market_html(ls, src, pick="", res=None):
    """오른쪽(17주차~) — 선수·항목마다 폴리마켓에 실제로 있는 가장 낮은 줄과 사는 값 먼저, 우리 바닥선은 참고(props_floor.market_first). 결과 = 실제 값 · 폴리마켓 줄 기준.
    「해당 없음」 한 줄이거나 못 읽는 줄이 섞인 판은 props_html 그대로(줄을 빠뜨리지 않는다)."""
    import props_floor as PF
    d, rows = PB.parse(ls), PF.market_first(ls)
    n = sum(len(items) for _, items in d.get("tiers", []))
    gone = PF.left_txt(ls)      # 「뺀 선수(…): 이름(…)」 — 왜 표에 없는지(12/26 Paul 「다른선수들은 프롭에 왜없지 부저랑 에디 등등」 · NBA 보드 「빠진 선수」 와 같은 뜻)
    gone = f'<p class="axc">{esc(gone)}</p>' if gone else ""
    if not rows or len(rows) != n:
        cut, sep, _ = d.get("note", "").partition(" · 뺀 선수(")      # 「해당 없음(… · 뺀 선수(…))」 — 뺀 선수는 아래 줄에 한 번만
        return (f'<p class="axs">{esc(cut)})</p>' if sep and gone else props_html(ls, src, pick, res)) + gone
    res, trs, hit, tot, show = res or {}, [], 0, 0, False
    for r in rows:
        p = r["pm"][0] if r["pm"] else None
        if p:
            wide = p["bid"] is not None and p["ask"] - p["bid"] > PM_GAP
            mk = (f'<b class="pl">{p["line"]:g} 이상</b> <span class="nb">사는 값 {p["ask"]}센트</span>'
                  + (f'<span class="sub2 nb">사자 호가는 {p["bid"]}센트</span>' if wide else ""))
        else:
            mk = '<span class="muted">폴리마켓에 아직 없음</span>'
        avg = f'<span class="sub2">평균 {r["avg"]}</span>' if r["avg"] is not None else ""
        cnt = (f'{p["n"]}/{PF.WINDOW}' if p else "—") + avg
        out, q = "", res.get((r["name"], PB.ITEM_KEY.get(r["item"], "")))
        if q and q[0] == str(r["floor"]):      # 기록된 라인이 이 판 줄과 다르면 붙이지 않는다(props_board._result 와 같음)
            show = True
            if q[2] == "무효":
                out = '<span class="muted">무효(출전 안 함)</span>'
            elif p and re.fullmatch(r"-?\d+(?:\.\d+)?", q[1]):
                ok = float(q[1]) >= p["line"]
                tot += 1; hit += ok
                out = f'실제 {esc(q[1])} <span class="hit {"w" if ok else "l"}">{"넘김" if ok else "못 넘김"}</span>'
            else:
                out = f'실제 {esc(q[1])}<span class="sub2">우리 바닥선 {"넘김" if q[2] == "1" else "못 넘김"}</span>'
        trs.append((f'<b>{esc(r["name"])}</b> <span class="muted">{esc(r["pos"])}</span><span class="sub2">{esc(r["item"])}</span>', mk, cnt, f'{r["floor"]} 이상', out))
    cols = ["선수 · 항목", "폴리마켓 줄 · 사는 값", f"최근 {PF.WINDOW}경기 넘김", "우리 바닥선(참고)"] + (["결과"] if show else [])
    # data-l = 핸드폰에서 값 앞에 붙는 칸 이름 — 「사는 값」·「폴리마켓」 이 두 번 나오지 않게 줄인다
    lab = lambda c, y: "" if "폴리마켓에 아직 없음" in y else f' data-l="{esc(c)}"'
    body = "".join("<tr><td>" + x[0] + "</td>" + "".join(f"<td{lab(c, y)}>{y}</td>" for c, y in zip(["폴리마켓"] + cols[2:], x[1:])) + "</tr>" for x in trs)
    team = d["pick"]
    head = (f'이길 팀으로 본 <b{" class=pkw" if team == pick else ""}>{esc(team)}</b> 선수만' if team else "") + (f' · 결과 {hit}/{tot} 넘김(폴리마켓 줄 기준)' if tot else "")
    return ((f'<p class="axs">{head}</p>' if head else "")
            + f'<div class="bt obt pmt"><table><thead><tr>{"".join(f"<th>{esc(c)}</th>" for c in cols)}</tr></thead><tbody>{body}</tbody></table></div>{gone}'
            f'<p class="axc">추천 아님 — 16주차에 같은 방식으로 고른 48줄은 71% 맞았고 본전은 84%</p>'
            f'<p class="axc">{esc(src.replace(".md", ""))} 기준 · 전체 가격은 아래 접힘 칸</p>')


def block(A, H, pick, hexg, ls, src, res=None, axis=None, pm=False):
    """펼침 맨 위 묶음 HTML — axis = 왼쪽에 넣을 HTML 조각(없으면 육각형 여섯 항목) · pm=True(17주차~) = 오른쪽 표를 폴리마켓 줄 먼저로. 둘 다 없으면 ""."""
    left = axis_html(A, H, pick, hexg) if axis is None else axis
    right = (market_html if pm else props_html)(ls, src, pick, res)
    parts = [(t, x) for t, x in (("축 비교", left), ("선수 프롭", right)) if x]
    if not parts:
        return ""
    return (f'<div class="axp{" one" if len(parts) == 1 else ""}">'
            + "".join(f'<div><div class="bth">{t} <span class="muted">— 값만(예측 확률·★·판단 근거 아님)</span></div>{x}</div>' for t, x in parts) + "</div>")

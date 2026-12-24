# -*- coding: utf-8 -*-
"""wide_board.py — 보드 펼침 줄 접힘 칸 「팀 소식 · Kalshi 가격 · ESPN 전력 지수 · 스페셜팀·패스 성향」(2026-12-24 Paul 「보드에도 넣어줘」 · 원천 be8efc2 team_news.py·wide_values.py).

원천 = 그 경기 킥오프 전 마지막 다이제스트 판의 📰(+ ↳)·💱·🧮·📐 줄 그대로 — 보드는 다시 계산하지 않고 네트워크도 쓰지 않는다.
킥오프 전 스냅샷(DIGEST-MMDD-HHMM.md)만 본다(DIGEST.md 는 킥오프 뒤 값이 섞일 수 있어 안 씀). 줄이 없으면 칸을 안 만든다.
「계산 실패·수집 실패·값 없음·해당 경기 시장 없음」 은 그 말 그대로 싣는다 · 못 읽는 줄도 글로 남긴다(지어내지 않음).
값만 — 예측 확률·★·판단·스프레드 픽 근거가 아니다. 칸 배경 색 없음 · 초록 글씨 = 큰 값이 좋은 두 줄(FPI·스페셜팀 EPA)만."""
import html, os, re
import backup_board as BB

FROM_WEEK = 16
esc = html.escape
MARKS = {"news": "- 📰", "kalshi": "- 💱", "fpi": "- 🧮", "tend": "- 📐"}

CSS = """
.wdb{margin:2px 0 8px;border-radius:10px;background:var(--panel);border:1px solid var(--line);padding:2px 10px;box-shadow:inset 0 1px 0 var(--hl,transparent),0 2px 0 var(--line),0 12px 22px -14px var(--sh2,rgba(0,0,0,.3))}
.wdb>details>summary{cursor:pointer;font-size:.82rem;line-height:1.5;padding:4px 0}
.wdb>details>summary b{font-weight:700}
.wdb .wdn{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),1fr));gap:4px 18px;margin:0 0 6px}
.wdb .wdn>div{min-width:0}
.wdb .wdn ul{margin:2px 0 6px;padding-left:16px;font-size:.8rem;line-height:1.5;overflow-wrap:anywhere}
.wdb .wdn li{margin:0 0 3px}
.wdb .wdh{font-size:.8rem;margin:4px 0 0}
.wdb .wdcap{font-size:.74rem;color:var(--muted);margin:2px 0 6px;line-height:1.5}
"""


def extract(wd, g):
    """→ ({"news": [줄…], "kalshi": 줄, "fpi": 줄, "tend": 줄}, 판 파일 이름) · 킥오프 전 마지막 판 중 네 줄 가운데 하나라도 있는 판 · 없으면 ({}, "")."""
    A, H = g["away"], g["home"]
    m = re.match(r"\w+ (\d\d)-(\d\d)", g.get("kickoff_et", ""))
    hm = re.match(r"(\d\d):(\d\d)", g.get("kickoff_pt", ""))
    ko = (int(m.group(1)) + 12 if int(m.group(1)) < 6 else int(m.group(1)), int(m.group(2)), int(hm.group(1)), int(hm.group(2))) if m and hm else None
    try:
        names = os.listdir(wd)
    except OSError:
        return {}, ""
    snaps = sorted((k, f) for f in names for k in [BB._dig_key(f)] if k)
    for f in [f for k, f in snaps if ko is None or k < ko][::-1]:
        sec = re.search(BB._SEC.format(a=re.escape(A), h=re.escape(H)), BB._read(os.path.join(wd, f)))
        out = _lines(sec.group(0).splitlines()) if sec else {}
        if out:
            return out, f
    return {}, ""


def _lines(ls):
    out = {}
    for i, x in enumerate(ls):
        k = next((k for k, mk in MARKS.items() if x.startswith(mk)), None)
        if not k or k in out:
            continue
        if k != "news":
            out[k] = x.strip()
            continue
        out[k] = [x.strip()]
        for y in ls[i + 1:]:
            if not y.strip().startswith("↳"):
                break
            out[k].append(y.strip())
    return out


def _tail(ln):
    """「- 💱 이름(설명 …): 본문」 → 본문 · 설명 괄호가 없으면 첫 「: 」 뒤."""
    m = re.match(r"^- \S+ [^(:]*\(.*?\)(?: ⚠️ 키워드: .*?)?: (.*)$", ln) or re.match(r"^- \S+ [^:]*: (.*)$", ln)
    return m.group(1).strip() if m else ln.lstrip("- ").strip()


def _pair(ln, A, H, pre, val):
    """본문에서 「{pre}{A} 값 / {H} 값」 → (값A, 값H) 또는 None."""
    m = re.search(rf"{pre}{re.escape(A)} {val} / {re.escape(H)} {val}", ln)
    return m.groups() if m else None


_RK = r"(\S+?)\((\d+위|—)\)"


def rows(d, A, H):
    """→ [(항목, 원정, 홈, 좋은 쪽 팀, 설명)] · 두 칸을 하나로 쓸 때는 홈 = None. 못 읽으면 그 줄 본문을 글로."""
    out = []
    ln = d.get("kalshi")
    if ln:
        b = _tail(ln)
        m = re.search(rf"(?:^|\s){A} 매수 (\S+?)\(매도 (\S+?)\) / {H} 매수 (\S+?)\(매도 (\S+?)\)", b)
        if m:
            out.append(("Kalshi 사는 값", (m.group(1), f"파는 값 {m.group(2)}"), (m.group(3), f"파는 값 {m.group(4)}"), "", "승패 계약 · 수수료 미반영 · 사는 값 = 그대로 본전 확률"))
            n = _pair(b, A, H, r"중간값을 합 100% 로 맞추면 ", r"([\d.]+%)")
            if n:
                out.append(("Kalshi 중간값(합 100%)", n[0], n[1], "", "사는 값과 파는 값의 가운데를 두 팀 합 100% 로 맞춘 값"))
        else:
            out.append(("Kalshi 승패 가격", b, None, "", ""))
    ln = d.get("fpi")
    if ln:
        b = _tail(ln)
        n0 = len(out)
        p = _pair(b, A, H, "경기 승률 ", r"([\d.]+%)")
        if p:
            out.append(("ESPN 경기 승률", p[0], p[1], "", "ESPN 자체 모델 · 우리 예측·시장 확률과 다른 값"))
        m = re.search(rf"FPI {A} {_RK} / {H} {_RK}", b)
        if m:
            va, ra, vh, rh = m.groups()
            out.append(("ESPN 전력 지수(FPI)", (va, ra), (vh, rh), _hi(va, vh, A, H), "ESPN Football Power Index · 큰 값이 좋음 · 앞으로 값만 쌓는다(검정에 안 씀)"))
            x = re.search(r"차 ([A-Z]{2,3} \S+?)\(([^)]*)\)", b)
            if x:
                out.append(("FPI 차", f"{x.group(1)} — {x.group(2)}", None, "", ""))
        e = [(lab, _pair(b, A, H, k, r"(\d+위|—)")) for lab, k in (("공격", "공격 "), ("수비", "수비 "), ("스페셜팀", "스페셜팀 "))]
        if any(v for _, v in e):
            out.append(("ESPN 효율 순위",) + tuple(" · ".join(f"{lab} {v[i] if v else '—'}" for lab, v in e) for i in (0, 1)) + ("", "ESPN 이 매긴 32팀 중 순위"))
        if len(out) == n0:
            out.append(("ESPN 전력 지수(FPI)", b, None, "", ""))
    ln = d.get("tend")
    if ln:
        b = _tail(ln)
        n0 = len(out)
        m = re.search(rf"스페셜팀 EPA/경기 {A} {_RK} / {H} {_RK}", b)
        if m:
            va, ra, vh, rh = m.groups()
            out.append(("스페셜팀 EPA/경기", (va, ra), (vh, rh), _hi(va, vh, A, H), "킥오프·펀트·필드골·추가점에서 경기당 번 기대 점수(자기 공 플레이 − 상대 공 플레이)"))
        m = re.search(rf"기대 대비 패스 비율 {A} (?:{_RK}|(—)) / {H} (?:{_RK}|(—))", b)
        if m:
            g_ = m.groups()
            out.append(("기대 대비 패스 비율", (g_[0], g_[1]) if g_[0] else "—", (g_[3], g_[4]) if g_[3] else "—", "", "다운·거리·점수로 예상한 것보다 패스를 더 고르는 정도 · 높을수록 패스 위주 · 좋고 나쁨이 아니라 성향"))
        if len(out) == n0:
            out.append(("스페셜팀·패스 성향", b, None, "", ""))
    return out


def _hi(va, vh, A, H):
    try:
        a, h = float(va), float(vh)
    except ValueError:
        return ""
    return "" if a == h else A if a > h else H


_NEWS = re.compile(r"^↳\s+([A-Z]{2,3}) (뉴스|공식 이동): (.*)$")
_SEP = re.compile(r" \| (?=\d\d-\d\d )")      # 제목 안의 「|」 는 안 자른다


def news(ls):
    """📰 줄 묶음 → ({팀: {"뉴스": [(때, 글)], "공식 이동": […]}}, [키워드], [못 읽은 줄]) · 「해당 없음」·「수집 실패」 는 때 = ""."""
    T, raw = {}, []
    m = re.search(r"⚠️ 키워드: (.*):$", ls[0]) if ls else None
    for x in ls[1:]:
        n = _NEWS.match(x)
        if not n:
            raw.append(x.lstrip("↳ ").strip())
            continue
        t, k, body = n.groups()
        it = []
        for p in _SEP.split(body):
            q = re.match(r"^(\d\d-\d\d(?: \d\d:\d\d)?) (.+)$", p.strip())
            it.append(q.groups() if q else ("", p.strip()))
        T.setdefault(t, {})[k] = it
    return T, [w.strip() for w in m.group(1).split(",") if w.strip()] if m else [], raw


def _cell(v, good):
    v, sub = v if isinstance(v, tuple) else (v, "")
    return (f'<span class="better">{esc(v)}</span>' if good else esc(v)) + (f' <span class="muted">{esc(sub)}</span>' if sub else "")


def _tm(t, pick):
    return f'<b class="pkw">{esc(t)}</b>' if t == pick else f"<b>{esc(t)}</b>"


def block(d, src, A, H, pick=""):
    """보드 HTML 조각(접힘 칸 하나) — d = extract() 결과. 줄이 없으면 빈 문자열."""
    if not d:
        return ""
    srcl = esc(src.replace(".md", ""))
    names = [n for k, n in (("news", "팀 소식"), ("kalshi", "Kalshi 가격"), ("fpi", "ESPN 전력 지수"), ("tend", "스페셜팀·패스 성향")) if d.get(k)]
    T, kw, raw = news(d["news"]) if d.get("news") else ({}, [], [])
    out = [f'<div class="wdcap">값만(예측 확률·★·판단·스프레드 픽 근거 아님) · {srcl} 기준</div>']
    if d.get("news"):
        cols = ""
        for t in (A, H):
            x = T.get(t) or {}
            part = ""
            for k, lab in (("뉴스", "뉴스 제목"), ("공식 이동", "공식 선수 이동")):
                li = "".join("<li>" + ('<span class="muted num">' + esc(w) + "</span> " if w else "") + esc(s) + "</li>" for w, s in x.get(k, []))
                part += f'<div class="wdh">{_tm(t, pick)} {lab}</div><ul>' + (li or "<li>줄 없음</li>") + "</ul>"
            cols += f"<div>{part}</div>"
        out.append(f'<div class="bth">팀 소식 · 공식 선수 이동 <span class="muted">— ESPN 영어 원문 · 뉴스는 발표 시각(PT) · 이동은 날짜만 · 킥오프 전 것만</span></div><div class="wdn">{cols}</div>'
                   + "".join(f'<div class="wdcap">{esc(r)}</div>' for r in raw))
    rs = rows(d, A, H)
    if rs:
        hd = "".join(f"<th>{w} {_tm(t, pick)}</th>" for w, t in (("원정", A), ("홈", H)))
        tb = "".join(f'<tr><td class="k" title="{esc(tip)}">{esc(k)}</td>'
                     + (f'<td colspan="2">{esc(va)}</td>' if vh is None else f"<td>{_cell(va, good == A)}</td><td>{_cell(vh, good == H)}</td>") + "</tr>"
                     for k, va, vh, good, tip in rs)
        out.append('<div class="bth">가격 · 전력 지수 · 성향</div>'
                   f'<div class="bt"><table><thead><tr><th>항목</th>{hd}</tr></thead><tbody>{tb}</tbody></table></div>')
        cap = []
        if d.get("kalshi"):
            cap.append("Kalshi = 승패 계약 가격(수수료 미반영 · 사는 값 = 그대로 본전 확률)")
        if d.get("fpi"):
            cap.append("전력 지수(FPI) = ESPN 자체 모델")
        if d.get("tend"):
            m = re.search(r"올해 \d+주 전까지 정규시즌", d["tend"])
            n = re.search(r"순위 = (\d+팀 중 큰 값 1위)", d["tend"])
            cap.append("스페셜팀 EPA = 킥오프·펀트·필드골·추가점에서 경기당 번 기대 점수")
            cap.append("기대 대비 패스 비율 = 상황으로 예상한 것보다 패스를 더 고르는 정도(높을수록 패스 위주 — 좋고 나쁨이 아니라 성향)")
            cap += [x for x in (f"두 값의 순위 = {n.group(1)}" if n else "", m.group(0) if m else "") if x]
        out.append(f'<div class="wdcap">{esc(" · ".join(cap))}</div>')
    kws = f' <span class="muted">— 뉴스 키워드: {esc(", ".join(kw))}</span>' if kw else ""
    return (f'<div class="wdb"><details><summary><b>{esc(" · ".join(names))}</b>{kws} <span class="muted">(눌러서 펼치기)</span></summary>'
            + "".join(out) + "</details></div>")

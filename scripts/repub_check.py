# -*- coding: utf-8 -*-
"""repub_check.py — 경기 절 「- 🔁 재발행 판정」 줄(2026-12-26 Paul 「진행해」 · 「더개선할점 찾아서 부탁」 2번).

재발행은 아래 다섯 가지 중 하나라도 직전 발행과 달라졌을 때만 한다(11/15 「재발행은 바뀐 경기만」 을 값으로 고정 — 배당이 1~2%p 움직인 것만으로는 다시 쓰지 않는다).
  ① 이길 팀  ② 별 등급  ③ 판단(소액 관심 근거 ML 각도 A4·A5·A8 이 예측 승자 쪽에 새로 생김/사라짐)
  ④ 스프레드 픽(팀·라인·없음)  ⑤ 주전(스냅 60%+) 결장 수 또는 예상 QB
  (④ 는 12/27 스프레드 픽 중단 뒤 다이제스트·발행문에 줄이 없다 — 줄이 있을 때만 비교하고, 없으면 글에서도 빼고 「네 가지」 로 적는다)
직전 발행 = 그 경기 절이 들어 있는 가장 늦은 data/2026-wNN/발행-*.md · 결장 수·QB·각도의 그때 값 = 그 발행문의 기준판 스냅샷(DIGEST-MMDD-HHMM.md).
값만 — 예측 확률·★·판단·스프레드 픽을 바꾸지 않는다. 글 대 글 비교라 다이제스트 문구가 바뀌면 여기 정규식도 같이 본다(tests/test_nfl.py).
"""
import os, re

PUB_SEC = re.compile(r"(?ms)^(?:#+\s*)?🏈\s*([A-Z]{2,3})@([A-Z]{2,3})\b([^\n]*)\n(.*?)(?=^(?:#+\s*)?🏈|^(?:#+\s*|\*\*)?🏁|\Z)")
ML_ANGLES = ("A4", "A5", "A8")


def _fkey(name):
    """발행-MMDD-HHMM-… / DIGEST-MMDD-HHMM.md → 정렬 키(1~5월은 12월 뒤로 — 17·18주차가 해를 넘는다)."""
    m = re.search(r"-(\d{2})(\d{2})-(\d{4})", name)
    if not m:
        return (0, 0, "")
    mm = int(m.group(1))
    return (mm + 12 if mm < 6 else mm, int(m.group(2)), m.group(3))


def _num(x):
    try:
        return float(x)
    except Exception:
        return None


def _sp(team, line):
    v = _num(line)
    return f"{team} {v:+g}" if team and v is not None else "없음"


def _nk(name):
    """이름 비교 열쇠 — 성 + 이름 첫 글자(접미사 Jr./Sr./II… 뺌). ESPN 별칭(Mike Hall Jr.)과 주간 보고 본명(Michael Hall)을 같은 선수로 본다."""
    t = [x for x in re.sub(r"[.']", "", str(name)).lower().split() if x not in ("jr", "sr", "ii", "iii", "iv", "v")]
    return (t[0][:1] + " " + " ".join(t[1:])) if len(t) > 1 else " ".join(t)


def digest_values(sec):
    """다이제스트 경기 절 글 → dict(winner, pct, stars, sp, angles, miss(원정, 홈), qb(원정, 홈)). 못 읽은 칸은 None."""
    out = dict(winner=None, pct=None, stars=None, sp=None, angles=None, miss=None, qb=None)
    m = re.search(r"🔮 \*\*예측\*\*: 이길 팀 \*\*([A-Z]{2,3}) (\d+)% (★+)\*\*", sec)
    if m:
        out.update(winner=m.group(1), pct=int(m.group(2)), stars=m.group(3))
        # 소수 확률(💵 무비그 줄 「승리 JAX 64.9% / DAL 35.1%」) — 표시 정수 % 와 0.6 안에서 맞을 때만(시장 그대로인 예측). 별 경계 걸침 판정용(verdict).
        r = re.search(r"승리 ([A-Z]{2,3}) (\d+(?:\.\d+)?)% / ([A-Z]{2,3}) (\d+(?:\.\d+)?)%", sec)
        if r:
            pr = {r.group(1): float(r.group(2)), r.group(3): float(r.group(4))}.get(out["winner"])
            if pr is not None and abs(pr - out["pct"]) <= 0.6:
                out["raw"] = pr
    m = re.search(r"(?m)^- 📏 스프레드 픽: (?:\*\*([A-Z]{2,3}) ([+-]?\d+(?:\.\d+)?)\*\*|(없음))", sec)
    if m:
        out["sp"] = "없음" if m.group(3) else _sp(m.group(1), m.group(2))
    m = re.search(r"(?m)^- 🔎 관찰 각도[^\n]*", sec)
    if out["winner"]:
        line = m.group(0) if m else ""
        out["angles"] = sorted({k for k, t in re.findall(r"\b(A\d+) ([A-Z]{2,3}) ML", line) if k in ML_ANGLES and t == out["winner"]})
    m = re.search(r"(?m)^\| 주전 결장[^|]*\|([^|]*?)(\d+)명[^|]*\|([^|]*?)(\d+)명", sec)
    if m:
        out["miss"] = (int(m.group(2)), int(m.group(4)))
        out["miss_final"] = ("Out/Doubtful" in m.group(1), "Out/Doubtful" in m.group(3))   # 최종 지정 단계인가(아니면 연습 불참·보고 전 = 확정 아님)
    qb = re.findall(r"(?m)^- 부상·QB ([A-Z]{2,3}): 예상 QB ([^(·\n]+)", sec)
    if len(qb) == 2:
        out["qb"] = (qb[0][1].strip(), qb[1][1].strip())
    # ★주전 Out/Doubtful 이름(부상·QB 줄의 Out: · Doubtful: 토막에서 「★스냅」 이 붙은 선수) — 수 대신 이름으로 비교한다(세는 방식이 바뀌어도 같은 명단이면 같음)
    nm = []; tms = []
    for tm, line in re.findall(r"(?m)^- 부상·QB ([A-Z]{2,3}): ([^\n]*)", sec):
        s_ = set()
        for seg in line.split(" — "):
            if seg.startswith(("Out: ", "Doubtful: ")):
                for it in re.split(r"(?<=\))\s*·\s*", seg.split(": ", 1)[1]):
                    if "★스냅" in it:
                        s_.add(it.split("(")[0].strip())
        nm.append(s_); tms.append(tm)
    # 2026-12-26 수집 세션 값 보고(CLE@BAL — BAL Hawkins ★75% 가 발행 뒤 ESPN Out 인데 주간 보고 밖이라 「불필요」): 🏥 결장 명단 줄의 ★ 이름(ESPN 명단 Out ∪ 주간 보고 Out)도 합친다.
    m = re.search(r"(?m)^- 🏥 결장 명단[^\n]*", sec)
    if m and len(nm) == 2:
        hosp = m.group(0)
        for i, tm in enumerate(tms):
            sg = re.search(rf"(?:: |/ | ){tm} Out \d+ — (.*?)(?= / [A-Z]{{2,3}} Out \d+ —| · 주중 Q/D| · ★주전 결장| · [A-Z]{{2,3}} ★주전 결장|$)", hosp)
            if not sg:
                continue
            have = {_nk(x) for x in nm[i]}
            for it in re.split(r"(?<=\))\s*·\s*", sg.group(1)):
                it = it.strip()
                if "대체 출전 표본" in it:   # 2026-12-27(수집·발행 세션 제보 · TEN@LV Zavala): 🏥 줄이 ★주전 결장 수·새 정보에서 뺀 선수는 여기서도 세지 않는다(줄마다 1 vs 2)
                    continue
                if it.startswith("★") or "★스냅" in it:
                    name = it.lstrip("★").split("(")[0].strip()
                    if name and _nk(name) not in have:
                        nm[i].add(name); have.add(_nk(name))
    out["miss_names"] = tuple(nm) if len(nm) == 2 else None
    return out


def digest_section(path, game):
    try:
        txt = open(path, encoding="utf-8").read()
    except OSError:
        return None
    m = re.search(r"(?ms)^## " + re.escape(game) + r"\b.*?(?=^## |\Z)", txt)
    return m.group(0) if m else None


def last_pub(wd, game):
    """그 경기 절이 있는 가장 늦은 발행문 → dict(file, pan, winner, pct, stars, judge, sp, snap) 또는 None."""
    try:
        files = sorted((f for f in os.listdir(wd) if f.startswith("발행-") and f.endswith(".md")), key=_fkey, reverse=True)
    except OSError:
        return None
    for f in files:
        try:
            txt = open(os.path.join(wd, f), encoding="utf-8").read()
        except OSError:
            continue
        for m in PUB_SEC.finditer(txt):
            if f"{m.group(1)}@{m.group(2)}" != game:
                continue
            head, body = m.group(3), m.group(4)
            p = re.search(r"(?m)^- 예측:\s*승자\s*([A-Z]{2,3})\s*(\d+)%\s*(★+)", body)
            if not p:
                continue
            j = re.search(r"(?m)^- 판단:\s*(패스|소액 관심|관심)", body)
            s = re.search(r"(?m)^- 스프레드 픽:\s*(?:\*\*)?(?:([A-Z]{2,3})\s*([+-]?\d+(?:\.\d+)?)|(없음))", body)
            pan = re.search(r"판\s+(\d{1,2}):(\d{2})", head)
            return dict(file=f, pan=f"{int(pan.group(1)):02d}{pan.group(2)}" if pan else None, winner=p.group(1), pct=int(p.group(2)), stars=p.group(3),
                        judge=j.group(1) if j else None, sp=None if not s else ("없음" if s.group(3) else _sp(s.group(1), s.group(2))), snap=_base_snap(wd, f, pan))
    return None


def _base_snap(wd, pubfile, pan):
    """발행문의 기준판 스냅샷 — 발행 시각 이전 스냅샷 중 「판 HH:MM」 과 같은 것(없으면 발행 시각 이전 마지막 것)."""
    snaps = sorted((f for f in os.listdir(wd) if re.fullmatch(r"DIGEST-\d{4}-\d{4}\.md", f)), key=_fkey)
    ok = [f for f in snaps if _fkey(f) <= _fkey(pubfile)]
    if not ok:
        return None
    if pan:
        hh = f"{int(pan.group(1)):02d}{pan.group(2)}"
        same = [f for f in ok if f.endswith(f"-{hh}.md")]
        if same:
            return same[-1]
    return ok[-1]


def verdict(wd, game, cur):
    """→ (필요 여부, 사유 목록, 직전 발행 dict|None). cur = digest_values(지금 절)."""
    pub = last_pub(wd, game)
    if not pub:
        return True, ["발행 기록 없음 — 첫 발행"], None
    why = []
    star = None      # 별 등급이 달라졌을 때의 사유 글 — 경계 걸침이면 다른 사유가 있을 때만 붙인다(아래)
    if cur["winner"] and cur["winner"] != pub["winner"]:
        why.append(f'이길 팀 {pub["winner"]} → {cur["winner"]}')
    elif cur["stars"] and cur["stars"] != pub["stars"]:
        star = f'별 {pub["stars"]}({pub["pct"]}%) → {cur["stars"]}({cur["pct"]}%)'
    if cur["sp"] is not None and pub["sp"] is not None and cur["sp"] != pub["sp"]:
        why.append(f'스프레드 픽 {pub["sp"]} → {cur["sp"]}')
    then = None
    if pub.get("snap"):
        sec = digest_section(os.path.join(wd, pub["snap"]), game)
        then = digest_values(sec) if sec else None
    edge = None
    if star:
        # 2026-12-26 Paul 「둘 다 이대로 진행해」(수집·보드 세션 값 보고 — LAC@MIA 64.8 → 65.0 · JAX@DAL 65.2 → 64.9 가 배당 1~4 로 별만 바뀌어 재발행):
        # 별 등급이 달라도 직전 발행 대비 확률 변화가 1%p 미만이면 그것만으로는 사유가 아니다(나머지 네 조건이 같으면 불필요 · 다른 사유가 있으면 같이 적는다).
        # 확률 = 소수 값(지금 판 · 발행 기준판의 무비그 줄) — 둘 중 하나라도 못 읽으면 표시 정수 % 끼리.
        a, b = cur.get("raw"), (then or {}).get("raw")
        d = abs(a - b) if (a is not None and b is not None and then.get("winner") == cur["winner"]) else abs(cur["pct"] - pub["pct"])
        if d < 1.0:
            edge = (f'별 {pub["stars"]} → {cur["stars"]} 는 경계 걸침(확률 ' + (f"{b:.1f} → {a:.1f}%" if (a is not None and b is not None and then.get("winner") == cur["winner"]) else f'{pub["pct"]} → {cur["pct"]}%')
                    + " · 변화 1%p 미만)")
        else:
            why.append(star)
    if then:
        if cur["miss"] is not None and then["miss"] is not None:
            # 2026-12-26 수집 세션 값 보고(NYG@DET · JAX@DAL): 단계가 다른 값을 맞대던 것 — 지금 최종 지정(Out/Doubtful)이 나온 팀만 비교한다.
            # 연습 불참·보고 전 단계의 수는 확정이 아니라 재발행 사유가 아니다(최종 지정이 나오는 판에서 판정). 직전 발행이 지정 전이었으면 사유에 그렇게 적는다.
            cf = cur.get("miss_final") or (True, True); tf = then.get("miss_final") or (True, True)
            # 2026-12-26 보드 세션 값 보고(CLE@BAL — 세는 방식 수정 e9d32e3 뒤 같은 명단이 「3 → 4」 로 헛 「필요」): 두 판 모두 ★ 이름을 읽었으면 이름으로 비교, 못 읽었으면 수로.
            cn, tn = cur.get("miss_names"), then.get("miss_names")
            byname = lambda i: bool(cn and tn and (cn[i] or tn[i]))   # 이름을 하나도 못 읽은 팀은 수로
            ck, tk = (lambda i: {_nk(x) for x in cn[i]}), (lambda i: {_nk(x) for x in tn[i]})
            # 이름 비교는 단계와 무관(Out·Doubtful·ESPN Out 이름은 연습 불참 수가 아니라 실제 결장) · 수 비교만 「지금 최종 지정」 인 팀으로 제한
            diff = lambda i: (ck(i) != tk(i)) if byname(i) else (cf[i] and cur["miss"][i] != then["miss"][i])
            ch = [i for i in (0, 1) if diff(i)]
            if ch:
                a, h = game.split("@")
                tail = " (최종 지정 발표 — 직전 발행은 지정 전 값)" if any(not tf[i] and cf[i] for i in ch) else ""
                det = ""
                nc = lambda v, i, src: len(src[i]) if byname(i) else v[i]
                if any(byname(i) for i in ch):
                    bits = []
                    for i in ch:
                        if byname(i):
                            add = sorted(x for x in cn[i] if _nk(x) not in tk(i)); rem = sorted(x for x in tn[i] if _nk(x) not in ck(i))
                            bits.append((a, h)[i] + (" 새로 " + "·".join(add) if add else "") + (" 빠짐 " + "·".join(rem) if rem else ""))
                    det = " — " + " / ".join(bits)
                why.append(f'주전 결장 수 {a} {nc(then["miss"], 0, tn)} / {h} {nc(then["miss"], 1, tn)} → {a} {nc(cur["miss"], 0, cn)} / {h} {nc(cur["miss"], 1, cn)}{det}{tail}')
        if cur["qb"] and then["qb"] and cur["qb"] != then["qb"]:
            for t, o, n in zip(game.split("@"), then["qb"], cur["qb"]):
                if o != n:
                    why.append(f"{t} 예상 QB {o} → {n}")
    if cur["angles"] is not None:
        if pub["judge"] in ("소액 관심", "관심") and not cur["angles"]:
            why.append("소액 관심 근거 ML 각도 사라짐")
        elif pub["judge"] == "패스" and cur["angles"] and then is not None and not (then["angles"] or []):
            why.append(f'소액 관심 근거 ML 각도 새로 생김({"·".join(cur["angles"])})')
    if edge:
        if why:
            why.insert(0, star + " — 경계 걸침(확률 변화 1%p 미만)이라 이것만으로는 사유 아님")
        else:
            pub["edge"] = edge
    return bool(why), why, pub


def line(wd, game, sec):
    cur = digest_values(sec)
    if not cur["winner"]:
        return None
    need, why, pub = verdict(wd, game, cur)
    head = f"- 🔁 재발행 판정(값만 — 이길 팀·별 등급·판단 근거 각도·{'스프레드 픽·' if cur['sp'] is not None else ''}주전 결장 수와 예상 QB 중 하나라도 직전 발행과 다를 때만 다시 쓴다 · 배당만 움직인 것은 다시 쓰지 않음 · 별만 바뀌고 확률 변화가 1%p 미만이면 다시 쓰지 않음): "
    if not pub:
        return head + "**필요** — " + why[0]
    m = re.search(r"발행-(\d{2})(\d{2})-(\d{2})(\d{2})", pub["file"])
    when = f"{m.group(1)}-{m.group(2)} {m.group(3)}:{m.group(4)}" if m else pub["file"]
    sp = f' · 스프레드 픽 {pub["sp"] or "줄 없음"}' if pub["sp"] is not None or cur["sp"] is not None else ""      # 둘 다 없음 = 중단(12/27) — 「스프레드 픽 ?」 로 나오던 것(12/28 수집 제보)
    base = f'직전 발행 {when}({pub["winner"]} {pub["pct"]}% {pub["stars"]} · 판단 {pub["judge"] or "?"}{sp})'
    same = "다섯" if pub["sp"] is not None and cur["sp"] is not None else "네"
    if need:
        return head + "**필요** — " + " · ".join(why) + f" · {base}"
    return head + f'불필요 — {base} 대비 {same} 가지 같음(지금 {cur["winner"]} {cur["pct"]}% {cur["stars"]}{" · " + pub["edge"] + " — 재발행 사유 아님" if pub.get("edge") else ""}) · 발행 세션은 「{game} 는 {when} 발행 그대로」 한 줄만'


def annotate(L, wd, started=()):
    """다이제스트 줄 목록 L 의 경기 절마다 판정 줄을 🆕 줄(없으면 🔮 블록) 바로 뒤에 넣는다. 시작한 경기는 넣지 않는다."""
    idx = [i for i, s in enumerate(L) if re.match(r"## [A-Z]{2,3}@[A-Z]{2,3}\b", s)]
    out, ins = list(L), []
    for n, i in enumerate(idx):
        j = idx[n + 1] if n + 1 < len(idx) else len(L)
        game = re.match(r"## ([A-Z]{2,3}@[A-Z]{2,3})", L[i]).group(1)
        if game in started:
            continue
        ln = line(wd, game, "\n".join(L[i:j]))
        if not ln:
            continue
        at = next((k for k in range(i, j) if L[k].startswith("- 🆕")), None)
        if at is None:
            at = next((k for k in range(i, j) if "🔮 **예측**" in L[k]), None)
            if at is None:
                continue
            while at + 1 < j and L[at + 1].startswith("    ↳"):
                at += 1
        ins.append((at + 1, ln))
    for at, ln in sorted(ins, reverse=True):
        out.insert(at, ln)
    return out


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    wd = sys.argv[1]
    txt = open(os.path.join(wd, sys.argv[2] if len(sys.argv) > 2 else "DIGEST.md"), encoding="utf-8").read()
    for m in re.finditer(r"(?ms)^## ([A-Z]{2,3}@[A-Z]{2,3})\b.*?(?=^## |\Z)", txt):
        print(m.group(1), "|", (line(wd, m.group(1), m.group(0)) or "읽지 못함").split("): ", 1)[-1])

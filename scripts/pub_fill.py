# -*- coding: utf-8 -*-
"""pub_fill.py — 간결판 발행문(2026-12-24 Paul 「이대로 진행해」 · 발행_세션_지침 「간결판」)에서 빠진 표를 보드가 다이제스트에서 채운다.

간결판은 「- 선수 표: 보드에 실림」「- 수비 표: 보드에 실림」 한 줄만 남기고 팀 비교·선수 비교는 한 문장이 된다. 보드의 그 표들은 발행문 줄을 읽어 그리던 것이라
그대로 두면 보드에서도 사라진다 → 그 경기 킥오프 전 마지막 다이제스트 판의 표·줄을 발행문이 옮기던 모양 그대로 끼워 넣는다(다시 계산하지 않음 · 네트워크 없음).
발행문에 표가 이미 있으면(옛 형식) 손대지 않는다. 다이제스트에도 표가 없으면 「보드에 실림」 대신 없다고 적는다(지어내지 않음). 전부 값만."""
import os, re
import backup_board as BB

FROM_WEEK = 16
_EMO = re.compile("[\U0001F300-\U0001FAFF\u2600-\u2604\u2606-\u27BF\uFE0F\u24D8\u200D]")
_RANK = {"중대": 0, "경미": 1, "근접": 2}
MAX_COMP = 7   # 옛 발행문의 팀 비교 줄 수와 같게


def section(wd, g):
    """→ (경기 절 줄 목록, 판 파일) · 킥오프 전 마지막 판 중 선수 표가 있는 판 · 없으면 ([], "")."""
    A, H = g["away"], g["home"]
    m = re.match(r"\w+ (\d\d)-(\d\d)", g.get("kickoff_et", ""))
    hm = re.match(r"(\d\d):(\d\d)", g.get("kickoff_pt", ""))
    ko = (int(m.group(1)) + 12 if int(m.group(1)) < 6 else int(m.group(1)), int(m.group(2)), int(hm.group(1)), int(hm.group(2))) if m and hm else None
    try:
        names = os.listdir(wd)
    except OSError:
        return [], ""
    snaps = sorted((k, f) for f in names for k in [BB._dig_key(f)] if k)
    for f in [f for k, f in snaps if ko is None or k < ko][::-1]:
        sec = re.search(BB._SEC.format(a=re.escape(A), h=re.escape(H)), BB._read(os.path.join(wd, f)))
        if sec and f"| {A} 선수 |" in sec.group(0):
            return sec.group(0).splitlines(), f
    return [], ""


def _table(ls, head):
    """「| head |」 로 시작하는 표의 줄들(머리·구분 줄 포함)."""
    i = next((j for j, x in enumerate(ls) if x.startswith(f"| {head} |")), None)
    out = []
    for x in ls[i:] if i is not None else []:
        if not x.startswith("|"):
            break
        out.append(x)
    return out if len(out) > 2 else []


def _cells(row):
    return [c.strip() for c in row.strip().strip("|").split("|")]


def _clean(s):
    return re.sub(r"  +", " ", _EMO.sub("", s).replace("**", "")).strip()


def _val(v):
    return re.sub(r" · (\d+)위\([^)]*\)", r"(\1위)", v)


def stat_rows(ls):
    """📊 스탯 비교 표의 칸 목록."""
    i = next((j for j, x in enumerate(ls) if x.startswith("- 📊 **스탯 비교")), None)
    if i is None:
        return []
    k = next((j for j in range(i + 1, len(ls)) if ls[j].startswith("| 항목 |")), None)
    out = []
    for x in ls[k + 2:] if k is not None else []:
        if not x.startswith("|"):
            break
        out.append(_cells(x))
    return out


def comp_lines(ls, A, H):
    """「  - 항목: A 값 vs H 값 — 격차 · 작년 …」 — 차이 큰 순."""
    out = []
    for r in stat_rows(ls):
        g = r[4].split(" · ")[0] if len(r) > 5 else ""
        if g in _RANK:
            out.append((_RANK[g], f"  - {r[0]}: {A} {_val(r[1])} vs {H} {_val(r[2])} — {r[4]} · 작년 {r[5]}" + (" · 운 지표라 근거 아님" if "턴오버" in r[0] else "")))
    return [x for _, x in sorted(out, key=lambda z: z[0])][:MAX_COMP]


def player_lines(ls):
    """선수 비교 — QB · 리시버 · 러닝백(📌 결론 재료의 선수 핵심) · 키커(스탯 비교 표)."""
    out = []
    m = next((m for x in ls if x.startswith("- 📌") for m in [re.search(r"선수 핵심: QB (.*?) · 타깃 1위 (.*?) · 캐리 1위 (.*?) · ★주전", x)] if m), None)
    if m:
        out += [f"  - {lab}: {_clean(v)}" for lab, v in zip(("QB", "리시버(타깃 1위)", "러닝백(캐리 1위)"), m.groups())]
    k = next((r for r in stat_rows(ls) if r[0].startswith("키커") and len(r) > 2), None)
    if k:
        out.append("  - 키커: " + " vs ".join(x.split(" · 50야드")[0] for x in k[1:3]))
    h = next((m.group(1) for x in ls if x.startswith("- 🔷") for m in [re.search(r"시장이 이미 반영\): (.*)$", x)] if m), "")
    if h:   # 육각형 그림 옆 표에 없는 것 — 맞대결 값 · 결장으로 깎인 꼭짓점 · 커버리지 상한(A14 · 발행 세션과 같은 말로 풀어 씀)
        h = re.sub(r"(\w+) 커버리지 상한 적용\(결장으로는 못 오름 — 뛰는 선수만으로는 (\d+) 이지만 전원 가용 값 (\d+) 로 표시\)",
                   r"\1 커버리지는 주전 커버리지 선수가 빠져 후보 기록만 보면 \2 이지만 올려 읽지 않는다(전원 가용 값 \3 로 둠)", h)
        out.append("  - 선수 육각형(이번 주 뛰는 선수만 · 0~100 · 50 = 리그 평균 · 값만): " + _clean(h))
    return out


def sack_line(ls):
    x = next((x for x in ls if x.startswith("- 🧱 색 맥락")), "")
    m = re.match(r"- 🧱 색 맥락\(.*?\): (.*)$", x)
    return "- 색 맥락: " + _clean(m.group(1)) if m else ""


def _has_table(body, kind):
    return re.search(rf"(?m)^\s*\|\s*[A-Z]{{2,3}} {kind}\s*\|", body) is not None


def _dig_label(f):
    m = re.match(r"DIGEST-(\d\d)(\d\d)-(\d\d)(\d\d)", f)
    return "{}/{} {}:{}".format(*m.groups()) if m else f


def fill(body, wd, g):
    """발행문 경기 절 → 빠진 표를 채운 절. 선수 표·수비 표가 둘 다 있으면 그대로 돌려준다."""
    need = [k for k in ("선수", "수비") if not _has_table(body, k)]
    if not need:
        return body
    A, H = g["away"], g["home"]
    ls, f = section(wd, g)
    src = f"  ↳ 아래 표 = 다이제스트 {_dig_label(f)}판 값 그대로(발행문에는 요약만 · 값만)" if ls else ""
    tabs = {k: [t for t in (_table(ls, f"{A} {k}"), _table(ls, f"{H} {k}")) if t] for k in need}
    sack = sack_line(ls) if not re.search(r"(?m)^- 색 맥락", body) else ""

    def block(kind):
        t = tabs[kind]
        if len(t) < 2:
            return [f"- {kind} 표 없음 — 다이제스트에 이 경기 표가 없어 싣지 못했습니다."]
        return [f"- {kind} 표:", "", *t[0], "", *t[1], ""]
    out, done = [], set()
    for ln in body.splitlines():
        m = re.match(r"^- (선수 표|수비 표|팀 비교|선수 비교)\s*(?:\([^)]*\))?\s*[:：]", ln)
        lab = m.group(1) if m else ""
        if lab in ("선수 표", "수비 표") and lab[:2] in need:
            out += block(lab[:2]); done.add(lab[:2])
            if lab == "수비 표" and sack:
                out.append(sack); sack = ""
            continue
        out.append(ln)
        extra = comp_lines(ls, A, H) if lab == "팀 비교" else player_lines(ls) if lab == "선수 비교" else []
        if extra and "선수" in need and ln.rstrip()[-1] not in ":：":   # 한 문장으로 줄인 줄에만(옛 형식은 아래에 줄이 이미 있다)
            out += [src] + extra
    for k in need:   # 발행문에 라벨 줄까지 없으면 맨 끝에
        if k not in done:
            out += block(k)
    return "\n".join(out + ([sack] if sack else []))

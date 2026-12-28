"""team_track.py — 팀별 추적 한 줄(2026-11-16 Paul 「nba 팀별로 추적기는 발행문에는 안보이는데」 → 「nfl도 넣어」 — 추적기 엑셀 「팀별」 시트 값을 다이제스트·발행문에도).
    python scripts/team_track.py PIT CIN
값만(예측 확률·★·판단 근거 아님). 올 시즌 · 승자 예측 = 정식 발행 + 발행 기록 없던 주는 시장 승자 소급(킥오프 뒤 기록용 제외) · 스프레드 = 마감(기록 시점) 홈 라인.
tracker_xlsx.game_rows/team_table 과 같은 계산 — 엑셀 「팀별」 시트와 같은 값."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
_T = {}


def table():
    if "v" not in _T:
        import tracker_xlsx as TX
        import picks as P
        rows = TX.game_rows()
        t = {r[0]: r for r in TX.team_table(rows)}
        sp = {}
        for r in P.rd(P.PICKS):
            if r.get("grade") == P.SP_GRADE and r.get("result") in ("W", "L", "P"):
                d = sp.setdefault(str(r["side"]).split()[0], {"W": 0, "L": 0, "P": 0}); d[r["result"]] += 1
        _T["v"] = (t, sp)
    return _T["v"]


def expected(t, k):
    """k = "for"(우리가 승자로 예측) · "ag"(상대를 승자로 예측) → (시장 기대 승수, 실제 승 − 기대) 또는 None. 2026-12-28 Paul 「둘 다 이대로 진행해」 · 값만(과거 검정 = team_carry_bt.py 통과 못 함)."""
    r = table()[0].get(t); i = 17 if k == "for" else 19
    return None if not r or r[i] is None else (r[i], r[i + 1])


def exp_txt(t, k):
    x = expected(t, k)
    return f"(시장 기대 {x[0]:.1f}승, {x[1]:+.1f})" if x else ""


def team_line(t, show_sp=True, exp=False):
    """exp=True 면 두 예측 성적 뒤에 (시장 기대 n승, ±m) 을 붙인다."""
    tb, sp = table(); ex = exp_txt if exp else (lambda _t, _k: "")
    r = tb.get(t)
    if not r:
        return f"{t} — 기록 없음"
    bits = [f"전적 {r[1]}", f"우리가 승자로 예측 {r[2]}{ex(t, 'for')}", f"상대를 승자로 예측 {r[4]}{ex(t, 'ag')}", f"팀 스프레드 {r[8]}"]
    if show_sp and t in sp:   # 2026-12-27 스프레드 픽 중단 — 그 뒤 킥오프 경기는 digest_line 이 뺀다
        d = sp[t]; bits.append(f"스프레드 픽이 이 팀일 때 {d['W']}-{d['L']}" + (f"-{d['P']}" if d["P"] else ""))
    return f"{t} — " + " · ".join(bits) + (" · 표본 적음" if r[16] else "")


def digest_line(a, h, show_sp=True):
    return ("- 📒 팀별 기록(올 시즌 · 우리 예측 = 정식 발행 + 발행 기록 없던 주는 시장 승자 소급 · 값만 — 예측 확률·★·판단 근거 아님 · 시장 기대 = 그 경기들의 마감 시장 확률을 더한 승수 · 추적기 엑셀 「팀별」 시트와 같은 값): "
            + team_line(a, show_sp, True) + " / " + team_line(h, show_sp, True))


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    print(digest_line(*(sys.argv[1:3] if len(sys.argv) >= 3 else ("LAC", "BAL"))))

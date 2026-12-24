# -*- coding: utf-8 -*-
"""2026-12-24 간결판 발행문 — 「보드에 실림」 표를 보드가 다이제스트에서 채운다(pub_fill). 옛 형식은 그대로 · 없는 값은 없다고 적는다."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import pub_fill as PF

G = dict(away="HOU", home="PHI", kickoff_et="Thu 12-24 20:15", kickoff_pt="17:15")
P = "| {} 선수 | 역할 | 상태 |\n|---|---|---|\n| {} | QB | {} |\n"
D = "| {} 수비 | 역할 | 상태 |\n|---|---|---|\n| {} | 패스러시 | — |\n"
STAT = ("- 📊 **스탯 비교(말로)**:\n\n| 항목 | HOU | PHI | 뜻 | 격차 | 2025 |\n|---|---|---|---|---|---|\n"
        "| 득점(경기당) | 23.1점 · 15위(중간) | 18.6점 · 29위(하위) | 뜻 | 경미 · HOU 쪽(63% · 시장 63%) | HOU 23.8점 / PHI 22.3점 |\n"
        "| 러시 공격 | -0.1 · 32위(하위) | -0.1 · 29위(하위) | 뜻 | 차이 없음 | 작년 |\n"
        "| 패스 공격 | +0.09 · 11위(중간) | -0.07 · 27위(하위) | 뜻 | 중대 · HOU 쪽(77% · 시장 72%) | HOU +0.06 / PHI +0.07 |\n"
        "| 키커(2024~26) | A FG 89% · 50야드+ 77% | B FG 82% · 50야드+ 50% | 뜻 | |\n")


def digest(st="—", tables=True):
    s = "## HOU@PHI  Thu\n\n" + STAT + "\n"
    if tables:
        s += P.format("HOU", "C.Stroud", st) + "\n" + P.format("PHI", "T.McKee", "—") + "\n" + D.format("HOU", "W.Anderson") + "\n" + D.format("PHI", "M.Ojomo") + "\n"
    return s + "- 🧱 색 맥락(값만 — 방향 근거 아님): 수비 색률(1위 = 많이 냄 · 🛡️ 수비 표와 다름) HOU 7.8% / PHI 6.2%\n\n## GB@CHI  Fri\n"


SHORT = "- 예측: 승자 HOU 72%\n- 팀 비교: HOU 가 앞섬.\n- 선수 비교: QB 효율.\n- 선수 표: 보드에 실림(값만 · 이 경기 칸).\n- 수비 표: 보드에 실림(값만 · 이 경기 칸).\n- 변수:\n  - 없음"


def test_short_is_filled_from_last_pre_kickoff_snapshot(tmp_path):
    (tmp_path / "DIGEST-1224-1418.md").write_text(digest("Q"), encoding="utf-8")
    (tmp_path / "DIGEST-1224-1617.md").write_text(digest("Out"), encoding="utf-8")
    (tmp_path / "DIGEST-1224-1730.md").write_text(digest("킥오프뒤"), encoding="utf-8")
    t = PF.fill(SHORT, str(tmp_path), G)
    assert "보드에 실림" not in t and "킥오프뒤" not in t and "| C.Stroud | QB | Out |" in t
    ls = t.splitlines()
    i = [ls.index(x) for x in ("- 선수 표:", "- 수비 표:")] + [next(j for j, x in enumerate(ls) if x.startswith(p)) for p in ("- 색 맥락: 수비 색률(1위 = 많이 냄 · 수비 표와 다름)", "- 변수:")]
    assert i == sorted(i)
    assert all(f"| {x} |" in t for x in ("HOU 선수", "PHI 선수", "HOU 수비", "PHI 수비"))
    assert "12/24 16:17판" in t
    a, b = t.index("  - 패스 공격: HOU +0.09(11위) vs PHI -0.07(27위) — 중대"), t.index("  - 득점(경기당): HOU 23.1점(15위) vs PHI 18.6점(29위) — 경미")
    assert a < b and "러시 공격" not in t and "  - 키커: A FG 89% vs B FG 82%" in t


def test_old_format_untouched(tmp_path):
    (tmp_path / "DIGEST-1224-1418.md").write_text(digest(), encoding="utf-8")
    old = "- 선수 표:\n\n" + P.format("HOU", "x", "—") + "\n- 수비 표:\n\n" + D.format("HOU", "y")
    assert PF.fill(old, str(tmp_path), G) == old


def test_missing_tables_say_so(tmp_path):
    (tmp_path / "DIGEST-1224-1418.md").write_text(digest(tables=False), encoding="utf-8")
    t = PF.fill(SHORT, str(tmp_path), G)
    assert "보드에 실림" not in t and "- 선수 표 없음" in t and "- 수비 표 없음" in t

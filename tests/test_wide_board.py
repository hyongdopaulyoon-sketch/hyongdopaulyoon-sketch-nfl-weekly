# -*- coding: utf-8 -*-
"""2026-12-24 보드 접힘 칸(wide_board) — 다이제스트 📰💱🧮📐 줄 읽기 · 킥오프 전 마지막 판 · 실패 문구는 그대로."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import wide_board as WB
import wide_values as WV

NEWS = ["- 📰 팀 소식 · 공식 선수 이동(ESPN · 값만 — 예측 확률·★·판단·스프레드 픽 근거 아님) ⚠️ 키워드: PHI QB 선발 변경, PHI 부상자 명단/시즌 아웃:",
        "↳ HOU 뉴스: 12-24 03:00 A <b> | B title | 12-20 16:47 Second",
        "↳ HOU 공식 이동: 최근 10일 해당 없음",
        "↳ PHI 뉴스: 수집 실패(URLError)",
        "↳ PHI 공식 이동: 12-23 Placed RB X on injured reserve. | 12-21 Signed Y."]
KAL = "- 💱 Kalshi 승패 가격(값만 — 예측 확률·★·판단 근거 아님 · 수수료 미반영 · 매수 = 지금 사는 값 = 그대로 본전 확률): HOU 매수 73¢(매도 72¢) / PHI 매수 28¢(매도 27¢) · 중간값을 합 100% 로 맞추면 HOU 72.5% / PHI 27.5%"
FPI = ("- 🧮 ESPN 전력 지수 FPI(값만 — 과거 값은 경기 뒤 고쳐졌을 수 있어 검정에 쓰지 않음): 경기 승률 HOU 74.3% / PHI 25.5% · FPI HOU +1.2(13위) / PHI -6.5(28위) · "
       "차 HOU +7.7(중립 구장 기준 점수 차) · 효율 순위 공격 HOU 11위 / PHI 27위 · 수비 HOU 14위 / PHI 27위 · 스페셜팀 HOU 11위 / PHI 15위")
G = {"away": "HOU", "home": "PHI", "kickoff_et": "Thu 12-24 20:15", "kickoff_pt": "17:15"}


def _tend(monkeypatch, poe=3.7):
    T = {"HOU": {"g": 14, "st": 0.24, "st_rk": 15, "poe": poe, "poe_rk": 5}, "PHI": {"g": 14, "st": 0.37, "st_rk": 12, "poe": -2.2, "poe_rk": 19}}
    monkeypatch.setattr(WV, "st_pass_rows", lambda s, w: T)
    return WV.tendency_line("HOU", "PHI", 16)


def test_rows(monkeypatch):
    r = {k: (a, h, good) for k, a, h, good, _ in WB.rows({"kalshi": KAL, "fpi": FPI, "tend": _tend(monkeypatch)}, "HOU", "PHI")}
    assert r["Kalshi 사는 값"] == (("73¢", "파는 값 72¢"), ("28¢", "파는 값 27¢"), "") and r["Kalshi 중간값(합 100%)"][:2] == ("72.5%", "27.5%")
    assert r["ESPN 경기 승률"] == ("74.3%", "25.5%", "") and r["ESPN 전력 지수(FPI)"] == (("+1.2", "13위"), ("-6.5", "28위"), "HOU")
    assert r["FPI 차"][:2] == ("HOU +7.7 — 중립 구장 기준 점수 차", None)
    assert r["ESPN 효율 순위"][:2] == ("공격 11위 · 수비 14위 · 스페셜팀 11위", "공격 27위 · 수비 27위 · 스페셜팀 15위")
    assert r["스페셜팀 EPA/경기"] == (("+0.24", "15위"), ("+0.37", "12위"), "PHI")
    assert r["기대 대비 패스 비율"] == (("+3.7%p", "5위"), ("-2.2%p", "19위"), "")   # 성향 — 강조 없음


def test_failures_stay_as_written(monkeypatch):
    d = {"kalshi": "- 💱 Kalshi 승패 가격: 해당 경기 시장 없음", "fpi": "- 🧮 ESPN 전력 지수 FPI: 계산 실패(KeyError)", "tend": "- 📐 스페셜팀·패스 성향: 값 없음(올해 플레이 기록 없음)"}
    assert [(k, a, h) for k, a, h, _, _ in WB.rows(d, "HOU", "PHI")] == [("Kalshi 승패 가격", "해당 경기 시장 없음", None), ("ESPN 전력 지수(FPI)", "계산 실패(KeyError)", None), ("스페셜팀·패스 성향", "값 없음(올해 플레이 기록 없음)", None)]
    only = WB.rows({"fpi": "- 🧮 ESPN 전력 지수 FPI(값만): 경기 승률 HOU 74.3% / PHI 25.5%"}, "HOU", "PHI")
    assert [x[0] for x in only] == ["ESPN 경기 승률"]                              # 없는 항목은 만들지 않는다
    assert WB.rows({"tend": _tend(monkeypatch, None)}, "HOU", "PHI")[1][1] == "—"


def test_news():
    T, kw, raw = WB.news(NEWS + ["↳ 이상한 줄"])
    assert T["HOU"]["뉴스"] == [("12-24 03:00", "A <b> | B title"), ("12-20 16:47", "Second")] and T["HOU"]["공식 이동"] == [("", "최근 10일 해당 없음")]
    assert T["PHI"]["뉴스"] == [("", "수집 실패(URLError)")] and T["PHI"]["공식 이동"][1] == ("12-21", "Signed Y.")
    assert kw == ["PHI QB 선발 변경", "PHI 부상자 명단/시즌 아웃"] and raw == ["이상한 줄"]


def test_block(monkeypatch):
    d = {"news": NEWS, "kalshi": KAL, "fpi": FPI, "tend": _tend(monkeypatch)}
    h = WB.block(d, "DIGEST-1224-1418.md", "HOU", "PHI", "HOU")
    assert h.startswith('<div class="wdb"><details><summary>') and "<details open" not in h   # 접힌 채로
    assert "A &lt;b&gt; | B title" in h and "수집 실패(URLError)" in h and "DIGEST-1224-1418 기준" in h and "뉴스 키워드: PHI QB 선발 변경" in h
    assert "⚠️" not in h and "올해 16주 전까지 정규시즌" in h and "두 값의 순위 = 2팀 중 큰 값 1위" in h
    assert "background:var(--panel)" in WB.CSS and "td{" not in WB.CSS                      # 표 칸 배경 색 없음
    assert WB.block({}, "", "HOU", "PHI") == ""


def test_extract_only_pre_kickoff_snapshots(tmp_path):
    sec = "## HOU@PHI — x\n- 🧾 …\n    ↳ PHI QB …\n{x}- 🏥 …\n## GB@CHI — y\n"
    full = NEWS[0] + "\n" + "".join("    " + x + "\n" for x in NEWS[1:]) + KAL + "\n" + FPI + "\n"
    (tmp_path / "DIGEST-1224-0607.md").write_text(sec.format(x=""), encoding="utf-8")
    (tmp_path / "DIGEST-1224-1418.md").write_text(sec.format(x=full), encoding="utf-8")
    (tmp_path / "DIGEST-1224-1800.md").write_text(sec.format(x=KAL.replace("73¢", "99¢") + "\n"), encoding="utf-8")   # 킥오프(17:15) 뒤 판
    (tmp_path / "DIGEST.md").write_text(sec.format(x=KAL.replace("73¢", "99¢") + "\n"), encoding="utf-8")
    d, src = WB.extract(str(tmp_path), G)
    assert src == "DIGEST-1224-1418.md" and d == {"news": NEWS, "kalshi": KAL, "fpi": FPI}
    assert WB.extract(str(tmp_path), {"away": "GB", "home": "CHI", "kickoff_et": "Fri 12-25 13:00", "kickoff_pt": "10:00"}) == ({}, "")

# -*- coding: utf-8 -*-
"""2026-12-24 보드 「백업·대체 선수 기록」 표(backup_board) — 다이제스트 🧾 줄 읽기 · 판 고르기(킥오프 전 마지막 판) · 못 읽는 줄은 글로 남김."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import backup_board as BB

HEAD = "- 🧾 백업·대체 선수 기록(값만 — 예측 확률·★·판단·스프레드 픽 근거 아님 · …):"
QB = "↳ PHI QB Tanner McKee(예상 선발 · 올해 드롭백 137 · 2017~ 통산 230): 주로 던진 5경기 팀 1승 4패 · 평균 16.4점 · 스프레드 1-4 · 완성 62% · 시도당 5.9야드 · TD 5·INT 3 · 색 15번(7.1%) · 드롭백당 EPA -0.08"
REC = ("↳ 최근 주로 던진 경기: 2026 8주 @WAS 10-27 패 — 23/34 212야드 TD 0·INT 1·색 5 · 드롭백당 EPA -0.24 · 팀 스프레드 +6 못 넘김 | "
       "2024 18주 vsNYG 20-13 승 — 27/41 269야드 TD 2·INT 0·색 2 · 드롭백당 EPA +0.17 · 팀 스프레드 -3 넘김")
SPL = "↳ PHI 올해 QB별 팀 성적(주로 던진 경기): J.Hurts 5경기 2승 3패 · 평균 18.4점 · 드롭백당 EPA -0.04 · 색 7.8% / M.Rudolph 4경기 2승 1패 1무 · 평균 15.5점 · 드롭백당 EPA -0.04 · 색 4.1%"
COL = "↳ Tanner McKee 대학(ESPN): 2022 STAN 264/426(62.0%) 2,947야드 · 시도당 6.9 · TD 13·INT 8·색 40 / 2021 STAN 206/315(65.4%) 2,327야드 · 시도당 7.4 · TD 15·INT 7·색 24"
SK = ("↳ HOU RB Emari Demercado(뎁스 2번 · 올해 캐리 23 · 같은 자리 결장: David Montgomery): 2017~ 통산 캐리 149 · 캐리당 6.0야드 · 캐리 10+ 경기 4(평균 65야드) · "
      "최근: 2025 9주 @DAL 27-17 승 — 캐리 14 · 79야드 · TD 0 · 팀 스프레드 +3.5 넘김 · 대학(ESPN): 2022 TCU 캐리 121 · 681야드 · 캐리당 5.6 · TD 6")


def test_parse_qb_and_skill():
    it = BB.parse([HEAD, QB, REC, SPL, COL, SK, "↳ ATL QB: 계산 실패(KeyError)"])
    q, s, r = it
    assert q["kind"] == "qb" and q["name"] == "Tanner McKee" and q["info"] == "올해 드롭백 137 · 2017~ 통산 230"
    assert q["f"] == {"g": "5", "wl": "1승 4패", "pts": "16.4점", "ats": "1-4", "cmp": "62%", "ypa": "5.9야드", "tdint": "TD 5·INT 3", "sack": "15번(7.1%)", "epa": "-0.08"}
    assert [x["g"] for x in q["recent"]] == ["2026 8주 @WAS", "2024 18주 vsNYG"] and q["recent"][0]["epa"] == "-0.24" and q["recent"][1]["sp"] == "-3 넘김"
    assert q["split"][1] == ("M.Rudolph", "4", "2승 1패 1무", "15.5", "-0.04", "4.1") and len(q["college"]) == 2
    assert s["kind"] == "skill" and (s["team"], s["pos"], s["name"], s["depth"], s["cur"], s["outs"]) == ("HOU", "RB", "Emari Demercado", "뎁스 2번", "캐리 23", "David Montgomery")
    assert s["f"] == {"tot": "캐리 149", "per": "캐리당 6.0야드", "role": "캐리 10+ 경기 4(평균 65야드)"} and s["recent"][0]["stat"] == "캐리 14 · 79야드 · TD 0"
    assert r == {"kind": "raw", "text": "ATL QB: 계산 실패(KeyError)"}


def test_block_html():
    h = BB.block([HEAD, QB, REC, SPL, COL, SK], "DIGEST-1224-1417.md", "HOU", "PHI", "HOU")
    assert "백업·대체 선수 기록" in h and "Tanner McKee" in h and "Emari Demercado" in h and "DIGEST-1224-1417 기준" in h
    assert '<b class="pkw">HOU</b>' in h and "background" not in h   # 칸 배경 색 없음
    assert "NFL 에서 주로 던진 경기 없음" in BB.block([HEAD, "↳ PIT QB Will Howard(예상 선발 · 올해 드롭백 0 · 2017~ 통산 0): NFL 에서 주로 던진 경기 없음"], "x.md", "CAR", "PIT")
    none = BB.block(["- 🧾 백업·대체 선수 기록: 해당 없음(백업 QB 선발·기록 얇은 대체 러닝백·리시버 없음)"], "DIGEST.md", "A", "B")
    assert "해당 없음" in none and "<table" not in none
    assert BB.block([], "", "A", "B") == ""


def test_extract_picks_last_pre_kickoff_snapshot(tmp_path):
    sec = "## HOU@PHI — x\n- 🏥 …\n{bk}- 🌬️ …\n## GB@CHI — y\n"
    (tmp_path / "DIGEST-1224-0607.md").write_text(sec.format(bk=""), encoding="utf-8")                         # 🧾 없는 옛 판
    (tmp_path / "DIGEST-1224-1417.md").write_text(sec.format(bk=HEAD + "\n    " + QB + "\n"), encoding="utf-8")    # 킥오프 전 마지막 판
    (tmp_path / "DIGEST-1224-1800.md").write_text(sec.format(bk=HEAD + "\n    ↳ 킥오프 뒤 판\n"), encoding="utf-8")  # 킥오프(17:15) 뒤
    (tmp_path / "DIGEST.md").write_text(sec.format(bk=""), encoding="utf-8")
    g = {"away": "HOU", "home": "PHI", "kickoff_et": "Thu 12-24 20:15", "kickoff_pt": "17:15"}
    lines, src = BB.extract(str(tmp_path), g)
    assert src == "DIGEST-1224-1417.md" and lines == [HEAD, QB]
    assert BB.extract(str(tmp_path), {"away": "GB", "home": "CHI", "kickoff_et": "Fri 12-25 16:30", "kickoff_pt": "13:30"}) == ([], "")


def test_extract_stops_before_next_block(tmp_path):
    """🧾 바로 뒤 「- 📰」 줄 아래에도 ↳ 줄이 있다(be8efc2) — 팀 소식이 백업 표에 섞이면 안 됨."""
    news = "- 📰 팀 소식 · 공식 선수 이동(…):\n    ↳ HOU 뉴스: 12-24 03:00 …\n    ↳ PHI 공식 이동: 12-23 …\n- 💱 Kalshi 승패 가격(…): …\n"
    none = "- 🧾 백업·대체 선수 기록: 해당 없음(백업 QB 선발·기록 얇은 대체 러닝백·리시버 없음)"
    (tmp_path / "DIGEST-1224-1417.md").write_text(
        f"## HOU@PHI — x\n{HEAD}\n    {QB}\n{news}- 🏥 …\n## GB@CHI — y\n{none}\n{news}- 🏥 …\n", encoding="utf-8")
    g = {"away": "HOU", "home": "PHI", "kickoff_et": "Thu 12-24 20:15", "kickoff_pt": "17:15"}
    assert BB.extract(str(tmp_path), g)[0] == [HEAD, QB]
    g2 = {"away": "GB", "home": "CHI", "kickoff_et": "Fri 12-25 13:00", "kickoff_pt": "10:00"}
    assert BB.extract(str(tmp_path), g2)[0] == [none]

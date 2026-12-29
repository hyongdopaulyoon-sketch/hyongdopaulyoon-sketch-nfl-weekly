import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import context_blocks as CB   # noqa: E402
import check_nfl as CK        # noqa: E402


def test_ats_uses_nflverse_sign_convention():
    # spread_line 양수 = 홈 페이버릿 · result = 홈 − 원정. 홈 -4.5 에서 홈이 2점 승 → 홈 ATS L, 원정 W
    x = {"home_team": "DAL", "away_team": "TB", "result": "2", "spread_line": "4.5", "total": "50", "total_line": "47.5"}
    assert CB._ats(x, "DAL") == "L" and CB._ats(x, "TB") == "W" and CB._ou(x) == "O"
    x["result"] = "4.5"
    assert CB._ats(x, "DAL") == "P"


def test_h2h_block_counts(monkeypatch):
    monkeypatch.setattr(CB, "_G", [
        {"season": "2025", "week": "9", "game_type": "REG", "gameday": "2025-11-02", "stadium": "Acrisure", "location": "Home", "roof": "outdoors",
         "away_team": "IND", "home_team": "PIT", "away_score": "20", "home_score": "27", "result": "7", "total": "47", "spread_line": "-3.5", "total_line": "51.5"},
        {"season": "2024", "week": "4", "game_type": "REG", "gameday": "2024-09-29", "stadium": "Lucas Oil", "location": "Home", "roof": "closed",
         "away_team": "PIT", "home_team": "IND", "away_score": "24", "home_score": "27", "result": "3", "total": "51", "spread_line": "-2.5", "total_line": "40"},
        {"season": "2019", "week": "1", "game_type": "REG", "gameday": "2019-09-08", "stadium": "x", "location": "Home", "roof": "outdoors",
         "away_team": "PIT", "home_team": "IND", "away_score": "0", "home_score": "3", "result": "3", "total": "3", "spread_line": "0", "total_line": "40"},
    ])
    L = CB.h2h_block("IND", "PIT")
    body = "\n".join(L)
    assert "2019" not in body                                   # 3시즌 창 밖
    assert "전적 IND 1-1 PIT(2경기)" in body and "PIT 홈에서 IND 0-1 PIT(1경기)" in body
    assert "IND ATS 1-1-0" in body and "O/U 1-1-0" in body


def test_changes_line_reports_only_diffs():
    prev = {"spread_home": "-2.5", "total": "44.5", "ml": "+120/-140", "qb": {"IND": "D.Jones", "PIT": "A.Rodgers"}, "out": {"IND": ["A"], "PIT": []}}
    cur = {"spread_home": "-3.5", "total": "44.5", "ml": "+120/-140", "qb": {"IND": "D.Jones", "PIT": "M.Rudolph"}, "out": {"IND": ["A", "B"], "PIT": []}}
    ln = CB.changes_line(prev, cur, "10-10 04:10")
    assert "스프레드(홈) -2.5 → -3.5" in ln and "PIT 예상 QB A.Rodgers → M.Rudolph" in ln and "IND Out 추가 B" in ln and "총점" not in ln
    assert CB.changes_line({}, cur, "x") is None
    assert CB.changes_line(cur, cur, "x").endswith("없음")


def test_check_nfl_ml_side_pattern():
    assert re.fullmatch(CK.ML_SIDE, "DAL ML -520") and re.fullmatch(CK.ML_SIDE, "IND ML") and not re.fullmatch(CK.ML_SIDE, "DAL -8.5")
    labels = [x[0] for x in CK.MUST_LINES]
    assert "맞대결" in labels and "팀 비교" in labels and "정리" in labels
    assert re.search(CK.LINE_HEAD + "명단", "- **📋 명단**: CIN WR Chase") and re.search(CK.LINE_HEAD + "팀 비교", "**팀 비교** (2025 시즌 6-11 / 7-10)")
    assert CK.COVER_TALK.search("③ 위험 요소는 키 넘버 7입니다") and CK.COVER_TALK.search("8점 차 이상이면 틀린다") and not CK.COVER_TALK.search("득점 26.0점(12위·중간)")


def test_h2h_neutral_site_is_not_home(monkeypatch):
    """2026-12-27: 중립 구장 경기(슈퍼볼 등 · location Neutral)는 「홈에서」 전적에 넣지 않고 표에 「중립」 으로 적는다. 전체 전적·ATS 는 그대로."""
    monkeypatch.setattr(CB, "_G", [
        {"season": "2025", "week": "22", "game_type": "SB", "gameday": "2026-02-08", "stadium": "Allegiant Stadium", "location": "Neutral", "roof": "dome",
         "away_team": "SF", "home_team": "KC", "away_score": "22", "home_score": "25", "result": "3", "total": "47", "spread_line": "-2", "total_line": "47.5"},
        {"season": "2024", "week": "7", "game_type": "REG", "gameday": "2024-10-20", "stadium": "Levi's", "location": "Home", "roof": "outdoors",
         "away_team": "KC", "home_team": "SF", "away_score": "28", "home_score": "18", "result": "-10", "total": "46", "spread_line": "1.5", "total_line": "47"},
    ])
    body = "\n".join(CB.h2h_block("SF", "KC"))
    assert "전적 SF 0-2 KC(2경기)" in body and "KC 홈에서 SF 0-0 KC(0경기 · 중립 구장 1경기 제외)" in body
    assert "Allegiant Stadium(중립 · 명목상 홈 KC · dome)" in body and "Levi's(SF 홈 · outdoors)" in body


def test_changes_line_old_state_out_drop_is_not_release():
    """2026-12-29: 수정 전 판의 상태 파일(rw 칸 없음)과 맞댈 때 Out 목록에서 빠진 이름은 「해제」 가 아니다(지난주 지정이 섞였던 판) — 두 판 모두 rw 가 있으면 종전대로."""
    old = {"spread_home": "-8.5", "total": "51.5", "ml": "+359/-463", "qb": {"BAL": "Jacoby Brissett", "CIN": "Joe Burrow"},
           "out": {"BAL": ["Devontez Walker", "Jaylinn Hawkins", "Mike Green", "Rashod Bateman"], "CIN": ["Cedric Johnson", "Kyle Dugger", "Swayze Bozeman"]}}
    cur = dict(old, out={"BAL": ["Devontez Walker", "Mike Green", "Rashod Bateman", "New Ir Guy"], "CIN": ["Kyle Dugger"]}, rw={"BAL": "", "CIN": ""})
    ln = CB.changes_line(old, cur, "12-29 06:06")
    assert "Out 해제" not in ln and "BAL Out 추가 New Ir Guy" in ln
    assert "BAL 직전 판 Out 목록에서 빠짐 Jaylinn Hawkins(해제 아님" in ln and "CIN 직전 판 Out 목록에서 빠짐 Cedric Johnson, Swayze Bozeman(해제 아님" in ln
    nxt = dict(cur, out={"BAL": ["Devontez Walker", "Rashod Bateman", "New Ir Guy"], "CIN": ["Kyle Dugger"]}, rw={"BAL": "17", "CIN": "17"})
    assert "BAL Out 해제 Mike Green" in CB.changes_line(cur, nxt, "12-30 09:00")
    g = {"away": "BAL", "home": "CIN", "ml_away": "+359", "ml_home": "-463"}
    s = CB.snapshot(g, {"mkt_spread_home": "-8.5", "mkt_total": "51.5"}, {"BAL": {"expected_qb": "Jacoby Brissett", "out": "Rashod Bateman(WR · ★스냅 61% · EXE)", "report_week": ""},
                                                                    "CIN": {"expected_qb": "Joe Burrow", "out": "", "report_week": "17"}})
    assert s["rw"] == {"BAL": "", "CIN": "17"} and s["out"] == {"BAL": ["Rashod Bateman"], "CIN": []}

# -*- coding: utf-8 -*-
"""2026-12-24 🧾 백업·대체 선수 기록(값만) — 주로 던진 경기 판정 · 팀 결과·스프레드 부호 · 요약 · 대학 기록 파싱."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import backup_log as BL

G = {"g1": {"home_team": "PHI", "away_team": "CAR", "home_score": "14", "away_score": "25", "spread_line": "-3"},      # 홈 PHI +3 언더독 · 11점 차 패
     "g2": {"home_team": "NYG", "away_team": "PHI", "home_score": "13", "away_score": "20", "spread_line": "-3"},      # 원정 PHI -3 페이버릿 · 7점 차 승
     "g3": {"home_team": "PHI", "away_team": "DAL", "home_score": "", "away_score": "", "spread_line": "2.5"}}


def _r(gid, n, team_n, **kw):
    d = {"season": 2026, "week": 6, "game_id": gid, "kind": "qb", "pid": "p", "name": "T.McKee", "team": "PHI", "opp": "X", "n": n, "team_n": team_n,
         "cmp": 20, "att": n - 2, "yds": 200, "td": 1, "int": 0, "sack": 2, "epa": -4.0}
    d.update(kw); return d


def test_team_result_signs():
    assert BL.team_result("g1", "PHI", G) == (True, 14, 25, 3.0, "L")
    assert BL.team_result("g2", "PHI", G) == (False, 20, 13, -3.0, "W")
    assert BL.team_result("g2", "NYG", G)[3:] == (3.0, "L")
    assert BL.team_result("g3", "PHI", G) is None and BL.team_result("zz", "PHI", G) is None


def test_major_and_summary():
    rows = [_r("g1", 40, 42), _r("g2", 40, 40), _r("g3", 4, 30)]
    mj = BL.major_games(rows)
    assert [r["game_id"] for r in mj] == ["g1", "g2"]
    s = BL.qb_summary(mj, G)
    assert (s["g"], s["w"], s["l"], s["ats"]) == (2, 1, 1, (1, 1, 0))
    assert abs(s["pts"] - 17.0) < 1e-9 and s["db"] == 80 and s["sack"] == 4 and abs(s["sack_pct"] - 5.0) < 1e-9 and abs(s["epa"] + 0.1) < 1e-9
    assert BL.qb_summary([], G) is None
    assert "못 넘김" in BL._game_txt(rows[0], G) and "vsX 14-25 패" in BL._game_txt(rows[0], G)


def test_college_parse():
    j = {"teams": {"24": {"id": "24", "abbreviation": "STAN"}},
         "categories": [{"name": "passing", "labels": ["CMP", "ATT", "CMP%", "YDS", "AVG", "TD", "INT", "LNG", "SACK", "RTG"],
                         "statistics": [{"season": {"year": 2021}, "teamId": "24", "stats": ["206", "315", "65.4", "2,327", "7.4", "15", "7", "56", "24", "138.7"]},
                                        {"season": {"year": 2022}, "teamId": "24", "stats": ["264", "426", "62.0", "2,947", "6.9", "13", "8", "78", "40", "126.4"]}]}]}
    rows = BL.college_parse(j, "passing")
    assert [r[0] for r in rows] == [2022, 2021] and rows[0][1] == "STAN" and rows[0][2]["SACK"] == "40"
    assert BL.college_parse(j, "rushing") == [] and BL._ci("2,947") == 2947


def test_out_helpers():
    x = {"out": "Saquon Barkley(RB · 스냅 43%) · Riq Woolen(CB · ★스냅 80%)", "doubtful": "", "espn_only_out": ""}
    assert BL.out_at("RB", x) == ["Saquon Barkley"] and BL.out_at("WR", x) == []
    assert BL.is_out("Saquon Barkley", x) and not BL.is_out("Tank Bigsby", x)

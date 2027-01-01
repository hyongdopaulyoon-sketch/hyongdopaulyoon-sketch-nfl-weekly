import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import nfl_pull as N   # noqa: E402
import picks as P      # noqa: E402


def test_cov_cap_and_a14_side():
    """2026-11-24: 커버리지 점수는 결장으로 못 오른다(상한 = 전원 가용 값 · 상한 전 값은 cov_raw) · A14 = 15점+ 오른 팀의 상대 쪽(두 팀 다면 없음)."""
    import team_hex as TH
    sc, raw = TH.cap_cov({"커버리지": 87, "러시": 40}, {"커버리지": 38, "러시": 55})
    assert sc == {"커버리지": 38, "러시": 40} and raw == 87
    assert TH.cap_cov({"커버리지": 30}, {"커버리지": 45}) == ({"커버리지": 30}, None) and TH.cap_cov(None, None) == (None, None)
    v = {"DET": {"cov_raw": 87, "full": {"커버리지": 38}}, "GB": {"cov_raw": None, "full": {"커버리지": 60}}}
    assert P.a14_side(v, "DET", "GB", -3.5) == ("GB -3.5", "DET", 49, 87, 38)
    assert P.a14_side(v, "GB", "DET", -3.5) == ("GB +3.5", "DET", 49, 87, 38)
    v["GB"] = {"cov_raw": 80, "full": {"커버리지": 60}}
    assert P.a14_side(v, "DET", "GB", -3.5) is None
    v["GB"] = {"cov_raw": 70, "full": {"커버리지": 60}}; v["DET"]["cov_raw"] = 50
    assert P.a14_side(v, "DET", "GB", -3.5) is None     # +12 · +10 — 둘 다 15 미만
    assert "A14" in P.ANGLE_GRADES and P.ANGLE_TARGET["A14"] == 30


def test_parse_spread_home_perspective():
    assert N._parse_spread("PIT -3", "CLE") == 3.0        # 원정 PIT 페이버릿 → 홈 +3
    assert N._parse_spread("BUF -7", "BUF") == -7.0       # 홈 페이버릿 → 홈 -7
    assert N._parse_spread("WSH -2.5", "WAS") == -2.5     # ESPN 약칭 → nflverse 약칭
    assert N._parse_spread("EVEN", "BUF") is None


def test_utc_to_et_dst():
    et, pt = N.utc_to_et("2026-10-02T00:15Z")
    assert (et.month, et.day, et.hour, et.minute) == (10, 1, 20, 15) and pt.hour == 17
    et2, _ = N.utc_to_et("2026-11-15T18:00Z")               # 11월 첫 일요일 뒤 — EST(-5)
    assert et2.hour == 13


def test_same_person():
    assert N._same_person("J.Allen", "Josh Allen") and N._same_person("C.Williams", "Caleb Williams")
    assert not N._same_person("C.Rush", "Michael Penix Jr.")


def test_norm_cdf_edge_bands():
    assert abs(N.norm_cdf(3.5 / N.SD_MARGIN) - 0.606) < 0.01
    assert N.norm_cdf(0) == 0.5


def test_grade_spread_and_total():
    res = {"away_score": "20", "home_score": "24"}
    assert P._grade_one({"game": "NE@BUF", "market": "spread", "side": "NE +7"}, res)[0] == "W"    # 20+7 > 24
    assert P._grade_one({"game": "NE@BUF", "market": "spread", "side": "BUF -7"}, res)[0] == "L"
    assert P._grade_one({"game": "NE@BUF", "market": "spread", "side": "BUF -4"}, res)[0] == "P"
    assert P._grade_one({"game": "NE@BUF", "market": "total", "side": "Over 43.5"}, res)[0] == "W"
    assert P._grade_one({"game": "NE@BUF", "market": "total", "side": "Under 43.5"}, res)[0] == "L"


def test_lean_suffix_keeps_model_row(tmp_path, monkeypatch):
    # 발행 판단(:J)·방향(:D) 기록이 모델 페이퍼 행(game_id:market)을 덮어쓰지 않는다(2026-10-01)
    monkeypatch.setattr(P, "PICKS", str(tmp_path / "picks.csv")); monkeypatch.setattr(P, "DATA", str(tmp_path))
    base = {k: "" for k in P.HDR}
    base.update({"id": "2026_04_PIT_CLE:total", "season": "2026", "week": "4", "game": "PIT@CLE", "market": "total",
                 "side": "Under 38.5", "line": "38.5", "grade": "참고", "status": "suggested"})
    P.save([base])
    P.lean(4, "2026_04_PIT_CLE:total", "Over 38.5", "38.5", suffix=":D", grade="방향(발행)")
    rows = {r["id"]: r for r in P.rd(P.PICKS)}
    assert rows["2026_04_PIT_CLE:total"]["side"] == "Under 38.5" and rows["2026_04_PIT_CLE:total"]["grade"] == "참고"
    assert rows["2026_04_PIT_CLE:total:D"]["side"] == "Over 38.5" and rows["2026_04_PIT_CLE:total:D"]["grade"] == "방향(발행)"


def test_clv_spread_and_total():
    # 픽 'CLE +2.5' · 마감 홈(CLE) +1.5 → 1점 이득 / 'PIT -2.5' · 마감 CLE +3.5(PIT -3.5) → +1 / Under 38.5 · 마감 37.5 → +1 / Over 38.5 → −1
    close = (1.5, 37.5)
    assert P.clv_of({"game": "PIT@CLE", "market": "spread", "side": "CLE +2.5"}, close) == (1.5, 1.0)
    assert P.clv_of({"game": "PIT@CLE", "market": "spread", "side": "PIT -2.5"}, (3.5, 37.5)) == (-3.5, 1.0)
    assert P.clv_of({"game": "PIT@CLE", "market": "total", "side": "Under 38.5"}, close) == (37.5, 1.0)
    assert P.clv_of({"game": "PIT@CLE", "market": "total", "side": "Over 38.5"}, close) == (37.5, -1.0)


def test_stake_scales_units(tmp_path, monkeypatch):
    # 0.5유닛 실베팅은 손익도 0.5배(2026-10-01 PIT -2.5 0.5u)
    monkeypatch.setattr(P, "PICKS", str(tmp_path / "picks.csv")); monkeypatch.setattr(P, "DATA", str(tmp_path))
    os.makedirs(tmp_path / "2026-w04")
    with open(tmp_path / "2026-w04" / "results.csv", "w", encoding="utf-8") as fh:
        fh.write("away,home,status,away_score,home_score\nPIT,CLE,STATUS_FINAL,24,20\n")
    P.save([])
    P.place(4, "2026_04_PIT_CLE:spread", line="-2.5", odds="-120", side="PIT -2.5", stake="0.5")
    P.grade(4)
    r = P.rd(P.PICKS)[0]
    assert r["result"] == "W" and abs(float(r["units"]) - 0.5 * 100 / 120) < 1e-3


def test_grade_moneyline():
    res = {"away_score": "20", "home_score": "24"}
    assert P._grade_one({"game": "JAX@CIN", "market": "ml", "side": "CIN ML"}, res)[0] == "W"
    assert P._grade_one({"game": "JAX@CIN", "market": "ml", "side": "JAX ML"}, res)[0] == "L"
    assert P.clv_of({"game": "JAX@CIN", "market": "ml", "side": "CIN ML"}, (2.5, 51.5)) == (None, None)


def test_price_helpers():
    assert N._cents_to_us(0.52) == "-108" and N._cents_to_us(0.25) == "+300"
    a, b = N._novig("-120", "+100")
    assert abs(a - 0.5217) < 1e-3 and abs(a + b - 1) < 1e-9
    # 가격 CLV: PIT -2.5 를 -108 에 잡았고 마감 PIT -2.5 -120 / CLE +100 → 마감 무비그 52.2% − 내재 51.9% = +0.3%p
    co, cp = P.clv_price({"game": "PIT@CLE", "market": "spread", "side": "PIT -2.5", "odds": "-108"},
                         {"spread_home": "+2.5", "sp_home_odds": "+100", "sp_away_odds": "-120", "total": "38.5", "over_odds": "-105", "under_odds": "-115"})
    assert co == "-120" and abs(cp - 0.3) < 0.1


def test_digest_header_rule_numbers():
    """2026-11-05(발행 세션 요청 · 복기/개선/수정 동의 — NBA 방식): 규칙 개정 뒤 「적용 완료」 보고 전에 다이제스트 머리에
    규칙 번호가 실제로 찍히는지. RULES 가 N0 부터 빠짐·중복 없이 이어지고, ph_digest 가 그대로 머리에 싣는다."""
    import re
    import nfl_pull as N
    nums = [int(re.match(r"N(\d+)\.", r).group(1)) for r in N.RULES]
    assert nums == list(range(len(nums))), nums
    assert len(nums) >= 13
    src = open(N.__file__, encoding="utf-8").read()
    assert '["## 운용 규칙(N)", ""] + [f"- {r}" for r in RULES]' in src


def test_sack_context_line_and_flag(monkeypatch):
    """2026-11-22: 색 맥락 줄 — 수비 색률·QB 본인 색률 순위(값만) · 「색 잘 당하는 QB 대 색률 상위 8 수비」 는 한쪽만 해당일 때 꼬리."""
    import sack_context as SC
    T = {f"T{i:02d}": {"dsr": 0.10 - i * 0.002, "dsr_rank": i + 1, "qsr": 0.03 + i * 0.002, "qsr_rank": 24 - i, "qb": f"QB{i}"} for i in range(24)}
    assert SC.flag(T, "T00", "T23") and not SC.flag(T, "T23", "T00") and not SC.flag(T, "T00", "T05")
    monkeypatch.setattr(SC, "season_record", lambda before_week=None: (10, 4, 1, 10, 5))
    ln = SC.digest_line("T23", "T00", 11, {}, T)
    assert ln.startswith("- 🧱 색 맥락(값만") and "이번 주 경기하는 24팀 중" in ln and "올해+작년 드롭백 합 · 이번 주 선발 24명 중" in ln and "T00 10.0%(1위)" in ln and "QB23 7.6%(1위 — 색을 잘 당하는 쪽)" in ln
    assert "해당: 색 잘 당하는 QB(T23) 대 색률 상위 8 수비(T00)" in ln and "올해 수비 쪽 스프레드 10-4-1(승자 10-5)" in ln
    assert "해당:" not in SC.digest_line("T10", "T12", 11, {}, T) and SC.digest_line("X", "Y", 11, {}, T) == ""


def test_mark_active_and_announce_range(tmp_path, monkeypatch):
    """2026-11-26 CHI@DET 09:04판: 부상·QB 줄 Q 선수에 「ESPN Active」 · 🏥 머리 발표 시각은 범위 · 출전 표시 날짜는 PT 날짜 + 「ESPN 표시」."""
    import csv
    import nfl_pull as P
    wd = str(tmp_path)
    hdr = ["game", "team", "player", "pos", "status", "reason", "detail", "announced_utc", "official", "star", "snap_pct"]
    rows = [["CHI@DET", "CHI", "Tyrique Stevenson Sr.", "CB", "Active", "", "", "2026-11-25T23:56", "1", "1", "80"],
            ["CHI@DET", "CHI", "D'Marco Jackson", "LB", "Active", "", "", "2026-11-26T03:14", "1", "0", "1"],
            ["CHI@DET", "CHI", "Kyler Gordon", "CB", "Out", "Shoulder", "", "2026-11-26T16:36", "1", "1", "69"],
            ["CHI@DET", "DET", "Chuck Clark", "S", "Out", "Hamstring", "", "2026-11-26T16:46", "1", "1", "99"],
            ["CHI@DET", "DET", "Tyrus Wheat", "LB", "Out", "Coach's Decision", "", "2026-11-26T16:33", "1", "0", ""],
            ["CHI@DET", "DET", "DJ Wonnum", "LB", "Out", "Back", "", "2026-11-26T16:51", "1", "1", "73"]]
    with open(os.path.join(wd, "inactives.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(hdr); w.writerows(rows)
    with open(os.path.join(wd, "injuries.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(["team", "out", "doubtful", "questionable", "limited", "dnp"])
        w.writerow(["CHI", "", "", "D'Marco Jackson(LB · 스냅 1%) · Tyrique Stevenson(CB · ★스냅 80%)", "", ""]); w.writerow(["DET", "", "", "", "", ""])
    P._ACT_SET.clear()
    s = P._mark_active(wd, "CHI@DET", "CHI", "D'Marco Jackson(LB · 스냅 1%) · Tyrique Stevenson(CB · ★스냅 80%) · Cole Kmet(TE · ★스냅 70%)")
    assert s == "D'Marco Jackson(LB · 스냅 1% · ESPN Active) · Tyrique Stevenson(CB · ★스냅 80% · ESPN Active) · Cole Kmet(TE · ★스냅 70%)"
    assert P._mark_active(wd, "CHI@DET", "DET", "A B(CB)") == "A B(CB)" and P._mark_active(wd, "CHI@DET", "CHI", "") == ""
    monkeypatch.setattr(P, "_last_snap", lambda: {})
    ln = P._inactives_line(wd, {"kickoff_utc": "2026-11-26T18:00Z", "kickoff_pt": "10:00"}, "CHI", "DET")
    assert ln.startswith("- 🏥 결장 명단(ESPN 공식 비활성 · 발표 08:33~08:51 PT ∪ 주간 보고 Out): ") and "팀별 발표 CHI 08:36 / DET 08:33~08:51 PT" in ln
    assert "D'Marco Jackson(Q → Active 11-25 ESPN 표시)" in ln and "★Tyrique Stevenson(Q → Active 11-25 ESPN 표시)" in ln
    import stat_compare as SC
    assert {"tyrique stevenson", "d'marco jackson"} <= SC.active_names(ln) or {"tyrique stevenson", "dmarco jackson"} <= SC.active_names(ln)


def test_sack_allow_watch(monkeypatch):
    """2026-11-25 Paul 「허용률 차이 큰 경기도 지켜보는걸로」: 그 경기 전 시즌 누적 공격 색 허용률 차 2.0%p 이상 → 낮은 쪽 기록 · 해당 경기만 색 맥락 꼬리."""
    import sack_allow_watch as AW
    off = {"GB": {w: [40.0, 2.5] for w in range(1, 12)}, "LA": {w: [40.0, 1.5] for w in range(1, 12)}, "DET": {w: [40.0, 2.4] for w in range(1, 12)}, "NEW": {1: [40.0, 9.0]}}
    assert abs(AW.osr(off, "GB", 12) - 0.0625) < 1e-9 and AW.osr(off, "NEW", 12) is None and AW.osr(off, "GB", 4) is None and AW.osr(off, "ZZ", 12) is None
    games = [{"game_type": "REG", "season": "2026", "week": "12", "home_team": "LA", "away_team": "GB", "result": "13", "spread_line": "2.5", "away_moneyline": "120", "home_moneyline": "-140"},
             {"game_type": "REG", "season": "2026", "week": "12", "home_team": "GB", "away_team": "DET", "result": "3", "spread_line": "1", "away_moneyline": "100", "home_moneyline": "-120"},   # 차 0.25%p → 해당 없음
             {"game_type": "REG", "season": "2026", "week": "11", "home_team": "GB", "away_team": "LA", "result": "-3", "spread_line": "-3", "away_moneyline": "-150", "home_moneyline": "130"},  # 낮은 쪽 LA(원정) 승 · 스프레드 무
             {"game_type": "REG", "season": "2026", "week": "3", "home_team": "LA", "away_team": "GB", "result": "7", "spread_line": "3", "away_moneyline": "130", "home_moneyline": "-150"},     # 5주차 전
             {"game_type": "REG", "season": "2026", "week": "13", "home_team": "LA", "away_team": "GB", "result": "", "spread_line": "3"}]                                                        # 안 끝남
    R = AW.rows(2026, off, games=games)
    assert [(r["week"], r["low_home"]) for r in R] == [(12, True), (12, False), (11, False)] and abs(R[0]["gap"] - 0.025) < 1e-9
    s = AW.summ(R)
    assert (s["w"], s["l"], s["aw"], s["al"], s["ap"]) == (2, 0, 1, 0, 1) and 55 < s["exp"] < 60
    assert AW.summ(R, AW.CUT2)["w"] == 0 and AW.summ(R, AW.CUT, lambda r: r["week"] >= 12)["w"] == 1 and AW.fmt(AW.summ([])) == "0경기"
    monkeypatch.setattr(AW, "season_now", lambda before_week=None: (s, s, s))
    t = AW.digest_tail("GB", "LA", 12, off)
    assert t.startswith(" · 지켜보기 종료(2026-12-26 Paul — 등록 뒤 30경기 18승 12패 · 시장 기대와 같음 · 값만 · 방향 근거 아님): 공격 색 허용률 차 2.0%p 이상 — GB 6.2% / LA 3.8% · 차 2.5%p · 낮은 쪽 LA · 올해 낮은 쪽 2승 0패") and "2018~2025 낮은 쪽 499승 292패" in t
    assert AW.digest_tail("DET", "GB", 12, off) == "" and AW.digest_tail("NEW", "GB", 12, off) == ""
    assert AW.game_values("GB", "LA", 12, off) == {"a": 6.2, "h": 3.8, "gap": 2.5, "low": "LA", "watch": True, "big": False}   # 보드용 값(2026-11-26)
    assert AW.game_values("DET", "GB", 12, off)["watch"] is False and AW.game_values("NEW", "GB", 12, off) is None
    assert AW.record_values()["post"] == s and AW.record_values()["target"] == 30


def test_official_list_needs_scratches_or_three_outs():
    """2026-11-22: 킥오프 직전 Out 한 줄(LV Bowers Q → Out)만으로는 「공식 비활성 명단 도착」 이 아니다 · 건강 제외 행이 있거나 Out 3개+ 면 도착."""
    import nfl_pull as P
    from datetime import datetime
    ko = datetime(2026, 11, 22, 21, 5)
    out = lambda hm, typ="Ankle": {"status": "Out", "date": f"2026-11-22T{hm}", "details": {"type": typ}}
    assert P._official_list([out("19:58"), {"status": "Active", "date": "2026-11-22T20:00", "details": {}}], ko) is False
    assert P._official_list([out("19:58"), out("19:40"), out("19:41")], ko) is True
    assert P._official_list([out("19:40", "Coach's Decision")], ko) is True
    assert P._official_list([out("10:00", "Coach's Decision"), out("19:58")], ko) is False      # 11시간 전 건강 제외 행은 지난 것
    assert P._official_list([{"status": "Out", "date": "2026-11-16T19:40", "details": {"type": "Coach's Decision"}}], ko) is False


def test_recent_start_run_counts_back_from_latest_game(monkeypatch):
    """2026-11-22 Paul: 교체된 QB 의 최근 연속 선발 수(NYG McCarthy 7·9·10주 = 3) — 3경기부터 새 주전(N4 감점 없음)."""
    import nfl_pull as P
    monkeypatch.setattr(P, "_STARTS", {"NYG": {1: "J.Dart", 2: "J.Winston", 6: "J.Winston", 7: "J.McCarthy", 9: "J.McCarthy", 10: "J.McCarthy"},
                                       "LV": {9: "K.Cousins", 10: "F.Mendoza"}})
    assert P._recent_start_run("NYG", "J.J. McCarthy") == 3 and P._recent_start_run("NYG", "Jameis Winston") == 0
    assert P._recent_start_run("LV", "Fernando Mendoza") == 1 and P._recent_start_run("SF", "Anyone") == 0 and P.QB_SETTLED_RUN == 3


def test_final_report_with_zero_designations_is_not_pending():
    """2026-11-22: 지정 0명 팀(NYG)은 같은 시각·이후 킥오프 팀에 지정이 있으면 「최종 보고 나옴」 · 더 이른 팀에만 있으면 아직 미발표."""
    import nfl_pull as P
    games = [{"away": "JAX", "home": "NYG", "kickoff_utc": "2026-11-22T21:05Z"}, {"away": "MIA", "home": "BUF", "kickoff_utc": "2026-11-22T18:00Z"},
             {"away": "CIN", "home": "WAS", "kickoff_utc": "2026-11-24T01:15Z"}]
    prac = {"NYG": [{"x": 1}], "CIN": [{"x": 1}], "JAX": [{"x": 1}]}
    assert P._final_report_out("NYG", {"JAX": [{"x": 1}]}, prac, games) is True
    assert P._final_report_out("NYG", {"MIA": [{"x": 1}]}, prac, games) is False     # 더 이른 경기 팀만 지정 → 판단 못 함
    assert P._final_report_out("CIN", {"JAX": [{"x": 1}], "MIA": [{"x": 1}]}, prac, games) is False   # 월요일 팀은 일요일 팀 지정으로 판단하지 않는다
    assert P._final_report_out("NYG", {"NYG": [{"x": 1}], "JAX": [{"x": 1}]}, prac, games) is False and P._final_report_out("BUF", {"JAX": [{"x": 1}]}, prac, games) is False


def test_team_table_counts_ties():
    """2026-11-22: 무승부 경기가 팀 전적(5-3-1)과 스프레드 결과에 들어간다."""
    import tracker_xlsx as TX
    base = {"발행 적중": "", "발행 예측": "", "예측 승자 커버": "", "스프레드 결과": "", "_side": ""}
    rows = [dict(base, _a="DAL", _h="NYG", **{"결과(승자)": "", "실제 마진(홈)": 0.0}, _cov=3.0),
            dict(base, _a="NYG", _h="PHI", **{"결과(승자)": "NYG", "실제 마진(홈)": -7.0}, _cov=-4.0),
            dict(base, _a="SF", _h="NYG", **{"결과(승자)": "", "실제 마진(홈)": ""}, _cov=None)]
    t = {r[0]: r for r in TX.team_table(rows)}
    assert t["NYG"][1] == "1-0-1" and t["DAL"][1] == "0-0-1" and t["PHI"][1] == "0-1" and t["NYG"][8] == "2-0" and "SF" not in t


def test_team_table_expected_wins():
    """2026-12-28 Paul 「둘 다 이대로 진행해」: 팀별 기록에 시장 기대 승수 — 고른 팀·상대 양쪽 · 시장 확률이 빠진 경기가 있으면 표시하지 않음 · 줄 앞쪽 칸 순서는 그대로."""
    import tracker_xlsx as TX, team_track as TT
    g = lambda a, h, pick, win, mp: {"발행 적중": "W" if pick == win else "L", "발행 예측": pick, "예측 승자 커버": "", "스프레드 결과": "", "_side": "", "_a": a, "_h": h, "결과(승자)": win, "실제 마진(홈)": 3.0, "_cov": None, "_mp": mp}
    t = {r[0]: r for r in TX.team_table([g("NYG", "DET", "DET", "DET", 0.7), g("CHI", "DET", "DET", "CHI", 0.6), g("DET", "GB", "DET", "DET", 0.52), g("SF", "SEA", "SEA", "SEA", None)])}
    assert t["DET"][2] == "2-1" and t["DET"][17:] == [1.8, 0.2, None, None] and t["CHI"][17:] == [None, None, 0.6, -0.6] and t["SEA"][17:19] == [None, None]
    assert len(TX.T_HDR) == len(t["DET"]) == 21 and t["SEA"][16] == "표본 적음"
    TT._T["v"] = (t, {})
    try:
        ln = TT.digest_line("NYG", "DET")
        assert "DET — 전적 2-1 · 우리가 승자로 예측 2-1(시장 기대 1.8승, +0.2) · 상대를 승자로 예측 0-0 · 팀 스프레드" in ln and ln.count("): ") == 1
        assert "시장 기대" not in TT.team_line("DET")   # 보드의 비교 표는 W-L 로 끝나는 조각만 읽는다
    finally:
        TT._T.clear()


def test_team_carry_backtest_uses_only_earlier_weeks():
    """2026-12-28 과거 검정: 그 주 전 8경기+ · 기대와 10%p 넘게 벗어난 팀만 · 같은 주는 서로의 기록에 안 들어감."""
    import team_carry_bt as B
    R = [{"season": 1, "t": i, "pick": "A", "opp": "Z", "p": 0.6, "won": 0} for i in range(1, 9)] + [{"season": 1, "t": 9, "pick": "A", "opp": "Z", "p": 0.7, "won": 0}]
    assert B.carry(R) == [(1, -1, 0, 0.7)] and round(B.summ(B.carry(R))["mean"], 3) == 0.7 and B.carry(R[:8]) == []


def test_carry_ir_rows_keeps_ir_pushed_out_of_espn_list():
    """2026-11-22: ESPN 25건 밖으로 밀린 IR 선수(PHI Hurts)는 앞 판 행을 이어 붙인다 · 이번 판에 다시 나온 선수·IR 아닌 Out·이번 판에 행이 없는 팀은 건드리지 않는다."""
    import nfl_pull as P
    rows = [["PIT@PHI", "PHI", "Cole Payton", "QB", "Out", "Coach's Decision", "", "2026-11-22T16:38", 1, 0, ""],
            ["PIT@PHI", "PHI", "Will Shipley", "RB", "Active", "", "", "2026-11-22T16:41", 1, 0, ""]]
    old = [{"game": "PIT@PHI", "team": "PHI", "player": "Jalen Hurts", "pos": "QB", "status": "Out", "reason": "IR · Calf", "detail": "", "announced_utc": "2026-10-20T18:00", "official": "0", "star": "0", "snap_pct": ""},
           {"game": "PIT@PHI", "team": "PHI", "player": "Will Shipley", "pos": "RB", "status": "Out", "reason": "IR · Knee", "detail": "", "announced_utc": "2026-10-01T18:00", "official": "0", "star": "0", "snap_pct": ""},
           {"game": "PIT@PHI", "team": "PHI", "player": "Old Guy", "pos": "LB", "status": "Out", "reason": "Ankle", "detail": "", "announced_utc": "2026-11-20T18:00", "official": "0", "star": "0", "snap_pct": ""},
           {"game": "MIN@SF", "team": "SF", "player": "Far Away", "pos": "WR", "status": "Out", "reason": "IR · Knee", "detail": "", "announced_utc": "2026-11-01T18:00", "official": "0", "star": "0", "snap_pct": ""}]
    assert P._carry_ir_rows(rows, old) == 1
    assert rows[-1][:6] == ["PIT@PHI", "PHI", "Jalen Hurts", "QB", "Out", "IR · Calf"] and rows[-1][8] == 1 and len(rows) == 3
    assert P._carry_ir_rows(rows, old) == 0


def test_wx_text_picks_the_worded_field():
    """2026-11-22: ESPN 이 날씨 문구와 조건 번호를 뒤바꿔 보내도(「1」/「Sunny」) 글자 있는 쪽을 쓴다 · 둘 다 숫자면 빈칸."""
    import nfl_pull as P
    assert P._wx_text({"displayValue": "1", "conditionId": "Sunny"}) == "Sunny"
    assert P._wx_text({"displayValue": "Rain", "conditionId": "18"}) == "Rain"
    assert P._wx_text({"displayValue": "1", "conditionId": "18"}) == "" and P._wx_text(None) == "" and P._wx_text({}) == ""


def test_first_piece_keeps_parentheses_closed():
    """2026-11-21: 스프레드 픽 사유 첫 토막이 괄호 안에서 끊기지 않는다."""
    import nfl_pull as N
    assert N._first_piece("KC 러시 결장 손실 12점(뛰는 러셔 기준 80 · 전원 가용이면 92)") == "KC 러시 결장 손실 12점(뛰는 러셔 기준 80 · 전원 가용이면 92)"
    assert N._first_piece("홈 ARI 언더독 +15.5 · 다른 토막") == "홈 ARI 언더독 +15.5"
    assert N._first_piece("") == ""


def test_expected_qb_out_moves_to_next_qb(tmp_path):
    """2026-11-21(ARI Beck 주간 Q → 토요일 ESPN Out): 예상 QB 가 Out 이면 일정표 예상 → 뎁스차트 다음 QB, 꼬리표는 실제 지정 종류, qb_flag(N4)는 남는다."""
    import nfl_pull as N
    wd = str(tmp_path)
    N.wcsv(os.path.join(wd, "games.csv"), ["away", "home", "away_qb", "home_qb"], [["ARI", "KC", "Josh Johnson", "Patrick Mahomes"], ["SEA", "LA", "Sam Darnold", "Matthew Stafford"]])
    mk = lambda t, exp, d1, main, note: {"team": t, "expected_qb": exp, "depth_qb1": d1, "season_main_qb": main, "qb_report": "", "qb_flag": "백업 QB 선발 — 옛 문구", "qb_note": note}
    inj = [mk("ARI", "Carson Beck", "Carson Beck", "J.Brissett", "일정표 예상 Josh Johnson 는 묵은 값 — 최근 10주 선발·뎁스차트 QB1 Carson Beck 로 정정"),
           mk("SEA", "Sam Darnold", "Sam Darnold", "S.Darnold", ""), mk("KC", "Patrick Mahomes", "Patrick Mahomes", "P.Mahomes", "")]
    inj[2]["qb_flag"] = ""
    offs = {"ARI": {N._norm_name("Carson Beck")}, "SEA": {N._norm_name("Sam Darnold")}}
    n = N._requalify_expected_qb(wd, inj, offs, set(), {("ARI", N._norm_name("Carson Beck"))}, depth={"ARI": ["Carson Beck", "Josh Johnson"], "SEA": ["Sam Darnold", "Drew Lock"]})
    assert n == 2
    ari, sea, kc = inj
    assert ari["expected_qb"] == "Josh Johnson" and ari["qb_report"] == "Carson Beck Out(ESPN Out)"
    assert ari["qb_flag"].startswith("백업 QB 선발") and "Josh Johnson" in ari["qb_flag"] and "묵은 값" not in ari["qb_note"] and "일정표 예상 Josh Johnson 로 정정" in ari["qb_note"]
    assert sea["expected_qb"] == "Drew Lock" and "당일 비활성" in sea["qb_report"] and "뎁스차트 다음 QB Drew Lock" in sea["qb_note"] and sea["qb_flag"]
    assert kc["expected_qb"] == "Patrick Mahomes" and kc["qb_flag"] == ""


def test_qb_return_only_when_started_before_season_main():
    """2026-11-19: 「주전 복귀」 는 시즌 주전보다 먼저 선발한 적이 있는 QB 만 — 주전이 빠져 올라온 백업은 벌점(N4)."""
    import nfl_pull as N
    old = dict(N._STARTS)
    try:
        N._STARTS.clear()
        N._STARTS.update({"BAL": {1: "L.Jackson", 2: "L.Jackson", 5: "T.Huntley", 6: "T.Huntley", 7: "T.Huntley", 10: "J.Brissett"},
                          "MIA": {1: "M.Willis", 2: "M.Willis", 10: "K.McCord"}})
        assert N._is_qb_return("BAL", "Lamar Jackson", "T.Huntley")          # 먼저 선발 → 복귀
        assert not N._is_qb_return("BAL", "Jacoby Brissett", "T.Huntley")    # 주전 뒤에 처음 선발 → 백업
        assert not N._is_qb_return("MIA", "Kyle McCord", "M.Willis")
        assert not N._is_qb_return("MIA", "Quinn Ewers", "M.Willis")         # 올해 선발 없음 → 백업
    finally:
        N._STARTS.clear(); N._STARTS.update(old)


def test_starters_out_text_and_absent_sources():
    """2026-11-25 12주차 21:22판: 연습 보고 단계 라벨 = 「연습 불참」 · 공식 비활성 발표 전 판도 🏥 줄 ★주전 결장 수를 옮긴다 · 육각형 꼬리 결장 출처(IR 명단)."""
    import stat_compare as SC, team_hex as TH
    pre = ("- 🏥 결장 명단(ESPN): 공식 비활성 미발표(킥오프 90분 전 발표 — 그때 리프레시하면 이 줄이 채워진다) · 주간 보고 Out 기준 PHI Out 5 — ★Zack Baun(LB · IR) / DAL Out 7 — ★P.J. Locke(S) · ★Tyler Booker(G)"
           " · ★주전 결장(ESPN 명단 Out ∪ 주간 보고 Out) PHI 1 / DAL 2 — 값만(공식 비활성 발표 전)")
    s = SC.starters_out_text("PHI", "DAL", {"n_starters_missing": "1", "final_pending": "1"}, {"n_starters_missing": "1", "final_pending": "1"}, pre)
    assert s.startswith("★주전 연습 불참(주간 연습 보고 · 최종 지정 전) PHI 1명 / DAL 1명 · ESPN 명단 Out 까지 세면 ★주전 결장 PHI 1 / DAL 2 — 🏥 줄 그대로") and s.endswith("웹 확인 필수")
    s = SC.starters_out_text("KC", "BUF", {"n_starters_missing": "2"}, {}, "")
    assert s == "★주전 Out/Doubtful KC 2명 / BUF 0명 · 공식 비활성 미발표(🏥 줄)"
    s = SC.starters_out_text("KC", "BUF", {"n_starters_missing": "1", "final_pending": "1"}, {"n_starters_missing": "0"}, "")
    assert s.startswith("★주전 KC 연습 불참(주간 연습 보고 · 최종 지정 전) 1명 / BUF Out/Doubtful 0명")
    off = "- 🏥 결장 명단(ESPN 공식 비활성 · 발표 15:52 PT ∪ 주간 보고 Out): GB Out 3 — x / LA Out 12 — y · ★주전 결장 GB 0 / LA 4 — 값만 · 팀별 발표 GB 15:49 / LA 15:52 PT · ESPN"
    assert SC.starters_out_text("GB", "LA", {}, {"n_starters_missing": "4"}, off) == "★주전 Out/Doubtful GB 0명 / LA 4명 · 공식 비활성(ESPN GB 15:49 / LA 15:52 PT 발표): ★주전 GB 0 / LA 4 — 🏥 줄 그대로"
    src = TH.absent_sources({"out": "Aidan Hutchinson(DL · 스냅 52% · IR)", "doubtful": "A B(CB · ★스냅 80%)", "espn_only_out": "Cade Mays · Ennis Rakestraw Jr."},
                            {"Jack Campbell": ("LB", "RES"), "Aidan Hutchinson": ("DL", "RES"), "X Y": ("WR", "PUP")})
    d = {}
    for n, lab in src:
        d.setdefault(n, lab)
    assert d == {"Jack Campbell": "IR 명단 · nflverse 로스터", "Aidan Hutchinson": "IR 명단 · nflverse 로스터", "X Y": "PUP 명단 · nflverse 로스터", "A B": "주간 보고 Doubtful",
                 "Cade Mays": "ESPN 명단 Out", "Ennis Rakestraw Jr.": "ESPN 명단 Out"}


def test_active_names_drop_from_new_info_candidates():
    """2026-11-25 GB@LA 16:21판: 🏥 줄이 「★Travis Glover(Q → Active 11-25)」 로 적은 선수는 📌 새 정보 후보에서 빠진다."""
    import stat_compare as SC
    txt = "- 🏥 결장 명단(ESPN 공식 비활성 · 발표 15:52 PT): GB Out 3 — Josh Jacobs(RB) · 출전: Micah Parsons(Q → Active 15:49), Bo Melton(Q → Active 15:56), ★Travis Glover(Q → Active 11-25) / LA Out 12 — Ty Simpson(QB)"
    act = SC.active_names(txt)
    assert {"travis glover", "micah parsons", "bo melton"} <= act and "josh jacobs" not in act and "ty simpson" not in act
    assert SC.active_names("") == set() and SC.active_names("- 🏥 결장 명단: GB Out 1 — A.J. Brown(WR)") == set()
    assert "aj brown" in SC.active_names("★A.J. Brown(D → Active 10:02)")


def test_add_pub_retro_flag_counts(tmp_path, monkeypatch):
    """2026-12-01 소급 발행: flag 「소급(킥오프 전 판 값)」 은 「킥오프 뒤」 로 시작하지 않아 발행 집계에 들어가고, 라인은 넘겨준 킥오프 전 값을 쓴다."""
    import os, predictions as PR
    wd = tmp_path / "w"; wd.mkdir()
    monkeypatch.setattr(PR.N, "week_dir", lambda w: str(wd)); monkeypatch.setattr(PR, "path", lambda w: str(wd / "predictions.csv"))
    PR.N.wcsv(str(wd / "games.csv"), ["game_id", "away", "home", "kickoff_utc", "spread_home", "total"], [["g1", "DEN", "PIT", "2026-11-27T20:00Z", "", ""]])
    PR.N.wcsv(str(wd / "predictions.csv"), PR.HDR, [])
    PR.add_pub(12, "DEN@PIT", "DEN", 0.68, 21.0, 16.5, flag=PR.RETRO_FLAG, line_home="4.5", total_line="37.5")
    r = PR.N.rd(str(wd / "predictions.csv"))[0]
    assert r["flag"] == PR.RETRO_FLAG and not r["flag"].startswith("킥오프 뒤") and r["line_home"] == "4.5" and r["total_line"] == "37.5" and r["src"] == "발행"


def test_no_report_team_is_not_final():
    """2026-12-24(수집 세션 제보 · 16주차 14:18판 DET·NYG): 이번 주 부상 보고 행이 0개인 팀은 「최종 지정」 이 아니라 「보고 없음」 —
    같은 시각·이후 킥오프 팀에 지정이 올라와 있을 때만 최종(0명)."""
    import nfl_pull as N, stat_compare as SC
    games = [{"away": "HOU", "home": "PHI", "kickoff_utc": "2026-12-25T01:15Z"}, {"away": "NYG", "home": "DET", "kickoff_utc": "2026-12-29T01:15Z"},
             {"away": "GB", "home": "CHI", "kickoff_utc": "2026-12-25T18:00Z"}]
    by = {"HOU": [{}], "PHI": [{}]}
    assert N._no_report_pending("NYG", by, games) == N.NO_REPORT == "보고 없음"
    assert N._no_report_pending("GB", by, games) == "보고 없음"
    by["DET"] = [{}]
    assert N._no_report_pending("GB", by, games) == "" and N._no_report_pending("NYG", by, games) == ""
    s = SC.starters_out_text("NYG", "DET", {"n_starters_missing": "1", "final_pending": "보고 없음"}, {"n_starters_missing": "0", "final_pending": "보고 없음"}, "")
    assert s == "★주전 IR·명단 결장(이번 주 부상 보고 전) NYG 1명 / DET 0명 · ⚠️ 이번 주 부상 보고 전 — 웹 확인 필수"
    s = SC.starters_out_text("NYG", "DET", {"n_starters_missing": "1", "final_pending": "보고 없음"}, {"n_starters_missing": "2", "final_pending": "미발표"}, "")
    assert s.startswith("★주전 NYG IR·명단 결장(이번 주 부상 보고 전) 1명 / DET 연습 불참(주간 연습 보고 · 최종 지정 전) 2명") and s.endswith("최종 지정 미발표(연습 보고) — 웹 확인 필수")


def test_rank_ties_share_rank_and_ignore_dict_order():
    """2026-12-24(수집 세션 제보): 동률 순위가 dict 순서에 따라 판마다 바뀌던 것 → 같은 순위(자기보다 좋은 값 개수 + 1)."""
    import nfl_pull as N
    a = {"HOU": 0.8, "KC": 0.8, "BUF": 0.7, "PHI": 1.1, "DAL": 1.1, "SF": 1.1}
    b = dict(reversed(list(a.items())))
    for vals in (a, b):
        assert N._rank(vals, "BUF", False) == 1 and N._rank(vals, "HOU", False) == 2 and N._rank(vals, "KC", False) == 2
        assert N._rank(vals, "PHI", False) == 4 and N._rank(vals, "SF", False) == 4
        assert N._rank(vals, "PHI", True) == 1 and N._rank(vals, "HOU", True) == 4 and N._rank(vals, "BUF", True) == 6
    assert N._rank(a, "XXX") is None


def test_props_floor_lines():
    """🧱 바닥선 선수 프롭(2026-12-24 사전 등록): 확실 = 12경기 최저 × 0.75 내림 · 역할·평균 20% 조건 · 구간 = 둘째로 낮은 값(최저와 같으면 없음) · 구간 단은 싣지 않는다."""
    import props_floor as P
    vals = [27, 30, 31, 33, 35, 36, 38, 39, 40, 41, 42, 44]
    assert P.lines(vals, 36, 20) == (20, 30)
    assert P.lines(vals, 19, 20) == (None, None)            # 역할 조건 미달
    assert P.lines(vals[:11], 36, 20) == (None, None)       # 12경기 미만
    low = [1, 30, 31, 33, 35, 36, 38, 39, 40, 41, 42, 44]
    assert P.lines(low, 36, 20)[0] is None                  # 바닥선 0 → 내지 않음
    tie = [27, 27, 31, 33, 35, 36, 38, 39, 40, 41, 42, 44]
    assert P.lines(tie, 36, 20) == (20, None)               # 최저와 둘째가 같으면 구간 없음
    assert P.ALLOW["band"] == () and set(P.ALLOW["sure"]) == {"pass_yds", "pass_cmp", "pass_att", "rush_att", "rec"}
    assert P.pick_team({"home": "PHI", "away": "HOU", "ml_home": "237", "ml_away": "-291"}) == "HOU"
    assert P.pick_team({"home": "PHI", "away": "HOU", "ml_home": "", "ml_away": ""}) is None


def test_status_official_active_overrides_questionable():
    """2026-12-24 보드 제보(HOU@PHI 15:53판 Jalen Carter): 공식 비활성 발표에서 Active 로 확정된 Questionable 선수는 표 상태 칸이 「Q」 가 아니라 「Active(주중 Q)」."""
    row = {"team": "PHI", "questionable": "Jalen Carter(DT · 스냅 56%) · Kelee Ringo(CB)", "doubtful": "", "out": "Quinyon Mitchell(CB)"}
    assert N._status_of("J.Carter", row) == "Q"
    row["_active_official"] = {N._norm_name("Jalen Carter")}
    assert N._status_of("J.Carter", row) == "Active(주중 Q)"
    assert N._status_of("K.Ringo", row) == "Q"                 # 명단에 없는 선수는 그대로
    assert N._status_of("Q.Mitchell", row) == "Out"            # Out 은 건드리지 않는다


def test_espn_final_fill_pending_team(tmp_path):
    """2026-12-24(수집 세션 제보): nflverse 갱신 전이라 「미발표」 인 팀에 ESPN 최종 지정이 있으면 그 값으로 채운다 — 최종 보고 날 11:00 ET 뒤 행이 하나도 없으면 그대로."""
    import nfl_pull as N
    wd = str(tmp_path)
    N.wcsv(os.path.join(wd, "games.csv"), ["kickoff_utc", "kickoff_et", "away", "home"],
           [["2026-12-25T21:30Z", "Fri 12-25 16:30", "BUF", "DEN"], ["2026-12-27T18:00Z", "Sun 12-27 13:00", "ARI", "NO"]])

    def inj(t):
        return {"team": t, "final_pending": "미발표", "out": "Old Guy(DB · ★스냅 70% · IR)", "doubtful": "", "questionable": "", "n_out": "1", "n_doubtful": "0",
                "n_questionable": "0", "n_starters_missing": "3", "qb_report": "", "qb_flag": "", "qb_note": "QB 연습 X Limited(최종 지정 미발표 — 잠정)", "dnp": "Rest Vet(DE · ★스냅 70%)"}

    def row(t, pl, pos, st, when, reason="Knee", star="0", snap=""):
        return {"team": t, "player": pl, "pos": pos, "status": st, "reason": reason, "announced_utc": when, "star": star, "snap_pct": snap}
    rows = [row("DEN", "Final Out", "LB", "Out", "2026-12-24T21:00", star="1", snap="71"),      # 최종 보고 날 16:00 ET → 창 안
            row("DEN", "Early Q", "OT", "Questionable", "2026-12-23T01:28", star="1", snap="72"),   # 이번 주 Q 행이 그대로 남음 → 지정 유지
            row("DEN", "Old Q", "WR", "Questionable", "2026-12-15T01:00"),                           # 지난주 행 → 제외
            row("DEN", "Ir Guy", "DT", "Out", "2026-12-24T22:00", reason="IR · Ankle", snap="20"),   # IR 은 로스터 목록 몫 → 제외
            row("DEN", "Rest Vet", "DE", "Active", "2026-12-24T21:41", star="1", snap="70"),
            row("BUF", "Wed Q", "LB", "Questionable", "2026-12-24T01:00"),                           # 창 전 행뿐 → 팀은 미발표 그대로
            row("ARI", "Thu Q", "RB", "Questionable", "2026-12-24T20:30")]                           # 일요일 경기 최종 보고 = 금요일 → 그대로
    xs = [inj("DEN"), inj("BUF"), inj("ARI")]
    assert N._espn_final_fill(wd, xs, rows) == 1
    d, b, a = xs
    assert d["final_pending"] == "" and (d["n_out"], d["n_doubtful"], d["n_questionable"]) == (2, 0, 1)
    assert "Final Out(LB · ★스냅 71%)" in d["out"] and "Ir Guy" not in d["out"] and d["questionable"] == "Early Q(OT · ★스냅 72%)"
    assert d["n_starters_missing"] == 2 and "최종 지정 미발표" not in d["qb_note"] and "ESPN 기준" in d["qb_note"]
    assert b["final_pending"] == "미발표" and b["n_starters_missing"] == "3" and a["final_pending"] == "미발표"


def test_props_market_line_polyus_and_kalshi(monkeypatch):
    """2026-12-24 Paul 「이대로」: 🧱 줄 아래 시장 라인 — Polymarket US 는 바닥선에 가까운 라인 2개, Kalshi 는 최저 라인, 괄호 = 최근 12경기 넘긴 횟수 · 킥오프 뒤엔 안 싣는다."""
    import props_floor as PF
    g = {"away": "HOU", "home": "LA", "kickoff_utc": "2099-01-03T01:15Z", "kickoff_et": "Fri 01-02 20:15"}
    assert PF.polyus_slug(g) == "nfl-hou-lar-2099-01-02"
    assert PF.polyus_slug({"away": "GB", "home": "CHI", "kickoff_utc": "2027-01-01T01:00Z", "kickoff_et": "Thu 12-31 20:00"}) == "nfl-gb-chi-2026-12-31"
    PF._MEM.clear()
    PF._MEM[("polyus", "nfl-hou-lar-2099-01-02")] = [("pass_att", "C.J. Stroud", 40, 0.20, 0.22), ("pass_att", "C.J. Stroud", 32, 0.57, 0.58), ("pass_att", "C.J. Stroud", 36, 0.37, 0.38),
                                                     ("pass_att", "Other Guy", 20, 0.9, 0.95), ("pass_cmp", "C.J. Stroud", 20, 0.5, 0.6)]
    PF._MEM[("kalshi", "pass_att")] = [("C.J. Stroud", 33, 0.5, 0.6), ("C.J. Stroud", 29, 0.67, 0.72)]
    x = {"name": "C.J. Stroud", "item": "pass_att", "line": 20, "vals": [27, 31, 34, 34, 28, 35, 38, 27, 42, 39, 50, 45]}
    assert PF.market_cell(g, x) == "C.J. Stroud 패스 시도 — Polymarket US 32 이상 예 57~58센트(8/12) · 36 이상 예 37~38센트(5/12) / Kalshi 29 이상 예 67~72센트(9/12)"
    line = PF.market_line(g, [x])
    assert line.startswith("    ↳ 시장 라인(값만 · 추천 아님") and "82.8%" in line
    PF._MEM[("kalshi", "rec")] = []
    assert PF.market_cell(g, {"name": "No Market", "item": "rec", "line": 2, "vals": [3] * 12}) == ""
    assert PF.market_line(dict(g, kickoff_utc="2020-01-01T00:00Z"), [x]) == ""
    PF._MEM.clear()


def test_props_bad_practice_dnp_only_while_final_pending():
    """2026-12-24: 연습 DNP 선수는 최종 지정 미발표인 동안만 프롭 후보에서 뺀다(지정이 나온 뒤 지정 없는 선수는 출전)."""
    import props_floor as PF
    row = {"dnp": "Bucky Irving(RB · ★스냅 77%) · Alex Anzalone(LB · ★스냅 99%)", "final_pending": "미발표"}
    assert PF._bad("Bucky Irving", row) is True
    assert PF._bad("Baker Mayfield", row) is False
    assert PF._bad("Bucky Irving", dict(row, final_pending="")) is False
    assert PF._bad("Bucky Irving", dict(row, final_pending="", questionable="Bucky Irving(RB · ★스냅 77%)")) is True


def test_ml_show_finished_game_uses_closing(tmp_path):
    """끝난 경기는 games.csv ML 이 비므로 closing.csv 마감 값을 「(마감)」 꼬리와 함께 보여 준다 · 값이 있으면 그대로."""
    import nfl_pull as NP
    wd = str(tmp_path)
    with open(os.path.join(wd, "closing.csv"), "w", encoding="utf-8-sig", newline="") as f:
        f.write("espn_id,game,spread_home,total,ml_away,ml_home\n1,HOU@PHI,+6.5,35.5,-300,+244\n")
    assert NP.ml_show({"away": "HOU", "home": "PHI", "ml_away": "", "ml_home": ""}, wd) == ("-300", "+244", "(마감)")
    assert NP.ml_show({"away": "HOU", "home": "PHI", "ml_away": "-287", "ml_home": "+235"}, wd) == ("-287", "+235", "")
    assert NP.ml_show({"away": "GB", "home": "CHI", "ml_away": "", "ml_home": ""}, wd) == ("?", "?", "")


def test_props_grade_skips_games_not_played_yet(monkeypatch):
    """목요일 기록만 올라온 주: 한 경기 줄만 채점하고 안 한 경기 줄은 빈 칸 그대로(「무효」 아님) · 한 경기에서 기록 없는 선수만 무효."""
    import props_floor as PF
    got = {"p1": [{"week": 16, "team": "HOU", "opp": "PHI", "attempts": 30.0, "completions": 18.0}]}
    rows = [{"season": str(N.SEASON), "week": "16", "game": "HOU@PHI", "team": "HOU", "pid": "p1", "item": "pass_att", "line": "20", "actual": "", "hit": ""},
            {"season": str(N.SEASON), "week": "16", "game": "HOU@PHI", "team": "HOU", "pid": "p9", "item": "rush_att", "line": "3", "actual": "", "hit": ""},
            {"season": str(N.SEASON), "week": "16", "game": "GB@CHI", "team": "CHI", "pid": "p2", "item": "pass_att", "line": "20", "actual": "", "hit": ""}]
    out = []
    monkeypatch.setattr(PF.N, "fetch", lambda *a, **k: None)
    monkeypatch.setattr(PF, "load", lambda *a, **k: got)
    monkeypatch.setattr(PF, "_csv_rows", lambda: rows)
    monkeypatch.setattr(PF, "_csv_write", lambda r: out.append([dict(x) for x in r]))
    monkeypatch.setattr(PF, "stats", lambda: None)
    PF.grade(16)
    r = out[-1]
    assert (r[0]["actual"], r[0]["hit"]) == (30, "1")
    assert r[1]["hit"] == "무효"
    assert (r[2]["actual"], r[2]["hit"]) == ("", "")


def test_price_fill_started_game_uses_last_pre_kickoff_edition(tmp_path):
    """진행 중 경기(가격 칸 빔 · 마감 값 아직 없음)는 line_history.csv 의 마지막 값 있는 판으로 표시용 사본을 채운다 · 시작 전 경기는 채우지 않는다(2026-12-25)."""
    import nfl_pull as NP
    wd = str(tmp_path)
    with open(os.path.join(wd, "line_history.csv"), "w", encoding="utf-8-sig", newline="") as f:
        f.write("pulled_at,game,spread_home,total,ml_away,ml_home\n12-25 08:37,GB@CHI,-3.0,48.5,+150,-178\n12-25 09:03,GB@CHI,-3.5,47.5,+154,-183\n12-25 10:33,GB@CHI,,,,\n")
    g = {"away": "GB", "home": "CHI", "status": "STATUS_IN_PROGRESS", "kickoff_utc": "2026-12-25T18:00Z", "spread_home": "", "total": "", "ml_away": "", "ml_home": ""}
    g2, tail = NP.price_fill(g, wd)
    assert (g2["ml_away"], g2["ml_home"], g2["spread_home"], g2["total"]) == ("+154", "-183", "-3.5", "47.5")
    assert tail == "(킥오프 전 마지막 판 12-25 09:03)" and g["ml_away"] == ""          # 원본은 그대로
    assert NP.ml_show(g, wd) == ("+154", "-183", "(킥오프 전 마지막 판 12-25 09:03)")
    later = dict(g, status="STATUS_SCHEDULED", kickoff_utc="2099-01-01T00:00Z")
    assert NP.price_fill(later, wd) == (later, "")                                      # 시작 전 경기는 옛 값으로 채우지 않는다
    assert NP._predict_line("GB", "CHI", {"시장": dict(pick="CHI", p=0.622, sa=22.0, sh=25.5)}, frozen=True)[0].count("킥오프 때 동결된 값") == 1
    assert "동결" not in NP._predict_line("GB", "CHI", {"시장": dict(pick="CHI", p=0.622, sa=22.0, sh=25.5)})[0]


def test_props_digest_lines_after_kickoff_show_recorded_rows(monkeypatch):
    """킥오프 지난 경기는 다시 고르지 않고 props_floor.csv 에 기록된 줄을 그대로 보여 준다 · 기록이 없으면 「기록된 줄 없음」(2026-12-25)."""
    import props_floor as PF
    rows = [{"season": str(PF.N.SEASON), "week": "16", "game": "GB@CHI", "team": "CHI", "pid": "p1", "name": "Caleb Williams", "pos": "QB",
             "item": "pass_att", "tier": "sure", "line": "17", "recorded_at": "2026-12-25T17:10Z", "actual": "", "hit": ""}]
    monkeypatch.setattr(PF, "_csv_rows", lambda: [dict(r) for r in rows])
    monkeypatch.setattr(PF, "player_lines", lambda pid, pos, season, week, fetch=False: [("pass_att", "sure", 17, [23] + [32] * 11)])
    monkeypatch.setattr(PF, "game_props", lambda *a, **k: (_ for _ in ()).throw(AssertionError("킥오프 뒤엔 다시 고르지 않는다")))
    g = {"away": "GB", "home": "CHI", "kickoff_utc": "2026-12-25T18:00Z", "ml_away": "", "ml_home": ""}
    L = PF.digest_lines("GB", "CHI", {}, {}, g, 16)
    assert L[0].startswith(PF.HEAD) and "픽 팀 CHI(킥오프 때 기록된 줄 그대로" in L[0]
    assert L[1].startswith("    ↳ 확실: Caleb Williams(QB) 패스 시도 17 이상(최근 12경기 12/12 · 최저 23") and "Kalshi" not in L[1]
    assert PF.digest_lines("HOU", "PHI", {}, {}, dict(g, away="HOU", home="PHI"), 16) == ["- 🧱 바닥선 선수 프롭: 해당 없음(킥오프 뒤 판 — 킥오프 전에 기록된 줄 없음)"]


def test_main_qb_out_turns_settled_note_back_into_backup_flag():
    """시즌 주전 QB 가 ESPN Out(부상)이면 「QB 교체 정착(결장 아님) · 감점 없음」 을 백업 QB 선발(감점)로 되돌린다 · 건강 제외(감독 결정)·주전 출전 가능은 그대로(2026-12-25 · 16주차 NE)."""
    import nfl_pull as NP
    settled = "QB 교체 정착 — 시즌 드롭백 최다 {m}(결장 아님) 대신 {e} 가 최근 5경기 연속 선발 · 새 주전으로 봄 · 감점 없음"
    inj = [dict(team="NE", season_main_qb="D.Maye", expected_qb="Tommy DeVito", qb_report="Drake Maye Out", qb_flag="",
                qb_note=settled.format(m="D.Maye", e="Tommy DeVito") + " · 최종 지정 = ESPN 기준(Out 2 · Doubtful 1 · Questionable 3)", out="Drake Maye(QB)", doubtful=""),
           dict(team="NYG", season_main_qb="J.Winston", expected_qb="J.J. McCarthy", qb_report="", qb_flag="", qb_note=settled.format(m="J.Winston", e="J.J. McCarthy"), out="", doubtful=""),
           dict(team="CHI", season_main_qb="C.Keenum", expected_qb="Caleb Williams", qb_report="", qb_flag="", qb_note=settled.format(m="C.Keenum", e="Caleb Williams"), out="", doubtful="")]
    rows = [dict(team="NE", player="Drake Maye", pos="QB", status="Out", reason="Lower Leg"),
            dict(team="NE", player="Tommy DeVito", pos="QB", status="Questionable", reason="Chest"),
            dict(team="CHI", player="Case Keenum", pos="QB", status="Out", reason="Coach's Decision")]
    assert NP._main_qb_out_flag(inj, rows) == 1
    ne, nyg, chi = inj
    assert ne["qb_flag"] == "백업 QB 선발 — 시즌 주전 D.Maye ESPN Out 대신 예상 선발 Tommy DeVito(연속 선발 중이어도 주전이 결장이면 감점 유지) · QB 보고 Drake Maye Out"
    assert ne["qb_note"] == "최종 지정 = ESPN 기준(Out 2 · Doubtful 1 · Questionable 3)" and "결장 아님" not in ne["qb_note"]
    assert nyg["qb_flag"] == "" and "QB 교체 정착" in nyg["qb_note"]        # 주전이 건강한 교체 = 그대로 감점 없음
    assert chi["qb_flag"] == "" and "QB 교체 정착" in chi["qb_note"]        # 건강 제외(감독 결정)는 결장 아님
    assert NP._main_qb_out_flag(inj, rows) == 0                              # 두 번 돌려도 그대로


def test_espn_final_fill_week_window_starts_after_previous_game(tmp_path):
    """이번 주 Q/D 행 창 = 직전 경기 다음 날부터(휴식 일수 기준) — 월요일 저녁에 오른 Questionable 행도 잡는다 · 직전 경기 날 행은 제외(2026-12-25 · CLE Tytus Howard)."""
    import nfl_pull as N
    from datetime import datetime
    wd = str(tmp_path)
    N.wcsv(os.path.join(wd, "games.csv"), ["kickoff_utc", "kickoff_et", "away", "home", "away_rest", "home_rest"], [["2026-12-27T18:00Z", "Sun 12-27 13:00", "CLE", "BAL", "7", "14"]])
    st = N._final_report_start({"kickoff_utc": "2026-12-27T18:00Z", "kickoff_et": "Sun 12-27 13:00"})
    assert N._week_window_start(st, "2026-12-27T18:00Z", "7") == datetime(2026, 12, 21, 6)
    assert N._week_window_start(st, "2026-12-27T18:00Z", "14") == datetime(2026, 12, 20, 16)      # 바이 주 = 최종 보고 5일 전까지만
    assert N._week_window_start(st, "2026-12-27T18:00Z", "") == datetime(2026, 12, 22, 16)        # 휴식 일수 모름 = 종전 3일

    def inj(t):
        return {"team": t, "final_pending": "미발표", "out": "", "doubtful": "", "questionable": "", "n_out": "0", "n_doubtful": "0", "n_questionable": "0",
                "n_starters_missing": "0", "qb_report": "", "qb_flag": "", "qb_note": ""}

    def row(pl, st_, when):
        return {"team": "CLE", "player": pl, "pos": "OT", "status": st_, "reason": "Knee", "announced_utc": when, "star": "1", "snap_pct": "84"}
    xs = [inj("CLE")]
    assert N._espn_final_fill(wd, xs, [row("Final Q", "Questionable", "2026-12-25T19:44"), row("Monday Q", "Questionable", "2026-12-22T01:30"),
                                       row("In Game Q", "Questionable", "2026-12-20T20:35")]) == 1
    assert xs[0]["questionable"] == "Final Q(OT · ★스냅 84%) · Monday Q(OT · ★스냅 84%)"


def test_espn_name_map_matches_nickname_but_not_other_player():
    """2026-12-25 SEA 「Irvin Charles」(주간 Q) = ESPN 「Irv Charles」(공식 비활성) — 같은 선수로 맞추고, 성만 같은 다른 선수는 안 맞춘다."""
    epos = {"irv charles": "WR", "juju brents": "CB", "josh allen": "QB", "branson taylor": "G", "tre harris": "WR"}
    al = N._espn_name_map(["Irvin Charles(WR · 스냅 5%)", "Julius Brents(CB)", "Jonathan Allen(DT · 스냅 60%)", "Logan Taylor(G)", "Tre Harris(WR)"], epos)
    assert al == {"irvin charles": "irv charles", "julius brents": "juju brents", "tre harris": "tre harris"}
    # 포지션을 모르면 이름 앞 글자 포함 관계일 때만
    assert N._espn_name_map(["Irvin Charles"], {"irv charles": ""}) == {"irvin charles": "irv charles"}
    assert N._espn_name_map(["Julius Brents"], {"juju brents": ""}) == {}
    # 두 명이 한 ESPN 이름에 겹치면 맞추지 않는다
    assert N._espn_name_map(["Jalen Carter(DT)", "Jordan Carter(DE)"], {"jc carter": "DL", "j carter": ""}) == {}

def test_repub_check_needs_only_on_five_changes(tmp_path):
    # 2026-12-26: 재발행은 이길 팀·별·판단 근거 각도·스프레드 픽·주전 결장 수/QB 가 직전 발행과 다를 때만(배당만 움직인 것은 불필요)
    import repub_check as RC
    def sec(pct, stars, sp, miss, qb="Sam Darnold", ang=""):
        return (f"## LA@SEA  Fri\n\n- 🔮 **예측**: 이길 팀 **SEA {pct}% {stars}**(2018~25)\n- 🆕 직전 판(12-25 15:53) 대비 변동: 없음\n"
                f"- 부상·QB LA: 예상 QB Matthew Stafford(시즌 주전 M.Stafford) · Out 1\n- 부상·QB SEA: 예상 QB {qb}(시즌 주전 S.Darnold) · Out 1\n"
                f"| 주전 결장(스냅 60%+) | ★주전 Out/Doubtful {miss[0]}명 | ★주전 Out/Doubtful {miss[1]}명 | 0 |\n"
                f"- 🔎 관찰 각도(페이퍼): A6 LA +3.5 — 이동{ang}\n- 📏 스프레드 픽: {sp}\n")
    wd = str(tmp_path)
    open(os.path.join(wd, "DIGEST-1225-1619.md"), "w", encoding="utf-8").write("# 머리\n\n" + sec(64, "★★", "**LA +3.5** — 이동", (1, 1)))
    open(os.path.join(wd, "발행-1225-1626-LASEA.md"), "w", encoding="utf-8").write(
        "🏈 LA@SEA · 킥오프 금 17:15 PT · 판 16:19\n- 예측: 승자 SEA 64% ★★ · 근거 시장 그대로\n- 판단: 패스\n- 스프레드 픽: LA +3.5 — 이동\n")
    same = sec(65, "★★", "**LA +3.5** — 이동", (1, 1))          # 배당만 1%p
    assert "불필요" in RC.line(wd, "LA@SEA", same)
    assert "**필요** — 별" in RC.line(wd, "LA@SEA", sec(70, "★★★", "**LA +3.5** — 이동", (1, 1)))
    assert "스프레드 픽 LA +3.5 → 없음" in RC.line(wd, "LA@SEA", sec(64, "★★", "없음(걸린 조건 없음)", (1, 1)))
    assert "주전 결장 수 LA 1 / SEA 1 → LA 2 / SEA 1" in RC.line(wd, "LA@SEA", sec(64, "★★", "**LA +3.5** — 이동", (2, 1)))
    assert "SEA 예상 QB Sam Darnold → Drew Lock" in RC.line(wd, "LA@SEA", sec(64, "★★", "**LA +3.5** — 이동", (1, 1), qb="Drew Lock"))
    assert "새로 생김(A8)" in RC.line(wd, "LA@SEA", sec(64, "★★", "**LA +3.5** — 이동", (1, 1), ang=" / A8 SEA ML(-203) — 접전"))
    assert "불필요" in RC.line(wd, "LA@SEA", sec(64, "★★", "**LA +3.5** — 이동", (1, 1), ang=" / A8 LA ML(+168) — 접전"))   # 반대쪽 각도는 근거 아님
    assert "첫 발행" in RC.line(wd, "GB@CHI", sec(64, "★★", "없음", (0, 0)).replace("LA@SEA", "GB@CHI"))
    L = same.split("\n")
    out = RC.annotate(L, wd)
    assert out[out.index(next(x for x in out if x.startswith("- 🆕"))) + 1].startswith("- 🔁 재발행 판정")
    assert RC.annotate(L, wd, {"LA@SEA"}) == L                    # 시작한 경기는 줄 없음

def test_repub_check_without_spread_pick_line(tmp_path):
    """2026-12-28(수집 제보): 스프레드 픽 중단(12/27) 뒤 발행문·다이제스트에 그 줄이 없으면 🔁 줄에서도 뺀다(「스프레드 픽 ?」 로 나오던 것) · 네 가지 비교."""
    import repub_check as RC
    sec = ("## NYG@DET  Mon 12-28 20:15 ET\n- 🔮 **예측**: 이길 팀 **DET 73% ★★★** — 시장\n{sp}| 주전 결장 | Out/Doubtful 4명 | Out/Doubtful 0명 |\n"
           "- 부상·QB NYG: 예상 QB J.J. McCarthy\n- 부상·QB DET: 예상 QB Jared Goff\n- 🔎 관찰 각도(페이퍼): A8 DET ML(-322) — 접전\n")
    pub = "🏈 NYG@DET — Mon 12-28 17:15 PT · 판 13:43\n- 예측: 승자 DET 73% ★★★\n- 판단: 소액 관심\n{sp}"
    wd = str(tmp_path)
    w = lambda n, t: (tmp_path / n).write_text(t, encoding="utf-8")
    w("DIGEST-1228-1343.md", sec.format(sp="")); w("발행-1228-1350-NYGDET-재발행.md", pub.format(sp=""))
    ln = RC.line(wd, "NYG@DET", sec.format(sp=""))
    assert "불필요" in ln and "네 가지 같음" in ln and "스프레드 픽" not in ln and "?" not in ln
    ln = RC.line(wd, "NYG@DET", sec.format(sp="- 📏 스프레드 픽: 없음(걸린 조건 없음)\n"))      # 다이제스트엔 있는데 발행문에 빠졌으면 그렇게 적는다
    assert "스프레드 픽 줄 없음" in ln and "네 가지 같음" in ln
    w("발행-1228-1350-NYGDET-재발행.md", pub.format(sp="- 스프레드 픽: 없음\n"))
    ln = RC.line(wd, "NYG@DET", sec.format(sp="- 📏 스프레드 픽: 없음(걸린 조건 없음)\n"))
    assert "스프레드 픽 없음" in ln and "다섯 가지 같음" in ln


def test_repub_check_star_edge_under_one_point(tmp_path):
    # 2026-12-26 Paul 「둘 다 이대로 진행해」: 별만 바뀌고 확률 변화가 1%p 미만(경계 걸침)이면 불필요 · 다른 사유가 있으면 같이 적는다 · 1%p 이상이면 필요
    import repub_check as RC
    def sec(pct, stars, raw, sp="없음(걸린 조건 없음)"):
        return (f"## JAX@DAL  Sun\n\n- 🔮 **예측**: 이길 팀 **JAX {pct}% {stars}**(2018~25)\n- 🆕 직전 판 대비 변동: 없음\n"
                f"    ↳ 무비그 확률(수수료 뺀 시장 확률): 승리 JAX {raw}% / DAL {100 - raw:.1f}%\n- 🔎 관찰 각도(페이퍼): 없음\n- 📏 스프레드 픽: {sp}\n")
    wd = str(tmp_path)
    open(os.path.join(wd, "DIGEST-1226-0912.md"), "w", encoding="utf-8").write("# 머리\n\n" + sec(65, "★★★", 65.2))
    open(os.path.join(wd, "발행-1226-0920-JAXDAL.md"), "w", encoding="utf-8").write(
        "🏈 JAX@DAL · 킥오프 일 17:20 PT · 판 09:12\n- 예측: 승자 JAX 65% ★★★ · 근거 시장 그대로\n- 판단: 패스\n- 스프레드 픽: 없음\n")
    ln = RC.line(wd, "JAX@DAL", sec(65, "★★", 64.9))
    assert "불필요" in ln and "경계 걸침(확률 65.2 → 64.9%" in ln and "재발행 사유 아님" in ln
    assert "**필요** — 별 ★★★(65%) → ★★(64%)" in RC.line(wd, "JAX@DAL", sec(64, "★★", 64.1))          # 1.1%p — 필요
    ln = RC.line(wd, "JAX@DAL", sec(65, "★★", 64.9, sp="**DAL +3.5** — 이동"))
    assert "**필요**" in ln and "경계 걸침" in ln and "스프레드 픽 없음 → DAL +3.5" in ln                     # 다른 사유가 있으면 별 변화도 같이
    # 소수 값을 못 읽으면 표시 정수 % 끼리(같은 정수 = 걸침)
    nor = sec(65, "★★", 64.9).replace("    ↳ 무비그 확률(수수료 뺀 시장 확률): 승리 JAX 64.9% / DAL 35.1%\n", "")
    assert "불필요" in RC.line(wd, "JAX@DAL", nor) and "확률 65 → 65%" in RC.line(wd, "JAX@DAL", nor)


def _gen_pub_funcs():
    import ast
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "gen_pub.py"), encoding="utf-8").read()
    body = [n for n in ast.parse(src).body if isinstance(n, (ast.FunctionDef, ast.Import))]
    ns = {}
    exec(compile(ast.Module(body=body, type_ignores=[]), "gen_pub", "exec"), ns)
    return ns


def test_gen_pub_roster_short_splits_doubtful_and_keeps_no_snap_out():
    # 2026-12-26: Doubtful 은 「주전급 결장」 수에 안 섞고 따로 · 스냅 표시 없는 Out 도 적는다(CAR Waller · TB Winfield)
    G = _gen_pub_funcs()
    car = ("예상 QB Bryce Young(시즌 주전 B.Young) · Out 2 / Doubtful 1 / Questionable 1 — Out: Feleipe Franks(TE · 스냅 1% · IR) · Patrick Jones II(LB · 스냅 47%)"
           " — Doubtful: Darren Waller(TE · ★스냅 60%) — Questionable: Jalen Coker(WR · ★스냅 86%) · ★주전급(스냅 60%+) Out/Doubtful 1명")
    s = G["roster_short"]("CAR", car)
    assert "주전급 결장 0명." in s and "Doubtful Darren Waller(TE · 주전급)." in s and "그 밖 Out(스냅 40%+): Jones(LB)." in s
    assert "그 밖 Out(스냅 40% 미만): Franks(TE)." in s   # 12/26: 스냅 40% 미만 Out·IR 도 적는다
    assert "Questionable Jalen Coker(WR · 주전급)." in s
    tb = ("예상 QB Baker Mayfield(시즌 주전 B.Mayfield) · Out 3 / Doubtful 0 / Questionable 0 — Out: Vita Vea(DL · ★스냅 71% · IR) · Antoine Winfield Jr.(S)"
          " · Bucky Irving(RB · ★스냅 77%) · ★주전급(스냅 60%+) Out/Doubtful 2명")
    s = G["roster_short"]("TB", tb)
    assert "주전급 결장 2명 — Vea(DL) · Irving(RB)." in s and "그 밖 Out(최근 3경기 출전 없음): Winfield(S)." in s


def test_snap_map_nickname_fallback():
    # 2026-12-26: ESPN 별명(JuJu·Mike·Irv) ↔ PFR 본명(Julius·Michael·Irvin) — 같은 팀·같은 성·앞 두 글자, 후보 하나일 때만
    m = N._SnapMap({("MIA", "julius brents"): 1.0, ("BUF", "michael danna"): 0.29, ("CHI", "jaylon johnson"): 1.0, ("CHI", "roschon johnson"): 0.03,
                    ("KC", "trey smith"): 1.0, ("NYG", "jalen smith"): 0.5, ("NYG", "jaylon smith"): 0.7})
    assert m.get(("MIA", "juju brents")) == 1.0 and m.get(("BUF", "mike danna")) == 0.29
    assert m.get(("CHI", "buddy johnson")) is None and m.get(("KC", "melvin smith")) is None      # 앞 두 글자 다름 → 다른 선수
    assert m.get(("NYG", "ja smith")) is None                                                      # 후보 둘 → 값 없음
    assert m.get(("DAL", "juju brents")) is None and (m.get(("MIA", "brents")) or 0) == 0          # 다른 팀 · 성만
    assert m.get(("CHI", "jaylon johnson")) == 1.0 and m.get(("X", "y z"), 0) == 0


def test_repub_check_miss_stage():
    # 2026-12-26: 주전 결장 수는 지금 최종 지정(Out/Doubtful)이 나온 팀만 비교 — 연습 불참·보고 전 단계 수는 사유가 아니다
    import repub_check as RC
    row = lambda a, b: f"## NYG@DET  x\n| 주전 결장(스냅 60%+) | ★주전 {a} | ★주전 {b} | 0 |\n"
    v = RC.digest_values(row("연습 불참 4명", "Out/Doubtful 1명"))
    assert v["miss"] == (4, 1) and v["miss_final"] == (False, True)
    v = RC.digest_values(row("IR·명단 결장(이번 주 보고 전) 1명", "Out/Doubtful 0명"))
    assert v["miss"] == (1, 0) and v["miss_final"] == (False, True)


def test_repub_check_miss_names_not_counts(tmp_path):
    # 2026-12-26: 같은 ★ 명단인데 표의 수만 다른 판(세는 방식 수정 전후 · CLE@BAL 3 → 4)은 「필요」 가 아니다 — 이름이 바뀌면 필요
    import repub_check as RC
    def sec(n, names):
        out = " · ".join(f"{x}(LB · ★스냅 70%)" for x in names)
        return ("## CLE@BAL  x\n- 🔮 **예측**: 이길 팀 **BAL 59% ★★**\n- 📏 스프레드 픽: **BAL -3** — x\n"
                f"| 주전 결장(스냅 60%+) | ★주전 Out/Doubtful 0명 | ★주전 Out/Doubtful {n}명 | 0 |\n"
                "- 부상·QB CLE: 예상 QB S Sanders(시즌 주전 D.Watson) · Out 0 / Doubtful 0 / Questionable 0\n"
                f"- 부상·QB BAL: 예상 QB J Brissett(시즌 주전 J.Brissett) · Out {len(names)} / Doubtful 0 / Questionable 0 — Out: {out} · ★주전급(스냅 60%+) Out/Doubtful {n}명\n")
    wd = str(tmp_path)
    open(os.path.join(wd, "DIGEST-1226-0912.md"), "w", encoding="utf-8").write(sec(3, ["A Green", "B Bateman", "C Wiggins", "D Hend"]))
    open(os.path.join(wd, "발행-1226-0920-x.md"), "w", encoding="utf-8").write(
        "🏈 CLE@BAL · 킥오프 일 10:00 PT · 판 09:12\n- 예측: 승자 BAL 59% ★★\n- 판단: 패스\n- 스프레드 픽: BAL -3 — x\n")
    need, why, pub = RC.verdict(wd, "CLE@BAL", RC.digest_values(sec(4, ["A Green", "B Bateman", "C Wiggins", "D Hend"])))
    assert pub and not need, why
    need, why, pub = RC.verdict(wd, "CLE@BAL", RC.digest_values(sec(4, ["A Green", "B Bateman", "C Wiggins", "E New"])))
    assert need and "새로 E New" in " ".join(why) and "빠짐 D Hend" in " ".join(why)


def test_overlay_keeps_club_designation_when_espn_out_is_older(tmp_path):
    # 2026-12-26(16주차 CAR Ekwonu): ESPN Out 발표가 구단 최종 보고보다 앞서면 구단 지정(Questionable)을 따르고, 최종 보고 뒤의 ESPN Out 은 종전대로 Out 으로 옮긴다
    wd = str(tmp_path / "2026-w16"); os.makedirs(wd)
    N.wcsv(os.path.join(wd, "games.csv"), ["kickoff_utc", "kickoff_et", "away", "home", "away_rest", "home_rest"],
           [["2026-12-27T18:00Z", "Sun 12-27 13:00", "CAR", "PIT", "7", "7"]])
    hdr = ["team", "report_week", "expected_qb", "depth_qb1", "season_main_qb", "qb_report", "qb_flag", "qb_note", "n_out", "n_doubtful", "n_questionable",
           "out", "doubtful", "questionable", "final_pending", "n_dnp", "n_limited", "dnp", "limited", "n_starters_missing", "espn_only_out"]
    def row(t, q):
        return [t, "16", "QB One", "QB One", "Q.One", "", "", "", 0, 0, 2, "", "", q, "", 0, 0, "", "", 0, ""]
    N.wcsv(os.path.join(wd, "injuries.csv"), hdr, [row("CAR", "Old Out(T · ★스냅 90%) · New Out(WR · ★스냅 80%) · Ir Back(CB)"), row("PIT", "")])
    N.wcsv(os.path.join(wd, "inactives.csv"), ["game", "team", "player", "pos", "status", "reason", "detail", "announced_utc", "official", "star", "snap_pct"],
           [["CAR@PIT", "CAR", "Old Out", "OT", "Out", "Knee", "", "2026-12-22T01:42", "0", "1", "90"],      # 최종 보고(12-25 16:00Z) 앞 = 옛 값
            ["CAR@PIT", "CAR", "Ir Back", "CB", "Out", "IR · Quadriceps", "", "2026-12-21T20:48", "0", "0", ""],   # IR 인데 구단 보고 Questionable = 복귀 절차
            ["CAR@PIT", "CAR", "Late Star", "S", "Out", "Back", "", "2026-12-26T19:25", "0", "1", "75"],      # 주간 보고 밖 · 최종 보고 뒤 부상 Out = out 열로(12/26 BAL Hawkins)
            ["CAR@PIT", "CAR", "Old Gone", "LB", "Out", "Knee", "", "2026-12-10T19:25", "0", "1", "70"],       # 주간 보고 밖 · 최종 보고 앞 = ESPN 명단에만 Out 그대로
            ["CAR@PIT", "CAR", "Scratch", "RB", "Out", "Coach's Decision", "", "2026-12-26T19:25", "0", "0", "20"],
            ["CAR@PIT", "CAR", "New Out", "WR", "Out", "Ankle", "", "2026-12-26T20:00", "0", "1", "80"]])    # 최종 보고 뒤 강등 = 옮김
    assert N._overlay_official_out(wd) == 2
    x = next(r for r in N.rd(os.path.join(wd, "injuries.csv")) if r["team"] == "CAR")
    assert x["questionable"] == "Old Out(T · ★스냅 90%) · Ir Back(CB)" and x["out"] == "New Out(WR · ★스냅 80% · ESPN Out) · Late Star(S · ★스냅 75% · ESPN Out)"
    assert x["espn_only_out"] == "Old Gone · Scratch"
    assert "Ir Back(Questionable · 부상자 명단(IR) 복귀 절차 — 경기 전 등록돼야 출전)" in x["qb_note"]
    assert str(x["n_starters_missing"]) == "2" and "Old Out(Questionable · ESPN Out 발표 12-22)" in x["qb_note"]


def test_odds_stamp_is_scoreboard_fetch_time(tmp_path, monkeypatch):
    # 2026-12-26: 💵 「조회」 = 스코어보드 파일을 받은 시각(캐시 재사용이면 실행 시각보다 앞)
    from datetime import datetime
    monkeypatch.setattr(N, "week_dir_from_game", lambda g: str(tmp_path))
    f = tmp_path / "espn_scoreboard.json"; f.write_text("{}")
    ts = datetime(2026, 12, 26, 12, 1, 25).timestamp(); os.utime(str(f), (ts, ts))
    assert N._odds_stamp({}).strftime("%m-%d %H:%M") == "12-26 12:01"


def test_repub_check_counts_espn_only_starter_out(tmp_path):
    # 2026-12-26(CLE@BAL — BAL Hawkins ★75% 가 발행 뒤 ESPN Out · 주간 보고 밖): 🏥 줄의 ★ 이름도 합쳐 비교 · 별칭(Mike Hall Jr. = Michael Hall)은 같은 선수
    import repub_check as RC
    def sec(hosp):
        return ("## CLE@BAL  x\n- 🔮 **예측**: 이길 팀 **BAL 59% ★★**\n- 📏 스프레드 픽: **BAL -3** — x\n"
                "| 주전 결장(스냅 60%+) | ★주전 Out/Doubtful 1명 | ★주전 Out/Doubtful 1명 | 0 |\n"
                "- 부상·QB CLE: 예상 QB S Sanders(시즌 주전 D.Watson) · Out 1 — Out: Michael Hall(DT · ★스냅 62%) · ★주전급(스냅 60%+) Out/Doubtful 1명\n"
                "- 부상·QB BAL: 예상 QB J Brissett(시즌 주전 J.Brissett) · Out 1 — Out: Mike Green(LB · ★스냅 60%) · ★주전급(스냅 60%+) Out/Doubtful 1명\n"
                f"- 🏥 결장 명단(ESPN): 공식 비활성 미발표 · 주간 보고 Out 기준 CLE Out 1 — ★Mike Hall Jr.(DT · 스냅 62% · Concussion) / BAL Out 2 — {hosp}★Mike Green(LB · 스냅 60% · Foot) · ★주전 결장(ESPN 명단 Out ∪ 주간 보고 Out) CLE 1 / BAL 2 — 값만\n")
    wd = str(tmp_path)
    open(os.path.join(wd, "DIGEST-1226-0912.md"), "w", encoding="utf-8").write(sec(""))
    open(os.path.join(wd, "발행-1226-0920-x.md"), "w", encoding="utf-8").write(
        "🏈 CLE@BAL · 킥오프 일 10:00 PT · 판 09:12\n- 예측: 승자 BAL 59% ★★\n- 판단: 패스\n- 스프레드 픽: BAL -3 — x\n")
    need, why, pub = RC.verdict(wd, "CLE@BAL", RC.digest_values(sec("")))
    assert pub and not need, why
    need, why, pub = RC.verdict(wd, "CLE@BAL", RC.digest_values(sec("★Jaylinn Hawkins(S · 스냅 75% · Back) · ")))
    assert need and "BAL 새로 Jaylinn Hawkins" in " ".join(why) and "CLE 1 / BAL 1 → CLE 1 / BAL 2" in " ".join(why), why


def test_true_starts_first_dropback_qb_not_schedule_or_dropback_leader():
    """2026-12-27: 실제 선발 = 그 경기 첫 드롭백 QB(스냅 기록 포지션 QB). 일정표 qb_name 은 틀릴 수 있고(10주차 ARI Minshew ← 실제 Beck),
    드롭백 최다는 교체 출전을 선발로 센다(15주차 Beck)."""
    import nfl_pull as NP
    from collections import defaultdict
    first = {("ARI", 10): {"C.Beck": 40.0}, ("ARI", 15): {"K.Slovis": 55.0, "C.Beck": 2100.0, "B.Gillikin": 900.0},
             ("BAL", 9): {"D.Henry": 30.0, "J.Fagnano": 80.0}, ("BAL", 8): {"L.Jackson": 44.0, "T.Huntley": 300.0, "J.Fagnano": 900.0}, ("XX", 1): {"A.Trick": 10.0, "B.Real": 20.0}}
    db = defaultdict(dict, {("ARI", 10): {"C.Beck": 23}, ("ARI", 15): {"K.Slovis": 19, "C.Beck": 22, "B.Gillikin": 1}, ("BAL", 9): {"D.Henry": 1, "J.Fagnano": 19},
                            ("BAL", 8): {"L.Jackson": 1, "T.Huntley": 5, "J.Fagnano": 24}, ("XX", 1): {"A.Trick": 1, "B.Real": 30}})
    snaps = {("ARI", 10): ["Carson Beck"], ("ARI", 15): ["Kedon Slovis", "Carson Beck"], ("BAL", 9): ["Joe Fagnano"], ("BAL", 8): ["Lamar Jackson", "Tyler Huntley", "Joe Fagnano"]}
    old = {t: dict(v) for t, v in NP._TRUE_STARTS.items()}
    try:
        NP._fill_true_starts(first, db, snaps)
        assert NP._TRUE_STARTS["ARI"] == {10: "Carson Beck", 15: "Kedon Slovis"}
        assert NP._TRUE_STARTS["BAL"] == {9: "Joe Fagnano", 8: "Lamar Jackson"}      # 트릭 플레이 RB 제외 · 첫 드롭백에 다친 주전은 선발
        assert NP._TRUE_STARTS["XX"] == {1: "B.Real"}                                 # 스냅 기록 없으면 드롭백 2회+ 중 첫 선수
        assert NP._true_start_count("ARI", "Carson Beck") == 1 and NP._true_start_count("ARI", "Kedon Slovis") == 1
        assert NP._true_start_count("SEA", "Anyone") is None
    finally:
        NP._TRUE_STARTS.clear(); NP._TRUE_STARTS.update(old)
    assert NP._starts_phrase(2, 1) == "올해 이 팀에서 선발 1경기 · 주로 던진 2경기(교체 출전 포함)"
    assert NP._starts_phrase(2, 0) == "올해 이 팀에서 선발 0경기 — 첫 선발 · 주로 던진 2경기(교체 출전 포함)"
    assert NP._starts_phrase(3, 3) == "올해 이 팀에서 선발 3경기" and NP._starts_phrase(2, None) == "올해 이 팀에서 선발 2경기"


def test_a12_first_start_uses_true_starters():
    """2026-12-27: 일정표에 없는 QB 라도 올 시즌 실제 선발 기록에 있으면 A12 「첫 선발」 이 아니다(16주차 ARI@NO Carson Beck — 10주차에 이미 선발)."""
    seen, last = {"kedon slovis", "josh johnson", "gardner minshew"}, {"ARI": "kedon slovis"}
    true_st = {"ARI": {10: "Carson Beck", 13: "Kedon Slovis", 15: "Kedon Slovis"}}
    assert P.a12_first_start("ARI", "Carson Beck", 16, seen, last, true_st) is False
    assert P.a12_first_start("ARI", "Brand New", 16, seen, last, true_st) is True           # 진짜 첫 선발
    assert P.a12_first_start("ARI", "Kedon Slovis", 16, seen, last, true_st) is False
    assert P.a12_first_start("ARI", "Brand New", 16, seen, last, {}) is True                # 실제 선발 기록을 못 읽으면 일정표 기준 그대로
    assert P.a12_first_start("ARI", "Brand New", 16, seen, {}, {}) is False                 # 직전 선발을 모르면 잡지 않는다
    assert P.a12_first_start("NO", "Brand New", 16, seen, last, {"NO": {15: "Brand New"}}) is False


def test_board_starters_counts_nickname_once():
    """2026-12-27 16주차 MIA — 🏥 줄에 ESPN 「JuJu Brents」 와 주간 보고 「Julius Brents」 가 같이 있으면 주전 결장은 한 명."""
    import nfl_board as B
    ln = ("- 🏥 결장 명단(ESPN): LAC Out 1 — Tre' Harris(WR · 스냅 59% · Back) / MIA Out 3 — ★JuJu Brents(CB · 스냅 100% · Knee · 발표 08:35) · "
          "Chris Johnson(DB · ★스냅 99% · IR · 주간 보고) · Julius Brents(CB · ★스냅 100% · 당일 비활성 · 주간 보고) · MIA ★주전 결장 3")
    assert B._parse_starters(ln, "LAC", "MIA") == {"LAC": [], "MIA": ["JuJu Brents(CB)", "Chris Johnson(DB)"]}
    two = ln.replace("Julius Brents(CB · ★스냅 100%", "Marcus Brents(CB · ★스냅 100%")
    assert len(B._parse_starters(two, "LAC", "MIA")["MIA"]) == 3   # 같은 성·다른 이름은 다른 사람


def test_espn_only_out_uses_nickname_map(tmp_path):
    """2026-12-27: 주간 보고 「Julius Brents」 와 ESPN 「JuJu Brents」 는 같은 선수 — 「ESPN 명단에만 Out」 에 또 나오면 안 된다(16주차 MIA)."""
    import nfl_pull as NP
    wd = str(tmp_path)
    NP.wcsv(os.path.join(wd, "inactives.csv"), ["game", "team", "player", "pos", "status", "reason", "detail", "announced_utc", "official", "star", "snap_pct"],
            [["LAC@MIA", "MIA", "JuJu Brents", "CB", "Out", "Knee", "", "2026-12-27T16:35", "1", "1", "100"],
             ["LAC@MIA", "MIA", "Alan Herron", "OT", "Out", "Coach's Decision", "", "2026-12-27T16:35", "1", "0", ""]])
    x = {"out": "Jalen Reagor(WR · 스냅 27%) · Julius Brents(CB · ★스냅 100% · 당일 비활성)", "doubtful": "", "questionable": "Trey Moore(LB)"}
    assert NP._espn_only_out(wd, "MIA", x) == ["Alan Herron"]


def test_pub_stars_drive_star_tally(tmp_path, monkeypatch):
    """2026-12-27: 발행문 「75% ★★★」(실제 74.8%)는 p_pick 0.750 으로 저장돼도 별점별 집계에서 ★★★ 로 세야 한다. 별이 안 적힌 옛 행은 p_pick 으로."""
    import predictions as PR
    wd = tmp_path / "w"; wd.mkdir()
    monkeypatch.setattr(PR.N, "week_dir", lambda w: str(wd)); monkeypatch.setattr(PR, "path", lambda w: str(wd / "predictions.csv"))
    PR.N.wcsv(str(wd / "games.csv"), ["game_id", "away", "home", "kickoff_utc", "spread_home", "total"], [["g1", "ARI", "NO", "2026-12-27T18:00Z", "-7.5", "44.5"]])
    PR.N.wcsv(str(wd / "predictions.csv"), PR.HDR, [])
    PR.add_pub(16, "ARI@NO", "NO", 0.75, None, None, pub_stars=3)
    r = PR.N.rd(str(wd / "predictions.csv"))[0]
    assert r["pub_stars"] == "3" and PR.row_stars(r) == 3 and PR.stars(0.75) == 4
    assert PR.row_stars({"p_pick": "0.750", "pub_stars": ""}) == 4 and PR.row_stars({"p_pick": "0.640"}) == 2 and PR.row_stars({"p_pick": "0.750", "pub_stars": "9"}) == 4
    rows = [{"src": "발행", "final": "20-10", "flag": "", "result": "W", "p_pick": "0.750", "pub_stars": "3", "margin_err": "", "total_err": "", "spread_hit": "", "total_hit": "", "made_at": ""},
            {"src": "발행", "final": "20-10", "flag": "", "result": "L", "p_pick": "0.750", "pub_stars": "", "margin_err": "", "total_err": "", "spread_hit": "", "total_hit": "", "made_at": ""}]
    st = PR.summary(rows)["발행"]["stars"]
    assert st[3] == (1, 0) and st[4] == (0, 1)


def test_market_model_rows_store_four_decimals():
    """2026-12-27(보드 제보): 시장·모델 행 p_pick 은 소수 4자리 — 0.56532 가 0.565 로 저장되면 보드 56% vs 다이제스트 57% 로 어긋난다. 발행 행(정수 %)은 3자리 그대로."""
    import io, os, re
    src = io.open(os.path.join(os.path.dirname(__file__), "..", "scripts", "predictions.py"), encoding="utf-8").read()
    assert len(re.findall(r"p_pick=f.\{[^}]*:\.4f\}", src)) == 2 and len(re.findall(r"p_pick=f.\{[^}]*:\.3f\}", src)) == 1
    assert f"{100 * float(f'{0.56532:.4f}'):.0f}" == "57" and f"{100 * float(f'{0.56532:.3f}'):.0f}" == "56"


def test_board_freezes_started_game_inputs(tmp_path):
    """2026-12-27 NE@NYJ: 경기 중 다친 QB 가 킥오프 뒤 수집에서 「당일 비활성」 이 돼도 시작한 경기의 보드 값은 킥오프 전 그대로, 시작 전 경기는 새 값."""
    from datetime import datetime, timezone
    import nfl_board as B
    gs = [{"away": "NE", "home": "NYJ", "kickoff_utc": "2026-12-27T18:00Z"}, {"away": "SF", "home": "KC", "kickoff_utc": "2026-12-27T21:25Z"}]
    at = lambda h: datetime(2026, 12, 27, h, 0, tzinfo=timezone.utc)
    act = lambda g, t, p, s: {"game": g, "team": t, "player": p, "status": s}
    pre = ({"NYJ": {"expected_qb": "Geno Smith"}, "SF": {"expected_qb": "Purdy"}}, [act("NE@NYJ", "NYJ", "Geno Smith", "Active"), act("SF@KC", "SF", "Greenlaw", "Questionable")], {"NE@NYJ": {"QB": 26}, "SF@KC": {"QB": 98}})
    post = ({"NYJ": {"expected_qb": "Cade Klubnik"}, "SF": {"expected_qb": "Purdy"}}, [act("NE@NYJ", "NYJ", "Geno Smith", "Out"), act("SF@KC", "SF", "Greenlaw", "Out")], {"NE@NYJ": {"QB": 36}, "SF@KC": {"QB": 97}})
    assert B.freeze_started(str(tmp_path), gs, *post, now=at(19))[0]["NYJ"]["expected_qb"] == "Cade Klubnik"   # 적힌 값이 없으면 그대로
    (tmp_path / "board_freeze.json").unlink()
    assert B.freeze_started(str(tmp_path), gs, *pre, now=at(17)) == pre
    inj, inact, hexv = B.freeze_started(str(tmp_path), gs, *post, now=at(19))
    assert inj["NYJ"]["expected_qb"] == "Geno Smith" and hexv == {"NE@NYJ": {"QB": 26}, "SF@KC": {"QB": 97}}
    assert {(r["player"], r["status"]) for r in inact} == {("Geno Smith", "Active"), ("Greenlaw", "Out")}
    post[1][0]["status"] = B.N.IN_GAME   # 경기 중 이탈은 꼬리표만 새 값 · 예상 QB·육각형은 그대로
    inj, inact, hexv = B.freeze_started(str(tmp_path), gs, *post, now=at(19))
    assert inj["NYJ"]["expected_qb"] == "Geno Smith" and hexv["NE@NYJ"] == {"QB": 26} and len(inact) == 2
    assert B.pos_maps([], inact, "NE", "NYJ")[0]["Geno Smith"].endswith("경기 중 이탈")


def test_in_game_out_is_not_pregame_inactive():
    """2026-12-27: 킥오프 뒤에 내려진 ESPN Out(NE@NYJ Geno Smith 10:45 PT)은 경기 중 이탈 — status 가 Out 이 아니게 돼 결장 수·QB 판정에서 빠진다. 킥오프 전 Out·IR·건강 제외는 그대로."""
    from datetime import datetime
    import nfl_pull as NP
    ko = {"NE@NYJ": datetime(2026, 12, 27, 18, 0)}
    rows = [["NE@NYJ", "NYJ", "Geno Smith", "QB", "Out", "Knee", "", "2026-12-27T18:45", 1, 1, "97"],
            ["NE@NYJ", "NYJ", "A B", "CB", "Out", "Ankle", "", "2026-12-27T16:35", 1, 1, "80"],
            ["NE@NYJ", "NYJ", "C D", "LB", "Out", "IR · Knee", "", "2026-12-27T19:00", 0, 0, ""],
            ["NE@NYJ", "NE", "E F", "WR", "Out", "Coach's Decision", "", "2026-12-27T18:30", 1, 0, ""],
            ["SF@KC", "KC", "G H", "S", "Out", "Hip", "", "2026-12-27T18:45", 0, 1, "90"]]
    assert NP._mark_in_game(rows, ko) == 1
    assert [r[4] for r in rows] == [NP.IN_GAME, "Out", "Out", "Out", "Out"]


def test_repub_check_skips_substitute_sample_names():
    """2026-12-27: 🏥 줄의 「대체 출전 표본」(★주전 결장 수에서 제외) 선수는 🔁 재발행 판정의 ★ 이름에도 넣지 않는다(TEN@LV Zavala — 줄마다 1 vs 2)."""
    import repub_check as RC
    sec = ("- 부상·QB TEN: 예상 QB Cam Ward(시즌 주전 C.Ward) · Out 2 / Doubtful 0 / Questionable 0 — Out: Carnell Tate(WR · ★스냅 71%) · Truman Jones(DE · 스냅 2%) · ★주전급(스냅 60%+) Out/Doubtful 1명\n"
           "- 부상·QB LV: 예상 QB X Y(시즌 주전 X.Y) · Out 0 / Doubtful 0 / Questionable 0\n"
           "- 🏥 결장 명단(ESPN 공식 비활성 · 발표 11:38~11:40 PT ∪ 주간 보고 Out): TEN Out 3 — ★Chandler Zavala(G · 스냅 100% · 직전 경기 0% · 건강 제외 · 발표 11:40 · 대체 출전 표본(직전 경기 미출전·부상 보고 없음 — ★주전 결장 수·새 정보에서 제외)) · "
           "★Carnell Tate(WR · 스냅 71% · 직전 경기 24% · Ankle · 발표 11:40) · Truman Jones(DE · 스냅 2% · 직전 경기 0% · Hamstring) / LV Out 1 — ★Maxx Crosby(DE · 스냅 90% · 직전 경기 80% · Knee · 발표 11:38) · ★주전 결장 TEN 1 / LV 1 — 값만\n")
    out = RC.digest_values(sec)
    assert out["miss_names"] == ({"Carnell Tate"}, {"Maxx Crosby"})


def test_gen_pub_rules_line_without_entries_does_not_crash():
    """2026-12-27(발행 세션 제보): 「🗒️ 규칙 풀이: 이 경기에 걸린 관찰 각도·규칙 없음」 줄은 「풀어 쓴다): 」 토막이 없다 — 두 곳 모두 그 토막이 있을 때만 읽는다."""
    import io, os
    src = io.open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "gen_pub.py"), encoding="utf-8").read()
    assert src.count("rules.index('풀어 쓴다): ')") == src.count("if rules and '풀어 쓴다): ' in rules:") == 2


def test_spread_pick_stopped_after_1227():
    """2026-12-27 Paul 「중단하자」 — 중단 시각 뒤 킥오프 경기는 스프레드 픽 없음 · 그 전 경기는 그대로 · 미채점 행이 지워지지 않게 RETIRED_KEYS 에는 없음."""
    import picks as P
    assert P.sp_active({"kickoff_utc": "2026-12-28T01:20Z"})        # JAX@DAL
    assert not P.sp_active({"kickoff_utc": "2026-12-29T01:15Z"})    # NYG@DET
    assert not P.sp_active({}) and not P.sp_active(None)
    assert "SP" not in P.RETIRED_KEYS
    import team_track as TT
    assert "스프레드 픽이 이 팀일 때" in TT.digest_line("NYG", "BAL") and "스프레드 픽이 이 팀일 때" not in TT.digest_line("NYG", "BAL", show_sp=False)
    import board_phone as BP   # 핸드폰 카드: 칸이 빠지면 뒤 칸 이름·자리도 당겨진다(열 순서로 붙으므로)
    assert 'td:nth-child(10)::before{content:"스프레드 픽"}' in BP.css(True) and 'td:nth-child(11)::before{content:"결과"}' in BP.css(True)
    assert 'td:nth-child(10)::before{content:"결과"}' in BP.css(False) and "스프레드 픽" not in BP.css(False) and '"vd vd"' in BP.css(False)


def test_a6_retired():
    """2026-12-27 Paul 「A6 종결하자」 — 새 행을 만들지 않고 경기 단위 성적에서 빠지며 판정 글이 폐기로 나온다."""
    import picks as P
    assert "A6" in P.RETIRED_KEYS and P.ANGLE_VERDICT["A6"].startswith("폐기")
    assert not {"A7", "A8", "A11", "A12", "A13", "A14"} & set(P.RETIRED_KEYS)


def test_a9_retired(tmp_path, monkeypatch):
    """2027-01-01 Paul 「추천대로 종결하자」 — 새 행을 만들지 않고 미채점 행은 다음 실행에서 지운다 · 채점된 행은 남는다 · 경기 단위 성적에서는 소급 행(A9B)까지 빠진다."""
    import stat_research as SR, team_hex as TH
    gid = "2026_17_IND_CLE"; wd = tmp_path / "2026-w17"; wd.mkdir()
    N.wcsv(str(wd / "games.csv"), ["game_id", "away", "home", "kickoff_utc", "roof"], [[gid, "IND", "CLE", "2099-12-15T18:00Z", "outdoors"]])
    N.wcsv(str(wd / "model.csv"), ["game_id", "away", "home", "mkt_spread_home", "mkt_total"], [[gid, "IND", "CLE", "-3", "41.5"]])
    row = lambda i, res, wk, g="각도 관찰 A9(소급)": {k: "" for k in P.HDR} | dict(id=i, season=2026, week=wk, game="X@Y", market="total", side="Over 40", grade=g, result=res)
    for k, v in (("DATA", str(tmp_path)), ("PICKS", str(tmp_path / "picks.csv")), ("_ONE", {})):
        monkeypatch.setattr(P, k, v)
    monkeypatch.setattr(SR, "load", lambda *a, **k: ({}, {}, {})); monkeypatch.setattr(TH, "week_values", lambda w: {})
    P.save([row("g16:total:A9", "L", 16, P.ANGLE_GRADES["A9"]), row("g14:total:A9B", "W", 14), row("g14:ml:A8B", "W", 14, "각도 관찰 A8(소급)")])
    ids = lambda: {r["id"] for r in P.rd(P.PICKS)}
    now_keys = P.RETIRED_KEYS
    monkeypatch.setattr(P, "RETIRED_KEYS", tuple(k for k in now_keys if k != "A9")); P.angles(17)
    assert f"{gid}:total:A9" in ids()                              # 폐기 전이라면 생기던 경기
    monkeypatch.setattr(P, "RETIRED_KEYS", now_keys); P.angles(17)
    assert ids() == {"g16:total:A9", "g14:total:A9B", "g14:ml:A8B"}
    assert P.ANGLE_VERDICT["A9"].startswith("폐기(2027-01-01")
    assert [P.retired_row({"id": "x:total:" + k}) for k in ("A9", "A9B", "A1B", "A8Bh", "A10", "A11", "SP", "ML")] == [True, True, True, False, True, False, False, False]
    assert P.angle_game_record([r for r in P.rd(P.PICKS) if not P.retired_row(r)])[:3] == (1, 0, 0)


def test_board_marks_retired_angles():
    """2026-12-27 Paul 「A6 종결하자」 — 보드 관찰 표·코드 풀이에서 폐기한 각도는 「판정 20픽」 대신 「판정 = 폐기」 로 보인다."""
    import nfl_board as B
    assert B.retired_note("A6") == "12/27 판정 = 폐기" and B.retired_note("A10") == "11/15 판정 = 폐기"
    assert B.retired_note("A9") == "1/1 판정 = 폐기" and B.retired_note("A8") == "" and B.retired_note("A7") == ""


def test_board_team_state_expected_wins():
    """2026-12-28 Paul 「둘 다 이대로 진행해」 — 팀 상태 표의 두 예측 행에 시장 기대 승수(회색 꼬리 · 색 강조 없음) · 기대가 없는 칸은 성적만."""
    import nfl_board as B, team_track as TT
    row = lambda t, f, ag, *e: [t, "11-3", f, "", ag, "", "", "", "7-6-1", "", "0-0", "", "0-0", "", "", "", "", *e]
    TT._T["v"] = ({"NYG": row("NYG", "4-2", "0-0", 3.4, 0.6, None, None), "DET": row("DET", "9-1", "2-1", 7.0, 2.0, 1.8, 0.2)}, {})
    try:
        h = B.team_state_html(1, {"away": "NYG", "home": "DET"}, "DET", None, "", {})
    finally:
        TT._T.clear()
    m = lambda x: f'<br><span class="muted">시장 기대 {x}</span>'
    assert f'우리가 승자로 예측</td><td>4-2{m("3.4승, +0.6")}</td><td>9-1{m("7.0승, +2.0")}</td>' in h
    assert f'상대를 승자로 예측</td><td>0-0</td><td>2-1{m("1.8승, +0.2")}</td>' in h


def test_backfill_fills_finished_game_without_market_row(tmp_path, monkeypatch):
    """2026-12-28(보드 제보 · 8주차 ATL@TB): 기록 시점에 ML 이 내려가 시장 행이 없던 경기 — 채점 때 끝난 경기만 마감 값으로 채우고, 실시간 행과 아직 안 끝난 경기는 건드리지 않는다."""
    import predictions as PR
    live = {k: "" for k in PR.HDR} | dict(game_id="g1", week="8", game="CAR@GB", src="시장", pick="GB", p_pick="0.6220", made_at="10-29 16:24", line_home="-3.5", total_line="47.5")
    PR.N.wcsv(str(tmp_path / "predictions.csv"), PR.HDR, [[live[k] for k in PR.HDR]])
    PR.N.wcsv(str(tmp_path / "closing.csv"), ["game", "spread_home", "total", "ml_away", "ml_home"],
              [["CAR@GB", "-4", "47", "+160", "-190"], ["ATL@TB", "-2.5", "43.5", "+110", "-130"], ["CHI@SEA", "-3", "44", "+130", "-150"]])
    monkeypatch.setattr(PR.N, "week_dir", lambda w: str(tmp_path))
    monkeypatch.setattr(PR, "_cache_games", lambda w: [{"away_team": g[:3], "home_team": g[4:], "game_id": g, "game_type": "REG"} for g in ("CAR@GB", "ATL@TB", "CHI@SEA")])
    monkeypatch.setattr(PR, "_finals", lambda w: {"CAR@GB": (10.0, 20.0), "ATL@TB": (0.0, 16.0)})
    for _ in range(2):   # 두 번 돌려도 같은 결과
        PR.backfill(8, final_only=True); PR.grade(8)
        R = {(r["game"], r["src"]): r for r in PR.N.rd(str(tmp_path / "predictions.csv"))}
        assert set(R) == {("CAR@GB", "시장"), ("ATL@TB", "시장")}
        assert R[("CAR@GB", "시장")]["p_pick"] == "0.6220" and R[("CAR@GB", "시장")]["made_at"] == "10-29 16:24" and R[("CAR@GB", "시장")]["result"] == "W"
        assert R[("ATL@TB", "시장")]["pick"] == "TB" and R[("ATL@TB", "시장")]["result"] == "W" and R[("ATL@TB", "시장")]["made_at"] == "소급(DK 마감)" and 0.54 < float(R[("ATL@TB", "시장")]["p_pick"]) < 0.55
    PR.backfill(8)
    assert ("CHI@SEA", "시장") in {(r["game"], r["src"]) for r in PR.N.rd(str(tmp_path / "predictions.csv"))}


def test_report_week_no_fallback_to_last_week(tmp_path, monkeypatch):
    """2026-12-29(발행 세션 제보 · 17주차 12-29 06:06판 BAL@CIN): 이번 주 부상 보고 행이 없으면 지난주 지정을 이번 주 지정으로 읽지 않는다 —
    전 팀 「보고 없음」(최종 지정 0팀) · QB 보고 표시 없음 · 지난 보고의 Out/Doubtful 은 prev_* 참고 열로만. 이번 주 행이 오면 종전대로."""
    import nfl_pull as N, adv_players as AP
    assert N._report_week(17, [15, 16]) is None and N._report_week(16, [15, 16]) == 16 and N._report_week(1, []) is None
    cache, wd = tmp_path / "cache", tmp_path / "w17"
    cache.mkdir(); wd.mkdir()
    hdr = ["season", "team", "week", "position", "full_name", "report_status", "practice_status"]

    def inj_file(rows):
        N.wcsv(str(cache / f"injuries_{N.SEASON}.csv"), hdr, [[N.SEASON] + r for r in rows])
    last = [["BAL", 16, "S", "Jaylinn Hawkins", "Out", "Did Not Participate In Practice"], ["BAL", 16, "CB", "Nate Wiggins", "Doubtful", "Limited Participation in Practice"],
            ["BAL", 16, "CB", "Marlon Humphrey", "Questionable", "Limited Participation in Practice"], ["PHI", 16, "QB", "Joe Milton III", "Out", "Did Not Participate In Practice"],
            ["CIN", 14, "LB", "Old Bye Guy", "Out", ""]]
    N.wcsv(str(wd / "games.csv"), ["away", "home", "away_qb", "home_qb", "kickoff_utc"],
           [["PHI", "SF", "Tanner McKee", "Brock Purdy", "2026-12-31T01:15Z"], ["BAL", "CIN", "Jacoby Brissett", "Joe Burrow", "2027-01-03T21:25Z"]])
    monkeypatch.setattr(N, "CACHE", str(cache)); monkeypatch.setattr(N, "week_dir", lambda w: str(wd))
    for f, v in (("_qb1_by_team", ({}, {})), ("_last_starter_by_team", {}), ("_qb_depth_order", {}), ("_snap_pct", {("BAL", "jaylinn hawkins"): 0.75})):
        monkeypatch.setattr(N, f, lambda v=v: v)
    monkeypatch.setattr(AP, "reserve_players", lambda t: {})
    monkeypatch.setattr(N, "ph_inactives", lambda *a, **k: None)
    inj_file(last)
    N.ph_injuries(17)
    R = {r["team"]: r for r in N.rd(str(wd / "injuries.csv"))}
    assert {r["final_pending"] for r in R.values()} == {"보고 없음"} and {r["report_week"] for r in R.values()} == {""}
    b = R["BAL"]
    assert (b["n_out"], b["n_doubtful"], b["n_questionable"], b["n_starters_missing"], b["out"], b["doubtful"]) == ("0", "0", "0", "0", "", "")
    assert (b["prev_week"], b["prev_out"], b["prev_doubtful"]) == ("16", "Jaylinn Hawkins(S · ★스냅 75%)", "Nate Wiggins(CB)")
    assert R["PHI"]["qb_report"] == "" and R["PHI"]["qb_flag"] == "" and R["PHI"]["prev_out"] == "Joe Milton III(QB)"
    assert (R["CIN"]["prev_week"], R["CIN"]["prev_out"]) == ("14", "Old Bye Guy(LB)") and R["SF"]["prev_week"] == ""     # 행이 없는 주(바이)는 건너뛴다 · 보고가 없던 팀은 빈 값
    # 이번 주 행이 오면: 지정이 온 팀 = 최종 · 연습 보고만 온 팀 = 미발표 · 행이 없는(더 늦게 킥오프하는) 팀 = 보고 없음(지난 보고는 참고 열에만)
    inj_file(last + [["CIN", 17, "CB", "Dax Hill", "", "Did Not Participate In Practice"], ["PHI", 17, "QB", "Joe Milton III", "Out", "Did Not Participate In Practice"]])
    N.ph_injuries(17)
    R = {r["team"]: r for r in N.rd(str(wd / "injuries.csv"))}
    assert R["CIN"]["final_pending"] == "미발표" and R["CIN"]["report_week"] == "17" and R["CIN"]["prev_week"] == ""
    assert R["BAL"]["final_pending"] == "보고 없음" and R["BAL"]["out"] == "" and R["BAL"]["prev_out"].startswith("Jaylinn Hawkins")
    # 2026-12-29 QB 보고 벌점 = 예상 선발 본인일 때만: 이 틀은 예상 선발 McKee · 보고 Milton → 메모만(실제 자료에선 시즌 주전 Out + 다른 QB 선발 = 「백업 QB 선발」 벌점이 따로 붙는다)
    assert R["PHI"]["final_pending"] == "" and R["PHI"]["qb_report"] == "Joe Milton III Out" and R["PHI"]["qb_flag"] == "" and R["PHI"]["prev_out"] == ""
    assert "QB 보고 Joe Milton III Out — 예상 선발 Tanner McKee 본인이 아님" in R["PHI"]["qb_note"]


def test_inj_ref_line_is_separate_from_injury_line():
    """2026-12-29: 「- 부상 참고 T」 줄 = 보고 없음 팀의 ESPN 이번 주 표시·지난 보고 주차 지정(표시 전용). 부상·QB 줄과 따로라
    재발행 판정(repub_check)·발행문 명단(gen_pub.roster_short)이 그 이름을 결장으로 읽지 않는다."""
    import nfl_pull as N, repub_check as RC
    x = {"final_pending": "보고 없음", "prev_week": "16", "prev_out": "Jaylinn Hawkins(S · ★스냅 75%)", "prev_doubtful": "Nate Wiggins(CB · ★스냅 65%)",
         "espn_week_doubtful": "", "espn_week_questionable": "Jaylinn Hawkins(S · ★스냅 75%) · Kyle Hamilton(S · ★스냅 82%)"}
    ln = N._inj_ref_line("BAL", x)
    assert ln == ("- 부상 참고 BAL(이번 주 부상 보고 전 · 값만 — ★주전 결장 수·육각형·축·모델에 안 넣음 · 발행 세션 웹 확인 대상): "
                  "ESPN 이번 주 표시(구단 지정 아님) Questionable 2: Jaylinn Hawkins(S · ★스냅 75%) · Kyle Hamilton(S · ★스냅 82%) // "
                  "16주차 지정(지난 보고 · 이번 주 지정 아님) Out 1: Jaylinn Hawkins(S · ★스냅 75%) / Doubtful 1: Nate Wiggins(CB · ★스냅 65%)")
    assert N._inj_ref_line("BAL", dict(x, final_pending="")) == "" and N._inj_ref_line("BAL", dict(x, final_pending="미발표")) == ""
    assert N._inj_ref_line("BAL", {"final_pending": "보고 없음"}) == ""
    assert N._inj_ref_line("BAL", dict(x, espn_week_questionable="", prev_doubtful="")).endswith("): 16주차 지정(지난 보고 · 이번 주 지정 아님) Out 1: Jaylinn Hawkins(S · ★스냅 75%)")
    bal = ("예상 QB Jacoby Brissett(시즌 주전 J.Brissett) · ⚠️ 이번 주 부상 보고 아직 없음(첫 연습 보고 전이거나 부상 보고 자료 갱신 전 — 월요일 경기·주 초 첫 판 등) — 발행 세션 웹 확인 필수"
           " — Out: Rashod Bateman(WR · ★스냅 61% · EXE) · Devontez Walker(WR · ★스냅 60% · IR) · ★주전급(스냅 60%+) IR·명단 결장(이번 주 보고 전) 2명")
    sec = ("## BAL@CIN  x\n| 주전 결장(스냅 60%+) | ★주전 IR·명단 결장(이번 주 보고 전) 2명 | ★주전 IR·명단 결장(이번 주 보고 전) 0명 | 0 |\n"
           f"- 부상·QB BAL: {bal}\n"
           "- 부상·QB CIN: 예상 QB Joe Burrow(시즌 주전 J.Burrow) · ⚠️ 이번 주 부상 보고 아직 없음(첫 연습 보고 전이거나 부상 보고 자료 갱신 전 — 월요일 경기·주 초 첫 판 등) — 발행 세션 웹 확인 필수\n"
           + ln + "\n")
    v = RC.digest_values(sec)
    assert v["miss"] == (2, 0) and v["miss_final"] == (False, False) and v["qb"] == ("Jacoby Brissett", "Joe Burrow")
    assert [sorted(s) for s in v["miss_names"]] == [["Devontez Walker", "Rashod Bateman"], []]
    G = _gen_pub_funcs()
    s = G["roster_short"]("BAL", G["clean"](bal))
    assert "이번 주 부상 보고 전." in s and "Bateman(WR)" in s and "Walker(WR)" in s and "Hawkins" not in s


def test_espn_week_marks_only_no_report_teams(tmp_path):
    """2026-12-29: 보고 없음 팀에만 ESPN 이번 주(직전 경기 다음 날부터 킥오프 전) Doubtful/Questionable 을 참고 열에 —
    부상자 명단·감독 결정·지난주 행·킥오프 뒤 행·이미 결장 목록에 있는 선수는 제외 · ★주전 결장 수는 그대로."""
    import nfl_pull as N
    wd = str(tmp_path)
    N.wcsv(os.path.join(wd, "games.csv"), ["kickoff_utc", "kickoff_et", "away", "home", "away_rest", "home_rest"],
           [["2027-01-01T01:15Z", "Thu 12-31 20:15", "BAL", "CIN", "4", "4"]])

    def row(t, pl, pos, st, when, reason="Knee", star="0", snap=""):
        return {"team": t, "player": pl, "pos": pos, "status": st, "reason": reason, "announced_utc": when, "star": star, "snap_pct": snap}
    rows = [row("BAL", "Jaylinn Hawkins", "S", "Questionable", "2026-12-29T02:10", star="1", snap="75"),
            row("BAL", "Old Q", "CB", "Questionable", "2026-12-27T20:00"),                          # 직전 경기 날(일요일) 행 → 지난주 것
            row("BAL", "Ir Back", "WR", "Questionable", "2026-12-29T02:10", reason="IR · Hamstring"),
            row("BAL", "Rest Vet", "DE", "Questionable", "2026-12-29T02:10", reason="Coach's Decision"),
            row("BAL", "Already Out", "LB", "Questionable", "2026-12-29T02:10"),
            row("BAL", "Late Tag", "G", "Doubtful", "2027-01-01T02:00"),                              # 킥오프 뒤
            row("BAL", "Active Guy", "TE", "Active", "2026-12-29T02:10"),
            row("CIN", "Shemar Stewart", "DE", "Doubtful", "2026-12-28T15:00", snap="21"), row("CIN", "Dax Hill", "CB", "Questionable", "2026-12-29T02:10", star="1", snap="75")]
    xs = [{"team": "BAL", "final_pending": "보고 없음", "out": "Already Out(LB · 스냅 30% · IR)", "doubtful": "", "questionable": "", "espn_only_out": "", "n_starters_missing": "1"},
          {"team": "CIN", "final_pending": "미발표", "out": "", "doubtful": "", "questionable": "", "espn_only_out": ""}]
    assert N._espn_week_marks(wd, xs, rows) == 1
    assert xs[0]["espn_week_questionable"] == "Jaylinn Hawkins(S · ★스냅 75%)" and xs[0]["espn_week_doubtful"] == "" and xs[0]["n_starters_missing"] == "1"
    assert xs[1]["espn_week_doubtful"] == "" and xs[1]["espn_week_questionable"] == ""               # 연습 보고가 온 팀은 연습 보고(DNP·Limited)가 정본
    xs[1]["final_pending"] = "보고 없음"
    assert N._espn_week_marks(wd, xs, rows) == 2
    assert xs[1]["espn_week_doubtful"] == "Shemar Stewart(DE · 스냅 21%)" and xs[1]["espn_week_questionable"] == "Dax Hill(CB · ★스냅 75%)"


def test_props_bad_no_report_reference_columns():
    """2026-12-29: 보고 없음 팀은 ESPN 이번 주 Doubtful/Questionable·지난 보고 주차 Out/Doubtful 선수도 프롭 후보에서 뺀다(열이 비면 영향 없음)."""
    import props_floor as PF
    row = {"final_pending": "보고 없음", "espn_week_questionable": "Samaje Perine(RB · 스냅 44%)", "espn_week_doubtful": "Some Guy(WR)",
           "prev_out": "Will Shipley(RB · 스냅 37%)", "prev_doubtful": ""}
    assert PF._bad("Samaje Perine", row) is True and PF._bad("Will Shipley", row) is True and PF._bad("Some Guy", row) is True
    assert PF._bad("Chase Brown", row) is False and PF._bad("Samaje Perine", {"final_pending": ""}) is False


def test_check_attribution_reads_injury_ref_line():
    """2026-12-29: 「- 부상 참고 T」 줄의 선수도 그 팀 부상 줄로 본다 — 발행문이 그 선수 스냅을 적어도 「부상 줄에 없음」 경고가 안 뜨고, 상대 팀에 붙이면 귀속 오류."""
    import check_nfl as CK
    dsec = ("- 부상·QB BAL: 예상 QB Jacoby Brissett(시즌 주전 J.Brissett) · ⚠️ 이번 주 부상 보고 아직 없음\n- 부상·QB CIN: 예상 QB Joe Burrow(시즌 주전 J.Burrow)\n"
            "- 부상 참고 BAL(이번 주 부상 보고 전 · 값만): ESPN 이번 주 표시(구단 지정 아님) Questionable 1: Jaylinn Hawkins(S · ★스냅 75%)\n")
    bad, warn = CK.attribution("BAL@CIN", "BAL S Hawkins(★ 75%) 는 ESPN Questionable 이다.", dsec)
    assert not bad and not warn
    bad, warn = CK.attribution("BAL@CIN", "CIN S Hawkins(★ 75%) 가 빠진다.", dsec)
    assert bad and "귀속 오류" in bad[0]


def test_overlay_no_report_team_counts_espn_out_this_week(tmp_path):
    """2026-12-29: 「보고 없음」 팀은 ESPN 이 이번 주(직전 경기 다음 날~)에 부상으로 Out 내린 선수를 out 열·★주전 결장 수에 넣는다(표 = 🏥 줄).
    그 주 시작 전 Out(지난주 값)·IR·감독 결정·올해 스냅 없는 선수는 「ESPN 명단에만 Out」 그대로 · 연습 보고만 온 팀(미발표)은 손대지 않는다 · 지난 보고 참고 열에서 같은 선수는 뺀다."""
    wd = str(tmp_path / "2026-w17"); os.makedirs(wd)
    N.wcsv(os.path.join(wd, "games.csv"), ["kickoff_utc", "kickoff_et", "away", "home", "away_rest", "home_rest"],
           [["2027-01-03T18:00Z", "Sun 01-03 13:00", "CLE", "PIT", "7", "7"]])     # 이번 주 시작 = 12-28 06:00Z(직전 경기 12-27 다음 날)
    hdr = ["team", "report_week", "expected_qb", "depth_qb1", "season_main_qb", "qb_report", "qb_flag", "qb_note", "n_out", "n_doubtful", "n_questionable",
           "out", "doubtful", "questionable", "final_pending", "n_dnp", "n_limited", "dnp", "limited", "n_starters_missing", "espn_only_out",
           "prev_week", "prev_out", "prev_doubtful", "espn_week_doubtful", "espn_week_questionable"]
    N.wcsv(os.path.join(wd, "injuries.csv"), hdr,
           [["CLE", "", "QB One", "QB One", "Q.One", "", "", "", 1, 0, 0, "Ir Guy(DT · ★스냅 70% · IR)", "", "", "보고 없음", 0, 0, "", "", 1, "",
             "16", "Collins Like(DT · ★스냅 67%) · Other Prev(CB · ★스냅 80%)", "", "", ""],
            ["PIT", "17", "QB Two", "QB Two", "Q.Two", "", "", "", 0, 0, 0, "", "", "", "미발표", 1, 0, "Some Dnp(T · ★스냅 90%)", "", 1, "", "", "", "", "", ""]])
    N.wcsv(os.path.join(wd, "inactives.csv"), ["game", "team", "player", "pos", "status", "reason", "detail", "announced_utc", "official", "star", "snap_pct"],
           [["CLE@PIT", "CLE", "Collins Like", "DT", "Out", "Achilles", "", "2026-12-28T15:40", "0", "1", "67"],       # 이번 주 부상 Out ★ = out 열 · ★ 수 +1
            ["CLE@PIT", "CLE", "Old Out", "LB", "Out", "Knee", "", "2026-12-26T23:40", "0", "1", "74"],                # 이번 주 시작 전 = 지난주 값 → 꼬리 그대로
            ["CLE@PIT", "CLE", "Ir New", "C", "Out", "IR · Knee", "", "2026-12-29T00:20", "0", "1", "62"],             # IR 사유 → 꼬리 그대로(명단 자료가 맡는다)
            ["CLE@PIT", "CLE", "Scratch", "RB", "Out", "Coach's Decision", "", "2026-12-29T00:20", "0", "0", "20"],
            ["CLE@PIT", "CLE", "No Snap", "WR", "Out", "Ankle", "", "2026-12-29T00:20", "0", "0", ""],
            ["CLE@PIT", "CLE", "Bench Hurt", "G", "Out", "Ankle", "", "2026-12-29T01:00", "0", "0", "30"],              # 이번 주 부상 Out · 주전 아님 = out 열만
            ["CLE@PIT", "CLE", "Week Q", "S", "Questionable", "Groin", "", "2026-12-29T00:42", "0", "1", "85"],
            ["CLE@PIT", "PIT", "Pit Hurt", "QB", "Out", "Hamstring", "", "2026-12-28T21:58", "0", "1", "100"]])        # 연습 보고만 온 팀 = 그대로
    assert N._overlay_official_out(wd) == 2
    R = {r["team"]: r for r in N.rd(os.path.join(wd, "injuries.csv"))}
    c = R["CLE"]
    assert c["out"] == "Ir Guy(DT · ★스냅 70% · IR) · Collins Like(DT · ★스냅 67% · ESPN Out) · Bench Hurt(G · 스냅 30% · ESPN Out)"
    assert (str(c["n_out"]), str(c["n_starters_missing"]), c["final_pending"]) == ("3", "2", "보고 없음")
    assert c["espn_only_out"] == "Old Out · Ir New · Scratch · No Snap"
    assert (c["prev_week"], c["prev_out"]) == ("16", "Other Prev(CB · ★스냅 80%)") and c["espn_week_questionable"] == "Week Q(S · ★스냅 85%)"
    p = R["PIT"]
    assert p["out"] == "" and p["espn_only_out"] == "Pit Hurt" and str(p["n_starters_missing"]) == "1" and p["final_pending"] == "미발표"


def test_qb_return_needs_most_starts_before_season_main():
    """2026-12-29(17주차 PHI): 원래 주전 Hurts(1~5주) → 백업 McKee(6~8주) → Milton(9~15주 · 드롭백 최다 = 시즌 주전) → McKee. McKee 는 Milton 보다 먼저
    선발했지만 「주전 복귀」 가 아니다 — 주전보다 먼저 선발한 QB 가 여럿이면 그중 선발이 가장 많은 QB(원래 주전)만 복귀. 동률은 종전대로 복귀."""
    import nfl_pull as N
    old = dict(N._STARTS)
    try:
        N._STARTS.clear()
        N._STARTS.update({"PHI": {1: "J.Hurts", 2: "J.Hurts", 3: "J.Hurts", 4: "J.Hurts", 5: "J.Hurts", 6: "T.McKee", 7: "T.McKee", 8: "T.McKee",
                                  9: "J.Milton", 11: "J.Milton", 12: "J.Milton", 13: "J.Milton", 14: "J.Milton", 15: "J.Milton", 16: "T.McKee"},
                          "CHI": {1: "C.Williams", 2: "C.Williams", 3: "C.Keenum", 4: "T.Bagent", 5: "T.Bagent"},
                          "WAS": {1: "J.Daniels", 2: "J.Daniels", 3: "M.Mariota", 4: "A.Kaliakmanis"},
                          "TIE": {1: "A.One", 2: "B.Two", 3: "C.Main", 4: "C.Main"}})
        assert not N._is_qb_return("PHI", "Tanner McKee", "J.Milton")     # 그 사이에 잠깐 선발한 백업 → 백업 선발(벌점)
        assert N._is_qb_return("PHI", "Jalen Hurts", "J.Milton")           # 원래 주전 → 복귀
        assert N._is_qb_return("CHI", "Caleb Williams", "T.Bagent") and not N._is_qb_return("CHI", "Case Keenum", "T.Bagent")
        assert N._is_qb_return("WAS", "Jayden Daniels", "M.Mariota")
        assert N._is_qb_return("TIE", "Al One", "C.Main") and N._is_qb_return("TIE", "Bob Two", "C.Main")   # 동률 → 종전대로
    finally:
        N._STARTS.clear(); N._STARTS.update(old)


def test_qb_report_penalty_only_for_expected_starter(tmp_path, monkeypatch):
    """2026-12-29: 「QB 보고」 벌점(모델 −4.5)은 보고에 오른 QB 가 예상 선발 본인일 때만 — 주전이 그대로 뛰는데 백업 QB 가 Out 이면 메모만(5~7주차 CLE Gabriel 등 5건).
    보고에 백업이 먼저 실리고 선발도 Doubtful 이면 선발 행이 대표(종전엔 첫 QB 만 봐서 선발의 지정이 가려졌다)."""
    import nfl_pull as N, adv_players as AP
    cache, wd = tmp_path / "cache", tmp_path / "w17"
    cache.mkdir(); wd.mkdir()
    hdr = ["season", "team", "week", "position", "full_name", "report_status", "practice_status"]
    rows = [["CLE", 17, "QB", "Dillon Gabriel", "Out", ""], ["CLE", 17, "LB", "Some Guy", "Questionable", ""],
            ["WAS", 17, "QB", "Jayden Daniels", "Out", ""],
            ["LAC", 17, "QB", "Trey Lance", "Out", ""], ["LAC", 17, "QB", "Justin Herbert", "Doubtful", ""],
            ["DEN", 17, "QB", "Sam Ehlinger", "Questionable", ""]]
    N.wcsv(str(cache / f"injuries_{N.SEASON}.csv"), hdr, [[N.SEASON] + r for r in rows])
    N.wcsv(str(wd / "games.csv"), ["away", "home", "away_qb", "home_qb", "kickoff_utc"],
           [["CLE", "WAS", "Deshaun Watson", "Jayden Daniels", "2027-01-03T18:00Z"], ["LAC", "DEN", "Justin Herbert", "Bo Nix", "2027-01-03T21:25Z"]])
    monkeypatch.setattr(N, "CACHE", str(cache)); monkeypatch.setattr(N, "week_dir", lambda w: str(wd))
    for f, v in (("_qb1_by_team", ({}, {})), ("_last_starter_by_team", {}), ("_qb_depth_order", {}), ("_snap_pct", {})):
        monkeypatch.setattr(N, f, lambda v=v: v)
    monkeypatch.setattr(AP, "reserve_players", lambda t: {})
    monkeypatch.setattr(N, "ph_inactives", lambda *a, **k: None)
    N.ph_injuries(17)
    R = {r["team"]: r for r in N.rd(str(wd / "injuries.csv"))}
    c = R["CLE"]      # 백업만 Out · 주전 Watson 그대로 → 벌점 없음 · 메모만
    assert c["expected_qb"] == "Deshaun Watson" and c["qb_flag"] == "" and c["qb_report"] == "Dillon Gabriel Out"
    assert "QB 보고 Dillon Gabriel Out — 예상 선발 Deshaun Watson 본인이 아님" in c["qb_note"] and "감점 없음" in c["qb_note"]
    w = R["WAS"]      # 예상 선발 본인이 Out(대신 뛸 QB 를 모름) → 벌점
    assert w["expected_qb"] == "Jayden Daniels" and w["qb_flag"] == "QB 보고 Jayden Daniels Out"
    l = R["LAC"]      # 백업 Out 이 먼저 실려도 선발 Doubtful 행이 대표 → 벌점
    assert l["qb_report"] == "Justin Herbert Doubtful" and l["qb_flag"] == "QB 보고 Justin Herbert Doubtful"
    d = R["DEN"]      # Questionable 은 종전대로 벌점·메모 없음
    assert d["qb_flag"] == "" and "QB 보고" not in d["qb_note"]


def test_espn_final_fill_backup_qb_doubtful_is_note_only(tmp_path):
    """2026-12-29: ESPN 최종 지정으로 채우는 팀도 같은 규칙 — 백업 QB 의 Doubtful 은 메모만, 예상 선발 본인의 Doubtful 만 벌점."""
    import nfl_pull as N
    wd = str(tmp_path)
    N.wcsv(os.path.join(wd, "games.csv"), ["kickoff_utc", "kickoff_et", "away", "home"], [["2026-12-25T21:30Z", "Fri 12-25 16:30", "BUF", "DEN"]])

    def inj(t, exp):
        return {"team": t, "final_pending": "미발표", "out": "", "doubtful": "", "questionable": "", "n_out": "0", "n_doubtful": "0", "n_questionable": "0",
                "n_starters_missing": "0", "expected_qb": exp, "qb_report": "", "qb_flag": "", "qb_note": "", "dnp": ""}

    def row(t, pl, st, when):
        return {"team": t, "player": pl, "pos": "QB", "status": st, "reason": "Knee", "announced_utc": when, "star": "0", "snap_pct": ""}
    xs = [inj("DEN", "Bo Nix"), inj("BUF", "Josh Allen")]
    assert N._espn_final_fill(wd, xs, [row("DEN", "Sam Ehlinger", "Doubtful", "2026-12-24T21:00"),
                                       row("BUF", "Mitchell Trubisky", "Doubtful", "2026-12-24T21:00"), row("BUF", "Josh Allen", "Doubtful", "2026-12-24T21:05")]) == 2
    d, b = xs
    assert d["qb_flag"] == "" and d["qb_report"] == "Sam Ehlinger Doubtful" and "QB 보고 Sam Ehlinger Doubtful — 예상 선발 Bo Nix 본인이 아님" in d["qb_note"]
    assert b["qb_report"] == "Josh Allen Doubtful" and b["qb_flag"] == "QB 보고 Josh Allen Doubtful" and "본인이 아님" not in b["qb_note"]


def test_board_injury_ref_row(tmp_path):
    """2026-12-30: 보드 팀 상태 표 「부상 참고」 = 다이제스트 줄 그대로 · 이번 주 보고가 들어와 줄이 없어지면 행도 빠진다."""
    import nfl_board as B
    wd, g = str(tmp_path), {"away": "BAL", "home": "CIN"}
    line = ("- 부상 참고 {t}(이번 주 부상 보고 전 · 값만 — ★주전 결장 수·육각형·축·모델에 안 넣음 · 발행 세션 웹 확인 대상): "
            "ESPN 이번 주 표시(구단 지정 아님) Questionable 1: Kyle Hamilton(S · ★스냅 82%) // 16주차 지정(지난 보고 · 이번 주 지정 아님) Out 1: Jaylinn Hawkins(S · ★스냅 75%)\n")

    def put(f, body):
        B._DIG_CACHE[os.path.join(wd, f)] = "## BAL@CIN 목\n- 🏥 x\n" + body + "## WAS@JAX 토\n" + line.format(t="WAS")
    put("a.md", line.format(t="BAL")); put("b.md", "")
    r = B.injury_ref(wd, g, "a.md")
    assert set(r) == {"BAL"} and r["BAL"][0].endswith("Kyle Hamilton(S · ★스냅 82%)") and r["BAL"][1].startswith("16주차 지정(지난 보고")
    so = {"BAL": [], "CIN": []}
    h = B.team_state_html(17, g, "CIN", so, "a.md", {}, ref=r)
    assert h.index(">주전 결장<") < h.index("부상 참고") and "이번 주 부상 보고 전 · 참고 값" in h and "Kyle Hamilton" in h
    assert "0명" in h                                                       # 참고 선수는 결장 수에 안 들어간다
    assert B.injury_ref(wd, g, "b.md") == {} and "부상 참고" not in B.team_state_html(17, g, "CIN", so, "b.md", {}, ref={})

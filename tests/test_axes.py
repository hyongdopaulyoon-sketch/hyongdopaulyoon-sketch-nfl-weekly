# -*- coding: utf-8 -*-
"""axes.py 검사 — NFL 축 8개(2026-12-28 · 사전 등록 c9e2b94). 큰 원자료 없이 계산 조각만 본다."""
import csv, gzip, math, os, sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import axes as AX
import board_match as BM
import team_hex as TH
import top_board as TB


def _v(sa, sh, **kw):
    d = {"NYG": {"scores": dict(zip(AX.AXES, sa)), "full": dict(zip(AX.AXES, sa)), "mat": {"qb": 0.02, "olsh": 0.87}, "miss": [], "lost": []},
         "DET": {"scores": dict(zip(AX.AXES, sh)), "full": dict(zip(AX.AXES, sh)), "mat": {"qb": 0.18, "olsh": 1.0}, "miss": [], "lost": []},
         "p_axis": 0.71, "p_mkt": 0.77, "up": {"NYG": 3, "DET": 5}, "rec": {ax: [60 + i, 40] for i, ax in enumerate(AX.AXES)}}
    d.update(kw)
    return d


SA, SH = (24, 48, 31, 40, 13, 68, 55, 50), (92, 79, 93, 38, 13, 54, 60, 44)


def test_axes_and_materials_are_complete():
    assert len(AX.AXES) == 8 and set(AX.MATS) == set(AX.AXES) == set(AX.PLAIN)
    assert all(k in AX.LAB and k in AX.FMT for ms in AX.MATS.values() for k, _ in ms)
    assert set(AX.HEX.values()) <= set(TH.VERTS)          # 육각형과 같은 값으로 쓰는 축은 육각형 꼭짓점 이름과 맞아야
    assert "턴오버" not in "".join(AX.AXES)


def test_pct_uses_middle_rank_for_ties():
    b = {"k": [1.0, 2.0, 2.0, 3.0]}
    assert AX.pct(b, "k", 2.0) == 50.0 and AX.pct(b, "k", 0.0) == 0.0 and AX.pct(b, "k", 4.0) == 100.0
    assert AX.pct(b, "k", 1.0, high=False) == 87.5
    assert AX.pct({}, "k", 1.0) == 50.0                      # 기준이 없으면 가운데
    full = {"olsh": [0.8, 1.0, 1.0, 1.0]}                    # 동점이 몰린 재료(전원 출전 = 1.0)도 가운데 순위 — 왼쪽 순위면 25 로 깔린다
    assert AX.pct(full, "olsh", 1.0) == 62.5


def test_scores_missing_material_and_two_material_average():
    base = {"qb": [0.0, 0.1, 0.2, 0.3], "sack": [0.04, 0.06, 0.08, 0.10], "olsh": [0.6, 0.8, 1.0, 1.0]}
    sc, raw = AX.scores(base, {"qb": 0.25, "sack": 0.05, "olsh": 1.0})
    assert sc["QB"] == 75 and sc["리시버"] is None and raw is None
    assert sc["QB 보호"] == round(((100 - 25.0) + 75.0) / 2)
    assert AX.scores(base, {"sack": 0.05})[0]["QB 보호"] == 75   # 재료 하나만 있으면 그 하나로


def test_pass_defense_cannot_rise_by_absence():
    base = {"cov": [5.0, 6.0, 7.0, 8.0]}
    sc, raw = AX.scores(base, {"cov": 5.5}, {"cov": 7.5})      # 뛰는 선수만 보면 좋아졌지만(허용 야드 ↓) 전원 가용 값보다 못 오른다
    assert raw == 75 and sc[AX.COV] == 25
    sc, raw = AX.scores(base, {"cov": 7.5}, {"cov": 5.5})
    assert raw is None and sc[AX.COV] == 25


def test_xvec_treats_missing_as_average():
    sh = dict.fromkeys(AX.AXES, 50); sa = dict.fromkeys(AX.AXES, 50)
    sh["QB"], sa["리시버"], sa["러시"] = 75, None, 25
    x = AX.xvec(sh, sa)
    assert x[0] == 1.0 and x[1] == 0.0 and x[2] == 1.0 and len(x) == 8


def test_team_rate_blends_with_last_season():
    cur = {"DET": {1: [20.0, -2.0], 2: [30.0, -4.0], 3: [10.0, 9.0]}}
    prev = {"DET": {1: [400.0, -40.0]}}
    assert AX.team_rate(cur, prev, "DET", 3, 100.0) == pytest.approx((-6.0 + 100 * -0.1) / 150.0)   # 3주차 전 = 1·2주만
    assert AX.team_rate(cur, None, "DET", 3, 100.0) == pytest.approx(-6.0 / 50.0)
    assert AX.team_rate({}, prev, "DET", 1, 100.0) == pytest.approx(-0.1)                         # 올해 기록 전 = 작년 값
    assert AX.team_rate({}, {}, "DET", 3, 100.0) is None


def test_ol_share_counts_snaps_of_available_linemen():
    ol = {"DET": {11: {"Old": 70.0}, 13: {"A": 60.0, "B": 60.0, "Miller": 30.0}, 14: {"A": 60.0, "B": 60.0, "Miller": 39.0, "Cochran": 21.0},
                  15: {"A": 60.0, "B": 60.0, "Cochran": 40.0}, 16: {"A": 99.0}}}
    lost = []
    sh = AX.ol_share(ol, "DET", 16, lambda kind, nm: nm not in ("Miller", "Cochran"), lost)
    assert sh == pytest.approx(1 - 130.0 / 490.0)             # 최근 3경기(13~15주)만 · 16주·11주는 안 센다
    assert lost == [("Miller", 69.0), ("Cochran", 61.0)]      # 둘 다 잡힌다(상위 5명 방식에선 Cochran 이 빠졌다)
    assert AX.ol_share(ol, "DET", 16, lambda kind, nm: True) == 1.0
    assert AX.ol_share(ol, "NYG", 16, lambda kind, nm: True) is None


def test_novig():
    assert AX.novig("-342", "+275") == pytest.approx((342 / 442) / (342 / 442 + 100 / 375))
    assert AX.novig("", "+275") is None and AX.novig(None, None) is None
    assert AX.novig("+100", "-100") == pytest.approx(0.5)


def test_fit_recovers_direction_and_drop_zeroes_axis():
    pytest.importorskip("numpy")
    X, y = [], []
    for i in range(400):
        a = ((i * 37) % 21 - 10) / 5.0; b = ((i * 53) % 17 - 8) / 4.0
        X.append([a, b] + [0.0] * 6); y.append(1.0 if (a + 0.3 * math.sin(i)) > 0 else 0.0)
    w = AX.fit(X, y)
    assert len(w) == 9 and w[1] > 1.0 and abs(w[2]) < w[1] / 3
    assert AX.predict(w, [2.0] + [0.0] * 7) > 0.9 > 0.1 > AX.predict(w, [-2.0] + [0.0] * 7)
    wd = AX.fit(X, y, drop=0)
    assert wd[1] == 0.0 and len(wd) == 9


def test_gap_items_take_the_axis_side_and_skip_ties():
    ev = [{"season": 2024, "p": 0.70, "pm": 0.60, "y": 1.0},      # 축이 홈을 더 높게 → 홈 기준 · 이김
          {"season": 2024, "p": 0.40, "pm": 0.52, "y": 1.0},      # 축이 원정을 더 높게 → 원정 기준 · 짐 · 시장 0.48
          {"season": 2025, "p": 0.55, "pm": 0.52, "y": 0.0},      # 3%p — 문턱 미달
          {"season": 2025, "p": 0.70, "pm": 0.60, "y": None},     # 무승부
          {"season": 2025, "p": 0.70, "pm": None, "y": 1.0}]      # 시장 없음
    its = AX.gap_items(ev, 0.05)
    assert its == [(2024, 1.0, 0.60), (2024, 0.0, pytest.approx(0.48))]
    c = AX.cohort(its)
    assert (c["n"], c["w"], c["l"]) == (2, 1, 1) and c["resid"] == pytest.approx((1 - 1.08) / 2)
    assert c["by"][2024][:2] == [1, 1] and AX.cohort([])["n"] == 0


def test_verdict_thresholds():
    ok = {"resid": 0.04, "p": 0.01, "plus": 6, "minus": 2}
    assert AX.verdict(ok, 8) == "통과"
    assert AX.verdict(dict(ok, plus=5), 8) == "통과 못 함"            # 8시즌 중 6시즌 미달
    assert AX.verdict(dict(ok, resid=0.029), 8) == "통과 못 함"       # +3%p 미달
    assert AX.verdict(dict(ok, p=0.06), 8) == "통과 못 함"            # p 5% 이상
    assert AX.verdict({"resid": -0.05, "p": 0.99, "plus": 1, "minus": 7}, 8).startswith("거꾸로 통과")


def test_axis_items_point_to_the_leading_team():
    d = {"r": {"season": 2026}, "sh": dict.fromkeys(AX.AXES, 50), "sa": dict.fromkeys(AX.AXES, 50), "y": 0.0, "pm": 0.6}
    d["sa"]["QB"], d["sh"]["러시"], d["sh"]["리시버"] = 70, 64, None
    assert AX.axis_items([d], "QB") == [(2026, 1.0, pytest.approx(0.4))]      # 원정이 20점 앞섬 · 원정 승
    assert AX.axis_items([d], "러시") == []                                   # 14점 — 15 미만
    assert AX.axis_items([d], "리시버") == []                                 # 재료 없음


def test_head_text_both_directions():
    assert AX.head_text("NYG", "DET", {"p_axis": 0.71, "p_mkt": 0.77}) == "축 8개만으로 계산하면 DET 71% · 시장 DET 77% · 차 6%p(축은 시장보다 NYG 쪽)"
    assert AX.head_text("NYG", "DET", {"p_axis": 0.45, "p_mkt": 0.52}) == "축 8개만으로 계산하면 NYG 55% · 시장 DET 52% · 차 7%p(축은 시장보다 NYG 쪽)"
    assert AX.head_text("NYG", "DET", {"p_axis": 0.80, "p_mkt": 0.77}).endswith("차 3%p(축은 시장보다 DET 쪽)")
    assert AX.head_text("NYG", "DET", {"p_axis": 0.77, "p_mkt": 0.77}).endswith("차 없음")
    assert AX.head_text("NYG", "DET", {"p_axis": 0.6, "p_mkt": None}).endswith("시장 값 없음")


def test_side_text_counts_axes_for_and_against_the_market_winner():
    v = _v(SA, SH)                                             # 시장 승자 DET(77%) — DET 가 앞선 축 4 · NYG 가 앞선 축 3 · 같음 1
    assert AX.side_text("NYG", "DET", v) == "시장 승자 DET 쪽 축 4개 · 반대 축 3개(QB 보호 NYG +2 · 패스 수비 NYG +14 · 스페셜팀 NYG +6) · 같음 1개"
    assert AX.side_text("NYG", "DET", dict(v, p_mkt=0.3)).startswith("시장 승자 NYG 쪽 축 3개 · 반대 축 4개(QB DET +68")
    assert AX.side_text("NYG", "DET", dict(v, p_mkt=None)) == "높은 축 수 NYG 3개 / DET 4개"
    one = _v((60,) * 8, (40,) * 8, p_mkt=0.4)
    assert AX.side_text("NYG", "DET", one) == "시장 승자 NYG 쪽 축 8개 · 반대 축 0개"


def test_digest_block(monkeypatch):
    v = _v(SA, SH)
    v["DET"]["full"]["QB 보호"] = 52; v["DET"]["lost"] = [["Blake Miller", 69], ["Cochran", 61]]; v["NYG"]["miss"] = ["QB 압박"]
    monkeypatch.setitem(AX._LIVE, 99, {"NYG@DET": v})
    monkeypatch.setitem(AX._MODEL, "m", {"hist": {"eval": [2019, 2026], "n": 1900, "c1_seasons": 8, "verdict": "통과 못 함",
                                                  "c1": {"n": 500, "w": 240, "l": 260, "resid": -0.012, "plus": 3},
                                                  "axes": {"QB": {"rate": 0.649, "exp": 0.647}}}})
    L = AX.digest_lines("NYG", "DET", 99)
    assert L[0].startswith("- 🧭 **축 비교(") and "축 8개만으로 계산하면 DET 71% · 시장 DET 77%" in L[0] and "시장 승자 DET 쪽 축 4개 · 반대 축 3개(" in L[0]
    assert L[1] == "" and L[2] == "| 축 | 뜻 | NYG | DET | 어느 쪽 | 올 시즌 이 축이 가리킨 팀 | 역사 2019~2026 승률(시장 기대) |" and L[3].startswith("|---")
    rows = [l for l in L if l.startswith("| ") and "---" not in l]
    assert len(rows) == 9 and L[4:12] == rows[1:] and L[12] == ""       # 표 8줄이 붙어 있고 앞뒤가 빈 줄(📊 스탯 비교와 같은 모양)
    assert "| QB | 쿼터백이 던질 때마다 보탠 점수 가치 | 24 | 92 | DET +68 | 60승 40패 | 64.9%(64.7%) |" in L
    assert any("| 13(자료 없음 → 50) | 13 | 같음 |" in l for l in rows) and rows[2].endswith("| — |")       # 역사 값이 없는 축은 —
    assert [l[:6] for l in L[13:16]] == ["  ↳ 실제", "  ↳ 결장", "  ↳ 읽는"] and L[16] == "" and len(L) == 17
    tail = "\n".join(L)
    assert "DET QB 보호 −14(전원 가용이면 52)" in tail and "DET Blake Miller(69스냅), Cochran(61스냅)" in tail
    assert "사전 등록 판정 「통과 못 함」" in tail and "시장 기대보다 -1.2%p" in tail


def test_digest_without_model(monkeypatch):
    monkeypatch.setitem(AX._MODEL, "m", {})
    monkeypatch.delitem(AX._LIVE, 98, raising=False)
    assert AX.week_axes(98) == {}
    assert AX.digest_lines("NYG", "DET", 98) == ["- 🧭 축 비교: 계산 불가(모델 파일 없음)"]


def test_board_fragment_is_drawn_as_bars():
    frag = AX.board_html("NYG", "DET", "DET", _v(SA, SH))
    assert frag.count("<tr><td><b>") == 8 and "background" not in frag
    assert "축 8개만으로 계산하면 DET 71% · 시장 DET 77%" in frag and "시장 승자 DET 쪽 축 4개 · 반대 축 3개(" in frag and "같음 1개" in frag
    assert "올 시즌 이 축이 가리킨 팀 60승 40패" in frag and "DET +68" in frag
    page = TB.block("NYG", "DET", "DET", None, [], "", None, axis=frag)
    out = BM._AXT.sub(BM._axis, page)
    assert out.count('class="bfr"') == 8 and "<table>" not in out      # board_match 가 여덟 줄 모두 막대로 바꾼다
    assert AX.board_html("NYG", "DET", "DET", None) == "" and AX.board_html("NYG", "DET", "DET", {"NYG": {"scores": {"QB": 1}}, "DET": {"scores": {}}}) == ""


def test_board_falls_back_to_hexagon_when_no_axes():
    hexv = {"NYG": {"scores": dict(zip(TH.VERTS, (24, 48, 31, 13, 13, 68)))}, "DET": {"scores": dict(zip(TH.VERTS, (92, 79, 93, 38, 13, 54)))}}
    page = TB.block("NYG", "DET", "DET", hexv, [], "", None, axis=AX.board_html("NYG", "DET", "DET", None) or None)
    assert page.count("<tr><td><b>") == 6                    # axes.json 이 없는 주는 종전 여섯 항목


def test_extra_tables_from_play_by_play(tmp_path, monkeypatch):
    hdr = ["season_type", "week", "posteam", "defteam", "play_type", "qb_scramble", "qb_kneel", "two_point_attempt", "special", "epa"]
    rows = [["REG", "1", "NYG", "DET", "run", "0", "0", "0", "0", "0.5"],      # DET 가 내준 러시
            ["REG", "1", "NYG", "DET", "run", "1", "0", "0", "0", "2.0"],      # 스크램블 — 제외
            ["REG", "1", "NYG", "DET", "run", "0", "1", "0", "0", "-1.0"],     # 닐다운 — 제외
            ["REG", "1", "NYG", "DET", "run", "0", "0", "1", "0", "1.0"],      # 2점 시도 — 제외
            ["REG", "2", "DET", "NYG", "field_goal", "0", "0", "0", "1", "0.8"],   # DET 스페셜팀 +0.8 · NYG −0.8
            ["REG", "2", "DET", "NYG", "punt", "0", "0", "0", "1", "NA"],      # 값 없음 — 제외
            ["POST", "20", "NYG", "DET", "run", "0", "0", "0", "0", "9.0"]]    # 플레이오프 — 제외
    p = tmp_path / "play_by_play_1999.csv.gz"
    with gzip.open(p, "wt", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(hdr); w.writerows(rows)
    monkeypatch.setattr(AX.N, "CACHE", str(tmp_path))
    monkeypatch.setattr(TH, "_p", lambda name, season: str(p) if name == "play_by_play" else "")
    t = AX.extra_tables(1999)
    assert t["rund"] == {"DET": {1: [1.0, 0.5]}}
    assert t["st"] == {"DET": {2: [1.0, 0.8]}, "NYG": {2: [1.0, -0.8]}}
    assert AX.extra_tables(1999) == t                          # 두 번째는 캐시에서 — 같은 값(주 번호는 정수로)


def test_walk_forward_trains_only_on_earlier_seasons():
    pytest.importorskip("numpy")
    mk = lambda s, x0, y: {"r": {"season": s}, "x": [x0] + [0.0] * 7, "y": y, "pm": 0.5, "sh": {}, "sa": {}}
    by = {2018: [mk(2018, 1.0, 1.0), mk(2018, -1.0, 0.0)] * 20, 2019: [mk(2019, 1.0, 0.0), mk(2019, -1.0, 1.0)] * 20, 2020: [mk(2020, 1.0, 1.0)]}
    ev = AX.walk_forward(by)
    assert {d["season"] for d in ev} == {2019, 2020} and len(ev) == 41
    assert all(d["p"] > 0.5 for d in ev if d["season"] == 2019 and d["x"][0] > 0)      # 2019 예측은 2018 만 보고 한다(2019 결과가 반대여도)
    assert 0.4 < [d for d in ev if d["season"] == 2020][0]["p"] < 0.6                  # 2020 은 2018+2019(서로 반대) → 거의 반반


def test_old_team_codes_are_merged_into_current_ones():
    from collections import defaultdict
    S = {k: defaultdict(dict) for k in ("rec", "run", "off", "def", "ol")}
    S.update({k: defaultdict(set) for k in ("use", "dplay", "olplay", "snap_off", "snap_def", "snap_offk")})
    S["rec"]["LV"][1] = {"D.Carr": [1.0, 0.1]}; S["def"]["OAK"][1] = {"M.Crosby": [3.0, 0.0, 0.0, 1.0]}; S["ol"]["OAK"][1] = {"Kolton Miller": 60.0}
    S["use"][("2019_01_DEN_OAK", "LV")] = {"D.Carr"}; S["snap_off"][("2019_01_DEN_OAK", "OAK")] = {"Derek Carr"}; S["snap_def"][("2019_01_DEN_OAK", "DEN")] = {"von miller"}
    AX.canon_tables(S)
    assert "OAK" not in S["def"] and "OAK" not in S["ol"] and S["def"]["LV"][1] and S["ol"]["LV"][1] and S["rec"]["LV"][1]
    assert S["snap_off"][("2019_01_DEN_OAK", "LV")] == {"Derek Carr"} and ("2019_01_DEN_OAK", "OAK") not in S["snap_off"]
    assert S["snap_def"][("2019_01_DEN_OAK", "DEN")] == {"von miller"}          # 다른 팀은 그대로
    assert AX.canon("OAK") == "LV" and AX.canon("DET") == "DET"


def test_offensive_line_availability_comes_from_the_injury_report(tmp_path, monkeypatch):
    from collections import defaultdict
    p = tmp_path / "injuries_1999.csv"
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(["game_type", "team", "week", "full_name", "report_status"])
        w.writerows([["REG", "OAK", "3", "Kolton Miller", "Out"], ["REG", "OAK", "3", "Rodney Hudson", "Questionable"],
                     ["REG", "DET", "3", "Taylor Decker", "Doubtful"], ["POST", "DET", "19", "Frank Ragnow", "Out"], ["REG", "DET", "4", "", "Out"]])
    monkeypatch.setattr(TH, "_p", lambda name, season: str(p) if name == "injuries" else "")
    out = AX.inj_out(1999)
    assert dict(out) == {("LV", 3): ["Kolton Miller"], ("DET", 3): ["Taylor Decker"]}       # Out·Doubtful 만 · 정규시즌만 · 옛 약칭은 지금 약칭으로
    monkeypatch.setattr(TH, "_p", lambda name, season: "")
    assert AX.inj_out(1999) is None
    S = {k: defaultdict(set) for k in ("use", "dplay", "olplay", "snap_off", "snap_def", "snap_offk")}
    S["olplay"][("g", "DET")] = {"Backup Guard"}                   # 그 경기에 스냅이 있던 라인맨(크게 이긴 경기의 후보 출전)
    plays = AX.hist_plays(S, "g", "DET", ["Taylor Decker"])
    assert plays("ol", "Taylor Decker") is False and plays("ol", "Penei Sewell") is True and plays("ol", "Backup Guard") is True      # 부상 보고만 본다(스냅 기록 아님)
    old = AX.hist_plays(S, "g", "DET", None)                       # 부상 파일이 없을 때만 스냅 기록
    assert old("ol", "Backup Guard") is True and old("ol", "Penei Sewell") is False


def test_finished_games_are_not_rebuilt(tmp_path, monkeypatch):
    import io, json
    monkeypatch.setattr(AX.N, "CACHE", str(tmp_path))
    games = [{"game_id": "g1"}, {"game_id": "g2"}, {"game_id": "g3"}]
    monkeypatch.setattr(AX, "_games", lambda season: games)
    cp = AX._rows_path(1999)
    json.dump({"sig": [AX.VER, 1, 2], "rows": [{"gid": "g2"}, {"gid": "g1"}]}, io.open(cp, "w", encoding="utf-8"))      # 옛 모양 캐시(sig)도 읽는다
    boom = lambda *a, **k: (_ for _ in ()).throw(AssertionError("원자료를 다시 읽으면 안 된다"))
    monkeypatch.setattr(TH, "season_tables", boom)
    monkeypatch.setattr(AX, "_snap_games", lambda season: set())      # g3 은 스냅 기록이 아직 없다 → 기다린다
    assert [r["gid"] for r in AX.season_rows(1999)] == ["g1", "g2"]   # 일정 순서 · 다시 만들지 않음
    assert [r["gid"] for r in AX.season_rows(1999, build=False)] == ["g1", "g2"]
    json.dump({"ver": AX.VER - 1, "rows": [{"gid": "g1"}]}, io.open(cp, "w", encoding="utf-8"))
    assert AX.season_rows(1999, build=False) is None                  # 판이 다른 캐시는 쓰지 않는다
    monkeypatch.setattr(AX, "_snap_games", lambda season: {"g3"})
    with pytest.raises(AssertionError):
        AX.season_rows(1999)                                          # 새 경기에 스냅 기록이 올라오면 그때 원자료를 읽는다


def test_snap_games_need_both_teams(tmp_path, monkeypatch):
    p = tmp_path / "snap_counts_1999.csv"
    with open(p, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(["game_id", "game_type", "team", "offense_snaps"])
        w.writerows([["g1", "REG", "NYG", "60"], ["g1", "REG", "DET", "55"], ["g2", "REG", "NYG", "60"], ["g2", "REG", "DAL", "0"], ["g3", "POST", "NYG", "60"], ["g3", "POST", "DET", "60"]])
    monkeypatch.setattr(TH, "_p", lambda name, season: str(p) if name == "snap_counts" else "")
    assert AX._snap_games(1999) == {"g1"}


def test_started_games_keep_their_pre_kickoff_values(tmp_path, monkeypatch):
    import io, json
    wd = tmp_path / "w"; wd.mkdir()
    with open(wd / "games.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(["away", "home", "kickoff_utc", "ml_home", "ml_away"])
        w.writerow(["NYG", "DET", "2000-01-01T18:00Z", "-300", "250"])       # 이미 시작한 경기
    json.dump({"NYG@DET": {"p_axis": 0.123, "frozen": True}}, io.open(wd / "axes.json", "w", encoding="utf-8"))
    monkeypatch.setattr(AX.N, "week_dir", lambda week: str(wd))
    monkeypatch.setattr(AX.N, "CACHE", str(tmp_path))
    monkeypatch.setattr(TH, "week_values", lambda week: {})
    monkeypatch.setattr(TH, "_p", lambda name, season: "")
    monkeypatch.setitem(AX._MODEL, "m", {"base": {"qb": [0.0, 0.1]}, "w": [0.2] + [0.1] * 8})
    monkeypatch.delitem(AX._LIVE, 97, raising=False)
    out = AX.week_axes(97, record=False)
    assert out == {"NYG@DET": {"p_axis": 0.123, "frozen": True}}                # 다시 계산하지 않는다
    monkeypatch.delitem(AX._LIVE, 97, raising=False)
    assert AX._started({"kickoff_utc": "2999-01-01T18:00Z"}) is False and AX._started({}) is False and AX._started({"kickoff_utc": "2000-01-01T18:00Z"}) is True


def test_board_axis_is_off_before_the_first_week(monkeypatch):
    monkeypatch.setattr(AX.N, "SEASON", 2026)
    assert AX.active(16) is False and AX.active(17) is True and AX.active(19) is True
    monkeypatch.setattr(AX, "load_week", lambda week: {"NYG@DET": _v(SA, SH)})
    assert AX.board_axis(16, "NYG", "DET", "DET") is None
    assert AX.board_axis(17, "NYG", "DET", "DET").count("<tr><td><b>") == 8
    assert AX.board_axis(17, "NYG", "DAL", "DAL") is None                       # 그 경기 값이 없으면 종전 표
    monkeypatch.setattr(AX.N, "SEASON", 2027)
    assert AX.active(1) is True


def _gen_pub_defs(*names):
    """gen_pub.py 는 인자를 받아 바로 도는 스크립트라 import 하지 못한다 — 최상위 함수 글만 떼어 실행한다. 함수가 없으면(발행 세션이 이름을 바꿈) 건너뛴다."""
    import io, re
    src = io.open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts", "gen_pub.py"), encoding="utf-8").read()
    ns = {"re": re}
    for nm in names:
        m = re.search(rf"(?ms)^def {nm}\(.*?(?=^\S)", src)
        if not m:
            pytest.skip(f"gen_pub.py 에 {nm} 가 없다")
        exec(m.group(0), ns)
    return ns


def test_publication_reads_the_digest_block(monkeypatch):
    """발행문 「- 축 비교」(gen_pub.axis_text · 발행 세션 파일)가 다이제스트 🧭 블록(axes.digest_lines)을 그대로 읽는가 — 두 파일의 약속."""
    ns = _gen_pub_defs("clean", "axis_text", "axis_note")
    v = _v(SA, SH)
    v["DET"]["full"]["QB 보호"] = 52; v["DET"]["lost"] = [["Blake Miller", 69]]
    monkeypatch.setitem(AX._LIVE, 96, {"NYG@DET": v})
    monkeypatch.setitem(AX._MODEL, "m", {"hist": {"eval": [2019, 2026], "n": 1900, "c1_seasons": 8, "verdict": "통과 못 함",
                                                  "c1": {"n": 500, "w": 240, "l": 260, "resid": -0.012, "plus": 3}}})
    sec = ["## NYG@DET  Mon", "- 📒 팀별 기록: 값"] + AX.digest_lines("NYG", "DET", 96) + ["- 📊 **스탯 비교(말로)**:", "", "| 항목 | NYG | DET | 뜻 |", "|---|---|---|---|", "| 득점 | 1 | 2 | 뜻 |"]
    out = ns["axis_text"](sec)
    assert out.startswith("- 축 비교(값만): 축 8개만으로 계산하면 DET 71% · 시장 DET 77% · 차 6%p(축은 시장보다 NYG 쪽) · 시장 승자 DET 쪽 축 4개 · 반대 축 3개(")
    assert "결장으로 깎인 축: DET QB 보호 −14(전원 가용이면 52)." in out and "Blake Miller" not in out
    rows = [l for l in out.split("\n") if l.startswith("|")]
    assert rows[0] == "| 축 | NYG | DET | 어느 쪽 |" and len(rows) == 10 and rows[2] == "| QB | 24 | 92 | DET +68 |" and "| 득점 |" not in out
    assert ns["axis_note"](sec) == " · 과거 검정: 축과 시장이 5%p 넘게 어긋난 500경기에서 축 쪽 팀 240승 260패, 시장 기대보다 -1.2%p — 통과 못 함"
    v["DET"]["full"]["QB 보호"] = 38                                   # 깎인 축이 없으면 그 문장이 없다
    monkeypatch.setitem(AX._LIVE, 96, {"NYG@DET": v})
    assert "결장으로 깎인 축" not in ns["axis_text"](["## NYG@DET  Mon"] + AX.digest_lines("NYG", "DET", 96) + ["- 📊 **스탯 비교**:"])
    assert ns["axis_text"](["## NYG@DET  Mon", "- 🧭 축 비교: 계산 실패(KeyError)", "- 📊 **스탯 비교**:"]) == "- 축 비교: 없음(다이제스트에서 계산되지 않음).\n"
    assert ns["axis_text"](["## NYG@DET  Mon", "- 🧭 축 비교: 계산 불가(모델 파일 없음)"]).startswith("- 축 비교: 없음")
    assert ns["axis_text"](["## NYG@DET  Mon", "- 📊 **스탯 비교**:"]) == "" and ns["axis_note"](["- 📊"]) == ""      # 블록이 없는 옛 판


def test_axis_record_is_shown_with_the_market_expectation(monkeypatch):
    assert AX.rec_text([100, 52, 99.1, 152]) == "100승 52패(시장 기대 99.1승, +0.9)"
    assert AX.rec_text([64, 63, 67.5, 127]) == "64승 63패(시장 기대 67.5승, -3.5)"
    assert AX.rec_text([10, 5, 8.0, 12]) == "10승 5패(시장 값 있는 12경기 기대 8.0승)"       # 시장 값이 빠진 경기가 있으면 차를 적지 않는다
    assert AX.rec_text([60, 40]) == "60승 40패" and AX.rec_text(None) == "—" and AX.rec_text([3, 1, 0.0, 0]) == "3승 1패"
    v = _v(SA, SH, rec={ax: [100, 52, 99.1, 152] for ax in AX.AXES})
    monkeypatch.setitem(AX._LIVE, 95, {"NYG@DET": v})
    monkeypatch.setitem(AX._MODEL, "m", {})
    L = AX.digest_lines("NYG", "DET", 95)
    assert "| QB | 쿼터백이 던질 때마다 보탠 점수 가치 | 24 | 92 | DET +68 | 100승 52패(시장 기대 99.1승, +0.9) | — |" in L
    assert "시장 기대」 = 그 경기들의 마감 시장 확률을 더한 승수" in "\n".join(L)
    frag = AX.board_html("NYG", "DET", "DET", v)
    assert "올 시즌 이 축이 가리킨 팀 100승 52패(시장 기대 99.1승, +0.9)" in frag and "시장이 본 승수" in AX.LEGEND
    d = {"r": {"season": 2026}, "sa": {"QB": 30}, "sh": {"QB": 70}, "y": 1.0, "pm": 0.7}
    monkeypatch.setitem(AX._MODEL, "m", {"base": {"qb": [0.0]}})
    monkeypatch.setattr(AX, "season_rows", lambda season, build=True: [1])
    monkeypatch.setattr(AX, "score_rows", lambda rows, base: [d, dict(d, y=0.0, pm=None)])
    assert AX.season_record(2026)["QB"] == [1, 1, 0.7, 1]             # 승 · 패 · 시장 기대 승수 · 시장 값 있는 경기 수


def test_board_pros_and_cons_under_the_bars(monkeypatch):
    """2026-12-30 Paul 「보드에 축나오는곳에 반대 찬성의견에 들어가도록 했음좋겠음」 → 「NFL도 못했던작업 밤사이에하자」 — 픽 쪽 축·상대 결장은 찬성, 상대 쪽 축·픽 팀 결장은 반대."""
    v = _v(SA, SH)
    v["NYG"]["full"] = dict(v["NYG"]["scores"], **{"QB 보호": v["NYG"]["scores"]["QB 보호"] + 30})
    v["NYG"].update(out=[["Andrew Thomas", "OT"]], bkqb="Jameis Winston"); v["DET"].update(out=[], bkqb="")
    frag = AX.board_html("NYG", "DET", "DET", v)
    fr, ag = frag.split('<div class="pcb for">')[1].split('<div class="pcb">')
    assert "찬성<small>DET 쪽</small>" in fr and "NYG 결장으로 깎인 축" in fr and "QB\u00a0보호" in fr and "Jameis Winston" in fr and "NYG 주전 결장 1명" in fr and "Andrew Thomas(OT)" in fr
    assert "반대<small>NYG 쪽</small>" in ag and "앞선 축" in ag and "DET 결장" not in ag and "DET 주전 결장" not in ag
    out = BM._AXT.sub(BM._axis, TB.block("NYG", "DET", "DET", None, [], "", None, axis=frag))
    assert out.count('class="bfr"') == 8 and out.count('class="pcs"') == 1          # 막대로 바뀐 뒤에도 두 칸이 남는다
    assert 'class="pcs"' not in AX.board_html("NYG", "DET", "", v)                    # 이길 팀이 없으면 두 칸 없음
    old = {k: (dict(x, **{}) if not isinstance(x, dict) else {a: b for a, b in x.items() if a not in ("out", "bkqb")}) if k in ("NYG", "DET") else x for k, x in v.items()}
    assert "주전 결장" not in AX.board_html("NYG", "DET", "DET", old)                 # 전에 만든 axes.json(결장 이름 없음)도 그려진다


def test_star_out_reads_only_starters():
    x = {"out": "Rashod Bateman(WR · ★스냅 61% · EXE) · Devontez Walker(WR · ★스냅 60% · IR) · Mike Green(LB · 스냅 53% · IR)", "doubtful": "Nate Wiggins(CB · ★스냅 65%)", "questionable": "A B(QB · ★스냅 99%)"}
    assert AX.star_out(x) == [["Rashod Bateman", "WR"], ["Devontez Walker", "WR"], ["Nate Wiggins", "CB"]] and AX.star_out({}) == []

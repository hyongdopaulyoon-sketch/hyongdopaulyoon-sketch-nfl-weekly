# -*- coding: utf-8 -*-
"""top_board.py 검사 — 펼침 맨 위 「축 비교 · 선수 프롭」(2026-12-28)."""
import os, re, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import props_board as PB
import team_hex as TH
import top_board as TB

HEX = {"NYG": {"scores": dict(zip(TH.VERTS, (24, 48, 31, 13, 13, 68)))}, "DET": {"scores": dict(zip(TH.VERTS, (92, 79, 93, 38, 13, 54)))}}
LS = ["- 🧱 바닥선 선수 프롭(픽 팀 DET · 값만)",
      "↳ 확실: Jared Goff(QB) 패스 성공 12 이상(최근 12경기 12/12 · 최저 17 · 평균 21 · Kalshi 최저 라인 18 이상 예 80~82센트(우리 바닥선보다 높은 라인)) | "
      "Jahmyr Gibbs(RB) 러시 시도 11 이상(최근 12경기 12/12 · 최저 15 · 평균 19)",
      "↳ 시장 라인(값만): Jared Goff 패스 성공 — Polymarket US 20 이상 예 64~65센트(7/12) · 22 이상 예 52~53센트(5/12) / Kalshi 18 이상 예 80~82센트(11/12)"]
strip = lambda h: re.sub(r"<[^>]+>", "|", h)


def test_plain_covers_all_axes():
    assert set(TB.PLAIN) == set(TH.VERTS)


def test_axis_side_and_counts():
    h = TB.axis_html("NYG", "DET", "DET", HEX)
    assert "NYG 1개 · DET 4개 · 같음 1개" in h
    assert "DET +68" in h and "NYG +14" in h and h.count("같음</td>") == 1
    assert h.count('class=better') == 5          # 같은 값은 강조하지 않는다
    assert "background" not in h


def test_axis_missing_value_is_not_made_up():
    assert TB.axis_html("NYG", "DET", "DET", None) == ""
    bad = {"NYG": HEX["NYG"], "DET": {"scores": {"QB": 92}}}
    assert TB.axis_html("NYG", "DET", "DET", bad) == ""


def test_nearest_market_line():
    d = PB.parse(LS)
    goff, gibbs = d["tiers"][0][1]
    assert TB.nearest(goff, d["market"]) == ("18", "80~82센트", "11/12", "Kalshi")
    assert TB.nearest(gibbs, d["market"]) is None                       # 시장 줄이 없으면 「—」
    assert TB.nearest(goff, None) == ("18", "80~82센트", "", "Kalshi")   # 시장 줄이 없던 판 = 바닥선 줄 꼬리의 Kalshi
    mk = {"rows": [{"who": "Jared Goff", "lab": "패스 성공", "pm": ["13 이상 예 호가 없음(12/12)", "20 이상 예 64~65센트(7/12)"], "kal": ["20 이상 예 60~61센트(7/12)"]}]}
    assert TB.nearest(goff, mk) == ("20", "64~65센트", "7/12", "Polymarket US")   # 호가 없음은 건너뛰고, 같은 거리면 Polymarket US


def test_props_rows_and_result():
    h = TB.props_html(LS, "DIGEST-1227-2135.md", "DET", {("Jared Goff", "pass_cmp"): ("12", "23", "1")})
    t = strip(h)
    assert "Jared Goff" in t and "실제 23" in t and "결과 1/1 넘김" in t and "DIGEST-1227-2135 기준" in t
    assert "결과" not in strip(TB.props_html(LS, "DIGEST.md", "DET"))    # 채점 전에는 결과 칸이 없다


def test_props_note_and_empty():
    assert TB.props_html([], "") == ""
    h = TB.props_html(["- 🧱 바닥선 선수 프롭: 해당 없음(픽 팀 SEA — 조건을 채운 줄 없음)"], "DIGEST.md", "SEA")
    assert "해당 없음(픽 팀 SEA" in h and "<table" not in h


def test_block_layout_and_axis_slot():
    h = TB.block("NYG", "DET", "DET", HEX, LS, "DIGEST.md")
    assert h.startswith('<div class="axp">') and h.index("축 비교") < h.index("선수 프롭")
    assert "<details" not in h                                           # 접지 않는다
    assert TB.block("NYG", "DET", "DET", HEX, LS, "DIGEST.md", axis="<i>새 축</i>").count("<i>새 축</i>") == 1
    assert TB.block("NYG", "DET", "DET", None, [], "") == ""
    assert 'class="axp one"' in TB.block("NYG", "DET", "DET", HEX, [], "")
    assert h.count("<div") == h.count("</div>")


def test_market_first_table():
    """12/30 — 17주차~ 오른쪽 표 = 폴리마켓에 실제로 있는 가장 낮은 줄 먼저 · 우리 바닥선은 참고."""
    h = TB.market_html(LS, "DIGEST-1229-0707.md", "DET")
    t = strip(h)
    assert h.index("폴리마켓 줄") < h.index("우리 바닥선(참고)") and "20 이상" in t and "사는 값 65센트" in t and "7/12" in t and "평균 21" in t
    assert "22 이상" not in t and "18 이상" not in t                       # 가장 낮은 폴리마켓 줄 하나만 · Kalshi 는 접힘 칸에
    assert "사자 호가" not in t                                            # 1센트 차이는 적지 않는다
    assert t.count("폴리마켓에 아직 없음") == 1 and "결과" not in t          # Gibbs = 줄 없음 · 채점 전
    assert "추천 아님 — 16주차에 같은 방식으로 고른 48줄은 71% 맞았고 본전은 84%" in t
    assert "background" not in h and h.count("<div") == h.count("</div>")
    wide = [LS[0], LS[1], LS[2].replace("64~65센트", "53~72센트")]
    assert "사자 호가는 53센트" in strip(TB.market_html(wide, "DIGEST.md", "DET"))


def test_market_first_result_is_against_polymarket_line():
    res = {("Jared Goff", "pass_cmp"): ("12", "19", "1"), ("Jahmyr Gibbs", "rush_att"): ("11", "25", "1")}
    t = strip(TB.market_html(LS, "DIGEST.md", "DET", res))
    assert "실제 19" in t and "못 넘김" in t                                # 바닥선 12 는 넘겼지만 폴리마켓 20 은 못 넘김
    assert "결과 0/1 넘김(폴리마켓 줄 기준)" in t and "우리 바닥선 넘김" in t   # 폴리마켓 줄이 없던 선수는 셈에 안 넣는다
    assert "실제" not in strip(TB.market_html(LS, "DIGEST.md", "DET", {("Jared Goff", "pass_cmp"): ("13", "19", "1")}))
    assert "무효(출전 안 함)" in strip(TB.market_html(LS, "DIGEST.md", "DET", {("Jared Goff", "pass_cmp"): ("12", "", "무효")}))


def test_market_first_falls_back_and_week_switch():
    note = ["- 🧱 바닥선 선수 프롭: 해당 없음(픽 팀 SEA — 조건을 채운 줄 없음)"]
    assert TB.market_html(note, "DIGEST.md", "SEA") == TB.props_html(note, "DIGEST.md", "SEA")
    odd = [LS[0], LS[1] + " | 모양이 다른 줄", LS[2]]
    assert TB.market_html(odd, "DIGEST.md", "DET") == TB.props_html(odd, "DIGEST.md", "DET")   # 못 읽는 줄은 빠뜨리지 않는다
    assert TB.market_html([], "") == ""
    assert "obt pmt" not in TB.block("NYG", "DET", "DET", HEX, LS, "DIGEST.md")
    assert "obt pmt" in TB.block("NYG", "DET", "DET", HEX, LS, "DIGEST.md", pm=True)


def test_left_out_players_line():
    """12/30 — 복귀 첫 두 경기라 뺀 선수의 이름·이유 한 줄(표 바로 아래 · 「해당 없음」 인 경기에도)."""
    import props_floor as PF
    out = (f" · 뺀 선수(팀 경기 {PF.BACK_MISS}번 이상 빠졌다가 돌아온 첫 {PF.BACK_GAMES}경기 — 같은 식이 92.8%로 싣는 기준 95%에 못 미침) "
           "Quinshon Judkins(RB · 2경기 빠짐 · 돌아온 뒤 2번째 경기)")
    want = "Quinshon Judkins(2경기 빠짐 · 돌아온 뒤 2번째 경기)"
    h = TB.market_html([PF.HEAD + out + " · 픽 팀 DET:"] + LS[1:], "DIGEST.md", "DET")
    assert h.count(want) == 1 and h.index("</table>") < h.index(want) < h.index("추천 아님")
    n = TB.market_html([f"- 🧱 바닥선 선수 프롭: 해당 없음(픽 팀 CLE — 조건을 채운 줄 없음{out})"], "DIGEST.md", "CLE")
    assert n.count("Judkins") == 1 and want in n and '<p class="axs">해당 없음(픽 팀 CLE — 조건을 채운 줄 없음)</p>' in n
    assert "뺀 선수" not in TB.market_html(LS, "DIGEST.md", "DET")

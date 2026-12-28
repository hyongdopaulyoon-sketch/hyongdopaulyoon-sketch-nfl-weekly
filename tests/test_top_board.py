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

# -*- coding: utf-8 -*-
"""2026-12-24 보드 3D 화(board3d · recent_chart d3) — 16주차부터만 · 값·글자 그대로 · 기본(d3 없음)은 예전 모양 그대로."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import board3d as B3
import recent_chart as RC
import team_hex as TH


def test_on_week():
    assert not B3.on(15) and B3.on(16) and B3.on("17") and not B3.on(None)


def test_gauge_values_and_colors():
    h = B3.gauge("HOU", "PHI", [("시장", 0.74), ("발행", None), ("우리 모델", 0.63)], "HOU")
    assert "HOU 74%" in h and "26% PHI" in h and "HOU 63%" in h and "37% PHI" in h and "발행" not in h.split("g3cap")[0]
    assert 'width:74.0%;background-color:var(--hx1)' in h and 'width:26.0%;background-color:var(--hx2)' in h   # 파랑 = 예측 승자 팀
    h2 = B3.gauge("HOU", "PHI", [("시장", 0.30)], "PHI")
    assert 'width:30.0%;background-color:var(--hx2)' in h2 and 'width:70.0%;background-color:var(--hx1)' in h2
    assert B3.gauge("A", "B", [("시장", None)], "A") == ""


def test_hex3d_keeps_values():
    sc = {n: 50 for n in TH.VERTS}
    svg = TH.svg(("HOU", "--hx1", sc), ("PHI", "--hx2", dict(sc)))
    h = B3.hex3d('<div class="hexw"><div class="hexc"><div class="hexl"></div>' + svg + '</div><div class="hexd"></div></div>')
    assert 'class="hexg h3"' in h and h.count('class="hsx"') == 12 and h.count('class="hsr"') == 2 and 'class="hfl"' in h
    assert 'class="hexc tilt"' in h and h.count("<text") == svg.count("<text")
    assert h.index('class="hfl"') < h.index('class="hgr')   # 바닥판이 맨 아래
    assert B3.hex3d("") == ""


def test_recent_chart_d3_only_when_asked():
    rows = [{"week": 5, "opp": "TEN", "home": False, "pf": 30, "pa": 7, "margin": 23, "spread": -3, "cover": "W"},
            {"week": 6, "opp": "JAX", "home": False, "pf": 10, "pa": 16, "margin": -6, "spread": 2.5, "cover": "L"}]
    flat = RC.team_svg("HOU", rows, 23)
    d3 = RC.team_svg("HOU", rows, 23, d3=True)
    assert "rcsh" not in flat and 'class="rcs"' in flat
    assert 'class="rcs d3"' in d3 and d3.count('class="rcsh"') == 2 and 'class="rcw-t"' in d3 and 'class="rcl-s"' in d3 and 'class="rcfl"' in d3
    assert ">+23<" in d3 and ">-6<" in d3   # 숫자 그대로


def test_hub_bar():
    h = B3.hub_bar(9, 6)
    assert 'class="w" style="width:60.0%"' in h and 'class="l" style="width:40.0%"' in h and "맞힌 비율 60%(9-6)" in h
    assert B3.hub_bar(0, 0) == "" and B3.hub_bar(None, None) == ""
    assert 'class="l"' not in B3.hub_bar(3, 0)

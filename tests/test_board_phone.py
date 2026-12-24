# -*- coding: utf-8 -*-
"""2026-12-24 보드 핸드폰 배치(board_phone) — 16주차부터 · 폭 640px 이하에서만 · 카드 칸 이름이 주차 표 머리와 같은 순서인지."""
import html, os, re, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import board_phone as BP
import pytest


def test_on_week():
    assert not BP.on(15) and BP.on(16) and BP.on("17") and not BP.on(None)


@pytest.mark.parametrize("css", [BP.CSS, BP.HUB_CSS])
def test_only_narrow_screens(css):
    body = re.sub(r"/\*.*?\*/", "", css, flags=re.S).strip()
    assert body.startswith("@media (max-width:640px){") and body.endswith("}") and body.count("@media") == 1
    assert css.count("{") == css.count("}") and "%%" not in css
    depth = 0
    for i, ch in enumerate(body):   # 바깥 괄호가 맨 끝에서만 닫힌다 = 컴퓨터 화면에 새는 규칙 없음
        depth += (ch == "{") - (ch == "}")
        assert depth > 0 or i < body.index("{") or i == len(body) - 1


def test_closed_rows_stay_closed():
    assert "tr.xrow[hidden]{display:none}" in BP.CSS   # display:block 이 hidden 을 이기지 않게


def test_labels_match_table_header():
    """주차 표 열을 바꾸면 카드 칸 이름도 같이 바꿔야 한다(nth-child)."""
    p = os.path.join(ROOT, "board", "board-w16.html")
    if not os.path.exists(p):
        pytest.skip("보드 파일 없음")
    head = re.search(r'<table class="cmp"><thead><tr>(.*?)</tr></thead>', open(p, encoding="utf-8").read(), re.S).group(1)
    ths = [html.unescape(re.sub(r"<[^>]+>", "", x)).split() for x in re.findall(r"<th\b[^>]*>(.*?)</th>", head, re.S)]
    assert len(ths) == len(BP._LAB) == len(BP._AREA)
    for th, lab in zip(ths[1:], BP._LAB[1:]):
        assert th[0] == lab.split()[0], (th, lab)

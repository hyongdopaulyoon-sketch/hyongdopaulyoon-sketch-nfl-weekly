# -*- coding: utf-8 -*-
"""2026-12-24 보드 「경기장」 스타일(board_field) — 겉모습만: 16주차부터 · 표 칸 배경 없음 · 핸드폰 규칙은 폭 640px 이하에만 · 글자 대비."""
import os, re, sys
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import board_field as BF
import pytest


def test_on_week():
    assert not BF.on(15) and BF.on(16) and BF.on("17") and not BF.on(None)


def test_css_is_closed_and_filled():
    for css in (BF.CSS, BF.PHONE_CSS):
        assert css.count("{") == css.count("}") and "%%" not in css
    body = BF.PHONE_CSS.strip()
    assert body.startswith("@media (max-width:640px){") and body.endswith("}") and body.count("@media") == 1


def test_no_cell_background():
    """표 칸(td·th·tr) 배경 색 금지(11/15 Paul)."""
    css = re.sub(r"/\*.*?\*/", "", re.sub(r'url\("[^"]*"\)', "url()", BF.CSS + BF.PHONE_CSS), flags=re.S)
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if re.search(r"\b(td|th|tr)\b[^ >]*\s*$", sel.split(",")[-1].strip()):
            assert "background" not in body, sel


def test_pictures_are_valid_svg():
    for s in (BF.field_svg(), BF._BALL):
        assert ET.fromstring(s).tag.endswith("svg")


def _lum(h):
    v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]


@pytest.mark.parametrize("theme", [BF._LIGHT, BF._DARK])
def test_text_contrast(theme):
    t = dict(re.findall(r"--(\w+):(#[0-9a-f]{6})", theme))
    for fg in ("ink", "muted", "acc", "acc2", "ok", "bad"):
        for bg in ("bg", "panel", "soft"):
            a, b = sorted((_lum(t[fg]), _lum(t[bg])), reverse=True)
            assert (a + .05) / (b + .05) >= 4, (fg, bg)

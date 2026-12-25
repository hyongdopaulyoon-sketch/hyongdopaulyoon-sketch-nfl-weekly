# -*- coding: utf-8 -*-
"""2026-12-24 보드 「팀 카드」(board_card · Paul 「카드형식으로 바꿔봐」) — 겉모습만: 16주차부터 · 카드 숫자 = 이길 확률 막대 글자 그대로 · 표 칸 배경 없음 · 글자 대비."""
import os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import board_card as BC
import board3d as B3


def test_on_week_and_switch():
    assert BC.ON and not BC.on(15) and BC.on(16) and BC.on("17") and not BC.on(None)
    BC.ON = False
    try:
        assert not BC.on(16)
    finally:
        BC.ON = True


def test_css_is_closed_and_filled():
    for css in (BC.CSS, BC.PHONE_CSS):
        assert css.count("{") == css.count("}") and "%%" not in css
    body = BC.PHONE_CSS.strip()
    assert body.startswith("@media (max-width:640px){") and body.endswith("}") and body.count("@media") == 1


def test_no_cell_background():
    """표 칸(td·th·tr) 배경 색 금지(11/15 Paul) — 팀 색은 카드(div)에만."""
    css = re.sub(r"/\*.*?\*/", "", re.sub(r'url\("[^"]*"\)', "url()", BC.CSS + BC.PHONE_CSS), flags=re.S)
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if re.search(r"(^|[ >])(td|th|tr)\b[^ >]*\s*$", sel.split(",")[-1].strip()):
            assert "background" not in body, sel


def _lum(h):
    v = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    v = [x / 12.92 if x <= .03928 else ((x + .055) / 1.055) ** 2.4 for x in v]
    return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]


def test_team_colors_readable():
    """32팀 전부 · 카드 이름 줄(팀 색 바탕 흰 글씨)과 큰 숫자(흰 바탕 팀 색 글씨) 대비 4.5 이상 · 로고 뒤 바탕은 옅게."""
    import nfl_pull as N
    assert len(BC.TEAM) == 32 and not set(N.ESPN2NV) & set(BC.TEAM)      # 키 = nflverse 약칭(LA · WAS)
    for t, (c, c2) in BC.TEAM.items():
        assert re.fullmatch(r"[0-9a-f]{6}", c) and re.fullmatch(r"[0-9a-f]{6}", c2), t
        assert 1.05 / (_lum(c) + .05) >= 4.5, t
        assert _lum(BC.tint(c)) > .7, t


def _row(gk, pick=None):
    A, H = gk.split("@")
    cell = "".join(f'<div><span class="ha{" h" if hm else ""}">{"홈" if hm else "원정"}</span><span class="mini lg-{t}" role="img" aria-label="{t}"></span> '
                   f'<span class="tn">{t} Team</span> <small class="muted">7-7</small></div>' for t, hm in ((A, False), (H, True)))
    return f'<tr data-g="{gk}"><td data-s="1">{cell}</td><td>Thu 17:15</td></tr>'


def _xrow(gk, inner):
    return f'<tr class="xrow" data-x="{gk}" hidden><td colspan="11"><div class="xbody"><div class="bt"><table><tr><td>x</td></tr></table></div>{inner}</div></td></tr>'


def _strip(page):
    page = re.sub(r'<div class="tcw".*?' + re.escape(BC.END), "", page, flags=re.S)
    return re.sub(r'<div class="tcm(?: mine)?" style="[^"]*"(?: data-p="[^"]*")?>', "<div>", page)


def test_finish_reads_bar_text_only():
    g1 = B3.gauge("HOU", "PHI", [("시장", .715), ("발행", .71), ("우리 모델", .63)], "HOU")      # 발행 줄이 있으면 그 줄
    g2 = B3.gauge("NYG", "DET", [("시장", .297), ("발행", None), ("우리 모델", .31)], "DET")      # 발행 전 = 시장 줄 · 예측 승자 = 홈
    page = ("<html><table><tbody>" + _row("HOU@PHI") + _xrow("HOU@PHI", g1) + _row("NYG@DET") + _xrow("NYG@DET", g2)
            + _row("GB@CHI") + _xrow("GB@CHI", "") + _row("LA@SEA") + "</tbody></table><div>tail</div></html>")
    out = BC.finish(page)
    assert _strip(out) == page                                   # 더한 것 = 카드 블록과 두 팀 줄 속성뿐
    cards = re.findall(r'<div class="tcw".*?' + re.escape(BC.END), out, flags=re.S)
    assert len(cards) == 3                                       # 펼침이 없는 줄(LA@SEA)에는 카드 블록 없음
    nums = lambda c: re.findall(r'<span class="tcp"><small>(.*?)</small><b>(.*?)</b>', c)
    assert nums(cards[0]) == [("발행 예측", "71%"), ("발행 예측", "29%")]
    assert nums(cards[1]) == [("시장", "30%"), ("시장", "70%")]
    assert nums(cards[2]) == []                                  # 막대가 없으면 숫자 없는 카드
    mine = lambda c: [("mine" in m) for m in re.findall(r'<div class="(tcd[^"]*)"', c)]
    assert mine(cards[0]) == [True, False] and mine(cards[1]) == [False, True] and mine(cards[2]) == [False, False]
    assert re.findall(r'<div class="(tcm[^"]*)" style="[^"]*"( data-p="[^"]*")?>', out) == [
        ("tcm mine", ' data-p="71%"'), ("tcm", ' data-p="29%"'), ("tcm", ' data-p="30%"'), ("tcm mine", ' data-p="70%"'), ("tcm", ""), ("tcm", ""), ("tcm", ""), ("tcm", "")]
    assert "--tc:#021018" in cards[0] and "--tc:#06424d" in cards[0]


def test_finish_leaves_unknown_shapes_alone():
    odd = '<html><table><tbody><tr data-g="HOU@PHI"><td>Texans</td></tr><tr data-g="x"><td>y</td></tr></tbody></table></html>'
    assert BC.finish(odd) == odd and BC.finish("<html>no table</html>") == "<html>no table</html>"

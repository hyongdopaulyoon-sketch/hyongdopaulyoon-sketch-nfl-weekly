# -*- coding: utf-8 -*-
"""board_match.py 검사 — 보드 「맞대결」 스타일(2026-12-28 Paul 「스타일도 업그레이드해줘봐」) · 값·링크 무변경."""
import os, re, sys
from collections import Counter

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import board_match as BM
import team_hex as TH
import top_board as TB

HEX = {"NYG": {"scores": dict(zip(TH.VERTS, (24, 48, 31, 13, 13, 68)))}, "DET": {"scores": dict(zip(TH.VERTS, (92, 79, 93, 38, 13, 54)))}}
BLK = TB.block("NYG", "DET", "DET", HEX, [], "DIGEST.md")
SACK = ('  <div class="muted" style="margin:8px 0 0">공격 색 허용률 차(두 팀 차 2.0%p 이상) — 지켜보기 종료(12/26 Paul) · 값만</div>\n')
PAGE = ('<style></style>\n<div class="wrap">\n' + SACK + '  <a href="https://x">1주</a>' + BLK + TB.LEGEND
        + '<details class="more"><summary>숫자 자세히</summary>\n    <p>승자 예측</p></details></div>')
words = lambda h: Counter(re.sub(r"<[^>]+>", " ", re.sub(r"<style.*?</style>", " ", h, flags=re.S)).split())


def test_switch():
    assert not BM.on(15) and BM.on(16) and BM.on(18)
    BM.ON = False
    assert not BM.on(16)
    BM.ON = True


def test_css_closed_and_no_cell_background():
    css = BM.CSS + BM.PHONE_CSS + BM.HUB_CSS
    assert css.count("{") == css.count("}") and "url(" not in css and "gradient" not in css
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):      # 표 칸 배경 색 없음(11/15) — 펼친 줄 바탕(xrow)만 예외
        if re.search(r"\b(td|th)\b", sel) and "xrow" not in sel:
            assert "background" not in body, sel


def test_axis_becomes_two_sided_bars():
    h = BM.finish(PAGE)
    rows = re.findall(r'<div class="bfr">.*?</div></div>', h, re.S)
    assert len(rows) == len(TH.VERTS) and h.count('class="bfw"') == 1
    qb, rush, cov = rows[0], rows[4], rows[5]
    assert '<i style="--v:24%">' in qb and '<i class="pk" style="--v:92%">' in qb and "DET +68" in qb      # 앞선 쪽만 색 · 이길 팀으로 본 팀 = 파랑
    assert qb.index(">24<") < qb.index(">92<") or qb.index("24") < qb.index("92")
    assert 'class="pk"' not in rush and 'class="op"' not in rush and "같음" in rush and "bfv up" not in rush      # 13 대 13
    assert '<i class="op" style="--v:68%">' in cov and '<i style="--v:54%">' in cov


def test_axis_takes_any_number_of_rows():
    row = '<tr><td><b>러시 수비</b><span class="sub2">달리기를 막는 힘</span></td><td class="n">40</td><td class="n"><span class=better>61</span></td><td class="w">DET +21</td></tr>'
    h = BM.finish(PAGE.replace("</tbody>", row + "</tbody>", 1))
    assert h.count('class="bfr"') == len(TH.VERTS) + 1 and "달리기를 막는 힘" in h


def test_unknown_shape_is_left_alone():
    for bad in (PAGE.replace('<td class="n">24</td>', '<td class="n">—</td>', 1), PAGE.replace("<th>어느 쪽</th>", ""), PAGE.replace('<td class="n">24</td>', '<td class="n">124</td>', 1)):
        assert 'class="bfw"' not in BM.finish(bad) and "<th>항목</th>" in BM.finish(bad)


def test_words_links_and_moved_note():
    h = BM.finish(PAGE)
    assert set(words(PAGE) - words(h)) <= {"항목", "어느", "쪽"}      # 표 머리 낱말만 줄어든다
    assert re.findall(r'href="([^"]+)"', h) == ["https://x"]
    assert h.count("공격 색 허용률 차(두 팀") == 1 and h.index("공격 색 허용률 차(두 팀") > h.index("숫자 자세히")
    live = PAGE.replace("지켜보기 종료(12/26 Paul)", "지켜보기 중")
    assert BM.finish(live).index("공격 색 허용률 차(두 팀") < BM.finish(live).index("숫자 자세히")      # 진행 중인 지켜보기는 그대로 맨 위
    assert BM.LEGEND in h

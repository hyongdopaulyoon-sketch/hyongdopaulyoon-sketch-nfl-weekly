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
    css = BM.CSS + BM.PHONE_CSS + BM.OPEN_CSS + BM.HUB_CSS
    assert css.count("{") == css.count("}") and "url(" not in css and "gradient" not in css
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):      # 표 칸 배경 색 없음(11/15) — 펼친 줄 바탕(xrow)과 펼치기 단추(::after)만 예외
        cells = [x for x in re.sub(r":is\((?:[^()]|\([^()]*\))*\)", "", sel).split(",") if re.search(r"\b(td|th)\b", x) and "xrow" not in x and "::after" not in x]
        assert not cells or "background" not in body.replace("background:none", ""), sel


def test_rows_and_folds_show_what_to_press_and_what_is_open():
    """12/28 Paul 「드롭다운 클릭하면 밑에랑 위에 구분가게 나눠야지」 「색으로 차이를주면될듯」 — 회색 단추 = 접힘 · 노랑 = 펼친 곳."""
    old = ('<details class="ptd"><summary>선수 표 펼치기 — 왼쪽 NYG</summary>표</details><details class="ptd"><summary>수비 표 펼치기 — 왼쪽 NYG</summary>표</details>'
           '<details class="bkd"><summary>자세히 — 최근 경기 <span class="muted">(눌러서 펼치기)</span></summary>(눌러서 펼치기)</details><details class="gloss"><summary>용어(눌러서 펼치기)</summary>글</details>')
    h = BM.finish(PAGE.replace("</div>", old + "</div>", 1))
    assert h.count('id="match-open"') == 1 and h.count(BM.SCRIPT) == 1 and h.endswith(BM.SCRIPT)
    assert "<summary>선수 표 — 왼쪽 NYG</summary>" in h and "<summary>수비 표 — 왼쪽 NYG</summary>" in h
    assert "<summary>자세히 — 최근 경기</summary>(눌러서 펼치기)</details>" in h and "<summary>용어</summary>" in h      # 제목에서만 뺀다(펼친 뒤에도 남던 말)
    css = BM.OPEN_CSS
    assert "%%" not in css and "%s" not in css and css.count("--op:") == 1 and css.count("--opb:") == 3      # 밝은 · 어두운 화면 색
    assert 'content:"펼치기 ▾"' in css and 'content:"접기 ▴"' in css and "nth-child(11)" in css      # 10칸(17주차~) 표도 단추 자리가 있다
    assert "table.cmp>tbody>tr[data-g]" in BM.SCRIPT and "aria-expanded" in BM.SCRIPT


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


def test_axis_row_keeps_the_side_on_the_name_line():
    """작은 글이 길어도 「어느 쪽」 이 다음 줄로 밀리지 않는다 — 이름 줄 = 이름 | 작은 글 | 어느 쪽 세 칸(12/28 보드 세션: 축 8개 화면 1400px 에서 QB·스페셜팀 줄만 밀려 128줄 중 25줄의 높이가 달랐다)."""
    row, sub, em = (re.search(sel + r"\{([^}]*)\}", BM.CSS).group(1) for sel in (r"\.bft", r"\.bft \.sub2", r"\.bft em"))
    assert "display:grid" in row and "grid-template-columns:auto minmax(0,1fr) auto" in row and "flex" not in row
    assert "grid-column:3" in em and "grid-row:1" in em and "white-space:nowrap" in em      # 어느 쪽 = 이름 줄 오른쪽 고정
    assert "grid-column:2" in sub and "word-break:keep-all" in sub and "overflow-wrap:anywhere" in sub      # 작은 글만 접힌다 · 띄어쓰기에서만(낱말 중간 끊김 없음) · 넘침 방지
    assert ".bft .sub2{grid-column:1/-1;grid-row:2}" in BM.PHONE_CSS      # 핸드폰: 작은 글은 이름 줄 아래 한 줄 전체

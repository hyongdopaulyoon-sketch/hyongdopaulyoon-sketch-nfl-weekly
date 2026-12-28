# -*- coding: utf-8 -*-
"""2026-12-24 보드 「전체 경기」 표 새 모양(board_table) — 값·칸 수·칸 순서는 그대로 · 컴퓨터 화면만 · 칸 배경 색 없음 · 모양이 다른 줄은 손대지 않음."""
import html, os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import board_table as BT
import board_phone as BP

ROW = ('GB@CHI"><td data-s="202612251800"><div class="tcm" data-p="39%"><span class="ha">원정</span><span class="mini lg-GB" role="img" aria-label="GB"></span> '
       '<span class="tn">Green Bay Packers</span> <small class="muted">8-6</small></div><div class="tcm mine" data-p="61%"><span class="ha h">홈</span>'
       '<span class="mini lg-CHI" role="img" aria-label="CHI"></span> <span class="tn">Chicago Bears</span> <small class="muted">11-3</small></div></td>'
       '<td data-s="202612251800">Fri 10:00</td><td data-s="0.609"><b class="pkw">Bears</b> 61%</td><td class="star" data-s="2">★★</td>'
       '<td data-s="0.61"><b class="pkw">Bears</b> 61% </td><td data-s="1" title="GB Tucker Kraft(TE) / CHI Devin Bush(LB)"><b class="worse">GB 1</b> · <b class="worse">CHI 1</b></td>'
       '<td data-s="173">CHI -173</td><td data-s="3.0"><div>시장 CHI -3</div><div class="muted">우리 CHI -2.9</div></td><td>소액 관심</td>'
       '<td data-s="GB +3">GB +3 </td><td data-s="0"><span class="muted">예정</span></td>')


def _text(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _page(*rows):
    return "<table><tbody>" + "".join(f'<tr data-g="{r}</tr><tr class="xrow" data-x="x" hidden><td colspan="11">펼침</td></tr>' for r in rows) + "</tbody></table>"


def test_switch(monkeypatch):
    monkeypatch.setattr(BT, "ON", True)
    assert BT.on(16) and BT.on(17) and not BT.on(15)
    monkeypatch.setattr(BT, "ON", False)
    assert not BT.on(16)


def test_css_desktop_only_no_cell_background():
    css = BT.CSS
    assert css.count("{") == css.count("}")
    assert "max-width:640px" not in css and css.count("@media (min-width:") == 3 and "@media (min-width:880px)" in css
    outside = css[:css.index("@media")]
    assert re.sub(r"/\*.*?\*/", "", outside, flags=re.S).strip() == ".pbar{display:none}"       # 핸드폰에서는 막대가 안 보인다 — 나머지 규칙은 전부 컴퓨터 폭 안
    for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css):
        if "background" in body:
            assert sel.strip().startswith(".pbar"), sel                                      # 배경은 확률 막대(선)뿐 — td·th·tr 칸 배경 색 없음(11/15)
    assert len(BP._LAB) == 11 and len(BP._AREA) == 11                                        # 표는 11칸 — 칸 수가 바뀌면 _row 도 같이 봐야 한다


def test_row_marks_only():
    new, day = BT._row(ROW)
    assert day == "금"
    assert '<span class="tn" title="Green Bay Packers"><span class="tcy">Green Bay </span>Packers</span>' in new
    assert '<span class="tn" title="Chicago Bears"><span class="tcy">Chicago </span>Bears</span>' in new
    assert '<td data-s="202612251800"><span class="dy">금</span> <span class="tmv">10:00</span></td>' in new
    assert '<td data-s="0.609"><b class="pkw">Bears</b> 61%<span class="pbar" style="--p:61%"></span></td>' in new
    assert '<td data-s="0.61"><b class="pkw">Bears</b> 61% </td>' in new                       # 발행 예측 칸에는 막대를 안 붙인다
    assert '<span class="sou"><b class="worse">GB 1</b></span><span class="sod"> · </span><span class="sou"><b class="worse">CHI 1</b></span>' in new
    assert '<td><span class="jg on">소액 관심</span></td>' in new
    assert new.count("</td>") == ROW.count("</td>") == 11 and new.count("<td") == 11           # 칸 수 그대로
    assert re.findall(r'data-s="[^"]*"', new) == re.findall(r'data-s="[^"]*"', ROW)            # 정렬 값 그대로
    assert _text(new) == _text(ROW).replace("Fri 10:00", "금 10:00")                           # 글자는 요일만 한글로
    assert BT._row(new)[0] == new                                                             # 두 번 돌려도 글은 같다


def test_judge_and_odd_shapes():
    plain = BT._row(ROW.replace("<td>소액 관심</td>", "<td>후보 아님</td>"))[0]
    assert '<span class="jg">후보 아님</span>' in plain
    dash = BT._row(ROW.replace("<td>소액 관심</td>", "<td>—</td>"))[0]
    assert "<td>—</td>" in dash and 'class="jg' not in dash
    odd_time = ROW.replace("Fri 10:00", "12/25 10:00")
    new, day = BT._row(odd_time)
    assert day == "" and "12/25 10:00" in new and 'class="dy"' not in new
    one = BT._row(ROW.replace("<b class=\"worse\">GB 1</b> · <b class=\"worse\">CHI 1</b>", "미확인"))[0]
    assert ">미확인</td>" in one and 'class="sou"' not in one
    ten = ROW.replace('<td data-s="GB +3">GB +3 </td>', "")                                   # 17주차~: 스프레드 픽 칸이 없어도(10칸) 같은 모양
    assert BT._row(ten)[1] == "금" and BT._row(ten)[0].count("</td>") == 10 and '<span class="jg on">소액 관심</span>' in BT._row(ten)[0]
    nine = ten.replace('<td data-s="173">CHI -173</td>', "")                                  # 칸 수가 다르면 그대로
    assert BT._row(nine) == (nine, "")
    nested = ROW.replace("<div>시장 CHI -3</div>", "<table><tr><td>x</td></tr></table>")
    assert BT._row(nested) == (nested, "")


def test_finish_day_rule_and_untouched_rest():
    thu = ROW.replace("GB@CHI", "HOU@PHI").replace("Fri 10:00", "Thu 17:15")
    fri2 = ROW.replace("GB@CHI", "BUF@DEN").replace("Fri 10:00", "Fri 13:30")
    sat = ROW.replace("GB@CHI", "CIN@IND").replace("Fri 10:00", "Sat 13:30")
    page = _page(thu, ROW, fri2, sat)
    out = BT.finish(page)
    assert re.findall(r'<tr data-g="([A-Z@]+)"( class="d1")?>', out) == [("HOU@PHI", ""), ("GB@CHI", ' class="d1"'), ("BUF@DEN", ""), ("CIN@IND", ' class="d1"')]
    assert out.count('<tr class="xrow" data-x="x" hidden><td colspan="11">펼침</td></tr>') == 4       # 펼침 줄은 그대로
    assert _text(out) == _text(page).replace("Thu 17:15", "목 17:15").replace("Fri 10:00", "금 10:00").replace("Fri 13:30", "금 13:30").replace("Sat 13:30", "토 13:30")
    assert BT.finish("표 없는 글") == "표 없는 글"
    broken = '<tr data-g="A@B"><td>끝이 없는 줄'
    assert BT.finish(broken) == broken

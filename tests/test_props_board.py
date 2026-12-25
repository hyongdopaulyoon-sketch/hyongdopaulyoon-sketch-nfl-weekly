# -*- coding: utf-8 -*-
"""2026-12-24 보드 접힘 칸 「선수 프롭(바닥선)」(props_board) — 다이제스트 🧱 바닥선 줄 읽기 · 킥오프 전 마지막 판 · 실패 문구는 그대로 · 채점 결과는 라인이 같을 때만."""
import os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import props_board as PB
import props_floor as PFL

G = {"away": "HOU", "home": "PHI", "kickoff_et": "Thu 12-24 20:15", "kickoff_pt": "17:15"}
VALS = [27, 30, 33, 36, 38, 39, 40, 41, 35, 37, 34, 42]
SURE = ("↳ 확실: " + PFL._txt("C.J. Stroud", "QB", "pass_att", 20, VALS, "sure", kalshi=False)[:-1] + " · Kalshi 최저 라인 29 이상 예 68~73센트(우리 바닥선보다 높은 라인))"
        + " | " + PFL._txt("C.J. Stroud", "QB", "pass_cmp", 12, [16] * 12, "sure", kalshi=False)
        + " | " + PFL._txt("Amon-Ra St. Brown", "WR", "rec", 2, [3] * 12, "sure", kalshi=False)[:-1] + " · Kalshi 최저 라인 2 이상 예 호가 없음)")
LS = [PFL.HEAD + " · 픽 팀 HOU:", SURE]


def test_item_names_match_source():
    assert PB.ITEM_KEY == {v[0]: k for k, v in PFL.ITEMS.items()}
    assert PFL.HEAD.startswith(PB.MARK)
    assert all(x.startswith(PB.MARK) for x in ("- 🧱 바닥선 선수 프롭: 해당 없음(ML 가격 없음 — 이길 팀을 못 정함)", "- 🧱 바닥선 선수 프롭: 계산 실패(KeyError)"))
    assert not "- 🧱 색 맥락(값만 — 방향 근거 아님): …".startswith(PB.MARK)          # 같은 그림 글자를 쓰는 색 맥락 줄과 헷갈리지 않는다


def test_parse_reads_generator_text():
    d = PB.parse(LS)
    assert d["pick"] == "HOU" and d["note"] == "" and [t for t, _ in d["tiers"]] == ["확실"]
    a, b, c = d["tiers"][0][1]
    assert (a["name"], a["pos"], a["lab"], a["line"], a["n"], a["w2"], a["mn"], a["av"]) == ("C.J. Stroud", "QB", "패스 시도", "20", "12", "12", "27", "36")
    assert (a["kl"], a["kp"], bool(a["hi"])) == ("29", "68~73센트", True)
    assert (b["lab"], b["line"], b["kl"]) == ("패스 성공", "12", None)
    assert (c["name"], c["pos"], c["kl"], c["kp"], c["hi"]) == ("Amon-Ra St. Brown", "WR", "2", "호가 없음", None)
    odd = PB.parse([LS[0], "↳ 확실: 모양이 다른 항목 | " + PFL._txt("X Y", "RB", "rush_att", 3, [4] * 12, "sure", kalshi=False), "↳ 콜론 없는 줄"])
    assert odd["tiers"][0][1][0] == "모양이 다른 항목" and odd["tiers"][0][1][1]["name"] == "X Y" and odd["tiers"][1] == ("", ["콜론 없는 줄"])
    assert PB.parse([]) == {} and PB.parse(["- 🧱 색 맥락: x"]) == {}


def test_failures_stay_as_written():
    for ln, want in (("- 🧱 바닥선 선수 프롭: 해당 없음(픽 팀 SEA — 조건을 채운 줄 없음)", "해당 없음(픽 팀 SEA — 조건을 채운 줄 없음)"),
                     ("- 🧱 바닥선 선수 프롭: 싣는 항목 없음(백테스트 문턱 미달)", "싣는 항목 없음(백테스트 문턱 미달)"),
                     ("- 🧱 바닥선 선수 프롭: 계산 실패(KeyError)", "계산 실패(KeyError)")):
        h = PB.block([ln], "DIGEST-1224-1617.md", "LA", "SEA", "SEA")
        assert want in h and "<table" not in h and "<details" not in h and "DIGEST-1224-1617 기준" in h
    assert PB.block([], "", "HOU", "PHI") == ""


def test_block_values_only():
    h = PB.block(LS, "DIGEST-1224-1617.md", "HOU", "PHI", "HOU")
    assert h.startswith('<div class="wdb"><details><summary>') and h.count("<tr>") == 4 and "결과" not in h
    assert re.findall(r"<th>(.*?)</th>", h) == ["선수", "항목", "바닥선", "최근 12경기", "Kalshi 최저 라인"]
    assert '<b class="pkw">HOU</b>' in h and "픽 팀 HOU · 3줄" in h
    assert '<td data-l="바닥선"><b>20 이상</b></td><td data-l="최근 12경기">12/12 넘김 · 최저 27 · 평균 36</td>' in h
    assert '29 이상 · 예 68~73센트 <span class="muted">우리 바닥선보다 높은 라인</span>' in h and '<td data-l="Kalshi 최저 라인">—</td>' in h and "2 이상 · 예 호가 없음" in h
    assert "background" not in h and "style=" not in h                                # 칸 배경 색 없음(글씨 색 클래스만)


def test_results_only_when_line_matches(tmp_path):
    p = tmp_path / "props_floor.csv"
    p.write_text("season,week,game,team,pid,name,pos,item,tier,line,recorded_at,actual,hit\n"
                 "2026,16,HOU@PHI,HOU,1,C.J. Stroud,QB,pass_att,sure,20,t,31,1\n"
                 "2026,16,HOU@PHI,HOU,1,C.J. Stroud,QB,pass_cmp,sure,13,t,9,0\n"          # 라인이 판 줄(12)과 다름 → 안 붙임
                 "2026,16,HOU@PHI,HOU,2,Amon-Ra St. Brown,WR,rec,sure,2,t,,무효\n"
                 "2026,16,GB@CHI,CHI,3,Other,WR,rec,sure,2,t,5,1\n"
                 "2026,15,HOU@PHI,HOU,1,C.J. Stroud,QB,pass_att,sure,20,t,9,0\n"
                 "2026,16,HOU@PHI,HOU,4,Not Graded,RB,rush_att,sure,3,t,,\n", encoding="utf-8")
    res = PB.results(16, "HOU@PHI", 2026, str(p))
    assert res == {("C.J. Stroud", "pass_att"): ("20", "31", "1"), ("C.J. Stroud", "pass_cmp"): ("13", "9", "0"), ("Amon-Ra St. Brown", "rec"): ("2", "", "무효")}
    h = PB.block(LS, "DIGEST-1224-1617.md", "HOU", "PHI", "HOU", res)
    cells = re.findall(r'<td data-l="결과">(.*?)</td>', h)
    assert cells == ['실제 31 <span class="hit w">넘김</span>', "", '<span class="muted">무효(출전 안 함)</span>'] and "결과 1/1 넘김" in h
    miss = PB.block(LS, "x.md", "HOU", "PHI", "HOU", {("C.J. Stroud", "pass_att"): ("20", "18", "0")})
    assert '실제 18 <span class="hit l">못 넘김</span>' in miss and "결과 0/1 넘김" in miss
    assert PB.results(16, "HOU@PHI", 2026, str(tmp_path / "none.csv")) == {}


def test_extract_last_pre_kickoff_snapshot(tmp_path):
    sec = lambda body: "# NFL\n\n## HOU@PHI — Thu\n- 📐 스페셜팀·패스 성향: x\n" + body + "- 다음 줄\n\n## GB@CHI — Fri\n- 🧱 바닥선 선수 프롭: 해당 없음(픽 팀 CHI — 조건을 채운 줄 없음)\n"
    (tmp_path / "DIGEST-1224-1553.md").write_text(sec(""), encoding="utf-8")                                   # 줄이 생기기 전 판
    (tmp_path / "DIGEST-1224-1617.md").write_text(sec(LS[0] + "\n    " + SURE + "\n"), encoding="utf-8")
    (tmp_path / "DIGEST-1224-1730.md").write_text(sec("- 🧱 바닥선 선수 프롭: 계산 실패(킥오프 뒤)\n"), encoding="utf-8")   # 킥오프(17:15) 뒤 판은 안 본다
    (tmp_path / "DIGEST.md").write_text(sec("- 🧱 바닥선 선수 프롭: 계산 실패(킥오프 뒤)\n"), encoding="utf-8")
    ls, f = PB.extract(str(tmp_path), G)
    assert f == "DIGEST-1224-1617.md" and ls == [LS[0], SURE]
    ls2, f2 = PB.extract(str(tmp_path), {"away": "GB", "home": "CHI", "kickoff_et": "Fri 12-25 13:00", "kickoff_pt": "10:00"})
    assert f2 == "DIGEST-1224-1730.md" and ls2 == ["- 🧱 바닥선 선수 프롭: 해당 없음(픽 팀 CHI — 조건을 채운 줄 없음)"]
    os.remove(tmp_path / "DIGEST-1224-1617.md")
    assert PB.extract(str(tmp_path), G)[1] == "DIGEST.md"                              # 킥오프 전 판에 줄이 없으면 DIGEST.md
    assert PB.extract(str(tmp_path / "none"), G) == ([], "")


def test_market_line_row(monkeypatch):
    """e11597d 「↳ 시장 라인」 줄 — 머리 괄호 안의 「: 」(과거 검정(…): …)에 속지 않고 마지막 「): 」 에서 자른다 · 모양이 다른 칸은 글 그대로."""
    g = {"away": "HOU", "home": "LA", "kickoff_utc": "2099-01-03T01:15Z", "kickoff_et": "Fri 01-02 20:15"}
    monkeypatch.setattr(PFL, "_MEM", {("polyus", PFL.polyus_slug(g)): [("pass_att", "C.J. Stroud", 40, 0.20, 0.22), ("pass_att", "C.J. Stroud", 32, 0.57, 0.58), ("pass_att", "C.J. Stroud", 36, 0.37, 0.38)],
                                      ("kalshi", "pass_att"): [("C.J. Stroud", 29, 0.67, 0.72)], ("kalshi", "rec"): [("Amon-Ra St. Brown", 2, 0, 0.9)]})
    rows = [{"name": "C.J. Stroud", "item": "pass_att", "line": 20, "vals": [27, 31, 34, 34, 28, 35, 38, 27, 42, 39, 50, 45]},
            {"name": "Amon-Ra St. Brown", "item": "rec", "line": 2, "vals": [3] * 12}]
    ml = PFL.market_line(g, rows).strip()
    assert ml.startswith(PB._MKT) and "): " in PFL.MARKET_HIST + "): "
    d = PB.parse(LS + [ml])
    assert [t for t, _ in d["tiers"]] == ["확실"]                                             # 시장 라인 줄은 단(tier)으로 안 읽는다
    assert d["market"]["note"].startswith("값만 · 추천 아님") and d["market"]["note"].endswith(PFL.MARKET_HIST)
    a, b = d["market"]["rows"]
    assert a == {"who": "C.J. Stroud", "lab": "패스 시도", "pm": ["32 이상 예 57~58센트(8/12)", "36 이상 예 37~38센트(5/12)"], "kal": ["29 이상 예 67~72센트(9/12)"]}
    assert b == {"who": "Amon-Ra St. Brown", "lab": "리셉션", "pm": [], "kal": ["2 이상 예 90센트(12/12)"]}
    h = PB.block(LS + [ml], "DIGEST-1225-0703.md", "HOU", "LA", "HOU")
    assert h.count("<table>") == 2 and "시장 라인" in h and "background" not in h
    assert '<td data-l="Polymarket US"><div><b>32 이상</b> · 예 57~58센트 <span class="muted">· 12경기 8/12</span></div><div><b>36 이상</b>' in h
    assert '<td data-l="Polymarket US">—</td><td data-l="Kalshi"><div><b>2 이상</b> · 예 90센트 <span class="muted">· 12경기 12/12</span></div></td>' in h
    odd = PB.parse(LS + ["↳ 시장 라인(값만): 모양이 다른 칸 | X Y 패스 시도 — 다른 곳 1 이상"])
    assert odd["market"]["rows"] == ["모양이 다른 칸", "X Y 패스 시도 — 다른 곳 1 이상"]
    assert PB.block(LS, "x.md", "HOU", "PHI", "HOU").count("<table>") == 1                      # 줄이 없으면 표 하나

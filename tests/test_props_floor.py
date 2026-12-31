# -*- coding: utf-8 -*-
"""props_floor — 복귀 첫 두 경기 제외 · 폴리마켓에 실제로 있는 줄 먼저(2026-12-30 Paul 「NFL도 못했던작업 밤사이에하자」)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts"))
import props_floor as PF

SEC = ["## BAL@CIN", PF.HEAD + " · 픽 팀 CIN:",
       "    ↳ 확실: Joe Burrow(QB) 패스 시도 14 이상(최근 12경기 12/12 · 최저 19 · 평균 36 · Kalshi 최저 라인 30 이상 예 74~77센트(우리 바닥선보다 높은 라인)) | Chase Brown(RB) 러시 시도 3 이상(최근 12경기 12/12 · 최저 4 · 평균 11)",
       f"    ↳ 시장 라인(값만 · 추천 아님 — 괄호 = 넘긴 횟수 · {PF.MARKET_HIST}): Joe Burrow 패스 시도 — Polymarket US 32 이상 예 53~72센트(7/12) · 36 이상 예 34~50센트(5/12) / Kalshi 30 이상 예 74~77센트(9/12)",
       "- 🏥 결장 명단"]


def _season(monkeypatch, weeks, team_weeks=range(1, 11)):
    S = PF.defaultdict(list)
    for w in team_weeks:
        S["mate"].append({"week": w, "team": "CIN", "pid": "mate"})
    S["p"] = [{"week": w, "team": "CIN", "pid": "p"} for w in weeks]
    monkeypatch.setattr(PF, "load", lambda y, fetch=False: S); PF._MEM.pop(("weeks", 2026), None)
    r = PF.back_from("p", "CIN", 2026, 11)
    PF._MEM.pop(("weeks", 2026), None)
    return r


def test_two_games_after_a_long_absence_are_left_out(monkeypatch):
    assert _season(monkeypatch, range(1, 11)) is None                    # 계속 뛴 선수
    assert _season(monkeypatch, range(1, 9)) == (2, 1)                   # 9·10주 빠지고 11주에 돌아옴
    assert _season(monkeypatch, [1, 2, 3, 4, 5, 6, 10]) == (3, 2)        # 7~9주 빠지고 10주에 이미 한 경기
    assert _season(monkeypatch, [1, 2, 3, 4, 5, 9, 10]) is None          # 돌아온 뒤 세 번째 경기
    assert _season(monkeypatch, range(1, 10)) is None                    # 한 경기만 빠짐
    assert _season(monkeypatch, [1, 2, 3, 4, 5, 6, 8, 9, 10], [1, 2, 3, 4, 5, 6, 8, 9, 10]) is None   # 쉬는 주는 결장이 아니다


def test_lines_that_exist_on_polymarket_come_first():
    r = PF.market_first(SEC)
    assert [(x["name"], x["item"], x["floor"], x["avg"], len(x["pm"]), len(x["kal"])) for x in r] == [("Joe Burrow", "패스 시도", 14, 36, 2, 1), ("Chase Brown", "러시 시도", 3, 11, 0, 0)]
    assert r[0]["pm"][0] == {"line": 32.0, "bid": 53, "ask": 72, "n": 7}
    t = PF.pub_text(SEC, lambda n: n.split()[-1])
    assert "): Burrow 패스 시도 32 이상 72센트(12경기 중 7번 · 평균 36) / 우리 계산 줄(참고" in t and t.endswith("Burrow 패스 시도 14 이상 · Brown 러시 시도 3 이상") and "추천 아님" in t
    late = [SEC[0], PF.HEAD + " · 픽 팀 CIN(킥오프 때 기록된 줄 그대로 · 시장 가격은 경기 중이라 안 실음):", SEC[2]]
    assert PF.pub_text(late).startswith("(킥오프 뒤 판이라 폴리마켓 값은 싣지 않음 · 추천 아님): 우리 계산 줄")
    assert PF.pub_text(SEC[:3] + SEC[4:]).startswith("(폴리마켓에 이 선수들 줄이 아직 안 열림") and PF.pub_text(["- 다른 줄"]) == "" == PF.pub_text([SEC[1].split("(")[0] + ": 해당 없음(픽 팀 CIN — 조건을 채운 줄 없음)"])


def test_left_out_players_are_named_in_the_head(monkeypatch):
    def fake(g, ia, ih, week, gone=None):
        gone.append(("Quinshon Judkins", "RB", 2, 2))
        return "CLE", [], []
    monkeypatch.setattr(PF, "game_props", fake); monkeypatch.setattr(PF, "record", lambda *a: None); monkeypatch.setattr(PF, "_kicked", lambda g: False)
    L = PF.digest_lines("IND", "CLE", {}, {}, {}, 17)
    assert PF.left_out(L) == [{"name": "Quinshon Judkins", "pos": "RB", "missed": 2, "nth": 2}] and PF.left_out(SEC) == []
    assert PF.pub_text(L, lambda n: n.split()[-1]) == "(조건을 채운 줄 없음): 뺀 선수(팀 경기를 2번 이상 빠졌다가 돌아온 첫 2경기는 싣지 않는다): Judkins(2경기 빠짐 · 돌아온 뒤 2번째 경기)"
    two = [SEC[1].replace(" · 픽 팀 CIN:", " · 뺀 선수(팀 경기 2번 이상 빠졌다가 돌아온 첫 2경기 — 같은 식이 92.8%로 싣는 기준 95%에 못 미침) Tee Higgins(WR · 3경기 빠짐 · 돌아온 뒤 1번째 경기) · A.J. St. Brown(WR · 2경기 빠짐 · 돌아온 뒤 2번째 경기) · 픽 팀 CIN:"), SEC[2]]
    assert [(x["name"], x["missed"], x["nth"]) for x in PF.left_out(two)] == [("Tee Higgins", 3, 1), ("A.J. St. Brown", 2, 2)] and " / 뺀 선수(" in PF.pub_text(two) and len(PF.market_first(two)) == 2
    assert len(L) == 1 and L[0].startswith("- 🧱 바닥선 선수 프롭: 해당 없음(픽 팀 CLE — 조건을 채운 줄 없음 · 뺀 선수(") and "Quinshon Judkins(RB · 2경기 빠짐 · 돌아온 뒤 2번째 경기)" in L[0]

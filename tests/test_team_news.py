# -*- coding: utf-8 -*-
"""2026-12-24 📰 팀 소식 · 공식 선수 이동(값만) — 기사 거르기 · 킥오프 뒤 글 차단 · 이동 팀 약칭 변환 · 키워드 · PT 시각."""
import os, sys
from datetime import datetime, timezone
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import team_news as TN

UP = datetime(2026, 12, 25, 1, 15, tzinfo=timezone.utc)


def _a(pub, typ, hl, teams=1):
    return {"published": pub, "type": typ, "headline": hl, "categories": [{"type": "team"}] * teams}


def test_pick_news_filters():
    arts = [_a("2026-12-24T16:29:32Z", "Story", "Best bets for Texans-Eagles on Christmas Eve", 2),
            _a("2026-12-23T23:35:45Z", "Preview", "Eagles host Texans", 2),
            _a("2026-12-23T22:33:21Z", "HeadlineNews", "Eagles place Saquon Barkley on IR, ending RB's injury-plagued season"),
            _a("2026-12-22T15:28:24Z", "Story", "NFL Power Rankings: Stacking 32 teams", 32),
            _a("2026-12-21T02:10:16Z", "Story", "How active NFL players continue to redefine all-time sack list", 32),
            _a("2026-12-24T11:00:09Z", "Story", "What awaits Nick Sirianni after most tumultuous season?"),
            _a("2026-12-25T03:00:00Z", "HeadlineNews", "Eagles lose again"),                       # 킥오프 뒤 → 제외
            _a("2026-12-18T00:00:00Z", "HeadlineNews", "Old headline"),                            # 5일 밖 → 제외
            _a("2026-12-23T22:33:21Z", "HeadlineNews", "Eagles place Saquon Barkley on IR, ending RB's injury-plagued season")]
    got = TN.pick_news(arts, UP)
    assert [hl for _, hl in got] == ["What awaits Nick Sirianni after most tumultuous season?", "Eagles place Saquon Barkley on IR, ending RB's injury-plagued season"]
    assert TN._pt(got[1][0]).strftime("%m-%d %H:%M") == "12-23 14:33"


def test_pick_tx_team_and_window():
    rows = [{"date": "2026-12-23T08:00Z", "team": {"abbreviation": "WSH"}, "description": "Placed K Drew Stevens on injured reserve."},
            {"date": "2026-12-23T08:00Z", "team": {"abbreviation": "WSH"}, "description": "Placed K Drew Stevens on injured reserve."},
            {"date": "2026-12-10T08:00Z", "team": {"abbreviation": "WSH"}, "description": "Too old."},
            {"date": "2026-12-26T08:00Z", "team": {"abbreviation": "WSH"}, "description": "After kickoff."},
            {"date": "2026-12-22T08:00Z", "team": {"abbreviation": "PHI"}, "description": "Other team."}]
    assert TN.pick_tx(rows, "WAS", UP) == [("2026-12-23", "Placed K Drew Stevens on injured reserve.")]
    long = [{"date": "2026-12-23T08:00Z", "team": {"abbreviation": "LAR"}, "description": "x" * 400}]
    assert len(TN.pick_tx(long, "LA", UP)[0][1]) == TN.TX_MAX + 1


def test_flags():
    assert TN.flags("Eagles to start Tanner McKee at QB vs. Texans with Joe Milton III injured") == ["QB 선발 변경"]
    assert "부상자 명단/시즌 아웃" in TN.flags("Sources: Eagles QB Joe Milton's season over due to high ankle sprain")
    assert "영입/방출" in TN.flags("Vikings reach deal, sign Darius Slayton") and TN.flags("Packers' Micah Parsons on Santa Claus") == []
    assert TN._pt(datetime(2026, 9, 13, 17, 0, tzinfo=timezone.utc)).hour == 10 and TN._pt(datetime(2026, 12, 25, 1, 15, tzinfo=timezone.utc)).hour == 17

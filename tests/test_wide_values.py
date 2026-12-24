# -*- coding: utf-8 -*-
"""2026-12-24 수집 범위 확대 값 줄(Kalshi · ESPN FPI · 스페셜팀·패스 성향) — 값만."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import wide_values as WV


def _m(ev, team, bid, ask, exp):
    return {"ticker": f"{ev}-{team}", "event_ticker": ev, "yes_bid_dollars": bid, "yes_ask_dollars": ask, "last_price_dollars": ask, "expected_expiration_time": exp}


def test_kalshi_pick_maps_codes_and_nearest_game():
    ms = [_m("KXNFLGAME-26DEC25LARSEA", "LAR", "0.3500", "0.3600", "2026-12-26T04:15:00Z"), _m("KXNFLGAME-26DEC25LARSEA", "SEA", "0.6400", "0.6500", "2026-12-26T04:15:00Z"),
          _m("KXNFLGAME-27JAN03LARSEA", "LAR", "0.5000", "0.5100", "2027-01-04T00:00:00Z"), _m("KXNFLGAME-27JAN03LARSEA", "SEA", "0.4900", "0.5000", "2027-01-04T00:00:00Z"),
          _m("KXNFLGAME-26DEC27JACDAL", "JAC", "0.6400", "0.6500", "2026-12-28T00:00:00Z"), _m("KXNFLGAME-26DEC27JACDAL", "DAL", "0.3500", "0.3600", "2026-12-28T00:00:00Z")]
    k = WV.kalshi_pick(ms, "LA", "SEA", "2026-12-26T01:15Z")
    assert k["LA"] == (0.35, 0.36, 0.36) and k["SEA"][1] == 0.65
    assert WV.kalshi_pick(ms, "JAX", "DAL", "2026-12-27T18:00Z")["JAX"][0] == 0.64
    assert WV.kalshi_pick(ms, "HOU", "PHI", "") is None and WV._c(0.73) == "73¢" and WV._c(None) == "—"


def test_fpi_parse():
    j = {"predictives": [{"name": "fpi", "value": 1.22}, {"name": "fpirank", "value": 13.0}, {"name": "accomplishment"}],
         "efficiencies": [{"name": "offefficiencyrank", "value": 11.0}]}
    assert WV.fpi_parse(j) == {"fpi": 1.22, "fpirank": 13.0, "offefficiencyrank": 11.0}


def test_st_pass_table_ranks():
    T = WV.st_pass_table({"A": 2, "B": 4, "C": 0}, {"A": 3.0, "B": -2.0}, {"A": [10.0, 5], "B": [20.0, 5]})
    assert "C" not in T and T["A"]["st"] == 1.5 and T["A"]["st_rk"] == 1 and T["B"]["st_rk"] == 2
    assert T["B"]["poe"] == 4.0 and T["B"]["poe_rk"] == 1 and T["A"]["poe_rk"] == 2


def test_is_st_counts_field_goals():
    # 2026 pbp: 필드골은 special=1 · special_teams_play=0 (수집 세션 12/24 제보 — 931개가 빠져 HOU 순위가 12계단 달랐다)
    assert WV.is_st("1", "0") and WV.is_st("1", "1") and WV.is_st("0", "1") and not WV.is_st("0", "0") and not WV.is_st("", "")

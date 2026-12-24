"""수집이 빠진 주차 소급(2026-12-24 Paul 「nfl도 여태 미스한것들 다 소급적용해서 재점검」 — 12/07 뒤 14·15주차 수집·발행 없음).
  python backfill_gap.py --weeks 14-15
킥오프 전 판(다이제스트)이 없어 발행 예측은 만들지 않는다(지어내지 않는다). 마감 라인만으로 다시 만들 수 있는 것만 기록용으로 채운다:
  · 시장 예측 = predictions.backfill(DK 마감 → 없으면 nflverse 마감) · 모델 예측 = backfill_weeks.model_preds(그 주 전 경기만)
  · 각도 중 마감 라인·그 주 전 결과만으로 정해지는 것: A7 홈 언더독 +7 이상 → 홈 ATS · A8 접전 .750+ 팀 ML(그 주 전 경기만) · A9 12월~ 실외 Over
    grade 「각도 관찰 A?(소급)」 · id 끝 B — 전향 판정 표본(30픽·20픽)과 스프레드 픽(SP)에는 섞지 않는다(picks stats 가 따로 보여 준다).
  · 못 만드는 것(그때 자료가 없다): 발행 예측 · A6(개장 라인) · A11(당일 날씨) · A12(예상 선발 QB) · A13·A14·SP(그 주 부상 보고로 만든 육각형 값)."""
import argparse, os, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import nfl_pull as N        # noqa: E402
import picks as P           # noqa: E402
import predictions as PR    # noqa: E402
import backfill_weeks as BW  # noqa: E402

SUF = "(소급)"


def one_score_asof(week):
    acc = {}
    for g in N.rd(os.path.join(N.CACHE, "games.csv")):
        if g.get("season") != str(N.SEASON) or g.get("game_type") != "REG" or not g.get("result") or int(g["week"]) >= week:
            continue
        d = N.fnum(g["result"]) or 0
        if d == 0 or abs(d) > 8:
            continue
        for t, won in ((g["home_team"], d > 0), (g["away_team"], d < 0)):
            a_ = acc.setdefault(t, [0, 0]); a_[0] += won; a_[1] += 1
    return {t: (w / n, n) for t, (w, n) in acc.items() if n}


def angle_rows(week, L):
    one = one_score_asof(week); new = []
    for gk, x in L.items():
        a, h = gk.split("@"); hl, tot = x["hl"], x["tot"]
        base = {k: "" for k in P.HDR} | {"season": N.SEASON, "week": week, "game": gk, "status": "suggested"}
        if hl is not None and hl >= P.A7_LINE:
            new.append(base | {"id": f'{x["gid"]}:spread:A7B', "market": "spread", "side": f"{h} {hl:+g}", "line": f"{hl:+g}", "odds": "-110",
                               "grade": "각도 관찰 A7" + SUF, "note": f"소급 · 홈 {h} 언더독 {hl:+g} · {x['src']}"})
        for t, o_ in ((a, x["mla"]), (h, x["mlh"])):
            pct_, n1 = one.get(t, (0, 0))
            if n1 >= P.A8_MIN_GAMES and pct_ >= P.A8_PCT:
                new.append(base | {"id": f'{x["gid"]}:ml:A8B' + ("" if t == a else "h"), "market": "ml", "side": f"{t} ML", "odds": str(o_ or "+100"),
                                   "grade": "각도 관찰 A8" + SUF, "note": f"소급 · {t} 한 포제션 경기 {round(pct_ * n1)}-{n1 - round(pct_ * n1)}({100 * pct_:.0f}%) · {x['src']}"})
        if tot is not None and x["kick"][5:7] in ("12", "01") and x["roof"] in ("outdoors", "open"):
            new.append(base | {"id": f'{x["gid"]}:total:A9B', "market": "total", "side": f"Over {tot:g}", "line": f"{tot:g}", "odds": "-110",
                               "grade": "각도 관찰 A9" + SUF, "note": f"소급 · {x['kick'][:10]} 실외({x['roof']}) · 총점 {tot:g} · {x['src']}"})
    for r in new:
        BW.grade_row(r, L[r["game"]])
    return new


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--weeks", required=True)
    lo, _, hi = ap.parse_args().weeks.partition("-")
    keep = {r["id"]: r for r in P.rd(P.PICKS)}
    for wk in range(int(lo), int(hi or lo) + 1):
        L = BW.lines(wk)
        PR.backfill(wk)
        nm = BW.model_preds(wk, L)
        for rid in [k for k, v in keep.items() if int(v["week"]) == wk and v["grade"].endswith(SUF)]:
            del keep[rid]
        new = angle_rows(wk, L)
        for r in new:
            keep[r["id"]] = r
        by = {}
        for r in new:
            by.setdefault(r["grade"], []).append(r["result"])
        print(f"week {wk}: 경기 {len(L)} · 모델 예측 {nm} · 각도 소급 " + (" · ".join(f"{g} {v.count('W')}-{v.count('L')}" + (f"-{v.count('P')}" if v.count('P') else "") for g, v in by.items()) or "없음"))
    P.save(list(keep.values()))


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    main()

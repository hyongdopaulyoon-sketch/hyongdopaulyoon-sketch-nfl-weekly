"""주간 운용 진입점.
  python weekly.py                 현재 주차 전체(sources→digest) + picks suggest
  python weekly.py --week 5        지정 주차
  python weekly.py --grade 4       4주차 결과 받기 + 채점 + 성적
  python weekly.py --refresh       sources 강제 재수집(라인·부상·EPA 갱신) 후 전체
"""
import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def run(script, args):
    r = subprocess.run([sys.executable, os.path.join(HERE, script)] + args, cwd=HERE)
    if r.returncode:
        sys.exit(f"{script} 실패({r.returncode})")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--week", type=int)
    ap.add_argument("--grade", type=int, metavar="WEEK")
    ap.add_argument("--refresh", action="store_true")
    a = ap.parse_args()
    if a.grade:
        run("nfl_pull.py", ["--week", str(a.grade), "--phase", "results"])
        run("picks.py", ["grade", "--week", str(a.grade)])
        run("predictions.py", ["grade", "--week", str(a.grade)])
        run("predictions.py", ["report", "--week", str(a.grade)])   # 보고 순서(2026-10-05): ① 예측 적중(별점별) ② 실베팅 ③ 페이퍼
        run("picks.py", ["stats"])
        try:   # 🧱 바닥선 선수 프롭 채점(2026-12-24 · 값만 — 실패해도 채점 전체를 막지 않는다)
            subprocess.run([sys.executable, os.path.join(HERE, "props_floor.py"), "grade", "--week", str(a.grade)], cwd=HERE)
        except Exception:
            pass
        run("tracker_xlsx.py", [])          # 보기용 추적기 xlsx 재생성(정본은 picks.csv)
        run("nfl_board.py", ["--week", str(a.grade)])   # 채점 결과 반영한 보드(2026-10-04)
        return
    wk = ["--week", str(a.week)] if a.week else []
    fc = ["--force"] if a.refresh else []
    run("nfl_pull.py", wk + fc + ["--skip", "digest"])   # 다이제스트는 각도 기록 뒤(아래) — 2026-11-04
    if a.week:
        w = str(a.week)
    else:
        import json, urllib.request
        j = json.load(urllib.request.urlopen("https://site.api.espn.com/apis/site/v2/sports/football/nfl/scoreboard", timeout=20))
        w = str(j["week"]["number"])
    run("picks.py", ["suggest", "--week", w])
    run("picks.py", ["wind", "--week", w])            # 바람 15mph+ 언더 페이퍼(2026-10-01) — 경기 당일 판만
    run("picks.py", ["angles", "--week", w])          # 최근 3시즌 약한 꼴 2개 페이퍼(2026-10-04)
    run("nfl_pull.py", ["--week", w, "--phase", "digest"] + fc)   # 2026-11-04 Paul 「각도 — 발행문에 설명하도록」: 각도를 먼저 적어야 경기 절 🔎 관찰 각도 줄이 채워진다(전엔 첫 판 전 경기 「해당 없음」)
    run("predictions.py", ["record", "--week", w])     # 결과 예측 기록(2026-10-04 — 킥오프 지난 경기 동결)
    run("nfl_board.py", ["--week", w])                 # 보드 HTML(board/board-wNN.html) — Artifact 게시는 세션이 한다
    run("transmittal.py", ["--week", w])               # 남은 경기 전달문 + Google Drive 사본(2026-10-04 — 다운로드 없이 발행 세션이 Drive 로 읽음)


if __name__ == "__main__":
    main()

"""NFL 발행문 템플릿 생성(11판 ML 전용) — 전달문(다이제스트) 한 판에서 경기 블록을 만든다.
사용: python scripts/gen_pub.py <설정.py> <전달문.md> <출력 템플릿.md>   → 그 뒤 python scripts/nfl_fill.py <전달문.md> <템플릿.md> <출력.md>(전문판의 표 자리 채우기 · 간결판은 자리 없음)
설정.py 에 둘 것: ORDER(경기 목록) · PAN(판 시각 'HH:MM') · WEEK · RETRO(소급 발행 여부) · HEAD(파일 첫머리 글) · BLOCK_SUFFIX(경기 머리 끝 「(재발행 — … 바뀐 것: …)」 · 글 또는 {경기: 글, '*': 글})
  · ROSTER_FIRST(명단 첫 줄 · 글 또는 {경기: 글}) · SRC_TIME('MM-DD HH:MM') · CAND_TAIL · EXTRA({경기: [명단 끝 줄 …]}) · 선택: SHORT(간결판 · 기본 True) · NEWS({경기: 팀 소식 한 문장}) · ROSTER({경기: [손으로 쓴 명단 두 줄]}) · NEWINFO({경기: 새 정보 줄})
2026-12-26: 「NFL 재발행」 세션이 스크래치패드에서 쓰던 도구를 레포로 옮김(Paul 「진행해」 · 수정 세션). 같이 고친 것 — 명단 한 줄(roster_short):
  ① Doubtful 을 「주전급 결장」 수에 섞지 않고 따로 적는다  ② 스냅 표시가 없는 Out(최근 3경기 출전 없음)도 빠뜨리지 않는다  ③ 「다른 값」 줄에서 「최종 지정 = ESPN 기준(…)」 꼬리를 뺀다.
함수 시험은 tests/test_nfl.py(함수 정의만 떼어 실행 — 이 파일은 실행하면 바로 발행문을 만든다).
"""
import os, re, sys

CFG = {}
exec(open(sys.argv[1], encoding='utf-8').read(), CFG)
SRC, OUT = sys.argv[2], sys.argv[3]
ORDER, PAN, RETRO = CFG['ORDER'], CFG['PAN'], CFG['RETRO']
EXTRA = CFG.get('EXTRA', {})
DAY = {'Fri': '금', 'Sun': '일', 'Mon': '월', 'Thu': '목', 'Sat': '토', 'Wed': '수', 'Tue': '화'}
lines = open(SRC, encoding='utf-8').read().split('\n')

def section(key):
    s = next(i for i, l in enumerate(lines) if l.startswith('## ' + key + ' '))
    e = next((i for i in range(s + 1, len(lines)) if lines[i].startswith('## ')), len(lines))
    return lines[s:e]

def get(sec, prefix):
    return next((l for l in sec if l.startswith(prefix)), None)

def table_after(sec, marker, n=1):
    i = next(k for k, l in enumerate(sec) if marker in l)
    out, cur = [], []
    for l in sec[i + 1:]:
        if l.startswith('|'):
            cur.append(l)
        elif cur:
            out.append(cur); cur = []
            if len(out) == n:
                break
    if cur and len(out) < n:
        out.append(cur)
    return [[[c.strip() for c in r.strip('|').split('|')] for r in t[2:]] for t in out]

def clean(s):
    s = s.replace('🏥 줄', '결장 명단 줄').replace(' ⚠️ 백업 QB', ' · 백업 QB').replace('**', '')
    s = s.replace(' — 발행 세션 웹 확인 필수', '').replace('발행 세션이 웹 확인', '웹 확인 대상')
    s = re.sub(r'[\U0001F300-\U0001FAFF\u2600-\u2604\u2606-\u27BF\uFE0F\u24D8\u200D]', '', s)
    s = s.replace('〔직접 서술 — 값만, 단정 금지〕', '')
    return re.sub(r'  +', ' ', s).strip().rstrip('·').strip()

def backup_text(sec, qb_only=False):
    """다이제스트 「🧾 백업·대체 선수 기록」 ↳ 줄 → 한두 문장(값만)."""
    i = next((k for k, l in enumerate(sec) if l.startswith('- 🧾 백업·대체 선수 기록')), None)
    if i is None or '해당 없음' in sec[i] or '계산 실패' in sec[i]:
        return ''
    sub = []
    for l in sec[i + 1:]:
        if not l.startswith('    ↳ '):
            break
        sub.append(l[6:].strip())
    out, col = [], {}
    for s in sub:
        m = re.match(r'(.+?) 대학\(ESPN\): (\d{4}) (\S+) (\d+/\d+)\([^)]*\) ([\d,]+)야드 · .*?색 (\d+)', s)
        if m:
            col[m.group(1)] = f'대학({m.group(3)} {m.group(2)}) {m.group(4)} · {m.group(5)}야드 · 색 {m.group(6)}'
    for s in sub:
        m = re.match(r'(\S+) QB (.+?)\(예상 선발[^)]*\): 주로 던진 (\d+)경기 팀 (\d+승 \d+패) · 평균 ([\d.]+)점 · .*?색 (\d+)번\(([\d.]+%)\)', s)
        if m:
            t, nm = m.group(1), m.group(2)
            txt = f'{t} 선발 {sur(nm)} 는 주로 던진 {m.group(3)}경기에서 팀 {m.group(4)}·평균 {m.group(5)}점, 색을 드롭백의 {m.group(7)} 당했다.'
            if nm in col:
                txt += f' {col[nm]}.'
            out.append(txt)
            continue
        m = re.match(r'(\S+) QB (.+?)\(예상 선발[^)]*\): (.*)', s)
        if m and '주로 던진' not in s:
            out.append(f'{m.group(1)} 선발 {m.group(2).split()[-1]}: {m.group(3).split(" · 최근")[0]}.')
            continue
        if qb_only:
            continue
        m = re.match(r'(\S+) (RB|WR|TE) (.+?)\(뎁스 (\d+)번 · 올해 (캐리|타깃) (\d+)(?: · 같은 자리 결장: ([^)]*))?\): 2017~ 통산 (\S+ \d+) · (\S+ [\d.]+야드)', s)
        if m:
            why = f'{m.group(7)} 결장 · ' if m.group(7) else ''
            out.append(f'{m.group(1)} {m.group(2)} {m.group(3).split()[-1]}({why}뎁스 {m.group(4)}번 · 올해 {m.group(5)} {m.group(6)}) 통산 {m.group(8)} · {m.group(9)}.')
    return ' '.join(out)

BAD = ('해당 없음', '값 없음', '시장 없음', '계산 실패', '수집 실패')

def _wline(sec, prefix):
    l = get(sec, prefix)
    if not l or any(b in l.split('):', 1)[-1][:40] or b in l[:60] for b in BAD):
        return None
    return l.split('): ', 1)[1] if '): ' in l else None

def news_raw(sec):
    i = next((k for k, l in enumerate(sec) if l.startswith('- 📰 팀 소식')), None)
    if i is None:
        return []
    out = []
    for l in sec[i + 1:]:
        if not l.startswith('    ↳ '):
            break
        if not any(b in l for b in BAD):
            out.append(l.strip())
    return out

def kalshi_text(sec):
    v = _wline(sec, '- 💱 Kalshi 승패 가격')
    m = v and re.match(r'(\w+) 매수 (\d+)¢.*? / (\w+) 매수 (\d+)¢', v)
    if not m:
        return ''
    return f'Kalshi 승패 가격은 {m.group(1)} 사는 값 {m.group(2)}센트 / {m.group(3)} {m.group(4)}센트입니다(수수료 미반영 · 값만).'

def fpi_text(sec):
    v = _wline(sec, '- 🧮 ESPN 전력 지수 FPI')
    if not v:
        return ''
    m = re.search(r'경기 승률 (\w+) ([\d.]+)% / (\w+) ([\d.]+)%', v)
    f = re.search(r'FPI (\w+) ([+-][\d.]+)\((\S+?)\) / (\w+) ([+-][\d.]+)\((\S+?)\)', v)
    if m:
        a, pa, h, ph = m.groups()
        t, p = (a, pa) if float(pa) >= float(ph) else (h, ph)
        s = f'ESPN 자체 모델(FPI)은 {t} {p}% 입니다'
    elif f:
        s = 'ESPN 자체 모델(FPI)은 경기 승률 값이 없습니다'
    else:
        return ''
    if f:
        s += f'(팀 FPI {f.group(1)} {f.group(2)}·{f.group(3)} / {f.group(4)} {f.group(5)}·{f.group(6)})'
    return s + '(값만 — 우리 확률을 바꾸는 근거 아님).'

def wide_comp(sec):
    v = _wline(sec, '- 📐 스페셜팀·패스 성향')
    out = []
    if not v:
        return out
    s = re.search(r'스페셜팀 EPA/경기 (\w+) ([+-][\d.]+\(\d+위\)) / (\w+) ([+-][\d.]+\(\d+위\))', v)
    p = re.search(r'기대 대비 패스 비율 (\w+) ([+-][\d.]+%p\(\d+위\)) / (\w+) ([+-][\d.]+%p\(\d+위\))', v)
    if s:
        out.append(f'  - 스페셜팀(경기당 기대 점수 · 킥오프·펀트·필드골): {s.group(1)} {s.group(2)} vs {s.group(3)} {s.group(4)} — 값만')
    if p:
        out.append(f'  - 패스 성향(다운·거리·점수로 예상한 것보다 패스를 더 고르는 정도): {p.group(1)} {p.group(2)} vs {p.group(3)} {p.group(4)} — 성향일 뿐 좋고 나쁨 아님')
    return out

def short_val(v):
    return re.sub(r' · (\d+)위\([^)]*\)', r'(\1위)', v)

def tsplit(t):
    out, d, cur = [], 0, ''
    for k, ch in enumerate(t):
        d += ch == '('; d -= ch == ')'
        if d == 0 and t[k:k + 3] == ' · ':
            out.append(cur); cur = ''; continue
        cur += ch
    out.append(cur)
    return [x.strip(' ·') for x in out if x.strip(' ·')]

SHORT = CFG.get('SHORT', True)   # 2026-12-24 Paul 「이대로 진행해」 — 간결판(결론과 이유 · 표·세부 값은 보드)

def sur(n):
    w = n.split()
    if len(w) > 1 and w[-1].rstrip('.') in ('Jr', 'Sr', 'II', 'III', 'IV', 'V'):
        w = w[:-1]
    k = len(w) - 1
    while k > 1 and w[k - 1].lower().rstrip('.') in ('van', 'von', 'de', 'den', 'der', 'del', 'la', 'le', 'da', 'di', 'du', 'st'):
        k -= 1
    return ' '.join(w[k:])

def _items(seg):
    """「A(DT · ★스냅 73%) · B(RB · 스냅 45% · IR)」 → [(이름, 포지션, ★, 스냅)]"""
    out = []
    for m in re.finditer(r"([A-Z][\w.'’\- ]+?)\(([A-Z/]+)((?:[^()]|\([^()]*\))*)\)", seg):
        sn = re.search(r'스냅 (\d+)%', m.group(3))
        out.append((m.group(1).strip(), m.group(2), '★' in m.group(3), int(sn.group(1)) if sn else None))
    return out

def _bal(txt, key):
    m = re.search(key + r' (\d+)\(', txt)
    if not m:
        return ''
    i = m.end(); d = 1; j = i
    while j < len(txt) and d:
        d += txt[j] == '('; d -= txt[j] == ')'; j += 1
    return txt[i:j - 1]

def roster_short(t, txt, hosp=''):
    qm = re.search(r'예상 QB (.*?)\(시즌 주전 ([^)]*)\)', txt)
    qb = qm.group(1) if qm else '?'
    if '백업 QB 선발' in txt:
        om = re.search(r'백업 QB 선발 — (.+?) 대신', txt)
        o2 = re.search(r'백업 QB 선발 — (.+?) 보고 Out', txt)
        why = (om.group(1) + ' 대신') if om else ((o2.group(1) + ' Out') if o2 else '주전 결장')
        gs = re.search(r'올해 이 팀에서 선발 (\d+)경기', txt)
        s = f'{t}: QB {qb}(백업 — {why}' + (f' · 올해 선발 {gs.group(1)}경기' if gs else '') + ').'
    elif 'QB 교체 정착' in txt:
        cm = re.search(r'시즌 드롭백 최다 (\S+?)\(결장 아님\).*?최근 (\d+)경기 연속 선발', txt)
        s = f'{t}: QB {qb}(' + (f'최근 {cm.group(2)}경기 연속 선발 · 시즌 드롭백 최다 {cm.group(1)} 는 결장 아님' if cm else '교체 정착') + ').'
    else:
        s = f'{t}: QB {qb}(주전).'
    qp = re.search(r'QB 연습 (.+?) (DNP|Limited)', txt)
    if qp:
        s += f' QB 연습 보고: {qp.group(1)} {"불참" if qp.group(2) == "DNP" else "제한"}.'
    parts = {}
    for seg in re.split(r' — ', txt):
        m = re.match(r'(Out|Doubtful|Questionable): (.*)', seg)
        if m:
            parts[m.group(1)] = _items(m.group(2))
    od = parts.get('Out', [])                                   # 2026-12-26: Doubtful 은 결장 수에 섞지 않는다(아래 따로)
    stars = [f'{sur(n)}({p})' for n, p, s_, sn in od if s_]
    other = [f'{sur(n)}({p})' for n, p, s_, sn in od if not s_ and sn is not None and sn >= 40]
    nosnap = [f'{sur(n)}({p})' for n, p, s_, sn in od if not s_ and sn is None]   # 스냅 표시 없는 Out = 최근 3경기 출전 없음(장기 결장 등)
    low = [f'{sur(n)}({p})' for n, p, s_, sn in od if not s_ and sn is not None and sn < 40]   # 2026-12-26 발행 세션 값 보고: 스냅 40% 미만 Out·IR 도 빠뜨리지 않는다(손 ROSTER 줄로 채우던 것)
    pre = '최종 지정 미발표' in txt
    nor = '부상 보고 아직 없음' in txt
    if pre or nor:
        if pre:
            dnp, lim = _items(_bal(txt, 'DNP')), _items(_bal(txt, 'Limited'))
            sd = [f'{sur(n)}({p})' for n, p, s_, sn in dnp if s_]
            sl = [f'{sur(n)}({p})' for n, p, s_, sn in lim if s_]
            s += ' 최종 지정 전(연습 보고 기준). 주전급 연습 불참' + (': ' + ' · '.join(sd) if sd else ' 없음') + '.'
            if sl:
                s += f' 주전급 연습 제한: {" · ".join(sl)}.'
        else:
            s += ' 이번 주 부상 보고 전.'
        if stars or other:
            s += f' 이미 결장(부상자 명단 등): {" · ".join(stars + other)}.'
    else:
        s += f' 주전급 결장 {len(stars)}명' + (' — ' + ' · '.join(stars) if stars else '') + '.'
        if other:
            s += f' 그 밖 Out(스냅 40%+): {" · ".join(other)}.'
        if low:
            s += f' 그 밖 Out(스냅 40% 미만): {" · ".join(low)}.'
        if nosnap:
            s += f' 그 밖 Out(최근 3경기 출전 없음): {" · ".join(nosnap)}.'
    em = re.search(r'ESPN 명단에만 Out \d+: (.*?)\(주간', txt)
    act = set(re.findall(r"([A-Z][\w.'’\- ]+?)\((?:Q|D) → Active", hosp or ''))
    seg = re.search(rf'(?:^|/ ){t} Out \d+ — (.*?)(?= / [A-Z]{{2,3}} Out \d+ —| · 주중 Q/D| · ★주전 결장|$)', (hosp or '').split('): ', 1)[-1])
    hc = [f'{sur(n.strip())}({p})' for n, p in re.findall(r"([A-Z][\w.'’\- ]+?)\(([A-Z/]+)[^()]*건강 제외", seg.group(1))] if seg else []
    q = [f'{n}({p}' + (' · 주전급' if s_ else '') + ')' for n, p, s_, sn in parts.get('Questionable', []) if n not in act]
    actl = [f'{n}({p})' for n, p, s_, sn in parts.get('Questionable', []) + parts.get('Doubtful', []) if n in act]
    hcn = {x.split('(')[0] for x in hc}
    eo = [sur(x.strip()) for x in em.group(1).split(' · ')] if em else []
    eo = [x for x in eo if x not in hcn]
    if eo:
        s += f' ESPN 명단 Out: {" · ".join(eo)}.'
    if hc:
        s += f' 건강 제외 {" · ".join(hc)}.'
    if actl:
        s += f' 공식 명단 Active(주중 Questionable): {"·".join(actl)}.'
    dq = [f'{n}({p}' + (' · 주전급' if s_ else '') + ')' for n, p, s_, sn in parts.get('Doubtful', []) if n not in act]
    if dq:
        s += f' Doubtful {"·".join(dq)}.'
    if q:
        s += f' Questionable {"·".join(q)}.'
    return s

def topsplit(t, sep):
    out, d, cur, k = [], 0, '', 0
    while k < len(t):
        ch = t[k]; d += ch == '('; d -= ch == ')'
        if d == 0 and t.startswith(sep, k):
            out.append(cur); cur = ''; k += len(sep); continue
        cur += ch; k += 1
    out.append(cur)
    return out

def spk_short(spk):
    m = re.match(r'없음\(조건 상충 — (.*)\)', spk.split(' · 조건부')[0])
    if m:
        sides = []
        for p in topsplit(m.group(1), ' vs '):
            pm_ = re.match(r'(\w+ [+-][\d.]+) 쪽 ([^(]+)', p.strip())
            if pm_:
                sides.append(f'{pm_.group(2).strip()}은 {pm_.group(1)} 쪽')
        return '없음(조건 상충 — ' + ', '.join(sides) + ' · 기록용)'
    if spk.startswith('없음'):
        return spk.split(' · 조건부')[0]
    head = spk.split(' — ')[0]
    rest = spk[len(head):].split(' · 조건부')[0]
    names = re.findall(r'(?:— | vs | · )([가-힣 ]+?)\(', rest)
    return head + (f' — {"·".join(dict.fromkeys(n.strip() for n in names))}' if names else '') + ' · 기록용(돈 아님 · 이길 팀 판단과 무관)'

def tr_short(tr):
    out = []
    for p in tr.split(' / '):
        m = re.match(r'(\w+) — (전적 [\d-]+) · (우리가 승자로 예측 [\d-]+(?:\([^)]*\))?)', p.strip())   # 괄호 = 시장 기대 승수(2026-12-28 Paul 「둘 다 이대로 진행해」 · 값만 · 옛 전달문엔 없음)
        out.append(f'{m.group(1)} {m.group(2)} · {m.group(3)}' if m else p.strip())
    return ' / '.join(out)

def comp_short(A, H, st, sec):
    side = {A: [], H: []}; small = []
    for r in st:
        if len(r) < 5 or r[0].startswith(('QB', '키커', '주요 선수', '턴오버')):
            continue
        g = r[4].split(' · ')[0]
        wm = re.search(r'(\w+) 쪽', r[4])
        if g == '중대' and wm and wm.group(1) in side:
            base, _, unit = r[0].partition('(')
            unit = unit.rstrip(')')
            va, vb = short_val(r[1]), short_val(r[2])
            if '%' in va.split('(')[0]:
                vv = f"{A} {va.split('(')[0]} vs {H} {vb.split('(')[0]}"
            else:
                ra, rb = re.search(r'\((\d+위)\)', va), re.search(r'\((\d+위)\)', vb)
                vv = f'{A} {ra.group(1)} vs {H} {rb.group(1)}' if ra and rb else f'{A} {va} vs {H} {vb}'
            side[wm.group(1)].append(f'{base}({unit + " " if unit else ""}{vv})')
        elif g == '경미':
            small.append(r[0].split('(')[0])
    s = ' '.join(f'{t} 가 {"·".join(v)} 앞섬.' for t, v in side.items() if v) or '큰 차이 나는 항목 없음.'
    if small:
        s += f' {"·".join(small)} 차이는 작음.'
    v = _wline(sec, '- 📐 스페셜팀·패스 성향')
    sm = v and re.search(r'스페셜팀 EPA/경기 (\w+) ([+-][\d.]+)\((\d+)위\) / (\w+) ([+-][\d.]+)\((\d+)위\)', v)
    if False and sm:   # 12/24 Paul 승인: 스페셜팀·패스 성향은 발행문에 넣지 않음(보드에만 · 문턱 없음)
        s += f' 스페셜팀 경기당 기대 점수 {sm.group(1)} {sm.group(2)}({sm.group(3)}위) vs {sm.group(4)} {sm.group(5)}({sm.group(6)}위)(값만).'
    return s

def axis_text(sec):
    """「- 축 비교」 줄 + 표(축 | 두 팀 | 어느 쪽) — 다이제스트 🧭 블록 값 그대로. 2026-12-28 Paul 「NFL 축 이대로 진행해」 · 값만(확률·★·판단 근거 아님) · 블록이 없는 옛 판이면 빈 글."""
    i = next((k for k, l in enumerate(sec) if l.startswith('- 🧭')), None)
    if i is None:
        return ''
    blk = [sec[i]]
    for l in sec[i + 1:]:
        if l.startswith(('- ', '## ')):
            break
        blk.append(l)
    rows_ = [[c.strip() for c in l.strip('|').split('|')] for l in blk if l.startswith('|')]
    if len(rows_) < 3 or rows_[0][0] != '축' or '**: ' not in blk[0]:
        print(f'[알림] 축 비교 값 없음: {blk[0][:80]}')
        return '- 축 비교: 없음(다이제스트에서 계산되지 않음).\n'
    out_ = '- 축 비교(값만): ' + clean(blk[0].split('**: ', 1)[1]) + '.'
    loss = next((l.split('결장으로 깎인 축: ', 1)[1] for l in blk if '결장으로 깎인 축: ' in l), '')
    loss = loss.split(' · 빠지는 공격 라인')[0].strip()
    if loss and loss != '없음':
        out_ += f' 결장으로 깎인 축: {clean(loss)}.'
    pick = lambda r: f'| {r[0]} | {r[2]} | {r[3]} | {r[4]} |'
    return out_ + '\n\n' + '\n'.join([pick(rows_[0]), '|---|---|---|---|'] + [pick(r) for r in rows_[2:]]) + '\n\n'

def axis_note(ls):
    """축 비교의 과거 검정 한 토막 — 다이제스트 🧭 「읽는 법」 줄 값(「역사 … 축 쪽 팀은 n승 n패 — 시장 기대보다 ±x%p … 판정 「…」」)."""
    m = next((m for l in ls if '축 쪽 팀은' in l for m in [re.search(r'축과 시장이 5%p 넘게 어긋난 (\d+)경기에서 축 쪽 팀은 (\d+승 \d+패) — 시장 기대보다 ([+-][\d.]+%p).*?판정 「([^」]+)」', l)] if m), None)
    return f' · 과거 검정: 축과 시장이 5%p 넘게 어긋난 {m.group(1)}경기에서 축 쪽 팀 {m.group(2)}, 시장 기대보다 {m.group(3)} — {m.group(4)}' if m else ''

def players_short(pm, kick):
    s = ''
    q = re.match(r'(\w+) (\S+) \(예상 선발\) EPA (\d+/\d+위)[^ ]* vs (\w+) (\S+) \(예상 선발\) EPA (\d+/\d+위)', pm.group(1)) if pm else None
    if q:
        s += f'QB 효율 {q.group(1)} {q.group(2).split(".")[-1]} {q.group(3)} vs {q.group(4)} {q.group(5).split(".")[-1]} {q.group(6)}.'
    elif pm:
        s += f'QB {pm.group(1)}.'
    if kick:
        k = [re.match(r"(.+?) FG ([\d.]+%)", x) for x in kick]
        if all(k):
            s += f' 키커 {k[0].group(1).split()[-1]} FG {k[0].group(2)} vs {k[1].group(1).split()[-1]} {k[1].group(2)}.'
    return s.strip() or '값 없음'

def props_text(sec):
    """다이제스트 「🧱 바닥선 선수 프롭」 ↳ 확실 줄 → 한 줄(값만). Kalshi 꼬리는 그 라인이 우리 바닥선 이하일 때만."""
    i = next((k for k, l in enumerate(sec) if l.startswith('- 🧱 바닥선 선수 프롭')), None)
    if i is None or any(b in sec[i] for b in BAD + ('싣는 항목 없음',)):
        return ''
    import math
    pc = [float(x) for x in re.findall(r'([\d.]+)%', sec[i].split('적중', 1)[-1].split('러싱 야드')[0])]
    rate = f'{math.floor(min(pc))}~{math.ceil(max(pc))}%' if pc else '95% 이상'
    sure = next((l for l in sec[i + 1:i + 4] if l.startswith('    ↳ 확실: ')), None)
    if not sure:
        return ''
    mk = {}
    ml = next((l for l in sec[i + 1:i + 5] if l.startswith('    ↳ 시장 라인')), None)
    s0 = re.search(r' — (?:Polymarket US|Kalshi) [\d.]+ 이상 예 ', ml) if ml else None
    if s0:   # 2026-12-28 보드 세션 제보: Polymarket 첫 라인만 적어 더 가까운 Kalshi 라인을 놓쳤다 → 두 곳의 라인을 다 모아 바닥선에 가장 가까운 것
        for it in ml[ml.rfind('): ', 0, s0.start()) + 3:].split(' | '):
            pm_ = re.match(r'(.+?) (패스 시도|패스 성공|러시 시도|패싱 야드|리셉션) — (.*)$', it.strip())
            for book in (pm_.group(3).split(' / ') if pm_ else []):
                bn = re.match(r'(Polymarket US|Kalshi) ', book)
                if bn:
                    mk.setdefault((pm_.group(1), pm_.group(2)), []).extend((bn.group(1),) + g for g in re.findall(r'([\d.]+) 이상 예 ([\d~]+센트)\((\d+/\d+)\)', book))
    out, last = [], None
    for it in sure[len('    ↳ 확실: '):].split(' | '):
        m = re.match(r"(.+?)\(([A-Z]+)\) (.+?) ([\d.]+) 이상\((.*)\)$", it.strip())
        if not m:
            continue
        nm, pos, item, line, det = m.groups()
        txt = f'{item} {line} 이상'
        k = re.search(r'Kalshi 최저 라인 ([\d.]+) 이상 예 ([\d~]+센트)', det)
        if mk.get((nm, item)):
            bk_, ln_, pr_, hit_ = min(mk[(nm, item)], key=lambda x: abs(float(x[1]) - float(line)))   # 같은 거리면 Polymarket US 먼저
            txt += f'({bk_} {ln_} 이상 예 {pr_} · 넘긴 횟수 {hit_})'
        elif k and float(k.group(1)) <= float(line):
            txt += f'(Kalshi {k.group(1)} 이상 예 {k.group(2)})'
        who = sur(nm)
        out.append(txt if who == last else f'{who} {txt}')
        last = who
    if not out:
        return ''
    tail = ' — 괄호는 가장 가까운 시장 라인 값(추천 아님 · 넘긴 횟수 = 최근 12경기)' if mk else ''
    return f'(값만 · 최근 12경기 최저값의 75% · 과거 같은 식 {rate} 적중 · 예측·판단 근거 아님{tail}): ' + ' · '.join(out)

def short_block(key, A, H, day, pt, W, P, ST, nv, sp, tot, mlA, mlH, judge, tr, spk, inj, h2h, st, pm, kick, sec,
                rules, mlsame, mlo, tto, dmT, dmP, dm, ctx, rk, jl):
    var, conflict, desc_only = [], [], []
    if rules and '풀어 쓴다): ' in rules:   # 2026-12-27(발행 세션 제보 · TEN@LV): 「걸린 관찰 각도·규칙 없음」 줄엔 이 토막이 없어 ValueError 로 멈췄다
        body = rules[rules.index('풀어 쓴다): ') + len('풀어 쓴다): '):]
        for ent in body.split(' / '):
            cm = re.match(r'(.*?)\((\w\d+)\) — (.*?) · 이 경기 (.*?)(?: · 지금 성적 (올해 [\d-]+)[^·]*)?(?: · (.*))?$', ent)
            if not cm:
                var.append('  - ' + clean(ent) + '.'); continue
            nm, code, desc, side, rec_, rest = cm.groups()
            head = f'{nm}({code} — {desc}' + (f' · 지금 성적 {rec_}' if rec_ else '') + ')'
            if code in ('A4', 'A5', 'A8'):
                if side.split()[0] == W:
                    var.append(f'  - {head}이 {side} 쪽입니다. 예측 승자({W})와 같은 쪽' + ('이지만 소급 발행이라 관심 판단을 남기지 않습니다.' if RETRO else '이라 소액 관심 근거입니다(페이퍼).'))
                else:
                    var.append(f'  - {head}이 {side} 쪽입니다. 예측 승자({W})의 반대쪽이라 판단 근거로 쓰지 않습니다.')
            elif code in ('A6', 'A7', 'A13'):
                conflict.append(f'{head}은 {side}')
            elif code.startswith('A'):
                desc_only.append(f'{nm}({code}' + (f' · {rec_}' if rec_ else '') + f') {side}')
            elif code == 'N4':
                tms = sorted(set(re.findall(r'\b([A-Z]{2,3}): 백업', side)))
                var.append('  - 백업 QB 감점(N4 — 주전이 아닌 QB 면 모델에서 4.5점 뺌)이 ' + ('·'.join(tms) or clean(side).split(':')[0]) + ' 에 걸림 · 발행 확률은 시장 값 그대로.')
            else:
                var.append(f'  - {head}: 이 경기 {clean(side)}' + (f' · {clean(rest)}' if rest else '') + '.')
    if conflict and not spk:
        var.insert(0, '  - 스프레드 관찰(관찰 기록만 · 판단 근거 아님): ' + ', '.join(conflict) + '.')
    elif conflict:
        lead = ('스프레드 관찰이 서로 반대쪽이라 스프레드 픽이 없음: ' if spk.startswith('없음') else '위 스프레드 픽의 사유: ')
        var.insert(0, '  - ' + lead + ', '.join(conflict) + '. 이길 팀 판단과는 무관.')
    if desc_only:
        var.append('  - 서술 전용 관찰(판단 근거 아님): ' + ' / '.join(desc_only) + '.')
    other = []
    if mlo and tto:
        other.append(f'훨씬 앞서 걸린 것으로 보이는 개장값 대비 ML {mlo.group(1)} {mlo.group(2)} → {mlo.group(3)} · 총점 {tto.group(1)} → {tto.group(2)}')
    km = re.search(r'Kalshi 승패 가격은 (.*?)입니다', kalshi_text(sec) or '')
    if km:
        other.append(f'Kalshi {km.group(1).replace(" 사는 값", "")}(수수료 미반영)')
    other.append(f'우리 드라이브 모델 {dmT} {dmP}%' + (' (시장과 엇갈림)' if '엇갈' in dm else ''))
    fm = re.search(r'ESPN 자체 모델\(FPI\)은 (\w+ [\d.]+%)', fpi_text(sec) or '')
    if fm:
        other.append(f'ESPN 자체 모델 {fm.group(1)}')
    if ctx:
        other.append(clean(ctx[len('- 맥락(값만 — N5): '):]))
    if rk and '자동 항목 없음' not in rk:
        other.append(rk)
    var.append('  - 다른 값(값만 — 발행 확률은 시장 그대로): ' + ' · '.join(other) + '.')
    ros = [f'  - {x}' for x in CFG['ROSTER'][key]] if key in CFG.get('ROSTER', {}) else [f'  - {roster_short(A, inj[A], get(sec, "- 🏥"))}', f'  - {roster_short(H, inj[H], get(sec, "- 🏥"))}']
    bk = backup_text(sec, qb_only=True)
    if bk:
        ros.append(f'  - 백업 기록(값만): {bk}')
    nw = CFG.get('NEWS', {}).get(key)
    if nw:
        ros.append(f'  - 팀 소식(값만): {nw}')
    elif news_raw(sec):
        print(f'[알림] {key} 팀 소식 항목 있음 — 부상 줄에 없는 내용이면 설정 NEWS 에 한 문장:\n' + '\n'.join(news_raw(sec)))
    ros += [f'  - {x}' for x in EXTRA.get(key, [])]
    rf = CFG['ROSTER_FIRST']
    rf = rf.get(key, rf.get('*', '')) if isinstance(rf, dict) else rf
    ros.append(f'  - {rf} · 출처 ESPN 부상 보고(다이제스트 {CFG["SRC_TIME"]}판)')
    newl = CFG.get('NEWINFO', {}).get(key, '없음')
    return f'''🏈 {key} · 킥오프 {day} {pt} PT · 판 {PAN}{_bs(key)}
- 예측: 승자 {W} {P}% {ST} · 근거 시장 그대로({nv}% · 비슷)
- 시장: 스프레드 홈 {sp} · 총점 {tot} · ML {A} {mlA} / {H} {mlH}
- 판단: {judge}
- 팀별 기록: {tr_short(tr)}
{f'- 스프레드 픽: {spk_short(spk)}' + chr(10) if spk else ''}- 새 정보: {newl}
- 명단:
''' + '\n'.join(ros) + f'''
- 맞대결: {h2h}
{axis_text(sec)}- 팀 비교: {comp_short(A, H, st, sec)}
- 선수 비교: {players_short(pm, kick)}
'''+ (f'- 선수 프롭{pp}\n' if (pp := props_text(sec)) else '') + f'''- 선수 표: 보드에 실림(값만 · 이 경기 칸).
- 수비 표: 보드에 실림(값만 · 이 경기 칸).
- 변수:
''' + '\n'.join(var) + '\n' + jl + '\n'

def _bs(key):
    b = CFG['BLOCK_SUFFIX']
    return b.get(key, b.get('*', '')) if isinstance(b, dict) else b

blocks, rows, recs = [], [], []
for key in ORDER:
    A, H = key.split('@')
    sec = section(key)
    hm = re.match(r'## \S+\s+(\w{3}) .*?\((\d+:\d+) PT\).*? · (\S+) ([\d-]+) / (\S+) ([\d-]+)', sec[0])
    day, pt, recA, recH = DAY[hm.group(1)], hm.group(2), hm.group(4), hm.group(6)
    pr = get(sec, '- 🔮')
    W, P, ST = re.search(r'이길 팀 \*\*(\w+) (\d+)% (★+)\*\*', pr).groups()
    dm = next(l for l in sec if '우리 드라이브 모델' in l)
    dmT, dmP = re.search(r'→ (\w+) (\d+)%', dm).groups()
    mk = get(sec, '- 시장(Draft Kings):')
    sp, tot, mlA, mlH = re.search(r'스프레드 홈 (\S+) · 총점 (\S+) · ML \w+ (\S+) / \w+ (\S+)', mk).groups()
    if sp[0] not in '+-' and sp not in ('0', '0.0', 'PK'):
        sp = '+' + sp
    mlW = mlA if W == A else mlH
    nvl = next(l for l in sec if '무비그 확률' in l)
    nv = dict((t, float(p)) for t, p in re.findall(r'(\w+) ([\d.]+)%', nvl.split('승리')[1]))[W]
    assert abs(nv - int(P)) <= 1.0, (key, nv, P)
    bel = next(l for l in sec if '손익분기(' in l)
    be = re.search(W + r' ML ([\d.]+)%', bel).group(1)
    bpl = next((l for l in sec if '쪽별 더 좋은 가격' in l), '')
    bp = re.search(W + r' ML: ([^·]+)', bpl)
    bp = bp.group(1).strip() if bp else f'DK {mlW}'
    om = next(l for l in sec if '개장 → 지금' in l)
    mlo = re.search(r'ML (\w+) (\S+) → (\S+)', om)
    tto = re.search(r'총점 ([\d.]+)\([^)]*\) → ([\d.]+)', om)
    inj = {t: clean(get(sec, f'- 부상·QB {t}: ')[len(f'- 부상·QB {t}: '):]) for t in (A, H)}
    hosp = get(sec, '- 🏥')
    concl = get(sec, '- 📌')
    sm = re.search(r'★주전 결장(?:\([^)]*\))? (\w+) (\d+) / (\w+) (\d+)', hosp) or re.search(r'★주전 결장 (\w+) (\d+) / (\w+) (\d+)', concl) or re.search(r'★주전 Out/Doubtful (\w+) (\d+)명 / (\w+) (\d+)명', concl)
    star = f'결장은 {sm.group(1)} {sm.group(2)} · {sm.group(3)} {sm.group(4)} 입니다(결장 명단 기준 — ESPN 명단 Out ∪ 주간 보고 Out)'
    pm_ = re.search(r'★주전 연습 불참\([^)]*\) (\w+) (\d+)명 / (\w+) (\d+)명', concl)
    if pm_:
        star += f'. 최종 지정 전 연습 보고로 ★주전 연습 불참은 {pm_.group(1)} {pm_.group(2)} · {pm_.group(3)} {pm_.group(4)} 명입니다'
    cand = re.search(r'새 정보 후보\([^)]*\): (.*?) · 관찰 각도', concl)
    cand = cand.group(1) if cand else '없음'
    spk = get(sec, '- 📏 스프레드 픽:')
    spk = clean(spk[len('- 📏 스프레드 픽:'):]) if spk else None   # 2026-12-27 Paul 「중단하자」: 📏 줄이 없는 경기(12/27 뒤 킥오프)는 스프레드 픽 줄 자체를 쓰지 않는다
    tr = get(sec, '- 📒 팀별 기록')
    tr = tr[tr.index('): ') + 3:]
    tt = table_after(sec, '🏟️ **팀 비교')[0]
    r25 = next(r for r in tt if r[0].startswith('작년 성적'))
    y25 = [re.search(r'(\d+-\d+(?:-\d+)?)\(', c).group(1) for c in r25[1:3]]
    st = table_after(sec, '📊 **스탯 비교')[0]
    rank = {'중대': 0, '경미': 1, '근접': 2}
    comp, kick = [], None
    for r in st:
        if r[0].startswith('키커'):
            kick = (r[1].split(' · 50야드')[0], r[2].split(' · 50야드')[0])
        g = r[4].split(' · ')[0] if len(r) > 4 else ''
        if g in rank:
            ln = f'  - {r[0]}: {A} {short_val(r[1])} vs {H} {short_val(r[2])} — {r[4]} · 작년 {r[5]}'
            if '턴오버' in r[0]:
                ln += ' · 운 지표라 근거 아님'
            comp.append((rank[g], ln))
    comp = [c[1] for c in sorted(comp, key=lambda c: c[0])][:7]
    comp += wide_comp(sec)
    pm = re.search(r'선수 핵심: QB (.*?) · 타깃 1위 (.*?) · 캐리 1위 (.*?) · ★주전', concl)
    hex_l = get(sec, '- 🔷')
    hx = hex_l[hex_l.index('시장이 이미 반영): ') + len('시장이 이미 반영): '):] if '시장이 이미 반영): ' in hex_l else clean(hex_l.split(': ', 1)[-1])
    if '시장이 이미 반영): ' not in hex_l:
        print(f'[알림] {key} 선수 육각형 줄 값 없음: {hex_l[:60]}')
    hx = re.sub(r'(\w+) 커버리지 상한 적용\(결장으로는 못 오름 — 뛰는 선수만으로는 (\d+) 이지만 전원 가용 값 (\d+) 로 표시\)',
                r'\1 커버리지는 주전 커버리지 선수가 빠져 후보 기록만 보면 \2 이지만 올려 읽지 않는다(전원 가용 값 \3 로 둠)', hx)
    pts = table_after(sec, '🧑‍🤝‍🧑 **선수 표', 2)
    pros = []
    for t, tb in zip((A, H), pts):
        rec = [(r[0], int(re.search(r'타깃 (\d+)', r[3]).group(1)), r[9]) for r in tb if r[1] == '리시버']
        rus = [(r[0], int(re.search(r'캐리 (\d+)', r[3]).group(1)), r[9]) for r in tb if r[1] == '러셔']
        qb = [r[0] for r in tb if r[1] == 'QB' and '예상 선발' in r[0]]
        f = lambda n, c, s, pre='': f'{n}({pre}{c}{"" if s in ("—", "") else " · " + s})'
        s = f'{t} 는 '
        if qb:
            s += f'예상 선발 QB 가 {qb[0].replace(" (예상 선발)", "")} 이고, '
        s += '타깃이 ' + '·'.join(f(n, c, x) for n, c, x in sorted(rec, key=lambda z: -z[1])[:4]) + '로 나뉘며'
        if rus:
            s += ', 러시는 ' + '·'.join(f(n, c, x, '캐리 ') for n, c, x in sorted(rus, key=lambda z: -z[1])[:2]) + '입니다.'
        else:
            s = s[:-len('로 나뉘며')] + '로 나뉩니다.'
        pros.append(s)
    dts = table_after(sec, '🛡️ **수비 선수 표', 2)
    dpros, covs = [], []
    for t, tb in zip((A, H), dts):
        team = next(r for r in tb if r[1] == '합계')
        pr1 = next((r for r in tb if r[1] == '패스러시'), None)
        s = f'{t} 수비는 {team[3]}·{team[4]}'
        if pr1:
            s += f'이고 패스러시 1위는 {pr1[0]}(압박 {pr1[3]} · 색 {pr1[4]}' + ('' if pr1[9] == '—' else f' · {pr1[9]}') + ')'
        dpros.append(s + '입니다.')
        cv = [r for r in tb if r[1] == '커버리지']
        if cv:
            c = max(cv, key=lambda r: int(r[6].split('→')[0]))
            covs.append(f'{t} {c[0]}(타깃 {c[6].split("→")[0]} · 야드/타깃 {c[7]}' + ('' if c[9] == '—' else f' · {c[9]}') + ')')
    dp = ' '.join(dpros) + (f' 가장 많이 노려진 커버리지 선수는 {"·".join(covs)}입니다.' if covs else '')
    sack = clean(get(sec, '- 🧱')[len('- 🧱 색 맥락(값만 — 방향 근거 아님): '):])
    var, mlsame = [], []
    rules = get(sec, '- 🗒️')
    if rules and '풀어 쓴다): ' in rules:   # 2026-12-27(발행 세션 제보 · TEN@LV): 「걸린 관찰 각도·규칙 없음」 줄엔 이 토막이 없어 ValueError 로 멈췄다
        body = rules[rules.index('풀어 쓴다): ') + len('풀어 쓴다): '):]
        for ent in body.split(' / '):
            cm = re.match(r'(.*?)\((\w\d+)\) — (.*?) · 이 경기 (.*?)(?: · 지금 성적 (올해 [\d-]+)[^·]*)?(?: · (.*))?$', ent)
            if not cm:
                var.append('  - ' + clean(ent) + '.'); continue
            nm, code, desc, side, rec_, rest = cm.groups()
            head = f'{nm}({code} — {desc}' + (f' · 지금 성적 {rec_}' if rec_ else '') + ')'
            if code in ('A4', 'A5', 'A8'):
                if side.split()[0] == W:
                    mlsame.append(f'{nm}({code})')
                    var.append(f'  - {head}이 {side} 쪽입니다. 예측 승자({W})와 같은 쪽' + ('이지만 소급 발행이라 관심 판단을 남기지 않습니다.' if RETRO else '이라 소액 관심 근거입니다(페이퍼).'))
                else:
                    var.append(f'  - {head}이 {side} 쪽입니다. 예측 승자({W})의 반대쪽이라 판단 근거로 쓰지 않습니다.')
            elif code in ('A6', 'A7', 'A13') and not spk:
                var.append(f'  - {head}이 {side} 쪽입니다. 관찰 기록만 하고 판단 근거로 쓰지 않습니다.')
            elif code in ('A6', 'A7', 'A13') and spk.startswith('없음'):
                var.append(f'  - {head}이 {side} 쪽입니다. 스프레드 픽 조건이지만 반대쪽 조건과 상충해 이번 경기는 스프레드 픽이 없습니다. 이길 팀 판단(ML)과는 무관합니다.')
            elif code in ('A6', 'A7', 'A13'):
                var.append(f'  - {head}이 {side} 쪽입니다. 위 스프레드 픽의 사유이고, 이길 팀 판단(ML)과는 무관합니다.')
            elif code.startswith('A'):
                var.append(f'  - {head}이 {side} 쪽입니다. 서술 전용이라 판단 근거가 아닙니다.')
            elif code == 'N4':
                tms = sorted(set(re.findall(r'\b([A-Z]{2,3}): 백업', side)))
                var.append('  - 백업 QB 감점(N4 — 예상 선발 QB 가 시즌 주전이 아니면 모델 점수에서 4.5점을 뺀다 · 발행 확률은 시장 값이라 그대로)이 ' + ('·'.join(tms) or clean(side).split(':')[0]) + ' 에 걸립니다(모델 값만 · 선발 QB 는 명단 참고).')
            else:
                var.append(f'  - {head}: 이 경기 {clean(side)}' + (f' · {clean(rest)}' if rest else '') + '.')
    if mlo and tto:
        var.append(f'  - 훨씬 앞서 걸린 것으로 보이는 개장값 대비 ML 은 {mlo.group(1)} {mlo.group(2)} → {mlo.group(3)}, 총점은 {tto.group(1)} → {tto.group(2)} 입니다(이번 주에 움직인 폭으로 읽지 않는다 · 값만).')
    ks = kalshi_text(sec)
    if ks:
        var.append(f'  - {ks}')
    var.append(f'  - 우리 드라이브 모델(두 번째 의견)은 {dmT} {dmP}% 로 ' + ('시장과 이길 팀이 엇갈립니다' if '엇갈' in dm else '시장과 같은 쪽입니다') + '(값만 — 시장이 더 정확).')
    fp = fpi_text(sec)
    if fp:
        var.append(f'  - {fp}')
    ctx = get(sec, '- 맥락(값만 — N5): ')
    var.append('  - ' + clean(ctx[len('- 맥락(값만 — N5): '):]) + '(값만).')
    rk = clean(get(sec, '- 리스크: ')[len('- 리스크: '):])
    rk = ' · '.join(x for x in tsplit(rk) if not any(k in x for k in ('백업 QB', '예상 선발', 'QB 연습', 'QB 보고', 'QB 교체 정착', '일정표 예상', '감점 없음', '새 주전으로', '최근 10주 선발', '모델 −4.5', '최근 4경기 연속', '최종 지정 = ESPN 기준')))
    if rk and '자동 항목 없음' not in rk:
        var.append(f'  - {rk}(값만 — 발행 확률은 시장 그대로).')
    if RETRO:
        judge = '패스'
        jl = f'- 정리: {W} 승리 예측. 시장 {P}%({ST}) 그대로입니다. 소급 발행이라 판단은 패스입니다.'
        if mlsame:
            jl += f' {"·".join(mlsame)}이 같은 쪽이지만 결과를 아는 상태라 관심 판단을 남기지 않습니다.'
    elif mlsame:
        judge = f'소액 관심 · ML · {W} ML {mlW}'
        jl = f'- 정리: {W} 승리 예측. 시장 {P}%({ST}) 그대로입니다. {"·".join(mlsame)}이 {W} 쪽입니다. 페이퍼입니다. 손익분기는 {W} ML {be}%(DK {mlW})이고, 같은 쪽 더 좋은 가격은 {bp} 입니다.'
        recs.append(f'REC | WEEK {CFG["WEEK"]} | {key} | ml | {W} ML {mlW} | 소액 관심')
    else:
        judge = '패스'
        jl = f'- 정리: {W} 승리 예측. 시장 {P}%({ST}) 그대로입니다. 이길 팀 쪽 ML 각도가 없어 패스입니다.'
    h2h = get(sec, '  ↳ 요약: ')
    h2h = h2h[len('  ↳ 요약: '):] if h2h else '최근 3시즌 맞대결 없음'
    bq = [f'{t} 백업 QB {re.search(r"예상 QB (.*?)\(", inj[t]).group(1)}' for t in (A, H) if '백업 QB 선발' in inj[t]]
    extra = ''.join(f'  - {x}\n' for x in EXTRA.get(key, []))
    nw = CFG.get('NEWS', {}).get(key)
    if nw:
        extra = f'  - 팀 소식(값만 — 부상 줄에 없는 내용만): {nw}\n' + extra
    elif news_raw(sec) and not SHORT:
        print(f'[알림] {key} 📰 팀 소식 항목 있음 — 설정 NEWS 에 한 문장(번역·부상 줄에 없는 것만)을 넣을지 확인:\n' + '\n'.join(news_raw(sec)))
    bk = backup_text(sec)
    if bk:
        extra = f'  - 백업·대체 선수 기록(값만 — 확률·★·판단 근거 아님): {bk}\n' + extra
    blk = f'''🏈 {key} · 킥오프 {day} {pt} PT · 판 {PAN}{_bs(key)}
- 예측: 승자 {W} {P}% {ST} · 근거 시장 그대로({nv}% · 비슷)
- 시장: 스프레드 홈 {sp} · 총점 {tot} · ML {A} {mlA} / {H} {mlH}
- 판단: {judge}
- 팀별 기록: {tr}
{f'- 스프레드 픽: {spk}' + chr(10) if spk else ''}- 새 정보: 없음
- 명단:
  - {CFG["ROSTER_FIRST"]}
  - {A}: {inj[A]}
  - {H}: {inj[H]}
  - ★주전(스냅 60%+) {star}. 다이제스트 새 정보 후보(판 시각 뒤 결장이 확정되면 새 정보): {clean(cand)}{CFG["CAND_TAIL"]}
{extra}  - 출처 ESPN 주간 부상 보고·명단(다이제스트) · {CFG["SRC_TIME"]} PT판
- 맞대결: {h2h}

{{{{H2H:{key}}}}}

{axis_text(sec)}- 팀 비교(2025 시즌 {y25[0]} / {y25[1]}):
''' + ('\n'.join(comp) if comp else '  - 차이가 큰 항목 없음(전부 차이 없음)') + f'''
- 선수 비교:
  - QB: {pm.group(1)}
  - 리시버(타깃 1위): {pm.group(2)}
  - 러닝백(캐리 1위): {pm.group(3)}
''' + (f'  - 키커: {kick[0]} vs {kick[1]}\n' if kick else '') + f'''  - 선수 육각형(이번 주 뛰는 선수만 · 0~100 · 50 = 리그 평균 · 값만): {hx}
- 선수 표:

{{{{PLAYERS:{key}}}}}

{' '.join(pros)}

- 수비 표:

{{{{DEFENSE:{key}}}}}

{dp}

- 색 맥락: {sack}
- 변수:
''' + '\n'.join(var) + '\n' + jl + '\n'
    if SHORT:
        blk = short_block(key, A, H, day, pt, W, P, ST, nv, sp, tot, mlA, mlH, judge, tr, spk, inj, h2h, st, pm, kick, sec,
                          rules, mlsame, mlo, tto, dmT, dmP, dm, ctx, rk, jl)
    blocks.append(blk)
    why = ['시장 그대로'] + bq
    if spk and not spk.startswith('없음'):
        why.append(f'스프레드 픽 {spk.split(" — ")[0]}(기록용)')
    if RETRO:
        why += [m + ' 같은 쪽(소급 — 판단 안 함)' for m in mlsame]
        why.append('소급 발행')
    else:
        why += [m + ' ' + W + ' 쪽' for m in mlsame]
    rows.append(f'| {key} | {day} {pt} | {A} {recA} / {H} {recH} | {y25[0]} / {y25[1]} | {W} {P}% {ST} | {"소액 관심" if judge != "패스" else "패스"} | {" · ".join(why)} |')

body = re.sub(r'(?m)^(- 팀별 기록: .*시장 기대 .*)$', r'\1 · 시장 기대 = 그 경기들의 시장 확률을 더한 승수(값만)', '\n'.join(blocks), count=1)   # 뜻풀이는 파일에서 처음 나오는 곳 한 번만
body = re.sub(r'^- 축 비교\(값만\): ', '- 축 비교(이번 주에 뛰는 선수만 · 점수 0~100 · 50 = 리그 평균 · 값만 — 확률·★·판단 근거 아님' + axis_note(lines) + '): ', body, count=1, flags=re.M)   # 뜻은 파일에서 처음 나오는 곳에 한 번
out = CFG['HEAD'] + body + '''
| 경기 | 킥오프(PT) | 2026 전적 | 2025 시즌 | 예측(승자 % ★) | 판단 | 한 줄 이유 |
|---|---|---|---|---|---|---|
''' + '\n'.join(rows) + '\n' + ('\n' + '\n'.join(recs) + '\n' if recs else '')
bad = re.findall(r'[\U0001F300-\U0001FAFF\u2600-\u2604\u2606-\u27BF]', out.replace('🏈', ''))
print('emoji left:', set(bad))
open(OUT + '.tmp', 'w', encoding='utf-8', newline='\n').write(out); os.replace(OUT + '.tmp', OUT)
print('ok', len(out), len(blocks), 'REC', len(recs))

"""NFL 발행문 조립: 문장 템플릿의 {{자리}}를 전달문 표로 채운다.
사용: python scripts/nfl_fill.py <전달문> <템플릿> <출력>   (2026-12-26 「NFL 재발행」 세션 스크래치패드에서 레포로 옮김 · 내용 그대로)
자리: {{SEASON}} · {{H2H:AWAY@HOME}} · {{PLAYERS:AWAY@HOME}} · {{DEFENSE:AWAY@HOME}}
"""
import os, re, sys

def tables_after(lines, start, end, n):
    out, cur, i = [], [], start
    while i < end and len(out) < n:
        if lines[i].startswith('|'):
            cur.append(lines[i])
        elif cur:
            out.append('\n'.join(cur)); cur = []
        i += 1
    if cur and len(out) < n:
        out.append('\n'.join(cur))
    return out

def section(lines, key):
    s = next(i for i, l in enumerate(lines) if l.startswith('## ' + key + ' '))
    e = next((i for i in range(s + 1, len(lines)) if lines[i].startswith('## ')), len(lines))
    return s, e

def find(lines, s, e, marker):
    return next(i for i in range(s, e) if marker in lines[i])

def main(src, tpl, dst):
    lines = open(src, encoding='utf-8').read().split('\n')
    text = open(tpl, encoding='utf-8').read()
    def rep(m):
        kind, key = m.group(1), m.group(2)
        if kind == 'SEASON':
            i = next(i for i, l in enumerate(lines) if l.startswith('## 📊 시즌 성적'))
            t = tables_after(lines, i, len(lines), 1)[0]
            note = next((l for l in lines[i:i + 30] if l.strip().startswith('↳ 읽는 법')), '')
            return lines[i] + '\n\n' + t + ('\n\n' + note if note else '')
        s, e = section(lines, key)
        if kind == 'H2H':
            i = find(lines, s, e, '🤝 **맞대결')
            j = find(lines, i, e, '🏟️')
            ts = tables_after(lines, i, j, 1)
            if ts:
                return ts[0]
            return next(l.strip() for l in lines[i + 1:j] if l.strip())
        if kind == 'PLAYERS':
            i = find(lines, s, e, '🧑‍🤝‍🧑 **선수 표')
            return '\n\n'.join(tables_after(lines, i, find(lines, i, e, '🛡️'), 2))
        if kind == 'DEFENSE':
            i = find(lines, s, e, '🛡️ **수비 선수 표')
            return '\n\n'.join(tables_after(lines, i, find(lines, i, e, '📌'), 2))
        raise ValueError(kind)
    out = re.sub(r'\{\{(SEASON|H2H|PLAYERS|DEFENSE)(?::([A-Z]+@[A-Z]+))?\}\}', rep, text)
    assert '{{' not in out, '남은 자리'
    tmp = dst + '.tmp'
    open(tmp, 'w', encoding='utf-8', newline='\n').write(out)
    os.replace(tmp, dst)
    print('저장', dst, len(out), '자')

if __name__ == '__main__':
    main(*sys.argv[1:4])

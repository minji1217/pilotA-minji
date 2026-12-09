"""prior재료 엑셀에 FL재료_홍수경보시간(h) 칸 추가 (2026-12-09). 쓰는 법: python3 fix_floodalarm_20261209.py <prior재료 엑셀>"""
import sys, re, io, csv, collections, datetime as dt
import openpyxl
W = '/tmp/claude-0/s/635471095157/scratchpad/work'
sys.path.insert(0, W)
src = open(W + '/build2.py', encoding='utf-8').read()
exec(src[src.index('def ukey'):src.index('def units')])
from fld_all import recs
blk = src.split('# flood trace')[0].split('# flood warning per event')[1]
blk = blk.replace("open('../dl/fl/impact.csv'", "open(W+'/../dl/fl/impact.csv'")
blk = blk.replace("if len(a.split())>=2: st2sg[nst(s)].add(ukey(a.strip()))",
                  "if len(a.split())>=2 or a.strip()=='세종특별자치시': st2sg[nst(s)].add(ukey(a.strip()))")
exec(blk)
NAME2KEY = {}
for k in {k for ks in st2sg.values() for k in ks}:
    NAME2KEY.setdefault(k.split()[1], set()).add(k)
EV = {'2020 장마': (dt.datetime(2020, 7, 28), dt.datetime(2020, 8, 12)),
      '2022 8월 중부호우': (dt.datetime(2022, 8, 8), dt.datetime(2022, 8, 18)),
      '2023 7월 호우': (dt.datetime(2023, 6, 27), dt.datetime(2023, 7, 28))}
covered = {k for ks in st2sg.values() for k in ks}

def station_hours(L, E0):
    """L = [(t, lvl, act)] 정렬됨 → (최고등급, 전체 특보 시간, 경보 시간)"""
    cur = 0; last = None; tot = 0.0; alm = 0.0; mx = 0
    for t, lvl, a in L:
        if cur and last:
            h = (t - last).total_seconds() / 3600; tot += h
            if cur == 2: alm += h
        cur = 0 if a == '해제' else lvl; mx = max(mx, cur or 0); last = t
    if cur:
        h = (E0 - last).total_seconds() / 3600; tot += h
        if cur == 2: alm += h
    return mx, tot, alm

P = sys.argv[1]
wb = openpyxl.load_workbook(P)
COL = 'FL재료_홍수경보시간(h)'
log = []
for title, (S0, E0) in EV.items():
    by = collections.defaultdict(list)
    for off, s, raw, t, lvl, a in recs:
        if S0 <= t < E0: by[nst(s)].append((t, lvl, a))
    sg = {}
    for s, L in by.items():
        L.sort(); mx, tot, alm = station_hours(L, E0)
        keys = st2sg.get(s)
        if not keys:
            m = re.match(r'(\S+?(?:시|군))\(', s)
            kk = NAME2KEY.get(m.group(1), set()) if m else set()
            if len(kk) != 1: log.append(f'{title}: 지점 {s} 못 붙임'); continue
            keys = kk
        for k in keys:
            o = sg.get(k, [0, 0.0, 0.0])
            sg[k] = [max(o[0], mx), max(o[1], round(tot, 1)), max(o[2], round(alm, 1))]
    ws = wb[title]
    head = [c.value for c in ws[5]]
    ci = {h: i + 1 for i, h in enumerate(head) if h}
    if COL not in ci:
        col = len(head) + 1; ws.cell(5, col, COL).font = ws.cell(5, 1).font.copy(); ci[COL] = col
    bad = 0; n2 = 0
    for r in range(6, ws.max_row + 1):
        sd, sgg = ws.cell(r, ci['시도']).value, ws.cell(r, ci['시군구']).value
        if not sd: continue
        k = ukey(f'{sd} {sgg}')
        lv, tot, alm = sg.get(k, [0, 0.0, 0.0])
        # 기존 칸과 같은 규칙인지 확인
        if (ws.cell(r, ci['FL재료_홍수특보최고등급']).value, float(ws.cell(r, ci['FL재료_홍수특보시간(h)']).value or 0)) != (lv, tot):
            bad += 1; log.append(f'{title}: {k} 기존 {ws.cell(r, ci["FL재료_홍수특보최고등급"]).value},{ws.cell(r, ci["FL재료_홍수특보시간(h)"]).value} 새 {lv},{tot}')
        ws.cell(r, ci[COL], alm); n2 += alm > 0
    note = ws.cell(2, 1).value or ''
    add = (' FL재료_홍수경보시간(h) (12-09 칸 추가): 특보 시간 중 "경보" 상태였던 시간만 (주의보로 내려온 뒤 남은 시간은 뺌). '
           '시군구 값 = 연결된 지점 중 가장 긴 경보 시간. 주의보까지만 간 곳은 0 이니 등급 칸과 같이 볼 것.')
    if '홍수경보시간' not in note: ws.cell(2, 1, note + add)
    log.append(f'{title}: 기존 칸과 다른 곳 {bad} · 경보시간>0 {n2}곳')
wb.save(P)
print('\n'.join(log))

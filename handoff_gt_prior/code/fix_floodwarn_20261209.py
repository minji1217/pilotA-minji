"""prior재료 엑셀의 홍수특보 칸 보정 (2026-12-09).
1) 지점→영향지역 표(data.go.kr 15152567)에서 세종이 "세종특별자치시" 한 단어로만 적혀 있어 빠지던 것을 넣음.
2) 영향지역 표에 없는 지점(예: 2020 의성군(비안교))은 지점 이름의 시군으로 붙임.
3) 새 칸 FL재료_홍수특보지점있음: 1 = 이 시군구를 영향지역으로 둔 특보 지점이 하나라도 있음, 0 = 없음
   (0 이면 홍수특보 0 은 "특보 안 남"이 아니라 "특보 낼 지점이 없음").
쓰는 법: python3 fix_floodwarn_20261209.py <prior재료 엑셀>
"""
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
P = sys.argv[1]
wb = openpyxl.load_workbook(P)
log = []
for title, (S0, E0) in EV.items():
    sg, n, ns, unm = fl_event(S0, E0)
    # 2) 영향지역 표에 없는 지점: 지점 이름의 시군으로
    for s in unm:
        m = re.match(r'(\S+?(?:시|군))\(', s)
        keys = NAME2KEY.get(m.group(1), set()) if m else set()
        if len(keys) != 1:
            log.append(f'{title}: 지점 {s} 붙일 시군구 못 정함 {sorted(keys)}'); continue
        ev = sorted((r[3], r[4], r[5]) for r in recs if S0 <= r[3] < E0 and nst(r[1]) == s)
        cur = 0; last = None; hrs = 0; mx = 0
        for t, lvl, a in ev:
            if cur and last: hrs += (t - last).total_seconds() / 3600
            cur = 0 if a == '해제' else lvl; mx = max(mx, cur or 0); last = t
        if cur: hrs += (E0 - last).total_seconds() / 3600
        k = next(iter(keys)); old = list(sg[k])
        sg[k][0] = max(sg[k][0], mx); sg[k][1] = max(sg[k][1], round(hrs, 1))
        log.append(f'{title}: 지점 {s} → {k} (이름으로), {old} → {sg[k]}')
    ws = wb[title]
    head = [c.value for c in ws[5]]
    ci = {h: i + 1 for i, h in enumerate(head) if h}
    if 'FL재료_홍수특보지점있음' not in ci:
        col = len(head) + 1; ws.cell(5, col, 'FL재료_홍수특보지점있음').font = ws.cell(5, 1).font.copy()
        ci['FL재료_홍수특보지점있음'] = col
    for r in range(6, ws.max_row + 1):
        sd, sgg = ws.cell(r, ci['시도']).value, ws.cell(r, ci['시군구']).value
        if not sd: continue
        k = ukey(f'{sd} {sgg}')
        lv, hr = sg.get(k, [0, 0.0])
        oldlv, oldhr = ws.cell(r, ci['FL재료_홍수특보최고등급']).value, ws.cell(r, ci['FL재료_홍수특보시간(h)']).value
        if (oldlv, float(oldhr or 0)) != (lv, float(hr)):
            log.append(f'{title}: {k} 등급 {oldlv}→{lv}, 시간 {oldhr}→{hr}')
            ws.cell(r, ci['FL재료_홍수특보최고등급'], lv); ws.cell(r, ci['FL재료_홍수특보시간(h)'], hr)
        ws.cell(r, ci['FL재료_홍수특보지점있음'], 1 if k in covered else 0)
    note = ws.cell(2, 1).value
    old = '금강홍수통제소 관할은 자료가 없어 0으로 보일 수 있음.'
    new = ('금강 포함 홍수통제소 4곳 기록 (금강은 12-09 추가). 시군구 값 = 그 시군구를 영향지역으로 둔 지점(data.go.kr 15152567) 중 가장 높은 등급·가장 긴 특보 시간. '
           'FL재료_홍수특보지점있음 = 0 인 곳은 특보 지점이 없어 등급 0 이 "특보 안 남"이 아니라 "특보 낼 지점 없음" (12-09 칸 추가). '
           '세종은 영향지역 표에 시도 이름만 있어 빠졌던 것을 12-09 넣음. 영향지역 표에 없는 지점은 지점 이름의 시군으로 붙임 (2020 의성군(비안교)).')
    if old in note: ws.cell(2, 1, note.replace(old, new))
    elif new not in note: log.append(f'{title}: 메모 문장 못 찾음')
    log.append(f'{title}: 지점있음 0 = {sum(1 for r in range(6, ws.max_row+1) if ws.cell(r, ci["FL재료_홍수특보지점있음"]).value == 0)}곳')
wb.save(P)
print('\n'.join(log))

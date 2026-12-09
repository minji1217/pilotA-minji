"""2020 장마 호우특보시간 고침 (2026-12-09).

문제: 기상청 특보 CSV(전국)에 일부 구역의 '호우주의보 해제' 기록이 빠져 있음.
  - 끝까지 해제가 없는 구역(사천·의령·합천·구례·산청): 이벤트 창 끝(8/12 00시)까지 세어 ~40시간 부풀음.
  - 해제 없이 다시 '발표'가 나온 구역(순천·광양·여수·하동, 진주 경보): 8/10 아침부터 8/11 오후까지 이어진 것으로 세어짐.
규칙 (판단):
  1) 해제가 빠진 구간은, 그 구역이 다음에 나오는 '호우가 아닌' 특보 기록(폭염·강풍 발표 등)의 발표시각에서 끊는다.
     (예: 8/10 16:00 폭염주의보 발표에 경상남도 전체, 전남 순천·광양·구례가 들어 있음 → 늦어도 이때 비는 그쳤다고 봄)
  2) 그런 기록이 없으면 이 파일의 마지막 호우특보 해제 시각(2020-08-11 18:00)에서 끊는다.
  3) 해제 없이 같은 급이나 낮은 급이 다시 '발표'된 경우도, 그 사이에 호우가 아닌 특보 기록이 있으면 1)처럼 끊고,
     다시 발표된 시각부터 새로 센다. 그 사이에 기록이 없으면(서울·인천 8/1 등) 그대로 둔다.
  끊는 시각은 '늦어도 이때까지'라는 위쪽 한계라서 실제 시간보다 조금 길 수 있음.
"""
import sys, re, collections, datetime as dt
import openpyxl
W = '/tmp/claude-0/s/635471095157/scratchpad/work'
sys.path.insert(0, W)
from wrn_parse import load, items
import wrn_ev as E

CSV = W + '/../up11/wrn2020.csv'
XL = sys.argv[1] if len(sys.argv) > 1 else '/home/user/kr_flood_data/풍수해_시군구별_prior재료_강우.xlsx'
S0, E0 = dt.datetime(2020, 7, 28), dt.datetime(2020, 8, 12)
LAST = dt.datetime(2020, 8, 11, 18, 0)

# --- 원래 함수 결과 (비교용) + 구역별 사건 목록
src = open(W + '/wrn_ev.py', encoding='utf-8').read().replace("    def ov(a, b):", "    globals()['EV'] = ev; globals()['EXPAND'] = expand\n    def ov(a, b):")
ns = {'__name__': 'wrn_ev_dbg'}; exec(compile(src, 'wrn_ev_dbg', 'exec'), ns)
old, _, _ = ns['warn'](CSV, S0, E0); EV = ns['EV']; expand = ns['EXPAND']

# --- 호우가 아닌 특보 항목이 언급한 구역과 그 기록의 발표시각
other = collections.defaultdict(list)
for r in load(CSV):
    if r['지역'] != '전국': continue
    t0 = dt.datetime.strptime(r['발표시간'], '%Y-%m-%d %H:%M'); a = items(r['해당지역'])
    for n in a:
        head, _, areas = a[n].partition(' : ')
        if '호우' in head: continue
        areas = re.sub(r'신안\(흑산면\s*제외\)', '신안', areas)
        for k in expand(E.groups(areas)): other[k].append(t0)

def ov(a, b): return max(0.0, (min(b, E0) - max(a, S0)).total_seconds() / 3600)
new = {}; cuts = []
for k, L in EV.items():
    L = sorted(L, key=lambda x: x[0]); lvl = 0; last = None; hrs = {1: 0.0, 2: 0.0}; mx = 0
    for t, level, act in L:
        nxt = 0 if act == '해제' else (2 if level == '경보' else 1)
        if lvl and last:
            end = t
            if act == '발표' and nxt <= lvl:   # 해제 없이 다시 발표 → 해제 누락
                o = [x for x in other.get(k, []) if last < x < t]
                if o: end = min(o); cuts.append((k, last, t, end, '재발표 전'))
            hrs[lvl] += ov(last, end)
            if ov(last, end) > 0: mx = max(mx, lvl)
        lvl = nxt; last = t
    if lvl and last:
        o = [x for x in other.get(k, []) if x > last]
        end = min(o) if o else LAST; cuts.append((k, last, E0, end, '끝까지 해제 없음'))
        hrs[lvl] += ov(last, end)
        if ov(last, end) > 0: mx = max(mx, lvl)
    new[k] = dict(mx=mx, h1=hrs[1], h2=hrs[2])

print('끊은 구간:')
for k, a, b, e, why in sorted(cuts, key=lambda x: x[1]):
    print(f'  {k[0]} {k[1]}: {a:%m-%d %H:%M} 시작, 원래 {b:%m-%d %H:%M}까지 → {e:%m-%d %H:%M}에서 끊음 ({why})')

# --- 시군구별 값 다시 계산하고 엑셀 고치기
wb = openpyxl.load_workbook(XL)
ws = wb['2020 장마']
hdr = [c.value for c in ws[5]]
ch, cw = hdr.index('FL재료_호우특보시간(h)') + 1, hdr.index('FL재료_호우경보시간(h)') + 1
changed = []
for r in range(6, ws.max_row + 1):
    sd, sn = ws.cell(r, 1).value, ws.cell(r, 2).value
    if not sd: continue
    key = f'{sd} {sn}'
    uo, un = E.unit(old, key), E.unit(new, key)
    ov_, ow_ = ws.cell(r, ch).value, ws.cell(r, cw).value
    assert ov_ in ('', None) or abs(float(ov_) - round(uo['hw'], 1)) < 0.05, (key, ov_, uo)
    hw, h2 = round(un['hw'], 1), round(un['h2'], 1)
    if (ov_, ow_) != (hw, h2) and not (ov_ in ('', None)):
        changed.append((key, ov_, hw, ow_, h2)); ws.cell(r, ch).value = hw; ws.cell(r, cw).value = h2
note = ws.cell(2, 1).value or ''
add = (' 호우특보시간: 기상청 특보 원자료에 일부 구역의 호우주의보 해제 기록이 빠져 있어(2020년 8월 10일 발표된 구례·사천·의령·합천·산청 등), '
       '해제가 빠진 구간은 그 구역이 다음에 나온 다른 특보(폭염 발표 등)의 발표시각, 그것도 없으면 2020-08-11 18:00에서 끊었음 (2026-12-09 고침; 실제보다 조금 길 수 있음).')
if '해제 기록이 빠져' not in note: ws.cell(2, 1).value = note + add
wb.save(XL)
print(f'바뀐 시군구 {len(changed)}곳 (시군구, 특보시간 전→후, 경보시간 전→후):')
for x in changed: print('  ', x)

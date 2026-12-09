"""2020 장마 침수흔적도 지도(시군구별 기록 건수)를 SVG 로 그려 fl_gt_overview.html 에 넣는다.

입력  raw/muni.json (시군구 경계, 메인 세션이 LHASA 집계에 쓴 것, 2013 기준 → 2020 단위로 합침)
      data/풍수해_LS_FL_GT.xlsx "2020 장마(FL)" (n_records = 이 기간 침수흔적도 기록 수, house_flood_dong)
출력  fl_gt_overview.html 안의 <!--TRACE_MAP_START--> ~ <!--TRACE_MAP_END--> 사이를 바꿈 (여러 번 돌려도 같음)
쓰는 법: python3 make_trace_map_2020.py <handoff_gt_prior 폴더>
"""
import json
import math
import re
import sys

import pandas as pd
from shapely.geometry import shape
from shapely.ops import unary_union

ROOT = sys.argv[1]
SIDO = {'11': '서울특별시', '21': '부산광역시', '22': '대구광역시', '23': '인천광역시', '24': '광주광역시', '25': '대전광역시',
        '26': '울산광역시', '29': '세종특별자치시', '31': '경기도', '32': '강원도', '33': '충청북도', '34': '충청남도',
        '35': '전라북도', '36': '전라남도', '37': '경상북도', '38': '경상남도', '39': '제주특별자치도'}
MET = ('서울특별시', '부산광역시', '대구광역시', '인천광역시', '광주광역시', '대전광역시', '울산광역시')

# 1) 경계를 2020 시군구 단위로 합침 (imerg_grid_map.py 와 같은 규칙)
g = json.load(open(f'{ROOT}/raw/muni.json', encoding='utf-8'))
groups = {}
for f in g['features']:
    p = f['properties']; sd = SIDO[p['code'][:2]]; nm = p['name']
    m = re.match(r'^(.+?시)(.+구)$', nm)
    if m and sd not in MET:
        nm = m.group(1)
    if nm == '청원군':
        nm = '청주시'
    if sd == '인천광역시' and nm == '남구':
        nm = '미추홀구'
    groups.setdefault((sd, nm), []).append(shape(f['geometry']).buffer(0))

v = pd.read_excel(f'{ROOT}/data/풍수해_LS_FL_GT.xlsx', sheet_name='2020 장마(FL)', header=None, dtype=str)
gt = v.iloc[3:].copy(); gt.columns = v.iloc[2]
gt['n'] = gt.n_records.astype(float).fillna(0).astype(int)
gt['house'] = gt.house_flood_dong.astype(float).fillna(0).astype(int)
assert len(gt) == 229 and (gt.n > 0).sum() == 65 and gt.n.sum() == 5950

# 2) 투영: 위도 36° 기준 등장방형 (경도 × cos36°), 단순화
LAT0 = math.radians(36.0)
LON_MIN, LON_MAX, LAT_MIN, LAT_MAX = 124.55, 131.0, 33.1, 38.65      # 울릉·독도는 범위 밖이라 아래에서 따로 처리
W = 520
SX = W / ((LON_MAX - LON_MIN) * math.cos(LAT0))
H = round((LAT_MAX - LAT_MIN) * SX)
def xy(lon, lat):
    return ((lon - LON_MIN) * math.cos(LAT0) * SX, (LAT_MAX - lat) * SX)

def path(geom):
    geom = geom.simplify(0.004, preserve_topology=True)
    polys = [geom] if geom.geom_type == 'Polygon' else list(geom.geoms)
    out = []
    for poly in polys:
        for ring in [poly.exterior] + list(poly.interiors):
            pts = [xy(*c) for c in ring.coords]
            if len(pts) < 4:
                continue
            out.append('M' + 'L'.join(f'{x:.1f},{y:.1f}' for x, y in pts) + 'Z')
    return ''.join(out)

def bin_of(n):
    return 0 if n == 0 else 1 if n < 10 else 2 if n < 100 else 3

rows = []
for _, r in gt.iterrows():
    geom = unary_union(groups[(r['시도'], r['muni_kr'])])
    if r['muni_kr'] == '울릉군':                                 # 울릉도는 본토 옆 상자로 옮겨 그림
        from shapely.affinity import translate
        geom = translate(geom, xoff=-0.55, yoff=-0.35)
    b = bin_of(r.n)
    tip = f"{r['시도']} {r['muni_kr']} · 침수흔적 기록 {r.n:,}건 · 피해표 주택 침수 {r.house:,}동"
    rows.append((b, f'<path class="t{b}" d="{path(geom)}" tabindex="0" data-tip="{tip}"/>'))
rows.sort(key=lambda x: x[0])                                     # 색 칸을 나중에 그려 위로 올림

# 3) 가장 많은 4곳에 이름표
top = gt.sort_values('n', ascending=False).head(4)
labels = []
OFF = {'합천군': (78, 84), '제천시': (40, -20), '파주시': (-6, -22), '창녕군': (44, -14)}
for _, r in top.iterrows():
    c = unary_union(groups[(r['시도'], r['muni_kr'])]).representative_point()
    x, y = xy(c.x, c.y); dx, dy = OFF.get(r['muni_kr'], (30, -18))
    tx, ty = x + dx, y + dy
    anchor = 'start' if dx >= 0 else 'end'
    labels.append(f'<line class="lead" x1="{x:.1f}" y1="{y:.1f}" x2="{tx:.1f}" y2="{ty - 4:.1f}"/>'
                  f'<text class="lab" x="{tx + (3 if dx >= 0 else -3):.1f}" y="{ty:.1f}" text-anchor="{anchor}">'
                  f'{r["muni_kr"]} {r.n:,}건</text>')
ux, uy = xy(130.3, 37.15)
box = f'<rect class="inset" x="{ux - 16:.1f}" y="{uy - 16:.1f}" width="32" height="30" rx="4"/>'

counts = [int((gt.n.map(bin_of) == b).sum()) for b in range(4)]
svg = (f'<svg class="map" viewBox="-10 -10 {W + 20} {H + 20}" role="img" '
       f'aria-label="2020 장마 침수흔적도 기록이 있는 시군구 65곳 지도. 100건 이상 {counts[3]}곳, 10~99건 {counts[2]}곳, 1~9건 {counts[1]}곳, 기록 없음 {counts[0]}곳">'
       + box + ''.join(p for _, p in rows) + ''.join(labels) + '</svg>')

legend = (f'<div class="legend">'
          f'<span><span class="sw" style="background:var(--m3)"></span>100건 이상 · {counts[3]}곳</span>'
          f'<span><span class="sw" style="background:var(--m2)"></span>10~99건 · {counts[2]}곳</span>'
          f'<span><span class="sw" style="background:var(--m1)"></span>1~9건 · {counts[1]}곳</span>'
          f'<span><span class="sw" style="background:var(--m0)"></span>기록 없음 · {counts[0]}곳</span></div>')

# 4) 한 줄 → 시군구 묶기 예시 (합천군 실제 기록 3줄)
tr = pd.read_csv(f'{ROOT}/raw/trace.csv', dtype=str)
ev = tr[(tr.FLDN_BGNG_YMD >= '20200728') & (tr.FLDN_BGNG_YMD <= '20200811') & (tr.STDG_SGG_CD == '48890')]
ex = ev.drop_duplicates(subset=['FLDN_CS_DTL_NM']).head(3)
def ymd(s):
    return f'{int(s[4:6])}.{int(s[6:8])}'
ex_rows = ''.join(
    f'<tr><td>{float(r.FLDN_AREA) / 10000:,.1f}ha</td><td>{float(r.FLDN_DOWA):g}m</td>'
    f'<td>{ymd(r.FLDN_BGNG_YMD)}~{ymd(r.FLDN_END_YMD)}</td><td>{r.FLDN_CS_DTL_NM}</td></tr>' for r in ex.itertuples())
example = f'''<div class="ex">
      <div class="ex-t">
        <div class="ex-h">합천군 기록 예시 (전체 {len(ev):,}줄 중 3줄)</div>
        <table class="mini"><thead><tr><th>넓이</th><th>깊이</th><th>기간</th><th>원인 설명</th></tr></thead><tbody>{ex_rows}</tbody></table>
      </div>
      <div class="arrow" aria-hidden="true">→</div>
      <div class="rule"><div class="big">합천군 · {len(ev):,}건</div>시군구로 묶으면 기록 1건 이상 → <span style="white-space:nowrap">FL = 1</span></div>
    </div>'''

block = f'''<!--TRACE_MAP_START-->
    <div class="mapwrap">{svg}</div>
    {legend}
    <p class="note" style="margin-top:6px">공식 침수흔적도를 그대로 옮긴 것이 아니라, 기록 수를 시군구별로 세어 칠한 그림임. 색은 이 기간(2020.7.28~8.11)에 침수가 시작된 기록 수. 시군구에 마우스를 올리면 건수와 주택 침수 동수가 나옴. 울릉군은 위치를 옮겨 그림.</p>
    {example}
    <!--TRACE_MAP_END-->'''

p = f'{ROOT}/fl_gt_overview.html'
s = open(p, encoding='utf-8').read()
if '<!--TRACE_MAP_START-->' in s:
    s = re.sub(r'<!--TRACE_MAP_START-->.*?<!--TRACE_MAP_END-->', lambda m: block.strip(), s, flags=re.S)
else:
    anchor = '<p class="note">정부가 실제로 물에 잠겼던 자리를 기록해 둔 지도 자료임.</p>'
    assert s.count(anchor) == 1
    s = s.replace(anchor, anchor + '\n    ' + block.strip())
CSS = '''/*TRACE_CSS*/
.mapwrap{max-width:480px;margin:4px auto 0}
svg.map{width:100%;height:auto;display:block}
svg.map path{stroke:var(--surface);stroke-width:.6;stroke-linejoin:round;cursor:default}
svg.map path:hover,svg.map path:focus{stroke:var(--ink);stroke-width:1.4;outline:none}
svg.map .t0{fill:var(--m0)} svg.map .t1{fill:var(--m1)} svg.map .t2{fill:var(--m2)} svg.map .t3{fill:var(--m3)}
svg.map .lab{font-size:12px;fill:var(--ink);paint-order:stroke;stroke:var(--surface);stroke-width:3px;font-weight:600}
svg.map .lead{stroke:var(--ink2);stroke-width:1}
svg.map .inset{fill:none;stroke:var(--axis);stroke-width:1;stroke-dasharray:none}
.ex{display:grid;grid-template-columns:1fr auto minmax(160px,34%);gap:12px;align-items:center;margin-top:16px}
.ex-h{font-size:13px;color:var(--ink2);margin-bottom:4px}
table.mini{font-size:12.5px;margin:0}
table.mini td,table.mini th{padding:4px 6px}
.ex + dl.def{margin-top:18px;padding-top:14px;border-top:1px solid var(--hair)}
@media (max-width:560px){.ex{grid-template-columns:1fr}.ex .arrow{transform:rotate(90deg)}}
/*TRACE_CSS_END*/
'''
s = re.sub(r'/\*TRACE_CSS\*/.*?/\*TRACE_CSS_END\*/\n', '', s, flags=re.S)
s = s.replace('#tip{', CSS + '#tip{', 1)
VARS_L = '--m0:#e7e7e7; --m1:#84b9f3; --m2:#257de0; --m3:#0f4a96;'
VARS_D = '--m0:#303030; --m1:#1757ac; --m2:#338ced; --m3:#84b9f3;'
if '--m0:' not in s:
    s = s.replace('--reason:#8a8a8a;\n}', '--reason:#8a8a8a;\n  ' + VARS_L + '\n}', 1)
    s = s.replace('--b3-ink:#ffffff;\n    --reason:#8a8a8a;', '--b3-ink:#ffffff;\n    --reason:#8a8a8a; ' + VARS_D, 1)
    s = s.replace('--b3-ink:#ffffff;\n  --reason:#8a8a8a;', '--b3-ink:#ffffff;\n  --reason:#8a8a8a; ' + VARS_D, 1)
assert s.count('--m0:') == 3, s.count('--m0:')
open(p, 'w', encoding='utf-8').write(s)
print('그림 넣음: 구간별 곳 수', counts, '| 지도 크기', W, 'x', H, '| html', len(s) // 1024, 'KB')

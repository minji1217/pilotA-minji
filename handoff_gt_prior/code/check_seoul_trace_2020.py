"""서울시 원본 침수흔적도(2020, 사용자 업로드) 점검.

- 2020 장마(7.28~8.11) 기록만 골라 구별로 묶음
- 하천 폴리곤(공공데이터포털 15165046, EPSG:3857)과 겹치는 비율 계산
- 결과: data/seoul_trace_2020_jangma.csv (기록별), data/seoul_trace_2020_sgg.csv (구별),
        verify/seoul_trace_2020_check.txt

실행: python -I code/check_seoul_trace_2020.py <handoff_gt_prior 폴더>
"""
import sys, os
import shapefile
import pandas as pd
from shapely.geometry import shape
from shapely.ops import transform, unary_union
from shapely.strtree import STRtree
from pyproj import Transformer

base = sys.argv[1]
src = os.path.join(base, 'raw/seoul_trace_2020/seoul_trace_2020')
riv = os.path.join(base, 'raw/river_net/tb_riverlist')

r = shapefile.Reader(src, encoding='cp949')
flds = [f[0] for f in r.fields[1:]]
rows = []
for sr in r.iterShapeRecords():
    d = dict(zip(flds, sr.record))
    d['_geom'] = shape(sr.shape.__geo_interface__) if sr.shape.shapeType else None
    rows.append(d)
df = pd.DataFrame(rows)

out = []
out.append(f'레코드 {len(df)}, 칸 {flds}')
out.append('재해명 분포:\n' + df['F_DISA_NM'].value_counts().to_string())

jm = df[df['F_DISA_NM'].astype(str).str.contains('7.28')].copy()
out.append(f'\n2020 장마(7.28~8.11) {len(jm)}건')
out.append('기간 칸: ' + str(sorted(set(zip(jm.F_SAT_YMD.astype(str), jm.F_END_YMD.astype(str))))))

jm['sgg_code'] = jm['ADM_CD'].astype(str).str[:5]

# 하천 폴리곤 겹침 (5179 → 3857)
tr = Transformer.from_crs('EPSG:5179', 'EPSG:3857', always_xy=True).transform
rr = shapefile.Reader(riv)
rgeoms = [shape(s.__geo_interface__) for s in rr.shapes()]
tree = STRtree(rgeoms)
fr = []
for g in jm['_geom']:
    if g is None or g.is_empty:
        fr.append(None); continue
    g3 = transform(tr, g)
    if not g3.is_valid:
        g3 = g3.buffer(0)
    idx = tree.query(g3)
    if len(idx) == 0:
        fr.append(0.0); continue
    u = unary_union([rgeoms[i].buffer(0) if not rgeoms[i].is_valid else rgeoms[i] for i in idx])
    fr.append(round(g3.intersection(u).area / g3.area, 4) if g3.area > 0 else None)
jm['river_frac'] = fr
jm['poly_area_m2'] = [round(g.area, 1) if g is not None else None for g in jm['_geom']]

keep = ['sgg_code', 'GU_NAM', 'F_ZONE_NM', 'ADM_CD', 'F_DISA_NM', 'F_SAT_YMD', 'F_END_YMD',
        'F_RSN_DTL', 'F_AREA', 'poly_area_m2', 'F_SHIM', 'river_frac']
keep = [k for k in keep if k in jm.columns]
jm[keep].sort_values(['sgg_code', 'F_ZONE_NM']).to_csv(
    os.path.join(base, 'data/seoul_trace_2020_jangma.csv'), index=False, encoding='utf-8-sig')

g = jm.groupby(['sgg_code', 'GU_NAM']).agg(
    n=('F_ZONE_NM', 'size'),
    area_sum=('poly_area_m2', 'sum'),
    river_frac_max=('river_frac', 'max'),
    n_river_ge50=('river_frac', lambda s: int((s >= 0.5).sum())),
    causes=('F_RSN_DTL', lambda s: ' / '.join(sorted(set(map(str, s))))),
    zones=('F_ZONE_NM', lambda s: ' / '.join(map(str, s))),
).reset_index()
g.to_csv(os.path.join(base, 'data/seoul_trace_2020_sgg.csv'), index=False, encoding='utf-8-sig')
out.append('\n구별:\n' + g.drop(columns='zones').to_string())
out.append('\n기록별 (지번, 원인, 면적, 침수심, 하천 겹침):\n' + jm[keep].sort_values(['sgg_code']).to_string())

txt = '\n'.join(out)
open(os.path.join(base, 'verify/seoul_trace_2020_check.txt'), 'w', encoding='utf-8').write(txt)
print(txt)

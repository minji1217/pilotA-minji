"""2020 장마 침수흔적 구역이 하천 폴리곤(둑 사이 땅으로 보임) 안에 얼마나 들어가는지 → 둔치 침수 의심 판별.

입력  raw/trace_geom_2020/trace_2020jangma_geom.csv (EPSG:3857 WKT, 사용자 PC에서 API로 받음)
      raw/river_net/tb_riverlist.shp  공공데이터포털 15165046 「기후에너지환경부_하천정보관리_하천 공간정보_20260914」
          (EPSG:3857 POLYGON 3,873개: 국가 89·지방 3,784, 메타 설명 "하천망도")
      raw/master_2020.csv, data/풍수해_LS_FL_GT.xlsx
출력  data/trace_vs_river_2020.csv (5,950줄: 하천 폴리곤 안 비율)
      verify/trace_vs_river_2020.txt
쓰는 법: python3 -I trace_vs_river_2020.py <handoff_gt_prior 폴더>
"""
import csv
import sys
import warnings

import pandas as pd
import shapefile
from shapely import wkt
from shapely.geometry import shape
from shapely.strtree import STRtree

warnings.filterwarnings('ignore')
ROOT = sys.argv[1]
csv.field_size_limit(2 ** 31 - 1)
rv = shapefile.Reader(f'{ROOT}/raw/river_net/tb_riverlist.shp', encoding='cp949')
recs = rv.records()
rg = [shape(s.__geo_interface__).buffer(0) for s in rv.shapes()]
tree = STRtree(rg)

g = pd.read_csv(f'{ROOT}/raw/trace_geom_2020/trace_2020jangma_geom.csv', dtype=str, engine='python')
master = pd.read_csv(f'{ROOT}/raw/master_2020.csv', dtype=str)
codes = set(master.code2020); name = dict(zip(master.code2020, master.key))
to2020 = lambda c: c if c in codes else c[:4] + '0'
out = []
for r in g.itertuples():
    p = wkt.loads(r.GEOM).buffer(0)
    a = p.area
    inside = 0.0; rivs = set()
    for i in tree.query(p):
        x = p.intersection(rg[i]).area
        if x > 0:
            inside += x; rivs.add(f"{recs[i]['rivnm']}({recs[i]['rivgrd2']})")
    frac = min(1.0, inside / a) if a > 0 else 0.0
    cls = '하천 안(둔치 의심)' if frac >= 0.9 else ('걸침' if frac >= 0.1 else '하천 밖')
    out.append(dict(SN=r.SN, sgg_code_2020=to2020(r.STDG_SGG_CD), cause=r.FLDN_CS_DTL_NM, frac_in_river=round(frac, 3),
                    cls=cls, rivers=' | '.join(sorted(rivs))))
d = pd.DataFrame(out)
d.to_csv(f'{ROOT}/data/trace_vs_river_2020.csv', index=False, encoding='utf-8-sig')

v = pd.read_excel(f'{ROOT}/data/풍수해_LS_FL_GT.xlsx', sheet_name='2020 장마(FL)', header=None, dtype=str)
f = v.iloc[3:].copy(); f.columns = v.iloc[2]; house = dict(zip(f.muni_code, f.house_flood_dong.astype(float)))
L = ['2020 장마 침수흔적 구역 × 하천 폴리곤 겹침 (2026-12-09)',
     '하천 폴리곤: 공공데이터포털 15165046 (설명은 "물선"이지만 실제 파일은 POLYGON 3,873개, 메타 "하천망도"). 국가·지방하천만, 소하천 없음.',
     '마포대교 부근(경도 126.935) 한강 폴리곤 남북 폭 1,499m → 물길(약 1km)보다 넓어 둑 사이 땅(둔치 포함)을 덮는 것으로 보임 (판단, 미확정).', '',
     '구역별 하천 폴리곤 안 면적 비율:']
for k, n in d.cls.value_counts().reindex(['하천 밖', '걸침', '하천 안(둔치 의심)']).items():
    L.append(f'  {k}: {n}줄 ({n / len(d):.1%})')
s = d.groupby('sgg_code_2020').agg(n=('SN', 'size'), inside=('cls', lambda x: int((x == '하천 안(둔치 의심)').sum())),
                                   outside=('cls', lambda x: int((x == '하천 밖').sum())))
s['all_inside'] = s.inside == s.n
L += ['', f'시군구 65곳 중 기록이 전부 "하천 안"인 곳: {int(s.all_inside.sum())}곳',
      f'시군구 65곳 중 "하천 밖" 기록이 1건 이상인 곳: {int((s.outside > 0).sum())}곳']
for c, row in s[s.all_inside | (s.outside == 0)].iterrows():
    L.append(f'  {name.get(c, c)}: 기록 {row.n}, 하천 안 {row.inside}, 하천 밖 {row.outside}, 피해표 주택 침수 {house.get(c, 0):g}동')
L += ['', '하천 안 비율이 높은 시군구 (기록 10건 이상):']
s['p'] = s.inside / s.n
for c, row in s[s.n >= 10].sort_values('p', ascending=False).head(10).iterrows():
    L.append(f'  {name.get(c, c)}: {row.inside}/{row.n} ({row.p:.0%})')
L += ['', '"하천 안" 기록의 원인 칸 상위:']
for k, n in d[d.cls == '하천 안(둔치 의심)'].cause.fillna('(빈칸)').value_counts().head(8).items():
    L.append(f'  {k}: {n}')
open(f'{ROOT}/verify/trace_vs_river_2020.txt', 'w', encoding='utf-8').write('\n'.join(L) + '\n')
print('\n'.join(L))

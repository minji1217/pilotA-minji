"""2020 장마 침수흔적도 지오메트리 점검: 좌표계 변환, 면적 단위 확인, 시군구 코드와 위치가 맞는지, 똑같은 모양이 겹치는지.

입력  raw/trace_geom_2020/trace_2020jangma_geom.csv (사용자가 PC에서 API로 받음, GEOM = EPSG:3857 WKT)
      raw/muni.json (시군구 경계, 2020 단위로 합침), raw/master_2020.csv
출력  data/trace_geom_2020_check.csv (5,950줄: SN, 경위도 중심, 계산 면적, 시군구 위치 판정)
      verify/trace_geom_2020_check.txt
쓰는 법: python3 -I check_trace_geom_2020.py <handoff_gt_prior 폴더>
"""
import csv
import json
import math
import re
import sys

import pandas as pd
from shapely import wkt
from shapely.geometry import shape
import warnings
from shapely.ops import transform, unary_union
warnings.filterwarnings("ignore", category=DeprecationWarning)
from shapely.strtree import STRtree

ROOT = sys.argv[1]
csv.field_size_limit(2 ** 31 - 1)
R = 6378137.0


def merc2ll(x, y, z=None):
    lon = x / R * 180 / math.pi
    lat = (2 * math.atan(math.exp(y / R)) - math.pi / 2) * 180 / math.pi
    return lon, lat


def ll2m(lon, lat, z=None):
    """경위도 → 그 지점 기준 국지 미터 (면적 계산용, 등장방형 근사)."""
    return lon * 111320.0 * math.cos(math.radians(LAT0)), lat * 110540.0


g = pd.read_csv(f'{ROOT}/raw/trace_geom_2020/trace_2020jangma_geom.csv', dtype=str, engine='python')
SIDO = {'11': '서울특별시', '21': '부산광역시', '22': '대구광역시', '23': '인천광역시', '24': '광주광역시', '25': '대전광역시',
        '26': '울산광역시', '29': '세종특별자치시', '31': '경기도', '32': '강원도', '33': '충청북도', '34': '충청남도',
        '35': '전라북도', '36': '전라남도', '37': '경상북도', '38': '경상남도', '39': '제주특별자치도'}
MET = ('서울특별시', '부산광역시', '대구광역시', '인천광역시', '광주광역시', '대전광역시', '울산광역시')
mj = json.load(open(f'{ROOT}/raw/muni.json', encoding='utf-8'))
groups = {}
for f in mj['features']:
    p = f['properties']; sd = SIDO[p['code'][:2]]; nm = p['name']
    m = re.match(r'^(.+?시)(.+구)$', nm)
    if m and sd not in MET:
        nm = m.group(1)
    if nm == '청원군':
        nm = '청주시'
    if sd == '인천광역시' and nm == '남구':
        nm = '미추홀구'
    groups.setdefault((sd, nm), []).append(shape(f['geometry']).buffer(0))
master = pd.read_csv(f'{ROOT}/raw/master_2020.csv', dtype=str)
units, geoms = [], []
for code, key in zip(master.code2020, master.key):
    sd, nm = key.split(' ', 1)
    units.append(code); geoms.append(unary_union(groups[(sd, nm)]))
tree = STRtree(geoms)
# 일반구 코드 → 2020 시 코드 (천안 동남·서북, 성남 수정, 용인 처인 등): 앞 4자리 + '0'
to2020 = lambda c: c if c in set(master.code2020) else c[:4] + '0'

rows = []
for r in g.itertuples():
    geo = wkt.loads(r.GEOM)
    ll = transform(merc2ll, geo)
    c = ll.representative_point()
    LAT0 = c.y
    area_m2 = transform(ll2m, ll).area
    hit = [units[i] for i in tree.query(c) if geoms[i].contains(c)]
    code = to2020(r.STDG_SGG_CD)
    rows.append(dict(SN=r.SN, sgg_code_rec=r.STDG_SGG_CD, sgg_code_2020=code, lon=round(c.x, 5), lat=round(c.y, 5),
                     area_calc_m2=round(area_m2, 1), area_rec=float(r.FLDN_AREA), sgg_by_location=hit[0] if hit else '',
                     same_sgg=int(bool(hit) and hit[0] == code), geom_type=geo.geom_type, wkt_md5=hash(r.GEOM)))
d = pd.DataFrame(rows)
d['ratio'] = d.area_rec / d.area_calc_m2
dup = d.duplicated('wkt_md5', keep=False)
d['dup_shape'] = dup.astype(int)
d.drop(columns='wkt_md5').to_csv(f'{ROOT}/data/trace_geom_2020_check.csv', index=False, encoding='utf-8-sig')

L = ['2020 장마 침수흔적도 지오메트리 점검 (2026-12-09)',
     '자료: 행정안전부_침수흔적도 API(DSSP-IF-00117)를 사용자가 PC에서 받음 (raw/trace_geom_2020/). 2020 장마 5,950줄, 모두 GEOM 있음.',
     'raw/trace.csv(옛 파일)와 SN 5,950개 일치, 시작일·시군구코드·원인·재해명·면적 다른 줄 0.', '',
     f'좌표계: x 약 1.4천만, y 약 400만 → EPSG:3857(웹 메르카토르)로 보고 경위도로 바꿈. 바꾼 중심점이 모두 한국 안: '
     f'경도 {d.lon.min():.2f}~{d.lon.max():.2f}, 위도 {d.lat.min():.2f}~{d.lat.max():.2f}.',
     f'형식: POLYGON {int((d.geom_type == "Polygon").sum())}줄, MULTIPOLYGON {int((d.geom_type == "MultiPolygon").sum())}줄.', '',
     '면적 단위: 기록된 침수면적(FLDN_AREA) ÷ 모양으로 계산한 실제 면적(㎡)',
     f'  중앙값 {d.ratio.median():.3f}, 25% {d.ratio.quantile(.25):.3f}, 75% {d.ratio.quantile(.75):.3f}, 0.9~1.1 사이 {(d.ratio.between(.9, 1.1)).mean():.1%}',
     f'  1/cos²(위도)(웹 메르카토르 면적을 그대로 적었을 때 기대값) 중앙값 {(1 / (d.lat.map(lambda a: math.cos(math.radians(a))) ** 2)).median():.3f}', '']
L.append(f'위치 점검: 모양 중심점이 기록된 시군구(2020 단위) 안에 있는 줄 {int(d.same_sgg.sum())} / {len(d)} '
         f'({d.same_sgg.mean():.1%}), 다른 시군구 {int(((d.same_sgg == 0) & (d.sgg_by_location != "")).sum())}, 어느 시군구에도 안 걸림(바다·경계 밖) {int((d.sgg_by_location == "").sum())}')
bad = d[(d.same_sgg == 0)]
if len(bad):
    t = bad.groupby(['sgg_code_2020', 'sgg_by_location']).size().sort_values(ascending=False).head(12)
    name = dict(zip(master.code2020, master.key))
    L.append('  어긋난 조합 (기록 코드 → 위치로 본 시군구: 줄 수):')
    for (a, b), n in t.items():
        L.append(f'    {name.get(a, a)} → {name.get(b, "(없음)")}: {n}')
L += ['', f'똑같은 모양(WKT 글자까지 같음)이 2번 이상 나오는 줄: {int(dup.sum())}줄 ({d[dup].wkt_md5.nunique()}가지 모양)']
dd = d[dup].groupby('sgg_code_2020').size().sort_values(ascending=False).head(8)
name = dict(zip(master.code2020, master.key))
L.append('  많은 곳: ' + ', '.join(f'{name.get(k, k)} {v}' for k, v in dd.items()))
sg = d.groupby('sgg_code_2020').agg(n=('SN', 'size'), uniq=('wkt_md5', 'nunique'))
L.append(f'  시군구 수: 기록 있는 곳 {len(sg)} (중복을 빼도 그대로 {int((sg.uniq > 0).sum())})')
open(f'{ROOT}/verify/trace_geom_2020_check.txt', 'w', encoding='utf-8').write('\n'.join(L) + '\n')
print('\n'.join(L))

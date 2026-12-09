"""2020 장마: IMERG 30분 강우로 시군구별 1시간 최대 강우(후보 재료)를 만든다. 보정은 하지 않는다.

입력
  <hh폴더>/YYYYMMDD_HHMM.nc4   get_imerg_hh.py 로 받은 720장면 (UTC 시작 시각, /Grid/precipitation[1, 81, 61] mm/hr)
  raw/imerg01_to_sgg2020.csv   0.1° 칸 → 2020 시군구 면적 비율 (메인 세션, 커밋 6e82dd6)
  data/rain_sgg_2020.csv       기상청 관측 강우 (비교용: rain_total, rain_dmax, rain_h1)
출력
  data/imerg_h1_sgg_2020.csv        시군구 229줄
  verify/imerg_vs_obs_2020.txt      관측과 나란히 본 점검표 (점검용, 보정용 아님)

쓰는 법: python3 -I imerg_h1_sgg_2020.py <hh폴더> <handoff_gt_prior 폴더>
"""
import datetime as dt
import os
import sys

import h5py
import numpy as np
import pandas as pd

HH, ROOT = sys.argv[1], sys.argv[2]
T0 = dt.datetime(2020, 7, 27, 15, 0)          # UTC = KST 07-28 00:00
N = 720
LON0, LAT0 = 124.05, 33.05

# 1) 장면 읽기 → acc[t, ilon, ilat] = 30분 동안 내린 비(mm)
acc = np.full((N, 81, 61), np.nan, dtype='float32')
missing = []
for k in range(N):
    t = T0 + dt.timedelta(minutes=30 * k)
    p = os.path.join(HH, f'{t:%Y%m%d_%H%M}.nc4')
    if not os.path.exists(p):
        missing.append(f'{t:%Y-%m-%d %H:%M}'); continue
    with h5py.File(p, 'r') as f:
        a = f['Grid/precipitation'][0].astype('float32')
    a[a < 0] = np.nan
    acc[k] = a * 0.5                               # mm/hr → 30분 mm
print('장면', N - len(missing), '/', N, '| 빠진 장면', missing[:5])

# 2) 칸 → 시군구 비율
m = pd.read_csv(os.path.join(ROOT, 'raw/imerg01_to_sgg2020.csv'), dtype={'sgg_code': str})
m['ilon'] = np.rint((m.lon - LON0) / 0.1).astype(int)
m['ilat'] = np.rint((m.lat - LAT0) / 0.1).astype(int)
assert m.ilon.between(0, 80).all() and m.ilat.between(0, 60).all()

h1_cell = np.nanmax(acc[:-1] + acc[1:], axis=0)    # 칸별 연속 60분(30분 2개) 최대
tot_cell = np.nansum(acc, axis=0)
day_cell = np.nanmax(acc.reshape(15, 48, 81, 61).sum(axis=1), axis=0)   # KST 하루 합의 최대

rows = []
for code, g in m.groupby('sgg_code'):
    w = g.frac_of_sgg.to_numpy(); w = w / w.sum()
    ts = (acc[:, g.ilon.to_numpy(), g.ilat.to_numpy()] * w).sum(axis=1)          # 시군구 면적가중 30분 시계열
    h1 = ts[:-1] + ts[1:]
    k = int(np.nanargmax(h1))
    rows.append(dict(
        sgg_code=code, 시도=g.시도.iloc[0], 시군구=g.시군구.iloc[0], n_cells=len(g),
        imerg_h1_areamean=round(float(np.nanmax(h1)), 2),                         # 면적가중 평균 시계열의 60분 최대
        imerg_h1_cellmax=round(float(h1_cell[g.ilon, g.ilat].max()), 2),          # 겹치는 칸 중 60분 최대가 가장 큰 칸
        imerg_h1_time_kst=f'{T0 + dt.timedelta(hours=9, minutes=30 * k):%Y-%m-%d %H:%M}',
        imerg_total=round(float((tot_cell[g.ilon, g.ilat] * w).sum()), 1),        # 15일 합 (면적가중)
        imerg_dmax=round(float(np.nanmax(ts.reshape(15, 48).sum(axis=1))), 1),    # KST 하루 합 최대 (면적가중)
        n_scene_missing=len(missing)))
out = pd.DataFrame(rows).sort_values('sgg_code')
assert len(out) == 229, len(out)
out.to_csv(os.path.join(ROOT, 'data/imerg_h1_sgg_2020.csv'), index=False, encoding='utf-8-sig')

# 3) 관측과 나란히 (점검용)
obs = pd.read_csv(os.path.join(ROOT, 'data/rain_sgg_2020.csv'), dtype={'sgg_code': str})
d = out.merge(obs[['sgg_code', 'rain_total', 'rain_dmax', 'rain_h1']], on='sgg_code', how='left')
lines = ['2020 장마 (KST 07-28 00시 ~ 08-12 00시): IMERG V07 Final 30분 강우 vs 기상청 관측 — 점검용 (보정용 아님)',
         f'장면 {N - len(missing)}/{N}. IMERG 값은 시군구 면적가중 평균(areamean)과 겹치는 칸 최대(cellmax).', '']
def cmp(a, b, label):
    x = d[[a, b]].dropna()
    r = x[a] / x[b].where(x[b] > 0)
    lines.append(f'{label}: n={len(x)} | 순위상관(Spearman) {x[a].corr(x[b], method="spearman"):.2f} | '
                 f'선형상관(Pearson) {x[a].corr(x[b]):.2f} | IMERG÷관측 중앙값 {r.median():.2f} '
                 f'(25% {r.quantile(.25):.2f}, 75% {r.quantile(.75):.2f}) | 관측 중앙값 {x[b].median():.1f}, IMERG 중앙값 {x[a].median():.1f}')
cmp('imerg_total', 'rain_total', '15일 합계 (229곳 관측 있음)')
cmp('imerg_dmax', 'rain_dmax', '하루 최대')
cmp('imerg_h1_areamean', 'rain_h1', '1시간 최대, 면적평균 (ASOS 있는 곳만)')
cmp('imerg_h1_cellmax', 'rain_h1', '1시간 최대, 칸 최대 (ASOS 있는 곳만)')
lines += ['', '1시간 최대 강우 분포 (229곳, mm): ' + ', '.join(f'{q:.0%} {out.imerg_h1_areamean.quantile(q):.1f}' for q in (0, .25, .5, .75, 1)),
          '칸 1~2개뿐인 시군구: ' + str(int((out.n_cells <= 2).sum())) + '곳',
          '', '예시 (관측 1시간 최대가 큰 순 8곳):',
          d.dropna(subset=['rain_h1']).sort_values('rain_h1', ascending=False).head(8)[
              ['시도', '시군구', 'rain_h1', 'imerg_h1_areamean', 'imerg_h1_cellmax', 'rain_dmax', 'imerg_dmax']].to_string(index=False)]
open(os.path.join(ROOT, 'verify/imerg_vs_obs_2020.txt'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
print('\n'.join(lines))

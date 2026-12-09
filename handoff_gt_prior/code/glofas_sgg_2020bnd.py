"""GloFAS v4 2020 장마: 칸별 사건 최대 유량 → 재현기간 → 시군구 집계 → FL 정답과 비교.
usage: python3 -I glofas_sgg.py <scratchpad>
"""
import json, re, sys, datetime as dt
import numpy as np, pandas as pd, netCDF4 as nc
from rasterio.transform import from_origin
from rasterio.features import geometry_mask
from shapely.geometry import shape, mapping
from shapely.ops import unary_union
from scipy.stats import spearmanr

SP = sys.argv[1]; dl = f'{SP}/dl'; G = f'{dl}/glofas'
d = nc.Dataset(f'{G}/hist_2020_0708.nc')
Q = np.ma.filled(d['avg_dis'][:].astype('float64'), np.nan)
lat = d['latitude'][:]; lon = d['longitude'][:]
t = [dt.datetime(1970, 1, 1) + dt.timedelta(seconds=int(s)) for s in d['valid_time'][:]]
# valid_time = 24시간 평균이 끝나는 시각. 하루 D의 평균 = valid_time D+1 00UTC
day = [x - dt.timedelta(days=1) for x in t]
ev = np.array([dt.datetime(2020, 7, 28) <= x <= dt.datetime(2020, 8, 11) for x in day])
pre = np.array([x < dt.datetime(2020, 7, 28) for x in day])
Qev = np.nanmax(Q[ev], 0); Qpre = np.nanmax(Q[pre], 0)
tmax = np.argmax(np.where(np.isnan(Q[ev]), -1, Q[ev]), 0)
evdays = [x for x, e in zip(day, ev) if e]


def sub(path, var, la='lat', lo='lon'):
    g = nc.Dataset(path); LA = g[la][:]; LO = g[lo][:]
    i = [int(np.argmin(np.abs(LA - v))) for v in lat]; j = [int(np.argmin(np.abs(LO - v))) for v in lon]
    assert np.allclose(LA[i], lat, atol=1e-6) and np.allclose(LO[j], lon, atol=1e-6)
    a = g[var][i[0]:i[-1] + 1, j[0]:j[-1] + 1]
    return np.ma.filled(a.astype('float64'), np.nan)


mu = sub(f'{G}/flood_threshold_glofas_v4_mu.nc', 'mu')
sg = sub(f'{G}/flood_threshold_glofas_v4_sigma.nc', 'sigma')
up = sub(f'{G}/uparea_glofas_v4_0.nc', 'uparea', 'latitude', 'longitude') / 1e6   # km²
up[up < 0] = np.nan


def rp(q):
    F = np.exp(-np.exp(-(q - mu) / sg))
    return np.clip(1 / np.clip(1 - F, 1e-6, None), 1, 1e6)


RPev = rp(Qev); RPpre = rp(Qpre)
res = 0.05
tr = from_origin(lon[0] - res / 2, lat[0] + res / 2, res, res)

SIDO = {'11': '서울특별시', '21': '부산광역시', '22': '대구광역시', '23': '인천광역시', '24': '광주광역시', '25': '대전광역시', '26': '울산광역시',
        '29': '세종특별자치시', '31': '경기도', '32': '강원도', '33': '충청북도', '34': '충청남도', '35': '전라북도', '36': '전라남도',
        '37': '경상북도', '38': '경상남도', '39': '제주특별자치도'}
gj = json.load(open(f'{dl}/sgg2020_229.geojson')); groups = {}
for ft in gj['features']:
    pr = ft['properties']; groups.setdefault((pr['시도'], pr['시군구']), []).append(shape(ft['geometry']))

base = pd.read_csv(f'{dl}/jrc_sgg_2020_m_bnd2020.csv')
lh = pd.read_csv(f'{dl}/lhasa_sgg_2020_m.csv')[['sgg_code', '침수', 'rain_dmax', 'mountain_ratio']]
base = base.merge(lh, on='sgg_code', how='left')
rows = []
for _, r in base.iterrows():
    geom = unary_union(groups[(r['시도'], r['시군구'])])
    ins = ~geometry_mask([mapping(geom)], out_shape=Qev.shape, transform=tr, all_touched=True)
    rec = {'sgg_code': r['sgg_code'], 'key': r['key'], 'n_cells': int(ins.sum())}
    for th in (100, 250, 500, 1000):
        m = ins & (up >= th) & np.isfinite(RPev)
        v = RPev[m]
        rec[f'n_riv{th}'] = int(m.sum())
        rec[f'rpmax{th}'] = float(v.max()) if v.size else 0.0
        rec[f'f2_{th}'] = float((v >= 2).mean()) if v.size else 0.0
        rec[f'f5_{th}'] = float((v >= 5).mean()) if v.size else 0.0
        rec[f'f20_{th}'] = float((v >= 20).mean()) if v.size else 0.0
    m = ins & (up >= 250) & np.isfinite(RPev)
    if m.any():
        k = np.argmax(np.where(m, RPev, -1))
        ii, jj = np.unravel_index(k, Qev.shape)
        rec.update(top_lat=float(lat[ii]), top_lon=float(lon[jj]), top_up=float(up[ii, jj]), top_Q=float(Qev[ii, jj]),
                   top_mu=float(mu[ii, jj]), top_sg=float(sg[ii, jj]), top_rp=float(RPev[ii, jj]),
                   top_Qpre=float(Qpre[ii, jj]), top_day=evdays[int(tmax[ii, jj])].strftime('%m-%d'))
    rows.append(rec)
o = pd.DataFrame(rows).merge(base[['sgg_code', 'fl_flag', 'n_records', 'frac_rp10', 'frac_rp100', 'frac_rp500', 'rain_total', 'rain_dmax', '침수', 'mountain_ratio', 'area_km2']],
                             on='sgg_code')
o['y'] = (o.fl_flag == 1).astype(int)

# JRC 이어붙이기 (RFM 흉내): 시군구 최대 사건 RP 이하에서 가장 큰 JRC 지도 → 그 지도의 잠기는 비율
jrc = pd.read_csv(f'{dl}/jrc_sgg_2020_bnd2020.csv')
rpc = [c for c in jrc.columns if re.fullmatch(r'frac_rp\d+', c)]
o = o.merge(jrc[['sgg_code'] + [c for c in rpc if c not in o.columns]], on='sgg_code', how='left')
avail = sorted(int(c[7:]) for c in rpc)


def pick(rpv):
    ok = [a for a in avail if a <= rpv]
    return ok[-1] if ok else 0


o['jrc_pick'] = o.rpmax500.map(pick)
o['rfm_frac'] = [r[f'frac_rp{p}'] if p else 0.0 for p, (_, r) in zip(o.jrc_pick, o.iterrows())]
o.to_csv(f'{dl}/glofas_sgg_2020_bnd2020.csv', index=False, encoding='utf-8-sig')


def auc(s, y):
    s = pd.Series(s).rank().values; y = np.asarray(y) > 0; n1 = y.sum(); n0 = (~y).sum()
    return float((s[y].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


out = {'days_event': [evdays[0].strftime('%m-%d'), evdays[-1].strftime('%m-%d')], 'n_event_days': int(ev.sum()),
       'grid': [len(lat), len(lon)], 'n_y': int(o.y.sum())}
S = {}
for c in ['rpmax100', 'rpmax250', 'rpmax500', 'rpmax1000', 'f2_250', 'f5_250', 'f20_250', 'f5_500', 'rfm_frac', 'frac_rp100', 'rain_total', 'rain_dmax']:
    S[c] = {'auc': auc(o[c], o.y), 'rho_house': float(spearmanr(o[c], o['침수']).correlation)}
out['scores'] = S
out['n_no_river'] = {th: int((o[f'n_riv{th}'] == 0).sum()) for th in (100, 250, 500, 1000)}
out['gt_no_river'] = {th: o.loc[(o[f'n_riv{th}'] == 0) & (o.y == 1), 'key'].tolist() for th in (250, 500)}
out['rp_dist'] = {f'rp>={k}': int((o.rpmax250 >= k).sum()) for k in (2, 5, 10, 20, 50, 100)}
out['rp_dist_gt'] = {f'rp>={k}': int(((o.rpmax250 >= k) & (o.y == 1)).sum()) for k in (2, 5, 10, 20, 50, 100)}
# 강 칸 전체에서 RP 분포
mriv = (up >= 250) & np.isfinite(RPev)
out['cells_riv250'] = int(mriv.sum())
out['cells_rp'] = {k: int((RPev[mriv] >= k).sum()) for k in (2, 5, 10, 20, 50, 100)}
# 강수 400mm 이상만
s4 = o[o.rain_total >= 400]
out['auc_wet400'] = {c: auc(s4[c], s4.y) for c in ['rpmax250', 'rpmax500', 'rfm_frac', 'rain_dmax']}
out['n_wet400'] = int(len(s4)); out['y_wet400'] = int(s4.y.sum())
for k in ['구례', '곡성', '담양', '남원', '하동', '합천', '이천', '아산']:
    rr = o[o.key.str.contains(k)]
    if len(rr): out[f'ex_{k}'] = {c: (None if pd.isna(v) else (float(v) if not isinstance(v, str) else v)) for c, v in rr.iloc[0].items()}
json.dump(out, open(f'{SP}/work/glofas_calc_bnd2020.json', 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps({k: out[k] for k in ['days_event', 'n_event_days', 'n_y', 'scores', 'n_no_river', 'gt_no_river', 'rp_dist', 'rp_dist_gt', 'cells_riv250', 'cells_rp', 'auc_wet400', 'n_wet400', 'y_wet400']}, ensure_ascii=False, indent=1))
for k in ['구례', '곡성', '담양', '남원', '하동', '이천']:
    e = out.get(f'ex_{k}')
    if e: print(k, {c: e.get(c) for c in ['y', '침수', 'n_riv250', 'rpmax250', 'rpmax500', 'top_up', 'top_Q', 'top_Qpre', 'top_mu', 'top_sg', 'top_rp', 'top_day', 'jrc_pick', 'rfm_frac']})
print(o.sort_values('rpmax250', ascending=False)[['key', 'y', '침수', 'rpmax250', 'top_up', 'top_day']].head(15).to_string())

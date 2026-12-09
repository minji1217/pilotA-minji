import json, re, sys
import numpy as np, pandas as pd, rasterio
from rasterio.mask import mask, raster_geometry_mask
from shapely.geometry import shape, mapping
from shapely.ops import unary_union
dl = sys.argv[1]
SIDO = {'11':'서울특별시','21':'부산광역시','22':'대구광역시','23':'인천광역시','24':'광주광역시','25':'대전광역시','26':'울산광역시','29':'세종특별자치시','31':'경기도','32':'강원도','33':'충청북도','34':'충청남도','35':'전라북도','36':'전라남도','37':'경상북도','38':'경상남도','39':'제주특별자치도'}
g = json.load(open(f'{dl}/sgg2020_229.geojson'))
groups = {}
for f in g['features']:
    p = f['properties']; groups.setdefault((p['시도'], p['시군구']), []).append(shape(f['geometry']))
geoms = {k: unary_union(v) for k, v in groups.items()}
gt = pd.read_excel('/home/user/kr_flood_data/풍수해_LS_FL_GT.xlsx', sheet_name='2020 장마(FL)', header=2)
if '시군구' not in gt.columns: gt['시군구'] = gt['muni_kr']
if 'n_records' not in gt.columns: gt['n_records'] = 0
rows = []
srcs = {rp: rasterio.open(f'{dl}/RP{rp}.tif') for rp in (10, 100, 500)}
pw = rasterio.open(f'{dl}/PW.tif'); sp = rasterio.open(f'{dl}/SP.tif')
print(srcs[100].nodata, srcs[100].res, srcs[100].bounds, file=sys.stderr)
for _, r in gt.iterrows():
    k = (r['시도'], r['시군구']); geom = geoms.get(k)
    rec = {'sgg_code': r['sgg_code'], '시도': k[0], '시군구': k[1], 'fl_flag': r['fl_flag'], 'n_records': r['n_records']}
    if geom is None:
        rec['match'] = 0; rows.append(rec); continue
    rec['match'] = 1
    for rp, s in srcs.items():
        try:
            gmask, tr, win = raster_geometry_mask(s, [mapping(geom)], crop=True)
        except ValueError:
            rec['match'] = 2; break
        a = s.read(1, window=win)
        perm = pw.read(1, window=win) == 1
        spur = sp.read(1, window=win) == 1
        inside = ~gmask
        land = inside & ~perm
        nd = s.nodata
        wetall = (a > 0) & (a != nd)
        wet = (wetall & land)[land]
        n = land.sum()
        rec['perm_km2'] = (inside & perm).sum() * (3/3600*111.32)**2 * np.cos(np.radians(geom.centroid.y))
        rec[f'spur_wet_rp{rp}'] = int((wetall & land & spur).sum())
        rec[f'mean_depth_rp{rp}'] = float(a[wetall & land].mean()) if (wetall & land).any() else 0.0
        rec['n_px'] = int(n)
        rec[f'frac_rp{rp}'] = wet.sum() / n if n else np.nan
        rec[f'wet_km2_rp{rp}'] = wet.sum() * (3/3600*111.32)**2 * np.cos(np.radians(geom.centroid.y)); rec['area_km2'] = n * (3/3600*111.32)**2 * np.cos(np.radians(geom.centroid.y))
    rows.append(rec)
out = pd.DataFrame(rows)
out.to_csv(f'{dl}/jrc_sgg_2020_bnd2020.csv', index=False, encoding='utf-8-sig')
print(out['match'].value_counts().to_dict())
print(out[out.match == 0][['시도', '시군구']].to_string())

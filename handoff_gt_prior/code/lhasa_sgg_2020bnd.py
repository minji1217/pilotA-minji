import json, glob, numpy as np, pandas as pd, netCDF4 as nc
from rasterio.transform import from_origin
from rasterio.features import geometry_mask
from shapely.geometry import shape, mapping
dl='dl'
files=sorted(glob.glob(f'{dl}/lhasa/d2020*.nc4'))
S=[]
for f in files:
    d=nc.Dataset(f); S.append(np.ma.filled(d['p_landslide'][0].astype('float64'),np.nan)); lat=d['lat'][:]; lon=d['lon'][:]
S=np.stack(S); nanall=np.isnan(S).all(0)
mx=np.nanmax(np.where(np.isnan(S),-1,S),0); mx[nanall]=np.nan
mean=np.nanmean(S,0); anyp=1-np.nanprod(1-S,0); anyp[nanall]=np.nan
res=1/120; tr=from_origin(lon[0]-res/2,lat[0]+res/2,res,res)
latc=np.asarray(lat); cellkm2=(res*111.32)**2*np.cos(np.deg2rad(latc))  # per row
g=json.load(open(f'{dl}/sgg2020_229.geojson'))
rows=[]
for f in g['features']:
    p=f['properties']; geom=shape(f['geometry'])
    inside=~geometry_mask([mapping(geom)],out_shape=mx.shape,transform=tr,all_touched=False)
    if inside.sum()==0: inside=~geometry_mask([mapping(geom)],out_shape=mx.shape,transform=tr,all_touched=True)
    v=mx[inside]; n=int(inside.sum()); nn=int(np.isnan(v).sum()); v0=np.nan_to_num(v,nan=0.0)
    rr,_=np.where(inside); ckm=cellkm2[rr].sum()
    rows.append({'sgg_code':p['sgg_code'],'시도':p['시도'],'시군구':p['시군구'],'n_cells':n,'cells_km2':ckm,'area_bnd_km2':p['area_bnd_km2'],'nan_frac':nn/n,
      'ls_max_mean':v0.mean(),'ls_dailymean_mean':np.nan_to_num(mean[inside],nan=0).mean(),'ls_any_mean':np.nan_to_num(anyp[inside],nan=0).mean(),
      'ls_frac_ge012':(v0>=0.12).mean(),'ls_cell_max':np.nanmax(v) if nn<n else np.nan})
out=pd.DataFrame(rows).sort_values('sgg_code')
out.to_csv(f'{dl}/lhasa_sgg_2020_bnd2020.csv',index=False,encoding='utf-8-sig')
old=pd.read_csv(f'{dl}/lhasa_sgg_2020.csv',encoding='utf-8-sig'); chk=pd.read_csv('wt_handoff/handoff_gt_prior/raw/lhasa_area_check.csv',encoding='utf-8-sig')
m=out.merge(old[['sgg_code','n_cells','ls_max_mean']],on='sgg_code',suffixes=('','_old')).merge(chk[['sgg_code','area_km2','cells_km2']].rename(columns={'cells_km2':'cells_km2_old'}),on='sgg_code')
m['ratio_new']=m.cells_km2/m.area_km2; m['ratio_old']=m.cells_km2_old/m.area_km2; m['bnd_vs_official']=m.area_bnd_km2/m.area_km2
m['d']=m.ls_max_mean-m.ls_max_mean_old
print('ratio old', m.ratio_old.describe()[['50%','min','max']].round(3).tolist(), 'new', m.ratio_new.describe()[['50%','min','max']].round(3).tolist())
print('boundary area / official', m.bnd_vs_official.describe()[['50%','min','max']].round(3).tolist())
print('|d| median',m.d.abs().median().round(4),'max',m.d.abs().max().round(3)); 
from scipy.stats import spearmanr; print('spearman old-new', round(spearmanr(m.ls_max_mean,m.ls_max_mean_old)[0],4))
print(m.reindex(m.d.abs().sort_values(ascending=False).index)[['시도','시군구','n_cells_old','n_cells','ls_max_mean_old','ls_max_mean']].head(6).to_string())
for nm in ['구례군','금천구','양천구','연수구','연천군','화천군','진안군']:
    r=m[m['시군구']==nm].iloc[0]; print(nm, r.n_cells_old, r.n_cells, round(r.ratio_old,3), round(r.ratio_new,3), round(r.ls_max_mean_old,3), round(r.ls_max_mean,3))
m.to_csv('dl/lhasa_bnd_compare.csv',index=False,encoding='utf-8-sig')

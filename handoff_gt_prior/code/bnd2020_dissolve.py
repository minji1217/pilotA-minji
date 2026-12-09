import geopandas as gpd, pandas as pd, sys
SIDO={'11':'서울특별시','21':'부산광역시','22':'대구광역시','23':'인천광역시','24':'광주광역시','25':'대전광역시','26':'울산광역시','29':'세종특별자치시','31':'경기도','32':'강원도','33':'충청북도','34':'충청남도','35':'전라북도','36':'전라남도','37':'경상북도','38':'경상남도','39':'제주특별자치도'}
g=gpd.read_file('up_bnd2020/x/bnd_sigungu_00_2020_2Q.shp',encoding='cp949')
g['시도']=g.SIGUNGU_CD.str[:2].map(SIDO)
g['시군구']=g.SIGUNGU_NM.str.split().str[0]
L=pd.read_csv('wt_handoff/handoff_gt_prior/data/lhasa_sgg_2020.csv',encoding='utf-8-sig')[['sgg_code','시도','시군구']]
d=g.dissolve(by=['시도','시군구'],as_index=False)[['시도','시군구','geometry']]
m=L.merge(d,on=['시도','시군구'],how='outer',indicator=True)
print(m._merge.value_counts().to_dict())
print(m[m._merge!='both'][['시도','시군구','_merge']].to_string())
out=gpd.GeoDataFrame(m[m._merge=='both'].drop(columns='_merge'),geometry='geometry',crs=g.crs)
out['area_bnd_km2']=out.geometry.area/1e6
o2=out.copy(); o2['geometry']=o2.geometry.simplify(5,preserve_topology=True)
o2.to_crs(4326).to_file('dl/sgg2020_229.geojson',driver='GeoJSON')
print(len(out), round(out.area_bnd_km2.sum()))

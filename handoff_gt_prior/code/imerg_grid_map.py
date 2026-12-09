import json,re,sys
import numpy as np,pandas as pd
from shapely.geometry import shape,box
from shapely.ops import unary_union
from shapely.strtree import STRtree
dl,out=sys.argv[1],sys.argv[2]
SIDO={'11':'서울특별시','21':'부산광역시','22':'대구광역시','23':'인천광역시','24':'광주광역시','25':'대전광역시','26':'울산광역시','29':'세종특별자치시','31':'경기도','32':'강원도','33':'충청북도','34':'충청남도','35':'전라북도','36':'전라남도','37':'경상북도','38':'경상남도','39':'제주특별자치도'}
MET=('서울특별시','부산광역시','대구광역시','인천광역시','광주광역시','대전광역시','울산광역시')
g=json.load(open(f'{dl}/muni.json'));groups={}
for f in g['features']:
    p=f['properties'];sd=SIDO[p['code'][:2]];nm=p['name']
    m=re.match(r'^(.+?시)(.+구)$',nm)
    if m and sd not in MET: nm=m.group(1)
    if nm=='청원군': nm='청주시'
    if sd=='인천광역시' and nm=='남구': nm='미추홀구'
    groups.setdefault((sd,nm),[]).append(shape(f['geometry']).buffer(0))
gt=pd.read_excel('/home/user/kr_flood_data/풍수해_LS_FL_GT.xlsx',sheet_name='2020 장마(FL)',header=2)
units=[];geoms=[]
for _,r in gt.iterrows():
    units.append((int(r['sgg_code']),r['시도'],r['muni_kr']));geoms.append(unary_union(groups[(r['시도'],r['muni_kr'])]))
tree=STRtree(geoms);rows=[]
for lon in np.round(np.arange(124.05,132.051,0.1),2):
    for lat in np.round(np.arange(33.05,39.051,0.1),2):
        c=box(lon-0.05,lat-0.05,lon+0.05,lat+0.05)
        for i in tree.query(c):
            a=geoms[i].intersection(c).area
            if a>0: rows.append((lon,lat,units[i][0],units[i][1],units[i][2],a/c.area,a/geoms[i].area))
d=pd.DataFrame(rows,columns=['lon','lat','sgg_code','시도','시군구','frac_of_cell','frac_of_sgg'])
d.to_csv(out,index=False,encoding='utf-8-sig')
s=d.groupby('sgg_code').agg(n=('lon','size'),cov=('frac_of_sgg','sum'))
print(len(d),'rows;',d.sgg_code.nunique(),'units; coverage min',s['cov'].min().round(4),'max',s['cov'].max().round(4))
print('units with 1-2 cells:',(s.n<=2).sum())

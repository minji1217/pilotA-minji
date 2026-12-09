import pandas as pd, io, re, csv, collections, datetime as dt, sys
sys.path.insert(0,'/tmp/claude-0/s/635471095157/scratchpad/work')
from fld_all import recs
import openpyxl
from openpyxl.styles import Font
OUT='/home/user/kr_flood_data/'
METRO=('서울특별시','부산광역시','대구광역시','인천광역시','광주광역시','대전광역시','울산광역시')
EV={'2020 장마':('2020',dt.datetime(2020,7,28),dt.datetime(2020,8,12),'pop_202007_clean.csv','2020-07'),
    '2022 8월 중부호우':('2022',dt.datetime(2022,8,8),dt.datetime(2022,8,18),'pop_202208_clean.csv','2022-08'),
    '2023 7월 호우':('2023',dt.datetime(2023,6,27),dt.datetime(2023,7,28),None,None)}
def ukey(n):
    n=n.replace('전북특별자치도','전라북도').replace('강원특별자치도','강원도')
    p=n.split()
    if p[0]=='세종특별자치시': return '세종특별자치시 세종시'
    if p[0]=='전남광주통합특별시': p[0]='광주광역시' if p[1] in ('동구','서구','남구','북구','광산구') else '전라남도'
    return ' '.join(p[:2]) if len(p)>=2 else None
def units(popfile):
    p=pd.read_csv(popfile,dtype=str); p['key']=p.name.map(ukey)
    p=p[p.key.notna()]
    # keep the 시 row for cities with 구 (2-token names), 구 rows for metros
    p=p[p.name.str.split().str.len().le(2)|p.name.str.startswith('세종')]
    p=p.drop_duplicates('key'); p['code5']=p.code.str[:5]
    return p.set_index('key')[['code5','pop','hh']]
# housing
h=pd.read_csv('house_sgg_2023.csv'); h['key']=(h.sido+' '+h.sgg).map(lambda n: ukey(' '.join(n.split()[:2]) if n.split()[0] not in METRO else n))
hh=h.groupby('key')[['total','단독주택']].sum(); hh['detached_ratio']=(hh['단독주택']/hh.total).round(4)
# static flood depth
S=pd.read_csv('static_100yr_all.csv',index_col=0)
# flood warning per event
imp=list(csv.reader(io.StringIO(open('../dl/fl/impact.csv','rb').read().decode('cp949'))))[1:]
def nst(s): return re.sub(r'\s','',s).replace('광주특별시','광주광역시').replace('부산시','부산광역시').replace('대구시','대구광역시')
st2sg=collections.defaultdict(set)
for _,s,a in imp:
    if len(a.split())>=2: st2sg[nst(s)].add(ukey(a.strip()))
def fl_event(S0,E0):
    ev=[r for r in recs if S0<=r[3]<E0]; by=collections.defaultdict(list)
    for off,s,raw,t,lvl,a in ev: by[(off,nst(s))].append((t,lvl,a))
    sg=collections.defaultdict(lambda:[0,0.0]); unm=set()
    for (off,s),L in by.items():
        L.sort(); cur=0; last=None; hrs=0; mx=0
        for t,lvl,a in L:
            if cur and last: hrs+=(t-last).total_seconds()/3600
            cur=0 if a=='해제' else lvl
            mx=max(mx,cur or 0); last=t
        if cur: hrs+=(E0-last).total_seconds()/3600
        if s not in st2sg: unm.add(s)
        for k in st2sg.get(s,()):
            sg[k][0]=max(sg[k][0],mx); sg[k][1]=max(sg[k][1],round(hrs,1))
    return sg,len(ev),len(by),unm
# flood trace
t=pd.read_csv('../up5/trace.csv',dtype=str)
bj=pd.read_csv(io.StringIO(open('../dl/code/bjd.csv','rb').read().decode('cp949')),dtype=str); bj.columns=['code','name','st']
sgb=bj[bj.code.str.endswith('00000')].copy(); sgb['c5']=sgb.code.str[:5]; sgb=sgb.sort_values('st').drop_duplicates('c5',keep='first')
c2n=dict(zip(sgb.c5,sgb.name))
t['key']=t.STDG_SGG_CD.map(c2n).map(lambda n: ukey(n) if isinstance(n,str) else None)
t['d']=pd.to_datetime(t.FLDN_BGNG_YMD,format='%Y%m%d',errors='coerce')
print('trace rows without key',t.key.isna().sum())
dm=pd.read_csv('wrn_dmg_2023.csv'); dm['key']=dm.name.str.replace('대구광역시 군위군','경상북도 군위군').map(ukey)
# ---- 2020 장마: 피해 엑셀 + 호우특보 ----
from wrn_ev import warn, unit
ws20=openpyxl.load_workbook('../up11/dmg2020.xlsx',data_only=True).active
ROW=dict(evac=2,dead=3,miss=4,inj=5,full=7,half=8,flood=9,sabang=48,river=31,sriver=33)
LAB={3:'사망',4:'실종',5:'부상',8:'반파',9:'침수',48:'사방'}
for r,l in LAB.items(): assert l in (ws20.cell(r,2).value, ws20.cell(r,3).value), (r,l)
d20=[]
for c in range(7,ws20.max_column+1,2):
    nm=ws20.cell(1,c).value; d={'name':nm}
    for k,r in ROW.items(): d[k]=float((ws20.cell(r,c+1).value if k=='evac' else ws20.cell(r,c).value) or 0)
    d20.append(d)
d20=pd.DataFrame(d20); d20['key']=d20.name.map(ukey)
tot={k:float((ws20.cell(r,6).value if k=='evac' else ws20.cell(r,5).value) or 0) for k,r in ROW.items()}
print('2020 피해 시군구',len(d20),'키 중복',d20.key.duplicated().sum(),'합계 일치',{k:(d20[k].sum(),tot[k]) for k in ['dead','miss','inj','evac','full','half','flood','sabang']})
res20,_,_=warn('../up11/wrn2020.csv',dt.datetime(2020,7,28),dt.datetime(2020,8,12))
AR=pd.read_csv(OUT+'area_forest_sgg.csv',index_col=0)
bold=Font(bold=True)
def sheet(wb,title,notes,cols,rows):
    ws=wb.create_sheet(title[:31])
    for n in notes: ws.append([n])
    ws.append([]); ws.append(cols)
    for c in ws[ws.max_row]: c.font=bold
    for r in rows: ws.append(r)
    ws.freeze_panes=ws.cell(row=len(notes)+3,column=4)
    for i,c in enumerate(cols): ws.column_dimensions[openpyxl.utils.get_column_letter(i+1)].width=max(12,min(28,len(str(c))*2))
wb1=openpyxl.Workbook(); wb1.remove(wb1.active); wb2=openpyxl.Workbook(); wb2.remove(wb2.active); wb3=openpyxl.Workbook(); wb3.remove(wb3.active)
NA='NA'
for title,(y,S0,E0,popf,ym) in EV.items():
    U=units(popf or 'pop_202208_clean.csv')
    rain=pd.read_csv(OUT+f'rain_sgg_{y}.csv',index_col=0)
    sg,nrec,nst_,unm=fl_event(S0,E0)
    tt=t[(t.d>=S0)&(t.d<E0)]; tc=tt.groupby('key').size()
    print(title,'units',len(U),'홍수특보 기록',nrec,'지점',nst_,'시군구',len(sg),'미매칭지점',sorted(unm)[:8],'| 침수흔적도',len(tt),'건',len(tc),'시군구')
    W20=None
    if y=='2023':
        keys=list(dm.key); D=dm.set_index('key')
    elif y=='2020':
        keys=list(U.index); D=d20.set_index('key'); print('2020 피해 시군구 중 인구표에 없는 키',[k for k in D.index if k not in U.index])
        W20={k:unit(res20,k) for k in keys}; print('2020 호우특보 미매칭',[k for k,v in W20.items() if v is None])
    else:
        keys=list(U.index); D=None
    r1=[];r2=[];r3=[]
    for k in keys:
        sd,sn=k.split()[0],k.split()[1]; code=U.code5.get(k,'')
        indmg = D is not None and k in D.index
        dmg=[int(D.loc[k,c]) for c in ['dead','miss','inj','evac','full','half','flood']] if indmg else ([0]*7 if D is not None else ['']*7)
        pop=[ym,int(U.loc[k,'pop']),int(U.loc[k,'hh'])] if popf and k in U.index else ['','','']
        hv=[int(hh.total.get(k)) if k in hh.index else '', float(hh.detached_ratio.get(k)) if k in hh.index else '']
        r1.append([sd,sn,code]+dmg+pop+hv+[float(AR.mountain_ratio[k]) if k in AR.index else '', bool(pop[1]!='' and hv[0]!=''), ('' if indmg or D is None else '피해 엑셀에 줄이 없어 0으로 채움 (피해 보고 없음)')])
        if W20 is not None: hw=[round(W20[k]['hw'],1),round(W20[k]['h2'],1)] if W20[k] else ['','']
        else: hw=[round(float(D.loc[k,'hw']),1),round(float(D.loc[k,'h2']),1)] if D is not None else ['','']
        fl=[sg[k][0],sg[k][1]] if k in sg else [0,0.0]
        st=[round(float(S.city_tot.get(k)),2) if k in S.index else '', round(float(S.river_tot.get(k)),2) if k in S.index else '']
        rn=[rain.rain_total.get(k),rain.rain_dmax.get(k),int(rain.filled.get(k,0)) if k in rain.index else ''] if k in rain.index else ['','','']
        rn=['' if (isinstance(v,float) and v!=v) else v for v in rn]
        r2.append([sd,sn,code,'']+hw+fl+st+['']+rn+([float(AR.area_km2[k]),int(AR.area_year[k])] if k in AR.index else ['','']))
        n=int(tc.get(k,0)); r3.append([code,sd,sn,1 if n>0 else NA,n,'행정안전부 침수흔적도' if n>0 else 'NA (침수흔적도에 기록 없음)', '기록이 없다는 것은 잠기지 않았다는 확인이 아니라 조사 기록이 없다는 뜻'])
    per=f'{S0:%Y.%m.%d}~{(E0-dt.timedelta(days=1)):%m.%d}'
    sheet(wb1,title,[f'{title} ({per}) — 시군구별 피해통계와 노출량 (지진 「시정촌별_통계데이터」와 같은 틀)',
        '0 = 피해 없음(확인됨) / 빈칸 = 아직 받지 않은 자료. 피해: 국민재난안전포털 자연재난상황통계(종합현황, 시군구). 인구·세대: 주민등록 인구통계(이벤트가 난 달). 주택 수·단독주택 비율: 통계청 SGIS 2023년 말 기준.',
        '# detached_ratio(단독주택 비율)는 지진 파일의 wooden_ratio 자리. mountain_ratio(산지 비율) = 지목이 임야인 땅의 면적 ÷ 전체 면적 (국토교통부 지적기본통계 2025년 말, 인천 중구·동구·서구는 2018년 값). 시군구코드는 '+('2020년 7월' if y=='2020' else '2022년 8월')+' 주민등록 기준.'],
        ['시도','시군구','시군구코드','사망','실종','부상','이재민','전파','반파','침수','pop_year_month','population','households_general','housing_units_2023','detached_ratio','mountain_ratio','exposure_ok','note'],r1)
    sheet(wb2,title,[f'{title} ({per}) — 시군구별 prior 재료와 강우량 (지진 「시정촌별_USGS」와 같은 틀)',
        'LS_prior: 산림청 산사태예측정보(API 심의 중). FL_prior: 아래 FL재료 네 칸을 합쳐 만들 값(합치는 규칙 미정). 홍수특보 등급 0=없음 1=주의보 2=경보, 금강홍수통제소 관할은 자료가 없어 0으로 보일 수 있음. 강우량: 기상청 AWS+ASOS 하루 단위, rain_filled=1은 관측소가 없어 광역시 평균으로 채운 값. rain_filled=2는 자기 관측소 기록이 일부 날짜만 있어, 빠진 날을 이웃 시군구 관측소 평균으로 채운 값 (2020년 장마의 평택: 8월 4~11일은 평택 관측소, 7월 28일~8월 3일은 화성·오산·용인·안성·천안·아산 13개 관측소 평균).','area_km2: 국토교통부 지적기본통계의 지목별 면적 합계 (area_year 기준).'],
        ['시도','시군구','시군구코드','LS_prior','FL재료_호우특보시간(h)','FL재료_호우경보시간(h)','FL재료_홍수특보최고등급','FL재료_홍수특보시간(h)','FL재료_도시침수100년(km2)','FL재료_하천범람100년(km2)','FL_prior','rain_total(mm)','rain_dmax(mm)','rain_filled','area_km2','area_year'],r2)
    sheet(wb3,title+'(FL)',[f'{title} — 침수 정답. 출처: 행정안전부 침수흔적도(2002~2022년). fl_flag: 1=기록 있음, NA=기록 없음(조사 범위 밖일 수 있음). 지진 파일의 lq_flag와 같은 규칙.'],
        ['sgg_code','시도','시군구','fl_flag','n_records','source','location_note'],r3)
    sheet(wb3,title+'(LS)',[f'{title} — 산사태 정답. 산림청 과거산사태 정보 API 심의 중이라 아직 비어 있음.'],['sgg_code','시도','시군구','ls_flag','source','location_note'],[])
wb1.save(OUT+'풍수해_시군구별_통계데이터.xlsx'); wb2.save(OUT+'풍수해_시군구별_prior재료_강우.xlsx'); wb3.save(OUT+'풍수해_LS_FL_GT.xlsx')
print('saved')
# 2020 분석용 표
U=units('pop_202007_clean.csv'); rain=pd.read_csv(OUT+'rain_sgg_2020.csv',index_col=0); sg,_,_,_=fl_event(dt.datetime(2020,7,28),dt.datetime(2020,8,12))
tt=t[(t.d>=dt.datetime(2020,7,28))&(t.d<dt.datetime(2020,8,12))]; tc=tt.groupby('key').size()
A=pd.DataFrame(index=U.index); A['pop']=U['pop'].astype(float); A['hh']=U['hh'].astype(float)
D=d20.set_index('key')
for c in ['dead','miss','inj','evac','full','half','flood','sabang','river','sriver']: A[c]=D[c].reindex(A.index).fillna(0)
A['in_dmg']=A.index.isin(D.index).astype(int)
A['rain']=rain.rain_total.reindex(A.index); A['dmax']=rain.rain_dmax.reindex(A.index)
A['hw']=[W['hw'] if (W:=unit(res20,k)) else None for k in A.index]; A['h2']=[W['h2'] if (W:=unit(res20,k)) else None for k in A.index]; A['wmx']=[W['mx'] if (W:=unit(res20,k)) else None for k in A.index]
A['fl_lv']=[sg[k][0] if k in sg else 0 for k in A.index]; A['fl_h']=[sg[k][1] if k in sg else 0 for k in A.index]
A['st_city']=S.city_tot.reindex(A.index); A['st_river']=S.river_tot.reindex(A.index)
A['gt']=(tc.reindex(A.index).fillna(0)>0).astype(int); A['houses']=hh.total.reindex(A.index)
A=A.join(AR[['area_km2','mountain_ratio']]); A.to_csv('ev2020.csv'); print('ev2020.csv',A.shape)

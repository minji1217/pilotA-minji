import csv, io, re, collections, datetime as dt
U='/root/.claude/uploads/6f0e601a-9d4a-5c41-93bf-4b28574da55f/'
def rd(f): return list(csv.reader(io.StringIO(open(U+f,'rb').read().decode('cp949'))))
recs=[]  # office, station, time, level(1/2/None), action
def act(s):
    s=s.replace(' ','')
    lvl=2 if '경보' in s else 1 if '주의보' in s else None
    a='해제' if '해제' in s else '변경' if '변경' in s else '발령'
    return lvl,a
def stn(s):
    m=re.search(r'(\S+?\([^)]*\))',s)
    return m.group(1) if m else None
for off,f in [('한강','72cc3181-fldfct.csv'),('낙동강','d0dbb8e4-present_1.csv')]:
    for r in rd(f)[1:]:
        if len(r)<4: continue
        t=dt.datetime.strptime(r[2].strip(),'%Y-%m-%d %H:%M')
        recs.append((off,stn(r[1]),r[1].strip(),t)+act(r[3]))
for r in rd('bb528e6e-flood_2026-12-07_1.csv')[1:]:
    if len(r)<3: continue
    t=dt.datetime.strptime(r[0].strip(),'%Y.%m.%d %H:%M')
    s=r[2].strip(); m=re.match(r'(.*?)(홍수.*)$',s)
    recs.append(('영산강',stn(m.group(1)),m.group(1).strip(),t)+act(m.group(2)))
# 금강 (12/9 업로드). 미호천교 -> 영향지역 표의 미호강교 (2022년 미호천->미호강 개명)
for r in list(csv.reader(io.StringIO(open('/tmp/claude-0/s/635471095157/scratchpad/up12/geum.csv','rb').read().decode('cp949'))))[1:]:
    if len(r)<6: continue
    t=dt.datetime.strptime(r[2].strip(),'%Y-%m-%d %H:%M')
    s=stn(r[3]); s=s.replace('(미호천교)','(미호강교)') if s else s
    recs.append(('금강',s,r[3].strip(),t)+act(r[5]))
if __name__=='__main__':
    for off in ['한강','낙동강','영산강','금강']:
        rr=[r for r in recs if r[0]==off]
        yrs=collections.Counter(r[3].year for r in rr)
        print(off,len(rr),min(r[3] for r in rr).date(),max(r[3] for r in rr).date())
        print('  years',sorted(yrs.items()))
        print('  no-station-format by year',sorted(collections.Counter(r[3].year for r in rr if r[1] is None).items()))
        print('  no-level by year',sorted(collections.Counter(r[3].year for r in rr if r[4] is None).items()))

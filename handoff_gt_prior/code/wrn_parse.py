import csv, io, re, sys, collections
def load(path):
    t=open(path,'rb').read().decode('cp949')
    return list(csv.DictReader(io.StringIO(t)))
ITEM=re.compile(r'\((\d+)\)\s*(.*?)(?=\s*/\s*\(\d+\)|$)', re.S)
def items(s):
    return {int(n):v.strip() for n,v in ITEM.findall(s or '')}
def split_areas(s):
    """'충청북도(진천. 음성). 전라남도(곡성)' -> [(시도, 구역)]; 괄호 없는 건 (None, 이름)"""
    out=[]; i=0; s=s.strip()
    for m in re.finditer(r'([^.()]+?)\(([^()]*(?:\([^()]*\)[^()]*)*)\)', s):
        pre=s[i:m.start()]
        for a in [x.strip() for x in pre.split('. ') if x.strip(' .')]:
            out.append((None,a.strip(' .')))
        sido=m.group(1).strip(' .')
        for a in [x.strip() for x in m.group(2).split('. ') if x.strip()]:
            out.append((sido,a))
        i=m.end()
    for a in [x.strip() for x in s[i:].split('. ') if x.strip(' .')]:
        out.append((None,a.strip(' .')))
    return out
def records(rows, region='전국'):
    for r in rows:
        if r['지역']!=region: continue
        t=items(r['발효시각']); a=items(r['해당지역'])
        for n in sorted(a):
            head,_,areas=a[n].partition(' : ')
            ht,_,when=t.get(n,'').partition(' : ')
            m=re.match(r'(.+?)(주의보|경보)\s*(\S+)$', head.strip())
            if not m:
                yield dict(tm=r['발표시간'],kind=head,level='',act='?',eff=when,sido=None,area=areas); continue
            for sido,area in split_areas(areas):
                yield dict(tm=r['발표시간'],kind=m.group(1).strip(),level=m.group(2),act=m.group(3),eff=when.strip(),sido=sido,area=area)
if __name__=='__main__':
    rows=load(sys.argv[1])
    print('rows',len(rows),'cols',list(rows[0].keys()))
    print('지역', collections.Counter(r['지역'] for r in rows).most_common())
    print('내용 비어있음', sum(1 for r in rows if not (r.get('내용') or '').strip()),'/',len(rows))
    rec=list(records(rows))
    print('records',len(rec))
    print('종류×수준×동작', collections.Counter((x['kind'],x['level'],x['act']) for x in rec).most_common(40))
    bad=[x for x in rec if x['act']=='?']; print('파싱 실패',len(bad), bad[:3])
    rain=[x for x in rec if x['kind']=='호우']
    print('호우 records',len(rain))
    print('시도', collections.Counter(x['sido'] for x in rain).most_common())
    print('괄호없는 구역', collections.Counter(x['area'] for x in rain if x['sido'] is None).most_common(30))
    areas=sorted({(x['sido'],x['area']) for x in rain})
    print('호우 구역 수',len(areas))
    for s in ['충청북도','경상북도','전라북도','서울','경기도']:
        print(s,[a for ss,a in areas if ss==s])
    # 전국 행이 지역 행의 합집합인지
    reg=collections.Counter()
    for r in rows:
        if r['지역']!='전국':
            for x in records([r],region=r['지역']):
                if x['kind']=='호우': reg[(x['tm'],x['level'],x['act'],x['sido'],x['area'])]+=1
    nat=collections.Counter((x['tm'],x['level'],x['act'],x['sido'],x['area']) for x in rain)
    print('전국only',len(set(nat)-set(reg)),'지역only',len(set(reg)-set(nat)), list(set(reg)-set(nat))[:5], list(set(nat)-set(reg))[:5])

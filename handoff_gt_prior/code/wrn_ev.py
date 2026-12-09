"""호우특보 CSV -> 구역별 (최고등급, 주의보 시간, 경보 시간), 이벤트 창으로 잘라서. wrn_join.py를 함수로 정리."""
import re, collections, datetime as dt, sys
sys.path.insert(0, '/tmp/claude-0/s/635471095157/scratchpad/work')
from wrn_parse import load, items
SEOUL = ['동남권', '동북권', '서남권', '서북권']
def pt(s):
    m = re.match(r'(\d+)년 (\d+)월 (\d+)일 (\d+)시 (\d+)분', s.strip())
    return dt.datetime(*map(int, m.groups())) if m else None
def groups(s):
    out = []; i = 0
    for m in re.finditer(r'([^.()]+?)\(([^()]*)\)', s):
        for a in [x.strip(' .') for x in s[i:m.start()].split('. ') if x.strip(' .')]: out.append((a, None, False))
        inner = m.group(2).strip(); exc = inner.endswith('제외')
        inner = re.sub(r'\s*제외$', '', inner)
        zs = [z.strip() for z in re.split(r'\.\s*', inner) if z.strip()]
        out.append((m.group(1).strip(' .'), zs, exc)); i = m.end()
    for a in [x.strip(' .') for x in s[i:].split('. ') if x.strip(' .')]: out.append((a, None, False))
    return out
def warn(path, S0, E0):
    rows = [r for r in load(path) if r['지역'] == '전국']
    raw = []; nested = []
    for r in rows:
        t = items(r['발효시각']); a = items(r['해당지역'])
        for n in a:
            head, _, areas = a[n].partition(' : ')
            areas = re.sub(r'신안\(흑산면\s*제외\)', '신안', areas)
            if re.search(r'\([^()]*\(', areas): nested.append(areas[:100])
            m = re.match(r'호우(주의보|경보)\s*(\S+)$', head.strip())
            if not m: continue
            when = pt(t.get(n, '').partition(' : ')[2]) or dt.datetime.strptime(r['발표시간'], '%Y-%m-%d %H:%M')
            raw.append((when, m.group(1), m.group(2), groups(areas)))
    zones = collections.defaultdict(set)
    for _, _, _, gs in raw:
        for sido, zs, exc in gs:
            if zs and not exc: zones[sido] |= set(zs)
    zones['서울'] |= set(SEOUL); zones['인천'] |= {'인천', '강화', '옹진'}
    def expand(gs):
        out = []
        for sido, zs, exc in gs:
            if zs is None:
                if sido in zones: out += [(sido, z) for z in zones[sido]]
                else: out.append((sido, sido))
            elif exc:
                ex = {z.replace('군', '') if sido == '인천' else z for z in zs}
                out += [(sido, z) for z in zones[sido] if z not in ex]
            else: out += [(sido, z) for z in zs]
        return out
    ev = collections.defaultdict(list)
    for when, level, act, gs in raw:
        for k in expand(gs): ev[k].append((when, level, act))
    def ov(a, b): return max(0.0, (min(b, E0) - max(a, S0)).total_seconds() / 3600)
    res = {}
    for k, L in ev.items():
        L.sort(key=lambda x: x[0]); lvl = 0; last = None; hrs = {1: 0.0, 2: 0.0}; mx = 0
        for t, level, act in L:
            if lvl and last:
                hrs[lvl] += ov(last, t)
                if ov(last, t) > 0: mx = max(mx, lvl)
            lvl = 0 if act == '해제' else (2 if level == '경보' else 1); last = t
        if lvl and last:
            hrs[lvl] += ov(last, E0)
            if ov(last, E0) > 0: mx = max(mx, lvl)
        res[k] = dict(mx=mx, h1=hrs[1], h2=hrs[2])
    return res, nested, len(raw)
SIDO = {'서울특별시': '서울', '부산광역시': '부산', '대구광역시': '대구', '인천광역시': '인천', '광주광역시': '광주', '대전광역시': '대전', '울산광역시': '울산', '세종특별자치시': '세종', '경기도': '경기도', '강원특별자치도': '강원도', '강원도': '강원도', '충청북도': '충청북도', '충청남도': '충청남도', '전북특별자치도': '전라북도', '전라북도': '전라북도', '전라남도': '전라남도', '경상북도': '경상북도', '경상남도': '경상남도', '제주특별자치도': '제주도'}
GU = {'동남권': '강남 서초 송파 강동', '동북권': '성동 광진 동대문 중랑 성북 강북 도봉 노원', '서남권': '양천 강서 구로 금천 영등포 동작 관악', '서북권': '종로 중 용산 은평 서대문 마포'}
JEJU = {'제주': ['제주도북부', '제주도동부', '제주도서부', '제주도산지'], '서귀포': ['제주도남부', '제주도동부', '제주도서부', '제주도산지']}
def lookup(res, name):
    sido, _, sgg = name.partition(' '); s = SIDO.get(sido); base = re.sub(r'(특별자치시|시|군|구)$', '', sgg) if sgg else ''
    if s == '서울':
        for z, g in GU.items():
            if base in g.split(): return [('서울', z)]
    if s == '인천': return [('인천', '강화')] if base == '강화' else [('인천', '옹진')] if base == '옹진' else [('인천', '인천')]
    if s == '대구' and base == '군위': return [('경상북도', '군위'), ('대구', '대구')]
    if s in ('부산', '대구', '광주', '대전', '울산', '세종'): return [k for k in res if k[0] == s]
    if s == '제주도': return [k for k in res if k[1] in JEJU.get(base, [])]
    ks = [k for k in res if k[0] == s and (k[1] == base or k[1].startswith(base + '평지') or (base == '울릉' and k[1].startswith('울릉')))]
    if s == '경상북도' and base in ('봉화', '영양', '울진'): ks.append(('경상북도', '경북북동산지'))
    if s == '강원도': ks += [k for k in res if k[0] == '강원도' and k[1].startswith(base)]
    return [k for k in ks if k in res]
def unit(res, name):
    ks = lookup(res, name)
    if not ks:
        sido, _, sgg = name.partition(' ')
        if '울릉' in sgg: ks = [k for k in res if '울릉' in k[1]]
        if not ks: return dict(mx=0, h2=0.0, hw=0.0)   # 이 기간에 특보 구역으로 한 번도 안 나온 시군구 = 특보 없음
    return dict(mx=max(res[k]['mx'] for k in ks), h2=max(res[k]['h2'] for k in ks), hw=max(res[k]['h1'] + res[k]['h2'] for k in ks))

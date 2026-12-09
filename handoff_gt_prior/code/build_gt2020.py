# Rebuild 2020 장마 (LS) and (FL) sheets of 풍수해_LS_FL_GT.xlsx in the earthquake LS_LF layout.
# Only evidence verified against original files goes in as 0/1. Everything else NA.
import pandas as pd, openpyxl, re, sys
from openpyxl.styles import Font, Alignment, PatternFill

S = '/tmp/claude-0/s/635471095157/scratchpad/'
GT = '/home/user/kr_flood_data/풍수해_LS_FL_GT.xlsx'

M = pd.read_csv(S + 'sggchk/master_2020.csv', dtype=str)
M['시도'] = M.key.str.split(' ').str[0]
M['muni_kr'] = M.key.str.split(' ', n=1).str[1]

# ---------- event damage table (국민재난안전포털, 2020.07.28~08.11, 시군구) ----------
d = pd.read_excel(S + 'up11/dmg2020.xlsx', header=None)
names = d.iloc[0]
ev = {}
for c in range(6, d.shape[1], 2):
    n = names[c]
    if not isinstance(n, str):
        continue
    g = lambda r, k=0: float(d.iloc[r, c + k]) if pd.notna(d.iloc[r, c + k]) else 0.0
    allz = all(g(r) == 0 and g(r, 1) == 0 for r in range(1, 69))
    ev[n.strip()] = dict(sab_n=g(47), sab_ha=g(47, 1), house_fl=g(8), total=g(68), allzero=allz)
key2code = dict(zip(M.key, M.code2020))
assert all(k in key2code for k in ev), [k for k in ev if k not in key2code]

# ---------- 2020 재해연보 [2.2] 시도 annual 사방 = 0 ----------
SIDO_ZERO = {'서울특별시', '대구광역시', '인천광역시', '제주특별자치도'}

SRC_EVT = ('국민재난안전포털 자연재난상황통계 종합현황(시군구), 기간 2020.07.28~2020.08.11, '
           '공공시설 「사방(개소/ha)」 행 (내려받은 파일 「2020-07-28_2020-08-11 … .xlsx」 48행) '
           '/ 칸 정의: 「자연재난조사 및 복구계획수립 요령」(행정안전부훈령 제85호, 2019.4.30. 시행본) 별표 '
           '「자) 산림청 소관시설」: "국ㆍ공ㆍ사유림 등 소유별로 구분조사 - 산사태, 계류보전, 사방댐 … '
           '일반 산림지역에서 발생한 산사태 등의 피해", "피해물량(㏊, ㎞, 개소, 본 등)" '
           '(https://www.law.go.kr/LSW/admRulLsInfoP.do?admRulSeq=2100000178129)')
SRC_YB = ('행정안전부 「2020 재해연보」 통계자료 [2.2] 시도별 피해 총괄, 공공시설 「사방(개소/ha)」 행 '
          '(2020년 1년 전체, 엑셀 49행; 국민재난안전포털 재해연보 게시판 「2020 재해연보 통계자료.zip」) '
          '/ 칸 정의는 위 요령 별표 「자) 산림청 소관시설」')
NOTE_INDEP = ' ※ 사방 칸은 집 피해와 같은 NDMS 보고에서 나온 다른 항목이라 완전히 독립된 출처는 아님.'

ls_rows = []
for _, m in M.iterrows():
    k, code = m.key, m.code2020
    r = dict(muni_code=code, muni_kr=m.muni_kr, 시도=m.시도, ls_flag=None, source='', location_note='',
             ls_type=None, ls_type_source='', sgg_code=code)
    e = ev.get(k)
    yb0 = m.시도 in SIDO_ZERO
    if e is not None:
        n, ha = e['sab_n'], e['sab_ha']
        if ha > 0:
            r.update(ls_flag=1, source=SRC_EVT,
                     location_note=f'표에 행 있음. 사방 {n:g}개소 / {ha:g}ha (이 기간 산림 산사태 면적이 잡힘).' + NOTE_INDEP,
                     ls_type='불명',
                     ls_type_source='사방 칸은 산림 산사태 면적만 세고 자연 사면·인공 사면, 산사태·토석류를 나누지 않음')
        elif n > 0:
            r.update(ls_flag=None, source=SRC_EVT,
                     location_note=f'사방 {n:g}개소인데 면적 0ha → 사방댐·계류보전 시설만 망가졌을 수 있어 산사태 여부를 못 정함 (NA).')
        else:
            src = SRC_EVT + (' / ' + SRC_YB if yb0 else '')
            r.update(ls_flag=0, source=src,
                     location_note=(('표에 행 있음(이 기간 총피해액 {:,.0f}천원 집계)'.format(e['total']) if e['total'] > 0 else
                                     '표에 행 있음(이 줄은 모든 칸이 0: 보고는 됐고 피해 없음으로 적힘)' if e['allzero'] else
                                     '표에 행 있음(피해액은 0, 이재민·농작물 등 다른 항목이 집계됨)') + '·사방 0개소/0ha '
                                    '= 산림 산사태 0. 지진 돗토리 "p.26表に行あり・林業欄空欄=林地崩壊0"과 같은 구조.'
                                    + (f' {m.시도} 2020년 한 해 전체 사방도 0개소/0ha.' if yb0 else '')
                                    + ' 인공 사면(도로 절개지·축대·공사장)은 이 칸에도, LS 정의에도 안 들어감.' + NOTE_INDEP))
    elif yb0:
        r.update(ls_flag=0, source=SRC_YB,
                 location_note=(f'이 시군구는 2020.7.28~8.11 시군구 표에 행이 없음. 그러나 {m.시도} 2020년 한 해 전체 '
                                '사방이 0개소/0ha이므로 시도 안의 모든 시군구가 0. 인공 사면은 이 칸에도, LS 정의에도 안 들어감.' + NOTE_INDEP))
    else:
        r.update(location_note='이 기간 시군구 피해표에 행이 없고 시도 연간 사방도 0이 아님 → 0/1 근거 없음 (NA).')
    ls_rows.append(r)
SRC_SEOUL = (' / 서울연구원 「서울인포그래픽스 제354호: 기후변화가 몰고온 재난, 산사태와 최근 강우 분석」(2024.7.16) p.2 [표 2] 서울 산사태와 연강수량: '
             '2020년 산사태 발생건수 0 (https://www.si.re.kr/bbs/view.do?key=2024100042&pstSn=2407160001, 첨부 「제354호_산사태_표.pdf」)'
             ' / 서울특별시의회 제296회 임시회 폐회중 주요업무보고(푸른도시국, 2020.9.8.) PDF p.25 「산사태 대책 상황실」: '
             '"피해 발생현황 : 없음 [\'20. 8. 18. 현재]", 관리대상 "122개 산지 내 산사태취약지역 및 사방시설" '
             '(서울특별시의회 누리집 www.smc.seoul.kr 의정자료 > 업무보고자료)')
for r in ls_rows:
    if r['시도'] == '서울특별시':
        r['source'] += SRC_SEOUL
        r['location_note'] += (' 서울연구원 2020년 서울 전체 산사태 0건, 푸른도시국 8.18 기준 산지 산사태 피해 없음과도 맞음 '
                               '(둘 다 시 전체 숫자라 구별 값은 없음, 도로 사면·축대·공사장은 범위 밖이고 LS 정의에서도 빠짐).')
LS = pd.DataFrame(ls_rows)

# ---------- FL ----------
old = pd.read_excel(GT, sheet_name='2020 장마(FL)', header=2, dtype={'sgg_code': str})
old = old.set_index('sgg_code')
cand = set(pd.read_csv(S + 'sggchk/fl_neg_candidates_100.csv', dtype=str).iloc[:, 0])

# flood-trace cause classification (keyword, my judgment)
t = pd.read_csv(S + 'up5/trace.csv', dtype=str)
t['d'] = pd.to_datetime(t.FLDN_BGNG_YMD, format='%Y%m%d', errors='coerce')
tr = t[(t.d >= '2020-07-28') & (t.d < '2020-08-12')].copy()
sub = {}
import json
try:
    sub = json.load(open(S + 'sggchk/subgu_to_city.json'))
except Exception:
    pass
codes = set(M.code2020)
tr['code'] = tr.STDG_SGG_CD.map(lambda c: c if c in codes else sub.get(c))
RIV = re.compile(r'범람|월류|제방|수위|댐|강물|하천')
INL = re.compile(r'내수|배수|배제|우수|역류|저지대|하수|구거')
def cls(s):
    s = s if isinstance(s, str) else ''
    s2 = s.replace('구거 및 배수구 범람', '배수구')
    a, b = bool(RIV.search(s2)), bool(INL.search(s2))
    return 'both' if a and b else 'riv' if a else 'inl' if b else 'unk'
tr['c'] = tr.FLDN_CS_DTL_NM.map(cls)
tc = tr.groupby('code').c.value_counts().unstack(fill_value=0)

SRC_HF = ('국민재난안전포털 자연재난상황통계 종합현황(시군구), 기간 2020.07.28~2020.08.11, 건물 > 주건물 > 「침수(동)」 행 '
          '(내려받은 파일 「2020-07-28_2020-08-11 … .xlsx」 9행) / 칸 정의: 「자연재난조사 및 복구계획수립 요령」(행정안전부훈령 제85호, 2019.4.30. 시행본) '
          '별표 "(2)주택침수": "주택 및 주거를 겸한 건축물(영세점포, 영세가내공장 등)의 주거생활 공간이 침수되어 수리하지 아니하고는 사용할 수 없는 '
          '침수피해자를 세대별로 조사", 빈집·부속건물 제외, 한 부지 2동 이상이면 1동만 '
          '(https://www.law.go.kr/LSW/admRulLsInfoP.do?admRulSeq=2100000178129)')
SRC_TR = '행정안전부 침수흔적도 (생활안전지도 공개 자료, 침수 시작일 2020.07.28~08.11인 기록)'
SISUL = ('서울시설공단_자동차전용도로 침수 기록 (공공데이터포털 15130537, CSV, 원문 확인) '
         'https://www.data.go.kr/data/15130537/fileData.do')
FL_NOTE = {
    '11560': ('2020-08-03·08-11 올림픽대로 여의상류IC, 08-05·08-09 여의상·하류IC 및 본선 침수.', '1 후보'),
    '11650': ('2020-08-05 올림픽대로 구반포지하차도 침수.', '1 후보'),
    '11170': ('2020-08-05 강변북로 한강철교 하부 침수 (위치→용산구는 내 지리 판단).', '1 후보'),
    '11200': ('2020-08-05 강변북로 성수대교북단지하차도, 동부간선 성수JC~내부분기점·장평교~장안철교 침수.', '1 후보'),
    '11500': ('2020-08-05 올림픽대로 화곡지하차도 침수 (화곡지하차도→강서구는 내 판단, 가장 불확실).', '1 후보'),
}
fl_rows = []
for _, m in M.iterrows():
    code = m.code2020
    o = old.loc[code]
    nrec = int(o.n_records) if pd.notna(o.n_records) else 0
    r = dict(muni_code=code, muni_kr=m.muni_kr, 시도=m.시도, fl_flag=None, source='', location_note='',
             fl_type=None, fl_type_source='', n_records=nrec, sgg_code=code)
    e = ev.get(m.key)
    if o.fl_flag == 1:
        c = tc.loc[code] if code in tc.index else pd.Series(dtype=int)
        riv, inl, both, unk = (int(c.get(x, 0)) for x in ('riv', 'inl', 'both', 'unk'))
        R, I = riv + both, inl + both
        typ = '혼재' if R and I else '하천범람' if R else '내수침수' if I else '불명'
        hf = e['house_fl'] if e else 0
        r.update(fl_flag=1, source=SRC_TR + ' / ' + SRC_HF, location_note=f'침수흔적도 기록 {nrec}건 (이 기간 침수 시작), 피해표 주택 침수 {hf:g}동.',
                 fl_type=typ,
                 fl_type_source=(f'침수흔적도 「침수원인상세」 칸을 낱말로 나눔(내 판단): 하천 쪽 {riv}건, 내수 쪽 {inl}건, '
                                 f'둘 다 적힘 {both}건, 원인 불명·빈칸 {unk}건. 하천 쪽=범람·월류·제방·수위·댐, 내수 쪽=내수·배수·배제·우수·역류·저지대·하수'))
    elif code in cand:
        note = '음성 후보 100곳(침수흔적도 기록 없음 + 이 기간 주택 침수 0동). 2026-12-09 문헌 조사에서 "침수 없음" 근거를 못 찾음 → NA.'
        src = ''
        if code in FL_NOTE:
            txt, tag = FL_NOTE[code]
            src = SISUL
            note = (f'{txt} 시설공단 설명: 한강·중랑천 수위 상승으로 생긴 침수. 하천구역 안 도로가 강물에 잠긴 것이라 '
                    f'FL(하천범람)로 셀지 정해야 해서 NA 유지 ({tag}). 0은 확실히 아님.')
        elif code in ('11215', '11710', '11740'):
            note += (' 서울시 한강사업본부 글에 "2020년 뚝섬·여의도·난지 일부 고지대를 뺀 11개 한강공원 전체 침수"가 있다는 '
                     '검색 요약을 봤지만 원문을 못 열었음(사이트 차단). 맞으면 0은 아님.')
        elif code == '41110':
            note += (' 2020-08-02 언론 검색 요약에 "수원 권선구 세류동 주택 3가구 침수"가 있으나 원문 미확인이고 '
                     '최종 집계(주택 침수 0동)와 다름. 0은 주지 않음.')
        elif code in ('50110', '50130'):
            src = '제주특별자치도_자연재해발생현황 (공공데이터포털 15045691, 원문 확인)'
            note += (' 이 표의 "7.28.~8.11. 집중호우" 행은 사망·실종·부상·재산피해가 모두 0이지만 일최대강우량도 0으로 적혀 있어 '
                     '0이 빈칸 대신 쓰인 것으로 보이고, 도 전체 한 줄에 침수 항목도 없음 → 0 근거로 부족.')
        elif code in ('11470', '11320'):
            note += ' 안양천·중랑천 둔치 침수 검색 요약만 있음(원문 미확인).'
        r.update(source=src, location_note=note)
    else:
        hf = e['house_fl'] if e else 0
        assert hf > 0, m.key
        r.update(fl_flag=1, source=SRC_HF,
                 location_note=(f'침수흔적도 기록은 없지만 이 기간 주택 침수 {hf:g}동이 집계됨 → 집이 잠겼으므로 FL 1. '
                                '주택 침수는 2026-12-09부터 모델 피해 칸에서 빼고 정답에만 씀.'),
                 fl_type='불명', fl_type_source='주택 침수 숫자는 하천범람·내수침수를 나누지 않음')
    fl_rows.append(r)
FL = pd.DataFrame(fl_rows)

print('LS', LS.ls_flag.value_counts(dropna=False).to_dict())
print('LS by sido 0:', LS[LS.ls_flag == 0].시도.value_counts().to_dict())
print('FL', FL.fl_flag.value_counts(dropna=False).to_dict(), FL.fl_type.value_counts(dropna=False).to_dict())

if '--write' not in sys.argv:
    sys.exit()

wb = openpyxl.load_workbook(GT)
def put(name, title, df):
    idx = wb.sheetnames.index(name)
    del wb[name]
    ws = wb.create_sheet(name, idx)
    ws['A1'] = title
    ws['A1'].font = Font(bold=True)
    cols = list(df.columns)
    for j, c in enumerate(cols, 1):
        ws.cell(3, j, c).font = Font(bold=True)
        ws.cell(3, j).fill = PatternFill('solid', fgColor='EEEEEE')
    for i, row in enumerate(df.itertuples(index=False), 4):
        for j, v in enumerate(row, 1):
            if v is None or (isinstance(v, float) and pd.isna(v)) or v == '':
                continue
            ws.cell(i, j, v)
    widths = dict(muni_code=10, muni_kr=14, 시도=12, ls_flag=8, fl_flag=8, source=60, location_note=70,
                  ls_type=9, fl_type=9, ls_type_source=40, fl_type_source=40, n_records=10, sgg_code=10)
    for j, c in enumerate(cols, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(j)].width = widths.get(c, 12)
    for row in ws.iter_rows(min_row=4):
        for cell in row:
            cell.alignment = Alignment(wrap_text=False, vertical='top')
    ws.freeze_panes = 'D4'

put('2020 장마(LS)',
    '2020 장마(2020.07.28~08.11) — 산사태 정답. 지진 LS_LF 파일 형식. ls_flag: 1=근거 있음, 0=공식 표에서 0 확인(돗토리 규칙과 같은 구조), 빈칸=NA(근거 없음). '
    'LS 정의 = 자연 사면(산지) 산사태 + 토석류, 인공 사면(도로 절개지·축대·공사장)은 뺌 (2026-12-09 결정). 1·0은 원문 파일을 직접 열어 확인한 것만. ls_type: 자연/혼재/불명.', LS)
put('2020 장마(FL)',
    '2020 장마(2020.07.28~08.11) — 침수 정답. 지진 LS_LF 파일 형식. fl_flag: 1=침수흔적도 기록 있음 또는 피해표 주택 침수 > 0 (주택 침수는 모델 피해 칸에서 빼고 정답에만 씀), 0=공식 문서로 하천범람·내수침수 둘 다 없음 확인, 빈칸=NA. '
    '기록이 없다는 이유로 0을 주지 않음. fl_type: 하천범람/내수침수/혼재/불명.', FL)
wb.save(GT)
print('written')

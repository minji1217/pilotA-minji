"""사용자 결정(2026-12-09 "올려"): 서울시 원본 침수흔적도 근거 5곳을 fl_flag=1 로 올림.

대상: 11110 종로, 11320 도봉, 11500 강서, 11590 동작, 11650 서초
- 근거: data/seoul_trace_2020_jangma.csv (서울시 원본 흔적도, 2020 장마 51건 중 해당 구 기록)
- fl_type: 기존 규칙(build_gt2020.py)과 같게 원인 칸 낱말로 나눔. 하천 쪽=범람·월류·제방·수위·댐,
  내수 쪽=내수·배수·배제·우수·역류·저지대·하수. 둘 다 → 혼재, 하천만 → 하천범람, 내수만 → 내수침수, 없음 → 불명.
- 기존 NA 시절의 source/location_note 는 location_note 뒤 [이전 기록] 으로 남김.
- fl_review_status 앞에 '반영' 표시. 여러 번 돌려도 결과가 같음.

실행: python -I code/apply_seoul_trace_promote_20261209.py <handoff_gt_prior 폴더>
"""
import sys, os
import openpyxl
import pandas as pd

base = sys.argv[1]
xl = os.path.join(base, 'data/풍수해_LS_FL_GT.xlsx')
rec = pd.read_csv(os.path.join(base, 'data/seoul_trace_2020_jangma.csv'), dtype={'sgg_code': str})

TARGET = ['11110', '11320', '11500', '11590', '11650']
RIV = ('범람', '월류', '제방', '수위', '댐')
INL = ('내수', '배수', '배제', '우수', '역류', '저지대', '하수')
SRC = ('서울특별시 2020년 침수흔적도 SHP (서울 열린데이터광장, 사용자 업로드 2026-12-09), '
       "재해명 F_DISA_NM='2020년 7.28~8.11 호우' 기록 / 원본 점검: verify/seoul_trace_2020_check.txt")
DONE = '반영: fl_flag=1 (사용자 결정 12-09, 서울시 원본 흔적도)'

wb = openpyxl.load_workbook(xl)
ws = wb['2020 장마(FL)']
H = 3
hdr = {ws.cell(H, c).value: c for c in range(1, ws.max_column + 1)}


def get(r, k):
    return ws.cell(r, hdr[k]).value


def put(r, k, v):
    ws.cell(r, hdr[k]).value = v


for r in range(H + 1, ws.max_row + 1):
    code = str(get(r, 'muni_code'))
    if code not in TARGET:
        continue
    s = rec[rec.sgg_code == code]
    riv = inl = both = unk = 0
    for c in s.F_RSN_DTL.astype(str):
        a, b = any(w in c for w in RIV), any(w in c for w in INL)
        if a and b: both += 1
        elif a: riv += 1
        elif b: inl += 1
        else: unk += 1
    R, I = riv + both, inl + both
    typ = '혼재' if R and I else '하천범람' if R else '내수침수' if I else '불명'
    recs = ' / '.join(f'{z.F_ZONE_NM} ({z.F_RSN_DTL}, {z.F_AREA:g} m², 침수심 {z.F_SHIM:g} m)' for z in s.itertuples())
    area = s.F_AREA.sum()

    prev_note = get(r, 'location_note') or ''
    if prev_note.startswith('[서울시 원본 흔적도 반영]'):     # 다시 돌릴 때: 처음 남긴 이전 기록만 유지
        prev_note = prev_note.split('[이전 기록] ', 1)[1] if '[이전 기록] ' in prev_note else ''
        prev_src = ''
    else:
        prev_src = get(r, 'source') or ''
        prev_note = (f'source: {prev_src} / location_note: {prev_note}') if (prev_src or prev_note) else ''

    put(r, 'fl_flag', 1)
    put(r, 'source', SRC)
    put(r, 'location_note',
        f'[서울시 원본 흔적도 반영] 2020 장마 기록 {len(s)}건, 면적 합 {area:,.1f} m²: {recs}. '
        f'모두 동네 지번 필지이고 하천 폴리곤(15165046)과 겹침 '
        + ('0%' if (s.river_frac.fillna(0) == 0).all() else
           ', '.join(f'{z.F_ZONE_NM} {z.river_frac:.0%}' for z in s.itertuples() if z.river_frac and z.river_frac > 0) + ', 나머지 0%')
        + ' → 제내지 침수(둔치 아님). 행안부 침수흔적도(DSSP-IF-00117)에는 2020 서울 기록 0건이라 빠져 있던 곳.'
        + (f' [이전 기록] {prev_note}' if prev_note else ''))
    put(r, 'fl_type', typ)
    put(r, 'fl_type_source',
        f'서울시 원본 흔적도 원인 칸(F_RSN_DTL)을 낱말로 나눔(내 판단, 기존 규칙과 같음): 하천 쪽 {riv}건, 내수 쪽 {inl}건, '
        f'둘 다 적힘 {both}건, 원인 불명·빈칸·"기타" {unk}건. 하천 쪽=범람·월류·제방·수위·댐, 내수 쪽=내수·배수·배제·우수·역류·저지대·하수')
    put(r, 'source_type', '침수흔적도(서울시 원본)')
    put(r, 'verify_status', '원문 확인 (서울시 원본 SHP 직접 열어 확인, 하천 폴리곤 겹침 계산)')
    st = get(r, 'fl_review_status') or ''
    if not st.startswith(DONE):
        put(r, 'fl_review_status', DONE + ' | ' + st)

wb.save(xl)
x = pd.read_excel(xl, sheet_name='2020 장마(FL)', header=2, dtype={'muni_code': str})
print(x.fl_flag.value_counts(dropna=False).to_dict())
print(x.source_type.value_counts().to_dict())
print(x[x.muni_code.isin(TARGET)][['muni_code', 'muni_kr', 'fl_flag', 'fl_type', 'source_type']].to_string())

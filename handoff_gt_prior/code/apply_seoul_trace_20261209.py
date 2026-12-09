"""서울시 원본 침수흔적도(2020 장마) → GT 엑셀 '2020 장마(FL)' 시트에 근거 칸 추가.

- fl_flag 는 바꾸지 않음 (사용자 결정 대기).
- 새 칸: fl_flag_trace_seoul (서울시 원본 흔적도에 2020 장마 기록 있으면 1, 없으면 빈칸=NA)
         fl_trace_seoul_note  (지번·원인·면적·침수심·하천 겹침)
- 지금 NA 인 5곳(종로·도봉·강서·동작·서초)은 fl_review_* 칸에 '1 후보'를 덧붙임 (기존 글 유지).
- 여러 번 돌려도 결과가 같음 (표식 '[서울시 원본 흔적도]' 로 중복 방지).

실행: python -I code/apply_seoul_trace_20261209.py <handoff_gt_prior 폴더>
"""
import sys, os, copy
import openpyxl
import pandas as pd

base = sys.argv[1]
xl = os.path.join(base, 'data/풍수해_LS_FL_GT.xlsx')
rec = pd.read_csv(os.path.join(base, 'data/seoul_trace_2020_jangma.csv'), dtype={'sgg_code': str})

MARK = '[서울시 원본 흔적도]'
SRC = ('서울특별시 2020년 침수흔적도 SHP (서울 열린데이터광장, 사용자 업로드 2026-12-09, '
       "재해명 F_DISA_NM='2020년 7.28~8.11 호우', 166건 중 51건; 이 세션에서 원본 확인). "
       '행안부 침수흔적도(DSSP-IF-00117)에는 2020년 서울 기록 0건')
DATE = '2026-12-09'
NEW5 = {'11110', '11320', '11500', '11590', '11650'}


def note_for(code):
    s = rec[rec.sgg_code == code]
    parts = []
    for _, r in s.iterrows():
        d = f"{r.F_ZONE_NM} ({r.F_RSN_DTL}, {r.F_AREA:g} m², 침수심 {r.F_SHIM:g} m, {r.F_SAT_YMD}~{r.F_END_YMD}"
        if r.river_frac and r.river_frac > 0:
            d += f", 하천 폴리곤 겹침 {r.river_frac:.0%}"
        parts.append(d + ')')
    return f"{MARK} {len(s)}건: " + ' / '.join(parts)


wb = openpyxl.load_workbook(xl)
ws = wb['2020 장마(FL)']
H = 3
hdr = {ws.cell(H, c).value: c for c in range(1, ws.max_column + 1)}
for name in ('fl_flag_trace_seoul', 'fl_trace_seoul_note'):
    if name not in hdr:
        c = ws.max_column + 1
        ws.cell(H, c).value = name
        src = ws.cell(H, c - 1)
        ws.cell(H, c)._style = copy.copy(src._style)
        hdr[name] = c

codes = set(rec.sgg_code)
n1 = 0
for r in range(H + 1, ws.max_row + 1):
    code = str(ws.cell(r, hdr['muni_code']).value)
    if not code.startswith('11'):
        continue
    if code in codes:
        ws.cell(r, hdr['fl_flag_trace_seoul']).value = 1
        ws.cell(r, hdr['fl_trace_seoul_note']).value = note_for(code) + ' | 출처: ' + SRC
        n1 += 1
    else:
        ws.cell(r, hdr['fl_flag_trace_seoul']).value = None
        ws.cell(r, hdr['fl_trace_seoul_note']).value = (
            'NA (서울시 원본 흔적도에 2020 장마 기록 없음. 흔적도에 없다는 것은 "침수 없음" 문서가 아니라 0 근거 아님) | 출처: ' + SRC)

    if code in NEW5:
        def orig(col):
            old = ws.cell(r, hdr[col]).value
            old = '' if old is None else str(old)
            if old.startswith(MARK):  # 이미 넣었으면 앞에 붙인 부분을 떼고 원래 글만
                old = old.split(' | ', 1)[1] if ' | ' in old else ''
            return old

        def put(col, new, sep=' | '):
            old = orig(col)
            ws.cell(r, hdr[col]).value = (MARK + ' ' + new + (sep + old if old else ''))
        had_floodway = bool(orig('fl_review_status'))
        put('fl_review_status', '1 후보 (fl_flag 미변경, 사용자 결정 대기)' + (' + 기존 둔치 재검토 대기' if had_floodway else ''))
        put('fl_review_evidence_type', '침수흔적도(서울시 원본): 동네 지번 필지 침수')
        put('fl_review_proposed', '1 (서울시 원본 흔적도 근거)')
        put('fl_review_sources', SRC)
        put('fl_review_note', note_for(code).replace(MARK + ' ', '') + '. [내 판단] 주소가 모두 지번(동네 필지)이고 하천 폴리곤과 거의 안 겹쳐 제내지 침수로 보임'
            + (' (강서 개화동 656만 22% 겹침)' if code == '11500' else '')
            + '. 둔치 규칙상 "일반 도로·주택·농경지 침수는 FL 포함"에 해당. 단 서울만 원본 흔적도로 보강되므로 보강 전/후 민감도 같이 보고 권장.')
        ws.cell(r, hdr['fl_review_date']).value = DATE

wb.save(xl)
print('fl_flag_trace_seoul=1:', n1, '/ 서울 행 갱신 완료, review 5곳:', sorted(NEW5))

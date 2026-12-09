"""2020 장마(LS) 시트에 산림청 과거산사태 API(15074816) 대조 결과를 적는다. ls_flag 는 바꾸지 않는다.

- 새 칸 4개: ls_api_n(건수), ls_api_ha(면적), ls_api_emd(읍면 목록), ls_api_note
- ls_flag=1 인 86곳: location_note 에 읍면 위치를 채우고 verify_status 의 "API 아직 못 받음" 문장을 대조 결과로 바꿈
- 사방 개소>0·ha=0 이던 8곳: API 에 산사태가 있음 → 1 후보로만 적음 (사용자 결정 대기)
apply_ls_sabang_20261209.py 와 forest_api_to_sgg_2020.py 를 먼저 돌린 뒤에 돌린다. 여러 번 돌려도 결과 같음.
쓰는 법: python3 apply_ls_api_20261209.py <handoff_gt_prior 폴더>
"""
import copy
import sys

import openpyxl
import pandas as pd
from openpyxl.styles import Alignment

ROOT = sys.argv[1]
PATH = f'{ROOT}/data/풍수해_LS_FL_GT.xlsx'
a = pd.read_csv(f'{ROOT}/data/ls_forest_api_sgg_2020.csv', dtype={'sgg_code': str}).set_index('sgg_code')
past = pd.read_csv(f'{ROOT}/raw/forest_api_2020/past_lndsl_2020_raw.csv', dtype=str).fillna('')
assert (past.lndslDsstrNm == '7.28.~8.11.').sum() == 1899

wb = openpyxl.load_workbook(PATH)
ws = wb['2020 장마(LS)']
head = [c.value for c in ws[3]]
for name in ['ls_api_n', 'ls_api_ha', 'ls_api_emd', 'ls_api_note']:
    if name not in head:
        c = ws.cell(row=3, column=len(head) + 1, value=name); ref = ws.cell(row=3, column=1)
        c.font, c.fill, c.alignment, c.border = (copy.copy(ref.font), copy.copy(ref.fill), copy.copy(ref.alignment), copy.copy(ref.border))
        ws.column_dimensions[openpyxl.utils.get_column_letter(len(head) + 1)].width = 50 if name in ('ls_api_emd', 'ls_api_note') else 12
        head.append(name)
ci = {n: i + 1 for i, n in enumerate(head)}
get = lambda r, n: ws.cell(row=r, column=ci[n]).value
def put(r, n, v):
    ws.cell(row=r, column=ci[n], value=v).alignment = Alignment(wrap_text=True, vertical='top')

SRC_API = ('산림청_과거산사태 정보 오픈API (data.go.kr 15074816), 재해년도 2020·재해명 "7.28.~8.11." 1,899줄 1,194.215ha. '
           '사용자가 2026-12-09 자기 PC에서 받음 (raw/forest_api_2020/past_lndsl_2020_raw.csv)')
OLD_TAIL = '2020년 산림청 과거산사태 API(15074816'
n86 = n8 = 0
for r in range(4, ws.max_row + 1):
    code = str(get(r, 'muni_code'))
    x = a.loc[code]
    if x.api_n <= 0:
        continue
    put(r, 'ls_api_n', int(x.api_n)); put(r, 'ls_api_ha', float(x.api_ha)); put(r, 'ls_api_emd', x.api_emd)
    same = '개소 수가 피해표 사방 칸과 같음' if x.api_n == x.sabang_n else f'피해표 사방 칸은 {x.sabang_n:g}개소'
    if str(get(r, 'ls_flag')) == '1':
        put(r, 'ls_api_note', f'{SRC_API}. 이 시군구: {int(x.api_n)}건 / {x.api_ha:g}ha, 읍면 {int(x.api_emd_n)}곳. {same} '
                              f'(사방 {x.sabang_ha:g}ha). 두 자료는 같은 신고에서 나온 기록이라 독립 확인은 아님.')
        note = get(r, 'location_note') or ''
        note = note.replace('읍면동 위치는 이 표에 없음(산림청 과거산사태 기록을 받으면 채움).',
                            f'위치(산림청 과거산사태 API, 읍면): {x.api_emd}.')
        put(r, 'location_note', note)
        vs = get(r, 'verify_status') or ''
        if OLD_TAIL in vs:
            vs = vs[:vs.index(OLD_TAIL)] + ('2020년 산림청 과거산사태 API(15074816) 대조(12-09): 사방 ha>0 인 86곳이 모두 API 산사태 목록에 있음, '
                                            '개소 수 같은 곳 68/86, 개소 순위상관 0.997, 면적 순위상관 0.963.')
        put(r, 'verify_status', vs)
        n86 += 1
    else:
        assert get(r, 'ls_flag') is None, code
        put(r, 'ls_api_note', f'{SRC_API}. 이 시군구: {int(x.api_n)}건 / {x.api_ha:g}ha, 읍면 {int(x.api_emd_n)}곳. '
                              f'피해표 사방 칸은 {x.sabang_n:g}개소 / 0ha 라서 "계류보전·사방댐만일 수 있다"고 NA 로 뒀던 곳인데, '
                              'API 에는 산사태 면적이 있음 → ls_flag 1 후보 (사용자 결정 대기, 지금은 NA).')
        put(r, 'verify_status', '1 후보: 산림청 과거산사태 API 에 산사태 기록 있음 (사용자 결정 대기, 지금은 NA)')
        n8 += 1

t = ws.cell(row=1, column=1)
if '[12-09 API 대조]' not in t.value:
    t.value += (' [12-09 API 대조] 사용자가 PC에서 받은 2020년 과거산사태 API 로 대조함: API 산사태 94곳 = 사방 ha>0 86곳(전부 포함) + 사방 개소>0·ha=0 8곳. '
                'ls_api_* 4칸에 건수·면적·읍면을 적음. 8곳은 1 후보(결정 대기). 앞의 "아직 못 받음"은 대조 전 상태.')
wb.save(PATH)
flags = [get(r, 'ls_flag') for r in range(4, ws.max_row + 1)]
print('86곳 보강', n86, '| 8곳 후보 기록', n8, '| ls_flag 1 =', sum(str(f) == '1' for f in flags),
      '| 0 =', sum(str(f) == '0' for f in flags), '| NA =', sum(f is None for f in flags))

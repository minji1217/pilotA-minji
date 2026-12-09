"""2020 장마(LS) 시트: 산사태 정답의 주 근거를 산림청 과거산사태 API(15074816)로 바꾼다 (사용자 결정 2026-12-09).

- ls_flag=1 : API 에 재해명 "7.28.~8.11." 기록이 있는 94곳 (기존 사방 86곳 + 사방 개소>0·ha=0 이던 8곳)
- source    : API 를 주 근거, 피해표 사방 칸을 보조 근거로 적음
- 0(서울 25곳)과 나머지 NA 는 그대로. API 에 줄이 없다는 이유로 0 을 주지 않음.
apply_ls_sabang_20261209.py → forest_api_to_sgg_2020.py → apply_ls_api_20261209.py 다음에 돌린다. 여러 번 돌려도 결과 같음.
쓰는 법: python3 apply_ls_api_main_20261209.py <handoff_gt_prior 폴더>
"""
import sys

import openpyxl
import pandas as pd
from openpyxl.styles import Alignment

ROOT = sys.argv[1]
PATH = f'{ROOT}/data/풍수해_LS_FL_GT.xlsx'
a = pd.read_csv(f'{ROOT}/data/ls_forest_api_sgg_2020.csv', dtype={'sgg_code': str}).set_index('sgg_code')
wb = openpyxl.load_workbook(PATH)
ws = wb['2020 장마(LS)']
head = [c.value for c in ws[3]]
ci = {n: i + 1 for i, n in enumerate(head)}
get = lambda r, n: ws.cell(row=r, column=ci[n]).value
def put(r, n, v):
    ws.cell(row=r, column=ci[n], value=v).alignment = Alignment(wrap_text=True, vertical='top')

SRC = ('[주] 산림청_과거산사태 정보 오픈API (data.go.kr 15074816), 재해년도 2020·재해명 "7.28.~8.11." '
       '(사용자가 2026-12-09 자기 PC에서 받음, raw/forest_api_2020/past_lndsl_2020_raw.csv) '
       '/ [보조] 국민재난안전포털 자연재난상황통계 종합현황(시군구) 2020.07.28~08.11 공공시설 「사방(개소/ha)」 행 '
       '/ 칸 정의: 행정안전부 「2020 재해연보」 109·110·120쪽, 「자연재난조사 및 복구계획수립 요령」 별표 자) 산림청 소관시설')
VERIFY = ('원문 확인: API 원자료(사용자 PC에서 받은 CSV)와 피해표를 직접 대조. API 산사태 94곳 = 사방 ha>0 86곳 + 사방 개소>0·ha=0 8곳, '
          '개소 순위상관 0.997, 면적 순위상관 0.963 (verify/forest_api_vs_sabang_2020.txt). '
          '두 자료는 같은 신고에서 나온 기록이라 서로 독립 확인은 아님. 집 피해 숫자와도 같은 NDMS 신고 체계.')
MARK = '[12-09 산림청 API 양성] '
n_new = n_all = 0
for r in range(4, ws.max_row + 1):
    code = str(get(r, 'muni_code')); x = a.loc[code]
    if x.api_n <= 0:
        assert str(get(r, 'ls_flag')) != '1', code          # API 에 없는데 1 인 곳은 없어야 함
        continue
    assert str(get(r, 'ls_flag')) != '0', code              # 서울 0 과 겹치지 않음
    was = get(r, 'ls_flag')
    put(r, 'ls_flag', 1)
    put(r, 'source', SRC)
    sab = (f'피해표 사방 {x.sabang_n:g}개소 / {x.sabang_ha:g}ha' if x.dmg_row == 1 else '피해표에 줄 없음')
    old = get(r, 'location_note') or ''
    base = old.split('(이전 메모: ', 1)[1].rstrip(')') if '(이전 메모: ' in old else old
    put(r, 'location_note', f'{MARK}산림청 과거산사태 API: {int(x.api_n)}건 / {x.api_ha:g}ha, 읍면 {int(x.api_emd_n)}곳 ({x.api_emd}). '
                            f'보조: {sab}. (이전 메모: {base})')
    put(r, 'ls_type', '불명')
    put(r, 'ls_type_source', 'API 와 피해표 모두 산사태와 토석류를 나누지 않음 → 불명')
    put(r, 'source_type', '산림청 과거산사태 API(주) + 피해통계 사방 칸(보조)')
    put(r, 'verify_status', VERIFY)
    if was is None:
        put(r, 'ls_api_note', (get(r, 'ls_api_note') or '').replace('→ ls_flag 1 후보 (사용자 결정 대기, 지금은 NA).',
                                                                     '→ 12-09 사용자 결정으로 ls_flag=1.'))
        n_new += 1
    n_all += 1

t = ws.cell(row=1, column=1)
if '[12-09 API 주 근거]' not in t.value:
    t.value += (' [12-09 API 주 근거] 사용자 결정: 산사태 정답의 주 근거를 산림청 과거산사태 API 로 바꿈. ls_flag=1 은 API 에 "7.28.~8.11." 기록이 있는 94곳 '
                '(사방 86곳 + 사방 개소>0·ha=0 이던 8곳). 사방 칸은 보조 근거. 0 은 서울 25곳 그대로, API 에 줄이 없는 곳은 NA.')
wb.save(PATH)
flags = [get(r, 'ls_flag') for r in range(4, ws.max_row + 1)]
print('1 인 곳', n_all, '(새로 1:', n_new, ') | ls_flag 1 =', sum(str(f) == '1' for f in flags),
      '| 0 =', sum(str(f) == '0' for f in flags), '| NA =', sum(f is None for f in flags))

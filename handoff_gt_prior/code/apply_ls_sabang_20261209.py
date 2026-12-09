"""2020 장마(LS) 시트: 피해표 사방 면적(ha) > 0 인 86곳에 ls_flag=1 을 준다 (사용자 결정 2026-12-09).

근거 (verify/jaehae_yb2020_sabang.txt, verify/yor2019.txt)
  - 산림청 소관 항목 중 ha 로 세는 것은 산사태뿐 (계류보전은 km, 사방댐은 개소).
  - 2020 재해연보 109쪽이 이 사건을 "산사태 2,274개소(1,134㏊)"라고 적음. 피해표 사방 합계 1,125.75ha.
  - 개소 > 0 인데 ha = 0 인 8곳은 계류보전·사방댐만일 수 있어 NA 그대로.
  - 사방 0/0 인 곳은 0 을 주지 않음 (GT 0 규칙). 서울 25곳의 0 은 따로 확인한 문서 근거라 그대로.
한계: 사방 칸은 집 피해와 같은 NDMS 신고에서 나온 기록이고, 산림청 산사태 기록과도 같은 신고라 독립 확인은 아님.

쓰는 법: python3 apply_ls_sabang_20261209.py <data폴더>/풍수해_LS_FL_GT.xlsx   (여러 번 돌려도 결과 같음)
"""
import sys

import openpyxl
from openpyxl.styles import Alignment

PATH = sys.argv[1]
wb = openpyxl.load_workbook(PATH)
ws = wb['2020 장마(LS)']
head = [c.value for c in ws[3]]
ci = {n: i + 1 for i, n in enumerate(head)}


def get(r, name):
    return ws.cell(row=r, column=ci[name]).value


def put(r, name, v):
    ws.cell(row=r, column=ci[name], value=v).alignment = Alignment(wrap_text=True, vertical='top')


SRC = ('국민재난안전포털 자연재난상황통계 종합현황(시군구), 기간 2020.07.28~2020.08.11, 공공시설 「사방(개소/ha)」 행 '
       '/ 칸 정의 확인: 행정안전부 「2020 재해연보」 109·110·120쪽 (verify/jaehae_yb2020_sabang.txt), '
       '「자연재난조사 및 복구계획수립 요령」 별표 자) 산림청 소관시설 (verify/yor2019.txt)')
API_NOTE = ('보강 근거(다른 해): 메인 세션이 2023년 7월 호우에서 산림청 「최근 5년간 전국 산사태 발생 이력」(data.go.kr 15125006)과 '
            '피해표 사방 칸을 맞춰 봄 — 64곳 중 63곳이 개소 수까지 같고, 사방 ha>0 인 60곳은 모두 산림청 산사태 목록에 있으며, 면적 순위상관 0.957. '
            '2020년 산림청 과거산사태 API(15074816: 재해년도·재해명·시도·시군구·읍면·피해면적) 기록은 아직 못 받음 '
            '(활용 승인됨, 사용자 PC 실행 대기 → 받으면 읍면 위치와 건수를 채우고 86곳과 대조).')
MARK = '[12-09 사방 면적 양성] '
n1 = 0
for r in range(4, ws.max_row + 1):
    cand = get(r, 'ls_cand_sabang')
    if str(cand) != '1':
        continue
    n, ha = float(get(r, 'sabang_n') or 0), float(get(r, 'sabang_ha') or 0)
    assert ha > 0, (get(r, 'muni_code'), n, ha)
    assert get(r, 'ls_flag') in (None, 1, '1'), get(r, 'muni_code')          # 서울 0 과 겹치지 않음
    put(r, 'ls_flag', 1)
    put(r, 'source', SRC)
    old = get(r, 'location_note') or ''
    if not old.startswith(MARK):
        old = (MARK + f'피해표 사방 {n:g}개소 / {ha:g}ha. 면적(ha)은 산림 산사태 면적으로 확인됨 → 산사태 있음. '
               '읍면동 위치는 이 표에 없음(산림청 과거산사태 기록을 받으면 채움). (이전 메모: ' + old + ')')
    put(r, 'location_note', old)
    put(r, 'ls_type', '불명')
    put(r, 'ls_type_source', '피해표는 산사태와 토석류를 나누지 않음 → 불명')
    put(r, 'source_type', '피해통계(사방 면적)')
    put(r, 'verify_status', '원문 확인 (피해표 직접 내려받음, 칸 정의는 2020 재해연보·요령 원문으로 확인). '
                            '집 피해와 같은 NDMS 신고에서 나온 항목이라 독립 출처는 아님. ' + API_NOTE)
    n1 += 1

t = ws.cell(row=1, column=1)
if '[12-09 사방]' not in t.value:
    t.value += (' [12-09 사방] 사용자 결정으로 사방 면적(ha) > 0 인 86곳을 ls_flag=1 로 올림 (ha 는 산림 산사태 면적: 2020 재해연보·요령 원문 확인). '
                '개소 > 0·ha = 0 인 8곳과 사방 0/0 인 곳은 NA 그대로. 앞 문장의 "ls_flag에 안 씀"은 12-09 이전 상태.')
if '[12-09 API]' not in t.value:
    t.value += ' [12-09 API] ' + API_NOTE
wb.save(PATH)
flags = [get(r, 'ls_flag') for r in range(4, ws.max_row + 1)]
print('바꾼 줄', n1, '| ls_flag 1 =', sum(str(f) == '1' for f in flags), '| 0 =', sum(str(f) == '0' for f in flags),
      '| NA =', sum(f is None for f in flags))

"""2020 장마 LS·FL 시트의 모든 행에 "왜 1 / 왜 0 / 왜 NA 인지"를 지진 LS_LF 파일 형식으로 채운다 (사용자 지시 2026-12-09).

지진 파일 형식 (2000 돗토리 시트 기준, 메인 세션이 확인해 전달)
  1 행 : source = 문헌·자료 이름과 위치, location_note = 거기서 찾은 것
  0 행 : source = 0 근거 문헌, location_note = 왜 0 인지, type = NA, type_source = "flag=0 이라 판정 대상 아님"
  NA 행: source = "NA (이유)", location_note = 무엇을 찾아봤고 왜 판단 못 했는지, type = NA, type_source = "flag=NA 라 판정 대상 아님"
라벨(ls_flag, fl_flag)은 바꾸지 않는다. 원문·원자료에 없는 내용은 적지 않는다.
쓰는 법: python3 fill_reasons_20261209.py <handoff_gt_prior 폴더>   (여러 번 돌려도 결과 같음)
"""
import collections
import re
import sys

import openpyxl
import pandas as pd
from openpyxl.styles import Alignment

ROOT = sys.argv[1]
PATH = f'{ROOT}/data/풍수해_LS_FL_GT.xlsx'
api = pd.read_csv(f'{ROOT}/data/ls_forest_api_sgg_2020.csv', dtype={'sgg_code': str}).set_index('sgg_code')
master = pd.read_csv(f'{ROOT}/raw/master_2020.csv', dtype=str)
key2code = dict(zip(master.key, master.code2020))
v = pd.read_excel(f'{ROOT}/raw/dmg2020.xlsx', header=None)
dmg = {}
for j, h in enumerate(v.iloc[0]):
    if isinstance(h, str) and ' ' in h:
        dmg[key2code[h]] = dict(house=float(v.iat[8, j] or 0), farm=float(v.iat[20, j] or 0), crop=float(v.iat[25, j] or 0),
                                total=float(v.iat[68, j] or 0))
wb = openpyxl.load_workbook(PATH)
count = collections.Counter()


def tools(ws):
    head = [c.value for c in ws[3]]; ci = {n: i + 1 for i, n in enumerate(head)}
    get = lambda r, n: ws.cell(row=r, column=ci[n]).value
    def put(r, n, val):
        ws.cell(row=r, column=ci[n], value=val).alignment = Alignment(wrap_text=True, vertical='top')
    return get, put


def strip_old(note):
    return re.sub(r'\s*\(이전 메모: .*\)\s*$', '', note or '', flags=re.S)


# ═══ LS ═══════════════════════════════════════════════════════════════════
ws = wb['2020 장마(LS)']; get, put = tools(ws)
API = '산림청 과거산사태 API(data.go.kr 15074816) 2020년 재해명 "7.28.~8.11." 1,899줄'
TABLE = '국민재난안전포털 자연재난상황통계 종합현황(시군구) 2020.07.28~08.11'
for r in range(4, ws.max_row + 1):
    code = str(get(r, 'muni_code')); x = api.loc[code]; flag = get(r, 'ls_flag')
    row = f'피해표에 줄 있음·사방 {x.sabang_n:g}개소/{x.sabang_ha:g}ha' if x.dmg_row == 1 else '피해표에 이 시군구 줄 없음'
    warn = (f'산림청 산사태 예측정보(15074800) 기간 안 주의보 {int(x.pred_주의보_n)}·경보 {int(x.pred_경보_n)}줄, '
            f'예보발령(15074798) 주의보 {int(x.issue_주의보_n)}·경보 {int(x.issue_경보_n)}줄')
    if str(flag) == '1':
        put(r, 'location_note', strip_old(get(r, 'location_note'))); count['LS 1: 산림청 API(주)+사방 칸(보조)'] += 1
    elif str(flag) == '0':
        base = (get(r, 'location_note') or '').split(' [12-09 추가 확인]')[0]
        put(r, 'location_note', base + f' [12-09 추가 확인] {API}에 서울특별시 줄 없음(2020년 전체 2,348줄에도 없음). {row}.')
        put(r, 'ls_type', 'NA')
        put(r, 'ls_type_source', 'ls_flag=0(산사태가 확인되지 않음)이라 사면 종류 판정 대상 아님')
        count['LS 0: 서울, "없음"을 적은 문서 2건'] += 1
    else:
        if x.dmg_row == 1:
            put(r, 'source', 'NA (산사태 "없음"을 적은 문서 없음: 산림청 API에 이 사건 줄 없음, 피해표 사방 0개소/0ha는 0 근거로 쓰지 않음)')
            why = ('API는 산사태가 난 곳만 적는 목록이라 줄이 없는 것이 "0이라고 적힌 칸"은 아님. 사방 0개소/0ha도 신고되지 않았거나 '
                   '공원시설 구역(환경부 소관)에서 난 산사태가 빠질 수 있어 "없음" 확정 근거로 쓰지 않기로 함(GT 0 규칙). '
                   '서울처럼 "피해 없음"을 적은 별도 문서는 확인된 것이 없음')
            count['LS NA: 피해표 줄 있음·사방 0/0, API 줄 없음'] += 1
        else:
            put(r, 'source', 'NA (조사 기록 없음: 산림청 API에 이 사건 줄 없음, 피해표에 시군구 줄 없음)')
            why = ('API는 산사태가 난 곳만 적는 목록이고, 피해표에는 이 시군구 줄 자체가 없어 조사 대상이었는지 확인할 수 없음. '
                   '"피해 없음"을 적은 별도 문서는 확인된 것이 없음')
            count['LS NA: 피해표 줄 없음, API 줄 없음'] += 1
        put(r, 'location_note', f'확인한 자료: ① {API}에 이 시군구 줄 없음 ② {TABLE}: {row} ③ {warn} (예측·발령은 위험 알림이지 발생 기록이 아님). '
                                f'왜 NA인가: {why} → 산사태 여부 판단 불가.')
        put(r, 'ls_type', 'NA')
        put(r, 'ls_type_source', 'ls_flag=NA(산사태 여부를 판단할 기록 없음)이라 사면 종류 판정 대상 아님')
        put(r, 'source_type', 'NA')
        put(r, 'verify_status', '원자료 확인: 산림청 API(사용자 PC에서 받은 CSV)와 피해표를 직접 확인. 0·1 어느 쪽 근거도 아님')
t = ws.cell(row=1, column=1)
if '[12-09 형식]' not in t.value:
    t.value += (' [12-09 형식] 지진 LS_LF 파일처럼 1·0·NA 모든 행에 source(근거, NA는 "NA (이유)")와 location_note(찾은 것 / 왜 0인지 / 왜 판단 못 했는지)를 채움. '
                '0·NA 행의 ls_type은 NA. 이 뒤의 내용이 최신이고, 앞쪽의 "아직 못 받음", "ls_flag에 안 씀" 문장은 지난 상태.')

# ═══ FL ═══════════════════════════════════════════════════════════════════
ws = wb['2020 장마(FL)']; get, put = tools(ws)
TRACE = '침수흔적도(재난안전데이터공유플랫폼 DSSP-IF-00117, raw/trace.csv) 이 기간 침수 시작 기록 0건'
FW = {'11170', '11200', '11320', '11470', '11500', '11545', '11560', '11650'}
NEG = {'11140', '50110', '50130'}
T_NA = 'fl_flag=NA(침수 여부 미확인)이라 침수 종류 판정 대상 아님'
for r in range(4, ws.max_row + 1):
    code = str(get(r, 'muni_code')); flag = get(r, 'fl_flag')
    if str(flag) == '1':
        st = get(r, 'source_type')
        if st == '문헌(제내지)':
            put(r, 'location_note', strip_old(get(r, 'location_note')))
        count[f'FL 1: {st}'] += 1
        continue
    d = dmg.get(code)
    row = (f'피해표({TABLE})에 줄 있음: 주택 침수 {d["house"]:g}동, 농경지 {d["farm"]:g}ha, 농작물 {d["crop"]:g}ha, 총피해액 {d["total"]:,.0f}천원'
           if d else f'피해표({TABLE})에 이 시군구 줄 없음')
    old = get(r, 'location_note') or ''
    while old.startswith('[NA 이유]'):               # 이 스크립트가 전에 쓴 글이면 [세부 기록] 뒤만 남김 (다시 돌려도 안 쌓이게)
        old = old.split('[세부 기록] ', 1)[1] if '[세부 기록] ' in old else ''
    old = old.replace('음성 후보 100곳(침수흔적도 기록 없음 + 이 기간 주택 침수 0동). 2026-12-09 문헌 조사에서 "침수 없음" 근거를 못 찾음 → NA.', '').strip()
    rev = get(r, 'fl_review_note') or ''; rsrc = get(r, 'fl_review_sources') or ''
    while rev and old.startswith(rev):               # 전에 붙인 검토 메모가 앞에 남아 있으면 떼어 냄
        old = old[len(rev):].lstrip(' /')
    if code in FW:
        put(r, 'source', 'NA (하천구역·둔치 쪽 침수만 확인됐거나 잠긴 위치가 불명: 둔치 규칙 결정 대기) / 확인한 자료: ' + rsrc)
        note = (f'[NA 이유] 찾은 침수 기록이 하천 둔치·산책로·하천구역 안 도로이거나 위치가 원문으로 확정되지 않음. '
                f'둔치만 잠긴 것을 FL로 셀지는 교수님 결정 대기라 1을 주지 않았고, 단순 둔치 침수를 빼더라도 자동으로 0을 주지 않음. '
                f'{TRACE}, {row}. [세부 기록] {rev}' + (f' / {old}' if old else ''))
        count['FL NA: 둔치·하천구역 침수(정의 결정 대기)'] += 1
    elif code in NEG:
        put(r, 'source', 'NA (침수 "없음" 쪽 문서가 있으나 범위가 불명이거나 원문 미확인: 음성 유력 후보) / 확인한 자료: ' + rsrc)
        note = (f'[NA 이유] "침수 피해 없음" 쪽 자료가 있지만 0 조건(세는 범위와 항목이 분명한 공식 표의 0칸, 또는 피해 없음 명시 문서)을 채우는지 확인되지 않음. '
                f'{TRACE}, {row}. [세부 기록] {rev}' + (f' / {old}' if old else ''))
        count['FL NA: 음성 유력 후보(범위 불명·원문 미확인)'] += 1
    elif code == '27230':
        put(r, 'source', 'NA (기사에 고립·역류 기록은 있으나 생활권 침수로 확증되지 않음: 추가 검증 대상) / 확인한 자료: ' + rsrc)
        note = f'[NA 이유] 기사 내용이 제내지 도로·주택·농경지 침수로 하나하나 확증되지 않음. {TRACE}, {row}. [세부 기록] {rev}'
        count['FL NA: 대구 북구(추가 검증 대상)'] += 1
    else:
        put(r, 'source', 'NA (침수 기록도 "침수 없음" 문서도 없음: 침수흔적도 0건, ' + ('피해표 주택 침수 0동' if d else '피해표에 시군구 줄 없음') + ')')
        seoul = ' 서울은 시의회 물순환안전국 업무보고(2020 행정사무감사)에 시 전체 합계(주택침수 31건)만 있고 구별 값이 없음.' if code.startswith('11') else ''
        note = (f'[NA 이유] 확인한 자료: ① {TRACE} ② {row} ③ "침수 없음"을 적은 공식 문서를 찾지 못함(12-09 조사).{seoul} '
                f'침수 기사를 시군구마다 모두 찾아본 것은 아님. 흔적도 미등록과 주택 침수 0동만으로는 "침수 없음"을 줄 수 없음'
                f'(도로·농경지 침수는 두 자료에 잡히지 않음, GT 0 규칙) → 침수 여부 판단 불가.' + (f' [세부 기록] {old}' if old else ''))
        put(r, 'source_type', 'NA')
        put(r, 'verify_status', '원자료 확인: 침수흔적도와 피해표를 직접 확인. 0·1 어느 쪽 근거도 아님')
        count['FL NA: 기록 없음(' + ('피해표 줄 있음·주택 침수 0동' if d else '피해표 줄 없음') + ')'] += 1
    put(r, 'location_note', note); put(r, 'fl_type', 'NA'); put(r, 'fl_type_source', T_NA)
t = ws.cell(row=1, column=1)
if '[12-09 형식]' not in t.value:
    t.value += (' [12-09 형식] 지진 LS_LF 파일처럼 1·NA 모든 행에 source(근거, NA는 "NA (이유)")와 location_note(찾은 것 / 왜 판단 못 했는지)를 채움. '
                'NA 행의 fl_type은 NA. fl_flag 0은 아직 0곳.')
wb.save(PATH)
for k, n in sorted(count.items()):
    print(f'{n:4d}  {k}')

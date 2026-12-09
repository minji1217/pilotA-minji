"""2020 장마 LS 시트: sabang_note 의 "사방 0 = 산림 산사태 0" 문장을 "0 후보(확정 아님)" 로 고치고,
ls_neg_group 칸(A/B/C/D 네 묶음)을 더한다. ls_flag 는 바꾸지 않는다 (사용자 지시 2026-12-09).
쓰는 법: python3 fix_sabang_note_20261209.py <handoff_gt_prior 폴더>   (여러 번 돌려도 결과 같음)
"""
import sys
import openpyxl
import pandas as pd
from openpyxl.styles import Alignment

ROOT = sys.argv[1]
PATH = f'{ROOT}/data/풍수해_LS_FL_GT.xlsx'
grp = pd.read_csv(f'{ROOT}/verify/ls_neg_candidates_2020.csv', dtype={'muni_code': str})
G = dict(zip(grp.muni_code, grp.group))
CAVEAT = (' [12-09 점검] 원본 피해표는 안 적힌 항목도 숫자 0으로 내보내서(행 있는 칸에 빈칸 0개) "조사해서 0"과 "안 적힘"을 '
          '이 엑셀로는 못 가림. 0으로 쓸지는 교수님 결정 대기(질문 ④). 점검표 verify/ls_neg_candidates_2020.csv.')
wb = openpyxl.load_workbook(PATH)
ws = wb['2020 장마(LS)']
head = [c.value for c in ws[3]]
if 'ls_neg_group' not in head:
    ws.cell(row=3, column=len(head) + 1, value='ls_neg_group')
    head.append('ls_neg_group')
ci = {n: i + 1 for i, n in enumerate(head)}
n = {'na': 0, 'seoul': 0, 'allzero': 0, 'pos8': 0, 'grp': 0}
for r in range(4, ws.max_row + 1):
    code = ws.cell(r, ci['muni_code']).value
    if code is None:
        continue
    code = str(code)
    flag = ws.cell(r, ci['ls_flag']).value
    note = ws.cell(r, ci['sabang_note']).value or ''
    new = note
    if '모든 칸이 0: 보고는 됐고 피해 없음으로 적힘' in new:
        new = new.replace('모든 칸이 0: 보고는 됐고 피해 없음으로 적힘', '모든 항목이 0으로 적힘: 조사 결과 0인지 안 적힌 것인지 이 엑셀로는 못 가림')
        n['allzero'] += 1
    if flag in (None, ''):
        if '= 산림 산사태 0.' in new:
            new = new.replace('= 산림 산사태 0.', '→ 산림 산사태 0 후보 (확정 아님, ls_flag 는 NA).')
        if '시도 안의 모든 시군구가 0.' in new:
            new = new.replace('시도 안의 모든 시군구가 0.', '시도 안의 모든 시군구가 0 후보 (확정 아님, ls_flag 는 NA. 시군구 행이 없어 행 있는 곳보다 약한 근거).')
        if new != note and '[12-09 점검]' not in new:
            new += CAVEAT
            n['na'] += 1
    elif flag == 0:
        if '= 산림 산사태 0.' in new:
            new = new.replace('= 산림 산사태 0.', '→ 사방 기준으로도 0 (ls_flag 0 의 주 근거는 서울연구원·서울시의회 문서).')
            n['seoul'] += 1
        if '시도 안의 모든 시군구가 0.' in new:
            new = new.replace('시도 안의 모든 시군구가 0.', '시도 안의 모든 시군구가 0 (ls_flag 0 의 주 근거는 서울연구원·서울시의회 문서).')
            n['seoul'] += 1
    elif flag == 1 and '산사태 여부를 못 정함 (NA).' in new and '[12-09 API]' not in new:
        new += ' [12-09 API] 산림청 과거산사태 API 에 이 사건 기록이 있어 ls_flag=1. 이 문장은 사방 칸만 보던 때의 판단.'
        n['pos8'] += 1
    if new != note:
        ws.cell(r, ci['sabang_note'], value=new).alignment = Alignment(wrap_text=True, vertical='top')
    g = G.get(code)
    if ws.cell(r, ci['ls_neg_group']).value != g:
        ws.cell(r, ci['ls_neg_group'], value=g).alignment = Alignment(wrap_text=True, vertical='top')
        n['grp'] += 1
t = ws.cell(1, 1).value
TAG = ' [12-09 음성 후보] 0 은 서울 25곳뿐 (문헌 근거). sabang_note 의 "사방 0/0 = 산림 산사태 0" 문장은 "0 후보(확정 아님)"로 고침. ls_neg_group 칸: A 산림청 API 기록 94 / B 문헌 0 25 / C 피해표 행 있음·사방 0/0 96 (서울 13 포함, 나머지 83 = 0 후보) / D 피해표 행 없음 39 (서울 12 포함). ls_cand_sabang 칸은 사방 칸으로 정답을 정하던 옛 기록이라 라벨이 아님.'
if '[12-09 음성 후보]' not in t:
    ws.cell(1, 1, value=t + TAG)
wb.save(PATH)
print(n)

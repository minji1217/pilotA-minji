"""부산 동래구(26260) 2020 장마 FL: '0 후보' 문구와 피해표 '주택 침수 3동'이 충돌 → fl_review_* 에만 기록.
fl_flag(=1, 피해표 근거)는 바꾸지 않음. 여러 번 돌려도 결과 같음.
실행: python -I code/apply_dongrae_review_20261209.py <handoff_gt_prior 폴더>
"""
import sys, os, openpyxl
base = sys.argv[1]
xl = os.path.join(base, 'data/풍수해_LS_FL_GT.xlsx')
wb = openpyxl.load_workbook(xl); ws = wb['2020 장마(FL)']
hdr = {ws.cell(3, c).value: c for c in range(1, ws.max_column + 1)}
V = {
 'fl_review_status': '충돌 검토 대기 (fl_flag=1 유지, 사용자·교수님 결정)',
 'fl_review_evidence_type': '기관 설명 문구("2020년 이후 침수재해 없음") vs 피해통계(주택 침수 3동)',
 'fl_review_proposed': '1 유지 (피해표 근거) — 0 후보는 충돌이 풀리기 전엔 못 씀',
 'fl_review_sources': ('공공데이터포털 15143065 「부산광역시 동래구_침수흔적도_20250423」(제공: 동래구 도시안전과) 설명: '
                       '"2020년 이후 동래구에서는 침수재해가 발생하지 않아 데이터가 부존재함" — FL·정리 세션이 원문 확인, 이 세션은 접속 실패(미확인) / '
                       '국민재난안전포털 자연재난상황통계 종합현황(시군구) 2020.07.28~08.11, raw/dmg2020.xlsx 동래구 칸: 주건물 침수 3동, 총이재민 3, 건물 피해액 2,700천원 (이 세션에서 확인) / '
                       '행안부 침수흔적도 DSSP-IF-00117: 동래 2020 기록 2건 모두 "장마철 집중호우" 시작일 2020-07-23 (이 세션에서 확인)'),
 'fl_review_note': ('동래구 흔적도 CSV(FL·정리 세션 확인): 7.23 집중호우 명륜1지구 3,561 m²·안락1지구 22,464 m², 초동조사일 2020-07-31. '
                    '[내 판단] 피해표 기간(7.28~8.11)에 주택 침수 3동이 잡혀 있어 "7.28 뒤 침수 없음"과 맞지 않음. '
                    '가능성 ① 7.23 피해가 조사·등록일(7.31 등) 기준으로 이 기간 표에 들어감 ② 동래구 문구의 "침수재해"가 흔적도 작성 대상급만 뜻함. '
                    '어느 쪽인지 원문으로 확인 전까지 1 유지, 0으로 바꾸지 않음. ①이 맞다면 부산 다른 구(서구 34동 등) 피해표 값도 7.23 섞임 의심.'),
 'fl_review_date': '2026-12-09',
}
for r in range(4, ws.max_row + 1):
    if str(ws.cell(r, hdr['muni_code']).value) == '26260':
        for k, v in V.items(): ws.cell(r, hdr[k]).value = v
wb.save(xl); print('done')

# v2 (2026-12-09 late): apply the user's forwarded GPT direction, after checking originals.
#  - LS: 사방 칸은 계류보전·사방댐도 포함할 수 있어 정의 확정 전까지 ls_flag에 직접 쓰지 않음 → ls_cand_sabang 칸에 보존.
#        ls_flag 0은 사방이 아닌 출처(서울연구원 제354호 표2 + 서울시의회 296회 보고, 시 전체 0)로만: 서울 25곳.
#  - FL: 출처 분리(fl_flag_trace, fl_flag_dmg), 문헌 후보(원문 미확인)와 둔치 기록은 후보 칸에만. 주 정의는 제내지 침수.
import pandas as pd, openpyxl, sys
from openpyxl.styles import Font, PatternFill, Alignment
S = '/tmp/claude-0/s/635471095157/scratchpad/'
GT = '/home/user/kr_flood_data/풍수해_LS_FL_GT.xlsx'
LS0 = pd.read_excel(GT, sheet_name='2020 장마(LS)', header=2, dtype=str)
FL0 = pd.read_excel(GT, sheet_name='2020 장마(FL)', header=2, dtype=str)
assert len(LS0) == len(FL0) == 229

# event table values for 사방 n/ha and 주택 침수
M = pd.read_csv(S + 'sggchk/master_2020.csv', dtype=str)
d = pd.read_excel(S + 'up11/dmg2020.xlsx', header=None)
names = d.iloc[0]; ev = {}
for c in range(6, d.shape[1], 2):
    n = names[c]
    if isinstance(n, str):
        g = lambda r, k=0: float(d.iloc[r, c + k]) if pd.notna(d.iloc[r, c + k]) else 0.0
        ev[n.strip()] = dict(n=g(47), ha=g(47, 1), hf=g(8))
code2key = dict(zip(M.code2020, M.key))
E = {c: ev.get(k) for c, k in code2key.items()}

SRC_SEOUL = ('서울연구원 「서울인포그래픽스 제354호: 기후변화가 몰고온 재난, 산사태와 최근 강우 분석」(2024.7.16) p.2 [표 2] 서울 산사태와 연강수량: '
             '2020년 산사태 발생건수 0 (https://www.si.re.kr/bbs/view.do?key=2024100042&pstSn=2407160001, 첨부 「제354호_산사태_표.pdf」)'
             ' / 서울특별시의회 제296회 임시회 폐회중 주요업무보고(푸른도시국, 2020.9.8.) PDF p.25 「산사태 대책 상황실」: '
             '"피해 발생현황 : 없음 [\'20. 8. 18. 현재]", 관리대상 "122개 산지 내 산사태취약지역 및 사방시설" '
             '(서울특별시의회 누리집 www.smc.seoul.kr 의정자료 > 업무보고자료)')
SAB_WHY = ('사방 칸 정의(요령 별표 「자) 산림청 소관시설」)에 산사태와 함께 계류보전·사방댐이 나열돼 있어, 사방 > 0이 곧 산사태라고 확정할 수 없음 '
           '→ 정의 검증 전까지 ls_flag에 직접 쓰지 않음 (2026-12-09 방향 변경).')
ls = []
for _, o in LS0.iterrows():
    code = o.muni_code; e = E.get(code)
    seoul = o.시도 == '서울특별시'
    cand = o.ls_flag if isinstance(o.ls_flag, str) else None
    r = dict(muni_code=code, muni_kr=o.muni_kr, ls_flag=None, source='', location_note='', ls_type=None, ls_type_source='',
             source_type='', verify_status='',
             ls_cand_sabang=cand, sabang_n=(e['n'] if e else None), sabang_ha=(e['ha'] if e else None),
             sabang_note=o.location_note, sabang_source=o.source, 시도=o.시도, sgg_code=code)
    if seoul:
        r.update(ls_flag='0', source=SRC_SEOUL, source_type='공공기관 문헌(시 전체 집계)', verify_status='원문 확인',
                 location_note=('서울연구원 2020년 서울 전체 산사태 0건, 서울시 푸른도시국 8.18 기준 산지 산사태 "피해 발생현황 : 없음". '
                                '시 전체가 0이므로 구마다 0. 사방 칸과는 별개 출처. (GPT가 말한 서울연구원 상세 보고서 표 1-1은 링크가 없어 따로 못 봄)'))
    else:
        r.update(source_type='', verify_status='근거 없음 (산림청 과거산사태 API 활용 승인 대기)',
                 location_note='양성 근거로 쓸 산림청 과거산사태 API를 아직 못 받음. ' + SAB_WHY + ' 사방 칸 값은 ls_cand_sabang·sabang_n·sabang_ha에 보존.')
    ls.append(r)
LS = pd.DataFrame(ls)

# ---------- FL ----------
LIT_IN = {  # 제내지(마을 쪽) 침수 문헌 후보, 원문 접근 실패
 '11680': ('2020-08-01 강남역 11번 출구 하수 역류, 인도·차도 침수 (YTN https://www.ytn.co.kr/_ln/0103_202008011722264602)', '내수침수'),
 '47210': ('2020-08-01~02 농경지 침수 (매일신문 https://www.imaeil.com/page/view/2020080315181761804)', '불명'),
 '47170': ('2020-08-07~08 예안면 도로 침수 (연합뉴스 https://www.yna.co.kr/view/AKR20200808011051053)', '불명'),
 '47750': ('2020-08-07~08 부동면 도로 침수 (연합뉴스 https://www.yna.co.kr/view/AKR20200808011051053)', '불명'),
 '27710': ('2020-08-07~08 다사읍 비닐하우스 4동 침수 (연합뉴스 https://www.yna.co.kr/view/AKR20200808011051053)', '불명'),
}
LIT_FW = {  # 하천 둔치·산책로·체육시설 침수 문헌 후보, 원문 접근 실패
 '11200': '2020-08-06 살곶이체육공원·중랑천변 산책로 침수 (성동일보 https://www.sgilbo.kr/ko-kr/articles/26983)',
 '11470': '2020-08-06~07 안양천 공원 진출입로·체육시설 침수 (양천구 소식지 PDF p.8 https://www.ycc.go.kr/kr/data/bbs_process?bbs_id=magazine&reform=download&uid=103953 , 보조 https://news.nate.com/view/20200807n15041)',
 '11545': '2020-08-06 금천구청 치수과 보도자료, 안양천 침수·체육시설 피해 점검 (https://www.geumcheon.go.kr/portal/selectBbsNttView.do?bbsNo=8&key=297&nttNo=212778)',
 '11560': '안양천·도림천 침수 후 복구 (연합뉴스 2020-08-13 보도 https://www.yna.co.kr/view/AKR20200813148300004, 실제 침수일 미확인)',
}
SISUL = {'11560', '11650', '11170', '11200', '11500'}  # 서울시설공단 자동차전용도로 침수 기록, 원문 확인(기존 노트)
NEG = {
 '11140': '음성 참고(원문 미확인): 서울 중구청 보도자료(2021.04.07) "2017년부터 4년 연속 침수 피해를 단 한건도 입지 않은" (https://www.junggu.seoul.kr/news/content.do?cid=1011887188&cmsid=16207&mode=view). 하천변까지 포함한 집계인지 불명 → NA 유지.',
 '11200': '음성 참고(원문 미확인): 성동구 소식지 2021년 11월호 "2020년 장마 기간 내수침수 피해 없음" (https://www.sd.go.kr/pr/webNewsToolDetail.do?eatitle=2021%EB%85%84+11%EC%9B%94%ED%98%B8&key=5091&subNo=19521). 내수만 말하고 중랑천변 침수 기록도 있어 0 불가.',
 '50110': '음성 참고(원문 미확인): 제주 자연재해 내습 현황 156번 행, 2020.07.28~08.11 집중호우 재산피해 "-" (https://bangjae.jeju.go.kr/ctrltower/state/naturaldisaster.htm). 침수 여부를 조사한 표가 아니라 NA 유지.',
}
NEG['50130'] = NEG['50110']
WEB_FAIL = ' ※ 2026-12-09 이 환경에서 원문 페이지 접근 실패(사이트가 네트워크 허용 목록 밖, 연합뉴스는 가져오기 거부) → 내용·행정구역 미확인.'
fl = []
for _, o in FL0.iterrows():
    code = o.muni_code; e = E.get(code) or {}
    nrec = int(o.n_records) if isinstance(o.n_records, str) and o.n_records not in ('', 'nan') else 0
    hf = e.get('hf', 0)
    r = dict(muni_code=code, muni_kr=o.muni_kr, fl_flag=(o.fl_flag if isinstance(o.fl_flag, str) else None),
             source=(o.source if isinstance(o.source, str) else ''), location_note=(o.location_note if isinstance(o.location_note, str) else ''),
             fl_type=(o.fl_type if isinstance(o.fl_type, str) else None), fl_type_source=(o.fl_type_source if isinstance(o.fl_type_source, str) else ''),
             source_type='', verify_status='', fl_flag_trace=('1' if nrec > 0 else None), fl_flag_dmg=('1' if hf > 0 else None),
             fl_cand_lit_inland=None, fl_cand_floodway=None, n_records=nrec, house_flood_dong=hf, 시도=o.시도, sgg_code=code)
    if r['fl_flag'] == '1':
        r['source_type'] = '침수흔적도 + 피해통계(주택 침수)' if nrec > 0 else '피해통계(주택 침수)'
        r['verify_status'] = '원문 확인 (자료 직접 내려받음). 원인(하천범람/내수)은 주택 침수 숫자로는 못 나눔'
    else:
        notes, types = [], []
        if code in LIT_IN:
            txt, ty = LIT_IN[code]; r['fl_cand_lit_inland'] = '1'; types.append('문헌(제내지, 미확인)')
            notes.append(f'FL 1 후보(문헌, 제내지 침수): {txt}.{WEB_FAIL} 확인되면 fl_flag=1 (fl_type 후보 {ty}).')
        if code in LIT_FW:
            r['fl_cand_floodway'] = '1'; types.append('문헌(둔치, 미확인)')
            notes.append(f'둔치 침수 후보(문헌): {LIT_FW[code]}.{WEB_FAIL} 주 정의(제내지 침수)에서는 둔치만 잠긴 건 FL 1로 안 셈 → 교수님 결정 대기.')
        if code in SISUL:
            r['fl_cand_floodway'] = '1'; types.append('공공기록(둔치 도로, 원문 확인)')
        if code in NEG:
            notes.append(NEG[code]); types.append('음성 참고 문헌(미확인)')
        r['source_type'] = ' / '.join(types)
        r['verify_status'] = ('후보만 있음, 원문 미확인' if (code in LIT_IN or code in LIT_FW) else
                              '둔치 기록만 원문 확인 (정의 결정 대기)' if code in SISUL else '근거 없음')
        if notes:
            r['location_note'] = (r['location_note'] + ' ' + ' '.join(notes)).strip()
    fl.append(r)
FL = pd.DataFrame(fl)
print('LS main', LS.ls_flag.value_counts(dropna=False).to_dict(), 'cand', LS.ls_cand_sabang.value_counts(dropna=False).to_dict())
print('FL main', FL.fl_flag.value_counts(dropna=False).to_dict(), 'trace', FL.fl_flag_trace.value_counts().to_dict(),
      'dmg', FL.fl_flag_dmg.value_counts().to_dict(), 'lit_in', FL.fl_cand_lit_inland.value_counts().to_dict(),
      'floodway', FL.fl_cand_floodway.value_counts().to_dict())
print('main+lit_in', int((FL.fl_flag == '1').sum() + FL.fl_cand_lit_inland.notna().sum()),
      'main+lit_in+floodway', int(((FL.fl_flag == '1') | FL.fl_cand_lit_inland.notna() | FL.fl_cand_floodway.notna()).sum()))
if '--write' not in sys.argv:
    sys.exit()
T_LS = ('2020 장마(2020.07.28~08.11) — 산사태 정답. 지진 LS_LF 파일 형식(앞 7칸 muni_code~ls_type_source) + 출처 유형·검증 상태. '
        'ls_flag: 1=근거 있음, 0=사방이 아닌 공식 문헌으로 산사태 0 확인(서울 25곳), 빈칸=NA. LS 정의 = 자연 사면(산지) 산사태 + 토석류, 인공 사면 제외. '
        '사방 칸은 계류보전·사방댐도 포함할 수 있어 정의 확정 전까지 ls_flag에 안 씀 → ls_cand_sabang(옛 1·0)에 보존. 양성은 산림청 과거산사태 API 승인 후.')
T_FL = ('2020 장마(2020.07.28~08.11) — 침수 정답. 지진 LS_LF 파일 형식(앞 7칸) + 출처 유형·검증 상태. FL 정의(주) = 제내지(둑 바깥 마을 쪽)의 하천범람 또는 내수침수, '
        '집·길·논 어디든. 하천 둔치·산책로·체육시설만 잠긴 것은 주 정의에서 빼고 fl_cand_floodway에 따로 기록(교수님 결정 대기). '
        'fl_flag: 1=침수흔적도 또는 피해표 주택 침수 ≥1동, 0=공식 문서로 침수 없음 확인(아직 0곳), 빈칸=NA. fl_flag_trace=침수흔적도만(독립 평가용), '
        'fl_flag_dmg=주택 침수만, fl_cand_lit_inland=문헌 후보(원문 미확인). 기록 없음·주택 침수 0만으로 0을 주지 않음.')
wb = openpyxl.load_workbook(GT)
def put(name, title, df):
    idx = wb.sheetnames.index(name); del wb[name]; ws = wb.create_sheet(name, idx)
    ws['A1'] = title; ws['A1'].font = Font(bold=True)
    for j, c in enumerate(df.columns, 1):
        ws.cell(3, j, c).font = Font(bold=True); ws.cell(3, j).fill = PatternFill('solid', fgColor='EEEEEE')
    for i, row in enumerate(df.itertuples(index=False), 4):
        for j, v in enumerate(row, 1):
            if v is None or (isinstance(v, float) and pd.isna(v)) or v == '':
                continue
            if isinstance(v, str) and v in ('0', '1') and df.columns[j - 1] in ('ls_flag', 'fl_flag', 'ls_cand_sabang', 'fl_flag_trace', 'fl_flag_dmg', 'fl_cand_lit_inland', 'fl_cand_floodway'):
                v = int(v)
            ws.cell(i, j, v)
    for j, c in enumerate(df.columns, 1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(j)].width = {'source': 60, 'location_note': 70, 'sabang_note': 50, 'sabang_source': 40, 'fl_type_source': 40, 'verify_status': 30, 'source_type': 26}.get(c, 11)
    ws.freeze_panes = 'C4'
put('2020 장마(LS)', T_LS, LS); put('2020 장마(FL)', T_FL, FL)
wb.save(GT); print('written')

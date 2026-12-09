"""2020 장마(FL) 시트 2차 정정 (12-09, 사용자가 전달한 GPT 원문 재검증 결과).

apply_fl_review_20261209.py 를 먼저 돌린 뒤에 돌린다. 여러 번 돌려도 결과가 같다.

하는 일
1. 강남구·영주시·안동시·청송군·달성군 5곳에 fl_flag=1 (문헌, 원문 확인은 GPT).
2. 대구 서구·수성구·칠곡군의 표현을 원문 확인 내용으로 고친다 (fl_flag=1 유지).
3. 대구 동구·달서구의 영남일보 발행일을 2020-08-08 로 고친다 (피해일은 08-07).
4. 대구 북구는 NA 그대로 두고 검토 칸만 고친다.
5. 원문에 없는 읍면동·면적·원인은 채우지 않는다. 유형은 강남구만 내수침수, 나머지는 불명.

쓰는 법: python3 apply_fl_fix2_20261209.py <data폴더>/풍수해_LS_FL_GT.xlsx
"""
import sys

import openpyxl
from openpyxl.styles import Alignment

PATH = sys.argv[1]
SHEET = '2020 장마(FL)'
DATE = '2026-12-09'

Y1 = 'https://www.yeongnam.com/web/view.php?key=20200807010000908'
Y2 = 'https://www.imaeil.com/page/view/2020080915175034128'
Y3 = 'https://www.yna.co.kr/view/AKR20200807119151053'
YNA8 = 'https://www.yna.co.kr/view/AKR20200808011051053'
YTN = 'https://www.ytn.co.kr/_ln/0103_202008011722264602'
MAEIL3 = 'https://www.imaeil.com/page/view/2020080315181761804'
SRC_DG = (f'영남일보(발행 2020-08-08, 피해일 08-07) {Y1} / 매일신문 {Y2} / 연합뉴스 {Y3} '
          '— 사용자 전달, GPT가 원문 확인(12-09 재검증)')

VERIFY = ('원문 확인: GPT(사용자 전달, 12-09 재검증). 이 세션은 원문 페이지 접속 불가(허용 목록 밖). '
          '양성 근거와 침수 유형 판정은 따로 봄')
TYPE_UNKNOWN = '원문에 침수 원인(하천범람/내수)이 확인되지 않음 → 불명 (추측해서 채우지 않음)'
MASTER = '2020 시군구코드 마스터(raw/master_2020.csv)와 대조함'
OLD_NOTE_MARK = ' (이전 메모: '

# code: dict(loc, ev, src, note, [ftype, ftype_src])
ROWS = {
    # ── 이미 1 인 대구·칠곡 5곳: 표현 정정 ──
    '27140': dict(
        loc='2020-08-07 동구 지묘동 주택 침수.',
        ev='생활권 침수(주택)', src=SRC_DG,
        note=f'{MASTER}: 27140 대구광역시 동구. 기존 양성과 겹치지 않음(흔적도 0건·주택 침수 0동). '
             '영남일보 기사 발행일은 2020-08-08, 실제 피해일은 08-07 (사용자 정정). '
             '이 세션의 색인 교차 확인: "서구 비산동 여관, 달서구 감삼동 빌라 지하, 동구 지묘동 주택 등이 침수됐다." '
             '농경지 침수 기사(달성군·수성구·동구 등, 합계 32ha)에도 동구가 들어 있음 — 동구 단독 면적은 원문에 없음.'),
    '27290': dict(
        loc='2020-08-07 달서구 감삼동 빌라 지하 침수.',
        ev='생활권 침수(건물 지하)', src=SRC_DG,
        note=f'{MASTER}: 27290 대구광역시 달서구. 기존 양성과 겹치지 않음. '
             '영남일보 기사 발행일은 2020-08-08, 실제 피해일은 08-07 (사용자 정정). '
             '이 세션의 색인 교차 확인: "서구 비산동 여관, 달서구 감삼동 빌라 지하, 동구 지묘동 주택 등이 침수됐다."'),
    '27170': dict(
        loc='2020-08-08 서구 비산동 주택가, 내당동 지하 1층 교회 침수.',
        ev='생활권 침수(주택가·건물 지하)', src=SRC_DG,
        note=f'{MASTER}: 27170 대구광역시 서구. 기존 양성과 겹치지 않음. '
             '08-08 비산동 주택가·내당동 지하 1층 교회 침수는 GPT가 원문 확인(사용자 전달 12-09). '
             '이 세션의 색인 교차 확인: 영남일보 "서구 비산동 여관 … 침수됐다"(피해일 08-07). 교회 문장은 이 세션 색인에서는 못 찾음.'),
    '27260': dict(
        loc='2020-08-07~09 수성구 농경지 침수 (면적은 원문에 수성구 단독 값이 없음).',
        ev='생활권 침수(농경지)', src=SRC_DG,
        note=f'{MASTER}: 27260 대구광역시 수성구. 기존 양성과 겹치지 않음. '
             '달성군·수성구·동구 등의 농경지 침수를 GPT가 원문 확인(사용자 전달 12-09). '
             '원문의 32ha 는 여러 지역 합계이고 수성구 단독 면적이 아님 → 면적을 적지 않음. '
             '이 세션의 색인 교차 확인(별도 근거, 원문 미확인): 대구신문 색인에 수성구 지산동 빌라 지하 침수. '
             '보조: 피해표 수성구 농작물(기타) 4.3ha (침수 때문인지는 표로 알 수 없음).'),
    '47850': dict(
        loc='2020-08-07 칠곡군 지천면사무소 인근 지하차도 침수(승용차가 빗물에 빠짐, 운전자 대피), 지천면 공장 마당 침수 신고.',
        ev='생활권 침수(지하차도·공장 마당)', src=SRC_DG,
        note=f'{MASTER}: 47850 경상북도 칠곡군. 기존 양성과 겹치지 않음. '
             '지하차도 침수·승용차가 빗물에 빠진 사례, 공장 마당 침수 신고를 GPT가 원문 확인(사용자 전달 12-09). '
             '원문은 운전자 "고립·구조"가 아니라 "대피"로 적음 → 표현 고침. '
             '이 세션의 색인 교차 확인: 영남일보 색인에 칠곡 지천면 도로·차량 침수. '
             '보조: 피해표 칠곡군 농작물(기타) 2.45ha, 총피해액 567,119천원.'),
    # ── 새로 1 이 되는 5곳 ──
    '11680': dict(
        loc='2020-08-01 강남역 11번 출구 하수 역류, 인도·차도 침수.',
        ev='생활권 침수(일반 도로, 하수 역류)',
        src=f'YTN 2020-08-01 {YTN} — 사용자 전달, GPT가 원문 확인(12-09 재검증)',
        ftype='내수침수',
        ftype_src='원문에 "하수 역류"가 적혀 있음(GPT 원문 확인, 사용자 전달). 하수 역류는 내수침수로 분류(사용자 지시 12-09)',
        note=f'{MASTER}: 11680 서울특별시 강남구. 기존 양성과 겹치지 않음(흔적도 0건·주택 침수 0동). '
             '행정구역 대조: 강남대로가 강남구(동쪽)·서초구(서쪽) 경계이고 강남역 1~4·11~12번 출구는 강남구 쪽, 5~10번은 서초구 쪽 '
             '(위키 문서 — 비공식, 색인만. 강남구청 영문 안내도 11번 출구 광장을 강남구 시설로 소개) → 11번 출구 = 강남구. '
             '[내 판단] 공식 주소 자료로 한 번 더 확인하면 좋음. 차도는 경계선 위라 서초구 쪽도 잠겼을 수 있으나 원문에 없어 서초구에는 반영하지 않음. '
             '이 세션의 색인 교차 확인: 아주경제 "2020년 8월 강남역에 하수가 역류하는 피해가 발생하기도 했다".'),
    '47210': dict(
        loc='2020-08-01~02 영주시 농경지 침수 (읍면동·면적은 원문 확인 내용에 없어 적지 않음).',
        ev='생활권 침수(농경지)',
        src=f'매일신문 {MAEIL3} — 사용자 전달, GPT가 원문 확인(12-09 재검증)',
        note=f'{MASTER}: 47210 경상북도 영주시. 기존 양성과 겹치지 않음(흔적도 0건·주택 침수 0동). '
             '08-01~02 농경지 침수를 GPT가 원문 확인. 이 기사에 영주시 주택 침수는 없음 → 주택 침수 표현을 근거에서 뺌(사용자 정정 12-09). '
             '보조: 피해표 영주시 농경지(전) 3.76ha, 농작물(기타) 240.57ha, 이재민 4세대 5명. '
             '추가 검증 대상(근거 아님): 다른 매일신문 기사(2020-08-02, https://www.imaeil.com/page/view/2020080212314598972)의 '
             '검색 색인에 영주 침수 피해 문장이 보이나 원문 미확인.'),
    '47170': dict(
        loc='안동시 예안면 도로 침수로 고립 신고 (개별 발생일은 원문에 없음. 기사 2020-08-08, 08-07~08 호우).',
        ev='생활권 침수(일반 도로) + 고립 신고',
        src=f'연합뉴스 2020-08-08 {YNA8} — 사용자 전달, GPT가 원문 확인(12-09 재검증)',
        note=f'{MASTER}: 47170 경상북도 안동시. 기존 양성과 겹치지 않음. '
             '도로 침수로 인한 고립 신고를 GPT가 원문 확인. 정확한 개별 발생일은 원문에 명시되지 않음. '
             '이 세션의 색인 교차 확인: 뉴스핌 2020-08-08 "안동 예안면과 성주 월항면의 한 도로가 침수되면서 주민이 고립됐다가 구조됐다". '
             '보조: 피해표 안동시 도로 2개소, 농작물(기타) 19.74ha.'),
    '47750': dict(
        loc='청송군 부동면 도로 침수로 고립 신고 (개별 발생일은 원문에 없음. 기사 2020-08-08, 08-07~08 호우).',
        ev='생활권 침수(일반 도로) + 고립 신고',
        src=f'연합뉴스 2020-08-08 {YNA8} — 사용자 전달, GPT가 원문 확인(12-09 재검증)',
        note=f'{MASTER}: 47750 경상북도 청송군. 기존 양성과 겹치지 않음. '
             '도로 침수로 인한 고립 신고를 GPT가 원문 확인. 정확한 개별 발생일은 원문에 명시되지 않음. '
             '이 세션의 색인 교차 확인: 뉴스핌 2020-08-08 "청송군 부동면의 한 도로가 폭우로 침수되면서 2명이 고립돼 … 긴급 구조됐다". '
             '보조: 피해표 청송군 도로 2·하천 1·소하천 3개소. '
             '참고: 부동면은 2019년에 주왕산면으로 이름이 바뀜(내 기억, 미확인). 시군구 코드는 그대로라 라벨에는 영향 없음.'),
    '27710': dict(
        loc='2020-08-07~08 달성군 다사읍 비닐하우스 4동 침수.',
        ev='생활권 침수(농경지·비닐하우스)',
        src=f'연합뉴스 2020-08-08 {YNA8} — 사용자 전달, GPT가 원문 확인(12-09 재검증)',
        note=f'{MASTER}: 27710 대구광역시 달성군. 기존 양성과 겹치지 않음. '
             '다사읍 비닐하우스 4동 침수를 GPT가 원문 확인. 리 이름·면적은 사용자 전달 원문 확인 내용에 없어 적지 않음. '
             '이 세션의 색인 교차 확인(원문 미확인): 뉴스핌 2020-08-08 색인에 같은 내용. '
             '보조: 피해표 달성군 농경지(전) 0.22ha, 농작물(기타) 25.95ha.'),
}
ALREADY_POS = {'27140', '27290', '27170', '27260', '47850'}

BUKGU_NOTE = (
    f'{MASTER}: 27230 대구광역시 북구. fl_flag 는 NA (이 세션은 처음부터 1 을 주지 않았음 — 사용자 12-09 지시 "NA 로, 추가 검증 대상"과 같음). '
    'GPT 원문 재검증(사용자 전달): 시민 7명이 고립된 곳은 하천변이 아니라 조야동 야산. '
    '구암동 함지산 등산로 침수, 조야동 사자굴 인근·칠곡농협 태전지점 앞 도로 역류 기록은 원문에 있음. '
    '생활권 도로·주택·농경지 침수를 하나하나 확증할 근거가 부족 → NA, 추가 검증 대상. '
    '[내 판단] "칠곡농협 태전지점 앞 도로 역류"가 일반 도로가 물에 잠긴 것으로 확인되면 1 후보. '
    '보조: 피해표 북구 총피해액 30,147천원(항목 불명).')


def main():
    wb = openpyxl.load_workbook(PATH)
    ws = wb[SHEET]
    head = [c.value for c in ws[3]]
    assert 'fl_review_status' in head, '먼저 apply_fl_review_20261209.py 를 돌려야 함'
    ci = {n: i + 1 for i, n in enumerate(head)}
    rows = {str(ws.cell(row=r, column=ci['muni_code']).value): r for r in range(4, ws.max_row + 1)}
    assert len(rows) == 229

    def get(r, name):
        return ws.cell(row=r, column=ci[name]).value

    def put(r, name, v):
        ws.cell(row=r, column=ci[name], value=v).alignment = Alignment(wrap_text=True, vertical='top')

    for code, p in ROWS.items():
        r = rows[code]
        assert get(r, 'fl_flag_trace') is None and get(r, 'fl_flag_dmg') is None, code   # 기존 양성과 안 겹침
        assert get(r, 'fl_flag') == (1 if code in ALREADY_POS else None) or get(r, 'source_type') == '문헌(제내지)', code
        old = get(r, 'location_note') or ''
        base = old.split(OLD_NOTE_MARK, 1)[1].rstrip(')') if OLD_NOTE_MARK in old else old
        base = base.split(' FL 1 후보(문헌')[0].strip()          # 예전 후보 문구는 검토 칸으로 옮겼으므로 뺌
        put(r, 'fl_flag', 1)
        put(r, 'source', p['src'])
        put(r, 'location_note', '[12-09 문헌 양성] ' + p['loc'] + OLD_NOTE_MARK + base + ')')
        put(r, 'fl_type', p.get('ftype', '불명'))
        put(r, 'fl_type_source', p.get('ftype_src', TYPE_UNKNOWN))
        put(r, 'source_type', '문헌(제내지)')
        put(r, 'verify_status', VERIFY)
        put(r, 'fl_cand_lit_inland', 1)
        put(r, 'fl_review_status', '반영: fl_flag=1 (사용자 지시 12-09, GPT 원문 재검증)')
        put(r, 'fl_review_evidence_type', p['ev'])
        put(r, 'fl_review_proposed', '1')
        put(r, 'fl_review_sources', p['src'])
        put(r, 'fl_review_note', p['note'])
        put(r, 'fl_review_date', DATE)

    r = rows['27230']
    assert get(r, 'fl_flag') is None
    put(r, 'fl_review_status', '추가 검증 대상 (fl_flag NA)')
    put(r, 'fl_review_evidence_type', '야산 고립(FL 아님) + 등산로 침수 + 도로 역류(생활권 침수인지 확증 부족)')
    put(r, 'fl_review_proposed', 'NA (추가 검증)')
    put(r, 'fl_review_sources', SRC_DG)
    put(r, 'fl_review_note', BUKGU_NOTE)
    put(r, 'fl_review_date', DATE)

    t = ws.cell(row=1, column=1)
    old5 = '대구 동구·서구·수성구·달서구, 경북 칠곡군 5곳은 문헌 근거로 fl_flag=1'
    new10 = ('대구 동구·서구·수성구·달서구·달성군, 경북 칠곡군·영주시·안동시·청송군, 서울 강남구 10곳은 문헌 근거로 fl_flag=1 '
             '(원문 확인은 GPT, 사용자 전달)')
    if old5 in t.value:
        t.value = t.value.replace(old5, new10)

    wb.save(PATH)
    flags = [get(r, 'fl_flag') for r in rows.values()]
    lit = [c for c, r in rows.items() if get(r, 'source_type') == '문헌(제내지)']
    print('fl_flag 1 =', flags.count(1), '| 0 =', flags.count(0), '| NA =', flags.count(None), '| 문헌 양성 =', len(lit), sorted(lit))


if __name__ == '__main__':
    main()

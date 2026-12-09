"""2020 장마(FL) 시트에 12-09 사용자 지시를 반영한다 (GT·prior 세션).

하는 일
1. 검토 칸 6개를 맨 뒤에 붙인다 (기존 17칸은 그대로 둔다).
     fl_review_status / fl_review_evidence_type / fl_review_proposed /
     fl_review_sources / fl_review_note / fl_review_date
2. 대구 동구·서구·수성구·달서구, 경북 칠곡군 5곳에 fl_flag=1 을 준다
   (사용자가 전달한 GPT 원문 확인 + 이 세션의 검색 색인 교차 확인).
   대구 북구는 검증에서 내용이 어긋나서 NA 로 두고 검토 칸에만 적는다.
3. 둔치·음성·문헌 후보는 fl_flag 를 건드리지 않고 검토 칸에만 적는다.

쓰는 법: python3 apply_fl_review_20261209.py <data폴더>/풍수해_LS_FL_GT.xlsx
여러 번 돌려도 결과가 같다.
"""
import copy
import sys

import openpyxl

PATH = sys.argv[1]
SHEET = '2020 장마(FL)'
DATE = '2026-12-09'
NEW_COLS = ['fl_review_status', 'fl_review_evidence_type', 'fl_review_proposed',
            'fl_review_sources', 'fl_review_note', 'fl_review_date']

IDX = '검색 색인 인용(이 세션은 원문 페이지에 접속 못 함)'
RULE = ('검토 중인 규칙(사용자 12-09): 통상적인 둔치 침수·수위 상승·예방적 출입통제만으로는 FL=1 아님. '
        '둔치 시설물의 실제 유실·파손, 시민 고립, 일반 도로·주택·농경지 침수는 FL 포함. '
        '단순 둔치 침수를 빼더라도 자동으로 FL=0 을 주지 않음.')

Y1 = 'https://www.yeongnam.com/web/view.php?key=20200807010000908'
Y2 = 'https://www.imaeil.com/page/view/2020080915175034128'
Y3 = 'https://www.yna.co.kr/view/AKR20200807119151053'
DG = 'https://www.idaegu.co.kr/news/articleView.html?idxno=319752'
SRC3 = f'사용자 전달 기사 3건(GPT가 원문 확인): 영남일보 {Y1} / 매일신문 {Y2} / 연합뉴스 {Y3}'

# ── 1) fl_flag=1 로 반영하는 5곳 ──────────────────────────────────────────
POS = {
    '27140': dict(
        loc='2020-08-07 동구 지묘동 주택 침수.',
        ev='생활권 침수(주택)',
        cross=f'교차 확인 O: 영남일보 {Y1} {IDX}: "서구 비산동 여관, 달서구 감삼동 빌라 지하, 동구 지묘동 주택 등이 침수됐다." '
              '보조: 피해표 동구 농작물(기타) 1.43ha.'),
    '27170': dict(
        loc='2020-08-08 서구 비산동 주택가, 내당동 지하 교회 침수 (사용자 전달 내용).',
        ev='생활권 침수(주택가·건물 지하)',
        cross=f'교차 확인 일부 O: 영남일보 {Y1} {IDX}: "서구 비산동 여관 … 침수됐다" (날짜는 08-07, 대상은 여관). '
              '내당동 지하 교회는 이 세션에서 색인으로도 못 찾음(매일신문·연합뉴스 쪽 내용으로 추정). '
              f'대구신문 {DG} {IDX}: 7일부터 누적 강수량 서구 317.5㎜.'),
    '27260': dict(
        loc='2020-08-07~09 수성구 농경지 침수 (사용자 전달 내용).',
        ev='생활권 침수(농경지, 건물 지하)',
        cross=f'교차 확인 일부 O: 농경지 침수 문장은 색인으로 못 찾음. 대신 대구신문 {DG} {IDX}: 수성구 지산동 빌라 지하에 '
              '10~30톤 침수, 소방이 배수. 보조: 피해표 수성구 농작물(기타) 4.3ha (침수 때문인지는 표로 알 수 없음).'),
    '27290': dict(
        loc='2020-08-07 달서구 감삼동 빌라 지하 침수.',
        ev='생활권 침수(건물 지하)',
        cross=f'교차 확인 O: 영남일보 {Y1} {IDX}: "서구 비산동 여관, 달서구 감삼동 빌라 지하, 동구 지묘동 주택 등이 침수됐다."'),
    '47850': dict(
        loc='2020-08-07 칠곡군 지하차도 침수·차량 고립, 공장 마당 침수 (사용자 전달 내용).',
        ev='생활권 침수(일반 도로·지하차도·공장)',
        cross=f'교차 확인 일부 O: 지하차도·공장 마당 문장은 색인으로 못 찾음. 대신 영남일보 {Y1} {IDX}: 칠곡 지천면에서 도로와 차량 침수. '
              f'대구신문 {DG} {IDX}: 칠곡 등에서 주택·도로 침수. 보조: 피해표 칠곡군 농작물(기타) 2.45ha, 총피해액 567,119천원.'),
}

# ── 2) fl_flag 는 그대로 두고 검토 칸에만 적는 곳 ──────────────────────────
REVIEW = {
    '27230': dict(
        status='보류: 검증에서 내용 불일치 (fl_flag NA 유지)',
        ev='시민 고립(하천 둔치가 아니라 야산·계곡으로 보임)',
        prop='NA (추가 확인 필요)',
        src=f'{SRC3} / 대구신문 {DG} / 매일신문 https://www.imaeil.com/page/view/2020080715070069523',
        note='사용자 전달: "2020-08-07 하천 수위 상승으로 시민 7명 고립·구조". '
             f'그런데 {IDX} 두 건이 다르게 나옴 — 매일신문(2020-08-07): "대구 북구 조야동의 한 야산에서 70대 남성 4명과 50, 60대 여성 3명이 고립돼 '
             '강북구조대가 출동해 구조", 대구신문: 북구 조야동 야산에서 계곡물이 넘쳐 등산객 7명 고립·구조. '
             '[내 판단] 산속 계곡물에 등산객이 갇힌 것은 제내지 하천범람·내수침수도, 둔치 고립도 아님 → 이 근거만으로는 FL=1 을 줄 수 없음. '
             '북구 도로 침수(산격대교~호국로, 매천역 앞 등)는 나무위키에만 보여 근거로 못 씀 → 원문 필요. '
             '보조: 피해표 북구 총피해액 30,147천원(항목 불명), 대구신문 색인 누적 강수량 북구 301.0㎜.'),
    '11140': dict(
        status='음성 유력 후보 (NA 유지, 원문 미확인)',
        ev='침수 없음 명시(범위 불명)',
        prop='NA (0 후보)',
        src='서울 중구청 보도자료 2021-04-07 https://www.junggu.seoul.kr/news/content.do?cid=1011887188&cmsid=16207&mode=view (허용 목록 밖, 원문 미확인)',
        note='사용자 전달: 2017년부터 4년 연속 침수 피해가 없었다고 명시. '
             '[내 판단] 0 조건 (b)"피해 없음 명시 문서"에 가장 가깝지만 ① 이 세션이 원문을 못 봄 ② "침수 피해"가 주택·도로·하천변을 모두 덮는지, '
             '집계 기간이 7.28~8.11을 덮는지 원문으로 확인해야 함 → 지금은 NA.'),
    '11200': dict(
        status='재검토 대기(둔치 규칙, 교수님 결정) + 음성 유력 후보 (NA 유지)',
        ev='단순 둔치 침수 + 하천구역 도로 침수 + 내수침수 없음 명시',
        prop='NA (새 규칙에서는 1 아님, 0 도 아님)',
        src='성동일보 https://www.sgilbo.kr/ko-kr/articles/26983 (미확인) / 서울시설공단 자동차전용도로 침수 기록 공공데이터포털 15130537 (원문 확인) / '
            '성동구 소식지 2021년 11월호 https://www.sd.go.kr/pr/webNewsToolDetail.do?eatitle=2021%EB%85%84+11%EC%9B%94%ED%98%B8&key=5091&subNo=19521 (미확인)',
        note='재검토 결과: ① 2020-08-06 살곶이체육공원·중랑천변 산책로 침수 = 단순 둔치 침수(시설물 유실·파손, 시민 고립 기록은 못 찾음) '
             '② 08-05 강변북로 성수대교북단지하차도·동부간선 침수 = 하천구역 안 자동차전용도로(일반 도로가 아님, 내 판단) '
             '③ 소식지 "2020년 장마 기간 내수침수피해가 전혀 없었다"(사용자 전달) = 내수만 말함, 하천범람은 안 덮음. '
             f'[내 판단] 실제 시설물 피해·생활권 침수 근거 없음 → 1 아님. 내수 음성 근거는 있으나 하천 쪽이 비어 0 불가. {RULE}'),
    '11470': dict(
        status='재검토 대기(둔치 규칙, 교수님 결정) + 음성 유력 후보 (NA 유지)',
        ev='둔치 침수(시설물 실제 피해 여부 불명) + 침수 피해 없음 발언',
        prop='NA (시설물 피해 확인되면 1 후보)',
        src='양천구 소식지 PDF p.8 https://www.ycc.go.kr/kr/data/bbs_process?bbs_id=magazine&reform=download&uid=103953 (미확인) / '
            'https://news.nate.com/view/20200807n15041 (미확인) / 서울시 미디어허브 시민기자 https://mediahub.seoul.go.kr/archives/2008529 (색인만) / '
            '뉴스1 2024-04-30 https://www.news1.kr/society/weather-disaster/5401275 (사용자: 본문 인용은 검색 색인에서 확인)',
        note='재검토 결과: ① 2020-08-06~07 안양천 공원 진출입로·체육시설 침수 = 둔치 침수. '
             f'② 미디어허브 시민기자 글 {IDX}: 안양천 고척교~목동교 일대 "도로가 파손되고, 축대가 무너지고 … 하천 주변이 진흙덩이와 쓰레기로 뒤덮여" '
             '→ 실제 시설물 피해일 수 있으나 구간이 구로·양천·영등포에 걸쳐 있고 어느 구 땅인지, 2020 장마 직후 글인지 원문 확인 필요. '
             '③ 뉴스1: 양천구청장이 2020년 신월 빗물터널 완공 이후 침수 피해가 없었다고 밝힘(음성 참고). '
             f'[내 판단] ②가 양천구 쪽 시설물 파손으로 확인되면 새 규칙상 1 후보, 아니면 음성 후보. 지금은 NA(사용자 결정과 같음). {RULE}'),
    '11545': dict(
        status='재검토 대기(둔치 규칙, 교수님 결정) (NA 유지)',
        ev='둔치 침수(체육시설 "피해"가 실제 파손인지 불명)',
        prop='NA (시설물 파손 확인되면 1 후보)',
        src='금천구청 치수과 보도자료 2020-08-06 https://www.geumcheon.go.kr/portal/selectBbsNttView.do?bbsNo=8&key=297&nttNo=212778 (허용 목록 밖, 미확인)',
        note='재검토 결과: 안양천 침수·체육시설 피해 점검이라는 요약만 있음. "피해"가 잠김인지 유실·파손인지 원문을 봐야 함. '
             f'생활권 침수·시민 고립 근거는 못 찾음. [내 판단] 지금은 1 도 0 도 아님 → NA. {RULE}'),
    '11560': dict(
        status='재검토 대기(둔치 규칙, 교수님 결정) (NA 유지)',
        ev='시민 고립(도림천 산책로) + 하천구역 도로 침수 + 둔치 침수',
        prop='1 후보 (새 규칙: 시민 고립 포함. 원문 확인 뒤)',
        src='연합뉴스 2020-08-01 https://www.yna.co.kr/view/AKR20200801042100004 (가져오기 거부, 미확인) / '
            '서울신문 계열 https://twig24.com/news/world/event/2020/08/01/20200801500055 (색인만) / '
            '서울신문 2020-08-13 https://seoul.co.kr/news/society/2020/08/13/20200813500156 (색인만) / '
            '연합뉴스 2020-08-13 https://www.yna.co.kr/view/AKR20200813148300004 (미확인) / 서울시설공단 15130537 (원문 확인)',
        note=f'재검토 결과: ① {IDX}: 2020-08-01 오후 1시 1분쯤 영등포구 도림천 산책로에서 불어난 물에 행인 25명 고립, 영등포소방서 구조 '
             '(사용자 전달 내용과 일치) → 영등포의 실제 침수일 = 08-01(도림천), 08-03·05·09·11(올림픽대로, 시설공단 기록). '
             '② 08-13 보도는 안양천 침수 구간 토사 제거(복구 날짜이지 침수 날짜 아님). '
             '③ 같은 날 도림천 80대 남성 사망은 색인에 "영등포구"로도 나오지만 구가 불확실해 근거로 안 씀. '
             '보조: 피해표 영등포구 이재민 2세대 3명, 총피해액 42,000천원, 주택 침수 0동. '
             f'[내 판단] 새 규칙이 확정되면 "시민 고립"으로 1 후보. 지금은 기존 라벨(NA) 유지. {RULE}'),
    '11650': dict(
        status='재검토 대기(둔치 규칙, 교수님 결정) (NA 유지)',
        ev='하천 산책로 침수 + 일부 도로 침수(일반 도로인지 불명) + 하천구역 도로 침수',
        prop='1 후보 (일반 도로 침수가 원문에서 확인되면)',
        src='서울신문 2020-08-11 https://amp.seoul.co.kr/go/20200811012004 (허용 목록 밖, 미확인) / 서울시설공단 15130537 (원문 확인)',
        note='사용자 전달: 서초구 하천 산책로 및 일부 도로 침수 보도. 시설공단: 08-05 올림픽대로 구반포지하차도 침수. '
             f'[내 판단] "일부 도로"가 제내지 일반 도로면 새 규칙상 FL 포함, 산책로·자동차전용도로뿐이면 아님 → 원문 문장 필요. {RULE}'),
    '11320': dict(
        status='재검토 대기(둔치 규칙, 교수님 결정) (NA 유지)',
        ev='하천범람 명시(제내지인지 하천구역 도로·산책로인지 불명)',
        prop='1 후보 (범람 위치 확인 뒤)',
        src='이선미 외(2022) 한국수자원학회 논문집 55(4) 267, doi 10.3741/JKWRA.2022.55.4.267, https://jkwra.or.kr/articles/xml/DaBx/ (이 세션에서 원문 확인)',
        note='원문 Table 11 (Data : 2020.08.06.): "Dobong-Gu | Level 3 | Inundation occurs, Streams overflow at Jungnang River (Level 4)". '
             '본문 4.2.2: "중랑천 범람으로 인한 침수피해가 발생했던 도봉구". '
             '같은 논문 결론: "중랑천 동부간선도로 및 산책로, 자전거 도로 등 침수피해가 자주 발생하는 도봉구". '
             '[내 판단] 범람은 원문으로 확인됨. 다만 잠긴 곳이 동부간선도로·산책로(하천구역)일 가능성이 커서 둔치 규칙에 걸림 → 덮어쓰지 않고 1 후보로만 둠. '
             f'피해 자료 출처는 논문에 자세히 없음. {RULE}'),
    '11170': dict(
        status='재검토 대기(둔치 규칙, 교수님 결정) (NA 유지)',
        ev='하천구역 도로 침수', prop='NA',
        src='서울시설공단 15130537 (원문 확인)',
        note=f'2020-08-05 강변북로 한강철교 하부 침수뿐. 시설물 파손·고립·생활권 침수 근거 없음. {RULE}'),
    '11500': dict(
        status='재검토 대기(둔치 규칙, 교수님 결정) (NA 유지)',
        ev='하천구역 도로 침수', prop='NA',
        src='서울시설공단 15130537 (원문 확인)',
        note=f'2020-08-05 올림픽대로 화곡지하차도 침수뿐(강서구 귀속은 불확실). 시설물 파손·고립·생활권 침수 근거 없음. {RULE}'),
    '50110': dict(
        status='음성 유력 후보 (NA 유지)', ev='재산피해 "-"(침수 여부를 조사한 표 아님)', prop='NA (0 후보)',
        src='제주특별자치도_자연재해발생현황 공공데이터포털 15045691 (원문 확인) / https://bangjae.jeju.go.kr/ctrltower/state/naturaldisaster.htm (미확인)',
        note='도 전체 한 줄이고 침수 항목이 없음 → 0 조건 (a)(b) 둘 다 못 채움. 사용자 12-09: 음성 유력 후보로 관리.'),
    '50130': dict(
        status='음성 유력 후보 (NA 유지)', ev='재산피해 "-"(침수 여부를 조사한 표 아님)', prop='NA (0 후보)',
        src='제주특별자치도_자연재해발생현황 공공데이터포털 15045691 (원문 확인) / https://bangjae.jeju.go.kr/ctrltower/state/naturaldisaster.htm (미확인)',
        note='도 전체 한 줄이고 침수 항목이 없음 → 0 조건 (a)(b) 둘 다 못 채움. 사용자 12-09: 음성 유력 후보로 관리.'),
    # 제내지 문헌 후보 5건: 이 세션에서 색인 교차 확인만 함. fl_flag 는 그대로(NA).
    '11680': dict(
        status='문헌 양성 후보: 색인 교차 확인, 원문 미확인 (NA 유지)',
        ev='생활권 침수(일반 도로, 하수 역류)', prop='1 후보',
        src='YTN https://www.ytn.co.kr/_ln/0103_202008011722264602 (미확인) / 아주경제 https://www.ajunews.com/view/20220809154225687 (색인만) / '
            '서울시의회 제312회 도시안전건설위원회 영상회의록 (색인만)',
        note=f'{IDX}: 아주경제 "공사가 진행되는 사이 2020년 8월 강남역에 하수가 역류하는 피해가 발생하기도 했다", '
             '시의회 회의록 위원 발언에 2020년 8월 강남역 일대 침수 언급. 날짜(08-01)는 색인으로 확인 못 함. '
             '[내 판단] 일반 도로 침수라 둔치 규칙과 무관하게 FL 포함. 원문 한 건만 확인되면 1.'),
    '47210': dict(
        status='문헌 양성 후보: 색인 교차 확인, 원문 미확인 (NA 유지)',
        ev='생활권 침수(주택·농경지)', prop='1 후보',
        src='매일신문 2020-08-02 https://www.imaeil.com/page/view/2020080212314598972 (색인만) / 매일신문 https://www.imaeil.com/page/view/2020080315181761804 (미확인)',
        note=f'{IDX}: "영주시에 따르면 영주동 철탄아파트·상망동 단독주택 등 7곳에 침수 피해가 발생했다". '
             '보조: 피해표 영주시 이재민 4세대 5명, 농경지(전) 3.76ha, 농작물(기타) 240.57ha, 주택 침수 0동. '
             '[내 판단] 주택 침수 보도와 피해표 0동이 어긋남(피해표는 "수리 없이는 못 쓰는" 침수만 셈) → 원문 확인되면 1.'),
    '47170': dict(
        status='문헌 양성 후보: 색인 교차 확인, 원문 미확인 (NA 유지)',
        ev='생활권 침수(일반 도로) + 주민 고립', prop='1 후보',
        src='뉴스핌 2020-08-08 https://www.newspim.com/news/view/20200808000171 (색인만) / 연합뉴스 https://www.yna.co.kr/view/AKR20200808011051053 (미확인)',
        note=f'{IDX}: "안동 예안면과 성주 월항면의 한 도로가 침수되면서 주민이 고립됐다가 구조됐다". 원문 확인되면 1.'),
    '47750': dict(
        status='문헌 양성 후보: 색인 교차 확인, 원문 미확인 (NA 유지)',
        ev='생활권 침수(일반 도로) + 주민 고립', prop='1 후보',
        src='뉴스핌 2020-08-08 https://www.newspim.com/news/view/20200808000171 (색인만) / 연합뉴스 https://www.yna.co.kr/view/AKR20200808011051053 (미확인)',
        note=f'{IDX}: "청송군 부동면의 한 도로가 폭우로 침수되면서 2명이 고립돼 출동한 소방구조대에 의해 굴삭기 등으로 긴급 구조됐다". 원문 확인되면 1.'),
    '27710': dict(
        status='문헌 양성 후보: 색인 교차 확인, 원문 미확인 (NA 유지)',
        ev='생활권 침수(농경지·비닐하우스)', prop='1 후보',
        src='뉴스핌 2020-08-08 https://www.newspim.com/news/view/20200808000171 (색인만) / 연합뉴스 https://www.yna.co.kr/view/AKR20200808011051053 (미확인)',
        note=f'{IDX}: "달성군 다사읍 박곡리의 비닐하우스 4동이 침수되는 등 0.3ha의 농경지가 침수됐다". '
             '보조: 피해표 달성군 농경지(전) 0.22ha, 농작물(기타) 25.95ha, 하천 2·소하천 6개소. 원문 확인되면 1.'),
}

TITLE_ADD = (' [12-09 추가] fl_review_* 6칸 = 둔치 규칙·음성 후보·문헌 후보의 검토 상태(기존 라벨은 덮어쓰지 않음, 교수님 결정 대기). '
             '대구 동구·서구·수성구·달서구, 경북 칠곡군 5곳은 문헌 근거로 fl_flag=1 (source_type "문헌(제내지)", fl_flag_trace·fl_flag_dmg 는 빈칸).')


def main():
    wb = openpyxl.load_workbook(PATH)
    ws = wb[SHEET]
    head = [c.value for c in ws[3]]
    # 검토 칸 붙이기 (이미 있으면 그 자리 사용)
    for name in NEW_COLS:
        if name not in head:
            col = len(head) + 1
            cell = ws.cell(row=3, column=col, value=name)
            ref = ws.cell(row=3, column=1)
            cell.font, cell.fill = copy.copy(ref.font), copy.copy(ref.fill)
            cell.alignment, cell.border = copy.copy(ref.alignment), copy.copy(ref.border)
            ws.column_dimensions[openpyxl.utils.get_column_letter(col)].width = 60 if name in ('fl_review_sources', 'fl_review_note') else 28
            head.append(name)
    ci = {n: i + 1 for i, n in enumerate(head)}
    if '[12-09 추가]' not in (ws.cell(row=1, column=1).value or ''):
        ws.cell(row=1, column=1).value = ws.cell(row=1, column=1).value + TITLE_ADD

    rows = {str(ws.cell(row=r, column=ci['muni_code']).value): r for r in range(4, ws.max_row + 1)}
    assert len(rows) == 229, len(rows)

    def put(r, name, v):
        c = ws.cell(row=r, column=ci[name], value=v)
        c.alignment = openpyxl.styles.Alignment(wrap_text=True, vertical='top')

    for code, p in POS.items():
        r = rows[code]
        old = ws.cell(row=r, column=ci['fl_flag']).value
        assert old in (None, 1), (code, old)                       # 기존 양성과 겹치지 않음
        assert ws.cell(row=r, column=ci['fl_flag_trace']).value is None
        assert ws.cell(row=r, column=ci['fl_flag_dmg']).value is None
        put(r, 'fl_flag', 1)
        put(r, 'source', SRC3)
        note = ws.cell(row=r, column=ci['location_note']).value or ''
        mark = '[12-09 문헌 양성] '
        if mark not in note:
            note = (mark + p['loc'] + ' 음성 후보 100곳에 있었으나 실제 침수 보도가 있어 양성으로 바꿈. (이전 메모: ' + note + ')')
        put(r, 'location_note', note)
        put(r, 'fl_type', '불명')
        put(r, 'fl_type_source', '기사에 원인(하천범람/내수)이 적혀 있는지 이 세션에서 원문으로 확인 못 함')
        put(r, 'source_type', '문헌(제내지)')
        put(r, 'verify_status', '사용자 전달: GPT가 원문 확인. 이 세션은 원문 페이지 접속 불가, 검색 색인 인용으로만 교차 확인')
        put(r, 'fl_cand_lit_inland', 1)
        put(r, 'fl_review_status', '반영: fl_flag=1 (사용자 지시 12-09). 원문 페이지 직접 확인은 남음')
        put(r, 'fl_review_evidence_type', p['ev'])
        put(r, 'fl_review_proposed', '1')
        put(r, 'fl_review_sources', SRC3 + f' / 대구신문 {DG}')
        put(r, 'fl_review_note', '시군구코드 검증: raw/master_2020.csv 에 있음, 기존 양성 129곳과 겹치지 않음(흔적도 0건·주택 침수 0동). ' + p['cross'])
        put(r, 'fl_review_date', DATE)

    for code, p in REVIEW.items():
        r = rows[code]
        put(r, 'fl_review_status', p['status'])
        put(r, 'fl_review_evidence_type', p['ev'])
        put(r, 'fl_review_proposed', p['prop'])
        put(r, 'fl_review_sources', p['src'])
        put(r, 'fl_review_note', p['note'])
        put(r, 'fl_review_date', DATE)

    wb.save(PATH)
    flags = [ws.cell(row=r, column=ci['fl_flag']).value for r in rows.values()]
    print('fl_flag 1 =', flags.count(1), '| 0 =', flags.count(0), '| NA =', flags.count(None),
          '| 검토 칸 채운 곳 =', len(POS) + len(REVIEW))


if __name__ == '__main__':
    main()

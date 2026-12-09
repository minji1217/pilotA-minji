"""[사용자 PC 전용] 산림청 오픈API 3개에서 2020 장마(2020-07-28 ~ 08-11) 자료를 받는다.

  ① 과거산사태 정보   (data.go.kr 15074816)  실제로 난 산사태 기록 → 산사태 정답(GT) 확인용
  ② 산사태 예측정보   (data.go.kr 15074800)  시군구별 주의보·경보 수준 예측과 분석 시각 → 산사태 prior 재료 후보
  ③ 산사태 예보발령   (data.go.kr 15074798)  지자체가 실제로 발령·해제한 주의보·경보 → 산사태 prior 재료 후보

※ 클라우드 세션·Colab 에서는 돌리지 않는다. Windows cmd 에서 돌린다.
※ 인증키는 getpass 로 한 번만 받는다 (세 API 가 같은 키). 화면·파일·오류 메시지 어디에도 남기지 않는다.
※ 표준 라이브러리만 쓴다 (따로 설치할 것 없음). 하나가 실패해도 나머지는 계속 받는다.

API 명세 (각 상세 페이지 원문, 2026-12-09 확인. 세 API 모두 날짜로 거르는 요청변수가 없어 전부 받은 뒤 여기서 거른다)
  ① https://apis.data.go.kr/1400000/pastLndslInfoService/pastLndslInfoList
     요청 ServiceKey pageNo numOfRows _type lndslDsstrYr ctprvNm sgngNm epmnNm
     출력 lndslDsstrYr lndslDsstrNm(예 "10.02~10.03") ctprvNm sgngNm epmnNm lndslDmgArea
  ② https://apis.data.go.kr/1400000/predictionInfoService/predictionInfoList
     요청 ServiceKey pageNo numOfRows _type lndslFrcstNm sgg
     출력 lndslFrcstNm(예 "주의보") sgg(예 "경상북도 울릉군") prctnInfoAnlssDt(예 "2018-12-06 07:00:00")
  ③ https://apis.data.go.kr/1400000/forecastIssueService/forecastIssueList
     요청 ServiceKey pageNo numOfRows _type frcstIssuKindNm ocrnFrcstIssuInsttNm frcstIssuStts
     출력 frcstIssuKindCd frcstIssuKindNm(예 "경보") ocrnFrcstIssuInsttNm(예 "경기도 용인시")
          frcstIssuStts(예 "발령") frstFrcstIssuDt(예 "2020-11-12")

쓰는 법 (Windows cmd, 이 파일이 있는 폴더에서)
  python pc_get_forest_api_2020.py
      → "인증키" 를 물으면 붙여 넣고(마우스 오른쪽 클릭) Enter. 글자가 화면에 안 보이는 게 정상.
  python pc_get_forest_api_2020.py --selftest
      → 인터넷·키 없이 가짜 자료로 정리 부분만 확인.

만드는 파일 (같은 폴더, 키는 들어가지 않음) — 전부 올려 주면 된다
  ① past_lndsl_2020_raw.csv / past_lndsl_2020_names.csv / past_lndsl_2020jangma_sgg.csv
  ② lndsl_pred_raw.csv / lndsl_pred_2020jangma_sgg.csv
  ③ lndsl_issue_raw.csv / lndsl_issue_2020jangma_sgg.csv
"""
import csv
import getpass
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict

BASE = 'https://apis.data.go.kr/1400000/'
EVENT = (728, 811)                                  # ① 재해명 기간 비교용 MMDD
D0, D1 = '2020-07-28', '2020-08-11'                 # ②③ 날짜 비교용
ROWS_PER_PAGE = 1000
MAX_PAGES = 400


class ApiStop(Exception):
    pass


def scrub(text, key):
    for k in {key, urllib.parse.quote(key, safe=''), urllib.parse.quote_plus(key)}:
        if k:
            text = text.replace(k, '***')
    return text


def call(key, path, page, extra):
    q = dict(ServiceKey=key, pageNo=page, numOfRows=ROWS_PER_PAGE, _type='json'); q.update(extra)
    url = BASE + path + '?' + urllib.parse.urlencode(q)
    last = ''
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url), timeout=90) as r:
                return r.read().decode('utf-8', errors='replace')
        except urllib.error.HTTPError as e:         # 예외 글에 주소(키 포함)가 들어갈 수 있어 코드만 남김
            last = f'HTTP {e.code}'
        except Exception as e:
            last = type(e).__name__
        time.sleep(2 + 3 * attempt)
    raise ApiStop(f'요청 실패 (page {page}): {last}')


def parse(body, key):
    try:
        d = json.loads(body)
    except ValueError:
        raise ApiStop('JSON 이 아닌 응답 (키 미등록·활용신청 미승인·트래픽 초과·서비스 오류일 수 있음): '
                      + scrub(body[:400], key).replace('\n', ' '))
    resp = d.get('response', d)
    head = resp.get('header', {})
    if str(head.get('resultCode', '00')) not in ('00', '0'):
        raise ApiStop(f"API 오류: resultCode={head.get('resultCode')} resultMsg={head.get('resultMsg')}")
    b = resp.get('body', {})
    items = b.get('items') or {}
    if isinstance(items, dict):
        items = items.get('item') or []
    if isinstance(items, dict):
        items = [items]
    return int(b.get('totalCount') or 0), items


def fetch_all(key, path, extra, label):
    total, rows = parse(call(key, path, 1, extra), key)
    page = 1
    while len(rows) < total and page < MAX_PAGES:
        page += 1
        _, more = parse(call(key, path, page, extra), key)
        if not more:
            break
        rows += more
        if page % 5 == 0:
            print(f'  {label}: {len(rows)} / {total} 줄 받는 중')
        time.sleep(0.3)
    print(f'{label}: 받음 {len(rows)}줄 / totalCount {total}' + ('' if len(rows) == total else '  ※ 줄 수가 달라, 알려 줘'))
    return rows


def write_csv(name, header, rows):
    with open(name, 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f); w.writerow(header); w.writerows(rows)


def area(v):
    try:
        return float(str(v).replace(',', ''))
    except ValueError:
        return 0.0


# ── ① 과거산사태 ────────────────────────────────────────────────────────
F1 = ['lndslDsstrYr', 'lndslDsstrNm', 'ctprvNm', 'sgngNm', 'epmnNm', 'lndslDmgArea']


def period(name):
    """재해명에서 기간을 읽는다. '10.02~10.03' → (1002, 1003). 못 읽으면 None."""
    m = re.findall(r'(\d{1,2})\s*[./월]\s*(\d{1,2})', name or '')
    md = [int(a) * 100 + int(b) for a, b in m if 1 <= int(a) <= 12 and 1 <= int(b) <= 31]
    if not md:
        return None
    return (md[0], md[1] if len(md) > 1 else md[0])


def judge(name):
    p = period(name)
    if p is None or p[1] < p[0]:
        return '기간 못 읽음(직접 확인)'
    s, e = p
    if s >= EVENT[0] and e <= EVENT[1]:
        return '안에 들어감'
    if s <= EVENT[1] and e >= EVENT[0]:
        return '걸침'
    return '밖'


def summarize_past(rows, prefix='past_lndsl_2020'):
    write_csv(f'{prefix}_raw.csv', F1, [[r.get(k, '') for k in F1] for r in rows])
    by_name = defaultdict(lambda: [0, 0.0])
    for r in rows:
        n = (r.get('lndslDsstrNm') or '').strip()
        by_name[n][0] += 1; by_name[n][1] += area(r.get('lndslDmgArea'))
    write_csv(f'{prefix}_names.csv', ['lndslDsstrNm', '줄수', '면적합_ha', '2020장마(07-28~08-11)와'],
              [[n, c, round(a, 4), judge(n)] for n, (c, a) in sorted(by_name.items())])
    by_sgg = defaultdict(lambda: {'안에 들어감': [0, 0.0], '걸침': [0, 0.0], 'names': set()})
    for r in rows:
        n = (r.get('lndslDsstrNm') or '').strip(); j = judge(n)
        if j in ('안에 들어감', '걸침'):
            k = ((r.get('ctprvNm') or '').strip(), (r.get('sgngNm') or '').strip())
            by_sgg[k][j][0] += 1; by_sgg[k][j][1] += area(r.get('lndslDmgArea')); by_sgg[k]['names'].add(n)
    write_csv(f'{prefix}jangma_sgg.csv',
              ['ctprvNm', 'sgngNm', '건수_기간안', '면적ha_기간안', '건수_기간걸침', '면적ha_기간걸침', '재해명들'],
              [[sd, sg, v['안에 들어감'][0], round(v['안에 들어감'][1], 4), v['걸침'][0], round(v['걸침'][1], 4),
                ' | '.join(sorted(v['names']))] for (sd, sg), v in sorted(by_sgg.items())])
    print(f'\n[① 과거산사태] 2020년 전체 {len(rows)}줄, 재해명 {len(by_name)}가지')
    print('재해명별 (이 표를 눈으로 확인해 줘. 기간을 잘못 읽으면 사건이 빠지거나 섞여):')
    for n, (c, a) in sorted(by_name.items()):
        print(f'  {n!r:32} {c:5d}줄 {a:9.2f} ha  → {judge(n)}')
    n_in = sum(v['안에 들어감'][0] for v in by_sgg.values()); n_ov = sum(v['걸침'][0] for v in by_sgg.values())
    print(f'2020 장마와 겹치는 줄: 기간 안 {n_in}줄, 걸침 {n_ov}줄, 시군구(이름 기준) {len(by_sgg)}곳')


# ── ②③ 날짜가 있는 두 API 공통 ─────────────────────────────────────────
def day(v):
    m = re.match(r'\s*(\d{4})[-./](\d{1,2})[-./](\d{1,2})', str(v or ''))
    return f'{int(m.group(1)):04d}-{int(m.group(2)):02d}-{int(m.group(3)):02d}' if m else None


def summarize_dated(rows, fields, date_key, place_key, kind_keys, prefix, label):
    write_csv(f'{prefix}_raw.csv', fields, [[r.get(k, '') for k in fields] for r in rows])
    years = Counter((day(r.get(date_key)) or '날짜 못 읽음')[:4] for r in rows)
    sel = [r for r in rows if (day(r.get(date_key)) or '') and D0 <= day(r.get(date_key)) <= D1]
    by = defaultdict(lambda: {'kinds': Counter(), 'first': None, 'last': None})
    for r in sel:
        v = by[(r.get(place_key) or '').strip()]
        v['kinds'][' / '.join(str(r.get(k) or '').strip() for k in kind_keys)] += 1
        t = str(r.get(date_key) or '').strip()
        v['first'] = t if v['first'] is None or t < v['first'] else v['first']
        v['last'] = t if v['last'] is None or t > v['last'] else v['last']
    kinds = sorted({k for v in by.values() for k in v['kinds']})
    write_csv(f'{prefix}_2020jangma_sgg.csv', [place_key] + [f'건수_{k}' for k in kinds] + ['첫_일시', '마지막_일시'],
              [[p] + [v['kinds'].get(k, 0) for k in kinds] + [v['first'], v['last']] for p, v in sorted(by.items())])
    print(f'\n[{label}] 전체 {len(rows)}줄. 연도별 줄 수: ' + ', '.join(f'{y} {c}' for y, c in sorted(years.items())))
    print(f'{D0} ~ {D1} 사이: {len(sel)}줄, 지역(이름 기준) {len(by)}곳. 종류별: '
          + (', '.join(f'{k} {sum(v["kinds"].get(k, 0) for v in by.values())}' for k in kinds) or '없음'))
    if not years.get('2020'):
        print('  ※ 2020년 줄이 하나도 없어. 이 API 는 2020년 기록을 안 주는 것일 수 있어 (알려 줘).')


F2 = ['lndslFrcstNm', 'sgg', 'prctnInfoAnlssDt']
F3 = ['frcstIssuKindCd', 'frcstIssuKindNm', 'ocrnFrcstIssuInsttNm', 'frcstIssuStts', 'frstFrcstIssuDt']


def selftest():
    fake1 = [
        dict(lndslDsstrYr='2020', lndslDsstrNm='07.28~08.11', ctprvNm='전라남도', sgngNm='곡성군', epmnNm='오산면', lndslDmgArea='1.2'),
        dict(lndslDsstrYr='2020', lndslDsstrNm='08.01~08.11', ctprvNm='충청북도', sgngNm='충주시', epmnNm='산척면', lndslDmgArea='0.5'),
        dict(lndslDsstrYr='2020', lndslDsstrNm='07.20~07.31', ctprvNm='부산광역시', sgngNm='동구', epmnNm='', lndslDmgArea='0.1'),
        dict(lndslDsstrYr='2020', lndslDsstrNm='09.02~09.07', ctprvNm='강원도', sgngNm='삼척시', epmnNm='근덕면', lndslDmgArea='0.34'),
        dict(lndslDsstrYr='2020', lndslDsstrNm='태풍 마이삭', ctprvNm='경상북도', sgngNm='울진군', epmnNm='', lndslDmgArea='2'),
    ]
    assert [judge(r['lndslDsstrNm']) for r in fake1] == ['안에 들어감', '안에 들어감', '걸침', '밖', '기간 못 읽음(직접 확인)']
    assert period('7.28~8.11 호우') == (728, 811) and period('8월 1일~8월 11일') == (801, 811)
    body = json.dumps({'response': {'header': {'resultCode': '00'}, 'body': {'totalCount': 1, 'items': {'item': fake1[0]}}}})
    assert parse(body, 'K')[1] == [fake1[0]]
    assert 'SECRET' not in scrub('x SECRET%2B y SECRET+ z', 'SECRET')
    assert day('2020-08-08 07:00:00') == '2020-08-08' and day('2020.8.8') == '2020-08-08' and day('') is None
    summarize_past(fake1, prefix='selftest_past_lndsl_2020')
    fake2 = [dict(lndslFrcstNm='주의보', sgg='전라남도 곡성군', prctnInfoAnlssDt='2020-08-07 21:00:00'),
             dict(lndslFrcstNm='경보', sgg='전라남도 곡성군', prctnInfoAnlssDt='2020-08-08 03:00:00'),
             dict(lndslFrcstNm='주의보', sgg='경상북도 울릉군', prctnInfoAnlssDt='2018-12-06 07:00:00')]
    summarize_dated(fake2, F2, 'prctnInfoAnlssDt', 'sgg', ['lndslFrcstNm'], 'selftest_lndsl_pred', '② 예측정보')
    fake3 = [dict(frcstIssuKindCd='2', frcstIssuKindNm='경보', ocrnFrcstIssuInsttNm='경기도 용인시', frcstIssuStts='발령', frstFrcstIssuDt='2020-08-02'),
             dict(frcstIssuKindCd='1', frcstIssuKindNm='주의보', ocrnFrcstIssuInsttNm='경기도 용인시', frcstIssuStts='해제', frstFrcstIssuDt='2020-11-12')]
    summarize_dated(fake3, F3, 'frstFrcstIssuDt', 'ocrnFrcstIssuInsttNm', ['frcstIssuKindNm', 'frcstIssuStts'], 'selftest_lndsl_issue', '③ 예보발령')
    rows = list(csv.reader(open('selftest_lndsl_pred_2020jangma_sgg.csv', encoding='utf-8-sig')))
    assert rows[1][0] == '전라남도 곡성군' and len(rows) == 2, rows
    print('\nselftest 통과')


def main():
    for stream in (sys.stdout, sys.stderr):         # cmd(cp949)에서 못 찍는 글자가 있어도 멈추지 않게
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(errors='replace')
    if '--selftest' in sys.argv:
        return selftest()
    key = getpass.getpass('공공데이터포털 인증키 (붙여 넣고 Enter, 화면에 안 보임): ').strip()
    if not key:
        raise SystemExit('키가 비어 있어.')
    if '%' in key:                                  # "Encoding" 키를 넣은 경우 한 번 풀어서 이중 인코딩을 막음
        key = urllib.parse.unquote(key)
    jobs = [
        ('① 과거산사태(15074816)', 'pastLndslInfoService/pastLndslInfoList', {'lndslDsstrYr': '2020'},
         lambda rows: summarize_past(rows)),
        ('② 예측정보(15074800)', 'predictionInfoService/predictionInfoList', {},
         lambda rows: summarize_dated(rows, F2, 'prctnInfoAnlssDt', 'sgg', ['lndslFrcstNm'], 'lndsl_pred', '② 예측정보')),
        ('③ 예보발령(15074798)', 'forecastIssueService/forecastIssueList', {},
         lambda rows: summarize_dated(rows, F3, 'frstFrcstIssuDt', 'ocrnFrcstIssuInsttNm',
                                      ['frcstIssuKindNm', 'frcstIssuStts'], 'lndsl_issue', '③ 예보발령')),
    ]
    done = []
    for label, path, extra, fn in jobs:
        print(f'\n===== {label} =====')
        try:
            fn(fetch_all(key, path, extra, label)); done.append(label + ' 성공')
        except ApiStop as e:
            print(f'{label} 실패: {e}'); done.append(label + ' 실패')
        except Exception as e:                      # 예상 못 한 오류도 종류만 찍고 다음으로 (키가 섞일 수 있는 글은 안 찍음)
            print(f'{label} 실패: {type(e).__name__}'); done.append(label + ' 실패')
    print('\n결과: ' + ' / '.join(done))
    print('같은 폴더에 생긴 CSV 를 전부 올려 줘. 실패한 것이 있으면 위 화면 글도 같이.')


if __name__ == '__main__':
    main()

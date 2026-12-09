"""[사용자 PC 전용] 산림청 과거산사태 정보(공공데이터포털 15074816)에서
2020 장마(2020-07-28 ~ 08-11) 산사태 기록을 받아 시군구별 건수·면적으로 정리한다.

※ 클라우드 세션에서는 돌리지 않는다 (apis.data.go.kr 가 막혀 있고, 우회하지 않기로 함).
※ Colab 에서도 돌리지 않는다 (예전에 오류 화면에 키가 찍힌 적이 있음). Windows cmd 에서 돌린다.
※ 인증키는 getpass 로만 받는다. 화면·파일·오류 메시지 어디에도 남기지 않는다.
※ 표준 라이브러리만 쓴다 (따로 설치할 것 없음).

API (data.go.kr 15074816 상세 페이지 원문, 2026-12-09 확인)
  요청주소  https://apis.data.go.kr/1400000/pastLndslInfoService/pastLndslInfoList
  요청변수  ServiceKey(필수) pageNo numOfRows _type(xml|json) lndslDsstrYr ctprvNm sgngNm epmnNm
  출력      resultCode resultMsg numOfRows pageNo totalCount
            lndslDsstrYr lndslDsstrNm(예 "10.02~10.03") ctprvNm sgngNm epmnNm lndslDmgArea
  날짜 칸이 없어서 재해명(lndslDsstrNm)의 기간으로 사건을 고른다.

쓰는 법 (Windows cmd, 이 파일이 있는 폴더에서)
  python pc_get_past_landslide_2020.py
      → "인증키" 를 물으면 붙여 넣고(마우스 오른쪽 클릭) Enter. 글자가 화면에 안 보이는 게 정상.
  python pc_get_past_landslide_2020.py --selftest
      → 인터넷·키 없이 가짜 자료로 정리 부분만 확인.

만드는 파일 (같은 폴더, 키는 들어가지 않음)
  past_lndsl_2020_raw.csv        2020년 전체 줄 그대로
  past_lndsl_2020_names.csv      재해명별 줄 수·면적 합 + 이 사건과 겹치는지 판정
  past_lndsl_2020jangma_sgg.csv  이 사건과 겹치는 재해명만, 시도·시군구별 건수·면적
이 세 파일을 그대로 올려 주면 된다. 2020 시군구 코드 붙이기는 클라우드 쪽에서 한다.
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
from collections import defaultdict

URL = 'https://apis.data.go.kr/1400000/pastLndslInfoService/pastLndslInfoList'
YEAR = '2020'
EVENT = (728, 811)                       # 07-28 ~ 08-11 을 MMDD 정수로
FIELDS = ['lndslDsstrYr', 'lndslDsstrNm', 'ctprvNm', 'sgngNm', 'epmnNm', 'lndslDmgArea']
ROWS_PER_PAGE = 1000


def scrub(text, key):
    """오류 글에서 키를 지운다 (원래 키와 퍼센트 인코딩된 꼴 둘 다)."""
    for k in {key, urllib.parse.quote(key, safe=''), urllib.parse.quote_plus(key)}:
        if k:
            text = text.replace(k, '***')
    return text


def call(key, page):
    q = urllib.parse.urlencode({'ServiceKey': key, 'pageNo': page, 'numOfRows': ROWS_PER_PAGE,
                                '_type': 'json', 'lndslDsstrYr': YEAR})
    last = ''
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL + '?' + q), timeout=60) as r:
                body = r.read().decode('utf-8', errors='replace')
            return body
        except urllib.error.HTTPError as e:       # 예외 글에 주소(키 포함)가 들어갈 수 있어 종류와 코드만 남김
            last = f'HTTP {e.code}'
        except Exception as e:
            last = type(e).__name__
        time.sleep(2 + 3 * attempt)
    raise SystemExit(f'요청 실패 (page {page}): {last}. 키는 출력하지 않았어.')


def parse(body, key):
    """응답 글 → (totalCount, 줄 목록). JSON 이 아니면(오류 XML 등) 앞부분만 보여 주고 멈춘다."""
    try:
        d = json.loads(body)
    except ValueError:
        raise SystemExit('JSON 이 아닌 응답이 왔어 (키 미등록·트래픽 초과·서비스 오류일 수 있음):\n'
                         + scrub(body[:400], key))
    resp = d.get('response', d)
    head = resp.get('header', {})
    if str(head.get('resultCode', '00')) not in ('00', '0'):
        raise SystemExit(f"API 오류: resultCode={head.get('resultCode')} resultMsg={head.get('resultMsg')}")
    b = resp.get('body', {})
    items = b.get('items') or {}
    if isinstance(items, dict):
        items = items.get('item') or []
    if isinstance(items, dict):                   # 한 줄뿐이면 dict 로 옴
        items = [items]
    return int(b.get('totalCount') or 0), items


def period(name):
    """재해명에서 기간을 읽는다. '10.02~10.03' → (1002, 1003). 못 읽으면 None."""
    m = re.findall(r'(\d{1,2})\s*[./월]\s*(\d{1,2})', name or '')
    if not m:
        return None
    md = [int(a) * 100 + int(b) for a, b in m if 1 <= int(a) <= 12 and 1 <= int(b) <= 31]
    if not md:
        return None
    return (md[0], md[1] if len(md) > 1 else md[0])


def judge(name):
    p = period(name)
    if p is None:
        return '기간 못 읽음(직접 확인)'
    s, e = p
    if e < s:                                     # 해를 넘기는 표기는 여기서 다루지 않음
        return '기간 못 읽음(직접 확인)'
    if s >= EVENT[0] and e <= EVENT[1]:
        return '안에 들어감'
    if s <= EVENT[1] and e >= EVENT[0]:
        return '걸침'
    return '밖'


def area(v):
    try:
        return float(str(v).replace(',', ''))
    except ValueError:
        return 0.0


def summarize(rows, out_prefix='past_lndsl_2020'):
    with open(f'{out_prefix}_raw.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f); w.writerow(FIELDS)
        for r in rows:
            w.writerow([r.get(k, '') for k in FIELDS])

    by_name = defaultdict(lambda: [0, 0.0])
    for r in rows:
        n = (r.get('lndslDsstrNm') or '').strip()
        by_name[n][0] += 1; by_name[n][1] += area(r.get('lndslDmgArea'))
    with open(f'{out_prefix}_names.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f); w.writerow(['lndslDsstrNm', '줄수', '면적합_ha', '2020장마(07-28~08-11)와'])
        for n, (c, a) in sorted(by_name.items()):
            w.writerow([n, c, round(a, 4), judge(n)])

    by_sgg = defaultdict(lambda: {'안에 들어감': [0, 0.0], '걸침': [0, 0.0], 'names': set()})
    for r in rows:
        n = (r.get('lndslDsstrNm') or '').strip(); j = judge(n)
        if j in ('안에 들어감', '걸침'):
            k = ((r.get('ctprvNm') or '').strip(), (r.get('sgngNm') or '').strip())
            by_sgg[k][j][0] += 1; by_sgg[k][j][1] += area(r.get('lndslDmgArea')); by_sgg[k]['names'].add(n)
    with open(f'{out_prefix}jangma_sgg.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['ctprvNm', 'sgngNm', '건수_기간안', '면적ha_기간안', '건수_기간걸침', '면적ha_기간걸침', '재해명들'])
        for (sd, sg), v in sorted(by_sgg.items()):
            w.writerow([sd, sg, v['안에 들어감'][0], round(v['안에 들어감'][1], 4),
                        v['걸침'][0], round(v['걸침'][1], 4), ' | '.join(sorted(v['names']))])

    print(f'\n2020년 전체 {len(rows)}줄, 재해명 {len(by_name)}가지')
    print('재해명별 (이 표를 꼭 눈으로 확인해 줘 — 기간을 잘못 읽으면 사건이 빠지거나 섞여):')
    for n, (c, a) in sorted(by_name.items()):
        print(f'  {n!r:32} {c:5d}줄 {a:9.2f} ha  → {judge(n)}')
    n_in = sum(v['안에 들어감'][0] for v in by_sgg.values()); n_ov = sum(v['걸침'][0] for v in by_sgg.values())
    print(f'\n2020 장마와 겹치는 줄: 기간 안 {n_in}줄, 걸침 {n_ov}줄, 시군구(이름 기준) {len(by_sgg)}곳')
    print('만든 파일: past_lndsl_2020_raw.csv, past_lndsl_2020_names.csv, past_lndsl_2020jangma_sgg.csv')


def selftest():
    fake = [
        dict(lndslDsstrYr='2020', lndslDsstrNm='07.28~08.11', ctprvNm='전라남도', sgngNm='곡성군', epmnNm='오산면', lndslDmgArea='1.2'),
        dict(lndslDsstrYr='2020', lndslDsstrNm='08.01~08.11', ctprvNm='충청북도', sgngNm='충주시', epmnNm='산척면', lndslDmgArea='0.5'),
        dict(lndslDsstrYr='2020', lndslDsstrNm='07.20~07.31', ctprvNm='부산광역시', sgngNm='동구', epmnNm='', lndslDmgArea='0.1'),
        dict(lndslDsstrYr='2020', lndslDsstrNm='09.02~09.07', ctprvNm='강원도', sgngNm='삼척시', epmnNm='근덕면', lndslDmgArea='0.34'),
        dict(lndslDsstrYr='2020', lndslDsstrNm='태풍 마이삭', ctprvNm='경상북도', sgngNm='울진군', epmnNm='', lndslDmgArea='2'),
    ]
    assert [judge(r['lndslDsstrNm']) for r in fake] == ['안에 들어감', '안에 들어감', '걸침', '밖', '기간 못 읽음(직접 확인)']
    assert period('7.28~8.11 호우') == (728, 811) and period('8월 1일~8월 11일') == (801, 811)
    body = json.dumps({'response': {'header': {'resultCode': '00'}, 'body': {'totalCount': 1, 'items': {'item': fake[0]}}}})
    assert parse(body, 'K')[1] == [fake[0]]
    assert 'SECRET' not in scrub('x SECRET%2B y SECRET+ z', 'SECRET')
    summarize(fake, out_prefix='selftest_past_lndsl_2020')
    print('\nselftest 통과')


def main():
    for stream in (sys.stdout, sys.stderr):      # cmd(cp949)에서 못 찍는 글자가 있어도 멈추지 않게
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(errors='replace')
    if '--selftest' in sys.argv:
        return selftest()
    key = getpass.getpass('공공데이터포털 인증키 (붙여 넣고 Enter, 화면에 안 보임): ').strip()
    if not key:
        raise SystemExit('키가 비어 있어.')
    if '%' in key:                                # "Encoding" 키를 넣은 경우 한 번 풀어서 이중 인코딩을 막음
        key = urllib.parse.unquote(key)
    total, rows = parse(call(key, 1), key)
    page = 1
    while len(rows) < total and page < 200:
        page += 1
        _, more = parse(call(key, page), key)
        if not more:
            break
        rows += more
        time.sleep(0.3)
    print(f'받음: {len(rows)}줄 / totalCount {total}')
    if len(rows) != total:
        print('※ 받은 줄 수가 totalCount 와 달라. 결과를 쓰기 전에 알려 줘.')
    summarize(rows)


if __name__ == '__main__':
    main()

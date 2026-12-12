"""[사용자 PC 전용] 기상청 ASOS 일자료 API에서 사건 7개 기간의 일강수량(sumRn)을 받는다.

  API: 공공데이터포털 15059093 「기상청_지상(종관, ASOS) 일자료 조회서비스」
       https://apis.data.go.kr/1360000/AsosDalyInfoService/getWthrDataList
       요청 serviceKey pageNo numOfRows dataType dataCd(ASOS) dateCd(DAY) startDt endDt stnIds
       출력 stnId stnNm tm(YYYY-MM-DD) sumRn(일강수량 mm, 빈칸 = 강수 없음) ...

※ 클라우드 세션·Colab 에서는 돌리지 않는다. Windows cmd 에서 돌린다.
※ 공공데이터포털에서 15059093 활용신청이 먼저 승인돼 있어야 한다 (산림청 때 키를 그대로 써도 됨).
※ 인증키는 getpass 로 한 번만 받는다. 화면·파일·오류 메시지 어디에도 남기지 않는다.
※ 천천히 받는다 (요청 사이 0.5초). 트래픽 초과·차단 응답이 오면 바로 멈춘다. 기기·키를 바꿔 피하지 않는다.
※ 표준 라이브러리만 쓴다.

어떻게 받나
  지점번호 90~299 를 차례로 넣어 본다 (ASOS 지점은 약 100곳, 없는 번호는 "자료 없음"으로 바로 넘어감).
  지점마다 2016-04-16 ~ 2024-09-21 을 한 번에 요청하고(쪽 나눠 받음), 받은 뒤 아래 7개 기간만 남긴다.
  → 요청 수 약 500번, 5~10분.

쓰는 법 (Windows cmd, 이 파일이 있는 폴더에서)
  python pc_get_asos_daily.py             → 인증키를 물으면 붙여 넣고 Enter (글자가 안 보이는 게 정상)
  python pc_get_asos_daily.py --selftest  → 인터넷·키 없이 정리 부분만 확인
  python pc_get_asos_daily.py --probe     → 서울(108) 한 지점, 2020-07-27 하루만 받아 연결 확인

만드는 파일 (같은 폴더, 키는 들어가지 않음) — 전부 올려 주면 된다
  asos_daily_7periods.csv    사건 기간 안의 일자료 (period, stnId, stnNm, tm, sumRn)
  asos_stations_7periods.csv 지점별 기간별 날 수·강수 합
  asos_daily_log.txt         진행 기록 (지점별 결과, 오류 코드)
"""
import csv
import getpass
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict

URL = 'https://apis.data.go.kr/1360000/AsosDalyInfoService/getWthrDataList'
PERIODS = [                                     # FL·정리 세션이 준 7개 기간 (2026-12-12)
    ('2016-04-16', '2016-04-18'),
    ('2017-07-14', '2017-09-12'),
    ('2018-08-26', '2018-09-01'),
    ('2019-07-24', '2019-07-28'),
    ('2020-07-27', '2020-07-27'),
    ('2021-08-31', '2021-09-01'),
    ('2024-07-01', '2024-09-21'),
]
START, END = PERIODS[0][0], PERIODS[-1][1]
STATIONS = range(90, 300)
ROWS = 999
SLEEP = 0.5
STOP_CODES = {'20', '22', '30', '31', '32', '33'}   # 접근 거부·트래픽 초과·키 미등록·기한 만료·IP·서명 오류 → 바로 멈춤


class ApiStop(Exception):
    pass


class NoData(Exception):
    pass


def scrub(text, key):
    for k in {key, urllib.parse.quote(key, safe=''), urllib.parse.quote_plus(key)}:
        if k:
            text = text.replace(k, '***')
    return text


def call(key, stn, page, start, end):
    q = dict(serviceKey=key, pageNo=page, numOfRows=ROWS, dataType='JSON', dataCd='ASOS', dateCd='DAY',
             startDt=start.replace('-', ''), endDt=end.replace('-', ''), stnIds=stn)
    url = URL + '?' + urllib.parse.urlencode(q)
    last = ''
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url), timeout=90) as r:
                return r.read().decode('utf-8', errors='replace')
        except urllib.error.HTTPError as e:     # 예외 글에 주소(키 포함)가 들어갈 수 있어 코드만 남김
            last = f'HTTP {e.code}'
            if e.code in (401, 403, 429):
                raise ApiStop(f'{last} (키·권한·요청 제한 문제로 보임 → 멈춤)')
        except Exception as e:
            last = type(e).__name__
        time.sleep(3 + 5 * attempt)
    raise ApiStop(f'요청 실패 (지점 {stn}, page {page}): {last}')


def parse(body, key):
    try:
        d = json.loads(body)
    except ValueError:
        raise ApiStop('JSON 이 아닌 응답 (활용신청 미승인·키 오류·트래픽 초과일 수 있음): '
                      + scrub(body[:300], key).replace('\n', ' '))
    resp = d.get('response', d)
    head = resp.get('header', {})
    code = str(head.get('resultCode', '00'))
    if code == '03':
        raise NoData()
    if code in STOP_CODES:
        raise ApiStop(f"API 오류 resultCode={code} {head.get('resultMsg')} → 멈춤")
    if code not in ('00', '0'):
        raise ApiStop(f"API 오류 resultCode={code} {head.get('resultMsg')}")
    b = resp.get('body', {})
    items = (b.get('items') or {})
    items = items.get('item') if isinstance(items, dict) else items
    if isinstance(items, dict):
        items = [items]
    return int(b.get('totalCount') or 0), list(items or [])


def fetch_station(key, stn, start=START, end=END):
    total, rows = parse(call(key, stn, 1, start, end), key)
    page = 1
    while len(rows) < total and page < 20:
        time.sleep(SLEEP)
        page += 1
        _, more = parse(call(key, stn, page, start, end), key)
        if not more:
            break
        rows += more
    return total, rows


def which_period(tm):
    for i, (a, b) in enumerate(PERIODS):
        if a <= tm <= b:
            return i
    return None


def rain(v):
    s = str(v if v is not None else '').strip()
    if s == '':
        return 0.0, '빈칸(무강수)'
    try:
        return float(s), ''
    except ValueError:
        return 0.0, f'숫자 아님({s})'


def keep_rows(rows):
    out = []
    for r in rows:
        tm = str(r.get('tm', '')).strip()[:10]
        p = which_period(tm)
        if p is None:
            continue
        mm, note = rain(r.get('sumRn'))
        out.append([f'{PERIODS[p][0]}~{PERIODS[p][1]}', str(r.get('stnId', '')).strip(),
                    str(r.get('stnNm', '')).strip(), tm, r.get('sumRn', ''), mm, note])
    return out


def write_outputs(kept, prefix=''):
    with open(prefix + 'asos_daily_7periods.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['period', 'stnId', 'stnNm', 'tm', 'sumRn_raw', 'sumRn_mm', 'note'])
        w.writerows(kept)
    agg = defaultdict(lambda: [0, 0.0])
    names = {}
    for per, sid, nm, tm, raw, mm, note in kept:
        agg[(sid, per)][0] += 1
        agg[(sid, per)][1] += mm
        names[sid] = nm
    with open(prefix + 'asos_stations_7periods.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['stnId', 'stnNm', 'period', 'n_days', 'expected_days', 'sumRn_total_mm'])
        for (sid, per), (n, s) in sorted(agg.items(), key=lambda x: (int(x[0][0]), x[0][1])):
            a, b = per.split('~')
            exp = (time.mktime(time.strptime(b, '%Y-%m-%d')) - time.mktime(time.strptime(a, '%Y-%m-%d'))) // 86400 + 1
            w.writerow([sid, names[sid], per, n, int(exp), round(s, 1)])
    return len(names)


def selftest():
    fake = [dict(stnId='108', stnNm='서울', tm='2020-07-27', sumRn='12.5'),
            dict(stnId='108', stnNm='서울', tm='2020-07-28', sumRn='30.0'),     # 기간 밖 → 빠져야 함
            dict(stnId='108', stnNm='서울', tm='2024-07-01', sumRn=''),         # 빈칸 = 무강수
            dict(stnId='159', stnNm='부산', tm='2016-04-17', sumRn='0.3')]
    kept = keep_rows(fake)
    assert [k[3] for k in kept] == ['2020-07-27', '2024-07-01', '2016-04-17'], kept
    assert kept[1][5] == 0.0 and kept[1][6] == '빈칸(무강수)'
    body = json.dumps({'response': {'header': {'resultCode': '00'}, 'body': {'totalCount': 1, 'items': {'item': fake[0]}}}})
    assert parse(body, 'K')[1] == [fake[0]]
    try:
        parse(json.dumps({'response': {'header': {'resultCode': '03'}}}), 'K'); raise AssertionError
    except NoData:
        pass
    try:
        parse(json.dumps({'response': {'header': {'resultCode': '22', 'resultMsg': 'LIMIT'}}}), 'K'); raise AssertionError
    except ApiStop:
        pass
    assert 'SECRET' not in scrub('a SECRET%2B b SECRET+ c', 'SECRET')
    n = write_outputs(kept, prefix='selftest_')
    assert n == 2
    print('selftest 통과 (selftest_*.csv 는 지워도 됨)')


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(errors='replace')
    if '--selftest' in sys.argv:
        return selftest()
    key = getpass.getpass('공공데이터포털 인증키 (붙여 넣고 Enter, 화면에 안 보임): ').strip()
    if not key:
        raise SystemExit('키가 비어 있어.')
    if '%' in key:
        key = urllib.parse.unquote(key)
    if '--probe' in sys.argv:
        try:
            total, rows = fetch_station(key, 108, '2020-07-27', '2020-07-27')
            print(f'연결 확인 성공: 서울(108) 2020-07-27 → {total}줄, sumRn={rows[0].get("sumRn") if rows else "없음"}')
        except (ApiStop, NoData) as e:
            print(f'연결 확인 실패: {type(e).__name__} {e}')
        return
    log = open('asos_daily_log.txt', 'w', encoding='utf-8')
    kept, found, stopped = [], 0, ''
    for stn in STATIONS:
        try:
            total, rows = fetch_station(key, stn)
            k = keep_rows(rows)
            kept += k
            found += 1
            msg = f'{stn}: {total}줄 받음, 기간 안 {len(k)}줄 ({rows[0].get("stnNm", "") if rows else ""})'
        except NoData:
            msg = f'{stn}: 자료 없음'
        except ApiStop as e:
            stopped = f'{stn}: 멈춤 — {e}'
            print(stopped); log.write(stopped + '\n')
            break
        except Exception as e:
            msg = f'{stn}: 실패 {type(e).__name__}'
        log.write(msg + '\n')
        if 'NoData' not in msg and '자료 없음' not in msg:
            print(msg)
        time.sleep(SLEEP)
    n = write_outputs(kept)
    end = f'\n끝. 자료 있는 지점 {found}곳, CSV에 들어간 지점 {n}곳, 줄 {len(kept)}개.' + (f'\n※ 중간에 멈춤: {stopped}' if stopped else '')
    print(end); log.write(end + '\n'); log.close()
    print('같은 폴더의 asos_daily_7periods.csv, asos_stations_7periods.csv, asos_daily_log.txt 를 올려 줘.')


if __name__ == '__main__':
    main()

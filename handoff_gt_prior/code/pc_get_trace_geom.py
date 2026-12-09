"""[사용자 PC 전용] 행정안전부_침수흔적도 오픈API(재난안전데이터공유플랫폼 DSSP-IF-00117)에서
지오메트리(잠긴 구역 모양)까지 받아, 2020 장마(침수 시작 2020-07-28 ~ 08-11) 줄만 따로 저장한다.

※ Windows cmd 에서 돌린다. 키는 getpass 로만 받고 화면·파일·오류 메시지에 남기지 않는다.
※ 표준 라이브러리만 쓴다 (따로 설치할 것 없음).

API (사이트 원문, 2026-12-09 확인)
  주소   https://www.safetydata.go.kr/V2/api/DSSP-IF-00117
  요청   serviceKey(필수) numOfRows pageNo returnType(json|xml)   ← 날짜로 거르는 변수가 없어 전부 받아 여기서 거름
  출력   SN FLDN_DOWA(침수수심) FLDN_GRD(침수등급) FLDN_AREA(침수면적) FLDN_YR FLDN_DST_NM FLDN_CS_DTL_NM
         FLDN_BGNG_YMD FLDN_END_YMD FLDN_BGNG_TM FLDN_END_TM STDG_CTPV_CD STDG_SGG_CD GEOM(지오메트리)
  응답 JSON 의 껍데기 모양과 GEOM 의 형식(WKT? 좌표계?)은 사이트에 안 적혀 있어서, 먼저 --probe 로 확인한다.

쓰는 법 (이 파일이 있는 폴더에서 cmd)
  1) python pc_get_trace_geom.py --probe      ← 5줄만 받아 모양 확인. 화면 글을 그대로 붙여 주면 됨 (키 없음)
  2) python pc_get_trace_geom.py              ← 전부 받기 (몇 분 걸릴 수 있음)
  점검: python pc_get_trace_geom.py --selftest  (인터넷·키 없이 정리 부분만 확인)

만드는 파일 (키 없음)
  --probe : trace_probe.txt                     응답 구조와 GEOM 앞부분
  전체    : trace_all_nogeom.csv                전체 줄, GEOM 뺀 칸 (우리 raw/trace.csv 와 맞춰 보기용)
            trace_2020jangma_geom.csv           2020 장마 줄만, GEOM 포함  ← 이게 핵심
            trace_geom_summary.txt              줄 수, GEOM 형식, 좌표 크기(좌표계 추정용)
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

URL = 'https://www.safetydata.go.kr/V2/api/DSSP-IF-00117'
D0, D1 = '20200728', '20200811'
ROWS = 1000
MAX_PAGES = 400
COLS = ['SN', 'FLDN_YR', 'FLDN_DST_NM', 'FLDN_CS_DTL_NM', 'FLDN_BGNG_YMD', 'FLDN_BGNG_TM', 'FLDN_END_YMD', 'FLDN_END_TM',
        'FLDN_AREA', 'FLDN_DOWA', 'FLDN_GRD', 'STDG_CTPV_CD', 'STDG_SGG_CD']
csv.field_size_limit(2 ** 31 - 1)


class ApiStop(Exception):
    pass


def scrub(text, key):
    for k in {key, urllib.parse.quote(key, safe=''), urllib.parse.quote_plus(key)}:
        if k:
            text = text.replace(k, '***')
    return text


def call(key, page, rows):
    q = urllib.parse.urlencode({'serviceKey': key, 'pageNo': page, 'numOfRows': rows, 'returnType': 'json'})
    last = ''
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(URL + '?' + q), timeout=120) as r:
                return r.read().decode('utf-8', errors='replace')
        except urllib.error.HTTPError as e:            # 예외 글에 주소(키 포함)가 들어갈 수 있어 코드만 남김
            last = f'HTTP {e.code}'
        except Exception as e:
            last = type(e).__name__
        time.sleep(2 + 3 * attempt)
    raise ApiStop(f'요청 실패 (page {page}): {last}')


def find_rows(obj):
    """응답 안에서 침수흔적 줄 목록(dict 의 list)을 찾는다. 껍데기 모양을 몰라도 되게."""
    if isinstance(obj, list) and obj and all(isinstance(x, dict) for x in obj) and any('SN' in x or 'FLDN_YR' in x for x in obj):
        return obj
    if isinstance(obj, dict):
        if 'SN' in obj and 'FLDN_YR' in obj:
            return [obj]
        for v in obj.values():
            r = find_rows(v)
            if r is not None:
                return r
    if isinstance(obj, list):
        for v in obj:
            r = find_rows(v)
            if r is not None:
                return r
    return None


def find_key(obj, name):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == name:
                return v
            r = find_key(v, name)
            if r is not None:
                return r
    if isinstance(obj, list):
        for v in obj:
            r = find_key(v, name)
            if r is not None:
                return r
    return None


def parse(body, key):
    try:
        d = json.loads(body)
    except ValueError:
        raise ApiStop('JSON 이 아닌 응답 (키 만료·IP 미등록·트래픽 초과일 수 있음): ' + scrub(body[:500], key).replace('\n', ' '))
    rows = find_rows(d)
    total = find_key(d, 'totalCount')
    if rows is None:
        msg = find_key(d, 'resultMsg') or find_key(d, 'message') or ''
        code = find_key(d, 'resultCode') or ''
        if total in (0, '0'):
            return 0, [], d
        raise ApiStop(f'줄 목록을 못 찾음. resultCode={code} resultMsg={msg} / 응답 앞부분: ' + scrub(body[:400], key).replace('\n', ' '))
    return int(total) if str(total or '').isdigit() else None, rows, d


def shape_of(obj, depth=0):
    """응답 구조를 키 이름만 보여 준다 (값은 안 보여 줌)."""
    pad = '  ' * depth
    if isinstance(obj, dict):
        out = []
        for k, v in obj.items():
            if isinstance(v, (dict, list)):
                out.append(f'{pad}{k}:'); out.append(shape_of(v, depth + 1))
            else:
                out.append(f'{pad}{k}: {type(v).__name__}')
        return '\n'.join(out)
    if isinstance(obj, list):
        return f'{pad}[list, {len(obj)}개]\n' + (shape_of(obj[0], depth + 1) if obj else '')
    return f'{pad}{type(obj).__name__}'


def geom_hint(g):
    """GEOM 글의 형식과 좌표 크기를 본다 (좌표계 추정용)."""
    s = g if isinstance(g, str) else json.dumps(g, ensure_ascii=False)
    kind = (re.match(r'\s*(SRID=\d+;)?\s*([A-Z]+)', s) or re.match(r'\s*\{.*?"type"\s*:\s*"(\w+)"', s, re.S))
    nums = [float(x) for x in re.findall(r'-?\d+\.\d+|-?\d{4,}', s)[:200]]
    xs, ys = nums[0::2], nums[1::2]
    rng = (f'x {min(xs):.1f}~{max(xs):.1f}, y {min(ys):.1f}~{max(ys):.1f}' if xs and ys else '좌표 못 읽음')
    srid = re.match(r'\s*SRID=(\d+)', s)
    guess = ''
    if xs and ys:
        if 120 < xs[0] < 135 and 30 < ys[0] < 40:
            guess = '경위도(WGS84)로 보임'
        elif 700000 < xs[0] < 1400000 and 1400000 < ys[0] < 2200000:
            guess = 'EPSG:5179(UTM-K)로 보임'
        elif 13000000 < xs[0] < 15000000 and 3800000 < ys[0] < 4700000:
            guess = 'EPSG:3857(웹 메르카토르)로 보임'
        elif 100000 < xs[0] < 700000 and 100000 < ys[0] < 800000:
            guess = 'EPSG:5186 계열(중부원점 등)로 보임'
    return (kind.group(kind.lastindex) if kind else '형식 모름'), (srid.group(1) if srid else ''), rng, guess, len(s)


def in_event(r):
    d = str(r.get('FLDN_BGNG_YMD') or '').replace('-', '').strip()[:8]
    return D0 <= d <= D1


def save(rows, prefix=''):
    with open(f'{prefix}trace_all_nogeom.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f); w.writerow(COLS)
        for r in rows:
            w.writerow([r.get(k, '') for k in COLS])
    ev = [r for r in rows if in_event(r)]
    with open(f'{prefix}trace_2020jangma_geom.csv', 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.writer(f); w.writerow(COLS + ['GEOM'])
        for r in ev:
            g = r.get('GEOM', '')
            w.writerow([r.get(k, '') for k in COLS] + [g if isinstance(g, str) else json.dumps(g, ensure_ascii=False)])
    has = [r for r in ev if r.get('GEOM') not in (None, '', 'null')]
    lines = [f'전체 {len(rows)}줄, 2020 장마(침수 시작 {D0}~{D1}) {len(ev)}줄, 그중 GEOM 있는 줄 {len(has)}줄',
             '(우리 raw/trace.csv 는 전체 38,003줄, 2020 장마 5,950줄)']
    for r in has[:3]:
        k, srid, rng, guess, n = geom_hint(r['GEOM'])
        lines.append(f'GEOM 예: 형식 {k}, SRID {srid or "표기 없음"}, 글자 수 {n}, {rng} → {guess}')
    open(f'{prefix}trace_geom_summary.txt', 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    print('\n'.join(lines))


def selftest():
    fake = {'response': {'header': {'resultCode': '00'}, 'body': {'totalCount': 3, 'items': {'item': [
        dict(SN='1', FLDN_YR='2020', FLDN_BGNG_YMD='20200808', STDG_SGG_CD='48890', GEOM='POLYGON((1000000 1750000, 1000100 1750000, 1000100 1750100, 1000000 1750000))'),
        dict(SN='2', FLDN_YR='2020', FLDN_BGNG_YMD='20200901', STDG_SGG_CD='42110', GEOM='POLYGON((127.1 37.5, 127.2 37.5, 127.2 37.6, 127.1 37.5))'),
        dict(SN='3', FLDN_YR='2002', FLDN_BGNG_YMD='20020831', STDG_SGG_CD='47130', GEOM='')]}}}}
    total, rows, _ = parse(json.dumps(fake), 'K')
    assert total == 3 and len(rows) == 3
    assert parse(json.dumps({'body': [dict(SN='9', FLDN_YR='2020')], 'totalCount': 1}), 'K')[1][0]['SN'] == '9'
    assert geom_hint(rows[0]['GEOM'])[0] == 'POLYGON' and 'UTM-K' in geom_hint(rows[0]['GEOM'])[3]
    assert 'WGS84' in geom_hint(rows[1]['GEOM'])[3]
    assert '3857' in geom_hint('POLYGON((14391405.95 4297942.32,14391326.56 4297765.22,14391405.95 4297942.32))')[3]
    assert 'SECRET' not in scrub('a SECRET%2B b SECRET+', 'SECRET')
    save(rows, prefix='selftest_')
    assert sum(1 for _ in open('selftest_trace_2020jangma_geom.csv', encoding='utf-8-sig')) == 2
    print('\nselftest 통과')


def main():
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, 'reconfigure'):
            stream.reconfigure(errors='replace')
    if '--selftest' in sys.argv:
        return selftest()
    key = getpass.getpass('재난안전데이터공유플랫폼 서비스키 (붙여 넣고 Enter, 화면에 안 보임): ').strip()
    if not key:
        raise SystemExit('키가 비어 있어.')
    if '%' in key:
        key = urllib.parse.unquote(key)
    try:
        if '--probe' in sys.argv:
            body = call(key, 1, 5)
            total, rows, d = parse(body, key)
            lines = [f'totalCount: {total}', f'받은 줄: {len(rows)}', '응답 구조 (키 이름만):', shape_of(d)]
            for r in rows[:2]:
                lines.append('한 줄 칸: ' + ', '.join(sorted(r.keys())))
                g = r.get('GEOM')
                if g not in (None, ''):
                    k, srid, rng, guess, n = geom_hint(g)
                    s = g if isinstance(g, str) else json.dumps(g, ensure_ascii=False)
                    lines.append(f'GEOM: 형식 {k}, SRID {srid or "표기 없음"}, 글자 수 {n}, {rng} → {guess}')
                    lines.append('GEOM 앞부분: ' + s[:300])
                else:
                    lines.append('GEOM: 비어 있음')
            out = scrub('\n'.join(lines), key)
            open('trace_probe.txt', 'w', encoding='utf-8').write(out + '\n')
            print(out); print('\n이 화면 글(또는 trace_probe.txt)을 그대로 붙여 줘.')
            return
        total, rows, _ = parse(call(key, 1, ROWS), key)
        page = 1
        while (total is None or len(rows) < total) and page < MAX_PAGES:
            page += 1
            _, more, _ = parse(call(key, page, ROWS), key)
            if not more:
                break
            rows += more
            if page % 5 == 0:
                print(f'  {len(rows)} / {total} 줄 받는 중')
            time.sleep(0.3)
        print(f'받음 {len(rows)}줄 / totalCount {total}' + ('' if total in (None, len(rows)) else '  ※ 줄 수가 달라, 알려 줘'))
        save(rows)
        print('\n만든 파일 세 개(trace_all_nogeom.csv, trace_2020jangma_geom.csv, trace_geom_summary.txt)를 올려 줘.')
    except ApiStop as e:
        print('실패:', scrub(str(e), key))


if __name__ == '__main__':
    main()

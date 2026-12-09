"""2020 장마: 사용자가 PC에서 받은 산림청 API 3개 자료에 2020 시군구 코드를 붙이고 피해표 사방 칸과 맞춰 본다.

입력  raw/forest_api_2020/*.csv (pc_get_forest_api_2020.py 결과), raw/master_2020.csv, raw/dmg2020.xlsx,
      data/풍수해_LS_FL_GT.xlsx (지금 ls_flag 읽기만)
출력  data/ls_forest_api_sgg_2020.csv   시군구 229줄
      verify/forest_api_vs_sabang_2020.txt  대조 결과
라벨은 바꾸지 않는다.  쓰는 법: python3 -I forest_api_to_sgg_2020.py <handoff_gt_prior 폴더>
"""
import sys

import pandas as pd

ROOT = sys.argv[1]
EVENT_NAME = '7.28.~8.11.'
D0, D1 = '2020-07-28', '2020-08-11 99'
SIDO = {'강원특별자치도': '강원도', '전북특별자치도': '전라북도'}

master = pd.read_csv(f'{ROOT}/raw/master_2020.csv', dtype=str)
key2code = dict(zip(master.key, master.code2020))


def to_code(sido, sgg):
    sido = SIDO.get((sido or '').strip(), (sido or '').strip())
    sgg = (sgg or '').strip()
    if sido == '세종특별자치시':
        cand = [k for k in key2code if k.startswith('세종특별자치시')]
        return key2code[cand[0]] if len(cand) == 1 else None
    first = sgg.split()[0] if sgg else ''
    return key2code.get(f'{sido} {first}')            # "청주시 상당구" → 청주시 (2020 단위는 시)


def split_place(s):
    parts = (s or '').split()
    return (parts[0], ' '.join(parts[1:])) if parts else ('', '')


# ① 과거산사태
past = pd.read_csv(f'{ROOT}/raw/forest_api_2020/past_lndsl_2020_raw.csv', dtype=str).fillna('')
ev = past[past.lndslDsstrNm == EVENT_NAME].copy()
ev['ha'] = ev.lndslDmgArea.astype(float)
ev['sgg_code'] = [to_code(a, b) for a, b in zip(ev.ctprvNm, ev.sgngNm)]
bad1 = ev[ev.sgg_code.isna()][['ctprvNm', 'sgngNm']].drop_duplicates()
api = ev.groupby('sgg_code').agg(api_n=('ha', 'size'), api_ha=('ha', 'sum'), api_emd_n=('epmnNm', 'nunique'),
                                 api_emd=('epmnNm', lambda x: ', '.join(sorted(set(x) - {''})))).reset_index()

# ②③ 예측정보·예보발령
def dated(path, date_col, place_col, kind_col, prefix):
    d = pd.read_csv(path, dtype=str).fillna('')
    d = d[(d[date_col] >= D0) & (d[date_col] <= D1)].copy()
    d['sgg_code'] = [to_code(*split_place(p)) for p in d[place_col]]
    bad = d[d.sgg_code.isna()][[place_col]].drop_duplicates()
    g = d.groupby('sgg_code')
    out = pd.DataFrame({f'{prefix}_주의보_n': g[kind_col].apply(lambda x: int((x == '주의보').sum())),
                        f'{prefix}_경보_n': g[kind_col].apply(lambda x: int((x == '경보').sum())),
                        f'{prefix}_first': g[date_col].min(), f'{prefix}_last': g[date_col].max()}).reset_index()
    return out, bad, len(d)

pred, bad2, n_pred = dated(f'{ROOT}/raw/forest_api_2020/lndsl_pred_raw.csv', 'prctnInfoAnlssDt', 'sgg', 'lndslFrcstNm', 'pred')
issue, bad3, n_issue = dated(f'{ROOT}/raw/forest_api_2020/lndsl_issue_raw.csv', 'frstFrcstIssuDt', 'ocrnFrcstIssuInsttNm', 'frcstIssuKindNm', 'issue')

# 피해표 사방 칸
v = pd.read_excel(f'{ROOT}/raw/dmg2020.xlsx', header=None)
rows = []
for j, h in enumerate(v.iloc[0]):
    if isinstance(h, str) and ' ' in h:
        rows.append((key2code.get(h), float(v.iat[47, j] or 0), float(v.iat[47, j + 1] or 0)))
sab = pd.DataFrame(rows, columns=['sgg_code', 'sabang_n', 'sabang_ha'])
assert sab.sgg_code.notna().all() and sab.sgg_code.is_unique

g = pd.read_excel(f'{ROOT}/data/풍수해_LS_FL_GT.xlsx', sheet_name='2020 장마(LS)', header=None)
gt = g.iloc[3:].copy(); gt.columns = g.iloc[2]; gt['sgg_code'] = gt.muni_code.astype(str)

out = master.rename(columns={'code2020': 'sgg_code', 'key': '시도 시군구'})[['sgg_code', '시도 시군구']]
out = out.merge(gt[['sgg_code', 'ls_flag']], on='sgg_code', how='left')
out['dmg_row'] = out.sgg_code.isin(sab.sgg_code).astype(int)
for part in (sab, api, pred, issue):
    out = out.merge(part, on='sgg_code', how='left')
for c in ['api_n', 'api_ha', 'api_emd_n', 'pred_주의보_n', 'pred_경보_n', 'issue_주의보_n', 'issue_경보_n']:
    out[c] = out[c].fillna(0)
out['api_ha'] = out.api_ha.round(4)
assert len(out) == 229
out.to_csv(f'{ROOT}/data/ls_forest_api_sgg_2020.csv', index=False, encoding='utf-8-sig')

# 대조
L = []
A = out.api_n > 0; S = out.sabang_ha.fillna(0) > 0; N = out.sabang_n.fillna(0) > 0
L.append('2020 장마 (07-28~08-11): 산림청 과거산사태 API(15074816) vs 피해표 사방 칸 — 대조 (2026-12-09)')
L.append(f'API 재해명 "{EVENT_NAME}" {len(ev)}줄, {ev.ha.sum():.3f} ha, 똑같은 줄 {int(ev.duplicated().sum())}개 포함. 코드 못 붙인 이름: {bad1.values.tolist()}')
L.append(f'2020년 전체 {len(past)}줄, {past.lndslDmgArea.astype(float).sum():.3f} ha (재해명 6가지)')
L.append(f'피해표 사방 합계: {sab.sabang_n.sum():.0f}개소, {sab.sabang_ha.sum():.2f} ha')
L.append('')
L.append(f'API 산사태 있는 시군구 {int(A.sum())}곳 | 사방 ha>0 {int(S.sum())}곳 | 둘 다 {int((A & S).sum())}곳 | API만 {int((A & ~S).sum())}곳 | 사방 ha>0 만 {int((~A & S).sum())}곳')
both = out[A & S]
L.append(f'둘 다 있는 {len(both)}곳: 개소 수 같음 {int((both.api_n == both.sabang_n).sum())}곳, '
         f'면적 차이 0.01ha 이내 {int(((both.api_ha - both.sabang_ha).abs() <= 0.01).sum())}곳, '
         f'면적 순위상관 {both.api_ha.rank().corr(both.sabang_ha.rank()):.3f}, 개소 순위상관 {both.api_n.rank().corr(both.sabang_n.rank()):.3f}')
L.append('')
def show(mask, title):
    d = out[mask][['sgg_code', '시도 시군구', 'ls_flag', 'dmg_row', 'sabang_n', 'sabang_ha', 'api_n', 'api_ha', 'api_emd_n']]
    L.append(f'{title}: {len(d)}곳'); L.append(d.to_string(index=False) if len(d) else '  (없음)'); L.append('')
show(A & ~S, 'API 에는 산사태가 있는데 사방 ha = 0 이거나 피해표에 줄이 없는 곳')
show(~A & S, '사방 ha > 0 인데 API 에 산사태가 없는 곳')
show(N & ~S, '사방 개소 > 0 · ha = 0 인 곳 (계류보전·사방댐만일 수 있다고 본 곳)')
show(A & (out.ls_flag == 0), 'API 에 산사태가 있는데 지금 ls_flag = 0 인 곳')
diff = both[(both.api_n != both.sabang_n) | ((both.api_ha - both.sabang_ha).abs() > 0.01)].copy()
diff['ha차(API-사방)'] = (diff.api_ha - diff.sabang_ha).round(3)
L.append(f'둘 다 있지만 개소나 면적이 다른 곳: {len(diff)}곳 (면적 차이 큰 순 15곳)')
L.append(diff.reindex(diff['ha차(API-사방)'].abs().sort_values(ascending=False).index).head(15)[
    ['시도 시군구', 'sabang_n', 'api_n', 'sabang_ha', 'api_ha', 'ha차(API-사방)']].to_string(index=False)); L.append('')
P = (out.pred_주의보_n + out.pred_경보_n) > 0; I = (out.issue_주의보_n + out.issue_경보_n) > 0
L.append(f'[prior 재료] 예측정보(15074800) 기간 안 {n_pred}줄 → {int(P.sum())}곳 (경보 있음 {int((out.pred_경보_n > 0).sum())}곳). 코드 못 붙인 이름: {bad2.values.ravel().tolist()}')
L.append(f'[prior 재료] 예보발령(15074798) 기간 안 {n_issue}줄 → {int(I.sum())}곳 (경보 있음 {int((out.issue_경보_n > 0).sum())}곳). 코드 못 붙인 이름: {bad3.values.ravel().tolist()}')
L.append('아래 겹침 표는 재료가 어디에 있는지 보는 점검용 (보정용 아님):')
for nm, M in (('예측정보 있음', P), ('예보발령 있음', I)):
    L.append(f'  {nm} {int(M.sum())}곳 중 API 산사태 있음 {int((M & A).sum())}곳 / API 산사태 있는 {int(A.sum())}곳 중 {nm} {int((M & A).sum())}곳')
open(f'{ROOT}/verify/forest_api_vs_sabang_2020.txt', 'w', encoding='utf-8').write('\n'.join(L) + '\n')
print('\n'.join(L))

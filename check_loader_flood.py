"""풍수해 loader 점검: python check_loader_flood.py <엑셀 3개가 있는 폴더>. 최종 모델 코드로 한 번 통과하는지 본다(학습 없음)."""
import sys; sys.path.insert(0, __import__('os').path.dirname(__import__('os').path.abspath(__file__)))
import torch, pandas as pd, numpy as np
from loader_flood import *
from regression import DamageRegression
from likelihood import DamageLikelihood
from prior import AreaPrior, prior_log_w
from marginal import marginalize, marginalize_labeled
from infer import infer
D = (sys.argv[1] if len(sys.argv) > 1 else 'validation') + '/'
S, M, G = D+'풍수해_시군구별_통계데이터.xlsx', D+'풍수해_시군구별_prior재료_강우.xlsx', D+'풍수해_LS_FL_GT.xlsx'
cfg = FloodConfig(placeholder_prior=0.5)
b, g = load_flood_eval_inputs(S, M, G, cfg); b = attach_flood_labels(b, g); b.validate()
st = pd.read_excel(S, sheet_name='2020 장마', header=4, dtype={'시군구코드': str}).set_index('시군구코드')
mt = pd.read_excel(M, sheet_name='2020 장마', header=4, dtype={'시군구코드': str}).set_index('시군구코드')
codes = list(b.municipality_code)
w = st.loc[codes, 'detached_ratio'].to_numpy(float); m = st.loc[codes, 'mountain_ratio'].to_numpy(float)
assert np.allclose(b.z_wood.numpy(), (w - w.mean()) / w.std(ddof=1)) and np.allclose(b.z_mtn.numpy(), (m - m.mean()) / m.std(ddof=1))
a = mt.loc[codes, 'area_km2'].to_numpy(float); lat = st.loc[codes, '시도'].map(SIDO_CAPITAL_LAT).to_numpy(float); d = 30/3600
assert np.allclose(b.log_k_ls.numpy(), np.log(a / ((d*111.32*np.cos(np.radians(lat))) * (d*111.32))))
assert (b.log_k_lq == 0).all() and (b.log_cov_ls == 0).all()
gt = {k: pd.read_excel(G, sheet_name=f'2020 장마({k})', header=2, dtype={'muni_code': str}).set_index('muni_code')[c].reindex(codes)
      for k, c in (('LS', 'ls_flag'), ('FL', 'fl_flag'))}
for lab, mask, s in ((b.ls_label, b.ls_label_mask, gt['LS']), (b.lq_label, b.lq_label_mask, gt['FL'])):
    assert mask.numpy().tolist() == s.notna().tolist() and lab[mask].numpy().tolist() == s.dropna().astype(int).tolist()
n = lambda s: f"{int(s.notna().sum())} (1={int((s == 1).sum())}, 0={int((s == 0).sum())})"
print('batch', b.batch_size, '행 | z_wood·z_mtn 표준화 대조 통과 | log_k_ls', round(b.log_k_ls.min().item(), 2), '~', round(b.log_k_ls.max().item(), 2), '| 엑셀과 대조한 라벨: LS', n(gt['LS']), '/ FL', n(gt['FL']))
torch.manual_seed(0)
reg, like = DamageRegression(reference_event_idx=0), DamageLikelihood()
pri = AreaPrior(mode='fixed-cov-mtn', lq_b_only=True, b_min=-20.0, b_max=20.0)
pri.fit_center(b.log_k_ls, b.log_k_lq); pri.fit_mtn(b.z_mtn)
reg.initialize_from_batch(b)
with torch.no_grad():
    out_r = reg(b); out_l = like(b, out_r.mu); log_w = prior_log_w(pri, b)
    _, log_Py = marginalize_labeled(log_w, out_l.log_L, b.ls_label, b.ls_label_mask, b.lq_label, b.lq_label_mask)
    log_joint, log_Py0 = marginalize(log_w, out_l.log_L); p_ls, p_fl = infer(log_joint, log_Py0)
assert torch.isfinite(log_Py).all() and torch.isfinite(p_ls).all() and torch.isfinite(p_fl).all()
print('최종 모델(fixed-cov-mtn + LQ b만 학습) 한 번 통과: log_w', tuple(log_w.shape), '| 라벨 포함 손실', round(float(-log_Py.mean()), 3))

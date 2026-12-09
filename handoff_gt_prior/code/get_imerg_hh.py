"""IMERG V07 Final 30분 강우(GPM_3IMERGHH.07)를 한국 범위만 잘라 받는다.
기간: KST 2020-07-28 00:00 ~ 2020-08-12 00:00 (= UTC 07-27 15:00 ~ 08-11 15:00), 720 장면.
쓰는 법: python3 -I get_imerg_hh.py <저장폴더>
"""
import datetime as dt, os, subprocess, sys, time
out = sys.argv[1]
BASE = 'https://opendap.earthdata.nasa.gov/collections/C2723754847-GES_DISC/granules/GPM_3IMERGHH.07%3A'
CE = '.dap.nc4?dap4.ce=/Grid/precipitation%5B0:1:0%5D%5B3040:1:3120%5D%5B1230:1:1290%5D'   # lon 124.05~132.05, lat 33.05~39.05
t = dt.datetime(2020, 7, 27, 15, 0); end = dt.datetime(2020, 8, 11, 15, 0)
ok = fail = 0
while t < end:
    e = t + dt.timedelta(minutes=29, seconds=59)
    mins = t.hour * 60 + t.minute
    name = f"3B-HHR.MS.MRG.3IMERG.{t:%Y%m%d}-S{t:%H%M%S}-E{e:%H%M%S}.{mins:04d}.V07B.HDF5"
    dst = os.path.join(out, f"{t:%Y%m%d_%H%M}.nc4")
    if not (os.path.exists(dst) and os.path.getsize(dst) > 5000):
        for k in range(4):
            r = subprocess.run(['curl', '-sL', '-m', '120', '-o', dst, '-w', '%{http_code}', BASE + name + CE], capture_output=True, text=True)
            if r.stdout.strip() == '200' and os.path.getsize(dst) > 5000:
                break
            time.sleep(3 + 3 * k)
        else:
            fail += 1; print('FAIL', name, r.stdout, flush=True)
            if os.path.exists(dst): os.remove(dst)
            t += dt.timedelta(minutes=30); continue
    ok += 1
    t += dt.timedelta(minutes=30)
print('done ok', ok, 'fail', fail, flush=True)

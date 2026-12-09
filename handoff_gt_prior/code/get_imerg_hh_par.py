import datetime as dt, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
out=sys.argv[1]
BASE='https://opendap.earthdata.nasa.gov/collections/C2723754847-GES_DISC/granules/GPM_3IMERGHH.07%3A'
CE='.dap.nc4?dap4.ce=/Grid/precipitation%5B0:1:0%5D%5B3040:1:3120%5D%5B1230:1:1290%5D'
ts=[dt.datetime(2020,7,27,15,0)+dt.timedelta(minutes=30*k) for k in range(720)]
def get(t):
    e=t+dt.timedelta(minutes=29,seconds=59); mins=t.hour*60+t.minute
    name=f"3B-HHR.MS.MRG.3IMERG.{t:%Y%m%d}-S{t:%H%M%S}-E{e:%H%M%S}.{mins:04d}.V07B.HDF5"
    dst=os.path.join(out,f"{t:%Y%m%d_%H%M}.nc4")
    if os.path.exists(dst) and os.path.getsize(dst)>5000: return 1
    tmp=dst+'.part'
    for k in range(5):
        r=subprocess.run(['curl','-sL','-m','120','-o',tmp,'-w','%{http_code}',BASE+name+CE],capture_output=True,text=True)
        if r.stdout.strip()=='200' and os.path.exists(tmp) and os.path.getsize(tmp)>5000:
            os.replace(tmp,dst); return 1
        time.sleep(3+3*k)
    if os.path.exists(tmp): os.remove(tmp)
    print('FAIL',name,r.stdout,flush=True); return 0
with ThreadPoolExecutor(8) as ex: res=list(ex.map(get,ts))
print('done ok',sum(res),'fail',720-sum(res),flush=True)

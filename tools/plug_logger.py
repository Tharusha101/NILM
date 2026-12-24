"""Smart-plug ground-truth logger and plug-CSV reader.

Polls Tasmota plugs over the local network (GET http://IP/cm?cmnd=Status%208, reads
StatusSNS.ENERGY.Power) and appends CSV rows

    timestamp_utc,unix_s,plug,appliance,power_w

    python tools/plug_logger.py --plug kettle_plug=192.168.1.50:kettle --plug heater=192.168.1.51:heater \
        --out data/local/ground_truth/session_20260924_plugs.csv --interval 1

Plugs from other apps (Tapo, Shelly, Home Assistant, ...) work too: export a CSV and give the matcher
(tools/match_events.py) a column mapping, see read_plug_csv() / `--map` below. The clock of this PC
stamps every sample (the same clock that sets the board's `ts`), so run this on the PC that runs the
board logger. Only stdlib is used.
"""
import argparse,csv,json,sys,time,urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone,timedelta
from pathlib import Path

FIELDS=['timestamp_utc','unix_s','plug','appliance','power_w']

def parse_tasmota_status8(text):
    """Power in W from a Tasmota `Status 8` reply. Raises ValueError if there is no ENERGY block."""
    try:j=json.loads(text)
    except ValueError as e:raise ValueError(f'not JSON: {e}')
    try:p=j['StatusSNS']['ENERGY']['Power']
    except (KeyError,TypeError):raise ValueError('no StatusSNS.ENERGY.Power in reply (plug without energy monitoring?)')
    if isinstance(p,list):p=p[0] if p else None   # multi-channel devices report a list
    if isinstance(p,bool) or not isinstance(p,(int,float)):raise ValueError(f'Power is not a number: {p!r}')
    return float(p)

def iso_ms(unix_s):
    return datetime.fromtimestamp(unix_s,timezone.utc).strftime('%Y-%m-%dT%H:%M:%S.')+f'{int(round(unix_s%1*1000))%1000:03d}Z'

def fetch_power(ip,timeout):
    with urllib.request.urlopen(f'http://{ip}/cm?cmnd=Status%208',timeout=timeout) as r:
        return parse_tasmota_status8(r.read().decode('utf-8','replace'))

def parse_plug_arg(s):
    """NAME=IP:APPLIANCE -> (name, ip, appliance); appliance defaults to NAME."""
    if '=' not in s:raise argparse.ArgumentTypeError(f'--plug wants NAME=IP:APPLIANCE, got {s!r}')
    name,rest=s.split('=',1)
    ip,_,app=rest.partition(':')
    if not name or not ip:raise argparse.ArgumentTypeError(f'--plug wants NAME=IP:APPLIANCE, got {s!r}')
    return name,ip,app or name

# ---- reading plug CSVs (native format or any export via a column mapping) ----

def parse_time(s,fmt='auto',tz_offset_h=0.0):
    """Unix seconds from a time string. fmt: auto|iso|unix|unix_ms|unix_us. A naive ISO time (no Z or
    offset) is local time at UTC+tz_offset_h (default UTC)."""
    s=str(s).strip()
    if fmt=='auto':
        try:float(s);fmt='unix'
        except ValueError:fmt='iso'
    if fmt in ('unix','unix_ms','unix_us'):
        return float(s)/{'unix':1,'unix_ms':1e3,'unix_us':1e6}[fmt]
    if fmt!='iso':raise ValueError(f'unknown time_format {fmt!r}')
    t=s.replace('Z','+00:00').replace(' ','T',1) if 'T' not in s else s.replace('Z','+00:00')
    d=datetime.fromisoformat(t)
    if d.tzinfo is None:d=d.replace(tzinfo=timezone(timedelta(hours=tz_offset_h)))
    return d.timestamp()

def parse_mapping(text):
    """'time=Date,power=Power (W),time_format=iso' -> dict. Keys: time, power, plug, appliance, time_format."""
    m={}
    for part in filter(None,(text or '').split(',')):
        k,_,v=part.partition('=')
        if k.strip() not in ('time','power','plug','appliance','time_format') or not v:
            raise ValueError(f'bad mapping item {part!r}')
        m[k.strip()]=v.strip()
    return m

def read_plug_csv(path,mapping=None,appliance=None,plug=None,tz_offset_h=0.0):
    """Rows (unix_s, plug, appliance, power_w) sorted by time.

    Native files (header = FIELDS) need no mapping. For other CSVs give mapping
    {'time':col,'power':col[,'plug':col][,'appliance':col][,'time_format':iso|unix|unix_ms|unix_us]};
    without plug/appliance columns, `appliance` (and optionally `plug`) name the whole file.
    Unparseable rows are skipped and counted in the second return value."""
    mapping=dict(mapping or {})
    with open(path,encoding='utf-8-sig',newline='') as f:
        r=csv.DictReader(f);cols=r.fieldnames or [];rows=[];skipped=0
        native=not mapping and 'unix_s' in cols and 'power_w' in cols
        if native:mapping={'time':'unix_s','power':'power_w','plug':'plug','appliance':'appliance','time_format':'unix'}
        for k in ('time','power'):
            if mapping.get(k) not in cols:raise ValueError(f'{path}: column for {k} ({mapping.get(k)!r}) not in header {cols}')
        fmt=mapping.get('time_format','auto')
        for row in r:
            try:
                t=parse_time(row[mapping['time']],fmt,tz_offset_h);p=float(row[mapping['power']])
            except (ValueError,TypeError,KeyError):skipped+=1;continue
            pl=(row.get(mapping['plug']) if 'plug' in mapping else None) or plug or Path(path).stem
            ap=(row.get(mapping['appliance']) if 'appliance' in mapping else None) or appliance or pl
            rows.append((t,pl,ap,p))
    rows.sort(key=lambda x:x[0])
    return rows,skipped

# ---- logger ----

def run(plugs,out,interval,timeout,duration=None,fetch=fetch_power,log=print,now=time.time,sleep=time.sleep):
    out=Path(out);out.parent.mkdir(parents=True,exist_ok=True)
    new=not out.exists() or out.stat().st_size==0
    n=0;t0=now();next_t=t0
    with open(out,'a',encoding='utf-8',newline='') as f,ThreadPoolExecutor(max_workers=max(1,len(plugs))) as ex:
        w=csv.writer(f,lineterminator='\n')
        if new:w.writerow(FIELDS)
        try:
            while duration is None or now()-t0<duration:
                futs=[(name,app,ex.submit(fetch,ip,timeout)) for name,ip,app in plugs]
                ts=now()
                for name,app,fu in futs:
                    try:p=fu.result()
                    except Exception as e:log(f'{iso_ms(now())} {name}: {type(e).__name__}: {e} (continuing)');continue
                    w.writerow([iso_ms(ts),f'{ts:.3f}',name,app,f'{p:.1f}']);n+=1
                f.flush()
                next_t+=interval
                d=next_t-now()
                if d>0:sleep(d)
                else:next_t=now()   # fell behind (timeouts): do not burst to catch up
        except KeyboardInterrupt:log('stopped (Ctrl+C)')
    return n

def main(argv=None):
    ap=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--plug',action='append',type=parse_plug_arg,required=True,metavar='NAME=IP:APPLIANCE',help='repeatable')
    ap.add_argument('--out',required=True);ap.add_argument('--interval',type=float,default=1.0)
    ap.add_argument('--timeout',type=float,default=1.5,help='per-request timeout in s')
    ap.add_argument('--duration',type=float,help='stop after this many seconds (default: until Ctrl+C)')
    a=ap.parse_args(argv)
    if a.interval<=0:ap.error('--interval must be > 0')
    print(f'logging {len(a.plug)} plug(s) every {a.interval}s to {a.out}; Ctrl+C to stop')
    n=run(a.plug,a.out,a.interval,a.timeout,a.duration)
    print(f'{n} rows written');return 0

if __name__=='__main__':sys.exit(main())

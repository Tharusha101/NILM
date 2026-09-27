"""TDHA (Transient Dataset of Household Appliances) -> device-shaped ON-event snippets.

Source: Zhang et al., "Transient dataset of household appliances with Intensive
switching events", Scientific Data 11, 2024. ScienceDB DOI 10.57760/sciencedb.13172
(version V2), licence CC BY 4.0. China, 220 V / 50 Hz, 1024 samples per mains cycle
(51.2 kHz), appliances switched by relay every 10 s.

Each CSV row is one mains cycle of one channel: Channel 1 = voltage, 2 = current.
  voltage [V] = raw / 12.90            current [A] = raw * 28.47 / 2**15
(Checked on the local WaterHeater files: 229 V and 8.3 A for an 1800 W heater.)

Only part of each archive is needed (~50 ON events per appliance mode), so zips are
read remotely: the central directory from the end of the file, then the first N MB
of the first data member, decompressed as a stream. Raw data is not kept; only 4 kHz
snippets (4800 samples, onset near 1520, as the ESP32 logger captures) are saved.

Usage:
  python sources/tdha.py local <csv> <label> <mode>      # test on an extracted CSV
  python sources/tdha.py fetch [--mb 150] [--only NAME ...]
"""
import concurrent.futures as cf
import hashlib,io,json,re,struct,sys,time,urllib.request,zlib
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly

HERE=Path(__file__).resolve().parents[1]
OUT=HERE/'snippets'
URL='https://download.scidb.cn/download?fileId={id}&dataSetType=personal&fileName={name}'
V_SCALE=1/12.90
I_SCALE=28.47/2**15
N_CYC=1024                      # samples per mains cycle
FS_SRC=51200
BUF,PRE_ON=4800,1520            # device buffer layout at 4 kHz
SRC_LEN=BUF*64//5+2*N_CYC       # source samples needed for one snippet (+ margins)

# name -> (size, fileId, md5); from the ScienceDB file API (2026-09-24).
FILES={
 'Background.zip':(31759982,'3cb8cfaaa8db2662a038a75c1f6e0d05','342be85080406e2204a7319302addfe6'),
 'Displayer.zip':(1492992146,'d19d268d0a1d4c9e14fabc328a93e71d','494f108397252df979dfb0134d5bfd23'),
 'EggBoiler.zip':(2086798152,'6e005d7942d080659e69e36e4484e84d','ad1a8f45c5a504798b389709d6190c72'),
 'Fan_1stSpeed.zip':(1880652530,'6fef351c5df70665ed648efc3583983b','974dbab3b94aacaaf3e39231eb9cfa48'),
 'Fan_3rdSpeed.zip':(1821337207,'354a8dd5ed6ee00c31b5cce4b17909fc','03dca7be33e4d86ad1f86de38e2678da'),
 'Hairdryer_1stSpeedCoolWind.zip':(1955986276,'722c119eb19e5151e71d984e234a4b3c','124791fcb00ce5304f5a2a2495934a0f'),
 'Hairdryer_1stSpeedLowTemperatureWind.zip':(2083042388,'518b0cf66021bfea195efd238808eee2','5e13340d4d07a46b857d99192b82bd0d'),
 'LargeHumidifierHalfPower.zip':(2115011385,'d575fd044a817419f9d3bcddf7c3a632','a8e64d44c24a668c2c7d453d76be4f2a'),
 'LargeHumidifierMaxPower.zip':(1863636354,'9957738b4b951557c2eff1356cb9520a','64d9efefd07434ecb3c934f33a6c40f0'),
 'LargeHumidifierQuarterPower.zip':(1878351932,'a1bbfecf34c7773835ecf98272bf3f9c','967dfc54c5a39f017b1937d3fad0187c'),
 'LargeHumidifierThreeQuartersPower.zip':(1773427119,'afdcdef9f04b347a56bc980e4afc1045','ddd813dbc976017a6453128955e7eb2c'),
 'MicrowaveDefrosting.zip':(2536241214,'0ec741a84d83ef48ff9a16cef046d75e','da87a7b5e7eda5528d309748b3ffc19d'),
 'MicrowaveHighHeat.zip':(2569575781,'989f486d6805177d1b121e5075e7aa0f','3474abf69714c73a85ac32a9af254452'),
 'MicrowaveLowHeat.zip':(2173232505,'e0b4f346f7d847973c852b97a40aa183','1913e8e3ff9a2543b0d66c9509e45039'),
 'MicrowaveMediumHeat.zip':(2326663143,'4192023d67d34fa195b50787a5512712','4b971d0909b5ede4d4e9f3dc8f8eb67e'),
 'MobilePhone.zip':(1826853784,'5c0c982f5373dd525ec3df0b1b53f9eb','6e845115f1d03a6cb28bd886f0d93542'),
 'Router.zip':(1732980589,'fdd9088850504563d2dc2b39a8428cbd','b901f026d34d8fcf42dfa065a766b4f6'),
 'SmallHumidifierHalfPower.zip':(2127560467,'3610b3c1a5ce5ce63997f9967f43ff97','eccf86ab4f305d2a5de5da5b07e3aa9a'),
 'SmallHumidifierMaxPower.zip':(1880610947,'7a6f1926d6cb3d2ca7fe749c4e9e511d','a614eedc10eda84deeab480d25a8028d'),
 'TableLamp.zip':(1840644723,'913f40188631ac4e9c94fd431d5b9a77','2e26766a8620d294c8b927a3f8988d72'),
 'WaterHeater.zip':(2264837998,'4660c216df5ea409181597b96d925ce7','c0ef7895083d28a18bb394e79f38d4cb'),
 'Aggregate.zip':(4651833023,'2a5c9efa60ced928783d59d382c187bc','7159d0835143b3d4ce71664f61010af3'),
}
# Archive -> (class label, mode). One physical unit per appliance type in TDHA.
LABELS={'Displayer':('Monitor',''),'EggBoiler':('Heater','egg_boiler'),'TableLamp':('Lamp',''),
        'MobilePhone':('PhoneCharger',''),'Router':('Router',''),'WaterHeater':('Heater','kettle_1800W')}
def label_of(name):
    stem=name[:-4]
    if stem in LABELS:return LABELS[stem]
    for prefix,label in (('Fan_','Fan'),('Hairdryer_','HairDryer'),('LargeHumidifier','Humidifier'),
                         ('SmallHumidifier','Humidifier'),('Microwave','Microwave')):
        if stem.startswith(prefix):return label,stem[len(prefix):] if prefix.endswith('_') else stem
    return None,None

# ------------------------------------------------------------------ parsing
def cycles(lines):
    """Yield (index, recv_seconds, voltage_cycle, current_cycle) from CSV lines."""
    volt={}   # voltage rows by index; rows sometimes arrive as V,V,I,I instead of V,I,V,I
    for line in lines:
        p=line.split(',',7)
        if len(p)<8 or not p[0].isdigit():continue
        idx=int(p[4]);ch=p[5]
        try:vals=np.array(p[7].strip().split('|'),dtype=np.float32)
        except ValueError:continue
        if len(vals)!=N_CYC:continue
        m=re.search(r'(\d+):(\d+):([\d.]+)$',p[3])
        t=int(m.group(1))*3600+int(m.group(2))*60+float(m.group(3)) if m else float('nan')
        if ch=='1':
            volt[idx]=vals
            if len(volt)>8:volt.pop(next(iter(volt)))
        elif ch=='2':
            v=volt.pop(idx,None)
            yield idx,t,(v*V_SCALE if v is not None else np.full(N_CYC,np.nan,np.float32)),vals*I_SCALE

def segments(cyc_iter,max_cycles=None):
    """Group consecutive cycles (current index +1 mod 256) into continuous arrays.
    RecvTime is the PC arrival time (bursty), so it is not used for continuity."""
    seg=[];last=None;count=0
    for idx,t,v,i in cyc_iter:
        cont=last is not None and (idx-last[0])%256==1
        if seg and not cont:
            yield seg;seg=[]
        seg.append((t,v,i));last=(idx,t);count+=1
        if max_cycles and count>=max_cycles:break
    if seg:yield seg

def on_events(seg,label,mode,source,rng,step_a=0.15,k_hi=None):
    """Find relay switch-ons in one continuous segment and cut device-shaped snippets.
    step_a = the C3 detector's minimum step (0.15 A), so multi-stage starts are aligned
    on the step the device would trigger on, not on a smaller earlier stage."""
    cur=np.concatenate([c[2] for c in seg]);volt=np.concatenate([c[1] for c in seg])
    n=len(seg)
    r=np.array([np.sqrt(np.mean((c[2]-c[2].mean())**2)) for c in seg])
    out=[];k=30;k_hi=n-50 if k_hi is None else min(k_hi,n-50)
    while k<k_hi:
        pre=np.median(r[k-25:k-2]);post=np.median(r[k+15:k+45])
        if r[k]-pre>step_a and post-pre>step_a:
            # Onset cycle: first cycle clearly above the pre level.
            onset_src=k*N_CYC
            jitter=int(rng.integers(-80,61))
            start=onset_src-(PRE_ON+jitter)*64//5-N_CYC
            stop=start+SRC_LEN
            if start>=0 and stop<=len(cur):
                y=resample_poly(cur[start:stop].astype(np.float64),5,64,window=('kaiser',5.0))
                y=y[80:80+BUF].astype(np.float32)          # drop filter edge (one 4 kHz cycle)
                vr=float(np.sqrt(np.nanmean(volt[k*N_CYC-20*N_CYC:k*N_CYC]**2)))
                out.append(dict(x=y,label=label,mode=mode,source=source,t=seg[k][0],
                                pre_a=float(pre),post_a=float(post),v_rms=vr))
            k+=200   # relay period is 10 s (500 cycles); skip well past this event
        else:k+=1
    return out

def stream_events(cyc_iter,label,mode,source,rng,window=6000,keep=200):
    """Process continuous cycles in overlapping windows so memory stays small.
    Each window accepts onsets in [30, len-170); the last 200 cycles carry over,
    so every onset is examined exactly once."""
    events=[];buf=[];last=None
    def flush(final):
        nonlocal buf
        if len(buf)>=100:
            events.extend(on_events(buf,label,mode,source,rng,k_hi=None if final else len(buf)-(keep-30)))
        buf=buf[-keep:] if not final else []
    for idx,t,v,i in cyc_iter:
        if last is not None and (idx-last)%256!=1:flush(True)
        buf.append((t,v,i));last=idx
        if len(buf)>=window:flush(False)
    flush(True)
    return events

def save(name,events):
    OUT.mkdir(exist_ok=True)
    if not events:print(f'{name}: no events');return
    x=np.stack([e.pop('x') for e in events])
    np.savez_compressed(OUT/f'tdha_{name}.npz',x=x,meta=json.dumps(events))
    print(f'{name}: {len(events)} ON events saved, pre {np.median([e["pre_a"] for e in events]):.3f} A, '
          f'post {np.median([e["post_a"] for e in events]):.3f} A, V {np.median([e["v_rms"] for e in events]):.1f}',flush=True)

# ------------------------------------------------------------------ remote zip
def fetch_range(url,a,b,tries=10):
    for n in range(tries):
        try:
            req=urllib.request.Request(url,headers={'Range':f'bytes={a}-{b}'})
            with urllib.request.urlopen(req,timeout=60) as r:data=r.read()
            if len(data)==b-a+1:return data
        except Exception:time.sleep(2+3*n)
    raise IOError(f'range {a}-{b} failed')

def fetch_parallel(url,a,b,chunk=4<<20,workers=12):
    workers=int(__import__('os').environ.get('TDHA_WORKERS',workers))
    parts=[(s,min(s+chunk-1,b)) for s in range(a,b+1,chunk)]
    with cf.ThreadPoolExecutor(workers) as ex:
        return b''.join(ex.map(lambda p:fetch_range(url,*p),parts))

def central_directory(url,size):
    tail_len=min(size,1<<20);tail=fetch_range(url,size-tail_len,size-1)
    e=tail.rfind(b'PK\x05\x06');cd_size,cd_off=struct.unpack('<II',tail[e+12:e+20])
    z=tail.rfind(b'PK\x06\x06')
    if z>=0:cd_size,cd_off=struct.unpack('<QQ',tail[z+40:z+56])
    cd=tail[cd_off-(size-tail_len):] if cd_off>=size-tail_len else fetch_range(url,cd_off,cd_off+cd_size-1)
    entries=[];p=0
    while cd[p:p+4]==b'PK\x01\x02':
        method,=struct.unpack('<H',cd[p+10:p+12]);csize,usize=struct.unpack('<II',cd[p+20:p+28])
        nlen,elen,clen=struct.unpack('<HHH',cd[p+28:p+34]);off,=struct.unpack('<I',cd[p+42:p+46])
        name=cd[p+46:p+46+nlen].decode('utf-8','replace');extra=cd[p+46+nlen:p+46+nlen+elen]
        q=0
        while q<len(extra):   # zip64 extended information
            hid,hlen=struct.unpack('<HH',extra[q:q+4]);body=extra[q+4:q+4+hlen];r=0
            if hid==1:
                if usize==0xFFFFFFFF:usize,=struct.unpack('<Q',body[r:r+8]);r+=8
                if csize==0xFFFFFFFF:csize,=struct.unpack('<Q',body[r:r+8]);r+=8
                if off==0xFFFFFFFF:off,=struct.unpack('<Q',body[r:r+8])
            q+=4+hlen
        entries.append(dict(name=name,method=method,csize=csize,usize=usize,offset=off))
        p+=46+nlen+elen+clen
    return entries

def member_lines(url,entry,limit):
    """Lines from the first `limit` compressed bytes of a zip member, decompressed as a stream."""
    head=fetch_range(url,entry['offset'],entry['offset']+29)
    nlen,elen=struct.unpack('<HH',head[26:30]);start=entry['offset']+30+nlen+elen
    n=min(entry['csize'],limit);raw=fetch_parallel(url,start,start+n-1)
    dec=zlib.decompressobj(-15) if entry['method']==8 else None
    rest=''
    for a in range(0,len(raw),8<<20):
        chunk=raw[a:a+(8<<20)]
        text=rest+(dec.decompress(chunk) if dec else chunk).decode('utf-8','replace')
        lines=text.split('\n');rest=lines.pop()
        yield from lines
    if n>=entry['csize'] and rest:yield rest   # complete member: last line is whole

def fetch(name,mb,rng):
    size,fid,_=FILES[name];url=URL.format(id=fid,name=name)
    label,mode=label_of(name)
    entries=central_directory(url,size)
    data=[e for e in entries if e['name'].lower().endswith('.csv') and 'sign' not in e['name'].lower()]
    data.sort(key=lambda e:e['offset'])
    print(f'{name}: {len(entries)} members, reading first {mb} MB of {data[0]["name"]} '
          f'({data[0]["csize"]/1e6:.0f} MB compressed)',flush=True)
    t0=time.time()
    events=stream_events(cycles(member_lines(url,data[0],mb<<20)),label,mode,f'TDHA/{name}/{data[0]["name"]}',rng)
    print(f'  {time.time()-t0:.0f} s',flush=True)
    save(name[:-4],events)
    return len(events)

if __name__=='__main__':
    rng=np.random.default_rng(20260924)
    if sys.argv[1]=='local':
        path,label,mode=sys.argv[2],sys.argv[3],sys.argv[4]
        with open(path) as f:
            f.readline()
            import itertools
            lim=int(sys.argv[5]) if len(sys.argv)>5 else None
            ev=stream_events(itertools.islice(cycles(f),lim),label,mode,f'TDHA/local/{Path(path).name}',rng)
        save('local_'+Path(path).stem,ev)
    elif sys.argv[1]=='fetch':
        mb=int(sys.argv[sys.argv.index('--mb')+1]) if '--mb' in sys.argv else 150
        names=sys.argv[sys.argv.index('--only')+1:] if '--only' in sys.argv else [n for n in FILES if n not in('Aggregate.zip','Background.zip')]
        for name in names:
            if (OUT/f'tdha_{name[:-4]}.npz').exists():print(f'{name}: already done');continue
            try:fetch(name,mb,rng)
            except Exception as e:print(f'{name}: FAILED {e}',flush=True)

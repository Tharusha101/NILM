"""NILM Viewer: live window for the ESP32-C3 NILM monitor.

Start with "Start NILM Viewer.bat" (or: tools/.venv_viewer/Scripts/python tools/nilm_viewer.py).
Connects to the board's USB serial port, shows current, events, the model's class
scores, running and finished devices, and saves everything to logs/viewer_*.log in
the same format as tools/record.py (so tools/analyze.py can read it).
"""
import datetime,glob,json,os,queue,subprocess,sys,threading,time,traceback
import tkinter as tk
from tkinter import ttk,messagebox
from pathlib import Path
import serial
from serial.tools import list_ports

HERE=Path(__file__).resolve().parent
LOGS=HERE.parent/'logs'
CHART_SECONDS=300
POLL_STATUS_S=2.0          # ask the board for a status line this often (live readings)
ESPRESSIF_VID=0x303A

# ----------------------------------------------------------------------------- serial
class Link(threading.Thread):
    """Reads the board in the background; pushes (pc_time, line) to a queue and a log file."""
    def __init__(self,port,raw,out_q,log_path):
        super().__init__(daemon=True)
        self.port,self.raw,self.q,self.log_path=port,raw,out_q,log_path   # raw: plain bool (tkinter variables are not thread-safe)
        self.stop_flag=threading.Event();self.ser=None;self.lock=threading.Lock()

    def send(self,text):
        with self.lock:
            try:
                if self.ser:self.ser.write((text+'\n').encode())
            except Exception:pass

    def hello(self):
        self.send(f'time {time.time():.3f}')
        self.send('raw on' if self.raw else 'raw off')

    def run(self):
        buf=b'';last_poll=0
        with open(self.log_path,'a',encoding='utf-8') as log:
            log.write(f'# recording started {datetime.datetime.now().isoformat(timespec="seconds")} port={self.port} (NILM Viewer)\n');log.flush()
            while not self.stop_flag.is_set():
                if self.ser is None:
                    try:
                        s=serial.Serial();s.port=self.port;s.baudrate=115200;s.timeout=0.2;s.dtr=False;s.rts=False;s.open()
                        with self.lock:self.ser=s
                        buf=b''   # drop the half line cut off by the disconnect
                        self.q.put(('link','connected'));self.hello()
                    except Exception as e:
                        self.q.put(('link',f'waiting for {self.port} ({type(e).__name__})'));time.sleep(1);continue
                try:
                    chunk=self.ser.read(4096)
                except Exception:
                    with self.lock:
                        try:self.ser.close()
                        except Exception:pass
                        self.ser=None
                    log.write(f'{datetime.datetime.now().isoformat(timespec="milliseconds")} # serial disconnected\n');log.flush()
                    self.q.put(('link','disconnected - reconnecting'));continue
                buf+=chunk
                while b'\n' in buf:
                    line,buf=buf.split(b'\n',1);text=line.decode(errors='replace').rstrip()
                    stamp=datetime.datetime.now().isoformat(timespec='milliseconds')
                    # Raw waveform lines are large; keep them in the log, not in the window.
                    log.write(f'{stamp} {text}\n');log.flush()
                    if '"type":"boot"' in text:self.hello()
                    if '"type":"raw"' not in text:self.q.put(('line',(stamp,text)))
                if time.time()-last_poll>POLL_STATUS_S:
                    self.send('status');last_poll=time.time()
            log.write(f'# recording ended {datetime.datetime.now().isoformat(timespec="seconds")}\n')
        with self.lock:
            if self.ser:
                try:self.ser.close()
                except Exception:pass
            self.ser=None

    def stop(self):self.stop_flag.set()

def reset_board(port):
    """Hard-reset via esptool (same method as tools/record.py --reset)."""
    tool=glob.glob(os.path.expanduser(r'~/.platformio/packages/tool-esptoolpy*/esptool.py'))
    py=next((p for p in map(os.path.expanduser,('~/.platformio/penv/Scripts/python.exe','~/.platformio/penv/bin/python')) if os.path.exists(p)),None)
    if not tool or not py:raise RuntimeError('esptool not found: press the RESET button on the board instead')
    r=subprocess.run([py,tool[0],'--chip','esp32c3','--port',port,'--after','hard_reset','chip_id'],capture_output=True,text=True,timeout=60)
    if r.returncode!=0:raise RuntimeError(r.stdout[-400:]+r.stderr[-400:])

def find_ports():
    ports=list(list_ports.comports())
    esp=[p.device for p in ports if p.vid==ESPRESSIF_VID]
    return esp+[p.device for p in ports if p.device not in esp]

# ----------------------------------------------------------------------------- window
class Viewer(tk.Tk):
    def __init__(self,autoclose=None):
        super().__init__()
        self.title('NILM Viewer - ESP32-C3 appliance monitor');self.geometry('1280x860');self.minsize(1000,700)
        style=ttk.Style(self)
        if 'clam' in style.theme_names():style.theme_use('clam')
        style.configure('Big.TLabel',font=('Segoe UI',20,'bold'));style.configure('Small.TLabel',font=('Segoe UI',9),foreground='#555')
        style.configure('Label.TLabel',font=('Segoe UI',26,'bold'))
        self.q=queue.Queue();self.link=None;self.raw=tk.BooleanVar(value=True)
        self.series=[];self.markers=[];self.classes=[];self.stats=dict(on=0,off=0,labelled=0)
        self.guess={}          # device_id -> (best guess, score) from its ON event
        self.last_on_id=None
        self.autoclose=autoclose;self.lines_seen=0;self.status_seen=0
        self.build();self.refresh_ports();self.after(100,self.pump)
        self.protocol('WM_DELETE_WINDOW',self.on_close)
        if autoclose:self.after(int(autoclose*1000),self.on_close)

    # --- layout
    def build(self):
        top=ttk.Frame(self,padding=6);top.pack(fill='x')
        ttk.Label(top,text='Port').pack(side='left')
        self.port=ttk.Combobox(top,width=10,state='readonly');self.port.pack(side='left',padx=4)
        ttk.Button(top,text='Refresh',command=self.refresh_ports).pack(side='left')
        self.connect_btn=ttk.Button(top,text='Connect',command=self.toggle);self.connect_btn.pack(side='left',padx=6)
        ttk.Button(top,text='Reset board',command=self.reset).pack(side='left')
        ttk.Checkbutton(top,text='Save raw waveforms (for retraining)',variable=self.raw,command=self.raw_changed).pack(side='left',padx=10)
        self.link_lbl=ttk.Label(top,text='not connected',style='Small.TLabel');self.link_lbl.pack(side='left',padx=10)
        self.board_lbl=ttk.Label(top,text='',style='Small.TLabel');self.board_lbl.pack(side='right')

        tiles=ttk.Frame(self,padding=(6,0));tiles.pack(fill='x')
        self.tile={}
        for key,title in [('now','Total current'),('power','Est. power (230 V)'),('tracked','Tracked devices'),
                          ('thr','Detection threshold'),('fs','Samples / s'),('health','Clipped / late / spikes')]:
            f=ttk.LabelFrame(tiles,text=title,padding=6);f.pack(side='left',fill='x',expand=True,padx=3)
            self.tile[key]=ttk.Label(f,text='-',style='Big.TLabel');self.tile[key].pack()

        now_box=ttk.LabelFrame(self,text='Running now (tracked devices;  ? = model not confident, best guess shown)',padding=6)
        now_box.pack(fill='x',padx=6,pady=(4,0))
        self.now_line=ttk.Label(now_box,text='nothing running',font=('Segoe UI',16,'bold'),foreground='#1f4fb0');self.now_line.pack(anchor='w')
        mid=ttk.Frame(self,padding=6);mid.pack(fill='both',expand=True)
        chart_box=ttk.LabelFrame(mid,text=f'Total current, last {CHART_SECONDS//60} min  (green = ON, red = OFF)',padding=4)
        chart_box.pack(side='left',fill='both',expand=True)
        self.chart=tk.Canvas(chart_box,bg='white',height=260,highlightthickness=0);self.chart.pack(fill='both',expand=True)
        self.chart.bind('<Configure>',lambda e:self.draw_chart())
        last=ttk.LabelFrame(mid,text='Last switch-on - what the model thought',padding=6);last.pack(side='left',fill='both',padx=(6,0))
        self.last_label=ttk.Label(last,text='-',style='Label.TLabel');self.last_label.pack(anchor='w')
        self.last_info=ttk.Label(last,text='waiting for an appliance to switch on',style='Small.TLabel',wraplength=380,justify='left')
        self.last_info.pack(anchor='w',pady=(0,6))
        self.bars=tk.Canvas(last,width=380,height=230,bg='white',highlightthickness=0);self.bars.pack()
        ttk.Label(last,text='Accepted when best score >= 0.60 and 0.10 ahead of the next.\n"LEDLight" = small switch-mode electronics (LEDs, chargers, adapters).',
                  style='Small.TLabel',justify='left').pack(anchor='w',pady=(6,0))

        tables=ttk.Frame(self,padding=6);tables.pack(fill='both',expand=True)
        left=ttk.Frame(tables);left.pack(side='left',fill='both',expand=True)
        self.running=self.table(left,'Running now',[('id',40),('label',130),('conf',60),('current_a',80),('on_for',80),('energy',90)])
        self.finished=self.table(left,'Finished devices',[('time',80),('label',130),('current_a',80),('duration',80),('energy',90),('how',120)])
        right=ttk.Frame(tables);right.pack(side='left',fill='both',expand=True,padx=(6,0))
        self.events=self.table(right,'Events',[('time',70),('#',40),('dir',40),('device_a',70),('before',60),('label',110),('guess',110),('score',55),('reason',170)],height=12)
        self.events.tag_configure('on',foreground='#1b7f2a');self.events.tag_configure('off',foreground='#b02020')
        self.events.tag_configure('boot',foreground='#1f4fb0')
        foot=ttk.Frame(self,padding=(6,0,6,6));foot.pack(fill='x')
        self.foot=ttk.Label(foot,text='',style='Small.TLabel');self.foot.pack(side='left')

    def table(self,parent,title,cols,height=6):
        box=ttk.LabelFrame(parent,text=title,padding=4);box.pack(fill='both',expand=True,pady=(0,4))
        tv=ttk.Treeview(box,columns=[c for c,_ in cols],show='headings',height=height)
        for c,w in cols:tv.heading(c,text=c);tv.column(c,width=w,anchor='w',stretch=True)
        sb=ttk.Scrollbar(box,orient='vertical',command=tv.yview);tv.configure(yscrollcommand=sb.set)
        tv.pack(side='left',fill='both',expand=True);sb.pack(side='right',fill='y')
        return tv

    # --- connection
    def raw_changed(self):
        if self.link:self.link.raw=self.raw.get();self.link.hello()

    def refresh_ports(self):
        ports=find_ports();self.port['values']=ports
        if ports and not self.port.get():self.port.set(ports[0])

    def toggle(self):
        if self.link:self.disconnect();return
        port=self.port.get()
        if not port:messagebox.showinfo('NILM Viewer','No serial port found. Plug in the board and press Refresh.');return
        LOGS.mkdir(exist_ok=True)
        self.log_path=LOGS/f'viewer_{datetime.datetime.now():%Y%m%d_%H%M%S}.log'
        self.link=Link(port,self.raw.get(),self.q,self.log_path);self.link.start()
        self.connect_btn.config(text='Disconnect');self.foot.config(text=f'Saving to {self.log_path}')

    def disconnect(self):
        if self.link:self.link.stop();self.link.join(timeout=2);self.link=None
        self.connect_btn.config(text='Connect');self.link_lbl.config(text='not connected')

    def reset(self):
        port=self.port.get()
        if not port:return
        was=self.link is not None
        self.disconnect();self.link_lbl.config(text='resetting board...');self.update()
        try:reset_board(port)
        except Exception as e:messagebox.showwarning('Reset',str(e))
        if was:self.toggle()

    def on_close(self):
        self.disconnect();self.destroy()

    # --- incoming data
    def pump(self):
        try:
            while True:
                kind,payload=self.q.get_nowait()
                if kind=='link':self.link_lbl.config(text=payload)
                else:
                    # One odd record must not stop the window from updating.
                    try:self.handle(*payload)
                    except Exception:traceback.print_exc()
        except queue.Empty:pass
        self.after(100,self.pump)

    def handle(self,stamp,text):
        self.lines_seen+=1
        if not text.startswith('{'):
            if 'SELF_TEST=FAIL' in text:messagebox.showerror('Board','Model self-test FAILED on the board: the model arithmetic differs from training.')
            return
        try:j=json.loads(text)
        except ValueError:return
        clock=stamp[11:19];t=j.get('type')
        if t=='boot':
            self.classes=j.get('classes',[])
            self.guess.clear();self.last_on_id=None   # device ids restart at 1 after a reset
            self.board_lbl.config(text=f"model {j.get('model')}  |  self-test {j.get('self_test')}  |  {len(self.classes)} classes  |  boot current {j.get('boot_current_a')} A")
            self.events.insert('',0,values=(clock,'','BOOT','','','','','',f"self-test {j.get('self_test')}"),tags=('boot',))
        elif t=='status':self.on_status(j)
        elif t=='event':self.on_event(clock,j)
        elif t=='device_off':
            self.finished.insert('',0,values=(clock,self.name_of(j['device_id'],j['label'],j.get('confident')),f"{j['current_a']:.3f}",
                                             fmt_dur(j['duration_s']),f"{j['energy_vah']:.2f} VAh",j.get('closed_by','')))
            if j['device_id']==self.last_on_id:
                self.last_info.config(text=self.last_info.cget('text')+f"\n>> This device switched OFF at {clock} (ran {fmt_dur(j['duration_s'])}).")

    def name_of(self,device_id,label,confident):
        """Model label, or 'Fan? (0.57)' when the model was not confident but had a best guess."""
        if label=='unknown_at_boot':return 'unknown (on at boot)'
        if confident or label!='unknown':return label
        g=self.guess.get(device_id)
        return f"{g[0]}? ({g[1]:.2f})" if g else label

    def on_status(self,j):
        self.status_seen+=1
        now=j.get('now_a',0.0)
        self.tile['now'].config(text=f'{now:.3f} A');self.tile['power'].config(text=f"{now*230:.0f} VA")
        self.tile['tracked'].config(text=f"{len(j.get('running',[]))}  ({j.get('tracked_a',0):.2f} A)")
        self.tile['thr'].config(text=f"{j.get('threshold_a',0):.2f} A")
        self.tile['fs'].config(text=f"{j.get('sample_rate_hz',0):.0f}")
        self.tile['health'].config(text=f"{j.get('clipped',0)} / {j.get('late',0)} / {j.get('transients',0)}")
        self.running.delete(*self.running.get_children());parts=[]
        for r in j.get('running',[]):
            name=self.name_of(r['device_id'],r['label'],r.get('confident'))
            self.running.insert('','end',values=(r['device_id'],name,'yes' if r.get('confident') else 'no',f"{r['current_a']:.3f}",
                                                 fmt_dur(r['on_for_s']),f"{r['energy_vah']:.2f} VAh"))
            parts.append(f"{name}  {r['current_a']:.2f} A")
        self.now_line.config(text='   |   '.join(parts) if parts else 'nothing running')
        t=time.time();self.series.append((t,now))
        self.series=[p for p in self.series if t-p[0]<=CHART_SECONDS]
        self.draw_chart()

    def on_event(self,clock,j):
        d=j['dir'];score=j.get('score')
        flags=[]
        if j.get('kind')=='level_change':flags.append('level change')
        if j.get('late_trigger'):flags.append('late')
        if j.get('merged'):flags.append('merged')
        if not j.get('capture',{'ok':True})['ok']:flags.append('capture problem')
        reason=j.get('reason','')+(' ('+', '.join(flags)+')' if flags else '')
        self.events.insert('',0,values=(clock,j.get('event',''),d.upper(),f"{j['device_a']:.3f}",
                                        f"{j['before_a']:.2f}" if 'before_a' in j else '',j['label'],j.get('candidate',''),
                                        f'{score:.2f}' if score is not None else '',reason),tags=(d,))
        self.markers.append((time.time(),d));self.draw_chart()
        self.stats['on' if d=='on' else 'off']+=1
        if d=='on':
            if j['label']!='unknown':self.stats['labelled']+=1
            if 'device_id' in j and j.get('candidate') and not j.get('merged'):self.guess[j['device_id']]=(j['candidate'],j.get('score',0))
            self.last_on_id=j.get('device_id');self.show_last(j)
        self.foot.config(text=f"Saving to {getattr(self,'log_path','')}   |   ON {self.stats['on']}  OFF {self.stats['off']}  labelled {self.stats['labelled']}")

    def show_last(self,j):
        label=j['label'];cand=j.get('candidate')
        self.last_label.config(text=label if label!='unknown' else (f'unknown  (best guess: {cand})' if cand else 'unknown'),
                               foreground='#1b7f2a' if label!='unknown' else '#a06000')
        info=f"{j['device_a']:.3f} A switched on"
        if 'before_a' in j:info+=f", {j['before_a']:.2f} A already running"
        info+=f".  Reason: {j.get('reason','')}"
        if 'score' in j:info+=f".  Score {j['score']:.2f}, margin {j['margin']:.2f}"
        self.last_info.config(text=info)
        self.bars.delete('all')
        scores=j.get('scores') or {}
        if not scores:
            self.bars.create_text(190,110,text='No class scores:\nthe capture could not be classified\n('+j.get('reason','')+')',justify='center',fill='#777')
            return
        items=sorted(scores.items(),key=lambda kv:-kv[1]);w=int(self.bars['width']);h=int(self.bars['height'])
        row=min(24,h//max(1,len(items)))
        for i,(name,v) in enumerate(items):
            y=i*row+2;bw=int((w-150)*v)
            color='#2e8b57' if (name==label) else ('#e0a030' if name==cand else '#9bb0c8')
            self.bars.create_text(4,y+row/2,text=name,anchor='w',font=('Segoe UI',9))
            self.bars.create_rectangle(110,y+3,110+bw,y+row-3,fill=color,outline='')
            self.bars.create_text(115+bw,y+row/2,text=f'{v:.2f}',anchor='w',font=('Segoe UI',9))
        x=110+int((w-150)*0.60);self.bars.create_line(x,0,x,len(items)*row,fill='#c33',dash=(3,2))
        self.bars.create_text(x+2,len(items)*row+8,text='0.60',fill='#c33',anchor='w',font=('Segoe UI',8))

    def draw_chart(self):
        c=self.chart;c.delete('all');w=c.winfo_width();h=c.winfo_height()
        if w<50 or h<50:return
        l,r,t,b=50,10,10,25;now=time.time()
        top=max([v for _,v in self.series]+[0.5])*1.15
        for k in range(5):
            y=b+(h-t-b)*k/4;val=top*k/4;yy=h-y
            c.create_line(l,yy,w-r,yy,fill='#eee');c.create_text(l-4,yy,text=f'{val:.2f}',anchor='e',font=('Segoe UI',8),fill='#666')
        for m in range(0,CHART_SECONDS+1,60):
            x=l+(w-l-r)*(1-m/CHART_SECONDS);c.create_text(x,h-8,text=f'-{m//60} min' if m else 'now',font=('Segoe UI',8),fill='#666')
        X=lambda ts:l+(w-l-r)*(1-(now-ts)/CHART_SECONDS);Y=lambda v:h-b-(h-t-b)*v/top
        for ts,d in self.markers:
            if now-ts<=CHART_SECONDS:c.create_line(X(ts),t,X(ts),h-b,fill='#2e8b57' if d=='on' else '#c0392b',dash=(4,3))
        pts=[(X(ts),Y(v)) for ts,v in self.series]
        if len(pts)>1:c.create_line(*[p for xy in pts for p in xy],fill='#1f4fb0',width=2)
        c.create_text(l+4,t+8,text='A',anchor='w',font=('Segoe UI',9,'bold'),fill='#666')

def fmt_dur(s):
    s=int(float(s));return f'{s//3600}h{s%3600//60:02d}m' if s>=3600 else (f'{s//60}m{s%60:02d}s' if s>=60 else f'{s}s')

if __name__=='__main__':
    auto=float(sys.argv[sys.argv.index('--autoclose')+1]) if '--autoclose' in sys.argv else None
    app=Viewer(autoclose=auto)
    if '--connect' in sys.argv:app.after(500,app.toggle)
    app.mainloop()
    if auto:print(f'lines {app.lines_seen}, status {app.status_seen}, events {app.stats}')

"""Record the logger's serial output with PC timestamps (does not reset the board).

Usage: python tools/record.py COM12 <seconds> logs/<name>.log
Each line is prefixed with the PC's local time so you can match your notes.
"""
import datetime,sys,time
import serial

port,secs,out=sys.argv[1],float(sys.argv[2]),sys.argv[3]
end=time.time()+secs;s=None;buf=b''
with open(out,'a',encoding='utf-8') as f:
    f.write(f'# recording started {datetime.datetime.now().isoformat(timespec="seconds")} port={port}\n');f.flush()
    while time.time()<end:
        if s is None:
            try:
                s=serial.Serial();s.port=port;s.baudrate=115200;s.timeout=0.2;s.dtr=False;s.rts=False;s.open()
            except Exception:
                s=None;time.sleep(0.2);continue
        try:buf+=s.read(4096)
        except Exception:
            f.write(f'{datetime.datetime.now().isoformat(timespec="milliseconds")} # serial disconnected\n');s=None;continue
        while b'\n' in buf:
            line,buf=buf.split(b'\n',1)
            f.write(f'{datetime.datetime.now().isoformat(timespec="milliseconds")} {line.decode(errors="replace").rstrip()}\n');f.flush()
    f.write(f'# recording ended {datetime.datetime.now().isoformat(timespec="seconds")}\n')

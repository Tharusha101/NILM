"""Record the NILM monitor's serial output with PC timestamps.

Usage:
  python tools/record.py COM12 <seconds> data/local/logs/<name>.log [--reset] [--raw]

--raw     send "raw on" so every event also logs its raw waveform (for diagnosis/retraining)
--reset   restart the board first (via esptool, as used for uploads). Keep all
          appliances OFF during the first seconds so the zero calibration is clean.
The PC clock is sent to the board ("time <unix>") so records carry real "ts" times, and the
board's self-describing {"type":"info"} record (firmware, model, calibration, thresholds) is requested
right after connecting, so it is the first JSON line below the "# recording started" header.
Each saved line is prefixed with the PC's local time.
"""
import datetime,glob,os,subprocess,sys,time
import serial

def esptool_reset(port):
    tool=glob.glob(os.path.expanduser(r'~/.platformio/packages/tool-esptoolpy*/esptool.py'))
    if not tool:raise SystemExit('esptool.py not found; press the board RESET button instead')
    subprocess.run([sys.executable,tool[0],'--chip','esp32c3','--port',port,'--after','hard_reset','chip_id'],
                   capture_output=True,check=True)

def open_port(port):
    s=serial.Serial();s.port=port;s.baudrate=115200;s.timeout=0.2;s.dtr=False;s.rts=False;s.open();return s

def send_hello(s,raw=False,now=None):
    """Send the PC clock, ask for the self-describing "info" record ("i"; firmware >= 0.2), optionally raw mode."""
    s.write(f'time {(time.time() if now is None else now):.3f}\n'.encode())
    s.write(b'i\n')
    if raw:s.write(b'raw on\n')

def record(port,secs,out,raw=False,opener=open_port):
    """Log the serial stream to `out`; `opener` is injectable so tests can use a fake port."""
    end=time.time()+secs;s=None;buf=b'';time_sent=0.0
    with open(out,'a',encoding='utf-8') as f:
        f.write(f'# recording started {datetime.datetime.now().isoformat(timespec="seconds")} port={port}\n');f.flush()
        while time.time()<end:
            if s is None:
                try:s=opener(port)
                except Exception:time.sleep(0.05);continue
                time_sent=0.0   # new connection: resend clock and info request
            # (Re)send the clock (and raw mode) after connecting, after a boot record, and every 10 minutes.
            if time.time()-time_sent>600:
                try:
                    send_hello(s,raw)
                    time_sent=time.time()
                except Exception:pass
            try:buf+=s.read(4096)
            except Exception:
                f.write(f'{datetime.datetime.now().isoformat(timespec="milliseconds")} # serial disconnected\n');s=None;continue
            while b'\n' in buf:
                line,buf=buf.split(b'\n',1);text=line.decode(errors='replace').rstrip()
                f.write(f'{datetime.datetime.now().isoformat(timespec="milliseconds")} {text}\n');f.flush()
                try:print(text,flush=True)
                except OSError:pass  # console closed; keep logging to the file
                if '"type":"boot"' in text:time_sent=0.0
        f.write(f'# recording ended {datetime.datetime.now().isoformat(timespec="seconds")}\n')

def main():
    port,secs,out=sys.argv[1],float(sys.argv[2]),sys.argv[3]
    if '--reset' in sys.argv:esptool_reset(port)
    record(port,secs,out,raw='--raw' in sys.argv)

if __name__=='__main__':main()

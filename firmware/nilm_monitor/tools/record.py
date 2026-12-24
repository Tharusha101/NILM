"""Record the NILM monitor's serial output with PC timestamps.

Usage:
  python tools/record.py COM12 <seconds> logs/<name>.log [--reset] [--raw]

--raw     send "raw on" so every event also logs its raw waveform (for diagnosis/retraining)
--reset   restart the board first (via esptool, as used for uploads). Keep all
          appliances OFF during the first seconds so the zero calibration is clean.
The PC clock is sent to the board ("time <unix>") so records carry real "ts" times.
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

def main():
    port,secs,out=sys.argv[1],float(sys.argv[2]),sys.argv[3]
    if '--reset' in sys.argv:esptool_reset(port)
    end=time.time()+secs;s=None;buf=b'';time_sent=0.0
    with open(out,'a',encoding='utf-8') as f:
        f.write(f'# recording started {datetime.datetime.now().isoformat(timespec="seconds")} port={port}\n');f.flush()
        while time.time()<end:
            if s is None:
                try:s=open_port(port)
                except Exception:time.sleep(0.05);continue
                buf=b'';time_sent=0.0  # drop a half line; a replugged board has lost its clock and raw mode
            # (Re)send the clock (and raw mode) after connecting, after a boot record, and every 10 minutes.
            if time.time()-time_sent>600:
                try:
                    s.write(f'time {time.time():.3f}\n'.encode())
                    if '--raw' in sys.argv:s.write(b'raw on\n')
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

if __name__=='__main__':main()

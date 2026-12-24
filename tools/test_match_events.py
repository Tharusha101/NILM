"""Tests for plug_logger.py and match_events.py (python -m unittest tools.test_match_events)."""
import csv,json,sys,tempfile,unittest
from pathlib import Path

HERE=Path(__file__).resolve().parent;ROOT=HERE.parent;FIX=HERE/'fixtures'
sys.path.insert(0,str(HERE));sys.path.insert(0,str(ROOT/'ml/model_v4/sources'))
import plug_logger,match_events as me

T0=1790233900.0
CLASSES={'kettle':'Kettle','heater':'Heater','toaster':'Toaster'}
def rows_for(plug,app,a,b,w,t_end=100,lat=0.3):
    return [(T0+s+lat,plug,app,(w if a<=s<b else 0.8)) for s in range(t_end+1)]
def board_events(tmp,evs,raw=True):
    """evs: (event,dir,dt,label) -> log path with one boot."""
    p=Path(tmp)/'t.log';L=[{"type":"boot"}]
    for n,d,dt,l in evs:
        L.append({"type":"event","event":n,"dir":d,"ts":T0+dt,"label":l,"capture":{"ok":True}})
        if raw and d=='on':L.append({"type":"raw","event":n,"codes":"800"*4800})
    p.write_text(''.join('2026-09-24T12:00:00.000 '+json.dumps(j)+'\n' for j in L),encoding='utf-8');return p

class PlugLogger(unittest.TestCase):
    def test_tasmota_parse(self):
        self.assertEqual(plug_logger.parse_tasmota_status8((FIX/'tasmota_status8.json').read_text()),1843.0)
    def test_tasmota_no_energy(self):
        with self.assertRaises(ValueError):plug_logger.parse_tasmota_status8((FIX/'tasmota_no_energy.json').read_text())
        with self.assertRaises(ValueError):plug_logger.parse_tasmota_status8('<html>')
    def test_plug_arg(self):
        self.assertEqual(plug_logger.parse_plug_arg('k=192.168.1.5:kettle'),('k','192.168.1.5','kettle'))
        self.assertEqual(plug_logger.parse_plug_arg('k=1.2.3.4')[2],'k')
        with self.assertRaises(Exception):plug_logger.parse_plug_arg('nope')
    def test_generic_csv_mapping(self):
        m=plug_logger.parse_mapping('time=Time,power=Power (W),time_format=iso')
        rows,skipped=plug_logger.read_plug_csv(FIX/'tapo_export.csv',m,appliance='kettle',tz_offset_h=0)
        self.assertEqual(skipped,1);self.assertEqual(len(rows),4)
        self.assertEqual(rows[2][3],1850.5);self.assertEqual(rows[0][2],'kettle')
        # same instant at UTC+5.5 is 5.5 h earlier
        r2,_=plug_logger.read_plug_csv(FIX/'tapo_export.csv',m,appliance='kettle',tz_offset_h=5.5)
        self.assertAlmostEqual(rows[0][0]-r2[0][0],5.5*3600)
    def test_native_csv(self):
        rows,s=plug_logger.read_plug_csv(FIX/'plug_session.csv');self.assertEqual(s,0)
        self.assertEqual({r[2] for r in rows},{'kettle','heater','toaster'})
    def test_run_survives_timeouts_and_writes_rows(self):
        calls=[]
        def fetch(ip,timeout):
            calls.append(ip)
            if ip=='bad':raise TimeoutError('timed out')
            return 100.0
        clock=[1000.0];logs=[]
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'o.csv'
            n=plug_logger.run([('a','good','kettle'),('b','bad','heater')],out,1.0,0.1,duration=3,fetch=fetch,log=logs.append,
                              now=lambda:clock[0],sleep=lambda s:clock.__setitem__(0,clock[0]+s))
            with open(out) as f:rows=list(csv.DictReader(f))
        self.assertEqual(n,3);self.assertEqual(len(rows),3);self.assertEqual(rows[0]['plug'],'a')
        self.assertEqual(list(rows[0]),plug_logger.FIELDS);self.assertEqual(len(logs),3)

class Hysteresis(unittest.TestCase):
    def tr(self,vals,on=5,off=3,dw=2):
        return me.plug_transitions([(i,v) for i,v in enumerate(vals)],on,off,dw)
    def test_basic(self):
        t,iv=self.tr([0,0,100,100,100,100,0,0,0,0])
        self.assertEqual(t,[(2,'on'),(6,'off')]);self.assertEqual(iv,[(2,6)])
    def test_short_spike_ignored(self):
        self.assertEqual(self.tr([0,0,100,0,0,0])[0],[])
    def test_standby_ignored(self):
        self.assertEqual(self.tr([2,2.5,2,2.8,2,2])[0],[])
    def test_hysteresis_band_does_not_chatter(self):
        # sags to 4 W (between off=3 and on=5) must not toggle
        t,_=self.tr([0,0,100,100,100,4,4,4,100,100,0,0,0])
        self.assertEqual(t,[(2,'on'),(10,'off')])
    def test_per_appliance_thresholds(self):
        vals=[0,0,60,60,60,60,0,0,0,0]
        self.assertEqual(self.tr(vals,on=100,off=80)[0],[])
        self.assertEqual(len(self.tr(vals,on=50,off=20)[0]),2)
    def test_starts_on(self):
        t,iv=self.tr([100,100,100,0,0,0])
        self.assertEqual(t,[(3,'off')]);self.assertEqual(iv,[(None,3)])
    def test_dwell_longer_than_event(self):
        self.assertEqual(self.tr([0,0,100,100,0,0,0],dw=3)[0],[])

class Matching(unittest.TestCase):
    def test_one_to_one_greedy_closest(self):
        b=[dict(ts=10.0,dir='on'),dict(ts=11.0,dir='on')];p=[dict(t=10.9,dir='on')]
        self.assertEqual(me.match(b,p,2.0),[(1,0)])      # the closer board event wins, other is unmatched
    def test_tolerance_and_direction(self):
        self.assertEqual(me.match([dict(ts=10.0,dir='on')],[dict(t=12.5,dir='on')],2.0),[])
        self.assertEqual(me.match([dict(ts=10.0,dir='on')],[dict(t=12.0,dir='on')],2.0),[(0,0)])
        self.assertEqual(me.match([dict(ts=10.0,dir='on')],[dict(t=10.0,dir='off')],2.0),[])

class Fixture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows,_=plug_logger.read_plug_csv(FIX/'plug_session.csv')
        cls.rows=rows;cls.log=FIX/'board_session.log'
    def run_an(self,**kw):
        return me.analyse([self.log],self.rows,class_labels=CLASSES,**kw)
    def test_counts_all_plugged(self):
        rep,props=self.run_an(all_plugged=True)
        o=rep['overall'];self.assertEqual((o['tp'],o['fp'],o['fn']),(4,1,2))
        self.assertAlmostEqual(o['precision'],0.8);self.assertAlmostEqual(o['recall'],4/6)
        self.assertLess(o['p95_abs_err_s'],0.5)
        self.assertEqual(rep['by_direction']['on']['tp'],2);self.assertEqual(rep['by_direction']['off']['tp'],2)
        self.assertEqual(rep['by_appliance']['toaster']['fn'],2);self.assertEqual(rep['by_appliance']['kettle']['recall'],1.0)
        # heater switch-on and kettle switch-off happen while the other is running
        self.assertEqual(rep['by_other_loads']['some']['tp'],2);self.assertEqual(rep['by_other_loads']['none']['tp'],2)
    def test_not_all_plugged_is_unexplained(self):
        rep,_=self.run_an(all_plugged=False)
        o=rep['overall'];self.assertIsNone(o['fp']);self.assertEqual(o['unexplained'],1)
        self.assertIsNone(o['precision']);self.assertIsNone(o['f1']);self.assertEqual(rep['false_positives'],[])
        self.assertEqual(len(rep['unexplained_events']),1)
    def test_tolerance_excludes(self):
        rep,_=self.run_an(all_plugged=True,tol=0.15)
        self.assertEqual(rep['overall']['tp'],3)   # heater switch-on is 0.3 s off, outside 0.15
        self.assertEqual(rep['overall']['fp'],2)
    def test_proposals_format_and_check_data_rules(self):
        import check_data,local
        rep,props=self.run_an(all_plugged=True)
        self.assertEqual([(p['event'],p['appliance'],p['label']) for p in props],[(1,'kettle','Kettle'),(2,'heater','Heater')])
        self.assertEqual(props[1]['other_loads_on'],'kettle');self.assertEqual(props[0]['other_loads_on'],'')
        ids={'kettle','heater','toaster'}
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'p.csv';me.write_labels(out,props)
            raw=out.read_bytes();self.assertNotIn(b'\r',raw)
            rd=list(csv.DictReader(open(out,newline='')))
            self.assertEqual(list(rd[0]),me.LABEL_COLS)
            found=local.events_with_raw(self.log,int(rd[0]['boot']))
            for r in rd:   # same conditions tools/check_data.py applies to a labels.csv row
                self.assertIn(r['label_source'],check_data.SOURCES);self.assertIn(r['appliance'],ids)
                self.assertTrue(r['label']);self.assertTrue(set(filter(None,r['other_loads_on'].split(';')))<=ids)
                j,_=found[int(r['event'])] if int(r['event']) in found else (None,None)
                self.assertIsNotNone(j,'ON event with complete raw dump in boot');self.assertTrue(j['capture']['ok'])
    def test_boot_numbering_matches_labels(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'two.log'
            L=[{"type":"event","event":1,"dir":"on","ts":T0+1,"capture":{"ok":True}},{"type":"boot"},
               {"type":"event","event":1,"dir":"on","ts":T0+2,"capture":{"ok":True}},{"type":"boot"},
               {"type":"event","event":1,"dir":"on","ts":T0+3,"kind":"level_change"}]
            p.write_text(''.join(json.dumps(j)+'\n' for j in L))
            ev,_=me.read_board_log(p)
        self.assertEqual([e['boot'] for e in ev],[0,1,2])
    def test_existing_labels_not_reproposed(self):
        _,props=me.analyse([self.log],self.rows,class_labels=CLASSES,existing_keys={('board_session.log','1','1')})
        self.assertEqual([p['event'] for p in props],[2])
    def test_missing_raw_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            lg=board_events(d,[(1,'on',10.4,'Kettle')],raw=False)
            rep,props=me.analyse([lg],[r for r in self.rows if r[2]=='kettle'],class_labels=CLASSES)
            self.assertEqual(props,[]);self.assertEqual(rep['proposals_skipped'],{'no_complete_raw_or_bad_capture':1})
            self.assertEqual(rep['overall']['tp'],1)

class Synthetic(unittest.TestCase):
    def test_overlapping_loads_same_second(self):
        # two plugs switch on within 0.4 s; board saw both: each gets its own plug (one-to-one)
        rows=rows_for('k','kettle',10,30,1850)+rows_for('h','heater',10,30,1200)
        with tempfile.TemporaryDirectory() as d:
            lg=board_events(d,[(1,'on',10.5,'Heater'),(2,'on',10.9,'Kettle'),(3,'off',30.3,'x'),(4,'off',30.4,'x')])
            rep,props=me.analyse([lg],rows,class_labels=CLASSES,all_plugged=True)
        o=rep['overall'];self.assertEqual((o['tp'],o['fp'],o['fn']),(4,0,0))
        by={p['event']:p['appliance'] for p in props};self.assertEqual(by,{1:'heater',2:'kettle'})  # label breaks the tie
    def test_missed_and_extra(self):
        rows=rows_for('k','kettle',10,30,1850)
        with tempfile.TemporaryDirectory() as d:
            lg=board_events(d,[(1,'on',10.2,'Kettle'),(2,'on',50.0,'Kettle'),(3,'off',50.5,'x')])
            rep,_=me.analyse([lg],rows,class_labels=CLASSES,all_plugged=True)
        o=rep['overall'];self.assertEqual((o['tp'],o['fp'],o['fn']),(1,2,1))
        self.assertEqual(rep['missed'][0]['dir'],'off')
    def test_events_outside_plug_coverage_ignored(self):
        rows=rows_for('k','kettle',10,30,1850,t_end=40)
        with tempfile.TemporaryDirectory() as d:
            lg=board_events(d,[(1,'on',10.2,'Kettle'),(2,'on',500.0,'Kettle')])
            rep,_=me.analyse([lg],rows,class_labels=CLASSES,all_plugged=True)
        self.assertEqual(rep['counts']['out_of_plug_coverage'],1);self.assertEqual(rep['overall']['fp'],0)
    def test_plug_offset(self):
        rows=[(t+5,a,b,c) for t,a,b,c in rows_for('k','kettle',10,30,1850)]
        with tempfile.TemporaryDirectory() as d:
            lg=board_events(d,[(1,'on',10.2,'Kettle'),(2,'off',30.2,'Kettle')])
            self.assertEqual(me.analyse([lg],rows,class_labels=CLASSES)[0]['overall']['tp'],0)
            self.assertEqual(me.analyse([lg],rows,class_labels=CLASSES,offset_s=-5)[0]['overall']['tp'],2)

class Cli(unittest.TestCase):
    def test_cli_new_file_and_append(self):
        with tempfile.TemporaryDirectory() as d:
            d=Path(d);out=d/'new.csv';rep=d/'r.json'
            args=['--board',str(FIX/'board_session.log'),'--plug-csv',str(FIX/'plug_session.csv'),'--all-loads-plugged',
                  '--labels-out',str(out),'--report-out',str(rep)]
            self.assertEqual(me.main(args),0)
            self.assertEqual(json.loads(rep.read_text())['overall']['tp'],4)
            self.assertEqual(len(list(csv.DictReader(open(out)))),2)
            with self.assertRaises(SystemExit):me.main(args[:-4]+['--labels-out',str(ROOT/'data/local/labels.csv')])
            tgt=d/'labels.csv';tgt.write_bytes(('\r\n'.join(','.join(me.LABEL_COLS) for _ in [0])+'\r\n').encode())
            self.assertEqual(me.main(args[:-4]+['--append-to',str(tgt)]),0)
            self.assertEqual(me.main(args[:-4]+['--append-to',str(tgt)]),0)    # second run: all duplicates
            b=tgt.read_bytes();self.assertEqual(len(list(csv.DictReader(open(tgt,newline='')))),2)
            self.assertEqual(b.count(b'\r\n'),b.count(b'\n'))

    def test_empty_plug_csv_clean_error(self):
        with tempfile.TemporaryDirectory() as d:
            e=Path(d)/'e.csv';e.write_text('timestamp_utc,unix_s,plug,appliance,power_w\n')
            with self.assertRaises(SystemExit):me.main(['--board',str(FIX/'board_session.log'),'--plug-csv',str(e),'--labels-out',str(Path(d)/'o.csv')])
            with self.assertRaises(SystemExit):me.main(['--board',str(FIX/'board_session.log'),'--plug-csv',str(Path(d)/'missing.csv')])
            g=Path(d)/'g.csv';g.write_text('a,b\n1,2\n')
            with self.assertRaises(SystemExit):me.main(['--board',str(FIX/'board_session.log'),'--plug-csv',str(g)])

    def test_labels_out_not_overwritten_without_force(self):
        with tempfile.TemporaryDirectory() as d:
            out=Path(d)/'new.csv'
            args=['--board',str(FIX/'board_session.log'),'--plug-csv',str(FIX/'plug_session.csv'),'--all-loads-plugged','--labels-out',str(out)]
            self.assertEqual(me.main(args),0);out.write_text('reviewed\n')
            with self.assertRaises(SystemExit):me.main(args)
            self.assertEqual(out.read_text(),'reviewed\n')
            self.assertEqual(me.main(args+['--force']),0)
            self.assertNotEqual(out.read_text(),'reviewed\n')

    def test_clock_mismatch_warns(self):
        with tempfile.TemporaryDirectory() as d:
            rows=[(T0+5.5*3600+s,'k','kettle',(1800 if 10<=s<30 else 0.8)) for s in range(60)]
            lg=board_events(d,[(1,'on',10.2,'Kettle'),(2,'off',30.2,'Kettle')])
            rep=me.analyse([lg],rows,class_labels=CLASSES)[0]
            self.assertEqual(rep['overall']['tp'],0);self.assertTrue(rep['warnings'])
            self.assertIn('--tz-offset-h',rep['warnings'][0])
            good=me.analyse([lg],rows_for('k','kettle',10,30,1800),class_labels=CLASSES)[0]
            self.assertEqual(good['warnings'],[])

if __name__=='__main__':unittest.main()

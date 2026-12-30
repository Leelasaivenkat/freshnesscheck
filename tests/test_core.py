import csv,json,tempfile,unittest
from pathlib import Path
from freshnesscheck.core import reconcile,load_config,instant,CheckError,FIELDS
from freshnesscheck.report import render_html
AS='2026-12-30T12:00:00Z'
class CoreTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.p=Path(self.t.name);self.cfg={'sources':{'a':{'label':'A','max_age_minutes':30},'b':{'label':'B','max_age_minutes':60},'c':{'label':'C','max_age_minutes':120}},'facts':[{'entity':'X','metric':'price','unit':'USD/month','tolerance':'0.05','min_sources':2}]}
    def tearDown(self):self.t.cleanup()
    def raw(self):return json.dumps(self.cfg).encode()
    def row(self,s='a',value='10',obs='2026-12-30T11:50:00Z',ret='2026-12-30T11:55:00Z',unit='USD/month',entity='X',metric='price'):return [s,entity,metric,value,unit,obs,ret]
    def write(self,rows,name='in.csv'):
        p=self.p/name
        with p.open('w',newline='',encoding='utf-8') as f:w=csv.writer(f);w.writerow(FIELDS);w.writerows(rows)
        return p
    def run_rows(self,rows,as_of=AS):return reconcile(self.raw(),[self.write(rows)],as_of)
    def fact(self,rows,as_of=AS):return self.run_rows(rows,as_of)['facts'][0]
    def test_two_agree(self):
        r=self.fact([self.row(),self.row('b','10.04')]);self.assertEqual(r['status'],'accepted');self.assertEqual(r['consensus_median'],'10.02');self.assertEqual(r['agreement_confidence'],'qualified')
    def test_three_fresh_strong(self):
        r=self.fact([self.row(),self.row('b','10.01'),self.row('c','10.02')]);self.assertEqual(r['agreement_confidence'],'strong');self.assertEqual(r['consensus_median'],'10.01')
    def test_exact_tolerance(self):self.assertEqual(self.fact([self.row(),self.row('b','10.05')])['status'],'accepted')
    def test_disagreement(self):
        r=self.fact([self.row(),self.row('b','10.06')]);self.assertEqual(r['status'],'disagreement');self.assertIsNone(r['consensus_median']);self.assertEqual(r['spread'],'0.06')
    def test_insufficient(self):self.assertEqual(self.fact([self.row()])['status'],'insufficient')
    def test_missing_all_outputs_expected_fact(self):self.assertEqual(self.fact([])['fresh_source_count'],0)
    def test_staleness_source_specific(self):
        r=self.fact([self.row('a',obs='2026-12-30T11:20:00Z'),self.row('b',obs='2026-12-30T11:20:00Z')]);self.assertEqual(r['fresh_source_count'],1);self.assertEqual(r['excluded_sources'][0]['reason'],'stale observation')
    def test_retrieval_does_not_refresh_old_data(self):
        r=self.fact([self.row('a',obs='2026-12-30T10:00:00Z',ret='2026-12-30T11:59:59Z'),self.row('b')]);self.assertEqual(r['status'],'insufficient')
    def test_exact_age_boundary(self):self.assertEqual(self.fact([self.row(obs='2026-12-30T11:30:00Z'),self.row('b')])['status'],'accepted')
    def test_just_past_age_boundary(self):self.assertEqual(self.fact([self.row(obs='2026-12-30T11:29:59Z'),self.row('b')])['status'],'insufficient')
    def test_timezone_normalization(self):
        r=self.fact([self.row(obs='2026-12-30T17:20:00+05:30',ret='2026-12-30T17:25:00+05:30'),self.row('b')],'2026-12-30T17:30:00+05:30');self.assertEqual(r['observations'][0]['observed_at'],'2026-12-30T11:50:00Z');self.assertEqual(r['status'],'accepted')
    def test_dst_offsets_are_explicit(self):self.assertNotEqual(instant('2026-11-01T01:30:00-04:00'),instant('2026-11-01T01:30:00-05:00'))
    def test_as_of_naive_rejected(self):
        with self.assertRaises(CheckError):self.run_rows([self.row()], '2026-12-30T12:00:00')
    def test_timestamp_naive_quarantined(self):
        r=self.run_rows([self.row(obs='2026-12-30T11:50:00'),self.row('b')]);self.assertEqual(r['audit'][0]['status'],'invalid');self.assertEqual(r['facts'][0]['status'],'insufficient')
    def test_invalid_timestamp(self):self.assertEqual(self.run_rows([self.row(obs='2026-02-30T11:00:00Z')])['audit'][0]['status'],'invalid')
    def test_future_observation(self):self.assertEqual(self.run_rows([self.row(obs='2026-12-30T12:01:00Z',ret='2026-12-30T12:01:01Z')])['audit'][0]['status'],'future')
    def test_future_retrieval(self):self.assertEqual(self.run_rows([self.row(ret='2026-12-30T12:01:00Z')])['audit'][0]['status'],'future')
    def test_retrieval_before_observation(self):self.assertEqual(self.run_rows([self.row(ret='2026-12-30T11:40:00Z')])['audit'][0]['status'],'invalid')
    def test_nonfinite_values(self):
        for v in ('NaN','Infinity','-Infinity','abc','1e99999999','0.0000000000001'):
            with self.subTest(v=v):self.assertEqual(self.run_rows([self.row(value=v)])['audit'][0]['status'],'invalid')
    def test_exact_duplicates_single_vote(self):
        r=self.run_rows([self.row(),self.row(),self.row('b')]);self.assertEqual(r['facts'][0]['fresh_source_count'],2);self.assertEqual(r['summary']['row_status_counts']['duplicate'],1)
    def test_duplicate_different_retrieval_single_vote(self):
        r=self.run_rows([self.row(),self.row(ret='2026-12-30T11:56:00Z'),self.row('b')]);self.assertEqual(r['facts'][0]['fresh_source_count'],2)
    def test_same_timestamp_conflicting_source(self):
        r=self.run_rows([self.row(value='10'),self.row(value='11'),self.row('b')]);self.assertEqual(r['facts'][0]['status'],'insufficient');self.assertEqual(r['summary']['row_status_counts']['source_conflict'],2)
    def test_no_fallback_to_older_source_conflict(self):
        r=self.run_rows([self.row(value='10'),self.row(value='11'),self.row(obs='2026-12-30T11:45:00Z'),self.row('b')]);self.assertEqual(r['facts'][0]['fresh_source_count'],1);self.assertEqual(r['summary']['row_status_counts']['superseded'],1)
    def test_latest_wins(self):
        r=self.run_rows([self.row(value='100',obs='2026-12-30T11:40:00Z'),self.row(),self.row('b')]);self.assertEqual(r['facts'][0]['status'],'accepted');self.assertEqual(r['summary']['row_status_counts']['superseded'],1)
    def test_invalid_new_record_taints_source(self):
        r=self.run_rows([self.row(),self.row(value='oops',obs='2026-12-30T11:51:00Z'),self.row('b')]);self.assertEqual(r['facts'][0]['fresh_source_count'],1);self.assertEqual(r['summary']['row_status_counts']['source_quarantined'],1)
    def test_unit_mismatch(self):
        r=self.run_rows([self.row(unit='EUR/month'),self.row('b')]);self.assertEqual(r['audit'][0]['status'],'incomparable');self.assertEqual(r['facts'][0]['status'],'insufficient')
    def test_unknown_source_and_fact(self):
        r=self.run_rows([self.row('z'),self.row(entity='Y'),self.row(),self.row('b')]);self.assertEqual(r['facts'][0]['status'],'accepted');self.assertEqual(r['overall'],'held');self.assertEqual(r['summary']['row_status_counts']['invalid'],2)
    def test_duplicate_file_rejected(self):
        a=self.write([self.row()],'a.csv');b=self.write([self.row()],'b.csv');
        with self.assertRaises(CheckError):reconcile(self.raw(),[a,b],AS)
    def test_bad_header(self):
        p=self.p/'bad.csv';p.write_text('source_id,value\na,1\n');
        with self.assertRaises(CheckError):reconcile(self.raw(),[p],AS)
    def test_bad_column_count(self):
        p=self.write([['a']]);
        with self.assertRaises(CheckError):reconcile(self.raw(),[p],AS)
    def test_duplicate_config_key(self):
        with self.assertRaises(CheckError):load_config(b'{"sources":{},"sources":{},"facts":[]}')
    def test_invalid_config_min_sources(self):
        self.cfg['facts'][0]['min_sources']=4
        with self.assertRaises(CheckError):load_config(self.raw())
    def test_invalid_config_threshold(self):
        self.cfg['sources']['a']['max_age_minutes']=0
        with self.assertRaises(CheckError):load_config(self.raw())
    def test_negative_tolerance(self):
        self.cfg['facts'][0]['tolerance']='-1'
        with self.assertRaises(CheckError):load_config(self.raw())
    def test_audit_provenance(self):
        r=self.run_rows([self.row(),self.row('b')]);self.assertEqual(len(r['audit']),2);self.assertEqual(r['audit'][0]['file_sha256'],r['inputs'][0]['sha256']);self.assertEqual(len(r['audit'][0]['record_id']),64);self.assertEqual(r['facts'][0]['observations'][0]['record_id'],r['audit'][0]['record_id']);self.assertEqual(r['audit'][0]['raw']['value'],'10')
    def test_determinism(self):
        path=self.write([self.row(),self.row('b')]);self.assertEqual(reconcile(self.raw(),[path],AS),reconcile(self.raw(),[path],AS))
    def test_large_precise_decimals(self):
        self.cfg['facts'][0]['tolerance']='0.000000000001';r=self.fact([self.row(value='999999999999999999.000000000001'),self.row('b','999999999999999999.000000000002')]);self.assertEqual(r['spread'],'0.000000000001');self.assertEqual(r['consensus_median'],'999999999999999999.0000000000015')
    def test_unrepresentable_utc_timestamp(self):
        r=self.run_rows([self.row(obs='0001-01-01T00:00:00+23:59')]);self.assertEqual(r['audit'][0]['status'],'invalid')
    def test_nonstring_tolerance_rejected(self):
        self.cfg['facts'][0]['tolerance']=1
        with self.assertRaises(CheckError):load_config(self.raw())
    def test_invalid_utf8_input(self):
        p=self.p/'bad.csv';p.write_bytes(b'\xff\xfe')
        with self.assertRaises(CheckError):reconcile(self.raw(),[p],AS)
    def test_malformed_quote_input(self):
        p=self.p/'bad.csv';p.write_text(','.join(FIELDS)+'\n"a,X,price,10,USD/month,2026-12-30T11:50:00Z,2026-12-30T11:55:00Z\n')
        with self.assertRaises(CheckError):reconcile(self.raw(),[p],AS)
    def test_html_escape(self):
        self.cfg['sources']['a']['label']='<script>alert(1)</script>';r=self.run_rows([self.row(),self.row('b')]);h=render_html(r);self.assertNotIn('<script>',h);self.assertIn('&lt;script&gt;',h)
if __name__=='__main__':unittest.main()

import json,subprocess,sys,tempfile,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class CLITests(unittest.TestCase):
 def setUp(self):self.t=tempfile.TemporaryDirectory();self.p=Path(self.t.name)
 def tearDown(self):self.t.cleanup()
 def run_demo(self,*extra,out=None):
  cmd=[sys.executable,'-m','freshnesscheck','--config','examples/config.json','--input','examples/storefront.csv','--input','examples/catalogue.csv','--input','examples/partner.csv','--as-of','2026-12-30T12:00:00Z','--output',str(out or self.p/'report.json'),'--html',str(self.p/'report.html'),*extra];return subprocess.run(cmd,cwd=ROOT,text=True,capture_output=True)
 def test_example_e2e(self):
  p=self.run_demo();self.assertEqual(p.returncode,2,p.stderr);r=json.loads((self.p/'report.json').read_text());self.assertEqual((r['summary']['accepted'],r['summary']['disagreement'],r['summary']['insufficient'],r['summary']['input_rows']),(2,1,3,15));self.assertIn('WITHHELD',(self.p/'report.html').read_text());self.assertIn('PLAN-A',p.stdout)
 def test_no_overwrite_default(self):
  self.assertEqual(self.run_demo().returncode,2);old=(self.p/'report.json').read_bytes();p=self.run_demo();self.assertEqual(p.returncode,1);self.assertEqual(old,(self.p/'report.json').read_bytes())
 def test_explicit_replace(self):
  self.assertEqual(self.run_demo().returncode,2);self.assertEqual(self.run_demo('--replace').returncode,2)
 def test_refuse_input_overwrite(self):
  p=self.run_demo('--replace',out=ROOT/'examples/config.json');self.assertEqual(p.returncode,1);self.assertIn('cannot overwrite inputs',p.stderr)
 def test_invalid_config(self):
  p=subprocess.run([sys.executable,'-m','freshnesscheck','--config','missing.json','--input','examples/storefront.csv','--as-of','2026-12-30T12:00:00Z','--output',str(self.p/'x.json')],cwd=ROOT,capture_output=True,text=True);self.assertEqual(p.returncode,1);self.assertFalse((self.p/'x.json').exists())
if __name__=='__main__':unittest.main()

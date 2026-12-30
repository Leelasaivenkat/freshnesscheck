"""Inspect the actual JSON report without extra packages."""
import argparse,json
from pathlib import Path
p=argparse.ArgumentParser();p.add_argument('report');p.add_argument('mode',choices=['policy','decisions','audit']);a=p.parse_args();r=json.loads(Path(a.report).read_text())
if a.mode=='policy':
 for k,v in r['sources'].items():print(k,'max observation age:',v['max_age_minutes'],'minutes')
 print('As-of:',r['as_of']);print('Provenance:',len(r['inputs']),'hashed source files')
elif a.mode=='decisions':
 for f in r['facts'][:4]:
  print(f['entity'],f['status'],'median=',f['consensus_median'],'spread=',f['spread'])
  for v in f['observations']:print('  ',v['source_id'],v['value'],f"age={v['age_seconds']:.0f}s / limit={v['max_age_seconds']}s")
  for x in f['excluded_sources']:print('  withheld:',x['source_id'],x['reason'])
else:
 for status,count in r['summary']['row_status_counts'].items():print(status,count)
 a=next(x for x in r['audit'] if x['status']=='stale');print('Example:',a['source_file']+':'+str(a['line']),a['status']);print('Observed:',a['normalized']['observed_at'],'retrieved:',a['normalized']['retrieved_at']);print('Source SHA256:',a['file_sha256']);print('Record ID:',a['record_id'])

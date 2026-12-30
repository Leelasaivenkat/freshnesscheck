from __future__ import annotations
import argparse,json,os,tempfile,sys
from pathlib import Path
from .core import reconcile,CheckError
from .report import render_html

def atomic(path,data,replace=False):
    p=Path(path)
    if p.exists() and not replace:raise CheckError(f'output exists: {p}; choose a new name or --replace')
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=p.parent,delete=False) as f:
        temp=Path(f.name);f.write(data)
    try:
        if replace:os.replace(temp,p)
        else:os.link(temp,p);temp.unlink()
    except OSError as e:
        temp.unlink(missing_ok=True);raise CheckError(f'could not write {p}: {e.strerror}') from e

def main(argv=None):
    ap=argparse.ArgumentParser(prog='freshnesscheck',description='Offline auditable data freshness and agreement reconciliation')
    ap.add_argument('--config',required=True);ap.add_argument('--input',action='append',required=True);ap.add_argument('--as-of',required=True,help='Explicit ISO-8601 timestamp with timezone');ap.add_argument('--output',required=True);ap.add_argument('--html');ap.add_argument('--replace',action='store_true')
    a=ap.parse_args(argv)
    try:
        outputs=[Path(x).resolve() for x in [a.output,a.html] if x]; inputs={Path(x).resolve() for x in [a.config,*a.input]}
        if len(set(outputs))!=len(outputs) or any(x in inputs for x in outputs):raise CheckError('output paths must be distinct and cannot overwrite inputs')
        if not a.replace and any(x.exists() for x in outputs):raise CheckError('output exists; choose new name or --replace')
        report=reconcile(Path(a.config).read_bytes(),a.input,a.as_of)
        atomic(a.output,json.dumps(report,indent=2,ensure_ascii=False)+'\n',a.replace)
        if a.html:atomic(a.html,render_html(report),a.replace)
    except (CheckError,OSError) as e:print('ERROR:',e,file=sys.stderr);return 1
    print(f'FreshnessCheck | as of {report["as_of"]} | {report["overall"].upper()}')
    for x in report['facts']:
        print(f'{x["entity"]:12} {x["metric"]:15} {x["status"].upper():14} fresh={x["fresh_source_count"]}  median={x["consensus_median"] or "—"} {x["unit"]}')
    print(f'Accepted {report["summary"]["accepted"]} | Disagreement {report["summary"]["disagreement"]} | Insufficient {report["summary"]["insufficient"]} | Audit rows {report["summary"]["input_rows"]}')
    print('Report:',a.output, '| HTML:',a.html or 'not requested')
    return 2 if report['overall']=='held' else 0
if __name__=='__main__':raise SystemExit(main())

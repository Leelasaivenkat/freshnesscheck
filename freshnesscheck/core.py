"""Deterministic reconciliation. No network, clock, or external dependencies."""
from __future__ import annotations
import csv, hashlib, io, json, re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, localcontext
from pathlib import Path
from statistics import median

FIELDS = ('source_id','entity','metric','value','unit','observed_at','retrieved_at')
class CheckError(ValueError): pass

def instant(value):
    if not isinstance(value,str) or 'T' not in value: raise CheckError('timestamp needs ISO-8601 date, time and offset')
    try: d=datetime.fromisoformat(value.replace('Z','+00:00'))
    except ValueError as e: raise CheckError('invalid timestamp') from e
    if d.tzinfo is None or d.utcoffset() is None: raise CheckError('timestamp needs timezone offset')
    try:return d.astimezone(timezone.utc)
    except (OverflowError,ValueError) as e:raise CheckError('timestamp outside UTC representable range') from e

def iso(d): return d.isoformat().replace('+00:00','Z')
def decimal_value(v):
    try: n=Decimal(v)
    except (InvalidOperation,TypeError,ValueError) as e: raise CheckError('invalid decimal') from e
    if not n.is_finite() or n.copy_abs()>Decimal('1e18') or n.as_tuple().exponent < -12: raise CheckError('decimal must be finite, bounded and at most 12 decimal places')
    return n

def number(n): return format(n,'f')
def unique_pairs(items):
    obj={}
    for k,v in items:
        if k in obj: raise CheckError(f'duplicate JSON key: {k}')
        obj[k]=v
    return obj

def load_config(raw):
    try: cfg=json.loads(raw,object_pairs_hook=unique_pairs)
    except (json.JSONDecodeError,UnicodeDecodeError) as e: raise CheckError('invalid configuration JSON') from e
    if not isinstance(cfg,dict) or set(cfg)!={'sources','facts'}: raise CheckError('config must contain exactly sources and facts')
    if not isinstance(cfg['sources'],dict) or not cfg['sources']: raise CheckError('sources must be a non-empty object')
    sources={}
    for k,v in cfg['sources'].items():
        if not re.fullmatch(r'[A-Za-z0-9_-]+',k) or not isinstance(v,dict) or set(v)!={'max_age_minutes','label'} or type(v['max_age_minutes']) is not int or not 1<=v['max_age_minutes']<=525600 or not isinstance(v['label'],str) or not v['label'].strip(): raise CheckError(f'invalid source config: {k}')
        sources[k]=dict(v)
    facts={}
    if not isinstance(cfg['facts'],list) or not cfg['facts']: raise CheckError('facts must be a non-empty list')
    for f in cfg['facts']:
        if not isinstance(f,dict) or set(f)!={'entity','metric','unit','tolerance','min_sources'}: raise CheckError('invalid fact definition')
        if not all(isinstance(f[k],str) and f[k].strip() for k in ('entity','metric','unit')): raise CheckError('fact identifiers and unit must be nonempty strings')
        key=(f['entity'],f['metric']); tol=decimal_value(f['tolerance'])
        if not isinstance(f['tolerance'],str) or key in facts or tol<0 or type(f['min_sources']) is not int or not 2<=f['min_sources']<=len(sources): raise CheckError(f'invalid or duplicate fact: {key}')
        facts[key]={**f,'tolerance':tol}
    return sources,facts

def read_rows(path):
    try: raw=Path(path).read_bytes(); text=raw.decode('utf-8-sig')
    except (OSError,UnicodeError) as e: raise CheckError(f'cannot read UTF-8 input: {path}') from e
    digest=hashlib.sha256(raw).hexdigest(); reader=csv.reader(io.StringIO(text,newline=''),strict=True)
    try:
        header=next(reader,None)
        if tuple(header or ())!=FIELDS: raise CheckError(f'exact CSV header required in {path}: {",".join(FIELDS)}')
        rows=[]
        for vals in reader:
            n=reader.line_num
            if len(vals)!=len(FIELDS): raise CheckError(f'wrong column count in {path}, line {n}')
            rows.append({'source_file':Path(path).name,'file_sha256':digest,'line':n,'record_id':hashlib.sha256(f'{digest}:{n}'.encode()).hexdigest(),'raw':dict(zip(FIELDS,vals))})
    except csv.Error as e: raise CheckError(f'invalid CSV in {path}, line {reader.line_num}') from e
    return {'file':Path(path).name,'sha256':digest,'records':len(rows)},rows

def reconcile(config_raw, paths, as_of):
    """Return a stable report. A source's latest observation is never silently replaced with older data."""
    sources,facts=load_config(config_raw); now=instant(as_of); audit=[]; input_files=[]; valid={}; taints=set(); seen_files=set()
    for path in paths:
        meta,rows=read_rows(path)
        if meta['sha256'] in seen_files: raise CheckError('same input bytes supplied more than once')
        seen_files.add(meta['sha256']); input_files.append(meta)
        for r in rows:
            a=r['raw']; key=(a['entity'],a['metric']); s=a['source_id']; sk=(*key,s); audit.append(r)
            r['status']='invalid';r['reason']='';r['normalized']=None
            def invalid(reason,status='invalid'):
                r['status']=status;r['reason']=reason
                if key in facts and s in sources: taints.add(sk)
            if s not in sources: invalid('unconfigured source');continue
            if key not in facts: invalid('unconfigured fact');continue
            f=facts[key]
            if a['unit']!=f['unit']: invalid('unit mismatch; no implicit conversion','incomparable');continue
            try: value=decimal_value(a['value']);obs=instant(a['observed_at']);ret=instant(a['retrieved_at'])
            except CheckError as e: invalid(str(e));continue
            age=(now-obs).total_seconds();r['normalized']={'value':number(value),'unit':f['unit'],'observed_at':iso(obs),'retrieved_at':iso(ret),'age_seconds':age,'max_age_seconds':sources[s]['max_age_minutes']*60}
            if ret<obs: invalid('retrieved_at precedes observation');continue
            if obs>now or ret>now: invalid('timestamp after as_of','future');continue
            r['status']='eligible';valid.setdefault(sk,[]).append((obs,ret,value,r))
    results=[]
    for key,f in facts.items():
        votes=[]; exclusions=[]
        for s,c in sources.items():
            sk=(*key,s);rows=valid.get(sk,[])
            if sk in taints:
                for _,_,_,r in rows:r.update(status='source_quarantined',reason='another record from this source/fact failed validation')
                exclusions.append({'source_id':s,'reason':'invalid or incomparable input for source/fact'});continue
            if not rows: exclusions.append({'source_id':s,'reason':'no observation'});continue
            newest=max(o for o,_,_,_ in rows); latest=[x for x in rows if x[0]==newest]
            for o,_,_,r in rows:
                if o<newest:r.update(status='superseded',reason='newer observation exists for same source and fact')
            if len({x[2] for x in latest})>1:
                for _,_,_,r in latest:r.update(status='source_conflict',reason='same source and latest timestamp disagree')
                exclusions.append({'source_id':s,'reason':'conflicting latest observations'});continue
            # Latest receipt, then deterministic record ID; duplicates do not create extra votes.
            latest.sort(key=lambda x:(x[1],x[3]['record_id']),reverse=True);o,ret,value,r=latest[0]
            for _,_,_,other in latest[1:]:other.update(status='duplicate',reason='same-source same-observation value; counted once')
            age=(now-o).total_seconds();limit=c['max_age_minutes']*60
            if age>limit:r.update(status='stale',reason='observation older than source threshold');exclusions.append({'source_id':s,'reason':'stale observation','age_seconds':age,'max_age_seconds':limit});continue
            votes.append((s,value,r));r.update(status='candidate',reason='fresh comparable latest observation')
        vals=[x[1] for x in votes]
        with localcontext() as ctx:
            ctx.prec=50;spread=max(vals)-min(vals) if vals else None;derived=median(vals) if vals else None
        selected=None; confidence='held';reason='';status='insufficient'
        if spread is not None and spread>f['tolerance']:
            status='disagreement';reason='fresh comparable source spread exceeds configured tolerance'
        elif len(votes)<f['min_sources']:
            reason='not enough distinct fresh comparable source IDs'
        else:
            status='accepted';selected=number(derived);reason='fresh comparable observations agree within tolerance';confidence='strong' if len(votes)>=3 and all(v[2]['normalized']['age_seconds']<=v[2]['normalized']['max_age_seconds']/2 for v in votes) else 'qualified'
        for _,_,r in votes:r.update(status='used' if status=='accepted' else 'held_'+status,reason=reason)
        results.append({'entity':key[0],'metric':key[1],'unit':f['unit'],'status':status,'reason':reason,'consensus_median':selected,'agreement_confidence':confidence,'min_sources':f['min_sources'],'fresh_source_count':len(votes),'tolerance':number(f['tolerance']),'spread':number(spread) if spread is not None else None,'observations':[{'source_id':s,'label':sources[s]['label'],'value':number(v),'record_id':r['record_id'],'observed_at':r['normalized']['observed_at'],'retrieved_at':r['normalized']['retrieved_at'],'age_seconds':r['normalized']['age_seconds'],'max_age_seconds':r['normalized']['max_age_seconds']} for s,v,r in votes],'excluded_sources':exclusions})
    count={}
    for r in audit:count[r['status']]=count.get(r['status'],0)+1
    summary={s:sum(r['status']==s for r in results) for s in ('accepted','disagreement','insufficient')};summary.update({'input_rows':len(audit),'row_status_counts':dict(sorted(count.items()))})
    held=any(r['status']!='accepted' for r in results) or any(r['status'] in {'invalid','incomparable','future','source_conflict','source_quarantined'} for r in audit)
    return {'schema_version':'1.0','as_of':iso(now),'config_sha256':hashlib.sha256(config_raw).hexdigest(),'inputs':input_files,'sources':sources,'overall':'held' if held else 'accepted','summary':summary,'facts':results,'audit':audit,'note':'Agreement confidence is a deterministic heuristic, not statistical certainty or proof of source independence. Median is a derived value, not a price quote.'}

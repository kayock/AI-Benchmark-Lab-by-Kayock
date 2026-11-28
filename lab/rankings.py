from .core import *
from .upgrade import hardware_key
from .adapters import CONTROLS
import statistics, collections, csv, io, math

def leaderboard_data(jobs,runs):
    byid={r['id']:r for r in runs if 'id' in r}; output=[]
    for job in jobs:
        if job.get('status')!='completed': continue
        groups=collections.defaultdict(list)
        for i,t in enumerate(job['tasks']): groups[(t['endpoint'],t['model'],fingerprint(t['settings']))].append((i,t))
        for (ep,model,config),tasks in groups.items():
            rs=[byid.get(job['id']+':'+str(i)) for i,t in tasks]
            if not all(r and r.get('verification')=='verified' and r.get('status')=='success' for r in rs): continue
            hw={hardware_key(r['hardware']) for r in rs}; runtime={fingerprint(r['runtime']['applied']) for r in rs}
            if len(hw)!=1 or len(runtime)!=1: continue
            settings=tasks[0][1]['settings']; cases=[(fingerprint(list(t['case'])),t.get('trial',0)) for _,t in tasks]
            identities={fingerprint(r.get('model_revision_evidence',{})) for r in rs}; urls={r.get('endpoint_url') for r in rs}; backends={r['runtime']['backend'] for r in rs}
            if len(identities)!=1 or len(urls)!=1 or len(backends)!=1: continue
            cache=[r.get('backend_stats',{}).get('cache_n',r.get('usage',{}).get('prompt_tokens_details',{}).get('cached_tokens')) for r in rs]
            # Separate cold/warm or cache-reusing measurements when backend exposes them.
            cache_classes=['unknown' if x is None else 'reused' if x>0 else 'no-reuse' for x in cache]
            # Strict comparison cohort: actual identical full test coverage, requested settings, effective config, runtime family, hardware and protocol version.
            cohort=fingerprint({'cases':cases,'settings':settings,'hardware':next(iter(hw)),'runtime':next(iter(runtime)),'backend':rs[0]['runtime']['backend'],'version':rs[0].get('version','0.2.0'),'endpoint':ep,'endpoint_url':rs[0].get('endpoint_url'),'cache_classes':cache_classes,'protocols':[r.get('protocol') for r in rs]})
            def metrics(items):
                scores=[r['score'] for r in items if r.get('score') is not None]
                eligible=[r for r in items if r.get('category')!='tool_execution']; speeds=[r['generation_tps'] for r in eligible if isinstance(r.get('generation_tps'),(int,float)) and math.isfinite(r['generation_tps']) and r['generation_tps']>0]; latencies=[r['ttft_s'] for r in eligible if isinstance(r.get('ttft_s'),(int,float)) and math.isfinite(r['ttft_s']) and r['ttft_s']>=0]
                return {'accuracy':sum(scores)/len(scores) if scores else None,'scored':len(scores),'generation_tps':statistics.median(speeds) if eligible and len(speeds)==len(eligible) else None,'speed_samples':len(speeds),'speed_eligible':len(eligible),'ttft_s':statistics.median(latencies) if eligible and len(latencies)==len(eligible) else None,'runs':len(items)}
            categories={c:metrics([r for r in rs if r['category']==c]) for c in sorted({r['category'] for r in rs})}
            optimization_cohort=fingerprint({'cases':cases,'sampling':{k:v for k,v in settings.items() if k not in CONTROLS},'hardware':next(iter(hw)),'backend':rs[0]['runtime']['backend'],'endpoint':ep,'endpoint_url':rs[0].get('endpoint_url'),'model':model,'version':rs[0].get('version','0.2.0'),'identity':next(iter(identities)),'cache_classes':cache_classes,'protocols':[r.get('protocol') for r in rs]})
            output.append(dict(optimization_cohort=optimization_cohort,model=model,endpoint=ep,config=config,hardware=next(iter(hw)),cohort=cohort,job=job['id'],settings=settings,**metrics(rs),categories=categories,verification='verified',runtime=rs[0]['runtime']['applied'],cache_classes=cache_classes,model_revision_evidence=rs[0].get('model_revision_evidence',{})))
    return sorted(output,key=lambda r:(r['cohort'],-(r['accuracy'] if r['accuracy'] is not None else -1)))
def csv_runs(runs):
    fields=['id','job','model','endpoint','category','difficulty','verification','status','score','ttft_s','generation_tps','prompt_tps','completion_tokens','prompt_tokens','total_s','load_s','prompt','response','expected','scoring','error','settings','runtime','telemetry']; buf=io.StringIO(); w=csv.DictWriter(buf,fieldnames=fields,extrasaction='ignore'); w.writeheader()
    for r in runs:
        row={k:json.dumps(v,ensure_ascii=False) if isinstance(v,(list,dict)) else v for k,v in r.items() if k in fields}
        # Guard spreadsheet formula interpretation in untrusted text.
        for k,v in row.items():
            if isinstance(v,str) and v.lstrip().startswith(('=','+','-','@','\t','\r')): row[k]="'"+v
        w.writerow(row)
    return buf.getvalue()
